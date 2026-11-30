/* eSocial service worker. Makes the app installable on Android and keeps the app shell
   available when the signal drops. API answers and media are never cached: they hold
   unpublished posts and consent data, and must always come from the server. */
const CACHE = "esocial-shell-v1";
const SHELL = ["/", "/manifest.webmanifest", "/logo/esocial_logo.svg", "/logo/icon-192.png", "/okypy_logo_full.png"];

self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  if (e.request.mode === "navigate") {             // pages: network first, saved shell when offline
    e.respondWith(fetch(e.request).then(r => { const copy = r.clone(); caches.open(CACHE).then(c => c.put("/", copy)); return r; }).catch(() => caches.match("/")));
    return;
  }
  // built files have a hash in their name, so a saved copy is always the right one
  e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request).then(r => {
    if (r.ok && (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/logo/"))) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return r;
  })));
});
