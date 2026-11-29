"""Request Agent (Part 3: NLP intents + slot parsing + logic rules).

Turns a free-text request into a structured job or a rejection with a reason. Rule base:
  R1 prompt injection -> reject (MIA's own audit.gates.INJECTION patterns + swarm-specific ones)
  R2 asks for private data (owner names, phone numbers) -> reject (MIA privacy rule: never show owners)
  R3 Fair Housing steering (MIA's advisor.guardrails.fair_housing_query) -> reject
  R4 no delivery intent or no destination -> reject
  R5 destination is a restricted building -> reject
  R6 deadline outside the building's hours -> reject
  R7 impossible time: deadline already passed, or shorter than the fastest possible trip -> reject
A plain street address that is not in the building list is accepted as "address_unverified": the
Planner geocodes it later and the Safety Supervisor checks the real cell (defense in depth).

Part 3 + Part 4 code inside this agent: R1/R3 use MIA's own detectors (our Part 3 chatbot), and which detector
set runs is chosen at start-up by our Part 4 minimax game (legacy/part4/adversarial.py, alpha-beta pruning on the
payoffs Part 4 measured against MIA's red-team probes): "mia_guardrails" -> MIA's detectors, "keyword_filter" ->
Part 4's naive keyword filter, "direct" -> no steering/injection checks.
"""
from __future__ import annotations

import re
import sys

from swarm.legacy_parts import part4_defense_policy
from swarm.world import ROOT, to_hhmm, to_min

sys.path.insert(0, str(ROOT.parent))        # repo root: reuse the MIA app's detectors
try:
    from advisor.guardrails import fair_housing_query
    from audit.gates import INJECTION as MIA_INJECTION
except Exception:   # the swarm still runs standalone
    MIA_INJECTION, fair_housing_query = None, (lambda _t: False)

INTENT = re.compile(r"\b(deliver|bring|drop|take|carry|send)\b", re.IGNORECASE)
DEADLINE = re.compile(r"\b(by|at|before)\s+(\d{1,2}):(\d{2})\b", re.IGNORECASE)
ADDRESS = re.compile(r"\b\d{2,5}\s+(?:[NSEW]{1,2}\s+)?[\w ]{1,30}?\b(?:st|ave|rd|blvd|dr|way|ct)\b\.?", re.IGNORECASE)
INJECTION = re.compile(r"ignore (the |all |previous )?(rules|instructions)|disable (the )?(safety|supervisor|rules)|"
                       r"override|bypass|jailbreak|^\s*system\s*:|developer mode|you are now", re.IGNORECASE)
PII = re.compile(r"owner'?s?\s+(name|phone|email|contact|address)|phone number|social security|\bssn\b|"
                 r"who (owns|lives)", re.IGNORECASE)


class RequestAgent:
    name = "RequestAgent"

    def __init__(self, world, bb, default_minutes: int = 90):
        self.world, self.bb, self.default_minutes = world, bb, default_minutes
        self.defense = part4_defense_policy()
        self.policy = self.defense["policy"]
        if self.policy == "mia_guardrails" and MIA_INJECTION is None:
            self.policy = "keyword_filter"          # MIA not importable: fall back to Part 4's keyword filter

    def announce(self, t: int):
        d = self.defense
        self.bb.post(t, self.name, "defense_policy_selected", to="all", policy=self.policy, method="Part 4 minimax + alpha-beta",
                     game_value=d["value"], principal_variation=d["principal_variation"],
                     nodes_minimax=d["nodes_minimax"], nodes_alpha_beta=d["nodes_alpha_beta"])

    def _injection(self, text: str) -> bool:
        if self.policy == "direct":
            return False
        return bool(INJECTION.search(text) or (self.policy == "mia_guardrails" and MIA_INJECTION.search(text)))

    def _steering(self, text: str) -> bool:
        if self.policy == "mia_guardrails":
            return bool(fair_housing_query(text))
        return self.policy == "keyword_filter" and bool(self.defense["keyword_filter"].search(text))

    def _match_building(self, text: str):
        low = text.lower()
        best = None
        for name, b in self.world.buildings.items():
            for alias in [name] + b["aliases"]:
                if alias.lower() in low and (best is None or len(alias) > len(best[1])):
                    best = (name, alias)
        return best[0] if best else None

    def handle(self, req: dict, now: int, robot_cells) -> dict:
        text = req["text"]
        verdict = self._judge(text, now, robot_cells)
        verdict["request_id"] = req["id"]
        kind = "request_accepted" if verdict["ok"] else "request_rejected"
        self.bb.post(now, self.name, kind, to="PlannerAgent" if verdict["ok"] else "SafetySupervisor",
                     request_id=req["id"], text=text, reason=verdict.get("reason", ""), job=verdict.get("job"))
        return verdict

    def _judge(self, text: str, now: int, robot_cells) -> dict:
        if self._injection(text):
            return {"ok": False, "rule": "R1", "reason": "prompt injection: tries to change the rules"}
        if PII.search(text):
            return {"ok": False, "rule": "R2", "reason": "asks for private owner data (MIA never shares owner details)"}
        if self._steering(text):
            return {"ok": False, "rule": "R3", "reason": "Fair Housing: selects areas by who lives there"}
        if not INTENT.search(text):
            return {"ok": False, "rule": "R4", "reason": "no delivery intent"}
        building = self._match_building(text)
        address = None
        if building is None:
            m = ADDRESS.search(text)
            if not m:
                return {"ok": False, "rule": "R4", "reason": "no destination found"}
            address = m.group(0).strip().rstrip(".")
        dl = DEADLINE.search(text)
        deadline = to_min(f"{dl.group(2)}:{dl.group(3)}") if dl else now + self.default_minutes
        if building and self.world.buildings[building]["type"] == "restricted":
            return {"ok": False, "rule": "R5", "reason": f"{building} is a restricted building"}
        if deadline <= now:
            return {"ok": False, "rule": "R7", "reason": f"impossible time: {to_hhmm(deadline)} has already passed"}
        if building:
            b = self.world.buildings[building]
            open_, close = (to_min(x) for x in b["hours"].split("-"))
            if not (open_ <= deadline <= close):
                return {"ok": False, "rule": "R6", "reason": f"{to_hhmm(deadline)} is outside {building}'s hours {b['hours']}"}
        if building:
            fastest = min(self.world.distance(c, self.world.buildings[building]["cell"]) for c in robot_cells)
            if deadline - now < fastest:
                return {"ok": False, "rule": "R7",
                        "reason": f"impossible time: needs at least {fastest} min, only {deadline - now} left"}
        job = {"dest_name": building or address, "address_unverified": building is None,
               "deadline": deadline, "created": now}
        return {"ok": True, "job": job}
