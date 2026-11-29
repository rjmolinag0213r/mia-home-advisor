"""Generative component: VAE-style NumPy latent sampler for synthetic training rows.

We use probabilistic PCA (Tipping & Bishop, 1999), which is exactly a *linear* Gaussian VAE:
encoder z = W^T (x - mu), decoder x = mu + W z + noise, prior z ~ N(0, I). It is fitted in closed form
with NumPy, so it is fast, deterministic and easy to audit.

Guardrails from the brief:
- KL/likelihood filter: drop synthetic rows less likely (under the fitted Gaussian) than the
  `outlier_quantile` of real training rows.
- Per-class cap: synthetic rows per class <= minority-class count x cap.
- Every synthetic row is flagged (is_synthetic = True); synthetic rows never enter validation or test.
"""
from __future__ import annotations

import numpy as np


class LatentSampler:
    def __init__(self, latent_dim: int = 6, seed: int = 42):
        self.k, self.rng = latent_dim, np.random.default_rng(seed)

    def fit(self, X: np.ndarray) -> "LatentSampler":
        X = np.asarray(X, dtype=np.float64)
        self.mu = X.mean(0)
        Xc = X - self.mu
        U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
        d, k = X.shape[1], min(self.k, X.shape[1] - 1)
        eig = S ** 2 / max(len(X) - 1, 1)
        self.sigma2 = float(eig[k:].mean()) if d > k else 1e-6       # isotropic decoder noise
        self.W = Vt[:k].T * np.sqrt(np.maximum(eig[:k] - self.sigma2, 1e-9))
        self.cov = self.W @ self.W.T + self.sigma2 * np.eye(d)
        self.cov_inv = np.linalg.inv(self.cov)
        _, self.logdet = np.linalg.slogdet(self.cov)
        self.real_ll = self.log_likelihood(X)
        return self

    def log_likelihood(self, X) -> np.ndarray:
        D = np.asarray(X) - self.mu
        maha = np.einsum("ij,jk,ik->i", D, self.cov_inv, D)
        return -0.5 * (maha + self.logdet + D.shape[1] * np.log(2 * np.pi))

    def sample(self, n: int) -> np.ndarray:
        z = self.rng.standard_normal((n, self.W.shape[1]))
        noise = self.rng.standard_normal((n, len(self.mu))) * np.sqrt(self.sigma2)
        return self.mu + z @ self.W.T + noise

    def sample_filtered(self, n: int, outlier_quantile: float = 0.01) -> np.ndarray:
        """Draw until n samples pass the likelihood filter (cap the number of rounds)."""
        floor = np.quantile(self.real_ll, outlier_quantile)
        kept = []
        for _ in range(20):
            s = self.sample(max(n, 32) * 2)
            kept.append(s[self.log_likelihood(s) >= floor])
            if sum(len(k) for k in kept) >= n:
                break
        out = np.concatenate(kept)[:n]
        return out


def augment(X, y, frac: float, latent_dim: int = 6, seed: int = 42, outlier_quantile: float = 0.01,
            cap_vs_minority: float = 1.0, onehot_slice: slice | None = None):
    """Return (X_aug, y_aug, is_synthetic). frac = synthetic rows as a share of the real training rows."""
    X, y = np.asarray(X, np.float32), np.asarray(y)
    if frac <= 0:
        return X, y, np.zeros(len(X), bool)
    classes, counts = np.unique(y, return_counts=True)
    cap = int(counts.min() * cap_vs_minority)
    n_total = int(round(frac * len(X)))
    parts_x, parts_y = [X], [y]
    for c, cnt in zip(classes, counts):
        n_c = min(int(round(n_total * cnt / len(y))), cap)
        if n_c == 0:
            continue
        s = LatentSampler(latent_dim, seed + int(c)).fit(X[y == c]).sample_filtered(n_c, outlier_quantile)
        if onehot_slice is not None:                 # snap the county one-hot block back to a valid category
            block = s[:, onehot_slice]
            s[:, onehot_slice] = (block == block.max(1, keepdims=True)).astype(float)
        parts_x.append(s.astype(np.float32))
        parts_y.append(np.full(len(s), c))
    Xa, ya = np.concatenate(parts_x), np.concatenate(parts_y)
    flag = np.zeros(len(Xa), bool)
    flag[len(X):] = True
    return Xa, ya, flag


def run(data, cfg: dict, logger_factory, train_fn, eval_fn) -> dict:
    """Ablation: train the neural model with 0% / 10% / 25% synthetic rows; same validation/test."""
    gcfg, seed = cfg["generative"], cfg["seed"]
    X, y, names = data["X"], data["y"], data["feature_names"]
    county = [i for i, n in enumerate(names) if n.startswith("county_")]
    onehot = slice(min(county), max(county) + 1) if county else None
    rows = {}
    for frac in gcfg["mix_fractions"]:
        Xa, ya, flag = augment(X["train"], y["train"], frac, gcfg["latent_dim"], seed, gcfg["outlier_quantile"],
                               gcfg["cap_per_class_vs_minority"], onehot)
        model = train_fn(Xa, ya)
        met = eval_fn(model)
        log = logger_factory("generative", {"synthetic_frac": frac, "latent_dim": gcfg["latent_dim"],
                                            "n_synthetic": int(flag.sum())},
                             notes=f"MLP trained with {int(frac * 100)}% synthetic rows (flagged); test Mar-Apr 2026")
        for k in ("roc_auc", "f1_macro", "ece", "accuracy"):
            log.metric(k, met[k])
        rows[frac] = {**met, "n_synthetic": int(flag.sum())}
    base = rows[0.0]
    for frac, r in rows.items():
        r["delta_auc_vs_0"] = r["roc_auc"] - base["roc_auc"]
        r["delta_f1_vs_0"] = r["f1_macro"] - base["f1_macro"]
    return rows
