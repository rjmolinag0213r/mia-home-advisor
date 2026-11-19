"""Golden-set retrieval eval = Gate 7 (plan v2 §10)."""
import json
from pathlib import Path

import config
from audit.gates import GateResult


def load_golden(path: Path = config.GOLDEN_QA) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def section_match(chunk_section: str, expected: str) -> bool:
    """'475.278' matches '475.278(3)(a)' and vice versa; empty on either side = match on source only."""
    if not expected or not chunk_section:
        return True
    return (chunk_section == expected or chunk_section.startswith(expected + "(")
            or expected.startswith(chunk_section + "("))


def matches(chunk: dict, expected_sources: list[list[str]]) -> bool:
    return any(chunk["source_id"] == sid and section_match(chunk.get("section", ""), sec) for sid, sec in expected_sources)


def run_golden(search, golden: list[dict], available_sources: set[str]) -> dict:
    """search(question, intent) → ranked chunks. Skips abstain/stats questions and questions whose sources
    aren't ingested yet. Returns recall@5, tier1_first (legal questions) and a per-question pass map."""
    per_q, legal_hits, legal_n, skipped = {}, 0, 0, []
    for q in golden:
        if q.get("abstain") or q.get("time_sensitive"):
            continue
        if not any(sid in available_sources for sid, _ in q["expected_sources"]):
            skipped.append(q["id"])
            continue
        results = search(q["question"], q.get("intent", ""))[:5]
        per_q[q["id"]] = any(matches(c, q["expected_sources"]) for c in results)
        if q.get("intent") == "legal":
            legal_n += 1
            legal_hits += bool(results) and results[0]["tier"] == 1
    return {"recall5": sum(per_q.values()) / len(per_q) if per_q else 0.0,
            "tier1_first": legal_hits / legal_n if legal_n else 0.0,
            "n": len(per_q), "skipped": skipped, "per_question": per_q}


def gate_eval(metrics: dict, baseline: dict | None) -> GateResult:
    """Blocks only once a baseline exists (bootstrap: ingest, then `run_pipeline.py --eval --set-baseline`)."""
    if not metrics["n"]:
        return GateResult(7, "PASS", "no_questions", "no golden questions cover the ingested sources yet")
    fails = []
    if metrics["recall5"] < config.EVAL_RECALL5_MIN:
        fails.append(f"recall@5 {metrics['recall5']:.2f} < {config.EVAL_RECALL5_MIN}")
    if metrics["tier1_first"] < config.EVAL_TIER1_FIRST_MIN:
        fails.append(f"tier1_first {metrics['tier1_first']:.2f} < {config.EVAL_TIER1_FIRST_MIN}")
    if baseline is None:
        return GateResult(7, "PASS", "no_baseline", "; ".join(fails) or "thresholds met")
    if fails:
        return GateResult(7, "FLAG", "eval_below_threshold", "; ".join(fails))
    newly = [q for q, ok in metrics["per_question"].items() if not ok and baseline.get("per_question", {}).get(q)]
    if len(newly) >= 2:
        return GateResult(7, "PASS", "regression_note", "newly failing: " + ", ".join(newly))
    return GateResult(7)


def load_baseline(root: Path) -> dict | None:
    path = Path(root) / "eval_baseline.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save_baseline(metrics: dict, root: Path) -> None:
    path = Path(root) / "eval_baseline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
