"""Planner Agent (Part 1: search + CSP scheduling).

Job allocation: contract-net auction (Smith, 1980). For each new job, ordered by deadline (earliest first),
the Planner announces it and every robot bids its finish time = (when it becomes free) + (shortest-path
time from where it will be). The lowest bid wins; ties go to the robot with fewer queued jobs. The path time
comes from our Part 1 A* (legacy/part1/search.py, Manhattan heuristic) on the map as a 0/1 grid.

Door slots: our Part 1 CSP solver (legacy/part1/csp_scheduler.py, backtracking with MRV) gives every awarded job
a 5-minute slot at its door between its estimated arrival and its deadline, never two jobs at one door in the
same slot (the same "same resource -> different slot" constraint as Part 1). An unsatisfiable schedule is
reported to the Safety Supervisor as at risk.

Routing: cooperative space-time A* (Silver, 2005). States are (cell, minute); a reservation table holds
every (cell, minute) and every (from, to, minute) edge already claimed by another robot, so routes are
conflict-free by construction: no two robots in one cell at once and no head-on swaps. Constraint
satisfaction for time slots: a destination door is a single cell, so the table also gives each robot its own
door slot. Blocked cells (perceived obstacles) and flood-zone penalties are respected; replanning releases a
robot's future reservations and searches again from where it stands.
"""
from __future__ import annotations

import heapq
import itertools

from swarm.legacy_parts import part1_csp, part1_search
from swarm.world import MOVES

SLOT = 5            # minutes per door slot
UNREACHABLE = 10 ** 6


class PlannerAgent:
    name = "PlannerAgent"

    def __init__(self, world, bb, horizon: int = 90):
        self.world, self.bb, self.horizon = world, bb, horizon
        self.cells: dict = {}       # (cell, t) -> robot id
        self.edges: dict = {}       # (from, to, t) -> robot id
        self._tick = itertools.count()
        self._grids: dict = {}      # goal -> 0/1 grid for Part 1 A*
        self._costs: dict = {}      # (start, goal) -> Part 1 A* path cost
        self.door_slots: dict = {}  # job id -> (door cell, slot index)

    # ---------------------------------------------------------------- Part 1 A* (bids)
    def _grid(self, goal):
        """0 = free, 1 = blocked; restricted doors are blocked except as the goal itself."""
        if goal not in self._grids:
            w = self.world
            self._grids[goal] = [[0 if w.passable((r, c)) and (not w.is_restricted((r, c)) or (r, c) == goal) else 1
                                  for c in range(w.n_cols)] for r in range(w.n_rows)]
        return self._grids[goal]

    def path_cost(self, start, goal) -> int:
        start, goal = tuple(start), tuple(goal)
        if (start, goal) not in self._costs:
            if self._grid(goal)[start[0]][start[1]] and start != goal:     # inside a blocked/restricted cell
                self._costs[(start, goal)] = UNREACHABLE
                return UNREACHABLE
            path, cost = part1_search().astar(self._grid(goal), start, goal)
            self._costs[(start, goal)] = cost if path else UNREACHABLE
        return self._costs[(start, goal)]

    # ---------------------------------------------------------------- Part 1 CSP (door slots)
    def schedule_door_slots(self, t, jobs: list) -> dict:
        jobs = [j for j in jobs if j.get("cell")]
        if not jobs:
            return {}
        taken = {}
        for cell, slot in self.door_slots.values():
            taken.setdefault(cell, set()).add(slot)
        domains = {}
        for j in jobs:
            cell = tuple(j["cell"])
            lo, hi = j["finish_estimate"] // SLOT, j["deadline"] // SLOT
            domains[j["id"]] = [s for s in range(lo, max(lo, hi) + 1) if s not in taken.get(cell, set())]
        same_door = lambda a, b: a != b  # noqa: E731
        constraints = [((a["id"], b["id"]), same_door) for a, b in itertools.combinations(jobs, 2)
                       if tuple(a["cell"]) == tuple(b["cell"])]
        schedule = part1_csp().backtrack({}, domains, constraints) if all(domains.values()) else None
        if schedule is None:
            self.bb.post(t, self.name, "door_slots_at_risk", to="SafetySupervisor", jobs=[j["id"] for j in jobs])
            return {}
        for j in jobs:
            s = schedule[j["id"]]
            self.door_slots[j["id"]] = (tuple(j["cell"]), s)
            self.bb.post(t, self.name, "door_slot", to=j["robot"], job=j["id"], door=list(j["cell"]),
                         slot=f"{s * SLOT // 60:02d}:{s * SLOT % 60:02d}", method="Part 1 CSP (MRV backtracking)")
        return schedule

    # ---------------------------------------------------------------- allocation (contract net)
    def allocate(self, t, jobs: list, robots: dict) -> None:
        for job in sorted(jobs, key=lambda j: j["deadline"]):
            self.bb.post(t, self.name, "call_for_proposals", job=job["id"], dest=job["dest_name"],
                         deadline=job["deadline_hhmm"])
            bids = {}
            for rid, r in robots.items():
                free_at, cell = r.free_at(t)
                goal = job.get("cell")
                d = self.path_cost(cell, goal) if goal else self.path_cost(cell, self.world.hub) + 12
                bids[rid] = (free_at + d, len(r.queue))
                self.bb.post(t, rid, "bid", to=self.name, job=job["id"], finish_estimate=free_at + d)
            winner = min(bids, key=lambda k: bids[k])
            robots[winner].queue.append(job)
            job["robot"], job["finish_estimate"] = winner, bids[winner][0]
            self.bb.post(t, self.name, "award", to=winner, job=job["id"], robot=winner, finish_estimate=bids[winner][0])
        self.schedule_door_slots(t, jobs)

    # ---------------------------------------------------------------- reservations
    def release(self, robot_id: str, from_t: int) -> None:
        self.cells = {k: v for k, v in self.cells.items() if not (v == robot_id and k[1] >= from_t)}
        self.edges = {k: v for k, v in self.edges.items() if not (v == robot_id and k[2] >= from_t)}

    def reserve(self, robot_id: str, path: list, t0: int, hold: int = 2) -> None:
        for i, cell in enumerate(path):
            self.cells[(cell, t0 + i)] = robot_id
            if i + 1 < len(path):
                self.edges[(cell, path[i + 1], t0 + i)] = robot_id
        for k in range(1, hold + 1):                       # dwell at the door
            self.cells[(path[-1], t0 + len(path) - 1 + k)] = robot_id

    def hold_cell(self, robot_id: str, cell, t0: int, minutes: int = 3) -> None:
        for k in range(minutes):
            self.cells[(cell, t0 + k)] = robot_id

    def _free(self, robot_id, a, b, t) -> bool:
        owner = self.cells.get((b, t + 1))
        if owner not in (None, robot_id):
            return False
        swap = self.edges.get((b, a, t))
        return swap in (None, robot_id)

    # ---------------------------------------------------------------- space-time A*
    def plan(self, robot_id, start, goal, t0, blocked=frozenset(), static=frozenset(), avoid_flood=False):
        start, goal = tuple(start), tuple(goal)
        dist = self.world.dist_map(goal)
        if start not in dist:
            return None
        frontier = [(dist[start], 0, next(self._tick), start, t0, None)]
        parents, seen = {}, set()
        while frontier:
            _f, g, _, cell, t, parent = heapq.heappop(frontier)
            if (cell, t) in seen:
                continue
            seen.add((cell, t))
            parents[(cell, t)] = parent
            if cell == goal:
                path, node = [], (cell, t)
                while node:
                    path.append(node[0])
                    node = parents[node]
                return path[::-1]
            if t - t0 >= self.horizon:
                continue
            for dr, dc in MOVES:
                n = (cell[0] + dr, cell[1] + dc)
                if not self.world.passable(n) or n in blocked or n in static:
                    continue
                if self.world.is_restricted(n) and n != goal:
                    continue
                if n not in dist or not self._free(robot_id, cell, n, t):
                    continue
                step = 1 + (12 if avoid_flood and self.world.is_flood_zone(n) else 0)
                heapq.heappush(frontier, (g + step + dist[n], g + step, next(self._tick), n, t + 1, (cell, t)))
        return None
