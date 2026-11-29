"""Windowing utilities for the monthly ZIP series (history L months -> next H months)."""
from __future__ import annotations

import numpy as np


def make_windows(M: np.ndarray, L: int, H: int):
    """M: (n_zip, T). Returns X (n, L), Y (n, H), zip index (n,), target-end index (n,)."""
    xs, ys, zi, end = [], [], [], []
    n, T = M.shape
    for i in range(n):
        for s in range(T - L - H + 1):
            xs.append(M[i, s:s + L])
            ys.append(M[i, s + L:s + L + H])
            zi.append(i)
            end.append(s + L + H - 1)
    return np.array(xs, np.float32), np.array(ys, np.float32), np.array(zi), np.array(end)


def split_by_time(end_idx: np.ndarray, T: int, H: int):
    """Test = windows whose targets are the last H months; validation = the H windows before that.
    Training windows only use targets that end before the validation targets begin (no overlap)."""
    test = end_idx == T - 1                                  # targets: the last H months
    val = (end_idx >= T - 2 * H) & (end_idx <= T - 1 - H)    # targets end before the test targets start
    train = end_idx <= T - 3 * H                             # targets end before any validation target
    return {"train": train, "validation": val, "test": test}


def train_months(T: int, H: int) -> int:
    """Number of leading months that only training targets use (for scaling statistics)."""
    return T - 3 * H + 1


def zip_scale(M: np.ndarray, train_cols: int) -> np.ndarray:
    """Per-ZIP scale (mean of the training months) so one global model can serve every ZIP."""
    return np.maximum(M[:, :train_cols].mean(axis=1, keepdims=True), 1.0)
