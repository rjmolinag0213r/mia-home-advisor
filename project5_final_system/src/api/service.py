"""API facade over the trained components (FastAPI app + a CLI with the same four calls).

    uvicorn src.api.service:app --port 8600          # HTTP
    python src/api/service.py predict --zip 33127    # CLI
    python src/api/service.py recommend --customer B0001 --k 5
    python src/api/service.py forecast --zip 33127
    python src/api/service.py policy

Endpoints: POST /predict/tabular, POST /recommend/{customer_id}, POST /forecast/ts, GET /policy/gridworld.
Run `python src/integration/orchestrate.py --stages all` first so outputs/models/ exists.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
import yaml  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from src.classic.train_tabular import load as load_classic  # noqa: E402
from src.common import redfin  # noqa: E402
from src.graph import gnn_link_pred  # noqa: E402
from src.neural.train_mlp import DEVICE, MLP, mc_dropout  # noqa: E402
from src.rl.q_learning import GridWorld, policy_grid  # noqa: E402
from src.sequential.train_timeseries import LSTMForecaster, TransformerForecaster, mc_predict  # noqa: E402


class Service:
    """Loads every artifact once; each method returns plain JSON-able dicts."""

    def __init__(self, outputs="outputs", config="configs/default.yaml"):
        self.cfg = yaml.safe_load((ROOT / config).read_text(encoding="utf-8"))
        self.models = ROOT / outputs / "models"
        self._tab = None

    # ---- tabular -----------------------------------------------------------------------------
    def _latest_rows(self):
        if self._tab is None:
            df = redfin.load(ROOT / self.cfg["data"]["redfin"])
            tab = redfin.build_tabular(df)
            self._tab = tab.sort_values(redfin.PERIOD).groupby(redfin.ZIP).tail(1).set_index(redfin.ZIP)
        return self._tab

    def predict_tabular(self, zip_code: str | None = None, features: dict | None = None) -> dict:
        classic = load_classic(self.models / "classic.pkl")
        if features:
            row = pd.DataFrame([features])
            for c in redfin.FEATURES + [redfin.COUNTY]:
                row[c] = row.get(c, np.nan)
        else:
            tab = self._latest_rows()
            if zip_code not in tab.index:
                return {"error": f"no recent Redfin data for ZIP {zip_code}"}
            row = tab.loc[[zip_code]].reset_index()
        X = classic["preprocessor"].transform(row[redfin.FEATURES + [redfin.COUNTY]]).astype(np.float32)
        p_classic = float(classic["adapter"].predict_proba(X)[0])
        ck = torch.load(self.models / "mlp.pt", weights_only=False, map_location="cpu")
        mlp = MLP(ck["n_in"], tuple(ck["hidden"]), ck["dropout"])
        mlp.load_state_dict(ck["state"])
        mean, std = mc_dropout(mlp.to(DEVICE).eval(), X, 30, ck["T"])
        p_mlp = float(mean[0])
        p = (p_classic + p_mlp) / 2                      # soft vote
        review = abs(p - 0.5) < 0.15 or float(std[0]) > 0.15
        return {"zip": zip_code, "p_fast_classic": round(p_classic, 3), "p_fast_mlp": round(p_mlp, 3),
                "mlp_uncertainty_std": round(float(std[0]), 3), "p_fast_ensemble": round(p, 3),
                "label": "fast" if p >= 0.5 else "slow", "needs_human_review": bool(review),
                "note": "ZIP-level market screen, not a prediction for one house"}

    # ---- graph -------------------------------------------------------------------------------
    def recommend(self, customer_id: str, k: int = 5, scorer: str = "adamic_adar") -> dict:
        edges = list(pd.read_csv(ROOT / self.cfg["data"]["graph_edges"], dtype=str).itertuples(index=False, name=None))
        score, c2p, p2c = gnn_link_pred.make_scorer(edges, scorer)
        if customer_id not in c2p:
            return {"error": f"unknown buyer {customer_id}"}
        recs = gnn_link_pred.recommend(score, c2p, sorted(p2c), customer_id, k)
        return {"customer_id": customer_id, "scorer": scorer, "saved": sorted(c2p[customer_id]),
                "recommended": [{"zip": p, "score": round(score(customer_id, p), 3)} for p in recs],
                "data": "synthetic buyers (no real people)"}

    # ---- sequential --------------------------------------------------------------------------
    def forecast(self, zip_code: str, model: str = "transformer") -> dict:
        ck = torch.load(self.models / "forecasters.pt", weights_only=False, map_location="cpu")
        if zip_code not in ck["zips"]:
            return {"error": f"no complete monthly series for ZIP {zip_code}"}
        i = ck["zips"].index(zip_code)
        L, H, scfg = ck["L"], ck["H"], ck["cfg"]
        net = (TransformerForecaster(H, L, **scfg["transformer"]) if model == "transformer"
               else LSTMForecaster(H, **scfg["lstm"]))
        net.load_state_dict(ck[model])
        series = np.array(ck["M"][i], np.float32)
        scale = ck["scale"][i][0]
        x = (series[-L:] / scale)[None, :]
        mean = mc_predict(net.to(DEVICE).eval(), x, 50, tuple(scfg["interval"]))[0][0] * scale
        q = np.array(ck["conformal_q"][model]) * scale            # conformal 80% half-width per month
        lo, hi = mean - q, mean + q
        last = pd.Period(ck["months"][-1], "M")
        return {"zip": zip_code, "model": model, "series": "median days on market",
                "history_last_6": [round(float(v), 1) for v in series[-6:]],
                "forecast": [{"window_start": str(last + h + 1), "days": round(float(m), 1),
                              "low_80": round(float(a), 1), "high_80": round(float(b), 1)}
                             for h, (m, a, b) in enumerate(zip(mean, lo, hi))]}

    # ---- RL ----------------------------------------------------------------------------------
    def policy(self) -> dict:
        rl = yaml.safe_load((ROOT / "configs" / "rl.yaml").read_text(encoding="utf-8"))
        env = GridWorld.from_csv(ROOT / self.cfg["data"]["gridworld"], start=rl["start"], goal=rl["goal"])
        Q = np.load(self.models / "q_table.npy")
        return {"policy": policy_grid(env, Q), "rewards": env.R.tolist(), "start": rl["start"], "goal": rl["goal"]}


class TabularIn(BaseModel):
    zip: str | None = None
    features: dict | None = None


class ForecastIn(BaseModel):
    zip: str
    model: str = "transformer"


def create_app(outputs="outputs"):
    from fastapi import FastAPI, HTTPException

    svc = Service(outputs)
    app = FastAPI(title="MIA Market Intelligence API", version="1.0")

    def check(res):
        if "error" in res:
            raise HTTPException(404, res["error"])
        return res

    @app.post("/predict/tabular")
    def predict(body: TabularIn):
        return check(svc.predict_tabular(body.zip, body.features))

    @app.post("/recommend/{customer_id}")
    def recommend(customer_id: str, k: int = 5, scorer: str = "adamic_adar"):
        return check(svc.recommend(customer_id, k, scorer))

    @app.post("/forecast/ts")
    def forecast(body: ForecastIn):
        return check(svc.forecast(body.zip, body.model))

    @app.get("/policy/gridworld")
    def policy():
        return svc.policy()

    return app


try:
    app = create_app()
except Exception:      # models not trained yet / FastAPI missing: the CLI still works
    app = None


def main(argv=None):
    ap = argparse.ArgumentParser(description="MIA Market Intelligence CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("predict")
    p.add_argument("--zip", required=True)
    r = sub.add_parser("recommend")
    r.add_argument("--customer", required=True)
    r.add_argument("--k", type=int, default=5)
    f = sub.add_parser("forecast")
    f.add_argument("--zip", required=True)
    f.add_argument("--model", default="transformer", choices=["transformer", "lstm"])
    sub.add_parser("policy")
    a = ap.parse_args(argv)
    svc = Service()
    res = {"predict": lambda: svc.predict_tabular(a.zip), "recommend": lambda: svc.recommend(a.customer, a.k),
           "forecast": lambda: svc.forecast(a.zip, a.model), "policy": svc.policy}[a.cmd]()
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
