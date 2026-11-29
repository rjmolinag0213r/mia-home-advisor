"""Download the demo area's real property records (lot outlines + Property Appraiser fields) for MIA's
property photo lookup, so the demo never depends on the county's servers or the room's Wi-Fi.

    python run_pipeline.py --demo-parcels          # or: python -m ingest.demo_parcels

Source: Miami-Dade County "Property Boundary View" open-data layer (updated weekly by the county).
Area:   one continuous rectangle from MDC North Campus (3 mi north and east) down through Brownsville
        (3 mi south and east), stretched to include MDC Wolfson Campus. About 75,000 properties
        (checked 2026-11-29: 75,120, downloaded in ~20 s).
Output: data/demo_parcels.geojson.gz (~5 MB). Re-run any time to pick up the county's weekly update.

Only the 20 fields MIA shows are requested (advisor.parcels.FIELDS): never owner names or mailing addresses.
Stdlib only.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import json
import os
import sys
import time
import urllib.parse

import config
from advisor import parcels

OUT_FILE = config.DATA_DIR / "demo_parcels.geojson.gz"
KNOWN_LAYER_URL = ("https://services.arcgis.com/8Pc9XBTAsYuxx9Ny/arcgis/rest/services/"
                   "PaParcelView_gdb/FeatureServer/0")
PAGE = 2000  # the county service's maxRecordCount

DEMO_AREA = {
    "name": "MDC North Campus to Brownsville and MDC Wolfson (demo area)",
    # west, south, east, north (WGS84). West = North Campus; north = 3 mi above it; south/east cover Wolfson.
    "bbox": [-80.2500, 25.7700, -80.1850, 25.9206],
}
# "Use demo spot" buttons when the real demo file is in use: the campuses + Brownsville (county parcel centers).
DEMO_SPOTS = [
    {"name": "MDC North Campus", "lat": 25.87693, "lon": -80.24698, "heading": None},
    {"name": "Brownsville (NW 27 Ave & 52 St)", "lat": 25.82260, "lon": -80.24040, "heading": None},
    {"name": "MDC Wolfson Campus", "lat": 25.77759, "lon": -80.19122, "heading": None},
]


def _query_url(layer: str, **params) -> str:
    west, south, east, north = DEMO_AREA["bbox"]
    base = {"geometry": f"{west},{south},{east},{north}", "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "where": "1=1"}
    return f"{layer}/query?{urllib.parse.urlencode({**base, **params})}"


def _get(url: str, tries: int = 4) -> dict:
    for attempt in range(tries):
        try:
            return parcels._http_json(url, timeout=60)
        except parcels.ParcelLookupError as exc:
            if attempt == tries - 1:
                raise
            wait = 2 ** attempt
            print(f"  county service hiccup ({exc}); retrying in {wait}s")
            time.sleep(wait)
    raise AssertionError("unreachable")


def resolve_layer() -> str:
    try:
        return parcels.layer_url()
    except parcels.ParcelLookupError:
        return KNOWN_LAYER_URL


def download(out_file=OUT_FILE, layer: str | None = None, log=print) -> dict:
    """Page through the demo area and write the compressed file. Returns a summary dict."""
    layer = layer or resolve_layer()
    total = int(_get(_query_url(layer, returnCountOnly="true", f="json")).get("count") or 0)
    if not total:
        raise parcels.ParcelLookupError("The county service returned 0 properties for the demo area")
    log(f"Demo area: {DEMO_AREA['name']} — {total:,} properties to download from the county")

    features, seen, offset = [], set(), 0
    fields = set(parcels.FIELDS)
    while True:
        page = _get(_query_url(layer, outFields=",".join(parcels.FIELDS), returnGeometry="true", outSR="4326",
                               geometryPrecision="6", orderByFields="OBJECTID ASC", resultOffset=str(offset),
                               resultRecordCount=str(PAGE), f="geojson"))
        batch = page.get("features") or []
        for f in batch:
            props = {k: v for k, v in (f.get("properties") or {}).items() if k in fields}  # belt and braces
            folio = str(props.get("FOLIO") or "").strip()
            # Some properties have more than one outline under the same folio: keep each outline once.
            key = (folio, json.dumps((f.get("geometry") or {}).get("coordinates"))[:80])
            if not f.get("geometry") or not folio or key in seen:
                continue
            seen.add(key)
            features.append({"type": "Feature", "properties": props, "geometry": f["geometry"]})
        offset += len(batch)
        log(f"  {min(offset, total):,} / {total:,}")
        more = (page.get("properties") or {}).get("exceededTransferLimit") or page.get("exceededTransferLimit")
        if not batch or (len(batch) < PAGE and not more):
            break

    if len(features) < total * 0.95:
        raise parcels.ParcelLookupError(f"Only {len(features):,} of {total:,} properties arrived; nothing was saved. "
                                        "Please run it again.")
    doc = {
        "type": "FeatureCollection",
        "metadata": {
            "source": "Miami-Dade County Property Boundary View (open data, updated weekly by the county)",
            "source_url": parcels.OPEN_DATA_URL.format(item=config.PARCEL_HUB_ITEM),
            "layer_url": layer,
            "area": DEMO_AREA,
            "demo_spots": DEMO_SPOTS,
            "downloaded": _dt.date.today().isoformat(),
            "county_count": total,
            "fields": parcels.FIELDS,
        },
        "features": features,
    }
    out_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_file.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, out_file)  # never leave a half-written file behind
    size_mb = out_file.stat().st_size / 1e6
    log(f"Saved {len(features):,} properties to {out_file} ({size_mb:.1f} MB). Restart run_ui.py to use them.")
    return {"count": len(features), "county_count": total, "path": str(out_file), "mb": round(size_mb, 1)}


def main() -> int:
    try:
        download()
    except parcels.ParcelLookupError as exc:
        print(f"Download failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
