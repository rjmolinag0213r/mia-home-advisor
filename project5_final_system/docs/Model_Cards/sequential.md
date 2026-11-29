# Model Card — Sequential forecasters (Project 4)

**Models:** LSTM (32 hidden) and encoder-only Transformer (d=32, 4 heads, 2 layers, sinusoidal positions), both reading the last **12 monthly windows** of a ZIP's median days on market and predicting the next **3**. Code: `src/sequential/`.
**Why L=12, H=3:** Redfin data is monthly (34 points per ZIP); 12 months covers one seasonal cycle; 3 months = one quarter. Attention cost is O(L²) = 144 pairs — negligible here; recurrence is O(L) but sequential. At L=12 both run in <1 ms.
**Data:** 178 ZIPs with ≤20% missing months; per-ZIP scaling from training months only; train/validation/test targets never overlap.
**Metrics (last 3 months):** Transformer MAE 15.0 days, MAPE 17.1%, MASE 1.44; LSTM MAE 15.6, MASE 1.55; naive last-value MAE 15.2, MASE 1.47. Only the Transformer beats the naive baseline, and only slightly.
**Intervals:** MC Dropout 80% intervals were too narrow (coverage 0.30–0.48); split-conformal widening on validation errors brings coverage to 0.84–0.87. The API returns the conformal interval.
**Limits:** monthly medians are noisy; 34 months is short; treat forecasts as ranges, not points.
