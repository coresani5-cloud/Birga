/* UZB Map — internetsiz xarita.
 * Hudud OpenStreetMap'dan (Overpass) bir marta yuklanadi va IndexedDB'da saqlanadi:
 *   ko'chalar/yo'llar (geometriya + nomi + bir tomonlama), joylar (oshxona, bank, shifoxona, mahalla, bekat...).
 * Internet bo'lmasa: o'zimiz chizadigan vektor xarita, qidiruv va A* algoritmi bilan mashina/piyoda yo'li.
 */
window.OfflineMod = function (ctx) {
  'use strict';
  const DB = 'uzbmap', ST = 'packs';
  const META_KEY = 'uzm_packs';
  const meta = () => { try { return JSON.parse(localStorage.getItem(META_KEY) || '[]'); } catch { return []; } };
  const setMeta = m => { try { localStorage.setItem(META_KEY, JSON.stringify(m)); } catch {} };
  const idb = () => new Promise((res, rej) => { const r = indexedDB.open(DB, 1); r.onupgradeneeded = () => r.result.createObjectStore(ST, { keyPath: 'id' }); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const tx = async (mode, fn) => { const db = await idb(); return new Promise((res, rej) => { const t = db.transaction(ST, mode); const st = t.objectStore(ST); const out = fn(st); t.oncomplete = () => res(out && out.result); t.onerror = () => rej(t.error); }); };

  // Yo'l sinflari: [kod, mashina tezligi km/soat (0 = mashina yurmaydi), piyoda mumkinmi, chizish: rang, eni, min zoom]
  const CLS = {
    motorway: [1, 90, 0, '#f2a15d', 6, 8], trunk: [2, 70, 1, '#f7bd6a', 5.5, 8], primary: [3, 55, 1, '#fbd88a', 5, 9],
    secondary: [4, 45, 1, '#fde9a8', 4.5, 10], tertiary: [5, 40, 1, '#ffffff', 4, 11], unclassified: [6, 30, 1, '#ffffff', 3, 13],
    residential: [7, 25, 1, '#ffffff', 3, 13], living_street: [8, 10, 1, '#ffffff', 2.6, 14], service: [9, 15, 1, '#ffffff', 2, 15],
    motorway_link: [10, 50, 0, '#f2a15d', 3.5, 11], trunk_link: [11, 45, 1, '#f7bd6a', 3.5, 11], primary_link: [12, 40, 1, '#fbd88a', 3.5, 12],
    secondary_link: [13, 35, 1, '#fde9a8', 3, 12], tertiary_link: [14, 30, 1, '#ffffff', 3, 13], track: [15, 15, 1, '#d8c7a8', 1.6, 14],
    pedestrian: [16, 0, 1, '#ece6f4', 2.4, 14], footway: [17, 0, 1, '#e6a0a0', 1.1, 15], path: [18, 0, 1, '#c9a57a', 1.1, 15],
    steps: [19, 0, 1, '#e6a0a0', 1.4, 16], cycleway: [20, 0, 1, '#8fb4e0', 1.1, 15],
  };
  const CODE = []; for (const k in CLS) CODE[CLS[k][0]] = k;
  const HW = Object.keys(CLS).join('|');

  const POI_KEYS = /^(name(:.*)?|amenity|tourism|historic|heritage|leisure|man_made|healthcare|office|highway|railway|place|landuse|shop|phone|contact:phone|contact:mobile|opening_hours|addr:street|addr:housenumber|website|cuisine|stars|operator|ref|boundary|admin_level|public_transport|station|subway|bus|aeroway|iata|train)$/;

  let packs = new Map();     // id -> yuklangan paket (xotirada)
  const graphs = new Map();  // id:mode -> graf

  // ---------- Yuklab olish ----------
  async function download(bbox, name, onStep) {
    const bb = bbox.map(x => (+x).toFixed(5)).join(',');
    const q = `[out:json][timeout:300][maxsize:800000000];
(way["highway"~"^(${HW})$"](${bb});)->.r;
.r out body qt;
.r >;
out skel qt;
(nwr["amenity"~"^(restaurant|cafe|fast_food|food_court|bank|atm|bureau_de_change|hospital|clinic|doctors|pharmacy|taxi|fuel|place_of_worship|marketplace|police|toilets|bus_station)$"](${bb});
 nwr["tourism"](${bb}); nwr["historic"]["name"](${bb}); nwr["heritage"]["name"](${bb}); nwr["leisure"~"^(park|garden|nature_reserve|water_park|amusement_arcade|stadium|marina)$"]["name"](${bb}); nwr["landuse"="recreation_ground"]["name"](${bb}); nwr["amenity"~"^(arts_centre|theatre|planetarium)$"]["name"](${bb}); nwr["healthcare"](${bb}); nwr["office"="taxi"](${bb});
 node["highway"="bus_stop"](${bb}); nwr["railway"~"^(station|halt)$"](${bb}); nwr["station"="subway"](${bb});
 nwr["place"~"^(neighbourhood|quarter|suburb|village|hamlet|town)$"](${bb});
 way["landuse"="residential"]["name"](${bb});
 rel["boundary"="administrative"]["admin_level"~"^(8|9|10)$"](${bb});
 nwr["shop"~"^(supermarket|mall|bakery|convenience|department_store)$"]["name"](${bb});
 nwr["aeroway"="aerodrome"](${bb}); nwr["amenity"="bus_station"](${bb});
);
out center tags qt;
(nwr["addr:housenumber"](${bb}); node["entrance"](${bb}););
out center tags qt;`;
    onStep && onStep(ctx.t('downloading'));
    const r = await ctx.overpass(q);
    onStep && onStep('⚙️');
    const idx = new Map(), lat = [], lon = [], ways = [], pois = [], houses = [];
    const nodeOf = id => idx.get(id);
    // 1) skelet nuqtalar (teglarsiz)
    for (const e of r.elements) if (e.type === 'node' && !e.tags && e.lat != null && !idx.has(e.id)) { idx.set(e.id, lat.length); lat.push(e.lat); lon.push(e.lon); }
    // 2) yo'llar
    for (const e of r.elements) {
      if (e.type !== 'way' || !e.tags || !e.tags.highway || !CLS[e.tags.highway] || !e.nodes) continue;
      // highway nomli teg bilan nuqta ham bo'lishi mumkin — tegli nuqtalarni ham indeksga qo'shamiz
      const nd = [];
      for (const id of e.nodes) { const i = nodeOf(id); if (i != null) nd.push(i); }
      if (nd.length < 2) continue;
      const tg = e.tags, ow = tg.oneway === 'yes' || tg.oneway === '1' || tg.junction === 'roundabout' || tg.highway === 'motorway' ? 1 : tg.oneway === '-1' ? -1 : 0;
      const nm = {}; for (const k in tg) if (/^name(:(uz|ru|en))?$/.test(k)) nm[k] = tg[k];
      ways.push({ c: CLS[tg.highway][0], n: nm, o: ow, nd: Int32Array.from(nd) });
    }
    // 3) joylar
    for (const e of r.elements) {
      if (!e.tags || (e.type === 'way' && e.tags.highway && CLS[e.tags.highway] && !e.center)) continue;
      const la = e.lat ?? e.center?.lat, lo = e.lon ?? e.center?.lon; if (la == null) continue;
      if (e.type === 'node' && e.tags.highway && e.tags.highway !== 'bus_stop') continue;
      const tg = {}; for (const k in e.tags) if (POI_KEYS.test(k)) tg[k] = e.tags[k];
      const isPoi = /^(amenity|tourism|historic|heritage|leisure|healthcare|office|railway|place|landuse|shop|boundary|aeroway|public_transport|station|highway)$/.test(Object.keys(tg).find(k => /^(amenity|tourism|historic|heritage|leisure|healthcare|office|railway|place|landuse|shop|boundary|aeroway|public_transport|station|highway)$/.test(k)) || '');
      // Uy raqamlari va kirishlar (mahalla navigatori) — alohida ixcham ro'yxat
      if (e.tags['addr:housenumber'] || e.tags.entrance) houses.push([+la.toFixed(6), +lo.toFixed(6), e.tags['addr:housenumber'] || '', e.tags['addr:street'] || '', e.tags.entrance ? 1 : 0, e.tags.ref || '']);
      if (!isPoi && !e.tags.entrance) continue;
      if (pois.length && pois[pois.length - 1].id === e.type + '/' + e.id) continue;
      pois.push({ id: e.type + '/' + e.id, lat: la, lon: lo, tags: tg });
    }
    const seenP = new Set(); const upois = pois.filter(o => !seenP.has(o.id) && seenP.add(o.id));
    const pack = { id: 'p' + Date.now(), name, bbox: bbox.map(Number), created: Date.now(), lat: Float64Array.from(lat), lon: Float64Array.from(lon), ways, pois: upois, houses };
    await tx('readwrite', st => st.put(pack));
    const m = meta().filter(x => x.name !== name);
    m.push({ id: pack.id, name, bbox: pack.bbox, created: pack.created, ways: ways.length, pois: upois.length, houses: houses.length, mb: +((lat.length * 16 + ways.reduce((a, w) => a + w.nd.length * 4 + 40, 0) + upois.length * 200 + houses.length * 40) / 1e6).toFixed(1) });
    setMeta(m);
    packs.set(pack.id, index(pack));
    return m[m.length - 1];
  }
  async function remove(id) {
    await tx('readwrite', st => st.delete(id));
    setMeta(meta().filter(x => x.id !== id)); packs.delete(id);
    for (const k of [...graphs.keys()]) if (k.startsWith(id + ':')) graphs.delete(k);
  }
  async function load(id) {
    if (packs.has(id)) return packs.get(id);
    const p = await tx('readonly', st => st.get(id));
    if (!p) return null;
    const ip = index(p); packs.set(id, ip); return ip;
  }
  const inBox = (b, la, lo) => la >= b[0] && la <= b[2] && lo >= b[1] && lo <= b[3];
  const covering = (la, lo) => meta().filter(m => inBox(m.bbox, la, lo));
  async function packAt(la, lo) { const m = covering(la, lo)[0]; return m ? load(m.id) : null; }

  // ---------- Fazoviy indeks ----------
  const CELL = 0.01;
  function index(p) {
    const grid = new Map();
    p.ways.forEach((w, wi) => {
      let s = 90, n = -90, we = 180, e = -180;
      for (const i of w.nd) { const a = p.lat[i], o = p.lon[i]; if (a < s) s = a; if (a > n) n = a; if (o < we) we = o; if (o > e) e = o; }
      w.bb = [s, we, n, e];
      for (let x = Math.floor(we / CELL); x <= Math.floor(e / CELL); x++) for (let y = Math.floor(s / CELL); y <= Math.floor(n / CELL); y++) {
        const k = x + ',' + y; let a = grid.get(k); if (!a) grid.set(k, a = []); a.push(wi);
      }
    });
    p.grid = grid;
    return p;
  }
  function waysIn(p, s, w, n, e) {
    const out = new Set();
    for (let x = Math.floor(w / CELL); x <= Math.floor(e / CELL); x++) for (let y = Math.floor(s / CELL); y <= Math.floor(n / CELL); y++) {
      const a = p.grid.get(x + ',' + y); if (a) for (const i of a) out.add(i);
    }
    return [...out];
  }

  // ---------- Vektor xarita (internetsiz) ----------
  const LANG = () => ctx.lang();
  const wname = w => w.n['name:' + LANG()] || w.n.name || w.n['name:uz'] || w.n['name:en'] || '';
  const px = (lon, z) => (lon + 180) / 360 * 256 * 2 ** z;
  const py = (lat, z) => { const s = Math.sin(lat * Math.PI / 180); return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * 256 * 2 ** z; };
  const tileLon = (x, z) => x / 2 ** z * 360 - 180;
  const tileLat = (y, z) => { const n = Math.PI - 2 * Math.PI * y / 2 ** z; return 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n))); };
  function makeLayer() {
    const Layer = L.GridLayer.extend({
      createTile(c) {
        const cv = document.createElement('canvas'), dpr = Math.min(2, window.devicePixelRatio || 1);
        cv.width = cv.height = 256 * dpr; const g = cv.getContext('2d'); g.scale(dpr, dpr);
        g.fillStyle = '#f4efe6'; g.fillRect(0, 0, 256, 256);
        const n = tileLat(c.y, c.z), s = tileLat(c.y + 1, c.z), w = tileLon(c.x, c.z), e = tileLon(c.x + 1, c.z);
        const ox = c.x * 256, oy = c.y * 256, z = c.z;
        const pad = (e - w) * 0.05;
        const list = [];
        for (const p of packs.values()) { if (p.bbox[0] > n || p.bbox[2] < s || p.bbox[1] > e || p.bbox[3] < w) continue; for (const wi of waysIn(p, s - pad, w - pad, n + pad, e + pad)) list.push([p, p.ways[wi]]); }
        if (!list.length) { g.fillStyle = '#ebe5da'; g.fillRect(0, 0, 256, 256); return cv; }
        list.sort((a, b) => b[1].c - a[1].c); // kichik yo'llar pastda, katta yo'llar ustida
        const scale = 2 ** (z - 16);
        const W = k => Math.max(0.6, CLS[CODE[k]][4] * Math.max(0.35, Math.min(2.4, scale * 2.2)));
        const draw = (casing) => {
          for (const [p, wy] of list) {
            const cl = CLS[CODE[wy.c]]; if (z < cl[5]) continue;
            const bb = wy.bb; if (bb[0] > n + pad || bb[2] < s - pad || bb[1] > e + pad || bb[3] < w - pad) continue;
            const foot = wy.c >= 15;
            if (casing && foot) continue;
            g.beginPath();
            for (let j = 0; j < wy.nd.length; j++) { const i = wy.nd[j], X = px(p.lon[i], z) - ox, Y = py(p.lat[i], z) - oy; j ? g.lineTo(X, Y) : g.moveTo(X, Y); }
            g.lineCap = g.lineJoin = 'round';
            if (casing) { g.strokeStyle = wy.c <= 4 || (wy.c >= 10 && wy.c <= 13) ? '#c9a15c' : '#d6cdbf'; g.lineWidth = W(wy.c) + 1.6; g.setLineDash([]); }
            else { g.strokeStyle = cl[3]; g.lineWidth = W(wy.c); g.setLineDash(foot && wy.c !== 16 ? [2, 2] : []); }
            g.stroke();
          }
        };
        draw(true); draw(false); g.setLineDash([]);
        // Ko'cha nomlari
        if (z >= 15) {
          g.font = '600 10.5px Inter, system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
          const done = new Set();
          for (const [p, wy] of list) {
            const nm = wname(wy); if (!nm || done.has(nm) || wy.c >= 15 && z < 17) continue;
            let best = null, bl = 0;
            for (let j = 1; j < wy.nd.length; j++) {
              const a = wy.nd[j - 1], b = wy.nd[j];
              const x1 = px(p.lon[a], z) - ox, y1 = py(p.lat[a], z) - oy, x2 = px(p.lon[b], z) - ox, y2 = py(p.lat[b], z) - oy;
              const l = Math.hypot(x2 - x1, y2 - y1), mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
              if (l > bl && mx > 20 && mx < 236 && my > 10 && my < 246) { bl = l; best = [x1, y1, x2, y2, mx, my]; }
            }
            const tw = g.measureText(nm).width;
            if (!best || bl < tw + 8) continue;
            done.add(nm);
            let ang = Math.atan2(best[3] - best[1], best[2] - best[0]); if (ang > Math.PI / 2) ang -= Math.PI; if (ang < -Math.PI / 2) ang += Math.PI;
            g.save(); g.translate(best[4], best[5]); g.rotate(ang);
            g.lineWidth = 3; g.strokeStyle = 'rgba(255,255,255,.95)'; g.strokeText(nm, 0, 0); g.fillStyle = '#4a4036'; g.fillText(nm, 0, 0); g.restore();
          }
        }
        // Uy raqamlari va kirishlar (z17+)
        if (z >= 17) {
          g.font = '600 9.5px Inter, system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
          for (const p of packs.values()) if (p.houses) for (const h of p.houses) {
            if (h[0] > n || h[0] < s || h[1] < w || h[1] > e) continue;
            const X = px(h[1], z) - ox, Y = py(h[0], z) - oy;
            if (h[4]) { g.fillStyle = '#1f6f66'; g.beginPath(); g.arc(X, Y, 3, 0, 7); g.fill(); continue; }
            g.lineWidth = 2.5; g.strokeStyle = 'rgba(244,239,230,.95)'; g.strokeText(h[2], X, Y); g.fillStyle = '#8a6d4b'; g.fillText(h[2], X, Y);
          }
        }
        // Mahalla / hudud nomlari
        if (z >= 13) {
          g.font = (z >= 15 ? '700 12px' : '700 11px') + ' Inter, system-ui, sans-serif'; g.textAlign = 'center';
          for (const p of packs.values()) for (const o of p.pois) {
            const t = o.tags; if (!(t.place || (t.landuse === 'residential') || t.boundary)) continue;
            if (o.lat > n || o.lat < s || o.lon < w || o.lon > e) continue;
            const nm = t['name:' + LANG()] || t.name; if (!nm) continue;
            const X = px(o.lon, z) - ox, Y = py(o.lat, z) - oy;
            g.lineWidth = 3; g.strokeStyle = 'rgba(244,239,230,.9)'; g.strokeText(nm.toUpperCase(), X, Y); g.fillStyle = '#7a6a8c'; g.fillText(nm.toUpperCase(), X, Y);
          }
        }
        return cv;
      },
    });
    return new Layer({ maxZoom: 19, minZoom: 5, attribution: '© OpenStreetMap (offline)' });
  }

  // ---------- Qidiruv ----------
  const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[ʻʼ'`’‘"]/g, '').replace(/\s+/g, ' ').trim();
  function search(q) {
    const nq = norm(q); if (nq.length < 2) return [];
    const res = [];
    for (const p of packs.values()) {
      for (const o of p.pois) {
        let hit = 0; for (const k in o.tags) if (k.startsWith('name')) { const v = norm(o.tags[k]); if (v.startsWith(nq)) { hit = 2; break; } if (v.includes(nq)) hit = 1; }
        if (hit) res.push({ s: hit + (o.tags.place ? .5 : 0), id: o.id, lat: o.lat, lon: o.lon, tags: o.tags, name: o.tags['name:' + LANG()] || o.tags.name, sub: '📦 ' + (o.tags.amenity || o.tags.tourism || o.tags.leisure || o.tags.place || o.tags.shop || o.tags.historic || '').replace(/_/g, ' ') });
      }
      const seen = new Set();
      for (const w of p.ways) {
        const nm = wname(w); if (!nm || seen.has(nm)) continue; const v = norm(Object.values(w.n).join(' '));
        if (v.includes(nq)) { seen.add(nm); const i = w.nd[w.nd.length >> 1]; res.push({ s: v.startsWith(nq) ? 1.8 : .9, id: 'w:' + nm, lat: p.lat[i], lon: p.lon[i], name: nm, sub: '🛣️ ' + ctx.t('streetsN') }); }
      }
    }
    // Manzil: "ko'cha raqam" (masalan "Navoiy 25")
    const m = nq.match(/^(.*?)[ ,]+(\d+[a-zа-я]?(\/\d+)?)$/i);
    if (m) for (const p of packs.values()) if (p.houses) for (const h of p.houses) {
      if (norm(h[2]) === m[2] && (!m[1] || norm(h[3]).includes(m[1]))) res.push({ s: 3, id: 'h:' + h[0] + ',' + h[1], lat: h[0], lon: h[1], name: (h[3] ? h[3] + ', ' : '') + h[2], sub: '🏠 ' + ctx.t('house') });
    }
    return res.sort((a, b) => b.s - a.s).slice(0, 15);
  }
  function poisIn(bounds, match) {
    const out = [];
    for (const p of packs.values()) for (const o of p.pois) if (bounds.contains([o.lat, o.lon]) && match(o.tags)) out.push(o);
    return out;
  }
  // Nuqtaga eng yaqin nom (haydovchi kartasi uchun, internetsiz)
  function nearestName(la, lo, lang) {
    let best = null, bd = 1e9;
    for (const p of packs.values()) {
      for (const o of p.pois) { if (!o.tags.name) continue; const d = ctx.dist([la, lo], [o.lat, o.lon]); if (d < bd && d < 80) { bd = d; best = o.tags['name:' + lang] || o.tags.name; } }
      if (!best) for (const wi of waysIn(p, la - .002, lo - .002, la + .002, lo + .002)) { const w = p.ways[wi]; const nm = w.n['name:' + lang] || w.n.name; if (!nm) continue; for (const i of w.nd) { const d = ctx.dist([la, lo], [p.lat[i], p.lon[i]]); if (d < bd) { bd = d; best = nm; } } }
    }
    return best;
  }

  // Nuqta manzili internetsiz: eng yaqin uy raqami, ko'cha, mahalla
  function addressAt(la, lo, lang) {
    let hb = null, hd = 60, rb = null, rd = 120, mb = null, md = 3000;
    for (const p of packs.values()) {
      if (!inBox(p.bbox, la, lo)) continue;
      if (p.houses) for (const h of p.houses) { if (h[4]) continue; const d = ctx.dist([la, lo], [h[0], h[1]]); if (d < hd) { hd = d; hb = h; } }
      for (const wi of waysIn(p, la - .002, lo - .002, la + .002, lo + .002)) { const w = p.ways[wi]; const nm = w.n['name:' + lang] || w.n.name; if (!nm) continue; for (const i of w.nd) { const d = ctx.dist([la, lo], [p.lat[i], p.lon[i]]); if (d < rd) { rd = d; rb = nm; } } }
      for (const o of p.pois) { const t = o.tags; if (!(t.place || t.landuse === 'residential' || t.boundary)) continue; const d = ctx.dist([la, lo], [o.lat, o.lon]); if (d < md) { md = d; mb = t['name:' + lang] || t.name; } }
    }
    return { house: hb ? hb[2] : '', road: (hb && hb[3]) || rb || '', mahalla: mb || '' };
  }

  // ---------- Yo'l topish (A*) ----------
  function graph(p, mode) {
    const key = p.id + ':' + mode; if (graphs.has(key)) return graphs.get(key);
    const N = p.lat.length, car = mode === 'car';
    const deg = new Int32Array(N + 1);
    const ok = w => { const c = CLS[CODE[w.c]]; return car ? c[1] > 0 : c[2] === 1; };
    const sp = w => car ? CLS[CODE[w.c]][1] / 3.6 : 1.35; // m/s
    for (const w of p.ways) if (ok(w)) for (let j = 1; j < w.nd.length; j++) {
      const a = w.nd[j - 1], b = w.nd[j];
      if (!car || w.o !== -1) deg[a]++; if (!car || w.o !== 1) deg[b]++;
    }
    const off = new Int32Array(N + 1); for (let i = 0; i < N; i++) off[i + 1] = off[i] + deg[i];
    const E = off[N], to = new Int32Array(E), wt = new Float32Array(E), len = new Float32Array(E), wid = new Int32Array(E), fill = off.slice(0, N);
    p.ways.forEach((w, wi) => {
      if (!ok(w)) return; const v = sp(w);
      for (let j = 1; j < w.nd.length; j++) {
        const a = w.nd[j - 1], b = w.nd[j], d = ctx.dist([p.lat[a], p.lon[a]], [p.lat[b], p.lon[b]]);
        if (!car || w.o !== -1) { const k = fill[a]++; to[k] = b; wt[k] = d / v; len[k] = d; wid[k] = wi; }
        if (!car || w.o !== 1) { const k = fill[b]++; to[k] = a; wt[k] = d / v; len[k] = d; wid[k] = wi; }
      }
    });
    // Eng yaqin tugun uchun katakcha indeksi
    const NG = new Map(), C2 = 0.003;
    for (let i = 0; i < N; i++) if (off[i + 1] > off[i]) { const k = Math.floor(p.lon[i] / C2) + ',' + Math.floor(p.lat[i] / C2); let a = NG.get(k); if (!a) NG.set(k, a = []); a.push(i); }
    const gr = { off, to, wt, len, wid, NG, C2, vmax: car ? 25 : 1.35 };
    graphs.set(key, gr); return gr;
  }
  function nearest(p, gr, la, lo) {
    const cx = Math.floor(lo / gr.C2), cy = Math.floor(la / gr.C2);
    for (let r = 0; r < 6; r++) {
      let best = -1, bd = 1e12;
      for (let x = cx - r; x <= cx + r; x++) for (let y = cy - r; y <= cy + r; y++) {
        const a = gr.NG.get(x + ',' + y); if (a) for (const i of a) { const d = (p.lat[i] - la) ** 2 + ((p.lon[i] - lo) * Math.cos(la * Math.PI / 180)) ** 2; if (d < bd) { bd = d; best = i; } }
      }
      if (best >= 0) return best;
    }
    return -1;
  }
  async function route(mode, A, B) {
    const p = await packAt(A.lat, A.lon); if (!p || !inBox(p.bbox, B.lat, B.lon)) return null;
    const gr = graph(p, mode === 'foot' ? 'foot' : 'car');
    const s = nearest(p, gr, A.lat, A.lon), t = nearest(p, gr, B.lat, B.lon); if (s < 0 || t < 0) return null;
    const N = p.lat.length, g = new Float64Array(N).fill(Infinity), prev = new Int32Array(N).fill(-1), pe = new Int32Array(N).fill(-1), closed = new Uint8Array(N);
    const h = i => ctx.dist([p.lat[i], p.lon[i]], [p.lat[t], p.lon[t]]) / gr.vmax;
    // Ikkilik uyum (heap)
    const hk = [], hv = [];
    const push = (i, f) => { hk.push(f); hv.push(i); let c = hk.length - 1; while (c > 0) { const q = (c - 1) >> 1; if (hk[q] <= hk[c]) break; [hk[q], hk[c]] = [hk[c], hk[q]]; [hv[q], hv[c]] = [hv[c], hv[q]]; c = q; } };
    const pop = () => { const top = hv[0], lk = hk.pop(), lv = hv.pop(); if (hk.length) { hk[0] = lk; hv[0] = lv; let c = 0; for (;;) { const l = 2 * c + 1, r = l + 1; let m = c; if (l < hk.length && hk[l] < hk[m]) m = l; if (r < hk.length && hk[r] < hk[m]) m = r; if (m === c) break; [hk[m], hk[c]] = [hk[c], hk[m]]; [hv[m], hv[c]] = [hv[c], hv[m]]; c = m; } } return top; };
    g[s] = 0; push(s, h(s));
    let it = 0;
    while (hk.length) {
      const u = pop(); if (closed[u]) continue; closed[u] = 1; if (u === t) break; if (++it > 2e6) break;
      for (let k = gr.off[u]; k < gr.off[u + 1]; k++) { const v = gr.to[k], nd = g[u] + gr.wt[k]; if (nd < g[v]) { g[v] = nd; prev[v] = u; pe[v] = k; push(v, nd + h(v)); } }
    }
    if (!isFinite(g[t])) return null;
    const path = [], edges = []; for (let v = t; v !== -1; v = prev[v]) { path.push(v); if (pe[v] >= 0) edges.push(pe[v]); }
    path.reverse(); edges.reverse();
    let dist = 0; for (const k of edges) dist += gr.len[k];
    // Qadamlar: ketma-ket bir xil ko'cha qismlari birlashtiriladi, burilish yo'nalishi aniqlanadi
    const steps = []; let cur = null;
    const bear = (a, b) => Math.atan2((p.lon[b] - p.lon[a]) * Math.cos(p.lat[a] * Math.PI / 180), p.lat[b] - p.lat[a]) * 180 / Math.PI;
    edges.forEach((k, j) => {
      const w = p.ways[gr.wid[k]], nm = wname(w) || '';
      if (!cur || cur.name !== nm) {
        let mod = 'straight';
        if (cur) { const a = path[j - 1] ?? path[j], b = path[j], c = path[j + 1]; let d = bear(b, c) - bear(a, b); while (d > 180) d -= 360; while (d < -180) d += 360; mod = Math.abs(d) < 25 ? 'straight' : d > 0 ? (d > 120 ? 'sharp right' : d < 50 ? 'slight right' : 'right') : (d < -120 ? 'sharp left' : d > -50 ? 'slight left' : 'left'); }
        cur = { name: nm, distance: 0, maneuver: { type: steps.length ? 'turn' : 'depart', modifier: mod } }; steps.push(cur);
      }
      cur.distance += gr.len[k];
    });
    steps.push({ name: '', distance: 0, maneuver: { type: 'arrive' } });
    return { offline: true, distance: dist, duration: g[t] * (mode === 'foot' ? 1 : 1.25), geometry: { type: 'LineString', coordinates: path.map(i => [p.lon[i], p.lat[i]]) }, legs: [{ steps }] };
  }

  // Ishga tushganda: saqlangan paketlarni fon rejimida xotiraga yuklash
  async function warm() { for (const m of meta()) { try { await load(m.id); } catch {} } }

  return { download, remove, load, list: meta, covering, packAt, makeLayer, search, poisIn, route, nearestName, addressAt, warm, loaded: () => packs.size };
};
