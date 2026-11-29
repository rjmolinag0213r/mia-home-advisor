"""Project 4 component: LSTM and Transformer forecasters for each ZIP's monthly median days on market.

Input: last L=12 monthly Redfin windows; output: the next H=3 months. Metrics: MAE, MAPE, MASE
(scaled by the in-sample naive one-step error, Hyndman & Koehler 2006), vs. a naive last-value baseline.
Prediction intervals come from MC Dropout (dropout on at inference, 10th-90th percentile).
"""
from __future__ import annotations

import math

import numpy as np
import torch
from torch import nn

from src.common import redfin
from src.mlops import utils
from src.sequential.windowing import make_windows, split_by_time, train_months, zip_scale

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


class LSTMForecaster(nn.Module):
    def __init__(self, H, hidden=32, layers=1, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(1, hidden, layers, batch_first=True)
        self.drop = nn.Dropout(dropout)
        self.head = nn.Linear(hidden, H)

    def forward(self, x):                      # x: (B, L)
        h, _ = self.lstm(x.unsqueeze(-1))
        return self.head(self.drop(h[:, -1]))


class TransformerForecaster(nn.Module):
    """Encoder-only Transformer over the L monthly steps (sinusoidal positions, mean-pooled)."""

    def __init__(self, H, L, d_model=32, nhead=4, layers=2, dropout=0.2):
        super().__init__()
        self.inp = nn.Linear(1, d_model)
        pos = torch.arange(L).unsqueeze(1)
        div = torch.exp(torch.arange(0, d_model, 2) * (-math.log(10000.0) / d_model))
        pe = torch.zeros(L, d_model)
        pe[:, 0::2], pe[:, 1::2] = torch.sin(pos * div), torch.cos(pos * div)
        self.register_buffer("pe", pe)
        layer = nn.TransformerEncoderLayer(d_model, nhead, 4 * d_model, dropout, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, layers)
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(d_model, H))

    def forward(self, x):
        z = self.enc(self.inp(x.unsqueeze(-1)) + self.pe)
        return self.head(z.mean(1))


def train_forecaster(model, Xtr, Ytr, Xva, Yva, tcfg, seed, quick=False):
    utils.set_seed(seed)
    model = model.to(DEVICE)
    opt = torch.optim.Adam(model.parameters(), lr=tcfg["lr"])
    xt, yt = torch.tensor(Xtr, device=DEVICE), torch.tensor(Ytr, device=DEVICE)
    xv, yv = torch.tensor(Xva, device=DEVICE), torch.tensor(Yva, device=DEVICE)
    gen = torch.Generator().manual_seed(seed)
    best, state, wait = float("inf"), None, 0
    for _ in range(4 if quick else tcfg["max_epochs"]):
        model.train()
        order = torch.randperm(len(xt), generator=gen).to(DEVICE)
        for i in range(0, len(xt), tcfg["batch_size"]):
            b = order[i:i + tcfg["batch_size"]]
            opt.zero_grad()
            nn.functional.l1_loss(model(xt[b]), yt[b]).backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            v = nn.functional.l1_loss(model(xv), yv).item()
        if v < best - 1e-4:
            best, wait, state = v, 0, {k: t.detach().clone() for k, t in model.state_dict().items()}
        else:
            wait += 1
            if wait >= tcfg["patience"]:
                break
    model.load_state_dict(state)
    return model.eval()


def mc_predict(model, X, samples=50, q=(0.1, 0.9)):
    model.train()
    x = torch.tensor(X, device=DEVICE)
    with torch.no_grad():
        runs = torch.stack([model(x) for _ in range(samples)]).cpu().numpy()
    model.eval()
    return runs.mean(0), np.quantile(runs, q[0], axis=0), np.quantile(runs, q[1], axis=0)


def forecast_metrics(y_true, y_pred, mase_scale):
    err = np.abs(y_true - y_pred)
    return {"mae": float(err.mean()),
            "mape": float((err / np.maximum(np.abs(y_true), 1.0)).mean() * 100),
            "mase": float((err / mase_scale[:, None]).mean())}


def prepare(df, scfg):
    M, zips, months = redfin.monthly_matrix(df, scfg["series"])
    L, H = scfg["window"], scfg["horizon"]
    T = M.shape[1]
    tm = train_months(T, H)
    scale = zip_scale(M, tm)
    X, Y, zi, end = make_windows(M / scale, L, H)
    sp = split_by_time(end, T, H)
    # MASE scale: mean absolute one-step change of each ZIP over the training months
    naive_scale = np.maximum(np.abs(np.diff(M[:, :tm], axis=1)).mean(axis=1), 1e-6)
    return {"M": M, "zips": zips, "months": months, "scale": scale, "X": X, "Y": Y, "zi": zi, "split": sp,
            "naive_scale": naive_scale, "L": L, "H": H}


def run(df, cfg: dict, logger_factory, artifacts_dir) -> dict:
    scfg, seed, quick = cfg["sequential"], cfg["seed"], cfg.get("quick", False)
    d = prepare(df, scfg)
    X, Y, zi, sp = d["X"], d["Y"], d["zi"], d["split"]
    sc = d["scale"][zi][:, 0]
    truth = Y[sp["test"]] * sc[sp["test"], None]
    mase_scale = d["naive_scale"][zi[sp["test"]]]
    naive = np.repeat(X[sp["test"], -1:], d["H"], axis=1) * sc[sp["test"], None]
    results = {"naive_last_value": forecast_metrics(truth, naive, mase_scale)}
    log = logger_factory("sequential", {"model": "naive_last_value", "L": d["L"], "H": d["H"]},
                         notes="baseline: repeat last month")
    for k, v in results["naive_last_value"].items():
        log.metric(k, v)
    models = {
        "lstm": LSTMForecaster(d["H"], **scfg["lstm"]),
        "transformer": TransformerForecaster(d["H"], d["L"], **scfg["transformer"]),
    }
    trained = {}
    for name, m in models.items():
        m = train_forecaster(m, X[sp["train"]], Y[sp["train"]], X[sp["validation"]], Y[sp["validation"]],
                             scfg["train"], seed, quick)
        mean, lo, hi = mc_predict(m, X[sp["test"]], scfg["mc_dropout_samples"], scfg["interval"])
        pred, lo, hi = (a * sc[sp["test"], None] for a in (mean, lo, hi))
        met = forecast_metrics(truth, pred, mase_scale)
        met["interval_coverage"] = float(((truth >= lo) & (truth <= hi)).mean())
        # Split-conformal fix: MC Dropout intervals are usually too narrow, so widen them with the
        # 80% quantile of VALIDATION absolute errors (per horizon step, in scaled units).
        with torch.no_grad():
            val_pred = m(torch.tensor(X[sp["validation"]], device=DEVICE)).cpu().numpy()
        n_val = int(sp["validation"].sum())
        level = min(1.0, (scfg["interval"][1] - scfg["interval"][0]) * (1 + 1 / max(n_val, 1)))
        q_scaled = np.quantile(np.abs(val_pred - Y[sp["validation"]]), level, axis=0)
        q = q_scaled * sc[sp["test"], None]
        met["conformal_coverage"] = float(((truth >= pred - q) & (truth <= pred + q)).mean())
        x1 = torch.tensor(X[sp["test"]][:1], device=DEVICE)
        x32 = torch.tensor(X[sp["test"]][:32], device=DEVICE)
        f = lambda x: m(x)  # noqa: E731
        with torch.no_grad():
            lat1, _ = utils.latency_ms(f, x1)
            lat32, _ = utils.latency_ms(f, x32)
        params = {"model": name, "L": d["L"], "H": d["H"], **scfg[name]}
        log = logger_factory("sequential", params, notes=f"{name}; DOM forecast for {d['months'][-3].strftime('%b')}-"
                                                         f"{d['months'][-1].strftime('%b %Y')} windows")
        for k, v in met.items():
            log.metric(k, v, lat1)
        log.metric("latency_ms_batch32", lat32, lat32)
        results[name] = {**met, "latency_ms_b1": lat1, "latency_ms_b32": lat32,
                         "conformal_q_scaled": [round(float(v), 5) for v in q_scaled]}
        trained[name] = (m, pred, pred - q, pred + q)
    _plots(artifacts_dir, d, truth, trained)
    return {"results": results, "models": {k: v[0] for k, v in trained.items()}, "prep": d}


def _plots(out, d, truth, trained):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    zips = d["zips"]
    sp, zi = d["split"], d["zi"]
    test_zip = zi[sp["test"]]
    pick = [k for k, z in enumerate(test_zip) if zips[z] in ("33127", "33056", "33142")][:3] or [0, 1, 2]
    fig, axes = plt.subplots(1, len(pick), figsize=(5 * len(pick), 3.6), sharey=False)
    axes = np.atleast_1d(axes)
    months = d["months"]
    T, H = len(months), d["H"]
    for ax, k in zip(axes, pick):
        z = test_zip[k]
        ax.plot(months, d["M"][z], color="#888", label="actual")
        for name, color in (("lstm", "#A855F7"), ("transformer", "#14B8A6")):
            _, pred, lo, hi = trained[name]
            ax.plot(months[T - H:], pred[k], "o-", color=color, label=name)
            ax.fill_between(months[T - H:], lo[k], hi[k], color=color, alpha=0.18)
        ax.axhline(75, ls="--", color="#FB7185", lw=1, label="75 days")
        ax.set_title(f"ZIP {zips[z]}: median days on market")
        ax.tick_params(axis="x", labelrotation=45)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "sequential_forecasts.png", dpi=140)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6, 3.6))
    for name, color in (("lstm", "#A855F7"), ("transformer", "#14B8A6")):
        ax.hist((trained[name][1] - truth).ravel(), bins=40, alpha=0.6, color=color, label=name)
    ax.set_xlabel("forecast - actual (days)")
    ax.set_title("Residuals, test windows")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "sequential_residuals.png", dpi=140)
    plt.close(fig)
