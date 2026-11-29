"""Load the saved classic model and score raw feature rows (used by the API and tests)."""
from __future__ import annotations

import pandas as pd

from src.classic.train_tabular import load
from src.common import redfin


def predict_rows(model_path, rows: pd.DataFrame):
    bundle = load(model_path)
    X = bundle["preprocessor"].transform(rows[redfin.FEATURES + [redfin.COUNTY]])
    return bundle["adapter"].predict_proba(X)
