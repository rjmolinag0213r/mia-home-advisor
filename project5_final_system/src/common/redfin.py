"""Redfin ZIP-level data (Miami-Dade, Broward, Palm Beach; single-family; Oct 2023 – Sep 2026).

Shared by every component: the fast-market target, tabular features, the chronological split
(with a 9-month purge gap) and the monthly series used by the sequential forecasters.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ZIP, PERIOD, COUNTY = "Region Name", "Period Begin", "Source County"
DOM, PRICE, SOLD = "Median Days On Market (days)", "Median Sale Price NSA ($)", "Homes Sold"
CURRENT = [PRICE, DOM, SOLD, "Average Sale To List Ratio (%)", "Months Of Supply (months)", "Inventory",
           "Pending Sales", "Percent Active With Price Drops (%)", "Share Sold Below List (%)",
           "Median New Listing Price ($)"]
CHANGE_SOURCES = [PRICE, DOM, SOLD, "Inventory"]
FEATURES = CURRENT + [f"chg3_{c}" for c in CHANGE_SOURCES]
REQUIRED = [ZIP, PERIOD, COUNTY] + CURRENT


def load(path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={ZIP: str})
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Redfin file is missing columns: {missing}")
    df[PERIOD] = pd.to_datetime(df[PERIOD])
    if df.duplicated([ZIP, PERIOD]).any():
        raise ValueError("duplicate ZIP/month rows")
    return df.sort_values([ZIP, PERIOD]).reset_index(drop=True)


def _shift_exact(df: pd.DataFrame, col: str, months: int) -> pd.Series:
    """Value of `col` for the same ZIP exactly `months` later (negative = earlier); NaN when that month is missing."""
    key = df[[ZIP, PERIOD, col]].copy()
    key[PERIOD] = key[PERIOD] - pd.DateOffset(months=months)
    merged = df[[ZIP, PERIOD]].merge(key, on=[ZIP, PERIOD], how="left")
    return merged[col].to_numpy()


def build_tabular(df: pd.DataFrame, threshold_days: int = 75, horizon: int = 3) -> pd.DataFrame:
    """One row per ZIP-month: current-window features, 3-month changes, future DOM and the 0/1 target."""
    out = df.copy()
    out["future_dom"] = _shift_exact(out, DOM, horizon)       # window starting `horizon` months later: no overlap
    for c in CHANGE_SOURCES:
        prev = _shift_exact(out, c, -3)
        prev = np.where(prev == 0, np.nan, prev)
        out[f"chg3_{c}"] = (out[c].to_numpy() - prev) / prev
    out["target"] = (out["future_dom"] <= threshold_days).astype(int)
    out.loc[out["future_dom"].isna(), "target"] = -1             # unknown future (latest windows)
    return out


def split_masks(tab: pd.DataFrame, s: dict, gap_months: int = 9) -> dict:
    labelled = (tab["target"] >= 0) & tab[DOM].notna() & tab[PRICE].notna()
    p = tab[PERIOD]
    masks = {"train": labelled & (p <= s["train_end"]),
             "validation": labelled & p.between(s["val_start"], s["val_end"]),
             "test": labelled & p.between(s["test_start"], s["test_end"])}
    m = p.dt.to_period("M")
    for a, b in (("train", "validation"), ("validation", "test")):
        if m[masks[a]].max() + gap_months > m[masks[b]].min():
            raise ValueError(f"temporal gap between {a} and {b} is under {gap_months} months")
    return {k: v.to_numpy() for k, v in masks.items()}


def make_preprocessor() -> ColumnTransformer:
    num = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    return ColumnTransformer([("num", num, FEATURES),
                              ("county", OneHotEncoder(handle_unknown="ignore", sparse_output=False), [COUNTY])])


def tabular_arrays(tab: pd.DataFrame, masks: dict):
    """Fit the preprocessor on TRAIN rows only, transform every split. Returns (X, y, preprocessor, feature_names)."""
    pre = make_preprocessor().fit(tab.loc[masks["train"], FEATURES + [COUNTY]])
    X = {k: pre.transform(tab.loc[m, FEATURES + [COUNTY]]).astype(np.float32) for k, m in masks.items()}
    y = {k: tab.loc[m, "target"].to_numpy() for k, m in masks.items()}
    names = FEATURES + [f"county_{c}" for c in pre.named_transformers_["county"].categories_[0]]
    return X, y, pre, names


def monthly_matrix(df: pd.DataFrame, col: str = DOM, max_missing: float = 0.2):
    """ZIP x month matrix of `col`; ZIPs with > max_missing gaps dropped, the rest forward/back filled."""
    wide = df.pivot(index=ZIP, columns=PERIOD, values=col).sort_index(axis=1)
    keep = wide.isna().mean(axis=1) <= max_missing
    wide = wide[keep].ffill(axis=1).bfill(axis=1)
    return wide.to_numpy(dtype=np.float32), list(wide.index), list(wide.columns)
