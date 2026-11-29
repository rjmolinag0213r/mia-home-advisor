"""Part 4 - Bayesian network for MIA's source audit (sensor fusion).

MIA's audit gates act like noisy sensors on every chunk of text before it can enter the
knowledge base. This script learns a discrete Bayesian network from MIA's real audit
reports (Final Project/data/reports/audit_*.json) and answers probability queries by
exact inference (enumeration).

Network (all variables observed in the audit data):

    Tier --> Fresh        (gates G2 date / G3 feed freshness)
    Tier --> Compliant    (gate G6 compliance & prompt-injection / terms of use)
    Tier --> Substantive  (gates G1 real content, G5 numbers backed by stats)
    Fresh, Compliant, Substantive --> Outcome  (PASS / FLAG / FAIL)

Tier is the "weather": it sets how likely each sensor is to fire. Outcome is the action
the pipeline takes (promote, send to human review, quarantine).

Run:  python bayes_net.py
"""
import csv
import itertools
import json
from collections import Counter

from part4_common import FIG_DIR, MIA_DIR, OUT_DIR, STATUS, SURFACE, TEXT, TEXT_2, style_axes

REPORTS = MIA_DIR / "data" / "reports"
ALPHA = 1.0  # Laplace smoothing

DOMAINS = {
    "Tier": [1, 2, 3],
    "Fresh": [1, 0],
    "Compliant": [1, 0],
    "Substantive": [1, 0],
    "Outcome": ["PASS", "FLAG", "FAIL"],
}
PARENTS = {
    "Tier": [],
    "Fresh": ["Tier"],
    "Compliant": ["Tier"],
    "Substantive": ["Tier"],
    "Outcome": ["Fresh", "Compliant", "Substantive"],
}
ORDER = ["Tier", "Fresh", "Compliant", "Substantive", "Outcome"]
SENSOR_OF_GATE = {"G1": "Substantive", "G5": "Substantive", "G2": "Fresh", "G3": "Fresh",
                  "G4": "Substantive", "G6": "Compliant", "G7": "Compliant"}


# ---------------------------------------------------------------- data
def load_audit_records(reports_dir=REPORTS) -> Counter:
    """One record per audited chunk: (Tier, Fresh, Compliant, Substantive, Outcome) -> count.

    Chunks skipped as unchanged (SKIP) were not re-audited, so they are left out.
    """
    files = sorted(reports_dir.glob("audit_*.json"))
    if not files:
        raise SystemExit(f"No audit reports found in {reports_dir}. Set MIA_PROJECT_DIR.")
    data = Counter()
    for f in files:
        rep = json.loads(f.read_text(encoding="utf-8"))
        tier = int(rep["tier"])
        n_pass = rep["counts"].get("PASS", 0) + rep["counts"].get("PASS_TAGGED", 0)
        data[(tier, 1, 1, 1, "PASS")] += n_pass
        for issue in rep.get("issues", []):
            rules = issue.get("rules") or [issue.get("rule", "")]
            sensors = {"Fresh": 1, "Compliant": 1, "Substantive": 1}
            for r in rules:
                gate = (r or "").split()[0]
                if gate in SENSOR_OF_GATE:
                    sensors[SENSOR_OF_GATE[gate]] = 0
            data[(tier, sensors["Fresh"], sensors["Compliant"], sensors["Substantive"], issue["outcome"])] += 1
    return data


# ---------------------------------------------------------------- model
class BayesNet:
    def __init__(self, domains, parents):
        self.domains, self.parents, self.cpt, self.counts = domains, parents, {}, {}

    def fit(self, data: Counter, alpha=ALPHA):
        idx = {v: i for i, v in enumerate(ORDER)}
        for var in ORDER:
            pa = self.parents[var]
            counts = Counter()
            for row, n in data.items():
                counts[(tuple(row[idx[p]] for p in pa), row[idx[var]])] += n
            self.counts[var] = counts
            table = {}
            for pa_vals in itertools.product(*(self.domains[p] for p in pa)):
                tot = sum(counts[(pa_vals, x)] for x in self.domains[var]) + alpha * len(self.domains[var])
                table[pa_vals] = {x: (counts[(pa_vals, x)] + alpha) / tot for x in self.domains[var]}
            self.cpt[var] = table
        return self

    def joint(self, assign: dict) -> float:
        p = 1.0
        for var in ORDER:
            p *= self.cpt[var][tuple(assign[q] for q in self.parents[var])][assign[var]]
        return p

    def query(self, var: str, evidence: dict) -> dict:
        """Exact inference by enumeration: P(var | evidence)."""
        hidden = [v for v in ORDER if v != var and v not in evidence]
        dist = {}
        for x in self.domains[var]:
            total = 0.0
            for vals in itertools.product(*(self.domains[h] for h in hidden)):
                total += self.joint({**evidence, var: x, **dict(zip(hidden, vals))})
            dist[x] = total
        z = sum(dist.values())
        return {k: v / z for k, v in dist.items()}


def fmt_ev(ev: dict) -> str:
    names = {"Fresh": {1: "fresh", 0: "stale"}, "Compliant": {1: "compliant", 0: "non-compliant"},
             "Substantive": {1: "substantive", 0: "empty/unbacked"}}
    parts = []
    for k, v in ev.items():
        parts.append(f"Tier {v}" if k == "Tier" else f"Outcome={v}" if k == "Outcome" else names[k][v])
    return ", ".join(parts) or "no evidence"


# ---------------------------------------------------------------- figure
def draw_figure(bn: BayesNet, by_tier: dict, n_by_tier: dict, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.9), gridspec_kw={"width_ratios": [1, 1.25]})
    fig.patch.set_facecolor(SURFACE)

    # (a) network structure
    ax1.set_xlim(0, 10); ax1.set_ylim(0, 10); ax1.axis("off")
    pos = {"Tier": (5, 8.6), "Fresh": (1.8, 5.2), "Compliant": (5, 5.2), "Substantive": (8.2, 5.2), "Outcome": (5, 1.6)}
    sub = {"Tier": "source tier 1-3", "Fresh": "G2, G3", "Compliant": "G6", "Substantive": "G1, G5",
           "Outcome": "PASS / FLAG / FAIL"}
    for name, (x, y) in pos.items():
        ax1.add_patch(FancyBboxPatch((x - 1.45, y - 0.75), 2.9, 1.5, boxstyle="round,pad=0.02,rounding_size=0.25",
                                     fc="#eef4fc", ec="#2a78d6", lw=1.2))
        ax1.text(x, y + 0.2, name, ha="center", va="center", fontsize=10, color=TEXT, weight="bold")
        ax1.text(x, y - 0.35, sub[name], ha="center", va="center", fontsize=8, color=TEXT_2)
    edges = [("Tier", "Fresh"), ("Tier", "Compliant"), ("Tier", "Substantive"),
             ("Fresh", "Outcome"), ("Compliant", "Outcome"), ("Substantive", "Outcome")]
    for a, b in edges:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        ax1.annotate("", xy=(x2, y2 + 0.8), xytext=(x1, y1 - 0.8),
                     arrowprops=dict(arrowstyle="-|>", color=TEXT_2, lw=1.1, shrinkA=0, shrinkB=0))
    ax1.set_title("(a) Network structure", fontsize=10, color=TEXT, loc="left")

    # (b) P(Outcome | Tier), stacked horizontal bars
    tiers = [1, 2, 3]
    labels = [f"Tier {t}\n(n = {n_by_tier[t]:,})" for t in tiers]
    left = [0.0] * 3
    for outcome in ["PASS", "FLAG", "FAIL"]:
        vals = [by_tier[t][outcome] for t in tiers]
        ax2.barh(labels, vals, left=left, color=STATUS[outcome], edgecolor=SURFACE, linewidth=2,
                 height=0.55, label=outcome)
        for i, v in enumerate(vals):
            if v >= 0.07:
                ax2.text(left[i] + v / 2, i, f"{v:.2f}", ha="center", va="center", fontsize=9,
                         color="#ffffff" if outcome != "FLAG" else TEXT, weight="bold")
        left = [l + v for l, v in zip(left, vals)]
    style_axes(ax2)
    ax2.grid(axis="y", visible=False); ax2.grid(axis="x", color="#e4e3df", linewidth=0.8)
    ax2.set_xlim(0, 1); ax2.invert_yaxis()
    ax2.set_xlabel("P(Outcome | Tier)", fontsize=9, color=TEXT_2)
    ax2.legend(ncol=3, frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.17))
    ax2.set_title("(b) Predicted audit outcome by source tier", fontsize=10, color=TEXT, loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


# ---------------------------------------------------------------- main
def run(verbose=True) -> dict:
    data = load_audit_records()
    bn = BayesNet(DOMAINS, PARENTS).fit(data)
    n_total = sum(data.values())
    n_by_tier = {t: sum(n for r, n in data.items() if r[0] == t) for t in DOMAINS["Tier"]}

    # empirical frequencies (calibration check)
    emp = {t: {o: sum(n for r, n in data.items() if r[0] == t and r[4] == o) / n_by_tier[t]
               for o in DOMAINS["Outcome"]} for t in DOMAINS["Tier"]}
    by_tier = {t: bn.query("Outcome", {"Tier": t}) for t in DOMAINS["Tier"]}

    fusion_cases = [
        {"Tier": 1}, {"Tier": 1, "Fresh": 0},
        {"Tier": 2}, {"Tier": 2, "Fresh": 0}, {"Tier": 2, "Fresh": 0, "Compliant": 0},
        {"Tier": 3}, {"Tier": 3, "Substantive": 0},
    ]
    fusion = [{"evidence": fmt_ev(ev), **{k: round(v, 4) for k, v in bn.query("Outcome", ev).items()}}
              for ev in fusion_cases]

    diagnostic = {
        "P(Tier | Outcome=PASS)": bn.query("Tier", {"Outcome": "PASS"}),
        "P(Tier | Outcome=FLAG)": bn.query("Tier", {"Outcome": "FLAG"}),
        "P(Tier | Outcome=FAIL)": bn.query("Tier", {"Outcome": "FAIL"}),
        "P(Fresh=0 | Outcome=FLAG)": bn.query("Fresh", {"Outcome": "FLAG"})[0],
        "P(Compliant=0 | Outcome=FAIL)": bn.query("Compliant", {"Outcome": "FAIL"})[0],
        "P(Compliant=0 | Outcome=FAIL, Fresh=0)": bn.query("Compliant", {"Outcome": "FAIL", "Fresh": 0})[0],
        "P(Substantive=0 | Outcome=FAIL)": bn.query("Substantive", {"Outcome": "FAIL"})[0],
    }

    # ---- write outputs
    with open(OUT_DIR / "bn_audit_counts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(ORDER + ["count"])
        for row, n in sorted(data.items(), key=lambda kv: (-kv[1], str(kv[0]))):
            w.writerow(list(row) + [n])
    with open(OUT_DIR / "bn_cpts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["variable", "parents", "parent_values", "value", "probability", "count"])
        for var in ORDER:
            for pa_vals, dist in bn.cpt[var].items():
                for x, p in dist.items():
                    w.writerow([var, "|".join(PARENTS[var]), "|".join(map(str, pa_vals)), x, round(p, 4),
                                bn.counts[var][(pa_vals, x)]])
    results = {
        "n_audited_chunks": n_total,
        "n_reports": len(list(REPORTS.glob("audit_*.json"))),
        "n_by_tier": n_by_tier,
        "laplace_alpha": ALPHA,
        "P(Outcome | Tier) model": {t: {k: round(v, 4) for k, v in d.items()} for t, d in by_tier.items()},
        "P(Outcome | Tier) empirical": {t: {k: round(v, 4) for k, v in d.items()} for t, d in emp.items()},
        "sensor_fusion": fusion,
        "diagnostic": {k: (round(v, 4) if isinstance(v, float) else {kk: round(vv, 4) for kk, vv in v.items()})
                       for k, v in diagnostic.items()},
    }
    (OUT_DIR / "bn_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    draw_figure(bn, by_tier, n_by_tier, FIG_DIR / "figure1_bayes_net.png")

    if verbose:
        print(f"Bayesian network learned from {n_total:,} audited chunks in {results['n_reports']} MIA audit reports")
        print(f"  chunks by tier: {n_by_tier}\n")
        print("P(Outcome | Tier)        model (Laplace)            empirical")
        for t in DOMAINS["Tier"]:
            m = "  ".join(f"{o} {by_tier[t][o]:.3f}" for o in DOMAINS["Outcome"])
            e = "  ".join(f"{emp[t][o]:.3f}" for o in DOMAINS["Outcome"])
            print(f"  Tier {t}:  {m}   |  {e}")
        print("\nSensor fusion  P(Outcome | evidence)")
        for row in fusion:
            print(f"  {row['evidence']:<40} PASS {row['PASS']:.3f}  FLAG {row['FLAG']:.3f}  FAIL {row['FAIL']:.3f}")
        print("\nDiagnostic queries")
        for k, v in results["diagnostic"].items():
            print(f"  {k:<42} {v}")
        print(f"\nWrote outputs/bn_*.csv, outputs/bn_results.json, figures/figure1_bayes_net.png")
    return results


if __name__ == "__main__":
    run()
