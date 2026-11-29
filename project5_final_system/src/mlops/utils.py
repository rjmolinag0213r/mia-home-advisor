"""MLOps helpers: seeds, hashing, git commit, config loading, timing and the append-only run log."""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import random
import statistics
import subprocess
import time
import uuid
from datetime import datetime, timezone

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]          # project5_final_system/
SCHEMA = json.loads((pathlib.Path(__file__).with_name("runlog_schema.json")).read_text(encoding="utf-8"))
FIELDS = [c["name"] for c in SCHEMA["columns"]]
COMPONENTS = set(SCHEMA["components"])


def set_seed(seed: int) -> None:
    """Fix every random source we use (Python, NumPy, PyTorch incl. CUDA)."""
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    except ImportError:
        pass


def sha256_file(path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def sha256_files(paths) -> str:
    h = hashlib.sha256()
    for p in sorted(str(x) for x in paths):
        h.update(pathlib.Path(p).read_bytes())
    return h.hexdigest()


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                       stderr=subprocess.DEVNULL).decode().strip()
    except (OSError, subprocess.CalledProcessError):
        return "nogit"


def load_config(default_path="configs/default.yaml", component: str | None = None) -> tuple[dict, str]:
    """default.yaml merged with configs/<component>.yaml; returns (config, sha256 of both files' bytes)."""
    default_path = ROOT / default_path if not pathlib.Path(default_path).is_absolute() else pathlib.Path(default_path)
    files = [default_path]
    cfg = yaml.safe_load(default_path.read_text(encoding="utf-8")) or {}
    if component:
        comp = default_path.parent / f"{component}.yaml"
        if comp.exists():
            files.append(comp)
            cfg[component] = yaml.safe_load(comp.read_text(encoding="utf-8")) or {}
    return cfg, sha256_files(files)


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = (time.perf_counter() - self.t0) * 1000


def latency_ms(fn, x, runs: int = 100) -> tuple[float, float]:
    """Mean ± std in ms of fn(x) over `runs` calls (after 5 warm-up calls)."""
    for _ in range(5):
        fn(x)
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn(x)
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(times), statistics.pstdev(times)


def new_run_id(component: str) -> str:
    return f"{component}-{uuid.uuid4().hex[:8]}"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_row(runlog, **row) -> dict:
    """Append one schema-checked row to the run log (header written once; never rewrites old rows)."""
    missing = [f for f in FIELDS if f not in row]
    extra = [k for k in row if k not in FIELDS]
    if missing or extra:
        raise ValueError(f"run_log row has missing {missing} / unknown {extra} columns")
    if row["component"] not in COMPONENTS:
        raise ValueError(f"unknown component {row['component']!r}")
    if len(row["params_json"]) >= 256:
        raise ValueError("params_json must stay under 256 characters")
    path = pathlib.Path(runlog)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return row
