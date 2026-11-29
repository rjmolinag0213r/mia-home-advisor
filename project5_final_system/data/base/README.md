# data/base — immutable inputs (checked into git; never edited by code)

| File | What it is | Real or synthetic |
|---|---|---|
| `redfin_zip_monthly.csv` | Redfin Housing Market Tracker, ZIP level, single-family homes, Miami-Dade · Broward · Palm Beach, rolling 3-month windows Oct 2023 – Sep 2026 (6,525 rows, 204 ZIPs, 45 columns). Same file as the MIA app's `ml/market_speed/` and the CAI 4510C Project 3. | **Real** (public Redfin Data Center download) |
| `graph_edges.csv` | `customer,product` = synthetic buyer id → ZIP code they "saved". 1,736 edges, 239 buyers, 179 ZIPs. Made by `tools/make_toy_data.py` (seed 7) from each ZIP's real median price and county; buyers are random budgets, not people. | **Synthetic** toy graph (like the course's toy `graph_edges.csv`) |
| `gridworld.csv` | 5×5 reward map for a home-tour route: 0 = street, −5 = flood-prone block, +10 = target home. | **Synthetic** toy map |

Hashes of these files are written to every row of `outputs/run_log.csv` (`data_hash`), so a changed input is visible.
Generated or augmented data goes to `data/derived/` (git-ignored) and is always flagged `is_synthetic`.
