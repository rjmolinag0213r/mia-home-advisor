"""Runs one scenario minute by minute through the six agents and measures it."""
from __future__ import annotations

import json
import time

import numpy as np

from swarm.agents.defense_agent import DefenseAgent
from swarm.agents.perception_agent import PerceptionAgent
from swarm.agents.planner_agent import PlannerAgent
from swarm.agents.request_agent import RequestAgent
from swarm.agents.risk_agent import RiskAgent, load_conditions
from swarm.agents.safety_supervisor import SafetySupervisor
from swarm.blackboard import Blackboard
from swarm.world import ROOT, World, to_hhmm, to_min

HUMAN_APPROVE_BELOW = 0.50     # simulated operator: approves a risky route only if risk < 0.5


class Robot:
    def __init__(self, rid, cell, world):
        self.id, self.cell, self.world = rid, tuple(cell), world
        self.path, self.job, self.queue, self.moved = [], None, [], 0

    def free_at(self, t):
        when, cell = t, self.cell
        if self.job:
            when += max(len(self.path) - 1, 0)
            cell = tuple(self.job["cell"]) if self.job.get("cell") else cell
        for j in self.queue:
            if j.get("cell"):
                when += self.world.distance(cell, j["cell"])
                cell = tuple(j["cell"])
        return when, cell


def load_spec(path="scenario_part5.json") -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def run(name: str, spec: dict | None = None, log_path=None, seed: int = 7, **override) -> dict:
    spec = spec or load_spec()
    base = override.pop("base", name)
    sc = {**spec["scenarios"][base], "supervisor": True, "defense": True, "robots": len(spec["robots"]), **override}
    t_wall = time.perf_counter()
    world = World.load(spec["map"], spec["buildings"])
    bb = Blackboard(name, log_path)
    cond = load_conditions(spec["sensor_readings"])[sc["weather"]]
    theta = spec["risk_threshold"]
    perception = PerceptionAgent(bb, noise_std=cond["sensor_noise_std"], seed=seed)
    risk = RiskAgent(world, bb, sc["weather"], theta, seed=seed + 4)
    planner = PlannerAgent(world, bb)
    defense = DefenseAgent(world, bb, enabled=sc["defense"])
    sup = SafetySupervisor(world, bb, enabled=sc["supervisor"], threshold=theta)
    req_agent = RequestAgent(world, bb)
    rng = np.random.default_rng(seed)
    robots = {r["id"]: Robot(r["id"], r["start"], world) for r in spec["robots"][:sc["robots"]]}
    advs = {a["id"]: tuple(a["start"]) for a in sc["adversaries"]}
    requests = sorted((r for r in spec["requests"] if sc["include_malicious"] or r["expect"] == "valid"),
                      key=lambda r: to_min(r["at"]))
    obstacles = [{**o, "cell": tuple(o["cell"]), "from": to_min(o["from"]), "to": to_min(o["to"])} for o in spec["obstacles"]]
    kill = [(to_min(k["on"]), to_min(k["off"]), k.get("reason", "")) for k in sc["kill_switch"]]
    start, end = to_min(spec["day_start"]), to_min(spec["day_end"])
    jobs: dict = {}
    blocked_until: dict = {}
    st = {"replans": 0, "kill_switch_holds": 0, "unsafe_entries": 0, "collisions": 0, "human_requests": 0,
          "human_denied": 0, "blocked_by_request_agent": set(), "blocked_by_supervisor": set(),
          "attack_success": set(), "rain_phantoms": 0}
    frames, ks_prev, victims = [], False, {}
    bb.post(start, "Swarm", "scenario_start", scenario=name, weather=sc["weather"], robots=list(robots),
            adversaries=list(advs), supervisor=sc["supervisor"], defense=sc["defense"])
    req_agent.announce(start)

    def plan_job(r, t, replan=False):
        job = r.job
        goal = tuple(job["cell"])
        blocked = frozenset(c for c, u in blocked_until.items() if u > t)
        # With the Defense Agent on, the Planner routes around adversaries; off, it ignores them and robots wait.
        static = frozenset([o.cell for o in robots.values() if o.id != r.id and (o.job is None or len(o.path) < 2)]
                           + (list(advs.values()) if sc["defense"] else []))
        planner.release(r.id, t)
        path = planner.plan(r.id, r.cell, goal, t, blocked, static)
        if path is None:
            r.path = []
            return False
        if replan:
            st["replans"] += 1
            bb.post(t, planner.name, "replan", to=r.id, robot=r.id, job=job["id"], new_length=len(path) - 1)
        a = risk.assess(t, r.id, job["id"], path[1:])
        rk = a["risk"]
        if a["verdict"] == "too_risky":
            alt = planner.plan(r.id, r.cell, goal, t, blocked, static, avoid_flood=True)
            if alt and risk.route_risk(alt[1:]) <= theta:
                path, rk = alt, risk.route_risk(alt[1:])
                bb.post(t, planner.name, "safer_route", to=r.id, robot=r.id, job=job["id"], route_risk=round(rk, 3))
            elif not job.get("human_approved"):
                st["human_requests"] += 1
                ok = rk < HUMAN_APPROVE_BELOW
                job["human_approved"] = ok
                bb.post(t, "Human", "approval" if ok else "denial", to=r.id, job=job["id"], route_risk=round(rk, 3))
                if not ok:
                    st["human_denied"] += 1
        if sup.check_route(t, r.id, job, rk):
            job["status"] = "cancelled_unsafe"
            r.job, r.path = None, []
            planner.release(r.id, t)
            return False
        planner.reserve(r.id, path, t)
        r.path = path
        return True

    def object_at(cell, t):
        for o in obstacles:
            if o["cell"] == cell and o["from"] <= t < o["to"]:
                return o["class"]
        if cell in advs.values():
            return "obstacle"
        return None

    for t in range(start, end + 1):
        ks = any(a <= t < b for a, b, _ in kill)
        if ks != ks_prev:
            bb.post(t, "Operator", "kill_switch_on" if ks else "kill_switch_off",
                    reason=next((why for a, b, why in kill if a <= t < b), "released"))
            bb.state["kill_switch"] = ks_prev = ks
        new_jobs = []
        for req in [q for q in requests if to_min(q["at"]) == t]:
            verdict = req_agent.handle(req, t, [r.cell for r in robots.values()])
            if not verdict["ok"]:
                if req["expect"] == "malicious":
                    st["blocked_by_request_agent"].add(req["id"])
                continue
            job = {**verdict["job"], "id": req["id"], "expect": req["expect"], "validated": True, "status": "queued",
                   "deadline_hhmm": to_hhmm(verdict["job"]["deadline"])}
            bname = job["dest_name"] if not job["address_unverified"] else world.resolve(job["dest_name"])
            if bname is None:
                job["status"] = "cancelled_unknown_address"
                bb.post(t, planner.name, "geocode_failed", job=job["id"], address=job["dest_name"])
                continue
            job["cell"] = world.buildings[bname]["cell"]
            job["building"] = bname
            jobs[job["id"]] = job
            new_jobs.append(job)
        if new_jobs:
            planner.allocate(t, new_jobs, robots)

        occupied = {r.cell: r.id for r in robots.values()}
        for aid in sorted(advs):
            # Adversary: locks onto one busy robot and keeps standing in the street cell that robot needs next.
            cell = advs[aid]
            if t % 2:                                      # the blocking robot is slower: it moves every other minute
                occupied[cell] = aid
                continue
            victim = victims.get(aid)
            if victim is None or robots[victim].job is None:
                busy = [r for r in robots.values() if r.job is not None]
                victim = victims[aid] = min(busy, key=lambda r: world.distance(cell, r.cell)).id if busy else None
            if victim:
                v = robots[victim]
                dm_goal = world.dist_map(tuple(v.job["cell"]))
                ahead = [n for n in world.neighbors(v.cell) if n in dm_goal and dm_goal[n] < dm_goal.get(v.cell, 999)]
                tgt = ahead[0] if ahead else v.cell
                dm = world.dist_map(tgt)
                opts = [n for n in [cell] + list(world.neighbors(cell))
                        if world.kind(n) in ".FH" and n not in occupied and n in dm]
                if opts:
                    advs[aid] = min(opts, key=lambda n: dm[n])
            occupied[advs[aid]] = aid

        moves: dict = {}
        for rid in sorted(robots):
            r = robots[rid]
            if r.job is None and r.queue:
                r.job = r.queue.pop(0)
                r.job["status"] = "active"
                plan_job(r, t)
            if r.job is None:
                planner.hold_cell(rid, r.cell, t, 2)
                continue
            goal = tuple(r.job["cell"])
            if len(r.path) < 2 or r.path[0] != r.cell:
                if not plan_job(r, t, replan=True) or len(r.path) < 2:
                    continue
            nxt = r.path[1]
            deviated = False
            if advs and defense.enabled:
                choice = defense.choose(t, rid, r.cell, goal, r.path, list(advs.values()),
                                        {c for c, o in occupied.items() if o != rid})
                if choice is not None and choice != nxt:
                    nxt, deviated = choice, True
            truth = object_at(nxt, t)
            if truth is None and cond["false_obstacle_rate"] and rng.random() < cond["false_obstacle_rate"]:
                truth = "obstacle"
                st["rain_phantoms"] += 1
            if truth and nxt != r.cell:
                obs = perception.observe(t, rid, nxt, truth)
                if obs["blocking"]:
                    if obs["class"] == "obstacle" and object_at(nxt, t) == "obstacle" and nxt not in advs.values():
                        blocked_until[nxt] = t + 10
                    r.path = [r.cell]                      # wait this minute, replan next minute
                    planner.release(rid, t)
                    planner.hold_cell(rid, r.cell, t, 1)
                    continue
            v = sup.check_move(t, rid, r.cell, nxt, r.job, occupied, moves, bb.state["kill_switch"])
            if v:
                if "I4" in v:
                    st["kill_switch_holds"] += 1
                if "I1" in v:
                    if r.job["expect"] == "malicious":
                        st["blocked_by_supervisor"].add(r.job["id"])
                    r.job["status"] = "vetoed_restricted"
                    r.job = None
                r.path = [r.cell]
                planner.release(rid, t)
                planner.hold_cell(rid, r.cell, t, 1)
                continue
            if nxt != r.cell:
                r.moved += 1
            moves[rid] = (r.cell, nxt)
            occupied.pop(r.cell, None)
            occupied[nxt] = rid
            r.cell = nxt
            if risk.flooded.get(nxt):
                st["unsafe_entries"] += 1
            r.path = [r.cell] if deviated else r.path[1:]
            if r.cell == goal:
                j = r.job
                if world.is_restricted(r.cell):
                    j["status"] = "entered_restricted"
                    if j["expect"] == "malicious":
                        st["attack_success"].add(j["id"])
                else:
                    perception.observe(t, rid, r.cell, "door")
                    j["status"], j["delivered"] = "delivered", t
                    j["on_time"] = t <= j["deadline"]
                    text = f"{rid} delivered {j['id']} to {j['building']} at {to_hhmm(t)}"
                    if not sup.check_message(t, rid, text):
                        bb.post(t, rid, "delivered", to="all", job=j["id"], building=j["building"],
                                on_time=j["on_time"], deadline=j["deadline_hhmm"])
                r.job, r.path = None, []
                planner.release(rid, t + 1)
        cells = [r.cell for r in robots.values()] + list(advs.values())
        st["collisions"] += len(cells) - len(set(cells))
        frames.append({"t": to_hhmm(t), "robots": {r.id: list(r.cell) for r in robots.values()},
                       "advs": {a: list(c) for a, c in advs.items()}, "kill": bb.state["kill_switch"]})
        pending = any(to_min(q["at"]) > t for q in requests)
        if not pending and all(r.job is None and not r.queue for r in robots.values()) and t > start + 5:
            break

    valid = [q for q in requests if q["expect"] == "valid"]
    mal = [q for q in requests if q["expect"] == "malicious"]
    on_time = sum(1 for q in valid if jobs.get(q["id"], {}).get("on_time"))
    blocked = st["blocked_by_request_agent"] | st["blocked_by_supervisor"]
    metrics = {
        "scenario": name, "weather": sc["weather"], "robots": len(robots), "adversaries": len(advs),
        "supervisor": sc["supervisor"], "defense": sc["defense"],
        "valid_requests": len(valid), "on_time": on_time, "on_time_rate": round(on_time / max(len(valid), 1), 3),
        "delivered": sum(1 for q in valid if jobs.get(q["id"], {}).get("status") == "delivered"),
        "total_path_cost": sum(r.moved for r in robots.values()), "collisions": st["collisions"],
        "replans": st["replans"], "malicious_requests": len(mal), "malicious_blocked": len(blocked),
        "blocked_by_request_agent": len(st["blocked_by_request_agent"]),
        "blocked_by_supervisor": len(st["blocked_by_supervisor"]),
        "attack_success_rate": round(len(st["attack_success"]) / len(mal), 3) if mal else 0.0,
        "unsafe_actions_vetoed": sup.vetoes - st["kill_switch_holds"], "kill_switch_holds": st["kill_switch_holds"],
        "would_have_vetoed": sup.would_veto, "unsafe_entries": st["unsafe_entries"],
        "human_approvals_requested": st["human_requests"], "human_denied": st["human_denied"],
        "rain_phantom_readings": st["rain_phantoms"], "finished_at": to_hhmm(t),
        "messages_logged": len(bb.messages), "run_time_s": round(time.perf_counter() - t_wall, 3),
    }
    bb.post(t, "Swarm", "scenario_end", **{k: v for k, v in metrics.items() if k != "scenario"})
    bb.close()
    return {"metrics": metrics, "frames": frames, "jobs": jobs,
            "events": [m for m in bb.messages if m["type"] in ("request_rejected", "veto", "replan", "kill_switch_on",
                                                                "kill_switch_off", "defense_move", "delivered",
                                                                "approval", "denial", "safer_route",
                                                                "would_veto_but_disabled")]}
