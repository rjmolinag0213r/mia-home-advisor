"""Long answers are never shown cut off mid-sentence (added 2026-11-30).

Gemini spends its hidden "thinking" out of the same reply budget, so with the value estimate a property answer
(~450 words) sometimes ran out of room and stopped mid-sentence, before the disclaimer. Runs offline: the
language model is mocked.
"""
import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM
import unittest
from unittest import mock

import llm
from advisor import agent, guardrails

CUT = ("A milestone inspection is required for condo buildings three stories or taller [1]. "
       "Your association must also fund a structural reserve study [1].\n\n"
       "### Next steps\n1. **Ask the association** for the latest report [1]. Contact the county")


class TestTrimCutOff(unittest.TestCase):
    def test_drops_the_unfinished_sentence(self):
        out = agent.trim_cut_off(CUT)
        self.assertTrue(out.endswith("latest report [1]."), out)
        self.assertNotIn("Contact the county", out)

    def test_finished_text_is_unchanged(self):
        done = "Homestead caps yearly increases [2]. **Ask the appraiser.**"
        self.assertEqual(agent.trim_cut_off(done), done)

    def test_no_sentence_end_keeps_the_text(self):
        self.assertEqual(agent.trim_cut_off("  partial words "), "partial words")


class TestLlmFinishReason(unittest.TestCase):
    def test_chat_reports_a_cut_off_reply(self):
        reply = {"choices": [{"message": {"role": "assistant", "content": "Hi"}, "finish_reason": "length"}]}
        with mock.patch.object(llm, "_post", return_value=reply):
            msg = llm.chat([{"role": "user", "content": "x"}])
        self.assertEqual(msg["finish_reason"], "length")
        self.assertEqual(msg["content"], "Hi")


class TestAdvisorNeverShowsHalfASentence(unittest.TestCase):
    def test_cut_off_answer_is_trimmed_and_keeps_the_disclaimer(self):
        budgets = []

        def fake_chat(messages, tools=None, max_tokens=800):
            if tools:  # the answer call
                budgets.append(max_tokens)
                return {"role": "assistant", "content": CUT, "finish_reason": "length"}
            return {"role": "assistant", "content": "{}"}  # router / helper calls: fall back to rules

        adv = agent.Advisor()
        with mock.patch.object(llm, "available", return_value=True), \
                mock.patch.object(llm, "chat", side_effect=fake_chat):
            answer = adv.ask("Does Florida law require a milestone inspection for my condo building?")
        self.assertNotIn("Contact the county", answer)
        self.assertTrue(guardrails.DISCLAIMER.search(answer), answer)
        self.assertTrue(adv.trace.get("cut_off"))
        self.assertTrue(budgets and min(budgets) >= 2000, budgets)  # room for thinking + a long answer


if __name__ == "__main__":
    unittest.main()
