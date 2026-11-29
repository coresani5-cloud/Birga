/* UZB Map — O'zbekiston uchun xarita, yo'nalish, taksi, tarjimon, audio gid va tarixiy obidalar.
 * Ma'lumot manbalari (ochiq va ishonchli):
 *  - Xarita, ko'cha, mahalla, uy raqamlari, joylar: OpenStreetMap (Overpass API)   - Qidiruv/manzil: Nominatim
 *  - Mashina/piyoda yo'li: OSRM (internetsiz — o'zimizning A* algoritmi)          - Avtobus/metro: OSM marshrutlari
 *  - Rasmlar va tarix: Vikipediya (Wikimedia — erkin litsenziya)                 - Ob-havo: Open-Meteo
 *  - Tarjima: MyMemory (internet bo'lganda) + tayyor iboralar (internetsiz)       - Ovoz: qurilmaning o'z nutq sintezi
 */
(() => {
'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const LS = {
  get(k, d) { try { const v = localStorage.getItem('uzm_' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('uzm_' + k, JSON.stringify(v)); } catch {} },
};
const D = window.UZ;
const detectLang = () => { const n = (navigator.language || 'uz').slice(0, 2); return LANGS.some(l => l[0] === n) ? n : 'uz'; };
const S = {
  lang: LS.get('lang', detectLang()), city: LS.get('city', 'tashkent'), view: 'home', cat: null, mode: 'car',
  from: null, to: null, pick: null, saved: LS.get('saved', []), me: null, siteFilter: null,
  audioAuto: LS.get('audioAuto', false), layer: LS.get('layer', 'voyager'), trDir: 'to',
};
const t = k => (I18N[S.lang] && I18N[S.lang][k]) || I18N.en[k] || k;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const cityById = id => D.cities.find(c => c.id === id);
const city = () => cityById(S.city) || D.cities[0];
const regionOf = c => D.regions.find(r => r.id === c.r) || D.regions[0];
const nameL = o => o[S.lang] || (S.lang === 'uz' ? o.uz : o.en);
const cname = c => nameL(c);
const ctag = c => c.tag ? (S.lang === 'uz' ? c.tag[0] : c.tag[1]) : nameL(regionOf(c));
const siteQ = s => s.w || (s.en + ' ' + (cityById(s.city)?.en || ''));
const sname = s => { if (S.lang === 'uz') return s.uz; const w = WC[siteQ(s) + '|' + S.lang]; return w && w.lang === S.lang && S.lang !== 'en' ? w.title : s.en; };
const sdesc = s => (S.lang === 'uz' ? s.d[0] : s.d[1]);
const siteId = s => 'site:' + s.city + ':' + s.en;
const dist = (a, b) => { const R = 6371e3, r = Math.PI / 180, dLa = (b[0] - a[0]) * r, dLo = (b[1] - a[1]) * r; const x = Math.sin(dLa / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLo / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); };
const fmtD = m => m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km';
const fmtT = s => { const m = Math.max(1, Math.round(s / 60)); return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min'; };
const fmtN = n => new Intl.NumberFormat('ru-RU').format(n);
const tel = n => String(n).replace(/[^\d+]/g, '');
const online = () => navigator.onLine !== false && !S.forceOff;
let toastT;
function toast(m, ms = 2600) { const el = $('#toast'); el.textContent = m; el.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => el.hidden = true, ms); }
const fetchJ = (u, o) => fetch(u, o).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });

/* ---------- SVG belgilar ---------- */
const IC = {  // Lucide ikonkalari (ISC litsenziya, lucide.dev), ingichka chiziq
  home: '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8" /><path d="M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />',
  compass: '<path d="m16.24 7.76-1.804 5.411a2 2 0 0 1-1.265 1.265L7.76 16.24l1.804-5.411a2 2 0 0 1 1.265-1.265z" /><circle cx="12" cy="12" r="10" />',
  nav: '<polygon points="3 11 22 2 13 21 11 13 3 11" />',
  landmark: '<line x1="3" x2="21" y1="22" y2="22" /><line x1="6" x2="6" y1="18" y2="11" /><line x1="10" x2="10" y1="18" y2="11" /><line x1="14" x2="14" y1="18" y2="11" /><line x1="18" x2="18" y1="18" y2="11" /><polygon points="12 2 20 7 4 7" />',
  heart: '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" />',
  phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />',
  car: '<path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2" /><circle cx="7" cy="17" r="2" /><path d="M9 17h6" /><circle cx="17" cy="17" r="2" />',
  lang: '<circle cx="12" cy="12" r="10" /><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20" /><path d="M2 12h20" />',
  pin: '<path d="M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0" /><circle cx="12" cy="10" r="3" />',
  arrow: '<path d="M5 12h14" /><path d="m12 5 7 7-7 7" />',
  chev: '<path d="m9 18 6-6-6-6" />',
  locate: '<line x1="2" x2="5" y1="12" y2="12" /><line x1="19" x2="22" y1="12" y2="12" /><line x1="12" x2="12" y1="2" y2="5" /><line x1="12" x2="12" y1="19" y2="22" /><circle cx="12" cy="12" r="7" /><circle cx="12" cy="12" r="3" />',
  layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z" /><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65" /><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65" />',
  tr: '<path d="m5 8 6 6" /><path d="m4 14 6-6 2-3" /><path d="M2 5h12" /><path d="M7 2h1" /><path d="m22 22-5-10-5 10" /><path d="M14 18h6" />',
  dl: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" x2="12" y1="15" y2="3" />',
  train: '<path d="M8 3.1V7a4 4 0 0 0 8 0V3.1" /><path d="m9 15-1-1" /><path d="m15 15 1-1" /><path d="M9 19c-2.8 0-5-2.2-5-5v-4a8 8 0 0 1 16 0v4c0 2.8-2.2 5-5 5Z" /><path d="m8 19-2 3" /><path d="m16 19 2 3" />',
  head: '<path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3" />',
  mic: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" x2="12" y1="19" y2="22" />',
  vol: '<path d="M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z" /><path d="M16 9a5 5 0 0 1 0 6" /><path d="M19.364 18.364a9 9 0 0 0 0-12.728" />',
  mapf: '<path d="M14.106 5.553a2 2 0 0 0 1.788 0l3.659-1.83A1 1 0 0 1 21 4.619v12.764a1 1 0 0 1-.553.894l-4.553 2.277a2 2 0 0 1-1.788 0l-4.212-2.106a2 2 0 0 0-1.788 0l-3.659 1.83A1 1 0 0 1 3 19.381V6.618a1 1 0 0 1 .553-.894l4.553-2.277a2 2 0 0 1 1.788 0z" /><path d="M15 5.764v15" /><path d="M9 3.236v15" />',
  headset: '<path d="M3 11h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5Zm0 0a9 9 0 1 1 18 0m0 0v5a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3Z" /><path d="M21 16v2a4 4 0 0 1-4 4h-5" />',
  cal: '<path d="M8 2v4" /><path d="M16 2v4" /><rect width="18" height="18" x="3" y="4" rx="2" /><path d="M3 10h18" /><path d="M8 14h.01" /><path d="M12 14h.01" /><path d="M16 14h.01" /><path d="M8 18h.01" /><path d="M12 18h.01" /><path d="M16 18h.01" />',
  ticket: '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z" /><path d="M13 5v2" /><path d="M13 17v2" /><path d="M13 11v2" />',
  user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" />',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M22 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />',
};
const svg = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round">${IC[k] || ''}</svg>`;
const ic = k => `<i data-ic="${k}">${svg(k)}</i>`;
function paintIcons(root = document) { root.querySelectorAll('i[data-ic]').forEach(el => { if (!el.firstChild) el.innerHTML = svg(el.dataset.ic); }); }

/* ---------- Vikipediya: rasm + ma'lumot (tanlangan tilda) ---------- */
const WC = LS.get('wiki2', {});
let wSaveT; const wSave = () => { clearTimeout(wSaveT); wSaveT = setTimeout(() => LS.set('wiki2', WC), 800); };
const wInflight = {};
function wiki(q, lang = S.lang, long = false) {
  const key = q + '|' + lang + (long ? '|L' : '');
  if (WC[key]) return Promise.resolve(WC[key]);
  if (!long && WC[key + '|L']) return Promise.resolve(WC[key + '|L']);
  if (!online()) return Promise.resolve(null);
  if (wInflight[key]) return wInflight[key];
  const ex = long ? {} : { exsentences: '4' };
  return wInflight[key] = (async () => {
    const p = new URLSearchParams({ action: 'query', format: 'json', origin: '*', generator: 'search', gsrsearch: q, gsrlimit: '1',
      prop: 'pageimages|extracts|info' + (lang !== 'en' ? '|langlinks' : ''), piprop: 'thumbnail|original', pithumbsize: '900',
      exintro: '1', explaintext: '1', inprop: 'url', ...ex });
    if (lang !== 'en') p.set('lllang', lang);
    const r = await fetchJ('https://en.wikipedia.org/w/api.php?' + p);
    const pg = r.query && Object.values(r.query.pages)[0];
    if (!pg) return null;
    const o = { img: pg.thumbnail?.source || null, big: pg.original?.source || null, title: pg.title, text: pg.extract || '', url: pg.fullurl, lang: 'en', en: pg.extract || '' };
    const ll = pg.langlinks && pg.langlinks[0];
    if (lang !== 'en' && ll) {
      try {
        const r2 = await fetchJ(`https://${lang}.wikipedia.org/w/api.php?` + new URLSearchParams({ action: 'query', format: 'json', origin: '*', prop: 'extracts|info', exintro: '1', explaintext: '1', inprop: 'url', redirects: '1', titles: ll['*'], ...ex }));
        const p2 = r2.query && Object.values(r2.query.pages)[0];
        if (p2 && p2.extract) Object.assign(o, { title: p2.title, text: p2.extract, url: p2.fullurl, lang });
      } catch {}
    }
    WC[key] = o; wSave(); return o;
  })().catch(() => null).finally(() => delete wInflight[key]);
}
function setImg(img, q, big) {
  if (!img) return;
  img.classList.remove('ld');
  wiki(q).then(o => { const src = o && (big ? (o.img || o.big) : o.img); if (!src) return; img.onload = () => img.classList.add('ld'); img.src = src; if (img.complete) img.classList.add('ld'); });
}

/* ---------- Til ---------- */
function applyLang() {
  const L = LANGS.find(l => l[0] === S.lang) || LANGS[0];
  document.documentElement.lang = S.lang;
  document.documentElement.dir = S.lang === 'ar' ? 'rtl' : 'ltr';
  $('#langBtn').innerHTML = `<span>${L[2]}</span> ${L[0].toUpperCase()}`;
  $$('[data-t]').forEach(el => el.textContent = t(el.dataset.t));
  $$('[data-ph]').forEach(el => el.placeholder = t(el.dataset.ph));
  $('#langMenu').innerHTML = LANGS.map(l => `<button data-l="${l[0]}" class="${l[0] === S.lang ? 'on' : ''}">${l[2]} ${l[1]}</button>`).join('');
  fillCitySel(); renderCats(); renderAll();
}
$('#langBtn').onclick = e => { e.stopPropagation(); $('#langMenu').hidden = !$('#langMenu').hidden; };
$('#langMenu').onclick = e => { const b = e.target.closest('[data-l]'); if (!b) return; S.lang = b.dataset.l; LS.set('lang', S.lang); $('#langMenu').hidden = true; applyLang(); };
document.addEventListener('click', e => {
  if (!e.target.closest('.langwrap')) $('#langMenu').hidden = true;
  if (!e.target.closest('.search')) $('#sugg').hidden = true;
  if (!e.target.closest('.lywrap')) $('#lyMenu').hidden = true;
});

/* ---------- Shahar / viloyat ---------- */
function fillCitySel() {
  const opts = D.regions.map(r => `<optgroup label="${esc(nameL(r))}">` + D.cities.filter(c => c.r === r.id).map(c => `<option value="${c.id}" ${c.id === S.city ? 'selected' : ''}>${esc(cname(c))}</option>`).join('') + '</optgroup>').join('');
  $('#citySel').innerHTML = opts; $('#citySel2').innerHTML = opts;
}
function setCity(id, fly = true) {
  if (!cityById(id)) return;
  const changed = id !== S.city;
  S.city = id; LS.set('city', id); S.siteFilter = id;
  $('#citySel').value = id; $('#citySel2').value = id;
  if (map && fly) map.setView(city().c, city().z);
  if (changed || fly) renderAll();
}
$('#citySel').onchange = e => setCity(e.target.value);
$('#citySel2').onchange = e => setCity(e.target.value);
const nearestCity = p => D.cities.map(c => [c, dist(p, c.c)]).sort((a, b) => a[1] - b[1])[0];

/* ---------- Ko'rinishlar ---------- */
function go(v) {
  if (v === 'route') { go('map'); tab('route'); if (!S.from && S.me) setFrom(S.me, t('myLocation')); return; }
  if (v === 'sos') { go('map'); tab('sos'); $$('.nv').forEach(b => b.classList.remove('on')); return; }
  if (v === 'tickets') { go('map'); tab('inter'); $$('.nv').forEach(b => b.classList.toggle('on', b.dataset.go === 'tickets')); return; }
  S.view = v; document.body.dataset.view = v; $('#top').classList.toggle('solid', v !== 'home' && v !== 'map' ? ($('#' + v)?.scrollTop > 30) : false);
  $$('.nv').forEach(b => b.classList.toggle('on', b.dataset.go === v));
  if (v === 'map') { initMap(); setTimeout(() => map.invalidateSize(), 50); }
  if (v === 'sites') renderSites();
  if (v === 'saved') renderSaved();
  if (v === 'tr') renderTr();
  if (v === 'plan') renderPlan();
  if (v === 'profile') renderProfile();
}
document.addEventListener('click', e => { const b = e.target.closest('[data-go]'); if (b) { e.preventDefault(); go(b.dataset.go); } });
$('#sosTop').onclick = () => { go('map'); tab('sos'); };
$('#fOpen').onclick = () => go('map');

/* ---------- Bosh sahifa ---------- */
/* Ilova orqa foni: shaharning sifatli fotolari (Wikimedia Commons), joylashuvga qarab almashadi */
const BGW = (Math.max(screen.width, screen.height) * (devicePixelRatio || 1)) > 1500 ? 1920 : 1280;
const BGC = LS.get('bg3', {});
const stripTags = s => String(s || '').replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
async function commons(params) {
  const p = new URLSearchParams({ action: 'query', format: 'json', origin: '*', prop: 'imageinfo', iiprop: 'url|size|extmetadata',
    iiextmetadatafilter: 'Artist|LicenseShortName', iiurlwidth: String(BGW), ...params });
  const r = await fetchJ('https://commons.wikimedia.org/w/api.php?' + p);
  return Object.values((r.query && r.query.pages) || {}).sort((a, b) => (a.index || 0) - (b.index || 0)).map(pg => {
    const ii = pg.imageinfo && pg.imageinfo[0]; if (!ii) return null;
    const m = ii.extmetadata || {};
    return { file: pg.title.replace(/^File:/, ''), src: ii.thumburl || ii.url, w: ii.width, h: ii.height, page: ii.descriptionurl, title: pg.title.replace(/^File:/, '').replace(/\.[a-z]+$/i, '').replace(/_/g, ' '),
      by: stripTags(m.Artist && m.Artist.value).slice(0, 40), lic: stripTags(m.LicenseShortName && m.LicenseShortName.value) };
  }).filter(o => o && o.src && o.w >= 1400 && o.w / o.h >= 0.6 && o.w / o.h <= 3.4);
}
async function cityPhotos(c) {
  const hit = BGC[c.id]; if (hit && Date.now() - hit.t < 7 * 864e5 && hit.l.length) return hit.l;
  if (!online()) return hit ? hit.l : [];
  let cfg = (D.bg && D.bg[c.id]) || {}; if (cfg.same) cfg = D.bg[cfg.same] || {};
  const seen = new Set(), out = [];
  const add = l => l.forEach(o => { if (!seen.has(o.page)) { seen.add(o.page); out.push(o); } });
  // 1) qo'lda tanlangan fotolar (tartibi saqlanadi)
  try { if (cfg.f && cfg.f.length) { const l = await commons({ titles: cfg.f.map(f => 'File:' + f).join('|') }), ix = o => { const i = cfg.f.indexOf(o.file); return i < 0 ? 99 : i; }; add(l.sort((a, b) => ix(a) - ix(b))); } } catch {}
  // 2) kam bo'lsa — obida kategoriyasidan landshaft fotolar
  for (const cat of (cfg.c || [])) {
    if (out.length >= 6) break;
    try { add((await commons({ generator: 'categorymembers', gcmtype: 'file', gcmtitle: 'Category:' + cat, gcmlimit: '40' })).filter(o => o.w / o.h >= 1.25 && o.w / o.h <= 2.6).slice(0, 6 - out.length)); } catch {}
  }
  const l = out.slice(0, 12);
  if (l.length) { BGC[c.id] = { t: Date.now(), l }; LS.set('bg3', BGC); }
  return l;
}
let heroIdx = 0, heroT, heroList = [], heroFlip = false, heroCity = null;
async function startHero() {
  const c = city(); if (heroCity === c.id && heroList.length) return;
  heroCity = c.id; clearInterval(heroT); heroList = []; heroIdx = 0;
  let l = await cityPhotos(c).catch(() => []);
  if (c.id !== S.city) return;
  if (!l.length) {  // zaxira: Vikipediya maqolalari rasmlari
    const r = regionOf(c), qs = [...new Set([c.hero || (c.en + ' Uzbekistan'), ...r.hero, ...D.sites.filter(s => s.city === c.id).map(siteQ)])];
    l = (await Promise.all(qs.slice(0, 6).map(q => wiki(q).catch(() => null)))).filter(o => o && (o.big || o.img))
      .map(o => ({ src: o.big || o.img, title: o.title, page: o.url, by: '', lic: '' }));
  }
  heroList = l;
  if (window.innerWidth < 700) heroList = [...l.filter(o => o.h > o.w), ...l.filter(o => !(o.h > o.w))];  // telefonda tik fotolar oldinda
  showHero();
  heroT = setInterval(() => { if (document.hidden || !heroList.length) return; heroIdx = (heroIdx + 1) % heroList.length; showHero(); }, 10000);
}
function showHero(tries = 0) {
  const o = heroList[heroIdx]; if (!o) return;
  const im = new Image();
  im.onerror = () => { if (tries < heroList.length) { heroIdx = (heroIdx + 1) % heroList.length; showHero(tries + 1); } };
  im.onload = () => {
    heroFlip = !heroFlip; const on = $(heroFlip ? '.hb.a' : '.hb.b'), off = $(heroFlip ? '.hb.b' : '.hb.a');
    on.style.backgroundImage = `url("${o.src}")`; on.classList.add('on'); off.classList.remove('on');
    const cap = $('#heroCap');
    cap.innerHTML = `📷 ${esc(o.title)}${o.by ? ' · ' + esc(o.by) : ''}${o.lic ? ' · ' + esc(o.lic) : ''} · <a href="${esc(o.page || 'https://commons.wikimedia.org')}" target="_blank" rel="noopener">Wikimedia</a>`;
    // keyingi rasmni oldindan yuklab qo'yish
    const nx = heroList[(heroIdx + 1) % heroList.length]; if (nx && nx !== o) { const p = new Image(); p.src = nx.src; }
  };
  im.src = o.src;
}
function renderHome() {
  const c = city(), sites = D.sites.filter(s => s.city === c.id), r = regionOf(c);
  $('#fCity').textContent = cname(c); $('#fTag').textContent = ctag(c);
  $('#fReg').textContent = nameL(r);
  $('#fSites').textContent = sites.length; $('#fLoc').textContent = cname(c) + ', ' + t('country');
  $('#fTaxiL').textContent = 'uz · ru';
  $('#signCity').textContent = cname(c).toUpperCase(); $('#signTag').textContent = ctag(c);
  setImg($('#fImg'), sites[0] ? siteQ(sites[0]) : (c.hero || r.hero[0]), true);
  startHero(); renderWeather(); renderCountry(); renderNear(); renderTrip(); renderPop(); renderQuick(); renderOffCard();
}
const WMO = c => c === 0 ? '☀️' : c <= 2 ? '🌤️' : c === 3 ? '☁️' : c <= 48 ? '🌫️' : c <= 57 ? '🌦️' : c <= 67 ? '🌧️' : c <= 77 ? '🌨️' : c <= 82 ? '🌧️' : c <= 86 ? '🌨️' : '⛈️';
async function renderWeather() {
  const c = city(); $('#wCity').textContent = cname(c);
  const now = new Date();
  $('#wDate').textContent = S.lang === 'uz'
    ? ['Yak', 'Dush', 'Sesh', 'Chor', 'Pay', 'Jum', 'Shan'][now.getDay()] + ', ' + now.getDate() + '-' + ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'][now.getMonth()]
    : new Intl.DateTimeFormat(S.lang, { weekday: 'short', day: 'numeric', month: 'short' }).format(now);
  const key = 'wx_' + c.id; let r = null;
  try {
    if (!online()) throw 0;
    r = await fetchJ(`https://api.open-meteo.com/v1/forecast?latitude=${c.c[0]}&longitude=${c.c[1]}&current=temperature_2m,weather_code,is_day&hourly=temperature_2m,weather_code&forecast_days=2&timezone=auto`);
    LS.set(key, r);
  } catch { r = LS.get(key, null); }
  if (!r || c.id !== S.city) { $('#wD').textContent = ''; return; }
  $('#wIc').textContent = r.current.is_day ? WMO(r.current.weather_code) : (r.current.weather_code <= 1 ? '🌙' : WMO(r.current.weather_code));
  $('#wT').textContent = Math.round(r.current.temperature_2m) + '°';
  $('#wD').textContent = t('now');
  const i0 = Math.max(0, r.hourly.time.indexOf(r.current.time.slice(0, 13) + ':00'));
  $('#wH').innerHTML = [0, 3, 6, 9, 12].map(k => { const i = i0 + k; if (i >= r.hourly.time.length) return ''; const h = +r.hourly.time[i].slice(11, 13);
    return `<div><small>${k ? String(h).padStart(2, '0') + ':00' : esc(t('now'))}</small><span>${(h < 6 || h >= 20) && r.hourly.weather_code[i] <= 1 ? '🌙' : WMO(r.hourly.weather_code[i])}</span><b>${Math.round(r.hourly.temperature_2m[i])}°</b></div>`; }).join('');
}
// O'zbekiston xaritasi (stilizatsiya): chegara Natural Earth (world-atlas), shaharlar — rasmli belgilar
let UZGEO = null;
async function uzShape() {
  if (UZGEO) return UZGEO;
  const cached = LS.get('uzgeo', null); if (cached) return UZGEO = cached;
  const topo = await fetchJ('https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-50m.json');
  const f = topojson.feature(topo, topo.objects.countries).features.find(x => x.id === '860');
  const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
  UZGEO = polys.map(p => p[0].map(([x, y]) => [+x.toFixed(3), +y.toFixed(3)]));
  LS.set('uzgeo', UZGEO); return UZGEO;
}
async function renderCountry() {
  const box = $('#uzmap');
  const W = 600, H = 340, x0 = 55.9, x1 = 73.3, y0 = 45.7, y1 = 37.1, k = Math.cos(41 * Math.PI / 180);
  const sx = W / ((x1 - x0) * k), sy = H / (y0 - y1), s = Math.min(sx, sy);
  const P = (lo, la) => [((lo - x0) * k * s + (W - (x1 - x0) * k * s) / 2).toFixed(1), ((y0 - la) * s).toFixed(1)];
  let shape = '';
  try { const g = typeof topojson !== 'undefined' ? await uzShape() : null; if (g) shape = g.map(r => `<path d="M${r.map(([a, b]) => P(a, b).join(',')).join('L')}Z"/>`).join(''); } catch {}
  const big = ['tashkent', 'samarkand', 'bukhara', 'khiva', 'nukus', 'fergana', 'andijan', 'namangan', 'karshi', 'termez', 'navoi', 'jizzakh', 'gulistan'];
  const silk = ['khiva', 'bukhara', 'samarkand', 'tashkent', 'kokand', 'fergana'].map(id => P(cityById(id).c[1], cityById(id).c[0]).join(',')).join(' ');
  const lbl = ['tashkent', 'samarkand', 'bukhara', 'khiva', 'nukus', 'fergana', 'termez', 'karshi'];
  if (!big.includes(S.city)) big.push(S.city);
  const pins = big.map(id => { const c = cityById(id), [x, y] = P(c.c[1], c.c[0]), on = id === S.city;
    return `<g class="cpin${on ? ' on' : ''}" data-city="${id}" transform="translate(${x},${y})"><title>${esc(cname(c))}</title><circle r="${on ? 9 : 5}"/>${on ? '<circle class="pulse" r="9"/>' : ''}${on || lbl.includes(id) ? `<text y="${on ? -14 : -9}">${esc(cname(c))}</text>` : ''}</g>`; }).join('');
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('countryMap'))}"><defs><linearGradient id="uzg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#cfe6df"/><stop offset="1" stop-color="#a9d2c7"/></linearGradient><filter id="sh" x="-5%" y="-5%" width="110%" height="120%"><feDropShadow dx="0" dy="4" stdDeviation="5" flood-color="#1f6f66" flood-opacity=".25"/></filter></defs>
    <g class="land" filter="url(#sh)">${shape || '<rect x="40" y="40" width="520" height="260" rx="40"/>'}</g>
    <polyline class="silk" points="${silk}"/>${pins}</svg>`;
  // Rasmli belgilar (rasmdagi "Island map" kabi): joriy shahar + mashhur shaharlar
  const photo = [S.city, ...['samarkand', 'bukhara', 'khiva', 'tashkent'].filter(x => x !== S.city)].slice(0, 4);
  box.insertAdjacentHTML('beforeend', photo.map(id => { const c = cityById(id), [x, y] = P(c.c[1], c.c[0]), s0 = D.sites.find(z => z.city === id);
    return `<button class="ppin${id === S.city ? ' on' : ''}" data-city="${id}" style="left:${(x / W * 100).toFixed(1)}%;top:${(y / H * 100).toFixed(1)}%"><span class="pim"><img alt="" ${s0 ? `data-q="${esc(siteQ(s0))}"` : `data-q="${esc(c.hero || c.en + ' Uzbekistan')}"`}></span><span class="plb">${svg('pin')}${esc(cname(c))}</span></button>`; }).join(''));
  box.querySelectorAll('img[data-q]').forEach(im => setImg(im, im.dataset.q));
  box.querySelectorAll('[data-city]').forEach(g => g.onclick = e => { e.stopPropagation(); setCity(g.dataset.city, false); });
  $('#mapLoc').onclick = () => locate(me => { const [c, d] = nearestCity([me.lat, me.lon]); if (d < 60000) setCity(c.id, false); toast('📍 ' + t('youAreIn') + ' ' + cname(c)); });
}
function renderNear() {
  const c = city(), ref = S.me ? [S.me.lat, S.me.lon] : c.c;
  const [s, d] = D.sites.map(s => [s, dist(ref, s.c)]).sort((a, b) => a[1] - b[1])[0] || [];
  if (!s) { $('#near').hidden = true; return; }
  $('#near').hidden = false;
  $('#nBody').innerHTML = `<div class="nb"><img alt=""></div><div class="ninfo"><b>${esc(sname(s))}</b>
    <small>${ic('pin')}${esc(cname(cityById(s.city)))}</small><small>${ic('nav')}${fmtD(d)}${s.y ? ' · ' + esc(s.y) : ''}</small>
    <small>${ic('head')}${esc(t('audioGuide'))}</small></div><span class="chev">${svg('chev')}</span>`;
  setImg($('#nBody img'), siteQ(s)); $('#nBody').onclick = () => openSite(s);
}
function siteCard(s, cls = 'pc') {
  const on = S.saved.some(x => x.id === siteId(s));
  const sub = (cls === 'pc' ? '' : ic('pin')) + `${esc(cname(cityById(s.city)))}${s.y ? ' · ' + esc(s.y) : ''}`;
  return `<div class="${cls}" data-site="${esc(siteId(s))}"><div class="im"><img alt="" data-q="${esc(siteQ(s))}"></div>
    <button class="heart ${on ? 'on' : ''}" data-save="${esc(siteId(s))}" aria-label="save">${svg('heart')}</button>
    <span class="aud">${svg('head')}</span>
    <div class="tx"><b>${esc(sname(s))}</b><small>${sub}</small>${cls === 'sc' ? `<p>${esc(sdesc(s))}</p>` : ''}</div></div>`;
}
function hookCards(root) {
  root.querySelectorAll('img[data-q]').forEach(im => setImg(im, im.dataset.q));
  root.querySelectorAll('[data-site]').forEach(el => el.onclick = e => {
    if (e.target.closest('[data-save]')) return;
    const s = D.sites.find(x => siteId(x) === el.dataset.site); if (s) openSite(s);
  });
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-save]'); if (!b) return; e.stopPropagation();
  const s = D.sites.find(x => siteId(x) === b.dataset.save);
  if (s) toggleSave({ id: siteId(s), name: s.en, uz: s.uz, lat: s.c[0], lon: s.c[1], kind: 'site' });
  $$(`[data-save="${CSS.escape(b.dataset.save)}"]`).forEach(x => x.classList.toggle('on', S.saved.some(y => y.id === b.dataset.save)));
});
function renderPop() {
  const c = city(); let list = D.sites.filter(s => s.city === c.id);
  if (list.length < 4) list = list.concat(D.sites.filter(s => s.city !== c.id).sort((a, b) => dist(c.c, a.c) - dist(c.c, b.c)).slice(0, 8 - list.length));
  $('#pRow').innerHTML = list.map(s => siteCard(s)).join(''); hookCards($('#pRow'));
}
const QUICK = ['history', 'museum', 'attract', 'park', 'food', 'hotel', 'bank', 'hospital', 'pharmacy', 'taxi', 'metro', 'fuel', 'mahalla', 'bus'];
function renderQuick() {
  $('#qRow').innerHTML = QUICK.filter(k => k !== 'metro' || city().metro).map(k => `<button class="qb" data-q="${k}"><span style="background:${CATS[k].col}1f;color:${CATS[k].col}">${CATS[k].ic}</span>${esc(t(k))}</button>`).join('') +
    `<button class="qb" data-x="inter"><span style="background:#3d6fb61f">🚆</span>${esc(t('intercity'))}</button><button class="qb" data-go="tr"><span style="background:#8e44ad1f">🗣️</span>${esc(t('trNav'))}</button>`;
  $('#qRow').onclick = e => {
    const x = e.target.closest('[data-x]'); if (x) { go('map'); tab('inter'); return; }
    const b = e.target.closest('[data-q]'); if (!b) return; go('map'); map.setView(S.me && dist([S.me.lat, S.me.lon], city().c) < 30000 ? [S.me.lat, S.me.lon] : city().c, 15); setCat(b.dataset.q);
  };
}
function renderOffCard() {
  const m = Off.list(), c = city(), has = Off.covering(c.c[0], c.c[1]).length;
  $('#offCard').innerHTML = `<div class="chead"><h3>${ic('dl')} ${esc(t('offTitle'))}</h3>${has ? `<span class="okb">✓ ${esc(t('downloaded'))}</span>` : ''}</div>
    <p class="note">${esc(t('offDesc'))}</p>
    <div class="frow"><button class="pill" id="offGo">${ic('dl')}<span>${esc(t('dlCity'))}: ${esc(cname(c))}</span></button>${m.length ? `<span class="note">${m.length} · ${m.reduce((a, x) => a + (+x.mb || 0), 0).toFixed(1)} MB</span>` : ''}</div>`;
  $('#offGo').onclick = () => { go('map'); tab('off'); };
}

/* ---------- Obida oynasi + audio gid ---------- */
function openSite(s) {
  const c = cityById(s.city), on = S.saved.some(x => x.id === siteId(s));
  $('#modal').hidden = false; setImg($('#mImg'), siteQ(s), true);
  $('#mBody').innerHTML = `<h2>${esc(sname(s))}</h2><div class="sub">${esc(cname(c))}${s.y ? ' · ' + esc(s.y) : ''}${S.me ? ' · ' + fmtD(dist([S.me.lat, S.me.lon], s.c)) : ''}</div>
    <button class="audiob" id="mAudio">${ic('head')}<span><b>${esc(t('audioGuide'))}</b><small>${esc((LANGS.find(l => l[0] === S.lang) || [])[1] || '')}</small></span><em>▶</em></button>
    <p>${esc(sdesc(s))}</p><div class="wk" id="wk"><small>${esc(t('fromWiki'))}</small>${esc(t('loading'))}</div>
    <div class="rmodes">${[['foot', '🚶', 'walk'], ['car', '🚗', 'car'], ['bus', '🚌', 'busMode'], ['taxi', '🚕', 'taxiMode']].map(([m, e, k]) => `<button data-rm="${m}"><span>${e}</span>${esc(t(k))}</button>`).join('')}</div>
    <div class="acts" style="margin-top:12px"><button class="btn ${on ? 'call' : ''}" data-save="${esc(siteId(s))}">♡ ${esc(t('save'))}</button>
    <button class="btn call" id="mPlan">📅 ${esc(t('addPlan'))}</button><button class="btn" id="mShow">🗺️ ${esc(t('openMap'))}</button><button class="btn" id="mDrv">🚕 ${esc(t('showDriver'))}</button></div>`;
  wiki(siteQ(s), S.lang, true).then(o => { const el = $('#wk'); if (!el) return; el.innerHTML = o && o.text ? `<small>${esc(t('fromWiki'))}</small>${esc(o.text.length > 900 ? o.text.slice(0, 900) + '…' : o.text)} <a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(t('details'))} ›</a>` : `<small>${esc(t('fromWiki'))}</small>—`; });
  $('#mBody').querySelectorAll('[data-rm]').forEach(b => b.onclick = () => { closeModal(); routeTo({ lat: s.c[0], lon: s.c[1], label: sname(s) }, b.dataset.rm); });
  $('#mShow').onclick = () => { closeModal(); go('map'); map.setView(s.c, 17); L.popup().setLatLng(s.c).setContent(`<b>${esc(sname(s))}</b>`).openOn(map); };
  $('#mDrv').onclick = () => { closeModal(); S.to = { lat: s.c[0], lon: s.c[1], label: sname(s), uzName: s.uz }; go('tr'); };
  $('#mAudio').onclick = () => playGuide(s);
  $('#mPlan').onclick = () => addPlan(s);
}
const closeModal = () => $('#modal').hidden = true;
$('#mClose').onclick = closeModal;
$('#modal').onclick = e => { if (e.target.id === 'modal') closeModal(); };
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

// Nutq sintezi (qurilmaning o'zida — internetsiz ham ishlaydi)
const BCP = { uz: 'uz-UZ', en: 'en-US', ru: 'ru-RU', zh: 'zh-CN', es: 'es-ES', ar: 'ar-SA', hi: 'hi-IN', fr: 'fr-FR', de: 'de-DE', tr: 'tr-TR', ja: 'ja-JP' };
const voiceFor = l => { const vs = (speechSynthesis.getVoices && speechSynthesis.getVoices()) || []; return vs.find(v => v.lang && v.lang.toLowerCase().startsWith(l)) || null; };
if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {};
function speak(text, l, onend) {
  if (!window.speechSynthesis) { toast(t('error')); return false; }
  speechSynthesis.cancel();
  const v = voiceFor(l); if (!v && l !== 'en') return false;
  // Uzun matnni gaplarga bo'lib o'qiymiz (ba'zi brauzerlar uzun matnni kesib qo'yadi)
  const parts = String(text).match(/[^.!?。！？]+[.!?。！？]?/g) || [text];
  parts.forEach((p, i) => { const u = new SpeechSynthesisUtterance(p.trim()); u.lang = BCP[l] || l; if (v) u.voice = v; u.rate = .97; if (i === parts.length - 1 && onend) u.onend = onend; speechSynthesis.speak(u); });
  return true;
}
const stopSpeak = () => { window.speechSynthesis && speechSynthesis.cancel(); $('#player').hidden = true; };
$('#pStop').onclick = stopSpeak;
async function playGuide(s, auto) {
  const o = await wiki(siteQ(s), S.lang, true);
  let lang = S.lang, text = `${sname(s)}. ${sdesc(s)} ${o && o.lang === S.lang ? o.text : (S.lang === 'en' && o ? o.text : '')}`;
  if (!voiceFor(lang)) { lang = 'en'; text = `${s.en}. ${s.d[1]} ${o ? (o.en || '') : ''}`; toast(t('noVoice')); }
  $('#player').hidden = false; $('#pName').textContent = sname(s); $('#pSub').textContent = (auto ? t('nearSite') + ' · ' : '') + t('audioGuide');
  if (!speak(text, lang, () => $('#player').hidden = true)) { $('#player').hidden = true; toast(t('noVoice')); }
}
// Obida yonida avtomatik audio gid (geofence)
let geoWatch = null; const played = LS.get('played', {});
function setAudioAuto(on) {
  S.audioAuto = on; LS.set('audioAuto', on);
  if (geoWatch != null) { navigator.geolocation.clearWatch(geoWatch); geoWatch = null; }
  if (on && navigator.geolocation) {
    if (window.Notification && Notification.permission === 'default') Notification.requestPermission().catch(() => {});
    geoWatch = navigator.geolocation.watchPosition(p => {
      S.me = { lat: p.coords.latitude, lon: p.coords.longitude, label: t('myLocation') }; drawMe();
      const hit = D.sites.map(s => [s, dist([S.me.lat, S.me.lon], s.c)]).filter(([, d]) => d < 90).sort((a, b) => a[1] - b[1])[0];
      if (!hit) return; const [s] = hit, id = siteId(s);
      if (played[id] && Date.now() - played[id] < 3600e3) return;
      played[id] = Date.now(); LS.set('played', played);
      toast('🎧 ' + t('nearSite') + ': ' + sname(s), 4000);
      try { if (window.Notification && Notification.permission === 'granted' && document.hidden) new Notification('UZB Map — ' + t('audioGuide'), { body: sname(s), icon: 'icon.svg' }); } catch {}
      playGuide(s, true);
    }, () => {}, { enableHighAccuracy: true, maximumAge: 15000 });
  }
}

/* ---------- Sayohat rejasi (rasmdagi "Upcoming trip / Itinerary") ---------- */
S.plan = LS.get('plan', []);
const savePlan = () => LS.set('plan', S.plan);
const planDate = () => LS.get('planDate', new Date().toISOString().slice(0, 10));
function addPlan(s) {
  if (S.plan.some(x => x.id === siteId(s))) { toast('✓ ' + t('inPlan')); return; }
  S.plan.push({ id: siteId(s), lat: s.c[0], lon: s.c[1] }); savePlan(); toast('📅 ' + t('addPlan')); renderTrip();
}
const planSite = x => D.sites.find(s => siteId(s) === x.id);
function renderTrip() {
  const el = $('#tripBody'), first = S.plan.map(planSite).find(Boolean) || D.sites.find(s => s.city === S.city) || D.sites[0];
  const dt = new Date(planDate()), people = LS.get('planPeople', 2);
  const dts = S.lang === 'uz' ? dt.getDate() + '-' + ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'][dt.getMonth()] + ' ' + dt.getFullYear() : new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'short', year: 'numeric' }).format(dt);
  el.innerHTML = `<div class="nb"><img alt=""></div><div class="ninfo"><b>${esc(S.plan.length > 1 ? sname(first) + ' +' + (S.plan.length - 1) : sname(first))}</b>
    <small>${ic('cal')}${esc(dts)}</small><small>${ic('users')}${people} ${esc(t('people'))}</small><small>${ic('pin')}${esc(cname(cityById(first.city)))}, ${esc(t('country'))}</small></div><span class="chev">${svg('chev')}</span>`;
  setImg(el.querySelector('img'), siteQ(first)); el.onclick = () => go('plan');
}
function renderPlan() {
  $('#planDate').value = planDate(); $('#planPeople').value = LS.get('planPeople', 2);
  const el = $('#planList');
  if (!S.plan.length) { el.innerHTML = `<p class="empty">📅 ${esc(t('planEmpty'))}</p><div class="sgrid">${D.sites.filter(s => s.city === S.city).slice(0, 6).map(s => siteCard(s, 'sc')).join('')}</div>`; hookCards(el); paintIcons(el); return; }
  let prev = S.me ? [S.me.lat, S.me.lon] : null;
  el.innerHTML = '<ol class="tl">' + S.plan.map((x, i) => { const s = planSite(x); if (!s) return ''; const d = prev ? dist(prev, s.c) : 0; prev = s.c;
    return `<li><span class="tn">${i + 1}</span><div class="item"><div class="nb sm"><img alt="" data-q="${esc(siteQ(s))}"></div><div class="bd"><b>${esc(sname(s))}</b><small>${esc(cname(cityById(s.city)))}${d ? ' · ' + fmtD(d) : ''}${s.y ? ' · ' + esc(s.y) : ''}</small>
      <div class="acts"><button class="btn call" data-pr="${i}">🧭</button><button class="btn" data-pa="${i}">🎧</button><button class="btn" data-pu="${i}">↑</button><button class="btn" data-pd="${i}">↓</button><button class="btn" data-px="${i}">✕</button></div></div></div></li>`; }).join('') + '</ol>';
  el.querySelectorAll('img[data-q]').forEach(im => setImg(im, im.dataset.q));
  el.onclick = e => {
    const b = e.target.closest('button'); if (!b) return; const i = +(b.dataset.pr ?? b.dataset.pa ?? b.dataset.pu ?? b.dataset.pd ?? b.dataset.px); const s = planSite(S.plan[i]);
    if (b.dataset.pr != null) routeTo({ lat: s.c[0], lon: s.c[1], label: sname(s) }, 'foot');
    if (b.dataset.pa != null) playGuide(s);
    if (b.dataset.pu != null && i > 0) [S.plan[i - 1], S.plan[i]] = [S.plan[i], S.plan[i - 1]];
    if (b.dataset.pd != null && i < S.plan.length - 1) [S.plan[i + 1], S.plan[i]] = [S.plan[i], S.plan[i + 1]];
    if (b.dataset.px != null) S.plan.splice(i, 1);
    if (b.dataset.pr == null && b.dataset.pa == null) { savePlan(); renderPlan(); renderTrip(); }
  };
}
$('#planDate').onchange = e => { LS.set('planDate', e.target.value); renderTrip(); };
$('#planPeople').onchange = e => { LS.set('planPeople', Math.max(1, +e.target.value || 1)); renderTrip(); };
// Eng yaqin qo'shni usuli bilan qulay tartib
$('#planOpt').onclick = () => {
  if (S.plan.length < 2) return; const rest = [...S.plan], out = []; let cur = S.me ? [S.me.lat, S.me.lon] : [rest[0].lat, rest[0].lon];
  while (rest.length) { rest.sort((a, b) => dist(cur, [a.lat, a.lon]) - dist(cur, [b.lat, b.lon])); const n = rest.shift(); out.push(n); cur = [n.lat, n.lon]; }
  S.plan = out; savePlan(); renderPlan(); renderTrip(); toast('✨ ' + t('optimize'));
};
$('#planRoute').onclick = () => { const s = S.plan.map(planSite).find(Boolean); if (s) routeTo({ lat: s.c[0], lon: s.c[1], label: sname(s) }); };

/* ---------- Profil va sozlamalar ---------- */
function renderProfile() {
  const m = Off.list();
  $('#profBody').innerHTML = `<section class="card"><div class="chead"><h3>🌐 ${esc(t('language'))}</h3></div><div class="lgrid">${LANGS.map(l => `<button data-l="${l[0]}" class="${l[0] === S.lang ? 'on' : ''}"><span>${l[2]}</span>${l[1]}</button>`).join('')}</div></section>
    <section class="card"><div class="chead"><h3>⚙️ ${esc(t('settings'))}</h3></div>
      <label class="fld wide"><span>🏙️ ${esc(t('city'))}</span><select id="profCity" class="citysel">${$('#citySel').innerHTML}</select></label>
      <label class="sw"><input type="checkbox" id="profAudio" ${S.audioAuto ? 'checked' : ''}><span></span>🎧 ${esc(t('audioAuto'))}</label>
      <div class="acts"><button class="btn call" data-go="tickets">🎫 ${esc(t('tickets'))}</button><button class="btn" id="profOff">📦 ${esc(t('offTitle'))} (${m.length})</button><button class="btn" data-go="saved">♡ ${esc(t('savedNav'))} (${S.saved.length})</button><button class="btn red" data-go="sos">🆘 SOS</button></div></section>
    <section class="card"><div class="chead"><h3>ℹ️ ${esc(t('about'))}</h3></div><p class="note">UZB Map · OpenStreetMap, Nominatim, OSRM, Overpass, Wikipedia / Wikimedia Commons, Open-Meteo, CARTO, Esri, MyMemory, Natural Earth.</p></section>`;
  $('#profCity').value = S.city; $('#profCity').onchange = e => setCity(e.target.value, false);
  $('#profAudio').onchange = e => setAudioAuto(e.target.checked);
  $('#profOff').onclick = () => { go('map'); tab('off'); };
  $('#profBody .lgrid').onclick = e => { const b = e.target.closest('[data-l]'); if (!b) return; S.lang = b.dataset.l; LS.set('lang', S.lang); applyLang(); renderProfile(); };
}

/* ---------- Obidalar sahifasi ---------- */
function renderSites() {
  const f = S.siteFilter === undefined ? S.city : S.siteFilter;
  const ids = [...new Set(D.sites.map(s => s.city))];
  $('#siteChips').innerHTML = `<button data-f="" class="${!f ? 'on' : ''}">${esc(t('sitesAll'))}</button>` + ids.map(id => `<button data-f="${id}" class="${f === id ? 'on' : ''}">${esc(cname(cityById(id)))}</button>`).join('');
  $('#siteChips').onclick = e => { const b = e.target.closest('[data-f]'); if (!b) return; S.siteFilter = b.dataset.f || null; renderSites(); };
  $('#audioAuto').checked = S.audioAuto;
  const ref = S.me ? [S.me.lat, S.me.lon] : city().c;
  const list = D.sites.filter(s => !f || s.city === f).sort((a, b) => f ? 0 : dist(ref, a.c) - dist(ref, b.c));
  $('#sGrid').innerHTML = list.map(s => siteCard(s, 'sc')).join('') || `<p class="empty">${esc(t('nothing'))}</p>`;
  hookCards($('#sGrid')); paintIcons($('#sGrid'));
}
$('#audioAuto').onchange = e => { setAudioAuto(e.target.checked); if (e.target.checked) { locate(null, true); toast('🎧 ' + t('audioAuto')); } };

/* ---------- Saqlanganlar ---------- */
function toggleSave(o) {
  const i = S.saved.findIndex(x => x.id === o.id);
  if (i >= 0) S.saved.splice(i, 1); else { S.saved.unshift(o); toast('♡ ' + t('save')); }
  LS.set('saved', S.saved); if (S.view === 'saved') renderSaved();
}
function renderSaved() {
  const el = $('#savedList');
  if (!S.saved.length) { el.innerHTML = `<p class="empty">${esc(t('noSaved'))}</p>`; return; }
  el.innerHTML = S.saved.map((o, i) => {
    const s = o.kind === 'site' && D.sites.find(x => siteId(x) === o.id);
    const nm = s ? sname(s) : o.name;
    return `<div class="item"><div class="ic" style="background:var(--tealS)">${s ? '🏛️' : (CATS[o.cat]?.ic || '📍')}</div><div class="bd"><b>${esc(nm)}</b>
      <small>${S.me ? fmtD(dist([S.me.lat, S.me.lon], [o.lat, o.lon])) : ''}</small><div class="acts">
      <button class="btn call" data-sr="${i}">🧭 ${esc(t('dir'))}</button>${s ? `<button class="btn" data-so="${i}">${esc(t('details'))}</button>` : ''}
      <button class="btn" data-sdrv="${i}">🚕 ${esc(t('showDriver'))}</button><button class="btn" data-sd="${i}">✕</button></div></div></div>`;
  }).join('');
  el.onclick = e => {
    const r = e.target.closest('[data-sr]'), d = e.target.closest('[data-sd]'), so = e.target.closest('[data-so]'), dv = e.target.closest('[data-sdrv]');
    if (r) { const o = S.saved[+r.dataset.sr]; routeTo({ lat: o.lat, lon: o.lon, label: o.name }); }
    if (so) { const o = S.saved[+so.dataset.so]; const s = D.sites.find(x => siteId(x) === o.id); s && openSite(s); }
    if (dv) { const o = S.saved[+dv.dataset.sdrv]; S.to = { lat: o.lat, lon: o.lon, label: o.name, uzName: o.uz }; go('tr'); }
    if (d) { S.saved.splice(+d.dataset.sd, 1); LS.set('saved', S.saved); renderSaved(); }
  };
}

/* ---------- Kategoriyalar (OpenStreetMap) ---------- */
const CATS = {
  food: { ic: '🍽️', col: '#e67e22', z: 15, q: ['nwr["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]'], m: t => /^(restaurant|cafe|fast_food|food_court)$/.test(t.amenity) },
  hotel: { ic: '🏨', col: '#8e44ad', z: 13, q: ['nwr["tourism"~"^(hotel|hostel|guest_house|motel|apartment)$"]'], m: t => /^(hotel|hostel|guest_house|motel|apartment)$/.test(t.tourism) },
  bank: { ic: '🏦', col: '#2c7be5', z: 15, q: ['nwr["amenity"~"^(bank|atm|bureau_de_change)$"]'], m: t => /^(bank|atm|bureau_de_change)$/.test(t.amenity) },
  hospital: { ic: '🏥', col: '#d64545', z: 13, q: ['nwr["amenity"~"^(hospital|clinic|doctors)$"]', 'nwr["healthcare"~"^(hospital|clinic|centre)$"]'], m: t => /^(hospital|clinic|doctors)$/.test(t.amenity) || /^(hospital|clinic|centre)$/.test(t.healthcare) },
  pharmacy: { ic: '💊', col: '#16a085', z: 15, q: ['nwr["amenity"="pharmacy"]'], m: t => t.amenity === 'pharmacy' },
  history: { ic: '🕌', col: '#b8860b', z: 13, q: ['nwr["historic"]["name"]["historic"!~"^(memorial|wayside_cross|boundary_stone|milestone)$"]', 'nwr["heritage"]["name"]'], m: t => !!((t.historic && !/^(memorial|wayside_cross|boundary_stone|milestone)$/.test(t.historic)) || t.heritage) && !!t.name && !/^(museum|gallery)$/.test(t.tourism) },
  museum: { ic: '🖼️', col: '#7d4e9e', z: 12, q: ['nwr["tourism"~"^(museum|gallery)$"]["name"]', 'nwr["amenity"~"^(arts_centre|theatre|planetarium)$"]["name"]'], m: t => !!t.name && (/^(museum|gallery)$/.test(t.tourism) || /^(arts_centre|theatre|planetarium)$/.test(t.amenity)) },
  attract: { ic: '🎡', col: '#d4537e', z: 12, q: ['nwr["tourism"~"^(attraction|viewpoint|theme_park|zoo|aquarium)$"]["name"]["historic"!~"."]', 'nwr["leisure"~"^(water_park|amusement_arcade|stadium|marina)$"]["name"]', 'nwr["man_made"="tower"]["tourism"]["name"]'], m: t => !!t.name && !t.historic && (/^(attraction|viewpoint|theme_park|zoo|aquarium)$/.test(t.tourism) || /^(water_park|amusement_arcade|stadium|marina)$/.test(t.leisure)) },
  park: { ic: '🌳', col: '#3b8b3b', z: 13, q: ['nwr["leisure"~"^(park|garden|nature_reserve)$"]["name"]', 'nwr["landuse"="recreation_ground"]["name"]'], m: t => !!t.name && (/^(park|garden|nature_reserve)$/.test(t.leisure) || t.landuse === 'recreation_ground') },
  taxi: { ic: '🚕', col: '#e8b10e', z: 13, q: ['nwr["amenity"="taxi"]', 'nwr["office"="taxi"]'], m: t => t.amenity === 'taxi' || t.office === 'taxi' },
  bus: { ic: '🚏', col: '#1a9ad6', z: 16, q: ['node["highway"="bus_stop"]', 'node["public_transport"="platform"]["bus"="yes"]'], m: t => t.highway === 'bus_stop' },
  metro: { ic: 'Ⓜ️', col: '#c0392b', z: 12, q: ['nwr["station"="subway"]', 'nwr["railway"="station"]["subway"="yes"]'], m: t => t.station === 'subway' || t.subway === 'yes' },
  fuel: { ic: '⛽', col: '#34495e', z: 14, q: ['nwr["amenity"="fuel"]'], m: t => t.amenity === 'fuel' },
  mahalla: { ic: '🏘️', col: '#27ae60', z: 14, q: ['nwr["place"~"^(neighbourhood|quarter|suburb)$"]', 'rel["boundary"="administrative"]["admin_level"~"^(9|10)$"]', 'nwr["name"~"[Mm]ahalla|[Мм]ахалл"]', 'way["landuse"="residential"]["name"]'], m: t => /^(neighbourhood|quarter|suburb)$/.test(t.place) || (t.landuse === 'residential' && t.name) || (t.boundary && t.name) },
};
function renderCats() {
  $('#cats').innerHTML = Object.keys(CATS).filter(k => k !== 'metro' || city().metro).map(k => `<button data-c="${k}" class="${S.cat === k ? 'on' : ''}"><span class="ce" style="background:${CATS[k].col}22">${CATS[k].ic}</span>${esc(t(k))}</button>`).join('');
}
$('#cats').onclick = e => { const b = e.target.closest('[data-c]'); if (b) setCat(S.cat === b.dataset.c ? null : b.dataset.c); };
function setCat(k) {
  S.cat = k; renderCats(); tab('places');
  if (!k) { poiLayer && poiLayer.clearLayers(); renderPlaces([]); return; }
  loadPois();
}
const OVERPASS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter'];
async function overpass(q) {
  let err;
  for (const u of OVERPASS) {
    try { const r = await fetch(u, { method: 'POST', body: 'data=' + encodeURIComponent(q), headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }); if (r.ok) return await r.json(); err = r.status; } catch (e) { err = e; }
  }
  throw err;
}
// Internetsiz modul
const Off = OfflineMod({ t, overpass, dist, lang: () => S.lang });
let poiReq = 0, poiT, lastPois = [];
async function loadPois() {
  const k = S.cat; if (!k || !map) return;
  const C = CATS[k];
  if (map.getZoom() < C.z) { poiLayer.clearLayers(); $('#pane-places').innerHTML = `<p class="empty">🔍 ${esc(t('zoomIn'))}</p>`; toast(t('zoomIn')); return; }
  const b = map.getBounds(), bb = [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].map(x => x.toFixed(5)).join(',');
  const id = ++poiReq; $('#pane-places').innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  const fromOffline = () => {
    const items = Off.poisIn(b, C.m).map(o => ({ ...o, cat: k, off: true }));
    lastPois = items; drawPois(items); renderPlaces(items, true); return items.length;
  };
  if (!online()) { if (!fromOffline()) $('#pane-places').innerHTML = `<p class="empty">${esc(t('offNoPack'))}</p>`; return; }
  const q = `[out:json][timeout:25];(${C.q.map(x => x + '(' + bb + ');').join('')});out center tags 300;`;
  try {
    const r = await overpass(q); if (id !== poiReq) return;
    const items = r.elements.map(e => ({ id: e.type + '/' + e.id, lat: e.lat ?? e.center?.lat, lon: e.lon ?? e.center?.lon, tags: e.tags || {}, cat: k })).filter(x => x.lat != null && (x.tags.name || /^(bus|bank|fuel|pharmacy|taxi)$/.test(k)));
    lastPois = items; drawPois(items); renderPlaces(items);
  } catch { if (id === poiReq && !fromOffline()) $('#pane-places').innerHTML = `<p class="empty">${esc(t('error'))}</p>`; }
}
const nm = tg => tg['name:' + S.lang] || tg.name || tg['name:en'] || tg['name:uz'] || tg['name:ru'] || tg.ref || '';
const KIND = tg => tg.amenity || tg.tourism || tg.historic || tg.leisure || tg.healthcare || tg.place || tg.office || tg.railway || tg.highway || tg.boundary || tg.aeroway || '';
const addr = tg => [tg['addr:street'], tg['addr:housenumber']].filter(Boolean).join(', ') || tg['addr:full'] || tg['addr:place'] || '';
const phones = tg => [tg.phone, tg['contact:phone'], tg['contact:mobile'], tg.mobile].filter(Boolean).join(';').split(/[;,]/).map(s => s.trim()).filter(Boolean);
function poiTitle(p) { return nm(p.tags) || (t(p.cat) + (p.tags.operator ? ' · ' + p.tags.operator : '')); }
function poiHtml(p) {
  const tg = p.tags, ph = phones(tg), site = tg.website || tg['contact:website'];
  return `<div class="pop"><b>${esc(poiTitle(p))}</b><br><small>${esc(KIND(tg).replace(/_/g, ' '))}${tg.operator && nm(tg) ? ' · ' + esc(tg.operator) : ''}${tg.stars ? ' · ' + '★'.repeat(Math.min(5, +tg.stars || 0)) : ''}${tg.cuisine ? ' · ' + esc(tg.cuisine.replace(/;/g, ', ')) : ''}</small>
    ${addr(tg) ? `<div>📍 ${esc(addr(tg))}</div>` : ''}${tg.opening_hours ? `<div>🕒 ${esc(tg.opening_hours)}</div>` : ''}
    ${S.me ? `<div>📏 ${fmtD(dist([S.me.lat, S.me.lon], [p.lat, p.lon]))}</div>` : ''}
    <div class="acts"><button class="btn call" data-rt="${esc(p.id)}">🧭 ${esc(t('dir'))}</button>
    ${ph.slice(0, 2).map(n => `<a class="btn" href="tel:${esc(tel(n))}">📞 ${esc(n)}</a>`).join('')}
    ${site ? `<a class="btn" href="${esc(/^https?:/.test(site) ? site : 'https://' + site)}" target="_blank" rel="noopener">🌐</a>` : ''}
    <button class="btn" data-drv="${esc(p.id)}">🚕 ${esc(t('showDriver'))}</button><button class="btn" data-sv="${esc(p.id)}">♡</button></div></div>`;
}
let poiLayer;
const pinIcon = (e, col) => L.divIcon({ className: '', html: `<div class="pin" style="--c:${col}"><span>${e}</span></div>`, iconSize: [34, 42], iconAnchor: [17, 40], popupAnchor: [0, -36] });
function drawPois(items) {
  poiLayer.clearLayers();
  items.forEach(p => L.marker([p.lat, p.lon], { icon: pinIcon(CATS[p.cat].ic, CATS[p.cat].col), title: poiTitle(p) }).bindPopup(() => poiHtml(p), { maxWidth: 290 }).addTo(poiLayer));
}
function renderPlaces(items, off) {
  const el = $('#pane-places');
  if (!S.cat) { el.innerHTML = `<div class="hint">${Object.keys(CATS).map(k => `<button data-c2="${k}"><span style="background:${CATS[k].col}22">${CATS[k].ic}</span>${esc(t(k))}</button>`).join('')}</div>`;
    el.onclick = e => { const b = e.target.closest('[data-c2]'); if (b) setCat(b.dataset.c2); }; return; }
  el.onclick = null;
  if (!items.length) { el.innerHTML = `<p class="empty">${esc(t('nothing'))}</p>`; return; }
  const ref = S.me && map.getBounds().contains([S.me.lat, S.me.lon]) ? [S.me.lat, S.me.lon] : [map.getCenter().lat, map.getCenter().lng];
  const list = items.map(p => [p, dist(ref, [p.lat, p.lon])]).sort((a, b) => a[1] - b[1]).slice(0, 80);
  el.innerHTML = `<p class="note">${items.length} · ${off ? '📦 ' + esc(t('offUsing')) : 'OpenStreetMap'}</p>` + list.map(([p, d]) => {
    const ph = phones(p.tags);
    return `<div class="item"><div class="ic" style="background:${CATS[p.cat].col}22">${CATS[p.cat].ic}</div><div class="bd"><b>${esc(poiTitle(p))}</b>
      <small>${fmtD(d)}${addr(p.tags) ? ' · ' + esc(addr(p.tags)) : ''}</small>${p.tags.opening_hours ? `<small>🕒 ${esc(p.tags.opening_hours)}</small>` : ''}
      <div class="acts"><button class="btn call" data-rt="${esc(p.id)}">🧭 ${esc(t('dir'))}</button><button class="btn" data-fly="${esc(p.id)}">📍</button>
      ${ph[0] ? `<a class="btn" href="tel:${esc(tel(ph[0]))}">📞 ${esc(t('call'))}</a>` : ''}</div></div></div>`;
  }).join('');
}
let interHubs = [];
document.addEventListener('click', e => {
  const r = e.target.closest('[data-rt]'), f = e.target.closest('[data-fly]'), sv = e.target.closest('[data-sv]'), dv = e.target.closest('[data-drv]');
  const find = id => lastPois.find(p => p.id === id) || searchHits.find(p => p.id === id) || interHubs.find(p => p.id === id);
  if (r) { const p = find(r.dataset.rt); if (p) { map && map.closePopup(); routeTo({ lat: p.lat, lon: p.lon, label: p.name || poiTitle(p) }, r.dataset.mode); } }
  if (f) { const p = find(f.dataset.fly); if (p) { map.setView([p.lat, p.lon], 18); L.popup({ maxWidth: 290 }).setLatLng([p.lat, p.lon]).setContent(poiHtml(p)).openOn(map); } }
  if (sv) { const p = find(sv.dataset.sv); if (p) toggleSave({ id: p.id, name: poiTitle(p), lat: p.lat, lon: p.lon, cat: p.cat, kind: 'poi' }); }
  if (dv) { const p = find(dv.dataset.drv); if (p) { map && map.closePopup(); S.to = { lat: p.lat, lon: p.lon, label: p.name || poiTitle(p), uzName: p.tags && (p.tags['name:uz'] || p.tags.name), ruName: p.tags && p.tags['name:ru'] }; go('tr'); } }
});

/* ---------- Xarita ---------- */
let map, routeLayer, meMarker, layers = {}, offLayer, siteLayer;
function initMap() {
  if (map) return;
  // Popup sarlavha va pastki panel ostida qolmasin
  L.Popup.prototype.options.autoPanPaddingTopLeft = L.point(16, 130);
  L.Popup.prototype.options.autoPanPaddingBottomRight = L.point(70, innerWidth < 900 ? Math.round(innerHeight * .42) + 90 : 30);
  map = L.map('map', { zoomControl: false, attributionControl: true, preferCanvas: true }).setView(city().c, city().z);
  L.control.zoom({ position: 'bottomright' }).addTo(map);
  map.attributionControl.setPosition('topright');
  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);
  layers.voyager = L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', { subdomains: 'abcd', maxZoom: 20, attribution: '© OpenStreetMap © CARTO' });
  layers.osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' });
  layers.sat = L.layerGroup([L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, attribution: '© Esri' }),
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19 })]);
  layers.off = offLayer = Off.makeLayer();
  setLayer(online() ? S.layer : 'off');
  poiLayer = L.layerGroup().addTo(map); routeLayer = L.layerGroup().addTo(map);
  siteLayer = L.layerGroup().addTo(map);
  D.sites.forEach(s => {
    const el = document.createElement('div'); el.className = 'sitepin'; el.innerHTML = '<img alt=""><span>🏛️</span>';
    L.marker(s.c, { icon: L.divIcon({ html: el, className: '', iconSize: [44, 52], iconAnchor: [22, 50] }), title: s.en, zIndexOffset: 200 }).on('click', () => openSite(s)).addTo(siteLayer);
    wiki(siteQ(s)).then(o => { if (o && o.img) { const im = el.querySelector('img'); im.onload = () => el.classList.add('ph'); im.src = o.img; } });
  });
  map.on('moveend', () => { clearTimeout(poiT); if (S.cat) poiT = setTimeout(loadPois, 700);
    const nc = nearestCity([map.getCenter().lat, map.getCenter().lng]); if (nc[1] < 25000 && nc[0].id !== S.city && map.getZoom() >= 11) { setCity(nc[0].id, false); } });
  map.on('click', e => {
    const p = { lat: e.latlng.lat, lon: e.latlng.lng };
    if (S.pick) { const which = S.pick; S.pick = null; label(p).then(l => { p.label = l; which === 'from' ? setFrom(p) : which === 'tr' ? (S.to = p, go('tr')) : setTo(p); }); return; }
    whereIs(p);
  });
  map.on('contextmenu', e => { const p = { lat: e.latlng.lat, lon: e.latlng.lng }; label(p).then(l => { p.label = l; routeTo(p); }); });
  if (S.me) drawMe();
  const grip = $('#grip'); let y0, h0;
  grip.addEventListener('pointerdown', e => { y0 = e.clientY; h0 = $('#sheet').offsetHeight; grip.setPointerCapture(e.pointerId); });
  grip.addEventListener('pointermove', e => { if (y0 == null) return; const h = Math.min(innerHeight * .85, Math.max(110, h0 + (y0 - e.clientY))); document.documentElement.style.setProperty('--sheetH', h + 'px'); });
  grip.addEventListener('pointerup', () => { y0 = null; map.invalidateSize(); });
}
function setLayer(k) {
  if (!layers[k]) k = 'voyager';
  for (const x in layers) if (map.hasLayer(layers[x])) map.removeLayer(layers[x]);
  layers[k].addTo(map); if (layers[k].bringToBack) layers[k].bringToBack();
  if (k !== 'off') { S.layer = k; LS.set('layer', k); }
  $$('#lyMenu [data-ly]').forEach(b => b.classList.toggle('on', b.dataset.ly === k));
  $('#offBadge').hidden = k !== 'off';
}
$('#lyBtn').onclick = e => { e.stopPropagation(); $('#lyMenu').hidden = !$('#lyMenu').hidden; };
$('#lyMenu').onclick = e => { const b = e.target.closest('[data-ly]'); if (b) { setLayer(b.dataset.ly); $('#lyMenu').hidden = true; } };
addEventListener('offline', () => { toast('📦 ' + t('offMode')); if (map) setLayer('off'); });
addEventListener('online', () => { if (map) setLayer(S.layer); renderWeather(); });
function drawMe() {
  if (!map || !S.me) return;
  if (!meMarker) meMarker = L.marker([S.me.lat, S.me.lon], { icon: L.divIcon({ className: '', html: '<div class="me"></div>', iconSize: [18, 18], iconAnchor: [9, 9] }), zIndexOffset: 1000 }).addTo(map);
  else meMarker.setLatLng([S.me.lat, S.me.lon]);
}
function locate(cb, silent) {
  if (!navigator.geolocation) { if (!silent) toast(t('error')); return; }
  navigator.geolocation.getCurrentPosition(p => { S.me = { lat: p.coords.latitude, lon: p.coords.longitude, label: t('myLocation') }; drawMe(); cb && cb(S.me); },
    () => { if (!silent) toast(t('error')); }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 });
}
$('#locBtn').onclick = () => locate(m => { map.setView([m.lat, m.lon], 17); whereIs(m, true); });
const tab = name => { $$('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name)); $$('.pane').forEach(p => p.classList.toggle('on', p.id === 'pane-' + name));
  if (name === 'inter') renderInter(); if (name === 'off') renderOff(); };
$('#tabs').onclick = e => { const b = e.target.closest('[data-tab]'); if (b) tab(b.dataset.tab); };

/* ---------- Mahalla navigatori: "Bu qayer?" ---------- */
async function addressOf(p, lang = S.lang) {
  if (online()) {
    try {
      const r = await fetchJ(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=18&addressdetails=1&namedetails=1&lat=${p.lat}&lon=${p.lon}&accept-language=${lang}`);
      const a = r.address || {};
      return { name: r.name || '', house: a.house_number || '', road: a.road || a.pedestrian || a.footway || a.path || '', mahalla: a.neighbourhood || a.quarter || a.residential || a.suburb || a.hamlet || '',
        district: a.city_district || a.district || a.county || '', city: a.city || a.town || a.village || '', region: a.state || '', postcode: a.postcode || '', full: r.display_name || '' };
    } catch {}
  }
  const o = Off.addressAt(p.lat, p.lon, lang);
  return { name: '', house: o.house, road: o.road, mahalla: o.mahalla, district: '', city: '', region: '', postcode: '', full: [o.road, o.house, o.mahalla].filter(Boolean).join(', ') };
}
async function label(p) {
  const a = await addressOf(p); return a.name || [a.road, a.house].filter(Boolean).join(', ') || a.mahalla || (p.lat.toFixed(5) + ', ' + p.lon.toFixed(5));
}
async function whereIs(p, me) {
  const pop = L.popup({ maxWidth: 300, className: 'wherepop' }).setLatLng([p.lat, p.lon]).setContent(`<div class="pop"><small>${esc(t('loading'))}</small></div>`).openOn(map);
  const a = await addressOf(p);
  const rows = [['🏠', t('house'), a.house], ['🛣️', t('street'), a.road], ['🏘️', t('mahalla'), a.mahalla], ['🗺️', t('district'), a.district], ['🏙️', t('city'), a.city], ['📮', 'Index', a.postcode]].filter(r => r[2]);
  const lbl = a.name || [a.road, a.house].filter(Boolean).join(', ') || a.mahalla || '';
  p.label = lbl;
  pop.setContent(`<div class="pop"><small class="kick">${esc(me ? t('myLocation') : t('whereIs'))}</small><b>${esc(a.name || lbl || '—')}</b>
    <table class="adr">${rows.map(r => `<tr><td>${r[0]}</td><td>${esc(r[1])}</td><td><b>${esc(r[2])}</b></td></tr>`).join('')}</table>
    <small class="note">${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}</small>
    <div class="acts"><button class="btn call" id="wRt">🧭 ${esc(t('dir'))}</button><button class="btn" id="wDrv">🚕 ${esc(t('showDriver'))}</button><button class="btn" id="wCp">📋</button></div></div>`);
  setTimeout(() => {
    $('#wRt') && ($('#wRt').onclick = () => { map.closePopup(); routeTo({ ...p, label: lbl }); });
    $('#wDrv') && ($('#wDrv').onclick = () => { map.closePopup(); S.to = { ...p, label: lbl }; go('tr'); });
    $('#wCp') && ($('#wCp').onclick = () => { navigator.clipboard && navigator.clipboard.writeText(`${a.full || lbl}\n${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}`).then(() => toast('📋 ' + t('copied'))); });
  }, 20);
}

/* ---------- Qidiruv ---------- */
let sT, searchHits = [];
$('#q').addEventListener('input', () => { clearTimeout(sT); const v = $('#q').value.trim(); if (v.length < 2) { $('#sugg').hidden = true; return; } sT = setTimeout(() => search(v), 550); });
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter') { clearTimeout(sT); search($('#q').value.trim()); } });
async function searchAll(v) {
  const low = v.toLowerCase();
  const local = D.sites.filter(s => (s.uz + ' ' + s.en).toLowerCase().includes(low)).slice(0, 4).map(s => ({ id: siteId(s), lat: s.c[0], lon: s.c[1], name: sname(s), sub: '🏛️ ' + cname(cityById(s.city)), site: s }));
  const cities = D.cities.filter(c => [c.uz, c.en, c.ru].some(x => x.toLowerCase().includes(low))).slice(0, 3).map(c => ({ id: 'city:' + c.id, lat: c.c[0], lon: c.c[1], name: cname(c), sub: '🏙️ ' + nameL(regionOf(c)), cityId: c.id }));
  const offl = Off.search(v);
  let osm = [];
  if (online()) try {
    const c = map ? map.getCenter() : { lat: city().c[0], lng: city().c[1] };
    const vb = [c.lng - .6, c.lat + .4, c.lng + .6, c.lat - .4].join(',');
    const r = await fetchJ('https://nominatim.openstreetmap.org/search?' + new URLSearchParams({ format: 'jsonv2', q: v, countrycodes: 'uz', 'accept-language': S.lang, limit: '8', addressdetails: '1', viewbox: vb, namedetails: '1' }));
    osm = r.map(x => ({ id: x.osm_type + '/' + x.osm_id, lat: +x.lat, lon: +x.lon, name: x.name || x.display_name.split(',')[0], sub: x.display_name.split(',').slice(1, 4).join(','), tags: { name: x.name, 'name:uz': x.namedetails?.['name:uz'], 'name:ru': x.namedetails?.['name:ru'] } }));
  } catch {}
  return [...cities, ...local, ...osm, ...offl.filter(o => !osm.length || o.s >= 2)];
}
async function search(v) {
  if (!v) return;
  const box = $('#sugg'); box.hidden = false; box.innerHTML = `<div><small>${esc(t('loading'))}</small></div>`;
  searchHits = await searchAll(v);
  box.innerHTML = searchHits.length ? searchHits.map((h, i) => `<div data-h="${i}"><b>${esc(h.name)}</b><small>${esc(h.sub || '')}</small></div>`).join('') : `<div><small>${esc(online() ? t('nothing') : t('offNoPack'))}</small></div>`;
}
$('#sugg').onclick = e => {
  const el = e.target.closest('[data-h]'); if (!el) return; const h = searchHits[+el.dataset.h]; $('#sugg').hidden = true; $('#q').blur();
  if (h.cityId) { setCity(h.cityId, false); go('map'); map.setView(cityById(h.cityId).c, cityById(h.cityId).z); return; }
  if (h.site) { openSite(h.site); return; }
  go('map'); map.setView([h.lat, h.lon], 17);
  L.popup({ maxWidth: 290 }).setLatLng([h.lat, h.lon]).setContent(`<div class="pop"><b>${esc(h.name)}</b><br><small>${esc(h.sub)}</small><div class="acts"><button class="btn call" data-rt="${esc(h.id)}">🧭 ${esc(t('dir'))}</button><button class="btn" data-drv="${esc(h.id)}">🚕 ${esc(t('showDriver'))}</button></div></div>`).openOn(map);
};

/* ---------- Yo'nalish ---------- */
function setFrom(p, l) { S.from = { ...p, label: l || p.label }; $('#rFrom').value = S.from.label || ''; }
function setTo(p) { S.to = p; $('#rTo').value = p.label || ''; }
function setMode(m) { S.mode = m; $$('#modes button').forEach(b => b.classList.toggle('on', b.dataset.m === m)); }
$('#modes').onclick = e => { const b = e.target.closest('[data-m]'); if (b) { setMode(b.dataset.m); if (S.from && S.to) runRoute(); } };
$('#rFromMe').onclick = () => locate(m => { setFrom(m, t('myLocation')); if (S.to) runRoute(); });
$('#rFromPick').onclick = () => { S.pick = 'from'; toast(t('pickOnMap')); };
$('#rToPick').onclick = () => { S.pick = 'to'; toast(t('pickOnMap')); };
$('#rSwap').onclick = () => { const a = S.from, b = S.to; if (b) setFrom(b); else { S.from = null; $('#rFrom').value = ''; } if (a) setTo(a); else { S.to = null; $('#rTo').value = ''; } if (S.from && S.to) runRoute(); };
$('#rGo').onclick = () => runRoute();
$('#rClear').onclick = () => { S.from = S.to = null; $('#rFrom').value = $('#rTo').value = ''; routeLayer.clearLayers(); $('#rOut').innerHTML = ''; };
function routeTo(p, mode) {
  go('map'); tab('route'); setTo(p); if (mode) setMode(mode);
  if (!S.from) { if (S.me) setFrom(S.me, t('myLocation')); else { locate(m => { setFrom(m, t('myLocation')); runRoute(); }, true); toast(t('from') + ': ' + t('myLocation') + ' / ' + t('pickOnMap')); return; } }
  runRoute();
}
async function osrm(mode, a, b) {
  if (online()) {
    const co = `${a.lon},${a.lat};${b.lon},${b.lat}`, qs = '?overview=full&geometries=geojson&steps=true';
    const urls = mode === 'foot'
      ? [`https://routing.openstreetmap.de/routed-foot/route/v1/driving/${co}${qs}`]
      : [`https://router.project-osrm.org/route/v1/driving/${co}${qs}`, `https://routing.openstreetmap.de/routed-car/route/v1/driving/${co}${qs}`];
    for (const u of urls) { try { const r = await fetchJ(u); if (r.code === 'Ok' && r.routes && r.routes[0]) return r.routes[0]; } catch {} }
  }
  try { return await Off.route(mode, a, b); } catch { return null; }  // internetsiz: o'z grafimiz bo'yicha
}
const ARW = m => ({ 'left': '⬅️', 'right': '➡️', 'sharp left': '↩️', 'sharp right': '↪️', 'slight left': '↖️', 'slight right': '↗️', 'straight': '⬆️', 'uturn': '🔄' }[m] || '⬆️');
function stepsHtml(r) {
  const st = r.legs[0].steps.filter(s => s.distance > 0 || s.maneuver.type === 'arrive');
  return '<ol class="steps">' + st.map(s => {
    const ty = s.maneuver.type, e = ty === 'depart' ? '🟢' : ty === 'arrive' ? '🏁' : /roundabout|rotary/.test(ty) ? '🔃' : ARW(s.maneuver.modifier);
    return `<li><em>${e}</em><span>${esc(s.name || s.ref || '—')}</span><small>${s.distance ? fmtD(s.distance) : ''}</small></li>`;
  }).join('') + '</ol>';
}
function endMarkers() {
  L.marker([S.from.lat, S.from.lon], { icon: pinIcon('🟢', '#1f6f66') }).addTo(routeLayer);
  L.marker([S.to.lat, S.to.lon], { icon: pinIcon('🏁', '#d64545') }).addTo(routeLayer);
}
const yandexUrl = (a, b, rt) => `https://yandex.uz/maps/?rtext=${a.lat},${a.lon}~${b.lat},${b.lon}&rtt=${rt}`;
const yGoUrl = (a, b) => `https://3.redirect.appmetrica.yandex.com/route?${a ? `start-lat=${a.lat}&start-lon=${a.lon}&` : ''}end-lat=${b.lat}&end-lon=${b.lon}&level=econom&ref=uzbmap&appmetrica_tracking_id=1178268795219780156`;
async function runRoute() {
  if (!S.from || !S.to) { toast(t('from') + ' / ' + t('to')); return; }
  initMap(); routeLayer.clearLayers(); endMarkers();
  if (innerWidth < 900 && $('#sheet').offsetHeight < innerHeight * .55) { document.documentElement.style.setProperty('--sheetH', '62vh'); setTimeout(() => map.invalidateSize(), 250); }
  const out = $('#rOut'); out.innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  if (S.mode === 'bus') return busRoute(out);
  const r = await osrm(S.mode === 'foot' ? 'foot' : 'car', S.from, S.to);
  if (!r) { out.innerHTML = `<p class="empty">${esc(online() ? t('noRoute') : t('offNoPack'))}</p>`; return; }
  const gj = L.geoJSON(r.geometry, { style: S.mode === 'foot' ? { color: '#1a9ad6', weight: 6, dashArray: '2 10', lineCap: 'round' } : { color: S.mode === 'taxi' ? '#e8b10e' : '#1f6f66', weight: 7, opacity: .92 } }).addTo(routeLayer);
  map.fitBounds(gj.getBounds(), { padding: [50, 50] });
  let html = `<div class="sum"><b>${fmtT(r.duration)}</b><span>${fmtD(r.distance)}</span><span>${S.mode === 'foot' ? '🚶' : S.mode === 'taxi' ? '🚕' : '🚗'}</span>${r.offline ? `<span class="okb">📦 ${esc(t('offUsing'))}</span>` : ''}</div>`;
  if (S.mode === 'taxi') {
    const F = D.fare, km = r.distance / 1000, mn = r.duration / 60;
    const est = Math.max(F.min, F.base + F.perKm * km + F.perMin * mn), lo = Math.round(est * .85 / 1000) * 1000, hi = Math.round(est * 1.25 / 1000) * 1000;
    html += `<div class="item"><div class="ic" style="background:#e8b10e33">💵</div><div class="bd"><b>${esc(t('estFare'))}: ${fmtN(lo)} – ${fmtN(hi)} so'm</b><small>${esc(t('fareNote'))}</small>
      <div class="acts"><a class="btn call" href="${yGoUrl(S.from, S.to)}" target="_blank" rel="noopener">🚕 ${esc(t('openYGo'))}</a><button class="btn" data-go="tr">🗣️ ${esc(t('showDriver'))}</button></div></div></div>` + taxiHtml(true);
  }
  out.innerHTML = html + stepsHtml(r);
}

/* ---------- Aqlli avtobus navigatsiyasi: to'g'ri + bitta o'tishli, yo'l haqi, real vaqt ---------- */
const appr = (a, b) => { const k = Math.cos(a[0] * Math.PI / 180); return Math.hypot((b[0] - a[0]) * 111320, (b[1] - a[1]) * 111320 * k); };
async function busRoute(out) {
  if (!online()) { out.innerHTML = `<p class="empty">${esc(t('error'))}</p>`; return; }
  const R = 600, A = `${S.from.lat},${S.from.lon}`, B = `${S.to.lat},${S.to.lon}`;
  const stops = p => `node(around:${R},${p})["highway"="bus_stop"];node(around:${R},${p})["public_transport"~"^(platform|stop_position)$"];node(around:${R},${p})["railway"~"^(station|stop|halt|tram_stop)$"];`;
  const typ = '["type"="route"]["route"~"^(bus|trolleybus|minibus|share_taxi|subway|tram|light_rail)$"]';
  const q = `[out:json][timeout:40];(${stops(A)})->.sa;rel(bn.sa)${typ}->.ra;(${stops(B)})->.sb;rel(bn.sb)${typ}->.rb;.ra out geom 40;.rb out geom 40;.sa out body;.sb out body;`;
  let r; try { r = await overpass(q); } catch { out.innerHTML = `<p class="empty">${esc(t('error'))}</p>`; return; }
  const nodes = {}; r.elements.filter(e => e.type === 'node').forEach(n => nodes[n.id] = n);
  const near = (n, p) => appr([n.lat, n.lon], [p.lat, p.lon]) <= R + 30;
  const rels = new Map(); r.elements.filter(e => e.type === 'relation').forEach(x => rels.set(x.id, x));
  const info = [...rels.values()].map(rel => {
    const mem = rel.members.filter(m => m.type === 'node' && m.lat != null && /stop|platform|^$/.test(m.role || ''));
    let ia = -1, ib = -1, da = 1e9, db = 1e9;
    mem.forEach((m, i) => {
      const n = nodes[m.ref] || m;
      if (near(n, S.from)) { const d = appr([m.lat, m.lon], [S.from.lat, S.from.lon]); if (d < da) { da = d; ia = i; } }
      if (near(n, S.to)) { const d = appr([m.lat, m.lon], [S.to.lat, S.to.lon]); if (d < db) { db = d; ib = i; } }
    });
    return { rel, tg: rel.tags || {}, mem, ia, ib, da, db };
  });
  const segLen = (mem, i, j) => { let s = 0; for (let k = Math.min(i, j); k < Math.max(i, j); k++) s += appr([mem[k].lat, mem[k].lon], [mem[k + 1].lat, mem[k + 1].lon]); return s; };
  const spd = tg => tg.route === 'subway' ? 9.5 : 5.5; // m/s (metro ~35 km/soat, avtobus ~20 km/soat)
  const ride = (x, i, j) => ({ x, i, j, len: segLen(x.mem, i, j), n: j - i });
  const plans = [];
  // To'g'ridan-to'g'ri
  info.filter(x => x.ia >= 0 && x.ib > x.ia).forEach(x => { const rd = ride(x, x.ia, x.ib); plans.push({ legs: [rd], wA: x.da, wB: x.db, wT: 0, time: x.da / 1.3 + 360 + rd.len / spd(x.tg) + x.db / 1.3 }); });
  // Bitta o'tish bilan
  const RA = info.filter(x => x.ia >= 0), RB = info.filter(x => x.ib >= 0);
  for (const x of RA) for (const y of RB) {
    if (x.rel.id === y.rel.id || (x.tg.ref && x.tg.ref === y.tg.ref && x.tg.route === y.tg.route)) continue;
    let best = null;
    for (let i = x.ia + 1; i < x.mem.length; i++) for (let j = 0; j < y.ib; j++) {
      const d = appr([x.mem[i].lat, x.mem[i].lon], [y.mem[j].lat, y.mem[j].lon]); if (d > 300) continue;
      const r1 = ride(x, x.ia, i), r2 = ride(y, j, y.ib);
      const time = x.da / 1.3 + 360 + r1.len / spd(x.tg) + d / 1.3 + 360 + r2.len / spd(y.tg) + y.db / 1.3;
      if (!best || time < best.time) best = { legs: [r1, r2], wA: x.da, wB: y.db, wT: d, time };
    }
    if (best) plans.push(best);
  }
  const key = p => p.legs.map(l => l.x.tg.route + ':' + (l.x.tg.ref || l.x.tg.name)).join('>');
  const uniq = new Map(); plans.sort((a, b) => a.time - b.time).forEach(p => { if (!uniq.has(key(p))) uniq.set(key(p), p); });
  const list = [...uniq.values()].sort((a, b) => (a.legs.length - b.legs.length) * 600 + a.time - b.time).slice(0, 6);
  const realtime = `<a class="btn" href="${yandexUrl(S.from, S.to, 'mt')}" target="_blank" rel="noopener">📡 ${esc(t('realtime'))}</a>`;
  if (!list.length) { out.innerHTML = `<p class="empty">🚌 ${esc(t('busNone'))}</p><p class="note">${esc(t('busHint'))}</p><div class="acts">${realtime}</div>`; return; }
  // O'tish bekatlari nomlari (qo'shimcha so'rov)
  const need = new Set(); list.forEach(p => p.legs.forEach(l => { [l.x.mem[l.i].ref, l.x.mem[l.j].ref].forEach(id => { if (!nodes[id]?.tags) need.add(id); }); }));
  if (need.size) try { const r2 = await overpass(`[out:json][timeout:20];node(id:${[...need].slice(0, 60).join(',')});out tags;`); r2.elements.forEach(n => nodes[n.id] = { ...(nodes[n.id] || {}), ...n }); } catch {}
  const RI = { bus: '🚌', trolleybus: '🚎', minibus: '🚐', share_taxi: '🚐', subway: 'Ⓜ️', tram: '🚋', light_rail: '🚈' };
  const col = tg => tg.colour || (tg.route === 'subway' ? '#c0392b' : tg.route === 'trolleybus' ? '#16a085' : tg.route === 'minibus' || tg.route === 'share_taxi' ? '#e67e22' : '#1a9ad6');
  const sn = m => { const n = nodes[m.ref]; return (n && n.tags && nm(n.tags)) || '—'; };
  const F = D.transitFare[S.city];
  const fare = p => F ? F.card + (p.legs.length > 1 ? F.transfer : 0) : null;
  out.innerHTML = `<h4>${esc(t('busLines'))}</h4>` + list.map((p, k) => {
    const legs = p.legs.map((l, i) => `<div class="leg"><span class="line" style="background:${esc(col(l.x.tg))}">${RI[l.x.tg.route] || '🚌'} ${esc(l.x.tg.ref || '?')}</span>
      <div><small>${esc(t('board'))}: <b>${esc(sn(l.x.mem[l.i]))}</b></small><small>${l.n} ${esc(t('stops'))} · ~${fmtT(l.len / spd(l.x.tg.route ? l.x.tg : {}))}</small><small>${esc(t('alight'))}: <b>${esc(sn(l.x.mem[l.j]))}</b></small></div></div>` +
      (i === 0 && p.legs.length > 1 ? `<div class="legw">🔁 ${esc(t('transfer'))} · 🚶 ${fmtD(p.wT)}</div>` : '')).join('');
    const fr = fare(p);
    return `<div class="plan" data-plan="${k}"><div class="ph"><b>${fmtT(p.time)}</b><span class="tagx">${esc(p.legs.length > 1 ? t('withTransfer') : t('direct'))}</span>${fr ? `<span class="fare">💳 ${fmtN(fr)} so'm</span>` : ''}</div>
      <div class="legw">🚶 ${fmtD(p.wA)} → 🚏</div>${legs}<div class="legw">🚏 → 🚶 ${fmtD(p.wB)} → 🏁</div></div>`;
  }).join('') +
    `<div class="item"><div class="ic" style="background:var(--tealS)">💳</div><div class="bd"><b>${esc(t('fareBus'))}</b><small>${F ? `${esc(t('cardPay'))}: ${fmtN(F.card)} · ${esc(t('cash'))}: ${fmtN(F.cash)} · ${esc(t('transfer'))}: ${fmtN(F.transfer)} so'm (1 h) · <a href="${esc(F.src)}" target="_blank" rel="noopener">${esc(t('source'))}</a>` : esc(t('fareNoData'))}</small></div></div>
    <div class="acts">${realtime}</div><p class="note">${esc(t('busHint'))}</p>`;
  const draw = k => {
    const p = list[k]; routeLayer.clearLayers(); endMarkers(); const pts = [[S.from.lat, S.from.lon], [S.to.lat, S.to.lon]];
    p.legs.forEach(l => {
      const c = col(l.x.tg), seg = l.x.mem.slice(l.i, l.j + 1).map(m => [m.lat, m.lon]);
      L.polyline(seg, { color: '#fff', weight: 10, opacity: .9 }).addTo(routeLayer); L.polyline(seg, { color: c, weight: 6 }).addTo(routeLayer);
      [l.x.mem[l.i], l.x.mem[l.j]].forEach(m => { pts.push([m.lat, m.lon]); L.marker([m.lat, m.lon], { icon: pinIcon('🚏', c) }).bindPopup(esc(sn(m))).addTo(routeLayer); });
    });
    const a0 = p.legs[0].x.mem[p.legs[0].i], bN = p.legs[p.legs.length - 1].x.mem[p.legs[p.legs.length - 1].j];
    L.polyline([[S.from.lat, S.from.lon], [a0.lat, a0.lon]], { color: '#555', weight: 3, dashArray: '3 8' }).addTo(routeLayer);
    L.polyline([[bN.lat, bN.lon], [S.to.lat, S.to.lon]], { color: '#555', weight: 3, dashArray: '3 8' }).addTo(routeLayer);
    if (p.legs.length > 1) { const m1 = p.legs[0].x.mem[p.legs[0].j], m2 = p.legs[1].x.mem[p.legs[1].i]; L.polyline([[m1.lat, m1.lon], [m2.lat, m2.lon]], { color: '#555', weight: 3, dashArray: '3 8' }).addTo(routeLayer); }
    map.fitBounds(L.latLngBounds(pts), { padding: [50, 50] });
    $$('[data-plan]').forEach(x => x.classList.toggle('on', +x.dataset.plan === k));
  };
  $$('[data-plan]').forEach(x => x.onclick = () => draw(+x.dataset.plan)); draw(0);
}

/* ---------- Shaharlararo qatnov: poyezd, avtobus, aviareys, vokzallar ---------- */
async function renderInter() {
  const el = $('#pane-inter'), c = city();
  const others = D.cities.filter(x => x.id !== c.id).sort((a, b) => cname(a).localeCompare(cname(b)));
  el.innerHTML = `<div class="tick">${D.intercity.map(x => `<a class="tk" href="${esc(x.url)}" target="_blank" rel="noopener"><span>${x.ic}</span><b>${esc(t(x.k))}</b><small>${esc(x.name)}</small></a>`).join('')}</div>
    <h4>${esc(t('toCity'))}</h4><div class="row"><select id="icTo" class="citysel" style="flex:1">${others.map(x => `<option value="${x.id}">${esc(cname(x))}</option>`).join('')}</select><button class="primary" id="icGo" style="flex:none">${esc(t('go'))}</button></div><div id="icOut"></div>
    <h4>🚉 ${esc(t('hubs'))} — ${esc(cname(c))}</h4><div id="icHubs"><p class="empty">${esc(t('loading'))}</p></div>`;
  $('#icGo').onclick = () => interTrip(c, cityById($('#icTo').value));
  // Vokzal, avtovokzal, aeroportlar — OSM'dan jonli, internetsiz bo'lsa yuklangan paketdan
  let hubs = [];
  const kind = tg => tg.aeroway ? 'air' : tg.amenity === 'bus_station' ? 'bus' : 'rail';
  try {
    if (!online()) throw 0;
    const r = await overpass(`[out:json][timeout:25];(nwr["railway"="station"]["station"!="subway"]["subway"!="yes"](around:25000,${c.c[0]},${c.c[1]});nwr["amenity"="bus_station"](around:25000,${c.c[0]},${c.c[1]});nwr["aeroway"="aerodrome"]["iata"](around:45000,${c.c[0]},${c.c[1]}););out center tags;`);
    hubs = r.elements.map(e => ({ id: e.type + '/' + e.id, lat: e.lat ?? e.center?.lat, lon: e.lon ?? e.center?.lon, tags: e.tags || {} })).filter(x => x.lat != null && nm(x.tags));
  } catch {
    hubs = Off.poisIn(L.latLngBounds([c.c[0] - .35, c.c[1] - .45], [c.c[0] + .35, c.c[1] + .45]), tg => (tg.railway === 'station' && tg.station !== 'subway' && tg.subway !== 'yes') || tg.amenity === 'bus_station' || tg.aeroway === 'aerodrome');
  }
  hubs.forEach(h => { h.k = kind(h.tags); h.name = nm(h.tags); h.cat = 'taxi'; });
  interHubs = hubs;
  const ord = { air: 0, rail: 1, bus: 2 }, icn = { air: '✈️', rail: '🚆', bus: '🚌' };
  hubs.sort((a, b) => ord[a.k] - ord[b.k] || dist(c.c, [a.lat, a.lon]) - dist(c.c, [b.lat, b.lon]));
  $('#icHubs').innerHTML = hubs.length ? hubs.slice(0, 20).map(h => `<div class="item"><div class="ic" style="background:var(--tealS)">${icn[h.k]}</div><div class="bd"><b>${esc(h.name)}${h.tags.iata ? ` <span class="okb">${esc(h.tags.iata)}</span>` : ''}</b>
    <small>${fmtD(dist(S.me ? [S.me.lat, S.me.lon] : c.c, [h.lat, h.lon]))}</small>
    <div class="acts"><button class="btn call" data-rt="${esc(h.id)}" data-mode="taxi">🚕 ${esc(t('dir'))}</button><button class="btn" data-rt="${esc(h.id)}" data-mode="bus">🚌</button><button class="btn" data-drv="${esc(h.id)}">🗣️ ${esc(t('showDriver'))}</button></div></div></div>`).join('')
    : `<p class="empty">${esc(online() ? t('nothing') : t('offNoPack'))}</p>`;
}
async function interTrip(a, b) {
  const out = $('#icOut'); out.innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  const r = await osrm('car', { lat: a.c[0], lon: a.c[1] }, { lat: b.c[0], lon: b.c[1] });
  const air = D.airports[a.id] && D.airports[b.id];
  out.innerHTML = `<div class="sum"><b>${esc(cname(a))} → ${esc(cname(b))}</b><span>${r ? fmtD(r.distance) + ' · 🚗 ' + fmtT(r.duration) : fmtD(dist(a.c, b.c)) + ' ✈︎'}</span></div>
    <div class="tick">${D.intercity.map(x => (x.k !== 'flights' || air) ? `<a class="tk" href="${esc(x.url)}" target="_blank" rel="noopener"><span>${x.ic}</span><b>${esc(t(x.k))}</b><small>${x.k === 'flights' ? esc(D.airports[a.id] + ' → ' + D.airports[b.id]) : esc(x.name)}</small></a>` : '').join('')}</div>
    <p class="note">${esc(t('interNote'))}</p>`;
}

/* ---------- Taksi ---------- */
function taxiFor(c) { return D.taxi[c.id] || []; }
function taxiCard(x) {
  const short = x.phone && /^\d{3,4}$/.test(x.phone);
  return `<div class="item"><div class="ic tx">${short ? `<b>${esc(x.phone)}</b>` : '🚕'}</div><div class="bd"><b>${esc(x.name)}${x.v === false ? `<span class="warn">${esc(t('unverified'))}</span>` : ''}</b>
    <small>${short ? esc(t('shortNum')) + ': ' + esc(x.phone) : x.phone ? esc(x.phone) : ''}${x.alt ? ' · ' + esc(x.alt) : ''}${x.note ? ' · ' + esc(x.note) : ''} ${x.src ? `· <a href="${esc(x.src)}" target="_blank" rel="noopener">${esc(t('source'))}</a>` : ''}</small>
    <div class="acts">${x.phone ? `<a class="btn call" href="tel:${esc(tel(x.phone))}">📞 ${esc(x.phone)}</a>` : ''}${x.alt ? `<a class="btn" href="tel:${esc(tel(x.alt))}">📞 ${esc(x.alt)}</a>` : ''}${x.url ? `<a class="btn" href="${esc(x.url)}" target="_blank" rel="noopener">🌐 ${esc(t('open'))}</a>` : ''}</div></div></div>`;
}
function taxiHtml(compact) {
  const c = city(), mine = taxiFor(c);
  const reg = D.cities.filter(x => x.r === c.r && x.id !== c.id && taxiFor(x).length);
  const apps = D.taxiApps.map(a => `<div class="item"><div class="ic" style="background:var(--tealS)">📱</div><div class="bd"><b>${esc(a.name)}</b><small>${esc(t(a.note))}${a.phone ? ' · ' + esc(a.phone) : ''}</small>
    <div class="acts">${a.phone ? `<a class="btn call" href="tel:${esc(a.phone)}">📞 ${esc(a.phone)}</a>` : ''}<a class="btn" href="${esc(a.url)}" target="_blank" rel="noopener">🌐 ${esc(t('open'))}</a></div></div></div>`).join('');
  return `<h4>${esc(t('taxiCity'))} — ${esc(cname(c))}</h4>${mine.map(taxiCard).join('') || `<p class="note">${esc(t('noCityTaxi'))}</p>`}` +
    (reg.length ? `<h4>${esc(t('alsoIn'))}: ${esc(nameL(regionOf(c)))}</h4>` + reg.map(x => `<p class="note"><b>${esc(cname(x))}</b></p>` + taxiFor(x).map(taxiCard).join('')).join('') : '') +
    `<h4>${esc(t('taxiApps'))}</h4>${apps}` + (compact ? '' : `<button class="btn" id="taxiMap" style="margin-top:8px">🗺️ ${esc(t('taxiLocal'))}</button>`);
}
function renderTaxi() { $('#pane-taxi').innerHTML = taxiHtml(false); const b = $('#taxiMap'); if (b) b.onclick = () => { initMap(); map.setView(map.getZoom() < 13 ? city().c : map.getCenter(), Math.max(13, map.getZoom())); setCat('taxi'); }; }
function renderSos() {
  $('#pane-sos').innerHTML = D.emergency.map(e => `<div class="item"><a class="btn big red" href="tel:${e.n}">${e.n}</a><div class="bd"><b>${esc(t(e.k))}</b></div></div>`).join('') +
    `<p class="note">${esc(t('source'))}: ${D.emergencySrc.map(u => `<a href="${u}" target="_blank" rel="noopener">${new URL(u).host}</a>`).join(', ')}</p>
    <div class="acts"><button class="btn" id="sosHosp">🏥 ${esc(t('hospital'))}</button><button class="btn" id="sosPh">💊 ${esc(t('pharmacy'))}</button><button class="btn" data-go="tr">🗣️ ${esc(t('trNav'))}</button></div>`;
  $('#sosHosp').onclick = () => { initMap(); if (S.me) map.setView([S.me.lat, S.me.lon], 14); setCat('hospital'); };
  $('#sosPh').onclick = () => { initMap(); if (S.me) map.setView([S.me.lat, S.me.lon], 15); setCat('pharmacy'); };
}

/* ---------- Internetsiz xarita paneli ---------- */
function renderOff() {
  const el = $('#pane-off'), c = city(), m = Off.list();
  el.innerHTML = `<p class="note">${esc(t('offDesc'))}</p>
    <div class="acts"><button class="btn call" data-dl="5">⬇️ ${esc(cname(c))} — ${esc(t('r5'))}</button><button class="btn call" data-dl="12">⬇️ ${esc(cname(c))} — ${esc(t('r12'))}</button><button class="btn" data-dl="view">⬇️ ${esc(t('dlView'))}</button></div>
    <div id="dlSt"></div><h4>📦 ${esc(t('downloaded'))}</h4>` +
    (m.length ? m.map(x => `<div class="item"><div class="ic" style="background:var(--tealS)">🗺️</div><div class="bd"><b>${esc(x.name)}</b><small>${x.ways} ${esc(t('streetsN'))} · ${x.pois} ${esc(t('placesN'))}${x.houses ? ` · ${x.houses} 🏠` : ''} · ${x.mb} MB · ${new Date(x.created).toLocaleDateString()}</small>
      <div class="acts"><button class="btn" data-pshow="${x.id}">🗺️</button><button class="btn" data-pdel="${x.id}">🗑️ ${esc(t('del'))}</button></div></div></div>`).join('') : `<p class="note">—</p>`) +
    `<label class="sw"><input type="checkbox" id="forceOff" ${S.forceOff ? 'checked' : ''}><span></span>${esc(t('offMode'))}</label>`;
  el.onclick = async e => {
    const d = e.target.closest('[data-dl]'), del = e.target.closest('[data-pdel]'), sh = e.target.closest('[data-pshow]');
    if (d) {
      let bbox, name;
      if (d.dataset.dl === 'view') { initMap(); if (map.getZoom() < 12) { toast(t('zoomMore')); return; } const b = map.getBounds(); bbox = [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()]; name = await label({ lat: map.getCenter().lat, lon: map.getCenter().lng }).catch(() => '') || cname(c); }
      else { const km = +d.dataset.dl, dl = km / 111, dn = km / (111 * Math.cos(c.c[0] * Math.PI / 180)); bbox = [c.c[0] - dl, c.c[1] - dn, c.c[0] + dl, c.c[1] + dn]; name = cname(c) + ' (' + km + ' km)'; }
      $$('[data-dl]').forEach(b => b.disabled = true);
      const st = $('#dlSt'); st.innerHTML = `<div class="prog"><i></i></div><p class="note">${esc(t('downloading'))}</p>`;
      try {
        const info = await Off.download(bbox, name, s => st.querySelector('.note').textContent = s);
        // Audio gid matnlari ham oldindan (internetsiz eshitish uchun)
        await Promise.all(D.sites.filter(s => s.c[0] >= bbox[0] && s.c[0] <= bbox[2] && s.c[1] >= bbox[1] && s.c[1] <= bbox[3]).map(s => Promise.all([wiki(siteQ(s), S.lang, true), wiki(siteQ(s), 'en', true)])));
        toast('✅ ' + t('downloaded') + ': ' + info.name); if (map) offLayer.redraw();
      } catch { toast(t('error')); }
      renderOff(); renderOffCard();
    }
    if (del) { await Off.remove(del.dataset.pdel); if (map) offLayer.redraw(); renderOff(); renderOffCard(); }
    if (sh) { const x = m.find(y => y.id === sh.dataset.pshow); await Off.load(x.id); initMap(); setLayer('off'); map.fitBounds([[x.bbox[0], x.bbox[1]], [x.bbox[2], x.bbox[3]]]); }
  };
  $('#forceOff').onchange = e => { S.forceOff = e.target.checked; initMap(); setLayer(S.forceOff ? 'off' : S.layer); toast(S.forceOff ? '📦 ' + t('offMode') : '🌐'); };
}

/* ---------- Turist uchun aqlli tarjimon ---------- */
async function destNames(p) {
  // Manzil o'zbek va rus tillarida (haydovchi uchun)
  const [uz, ru] = await Promise.all([addressOf(p, 'uz'), addressOf(p, 'ru')]);
  const line = a => [a.road, a.house].filter(Boolean).join(', ');
  return { uzName: p.uzName || uz.name || line(uz) || p.label, uzAddr: [line(uz), uz.mahalla, uz.district, uz.city].filter(Boolean).join(', '),
    ruName: p.ruName || ru.name || line(ru) || '', ruAddr: [line(ru), ru.mahalla, ru.district, ru.city].filter(Boolean).join(', ') };
}
let trMini = null;
async function renderTr() {
  const p = S.to, card = $('#drvCard');
  $('#phr').innerHTML = PHRASES.map((x, i) => `<button class="phr" data-ph="${i}"><b>${esc(x[S.lang] || x.en)}</b><span>${esc(x.uz)}</span><small>${esc(x.ru)}</small></button>`).join('');
  $('#phr').onclick = e => { const b = e.target.closest('[data-ph]'); if (!b) return; const x = PHRASES[+b.dataset.ph]; showBig(x.uz, x.ru, x[S.lang] || x.en); };
  if (!p) { card.innerHTML = `<p class="empty">📍 ${esc(t('destFirst'))}</p><div class="acts" style="justify-content:center"><button class="btn call" id="trPick">🗺️ ${esc(t('pickOnMap'))}</button><button class="btn" id="trMe">📍 ${esc(t('myLocation'))}</button></div>`;
    $('#trPick').onclick = () => { go('map'); S.pick = 'tr'; toast(t('pickOnMap')); };
    $('#trMe').onclick = () => locate(m => { S.to = { ...m }; renderTr(); });
    return; }
  card.innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  const n = await destNames(p);
  const d = S.me ? dist([S.me.lat, S.me.lon], [p.lat, p.lon]) : null;
  card.innerHTML = `<div class="drv" id="drvBig">
      <small class="kick">🇺🇿 Haydovchi uchun · Для водителя</small>
      <p class="ask">Iltimos, meni shu manzilga olib boring:</p>
      <h2>${esc(n.uzName || '—')}</h2>${n.uzAddr && n.uzAddr !== n.uzName ? `<p class="adr2">${esc(n.uzAddr)}</p>` : ''}
      <p class="ask ru">Пожалуйста, отвезите меня сюда:</p><h3>${esc(n.ruName || n.uzName)}</h3>${n.ruAddr ? `<p class="adr2">${esc(n.ruAddr)}</p>` : ''}
      <div id="trMap" class="trmap"></div>
      <p class="coord">📍 ${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}${d != null ? ' · ' + fmtD(d) : ''}</p>
      <p class="mine">${esc(t('to'))}: ${esc(p.label || n.uzName)}</p>
    </div>
    <div class="acts"><button class="btn call" id="trSpeak">${ic('vol')} ${esc(t('speak'))}</button><button class="btn" id="trFull">⛶ ${esc(t('fullScreen'))}</button>
      <a class="btn" href="${yGoUrl(S.me, p)}" target="_blank" rel="noopener">🚕 ${esc(t('openYGo'))}</a><button class="btn" id="trRoute">🧭 ${esc(t('dir'))}</button><button class="btn" id="trChange">✎</button></div>`;
  setTimeout(() => {
    if (trMini) { trMini.remove(); trMini = null; }
    trMini = L.map('trMap', { zoomControl: false, attributionControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false, touchZoom: false, keyboard: false }).setView([p.lat, p.lon], 16);
    (online() ? L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', { subdomains: 'abcd' }) : Off.makeLayer()).addTo(trMini);
    L.marker([p.lat, p.lon], { icon: pinIcon('🏁', '#d64545') }).addTo(trMini);
  }, 30);
  $('#trSpeak').onclick = () => { if (!speak(`Iltimos, meni shu manzilga olib boring: ${n.uzName}. ${n.uzAddr}`, 'uz')) speak(`Пожалуйста, отвезите меня сюда: ${n.ruName || n.uzName}. ${n.ruAddr}`, 'ru') || toast(t('noVoice')); };
  $('#trFull').onclick = () => { const el = $('#drvBig'); (el.requestFullscreen || el.webkitRequestFullscreen || (() => {})).call(el); };
  $('#trRoute').onclick = () => routeTo(p, 'taxi');
  $('#trChange').onclick = () => { S.to = null; renderTr(); };
}
function showBig(uz, ru, mine) {
  $('#bigTxt').innerHTML = `<h2>${esc(uz)}</h2><h3>${esc(ru)}</h3><p>${esc(mine)}</p>`; $('#big').hidden = false;
  speak(uz, 'uz') || speak(ru, 'ru');
}
$('#big').onclick = () => { $('#big').hidden = true; window.speechSynthesis && speechSynthesis.cancel(); };
// Erkin matn tarjimasi (MyMemory — internet kerak)
async function mt(text, from, to) {
  const r = await fetchJ('https://api.mymemory.translated.net/get?' + new URLSearchParams({ q: text, langpair: from + '|' + to }));
  return r.responseData && r.responseData.translatedText;
}
$$('#trDir button').forEach(b => b.onclick = () => { S.trDir = b.dataset.d; $$('#trDir button').forEach(x => x.classList.toggle('on', x === b)); $('#trIn').placeholder = S.trDir === 'to' ? t('typeHere') : t('driverSays') + '…'; });
$('#trGo').onclick = async () => {
  const v = $('#trIn').value.trim(); if (!v) return; const o = $('#trOut');
  if (!online()) { o.innerHTML = `<p class="note">${esc(t('error'))} — ${esc(t('phrases'))} ↓</p>`; return; }
  o.innerHTML = `<p class="note">${esc(t('loading'))}</p>`;
  try {
    if (S.trDir === 'to') {
      const src = S.lang === 'uz' ? 'en' : S.lang;
      const [uz, ru] = await Promise.all([S.lang === 'uz' ? v : mt(v, src, 'uz'), S.lang === 'ru' ? v : mt(v, src, 'ru')]);
      o.innerHTML = `<button class="phr big1" id="trShow"><span>${esc(uz)}</span><small>${esc(ru)}</small></button><p class="note">🤖 ${esc(t('machine'))} · MyMemory</p>`;
      $('#trShow').onclick = () => showBig(uz, ru, v);
    } else {
      const res = await mt(v, 'uz', S.lang === 'uz' ? 'en' : S.lang);
      o.innerHTML = `<div class="phr big1"><b>${esc(res)}</b><small>${esc(v)}</small></div><p class="note">🤖 ${esc(t('machine'))} · MyMemory</p>`;
      speak(res, S.lang);
    }
  } catch { o.innerHTML = `<p class="note">${esc(t('error'))}</p>`; }
};
$('#trMic').onclick = () => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition; if (!SR) { toast(t('error')); return; }
  const r = new SR(); r.lang = S.trDir === 'to' ? (BCP[S.lang] || 'en-US') : 'uz-UZ'; r.interimResults = false;
  $('#trMic').classList.add('rec'); r.onresult = e => { $('#trIn').value = e.results[0][0].transcript; $('#trGo').click(); };
  r.onend = () => $('#trMic').classList.remove('rec'); r.onerror = () => $('#trMic').classList.remove('rec'); r.start();
};

function renderAll() {
  renderHome(); renderTaxi(); renderSos(); renderPlaces(S.cat ? lastPois : []);
  if (S.view === 'sites') renderSites(); if (S.view === 'saved') renderSaved(); if (S.view === 'tr') renderTr(); if (S.view === 'plan') renderPlan(); if (S.view === 'profile') renderProfile();
  if ($('#pane-inter').classList.contains('on')) renderInter(); if ($('#pane-off').classList.contains('on')) renderOff();
  paintIcons();
}

// Sahifa aylantirilganda yuqori panel shishasimon fon oladi
['home', 'sites', 'tr', 'saved', 'plan', 'profile'].forEach(id => $('#' + id).addEventListener('scroll', e => $('#top').classList.toggle('solid', e.target.scrollTop > 30), { passive: true }));

/* ---------- Ishga tushirish ---------- */
S.siteFilter = S.city;
paintIcons(); setMode('car'); tab('places'); applyLang(); go('home');
Off.warm().then(() => { if (map && offLayer) offLayer.redraw(); renderOffCard(); });
if (S.audioAuto) setAudioAuto(true);
// Joylashuvga qarab shahar va viloyat foni avtomatik
locate(me => {
  const [c, d] = nearestCity([me.lat, me.lon]);
  if (d < 60000 && c.id !== S.city) { setCity(c.id, true); toast('📍 ' + t('youAreIn') + ' ' + cname(c) + ' · ' + nameL(regionOf(c))); }
  else renderNear();
}, true);
if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
})();
