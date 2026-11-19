"""Deterministic audit pipeline (plan v2 §7): the only code that promotes, flags or quarantines.

run_source()   fetch one manifest source → audit_batch()
audit_batch()  chunk → gates 1–7 → decide() → promote / review_queue / quarantine → report
run_fixtures() replay audit/fixtures/poisoned.json (tests + demo)
evaluate()     golden-set eval on the promoted index (optionally save the Gate 7 baseline)
"""
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import config
import llm
from advisor.retrieval import search_knowledge
from audit import gates, golden, llm_assist
from ingest import chunk_tag, embed, fetch
from manifest.validate import load_sources
from storage import db
from storage import index as hybrid

GEO = {"miami-dade": "miami_dade", "national": "us", "florida": "florida"}
CONTENT_TYPES = {"pdf": "application/pdf", "html": "text/html", "rss": "application/rss+xml", "js": "text/plain"}
FIXTURE_NOW = "2026-10-24T03:00:00Z"


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _stat_key(stat: dict) -> tuple:
    return stat.get("geo"), stat.get("property_type"), stat.get("metric")


def _previous_record(source_id: str, root: Path) -> dict | None:
    log = root / "archive" / source_id / "fetch_log.jsonl"
    if not log.exists():
        return None
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    return json.loads(lines[-1]) if lines else None


def _matches(chunk, source, same_hash, vectors, prod, sources) -> list[dict]:
    """Promoted chunks from other sources that duplicate this one (exact hash or cosine ≥ threshold)."""
    found = {o["chunk_id"]: (1.0, o) for o in same_hash.get(chunk["text_hash"], []) if o["source_id"] != source["id"]}
    if prod is not None and chunk["text_hash"] in vectors:
        for score, other in prod.similar(vectors[chunk["text_hash"]]):
            if score >= config.NEAR_DUP_COSINE and other["source_id"] != source["id"]:
                found.setdefault(other["chunk_id"], (score, other))
    return [{"chunk_id": cid, "source_id": o["source_id"], "tier": o["tier"], "text_hash": o["text_hash"],
             "score": score, "canonical": sources.get(o["source_id"], {}).get("canonical", True)}
            for cid, (score, o) in found.items()]


def audit_batch(source: dict, record: dict, full_text: str, units: list[dict], *, root=None, now: datetime | None = None,
                use_llm: bool = True, run_eval: bool = True, classify=None, extract=None,
                sources: dict | None = None) -> tuple[dict, list[dict]]:
    """Run every gate on one source batch and act on each chunk's outcome. Returns (summary, items)."""
    root = Path(root or config.DATA_DIR)
    now = now or datetime.now(timezone.utc)
    use_llm = use_llm and llm.available()
    classify = classify or (llm_assist.classify_fair_housing if use_llm else None)
    extract = extract or (lambda text, geo, period: llm_assist.extract_stats(text, geo, period, use_llm))
    sources = sources or {s["id"]: s for s in load_sources()}
    batch_id = f"{source['id']}__{now:%Y%m%d-%H%M%S}"
    model = config.EMBED_MODEL

    chunks = chunk_tag.make_chunks(source, units, record, full_text, model)
    staging = root / "staging" / batch_id / "chunks.jsonl"
    staging.parent.mkdir(parents=True, exist_ok=True)
    staging.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8")

    doc = [gates.gate_fetch(record, source, _previous_record(source["id"], root))]
    if source["type"] == "rss":
        doc.append(gates.gate_feed([u.get("as_of", "") for u in units], now.date()))
    prev = {c["chunk_id"]: c for c in db.latest_chunks(root, source["id"])}
    same_hash = db.chunks_by_hash([c["text_hash"] for c in chunks], root)
    vectors = embed.embed_chunks(chunks, root)
    prod = hybrid.load(root) if vectors else None
    tier1_ref = db.tier1_stats(root) if source["numeric"] and source["tier"] != 1 else None

    items, stats_seen, changed = [], 0, 0
    for c in chunks:
        results = list(doc)
        results.append(gates.gate_schema(c, source, model))
        r3 = gates.gate_freshness(c, source, prev.get(c["chunk_id"]), now.date())
        if r3.rule == "tier1_changed" and use_llm:
            r3.evidence = f"SUMMARY: {llm_assist.summarize_diff(r3.evidence)}\n{r3.evidence}"
        results.append(r3)
        results.append(gates.gate_dedup(c, source, _matches(c, source, same_hash, vectors, prod, sources)))
        accepted = []
        if source["numeric"] and r3.outcome != "SKIP":
            changed += 1
            found = extract(c["text"], GEO.get(source["geo"], source["geo"]), c["as_of"])
            stats_seen += len(found)
            previous = {_stat_key(s): db.previous_value(source["id"], *_stat_key(s), str(s.get("period", "")), root)
                        for s in found}
            r5, accepted = gates.gate_numeric(source, found, c["text"], previous, tier1=tier1_ref)
            results.append(r5)
        r6, c["text"] = gates.gate_compliance(c, source, classify)
        results.append(r6)
        outcome, tags = gates.decide(results)
        c["tags"] = ",".join(tags)
        items.append({"chunk": c, "outcome": outcome, "results": [r.as_dict() for r in results],
                      "stats": [s | {"source_id": source["id"], "tier": source["tier"], "as_of": c["as_of"],
                                     "chunk_id": c["chunk_id"]} for s in accepted]})

    if source["numeric"] and changed and stats_seen == 0:
        no_stats = gates.GateResult(5, "FAIL", "no_stats", "no stats extracted from a numeric source").as_dict()
        for it in items:
            if it["outcome"] != "SKIP":
                it["outcome"] = "FAIL"
                it["results"].append(no_stats)

    eval_info = None
    passing = [it["chunk"] for it in items if it["outcome"] in ("PASS", "PASS_TAGGED")]
    if run_eval and source["type"] != "rss" and passing and config.GOLDEN_QA.exists():
        temp = hybrid.load(root, extra=passing)
        metrics = golden.run_golden(lambda q, intent: search_knowledge(q, intent, index=temp),
                                    golden.load_golden(), {c["source_id"] for c in temp.chunks})
        r7 = golden.gate_eval(metrics, golden.load_baseline(root))
        eval_info = {"metrics": {k: v for k, v in metrics.items() if k != "per_question"}, "result": r7.as_dict()}
        if r7.outcome == "FLAG":
            for it in items:
                if it["outcome"] in ("PASS", "PASS_TAGGED"):
                    it["outcome"] = "FLAG"
                    it["results"].append(r7.as_dict())

    for it in items:
        c, outcome = it["chunk"], it["outcome"]
        if outcome in ("PASS", "PASS_TAGGED"):
            db.promote_chunk(c, root)
            db.upsert_stats(it["stats"], root)
        elif outcome == "SKIP":
            db.touch_verified(c["chunk_id"], c["fetched_at"], root)
        else:
            folder = "review_queue" if outcome == "FLAG" else "quarantine"
            _write_json(root / folder / batch_id / f"{_safe(c['chunk_id'])}.json", it | {"batch_id": batch_id})

    counts = Counter(it["outcome"] for it in items)
    summary = {
        "batch_id": batch_id, "source_id": source["id"], "tier": source["tier"], "chunks": len(items),
        "counts": {k: counts.get(k, 0) for k in gates.ORDER},
        "flag_rate": round(counts["FLAG"] / len(items), 3) if items else 0.0,
        "flag_storm": counts["FLAG"] >= config.FLAG_STORM_MIN and counts["FLAG"] / len(items) > config.FLAG_STORM_RATIO,
        "doc_checks": [r.as_dict() for r in doc if r.outcome != "PASS"],
        "issues": [{"chunk_id": it["chunk"]["chunk_id"], "outcome": it["outcome"],
                    "rules": [f"G{r['gate']} {r['rule']}" for r in it["results"] if r["outcome"] in ("FLAG", "FAIL")]}
                   for it in items if it["outcome"] in ("FLAG", "FAIL")],
        "tags": dict(Counter(t for it in items for t in it["chunk"]["tags"].split(",") if t)),
        "stats_stored": sum(len(it["stats"]) for it in items if it["outcome"] in ("PASS", "PASS_TAGGED")),
        "eval": eval_info,
    }
    summary["narrative"] = llm_assist.narrate_report(summary, use_llm=use_llm)
    write_report(summary, root)
    return summary, items


def write_report(summary: dict, root: Path) -> Path:
    c = summary["counts"]
    lines = [f"# Audit – batch {summary['batch_id']}", "",
             f"Source: {summary['source_id']} (Tier {summary['tier']}) | Chunks: {summary['chunks']} | "
             + " | ".join(f"{k} {c[k]}" for k in gates.ORDER) + f" | flag rate {summary['flag_rate']:.1%}"]
    if summary.get("narrative"):
        lines += ["", "## Executive Summary", summary["narrative"]]
    if summary["flag_storm"]:
        lines += ["", "**Flag storm:** over 20% of this batch is flagged. Check whether the source changed format "
                      "or a rule is wrong before reviewing items one by one (review CLI: A / R = all)."]
    if summary["doc_checks"]:
        lines += ["", "## Document checks"]
        lines += [f"- G{r['gate']} {r['outcome']} {r['rule']}: {r['evidence'][:300]}" for r in summary["doc_checks"]]
    if summary["issues"]:
        lines += ["", "## Flagged / failed chunks"]
        lines += [f"- {i['outcome']} `{i['chunk_id']}`: {', '.join(i['rules'])}" for i in summary["issues"][:50]]
        if len(summary["issues"]) > 50:
            lines.append(f"- … {len(summary['issues']) - 50} more (see the .json report)")
    lines += ["", "## Tags", "- " + (" | ".join(f"{k} {v}" for k, v in summary["tags"].items()) or "none"),
              "", "## Stats", f"- stored: {summary['stats_stored']}"]
    if summary["eval"]:
        m, r = summary["eval"]["metrics"], summary["eval"]["result"]
        lines += ["", "## Eval", f"recall@5 {m['recall5']:.2f} | tier1_first {m['tier1_first']:.2f} | "
                                 f"questions {m['n']} | {r['outcome']} {r['rule']} {r['evidence']}".rstrip()]
    path = root / "reports" / f"audit_{summary['batch_id']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _write_json(path.with_suffix(".json"), summary)
    return path


def run_source(source: dict, *, root=None, use_llm: bool = True, run_eval: bool = True,
               from_archive: bool = False) -> dict:
    root = Path(root or config.DATA_DIR)
    prev = _previous_record(source["id"], root)
    prev_etag = (prev or {}).get("etag", "")
    record, full_text, units = fetch.fetch_source(source, root, from_archive=from_archive, prev_etag=prev_etag)
    summary, _ = audit_batch(source, record, full_text, units, root=root, use_llm=use_llm, run_eval=run_eval)
    log = root / "archive" / source["id"] / "fetch_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({k: v for k, v in record.items() if k != "text_head"}) + "\n")
    return summary


def evaluate(root=None, set_baseline: bool = False) -> dict:
    root = Path(root or config.DATA_DIR)
    idx = hybrid.load(root)
    metrics = golden.run_golden(lambda q, intent: search_knowledge(q, intent, index=idx), golden.load_golden(),
                                {c["source_id"] for c in idx.chunks})
    if set_baseline:
        golden.save_baseline(metrics, root)
    return metrics


# --- poisoned fixture batch (plan v2 §11) ---------------------------------------------------------

def _fixture_source(spec: dict, ref: dict) -> dict:
    return spec["base_sources"][ref["base"]] | {k: v for k, v in ref.items() if k != "base"}


def _run_fixture_step(spec: dict, step: dict, root: Path, sources: dict) -> tuple[dict, list[dict]]:
    source = sources[_fixture_source(spec, step["source"])["id"]]
    if "raw_ref" in step:
        raw = spec["texts"][step["raw_ref"]]
        for old, new in step.get("replace", []):
            raw = raw.replace(old, new)
        full, units, pages = fetch.extract(source, raw.encode("utf-8"))
        text_len = len(full)
    else:
        units, pages = step["units"], 0
        full = "\n".join(u["text"] for u in units)
        text_len = 5000  # unit fixtures stand in for a full page
    fetched = step.get("fetched_at", FIXTURE_NOW)
    record = {"source_id": source["id"], "url": source["url"], "fetched_at": fetched, "fetcher": source["type"],
              "http_status": 200, "content_type": CONTENT_TYPES[source["type"]], "bytes": len(full), "raw_hash": "",
              "text_len": text_len, "text_head": full[:3000], "pages": pages, "etag": "", "error": ""}
    label, stats = step.get("fh_label"), step.get("stats")
    return audit_batch(source, record, full, units, root=root,
                       now=datetime.strptime(fetched, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc),
                       use_llm=False, run_eval=False, sources=sources,
                       classify=(lambda text: {"label": label}) if label else None,
                       extract=(lambda text, geo, period: [dict(s) for s in stats]) if stats is not None else None)


def run_fixtures(root=None) -> list[dict]:
    """Run every case in audit/fixtures/poisoned.json in its own folder; compare with the expected gate outcome."""
    base = Path(root or config.DATA_DIR) / "fixtures_run"
    spec = json.loads(config.FIXTURES.read_text(encoding="utf-8"))
    rows = []
    for case in spec["cases"]:
        case_root = base / case["name"]
        shutil.rmtree(case_root, ignore_errors=True)
        steps = case.get("setup", []) + [case]
        sources = {s["id"]: s for s in (_fixture_source(spec, step["source"]) for step in steps)}
        for step in case.get("setup", []):
            _run_fixture_step(spec, step, case_root, sources)
        _, items = _run_fixture_step(spec, case, case_root, sources)
        exp = case["expect"]
        got = [r["outcome"] for it in items for r in it["results"] if r["gate"] == exp["gate"]]
        ok = bool(got) and (all(g == exp["outcome"] for g in got) if exp.get("all") else exp["outcome"] in got)
        rows.append({"case": case["name"], "expected": f"G{exp['gate']} {exp['outcome']}",
                     "got": ",".join(sorted(set(got))) or "-", "ok": ok, "why": case.get("why", "")})
    return rows


def recheck_stats(root=None, dry_run: bool = False) -> list[dict]:
    """Re-run every stored market number through the current extractor + Gate 5 (added 2026-11-17).

    Fixes numbers stored before the property-type and Tier 1 month-matching fixes. Tier 1 sources are
    re-checked first, so lower tiers are compared with corrected Tier 1 numbers. Numbers that no longer
    pass are removed (and listed in data/reports/stats_recheck_*.json); chunk text is not touched.
    """
    root = Path(root or config.DATA_DIR)
    sources = {s["id"]: s for s in load_sources()}
    chunks_by_source: dict[str, list[dict]] = {}
    for c in db.latest_chunks(root):
        if sources.get(c["source_id"], {}).get("numeric"):
            chunks_by_source.setdefault(c["source_id"], []).append(c)
    old_rows = db.all_stats(root)
    tier1_new: dict[tuple, float] = {}
    report = []
    for sid in sorted(chunks_by_source, key=lambda s: (sources[s]["tier"], s)):
        src = sources[sid]
        geo = GEO.get(src["geo"], src["geo"])
        new_rows, removed = [], []
        for c in chunks_by_source[sid]:
            found = llm_assist.extract_stats_rules(c["text"], geo, c["as_of"])
            previous = {_stat_key(s): db.previous_value(sid, *_stat_key(s), str(s.get("period", "")), root) for s in found}
            r5, accepted = gates.gate_numeric(src, found, c["text"], previous,
                                              tier1=None if src["tier"] == 1 else tier1_new)
            if r5.outcome in ("FLAG", "FAIL"):
                removed += [{"reason": line} for line in r5.evidence.splitlines()]
            new_rows += [s | {"source_id": sid, "tier": src["tier"], "as_of": c["as_of"], "chunk_id": c["chunk_id"],
                              "tags": s.get("tags", "")} for s in accepted]
        if src["tier"] == 1:
            tier1_new.update({(r["geo"], r["property_type"], r["metric"], str(r["period"])): float(r["value"])
                              for r in new_rows})
        old = {(r["geo"], r["property_type"], r["metric"], str(r["period"])): r["value"] for r in old_rows
               if r["source_id"] == sid}
        new = {(r["geo"], r["property_type"], r["metric"], str(r["period"])): r["value"] for r in new_rows}
        report.append({
            "source_id": sid, "tier": src["tier"],
            "kept": sorted("/".join(k[:3]) + f"={v:g}" for k, v in new.items() if old.get(k) == v),
            "added_or_relabeled": sorted("/".join(k[:3]) + f"={v:g}" for k, v in new.items() if old.get(k) != v),
            "removed": sorted("/".join(k[:3]) + f"={v:g}" for k, v in old.items() if new.get(k) != v),
            "gate5_notes": [r["reason"] for r in removed],
        })
        if not dry_run:
            db.replace_stats(sid, new_rows, root)
    if not dry_run:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        _write_json(root / "reports" / f"stats_recheck_{stamp}.json", report)
    return report
