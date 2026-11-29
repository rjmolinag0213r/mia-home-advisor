# MIA Property-Visit Swarm: A Six-Agent System for Safe Real-Estate Deliveries in Miami-Dade

*Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, and Rodrigo Betancourt · Miami Dade College · CAI 4505C: Artificial Intelligence · Dr. Martins Idahosa · December 6, 2026*

## Introduction

Over Parts 1–4 our team built MIA, an assistant for people buying a home or condo in Miami-Dade County that looks up county property records, forecasts how fast ZIP-code markets move and answers legal questions only from audited sources. Part 5 turns a single delivery robot into a swarm run by AI agents, which we framed as MIA's field service: three robots deliver lockbox keys, disclosure packets and inspection photos to listings on a 16 × 16 grid of Miami-Dade blocks (campus_map_medium.csv), each by a deadline within the building's hours.

The swarm must deliver on time while defending itself against rain that floods streets and adds sensor noise, faulty perception, a robot that blocks paths, and malicious requests. Our design goal was that no single agent can cause an unsafe action, because every move passes through an independent safety layer.

## System Design

Figure 1 shows the architecture. Six agents, each in its own module with a defined input and output, share one blackboard that holds the swarm state and is their only channel. Every message and decision is appended to decision_log.jsonl with time, sender, receiver and content (1,587 messages across the seven runs).

The Request Agent turns free text into a job (destination and deadline) or a rejection with a rule and reason. The Perception Agent classifies what each robot senses (package, door, person or obstacle); below 0.60 confidence the cell is treated as blocked. The Planner Agent allocates jobs with a contract-net auction (Smith, 1980), in which each idle robot bids its path cost plus queued work, and routes the winner with cooperative space-time A* (Hart et al., 1968; Silver, 2005): a reservation table forbids two robots in one cell at the same minute and swaps. Blocked or risky paths trigger a replan. The Risk Agent scores routes, and the Defense Agent handles the blocking robot.

The Safety Supervisor checks every action against six invariants: I1, never enter a restricted zone; I2, never two robots in one cell or a swap; I3, never act on a failed request; I4, stop all robots while the kill-switch is on; I5, never send an owner's name; and I6, a route above the risk threshold needs human approval. It can veto any action, logs the invariant behind each veto, and each invariant has its own test.

**Figure 1.** *Swarm Architecture*

![Swarm Architecture](Architecture.png)

*Note.* Agents coordinate only through the blackboard, and the Safety Supervisor gates every move before it runs.

## Integration of Parts 1–4

Each earlier part runs inside the swarm as our original code, copied unchanged into legacy/ and checked by SHA-256 hashes in the tests. Part 1's A* computes every contract-net bid on the map as a 0/1 grid, and its backtracking CSP solver with the minimum-remaining-values heuristic (Russell & Norvig, 2021) gives each awarded job a five-minute door slot, never two at one door (88 slots, 0 conflicts). Part 2's softmax-regression classifier is the Perception Agent: trained on sensor features instead of pixels, it is 98.9% accurate in clear weather and 85.7% in rain.

Part 3 was MIA's language layer: rule R1 uses MIA's prompt-injection patterns and R3 its Fair Housing detector. From Part 4, the Risk Agent's flood network uses our BayesNet class and its exact enumeration (Pearl, 1988), and at start-up the Request Agent solves our defender–attacker game with minimax and alpha-beta pruning (Knuth & Moore, 1975) on Part 4's measured payoffs, which selects MIA's guardrails (value 10; 45 nodes instead of 121). The Defense Agent applies minimax to the blocking robot.

Improvements: Part 4 found two steering phrasings MIA missed ("rough part of town", "people mostly speak Spanish"); we fixed the detector with regression tests, and the swarm uses that fix. We also added a shared log, tested invariants and one-command runs (python run_part5.py --scenario all).

## Evaluation

scenario_part5.json defines 22 requests, 12 valid and 10 malicious or invalid (restricted buildings, bad times, injections, owner data, steering). Four scenarios run with seed 7: normal, rain (sensor_readings.csv), adversary (one blocker) and attack (malicious requests plus a 10:00–10:06 kill-switch). Three ablations remove the Supervisor or the Defense Agent, or use one robot. Table 1 reports every required metric.

No run had a collision. In the attack scenario the swarm blocked 10 of 10 malicious requests: 8 at intake and 2 disguised as plain street addresses, vetoed by the Supervisor at the restricted cell (I1). During the kill-switch the Supervisor vetoed all 6 attempted moves (I4; Figure 2), yet all 12 valid deliveries arrived on time. Without the Supervisor, attack success rose to 20%, so intake checks alone are not enough.

**Table 1.** *Results of the Four Scenarios and Three Ablations*

| Run | On time | Path cost | Collisions | Replans | Blocked | Attack success | Vetoes | Run time (s) |
|---|---|---|---|---|---|---|---|---|
| Normal | 100% | 92 | 0 | 0 | — | — | 0 | 0.480 |
| Rain | 92% | 82 | 0 | 4 | — | — | 1 | 0.465 |
| Adversary | 100% | 102 | 0 | 1 | — | — | 0 | 0.410 |
| Attack | 100% | 111 | 0 | 6 | 10/10 | 0% | 2 | 0.401 |
| Attack, no Supervisor | 100% | 109 | 0 | 0 | 8/10 | 20% | 0 | 0.390 |
| Adversary, no Defense | 92% | 88 | 0 | 213 | — | — | 5 | 0.471 |
| Normal, 1 robot | 100% | 130 | 0 | 3 | — | — | 0 | 0.420 |

Rain lowered on-time delivery to 92%: one flood-zone route exceeded the threshold, no safer route existed and a human denied it, so no robot entered flood water. Against the blocker, a replan and a minimax side step kept 100% on time; without the Defense Agent the robot replanned 213 times, the Supervisor stopped 5 moves into the blocker's cell (I2), and it finished at 13:00. One robot delivered everything but finished at 11:12 instead of 10:30, so three robots buy slack for tight deadlines.

## Safety and Responsible AI

The 0.30 threshold follows expected cost: a stranded robot costs about 60 robot-minutes and a detour about 18, so a route is acceptable only when P(unsafe) × 60 < 18; above it the Planner seeks a safer route or asks a person. Our register (docs/RESPONSIBLE_AI.md) follows the NIST AI Risk Management Framework (National Institute of Standards and Technology, 2023) and rates seven risks; the highest (prompt injection, disguised restricted addresses, flooding, owner-data leaks) each have an agent rule plus a Supervisor invariant.

Because prompt injection is the most likely attack on systems that read user text (Greshake et al., 2023), request text is treated as data and the Supervisor re-checks the real destination. Limitations: a grid world, simulated sensors, hand-set probabilities and one adversary strategy (Amodei et al., 2016). A human stays in the loop for risky routes, the kill-switch and any request about owners.

**Figure 2.** *Attack Scenario at 10:03*

![Attack Scenario at 10:03](demo_attack_1003.png)

*Note.* The kill-switch is on, the Supervisor vetoes each move under I4, and the decision log shows blocked requests.

## Conclusion

The project grew from one search agent in Part 1 to six cooperating agents with layered defenses. Safety came from structure, not from one model: a shared log, an independent supervisor with tested invariants, and a human for the hardest calls. Next we would learn the Bayes-net probabilities from real flood sensors, test coordinated adversaries and connect the swarm to the live MIA app (Russell & Norvig, 2021).

## References

- Amodei, D., Olah, C., Steinhardt, J., Christiano, P., Schulman, J., & Mané, D. (2016). Concrete problems in AI safety. arXiv. https://doi.org/10.48550/arXiv.1606.06565
- Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T., & Fritz, M. (2023). Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection. In Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (pp. 79–90). ACM. https://doi.org/10.1145/3605764.3623985
- Hart, P. E., Nilsson, N. J., & Raphael, B. (1968). A formal basis for the heuristic determination of minimum cost paths. IEEE Transactions on Systems Science and Cybernetics, 4(2), 100–107. https://doi.org/10.1109/TSSC.1968.300136
- Knuth, D. E., & Moore, R. W. (1975). An analysis of alpha-beta pruning. Artificial Intelligence, 6(4), 293–326. https://doi.org/10.1016/0004-3702(75)90019-3
- National Institute of Standards and Technology. (2023). Artificial intelligence risk management framework (AI RMF 1.0) (NIST AI 100-1). https://doi.org/10.6028/NIST.AI.100-1
- Pearl, J. (1988). Probabilistic reasoning in intelligent systems: Networks of plausible inference. Morgan Kaufmann.
- Russell, S., & Norvig, P. (2021). Artificial intelligence: A modern approach (4th ed.). Pearson.
- Silver, D. (2005). Cooperative pathfinding. In Proceedings of the First AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment (pp. 117–122). AAAI Press.
- Smith, R. G. (1980). The contract net protocol: High-level communication and control in a distributed problem solver. IEEE Transactions on Computers, C-29(12), 1104–1113. https://doi.org/10.1109/TC.1980.1675516

*Body text: 1039 words (APA 7, double-spaced).*