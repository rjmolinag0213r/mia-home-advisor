"""Perception Agent (Part 2: object classifier).

Classifies what a robot's sensors see in the next cell as package / door / person / obstacle with a
confidence. Gaussian Naive Bayes in NumPy, trained on synthetic sensor readings
(height cm, width cm, temperature C, motion 0-1). Rain adds sensor noise (sensor_readings.csv), which
lowers confidence; below `min_conf` the robot treats the cell as blocked (conservative choice).
"""
from __future__ import annotations

import numpy as np

CLASSES = ["package", "door", "person", "obstacle"]
MEANS = {"package": [30, 40, 21, 0.0], "door": [210, 95, 22, 0.0], "person": [168, 50, 34, 0.8],
         "obstacle": [95, 110, 24, 0.05]}
STDS = {"package": [8, 10, 2, 0.05], "door": [8, 10, 2, 0.05], "person": [12, 9, 2, 0.2], "obstacle": [25, 30, 3, 0.1]}


class PerceptionAgent:
    name = "PerceptionAgent"

    def __init__(self, bb, noise_std: float = 1.0, seed: int = 7, min_conf: float = 0.6):
        self.bb, self.noise, self.min_conf = bb, noise_std, min_conf
        self.rng = np.random.default_rng(seed)
        X, y = [], []
        train_rng = np.random.default_rng(0)
        for i, c in enumerate(CLASSES):
            X.append(train_rng.normal(MEANS[c], STDS[c], size=(300, 4)))
            y += [i] * 300
        X, y = np.vstack(X), np.array(y)
        self.mu = np.array([X[y == i].mean(0) for i in range(len(CLASSES))])
        self.var = np.array([X[y == i].var(0) for i in range(len(CLASSES))]) + 1e-6

    def sense(self, true_class: str) -> np.ndarray:
        """Simulated sensor reading of an object; noise grows with the weather's sensor_noise_std."""
        s = np.array(STDS[true_class]) * self.noise
        return self.rng.normal(MEANS[true_class], s)

    def classify(self, x) -> tuple[str, float]:
        x = np.asarray(x, float)
        ll = -0.5 * (((x - self.mu) ** 2) / self.var + np.log(2 * np.pi * self.var)).sum(1)
        p = np.exp(ll - ll.max())
        p /= p.sum()
        i = int(p.argmax())
        return CLASSES[i], float(p[i])

    def observe(self, t, robot_id, cell, true_class: str | None) -> dict:
        """What the robot believes is in `cell`. None = nothing there (but rain can create phantom readings)."""
        if true_class is None:
            return {"class": None, "confidence": 1.0, "blocking": False}
        cls, conf = self.classify(self.sense(true_class))
        blocking = cls in ("person", "obstacle") or conf < self.min_conf
        self.bb.post(t, self.name, "perception", to=robot_id, robot=robot_id, cell=list(cell), seen=cls,
                     confidence=round(conf, 3), truth=true_class, blocking=blocking)
        return {"class": cls, "confidence": conf, "blocking": blocking}
