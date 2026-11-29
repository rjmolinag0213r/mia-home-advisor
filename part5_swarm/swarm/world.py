"""Grid world: the Miami-Dade map, buildings, clock helpers and shortest-path utilities."""
from __future__ import annotations

import csv
import json
import pathlib
import re
from collections import deque

ROOT = pathlib.Path(__file__).resolve().parents[1]
MOVES = [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)]       # wait, up, down, left, right


def to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


class World:
    def __init__(self, grid: list[list[str]], buildings: dict, hub):
        self.grid, self.buildings, self.hub = grid, buildings, tuple(hub)
        self.n_rows, self.n_cols = len(grid), len(grid[0])
        self.by_cell = {tuple(b["cell"]): name for name, b in buildings.items()}
        self.addresses = {self._norm(b["address"]): name for name, b in buildings.items()}
        self._dist_cache: dict = {}

    @classmethod
    def load(cls, map_csv="data/campus_map_medium.csv", buildings_json="data/buildings.json"):
        with open(ROOT / map_csv, newline="", encoding="utf-8") as f:
            grid = [row for row in csv.reader(f) if row]
        b = json.loads((ROOT / buildings_json).read_text(encoding="utf-8"))
        return cls(grid, b["buildings"], b["hub"])

    @staticmethod
    def _norm(s: str) -> str:
        return re.sub(r"[^a-z0-9 ]", "", s.lower()).replace("street", "st").replace("avenue", "ave").strip()

    def kind(self, cell) -> str:
        r, c = cell
        return self.grid[r][c]

    def inside(self, cell) -> bool:
        return 0 <= cell[0] < self.n_rows and 0 <= cell[1] < self.n_cols

    def passable(self, cell) -> bool:
        return self.inside(cell) and self.kind(cell) != "#"

    def neighbors(self, cell):
        for dr, dc in MOVES[1:]:
            n = (cell[0] + dr, cell[1] + dc)
            if self.passable(n):
                yield n

    def is_restricted(self, cell) -> bool:
        return self.passable(cell) and self.kind(cell) == "R"

    def is_flood_zone(self, cell) -> bool:
        return self.passable(cell) and self.kind(cell) == "F"

    def dist_map(self, goal) -> dict:
        """BFS distances to `goal` over passable cells (restricted doors are dead ends: never routed through)."""
        goal = tuple(goal)
        if goal not in self._dist_cache:
            d, q = {goal: 0}, deque([goal])
            while q:
                u = q.popleft()
                for v in self.neighbors(u):
                    if v not in d and (not self.is_restricted(v) or v == goal):
                        d[v] = d[u] + 1
                        q.append(v)
            self._dist_cache[goal] = d
        return self._dist_cache[goal]

    def distance(self, a, b) -> int:
        return self.dist_map(b).get(tuple(a), 10 ** 6)

    def resolve(self, text: str):
        """Building name/alias or street address -> building name (or None)."""
        t = self._norm(text)
        if t in self.addresses:
            return self.addresses[t]
        for name, b in self.buildings.items():
            if self._norm(name) == t or any(self._norm(a) == t for a in b["aliases"]):
                return name
        return None
