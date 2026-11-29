"""End-to-end DAG for the integrated MIA Market Intelligence system (ML Project 5).

    python src/integration/orchestrate.py --stages classic,neural --config configs/default.yaml
    python src/integration/orchestrate.py --stages generative,neural,sequential
    python src/integration/orchestrate.py --stages graph,rl
    python src/integration/orchestrate.py --stages all            # everything, in DAG order

DAG: load_config + seed -> load_data -> [generative augmentation ablation] -> classic -> neural
     -> sequential -> graph -> rl -> register artifacts + append run_log.csv -> export tables to docs/.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import torch  # noqa: E402

from src.classic import train_tabular  # noqa: E402
from src.common import redfin  # noqa: E402
from src.generative import vae_synth  # noqa: E402
from src.graph import gnn_link_pred  # noqa: E402
from src.mlops import drift, utils  # noqa: E402
from src.mlops.eval_pipeline import RunLogger, classification_metrics  # noqa: E402
from src.neural import train_mlp  # noqa: E402
from src.rl import q_learning  # noqa: E402
from src.sequential import train_timeseries  # noqa: E402

ORDER = ["generative", "classic", "neural", "sequential", "graph", "rl"]


def load_config(path):
    cfg, _ = utils.load_config(path)
    hashes = {}
    for comp in ORDER:
        c, h = utils.load_config(path, comp)
        cfg[comp] = c.get(comp, {})
        hashes[comp] = h
    return cfg, hashes


def run(stages, config_path="configs/default.yaml", outputs=None, quick=None) -> dict:
    cfg, cfg_hashes = load_config(config_path)
    if quick is not None:
        cfg["quick"] = quick
    utils.set_seed(cfg["seed"])
    out = ROOT / (outputs or cfg["paths"]["outputs"])
    art, models = out / "artifacts", out / "models"
    for d in (art, models):
        d.mkdir(parents=True, exist_ok=True)
    runlog = out / "run_log.csv"
    paths = {k: ROOT / v for k, v in cfg["data"].items()}
    data_hash = {"redfin": utils.sha256_file(paths["redfin"]), "graph": utils.sha256_file(paths["graph_edges"]),
                 "rl": utils.sha256_file(paths["gridworld"])}

    def logger_factory(component, params, notes=""):
        dh = data_hash["graph" if component == "graph" else "rl" if component == "rl" else "redfin"]
        return RunLogger(runlog, component, cfg["seed"], dh, cfg_hashes[component], params, notes)

    stages = ORDER if "all" in stages else [s for s in ORDER if s in stages]
    report, timings = {}, {}
    needs_tabular = any(s in stages for s in ("generative", "classic", "neural"))
    if needs_tabular or "sequential" in stages:
        df = redfin.load(paths["redfin"])
    if needs_tabular:
        tab = redfin.build_tabular(df, cfg["target"]["fast_market_days"], cfg["target"]["horizon_months"])
        masks = redfin.split_masks(tab, cfg["split"])
        X, y, pre, names = redfin.tabular_arrays(tab, masks)
        data = {"X": X, "y": y, "tab": tab, "masks": masks, "feature_names": names}
        report["data"] = {k: {"rows": int(m.sum()), "share_fast": round(float(y[k].mean()), 3)} for k, m in masks.items()}
        report["drift"] = drift.drift_report(tab.loc[masks["train"]], tab.loc[masks["test"]], redfin.FEATURES)[:5]

    for stage in stages:
        t0 = time.perf_counter()
        print(f"[stage] {stage} ...", flush=True)
        if stage == "generative":
            mcfg = cfg["neural"]["mlp"]

            def train_fn(Xa, ya):
                return train_mlp.train_mlp(Xa, ya, X["validation"], y["validation"], mcfg, cfg["seed"], cfg["quick"])

            def eval_fn(model):
                T = train_mlp.fit_temperature(model, X["validation"], y["validation"])
                return classification_metrics(y["test"], train_mlp.predict_proba(model, X["test"], T))

            report["generative"] = vae_synth.run(data, cfg, logger_factory, train_fn, eval_fn)
        elif stage == "classic":
            res = train_tabular.run(data, cfg, logger_factory)
            best = res["best"]
            train_tabular.save(models / "classic.pkl", res[best]["model"], pre, names)
            lg = logger_factory("classic", {"check": "psi", "threshold": 0.2}, notes="data drift check train vs test")
            lg.metric("max_feature_psi", max(r["psi"] for r in report["drift"]))
            report["classic"] = {k: {m: v for m, v in r.items() if m != "model"} if isinstance(r, dict) else r
                                 for k, r in res.items()}
        elif stage == "neural":
            res = train_mlp.run(data, cfg, logger_factory, art)
            torch.save({"state": res["model"].state_dict(), "n_in": X["train"].shape[1], "T": res["T"],
                        "hidden": cfg["neural"]["mlp"]["hidden"], "dropout": cfg["neural"]["mlp"]["dropout"]},
                       models / "mlp.pt")
            report["neural"] = {k: v for k, v in res.items() if k != "model"}
        elif stage == "sequential":
            res = train_timeseries.run(df, cfg, logger_factory, art)
            prep = res["prep"]
            torch.save({"lstm": res["models"]["lstm"].state_dict(), "transformer": res["models"]["transformer"].state_dict(),
                        "zips": prep["zips"], "scale": prep["scale"].tolist(), "M": prep["M"].tolist(),
                        "months": [m.strftime("%Y-%m") for m in prep["months"]], "L": prep["L"], "H": prep["H"],
                        "cfg": cfg["sequential"],
                        "conformal_q": {k: res["results"][k]["conformal_q_scaled"] for k in ("lstm", "transformer")}},
                       models / "forecasters.pt")
            report["sequential"] = res["results"]
        elif stage == "graph":
            edges = pd.read_csv(paths["graph_edges"], dtype=str).itertuples(index=False, name=None)
            report["graph"] = gnn_link_pred.run(list(edges), cfg, logger_factory, art)
        elif stage == "rl":
            res = q_learning.run(paths["gridworld"], cfg, logger_factory, art)
            report["rl"] = {"optimal_return": res["optimal"], "convergence_episode": res["convergence_episode"],
                            "avg_return_last_50": float(res["returns"][-50:].mean()), "policy": res["policy"],
                            "sensitivity": res["sensitivity"]}
        timings[stage] = round(time.perf_counter() - t0, 2)
    report["timings_s"] = timings
    report["artifacts"] = sorted(str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p).replace("\\", "/")
                                 for p in art.glob("*.png"))
    (out / "results.json").write_text(json.dumps(report, indent=1, default=float), encoding="utf-8")
    if not cfg.get("quick"):
        export_tables(report, ROOT / "docs" / "results_tables.md")
    return report


def export_tables(r: dict, path: pathlib.Path):
    lines = ["# Results tables (generated by orchestrate.py — do not edit by hand)", ""]
    if "classic" in r or "neural" in r:
        lines += ["## Supervised: fast market next quarter (test Mar–Apr 2026)", "",
                  "| Model | Accuracy | F1-macro | ROC-AUC | ECE | Latency b=1 (ms) | b=32 (ms) |", "|---|---|---|---|---|---|---|"]
        for k in ("logistic_regression", "random_forest"):
            if k in r.get("classic", {}):
                m = r["classic"][k]
                lines.append(f"| {k.replace('_', ' ').title()} | {m['accuracy']:.3f} | {m['f1_macro']:.3f} | {m['roc_auc']:.3f} | "
                             f"{m['ece']:.3f} | {m['latency_ms_b1']:.2f} | {m['latency_ms_b32']:.2f} |")
        if "neural" in r:
            m = r["neural"]
            lines.append(f"| MLP + temperature (T={m['T']:.2f}) | {m['accuracy']:.3f} | {m['f1_macro']:.3f} | {m['roc_auc']:.3f} | "
                         f"{m['ece']:.3f} (raw {m['ece_raw']:.3f}) | {m['latency_ms_b1']:.2f} | {m['latency_ms_b32']:.2f} |")
        if "ridge" in r.get("classic", {}):
            m = r["classic"]["ridge"]
            lines += ["", f"Regression (Ridge, future median days on market): MAE {m['mae_days']:.1f} days, R² {m['r2']:.3f}."]
        lines.append("")
    if "generative" in r:
        lines += ["## Generative augmentation ablation (MLP, test)", "",
                  "| Synthetic share | Synthetic rows | ROC-AUC | Δ AUC | F1-macro | Δ F1 | ECE |", "|---|---|---|---|---|---|---|"]
        for frac, m in r["generative"].items():
            lines.append(f"| {float(frac):.0%} | {m['n_synthetic']} | {m['roc_auc']:.3f} | {m['delta_auc_vs_0']:+.3f} | "
                         f"{m['f1_macro']:.3f} | {m['delta_f1_vs_0']:+.3f} | {m['ece']:.3f} |")
        lines.append("")
    if "sequential" in r:
        lines += ["## Sequential: 3-month forecast of median days on market (last 3 months, 178 ZIPs)", "",
                  "| Model | MAE (days) | MAPE (%) | MASE | 80% coverage: MC Dropout | 80% coverage: + conformal | Latency b=1 (ms) |",
                  "|---|---|---|---|---|---|---|"]
        for k, m in r["sequential"].items():
            cov = f"{m['interval_coverage']:.2f}" if "interval_coverage" in m else "—"
            conf = f"{m['conformal_coverage']:.2f}" if "conformal_coverage" in m else "—"
            lat = f"{m['latency_ms_b1']:.2f}" if "latency_ms_b1" in m else "—"
            lines.append(f"| {k} | {m['mae']:.1f} | {m['mape']:.1f} | {m['mase']:.2f} | {cov} | {conf} | {lat} |")
        lines.append("")
    if "graph" in r:
        lines += ["## Graph recommender: buyer → ZIP (20% of edges per buyer masked)", "",
                  "| Scorer | Hit@5 | MAP@5 | Coverage |", "|---|---|---|---|"]
        for k, m in r["graph"].items():
            lines.append(f"| {k} | {m['hit_at_k']:.3f} | {m['map_at_k']:.3f} | {m['coverage']:.2f} |")
        lines.append("")
    if "rl" in r:
        rl = r["rl"]
        lines += ["## RL: Q-learning sensitivity (episodes to converge; — = not converged)", "",
                  f"Optimal return {rl['optimal_return']:.1f}; main run converged at episode {rl['convergence_episode']}.", "",
                  "| ε decay | α₀ | Convergence episode | Avg return (last 50) |", "|---|---|---|---|"]
        for s in rl["sensitivity"]:
            c = "—" if s["convergence_episode"] is None else s["convergence_episode"]
            lines.append(f"| {s['epsilon_decay']} | {s['alpha0']} | {c} | {s['avg_return_last_50']:.2f} |")
        lines.append("")
    if "drift" in r:
        lines += ["## Data drift (PSI, train vs. test; > 0.2 = shift)", "", "| Feature | PSI | Drift |", "|---|---|---|"]
        lines += [f"| {d['feature']} | {d['psi']:.3f} | {'yes' if d['drift'] else 'no'} |" for d in r["drift"]]
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stages", default="all", help="comma list: " + ",".join(ORDER) + " or all")
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--outputs", default=None, help="override the outputs folder (tests use a temp folder)")
    ap.add_argument("--quick", action="store_true", help="tiny epochs (smoke test / CI)")
    a = ap.parse_args(argv)
    report = run([s.strip() for s in a.stages.split(",")], a.config, a.outputs, True if a.quick else None)
    print(json.dumps({k: v for k, v in report.items() if k in ("timings_s", "data")}, indent=1))


if __name__ == "__main__":
    main()
