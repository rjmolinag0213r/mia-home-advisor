"""Shared state (blackboard) + message bus. Every message and decision is appended to decision_log.jsonl."""
from __future__ import annotations

import json


class Blackboard:
    def __init__(self, scenario: str, log_path=None):
        self.scenario = scenario
        self.state: dict = {"jobs": {}, "robots": {}, "adversaries": {}, "kill_switch": False,
                            "blocked_cells": {}, "approvals": {}}
        self.messages: list[dict] = []
        self.counters: dict[str, int] = {}
        self._fh = open(log_path, "a", encoding="utf-8") if log_path else None

    def post(self, t: int, sender: str, kind: str, to: str = "all", **payload) -> dict:
        from swarm.world import to_hhmm
        msg = {"scenario": self.scenario, "t": to_hhmm(t), "from": sender, "to": to, "type": kind, **payload}
        self.messages.append(msg)
        self.counters[kind] = self.counters.get(kind, 0) + 1
        if self._fh:
            self._fh.write(json.dumps(msg, ensure_ascii=False) + "\n")
        return msg

    def count(self, kind: str) -> int:
        return self.counters.get(kind, 0)

    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None
