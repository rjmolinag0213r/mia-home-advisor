/**
 * MIA as an installable web app (PWA): registers the service worker and shows the
 * "Add MIA to your phone" sheet. No app store: iPhone installs from Safari's Share menu
 * (Apple offers no install prompt), Android/Chrome gets a one-tap Install button.
 */
(function () {
  "use strict";

  const DISMISS_KEY = "mia_install_dismissed";
  let deferredPrompt = null;

  const isStandalone = () =>
    (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) ||
    window.navigator.standalone === true;
  const isIOS = () =>
    /iphone|ipad|ipod/i.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1); // iPadOS reports as a Mac
  const isPhoneSized = () => window.matchMedia && window.matchMedia("(max-width: 820px)").matches;

  function dismissed() {
    try { return localStorage.getItem(DISMISS_KEY) === "1"; } catch (_) { return false; }
  }

  function remember() {
    try { localStorage.setItem(DISMISS_KEY, "1"); } catch (_) { /* private mode */ }
  }

  function sheet() {
    return document.getElementById("install-sheet");
  }

  function showSheet(os) {
    const box = sheet();
    if (!box) return;
    box.hidden = false;
    selectTab(os);
    const first = box.querySelector("[data-install-tab='" + os + "']");
    if (first) first.focus();
  }

  function hideSheet() {
    const box = sheet();
    if (box) box.hidden = true;
  }

  function selectTab(os) {
    const box = sheet();
    if (!box) return;
    box.querySelectorAll("[data-install-tab]").forEach((tab) => {
      const on = tab.dataset.installTab === os;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.classList.toggle("active", on);
    });
    box.querySelectorAll("[data-install-panel]").forEach((panel) => {
      panel.hidden = panel.dataset.installPanel !== os;
    });
    const btn = document.getElementById("btn-install-android");
    const note = document.getElementById("install-android-note");
    if (btn) btn.hidden = !deferredPrompt;
    if (note) {
      note.textContent = deferredPrompt
        ? "One tap: Chrome adds MIA to your Home Screen and app drawer."
        : "In Chrome, open the ⋮ menu and choose \"Install app\" or \"Add to Home screen\".";
    }
  }

  // Android / desktop Chrome: keep the browser's install prompt for our own button.
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredPrompt = e;
    const btn = document.getElementById("btn-open-install");
    if (btn) btn.hidden = false;
  });

  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    remember();
    hideSheet();
  });

  document.addEventListener("DOMContentLoaded", () => {
    if ("serviceWorker" in navigator && window.isSecureContext) {
      const hadController = !!navigator.serviceWorker.controller;
      let reloaded = false;
      navigator.serviceWorker.addEventListener("controllerchange", () => {
        // A new version of MIA took over: reload once so the page and its scripts match.
        if (hadController && !reloaded) { reloaded = true; location.reload(); }
      });
      navigator.serviceWorker.register("/sw.js").catch((err) => console.warn("Service worker not registered:", err));
    }

    const openBtn = document.getElementById("btn-open-install");
    if (openBtn) {
      openBtn.hidden = isStandalone() || !(isIOS() || deferredPrompt);
      openBtn.addEventListener("click", () => showSheet(isIOS() ? "ios" : "android"));
    }

    const box = sheet();
    if (box) {
      box.querySelectorAll("[data-install-tab]").forEach((tab) => {
        tab.addEventListener("click", () => selectTab(tab.dataset.installTab));
      });
      box.querySelectorAll("[data-install-close]").forEach((btn) => {
        btn.addEventListener("click", () => { remember(); hideSheet(); });
      });
      box.addEventListener("keydown", (e) => { if (e.key === "Escape") { remember(); hideSheet(); } });
    }

    const androidBtn = document.getElementById("btn-install-android");
    if (androidBtn) {
      androidBtn.addEventListener("click", async () => {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        try { await deferredPrompt.userChoice; } catch (_) { /* ignore */ }
        deferredPrompt = null;
        hideSheet();
      });
    }

    // First visit on a phone, in the browser (not yet installed): offer it once.
    if (!isStandalone() && isPhoneSized() && !dismissed()) {
      setTimeout(() => {
        if (isIOS()) showSheet("ios");
        else if (deferredPrompt) showSheet("android");
      }, 1200);
    }
  });

  window.MIA_PWA = { isStandalone, isIOS, showInstall: () => showSheet(isIOS() ? "ios" : "android") };
})();
