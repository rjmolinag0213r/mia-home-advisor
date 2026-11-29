# legacy/ — our earlier project parts, copied unchanged

Part 5 must run the work of Parts 1–4 inside the swarm. These files are **byte-for-byte copies** of our
submitted parts; the swarm loads them through `swarm/legacy_parts.py` and never edits them.
`tests/test_legacy_parts.py` checks the hashes below, so any change to a copy fails the tests.

| Part | Copied from | What the swarm uses |
|---|---|---|
| Part 3 — NLP + rules (MIA chatbot) | the MIA app at the repo root (`audit/gates.py`, `advisor/guardrails.py`) | Request Agent rules R1 (prompt injection) and R3 (Fair Housing steering) |
| Part 4 — Bayesian network | `Project Part 4/bayes_net.py` | `BayesNet` (exact inference by enumeration) runs the Risk Agent's flood network |
| Part 4 — minimax | `Project Part 4/adversarial.py` + `outputs/minimax_payoffs.csv` | `Search` (minimax + alpha-beta) picks the Request Agent's defense policy at start-up |
| Part 4 — Q-learning | `Project Part 4/mdp_rl.py` | kept for reference (the Defense Agent uses minimax, as the brief allows) |

| File | SHA-256 |
|---|---|
| part4/adversarial.py | 6c9042cd56edc05df08a636961339a7c4f77cc6be4f71b4eed5d601fe4894986 |
| part4/bayes_net.py | 54635d4de0ecd07ac4f1327ba12b88da889b557e618389b8b8049356a789f9df |
| part4/mdp_rl.py | 150d3764869d12eff67ca21fc417cf2e9baf317ff369b14954a5701edc5d67e0 |
| part4/part4_common.py | 0b3974d2d3749fa01ac6dd012657a4ab24b830dcdb78eadb24265a5f16ca0e98 |
| part4/outputs/minimax_payoffs.csv | 65b3f5fb74e56862eb896862abd614be62255d63aae5e0a6c3219abb8126f859 |
| part4/outputs/minimax_results.json | b65a963ddb6aaa7c2203cb5a339575bceff2a96235a7104df9281ef50ef7c3ce |
| part4/outputs/bn_results.json | b9ac08457bc6ae3c80f2f377a90aec456abf636e72314fbc955bd159fb080481 |
