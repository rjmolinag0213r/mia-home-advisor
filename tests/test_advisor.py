import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import json
import tempfile
import unittest

from advisor import guardrails, tools
from advisor.agent import CONVERSATIONS, Advisor, check_turn
from advisor.retrieval import search_knowledge
from audit import golden
from manifest.validate import load_sources
from storage import db
from storage.index import HybridIndex


def chunk(cid, section, text, tier=1, source_id="fl_statute_475", category="law"):
    return {"chunk_id": cid, "source_id": source_id, "section": section, "text": text, "tier": tier,
            "category": category, "text_hash": cid, "as_of": "2026", "url": "https://example.test"}


INDEX = HybridIndex([
    chunk("a", "475.01", "F.S. 475.01 — Definitions\nA transaction broker provides limited representation."),
    chunk("b", "475.278(3)", "F.S. 475.278(3) — Authorized brokerage relationships\nSingle agent notice before showing."),
    chunk("c", "", "Blog — part1\nOur team loves Miami condos.", tier=3, source_id="blog", category="market"),
])


class RetrievalTest(unittest.TestCase):
    def test_keyword_search_finds_the_definition(self):
        self.assertEqual(search_knowledge("what is a transaction broker", "legal", index=INDEX)[0]["chunk_id"], "a")

    def test_exact_citation_lookup(self):
        self.assertEqual(search_knowledge("explain 475.278", "legal", index=INDEX)[0]["chunk_id"], "b")

    def test_buyer_words_match_statute_words(self):
        idx = HybridIndex([chunk("d", "718.103", "F.S. 718.103 — Definitions\nCondominium means that form of ownership."),
                           chunk("e", "689.261", "F.S. 689.261 — Disclosure of ad valorem taxes")])
        self.assertEqual(search_knowledge("condo rules", "legal", index=idx)[0]["chunk_id"], "d")

    def test_legal_intent_filters_out_brokerage_text(self):
        ids = [c["chunk_id"] for c in search_knowledge("Miami condos", "legal", index=INDEX)]
        self.assertNotIn("c", ids)

    def test_golden_metrics(self):
        qs = [{"id": "q1", "question": "transaction broker", "intent": "legal", "expected_sources": [["fl_statute_475", "475.01"]]}]
        m = golden.run_golden(lambda q, i: search_knowledge(q, i, index=INDEX), qs, {"fl_statute_475"})
        self.assertEqual((m["recall5"], m["tier1_first"]), (1.0, 1.0))


class GuardrailTest(unittest.TestCase):
    evidence = ['{"value": 455000, "as_of": "2026-09"}']

    def test_grounded_number_passes(self):
        self.assertEqual(guardrails.ungrounded_numbers("The median was $455,000 [1] as of 2026.", self.evidence), [])

    def test_invented_number_is_caught(self):
        self.assertEqual(guardrails.ungrounded_numbers("Payment would be about $2,731 a month.", self.evidence), ["2,731"])

    def test_section_numbers_are_not_claims(self):
        self.assertEqual(guardrails.ungrounded_numbers("See s. 475.278 [1].", []), [])

    def test_steering_language_is_flagged(self):
        problems = guardrails.check("Kendall is perfect for young families.", [], "neighborhood_compare")
        self.assertTrue(any("Fair Housing" in p for p in problems))

    def test_missing_disclaimer_and_citation(self):
        problems = guardrails.check("A transaction broker has limited duties.", [], "legal")
        self.assertEqual(len(problems), 2)


class ToolsTest(unittest.TestCase):
    def test_market_stats_from_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db.upsert_stats([{"source_id": "miami_realtors_monthly", "tier": 1, "geo": "miami_dade",
                              "property_type": "condo", "metric": "median_sale_price", "period": "2026-09",
                              "value": 455000, "unit": "USD", "as_of": "2026-09", "quote": "q", "chunk_id": "c", "tags": ""}], tmp)
            out = tools.get_market_stats("median_sale_price", property_type="condo", root=tmp)
            missing = tools.get_market_stats("months_supply", root=tmp)
        self.assertEqual((out["value"], out["as_of"]), (455000, "2026-09"))
        self.assertFalse(missing["found"])

    def test_mortgage_payment_standard_case(self):
        out = tools.mortgage_payment(400000, 20, 6.0, 30)
        self.assertAlmostEqual(out["principal_interest"], 1918.56, delta=0.5)

    def test_update_profile(self):
        profile = {}
        tools.call_tool("update_profile", {"budget": "500000", "bogus": "x"}, profile)
        self.assertEqual(profile, {"budget": "500000"})


class ConversationEvalTest(unittest.TestCase):
    def test_check_turn(self):
        advisor = Advisor()
        advisor.trace = {"intent": "legal", "tools": [], "evidence": ["Flood disclosure before signing."],
                         "sources": [chunk("x", "689.302", "F.S. 689.302 — Disclosure of flood risks", source_id="fl_statute_689")]}
        expect = {"intent": "legal", "sources": [["fl_statute_689", "689.302"]], "disclaimer": True}
        good = "The seller must give a flood disclosure before signing [1]. I'm not a licensed real estate agent, lender, or attorney."
        self.assertEqual(check_turn(advisor, good, expect), [])
        self.assertEqual(len(check_turn(advisor, "Filing costs $1,234.", expect)), 3)  # no citation, no disclaimer, ungrounded

    def test_eval_files_reference_real_sources(self):
        ids = {s["id"] for s in load_sources()}
        refs = [sid for q in golden.load_golden() for sid, _ in q["expected_sources"]]
        refs += [sid for c in json.loads(CONVERSATIONS.read_text(encoding="utf-8")) for t in c["turns"]
                 for sid, _ in t.get("expect", {}).get("sources", [])]
        self.assertEqual(sorted(set(refs) - ids), [])
        self.assertEqual(len(golden.load_golden()), 30)


if __name__ == "__main__":
    unittest.main()
