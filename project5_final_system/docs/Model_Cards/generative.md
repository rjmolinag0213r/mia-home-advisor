# Model Card — Generative augmentation

**Model:** VAE-style latent sampler = probabilistic PCA (a linear-Gaussian VAE), latent dim 6, fitted per class in NumPy. Code: `src/generative/vae_synth.py`.
**Guardrails:** likelihood ("KL-style") filter drops samples less likely than the 1st percentile of real rows; synthetic rows per class ≤ minority-class count; county one-hot snapped to a valid category; every synthetic row flagged `is_synthetic`; synthetic rows never enter validation or test.
**Ablation (MLP, test):** 0% → AUC 0.831, F1 0.753 · 10% (197 rows) → AUC 0.820 (−0.011) · 25% (493 rows) → AUC 0.812 (−0.018), ECE 0.053.
**Finding:** augmentation **did not help** here. The real training set is not tiny, and the 2024 → 2026 shift (PSI up to 0.97) means synthetic copies of 2024 patterns add more of the wrong signal. We keep 0% in production and report the negative result.
**Privacy:** samples come from aggregate ZIP statistics; no person-level data exists to re-identify.
