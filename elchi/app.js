/* Elchi — Sales Force Automation (SFA) demo ilova.
   Ma'lumotlar brauzerda saqlanadi: localStorage (matn) + IndexedDB (rasm va audio). */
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
function distM(a, b) {
  const R = 6371000, r = x => x * Math.PI / 180;
  const dLa = r(b.lat - a.lat), dLo = r(b.lng - a.lng);
  const h = Math.sin(dLa / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
const fmtDist = m => m == null ? '—' : m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1)} km`;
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

/* ================= Demo ma'lumotlar ================= */
const CENTER = { lat: 41.3111, lng: 69.2797 }; // Toshkent
// Santexnika katalogi: 3 bo'lim (brend). Nom, narx va rasmlarni "Mahsulot qo'shish / tahrirlash" orqali yangilash mumkin.
const BRANDS = [
  { id: 'HydroPlast', name: 'HydroPlast', color: '#1d6fd1' },
  { id: 'WaterPro', name: 'WaterPro', color: '#0aa3a3' },
  { id: 'Sanicore', name: 'Sanicore va boshqa kompaniyalar', color: '#f39200' },
];
const CAT_ICON = { 'Quvurlar': '📏', 'Fitinglar': '🔩', 'Kranlar va ventillar': '🚰', 'Isitish va kollektor': '🔥', 'Kanalizatsiya': '🕳️', 'Smesitellar': '🚿', 'Asbob-uskunalar': '🛠️', 'Boshqa': '📦' };
const CATS = Object.keys(CAT_ICON);
const P = (id, brand, cat, name, price, unit, promo) => ({ id, brand, cat, name, price, unit, promo: promo || 0, img: '', sku: '' });
const DEFAULT_PRODUCTS = [
  P('hp1', 'HydroPlast', 'Quvurlar', 'PPR quvur 20 mm PN20', 9000, 'metr'),
  P('hp2', 'HydroPlast', 'Quvurlar', 'PPR quvur 25 mm PN20', 13000, 'metr'),
  P('hp3', 'HydroPlast', 'Quvurlar', 'PPR quvur 32 mm PN20', 21000, 'metr'),
  P('hp4', 'HydroPlast', 'Quvurlar', 'PPR quvur 20 mm shisha tolali (fiber)', 12000, 'metr', 5),
  P('hp5', 'HydroPlast', 'Fitinglar', 'PPR burchak 90° 20 mm', 1500, 'dona'),
  P('hp6', 'HydroPlast', 'Fitinglar', 'PPR uchlik (troynik) 20 mm', 1800, 'dona'),
  P('hp7', 'HydroPlast', 'Fitinglar', 'PPR mufta 25 mm', 1600, 'dona'),
  P('hp8', 'HydroPlast', 'Fitinglar', 'PPR o‘tish ichki rezba 20×1/2"', 9500, 'dona'),
  P('hp9', 'HydroPlast', 'Kranlar va ventillar', 'PPR sharli kran 20 mm', 38000, 'dona'),
  P('hp10', 'HydroPlast', 'Kranlar va ventillar', 'PPR sharli kran 25 mm', 52000, 'dona'),
  P('wp1', 'WaterPro', 'Quvurlar', 'PPR quvur 20 mm PN25 (issiq suv)', 11000, 'metr'),
  P('wp2', 'WaterPro', 'Quvurlar', 'PPR quvur 25 mm PN25 (issiq suv)', 16000, 'metr'),
  P('wp3', 'WaterPro', 'Quvurlar', 'PPR quvur 40 mm PN20', 34000, 'metr'),
  P('wp4', 'WaterPro', 'Fitinglar', 'PPR burchak 45° 25 mm', 2000, 'dona'),
  P('wp5', 'WaterPro', 'Fitinglar', 'PPR uchlik o‘tish 25×20 mm', 2600, 'dona'),
  P('wp6', 'WaterPro', 'Fitinglar', 'PPR amerikanka 25 mm', 24000, 'dona'),
  P('wp7', 'WaterPro', 'Fitinglar', 'PPR zaglushka 20 mm', 900, 'dona'),
  P('wp8', 'WaterPro', 'Kranlar va ventillar', 'PPR ventil 25 mm', 45000, 'dona', 10),
  P('wp9', 'WaterPro', 'Isitish va kollektor', 'Kollektor 1" 3 chiqishli', 120000, 'dona'),
  P('sc1', 'Sanicore', 'Smesitellar', 'Oshxona smesiteli', 320000, 'dona'),
  P('sc2', 'Sanicore', 'Smesitellar', 'Vanna smesiteli dush bilan', 450000, 'dona', 7),
  P('sc3', 'Sanicore', 'Kranlar va ventillar', 'Latun sharli kran 1/2"', 42000, 'dona'),
  P('sc4', 'Sanicore', 'Kranlar va ventillar', 'Latun sharli kran 3/4"', 65000, 'dona'),
  P('sc5', 'Sanicore', 'Kanalizatsiya', 'Kanalizatsiya quvuri 50 mm 1 m', 14000, 'dona'),
  P('sc6', 'Sanicore', 'Kanalizatsiya', 'Kanalizatsiya quvuri 110 mm 2 m', 52000, 'dona'),
  P('sc7', 'Sanicore', 'Kanalizatsiya', 'Sifon (rakovina uchun)', 35000, 'dona'),
  P('sc8', 'Sanicore', 'Isitish va kollektor', 'Radiator kran 1/2"', 58000, 'dona'),
  P('sc9', 'Sanicore', 'Asbob-uskunalar', 'PPR payvandlash apparati 20–63 mm', 650000, 'dona'),
  P('sc10', 'Sanicore', 'Asbob-uskunalar', 'PPR quvur qaychisi 42 mm', 85000, 'dona'),
  P('sc11', 'Sanicore', 'Boshqa', 'FUM lenta', 5000, 'dona'),
];

const DEMO_CLIENTS = [
  ['Baraka market', 'Akmal Yusupov', 'Chilonzor 9-kvartal, 12-uy', '+998 90 123 45 67', 41.2856, 69.2044, 1250000],
  ['Oila do‘koni', 'Dilnoza Karimova', 'Yunusobod 4-mavze, 18', '+998 93 555 11 22', 41.3640, 69.2870, 0],
  ['Mega Savdo', 'Sardor Raximov', 'Mirzo Ulug‘bek ko‘ch., 56', '+998 97 700 70 70', 41.3260, 69.3350, 3400000],
  ['Nur supermarket', 'Jasur Aliyev', 'Amir Temur shoh ko‘chasi, 108', '+998 91 444 88 99', 41.3380, 69.2850, 540000],
  ['Do‘stlik minimarket', 'Gulnora Tursunova', 'Sergeli 7, 33-uy', '+998 99 321 65 87', 41.2260, 69.2210, 0],
  ['Havas', 'Bekzod Ergashev', 'Shayxontohur, Navoiy ko‘ch. 14', '+998 90 909 09 09', 41.3230, 69.2400, 870000],
  ['Yangi hayot', 'Malika Sobirova', 'Olmazor, Qorasaroy 27', '+998 94 111 22 33', 41.3480, 69.2190, 0],
  ['Korzinka-mini', 'Otabek Nazarov', 'Yakkasaroy, Bobur ko‘ch. 5', '+998 95 600 60 60', 41.2920, 69.2600, 2100000],
  ['Ziyo savdo', 'Shahlo Abdullayeva', 'Mirobod, Taras Shevchenko 3', '+998 88 777 33 44', 41.3010, 69.2800, 150000],
  ['Anor do‘koni', 'Rustam Qodirov', 'Bektemir, Husayniy 41', '+998 33 222 44 55', 41.2100, 69.3340, 0],
  ['Tong market', 'Feruza Hamidova', 'Uchtepa 22-kvartal, 7', '+998 90 345 67 89', 41.2950, 69.1800, 460000],
  ['Silk Road shop', 'Davron Ismoilov', 'Yashnobod, Parkent ko‘ch. 80', '+998 97 888 12 12', 41.3150, 69.3250, 0],
];
const NEEDS = ['PPR quvurlar', 'Fitinglar', 'Kranlar', 'Smesitellar', 'Kanalizatsiya', 'Isitish', 'Asboblar', 'Yangi mahsulot', 'Aksiya kerak', 'Reklama materiali'];
const RESULTS = ['Buyurtma olindi', 'Qayta kelish kerak', 'Egasi yo‘q edi', 'Do‘kon yopiq', 'Rad etdi', 'Faqat to‘lov oldim'];
const COMPETITORS = ['Narxi arzonroq', 'Yetkazib berish tezroq', 'Kreditga beradi', 'Aksiyalari ko‘p', 'Sifati yaxshiroq'];

function seed() {
  const now = Date.now();
  const clients = DEMO_CLIENTS.map((c, i) => ({ id: 'c' + (i + 1), name: c[0], owner: c[1], address: c[2], phone: c[3], lat: c[4], lng: c[5], debt: c[6], createdAt: now - 864e5 * (60 - i), addedBy: 'tizim' }));
  // O'tgan kunlar uchun buyurtma tarixi
  const orders = [], visits = [];
  for (let d = 6; d >= 1; d--) {
    const n = 3 + ((d * 7) % 4);
    for (let k = 0; k < n; k++) {
      const c = clients[(d * 3 + k * 5) % clients.length];
      const start = new Date(now - d * 864e5); start.setHours(9 + k * 2, (k * 17) % 60, 0, 0);
      const items = [0, 1, 2].map(j => { const p = DEFAULT_PRODUCTS[(d + k * 3 + j * 5) % DEFAULT_PRODUCTS.length]; return { pid: p.id, qty: 2 + ((d + j + k) % 9), price: p.price }; });
      const sum = items.reduce((s, x) => s + x.qty * x.price, 0);
      const oid = 'o' + uid();
      orders.push({ id: oid, clientId: c.id, items, discount: 0, total: sum, date: +start + 15 * 6e4, agent: 'Agent' });
      visits.push({ id: 'v' + uid(), clientId: c.id, start: +start, end: +start + (12 + k * 4) * 6e4, durationSec: (12 + k * 4) * 60, result: 'Buyurtma olindi', rating: 3 + ((d + k) % 3), needs: [NEEDS[(d + k) % NEEDS.length]], competitors: [], complaint: '', note: 'Demo tashrif', photos: [], audios: [], orderId: oid, lat: c.lat, lng: c.lng, distance: 15 });
    }
  }
  const route = ['c4', 'c9', 'c8', 'c6', 'c3'];
  return { v: 2, products: DEFAULT_PRODUCTS.map(p => ({ ...p })), clients, orders, visits, route: { day: dayKey(now), ids: route }, agent: { name: 'Agent: Aziz Rahimov', lat: null, lng: null, at: null }, active: null, cart: { clientId: null, items: {}, discount: 0 }, role: 'agent' };
}

/* ================= Holat ================= */
const KEY = 'elchi-sfa-v1';
let S;
try { S = JSON.parse(localStorage.getItem(KEY)); } catch { S = null; }
if (!S || S.v !== 2) S = seed();
if (S.route.day !== dayKey(Date.now())) S.route = { day: dayKey(Date.now()), ids: S.clients.slice(0, 5).map(c => c.id) };
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { toast('Xotira to‘ldi: ' + e.message); } };
const client = id => S.clients.find(c => c.id === id);
const product = id => S.products.find(p => p.id === id);
const brandOf = id => BRANDS.find(b => b.id === id) || BRANDS[2];
const pIcon = p => CAT_ICON[p?.cat] || '📦';
const pName = id => { const p = product(id); return p ? p.name : 'O‘chirilgan mahsulot'; };
function pImgHTML(p, cls = 'pimg') { return p.img ? `<img class="${cls}" data-pimg="${esc(p.img)}" alt="" loading="lazy">` : `<span class="${cls} pimg-ph">${pIcon(p)}</span>`; }
async function hydrateImgs(root = document) {
  for (const im of $$('img[data-pimg]', root)) {
    const v = im.dataset.pimg; im.removeAttribute('data-pimg');
    im.onerror = () => im.replaceWith(Object.assign(document.createElement('span'), { className: im.className + ' pimg-ph', textContent: '📦' }));
    im.src = v.startsWith('idb:') ? await blobURL(v.slice(4)) : v;
  }
}
const priceOf = p => p.promo ? Math.round(p.price * (1 - p.promo / 100)) : p.price;
const todayVisits = () => S.visits.filter(v => isToday(v.start));
const todayOrders = () => S.orders.filter(o => isToday(o.date));
const visitedToday = id => todayVisits().some(v => v.clientId === id);

/* ================= GPS ================= */
let pos = S.agent.lat ? { lat: S.agent.lat, lng: S.agent.lng, acc: null, real: false } : null;
let gpsState = 'wait';
function setGps(st, txt) {
  gpsState = st; const p = $('#gpsPill');
  p.className = 'gps-pill ' + (st === 'ok' ? 'ok' : st === 'bad' ? 'bad' : '');
  p.textContent = txt;
}
function onPos(p) {
  pos = { lat: p.coords.latitude, lng: p.coords.longitude, acc: p.coords.accuracy, real: true };
  S.agent.lat = pos.lat; S.agent.lng = pos.lng; S.agent.at = Date.now(); save();
  setGps('ok', `📡 GPS ±${Math.round(pos.acc)} m`);
  updateMeMarker(); if (curView === 'map') renderNear();
}
function onPosErr(e) {
  if (pos && pos.real && Date.now() - (S.agent.at || 0) < 120000) return; // oxirgi aniq nuqta hali yangi
  if (!pos || !pos.real) { pos = { lat: CENTER.lat + 0.004, lng: CENTER.lng - 0.006, acc: null, real: false }; }
  setGps('bad', e && e.code === 1 ? '📡 GPS ruxsat yo‘q' : '📡 GPS topilmadi');
}
function startGps() {
  if (!('geolocation' in navigator)) return onPosErr();
  navigator.geolocation.watchPosition(onPos, onPosErr, { enableHighAccuracy: true, maximumAge: 10000, timeout: 20000 });
}
function getFreshPos() {
  return new Promise(res => {
    if (!('geolocation' in navigator)) return res(pos);
    if (pos && pos.real && Date.now() - (S.agent.at || 0) < 15000) return res(pos); // juda yangi nuqta bor
    let done = false; const fin = () => { if (!done) { done = true; res(pos); } };
    setTimeout(fin, 9000);
    navigator.geolocation.getCurrentPosition(p => { onPos(p); fin(); }, e => { onPosErr(e); fin(); }, { enableHighAccuracy: true, timeout: 8000, maximumAge: 5000 });
  });
}

/* ================= Router ================= */
const TITLES = { home: 'Bosh sahifa', clients: 'Mijozlar', map: 'Xarita va marshrut', visit: 'Tashrif', order: 'Buyurtma olish', manager: 'Rahbar nazorati', client: 'Mijoz kartasi' };
let curView = 'home', curArg = null;
function route() {
  const [v, arg] = (location.hash.slice(1) || 'home').split('/');
  curView = TITLES[v] ? v : 'home'; curArg = arg;
  if (curView === 'manager' && S.role !== 'manager') { location.hash = '#home'; return; }
  $$('.view').forEach(x => x.classList.toggle('active', x.id === 'view-' + curView));
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.view === curView || (curView === 'client' && a.dataset.view === 'clients')));
  $('#viewTitle').textContent = TITLES[curView];
  ({ home: renderHome, clients: renderClients, map: renderMap, visit: renderVisit, order: renderOrder, manager: renderManager, client: renderClient })[curView]();
  window.scrollTo(0, 0);
}

/* ================= Bosh sahifa ================= */
function renderHome() {
  const tv = todayVisits(), to = todayOrders();
  const sum = to.reduce((s, o) => s + o.total, 0);
  const plan = S.route.ids.length, done = S.route.ids.filter(visitedToday).length;
  const debt = S.clients.reduce((s, c) => s + (c.debt || 0), 0);
  const a = S.active;
  $('#view-home').innerHTML = `
    <div class="mobile-role card" style="padding:10px 12px;align-items:center;gap:10px">
      <span class="small muted">Rol:</span>
      <div class="seg" style="background:#eef2f8;flex:1;margin:0">${['agent', 'manager'].map(r => `<button data-role="${r}" class="${S.role === r ? 'on' : ''}" style="color:var(--navy)">${r === 'agent' ? 'Agent' : 'Rahbar'}</button>`).join('')}</div>
    </div>
    <div class="grid g4">
      <div class="stat"><span class="em">📍</span><div class="lbl">Bugungi tashriflar</div><div class="val">${tv.length}</div><div class="sub">Reja: ${done}/${plan}</div></div>
      <div class="stat"><span class="em">🧾</span><div class="lbl">Buyurtmalar</div><div class="val">${to.length}</div><div class="sub">bugun</div></div>
      <div class="stat"><span class="em">💰</span><div class="lbl">Sotuv summasi</div><div class="val" style="font-size:20px">${money(sum)}</div><div class="sub">bugun</div></div>
      <div class="stat"><span class="em">⚠️</span><div class="lbl">Umumiy qarzdorlik</div><div class="val" style="font-size:20px">${money(debt)}</div><div class="sub">${S.clients.filter(c => c.debt > 0).length} mijoz</div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card">
        ${a ? `<div class="card-h"><h3>Faol tashrif</h3><span class="badge b-bad">● Jonli</span></div>
          <div class="row"><div class="avatar">${esc(initials(client(a.clientId)?.name))}</div><div class="grow"><b>${esc(client(a.clientId)?.name)}</b><div class="small muted">${fmtTime(a.start)} dan beri</div></div><b class="js-timer" style="font-size:22px;color:var(--navy)">${fmtDur((Date.now() - a.start) / 1000)}</b></div>
          <a href="#visit" class="btn btn-primary btn-block" style="margin-top:14px">Tashrifni ochish</a>`
        : `<div class="card-h"><h3>Do‘konga keldingizmi?</h3></div>
          <p class="muted" style="margin-top:0">“Shu yerdaman” tugmasini bosing — GPS joylashuvingiz aniqlanadi, do‘konni tanlaysiz yoki yangi do‘kon qo‘shasiz va tashrif vaqti hisoblana boshlaydi.</p>
          <button class="btn btn-primary btn-block js-checkin">📍 Shu yerdaman</button>`}
      </div>
      <div class="card">
        <div class="card-h"><h3>Bugungi marshrut</h3><a href="#map" class="btn btn-sm btn-ghost">Xaritada</a></div>
        <div class="prog" style="margin-bottom:12px"><i style="width:${plan ? done / plan * 100 : 0}%"></i></div>
        <ol class="route-list">${S.route.ids.map(id => { const c = client(id); if (!c) return ''; const d = visitedToday(id); return `<li class="${d ? 'done' : ''}"><div class="grow"><div class="rt">${esc(c.name)}</div><div class="small muted">${esc(c.address)}</div></div>${d ? '<span class="badge b-ok">Borildi</span>' : `<span class="small muted">${pos ? fmtDist(distM(pos, c)) : ''}</span>`}</li>`; }).join('')}</ol>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><h3>Bugungi faoliyat</h3></div>
      ${tv.length ? `<ul class="timeline">${tv.slice().reverse().map(v => `<li><span class="tm">${fmtTime(v.start)}</span><div class="grow"><b>${esc(client(v.clientId)?.name)}</b> · ${fmtMin(v.durationSec)}<div class="small muted">${esc(v.result || '')}${v.orderId ? ' · ' + money(S.orders.find(o => o.id === v.orderId)?.total) : ''}</div></div></li>`).join('')}</ul>`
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
        <button class="btn btn-primary" id="addClientBtn">＋ Yangi mijoz</button>
      </div>
      <div class="chip-row" id="cf" style="margin-bottom:14px">
        ${[['all', 'Barchasi'], ['debt', 'Qarzdorlar'], ['near', 'Yaqinlar'], ['route', 'Bugungi marshrut'], ['new', 'Yangi qo‘shilgan']].map(([k, t]) => `<span class="chip ${k === clientF ? 'on' : ''}" data-f="${k}">${t}</span>`).join('')}
      </div>
      <div class="client-grid" id="clist"></div>`;
    $('#cq').addEventListener('input', e => { clientQ = e.target.value.toLowerCase(); drawClients(); });
    $('#cf').addEventListener('click', e => { const c = e.target.closest('.chip'); if (!c) return; clientF = c.dataset.f; $$('#cf .chip').forEach(x => x.classList.toggle('on', x === c)); drawClients(); });
    $('#addClientBtn').onclick = () => openNewClient(pos);
  }
  drawClients();
}
function drawClients() {
  let list = S.clients.filter(c => !clientQ || [c.name, c.owner, c.address, c.phone].join(' ').toLowerCase().includes(clientQ));
  if (clientF === 'debt') list = list.filter(c => c.debt > 0);
  if (clientF === 'route') list = list.filter(c => S.route.ids.includes(c.id));
  if (clientF === 'new') list = list.filter(c => c.addedBy !== 'tizim');
  if (pos) list = list.map(c => ({ c, d: distM(pos, c) })); else list = list.map(c => ({ c, d: null }));
  if (clientF === 'near' || pos) list.sort((a, b) => (a.d ?? 0) - (b.d ?? 0));
  if (clientF === 'near') list = list.slice(0, 6);
  $('#clist').innerHTML = list.length ? list.map(({ c, d }) => {
    const n = S.orders.filter(o => o.clientId === c.id).length;
    return `<div class="item" data-id="${c.id}"><div class="avatar">${esc(initials(c.name))}</div>
      <div style="min-width:0"><div class="t">${esc(c.name)}</div><div class="s">📍 ${esc(c.address)}</div><div class="s">📞 ${esc(c.phone)} · ${n} buyurtma</div></div>
      <div class="r">${c.debt > 0 ? `<span class="badge b-bad">${money(c.debt)}</span>` : '<span class="badge b-ok">Qarz yo‘q</span>'}<div class="small muted" style="margin-top:6px">${fmtDist(d)}</div>${visitedToday(c.id) ? '<div class="small" style="color:var(--ok)">✓ bugun</div>' : ''}</div></div>`;
  }).join('') : `<div class="empty"><div class="big">🏪</div>Mijoz topilmadi</div>`;
  $$('#clist .item').forEach(i => i.onclick = () => location.hash = '#client/' + i.dataset.id);
}

/* ================= Mijoz kartasi ================= */
function renderClient() {
  const c = client(curArg); const el = $('#view-client');
  if (!c) { el.innerHTML = '<div class="empty">Mijoz topilmadi</div>'; return; }
  const ords = S.orders.filter(o => o.clientId === c.id).sort((a, b) => b.date - a.date);
  const vis = S.visits.filter(v => v.clientId === c.id).sort((a, b) => b.start - a.start);
  const total = ords.reduce((s, o) => s + o.total, 0);
  el.innerHTML = `
    <a href="#clients" class="btn btn-sm btn-ghost" style="margin-bottom:12px">← Mijozlar</a>
    <div class="visit-hero">
      <div class="shop">${esc(c.name)}</div>
      <div class="addr">👤 ${esc(c.owner || '—')} · 📞 <a href="tel:${esc(c.phone)}" style="color:#fff">${esc(c.phone)}</a></div>
      <div class="addr">📍 ${esc(c.address)} ${pos ? '· ' + fmtDist(distM(pos, c)) : ''}</div>
      <div class="row">
        <button class="btn btn-primary js-visit-this" data-id="${c.id}">📍 Shu yerdaman</button>
        <button class="btn btn-light js-order-this" data-id="${c.id}">🧾 Buyurtma</button>
        <a class="btn btn-light" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${c.lat},${c.lng}">🧭 Yo‘l</a>
        <button class="btn btn-light js-route-toggle" data-id="${c.id}">${S.route.ids.includes(c.id) ? '− Marshrutdan olish' : '＋ Marshrutga'}</button>
      </div>
    </div>
    <div class="grid g3">
      <div class="stat"><span class="em">💳</span><div class="lbl">Qarzdorlik</div><div class="val" style="font-size:20px;color:${c.debt > 0 ? 'var(--bad)' : 'var(--ok)'}">${money(c.debt)}</div></div>
      <div class="stat"><span class="em">🛒</span><div class="lbl">Jami xaridlar</div><div class="val" style="font-size:20px">${money(total)}</div><div class="sub">${ords.length} ta buyurtma</div></div>
      <div class="stat"><span class="em">🚶</span><div class="lbl">Tashriflar</div><div class="val">${vis.length}</div><div class="sub">${vis[0] ? 'oxirgisi ' + fmtDate(vis[0].start) : ''}</div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><div class="card-h"><h3>Xarid tarixi</h3></div>
        ${ords.length ? `<div class="tbl-wrap"><table class="tbl"><tr><th>Sana</th><th>Mahsulotlar</th><th style="text-align:right">Summa</th></tr>${ords.map(o => `<tr><td>${fmtDate(o.date)}</td><td class="small">${o.items.map(i => esc(pName(i.pid)) + ' ×' + i.qty).join(', ')}</td><td style="text-align:right;font-weight:700">${money(o.total)}</td></tr>`).join('')}</table></div>` : '<div class="empty">Xarid yo‘q</div>'}
      </div>
      <div class="card"><div class="card-h"><h3>Tashriflar va izohlar</h3></div>
        ${vis.length ? `<ul class="timeline">${vis.map(v => `<li><span class="tm">${fmtDate(v.start).slice(0, 5)}</span><div class="grow"><b>${esc(v.result || 'Tashrif')}</b> · ${fmtMin(v.durationSec)} ${v.rating ? '· ' + '⭐'.repeat(v.rating) : ''}
          ${v.note ? `<div class="small">💬 ${esc(v.note)}</div>` : ''}${v.complaint ? `<div class="small" style="color:var(--bad)">⚠️ ${esc(v.complaint)}</div>` : ''}
          ${(v.audios || []).length ? `<div class="small muted">🎙️ ${v.audios.length} ta audio · 📷 ${(v.photos || []).length} ta rasm</div>` : (v.photos || []).length ? `<div class="small muted">📷 ${v.photos.length} ta rasm</div>` : ''}
          <div class="media-${v.id} audio-list"></div></div></li>`).join('')}</ul>` : '<div class="empty">Tashrif yo‘q</div>'}
      </div>
    </div>`;
  // media yuklash
  vis.forEach(async v => {
    const box = $('.media-' + v.id); if (!box) return;
    let h = '';
    for (const k of v.audios || []) { const u = await blobURL(k.key); if (u) h += `<div class="audio-item">🎙️<audio controls src="${u}"></audio></div>`; }
    const ph = []; for (const k of v.photos || []) { const u = await blobURL(k); if (u) ph.push(`<div class="photo"><img src="${u}"></div>`); }
    if (ph.length) h += `<div class="photo-list">${ph.join('')}</div>`;
    box.innerHTML = h;
  });
}

/* ================= Xarita ================= */
let map, layer, meMarker, mgrMap;
function pinIcon(color, label) {
  return L.divIcon({ className: '', html: `<div class="pin" style="background:${color}"><span>${label}</span></div>`, iconSize: [30, 30], iconAnchor: [15, 30], popupAnchor: [0, -28] });
}
function tiles(m) { L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(m); }
function updateMeMarker() {
  if (!map || !pos) return;
  const ic = L.divIcon({ className: '', html: '<div class="me-dot"></div>', iconSize: [18, 18], iconAnchor: [9, 9] });
  if (!meMarker) meMarker = L.marker([pos.lat, pos.lng], { icon: ic, zIndexOffset: 1000 }).addTo(map).bindPopup('<b>Siz shu yerdasiz</b>');
  else meMarker.setLatLng([pos.lat, pos.lng]);
}
function renderMap() {
  if (typeof L === 'undefined') { $('#map').innerHTML = '<div class="empty">Xarita yuklanmadi (internet kerak)</div>'; renderRouteSide(); return; }
  if (!map) {
    map = L.map('map', { zoomControl: true }).setView([CENTER.lat, CENTER.lng], 12);
    tiles(map); layer = L.layerGroup().addTo(map);
    const LocCtl = L.Control.extend({ onAdd() { const b = L.DomUtil.create('button', 'btn btn-light btn-sm'); b.innerHTML = '🎯 Men'; b.style.boxShadow = 'var(--shadow)'; b.onclick = e => { e.stopPropagation(); if (pos) map.setView([pos.lat, pos.lng], 16); }; return b; } });
    new LocCtl({ position: 'topright' }).addTo(map);
  }
  layer.clearLayers();
  const routeLine = [];
  S.clients.forEach(c => {
    const ri = S.route.ids.indexOf(c.id), done = visitedToday(c.id);
    const color = done ? '#1f9d55' : ri >= 0 ? '#f39200' : '#8a9ab5';
    const label = done ? '✓' : ri >= 0 ? ri + 1 : '•';
    const m = L.marker([c.lat, c.lng], { icon: pinIcon(color, label) }).addTo(layer);
    m.bindPopup(`<b>${esc(c.name)}</b><br>${esc(c.address)}<br>📞 ${esc(c.phone)}<br>Qarz: <b style="color:${c.debt > 0 ? '#d64545' : '#1f9d55'}">${money(c.debt)}</b>${pos ? '<br>Masofa: ' + fmtDist(distM(pos, c)) : ''}
      <div style="display:flex;gap:6px;margin-top:8px"><button class="btn btn-sm btn-primary js-visit-this" data-id="${c.id}">📍 Shu yerdaman</button><a class="btn btn-sm btn-ghost" href="#client/${c.id}">Karta</a></div>`);
    if (ri >= 0) routeLine[ri] = [c.lat, c.lng];
  });
  const pts = routeLine.filter(Boolean);
  if (pos) pts.unshift([pos.lat, pos.lng]);
  if (pts.length > 1) L.polyline(pts, { color: '#0b2a5b', weight: 4, opacity: .6, dashArray: '8 8' }).addTo(layer);
  updateMeMarker();
  setTimeout(() => map.invalidateSize(), 60);
  renderRouteSide();
}
function renderRouteSide() {
  $('#routeList').innerHTML = S.route.ids.map((id, i) => { const c = client(id); if (!c) return ''; const d = visitedToday(id);
    return `<li class="${d ? 'done' : ''}"><div class="grow" style="cursor:pointer" data-fly="${id}"><div class="rt">${esc(c.name)}</div><div class="small muted">${esc(c.address)}</div></div>
      <button class="icon-btn" data-up="${i}" title="Yuqoriga">↑</button><button class="icon-btn" data-rm="${id}" title="Olib tashlash">✕</button></li>`; }).join('') || '<div class="empty small">Marshrut bo‘sh. Do‘kon kartasidan qo‘shing.</div>';
  renderNear();
}
function renderNear() {
  const el = $('#nearList'); if (!el) return;
  if (!pos) { el.innerHTML = '<li class="muted">GPS aniqlanmoqda…</li>'; return; }
  el.innerHTML = S.clients.map(c => ({ c, d: distM(pos, c) })).sort((a, b) => a.d - b.d).slice(0, 6)
    .map(({ c, d }) => `<li data-fly="${c.id}"><span>${visitedToday(c.id) ? '✅' : '🏪'} ${esc(c.name)}</span><b>${fmtDist(d)}</b></li>`).join('');
}
function optimizeRoute() {
  if (!pos) return toast('GPS kerak');
  let cur = pos; const left = S.route.ids.filter(id => !visitedToday(id)).map(client).filter(Boolean); const done = S.route.ids.filter(visitedToday); const out = [];
  while (left.length) { left.sort((a, b) => distM(cur, a) - distM(cur, b)); cur = left.shift(); out.push(cur.id); }
  S.route.ids = [...done, ...out]; save(); renderMap(); toast('Marshrut eng yaqin tartibda tuzildi');
}

/* ================= Shu yerdaman (check-in) ================= */
function openSheet(html) { $('#sheetBody').innerHTML = html; $('#sheet').classList.remove('hidden'); $('#sheetBg').classList.remove('hidden'); }
function closeSheet() { $('#sheet').classList.add('hidden'); $('#sheetBg').classList.add('hidden'); }

async function openCheckin(presetId) {
  if (S.active) { location.hash = '#visit'; return toast('Avval joriy tashrifni yakunlang'); }
  openSheet(`<h2>📍 Shu yerdaman</h2><div class="gps-box"><span class="big">📡</span><div>Joylashuv aniqlanmoqda…<div class="small muted">GPS signalini kuting</div></div></div>`);
  const p = await getFreshPos();
  if (!p) { openSheet('<h2>GPS topilmadi</h2><p>Joylashuvga ruxsat bering va qayta urinib ko‘ring.</p><button class="btn btn-ghost btn-block" data-close>Yopish</button>'); return; }
  const near = S.clients.map(c => ({ c, d: distM(p, c) })).sort((a, b) => a.d - b.d);
  const top = presetId ? [near.find(x => x.c.id === presetId), ...near.filter(x => x.c.id !== presetId)].slice(0, 6) : near.slice(0, 6);
  openSheet(`
    <h2>📍 Shu yerdaman</h2>
    <div class="gps-box"><span class="big">${p.real ? '🛰️' : '⚠️'}</span><div><b>${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}</b>
      <div class="small muted">${p.real ? 'Aniqlik ±' + Math.round(p.acc) + ' m · ' + fmtTime(Date.now()) : 'Haqiqiy GPS yo‘q — taxminiy nuqta (demo)'}</div></div></div>
    <div class="small muted" style="margin-bottom:8px">Qaysi do‘kondasiz? Tanlang:</div>
    <div id="pickList">${top.map(({ c, d }, i) => `<div class="pick ${(presetId ? c.id === presetId : i === 0 && d < 300) ? 'sel' : ''}" data-id="${c.id}"><div class="avatar" style="width:38px;height:38px">${esc(initials(c.name))}</div>
      <div style="min-width:0"><b>${esc(c.name)}</b><div class="small muted">${esc(c.address)}</div></div><span class="d" style="color:${d < 150 ? 'var(--ok)' : d < 1000 ? '#b86e00' : 'var(--muted)'}">${fmtDist(d)}</span></div>`).join('')}</div>
    <button class="btn btn-primary btn-block" id="startVisit" style="margin-top:6px">⏱️ Tashrifni boshlash</button>
    <div class="divider">yoki</div>
    <button class="btn btn-navy btn-block" id="newHere">＋ Shu joyga yangi do‘kon qo‘shish</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  $$('#pickList .pick').forEach(x => x.onclick = () => { $$('#pickList .pick').forEach(y => y.classList.remove('sel')); x.classList.add('sel'); });
  $('#startVisit').onclick = () => {
    const sel = $('#pickList .pick.sel'); if (!sel) return toast('Do‘konni tanlang');
    const c = client(sel.dataset.id), d = distM(p, c);
    if (d > 500 && p.real && !confirm(`Siz “${c.name}” do‘konidan ${fmtDist(d)} uzoqdasiz. Baribir tashrifni boshlaysizmi?`)) return;
    startVisit(c.id, p, d);
  };
  $('#newHere').onclick = () => openNewClient(p, true);
}

function openNewClient(p, startAfter) {
  p = p || pos;
  openSheet(`
    <h2>🏪 Yangi do‘kon / ishxona</h2>
    <p class="small muted" style="margin-top:0">Joylashuv avtomatik belgilanadi: ${p ? `<b>${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}</b>` : 'GPS yo‘q'}</p>
    <div class="field"><label>Do‘kon nomi *</label><input class="input" id="nc_name" placeholder="Masalan: Baraka market"></div>
    <div class="field"><label>Egasi / mas’ul shaxs</label><input class="input" id="nc_owner" placeholder="Ism familiya"></div>
    <div class="field"><label>Telefon</label><input class="input" id="nc_phone" type="tel" placeholder="+998 __ ___ __ __"></div>
    <div class="field"><label>Manzil / mo‘ljal</label><input class="input" id="nc_addr" placeholder="Ko‘cha, uy, mo‘ljal"></div>
    <div class="field"><label>Turi</label><select class="input" id="nc_type"><option>Minimarket</option><option>Supermarket</option><option>Do‘kon</option><option>Kafe / restoran</option><option>Ulgurji</option><option>Boshqa</option></select></div>
    <button class="btn btn-primary btn-block" id="nc_save">${startAfter ? '✅ Saqlash va tashrifni boshlash' : '✅ Saqlash'}</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  setTimeout(() => $('#nc_name')?.focus(), 100);
  $('#nc_save').onclick = () => {
    const name = $('#nc_name').value.trim(); if (!name) return toast('Do‘kon nomini kiriting');
    const at = p || { lat: CENTER.lat, lng: CENTER.lng };
    const c = { id: 'c' + uid(), name, owner: $('#nc_owner').value.trim(), phone: $('#nc_phone').value.trim() || '—', address: $('#nc_addr').value.trim() || `${at.lat.toFixed(5)}, ${at.lng.toFixed(5)}`, type: $('#nc_type').value, lat: at.lat, lng: at.lng, debt: 0, createdAt: Date.now(), addedBy: S.agent.name };
    S.clients.push(c); save(); toast('Yangi do‘kon qo‘shildi: ' + name);
    if (startAfter) startVisit(c.id, p, 0); else { closeSheet(); route(); }
  };
}

function startVisit(clientId, p, d) {
  S.active = { id: 'v' + uid(), clientId, start: Date.now(), lat: p?.lat, lng: p?.lng, acc: p?.acc, distance: d, real: !!p?.real, result: '', rating: 0, needs: [], competitors: [], competitorNote: '', complaint: '', note: '', photos: [], audios: [], orderId: null };
  save(); closeSheet(); updateActiveUI(); location.hash = '#visit'; if (curView === 'visit') renderVisit();
  toast('Tashrif boshlandi — vaqt hisoblanmoqda ⏱️');
}

/* ================= Tashrif ekrani ================= */
function renderVisit() {
  const el = $('#view-visit'); const a = S.active;
  if (!a) {
    const last = S.visits.slice().sort((x, y) => y.start - x.start).slice(0, 8);
    el.innerHTML = `<div class="card" style="text-align:center;padding:34px 18px">
        <img src="logo.png" alt="" style="width:80px;height:100px;object-fit:contain">
        <h2 style="color:var(--navy);margin:10px 0 4px">Faol tashrif yo‘q</h2>
        <p class="muted">Do‘konga kelganingizda “Shu yerdaman” tugmasini bosing — vaqt avtomatik hisoblanadi.</p>
        <button class="btn btn-primary js-checkin" style="font-size:17px;padding:15px 26px">📍 Shu yerdaman</button></div>
      <div class="card"><div class="card-h"><h3>Oxirgi tashriflar</h3></div>
        <ul class="timeline">${last.map(v => `<li><span class="tm">${fmtTime(v.start)}</span><div class="grow"><a href="#client/${v.clientId}"><b>${esc(client(v.clientId)?.name)}</b></a> · ${fmtMin(v.durationSec)}<div class="small muted">${fmtDate(v.start)} · ${esc(v.result || '')}</div></div></li>`).join('')}</ul></div>`;
    return;
  }
  const c = client(a.clientId);
  el.innerHTML = `
    <div class="visit-hero">
      <div class="shop">🏪 ${esc(c.name)}</div>
      <div class="addr">📍 ${esc(c.address)} · 📞 ${esc(c.phone)}</div>
      <div class="timer js-timer">${fmtDur((Date.now() - a.start) / 1000)}</div>
      <div class="timer-sub">Boshlandi: ${fmtTime(a.start)} · ${a.real ? 'GPS ±' + Math.round(a.acc || 0) + ' m, do‘kondan ' + fmtDist(a.distance) : 'taxminiy joylashuv'}</div>
      <div class="row">
        <button class="btn btn-primary" id="goOrder">🧾 Buyurtma olish ${a.orderId ? '✓' : ''}</button>
        <button class="btn btn-danger" id="endVisit">⏹️ Tashrifni tugatish</button>
      </div>
    </div>
    <div class="grid g2">
      <div>
        <div class="card">
          <div class="card-h"><h3>Mijoz holati</h3></div>
          <div class="debt-box ${c.debt > 0 ? '' : 'ok'}">${c.debt > 0 ? '⚠️ Qarzdorlik: ' + money(c.debt) : '✅ Qarzdorlik yo‘q'}</div>
          <div class="small muted">Oxirgi buyurtma: ${(() => { const o = S.orders.filter(o => o.clientId === c.id).sort((x, y) => y.date - x.date)[0]; return o ? fmtDate(o.date) + ' — ' + money(o.total) : 'yo‘q'; })()}</div>
          ${c.debt > 0 ? `<div class="row" style="margin-top:10px"><input class="input grow" id="payAmt" type="number" inputmode="numeric" placeholder="To‘lov summasi"><button class="btn btn-ok" id="payBtn">💵 To‘lov qabul</button></div>` : ''}
        </div>
        <div class="card">
          <div class="card-h"><h3>Suhbat natijasi</h3></div>
          <div class="chip-row" data-single="result">${RESULTS.map(r => `<span class="chip ${a.result === r ? 'on' : ''}" data-v="${esc(r)}">${r}</span>`).join('')}</div>
        </div>
        <div class="card">
          <div class="card-h"><h3>Mahsulotlardan qoniqish darajasi</h3></div>
          <div class="stars" id="stars">${[1, 2, 3, 4, 5].map(i => `<button data-v="${i}" class="${a.rating >= i ? 'on' : ''}">⭐</button>`).join('')}</div>
        </div>
        <div class="card">
          <div class="card-h"><h3>Qanday mahsulot kerak?</h3></div>
          <div class="chip-row" data-multi="needs">${NEEDS.map(r => `<span class="chip ${a.needs.includes(r) ? 'on' : ''}" data-v="${esc(r)}">${r}</span>`).join('')}</div>
        </div>
        <div class="card">
          <div class="card-h"><h3>Raqobatchilar haqida</h3></div>
          <div class="chip-row" data-multi="competitors" style="margin-bottom:10px">${COMPETITORS.map(r => `<span class="chip ${a.competitors.includes(r) ? 'on' : ''}" data-v="${esc(r)}">${r}</span>`).join('')}</div>
          <input class="input" data-bind="competitorNote" value="${esc(a.competitorNote)}" placeholder="Raqobatchi nomi, narxi, aksiyasi…">
        </div>
        <div class="card">
          <div class="card-h"><h3>Shikoyat va takliflar</h3></div>
          <textarea class="input" data-bind="complaint" placeholder="Mijozning shikoyati yoki taklifi…">${esc(a.complaint)}</textarea>
        </div>
      </div>
      <div>
        <div class="card">
          <div class="card-h"><h3>📷 Do‘kon rasmi</h3><label class="btn btn-sm btn-navy">＋ Rasm<input type="file" accept="image/*" capture="environment" id="photoIn" hidden multiple></label></div>
          <div class="photo-list" id="photoList"></div>
          <div class="small muted" id="photoEmpty">Peshtaxta, vitrina yoki do‘kon tashqarisini suratga oling.</div>
        </div>
        <div class="card note-box">
          <h3>💬 Izoh qoldirish</h3>
          <textarea class="input" data-bind="note" placeholder="Yozma izoh: nima kelishildi, keyingi qadam…" style="min-height:120px">${esc(a.note)}</textarea>
          <div class="rec">
            <button class="rec-btn" id="recBtn" title="Ovozli xabar yozish">🎙️</button>
            <div class="grow"><b id="recLbl">Ovozli xabar</b><div class="small muted"><span class="rec-time" id="recTime">Bosing va gapiring</span></div></div>
            <canvas class="wave" id="wave" height="36"></canvas>
          </div>
          <div class="audio-list" id="audioList"></div>
        </div>
        <button class="btn btn-danger btn-block" id="endVisit2" style="padding:15px;font-size:16px">⏹️ Tashrifni tugatish va saqlash</button>
      </div>
    </div>`;

  // natija (bitta tanlov)
  $$('[data-single] .chip', el).forEach(ch => ch.onclick = () => { const k = ch.parentElement.dataset.single; S.active[k] = ch.classList.contains('on') ? '' : ch.dataset.v; $$('.chip', ch.parentElement).forEach(x => x.classList.toggle('on', x.dataset.v === S.active[k])); save(); });
  $$('[data-multi] .chip', el).forEach(ch => ch.onclick = () => { const k = ch.parentElement.dataset.multi, arr = S.active[k], v = ch.dataset.v; const i = arr.indexOf(v); i >= 0 ? arr.splice(i, 1) : arr.push(v); ch.classList.toggle('on'); save(); });
  $$('#stars button').forEach(b => b.onclick = () => { S.active.rating = +b.dataset.v; $$('#stars button').forEach(x => x.classList.toggle('on', +x.dataset.v <= S.active.rating)); save(); });
  $$('[data-bind]', el).forEach(i => i.oninput = () => { S.active[i.dataset.bind] = i.value; save(); });
  $('#goOrder').onclick = () => { S.cart.clientId = a.clientId; save(); location.hash = '#order'; };
  $('#endVisit').onclick = $('#endVisit2').onclick = endVisit;
  const pb = $('#payBtn'); if (pb) pb.onclick = () => { const v = +$('#payAmt').value; if (!(v > 0)) return toast('Summani kiriting'); c.debt = Math.max(0, c.debt - v); S.active.payment = (S.active.payment || 0) + v; save(); toast('To‘lov qabul qilindi: ' + money(v)); renderVisit(); };
  $('#photoIn').onchange = async e => {
    for (const f of e.target.files) { const k = 'ph_' + uid(); await blobDB.put(k, await shrink(f)); S.active.photos.push(k); }
    save(); drawPhotos(); e.target.value = '';
  };
  $('#recBtn').onclick = toggleRec;
  drawPhotos(); drawAudios();
}
async function shrink(file) {
  try {
    const bmp = await createImageBitmap(file); const s = Math.min(1, 1280 / Math.max(bmp.width, bmp.height));
    const cv = document.createElement('canvas'); cv.width = bmp.width * s; cv.height = bmp.height * s; cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height);
    return await new Promise(r => cv.toBlob(b => r(b || file), 'image/jpeg', .8));
  } catch { return file; }
}
async function drawPhotos() {
  const box = $('#photoList'); if (!box || !S.active) return;
  const arr = [];
  for (const k of S.active.photos) arr.push(`<div class="photo"><img src="${await blobURL(k)}" alt=""><button class="x" data-k="${k}">✕</button></div>`);
  box.innerHTML = arr.join(''); $('#photoEmpty').classList.toggle('hidden', arr.length > 0);
  $$('.x', box).forEach(b => b.onclick = async () => { S.active.photos = S.active.photos.filter(x => x !== b.dataset.k); await blobDB.del(b.dataset.k); save(); drawPhotos(); });
}
async function drawAudios() {
  const box = $('#audioList'); if (!box || !S.active) return;
  const arr = [];
  for (const a of S.active.audios) arr.push(`<div class="audio-item"><span>🎙️</span><audio controls preload="metadata" src="${await blobURL(a.key)}"></audio><span class="small muted">${fmtDur(a.sec).slice(3)}</span><button class="icon-btn" data-k="${a.key}">🗑️</button></div>`);
  box.innerHTML = arr.join('');
  $$('.icon-btn', box).forEach(b => b.onclick = async () => { S.active.audios = S.active.audios.filter(x => x.key !== b.dataset.k); await blobDB.del(b.dataset.k); save(); drawAudios(); });
}

/* ---- Audio yozish ---- */
let rec = null;
async function toggleRec() {
  if (rec) { rec.mr.stop(); return; }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') return toast('Bu brauzer ovoz yozishni qo‘llamaydi');
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { return toast('Mikrofonga ruxsat berilmadi'); }
  const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm', 'audio/ogg'].find(m => MediaRecorder.isTypeSupported?.(m)) || '';
  const mr = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined); const chunks = [];
  const ac = new (window.AudioContext || window.webkitAudioContext)(); const an = ac.createAnalyser(); an.fftSize = 256; ac.createMediaStreamSource(stream).connect(an);
  rec = { mr, start: Date.now(), stream, ac };
  mr.ondataavailable = e => e.data.size && chunks.push(e.data);
  mr.onstop = async () => {
    stream.getTracks().forEach(t => t.stop()); ac.close(); cancelAnimationFrame(rec.raf); clearInterval(rec.iv);
    const sec = (Date.now() - rec.start) / 1000; rec = null;
    $('#recBtn')?.classList.remove('recording'); if ($('#recBtn')) $('#recBtn').textContent = '🎙️';
    if ($('#recLbl')) $('#recLbl').textContent = 'Ovozli xabar'; if ($('#recTime')) $('#recTime').textContent = 'Bosing va gapiring';
    const cv = $('#wave'); cv?.getContext('2d').clearRect(0, 0, cv.width, cv.height);
    if (sec < 0.7 || !S.active) return toast('Juda qisqa yozuv');
    const blob = new Blob(chunks, { type: mr.mimeType || 'audio/webm' }); const key = 'au_' + uid();
    await blobDB.put(key, blob); S.active.audios.push({ key, sec, at: Date.now() }); save(); drawAudios(); toast('Ovozli xabar saqlandi');
  };
  mr.start(250);
  const b = $('#recBtn'); b.classList.add('recording'); b.textContent = '⏹️'; $('#recLbl').textContent = 'Yozilmoqda… (to‘xtatish uchun bosing)';
  rec.iv = setInterval(() => { const t = $('#recTime'); if (t) t.textContent = fmtDur((Date.now() - rec.start) / 1000).slice(3); if (Date.now() - rec.start > 5 * 60e3) mr.stop(); }, 250);
  const cv = $('#wave'), ctx = cv.getContext('2d'), data = new Uint8Array(an.frequencyBinCount);
  const draw = () => { if (!rec) return; cv.width = cv.clientWidth; an.getByteTimeDomainData(data); ctx.clearRect(0, 0, cv.width, cv.height); const n = 40, w = cv.width / n;
    for (let i = 0; i < n; i++) { const v = Math.abs(data[Math.floor(i * data.length / n)] - 128) / 128; const h = Math.max(3, v * cv.height * 2.2); ctx.fillStyle = '#f39200'; ctx.fillRect(i * w + 1, (cv.height - h) / 2, w - 2, Math.min(h, cv.height)); }
    rec.raf = requestAnimationFrame(draw); };
  draw();
}

function endVisit() {
  const a = S.active; if (!a) return;
  if (rec) return toast('Avval ovoz yozishni to‘xtating');
  const dur = (Date.now() - a.start) / 1000, c = client(a.clientId);
  openSheet(`<h2>⏹️ Tashrifni yakunlash</h2>
    <p><b>${esc(c.name)}</b></p>
    <div class="gps-box"><span class="big">⏱️</span><div><b style="font-size:22px">${fmtDur(dur)}</b><div class="small muted">${fmtTime(a.start)} — ${fmtTime(Date.now())}</div></div></div>
    <ul class="small" style="padding-left:18px;line-height:1.8">
      <li>Natija: <b>${esc(a.result || 'belgilanmagan')}</b></li>
      <li>Buyurtma: <b>${a.orderId ? money(S.orders.find(o => o.id === a.orderId)?.total) : 'yo‘q'}</b></li>
      <li>Rasmlar: <b>${a.photos.length}</b> · Ovozli xabarlar: <b>${a.audios.length}</b> · Izoh: <b>${a.note ? 'bor' : 'yo‘q'}</b></li>
    </ul>
    ${!a.result ? '<div class="debt-box" style="background:var(--orange-soft);color:#b86e00">Suhbat natijasini belgilash tavsiya etiladi</div>' : ''}
    <button class="btn btn-danger btn-block" id="confirmEnd">✅ Tugatish va saqlash</button>
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Davom ettirish</button>`);
  $('#confirmEnd').onclick = () => {
    const end = Date.now();
    S.visits.push({ ...a, end, durationSec: Math.round((end - a.start) / 1000) });
    S.active = null; save(); closeSheet(); updateActiveUI();
    toast(`Tashrif saqlandi · ${fmtMin((end - a.start) / 1000)}`);
    location.hash = '#home'; if (curView === 'home') renderHome();
  };
}

/* ================= Buyurtma ================= */
let ordBrand = 'all', ordCat = 'Barchasi', ordQ = '';
function renderOrder() {
  const el = $('#view-order');
  if (S.active && !S.cart.clientId) S.cart.clientId = S.active.clientId;
  const c = client(S.cart.clientId);
  el.innerHTML = `
    <div class="order-layout">
      <div>
        <div class="card">
          <div class="field" style="margin:0"><label>Mijoz</label>
            <select class="input" id="ordClient"><option value="">— Mijozni tanlang —</option>${S.clients.map(x => `<option value="${x.id}" ${x.id === S.cart.clientId ? 'selected' : ''}>${esc(x.name)} — ${esc(x.address)}</option>`).join('')}</select></div>
          ${c ? `<div class="debt-box ${c.debt > 0 ? '' : 'ok'}" style="margin:12px 0 0">${c.debt > 0 ? '⚠️ Mijoz qarzdorligi: ' + money(c.debt) : '✅ Qarzdorlik yo‘q'}</div>` : ''}
        </div>
        <div class="brand-tabs" id="brandTabs">
          <button data-b="all" class="${ordBrand === 'all' ? 'on' : ''}"><b>Barchasi</b><span>${S.products.length} ta mahsulot</span></button>
          ${BRANDS.map(b => `<button data-b="${b.id}" class="${ordBrand === b.id ? 'on' : ''}" style="--bc:${b.color}"><b>${esc(b.name)}</b><span>${S.products.filter(p => p.brand === b.id).length} ta mahsulot</span></button>`).join('')}
        </div>
        <div class="row" style="margin-bottom:10px">
          <div class="search grow" style="margin:0"><input class="input" id="pq" placeholder="Mahsulot nomi yoki artikul…" value="${esc(ordQ)}"></div>
          <button class="btn btn-navy" id="addProd">＋ Mahsulot</button>
        </div>
        <div class="cat-tabs" id="catTabs"></div>
        <div class="prod-grid" id="pgrid"></div>
      </div>
      <div class="card cart" id="cart"></div>
    </div>`;
  $('#ordClient').onchange = e => { S.cart.clientId = e.target.value || null; save(); renderOrder(); };
  $('#pq').oninput = e => { ordQ = e.target.value.toLowerCase(); drawProducts(); };
  $$('#brandTabs button').forEach(b => b.onclick = () => { ordBrand = b.dataset.b; ordCat = 'Barchasi'; $$('#brandTabs button').forEach(x => x.classList.toggle('on', x === b)); drawProducts(); });
  $('#addProd').onclick = () => openProductEditor(null);
  drawProducts(); drawCart();
}
function drawProducts() {
  const inBrand = S.products.filter(p => ordBrand === 'all' || p.brand === ordBrand);
  const cats = ['Barchasi', ...CATS.filter(k => inBrand.some(p => p.cat === k)), ...[...new Set(inBrand.map(p => p.cat))].filter(k => !CATS.includes(k))];
  if (!cats.includes(ordCat)) ordCat = 'Barchasi';
  $('#catTabs').innerHTML = cats.map(k => `<span class="chip ${k === ordCat ? 'on' : ''}" data-cat="${esc(k)}">${k === 'Barchasi' ? '' : (CAT_ICON[k] || '📦') + ' '}${esc(k)}</span>`).join('');
  $$('#catTabs .chip').forEach(ch => ch.onclick = () => { ordCat = ch.dataset.cat; drawProducts(); });
  const list = inBrand.filter(p => (ordCat === 'Barchasi' || p.cat === ordCat) && (!ordQ || (p.name + ' ' + (p.sku || '')).toLowerCase().includes(ordQ)));
  $('#pgrid').innerHTML = list.map(p => { const q = S.cart.items[p.id] || 0; const br = brandOf(p.brand); return `<div class="prod">
    <div class="pimg-wrap">${pImgHTML(p)}<span class="brand-tag" style="background:${br.color}">${esc(br.id === 'Sanicore' ? 'Sanicore+' : br.name)}</span>${p.promo ? `<span class="badge b-or promo-tag">−${p.promo}%</span>` : ''}<button class="edit-btn" data-edit="${p.id}" title="Tahrirlash">✏️</button></div>
    <div class="nm">${esc(p.name)}</div>${p.sku ? `<div class="small muted">Art.: ${esc(p.sku)}</div>` : ''}<div class="pr">${money(priceOf(p))}${p.promo ? `<span class="old">${money(p.price)}</span>` : ''}</div><div class="small muted">1 ${esc(p.unit)}</div>
    <div class="qty"><button data-d="-1" data-p="${p.id}">−</button><input class="input" type="number" min="0" inputmode="numeric" value="${q}" data-p="${p.id}"><button data-d="1" data-p="${p.id}">＋</button></div></div>`; }).join('') || '<div class="empty">Bu bo‘limda mahsulot yo‘q. “＋ Mahsulot” orqali qo‘shing.</div>';
  $$('#pgrid .qty button').forEach(b => b.onclick = () => setQty(b.dataset.p, (S.cart.items[b.dataset.p] || 0) + +b.dataset.d));
  $$('#pgrid .qty input').forEach(i => i.onchange = () => setQty(i.dataset.p, +i.value));
  $$('#pgrid [data-edit]').forEach(b => b.onclick = () => openProductEditor(b.dataset.edit));
  hydrateImgs($('#pgrid'));
}
function openProductEditor(id) {
  const p = id ? product(id) : { id: null, brand: ordBrand === 'all' ? 'HydroPlast' : ordBrand, cat: ordCat === 'Barchasi' ? 'Quvurlar' : ordCat, name: '', price: '', unit: 'dona', promo: 0, img: '', sku: '' };
  let img = p.img, file = null;
  openSheet(`<h2>${id ? '✏️ Mahsulotni tahrirlash' : '＋ Yangi mahsulot'}</h2>
    <div class="pe-img" id="peImg">${pImgHTML(p, 'pe-pic')}</div>
    <div class="row" style="margin-bottom:12px"><label class="btn btn-sm btn-navy">📷 Rasm yuklash<input type="file" accept="image/*" id="peFile" hidden></label>
      <input class="input grow" id="peUrl" placeholder="yoki rasm havolasi (https://…)" value="${img && !img.startsWith('idb:') ? esc(img) : ''}"></div>
    <div class="field"><label>Bo‘lim (brend)</label><select class="input" id="peBrand">${BRANDS.map(b => `<option value="${b.id}" ${b.id === p.brand ? 'selected' : ''}>${esc(b.name)}</option>`).join('')}</select></div>
    <div class="field"><label>Mahsulot nomi *</label><input class="input" id="peName" value="${esc(p.name)}" placeholder="Masalan: PPR quvur 20 mm PN20"></div>
    <div class="row"><div class="field grow"><label>Kategoriya</label><input class="input" id="peCat" list="catList" value="${esc(p.cat)}"><datalist id="catList">${CATS.map(k => `<option value="${k}">`).join('')}</datalist></div>
      <div class="field grow"><label>Artikul / kod</label><input class="input" id="peSku" value="${esc(p.sku || '')}"></div></div>
    <div class="row"><div class="field grow"><label>Narx (so‘m) *</label><input class="input" id="pePrice" type="number" inputmode="numeric" value="${p.price}"></div>
      <div class="field" style="width:110px"><label>Birlik</label><input class="input" id="peUnit" list="unitList" value="${esc(p.unit)}"><datalist id="unitList"><option value="dona"><option value="metr"><option value="pachka"><option value="komplekt"><option value="quti"></datalist></div>
      <div class="field" style="width:90px"><label>Aksiya %</label><input class="input" id="pePromo" type="number" min="0" max="90" value="${p.promo || 0}"></div></div>
    <button class="btn btn-primary btn-block" id="peSave">✅ Saqlash</button>
    ${id ? '<button class="btn btn-ghost btn-block" id="peDel" style="margin-top:8px;color:var(--bad)">🗑️ Mahsulotni o‘chirish</button>' : ''}
    <button class="btn btn-ghost btn-block" data-close style="margin-top:8px">Bekor qilish</button>`);
  hydrateImgs($('#peImg'));
  const preview = src => { $('#peImg').innerHTML = src ? `<img class="pe-pic" src="${esc(src)}" alt="">` : `<span class="pe-pic pimg-ph">${pIcon(p)}</span>`; };
  $('#peFile').onchange = async e => { const f = e.target.files[0]; if (!f) return; file = await shrink(f); $('#peUrl').value = ''; preview(URL.createObjectURL(file)); };
  $('#peUrl').onchange = e => { file = null; img = e.target.value.trim(); preview(img); };
  $('#peSave').onclick = async () => {
    const name = $('#peName').value.trim(), price = +$('#pePrice').value;
    if (!name) return toast('Mahsulot nomini kiriting'); if (!(price > 0)) return toast('Narxni kiriting');
    if (file) { const k = 'pr_' + uid(); await blobDB.put(k, file); img = 'idb:' + k; }
    const data = { brand: $('#peBrand').value, name, cat: $('#peCat').value.trim() || 'Boshqa', sku: $('#peSku').value.trim(), price, unit: $('#peUnit').value.trim() || 'dona', promo: Math.min(90, Math.max(0, +$('#pePromo').value || 0)), img };
    if (id) Object.assign(product(id), data); else S.products.push({ id: 'p' + uid(), ...data });
    save(); closeSheet(); toast(id ? 'Mahsulot yangilandi' : 'Mahsulot qo‘shildi'); renderOrder();
  };
  const del = $('#peDel'); if (del) del.onclick = () => { if (!confirm(`“${p.name}” o‘chirilsinmi?`)) return; S.products = S.products.filter(x => x.id !== id); delete S.cart.items[id]; save(); closeSheet(); renderOrder(); };
}
function setQty(pid, q) {
  q = Math.max(0, Math.floor(q || 0)); if (q) S.cart.items[pid] = q; else delete S.cart.items[pid];
  save(); const inp = $(`#pgrid input[data-p="${pid}"]`); if (inp) inp.value = q; drawCart();
}
function cartTotals() {
  const lines = Object.entries(S.cart.items).filter(([pid]) => product(pid)).map(([pid, qty]) => { const p = product(pid); return { p, qty, sum: qty * priceOf(p) }; });
  const sub = lines.reduce((s, l) => s + l.sum, 0); const disc = Math.round(sub * (S.cart.discount || 0) / 100);
  return { lines, sub, disc, total: sub - disc };
}
function drawCart() {
  const { lines, sub, disc, total } = cartTotals(); const c = client(S.cart.clientId);
  $('#cart').innerHTML = `<div class="card-h"><h3>🧾 Buyurtma</h3>${lines.length ? '<button class="btn btn-sm btn-ghost" id="clearCart">Tozalash</button>' : ''}</div>
    ${c ? `<div class="small muted" style="margin-bottom:8px">Mijoz: <b style="color:var(--navy)">${esc(c.name)}</b></div>` : '<div class="small" style="color:var(--bad);margin-bottom:8px">Mijoz tanlanmagan</div>'}
    ${lines.length ? lines.map(l => `<div class="cart-line"><span>${pIcon(l.p)} ${esc(l.p.name)}<div class="small" style="color:${brandOf(l.p.brand).color}">${esc(brandOf(l.p.brand).name)}</div><div class="small muted">${l.qty} × ${money(priceOf(l.p))}</div></span><b>${money(l.sum)}</b></div>`).join('') : '<div class="empty small">Savat bo‘sh — mahsulot qo‘shing</div>'}
    <div class="field" style="margin-top:12px"><label>Qo‘shimcha chegirma</label>
      <select class="input" id="discSel">${[0, 2, 3, 5, 7, 10].map(d => `<option value="${d}" ${+S.cart.discount === d ? 'selected' : ''}>${d ? d + '%' : 'Chegirmasiz'}</option>`).join('')}</select></div>
    <div class="tot"><span>Oraliq summa</span><span>${money(sub)}</span></div>
    ${disc ? `<div class="tot" style="color:var(--ok)"><span>Chegirma</span><span>−${money(disc)}</span></div>` : ''}
    <div class="tot big"><span>Jami</span><span>${money(total)}</span></div>
    <div class="field" style="margin-top:10px"><label>To‘lov turi</label><select class="input" id="payType"><option>Naqd</option><option>Plastik karta</option><option>Bank o‘tkazmasi</option><option>Nasiya (qarzga)</option></select></div>
    <button class="btn btn-primary btn-block" id="submitOrder" ${!lines.length || !c ? 'disabled' : ''}>✅ Buyurtmani rasmiylashtirish</button>`;
  $('#discSel').onchange = e => { S.cart.discount = +e.target.value; save(); drawCart(); };
  const cc = $('#clearCart'); if (cc) cc.onclick = () => { S.cart.items = {}; save(); renderOrder(); };
  $('#submitOrder').onclick = () => {
    const pay = $('#payType').value;
    const o = { id: 'o' + uid(), clientId: c.id, items: lines.map(l => ({ pid: l.p.id, qty: l.qty, price: priceOf(l.p) })), discount: S.cart.discount, total, pay, date: Date.now(), agent: S.agent.name, visitId: S.active && S.active.clientId === c.id ? S.active.id : null };
    S.orders.push(o); if (pay.startsWith('Nasiya')) c.debt += total;
    if (S.active && S.active.clientId === c.id) { S.active.orderId = o.id; if (!S.active.result) S.active.result = 'Buyurtma olindi'; }
    S.cart = { clientId: S.cart.clientId, items: {}, discount: 0 }; save();
    toast('Buyurtma qabul qilindi: ' + money(total));
    location.hash = S.active ? '#visit' : '#client/' + c.id;
  };
}

/* ================= Rahbar nazorati ================= */
function renderManager() {
  const el = $('#view-manager');
  const tv = todayVisits(), to = todayOrders();
  const sum = to.reduce((s, o) => s + o.total, 0);
  const avg = tv.length ? tv.reduce((s, v) => s + v.durationSec, 0) / tv.length : 0;
  const plan = S.route.ids.length, done = S.route.ids.filter(visitedToday).length;
  const conv = tv.length ? Math.round(tv.filter(v => v.orderId).length / tv.length * 100) : 0;
  const days = [...Array(7)].map((_, i) => { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - (6 - i)); const k = dayKey(d);
    return { lbl: ['Ya', 'Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh'][d.getDay()], sum: S.orders.filter(o => dayKey(o.date) === k).reduce((s, o) => s + o.total, 0), n: S.visits.filter(v => dayKey(v.start) === k).length }; });
  const mx = Math.max(1, ...days.map(d => d.sum));
  const prodStat = {}; S.orders.forEach(o => o.items.forEach(i => prodStat[i.pid] = (prodStat[i.pid] || 0) + i.qty * i.price));
  const topP = Object.entries(prodStat).sort((a, b) => b[1] - a[1]).slice(0, 5); const topMax = topP[0]?.[1] || 1;
  const needStat = {}; S.visits.forEach(v => (v.needs || []).forEach(n => needStat[n] = (needStat[n] || 0) + 1));
  const compl = S.visits.filter(v => v.complaint).sort((a, b) => b.start - a.start).slice(0, 5);
  const lastSeen = S.agent.at ? fmtTime(S.agent.at) : '—';
  el.innerHTML = `
    <div class="grid g4">
      <div class="stat"><span class="em">🚶</span><div class="lbl">Tashriflar (bugun)</div><div class="val">${tv.length}</div><div class="sub">Reja bajarilishi ${plan ? Math.round(done / plan * 100) : 0}%</div></div>
      <div class="stat"><span class="em">🧾</span><div class="lbl">Buyurtmalar</div><div class="val">${to.length}</div><div class="sub">Konversiya ${conv}%</div></div>
      <div class="stat"><span class="em">💰</span><div class="lbl">Sotuv</div><div class="val" style="font-size:20px">${money(sum)}</div></div>
      <div class="stat"><span class="em">⏱️</span><div class="lbl">O‘rtacha tashrif</div><div class="val">${Math.round(avg / 60)}<small style="font-size:14px"> daq</small></div></div>
    </div>
    <div class="grid g2" style="margin-top:16px">
      <div class="card"><div class="card-h"><h3>📍 Agent qayerda?</h3><span class="badge ${S.active ? 'b-bad' : 'b-navy'}">${S.active ? '● Tashrifda: ' + esc(client(S.active.clientId)?.name) : 'Yo‘lda'}</span></div>
        <div id="mgrMap"></div>
        <div class="small muted" style="margin-top:8px">${esc(S.agent.name)} · oxirgi signal ${lastSeen} ${pos && !pos.real ? '(taxminiy)' : ''}</div></div>
      <div class="card"><div class="card-h"><h3>📈 Haftalik sotuv</h3></div>
        <div class="bar-chart">${days.map(d => `<div class="b"><em>${d.sum ? Math.round(d.sum / 1000) + 'k' : ''}</em><i style="height:${d.sum / mx * 100}%"></i><span>${d.lbl} · ${d.n}</span></div>`).join('')}</div>
        <div class="small muted" style="margin-top:8px">Ustun ostida: kun · tashriflar soni</div>
        <h3 style="font-size:15px;color:var(--navy);margin:18px 0 10px">Bo‘limlar bo‘yicha sotuv</h3>
        ${(() => { const bs = {}; S.orders.forEach(o => o.items.forEach(i => { const b = product(i.pid)?.brand || 'Sanicore'; bs[b] = (bs[b] || 0) + i.qty * i.price; })); const mxB = Math.max(1, ...Object.values(bs));
          return BRANDS.map(b => `<div style="margin-bottom:8px"><div class="row small" style="justify-content:space-between"><span><i class="dot" style="background:${b.color}"></i>${esc(b.name)}</span><b>${money(bs[b.id] || 0)}</b></div><div class="prog"><i style="width:${(bs[b.id] || 0) / mxB * 100}%;background:${b.color}"></i></div></div>`).join(''); })()}
        <h3 style="font-size:15px;color:var(--navy);margin:18px 0 10px">Top mahsulotlar</h3>
        ${topP.map(([pid, s]) => `<div style="margin-bottom:8px"><div class="row small" style="justify-content:space-between"><span>${pIcon(product(pid))} ${esc(pName(pid))}</span><b>${money(s)}</b></div><div class="prog"><i style="width:${s / topMax * 100}%"></i></div></div>`).join('')}
      </div>
    </div>
    <div class="grid g2">
      <div class="card"><div class="card-h"><h3>Bugungi tashriflar jurnali</h3></div>
        ${tv.length ? `<div class="tbl-wrap"><table class="tbl"><tr><th>Vaqt</th><th>Do‘kon</th><th>Davomiyligi</th><th>Natija</th><th style="text-align:right">Buyurtma</th></tr>
        ${tv.slice().reverse().map(v => `<tr><td>${fmtTime(v.start)}–${fmtTime(v.end)}</td><td><a href="#client/${v.clientId}">${esc(client(v.clientId)?.name)}</a>${v.audios?.length ? ' 🎙️' : ''}${v.photos?.length ? ' 📷' : ''}</td><td>${fmtMin(v.durationSec)}</td><td class="small">${esc(v.result || '—')}</td><td style="text-align:right">${v.orderId ? money(S.orders.find(o => o.id === v.orderId)?.total) : '—'}</td></tr>`).join('')}</table></div>` : '<div class="empty">Bugun tashrif yo‘q</div>'}
      </div>
      <div class="card"><div class="card-h"><h3>Mijozlar ehtiyoji va shikoyatlar</h3></div>
        <div class="chip-row" style="margin-bottom:12px">${Object.entries(needStat).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<span class="chip">${esc(k)} · ${n}</span>`).join('') || '<span class="muted small">Ma’lumot yo‘q</span>'}</div>
        ${compl.length ? `<ul class="timeline">${compl.map(v => `<li><span class="tm">${fmtDate(v.start).slice(0, 5)}</span><div><b>${esc(client(v.clientId)?.name)}</b><div class="small">⚠️ ${esc(v.complaint)}</div></div></li>`).join('')}</ul>` : '<div class="small muted">Shikoyatlar yo‘q</div>'}
        <h3 style="font-size:15px;color:var(--navy);margin:18px 0 10px">Eng katta qarzdorlar</h3>
        ${S.clients.filter(c => c.debt > 0).sort((a, b) => b.debt - a.debt).slice(0, 5).map(c => `<div class="row small" style="justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line)"><a href="#client/${c.id}">${esc(c.name)}</a><b style="color:var(--bad)">${money(c.debt)}</b></div>`).join('')}
      </div>
    </div>`;
  if (typeof L !== 'undefined') {
    if (mgrMap) { mgrMap.remove(); mgrMap = null; }
    const p = pos || CENTER;
    mgrMap = L.map('mgrMap').setView([p.lat, p.lng], 13); tiles(mgrMap);
    L.marker([p.lat, p.lng], { icon: L.divIcon({ className: '', html: `<div class="agent-pin">${esc(initials(S.agent.name.replace('Agent: ', '')))}</div>`, iconSize: [40, 40], iconAnchor: [20, 20] }) }).addTo(mgrMap).bindPopup(`<b>${esc(S.agent.name)}</b><br>Oxirgi signal: ${lastSeen}`);
    const track = tv.slice().sort((a, b) => a.start - b.start).map(v => { const c = client(v.clientId); return c && [c.lat, c.lng]; }).filter(Boolean);
    tv.forEach(v => { const c = client(v.clientId); if (c) L.marker([c.lat, c.lng], { icon: pinIcon('#1f9d55', '✓') }).addTo(mgrMap).bindPopup(`<b>${esc(c.name)}</b><br>${fmtTime(v.start)} · ${fmtMin(v.durationSec)}`); });
    if (track.length) { track.push([p.lat, p.lng]); L.polyline(track, { color: '#f39200', weight: 4 }).addTo(mgrMap); }
    setTimeout(() => mgrMap.invalidateSize(), 60);
  }
}

/* ================= Umumiy UI ================= */
function updateActiveUI() {
  const a = S.active, fab = $('#fab');
  $('#activeBar').classList.toggle('hidden', !a || curView === 'visit');
  fab.classList.toggle('in-visit', !!a);
  fab.querySelector('.fab-tx').textContent = a ? 'Tugatish' : 'Shu yerdaman';
  fab.querySelector('.fab-ic').textContent = a ? '⏹️' : '📍';
  if (a) $('#activeBarText').textContent = '🏪 ' + (client(a.clientId)?.name || '');
}
function tick() {
  if (!S.active) return;
  const t = fmtDur((Date.now() - S.active.start) / 1000);
  $$('.js-timer').forEach(x => x.textContent = t); $('#activeBarTimer').textContent = t;
}
function setRole(r) {
  S.role = r; save(); document.body.classList.toggle('role-manager', r === 'manager');
  $$('[data-role]').forEach(b => b.classList.toggle('on', b.dataset.role === r));
  if (r === 'manager') location.hash = '#manager'; else if (curView === 'manager') location.hash = '#home'; else route();
}

document.addEventListener('click', e => {
  const t = e.target.closest('[data-close],.js-checkin,.js-visit-this,.js-order-this,.js-route-toggle,[data-role],[data-fly],[data-up],[data-rm]');
  if (!t) return;
  if (t.matches('[data-close]')) return closeSheet();
  if (t.matches('.js-checkin')) return openCheckin();
  if (t.matches('.js-visit-this')) return openCheckin(t.dataset.id);
  if (t.matches('.js-order-this')) { S.cart.clientId = t.dataset.id; save(); location.hash = '#order'; return; }
  if (t.matches('.js-route-toggle')) { const id = t.dataset.id, i = S.route.ids.indexOf(id); i >= 0 ? S.route.ids.splice(i, 1) : S.route.ids.push(id); save(); toast(i >= 0 ? 'Marshrutdan olindi' : 'Marshrutga qo‘shildi'); return route(); }
  if (t.matches('[data-role]')) return setRole(t.dataset.role);
  if (t.matches('[data-up]')) { const i = +t.dataset.up; if (i > 0) { const a = S.route.ids; [a[i - 1], a[i]] = [a[i], a[i - 1]]; save(); renderMap(); } return; }
  if (t.matches('[data-rm]')) { S.route.ids = S.route.ids.filter(x => x !== t.dataset.rm); save(); renderMap(); return; }
  if (t.matches('[data-fly]')) { const c = client(t.dataset.fly); if (c && map) { map.setView([c.lat, c.lng], 16); layer.eachLayer(m => { const ll = m.getLatLng?.(); if (ll && ll.lat === c.lat && ll.lng === c.lng) m.openPopup(); }); window.scrollTo({ top: 0, behavior: 'smooth' }); } }
});
$('#fab').onclick = () => S.active ? (curView === 'visit' ? endVisit() : (location.hash = '#visit')) : openCheckin();
$('#sheetBg').onclick = closeSheet;
$('#optRoute').onclick = optimizeRoute;
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSheet(); });
window.addEventListener('hashchange', () => { route(); updateActiveUI(); });

$('#agentName').textContent = S.agent.name;
document.body.classList.toggle('role-manager', S.role === 'manager');
$$('#roleSeg [data-role]').forEach(b => b.classList.toggle('on', b.dataset.role === S.role));
setGps('wait', '📡 GPS…'); startGps();
route(); updateActiveUI(); setInterval(tick, 1000);
if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
