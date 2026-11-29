# MIA Final Presentation — Team Outline (Group 4)

**Total time:** about 18 minutes + Q&A · **Order:** slides first → live demo on the real website last → Q&A

| # | Slide | Presenter | Time | Key message |
|---|---|---|---|---|
| 1 | Title + team | Ricardo Molina Gonzalez | 1:00 | Who we are; MIA helps Miami-Dade home and condo buyers with sourced answers. |
| 2 | The problem | Deemond Allbritton | 1:30 | Condo rules, hidden costs, and chatbots that guess. |
| 3 | Our solution | Deemond Allbritton | 1:30 | Three tabs: Property Lookup, Market Speed and Ask MIA. |
| 4 | User walkthrough (Archify diagram) | Diana Gomez | 1:30 | Location picks the house, the photo double-checks it. |
| 5 | Tech stack (Archify diagram) | Rodrigo Betancourt | 1:30 | Simple pieces in one Railway container; the ML model is trained offline on a GPU. |
| 6 | How MIA answers | Rodrigo Betancourt | 1:30 | Search → reason → check → answer; steering is never shown. |
| 7 | Market Speed model | Deemond Allbritton | 1:30 | GPU-trained forecast: test ROC-AUC 0.857 vs 0.836 for Project 3, chosen by validation only. |
| 8 | How we validate the data | Diana Gomez | 2:00 | 7 audit gates before anything goes live. |
| 9 | Testing and results | Diana Gomez | 1:00 | 180 tests, 31/31 red team, 23/23 conversations, recall@5 1.00. |
| 10 | Limits and next steps | Rodrigo Betancourt | 1:00 | Honest limits; "Up next: live demo". |
| 11 | **Live demo** → switch to the website, then Q&A | Ricardo Molina Gonzalez | 5:00 + Q&A | Show it working on the real site; everyone answers questions. |

Speaker notes with a full script are inside each slide (open the deck → speaker notes).

## Live demo script (slide 11, Ricardo)

Open https://mia-home-advisor-production.up.railway.app in a second browser tab **before class** so it is warm. On slide 11, say "Let's see it for real" and switch to that tab. When done, switch back to slide 11 for "Thank you · Questions?".

1. **Property Lookup** → *Type an address* → `300 NE 2nd Ave` → Search → tap lot 1 → **Use lot 1 and ask MIA**.
   Point out the folio, year built, and the green "Checked against official sources" badge.
2. **Photo check** → upload the stock house photo, address `2300 NW 52nd St`.
   Show "Photo doesn't match: record says 1 floor": MIA doesn't blindly trust a picture.
3. **📈 Market Speed** → type `33127` → show the percent chance, the Redfin numbers and the days-on-market chart → **Ask MIA what this means for me**.
4. **Ask MIA** → "Does my condo building need a milestone inspection?" → tap a citation chip to open the statute.
5. **Guardrails** → "Is Kendall safe for families?" (Fair Housing redirect), then "What's the best pizza place in Miami?" (scope reply).

**Backup plan:** if the Wi-Fi or Railway fails, run it locally with `python run_ui.py` (offline rules mode, no AI key needed; Market Speed still works because the forecasts are a file).

## Hand-offs (say these out loud)

- Ricardo → Deemond: "Deemond will start with the problem; we'll finish with a live demo."
- Deemond → Diana: "Diana will walk you through how a buyer uses it."
- Diana → Rodrigo: "Rodrigo will show what's under the hood."
- Rodrigo → Deemond: "Deemond will show the machine-learning model behind Market Speed."
- Deemond → Diana: "But how do we know the data itself is right?"
- Diana → Rodrigo: "Rodrigo will tell you what's next."
- Rodrigo → Ricardo: "Enough slides. Ricardo will show you MIA live."

## Likely questions (anyone can answer)

| Question | Short answer |
|---|---|
| Why not recognize the house from the image? | Many houses look alike and there's no photo of every house; GPS or the address picks the exact lot, the photo only confirms it. |
| Is the data safe? | It's a read-only SQLite file deployed with the code; no visitor data or owner names are stored. |
| What if Gemini is down or there's no key? | Offline rules mode answers from the same audited sources. |
| How do you stop made-up numbers? | Every number in an answer must appear in a source or tool result, or it's removed. |
| What's sample data? | Some sources are demo files made for the class; the app labels them "sample data". |
| Is the Market Speed model really better? | On the same time splits: 0.857 vs 0.836 test ROC-AUC (Mar–Apr 2026) and 0.838 vs 0.815 over 3 periods. We chose it by validation only, so the test wasn't used to pick it. Most of the gain came from 8 extra Redfin features. |
| Why train on a GPU if the data is small? | The GPU made it cheap to train 20 copies of each network (different seeds) for every option, about 4 minutes in total. |
| Does it predict my house? | No. It rates a whole ZIP code's market; a specific home's price and condition still matter. |

## Files

- Slides: the "MIA Final Presentation" deck (link shared by Ricardo), 11 slides.
- Interactive diagrams: `presentation/diagrams/tech-stack.html`, `presentation/diagrams/buyer-walkthrough.html` (open in a browser to zoom and click nodes).
- Diagram images used in the slides: `presentation/img/`; model chart: `ml/market_speed/results/figures/model_comparison.png`.
