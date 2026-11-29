# Model Card — Graph recommender (buyer → ZIP)

**Model:** link prediction on a bipartite buyer↔ZIP "saved search" graph with Common Neighbors, Jaccard and Adamic–Adar scores, vs. a popularity baseline. Code: `src/graph/gnn_link_pred.py`.
**Data:** **synthetic** — 239 buyers with random budgets/home counties saving 5–10 ZIPs whose real Redfin median price fits the budget (1,736 edges, 179 ZIPs). No real people.
**Evaluation:** hide 20% of each buyer's edges (seed 42), recommend top-5 unseen ZIPs.
**Metrics:** Adamic–Adar Hit@5 0.466, MAP@5 0.252, coverage 0.80 · Jaccard 0.466 / 0.229 · Common Neighbors 0.450 / 0.232 · popularity 0.160 / 0.056 (coverage 0.07). Neighborhood scorers find ~3× more held-out ZIPs and spread recommendations across 80% of ZIPs.
**Ethics:** co-interest recommenders can learn and repeat **steering** patterns (Fair Housing). Mitigations: only price/county drive the synthetic graph; no demographic data; outputs framed as "buyers with similar budgets also saved", never "people like you"; human review before any real deployment.
