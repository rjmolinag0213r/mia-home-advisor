/**
 * Property photo lookup (buyer page).
 *
 * Mode menu → (first time) permission explainer → camera / gallery → photo + location check →
 * pick the lot on a small map → MIA answers in the chat with the county record [1] and photo notes [2].
 *
 * Privacy: the photo is shrunk on the phone (~1024 px) and sent once to /api/property/lookup, which
 * analyzes it and drops it. Location is read once per lookup, never in the background.
 * Location sources, best first: GPS stored in the photo → the phone's location → typed address.
 */
(function () {
  "use strict";

  const PRIMED_KEY = "mia_property_perm_primed";
  const MAX_SIDE = 1024;

  const state = {
    config: { provider: "sample", photo_analysis: false, demo_locations: [], max_image_bytes: 600000 },
    steps: [],            // back-button history
    photoUrl: "",         // shrunk JPEG data URL (kept only in this page's memory)
    photoGps: null,       // {lat, lon, heading} from EXIF
    device: null,         // {lat, lon, accuracy} from the phone
    deviceError: "",
    locating: false,
    result: null,         // /api/property/lookup or /search reply
    selected: 0,
    satellite: true,      // satellite view behind the lot map (only where the reply says "satellite": true)
    satFailed: false,     // the county picture didn't load for this lookup: plain map, no toggle, no retries
  };

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const chat = () => window.MIA_CHAT;

  const ICON = {
    ok: '<svg class="check-icon ok" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>',
    warn: '<svg class="check-icon warn" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/></svg>',
    wait: '<svg class="check-icon wait" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9" stroke-dasharray="4 4"/></svg>',
    shield: '<svg class="check-icon" style="color:var(--accent-purple-soft)" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z"/></svg>',
    camera: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.5A1.5 1.5 0 0 1 4.5 7h2.3l1.6-2.2h7.2L17.2 7h2.3A1.5 1.5 0 0 1 21 8.5v9A1.5 1.5 0 0 1 19.5 19h-15A1.5 1.5 0 0 1 3 17.5z"/><circle cx="12" cy="13" r="3.6"/></svg>',
    pin: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
  };

  /** What area the lookup covers, in words (demo file / sample lots / whole county). */
  function areaNote() {
    if (state.config.provider === "sample") return "Demo mode: MIA knows 20 sample lots near MDC Wolfson and North Campus.";
    if (state.config.provider === "local") {
      const when = state.config.data_as_of ? ` (county data from ${state.config.data_as_of})` : "";
      return `MIA's demo area runs from MDC North Campus down through Brownsville to MDC Wolfson${when}.`;
    }
    return "";
  }

  /* --------------------------------------------------------------------- tabs */
  // The lookup lives in its own tab (the main one). app.js owns the tab switching.
  function showTab(name) {
    if (window.MIA_TABS) window.MIA_TABS.show(name);
  }

  function chooseMode(mode) {
    if (mode === "ask") { showTab("chat"); return; }
    if (chat() && chat().isBusy()) return;
    resetFlow();
    if (mode === "upload") {
      $("property-upload-input").click();    // gallery photos usually keep their GPS
      return;
    }
    let primed = false;
    try { primed = localStorage.getItem(PRIMED_KEY) === "1"; } catch (_) { /* private mode */ }
    if (primed) startCamera();               // still inside the tap, so the camera may open
    else openSheet("permissions");
  }

  /* ------------------------------------------------------------------ location */
  function requestDeviceLocation() {
    if (!("geolocation" in navigator)) { state.deviceError = "This browser can't share location."; return; }
    if (!window.isSecureContext) { state.deviceError = "Location needs the secure (https://) link to MIA."; return; }
    state.locating = true;
    state.deviceError = "";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        state.locating = false;
        state.device = { lat: pos.coords.latitude, lon: pos.coords.longitude, accuracy: Math.round(pos.coords.accuracy || 0) };
        if (currentStep() === "photo") render();
      },
      (err) => {
        state.locating = false;
        state.deviceError = err && err.code === 1 ? "Location is turned off for MIA." : "Couldn't get your location.";
        if (currentStep() === "photo") render();
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 }
    );
  }

  function bestLocation() {
    if (state.photoGps) return { ...state.photoGps, source: "photo_gps" };
    if (state.device) return { ...state.device, heading: null, source: "device" };
    return null;
  }

  /* ------------------------------------------------------------------- photo */
  function startCamera() {
    requestDeviceLocation();                 // most camera photos taken in a browser have no GPS
    $("property-camera-input").click();
  }

  /** Minimal EXIF reader: GPS latitude/longitude/direction from a JPEG, or null. */
  function readExifGps(buf) {
    try {
      const v = new DataView(buf);
      if (v.getUint16(0) !== 0xFFD8) return null;
      let off = 2;
      while (off + 4 < v.byteLength) {
        const marker = v.getUint16(off);
        const size = v.getUint16(off + 2);
        if (marker === 0xFFE1 && v.getUint32(off + 4) === 0x45786966) return parseTiff(v, off + 10);
        if ((marker & 0xFF00) !== 0xFF00 || size < 2) return null;
        off += 2 + size;
      }
    } catch (_) { /* not a readable JPEG */ }
    return null;
  }

  function parseTiff(v, start) {
    const le = v.getUint16(start) === 0x4949;
    const u16 = (o) => v.getUint16(start + o, le);
    const u32 = (o) => v.getUint32(start + o, le);
    const rat = (o) => { const d = u32(o + 4); return d ? u32(o) / d : 0; };
    const tags = (ifd) => {
      const out = {};
      const n = u16(ifd);
      for (let i = 0; i < n; i++) {
        const e = ifd + 2 + i * 12;
        out[u16(e)] = { type: u16(e + 2), count: u32(e + 4), valueOff: e + 8 };
      }
      return out;
    };
    const ifd0 = tags(u32(4));
    if (!ifd0[0x8825]) return null;
    const gps = tags(u32(ifd0[0x8825].valueOff));
    const ascii = (t) => (t ? String.fromCharCode(v.getUint8(start + t.valueOff)) : "");
    const triple = (t) => { const o = u32(t.valueOff); return rat(o) + rat(o + 8) / 60 + rat(o + 16) / 3600; };
    if (!gps[2] || !gps[4]) return null;
    let lat = triple(gps[2]);
    let lon = triple(gps[4]);
    if (ascii(gps[1]) === "S") lat = -lat;
    if (ascii(gps[3]) === "W") lon = -lon;
    let heading = null;
    if (gps[17]) heading = rat(u32(gps[17].valueOff));
    if (!lat && !lon) return null;
    return { lat, lon, heading };
  }

  function loadImage(file) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("That file isn't a photo MIA can read.")); };
      img.src = url;
    });
  }

  /** Shrink to MAX_SIDE px JPEG (this also strips EXIF, which is why GPS is read first). */
  async function shrink(file) {
    const img = await loadImage(file);   // browsers apply the EXIF rotation when drawing
    const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.naturalWidth * scale);
    canvas.height = Math.round(img.naturalHeight * scale);
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    const limit = state.config.max_image_bytes || 600000;
    for (const q of [0.82, 0.7, 0.55, 0.4]) {
      const url = canvas.toDataURL("image/jpeg", q);
      if ((url.length - 23) * 0.75 <= limit) return url;
    }
    throw new Error("That photo is too large. Please try another one.");
  }

  async function onPhotoChosen(e) {
    const file = e.target.files && e.target.files[0];
    e.target.value = "";                      // allow picking the same file again
    if (!file) return;
    openSheet("photo", { loading: true });
    try {
      const head = await file.slice(0, 256 * 1024).arrayBuffer();
      state.photoGps = readExifGps(head);
      if (!state.photoGps && !state.device && !state.locating) requestDeviceLocation();
      state.photoUrl = await shrink(file);
      render();
    } catch (err) {
      state.photoUrl = "";
      renderError(err.message || "That photo couldn't be read.");
    }
  }

  /* -------------------------------------------------------------------- sheet */
  // The flow now runs inline on the Property Lookup tab. "start" (no steps) is its home screen.
  function currentStep() {
    return state.steps[state.steps.length - 1] || "start";
  }

  function openSheet(step, opts) {
    if (currentStep() !== step) state.steps.push(step);
    showTab("lookup");
    render(opts);
    const back = $("btn-property-back");
    if (back && !back.hidden) back.focus();
  }

  /** Back to the lookup home screen (the tab never closes). */
  function closeSheet() {
    state.steps = [];
    render();
  }

  function goBack() {
    state.steps.pop();
    render();
  }

  function resetFlow() {
    Object.assign(state, { steps: [], photoUrl: "", photoGps: null, result: null, selected: 0 });
  }

  function setChrome(sub, footerHtml) {
    $("property-sheet-sub").textContent = sub;
    $("property-sheet-footer").innerHTML = footerHtml || "";
  }

  function render(opts) {
    const step = currentStep();
    const body = $("property-sheet-body");
    const back = $("btn-property-back");
    if (back) back.hidden = step === "start";
    if (step === "start") return renderStart(body);
    if (step === "permissions") return renderPermissions(body);
    if (step === "photo") return renderPhoto(body, opts || {});
    if (step === "address") return renderAddress(body);
    if (step === "lots") return renderLots(body);
  }

  function renderError(msg) {
    $("property-sheet-body").innerHTML = `<div class="warn-card" role="alert">${ICON.warn}<div>${esc(msg)}</div></div>`;
    setChrome("Something went wrong", `<button type="button" class="pixel-btn ghost" data-act="close">Start over</button>`);
  }

  /** Home screen of the Property Lookup tab: the three ways in, plus the demo spots. */
  function renderStart(body) {
    const upload = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="M21 15.5l-5-5L6 20"/></svg>';
    const type = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h1M9.5 10h1M13 10h1M16.5 10h1M7 14h10"/></svg>';
    const demo = (state.config.demo_locations || []).map((d, i) =>
      `<button type="button" class="pixel-btn ghost" data-act="demo" data-i="${i}">📍 ${esc(d.name)}</button>`).join("");
    body.innerHTML = `
      <p class="sheet-lead">Standing in front of a home, or have an address? MIA finds the lot on the Miami-Dade county map,
        pulls its public record, and answers your questions about it, with sources.</p>
      <div class="start-options">
        <button type="button" class="start-option" data-act="camera">
          <span class="perm-icon" aria-hidden="true">${ICON.camera}</span>
          <span><strong>Take a photo</strong><small>Point your camera at the building</small></span></button>
        <button type="button" class="start-option" data-act="upload">
          <span class="perm-icon" aria-hidden="true">${upload}</span>
          <span><strong>Upload a photo</strong><small>From your gallery: photos often keep their GPS</small></span></button>
        <button type="button" class="start-option" data-act="address">
          <span class="perm-icon blue" aria-hidden="true">${type}</span>
          <span><strong>Type an address</strong><small>Search the county record by street address</small></span></button>
      </div>
      ${demo ? `<div><p class="sheet-note">${esc(areaNote())} Not nearby? Try a demo spot:</p>
        <div class="demo-spots">${demo}</div></div>` : ""}`;
    setChrome(state.config.photo_analysis ? "Photo, location or address · photo analysis on"
                                          : "Photo, location or address", "");
  }

  function renderPermissions(body) {
    body.innerHTML = `
      <p class="sheet-lead">To find the home you're looking at, MIA needs two things from your phone. Your phone will ask you next.</p>
      <div class="perm-card"><div class="perm-icon" aria-hidden="true">${ICON.camera}</div>
        <div><h3>Camera</h3><p>To photograph the building. The photo is shrunk, checked, then deleted. MIA never keeps it.</p></div></div>
      <div class="perm-card"><div class="perm-icon blue" aria-hidden="true">${ICON.pin}</div>
        <div><h3>Location, while you use MIA</h3><p>To match where you're standing to a lot on the county map. Checked once per lookup, never tracked in the background.</p></div></div>
      <p class="sheet-note">You can turn either one off later in your phone's settings. Without them you can type the address instead.</p>`;
    setChrome("Two quick permissions, asked only once", `
      <button type="button" class="pixel-btn primary" data-act="allow">Allow and open camera</button>
      <button type="button" class="link-btn" data-act="address">Not now: type the address instead</button>`);
  }

  function locationLine() {
    if (state.photoGps) {
      const h = state.photoGps.heading != null ? ` · facing ${Math.round(state.photoGps.heading)}°` : "";
      return { icon: ICON.ok, title: "Location found in the photo", sub: `${state.photoGps.lat.toFixed(5)}, ${state.photoGps.lon.toFixed(5)}${h}` };
    }
    if (state.device) {
      return { icon: ICON.ok, title: "Using your phone's location", sub: `${state.device.lat.toFixed(5)}, ${state.device.lon.toFixed(5)} · within about ${state.device.accuracy} m` };
    }
    if (state.locating) return { icon: ICON.wait, title: "Finding your location…", sub: "Stand where you took the photo" };
    return { icon: ICON.warn, title: "No location yet", sub: `${state.deviceError || "The photo has no GPS data."} Allow location, or type the address.` };
  }

  function renderPhoto(body, opts) {
    if (opts.loading || !state.photoUrl) {
      body.innerHTML = `<p class="sheet-lead">Preparing your photo…</p>`;
      setChrome("Step 1 of 2 · Photo and location", "");
      return;
    }
    const loc = locationLine();
    const sizeKb = Math.round(((state.photoUrl.length - 23) * 0.75) / 1024);
    const demo = (state.config.demo_locations || []).map((d, i) =>
      `<button type="button" class="pixel-btn ghost" data-act="demo" data-i="${i}">Use ${esc(d.name)}</button>`).join("");
    const analysisLine = state.config.photo_analysis
      ? `<li>${ICON.shield}<div><strong>MIA looks at the building only</strong><span class="sub">People, cars and plates are ignored. The photo isn't saved.</span></div></li>`
      : `<li>${ICON.shield}<div><strong>Location only</strong><span class="sub">Photo analysis is off on this server, so MIA uses the location and county record. The photo isn't saved.</span></div></li>`;
    body.innerHTML = `
      <div class="photo-preview"><img src="${state.photoUrl}" alt="Your property photo" />
        <div class="photo-tags">
          ${state.photoGps ? '<span class="badge teal">GPS in photo</span>' : ""}
          <span class="badge purple">${MAX_SIDE} px · ${sizeKb} KB</span>
        </div></div>
      <ul class="check-list" aria-label="Before we search">
        <li>${loc.icon}<div><strong>${esc(loc.title)}</strong><span class="sub mono">${esc(loc.sub)}</span></div></li>
        ${analysisLine}
      </ul>
      ${demo ? `<p class="sheet-note">${esc(areaNote())} Away from it, pick a demo spot:</p><div class="row" style="display:flex; flex-wrap:wrap; gap:6px;">${demo}</div>` : ""}`;
    const canFind = Boolean(bestLocation());
    setChrome("Step 1 of 2 · Photo and location", `
      <div class="row">
        <button type="button" class="pixel-btn ghost" data-act="retake">Retake</button>
        ${canFind
          ? `<button type="button" class="pixel-btn primary" data-act="find">Find this property</button>`
          : `<button type="button" class="pixel-btn primary" data-act="locate">${state.locating ? "Finding location…" : "Use my location"}</button>`}
      </div>
      <button type="button" class="link-btn" data-act="address">Type the address instead</button>`);
  }

  function renderAddress(body) {
    body.innerHTML = `
      <p class="sheet-lead">Type the street number and street name of the home.</p>
      <label for="property-address" class="sheet-note">Address</label>
      <input id="property-address" class="pixel-input" type="text" autocomplete="street-address" inputmode="text" placeholder="e.g. 105 NE 2nd St" maxlength="120" />
      ${state.config.provider === "sample" ? '<p class="sheet-note">Demo mode: try "105 NE Sample" or "205 NW Sample".</p>' : ""}
      ${state.config.provider === "local" ? '<p class="sheet-note">Try MDC North Campus: "11380 NW 27th Ave".</p>' : ""}
      <div id="property-address-error" role="alert"></div>`;
    setChrome("Find a lot by address", `<button type="button" class="pixel-btn primary" data-act="search">Search</button>`);
    const input = $("property-address");
    input.focus();
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } });
  }

  /* --------------------------------------------------------------- lot picker */
  /** Satellite picture for the map's whole box: the county server's "export" returns one JPEG for a lat/lon box.
   *  The pixel size asked for keeps pixels square in degrees (so the server doesn't widen the box); the SVG then
   *  stretches it over the box in metres (preserveAspectRatio="none"), which undoes the longitude squeeze. */
  function satelliteImage(W, H, x0, x1, y0, y1) {
    const sat = state.config.satellite, o = state.result && state.result.origin;
    if (!sat || !sat.url || !o) return "";
    const mLat = sat.m_per_deg_lat || 110540, mLon = (sat.m_per_deg_lon_eq || 111320) * Math.cos((o.lat * Math.PI) / 180);
    const west = o.lon + x0 / mLon, east = o.lon + x1 / mLon, south = o.lat + y0 / mLat, north = o.lat + y1 / mLat;
    const pw = 720, ph = Math.max(1, Math.round((pw * (north - south)) / (east - west)));
    const f = (n) => n.toFixed(7);
    const url = `${sat.url}?bbox=${f(west)},${f(south)},${f(east)},${f(north)}&bboxSR=4326&imageSR=4326`
      + `&size=${pw},${ph}&format=jpg&transparent=false&f=image`;
    return `<g class="sat-layer"><image href="${esc(url)}" x="0" y="0" width="${W}" height="${H}" preserveAspectRatio="none"/><rect x="0" y="0" width="${W}" height="${H}" fill="rgba(7,6,12,0.18)"/>
      <text x="${W - 6}" y="${H - 6}" text-anchor="end" font-family="Inter, system-ui, sans-serif" font-size="9"
        fill="#FFFFFF" fill-opacity="0.85" stroke="#000000" stroke-opacity="0.55" stroke-width="2.4" paint-order="stroke">${esc(sat.attribution || "")}</text></g>`;
  }

  function mapSvg(cands, selected, heading, showYou) {
    const W = 360, H = 230, PAD = 18;
    const sat = state.satellite && !state.satFailed && !!(state.result && state.result.satellite);
    const pts = cands.flatMap((c) => c.polygon);
    if (showYou) pts.push([0, 0]);
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    let minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
    if (sat) {  // at least ~70 m across, so the aerial isn't zoomed past its detail and shows the street around
      const MIN = 70, cx = (minX + maxX) / 2, cy = (minY + maxY) / 2;
      minX = Math.min(minX, cx - MIN / 2); maxX = Math.max(maxX, cx + MIN / 2);
      minY = Math.min(minY, cy - MIN / 2); maxY = Math.max(maxY, cy + MIN / 2);
    }
    const s = Math.min((W - 2 * PAD) / ((maxX - minX) || 1), (H - 2 * PAD) / ((maxY - minY) || 1));
    const ox = (W - (maxX - minX) * s) / 2, oy = (H - (maxY - minY) * s) / 2;
    const X = (x) => (ox + (x - minX) * s).toFixed(1);
    const Y = (y) => (H - oy - (y - minY) * s).toFixed(1);      // north up
    const lots = cands.map((c, i) => {
      const on = i === selected;
      const d = c.polygon.map((p, j) => `${j ? "L" : "M"}${X(p[0])} ${Y(p[1])}`).join(" ") + " Z";
      const cx = c.polygon.reduce((a, p) => a + p[0], 0) / c.polygon.length;
      const cy = c.polygon.reduce((a, p) => a + p[1], 0) / c.polygon.length;
      const shape = sat  // over the aerial: see-through fill, outline with a dark edge so it shows on roofs and grass
        ? `<path d="${d}" fill="none" stroke="#000000" stroke-opacity="0.55" stroke-width="${on ? 5 : 4}"/>
        <path d="${d}" fill="${on ? "rgba(45,212,191,0.22)" : "rgba(255,255,255,0.06)"}" stroke="${on ? "#2DD4BF" : "#E9D5FF"}" stroke-width="${on ? 2.5 : 1.8}"/>`
        : `<path d="${d}" fill="${on ? "rgba(45,212,191,0.18)" : "#1B1630"}" stroke="${on ? "#2DD4BF" : "#6D5BA8"}" stroke-width="2"/>`;
      return `<g class="lot" data-pick="${i}">
        ${shape}
        <circle cx="${X(cx)}" cy="${Y(cy)}" r="11" fill="#07060C" stroke="${on ? "#2DD4BF" : "#6D5BA8"}" stroke-width="1.5"/>
        <text x="${X(cx)}" y="${(+Y(cy) + 4.5).toFixed(1)}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="12" font-weight="600" fill="#F5F3FF">${i + 1}</text></g>`;
    }).join("");
    let you = "";
    if (showYou) {
      let cone = "";
      if (heading != null) {
        const r = 46, a = (heading * Math.PI) / 180, w = 0.45;
        const p = (ang) => `${(+X(0) + r * Math.sin(ang)).toFixed(1)} ${(+Y(0) - r * Math.cos(ang)).toFixed(1)}`;
        cone = `<path d="M${X(0)} ${Y(0)} L${p(a - w)} L${p(a + w)} Z" fill="rgba(96,165,250,0.18)"/>`;
      }
      you = `${cone}<circle cx="${X(0)}" cy="${Y(0)}" r="9" fill="rgba(96,165,250,0.25)"/><circle cx="${X(0)}" cy="${Y(0)}" r="5" fill="#60A5FA" stroke="#FFFFFF" stroke-width="1.5"/>`;
    }
    const label = `${sat ? "Satellite map" : "Map"} of ${cands.length} nearby lot${cands.length === 1 ? "" : "s"}${showYou ? " around your position" : ""}. Lot ${selected + 1} is selected.`;
    // The SVG's box in metres (x east, y north of the origin), for the satellite picture behind the lots.
    const bg = sat ? satelliteImage(W, H, minX - ox / s, minX + (W - ox) / s, minY - oy / s, minY + (H - oy) / s) : "";
    return `<svg class="lot-map${bg ? " has-sat" : ""}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">${bg}${lots}${you}</svg>`;
  }

  function renderLots(body) {
    const r = state.result;
    const cands = (r && r.candidates) || [];
    if (!cands.length) {
      body.innerHTML = `<div class="warn-card" role="status">${ICON.warn}<div>No lots found within about 60 m of that spot.
        ${state.config.provider === "live" ? "Move a little closer to the home, or type the address." : esc(areaNote()) + " Go back and pick a demo spot, or type the address."}</div></div>`;
      setChrome("Step 2 of 2 · Pick the lot", `<button type="button" class="pixel-btn ghost" data-act="address">Type the address instead</button>`);
      return;
    }
    const showYou = cands[0].distance_m != null;
    const heading = state.lastHeading;
    const cards = cands.map((c, i) => {
      const on = i === state.selected;
      const m = (c.photo_match && c.photo_match.status) || "unknown";
      const words = c.match_words || "";
      return `<button type="button" class="lot-card" role="radio" aria-checked="${on}" data-pick="${i}">
        <span class="lot-num">${i + 1}</span>
        <span class="lot-text"><strong>${esc(c.address || c.folio)}</strong>
          <span class="where">${esc(c.where)}${c.sample ? " · SAMPLE" : ""}</span>
          ${words ? `<span class="match ${m}">${esc(words)}</span>` : ""}</span>
        <span class="lot-radio" aria-hidden="true"></span></button>`;
    }).join("");
    const photoNote = r.photo_analysis === "failed"
      ? `<p class="sheet-note">MIA couldn't read the photo this time, so lots are ranked by distance only.</p>` : "";
    const satToggle = r.satellite && state.config.satellite && !state.satFailed
      ? `<button type="button" class="link-btn sat-toggle" data-act="satellite" aria-pressed="${state.satellite}">${state.satellite ? "Hide" : "Show"} satellite view</button>` : "";
    body.innerHTML = `${mapSvg(cands, state.selected, heading, showYou)}
      ${showYou || satToggle ? `<div class="lot-map-legend">${showYou ? '<span class="you-dot" aria-hidden="true"></span><span>You, facing the way the camera pointed</span>' : ""}${satToggle}</div>` : ""}
      ${photoNote}
      <div class="lot-list" role="radiogroup" aria-label="Nearby lots">${cards}</div>`;
    const satImg = body.querySelector(".sat-layer image");
    if (satImg) satImg.addEventListener("error", () => {  // county server down / offline: plain map from now on
      state.satFailed = true;
      if (currentStep() === "lots") render();
    }, { once: true });
    setChrome(`Step 2 of 2 · ${state.photoUrl ? "Tap the property you photographed" : "Tap the right property"}`, `
      <button type="button" class="pixel-btn primary" data-act="use">Use lot ${state.selected + 1} and ask MIA</button>
      <button type="button" class="link-btn" data-act="address">None of these? Type the address</button>`);
  }

  /* ------------------------------------------------------------------ actions */
  async function find(loc) {
    loc = loc || bestLocation();
    if (!loc) return;
    state.lastHeading = loc.heading != null ? loc.heading : null;
    $("property-sheet-footer").innerHTML = `<button type="button" class="pixel-btn primary" disabled>Finding the property…</button>`;
    if (chat()) chat().setOrbState("searching", "Looking up the county map…");
    try {
      state.result = await chat().post("/api/property/lookup", {
        session_id: chat().sessionId, lat: loc.lat, lon: loc.lon, heading: loc.heading,
        location_source: loc.source, image: state.photoUrl || undefined,
      });
      state.selected = 0;
      state.satFailed = false;
      openSheet("lots");
    } catch (err) {
      renderError(err.message);
    } finally {
      if (chat()) chat().setOrbState("breathing");
    }
  }

  async function search() {
    const input = $("property-address");
    const q = input ? input.value.trim() : "";
    const errBox = $("property-address-error");
    if (!q) { if (errBox) errBox.innerHTML = `<p class="sheet-note">Type an address first.</p>`; return; }
    try {
      state.result = await chat().post("/api/property/search", {
        session_id: chat().sessionId, query: q, image: state.photoUrl || undefined,
      });
      state.selected = 0;
      state.satFailed = false;
      state.lastHeading = null;
      openSheet("lots");
    } catch (err) {
      if (errBox) errBox.innerHTML = `<div class="warn-card">${ICON.warn}<div>${esc(err.message)}</div></div>`;
    }
  }

  function useSelected() {
    const c = state.result && state.result.candidates[state.selected];
    if (!c || !chat()) return;
    const photoUrl = state.photoUrl;
    closeSheet();          // lookup tab goes back to its home screen…
    showTab("chat");       // …and the answer appears in the chat tab
    chat().send(`Tell me about this property: ${c.address || c.folio}`, {
      property: { lookup_id: state.result.lookup_id, folio: c.folio },
      photoUrl,
    });
  }

  function onSheetClick(e) {
    const pick = e.target.closest("[data-pick]");
    if (pick && currentStep() === "lots") {
      state.selected = Number(pick.dataset.pick) || 0;
      render();
      const card = $("property-sheet-body").querySelector(`.lot-card[data-pick="${state.selected}"]`);
      if (card) card.focus();
      return;
    }
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const act = btn.dataset.act;
    if (act === "close") closeSheet();
    if (act === "camera" || act === "upload") chooseMode(act);
    if (act === "allow") {
      try { localStorage.setItem(PRIMED_KEY, "1"); } catch (_) { /* ignore */ }
      startCamera();
    }
    if (act === "address") openSheet("address");
    if (act === "retake") { state.steps = []; closeSheet(); chooseMode("camera"); }
    if (act === "locate") { requestDeviceLocation(); render(); }
    if (act === "find") find();
    if (act === "demo") {
      const d = (state.config.demo_locations || [])[Number(btn.dataset.i)];
      if (d) find({ lat: d.lat, lon: d.lon, heading: d.heading, source: "demo" });
    }
    if (act === "search") search();
    if (act === "use") useSelected();
    if (act === "satellite") { state.satellite = !state.satellite; render(); }
  }

  /* -------------------------------------------------------------------- init */
  document.addEventListener("DOMContentLoaded", async () => {
    const sheet = $("property-sheet");
    if (!sheet) return;
    $("property-camera-input").addEventListener("change", onPhotoChosen);
    $("property-upload-input").addEventListener("change", onPhotoChosen);
    $("btn-property-back").addEventListener("click", goBack);
    sheet.addEventListener("click", onSheetClick);
    sheet.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.steps.length) goBack(); });
    // "New chat" also forgets the server-side lookup, so the lookup tab starts over too.
    document.addEventListener("mia:chat-reset", () => { resetFlow(); render(); });
    render();                                // home screen right away

    try {
      state.config = Object.assign(state.config, await (chat() ? chat().get("/api/property/config") : Promise.reject()));
    } catch (_) { /* keep defaults: sample provider, no photo analysis */ }
    if (currentStep() === "start") render(); // now with the demo spots

    // Home Screen shortcut "Look up a property" opens /?mode=property
    if (new URLSearchParams(location.search).get("mode") === "property") openSheet("permissions");
  });
})();
