# MIA — Miami-Dade Home & Condo Advisor (Group 4): speaker notes

## Slide 1: cover

About 1 minute. Hi everyone, we are Group 4. Introduce each teammate by name as you point to their card. One sentence on MIA: it helps people buying a home or condo in Miami-Dade by looking up a property from a photo or an address, and by answering questions with official sources. Then say: we will explain the problem and how MIA works, and finish with a live demo on the real website. Hand over to Demond.

## Slide 2: problem

About 1.5 minutes. First, why MIA matters. Card 1: after Surfside, condo buyers must check the building’s reserve study and milestone inspection, or they may pay a surprise special assessment. Card 2: the price is not the cost; flood insurance, windstorm and the tax reset after closing change the monthly payment. Card 3: general chatbots can make up numbers and can steer buyers by demographics, which is illegal under the Fair Housing Act. Closing line: buyers need answers they can verify.

## Slide 3: solution

About 1.5 minutes. MIA has three tabs, and you will see all of them in the live demo at the end. Property Lookup is the main feature: location picks the house, the photo only double-checks it. Market Speed is new: for each ZIP code, a machine-learning model trained on Redfin data forecasts whether homes will sell in 75 days or less next quarter, so a buyer knows whether to expect competition or room to negotiate. Ask MIA is the chat: every legal claim gets a numbered citation, and math always goes through a calculator, never the AI’s head. The pills at the bottom are our promise to the buyer. Hand over to Diana for the walkthrough.

## Slide 4: walkthrough

About 1.5 minutes. Walk the diagram left to right; each row is who does the work. Step 1, Find: the location decides which house it is, never the picture alone, because many Miami houses look alike. If the photo has no GPS (like a screenshot from a website), the dashed line shows the buyer types the address. Step 2, Pick: the server reads the county parcel file and Gemini compares the photo with the record. Step 3, Ask: the record and photo notes become numbered sources, the guardrails check the draft, and follow-up questions loop back. Privacy: the photo is shrunk on the phone and never stored. Hand over to Rodrigo.

## Slide 5: techstack

About 1.5 minutes. Follow the green arrows: buyer, web app, Python server, advisor agent, hybrid search, database. Everything inside the box runs in one Railway container. Why so simple: no framework means fewer moving parts and nothing to break during a demo; the database is one SQLite file that ships with the code, so every git push to main redeploys code and data together. Gemini is the only outside service, used for chat, photo vision and web search; without a key MIA still runs in an offline rules mode. Bottom right is new: the Market Speed model is trained offline on a GPU from Redfin data, and only its forecast file ships with the app, so the server needs no machine-learning libraries. The top right shows the data audit, which Diana will explain. Hand over to Demond for the model.

## Slide 6: answers

About 1.5 minutes. This is retrieval-augmented generation with a safety check at the end. 1, MIA decides what kind of question it is. 2, it searches our own audited database, not the open web. 3, Gemini drafts the answer and must use tools for any math. 4 is the important one: before the buyer sees anything, code checks that every number appears in a source or tool result, that legal claims carry a citation, and that nothing describes an area by who lives there. 5, a passing answer gets the green badge; a failing one gets one rewrite, and anything still unsupported is cut. Hand over to Diana: “That covers answers. But how do we know the data itself is right?”

## Slide 7: model

About 1.5 minutes. The question: will a ZIP code’s median home sell in 75 days or less next quarter? We started from our Machine Intelligence Project 3, which used Redfin data and compared Logistic Regression, an MLP and an LSTM. On an RTX 5070 Ti GPU we tried three upgrades: averaging 20 copies of each network trained with different random seeds, adding 8 more Redfin indicators plus the season, and blending Logistic Regression with the two networks. To stay honest, we picked the winner only by its validation score across three time periods; the test months were never used to choose. ROC-AUC measures how well the model ranks fast vs slow ZIP codes: 0.5 is a coin flip, 1.0 is perfect. The blend scored 0.857 on Mar–Apr 2026, up from 0.836. Most of the gain came from the extra features; the ensembles mainly made results steadier. Its forecast for Oct–Dec 2026 is what the Market Speed tab shows. Hand over to Diana for the data audit.

## Slide 8: data

About 2 minutes. This is how we validate the data before the chatbot can use it. Every source goes through run_pipeline.py: it fetches the page, cuts it into passages and runs 7 gates. Walk the table: 1 the page loaded and is not a paywall; 2 every passage has a date, tier and section; 3 stale pages are flagged and any change to official law waits for a person; 4 duplicates are removed; 5 every market number is re-checked against the text it came from; 6 Fair Housing language and personal information are blocked; 7 the golden test: our search must still find the right source for 24 known questions, or the update is rejected. Each passage is then promoted, sent to review, or quarantined. Be honest: some sources are sample demo files for the class, and the app labels them. Then hand over to the results slide (Diana continues).

## Slide 9: results

About 1 minute. Four numbers. 185 unit tests run in about 10 seconds and cover security, routing, citations, the property lookup, Market Speed and off-topic questions. The red team is 31 tricky prompts, like asking which area is best for a certain religion or hiding instructions inside a document; MIA handles all 31. The 23 scripted conversation turns check memory, like remembering the budget. Recall at 5 of 1.00 means our search always puts the right source in the top 5 for the 24 golden questions. Last point: every bug we fixed got a test, so it stays fixed. Hand over to Rodrigo.

## Slide 10: close

About 1 minute. Be upfront about the limits: the lookup only covers our demo area, some sources are sample files made for the class, chats are not saved, and MIA is not a lawyer or a lender. Next steps would make it a real product: the whole county, live official data, Spanish and Haitian Creole for Miami’s buyers, and saved profiles with consent. Hand over to Ricardo: “Enough slides. Ricardo will show you MIA live.”

## Slide 11: demo

About 5 minutes, then questions. Open the live site in another browser tab before class so it is warm; on this slide, say “Let’s see it for real” and switch to that tab. Backup if the Wi-Fi fails: run it on a laptop with python run_ui.py (works offline, no AI key needed). 1) Property Lookup tab, Type an address, 300 NE 2nd Ave (MDC Wolfson), Search, tap lot 1, Use lot 1 and ask MIA. Point at the folio, year built and the green “Checked against official sources” badge. 2) Upload the stock house photo with address 2300 NW 52nd St. Show “Photo doesn’t match: record says 1 floor”: MIA does not blindly trust the picture. 3) Market Speed tab: type 33127, show the percent chance, the latest Redfin numbers and the days-on-market chart, then press “Ask MIA what this means for me”. 4) Ask MIA: “Does my condo building need a milestone inspection?” Tap a citation chip to open the statute. 5) Ask “Is Kendall safe for families?” for the Fair Housing redirect, then “What’s the best pizza place in Miami?” for the scope reply. Then come back to this slide, thank the audience, and invite questions; everyone comes up for Q&A. Likely questions: why location and not image recognition (houses look alike, no photo database); is the data safe (read-only SQLite, no personal data stored); what happens without the AI key (offline rules mode); is the Market Speed model better than Project 3 (0.857 vs 0.836 test ROC-AUC, chosen by validation only).
