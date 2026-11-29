/* UZB Map — O'zbekiston uchun xarita, yo'nalish, taksi va tarixiy obidalar.
 * Ma'lumot manbalari (hammasi ochiq va ishonchli):
 *  - Xarita va joylar: OpenStreetMap (Overpass API) — ko'cha, mahalla, oshxona, mehmonxona, bank, shifoxona...
 *  - Qidiruv: Nominatim (OSM)        - Yo'l: OSRM (mashina / piyoda)
 *  - Avtobus/metro liniyalari: OSM jamoat transporti marshrutlari (Overpass)
 *  - Rasmlar va tarix: Vikipediya (tanlangan tilda)   - Ob-havo: Open-Meteo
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
};
const t = k => (I18N[S.lang] && I18N[S.lang][k]) || I18N.en[k] || k;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const cityById = id => D.cities.find(c => c.id === id);
const city = () => cityById(S.city) || D.cities[0];
const cname = c => c[S.lang] || (S.lang === 'uz' ? c.uz : c.en);
const ctag = c => c.tag ? (S.lang === 'uz' ? c.tag[0] : c.tag[1]) : t('country');
const sname = s => (S.lang === 'uz' ? s.uz : (WC[siteQ(s) + '|' + S.lang]?.title && WC[siteQ(s) + '|' + S.lang].lang === S.lang ? WC[siteQ(s) + '|' + S.lang].title : s.en));
const sdesc = s => (S.lang === 'uz' ? s.d[0] : s.d[1]);
const siteId = s => 'site:' + s.city + ':' + s.en;
const siteQ = s => s.w || (s.en + ' ' + (cityById(s.city)?.en || ''));
const dist = (a, b) => { const R = 6371e3, r = Math.PI / 180, dLa = (b[0] - a[0]) * r, dLo = (b[1] - a[1]) * r; const x = Math.sin(dLa / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLo / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); };
const fmtD = m => m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km';
const fmtT = s => { const m = Math.round(s / 60); return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min'; };
const fmtN = n => new Intl.NumberFormat(S.lang === 'uz' ? 'uz-UZ' : S.lang).format(n);
const tel = n => String(n).replace(/[^\d+]/g, '');
let toastT;
function toast(m, ms = 2600) { const el = $('#toast'); el.textContent = m; el.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => el.hidden = true, ms); }

/* ---------- SVG belgilar ---------- */
const IC = {
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
  nav: '<path d="M3 11 21 3l-8 18-2-8z"/>',
  landmark: '<path d="M3 21h18M5 21v-9M19 21v-9M9.5 21v-9M14.5 21v-9M2 12l10-7 10 7z"/>',
  heart: '<path d="M12 20s-7-4.4-9-9a5 5 0 0 1 9-3 5 5 0 0 1 9 3c-2 4.6-9 9-9 9z"/>',
  phone: '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/>',
  car: '<path d="M4 16V12l2-5h12l2 5v4zM4 16v3M20 16v3"/><circle cx="8" cy="13" r="1"/><circle cx="16" cy="13" r="1"/>',
  lang: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
  pin: '<path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  chev: '<path d="m9 6 6 6-6 6"/>',
  locate: '<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
};
const svg = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${IC[k] || ''}</svg>`;
const ic = k => `<i data-ic="${k}">${svg(k)}</i>`;
function paintIcons(root = document) { root.querySelectorAll('i[data-ic]').forEach(el => { if (!el.firstChild) el.innerHTML = svg(el.dataset.ic); }); }

/* ---------- Vikipediya: rasm + ma'lumot (tanlangan tilda) ---------- */
const WC = LS.get('wiki2', {});
let wSaveT; const wSave = () => { clearTimeout(wSaveT); wSaveT = setTimeout(() => LS.set('wiki2', WC), 800); };
const wInflight = {};
function wiki(q, lang = S.lang) {
  const key = q + '|' + lang;
  if (WC[key]) return Promise.resolve(WC[key]);
  if (wInflight[key]) return wInflight[key];
  return wInflight[key] = (async () => {
    const p = new URLSearchParams({ action: 'query', format: 'json', origin: '*', generator: 'search', gsrsearch: q, gsrlimit: '1',
      prop: 'pageimages|extracts|info' + (lang !== 'en' ? '|langlinks' : ''), piprop: 'thumbnail|original', pithumbsize: '900',
      exintro: '1', explaintext: '1', exsentences: '4', inprop: 'url' });
    if (lang !== 'en') p.set('lllang', lang);
    const r = await fetch('https://en.wikipedia.org/w/api.php?' + p).then(r => r.json());
    const pg = r.query && Object.values(r.query.pages)[0];
    if (!pg) return null;
    const o = { img: pg.thumbnail?.source || null, big: pg.original?.source || null, title: pg.title, text: pg.extract || '', url: pg.fullurl, lang: 'en' };
    const ll = pg.langlinks && pg.langlinks[0];
    if (lang !== 'en' && ll) {
      try {
        const r2 = await fetch(`https://${lang}.wikipedia.org/w/api.php?` + new URLSearchParams({ action: 'query', format: 'json', origin: '*', prop: 'extracts|info', exintro: '1', explaintext: '1', exsentences: '4', inprop: 'url', redirects: '1', titles: ll['*'] })).then(r => r.json());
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
  $('#langBtn').textContent = L[2] + ' ' + L[0].toUpperCase();
  $$('[data-t]').forEach(el => el.textContent = t(el.dataset.t));
  $$('[data-ph]').forEach(el => el.placeholder = t(el.dataset.ph));
  $('#langMenu').innerHTML = LANGS.map(l => `<button data-l="${l[0]}" class="${l[0] === S.lang ? 'on' : ''}">${l[2]} ${l[1]}</button>`).join('');
  fillCitySel(); renderCats(); renderAll();
}
$('#langBtn').onclick = e => { e.stopPropagation(); $('#langMenu').hidden = !$('#langMenu').hidden; };
$('#langMenu').onclick = e => { const b = e.target.closest('[data-l]'); if (!b) return; S.lang = b.dataset.l; LS.set('lang', S.lang); $('#langMenu').hidden = true; applyLang(); };
document.addEventListener('click', e => { if (!e.target.closest('.langwrap')) $('#langMenu').hidden = true; if (!e.target.closest('.search')) $('#sugg').hidden = true; });

/* ---------- Shahar ---------- */
function fillCitySel() {
  const opts = D.cities.map(c => `<option value="${c.id}" ${c.id === S.city ? 'selected' : ''}>${esc(cname(c))}</option>`).join('');
  $('#citySel').innerHTML = opts; $('#citySel2').innerHTML = opts;
}
function setCity(id, fly = true) {
  if (!cityById(id)) return;
  S.city = id; LS.set('city', id); S.siteFilter = id;
  $('#citySel').value = id; $('#citySel2').value = id;
  if (map && fly) map.setView(city().c, city().z);
  renderAll();
}
$('#citySel').onchange = e => setCity(e.target.value);
$('#citySel2').onchange = e => setCity(e.target.value);
const nearestCity = p => D.cities.map(c => [c, dist(p, c.c)]).sort((a, b) => a[1] - b[1])[0];

/* ---------- Ko'rinishlar (navigatsiya) ---------- */
function go(v) {
  if (v === 'route') { go('map'); tab('route'); if (!S.from && S.me) setFrom(S.me, t('myLocation')); return; }
  S.view = v; document.body.dataset.view = v;
  $$('.nv').forEach(b => b.classList.toggle('on', b.dataset.go === v));
  if (v === 'map') { initMap(); setTimeout(() => map.invalidateSize(), 50); }
  if (v === 'home') setTimeout(() => mini && mini.invalidateSize(), 50);
  if (v === 'sites') renderSites();
  if (v === 'saved') renderSaved();
}
document.addEventListener('click', e => { const b = e.target.closest('[data-go]'); if (b) go(b.dataset.go); });
$('#sosTop').onclick = () => { go('map'); tab('sos'); };
$('#fOpen').onclick = () => go('map');

/* ---------- Bosh sahifa ---------- */
let heroIdx = 0, heroT, heroList = [];
function heroQueries() { const c = city(); return [c.hero || (c.en + ' Uzbekistan'), ...D.sites.filter(s => s.city === c.id).map(siteQ)]; }
function startHero() {
  clearInterval(heroT); heroList = heroQueries(); heroIdx = 0; showHero();
  heroT = setInterval(() => { heroIdx = (heroIdx + 1) % heroList.length; showHero(); }, 9000);  // fon rasmi avtomatik almashadi
}
let heroFlip = false;
function showHero() {
  const q = heroList[heroIdx]; if (!q) return;
  wiki(q).then(o => {
    const src = o && (o.big || o.img); if (!src) { if (heroList.length > 1 && heroIdx === 0) { heroIdx = 1; showHero(); } return; }
    const im = new Image(); im.onload = () => {
      heroFlip = !heroFlip; const on = $(heroFlip ? '.hb.a' : '.hb.b'), off = $(heroFlip ? '.hb.b' : '.hb.a');
      on.style.backgroundImage = `url("${src}")`; on.classList.add('on'); off.classList.remove('on');
    }; im.src = src;
  });
}
function renderHome() {
  const c = city(), sites = D.sites.filter(s => s.city === c.id);
  $('#fCity').textContent = cname(c); $('#fTag').textContent = ctag(c);
  $('#fSites').textContent = sites.length; $('#fLoc').textContent = cname(c) + ', ' + t('country');
  setImg($('#fImg'), sites[0] ? siteQ(sites[0]) : (c.hero || c.en + ' Uzbekistan'), true);
  startHero(); renderWeather(); renderMini(); renderNear(); renderPop(); renderQuick();
}
const WMO = c => c === 0 ? '☀️' : c <= 2 ? '🌤️' : c === 3 ? '☁️' : c <= 48 ? '🌫️' : c <= 57 ? '🌦️' : c <= 67 ? '🌧️' : c <= 77 ? '🌨️' : c <= 82 ? '🌧️' : c <= 86 ? '🌨️' : '⛈️';
async function renderWeather() {
  const c = city(); $('#wCity').textContent = cname(c);
  const now = new Date();
  $('#wDate').textContent = S.lang === 'uz'
    ? ['Yak', 'Dush', 'Sesh', 'Chor', 'Pay', 'Jum', 'Shan'][now.getDay()] + ', ' + now.getDate() + '-' + ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'][now.getMonth()]
    : new Intl.DateTimeFormat(S.lang, { weekday: 'short', day: 'numeric', month: 'short' }).format(now);
  try {
    const r = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${c.c[0]}&longitude=${c.c[1]}&current=temperature_2m,weather_code,is_day&hourly=temperature_2m,weather_code&forecast_days=2&timezone=auto`).then(r => r.json());
    if (c.id !== S.city) return;
    $('#wIc').textContent = r.current.is_day ? WMO(r.current.weather_code) : (r.current.weather_code <= 1 ? '🌙' : WMO(r.current.weather_code));
    $('#wT').textContent = Math.round(r.current.temperature_2m) + '°';
    $('#wD').textContent = t('now');
    const i0 = Math.max(0, r.hourly.time.indexOf(r.current.time.slice(0, 13) + ':00'));
    $('#wH').innerHTML = [0, 3, 6, 9, 12].map(k => { const i = i0 + k; if (i >= r.hourly.time.length) return ''; const h = +r.hourly.time[i].slice(11, 13);
      return `<div><small>${k ? String(h).padStart(2, '0') + ':00' : esc(t('now'))}</small><span>${(h < 6 || h >= 20) && r.hourly.weather_code[i] <= 1 ? '🌙' : WMO(r.hourly.weather_code[i])}</span><b>${Math.round(r.hourly.temperature_2m[i])}°</b></div>`; }).join('');
  } catch { $('#wD').textContent = ''; }
}
let mini, miniLayer;
function renderMini() {
  if (!window.L) return;
  if (!mini) {
    mini = L.map('mini', { zoomControl: false, attributionControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false, touchZoom: false, boxZoom: false, keyboard: false, tap: false });
    L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', { subdomains: 'abcd', maxZoom: 19 }).addTo(mini);
    miniLayer = L.layerGroup().addTo(mini);
    $('#mini').onclick = () => go('map');
  }
  miniLayer.clearLayers();
  const c = city(), sites = D.sites.filter(s => s.city === c.id).slice(0, 5);
  if (!sites.length) { mini.setView(c.c, c.z); return; }
  sites.forEach(s => {
    const el = document.createElement('div'); el.className = 'phpin'; const im = document.createElement('img'); el.appendChild(im);
    L.marker(s.c, { icon: L.divIcon({ html: el, className: '', iconSize: [46, 46], iconAnchor: [23, 23] }), interactive: false }).addTo(miniLayer);
    wiki(siteQ(s)).then(o => { if (o && o.img) im.src = o.img; });
  });
  if (sites.length > 1) L.polyline(sites.map(s => s.c), { color: '#1f6f66', weight: 2, dashArray: '4 7', opacity: .8 }).addTo(miniLayer);
  const b = L.latLngBounds(sites.map(s => s.c));
  setTimeout(() => { mini.invalidateSize(); sites.length > 1 ? mini.fitBounds(b, { padding: [40, 40], maxZoom: 15 }) : mini.setView(sites[0].c, 15); }, 60);
}
function renderNear() {
  const c = city(), ref = S.me ? [S.me.lat, S.me.lon] : c.c;
  const all = D.sites.map(s => [s, dist(ref, s.c)]).sort((a, b) => a[1] - b[1]);
  const [s, d] = all[0] || [];
  if (!s) { $('#near').hidden = true; return; }
  $('#near').hidden = false;
  $('#nBody').innerHTML = `<div class="nb"><img alt=""></div><div class="ninfo"><b>${esc(sname(s))}</b>
    <small>${ic('pin')}${esc(cname(cityById(s.city)))}</small><small>${ic('nav')}${fmtD(d)}${s.y ? ' · ' + esc(s.y) : ''}</small></div><span class="chev">${svg('chev')}</span>`;
  setImg($('#nBody img'), siteQ(s)); $('#nBody').onclick = () => openSite(s);
}
function siteCard(s, cls = 'pc') {
  const on = S.saved.some(x => x.id === siteId(s));
  const sub = (cls === 'pc' ? '' : ic('pin')) + `${esc(cname(cityById(s.city)))}${s.y ? ' · ' + esc(s.y) : ''}`;
  return `<div class="${cls}" data-site="${esc(siteId(s))}"><div class="im"><img alt="" data-q="${esc(siteQ(s))}"></div>
    <button class="heart ${on ? 'on' : ''}" data-save="${esc(siteId(s))}">${svg('heart')}</button>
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
const QUICK = ['food', 'hotel', 'bank', 'hospital', 'pharmacy', 'taxi', 'metro', 'fuel', 'mahalla', 'bus'];
function renderQuick() {
  $('#qRow').innerHTML = QUICK.filter(k => k !== 'metro' || city().metro).map(k => `<button class="qb" data-q="${k}"><span style="background:${CATS[k].col}22">${CATS[k].ic}</span>${esc(t(k))}</button>`).join('');
  $('#qRow').onclick = e => { const b = e.target.closest('[data-q]'); if (!b) return; go('map'); map.setView(S.me && dist([S.me.lat, S.me.lon], city().c) < 30000 ? [S.me.lat, S.me.lon] : city().c, 15); setCat(b.dataset.q); };
}

/* ---------- Obida oynasi ---------- */
function openSite(s) {
  const c = cityById(s.city), on = S.saved.some(x => x.id === siteId(s));
  $('#modal').hidden = false; setImg($('#mImg'), siteQ(s), true);
  $('#mBody').innerHTML = `<h2>${esc(sname(s))}</h2><div class="sub">${esc(cname(c))}${s.y ? ' · ' + esc(s.y) : ''}${S.me ? ' · ' + fmtD(dist([S.me.lat, S.me.lon], s.c)) : ''}</div>
    <p>${esc(sdesc(s))}</p><div class="wk" id="wk"><small>${esc(t('fromWiki'))}</small>${esc(t('loading'))}</div>
    <div class="rmodes">${[['foot', '🚶', 'walk'], ['car', '🚗', 'car'], ['bus', '🚌', 'busMode'], ['taxi', '🚕', 'taxiMode']].map(([m, e, k]) => `<button data-rm="${m}"><span>${e}</span>${esc(t(k))}</button>`).join('')}</div>
    <div class="acts" style="margin-top:12px"><button class="btn heart2 ${on ? 'call' : ''}" data-save="${esc(siteId(s))}">♡ ${esc(t('save'))}</button>
    <button class="btn" id="mShow">🗺️ ${esc(t('openMap'))}</button></div>`;
  wiki(siteQ(s)).then(o => { const el = $('#wk'); if (!el) return; el.innerHTML = o && o.text ? `<small>${esc(t('fromWiki'))}</small>${esc(o.text)} <a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(t('details'))} ›</a>` : `<small>${esc(t('fromWiki'))}</small>—`; });
  $('#mBody').querySelectorAll('[data-rm]').forEach(b => b.onclick = () => { closeModal(); routeTo({ lat: s.c[0], lon: s.c[1], label: sname(s) }, b.dataset.rm); });
  $('#mShow').onclick = () => { closeModal(); go('map'); map.setView(s.c, 17); L.popup().setLatLng(s.c).setContent(`<b>${esc(sname(s))}</b>`).openOn(map); };
}
const closeModal = () => $('#modal').hidden = true;
$('#mClose').onclick = closeModal;
$('#modal').onclick = e => { if (e.target.id === 'modal') closeModal(); };
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

/* ---------- Obidalar sahifasi ---------- */
function renderSites() {
  const f = S.siteFilter === undefined ? S.city : S.siteFilter;
  const ids = [...new Set(D.sites.map(s => s.city))];
  $('#siteChips').innerHTML = `<button data-f="" class="${!f ? 'on' : ''}">${esc(t('sitesAll'))}</button>` + ids.map(id => `<button data-f="${id}" class="${f === id ? 'on' : ''}">${esc(cname(cityById(id)))}</button>`).join('');
  $('#siteChips').onclick = e => { const b = e.target.closest('[data-f]'); if (!b) return; S.siteFilter = b.dataset.f || null; renderSites(); };
  const ref = S.me ? [S.me.lat, S.me.lon] : city().c;
  const list = D.sites.filter(s => !f || s.city === f).sort((a, b) => f ? 0 : dist(ref, a.c) - dist(ref, b.c));
  $('#sGrid').innerHTML = list.map(s => siteCard(s, 'sc')).join('') || `<p class="empty">${esc(t('nothing'))}</p>`;
  hookCards($('#sGrid')); paintIcons($('#sGrid'));
}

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
      <button class="btn" data-sd="${i}">✕</button></div></div></div>`;
  }).join('');
  el.onclick = e => {
    const r = e.target.closest('[data-sr]'), d = e.target.closest('[data-sd]'), so = e.target.closest('[data-so]');
    if (r) { const o = S.saved[+r.dataset.sr]; routeTo({ lat: o.lat, lon: o.lon, label: o.name }); }
    if (so) { const o = S.saved[+so.dataset.so]; const s = D.sites.find(x => siteId(x) === o.id); s && openSite(s); }
    if (d) { S.saved.splice(+d.dataset.sd, 1); LS.set('saved', S.saved); renderSaved(); }
  };
}

/* ---------- Kategoriyalar (OpenStreetMap / Overpass) ---------- */
const CATS = {
  food: { ic: '🍽️', col: '#e67e22', z: 15, q: ['nwr["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]'] },
  hotel: { ic: '🏨', col: '#8e44ad', z: 13, q: ['nwr["tourism"~"^(hotel|hostel|guest_house|motel|apartment)$"]'] },
  bank: { ic: '🏦', col: '#2c7be5', z: 15, q: ['nwr["amenity"~"^(bank|atm|bureau_de_change)$"]'] },
  hospital: { ic: '🏥', col: '#d64545', z: 13, q: ['nwr["amenity"~"^(hospital|clinic|doctors)$"]', 'nwr["healthcare"~"^(hospital|clinic|centre)$"]'] },
  pharmacy: { ic: '💊', col: '#16a085', z: 15, q: ['nwr["amenity"="pharmacy"]'] },
  history: { ic: '🏛️', col: '#b8860b', z: 13, q: ['nwr["historic"]["name"]', 'nwr["tourism"~"^(museum|attraction|viewpoint)$"]["name"]'] },
  taxi: { ic: '🚕', col: '#e8b10e', z: 13, q: ['nwr["amenity"="taxi"]', 'nwr["office"="taxi"]'] },
  bus: { ic: '🚏', col: '#1a9ad6', z: 16, q: ['node["highway"="bus_stop"]', 'node["public_transport"="platform"]["bus"="yes"]'] },
  metro: { ic: 'Ⓜ️', col: '#c0392b', z: 12, q: ['nwr["station"="subway"]', 'nwr["railway"="station"]["subway"="yes"]'] },
  fuel: { ic: '⛽', col: '#34495e', z: 14, q: ['nwr["amenity"="fuel"]'] },
  mahalla: { ic: '🏘️', col: '#27ae60', z: 14, q: ['nwr["place"~"^(neighbourhood|quarter|suburb)$"]', 'rel["boundary"="administrative"]["admin_level"~"^(9|10)$"]', 'nwr["name"~"[Mm]ahalla|[Мм]ахалл"]'] },
};
function renderCats() {
  $('#cats').innerHTML = Object.keys(CATS).filter(k => k !== 'metro' || city().metro).map(k => `<button data-c="${k}" class="${S.cat === k ? 'on' : ''}">${CATS[k].ic} ${esc(t(k))}</button>`).join('');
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
let poiReq = 0, poiT, lastPois = [];
async function loadPois() {
  const k = S.cat; if (!k || !map) return;
  const C = CATS[k];
  if (map.getZoom() < C.z) { poiLayer.clearLayers(); $('#pane-places').innerHTML = `<p class="empty">🔍 ${esc(t('zoomIn'))}</p>`; toast(t('zoomIn')); return; }
  const b = map.getBounds(), bb = [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].map(x => x.toFixed(5)).join(',');
  const q = `[out:json][timeout:25];(${C.q.map(x => x + '(' + bb + ');').join('')});out center tags 300;`;
  const id = ++poiReq; $('#pane-places').innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  try {
    const r = await overpass(q); if (id !== poiReq) return;
    const items = r.elements.map(e => ({ id: e.type + '/' + e.id, lat: e.lat ?? e.center?.lat, lon: e.lon ?? e.center?.lon, tags: e.tags || {}, cat: k })).filter(x => x.lat != null && (x.tags.name || k === 'bus' || k === 'bank' || k === 'fuel' || k === 'pharmacy' || k === 'taxi'));
    lastPois = items; drawPois(items); renderPlaces(items);
  } catch { if (id === poiReq) $('#pane-places').innerHTML = `<p class="empty">${esc(t('error'))}</p>`; }
}
const nm = tg => tg['name:' + S.lang] || tg.name || tg['name:en'] || tg['name:uz'] || tg['name:ru'] || tg.ref || '';
const KIND = tg => tg.amenity || tg.tourism || tg.historic || tg.healthcare || tg.place || tg.office || tg.railway || tg.highway || tg.boundary || '';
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
    ${site ? `<a class="btn" href="${esc(/^https?:/.test(site) ? site : 'https://' + site)}" target="_blank" rel="noopener">🌐 ${esc(t('website'))}</a>` : ''}
    <button class="btn" data-sv="${esc(p.id)}">♡</button></div></div>`;
}
let poiLayer;
const pinIcon = (e, col) => L.divIcon({ className: '', html: `<div class="pin" style="background:${col}"><span>${e}</span></div>`, iconSize: [32, 32], iconAnchor: [16, 32], popupAnchor: [0, -30] });
function drawPois(items) {
  poiLayer.clearLayers();
  items.forEach(p => L.marker([p.lat, p.lon], { icon: pinIcon(CATS[p.cat].ic, CATS[p.cat].col), title: poiTitle(p) }).bindPopup(() => poiHtml(p), { maxWidth: 280 }).addTo(poiLayer));
}
function renderPlaces(items) {
  const el = $('#pane-places');
  if (!S.cat) { el.innerHTML = `<p class="empty">${Object.keys(CATS).map(k => CATS[k].ic).join(' ')}<br><br>${esc(t('searchPh'))}</p>`; return; }
  if (!items.length) { el.innerHTML = `<p class="empty">${esc(t('nothing'))}</p>`; return; }
  const ref = S.me && map.getBounds().contains([S.me.lat, S.me.lon]) ? [S.me.lat, S.me.lon] : [map.getCenter().lat, map.getCenter().lng];
  const list = items.map(p => [p, dist(ref, [p.lat, p.lon])]).sort((a, b) => a[1] - b[1]).slice(0, 80);
  el.innerHTML = `<p class="note">${items.length} · OpenStreetMap</p>` + list.map(([p, d]) => {
    const ph = phones(p.tags);
    return `<div class="item"><div class="ic" style="background:${CATS[p.cat].col}22">${CATS[p.cat].ic}</div><div class="bd"><b>${esc(poiTitle(p))}</b>
      <small>${fmtD(d)}${addr(p.tags) ? ' · ' + esc(addr(p.tags)) : ''}</small>${p.tags.opening_hours ? `<small>🕒 ${esc(p.tags.opening_hours)}</small>` : ''}
      <div class="acts"><button class="btn call" data-rt="${esc(p.id)}">🧭 ${esc(t('dir'))}</button><button class="btn" data-fly="${esc(p.id)}">📍</button>
      ${ph[0] ? `<a class="btn" href="tel:${esc(tel(ph[0]))}">📞 ${esc(t('call'))}</a>` : ''}</div></div></div>`;
  }).join('');
}
document.addEventListener('click', e => {
  const r = e.target.closest('[data-rt]'), f = e.target.closest('[data-fly]'), sv = e.target.closest('[data-sv]');
  const find = id => lastPois.find(p => p.id === id) || searchHits.find(p => p.id === id);
  if (r) { const p = find(r.dataset.rt); if (p) { map.closePopup(); routeTo({ lat: p.lat, lon: p.lon, label: poiTitle(p) }); } }
  if (f) { const p = find(f.dataset.fly); if (p) { map.setView([p.lat, p.lon], 18); L.popup({ maxWidth: 280 }).setLatLng([p.lat, p.lon]).setContent(poiHtml(p)).openOn(map); } }
  if (sv) { const p = find(sv.dataset.sv); if (p) toggleSave({ id: p.id, name: poiTitle(p), lat: p.lat, lon: p.lon, cat: p.cat, kind: 'poi' }); }
});

/* ---------- Xarita ---------- */
let map, routeLayer, meMarker, baseOSM, baseSat, satLabels, sat = false;
function initMap() {
  if (map) return;
  map = L.map('map', { zoomControl: true, attributionControl: true }).setView(city().c, city().z);
  baseOSM = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map);
  baseSat = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19, attribution: '© Esri' });
  satLabels = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19 });
  poiLayer = L.layerGroup().addTo(map); routeLayer = L.layerGroup().addTo(map);
  const siteLayer = L.layerGroup().addTo(map);
  D.sites.forEach(s => L.marker(s.c, { icon: pinIcon('🏛️', '#b8860b'), title: s.en }).on('click', () => openSite(s)).addTo(siteLayer));
  map.on('moveend', () => { clearTimeout(poiT); if (S.cat) poiT = setTimeout(loadPois, 700);
    const nc = nearestCity([map.getCenter().lat, map.getCenter().lng]); if (nc[1] < 25000 && nc[0].id !== S.city && map.getZoom() >= 11) { S.city = nc[0].id; LS.set('city', S.city); $('#citySel').value = S.city; $('#citySel2').value = S.city; renderCats(); renderTaxi(); renderHome(); } });
  map.on('click', e => { if (S.pick) { const p = { lat: e.latlng.lat, lon: e.latlng.lng }; const which = S.pick; S.pick = null; label(p).then(l => { p.label = l; which === 'from' ? setFrom(p) : setTo(p); }); } });
  map.on('contextmenu', e => { const p = { lat: e.latlng.lat, lon: e.latlng.lng }; label(p).then(l => { p.label = l; routeTo(p); }); });
  if (S.me) drawMe();
  // Panelni tortib kattalashtirish (telefon)
  const grip = $('#grip'); let y0, h0;
  grip.addEventListener('pointerdown', e => { y0 = e.clientY; h0 = $('#sheet').offsetHeight; grip.setPointerCapture(e.pointerId); });
  grip.addEventListener('pointermove', e => { if (y0 == null) return; const h = Math.min(innerHeight * .85, Math.max(110, h0 + (y0 - e.clientY))); document.documentElement.style.setProperty('--sheetH', h + 'px'); });
  grip.addEventListener('pointerup', () => { y0 = null; map.invalidateSize(); });
}
$('#layerBtn').onclick = () => { sat = !sat; if (sat) { map.removeLayer(baseOSM); baseSat.addTo(map); satLabels.addTo(map); } else { map.removeLayer(baseSat); map.removeLayer(satLabels); baseOSM.addTo(map); } $('#layerBtn').textContent = sat ? '🗺️' : '🛰️'; toast(sat ? t('satellite') : t('streets'), 1200); };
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
$('#locBtn').onclick = () => locate(m => { map.setView([m.lat, m.lon], 16); });
const tab = name => { $$('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name)); $$('.pane').forEach(p => p.classList.toggle('on', p.id === 'pane-' + name)); };
$('#tabs').onclick = e => { const b = e.target.closest('[data-tab]'); if (b) tab(b.dataset.tab); };

/* ---------- Qidiruv (Nominatim + obidalar) ---------- */
let sT, searchHits = [];
$('#q').addEventListener('input', () => { clearTimeout(sT); const v = $('#q').value.trim(); if (v.length < 2) { $('#sugg').hidden = true; return; } sT = setTimeout(() => search(v), 550); });
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter') { clearTimeout(sT); search($('#q').value.trim()); } });
async function search(v) {
  if (!v) return;
  const low = v.toLowerCase();
  const local = D.sites.filter(s => (s.uz + ' ' + s.en).toLowerCase().includes(low)).slice(0, 4).map(s => ({ id: siteId(s), lat: s.c[0], lon: s.c[1], name: sname(s), sub: '🏛️ ' + cname(cityById(s.city)), site: s }));
  const cities = D.cities.filter(c => [c.uz, c.en, c.ru].some(x => x.toLowerCase().includes(low))).slice(0, 3).map(c => ({ id: 'city:' + c.id, lat: c.c[0], lon: c.c[1], name: cname(c), sub: '🏙️ ' + t('country'), cityId: c.id }));
  const box = $('#sugg'); box.hidden = false; box.innerHTML = `<div><small>${esc(t('loading'))}</small></div>`;
  let osm = [];
  try {
    const c = map ? map.getCenter() : { lat: city().c[0], lng: city().c[1] };
    const vb = [c.lng - .6, c.lat + .4, c.lng + .6, c.lat - .4].join(',');
    const r = await fetch('https://nominatim.openstreetmap.org/search?' + new URLSearchParams({ format: 'jsonv2', q: v, countrycodes: 'uz', 'accept-language': S.lang, limit: '8', addressdetails: '1', viewbox: vb, namedetails: '1' })).then(r => r.json());
    osm = r.map(x => ({ id: x.osm_type + '/' + x.osm_id, lat: +x.lat, lon: +x.lon, name: x.name || x.display_name.split(',')[0], sub: x.display_name.split(',').slice(1, 4).join(','), tags: { name: x.name }, cat: null }));
  } catch {}
  searchHits = [...cities, ...local, ...osm];
  box.innerHTML = searchHits.length ? searchHits.map((h, i) => `<div data-h="${i}"><b>${esc(h.name)}</b><small>${esc(h.sub || '')}</small></div>`).join('') : `<div><small>${esc(t('nothing'))}</small></div>`;
}
$('#sugg').onclick = e => {
  const el = e.target.closest('[data-h]'); if (!el) return; const h = searchHits[+el.dataset.h]; $('#sugg').hidden = true; $('#q').blur();
  if (h.cityId) { setCity(h.cityId, false); go('map'); map.setView(h.cityId ? cityById(h.cityId).c : [h.lat, h.lon], cityById(h.cityId).z); return; }
  if (h.site) { openSite(h.site); return; }
  go('map'); map.setView([h.lat, h.lon], 17);
  L.popup({ maxWidth: 280 }).setLatLng([h.lat, h.lon]).setContent(`<div class="pop"><b>${esc(h.name)}</b><br><small>${esc(h.sub)}</small><div class="acts"><button class="btn call" id="popRt">🧭 ${esc(t('dir'))}</button></div></div>`).openOn(map);
  setTimeout(() => { const b = $('#popRt'); if (b) b.onclick = () => { map.closePopup(); routeTo({ lat: h.lat, lon: h.lon, label: h.name }); }; }, 30);
};
async function label(p) {
  try { const r = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=18&lat=${p.lat}&lon=${p.lon}&accept-language=${S.lang}`).then(r => r.json()); return r.name || (r.display_name || '').split(',').slice(0, 2).join(','); }
  catch { return p.lat.toFixed(5) + ', ' + p.lon.toFixed(5); }
}

/* ---------- Yo'nalish: piyoda / mashina / avtobus / taksi ---------- */
function setFrom(p, l) { S.from = { ...p, label: l || p.label }; $('#rFrom').value = S.from.label || ''; }
function setTo(p) { S.to = p; $('#rTo').value = p.label || ''; }
function setMode(m) { S.mode = m; $$('#modes button').forEach(b => b.classList.toggle('on', b.dataset.m === m)); }
$('#modes').onclick = e => { const b = e.target.closest('[data-m]'); if (b) { setMode(b.dataset.m); if (S.from && S.to) runRoute(); } };
$('#rFromMe').onclick = () => locate(m => { setFrom(m, t('myLocation')); if (S.to) runRoute(); });
$('#rFromPick').onclick = () => { S.pick = 'from'; toast(t('pickOnMap')); };
$('#rToPick').onclick = () => { S.pick = 'to'; toast(t('pickOnMap')); };
$('#rGo').onclick = () => runRoute();
$('#rClear').onclick = () => { S.from = S.to = null; $('#rFrom').value = $('#rTo').value = ''; routeLayer.clearLayers(); $('#rOut').innerHTML = ''; };
function routeTo(p, mode) {
  go('map'); tab('route'); setTo(p); if (mode) setMode(mode);
  if (!S.from) { if (S.me) setFrom(S.me, t('myLocation')); else { locate(m => { setFrom(m, t('myLocation')); runRoute(); }, true); toast(t('from') + ': ' + t('myLocation') + ' / ' + t('pickOnMap')); return; } }
  runRoute();
}
async function osrm(mode, a, b) {
  const co = `${a.lon},${a.lat};${b.lon},${b.lat}`, qs = '?overview=full&geometries=geojson&steps=true';
  const urls = mode === 'foot'
    ? [`https://routing.openstreetmap.de/routed-foot/route/v1/driving/${co}${qs}`]
    : [`https://router.project-osrm.org/route/v1/driving/${co}${qs}`, `https://routing.openstreetmap.de/routed-car/route/v1/driving/${co}${qs}`];
  for (const u of urls) { try { const r = await fetch(u).then(r => r.json()); if (r.code === 'Ok' && r.routes && r.routes[0]) return r.routes[0]; } catch {} }
  return null;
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
async function runRoute() {
  if (!S.from || !S.to) { toast(t('from') + ' / ' + t('to')); return; }
  initMap(); routeLayer.clearLayers(); endMarkers();
  if (innerWidth < 900 && $('#sheet').offsetHeight < innerHeight * .55) { document.documentElement.style.setProperty('--sheetH', '62vh'); setTimeout(() => map.invalidateSize(), 250); }
  const out = $('#rOut'); out.innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  if (S.mode === 'bus') return busRoute(out);
  const r = await osrm(S.mode === 'foot' ? 'foot' : 'car', S.from, S.to);
  if (!r) { out.innerHTML = `<p class="empty">${esc(t('noRoute'))}</p>`; return; }
  const gj = L.geoJSON(r.geometry, { style: S.mode === 'foot' ? { color: '#1a9ad6', weight: 6, dashArray: '2 10', lineCap: 'round' } : { color: S.mode === 'taxi' ? '#e8b10e' : '#1f6f66', weight: 7, opacity: .9 } }).addTo(routeLayer);
  map.fitBounds(gj.getBounds(), { padding: [50, 50] });
  let html = `<div class="sum"><b>${fmtT(r.duration)}</b><span>${fmtD(r.distance)}</span><span>${S.mode === 'foot' ? '🚶' : S.mode === 'taxi' ? '🚕' : '🚗'}</span></div>`;
  if (S.mode === 'taxi') {
    const F = D.fare, km = r.distance / 1000, mn = r.duration / 60;
    const est = Math.max(F.min, F.base + F.perKm * km + F.perMin * mn), lo = Math.round(est * .85 / 1000) * 1000, hi = Math.round(est * 1.25 / 1000) * 1000;
    html += `<div class="item"><div class="ic" style="background:#e8b10e33">💵</div><div class="bd"><b>${esc(t('estFare'))}: ${fmtN(lo)} – ${fmtN(hi)} so'm</b><small>${esc(t('fareNote'))}</small></div></div>` + taxiHtml(true);
  }
  out.innerHTML = html + stepsHtml(r);
}
// Avtobus/metro: boshlanish va manzil yaqinidagi bekatlardan o'tadigan umumiy OSM marshrutlari
async function busRoute(out) {
  const R = 550, A = `${S.from.lat},${S.from.lon}`, B = `${S.to.lat},${S.to.lon}`;
  const stops = p => `node(around:${R},${p})["highway"="bus_stop"];node(around:${R},${p})["public_transport"~"^(platform|stop_position)$"];node(around:${R},${p})["railway"~"^(station|stop|halt|tram_stop)$"];`;
  const typ = '["type"="route"]["route"~"^(bus|trolleybus|minibus|share_taxi|subway|tram|light_rail)$"]';
  const q = `[out:json][timeout:30];(${stops(A)})->.sa;rel(bn.sa)${typ}->.ra;(${stops(B)})->.sb;rel(bn.sb)${typ}->.rb;rel.ra.rb->.c;.c out geom 20;.sa out body;.sb out body;`;
  let r; try { r = await overpass(q); } catch { out.innerHTML = `<p class="empty">${esc(t('error'))}</p>`; return; }
  const nodes = {}; r.elements.filter(e => e.type === 'node').forEach(n => nodes[n.id] = n);
  const sa = new Set(), sb = new Set();
  r.elements.filter(e => e.type === 'node').forEach(n => { if (dist([n.lat, n.lon], [S.from.lat, S.from.lon]) <= R + 20) sa.add(n.id); if (dist([n.lat, n.lon], [S.to.lat, S.to.lon]) <= R + 20) sb.add(n.id); });
  const lines = [];
  r.elements.filter(e => e.type === 'relation').forEach(rel => {
    const mem = rel.members.filter(m => m.type === 'node' && m.lat != null);
    let ia = -1, ib = -1, da = 1e9, db = 1e9;
    mem.forEach((m, i) => {
      if (sa.has(m.ref)) { const d = dist([m.lat, m.lon], [S.from.lat, S.from.lon]); if (d < da) { da = d; ia = i; } }
      if (sb.has(m.ref)) { const d = dist([m.lat, m.lon], [S.to.lat, S.to.lon]); if (d < db) { db = d; ib = i; } }
    });
    if (ia < 0 || ib < 0 || ia === ib) return;
    const tg = rel.tags || {}, ref = tg.ref || tg.name || '?';
    lines.push({ rel, tg, ref, fwd: ia < ib, a: mem[ia], b: mem[ib], da, db, stopsN: Math.abs(ib - ia) });
  });
  // Bir xil liniyaning ikki yo'nalishidan to'g'ri yo'nalishdagisini qoldiramiz
  const best = {}; lines.forEach(l => { const k = l.tg.route + ':' + l.ref; const o = best[k]; if (!o || (l.fwd && !o.fwd) || (l.fwd === o.fwd && l.da + l.db < o.da + o.db)) best[k] = l; });
  const list = Object.values(best).sort((x, y) => (y.fwd - x.fwd) || (x.da + x.db - y.da - y.db));
  if (!list.length) { out.innerHTML = `<p class="empty">🚌 ${esc(t('busNone'))}</p><p class="note">${esc(t('busHint'))}</p>`; return; }
  const RI = { bus: '🚌', trolleybus: '🚎', minibus: '🚐', share_taxi: '🚐', subway: 'Ⓜ️', tram: '🚋', light_rail: '🚈' };
  const sn = m => { const n = nodes[m.ref]; return (n && n.tags && nm(n.tags)) || '—'; };
  out.innerHTML = `<h4>${esc(t('busLines'))}</h4>` + list.map((l, i) => {
    const col = l.tg.colour || (l.tg.route === 'subway' ? '#c0392b' : '#1a9ad6');
    return `<div class="item" data-line="${i}" style="cursor:pointer"><div class="ic" style="background:${esc(col)}22">${RI[l.tg.route] || '🚌'}</div><div class="bd">
      <b><span class="line" style="background:${esc(col)}">${esc(l.ref)}</span>${esc(l.tg.name && l.tg.name !== l.ref ? l.tg.name : '')}</b>
      <small>🚶 ${fmtD(l.da)} → 🚏 ${esc(sn(l.a))}</small><small>${RI[l.tg.route] || '🚌'} ${l.stopsN} ${esc(t('stops'))} → 🚏 ${esc(sn(l.b))}</small><small>🚶 ${fmtD(l.db)} → 🏁</small>
      ${l.fwd ? '' : `<small class="warn">⇄ ?</small>`}</div></div>`;
  }).join('') + `<p class="note">${esc(t('busHint'))}</p>`;
  const draw = i => {
    const l = list[i]; routeLayer.clearLayers(); endMarkers();
    const col = l.tg.colour || '#1a9ad6', segs = l.rel.members.filter(m => m.type === 'way' && m.geometry).map(m => m.geometry.map(g => [g.lat, g.lon]));
    const pl = L.polyline(segs, { color: col, weight: 6, opacity: .85 }).addTo(routeLayer);
    [[S.from, l.a], [l.b, S.to]].forEach(([p, q]) => L.polyline([[p.lat, p.lon], [q.lat, q.lon]], { color: '#555', weight: 3, dashArray: '3 8' }).addTo(routeLayer));
    [l.a, l.b].forEach(m => L.marker([m.lat, m.lon], { icon: pinIcon('🚏', col) }).bindPopup(esc(sn(m))).addTo(routeLayer));
    map.fitBounds(L.latLngBounds([[S.from.lat, S.from.lon], [S.to.lat, S.to.lon], [l.a.lat, l.a.lon], [l.b.lat, l.b.lon]]), { padding: [50, 50] });
    $$('[data-line]').forEach(x => x.style.outline = x.dataset.line == i ? `2px solid ${col}` : '');
    if (!pl.getLatLngs().length) map.fitBounds(L.latLngBounds([[S.from.lat, S.from.lon], [S.to.lat, S.to.lon]]), { padding: [50, 50] });
  };
  $$('[data-line]').forEach(x => x.onclick = () => draw(+x.dataset.line)); draw(0);
}

/* ---------- Taksi va favqulodda ---------- */
function taxiHtml(compact) {
  const c = city();
  const svc = c.taxi.map(x => `<div class="item"><div class="ic" style="background:#e8b10e33">🚕</div><div class="bd"><b>${esc(x.name)}${x.v === false ? `<span class="warn">${esc(t('unverified'))}</span>` : ''}</b>
    <small>${x.phone ? esc(x.phone) : ''} ${x.src ? `· <a href="${esc(x.src)}" target="_blank" rel="noopener">${esc(t('source'))}</a>` : ''}</small>
    <div class="acts">${x.phone ? `<a class="btn call" href="tel:${esc(tel(x.phone))}">📞 ${esc(t('call'))}</a>` : ''}${x.url ? `<a class="btn" href="${esc(x.url)}" target="_blank" rel="noopener">🌐 ${esc(t('website'))}</a>` : ''}</div></div></div>`).join('');
  const apps = D.taxiApps.map(a => `<div class="item"><div class="ic" style="background:var(--tealS)">📱</div><div class="bd"><b>${esc(a.name)}</b><small>${esc(t(a.note))}${a.phone ? ' · ' + esc(a.phone) : ''}</small>
    <div class="acts">${a.phone ? `<a class="btn call" href="tel:${esc(a.phone)}">📞 ${esc(a.phone)}</a>` : ''}<a class="btn" href="${esc(a.url)}" target="_blank" rel="noopener">🌐 ${esc(t('open'))}</a></div></div></div>`).join('');
  return `<h4>${esc(t('taxiCity'))} — ${esc(cname(c))}</h4>${svc || `<p class="note">${esc(t('noCityTaxi'))}</p>`}<h4>${esc(t('taxiApps'))}</h4>${apps}` +
    (compact ? '' : `<button class="btn" id="taxiMap" style="margin-top:8px">🗺️ ${esc(t('taxiLocal'))}</button>`);
}
function renderTaxi() { $('#pane-taxi').innerHTML = taxiHtml(false); const b = $('#taxiMap'); if (b) b.onclick = () => { map.setView(map.getZoom() < 13 ? city().c : map.getCenter(), Math.max(13, map.getZoom())); setCat('taxi'); }; }
function renderSos() {
  $('#pane-sos').innerHTML = D.emergency.map(e => `<div class="item"><a class="btn big red" href="tel:${e.n}">${e.n}</a><div class="bd"><b>${esc(t(e.k))}</b></div></div>`).join('') +
    `<p class="note">${esc(t('source'))}: ${D.emergencySrc.map(u => `<a href="${u}" target="_blank" rel="noopener">${new URL(u).host}</a>`).join(', ')}</p>
    <button class="btn" id="sosHosp" style="margin-top:6px">🏥 ${esc(t('hospital'))}</button> <button class="btn" id="sosPh">💊 ${esc(t('pharmacy'))}</button>`;
  $('#sosHosp').onclick = () => { if (S.me) map.setView([S.me.lat, S.me.lon], 14); setCat('hospital'); };
  $('#sosPh').onclick = () => { if (S.me) map.setView([S.me.lat, S.me.lon], 15); setCat('pharmacy'); };
}

function renderAll() {
  renderHome(); renderTaxi(); renderSos(); renderPlaces(S.cat ? lastPois : []);
  if (S.view === 'sites') renderSites(); if (S.view === 'saved') renderSaved();
  paintIcons();
}

/* ---------- Ishga tushirish ---------- */
S.siteFilter = S.city;
paintIcons(); setMode('car'); tab('places'); applyLang(); go('home');
// Joylashuvga qarab shaharni avtomatik aniqlash (ruxsat berilgan bo'lsa)
locate(me => {
  const [c, d] = nearestCity([me.lat, me.lon]);
  if (d < 60000 && c.id !== S.city) { setCity(c.id, true); toast('📍 ' + t('youAreIn') + ' ' + cname(c)); }
  else renderNear();
}, true);
if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
})();
