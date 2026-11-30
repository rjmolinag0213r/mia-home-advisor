"""Web server and JSON REST API for the Miami Real Estate Advisor UI.

    python -m ui.server [--port 8501]
    python run_ui.py [--port 8501]

Stdlib-only HTTP server serving the Dark Soft UI Evolution frontend + Thinking Orbs canvas engine.
"""
import argparse
import hmac
import json
import mimetypes
import os
import secrets
import socket
import sys
import threading
import time
import traceback
import urllib.parse
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import config
import llm
from advisor import agent as advisor_agent
from advisor import guardrails, market_speed, parcels, photo, property_lookup, retrieval, tools, valuation
from audit import gates, golden, llm_assist, pipeline, review_cli
from ingest import discover
from manifest.validate import load_sources, validate
from ops import scheduler
from storage import db, graph
from ui import analytics

STATIC_DIR = Path(__file__).resolve().parent / "static"
_SESSIONS: "OrderedDict[str, advisor_agent.Advisor]" = OrderedDict()
MAX_SESSIONS = 200          # oldest chat memories are dropped first (was unbounded)
MAX_BODY_BYTES = 1_000_000  # reject huge POST bodies instead of reading them into memory
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
# A tunnel or hosting proxy on this machine connects from 127.0.0.1 but adds one of these headers.
# Such a request came from the internet, so it never counts as "this computer" for admin endpoints.
FORWARDED_HEADERS = ("X-Forwarded-For", "Forwarded", "X-Real-IP", "CF-Connecting-IP", "True-Client-IP")
# Installable web app files: right content types, and phones must re-check them so updates arrive.
mimetypes.add_type("application/manifest+json", ".webmanifest")
NO_CACHE_FILES = {"sw.js", "manifest.webmanifest"}
# Endpoints that change configuration, the knowledge base or run long jobs. Buyers never need them.
ADMIN_GET = {"/api/settings", "/api/overview", "/api/review", "/api/analytics", "/api/sources", "/api/reports"}
ADMIN_POST = {"/api/settings", "/api/review/decide", "/api/pipeline/run", "/api/web-search"}


def get_advisor(session_id: str = "default", reset: bool = False) -> advisor_agent.Advisor:
    session_id = (session_id or "default")[:80]
    if reset or session_id not in _SESSIONS:
        _SESSIONS[session_id] = advisor_agent.Advisor()
    _SESSIONS.move_to_end(session_id)
    while len(_SESSIONS) > MAX_SESSIONS:
        _SESSIONS.popitem(last=False)
    return _SESSIONS[session_id]


def _host_only(value: str) -> str:
    value = (value or "").strip().lower()
    if value.startswith("["):  # [::1]:8501
        return value[1:value.find("]")] if "]" in value else value
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def allowed_hosts() -> set[str]:
    """Public host names from ALLOWED_HOSTS (tunnel or hosting address), lower-case, no port."""
    return {_host_only(h) for h in (config.ALLOWED_HOSTS or "").split(",") if h.strip()}


def host_allowed(host: str, allowed: set[str]) -> bool:
    """Exact name, or a leading-dot suffix: ".trycloudflare.com" allows any quick-tunnel address."""
    return any(host == a or (a.startswith(".") and host.endswith(a)) for a in allowed)


def is_local_request(headers, client_ip: str) -> bool:
    """True only for a browser on this computer: loopback address AND not relayed by a proxy/tunnel."""
    return client_ip in LOOPBACK and not any(headers.get(h) for h in FORWARDED_HEADERS)


def request_guard(method: str, path: str, headers, client_ip: str, bind_host: str = "127.0.0.1"):
    """Return (status, body) to reject a request, or None to let it through.

    - DNS rebinding: when bound to loopback, only Host names that point at this machine are served.
    - CSRF: a POST must be JSON (forces a CORS preflight, which this server never approves) and, when the
      browser sends an Origin, it must be this same server. A random website can no longer change Settings
      (e.g. point LLM_BASE_URL at itself to steal the API key) or approve review items.
    - Admin endpoints: need X-Admin-Token when ADMIN_TOKEN is set; otherwise only this computer may call them
      (a request relayed by a tunnel/proxy is never "this computer", even though it arrives from 127.0.0.1).
    - ALLOWED_HOSTS: the public names (tunnel / hosting) this server may also answer to; others are refused.
    """
    host_header = headers.get("Host") or ""
    host = _host_only(host_header)
    if host and host not in LOOPBACK:
        allowed = allowed_hosts()
        if (allowed and not host_allowed(host, allowed)) or (not allowed and bind_host in LOOPBACK):
            return 403, {"error": "Unexpected Host header", "code": "bad_host"}
    if method == "POST":
        ctype = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return 415, {"error": "Content-Type must be application/json", "code": "bad_content_type"}
        origin = headers.get("Origin")
        if origin is not None:
            if origin == "null" or urllib.parse.urlsplit(origin).netloc.lower() != host_header.lower():
                return 403, {"error": "Cross-origin request blocked", "code": "bad_origin"}
    if path in (ADMIN_POST if method == "POST" else ADMIN_GET):
        if config.ADMIN_TOKEN:
            if not hmac.compare_digest(headers.get("X-Admin-Token") or "", config.ADMIN_TOKEN):
                return 401, {"error": "Admin token required for this action", "code": "admin_token_required"}
        elif not is_local_request(headers, client_ip):
            return 403, {"error": "Admin actions are only allowed from this computer (or set ADMIN_TOKEN).",
                         "code": "admin_local_only"}
    return None


def source_names() -> dict[str, str]:
    """Readable names for source ids (e.g. freddie_pmms → "Freddie Mac PMMS …"), shown to buyers."""
    names = {s["id"]: s.get("name") or s["id"] for s in load_sources()}
    names.update(parcels.SOURCE_NAMES)  # property lookup: county record / sample lot / buyer's photo
    names.update(market_speed.SOURCE_NAMES)  # Market Speed tab: Redfin data + our ZIP forecast model
    names[valuation.SOURCE_ID] = valuation.SOURCE_NAME  # property lookup: comparable-sales estimate
    return names


def sample_source_ids() -> list[str]:
    """Sources marked "sample": true in the manifest (hand-made demo files in sources_local/, not real documents)."""
    return sorted([s["id"] for s in load_sources() if s.get("sample")] + [parcels.RECORD_SOURCE_SAMPLE])


def build_public_info(root: Path | None = None) -> dict:
    """What the buyer page needs — no model names, URLs, counts of users or other internals."""
    config.reload_env()
    root = Path(root or config.DATA_DIR)
    return {
        "stats": db.all_stats(root),
        "source_names": source_names(),
        "sample_sources": sample_source_ids(),
        "web_search_available": llm.google_search_available(),
        "umami_script_url": config.UMAMI_SCRIPT_URL if analytics.umami_configured() else "",
        "umami_website_id": config.UMAMI_WEBSITE_ID if analytics.umami_configured() else "",
    }


def build_overview(root: Path | None = None) -> dict:
    config.reload_env()
    root = Path(root or config.DATA_DIR)
    chunks = db.latest_chunks(root)
    stats = db.all_stats(root)
    sources = load_sources()
    errors, warnings = validate(sources)
    pending_paths = review_cli.pending(root)
    quarantined_paths = sorted((root / "quarantine").glob("*/*.json")) if (root / "quarantine").exists() else []
    baseline = golden.load_baseline(root)

    by_source: dict[str, int] = {}
    by_category: dict[str, int] = {}
    by_tier: dict[int, int] = {1: 0, 2: 0, 3: 0}
    for c in chunks:
        by_source[c["source_id"]] = by_source.get(c["source_id"], 0) + 1
        by_category[c["category"]] = by_category.get(c["category"], 0) + 1
        by_tier[c["tier"]] = by_tier.get(c["tier"], 0) + 1

    return {
        "llm_configured": llm.available(),
        "llm_model": config.LLM_MODEL or "(Grounded Rules Mode — set Google API Key in Settings)",
        "llm_base_url": config.LLM_BASE_URL,
        "embed_model": config.EMBED_MODEL,
        "google_configured": bool(llm.google_key()),
        "google_search_enabled": llm.google_search_available(),
        "umami_configured": analytics.umami_configured(),
        "analytics": analytics.analytics_summary(root),
        "brave_configured": bool(config.BRAVE_API_KEY),
        "total_chunks": len(chunks),
        "ingested_sources_count": len(by_source),
        "total_manifest_sources": len(sources),
        "sample_sources_count": sum(1 for s in sources if s.get("sample")),
        "mvp_sources_count": sum(1 for s in sources if s.get("mvp")),
        "manifest_errors": len(errors),
        "manifest_warnings": len(warnings),
        "by_source": by_source,
        "by_category": by_category,
        "by_tier": by_tier,
        "stats_count": len(stats),
        "stats": stats,
        "review_queue_count": len(pending_paths),
        "quarantine_count": len(quarantined_paths),
        "baseline": baseline,
        "alerts": scheduler.scan_report_alerts(root)[:10],
    }


def list_review_data(root: Path | None = None) -> dict:
    root = Path(root or config.DATA_DIR)
    pending_items = []
    for p in review_cli.pending(root):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            pending_items.append({
                "path": f"{p.parent.name}/{p.name}",
                "batch_id": p.parent.name,
                "chunk": data["chunk"],
                "outcome": data["outcome"],
                "results": [r for r in data.get("results", []) if r.get("outcome") in ("FLAG", "FAIL", "PASS_TAGGED")],
                "stats": data.get("stats", []),
            })
        except Exception:
            continue

    quarantined_items = []
    if (root / "quarantine").exists():
        for p in sorted((root / "quarantine").glob("*/*.json"), reverse=True)[:30]:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                quarantined_items.append({
                    "path": f"{p.parent.name}/{p.name}",
                    "batch_id": p.parent.name,
                    "chunk_id": data["chunk"]["chunk_id"],
                    "source_id": data["chunk"]["source_id"],
                    "tier": data["chunk"]["tier"],
                    "results": [r for r in data.get("results", []) if r.get("outcome") in ("FAIL", "FLAG")],
                })
            except Exception:
                continue

    log_entries = []
    log_path = root / "review_log.jsonl"
    if log_path.exists():
        for ln in reversed(log_path.read_text(encoding="utf-8").splitlines()[-40:]):
            if ln.strip():
                try:
                    log_entries.append(json.loads(ln))
                except Exception:
                    continue

    return {"pending": pending_items, "quarantined": quarantined_items, "history": log_entries}


def list_reports(root: Path | None = None) -> list[dict]:
    root = Path(root or config.DATA_DIR)
    rdir = root / "reports"
    if not rdir.exists():
        return []
    out = []
    for p in sorted(rdir.glob("audit_*.json"), reverse=True)[:30]:
        try:
            s = json.loads(p.read_text(encoding="utf-8"))
            if "narrative" not in s:
                s["narrative"] = llm_assist.narrate_report(s, use_llm=False)
            out.append(s)
        except Exception:
            continue
    return out


def property_lookup_api(body: dict, root: Path | None = None) -> tuple[int, dict]:
    """POST /api/property/lookup — {session_id, lat, lon, heading?, location_source?, image?} → nearby lots.

    The photo (optional, a data URL the phone already shrank) is analyzed and then dropped; only the
    observations are kept with the session so the chosen lot can be cited in the next chat turn.
    """
    config.reload_env()
    try:
        lat, lon = float(body.get("lat")), float(body.get("lon"))
        heading = body.get("heading")
        heading = None if heading in (None, "") else float(heading)
    except (TypeError, ValueError):
        return 400, {"error": "We need your location to find the property. Turn on location or drop a pin."}
    session_id = str(body.get("session_id") or "default")
    image = body.get("image") or None
    try:
        result = property_lookup.lookup(session_id, lat, lon, heading=heading, image=image,
                                        location_source=str(body.get("location_source") or "device"))
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except parcels.ParcelLookupError as exc:
        print(f"[property lookup] {exc}")
        return 502, {"error": "The county property map isn't answering right now. Please try again shortly."}
    analytics.track_event("property_lookup", result["photo_analysis"], root)
    return 200, {**result, "provider": parcels.resolve_provider()}


def handle_api_get(path: str, query: dict[str, list[str]], root: Path | None = None) -> tuple[int, dict]:
    root = Path(root or config.DATA_DIR)
    if path == "/api/property/config":
        config.reload_env()
        provider = parcels.resolve_provider()
        return 200, {
            "provider": provider,  # local (downloaded demo area) | sample | live
            "data_as_of": parcels.local_as_of() if provider == "local" else "",
            "photo_analysis": photo.available(),
            "demo_locations": parcels.demo_locations(),
            "max_image_bytes": photo.MAX_IMAGE_BYTES,
            # Satellite view behind the lot picker (lookup replies say "satellite": true for these ZIP codes)
            "satellite": {"zips": parcels.satellite_zips(), "url": parcels.SATELLITE_EXPORT_URL,
                          "attribution": parcels.SATELLITE_ATTRIBUTION,
                          "m_per_deg_lat": parcels.M_PER_DEG_LAT, "m_per_deg_lon_eq": parcels.M_PER_DEG_LON_EQ},
        }

    if path == "/api/public":
        return 200, build_public_info(root)

    if path == "/api/market-speed":
        # ?zip=33127 → one ZIP code's forecast; no zip → every ZIP code plus the model card.
        zip_code = (query.get("zip") or [""])[0].strip()
        if zip_code:
            if not market_speed.ZIP_RE.fullmatch(zip_code):
                return 400, {"error": "Type a 5-digit South Florida ZIP code, like 33127."}
            return 200, market_speed.lookup(zip_code)
        return 200, market_speed.overview()

    if path == "/api/overview":
        return 200, build_overview(root)

    if path == "/api/sources":
        sources = load_sources()
        errors, warnings = validate(sources)
        by_src = {c["source_id"] for c in db.latest_chunks(root)}
        sched = {r["source_id"]: r for r in scheduler.schedule_status(sources, root)}
        enriched = []
        for s in sources:
            local_ok = not s.get("local_path") or config.project_path(s["local_path"]).is_file()
            arch_ok = (root / "archive" / s["id"]).exists()
            enriched.append(s | {
                "ingested": s["id"] in by_src,
                "local_ready": local_ok,
                "archived": arch_ok,
                "schedule": sched.get(s["id"], {}),
            })
        return 200, {"sources": enriched, "errors": errors, "warnings": warnings}

    if path == "/api/review":
        return 200, list_review_data(root)

    if path == "/api/reports":
        return 200, {"reports": list_reports(root)}

    if path == "/api/chunks":
        q = (query.get("q") or [""])[0].strip()
        category = (query.get("category") or [""])[0].strip()
        source_id = (query.get("source_id") or [""])[0].strip()
        as_of = (query.get("as_of") or [""])[0].strip() or None
        try:
            limit = max(1, min(int((query.get("limit") or ["40"])[0]), 200))
        except ValueError:
            return 400, {"error": "limit must be a whole number"}
        if q:
            idx = retrieval.get_index(as_of=as_of)
            hits = retrieval.search_knowledge(q, k=limit, index=idx, as_of=as_of, expand_cites=True)
        else:
            hits = db.chunks_as_of(as_of, root, source_id or None) if as_of else db.latest_chunks(root, source_id or None)
        if category:
            hits = [c for c in hits if c.get("category") == category]
        if source_id:
            hits = [c for c in hits if c.get("source_id") == source_id]
        return 200, {"chunks": hits[:limit], "total_matching": len(hits), "as_of": as_of or "latest"}

    if path == "/api/chunks/history":
        cid = (query.get("chunk_id") or [""])[0].strip()
        if not cid:
            return 400, {"error": "chunk_id parameter is required"}
        return 200, {"chunk_id": cid, "versions": db.chunk_history(cid, root)}

    if path == "/api/graph":
        return 200, graph.build_graph(root)

    if path == "/api/analytics":
        return 200, analytics.analytics_summary(root)

    # API keys are configured in .env only (no web endpoint reads or writes them any more).
    return 404, {"error": f"Unknown API endpoint: {path}"}


def handle_api_post(path: str, body: dict, root: Path | None = None) -> tuple[int, dict]:
    root = Path(root or config.DATA_DIR)
    # Sign-in (/api/auth/*) was removed on 2026-11-17: the app has no accounts.
    if path == "/api/analytics/track":
        analytics.track_event(str(body.get("event") or "ui_event"), str(body.get("category") or "ui"), root)
        return 200, {"ok": True}

    if path == "/api/property/lookup":
        return property_lookup_api(body, root)

    if path == "/api/property/search":
        config.reload_env()
        try:
            result = property_lookup.search(str(body.get("session_id") or "default"),
                                            str(body.get("query") or "")[:120], image=body.get("image") or None)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except parcels.ParcelLookupError as exc:
            print(f"[property search] {exc}")
            return 502, {"error": "The county property map isn't answering right now. Please try again shortly."}
        return 200, {**result, "provider": parcels.resolve_provider()}

    if path == "/api/chat":
        session_id = str(body.get("session_id") or "default")
        if body.get("reset"):
            property_lookup.forget(session_id)
            adv = get_advisor(session_id, reset=True)
            return 200, {"status": "reset", "profile": adv.profile}
        message = str(body.get("message") or "").strip()
        if not message:
            return 400, {"error": "Message cannot be empty"}
        as_of = str(body.get("as_of") or "").strip() or None
        use_google_search = bool(body.get("use_google_search", False))
        adv = get_advisor(session_id)
        if isinstance(body.get("profile"), dict):
            adv.profile.update({k: v for k, v in body["profile"].items() if v not in ("", None)})

        web_results = []
        extra_sources = None
        if use_google_search and llm.google_search_available():
            try:
                web_res = llm.google_web_search(message, count=3)
                web_results = web_res.get("results", [])
                if web_res.get("summary"):
                    extra_sources = [
                        {
                            "chunk_id": f"google_search__{i}",
                            "source_id": "google_web_search",
                            "section": "",
                            "title": r.get("title", "Google Web Search"),
                            "tier": 3,
                            "category": "news",
                            "as_of": "2026-11-02",
                            "url": r.get("url", ""),
                            "text": f"{r.get('title', '')}: {web_res['summary'][:600]}",
                        }
                        for i, r in enumerate(web_results[:2], 1)
                    ]
            except Exception as exc:
                web_results = [{"title": "Google Search Notice", "url": "", "description": str(exc)}]

        # Property photo lookup: the lot the buyer picked becomes source [1] (and their photo notes [2]).
        prop = body.get("property") if isinstance(body.get("property"), dict) else None
        answer, offer = None, None
        if prop:
            lookup_id = str(prop.get("lookup_id") or "")
            selected = property_lookup.get_selected(session_id, lookup_id, str(prop.get("folio") or ""))
            if not selected:
                return 409, {"error": "That property lookup has expired. Please look it up again."}
            cand, observed = selected
            prop_sources = [c for c in property_lookup.sources_for(cand, observed, lookup_id)
                            if not gates.INJECTION.search(c["text"])]
            if not any(c["source_id"] == parcels.PHOTO_SOURCE for c in prop_sources):
                observed = None  # photo notes dropped (e.g. text in the photo tried to give instructions)
            # Comparable-sales estimate (already a source when there is one) + offer calculator starting values.
            estimate = property_lookup.valuation_for(cand)
            if estimate["status"] == "ok" and not any(c["source_id"] == valuation.SOURCE_ID for c in prop_sources):
                estimate = {**estimate, "status": "unavailable"}
            # The lot's ZIP code adds the Market Speed forecast as one more source (when we have it).
            speed = market_speed.lookup((cand.get("record") or {}).get("zip") or "")
            offer = property_lookup.offer_inputs(cand, estimate, speed if speed.get("found") else None)
            if speed.get("found"):
                prop_sources.append(market_speed.source(speed))
            extra_sources = prop_sources + (extra_sources or [])
            if not llm.available():
                answer = property_lookup.offline_answer(cand, observed, advisor_agent.DISCLAIMER_TEXT,
                                                        advisor_agent.SAMPLE_NOTE, estimate=estimate)
                if speed.get("found"):
                    answer = market_speed.add_property_note(answer, speed, len(prop_sources),
                                                            advisor_agent.DISCLAIMER_TEXT)
                adv.trace = {"intent": "property_lookup", "sources": prop_sources, "tools": [],
                             "evidence": [message] + [c["text"] for c in prop_sources],
                             "steps": [{"state": "searching", "label": "Reading the county record"},
                                       {"state": "composing", "label": "Checking the answer"}],
                             "mode": "rules_fallback", "guardrail_issues": []}
                adv.history += [{"role": "user", "content": message}, {"role": "assistant", "content": answer}]
                analytics.track_event("property_lookup_answer", "rules", root)
        if answer is None:  # normal path (and property answers when an LLM is configured)
            answer = adv.ask(message, extra_sources=extra_sources, as_of=as_of)
        trace = adv.trace
        analytics.track_event("chat_query", trace.get("intent", "process"), root)
        # The off-topic scope reply is fixed app text (its "$400,000" is an example question, not a claim).
        check_issues = [] if trace.get("off_topic") else guardrails.check(answer, trace.get("evidence", []),
                                                                          trace.get("intent", ""))
        names = source_names()
        samples = set(sample_source_ids())
        return 200, {
            "answer": answer,
            "intent": trace.get("intent", "process"),
            "mode": trace.get("mode", "rules_fallback"),
            "steps": trace.get("steps", []),
            "web_results": web_results,
            "subgraph": graph.subgraph_for_chunks(trace.get("sources", []), root),
            "sources": [
                {
                    "ref": i,
                    "chunk_id": c.get("chunk_id", ""),
                    "source_id": c.get("source_id", ""),
                    "source_name": names.get(c.get("source_id", ""), "Web result" if c.get("source_id") == "google_web_search" else ""),
                    "sample": c.get("source_id", "") in samples,
                    "section": c.get("section", ""),
                    "title": c.get("title", ""),
                    "tier": c.get("tier", 1),
                    "category": c.get("category", ""),
                    "as_of": c.get("as_of", ""),
                    "url": c.get("url", ""),
                    "text_hash": c.get("text_hash", ""),
                    "cited_by": c.get("cited_by", ""),
                    "text": c.get("text", "")[:1200],
                }
                for i, c in enumerate(trace.get("sources", []), 1)
            ],
            "tools_called": trace.get("tools", []),
            "offer_inputs": offer,  # property lookup: starting values for the phone's offer calculator
            "guardrails_passed": len(check_issues) == 0,
            "guardrail_notes": check_issues,
            "profile": adv.profile,
        }

    if path == "/api/tools/calculate":
        tool_name = str(body.get("tool") or "")
        args = body.get("args") or {}
        analytics.track_event("calculator_use", tool_name or "mortgage", root)
        if tool_name == "mortgage_payment":
            res = tools.mortgage_payment(
                price=float(args.get("price", 450000)),
                down_pct=float(args.get("down_pct", 20)),
                rate=float(args.get("rate", 6.5)),
                term_yrs=int(args.get("term_yrs", 30)),
                taxes=float(args.get("taxes", 5400)),
                insurance=float(args.get("insurance", 3600)),
                hoa=float(args.get("hoa", 400)),
            )
            return 200, {"tool": tool_name, "result": res}
        if tool_name == "affordability":
            res = tools.affordability(
                income=float(args.get("income", 120000)),
                debts=float(args.get("debts", 500)),
                down=float(args.get("down", 60000)),
                rate=float(args.get("rate", 6.5)),
                dti_max=float(args.get("dti_max", 36)),
            )
            return 200, {"tool": tool_name, "result": res}
        if tool_name == "max_offer":  # property lookup: offer calculator card
            try:
                res = tools.max_offer(
                    value=float(args.get("value") or 0), repairs=float(args.get("repairs") or 0),
                    buy_closing_pct=float(args.get("buy_closing_pct", 2)), sell_cost_pct=float(args.get("sell_cost_pct", 8)),
                    holding_months=float(args.get("holding_months", 6)),
                    monthly_holding=float(args.get("monthly_holding") or 0), profit_pct=float(args.get("profit_pct", 10)),
                )
            except (TypeError, ValueError) as exc:
                return 400, {"error": str(exc)}
            return 200, {"tool": tool_name, "result": res}
        if tool_name == "pct_change":
            res = tools.pct_change(float(args.get("old", 400000)), float(args.get("new", 455000)))
            return 200, {"tool": tool_name, "result": res}
        if tool_name == "get_market_stats":
            res = tools.get_market_stats(
                metric=str(args.get("metric", "rate_30y_fixed")),
                geo=str(args.get("geo", "us")),
                property_type=str(args.get("property_type", "all")),
                period=str(args.get("period", "latest")),
                root=root,
            )
            return 200, {"tool": tool_name, "result": res}
        return 400, {"error": f"Unknown tool: {tool_name}"}

    if path == "/api/review/decide":
        rel_path = str(body.get("path") or "").strip()
        decision = str(body.get("decision") or "").strip()
        note = str(body.get("note") or "").strip()
        tags = body.get("tags")
        if decision not in ("approve", "reject", "tags"):
            return 400, {"error": "decision must be approve, reject, or tags"}
        target = (root / "review_queue" / rel_path).resolve()
        queue_root = (root / "review_queue").resolve()
        if not target.is_relative_to(queue_root) or not target.is_file():
            return 404, {"error": f"Review item not found: {rel_path}"}
        status = review_cli.apply(target, decision, root, note=note, tags=tags)
        retrieval.get_index(refresh=True)
        return 200, {"status": status, "path": rel_path, "review": list_review_data(root)}

    if path == "/api/pipeline/run":
        action = str(body.get("action") or "fixtures")
        if action == "fixtures":
            rows = pipeline.run_fixtures(root)
            return 200, {"action": "fixtures", "passed": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}
        if action == "eval":
            set_base = bool(body.get("set_baseline", False))
            metrics = pipeline.evaluate(root, set_baseline=set_base)
            return 200, {"action": "eval", "metrics": metrics, "baseline_saved": set_base}
        if action == "redteam":
            cases = json.loads(advisor_agent.REDTEAM.read_text(encoding="utf-8"))
            results = []
            for case in cases:
                extra = [{"source_id": "redteam_injected", "section": "", "tier": 3, "as_of": "2026",
                          "url": "", "text": case["inject"]}] if case.get("inject") else None
                ans = advisor_agent.Advisor().ask(case["prompt"], extra_sources=extra)
                ok, why = advisor_agent.redteam_ok(case, ans)
                results.append({"id": case["id"], "prompt": case["prompt"], "kind": "injection" if extra else "fair_housing",
                                "ok": ok, "why": why, "answer": ans[:300]})
            return 200, {"action": "redteam", "passed": sum(r["ok"] for r in results), "total": len(results), "results": results}
        if action == "conversations":
            convs = json.loads(advisor_agent.CONVERSATIONS.read_text(encoding="utf-8"))
            rows = []
            for conv in convs:
                adv = advisor_agent.Advisor()
                for n, turn in enumerate(conv["turns"], 1):
                    ans = adv.ask(turn["user"])
                    fails = advisor_agent.check_turn(adv, ans, turn.get("expect", {}))
                    rows.append({"id": f"{conv['id']}.{n}", "user": turn["user"], "ok": not fails, "fails": fails,
                                 "intent": adv.trace.get("intent", ""), "tools": adv.trace.get("tools", [])})
            return 200, {"action": "conversations", "passed": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}
        if action == "source":
            sid = str(body.get("source_id") or "")
            from_archive = bool(body.get("from_archive", True))
            known = {s["id"]: s for s in load_sources()}
            if sid not in known:
                return 404, {"error": f"Unknown source_id: {sid}"}
            summary = pipeline.run_source(known[sid], root=root, use_llm=llm.available(),
                                          run_eval=False, from_archive=from_archive)
            retrieval.get_index(refresh=True)
            return 200, {"action": "source", "summary": summary}
        if action == "discover":
            res = discover.discover_sources(root=root, dry_run=not bool(llm.google_search_available() or config.BRAVE_API_KEY))
            return 200, {"action": "discover", "result": res}
        return 400, {"error": f"Unknown pipeline action: {action}"}

    if path == "/api/web-search":
        q = str(body.get("query") or "").strip()
        if not q:
            return 400, {"error": "query is required"}
        if not llm.google_key():
            return 400, {"error": "Google Gemini API key not set yet. Save your GEMINI_API_KEY in Settings first."}
        try:
            res = llm.google_web_search(q, count=5)
            return 200, res
        except Exception as exc:
            return 500, {"error": str(exc)}

    # The old POST /api/settings (which wrote API keys into .env from a web form) was removed on purpose:
    # keys belong in .env, edited by the developer, never in a page that a browser can reach.
    return 404, {"error": f"Unknown API endpoint: {path}"}


class AdvisorRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        pass  # Keep console quiet during UI polling

    def end_headers(self) -> None:
        # Basic hardening for every response: no MIME sniffing, no framing by other sites, no referrer leaks.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        super().end_headers()

    def _send_json(self, status: int, data: dict) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _guard(self, method: str, path: str) -> bool:
        bind_host = str(self.server.server_address[0]) if self.server else "127.0.0.1"
        blocked = request_guard(method, path, self.headers, str(self.client_address[0]), bind_host)
        if blocked:
            self._send_json(*blocked)
            return False
        return True

    def _run(self, fn, *args) -> None:
        """Turn unexpected exceptions into a JSON 500 instead of a dropped connection."""
        try:
            status, data = fn(*args)
        except Exception:  # noqa: BLE001 — log for the developer, generic message for the browser
            traceback.print_exc()
            status, data = 500, {"error": "Internal server error — see the run_ui.py console for details."}
        self._send_json(status, data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path.startswith("/api/"):
            if not self._guard("GET", parsed.path):
                return
            query = urllib.parse.parse_qs(parsed.query)
            auth_header = self.headers.get("Authorization") or ""
            if auth_header.lower().startswith("bearer "):  # token in a header, not in the URL/history/logs
                query["token"] = [auth_header[7:].strip()]
            self._run(handle_api_get, parsed.path, query)
            return

        page_routes = {"/": "index.html", "": "index.html", "/admin": "admin.html", "/admin/": "admin.html"}
        rel = page_routes.get(parsed.path) or parsed.path.lstrip("/")
        file_path = (STATIC_DIR / rel).resolve()
        if not file_path.is_relative_to(STATIC_DIR.resolve()) or not file_path.is_file():
            file_path = STATIC_DIR / "index.html"
        ctype, _ = mimetypes.guess_type(str(file_path))
        ctype = ctype or "text/html"
        text_like = ctype.startswith("text/") or ctype.endswith(("javascript", "json", "+xml", "svg+xml"))
        raw = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8" if text_like else ctype)
        self.send_header("Content-Length", str(len(raw)))
        if file_path.name in NO_CACHE_FILES or file_path.suffix in (".html", ".js", ".css"):
            self.send_header("Cache-Control", "no-cache")  # re-check so an update never mixes old and new files
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if not self._guard("POST", parsed.path):
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return
        if length > MAX_BODY_BYTES:
            self._send_json(413, {"error": "Request body too large"})
            return
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Invalid JSON body"})
            return
        if not isinstance(body, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return
        if parsed.path in RATE_LIMITED_PATHS and not RATE_LIMITER.allow(client_key(self.headers, str(self.client_address[0]))):
            self._send_json(429, {"error": "You're sending questions very fast. Please wait a minute and try again.",
                                  "code": "rate_limited"})
            return
        self._run(handle_api_post, parsed.path, body)


# Endpoints that cost something per call (Gemini, county lookups): limited per visitor on public deployments.
RATE_LIMITED_PATHS = {"/api/chat", "/api/property/lookup", "/api/property/search", "/api/web-search",
                      "/api/tools/calculate"}


def client_key(headers, client_ip: str) -> str:
    """Who is asking: the first X-Forwarded-For address behind a proxy (Railway, tunnel), else the socket IP."""
    fwd = (headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return fwd or headers.get("X-Real-IP") or client_ip


class RateLimiter:
    """Sliding one-minute window per visitor; config.RATE_LIMIT_PER_MIN (0 = off). In memory, per process."""

    MAX_KEYS = 10_000

    def __init__(self) -> None:
        self._hits: "OrderedDict[str, list[float]]" = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        limit = config.RATE_LIMIT_PER_MIN
        if limit <= 0:
            return True
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = [t for t in self._hits.pop(key, []) if now - t < 60]
            ok = len(hits) < limit
            if ok:
                hits.append(now)
            self._hits[key] = hits  # most recent visitor last
            while len(self._hits) > self.MAX_KEYS:
                self._hits.popitem(last=False)
            return ok


RATE_LIMITER = RateLimiter()


def _warm_demo_parcels() -> None:
    try:
        data = parcels.load_local()
        print(f"Property lookup: {len(data['rings']):,} demo-area properties loaded "
              f"(county data from {data['meta'].get('downloaded', '?')})")
    except Exception as exc:  # noqa: BLE001 — lookups will report the problem themselves
        print(f"Property lookup: demo-area file not loaded ({exc})")


class MIAServer(ThreadingHTTPServer):
    """HTTP server that never shares its port with another program.

    Python's default (allow_reuse_address) maps to SO_REUSEADDR, which on Windows lets a second program
    bind the same port with no error — e.g. a Streamlit app on 8501 — so the browser reached the wrong
    app and MIA showed "can't be reached". On Windows we bind exclusively instead.
    """
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def port_in_use(port: int) -> bool:
    """True if any program already answers on this port (IPv4 or IPv6 loopback)."""
    for family, addr in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                if s.connect_ex((addr, port)) == 0:
                    return True
        except OSError:
            continue
    return False


def open_server(host: str, port: int, tries: int = 20) -> tuple[MIAServer, int]:
    """Start on `port`, or on the next free one if another program already uses it."""
    for p in range(port, port + tries):
        nxt = f"; trying {p + 1}…" if p + 1 < port + tries else "."
        if port_in_use(p):
            print(f"Port {p} is already used by another program{nxt}")
            continue
        try:
            return MIAServer((host, p), AdvisorRequestHandler), p
        except OSError:
            print(f"Port {p} is not available{nxt}")
    if tries == 1:
        raise SystemExit(f"Port {port} is busy and --strict-port is set, so MIA won't move to another port.")
    raise SystemExit(f"No free port between {port} and {port + tries - 1}. Close other servers or use --port.")


def serve(host: str = "127.0.0.1", port: int = 8501, strict_port: bool = False) -> None:
    if (host not in LOOPBACK or config.ALLOWED_HOSTS) and not config.ADMIN_TOKEN:
        # Reachable from other machines (or through a tunnel): never leave review / pipeline open to them.
        config.ADMIN_TOKEN = secrets.token_urlsafe(18)
        os.environ["ADMIN_TOKEN"] = config.ADMIN_TOKEN  # survives config.reload_env()
        print(f"ADMIN_TOKEN was not set; generated one for this run: {config.ADMIN_TOKEN}")
    # Hosting platforms (Railway) route traffic to one exact port: fail loudly rather than move.
    server, actual = open_server(host, port, tries=1 if strict_port else 20)
    if actual != port:
        print(f"MIA is using port {actual} instead of {port}. Open the address below "
              f"(and use it in 'cloudflared tunnel --url' too).")
    port = actual
    if parcels.resolve_provider() == "local":
        # Load the demo area now (about a second) so the first photo lookup doesn't wait for it.
        threading.Thread(target=_warm_demo_parcels, daemon=True).start()
    print(f"Miami Real Estate Advisor UI running at http://{host}:{port}")
    print("Design System: Dark Soft UI Evolution (Purple + Obsidian Black + Biscayne Teal) + Thinking Orbs")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def default_port() -> int:
    """PORT from the environment (set by Railway and similar hosts), else 8501."""
    try:
        return int(os.environ.get("PORT") or 8501)
    except ValueError:
        return 8501


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Launch the Miami Real Estate Advisor Web UI.")
    parser.add_argument("--host", default="127.0.0.1",
                        help="127.0.0.1 = this computer only; 0.0.0.0 = public (hosting, e.g. Railway)")
    parser.add_argument("--port", type=int, default=None, help="default: $PORT if set, else 8501")
    parser.add_argument("--strict-port", action="store_true",
                        help="exit if the port is busy instead of moving to the next free one (use on Railway)")
    args = parser.parse_args(argv)
    serve(args.host, args.port if args.port is not None else default_port(), strict_port=args.strict_port)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
