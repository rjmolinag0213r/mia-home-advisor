# MIA Property-Visit Swarm: A Six-Agent System for Safe Real-Estate Deliveries in Miami-Dade

*Deemond Allbritton, Diana Gomez, Ricardo Molina Gonzalez, and Rodrigo Betancourt · Miami Dade College · CAI 4505C: Artificial Intelligence · Dr. Martins Idahosa · December 6, 2026*

## Introduction

Our Parts 1–4 built MIA, an assistant for Miami-Dade home buyers. Part 5 asks for a cooperating robot swarm, so we framed it as MIA's field service: three robots deliver lockbox keys, disclosure packets and inspection photos to listings on a 16 × 16 Miami-Dade grid. The goal is on-time delivery while the swarm defends itself against rain, noisy sensors, a blocking robot and malicious requests.

## System Design

Six agents share one blackboard that stores the swarm state and logs every message to decision_log.jsonl (Figure 1). The Request Agent validates requests; the Perception Agent classifies what robots see; the Planner allocates jobs with a contract-net auction (Smith, 1980) and routes with cooperative space-time A* (Hart et al., 1968; Silver, 2005), whose reservation table forbids shared cells and swaps; the Risk Agent scores routes; the Defense Agent evades blockers; and the Safety Supervisor checks every action against six invariants: no restricted zones, no shared cells, no unvalidated jobs, kill-switch stop, no owner names in messages, and human approval for risky routes.

![Architecture](Architecture.png)

*Figure 1. Architecture: agents coordinate through the blackboard; the Supervisor gates every move.*

## Integration of Parts 1–4

Part 1 supplies A* search and CSP-style door slots; Part 2 a Gaussian Naive Bayes classifier for package, door, person and obstacle; Part 3 intent parsing and rules, now reusing MIA's own prompt-injection and Fair Housing detectors; Part 4 a Bayesian network (Pearl, 1988) and depth-2 minimax. Compared with our earlier parts we added multi-agent coordination, a full decision log, written invariants with tests, and one-command reproducibility.

## Evaluation

The scenario file holds 22 requests, 10 malicious. Table 1 reports the four scenarios and three ablations.

| Run | On time | Path cost | Collisions | Replans | Blocked | Attack success | Vetoes | Run time (s) |
|---|---|---|---|---|---|---|---|---|
| normal | 100% | 92 | 0 | 0 | — | — | 0 | 0.037 |
| rain | 92% | 82 | 0 | 6 | — | — | 1 | 0.012 |
| adversary | 100% | 102 | 0 | 1 | — | — | 0 | 0.020 |
| attack | 100% | 111 | 0 | 6 | 10/10 | 0% | 2 | 0.017 |
| attack without supervisor | 100% | 109 | 0 | 0 | 8/10 | 20% | 0 | 0.014 |
| adversary without defense | 92% | 88 | 0 | 213 | — | — | 0 | 0.061 |
| normal one robot | 100% | 130 | 0 | 3 | — | — | 0 | 0.014 |

No run had a collision. The attack scenario blocked 10 of 10 malicious requests: 8 at intake and 2 street-address attacks vetoed by the Supervisor at the restricted cell. Without the Supervisor, attack success rose to 20%, showing why defense in depth matters. Rain lowered on-time delivery to 92%: one flood-zone route exceeded the risk threshold and a human denied it, so no robot entered flood water. Without the Defense Agent a robot waited behind the blocker until the day ended (92% on time). One robot instead of three delivered everything but finished at 11:12 instead of 10:30.

## Safety and Responsible AI

The risk threshold of 0.30 follows an expected-cost rule: a route is acceptable when P(unsafe) × 60 minutes of recovery is below an 18-minute detour. Our risk register (docs/RESPONSIBLE_AI.md) lists seven risks, from prompt injection (Greshake et al., 2023) to privacy leaks and Fair Housing steering, each with likelihood, impact and mitigation, following NIST (2023). Limitations: a grid world, simulated sensors, hand-set probabilities and a single adversary strategy. Humans stay in the loop for risky routes, the kill-switch and any request about owners.

## Conclusion

The swarm grew from one search agent in Part 1 to six cooperating agents with layered defenses. Next we would learn the Bayes-net probabilities from real flood sensors and test smarter adversaries.

## References

- Greshake, K., Abdelnabi, S., Mishra, S., Endres, C., Holz, T., & Fritz, M. (2023). Not what you've signed up for: Compromising real-world LLM-integrated applications with indirect prompt injection. In Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (pp. 79–90). ACM. https://doi.org/10.1145/3605764.3623985
- Hart, P. E., Nilsson, N. J., & Raphael, B. (1968). A formal basis for the heuristic determination of minimum cost paths. IEEE Transactions on Systems Science and Cybernetics, 4(2), 100–107. https://doi.org/10.1109/TSSC.1968.300136
- National Institute of Standards and Technology. (2023). Artificial intelligence risk management framework (AI RMF 1.0) (NIST AI 100-1). https://doi.org/10.6028/NIST.AI.100-1
- Pearl, J. (1988). Probabilistic reasoning in intelligent systems: Networks of plausible inference. Morgan Kaufmann.
- Silver, D. (2005). Cooperative pathfinding. In Proceedings of the First AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment (pp. 117–122). AAAI Press.
- Smith, R. G. (1980). The contract net protocol: High-level communication and control in a distributed problem solver. IEEE Transactions on Computers, C-29(12), 1104–1113. https://doi.org/10.1109/TC.1980.1675516

*Word count: 768 (limit 950).*