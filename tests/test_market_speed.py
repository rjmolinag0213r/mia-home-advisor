"""Market Speed tab, chat tool and offline answers (added 2026-11-29).

Uses a tiny fixture in a temp DATA_DIR, plus sanity checks on the real data/market_speed.json.
"""
import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import llm
from advisor import agent, guardrails, market_speed, tools
from ui import server

REAL_FILE = Path(__file__).resolve().parents[1] / "data" / "market_speed.json"

FIXTURE = {
    "source_id": "redfin_market_speed", "source_name": "Redfin Housing Market Tracker",
    "source_url": "https://www.redfin.com/news/data-center/", "as_of": "2026-11-29",
    "current_window": "Jul–Sep 2026", "forecast_window": "Oct–Dec 2026", "threshold_days": 75,
    "model": {"name": "Blend: LR + MLP + LSTM ensembles", "feature_set": "extended", "device": "GPU",
              "seeds": 20, "test_roc_auc_mar_apr_2026": 0.857, "test_accuracy_mar_apr_2026": 0.749,
              "test_ece_mar_apr_2026": 0.056, "mean_test_roc_auc_3_periods": 0.838,
              "project3_mlp_test_roc_auc": 0.836, "project3_mlp_mean_test_roc_auc_3_periods": 0.815},
    "zip_count": 2,
    "zips": {
        "33127": {"zip": "33127", "county": "Miami-Dade", "probability_fast": 0.158, "outlook": "likely slow",
                  "current": {"median_sale_price": 599849.0, "median_days_on_market": 92.0, "homes_sold": 32.0,
                              "sale_to_list_pct": 95.0, "months_of_supply": 9.0, "inventory": 93.0,
                              "pct_active_with_price_drops": 28.5},
                  "history": [{"window": "Jun–Aug 2026", "days_on_market": 117.0},
                              {"window": "Jul–Sep 2026", "days_on_market": 92.0}]},
        "33142": {"zip": "33142", "county": "Miami-Dade", "probability_fast": 0.812, "outlook": "likely fast",
                  "current": {"median_sale_price": 455000.0, "median_days_on_market": 58.0, "homes_sold": 41.0,
                              "sale_to_list_pct": 97.4, "months_of_supply": 4.1, "inventory": 60.0,
                              "pct_active_with_price_drops": 18.0},
                  "history": []},
    },
}


class WithFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        (Path(self.tmp.name) / "market_speed.json").write_text(json.dumps(FIXTURE), encoding="utf-8")
        self.patches = [mock.patch.object(config, "DATA_DIR", Path(self.tmp.name)),
                        mock.patch.object(llm, "available", return_value=False)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class TestLookup(WithFixture):
    def test_found_and_not_found(self):
        hit = market_speed.lookup("33127")
        self.assertTrue(hit["found"])
        self.assertEqual(hit["outlook"], "likely slow")
        self.assertEqual(hit["forecast_window"], "Oct–Dec 2026")
        self.assertFalse(market_speed.lookup("33999")["found"])

    def test_missing_file_is_not_an_error(self):
        with mock.patch.object(config, "DATA_DIR", Path(self.tmp.name) / "nothing-here"):
            self.assertFalse(market_speed.lookup("33127")["found"])
            self.assertEqual(market_speed.overview(), {"available": False})

    def test_find_zip_only_matches_south_florida(self):
        self.assertEqual(market_speed.find_zip("How fast do homes sell in 33127?"), "33127")
        self.assertIsNone(market_speed.find_zip("I make $90,210 a year"))


class TestApi(WithFixture):
    def test_overview_and_one_zip(self):
        status, body = server.handle_api_get("/api/market-speed", {})
        self.assertEqual(status, 200)
        self.assertEqual(body["zip_count"], 2)
        self.assertNotIn("history", body["zips"][0])
        status, body = server.handle_api_get("/api/market-speed", {"zip": ["33142"]})
        self.assertEqual((status, body["outlook"]), (200, "likely fast"))

    def test_bad_zip_is_rejected(self):
        status, body = server.handle_api_get("/api/market-speed", {"zip": ["abc"]})
        self.assertEqual(status, 400)


class TestChat(WithFixture):
    def test_speed_question_gets_a_cited_offline_answer(self):
        adv = agent.Advisor()
        answer = adv.ask("How fast do homes sell in 33127?")
        self.assertEqual(adv.trace["intent"], "market_stats")
        self.assertEqual(adv.trace["sources"][0]["source_id"], market_speed.SOURCE_ID)
        self.assertIn("16% chance", answer)
        self.assertIn("[1]", answer)
        self.assertEqual(guardrails.check(answer, adv.trace["evidence"], "market_stats"), [])

    def test_chat_api_passes_the_guardrails(self):
        server.get_advisor("speed-api", reset=True)
        with tempfile.TemporaryDirectory() as tmp:
            status, body = server.handle_api_post("/api/chat", {"session_id": "speed-api",
                                                                "message": "Is 33142 a fast market?"}, Path(tmp))
        self.assertEqual(status, 200)
        self.assertTrue(body["guardrails_passed"], body["guardrail_notes"])
        self.assertEqual(body["sources"][0]["source_id"], market_speed.SOURCE_ID)

    def test_tool_is_registered_and_short(self):
        self.assertIn("get_market_speed", [t["function"]["name"] for t in tools.TOOLS])
        res = tools.call_tool("get_market_speed", {"zip": "33127"}, {})
        self.assertTrue(res["found"])
        self.assertNotIn("history", res)

    def test_property_note_goes_before_the_disclaimer(self):
        entry = market_speed.lookup("33127")
        text = market_speed.add_property_note("Record facts [1].\n\n" + agent.DISCLAIMER_TEXT, entry, 3,
                                              agent.DISCLAIMER_TEXT)
        self.assertTrue(text.endswith(agent.DISCLAIMER_TEXT))
        self.assertIn("[3]", text)


@unittest.skipUnless(REAL_FILE.exists(), "data/market_speed.json not built")
class TestRealForecastFile(unittest.TestCase):
    def test_forecasts_are_well_formed(self):
        data = json.loads(REAL_FILE.read_text(encoding="utf-8"))
        self.assertGreater(data["zip_count"], 100)
        for z, e in data["zips"].items():
            self.assertRegex(z, r"^33[0-4]\d{2}$")
            p = e["probability_fast"]
            self.assertTrue(0 <= p <= 1, z)
            expected = "likely fast" if p >= 0.65 else "likely slow" if p <= 0.35 else "toss-up"
            self.assertEqual(e["outlook"], expected, z)
        m = data["model"]
        self.assertGreaterEqual(m["test_roc_auc_mar_apr_2026"], m["project3_mlp_test_roc_auc"] - 0.02)


if __name__ == "__main__":
    unittest.main()
