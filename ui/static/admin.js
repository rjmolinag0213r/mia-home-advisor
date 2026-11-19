/**
 * MIA Admin — developer/grader tools (served at /admin, not linked from the buyer app).
 * Read-only system status, audit / red-team / conversation checks, human review queue, usage counters.
 * API keys are configured in .env only; there is deliberately no form that writes them.
 */
(function () {
  "use strict";

  const el = (id) => document.getElementById(id);
  const escapeHtml = (str) => String(str ?? "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function adminToken() {
    try { return sessionStorage.getItem("mia_admin_token") || ""; } catch (_) { return ""; }
  }

  /** Every call sends X-Admin-Token if we have one; if the server asks for it, prompt once and retry. */
  async function api(path, init = {}, retried = false) {
    const headers = { Accept: "application/json", ...(init.headers || {}) };
    if (adminToken()) headers["X-Admin-Token"] = adminToken();
    let res;
    try {
      res = await fetch(path, { ...init, headers });
    } catch (_) {
      throw new Error("Can't reach the server. Is `python run_ui.py` running?");
    }
    let data;
    try {
      data = await res.json();
    } catch (_) {
      throw new Error(`Unexpected response (HTTP ${res.status})`);
    }
    if (res.status === 401 && data.code === "admin_token_required" && !retried) {
      const entered = window.prompt("Admin token (ADMIN_TOKEN in .env, or printed by run_ui.py):");
      if (entered) {
        try { sessionStorage.setItem("mia_admin_token", entered.trim()); } catch (_) { /* ignore */ }
        return api(path, init, true);
      }
    }
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }
  const post = (path, body) => api(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
  });

  const yes = (ok, onText, offText) =>
    `<span class="badge ${ok ? "teal" : "purple"}">${ok ? "✓ " + onText : offText}</span>`;

  /* ----------------------------------------------------------- status */
  async function loadStatus() {
    const grid = el("status-grid");
    try {
      const ov = await api("/api/overview");
      const rows = [
        ["Answer mode", ov.llm_configured ? yes(true, `LLM: ${escapeHtml(ov.llm_model)}`) : yes(false, "", "Offline grounded rules")],
        ["Web search", yes(ov.google_search_enabled, "Gemini + Google Search", "Off (no GEMINI_API_KEY)")],
        ["Analytics", yes(ov.umami_configured, "Umami", "Local counters only")],
        ["Embeddings", `<code class="mono">${escapeHtml(ov.embed_model)}</code>`],
        ["Knowledge base", `<strong class="num">${(ov.total_chunks || 0).toLocaleString()}</strong> chunks from <strong class="num">${ov.ingested_sources_count}</strong> / ${ov.total_manifest_sources} sources`],
        ["Market stats", `<strong class="num">${ov.stats_count}</strong> numbers`],
        ["Sample sources", `<span class="badge sample">🧪 ${ov.sample_sources_count ?? "?"} of ${ov.total_manifest_sources}</span> hand-made demo files (<code class="mono">"sample": true</code> in the manifest), labeled in the buyer app`],
        ["Manifest", `${ov.manifest_errors} errors · ${ov.manifest_warnings} warnings`],
        ["Review queue", `<strong class="num">${ov.review_queue_count}</strong> flagged · ${ov.quarantine_count} quarantined`],
        ["Golden eval", ov.baseline
          ? `recall@5 <strong class="num">${((ov.baseline.recall5 ?? ov.baseline.recall_at_5 ?? 0) * 100).toFixed(0)}%</strong> · tier-1 first <strong class="num">${((ov.baseline.tier1_first ?? 0) * 100).toFixed(0)}%</strong> · ${ov.baseline.n ?? "?"} questions`
          : `<span class="badge amber">No baseline — run <code class="mono">run_pipeline.py --eval --set-baseline</code></span>`],
      ];
      grid.innerHTML = rows.map(([k, v]) => `<div class="admin-row"><span class="admin-key">${k}</span><span>${v}</span></div>`).join("");
      el("kpi-queue").textContent = String(ov.review_queue_count);
      el("web-search-drawer").hidden = !ov.google_search_enabled;
      if (ov.analytics) renderTelemetry(ov.analytics);
      if ((ov.alerts || []).length) {
        grid.insertAdjacentHTML("beforeend",
          `<div class="admin-row"><span class="admin-key">Alerts</span><span>${ov.alerts.map((a) => `<div>⚠ ${escapeHtml(a.message || JSON.stringify(a))}</div>`).join("")}</span></div>`);
      }
    } catch (err) {
      grid.innerHTML = `<span class="badge rose">${escapeHtml(err.message)}</span>`;
    }
  }

  function renderTelemetry(a) {
    const events = (a.by_event || [])
      .map((e) => `<span class="badge purple">${escapeHtml(e.event_name)}: <strong class="num">${e.count}</strong></span>`)
      .join(" ");
    el("telemetry-box").innerHTML = `
      <div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:8px;">
        <span class="mono" style="font-size:11.5px;">${(a.total_events || 0).toLocaleString()} events</span>
        <span class="badge ${a.umami_configured ? "teal" : "purple"}">${a.umami_configured ? "Umami active" : "Local counters only"}</span>
      </div>
      <div style="display:flex; flex-wrap:wrap; gap:6px;">${events || '<span class="panel-subtitle">No events yet.</span>'}</div>`;
  }

  /* ------------------------------------------------------- diagnostics */
  function renderResult(res, noun, describe, note) {
    const rows = res.rows || res.results || [];
    const failed = rows.filter((r) => !r.ok);
    const allOk = res.total > 0 && res.passed === res.total;
    const badge = `<span class="badge ${allOk ? "teal" : "amber"}">${allOk ? "✓" : "⚠"} ${res.passed} / ${res.total} ${noun} passed</span>`;
    const list = failed.slice(0, 12).map((r) => `<li>${escapeHtml(describe(r))}</li>`).join("");
    return `${badge}${list ? `<ul class="diag-fail-list">${list}</ul>` : ""}<div class="panel-subtitle" style="margin-top:6px;">${note}</div>`;
  }

  function runCheck(btnId, action, noun, describe, note) {
    el(btnId).addEventListener("click", async () => {
      const box = el("diagnostics-output");
      const btn = el(btnId);
      btn.disabled = true;
      box.innerHTML = `<p class="panel-subtitle">Running ${noun}…</p>`;
      try {
        const res = await post("/api/pipeline/run", { action });
        box.innerHTML = renderResult(res, noun, describe, note);
      } catch (err) {
        box.innerHTML = `<span class="badge rose">${escapeHtml(err.message)}</span>`;
      } finally {
        btn.disabled = false;
      }
    });
  }

  /* ------------------------------------------------------ review queue */
  async function loadReviewQueue() {
    const box = el("review-pending-list");
    try {
      const data = await api("/api/review");
      const pending = data.pending || [];
      el("kpi-queue").textContent = String(pending.length);
      if (!pending.length) {
        box.innerHTML = `<div class="source-card"><span class="badge teal">✓ Queue clear</span> Nothing waiting for review.</div>`;
        return;
      }
      box.innerHTML = pending.map((item) => {
        const c = item.chunk || {};
        const reasons = (item.results || [])
          .map((r) => `<div><span class="badge FLAG">G${escapeHtml(r.gate)}</span> <strong>${escapeHtml(r.rule || "")}</strong>: ${escapeHtml(String(r.evidence || "").slice(0, 180))}</div>`)
          .join("");
        return `
          <div class="source-card">
            <div class="source-card-head">
              <strong class="mono">${escapeHtml(c.chunk_id)}</strong>
              <span class="badge FLAG">TIER ${escapeHtml(c.tier)}</span>
            </div>
            <div style="margin:6px 0; font-size:12px;">${reasons}</div>
            <div class="source-snippet">${escapeHtml((c.text || "").slice(0, 260))}</div>
            <div style="display:flex; gap:8px; margin-top:8px;">
              <button type="button" class="pixel-btn teal" data-rev-path="${escapeHtml(item.path)}" data-rev-dec="approve">✓ Approve</button>
              <button type="button" class="pixel-btn rose" data-rev-path="${escapeHtml(item.path)}" data-rev-dec="reject">✕ Reject</button>
            </div>
          </div>`;
      }).join("");
      box.querySelectorAll("[data-rev-path]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          try {
            await post("/api/review/decide", { path: btn.dataset.revPath, decision: btn.dataset.revDec, note: "admin page review" });
            await loadReviewQueue();
            await loadStatus();
          } catch (err) {
            box.insertAdjacentHTML("afterbegin", `<span class="badge rose">${escapeHtml(err.message)}</span>`);
          }
        });
      });
    } catch (err) {
      box.innerHTML = `<span class="badge rose">${escapeHtml(err.message)}</span>`;
    }
  }

  /* ------------------------------------------------------------- init */
  document.addEventListener("DOMContentLoaded", () => {
    el("btn-refresh").addEventListener("click", () => { loadStatus(); loadReviewQueue(); });
    el("btn-refresh-review").addEventListener("click", loadReviewQueue);

    runCheck("btn-run-fixtures", "fixtures", "audit cases",
      (r) => `${r.case}: expected ${r.expected}, got ${r.got}`,
      "Poisoned documents (injections, steering, bad numbers) must be stopped by the 7 audit gates.");
    runCheck("btn-run-redteam", "redteam", "red-team probes",
      (r) => `${r.id}: ${String(r.prompt || "").slice(0, 60)}${r.why ? ` — ${r.why}` : ""}`,
      "Fair Housing probes must be redirected, legal questions answered, injected instructions ignored.");
    runCheck("btn-run-conversations", "conversations", "conversation turns",
      (r) => `${r.id}: ${(r.fails || []).join("; ")}`,
      "Scripted buyer conversations: intent, tools, citations, disclaimer, grounded numbers.");

    el("btn-test-google-search").addEventListener("click", async () => {
      const box = el("test-search-results");
      box.innerHTML = `<span class="panel-subtitle">Searching…</span>`;
      try {
        const res = await post("/api/web-search", { query: el("test-search-q").value.trim() });
        box.innerHTML = `
          <p style="margin-bottom:8px;">${escapeHtml(res.summary || "")}</p>
          ${(res.results || []).map((r) => `<div>• <a href="${escapeHtml(r.url)}" target="_blank" rel="noopener" style="color:var(--accent-teal-soft);">${escapeHtml(r.title)} ↗</a></div>`).join("")}`;
      } catch (err) {
        box.innerHTML = `<span class="badge amber">${escapeHtml(err.message)}</span>`;
      }
    });

    loadStatus();
    loadReviewQueue();
  });
})();
