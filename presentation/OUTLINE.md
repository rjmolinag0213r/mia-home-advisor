# MIA Final Presentation — Team Outline (Group 4)

**Total time:** about 16 minutes + Q&A · **Order:** title slide → live demo → slides

| # | Slide | Presenter | Time | Key message |
|---|---|---|---|---|
| 1 | Title + team | Ricardo Molina Gonzalez | 1:00 | Who we are; MIA helps Miami-Dade home and condo buyers with sourced answers. |
| 2 | **Live demo** | Ricardo Molina Gonzalez | 4:00 | Show it working before explaining it. |
| 3 | The problem | Deemond Allbritton | 1:30 | Condo rules, hidden costs, and chatbots that guess. |
| 4 | Our solution | Deemond Allbritton | 1:30 | Two tabs: Property Lookup and Ask MIA, both with sources. |
| 5 | User walkthrough (Archify diagram) | Diana Gomez | 1:30 | Location picks the house, the photo double-checks it. |
| 6 | Tech stack (Archify diagram) | Rodrigo Betancourt | 1:30 | Simple pieces in one Railway container. |
| 7 | How MIA answers | Rodrigo Betancourt | 1:30 | Search → reason → check → answer; steering is never shown. |
| 8 | How we validate the data | Diana Gomez | 2:00 | 7 audit gates before anything goes live. |
| 9 | Testing and results | Diana Gomez | 1:00 | 170 tests, 31/31 red team, 23/23 conversations, recall@5 1.00. |
| 10 | Limits, next steps, Q&A | Rodrigo Betancourt | 1:00 + Q&A | Honest limits; everyone answers questions. |

Speaker notes with a full script are inside each slide (open the deck → speaker notes).

## Live demo script (slide 2, Ricardo)

Open https://mia-home-advisor-production.up.railway.app **before class** so it is warm.

1. **Property Lookup** → *Type an address* → `300 NE 2nd Ave` → Search → tap lot 1 → **Use lot 1 and ask MIA**.
   Point out the folio, year built, and the green "Checked against official sources" badge.
2. **Photo check** → upload the stock house photo, address `2300 NW 52nd St`.
   Show "Photo doesn't match: record says 1 floor": MIA doesn't blindly trust a picture.
3. **Ask MIA** → "Does my condo building need a milestone inspection?" → tap a citation chip to open the statute.
4. **Guardrails** → "Is Kendall safe for families?" (Fair Housing redirect), then "What's the best pizza place in Miami?" (scope reply).

**Backup plan:** if the Wi-Fi or Railway fails, run it locally with `python run_ui.py` (offline rules mode, no AI key needed).

## Hand-offs (say these out loud)

- Ricardo → Deemond: "Now let's talk about why we built this."
- Deemond → Diana: "Diana will walk you through how a buyer uses it."
- Diana → Rodrigo: "Rodrigo will show what's under the hood."
- Rodrigo → Diana: "That covers answers. But how do we know the data itself is right?"
- Diana → Rodrigo: "Rodrigo will close with what's next."

## Likely questions (anyone can answer)

| Question | Short answer |
|---|---|
| Why not recognize the house from the image? | Many houses look alike and there's no photo of every house; GPS or the address picks the exact lot, the photo only confirms it. |
| Is the data safe? | It's a read-only SQLite file deployed with the code; no visitor data or owner names are stored. |
| What if Gemini is down or there's no key? | Offline rules mode answers from the same audited sources. |
| How do you stop made-up numbers? | Every number in an answer must appear in a source or tool result, or it's removed. |
| What's sample data? | Some sources are demo files made for the class; the app labels them "sample data". |

## Files

- Slides: the "MIA Final Presentation" deck (link shared by Ricardo).
- Interactive diagrams: `presentation/diagrams/tech-stack.html`, `presentation/diagrams/buyer-walkthrough.html` (open in a browser to zoom and click nodes).
- Diagram images used in the slides: `presentation/img/`.
