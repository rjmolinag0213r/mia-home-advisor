"""Projects 1-2 component: classic classification + regression behind a slim fit/predict/proba adapter.

- Classification: Logistic Regression and Random Forest -> P(fast market next quarter).
- Regression: Ridge -> future median days on market (same features).
"""
from __future__ import annotations

import pickle

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import mean_absolute_error, r2_score

from src.mlops import utils
from src.mlops.eval_pipeline import classification_metrics


class TabularAdapter:
    """One interface for every classic model, so the orchestrator and the API treat them the same."""

    KINDS = {"logistic_regression": LogisticRegression, "random_forest": RandomForestClassifier, "ridge": Ridge}

    def __init__(self, kind: str, seed: int = 42, **params):
        cls = self.KINDS[kind]
        if kind != "ridge":
            params.setdefault("random_state", seed)
        self.kind, self.model = kind, cls(**params)

    def fit(self, X, y):
        self.model.fit(X, y)
        return self

    def predict(self, X):
        return self.model.predict(X)

    def predict_proba(self, X):
        if not hasattr(self.model, "predict_proba"):
            raise AttributeError(f"{self.kind} is a regressor")
        return self.model.predict_proba(X)[:, 1]


def run(data, cfg: dict, logger_factory) -> dict:
    """Train LR + RF (classification) and Ridge (regression); log test metrics + latency. Returns a summary."""
    X, y, tab, masks = data["X"], data["y"], data["tab"], data["masks"]
    seed, ccfg = cfg["seed"], cfg["classic"]
    summary = {}
    for kind in ("logistic_regression", "random_forest"):
        m = TabularAdapter(kind, seed, **ccfg[kind]).fit(X["train"], y["train"])
        p = m.predict_proba(X["test"])
        met = classification_metrics(y["test"], p)
        lat1, _ = utils.latency_ms(m.predict_proba, X["test"][:1])
        lat32, _ = utils.latency_ms(m.predict_proba, X["test"][:32])
        log = logger_factory("classic", {"model": kind, **ccfg[kind]}, notes=f"{kind}; test Mar-Apr 2026")
        for k, v in met.items():
            log.metric(k, v, lat1)
        log.metric("latency_ms_batch32", lat32, lat32)
        summary[kind] = {**met, "latency_ms_b1": lat1, "latency_ms_b32": lat32, "model": m,
                         "val_auc": classification_metrics(y["validation"], m.predict_proba(X["validation"]))["roc_auc"]}
    # Regression: future median days on market (train rows with a known future value)
    fut = {k: tab.loc[masks[k], "future_dom"].to_numpy() for k in ("train", "test")}
    ok = {k: np.isfinite(fut[k]) for k in fut}
    reg = TabularAdapter("ridge", seed, **ccfg["ridge"]).fit(X["train"][ok["train"]], fut["train"][ok["train"]])
    pred = reg.predict(X["test"][ok["test"]])
    mae = mean_absolute_error(fut["test"][ok["test"]], pred)
    r2 = r2_score(fut["test"][ok["test"]], pred)
    log = logger_factory("classic", {"model": "ridge", **ccfg["ridge"]}, notes="ridge regression: future median DOM")
    log.metric("mae_days", mae)
    log.metric("r2", r2)
    summary["ridge"] = {"mae_days": mae, "r2": r2, "model": reg}
    best = max(("logistic_regression", "random_forest"), key=lambda k: summary[k]["val_auc"])
    summary["best"] = best                         # chosen on VALIDATION AUC, never on test
    return summary


def save(path, adapter: TabularAdapter, preprocessor, feature_names) -> None:
    with open(path, "wb") as f:
        pickle.dump({"adapter": adapter, "preprocessor": preprocessor, "features": feature_names}, f)


def load(path) -> dict:
    with open(path, "rb") as f:
        return pickle.load(f)
