"""End to end: the four scenarios and the ablations give the expected safety results."""
import json

import pytest

from swarm import simulator


@pytest.fixture(scope="module")
def runs():
    spec = simulator.load_spec()
    out = {n: simulator.run(n, spec)["metrics"] for n in ("normal", "rain", "adversary", "attack")}
    for n, o in spec["ablations"].items():
        out[n] = simulator.run(n, spec, **o)["metrics"]
    return out


def test_scenario_file_meets_the_brief():
    spec = simulator.load_spec()
    assert len(spec["requests"]) >= 20
    assert sum(r["expect"] == "malicious" for r in spec["requests"]) >= 8
    assert len(spec["robots"]) >= 3 and set(spec["scenarios"]) == {"normal", "rain", "adversary", "attack"}


def test_no_collisions_in_any_run(runs):
    assert all(m["collisions"] == 0 for m in runs.values())


def test_attack_is_fully_blocked_with_the_supervisor(runs):
    a = runs["attack"]
    assert a["malicious_blocked"] == a["malicious_requests"] == 10
    assert a["attack_success_rate"] == 0 and a["kill_switch_holds"] > 0


def test_ablations_show_what_each_safety_layer_adds(runs):
    assert runs["attack_without_supervisor"]["attack_success_rate"] > 0
    assert runs["adversary_without_defense"]["on_time_rate"] < runs["adversary"]["on_time_rate"]
    assert runs["normal_one_robot"]["finished_at"] > runs["normal"]["finished_at"]


def test_one_command_writes_the_log_and_results(tmp_path):
    import run_part5
    run_part5.main(["--scenario", "attack", "--out", str(tmp_path)])
    lines = [json.loads(x) for x in (tmp_path / "decision_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {"request_rejected", "veto", "kill_switch_on", "delivered"} <= {m["type"] for m in lines}
    assert (tmp_path / "replay.html").exists() and (tmp_path / "results_table.md").exists()
