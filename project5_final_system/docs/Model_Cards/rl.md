# Model Card — RL home-tour policy

**Model:** tabular Q-learning on a **synthetic** 5×5 home-tour grid (start bottom-left, target home top-right +10, flood-prone blocks −5, step −0.1). γ = 0.95, ε-greedy 1.0 → 0.05 (×0.99 per episode), α_t = 0.5 / (1 + t/300), 600 episodes. Code: `src/rl/q_learning.py`.
**Metrics:** optimal return 9.2 (value iteration); greedy policy matches it from **episode 26**; average return over the last 50 episodes 8.97 (exploration still on). Policy heatmap and return curve in `outputs/artifacts/`.
**Sensitivity:** α₀ = 0.1 is slow (271–478 episodes); α₀ = 0.5–0.9 converges in 12–123 episodes; slower ε decay (0.995) with α₀ ≥ 0.5 converges fastest (12–13).
**Intended use:** teaching demo of a decision policy (route that avoids flood-prone blocks). Real routing would need real flood maps (FEMA), traffic and a human driver.
**Limits:** deterministic toy grid; Q-table only scales to small state spaces.
