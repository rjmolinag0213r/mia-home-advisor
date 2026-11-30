"""Find the lot (parcel) a buyer is standing in front of, and its county record.

Providers (config.PARCEL_PROVIDER):
- "auto" (default): "local" when data/demo_parcels.geojson.gz exists, otherwise "sample".
- "local": real county records for the demo area, downloaded once by `python run_pipeline.py --demo-parcels`
  (ingest/demo_parcels.py). Loaded into memory once, with a grid index, so lookups stay instant at ~60k lots
  and need no internet.
- "sample": sources_local/sample_parcels.geojson — 20 hand-made demo lots near MDC Wolfson and North Campus,
  labeled SAMPLE everywhere. Works offline; the unit tests use it.
- "live": Miami-Dade's "Property Boundary View" open-data layer (ArcGIS FeatureServer), queried per lookup.
  The layer URL comes from PARCEL_LAYER_URL or is looked up once from the county Open Data item.

Rules (same spirit as AGENTS.md):
- Code decides, the model doesn't: which lots are candidates and how they rank is plain geometry here.
- Owner names and mailing addresses are never requested or returned (privacy; nothing a buyer needs).
- Stdlib only.
"""
from __future__ import annotations

import gzip
import json
import math
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path

import config

SAMPLE_FILE = config.ROOT / "sources_local" / "sample_parcels.geojson"
GRID_DEG = 0.002  # local-file index cell, about 200 m
HUB_ITEM_URL = "https://www.arcgis.com/sharing/rest/content/items/{item}?f=json"
OPEN_DATA_URL = "https://opendata.miamidade.gov/datasets/{item}"

# Record fields we ask for. Deliberately NO owner / mailing-address fields.
FIELDS = [
    "FOLIO", "TRUE_SITE_ADDR_NO_UNIT", "TRUE_SITE_UNIT", "TRUE_SITE_CITY", "TRUE_SITE_ZIP_CODE",
    "CONDO_FLAG", "DOR_CODE_CUR", "DOR_DESC", "BEDROOM_COUNT", "BATHROOM_COUNT", "HALF_BATHROOM_COUNT",
    "FLOOR_COUNT", "UNIT_COUNT", "BUILDING_HEATED_AREA", "LOT_SIZE", "YEAR_BUILT",
    "ASSESSMENT_YEAR_CUR", "ASSESSED_VAL_CUR", "DOS_1", "PRICE_1",
]

# Source ids used when a lookup is cited in chat (server.source_names() adds these).
RECORD_SOURCE_LIVE = "mdc_property_record"
RECORD_SOURCE_SAMPLE = "sample_property_record"
PHOTO_SOURCE = "buyer_photo"
SOURCE_NAMES = {
    RECORD_SOURCE_LIVE: "Miami-Dade property record (county open data)",
    RECORD_SOURCE_SAMPLE: "Sample demo lot (not a real property record)",
    PHOTO_SOURCE: "Your photo (visual only)",
}

# Satellite view behind the lot picker: Miami-Dade County's 2023 aerial photos (county GIS map server).
# The phone asks the "export" endpoint for one picture covering the map's lat/lon box (bboxSR/imageSR 4326),
# so no tile maths is needed; the county's own tile cache uses a non-standard grid.
SATELLITE_EXPORT_URL = ("https://gisweb.miamidade.gov/arcgis/rest/services/MapCache/"
                        "MDCImagery_WebMercator/MapServer/export")
SATELLITE_ATTRIBUTION = "Imagery: Miami-Dade County 2023 aerial"


def satellite_zips() -> list[str]:
    """ZIP codes that get the satellite view (config.SATELLITE_ZIPS; empty = off)."""
    return sorted({z.strip()[:5] for z in str(config.SATELLITE_ZIPS or "").split(",")
                   if re.fullmatch(r"\d{5}", z.strip()[:5])})


def satellite_for(candidates: list[dict]) -> bool:
    """Show the satellite view when a real (non-sample) lot on the map is in one of the satellite ZIP codes."""
    zips = set(satellite_zips())
    return bool(zips) and any(not c.get("sample") and (c.get("record") or {}).get("zip") in zips
                              for c in candidates)


PROPERTY_TYPES = ("single_family", "townhouse", "condo", "multifamily", "commercial", "vacant", "other")
TYPE_LABEL = {
    "single_family": "single-family home", "townhouse": "townhouse", "condo": "condo building",
    "multifamily": "multifamily building", "commercial": "commercial building", "vacant": "vacant lot",
    "other": "other property", "unknown": "unknown",
}

M_PER_DEG_LAT = 110540.0
M_PER_DEG_LON_EQ = 111320.0
_layer_url_cache: dict[str, str] = {}


class ParcelLookupError(RuntimeError):
    """The live county service could not be reached or answered with an error."""


# ------------------------------------------------------------------------------------------- geometry

def to_local(lat0: float, lon0: float, lat: float, lon: float) -> tuple[float, float]:
    """Metres east (x) and north (y) of (lat0, lon0). Accurate enough within a few hundred metres."""
    return ((lon - lon0) * M_PER_DEG_LON_EQ * math.cos(math.radians(lat0)), (lat - lat0) * M_PER_DEG_LAT)


def point_in_ring(x: float, y: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            inside = not inside
    return inside


def distance_to_ring(x: float, y: float, ring: list[tuple[float, float]]) -> float:
    """0 inside the polygon, otherwise the distance to its nearest edge (metres)."""
    if point_in_ring(x, y, ring):
        return 0.0
    best = math.inf
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ((dx * dx + dy * dy) or 1e-12)))
        best = min(best, math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)))
    return best


def centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def bearing_deg(x: float, y: float) -> float:
    """Compass bearing (0 = north, 90 = east) of the vector (x, y)."""
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def angle_diff(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def direction_words(bearing: float, heading: float | None, distance: float) -> str:
    near = "right here" if distance < 1 else f"about {round(distance)} m away"
    if heading is None:
        return near.capitalize()
    diff = angle_diff(bearing, heading)
    where = "in front of you" if diff <= 50 else ("behind you" if diff >= 130 else
                                                    ("to your right" if (bearing - heading) % 360 < 180 else "to your left"))
    return f"{where.capitalize()} · {near}"


def _outer_ring(geometry: dict) -> list[tuple[float, float]]:
    """Longest outer ring of a GeoJSON Polygon / MultiPolygon as (lon, lat) pairs."""
    gtype = (geometry or {}).get("type")
    coords = (geometry or {}).get("coordinates") or []
    rings = []
    if gtype == "Polygon" and coords:
        rings = [coords[0]]
    elif gtype == "MultiPolygon":
        rings = [poly[0] for poly in coords if poly]
    if not rings:
        return []
    ring = max(rings, key=len)
    return [(float(p[0]), float(p[1])) for p in ring]


# --------------------------------------------------------------------------------------- the record

def property_type(attrs: dict) -> str:
    desc = str(attrs.get("DOR_DESC") or "").upper()
    if str(attrs.get("CONDO_FLAG") or "").upper() == "Y" or "CONDO" in desc:
        return "condo"
    if "TOWNHOUSE" in desc:
        return "townhouse"
    if "SINGLE FAMILY" in desc:
        return "single_family"
    if any(w in desc for w in ("MULTIFAMILY", "DUPLEX", "TRIPLEX", "QUADPLEX", "APARTMENT")):
        return "multifamily"
    if "VACANT" in desc:
        return "vacant"
    if any(w in desc for w in ("COMMERCIAL", "OFFICE", "STORE", "RETAIL", "INDUSTRIAL", "WAREHOUSE", "HOTEL",
                               "RESTAURANT", "SERVICE STATION")):
        return "commercial"
    return "other" if desc else "unknown"


def _num(value, kind=float):
    try:
        if value in (None, "", " "):
            return None
        return kind(float(value))
    except (TypeError, ValueError):
        return None


def _sale_date(value) -> str:
    """DOS_1 comes as 'YYYY-MM[-DD]', 'YYYYMMDD' or epoch milliseconds depending on the export."""
    if value in (None, ""):
        return ""
    s = str(value).strip()
    if re.fullmatch(r"\d{12,13}", s):  # epoch ms
        import datetime as _dt
        return _dt.datetime.fromtimestamp(int(s) / 1000, _dt.timezone.utc).strftime("%Y-%m")
    if re.fullmatch(r"\d{8}", s):
        return f"{s[:4]}-{s[4:6]}"
    m = re.match(r"(\d{4})-(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}" if m else s[:10]


def normalize_record(attrs: dict, sample: bool) -> dict:
    """County attributes → the plain record MIA shows and cites. Owner fields never get here."""
    baths = _num(attrs.get("BATHROOM_COUNT"))
    half = _num(attrs.get("HALF_BATHROOM_COUNT"), int) or 0
    address = " ".join(str(attrs.get(k) or "").strip() for k in ("TRUE_SITE_ADDR_NO_UNIT",)).strip()
    unit = str(attrs.get("TRUE_SITE_UNIT") or "").strip()
    ptype = property_type(attrs)
    year = _num(attrs.get("YEAR_BUILT"), int)
    return {
        "folio": str(attrs.get("FOLIO") or "").strip(),
        "address": address + (f" #{unit}" if unit else ""),
        "city": str(attrs.get("TRUE_SITE_CITY") or "").strip().title(),
        "zip": str(attrs.get("TRUE_SITE_ZIP_CODE") or "").strip()[:5],
        "property_type": ptype,
        "use_description": str(attrs.get("DOR_DESC") or "").strip().capitalize(),
        "stories": _num(attrs.get("FLOOR_COUNT"), int),
        "bedrooms": _num(attrs.get("BEDROOM_COUNT"), int),
        "bathrooms": (baths or 0) + 0.5 * half if (baths or half) else None,
        "units": _num(attrs.get("UNIT_COUNT"), int),
        "living_area_sqft": _num(attrs.get("BUILDING_HEATED_AREA"), int) or None,
        "lot_size_sqft": _num(attrs.get("LOT_SIZE"), int) or None,
        "year_built": year if year and year > 1800 else None,
        "assessed_value": _num(attrs.get("ASSESSED_VAL_CUR"), int) or None,
        "assessment_year": _num(attrs.get("ASSESSMENT_YEAR_CUR"), int),
        "last_sale_date": _sale_date(attrs.get("DOS_1")),
        "last_sale_price": _num(attrs.get("PRICE_1"), int) or None,
        "sample": bool(sample),
    }


# ---------------------------------------------------------------------------------------- providers

def local_file() -> Path:
    return config.DATA_DIR / "demo_parcels.geojson.gz"


def resolve_provider(provider: str | None = None) -> str:
    """'local' | 'sample' | 'live'. 'auto' picks the downloaded demo file when it exists."""
    p = (provider or config.PARCEL_PROVIDER or "auto").lower()
    if p == "auto":
        return "local" if local_file().is_file() else "sample"
    return p if p in ("local", "sample", "live") else "sample"


_LOCAL: dict = {}
_LOCAL_LOCK = threading.Lock()


def load_local() -> dict:
    """The downloaded demo area, parsed once and cached until the file changes. Raises ParcelLookupError."""
    path = local_file()
    try:
        stamp = (str(path), path.stat().st_mtime_ns)
    except OSError as exc:
        raise ParcelLookupError("The demo parcel file is missing; run: python run_pipeline.py --demo-parcels") from exc
    with _LOCAL_LOCK:
        if _LOCAL.get("stamp") == stamp:
            return _LOCAL
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            doc = json.load(fh)
        feats = doc.pop("features", None) or []
        rings, attrs, grid, upper = [], [], {}, []
        keep = set(FIELDS)
        for n in range(len(feats)):
            f, feats[n] = feats[n], None  # free the parsed JSON as we go (keeps peak memory down)
            ring = tuple((round(x, 6), round(y, 6)) for x, y in _outer_ring(f.get("geometry") or {}))
            if not ring:
                continue
            i = len(rings)
            rings.append(ring)
            attrs.append({k: v for k, v in (f.get("properties") or {}).items() if k in keep and v not in (None, "")})
            upper.append(str(attrs[-1].get("TRUE_SITE_ADDR_NO_UNIT") or "").upper())
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            for gx in range(int(math.floor(min(xs) / GRID_DEG)), int(math.floor(max(xs) / GRID_DEG)) + 1):
                for gy in range(int(math.floor(min(ys) / GRID_DEG)), int(math.floor(max(ys) / GRID_DEG)) + 1):
                    grid.setdefault((gx, gy), []).append(i)
        del feats
        _LOCAL.clear()
        _LOCAL.update({"stamp": stamp, "rings": rings, "attrs": attrs, "grid": grid, "upper": upper,
                       "meta": doc.get("metadata") or {}})
        return _LOCAL


def _local_near(lat: float, lon: float, radius_m: float) -> list[tuple[dict, list]]:
    data = load_local()
    dlat = radius_m / M_PER_DEG_LAT
    dlon = radius_m / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat)))
    idx = set()
    for gx in range(int(math.floor((lon - dlon) / GRID_DEG)), int(math.floor((lon + dlon) / GRID_DEG)) + 1):
        for gy in range(int(math.floor((lat - dlat) / GRID_DEG)), int(math.floor((lat + dlat) / GRID_DEG)) + 1):
            idx.update(data["grid"].get((gx, gy), ()))
    return [(data["attrs"][i], data["rings"][i]) for i in sorted(idx)]


def local_as_of() -> str:
    try:
        return str(load_local()["meta"].get("downloaded") or "")
    except (ParcelLookupError, OSError, ValueError):
        return ""


def load_sample() -> dict:
    return json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))


def demo_locations() -> list[dict]:
    """"Use demo spot" buttons: middle of each sample block, or the campuses inside the downloaded demo area."""
    provider = resolve_provider()
    try:
        if provider == "sample":
            return load_sample().get("demo_locations", [])
        if provider == "local":
            spots = load_local()["meta"].get("demo_spots")
            if not spots:
                from ingest.demo_parcels import DEMO_SPOTS  # late import: that module imports this one
                spots = DEMO_SPOTS
            return spots
    except (ParcelLookupError, OSError, ValueError):
        return []
    return []


def _http_json(url: str, timeout: int = 15) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 — network/JSON problems all mean "county service unavailable"
        raise ParcelLookupError(f"County parcel service unavailable: {exc}") from exc
    if isinstance(data, dict) and data.get("error"):
        raise ParcelLookupError(f"County parcel service error: {data['error']}")
    return data


def layer_url() -> str:
    """PARCEL_LAYER_URL, or the FeatureServer layer behind the county Open Data item (looked up once)."""
    if config.PARCEL_LAYER_URL:
        return config.PARCEL_LAYER_URL.rstrip("/")
    item = config.PARCEL_HUB_ITEM
    if item not in _layer_url_cache:
        url = str(_http_json(HUB_ITEM_URL.format(item=urllib.parse.quote(item))).get("url") or "").rstrip("/")
        if not url:
            raise ParcelLookupError("Could not find the county parcel layer; set PARCEL_LAYER_URL in .env")
        if url.endswith(("FeatureServer", "MapServer")):
            url += "/0"
        _layer_url_cache[item] = url
    return _layer_url_cache[item]


def _live_features(lat: float, lon: float, radius_m: float) -> list[dict]:
    params = {
        "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects", "distance": str(int(radius_m)), "units": "esriSRUnit_Meter",
        "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326",
        "resultRecordCount": "40", "f": "geojson",
    }
    data = _http_json(f"{layer_url()}/query?{urllib.parse.urlencode(params)}")
    return data.get("features") or []


def _sample_features() -> list[dict]:
    return load_sample().get("features") or []


# ------------------------------------------------------------------------------------------ lookup

def find_candidates(lat: float, lon: float, heading: float | None = None, radius_m: float = 60,
                    limit: int = 3, provider: str | None = None) -> list[dict]:
    """The `limit` lots most likely to be the one in the photo, best first.

    Ranking: distance to the lot's edge, plus a penalty for lots behind the camera (when the compass heading
    is known), so the lot you're facing beats the one you have your back to.
    """
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Location is out of range")
    provider = resolve_provider(provider)
    sample = provider == "sample"
    if provider == "local":
        pairs = _local_near(lat, lon, radius_m)
    else:
        feats = _sample_features() if sample else _live_features(lat, lon, radius_m)
        pairs = [(f.get("properties") or f.get("attributes") or {}, _outer_ring(f.get("geometry") or {}))
                 for f in feats]
    as_of = local_as_of() if provider == "local" else ""

    best: dict[str, dict] = {}  # one entry per property (folio), its nearest outline
    for attrs, ring_ll in pairs:
        if not ring_ll:
            continue
        ring = [to_local(lat, lon, la, lo) for lo, la in ring_ll]
        dist = distance_to_ring(0.0, 0.0, ring)
        if dist > radius_m:
            continue
        record = normalize_record(attrs, sample=sample or bool(attrs.get("SAMPLE")))
        if as_of:
            record["as_of"] = as_of  # date the county data was downloaded
        key = record["folio"] or json.dumps(ring_ll[:2])
        if key in best and best[key]["distance_m"] <= dist:
            continue
        cx, cy = centroid(ring)
        brg = bearing_deg(cx, cy)
        penalty = 0.0
        if heading is not None:
            diff = angle_diff(brg, heading)
            penalty = 0.0 if diff <= 50 else (25.0 if diff >= 130 else 10.0)
        best[key] = {
            "folio": record["folio"],
            "address": record["address"],
            "record": record,
            "distance_m": round(dist, 1),
            "bearing_deg": round(brg),
            "where": direction_words(brg, heading, dist),
            "polygon": [[round(x, 1), round(y, 1)] for x, y in ring],  # metres from the buyer, for the map
            "lat": round(centroid(ring_ll)[1], 6), "lon": round(centroid(ring_ll)[0], 6),  # lot centre (valuation)
            "sample": record["sample"],
            "_score": dist + penalty,
        }
    out = sorted(best.values(), key=lambda c: c["_score"])
    for c in out:
        c.pop("_score", None)
    return out[:limit]


def records_near(lat: float, lon: float, radius_m: float, provider: str | None = None) -> list[tuple[dict, list]]:
    """(attributes, outline) of every lot whose outline comes within radius_m of the point.

    Used by the comparable-sales estimate. Works on the downloaded demo area (local) and the sample lots;
    the live provider returns nothing (one county query per comparison would be too slow for a demo).
    """
    provider = resolve_provider(provider)
    if provider == "local":
        pairs = _local_near(lat, lon, radius_m)
    elif provider == "sample":
        pairs = [(f.get("properties") or {}, _outer_ring(f.get("geometry") or {})) for f in _sample_features()]
    else:
        return []
    out = []
    for attrs, ring_ll in pairs:
        if ring_ll and distance_to_ring(0.0, 0.0, [to_local(lat, lon, la, lo) for lo, la in ring_ll]) <= radius_m:
            out.append((attrs, ring_ll))
    return out


# -------------------------------------------------------------------------------------- citations

def _fmt_int(n) -> str:
    return f"{int(n):,}"


def record_text(rec: dict) -> str:
    """The record as one plain paragraph: the 'source text' MIA cites and the guardrails check numbers against."""
    parts = []
    if rec.get("sample"):
        parts.append("SAMPLE DEMO LOT: hand-made for the class demo, not a real Miami-Dade property record.")
    where = ", ".join(p for p in (rec.get("address"), rec.get("city"), rec.get("zip")) if p)
    parts.append(f"Property record for {where}." if where else "Property record.")
    if rec.get("folio"):
        parts.append(f"Folio {rec['folio']}.")
    if rec.get("use_description"):
        parts.append(f"Property use: {rec['use_description']} ({TYPE_LABEL.get(rec['property_type'], 'other')}).")
    if rec.get("year_built"):
        parts.append(f"Year built: {rec['year_built']}.")
    if rec.get("stories"):
        parts.append(f"Floors: {rec['stories']}.")
    if rec.get("units") and rec["units"] > 1:
        parts.append(f"Units: {rec['units']}.")
    if rec.get("bedrooms"):
        parts.append(f"Bedrooms: {rec['bedrooms']}.")
    if rec.get("bathrooms"):
        b = rec["bathrooms"]
        parts.append(f"Bathrooms: {int(b) if float(b).is_integer() else b}.")
    if rec.get("living_area_sqft"):
        parts.append(f"Living (heated) area: {_fmt_int(rec['living_area_sqft'])} sq ft.")
    if rec.get("lot_size_sqft"):
        parts.append(f"Lot size: {_fmt_int(rec['lot_size_sqft'])} sq ft.")
    if rec.get("assessed_value"):
        yr = f" ({rec['assessment_year']})" if rec.get("assessment_year") else ""
        parts.append(f"Assessed value{yr}: ${_fmt_int(rec['assessed_value'])} (the county's value for tax purposes; "
                     "this is not the property tax bill and not a market price).")
    if rec.get("last_sale_price") and rec.get("last_sale_date"):
        parts.append(f"Last recorded sale: {rec['last_sale_date']} for ${_fmt_int(rec['last_sale_price'])}.")
    return " ".join(parts)


def record_source(candidate: dict, as_of: str) -> dict:
    """A lookup result shaped like a retrieved chunk, so Advisor.ask() cites it like any other source."""
    rec = candidate["record"]
    sample = bool(rec.get("sample"))
    return {
        "chunk_id": f"property_record__{re.sub(r'[^A-Za-z0-9-]', '', rec.get('folio') or 'lot')}",
        "source_id": RECORD_SOURCE_SAMPLE if sample else RECORD_SOURCE_LIVE,
        "section": "",
        "title": SOURCE_NAMES[RECORD_SOURCE_SAMPLE if sample else RECORD_SOURCE_LIVE],
        "tier": 3 if sample else 1,
        "category": "property_record",
        "as_of": rec.get("as_of") or as_of,
        "url": "" if sample else OPEN_DATA_URL.format(item=config.PARCEL_HUB_ITEM),
        "text": record_text(rec),
    }


# ------------------------------------------------------------------------------- address fallback

# Everyday spellings -> the county's (addresses there look like "11380 NW 27 AVE").
_ADDR_WORDS = {
    "NORTHWEST": "NW", "NORTHEAST": "NE", "SOUTHWEST": "SW", "SOUTHEAST": "SE", "NORTH": "N", "SOUTH": "S",
    "EAST": "E", "WEST": "W", "AVENUE": "AVE", "AV": "AVE", "STREET": "ST", "ROAD": "RD", "COURT": "CT",
    "PLACE": "PL", "TERRACE": "TER", "TERR": "TER", "DRIVE": "DR", "BOULEVARD": "BLVD", "LANE": "LN",
    "HIGHWAY": "HWY", "PARKWAY": "PKWY", "CIRCLE": "CIR",
}


def _address_tokens(text: str) -> list[str]:
    """Upper-case words/numbers only — the live query is built from these, so nothing else gets through.
    "27th Avenue" -> ["27", "AVE"]."""
    out = []
    for t in re.findall(r"[A-Z0-9]+", str(text or "").upper()):
        t = re.sub(r"^(\d+)(ST|ND|RD|TH)$", r"\1", t)
        out.append(_ADDR_WORDS.get(t, t))
    return out[:6]


def _address_matches(tokens: list[str], address: str) -> bool:
    """Every typed word is a whole word of the address ("27" matches "27 AVE", not "127")."""
    words = set(re.findall(r"[A-Z0-9]+", address.upper()))
    return all(t in words for t in tokens)


def search_address(text: str, limit: int = 3, provider: str | None = None) -> list[dict]:
    """Lots whose site address contains every word typed (e.g. "105 NE Sample"). For buyers who can't share
    their location. Map polygons are drawn around the first match instead of around the buyer."""
    tokens = _address_tokens(text)
    if not tokens or not any(t.isdigit() for t in tokens) and len(tokens) < 2:
        raise ValueError("Type the street number and street name, e.g. 105 NE 2nd St")
    provider = resolve_provider(provider)
    sample = provider == "sample"
    as_of = ""
    if provider == "local":
        data = load_local()
        hits = [i for i, a in enumerate(data["upper"]) if _address_matches(tokens, a)][:limit]
        feats = [{"properties": data["attrs"][i],
                  "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in data["rings"][i]]]}} for i in hits]
        as_of = str(data["meta"].get("downloaded") or "")
    elif sample:
        feats = [f for f in _sample_features()
                 if _address_matches(tokens, str((f.get("properties") or {}).get("TRUE_SITE_ADDR_NO_UNIT", "")))]
    else:
        # Leading number anchored at the start; other words anywhere (tokens are [A-Z0-9] only, see above).
        where = " AND ".join((f"TRUE_SITE_ADDR_NO_UNIT LIKE '{t} %'" if i == 0 and t.isdigit()
                              else f"UPPER(TRUE_SITE_ADDR_NO_UNIT) LIKE '% {t}%'") for i, t in enumerate(tokens))
        params = {"where": where, "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326",
                  "resultRecordCount": "25", "f": "geojson"}
        feats = [f for f in (_http_json(f"{layer_url()}/query?{urllib.parse.urlencode(params)}").get("features") or [])
                 if _address_matches(tokens, str((f.get("properties") or {}).get("TRUE_SITE_ADDR_NO_UNIT", "")))]
    out = []
    origin = None
    for f in feats[:limit]:
        ring_ll = _outer_ring(f.get("geometry") or {})
        if not ring_ll:
            continue
        if origin is None:
            lo, la = centroid(ring_ll)
            origin = (la, lo)
        ring = [to_local(origin[0], origin[1], la, lo) for lo, la in ring_ll]
        record = normalize_record(f.get("properties") or {}, sample=sample or bool((f.get("properties") or {}).get("SAMPLE")))
        if as_of:
            record["as_of"] = as_of
        out.append({
            "folio": record["folio"], "address": record["address"], "record": record,
            "distance_m": None, "bearing_deg": None, "where": "Matches the address you typed",
            "polygon": [[round(x, 1), round(y, 1)] for x, y in ring], "sample": record["sample"],
            "lat": round(centroid(ring_ll)[1], 6), "lon": round(centroid(ring_ll)[0], 6),
        })
    return out
