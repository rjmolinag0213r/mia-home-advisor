"""Human review of flagged items (plan v2 §7.7).

    python -m audit.review_cli               # every pending batch
    python -m audit.review_cli --batch <id>  # one batch

Keys: a approve → promote | r reject → quarantine | t edit tags (re-runs Gate 2) → promote | n note | s skip
      A / R approve / reject every remaining item in the batch | q quit. Every decision goes to review_log.jsonl.
"""
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import config
from audit import gates
from storage import db


def pending(root: Path, batch: str | None = None) -> list[Path]:
    return sorted((root / "review_queue").glob(f"{batch}/*.json" if batch else "*/*.json"))


def _log(root: Path, path: Path, decision: str, note: str) -> None:
    entry = {"item": f"{path.parent.name}/{path.name}", "decision": decision, "note": note,
             "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    with (root / "review_log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def apply(path: Path, decision: str, root: Path, note: str = "", tags: str | None = None) -> str:
    """decision: approve | reject | tags. Returns a short status message."""
    item = json.loads(path.read_text(encoding="utf-8"))
    chunk = item["chunk"]
    if decision in ("approve", "tags"):
        if tags is not None:
            chunk["tags"] = tags
            minimal_source = {"chunking": "by_subsection" if chunk["section"] else "by_heading",
                              "numeric": chunk["numeric"], "tier": chunk["tier"]}
            check = gates.gate_schema(chunk, minimal_source, chunk["embed_model"])
            if check.outcome == "FAIL":
                return f"not promoted: Gate 2 {check.rule} {check.evidence}"
        db.promote_chunk(chunk, root)
        db.upsert_stats(item.get("stats", []), root)
        path.unlink()
    elif decision == "reject":
        dest = root / "quarantine" / path.parent.name / path.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), dest)
    _log(root, path, decision, note)
    return f"{decision}d" if decision != "tags" else "tags edited, promoted"


def show(item: dict) -> None:
    chunk = item["chunk"]
    print("=" * 80)
    print(f"{chunk['chunk_id']}  (Tier {chunk['tier']}, {chunk['category']}, as of {chunk['as_of']})")
    for r in item["results"]:
        if r["outcome"] in ("FLAG", "FAIL"):
            print(f"  G{r['gate']} {r['outcome']} {r['rule']}\n    {r['evidence'][:1500]}")
    for s in item.get("stats", []):
        print(f"  stat: {s.get('metric')} {s.get('property_type')} {s.get('period')} = {s.get('value')}")
    print("-" * 80)
    print(chunk["text"][:1200])


def main(argv: list[str]) -> int:
    root = config.DATA_DIR
    batch = argv[argv.index("--batch") + 1] if "--batch" in argv else None
    paths = pending(root, batch)
    if not paths:
        print("Review queue is empty.")
        return 0
    bulk = None
    for path in paths:
        item = json.loads(path.read_text(encoding="utf-8"))
        if bulk:
            print(path.name, apply(path, bulk, root, "bulk decision"))
            continue
        show(item)
        while True:
            key = input("[a]pprove [r]eject [t]ags [n]ote [s]kip | A/R all | [q]uit > ").strip()
            note = ""
            if key == "n":
                note = input("note: ")
                key = input("[a]pprove [r]eject [s]kip > ").strip()
            if key in ("a", "r"):
                print(apply(path, "approve" if key == "a" else "reject", root, note))
            elif key == "t":
                print(apply(path, "tags", root, note, tags=input(f"tags (now '{item['chunk']['tags']}'): ").strip()))
            elif key in ("A", "R"):
                bulk = "approve" if key == "A" else "reject"
                print(apply(path, bulk, root, "bulk decision"))
            elif key == "q":
                return 0
            elif key != "s":
                continue
            break
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
