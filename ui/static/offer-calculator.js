/**
 * Offer calculator card, shown under a Property Lookup answer in Ask MIA.
 *
 * Starts from MIA's comparable-sales estimate and the ZIP's typical selling time, the buyer adds their repair
 * estimate and costs, and the server's max_offer tool (advisor/tools.py) does the math: MIA never does sums in
 * the browser or in the language model. Every field is the buyer's assumption and can be changed.
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const money = (n) => "$" + Math.round(Number(n) || 0).toLocaleString("en-US");
  let counter = 0;

  function field(id, label, value, hint, attrs) {
    return `<label class="offer-field" for="${id}"><span>${esc(label)}</span>
      <input id="${id}" class="pixel-input" type="number" inputmode="decimal" value="${value ?? ""}" ${attrs || ""} />
      ${hint ? `<small>${esc(hint)}</small>` : ""}</label>`;
  }

  function buildCard(offer) {
    const n = ++counter;
    const id = (k) => `offer-${k}-${n}`;
    const hasValue = offer.value_mid != null;
    const months = offer.suggested_holding_months;
    const domHint = offer.zip_days_on_market != null
      ? `3 months of work + about ${Math.ceil(offer.zip_days_on_market / 30)} to sell (ZIP ${offer.zip} median ${offer.zip_days_on_market} days on market) + 1 to close`
      : "3 months of work + about 3 to sell + 1 to close";
    const card = document.createElement("section");
    card.className = "pixel-panel offer-card";
    card.setAttribute("aria-label", "Offer calculator");
    card.innerHTML = `
      <h3 class="offer-title">OFFER CALCULATOR</h3>
      <p class="offer-lead">${hasValue
        ? `Starts from MIA's estimate for ${esc(offer.address)} (${money(offer.value_low)}–${money(offer.value_high)}). Use the low end to be conservative.`
        : "MIA couldn't estimate this lot's value, so enter what you expect it to sell for after repairs."}
        All numbers are your assumptions: change them to yours.</p>
      <form class="offer-form" novalidate>
        ${field(id("value"), "Resale value after repairs ($)", hasValue ? offer.value_mid : "", hasValue ? `MIA estimate; range ${money(offer.value_low)}–${money(offer.value_high)}` : "", 'min="0" step="1000" required')}
        ${field(id("repairs"), "Repair estimate ($)", "", "From your contractor or walkthrough", 'min="0" step="1000" required')}
        ${field(id("buy"), "Buying closing costs (% of price)", 2, "Typical starting assumption", 'min="0" max="20" step="0.5"')}
        ${field(id("sell"), "Selling costs (% of resale)", 8, "Agent fees + seller closing; typical starting assumption", 'min="0" max="30" step="0.5"')}
        ${field(id("months"), "Months you'll own it", months, domHint, 'min="0" max="60" step="1"')}
        ${field(id("monthly"), "Holding cost per month ($)", "", "Taxes, insurance, utilities, loan interest", 'min="0" step="50"')}
        ${field(id("profit"), "Target profit (% of resale)", 10, "", 'min="0" max="50" step="1"')}
        <button type="submit" class="pixel-btn primary">Calculate max offer</button>
      </form>
      <div class="offer-result" aria-live="polite"></div>`;

    const form = card.querySelector("form");
    const out = card.querySelector(".offer-result");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const num = (k) => document.getElementById(id(k)).value.trim();
      if (!num("value") || !num("repairs")) {
        out.innerHTML = `<p class="offer-error" role="alert">Enter the resale value and your repair estimate (0 if none).</p>`;
        return;
      }
      const args = {
        value: Number(num("value")), repairs: Number(num("repairs")), buy_closing_pct: Number(num("buy") || 0),
        sell_cost_pct: Number(num("sell") || 0), holding_months: Number(num("months") || 0),
        monthly_holding: Number(num("monthly") || 0), profit_pct: Number(num("profit") || 0),
      };
      try {
        const { result: r } = await window.MIA_CHAT.post("/api/tools/calculate", { tool: "max_offer", args });
        out.innerHTML = r.deal_works ? `
          <div class="offer-headline"><span>MAXIMUM OFFER</span><strong class="num">${money(r.max_offer)}</strong></div>
          <dl class="offer-breakdown">
            <div><dt>Buying closing costs</dt><dd class="num">${money(r.buy_closing_costs)}</dd></div>
            <div><dt>Repairs</dt><dd class="num">${money(r.repairs)}</dd></div>
            <div><dt>Holding (${args.holding_months} months)</dt><dd class="num">${money(r.holding_costs)}</dd></div>
            <div><dt>Selling costs</dt><dd class="num">${money(r.selling_costs)}</dd></div>
            <div><dt>Your target profit</dt><dd class="num">${money(r.target_profit)}</dd></div>
            <div><dt>Cash you'd put in</dt><dd class="num">${money(r.total_cash_in)}</dd></div>
          </dl>
          <p class="offer-note">For reference, the investors' "70% rule" (70% of resale value minus repairs) gives ${money(r.rule_of_70)}.
            Estimates from recorded sales, not an appraisal; not financial advice. Verify with an inspector, appraiser and lender.</p>`
          : `<p class="offer-error" role="alert">With these numbers the deal doesn't work: repairs, costs and your target profit
            are more than the resale value. Try a lower repair estimate or profit target, or pass on this one.</p>`;
      } catch (err) {
        out.innerHTML = `<p class="offer-error" role="alert">${esc(err.message || "Couldn't calculate right now.")}</p>`;
      }
    });
    return card;
  }

  document.addEventListener("mia:property-answer", (e) => {
    const { row, offer } = e.detail || {};
    if (!row || !offer) return;
    const card = buildCard(offer);
    row.insertAdjacentElement("afterend", card);
  });
})();
