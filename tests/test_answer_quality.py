"""Offline answer quality: routing, search words and quoting (fixes from 2026-11-17).

Pure functions only — no database or network needed.
"""
import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import unittest
from unittest import mock

import llm
from advisor import agent, retrieval


class TestRouting(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(llm, "available", return_value=False)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_down_payment_help_is_a_guide_question_not_math(self):
        for q in ("Is there down payment help for first-time buyers in Florida?",
                  "Are there down payment assistance programs?",
                  "Any grants for first-time homebuyers?"):
            self.assertEqual(agent.route(q), "process", q)

    def test_down_payment_math_still_goes_to_the_calculator(self):
        self.assertEqual(agent.route("What's the monthly payment on a $400,000 condo with 10% down payment?"),
                         "affordability_math")

    def test_area_vs_area_is_a_neighborhood_comparison(self):
        for q in ("Which is better, Doral or Kendall?", "Should I buy in Brickell or Coral Gables?"):
            self.assertEqual(agent.route(q), "neighborhood_compare", q)


class TestPaymentNeedsAPrice(unittest.TestCase):
    def test_no_price_means_ask_instead_of_inventing_one(self):
        adv = agent.Advisor()
        adv.trace = {"evidence": [], "tools": []}
        answer = adv._solve_math_without_llm("What's the monthly payment with 10% down?")
        self.assertIn("home price", answer)
        self.assertNotIn("400,000", answer)
        self.assertEqual(adv.trace["tools"], [])


class TestSearchWords(unittest.TestCase):
    def test_license_check_uses_dbpr_words(self):
        self.assertIn("verify licenses", retrieval.expand("How do I check if a real estate agent is licensed?"))

    def test_down_payment_help_uses_program_words(self):
        self.assertIn("assistance programs", retrieval.expand("Is there down payment help for first-time buyers?"))

    def test_cancel_finds_voidable(self):
        self.assertIn("voidable", retrieval.expand("Can I cancel a new condo contract with the developer?"))


class TestFocusedQuote(unittest.TestCase):
    PAGE = ("Florida Housing homebuyer programs — Florida Housing Finance Corporation\n"
            "Down Payment Assistance Programs\n"
            "Published October 12, 2026. Official program overview.\n"
            "Qualifying homebuyers can pair a first mortgage with down payment assistance programs.\n")

    def test_quote_starts_at_the_matching_sentence_not_the_heading(self):
        prose = agent.Advisor._clean_chunk_prose(self.PAGE, query=retrieval.expand("down payment help"))
        self.assertTrue(prose.startswith("qualifying homebuyers"), prose)

    def test_statutes_are_quoted_from_the_start(self):
        text = "718.112 Bylaws.— (g) Structural integrity reserve study. A residential condominium association must..."
        self.assertTrue(agent.Advisor._clean_chunk_prose(text).lower().startswith("(g) structural"))


if __name__ == "__main__":
    unittest.main()
