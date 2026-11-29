"""RL component: tabular Q-learning on a 5x5 home-tour gridworld.

A buyer's tour starts at the bottom-left block and must reach the target home (top-right, +10) while
avoiding flood-prone blocks (-5 each time you step on one). Every move costs `step_cost`.
epsilon-greedy exploration with multiplicative decay; learning rate alpha_t = alpha0 / (1 + t / tau).
"""
from __future__ import annotations

import csv

import numpy as np

ACTIONS = [(-1, 0), (1, 0), (0, -1), (0, 1)]        # up, down, left, right
ARROWS = ["↑", "↓", "←", "→"]


class GridWorld:
    def __init__(self, rewards, start, goal, step_cost=-0.1, max_steps=60):
        self.R = np.asarray(rewards, dtype=float)
        self.n_rows, self.n_cols = self.R.shape
        self.start, self.goal = tuple(start), tuple(goal)
        self.step_cost, self.max_steps = step_cost, max_steps

    @classmethod
    def from_csv(cls, path, **kw):
        with open(path, newline="", encoding="utf-8") as f:
            rows = [[float(v) for v in r] for r in csv.reader(f) if r]
        return cls(rows, **kw)

    def reset(self):
        self.s, self.t = self.start, 0
        return self.s

    def step(self, a):
        dr, dc = ACTIONS[a]
        r, c = self.s
        nr, nc = min(max(r + dr, 0), self.n_rows - 1), min(max(c + dc, 0), self.n_cols - 1)
        self.s, self.t = (nr, nc), self.t + 1
        reward = self.step_cost + self.R[nr, nc]
        done = self.s == self.goal or self.t >= self.max_steps
        return self.s, reward, done


def greedy_return(env, Q, gamma=1.0):
    s, total = env.reset(), 0.0
    for _ in range(env.max_steps):
        s, r, done = env.step(int(np.argmax(Q[s])))
        total += r
        if done:
            break
    return total, s == env.goal


def optimal_return(env, gamma=0.95, iters=500):
    """Value iteration on the same grid; the undiscounted return of its greedy policy is the target."""
    V = np.zeros(env.R.shape)
    Q = np.zeros(env.R.shape + (4,))
    for _ in range(iters):
        for r in range(env.n_rows):
            for c in range(env.n_cols):
                if (r, c) == env.goal:
                    continue
                for a, (dr, dc) in enumerate(ACTIONS):
                    nr, nc = min(max(r + dr, 0), env.n_rows - 1), min(max(c + dc, 0), env.n_cols - 1)
                    rew = env.step_cost + env.R[nr, nc]
                    Q[r, c, a] = rew + (0 if (nr, nc) == env.goal else gamma * V[nr, nc])
                V[r, c] = Q[r, c].max()
    return greedy_return(env, Q)[0]


def q_learning(env, episodes, gamma, alpha0, alpha_tau, epsilon, epsilon_min, epsilon_decay, seed):
    rng = np.random.default_rng(seed)
    Q = np.zeros(env.R.shape + (4,))
    returns, greedy, t = [], [], 0
    eps = epsilon
    for ep in range(episodes):
        s, done, ret = env.reset(), False, 0.0
        while not done:
            a = int(rng.integers(4)) if rng.random() < eps else int(np.argmax(Q[s]))
            s2, r, done = env.step(a)
            alpha = alpha0 / (1 + t / alpha_tau)
            target = r + (0.0 if s2 == env.goal else gamma * Q[s2].max())
            Q[s][a] += alpha * (target - Q[s][a])
            s, ret, t = s2, ret + r, t + 1
        returns.append(ret)
        greedy.append(greedy_return(env, Q)[0])
        eps = max(epsilon_min, eps * epsilon_decay)
    return Q, np.array(returns), np.array(greedy)


def convergence_episode(greedy_returns, optimum, tol=1e-6, hold=20):
    """First episode after which the greedy policy earns the optimal return for `hold` episodes in a row."""
    ok = np.abs(greedy_returns - optimum) <= tol
    for i in range(len(ok) - hold + 1):
        if ok[i:i + hold].all():
            return i
    return None


def policy_grid(env, Q):
    grid = []
    for r in range(env.n_rows):
        row = []
        for c in range(env.n_cols):
            row.append("G" if (r, c) == env.goal else ARROWS[int(np.argmax(Q[r, c]))])
        grid.append(row)
    return grid


def run(gridfile, cfg: dict, logger_factory, artifacts_dir) -> dict:
    rc, seed = cfg["rl"], cfg["seed"]
    env = GridWorld.from_csv(gridfile, start=rc["start"], goal=rc["goal"], step_cost=rc["step_cost"],
                             max_steps=rc["max_steps"])
    best = optimal_return(env, rc["gamma"])
    episodes = 60 if cfg.get("quick") else rc["episodes"]
    import time
    t0 = time.perf_counter()
    Q, rets, greedy = q_learning(env, episodes, rc["gamma"], rc["alpha0"], rc["alpha_tau"], rc["epsilon"],
                                 rc["epsilon_min"], rc["epsilon_decay"], seed)
    train_ms = (time.perf_counter() - t0) * 1000
    conv = convergence_episode(greedy, best)
    params = {k: rc[k] for k in ("gamma", "alpha0", "alpha_tau", "epsilon_decay")}
    log = logger_factory("rl", {**params, "episodes": episodes}, notes="home-tour gridworld 5x5")
    log.metric("avg_return_last_50", float(rets[-50:].mean()), train_ms / episodes)
    log.metric("greedy_return", float(greedy[-1]))
    log.metric("optimal_return", float(best))
    log.metric("convergence_episode", -1 if conv is None else conv)
    sens = []
    for dec in rc["sensitivity"]["epsilon_decay"]:
        for a0 in rc["sensitivity"]["alpha0"]:
            _, r2, g2 = q_learning(env, episodes, rc["gamma"], a0, rc["alpha_tau"], rc["epsilon"],
                                   rc["epsilon_min"], dec, seed)
            c2 = convergence_episode(g2, best)
            sens.append({"epsilon_decay": dec, "alpha0": a0, "convergence_episode": c2,
                         "avg_return_last_50": float(r2[-50:].mean())})
            lg = logger_factory("rl", {"gamma": rc["gamma"], "alpha0": a0, "epsilon_decay": dec, "episodes": episodes},
                                notes="sensitivity sweep")
            lg.metric("convergence_episode", -1 if c2 is None else c2)
    np.save(artifacts_dir.parent / "models" / "q_table.npy", Q)
    _plots(artifacts_dir, env, Q, rets, greedy, best)
    return {"Q": Q, "returns": rets, "greedy": greedy, "optimal": best, "convergence_episode": conv,
            "policy": policy_grid(env, Q), "sensitivity": sens, "env": env}


def _plots(out, env, Q, rets, greedy, best):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(4.6, 4.6))
    V = Q.max(-1)
    V[env.goal] = env.R[env.goal]
    ax.imshow(env.R, cmap="RdYlGn", vmin=-6, vmax=10)
    for r in range(env.n_rows):
        for c in range(env.n_cols):
            label = "HOME" if (r, c) == env.goal else ARROWS[int(np.argmax(Q[r, c]))]
            if (r, c) == env.start:
                label = "S " + label
            ax.text(c, r, label, ha="center", va="center", fontsize=14 if len(label) < 3 else 9)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title("Learned tour policy (red = flood-prone block)")
    fig.tight_layout()
    fig.savefig(out / "rl_policy_heatmap.png", dpi=140)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    k = 20
    ma = np.convolve(rets, np.ones(k) / k, mode="valid")
    ax.plot(rets, color="#C4B5FD", alpha=0.5, lw=0.8, label="episode return")
    ax.plot(np.arange(k - 1, len(rets)), ma, color="#A855F7", label=f"{k}-episode average")
    ax.plot(greedy, color="#14B8A6", lw=1, label="greedy-policy return")
    ax.axhline(best, ls="--", color="#555", label=f"optimal ({best:.1f})")
    ax.set_xlabel("episode")
    ax.set_ylabel("return")
    ax.set_title("Q-learning: average episodic return")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "rl_return_curve.png", dpi=140)
    plt.close(fig)
