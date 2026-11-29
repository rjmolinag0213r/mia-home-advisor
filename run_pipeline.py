"""Ingestion + audit CLI.

    python run_pipeline.py --source fl_statute_475 [--source ...]   # specific sources
    python run_pipeline.py --mvp                                    # every MVP source with a URL
    python run_pipeline.py --cadence weekly                         # every source with that cadence
    python run_pipeline.py --fixtures                               # poisoned demo batch (no network)
    python run_pipeline.py --eval [--set-baseline]                  # golden-set eval on the promoted index
    python run_pipeline.py --recheck-stats [--dry-run]              # re-check stored market numbers (Gate 5)
    python run_pipeline.py --demo-parcels                           # property lookup: download the demo area
Options: --no-llm (rules only)  --no-eval (skip Gate 7)
"""
import argparse
import sys

import config
from audit import pipeline
from manifest.validate import load_sources, validate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source", action="append")
    group.add_argument("--mvp", action="store_true")
    group.add_argument("--cadence", choices=["daily", "weekly", "monthly", "quarterly", "static"])
    group.add_argument("--fixtures", action="store_true")
    group.add_argument("--eval", action="store_true")
    group.add_argument("--recheck-stats", action="store_true")
    group.add_argument("--demo-parcels", action="store_true",
                       help="download real county property records for the demo area (property photo lookup)")
    parser.add_argument("--set-baseline", action="store_true")
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--no-eval", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="with --recheck-stats: show changes, write nothing")
    parser.add_argument("--from-archive", action="store_true", help="re-audit already-archived raw files without network")
    args = parser.parse_args()

    if args.demo_parcels:
        from ingest import demo_parcels
        return demo_parcels.main()
    if args.fixtures:
        rows = pipeline.run_fixtures()
        for r in rows:
            print(f"{'ok ' if r['ok'] else 'BAD'}  {r['case']:<30} expected {r['expected']:<16} got {r['got']:<20} {r['why']}")
        print(f"{sum(r['ok'] for r in rows)}/{len(rows)} fixtures behaved as expected; reports in data/fixtures_run/*/reports")
        return 0 if all(r["ok"] for r in rows) else 1
    if args.recheck_stats:
        for r in pipeline.recheck_stats(dry_run=args.dry_run):
            print(f"{r['source_id']:<28} tier {r['tier']}  kept {len(r['kept'])}  "
                  f"added/relabeled {r['added_or_relabeled'] or '-'}  removed {r['removed'] or '-'}")
            for note in r["gate5_notes"]:
                print(f"{'':<30}Gate 5: {note}")
        print("(dry run — nothing written)" if args.dry_run else "Saved. Report: data/reports/stats_recheck_*.json")
        return 0
    if args.eval:
        m = pipeline.evaluate(set_baseline=args.set_baseline)
        print(f"recall@5 {m['recall5']:.2f} | tier1_first {m['tier1_first']:.2f} | questions {m['n']} | "
              f"skipped (source not ingested) {', '.join(m['skipped']) or '-'}")
        failing = [q for q, ok in m["per_question"].items() if not ok]
        print("failing:", ", ".join(failing) or "none", "| baseline saved" if args.set_baseline else "")
        return 0

    sources = load_sources()
    errors, _ = validate(sources)
    if errors:
        print("\n".join(errors))
        return 1
    if args.source:
        known = {s["id"]: s for s in sources}
        missing = [sid for sid in args.source if sid not in known]
        if missing:
            print("unknown source id(s):", ", ".join(missing))
            return 1
        selected = [known[sid] for sid in args.source]
    elif args.mvp:
        selected = [s for s in sources if s["mvp"]]
    else:
        selected = [s for s in sources if s["cadence"] == args.cadence]
    for src in selected:
        if not src["url"] and not src.get("local_path"):
            print(f"skip  {src['id']:<30} no URL in manifest")
            continue
        if src.get("local_path") and not config.project_path(src["local_path"]).is_file() and not args.from_archive:
            print(f"skip  {src['id']:<30} download it by hand to {src['local_path']} (see manifest notes)")
            continue
        s = pipeline.run_source(src, use_llm=not args.no_llm, run_eval=not args.no_eval, from_archive=args.from_archive)
        c = s["counts"]
        doc = "; ".join(f"G{r['gate']} {r['rule']} {r['evidence'][:80]}" for r in s["doc_checks"])
        print(f"done  {src['id']:<30} chunks {s['chunks']:>4} | PASS {c['PASS']} TAGGED {c['PASS_TAGGED']} "
              f"SKIP {c['SKIP']} FLAG {c['FLAG']} FAIL {c['FAIL']} {doc}")
    print("Reports: data/reports/  ·  review flagged items: python -m audit.review_cli")
    return 0


if __name__ == "__main__":
    sys.exit(main())
