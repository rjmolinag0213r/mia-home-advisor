# MIA Market Intelligence: An Integrated Machine-Learning System for South Florida Home Buyers

*Group 4: Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, Rodrigo Betancourt · CAI 4510C Machine Intelligence · Dr. Martins Idahosa · Project 5 · December 2026*


## 1. Abstract and Goals

We integrated five course projects into one system that helps a Miami-area buyer or buy-and-renovate investor. From real Redfin ZIP-level data it answers: will this ZIP be a fast market next quarter (median days on market ≤ 75)? How many days will homes take to sell? Which other ZIPs fit buyers like me? It also learns a home-tour route that avoids flood-prone blocks. One orchestrator runs every stage, one API serves them, and every metric is logged.


## 2. Data and Preprocessing

Redfin Housing Market Tracker: 6,525 rolling three-month windows for 204 ZIPs in Miami-Dade, Broward and Palm Beach (single-family, Oct 2023–Sep 2026). Features are 10 current indicators, four 3-month changes and county. The label uses the next non-overlapping window. We split by time (train 2024, validation mid-2025, test Mar–Apr 2026) with 9-month purge gaps; imputation and scaling are fitted on training rows only. The graph (239 buyers, 1,736 edges) and the 5×5 gridworld are synthetic toy inputs, labeled as such.


## 3. Methods

Classic: Logistic Regression, Random Forest and Ridge behind one fit/predict/proba adapter. Neural: an MLP with MC Dropout (30 passes) and temperature scaling. Sequential: LSTM and Transformer forecasters (12 months in, 3 out), with MC Dropout and split-conformal intervals; at L = 12, quadratic attention costs only 144 pairs. Generative: a VAE-style latent sampler (probabilistic PCA, a linear VAE) with a likelihood filter and per-class cap, tested at 0/10/25% synthetic rows. Graph: Common Neighbors, Jaccard and Adamic–Adar link prediction. RL: tabular Q-learning (γ = 0.95, decaying ε and α). The orchestrator runs the DAG; FastAPI exposes four endpoints. Training used an NVIDIA RTX 5070 Ti.


## 4. Results


| Component | Key test result |
|---|---|

| Logistic Regression | AUC 0.810, F1 0.722 |

| Random Forest | AUC 0.835, F1 0.726 |

| MLP + temperature | AUC 0.831, F1 0.753, ECE 0.027→0.023 |

| Transformer forecast | MAE 15.0 days, MASE 1.44 (naive 1.47) |

| Augmentation 10% / 25% | ΔAUC -0.011 / -0.018 |

| Adamic–Adar | Hit@5 0.466 vs popularity 0.160 |

| Q-learning | optimal return reached at episode 26 |

The MLP gave the best accuracy, F1 and calibration; the Random Forest had a slightly higher AUC. Conformal widening raised forecast-interval coverage from 0.48 to 0.87 (target 0.80). Neighborhood scorers found three times more held-out ZIPs than popularity. Q-learning was sensitive to α₀: 0.1 needed 271–478 episodes; 0.5–0.9 needed 12–123. Synthetic augmentation lowered AUC, a negative result we keep.


## 5. MLOps and Ethics

Every run appends rows to outputs/run_log.csv: run id, UTC time, git commit, SHA-256 of data and config, seed, component, metric, latency, parameters and notes (232 rows, 78 runs). A PSI drift check, pinned dependencies, YAML configs, seed 42, a GitHub Actions workflow (ruff + 13 pytest tests) and six model cards complete the setup.

Bias: Redfin covers ZIPs with enough sales, so thin markets are under-represented; strong 2024→2026 drift can mislead; synthetic rows can copy old patterns. Privacy: only aggregate ZIP data; synthetic rows and buyers are flagged and cannot be re-identified. Fair Housing: recommendations are framed as "buyers with similar budgets", never by who lives there. Safety: low-confidence predictions are sent to human review.


## 6. Discussion and Limitations

Gains over the classic baseline are modest; drift matters more than model choice, so regular retraining and the drift check matter most. Monthly medians are noisy and series are short. The graph and gridworld are toys; real use would need real interaction data, flood maps and review.


## Appendix

Seed 42 · configs/*.yaml · run: python src/integration/orchestrate.py --stages all · full run log: outputs/run_log.csv · tables: docs/results_tables.md.


## References

- Gal, Y., & Ghahramani, Z. (2016). Dropout as a Bayesian approximation. ICML, 1050–1059.

- Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. ICML, 1321–1330.

- Hyndman, R. J., & Koehler, A. B. (2006). Another look at measures of forecast accuracy. International Journal of Forecasting, 22(4), 679–688.

- Liben-Nowell, D., & Kleinberg, J. (2007). The link-prediction problem for social networks. JASIST, 58(7), 1019–1031.

- Mitchell, M., et al. (2019). Model cards for model reporting. FAT* '19, 220–229.

- Tipping, M. E., & Bishop, C. M. (1999). Probabilistic principal component analysis. JRSS B, 61(3), 611–622.

*Word count: 711 (limit 950).*
