"""Risk Agent (Part 4: Bayesian network).

Network (per street cell):   Weather ─┐
                                      ├─> Flooding ──> WaterSensor (evidence)
                          FloodZone ──┘        │
                         Visibility(Weather) ──┴──> Unsafe
CPTs come from sensor_readings.csv. Inference runs on our Part 4 code: legacy/part4/bayes_net.py's BayesNet
(exact inference by enumeration), here over the hidden Flooding and Visibility variables given Weather,
FloodZone and the WaterSensor reading.  Route risk = 1 - prod(1 - P(Unsafe | evidence)).

Threshold (justified by expected cost): take a route only if P(unsafe) x C_fail < C_detour.
A stranded robot costs about 60 robot-minutes (recovery + late deliveries); a typical detour costs about
18 minutes, so theta = 18 / 60 = 0.30. Above theta the Planner looks for a safer route; if none exists the
decision goes to a human (approve / deny).
"""
from __future__ import annotations

import csv

import numpy as np

from swarm.legacy_parts import part4_bayes_net
from swarm.world import ROOT

P_UNSAFE = {(True, "good"): 0.85, (True, "poor"): 0.92, (False, "good"): 0.002, (False, "poor"): 0.01}


def load_conditions(path="data/sensor_readings.csv") -> dict:
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return {r["condition"]: {k: (v if k in ("condition", "visibility") else float(v)) for k, v in r.items()}
                for r in csv.DictReader(f)}


ORDER = ["Weather", "Zone", "Flooding", "Water", "Visibility", "Unsafe"]
PARENTS = {"Weather": [], "Zone": [], "Flooding": ["Weather", "Zone"], "Water": ["Weather", "Flooding"],
           "Visibility": ["Weather"], "Unsafe": ["Flooding", "Visibility"]}


def build_network(conditions: dict):
    """The swarm's flood network as a Part 4 BayesNet, with CPTs set from sensor_readings.csv."""
    weathers = list(conditions)
    domains = {"Weather": weathers, "Zone": [1, 0], "Flooding": [1, 0], "Water": [1, 0],
               "Visibility": ["good", "poor"], "Unsafe": [1, 0]}
    bn = part4_bayes_net(ORDER, domains, PARENTS)
    bern = lambda p: {1: p, 0: 1 - p}  # noqa: E731
    bn.cpt = {
        "Weather": {(): {w: 1 / len(weathers) for w in weathers}},           # always observed
        "Zone": {(): {1: 0.5, 0: 0.5}},                                       # always observed
        "Flooding": {(w, z): bern(conditions[w]["p_flooding_flood_zone"] if z else conditions[w]["p_flooding_other"])
                     for w in weathers for z in (1, 0)},
        "Water": {(w, f): bern(conditions[w]["p_water_high_if_flooded"] if f else conditions[w]["p_water_high_if_dry"])
                  for w in weathers for f in (1, 0)},
        "Visibility": {(w,): {v: float(conditions[w]["visibility"] == v) for v in ("good", "poor")} for w in weathers},
        "Unsafe": {(f, v): bern(P_UNSAFE[(bool(f), v)]) for f in (1, 0) for v in ("good", "poor")},
    }
    return bn


class RiskAgent:
    name = "RiskAgent"

    def __init__(self, world, bb, weather: str, threshold: float = 0.30, seed: int = 11):
        self.world, self.bb, self.threshold = world, bb, threshold
        conditions = load_conditions()
        self.cond = conditions[weather]
        self.bn = build_network(conditions)
        self.weather = weather
        rng = np.random.default_rng(seed)
        # Ground truth for this run (unknown to the agents) and the noisy water-sensor reading per cell.
        self.flooded, self.sensor = {}, {}
        for r in range(world.n_rows):
            for c in range(world.n_cols):
                cell = (r, c)
                if not world.passable(cell):
                    continue
                p_f = self.cond["p_flooding_flood_zone"] if world.is_flood_zone(cell) else self.cond["p_flooding_other"]
                fl = bool(rng.random() < p_f)
                p_hi = self.cond["p_water_high_if_flooded"] if fl else self.cond["p_water_high_if_dry"]
                self.flooded[cell], self.sensor[cell] = fl, bool(rng.random() < p_hi)
        self._cache: dict = {}

    def p_unsafe(self, cell) -> float:
        """P(Unsafe | Weather, FloodZone, WaterSensor) by enumeration over Flooding."""
        cell = tuple(cell)
        evidence = {"Weather": self.weather, "Zone": int(self.world.is_flood_zone(cell)),
                    "Water": int(self.sensor.get(cell, False))}
        key = tuple(evidence.values())
        if key not in self._cache:
            self._cache[key] = self.bn.query("Unsafe", evidence)[1]      # Part 4 enumeration
        return self._cache[key]

    def route_risk(self, path) -> float:
        q = 1.0
        for cell in path:
            q *= 1 - self.p_unsafe(cell)
        return 1 - q

    def assess(self, t, robot_id, job_id, path) -> dict:
        risk = self.route_risk(path)
        worst = max(path, key=self.p_unsafe) if path else None
        verdict = "ok" if risk <= self.threshold else "too_risky"
        self.bb.post(t, self.name, "risk_assessment", to="PlannerAgent", robot=robot_id, job=job_id,
                     route_risk=round(risk, 3), threshold=self.threshold, verdict=verdict,
                     worst_cell=list(worst) if worst else None)
        return {"risk": risk, "verdict": verdict}
