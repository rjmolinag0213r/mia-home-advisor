# MIA Market Intelligence: An Integrated Machine-Learning System for South Florida Home Buyers

*Group 4: Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, Rodrigo Betancourt · CAI 4510C Machine Intelligence · Dr. Martins Idahosa · Project 5 · December 2026*


## 1. Abstract and Goals

MIA (Miami-Dade Home & Condo Buyer Advisor) is our team's home-buying assistant. In this final project we integrated the machine-learning projects of the course into one system that serves MIA's users: Miami-area buyers and buy-and-renovate investors who must decide where and when to buy. From real Redfin ZIP-level market data the system answers three questions. Will homes in this ZIP code sell quickly next quarter (median days on market of 75 or less)? How many days will they take to sell? Which other ZIP codes fit buyers with a similar budget? A fourth component learns a home-tour route that avoids flood-prone blocks.

Our goals were (1) one orchestrated pipeline with consistent inputs and outputs, (2) honest evaluation on a time-based split with no leakage, (3) calibrated probabilities and prediction intervals rather than bare point estimates, and (4) full reproducibility through seeds, configuration files, pinned dependencies and an append-only run log. All stages run with one command and are served by one API. On the March–April 2026 test windows the calibrated neural network reached ROC-AUC 0.831 and F1-macro 0.753, the Transformer forecaster beat a naive baseline (MASE 1.44 vs 1.47), the Adamic–Adar recommender found held-out ZIPs about three times more often than a popularity ranking, and Q-learning reached the optimal tour at episode 26. Synthetic augmentation did not help; we report it as a negative result.


## 2. Data and Preprocessing

Market data. The main input is the Redfin Housing Market Tracker at ZIP level, a public download from the Redfin Data Center: single-family homes in Miami-Dade, Broward and Palm Beach counties, published as rolling three-month windows from October 2023 to September 2026. The file has 6,525 rows for 204 ZIP codes and is the same data used by MIA's Market Speed tab and by our Project 3. It is stored in data/base/ and never edited by code; its SHA-256 hash is written to every run-log row, so any change to the input is visible.

Features and label. Each row has ten current indicators (such as median sale price, homes sold, inventory, months of supply, median days on market and the sale-to-list ratio), four three-month changes of key indicators and a one-hot county code. The label is 1 when the ZIP's median days on market in the next, non-overlapping three-month window is 75 days or less. Using the next non-overlapping window keeps the label from sharing months with the features.

Time split. Rolling windows overlap, so a random split would leak future information into training. We split by the window's start month with nine-month purge gaps between partitions: training on 2024 windows, validation on May–June 2025 and testing on March–April 2026. Imputation (median) and standardization are fitted on training rows only and then applied to validation and test. Table 1 shows that the share of fast markets changes sharply between periods, the first sign of the drift discussed in Section 5.


*Table 1. Time-based split with nine-month purge gaps.*

| Partition | Windows | Rows | Share fast (label = 1) |
|---|---|---|---|

| Training | 2024 | 1,973 | 62.6% |

| Validation | May–Jun 2025 | 359 | 29.8% |

| Test | Mar–Apr 2026 | 358 | 57.5% |

Sequences. For forecasting we build monthly series of median days on market for each ZIP. A sliding window turns each series into pairs of 12 months in and 3 months out, and each ZIP's series is divided by its own training scale so that slow and fast ZIPs are comparable. The last three months (178 ZIPs with complete history) form the test set.

Synthetic toy inputs. The graph and gridworld components need data that real estate does not publish, so we made two small inputs and label them as synthetic everywhere. graph_edges.csv links 239 synthetic buyers to 179 ZIP codes they "saved" (1,736 edges): each buyer has a random budget, and the ZIPs they save are drawn from ZIPs whose real median price fits that budget. gridworld.csv is a 5×5 home-tour map with streets (0), flood-prone blocks (−5) and the target home (+10). Neither file describes real people.


## 3. Methods

Figure 1 shows the system. Data flows from the immutable inputs through optional augmentation into the supervised, sequential, graph and reinforcement-learning components, and the MLOps logger runs beside every stage.


![Figure 1. System diagram: Data → Augment (VAE) → Supervised (classic/neural) → Sequential → Graph recommender → RL policy, with the MLOps logger as a sidecar.](../docs/System_Diagram.png)

*Figure 1. System diagram: Data → Augment (VAE) → Supervised (classic/neural) → Sequential → Graph recommender → RL policy, with the MLOps logger as a sidecar.*


### 3.1 Orchestration and contracts

src/integration/orchestrate.py is a small DAG. It loads configs/default.yaml and one YAML file per component, sets every random seed (Python, NumPy, PyTorch, deterministic cuDNN), loads and splits the data once and then runs the selected stages (--stages classic,neural,generative,sequential,graph,rl or all). Each component exposes a run() function that receives the same prepared data dictionary and a logger factory and returns metrics plus model objects; models are saved under outputs/models/ and plots under outputs/artifacts/. Because the contracts are shared, the API in src/api/service.py loads the same saved models. POST /predict/tabular returns the classic and neural probabilities and their soft vote; POST /recommend/{customer_id} returns the top-K ZIPs; POST /forecast/ts returns a three-month forecast with an interval; and GET /policy/gridworld returns the learned policy as JSON. The same calls are available from a command line for demos without a server.


### 3.2 Classic models (Projects 1–2)

A slim adapter (src/classic/train_tabular.py and infer_tabular.py) wraps scikit-learn models behind fit, predict and predict_proba. We train Logistic Regression (C = 1) and a Random Forest (300 trees, maximum depth 8, at least 10 rows per leaf; Breiman, 2001) for the fast-market label, and Ridge regression for the number of days on market. The classic baseline used by the API is chosen by validation ROC-AUC only, never by test results.


### 3.3 Neural network (Project 3)

The neural component is a multilayer perceptron with two hidden layers (128 and 64 units), ReLU activations and dropout 0.2, trained with Adam (learning rate 0.001, batch size 64) for up to 40 epochs with early stopping on validation loss (patience 7). Two additions make its output trustworthy. First, temperature scaling (Guo et al., 2017) fits one temperature T on the validation set by minimizing negative log-likelihood, which corrects over- or under-confidence without changing the ranking. Second, Monte Carlo (MC) Dropout (Gal & Ghahramani, 2016) keeps dropout on at inference and averages 30 forward passes; the spread of the passes measures uncertainty. A prediction whose probability is within 0.15 of 0.5 is marked for human review.


### 3.4 Sequential models (Project 4)

Windowing utilities live in src/sequential/windowing.py. We compare a naive last-value baseline with two forecasters. The LSTM (Hochreiter & Schmidhuber, 1997) has one layer of 32 units. The Transformer (Vaswani et al., 2017) is an encoder with two layers, model width 32, four attention heads, sinusoidal positions and mean pooling. Both output all three future months at once and train with Adam (learning rate 0.003) and early stopping (patience 15). We report MAE, MAPE and MASE. MASE divides the error by the in-sample error of a naive one-step forecast (Hyndman & Koehler, 2006), so a model has real skill only if its MASE is below the naive model's.

For uncertainty we take 50 MC Dropout passes and use their 10th and 90th percentiles as an 80% interval. Because these intervals turned out to be too narrow, we added split-conformal calibration (Angelopoulos & Bates, 2021): the 80% quantile of absolute validation errors, per horizon step and with the finite-sample correction, is placed around the mean forecast. Unlike MC Dropout alone, this gives a coverage guarantee when validation and test errors are exchangeable.


### 3.5 Generative augmentation

The brief provides a VAE-style NumPy latent sampler. We implemented it as probabilistic PCA (Tipping & Bishop, 1999), which is exactly a linear Gaussian variational autoencoder (Kingma & Welling, 2014): an encoder z = Wᵀ(x − μ), a decoder x = μ + Wz + noise and a standard normal prior, fitted in closed form. A separate sampler with six latent dimensions is fitted to the standardized training rows of each class. Two guardrails from the brief are applied: a likelihood (KL-style) filter drops samples less likely than the least likely 1% of real rows, and synthetic rows per class are capped at the minority-class count. County one-hot columns are snapped back to a valid county. Every synthetic row is flagged is_synthetic and never enters validation or test. The ablation trains the same MLP with 0%, 10% and 25% synthetic rows.


### 3.6 Graph recommender

The buyer–ZIP graph is bipartite. For each buyer we hide 20% of their edges (seeded) as the test set and score every unseen ZIP with three neighborhood measures (Liben-Nowell & Kleinberg, 2007). Common Neighbors counts the paths buyer → ZIP → other buyer → candidate ZIP; Jaccard divides that overlap by the size of the union of the two neighborhoods; and Adamic–Adar (Adamic & Adar, 2003) weights each shared neighbor by 1/log(degree), so rare connections count more than popular ones. A popularity ranking is the baseline. We report Hit@5, MAP@5 and catalog coverage, the share of ZIPs recommended to at least one buyer.


### 3.7 Reinforcement learning

The tour agent uses tabular Q-learning (Watkins & Dayan, 1992) on the 5×5 grid. It starts in the bottom-left corner and must reach the target home in the top-right corner. Each move costs −0.1, entering a flood-prone block costs −5 and the target pays +10. We use γ = 0.95, ε-greedy exploration from 1.0 down to 0.05 (multiplied by 0.99 after each episode) and a decaying learning rate α_t = α₀ / (1 + t/τ) with α₀ = 0.5 and τ = 300, over 600 episodes of at most 60 steps. Value iteration on the same map gives the optimal return (9.2), so convergence is defined exactly: the first episode after which the greedy policy earns the optimal return for 20 episodes in a row. A 3×3 grid over the ε decay (0.95, 0.99, 0.995) and α₀ (0.1, 0.5, 0.9) measures sensitivity. The learned Q table, a policy heatmap and the return curve are saved.


### 3.8 Metrics and latency

Supervised models are scored with accuracy, F1-macro, ROC-AUC and expected calibration error (ECE, 10 bins). Latency is measured with time.perf_counter() around the model call for 100 runs after five warm-up calls, for a single example and for a batch of 32, and reported as the mean. Models were trained on an NVIDIA RTX 5070 Ti; the whole pipeline also runs on a CPU, and a quick mode with tiny epochs is used by the tests.


## 4. Results


### 4.1 Supervised models

Table 2 compares the supervised models on the test windows. The calibrated MLP has the best accuracy, F1-macro and calibration (ECE 0.027 before and 0.023 after temperature scaling, T = 1.01). The Random Forest has a slightly higher ROC-AUC (0.835) but is about 17 times slower per prediction. Logistic Regression was the best classic model on validation (AUC 0.797 vs 0.795), so it is the classic baseline the API uses. Ridge regression predicts the next quarter's median days on market with MAE 17.7 days (R² 0.29). The mean MC Dropout spread was 0.060, and 27.9% of test ZIPs fell in the low-confidence band that is sent to a person. Figure 2 shows the reliability diagram and the confusion matrix.


*Table 2. Supervised results on the test windows (March–April 2026).*

| Model | Accuracy | F1-macro | ROC-AUC | ECE | Latency b=1 (ms) | b=32 (ms) |
|---|---|---|---|---|---|---|

| Logistic Regression | 0.749 | 0.722 | 0.810 | 0.050 | 0.09 | 0.11 |

| Random Forest | 0.749 | 0.726 | 0.835 | 0.056 | 10.07 | 10.69 |

| MLP + temperature (T=1.01) | 0.763 | 0.753 | 0.831 | 0.023 (raw 0.027) | 0.60 | 0.49 |


![Figure 2. MLP reliability diagram (left) and confusion matrix (right) on the test windows.](../outputs/artifacts/neural_reliability_diagram.png) ![Figure 2. MLP reliability diagram (left) and confusion matrix (right) on the test windows.](../outputs/artifacts/neural_confusion_matrix.png)

*Figure 2. MLP reliability diagram (left) and confusion matrix (right) on the test windows.*


### 4.2 Generative augmentation ablation

Table 3 shows that synthetic rows made the MLP slightly worse: ROC-AUC fell by 0.011 with 10% and by 0.018 with 25% synthetic rows, and calibration error more than doubled. The sampler learns the 2024 training distribution, and the market changed strongly by 2026 (Section 5), so more samples of the old pattern do not help a model that is tested on the new one. We keep augmentation off in production and report this as an honest negative result.


*Table 3. Augmentation deltas (MLP, test windows).*

| Synthetic share | Synthetic rows | ROC-AUC | Δ AUC | F1-macro | Δ F1 | ECE |
|---|---|---|---|---|---|---|

| 0% | 0 | 0.831 | +0.000 | 0.753 | +0.000 | 0.023 |

| 10% | 197 | 0.820 | -0.011 | 0.741 | -0.012 | 0.033 |

| 25% | 493 | 0.812 | -0.018 | 0.742 | -0.011 | 0.053 |


### 4.3 Sequential forecasts

Table 4 shows that the Transformer was the most accurate forecaster (MAE 15.0 days, MASE 1.44), narrowly ahead of the naive baseline (1.47), while the LSTM did not beat the baseline (1.55). Monthly medians are noisy and the series are short (about three years), so a large gain was not expected. The more important result concerns uncertainty: MC Dropout intervals covered only 0.30 (LSTM) and 0.48 (Transformer) of the true values instead of 0.80, while conformal calibration raised coverage to 0.84 and 0.87. Figures 3 and 4 show true versus predicted values with intervals and the residuals.


*Table 4. Three-month forecasts of median days on market (last three months, 178 ZIPs).*

| Model | MAE (days) | MAPE (%) | MASE | 80% coverage: MC Dropout | 80% coverage: + conformal | Latency b=1 (ms) |
|---|---|---|---|---|---|---|

| naive_last_value | 15.2 | 17.2 | 1.47 | — | — | — |

| lstm | 15.6 | 19.2 | 1.55 | 0.30 | 0.84 | 0.13 |

| transformer | 15.0 | 17.1 | 1.44 | 0.48 | 0.87 | 0.62 |


![Figure 3. True vs. predicted days on market with conformal 80% intervals for sample ZIPs.](../outputs/artifacts/sequential_forecasts.png)

*Figure 3. True vs. predicted days on market with conformal 80% intervals for sample ZIPs.*


![Figure 4. Forecast residuals on the test months.](../outputs/artifacts/sequential_residuals.png)

*Figure 4. Forecast residuals on the test months.*


### 4.4 Graph recommender

All three neighborhood scorers found a held-out ZIP in the top five for about 45–47% of buyers, against 0.16 for popularity (Table 5, Figure 5). Adamic–Adar had the best ranking quality (MAP@5 0.252) and Jaccard the widest coverage (0.82); popularity recommended only 6.7% of the catalog, the same few ZIPs to everyone. Scoring takes about 0.13 ms per buyer, so recommendations are instant.


*Table 5. Graph scorer comparison (20% of each buyer's edges masked, K = 5).*

| Scorer | Hit@5 | MAP@5 | Coverage |
|---|---|---|---|

| common_neighbors | 0.450 | 0.232 | 0.77 |

| jaccard | 0.466 | 0.229 | 0.82 |

| adamic_adar | 0.466 | 0.252 | 0.80 |

| popularity | 0.160 | 0.056 | 0.07 |


![Figure 5. Hit@5, MAP@5 and coverage by scorer.](../outputs/artifacts/graph_hit_at_k.png)

*Figure 5. Hit@5, MAP@5 and coverage by scorer.*


### 4.5 Reinforcement learning

With the default settings the greedy policy reached the optimal return of 9.2 at episode 26 and kept it; the average return over the last 50 training episodes was 8.97, lower than the optimum only because of ε-greedy exploration. The learned route goes around every flood-prone block (Figure 6). Table 6 shows that the learning rate mattered most: with α₀ = 0.1 the agent needed 271–478 episodes, while α₀ of 0.5 or 0.9 needed 12–123. A faster ε decay helped only when the learning rate was high enough to use the extra exploitation.


*Table 6. RL sensitivity to the ε-decay and α₀ schedules.*

| ε decay | α₀ | Convergence episode | Avg return (last 50) |
|---|---|---|---|

| 0.95 | 0.1 | 271 | 8.96 |

| 0.95 | 0.5 | 20 | 8.65 |

| 0.95 | 0.9 | 14 | 8.74 |

| 0.99 | 0.1 | 425 | 8.22 |

| 0.99 | 0.5 | 26 | 8.97 |

| 0.99 | 0.9 | 123 | 8.25 |

| 0.995 | 0.1 | 478 | 8.97 |

| 0.995 | 0.5 | 13 | 8.74 |

| 0.995 | 0.9 | 12 | 9.08 |


![Figure 6. Learned policy over the reward map (left) and return per episode (right).](../outputs/artifacts/rl_policy_heatmap.png) ![Figure 6. Learned policy over the reward map (left) and return per episode (right).](../outputs/artifacts/rl_return_curve.png)

*Figure 6. Learned policy over the reward map (left) and return per episode (right).*


### 4.6 Latency and context trade-offs

Every model answers in about a millisecond or less except the Random Forest (10.1 ms), which is still fast enough for an interactive app. Scoring a batch of 32 costs almost the same time as scoring one example, so the API can score many ZIPs at once. For sequences, self-attention compares every pair of time steps, so its cost grows with the square of the sequence length, while an LSTM grows linearly but must process the steps one after another. With L = 12 months attention compares only 144 pairs, so the Transformer's single-example latency (0.62 ms) stays small. We chose L = 12 because one year of history covers the seasonal cycle of the Florida market; longer windows would leave few training pairs, because the data cover only three years.


## 5. MLOps and Ethics


### 5.1 Run logging and reproducibility

Every stage appends rows to outputs/run_log.csv with the required schema (src/mlops/runlog_schema.json): run_id, timestamp (UTC), git_commit, data_hash (SHA-256 of the input files), config_hash (SHA-256 of the YAML used), seed, component, metric_name, metric_value, latency_ms, params_json (kept under 256 characters) and notes. The log holds 232 rows from 78 runs across all six components, and a test checks that every row matches the schema. Reproducibility comes from a fixed seed (42) for every library with deterministic cuDNN, one YAML file per component, pinned dependencies in requirements.txt, immutable inputs in data/base/ (derived and synthetic data go to the git-ignored data/derived/) and artifact paths recorded with each run. Thirteen pytest tests cover the data contracts, the API contract and a quick end-to-end smoke run. A GitHub Actions workflow runs ruff and the tests on every push, and we verified that the pipeline runs from a clean clone in a fresh virtual environment.


### 5.2 Drift check

A population stability index (PSI) compares each feature's training and test distributions; values above 0.2 signal a shift. Table 7 shows strong drift in the three-month changes of inventory, days on market and homes sold, and in the level of days on market: the 2026 market is slower and has more supply than the 2024 market the models learned from. This explains the label shift in Table 1 and the failure of augmentation, and it is why the system must be retrained regularly.


*Table 7. Data drift between training and test (PSI; above 0.2 = shift).*

| Feature | PSI | Drift |
|---|---|---|

| chg3_Inventory | 0.966 | yes |

| chg3_Median Days On Market (days) | 0.609 | yes |

| chg3_Homes Sold | 0.580 | yes |

| Median Days On Market (days) | 0.258 | yes |

| Months Of Supply (months) | 0.182 | no |


### 5.3 Ethics, risk and transparency

- Bias. Redfin publishes ZIPs with enough sales, so thin or rural markets are under-represented and their forecasts are less reliable. Drift between 2024 and 2026 can make a model confidently wrong, and synthetic rows copy old patterns (an augmentation artifact). Label leakage is prevented by the non-overlapping label window, the purge gaps and preprocessing fitted on training rows only.

- Privacy. The models use only aggregate ZIP-level market data; no person's record is used. Synthetic buyers and synthetic rows are flagged, stored apart from real data and cannot be re-identified because they are not derived from individuals. Derived data are git-ignored and can be deleted and regenerated at any time.

- Fair Housing. Recommendations are framed as "buyers with similar budgets", never by who lives in an area, and no demographic feature is used, so the system cannot steer buyers by protected traits.

- Transparency. Each component has a one-page model card in docs/Model_Cards/ (Mitchell et al., 2019) with its intended use, data, metrics, limits and ethical notes.

- Safety. Probabilities are calibrated, forecasts carry intervals, and low-confidence predictions (27.9% of test ZIPs) are shown as uncertain and sent to a person rather than presented as advice.


## 6. Discussion and Limitations

The integrated system works end to end, but its gains over simple baselines are modest: the neural model improves F1 and calibration over Logistic Regression, and the Transformer is only slightly better than repeating last month's value. The biggest lesson is that drift mattered more than model choice. Between 2024 and 2026 the market slowed sharply, so the most valuable parts of the system are the time-based evaluation, the drift check and the ability to retrain with one command, not a larger network.

Uncertainty estimates also needed care. MC Dropout alone produced intervals that were far too narrow; conformal calibration fixed coverage with a few lines of code, and temperature scaling cut calibration error at no cost to accuracy. Negative results are part of the record: augmentation and the LSTM did not beat simpler options, and we kept them in the tables instead of tuning until they did.

Limitations: the monthly medians are noisy and the history covers only three years; the 75-day threshold is a business choice; the graph and gridworld are synthetic toys, so their numbers show that the methods work rather than how real buyers behave; and the system rates whole ZIP codes, not individual homes. Next steps are a scheduled monthly retraining job with the drift check as a gate, real (consented) buyer interactions for the recommender, and FEMA flood maps for the routing reward.


## Appendix

Seed 42 for every library. Configurations: configs/default.yaml, classic.yaml, neural.yaml, sequential.yaml, generative.yaml, graph.yaml and rl.yaml. Commands: python src/integration/orchestrate.py --stages all (full run), --stages classic,neural (supervised only), --stages generative,neural,sequential and --stages graph,rl. API: uvicorn src.api.service:app. Tests: pytest -q. Full tables: docs/results_tables.md. Table 8 shows one run-log row per component, with hashes shortened.


*Table 8. Run log snippet (outputs/run_log.csv).*

| run_id | component | metric | value | seed | data_hash | config_hash | git |
|---|---|---|---|---|---|---|---|

| generative-6b299a3e | generative | roc_auc | 0.831 | 42 | cd283ec0… | dfc9c3e5… | 1e14e43 |

| classic-e0f92b83 | classic | accuracy | 0.749 | 42 | cd283ec0… | cdcc4bce… | 1e14e43 |

| neural-100c9657 | neural | accuracy | 0.763 | 42 | cd283ec0… | f9d3bd67… | 1e14e43 |

| sequential-0a5f4da5 | sequential | mae | 15.208 | 42 | cd283ec0… | 0a1f314b… | 1e14e43 |

| graph-06f97351 | graph | hit_at_5 | 0.45 | 42 | c1a5dfa3… | 64389f84… | 1e14e43 |

| rl-c54753fb | rl | avg_return_last_50 | 8.97 | 42 | f828950a… | 396e7b3e… | 1e14e43 |


## References

- Adamic, L. A., & Adar, E. (2003). Friends and neighbors on the Web. Social Networks, 25(3), 211–230.

- Angelopoulos, A. N., & Bates, S. (2021). A gentle introduction to conformal prediction and distribution-free uncertainty quantification. arXiv:2107.07511.

- Breiman, L. (2001). Random forests. Machine Learning, 45(1), 5–32.

- Gal, Y., & Ghahramani, Z. (2016). Dropout as a Bayesian approximation: Representing model uncertainty in deep learning. Proceedings of ICML, 1050–1059.

- Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. Proceedings of ICML, 1321–1330.

- Hochreiter, S., & Schmidhuber, J. (1997). Long short-term memory. Neural Computation, 9(8), 1735–1780.

- Hyndman, R. J., & Koehler, A. B. (2006). Another look at measures of forecast accuracy. International Journal of Forecasting, 22(4), 679–688.

- Kingma, D. P., & Welling, M. (2014). Auto-encoding variational Bayes. Proceedings of ICLR.

- Liben-Nowell, D., & Kleinberg, J. (2007). The link-prediction problem for social networks. Journal of the American Society for Information Science and Technology, 58(7), 1019–1031.

- Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E., Raji, I. D., & Gebru, T. (2019). Model cards for model reporting. Proceedings of FAT* '19, 220–229.

- Tipping, M. E., & Bishop, C. M. (1999). Probabilistic principal component analysis. Journal of the Royal Statistical Society: Series B, 61(3), 611–622.

- Vaswani, A., Shazeer, N., Parmar, N., Uszkoreit, J., Jones, L., Gomez, A. N., Kaiser, Ł., & Polosukhin, I. (2017). Attention is all you need. Advances in Neural Information Processing Systems, 30.

- Watkins, C. J. C. H., & Dayan, P. (1992). Q-learning. Machine Learning, 8(3–4), 279–292.

*Running text: 2999 words (tables, captions and references excluded).*
