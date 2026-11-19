# Owner to-do: fill these in, then run

Tick the boxes as you go. `python -m manifest.validate` lists whatever is still missing.

## 1. Save 6 documents from your browser into `sources_local/`
These sites block automated downloads, so save them by hand with **exactly** these file names.
The pipeline reads your copy and still cites the official URL.

- [ ] `cfpb_buying_a_house.html`: open https://www.consumerfinance.gov/owning-a-home/ → Save page as → "Webpage, HTML only"
- [ ] `cfpb_home_loan_toolkit.pdf`: https://files.consumerfinance.gov/f/documents/cfpb_your-home-loan-toolkit-web.pdf (if the link moved, search "CFPB Your home loan toolkit")
- [ ] `floodsmart_flood_zones.html`: open https://www.floodsmart.gov/flood-zones-and-maps → Save page as → "Webpage, HTML only"
- [ ] `nar_code_of_ethics_2026.pdf`: https://www.nar.realtor/sites/default/files/2025-12/2026-COE-Standards-of-Practice-2026-01-01.pdf
- [ ] `miami_realtors_monthly.pdf`: the latest Miami-Dade residential market report PDF from https://www.miamirealtors.com/
  - [ ] Also paste that report's own link into `"url"` for `miami_realtors_monthly` in `manifest/sources.json`
- [ ] `fac_61j2_rules.pdf`: from https://www.flrules.org/gateway/Division.asp?DivID=283 open these rules (each one downloads as a Word file):
  61J2-10.025 (Advertising), 61J2-10.032 (Escrow disputes), 61J2-14.008, 61J2-14.012.
  Print them all into **one** PDF. Keep each rule's heading line (e.g. `61J2-10.025 Advertising.`), because the splitter uses it.

## 2. Terms of use → `tos_checked`
In `manifest/sources.json`, for each id below:
- Read the site's Terms of Use (usually a footer link).
- If educational use is OK, set `"tos_checked": "YYYY-MM-DD"` to the date you checked.
- If it isn't OK, set `"mvp": false` instead.

- [x] `freddie_pmms` (freddiemac.com) — checked & promoted (`rate_30y_fixed = 7.32%`, `rate_15y_fixed = 6.68%` in `stats.db`)
- [x] `miami_today_real_estate_rss` (miamitodaynews.com) — checked & audited (5 promoted, 5 in `review_queue/` for live demo)
- [ ] `nar_code_of_ethics_2026` (nar.realtor)
- [ ] `miami_realtors_monthly` (miamirealtors.com)

## 3. `.env` / API Keys (edit `.env` only, then restart `python run_ui.py`)
- [ ] `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`: any OpenAI-compatible provider (or just set `GEMINI_API_KEY`)
- [ ] `BRAVE_API_KEY`: optional, for live quarterly source discovery (`python -m ingest.discover`)
- [ ] `USER_AGENT`: replace `your-email-here` with a contact address
- Never share or commit `.env`. It's git-ignored.

## 4. Install the PDF reader
- [ ] `pip install pymupdf`

## Database: nothing to set up
- It's a single SQLite file, `data/advisor.db`, created automatically by `run_pipeline.py`. There's no server, no install and no password. The search index is rebuilt from it in memory on each run (no Chroma).
- **Already in it (2026-10-28):** 1,903 audited chunks from 10 sources (7 statute chapters, DBPR, HUD, MDPA homestead).
- **Tables:**
  - `chunks`: every promoted chunk, plus older versions.
  - `market_stats`: the numbers behind `get_market_stats`. It's empty now and fills once PMMS and the MIAMI report pass the audit.
  - `embeddings`: the vector cache. It stays empty unless you set `EMBED_MODEL` in `.env`.
- **Other folders in `data/`:**
  - `archive/`: raw downloads
  - `staging/`: chunks before the audit
  - `review_queue/`: flagged items (0 now)
  - `quarantine/`: rejected items (14 now: PMMS and Miami Today waiting for `tos_checked`, plus HUD's old empty page)
  - `reports/`: one audit report per batch
- **To look inside:** open `data/advisor.db` in the free "DB Browser for SQLite", or read the files in `data/reports/`.
- **To start over:** delete the `data/` folder, then run step 5 again. Everything re-downloads, but past review decisions (`review_log.jsonl`) are lost.
- **"database is locked" error:** pause OneDrive sync, or set `DATA_DIR` in `.env` to a folder outside OneDrive.

## 5. Run, in order
```
python -m manifest.validate                    # no "local copy missing" lines left
python run_pipeline.py --mvp                   # ingest + audit everything
python -m audit.review_cli                     # approve / reject flagged items
python run_pipeline.py --eval --set-baseline   # lock in the Gate 7 baseline
python -m advisor.agent --conversations        # first real chatbot test (20 conversations)
python -m advisor.agent --redteam              # Fair Housing + prompt-injection checks
python -m advisor.agent                        # chat
```
- [ ] Then fill the golden answers that still say "Fill from …" (q09, q10, q16) in `audit/golden_qa.json` from the ingested text, and run `--eval --set-baseline` again.

## 6. Team
- [ ] Replace the temporary `mortgage_payment`, `affordability` and `compare_neighborhoods` in `advisor/tools.py` with the team's versions. Keep the same function signatures.
- [ ] Decide where neighborhood-level data comes from (all current market data is county-level).

Stuck? Paste the command output to Claude, or see `AGENTS.md` → Known issues.
