"""Build docs/Final_Report.(md|docx) (8-12 pages, rubric outline) and docs/Slides.pptx from outputs/results.json."""
import csv
import json
import pathlib
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from pptx import Presentation
from pptx.dml.color import RGBColor as PRGB
from pptx.util import Inches as PI
from pptx.util import Pt as PP

ROOT = pathlib.Path(__file__).resolve().parents[1]
R = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))
C, N, S, G, RL, GEN = R["classic"], R["neural"], R["sequential"], R["graph"], R["rl"], R["generative"]
D = R["data"]
TEAM = "Group 4: Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, Rodrigo Betancourt · CAI 4510C Machine Intelligence · Dr. Martins Idahosa · Project 5 · December 2026"
ART = "outputs/artifacts/"


def md_tables():
    """The generated docs/results_tables.md, as {section: rows}."""
    text = (ROOT / "docs" / "results_tables.md").read_text(encoding="utf-8")
    out = {}
    for sec in re.split(r"^## ", text, flags=re.M)[1:]:
        title, *lines = sec.splitlines()
        rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines
                if ln.startswith("|") and not set(ln.replace("|", "").strip()) <= set("-: ")]
        out[title.split(":")[0].split(" (")[0]] = rows
    return out


def runlog_snippet():
    """One run-log row per component (hashes shortened)."""
    rows, seen = [["run_id", "component", "metric", "value", "seed", "data_hash", "config_hash", "git"]], set()
    for r in _LOG:
        if r["component"] in seen:
            continue
        seen.add(r["component"])
        rows.append([r["run_id"], r["component"], r["metric_name"], str(round(float(r["metric_value"]), 3)),
                     r["seed"], r["data_hash"][:8] + "…", r["config_hash"][:8] + "…", r["git_commit"]])
    return rows


with open(ROOT / "outputs" / "run_log.csv", encoding="utf-8") as _fh:
    _LOG = list(csv.DictReader(_fh))
T = md_tables()
N_ROWS, N_RUNS = len(_LOG), len({r["run_id"] for r in _LOG})
pct = lambda v: f"{v * 100:.1f}%"  # noqa: E731
_sens = RL["sensitivity"]
SLOW = [s["convergence_episode"] for s in _sens if s["alpha0"] == 0.1 and s["convergence_episode"] is not None]
FAST = [s["convergence_episode"] for s in _sens if s["alpha0"] >= 0.5 and s["convergence_episode"] is not None]

REPORT = [
    ("title", "MIA Market Intelligence: An Integrated Machine-Learning System for South Florida Home Buyers"),
    ("sub", TEAM),

    ("h", "1. Abstract and Goals"),
    ("p", "MIA (Miami-Dade Home & Condo Buyer Advisor) is our team's home-buying assistant. In this final project we "
          "integrated the machine-learning projects of the course into one system that serves MIA's users: Miami-area "
          "buyers and buy-and-renovate investors who must decide where and when to buy. From real Redfin ZIP-level market "
          "data the system answers three questions. Will homes in this ZIP code sell quickly next quarter (median days on "
          "market of 75 or less)? How many days will they take to sell? Which other ZIP codes fit buyers with a similar "
          "budget? A fourth component learns a home-tour route that avoids flood-prone blocks."),
    ("p", "Our goals were (1) one orchestrated pipeline with consistent inputs and outputs, (2) honest evaluation on a "
          "time-based split with no leakage, (3) calibrated probabilities and prediction intervals rather than bare point "
          "estimates, and (4) full reproducibility through seeds, configuration files, pinned dependencies and an "
          "append-only run log. All stages run with one command and are served by one API. On the March–April 2026 test "
          f"windows the calibrated neural network reached ROC-AUC {N['roc_auc']:.3f} and F1-macro {N['f1_macro']:.3f}, the "
          f"Transformer forecaster beat a naive baseline (MASE {S['transformer']['mase']:.2f} vs "
          f"{S['naive_last_value']['mase']:.2f}), the Adamic–Adar recommender found held-out ZIPs about three times more "
          f"often than a popularity ranking, and Q-learning reached the optimal tour at episode {RL['convergence_episode']}. "
          "Synthetic augmentation did not help; we report it as a negative result."),

    ("h", "2. Data and Preprocessing"),
    ("p", "Market data. The main input is the Redfin Housing Market Tracker at ZIP level, a public download from the Redfin "
          "Data Center: single-family homes in Miami-Dade, Broward and Palm Beach counties, published as rolling three-month "
          "windows from October 2023 to September 2026. The file has 6,525 rows for 204 ZIP codes and is the same data used "
          "by MIA's Market Speed tab and by our Project 3. It is stored in data/base/ and never edited by code; its SHA-256 "
          "hash is written to every run-log row, so any change to the input is visible."),
    ("p", "Features and label. Each row has ten current indicators (such as median sale price, homes sold, inventory, "
          "months of supply, median days on market and the sale-to-list ratio), four three-month changes of key indicators "
          "and a one-hot county code. The label is 1 when the ZIP's median days on market in the next, non-overlapping "
          "three-month window is 75 days or less. Using the next non-overlapping window keeps the label from sharing months "
          "with the features."),
    ("p", "Time split. Rolling windows overlap, so a random split would leak future information into training. We split by "
          "the window's start month with nine-month purge gaps between partitions: training on 2024 windows, validation on "
          "May–June 2025 and testing on March–April 2026. Imputation (median) and standardization are fitted on training rows "
          "only and then applied to validation and test. Table 1 shows that the share of fast markets changes sharply between "
          "periods, the first sign of the drift discussed in Section 5."),
    ("table", [["Partition", "Windows", "Rows", "Share fast (label = 1)"],
               ["Training", "2024", f"{D['train']['rows']:,}", pct(D["train"]["share_fast"])],
               ["Validation", "May–Jun 2025", f"{D['validation']['rows']:,}", pct(D["validation"]["share_fast"])],
               ["Test", "Mar–Apr 2026", f"{D['test']['rows']:,}", pct(D["test"]["share_fast"])]],
     "Table 1. Time-based split with nine-month purge gaps."),
    ("p", "Sequences. For forecasting we build monthly series of median days on market for each ZIP. A sliding window turns "
          "each series into pairs of 12 months in and 3 months out, and each ZIP's series is divided by its own training "
          "scale so that slow and fast ZIPs are comparable. The last three months (178 ZIPs with complete history) form the "
          "test set."),
    ("p", "Synthetic toy inputs. The graph and gridworld components need data that real estate does not publish, so we made "
          "two small inputs and label them as synthetic everywhere. graph_edges.csv links 239 synthetic buyers to 179 ZIP "
          "codes they \"saved\" (1,736 edges): each buyer has a random budget, and the ZIPs they save are drawn from ZIPs "
          "whose real median price fits that budget. gridworld.csv is a 5×5 home-tour map with streets (0), flood-prone "
          "blocks (−5) and the target home (+10). Neither file describes real people."),

    ("h", "3. Methods"),
    ("p", "Figure 1 shows the system. Data flows from the immutable inputs through optional augmentation into the supervised, "
          "sequential, graph and reinforcement-learning components, and the MLOps logger runs beside every stage."),
    ("fig", "docs/System_Diagram.png", "Figure 1. System diagram: Data → Augment (VAE) → Supervised (classic/neural) → "
                                       "Sequential → Graph recommender → RL policy, with the MLOps logger as a sidecar.", 6.3),
    ("h2", "3.1 Orchestration and contracts"),
    ("p", "src/integration/orchestrate.py is a small DAG. It loads configs/default.yaml and one YAML file per component, sets "
          "every random seed (Python, NumPy, PyTorch, deterministic cuDNN), loads and splits the data once and then runs the "
          "selected stages (--stages classic,neural,generative,sequential,graph,rl or all). Each component exposes a run() "
          "function that receives the same prepared data dictionary and a logger factory and returns metrics plus model "
          "objects; models are saved under outputs/models/ and plots under outputs/artifacts/. Because the contracts are "
          "shared, the API in src/api/service.py loads the same saved models. POST /predict/tabular returns the classic and "
          "neural probabilities and their soft vote; POST /recommend/{customer_id} returns the top-K ZIPs; POST /forecast/ts "
          "returns a three-month forecast with an interval; and GET /policy/gridworld returns the learned policy as JSON. "
          "The same calls are available from a command line for demos without a server."),
    ("h2", "3.2 Classic models (Projects 1–2)"),
    ("p", "A slim adapter (src/classic/train_tabular.py and infer_tabular.py) wraps scikit-learn models behind fit, predict "
          "and predict_proba. We train Logistic Regression (C = 1) and a Random Forest (300 trees, maximum depth 8, at least "
          "10 rows per leaf; Breiman, 2001) for the fast-market label, and Ridge regression for the number of days on market. "
          "The classic baseline used by the API is chosen by validation ROC-AUC only, never by test results."),
    ("h2", "3.3 Neural network (Project 3)"),
    ("p", "The neural component is a multilayer perceptron with two hidden layers (128 and 64 units), ReLU activations and "
          "dropout 0.2, trained with Adam (learning rate 0.001, batch size 64) for up to 40 epochs with early stopping on "
          "validation loss (patience 7). Two additions make its output trustworthy. First, temperature scaling (Guo et al., "
          "2017) fits one temperature T on the validation set by minimizing negative log-likelihood, which corrects over- or "
          "under-confidence without changing the ranking. Second, Monte Carlo (MC) Dropout (Gal & Ghahramani, 2016) keeps "
          "dropout on at inference and averages 30 forward passes; the spread of the passes measures uncertainty. A "
          "prediction whose probability is within 0.15 of 0.5 is marked for human review."),
    ("h2", "3.4 Sequential models (Project 4)"),
    ("p", "Windowing utilities live in src/sequential/windowing.py. We compare a naive last-value baseline with two "
          "forecasters. The LSTM (Hochreiter & Schmidhuber, 1997) has one layer of 32 units. The Transformer (Vaswani et al., "
          "2017) is an encoder with two layers, model width 32, four attention heads, sinusoidal positions and mean pooling. "
          "Both output all three future months at once and train with Adam (learning rate 0.003) and early stopping "
          "(patience 15). We report MAE, MAPE and MASE. MASE divides the error by the in-sample error of a naive one-step "
          "forecast (Hyndman & Koehler, 2006), so a model has real skill only if its MASE is below the naive model's."),
    ("p", "For uncertainty we take 50 MC Dropout passes and use their 10th and 90th percentiles as an 80% interval. Because "
          "these intervals turned out to be too narrow, we added split-conformal calibration (Angelopoulos & Bates, 2021): the "
          "80% quantile of absolute validation errors, per horizon step and with the finite-sample correction, is placed "
          "around the mean forecast. Unlike MC Dropout alone, this gives a coverage guarantee when validation and test errors "
          "are exchangeable."),
    ("h2", "3.5 Generative augmentation"),
    ("p", "The brief provides a VAE-style NumPy latent sampler. We implemented it as probabilistic PCA (Tipping & Bishop, "
          "1999), which is exactly a linear Gaussian variational autoencoder (Kingma & Welling, 2014): an encoder "
          "z = Wᵀ(x − μ), a decoder x = μ + Wz + noise and a standard normal prior, fitted in closed form. A separate "
          "sampler with six latent dimensions is fitted to the standardized training rows of each class. Two guardrails from "
          "the brief are applied: a likelihood (KL-style) filter drops samples less likely than the least likely 1% of real "
          "rows, and synthetic rows per class are capped at the minority-class count. County one-hot columns are snapped back "
          "to a valid county. Every synthetic row is flagged is_synthetic and never enters validation or test. The ablation "
          "trains the same MLP with 0%, 10% and 25% synthetic rows."),
    ("h2", "3.6 Graph recommender"),
    ("p", "The buyer–ZIP graph is bipartite. For each buyer we hide 20% of their edges (seeded) as the test set and score "
          "every unseen ZIP with three neighborhood measures (Liben-Nowell & Kleinberg, 2007). Common Neighbors counts the "
          "paths buyer → ZIP → other buyer → candidate ZIP; Jaccard divides that overlap by the size of the union of the two "
          "neighborhoods; and Adamic–Adar (Adamic & Adar, 2003) weights each shared neighbor by 1/log(degree), so rare "
          "connections count more than popular ones. A popularity ranking is the baseline. We report Hit@5, MAP@5 and "
          "catalog coverage, the share of ZIPs recommended to at least one buyer."),
    ("h2", "3.7 Reinforcement learning"),
    ("p", "The tour agent uses tabular Q-learning (Watkins & Dayan, 1992) on the 5×5 grid. It starts in the bottom-left "
          "corner and must reach the target home in the top-right corner. Each move costs −0.1, entering a flood-prone block "
          "costs −5 and the target pays +10. We use γ = 0.95, ε-greedy exploration from 1.0 down to 0.05 (multiplied by 0.99 "
          "after each episode) and a decaying learning rate α_t = α₀ / (1 + t/τ) with α₀ = 0.5 and τ = 300, over 600 "
          "episodes of at most 60 steps. Value iteration on the same map gives the optimal return (9.2), so convergence is "
          "defined exactly: the first episode after which the greedy policy earns the optimal return for 20 episodes in a row. "
          "A 3×3 grid over the ε decay (0.95, 0.99, 0.995) and α₀ (0.1, 0.5, 0.9) measures sensitivity. The learned Q table, "
          "a policy heatmap and the return curve are saved."),
    ("h2", "3.8 Metrics and latency"),
    ("p", "Supervised models are scored with accuracy, F1-macro, ROC-AUC and expected calibration error (ECE, 10 bins). "
          "Latency is measured with time.perf_counter() around the model call for 100 runs after five warm-up calls, for a "
          "single example and for a batch of 32, and reported as the mean. Models were trained on an NVIDIA RTX 5070 Ti; the "
          "whole pipeline also runs on a CPU, and a quick mode with tiny epochs is used by the tests."),

    ("h", "4. Results"),
    ("h2", "4.1 Supervised models"),
    ("p", "Table 2 compares the supervised models on the test windows. The calibrated MLP has the best accuracy, F1-macro "
          f"and calibration (ECE {N['ece_raw']:.3f} before and {N['ece']:.3f} after temperature scaling, T = {N['T']:.2f}). "
          f"The Random Forest has a slightly higher ROC-AUC ({C['random_forest']['roc_auc']:.3f}) but is about 17 times "
          "slower per prediction. Logistic Regression was the best classic model on validation (AUC "
          f"{C['logistic_regression']['val_auc']:.3f} vs {C['random_forest']['val_auc']:.3f}), so it is the classic baseline "
          f"the API uses. Ridge regression predicts the next quarter's median days on market with MAE {C['ridge']['mae_days']:.1f} "
          f"days (R² {C['ridge']['r2']:.2f}). The mean MC Dropout spread was {N['mc_std']:.3f}, and "
          f"{pct(N['human_review_share'])} of test ZIPs fell in the low-confidence band that is sent to a person. Figure 2 "
          "shows the reliability diagram and the confusion matrix."),
    ("table", T["Supervised"], "Table 2. Supervised results on the test windows (March–April 2026)."),
    ("figs", [ART + "neural_reliability_diagram.png", ART + "neural_confusion_matrix.png"],
     "Figure 2. MLP reliability diagram (left) and confusion matrix (right) on the test windows.", 2.85),
    ("h2", "4.2 Generative augmentation ablation"),
    ("p", "Table 3 shows that synthetic rows made the MLP slightly worse: ROC-AUC fell by "
          f"{-GEN['0.1']['delta_auc_vs_0']:.3f} with 10% and by {-GEN['0.25']['delta_auc_vs_0']:.3f} with 25% synthetic rows, "
          "and calibration error more than doubled. The sampler learns the 2024 training distribution, and the market changed "
          "strongly by 2026 (Section 5), so more samples of the old pattern do not help a model that is tested on the new one. "
          "We keep augmentation off in production and report this as an honest negative result."),
    ("table", T["Generative augmentation ablation"], "Table 3. Augmentation deltas (MLP, test windows)."),
    ("h2", "4.3 Sequential forecasts"),
    ("p", f"Table 4 shows that the Transformer was the most accurate forecaster (MAE {S['transformer']['mae']:.1f} days, "
          f"MASE {S['transformer']['mase']:.2f}), narrowly ahead of the naive baseline ({S['naive_last_value']['mase']:.2f}), "
          f"while the LSTM did not beat the baseline ({S['lstm']['mase']:.2f}). Monthly medians are noisy and the series are "
          "short (about three years), so a large gain was not expected. The more important result concerns uncertainty: MC "
          f"Dropout intervals covered only {S['lstm']['interval_coverage']:.2f} (LSTM) and "
          f"{S['transformer']['interval_coverage']:.2f} (Transformer) of the true values instead of 0.80, while conformal "
          f"calibration raised coverage to {S['lstm']['conformal_coverage']:.2f} and "
          f"{S['transformer']['conformal_coverage']:.2f}. Figures 3 and 4 show true versus predicted values with intervals and "
          "the residuals."),
    ("table", T["Sequential"], "Table 4. Three-month forecasts of median days on market (last three months, 178 ZIPs)."),
    ("fig", ART + "sequential_forecasts.png", "Figure 3. True vs. predicted days on market with conformal 80% intervals for sample ZIPs.", 6.0),
    ("fig", ART + "sequential_residuals.png", "Figure 4. Forecast residuals on the test months.", 3.6),
    ("h2", "4.4 Graph recommender"),
    ("p", "All three neighborhood scorers found a held-out ZIP in the top five for about 45–47% of buyers, against "
          f"{G['popularity']['hit_at_k']:.2f} for popularity (Table 5, Figure 5). Adamic–Adar had the best ranking quality "
          f"(MAP@5 {G['adamic_adar']['map_at_k']:.3f}) and Jaccard the widest coverage ({G['jaccard']['coverage']:.2f}); "
          f"popularity recommended only {pct(G['popularity']['coverage'])} of the catalog, the same few ZIPs to everyone. "
          f"Scoring takes about {G['adamic_adar']['latency_ms_per_buyer']:.2f} ms per buyer, so recommendations are instant."),
    ("table", T["Graph recommender"], "Table 5. Graph scorer comparison (20% of each buyer's edges masked, K = 5)."),
    ("fig", ART + "graph_hit_at_k.png", "Figure 5. Hit@5, MAP@5 and coverage by scorer.", 4.0),
    ("h2", "4.5 Reinforcement learning"),
    ("p", f"With the default settings the greedy policy reached the optimal return of {RL['optimal_return']:.1f} at episode "
          f"{RL['convergence_episode']} and kept it; the average return over the last 50 training episodes was "
          f"{RL['avg_return_last_50']:.2f}, lower than the optimum only because of ε-greedy exploration. The learned route "
          "goes around every flood-prone block (Figure 6). Table 6 shows that the learning rate mattered most: with α₀ = 0.1 "
          f"the agent needed {min(SLOW)}–{max(SLOW)} episodes, while α₀ of 0.5 or 0.9 needed {min(FAST)}–{max(FAST)}. A faster "
          "ε decay helped only when the learning rate was high enough to use the extra exploitation."),
    ("table", T["RL"], "Table 6. RL sensitivity to the ε-decay and α₀ schedules."),
    ("figs", [ART + "rl_policy_heatmap.png", ART + "rl_return_curve.png"],
     "Figure 6. Learned policy over the reward map (left) and return per episode (right).", 2.85),
    ("h2", "4.6 Latency and context trade-offs"),
    ("p", "Every model answers in about a millisecond or less except the Random Forest "
          f"({C['random_forest']['latency_ms_b1']:.1f} ms), which is still fast enough for an interactive app. Scoring a "
          "batch of 32 costs almost the same time as scoring one example, so the API can score many ZIPs at once. For "
          "sequences, self-attention compares every pair of time steps, so its cost grows with the square of the sequence "
          "length, while an LSTM grows linearly but must process the steps one after another. With L = 12 months attention "
          f"compares only 144 pairs, so the Transformer's single-example latency ({S['transformer']['latency_ms_b1']:.2f} ms) "
          "stays small. We chose L = 12 because one year of history covers the seasonal cycle of the Florida market; longer "
          "windows would leave few training pairs, because the data cover only three years."),

    ("h", "5. MLOps and Ethics"),
    ("h2", "5.1 Run logging and reproducibility"),
    ("p", "Every stage appends rows to outputs/run_log.csv with the required schema (src/mlops/runlog_schema.json): run_id, "
          "timestamp (UTC), git_commit, data_hash (SHA-256 of the input files), config_hash (SHA-256 of the YAML used), seed, "
          "component, metric_name, metric_value, latency_ms, params_json (kept under 256 characters) and notes. The log holds "
          f"{N_ROWS} rows from {N_RUNS} runs across all six components, and a test checks that every row matches the schema. "
          "Reproducibility comes from a fixed seed (42) for every library with deterministic cuDNN, one YAML file per "
          "component, pinned dependencies in requirements.txt, immutable inputs in data/base/ (derived and synthetic data go "
          "to the git-ignored data/derived/) and artifact paths recorded with each run. Thirteen pytest tests cover the data "
          "contracts, the API contract and a quick end-to-end smoke run. A GitHub Actions workflow runs ruff and the tests on "
          "every push, and we verified that the pipeline runs from a clean clone in a fresh virtual environment."),
    ("h2", "5.2 Drift check"),
    ("p", "A population stability index (PSI) compares each feature's training and test distributions; values above 0.2 "
          "signal a shift. Table 7 shows strong drift in the three-month changes of inventory, days on market and homes sold, "
          "and in the level of days on market: the 2026 market is slower and has more supply than the 2024 market the models "
          "learned from. This explains the label shift in Table 1 and the failure of augmentation, and it is why the system "
          "must be retrained regularly."),
    ("table", T["Data drift"], "Table 7. Data drift between training and test (PSI; above 0.2 = shift)."),
    ("h2", "5.3 Ethics, risk and transparency"),
    ("bullet", "Bias. Redfin publishes ZIPs with enough sales, so thin or rural markets are under-represented and their "
               "forecasts are less reliable. Drift between 2024 and 2026 can make a model confidently wrong, and synthetic "
               "rows copy old patterns (an augmentation artifact). Label leakage is prevented by the non-overlapping label "
               "window, the purge gaps and preprocessing fitted on training rows only."),
    ("bullet", "Privacy. The models use only aggregate ZIP-level market data; no person's record is used. Synthetic buyers "
               "and synthetic rows are flagged, stored apart from real data and cannot be re-identified because they are not "
               "derived from individuals. Derived data are git-ignored and can be deleted and regenerated at any time."),
    ("bullet", "Fair Housing. Recommendations are framed as \"buyers with similar budgets\", never by who lives in an area, "
               "and no demographic feature is used, so the system cannot steer buyers by protected traits."),
    ("bullet", "Transparency. Each component has a one-page model card in docs/Model_Cards/ (Mitchell et al., 2019) with its "
               "intended use, data, metrics, limits and ethical notes."),
    ("bullet", "Safety. Probabilities are calibrated, forecasts carry intervals, and low-confidence predictions "
               f"({pct(N['human_review_share'])} of test ZIPs) are shown as uncertain and sent to a person rather than "
               "presented as advice."),

    ("h", "6. Discussion and Limitations"),
    ("p", "The integrated system works end to end, but its gains over simple baselines are modest: the neural model improves "
          "F1 and calibration over Logistic Regression, and the Transformer is only slightly better than repeating last "
          "month's value. The biggest lesson is that drift mattered more than model choice. Between 2024 and 2026 the market "
          "slowed sharply, so the most valuable parts of the system are the time-based evaluation, the drift check and the "
          "ability to retrain with one command, not a larger network."),
    ("p", "Uncertainty estimates also needed care. MC Dropout alone produced intervals that were far too narrow; conformal "
          "calibration fixed coverage with a few lines of code, and temperature scaling cut calibration error at no cost to "
          "accuracy. Negative results are part of the record: augmentation and the LSTM did not beat simpler options, and we "
          "kept them in the tables instead of tuning until they did."),
    ("p", "Limitations: the monthly medians are noisy and the history covers only three years; the 75-day threshold is a "
          "business choice; the graph and gridworld are synthetic toys, so their numbers show that the methods work rather "
          "than how real buyers behave; and the system rates whole ZIP codes, not individual homes. Next steps are a scheduled "
          "monthly retraining job with the drift check as a gate, real (consented) buyer interactions for the recommender, "
          "and FEMA flood maps for the routing reward."),

    ("h", "Appendix"),
    ("p", "Seed 42 for every library. Configurations: configs/default.yaml, classic.yaml, neural.yaml, sequential.yaml, "
          "generative.yaml, graph.yaml and rl.yaml. Commands: python src/integration/orchestrate.py --stages all (full run), "
          "--stages classic,neural (supervised only), --stages generative,neural,sequential and --stages graph,rl. API: "
          "uvicorn src.api.service:app. Tests: pytest -q. Full tables: docs/results_tables.md. Table 8 shows one run-log row "
          "per component, with hashes shortened."),
    ("table", runlog_snippet(), "Table 8. Run log snippet (outputs/run_log.csv)."),

    ("h", "References"),
    ("ref", "Adamic, L. A., & Adar, E. (2003). Friends and neighbors on the Web. Social Networks, 25(3), 211–230."),
    ("ref", "Angelopoulos, A. N., & Bates, S. (2021). A gentle introduction to conformal prediction and distribution-free uncertainty quantification. arXiv:2107.07511."),
    ("ref", "Breiman, L. (2001). Random forests. Machine Learning, 45(1), 5–32."),
    ("ref", "Gal, Y., & Ghahramani, Z. (2016). Dropout as a Bayesian approximation: Representing model uncertainty in deep learning. Proceedings of ICML, 1050–1059."),
    ("ref", "Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On calibration of modern neural networks. Proceedings of ICML, 1321–1330."),
    ("ref", "Hochreiter, S., & Schmidhuber, J. (1997). Long short-term memory. Neural Computation, 9(8), 1735–1780."),
    ("ref", "Hyndman, R. J., & Koehler, A. B. (2006). Another look at measures of forecast accuracy. International Journal of Forecasting, 22(4), 679–688."),
    ("ref", "Kingma, D. P., & Welling, M. (2014). Auto-encoding variational Bayes. Proceedings of ICLR."),
    ("ref", "Liben-Nowell, D., & Kleinberg, J. (2007). The link-prediction problem for social networks. Journal of the American Society for Information Science and Technology, 58(7), 1019–1031."),
    ("ref", "Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E., Raji, I. D., & Gebru, T. (2019). Model cards for model reporting. Proceedings of FAT* '19, 220–229."),
    ("ref", "Tipping, M. E., & Bishop, C. M. (1999). Probabilistic principal component analysis. Journal of the Royal Statistical Society: Series B, 61(3), 611–622."),
    ("ref", "Vaswani, A., Shazeer, N., Parmar, N., Uszkoreit, J., Jones, L., Gomez, A. N., Kaiser, Ł., & Polosukhin, I. (2017). Attention is all you need. Advances in Neural Information Processing Systems, 30."),
    ("ref", "Watkins, C. J. C. H., & Dayan, P. (1992). Q-learning. Machine Learning, 8(3–4), 279–292."),
]


def words(blocks):
    """Words of running text (paragraphs, bullets, headings); tables, captions and references excluded."""
    return sum(len(re.findall(r"\S+", b[1])) for b in blocks if b[0] in ("p", "bullet", "h", "h2"))


def _caption(doc, text):
    cap = doc.add_paragraph(text)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in cap.runs:
        r.font.size, r.italic = Pt(9), True


def build_report():
    total = words(REPORT)
    md = []
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    for b in REPORT:
        kind, v = b[0], b[1]
        if kind == "title":
            md.append(f"# {v}")
            doc.add_heading(v, 0)
        elif kind == "sub":
            md.append(f"*{v}*")
            doc.add_paragraph(v).runs[0].italic = True
        elif kind == "h":
            md.append(f"\n## {v}")
            doc.add_heading(v, 1)
        elif kind == "h2":
            md.append(f"\n### {v}")
            doc.add_heading(v, 2)
        elif kind == "p":
            md.append(v)
            doc.add_paragraph(v)
        elif kind == "bullet":
            md.append(f"- {v}")
            doc.add_paragraph(v, style="List Bullet")
        elif kind == "table":
            cap = b[2]
            md.append(f"\n*{cap}*\n\n| " + " | ".join(v[0]) + " |\n|" + "---|" * len(v[0]))
            md += ["| " + " | ".join(r) + " |" for r in v[1:]]
            p = doc.add_paragraph(cap)
            p.runs[0].italic, p.runs[0].font.size = True, Pt(9)
            t = doc.add_table(rows=len(v), cols=len(v[0]))
            t.style = "Light Grid Accent 1"
            for i, row in enumerate(v):
                for j, cell in enumerate(row):
                    t.cell(i, j).text = cell
                    for para in t.cell(i, j).paragraphs:
                        for r in para.runs:
                            r.font.size = Pt(9)
            doc.add_paragraph()
        elif kind == "fig":
            cap, w = b[2], b[3]
            md.append(f"\n![{cap}](../{v})\n\n*{cap}*")
            doc.add_picture(str(ROOT / v), width=Inches(w))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            _caption(doc, cap)
        elif kind == "figs":
            cap, w = b[2], b[3]
            md.append("\n" + " ".join(f"![{cap}](../{p})" for p in v) + f"\n\n*{cap}*")
            para = doc.add_paragraph()
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for pth in v:
                para.add_run().add_picture(str(ROOT / pth), width=Inches(w))
                para.add_run(" ")
            _caption(doc, cap)
        elif kind == "ref":
            md.append(f"- {v}")
            p = doc.add_paragraph(v)
            p.paragraph_format.left_indent = Inches(0.5)
            p.paragraph_format.first_line_indent = Inches(-0.5)
    doc.save(ROOT / "docs" / "Final_Report.docx")
    (ROOT / "docs" / "Final_Report.md").write_text(
        "\n\n".join(md) + f"\n\n*Running text: {total} words (tables, captions and references excluded).*\n", encoding="utf-8")
    return total


BG, TEXT, MUTED, TEAL, PURPLE = PRGB(0x08, 0x07, 0x0D), PRGB(0xF5, 0xF3, 0xFF), PRGB(0xC4, 0xB5, 0xFD), PRGB(0x2D, 0xD4, 0xBF), PRGB(0xC0, 0x84, 0xFC)


def build_slides():
    prs = Presentation()
    prs.slide_width, prs.slide_height = PI(13.333), PI(7.5)
    blank = prs.slide_layouts[6]
    art = ROOT / "outputs" / "artifacts"

    def slide(title, eyebrow):
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = BG
        tb = s.shapes.add_textbox(PI(0.6), PI(0.35), PI(12), PI(0.4)).text_frame
        tb.text = eyebrow.upper()
        tb.paragraphs[0].runs[0].font.size, tb.paragraphs[0].runs[0].font.color.rgb = PP(14), PURPLE
        tb.paragraphs[0].runs[0].font.bold = True
        tt = s.shapes.add_textbox(PI(0.6), PI(0.7), PI(12.1), PI(0.9)).text_frame
        tt.word_wrap = True
        tt.text = title
        r = tt.paragraphs[0].runs[0]
        r.font.size, r.font.bold, r.font.color.rgb = PP(30 if len(title) < 60 else 26), True, TEXT
        return s

    def bullets(s, items, x=0.6, y=1.8, w=6.0, h=5.0, size=18):
        tf = s.shapes.add_textbox(PI(x), PI(y), PI(w), PI(h)).text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = "• " + it
            p.space_after = PP(8)
            for run in p.runs:
                run.font.size, run.font.color.rgb = PP(size), MUTED

    def pic(s, path, x, y, w=None, h=None):
        kw = {}
        if w:
            kw["width"] = PI(w)
        if h:
            kw["height"] = PI(h)
        s.shapes.add_picture(str(path), PI(x), PI(y), **kw)

    s = slide("MIA Market Intelligence: one ML system for Miami-area buyers", "Problem & data")
    bullets(s, ["Will a ZIP be a fast market next quarter (median days on market ≤ 75)?",
                "How many days will homes take to sell? Which ZIPs fit buyers like me?",
                "Real Redfin ZIP data: 6,525 windows, 204 ZIPs, Oct 2023–Sep 2026",
                "Time split with 9-month gaps: train 2024 · validate mid-2025 · test Mar–Apr 2026",
                "Synthetic toy inputs (clearly labeled): buyer→ZIP graph, 5×5 tour grid", TEAM], w=12)
    s = slide("Architecture", "Architecture & orchestration 1/2")
    pic(s, ROOT / "docs" / "System_Diagram.png", 1.2, 1.6, h=5.6)
    s = slide("One command runs the DAG; one API serves it", "Architecture & orchestration 2/2")
    bullets(s, ["orchestrate.py --stages all: config + seed → data → augment → classic → neural → sequential → graph → RL",
                "Every stage appends metrics to outputs/run_log.csv and saves models",
                "FastAPI: POST /predict/tabular · /recommend/{id} · /forecast/ts · GET /policy/gridworld",
                "Same calls as a CLI for the live demo; trained on an RTX 5070 Ti, runs on CPU too"], w=12)
    s = slide("Supervised and sequential results", "Results 1/2")
    bullets(s, [f"MLP + temperature: AUC {N['roc_auc']:.3f}, F1 {N['f1_macro']:.3f}, ECE {N['ece']:.3f} (best F1 + calibration)",
                f"Random Forest AUC {C['random_forest']['roc_auc']:.3f}; Logistic Regression {C['logistic_regression']['roc_auc']:.3f}",
                f"Transformer MASE {S['transformer']['mase']:.2f} vs naive {S['naive_last_value']['mase']:.2f}; LSTM {S['lstm']['mase']:.2f}",
                f"Interval coverage {S['transformer']['interval_coverage']:.2f} → {S['transformer']['conformal_coverage']:.2f} with conformal",
                f"Augmentation 10% / 25%: ΔAUC {GEN['0.1']['delta_auc_vs_0']:+.3f} / {GEN['0.25']['delta_auc_vs_0']:+.3f} (did not help)"], w=6.2, size=16)
    pic(s, art / "neural_reliability_diagram.png", 7.0, 1.6, h=2.8)
    pic(s, art / "sequential_forecasts.png", 6.8, 4.5, w=6.2)
    s = slide("Graph and RL results", "Results 2/2")
    bullets(s, [f"Adamic–Adar Hit@5 {G['adamic_adar']['hit_at_k']:.3f}, MAP@5 {G['adamic_adar']['map_at_k']:.3f}, coverage {G['adamic_adar']['coverage']:.2f}",
                f"Popularity baseline Hit@5 {G['popularity']['hit_at_k']:.3f}, coverage {G['popularity']['coverage']:.2f}",
                f"Q-learning reaches the optimal tour (return {RL['optimal_return']:.1f}) at episode {RL['convergence_episode']}",
                "α₀ = 0.1 needs 271–478 episodes; α₀ ≥ 0.5 needs 12–123"], w=5.6, size=16)
    pic(s, art / "graph_hit_at_k.png", 6.3, 1.6, h=2.7)
    pic(s, art / "rl_policy_heatmap.png", 6.3, 4.45, h=2.8)
    pic(s, art / "rl_return_curve.png", 9.2, 4.6, w=3.8)
    s = slide("MLOps and ethics", "MLOps & ethics")
    bullets(s, ["run_log.csv: run id, time, git commit, data + config SHA-256, seed, metric, latency, params (232 rows, 78 runs)",
                "Seeds, YAML configs, pinned requirements, PSI drift check, CI (ruff + 13 pytest tests), 6 model cards",
                "Bias: thin-market ZIPs missing, 2024→2026 drift (PSI up to 0.97), synthetic rows copy old patterns",
                "Privacy: aggregate ZIP data only; synthetic rows and buyers flagged",
                "Fair Housing: no demographics; never 'people like you'. Low-confidence → human review"], w=12, size=17)
    s = slide("Lessons learned and next steps", "Lessons")
    bullets(s, ["Drift mattered more than model choice: retrain often and watch PSI",
                "Honest negatives are results: augmentation and LSTM did not beat simpler options",
                "MC Dropout alone gave over-confident intervals; conformal calibration fixed coverage",
                "Next: monthly retraining job, real (consented) buyer interactions, FEMA flood data for routing"], w=12)
    s = slide("Live demo", "Demo")
    bullets(s, ["python src/integration/orchestrate.py --stages graph,rl",
                "uvicorn src.api.service:app --port 8600  → open /docs",
                "POST /predict/tabular {\"zip\": \"33127\"} · POST /forecast/ts {\"zip\": \"33127\"}",
                "POST /recommend/B0001?k=5 · GET /policy/gridworld"], w=12, size=20)
    prs.save(ROOT / "docs" / "Slides.pptx")
    return len(prs.slides)


if __name__ == "__main__":
    print("report words:", build_report())
    print("slides:", build_slides())
