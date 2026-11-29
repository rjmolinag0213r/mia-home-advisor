/**
 * Market Speed tab — "Will homes in this ZIP code sell in 75 days or less next quarter?"
 *
 * Reads GET /api/market-speed (all ZIP codes + the model card) and /api/market-speed?zip=33127 (one ZIP).
 * The forecasts come from ml/market_speed/train.py (Redfin data, neural networks trained on a GPU);
 * this page only shows them. Colours always come with words ("likely fast" / "toss-up" / "likely slow").
 */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const money = (v) => (v == null ? "—" : "$" + Math.round(v).toLocaleString("en-US"));
  const num = (v, unit = "") => (v == null ? "—" : `${v.toLocaleString("en-US")}${unit}`);
  const pct = (p) => Math.round(p * 100);
  const tone = (outlook) => (outlook === "likely fast" ? "teal" : outlook === "likely slow" ? "rose" : "amber");
  const api = () => window.MIA_CHAT;

  const state = { overview: null, loading: null, zip: "" };

  function renderModel(o) {
    const m = o.model || {};
    $("speed-model").innerHTML = o.available
      ? `<strong>${esc(m.name)}</strong> (${esc(m.feature_set)} features), trained on ${esc(m.device)}.<br>
         Test score (ROC-AUC, Mar–Apr 2026): <strong>${esc(m.test_roc_auc_mar_apr_2026)}</strong>,
         vs. <strong>${esc(m.project3_mlp_test_roc_auc)}</strong> for the original Project 3 MLP.
         Accuracy ${pct(m.test_accuracy_mar_apr_2026 || 0)}%.<br>
         Data: ${esc(o.source_name)}, latest window ${esc(o.current_window)}; forecast for ${esc(o.forecast_window)}.`
      : "The forecasts haven't been built yet. Run <code>python ml/market_speed/train.py</code>.";
    $("speed-sub").textContent = o.available
      ? `Will the median home sell in ${o.threshold_days} days or less in ${o.forecast_window}? ${o.zip_count} South Florida ZIP codes.`
      : "Market Speed isn't available right now.";
  }

  function renderList() {
    const o = state.overview;
    const box = $("speed-list");
    if (!o || !o.available) { box.innerHTML = ""; return; }
    const county = $("speed-county").value;
    const sort = $("speed-sort").value;
    const rows = o.zips.filter((z) => !county || z.county === county);
    rows.sort(sort === "zip" ? (a, b) => a.zip.localeCompare(b.zip)
      : sort === "slow" ? (a, b) => a.probability_fast - b.probability_fast
        : (a, b) => b.probability_fast - a.probability_fast);
    box.innerHTML = rows.map((z) => `
      <button type="button" class="speed-row${z.zip === state.zip ? " active" : ""}" role="listitem" data-zip="${esc(z.zip)}"
              aria-label="ZIP ${esc(z.zip)}, ${esc(z.county)}: ${esc(z.outlook)}, ${pct(z.probability_fast)} percent chance of selling in 75 days or less">
        <span class="speed-row-zip">${esc(z.zip)}</span>
        <span class="speed-row-county">${esc(z.county)}</span>
        <span class="speed-bar" aria-hidden="true"><span class="speed-bar-fill ${tone(z.outlook)}" style="width:${pct(z.probability_fast)}%"></span></span>
        <span class="speed-row-pct">${pct(z.probability_fast)}%</span>
        <span class="badge ${tone(z.outlook)}">${esc(z.outlook)}</span>
      </button>`).join("") || `<p class="sheet-note">No ZIP codes for this county.</p>`;
  }

  function historyChart(history, threshold) {
    const pts = (history || []).filter((h) => h.days_on_market != null);
    if (pts.length < 2) return "";
    const w = 320, h = 90, max = Math.max(threshold * 1.4, ...pts.map((p) => p.days_on_market));
    const bw = w / pts.length;
    const y = (v) => h - (v / max) * h;
    const bars = pts.map((p, i) => {
      const fast = p.days_on_market <= threshold;
      return `<rect x="${(i * bw + 3).toFixed(1)}" y="${y(p.days_on_market).toFixed(1)}" width="${(bw - 6).toFixed(1)}"
        height="${(h - y(p.days_on_market)).toFixed(1)}" rx="2" fill="${fast ? "#2DD4BF" : "#FB7185"}"><title>${esc(p.window)}: ${p.days_on_market} days</title></rect>`;
    }).join("");
    return `<figure class="speed-history">
      <figcaption>Median days on market, last ${pts.length} windows (dashed line = ${threshold} days; teal = at or under, rose = over)</figcaption>
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" role="img" aria-label="Median days on market by window: ${pts.map((p) => `${esc(p.window)} ${p.days_on_market} days`).join(", ")}">
        ${bars}<line x1="0" x2="${w}" y1="${y(threshold)}" y2="${y(threshold)}" stroke="#C084FC" stroke-dasharray="4 4" stroke-width="1.5"/>
      </svg>
      <div class="speed-history-axis"><span>${esc(pts[0].window)}</span><span>${esc(pts[pts.length - 1].window)}</span></div>
    </figure>`;
  }

  function renderResult(r) {
    const box = $("speed-result");
    if (!r.found) {
      box.innerHTML = `<div class="warn-card" role="alert"><div><strong>ZIP ${esc(r.zip)}:</strong> ${esc(r.reason || "No forecast.")}</div></div>`;
      return;
    }
    const c = r.current || {};
    const p = pct(r.probability_fast);
    box.innerHTML = `
      <div class="speed-card">
        <div class="speed-card-top">
          <div>
            <div class="speed-zip">ZIP ${esc(r.zip)} <span class="speed-county">· ${esc(r.county)} County</span></div>
            <span class="badge ${tone(r.outlook)}">${esc(r.outlook)}</span>
          </div>
          <div class="speed-gauge" role="img" aria-label="${p} percent chance of selling in ${esc(r.threshold_days)} days or less">
            <span class="speed-gauge-num ${tone(r.outlook)}">${p}%</span>
            <span class="speed-gauge-label">chance the median home sells in ≤${esc(r.threshold_days)} days in ${esc(r.forecast_window)}</span>
          </div>
        </div>
        <div class="speed-meter" aria-hidden="true"><span class="speed-bar-fill ${tone(r.outlook)}" style="width:${p}%"></span></div>
        <div class="speed-metrics">
          <div><span>Median days on market</span><strong>${num(c.median_days_on_market, " days")}</strong></div>
          <div><span>Median sale price</span><strong>${money(c.median_sale_price)}</strong></div>
          <div><span>Homes sold</span><strong>${num(c.homes_sold)}</strong></div>
          <div><span>Sale-to-list</span><strong>${num(c.sale_to_list_pct, "%")}</strong></div>
          <div><span>Months of supply</span><strong>${num(c.months_of_supply)}</strong></div>
          <div><span>Listings with price drops</span><strong>${num(c.pct_active_with_price_drops, "%")}</strong></div>
        </div>
        ${historyChart(r.history, r.threshold_days)}
        <p class="sheet-note">Latest Redfin window: ${esc(r.current_window)} · single-family homes · ${esc(r.source_name)} (as of ${esc(r.as_of)}).</p>
        <button type="button" class="pixel-btn teal" id="speed-ask">💬 Ask MIA what this means for me</button>
      </div>`;
    $("speed-ask").addEventListener("click", () => {
      if (window.MIA_TABS) window.MIA_TABS.show("chat", { noFocus: true });
      if (api() && !api().isBusy()) api().send(`How fast do homes sell in ZIP ${r.zip}? What does that mean for me as a buyer?`);
    });
  }

  async function showZip(zip) {
    zip = String(zip || "").trim();
    if (!/^33[0-4]\d{2}$/.test(zip)) {
      renderResult({ found: false, zip: zip || "?", reason: "Type a 5-digit South Florida ZIP code (330xx–334xx), like 33127." });
      return;
    }
    state.zip = zip;
    $("speed-zip").value = zip;
    try {
      renderResult(await api().get("/api/market-speed?zip=" + encodeURIComponent(zip)));
    } catch (err) {
      renderResult({ found: false, zip, reason: err.message || "Market Speed can't be reached right now." });
    }
    renderList();
  }

  function loadOverview() {
    if (state.overview) return Promise.resolve(state.overview);
    if (state.loading) return state.loading;
    if (!api()) return Promise.resolve(null);
    state.loading = api().get("/api/market-speed").then((o) => {
      state.overview = o;
      renderModel(o);
      renderList();
      return o;
    }).catch(() => {
      $("speed-model").textContent = "Market Speed can't be reached right now.";
      return null;
    }).finally(() => { state.loading = null; });
    return state.loading;
  }

  async function open() {
    const o = await loadOverview();
    if (o && o.available && !state.zip) {
      // Start with the fastest Miami-Dade ZIP so the card is never empty.
      const first = o.zips.filter((z) => z.county === "Miami-Dade").sort((a, b) => b.probability_fast - a.probability_fast)[0];
      if (first) showZip(first.zip);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!$("panel-speed")) return;
    $("speed-form").addEventListener("submit", (e) => { e.preventDefault(); showZip($("speed-zip").value); });
    $("speed-county").addEventListener("change", renderList);
    $("speed-sort").addEventListener("change", renderList);
    $("speed-list").addEventListener("click", (e) => {
      const row = e.target.closest && e.target.closest("[data-zip]");
      if (row) { showZip(row.dataset.zip); $("speed-result").scrollIntoView({ behavior: "smooth", block: "nearest" }); }
    });
    document.addEventListener("mia:tab", (e) => { if (e.detail && e.detail.tab === "speed") open(); });
    if (location.hash === "#speed") open();
  });

  // Other tabs can open a ZIP here, e.g. MIA_SPEED.show("33127").
  window.MIA_SPEED = {
    show: (zip) => {
      if (window.MIA_TABS) window.MIA_TABS.show("speed", { noFocus: true });
      loadOverview().then(() => showZip(zip));
    },
  };
})();
