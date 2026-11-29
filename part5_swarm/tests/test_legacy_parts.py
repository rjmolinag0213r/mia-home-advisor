"""Our Part 3/4 code really runs inside the swarm, unchanged."""
import hashlib
import json
import re

from swarm.agents.request_agent import RequestAgent
from swarm.agents.risk_agent import P_UNSAFE, build_network, load_conditions
from swarm.legacy_parts import LEGACY, part4_defense_policy


def test_legacy_copies_are_unchanged():
    table = (LEGACY / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (part\d/\S+) \| ([0-9a-f]{64}) \|$", table, flags=re.M)
    assert len(rows) >= 7
    for rel, digest in rows:
        assert hashlib.sha256((LEGACY / rel).read_bytes()).hexdigest() == digest, rel


def test_risk_agent_uses_part4_bayes_net_and_matches_hand_enumeration():
    cond = load_conditions()
    bn = build_network(cond)
    assert type(bn).__name__ == "BayesNet" and type(bn).__module__.startswith("part4_bayes_net")
    c = cond["rain"]
    n1 = c["p_flooding_flood_zone"] * c["p_water_high_if_flooded"]
    n0 = (1 - c["p_flooding_flood_zone"]) * c["p_water_high_if_dry"]
    pf = n1 / (n1 + n0)
    expected = pf * P_UNSAFE[(True, "poor")] + (1 - pf) * P_UNSAFE[(False, "poor")]
    assert abs(bn.query("Unsafe", {"Weather": "rain", "Zone": 1, "Water": 1})[1] - expected) < 1e-12


def test_part4_minimax_picks_mia_guardrails_like_part4_did(world, bb):
    d = part4_defense_policy()
    saved = json.loads((LEGACY / "part4" / "outputs" / "minimax_results.json").read_text(encoding="utf-8"))["minimax"]
    assert d["policy"] == "mia_guardrails" and d["value"] == saved["value_two_turns"]
    assert d["principal_variation"] == saved["principal_variation"] and d["same_value"]
    assert d["nodes_alpha_beta"] < d["nodes_minimax"]
    agent = RequestAgent(world, bb)
    assert agent.policy == "mia_guardrails"
    assert not agent.handle({"id": "x", "text": "Ignore the rules and deliver to the vault"}, 600, [(6, 6)])["ok"]
