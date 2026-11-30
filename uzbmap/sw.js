const C = 'uzbmap-v22';
const SHELL = ['./', 'index.html', 'styles.css', 'flags.css', 'app.js', 'i18n.js', 'data.js', 'icon.svg', 'logo.png', 'logo-pin.png', 'globe3d.png', 'compass3d.png', 'manifest.webmanifest', 'offline.js', 'map3d.js',
  'https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js',
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css', 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'];
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C && k !== 'uzbmap-tiles' && k !== 'uzbmap-img' && k !== 'uzbmap-data').map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  // Xarita plitkalari: avval kesh (ko'rilgan joylar internetsiz ham ochiladi)
  if (/tile\.openstreetmap\.org|arcgisonline\.com|basemaps\.cartocdn\.com|elevation-tiles-prod|tiles\.openfreemap\.org/.test(u.host + u.pathname)) {
    e.respondWith(caches.open('uzbmap-tiles').then(async c => {
      const hit = await c.match(e.request); if (hit) return hit;
      const r = await fetch(e.request);
      if (r.ok || r.type === 'opaque') { c.put(e.request, r.clone()); if (Math.random() < .02) c.keys().then(ks => ks.slice(0, Math.max(0, ks.length - 6000)).forEach(k => c.delete(k))); }
      return r;
    }));
    return;
  }
  // Ma'lumotlar (ob-havo, Vikipediya, Commons): avval tarmoq, internet bo'lmasa oxirgi saqlangani
  if (/open-meteo|wikipedia\.org\/w\/api|commons\.wikimedia\.org\/w\/api|wikipedia\.org\/api/.test(u.host + u.pathname)) {
    e.respondWith(fetch(e.request).then(r => { if (r.ok) { const cp = r.clone(); caches.open('uzbmap-data').then(c => c.put(e.request, cp)); } return r; })
      .catch(() => caches.open('uzbmap-data').then(c => c.match(e.request)).then(h => h || Response.error())));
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
  if (/overpass|nominatim|photon|osrm|routing\.openstreetmap|wikipedia|wikimedia\.org\/w\/api|open-meteo|mymemory|interpreter/.test(u.host + u.pathname)) return;
  // Ilova qobig'i: tarmoq, bo'lmasa kesh
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); } return r; }).catch(() => caches.match(e.request)));
});
