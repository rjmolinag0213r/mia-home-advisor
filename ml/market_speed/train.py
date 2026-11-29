"""
train.py - Train, compare and export MIA's Market Speed model (GPU when available).

Question (from the CAI 4510C Project 3): using what Redfin reports about a ZIP code
today, will its median days on market be 75 days or less ("fast market") in the next,
non-overlapping three-month window?

What this script adds to Project 3:
  1. Runs the neural networks on the GPU (CUDA) when PyTorch can see one.
  2. Tries improvements that the GPU makes cheap: 20-seed ensembles of the MLP and
     LSTM, an "extended" feature set, and a blend of Logistic Regression + MLP + LSTM.
  3. Picks the winner by the MEAN VALIDATION ROC-AUC over the 3 chronological folds.
     The test months are never used to choose anything; they are only reported.
  4. Retrains the winner on the most recent data and writes the forecast for every
     ZIP code's latest window to data/market_speed.json, which the web app reads.
     (The app itself needs no ML libraries.)

Run (from the project root, in an environment with torch, scikit-learn, pandas):
    python ml/market_speed/train.py            # full run, a few minutes on a GPU
    python ml/market_speed/train.py --quick    # 3 seeds instead of 20, for a smoke test
"""
import argparse
import json
import random
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import data_tools  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
APP_FILE = ROOT / "data" / "market_speed.json"
RESULTS = config.RESULTS_FOLDER
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# Production split: train on everything up to Jun 2025, early-stop on the most recent
# labelled months (Mar-Apr 2026), keeping the same 9-month gap rule as the folds.
PRODUCTION = {"train_end": "2025-06-01", "validation_start": "2026-03-01", "validation_end": "2026-04-01"}
SPLITS = ("validation", "test")


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def ece(probabilities, labels, bins=10):
    """Expected calibration error, as in Project 3 (0 = perfectly calibrated)."""
    predicted = (probabilities >= 0.5).astype(int)
    confidence = np.maximum(probabilities, 1 - probabilities)
    edges = np.linspace(0, 1, bins + 1)
    total = 0.0
    for i in range(bins):
        upper = (confidence <= edges[i + 1]) if i == bins - 1 else (confidence < edges[i + 1])
        inside = (confidence >= edges[i]) & upper
        if inside.any():
            total += inside.mean() * abs((predicted[inside] == labels[inside]).mean() - confidence[inside].mean())
    return float(total)


def metrics(labels, probabilities):
    predicted = (probabilities >= 0.5).astype(int)
    return {
        "n": int(len(labels)),
        "roc_auc": float(roc_auc_score(labels, probabilities)),
        "accuracy": float(accuracy_score(labels, predicted)),
        "f1_macro": float(f1_score(labels, predicted, average="macro", zero_division=0)),
        "ece": ece(probabilities, labels),
    }


# ---------------------------------------------------------------------------
# Neural networks (same architectures as Project 3)
# ---------------------------------------------------------------------------

class MLP(nn.Module):
    def __init__(self, inputs, h1=128, h2=64, dropout=0.2):
        super().__init__()
        self.layers = nn.Sequential(nn.Linear(inputs, h1), nn.ReLU(), nn.Dropout(dropout),
                                    nn.Linear(h1, h2), nn.ReLU(), nn.Linear(h2, 2))

    def forward(self, x):
        return self.layers(x)


class LSTM(nn.Module):
    def __init__(self, inputs, hidden=64):
        super().__init__()
        self.lstm = nn.LSTM(inputs, hidden, batch_first=True)
        self.out = nn.Linear(hidden, 2)

    def forward(self, x):
        states, _ = self.lstm(x)
        return self.out(states[:, -1, :])


def seed_all(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def train_network(make_model, x_train, y_train, x_val, y_val, seed, weight_decay=0.0):
    """Adam + early stopping on validation ROC-AUC (patience 7, max 40 epochs), on DEVICE."""
    seed_all(seed)
    model = make_model().to(DEVICE)
    xt = torch.tensor(x_train, device=DEVICE)
    yt = torch.tensor(y_train, dtype=torch.long, device=DEVICE)
    xv = torch.tensor(x_val, device=DEVICE)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.LEARNING_RATE, weight_decay=weight_decay)
    loss_fn = nn.CrossEntropyLoss()
    generator = torch.Generator(device="cpu").manual_seed(seed)
    best_auc, best_state, waited = -1.0, None, 0
    for _ in range(config.MAX_EPOCHS):
        model.train()
        order = torch.randperm(len(xt), generator=generator).to(DEVICE)
        for start in range(0, len(xt), config.BATCH_SIZE):
            batch = order[start:start + config.BATCH_SIZE]
            optimizer.zero_grad()
            loss_fn(model(xt[batch]), yt[batch]).backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            p = torch.softmax(model(xv), 1)[:, 1].cpu().numpy()
        auc = roc_auc_score(y_val, p)
        if auc > best_auc + config.MIN_AUC_IMPROVEMENT:
            best_auc, waited = auc, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            waited += 1
            if waited >= config.EARLY_STOPPING_PATIENCE:
                break
    model.load_state_dict(best_state)
    model.eval()
    return model


def predict(model, x):
    with torch.no_grad():
        return torch.softmax(model(torch.tensor(x, device=DEVICE)), 1)[:, 1].cpu().numpy()


NETWORKS = {  # name -> (builder(n_inputs), uses sequences?, weight decay)
    "MLP": (lambda n: MLP(n), False, 0.0),
    "MLP wd": (lambda n: MLP(n, dropout=0.3), False, 1e-4),
    "LSTM": (lambda n: LSTM(n), True, 0.0),
}


# ---------------------------------------------------------------------------
# One fold: every candidate's validation and test probabilities
# ---------------------------------------------------------------------------

def run_fold(data, feature_names, sequences, masks, seeds):
    tab, _ = data_tools.scale_tabular_features(data, masks, feature_names)
    seq = data_tools.scale_sequences(sequences, masks)
    y = data_tools.get_labels(data, masks)
    out = {}

    lr = LogisticRegression(max_iter=2000, random_state=config.RANDOM_SEED).fit(tab["train"], y["train"])
    out["Logistic Regression"] = {s: lr.predict_proba(tab[s])[:, 1] for s in SPLITS}
    hgb = HistGradientBoostingClassifier(max_iter=100, min_samples_leaf=30,
                                         random_state=config.RANDOM_SEED).fit(tab["train"], y["train"])
    out["HistGradientBoosting"] = {s: hgb.predict_proba(tab[s])[:, 1] for s in SPLITS}

    for name, (build, uses_seq, wd) in NETWORKS.items():
        xs = seq if uses_seq else tab
        n_in = xs["train"].shape[-1]
        nets = [train_network(lambda: build(n_in), xs["train"], y["train"], xs["validation"], y["validation"], s, wd)
                for s in seeds]
        out[name + " (1 seed)"] = {s: predict(nets[0], xs[s]) for s in SPLITS}
        out[f"{name} ensemble ({len(seeds)} seeds)"] = {
            s: np.mean([predict(m, xs[s]) for m in nets], axis=0) for s in SPLITS}

    k = len(seeds)
    out["Blend: LR + MLP + LSTM ensembles"] = {
        s: (out["Logistic Regression"][s] + out[f"MLP ensemble ({k} seeds)"][s]
            + out[f"LSTM ensemble ({k} seeds)"][s]) / 3 for s in SPLITS}
    return out, y


def experiment(seeds):
    rows = []  # one row per (feature set, model, fold)
    for feature_set in ("base", "extended"):
        data, sequences, names = data_tools.prepare_modeling_data(feature_set=feature_set)
        for fold in config.BACKTEST_FOLDS:
            masks = data_tools.make_time_split_masks(data, fold["train_end"], fold["validation_start"],
                                                     fold["validation_end"], fold["test_start"], fold["test_end"])
            t0 = time.perf_counter()
            preds, y = run_fold(data, names, sequences, masks, seeds)
            print(f"  {feature_set:8s} fold {fold['fold']} ({fold['test_label']}): {time.perf_counter() - t0:.1f}s")
            for model_name, p in preds.items():
                rows.append({"feature_set": feature_set, "model": model_name, "fold": fold["fold"],
                             "test_label": fold["test_label"],
                             "validation": metrics(y["validation"], p["validation"]),
                             "test": metrics(y["test"], p["test"])})
    return rows


def summarize(rows):
    table = {}
    for r in rows:
        key = (r["feature_set"], r["model"])
        t = table.setdefault(key, {"val": [], "test": [], "main": None})
        t["val"].append(r["validation"]["roc_auc"])
        t["test"].append(r["test"]["roc_auc"])
        if r["fold"] == 3:
            t["main"] = r["test"]
    out = [{"feature_set": fs, "model": m,
            "mean_validation_auc": float(np.mean(t["val"])),
            "mean_test_auc_3_folds": float(np.mean(t["test"])),
            "test_auc_by_fold": [round(a, 4) for a in t["test"]],
            "main_test_mar_apr_2026": t["main"]} for (fs, m), t in table.items()]
    return sorted(out, key=lambda r: -r["mean_validation_auc"])


# ---------------------------------------------------------------------------
# Production forecast for the web app
# ---------------------------------------------------------------------------

def window_label(start):
    """Redfin rolling window that begins in `start`: 'Jul–Sep 2026'."""
    start = pd.Timestamp(start)
    end = start + pd.DateOffset(months=2)
    first = start.strftime("%b") if start.year == end.year else start.strftime("%b %Y")  # "Dec 2025–Feb 2026"
    return f"{first}–{end.strftime('%b %Y')}"


def export_forecasts(winner, seeds, summary):
    feature_set, name = winner["feature_set"], winner["model"]
    labelled, seq_l, names = data_tools.prepare_modeling_data(feature_set=feature_set)
    everything, seq_all, _ = data_tools.prepare_modeling_data(feature_set=feature_set, require_target=False)
    latest = everything[config.PERIOD_COLUMN].max()
    newest = (everything[config.PERIOD_COLUMN] == latest).to_numpy()

    # Production split + the newest window of every ZIP code as a "forecast" partition.
    period = labelled[config.PERIOD_COLUMN]
    combined = pd.concat([labelled, everything[newest]], ignore_index=True)
    sequences = np.concatenate([seq_l, seq_all[newest]])
    pad = np.zeros(int(newest.sum()), bool)
    masks = {
        "train": np.concatenate([(period <= pd.Timestamp(PRODUCTION["train_end"])).to_numpy(), pad]),
        "validation": np.concatenate([period.between(PRODUCTION["validation_start"],
                                                     PRODUCTION["validation_end"]).to_numpy(), pad]),
        "forecast": np.concatenate([np.zeros(len(labelled), bool), ~pad]),
    }
    tab, _ = data_tools.scale_tabular_features(combined, masks, names)
    seq = data_tools.scale_sequences(sequences, masks)
    y_train = combined.loc[masks["train"], "target"].to_numpy()
    y_val = combined.loc[masks["validation"], "target"].to_numpy()

    parts = []
    if name.startswith(("Logistic", "Blend")):
        lr = LogisticRegression(max_iter=2000, random_state=config.RANDOM_SEED).fit(tab["train"], y_train)
        parts.append(lr.predict_proba(tab["forecast"])[:, 1])
    if name.startswith("HistGradient"):
        hgb = HistGradientBoostingClassifier(max_iter=100, min_samples_leaf=30,
                                             random_state=config.RANDOM_SEED).fit(tab["train"], y_train)
        parts.append(hgb.predict_proba(tab["forecast"])[:, 1])
    use_seeds = seeds if ("ensemble" in name or name.startswith("Blend")) else seeds[:1]
    wanted = ["MLP", "LSTM"] if name.startswith("Blend") else [n for n in NETWORKS if name.startswith(n + " ")]
    for net_name in wanted:
        build, uses_seq, wd = NETWORKS[net_name]
        xs = seq if uses_seq else tab
        n_in = xs["train"].shape[-1]
        nets = [train_network(lambda: build(n_in), xs["train"], y_train, xs["validation"], y_val, s, wd)
                for s in use_seeds]
        parts.append(np.mean([predict(m, xs["forecast"]) for m in nets], axis=0))
    prob = np.mean(parts, axis=0)

    raw = data_tools.load_redfin_data()
    history = {}
    for z, g in raw.groupby(config.ZIP_COLUMN):
        history[z] = [{"window": window_label(r[config.PERIOD_COLUMN]),
                       "days_on_market": None if pd.isna(r[config.DAYS_ON_MARKET_COLUMN])
                       else float(r[config.DAYS_ON_MARKET_COLUMN])}
                      for _, r in g.sort_values(config.PERIOD_COLUMN).tail(8).iterrows()]

    def num(v, digits=1):
        return None if pd.isna(v) else round(float(v), digits)

    zips = {}
    for i, r in everything[newest].reset_index(drop=True).iterrows():
        p = float(prob[i])
        zips[r[config.ZIP_COLUMN]] = {
            "zip": r[config.ZIP_COLUMN], "county": r[config.COUNTY_COLUMN],
            "probability_fast": round(p, 3),
            "outlook": "likely fast" if p >= 0.65 else "likely slow" if p <= 0.35 else "toss-up",
            "current": {
                "median_sale_price": num(r[config.PRICE_COLUMN], 0),
                "median_days_on_market": num(r[config.DAYS_ON_MARKET_COLUMN], 0),
                "homes_sold": num(r[config.HOMES_SOLD_COLUMN], 0),
                "sale_to_list_pct": num(r[config.SALE_TO_LIST_COLUMN], 1),
                "months_of_supply": num(r["Months Of Supply (months)"], 1),
                "inventory": num(r["Inventory"], 0),
                "pct_active_with_price_drops": num(r["Percent Active With Price Drops (%)"], 1),
            },
            "history": history.get(r[config.ZIP_COLUMN], []),
        }

    main = winner["main_test_mar_apr_2026"]
    baseline = next(s for s in summary if s["feature_set"] == "base" and s["model"] == "MLP (1 seed)")
    payload = {
        "source_id": "redfin_market_speed",
        "source_name": "Redfin Housing Market Tracker (ZIP-level, single-family homes)",
        "source_url": "https://www.redfin.com/news/data-center/",
        "as_of": date.today().isoformat(),
        "current_window": window_label(latest),
        "forecast_window": window_label(latest + pd.DateOffset(months=3)),
        "threshold_days": config.FAST_MARKET_THRESHOLD_DAYS,
        "model": {
            "name": name, "feature_set": feature_set,
            "trained_on": f"windows starting Jan 2024 – {pd.Timestamp(PRODUCTION['train_end']).strftime('%b %Y')}",
            "device": torch.cuda.get_device_name(0) if DEVICE.type == "cuda" else "CPU",
            "seeds": len(use_seeds),
            "test_roc_auc_mar_apr_2026": round(main["roc_auc"], 3),
            "test_accuracy_mar_apr_2026": round(main["accuracy"], 3),
            "test_ece_mar_apr_2026": round(main["ece"], 3),
            "mean_test_roc_auc_3_periods": round(winner["mean_test_auc_3_folds"], 3),
            "project3_mlp_test_roc_auc": round(baseline["main_test_mar_apr_2026"]["roc_auc"], 3),
            "project3_mlp_mean_test_roc_auc_3_periods": round(baseline["mean_test_auc_3_folds"], 3),
        },
        "zip_count": len(zips),
        "zips": dict(sorted(zips.items())),
    }
    APP_FILE.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    return payload


def plot(summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows, seen = [], set()
    picks = [s for s in summary if s["feature_set"] == "base"
             and s["model"] in ("Logistic Regression", "MLP (1 seed)", "LSTM (1 seed)")] + summary[:3]
    for s in picks:
        if (s["feature_set"], s["model"]) not in seen:
            seen.add((s["feature_set"], s["model"]))
            rows.append(s)
    fig, ax = plt.subplots(figsize=(11, 0.6 * len(rows) + 2.4))
    fig.patch.set_facecolor("#08070D")
    ax.set_facecolor("#08070D")
    yv = np.arange(len(rows))
    ax.barh(yv - 0.2, [s["mean_validation_auc"] for s in rows], 0.4, color="#A855F7",
            label="mean validation AUC (used to choose)")
    ax.barh(yv + 0.2, [s["mean_test_auc_3_folds"] for s in rows], 0.4, color="#2DD4BF",
            label="mean test AUC over 3 periods (reported only)")
    ax.set_yticks(yv, [f"{s['model']} · {s['feature_set']}" for s in rows], color="#F5F3FF")
    ax.invert_yaxis()
    ax.set_xlim(0.75, 0.88)  # zoomed in: the differences are a few hundredths of AUC
    ax.tick_params(colors="#C4B5FD")
    for side in ax.spines.values():
        side.set_color("#3B2E63")
    ax.legend(facecolor="#110E1B", labelcolor="#F5F3FF", edgecolor="#3B2E63", loc="upper center",
              bbox_to_anchor=(0.5, -0.12), ncol=2)
    ax.set_xlabel("ROC-AUC (x-axis starts at 0.75)", color="#C4B5FD")
    ax.set_title("Market Speed model: Project 3 baselines vs. GPU improvements", color="#F5F3FF")
    fig.tight_layout()
    fig.savefig(config.FIGURES_FOLDER / "model_comparison.png", dpi=150, facecolor=fig.get_facecolor())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="3 seeds instead of 20")
    args = parser.parse_args()
    seeds = [config.RANDOM_SEED + i for i in range(3 if args.quick else 20)]
    config.create_output_folders()
    if DEVICE.type == "cuda":
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    device_name = torch.cuda.get_device_name(0) if DEVICE.type == "cuda" else "CPU"
    print("Device:", device_name, "| seeds:", len(seeds))

    t0 = time.perf_counter()
    rows = experiment(seeds)
    summary = summarize(rows)
    winner = summary[0]
    print(f"\nWinner by mean validation AUC: {winner['model']} ({winner['feature_set']} features)")
    print(f"{'model':38s} {'set':8s} {'val AUC':>8s} {'test AUC 3 folds':>17s} {'Mar-Apr test':>13s}")
    for s in summary:
        print(f"{s['model']:38s} {s['feature_set']:8s} {s['mean_validation_auc']:8.3f} "
              f"{s['mean_test_auc_3_folds']:17.3f} {s['main_test_mar_apr_2026']['roc_auc']:13.3f}")

    (RESULTS / "experiment_rows.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    (RESULTS / "model_comparison.json").write_text(json.dumps({
        "device": device_name, "seeds": len(seeds),
        "selection": "highest mean validation ROC-AUC over 3 chronological folds (test never used to choose)",
        "winner": winner, "summary": summary, "seconds": round(time.perf_counter() - t0, 1)}, indent=1),
        encoding="utf-8")
    plot(summary)
    payload = export_forecasts(winner, seeds, summary)
    print(f"\nWrote {APP_FILE.relative_to(ROOT)}: {payload['zip_count']} ZIP codes, "
          f"{payload['current_window']} -> forecast {payload['forecast_window']}")
    print(f"Total {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
