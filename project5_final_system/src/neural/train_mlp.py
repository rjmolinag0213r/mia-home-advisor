"""Project 3 component: MLP for the fast-market label, with MC Dropout and temperature scaling.

- MC Dropout: dropout stays on at inference; the mean of N passes is the probability and the
  standard deviation is the model's uncertainty.
- Temperature scaling: one scalar T fitted on VALIDATION logits (NLL) to fix over/under-confidence.
"""
from __future__ import annotations

import numpy as np
import torch
from sklearn.metrics import roc_auc_score
from torch import nn

from src.mlops import utils
from src.mlops.eval_pipeline import classification_metrics, ece

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


class MLP(nn.Module):
    def __init__(self, n_in, hidden=(128, 64), dropout=0.2):
        super().__init__()
        h1, h2 = hidden
        self.net = nn.Sequential(nn.Linear(n_in, h1), nn.ReLU(), nn.Dropout(dropout),
                                 nn.Linear(h1, h2), nn.ReLU(), nn.Dropout(dropout), nn.Linear(h2, 2))

    def forward(self, x):
        return self.net(x)


def train_mlp(Xtr, ytr, Xva, yva, mcfg: dict, seed: int, quick: bool = False) -> MLP:
    """Adam + early stopping on validation ROC-AUC. The test split is never touched here."""
    utils.set_seed(seed)
    model = MLP(Xtr.shape[1], tuple(mcfg["hidden"]), mcfg["dropout"]).to(DEVICE)
    opt = torch.optim.Adam(model.parameters(), lr=mcfg["lr"])
    loss_fn = nn.CrossEntropyLoss()
    xt, yt = torch.tensor(Xtr, device=DEVICE), torch.tensor(ytr, dtype=torch.long, device=DEVICE)
    xv = torch.tensor(Xva, device=DEVICE)
    gen = torch.Generator().manual_seed(seed)
    best, best_state, wait = -1.0, None, 0
    for _ in range(3 if quick else mcfg["max_epochs"]):
        model.train()
        order = torch.randperm(len(xt), generator=gen).to(DEVICE)
        for i in range(0, len(xt), mcfg["batch_size"]):
            b = order[i:i + mcfg["batch_size"]]
            opt.zero_grad()
            loss_fn(model(xt[b]), yt[b]).backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            auc = roc_auc_score(yva, torch.softmax(model(xv), 1)[:, 1].cpu().numpy())
        if auc > best + 1e-3:
            best, wait = auc, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            wait += 1
            if wait >= mcfg["patience"]:
                break
    model.load_state_dict(best_state)
    return model.eval()


def logits(model, X) -> torch.Tensor:
    with torch.no_grad():
        return model(torch.tensor(X, device=DEVICE)).cpu()


def fit_temperature(model, Xva, yva) -> float:
    """Single temperature T > 0 minimizing validation NLL (Guo et al., 2017)."""
    z = logits(model, Xva)
    y = torch.tensor(yva, dtype=torch.long)
    log_t = torch.zeros(1, requires_grad=True)
    opt = torch.optim.LBFGS([log_t], lr=0.1, max_iter=100)

    def closure():
        opt.zero_grad()
        loss = nn.functional.cross_entropy(z / log_t.exp(), y)
        loss.backward()
        return loss

    opt.step(closure)
    return float(log_t.exp().item())


def predict_proba(model, X, temperature: float = 1.0) -> np.ndarray:
    return torch.softmax(logits(model, X) / temperature, 1)[:, 1].numpy()


def mc_dropout(model, X, samples: int = 30, temperature: float = 1.0):
    """Mean and std of P(fast) over `samples` passes with dropout ON."""
    model.train()                                   # enables dropout (no batch-norm layers here)
    x = torch.tensor(X, device=DEVICE)
    with torch.no_grad():
        runs = torch.stack([torch.softmax(model(x) / temperature, 1)[:, 1] for _ in range(samples)]).cpu().numpy()
    model.eval()
    return runs.mean(0), runs.std(0)


def reliability_points(p, y, bins: int = 10):
    edges = np.linspace(0, 1, bins + 1)
    pts = []
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= edges[i + 1])
        if m.any():
            pts.append((float(p[m].mean()), float(y[m].mean()), int(m.sum())))
    return pts


def run(data, cfg: dict, logger_factory, artifacts_dir) -> dict:
    X, y = data["X"], data["y"]
    ncfg, seed, quick = cfg["neural"], cfg["seed"], cfg.get("quick", False)
    model = train_mlp(X["train"], y["train"], X["validation"], y["validation"], ncfg["mlp"], seed, quick)
    T = fit_temperature(model, X["validation"], y["validation"]) if ncfg.get("temperature_scaling") else 1.0
    p_raw = predict_proba(model, X["test"])
    p_cal = predict_proba(model, X["test"], T)
    p_mc, s_mc = mc_dropout(model, X["test"], ncfg["mc_dropout_samples"], T)
    met = classification_metrics(y["test"], p_cal)
    fn = lambda x: predict_proba(model, x, T)  # noqa: E731
    lat1, _ = utils.latency_ms(fn, X["test"][:1])
    lat32, _ = utils.latency_ms(fn, X["test"][:32])
    low_conf = float((np.abs(p_mc - 0.5) < ncfg["review_threshold"]).mean())
    log = logger_factory("neural", {"model": "mlp", **ncfg["mlp"], "T": round(T, 3)},
                         notes=f"MLP on {DEVICE.type}; temperature-scaled; test Mar-Apr 2026")
    for k, v in met.items():
        log.metric(k, v, lat1)
    log.metric("ece_before_temperature", ece(p_raw, y["test"]))
    log.metric("mc_dropout_mean_std", float(s_mc.mean()))
    log.metric("share_sent_to_human_review", low_conf)
    log.metric("latency_ms_batch32", lat32, lat32)
    _plots(artifacts_dir, y["test"], p_raw, p_cal, T)
    return {**met, "T": T, "ece_raw": ece(p_raw, y["test"]), "latency_ms_b1": lat1, "latency_ms_b32": lat32,
            "mc_std": float(s_mc.mean()), "human_review_share": low_conf, "model": model}


def _plots(out, y, p_raw, p_cal, T):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay
    fig, ax = plt.subplots(figsize=(5.2, 5))
    ax.plot([0, 1], [0, 1], "--", color="#888", label="perfect")
    for p, lab, c in ((p_raw, "MLP raw", "#A855F7"), (p_cal, f"MLP + temperature (T={T:.2f})", "#14B8A6")):
        pts = reliability_points(p, y)
        ax.plot([a for a, _, _ in pts], [b for _, b, _ in pts], "o-", color=c, label=lab)
    ax.set_xlabel("predicted P(fast market)")
    ax.set_ylabel("observed share fast")
    ax.set_title("Reliability diagram (test, Mar-Apr 2026)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "neural_reliability_diagram.png", dpi=140)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(4.6, 4.2))
    ConfusionMatrixDisplay.from_predictions(y, (p_cal >= 0.5).astype(int), display_labels=["slow", "fast"],
                                            ax=ax, colorbar=False, cmap="Purples")
    ax.set_title("MLP confusion matrix (test)")
    fig.tight_layout()
    fig.savefig(out / "neural_confusion_matrix.png", dpi=140)
    plt.close(fig)
