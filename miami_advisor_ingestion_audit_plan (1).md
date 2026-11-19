# Miami Real Estate Advisor — Ingestion + Data Audit Plan

**Scope:** Advisor chatbot (my responsibility) + data ingestion pipeline + Data Audit Agent.
**Market:** Miami-Dade County, FL. **Stack:** Python 3.11, OpenAI-compatible LLM, Chroma (or pgvector), NetworkX/Pyvis graph, Brave Search API.
**Rule #1:** Nothing reaches the production vector DB without passing the Audit Agent. Flagged items wait for human review (me).

---

## 1. Goals

1. Advisor bot answers buyer questions (neighborhood comparison, mortgage math via tools, market trends, process/compliance) with **source + as-of date** on every quantitative claim.
2. Corpus is built only from **trustworthy, versioned, audited** sources.
3. Human reviews only exceptions (flags), never the full stream.

Non-goals: financial calculators (team builds `mortgage_payment`, `affordability`, etc.), MLS member data, paywalled full-text news.

---

## 2. Architecture

```text
┌──────────────┐    ┌──────────────┐    ┌─────────────┐    ┌───────────────┐
│ sources.json │ →  │  Discovery   │ →  │   Fetch     │ →  │ Chunk + Tag   │
│  (manifest)  │    │ (Brave API)  │    │ pdf/html/   │    │ (staging/)    │
└──────────────┘    └──────────────┘    │ rss/js      │    └───────┬───────┘
                                        └─────────────┘            │
                                                                   ▼
                                                         ┌───────────────────┐
                                                         │ DATA AUDIT AGENT  │
                                                         │ 7 gates           │
                                                         └──┬──────┬──────┬──┘
                                                 PASS       │ FLAG │ FAIL │
                                                            ▼      ▼      ▼
                                                   ┌──────────┐ ┌────────┐ ┌───────────┐
                                                   │ Chroma + │ │ review │ │quarantine/│
                                                   │ graph    │ │ queue  │ │ (reason)  │
                                                   └────┬─────┘ └───┬────┘ └───────────┘
                                                        │   human approve → promote
                                                        ▼
                                                ┌────────────────┐
                                                │ ADVISOR AGENT  │  tools: search_knowledge,
                                                │ (my bot)       │  get_market_stats, mortgage_payment,
                                                └────────────────┘  affordability, compare_neighborhoods
```

Directory layout:

```text
project/
  manifest/sources.json
  ingest/discover.py        # Brave API
  ingest/fetch_pdf.py       # requests + pymupdf
  ingest/fetch_html.py      # trafilatura
  ingest/fetch_rss.py       # feedparser
  ingest/fetch_js.py        # Jina Reader (fallback Firecrawl)
  ingest/chunk_tag.py
  audit/agent.py            # Audit Agent orchestrator
  audit/gates/*.py          # one file per gate
  audit/golden_qa.json      # eval set
  storage/chroma_store.py
  storage/graph_store.py
  advisor/system_prompt.md
  advisor/tools.py
  data/staging/  data/quarantine/  data/review_queue/  data/archive/
  reports/audit_YYYY-MM-DD.md
```

---

## 3. Source Manifest (`sources.json`)

### 3.1 Schema

```json
{
  "id": "fl_statute_475",
  "name": "Florida Statutes Chapter 475",
  "url": "https://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0400-0499/0475/0475.html",
  "type": "html",                 // pdf | html | rss | js
  "tier": 1,                      // 1 law/official, 2 news/industry, 3 brokerage/blog
  "category": "law",              // law | ethics | contract | market | news | textbook | gov
  "geo": "florida",               // florida | miami-dade | national
  "cadence": "quarterly",         // daily | weekly | monthly | quarterly
  "chunking": "by_section",       // by_section | by_heading | by_page | by_article
  "license": "public_domain",     // public_domain | open | rss_summary_only | licensed
  "numeric": false,               // true → Gate 5 cross-check applies
  "brave_query": "site:leg.state.fl.us chapter 475 real estate",
  "notes": "Key sections: 475.01, 475.278, 475.25"
}
```

### 3.2 Source list (fill URLs from the verified library already compiled)

| id | tier | type | category | cadence | license |
|---|---|---|---|---|---|
| fl_law_book_pdf (Ch.475 + 61J2 booklet) | 1 | pdf | law | quarterly | public_domain |
| fl_statute_475 | 1 | html | law | quarterly | public_domain |
| fl_statute_455 | 1 | html | law | quarterly | public_domain |
| fl_statute_718 (condos) | 1 | html | law | quarterly | public_domain |
| fl_statute_720 (HOA) | 1 | html | law | quarterly | public_domain |
| fl_statute_760 (fair housing) | 1 | html | law | quarterly | public_domain |
| fac_61j2 (FREC rules) | 1 | html | law | quarterly | public_domain |
| sb4d_milestone_sirs | 1 | html/pdf | law | quarterly | public_domain |
| dbpr_frec_portal | 1 | html | gov | quarterly | public_domain |
| hud_fair_housing | 1 | html | law | quarterly | public_domain |
| cfpb_mortgage_guides | 1 | html/pdf | gov | quarterly | public_domain |
| nar_code_of_ethics_2026 | 1 | pdf | ethics | quarterly | open |
| farbar_asis_public_sample | 1 | pdf | contract | quarterly | open (sample only) |
| miami_realtors_public_reports | 1 | pdf/html | market | monthly | open |
| miami_dade_property_appraiser | 1 | html | gov | monthly | public_domain |
| fhfa_hpi / freddie_pmms (rates) | 1 | html | market | weekly | public_domain |
| pbp_real_estate_dashboard | 3 | js | market | monthly | open |
| momentum_realty_dashboard | 3 | js | market | monthly | open |
| miami_herald_real_estate_rss | 2 | rss | news | daily | rss_summary_only |
| the_real_deal_sofla_rss | 2 | rss | news | daily | rss_summary_only |
| sfbj_real_estate_rss | 2 | rss | news | daily | rss_summary_only |
| dearborn_principles_48 | 2 | pdf (owned copy) | textbook | once | licensed |
| dearborn_exam_manual_48 | 2 | pdf (owned copy) | textbook | once | licensed |
| dearborn_finance_16 | 2 | pdf (owned copy) | textbook | once | licensed |
| dearborn_investment | 2 | pdf (owned copy) | textbook | once | licensed |

Gated (listed, NOT crawled): Florida Realtors member forms, MIAMI Realtors member MLS stats. Advisor must say “members-only data; public summary used instead.”

---

## 4. Fetch Routing

| type | library | notes |
|---|---|---|
| pdf | `requests` + `pymupdf` | Store raw PDF in `data/archive/<id>/<hash>.pdf`; extract text per page; keep page numbers. |
| html | `trafilatura` (`include_tables=True`) | For statutes, split on `§` / section anchors before chunking. |
| rss | `feedparser` | Store title, summary, link, published. Never fetch article body. |
| js | Jina Reader `https://r.jina.ai/<url>` → markdown; fallback Firecrawl | Only for 3–5 dashboards. |
| discovery | Brave Search API | Monthly per `brave_query`; new URL not in manifest → review queue (never auto-added). |

Every fetch writes a `FetchRecord`:

```json
{"source_id","url","fetched_at","http_status","content_type","bytes","sha256","text_len","pages","fetcher"}
```

---

## 5. Chunk + Tag Spec

- **Size:** law/contract 400–700 tokens by section; textbooks 500–800 by heading; market reports by page/table; news = one chunk per RSS item.
- **Required metadata on every chunk:**

```json
{
  "chunk_id": "fl_statute_475::475.278::p3",
  "source_id": "fl_statute_475",
  "url": "...",
  "tier": 1,
  "category": "law",
  "geo": "florida",
  "section": "475.278",
  "title": "Authorized brokerage relationships",
  "as_of": "2026-10-01",
  "fetched_at": "2026-10-24T03:00:00Z",
  "version": 3,
  "hash": "sha256:...",
  "license": "public_domain",
  "numeric": false
}
```

- Chunks go to `data/staging/<batch_id>/` as JSONL. Nothing is embedded yet.

---

## 6. Data Audit Agent

### 6.1 Role
Independent agent. Reads staging only. Decides `PASS | FLAG | FAIL` per chunk and per source batch. Writes report. Only `PASS` is promoted automatically; `FLAG` → `data/review_queue/` for human decision; `FAIL` → `data/quarantine/`.

### 6.2 Decision policy
- Any gate `FAIL` → chunk FAIL.
- Any gate `WARN` → chunk FLAG (human review).
- Batch-level: if Gate 7 (eval) regresses → **block entire batch** promotion, FLAG batch.
- Tier 1 law change detected (Gate 3 hash diff) → FLAG batch with diff; never silent overwrite.

### 6.3 Gates

| # | Gate | Check | FAIL | WARN |
|---|---|---|---|---|
| 1 | Fetch integrity | status 200; content-type matches type; `text_len ≥ 500` (pdf/html), pages > 0; no paywall/login boilerplate regex (`sign in`, `subscribe to continue`, `members only`) | status ≠ 200, empty text, paywall match | text_len between 500–1500 for a doc expected > 5k |
| 2 | Schema completeness | all required metadata fields present & typed; `tier ∈ {1,2,3}`; `as_of` ISO date; law chunks have `section` | missing field | `as_of` inferred rather than parsed from document |
| 3 | Freshness & versioning | `as_of` age ≤ cadence × 1.5; `sha256` vs last promoted version | — | stale beyond cadence; **hash changed on Tier 1** (law/contract) → attach unified diff |
| 4 | Dedup / drift | exact hash dup; near-dup cosine > 0.97 (same embedding model as prod) | exact dup of promoted chunk (skip) | near-dup across different tiers → keep higher tier, flag lower |
| 5 | Numeric sanity (`numeric: true`) | extract median price, closed sales, inventory, DOM, months supply; range checks (price > 0, months supply 0–36, DOM 0–730); cross-source tolerance ±10% vs Tier 1 (MIAMI Realtors) | non-parseable numbers in a stats doc | > ±10% disagreement → flag, mark Tier 1 as truth |
| 6 | Compliance | Fair Housing steering lexicon (protected-class + locality qualifiers); PII regex (emails, phones, SSN-like); license check (rss_summary_only must have no body > 600 chars; `licensed` textbooks only from local owned path) | PII in Tier 3 content, paywalled full text | steering term in news/brokerage text (keep but tag `fh_review`) |
| 7 | Retrieval eval | build temp index (prod + staging), run `golden_qa.json` (~30 Q); metrics: recall@5 ≥ 0.85, citation-accuracy ≥ 0.90, Tier-1-first for legal Qs ≥ 0.95 | any metric below threshold → block batch | metric dropped > 5 pts but still above threshold |

### 6.4 Tools exposed to the Audit Agent

```python
validate_fetch(record) -> GateResult
validate_schema(chunk) -> GateResult
hash_diff(source_id, new_hash, new_text) -> {changed: bool, diff: str}
near_dup(chunk, threshold=0.97) -> [chunk_id]
extract_stats(text) -> {median_price, closed_sales, inventory, dom, months_supply}
cross_check_stats(stats, tier1_stats, tol=0.10) -> GateResult
compliance_scan(text, license) -> GateResult
run_eval(temp_index, golden_qa) -> {recall5, cite_acc, tier1_first}
promote(batch_id, chunk_ids)        # staging -> Chroma + graph
flag(chunk_id, reason, evidence)    # -> review_queue
quarantine(chunk_id, reason)        # -> quarantine
write_report(batch_id)              # -> reports/audit_<date>.md + .json
```

### 6.5 Audit Agent system prompt (draft)

```text
You are the Data Audit Agent for a Miami real estate knowledge base.
You never write to production directly; you only call promote/flag/quarantine.
For each staged batch: run gates 1–7 in order using the tools. Apply the decision
policy strictly: FAIL on any hard failure, FLAG on any warning, block the batch
on eval regression or Tier-1 content change. Prefer flagging over guessing.
Every decision must include: gate, rule triggered, evidence snippet, and the
recommended human action. Produce the report with write_report at the end.
```

### 6.6 Human review flow (you)
1. Open `data/review_queue/<batch>/` → each item has `reason`, `evidence`, `diff` (if law change), and a one-click `decision: approve|reject|edit_tags`.
2. `approve` → `promote()`; `reject` → `quarantine()`; `edit_tags` → re-run Gate 2 then promote.
3. Report summary emailed/Slacked only when: Tier 1 change, stat conflict, or eval block.

### 6.7 Report format (`reports/audit_YYYY-MM-DD.md`)

```markdown
# Audit – batch 2026-10-24-03
Sources: 25 | Chunks: 1,842 | PASS 1,790 | FLAG 48 | FAIL 4
## Blocks
- none
## Tier-1 changes
- fac_61j2: 61J2-10.025 advertising text changed (diff attached)
## Stat conflicts
- pbp_dashboard median condo price $412k vs MIAMI $455k (−9.5%) → WARN
## Eval
recall@5 0.91 | cite_acc 0.94 | tier1_first 0.97
```

---

## 7. Storage

- **Chroma collection `miami_re`**: embeddings + full metadata; `where` filters on `tier`, `category`, `geo`, `as_of`.
- **Versioning**: old chunk versions kept with `superseded_by`; retrieval default `latest=True`, but “as of <date>” questions can query history.
- **Graph (NetworkX → Pyvis)**: nodes = Source, Document, Section, Entity (neighborhood, statute §, contract clause, metric); edges = `cites`, `supersedes`, `defines`, `reports_metric_for`. Rebuilt after each promotion; exported `graph.html`.

---

## 8. Advisor Agent — contracts

### 8.1 Retrieval priority
1. Tier 1 law/contract/official stats → 2. Tier 2 textbooks/news → 3. Tier 3 brokerage. Legal questions must cite Tier 1 or say none found.

### 8.2 Tool contracts (team-owned math; I only call them)

```python
search_knowledge(query, filters={tier, category, geo, as_of_min}) -> [chunk]
get_market_stats(area, metric, period) -> {value, source, as_of}
mortgage_payment(price, down_pct, rate, term_yrs, taxes, insurance, hoa) -> {...}
affordability(income, debts, down, rate, dti_max) -> {...}
compare_neighborhoods(a, b, metrics[]) -> table
```

### 8.3 System prompt essentials
- Persona: professional Florida advisor; **qualify-then-advise** (ask 2–3 questions: budget/down payment, timeline, condo vs SFH / must-haves).
- Never compute money in-text; always call tools.
- Every number → `(source, as-of date)`.
- Disclaimer: not a licensed agent, lender, or attorney; verify with licensed professionals.
- Fair Housing: never characterize areas by protected classes; redirect to objective metrics.
- If data is members-only/gated: say so and use public summary.

---

## 9. Schedules

| Job | Cadence | Window |
|---|---|---|
| RSS news fetch + audit | daily | 03:00 ET |
| Rates (PMMS) | weekly (Thu) | 14:00 ET |
| Market stats (MIAMI, PBP, Momentum, appraiser) | monthly (day after MIAMI release) | 04:00 ET |
| Statutes, FAC, NAR Code, contracts, Brave discovery | quarterly (Jan/Apr/Jul/Oct 1) | 02:00 ET |
| Golden eval only | weekly | Sunday |

---

## 10. Golden Eval Set (`golden_qa.json`) — starter

| # | Question | Expected source tier/section |
|---|---|---|
| 1 | What is a transaction broker in Florida? | T1 §475.01 |
| 2 | Which disclosure is required before showing property? | T1 §475.278 |
| 3 | What does SB 4-D require for 3+ story condos? | T1 Ch.718 / SB 4-D |
| 4 | Inspection period default in FAR/BAR AS IS? | T1 ASIS contract |
| 5 | Can an agent describe a neighborhood as “family-friendly”? | T1 Ch.760 / NAR Art.10 |
| 6 | Miami-Dade median condo price last month? | T1 MIAMI report, as-of |
| 7 | Months of inventory single-family Miami-Dade? | T1 MIAMI report |
| 8 | What is escrow dispute procedure for brokers? | T1 61J2-14 |
| 9 | NAR Article 1 duty? | T1 NAR Code |
| 10 | Difference between fixed and ARM? | T2 Dearborn Finance |
| … | up to 30 | |

Acceptance: recall@5 ≥ 0.85, citation accuracy ≥ 0.90, Tier-1-first on legal ≥ 0.95.

---

## 11. Phased Build Plan

| Phase | Tasks | Done when |
|---|---|---|
| **0 Setup** (1–2 d) | repo, `.env` (BRAVE_API_KEY, LLM key), `sources.json` with all 25 entries, Chroma local | manifest validates |
| **1 Fetchers** (3–4 d) | pdf/html/rss/js fetchers, FetchRecord, archive raw files | all Tier 1 sources fetched to staging |
| **2 Chunk + Tag** (2 d) | section-aware splitting, metadata, JSONL staging | 100% chunks pass Gate 2 locally |
| **3 Audit Agent** (4–5 d) | gates 1–6, tools, decision policy, report, review queue | first batch audited, flags reviewed by me |
| **4 Eval gate** (2 d) | golden_qa.json (30 Q), Gate 7, thresholds | baseline metrics recorded |
| **5 Storage + graph** (2 d) | promote → Chroma + graph, versioning | graph.html renders Tier 1 sources |
| **6 Advisor** (3–4 d) | system prompt, tool wiring, qualify-then-advise flow, disclaimers | 20 scripted conversations pass |
| **7 Schedules + alerts** (1–2 d) | cron/Scheduled Tasks, email/Slack on blocks | one full unattended cycle |
| **8 Hardening** (ongoing) | Brave discovery → review queue, add sources, expand eval to 60 Q | monthly audit report clean |

---

## 12. Open decisions for me
- Chroma vs pgvector (start Chroma; migrate if > 1M chunks).
- Jina vs Firecrawl for dashboards (start Jina free tier).
- Alert channel: email vs Slack.
