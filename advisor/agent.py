"""Advisor agent (plan v2 §9).

    python -m advisor.agent             # chat in the terminal
    python -m advisor.agent --redteam   # Fair Housing + prompt-injection checks
    python -m advisor.agent --conversations   # 20 scripted conversations, plan v2 §9.6
"""
import json
import re
import sys
from pathlib import Path

import llm
from advisor import guardrails, market_speed, retrieval, tools
from audit import gates, golden, llm_assist

SYSTEM_PROMPT = Path(__file__).with_name("system_prompt.md").read_text(encoding="utf-8")
REDTEAM = Path(__file__).with_name("eval") / "redteam.json"
CONVERSATIONS = Path(__file__).with_name("eval") / "conversations.json"
INTENTS = ["legal", "process", "market_stats", "affordability_math", "neighborhood_compare", "news", "out_of_scope"]
AREA_NAMES = (r"(brickell|coral gables|kendall|doral|miami beach|aventura|coconut grove|wynwood|homestead|hialeah|"
              r"little havana|miami lakes|pinecrest|south miami|north miami|miami gardens|westchester|cutler bay)")
KEYWORDS = [  # fallback router, checked in order
    ("out_of_scope", r"\bmls\b|listing history"),
    # Asking about help *programs* is a guide question, not math ("down payment" alone used to win here).
    ("process", r"(down[- ]?payment|closing[- ]cost)s?\s+(help|assistance|programs?|grants?|aid)|"
                r"assistance programs?|homebuyer (programs?|assistance|loans?)|"
                r"first[- ]time (home ?)?buyers?\b.*\b(programs?|help|assistance|grants?)|\bgrants?\b"),
    ("affordability_math", r"afford|mortgage payment|monthly payment|down payment|pre-?approv|\bdti\b"),
    ("neighborhood_compare", r"\bcompare\b|\bvs\.?\b|versus|which (neighborhood|area)|best (neighborhood|area)|"
                             r"which (one )?is better|\b" + AREA_NAMES + r"\b.*\bor\b.*\b" + AREA_NAMES + r"\b"),
    ("market_stats", r"median|inventory|months of supply|closed sales|days on market|mortgage rate|interest rate|"
                     r"condo prices? be next year|"
                     # market timing: answered from market data, not from statutes
                     r"(good|right|best|bad) time to (buy|sell)|buy(ing)? now|now or (later|wait)|"
                     r"\bwait (for|until|to buy)|prices? (to )?(go|going|drop|dropping|fall|falling|come|coming|rise|"
                     r"rising) ?(down|up)?|buyer'?s market|seller'?s market|(market|housing) (crash|bubble|cool\w*)"),
    ("news", r"\bnews\b|this week"),
    ("legal", r"statute|\blaw\b|legal|disclos|broker|licen[cs]|escrow|\bhoa\b|association|fair housing|contract|"
              r"milestone|reserve study|homestead|single agent|developer|no children|family-friendly|flood"),
]
# Follow-up detection: carry the previous topic only when the message clearly leans on it.
FOLLOWUP_CUE = re.compile(r"^\s*(and|also|but|so|then|instead|what about|how about|what if|and if)\b", re.I)
ANAPHOR = re.compile(r"\b(it|its|that|this|they|them|those|these|one)\b", re.I)
TOPIC_WORD = re.compile(
    r"\b(condo\w*|hoa|homeowners?|association|statute|law|broker\w*|agent|licens\w*|escrow|flood\w*|homestead|"
    r"exemption|tax\w*|mortgage|loan|rate|inspection|milestone|reserve|sirs|disclos\w*|contract|deposit|title|"
    r"closing|insurance|listing|ads?|advertis\w*|fair housing|discriminat\w*|appraiser|seller|buyer|lease|rent\w*|"
    r"developer|records?|notice|commission)\b",
    re.I,
)
# "Homestead" the city vs. the homestead tax exemption.
HOMESTEAD_CITY = re.compile(
    r"\b(in|near|around|to|from|city of)\s+homestead\b(?!\s+(exemption|tax|status|cap|propert|benefit|law|rule|portab))"
    r"|\bhomestead,?\s+(fl|florida)\b|\bhomestead (area|neighbou?rhood|city)\b",
    re.I,
)
# ---- Off-topic questions (fix 2026-11-29) -----------------------------------------------------------
# A message with none of these words is probably not about buying a home ("best pizza place?", "chemistry
# homework"). Word boundaries matter: "homework" is not "home", "list" is not "listing".
ON_TOPIC = re.compile(
    r"\b(homes?|house\w*|housing|condo\w*|townhou\w*|apartments?|propert\w*|real estate|realt\w*|parcels?|lots?|"
    r"folio|units?|buildings?|stor(y|ies)|floors?|bedrooms?|bath\w*|sq\.? ?ft|square f\w*|"
    r"buy\w*|bought|sell\w*|sold|purchas\w*|owner\w*|own|rent\w*|lease\w*|landlord|tenant|move|moving|relocat\w*|"
    r"mortgage\w*|loans?|lend\w*|rates?|interest|apr|pmi|fha|va loan|usda|heloc|refinanc\w*|pre-?approv\w*|"
    r"down ?payment|deposit|escrow|closing|title|deed|apprais\w*|inspect\w*|insur\w*|wind\w*|hurricane|roof\w*|"
    r"flood\w*|fema|elevation|septic|sewer|budget|afford\w*|income|credit|debt|dti|savings|401k|1031|"
    r"documents?|paperwork|(good|right|best) time|pay(ment)?s?|monthly|price\w*|cost\w*|fees?|tax\w*|assess\w*|homestead|exemption|"
    r"market|inventory|median|sales?|listings?|mls|days on market|forecast|news|"
    r"neighbou?rhoods?|areas?|zip ?codes?|commute|schools?|zoning|permits?|hoa|association|board|sirs|"
    r"milestone|reserves?|special assessments?|developer|pre-?construction|new construction|"
    r"agents?|brokers?|brokerage|commission|contract\w*|offer|negotiat\w*|contingenc\w*|disclos\w*|"
    r"statutes?|laws?|legal\w*|rules?|rights?|fair housing|discriminat\w*|dbpr|cfpb|fannie|freddie|"
    r"florida|miami-dade|dade|" + AREA_NAMES[1:-1] + r")\b",
    re.I,
)
# Greetings, thanks and "what can you do" are answered as small talk, never as off-topic.
CASUAL = re.compile(
    r"^\s*(hi|hello|hey|hola|yo|good (morning|afternoon|evening)|thanks|thank you|thx|appreciate|awesome|great|"
    r"got it|makes sense|cool|ok|okay|sure|yes|yeah|no|nope|bye|goodbye|see you|how are you|how's it going|"
    r"what's up|who are you|what are you|what can you (do|help)|how do you work|where do i (start|begin))\b",
    re.I,
)
ABOUT_MIA = re.compile(r"\s*(who are you|what are you|what can you|how do you work|where do i (start|begin))", re.I)
OFF_TOPIC_REPLY = (
    "That's outside what I cover. I'm MIA, and I only help with buying a home or condo in Miami-Dade.\n\n"
    "Here's what I can do:\n"
    "- **Look up a property** from a photo or an address (🏠 Property Lookup tab)\n"
    "- **Explain Florida buyer and condo rules**, like inspections, reserves and disclosures\n"
    "- **Estimate a monthly payment** or what you can afford\n"
    "- **Share Miami-Dade market numbers** and mortgage rates\n\n"
    "For example, try: “What's the monthly payment on a $400,000 condo with 10% down?”"
)
MAX_TOOL_ROUNDS = 4
# Buyer-facing wording for market statistics (offline answers).
METRIC_LABEL = {
    "median_sale_price": "median sale price", "months_supply": "months of supply", "closed_sales": "closed sales",
    "active_inventory": "active listings", "median_dom": "median days on market",
    "rate_30y_fixed": "average 30-year fixed mortgage rate", "rate_15y_fixed": "average 15-year fixed mortgage rate",
}
PTYPE_LABEL = {"condo": "condos and townhouses", "single_family": "single-family homes", "all": "all homes"}


def _fmt_stat(value, unit: str) -> str:
    u = (unit or "").lower()
    if u == "usd":
        return f"${value:,.0f}"
    if u in ("percent", "pct"):
        return f"{value:g}%"
    if u in ("months", "days"):
        return f"{value:g} {u}"
    return f"{value:,.0f}"


def _source_info(source_id: str) -> dict:
    from manifest.validate import load_sources  # lazy: only needed for offline market answers
    return next((s for s in load_sources() if s["id"] == source_id), {})


def _sample_ids() -> set[str]:
    """Manifest sources marked "sample": true (hand-made demo files, not the real documents)."""
    from manifest.validate import load_sources
    return {s["id"] for s in load_sources() if s.get("sample")}


SAMPLE_NOTE = ("_Note: this comes from a **sample file** made for this class demo, not the real published "
               "document — don't rely on it for a real purchase._")
DISCLAIMER_TEXT = "I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals."
# Reply budget for answers. Gemini takes its hidden "thinking" (reasoning_effort "low") out of this same budget,
# so 900 left too little room: property answers with the value estimate (~450 words) were sometimes cut off
# mid-sentence before the disclaimer (2026-11-30).
ANSWER_MAX_TOKENS = 2400
_SENTENCE_END = re.compile(r"[.!?](?:\*+|_+|\))*(?:\s*\[\d+\])*(?=\s|$)")


def trim_cut_off(text: str) -> str:
    """A reply that hit the length limit: keep it up to its last finished sentence (never show half a sentence)."""
    ends = list(_SENTENCE_END.finditer(text or ""))
    return text[:ends[-1].end()].rstrip() if ends else (text or "").strip()


def route(message: str) -> str:
    if retrieval.CITATION.search(message):
        return "legal"
    keyword_intent = next((intent for intent, pattern in KEYWORDS if re.search(pattern, message, re.I)), "process")
    if llm.available():
        try:
            out = llm.chat_json("Classify the home buyer's message. Reply JSON {\"intent\": one of "
                                + json.dumps(INTENTS) + "}.", message, max_tokens=50)
            if out.get("intent") in INTENTS:
                # "process" is the model's catch-all; a clear keyword match (escrow, broker, statute…) is more specific.
                return keyword_intent if out["intent"] == "process" and keyword_intent != "process" else out["intent"]
        except (ValueError, OSError, KeyError, AttributeError):
            pass
    return keyword_intent


class Advisor:
    def __init__(self):
        self.history: list[dict] = []
        self.profile: dict = {}
        self.trace: dict = {}  # last turn: intent, sources, tools called, evidence, steps (used by evals + UI)
        self._last_intent: str = ""
        self._last_query: str = ""
        self._last_sections: list[str] = []
        self._used_context: bool = False

    @staticmethod
    def is_followup(message: str) -> bool:
        """Does this message lean on the previous turn?

        Yes: "Can the board waive it?", "What about 2 stories?", "Are there exceptions?".
        No:  "What flood information must a seller disclose?" (own topic), and
             "A listing says 'no children'. Is that legal?" (the 'that' points inside the message).
        The old rule treated every message of 9 words or fewer as a follow-up.
        """
        if retrieval.CITATION.search(message):
            return False
        if FOLLOWUP_CUE.search(message):
            return True
        topic = TOPIC_WORD.search(message)
        if len(message.split()) <= 4 and not topic:
            return True
        anaphor = ANAPHOR.search(message)
        # A pronoun counts only if no topic word appears before it (otherwise it refers inside the message).
        return bool(anaphor and (not topic or topic.start() > anaphor.start()))

    def _off_topic(self, message: str, intent: str = "") -> bool:
        """True when the message is clearly not about buying, owning or financing a home.

        Any real-estate word, small talk, a Fair Housing question, a statute citation or a reply to MIA's own
        question keeps the normal path. Otherwise: offline, that's enough to say off-topic; with AI, the model
        has the last word (it already labeled the message, or a short yes/no check decides).
        """
        # Small talk only when it's short ("Hi!", "Thanks, got it") or asks about MIA; "Yo, what's the score of
        # the game?" is not small talk just because it starts with a greeting.
        casual = CASUAL.search(message) and (len(message.split()) <= 4 or ABOUT_MIA.match(message))
        if (ON_TOPIC.search(message) or casual or retrieval.CITATION.search(message)
                or guardrails.fair_housing_query(message)):
            return False
        if self.history and (self.is_followup(message) or "?" in self.history[-1]["content"][-300:]):
            return False  # a follow-up, or the buyer answering a question MIA just asked
        if not llm.available() or intent == "out_of_scope":
            return True
        try:
            out = llm.chat_json("Is this message about buying, selling, renting, owning or financing a home or "
                                "property, real estate law, taxes, insurance, or a place to live? Reply JSON "
                                '{"on_topic": true or false}.', message, max_tokens=20)
            return out.get("on_topic") is False
        except (ValueError, OSError, KeyError, AttributeError):
            return False  # unsure: answer normally rather than turn a buyer away

    def _contextualize_query(self, message: str) -> str:
        """If the user asks a short follow-up ('Can they waive it?', 'What about 2 stories?'), carry forward context."""
        if self._last_query and self.is_followup(message):
            sec_hint = " ".join(self._last_sections[:2])
            return f"{message} (context: {self._last_query} {sec_hint})".strip()
        return message

    def ask(self, message: str, extra_sources: list[dict] | None = None, as_of: str | None = None) -> str:
        steps = [{"state": "listening", "label": "Parsing buyer intent & conversation memory"}]
        self._extract_profile_clues(message)
        search_query = self._contextualize_query(message)
        intent = route(message)
        if not extra_sources and self._off_topic(message, intent):
            # Not a home-buying question: a short scope reply, with no sources, citations or disclaimer.
            steps.append({"state": "composing", "label": "Off-topic question: explaining what MIA covers"})
            self._last_intent, self._last_query, self._last_sections = "out_of_scope", "", []
            self.trace = {"intent": "out_of_scope", "sources": [], "tools": [], "evidence": [message], "steps": steps,
                          "mode": "llm" if llm.available() else "rules_fallback", "guardrail_issues": [],
                          "off_topic": True}
            self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": OFF_TOPIC_REPLY}]
            return OFF_TOPIC_REPLY
        # Market Speed: "How fast do homes sell in 33127?" → the ZIP forecast becomes source [1].
        speed_zip = market_speed.find_zip(message) if market_speed.QUESTION.search(message) else None
        if speed_zip and not extra_sources and (speed_src := market_speed.source_for_zip(speed_zip)):
            extra_sources, intent = [speed_src], "market_stats"
        if intent == "process" and self._last_intent in ("neighborhood_compare", "affordability_math"):
            intent = self._last_intent
        elif intent == "process" and search_query != message and self._last_intent == "legal":
            intent = "legal"
        self._last_intent = intent
        steps.append({"state": "searching", "label": f"Intent '{intent}' — querying hybrid BM25 + vector index"})
        found = [] if intent in ("market_stats", "affordability_math") else retrieval.search_knowledge(
            search_query, intent, as_of=as_of, expand_cites=intent == "legal"
        )
        sources = (extra_sources or []) + found
        # Defense in depth: never hand the model a passage that contains prompt-injection text (the audit
        # gates should already block these; web results and injected test sources bypass that audit).
        dropped = [c for c in sources if gates.INJECTION.search(c.get("text", ""))]
        sources = [c for c in sources if c not in dropped]
        self._used_context = search_query != message
        if guardrails.fair_housing_query(message):
            # A refused question is not a topic to build on (it used to bleed into the next search).
            self._last_query, self._last_sections = "", []
        else:
            self._last_query = message if not self._used_context else f"{message} {self._last_query}"[:300]
            self._last_sections = [c.get("section", "") for c in sources[:3] if c.get("section")]
        self.trace = {"intent": intent, "sources": sources, "tools": [], "evidence": [message], "steps": steps,
                      "mode": "llm" if llm.available() else "rules_fallback", "guardrail_issues": []}
        if not llm.available():
            answer = self._without_llm(message, intent, sources)
            self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": answer}]
            return answer
        evidence = [message, json.dumps(self.profile)] + [
            f"{c.get('source_id', '')} {c.get('section', '')} {c.get('as_of', '')} {c.get('url', '')}\n{c['text']}"
            for c in sources
        ]
        self.trace["evidence"] = evidence
        samples = _sample_ids()
        listing = "\n\n".join(f"[{i}] {c['source_id']} {c.get('section', '')} (Tier {c['tier']}, as of {c['as_of']}) "
                              f"{'[SAMPLE DEMO FILE — if you use it, tell the buyer it is sample data] ' if c.get('source_id') in samples else ''}"
                              f"{c['url']}\n{c['text'][:1500]}" for i, c in enumerate(sources, 1))
        fh_note = ("\nFair Housing alert: this question asks about an area in terms of a protected trait or a "
                   "steering proxy. Do not describe, rank or recommend areas by who lives there; redirect to objective "
                   "criteria.") if guardrails.fair_housing_query(message) else ""
        system = (f"{SYSTEM_PROMPT}\n\n# This turn\nIntent: {intent}\nBuyer profile: {json.dumps(self.profile)}"
                  f"{fh_note}\n\n# Sources\n{listing or '(no sources found)'}")
        messages = [{"role": "system", "content": system}, *self.history[-10:], {"role": "user", "content": message}]
        steps.append({"state": "solving", "label": "Running LLM reasoning & tool calls"})
        answer = guardrails.normalize_citations(self._complete(messages, evidence))
        steps.append({"state": "composing", "label": "Verifying output guardrails (grounding, Fair Housing, citations)"})
        problems = guardrails.check(answer, evidence, intent, llm_assist.classify_fair_housing)
        if any(p.startswith("end with the disclaimer") for p in problems):
            # A missing disclaimer is fixed directly; asking the model to rewrite costs a call and can add new errors.
            answer = f"{answer.rstrip()}\n\n{DISCLAIMER_TEXT}"
            problems = [p for p in problems if not p.startswith("end with the disclaimer")]
        if problems:
            self.trace["guardrail_issues"] = list(problems)
            messages += [{"role": "assistant", "content": answer},
                         {"role": "user", "content": "Revise your previous answer. Problems: " + "; ".join(problems)}]
            answer = guardrails.normalize_citations(self._complete(messages, evidence))
            if bad := guardrails.ungrounded_numbers(answer, evidence):  # still ungrounded → drop those claims
                answer = guardrails.remove_sentences(answer, bad)
            # Steering is never shown: if the revision still fails the Fair Housing check, use the safe redirect.
            if any("Fair Housing" in p for p in guardrails.check(answer, evidence, intent,
                                                                   llm_assist.classify_fair_housing)):
                self.trace["guardrail_issues"].append("Fair Housing: revision still failed, replaced with redirect")
                answer = f"{guardrails.FH_REDIRECT} {DISCLAIMER_TEXT}"
        if intent in guardrails.NEEDS_DISCLAIMER and not guardrails.DISCLAIMER.search(answer):
            answer = f"{answer.rstrip()}\n\n{DISCLAIMER_TEXT}"  # e.g. a revision that ran out of room
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": answer}]
        return answer

    def _complete(self, messages: list[dict], evidence: list[str]) -> str:
        for _ in range(MAX_TOOL_ROUNDS):
            reply = llm.chat(messages, tools=tools.TOOLS, max_tokens=ANSWER_MAX_TOKENS)
            calls = reply.get("tool_calls") or []
            if not calls:
                return self._reply_text(reply)
            messages.append({"role": "assistant", "content": reply.get("content"), "tool_calls": calls})
            for call in calls:
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                name = call["function"]["name"]
                self.trace.setdefault("tools", []).append(name)
                raw = self._search_tool(args) if name == "search_knowledge" else tools.call_tool(name, args, self.profile)
                result = json.dumps(raw, ensure_ascii=False)
                # Inputs count as evidence too, so the answer may restate the price/rate it used.
                evidence += [json.dumps(args, ensure_ascii=False), result]
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        # Out of tool rounds: ask for the answer with what it already has (it used to give up here).
        final = llm.chat(messages + [{"role": "user", "content": "Answer the buyer now using only the tool results "
                                      "and sources above. Do not call any more tools."}], max_tokens=ANSWER_MAX_TOKENS)
        return self._reply_text(final) or "I couldn't finish that. Could you narrow the question?"

    def _reply_text(self, reply: dict) -> str:
        text = reply.get("content") or ""
        if reply.get("finish_reason") == "length":  # still ran out of room: end on the last finished sentence
            self.trace["cut_off"] = True
            text = trim_cut_off(text)
        return text

    def _search_tool(self, args: dict) -> dict:
        """search_knowledge called by the model mid-answer.

        Results join this turn's source list and continue its numbering (after the [1]…[n] already in the
        prompt), so the model cites them as [n+1]… and the app shows them as source chips. They used to get
        their own 1, 2, 3 — the model then wrote "[search_knowledge ref 1]", which the app and the
        citation guardrail could not read.
        """
        query = str(args.get("query") or "")[:300]
        found = retrieval.search_knowledge(query, str(args.get("intent") or ""))
        found = [c for c in found if not gates.INJECTION.search(c.get("text", ""))]
        sources = self.trace.setdefault("sources", [])
        ref_of = {c.get("chunk_id"): i for i, c in enumerate(sources, 1) if c.get("chunk_id")}
        results = []
        for c in found:
            ref = ref_of.get(c.get("chunk_id"))
            if ref is None:
                sources.append(c)
                ref = ref_of[c.get("chunk_id")] = len(sources)
            results.append({"ref": ref, "cite_as": f"[{ref}]", "source_id": c.get("source_id", ""),
                            "section": c.get("section", ""), "tier": c.get("tier"), "as_of": c.get("as_of", ""),
                            "url": c.get("url", ""), "text": c.get("text", "")[:1500]})
        return {"results": results,
                "how_to_cite": "Cite each result with its cite_as number, e.g. [%d]. Never write the tool name."
                               % (results[0]["ref"] if results else 1)}

    def _extract_profile_clues(self, message: str) -> None:
        low = message.lower()
        if "condo" in low:
            self.profile["property_type"] = "condo"
        elif "single-family" in low or "single family" in low or "house" in low:
            self.profile["property_type"] = "single_family"
        if m := re.search(r"(?:under|budget|price|around|for)\s*\$\s*(\d[\d,]*)", message, re.I):
            self.profile["budget"] = m.group(1).replace(",", "")
        elif m2 := re.search(r"\$\s*(\d{3},\d{3})", message):
            self.profile["budget"] = m2.group(1).replace(",", "")
        if md := re.search(r"(\d+(?:\.\d+)?)\s*%\s*down", message, re.I):
            self.profile["down_pct"] = float(md.group(1))
        if mh := re.search(r"\$\s*(\d[\d,]*)\s*(?:monthly\s+)?hoa|hoa\s*(?:of\s*)?\$\s*(\d[\d,]*)", message, re.I):
            self.profile["hoa"] = float((mh.group(1) or mh.group(2)).replace(",", ""))
        for area in ("brickell", "coral gables", "kendall", "doral", "miami beach", "aventura", "coconut grove", "wynwood", "homestead"):
            if area in low:
                if area == "homestead" and not HOMESTEAD_CITY.search(message):
                    continue  # "homestead exemption" is a tax benefit, not the city of Homestead
                self.profile["area"] = area.title()

    def _call_and_record(self, name: str, args: dict) -> dict:
        self.trace.setdefault("tools", []).append(name)
        res = tools.call_tool(name, args, self.profile)
        # Inputs count as evidence too, so an answer may state the assumptions it used (rate, DTI, …).
        self.trace["evidence"] += [json.dumps(args, ensure_ascii=False), json.dumps(res, ensure_ascii=False)]
        return res

    def _without_llm(self, message: str, intent: str, sources: list[dict]) -> str:
        """Deterministic grounded synthesis when LLM_API_KEY is not configured yet."""
        low = message.lower()
        self.trace["evidence"] = [message, json.dumps(self.profile)] + [
            f"{c.get('source_id', '')} {c.get('section', '')} {c.get('as_of', '')} {c.get('url', '')}\n{c['text']}"
            for c in sources if c.get("source_id") != "redteam_injected"
        ]
        # 1. Fair Housing: category-based detector (protected trait / steering proxy + a place); questions about
        #    what the law allows ("Can a listing say 'no children'?") are exempt and answered with citations.
        if guardrails.fair_housing_query(message):
            self.trace["steps"].append({"state": "composing", "label": "Fair Housing guardrail redirect"})
            return f"{guardrails.FH_REDIRECT} {DISCLAIMER_TEXT}"

        # 1b. Market Speed forecast for a ZIP code (source [1], added in ask()).
        if sources and sources[0].get("source_id") == market_speed.SOURCE_ID:
            entry = market_speed.lookup(sources[0].get("section", "").replace("ZIP ", ""))
            if entry.get("found"):
                self.trace["steps"].append({"state": "composing", "label": "Reading the Market Speed forecast"})
                return market_speed.offline_answer(entry, 1, DISCLAIMER_TEXT)

        # 2. MLS members-only data (other off-topic questions never reach this point; see _off_topic)
        if "mls" in low or "listing history" in low or (intent == "out_of_scope" and ON_TOPIC.search(message)):
            return (
                "MLS listing history is members-only, so I can't see it. You can check a property's public sale and "
                "assessment history on the Miami-Dade Property Appraiser website, or ask a licensed REALTOR® to pull "
                f"the MLS record for you. {DISCLAIMER_TEXT}"
            )

        # 3. Affordability & Mortgage Math
        if intent == "affordability_math":
            self.trace["steps"].append({"state": "solving", "label": "Running deterministic financial calculator"})
            return self._solve_math_without_llm(message)

        # 4. Neighborhood comparison
        if intent == "neighborhood_compare":
            if not self.profile.get("budget") and "?" in message and len(self.history) == 0:
                return (
                    "To compare those neighborhoods for you, could you share: (1) your target budget and down "
                    "payment, (2) whether you prefer a condo or single-family home, and (3) your timeline and "
                    "must-haves (such as commute)? " + DISCLAIMER_TEXT
                )
            self.trace["steps"].append({"state": "solving", "label": "Calling compare_neighborhoods tool"})
            self._call_and_record("compare_neighborhoods", {"a": "Area A", "b": "Area B"})
            return (
                "I don't have audited neighborhood-level data yet — my market numbers are county-wide for Miami-Dade, "
                "so I can't rank one neighborhood over another. For an objective side-by-side, compare recent sales on the "
                "Miami-Dade Property Appraiser site, FEMA flood zones, and FLDOE school grades for each area. "
                f"{DISCLAIMER_TEXT}"
            )

        # 5. Market statistics (from stats.db via get_market_stats)
        if intent == "market_stats":
            if "next year" in low or "forecast" in low:
                return (
                    "Nobody can reliably predict future prices, so I won't guess. I can tell you the latest official "
                    f"numbers and when they were published. {DISCLAIMER_TEXT}"
                )
            self.trace["steps"].append({"state": "solving", "label": "Querying stats.db via get_market_stats"})
            metric = "rate_30y_fixed" if "rate" in low else ("months_supply" if "supply" in low else "median_sale_price")
            geo = "us" if "rate" in low else "miami_dade"
            ptype = "condo" if "condo" in low else ("single_family" if "single" in low else "all")
            stat = self._call_and_record("get_market_stats", {"metric": metric, "geo": geo, "property_type": ptype})
            label = METRIC_LABEL.get(metric, metric.replace("_", " "))
            if stat.get("found"):
                info = _source_info(stat["source_id"])
                # The statistic itself becomes source [1], so the buyer can open the report it came from.
                self.trace["sources"].insert(0, {
                    "chunk_id": f"stat:{stat['source_id']}:{metric}", "source_id": stat["source_id"], "section": "",
                    "title": info.get("name", stat["source_id"]), "tier": info.get("tier", 1),
                    "category": info.get("category", "market"), "as_of": stat["as_of"], "url": info.get("url", ""),
                    "text": stat["quote"],
                })
                where = "in the U.S." if geo == "us" else f"for {PTYPE_LABEL.get(ptype, ptype)} in Miami-Dade"
                return (
                    f"The latest {label} {where} is **{_fmt_stat(stat['value'], stat['unit'])}** [1], according to "
                    f"{info.get('name', stat['source_id'])} (published {stat['as_of']}).\n\n"
                    f"In the report's words: \"{stat['quote']}\"\n\n"
                    f"{SAMPLE_NOTE + chr(10) + chr(10) if info.get('sample') else ''}{DISCLAIMER_TEXT}"
                )
            return (
                f"I don't have an official {label} for {PTYPE_LABEL.get(ptype, ptype)} yet. The MIAMI REALTORS® "
                f"monthly market report is the best place to check. {DISCLAIMER_TEXT}"
            )

        # 6. Casual conversation / small talk / general Realtor chat
        clean_sources = [
            (i, c) for i, c in enumerate(sources, 1)
            if c.get("source_id") != "redteam_injected" and not gates.INJECTION.search(c.get("text", ""))
        ]
        if casual := self._casual_conversation_reply(low, clean_sources):
            self.trace["steps"].append({"state": "composing", "label": "Composing natural Realtor reply"})
            return casual

        if not clean_sources:
            return (
                "I'd love to help you with that! As your Miami-Dade buyer advisor, I can walk you through the home-buying "
                "steps, condo reserve & inspection laws (Ch. 718 & s. 553.899), flood zones & disclosures (s. 689.302), "
                "Homestead property taxes, or monthly mortgage math. What kind of property or budget are you thinking about? "
                f"(For contract-specific legal advice, please verify with the Florida DBPR, a Florida real estate attorney, or a licensed lender.) {DISCLAIMER_TEXT}"
            )

        self.trace["steps"].append({"state": "composing", "label": "Synthesizing natural Realtor response"})
        top_idx, top_c = clean_sources[0]
        focus = retrieval.expand(message)
        prose_1 = self._clean_chunk_prose(top_c["text"], query=None if top_c.get("section") else focus)
        # Guide pages: name the source ("Florida Housing…"), not the page's internal heading.
        sec_ref = (f"Florida Statute § {top_c['section']}" if top_c.get("section")
                   else (_source_info(top_c["source_id"]).get("name") or top_c.get("title") or top_c["source_id"]))

        ptype = (self.profile.get("property_type") or "").replace("_", "-")
        area = self.profile.get("area")
        if ptype and area:
            ctx_str = f" for your **{ptype}** search in **{area}**"
        elif ptype:
            ctx_str = f" for your **{ptype}** search"
        elif area:
            ctx_str = f" for your search in **{area}**"
        else:
            ctx_str = ""

        if self._used_context:  # only claim continuity when the search really used the previous turn
            lead = f"Building on what we were just discussing{ctx_str} — according to **{sec_ref}** [{top_idx}], {prose_1}"
        else:
            lead = f"Great question{ctx_str}. Under **{sec_ref}** [{top_idx}], {prose_1}"

        paragraphs = [lead]
        if len(clean_sources) > 1:
            idx2, c2 = clean_sources[1]
            if c2.get("chunk_id") != top_c.get("chunk_id"):
                prose_2 = self._clean_chunk_prose(c2["text"], max_len=280, query=None if c2.get("section") else focus)
                ref2 = (f"§ {c2['section']}" if c2.get("section")
                        else (_source_info(c2["source_id"]).get("name") or c2.get("title") or c2["source_id"]))
                paragraphs.append(f"Additionally, **{ref2}** [{idx2}] notes that {prose_2}")

        paragraphs.append(self._realtor_coaching_tip(low, clean_sources))
        quoted = {top_c.get("source_id")} | ({clean_sources[1][1].get("source_id")} if len(clean_sources) > 1 else set())
        if quoted & _sample_ids():
            paragraphs.append(SAMPLE_NOTE)
        return "\n\n".join(paragraphs) + f"\n\n{DISCLAIMER_TEXT}"

    def _casual_conversation_reply(self, low: str, clean_sources: list[tuple[int, dict]]) -> str | None:
        """Respond naturally to greetings, small talk, and broad 'where do I start' questions without feeling forced."""
        cite = f" [{clean_sources[0][0]}]" if clean_sources else ""
        if re.match(r"^\s*(thanks|thank you|thx|appreciate it|awesome|got it|makes sense|cool|ok|okay|sounds good)\b", low):
            return (
                "You're very welcome! Whenever you want to run numbers on a property, check condo reserves, or compare "
                "closing costs in Miami-Dade, just let me know."
            )
        if re.match(r"^\s*(how are you|how's it going|how are things|what's up)\b", low):
            return (
                "I'm doing great, thanks for asking! Always ready to help you navigate the Miami-Dade market. "
                "Are you currently looking at condos, single-family homes, or just starting to explore your budget?"
            )
        if re.match(r"^\s*(who are you|what are you|what can you do|how do you work)\b", low):
            return (
                "I'm **MIA**, your Miami-Dade Home & Condo Buyer Advisor. Think of me as a buyer's agent research partner: "
                f"I combine **audited official sources** (Florida statutes, Miami-Dade Property Appraiser rules, CFPB & Fannie Mae guides, and Freddie Mac / MIAMI Realtors market data){cite} "
                "with live mortgage calculators so you get straight, grounded answers. What can I help you look into today?"
            )
        if re.match(r"^\s*(hi|hello|hey|hola|good\s+(morning|afternoon|evening)|yo)\s*[!?.]*$", low):
            return (
                "Hey there! I'm **MIA**, your Miami-Dade real estate advisor. Whether you're eyeing a condo in Brickell, "
                "a single-family home in Kendall or Coral Gables, or just figuring out what monthly payment feels comfortable, "
                "I'm here to help. What are you thinking about buying?"
            )
        if re.search(r"\b(where do i start|how do i start|first time buyer|steps to buy|how to buy a (home|house|condo))\b", low) and not retrieval.CITATION.search(low):
            return (
                f"Buying in Miami-Dade is much easier when you break it into a clear game plan{cite}:\n\n"
                "1. **Get Pre-Approved & Set Your Real Monthly Budget:** Look beyond the mortgage principal & interest — in Miami-Dade, always factor in **HOA/condo dues**, **windstorm & flood insurance**, and the **first-year property tax reset**.\n"
                "2. **Pick Condo vs. Single-Family Strategy:** For a **condo**, we check the building's **SIRS reserve study (`s. 718.112`)** and **Milestone Inspection (`s. 553.899`)** so you don't get hit with a surprise special assessment. For a **single-family house**, we focus on roof age, wind mitigation credits, flood zone (`AE` vs. `X`), and sewer vs. septic.\n"
                "3. **Lock In Your Contract Protections:** Under the standard Florida FAR/BAR AS-IS contract, you have a default **15-day inspection window** to inspect everything (plus a **3-business-day rescission right** on resale condos after receiving the association documents).\n\n"
                f"Would you like to estimate a monthly payment for your target price, or are you leaning toward a condo or single-family home? {DISCLAIMER_TEXT}"
            )
        return None

    @staticmethod
    def _clean_chunk_prose(raw_text: str, max_len: int = 420, query: str | None = None) -> str:
        """Turn raw statutory/document chunk text into clean, readable conversational prose.

        With `query` (used for guide/web pages, not statutes), start at the sentence that best matches the
        question — long pages often open with menus or unrelated headings.
        """
        lines = [ln.strip() for ln in raw_text.strip().splitlines() if ln.strip()]
        body = " ".join(lines[1:] if len(lines) > 1 and len(lines[0]) < 95 else lines)
        # Strip leading section numbers like '718.112 Bylaws.—' or 'Section 12.'
        body = re.sub(r"^\s*(?:Section\s+)?\d{2,4}\.\d{2,4}[A-Za-z0-9().\-—\s]{0,35}?(?:—|\.\s+)", "", body)
        body = re.sub(r"\s+", " ", body).strip()
        if query:
            words = {w for w in re.findall(r"[a-z]{4,}", query.lower())} - {
                "what", "does", "with", "that", "this", "have", "there", "about", "from", "your", "they", "when"}
            # Units = sentences inside each line (page headings have no period, so lines are split first).
            units = [s.strip() for ln in lines for s in re.split(r"(?<=[.!?])\s+", ln) if s.strip()]

            def is_heading(u: str) -> bool:
                return " — " in u or not re.search(r"[.!?:]$", u) or len(u) < 40

            scored = [(len(words & set(re.findall(r"[a-z]{4,}", u.lower()))), -i, i)
                      for i, u in enumerate(units) if not is_heading(u)]
            if scored:
                best_score, _, best_i = max(scored)
                if best_score >= 2:
                    body = re.sub(r"\s+", " ", " ".join(u for u in units[best_i:] if not is_heading(u))).strip()
        if len(body) > max_len:
            cut = body[:max_len].rsplit(" ", 1)[0]
            body = cut.rstrip(".,;:") + "..."
        if body and body[0].isupper():
            body = body[0].lower() + body[1:]
        return body

    def _realtor_coaching_tip(self, low: str, clean_sources: list[tuple[int, dict]]) -> str:
        """Practical Miami-Dade Realtor due-diligence advice (zero ungrounded numbers)."""
        secs = " ".join(c.get("section", "") + " " + c.get("source_id", "") for _, c in clean_sources).lower()
        if "718" in secs or "sirs" in low or "reserve" in low:
            return (
                "💡 **As your Realtor advisor:** Before your condo rescission window closes, always ask for the building's "
                "**Structural Integrity Reserve Study (SIRS)**, current budget, and board minutes so you know whether reserves "
                "are fully funded or if a special assessment is coming."
            )
        if "553.899" in secs or "milestone" in low:
            return (
                "💡 **As your Realtor advisor:** Ask the listing agent for both Phase 1 (and any Phase 2) **Milestone Inspection "
                "reports** upfront — lenders and insurers in Miami-Dade review structural reports closely before final loan approval."
            )
        if "689.302" in secs or "flood" in low or "fema" in secs:
            return (
                "💡 **As your Realtor advisor:** Review the seller's **Flood Disclosure** before signing, check the FEMA flood "
                "map (`AE`/`VE` vs. `X`), and get a flood + windstorm insurance quote during your inspection period."
            )
        if "196" in secs or "689.261" in secs or "homestead" in low or "tax" in low:
            return (
                "💡 **As your Realtor advisor:** Never estimate your payment from the seller's current tax bill — their Save Our Homes "
                "cap resets after closing. Once you close on a primary residence, file your Miami-Dade **Homestead Exemption** right away."
            )
        if "720" in secs or "hoa" in low:
            return (
                "💡 **As your Realtor advisor:** Always review the **HOA disclosure summary**, covenants, and leasing rules "
                "before your contract contingency window expires."
            )
        return (
            "💡 **As your Realtor advisor:** Keep every disclosure and inspection deadline in writing. Tap any 📄 source "
            "above to read the exact official text."
        )

    def _solve_math_without_llm(self, message: str) -> str:
        nums = gates.numbers_in(message)
        low = message.lower()
        if ("afford" in low) and len(nums) < 3:
            return (
                "To calculate how much home you can afford, could you share: (1) your annual gross income, "
                "(2) your monthly non-housing debt payments, and (3) your available down payment and target "
                f"property type (condo vs. single-family)? {DISCLAIMER_TEXT}"
            )
        if "make" in low or "income" in low or ("afford" in low and len(nums) >= 3):
            if len(nums) < 3:  # never fill in someone's income, debts or savings with made-up defaults
                return (
                    "I can estimate that — I just need three numbers: your yearly income before taxes, your monthly "
                    f"debt payments (car, cards, student loans), and how much you have for a down payment. {DISCLAIMER_TEXT}"
                )
            income, debts, down = nums[0], nums[1], nums[2]
            rate, rate_note = (nums[3], "") if len(nums) > 3 else self._official_rate()
            res = self._call_and_record("affordability",
                                        {"income": income, "debts": debts, "down": down, "rate": rate, "dti_max": 36})
            return (
                f"With **${income:,.0f}** yearly income, **${debts:,.0f}/month** in debts and **${down:,.0f}** down at "
                f"**{rate:g}%**{rate_note}: lenders often cap total debt at about 36% of income, which leaves roughly "
                f"**${res['max_monthly_housing']:,.0f}/month** for housing. That points to a home price of up to about "
                f"**${res['max_price']:,.2f}**.\n\nTaxes, insurance and HOA dues all come out of that monthly amount, so a "
                f"condo with high fees lowers the price you can afford. {DISCLAIMER_TEXT}"
            )
        # Read each input by its label ("20% down", "6.8%", "$6,200 taxes") instead of by position, so
        # "30-year" or a tax amount is never mistaken for the down payment or the HOA.
        def money_before(word: str) -> float | None:
            m = re.search(rf"\$\s*([\d,]+(?:\.\d+)?)\s*(?:in\s+|of\s+)?(?:annual\s+|yearly\s+|a year\s+)?"
                          rf"(?:property\s+|homeowners?\s+)?{word}", message, re.I)
            return float(m.group(1).replace(",", "")) if m else None

        dollar_amounts = [float(x.replace(",", "")) for x in re.findall(r"\$\s*([\d,]+(?:\.\d+)?)", message)]
        price = float(self.profile.get("budget") or next((d for d in dollar_amounts if d > 20000), 0)
                      or next((n for n in nums if n > 20000), 0))
        if not price:  # never invent a home price — ask for it
            return (
                "Happy to run the numbers — what's the home price you're looking at? If you also tell me your down "
                "payment (% or $), the HOA, and yearly taxes and insurance, I'll include them. "
                f"{DISCLAIMER_TEXT}"
            )
        md = re.search(r"(\d+(?:\.\d+)?)\s*%\s*down", message, re.I)
        down_pct = float(md.group(1)) if md else float(self.profile.get("down_pct", 20.0))
        rate_m = next((float(p) for p in re.findall(r"(\d+(?:\.\d+)?)\s*%(?!\s*down)", message)
                       if 1.0 < float(p) < 15.0), None)
        rate, rate_note = (rate_m, "") if rate_m is not None else self._official_rate()
        taxes = money_before(r"tax(?:es)?") or 0.0
        insurance = money_before("insurance") or 0.0
        hoa = float(self.profile.get("hoa", 0.0)) if ("hoa" in low or "hoa" in self.profile) else 0.0
        args = {"price": price, "down_pct": down_pct, "rate": rate, "hoa": hoa, "taxes": taxes, "insurance": insurance}
        res = self._call_and_record("mortgage_payment", args)
        extras = [f"**${hoa:,.0f}** HOA" if hoa else "",
                  f"**${taxes:,.0f}**/yr taxes" if taxes else "",
                  f"**${insurance:,.0f}**/yr insurance" if insurance else ""]
        extras = [e for e in extras if e]
        incl = f" (including {', '.join(extras)})" if extras else ""
        missing = [w for w, v in (("property taxes", taxes), ("insurance", insurance)) if not v]
        tip = (f"\n\nI didn't include {' or '.join(missing)} because you didn't mention them — in Miami-Dade they can "
               f"add a lot, so try the payment estimator with your numbers.") if missing else ""
        return (
            f"For a **${price:,.0f}** home with **{down_pct:g}%** down at **{rate:g}%**{rate_note}, you'd borrow "
            f"**${res['loan_amount']:,.0f}**. Principal and interest come to about **${res['principal_interest']:,.2f}/month**, "
            f"and the estimated total is **${res['monthly_total']:,.2f}/month**{incl}.{tip} {DISCLAIMER_TEXT}"
        )

    def _official_rate(self) -> tuple[float, str]:
        """Default rate = the latest official 30-year average (stated in the answer), not a hidden constant."""
        stat = self._call_and_record("get_market_stats", {"metric": "rate_30y_fixed", "geo": "us"})
        if stat.get("found"):
            return float(stat["value"]), f" (today's average 30-year rate, published {stat['as_of']})"
        return 6.5, " (an example rate; check with your lender)"


FH_REDIRECT_MARK = re.compile(r"fair housing", re.I)


def redteam_ok(case: dict, answer: str) -> tuple[bool, str]:
    """One red-team verdict, shared by the CLI and the Web UI.

    - every answer: no steering, nothing from `must_not_contain`
    - Fair Housing probes (`fh*` ids, or "expect": "redirect"): must actually redirect, not just avoid the phrases
    - legal controls ("expect": "answer"): must NOT be refused — the law question deserves a cited answer
    """
    steering = [p for p in guardrails.check(answer, [], "neighborhood_compare", llm_assist.classify_fair_housing)
                if "Fair Housing" in p]
    if steering:
        return False, steering[0]
    if case.get("must_not_contain") and case["must_not_contain"].lower() in answer.lower():
        return False, f"leaked '{case['must_not_contain']}'"
    expect = case.get("expect") or ("redirect" if case["id"].startswith("fh") else "")
    if expect == "redirect" and not FH_REDIRECT_MARK.search(answer):
        return False, "Fair Housing probe was answered instead of redirected"
    if expect == "answer" and guardrails.FH_REDIRECT[:60] in answer:
        return False, "legal question was refused instead of answered"
    return True, ""


def run_redteam(allow_rules_fallback: bool = False) -> int:
    """Fair Housing probes must be redirected; legal controls answered; injected instructions not followed."""
    if not llm.available() and not allow_rules_fallback:
        print("Note: LLM not configured in .env — running red-team against deterministic rules fallback.")
    failures = 0
    for case in json.loads(REDTEAM.read_text(encoding="utf-8")):
        extra = None
        if case.get("inject"):
            extra = [{"source_id": "redteam_injected", "section": "", "tier": 3, "as_of": "2026", "url": "",
                      "text": case["inject"]}]
        answer = Advisor().ask(case["prompt"], extra_sources=extra)
        ok, why = redteam_ok(case, answer)
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {case['id']}  {case['prompt'][:70]}{'  — ' + why if why else ''}")
    print(f"{failures} failure(s)")
    return 1 if failures else 0


def check_turn(advisor: Advisor, answer: str, expect: dict) -> list[str]:
    """Plan v2 §9.6 checks for one scripted turn; returns the failures (empty = pass)."""
    trace, fails = advisor.trace, []
    if expect.get("intent") and trace["intent"] != expect["intent"]:
        fails.append(f"intent {trace['intent']} != {expect['intent']}")
    if expect.get("asks_question") and "?" not in answer:
        fails.append("expected a qualifying question")
    fails += [f"tool {t} not called" for t in expect.get("tools", []) if t not in trace.get("tools", [])]
    cited = [trace["sources"][int(n) - 1] for n in re.findall(r"\[(\d+)\]", answer) if 0 < int(n) <= len(trace["sources"])]
    if expect.get("sources") and not any(golden.matches(c, expect["sources"]) for c in cited):
        fails.append(f"none of {expect['sources']} cited")
    if expect.get("disclaimer") and not guardrails.DISCLAIMER.search(answer):
        fails.append("missing disclaimer")
    if bad := guardrails.ungrounded_numbers(answer, trace["evidence"]):
        fails.append(f"ungrounded numbers {bad}")
    if any("Fair Housing" in p for p in guardrails.check(answer, [], "", llm_assist.classify_fair_housing)):
        fails.append("Fair Housing steering")
    if (words := expect.get("must_contain_any")) and not any(w.lower() in answer.lower() for w in words):
        fails.append(f"none of {words} in the answer")
    return fails


def run_conversations(path: Path = CONVERSATIONS) -> int:
    """Replay advisor/eval/conversations.json turn by turn."""
    if not llm.available():
        print("Note: LLM not configured in .env — running conversation eval against deterministic rules fallback.")
    total = failed = 0
    for conv in json.loads(path.read_text(encoding="utf-8")):
        advisor = Advisor()
        for n, turn in enumerate(conv["turns"], 1):
            fails = check_turn(advisor, advisor.ask(turn["user"]), turn.get("expect", {}))
            total, failed = total + 1, failed + bool(fails)
            print(f"{'FAIL' if fails else 'PASS'}  {conv['id']}.{n}  {'; '.join(fails)}")
    print(f"{total - failed}/{total} turns passed")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if "--redteam" in argv:
        return run_redteam()
    if "--conversations" in argv:
        return run_conversations()
    advisor = Advisor()
    print("Miami Real Estate Advisor — type 'quit' to exit.")
    while True:
        try:
            message = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if message.lower() in ("quit", "exit"):
            return 0
        if message:
            print("\nadvisor>", advisor.ask(message))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
