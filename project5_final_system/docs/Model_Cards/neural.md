# Model Card — Neural MLP (Project 3)

**Model:** MLP 17→128→64→2, ReLU, dropout 0.2, Adam 1e-3, early stopping on validation AUC (patience 7). Code: `src/neural/train_mlp.py`. Trained on an NVIDIA RTX 5070 Ti (also runs on CPU).
**Intended use:** same fast-market screen as the classic models; the API soft-votes MLP + best classic model.
**Uncertainty & calibration:** MC Dropout (30 passes) gives a per-ZIP std (mean 0.06); temperature scaling on validation (T = 1.01) lowers ECE 0.027 → 0.023 (reliability diagram in `outputs/artifacts/`).
**Metrics (test):** accuracy 0.763, F1-macro 0.753, AUC 0.831, ECE 0.023 — best accuracy, F1 and calibration of all supervised models; RF has a slightly higher AUC (0.835). Latency ≈0.3–0.6 ms (b=1 and b=32).
**Safety:** if |p − 0.5| < 0.15 or the MC std > 0.15 the API returns `needs_human_review: true` (28% of test rows) instead of a confident label.
**Limits:** small data (≈2k rows); results vary a little by seed (seed 42 fixed); not a single-house prediction.
