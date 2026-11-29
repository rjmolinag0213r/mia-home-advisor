"""Run the team's own Part 1-4 code inside the swarm.

The earlier parts are copied unchanged into legacy/partN/ (SHA-256 hashes in legacy/README.md, checked by
tests/test_legacy_parts.py). This module only loads them; it never edits their logic.

  Part 1 (search + CSP)   -> legacy/part1/search.py astar (Manhattan heuristic): the Planner's contract-net bids;
                             legacy/part1/csp_scheduler.py backtrack (MRV): door-slot schedule for awarded jobs.
  Part 2 (perception)     -> legacy/part2/simple_linear.py LinearClassifier (softmax regression, SGD): the
                             Perception Agent's classifier.
  Part 3 (NLP + rules)    -> MIA itself (repo root): audit.gates.INJECTION, advisor.guardrails.fair_housing_query
                             used by the Request Agent (see request_agent.py).
  Part 4 (Bayes net)      -> legacy/part4/bayes_net.py BayesNet: exact inference by enumeration, used by the
                             Risk Agent with the swarm's flood network.
  Part 4 (minimax)        -> legacy/part4/adversarial.py Search: two-turn defender/attacker game with
                             alpha-beta pruning on the payoffs Part 4 measured; picks the Request Agent's
                             defense policy at start-up.
"""
from __future__ import annotations

import csv
import importlib.util
import sys
from functools import lru_cache

from swarm.world import ROOT

LEGACY = ROOT / "legacy"


def _load(module_name: str, path):
    """Import a legacy file under its own module name (its folder goes on sys.path for its local imports)."""
    folder = str(path.parent)
    if folder not in sys.path:
        sys.path.append(folder)
    spec = importlib.util.spec_from_file_location(module_name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@lru_cache(maxsize=1)
def part1_search():
    return _load("part1_search", LEGACY / "part1" / "search.py")


@lru_cache(maxsize=1)
def part1_csp():
    return _load("part1_csp_scheduler", LEGACY / "part1" / "csp_scheduler.py")


@lru_cache(maxsize=1)
def part2_linear():
    return _load("part2_simple_linear", LEGACY / "part2" / "simple_linear.py")


def part4_bayes_net(order, domains, parents):
    """Part 4's BayesNet class, run on a different network.

    BayesNet reads the variable order from its module-level ORDER, so each network gets its own copy of the
    module with ORDER set to that network's order. The class code itself is unchanged.
    """
    mod = _load(f"part4_bayes_net_{abs(hash(tuple(order)))}", LEGACY / "part4" / "bayes_net.py")
    mod.ORDER = list(order)
    return mod.BayesNet(domains, parents)


@lru_cache(maxsize=1)
def part4_defense_policy() -> dict:
    """Solve Part 4's defender/attacker game (minimax + alpha-beta) on Part 4's measured payoffs."""
    adv = _load("part4_adversarial", LEGACY / "part4" / "adversarial.py")
    U = {}
    with open(LEGACY / "part4" / "outputs" / "minimax_payoffs.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            U[(r["policy"], r["category"])] = float(r["payoff_per_turn"])
    plain, ab = adv.Search(U, prune=False), adv.Search(U, prune=True, ordered=True)
    v_plain, pv = plain.value(0, None)
    v_ab, _ = ab.value(0, None)
    return {"policy": pv[0], "value": v_ab, "principal_variation": list(pv), "same_value": v_plain == v_ab,
            "nodes_minimax": plain.nodes, "nodes_alpha_beta": ab.nodes, "keyword_filter": adv.KEYWORD_FILTER}
