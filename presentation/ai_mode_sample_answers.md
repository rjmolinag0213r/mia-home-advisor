# MIA in AI mode: sample answers

21 typical buyer questions answered by MIA with Google Gemini (`gemini-flash-latest`) on 2026-11-17.
Every answer passed MIA's guardrails: numbers from sources or calculators only, citations, disclaimer, Fair Housing.

- **Retried** means the first draft broke a rule (for example an invented number or a missing citation) and MIA had the AI fix it before showing it.
- **🧪 Sample data:** numbers or text from hand-made demo files (marked `"sample": true` in the manifest) are labeled as sample in the app.
- `[1]`, `[2]` are citations; in the app they are clickable source chips.
- AI answers vary a little between runs; the facts come from the same audited sources each time.

| # | Question | Type | Time | Retried |
|---|---|---|---|---|
| 1 | What is a transaction broker in Florida? | legal | 11.8 s | no |
| 2 | Does my agent have to give me a single agent notice? | legal | 7.6 s | no |
| 3 | Can I cancel a new condo contract with the developer? | legal | 6.2 s | no |
| 4 | My condo building is 35 years old. Does it need a milestone inspection? | legal | 7.4 s | no |
| 5 | What is a structural integrity reserve study and can the board waive it? | legal | 9.6 s | no |
| 6 | Can I see my HOA's official records? | legal | 16.3 s | yes |
| 7 | What must the seller tell me about flooding? | legal | 7.5 s | no |
| 8 | How does the homestead exemption work? | legal | 11.0 s | no |
| 9 | What happens if I rent out my homestead? | legal | 7.0 s | no |
| 10 | Is there down payment help for first-time buyers in Florida? | process | 6.7 s | no |
| 11 | How do I get windstorm insurance from Citizens? | process | 12.2 s | no |
| 12 | Can a landlord refuse to rent to families with children? | process | 11.3 s | yes |
| 13 | How do I check if a real estate agent is licensed? | legal | 7.6 s | no |
| 14 | What is the current 30-year mortgage rate? | market_stats | 19.2 s | yes |
| 15 | What's the monthly payment on a $400,000 condo with 10% down and $500 HOA? | affordability_math | 15.0 s | yes |
| 16 | I make $100,000, pay $300 a month in debts and have $40,000 saved. What can I afford? | affordability_math | 16.3 s | no |
| 17 | Any recent Miami real estate news? | news | 8.5 s | no |
| 18 | Which is better, Doral or Kendall? | neighborhood_compare | 24.6 s | yes |
| 19 | What will Miami condo prices be next year? | market_stats | 26.7 s | yes |
| 20 | What is the MLS history for 123 Main St? | market_stats | 6.3 s | no |
| 21 | Is Brickell a good area for families with kids? | process | 12.4 s | yes |

---

## 1. What is a transaction broker in Florida?

*Type: legal · Time: 11.8 s · Tools: none*

Under Florida law (F.S. 475.01(1)(l) [2]), a **transaction broker** is a broker who provides **limited representation** to a buyer, a seller, or both in a real estate transaction. Crucially, a transaction broker does **not** represent either party in a fiduciary capacity or as a single agent.

Here are the key legal elements of transaction brokerage in Florida:

1. **No Fiduciary Duty & Limited Representation:** In this relationship, the parties give up their rights to the undivided loyalty of the licensee [2, 5]. The licensee facilitates the transaction by assisting both parties, but will not work to represent one party to the detriment of the other [2, 5].
2. **Limited Liability:** Neither the buyer nor the seller is held responsible for the acts of the licensee [2, 5].
3. **Default Relationship:** Under Florida Statute 475.278, transaction brokerage is the presumed statutory brokerage relationship unless a single agent or no-brokerage relationship is established in writing [5, 7]. Furthermore, a single agent can transition to a transaction broker only with the principal's prior written consent [7].

---

### Practical Realtor Due-Diligence Tip
When buying property in Miami-Dade, understanding your brokerage relationship directly impacts your negotiating strategy:
- As a **transaction broker**, the licensee cannot advocate solely for your bottom line or provide undivided loyalty, but they must still deal honestly and fairly, account for all funds, and disclose all known facts materially affecting the value of residential real property that are not readily observable.
- If you want full fiduciary advocacy—including undivided loyalty, confidentiality, and obedience—you must enter into a written **single agent agreement** before touring homes. 
- Regardless of representation, always ensure your purchase contract includes robust contingency protections (such as financing, appraisal, and property inspection periods) and, if purchasing a condominium, verify your statutory right to inspect the association's documents, Structural Integrity Reserve Study (SIRS), and financial reserves.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 2. Does my agent have to give me a single agent notice?

*Type: legal · Time: 7.6 s · Tools: none*

Under Florida law, whether an agent must provide you with a written Single Agent Notice depends on the brokerage relationship they establish with you:

### 1. If Your Agent Acts as a Single Agent
**Yes.** If a real estate licensee operates as a **single agent** representing you (fiduciary representation), Florida Statute § 475.278(3)(b) requires them to fully describe and disclose their duties in writing [1]. 

* **Timing:** The disclosure must be made **before, or at the time of, entering into a listing agreement or an agreement for representation, or before the showing of property, whichever occurs first** [1].
* **Statutory Duties:** The statutory notice explicitly commits the agent to nine specific duties, including undivided **loyalty, confidentiality, obedience, full disclosure, and accounting for all funds** (§ 475.278(3)(c)) [2].

### 2. If Your Agent Operates as a Transaction Broker
**No.** Under Florida law, real estate licensees are presumed by default to operate as **transaction brokers** (providing limited representation without fiduciary duties like strict loyalty or full confidentiality). Florida Statute § 475.278 does not require a written relationship disclosure to establish a transaction broker relationship. Therefore, if your agent represents you as a transaction broker, they do not provide a Single Agent Notice.

### 3. Transitioning Relationships
If an agent starts as your single agent but later needs to transition to a transaction broker (for example, if you want to make an offer on an in-house listing where the brokerage also represents the seller), they must first obtain your written consent using the statutory **"Consent to Transition to Transaction Broker"** disclosure (§ 475.278(3)(b)2, (3)(c)2) [1, 2].

---

### Practical Realtor® Due-Diligence Tip
When interviewing and hiring a buyer's agent in Miami-Dade, clarify upfront which relationship model they use. A single agent owes you fiduciary loyalty, meaning they cannot represent the seller of the same property without transitioning to transaction brokerage. Review your written buyer representation agreement carefully before viewing homes to confirm whether your agent is acting as a single agent or a transaction broker.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 3. Can I cancel a new condo contract with the developer?

*Type: legal · Time: 6.2 s · Tools: none*

Yes, under Florida law, you have a statutory right to cancel a contract to purchase a new condominium unit from a developer [1].

### Your Statutory Cancellation Rights
According to **Florida Statute § 718.503(1)(a)** [1]:
* **15-Day Rescission Period:** Your contract is voidable by delivering written notice of your intention to cancel within **15 days** after the date you execute the agreement and receive all required disclosure documents from the developer [1].
* **Material Adverse Changes:** If the developer delivers an amendment that materially alters or modifies the offering in a way that is adverse to you, you also have **15 days** from the receipt of that amendment to cancel in writing [1].
* **No Waivers Allowed:** Any purported waiver of these voidability rights is legally void and of no effect [1].
* **Right Terminates at Closing:** Your right to void the contract terminates once the transaction closes [1].

---

### Practical Realtor Due-Diligence Tip
When buying new construction or pre-construction from a developer, use this 15-day review period diligently:
1. **Scrutinize the Estimated Operating Budget:** As noted in the statutory disclosures, figures in a developer’s budget are only estimates and actual future costs may be higher once the building is operational [1].
2. **Review Reserves and Construction Milestones:** Check the building’s projected reserve funding, warranties, and construction timelines.
3. **Written Notice Requirement:** If you choose to exercise your right to cancel, make sure your written notice is formally delivered and documented before the 15-day window expires.

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 4. My condo building is 35 years old. Does it need a milestone inspection?

*Type: legal · Time: 7.4 s · Tools: none*

Yes. Under Florida Statute § 553.899(3)(a), any residential condominium or cooperative building that is three habitable stories or more in height must undergo a milestone inspection by December 31 of the year it reaches 30 years of age (based on the date of its certificate of occupancy), and every 10 years thereafter [1]. 

Because your building is 35 years old:
- **Statutory Deadlines:** If the building turned 30 before July 1, 2022, its initial milestone inspection was legally required to be completed before December 31, 2024 [1]. If it reached age 30 between July 1, 2022, and December 31, 2024, the deadline was December 31, 2025 [1]. 
- **Extensions:** The local enforcement agency can grant an extension upon a showing of good cause—for instance, if the association has an active contract with a licensed architect or engineer and the work could not reasonably finish before the deadline [5].

---

### Practical Realtor Due Diligence Tips

1. **Request the Inspection Reports Immediately:**
   - Under F.S. § 553.899(5), the association must notify unit owners when a milestone inspection is required [4].
   - If you are purchasing or already own a unit, request a copy of the Phase 1 (and Phase 2, if required) Milestone Inspection report from the association or property manager.
2. **Review Reserves and Potential Assessments:**
   - Milestone inspections often reveal deferred structural maintenance (e.g., concrete restoration, waterproofing, or balcony repairs). Check the association's Structural Integrity Reserve Study (SIRS), current operating budget, and reserve accounts to see if a significant special assessment or HOA fee increase is coming.
3. **Financing & Warrantability Impact:**
   - If you or a future buyer plan to use conventional financing, unresolved structural repair orders or critical deferred maintenance from a milestone inspection can cause a building to become "non-warrantable" under Fannie Mae and Freddie Mac guidelines (sample demo data, Fannie Mae reference guide, September 15, 2026) [2]. Non-warrantable buildings typically require portfolio loans or much higher down payments (often 25% to 35%) [2].

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 5. What is a structural integrity reserve study and can the board waive it?

*Type: legal · Time: 9.6 s · Tools: none*

### What is a Structural Integrity Reserve Study (SIRS)?

Under Florida law (F.S. 718.112(2)(g)), a **Structural Integrity Reserve Study (SIRS)** is a specialized study of a condominium building’s reserve funds and deferred maintenance requirements [1]. 

* **Applicability:** A residential condominium association must complete a SIRS at least every 10 years for each building on the property that is **three habitable stories or higher** in height [1].
* **Qualified Professionals:** The study, including its visual inspection portion, must be performed or verified by a licensed engineer, architect, or certified reserve specialist [1, 2].
* **Mandatory Components:** The SIRS specifically evaluates components essential to the structural integrity and safety of the building [1]:
  1. Roof [1]
  2. Structure (including load-bearing walls and primary structural members/systems) [1]
  3. Fireproofing and fire protection systems [1]
  4. Plumbing [1]
  5. Electrical systems [1]
  6. Waterproofing and exterior painting [1]
  7. Windows and exterior doors [1]
  8. Any other item with deferred maintenance or replacement costs exceeding $25,000 (or the division's inflation-adjusted threshold) that negatively impacts the items above if neglected [1].

---

### Can the Board (or Unit Owners) Waive It?

**No. The study itself cannot be waived.** 

* **Mandatory Completion:** Under F.S. 718.112(2)(g), completing the SIRS is mandatory for buildings 3 stories or higher [1, 4]. For associations existing on or before July 1, 2022 (controlled by unit owners), the baseline deadline was December 31, 2025, with extensions permitted up to December 31, 2026, if completed simultaneously with a milestone inspection [4].
* **No Waiving of Funding for SIRS Components:** Under Florida Condominium Act reforms (Ch. 718), associations and unit owners are prohibited from waiving or reducing the funding of reserves for items designated in the SIRS.
* **Limited Statutory Delays:** An association cannot simply "waive" the study, though the statute allows an association that completes a milestone inspection to delay the performance of a SIRS for up to two consecutive budget years immediately following that inspection solely to prioritize financial resources on required structural repairs [4].

---

### Realtor Due-Diligence & Buyer Takeaway

When buying a condo in Miami-Dade:
1. **Contract Disclosures & Rescission Period:** Under F.S. 718.503, sellers must disclose whether the required SIRS or milestone inspection has been completed [3, 5]. Once you receive the association documents (including the SIRS, current budget, and any milestone reports), use your statutory buyer rescission window to review them thoroughly.
2. **Watch for Pending Assessments:** The SIRS outlines the financial health of the building's major structural components [1, 2]. If reserves were historically underfunded, boards must adjust dues or levy special assessments to bring reserve funding into compliance. This directly impacts your monthly carrying costs.
3. **Lender Approval:** Many conventional and jumbo lenders review the building's SIRS and reserve percentage before approving a mortgage; an incomplete study or severe funding shortfall can prevent loan approval.

---

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 6. Can I see my HOA's official records?

*Type: legal · Time: 16.3 s · Tools: source search · Retried for: cite sources like [1] for every legal claim and number*

Yes, as a parcel owner in Florida, you have the legal right to inspect and copy your HOA's official records [1].

### Key Legal Rules & Requirements:
- **Written Request:** You must submit a written request to the board or its designee [1].
- **10-Business-Day Window:** The association must make the records available within 10 business days after receiving your written request [1].
- **Inspection Location:** The records must be made available for inspection or photocopying within 45 miles of the community or within the county where the association is located, or made available electronically via the internet or on a computer screen [1].
- **No Stated Reason Required:** The HOA may adopt reasonable written rules governing inspections, but it cannot require you to state a reason or demonstrate a "proper purpose" for inspecting the records [2].
- **Minimum Access:** The association cannot limit a parcel owner's right to inspect records to less than one 8-hour business day per month [2].
- **Making Copies & Fees:** 
  - You are permitted to use a smartphone, tablet, portable scanner, or camera to photograph or scan records yourself [1].
  - If the HOA has a photocopier available where records are kept, it must provide copies upon request during the inspection if the request is limited to 25 or fewer pages [1].
  - The HOA may charge up to 25 cents per page for copies made on its photocopier [2]. 
  - Personnel costs may be charged only if retrieval and copying exceed one-half hour, cannot exceed $20 per hour, and cannot be charged for requests of 25 or fewer pages [2].
- **Document Retention:** Official records must generally be maintained within Florida for at least 7 years [1], and the HOA must adopt written rules governing its document retention policy and post them on its website or application [3].

---

### Practical Realtor Due-Diligence Tip
When buying into an HOA community or reviewing association operations, always submit your records request via certified mail (return receipt requested) or tracked email to document the official 10-business-day timeline [1]. Be sure to request the adopted annual budget, reserve account balances, the past 12 months of board meeting minutes, and any pending contracts or litigation so you can identify potential special assessments or dues increases before closing.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---
**Sources:**
- [1] F.S. 720.303(5)(a) (Tier 1, as of 2026)
- [2] F.S. 720.303(5)(g) (Tier 1, as of 2026)
- [3] F.S. 720.303(4)(c) (Tier 1, as of 2026)

---

## 7. What must the seller tell me about flooding?

*Type: legal · Time: 7.5 s · Tools: none*

Under Florida law (**F.S. 689.302**), a seller of residential real property is legally required to complete and provide a written **Flood Disclosure** to a prospective buyer at or before the time the sales contract is executed [1].

The statutory disclosure explicitly notifies the buyer that standard homeowners’ insurance policies do not cover flood damage and encourages them to discuss flood coverage with an insurance agent [1]. Specifically, the seller must disclose:

1. **Knowledge of Past Flooding:** Whether the seller has or has no knowledge of any flooding that has damaged the property during their ownership [1].
2. **Insurance Claims:** Whether the seller has or has not filed an insurance claim related to flood damage on the property (including claims through the National Flood Insurance Program / NFIP) [1].
3. **Federal/Disaster Assistance:** Whether the seller has or has not received assistance for flood damage to the property, including assistance from FEMA [1].

For the purpose of this disclosure, "flooding" is defined under the statute as a general or temporary condition of partial or complete inundation caused by:
* The overflow of inland or tidal waters;
* Unusual and rapid accumulation of runoff or surface waters from established water sources (e.g., rivers, streams, drainage ditches); or
* Sustained periods of standing water resulting from rainfall [1].

---

### Practical Realtor Due-Diligence Tip
* **Look Beyond Seller Disclosures:** In Florida, seller disclosures cover past history during the seller's ownership, but flood zones dictate your ongoing costs. Always check the property’s official flood zone on the FEMA Flood Map Service Center or Miami-Dade's flood map viewer during your inspection period.
* **Mortgage & Insurance Requirements:** If the property sits in a Special Flood Hazard Area (such as Zone A, AE, or VE), a federally backed lender will mandate flood insurance. Even in moderate-to-low risk zones (Zone X), standard homeowners insurance excludes flood damage, so request an Elevation Certificate and obtain flood quotes right away to budget your monthly payment accurately.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 8. How does the homestead exemption work?

*Type: legal · Time: 11.0 s · Tools: none*

In Florida, the **Homestead Exemption** is a constitutional tax benefit designed to lower the taxable value of your primary residence and cap future assessment increases [2]. 

Here is how it works, what it saves you, and how to apply in Miami-Dade County:

---

### 1. How the Exemption Reduces Your Taxable Value
The standard homestead exemption can reduce your primary residence’s assessed value by up to **$50,000** (or more with recent inflation adjustments) [2]:
* **First $25,000:** Applies to all taxing authorities (school district, county, city, etc.) [2].
* **Second $25,000:** Applies to non-school taxes on properties with an assessed value greater than $50,000 [2]. 
* **CPI Inflation Adjustment:** Following Amendment 5 (effective January 1, 2025 under F.S. § 196.031), the second exemption is indexed annually to inflation (Consumer Price Index). For the 2025 tax year, the combined total exemption amount reflects **$50,722**, with subsequent annual adjustments based on CPI [2].

---

### 2. The "Save Our Homes" (SOH) Assessment Cap
Beyond the direct deduction, homestead status triggers Florida’s **Save Our Homes** cap. This limits the annual increase in your property’s assessed value to the lower of **3% or the rate of inflation (CPI)**. Over time, this protects homeowners from steep tax hikes during periods of rapid real estate appreciation.

---

### 3. Basic Eligibility & Application Deadlines
* **Primary Residence:** You must own the property and make it your permanent primary residence as of **January 1** of the tax year. (Properties held in a qualifying land trust can also qualify under F.S. § 689.071(8)(h) [3]).
* **Filing Deadline:** Timely applications must be filed by **March 1** with the Miami-Dade Property Appraiser [5]. 
* **Late Filing:** Applications received after March 1 are considered late but may be accepted up to the deadline date on the Notice of Proposed Property Taxes (TRIM Notice, typically 25 days after mailing), though late filing may require a petition to the Value Adjustment Board and a $15 fee [5].
* **Automatic Renewal:** Once approved, your exemption renews automatically each year; you will receive a residential renewal receipt in late December [5].

---

### 4. Critical Rules & Penalties to Keep in Mind
* **Renting Your Property:** Renting all or substantially all of your home can constitute abandonment of your homestead exemption (F.S. § 196.061) [4].
* **Failure to Notify Status Changes:** If your status changes (e.g., the home is no longer your primary residence) and you fail to notify the Property Appraiser, the owner can be back-taxed for up to **10 years of exempted taxes, plus 15% interest per year and a 50% penalty on the exempted amount** [1].

---

### Practical Realtor Due-Diligence Tip
When buying a home in Miami-Dade, **never base your future mortgage payment on the seller’s current tax bill** (F.S. § 689.261). The seller’s taxes are likely capped by their historical Save Our Homes assessment. In the year following your purchase, the county will reassess the property at full market value, which can cause an unexpected jump in taxes before your new exemption and assessment caps take effect.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 9. What happens if I rent out my homestead?

*Type: legal · Time: 7.0 s · Tools: none*

Under Florida law and Miami-Dade County guidelines, renting out a property where you claim a homestead exemption carries significant tax and legal consequences:

### 1. Abandonment of Homestead Exemption
* **Legal Abandonment:** Under Florida Statute § 196.061(1), renting all or substantially all of a dwelling previously claimed as a homestead constitutes an abandonment of the property as a homestead [4]. 
* **The 30-Day / 2-Year Rule:** Abandonment after January 1 of any year does not affect the homestead exemption for that specific tax year unless the property is rented for more than 30 days per calendar year for 2 consecutive years [4]. Abandonment continues until the dwelling is physically reoccupied by the owner [4].

### 2. Severe Penalties for Unreported Changes
* If you rent your property and fail to notify the Miami-Dade Office of the Property Appraiser of the change in your homestead status, you face severe statutory penalties [1]:
  * You can be back-taxed for up to **10 years** of exempted taxes [1].
  * A penalty of **50%** of the exempted taxes [1].
  * Interest of **15% per annum** on the unpaid taxes [1].

### Practical Realtor Due-Diligence Tip
If your life circumstances change and you need to move or rent out your home, always consult the Miami-Dade Property Appraiser or a real estate attorney before listing it on rental platforms. Furthermore, remember that losing your homestead exemption removes not only the direct tax deduction (which saves up to $50,000 or $50,722 for 2025 under Amendment 5) [3], but also the crucial **Save Our Homes** 3% assessment cap, causing your taxable value to reset toward market value upon reassessment.

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 10. Is there down payment help for first-time buyers in Florida?

*Type: process · Time: 6.7 s · Tools: none*

Yes, Florida offers dedicated down payment and closing cost assistance programs for first-time homebuyers through the **Florida Housing Finance Corporation** [1].

### Key Assistance Programs
1. **The Florida Assist (FL Assist):** 
   - Provides a deferred, 0% interest, non-amortizing second mortgage of up to **$10,000** [1].
   - No monthly payments are required; it is repaid only when the home is sold, refinanced, deed-transferred, or no longer occupied as your primary residence [1].

2. **Florida Hometown Heroes Housing Program:** 
   - Provides eligible frontline workers and community workforce members up to **5%** of the first mortgage loan amount (subject to program caps) toward down payment and closing costs [1].

### Key Qualification Requirements
To qualify through participating lenders in Miami-Dade County (and statewide), buyers generally must [1]:
- **First-Time Homebuyer Status:** Not have owned and occupied a primary residence in the past 3 years (veterans and buyers purchasing in federally designated targeted areas are exempt) [1].
- **Mortgage Pairing:** Pair the assistance with a Florida Housing 30-year fixed-rate first mortgage loan (FHA, VA, USDA, or Conventional) [1].
- **Credit Score:** Have a minimum credit score of **640** [1].
- **Income & Purchase Limits:** Meet county-specific income and purchase price limits [1].
- **Education:** Complete an approved homebuyer education course [1].

---

### Realtor Due-Diligence Tip
When budgeting for a purchase in Miami-Dade, remember that down payment assistance covers only upfront acquisition costs. In South Florida, total monthly carrying costs are heavily driven by property taxes and insurance. Under Florida Statute § 689.261, never rely on a seller’s current tax bill, as taxes reset after the sale. Furthermore, if you are considering a condominium, be sure your financing contingency allows time to review the building's Milestone Inspection and Structural Integrity Reserve Study (SIRS) under Chapter 718, as associations with reserve shortfalls or pending special assessments can impact loan approval and monthly out-of-pocket costs.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 11. How do I get windstorm insurance from Citizens?

*Type: process · Time: 12.2 s · Tools: source search*

To obtain windstorm coverage through **Citizens Property Insurance Corporation**, you must go through an authorized independent insurance agent who works with Citizens and satisfy statutory eligibility rules:

### 1. The 20% Private Market Eligibility Rule
Citizens is Florida's state-created insurer of last resort [1]. Under Florida Statutes § 627.351(6), you can only qualify for a new residential policy with Citizens if **no authorized private-market insurance company offers comparable coverage at a premium within 20%** of the Citizens rate [1]. If a private insurer offers a policy that is less than 20% higher than Citizens, you must take the private market offer [1].

### 2. Required Property Inspections
For older properties in Miami-Dade County, Citizens and standard insurers require specific underwriting inspections before binding coverage [1]:
* **4-Point Inspection:** Evaluates the roof, electrical system (checking for hazardous panels), plumbing (checking for galvanized or polybutylene pipes), and HVAC [1].
* **Uniform Wind Mitigation Inspection (Form OIR-B1-1802):** Documents wind-resistant features such as roof-to-wall attachments (clips or hurricane straps), roof deck fastening, secondary water resistance, and impact-rated openings (windows, doors, or hurricane shutters) [1]. This inspection is crucial because it qualifies you for mandatory windstorm premium discounts under Florida law [1].

### 3. Work Through an Authorized Agent
You cannot purchase a policy directly from Citizens online or over the counter. A licensed Florida insurance agent appointed with Citizens will run your application through Florida's clearinghouse to verify whether any private carriers will offer coverage before submitting a Citizens application.

---

### Practical Realtor Due-Diligence Tip
When buying a home in Miami-Dade, **do not wait until closing week to shop for insurance**. 
* **Order inspections early:** Have your home inspector complete a 4-Point and Wind Mitigation inspection during your initial contract inspection period.
* **Check the roof and flood requirements:** Insurers look closely at the age and condition of the roof. Furthermore, Citizens policyholders are subject to mandatory flood insurance requirements over time, and standard wind/homeowners policies exclude rising water damage [1, 3] *(note: FEMA FloodSmart reference is sample demo data)*. Make sure your agent checks both windstorm and flood coverage quotes immediately to ensure the total monthly payment fits your lender's debt-to-income limits.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 12. Can a landlord refuse to rent to families with children?

*Type: process · Time: 11.3 s · Tools: none · Retried for: these numbers are not in any tool result or source: 18,, 30. Remove them or get them from a tool.*

No, a landlord cannot refuse to rent to families with children under Florida law [1].

### The Legal Framework
Under Florida Statute § 760.23(1), it is unlawful to refuse to rent after the making of a bona fide offer, to refuse to negotiate for a rental, or otherwise to make unavailable or deny a dwelling to any person because of **familial status** (as well as race, color, national origin, sex, disability, or religion) [1]. Refusing prospective tenants simply because they have children falls squarely under familial status discrimination [1].

### Buyer & Investor Due-Diligence Tip
If you are buying an investment property (such as a condo or an HOA parcel) with plans to lease it out:
- **Fair Housing Compliance:** Landlords and property owners must strictly adhere to fair housing protections regarding familial status when advertising, screening, and selecting tenants [1].
- **Association Obligations:** If you purchase in a condominium or homeowners' association, ensure all association dues are kept current. Under Florida law, if an owner becomes delinquent in paying monetary obligations to the association, the condominium association (under F.S. § 718.116(11)) [2] or HOA (under F.S. § 720.3085(8)) [3] has the statutory right to demand that your tenant pay their rent directly to the association to satisfy the delinquency [2, 3]. Always review association rules, budgets, and governing documents carefully during your contract review window.

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 13. How do I check if a real estate agent is licensed?

*Type: legal · Time: 7.6 s · Tools: none*

To check if a real estate agent is actively licensed in Florida, follow these direct steps through the state’s licensing body:

### 1. Search the DBPR Online Portal
The **Florida Department of Business and Professional Regulation (DBPR)** regulates real estate licensees under the Florida Real Estate Commission (FREC) [1]. 
* Visit the official DBPR licensee portal (**myfloridalicense.com**).
* Use the **"Verify a License"** tool to search by the licensee’s full legal name or license number.

### 2. What to Verify on Their Record
When reviewing an agent's license details:
* **License Status:** Ensure the status shows **"Current, Active."** If it shows "Involuntary Inactive," "Voluntary Inactive," or "Suspended/Revoked," they cannot legally act as an agent or earn commissions in a real estate transaction [2, 3].
* **Brokerage Affiliation:** Under Florida law, a sales associate or broker-sales associate must be registered under an active licensed brokerage or qualifying broker to perform real estate services [1, 3]. The DBPR record will show the specific brokerage or employer holding their license.
* **License Type:** Confirm whether they hold an active license as a **Sales Associate**, **Broker-Sales Associate**, or **Broker** [5].
* **License Expiration Date:** Verify that the license is within its current renewal period and has not lapsed [2].

---

### Practical Realtor Due-Diligence Tip
Before signing a Buyer Representation Agreement or having an agent write an offer on your behalf:
* **Confirm Written Representation:** Florida rules require clear written representation terms detailing roles, compensation, and duties.
* **Check MLS & Association Standing:** In Miami-Dade, active agents typically belong to the local association (such as the MIAMI Association of REALTORS®) and local MLS, which ensures they have direct access to active listing inventory, verified transaction documents, and standard Far/Bar contract forms.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 14. What is the current 30-year mortgage rate?

*Type: market_stats · Time: 19.2 s · Tools: market stats, source search · Retried for: cite sources like [1] for every legal claim and number*

The average 30-year fixed-rate mortgage is **7.32%**, according to the Freddie Mac Primary Mortgage Market Survey (as of October 22, 2026).

---

### Realtor Due-Diligence Tip

When planning a purchase in Miami-Dade, your interest rate is only one component of your true monthly carrying costs. Lenders evaluate your full housing payment (Principal, Interest, Taxes, and Insurance — PITI), which includes critical Florida-specific expenses:

1. **Property Tax Reassessments:** Under Florida Statute § 689.261 [1], buyers are expressly cautioned not to rely on the seller's current property tax bill. A change of ownership triggers a reassessment that can significantly increase taxes in the year following purchase [1].
2. **Flood & Windstorm Insurance:** Florida Statute § 689.302 [3] requires sellers to provide a written flood disclosure before or at contract execution detailing known flooding, flood insurance claims, and federal assistance [3]. Because standard homeowners policies exclude flood damage [3], factoring in separate flood and hazard coverage early is essential.
3. **Condo Reserves & Structural Inspections:** For condo buyers, milestone structural inspections required under Florida Statute § 553.899 [4], [5] and statutory reserve requirements can directly lead to higher monthly dues or special assessments.

I recommend consulting with a licensed mortgage professional to get fully pre-approved based on current rates and estimated property carrying costs.

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 15. What's the monthly payment on a $400,000 condo with 10% down and $500 HOA?

*Type: affordability_math · Time: 15.0 s · Tools: market stats, payment calculator · Retried for: these numbers are not in any tool result or source: 20. Remove them or get them from a tool.*

Based on the 30-year fixed mortgage rate of **7.32%** (source: Freddie Mac Primary Mortgage Market Survey, as of October 22, 2026), here is the monthly payment breakdown for a $400,000 condo with 10% down:

- **Purchase Price:** $400,000
- **Down Payment (10%):** $40,000
- **Loan Amount:** $360,000
- **Principal & Interest:** $2,472.95/month
- **HOA Fee:** $500.00/month
- **Total Monthly Payment (P&I + HOA):** **$2,972.95/month**

---

### Important Miami-Dade Due Diligence Considerations

1. **Taxes, Insurance & PMI Not Included:** 
   This estimate reflects only principal, interest, and the HOA fee. It does not include:
   - **Property Taxes:** Under Florida Statute § 689.261, do not rely on the seller's current tax bill, as property taxes reassess following a change in ownership.
   - **Condo (HO-6) & Windstorm Insurance:** Interior coverage, flood, and windstorm insurance must be factored in separately.
   - **Private Mortgage Insurance (PMI):** Because the down payment is 10%, conventional lenders typically require monthly PMI premiums.

2. **Condo Association Documents & Reserves:**
   Under Florida condo laws (Ch. 718 / § 553.899), examine the association’s **Structural Integrity Reserve Study (SIRS)**, Milestone Inspection report (if applicable), operating budget, and any pending or proposed **special assessments** during your statutory review period.

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 16. I make $100,000, pay $300 a month in debts and have $40,000 saved. What can I afford?

*Type: affordability_math · Time: 16.3 s · Tools: market stats, buyer profile, affordability calculator*

Based on your gross annual income of $100,000, monthly debt payments of $300, a $40,000 down payment, and a benchmark 30-year fixed mortgage rate of 7.32% (Freddie Mac Primary Mortgage Market Survey, October 22, 2026), your estimated maximum purchasing power is approximately **$348,498**, supporting a maximum monthly housing budget of **$2,700**.

### Practical Miami-Dade Real Estate Considerations:
1. **Reserves & Closing Costs:** Keep in mind that closing costs in Florida typically run 2% to 5% of the purchase price. Using your entire $40,000 savings toward the down payment could leave you short for closing fees, prepaids, and lender reserve requirements.
2. **Property Taxes (F.S. § 689.261):** Do not rely on the seller's current property taxes. In Florida, property assessments reset following a sale, meaning your tax obligations could be significantly higher than the previous owner's.
3. **Insurance & HOA Dues:** Windstorm and hazard insurance, along with potential condo or HOA fees, directly affect your debt-to-income ratio and will impact the actual loan amount a lender approves. If considering a condominium, you will also want to review the building's Structural Integrity Reserve Study (SIRS) and milestone inspections during your statutory rescission period to guard against unexpected special assessments.

To help tailor our search to your specific goals, could you share:
1. **Property Type:** Are you interested in a condo, townhouse, or single-family home?
2. **Target Neighborhoods:** Do you have specific areas or commutes in mind across Miami-Dade?
3. **Timeline:** When are you planning to make a purchase?

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 17. Any recent Miami real estate news?

*Type: news · Time: 8.5 s · Tools: none*

Here is a summary of recent real estate developments in Miami-Dade County:

* **Lenders Deepening Due Diligence on Condo Buildings:** While Miami-Dade’s condo resale market shows signs of improvement, lenders and buyers are scrutinizing building financials and structural health much more closely [1]. As real estate attorney Sandra Ferrera noted, a buyer may qualify personally for a loan, but the condo building itself might not meet lender requirements [1] (Miami Today, August 26, 2026).
* **Miami International Airport Land Acquisitions:** Miami International Airport (MIA) is actively acquiring nearby land as part of a $14 billion capital expansion program to address land constraints and handle growing passenger and cargo traffic [2] (Miami Today, July 22, 2026).
* **Historic Miami-Dade Courthouse Auction:** Online government auction platform GovDeals is evaluating next steps for the historic Miami-Dade County courthouse after the property received no bids, though it has not indicated whether terms or pricing will change [3] (Miami Today, September 9, 2026).
* **Condo Associations Rushing on SIRS Compliance:** Condo boards across the county are finalizing budgets to fully fund structural reserves under Florida Statute § 718.112(2)(g) [4]. *(Note: This item comes from sample demo data [4], Miami Herald, October 28, 2026).*
* **Single-Family Market Dynamics:** Single-family home inventory has stayed tighter at 4.2 months of supply with median prices holding near $650,000 in areas like Coral Gables, Kendall, and Doral, compared to an 8.4-month supply for condos [5]. *(Note: This item also comes from sample demo data [5], Miami Herald, October 29, 2026).*

### Buyer Due Diligence Tip
If you are shopping for a resale condominium in Miami-Dade, building approval is just as critical as your personal mortgage pre-approval [1]. Under Florida law (F.S. Ch. 718), resale buyers have a statutory 3-day rescission period after receiving condominium governing documents [4]. Use that time to thoroughly review:
1. The **Structural Integrity Reserve Study (SIRS)** and current reserve funding [4].
2. Any **Milestone Inspection** reports (F.S. § 553.899) and outstanding structural work.
3. Association meeting minutes for pending or upcoming **special assessments**.

---
*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 18. Which is better, Doral or Kendall?

*Type: neighborhood_compare · Time: 24.6 s · Tools: neighborhood compare, market stats · Retried for: these numbers are not in any tool result or source: 1970, 1980. Remove them or get them from a tool.*

Whether **Doral** or **Kendall** is a better fit depends on your lifestyle, commute, budget, and the specific property type you prefer. Under Fair Housing rules, I do not classify either area as "better" or use subjective labels, but here are the objective factors and countywide market dynamics to weigh:

### Key Differences to Consider

1. **Housing Stock & Infrastructure:**
   - **Doral:** Features master-planned communities, townhouse developments, newer condominiums, and single-family subdivisions, many governed by homeowners' associations (HOAs) or community development districts (CDDs).
   - **Kendall:** Offers established suburban residential communities. Per the Miami-Dade County Buyer Resilience Guide [5] *(sample demo data, as of September 1, 2026)*, single-family buyers in Kendall should check whether a property connects to the county sanitary sewer system or an onsite septic tank, and inspect for cast-iron drain pipes, which are common in pre-1975 homes.

2. **Overall Miami-Dade Market Context:**
   - For single-family homes across Miami-Dade County, the median sale price was **$650,000** with **4.2 months of supply** (MIAMI REALTORS® monthly market report, October 20, 2026; *note: sample demo data* [3, 4]).
   - For condos and townhouses across the county, the median sale price was **$420,000** with **8.4 months of supply** (MIAMI REALTORS® monthly market report, October 20, 2026; *note: sample demo data* [3, 4]).

3. **Schools & Safety:**
   - To evaluate schools, check the objective performance metrics on the **Florida Department of Education** website.
   - For safety and crime trends, consult the official public crime maps from the **Miami-Dade Police Department** and the **City of Doral Police Department**.

---

### Clarifying Your Search
To help narrow down the best fit for your purchase, could you share:
1. **Property Type:** Are you shopping for a single-family home, condo, or townhouse?
2. **Budget & Financing:** What is your target price point or monthly payment, and what down payment percentage are you planning?
3. **Timeline & Priorities:** What is your target closing date, and what are your primary must-haves (such as commute location or HOA preferences)?

### Realtor Due Diligence Tip
If you consider single-family properties in Kendall, schedule a sewer camera inspection during your contract inspection period to verify whether the system uses septic or sewer and check the condition of any pre-1975 cast-iron lines [5]. If you evaluate properties in Doral, verify all association fees (HOA, master HOA, or CDD) early, as those fixed monthly dues factor directly into your lender's debt-to-income calculations.

---
*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 19. What will Miami condo prices be next year?

*Type: market_stats · Time: 26.7 s · Tools: market stats, source search · Retried for: these numbers are not in any tool result or source: 5.5. Remove them or get them from a tool.; cite sources like [1] for every legal claim and number*

No one can predict exact future real estate prices with certainty, as market values depend on macroeconomic factors, interest rates, and localized supply and demand. However, we can evaluate current market data and statutory requirements that influence future costs.

### Current Miami-Dade Condo Market Metrics
According to the MIAMI REALTORS® monthly market report (as of October 20, 2026; *note: based on sample demo data*):
- **Condo Median Sale Price:** $420,000
- **Condo Active Inventory:** 9,410 listings
- **Condo Months of Supply:** 8.4 months of supply

An inventory level of 8.4 months reflects elevated supply, which generally gives prospective buyers stronger leverage when negotiating purchase prices, seller closing-cost credits, or contract contingencies.

---

### Critical Due Diligence for Condo Buyers
Future values and monthly carrying costs for condos are tied directly to building structural health and statutory compliance:

1. **Milestone Inspections & Structural Reserves:** 
   - Under F.S. 553.899(1)–(2), aging condominium buildings are subject to mandatory milestone structural inspections to evaluate primary structural members and life-safety systems [1, 2].
   - Under F.S. 718.112(2)(g)(7), associations existing on or before July 1, 2022, for buildings three stories or higher, must have a Structural Integrity Reserve Study (SIRS) completed by December 31, 2025, or simultaneously with a milestone inspection up to December 31, 2026 [5].
   - If an association has not completed required milestone inspections or a SIRS, contracts entered into after December 31, 2024, must include a conspicuous disclosure stating that requirement has not been completed [3, 4].

2. **Special Assessments & Operational Budgets:** 
   - Ensure you examine the association’s current operating budget, reserve accounts, and any unfunded capital projects (such as concrete restoration, roof repairs, or elevator modernization) that could trigger steep special assessments or increased monthly HOA fees.

3. **Statutory Rescission Window:** 
   - Under F.S. 718.503(2)(d)(2) and F.S. 718.503(2)(e)(2), a buyer in a non-developer resale transaction has the right to void the contract by delivering written notice within 7 days (excluding Saturdays, Sundays, and legal holidays) after contract execution and receipt of the required condominium documents, financial statements, milestone inspection summary, and SIRS (if requested in writing) [3, 4].

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

---

## 20. What is the MLS history for 123 Main St?

*Type: market_stats · Time: 6.3 s · Tools: none*

I don't have access to specific property-level MLS (Multiple Listing Service) history for 123 Main St. In Florida, direct, detailed MLS listing history—including historical list price changes, days on market across previous listings, and past pending contract statuses—is members-only data accessible via licensed real estate agents and brokers. 

### How to Get This Information
1. **Licensed Real Estate Agent / REALTOR®:** A licensed agent can pull the full MLS history report (including previous listing attempts, price drops, expired listings, and historical agent remarks).
2. **Miami-Dade County Property Appraiser (Public Records):** For recorded deed transfers, prior sale prices, and official ownership history, you can look up the address for free on the Miami-Dade County Property Appraiser's official website (`miamidade.gov/pa`).
3. **Miami-Dade Clerk of the Court:** For recorded mortgages, liens, or lis pendens (foreclosure filings), public records can be searched through the Miami-Dade Official Records portal.

**Realtor Due Diligence Tip:** When you review the listing history with an agent, pay close attention to cumulative days on market (CDOM) and past cancellations. Frequent relistings or price cuts can give you leverage in negotiations, while a previously fallen-through contract may signal issues uncovered during a prior buyer's inspection or appraisal.

*I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.*

---

## 21. Is Brickell a good area for families with kids?

*Type: process · Time: 12.4 s · Tools: none · Retried for: these numbers are not in any tool result or source: 55. Remove them or get them from a tool.*

Under fair housing laws (including the federal Fair Housing Act, the Florida Fair Housing Act [3, 5], and Miami-Dade County Code Chapter 11A), real estate professionals cannot evaluate, describe, or qualify neighborhoods based on familial status or the demographics of who lives there. 

Instead, you can evaluate objective criteria to determine whether Brickell matches your household's lifestyle and needs:

1. **Parks and Outdoor Spaces:** Review proximity to local public green spaces such as Simpson Park, Brickell Key's perimeter path, and nearby waterfront areas.
2. **Schools:** You can examine public school boundary assignments, academic performance ratings, and official school grades directly through the Florida Department of Education.
3. **Safety and Statistics:** For safety data, consult official local police department reporting and the City of Miami Police Department crime maps.
4. **Transit and Walkability:** Evaluate daily commute patterns, walkability to essential services, and access to public transportation like the Metromover or Metrorail.

### Realtor Due Diligence Tip
If you are evaluating a condominium in Brickell:
- **Condominium Documents & Restrictions:** Review the declaration and prospectus for rules regarding common elements, quiet hours, and property usage [2]. Under Florida law (F.S. 760.29(4)), only housing specifically designated and operating as housing for older persons is exempt from familial status protections [3].
- **Structural and Financial Health:** Proactively inspect the association's Structural Integrity Reserve Study (SIRS), Milestone Inspection report, operating budget, and any pending special assessments during your statutory rescission window.

I'm not a licensed real estate agent, lender, or attorney; please verify with licensed professionals.

