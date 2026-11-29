"""Perception Agent (Part 2: object classifier).

Classifies what a robot's sensors see in the next cell as package / door / person / obstacle with a
confidence. The classifier is our Part 2 code, unchanged: legacy/part2/simple_linear.py LinearClassifier
(softmax regression trained with SGD), here trained on standardized synthetic sensor readings
(height cm, width cm, temperature C, motion 0-1) instead of image pixels; confidence = its softmax probability.
Rain adds sensor noise (sensor_readings.csv), which
lowers confidence; below `min_conf` the robot treats the cell as blocked (conservative choice).
"""
from __future__ import annotations

import numpy as np

from swarm.legacy_parts import part2_linear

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
        order = train_rng.permutation(len(y))            # Part 2's SGD walks batches in order: shuffle first
        X, y = X[order], y[order]
        self.center, self.scale = X.mean(0), X.std(0)
        state = np.random.get_state()                     # Part 2 initializes weights with np.random
        np.random.seed(0)
        self.model = part2_linear().LinearClassifier(lr=0.1, epochs=200, batch=16)
        self.model.fit((X - self.center) / self.scale, y)
        np.random.set_state(state)

    def sense(self, true_class: str) -> np.ndarray:
        """Simulated sensor reading of an object; noise grows with the weather's sensor_noise_std."""
        s = np.array(STDS[true_class]) * self.noise
        return self.rng.normal(MEANS[true_class], s)

    def classify(self, x) -> tuple[str, float]:
        z = ((np.asarray(x, float) - self.center) / self.scale)[None, :]
        p = self.model._softmax(z @ self.model.W + self.model.b)[0]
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
