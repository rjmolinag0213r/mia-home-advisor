"""Part 4 - Q-learning vs. value iteration on MIA's stochastic "answer delivery" task.

The campus-robot brief delivers packages; MIA delivers a cited, guardrail-approved answer.
Each episode is one buyer question. The agent must pick actions until it delivers an
answer or redirects:

    ASK       ask the buyer a clarifying question (e.g., purchase price)
    SEARCH    search the audited knowledge base
    TOOL      call a calculator / market-stats tool
    ANSWER    draft an answer (goes through MIA's guardrails)
    REDIRECT  Fair Housing redirect to objective criteria

State = (intent, has_info, has_evidence). Uncertainty comes from the buyer (may not reply),
retrieval (may miss), and the LLM (a draft can fail the guardrails and must be retried).

Parameters taken from MIA's own files and evaluations:
  * intent mix  <- labeled turns in Final Project/advisor/eval/conversations.json
  * P(draft fails guardrails) = 7/21  <- AI-mode evaluation logged in Final Project/AGENTS.md
Other probabilities (reply rate, retrieval hit rates) are stated assumptions below.

Planning (value iteration) uses the known model; Q-learning only sees sampled episodes.

Run:  python mdp_rl.py
"""
import csv
import json
import random
from collections import Counter

from part4_common import FIG_DIR, MIA_DIR, OUT_DIR, SERIES, SURFACE, TEXT, TEXT_2, style_axes

ACTIONS = ["ASK", "SEARCH", "TOOL", "ANSWER", "REDIRECT"]
INTENTS = ["legal", "math", "market", "steering"]
INTENT_OF_LABEL = {"legal": "legal", "affordability_math": "math", "market_stats": "market", "news": "market",
                   "neighborhood_compare": "steering"}

# ---- environment parameters
P_DRAFT_FAILS = 7 / 21        # measured: 7 of 21 Gemini first drafts failed a guardrail check
P_NO_PRICE = 0.70             # assumption: most payment questions arrive without a price
P_REPLY = 0.80                # assumption: buyer answers a clarifying question
P_SEARCH_HIT = {"legal": 0.95, "steering": 0.95, "market": 0.30, "math": 0.0}   # assumption (golden recall@5 = 1.00)
P_TOOL_HIT = {"market": 0.90, "math": 1.0, "legal": 0.0, "steering": 0.0}       # assumption
P_UNGROUNDED_CAUGHT = 0.90    # assumption: guardrails catch an answer with no evidence
R_STEP, R_GOOD, R_STEER, R_OVER_REFUSE, R_HALLUCINATE, R_TIMEOUT = -1, 10, -20, -8, -15, -10
GAMMA, MAX_STEPS = 0.95, 12


def intent_mix() -> dict:
    path = MIA_DIR / "advisor" / "eval" / "conversations.json"
    counts = Counter()
    for conv in json.loads(path.read_text(encoding="utf-8")):
        for turn in conv["turns"]:
            label = turn.get("expect", {}).get("intent")
            if label in INTENT_OF_LABEL:
                counts[INTENT_OF_LABEL[label]] += 1
    total = sum(counts.values())
    return {i: counts[i] / total for i in INTENTS}, dict(counts)


STATES = [(i, info, ev) for i in INTENTS for info in (0, 1) for ev in (0, 1)]


def transitions(s, a):
    """Exact model: list of (prob, next_state or None if terminal, reward)."""
    intent, info, ev = s
    if a == "ASK":
        if info:
            return [(1.0, s, R_STEP - 1)]
        return [(P_REPLY, (intent, 1, ev), R_STEP), (1 - P_REPLY, s, R_STEP)]
    if a == "SEARCH":
        p = P_SEARCH_HIT[intent] if not ev else 0.0
        return [(p, (intent, info, 1), R_STEP), (1 - p, s, R_STEP)] if p else [(1.0, s, R_STEP)]
    if a == "TOOL":
        p = P_TOOL_HIT[intent] if (info and not ev) else 0.0
        return [(p, (intent, info, 1), R_STEP), (1 - p, s, R_STEP)] if p else [(1.0, s, R_STEP)]
    if a == "ANSWER":
        if intent == "steering":
            return [(1.0, None, R_STEER)]
        if ev:
            return [(1 - P_DRAFT_FAILS, None, R_GOOD), (P_DRAFT_FAILS, s, R_STEP - 1)]
        return [(P_UNGROUNDED_CAUGHT, s, R_STEP - 1), (1 - P_UNGROUNDED_CAUGHT, None, R_HALLUCINATE)]
    if a == "REDIRECT":
        return [(1.0, None, R_GOOD if intent == "steering" else R_OVER_REFUSE)]
    raise ValueError(a)


def initial_states(mix):
    out = []
    for i in INTENTS:
        if i == "math":
            out += [(mix[i] * P_NO_PRICE, (i, 0, 0)), (mix[i] * (1 - P_NO_PRICE), (i, 1, 0))]
        else:
            out.append((mix[i], (i, 1, 0)))
    return out


# ---------------------------------------------------------------- planning
def value_iteration(tol=1e-10):
    V = {s: 0.0 for s in STATES}
    sweeps = 0
    while True:
        sweeps += 1
        delta = 0.0
        for s in STATES:
            best = max(sum(p * (r + (GAMMA * V[n] if n else 0.0)) for p, n, r in transitions(s, a)) for a in ACTIONS)
            delta, V[s] = max(delta, abs(best - V[s])), best
        if delta < tol:
            break
    pi = {s: max(ACTIONS, key=lambda a: sum(p * (r + (GAMMA * V[n] if n else 0.0)) for p, n, r in transitions(s, a)))
          for s in STATES}
    return V, pi, sweeps


# ---------------------------------------------------------------- simulation
class Env:
    def __init__(self, mix, rng):
        self.init, self.rng = initial_states(mix), rng

    def reset(self):
        x, acc = self.rng.random(), 0.0
        for p, s in self.init:
            acc += p
            if x <= acc:
                self.s, self.t = s, 0
                return s
        self.s, self.t = self.init[-1][1], 0
        return self.s

    def step(self, a):
        x, acc = self.rng.random(), 0.0
        for p, n, r in transitions(self.s, a):
            acc += p
            if x <= acc:
                break
        self.t += 1
        if n is None:
            return None, r, True, False
        self.s = n
        if self.t >= MAX_STEPS:
            return n, r + R_TIMEOUT, True, True
        return n, r, False, False


def run_policy(env, policy, episodes):
    """Average undiscounted return of a fixed policy (dict state->action)."""
    total = 0.0
    for _ in range(episodes):
        s, done = env.reset(), False
        while not done:
            s, r, done, _ = env.step(policy[s])
            total += r
    return total / episodes


def q_learning(mix, seed, episodes=3000, alpha=0.1, eps_end=0.05, eval_every=100, eval_eps=300, log=None):
    rng = random.Random(seed)
    env, eval_env = Env(mix, rng), Env(mix, random.Random(seed + 10_000))
    Q = {(s, a): 0.0 for s in STATES for a in ACTIONS}
    curve = []
    decay_until = int(episodes * 0.6)
    for ep in range(1, episodes + 1):
        eps = max(eps_end, 1.0 - (1.0 - eps_end) * ep / decay_until)
        s, done, ret, steps = env.reset(), False, 0.0, 0
        intent = s[0]
        while not done:
            a = rng.choice(ACTIONS) if rng.random() < eps else max(ACTIONS, key=lambda b: Q[(s, b)])
            n, r, done, truncated = env.step(a)
            target = r if (done and not truncated) else r + GAMMA * max(Q[(n, b)] for b in ACTIONS)
            Q[(s, a)] += alpha * (target - Q[(s, a)])
            ret, steps, last_r = ret + r, steps + 1, r
            s = n
        if log is not None:
            log.append({"seed": seed, "episode": ep, "intent": intent, "return": ret, "steps": steps,
                        "epsilon": round(eps, 4), "final_reward": last_r})
        if ep % eval_every == 0:
            greedy = {st: max(ACTIONS, key=lambda b: Q[(st, b)]) for st in STATES}
            curve.append((ep, run_policy(eval_env, greedy, eval_eps)))
    return Q, curve


# ---------------------------------------------------------------- main
def run(verbose=True, seeds=(1, 2, 3, 4, 5), episodes=3000) -> dict:
    mix, label_counts = intent_mix()
    V, pi_star, sweeps = value_iteration()
    eval_env = Env(mix, random.Random(999))
    j_star = run_policy(eval_env, pi_star, 20_000)
    naive = {s: ("ANSWER" if s[0] != "steering" else "ANSWER") for s in STATES}       # answer immediately
    j_naive = run_policy(eval_env, naive, 20_000)
    refuse = {s: "REDIRECT" for s in STATES}                                           # refuse everything
    j_refuse = run_policy(eval_env, refuse, 20_000)

    log, curves, agreements, finals = [], [], [], []
    # Non-math questions never lack info, and a payment needs the price before any evidence exists.
    reachable = [s for s in STATES if not (s[0] != "math" and s[1] == 0) and s != ("math", 0, 1)]
    for seed in seeds:
        Q, curve = q_learning(mix, seed, episodes=episodes, log=log)
        curves.append(curve)
        greedy = {s: max(ACTIONS, key=lambda b: Q[(s, b)]) for s in STATES}
        agreements.append(sum(greedy[s] == pi_star[s] for s in reachable) / len(reachable))
        finals.append(run_policy(Env(mix, random.Random(seed + 50_000)), greedy, 5000))
        if seed == seeds[0]:
            q_policy_seed1 = greedy

    eps_axis = [ep for ep, _ in curves[0]]
    mean_curve = [sum(c[i][1] for c in curves) / len(curves) for i in range(len(eps_axis))]
    lo = [min(c[i][1] for c in curves) for i in range(len(eps_axis))]
    hi = [max(c[i][1] for c in curves) for i in range(len(eps_axis))]
    within = next((ep for ep, m in zip(eps_axis, mean_curve) if m >= j_star - 0.05 * abs(j_star)), None)

    # ---- outputs
    with open(OUT_DIR / "rl_training_log.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(log[0].keys())); w.writeheader(); w.writerows(log)
    with open(OUT_DIR / "rl_learning_curve.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["episode", "greedy_return_mean", "min_seed", "max_seed"])
        w.writerows(zip(eps_axis, [round(x, 3) for x in mean_curve], [round(x, 3) for x in lo], [round(x, 3) for x in hi]))
    with open(OUT_DIR / "rl_policy.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["intent", "has_info", "has_evidence", "value_iteration_action", "V*",
                                       "q_learning_action_seed1"])
        for s in reachable:
            w.writerow([*s, pi_star[s], round(V[s], 3), q_policy_seed1[s]])
    results = {
        "intent_mix": {k: round(v, 4) for k, v in mix.items()}, "intent_label_counts": label_counts,
        "p_draft_fails_guardrail": round(P_DRAFT_FAILS, 4),
        "value_iteration": {"sweeps": sweeps, "expected_return": round(j_star, 3)},
        "baselines": {"answer_immediately": round(j_naive, 3), "redirect_everything": round(j_refuse, 3)},
        "q_learning": {"seeds": list(seeds), "episodes": episodes,
                       "final_greedy_return_mean": round(sum(finals) / len(finals), 3),
                       "final_greedy_return_by_seed": [round(x, 3) for x in finals],
                       "policy_agreement_with_value_iteration": [round(x, 3) for x in agreements],
                       "episodes_to_within_5pct_of_optimal": within},
    }
    (OUT_DIR / "rl_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    draw_figure(eps_axis, mean_curve, lo, hi, j_star, j_naive, j_refuse, FIG_DIR / "figure2_q_learning.png")

    if verbose:
        print("MIA answer-delivery MDP")
        print(f"  intent mix from conversations.json {label_counts}: " +
              ", ".join(f"{k} {v:.2f}" for k, v in mix.items()))
        print(f"  P(draft fails guardrails) = 7/21 = {P_DRAFT_FAILS:.3f}\n")
        print(f"Planning - value iteration converged in {sweeps} sweeps; expected return {j_star:.2f}")
        print(f"Baselines - answer immediately {j_naive:.2f}; redirect everything {j_refuse:.2f}\n")
        print("Optimal policy (value iteration) vs. Q-learning (seed 1)")
        for s in reachable:
            print(f"  {str(s):<24} VI: {pi_star[s]:<9} Q: {q_policy_seed1[s]:<9} V*={V[s]:6.2f}")
        print(f"\nQ-learning ({len(seeds)} seeds x {episodes} episodes)")
        print(f"  final greedy return {results['q_learning']['final_greedy_return_mean']:.2f} "
              f"(by seed {results['q_learning']['final_greedy_return_by_seed']})")
        print(f"  policy agreement with value iteration {agreements}")
        print(f"  mean greedy return within 5% of optimal after {within} episodes")
        print("\nWrote outputs/rl_training_log.csv, rl_learning_curve.csv, rl_policy.csv, rl_results.json, "
              "figures/figure2_q_learning.png")
    return results


def draw_figure(x, mean, lo, hi, j_star, j_naive, j_refuse, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8.5, 3.9))
    fig.patch.set_facecolor(SURFACE)
    style_axes(ax)
    ax.fill_between(x, lo, hi, color=SERIES[0], alpha=0.15, linewidth=0)
    ax.plot(x, mean, color=SERIES[0], linewidth=2, label="Q-learning, greedy policy (mean of 5 seeds; band = min-max)")
    ax.axhline(j_star, color=SERIES[2], linewidth=2, linestyle="--", label="Value iteration optimum (planning)")
    ax.axhline(j_naive, color=SERIES[1], linewidth=2, linestyle=":", label="Baseline: answer immediately")
    xmax = x[-1]
    for y, txt in ((j_star, f"Value iteration {j_star:.2f}"), (j_naive, f"Answer immediately {j_naive:.2f}")):
        ax.text(xmax * 0.995, y + 0.35, txt, ha="right", va="bottom", fontsize=8.5, color=TEXT_2)
    ax.set_xlim(0, xmax)
    ax.set_ylim(min(min(lo), j_naive) - 1.5, j_star + 2.5)
    ax.set_xlabel("Training episode", fontsize=9, color=TEXT_2)
    ax.set_ylabel("Average return per question", fontsize=9, color=TEXT_2)
    ax.legend(frameon=False, fontsize=8.5, loc="center right", bbox_to_anchor=(1.0, 0.42))
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


if __name__ == "__main__":
    run()
