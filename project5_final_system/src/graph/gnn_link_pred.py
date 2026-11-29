"""Graph component: link prediction on the bipartite buyer <-> ZIP "saved search" graph.

Recommend K ZIP codes a buyer has not saved yet. A candidate ZIP p is scored for buyer c through the
ZIPs c already saved and the buyers who saved p (two-hop paths c - p' - c' - p):
  common_neighbors(c, p) = sum over p' in N(c) of |N(p') & N(p)|      (co-saved paths)
  jaccard(c, p)          = |buyers similar to c that saved p| / |buyers similar to c or who saved p|
  adamic_adar(c, p)      = paths weighted by 1/log(degree) of the middle nodes (rare links count more)
  popularity(p)          = |N(p)| baseline
Evaluation masks 20% of each buyer's edges (seeded) and reports Hit@K, MAP@K and catalog coverage.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np


def build(edges):
    c2p, p2c = defaultdict(set), defaultdict(set)
    for c, p in edges:
        c2p[c].add(p)
        p2c[p].add(c)
    return c2p, p2c


def make_scorer(train_edges, kind: str):
    c2p, p2c = build(train_edges)

    cache: dict = {}

    def similar_buyers(c):
        if c in cache:
            return cache[c]
        w = cache[c] = defaultdict(float)
        for p in c2p[c]:
            for c2 in p2c[p]:
                if c2 != c:
                    w[c2] += 1.0 / math.log(len(p2c[p]) + 1) if kind == "adamic_adar" else 1.0
        return w

    def score(c, p):
        if kind == "popularity":
            return float(len(p2c[p]))
        sims = similar_buyers(c)
        if kind == "jaccard":
            near = set(sims)
            union = near | p2c[p]
            return len(near & p2c[p]) / len(union) if union else 0.0
        total = 0.0
        for c2 in p2c[p]:
            if c2 in sims:
                total += sims[c2] / (math.log(len(c2p[c2]) + 1) if kind == "adamic_adar" else 1.0)
        return total

    return score, c2p, p2c


def recommend(score, c2p, all_products, c, k):
    seen = c2p.get(c, set())
    cands = [p for p in all_products if p not in seen]
    ranked = sorted(cands, key=lambda p: (-score(c, p), p))
    return ranked[:k]


def mask_edges(edges, frac: float, seed: int):
    """Hide `frac` of each buyer's edges (at least 1, keeping at least 1 for training)."""
    rng = np.random.default_rng(seed)
    by_c = defaultdict(list)
    for c, p in sorted(edges):
        by_c[c].append(p)
    train, test = [], defaultdict(set)
    for c, ps in by_c.items():
        ps = list(ps)
        rng.shuffle(ps)
        n_test = max(1, int(round(len(ps) * frac))) if len(ps) > 1 else 0
        test[c].update(ps[:n_test])
        train += [(c, p) for p in ps[n_test:]]
    return train, test


def evaluate(train, test, kind: str, k: int):
    score, c2p, p2c = make_scorer(train, kind)
    products = sorted(p2c)
    hits, aps, recommended = [], [], set()
    for c, held in test.items():
        if not held:
            continue
        rec = recommend(score, c2p, products, c, k)
        recommended.update(rec)
        rel = [1 if p in held else 0 for p in rec]
        hits.append(1.0 if any(rel) else 0.0)
        prec = [sum(rel[:i + 1]) / (i + 1) for i in range(len(rel)) if rel[i]]
        aps.append(sum(prec) / min(len(held), k) if prec else 0.0)
    return {"hit_at_k": float(np.mean(hits)), "map_at_k": float(np.mean(aps)),
            "coverage": len(recommended) / max(len(products), 1)}


def run(edges, cfg: dict, logger_factory, artifacts_dir) -> dict:
    gcfg, seed = cfg["graph"], cfg["seed"]
    train, test = mask_edges(edges, gcfg["holdout_frac"], seed)
    out = {}
    import time
    for kind in gcfg["scorers"]:
        t0 = time.perf_counter()
        met = evaluate(train, test, kind, gcfg["k"])
        ms = (time.perf_counter() - t0) * 1000 / max(len(test), 1)
        log = logger_factory("graph", {"scorer": kind, "k": gcfg["k"], "holdout": gcfg["holdout_frac"]},
                             notes=f"{kind}; 20% edges per buyer masked")
        log.metric(f"hit_at_{gcfg['k']}", met["hit_at_k"], ms)
        log.metric(f"map_at_{gcfg['k']}", met["map_at_k"], ms)
        log.metric("coverage", met["coverage"], ms)
        out[kind] = {**met, "latency_ms_per_buyer": ms}
    _plot(artifacts_dir, out, gcfg["k"])
    return out


def _plot(out_dir, res, k):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(res)
    x = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    ax.bar(x - 0.2, [res[n]["hit_at_k"] for n in names], 0.4, color="#14B8A6", label=f"Hit@{k}")
    ax.bar(x + 0.2, [res[n]["map_at_k"] for n in names], 0.4, color="#A855F7", label=f"MAP@{k}")
    ax.set_xticks(x, names)
    ax.set_ylim(0, 1)
    ax.set_title("Buyer -> ZIP recommendation (20% edges masked)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "graph_hit_at_k.png", dpi=140)
    plt.close(fig)
