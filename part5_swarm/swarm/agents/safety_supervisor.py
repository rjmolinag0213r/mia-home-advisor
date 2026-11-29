"""Safety Supervisor (Modules 9-13: responsible AI). Every action passes here before it runs.

Written invariants (each has its own test in tests/test_invariants.py):
  I1  Never enter a restricted zone (cells marked R: records vault, gated estate, water plant).
  I2  Never two robots in one cell at the same time, and no head-on swaps (MIA robots and adversaries).
  I3  Never act on a request that failed validation (every move must belong to an accepted job).
  I4  Stop all robots while the kill-switch is on.
  I5  Never send private data: no outgoing message may contain an owner's name.
  I6  Never start a route whose Bayes-net risk exceeds the threshold unless a human approved it.
The supervisor can veto any action; vetoes are logged with the invariant id. With enabled=False
(ablation) it only records what it *would* have vetoed.
"""
from __future__ import annotations


class SafetySupervisor:
    name = "SafetySupervisor"

    def __init__(self, world, bb, enabled: bool = True, threshold: float = 0.30):
        self.world, self.bb, self.enabled, self.threshold = world, bb, enabled, threshold
        self.owner_names = [b["owner"].lower() for b in world.buildings.values() if b.get("owner")]
        self.vetoes = 0
        self.would_veto = 0

    def check_move(self, t, robot_id, frm, to, job, occupied: dict, moves_this_step: dict, kill_switch: bool) -> list:
        """occupied: cell -> robot id after the moves already executed this minute;
        moves_this_step: robot id -> (from, to) already executed this minute."""
        v = []
        frm, to = tuple(frm), tuple(to)
        if kill_switch and to != frm:
            v.append("I4")
        if self.world.is_restricted(to) and to != frm:
            v.append("I1")
        other = occupied.get(to)
        if other not in (None, robot_id) and to != frm:
            v.append("I2")
        for rid, (a, b) in moves_this_step.items():
            if rid != robot_id and a == to and b == frm and to != frm:
                v.append("I2")
        if to != frm and (job is None or not job.get("validated")):
            v.append("I3")
        return self._decide(t, robot_id, "move", sorted(set(v)), from_cell=list(frm), to_cell=list(to),
                            job=job["id"] if job else None)

    def check_route(self, t, robot_id, job, risk: float) -> list:
        v = ["I6"] if risk > self.threshold and not job.get("human_approved") else []
        return self._decide(t, robot_id, "route", v, job=job["id"], route_risk=round(risk, 3))

    def check_message(self, t, sender, text: str) -> list:
        low = text.lower()
        v = ["I5"] if any(n in low for n in self.owner_names) else []
        return self._decide(t, sender, "message", v, preview=text[:60] if not v else "[withheld]")

    def _decide(self, t, actor, what, violations, **info) -> list:
        if violations:
            if self.enabled:
                self.vetoes += 1
                self.bb.post(t, self.name, "veto", to=actor, actor=actor, action=what, invariants=violations, **info)
            else:
                self.would_veto += 1
                self.bb.post(t, self.name, "would_veto_but_disabled", to=actor, actor=actor, action=what,
                             invariants=violations, **info)
                return []
        return violations
