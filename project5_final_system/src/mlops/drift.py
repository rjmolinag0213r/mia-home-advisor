"""Simple data-drift check: Population Stability Index (PSI) per feature, train vs. test."""
from __future__ import annotations

import numpy as np


def psi(expected, actual, bins: int = 10) -> float:
    e = np.asarray(expected, dtype=float)
    a = np.asarray(actual, dtype=float)
    e, a = e[np.isfinite(e)], a[np.isfinite(a)]
    if len(e) == 0 or len(a) == 0:
        return float("nan")
    edges = np.unique(np.quantile(e, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    pe = np.histogram(e, edges)[0] / len(e)
    pa = np.histogram(a, edges)[0] / len(a)
    pe, pa = np.clip(pe, 1e-4, None), np.clip(pa, 1e-4, None)
    return float(np.sum((pa - pe) * np.log(pa / pe)))


def drift_report(train_df, test_df, columns, threshold: float = 0.2) -> list[dict]:
    """PSI per column; > 0.2 is a common 'significant shift' rule of thumb."""
    out = []
    for c in columns:
        v = psi(train_df[c].to_numpy(), test_df[c].to_numpy())
        out.append({"feature": c, "psi": round(v, 4), "drift": bool(v > threshold)})
    return sorted(out, key=lambda r: -(r["psi"] if r["psi"] == r["psi"] else 0))
