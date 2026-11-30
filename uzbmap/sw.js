const C = 'uzbmap-v10';
const SHELL = ['./', 'index.html', 'styles.css', 'flags.css', 'app.js', 'i18n.js', 'data.js', 'icon.svg', 'logo.png', 'logo-pin.png', 'manifest.webmanifest', 'offline.js',
  'https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js',
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css', 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'];
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C && k !== 'uzbmap-tiles' && k !== 'uzbmap-img').map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  // Xarita plitkalari: avval kesh (ko'rilgan joylar internetsiz ham ochiladi)
  if (/tile\.openstreetmap\.org|arcgisonline\.com|basemaps\.cartocdn\.com/.test(u.host + u.pathname)) {
    e.respondWith(caches.open('uzbmap-tiles').then(async c => {
      const hit = await c.match(e.request); if (hit) return hit;
      const r = await fetch(e.request); if (r.ok || r.type === 'opaque') c.put(e.request, r.clone()); return r;
    }));
    return;
  }
  // Shahar fon rasmlari (Wikimedia): avval kesh, internetsiz ham fon ko'rinadi
  if (u.host === 'upload.wikimedia.org' || u.host === 'thumb.wikimedia.org') {
    e.respondWith(caches.open('uzbmap-img').then(async c => {
      const hit = await c.match(e.request); if (hit) return hit;
      const r = await fetch(e.request);
      if (r.ok || r.type === 'opaque') c.put(e.request, r.clone()).then(() => c.keys()).then(ks => ks.slice(0, Math.max(0, ks.length - 60)).forEach(k => c.delete(k)));
      return r;
    }));
    return;
  }
  // API so'rovlari — faqat tarmoq
  if (/overpass|nominatim|osrm|routing\.openstreetmap|wikipedia|wikimedia\.org\/w\/api|open-meteo|mymemory|interpreter/.test(u.host + u.pathname)) return;
  // Ilova qobig'i: tarmoq, bo'lmasa kesh
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); } return r; }).catch(() => caches.match(e.request)));
});
