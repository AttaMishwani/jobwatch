// Keeps the last copy of the page and job list so the app opens offline.
// Always asks the server for a fresh copy first (cache: "no-cache"), so updates show at once.
const CACHE = "sarkari-v3";
self.addEventListener("install", e => { self.skipWaiting(); e.waitUntil(caches.open(CACHE).then(c => c.addAll(["./", "index.html", "manifest.webmanifest", "icon.svg", "icon.png", "privacy.html"].map(u => new Request(u, { cache: "reload" }))))); });
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => clients.claim())));
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const same = new URL(e.request.url).origin === location.origin;
  e.respondWith(
    fetch(same ? new Request(e.request, { cache: "no-cache" }) : e.request)
      .then(r => { const copy = r.clone(); if (r.ok && same) caches.open(CACHE).then(c => c.put(e.request, copy)); return r; })
      .catch(() => caches.match(e.request, { ignoreSearch: true }))
  );
});
