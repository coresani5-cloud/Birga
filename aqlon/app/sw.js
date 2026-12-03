// AQLon service worker: ilova qobig'ini keshlaydi (internet uzilsa ham ochiladi)
const CACHE = "aqlon-v10";
const SHELL = ["/", "/index.html", "/manifest.json", "/icons/logo-transparent.svg", "/icons/logo-horizontal-transparent.svg", "/icons/avatar.webp", "/icons/icon-192.png", "/fonts/sora-latin-700-normal.woff2"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))));
self.addEventListener("fetch", e => {
  if (e.request.url.includes("/api/")) return; // API har doim jonli
  e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
});
