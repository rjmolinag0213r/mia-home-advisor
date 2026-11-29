"""Lightweight metrics logger: one RunLogger per component run, one CSV row per metric."""
from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score

from src.mlops import utils


class RunLogger:
    def __init__(self, runlog, component, seed, data_hash, config_hash, params: dict, notes: str = ""):
        self.runlog, self.component, self.seed = runlog, component, seed
        self.data_hash, self.config_hash = data_hash, config_hash
        self.params_json = json.dumps(params, separators=(",", ":"))[:255]
        self.notes = notes
        self.run_id = utils.new_run_id(component)
        self.commit = utils.git_commit()
        self.rows: list[dict] = []

    def metric(self, name: str, value: float, latency_ms: float | None = None, notes: str | None = None) -> dict:
        row = utils.log_row(
            self.runlog, run_id=self.run_id, timestamp=utils.utc_now(), git_commit=self.commit,
            data_hash=self.data_hash, config_hash=self.config_hash, seed=self.seed, component=self.component,
            metric_name=name, metric_value=round(float(value), 6),
            latency_ms="" if latency_ms is None else round(float(latency_ms), 4),
            params_json=self.params_json, notes=self.notes if notes is None else notes)
        self.rows.append(row)
        return row


def ece(probabilities, labels, bins: int = 10) -> float:
    """Expected calibration error on the predicted class (0 = perfectly calibrated)."""
    p = np.asarray(probabilities, dtype=float)
    y = np.asarray(labels)
    pred = (p >= 0.5).astype(int)
    conf = np.maximum(p, 1 - p)
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for i in range(bins):
        hi = conf <= edges[i + 1] if i == bins - 1 else conf < edges[i + 1]
        m = (conf >= edges[i]) & hi
        if m.any():
            total += m.mean() * abs((pred[m] == y[m]).mean() - conf[m].mean())
    return float(total)


def classification_metrics(labels, probabilities) -> dict:
    p = np.asarray(probabilities, dtype=float)
    pred = (p >= 0.5).astype(int)
    return {"accuracy": float(accuracy_score(labels, pred)),
            "f1_macro": float(f1_score(labels, pred, average="macro", zero_division=0)),
            "roc_auc": float(roc_auc_score(labels, p)),
            "ece": ece(p, labels)}
