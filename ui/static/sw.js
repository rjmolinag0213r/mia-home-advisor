/**
 * MIA service worker — makes the buyer page installable and quick to open on phones.
 *
 * Caches ONLY the app shell (HTML/CSS/JS/icons). It never caches /api/ replies (answers must be fresh
 * and checked) and never sees photos (they go straight to /api/property/lookup and are not stored).
 * Bump CACHE_VERSION whenever a shell file changes so phones pick up the new version.
 */
const CACHE_VERSION = "mia-shell-v3";  // v3: Market Speed tab
const SHELL = [
  "/",
  "/styles.css",
  "/app.js",
  "/thinking-orbs.js",
  "/graph-modal.js",
  "/pwa.js",
  "/property-lookup.js",
  "/market-speed.js",
  "/manifest.webmanifest",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/apple-touch-icon.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;                       // POSTs (chat, photo lookup) always go to the network
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;         // fonts etc.: let the browser handle them
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/admin")) return;  // never cached

  if (req.mode === "navigate") {
    // Network first so a fresh page wins; fall back to the cached shell when offline.
    event.respondWith(
      fetch(req).catch(() => caches.match("/").then((r) => r || Response.error()))
    );
    return;
  }

  // Shell files: answer from cache at once, refresh the cache in the background.
  event.respondWith(
    caches.open(CACHE_VERSION).then((cache) =>
      cache.match(req).then((cached) => {
        const fresh = fetch(req).then((res) => {
          if (res && res.ok) cache.put(req, res.clone());
          return res;
        }).catch(() => cached);
        return cached || fresh;
      })
    )
  );
});
