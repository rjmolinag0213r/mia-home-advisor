"""Market-number extraction + Gate 5 cross-source check (bugs fixed 2026-11-17).

Before: "single-family median $650,000 … condominium …" was stored as a condo price, a national source quoting
Miami figures stored them as U.S. numbers, and Gate 5 never compared "2026-10" with "2026-10-20".
"""
import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import tempfile
import unittest
from pathlib import Path

from audit import gates, llm_assist, pipeline
from storage import db

LINE = ("Across Miami-Dade County, single-family median sale price is $650,000 with 4.2 months of supply, "
        "while condominium median sale price stood at $420,000 with 8.4 months of supply.")


def _by(stats):
    return {(s["geo"], s["property_type"], s["metric"]): s["value"] for s in stats}


class TestExtractor(unittest.TestCase):
    def test_each_number_gets_the_property_type_written_before_it(self):
        got = _by(llm_assist.extract_stats_rules(LINE, "miami_dade", "2026-10"))
        self.assertEqual(got[("miami_dade", "single_family", "median_sale_price")], 650000)
        self.assertEqual(got[("miami_dade", "single_family", "months_supply")], 4.2)
        self.assertEqual(got[("miami_dade", "condo", "median_sale_price")], 420000)
        self.assertEqual(got[("miami_dade", "condo", "months_supply")], 8.4)

    def test_national_source_quoting_miami_is_stored_as_miami(self):
        got = _by(llm_assist.extract_stats_rules(LINE, "us", "2026"))
        self.assertTrue(all(k[0] == "miami_dade" for k in got))

    def test_mortgage_rates_stay_national(self):
        got = _by(llm_assist.extract_stats_rules("The 30-year fixed-rate mortgage averaged 7.32% this week in Miami.", "us", "2026-10-22"))
        self.assertEqual(got[("us", "all", "rate_30y_fixed")], 7.32)


class TestGate5MonthMatching(unittest.TestCase):
    SOURCE = {"id": "dash", "tier": 3}
    TIER1 = {("miami_dade", "condo", "median_dom", "2026-10-20"): 54.0}

    def stat(self, value):
        return [{"geo": "miami_dade", "property_type": "condo", "metric": "median_dom", "period": "2026-10",
                 "value": value, "unit": "days", "quote": f"condo median days on market of {value:g} days"}]

    def test_conflict_with_tier1_in_same_month_is_flagged(self):
        s = self.stat(62)
        result, accepted = gates.gate_numeric(self.SOURCE, s, s[0]["quote"], {}, tier1=self.TIER1)
        self.assertEqual(result.outcome, "FLAG")
        self.assertEqual(accepted, [])

    def test_agreeing_number_passes(self):
        s = self.stat(54)
        result, accepted = gates.gate_numeric(self.SOURCE, s, s[0]["quote"], {}, tier1=self.TIER1)
        self.assertEqual(result.outcome, "PASS")
        self.assertEqual(len(accepted), 1)


def _chunk(source_id, tier, text, as_of):
    return {"chunk_id": f"{source_id}__00", "source_id": source_id, "tier": tier, "category": "market",
            "topic": ["market"], "geo": ["miami-dade"], "property_type": ["all"], "buyer_stage": ["research"],
            "freshness_basis": "published", "as_of": as_of, "fetched_at": f"{as_of}T00:00:00Z", "url": "",
            "title": source_id, "section": "", "section_title": "", "audit_status": "PASS", "confidence": "high",
            "text_hash": f"sha256:{source_id}", "text": text}


class TestRecheckStats(unittest.TestCase):
    def test_recheck_relabels_and_drops_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db.promote_chunk(_chunk("miami_realtors_monthly", 1,
                                    "For condo and townhouse properties in Miami-Dade County, the median sale price was "
                                    "$420,000. Condo median days on market was 54 days.", "2026-10-20"), root)
            db.promote_chunk(_chunk("momentum_realty_dashboard", 3,
                                    "Miami-Dade condominiums report median days on market of 62 days.", "2026-10"), root)
            # the old, mislabeled row that the bug produced
            db.upsert_stats([{"source_id": "momentum_realty_dashboard", "tier": 3, "geo": "miami_dade",
                              "property_type": "condo", "metric": "median_dom", "period": "2026-10", "value": 62.0,
                              "unit": "days", "as_of": "2026-10", "quote": "", "chunk_id": "x", "tags": ""}], root)
            report = pipeline.recheck_stats(root)
            rows = {(r["source_id"], r["metric"]): r["value"] for r in db.all_stats(root)}
            self.assertEqual(rows[("miami_realtors_monthly", "median_dom")], 54.0)
            self.assertNotIn(("momentum_realty_dashboard", "median_dom"), rows)  # conflict removed
            mom = next(r for r in report if r["source_id"] == "momentum_realty_dashboard")
            self.assertTrue(any("conflict" in n for n in mom["gate5_notes"]))
            self.assertTrue(list((root / "reports").glob("stats_recheck_*.json")))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db.promote_chunk(_chunk("momentum_realty_dashboard", 3,
                                    "Miami-Dade condominiums report median days on market of 62 days.", "2026-10"), root)
            before = db.all_stats(root)
            pipeline.recheck_stats(root, dry_run=True)
            self.assertEqual(db.all_stats(root), before)
            self.assertFalse((root / "reports").exists())


class TestSampleLabels(unittest.TestCase):
    """Hand-made demo files are marked "sample": true and labeled in the app (2026-11-17)."""

    def test_only_local_demo_files_are_marked_sample(self):
        from manifest.validate import load_sources
        for s in load_sources():
            self.assertEqual(bool(s.get("sample")), bool(s.get("local_path")), s["id"])
        ids = {s["id"] for s in load_sources() if s.get("sample")}
        self.assertIn("miami_realtors_monthly", ids)
        self.assertNotIn("freddie_pmms", ids)      # real fetch
        self.assertNotIn("fl_statute_718", ids)    # real statute text

    def test_public_info_lists_sample_sources(self):
        from ui import server
        with tempfile.TemporaryDirectory() as tmp:
            _, info = server.handle_api_get("/api/public", {}, Path(tmp))
        self.assertIn("miami_realtors_monthly", info["sample_sources"])
        self.assertNotIn("fl_statute_475", info["sample_sources"])

    def test_offline_market_answer_says_sample(self):
        from unittest import mock
        import llm
        from advisor import agent
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db.upsert_stats([{"source_id": "miami_realtors_monthly", "tier": 1, "geo": "miami_dade",
                              "property_type": "condo", "metric": "median_sale_price", "period": "2026-10-20",
                              "value": 420000.0, "unit": "USD", "as_of": "2026-10-20",
                              "quote": "the median sale price was $420,000", "chunk_id": "x", "tags": ""}], root)
            real_query = db.query_stat  # keep the original: the patch below replaces db.query_stat itself

            def query_in_temp_db(geo, property_type, metric, period="latest", root_arg=None):
                return real_query(geo, property_type, metric, period, root)

            with mock.patch.object(llm, "available", return_value=False), \
                    mock.patch.object(db, "query_stat", query_in_temp_db):
                answer = agent.Advisor().ask("What is the median condo price in Miami-Dade?")
        self.assertIn("sample file", answer)


if __name__ == "__main__":
    unittest.main()
