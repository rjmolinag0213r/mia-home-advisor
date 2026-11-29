# legacy/ — our earlier project parts, copied unchanged

Part 5 must run the work of Parts 1–4 inside the swarm. These files are **byte-for-byte copies** of our
submitted parts; the swarm loads them through `swarm/legacy_parts.py` and never edits them.
`tests/test_legacy_parts.py` checks the hashes below, so any change to a copy fails the tests.

| Part | Copied from | What the swarm uses |
|---|---|---|
| Part 1 — search + CSP (campus delivery planner) | `Module 4/Project Proposal/` (`search.py`, `csp_scheduler.py`, `run_part1.py`, the course's `campus_map_medium.csv` as `campus_map_medium-1.csv`) | `astar` computes every contract-net bid; `backtrack` (MRV) schedules door slots |
| Part 2 — perception | `Module 6/Part 2 Project …/` (`simple_linear.py`, `dataset.py`, `run_part2-1.py`, label CSVs) | `LinearClassifier` (softmax regression) is the Perception Agent's classifier |
| Part 3 — NLP + rules (MIA chatbot) | the MIA app at the repo root (`audit/gates.py`, `advisor/guardrails.py`) | Request Agent rules R1 (prompt injection) and R3 (Fair Housing steering) |
| Part 4 — Bayesian network | `Project Part 4/bayes_net.py` | `BayesNet` (exact inference by enumeration) runs the Risk Agent's flood network |
| Part 4 — minimax | `Project Part 4/adversarial.py` + `outputs/minimax_payoffs.csv` | `Search` (minimax + alpha-beta) picks the Request Agent's defense policy at start-up |
| Part 4 — Q-learning | `Project Part 4/mdp_rl.py` | kept for reference (the Defense Agent uses minimax, as the brief allows) |

| File | SHA-256 |
|---|---|
| part1/campus_map_medium-1.csv | be487fd99bc6936318da286ecb736173d5042399d85ccb6fb2457fae37c6370a |
| part1/campus_map_small.csv | 0f276a18dcf365e08d8a7676fb4e44255f0bfd43241df3049ba4c32f1d35b889 |
| part1/csp_scheduler.py | 10b3c75c9285e751b008df03dda0490ce00ebeae34ad14a29c2914ad2d23a180 |
| part1/run_part1.py | 714693acc1b7b46a447c187bb44b5a453dd367b332151a6160901e567e0d2734 |
| part1/sample_jobs.json | 8d61c2ec796edc8f2bad7f8f48cfb766a36e6ce10f1448f761463cabea15cc06 |
| part1/search.py | 478a93de739f58abc6904efb9002719445a601d7cb042d718fca6a36b25cebb3 |
| part2/confusion_matrix_template.csv | 663cd33a442258054a425df92c8b573083b0e2b686d81998f0bbfac1a719e869 |
| part2/dataset.py | 3a6587317bd7a740d2e41d708caa87d466376155c59dbb5bfae2185c33ec59cc |
| part2/run_part2-1.py | afd50915ce69695091ad7818f1409270229c97d8999cf264563654ea3f82b769 |
| part2/simple_linear.py | 31ec62252bf653797061eaf8d6457b063b0f8113d54aa4c5ca0e7dfd339076a7 |
| part2/vision_labels.csv | 557af7117d6622f2b8ee1c5512617b213319180890d542bba5b084f6c3165a6b |
| part2/vision_split.csv | 4c5c466952a9bbfc3d7c3d983a7bf8b02861c071540fb4f92cafb8affb5fc5bd |
| part4/adversarial.py | 6c9042cd56edc05df08a636961339a7c4f77cc6be4f71b4eed5d601fe4894986 |
| part4/bayes_net.py | 54635d4de0ecd07ac4f1327ba12b88da889b557e618389b8b8049356a789f9df |
| part4/mdp_rl.py | 150d3764869d12eff67ca21fc417cf2e9baf317ff369b14954a5701edc5d67e0 |
| part4/part4_common.py | 0b3974d2d3749fa01ac6dd012657a4ab24b830dcdb78eadb24265a5f16ca0e98 |
| part4/outputs/minimax_payoffs.csv | 65b3f5fb74e56862eb896862abd614be62255d63aae5e0a6c3219abb8126f859 |
| part4/outputs/minimax_results.json | b65a963ddb6aaa7c2203cb5a339575bceff2a96235a7104df9281ef50ef7c3ce |
| part4/outputs/bn_results.json | b9ac08457bc6ae3c80f2f377a90aec456abf636e72314fbc955bd159fb080481 |
