"""Demo-area parcel file (ingest/demo_parcels.py) + the local provider in advisor/parcels.py.

Offline: a synthetic ~60,000-lot file shaped exactly like the real download is written to a temp folder,
and the county service is mocked.
"""
import os
os.environ["MIA_OFFLINE"] = "1"
import gzip
import json
import math
import random
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import config
from advisor import parcels
from ingest import demo_parcels
from ui import server

WEST, SOUTH, EAST, NORTH = demo_parcels.DEMO_AREA["bbox"]
TYPES = ["SINGLE FAMILY - GENERAL", "MULTIFAMILY 2-9 UNITS", "TOWNHOUSE", "VACANT RESIDENTIAL", "STORE : RETAIL OUTLET"]


def synthetic_doc(cols=240, rows=250, seed=7):
    """cols*rows lots tiling the demo area (60,000 by default), 7-point rings like real parcels."""
    rnd = random.Random(seed)
    dx, dy = (EAST - WEST) / cols, (NORTH - SOUTH) / rows
    feats = []
    for r in range(rows):
        for c in range(cols):
            x0, y0 = WEST + c * dx, SOUTH + r * dy
            ring = [[x0, y0], [x0 + dx * 0.9, y0], [x0 + dx * 0.9, y0 + dy * 0.5], [x0 + dx * 0.9, y0 + dy * 0.9],
                    [x0 + dx * 0.5, y0 + dy * 0.9], [x0, y0 + dy * 0.9], [x0, y0]]
            n = r * cols + c
            feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[round(a, 6), round(b, 6)] for a, b in ring]]},
                          "properties": {"FOLIO": f"30{n:011d}", "TRUE_SITE_ADDR_NO_UNIT": f"{100 + c} NW {r + 1} ST",
                                         "TRUE_SITE_CITY": "MIAMI", "TRUE_SITE_ZIP_CODE": "33142-0000",
                                         "DOR_DESC": rnd.choice(TYPES), "FLOOR_COUNT": rnd.randint(1, 3),
                                         "YEAR_BUILT": rnd.randint(1940, 2020), "BUILDING_HEATED_AREA": rnd.randint(800, 3000)}})
    return {"type": "FeatureCollection",
            "metadata": {"downloaded": "2026-11-29", "demo_spots": demo_parcels.DEMO_SPOTS, "area": demo_parcels.DEMO_AREA},
            "features": feats}


class LocalFileCase(unittest.TestCase):
    doc = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.data_dir = Path(cls.tmp.name)
        if LocalFileCase.doc is None:
            LocalFileCase.doc = synthetic_doc()
        with gzip.open(cls.data_dir / "demo_parcels.geojson.gz", "wt", encoding="utf-8") as fh:
            json.dump(LocalFileCase.doc, fh, separators=(",", ":"))
        # Via the environment: the server re-reads settings (config.reload_env) on each request.
        cls._env = {k: os.environ.get(k) for k in ("DATA_DIR", "PARCEL_PROVIDER")}
        os.environ["DATA_DIR"], os.environ["PARCEL_PROVIDER"] = str(cls.data_dir), "auto"
        config.reload_env()
        parcels._LOCAL.clear()

    @classmethod
    def tearDownClass(cls):
        for k, v in cls._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        config.reload_env()
        parcels._LOCAL.clear()
        cls.tmp.cleanup()


class TestLocalProvider(LocalFileCase):
    def test_auto_uses_the_downloaded_file(self):
        self.assertEqual(parcels.resolve_provider(), "local")
        self.assertEqual(parcels.resolve_provider("sample"), "sample")
        self.assertEqual([d["name"] for d in parcels.demo_locations()], [d["name"] for d in demo_parcels.DEMO_SPOTS])

    def test_records_are_real_and_dated(self):
        c = parcels.find_candidates(25.85, -80.22)[0]
        self.assertFalse(c["sample"])
        self.assertEqual(c["record"]["as_of"], "2026-11-29")
        src = parcels.record_source(c, "2099-01-01")
        self.assertEqual(src["source_id"], parcels.RECORD_SOURCE_LIVE)
        self.assertEqual(src["as_of"], "2026-11-29")  # county download date, not "today"
        self.assertNotIn("SAMPLE", src["text"])

    def test_grid_index_matches_brute_force(self):
        parcels.load_local()
        rnd = random.Random(3)
        doc = LocalFileCase.doc
        for _ in range(15):
            lat, lon = rnd.uniform(SOUTH + 0.001, NORTH - 0.001), rnd.uniform(WEST + 0.001, EAST - 0.001)
            fast = parcels.find_candidates(lat, lon, limit=3)
            brute = []
            for f in doc["features"]:
                ring = [parcels.to_local(lat, lon, la, lo) for lo, la in f["geometry"]["coordinates"][0]]
                d = parcels.distance_to_ring(0, 0, ring)
                if d <= 60:
                    brute.append((d, f["properties"]["FOLIO"]))
            brute.sort()
            self.assertEqual([c["folio"] for c in fast], [b[1] for b in brute[:3]], (lat, lon))

    def test_lookups_are_instant_at_full_size(self):
        t0 = time.perf_counter()
        data = parcels.load_local()
        load_s = time.perf_counter() - t0
        self.assertEqual(len(data["rings"]), 60000)
        self.assertLess(load_s, 15, "loading 60k lots should take a few seconds at most")
        t0 = time.perf_counter()
        for i in range(50):
            parcels.find_candidates(SOUTH + 0.003 * (i % 40) + 0.001, WEST + 0.001 * i + 0.001, heading=0)
        per_lookup_ms = (time.perf_counter() - t0) / 50 * 1000
        self.assertLess(per_lookup_ms, 50, f"{per_lookup_ms:.1f} ms per lookup")

    def test_file_is_read_once(self):
        parcels.load_local()
        with mock.patch.object(parcels.gzip, "open", side_effect=AssertionError("re-read")):
            parcels.find_candidates(25.85, -80.22)
            parcels.search_address("150 NW 10 ST")

    def test_address_search_on_local_data(self):
        hits = parcels.search_address("150 Northwest 10th Street")
        self.assertEqual(hits[0]["address"], "150 NW 10 ST")
        self.assertFalse(hits[0]["sample"])
        self.assertEqual(parcels.search_address("150 NW 1 ST")[0]["address"], "150 NW 1 ST")  # not "NW 10 ST"

    def test_two_outlines_one_property(self):
        two = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"FOLIO": "X1", "TRUE_SITE_ADDR_NO_UNIT": "1 A ST"},
             "geometry": {"type": "Polygon", "coordinates": [[[-80.2200, 25.8500], [-80.2199, 25.8500], [-80.2199, 25.8501], [-80.2200, 25.8500]]]}},
            {"type": "Feature", "properties": {"FOLIO": "X1", "TRUE_SITE_ADDR_NO_UNIT": "1 A ST"},
             "geometry": {"type": "Polygon", "coordinates": [[[-80.2203, 25.8500], [-80.2202, 25.8500], [-80.2202, 25.8501], [-80.2203, 25.8500]]]}}]}
        with mock.patch.object(parcels, "_sample_features", return_value=two["features"]):
            got = parcels.find_candidates(25.85005, -80.22025, provider="sample")
        self.assertEqual(len(got), 1)
        self.assertLess(got[0]["distance_m"], 3)

    def test_outside_the_area_finds_nothing(self):
        self.assertEqual(parcels.find_candidates(25.70, -80.40), [])

    def test_api_reports_local_data(self):
        status, cfg = server.handle_api_get("/api/property/config", {})
        self.assertEqual((status, cfg["provider"], cfg["data_as_of"]), (200, "local", "2026-11-29"))
        with tempfile.TemporaryDirectory() as root:
            status, res = server.handle_api_post("/api/property/lookup",
                                                 {"session_id": "local-1", "lat": 25.85, "lon": -80.22}, Path(root))
            self.assertEqual(status, 200)
            self.assertEqual(res["provider"], "local")
            self.assertFalse(res["sample"])
            status, chat = server.handle_api_post("/api/chat", {
                "session_id": "local-1", "message": "Tell me about this property",
                "property": {"lookup_id": res["lookup_id"], "folio": res["candidates"][0]["folio"]}}, Path(root))
        self.assertEqual(status, 200)
        self.assertEqual(chat["sources"][0]["source_id"], parcels.RECORD_SOURCE_LIVE)
        self.assertFalse(chat["sources"][0]["sample"])
        self.assertTrue(chat["guardrails_passed"], chat["guardrail_notes"])


class TestAddressWords(unittest.TestCase):
    def test_everyday_spellings(self):
        self.assertEqual(parcels._address_tokens("11380 Northwest 27th Avenue"), ["11380", "NW", "27", "AVE"])
        self.assertTrue(parcels._address_matches(["27", "AVE"], "11380 NW 27 AVE"))
        self.assertFalse(parcels._address_matches(["27"], "11380 NW 127 AVE"))


class TestDownloader(unittest.TestCase):
    """The download script against a fake county service."""

    def fake_service(self, total=4500, dupes=True, zip_total=2500, zip_start=3500):
        """Box query: lots 0..total-1. Whole-ZIP query: lots zip_start..zip_start+zip_total-1 (overlaps the box)."""
        calls = []
        owner = {"TRUE_OWNER1": "JANE DOE", "TRUE_MAILING_ADDR1": "1 PRIVATE RD"}

        def fake(url, timeout=15):
            calls.append(url)
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            by_zip = "LIKE" in q.get("where", "")
            count, first = (zip_total, zip_start) if by_zip else (total, 0)
            if q.get("returnCountOnly") == "true":
                return {"count": count}
            off, n = int(q["resultOffset"]), int(q["resultRecordCount"])
            feats = []
            for j in range(off, min(off + n, count)):
                i = first + j
                folio = f"01{i:011d}" if not (dupes and j == off and j) else f"01{i - 1:011d}"  # one dupe per page
                feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[-80.2, 25.8], [-80.199, 25.8], [-80.199, 25.801], [-80.2, 25.8]]]},
                              "properties": {"FOLIO": folio, "TRUE_SITE_ADDR_NO_UNIT": f"{i} NW 1 ST", **owner}})
            return {"type": "FeatureCollection", "features": feats,
                    "properties": {"exceededTransferLimit": off + n < count}}
        return fake, calls

    def test_downloads_all_pages_without_owner_data(self):
        fake, calls = self.fake_service()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(parcels, "_http_json", side_effect=fake):
            out = Path(tmp) / "demo_parcels.geojson.gz"
            summary = demo_parcels.download(out, layer="https://example.test/FeatureServer/0", log=lambda *_: None)
            with gzip.open(out, "rt", encoding="utf-8") as fh:
                doc = json.load(fh)
        self.assertEqual(summary["county_count"], 4500)
        self.assertEqual(summary["zip_count"], 2500)
        # box: lots 0..4499 except 2000 and 4000 (each page start repeats the lot before it). The ZIP pass adds
        # 4500..5999 except 5500 (its own repeated page start) and fills in 4000, which the box pass missed.
        self.assertEqual(summary["count"], 4498 + 1499 + 1)
        self.assertEqual(len([c for c in calls if "resultOffset" in c]), 3 + 2)  # box 2000+2000+500, ZIPs 2000+500
        zip_calls = [c for c in calls if "LIKE" in urllib.parse.unquote_plus(c)]
        self.assertTrue(zip_calls)
        where = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(zip_calls[0]).query))["where"]
        self.assertEqual(where, "TRUE_SITE_ZIP_CODE LIKE '33142%' OR TRUE_SITE_ZIP_CODE LIKE '33147%' OR "
                                "TRUE_SITE_ZIP_CODE LIKE '33169%'")
        self.assertNotIn("geometry=", zip_calls[0])  # whole ZIP codes, not clipped to the box
        for c in calls:
            self.assertNotIn("OWNER", c)
            self.assertNotIn("MAILING", c)
        self.assertNotIn("JANE", json.dumps(doc))
        self.assertNotIn("PRIVATE", json.dumps(doc))
        self.assertEqual(doc["metadata"]["area"], demo_parcels.DEMO_AREA)
        self.assertEqual(len(doc["metadata"]["demo_spots"]), 3)

    def test_incomplete_download_saves_nothing(self):
        fake, _ = self.fake_service()

        def flaky(url, timeout=15):
            d = fake(url, timeout)
            if "resultOffset=2000" in url:
                return {"type": "FeatureCollection", "features": [], "properties": {}}
            return d
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(parcels, "_http_json", side_effect=flaky):
            out = Path(tmp) / "demo_parcels.geojson.gz"
            with self.assertRaises(parcels.ParcelLookupError):
                demo_parcels.download(out, layer="https://example.test/FeatureServer/0", log=lambda *_: None)
            self.assertFalse(out.exists())

    def test_incomplete_zip_pass_saves_nothing(self):
        fake, _ = self.fake_service()

        def flaky(url, timeout=15):
            d = fake(url, timeout)
            if "LIKE" in urllib.parse.unquote_plus(url) and "resultOffset=2000" in url:
                return {"type": "FeatureCollection", "features": [], "properties": {}}
            return d
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(parcels, "_http_json", side_effect=flaky):
            out = Path(tmp) / "demo_parcels.geojson.gz"
            with self.assertRaises(parcels.ParcelLookupError):
                demo_parcels.download(out, layer="https://example.test/FeatureServer/0", log=lambda *_: None)
            self.assertFalse(out.exists())

    def test_demo_area_covers_both_campuses_and_brownsville(self):
        for spot in demo_parcels.DEMO_SPOTS:
            self.assertTrue(WEST <= spot["lon"] <= EAST and SOUTH <= spot["lat"] <= NORTH, spot["name"])
        # North Campus box: 3 miles (4.83 km) north and east of the campus
        nc = demo_parcels.DEMO_SPOTS[0]
        self.assertGreaterEqual((NORTH - nc["lat"]) * parcels.M_PER_DEG_LAT, 4800)
        east_m = (EAST - nc["lon"]) * parcels.M_PER_DEG_LON_EQ * math.cos(math.radians(nc["lat"]))
        self.assertGreaterEqual(east_m, 4800)


if __name__ == "__main__":
    unittest.main()
