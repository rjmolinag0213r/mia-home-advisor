# MIA Market Intelligence — ML Project 5: Final Integrated System

**CAI 4510C Machine Intelligence · Project 5 (Weeks 11–14)** · branch `ml-project5-final-system` of
[mia-home-advisor](https://github.com/rjmolinag0213r/mia-home-advisor)

One system that answers questions a Miami-area home buyer or buy-and-renovate investor has, using real
**Redfin ZIP-level market data** (Miami-Dade, Broward, Palm Beach): *Will this ZIP be a fast market next
quarter? How many days will homes take to sell? Which other ZIPs fit buyers like me? What is the best
route for a home tour that avoids flood-prone blocks?* It integrates Projects 1–4 plus generative, graph,
reinforcement-learning and MLOps components behind one orchestrator and one API.

## Component map

| Rubric item | Folder | What it does here |
|---|---|---|
| 1. Regression / classification (P1–P2) | `src/classic/` | Logistic Regression + Random Forest → P(fast market: median days on market ≤ 75 next quarter); Ridge → future days on market. One `fit/predict/predict_proba` adapter. |
| 2. Neural network (P3) | `src/neural/` | MLP with **MC Dropout** (uncertainty) and **temperature scaling** (calibration); reliability diagram; low-confidence → human review. |
| 3. Sequential / Transformer (P4) | `src/sequential/` | **LSTM** and **Transformer** forecasters of each ZIP's monthly median days on market (12 months in → 3 out), windowing utilities, MAE/MAPE/MASE, MC Dropout + conformal intervals. |
| 4a. Generative | `src/generative/` | VAE-style NumPy latent sampler (probabilistic PCA = linear VAE) → synthetic rows; ablation 0/10/25%; likelihood (KL-style) filter; per-class cap. |
| 4b. Graph | `src/graph/` | Buyer↔ZIP link prediction: Common Neighbors, Jaccard, Adamic–Adar vs. popularity; Hit@5, MAP@5, coverage on 20% masked edges. |
| 5a. RL | `src/rl/` | Tabular Q-learning on a 5×5 home-tour gridworld (γ=0.95, ε-greedy decay, α_t=α₀/(1+t/τ)); policy heatmap, return curve, convergence, ε/α sensitivity. |
| 5b. MLOps | `src/mlops/` | Append-only `outputs/run_log.csv` (schema in `runlog_schema.json`), seeds, SHA-256 data/config hashes, git commit, latency, PSI drift check. |
| API | `src/api/service.py` | FastAPI: `POST /predict/tabular`, `POST /recommend/{customer_id}`, `POST /forecast/ts`, `GET /policy/gridworld` (+ same calls as a CLI). |
| Orchestration | `src/integration/orchestrate.py` | The DAG: config + seed → data → augment → classic → neural → sequential → graph → RL → run log → `docs/results_tables.md`. |

All targets: **Items 1–5 (both 4a + 4b, both 5a + 5b)**, plus model cards, a drift check, a CI workflow
(`.github/workflows/ml-project5-ci.yml` at the repo root: ruff + pytest on every push) and a smoke integration test.

## Quickstart (fresh virtual environment)

```bash
cd project5_final_system
python -m venv .venv && .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu   # or /whl/cu130 for an NVIDIA GPU
pip install -r requirements.txt
python src/integration/orchestrate.py --stages all       # about 1.5 min on a CPU (measured in a fresh clone); faster on a GPU
pytest -q                                                 # 13 tests (incl. the end-to-end smoke test)
```

Stage subsets, as in the brief:

```bash
python src/integration/orchestrate.py --stages classic,neural --config configs/default.yaml
python src/integration/orchestrate.py --stages generative,neural,sequential
python src/integration/orchestrate.py --stages graph,rl
```

Live demo (API):

```bash
uvicorn src.api.service:app --port 8600                  # then open http://127.0.0.1:8600/docs
python src/api/service.py predict --zip 33127            # same calls from the command line
python src/api/service.py forecast --zip 33127
python src/api/service.py recommend --customer B0001 --k 5
python src/api/service.py policy
```

## Outputs

- `outputs/run_log.csv` — every metric of every run (≥ 10 runs across all six components).
- `outputs/artifacts/` — reliability diagram, confusion matrix, forecasts with intervals, residuals, graph Hit@K bars, RL policy heatmap and return curve.
- `docs/results_tables.md` — comparison tables (generated); `docs/Model_Cards/` — one card per component;
  `docs/System_Diagram.png`; `docs/Final_Report.docx` (12 pages, rubric outline; also `Final_Report.md`); `docs/Slides.pptx`.

## Reproducibility

Seed 42 everywhere (Python, NumPy, PyTorch, cuDNN deterministic); all settings in `configs/*.yaml`; pinned
`requirements.txt`; inputs in `data/base/` are immutable and hashed into every run-log row; derived data
and model weights are git-ignored and rebuilt by the orchestrator.
