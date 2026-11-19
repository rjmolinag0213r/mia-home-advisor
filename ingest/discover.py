"""Quarterly URL discovery via Brave Search API (plan v2 §5, §12).

    python -m ingest.discover             # run discovery (uses BRAVE_API_KEY if set, else dry-run)
    python -m ingest.discover --dry-run   # list configured brave_query entries without network calls

Rule: New URLs go to data/review_queue/discovery/ for human review; they are NEVER auto-added to sources.json.
"""
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import config
import llm
from manifest.validate import load_sources

BRAVE_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"


def brave_search(query: str, count: int = 5, api_key: str | None = None) -> list[dict]:
    """Query Brave Web Search API and return [{"title", "url", "description"}]."""
    key = api_key if api_key is not None else config.BRAVE_API_KEY
    if not key:
        raise RuntimeError("BRAVE_API_KEY not configured in .env")
    url = f"{BRAVE_ENDPOINT}?{urllib.parse.urlencode({'q': query, 'count': count})}"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "X-Subscription-Token": key,
            "User-Agent": config.USER_AGENT,
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    results = payload.get("web", {}).get("results", [])
    return [
        {
            "title": str(r.get("title") or ""),
            "url": str(r.get("url") or ""),
            "description": str(r.get("description") or "")[:400],
        }
        for r in results
        if r.get("url")
    ]


def _default_search(query: str) -> list[dict]:
    if llm.google_search_available():
        return llm.google_web_search(query, count=5).get("results", [])
    return brave_search(query, count=5)


def discover_sources(sources: list[dict] | None = None, *, root: Path | None = None,
                     dry_run: bool = False, search_fn=None) -> dict:
    """Run brave_query for manifest sources via Google Search Grounding or Brave Search."""
    root = Path(root or config.DATA_DIR)
    sources = sources if sources is not None else load_sources()
    has_api = bool(llm.google_search_available() or config.BRAVE_API_KEY or search_fn is not None)
    search_fn = search_fn or _default_search
    known_urls = {s.get("url", "").rstrip("/") for s in sources if s.get("url")}
    queries = [s for s in sources if s.get("brave_query")]

    if dry_run or not has_api:
        return {
            "mode": "dry_run",
            "api_configured": has_api,
            "provider": "google_search" if llm.google_search_available() else ("brave" if config.BRAVE_API_KEY else "none"),
            "queries_ready": [{"source_id": s["id"], "brave_query": s["brave_query"], "current_url": s.get("url", "")}
                              for s in queries],
            "candidates": [],
        }

    candidates = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for src in queries:
        try:
            hits = search_fn(src["brave_query"])
        except Exception as exc:
            candidates.append({"source_id": src["id"], "query": src["brave_query"], "error": str(exc)})
            continue
        for hit in hits:
            norm_url = hit["url"].rstrip("/")
            if norm_url and norm_url not in known_urls:
                candidates.append({
                    "source_id": src["id"],
                    "query": src["brave_query"],
                    "current_url": src.get("url", ""),
                    "candidate_url": hit["url"],
                    "title": hit["title"],
                    "description": hit["description"],
                    "discovered_at": now,
                    "status": "pending_human_review",
                })

    if candidates:
        out_dir = root / "review_queue" / "discovery"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        out_path = out_dir / f"discovery_{stamp}.json"
        out_path.write_text(json.dumps(candidates, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "mode": "live",
        "api_configured": True,
        "queries_ready": [{"source_id": s["id"], "brave_query": s["brave_query"]} for s in queries],
        "candidates": candidates,
    }


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv or not config.BRAVE_API_KEY
    res = discover_sources(dry_run=dry)
    print(f"Discovery mode: {res['mode']} (BRAVE_API_KEY configured: {res['api_configured']})")
    print(f"Sources with brave_query: {len(res['queries_ready'])}")
    for q in res["queries_ready"]:
        print(f"  - {q['source_id']:<28} {q['brave_query']}")
    if res["candidates"]:
        print(f"Queued {len(res['candidates'])} candidate URL(s) in data/review_queue/discovery/")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
