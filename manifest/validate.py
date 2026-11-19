"""Validate manifest/sources.json. Run: python -m manifest.validate [--check-urls]"""
import json
import sys
import urllib.request

import config

ENUMS = {
    "type": {"pdf", "html", "rss", "js"},
    "tier": {1, 2, 3},
    "category": {"law", "ethics", "contract", "market", "news", "textbook", "gov"},
    "geo": {"florida", "miami-dade", "national"},
    "cadence": {"daily", "weekly", "monthly", "quarterly", "static"},
    "freshness_basis": {"verified", "content"},
    "chunking": {"by_subsection", "by_heading", "by_page", "by_item"},
    "license": {"public_domain", "open", "rss_summary_only", "licensed"},
}
REQUIRED = ["id", "name", "url", "url_verified", "mvp", *ENUMS, "tos_checked", "canonical", "numeric",
            "expected_min_chars", "notes"]
OFFICIAL = {"law", "gov"}  # no tos_checked needed (Gate 6)


def load_sources(path=config.MANIFEST) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def validate(sources: list[dict]) -> tuple[list[str], list[str]]:
    errors, warnings, seen = [], [], set()
    for i, src in enumerate(sources):
        sid = src.get("id", f"#{i}")
        errors += [f"{sid}: missing '{f}'" for f in REQUIRED if f not in src]
        errors += [f"{sid}: {f}={src[f]!r} not allowed" for f, ok in ENUMS.items() if f in src and src[f] not in ok]
        if sid in seen:
            errors.append(f"{sid}: duplicate id")
        seen.add(sid)
        local = src.get("local_path")
        if local and not config.project_path(local).is_file():
            warnings.append(f"{sid}: local copy missing - download {src.get('url') or 'the document'} by hand to {local}")
        elif src.get("license") == "licensed" and not local:
            warnings.append(f"{sid}: licensed source needs local_path (owned copy)")
        elif not src.get("url") and not local:
            warnings.append(f"{sid}: url is empty")
        elif src.get("url") and not src.get("url_verified") and not local:
            warnings.append(f"{sid}: url not verified")
        if src.get("category") not in OFFICIAL and src.get("license") != "licensed" and not src.get("tos_checked"):
            warnings.append(f"{sid}: tos_checked empty (Gate 6 will FAIL it until you review robots.txt/terms)")
    return errors, warnings


def check_url(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return f"{resp.status} {resp.headers.get_content_type()}"
    except Exception as exc:  # report every failure, don't stop the loop
        return f"ERROR {exc}"


def main(argv: list[str]) -> int:
    sources = load_sources()
    errors, warnings = validate(sources)
    for line in errors:
        print("ERROR ", line)
    for line in warnings:
        print("WARN  ", line)
    if "--check-urls" in argv:
        from ingest.fetch import robots_allows
        for src in sources:
            if src.get("url"):
                robots = "" if robots_allows(src["url"]) else "  (robots.txt: not allowed -> use local_path)"
                print(f"{src['id']:<30} {check_url(src['url'])}{robots}")
    print(f"{len(sources)} sources ({sum(s.get('mvp', False) for s in sources)} MVP), "
          f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
