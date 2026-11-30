"""Satellite view behind the lot picker (added 2026-11-30): only real lots in SATELLITE_ZIPS get it.

Offline: the county aerial is loaded by the phone, never by these tests.
"""
import os
os.environ["MIA_OFFLINE"] = "1"
import unittest
from pathlib import Path

import config
from advisor import parcels, property_lookup
from ui import server

STATIC = Path(server.STATIC_DIR)


def lot(zip_code: str, sample: bool = False) -> dict:
    return {"sample": sample, "record": {"zip": zip_code}, "lat": 25.82, "lon": -80.24}


class TestSatelliteZips(unittest.TestCase):
    def setUp(self):
        self.saved = config.SATELLITE_ZIPS

    def tearDown(self):
        config.SATELLITE_ZIPS = self.saved

    def test_default_demo_zips(self):
        config.SATELLITE_ZIPS = "33142,33147,33169"
        self.assertEqual(parcels.satellite_zips(), ["33142", "33147", "33169"])

    def test_setting_is_cleaned_and_empty_turns_it_off(self):
        config.SATELLITE_ZIPS = " 33147 , bad, 33142-1234,,"
        self.assertEqual(parcels.satellite_zips(), ["33142", "33147"])
        config.SATELLITE_ZIPS = ""
        self.assertEqual(parcels.satellite_zips(), [])
        self.assertFalse(parcels.satellite_for([lot("33142")]))

    def test_only_real_lots_in_those_zips(self):
        config.SATELLITE_ZIPS = "33142,33147,33169"
        self.assertTrue(parcels.satellite_for([lot("33167"), lot("33147")]))  # one lot in a satellite ZIP is enough
        self.assertFalse(parcels.satellite_for([lot("33167"), lot("33132")]))  # North Campus / Wolfson ZIPs
        self.assertFalse(parcels.satellite_for([lot("33142", sample=True)]))  # hand-made SAMPLE lots: no aerial
        self.assertFalse(parcels.satellite_for([]))


class TestSatelliteApi(unittest.TestCase):
    def setUp(self):
        self.saved = (config.SATELLITE_ZIPS, config.PARCEL_PROVIDER)
        config.PARCEL_PROVIDER = "sample"

    def tearDown(self):
        config.SATELLITE_ZIPS, config.PARCEL_PROVIDER = self.saved

    def test_config_says_where_the_imagery_comes_from(self):
        os.environ["SATELLITE_ZIPS"] = "33142,33147,33169"
        os.environ["PARCEL_PROVIDER"] = "sample"
        try:
            status, cfg = server.handle_api_get("/api/property/config", {})
        finally:
            os.environ.pop("SATELLITE_ZIPS", None)
        self.assertEqual(status, 200)
        sat = cfg["satellite"]
        self.assertEqual(sat["zips"], ["33142", "33147", "33169"])
        self.assertTrue(sat["url"].startswith("https://gisweb.miamidade.gov/") and sat["url"].endswith("/export"))
        self.assertIn("Miami-Dade County", sat["attribution"])
        self.assertEqual(sat["m_per_deg_lat"], parcels.M_PER_DEG_LAT)

    def test_lookup_and_search_return_the_map_origin(self):
        r = property_lookup.lookup("sat-session", 25.77760, -80.18980, heading=0)
        self.assertEqual(r["origin"], {"lat": 25.7776, "lon": -80.1898})  # lot outlines are metres from here
        self.assertFalse(r["satellite"])                                  # sample lots never get the aerial
        s = property_lookup.search("sat-session", "105 NE Sample")
        first = s["candidates"][0]
        self.assertEqual(s["origin"], {"lat": first["lat"], "lon": first["lon"]})  # search maps centre on lot 1
        empty = property_lookup.search("sat-session", "99999 Nowhere Blvd")
        self.assertIsNone(empty["origin"])
        self.assertFalse(empty["satellite"])

    def test_phone_map_draws_the_aerial_with_attribution(self):
        js = (STATIC / "property-lookup.js").read_text(encoding="utf-8")
        for needle in ("function satelliteImage(", "bboxSR=4326&imageSR=4326", 'preserveAspectRatio="none"',
                       'addEventListener("error"', "satFailed", "sat.attribution", 'data-act="satellite"'):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
