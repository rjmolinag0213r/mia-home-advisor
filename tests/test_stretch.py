import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import tempfile
import unittest
from datetime import date
from pathlib import Path

from advisor import retrieval
from audit import gates, llm_assist
from ingest import discover
from ops import scheduler
from storage import db, graph, index


class HistoryAndStatsTest(unittest.TestCase):
    def test_chunks_as_of_and_chunk_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = {
                "chunk_id": "fl_statute_475::475.01::0",
                "source_id": "fl_statute_475",
                "url": "https://example.test",
                "tier": 1,
                "category": "law",
                "geo": "florida",
                "section": "475.01",
                "title": "Definitions",
                "as_of": "2025",
                "as_of_source": "parsed",
                "fetched_at": "2025-10-01T00:00:00Z",
                "last_verified_at": "2025-10-01T00:00:00Z",
                "version": 1,
                "text_hash": "sha256:v1",
                "embed_model": "none",
                "license": "public_domain",
                "numeric": False,
                "tags": "",
                "latest": True,
                "superseded_by": "",
                "text": "F.S. 475.01 — Definitions\nOld definition v1.",
            }
            db.promote_chunk(base, tmp)
            v2 = base | {
                "as_of": "2026",
                "fetched_at": "2026-10-01T00:00:00Z",
                "text_hash": "sha256:v2",
                "text": "F.S. 475.01 — Definitions\nUpdated definition v2.",
            }
            db.promote_chunk(v2, tmp)

            hist = db.chunk_history("fl_statute_475::475.01::0", tmp)
            self.assertEqual(len(hist), 2)
            self.assertEqual((hist[0]["version"], hist[0]["latest"]), (2, True))
            self.assertEqual((hist[1]["version"], hist[1]["latest"]), (1, False))

            as_of_2025 = db.chunks_as_of("2025", tmp)
            self.assertEqual(len(as_of_2025), 1)
            self.assertIn("Old definition v1", as_of_2025[0]["text"])

            idx_2025 = index.load(tmp, as_of="2025")
            hits = retrieval.search_knowledge("definition", "legal", index=idx_2025)
            self.assertIn("Old definition v1", hits[0]["text"])

    def test_tier1_stats_cross_source_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            db.upsert_stats([{
                "source_id": "miami_realtors_monthly", "tier": 1, "geo": "miami_dade",
                "property_type": "condo", "metric": "median_sale_price", "period": "2026-09",
                "value": 470000, "unit": "USD", "as_of": "2026-09", "quote": "q", "chunk_id": "c", "tags": ""
            }], tmp)
            t1 = db.tier1_stats(tmp)
            self.assertEqual(t1[("miami_dade", "condo", "median_sale_price", "2026-09")], 470000.0)
            src_t3 = {"id": "pbp", "tier": 3, "numeric": True}
            text = "The median sale price for condos was $412,000 in September 2026."
            stat = {"geo": "miami_dade", "property_type": "condo", "metric": "median_sale_price",
                    "period": "2026-09", "value": 412000, "unit": "USD", "quote": text}
            res, accepted = gates.gate_numeric(src_t3, [stat], text, {}, tier1=t1)
            self.assertEqual((res.outcome, res.rule, accepted), ("FLAG", "conflict", []))


class LlmAssistFallbackTest(unittest.TestCase):
    def test_pmms_lookback_rate_does_not_overwrite_current_rate(self):
        line = ("The 30-year fixed-rate mortgage averaged 7.32% as of October 22, 2026, down from last week "
                "when it averaged 7.40%. A year ago at this time, the 30-year FRM averaged 6.19%.")
        stats = llm_assist.extract_stats_rules(line, "us", "2026-10-22")
        self.assertEqual(len(stats), 1)
        self.assertAlmostEqual(stats[0]["value"], 7.32)

    def test_extended_metrics_extracted_by_rules(self):
        text = (
            "Condo closed sales reached 1,240 in September.\n"
            "Single-family active inventory stood at 4,510.\n"
            "Median days on market for condos was 48."
        )
        stats = llm_assist.extract_stats_rules(text, "miami_dade", "2026-09")
        by_metric = {s["metric"]: s for s in stats}
        self.assertEqual(by_metric["closed_sales"]["value"], 1240.0)
        self.assertEqual(by_metric["active_inventory"]["value"], 4510.0)
        self.assertEqual(by_metric["median_dom"]["value"], 48.0)

    def test_narrate_report_rules_fallback(self):
        summary = {"source_id": "fl_statute_475", "tier": 1, "chunks": 10,
                   "counts": {"PASS": 8, "PASS_TAGGED": 1, "SKIP": 1, "FLAG": 0, "FAIL": 0},
                   "stats_stored": 2, "flag_storm": False}
        nar = llm_assist.narrate_report(summary, use_llm=False)
        self.assertIn("9 promoted", nar)
        self.assertIn("2 grounded market statistic(s)", nar)


class GraphTest(unittest.TestCase):
    def test_citation_extraction_and_expansion(self):
        c1 = {"chunk_id": "fl_statute_718::718.103(28)::0", "source_id": "fl_statute_718", "section": "718.103(28)",
              "category": "law", "tier": 1, "text_hash": "h1", "as_of": "2026", "url": "u",
              "text": "F.S. 718.103(28) — SIRS\nStudy performed as required under s. 718.112(2)(g)."}
        c2 = {"chunk_id": "fl_statute_718::718.112(2)(g)::0", "source_id": "fl_statute_718", "section": "718.112(2)(g)",
              "category": "law", "tier": 1, "text_hash": "h2", "as_of": "2026", "url": "u",
              "text": "F.S. 718.112(2)(g) — Structural integrity reserve study requirements."}
        idx = index.HybridIndex([c1, c2])
        expanded = graph.expand_citations([c1], idx)
        self.assertEqual(len(expanded), 1)
        self.assertEqual(expanded[0]["chunk_id"], c2["chunk_id"])

    def test_build_and_export_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = {"chunk_id": "fl_statute_475::475.278::0", "source_id": "fl_statute_475", "section": "475.278",
                  "title": "Authorized brokerage relationships", "category": "law", "tier": 1, "geo": "florida",
                  "text_hash": "h1", "as_of": "2026", "as_of_source": "parsed", "fetched_at": "2026-10-24T00:00:00Z",
                  "last_verified_at": "2026-10-24T00:00:00Z", "version": 1, "embed_model": "none",
                  "license": "public_domain", "numeric": False, "tags": "", "latest": True, "superseded_by": "",
                  "url": "u", "text": "F.S. 475.278 — Relationships\nSee s. 475.01 for transaction broker."}
            c2 = c1 | {"chunk_id": "fl_statute_475::475.01::0", "section": "475.01", "title": "Definitions",
                       "text_hash": "h2", "text": "F.S. 475.01 — Definitions\nTransaction broker defined."}
            db.promote_chunk(c1, tmp)
            db.promote_chunk(c2, tmp)
            g = graph.build_graph(tmp)
            self.assertGreaterEqual(g["summary"]["cites_edges"], 1)
            out = graph.export_graph_html(tmp)
            self.assertTrue(Path(out).is_file())


class DiscoverAndSchedulerTest(unittest.TestCase):
    def test_discover_queues_new_urls_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = [{"id": "s1", "url": "https://example.test/known", "brave_query": "site:example.test law"}]
            fake_search = lambda q: [
                {"title": "Known", "url": "https://example.test/known/", "description": "already in manifest"},
                {"title": "New", "url": "https://example.test/new-page", "description": "newly discovered"},
            ]
            res = discover.discover_sources(sources, root=Path(tmp), search_fn=fake_search)
            self.assertEqual(len(res["candidates"]), 1)
            self.assertEqual(res["candidates"][0]["candidate_url"], "https://example.test/new-page")

    def test_scheduler_due_and_alerts(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = [{"id": "s1", "name": "S1", "cadence": "weekly", "mvp": True}]
            rows = scheduler.schedule_status(sources, Path(tmp), today=date(2026, 11, 2))
            self.assertTrue(rows[0]["due"])
            summary = {"batch_id": "b1", "source_id": "s1", "flag_storm": True, "flag_rate": 0.35,
                       "issues": [{"chunk_id": "c1", "rules": ["G3 tier1_changed"]}],
                       "eval": {"result": {"outcome": "FLAG", "evidence": "recall@5 0.70 < 0.85"}}}
            alerts = scheduler.extract_alerts(summary)
            self.assertEqual({a["kind"] for a in alerts}, {"flag_storm", "tier1_change", "eval_block"})


if __name__ == "__main__":
    unittest.main()
