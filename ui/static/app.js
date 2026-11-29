/**
 * MIA — Miami-Dade Home & Condo Advisor (buyer-facing page).
 *
 * Only what a home buyer needs: chat, sources, market snapshot, payment estimator, sign in.
 * Developer tools (API keys, audits, red-team, review queue, telemetry) live in admin.js at /admin.
 */
(function () {
  "use strict";

  // Plain-language status text. The server's internal step labels are not shown to buyers.
  const STATE_NOTES = {
    breathing: "Ready to help",
    listening: "Reading your question…",
    searching: "Looking up official sources…",
    working:   "Working on it…",
    solving:   "Running the numbers…",
    composing: "Double-checking the answer…",
    shaping:   "Saving…",
  };

  let heroOrb = null;
  let chatOrb = null;
  let chatBusy = false;
  // Sign-in was removed from the buyer page; clear any token a previous version stored.
  try { localStorage.removeItem("mia_auth_token"); } catch (_) { /* ignore */ }
  let webSearchReady = false;
  let sourceNames = {};
  window.MIA_SOURCE_NAMES = sourceNames; // graph-modal.js shows friendly names too
  // Sources that are hand-made demo files (manifest "sample": true), labeled everywhere they appear.
  const sampleSources = new Set();
  window.MIA_SAMPLE_SOURCES = sampleSources;
  const SAMPLE_TITLE = "Sample data: a hand-made demo file for this class project, not the real published document.";

  // One conversation memory per browser tab.
  const chatSessionId = (() => {
    const make = () => ((window.crypto && crypto.randomUUID) ? crypto.randomUUID()
      : `s_${Date.now()}_${Math.random().toString(36).slice(2)}`);
    try {
      let id = sessionStorage.getItem("mia_chat_session");
      if (!id) {
        id = make();
        sessionStorage.setItem("mia_chat_session", id);
      }
      return id;
    } catch (_) {
      return make();
    }
  })();

  /* ------------------------------------------------------------------ helpers */
  function el(id) {
    return document.getElementById(id);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function money(n) {
    return `$${Number(n || 0).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
  }

  function friendlyDate(iso) {
    const s = String(iso || "");
    const m = s.match(/^(\d{4})-(\d{2})(?:-(\d{2}))?/);
    if (!m) return s;
    const d = new Date(Date.UTC(+m[1], +m[2] - 1, m[3] ? +m[3] : 1));
    const opts = m[3] ? { month: "short", day: "numeric", year: "numeric" } : { month: "short", year: "numeric" };
    return d.toLocaleDateString("en-US", { ...opts, timeZone: "UTC" });
  }

  function sourceName(id) {
    return sourceNames[id] || String(id || "").replace(/_/g, " ");
  }

  /** Read a number input; empty/invalid → fallback, but a real 0 stays 0. */
  function numInput(id, fallback, { min = 0, max = Infinity } = {}) {
    const node = el(id);
    const raw = node ? String(node.value).trim() : "";
    const n = raw === "" ? NaN : Number(raw);
    if (!Number.isFinite(n)) return { value: fallback, error: null };
    if (n < min || n > max) {
      const label = (node && node.labels && node.labels[0] && node.labels[0].textContent) || id;
      return { value: n, error: `${label} must be between ${min} and ${max === Infinity ? "∞" : max}.` };
    }
    return { value: n, error: null };
  }

  function ensureUmamiScript(scriptUrl, websiteId) {
    if (!scriptUrl || !websiteId || el("umami-tracker-script")) return;
    const s = document.createElement("script");
    s.id = "umami-tracker-script";
    s.defer = true;
    s.src = scriptUrl;
    s.setAttribute("data-website-id", websiteId);
    document.head.appendChild(s);
  }

  function trackUmami(eventName, category) {
    try {
      if (window.umami && typeof window.umami.track === "function") {
        window.umami.track(eventName, { category: category || "ui" });
      }
    } catch (_) {
      /* ignore adblocker/script errors */
    }
  }

  /* ---------------------------------------------------------------- network */
  const OFFLINE_MSG = "MIA can't be reached right now. Please try again in a moment.";

  async function apiFetch(path, init) {
    let res;
    try {
      res = await fetch(path, { ...init, headers: { Accept: "application/json", ...(init.headers || {}) } });
    } catch (_) {
      throw new Error(OFFLINE_MSG);
    }
    let data;
    try {
      data = await res.json();
    } catch (_) {
      throw new Error(OFFLINE_MSG);
    }
    if (!res.ok) throw new Error(data.error || "Something went wrong. Please try again.");
    return data;
  }

  const apiGet = (path, headers) => apiFetch(path, { headers: headers || {} });
  const apiPost = (path, body) => apiFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });

  /* ---- Source viewer modal: Esc / backdrop click closes it ---- */
  let modalReturnFocus = null;
  function closeModal(id) {
    const m = el(id);
    if (!m || m.style.display === "none") return;
    m.style.display = "none";
    if (modalReturnFocus && typeof modalReturnFocus.focus === "function") modalReturnFocus.focus();
    modalReturnFocus = null;
  }
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    document.querySelectorAll(".modal-backdrop").forEach((m) => {
      if (m.style.display !== "none") closeModal(m.id);
    });
  });
  document.addEventListener("click", (e) => {
    if (e.target && e.target.classList && e.target.classList.contains("modal-backdrop")) closeModal(e.target.id);
  });

  /* ------------------------------------------------------------- orb status */
  function setOrbState(state, customText) {
    if (heroOrb) heroOrb.setState(state);
    if (chatOrb) chatOrb.setState(state);
    const label = el("orb-state-label");
    if (label) label.textContent = customText || STATE_NOTES[state] || STATE_NOTES.breathing;
  }

  async function playStepChoreography(steps) {
    const states = (Array.isArray(steps) && steps.length ? steps.map((s) => s.state) : ["listening", "searching", "composing"]);
    for (const st of states) {
      setOrbState(st || "working");
      await new Promise((r) => setTimeout(r, 250));
    }
    setOrbState("breathing");
  }

  /* ------------------------------------------------------- public page data */
  async function loadPublicInfo() {
    try {
      const info = await apiGet("/api/public");
      Object.assign(sourceNames, info.source_names || {});
      (info.sample_sources || []).forEach((id) => sampleSources.add(id));
      webSearchReady = Boolean(info.web_search_available);
      const row = el("web-search-row");
      if (row) row.hidden = !webSearchReady;
      renderMarketSnapshot(info.stats || []);
      if (syncRateFromStats(info.stats || [])) runMortgageCalc();
      ensureUmamiScript(info.umami_script_url, info.umami_website_id);
    } catch (err) {
      renderMarketSnapshot([]);
      console.error("Public info error:", err);
    }
  }

  function formatStatValue(val, unit) {
    const n = Number(val);
    const u = String(unit || "").toLowerCase();
    if (u === "usd") return `$${n.toLocaleString()}`;
    if (u === "percent" || u === "pct") return `${n}%`;
    if (u === "months") return `${n} months`;
    if (u === "days") return `${n} days`;
    return n.toLocaleString();
  }

  function renderMarketSnapshot(stats) {
    const box = el("stats-registry-cards");
    if (!box) return;
    if (!stats.length) {
      box.innerHTML = `<p class="panel-subtitle">Market numbers aren't available right now.</p>`;
      return;
    }
    const pick = (metric, ptype) =>
      stats.find((s) => s.metric === metric && (!ptype || s.property_type === ptype)) ||
      (ptype ? null : stats.find((s) => s.metric === metric));

    const items = [
      { label: "30-yr fixed rate", row: pick("rate_30y_fixed") },
      { label: "15-yr fixed rate", row: pick("rate_15y_fixed") },
      { label: "Condo median price", row: pick("median_sale_price", "condo") },
      { label: "House median price", row: pick("median_sale_price", "single_family") },
    ].filter((x) => x.row);

    const anySample = items.some((it) => sampleSources.has(it.row.source_id));
    box.innerHTML = items.map((it) => {
      const sample = sampleSources.has(it.row.source_id);
      return `
      <div class="snapshot-item${sample ? " is-sample" : ""}" title="${escapeHtml(sample ? SAMPLE_TITLE : (it.row.quote || ""))}">
        <span class="snapshot-label">${escapeHtml(it.label)}${sample ? ' <span class="badge sample">SAMPLE</span>' : ""}</span>
        <span class="snapshot-val num">${escapeHtml(formatStatValue(it.row.value, it.row.unit))}</span>
        <span class="snapshot-src">${escapeHtml(sourceName(it.row.source_id))} · ${escapeHtml(friendlyDate(it.row.as_of))}</span>
      </div>`;
    }).join("") + (anySample
      ? `<p class="sample-footnote">🧪 <strong>SAMPLE</strong> numbers come from demo files made for this class project, not live market reports.</p>`
      : "");
  }

  /** Pre-fill the Rate field from the official weekly rate instead of a hard-coded number. */
  function syncRateFromStats(stats) {
    const row = (stats || []).find((s) => s.metric === "rate_30y_fixed");
    const rateInput = el("calc-rate");
    if (row && rateInput && !rateInput.dataset.userEdited && String(rateInput.value) !== String(row.value)) {
      rateInput.value = row.value;
      rateInput.title = `Average 30-year rate from ${sourceName(row.source_id)}, ${friendlyDate(row.as_of)}`;
      return true;
    }
    return false;
  }

  /* ------------------------------------------------------------------- chat */
  function citeLabel(num, s) {
    if (!s) return `[${num}]`;
    if (s.section) return `§ ${s.section}`;
    const name = s.source_name || sourceName(s.source_id);
    return name.length > 26 ? `${name.slice(0, 25)}…` : name;
  }

  function formatChatBody(text, sources) {
    let raw = String(text ?? "").trim();
    let disclaimer = "";
    const discRe = /(I'm not a licensed real estate agent[^\n]*)$/i;
    const dm = raw.match(discRe);
    if (dm) {
      disclaimer = dm[1];
      raw = raw.replace(discRe, "").trim();
    }

    const srcByRef = {};
    (sources || []).forEach((s) => { srcByRef[String(s.ref)] = s; });

    const formatInline = (line) => {
      let safe = escapeHtml(line);
      safe = safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      safe = safe.replace(/`([^`]+)`/g, '<code class="mono" style="color:var(--accent-teal-soft);">$1</code>');
      safe = safe.replace(/(^|\s)_(.+?)_(?=\s|$|[.,;:!?])/g, "$1<em>$2</em>");
      safe = safe.replace(/\[(\d+)\]/g, (_, num) => {
        const s = srcByRef[num];
        if (!s) return "";
        const sample = s.sample || sampleSources.has(s.source_id);
        return `<button type="button" class="cite-node-chip${sample ? " is-sample" : ""}" data-cite-node="cite:${escapeHtml(num)}" ` +
          `title="${escapeHtml(sample ? SAMPLE_TITLE : "Read the official text of this source")}">` +
          `${sample ? "🧪" : "📄"} ${escapeHtml(citeLabel(num, s))}${sample ? " · sample" : ""}</button>`;
      });
      return safe;
    };

    const htmlBlocks = raw.split(/\n{2,}/).map((block) => {
      const lines = block.split("\n").map((l) => l.trim()).filter(Boolean);
      if (lines.length && lines.every((l) => l.startsWith("- ") || l.startsWith("• "))) {
        return `<ul>${lines.map((l) => `<li>${formatInline(l.replace(/^[-•]\s+/, ""))}</li>`).join("")}</ul>`;
      }
      return `<p>${lines.map(formatInline).join("<br/>")}</p>`;
    });

    if (disclaimer) htmlBlocks.push(`<div class="msg-disclaimer">${escapeHtml(disclaimer)}</div>`);
    return `<div class="msg-content">${htmlBlocks.join("")}</div>`;
  }

  function appendChatMessage(role, text, meta) {
    const stream = el("chat-stream");
    const row = document.createElement("div");
    row.className = `msg-row ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.setAttribute("aria-hidden", "true");
    if (window.drawPixelSprite) {
      window.drawPixelSprite(avatar, role === "user" ? "buyer" : "bot", 4);
    } else {
      avatar.textContent = role === "user" ? "YOU" : "MIA";
    }

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    if (role === "user") {
      if (meta && meta.photoUrl) {  // property lookup: show the buyer's photo above their message
        const img = document.createElement("img");
        img.className = "msg-photo-thumb";
        img.src = meta.photoUrl;
        img.alt = "Your property photo";
        bubble.appendChild(img);
      }
      bubble.appendChild(document.createTextNode(text));
    } else {
      bubble.innerHTML = formatChatBody(text, (meta && meta.sources) || []);
    }

    if (meta && role === "assistant") {
      const subgraph = meta.subgraph || { nodes: [], edges: [] };
      const cited = (meta.sources || []).filter((s) => s.source_id && s.source_id !== "google_web_search").length;
      const bar = document.createElement("div");
      bar.className = "msg-meta-bar";
      const check = meta.guardrails_passed
        ? `<span class="badge teal" title="Numbers and citations were checked against the sources">✓ Checked against official sources</span>`
        : `<span class="badge amber" title="Some parts could not be matched to a source">⚠ Please double-check this answer</span>`;
      const web = (meta.web_results || []).length
        ? `<span class="badge purple" title="Also used recent web pages, which are not verified like official sources">🌐 Includes web results</span>`
        : "";
      const srcBtn = cited && (subgraph.nodes || []).length > 1
        ? `<button type="button" class="cite-node-chip" data-open-graph-modal="cite:1" style="margin-left:auto;">📚 View ${cited} source${cited === 1 ? "" : "s"}</button>`
        : "";
      const usesSample = (meta.sources || []).some((s) => s.sample || sampleSources.has(s.source_id));
      const sampleBadge = usesSample
        ? `<span class="badge sample" title="${escapeHtml(SAMPLE_TITLE)}">🧪 Uses sample data</span>`
        : "";
      // Don't call sample files "official": the check only means the answer matches the sources it cites.
      const checkHtml = usesSample && meta.guardrails_passed
        ? `<span class="badge teal" title="Numbers and citations match the cited sources">✓ Matches its sources</span>`
        : check;
      bar.innerHTML = `${checkHtml}${sampleBadge}${web}${srcBtn}`;
      bubble.appendChild(bar);

      bubble.querySelectorAll("[data-cite-node]").forEach((btn) => {
        btn.addEventListener("click", () => {
          trackUmami("inspect_citation_node", btn.dataset.citeNode);
          if (window.updateLiveGraph) window.updateLiveGraph(subgraph, btn.dataset.citeNode);
          if (window.openCitationGraphModal) window.openCitationGraphModal(subgraph, btn.dataset.citeNode);
        });
      });
      bubble.querySelectorAll("[data-open-graph-modal]").forEach((btn) => {
        btn.addEventListener("click", () => {
          trackUmami("open_graph_modal", btn.dataset.openGraphModal);
          if (window.openCitationGraphModal) window.openCitationGraphModal(subgraph, btn.dataset.openGraphModal);
        });
      });
    }

    row.appendChild(avatar);
    row.appendChild(bubble);
    stream.appendChild(row);
    stream.scrollTop = stream.scrollHeight;
  }

  function setChatBusy(busy) {
    chatBusy = busy;
    const input = el("chat-input");
    const send = el("btn-send-chat");
    input.disabled = busy;
    send.disabled = busy;
    send.textContent = busy ? "Thinking…" : "Send ▶";
    document.querySelectorAll(".prompt-chip").forEach((c) => { c.disabled = busy; });
    el("chat-stream").setAttribute("aria-busy", busy ? "true" : "false");
  }

  function showTypingIndicator() {
    const stream = el("chat-stream");
    const row = document.createElement("div");
    row.className = "msg-row assistant typing-row";
    row.id = "typing-indicator";
    row.innerHTML = `<div class="msg-avatar" aria-hidden="true">MIA</div>
      <div class="msg-bubble"><span class="typing-dots" aria-label="MIA is thinking"><i></i><i></i><i></i></span></div>`;
    stream.appendChild(row);
    stream.scrollTop = stream.scrollHeight;
  }

  function hideTypingIndicator() {
    const row = el("typing-indicator");
    if (row) row.remove();
  }

  /** opts.property = {lookup_id, folio} from property-lookup.js; opts.photoUrl shows the photo in the bubble. */
  async function sendChatMessage(message, opts) {
    opts = opts || {};
    if (chatBusy || !message || !message.trim()) return;
    appendChatMessage("user", message, opts.photoUrl ? { photoUrl: opts.photoUrl } : null);
    el("chat-input").value = "";
    setChatBusy(true);
    showTypingIndicator();
    setOrbState("listening");

    try {
      const useWeb = webSearchReady && el("toggle-google-search").checked;
      trackUmami("chat_query", useWeb ? "web" : "official");
      const resp = await apiPost("/api/chat", {
        message: message.trim(),
        session_id: chatSessionId,
        use_google_search: useWeb,
        ...(opts.property ? { property: opts.property } : {}),
      });
      hideTypingIndicator();
      if (window.updateLiveGraph && resp.subgraph) window.updateLiveGraph(resp.subgraph, "cite:1");
      appendChatMessage("assistant", resp.answer, resp);
      playStepChoreography(resp.steps);
    } catch (err) {
      hideTypingIndicator();
      setOrbState("breathing");
      appendChatMessage("assistant", `Sorry — I couldn't answer that. ${err.message}`);
    } finally {
      setChatBusy(false);
      el("chat-input").focus();
    }
  }

  /* ------------------------------------------------------ payment estimator */
  function readCalcInputs() {
    const fields = {
      price: numInput("calc-price", 525000, { min: 1000 }),
      down_pct: numInput("calc-down", 20, { min: 0, max: 100 }),
      rate: numInput("calc-rate", 7.32, { min: 0, max: 30 }),
      hoa: numInput("calc-hoa", 0, { min: 0 }),
      taxes: numInput("calc-taxes", 0, { min: 0 }),
      insurance: numInput("calc-ins", 0, { min: 0 }),
    };
    const errors = Object.values(fields).map((f) => f.error).filter(Boolean);
    const values = Object.fromEntries(Object.entries(fields).map(([k, f]) => [k, f.value]));
    return { values, errors };
  }

  function showCalcError(msg) {
    el("res-mortgage").innerHTML = `<span class="badge rose" role="alert">${escapeHtml(msg)}</span>`;
  }

  async function runMortgageCalc() {
    const { values, errors } = readCalcInputs();
    if (errors.length) return showCalcError(errors[0]);
    setOrbState("solving");
    const args = { ...values, term_yrs: 30 };
    try {
      const { result: r } = await apiPost("/api/tools/calculate", { tool: "mortgage_payment", args });
      el("res-mortgage").innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:baseline; margin-bottom:8px;">
          <span class="pixel-title" style="font-size:10px; color:var(--text-secondary);">ESTIMATED MONTHLY</span>
          <strong class="num" style="font-size:19px; color:var(--accent-teal-soft);">${money(r.monthly_total)}/mo</strong>
        </div>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; font-size:12px;">
          <div>Loan: <strong class="num">${money(r.loan_amount)}</strong></div>
          <div>Principal &amp; interest: <strong class="num">${money(r.principal_interest)}</strong></div>
          <div>Taxes: <strong class="num">${money(args.taxes / 12)}</strong></div>
          <div>Insurance: <strong class="num">${money(args.insurance / 12)}</strong></div>
          <div>HOA: <strong class="num">${money(args.hoa)}</strong></div>
        </div>
        <p class="calc-footnote">30-year fixed estimate. Doesn't include PMI, flood insurance or special assessments.</p>`;
    } catch (err) {
      showCalcError(err.message);
    } finally {
      setOrbState("breathing");
    }
  }

  /* ------------------------------------------------------------------- init */
  document.addEventListener("DOMContentLoaded", () => {
    if (window.ThinkingOrb) {
      heroOrb = new window.ThinkingOrb(el("hero-orb-mount"), { preset: "hero", state: "breathing" });
      chatOrb = new window.ThinkingOrb(el("chat-avatar-orb"), { preset: "inline", state: "breathing" });
    }
    if (window.drawPixelSprite) window.drawPixelSprite(el("brand-pixel-icon"), "palm", 3);

    appendChatMessage(
      "assistant",
      "Hi! I'm **MIA**, your Miami-Dade home and condo advisor. Ask me about condo rules, building inspections, " +
      "flood disclosure, homestead savings, or what your monthly payment would be. Tap a 📄 source in my answers " +
      "to read the official text."
    );

    // Chat
    el("chat-form").addEventListener("submit", (e) => {
      e.preventDefault();
      sendChatMessage(el("chat-input").value);
    });
    document.querySelectorAll(".prompt-chip").forEach((chip) => {
      chip.addEventListener("click", () => sendChatMessage(chip.dataset.prompt));
    });
    el("btn-reset-chat").addEventListener("click", async () => {
      if (chatBusy) return;
      try {
        await apiPost("/api/chat", { reset: true, session_id: chatSessionId });
      } catch (err) {
        console.error("Reset error:", err);
      }
      el("chat-stream").innerHTML = "";
      document.dispatchEvent(new CustomEvent("mia:chat-reset"));
      appendChatMessage("assistant", "New chat started. What would you like to know about buying in Miami-Dade?");
    });

    // Payment estimator
    el("btn-calc-mortgage").addEventListener("click", () => {
      trackUmami("calculator_use", "mortgage_payment");
      runMortgageCalc();
    });
    el("calc-rate").addEventListener("input", () => { el("calc-rate").dataset.userEdited = "1"; });
    document.querySelectorAll(".calc-grid input").forEach((inp) => {
      inp.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          runMortgageCalc();
        }
      });
    });
    el("btn-ask-budget").addEventListener("click", () => {
      const { values: v, errors } = readCalcInputs();
      if (errors.length) return showCalcError(errors[0]);
      const fmt = (n) => n.toLocaleString("en-US");
      sendChatMessage(
        `What is the monthly payment on a $${fmt(v.price)} Miami property with ${v.down_pct}% down at ${v.rate}% interest, ` +
        `$${fmt(v.taxes)} annual taxes, $${fmt(v.insurance)} insurance, and $${fmt(v.hoa)} monthly HOA?`
      );
    });
    runMortgageCalc();
    loadPublicInfo();
  });

  /* ------------------------------------------------------------------- tabs */
  // Three tabs: Property Lookup (main, opens first), Market Speed and Ask MIA. #speed / #chat in the URL picks one.
  const TAB_PANELS = { lookup: "panel-lookup", speed: "panel-speed", chat: "panel-chatbot" };

  function showTab(name, opts) {
    if (!TAB_PANELS[name]) name = "lookup";
    document.querySelectorAll(".main-tabs .tab-btn").forEach((b) => {
      const on = b.dataset.tab === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
      b.setAttribute("tabindex", on ? "0" : "-1");
    });
    Object.entries(TAB_PANELS).forEach(([tab, id]) => {
      const panel = el(id);
      if (panel) panel.classList.toggle("active", tab === name);
    });
    if (history.replaceState) history.replaceState(null, "", name === "lookup" ? location.pathname + location.search : "#" + name);
    if (name === "chat" && !(opts && opts.noFocus)) {
      const input = el("chat-input");
      if (input && !input.disabled) input.focus();
    }
    document.dispatchEvent(new CustomEvent("mia:tab", { detail: { tab: name } }));
  }

  document.addEventListener("DOMContentLoaded", () => {
    const tabs = [...document.querySelectorAll(".main-tabs .tab-btn")];
    tabs.forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
    const list = document.querySelector(".main-tabs");
    if (list) {
      list.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
        const i = tabs.indexOf(document.activeElement);
        if (i < 0) return;
        const next = tabs[(i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length];
        showTab(next.dataset.tab, { noFocus: true });
        next.focus();
        e.preventDefault();
      });
    }
    document.addEventListener("click", (e) => {
      const go = e.target.closest && e.target.closest("[data-go-tab]");
      if (go) showTab(go.dataset.goTab);
    });
    const tabFromHash = () => ({ "#chat": "chat", "#speed": "speed" })[location.hash] || "lookup";
    showTab(tabFromHash(), { noFocus: true });
    window.addEventListener("hashchange", () => showTab(tabFromHash(), { noFocus: true }));
  });

  window.MIA_TABS = { show: showTab };

  // Used by property-lookup.js (kept separate so this file barely changes).
  window.MIA_CHAT = {
    send: sendChatMessage,
    sessionId: chatSessionId,
    isBusy: () => chatBusy,
    post: apiPost,
    get: apiGet,
    setOrbState,
  };
})();
