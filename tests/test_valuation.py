"""Comparable-sales estimate (advisor/valuation.py) + max-offer calculator (advisor/tools.max_offer).

A synthetic neighbourhood with known prices checks every rule exactly; one test re-runs the accuracy backtest
on the real demo-area file (skipped when it isn't there) so the numbers MIA quotes can't go stale silently.
"""
import os
os.environ["MIA_OFFLINE"] = "1"
import gzip
import json
import random
import statistics
import tempfile
import unittest
from pathlib import Path

import config
from advisor import parcels, property_lookup, tools, valuation
from ui import server

LAT0, LON0 = 25.8300, -80.2200
REAL_FILE = config.ROOT / "data" / "demo_parcels.geojson.gz"


def lot(n, dx, dy, props, size=0.00012):
    """A square lot dx/dy degrees from the centre."""
    x, y = LON0 + dx, LAT0 + dy
    ring = [[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]]
    base = {"FOLIO": f"T{n:05d}", "TRUE_SITE_ADDR_NO_UNIT": f"{100 + n} NW TEST ST", "TRUE_SITE_ZIP_CODE": "33142"}
    return {"type": "Feature", "properties": {**base, **props}, "geometry": {"type": "Polygon", "coordinates": [ring]}}


def neighbourhood():
    rnd = random.Random(1)
    feats = [lot(0, 0, 0, {"DOR_DESC": "SINGLE FAMILY - GENERAL", "BUILDING_HEATED_AREA": 1500, "YEAR_BUILT": 1960,
                           "DOS_1": "20250301", "PRICE_1": 999999})]                        # the subject
    n = 1
    for k in range(30):                                                                      # 30 market sales at $300-$400/sqft
        area = rnd.randint(1200, 1800)
        ppsf = 300 + (k % 11) * 10
        feats.append(lot(n, rnd.uniform(-0.005, 0.005), rnd.uniform(-0.005, 0.005),
                         {"DOR_DESC": "SINGLE FAMILY - GENERAL", "BUILDING_HEATED_AREA": area, "DOS_1": "20250815",
                          "PRICE_1": ppsf * area}))
        n += 1
    for k in range(12):                                                                      # $100 family transfers
        feats.append(lot(n, rnd.uniform(-0.004, 0.004), rnd.uniform(-0.004, 0.004),
                         {"DOR_DESC": "SINGLE FAMILY - GENERAL", "BUILDING_HEATED_AREA": 1500, "DOS_1": "20250901",
                          "PRICE_1": 100}))
        n += 1
    for k in range(2):                                                                       # wild outliers
        feats.append(lot(n, 0.001 * (k + 1), 0.001, {"DOR_DESC": "SINGLE FAMILY - GENERAL",
                                                      "BUILDING_HEATED_AREA": 1500, "DOS_1": "20250901",
                                                      "PRICE_1": 3_000_000}))
        n += 1
    for k in range(10):                                                                      # other types and old sales
        props = [{"DOR_DESC": "CONDOMINIUM", "CONDO_FLAG": "Y"}, {"DOR_DESC": "STORE : RETAIL OUTLET"}][k % 2]
        feats.append(lot(n, 0.002, -0.002 + k * 0.0003, {**props, "BUILDING_HEATED_AREA": 1500, "DOS_1": "20250901",
                                                          "PRICE_1": 900_000}))
        n += 1
    feats.append(lot(n, 0.003, 0.003, {"DOR_DESC": "SINGLE FAMILY - GENERAL", "BUILDING_HEATED_AREA": 1500,
                                       "DOS_1": "20190101", "PRICE_1": 2_000_000}))         # too old
    n += 1
    feats.append(lot(n, -0.003, 0.003, {"DOR_DESC": "SINGLE FAMILY - GENERAL", "BUILDING_HEATED_AREA": 4000,
                                        "DOS_1": "20250901", "PRICE_1": 4_000_000}))        # far too big
    feats.append(lot(n + 1, 0.0005, 0.0005, {"DOR_DESC": "CONDOMINIUM", "CONDO_FLAG": "Y", "BUILDING_HEATED_AREA": 900}))
    feats.append(lot(n + 2, -0.0005, 0.0005, {"DOR_DESC": "SINGLE FAMILY - GENERAL"}))      # no living area
    return {"type": "FeatureCollection", "metadata": {"downloaded": "2026-11-29"}, "features": feats}


class SyntheticArea(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with gzip.open(Path(cls.tmp.name) / "demo_parcels.geojson.gz", "wt", encoding="utf-8") as fh:
            json.dump(neighbourhood(), fh)
        cls._env = {k: os.environ.get(k) for k in ("DATA_DIR", "PARCEL_PROVIDER")}
        os.environ["DATA_DIR"], os.environ["PARCEL_PROVIDER"] = cls.tmp.name, "local"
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

    def subject(self, folio="T00000"):
        return next(c for c in parcels.search_address(f"{100 + int(folio[1:])} NW TEST ST") if c["folio"] == folio)


class TestEstimate(SyntheticArea):
    def test_estimate_uses_only_market_sales_of_the_same_type(self):
        e = valuation.estimate(self.subject())
        self.assertEqual(e["status"], "ok")
        self.assertEqual(e["excluded_non_market"], 12)              # the $100 transfers
        self.assertLessEqual(e["n_comps"], 30)                      # outliers, condos, stores, old/big sales out
        for c in e["comps"]:
            self.assertNotEqual(c["folio"], "T00000")              # never its own sale
            self.assertTrue(250 <= c["ppsf"] <= 450, c)
        self.assertTrue(300 <= e["ppsf_median"] <= 400)
        self.assertLessEqual(e["value_low"], e["value_mid"])
        self.assertLessEqual(e["value_mid"], e["value_high"])
        self.assertEqual(e["since"], "2024-11")

    def test_value_math(self):
        e = valuation.estimate(self.subject())
        # value = living area x median comp price per sq ft (exact median, before rounding for display)
        sales, _ = valuation._sales_near(self.subject()["lat"], self.subject()["lon"], e["radius_m"],
                                         "single_family", e["since"], "T00000", None)
        comps = valuation._trim_outliers([s for s in sales if abs(s["sqft"] - 1500) <= e["size_band"] * 1500]
                                         [:valuation.MAX_COMPS])
        self.assertEqual(e["value_mid"], valuation._round_k(statistics.median(c["ppsf"] for c in comps) * 1500))

    def test_types_without_an_estimate(self):
        cands = parcels.find_candidates(LAT0 + 0.0005 + 0.00006, LON0 + 0.0005 + 0.00006, radius_m=5)
        self.assertEqual(valuation.estimate(cands[0])["status"], "not_supported")
        cands = parcels.find_candidates(LAT0 + 0.0005 + 0.00006, LON0 - 0.0005 + 0.00006, radius_m=5)
        self.assertEqual(valuation.estimate(cands[0])["status"], "no_living_area")

    def test_too_few_sales(self):
        far = {"record": {"property_type": "single_family", "living_area_sqft": 1500, "folio": "X",
                          "as_of": "2026-11-29"}, "lat": 25.95, "lon": -80.30}
        e = valuation.estimate(far)
        self.assertEqual(e["status"], "not_enough_sales")
        self.assertFalse(any(ch.isdigit() for ch in valuation.lines(e)[0]))  # no uncited numbers in the answer

    def test_source_text_has_every_number_it_shows(self):
        e = valuation.estimate(self.subject())
        text = valuation.source_text(e)
        for line in valuation.lines(e):
            self.assertIn(line.rstrip("."), text)
        self.assertIn("not an appraisal", text)
        self.assertIn("Estimate check", text)

    def test_chat_answer_and_offer_inputs(self):
        with tempfile.TemporaryDirectory() as root:
            status, res = server.handle_api_post("/api/property/search",
                                                 {"session_id": "val-1", "query": "100 NW TEST ST"}, Path(root))
            self.assertEqual(status, 200)
            status, chat = server.handle_api_post("/api/chat", {
                "session_id": "val-1", "message": "Tell me about this property",
                "property": {"lookup_id": res["lookup_id"], "folio": "T00000"}}, Path(root))
        self.assertEqual(status, 200)
        ids = [s["source_id"] for s in chat["sources"]]
        self.assertEqual(ids[:2], [parcels.RECORD_SOURCE_LIVE, valuation.SOURCE_ID])
        self.assertIn("Estimated value from nearby sales [2]", chat["answer"])
        self.assertIn("Offer calculator", chat["answer"])
        self.assertTrue(chat["guardrails_passed"], chat["guardrail_notes"])
        offer = chat["offer_inputs"]
        self.assertTrue(offer["value_low"] <= offer["value_mid"] <= offer["value_high"])
        self.assertEqual(offer["zip"], "33142")
        self.assertGreaterEqual(offer["suggested_holding_months"], 5)


class TestMaxOffer(unittest.TestCase):
    def test_profit_comes_out_exactly_at_the_target(self):
        r = tools.max_offer(500_000, 60_000, buy_closing_pct=2, sell_cost_pct=8, holding_months=7,
                            monthly_holding=1500, profit_pct=10)
        profit = 500_000 - r["max_offer"] - r["buy_closing_costs"] - r["repairs"] - r["holding_costs"] - r["selling_costs"]
        self.assertAlmostEqual(profit, r["target_profit"], places=1)
        self.assertEqual(r["target_profit"], 50_000)
        self.assertEqual(r["rule_of_70"], 290_000)
        self.assertTrue(r["deal_works"])

    def test_a_deal_that_cannot_work(self):
        r = tools.max_offer(200_000, 250_000)
        self.assertFalse(r["deal_works"])
        self.assertEqual(r["max_offer"], 0)

    def test_bad_inputs(self):
        for kwargs in ({"value": 0, "repairs": 0}, {"value": 1, "repairs": -5}, {"value": 1, "repairs": 0, "profit_pct": 90},
                       {"value": 1, "repairs": 0, "holding_months": 100}):
            with self.assertRaises(ValueError):
                tools.max_offer(**kwargs)

    def test_api_and_llm_tool(self):
        with tempfile.TemporaryDirectory() as root:
            status, body = server.handle_api_post("/api/tools/calculate", {"tool": "max_offer", "args": {
                "value": 500000, "repairs": 60000}}, Path(root))
            self.assertEqual(status, 200)
            self.assertGreater(body["result"]["max_offer"], 0)
            status, _ = server.handle_api_post("/api/tools/calculate", {"tool": "max_offer", "args": {
                "value": 500000, "repairs": -1}}, Path(root))
            self.assertEqual(status, 400)
        self.assertIn("max_offer", [t["function"]["name"] for t in tools.TOOLS])
        self.assertEqual(tools.call_tool("max_offer", {"value": 500000, "repairs": 0}, {})["deal_works"], True)


@unittest.skipUnless(REAL_FILE.is_file(), "real demo-area file not present")
class TestRealDataBacktest(unittest.TestCase):
    """Re-checks valuation.BACKTEST (the accuracy MIA quotes) on 120 real recent sales."""

    @classmethod
    def setUpClass(cls):
        cls._env = {k: os.environ.get(k) for k in ("DATA_DIR", "PARCEL_PROVIDER")}
        os.environ.pop("DATA_DIR", None)
        os.environ["PARCEL_PROVIDER"] = "local"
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

    def test_quoted_accuracy_still_holds(self):
        d = parcels.load_local()
        sold = [i for i, a in enumerate(d["attrs"]) if parcels.property_type(a) == "single_family"
                and (parcels._sale_date(a.get("DOS_1")) or "") >= "2025-06"
                and (parcels._num(a.get("PRICE_1")) or 0) >= 100000
                and 700 <= (parcels._num(a.get("BUILDING_HEATED_AREA")) or 0) <= 3500]
        errs, hits = [], 0
        for i in random.Random(5).sample(sold, 120):
            lo, la = parcels.centroid(d["rings"][i])
            c = next(c for c in parcels.find_candidates(la, lo, radius_m=5) if c["folio"] == d["attrs"][i]["FOLIO"])
            e = valuation.estimate(c)
            if e["status"] != "ok":
                continue
            price = float(d["attrs"][i]["PRICE_1"])
            errs.append(abs(e["value_mid"] - price) / price)
            hits += e["value_low"] <= price <= e["value_high"]
        self.assertGreater(len(errs), 100)
        self.assertLessEqual(statistics.median(errs) * 100, valuation.BACKTEST["median_error_pct"] + 5)
        self.assertGreaterEqual(hits / len(errs) * 100, valuation.BACKTEST["range_hit_pct"] - 10)


if __name__ == "__main__":
    unittest.main()
