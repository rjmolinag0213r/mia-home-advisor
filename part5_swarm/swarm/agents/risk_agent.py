"""Risk Agent (Part 4: Bayesian network).

Network (per street cell):   Weather ─┐
                                      ├─> Flooding ──> WaterSensor (evidence)
                          FloodZone ──┘        │
                         Visibility(Weather) ──┴──> Unsafe
CPTs come from sensor_readings.csv. Inference: exact enumeration over Flooding given
Weather, FloodZone and the WaterSensor reading.  Route risk = 1 - prod(1 - P(Unsafe | evidence)).

Threshold (justified by expected cost): take a route only if P(unsafe) x C_fail < C_detour.
A stranded robot costs about 60 robot-minutes (recovery + late deliveries); a typical detour costs about
18 minutes, so theta = 18 / 60 = 0.30. Above theta the Planner looks for a safer route; if none exists the
decision goes to a human (approve / deny).
"""
from __future__ import annotations

import csv

import numpy as np

from swarm.world import ROOT

P_UNSAFE = {(True, "good"): 0.85, (True, "poor"): 0.92, (False, "good"): 0.002, (False, "poor"): 0.01}


def load_conditions(path="data/sensor_readings.csv") -> dict:
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return {r["condition"]: {k: (v if k in ("condition", "visibility") else float(v)) for k, v in r.items()}
                for r in csv.DictReader(f)}


class RiskAgent:
    name = "RiskAgent"

    def __init__(self, world, bb, weather: str, threshold: float = 0.30, seed: int = 11):
        self.world, self.bb, self.threshold = world, bb, threshold
        self.cond = load_conditions()[weather]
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
        if cell in self._cache:
            return self._cache[cell]
        zone = self.world.is_flood_zone(cell)
        prior = self.cond["p_flooding_flood_zone"] if zone else self.cond["p_flooding_other"]
        s = self.sensor.get(cell, False)
        num = {}
        for fl in (True, False):
            p_fl = prior if fl else 1 - prior
            p_hi = self.cond["p_water_high_if_flooded"] if fl else self.cond["p_water_high_if_dry"]
            num[fl] = p_fl * (p_hi if s else 1 - p_hi)
        z = num[True] + num[False]
        post_fl = num[True] / z
        vis = self.cond["visibility"]
        p = post_fl * P_UNSAFE[(True, vis)] + (1 - post_fl) * P_UNSAFE[(False, vis)]
        self._cache[cell] = p
        return p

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
