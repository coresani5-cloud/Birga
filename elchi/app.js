/* Elchi — savdo agentlari tizimi (SFA).
   Umumiy baza: server (/api, Cloudflare D1). Brauzerda: kesh + yuborilmagan o‘zgarishlar navbati (oflayn ishlaydi). */
'use strict';

/* ================= Yordamchilar ================= */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => Math.round(n || 0).toLocaleString('ru-RU').replace(/,/g, ' ') + ' so‘m';
const pad = n => String(n).padStart(2, '0');
const fmtDur = s => { s = Math.max(0, Math.floor(s)); return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`; };
const fmtMin = s => { const m = Math.round(s / 60); return m < 60 ? `${m} daq` : `${Math.floor(m / 60)} soat ${m % 60} daq`; };
const fmtTime = t => { const d = new Date(t); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const fmtDate = t => { const d = new Date(t); return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`; };
const dayKey = t => { const d = new Date(t); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const isToday = t => dayKey(t) === dayKey(Date.now());
const initials = n => (n || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();
const hasLoc = c => !!c && c.lat != null && c.lng != null && c.lat !== '' && isFinite(+c.lat) && isFinite(+c.lng);
function distM(a, b) {
  if (!hasLoc(a) || !hasLoc(b)) return Infinity;            // joylashuvi kiritilmagan do'kon — oxirida
  const R = 6371000, r = x => x * Math.PI / 180;
  const dLa = r(b.lat - a.lat), dLo = r(b.lng - a.lng);
  const h = Math.sin(dLa / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
const fmtDist = m => m == null || !isFinite(m) ? '—' : m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove('show'), 2600); }

/* ================= IndexedDB (rasm/audio) ================= */
const blobDB = (() => {
  let dbp;
  const open = () => dbp || (dbp = new Promise((res, rej) => {
    const r = indexedDB.open('elchi-media', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('blobs');
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error);
  }));
  const tx = async (mode, fn) => { const db = await open(); return new Promise((res, rej) => { const t = db.transaction('blobs', mode); const q = fn(t.objectStore('blobs')); t.oncomplete = () => res(q && q.result); t.onerror = () => rej(t.error); }); };
  return {
    put: (k, v) => tx('readwrite', s => s.put(v, k)),
    get: k => tx('readonly', s => s.get(k)),
    del: k => tx('readwrite', s => s.delete(k)),
  };
})();
const urlCache = new Map();
async function blobURL(key) {
  if (urlCache.has(key)) return urlCache.get(key);
  const b = await blobDB.get(key); if (!b) return '';
  const u = URL.createObjectURL(b); urlCache.set(key, u); return u;
}


/* ================= Premium ikonkalar: emoji -> SVG ================= */
const EMO = { '📍': 'pin', '🧾': 'receipt', '⏹️': 'stop', '⏹': 'stop', '🗺️': 'map', '✏️': 'edit', '🗑️': 'trash', '🧭': 'compass', '📦': 'box', '✅': 'check',
  '📋': 'copy', '🔑': 'key', '💵': 'cash', '💳': 'card', '📷': 'camera', '🎯': 'target', '🔐': 'lock', '📚': 'book', '＋': 'plus', '⏱️': 'timer', '🎙️': 'mic',
  '⚡': 'bolt', '✕': 'x', '⎋': 'logout', '👥': 'users', '💬': 'chat', '📈': 'trend', '📊': 'chart', '🏠': 'home', '🏪': 'store', '🚶': 'walk', '☁️': 'cloud',
  '📡': 'signal', '🛰️': 'signal', '⚠️': 'warn', '↑': 'up', '🔍': 'target', '✈️': 'send', '▶': 'play', '↺': 'refresh', '🔁': 'refresh', '📅': 'calendar', '⏳': 'timer' };
const EMO_RE = new RegExp('^\\s*(' + Object.keys(EMO).map(k => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')\\s*');
const ic = (n, cls = '') => `<svg class="ico ${cls}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const ICON_SEL = '.end-h,.visit-hero .shop,.boss-link,.debt-box,.btn,.icon-btn,.edit-btn,.rec-btn,.gps-pill,.stat .em,.card h3,.sheet h2,.chip,.badge,.oc-h b,.gps-box .big,.x,.empty .big';
function iconize(root) {
  if (!root || root.nodeType !== 1) return;
  const els = root.matches?.(ICON_SEL) ? [root, ...root.querySelectorAll(ICON_SEL)] : root.querySelectorAll(ICON_SEL);
  for (const el of els) {
    const t = [...el.childNodes].find(n => n.nodeType === 3 && n.textContent.trim()) ; if (!t) continue;
    if (t !== el.firstChild && !(el.firstChild?.nodeType === 3 && !el.firstChild.textContent.trim())) continue;
    const m = t.textContent.match(EMO_RE); if (!m) continue;
    t.textContent = t.textContent.slice(m[0].length);
    el.insertAdjacentHTML('afterbegin', ic(EMO[m[1]]));
    el.classList.add('has-ico');
  }
}
new MutationObserver(ms => { for (const m of ms) { if (m.type === 'characterData') iconize(m.target.parentElement); else m.addedNodes.forEach(n => n.nodeType === 1 ? iconize(n) : n.parentElement && iconize(n.parentElement)); } })
  .observe(document.body, { childList: true, subtree: true, characterData: true });
iconize(document.body);

/* ================= Katalog ================= */
const CENTER = { lat: 41.3111, lng: 69.2797 }; // Toshkent
const BASE_BRANDS = [
  { id: 'HydroPlast', name: 'HydroPlast', short: 'HydroPlast', color: '#1951fc' },
  { id: 'WaterPro', name: 'WaterPro', short: 'WaterPro', color: '#0ea5c6' },
  { id: 'Sanicore', name: 'Sanicore va boshqa kompaniyalar', short: 'Sanicore+', color: '#6d5dfc' },
];
const CAT_ICON = { 'Quvurlar': '📏', 'Fitinglar': '🔩', 'Kranlar va ventillar': '🚰', 'Isitish va kollektor': '🔥', 'Kanalizatsiya': '🕳️', 'Smesitellar': '🚿', 'Asbob-uskunalar': '🛠️', 'Boshqa': '📦' };
const CATS = Object.keys(CAT_ICON);
const P = (id, cat, name) => ({ id, brand: 'Sanicore', cat, name, price: 0, unit: 'dona', promo: 0, img: '', sku: '' });
const BASE_PRODUCTS = [
  ...(window.CATALOG_HYDROPLAST || []),   // hydro.uz, rasmiy PDF katalog
  ...(window.CATALOG_WATERPRO || []),     // waterpro.uz
  // Sanicore va boshqa kompaniyalar — umumiy pozitsiyalar (rahbar tahrirlaydi)
  P('sc1', 'Smesitellar', 'Oshxona smesiteli'), P('sc2', 'Smesitellar', 'Vanna smesiteli dush bilan'),
  P('sc3', 'Kranlar va ventillar', 'Latun sharli kran 1/2"'), P('sc4', 'Kranlar va ventillar', 'Latun sharli kran 3/4"'),
  P('sc5', 'Kanalizatsiya', 'Kanalizatsiya quvuri 50 mm 1 m'), P('sc6', 'Kanalizatsiya', 'Kanalizatsiya quvuri 110 mm 2 m'),
  P('sc7', 'Kanalizatsiya', 'Sifon (rakovina uchun)'), P('sc8', 'Isitish va kollektor', 'Radiator kran 1/2"'),
  P('sc9', 'Asbob-uskunalar', 'PPR payvandlash apparati 20–63 mm'), P('sc10', 'Asbob-uskunalar', 'PPR quvur qaychisi 42 mm'),
  P('sc11', 'Boshqa', 'FUM lenta'),
];
const RESULTS = ['Buyurtma olindi', 'Qayta kelish kerak', 'Egasi yo‘q edi', 'Do‘kon yopiq', 'Rad etdi', 'Faqat to‘lov oldim'];
const COMPETITORS = ['Narxi arzonroq', 'Yetkazib berish tezroq', 'Kreditga beradi', 'Aksiyalari ko‘p', 'Sifati yaxshiroq'];
const ORDER_ST = { new: { t: 'Yangi', c: 'b-or' }, handed: { t: '📤 Yuborildi', c: 'b-navy' }, accepted: { t: '✅ Qabul qilindi', c: 'b-ok' }, processing: { t: '⚙️ Tayyorlanmoqda', c: 'b-warn' }, shipping: { t: '🚚 Yo‘lda', c: 'b-ship' }, delivered: { t: '🏁 Yetib bordi', c: 'b-done' }, cancelled: { t: '❌ Bekor qilindi', c: 'b-bad' } };
// Zakaz bosqichlari (botdagi tugmalar bilan bir xil)
const STAGES = [['handed', '📤', 'Yuborildi'], ['accepted', '✅', 'Qabul qilindi'], ['processing', '⚙️', 'Tayyorlanmoqda'], ['shipping', '🚚', 'Yo‘lda'], ['delivered', '🏁', 'Yetib bordi']];
const IN_WORK = ['accepted', 'processing', 'shipping'];

/* ================= Rejim: agent ilovasi yoki boshliq paneli (/boshliq) ================= */
const BOSS = /^\/boshliq/.test(location.pathname);
const DEMO = /^\/demo/.test(location.pathname);     // sinov: serversiz, namunaviy ma'lumot
const LIGHT = DEMO;                                    // yangi yorug' premium dizayn (hozircha faqat demoda)
const SFX = BOSS ? '-boss' : DEMO ? '-demo' : '';
document.body.classList.toggle('boss', BOSS);
document.body.classList.toggle('theme-light', LIGHT);
document.body.classList.toggle('demo', DEMO);

/* ================= Saqlash: kesh, navbat, sessiya ================= */
const LS = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { toast('Xotira to‘ldi'); } },
};
let AUTH = LS.get('elchi-auth' + SFX, null);            // { token, user }
const DEMO_USER = { id: 'demo-agent', name: 'Aziz Karimov', role: 'agent' };
if (DEMO) AUTH = { token: 'demo', user: DEMO_USER };
let C = LS.get('elchi-cache-v4' + SFX, null);            // server ma'lumotlari keshi
const emptyCache = () => ({ since: 0, docs: {}, users: [], pings: [] });
if (!C || (AUTH && C.uid !== AUTH.user.id)) C = emptyCache();
let OUT = LS.get('elchi-outbox' + SFX, []);              // yuborilmagan hujjatlar
let MOUT = LS.get('elchi-media-out' + SFX, []);          // yuborilmagan media kalitlari
let L0 = LS.get('elchi-local' + SFX, { active: null, pos: null, ui: {} }); // shu qurilma holati
if (BOSS && (L0.active || L0.ready)) { L0.active = null; L0.ready = null; LS.set('elchi-local' + SFX, L0); } // boshliq panelida tashrif bo'lmaydi
const saveCache = () => { C.uid = AUTH?.user.id; LS.set('elchi-cache-v4' + SFX, C); };
const saveOut = () => { LS.set('elchi-outbox' + SFX, OUT); LS.set('elchi-media-out' + SFX, MOUT); updateSyncPill(); };
const saveLocal = () => LS.set('elchi-local' + SFX, L0);
const me = () => AUTH?.user || {};
const isMgr = () => me().role === 'manager';

const docsOf = kind => Object.entries(C.docs[kind] || {}).filter(([, d]) => !d.deleted).map(([id, d]) => ({ ...d.data, id, _by: d.user_id, _upd: d.updated }));
const getDoc = (kind, id) => { const d = C.docs[kind]?.[id]; return d && !d.deleted ? { ...d.data, id, _by: d.user_id } : null; };
function putDoc(kind, id, data, deleted = false) {
  const clean = { ...data }; delete clean.id; delete clean._by; delete clean._upd;
  (C.docs[kind] ||= {})[id] = { data: clean, user_id: C.docs[kind]?.[id]?.user_id || me().id, updated: Date.now(), deleted };
  OUT = OUT.filter(o => !(o.kind === kind && o.id === id)); OUT.push({ kind, id, data: clean, deleted });
  _ver++; saveCache(); saveOut(); scheduleSync(300);
}

let _clients, _products, _ver = 0, _cver = -1, _pver = -1;
const bump = () => { _ver++; };
const clients = () => { if (_cver !== _ver) { _clients = docsOf('client'); _cver = _ver; } return _clients; };
const client = id => clients().find(c => c.id === id);
function products() {
  if (_pver === _ver) return _products;
  const ov = C.docs.product || {}; const out = [];
  for (const b of BASE_PRODUCTS) { const o = ov[b.id]; if (o?.deleted) continue; out.push(o ? { ...b, ...o.data, id: b.id } : b); }
  for (const [id, o] of Object.entries(ov)) if (!o.deleted && !BASE_PRODUCTS.some(b => b.id === id)) out.push({ ...o.data, id, _by: o.user_id });
  _products = out; _pver = _ver; return out;
}
const product = id => products().find(p => p.id === id);
const visits = () => docsOf('visit');
const allOrders = () => docsOf('order');
const orders = () => allOrders().filter(o => o.status !== 'draft');
const draftOrders = () => allOrders().filter(o => o.status === 'draft' && o.items?.length);
const userName = id => C.users.find(u => u.id === id)?.name || '—';
const BRAND_COLORS = ['#f59e0b', '#ef4444', '#10b981', '#ec4899', '#8b5cf6', '#14b8a6', '#f97316'];
const brands = () => [...BASE_BRANDS, ...docsOf('brand').sort((a, b) => (a.created || 0) - (b.created || 0)).map(b => ({ id: b.id, name: b.name, short: b.short || b.name, color: b.color || '#f59e0b', _by: b._by }))];
const brandOf = id => brands().find(b => b.id === id) || brands()[2];
const pIcon = p => { const c = p?.cat || ''; if (CAT_ICON[c]) return CAT_ICON[c]; const l = c.toLowerCase();
  return /труб|quvur/.test(l) ? '📏' : /кран|kran|вентил/.test(l) ? '🚰' : /канализ|pvc/.test(l) ? '🕳️' : /коллектор|безопас/.test(l) ? '🔥' : /ёмкост/.test(l) ? '🛢️' : /фитинг|fiting/.test(l) ? '🔩' : '📦'; };
const mediaURL = k => '/api/media/' + k;
function pImgHTML(p, cls = 'pimg') { return p.img ? `<img class="${cls}" data-pimg="${esc(p.img)}" alt="" loading="lazy">` : `<span class="${cls} pimg-ph">${pIcon(p)}</span>`; }
async function hydrateImgs(root = document) {
  for (const im of $$('img[data-pimg]', root)) {
    const v = im.dataset.pimg; im.removeAttribute('data-pimg'); im.dataset.zoom = '1';
    im.onerror = () => im.replaceWith(Object.assign(document.createElement('span'), { className: im.className + ' pimg-ph', textContent: '📦' }));
    im.src = v.startsWith('idb:') ? (await blobURL(v.slice(4))) || mediaURL(v.slice(4)) : v.startsWith('media:') ? (await blobURL(v.slice(6))) || mediaURL(v.slice(6)) : v;
  }
}
async function mediaSrc(key) { return (await blobURL(key)) || mediaURL(key); }
const myVisits = () => visits().filter(v => v._by === me().id);
const todayVisits = (uid) => visits().filter(v => isToday(v.start) && (!uid || v._by === uid));
const visitedToday = id => todayVisits().some(v => v.clientId === id);
const routeId = () => me().id + '_' + dayKey(Date.now());
const routeIds = () => getDoc('route', routeId())?.ids || [];
const setRoute = ids => putDoc('route', routeId(), { ids, day: dayKey(Date.now()) });
const qtyFmt = n => (Math.round(n * 100) / 100).toLocaleString('ru-RU');
const unitFmt = u => u === 'metr' ? 'm' : u === 'dona' ? 'dona' : u;

/* ================= Server bilan aloqa ================= */
let online = navigator.onLine, syncing = false, syncTimer = null;
async function api(path, opts = {}) {
  if (DEMO) return demoApi(path, opts);
  const h = { ...(opts.headers || {}) };
  if (AUTH?.token) h.authorization = 'Bearer ' + AUTH.token;
  if (opts.json !== undefined) { h['content-type'] = 'application/json'; opts.body = JSON.stringify(opts.json); }
  const r = await fetch(path, { method: opts.method || 'GET', headers: h, body: opts.body });
  let data = null; try { data = await r.json(); } catch {}
  if (r.status === 401 && AUTH && !path.includes('/login')) { logout(true); throw new Error('Sessiya tugadi, qayta kiring'); }
  if (!r.ok) throw new Error(data?.error || ('Xato ' + r.status));
  return data;
}
/* Demo: server o'rniga — hammasi shu brauzerda */
async function demoApi(path, opts) {
  if (path.startsWith('/api/sync')) return { docs: [], users: [DEMO_USER, { id: 'demo-boss', name: 'Boshliq (demo)', role: 'manager', active: 1 }], pings: [], now: Date.now(), more: false, me: DEMO_USER, settings: C.settings || {} };
  if (path === '/api/users') return { users: [DEMO_USER], setup: false };
  return { ok: true, saved: [], now: Date.now() };
}
function seedDemo() {
  const now = Date.now(), d = 864e5;
  const shops = [
    ['Usta Santexnika', 'Akmal Yusupov', 'Chilonzor 9-kv, 12-uy', '+998 90 123 45 67', 41.2856, 69.2044, 1250000],
    ['Suv Olami', 'Dilnoza Karimova', 'Yunusobod 4-mavze, 18', '+998 93 555 11 22', 41.3640, 69.2870, 0],
    ['Mega Qurilish', 'Sardor Raximov', 'Mirzo Ulug‘bek ko‘ch., 56', '+998 97 700 70 70', 41.3260, 69.3350, 3400000],
    ['Quvur Market', 'Jasur Aliyev', 'Amir Temur shoh ko‘chasi, 108', '+998 91 444 88 99', 41.3380, 69.2850, 540000],
    ['Do‘stlik Santexnika', 'Gulnora Tursunova', 'Sergeli 7, 33-uy', '+998 99 321 65 87', 41.2260, 69.2210, 0],
    ['Havas Qurilish', 'Bekzod Ergashev', 'Shayxontohur, Navoiy ko‘ch. 14', '+998 90 909 09 09', 41.3230, 69.2400, 870000],
    ['Oqim', 'Malika Sobirova', 'Olmazor, Qorasaroy 27', '+998 94 111 22 33', 41.3480, 69.2190, 0],
    ['Bobur Fitinglar', 'Otabek Nazarov', 'Yakkasaroy, Bobur ko‘ch. 5', '+998 95 600 60 60', 41.2920, 69.2600, 2100000],
  ];
  const put = (kind, id, data, by = DEMO_USER.id) => { (C.docs[kind] ||= {})[id] = { data, user_id: by, updated: now, deleted: false }; };
  shops.forEach((x, i) => put('client', 'dc' + i, { name: x[0], owner: x[1], address: x[2], phone: x[3], lat: x[4], lng: x[5], debt: x[6], createdAt: now - (30 - i) * d, nextVisit: i < 3 ? now - (i % 2) * d : now + (i + 2) * d }));
  const pick = ['hp45', 'hp46', 'hp17', 'hp36', 'hp11', 'hp7', 'hp54', 'hp66', 'hp86', 'hp3', 'wp20', 'wp40'];
  for (let k = 0; k < 6; k++) {
    const ci = (k * 3) % shops.length, t = now - (k + 1) * d * 1.3;
    const items = [0, 1, 2].map(j => { const p = product(pick[(k * 2 + j * 3) % pick.length]) || products()[k + j]; return { pid: p.id, brand: p.brand, name: p.name, sku: p.sku, unit: p.unit, qty: (j + 1) * (k + 2), price: 0 }; });
    put('order', 'do' + k, { clientId: 'dc' + ci, clientName: shops[ci][0], clientAddress: shops[ci][2], visitId: 'dv' + k, agentName: DEMO_USER.name, date: t, status: k < 2 ? 'new' : k < 4 ? 'handed' : 'accepted', note: '', items, handedAt: k >= 2 ? t + 6e6 : null });
    put('visit', 'dv' + k, { clientId: 'dc' + ci, clientName: shops[ci][0], start: t - 18 * 6e4, end: t, durationSec: 18 * 60, result: 'Buyurtma olindi', rating: 4, competitors: [], note: 'Demo tashrif', photos: [], audios: [], orderId: 'do' + k, agentName: DEMO_USER.name });
  }
  put('route', DEMO_USER.id + '_' + dayKey(now), { ids: ['dc3', 'dc0', 'dc7', 'dc5', 'dc1'], day: dayKey(now) });
  C.seeded = true; C.uid = DEMO_USER.id; bump(); saveCache();
}
function resetDemo() {
  if (!confirm('Demo ma’lumotlar boshlang‘ich holatga qaytarilsinmi?')) return;
  ['elchi-auth-demo', 'elchi-cache-v4-demo', 'elchi-outbox-demo', 'elchi-media-out-demo', 'elchi-local-demo'].forEach(k => localStorage.removeItem(k));
  location.reload();
}
function scheduleSync(ms = 15000) { clearTimeout(syncTimer); syncTimer = setTimeout(sync, ms); }
async function sync() {
  clearTimeout(syncTimer);
  if (!AUTH || syncing) return scheduleSync();
  syncing = true;
  try {
    // 1) media
    for (const key of [...MOUT]) {
      const b = await blobDB.get(key);
      if (b) await api('/api/media/' + key, { method: 'PUT', body: b, headers: { 'content-type': b.type || 'application/octet-stream' } });
      MOUT = MOUT.filter(k => k !== key); saveOut();
    }
    // 2) hujjatlar
    while (OUT.length) {
      const batch = OUT.slice(0, 100);
      await api('/api/docs', { method: 'POST', json: batch });
      OUT = OUT.filter(o => !batch.includes(o)); saveOut();
    }
    // 3) yangilarini olish
    let more = true, changed = false;
    while (more) {
      const r = await api('/api/sync?since=' + C.since);
      for (const d of r.docs) if (d.kind === 'order' && !BOSS && d.user_id === me()?.id) { const prev = C.docs.order?.[d.id]?.data?.status; if (prev && prev !== d.data?.status && ORDER_ST[d.data?.status] && !['new', 'draft', 'handed'].includes(d.data.status)) toast(`🧾 ${d.data.clientName || 'Zakaz'}: ${ORDER_ST[d.data.status].t}`); }
      for (const d of r.docs) { (C.docs[d.kind] ||= {})[d.id] = { data: d.data, user_id: d.user_id, updated: d.updated, deleted: !!d.deleted }; changed = true; }
      C.users = r.users; C.pings = r.pings; C.since = r.now; more = r.more;
      if (r.settings && JSON.stringify(r.settings) !== JSON.stringify(C.settings || {})) { C.settings = r.settings; refreshTiles(); }
      if (r.me && AUTH) { AUTH.user = r.me; LS.set('elchi-auth' + SFX, AUTH); }
    }
    saveCache(); bump(); online = true; updateSyncPill();
    if (changed || ['manager', 'home'].includes(curView)) softRefresh();
  } catch (e) { online = false; updateSyncPill(e.message); }
  finally { syncing = false; scheduleSync(document.hidden ? 60000 : 20000); }
}
function softRefresh() {
  if ($('#sheet') && !$('#sheet').classList.contains('hidden')) return;          // oyna ochiq — tegmaymiz
  if (['visit', 'catalog'].includes(curView)) return;                             // yozish jarayoni
  if (document.activeElement && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
  route(true);
}
function updateSyncPill(errMsg) {
  const p = $('#syncPill'); if (!p) return;
  if (DEMO) { p.className = 'gps-pill demo-pill'; p.textContent = 'DEMO'; p.title = 'Demo rejim: ma’lumotlar faqat shu qurilmada'; return; }
  const n = OUT.length + MOUT.length;
  p.className = 'gps-pill ' + (!online ? 'bad' : n ? '' : 'ok');
  p.textContent = !online ? `☁️ Oflayn${n ? ' · ' + n : ''}` : n ? `☁️ Yuborilmoqda · ${n}` : '☁️ Saqlangan';
  p.title = errMsg || (n ? 'Internet bo‘lganda serverga yuboriladi' : 'Barcha ma’lumot serverda');
}
let lastPing = 0;
function ping(force) {
  if (!AUTH || (!force && Date.now() - lastPing < 60000)) return;
  lastPing = Date.now();
  const a = L0.active;
  api('/api/ping', { method: 'POST', json: { lat: pos?.real ? pos.lat : null, lng: pos?.real ? pos.lng : null, acc: pos?.acc ?? null, activeClient: a?.clientId || null, activeSince: a?.start || null } }).catch(() => {});
}
async function queueMedia(blob, prefix) {
  const key = prefix + '_' + rid();
  await blobDB.put(key, blob); MOUT.push(key); saveOut(); scheduleSync(500);
  return key;
}
const rid = () => [...crypto.getRandomValues(new Uint8Array(12))].map(b => b.toString(16).padStart(2, '0')).join('');

/* ================= Kirish ================= */
async function showLogin(msg) {
  document.body.classList.add('locked');
  const box = $('#login');
  box.classList.remove('hidden');
  box.innerHTML = `<div class="login-card"><img src="logo-dark.png" alt="Elchi" class="login-logo"><p class="muted panel-tag">${BOSS ? '🔐 Boshliq paneli' : '🚶 Agent paneli'}</p><div id="loginBody"><div class="empty">Yuklanmoqda…</div></div></div>`;
  let r;
  try { r = await api('/api/users'); } catch (e) {
    $('#loginBody').innerHTML = `<div class="debt-box">Server bilan aloqa yo‘q: ${esc(e.message)}</div><button class="btn btn-primary btn-block" id="retry">Qayta urinish</button>`;
    $('#retry').onclick = () => showLogin(); return;
  }
  if (r.setup) {
    if (!BOSS) { $('#loginBody').innerHTML = `<div class="debt-box warn">Tizim hali sozlanmagan. Avval boshliq panelini oching.</div><a class="btn btn-primary btn-block" href="/boshliq">Boshliq paneli →</a>`; return; }
    $('#loginBody').innerHTML = `<div class="card-h"><h3>Birinchi sozlash</h3></div>
      <p class="small muted" style="margin-top:0">Boshliq akkauntini yarating. Agentlarni keyin “Xodimlar” bo‘limida qo‘shasiz.</p>
      <div class="field"><label>Ismingiz</label><input class="input" id="suName" autocomplete="name"></div>
      <div class="field"><label>Boshliq kodi (6–12 raqam)</label><input class="input code-input" id="suPin" type="password" inputmode="numeric" maxlength="12" autocomplete="new-password"></div>
      <div class="field"><label>Kodni takrorlang</label><input class="input code-input" id="suPin2" type="password" inputmode="numeric" maxlength="12" autocomplete="new-password"></div>
      <button class="btn btn-primary btn-block" id="suBtn">Yaratish va kirish</button>`;
    $('#suBtn').onclick = async () => {
      if ($('#suPin').value !== $('#suPin2').value) return toast('Kodlar bir xil emas');
      try { const a = await api('/api/setup', { method: 'POST', json: { name: $('#suName').value, pin: $('#suPin').value } }); onLogin(a); }
      catch (e) { toast(e.message); }
    };
    return;
  }
  if (BOSS) {
    $('#loginBody').innerHTML = `${msg ? `<div class="debt-box">${esc(msg)}</div>` : ''}
      <div class="field"><label>Boshliq kodi</label><input class="input code-input" id="pin" type="password" inputmode="numeric" maxlength="12" autocomplete="current-password" autofocus></div>
      <button class="btn btn-primary btn-block" id="loginBtn">🔐 Kirish</button>
`;
    const go = async () => { try { onLogin(await api('/api/login-code', { method: 'POST', json: { code: $('#pin').value } })); } catch (e) { toast(e.message); $('#pin').value = ''; } };
    $('#pin').onkeydown = e => { if (e.key === 'Enter') go(); };
    $('#loginBtn').onclick = go; setTimeout(() => $('#pin')?.focus(), 50);
    return;
  }
  let sel = null;
  const agents = r.users.filter(u => u.role !== 'manager');
  $('#loginBody').innerHTML = `${msg ? `<div class="debt-box">${esc(msg)}</div>` : ''}
    <div class="small muted" style="margin-bottom:8px">Kim sifatida kirasiz?</div>
    ${LS.get('elchi-pending', null) && !agents.some(u => u.name.toLowerCase() === String(LS.get('elchi-pending', '')).toLowerCase()) ? `<div class="debt-box warn">⏳ “${esc(LS.get('elchi-pending', ''))}” nomidan so‘rov yuborilgan. Boshliq tasdiqlagach ismingiz shu ro‘yxatda chiqadi.</div>` : ''}
    <div class="user-list">${agents.map(u => `<button class="pick" data-u="${esc(u.id)}"><div class="avatar" style="width:38px;height:38px">${esc(initials(u.name))}</div><div style="text-align:left"><b>${esc(u.name)}</b><div class="small muted">Agent</div></div></button>`).join('') || '<div class="empty small">Hozircha tasdiqlangan agent yo‘q. Pastdagi “Ro‘yxatdan o‘tish” orqali so‘rov yuboring yoki boshliqdan ism va PIN oling.</div>'}</div>
    <div id="pinBox" class="hidden"><div class="field" style="margin-top:12px"><label>PIN-kod</label><input class="input code-input" id="pin" type="password" inputmode="numeric" maxlength="8" autocomplete="current-password"></div>
    <button class="btn btn-primary btn-block" id="loginBtn">Kirish</button></div>
    <button class="btn btn-ghost btn-block" id="regBtn" style="margin-top:14px">＋ Ro‘yxatdan o‘tish (yangi agent)</button>`;
  $('#regBtn').onclick = () => {
    $('#loginBody').innerHTML = `<div class="card-h"><h3>Agent sifatida ro‘yxatdan o‘tish</h3></div>
      <p class="small muted" style="margin-top:0">So‘rov boshliqqa boradi. Tasdiqlangach shu ism va PIN bilan kirasiz.</p>
      <div class="field"><label>Ism familiya</label><input class="input" id="rgName" autocomplete="name"></div>
      <div class="field"><label>Telefon</label><input class="input" id="rgPhone" type="tel" placeholder="+998 __ ___ __ __"></div>
      <div class="field"><label>PIN-kod (4–8 raqam)</label><input class="input code-input" id="rgPin" type="password" inputmode="numeric" maxlength="8" autocomplete="new-password"></div>
      <button class="btn btn-primary btn-block" id="rgSave">📨 So‘rov yuborish</button>
      <button class="btn btn-ghost btn-block" id="rgBack" style="margin-top:8px">← Orqaga</button>`;
    $('#rgBack').onclick = () => showLogin();
    $('#rgSave').onclick = async () => {
      try { await api('/api/register', { method: 'POST', json: { name: $('#rgName').value, phone: $('#rgPhone').value, pin: $('#rgPin').value } });
        LS.set('elchi-pending', $('#rgName').value.trim()); toast('So‘rov yuborildi. Boshliq tasdiqlashini kuting'); showLogin(); }
      catch (e) { toast(e.message); }
    };
  };
  $$('#loginBody [data-u]').forEach(b => b.onclick = () => { sel = b.dataset.u; $$('#loginBody [data-u]').forEach(x => x.classList.toggle('sel', x === b)); $('#pinBox').classList.remove('hidden'); $('#pin').focus(); });
  const go = async () => { try { onLogin(await api('/api/login', { method: 'POST', json: { userId: sel, pin: $('#pin').value } })); } catch (e) { toast(e.message); $('#pin').value = ''; } };
  $('#loginBody').addEventListener('keydown', e => { if (e.key === 'Enter' && sel) go(); });
  $('#loginBody').addEventListener('click', e => { if (e.target.id === 'loginBtn') go(); });
}
function onLogin(a) {
  if (C.uid && C.uid !== a.user.id) { C = emptyCache(); }
  AUTH = a; LS.set('elchi-auth' + SFX, AUTH); saveCache();
  $('#login').classList.add('hidden'); document.body.classList.remove('locked');
  applyUser(); route(); sync(); ping(true);
}
function logout(expired) {
  if (DEMO) return resetDemo();
  if (!expired && (OUT.length || MOUT.length) && !confirm('Serverga yuborilmagan ma’lumot bor. Baribir chiqasizmi?')) return;
  if (!expired) api('/api/logout', { method: 'POST' }).catch(() => {});
  AUTH = null; LS.set('elchi-auth' + SFX, null);
  showLogin(expired ? 'Sessiya tugadi. Qayta kiring.' : '');
}
function applyUser() {
  if (LIGHT) $$('img[src="logo-dark.png"]').forEach(i => i.src = 'logo.png');
  const bs = document.querySelector('.brand-sub'); if (bs) bs.textContent = BOSS ? 'Boshliq paneli' : 'Agent paneli';
  if (!BOSS && isMgr()) { AUTH = null; LS.set('elchi-auth' + SFX, null); C = emptyCache(); saveCache(); showLogin(); return; }
  document.body.classList.toggle('role-manager', isMgr());
  $('#agentName').textContent = me().name ? `${me().name} · ${isMgr() ? 'Boshliq' : 'Agent'}` : '';
}

/* ================= GPS ================= */
let pos = L0.pos ? { ...L0.pos, real: false } : null;
function setGps(st, txt) { const p = $('#gpsPill'); p.className = 'gps-pill ' + (st === 'ok' ? 'ok' : st === 'bad' ? 'bad' : ''); p.textContent = txt; }
let gpsAt = 0;
function onPos(p) {
  pos = { lat: p.coords.latitude, lng: p.coords.longitude, acc: p.coords.accuracy, real: true }; gpsAt = Date.now();
  L0.pos = { lat: pos.lat, lng: pos.lng }; saveLocal();
  setGps('ok', `📡 ±${Math.round(pos.acc)} m`);
  updateMeMarker(); if (curView === 'map') renderNear(); ping();
}
function onPosErr(e) {
  if (pos && pos.real && Date.now() - gpsAt < 120000) return;
  if (!pos) pos = { ...CENTER, acc: null, real: false };
  setGps('bad', e && e.code === 1 ? '📡 GPS ruxsat yo‘q' : '📡 GPS topilmadi');
}
function startGps() { if (!('geolocation' in navigator)) return onPosErr(); navigator.geolocation.watchPosition(onPos, onPosErr, { enableHighAccuracy: true, maximumAge: 10000, timeout: 20000 }); }
function getFreshPos() {
  return new Promise(res => {
    if (!('geolocation' in navigator)) return res(pos);
    if (pos && pos.real && Date.now() - gpsAt < 15000) return res(pos);
    let done = false; const fin = () => { if (!done) { done = true; res(pos); } };
    setTimeout(fin, 9000);
    navigator.geolocation.getCurrentPosition(p => { onPos(p); fin(); }, e => { onPosErr(e); fin(); }, { enableHighAccuracy: true, timeout: 8000, maximumAge: 5000 });
  });
}

/* ================= Router ================= */
const TITLES = { product: 'Mahsulot', home: 'Bosh sahifa', clients: 'Do‘konlar', map: 'Xarita va marshrut', visit: 'Tashrif', orders: 'Zakazlar', catalog: 'Katalog', manager: 'Boshliq paneli', client: 'Do‘kon kartasi' };
let curView = 'home', curArg = null;
function route(soft) {
  if (!AUTH) return;
  const [v, arg] = (location.hash.slice(1) || (BOSS ? 'manager' : 'home')).split('/');
  const prev = curView;
  curView = TITLES[v] ? v : (BOSS ? 'manager' : 'home'); curArg = arg;
  if (BOSS && ['home', 'visit'].includes(curView)) curView = 'manager';
  if (curView === 'manager' && !isMgr()) { location.hash = '#home'; return; }
  $$('.view').forEach(x => x.classList.toggle('active', x.id === 'view-' + curView));
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.view === curView || (curView === 'client' && a.dataset.view === 'clients') || (curView === 'product' && a.dataset.view === 'catalog')));
  $('#viewTitle').textContent = LIGHT && curView === 'home' ? greet() + ', ' + (me().name || '').split(' ')[0] : TITLES[curView];
  document.body.dataset.view = curView;
  const y = window.scrollY;
  ({ product: renderProduct, home: renderHome, clients: renderClients, map: renderMap, visit: renderVisit, orders: renderOrders, catalog: renderCatalog, manager: renderManager, client: renderClient })[curView]();
  if (soft && prev === curView) window.scrollTo(0, y); else window.scrollTo(0, 0);
  updateActiveUI();
}

/* ================= Bosh sahifa ================= */
const greet = () => { const h = new Date().getHours(); return h < 11 ? 'Xayrli tong' : h < 17 ? 'Xayrli kun' : 'Xayrli kech'; };
const HOT_IDS = ['hp45', 'hp66', 'hp36', 'hp46', 'hp11', 'hp86', 'hp7', 'hp54'];
const UI_IMG = { hp45: 'img/ui/kran.webp', hp46: 'img/ui/ventil.webp', hp66: 'img/ui/brass2.webp', hp54: 'img/ui/brass.webp', hp36: 'img/ui/filtr.webp', hp11: 'img/ui/troynik.webp', hp7: 'img/ui/mufta.webp', hp86: 'img/ui/tank.webp' };
const HOME_CATS = [['Ommabop', 'bolt', ''], ['Quvurlar', 'pipe', 'труб'], ['Kranlar', 'valve', 'кран'], ['Fitinglar', 'drop', 'фитинг'], ['Sig‘imlar', 'tank', 'ёмкост']];
function hotProducts() {
  const cnt = {}; orders().forEach(o => o.items.forEach(i => cnt[i.pid] = (cnt[i.pid] || 0) + 1));
  const top = Object.entries(cnt).sort((a, b) => b[1] - a[1]).map(x => x[0]);
  return [...new Set([...top, ...HOT_IDS])].map(product).filter(Boolean).slice(0, 8);
}
function premiumHomeHTML() {
  const rids = routeIds(), done = rids.filter(visitedToday).length;
  const due = clients().filter(c => c.nextVisit && c.nextVisit <= new Date().setHours(23, 59, 59, 999) && !visitedToday(c.id));
  const plan = Math.max(rids.length, due.length);
  const near = pos ? clients().map(c => ({ c, d: distM(pos, c) })).sort((x, y) => x.d - y.d)[0] : null;
  const a = L0.active, r = L0.ready;
  const heroBtn = a ? '<a href="#visit" class="wbtn">Tashrifni ochish</a>' : r ? '<a href="#visit" class="wbtn">▶ Boshlash</a>' : '<button class="wbtn js-checkin">Shu yerdaman</button>';
  return `${DEMO ? `<div class="demo-note">🧪 Demo rejim — namunaviy do‘konlar, ma’lumot faqat shu telefonda saqlanadi. <button class="linkbtn" id="demoReset">Qaytadan boshlash</button></div>` : ''}
    <div class="lh-hero">
      <div class="lh-txt"><h2>${a ? 'Tashrif<br>davom etmoqda' : plan ? `Bugungi reja:<br>${plan} ta do‘kon` : 'Bugun yangi<br>do‘konlar'}</h2>
        <p>${a ? esc(client(a.clientId)?.name || '') : `${done} tasi bajarildi.${near ? ' Eng yaqini — ' + fmtDist(near.d) : ''}`}</p>${heroBtn}</div>
      <img src="img/ui/kran.webp" alt="">
    </div>
    <div class="lh-cats">${HOME_CATS.map(([t, icn, kw], i) => `<button class="lh-cat ${i === 0 ? 'on' : ''}" data-kw="${esc(kw)}"><span>${ic(icn)}</span>${t}</button>`).join('')}</div>
    <div class="lh-h"><b>Ko‘p so‘raladi</b><a href="#catalog">Hammasi</a></div>
    <div class="lh-row">${hotProducts().map(p => `<div class="lh-card" data-pp="${esc(p.id)}">
      <button class="lh-fav ${favs().includes(p.id) ? 'on' : ''}" data-fav="${esc(p.id)}" aria-label="Sevimli">${ic('heart')}</button>
      <div class="lh-img">${UI_IMG[p.id] ? `<img src="${UI_IMG[p.id]}" alt="">` : pImgHTML(p)}</div>
      <b>${esc(p.name)}</b><small>${esc(brandOf(p.brand).short)} · ${esc(p.cat.split(' ')[0])}</small>
      <div class="lh-pr"><span>${p.sku ? 'Kod ' + esc(p.sku) : unitFmt(p.unit)}</span><button class="lh-plus" data-add="${esc(p.id)}" aria-label="Tanlash">+</button></div></div>`).join('')}</div>`;
}
const favs = () => L0.favs || [];
function toggleFav(id) { L0.favs = favs().includes(id) ? favs().filter(x => x !== id) : [...favs(), id]; saveLocal(); return favs().includes(id); }
function quickAdd(id) {
  if (!L0.active) { location.hash = '#product/' + id; return toast('Zakazga qo‘shish uchun avval do‘konda “Boshlash” ni bosing'); }
  L0.active.items[id] = (L0.active.items[id] || 0) + 1; saveLocal(); saveDraft(); updateActiveUI();
  toast('Tanlandi: ' + (product(id)?.name || '') + ' · ' + qtyFmt(L0.active.items[id]));
}
function bindPremium(root) {
  $$('[data-pp]', root).forEach(c => c.onclick = e => { if (e.target.closest('[data-fav],[data-add]')) return; location.hash = '#product/' + c.dataset.pp; });
  $$('[data-fav]', root).forEach(b => b.onclick = () => b.classList.toggle('on', toggleFav(b.dataset.fav)));
  $$('[data-add]', root).forEach(b => b.onclick = () => quickAdd(b.dataset.add));
  $$('.lh-cat', root).forEach(b => b.onclick = () => { catKw = b.dataset.kw; catCat = ''; catQ = ''; location.hash = '#catalog'; });
  const dr = $('#demoReset', root); if (dr) dr.onclick = resetDemo;
}
/* Mahsulot sahifasi */
function renderProduct() {
  const el = $('#view-product'); const p = product(curArg);
  if (!p) { el.innerHTML = '<div class="empty">Mahsulot topilmadi</div>'; return; }
  const br = brandOf(p.brand);
  const sibs = products().filter(x => x.cat === p.cat && x.id !== p.id).slice(0, 8);
  const n = orders().reduce((s, o) => s + (o.items.some(i => i.pid === p.id) ? 1 : 0), 0);
  const inVisit = L0.active?.items[p.id] || 0;
  el.innerHTML = `
    <div class="pd-top"><button class="pd-ib" id="pdBack" aria-label="Orqaga">${ic('up', 'rot-l')}</button><button class="pd-ib ${favs().includes(p.id) ? 'on' : ''}" id="pdFav" aria-label="Sevimli">${ic('heart')}</button></div>
    <h1 class="pd-title">${esc(p.name)}</h1><div class="pd-sub">${esc(br.name)} · ${esc(p.cat)}</div>
    <div class="pd-stage"><div class="pd-dots"></div>${UI_IMG[p.id] ? `<img src="${UI_IMG[p.id]}" alt="">` : pImgHTML(p, 'pd-img')}
      <div class="pd-price"><small>${p.price ? 'Narx' : 'Kod'}</small><b>${p.price ? money(p.price) : esc(p.sku || '—')}</b></div></div>
    <div class="pd-panel">
      <div class="pd-rt"><b>Tavsif</b><span>${n ? `${n} ta zakazda` : 'Hali zakaz yo‘q'}</span></div>
      <p class="pd-desc">${esc(br.name)} — ${esc(p.cat.toLowerCase())}. O‘lchov birligi: ${unitFmt(p.unit)}.${p.sku ? ' Katalog kodi: ' + esc(p.sku) + '.' : ''} ${p.src ? `<a href="${esc(p.src)}" target="_blank" rel="noopener">Rasmiy sahifa</a>` : ''}</p>
      ${sibs.length ? `<div class="pd-lbl">Shu turdagi</div><div class="pd-vars">${sibs.map(x => `<button class="pd-var" data-pp="${esc(x.id)}" title="${esc(x.name)}">${UI_IMG[x.id] ? `<img src="${UI_IMG[x.id]}" alt="">` : pImgHTML(x)}</button>`).join('')}</div>` : ''}
      ${inVisit ? `<div class="pd-lbl">Bu tashrifda tanlangan: <b>${qtyFmt(inVisit)} ${unitFmt(p.unit)}</b></div>` : ''}
    </div>
    <div class="pd-buy"><div class="qty pd-q"><button id="pdMinus">−</button><input class="input" id="pdQty" type="number" min="1" inputmode="decimal" value="${inVisit || 1}"><button id="pdPlus">＋</button></div>
      <button class="btn btn-primary pd-cta" id="pdAdd">${ic('receipt')} ${L0.active ? (inVisit ? 'Yangilash' : 'Tanlash') : 'Tanlash'}</button></div>`;
  hydrateImgs(el); bindPremium(el);
  $('#pdBack').onclick = () => history.length > 1 ? history.back() : (location.hash = '#catalog');
  $('#pdFav').onclick = () => $('#pdFav').classList.toggle('on', toggleFav(p.id));
  const q = $('#pdQty');
  $('#pdMinus').onclick = () => q.value = Math.max(1, (+q.value || 1) - 1);
  $('#pdPlus').onclick = () => q.value = (+q.value || 0) + 1;
  $('#pdAdd').onclick = () => {
    if (!L0.active) return toast('Avval do‘konda “Shu yerdaman” → “Boshlash” ni bosing');
    L0.active.items[p.id] = Math.max(1, +q.value || 1); saveLocal(); saveDraft(); updateActiveUI();
    toast('“' + p.name + '” tanlandi · ' + qtyFmt(L0.active.items[p.id]) + ' ' + unitFmt(p.unit)); renderProduct();
  };
}
function renderHome() {
  setTimeout(() => $$('#view-home [data-due]').forEach(b => b.onclick = () => location.hash = '#client/' + b.dataset.due), 0);
  if (LIGHT) setTimeout(() => { bindPremium($('#view-home')); hydrateImgs($('#view-home')); }, 0);
  const tv = todayVisits(me().id);
  const myOrders = orders().filter(o => o._by === me().id);
  const newOrders = myOrders.filter(o => o.status === 'new');
  const todayOrd = myOrders.filter(o => isToday(o.date));
  const rids = routeIds(), done = rids.filter(visitedToday).length;
  const a = L0.active;
  $('#view-home').innerHTML = (LIGHT ? premiumHomeHTML() : '') + `
    <div class="grid g4">
      <div class="stat" data-go="visits"><span class="em">📍</span><div class="lbl">Bugungi tashriflar</div><div class="val">${tv.length}</div><div class="sub">Marshrut: ${done}/${rids.length}</div></div>
      <div class="stat" data-go="orders-today"><span class="em">🧾</span><div class="lbl">Bugungi zakazlar</div><div class="val">${todayOrd.length}</div><div class="sub">${todayOrd.reduce((s, o) => s + o.items.length, 0)} pozitsiya</div></div>
      <div class="stat" data-go="orders-new"><span class="em">📦</span><div class="lbl">Topshirilmagan</div><div class="val">${newOrders.length}</div><div class="sub">korxonaga olib borish</div></div>
      <div class="stat" data-go="clients"><span class="em">🏪</span><div class="lbl">Mijozlar bazasi</div><div class="val">${clients().length}</div><div class="sub">umumiy</div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card">
        ${a ? `<div class="card-h"><h3>Faol tashrif</h3><span class="badge b-bad">● Jonli</span></div>
          <div class="row"><div class="avatar">${esc(initials(client(a.clientId)?.name))}</div><div class="grow"><b>${esc(client(a.clientId)?.name)}</b><div class="small muted">${fmtTime(a.start)} dan beri · ${Object.keys(a.items || {}).length} mahsulot tanlangan</div></div><b class="js-timer" style="font-size:22px;color:var(--navy)">${fmtDur((Date.now() - a.start) / 1000)}</b></div>
          <a href="#visit" class="btn btn-primary btn-block" style="margin-top:14px">Tashrifni ochish</a>`
        : L0.ready ? `<div class="card-h"><h3>Tanlangan do‘kon</h3><span class="badge b-or">Boshlanmagan</span></div>
          <div class="row"><div class="avatar">${esc(initials(client(L0.ready.clientId)?.name))}</div><div class="grow"><b>${esc(client(L0.ready.clientId)?.name)}</b><div class="small muted">${esc(client(L0.ready.clientId)?.address || '')}</div></div></div>
          <a href="#visit" class="btn btn-ok btn-block" style="margin-top:14px">▶ Do‘konga o‘tish va boshlash</a>`
        : `<div class="card-h"><h3>Do‘konga keldingizmi?</h3></div>
          <p class="muted" style="margin-top:0">“Shu yerdaman” tugmasini bosing — GPS joylashuvingiz aniqlanadi, do‘konni tanlaysiz yoki yangi do‘kon qo‘shasiz va tashrif vaqti hisoblana boshlaydi.</p>
          <button class="btn btn-primary btn-block js-checkin">📍 Shu yerdaman</button>`}
        ${newOrders.length ? `<a href="#orders" class="btn btn-navy btn-block" style="margin-top:10px">📦 ${newOrders.length} ta zakazni korxonaga topshirish</a>` : ''}
      </div>
      <div class="card">
        ${(() => { const due = clients().filter(c => c.nextVisit && c.nextVisit <= new Date().setHours(23, 59, 59, 999) && !visitedToday(c.id)).sort((x, y) => x.nextVisit - y.nextVisit);
          return due.length ? `<div class="card-h"><h3>📅 Bugun borish kerak</h3><span class="badge b-or">${due.length}</span></div>
            <div class="list" style="margin-bottom:16px">${due.slice(0, 6).map(c => `<div class="pick" data-due="${esc(c.id)}"><div class="avatar" style="width:36px;height:36px">${esc(initials(c.name))}</div><div style="min-width:0"><b>${esc(c.name)}</b><div class="small muted">${isToday(c.nextVisit) ? 'bugun' : 'kechikkan: ' + fmtDate(c.nextVisit)}${pos ? ' · ' + fmtDist(distM(pos, c)) : ''}</div></div><span class="d">›</span></div>`).join('')}</div>` : ''; })()}
        <div class="card-h"><h3>Bugungi marshrut</h3><div class="row" style="gap:6px"><button class="btn btn-sm btn-primary js-plan-route">🧭 Tuzish</button><a href="#map" class="btn btn-sm btn-ghost">Xaritada</a></div></div>
        <div class="prog" style="margin-bottom:12px"><i style="width:${rids.length ? done / rids.length * 100 : 0}%"></i></div>
        ${rids.length ? `<ol class="route-list">${rids.map(id => { const c = client(id); if (!c) return ''; const d = visitedToday(id); return `<li class="${d ? 'done' : ''}"><div class="grow"><div class="rt">${esc(c.name)}</div><div class="small muted">${esc(c.address)}</div></div>${d ? '<span class="badge b-ok">Borildi</span>' : `<span class="small muted">${pos ? fmtDist(distM(pos, c)) : ''}</span>`}</li>`; }).join('')}</ol>`
          : '<div class="empty small">Marshrut bo‘sh. <b>🧭 Tuzish</b> ni bosing — bugun boradigan do‘konlarni belgilang, ilova eng qulay ketma-ketlikni tuzib beradi.</div>'}
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>Bugungi faoliyatim</h3></div>
      ${tv.length ? `<ul class="timeline">${tv.sort((x, y) => y.start - x.start).map(v => { const o = v.orderId && getDoc('order', v.orderId); return `<li><span class="tm">${fmtTime(v.start)}</span><div class="grow"><b>${esc(client(v.clientId)?.name || v.clientName)}</b> · ${fmtMin(v.durationSec)}<div class="small muted">${esc(v.result || '')}${o ? ' · 🧾 ' + o.items.length + ' pozitsiya' : ''}</div></div></li>`; }).join('')}</ul>`
        : `<div class="empty"><div class="big">🚶</div>Bugun hali tashrif yo‘q</div>`}
    </div>`;
}

/* ================= Mijozlar ================= */
let clientQ = '', clientF = 'all';
function renderClients() {
  const el = $('#view-clients');
  if (!el.dataset.init) {
    el.dataset.init = 1;
    el.innerHTML = `
      <div class="row" style="margin-bottom:12px">
        <div class="search grow" style="margin:0"><input class="input" id="cq" placeholder="Do‘kon, egasi, manzil yoki telefon…"></div>
        ${BOSS ? '' : '<button class="btn btn-ok js-plan-route">🧭 Marshrut tuzish</button><button class="btn btn-primary" id="addClientBtn">＋ GPS bilan qo‘shish</button>'}
        <button class="btn btn-navy" id="addClientMap">🗺️ Xaritadan belgilash</button>
        <button class="btn btn-ghost" id="addClientNoLoc">＋ Ma’lumot bilan (GPS keyin)</button>
      </div>
      <div class="chip-row" id="cf" style="margin-bottom:14px">
        ${[['all', 'Barchasi'], ['debt', 'Qarzdorlar'], ['near', 'Yaqinlar'], ['route', 'Bugungi marshrut'], ['mine', 'Men qo‘shganlar'], ['noloc', '📍 Joylashuvsiz']].map(([k, t]) => `<span class="chip ${k === clientF ? 'on' : ''}" data-f="${k}">${t}${k === 'noloc' ? ` <b id="nolocN"></b>` : ''}</span>`).join('')}
      </div>
      <div class="client-grid" id="clist"></div>`;
    $('#cq').addEventListener('input', e => { clientQ = e.target.value.toLowerCase(); drawClients(); });
    $('#cf').addEventListener('click', e => { const c = e.target.closest('.chip'); if (!c) return; clientF = c.dataset.f; $$('#cf .chip').forEach(x => x.classList.toggle('on', x === c)); drawClients(); });
    const acb = $('#addClientBtn'); if (acb) acb.onclick = async () => openNewClient(await getFreshPos());
    $('#addClientMap').onclick = () => openMapPicker(p => openNewClient(p), 'Yangi do‘kon joyini belgilang');
    $('#addClientNoLoc').onclick = () => openNewClient(null, false, true);
  }
  drawClients();
}
function drawClients() {
  let list = clients().filter(c => !clientQ || [c.name, c.owner, c.address, c.phone].join(' ').toLowerCase().includes(clientQ));
  if (clientF === 'debt') list = list.filter(c => c.debt > 0);
  if (clientF === 'route') list = list.filter(c => routeIds().includes(c.id));
  if (clientF === 'mine') list = list.filter(c => c._by === me().id);
  if (clientF === 'noloc') list = list.filter(c => !hasLoc(c));
  const nN = clients().filter(c => !hasLoc(c)).length; const nb = $('#nolocN'); if (nb) nb.textContent = nN ? '· ' + nN : '';
  list = list.map(c => ({ c, d: pos ? distM(pos, c) : null }));
  if (pos) list.sort((a, b) => a.d - b.d); else list.sort((a, b) => a.c.name.localeCompare(b.c.name));
  if (clientF === 'near') list = list.slice(0, 8);
  const ord = orders();
  $('#clist').innerHTML = list.length ? list.map(({ c, d }) => {
    const n = ord.filter(o => o.clientId === c.id).length;
    return `<div class="item" data-id="${esc(c.id)}"><div class="avatar">${esc(initials(c.name))}</div>
      <div style="min-width:0"><div class="t">${esc(c.name)}</div><div class="s">📍 ${esc(c.address || '—')}</div><div class="s">📞 ${esc(c.phone)} · ${n} zakaz</div>${hasLoc(c) ? '' : `<button class="btn btn-sm btn-ghost noloc-btn" data-cloc="${esc(c.id)}">📍 Joylashuv qo‘shish</button>`}</div>
      <div class="r">${c.debt > 0 ? `<span class="badge b-bad">${money(c.debt)}</span>` : ''}<div class="small muted" style="margin-top:6px">${fmtDist(d)}</div>${visitedToday(c.id) ? '<div class="small" style="color:var(--ok)">✓ bugun</div>' : ''}
        ${canDelClient(c) ? `<button class="icon-btn" data-cdel="${esc(c.id)}" title="O‘chirish" style="margin-top:6px">🗑️</button>` : ''}</div></div>`;
  }).join('') : `<div class="empty"><div class="big">🏪</div>${clients().length ? 'Mijoz topilmadi' : 'Hali mijoz yo‘q. Do‘konga borib “📍 Shu yerdaman” → “Shu joyga yangi do‘kon qo‘shish” orqali qo‘shing.'}</div>`;
  $$('#clist .item').forEach(i => i.onclick = e => { if (e.target.closest('[data-cdel],[data-cloc]')) return; location.hash = '#client/' + i.dataset.id; });
  $$('#clist [data-cloc]').forEach(b => b.onclick = () => addLocation(client(b.dataset.cloc)));
  $$('#clist [data-cdel]').forEach(b => b.onclick = () => deleteClient(client(b.dataset.cdel)));
}

/* ================= Mijoz kartasi ================= */
function renderClient() {
  const c = client(curArg); const el = $('#view-client');
  if (!c) { el.innerHTML = '<div class="empty">Mijoz topilmadi</div>'; return; }
  const ords = orders().filter(o => o.clientId === c.id).sort((a, b) => b.date - a.date);
  const vis = visits().filter(v => v.clientId === c.id).sort((a, b) => b.start - a.start);
  const inRoute = routeIds().includes(c.id);
  el.innerHTML = `
    <a href="#clients" class="btn btn-sm btn-ghost" style="margin-bottom:12px">← Mijozlar</a>
    <div class="visit-hero">
      <div class="shop">${esc(c.name)}</div>
      <div class="addr">👤 ${esc(c.owner || '—')} · 📞 <a href="tel:${esc(c.phone)}" style="color:#fff">${esc(c.phone)}</a></div>
      <div class="addr">📍 ${esc(c.address || '—')} ${pos && hasLoc(c) ? '· ' + fmtDist(distM(pos, c)) : ''}</div>
      ${hasLoc(c) ? '' : '<div class="noloc-warn">📍 Joylashuv hali kiritilmagan — GPS yoki xaritadan qo‘shing</div>'}
      <div class="addr small">Qo‘shgan: ${esc(userName(c._by))} · ${c.createdAt ? fmtDate(c.createdAt) : ''}</div>
      <div class="row">
        ${BOSS ? '' : `<button class="btn btn-primary js-visit-this" data-id="${esc(c.id)}">📍 Shu yerdaman</button>`}
        ${hasLoc(c) ? `<a class="btn btn-light" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${c.lat},${c.lng}">🧭 Yo‘l</a><button class="btn btn-ghost js-unloc" data-id="${esc(c.id)}" title="Belgilangan joyni o‘chirish">🗑️ Joyni o‘chirish</button>` : `<button class="btn btn-ok" id="addLocBtn">📍 Joylashuv qo‘shish</button>`}
        ${BOSS ? '' : `<button class="btn btn-light js-route-toggle" data-id="${esc(c.id)}">${inRoute ? '− Marshrutdan olish' : '＋ Marshrutga'}</button>`}
        <button class="btn btn-light" id="editClient">✏️ Tahrirlash</button>
      </div>
    </div>
    <div class="grid g3">
      <div class="stat"><span class="em">💳</span><div class="lbl">Qarzdorlik</div><div class="val" style="font-size:20px;color:${c.debt > 0 ? 'var(--bad)' : 'var(--ok)'}">${money(c.debt)}</div></div>
      <div class="stat"><span class="em">🧾</span><div class="lbl">Zakazlar</div><div class="val">${ords.length}</div><div class="sub">${ords[0] ? 'oxirgisi ' + fmtDate(ords[0].date) : ''}</div></div>
      <div class="stat"><span class="em">🚶</span><div class="lbl">Tashriflar</div><div class="val">${vis.length}</div><div class="sub">${vis[0] ? 'oxirgisi ' + fmtDate(vis[0].start) : ''}</div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><div class="card-h"><h3>Zakazlar tarixi</h3></div>
        ${draftOrders().filter(o => o.clientId === c.id).map(o => `<div class="debt-box warn">⏳ Hozir to‘ldirilmoqda (${esc(o.agentName || userName(o._by))}): ${o.items.length} pozitsiya</div>` + orderCardHTML(o, true)).join('')}
        ${ords.length ? ords.map(o => orderCardHTML(o, true)).join('') : '<div class="empty">Zakaz yo‘q</div>'}
        ${c.nextVisit ? `<div class="small muted" style="margin-top:8px">📅 Keyingi tashrif: <b style="color:#fff">${fmtDate(c.nextVisit)}</b></div>` : ''}
      </div>
      <div class="card"><div class="card-h"><h3>Tashriflar va izohlar</h3></div>
        ${vis.length ? `<ul class="timeline">${vis.map(v => `<li><span class="tm">${fmtDate(v.start).slice(0, 5)}</span><div class="grow"><b>${esc(v.result || 'Tashrif')}</b> · ${fmtMin(v.durationSec)} ${v.rating ? '· ' + '⭐'.repeat(v.rating) : ''}
          <div class="small muted">${esc(userName(v._by))}</div>
          ${v.note ? `<div class="small">💬 ${esc(v.note)}</div>` : ''}${v.complaint ? `<div class="small" style="color:var(--bad)">⚠️ ${esc(v.complaint)}</div>` : ''}
          ${(v.competitors || []).length || v.competitorNote ? `<div class="small muted">Raqobatchi: ${esc([...(v.competitors || []), v.competitorNote].filter(Boolean).join(', '))}</div>` : ''}
          <div class="media-${esc(v.id)} audio-list"></div></div></li>`).join('')}</ul>` : '<div class="empty">Tashrif yo‘q</div>'}
      </div>
    </div>`;
  $('#editClient').onclick = () => openEditClient(c);
  const alb = $('#addLocBtn'); if (alb) alb.onclick = () => addLocation(c);
  hydrateImgs(el);
  vis.forEach(async v => {
    const box = $('.media-' + CSS.escape(v.id)); if (!box) return;
    let h = '';
    for (const a of v.audios || []) h += `<div class="audio-item">🎙️<audio controls preload="none" src="${await mediaSrc(a.key)}"></audio></div>`;
    const ph = []; for (const k of v.photos || []) ph.push(`<a class="photo" href="${await mediaSrc(k)}" target="_blank" rel="noopener"><img src="${await mediaSrc(k)}" alt="" loading="lazy"></a>`);
    if (ph.length) h += `<div class="photo-list">${ph.join('')}</div>`;
    box.innerHTML = h;
  });
}
function openEditClient(c) {
  openSheet(`<h2>✏️ Mijoz ma’lumotlari</h2>
    <div class="field"><label>Do‘kon nomi</label><input class="input" id="ec_name" value="${esc(c.name)}"></div>
    <div class="field"><label>Egasi</label><input class="input" id="ec_owner" value="${esc(c.owner || '')}"></div>
    <div class="field"><label>Telefon</label><input class="input" id="ec_phone" type="tel" value="${esc(c.phone || '')}"></div>
    <div class="field"><label>Manzil</label><input class="input" id="ec_addr" value="${esc(c.address || '')}"></div>
    <div class="field"><label>Qarzdorlik (so‘m)</label><input class="input" id="ec_debt" type="number" inputmode="numeric" value="${c.debt || 0}"></div>
    <div class="row" style="margin-bottom:8px"><button class="btn btn-ghost grow" id="ec_here">📍 Hozirgi nuqtaga</button><button class="btn btn-ghost grow" id="ec_map">🗺️ Xaritadan</button></div>
    <div class="small muted" id="ec_at" style="margin-bottom:8px">Joylashuv: ${hasLoc(c) ? `${(+c.lat).toFixed(5)}, ${(+c.lng).toFixed(5)}` : 'kiritilmagan'}</div>
    <button class="btn btn-primary btn-block" id="ec_save">✅ Saqlash</button>
    ${canDelClient(c) ? '<button class="btn btn-ghost btn-block" id="ec_del" style="margin-top:8px;color:var(--bad)">🗑️ Do‘konni o‘chirish</button>' : ''}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  let at = { lat: c.lat, lng: c.lng };
  const setAt = p => { at = { lat: p.lat, lng: p.lng }; const el = $('#ec_at'); if (el) el.textContent = 'Yangi joylashuv: ' + p.lat.toFixed(5) + ', ' + p.lng.toFixed(5); };
  $('#ec_here').onclick = async () => { const p = await getFreshPos(); if (p?.real) setAt(p); else toast('GPS topilmadi'); };
  $('#ec_map').onclick = () => { const vals = ['name', 'owner', 'phone', 'addr', 'debt'].map(k => $('#ec_' + k).value);
    openMapPicker(p => { openEditClient(c); ['name', 'owner', 'phone', 'addr', 'debt'].forEach((k, i) => $('#ec_' + k).value = vals[i]); setAt(p); }, 'Do‘konning yangi joyini belgilang', hasLoc(at) ? at : null); };
  $('#ec_save').onclick = () => {
    const name = $('#ec_name').value.trim(); if (!name) return toast('Nomini kiriting');
    putDoc('client', c.id, { ...c, name, owner: $('#ec_owner').value.trim(), phone: $('#ec_phone').value.trim(), address: $('#ec_addr').value.trim(), debt: Math.max(0, +$('#ec_debt').value || 0), ...at });
    bump(); closeSheet(); route(true); toast('Saqlandi');
  };
  const d = $('#ec_del'); if (d) d.onclick = () => { closeSheet(); deleteClient(c, true); };
}

/* Avval ma'lumot bilan saqlangan do'konga keyin joylashuv qo'shish: hozirgi GPS yoki xarita */
function addLocation(c) {
  if (!c) return;
  const save = (p, how) => {
    const cur = client(c.id) || c;
    putDoc('client', c.id, { ...cur, lat: p.lat, lng: p.lng, address: cur.address || `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`, locAt: Date.now(), locBy: how });
    bump(); closeSheet(); toast('📍 Joylashuv saqlandi: ' + cur.name); route(true);
  };
  openSheet(`<h2>📍 Joylashuv qo‘shish</h2>
    <p style="margin:0 0 6px"><b>${esc(c.name)}</b></p><p class="small muted" style="margin-top:0">${esc(c.address || 'Manzil kiritilmagan')}</p>
    <div class="gps-box" id="alBox"><span class="big">📡</span><div>Do‘kon ichida yoki eshigi oldida turgan bo‘lsangiz — <b>hozirgi GPS nuqtani</b> saqlang.<div class="small muted">Uzoqda bo‘lsangiz — xaritadan belgilang.</div></div></div>
    <button class="btn btn-primary btn-block" id="alGps">🎯 Hozirgi GPS nuqtani saqlash</button>
    <button class="btn btn-navy btn-block" id="alMap" style="margin-top:8px">🗺️ Xaritadan belgilash</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  $('#alGps').onclick = async () => {
    const b = $('#alGps'); b.disabled = true; b.textContent = 'GPS aniqlanmoqda…';
    const p = await getFreshPos();
    if (!p || !p.real) { b.disabled = false; b.textContent = '🎯 Hozirgi GPS nuqtani saqlash'; return toast('GPS topilmadi — joylashuvga ruxsat bering yoki xaritadan belgilang'); }
    if (p.acc > 150 && !confirm(`GPS aniqligi past (±${Math.round(p.acc)} m). Baribir saqlansinmi?`)) { b.disabled = false; b.textContent = '🎯 Hozirgi GPS nuqtani saqlash'; return; }
    save(p, 'gps');
  };
  $('#alMap').onclick = () => openMapPicker(p => save(p, 'map'), c.name + ' — joyini belgilang');
}
/* Joylashuvsiz do'konlar ro'yxati: tanlangan nuqtani shu do'konga ulash */
function nolocListHTML(ll, limit = 50) {
  const list = clients().filter(c => !hasLoc(c)).sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  if (!list.length) return '';
  return `<div class="noloc-attach"><div class="small muted" style="margin:10px 0 6px">yoki joylashuvi kiritilmagan do‘konga ulang (${list.length}):</div>
    <div class="noloc-attach-list">${list.slice(0, limit).map(c => `<button class="na-item js-attach" data-id="${esc(c.id)}" data-lat="${ll.lat}" data-lng="${ll.lng}"><span><b>${esc(c.name)}</b><small>${esc(c.address || c.phone || '')}</small></span><i>📍 Ulash</i></button>`).join('')}</div></div>`;
}
function attachLocation(c, p) {
  if (!c || !p || !isFinite(p.lat) || !isFinite(p.lng)) return;
  openSheet(`<h2>📍 Joylashuvni ulash</h2><p><b>${esc(c.name)}</b><br><span class="small muted">${esc(c.address || '')}</span></p>
    <div class="gps-box"><span class="big">📌</span><div><b>${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}</b><div class="small muted">Shu nuqta do‘konning joylashuvi sifatida saqlanadi</div></div></div>
    <button class="btn btn-primary btn-block" id="atOk">✅ Ha, ulash</button><button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  $('#atOk').onclick = () => {
    const cur = client(c.id) || c;
    putDoc('client', c.id, { ...cur, lat: p.lat, lng: p.lng, address: cur.address || `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`, locAt: Date.now(), locBy: p.real ? 'gps' : 'map' });
    bump(); closeSheet(); toast('📍 Joylashuv ulandi: ' + cur.name); route(true);
  };
}
function removeLocation(c) {
  if (!c) return;
  openSheet(`<h2>🗑️ Belgilangan joyni o‘chirish</h2><p><b>${esc(c.name)}</b><br><span class="small muted">${esc(c.address || '')}</span></p>
    <div class="debt-box warn">Do‘kon va uning tashrif/zakazlari o‘chmaydi — faqat xaritadagi belgisi olib tashlanadi. Keyin yangi joylashuv qo‘shish mumkin.</div>
    <button class="btn btn-danger btn-block" id="ulOk">Ha, joyni o‘chirish</button><button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  $('#ulOk').onclick = () => {
    const cur = client(c.id) || c;
    const auto = `${(+cur.lat).toFixed(5)}, ${(+cur.lng).toFixed(5)}`;
    putDoc('client', c.id, { ...cur, lat: null, lng: null, address: cur.address === auto ? '' : cur.address, locAt: Date.now(), locBy: 'removed' });
    bump(); closeSheet(); toast('Belgilangan joy o‘chirildi: ' + cur.name); route(true);
  };
}
const canDelClient = c => c && (isMgr() || c._by === me().id);
function deleteClient(c, goBack) {
  if (!c) return;
  const n = orders().filter(o => o.clientId === c.id).length, v = visits().filter(x => x.clientId === c.id).length;
  openSheet(`<h2>🗑️ Do‘konni o‘chirish</h2><p><b>${esc(c.name)}</b><br><span class="small muted">${esc(c.address)}</span></p>
    ${n || v ? `<div class="debt-box warn">Bu do‘konda ${v} ta tashrif va ${n} ta zakaz bor. Ular tarixda saqlanib qoladi.</div>` : ''}
    <button class="btn btn-danger btn-block" id="cdelOk">Ha, o‘chirish</button><button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  $('#cdelOk').onclick = () => { putDoc('client', c.id, c, true); setRoute(routeIds().filter(x => x !== c.id)); closeSheet(); toast('Do‘kon o‘chirildi'); if (goBack) location.hash = '#clients'; else route(true); };
}
/* Xaritadan nuqta tanlash oynasi */
function openMapPicker(cb, title, start) {
  const s0 = start || pos || CENTER;
  openSheet(`<h2>🗺️ ${esc(title || 'Joyni belgilang')}</h2><p class="small muted" style="margin:0">Xaritani bosing yoki belgini suring. Qidiruv uchun xaritani kattalashtiring.</p>
    <div class="pick-map" id="pickMap"></div><div class="small" id="pickAt">${(+s0.lat).toFixed(5)}, ${(+s0.lng).toFixed(5)}</div>
    <div class="row" style="margin-top:10px"><button class="btn btn-ghost grow" id="pickMe">🎯 Mening joyim</button><button class="btn btn-primary grow" id="pickOk">✅ Shu nuqtani tanlash</button></div>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  if (typeof L === 'undefined') { $('#pickMap').innerHTML = '<div class="empty">Xarita yuklanmadi</div>'; return; }
  let at = { lat: +s0.lat, lng: +s0.lng };
  const pm = L.map('pickMap').setView([at.lat, at.lng], start ? 17 : 15); tiles(pm);
  clients().filter(hasLoc).forEach(c => L.circleMarker([c.lat, c.lng], { radius: 5, color: '#5fb0ff', weight: 1, fillOpacity: .7 }).addTo(pm).bindTooltip(c.name));
  const mk = L.marker([at.lat, at.lng], { draggable: true, icon: pinIcon('#1951fc', '＋') }).addTo(pm);
  const set = ll => { at = { lat: ll.lat, lng: ll.lng }; mk.setLatLng(ll); $('#pickAt').textContent = at.lat.toFixed(5) + ', ' + at.lng.toFixed(5); };
  pm.on('click', e => set(e.latlng)); mk.on('dragend', () => set(mk.getLatLng()));
  $('#pickMe').onclick = async () => { const p = await getFreshPos(); if (p) { set({ lat: p.lat, lng: p.lng }); pm.setView([p.lat, p.lng], 17); } };
  $('#pickOk').onclick = () => { MAPS.delete(pm); pm.remove(); cb({ ...at, real: false, picked: true }); };
  setTimeout(() => pm.invalidateSize(), 120);
}

/* ================= Xarita ================= */
let map, layer, meMarker, mgrMap;
function pinIcon(color, label) { return L.divIcon({ className: '', html: `<div class="pin" style="background:${color}"><span>${label}</span></div>`, iconSize: [30, 30], iconAnchor: [15, 30], popupAnchor: [0, -28] }); }
/* Xarita plitkalari: boshliq kiritgan API kalit bo'yicha; kalit yo'q bo'lsa — OpenStreetMap (qorong'i filtr bilan) */
const MAP_PROVIDERS = {
  osm: { name: 'OpenStreetMap (bepul, kalitsiz)', url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', opt: { subdomains: 'abc', attribution: '© OpenStreetMap' }, dim: true },
  maptiler: { name: 'MapTiler (qorong‘i)', url: 'https://api.maptiler.com/maps/streets-v2-dark/256/{z}/{x}/{y}.png?key={k}', opt: { attribution: '© MapTiler © OpenStreetMap' }, help: 'cloud.maptiler.com → Account → API keys' },
  stadia: { name: 'Stadia Maps (Alidade Dark)', url: 'https://tiles.stadiamaps.com/tiles/alidade_smooth_dark/{z}/{x}/{y}{r}.png?api_key={k}', opt: { attribution: '© Stadia Maps © OpenMapTiles © OpenStreetMap' }, help: 'client.stadiamaps.com → API keys' },
  mapbox: { name: 'Mapbox (Dark)', url: 'https://api.mapbox.com/styles/v1/mapbox/dark-v11/tiles/256/{z}/{x}/{y}@2x?access_token={k}', opt: { attribution: '© Mapbox © OpenStreetMap' }, help: 'account.mapbox.com → Access tokens (pk. bilan boshlanadi)' },
  carto: { name: 'CARTO (Dark Matter)', url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png?api_key={k}', opt: { subdomains: 'abcd', attribution: '© OpenStreetMap © CARTO' }, help: 'carto.com/basemaps/apikey' },
};
const mapCfg = () => { const c = C.settings?.map; return c && MAP_PROVIDERS[c.provider] && (c.provider === 'osm' || c.key) ? c : { provider: 'osm', key: '' }; };
const tileURL = (cfg, z = 12, x = 2701, y = 1529) => MAP_PROVIDERS[cfg.provider].url.replace('{k}', encodeURIComponent(cfg.key || '')).replace('{s}', 'a').replace('{r}', '').replace('{z}', z).replace('{x}', x).replace('{y}', y);
const MAPS = new Set();
// Xarita ko'rinishi (har telefonda o'zi saqlanadi): qorong'i | yorug' | sputnik
const MAP_MODES = [['dark', '🌙', 'Qorong‘i'], ['light', '☀️', 'Yorug‘'], ['sat', '🛰️', 'Sputnik']];
let mapMode = LS.get('elchi-mapmode', 'dark');
function tiles(m) {
  const cfg = mapCfg(), p = MAP_PROVIDERS[cfg.provider];
  if (m._elTiles) m.removeLayer(m._elTiles);
  if (m._elLabels) { m.removeLayer(m._elLabels); m._elLabels = null; }
  if (mapMode === 'sat') {
    m._elTiles = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, maxNativeZoom: 18 }).addTo(m);
    m._elLabels = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, maxNativeZoom: 18 }).addTo(m);
  } else if (mapMode === 'light') {
    m._elTiles = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, subdomains: 'abc' }).addTo(m);
  } else m._elTiles = L.tileLayer(p.url.replace('{k}', encodeURIComponent(cfg.key || '')), { maxZoom: 19, ...p.opt }).addTo(m);
  m.getContainer().classList.toggle('map-dim', mapMode === 'dark' && !!p.dim);
  if (m.attributionControl) { m.removeControl(m.attributionControl); m.attributionControl = null; }   // pastdagi bayroq va yozuv
  if (!m._elModeCtl) {
    const Ctl = L.Control.extend({ onAdd() {
      const box = L.DomUtil.create('div', 'map-modes'); L.DomEvent.disableClickPropagation(box);
      box.innerHTML = MAP_MODES.map(([k, e, t]) => `<button data-mm="${k}" title="${t}" class="${k === mapMode ? 'on' : ''}">${e}</button>`).join('');
      box.onclick = ev => { const b = ev.target.closest('[data-mm]'); if (!b) return; mapMode = b.dataset.mm; LS.set('elchi-mapmode', mapMode); refreshTiles(); };
      return box; } });
    m._elModeCtl = new Ctl({ position: 'topleft' }).addTo(m);
  } else $$('.map-modes [data-mm]', m.getContainer()).forEach(b => b.classList.toggle('on', b.dataset.mm === mapMode));
  MAPS.add(m); m.on('unload', () => MAPS.delete(m));
}
function refreshTiles() { if (typeof L !== 'undefined') MAPS.forEach(m => { try { tiles(m); } catch { MAPS.delete(m); } }); }
function openMapSettings() {
  const cur = mapCfg();
  openSheet(`<h2>🗺️ Xarita API kaliti</h2>
    <p class="small muted" style="margin-top:0">Haqiqiy, tiniq qorong‘i xarita uchun provayderni tanlang va API kalitni kiriting. Kalit serverda saqlanadi va barcha agentlarda avtomatik ishlaydi.</p>
    <div class="field"><label>Provayder</label><select class="input" id="msProv">${Object.entries(MAP_PROVIDERS).map(([k, v]) => `<option value="${k}" ${k === cur.provider ? 'selected' : ''}>${esc(v.name)}</option>`).join('')}</select></div>
    <div class="field" id="msKeyBox"><label>API kalit</label><input class="input" id="msKey" autocomplete="off" spellcheck="false" value="${esc(cur.key || '')}" placeholder="Kalitni shu yerga joylang"><div class="small muted" id="msHelp" style="margin-top:4px"></div></div>
    <div class="pick-map" id="msPrev" style="height:200px"></div>
    <div class="small" id="msTest" style="margin:8px 0"></div>
    <div class="row"><button class="btn btn-ghost grow" id="msTry">🎯 Sinab ko‘rish</button><button class="btn btn-primary grow" id="msSave">✅ Saqlash</button></div>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Yopish</button>`);
  let pm = null;
  const val = () => ({ provider: $('#msProv').value, key: $('#msKey').value.trim() });
  const upd = () => { const p = MAP_PROVIDERS[$('#msProv').value]; $('#msKeyBox').classList.toggle('hidden', $('#msProv').value === 'osm'); $('#msHelp').textContent = p.help ? 'Kalitni olish: ' + p.help : ''; };
  const test = () => {
    const cfg = val(); if (cfg.provider !== 'osm' && !cfg.key) return toast('Kalitni kiriting');
    $('#msTest').innerHTML = '⏳ Tekshirilmoqda…';
    const img = new Image();
    img.onload = () => { $('#msTest').innerHTML = '<span style="color:var(--ok)">✅ Kalit ishlayapti</span>'; };
    img.onerror = () => { $('#msTest').innerHTML = '<span style="color:var(--bad)">⚠️ Plitka yuklanmadi — kalit yoki provayder noto‘g‘ri, yoki kalitga shu sayt manzili ruxsat etilmagan</span>'; };
    img.src = tileURL(cfg);
    if (typeof L !== 'undefined') {
      const p = MAP_PROVIDERS[cfg.provider];
      if (!pm) pm = L.map('msPrev', { zoomControl: false, attributionControl: false }).setView([(pos || CENTER).lat, (pos || CENTER).lng], 13);
      if (pm._t) pm.removeLayer(pm._t);
      pm._t = L.tileLayer(p.url.replace('{k}', encodeURIComponent(cfg.key || '')), { maxZoom: 19, ...p.opt }).addTo(pm);
      pm.getContainer().classList.toggle('map-dim', !!p.dim); setTimeout(() => pm.invalidateSize(), 100);
    }
  };
  $('#msProv').onchange = () => { upd(); if ($('#msProv').value === 'osm' || $('#msKey').value.trim()) test(); else $('#msTest').textContent = ''; };
  $('#msTry').onclick = test;
  $('#msSave').onclick = async () => {
    const cfg = val(); if (cfg.provider !== 'osm' && !cfg.key) return toast('Kalitni kiriting');
    try { await api('/api/settings', { method: 'PUT', json: cfg }); C.settings = { ...(C.settings || {}), map: { ...cfg } }; saveCache(); refreshTiles(); pm?.remove(); closeSheet(); toast('Xarita sozlamasi saqlandi'); }
    catch (e) { toast(e.message); }
  };
  upd(); setTimeout(test, 150);
}
function updateMeMarker() {
  if (!map || !pos) return;
  const ic = L.divIcon({ className: '', html: '<div class="me-dot"></div>', iconSize: [18, 18], iconAnchor: [9, 9] });
  if (!meMarker) meMarker = L.marker([pos.lat, pos.lng], { icon: ic, zIndexOffset: 1000 }).addTo(map).bindPopup('<b>Siz shu yerdasiz</b>');
  else meMarker.setLatLng([pos.lat, pos.lng]);
}
function renderMap() {
  if (typeof L === 'undefined') { $('#map').innerHTML = '<div class="empty">Xarita yuklanmadi</div>'; renderRouteSide(); return; }
  if (!map) {
    const p = pos || CENTER;
    L.Popup.mergeOptions({ autoPanPaddingTopLeft: L.point(58, 62), autoPanPaddingBottomRight: L.point(10, 54) });   // chap/yuqori tugmalar ostida qolmasin
    map = L.map('map').setView([p.lat, p.lng], 12);
    tiles(map); layer = L.layerGroup().addTo(map);
    const LocCtl = L.Control.extend({ onAdd() { const b = L.DomUtil.create('button', 'btn btn-light btn-sm'); b.innerHTML = '🎯 Men'; b.style.boxShadow = 'var(--shadow)'; b.onclick = e => { e.stopPropagation(); if (pos) map.setView([pos.lat, pos.lng], 16); }; return b; } });
    new LocCtl({ position: 'topright' }).addTo(map);
    map.on('click', e => {
      const ll = e.latlng;
      L.popup({ maxWidth: Math.min(290, innerWidth - 110) }).setLatLng(ll).setContent(`<b>Shu yerga do‘kon qo‘shasizmi?</b><br><span class="small">${ll.lat.toFixed(5)}, ${ll.lng.toFixed(5)}</span><div style="margin-top:8px"><button class="btn btn-sm btn-primary" id="mapAddHere">＋ Yangi do‘kon qo‘shish</button></div>${nolocListHTML(ll)}`).openOn(map);
      setTimeout(() => { const b = document.getElementById('mapAddHere'); if (b) b.onclick = () => { map.closePopup(); openNewClient({ lat: ll.lat, lng: ll.lng, real: false, picked: true }); }; }, 0);
    });
  }
  layer.clearLayers();
  const rids = routeIds(), routeLine = [];
  clients().forEach(c => {
    const ri = rids.indexOf(c.id), done = visitedToday(c.id);
    const color = done ? '#22c55e' : ri >= 0 ? '#3781fc' : '#4b5d86';
    if (!hasLoc(c)) return;
    const m = L.marker([c.lat, c.lng], { icon: pinIcon(color, done ? '✓' : ri >= 0 ? ri + 1 : '•') }).addTo(layer);
    m.bindPopup(`<b>${esc(c.name)}</b><br>${esc(c.address)}<br>📞 ${esc(c.phone)}${c.debt > 0 ? `<br>Qarz: <b style="color:var(--bad)">${money(c.debt)}</b>` : ''}${pos ? '<br>Masofa: ' + fmtDist(distM(pos, c)) : ''}
      <div style="display:flex;gap:6px;margin-top:8px">${BOSS ? '' : `<button class="btn btn-sm btn-primary js-visit-this" data-id="${esc(c.id)}">📍 Shu yerdaman</button>`}<a class="btn btn-sm btn-ghost" href="#client/${esc(c.id)}">Karta</a></div>
      <button class="btn btn-sm btn-ghost js-unloc map-unloc" data-id="${esc(c.id)}">🗑️ Belgilangan joyni o‘chirish</button>`);
    if (ri >= 0) routeLine[ri] = [c.lat, c.lng];
  });
  const pts = routeLine.filter(Boolean); if (pos) pts.unshift([pos.lat, pos.lng]);
  if (pts.length > 1) L.polyline(pts, { color: '#5fb0ff', weight: 4, opacity: .8, dashArray: '8 8' }).addTo(layer);
  updateMeMarker(); setTimeout(() => map.invalidateSize(), 60);
  renderRouteSide();
}
/* ================= Marshrut tuzish: agent do'konlarni belgilaydi, ilova turgan joyidan eng qulay ketma-ketlikni tuzadi ================= */
let rpSel = null, rpQ = '';
const rpDue = c => c.nextVisit && c.nextVisit <= new Date().setHours(23, 59, 59, 999) && !visitedToday(c.id);
async function openRoutePlanner() {
  if (BOSS) return;
  if (!rpSel) rpSel = new Set(routeIds().filter(id => !visitedToday(id) && hasLoc(client(id))));
  rpQ = '';
  openSheet(`<h2>🧭 Marshrut tuzish</h2>
    <p class="small muted" style="margin-top:0">Bugun boradigan do‘konlarni belgilang (nechta bo‘lsa ham). Ilova <b style="color:#fff">turgan joyingizdan</b> boshlab eng yaqin va qulay ketma-ketlikni tuzib beradi.</p>
    <div class="gps-box" id="rpGps"><span class="big">📡</span><div>Joylashuvingiz aniqlanmoqda…</div></div>
    <div class="chip-row" style="margin:10px 0">
      <span class="chip" id="rpDue">📅 Bugun borish kerak</span><span class="chip" id="rpNear5">📍 Eng yaqin 5 ta</span><span class="chip" id="rpNear10">Eng yaqin 10 ta</span><span class="chip" id="rpClear">✕ Tozalash</span></div>
    <div class="search" style="margin:0 0 8px"><input class="input" id="rpQ" placeholder="Do‘kon nomi yoki manzil…"></div>
    <div class="rp-list" id="rpList"></div>
    <div class="rp-foot"><span id="rpCnt"></span><button class="btn btn-primary" id="rpGo">🧭 Marshrut tuzish</button></div>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  let start = pos && pos.real ? pos : null;
  const draw = () => {
    const box = $('#rpList'); if (!box) return;
    const all = clients().map(c => ({ c, d: start ? distM(start, c) : Infinity })).sort((a, b) => (hasLoc(a.c) ? 0 : 1) - (hasLoc(b.c) ? 0 : 1) || (rpSel.has(b.c.id) - rpSel.has(a.c.id)) || a.d - b.d || (a.c.name || '').localeCompare(b.c.name || ''));
    const list = rpQ ? all.filter(x => ((x.c.name || '') + ' ' + (x.c.address || '') + ' ' + (x.c.owner || '')).toLowerCase().includes(rpQ)) : all;
    box.innerHTML = list.slice(0, 300).map(({ c, d }) => { const ok = hasLoc(c), on = rpSel.has(c.id), vis = visitedToday(c.id);
      return `<label class="rp-item ${on ? 'on' : ''} ${ok ? '' : 'off'}"><input type="checkbox" data-rp="${esc(c.id)}" ${on ? 'checked' : ''} ${ok ? '' : 'disabled'}>
        <span class="grow" style="min-width:0"><b>${esc(c.name)}</b><small>${ok ? esc(c.address || '') : '📍 joylashuvi yo‘q — marshrutga qo‘shib bo‘lmaydi'}</small></span>
        <span class="rp-meta">${vis ? '<i class="ok">✓ borildi</i>' : rpDue(c) ? '<i class="due">bugun</i>' : ''}${ok && isFinite(d) ? `<b>${fmtDist(d)}</b>` : ''}</span></label>`; }).join('') || '<div class="empty small">Do‘kon topilmadi</div>';
    $$('#rpList [data-rp]').forEach(i => i.onchange = () => { i.checked ? rpSel.add(i.dataset.rp) : rpSel.delete(i.dataset.rp); i.closest('.rp-item').classList.toggle('on', i.checked); cnt(); });
    cnt();
  };
  const cnt = () => { const n = [...rpSel].filter(id => hasLoc(client(id))).length; $('#rpCnt').innerHTML = `Tanlandi: <b>${n}</b> ta`; $('#rpGo').disabled = !n; };
  const nearest = n => { if (!start) return toast('GPS hali aniqlanmadi'); clients().filter(c => hasLoc(c) && !visitedToday(c.id)).sort((a, b) => distM(start, a) - distM(start, b)).slice(0, n).forEach(c => rpSel.add(c.id)); draw(); };
  $('#rpDue').onclick = () => { const due = clients().filter(c => rpDue(c) && hasLoc(c)); if (!due.length) return toast('Bugun borish kerak bo‘lgan do‘kon yo‘q'); due.forEach(c => rpSel.add(c.id)); draw(); };
  $('#rpNear5').onclick = () => nearest(5);
  $('#rpNear10').onclick = () => nearest(10);
  $('#rpClear').onclick = () => { rpSel.clear(); draw(); };
  $('#rpQ').oninput = e => { rpQ = e.target.value.toLowerCase(); draw(); };
  $('#rpGo').onclick = () => {
    const ids = [...rpSel].filter(id => hasLoc(client(id)));
    if (!ids.length) return toast('Kamida bitta do‘konni belgilang');
    buildRoute(ids, start);
  };
  draw();
  const p = await getFreshPos();
  if (!$('#rpGps')) return;
  if (p && p.real) { start = p; $('#rpGps').innerHTML = `<span class="big">🛰️</span><div><b>Turgan joyingizdan boshlanadi</b><div class="small muted">±${Math.round(p.acc || 0)} m · ${fmtTime(Date.now())}</div></div>`; draw(); }
  else $('#rpGps').innerHTML = '<span class="big">⚠️</span><div><b>GPS topilmadi</b><div class="small muted">Joylashuvga ruxsat bering. GPS bo‘lmasa marshrut birinchi tanlangan do‘kondan boshlanadi.</div></div>';
}
// Yo'l masofasi/vaqti: OSRM (haqiqiy yo'llar bo'yicha), bo'lmasa to'g'ri chiziq ×1.3
async function routeMatrix(pts) {
  const n = pts.length;
  if (n <= 60 && navigator.onLine !== false) {
    try {
      const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), 6000);
      const r = await fetch(`https://router.project-osrm.org/table/v1/driving/${pts.map(p => (+p.lng).toFixed(6) + ',' + (+p.lat).toFixed(6)).join(';')}?annotations=duration,distance`, { signal: ctl.signal });
      clearTimeout(tm);
      const j = await r.json();
      if (j.code === 'Ok' && j.durations && j.distances) {
        const ok = j.durations.every(row => row.every(v => v != null));
        if (ok) return { dur: j.durations, dist: j.distances, road: true };
      }
    } catch (e) {}
  }
  const dist = pts.map(a => pts.map(b => distM(a, b) * 1.3));
  return { dist, dur: dist.map(row => row.map(m => m / 1000 / 25 * 3600)), road: false };   // shaharda ~25 km/soat
}
// Ochiq yo'l (qaytmasdan): 0-nuqtadan boshlab hammasini aylanib chiqish. 8 tagacha — aniq eng qisqa; ko'p bo'lsa — yaqin qo'shni + 2-opt + or-opt
function solveRoute(M, fixedStart) {
  const n = M.length, cost = path => path.reduce((s, v, i) => i ? s + M[path[i - 1]][v] : s, 0);
  const nodes = [...Array(n).keys()].slice(fixedStart ? 1 : 0);
  if (!nodes.length) return [];
  let best = null, bestC = Infinity;
  if (nodes.length <= 8) {
    const perm = (arr, pre) => {
      if (!arr.length) { const path = fixedStart ? [0, ...pre] : pre; const c = cost(path); if (c < bestC) { bestC = c; best = path; } return; }
      for (let i = 0; i < arr.length; i++) perm([...arr.slice(0, i), ...arr.slice(i + 1)], [...pre, arr[i]]);
    };
    perm(nodes, []);
    return fixedStart ? best.slice(1) : best;
  }
  const starts = fixedStart ? [0] : nodes;
  for (const s0 of starts) {
    let path = [s0], left = new Set(nodes.filter(x => x !== s0));
    while (left.size) { const last = path.at(-1); let nx = null, nd = Infinity; for (const v of left) if (M[last][v] < nd) { nd = M[last][v]; nx = v; } path.push(nx); left.delete(nx); }
    let improved = true, guard = 0;
    while (improved && guard++ < 200) {
      improved = false;
      for (let i = 1; i < path.length - 1; i++) for (let k = i + 1; k < path.length; k++) {           // 2-opt (oxiri ochiq)
        const cand = [...path.slice(0, i), ...path.slice(i, k + 1).reverse(), ...path.slice(k + 1)];
        if (cost(cand) + 1e-6 < cost(path)) { path = cand; improved = true; }
      }
      for (let i = 1; i < path.length; i++) for (let j = 1; j <= path.length; j++) {                // or-opt: bitta nuqtani boshqa joyga
        if (j === i || j === i + 1) continue;
        const v = path[i], rest = [...path.slice(0, i), ...path.slice(i + 1)], at = j > i ? j - 1 : j;
        const cand = [...rest.slice(0, at), v, ...rest.slice(at)];
        if (cost(cand) + 1e-6 < cost(path)) { path = cand; improved = true; }
      }
    }
    const c = cost(path); if (c < bestC) { bestC = c; best = path; }
  }
  return fixedStart ? best.slice(1) : best;
}
const fmtKm = m => m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km';
const fmtMinR = s => { const m = Math.max(1, Math.round(s / 60)); return m < 60 ? m + ' daq' : Math.floor(m / 60) + ' soat ' + (m % 60) + ' daq'; };
async function buildRoute(ids, start) {
  openSheet(`<h2>🧭 Marshrut tuzilmoqda…</h2><div class="gps-box"><span class="big">⏳</span><div>${ids.length} ta do‘kon uchun eng qulay ketma-ketlik hisoblanmoqda<div class="small muted">Yo‘llar bo‘yicha masofa va vaqt olinmoqda</div></div></div>`);
  const shops = ids.map(client).filter(hasLoc);
  const pts = start ? [start, ...shops] : shops;
  const mx = await routeMatrix(pts);
  const order = solveRoute(mx.dur, !!start).map(i => shops[start ? i - 1 : i]);
  const idx = c => pts.indexOf(c);
  let prev = start ? 0 : idx(order[0]), totD = 0, totT = 0;
  const legs = order.map((c, i) => { const j = idx(c); const d = start || i ? mx.dist[prev][j] : 0, t = start || i ? mx.dur[prev][j] : 0; prev = j; totD += d; totT += t; return { c, d, t }; });
  const stay = 15 * 60 * order.length;
  const gUrl = part => { const o = part[0], wp = part.slice(1, -1), d = part.at(-1);
    return `https://www.google.com/maps/dir/?api=1&travelmode=driving${o ? `&origin=${o.lat},${o.lng}` : ''}&destination=${d.lat},${d.lng}${wp.length ? '&waypoints=' + wp.map(p => p.lat + ',' + p.lng).join('%7C') : ''}`; };
  const all = [start, ...order].filter(Boolean), parts = [];
  for (let i = 0; i < all.length - 1; i += 9) parts.push(all.slice(i, i + 10));
  openSheet(`<h2>🧭 Tayyor marshrut</h2>
    <div class="rp-sum"><div><b>${order.length}</b><span>do‘kon</span></div><div><b>${fmtKm(totD)}</b><span>${mx.road ? 'yo‘l bo‘yicha' : 'taxminan'}</span></div><div><b>${fmtMinR(totT)}</b><span>yo‘lda</span></div><div><b>${fmtMinR(totT + stay)}</b><span>tashriflar bilan*</span></div></div>
    <ol class="rp-route">
      ${start ? '<li class="st"><span class="n">📍</span><div class="grow"><b>Siz turgan joy</b><div class="small muted">Boshlanish nuqtasi</div></div></li>' : ''}
      ${legs.map(({ c, d, t }, i) => `<li><span class="n">${i + 1}</span><div class="grow" style="min-width:0"><b>${esc(c.name)}</b><div class="small muted">${esc(c.address || '')}</div></div>
        <div class="rp-leg">${start || i ? `<b>${fmtKm(d)}</b><span>${fmtMinR(t)}</span>` : '<span>boshlanish</span>'}</div>
        <a class="icon-btn" target="_blank" rel="noopener" title="Yo‘l" href="https://www.google.com/maps/dir/?api=1&destination=${c.lat},${c.lng}&travelmode=driving">🧭</a></li>`).join('')}
    </ol>
    <p class="small muted" style="margin:6px 0 10px">${mx.road ? 'Masofa va vaqt haqiqiy yo‘llar bo‘yicha hisoblandi.' : 'Internet/yo‘l xizmati javob bermadi — masofa to‘g‘ri chiziq bo‘yicha taxminiy.'} *Har bir do‘konda ~15 daqiqa hisobida.</p>
    <button class="btn btn-primary btn-block" id="rpSave">✅ Bugungi marshrut sifatida saqlash</button>
    <div class="row" style="margin-top:8px">${parts.map((pt, i) => `<a class="btn btn-navy grow" target="_blank" rel="noopener" href="${gUrl(pt)}">🗺️ Google Maps${parts.length > 1 ? ' · ' + (i + 1) + '-qism' : ''}</a>`).join('')}</div>
    <div class="row" style="margin-top:8px"><button class="btn btn-ghost grow" id="rpEdit">✏️ Do‘konlarni o‘zgartirish</button><button class="btn btn-ghost grow" data-close>Yopish</button></div>`);
  $('#rpSave').onclick = () => {
    const done = routeIds().filter(visitedToday);
    setRoute([...done, ...order.map(c => c.id).filter(id => !done.includes(id))]);
    bump(); closeSheet(); toast(`Marshrut saqlandi: ${order.length} ta do‘kon`);
    location.hash = '#map'; route(true);
  };
  $('#rpEdit').onclick = () => openRoutePlanner();
}
function renderRouteSide() {
  const rids = routeIds();
  $('#routeList').innerHTML = rids.map((id, i) => { const c = client(id); if (!c) return ''; const d = visitedToday(id);
    return `<li class="${d ? 'done' : ''}"><div class="grow" style="cursor:pointer" data-fly="${esc(id)}"><div class="rt">${esc(c.name)}</div><div class="small muted">${esc(c.address)}</div></div>
      <button class="icon-btn" data-up="${i}" title="Yuqoriga">↑</button><button class="icon-btn" data-rm="${esc(id)}" title="Olib tashlash">✕</button></li>`; }).join('') || '<div class="empty small">Marshrut bo‘sh. Do‘kon kartasidan qo‘shing.</div>';
  renderNear();
}
function renderNear() {
  const el = $('#nearList'); if (!el) return;
  if (!pos) { el.innerHTML = '<li class="muted">GPS aniqlanmoqda…</li>'; return; }
  const nl = clients().filter(c => !hasLoc(c)).length;
  el.innerHTML = clients().filter(hasLoc).map(c => ({ c, d: distM(pos, c) })).sort((a, b) => a.d - b.d).slice(0, 6)
    .map(({ c, d }) => `<li data-fly="${esc(c.id)}"><span>${visitedToday(c.id) ? '✅' : '🏪'} ${esc(c.name)}</span><b>${fmtDist(d)}</b></li>`).join('') || '<li class="muted">Mijoz yo‘q</li>';
  if (nl) el.insertAdjacentHTML('beforeend', `<li class="noloc-li" id="nolocLink"><span>📍 ${nl} ta do‘konning joylashuvi yo‘q</span><b>Qo‘shish ›</b></li>`);
  const lk = $('#nolocLink'); if (lk) lk.onclick = () => { clientF = 'noloc'; const cv = $('#view-clients'); if (cv) delete cv.dataset.init; location.hash = '#clients'; };
}
async function optimizeRoute() {
  const left = routeIds().filter(id => !visitedToday(id) && hasLoc(client(id)));
  if (!left.length) return toast('Marshrutda borilmagan do‘kon yo‘q');
  const p = pos && pos.real ? pos : await getFreshPos();
  return buildRoute(left, p && p.real ? p : null);
}
function optimizeRouteOld() {
  if (!pos) return toast('GPS kerak');
  let cur = pos; const rids = routeIds(); const left = rids.filter(id => !visitedToday(id)).map(client).filter(Boolean); const out = [];
  while (left.length) { left.sort((a, b) => distM(cur, a) - distM(cur, b)); cur = left.shift(); out.push(cur.id); }
  setRoute([...rids.filter(visitedToday), ...out]); renderMap(); toast('Marshrut eng yaqin tartibda tuzildi');
}

/* ================= Shu yerdaman ================= */
/* «Orqaga» tugmasi (telefon): avval ochiq oyna/rasm yopiladi, keyin oldingi sahifa; ilovadan birdaniga chiqib ketmaydi */
let popSkip = 0, navWhilePop = null, popFrom = '';   // oyna yopilayotganda boshqa sahifaga o'tilsa — orqaga qaytish uni bekor qilmasin
const ovPush = name => { if (history.state?.ov !== name) history.pushState({ ov: name }, ''); };
const ovPop = name => { if (history.state?.ov === name) { popSkip++; popFrom = location.hash; history.back(); } };
function openSheet(html) { $('#sheetBody').innerHTML = html; $('#sheet').classList.remove('hidden'); $('#sheetBg').classList.remove('hidden'); ovPush('sheet'); }
function closeSheet(fromPop) {
  const open = !$('#sheet').classList.contains('hidden');
  $('#sheet').classList.add('hidden'); $('#sheetBg').classList.add('hidden');
  if (open && fromPop !== true) ovPop('sheet');
}
function openLightbox(src, title) {
  let lb = $('#lightbox');
  if (!lb) { lb = document.createElement('div'); lb.id = 'lightbox'; lb.className = 'lightbox'; document.body.appendChild(lb);
    lb.onclick = e => { if (!e.target.closest('.lb-img')) closeLightbox(); }; }
  lb.innerHTML = `<button class="lb-x" aria-label="Yopish">✕</button><img class="lb-img" src="${esc(src)}" alt="">${title ? `<div class="lb-t">${esc(title)}</div>` : ''}`;
  $('.lb-x', lb).onclick = () => closeLightbox();
  lb.classList.add('on'); ovPush('lightbox');
}
function closeLightbox(fromPop) {
  const lb = $('#lightbox'); if (!lb || !lb.classList.contains('on')) return false;
  lb.classList.remove('on'); if (fromPop !== true) ovPop('lightbox'); return true;
}
async function openCheckin(presetId) {
  if (L0.active) { location.hash = '#visit'; return toast('Avval joriy tashrifni yakunlang'); }
  if (L0.ready && presetId === undefined && curView !== 'visit') { location.hash = '#visit'; return; }
  openSheet(`<h2>📍 Shu yerdaman</h2><div class="gps-box"><span class="big">📡</span><div>Joylashuv aniqlanmoqda…<div class="small muted">GPS signalini kuting</div></div></div>`);
  const p = await getFreshPos();
  if (!p) { openSheet('<h2>GPS topilmadi</h2><p>Joylashuvga ruxsat bering va qayta urinib ko‘ring.</p><button class="btn btn-ghost btn-block" data-close>Yopish</button>'); return; }
  const near = clients().map(c => ({ c, d: distM(p, c) })).sort((a, b) => a.d - b.d);
  const top = presetId ? [near.find(x => x.c.id === presetId), ...near.filter(x => x.c.id !== presetId)].filter(Boolean).slice(0, 6) : near.slice(0, 6);
  openSheet(`
    <h2>📍 Shu yerdaman</h2>
    <div class="gps-box"><span class="big">${p.real ? '🛰️' : '⚠️'}</span><div><b>${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}</b>
      <div class="small muted">${p.real ? 'Aniqlik ±' + Math.round(p.acc) + ' m · ' + fmtTime(Date.now()) : 'Haqiqiy GPS yo‘q — taxminiy nuqta'}</div></div></div>
    ${top.length ? `<div class="small muted" style="margin-bottom:8px">Qaysi do‘kondasiz? Tanlang:</div>
    <div id="pickList">${top.map(({ c, d }, i) => `<div class="pick ${(presetId ? c.id === presetId : i === 0 && d < 300) ? 'sel' : ''}" data-id="${esc(c.id)}"><div class="avatar" style="width:38px;height:38px">${esc(initials(c.name))}</div>
      <div style="min-width:0"><b>${esc(c.name)}</b><div class="small muted">${esc(c.address)}</div></div><span class="d" style="color:${d < 150 ? 'var(--ok)' : d < 1000 ? 'var(--warn)' : 'var(--muted)'}">${fmtDist(d)}</span></div>`).join('')}</div>
    <button class="btn btn-primary btn-block" id="startVisit" style="margin-top:6px">🏪 Shu do‘konni tanlash</button>
    <div class="divider">yoki</div>` : '<p class="muted">Bazada hali do‘kon yo‘q.</p>'}
    <button class="btn btn-navy btn-block" id="newHere">＋ Shu joyga yangi do‘kon qo‘shish</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  $$('#pickList .pick').forEach(x => x.onclick = () => { $$('#pickList .pick').forEach(y => y.classList.remove('sel')); x.classList.add('sel'); });
  const sb = $('#startVisit'); if (sb) sb.onclick = () => {
    const sel = $('#pickList .pick.sel'); if (!sel) return toast('Do‘konni tanlang');
    const c = client(sel.dataset.id);
    selectShop(c.id, p, distM(p, c));
  };
  $('#newHere').onclick = () => openNewClient(p, true);
}
function openNewClient(p, startAfter, noLoc) {
  if (!noLoc) p = p || pos;
  openSheet(`
    <h2>🏪 Yangi do‘kon / ishxona</h2>
    ${noLoc && !p ? `<div class="noloc-warn" style="margin-bottom:12px">📍 Joylashuv keyin qo‘shiladi. Hozir faqat ma’lumotlarni kiriting.<div class="row" style="margin-top:8px"><button class="btn btn-sm btn-ghost" id="nc_gps">🎯 Hozir GPS’dan olish</button><button class="btn btn-sm btn-ghost" id="nc_pick">🗺️ Xaritadan</button></div></div>`
      : `<p class="small muted" style="margin-top:0">${p?.picked ? 'Xaritada belgilangan joy' : 'Joylashuv (GPS)'}: <b id="nc_at">${p ? `${(+p.lat).toFixed(5)}, ${(+p.lng).toFixed(5)}` : 'yo‘q'}</b> · <a href="#" id="nc_pick">🗺️ xaritadan o‘zgartirish</a></p>`}
    ${p && !noLoc ? nolocListHTML(p).replace('yoki joylashuvi kiritilmagan do‘konga ulang', 'Do‘kon bazada bor, lekin joylashuvi yo‘qmi? Shu nuqtani ulang') : ''}
    ${p && !noLoc && clients().some(c => !hasLoc(c)) ? '<div class="divider">yoki yangi do‘kon</div>' : ''}
    <div class="field"><label>Do‘kon nomi *</label><input class="input" id="nc_name" placeholder="Masalan: Santexnika markazi"></div>
    <div class="field"><label>Egasi / mas’ul shaxs</label><input class="input" id="nc_owner" placeholder="Ism familiya"></div>
    <div class="field"><label>Telefon</label><input class="input" id="nc_phone" type="tel" placeholder="+998 __ ___ __ __"></div>
    <div class="field"><label>Manzil / mo‘ljal</label><input class="input" id="nc_addr" placeholder="Ko‘cha, uy, mo‘ljal"></div>
    <div class="field"><label>Turi</label><select class="input" id="nc_type"><option>Santexnika do‘koni</option><option>Qurilish mollari</option><option>Bozor rastasi</option><option>Ulgurji ombor</option><option>Usta / brigada</option><option>Boshqa</option></select></div>
    <button class="btn btn-primary btn-block" id="nc_save">✅ Saqlash</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  setTimeout(() => $('#nc_name')?.focus(), 100);
  const keepVals = () => ['name', 'owner', 'phone', 'addr', 'type'].map(k => $('#nc_' + k).value);
  const reopen = (np, keep) => { openNewClient(np, startAfter); ['name', 'owner', 'phone', 'addr', 'type'].forEach((k, i) => $('#nc_' + k).value = keep[i]); };
  $('#nc_pick').onclick = e => { e.preventDefault(); const keep = keepVals(); openMapPicker(np => reopen(np, keep), 'Do‘kon joyini belgilang', p); };
  $$('#sheet .js-attach').forEach(b => b.onclick = e => {
    e.stopPropagation(); const c = client(b.dataset.id); if (!c || !p) return;
    putDoc('client', c.id, { ...c, lat: +p.lat, lng: +p.lng, address: c.address || `${(+p.lat).toFixed(5)}, ${(+p.lng).toFixed(5)}`, locAt: Date.now(), locBy: p.real ? 'checkin' : 'map' }); bump();
    toast('📍 Joylashuv ulandi: ' + c.name);
    if (startAfter) selectShop(c.id, { ...p, real: false }, 0); else { closeSheet(); route(true); }
  });
  const ng = $('#nc_gps'); if (ng) ng.onclick = async () => { const keep = keepVals(); const np = await getFreshPos(); if (np?.real) reopen(np, keep); else toast('GPS topilmadi'); };
  $('#nc_save').onclick = () => {
    const name = $('#nc_name').value.trim(); if (!name) return toast('Do‘kon nomini kiriting');
    const at = noLoc ? p : (p || CENTER); const id = 'c' + rid();
    putDoc('client', id, { name, owner: $('#nc_owner').value.trim(), phone: $('#nc_phone').value.trim() || '—', address: $('#nc_addr').value.trim() || (at ? `${at.lat.toFixed(5)}, ${at.lng.toFixed(5)}` : ''), type: $('#nc_type').value, lat: at ? at.lat : null, lng: at ? at.lng : null, debt: 0, createdAt: Date.now() });
    bump(); toast(at ? 'Yangi do‘kon qo‘shildi: ' + name : 'Saqlandi: ' + name + ' — joylashuvni keyin qo‘shing');
    if (startAfter) selectShop(id, p, 0); else { closeSheet(); route(true); }
  };
}
/* ===== Do'konni tanlash → Boshlash → Kataloglar → Tugatish ===== */
function selectShop(clientId, p, d) {
  const sc = client(clientId);
  if (sc && !hasLoc(sc) && p?.real) { putDoc('client', sc.id, { ...sc, lat: p.lat, lng: p.lng, address: sc.address || `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`, locAt: Date.now(), locBy: 'checkin' }); bump(); d = 0; toast('📍 Do‘kon joylashuvi saqlandi'); }
  if (d != null && !isFinite(d)) d = null;
  L0.ready = { clientId, lat: p?.lat, lng: p?.lng, acc: p?.acc, distance: d ?? null, real: !!p?.real, at: Date.now() };
  saveLocal(); closeSheet(); location.hash = '#visit'; if (curView === 'visit') renderVisit(); updateActiveUI();
}
function startVisit() {
  const r = L0.ready; if (!r) return;
  L0.active = { id: 'v' + rid(), orderId: 'o' + rid(), clientId: r.clientId, start: Date.now(), lat: r.lat, lng: r.lng, acc: r.acc, distance: r.distance, real: r.real,
    result: '', rating: 0, items: {}, notes: {}, competitors: [], competitorNote: '', complaint: '', note: '', photos: [], audios: [], payment: 0, catOpen: true };
  L0.ready = null; saveLocal(); ping(true); renderVisit(); updateActiveUI();
  toast('Tashrif boshlandi — vaqt hisoblanmoqda ⏱️');
  setTimeout(() => $('#pickerCard')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 250);
}
const lastOrderOf = cid => orders().filter(o => o.clientId === cid).sort((a, b) => b.date - a.date)[0];
let draftTimer = null;
function saveDraft(now) {
  const a = L0.active; if (!a) return;
  clearTimeout(draftTimer);
  const run = () => {
    const a = L0.active; if (!a) return;
    const ids = Object.keys(a.items); const cl = client(a.clientId);
    if (ids.length) putDoc('order', a.orderId, { clientId: a.clientId, clientName: cl?.name || '', clientAddress: cl?.address || '', clientPhone: cl?.phone || '', visitId: a.id, agentName: me().name, date: Date.now(), status: 'draft',
      items: ids.map(id => { const p = product(id); return { pid: id, brand: p?.brand || '', name: p?.name || id, sku: p?.sku || '', unit: p?.unit || 'dona', qty: a.items[id], price: p?.price || 0, note: (a.notes || {})[id] || '' }; }) });
    else if (C.docs.order?.[a.orderId] && !C.docs.order[a.orderId].deleted) putDoc('order', a.orderId, { status: 'draft', items: [] }, true);
  };
  if (now) run(); else draftTimer = setTimeout(run, 1200);
}

/* Oxirgi tashriflarni tahrirlash / o'chirish */
function editVisit(id) {
  const v = getDoc('visit', id); if (!v || v._by !== me().id) return toast('Faqat o‘z tashrifingizni tahrirlay olasiz');
  const ds = t => { if (!t) return ''; const d = new Date(t); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
  const res = RESULTS.includes(v.result) || !v.result ? RESULTS : [v.result, ...RESULTS];
  openSheet(`<h2>✏️ Tashrifni tahrirlash</h2><p><b>${esc(client(v.clientId)?.name || v.clientName)}</b><br><span class="small muted">${fmtDate(v.start)} · ${fmtTime(v.start)}</span></p>
    <div class="field"><label>Natija</label><select class="input" id="veRes">${res.map(r => `<option ${r === v.result ? 'selected' : ''}>${esc(r)}</option>`).join('')}</select></div>
    <div class="field"><label>Izoh</label><textarea class="input" id="veNote" rows="3">${esc(v.note || '')}</textarea></div>
    <div class="field"><label>Keyingi tashrif</label><input class="input" id="veNext" type="date" value="${ds(v.nextVisit)}"></div>
    <div class="row" style="gap:8px"><button class="btn btn-primary grow" id="veSave">💾 Saqlash</button><button class="btn btn-ghost" data-close>Bekor</button></div>`);
  $('#veSave').onclick = () => {
    const nv = $('#veNext').value ? new Date($('#veNext').value + 'T09:00').getTime() : null;
    putDoc('visit', id, { ...v, result: $('#veRes').value, note: $('#veNote').value.trim(), nextVisit: nv });
    const cl = client(v.clientId);
    const latest = myVisits().filter(x => x.clientId === v.clientId).sort((a, b) => b.start - a.start)[0];
    if (cl && latest && latest.id === id) putDoc('client', cl.id, { ...cl, nextVisit: nv });
    bump(); closeSheet(); route(true); toast('Tashrif yangilandi');
  };
}
function deleteVisit(id) {
  const v = getDoc('visit', id); if (!v || v._by !== me().id) return toast('Faqat o‘z tashrifingizni o‘chira olasiz');
  const o = v.orderId && getDoc('order', v.orderId);
  const withOrder = o && o.status === 'new';
  if (!confirm(`“${client(v.clientId)?.name || v.clientName}” tashrifi o‘chirilsinmi?${withOrder ? '\nUnga bog‘liq yangi zakaz ham o‘chiriladi.' : ''}`)) return;
  putDoc('visit', id, v, true);
  if (withOrder) putDoc('order', o.id, o, true);
  bump(); route(true); toast('Tashrif o‘chirildi');
}

/* ================= Tashrif ekrani ================= */
let pkBrand = 'HydroPlast', pkCat = '', pkQ = '', pkShowSel = false;
function renderVisit() {
  const el = $('#view-visit'); const a = L0.active, r = L0.ready;
  if (!a && !r) {
    const last = myVisits().sort((x, y) => y.start - x.start).slice(0, 10);
    el.innerHTML = `<div class="card" style="text-align:center;padding:34px 18px">
        <img src="logo-dark.png" alt="" style="width:80px;height:100px;object-fit:contain">
        <h2 style="color:#fff;margin:10px 0 4px">Do‘kon tanlanmagan</h2>
        <p class="muted">Do‘konga kelganingizda “Shu yerdaman” tugmasini bosing va do‘konni tanlang.</p>
        <button class="btn btn-primary js-checkin" style="font-size:17px;padding:15px 26px">📍 Shu yerdaman</button></div>
      <div class="card"><div class="card-h"><h3>Oxirgi tashriflarim</h3></div>
        ${last.length ? `<ul class="timeline">${last.map(v => `<li><span class="tm">${fmtTime(v.start)}</span><div class="grow"><a href="#client/${esc(v.clientId)}"><b>${esc(client(v.clientId)?.name || v.clientName)}</b></a> · ${fmtMin(v.durationSec)}<div class="small muted">${fmtDate(v.start)} · ${esc(v.result || '')}${v.note ? ' · ' + esc(v.note) : ''}</div></div><div class="v-act"><button class="btn btn-sm btn-ghost" data-vedit="${esc(v.id)}" title="Tahrirlash">✏️</button><button class="btn btn-sm btn-ghost" data-vdel="${esc(v.id)}" title="O‘chirish">🗑️</button></div></li>`).join('')}</ul>` : '<div class="empty small">Hali tashrif yo‘q</div>'}</div>`;
    $$('[data-vedit]', el).forEach(b => b.onclick = () => editVisit(b.dataset.vedit));
    $$('[data-vdel]', el).forEach(b => b.onclick = () => deleteVisit(b.dataset.vdel));
    return;
  }
  const cid = a ? a.clientId : r.clientId;
  const c = client(cid) || { name: 'Do‘kon', address: '', phone: '', debt: 0 };
  const lo = lastOrderOf(cid), lv = visits().filter(v => v.clientId === cid).sort((x, y) => y.start - x.start)[0];
  if (!a) {
    // --- Do'kon tanlangan, tashrif hali boshlanmagan
    const far = r.real && r.distance > 300;
    el.innerHTML = `
      <div class="visit-hero">
        <div class="shop">🏪 ${esc(c.name)}</div>
        <div class="addr">${esc(c.address)}${c.phone && c.phone !== '—' ? ' · ' + esc(c.phone) : ''}</div>
        <div class="timer" style="opacity:.35">00:00:00</div>
        <div class="timer-sub">${r.distance != null ? 'Do‘kondan ' + fmtDist(r.distance) + ' uzoqlikda' : 'Joylashuv xaritadan'}${r.real ? ' · GPS ±' + Math.round(r.acc || 0) + ' m' : ''}</div>
        <div class="visit-btns">
          <button class="btn btn-ok btn-big" id="startBtn">▶ Boshlash</button>
          <button class="btn btn-ghost btn-big" disabled>⏹️ Tugatish</button>
        </div>
        <button class="btn btn-sm btn-ghost" id="changeShop" style="margin-top:10px">↺ Boshqa do‘kon tanlash</button>
      </div>
      ${far ? `<div class="debt-box warn">⚠️ Siz do‘kondan ${fmtDist(r.distance)} uzoqdasiz. Boshliq tashrif joylashuvini ko‘radi.</div>` : ''}
      <div class="grid g2">
        <div class="card"><div class="card-h"><h3>Do‘kon haqida</h3><a class="btn btn-sm btn-ghost" href="#client/${esc(cid)}">Karta</a></div>
          <div class="debt-box ${c.debt > 0 ? '' : 'ok'}">${c.debt > 0 ? '⚠️ Qarzdorlik: ' + money(c.debt) : '✅ Qarzdorlik yo‘q'}</div>
          <div class="small muted">Oxirgi tashrif: ${lv ? fmtDate(lv.start) + ' · ' + esc(lv.result || '') : 'yo‘q'}</div>
          ${c.nextVisit ? `<div class="small muted">Rejadagi tashrif: ${fmtDate(c.nextVisit)}</div>` : ''}</div>
        <div class="card"><div class="card-h"><h3>Oxirgi zakaz</h3></div>
          ${lo ? `<div class="small muted" style="margin-bottom:6px">${fmtDate(lo.date)} · ${lo.items.length} pozitsiya</div>${lo.items.slice(0, 5).map(i => `<div class="cart-line"><span>${esc(i.name)}</span><b>${qtyFmt(i.qty)} ${unitFmt(i.unit)}</b></div>`).join('')}${lo.items.length > 5 ? `<div class="small muted">… yana ${lo.items.length - 5} ta</div>` : ''}` : '<div class="empty small">Bu do‘konda hali zakaz yo‘q</div>'}</div>
      </div>`;
    $('#startBtn').onclick = startVisit;
    $('#changeShop').onclick = () => { L0.ready = null; saveLocal(); updateActiveUI(); openCheckin(); };
    return;
  }
  // --- Tashrif davom etmoqda
  el.innerHTML = `
    <div class="visit-hero">
      <div class="shop">🏪 ${esc(c.name)}</div>
      <div class="addr">${esc(c.address)}${c.phone && c.phone !== '—' ? ' · ' + esc(c.phone) : ''}</div>
      <div class="timer js-timer">${fmtDur((Date.now() - a.start) / 1000)}</div>
      <div class="timer-sub">Boshlandi: ${fmtTime(a.start)}${a.distance != null ? ' · do‘kondan ' + fmtDist(a.distance) : ''}</div>
      <div class="visit-btns">
        <button class="btn btn-primary btn-big" id="catBtn">📚 Kataloglar</button>
        <button class="btn btn-danger btn-big" id="endVisit">⏹️ Tugatish</button>
      </div>
      <button class="btn btn-sm btn-ghost" id="cancelVisit" style="margin-top:10px">🗑️ Tashrifni bekor qilish</button>
    </div>
    <div class="card shop-order" id="selCard">
      <div class="card-h"><h3>🧾 ${esc(c.name)} — tanlangan mahsulotlar</h3><span class="badge b-or" id="selCount"></span></div>
      <div id="selList"></div>
      ${lo ? `<button class="btn btn-sm btn-ghost" id="repeatLast" style="margin-top:10px">🔁 Oxirgi zakazni takrorlash (${fmtDate(lo.date)}, ${lo.items.length} ta)</button>` : ''}
    </div>
    <div class="card ${a.catOpen ? '' : 'hidden'}" id="pickerCard">
      <div class="card-h"><h3>📚 Kataloglar</h3><button class="btn btn-sm btn-ghost" id="catClose">✕ Yopish</button></div>
      <div class="brand-tabs" id="pkBrands"></div>
      <div class="row" style="margin-bottom:10px"><div class="search grow" style="margin:0"><input class="input" id="pkQ" placeholder="Nomi yoki kodi bo‘yicha qidirish…" value="${esc(pkQ)}"></div>
        <button class="btn btn-ghost" id="pkSel">${pkShowSel ? 'Hammasi' : 'Faqat tanlanganlar'}</button></div>
      <div class="cat-tabs" id="pkCats"></div>
      <div class="pk-list" id="pkList"></div>
    </div>
    <details class="card more-card">
      <summary><h3>Qo‘shimcha: qarz, suhbat natijasi, raqobatchilar</h3></summary>
      <div class="more-body">
        <div class="debt-box ${c.debt > 0 ? '' : 'ok'}">${c.debt > 0 ? '⚠️ Qarzdorlik: ' + money(c.debt) : '✅ Qarzdorlik yo‘q'}</div>
        <div class="row" style="margin-bottom:14px"><input class="input grow" id="payAmt" type="number" inputmode="numeric" placeholder="Olingan to‘lov (so‘m)" value="${a.payment || ''}"><button class="btn btn-ok" id="payBtn">💵 Saqlash</button></div>
        <div class="field"><label>Suhbat natijasi</label><div class="chip-row" data-single="result">${RESULTS.map(x => `<span class="chip ${a.result === x ? 'on' : ''}" data-v="${esc(x)}">${x}</span>`).join('')}</div></div>
        <div class="field"><label>Mahsulotlardan qoniqish</label><div class="stars" id="stars">${[1, 2, 3, 4, 5].map(i => `<button data-v="${i}" class="${a.rating >= i ? 'on' : ''}">⭐</button>`).join('')}</div></div>
        <div class="field"><label>Raqobatchilar</label><div class="chip-row" data-multi="competitors" style="margin-bottom:8px">${COMPETITORS.map(x => `<span class="chip ${a.competitors.includes(x) ? 'on' : ''}" data-v="${esc(x)}">${x}</span>`).join('')}</div>
          <input class="input" data-bind="competitorNote" value="${esc(a.competitorNote)}" placeholder="Raqobatchi nomi, narxi, aksiyasi…"></div>
        <div class="field"><label>Shikoyat va takliflar</label><textarea class="input" data-bind="complaint" placeholder="Mijozning shikoyati yoki taklifi…">${esc(a.complaint)}</textarea></div>
      </div>
    </details>
    <button class="btn btn-danger btn-block btn-big" id="endVisit2">⏹️ Tashrifni tugatish</button>`;
  const A = () => L0.active;
  $$('[data-single] .chip', el).forEach(ch => ch.onclick = () => { const k = ch.parentElement.dataset.single; A()[k] = ch.classList.contains('on') ? '' : ch.dataset.v; $$('.chip', ch.parentElement).forEach(x => x.classList.toggle('on', x.dataset.v === A()[k])); saveLocal(); });
  $$('[data-multi] .chip', el).forEach(ch => ch.onclick = () => { const arr = A()[ch.parentElement.dataset.multi], v = ch.dataset.v; const i = arr.indexOf(v); i >= 0 ? arr.splice(i, 1) : arr.push(v); ch.classList.toggle('on'); saveLocal(); });
  $$('#stars button').forEach(b => b.onclick = () => { A().rating = +b.dataset.v; $$('#stars button').forEach(x => x.classList.toggle('on', +x.dataset.v <= A().rating)); saveLocal(); });
  $$('[data-bind]', el).forEach(i => i.oninput = () => { A()[i.dataset.bind] = i.value; saveLocal(); });
  const openCat = open => { A().catOpen = open; saveLocal(); $('#pickerCard').classList.toggle('hidden', !open); if (open) { drawPicker(); setTimeout(() => $('#pickerCard').scrollIntoView({ behavior: 'smooth', block: 'start' }), 60); } };
  $('#catBtn').onclick = () => openCat(true);
  $('#catClose').onclick = () => openCat(false);
  $('#endVisit').onclick = $('#endVisit2').onclick = endVisit;
  $('#cancelVisit').onclick = cancelVisit;
  $('#payAmt').oninput = e => { A().payment = Math.max(0, +e.target.value || 0); saveLocal(); };
  $('#payBtn').onclick = () => { A().payment = Math.max(0, +$('#payAmt').value || 0); saveLocal(); toast(A().payment ? 'To‘lov qayd etildi: ' + money(A().payment) : 'To‘lov olib tashlandi'); };
  const rl = $('#repeatLast'); if (rl) rl.onclick = () => { lo.items.forEach(i => { if (product(i.pid)) { A().items[i.pid] = i.qty; if (i.note) (A().notes ||= {})[i.pid] = i.note; } }); saveLocal(); saveDraft(); drawSelected(); drawPicker(); toast('Oxirgi zakaz qo‘shildi — miqdorlarni tekshiring'); };
  $('#pkQ').oninput = e => { pkQ = e.target.value.toLowerCase(); drawPicker(); };
  $('#pkSel').onclick = () => { pkShowSel = !pkShowSel; $('#pkSel').textContent = pkShowSel ? 'Hammasi' : 'Faqat tanlanganlar'; drawPicker(); };
  drawSelected(); if (a.catOpen) drawPicker();
}
function pkRowHTML(p, q) {
  const br = brandOf(p.brand);
  return `<div class="pk-row ${q ? 'on' : ''}" data-p="${esc(p.id)}"><div class="pk-img">${pImgHTML(p)}</div>
    <div class="pk-t"><div class="nm">${esc(p.name)}</div><div class="small"><span class="brand-chip" style="background:${br.color}">${esc(br.short)}</span>${p.sku ? ` <span class="muted">Kod: ${esc(p.sku)}</span>` : ''}${p.price ? ` · <b>${money(p.price)}</b>` : ''}</div></div>
    ${q ? `<div class="qty"><button data-d="-1" aria-label="Kamaytirish">−</button><input class="input" type="number" min="0" step="any" inputmode="decimal" value="${q}"><button data-d="1" aria-label="Ko‘paytirish">＋</button><span class="small muted pk-unit">${unitFmt(p.unit)}</span></div>
      <input class="input pk-note" placeholder="Izoh: masalan 2 pachka, 1 karobka" maxlength="200" value="${esc((L0.active?.notes || {})[p.id] || '')}">`
      : `<button class="btn btn-sm btn-primary pk-pick">＋ Tanlash</button>`}</div>`;
}
function bindPkRow(r) {
  const a = L0.active, id = r.dataset.p;
  const pick = $('.pk-pick', r); if (pick) pick.onclick = () => setItem(id, 1, r);
  $$('.qty button', r).forEach(b => b.onclick = () => setItem(id, (a.items[id] || 0) + +b.dataset.d, r));
  const inp = $('.qty input', r); if (inp) inp.onchange = () => setItem(id, +inp.value, r);
  const note = $('.pk-note', r); if (note) note.oninput = () => setNote(id, note.value);
}
function setNote(id, text) {
  const a = L0.active; if (!a) return;
  a.notes ||= {};
  text = String(text || '').slice(0, 200);
  if (text.trim()) a.notes[id] = text; else delete a.notes[id];
  saveLocal(); saveDraft(); drawSelected();
}
function drawPicker() {
  const a = L0.active; if (!a || !$('#pkList')) return;
  const all = products();
  $('#pkBrands').innerHTML = brands().map(b => { const n = Object.keys(a.items).filter(id => product(id)?.brand === b.id).length;
    return `<button data-b="${b.id}" class="${pkBrand === b.id ? 'on' : ''}" style="--bc:${b.color}"><b>${esc(b.name)}</b><span>${all.filter(p => p.brand === b.id).length} ta${n ? ` · <em class="sel-n">${n} tanlandi</em>` : ''}</span></button>`; }).join('');
  $$('#pkBrands button').forEach(b => b.onclick = () => { pkBrand = b.dataset.b; pkCat = ''; drawPicker(); });
  const inB = all.filter(p => p.brand === pkBrand);
  const cats = [...new Set(inB.map(p => p.cat))];
  if (pkCat && !cats.includes(pkCat)) pkCat = '';
  $('#pkCats').innerHTML = [`<span class="chip ${!pkCat ? 'on' : ''}" data-c="">Barchasi</span>`, ...cats.map(k => `<span class="chip ${k === pkCat ? 'on' : ''}" data-c="${esc(k)}">${pIcon({ cat: k })} ${esc(k)}</span>`)].join('');
  $$('#pkCats .chip').forEach(ch => ch.onclick = () => { pkCat = ch.dataset.c; drawPicker(); });
  let list = pkShowSel ? all.filter(p => a.items[p.id]) : inB.filter(p => !pkCat || p.cat === pkCat);
  if (pkQ) list = (pkShowSel ? list : all).filter(p => (p.name + ' ' + (p.sku || '') + ' ' + p.brand).toLowerCase().includes(pkQ));
  $('#pkList').innerHTML = list.slice(0, 300).map(p => pkRowHTML(p, a.items[p.id] || 0)).join('') || `<div class="empty small">${pkShowSel ? 'Hali mahsulot tanlanmagan' : 'Topilmadi'}</div>`;
  if (list.length > 300) $('#pkList').insertAdjacentHTML('beforeend', `<div class="empty small">Yana ${list.length - 300} ta — qidiruvdan foydalaning</div>`);
  $$('#pkList .pk-row').forEach(bindPkRow);
  hydrateImgs($('#pkList'));
}
function setItem(id, q, row) {
  const a = L0.active; if (!a) return;
  q = Math.max(0, Math.round((q || 0) * 100) / 100);
  if (q) a.items[id] = q; else { delete a.items[id]; if (a.notes) delete a.notes[id]; }
  saveLocal(); saveDraft();
  if (row && row.isConnected) { const p = product(id); const t = document.createElement('div'); t.innerHTML = pkRowHTML(p, q); const nr = t.firstElementChild; row.replaceWith(nr); bindPkRow(nr); hydrateImgs(nr); }
  drawSelected();
  const b = product(id)?.brand, btn = $(`#pkBrands [data-b="${b}"] span`);
  if (btn) { const n = Object.keys(a.items).filter(x => product(x)?.brand === b).length; btn.innerHTML = `${products().filter(p => p.brand === b).length} ta${n ? ` · <em class="sel-n">${n} tanlandi</em>` : ''}`; }
  updateActiveUI();
}
function drawSelected() {
  const a = L0.active; const box = $('#selList'); if (!box || !a) return;
  const ids = Object.keys(a.items);
  $('#selCount').textContent = ids.length ? ids.length + ' pozitsiya · saqlandi' : '';
  if (!ids.length) { box.innerHTML = '<div class="empty small">“📚 Kataloglar” tugmasini bosing va mahsulotlarni “＋ Tanlash” bilan belgilang. Tanlanganlar shu do‘kon nomiga darhol saqlanadi.</div>'; return; }
  const by = brands().map(b => ({ b, list: ids.map(product).filter(p => p && p.brand === b.id) })).filter(x => x.list.length);
  box.innerHTML = by.map(({ b, list }) => `<div class="sel-brand"><span class="brand-chip" style="background:${b.color}">${esc(b.name)}</span></div>` +
    list.map(p => `<div class="sel-row" data-sp="${esc(p.id)}"><div class="pk-img">${UI_IMG[p.id] && LIGHT ? `<img src="${UI_IMG[p.id]}" alt="">` : pImgHTML(p)}</div>
      <div class="sel-t"><b>${esc(p.name)}</b><small>${p.sku ? 'Kod: ' + esc(p.sku) + ' · ' : ''}${unitFmt(p.unit)}</small>${(a.notes || {})[p.id] ? `<div class="small item-note">💬 ${esc(a.notes[p.id])}</div>` : ''}</div>
      <div class="qty sel-q"><button data-sd="-1" aria-label="Kamaytirish">−</button><span>${qtyFmt(a.items[p.id])}</span><button data-sd="1" class="dk" aria-label="Ko‘paytirish">＋</button></div></div>`).join('')).join('');
  $$('.sel-row', box).forEach(r => $$('[data-sd]', r).forEach(bt => bt.onclick = () => { const id = r.dataset.sp; setItem(id, (a.items[id] || 0) + +bt.dataset.sd, $(`#pkList .pk-row[data-p="${CSS.escape(id)}"]`)); }));
  hydrateImgs(box);
}
async function shrink(file) {
  try {
    const bmp = await createImageBitmap(file); const s = Math.min(1, 1280 / Math.max(bmp.width, bmp.height));
    const cv = document.createElement('canvas'); cv.width = bmp.width * s; cv.height = bmp.height * s; cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height);
    return await new Promise(r => cv.toBlob(b => r(b || file), 'image/jpeg', .8));
  } catch { return file; }
}
async function drawPhotos() {
  const box = $('#photoList'); if (!box || !L0.active) return;
  const arr = []; for (const k of L0.active.photos) arr.push(`<div class="photo"><img src="${await mediaSrc(k)}" alt=""><button class="x" data-k="${esc(k)}">✕</button></div>`);
  box.innerHTML = arr.join(''); $('#photoEmpty').classList.toggle('hidden', arr.length > 0);
  $$('.x', box).forEach(b => b.onclick = () => { L0.active.photos = L0.active.photos.filter(x => x !== b.dataset.k); MOUT = MOUT.filter(x => x !== b.dataset.k); saveOut(); saveLocal(); drawPhotos(); });
}
async function drawAudios() {
  const box = $('#audioList'); if (!box || !L0.active) return;
  const arr = []; for (const a of L0.active.audios) arr.push(`<div class="audio-item"><span>🎙️</span><audio controls preload="metadata" src="${await mediaSrc(a.key)}"></audio><span class="small muted">${fmtDur(a.sec).slice(3)}</span><button class="icon-btn" data-k="${esc(a.key)}">🗑️</button></div>`);
  box.innerHTML = arr.join('');
  $$('.icon-btn', box).forEach(b => b.onclick = () => { L0.active.audios = L0.active.audios.filter(x => x.key !== b.dataset.k); MOUT = MOUT.filter(x => x !== b.dataset.k); saveOut(); saveLocal(); drawAudios(); });
}

/* ---- Audio yozish ---- */
let rec = null;
async function toggleRec() {
  if (rec) { rec.mr.stop(); return; }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') return toast('Bu brauzer ovoz yozishni qo‘llamaydi');
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { return toast('Mikrofonga ruxsat berilmadi'); }
  const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm', 'audio/ogg'].find(m => MediaRecorder.isTypeSupported?.(m)) || '';
  const mr = new MediaRecorder(stream, mime ? { mimeType: mime, audioBitsPerSecond: 32000 } : undefined); const chunks = [];
  const ac = new (window.AudioContext || window.webkitAudioContext)(); const an = ac.createAnalyser(); an.fftSize = 256; ac.createMediaStreamSource(stream).connect(an);
  rec = { mr, start: Date.now(), stream, ac };
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  mr.onstop = async () => {
    stream.getTracks().forEach(t => t.stop()); ac.close(); cancelAnimationFrame(rec.raf); clearInterval(rec.iv);
    const sec = (Date.now() - rec.start) / 1000; rec = null;
    const b = $('#recBtn'); if (b) { b.classList.remove('recording'); b.textContent = '🎙️'; }
    if ($('#recLbl')) $('#recLbl').textContent = 'Ovozli xabar'; if ($('#recTime')) $('#recTime').textContent = 'Bosing va gapiring';
    const cv = $('#wave'); cv?.getContext('2d').clearRect(0, 0, cv.width, cv.height);
    if (sec < 0.7 || !L0.active) return toast('Juda qisqa yozuv');
    const key = await queueMedia(new Blob(chunks, { type: (mr.mimeType || 'audio/webm').split(';')[0] }), 'au');
    L0.active.audios.push({ key, sec, at: Date.now() }); saveLocal(); drawAudios(); toast('Ovozli xabar saqlandi');
  };
  mr.start(250);
  const b = $('#recBtn'); b.classList.add('recording'); b.textContent = '⏹️'; $('#recLbl').textContent = 'Yozilmoqda… (to‘xtatish uchun bosing)';
  rec.iv = setInterval(() => { const t = $('#recTime'); if (t) t.textContent = fmtDur((Date.now() - rec.start) / 1000).slice(3); if (Date.now() - rec.start > 5 * 60e3) mr.stop(); }, 250);
  const cv = $('#wave'), ctx = cv.getContext('2d'), data = new Uint8Array(an.frequencyBinCount);
  const draw = () => { if (!rec) return; cv.width = cv.clientWidth; an.getByteTimeDomainData(data); ctx.clearRect(0, 0, cv.width, cv.height); const n = 40, w = cv.width / n;
    for (let i = 0; i < n; i++) { const v = Math.abs(data[Math.floor(i * data.length / n)] - 128) / 128; const h = Math.max(3, v * cv.height * 2.2); ctx.fillStyle = '#5fb0ff'; ctx.fillRect(i * w + 1, (cv.height - h) / 2, w - 2, Math.min(h, cv.height)); }
    rec.raf = requestAnimationFrame(draw); };
  draw();
}

function cancelVisit() {
  const a = L0.active; if (!a) return;
  if (rec) return toast('Avval ovoz yozishni to‘xtating');
  const n = Object.keys(a.items || {}).length;
  openSheet(`<h2>🗑️ Tashrifni bekor qilish</h2>
    <p>${esc(client(a.clientId)?.name || 'Do‘kon')} — ${fmtDur((Date.now() - a.start) / 1000)}</p>
    <div class="debt-box warn">Tashrif saqlanmaydi${n ? `, tanlangan ${n} ta mahsulot ham o‘chadi` : ''}. Rasm va ovozli xabarlar ham o‘chiriladi.</div>
    <button class="btn btn-danger btn-block" id="cancelOk">Ha, bekor qilish</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Davom ettirish</button>`);
  $('#cancelOk').onclick = () => {
    const keys = [...a.photos, ...a.audios.map(x => x.key)];
    MOUT = MOUT.filter(k => !keys.includes(k)); saveOut();
    for (const k of keys) blobDB.del(k).catch(() => {});
    a.items = {}; saveDraft(true);
    L0.active = null; saveLocal(); closeSheet(); ping(true); toast('Tashrif bekor qilindi');
    location.hash = '#home'; route();
  };
}
/* Tugatish: izoh (matn + audio), tashrif rasmi, keyingi tashrif sanasi */
function endVisit() {
  const a = L0.active; if (!a) return;
  if (rec) return toast('Avval ovoz yozishni to‘xtating');
  const c = client(a.clientId) || { name: 'Do‘kon' };
  const ids = Object.keys(a.items);
  const nv = new Date(Date.now() + 7 * 864e5); const nvStr = `${nv.getFullYear()}-${pad(nv.getMonth() + 1)}-${pad(nv.getDate())}`;
  openSheet(`<h2>⏹️ Tashrifni yakunlash</h2>
    <p style="margin:0 0 6px"><b>${esc(c.name)}</b> · <span class="js-timer">${fmtDur((Date.now() - a.start) / 1000)}</span></p>
    ${ids.length ? `<div class="debt-box ok">🧾 ${ids.length} pozitsiya “${esc(c.name)}” nomidan zakaz bo‘ladi</div>` : '<div class="debt-box warn">Mahsulot tanlanmagan — zakazsiz tashrif</div>'}
    <div class="end-sec"><div class="end-h">📷 Do‘konda bo‘lganingiz rasmi <span class="badge b-or">majburiy</span></div>
      <div class="photo-list" id="photoList"></div>
      <div class="small muted" id="photoEmpty">Do‘kon peshtaxtasi, vitrinasi yoki tashqi ko‘rinishini suratga oling.</div>
      <label class="btn btn-navy btn-block" style="margin-top:8px">📷 Rasmga olish<input type="file" accept="image/*" capture="environment" id="photoIn" hidden multiple></label></div>
    <div class="end-sec"><div class="end-h">💬 Yozma izoh</div>
      <textarea class="input" id="endNote" placeholder="Nima kelishildi, mijoz nima dedi, keyingi qadam…" style="min-height:90px">${esc(a.note)}</textarea></div>
    <div class="end-sec"><div class="end-h">🎙️ Ovozli izoh</div>
      <div class="rec"><button class="rec-btn" id="recBtn" title="Ovozli xabar yozish">🎙️</button>
        <div class="grow"><b id="recLbl">Ovozli xabar</b><div class="small muted"><span class="rec-time" id="recTime">Bosing va gapiring</span></div></div>
        <canvas class="wave" id="wave" height="36"></canvas></div>
      <div class="audio-list" id="audioList"></div></div>
    <div class="end-sec"><div class="row">
      <div class="field grow" style="margin:0"><label>Keyingi tashrif</label><input class="input" id="nextVisit" type="date" value="${nvStr}"></div>
      <div class="field grow" style="margin:0"><label>Natija</label><select class="input" id="endResult">${['', ...RESULTS].map(x => `<option ${x === (a.result || (ids.length ? 'Buyurtma olindi' : '')) ? 'selected' : ''} value="${esc(x)}">${x || '— tanlang —'}</option>`).join('')}</select></div></div></div>
    ${ids.length ? '<div class="field"><label>Zakazga izoh (ixtiyoriy)</label><input class="input" id="ordNote" placeholder="Masalan: ertaga ertalab yetkazish"></div>' : ''}
    <button class="btn btn-danger btn-block btn-big" id="confirmEnd">✅ Tugatish va saqlash</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Davom ettirish</button>`);
  $('#endNote').oninput = e => { a.note = e.target.value; saveLocal(); };
  $('#photoIn').onchange = async e => { for (const f of e.target.files) a.photos.push(await queueMedia(await shrink(f), 'ph')); saveLocal(); drawPhotos(); e.target.value = ''; };
  $('#recBtn').onclick = toggleRec;
  drawPhotos(); drawAudios();
  $('#confirmEnd').onclick = () => {
    if (rec) return toast('Avval ovoz yozishni to‘xtating');
    if (!a.photos.length && !confirm('Tashrif rasmi olinmadi. Rasmsiz saqlansinmi?')) return;
    const end = Date.now(); const cl = client(a.clientId);
    const nvv = $('#nextVisit').value ? new Date($('#nextVisit').value + 'T09:00').getTime() : null;
    let orderId = null;
    clearTimeout(draftTimer);
    if (ids.length) {
      orderId = a.orderId;
      putDoc('order', orderId, {
        clientId: a.clientId, clientName: cl?.name || '', clientAddress: cl?.address || '', clientPhone: cl?.phone || '',
        visitId: a.id, agentName: me().name, date: end, status: 'new', note: $('#ordNote')?.value.trim() || '',
        items: ids.map(id => { const p = product(id); return { pid: id, brand: p?.brand || '', name: p?.name || id, sku: p?.sku || '', unit: p?.unit || 'dona', qty: a.items[id], price: p?.price || 0, note: (a.notes || {})[id] || '' }; }),
      });
    } else if (C.docs.order?.[a.orderId]) putDoc('order', a.orderId, { status: 'draft', items: [] }, true);
    const v = { clientId: a.clientId, clientName: cl?.name || '', start: a.start, end, durationSec: Math.round((end - a.start) / 1000), lat: a.lat, lng: a.lng, acc: a.acc, distance: a.distance, real: a.real,
      result: $('#endResult').value, rating: a.rating, competitors: a.competitors, competitorNote: a.competitorNote, complaint: a.complaint, note: $('#endNote').value.trim(), photos: a.photos, audios: a.audios, payment: a.payment || 0, orderId, agentName: me().name, nextVisit: nvv };
    putDoc('visit', a.id, v);
    if (cl) putDoc('client', cl.id, { ...cl, debt: Math.max(0, (cl.debt || 0) - (a.payment || 0)), nextVisit: nvv, lastVisit: end });
    L0.active = null; saveLocal(); bump(); closeSheet(); ping(true);
    toast(`Tashrif saqlandi · ${fmtMin(v.durationSec)}${orderId ? ' · zakaz ro‘yxatga tushdi' : ''}`);
    location.hash = orderId ? '#orders' : '#home'; route();
  };
}

/* ================= Zakazlar ================= */
let ordF = 'new', ordAgent = '', ordQ = '', ordToday = false;
// Bosh sahifa kartalari bosilganda tegishli bo'lim ochiladi
function statGo(k) {
  if (k === 'clients') { location.hash = '#clients'; return; }
  if (k === 'orders-new') { ordF = 'new'; ordToday = false; location.hash = '#orders'; route(true); return; }
  if (k === 'orders-today') { ordF = 'all'; ordToday = true; location.hash = '#orders'; route(true); return; }
  const all = k === 'visits-all' && isMgr();
  const tv = (all ? visits() : myVisits()).filter(v => isToday(v.start)).sort((a, b) => b.start - a.start);
  openSheet(`<h2>📍 Bugungi tashriflar · ${tv.length}</h2>
    ${tv.length ? `<ul class="timeline">${tv.map(v => { const o = v.orderId && getDoc('order', v.orderId); return `<li><span class="tm">${fmtTime(v.start)}</span><div class="grow"><a href="#client/${esc(v.clientId)}"><b>${esc(client(v.clientId)?.name || v.clientName)}</b></a> · ${fmtMin(v.durationSec)}${all ? ` · <span class="small">${esc(userName(v._by))}</span>` : ''}<div class="small muted">${esc(v.result || '')}${v.note ? ' · ' + esc(v.note) : ''}${o ? ' · 🧾 ' + o.items.length + ' pozitsiya' : ''}</div></div></li>`; }).join('')}</ul>` : '<div class="empty">Bugun hali tashrif yo‘q</div>'}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:10px">Yopish</button>`);
}
document.addEventListener('click', e => { const st = e.target.closest('.stat[data-go]'); if (st) statGo(st.dataset.go); });
function stepperHTML(o) {
  if (o.status === 'new' || o.status === 'draft') return '';
  const H = o.history || [], ci = STAGES.findIndex(x => x[0] === o.status), cx = o.status === 'cancelled';
  const at = k => { const h = [...H].reverse().find(x => x.s === k); return h ? h.at : k === 'handed' ? o.handedAt : k === 'accepted' ? o.acceptedAt : null; };
  const lastBy = [...H].reverse().find(x => x.s === o.status)?.by || (o.status === 'accepted' ? o.acceptedBy : '');
  return `<div class="stepper ${cx ? 'cx' : ''}">${STAGES.map(([k, e, t], i) => { const st = cx ? (at(k) ? 'done' : '') : i < ci ? 'done' : i === ci ? 'cur' : ''; const w = at(k);
    return `<div class="stp ${st}"><span class="dot">${st === 'done' ? '✓' : e}</span><span class="lb">${t}</span>${w && st ? `<span class="tm">${fmtTime(w)}${isToday(w) ? '' : ' · ' + fmtDate(w)}</span>` : ''}</div>`; }).join('')}</div>
    ${cx ? `<div class="small" style="color:var(--bad);margin-top:6px">❌ Zakaz bekor qilindi${lastBy ? ' · ' + esc(lastBy) : ''}</div>` : lastBy && o.status !== 'handed' ? `<div class="small muted" style="margin-top:4px">Oxirgi o‘zgartirgan: ${esc(lastBy)}</div>` : ''}`;
}
function orderCardHTML(o, compact) {
  const st = ORDER_ST[o.status] || ORDER_ST.new;
  const groups = brands().map(b => ({ b, items: o.items.filter(i => (i.brand || 'Sanicore') === b.id) })).filter(g => g.items.length);
  const canHand = o.status === 'new' && (o._by === me().id || isMgr());
  return `<div class="order-card" data-o="${esc(o.id)}">
    <div class="oc-h"><div class="grow"><b class="oc-shop">${esc(o.clientName || client(o.clientId)?.name || 'Do‘kon')}</b>
      <div class="small muted">${fmtDate(o.date)} ${fmtTime(o.date)} · ${esc(o.agentName || userName(o._by))}${o.clientAddress ? ' · ' + esc(o.clientAddress) : ''}</div></div>
      <span class="badge ${st.c}">${st.t}</span></div>
    ${groups.map(g => `<div class="sel-brand"><span class="brand-chip" style="background:${g.b.color}">${esc(g.b.name)}</span></div>` +
      g.items.map(i => `<div class="cart-line"><span>${esc(i.name)}${i.sku ? `<span class="small muted"> · ${esc(i.sku)}</span>` : ''}${i.note ? `<div class="small item-note">💬 ${esc(i.note)}</div>` : ''}</span><b style="white-space:nowrap">${qtyFmt(i.qty)} ${unitFmt(i.unit)}</b></div>`).join('')).join('')}
    ${o.note ? `<div class="small" style="margin-top:6px">💬 ${esc(o.note)}</div>` : ''}
    ${stepperHTML(o)}
    ${compact ? '' : `<div class="row" style="margin-top:10px">
      ${canHand ? `<button class="btn btn-sm btn-navy" data-hand="${esc(o.id)}">📦 Korxonaga topshirdim</button>` : ''}
      ${isMgr() && o.status !== 'new' ? `<div class="st-btns">${STAGES.slice(1).map(([k, e, t]) => `<button class="btn btn-sm ${o.status === k ? 'btn-ok' : 'btn-ghost'}" data-ost="${k}" data-oid="${esc(o.id)}">${e} ${t}</button>`).join('')}<button class="btn btn-sm ${o.status === 'cancelled' ? 'btn-danger' : 'btn-ghost'}" data-ost="cancelled" data-oid="${esc(o.id)}">❌ Bekor</button></div>` : ''}
      ${o.status === 'new' && (o._by === me().id || isMgr()) ? `<button class="btn btn-sm btn-ghost" data-odel="${esc(o.id)}">🗑️</button>` : ''}
      <button class="btn btn-sm btn-ghost" data-ocopy="${esc(o.id)}">📋 Nusxa</button>
      <a class="btn btn-sm btn-ghost" target="_blank" rel="noopener" href="https://t.me/share/url?url=${encodeURIComponent('Elchi zakaz')}&text=${encodeURIComponent(orderText(o))}">✈️ Telegram</a></div>`}
  </div>`;
}
const orderText = o => `${o.clientName} (${fmtDate(o.date)} ${fmtTime(o.date)})\n` + o.items.map(i => `- ${i.name}${i.sku ? ' [' + i.sku + ']' : ''} — ${qtyFmt(i.qty)} ${unitFmt(i.unit)} (${brandOf(i.brand).short})${i.note ? ' — ' + i.note : ''}`).join('\n') + (o.note ? `\nIzoh: ${o.note}` : '') + (() => { const v = o.visitId && C.docs.visit?.[o.visitId]?.data; return v?.payment > 0 ? `\nOlingan to‘lov: ${money(v.payment)}` : ''; })();
function renderOrders() {
  const el = $('#view-orders');
  let list = orders();
  if (!isMgr()) list = list.filter(o => o._by === me().id); else if (ordAgent) list = list.filter(o => o._by === ordAgent);
  const grp = o => IN_WORK.includes(o.status) ? 'work' : o.status;
  const counts = { new: 0, handed: 0, work: 0, delivered: 0 }; list.forEach(o => counts[grp(o)] = (counts[grp(o)] || 0) + 1);
  if (ordF === 'accepted') ordF = 'work';
  let shown = (ordF === 'all' ? list : list.filter(o => grp(o) === ordF)).filter(o => !ordToday || isToday(o.date));
  if (ordQ) shown = shown.filter(o => (o.clientName + ' ' + o.items.map(i => i.name + ' ' + i.sku).join(' ')).toLowerCase().includes(ordQ));
  shown.sort((a, b) => b.date - a.date);
  // Yig'ma ro'yxat (ombor uchun)
  const agg = {}; shown.forEach(o => o.items.forEach(i => { const k = i.pid + '|' + i.unit; (agg[k] ||= { ...i, qty: 0, shops: new Set() }).qty += i.qty; agg[k].shops.add(o.clientName); }));
  const aggList = Object.values(agg).sort((a, b) => (a.brand + a.name).localeCompare(b.brand + b.name));
  const agents = C.users.filter(u => u.role === 'agent' || orders().some(o => o._by === u.id));
  el.innerHTML = `
    <div class="ord-top">
      <div class="chip-row" id="ordTabs">${[['new', 'Yangi'], ['handed', '📤 Yuborilgan'], ['work', '⚙️ Jarayonda'], ['delivered', '🏁 Yetib bordi'], ['all', 'Barchasi']].map(([k, t]) => `<span class="chip ${ordF === k ? 'on' : ''}" data-f="${k}">${t}${k !== 'all' && counts[k] ? ' · ' + counts[k] : ''}</span>`).join('')}</div>
      <a href="#catalog" class="btn btn-sm btn-ghost ord-cat" title="Katalog">📚<span class="oc-t"> Katalog</span></a>
    </div>
    ${ordToday ? '<div style="margin:-4px 0 10px"><span class="chip on" id="ordTodayX" style="cursor:pointer">📅 Faqat bugungi zakazlar ✕</span></div>' : ''}
    <div class="row" style="margin-bottom:12px">
      <div class="search grow" style="margin:0"><input class="input" id="ordQ" placeholder="Do‘kon yoki mahsulot bo‘yicha qidirish…" value="${esc(ordQ)}"></div>
      ${isMgr() ? `<select class="input" id="ordAgent" style="width:auto"><option value="">Barcha agentlar</option>${agents.map(u => `<option value="${esc(u.id)}" ${ordAgent === u.id ? 'selected' : ''}>${esc(u.name)}</option>`).join('')}</select>` : ''}
    </div>
    ${ordF === 'new' && shown.some(o => o._by === me().id || isMgr()) ? `<div class="card hand-card"><div class="row"><div class="grow"><b>📦 Korxonaga topshirish</b><div class="small muted">${shown.length} ta zakaz, ${aggList.length} xil mahsulot. Korxonaga kelib topshirgach tugmani bosing.</div></div>
      <button class="btn btn-primary" id="handAll">Hammasini topshirdim</button></div></div>` : ''}
    <div class="order-layout">
      <div>${shown.length ? shown.map(o => orderCardHTML(o)).join('') : `<div class="empty"><div class="big">🧾</div>${ordF === 'new' ? 'Yangi zakaz yo‘q. Tashrif paytida “Qanday mahsulot kerak?” bo‘limidan mahsulot tanlang.' : 'Zakaz yo‘q'}</div>`}</div>
      <div class="card cart">
        <div class="card-h"><h3>Yig‘ma ro‘yxat</h3>${aggList.length ? '<button class="btn btn-sm btn-ghost" id="aggCopy">📋 Nusxa</button>' : ''}</div>
        <div class="small muted" style="margin-bottom:8px">Ko‘rsatilgan zakazlardagi mahsulotlar jami (ombor uchun)</div>
        ${aggList.length ? brands().map(b => { const its = aggList.filter(i => (i.brand || 'Sanicore') === b.id); return its.length ? `<div class="sel-brand"><span class="brand-chip" style="background:${b.color}">${esc(b.name)}</span></div>` + its.map(i => `<div class="cart-line"><span>${esc(i.name)}<div class="small muted">${i.sku ? esc(i.sku) + ' · ' : ''}${i.shops.size} do‘kon</div></span><b style="white-space:nowrap">${qtyFmt(i.qty)} ${unitFmt(i.unit)}</b></div>`).join('') : ''; }).join('') : '<div class="empty small">Bo‘sh</div>'}
      </div>
    </div>`;
  $$('#ordTabs .chip').forEach(c => c.onclick = () => { ordF = c.dataset.f; renderOrders(); });
  const otx = $('#ordTodayX'); if (otx) otx.onclick = () => { ordToday = false; renderOrders(); };
  $('#ordQ').oninput = e => { ordQ = e.target.value.toLowerCase(); clearTimeout(renderOrders._t); renderOrders._t = setTimeout(() => { renderOrders(); const i = $('#ordQ'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }, 250); };
  const ag = $('#ordAgent'); if (ag) ag.onchange = () => { ordAgent = ag.value; renderOrders(); };
  const ha = $('#handAll'); if (ha) ha.onclick = () => {
    const mine = shown.filter(o => o.status === 'new' && (o._by === me().id || isMgr()));
    if (!confirm(`${mine.length} ta zakaz korxonaga topshirildi deb belgilansinmi?`)) return;
    mine.forEach(o => putDoc('order', o.id, { ...o, status: 'handed', handedAt: Date.now() })); bump(); renderOrders(); toast(C.settings?.tgbot?.subs?.length ? 'Zakazlar topshirildi — Telegram orqali yuborildi' : 'Zakazlar topshirildi');
  };
  const ac = $('#aggCopy'); if (ac) ac.onclick = () => copyText(aggList.map(i => `${i.name}${i.sku ? ' [' + i.sku + ']' : ''} — ${qtyFmt(i.qty)} ${unitFmt(i.unit)} (${brandOf(i.brand).short})`).join('\n'));
  bindOrderButtons(el);
}
function bindOrderButtons(root) {
  $$('[data-hand]', root).forEach(b => b.onclick = () => { const o = getDoc('order', b.dataset.hand); putDoc('order', o.id, { ...o, status: 'handed', handedAt: Date.now() }); bump(); route(true); toast(C.settings?.tgbot?.subs?.length ? 'Topshirildi — Telegram orqali yuborildi' : 'Topshirildi'); });
  $$('[data-ost]', root).forEach(b => b.onclick = () => {
    const o = getDoc('order', b.dataset.oid), k = b.dataset.ost; if (!o || o.status === k) return;
    if (k === 'cancelled' && !confirm('Zakaz bekor qilinsinmi?')) return;
    const now = Date.now();
    putDoc('order', o.id, { ...o, status: k, statusAt: now, handedAt: o.handedAt || now, ...(k === 'accepted' && !o.acceptedAt ? { acceptedAt: now, acceptedBy: me().name } : {}), history: [...(o.history || []), { s: k, at: now, by: me().name }] });
    bump(); route(true); toast(ORDER_ST[k].t);
  });
  $$('[data-odel]', root).forEach(b => b.onclick = () => { const o = getDoc('order', b.dataset.odel); if (!confirm('Zakaz o‘chirilsinmi?')) return; putDoc('order', o.id, o, true); bump(); route(true); });
  $$('[data-ocopy]', root).forEach(b => b.onclick = () => copyText(orderText(getDoc('order', b.dataset.ocopy))));
}
async function copyText(t) { try { await navigator.clipboard.writeText(t); toast('Nusxa olindi — Telegramga joylashingiz mumkin'); } catch { openSheet(`<h2>Nusxa olish</h2><textarea class="input" style="min-height:240px">${esc(t)}</textarea><button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Yopish</button>`); } }

/* ================= Katalog ================= */
let catBrand = 'HydroPlast', catCat = '', catQ = '', catKw = '';
function renderCatalog() {
  const el = $('#view-catalog'); const all = products();
  el.innerHTML = `
    <div class="brand-tabs" id="catBrands"><button class="bt-add" id="addBrand" title="Yangi bo‘lim qo‘shish"><b>＋</b><span>Bo‘lim</span></button>${brands().map(b => `<button data-b="${esc(b.id)}" class="${catBrand === b.id ? 'on' : ''}" style="--bc:${b.color}"><b>${esc(b.name)}</b><span>${all.filter(p => p.brand === b.id).length} ta mahsulot</span></button>`).join('')}</div>
    <div class="row" style="margin-bottom:10px;flex-wrap:nowrap">
      <div class="search grow" style="margin:0;min-width:0"><input class="input" id="catQ" placeholder="Nomi yoki kodi…" value="${esc(catQ)}"></div>
      <button class="btn btn-primary" id="addProd" style="white-space:nowrap">＋ Mahsulot</button>
      ${canEditBrand(brandOf(catBrand)) && !BASE_BRANDS.some(b => b.id === catBrand) ? '<button class="btn btn-ghost" id="editBrand" title="Bo‘limni tahrirlash">✏️</button>' : ''}
    </div>
    <div class="cat-tabs" id="catCats"></div>
    <div class="prod-grid" id="pgrid"></div>
    <p class="small muted">Manba: HydroPlast — hydro.uz (rasmiy PDF katalog), WaterPro — waterpro.uz. ${isMgr() ? 'Narxlarni ✏️ orqali kiritasiz.' : ''}</p>`;
  $$('#catBrands button').forEach(b => b.onclick = () => { catBrand = b.dataset.b; catCat = ''; catKw = ''; renderCatalog(); });
  $('#catQ').oninput = e => { catQ = e.target.value.toLowerCase(); drawCatalog(); };
  const ap = $('#addProd'); if (ap) ap.onclick = () => openProductEditor(null);
  $('#addBrand').onclick = () => openBrandEditor(null);
  const eb = $('#editBrand'); if (eb) eb.onclick = () => openBrandEditor(catBrand);
  const onB = $('#catBrands .on'); if (onB) onB.scrollIntoView({ inline: 'center', block: 'nearest' });
  drawCatalog();
}
function drawCatalog() {
  const inB = catKw ? products().filter(p => p.cat.toLowerCase().includes(catKw)) : products().filter(p => p.brand === catBrand);
  const cats = [...new Set(inB.map(p => p.cat))];
  $('#catCats').innerHTML = [`<span class="chip ${!catCat ? 'on' : ''}" data-c="">Barchasi</span>`, ...cats.map(k => `<span class="chip ${k === catCat ? 'on' : ''}" data-c="${esc(k)}">${pIcon({ cat: k })} ${esc(k)}</span>`)].join('');
  $$('#catCats .chip').forEach(ch => ch.onclick = () => { catCat = ch.dataset.c; drawCatalog(); });
  const list = inB.filter(p => (!catCat || p.cat === catCat) && (!catQ || (p.name + ' ' + (p.sku || '')).toLowerCase().includes(catQ)));
  $('#pgrid').innerHTML = (catKw ? `<div class="kw-bar">Filtr: <b>${esc(HOME_CATS.find(x => x[2] === catKw)?.[0] || catKw)}</b> · ${list.length} ta <button class="linkbtn" id="kwClear">✕ olib tashlash</button></div>` : '') + list.map(p => { const br = brandOf(p.brand); return `<div class="prod" data-pp="${esc(p.id)}" data-pid="${esc(p.id)}">
    <div class="pimg-wrap">${UI_IMG[p.id] && LIGHT ? `<img src="${UI_IMG[p.id]}" alt="">` : pImgHTML(p)}<span class="brand-tag" style="background:${br.color}">${esc(br.short)}</span>${canEditProd(p) ? `<button class="edit-btn" data-edit="${esc(p.id)}" title="Tahrirlash">✏️</button>` : ''}</div>
    <div class="nm">${esc(p.name)}</div>${p.sku ? `<div class="small muted">Kod: ${esc(p.sku)}</div>` : ''}<div class="small muted">${esc(p.cat)}</div>
    <div class="pr">${p.price ? money(p.price) + ' <span class="small muted">/ ' + unitFmt(p.unit) + '</span>' : '<span class="muted small">Narx kiritilmagan</span>'}</div></div>`; }).join('') || '<div class="empty">Topilmadi</div>';
  $$('#pgrid [data-edit]').forEach(b => b.onclick = e => { e.stopPropagation(); openProductEditor(b.dataset.edit); });
  if (!isMgr()) bindPremium($('#pgrid'));
  const kc = $('#kwClear'); if (kc) kc.onclick = () => { catKw = ''; drawCatalog(); };
  hydrateImgs($('#pgrid'));
}
const canEditProd = p => isMgr() || (!!p._by && p._by === me().id);
const canEditBrand = b => isMgr() || (!!b._by && b._by === me().id);
function openBrandEditor(id) {
  const b = id ? brandOf(id) : { name: '', color: BRAND_COLORS[docsOf('brand').length % BRAND_COLORS.length] };
  openSheet(`<h2>${id ? '✏️ Bo‘limni tahrirlash' : '＋ Yangi bo‘lim'}</h2>
    <p class="small muted" style="margin-top:0">Bo‘lim — kompaniya yoki brend (masalan: Vesbo, Kalde). Ichiga mahsulotlar qo‘shasiz.</p>
    <div class="field"><label>Bo‘lim nomi *</label><input class="input" id="brName" maxlength="40" value="${esc(b.name)}" placeholder="Masalan: Vesbo"></div>
    <div class="field"><label>Rang</label><div class="row" id="brColors" style="gap:8px">${BRAND_COLORS.map(c => `<button type="button" data-col="${c}" style="width:34px;height:34px;border-radius:50%;background:${c};border:3px solid ${c === b.color ? '#fff' : 'transparent'};cursor:pointer"></button>`).join('')}</div></div>
    <button class="btn btn-primary btn-block" id="brSave">✅ Saqlash</button>
    ${id ? '<button class="btn btn-ghost btn-block" id="brDel" style="margin-top:8px;color:var(--bad)">🗑️ Bo‘limni o‘chirish</button>' : ''}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  let color = b.color;
  $$('#brColors [data-col]').forEach(x => x.onclick = () => { color = x.dataset.col; $$('#brColors [data-col]').forEach(y => y.style.borderColor = y.dataset.col === color ? '#fff' : 'transparent'); });
  $('#brSave').onclick = () => {
    const name = $('#brName').value.trim(); if (!name) return toast('Bo‘lim nomini kiriting');
    if (brands().some(x => x.id !== id && x.name.toLowerCase() === name.toLowerCase())) return toast('Bunday bo‘lim bor');
    const nid = id || 'b' + rid();
    putDoc('brand', nid, { name, short: name.length > 14 ? name.slice(0, 13) + '…' : name, color, created: id ? (getDoc('brand', id)?.created || Date.now()) : Date.now() });
    catBrand = nid; catCat = ''; bump(); closeSheet(); toast(id ? 'Bo‘lim yangilandi' : 'Bo‘lim qo‘shildi — endi «＋ Mahsulot» bilan mahsulot qo‘shing'); renderCatalog();
  };
  const del = $('#brDel'); if (del) del.onclick = () => {
    const n = products().filter(p => p.brand === id).length;
    if (n) return toast(`Bo‘limda ${n} ta mahsulot bor — avval ularni o‘chiring yoki boshqa bo‘limga o‘tkazing`, 5000);
    if (!confirm(`“${b.name}” bo‘limi o‘chirilsinmi?`)) return;
    putDoc('brand', id, getDoc('brand', id), true); catBrand = BASE_BRANDS[0].id; bump(); closeSheet(); renderCatalog();
  };
}
function openProductEditor(id) {
  const p = id ? product(id) : { brand: catBrand, cat: catCat || '', name: '', price: '', unit: 'dona', img: '', sku: '' };
  let img = p.img, file = null;
  openSheet(`<h2>${id ? '✏️ Mahsulotni tahrirlash' : '＋ Yangi mahsulot'}</h2>
    <div class="pe-img" id="peImg">${pImgHTML(p, 'pe-pic')}</div>
    <div class="row" style="margin-bottom:12px"><label class="btn btn-sm btn-navy">📷 Rasm yuklash<input type="file" accept="image/*" id="peFile" hidden></label></div>
    <div class="field"><label>Bo‘lim (brend)</label><select class="input" id="peBrand">${brands().map(b => `<option value="${b.id}" ${b.id === p.brand ? 'selected' : ''}>${esc(b.name)}</option>`).join('')}</select></div>
    <div class="field"><label>Mahsulot nomi *</label><input class="input" id="peName" value="${esc(p.name)}"></div>
    <div class="row"><div class="field grow"><label>Kategoriya</label><input class="input" id="peCat" list="catList" value="${esc(p.cat)}"><datalist id="catList">${[...new Set(products().map(x => x.cat))].map(k => `<option value="${esc(k)}">`).join('')}</datalist></div>
      <div class="field grow"><label>Kod / artikul</label><input class="input" id="peSku" value="${esc(p.sku || '')}"></div></div>
    <div class="row"><div class="field grow"><label>Narx (so‘m)</label><input class="input" id="pePrice" type="number" inputmode="numeric" value="${p.price || ''}" placeholder="kiritilmagan"></div>
      <div class="field" style="width:120px"><label>Birlik</label><select class="input" id="peUnit">${['dona', 'metr', 'komplekt', 'pachka', 'quti'].map(u => `<option ${u === p.unit ? 'selected' : ''}>${u}</option>`).join('')}</select></div></div>
    ${p.src ? `<p class="small"><a href="${esc(p.src)}" target="_blank" rel="noopener">🔗 Rasmiy saytdagi sahifasi</a></p>` : ''}
    <button class="btn btn-primary btn-block" id="peSave">✅ Saqlash</button>
    ${id ? '<button class="btn btn-ghost btn-block" id="peDel" style="margin-top:8px;color:var(--bad)">🗑️ Katalogdan olib tashlash</button>' : ''}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  hydrateImgs($('#peImg'));
  $('#peFile').onchange = async e => { const f = e.target.files[0]; if (!f) return; file = await shrink(f); $('#peImg').innerHTML = `<img class="pe-pic" src="${URL.createObjectURL(file)}" alt="">`; };
  $('#peSave').onclick = async () => {
    const name = $('#peName').value.trim(); if (!name) return toast('Mahsulot nomini kiriting');
    if (file) img = 'media:' + await queueMedia(file, 'pr');
    const data = { ...(id ? p : {}), brand: $('#peBrand').value, name, cat: $('#peCat').value.trim() || 'Boshqa', sku: $('#peSku').value.trim(), price: Math.max(0, +$('#pePrice').value || 0), unit: $('#peUnit').value, img };
    putDoc('product', id || 'p' + rid(), data); bump(); closeSheet(); toast(id ? 'Mahsulot yangilandi' : 'Mahsulot qo‘shildi'); renderCatalog();
  };
  const del = $('#peDel'); if (del) del.onclick = () => { if (!confirm(`“${p.name}” katalogdan olib tashlansinmi?`)) return; putDoc('product', id, p, true); bump(); closeSheet(); renderCatalog(); };
}

/* ================= Rahbar nazorati ================= */
function tgSubsHTML(t) {
  return t.subs?.length ? `Qabul qiluvchilar: ${t.subs.map(x => `<b style="color:#fff">${esc(x)}</b>`).join(', ')}`
    : `<span style="color:#fcd34d">Hali hech kim ulanmagan — zakaz oladigan odam Telegramda <b>@${esc(t.bot || 'bot')}</b> ni ochib <b>/start</b> bossin.</span>`;
}
/* AI agent uchun API kalitlar: yaratish (bir marta ko'rsatiladi), ro'yxat, bekor qilish */
async function openAiKeys(created) {
  if (DEMO) return toast('Demo rejimda API kalit yo‘q');
  let keys = [];
  try { keys = (await api('/api/keys')).keys; } catch (e) { return toast(e.message); }
  const O = location.origin, act = keys.filter(k => !k.revoked);
  const conf = k => `<div class="ai-conf">
      <div class="ai-step"><b>1. Kalit</b> <span class="small muted">— faqat hozir ko‘rinadi, saqlab oling</span>${copyBox(k.key)}</div>
      <div class="ai-step"><b>2. MCP manzil (Claude, ChatGPT, Cursor)</b><div class="small muted">Sarlavha qo‘yish mumkin bo‘lgan joyda: <code>Authorization: Bearer &lt;kalit&gt;</code></div>${copyBox(O + '/mcp')}
        <div class="small muted" style="margin-top:6px">Sarlavha qo‘yib bo‘lmaydigan joyda (claude.ai «Custom connector», ChatGPT) — kalit manzil ichida:</div>${copyBox(O + '/mcp/' + k.key)}</div>
      <div class="ai-step"><b>3. Claude Code</b>${copyBox(`claude mcp add --transport http elchi ${O}/mcp --header "Authorization: Bearer ${k.key}"`)}</div>
      <div class="ai-step"><b>4. REST (n8n, Make, o‘z dasturingiz)</b>${copyBox(`curl -H "Authorization: Bearer ${k.key}" "${O}/api/v1/zakazlar?holat=handed"`)}<div class="small muted">Barcha amallar ro‘yxati: <code>${esc(O)}/api/v1</code></div></div>
    </div>`;
  openSheet(`<h2>🤖 AI agent — API kalitlar</h2>
    ${created ? `<div class="debt-box ok">✅ «${esc(created.name)}» kaliti yaratildi (${created.scope === 'write' ? 'o‘qish va yozish' : 'faqat o‘qish'})</div>${conf(created)}` : `
    <p class="small muted" style="margin-top:0">Kalit bilan AI agent Elchi ma’lumotlarini o‘qiydi: <b style="color:#fff">kunlik xulosa, zakazlar va ularning holati, tashriflar (izoh, rasm, audio, to‘lov), do‘konlar va qarzlar, agentlar joylashuvi, katalog</b>. «Yozish» ruxsati bo‘lsa — zakaz bosqichini o‘zgartiradi (botdagi karta ham yangilanadi).</p>
    <div class="field"><label>Kalit nomi</label><input class="input" id="akName" placeholder="Masalan: Claude — hisobotlar" maxlength="60"></div>
    <div class="field"><label>Ruxsat</label><select class="input" id="akScope"><option value="read">👁️ Faqat o‘qish (tavsiya)</option><option value="write">✏️ O‘qish va zakaz holatini o‘zgartirish</option></select></div>
    <button class="btn btn-primary btn-block" id="akNew">＋ Yangi kalit yaratish</button>`}
    <h3 style="font-size:15px;margin:18px 0 8px">Faol kalitlar · ${act.length}</h3>
    ${act.length ? act.map(k => `<div class="ai-key"><div class="grow" style="min-width:0"><b>${esc(k.name)}</b> <span class="badge ${k.scope === 'write' ? 'b-warn' : 'b-ok'}">${k.scope === 'write' ? 'o‘qish+yozish' : 'o‘qish'}</span>
        <div class="small muted"><code>${esc(k.prefix)}…</code> · ${fmtDate(k.created)} · ${esc(k.created_by || '')}<br>${k.last_used ? `Oxirgi ishlatilgan: ${fmtDate(k.last_used)} ${fmtTime(k.last_used)}` : 'Hali ishlatilmagan'}</div></div>
        <button class="btn btn-sm btn-ghost" data-akdel="${esc(k.id)}" style="color:#ff9b9b">Bekor qilish</button></div>`).join('') : '<div class="small muted">Hali kalit yo‘q</div>'}
    <p class="small muted" style="margin-top:12px">⚠️ Kalitni faqat ishonchli joyga kiriting. Kalit yo‘qolsa yoki begonaga tushsa — darhol «Bekor qilish» bosing va yangisini yarating.</p>
    ${created ? '<button class="btn btn-navy btn-block" id="akBack">Kalitlar ro‘yxatiga</button>' : ''}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Yopish</button>`);
  $$('#sheet [data-copy]').forEach(b => b.onclick = () => copyText(b.dataset.copy));
  const bk = $('#akBack'); if (bk) bk.onclick = () => openAiKeys();
  const nb = $('#akNew'); if (nb) nb.onclick = async () => {
    const name = $('#akName').value.trim(); if (!name) return toast('Kalit nomini kiriting');
    nb.disabled = true;
    try { const r = await api('/api/keys', { method: 'POST', json: { name, scope: $('#akScope').value } }); openAiKeys(r); }
    catch (e) { nb.disabled = false; toast(e.message); }
  };
  $$('#sheet [data-akdel]').forEach(b => b.onclick = async () => {
    if (!confirm('Kalit bekor qilinsinmi? U bilan ulangan agent darhol ishlamay qoladi.')) return;
    try { await api('/api/keys/' + b.dataset.akdel, { method: 'DELETE' }); toast('Kalit bekor qilindi'); openAiKeys(); } catch (e) { toast(e.message); }
  });
}
const copyBox = t => `<div class="copy-box"><code>${esc(t)}</code><button class="btn btn-sm btn-ghost" data-copy="${esc(t)}">📋</button></div>`;
function openTgBot() {
  const t = C.settings?.tgbot || {};
  openSheet(`<h2>✈️ Zakazlar — Telegram bot</h2>
    <ol class="small" style="padding-left:18px;line-height:1.6">
      <li>Telegramda <b>@BotFather</b> → <b>/newbot</b> → nom bering → bergan <b>tokenni</b> nusxalang va pastga qo‘ying.</li>
      <li>Zakaz oladigan har bir odam Telegramda botni ochib <b>/start</b> bosadi — zakazlar shu profillarga keladi. <b>/stop</b> — to‘xtatish.</li></ol>
    ${t.ulangan ? `<div class="debt-box ok">Ulangan: @${esc(t.bot)}<br>${tgSubsHTML(t)}</div>` : ''}
    <div class="field"><label>Bot tokeni${t.bot ? ' (o‘zgartirmasangiz bo‘sh qoldiring)' : ''}</label><input class="input" id="tgTok" placeholder="123456789:AA…" autocomplete="off"></div>
    <button class="btn btn-primary btn-block" id="tgSave">🔗 ${t.bot ? 'Yangilash' : 'Ulash'}</button>
    ${t.bot ? '<button class="btn btn-ghost btn-block" id="tgDel" style="margin-top:8px">Botni uzish</button>' : ''}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Yopish</button>`);
  $('#tgSave').onclick = async () => {
    const b = $('#tgSave'); b.disabled = true; b.textContent = 'Tekshirilmoqda…';
    try { const r = await api('/api/tgbot', { method: 'POST', json: { token: $('#tgTok').value.trim() } });
      C.settings = { ...(C.settings || {}), tgbot: { ulangan: r.ulangan, bot: r.bot, subs: r.subs || [] } }; saveCache(); closeSheet(); renderManager();
      toast(`Ulandi: @${r.bot}. ${r.subs?.length ? r.subs.length + ' ta qabul qiluvchi' : 'Endi botda /start bosing'}`, 5000);
    } catch (e) { toast(e.message, 6000); b.disabled = false; b.textContent = '🔗 Ulash'; }
  };
  const d = $('#tgDel'); if (d) d.onclick = async () => { if (!confirm('Bot uzilsinmi? Zakazlar Telegramga yuborilmaydi.')) return;
    try { await api('/api/tgbot', { method: 'POST', json: { remove: true } }); C.settings = { ...(C.settings || {}) }; delete C.settings.tgbot; saveCache(); closeSheet(); renderManager(); toast('Bot uzildi'); } catch (e) { toast(e.message); } };
}
function renderManager() {
  const el = $('#view-manager');
  const tv = todayVisits(), allOrd = orders();
  const todayOrd = allOrd.filter(o => isToday(o.date));
  const agents = C.users.filter(u => u.active !== 0 && !u.pending);
  const pingOf = id => C.pings.find(p => p.user_id === id);
  const days = [...Array(7)].map((_, i) => { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - (6 - i)); const k = dayKey(d);
    return { lbl: ['Ya', 'Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh'][d.getDay()], v: visits().filter(v => dayKey(v.start) === k).length, o: allOrd.filter(o => dayKey(o.date) === k).length }; });
  const mx = Math.max(1, ...days.map(d => d.v));
  const brandQty = {}; const prodQty = {};
  allOrd.forEach(o => o.items.forEach(i => { brandQty[i.brand || 'Sanicore'] = (brandQty[i.brand || 'Sanicore'] || 0) + 1; const k = i.pid; (prodQty[k] ||= { name: i.name, brand: i.brand, n: 0, qty: 0, unit: i.unit }); prodQty[k].n++; prodQty[k].qty += i.qty; }));
  const topP = Object.values(prodQty).sort((a, b) => b.n - a.n).slice(0, 8); const topMax = topP[0]?.n || 1; const bMax = Math.max(1, ...Object.values(brandQty));
  const compl = visits().filter(v => v.complaint).sort((a, b) => b.start - a.start).slice(0, 6);
  const avg = tv.length ? tv.reduce((s, v) => s + v.durationSec, 0) / tv.length : 0;
  const pendingUs = C.users.filter(u => u.pending);
  const activeAgents = C.users.filter(u => u.role === 'agent' && u.active && !u.pending);
  el.innerHTML = `
    ${pendingUs.length ? `<div class="card hand-card"><div class="card-h"><h3>📨 Ro‘yxatdan o‘tish so‘rovlari</h3><span class="badge b-or">${pendingUs.length}</span></div>
      ${pendingUs.map(u => `<div class="cart-line" style="align-items:center"><span><b>${esc(u.name)}</b><div class="small muted">${esc(u.phone || 'telefon yo‘q')}</div></span>
        <span class="row" style="gap:6px"><button class="btn btn-sm btn-ok" data-appr="${esc(u.id)}">✅ Tasdiqlash</button><button class="btn btn-sm btn-ghost" data-rej="${esc(u.id)}">✕ Rad etish</button></span></div>`).join('')}</div>` : ''}
    ${!activeAgents.length ? `<div class="card hand-card"><div class="card-h"><h3>🚶 Agent panelini ishga tushirish</h3></div>
      <p class="small muted" style="margin-top:0">Agent paneli (<b style="color:#fff">${esc(location.origin)}</b>) ishlashi uchun kamida bitta agent kerak. Agentning ismi va PIN-kodini kiriting — keyin unga havola va PIN yuborasiz.</p>
      <div class="row"><input class="input grow" id="qaName" placeholder="Agent ismi familiyasi"><input class="input" id="qaPin" inputmode="numeric" maxlength="8" placeholder="PIN (4–8)" style="width:130px"><button class="btn btn-primary" id="qaSave">＋ Qo‘shish</button></div></div>` : ''}
    <div class="grid g4">
      <div class="stat" data-go="visits-all"><span class="em">🚶</span><div class="lbl">Tashriflar (bugun)</div><div class="val">${tv.length}</div><div class="sub">o‘rtacha ${Math.round(avg / 60)} daq</div></div>
      <div class="stat" data-go="orders-today"><span class="em">🧾</span><div class="lbl">Zakazlar (bugun)</div><div class="val">${todayOrd.length}</div><div class="sub">konversiya ${tv.length ? Math.round(tv.filter(v => v.orderId).length / tv.length * 100) : 0}%</div></div>
      <div class="stat" data-go="orders-new"><span class="em">📦</span><div class="lbl">Topshirilmagan</div><div class="val">${allOrd.filter(o => o.status === 'new').length}</div><div class="sub">${allOrd.filter(o => o.status === 'handed').length} ta qabul kutmoqda</div></div>
      <div class="stat" data-go="clients"><span class="em">🏪</span><div class="lbl">Mijozlar</div><div class="val">${clients().length}</div><div class="sub">${clients().filter(c => isToday(c.createdAt)).length} ta bugun qo‘shildi</div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><div class="card-h"><h3>📍 Agentlar qayerda?</h3><span class="small muted">har daqiqada yangilanadi</span></div>
        <div id="mgrMap"></div>
        <div class="tbl-wrap" style="margin-top:10px"><table class="tbl"><tr><th>Agent</th><th>Holat</th><th>Bugun</th><th>Yangi zakaz</th></tr>
        ${agents.map(u => { const p = pingOf(u.id); const ac = p?.active_client && client(p.active_client); const fresh = p?.at && Date.now() - p.at < 15 * 60e3;
          return `<tr><td><b>${esc(u.name)}</b><div class="small muted">${u.role === 'manager' ? 'Rahbar' : 'Agent'}</div></td>
          <td class="small">${ac ? `<span class="badge b-bad">● ${esc(ac.name)}</span><div class="muted">${fmtTime(p.active_since)} dan</div>` : p?.at ? `<span class="badge ${fresh ? 'b-ok' : 'b-navy'}">${fresh ? 'Yo‘lda' : 'Oflayn'}</span><div class="muted">${fmtDate(p.at).slice(0, 5)} ${fmtTime(p.at)}</div>` : '<span class="muted">signal yo‘q</span>'}</td>
          <td>${todayVisits(u.id).length} tashrif</td><td>${allOrd.filter(o => o._by === u.id && o.status === 'new').length}</td></tr>`; }).join('')}</table></div></div>
      <div class="card"><div class="card-h"><h3>📈 Haftalik tashriflar</h3></div>
        <div class="bar-chart">${days.map(d => `<div class="b"><em>${d.v || ''}</em><i style="height:${d.v / mx * 100}%"></i><span>${d.lbl} · ${d.o}🧾</span></div>`).join('')}</div>
        <div class="small muted" style="margin-top:8px">Ustun — tashriflar soni, ostida — zakazlar soni</div>
        <h3 style="font-size:15px;color:var(--navy);margin:18px 0 10px">Bo‘limlar bo‘yicha zakaz pozitsiyalari</h3>
        ${brands().map(b => `<div style="margin-bottom:8px"><div class="row small" style="justify-content:space-between"><span><i class="dot" style="background:${b.color}"></i>${esc(b.name)}</span><b>${brandQty[b.id] || 0}</b></div><div class="prog"><i style="width:${(brandQty[b.id] || 0) / bMax * 100}%;background:${b.color}"></i></div></div>`).join('')}
        <h3 style="font-size:15px;color:var(--navy);margin:18px 0 10px">Eng ko‘p so‘ralgan mahsulotlar</h3>
        ${topP.map(t => `<div style="margin-bottom:8px"><div class="row small" style="justify-content:space-between"><span>${esc(t.name)} <span class="muted">(${esc(brandOf(t.brand).short)})</span></span><b>${t.n} zakaz · ${qtyFmt(t.qty)} ${unitFmt(t.unit)}</b></div><div class="prog"><i style="width:${t.n / topMax * 100}%"></i></div></div>`).join('') || '<div class="small muted">Hali zakaz yo‘q</div>'}
      </div>
    </div>
    <div class="grid g2">
      ${draftOrders().length ? `<div class="card"><div class="card-h"><h3>⏳ Hozir to‘ldirilmoqda</h3><span class="badge b-or">${draftOrders().length}</span></div>
      ${draftOrders().map(o => `<div class="cart-line"><span><b>${esc(o.clientName)}</b><div class="small muted">${esc(o.agentName || userName(o._by))} · ${fmtTime(o.date)}</div></span><b>${o.items.length} pozitsiya</b></div>`).join('')}</div>` : ''}
    <div class="card"><div class="card-h"><h3>Bugungi tashriflar jurnali</h3></div>
        ${tv.length ? `<div class="tbl-wrap"><table class="tbl"><tr><th>Vaqt</th><th>Do‘kon</th><th>Agent</th><th>Davom.</th><th>Natija</th></tr>
        ${tv.sort((a, b) => b.start - a.start).map(v => `<tr><td>${fmtTime(v.start)}–${fmtTime(v.end)}</td><td><a href="#client/${esc(v.clientId)}">${esc(client(v.clientId)?.name || v.clientName)}</a>${v.audios?.length ? ' 🎙️' : ''}${v.photos?.length ? ' 📷' : ''}${v.orderId ? ' 🧾' : ''}</td><td class="small">${esc(userName(v._by))}</td><td>${fmtMin(v.durationSec)}</td><td class="small">${esc(v.result || '—')}</td></tr>`).join('')}</table></div>` : '<div class="empty">Bugun tashrif yo‘q</div>'}
      </div>
      <div class="card"><div class="card-h"><h3>Shikoyat va takliflar</h3></div>
        ${compl.length ? `<ul class="timeline">${compl.map(v => `<li><span class="tm">${fmtDate(v.start).slice(0, 5)}</span><div><b>${esc(client(v.clientId)?.name || v.clientName)}</b> <span class="small muted">· ${esc(userName(v._by))}</span><div class="small">⚠️ ${esc(v.complaint)}</div></div></li>`).join('')}</ul>` : '<div class="small muted">Shikoyatlar yo‘q</div>'}
        <h3 style="font-size:15px;color:var(--navy);margin:18px 0 10px">Eng katta qarzdorlar</h3>
        ${clients().filter(c => c.debt > 0).sort((a, b) => b.debt - a.debt).slice(0, 5).map(c => `<div class="row small" style="justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line)"><a href="#client/${esc(c.id)}">${esc(c.name)}</a><b style="color:var(--bad)">${money(c.debt)}</b></div>`).join('') || '<div class="small muted">Qarzdor yo‘q</div>'}
      </div>
    </div>
    <div class="card"><div class="card-h"><h3>🗺️ Xarita</h3><button class="btn btn-sm btn-navy" id="mapKeyBtn">🔑 API kalit kiritish</button></div>
      <div class="small muted">Hozir: <b style="color:#fff">${esc(MAP_PROVIDERS[mapCfg().provider].name)}</b>${mapCfg().provider === 'osm' ? ' — tiniq qorong‘i xarita uchun API kalit kiriting' : ''}</div></div>
    <div class="card"><div class="card-h"><h3>✈️ Zakazlar Telegramga (bot)</h3><button class="btn btn-sm btn-navy" id="tgBotBtn">${C.settings?.tgbot?.ulangan ? '⚙️ Sozlash' : '🔗 Botni ulash'}</button></div>
      <div class="small muted">${C.settings?.tgbot?.ulangan ? `Bot: <b style="color:#fff">@${esc(C.settings.tgbot.bot)}</b>. ${tgSubsHTML(C.settings.tgbot)}<br>Agent «Korxonaga topshirdim» bosganda zakaz (do‘kon, mahsulotlar, miqdor, izoh) botga /start bosgan har bir profilga keladi.` : 'Agent zakazni korxonaga topshirganda do‘kon nomi, mahsulotlar va miqdorlari botga /start bosgan Telegram profillarga avtomatik yuboriladi.'}</div></div>
    <div class="card"><div class="card-h"><h3>🤖 AI agent (API kalit)</h3><button class="btn btn-sm btn-navy" id="aiKeyBtn">🔑 Kalitlar</button></div>
      <div class="small muted">Claude, ChatGPT, n8n yoki boshqa AI agentni Elchi bazasiga ulang: agent zakazlar, tashriflar, to‘lovlar, do‘konlar va katalogni o‘qiydi, kunlik xulosa beradi, ruxsat bersangiz zakaz holatini o‘zgartiradi.</div></div>
    <div class="card"><div class="card-h"><h3>👥 Xodimlar</h3><button class="btn btn-sm btn-primary" id="addUser">＋ Agent qo‘shish</button></div>
      <div class="tbl-wrap"><table class="tbl"><tr><th>Ism</th><th>Rol</th><th>Holat</th><th></th></tr>
      ${C.users.filter(u => !u.pending).map(u => `<tr><td><b>${esc(u.name)}</b>${u.id === me().id ? ' <span class="small muted">(siz)</span>' : ''}${u.phone ? `<div class="small muted">${esc(u.phone)}</div>` : ''}</td><td>${u.role === 'manager' ? 'Boshliq' : 'Agent'}</td><td>${u.active === 0 ? '<span class="badge b-bad">O‘chirilgan</span>' : '<span class="badge b-ok">Faol</span>'}</td>
        <td style="text-align:right;white-space:nowrap"><button class="btn btn-sm btn-ghost" data-upin="${esc(u.id)}">🔑 PIN</button>${u.id !== me().id ? `<button class="btn btn-sm btn-ghost" data-uact="${esc(u.id)}" data-on="${u.active === 0 ? 1 : 0}">${u.active === 0 ? 'Faollashtirish' : 'O‘chirish'}</button>` : ''}</td></tr>`).join('')}</table></div>
      <p class="small muted">Agentlar <b style="color:#fff">${esc(location.origin)}</b> manzilida o‘z ismi va PIN-kodi bilan kiradi. Boshliq paneli alohida: <b style="color:#fff">${esc(location.origin)}/boshliq</b> — bu manzilni agentlarga bermang.</p></div>`;
  const shareAgent = (name, pin) => {
    const txt = `Elchi — agent paneli\nHavola: ${location.origin}\nIsm: ${name}\nPIN: ${pin}`;
    openSheet(`<h2>✅ Agent qo‘shildi</h2><p class="small muted">Quyidagi ma’lumotni agentga yuboring:</p>
      <div class="end-sec" style="white-space:pre-line;font-weight:700;color:#fff">${esc(txt)}</div>
      <div class="row"><button class="btn btn-ghost grow" id="saCopy">📋 Nusxa</button><a class="btn btn-primary grow" target="_blank" rel="noopener" href="https://t.me/share/url?url=${encodeURIComponent(location.origin)}&text=${encodeURIComponent(txt)}">✈️ Telegram</a></div>
      <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Yopish</button>`);
    $('#saCopy').onclick = () => copyText(txt);
  };
  const addAgent = async (name, role, pin) => { await api('/api/users', { method: 'POST', json: { name, role, pin } }); await sync(); renderManager(); if (role === 'agent') shareAgent(name.trim(), pin); else toast('Boshliq qo‘shildi'); };
  const qs = $('#qaSave'); if (qs) qs.onclick = async () => { try { await addAgent($('#qaName').value, 'agent', $('#qaPin').value); } catch (e) { toast(e.message); } };
  $$('[data-appr]').forEach(b => b.onclick = async () => { try { await api('/api/users/' + b.dataset.appr, { method: 'PUT', json: { approve: true } }); toast('Agent tasdiqlandi'); await sync(); renderManager(); } catch (e) { toast(e.message); } });
  $$('[data-rej]').forEach(b => b.onclick = async () => { if (!confirm('So‘rov rad etilsinmi?')) return; try { await api('/api/users/' + b.dataset.rej, { method: 'PUT', json: { approve: false } }); await sync(); renderManager(); } catch (e) { toast(e.message); } });
  $('#mapKeyBtn').onclick = openMapSettings;
  $('#tgBotBtn').onclick = openTgBot;
  $('#aiKeyBtn').onclick = () => openAiKeys();
  $('#addUser').onclick = () => {
    openSheet(`<h2>＋ Yangi xodim</h2>
      <div class="field"><label>Ism familiya</label><input class="input" id="nuName"></div>
      <div class="field"><label>Rol</label><select class="input" id="nuRole"><option value="agent">Agent</option><option value="manager">Boshliq (6–12 xonali kod)</option></select></div>
      <div class="field"><label>PIN-kod</label><input class="input" id="nuPin" inputmode="numeric" maxlength="12"></div>
      <button class="btn btn-primary btn-block" id="nuSave">✅ Qo‘shish</button><button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
    $('#nuSave').onclick = async () => { try { closeSheet; await addAgent($('#nuName').value, $('#nuRole').value, $('#nuPin').value); } catch (e) { toast(e.message); } };
  };
  $$('[data-upin]').forEach(b => b.onclick = () => {
    openSheet(`<h2>🔑 Yangi PIN</h2><p class="small muted">${esc(userName(b.dataset.upin))} uchun. Eski sessiyalari yopiladi.</p><div class="field"><label>PIN-kod (4–8 raqam)</label><input class="input" id="npPin" inputmode="numeric" maxlength="8"></div>
      <button class="btn btn-primary btn-block" id="npSave">Saqlash</button><button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
    $('#npSave').onclick = async () => { try { await api('/api/users/' + b.dataset.upin, { method: 'PUT', json: { pin: $('#npPin').value } }); closeSheet(); toast('PIN yangilandi'); if (b.dataset.upin === me().id) logout(true); } catch (e) { toast(e.message); } };
  });
  $$('[data-uact]').forEach(b => b.onclick = async () => { try { await api('/api/users/' + b.dataset.uact, { method: 'PUT', json: { active: b.dataset.on === '1' } }); await sync(); renderManager(); } catch (e) { toast(e.message); } });
  if (typeof L !== 'undefined') {
    if (mgrMap) { MAPS.delete(mgrMap); mgrMap.remove(); mgrMap = null; }
    const pts = C.pings.filter(p => p.lat != null);
    const c0 = pts[0] || pos || CENTER;
    mgrMap = L.map('mgrMap').setView([c0.lat, c0.lng], 12); tiles(mgrMap);
    pts.forEach(p => { const fresh = Date.now() - p.at < 15 * 60e3; const ac = p.active_client && client(p.active_client);
      L.marker([p.lat, p.lng], { icon: L.divIcon({ className: '', html: `<div class="agent-pin" style="${fresh ? '' : 'opacity:.55'}">${esc(initials(userName(p.user_id)))}</div>`, iconSize: [40, 40], iconAnchor: [20, 20] }) })
        .addTo(mgrMap).bindPopup(`<b>${esc(userName(p.user_id))}</b><br>${ac ? 'Tashrifda: ' + esc(ac.name) + '<br>' : ''}Oxirgi signal: ${fmtTime(p.at)}`); });
    tv.forEach(v => { const c = client(v.clientId); if (hasLoc(c)) L.marker([c.lat, c.lng], { icon: pinIcon('#22c55e', '✓') }).addTo(mgrMap).bindPopup(`<b>${esc(c.name)}</b><br>${esc(userName(v._by))} · ${fmtTime(v.start)} · ${fmtMin(v.durationSec)}`); });
    const b = [...pts.map(p => [p.lat, p.lng]), ...tv.map(v => client(v.clientId)).filter(hasLoc).map(c => [c.lat, c.lng])];
    if (b.length > 1) mgrMap.fitBounds(b, { padding: [30, 30], maxZoom: 15 });
    setTimeout(() => mgrMap.invalidateSize(), 60);
  }
  bindOrderButtons(el);
}

/* ================= Umumiy UI ================= */
function updateActiveUI() {
  const a = L0.active, r = L0.ready, fab = $('#fab');
  $('#activeBar').classList.toggle('hidden', BOSS || !(a || r) || curView === 'visit');
  fab.classList.toggle('in-visit', !!a); fab.classList.toggle('is-ready', !a && !!r);
  fab.querySelector('.fab-tx').textContent = a ? 'Tugatish' : r ? 'Boshlash' : 'Shu yerdaman';
  fab.querySelector('.fab-ic').innerHTML = ic(a ? 'stop' : r ? 'store' : 'pin');
  if (a) { $('#activeBarText').textContent = '🏪 ' + (client(a.clientId)?.name || '') + (Object.keys(a.items || {}).length ? ` · 🧾 ${Object.keys(a.items).length}` : ''); $('#activeBarTimer').classList.remove('hidden'); }
  else if (r) { $('#activeBarText').textContent = '🏪 ' + (client(r.clientId)?.name || '') + ' — tashrif boshlanmagan'; $('#activeBarTimer').classList.add('hidden'); }
}
function tick() {
  if (!L0.active) return;
  const t = fmtDur((Date.now() - L0.active.start) / 1000);
  $$('.js-timer').forEach(x => x.textContent = t); $('#activeBarTimer').textContent = t;
}

document.addEventListener('click', e => {
  const t = e.target.closest('[data-close],.js-plan-route,.js-checkin,.js-visit-this,.js-unloc,.js-attach,.js-route-toggle,[data-fly],[data-up],[data-rm],#logoutBtn');
  if (!t) return;
  if (t.matches('#logoutBtn')) return logout();
  if (t.matches('[data-close]')) return closeSheet();
  if (t.matches('.js-checkin')) return openCheckin();
  if (t.matches('.js-plan-route')) return openRoutePlanner();
  if (t.matches('.js-unloc')) { map?.closePopup(); return removeLocation(client(t.dataset.id)); }
  if (t.matches('.js-attach')) { map?.closePopup(); return attachLocation(client(t.dataset.id), { lat: +t.dataset.lat, lng: +t.dataset.lng, real: false, picked: true }); }
  if (t.matches('.js-visit-this')) { if (BOSS) return; if (L0.active) { location.hash = '#visit'; return toast('Avval joriy tashrifni yakunlang'); } return getFreshPos().then(p => { const c = client(t.dataset.id); if (c) selectShop(c.id, p, p ? distM(p, c) : null); }); }
  if (t.matches('.js-route-toggle')) { const ids = routeIds(), i = ids.indexOf(t.dataset.id); i >= 0 ? ids.splice(i, 1) : ids.push(t.dataset.id); setRoute(ids); toast(i >= 0 ? 'Marshrutdan olindi' : 'Marshrutga qo‘shildi'); return route(true); }
  if (t.matches('[data-up]')) { const i = +t.dataset.up, a = routeIds(); if (i > 0) { [a[i - 1], a[i]] = [a[i], a[i - 1]]; setRoute(a); renderMap(); } return; }
  if (t.matches('[data-rm]')) { setRoute(routeIds().filter(x => x !== t.dataset.rm)); renderMap(); return; }
  if (t.matches('[data-fly]')) { const c = client(t.dataset.fly); if (c && !hasLoc(c)) { location.hash = '#client/' + c.id; return; } if (c && map) { map.setView([c.lat, c.lng], 16); layer.eachLayer(m => { const ll = m.getLatLng?.(); if (ll && ll.lat === c.lat && ll.lng === c.lng) m.openPopup(); }); window.scrollTo({ top: 0, behavior: 'smooth' }); } }
});
$('#fab').onclick = () => L0.active ? (curView === 'visit' ? endVisit() : (location.hash = '#visit')) : L0.ready ? (location.hash = '#visit') : openCheckin();
$('#sheetBg').onclick = closeSheet;
$('#optRoute').onclick = optimizeRoute;
document.addEventListener('keydown', e => { if (e.key === 'Escape') { if (!closeLightbox()) closeSheet(); } });
window.addEventListener('hashchange', () => { if (popSkip) navWhilePop = location.hash; closeLightbox(true); closeSheet(true); route(); });
// Mahsulot rasmi bosilsa — butun ekranda kattalashadi
document.addEventListener('click', e => {
  const img = e.target.closest('img[data-zoom]');
  if (!img || !img.src || img.closest('#lightbox') || img.closest('#peImg')) return;
  e.preventDefault(); e.stopPropagation();
  const row = img.closest('[data-p],[data-pid]'); const p = row && product(row.dataset.p || row.dataset.pid);
  openLightbox(img.src, p ? p.name : '');
}, true);
let exitAt = 0;
window.addEventListener('popstate', e => {
  if (popSkip) {
    if (location.hash !== popFrom && !e.state?.ov) { navWhilePop = location.hash; return; }   // bu yangi sahifaga o'tish, oyna yopilishi emas
    popSkip--;
    if (!popSkip && navWhilePop) { const h = navWhilePop; navWhilePop = null; if (location.hash !== h) location.hash = h; }
    return;
  }
  if (closeLightbox(true)) return;
  if (!$('#sheet').classList.contains('hidden')) { closeSheet(true); return; }
  if (e.state?.root) {                                       // eng boshiga yetdi — ilovadan chiqib ketmasin
    if (Date.now() - exitAt < 2000) { history.back(); return; }
    exitAt = Date.now(); history.pushState({ guard: 1 }, ''); toast('Chiqish uchun «Orqaga» ni yana bir marta bosing');
  }
});
if (!history.state) { history.replaceState({ root: 1 }, ''); history.pushState({ guard: 1 }, ''); }
window.addEventListener('online', () => { online = true; sync(); });
window.addEventListener('offline', () => { online = false; updateSyncPill(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) sync(); });

setGps('wait', '📡 GPS…'); updateSyncPill();
if (AUTH && BOSS && AUTH.user.role !== 'manager') { AUTH = null; }
if (AUTH && !BOSS && AUTH.user.role === 'manager') { AUTH = null; LS.set('elchi-auth', null); C = emptyCache(); } // eski boshliq sessiyasi agent panelida ishlamaydi
if (DEMO && !C.seeded) seedDemo();
// Boshliq paneli har ochilganda "Panel" bo'limidan boshlanadi; logo bosilsa — bosh bo'limga
if (BOSS && location.hash !== '#manager') history.replaceState(null, '', location.pathname + '#manager');
$$('.brand img').forEach(i => { i.style.cursor = 'pointer'; i.title = BOSS ? 'Panel' : 'Asosiy'; i.onclick = () => location.hash = BOSS ? '#manager' : '#home'; });
if (AUTH) { applyUser(); route(); sync(); } else showLogin();
startGps(); setInterval(tick, 1000); setInterval(() => ping(), 60000);
if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
