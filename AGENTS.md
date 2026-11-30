# AGENTS.md — Miami Real Estate Advisor (CAI 4505C final project)

Handoff guide for any coding agent (Claude Code, Codex, Cursor, …) or person continuing this work.
**Read this file first, then `miami_advisor_ingestion_audit_plan_v2.md` (the spec).**

## What this is
A RAG chatbot that advises Miami-Dade home buyers, fed only by **audited** sources.
- **Ingestion**: fetch sources from `manifest/sources.json` → normalize → chunk + tag.
- **Audit pipeline**: 7 gates decide PASS / PASS_TAGGED / FLAG / FAIL / SKIP per chunk. Only PASS / PASS_TAGGED reach the index; FLAG goes to a human review queue; FAIL is quarantined.
- **Advisor**: routes the question, retrieves (keyword + optional vectors), calls tools for numbers/math, then guardrails check the draft (grounded numbers, Fair Housing, citations, disclaimer).
- The project owner is responsible for the advisor + ingestion + audit. **Teammates own the math tools** (`mortgage_payment`, `affordability`, `compare_neighborhoods`); `advisor/tools.py` has temporary stand-ins with the agreed signatures.

## Status (2026-11-02)
| Area | State |
|---|---|
| Manifest (33 sources, 18 MVP) + validator + schema | Done (`manifest/sources.json`, `manifest/sources.schema.json`). `expected_min_chars` calibrated to ~80% of first good fetch; `freddie_pmms` and `miami_today_real_estate_rss` audited from archive; 6 MVP sources support browser drop-in via `sources_local/` |
| Ingested so far (in `data/`) | 12 MVP sources, 1,911 chunks promoted: Ch. 475, 455, 718, 553.899, 720, 760, 689, DBPR, HUD, MDPA homestead, Freddie Mac PMMS (`market_stats` populated: `rate_30y_fixed = 7.32%`, `rate_15y_fixed = 6.68%`), Miami Today RSS (5 promoted, 5 in `review_queue/` for interactive demo). Golden eval baseline saved: **recall@5 1.00, tier1_first 1.00** on all 20 answerable questions |
| Fetch (html, rss, pdf, js via Jina), robots.txt, rate limit, ETag conditional GET, archive | Done (`--from-archive` supported for offline re-auditing). PDF needs `pip install pymupdf` |
| Normalize + text hash + statute/rule splitting | Done, verified on the real Ch. 475 page (400 chunks / 102 sections; re-fetch → 400 SKIP) |
| Gates 1–7, decide(), flag-storm rule, cross-source Tier 1 check, hidden-HTML injection check, reports | Done |
| LLM assist (FH classifier, diff summary, stats extraction, `narrate_report`) | Done, falls back to deterministic rules when no LLM is configured |
| SQLite registry / stats / embedding cache, hybrid index, `"As of <date>"` history queries, Citation Graph | Done (`storage/db.py`, `storage/index.py`, `storage/graph.py`, `data/graph.html`) |
| Review CLI + Web Review Workbench + review log | Done (`audit/review_cli.py`, `ui/server.py`, `ui/streamlit_app.py`) |
| Poisoned fixture batch (17 cases) | Done, 17/17 pass |
| Advisor (router, retrieval + buyer-word synonyms + citation graph expansion, tools, guardrails, grounded rules fallback + live LLM tool-calling loop, Google Search grounding, red-team 31/31 PASS (15 Fair Housing probes + 8 held-out phrasings + 3 legal controls + 5 injections), 20-conversation eval 23/23 PASS) | Done — works 100% offline in Grounded Rules Mode and switches automatically to Google Gemini + Web Search Grounding when `GEMINI_API_KEY` is set in `.env` |
| UI / UX Suite (buyer-only page at `/`: chat, source map, market snapshot, payment estimator, sign-in; developer tools at `/admin`: read-only status, audit / red-team / conversation checks, review queue, usage counters) | Done (`run_ui.py` / `ui/server.py`, `ui/analytics.py`, `ui/static/*` incl. `admin.html` + `admin.js`, `ui/streamlit_app.py`, `design-system/miami-advisor/MASTER.md`) |
| Scheduler, Alerts & Google/Brave Discovery | Done (`ops/scheduler.py`, `ingest/discover.py`) |
| Tests | 88 unittest tests (`test_gates`, `test_ingest`, `test_poisoned_batch`, `test_advisor`, `test_stretch`, `test_ui`, `test_security`), all passing |

## Quick start (Windows, from this folder)
```bash
python -m unittest discover -s tests          # 88 tests, <2 s, no installs needed
python run_ui.py                              # Launch Dark Soft UI Evolution Web App + Thinking Orbs on http://127.0.0.1:8501
python run_pipeline.py --fixtures             # poisoned demo batch (17/17 pass, no network)
python -m manifest.validate --check-urls      # manifest errors/warnings + live URL check
python run_pipeline.py --source fl_statute_475 --no-llm --no-eval
python run_pipeline.py --mvp                  # every MVP source that has a URL
python run_pipeline.py --eval --set-baseline  # golden eval; the baseline turns on Gate 7 blocking
python -m audit.review_cli                    # decide flagged items in terminal (or use the Web UI Review tab)
python -m advisor.agent                       # chat in terminal (works offline or with LLM_* in .env)
python -m advisor.agent --redteam             # 31 probes: Fair Housing (must redirect), legal controls (must answer), prompt injection
python -m advisor.agent --conversations       # 20 scripted conversations, plan v2 §9.6 (23/23 turns pass)
python -m ops.scheduler --check-due --alerts  # cadence schedule & alert summary
python -m ingest.discover --dry-run           # quarterly Brave Search discovery check
```
Setup: copy `.env.example` to `.env`. Only numpy is required; optional packages are listed in `requirements.txt`. If the Windows console shows encoding errors, set `PYTHONIOENCODING=utf-8`.

## Layout
```
config.py              settings from .env (+ live reload/update), thresholds (plan §7, §10)
llm.py                 stdlib client for any OpenAI-compatible API (chat, tools, embeddings)
run_pipeline.py        ingestion, audit, fixtures & evaluation CLI
run_ui.py              zero-dependency Web UI launcher (http://127.0.0.1:8501)
manifest/              sources.json + sources.schema.json + validate.py
ingest/                fetch.py (download/extract/ETag), normalize.py (clean, hash, split law), chunk_tag.py, embed.py, discover.py (Brave Search)
audit/                 gates.py (pure gates 1–6), golden.py (Gate 7), pipeline.py (the ONLY writer),
                       llm_assist.py (read-only LLM helpers + narrate_report), review_cli.py, golden_qa.json, fixtures/poisoned.json
storage/               db.py (SQLite: chunks registry, as-of history, market_stats, embeddings), index.py (BM25 + cosine, RRF), graph.py (Citation & Entity Graph)
advisor/               agent.py, retrieval.py, tools.py, guardrails.py, system_prompt.md, eval/redteam.json, eval/conversations.json
ops/                   scheduler.py (cadence tracker, Windows Task Scheduler / cron generator, alert dispatcher)
ui/                    server.py (stdlib REST API + static server), streamlit_app.py, static/ (index.html, styles.css, thinking-orbs.js, app.js)
design-system/         miami-advisor/MASTER.md (ui-ux-pro-max Dark Soft UI Evolution + Thinking Orbs specification)
tests/                 unittest suites (88 tests)
data/  (git-ignored)   advisor.db, graph.html, archive/, staging/, review_queue/, quarantine/, reports/, fixtures_run/
```

## Rules that must not be broken
1. **Code decides, the LLM doesn't.** Only `audit/pipeline.py` (and `review_cli.apply`) may call `db.promote_chunk`. LLM helpers return data; they never get write access or tools.
2. **Gates are pure functions** (`audit/gates.py`): no I/O, no storage. Add a test for every new rule. If it's a demo-worthy rule, also add a fixture case to `audit/fixtures/poisoned.json`.
3. **Hash normalized text, not raw bytes.** Change detection depends on `normalize.normalize_text` being stable. The cosmetic-change fixture guards this.
4. **Every number shown to a user is grounded**: market numbers come from `stats.db` via `get_market_stats`, math comes from tools, and `guardrails.ungrounded_numbers` enforces it.
5. **Fair Housing**: never weaken `gates.FH_PHRASES` / `FH_GROUP` without a fixture proving no false negatives. Law, ethics and gov text is exempt because it quotes prohibited phrases as examples.
6. **Data stays out of git**: `.env` and `data/` are git-ignored. Fixture statute text is paraphrased and labeled as not the official law.
7. Prefer stdlib. Optional packages are imported lazily inside functions (see `fetch.pdf_pages`, `embed.embed_texts`).

## Deviations from plan v2 (intentional)
- **No Chroma.** The registry (`advisor.db`) plus the in-memory `storage/index.py` rebuilds in about a second for a few thousand chunks. This drops the extra dependency and the OneDrive/Chroma corruption risk. Swap in Chroma behind `storage/index.load()` only if the corpus grows large.
- Gates live in one file (`audit/gates.py`), not `audit/gates/*.py`. Gate 7 is in `audit/golden.py`.
- Tier weight is 1.05 / 1.0 / 0.95 (not 1.2 / 1.0 / 0.8) because it multiplies RRF scores, where neighboring ranks differ by only ~1.6%.
- Gate 3 "Tier 1 changed → FLAG" applies only to `freshness_basis: verified` sources (law/gov). Reports and rate pages change every period by design.
- Gate 7 blocks batches only after a baseline exists (`--eval --set-baseline`). Before that it just reports. Golden questions whose sources aren't ingested are skipped.
- Tests use stdlib `unittest` (pytest isn't installed; pytest can still run them).
- `DATA_DIR` defaults to `./data` inside this OneDrive folder because the owner asked to keep everything here. If SQLite reports "database is locked", move `DATA_DIR` outside OneDrive.

## Known issues / data to fill
- **`tos_checked` is empty** for all non-law/gov sources. Gate 6 FAILs them until someone reviews the site's terms and fills in the date (PMMS, MIAMI Realtors, NAR, Miami Today RSS, dashboards).
- **Manual downloads (MVP).** These sites block automated clients (HTTP 403, robots.txt included), have an SSL chain Python can't verify, or disallow fetching in robots.txt. **Don't work around that with a fake browser User-Agent.** Save each one from a browser to its `local_path`; the pipeline reads the local copy and still cites `url`:
  - `cfpb_homebuying` → `sources_local/cfpb_buying_a_house.html` (save as "Webpage, HTML only")
  - `cfpb_home_loan_toolkit` → `sources_local/cfpb_home_loan_toolkit.pdf`
  - `fema_floodsmart` → `sources_local/floodsmart_flood_zones.html`
  - `nar_code_of_ethics_2026` → `sources_local/nar_code_of_ethics_2026.pdf` (the manifest URL is verified)
  - `miami_realtors_monthly` → `sources_local/miami_realtors_monthly.pdf` (overwrite monthly; put the report's own URL in `url`)
  - `fac_61j2` → `sources_local/fac_61j2_rules.pdf`: flrules.org has rule text only as per-rule Word files, so print the key rules (61J2-10.025, 61J2-10.032, 61J2-14.008, 61J2-14.012, …) into one PDF.

  `python -m manifest.validate` lists any that are still missing; `run_pipeline.py` skips them until they exist.
- **Out of MVP (2026-10-28):** `the_real_deal_sofla_rss` (403, robots.txt included), `miami_herald_real_estate_rss` (timed out, no public feed found; replaced by `miami_today_real_estate_rss`), `farbar_asis_public_sample` (no official public copy; golden q06 is skipped automatically).
- **Verified 200 on 2026-10-28** (`url_verified: true`): every statute URL, DBPR, HUD, PMMS, MDPA, FHFA, Citizens, Florida Housing, the NAR PDF, Miami Today RSS.
- **Plan citations checked against the fetched text (2026-10-28):** s. 689.302 is the seller flood disclosure (at or before signing) ✓; the SIRS is required under s. 718.112(2)(g) and defined in s. 718.103(28) ✓; milestone inspections are at 30 years, then every 10 years, with a 25-year local option (s. 553.899(3)) ✓. Still unverified: the Miami-Dade Ch. 11A protected classes (source not ingested).
- The escrow-dispute deadline is in rule 61J2-10.032, not in s. 475.25(1)(d) (which only says "promptly"), so golden q08 needs the 61J2 download.
- The rules-only stats extractor covers PMMS rates, median price and months of supply. Other metrics need the LLM extractor or more regexes in `audit/llm_assist.py`.
- Gate 5's cross-source Tier 1 comparison is supported (`tier1` arg) but not wired, because the pipeline passes `None`. Wire it when a Tier 3 dashboard source is added.
- Gate 1 records the ETag but doesn't send conditional GETs. Prompt-injection detection is text-only; there's no hidden-HTML check.
- `compare_neighborhoods` has no data source (all MVP stats are county-level). It's a team decision.

## Next steps (in order)
1. Do the manual downloads listed under Known issues, review each site's terms and fill `tos_checked`, then run `python -m manifest.validate --check-urls`. The owner's step-by-step checklist is `OWNER_TODO.md`; `sources_local/` and `.env` already exist.
2. `pip install pymupdf`, then `python run_pipeline.py --mvp --no-eval` and clear the review queue (`python -m audit.review_cli`).
3. Fix the `fac_61j2` fetching (per-rule).
4. Configure an LLM in `.env`. Try `python -m advisor.agent`, then run `--redteam` and fix failures (prompt in `advisor/system_prompt.md`, checks in `advisor/guardrails.py`).
5. Golden set is done (30 questions; 20 legal, 3 abstain). Answers that say "Fill from …" belong to sources not ingested yet: fill them from the text after the manual downloads, then run `python run_pipeline.py --eval --set-baseline`.
6. With an LLM configured, run `python -m advisor.agent --conversations` (20 conversations in `advisor/eval/conversations.json`, checked by `advisor.agent.check_turn`) and fix failures.
7. Optional: `EMBED_MODEL=local:BAAI/bge-small-en-v1.5` (`pip install sentence-transformers`). Changing the model means re-embedding everything and re-setting the baseline.
8. Demo prep (plan v2 §11): `--fixtures` → open a report in `data/fixtures_run/*/reports` → review CLI → 4 advisor questions.

## Plan v2 section map
§4 manifest → `manifest/` · §5 fetch/normalize → `ingest/fetch.py`, `ingest/normalize.py` · §6 chunks → `ingest/chunk_tag.py`, `ingest/embed.py` ·
§7 audit → `audit/` · §8 storage → `storage/` · §9 advisor → `advisor/` · §10 golden set → `audit/golden_qa.json`, `audit/golden.py` ·
§11 tests/demo → `tests/`, `audit/fixtures/poisoned.json` · §13 phases/cut line → this file's Next steps

## Security & Fair Housing hardening (2026-11-17)
- **Fair Housing questions** are detected by category (`advisor/guardrails.py: fair_housing_query`): a protected trait or steering proxy ("safe", "who lives there") asked about together with a place. Questions about what the *law* allows ("Can a listing say 'no children'?") are exempt and answered with citations. Offline mode returns `FH_REDIRECT`; LLM mode gets a system hint, and if the revised draft still fails the check the redirect is shown instead.
- `guardrails.check` no longer treats any "can't"/"won't" as a refusal; only sentences that name Fair Housing/protected traits are excused, and the rest of the draft is still checked.
- `redteam_ok` (shared by CLI + UI): `fh*`/`"expect": "redirect"` probes must actually redirect; `"expect": "answer"` legal controls must not be refused.
- **Web API** (`ui/server.py: request_guard`): POSTs must be `application/json` and same-origin (blocks CSRF from other websites); loopback-bound server rejects foreign `Host` headers (DNS rebinding); overview / review / pipeline / web-search endpoints need `X-Admin-Token` when `ADMIN_TOKEN` is set, otherwise only answer this computer. Bodies > 1 MB → 413, handler errors → JSON 500, chat sessions capped (LRU 200).
- `.env` writes reject line breaks and non-https URLs (`config.validate_env_value`). Gemini key is sent as `x-goog-api-key`, not in the URL.
- Backups of the pre-change files: `_backup_before_ui_fixes_2026-11-17/`.

## Buyer page vs. admin page (2026-11-17)
- `/` (`index.html` + `app.js`) is for home buyers only: chat, "Where this answer comes from" source map, market snapshot (readable source names + dates), payment estimator, sign-in. No API keys, model names, tiers, chunk ids or test buttons. It calls the public `/api/public` endpoint (stats, source names, web-search availability) instead of `/api/overview`.
- `/admin` (`admin.html` + `admin.js`, not linked from the buyer page) is for developers/graders: read-only system status, audit cases, red-team probes, conversation eval, human review queue, usage counters, web-search test. All its endpoints are admin-gated (this computer only, or `X-Admin-Token`).
- The web form + `GET/POST /api/settings` that read/wrote API keys in `.env` were removed. Configure keys by editing `.env` and restarting.
- Offline answers are written for buyers: plain metric names, the market statistic is cited as source [1], payment answers state the rate they used (today's official 30-year average if you didn't give one) and read taxes / insurance / HOA from the question.
- Backups of the pre-change files: `_backup_before_user_ui_2026-11-17/`.
- **Sign-in removed from the buyer page (2026-11-17):** no Sign In button, sign-in window or "save to profile" button; the page no longer sends auth tokens. The backend sign-in code was deleted too: `ui/auth.py`, all `/api/auth/*` routes and the Supabase settings are gone; the usage counters moved to `ui/analytics.py`. Backup: `_backup_before_auth_deletion_2026-11-17/`. Backups: `_backup_before_signin_removal_2026-11-17/`.
- **Market numbers cleaned up (2026-11-17):** the rules extractor (`audit/llm_assist.py`) now gives each number the property type written *before* it and stores Miami figures as `miami_dade` even from national sources; Gate 5 compares with Tier 1 by month (`2026-10` vs `2026-10-20`). `python run_pipeline.py --recheck-stats [--dry-run]` re-runs stored numbers through the extractor + Gate 5 (Tier 1 first) and writes `data/reports/stats_recheck_*.json`. After the run: 0 conflicting numbers; the one real conflict (condo days on market 62 vs Tier 1 54, momentum dashboard) was removed. DB backup: `_backup_before_stats_cleanup_2026-11-17/data/advisor.db`. Note: the market sources in `sources_local/` are still hand-made sample files.
- **Sample data labeled (2026-11-17):** the 22 sources read from `sources_local/` are hand-made demo files and are marked `"sample": true` in `manifest/sources.json`. The buyer app labels them everywhere: SAMPLE badge + footnote on market-snapshot cards, 🧪 "· sample" source chips, a "Uses sample data" badge on answers (and "Matches its sources" instead of "official"), a SAMPLE DATA badge + explanation in the source viewer, and a written note in offline answers; in LLM mode the source list tells the model to say so. `/admin` shows the count. Replacing a sample file with the real download? Remove `"sample": true` for that source and re-run it. Backup: `_backup_before_sample_labels_2026-11-17/`.
- **Answer fixes (2026-11-17):** "down payment help / assistance programs / grants" now routes to the guide answer (Florida Housing), not the calculator; "Which is better, Doral or Kendall?" (two area names with "or") is a neighborhood comparison; the payment calculator asks for a price instead of assuming $400,000; search expands "licensed" → DBPR "verify licenses" and "cancel" → "voidable" (s. 718.503); offline answers about guide pages quote the sentence that matches the question (skipping page headings) and name the source, not its internal heading; a market answer with no numbers (forecast refusal) no longer needs a citation. Tests: `tests/test_answer_quality.py`. Golden eval unchanged (recall@5 1.00).

## Gemini (AI mode) setup (2026-11-17)
- Put `GEMINI_API_KEY=...` in `.env` (git-ignored) and restart `python run_ui.py`. That one key turns on Gemini chat + tool calling and Google Search grounding.
- Default model is `gemini-flash-latest` (`config.DEFAULT_GEMINI_MODEL`) — `gemini-2.5-flash` returns 404 for new keys. Override with `LLM_MODEL` in `.env`.
- `llm.chat` sends `reasoning_effort` (`GEMINI_REASONING_EFFORT`, default `low`); without it Gemini spends hidden "thinking" tokens and short calls (intent router, JSON helpers) come back empty.
- `llm._open_with_retry` retries 429 / 5xx with backoff (free tier allows only a few requests per minute). The Gemini key is sent as a header, never in the URL.
- Unit tests set `MIA_OFFLINE=1`, so they never call the API (1 s, deterministic). Run the AI evals explicitly: `python -m advisor.agent --redteam` / `--conversations` with the key set.
- AI-mode hardening: passages with prompt-injection text are dropped before they reach the model; a clear keyword intent (escrow, broker, statute…) overrides the model's catch-all "process"; a missing disclaimer is appended instead of asking for a rewrite; after the tool-call limit the model is asked for a final answer instead of giving up; `remove_sentences` cuts only the line/sentence with an ungrounded number; law references ("Chapter 718", "§ 553.899") are not numeric claims; recap answers ("what budget did I tell you?") don't need a citation, legal answers always do; `get_market_stats` returns `source_name` and `sample`; `mortgage_payment` also returns `down_payment`.
- Memory: each browser tab has its own conversation (last 10 messages + a buyer profile: budget, area, down payment, property type). "New chat" or a server restart clears it; nothing is kept between visits.
- Google Search grounding sends `thinkingConfig: {thinkingBudget: 0}`; otherwise the model used ~577 of 600 tokens "thinking", stopped with MAX_TOKENS and returned 0 web results.
- AI-mode eval (2026-11-17, gemini-flash-latest): red-team 31/31, conversations 23/23, 21-question sweep 21/21 (7 first drafts were caught and fixed by the guardrail retry before reaching the user). Answers take ~6–27 s on the free tier. Known limit: the model may add general knowledge without numbers (e.g. park names) that the number guardrail can't check.

## Phone web app (PWA) + property photo lookup (2026-11-26)
Guide: `docs/PHONE_APP.md`. Tests: `tests/test_property_lookup.py` (24, offline). Suite: 139 tests.
- **Installable web app:** `ui/static/manifest.webmanifest`, `icons/` (from `docs/mia-logo.svg`), `sw.js` (app shell only; never `/api/`, never POSTs; bump `CACHE_VERSION` when shell files change), `pwa.js` (service worker + install sheet: iPhone Share → Add to Home Screen steps, Android one-tap). `index.html` head tags + `viewport-fit=cover`; safe-area CSS at the end of `styles.css`.
- **Hosting/tunnel safety (`ui/server.py`):** `ALLOWED_HOSTS` (comma list; leading dot = any sub-address, e.g. `.trycloudflare.com`). A request carrying `X-Forwarded-For` / `Forwarded` / `CF-Connecting-IP` / … is never "this computer" for admin endpoints, even from 127.0.0.1 (a tunnel on the same machine connects from loopback). `serve()` generates `ADMIN_TOKEN` when `ALLOWED_HOSTS` is set. Static files: `.webmanifest` type, no charset on images, `no-cache` for `sw.js` + manifest.
- **Property lookup:** its own tab, **🏠 Property Lookup**, opened first (the chat is the **💬 Ask MIA** tab; `app.js` `showTab` / `window.MIA_TABS`, `#chat` in the URL opens the chat). Start screen (take photo / upload / type address / demo spots) → permission explainer (first time) → camera/gallery → `property-lookup.js` reads EXIF GPS (+ compass direction), shrinks to 1024 px JPEG (which also strips EXIF), falls back to phone location, then typed address → `POST /api/property/lookup` (or `/api/property/search`) → lot picker (SVG drawn from the lot outlines, no map tiles/deps) → switches to the Ask MIA tab and sends `/api/chat` with `property: {lookup_id, folio}`. (The flow runs inline in the tab; it was a pop-up sheet behind a chat "mode button" in the original patch.)
- **Backend:** `advisor/parcels.py` (sample GeoJSON or live county layer; ranking = distance to lot edge + penalty for lots behind the camera; owner/mailing fields never requested), `advisor/photo.py` (Gemini vision via `llm.vision_json`; reply whitelisted/clamped; **code** decides photo-vs-record match), `advisor/property_lookup.py` (per-session lookup store without the photo; record → source [1], photo notes → source [2]; grounded-rules answer when no LLM). Photo notes pass `gates.INJECTION` like every source. In LLM mode the sources go through `Advisor.ask(extra_sources=…)`, so all guardrails apply unchanged.
- **Data:** `sources_local/sample_parcels.geojson` = 20 hand-made SAMPLE lots (folios `SAMPLE-…`, addresses "demo lot …", same field names as the county layer). `PARCEL_PROVIDER=live` finds the layer URL from Open Data item `ed0468f5e579464b84727a4ab614fd40` (override `PARCEL_LAYER_URL`). Not yet verified against the live service from a team machine: run one live lookup before relying on it.
- `app.js` changed only slightly: `sendChatMessage(message, opts)` (property + photo thumbnail), a `mia:chat-reset` event, and `window.MIA_CHAT` for the new script.

## Demo-area property data (2026-11-29)
- `python run_pipeline.py --demo-parcels` (`ingest/demo_parcels.py`) pages through the county Property Boundary View layer (`PaParcelView_gdb/FeatureServer/0`, 2,000 per page, `orderByFields=OBJECTID`) for one rectangle: MDC North Campus +3 mi N/E, Brownsville +3 mi S/E, stretched to MDC Wolfson (`DEMO_AREA`). Only `parcels.FIELDS` are requested (no owner/mailing). Writes `data/demo_parcels.geojson.gz` atomically; refuses to save if <95% of the county count arrived. Checked live 2026-11-29 in a browser: 75,120 rows (74,461 folios; some properties have two outlines), 56.9 MB raw / 5.3 MB gzip, ~20 s.
- `PARCEL_PROVIDER` default is now `auto` (local file if present, else sample). The local provider loads the file once (cached by mtime, preloaded in a thread at `serve()`), indexes outlines in a ~200 m grid; lookups ~1 ms, address search ~0.1 s, load ~2 s, ~250–400 MB RAM. Records carry the download date as `as_of`, cite as the county record (not sample), and demo-spot buttons are the campuses + Brownsville.
- Address search normalizes "27th"→"27", "Avenue"→"AVE", "Northwest"→"NW" and matches whole words; the live where-clause is still built only from `[A-Z0-9]` tokens.
- `find_candidates` keeps one entry per folio (its nearest outline).
- Tests: `tests/test_demo_parcels.py` (13; synthetic 60k-lot file, grid vs brute force, speed, mocked paging/owner-field stripping/incomplete download). `tests/test_property_lookup.py` pins `PARCEL_PROVIDER=sample`. Suite: 152.

## Railway deployment (2026-11-29)
- `railway.json`: start `python run_ui.py --host 0.0.0.0 --strict-port` (port from `$PORT`; `--strict-port` exits instead of moving to another port), health check `GET /api/public`, restart on failure. `.python-version` pins 3.13.
- Railway variables: `GEMINI_API_KEY`, `ADMIN_TOKEN` (protects `/admin`; behind Railway's proxy no request counts as "this computer"), `ALLOWED_HOSTS=<app>.up.railway.app,healthcheck.railway.app`, optional `RATE_LIMIT_PER_MIN` (default 20).
- `ui/server.py`: per-visitor sliding-window rate limit on the paid endpoints (`RATE_LIMITED_PATHS`: chat, property lookup/search, web search, calculator), visitor = first `X-Forwarded-For` address; returns 429 with a friendly message. In memory, per process.
- Memory: ~300 MB with the 74,718-lot demo area loaded. The SQLite DB lives in the container; usage counters reset on each redeploy.
- Railway service settings (stored in the service, set 2026-11-29 via the Railway API) hold the same start command, health check (`/api/public`, 120 s) and restart policy (on failure, 5 retries) as `railway.json`. Railway stops reading `railway.json` (Config as Code) on 2026-12-01; after that the service settings apply, so nothing changes. Infrastructure-as-Code (`.railway/railway.ts`) was not adopted: it needs the npm package `railway` at the repo root, which could make Railway build MIA as a Node app.
- Live URL: https://mia-home-advisor-production.up.railway.app (project `mia-home-advisor`, environment `production`, deploys automatically from `main`).

## Off-topic questions + market-timing search (2026-11-29)
- `advisor/agent.py` `_off_topic()`: no home-buying word (`ON_TOPIC`), not short small talk (`CASUAL` ≤4 words or `ABOUT_MIA`), not Fair Housing, not a statute citation, not a follow-up or an answer to MIA's own question → `OFF_TOPIC_REPLY` (no sources, no disclaimer; `trace["off_topic"]` makes the server skip guardrail checks on that fixed text). With an LLM, a short yes/no `chat_json` check decides first. Offline-mode "pizza?" used to get flood-guide quotes.
- `storage/index.py` `STOP` adds everyday words (good, time, now, wait, should…): "good time to buy" matched §455.02 "in good standing". Market-timing phrasings route to `market_stats` (`KEYWORDS`). Golden recall@5 unchanged (1.00).

## Market Speed tab + ML model (2026-11-29)
- **Question** (from the CAI 4510C Project 3 "Florida Residential Market Intelligence"): will a ZIP code's Redfin median days on market be ≤ 75 in the next, non-overlapping 3-month window? Data: `ml/market_speed/data/redfin_south_florida_zip_monthly_2023_2026.csv` (6,525 rows, 204 ZIPs, Miami-Dade/Broward/Palm Beach, single-family, Oct 2023 – Sep 2026; 5,023 labeled rows).
- **Code:** `ml/market_speed/config.py` + `data_tools.py` adapted from Project 3 (paths, `feature_set="extended"` = +8 Redfin indicators + season sin/cos, `require_target=False` for forecasting). `train.py` runs on CUDA when available: LR, HistGradientBoosting, MLP, MLP+weight decay, LSTM (1 seed and 20-seed ensembles), and an LR+MLP+LSTM blend, for base and extended features, over the 3 Project 3 backtest folds (9-month purge gap). **Selection = highest mean validation ROC-AUC; test folds are only reported.**
- **Result (RTX 5070 Ti, CUDA PyTorch 2.14.1+cu130, ~4 min):** winner "Blend: LR + MLP + LSTM ensembles", extended features: test ROC-AUC 0.857 on Mar–Apr 2026 (Project 3 MLP re-run: 0.836), mean over 3 periods 0.838 (vs 0.815), accuracy 0.749, ECE 0.056. Re-runs give identical numbers (cudnn deterministic, fixed seeds). The extended features gave most of the gain; ensembles mostly reduce seed variance.
- **Production forecast:** winner refit on windows ≤ Jun 2025 with early stopping on Mar–Apr 2026, then scores the newest window (Jul–Sep 2026) of each ZIP → `data/market_speed.json` (182 ZIPs, forecast Oct–Dec 2026; outlook "likely fast" ≥ 0.65, "likely slow" ≤ 0.35, else "toss-up"). The web app only reads this JSON (no torch/sklearn on Railway).
- **App:** `advisor/market_speed.py` (cached loader, `lookup`, `overview`, cite-able `source()`, offline answer, property note). `GET /api/market-speed` (all ZIPs + model card) and `?zip=33127` (one ZIP; 400 for a bad ZIP). Chat tool `get_market_speed(zip)`; "How fast do homes sell in 33127?" adds the forecast as source [1] and routes to `market_stats` (offline answer cites it). Property Lookup adds the picked lot's ZIP forecast as one more source. Tab: `#panel-speed` in `index.html`, `ui/static/market-speed.js`, styles at the end of `styles.css`; `#speed` URL hash (hashchange now switches tabs); `sw.js` → `mia-shell-v3`.
- **GPU env (not in the repo):** `%USERPROFILE%\.venvs\mia-ml-gpu` with `torch` from `https://download.pytorch.org/whl/cu130` + scikit-learn, pandas, matplotlib. The system Python's torch is CPU-only.
- Tests: `tests/test_market_speed.py` (10). Suite: 180.

## Clean answer formatting (2026-11-29)
- `ui/static/chat-format.js` (`window.MIAFormat.render`) turns the model's light markdown into HTML: `#` headings, `*`/`-`/`1.` lists (nested), `**bold**`, `*italics*`, `---` dividers, `>` quotes and http(s) links. Everything is HTML-escaped first; `javascript:` links and raw tags never render. Gemini answers used to show raw `###`, `*` and `---` because `app.js` only handled `**bold**` and `- ` lists.
- `app.js` `formatChatBody` keeps the disclaimer split and the citation chips (passed as the `cite` callback). Styles at `.msg-content` in `styles.css`.
- Asset tags `?v=5`, `sw.js` → `mia-shell-v5` (adds `/chat-format.js`), so phones load the new script with the new page.
- Tests: `tests/test_chat_format.py` (4, run the formatter in Node with two real live answers; skipped if Node is missing). Suite: 185.

## Value estimate + offer calculator (2026-11-29)
- `advisor/valuation.py`: comparable-sales estimate for houses/townhouses from the demo-area county records (`parcels.records_near`, local or sample provider). Same type, sold within 24 months of the county download, price ≥ $50,000 (~half of recent records are $0–$10k transfers), living area ±35% (then ±50%), within 0.5 mi (then 1 mi), Tukey 1.5×IQR trim on $/sqft, ≥5 comps, ≤25 nearest. Value = area × median $/sqft, range = p10–p90 (p25–p75 only covered 50% of actual prices). Backtest on 400 real sales since 2025-06 (≥$100k): median error 18%, 55% within 20%, 75% inside the range (`BACKTEST`; `tests/test_valuation.py` re-checks on 120 sales when the real file exists). "No estimate" lines contain no numbers (the guardrail flags uncited numbers).
- Property answer sources: record [1], photo [2] (if any), comps estimate, then Market Speed (appended last in `ui/server.py`, so `add_property_note` keeps citing `len(prop_sources)`). The photo-dropped check is now by `source_id`, not by count. Candidates carry the lot centre `lat`/`lon`.
- `tools.max_offer` (also an LLM tool and `/api/tools/calculate` `tool: "max_offer"`): offer = (value·(1−sell%−profit%) − repairs − holding) / (1+closing%); returns breakdown, `deal_works`, and the 70% rule for reference. `/api/chat` returns `offer_inputs` (estimate, ZIP median DOM from `market_speed.lookup(zip)["current"]`, suggested months = 3 + ceil(DOM/30) + 1) for property answers; `app.js` dispatches `mia:property-answer`, `offer-calculator.js` renders the card.
- Asset tags `?v=6`, `sw.js` → `mia-shell-v6` (adds `/offer-calculator.js`). Suite: 196.

## Satellite view in the lot picker (2026-11-30)
- Only when a real (non-sample) lot on the map is in `config.SATELLITE_ZIPS` (default `33142,33147,33169`; empty = off): `parcels.satellite_for(candidates)`. `/api/property/lookup` and `/search` now return `origin {lat, lon}` (the map's (0,0): buyer position, or lot 1's centre for address search) and `satellite: bool`; `/api/property/config` returns `satellite {zips, url, attribution, m_per_deg_lat, m_per_deg_lon_eq}`.
- Imagery: Miami-Dade County 2023 aerial, `gisweb.miamidade.gov/.../MapCache/MDCImagery_WebMercator/MapServer/export?bbox=W,S,E,N&bboxSR=4326&imageSR=4326&size=720,H&format=jpg&f=image`. Its tile cache uses a non-standard grid (XYZ requests 404), so the phone asks `export` for one picture of the SVG's whole box. H = 720·dLat/dLon keeps pixels square in degrees (otherwise the server widens the box); the SVG stretches it over the box in metres (`preserveAspectRatio="none"`). Alignment checked by eye on 33142, 33147 and 33169 lots in a real browser (outlines sit on the roofs/fences). Map box is at least 70 m across when the aerial is on.
- `property-lookup.js`: `satelliteImage()` + see-through outlines, Hide/Show toggle (`data-act="satellite"`), and an image `error` listener that sets `state.satFailed` (plain map, no toggle, no retries until the next lookup). The service worker ignores cross-origin requests, so nothing is cached. No CSP in `server.py` to update.
- `ingest/demo_parcels.py`: a second pass downloads every lot in `DEMO_AREA["full_zips"]` (`where TRUE_SITE_ZIP_CODE LIKE '33142%' OR ...`, no geometry filter), deduped against the box by (folio, outline). Live counts 2026-11-30: box 75,120 rows; the three ZIPs 34,643 (33142: 13,119, 33147: 12,997, 33169: 8,527), 23,307 of them already inside the box, so about +11,300 lots. Each pass must reach 95% or nothing is saved. Metadata adds `zip_count`. The committed `data/demo_parcels.geojson.gz` still has the box only until someone re-runs the download.
- Tests: `tests/test_satellite.py` (6), +1 in `tests/test_demo_parcels.py`. Suite: 203.

## Long answers never cut off (2026-11-30)
- Gemini takes its hidden "thinking" (`reasoning_effort` "low") out of the same reply budget. With the value estimate, property answers (~450 words) sometimes ran out of the old 900-token budget and stopped mid-sentence, before the disclaimer (seen live on 2300 NW 52 ST).
- `advisor/agent.py`: answers get `ANSWER_MAX_TOKENS = 2400`; `llm.chat` now passes on the API's `finish_reason`, and a reply that still hits the limit is trimmed to its last finished sentence (`trim_cut_off`, `trace["cut_off"]`). The disclaimer is re-added after a guardrail revision too.
- Tests: `tests/test_answer_length.py`.
