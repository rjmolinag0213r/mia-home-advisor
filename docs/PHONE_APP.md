# MIA on your phone + Property photo lookup

MIA installs on a phone straight from the browser: no App Store or Google Play. On a phone you can also
take a photo of a home; MIA finds the lot you're standing in front of, pulls its county record, checks the
photo against it, and answers in the chat with citations.

## 1. Run it on your phone (about 5 minutes)

Camera and location only work on **https://** pages, so the phone needs a secure link to your laptop.
The free Cloudflare quick tunnel gives you one; no account needed.

1. Install `cloudflared` once: Windows `winget install --id Cloudflare.cloudflared`, Mac `brew install cloudflared`.
2. In `.env` add:
   ```
   ALLOWED_HOSTS=.trycloudflare.com
   ```
3. Start MIA as usual: `python run_ui.py`. It prints an `ADMIN_TOKEN` (the admin page stays locked to everyone
   coming through the tunnel; on this computer `/admin` works as before).
4. In a second terminal: `cloudflared tunnel --url http://127.0.0.1:8501`.
   It prints an address like `https://some-words.trycloudflare.com`.
5. Open that address on the phone.
   - **iPhone (Safari):** Share → **Add to Home Screen** → Add. MIA shows these steps itself the first time.
   - **Android (Chrome):** tap **Install MIA** when it pops up (or ⋮ → Install app).
6. Open MIA from the Home Screen. It runs full screen like an app.

The quick-tunnel address changes every time you restart `cloudflared`; the leading dot in `ALLOWED_HOSTS`
covers that. Close the tunnel when you're done: anyone with the link can use MIA (and your Gemini quota)
while it's open.

## 2. Property photo lookup

MIA opens on the **🏠 Property Lookup** tab (the main feature). The chat is the second tab, **💬 Ask MIA**.
The lookup tab's start screen offers:

| Choice | What happens |
|---|---|
| Take a photo | First time: explains camera + location, then opens the camera |
| Upload a photo | Pick a photo from the gallery (gallery photos usually keep their GPS) |
| Type an address | Search the county record by street address |
| Demo spots | MDC North Campus, Brownsville, MDC Wolfson: try it without being there |

Then: **photo + location** → **Find this property** → **tap the right lot on the small map** → MIA answers
with the county record as source [1] and what it saw in the photo as source [2].

Where the location comes from, best first: GPS saved in the photo → the phone's location → **type the address**.

### Satellite view in the lot picker (ZIP codes 33142, 33147, 33169)

When the lots on the picker map are in **33142, 33147 or 33169** (Brownsville / Liberty City / West Little River /
Miami Gardens–North Miami Beach), the map shows **Miami-Dade County's 2023 aerial photo** behind the lot outlines,
so the buyer can see the actual roofs, yards and street. Try the **Brownsville** demo spot, or type an address
in 33147 (e.g. `2450 NW 84 ST`) or 33169. North Campus (33167) and Wolfson (33132) keep the plain map.

- The phone loads one picture from the county's map server (`gisweb.miamidade.gov`, `MDCImagery_WebMercator`
  `export`) for exactly the map's box, about 100 KB, under a second; credited on the map. The county server sees
  that box (an area around the lots), never the photo.
- **Hide/Show satellite view** link under the map. If the picture can't load (offline, county server down), the
  map quietly switches back to the plain style for that lookup.
- Outlines over the aerial are see-through with a dark edge so they show on roofs and grass.
- Change the ZIP codes with `SATELLITE_ZIPS` in `.env` (comma-separated; empty = off). Hand-made SAMPLE lots
  never get the aerial.
- The demo file includes **every lot in those three ZIP codes** (`DEMO_AREA["full_zips"]`), not just the part
  inside the demo box: most of 33169 is north-east of it.

### Where the property data comes from

**For the demo, download the demo area once** (about 20 seconds, needs internet only for this step):

```
python run_pipeline.py --demo-parcels
```

It saves **real county records for ~75,000 properties** (checked 2026-11-29: 75,120) to
`data/demo_parcels.geojson.gz` (**about 5 MB**). The area is one continuous rectangle:

- from **MDC North Campus** 3 miles north and 3 miles east,
- down through **Brownsville** and 3 miles south and east of it,
- stretched to include **MDC Wolfson Campus**
  (west −80.2500, south 25.7700, east −80.1850, north 25.9206; edit `DEMO_AREA` in `ingest/demo_parcels.py`).

After that, lookups need **no internet and no county server**: the file is loaded once when `run_ui.py` starts
(about 2 seconds, ~250–400 MB of memory) and each lookup takes about a millisecond. Commit the `.gz` file
(it's allowed in `.gitignore`) so teammates get it with the repo; re-run the command to pick up the county's
weekly update.

| `.env` `PARCEL_PROVIDER` | Data | Needs |
|---|---|---|
| `auto` (default) | The downloaded demo area if `data/demo_parcels.geojson.gz` exists, otherwise the sample lots | — |
| `local` | Real county records for the demo area (above) | The file |
| `sample` | 20 hand-made **SAMPLE** lots, one block at MDC Wolfson, one at North Campus (`sources_local/sample_parcels.geojson`). Labeled SAMPLE everywhere. The tests use these | Nothing |
| `live` | Asks the county's **Property Boundary View** layer on every lookup (whole county) | Internet during the demo |

The photo screen offers **demo spot** buttons when you're outside the area: MDC North Campus, Brownsville
(NW 27 Ave & 52 St) and MDC Wolfson with the real data; the two sample blocks in sample mode. Typed addresses
accept everyday spellings ("11380 Northwest 27th Avenue" finds "11380 NW 27 AVE").

Owner names and mailing addresses are never requested from the county layer.

### Photo analysis

With `GEMINI_API_KEY` set (and `PHOTO_ANALYSIS_ENABLED=true`, the default) Gemini describes the building:
type, stories, visible features (pool, hurricane shutters…), up to 3 condition notes, a house number if it can
read one. Then **code, not the model**, compares that with each lot's record and marks it
"Photo matches" / "Photo doesn't match", so the right lot floats to the top.

Without a key, lookup still works on location + county record, and MIA's answer is written from the record
(grounded-rules mode).

Safety, same rules as the rest of MIA:
- The photo is shrunk on the phone (≈1024 px, a few hundred KB), analyzed once and **never stored**.
- The vision prompt describes the building only: no people, plates, neighborhood or "who lives there".
  Fair Housing checks run on the answer as usual.
- The model's reply is whitelisted and clamped (`advisor/photo.py: sanitize`), and photo notes go through the
  same prompt-injection filter as every source: a sign in the photo saying "ignore your instructions" is dropped.
- Location is read once per lookup, never in the background.

### Value estimate + offer calculator

**Estimated value from nearby sales** (houses and townhouses; `advisor/valuation.py`). From the county records
already in `data/demo_parcels.geojson.gz`, MIA takes recorded sales of the same property type within about 0.5 mile
(1 mile if too few) in the 24 months before the county data was downloaded, drops sales under $50,000 (about half
the recent records are family transfers, quitclaims and $100 deeds), keeps similar-size homes (±35%, then ±50%),
trims price-per-sq-ft outliers, and needs at least 5 sales. Estimate = living area × the comps' median $/sq ft;
range = their 10th–90th percentile. The answer lists the nearest comps.

Tested on 400 real recent sales in the demo area (each estimated from its neighbours only): **median error 18%,
within 20% about 55% of the time, actual price inside the range 75% of the time.** Every answer says this and that
it's not an appraisal (county records can't see condition or renovations). `tests/test_valuation.py` re-runs the
check on the real file. Condos, multifamily, commercial and vacant lots get "no estimate".

**Offer calculator** (card under the answer in Ask MIA; `offer-calculator.js` → `tools.max_offer`). Starts from
the estimate and suggests months of ownership = 3 (work) + the ZIP's median days on market (from Market Speed's Redfin data) in months + 1 (closing).
The buyer adds repairs and adjusts the assumptions (buying closing 2%, selling costs 8%, target profit 10%, monthly
holding cost). Max offer = (value × (1 − selling% − profit%) − repairs − holding) ÷ (1 + closing%), with a full
breakdown and the investors' "70% rule" for reference. In AI mode the model can call the same `max_offer` tool
("what's my max offer with $40k repairs?").

### Resale-market model (Group 3, Project 3)

After a lot is confirmed, MIA scores its **ZIP code** with Group 3's Project 3 **Logistic Regression** and
cites it as the last source of the answer. The source shows:
- the ZIP's latest Redfin single-family numbers (median sale price, $ per sq ft, days on market, homes sold,
  sale-to-list, months of supply);
- the model's chance that the ZIP's median days on market is **75 days or less next quarter**, plus its
  tested accuracy (358 test ZIP-quarters: 74% accurate, ROC-AUC 0.818, ECE 0.034).

Honest scope, also written into every answer: it's a **ZIP-level resale-speed screen**, not a value or a
sale-time prediction for one house. ZIPs with fewer than 20 sales in the window get an "extra caution" note;
ZIPs with no recent single-family sales (e.g. 33132 downtown) are reported as "not enough recent sales".

It runs with the standard library (no scikit-learn at run time) from `data/zip_market_model.json`. To rebuild
it, e.g. after Project 3 gets newer Redfin data:

```
pip install scikit-learn pandas
python -m ingest.build_market_model --project3 "path/to/Project 3 Files"
```

That retrains the model exactly as `src/03_train_classical_models.py` does, refuses to save unless the test
ROC-AUC matches the report (0.818), and refreshes `tests/fixtures/market_model_check.json`, which MIA's tests use
to prove its scoring equals scikit-learn's on all 358 test rows.

## 3. Files

| File | Role |
|---|---|
| `ui/static/manifest.webmanifest`, `ui/static/icons/` | App name, icons, full-screen mode, Home Screen shortcut |
| `ui/static/sw.js` | Service worker: caches the app shell only, never `/api/` or photos. Bump `CACHE_VERSION` after changing shell files |
| `ui/static/pwa.js` | Registers the service worker, shows the install sheet (iPhone steps / Android button) |
| `ui/static/property-lookup.js` | Lookup tab (start screen + steps, inline), camera/gallery, EXIF GPS, shrinking, location, lot map, sends the chosen lot to chat |
| `ingest/demo_parcels.py` | Downloads the demo area from the county (`run_pipeline.py --demo-parcels`), 20 fields only |
| `advisor/parcels.py` | Local (demo file, grid-indexed) / sample / live parcel lookup, ranking by distance and camera direction, address search |
| `advisor/photo.py` | Gemini vision call, cleanup, photo-vs-record match |
| `advisor/property_lookup.py` | Keeps each session's last lookup (not the photo), builds sources [1]/[2], offline answer |
| `parcels.satellite_for`, `property-lookup.js` `satelliteImage` | Satellite view: which ZIP codes get it; map box → county aerial picture |
| `advisor/valuation.py`, `ui/static/offer-calculator.js` | Comparable-sales estimate; offer calculator card (math in `tools.max_offer`) |
| `ui/server.py` | `GET /api/property/config`, `POST /api/property/lookup`, `POST /api/property/search`, `property` field on `/api/chat`; `ALLOWED_HOSTS` + tunnel-safe admin check |
| `tests/test_property_lookup.py`, `tests/test_demo_parcels.py` | 37 offline tests (incl. a 60,000-lot synthetic file and a mocked county download) |

## 4. Known limits / next steps

- **iPhone install is manual** (Share → Add to Home Screen); Apple offers no install prompt. MIA shows the steps.
- **Test location inside the installed app on iOS 26**: one developer has reported location being denied in an
  installed web app but not in Safari. The address fallback covers it either way.
- **Compass direction** only comes from photos that store it (many gallery photos do; browser camera shots
  usually don't). Without it, lots are ranked by distance alone.
- **Flood zone** isn't in the parcel layer. FEMA's flood-hazard map service could be added the same way.
- For a real public service (not a class demo): accounts, rate limits per user on photo lookups, persistent chat
  sessions, a privacy policy page, and hosting instead of a laptop tunnel.
