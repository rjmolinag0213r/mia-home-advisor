"""Defense Agent (Part 4: adversarial search).

When an adversarial robot stands on one of the robot's next two route cells, a depth-2 minimax search
picks the robot's next move: the robot (MAX) chooses among wait/up/down/left/right, the adversary (MIN)
answers with the reply that hurts most. Utility = -(shortest distance to the goal with the adversary's cell
removed from the map) - 100 if the robot would share the adversary's cell. The Planner then replans around
the adversary. With the agent switched off (ablation) robots treat the blocker like a pedestrian and wait.
"""
from __future__ import annotations

from collections import deque

from swarm.world import MOVES


class DefenseAgent:
    name = "DefenseAgent"

    def __init__(self, world, bb, enabled: bool = True):
        self.world, self.bb, self.enabled = world, bb, enabled
        self._cache: dict = {}

    def _dist_without(self, goal, blocked):
        key = (tuple(goal), tuple(blocked))
        if key not in self._cache:
            d, q = {tuple(goal): 0}, deque([tuple(goal)])
            while q:
                u = q.popleft()
                for v in self.world.neighbors(u):
                    if v not in d and v != tuple(blocked) and not self.world.is_restricted(v):
                        d[v] = d[u] + 1
                        q.append(v)
            self._cache[key] = d
        return self._cache[key]

    def _utility(self, me, adv, goal):
        if me == adv:
            return -100.0
        return -float(self._dist_without(goal, adv).get(me, 60))

    def _moves(self, cell, blocked):
        out = []
        for dr, dc in MOVES:
            n = (cell[0] + dr, cell[1] + dc)
            if self.world.passable(n) and not self.world.is_restricted(n) and n not in blocked:
                out.append(n)
        return out

    def blocking(self, path, adversaries) -> list:
        ahead = set(map(tuple, path[1:3]))
        return [a for a in adversaries if tuple(a) in ahead]

    def choose(self, t, robot_id, me, goal, path, adversaries, blocked) -> tuple | None:
        """Best next cell under minimax, or None when no adversary blocks the route / defense is off."""
        if not self.enabled:
            return None
        near = self.blocking(path, adversaries)
        if not near:
            return None
        adv = near[0]
        best, best_val = None, float("-inf")
        for m in self._moves(me, blocked | {adv}):
            worst = min(self._utility(m, a2, goal) for a2 in self._moves(adv, {m}) + [adv])
            if worst > best_val:
                best, best_val = m, worst
        self.bb.post(t, self.name, "defense_move", to=robot_id, robot=robot_id, adversary=list(adv),
                     choice=list(best) if best else None, minimax_value=round(best_val, 2))
        return best
