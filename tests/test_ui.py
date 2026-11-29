import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import tempfile
import unittest
from pathlib import Path

from storage import db
from ui import server


class TestWebUIApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        db.promote_chunk({
            "chunk_id": "fl_statute_718__718_112__00",
            "source_id": "fl_statute_718",
            "tier": 1,
            "category": "condo_hoa",
            "topic": ["condo", "reserves_sirs"],
            "geo": ["florida", "miami-dade"],
            "property_type": ["condo"],
            "buyer_stage": ["hoa_condo"],
            "freshness_basis": "verified",
            "as_of": "2026-10-28",
            "fetched_at": "2026-10-28T00:00:00Z",
            "url": "https://www.leg.state.fl.us/statutes/",
            "title": "F.S. Ch. 718",
            "section": "718.112",
            "section_title": "Bylaws; structural integrity reserve study",
            "audit_status": "PASS",
            "confidence": "high",
            "text_hash": "sha256:718112",
            "text": "Section 718.112 requires a structural integrity reserve study under s. 553.899.",
        }, self.root)
        db.promote_chunk({
            "chunk_id": "fl_statute_553_899__553_899__00",
            "source_id": "fl_statute_553_899",
            "tier": 1,
            "category": "law",
            "topic": ["condo", "milestone_inspection"],
            "geo": ["florida", "miami-dade"],
            "property_type": ["condo"],
            "buyer_stage": ["hoa_condo"],
            "freshness_basis": "verified",
            "as_of": "2026-10-28",
            "fetched_at": "2026-10-28T00:00:00Z",
            "url": "https://www.leg.state.fl.us/statutes/",
            "title": "F.S. s. 553.899",
            "section": "553.899",
            "section_title": "Mandatory structural inspections",
            "audit_status": "PASS",
            "confidence": "high",
            "text_hash": "sha256:553899",
            "text": "Section 553.899 requires a milestone inspection at 30 years of age.",
        }, self.root)
        db.upsert_stats([{
            "geo": "us",
            "property_type": "all",
            "metric": "rate_30y_fixed",
            "value": 7.32,
            "unit": "pct",
            "period": "2026-10-22",
            "source_id": "freddie_pmms",
            "as_of": "2026-10-22",
            "chunk_id": "freddie_pmms__00",
            "quote": "30-year fixed-rate mortgage averaged 7.32%",
        }], self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_static_files_exist(self):
        for name in ("index.html", "styles.css", "thinking-orbs.js", "graph-modal.js", "app.js"):
            p = server.STATIC_DIR / name
            self.assertTrue(p.is_file(), f"Missing static file: {name}")
            self.assertGreater(p.stat().st_size, 200)

    def test_get_endpoints(self):
        code, ov = server.handle_api_get("/api/overview", {}, self.root)
        self.assertEqual(code, 200)
        self.assertEqual(ov["total_chunks"], 2)
        self.assertEqual(ov["stats_count"], 1)

        code, src = server.handle_api_get("/api/sources", {}, self.root)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(src["sources"]), 33)

        code, rev = server.handle_api_get("/api/review", {}, self.root)
        self.assertEqual(code, 200)
        self.assertIn("pending", rev)

        code, chunks = server.handle_api_get("/api/chunks", {"q": ["structural integrity"]}, self.root)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(chunks["chunks"]), 1)

        code, hist = server.handle_api_get(
            "/api/chunks/history",
            {"chunk_id": ["fl_statute_718__718_112__00"]},
            self.root,
        )
        self.assertEqual(code, 200)
        self.assertEqual(len(hist["versions"]), 1)

        code, g = server.handle_api_get("/api/graph", {}, self.root)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(g["metrics"]["cross_reference_edges"], 1)

    def test_post_chat_and_calculators(self):
        code, chat = server.handle_api_post(
            "/api/chat",
            {"message": "What is a structural integrity reserve study under 718?", "session_id": "test"},
            self.root,
        )
        self.assertEqual(code, 200)
        self.assertIn("answer", chat)
        self.assertIn("subgraph", chat)
        self.assertGreaterEqual(len(chat["subgraph"]["nodes"]), 2)
        self.assertTrue(len(chat["steps"]) >= 3)
        self.assertTrue(chat["guardrails_passed"])

        code, calc = server.handle_api_post(
            "/api/tools/calculate",
            {"tool": "mortgage_payment", "args": {"price": 500000, "down_pct": 20, "rate": 7.0}},
            self.root,
        )
        self.assertEqual(code, 200)
        self.assertIn("monthly_total", calc["result"])

        code, aff = server.handle_api_post(
            "/api/tools/calculate",
            {"tool": "affordability", "args": {"income": 150000, "debts": 400, "down": 80000, "rate": 7.0}},
            self.root,
        )
        self.assertEqual(code, 200)
        self.assertIn("max_price", aff["result"])

    def test_usage_counters(self):
        # Privacy-safe counters: only event name + category are stored.
        code, _ = server.handle_api_post("/api/analytics/track", {"event": "chat_query", "category": "condo_sirs"}, self.root)
        self.assertEqual(code, 200)
        code, summary = server.handle_api_get("/api/analytics", {}, self.root)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(summary["total_events"], 1)
        self.assertNotIn("registered_users", summary)

    def test_sign_in_routes_are_gone(self):
        # Sign-in was removed from the app on 2026-11-17.
        for path in ("/api/auth/signup", "/api/auth/login", "/api/auth/magic-link", "/api/auth/google",
                     "/api/auth/logout", "/api/auth/profile"):
            code, _ = server.handle_api_post(path, {"email": "a@b.test", "password": "x" * 8}, self.root)
            self.assertEqual(code, 404, path)
        code, _ = server.handle_api_get("/api/auth/me", {"token": ["loc_x"]}, self.root)
        self.assertEqual(code, 404)


class TestPortClash(unittest.TestCase):
    """Another program on the port (e.g. Streamlit on 8501) must not silently share it with MIA."""

    def test_busy_port_moves_to_the_next_free_one(self):
        import socket
        other = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        other.bind(("127.0.0.1", 0))
        other.listen()
        busy = other.getsockname()[1]
        try:
            self.assertTrue(server.port_in_use(busy))
            srv, port = server.open_server("127.0.0.1", busy, tries=10)
            try:
                self.assertNotEqual(port, busy)
                self.assertGreater(port, busy)
            finally:
                srv.server_close()
        finally:
            other.close()

    def test_windows_binds_exclusively(self):
        self.assertEqual(server.MIAServer.allow_reuse_address, os.name != "nt")


if __name__ == "__main__":
    unittest.main()
