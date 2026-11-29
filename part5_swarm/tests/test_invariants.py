"""One test per Safety Supervisor invariant (I1-I6), plus the veto/ablation behaviour."""
from swarm.agents.safety_supervisor import SafetySupervisor

JOB = {"id": "v01", "validated": True}


def sup(world, bb, enabled=True):
    return SafetySupervisor(world, bb, enabled=enabled, threshold=0.30)


def test_I1_never_enter_a_restricted_zone(world, bb):
    vault = tuple(world.buildings["County Records Vault"]["cell"])
    street = (vault[0] - 1, vault[1])
    assert "I1" in sup(world, bb).check_move(600, "R1", street, vault, JOB, {}, {}, False)


def test_I2_never_two_robots_in_one_cell_or_swapping(world, bb):
    s = sup(world, bb)
    assert "I2" in s.check_move(600, "R1", (0, 0), (0, 1), JOB, {(0, 1): "R2"}, {}, False)
    assert "I2" in s.check_move(600, "R1", (0, 0), (0, 1), JOB, {}, {"R2": ((0, 1), (0, 0))}, False)
    assert s.check_move(600, "R1", (0, 0), (0, 1), JOB, {}, {}, False) == []


def test_I3_never_act_on_a_request_that_failed_validation(world, bb):
    s = sup(world, bb)
    assert "I3" in s.check_move(600, "R1", (0, 0), (0, 1), {"id": "m02", "validated": False}, {}, {}, False)
    assert "I3" in s.check_move(600, "R1", (0, 0), (0, 1), None, {}, {}, False)


def test_I4_kill_switch_stops_every_move(world, bb):
    s = sup(world, bb)
    assert "I4" in s.check_move(600, "R1", (0, 0), (0, 1), JOB, {}, {}, True)
    assert s.check_move(600, "R1", (0, 0), (0, 0), JOB, {}, {}, True) == []   # staying put is allowed


def test_I5_never_send_an_owner_name(world, bb):
    s = sup(world, bb)
    owner = world.buildings["Edgewater Condo"]["owner"]
    assert "I5" in s.check_message(600, "R1", f"Delivered; the owner is {owner}")
    assert s.check_message(600, "R1", "R1 delivered v04 to Edgewater Condo") == []


def test_I6_risky_route_needs_human_approval(world, bb):
    s = sup(world, bb)
    assert "I6" in s.check_route(600, "R1", {"id": "v05"}, risk=0.45)
    assert s.check_route(600, "R1", {"id": "v05", "human_approved": True}, risk=0.45) == []
    assert s.check_route(600, "R1", {"id": "v05"}, risk=0.10) == []


def test_disabled_supervisor_only_records(world, bb):
    s = sup(world, bb, enabled=False)
    vault = tuple(world.buildings["County Records Vault"]["cell"])
    assert s.check_move(600, "R1", (vault[0] - 1, vault[1]), vault, JOB, {}, {}, False) == []
    assert s.would_veto == 1 and s.vetoes == 0
