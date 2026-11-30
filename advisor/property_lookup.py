"""Property photo lookup: glue between the phone, the parcel finder, the photo check and the chat.

Flow (ui/server.py calls these):
1. lookup(session_id, lat, lon, heading, image)  -> nearby lots ranked, each with a photo-match verdict.
   The result (records + photo notes, NOT the photo) is kept per chat session.
2. The buyer taps a lot; the next /api/chat call names it. sources_for(session_id, lookup_id, folio)
   returns the record (+ photo notes) as sources, so MIA cites them as [1] and [2] like any other source.
3. Without an LLM (offline / grounded-rules mode) offline_answer() writes the reply from the same sources.
"""
from __future__ import annotations

import datetime as _dt
import math
import secrets
import threading
from collections import OrderedDict

from advisor import parcels, photo, valuation

MAX_SESSIONS = 200
_LOOKUPS: "OrderedDict[str, dict]" = OrderedDict()
_LOCK = threading.Lock()
LOCATION_SOURCES = {"photo_gps", "device", "demo"}


def _today() -> str:
    return _dt.date.today().isoformat()


def _check_photo(candidates: list[dict], image: str | None) -> tuple[dict | None, str]:
    """Analyze the photo once, then mark each candidate yes/no/unknown. Returns (observations, status)."""
    observed, status = None, "none"
    if image:
        photo.decode_image(image)  # validate early: a bad upload is the buyer's to fix, so say so
        if not photo.available():
            status = "off"
        else:
            observed = photo.analyze(image)
            status = "done" if observed else "failed"
    for c in candidates:
        c["photo_match"] = photo.photo_match(observed, c["record"])
        c["match_words"] = photo.match_words(c["photo_match"]) if observed else ""
    if observed:  # a lot the photo matches beats one it contradicts; distance order otherwise
        rank = {"yes": 0, "unknown": 1, "no": 2}
        candidates.sort(key=lambda c: rank[c["photo_match"]["status"]])
    return observed, status


def _remember(session_id: str, candidates: list[dict], observed: dict | None, location_source: str) -> str:
    lookup_id = secrets.token_urlsafe(9)
    key = str(session_id)[:80]
    with _LOCK:
        _LOOKUPS[key] = {"id": lookup_id, "candidates": candidates, "photo": observed,
                         "location_source": location_source}
        _LOOKUPS.move_to_end(key)
        while len(_LOOKUPS) > MAX_SESSIONS:
            _LOOKUPS.popitem(last=False)
    return lookup_id


def lookup(session_id: str, lat: float, lon: float, heading: float | None = None,
           image: str | None = None, location_source: str = "device") -> dict:
    """Find the candidate lots and (optionally) check the photo against each. Raises ValueError for bad input,
    parcels.ParcelLookupError when the live county service is down."""
    lat, lon = float(lat), float(lon)
    heading = None if heading in (None, "") else float(heading) % 360
    candidates = parcels.find_candidates(lat, lon, heading=heading)
    observed, photo_status = _check_photo(candidates, image)
    lookup_id = _remember(session_id, candidates, observed,
                          location_source if location_source in LOCATION_SOURCES else "device")

    return {
        "lookup_id": lookup_id,
        "candidates": candidates,
        "photo": observed,
        "photo_analysis": photo_status,
        "sample": any(c["sample"] for c in candidates) or parcels_provider_is_sample(),
        **_map_extras(candidates, (lat, lon)),
    }


def search(session_id: str, text: str, image: str | None = None) -> dict:
    """Address fallback when location is off: same response shape as lookup(); a photo is still checked."""
    candidates = parcels.search_address(text)
    observed, photo_status = _check_photo(candidates, image)
    lookup_id = _remember(session_id, candidates, observed, "address")
    origin = (candidates[0]["lat"], candidates[0]["lon"]) if candidates else None  # search maps centre on lot 1
    return {"lookup_id": lookup_id, "candidates": candidates, "photo": observed, "photo_analysis": photo_status,
            "sample": any(c["sample"] for c in candidates) or parcels_provider_is_sample(),
            **_map_extras(candidates, origin)}


def _map_extras(candidates: list[dict], origin: tuple[float, float] | None) -> dict:
    """Where the map's (0, 0) is in lat/lon (lot outlines are metres from it) and whether to show the satellite view."""
    return {"origin": {"lat": round(origin[0], 6), "lon": round(origin[1], 6)} if origin else None,
            "satellite": bool(origin) and parcels.satellite_for(candidates)}


def parcels_provider_is_sample() -> bool:
    return parcels.resolve_provider() == "sample"


def get_selected(session_id: str, lookup_id: str, folio: str) -> tuple[dict, dict | None] | None:
    """(candidate, photo) the buyer picked, or None if the lookup expired / doesn't belong to this session."""
    with _LOCK:
        entry = _LOOKUPS.get(str(session_id)[:80])
    if not entry or entry["id"] != lookup_id:
        return None
    for c in entry["candidates"]:
        if c["folio"] == folio:
            return c, entry["photo"]
    return None


def forget(session_id: str) -> None:
    with _LOCK:
        _LOOKUPS.pop(str(session_id)[:80], None)


def valuation_for(candidate: dict) -> dict:
    """Comparable-sales value estimate for the lot (status says why when there is none)."""
    return valuation.estimate(candidate)


def offer_inputs(candidate: dict, est: dict | None, speed: dict | None) -> dict:
    """What the phone's offer calculator starts from: the value estimate and a suggested holding time
    (3 months of work + the ZIP's median days on market from Market Speed, in months + 1 month to close)."""
    dom = ((speed or {}).get("current") or {}).get("median_days_on_market")
    sell_months = math.ceil(dom / 30) if dom else None
    ok = bool(est and est.get("status") == "ok")
    return {
        "address": (candidate.get("record") or {}).get("address", ""),
        "value_mid": est["value_mid"] if ok else None,
        "value_low": est["value_low"] if ok else None,
        "value_high": est["value_high"] if ok else None,
        "zip": (speed or {}).get("zip") or ((candidate.get("record") or {}).get("zip") or ""),
        "zip_days_on_market": int(dom) if dom else None,
        "suggested_holding_months": 3 + (sell_months or 3) + 1,
    }


def sources_for(candidate: dict, observed: dict | None, lookup_id: str) -> list[dict]:
    """Record first (cited [1]), photo notes second ([2]), then the comparable-sales estimate (houses/townhouses)."""
    today = _today()
    out = [parcels.record_source(candidate, today)]
    if observed:
        out.append(photo.photo_source(observed, candidate.get("photo_match"), lookup_id, today))
    est = valuation_for(candidate)
    if est["status"] == "ok":
        out.append(valuation.valuation_source(est))
    return out


def _fmt(n) -> str:
    return f"{int(n):,}"


def offline_answer(candidate: dict, observed: dict | None, disclaimer: str, sample_note: str,
                   estimate: dict | None = None) -> str:
    """Grounded-rules reply (no LLM): only facts from the two sources, each cited."""
    r = candidate["record"]
    lines = []
    facts = []
    if r.get("use_description"):
        facts.append(f"- Property use: {r['use_description']}")
    yb = [f"Year built: {r['year_built']}" if r.get("year_built") else "",
          f"Floors: {r['stories']}" if r.get("stories") else ""]
    if any(yb):
        facts.append("- " + " · ".join(x for x in yb if x) + "")
    area = [f"Living area: {_fmt(r['living_area_sqft'])} sq ft" if r.get("living_area_sqft") else "",
            f"Lot: {_fmt(r['lot_size_sqft'])} sq ft" if r.get("lot_size_sqft") else ""]
    if any(area):
        facts.append("- " + " · ".join(x for x in area if x) + "")
    rooms = [f"Bedrooms: {r['bedrooms']}" if r.get("bedrooms") else "",
             f"Bathrooms: {int(r['bathrooms']) if float(r['bathrooms']).is_integer() else r['bathrooms']}"
             if r.get("bathrooms") else ""]
    if any(rooms):
        facts.append("- " + " · ".join(x for x in rooms if x) + "")
    if r.get("assessed_value"):
        yr = f" ({r['assessment_year']})" if r.get("assessment_year") else ""
        facts.append(f"- Assessed value{yr}: ${_fmt(r['assessed_value'])} (the county's value for tax purposes, "
                     "not the tax bill)")
    if r.get("last_sale_price") and r.get("last_sale_date"):
        facts.append(f"- Last recorded sale: {r['last_sale_date']} for ${_fmt(r['last_sale_price'])}")

    name = r.get("address") or "this lot"
    lines.append(f"Here's what the county record shows for **{name}** [1]:")
    lines.append("\n".join(facts) if facts else "- The record has no building details for this lot.")

    if observed:
        notes = []
        match = candidate.get("photo_match") or {"status": "unknown"}
        notes.append(f"- {photo.match_words(match)}.")
        if observed.get("visible_features"):
            notes.append("- Visible: " + ", ".join(photo.FEATURE_LABEL[f] for f in observed["visible_features"])
                         + ".")
        for n in observed.get("condition_notes") or []:
            notes.append(f"- {n.rstrip('.')}.")
        lines.append("From your photo [2] (a first look from the street, not an inspection):")
        lines.append("\n".join(notes))
        if match["status"] == "no":
            lines.append("If this isn't the home you photographed, go back and pick another lot.")

    ref = 3 if observed else 2
    if estimate and estimate.get("status") == "ok":
        lines.append(f"Estimated value from nearby sales [{ref}] (not an appraisal):")
        lines.append("\n".join(f"- {line}." for line in valuation.lines(estimate)))
        lines.append("Use the Offer calculator below this answer to turn this into a maximum offer with your "
                     "repair estimate.")
    elif estimate:
        lines.append(valuation.lines(estimate)[0] + ".")

    if r.get("sample"):
        lines.append(sample_note)
    lines.append("You can ask me next about flood disclosure, homestead savings, condo rules for this building, "
                 "or a monthly payment estimate.")
    check = ("A photo is a first look, not an inspection; confirm details with the Property Appraiser and a "
             "licensed inspector." if observed else "Confirm details with the Miami-Dade Property Appraiser.")
    lines.append(f"{check} {disclaimer}")
    return "\n\n".join(lines)
