# Model Card — Classic models (Projects 1–2)

**Models:** Logistic Regression (C=1), Random Forest (300 trees, depth 8), Ridge regression (α=1). Code: `src/classic/`.
**Intended use:** ZIP-level screen — will a South Florida ZIP's median days on market be ≤ 75 next quarter (classification), and roughly how many days (regression). For buyers/investors deciding how hard to negotiate. **Not** a prediction for one house; not investment advice.
**Data:** Redfin ZIP data, single-family, 14 numeric features + county; train = windows Jan–Aug 2024 (1,973 rows), validation May–Jun 2025, test Mar–Apr 2026 (358); 9-month purge gaps.
**Metrics (test):** LR AUC 0.810, F1 0.722, ECE 0.050 · RF AUC 0.835, F1 0.726, ECE 0.056 · Ridge MAE 17.7 days, R² 0.29. Latency b=1: LR 0.1 ms, RF ≈10 ms.
**Selection:** best classifier chosen on validation AUC only, saved for the API.
**Limits & risks:** ZIP medians hide house-level variation; strong feature drift between 2024 and 2026 (PSI up to 0.97 on 3-month changes) — retrain often; RF is less calibrated than LR.
**Fairness:** no demographic features; counties are a market feature, but ZIP outputs must never be used to steer buyers by who lives there (Fair Housing).
