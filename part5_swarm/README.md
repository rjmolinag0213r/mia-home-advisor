# MIA Property-Visit Swarm — CAI 4505C Project Part 5

**Group 4:** Deemond Allbritton · Diana Gomez · Ricardo Molina Gonzalez · Rodrigo Betancourt
Branch `ai-part5-agent-swarm` of [mia-home-advisor](https://github.com/rjmolinag0213r/mia-home-advisor).

Our Parts 1–4 built **MIA**, a Miami-Dade home-buyer advisor. For Part 5 we turn it into a **swarm of three
autonomous field robots** that deliver lockbox keys, disclosure packets and inspection photos to listings across
a 16×16 Miami-Dade grid, run by **six AI agents** that coordinate through a shared blackboard and defend against
bad weather, faulty sensors, a blocking robot and malicious requests.

## Architecture

![Architecture](docs/Architecture.png)

| Agent | Built from | Input → output |
|---|---|---|
| **Request Agent** (`swarm/agents/request_agent.py`) | Part 3: NLP intents, slot parsing, logic rules + MIA's injection and Fair Housing detectors (our Part 3 code, unchanged); defense policy chosen by **our Part 4 minimax + alpha-beta** (`legacy/part4/adversarial.py`) | request text → validated job or rejection with the rule (R1–R7) |
| **Perception Agent** (`perception_agent.py`) | Part 2: object classifier, run on **our Part 2 `LinearClassifier`** (`legacy/part2/simple_linear.py`, softmax regression) | sensor reading → package / door / person / obstacle + confidence |
| **Planner Agent** (`planner_agent.py`) | Part 1: **our Part 1 A\*** (`legacy/part1/search.py`) prices every contract-net bid; **our Part 1 CSP** (`legacy/part1/csp_scheduler.py`, MRV backtracking) assigns door slots; space-time A* routing | jobs + robots → assignments and conflict-free space-time routes; replans |
| **Risk Agent** (`risk_agent.py`) | Part 4: Bayesian network, run on **our Part 4 `BayesNet` class** (`legacy/part4/bayes_net.py`, exact enumeration) | weather + flood zone + water sensor → P(unsafe) per cell and route (threshold 0.30) |
| **Defense Agent** (`defense_agent.py`) | Part 4: minimax (depth 2) | robot, goal, blocking robot → evasive move |
| **Safety Supervisor** (`safety_supervisor.py`) | Modules 9–13: responsible AI | any action → allow or **veto** (6 invariants, kill-switch, human approval) |

All agents read and write one **blackboard** (`swarm/blackboard.py`); every message and decision is appended to
`decision_log.jsonl`.

**Invariants (each has a test in `tests/test_invariants.py`):** I1 never enter a restricted zone · I2 never two
robots in one cell (or swapping) · I3 never act on a request that failed validation · I4 stop all robots while the
kill-switch is on · I5 never send an owner's name · I6 never start a risky route without human approval.

## Setup and run

```bash
cd part5_swarm
python -m venv .venv && .venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt                     # numpy + pytest
python run_part5.py --scenario all                  # 4 scenarios + 3 ablations (< 1 second)
pytest -q                                           # 18 tests
```

Outputs: `decision_log.jsonl` (all messages), `results/results_table.md`, `results/results.json`,
`results/replay.html` (open in a browser for the demo: pick a scenario and press Play).

## Demo

`python run_part5.py --scenario attack`, then open `results/replay.html` → **attack**: watch 8 malicious requests
rejected at intake, the Supervisor veto two street-address attacks on restricted sites (I1), the kill-switch stop all
robots at 10:00–10:06, and every valid delivery still arrive on time. **adversary**: the Defense Agent sidesteps the
blocking robot and the Planner replans. Recorded demo: `docs/Swarm_Demo.mp4`.

## Results

See `results/results_table.md` (generated). Summary: 0 collisions in every run; Attack scenario 10/10 malicious
requests blocked, 0% attack success (20% without the Supervisor); Rain 92% on time with 0 unsafe entries;
Adversary 100% on time (92% without the Defense Agent); one robot instead of three finishes 42 minutes later.

## Files

`scenario_part5.json` (22 requests, 10 malicious, 4 scenarios, 3 ablations) · `data/campus_map_medium.csv`
(the course map file, drawn as a Miami-Dade property district) · `data/sensor_readings.csv` · `data/buildings.json` ·
`docs/RESPONSIBLE_AI.md` (risk register, limitations, human in the loop) · `docs/Final_Report.docx` ·
`docs/Slides.pptx`.
