# MIA — Miami-Dade Home & Condo Buyer Advisor

A retrieval-augmented chatbot that answers Miami-Dade home and condo buyer questions **only from audited sources**, with citations. Final project for CAI 4505C (Artificial Intelligence).

- **Florida law answers** (condo reserves/SIRS, milestone inspections, HOA records, flood disclosure, brokerage relationships, Fair Housing) from the official Florida Statutes text, cited by section.
- **Money math** (monthly payment, affordability) from calculators, never from the model's head, using the official Freddie Mac 30-year rate.
- **Guardrails** on every answer: every number must come from a source, the buyer, or a calculator; legal claims need citations; Fair Housing steering questions are redirected to objective criteria; prompt-injection text in sources is ignored.
- **Audit pipeline**: 7 gates decide what enters the knowledge base (schema, freshness, duplicates, numbers vs. Tier 1 sources, compliance, Fair Housing, golden-set eval).

> ⚠️ **Sample data:** 22 sources in `sources_local/` (including the MIAMI REALTORS® market report, CFPB guides and dashboards) are **hand-made demo files**, marked `"sample": true` in `manifest/sources.json` and labeled 🧪 in the app. The Florida Statutes, Freddie Mac rates, HUD/DBPR/Property Appraiser pages and Miami Today news are real.
>
> MIA is a class project, **not** legal, lending or real estate advice.

## Quick start

Requires Python 3.11+ (standard library + `numpy`).

```bash
pip install numpy
python run_ui.py            # buyer app at http://127.0.0.1:8501  ·  developer tools at /admin
```

It works offline right away (grounded rules mode). For natural AI answers and live web search, add a free Google AI Studio key:

```bash
cp .env.example .env        # then set GEMINI_API_KEY=... in .env (never commit .env)
```

## Checks

```bash
python -m unittest discover -s tests       # 115 tests, offline, ~1 s
python run_pipeline.py --fixtures          # 17 poisoned audit cases
python -m advisor.agent --redteam          # 31 Fair Housing / legal / prompt-injection probes
python -m advisor.agent --conversations    # 23 scripted conversation turns
python run_pipeline.py --eval              # golden retrieval eval (recall@5)
```

Results with Gemini (`gemini-flash-latest`, 2026-11-17): red-team 31/31, conversations 23/23, 21-question sweep 21/21. Sample AI answers: [`presentation/ai_mode_sample_answers.md`](presentation/ai_mode_sample_answers.md).

## Layout

```
advisor/    chatbot: routing, retrieval, tools, guardrails, system prompt, evals
audit/      7-gate audit pipeline, golden set, review CLI
ingest/     fetch, normalize, chunk, embed, source discovery
storage/    SQLite registry, hybrid BM25 index, citation graph
ui/         stdlib web server, buyer page (/) and admin page (/admin)
manifest/   38 sources with tier, license and sample flags
data/       advisor.db (audited chunks + market stats) and eval baseline
tests/      unit tests (forced offline)
```

`AGENTS.md` has the full design notes and change log.
