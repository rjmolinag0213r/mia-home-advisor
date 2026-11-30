"""Comparable-sales value estimate for a confirmed lot (houses and townhouses only).

How it works (all from the county records already in data/demo_parcels.geojson.gz):
1. Take recorded sales of the SAME property type near the lot: within about 0.5 mile (widened to 1 mile when
   there are too few), in the 24 months before the county data was downloaded.
2. Drop sales under $50,000: the county file doesn't say which sales were market sales, and about half the
   recent records are family transfers, quitclaims and $100 deeds that would drag the typical price way down.
3. Keep homes of similar size (living area within 35%, widened to 50% when there are too few).
4. Trim outliers in price per sq ft (Tukey's 1.5 x IQR rule), then require at least 5 sales.
5. Estimate = this home's living area x the comps' median price per sq ft; the range uses the comps' 10th-90th
   percentile price per sq ft.

Tested (2026-11-29) on 400 random houses in the demo area that sold for $100,000+ since June 2025, each
estimated from its neighbours only: median error 18%, within 20% of the actual price 55% of the time, and the
actual price fell inside the 10th-90th range 75% of the time (BACKTEST below; tests/test_valuation.py re-checks it).
A middle-half range only caught 50%, so the wider range is shown.

It is an estimate from recorded sales, not an appraisal: it can't see condition, renovations or views.
Code decides everything here; the language model only cites the result.
"""
from __future__ import annotations

import datetime as _dt
import math

from advisor import parcels

SUPPORTED_TYPES = ("single_family", "townhouse")
MIN_PRICE = 50_000
MIN_COMPS = 5
MAX_COMPS = 25
MONTHS = 24
RADII_M = (805, 1609)          # about 0.5 mile, then 1 mile
SIZE_BANDS = (0.35, 0.50)
RANGE_Q = (0.10, 0.90)
BACKTEST = {"n": 400, "median_error_pct": 18, "within_20_pct": 55, "range_hit_pct": 75, "date": "2026-11-29"}
SOURCE_ID = "mia_comps_estimate"
SOURCE_NAME = "MIA comparable-sales estimate (county recorded sales)"


def _months_before(date_iso: str, months: int) -> str:
    """'2026-11-29', 24 -> '2024-11' (sale dates are compared as YYYY-MM)."""
    d = _dt.date.fromisoformat(date_iso[:10])
    y, m = divmod(d.year * 12 + (d.month - 1) - months, 12)
    return f"{y:04d}-{m + 1:02d}"


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolation percentile (same as numpy's default), q in [0, 1]."""
    v = sorted(values)
    if not v:
        raise ValueError("no values")
    pos = (len(v) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def _round_k(x: float) -> int:
    return int(round(x / 1000.0)) * 1000


def _miles(m: float) -> str:
    return "0.5 mi" if m < 1000 else "1 mi"


def _sales_near(lat, lon, radius_m, ptype, since, subject_folio, provider):
    """Same-type recorded sales near the lot since `since`, plus how many were dropped as non-market."""
    sales, dropped = [], 0
    for attrs, ring_ll in parcels.records_near(lat, lon, radius_m, provider):
        if parcels.property_type(attrs) != ptype or str(attrs.get("FOLIO") or "") == subject_folio:
            continue
        date = parcels._sale_date(attrs.get("DOS_1"))
        price = parcels._num(attrs.get("PRICE_1"))
        area = parcels._num(attrs.get("BUILDING_HEATED_AREA"))
        if not date or date < since or not price:
            continue
        if price < MIN_PRICE:
            dropped += 1
            continue
        if not area or area < 300:
            continue
        cx, cy = parcels.centroid([parcels.to_local(lat, lon, la, lo) for lo, la in ring_ll])
        sales.append({
            "folio": str(attrs.get("FOLIO") or ""), "address": str(attrs.get("TRUE_SITE_ADDR_NO_UNIT") or "").strip(),
            "sale_date": date, "price": int(price), "sqft": int(area), "ppsf": price / area,
            "year_built": parcels._num(attrs.get("YEAR_BUILT"), int), "distance_m": math.hypot(cx, cy),
        })
    # one sale per property (a lot can have two outlines)
    seen, unique = set(), []
    for s in sorted(sales, key=lambda s: s["distance_m"]):
        if s["folio"] not in seen:
            seen.add(s["folio"])
            unique.append(s)
    return unique, dropped


def _trim_outliers(comps: list[dict]) -> list[dict]:
    if len(comps) < 4:
        return comps
    ppsf = [c["ppsf"] for c in comps]
    q1, q3 = percentile(ppsf, 0.25), percentile(ppsf, 0.75)
    lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    return [c for c in comps if lo <= c["ppsf"] <= hi]


def estimate(candidate: dict, provider: str | None = None) -> dict:
    """Value estimate for a candidate lot from find_candidates()/search_address()."""
    rec = candidate.get("record") or {}
    ptype = rec.get("property_type")
    base = {"address": rec.get("address", ""), "property_type": ptype, "sqft": rec.get("living_area_sqft"),
            "as_of": rec.get("as_of") or _dt.date.today().isoformat()}
    if ptype not in SUPPORTED_TYPES:
        return {**base, "status": "not_supported"}
    if not rec.get("living_area_sqft"):
        return {**base, "status": "no_living_area"}
    if candidate.get("lat") is None or candidate.get("lon") is None:
        return {**base, "status": "unavailable"}
    since = _months_before(base["as_of"], MONTHS)
    sqft = float(rec["living_area_sqft"])

    for radius in RADII_M:
        sales, dropped = _sales_near(candidate["lat"], candidate["lon"], radius, ptype, since,
                                     rec.get("folio", ""), provider)
        for band in SIZE_BANDS:
            similar = [s for s in sales if abs(s["sqft"] - sqft) <= band * sqft][:MAX_COMPS]
            comps = _trim_outliers(similar)
            if len(comps) >= MIN_COMPS:
                ppsf = [c["ppsf"] for c in comps]
                p25, p50, p75 = percentile(ppsf, RANGE_Q[0]), percentile(ppsf, 0.5), percentile(ppsf, RANGE_Q[1])
                return {
                    **base, "status": "ok", "since": since, "months": MONTHS,
                    "radius_m": radius, "radius_label": _miles(radius), "size_band": band,
                    "sqft_low": int(sqft * (1 - band)), "sqft_high": int(sqft * (1 + band)),
                    "n_comps": len(comps), "excluded_non_market": dropped,
                    "ppsf_low": round(p25), "ppsf_median": round(p50), "ppsf_high": round(p75),
                    "value_low": _round_k(p25 * sqft), "value_mid": _round_k(p50 * sqft),
                    "value_high": _round_k(p75 * sqft),
                    "comps": [{**c, "ppsf": round(c["ppsf"]), "distance_m": round(c["distance_m"])} for c in comps[:5]],
                }
    return {**base, "status": "not_enough_sales", "since": since, "months": MONTHS}


# ------------------------------------------------------------------------------------------- wording

def _money(v) -> str:
    return f"${int(round(v)):,}"


def _label(ptype: str) -> str:
    return "townhouse" if ptype == "townhouse" else "single-family"


def _month_name(ym: str) -> str:
    try:
        return _dt.date.fromisoformat(ym + "-01").strftime("%b %Y")
    except ValueError:
        return ym


def lines(e: dict) -> list[str]:
    """Plain-language lines (no citation markers) for the source text and the offline answer."""
    if e["status"] == "ok":
        out = [f"About {_money(e['value_mid'])} (range {_money(e['value_low'])}–{_money(e['value_high'])}) "
               f"for {int(e['sqft']):,} sq ft",
               f"Based on {e['n_comps']} {_label(e['property_type'])} sales within about {e['radius_label']} since "
               f"{_month_name(e['since'])}, sized {e['sqft_low']:,}–{e['sqft_high']:,} sq ft: typical "
               f"{_money(e['ppsf_median'])} per sq ft (most between {_money(e['ppsf_low'])} and {_money(e['ppsf_high'])})"]
        if e.get("excluded_non_market"):
            out.append(f"{e['excluded_non_market']} recorded sales under {_money(MIN_PRICE)} were left out as likely "
                       "family or other non-market transfers")
        comps = "; ".join(f"{c['address']}: {_money(c['price'])} ({c['sale_date']}), {c['sqft']:,} sq ft"
                          for c in e["comps"][:3])
        out.append(f"Nearest comparable sales: {comps}")
        b = BACKTEST
        out.append(f"Estimate check: tested on {b['n']} recent sales in this area, the estimate was within 20% of the "
                   f"actual price {b['within_20_pct']}% of the time (median error {b['median_error_pct']}%), and the "
                   f"price fell inside the range {b['range_hit_pct']}% of the time")
        return out
    if e["status"] == "not_supported":
        return ["No value estimate: MIA only estimates houses and townhouses from nearby sales, and this lot is "
                f"a {parcels.TYPE_LABEL.get(e.get('property_type') or 'other', 'other property')}"]
    if e["status"] == "no_living_area":
        return ["No value estimate: the county record has no living area for this lot"]
    if e["status"] == "not_enough_sales":
        # No numbers here: this line can appear without a cited source, and MIA cites every number.
        return [f"No value estimate: not enough similar {_label(e['property_type'])} sales nearby in the last two "
                "years, after leaving out family and other non-market transfers"]
    return ["No value estimate for this lot"]


def source_text(e: dict) -> str:
    head = (f"MIA's comparable-sales estimate: a calculation from Miami-Dade County's recorded sales (county data "
            f"from {e['as_of']}). It is not an appraisal and can't see condition, renovations or views.")
    return head + " " + " ".join(line.rstrip(".") + "." for line in lines(e))


def valuation_source(e: dict) -> dict:
    return {
        "chunk_id": f"comps_estimate__{(e.get('address') or 'lot')[:40]}",
        "source_id": SOURCE_ID,
        "section": "",
        "title": SOURCE_NAME,
        "tier": 2,
        "category": "valuation",
        "as_of": e.get("as_of", ""),
        "url": "",
        "text": source_text(e),
    }
