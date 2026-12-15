// Elchi: oflayn kesh. /api so'rovlari keshlanmaydi.
const C = 'elchi-v11';
const CORE = ['./', 'index.html', 'styles.css', 'app.js', 'logo.png', 'manifest.webmanifest', 'catalog-waterpro.js', 'catalog-hydroplast.js', 'logo-dark.png', 'icon-192.png', 'theme-light.css', 'vendor/leaflet/leaflet.js', 'vendor/leaflet/leaflet.css'];
self.addEventListener('install', e => { e.waitUntil(caches.open(C).then(c => c.addAll(CORE))); self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k))))); self.clients.claim(); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || (u.pathname.startsWith('/api/') && !u.pathname.startsWith('/api/media/'))) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); } return r; }).catch(() => caches.match(e.request)));
});
