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
const IC = {  // Material Design Icons (Pictogrammers, Apache 2.0) — bir rangli
  home: 'M12 5.69L17 10.19V18H15V12H9V18H7V10.19L12 5.69M12 3L2 12H5V20H11V14H13V20H19V12H22',
  compass: 'M7,17L10.2,10.2L17,7L13.8,13.8L7,17M12,11.1A0.9,0.9 0 0,0 11.1,12A0.9,0.9 0 0,0 12,12.9A0.9,0.9 0 0,0 12.9,12A0.9,0.9 0 0,0 12,11.1M12,2A10,10 0 0,1 22,12A10,10 0 0,1 12,22A10,10 0 0,1 2,12A10,10 0 0,1 12,2M12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20A8,8 0 0,0 20,12A8,8 0 0,0 12,4Z',
  nav: 'M21 3L3 10.53V11.5L9.84 14.16L12.5 21H13.46L21 3Z',
  landmark: 'M7 8H17C17.3 8 17.6 8.1 17.8 8.1C17.9 7.8 18 7.4 18 7.1C18 5.8 17.4 4.6 16.3 3.9L12 1L7.7 3.8C6.7 4.6 6 5.8 6 7.1C6 7.5 6.1 7.8 6.2 8.1C6.4 8.1 6.7 8 7 8M24 7C24 5.9 22 4 22 4S20 5.9 20 7C20 7.7 20.4 8.4 21 8.7V13H19V11C19 9.9 18.1 9 17 9H7C5.9 9 5 9.9 5 11V13H3V8.7C3.6 8.4 4 7.7 4 7C4 5.9 2 4 2 4S0 5.9 0 7C0 7.7 .4 8.4 1 8.7V21H10V17C10 15.9 10.9 15 12 15S14 15.9 14 17V21H23V8.7C23.6 8.4 24 7.7 24 7Z',
  heart: 'M12.1,18.55L12,18.65L11.89,18.55C7.14,14.24 4,11.39 4,8.5C4,6.5 5.5,5 7.5,5C9.04,5 10.54,6 11.07,7.36H12.93C13.46,6 14.96,5 16.5,5C18.5,5 20,6.5 20,8.5C20,11.39 16.86,14.24 12.1,18.55M16.5,3C14.76,3 13.09,3.81 12,5.08C10.91,3.81 9.24,3 7.5,3C4.42,3 2,5.41 2,8.5C2,12.27 5.4,15.36 10.55,20.03L12,21.35L13.45,20.03C18.6,15.36 22,12.27 22,8.5C22,5.41 19.58,3 16.5,3Z',
  phone: 'M20,15.5C18.8,15.5 17.5,15.3 16.4,14.9C16.3,14.9 16.2,14.9 16.1,14.9C15.8,14.9 15.6,15 15.4,15.2L13.2,17.4C10.4,15.9 8,13.6 6.6,10.8L8.8,8.6C9.1,8.3 9.2,7.9 9,7.6C8.7,6.5 8.5,5.2 8.5,4C8.5,3.5 8,3 7.5,3H4C3.5,3 3,3.5 3,4C3,13.4 10.6,21 20,21C20.5,21 21,20.5 21,20V16.5C21,16 20.5,15.5 20,15.5M5,5H6.5C6.6,5.9 6.8,6.8 7,7.6L5.8,8.8C5.4,7.6 5.1,6.3 5,5M19,19C17.7,18.9 16.4,18.6 15.2,18.2L16.4,17C17.2,17.2 18.1,17.4 19,17.4V19Z',
  car: 'M18.9 6C18.7 5.4 18.1 5 17.5 5H6.5C5.8 5 5.3 5.4 5.1 6L3 12V20C3 20.5 3.5 21 4 21H5C5.6 21 6 20.5 6 20V19H18V20C18 20.5 18.5 21 19 21H20C20.5 21 21 20.5 21 20V12L18.9 6M6.8 7H17.1L18.2 10H5.8L6.8 7M19 17H5V12H19V17M7.5 13C8.3 13 9 13.7 9 14.5S8.3 16 7.5 16 6 15.3 6 14.5 6.7 13 7.5 13M16.5 13C17.3 13 18 13.7 18 14.5S17.3 16 16.5 16C15.7 16 15 15.3 15 14.5S15.7 13 16.5 13Z',
  lang: 'M16.36,14C16.44,13.34 16.5,12.68 16.5,12C16.5,11.32 16.44,10.66 16.36,10H19.74C19.9,10.64 20,11.31 20,12C20,12.69 19.9,13.36 19.74,14M14.59,19.56C15.19,18.45 15.65,17.25 15.97,16H18.92C17.96,17.65 16.43,18.93 14.59,19.56M14.34,14H9.66C9.56,13.34 9.5,12.68 9.5,12C9.5,11.32 9.56,10.65 9.66,10H14.34C14.43,10.65 14.5,11.32 14.5,12C14.5,12.68 14.43,13.34 14.34,14M12,19.96C11.17,18.76 10.5,17.43 10.09,16H13.91C13.5,17.43 12.83,18.76 12,19.96M8,8H5.08C6.03,6.34 7.57,5.06 9.4,4.44C8.8,5.55 8.35,6.75 8,8M5.08,16H8C8.35,17.25 8.8,18.45 9.4,19.56C7.57,18.93 6.03,17.65 5.08,16M4.26,14C4.1,13.36 4,12.69 4,12C4,11.31 4.1,10.64 4.26,10H7.64C7.56,10.66 7.5,11.32 7.5,12C7.5,12.68 7.56,13.34 7.64,14M12,4.03C12.83,5.23 13.5,6.57 13.91,8H10.09C10.5,6.57 11.17,5.23 12,4.03M18.92,8H15.97C15.65,6.75 15.19,5.55 14.59,4.44C16.43,5.07 17.96,6.34 18.92,8M12,2C6.47,2 2,6.5 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2Z',
  pin: 'M12,6.5A2.5,2.5 0 0,1 14.5,9A2.5,2.5 0 0,1 12,11.5A2.5,2.5 0 0,1 9.5,9A2.5,2.5 0 0,1 12,6.5M12,2A7,7 0 0,1 19,9C19,14.25 12,22 12,22C12,22 5,14.25 5,9A7,7 0 0,1 12,2M12,4A5,5 0 0,0 7,9C7,10 7,12 12,18.71C17,12 17,10 17,9A5,5 0 0,0 12,4Z',
  arrow: 'M4,11V13H16L10.5,18.5L11.92,19.92L19.84,12L11.92,4.08L10.5,5.5L16,11H4Z',
  chev: 'M8.59,16.58L13.17,12L8.59,7.41L10,6L16,12L10,18L8.59,16.58Z',
  locate: 'M12,8A4,4 0 0,1 16,12A4,4 0 0,1 12,16A4,4 0 0,1 8,12A4,4 0 0,1 12,8M3.05,13H1V11H3.05C3.5,6.83 6.83,3.5 11,3.05V1H13V3.05C17.17,3.5 20.5,6.83 20.95,11H23V13H20.95C20.5,17.17 17.17,20.5 13,20.95V23H11V20.95C6.83,20.5 3.5,17.17 3.05,13M12,5A7,7 0 0,0 5,12A7,7 0 0,0 12,19A7,7 0 0,0 19,12A7,7 0 0,0 12,5Z',
  layers: 'M12,18.54L19.37,12.8L21,14.07L12,21.07L3,14.07L4.62,12.81L12,18.54M12,16L3,9L12,2L21,9L12,16M12,4.53L6.26,9L12,13.47L17.74,9L12,4.53Z',
  tr: 'M12.87,15.07L10.33,12.56L10.36,12.53C12.1,10.59 13.34,8.36 14.07,6H17V4H10V2H8V4H1V6H12.17C11.5,7.92 10.44,9.75 9,11.35C8.07,10.32 7.3,9.19 6.69,8H4.69C5.42,9.63 6.42,11.17 7.67,12.56L2.58,17.58L4,19L9,14L12.11,17.11L12.87,15.07M18.5,10H16.5L12,22H14L15.12,19H19.87L21,22H23L18.5,10M15.88,17L17.5,12.67L19.12,17H15.88Z',
  dl: 'M13,5V11H14.17L12,13.17L9.83,11H11V5H13M15,3H9V9H5L12,16L19,9H15V3M19,18H5V20H19V18Z',
  train: 'M18,10H6V5H18M12,17C10.89,17 10,16.1 10,15C10,13.89 10.89,13 12,13A2,2 0 0,1 14,15A2,2 0 0,1 12,17M4,15.5A3.5,3.5 0 0,0 7.5,19L6,20.5V21H18V20.5L16.5,19A3.5,3.5 0 0,0 20,15.5V5C20,1.5 16.42,1 12,1C7.58,1 4,1.5 4,5V15.5Z',
  head: 'M12,1C7,1 3,5 3,10V17A3,3 0 0,0 6,20H9V12H5V10A7,7 0 0,1 12,3A7,7 0 0,1 19,10V12H15V20H18A3,3 0 0,0 21,17V10C21,5 16.97,1 12,1Z',
  mic: 'M17.3,11C17.3,14 14.76,16.1 12,16.1C9.24,16.1 6.7,14 6.7,11H5C5,14.41 7.72,17.23 11,17.72V21H13V17.72C16.28,17.23 19,14.41 19,11M10.8,4.9C10.8,4.24 11.34,3.7 12,3.7C12.66,3.7 13.2,4.24 13.2,4.9L13.19,11.1C13.19,11.76 12.66,12.3 12,12.3C11.34,12.3 10.8,11.76 10.8,11.1M12,14A3,3 0 0,0 15,11V5A3,3 0 0,0 12,2A3,3 0 0,0 9,5V11A3,3 0 0,0 12,14Z',
  vol: 'M14,3.23V5.29C16.89,6.15 19,8.83 19,12C19,15.17 16.89,17.84 14,18.7V20.77C18,19.86 21,16.28 21,12C21,7.72 18,4.14 14,3.23M16.5,12C16.5,10.23 15.5,8.71 14,7.97V16C15.5,15.29 16.5,13.76 16.5,12M3,9V15H7L12,20V4L7,9H3Z',
  mapf: 'M7 8H17C17.3 8 17.6 8.1 17.8 8.1C17.9 7.8 18 7.4 18 7.1C18 5.8 17.4 4.6 16.3 3.9L12 1L7.7 3.8C6.7 4.6 6 5.8 6 7.1C6 7.5 6.1 7.8 6.2 8.1C6.4 8.1 6.7 8 7 8M24 7C24 5.9 22 4 22 4S20 5.9 20 7C20 7.7 20.4 8.4 21 8.7V13H19V11C19 9.9 18.1 9 17 9H7C5.9 9 5 9.9 5 11V13H3V8.7C3.6 8.4 4 7.7 4 7C4 5.9 2 4 2 4S0 5.9 0 7C0 7.7 .4 8.4 1 8.7V21H10V17C10 15.9 10.9 15 12 15S14 15.9 14 17V21H23V8.7C23.6 8.4 24 7.7 24 7Z',
  headset: 'M18.72,14.76C19.07,13.91 19.26,13 19.26,12C19.26,11.28 19.15,10.59 18.96,9.95C18.31,10.1 17.63,10.18 16.92,10.18C13.86,10.18 11.15,8.67 9.5,6.34C8.61,8.5 6.91,10.26 4.77,11.22C4.73,11.47 4.73,11.74 4.73,12A7.27,7.27 0 0,0 12,19.27C13.05,19.27 14.06,19.04 14.97,18.63C15.54,19.72 15.8,20.26 15.78,20.26C14.14,20.81 12.87,21.08 12,21.08C9.58,21.08 7.27,20.13 5.57,18.42C4.53,17.38 3.76,16.11 3.33,14.73H2V10.18H3.09C3.93,6.04 7.6,2.92 12,2.92C14.4,2.92 16.71,3.87 18.42,5.58C19.69,6.84 20.54,8.45 20.89,10.18H22V14.67H22V14.69L22,14.73H21.94L18.38,18L13.08,17.4V15.73H17.91L18.72,14.76M9.27,11.77C9.57,11.77 9.86,11.89 10.07,12.11C10.28,12.32 10.4,12.61 10.4,12.91C10.4,13.21 10.28,13.5 10.07,13.71C9.86,13.92 9.57,14.04 9.27,14.04C8.64,14.04 8.13,13.54 8.13,12.91C8.13,12.28 8.64,11.77 9.27,11.77M14.72,11.77C15.35,11.77 15.85,12.28 15.85,12.91C15.85,13.54 15.35,14.04 14.72,14.04C14.09,14.04 13.58,13.54 13.58,12.91A1.14,1.14 0 0,1 14.72,11.77Z',
  cal: 'M7 11H9V13H7V11M21 5V19C21 20.11 20.11 21 19 21H5C3.89 21 3 20.1 3 19V5C3 3.9 3.9 3 5 3H6V1H8V3H16V1H18V3H19C20.11 3 21 3.9 21 5M5 7H19V5H5V7M19 19V9H5V19H19M15 13V11H17V13H15M11 13V11H13V13H11M7 15H9V17H7V15M15 17V15H17V17H15M11 17V15H13V17H11Z',
  ticket: 'M4,4A2,2 0 0,0 2,6V10A2,2 0 0,1 4,12A2,2 0 0,1 2,14V18A2,2 0 0,0 4,20H20A2,2 0 0,0 22,18V14A2,2 0 0,1 20,12A2,2 0 0,1 22,10V6A2,2 0 0,0 20,4H4M4,6H20V8.54C18.76,9.25 18,10.57 18,12C18,13.43 18.76,14.75 20,15.46V18H4V15.46C5.24,14.75 6,13.43 6,12C6,10.57 5.24,9.25 4,8.54V6Z',
  user: 'M12,4A4,4 0 0,1 16,8A4,4 0 0,1 12,12A4,4 0 0,1 8,8A4,4 0 0,1 12,4M12,6A2,2 0 0,0 10,8A2,2 0 0,0 12,10A2,2 0 0,0 14,8A2,2 0 0,0 12,6M12,13C14.67,13 20,14.33 20,17V20H4V17C4,14.33 9.33,13 12,13M12,14.9C9.03,14.9 5.9,16.36 5.9,17V18.1H18.1V17C18.1,16.36 14.97,14.9 12,14.9Z',
  users: 'M12,5A3.5,3.5 0 0,0 8.5,8.5A3.5,3.5 0 0,0 12,12A3.5,3.5 0 0,0 15.5,8.5A3.5,3.5 0 0,0 12,5M12,7A1.5,1.5 0 0,1 13.5,8.5A1.5,1.5 0 0,1 12,10A1.5,1.5 0 0,1 10.5,8.5A1.5,1.5 0 0,1 12,7M5.5,8A2.5,2.5 0 0,0 3,10.5C3,11.44 3.53,12.25 4.29,12.68C4.65,12.88 5.06,13 5.5,13C5.94,13 6.35,12.88 6.71,12.68C7.08,12.47 7.39,12.17 7.62,11.81C6.89,10.86 6.5,9.7 6.5,8.5C6.5,8.41 6.5,8.31 6.5,8.22C6.2,8.08 5.86,8 5.5,8M18.5,8C18.14,8 17.8,8.08 17.5,8.22C17.5,8.31 17.5,8.41 17.5,8.5C17.5,9.7 17.11,10.86 16.38,11.81C16.5,12 16.63,12.15 16.78,12.3C16.94,12.45 17.1,12.58 17.29,12.68C17.65,12.88 18.06,13 18.5,13C18.94,13 19.35,12.88 19.71,12.68C20.47,12.25 21,11.44 21,10.5A2.5,2.5 0 0,0 18.5,8M12,14C9.66,14 5,15.17 5,17.5V19H19V17.5C19,15.17 14.34,14 12,14M4.71,14.55C2.78,14.78 0,15.76 0,17.5V19H3V17.07C3,16.06 3.69,15.22 4.71,14.55M19.29,14.55C20.31,15.22 21,16.06 21,17.07V19H24V17.5C24,15.76 21.22,14.78 19.29,14.55M12,16C13.53,16 15.24,16.5 16.23,17H7.77C8.76,16.5 10.47,16 12,16Z',
  sun: 'M12,7A5,5 0 0,1 17,12A5,5 0 0,1 12,17A5,5 0 0,1 7,12A5,5 0 0,1 12,7M12,9A3,3 0 0,0 9,12A3,3 0 0,0 12,15A3,3 0 0,0 15,12A3,3 0 0,0 12,9M12,2L14.39,5.42C13.65,5.15 12.84,5 12,5C11.16,5 10.35,5.15 9.61,5.42L12,2M3.34,7L7.5,6.65C6.9,7.16 6.36,7.78 5.94,8.5C5.5,9.24 5.25,10 5.11,10.79L3.34,7M3.36,17L5.12,13.23C5.26,14 5.53,14.78 5.95,15.5C6.37,16.24 6.91,16.86 7.5,17.37L3.36,17M20.65,7L18.88,10.79C18.74,10 18.47,9.23 18.05,8.5C17.63,7.78 17.1,7.15 16.5,6.64L20.65,7M20.64,17L16.5,17.36C17.09,16.85 17.62,16.22 18.04,15.5C18.46,14.77 18.73,14 18.87,13.21L20.64,17M12,22L9.59,18.56C10.33,18.83 11.14,19 12,19C12.82,19 13.63,18.83 14.37,18.56L12,22Z',
  moon: 'M17.75,4.09L15.22,6.03L16.13,9.09L13.5,7.28L10.87,9.09L11.78,6.03L9.25,4.09L12.44,4L13.5,1L14.56,4L17.75,4.09M21.25,11L19.61,12.25L20.2,14.23L18.5,13.06L16.8,14.23L17.39,12.25L15.75,11L17.81,10.95L18.5,9L19.19,10.95L21.25,11M18.97,15.95C19.8,15.87 20.69,17.05 20.16,17.8C19.84,18.25 19.5,18.67 19.08,19.07C15.17,23 8.84,23 4.94,19.07C1.03,15.17 1.03,8.83 4.94,4.93C5.34,4.53 5.76,4.17 6.21,3.85C6.96,3.32 8.14,4.21 8.06,5.04C7.79,7.9 8.75,10.87 10.95,13.06C13.14,15.26 16.1,16.22 18.97,15.95M17.33,17.97C14.5,17.81 11.7,16.64 9.53,14.5C7.36,12.31 6.2,9.5 6.04,6.68C3.23,9.82 3.34,14.64 6.35,17.66C9.37,20.67 14.19,20.78 17.33,17.97Z',
  partly: 'M12.74,5.47C15.1,6.5 16.35,9.03 15.92,11.46C17.19,12.56 18,14.19 18,16V16.17C18.31,16.06 18.65,16 19,16A3,3 0 0,1 22,19A3,3 0 0,1 19,22H6A4,4 0 0,1 2,18A4,4 0 0,1 6,14H6.27C5,12.45 4.6,10.24 5.5,8.26C6.72,5.5 9.97,4.24 12.74,5.47M11.93,7.3C10.16,6.5 8.09,7.31 7.31,9.07C6.85,10.09 6.93,11.22 7.41,12.13C8.5,10.83 10.16,10 12,10C12.7,10 13.38,10.12 14,10.34C13.94,9.06 13.18,7.86 11.93,7.3M13.55,3.64C13,3.4 12.45,3.23 11.88,3.12L14.37,1.82L15.27,4.71C14.76,4.29 14.19,3.93 13.55,3.64M6.09,4.44C5.6,4.79 5.17,5.19 4.8,5.63L4.91,2.82L7.87,3.5C7.25,3.71 6.65,4.03 6.09,4.44M18,9.71C17.91,9.12 17.78,8.55 17.59,8L19.97,9.5L17.92,11.73C18.03,11.08 18.05,10.4 18,9.71M3.04,11.3C3.11,11.9 3.24,12.47 3.43,13L1.06,11.5L3.1,9.28C3,9.93 2.97,10.61 3.04,11.3M19,18H16V16A4,4 0 0,0 12,12A4,4 0 0,0 8,16H6A2,2 0 0,0 4,18A2,2 0 0,0 6,20H19A1,1 0 0,0 20,19A1,1 0 0,0 19,18Z',
  partlyN: 'M22,10.28C21.74,10.3 21.5,10.31 21.26,10.31C19.32,10.31 17.39,9.57 15.91,8.09C14.25,6.44 13.5,4.19 13.72,2C13.77,1.53 13.22,1 12.71,1C12.57,1 12.44,1.04 12.32,1.12C12,1.36 11.66,1.64 11.36,1.94C9.05,4.24 8.55,7.66 9.84,10.46C8.31,11.11 7.13,12.43 6.69,14.06L6,14A4,4 0 0,0 2,18A4,4 0 0,0 6,22H19A3,3 0 0,0 22,19A3,3 0 0,0 19,16C18.42,16 17.88,16.16 17.42,16.45L17.5,15.5C17.5,15.28 17.5,15.05 17.46,14.83C19.14,14.67 20.77,13.94 22.06,12.64C22.38,12.34 22.64,12 22.88,11.68C23.27,11.13 22.65,10.28 22.04,10.28M19,18A1,1 0 0,1 20,19A1,1 0 0,1 19,20H6A2,2 0 0,1 4,18A2,2 0 0,1 6,16H8.5V15.5C8.5,13.94 9.53,12.64 10.94,12.18C11.1,12.13 11.26,12.09 11.43,12.06C11.61,12.03 11.8,12 12,12C12.23,12 12.45,12.03 12.66,12.07C12.73,12.08 12.8,12.1 12.87,12.13C13,12.16 13.15,12.2 13.28,12.25C13.36,12.28 13.44,12.32 13.5,12.36C13.63,12.41 13.74,12.47 13.84,12.54C13.92,12.59 14,12.64 14.07,12.7C14.17,12.77 14.25,12.84 14.34,12.92C14.41,13 14.5,13.05 14.55,13.12C14.63,13.2 14.69,13.29 14.76,13.37C14.82,13.45 14.89,13.53 14.94,13.62C15,13.71 15.04,13.8 15.09,13.9C15.14,14 15.2,14.08 15.24,14.18C15.41,14.59 15.5,15.03 15.5,15.5V18M16.83,12.86C15.9,11.16 14.08,10 12,10H11.87C11.41,9.19 11.14,8.26 11.14,7.29C11.14,6.31 11.39,5.37 11.86,4.55C12.21,6.41 13.12,8.14 14.5,9.5C15.86,10.88 17.58,11.79 19.45,12.14C18.66,12.6 17.76,12.84 16.83,12.86Z',
  cloud: 'M6,19A5,5 0 0,1 1,14A5,5 0 0,1 6,9C7,6.65 9.3,5 12,5C15.43,5 18.24,7.66 18.5,11.03L19,11A4,4 0 0,1 23,15A4,4 0 0,1 19,19H6M19,13H17V12A5,5 0 0,0 12,7C9.5,7 7.45,8.82 7.06,11.19C6.73,11.07 6.37,11 6,11A3,3 0 0,0 3,14A3,3 0 0,0 6,17H19A2,2 0 0,0 21,15A2,2 0 0,0 19,13Z',
  fog: 'M3,15H13A1,1 0 0,1 14,16A1,1 0 0,1 13,17H3A1,1 0 0,1 2,16A1,1 0 0,1 3,15M16,15H21A1,1 0 0,1 22,16A1,1 0 0,1 21,17H16A1,1 0 0,1 15,16A1,1 0 0,1 16,15M1,12A5,5 0 0,1 6,7C7,4.65 9.3,3 12,3C15.43,3 18.24,5.66 18.5,9.03L19,9C21.19,9 22.97,10.76 23,13H21A2,2 0 0,0 19,11H17V10A5,5 0 0,0 12,5C9.5,5 7.45,6.82 7.06,9.19C6.73,9.07 6.37,9 6,9A3,3 0 0,0 3,12C3,12.35 3.06,12.69 3.17,13H1.1L1,12M3,19H5A1,1 0 0,1 6,20A1,1 0 0,1 5,21H3A1,1 0 0,1 2,20A1,1 0 0,1 3,19M8,19H21A1,1 0 0,1 22,20A1,1 0 0,1 21,21H8A1,1 0 0,1 7,20A1,1 0 0,1 8,19Z',
  drizzle: 'M6,14.03A1,1 0 0,1 7,15.03C7,15.58 6.55,16.03 6,16.03C3.24,16.03 1,13.79 1,11.03C1,8.27 3.24,6.03 6,6.03C7,3.68 9.3,2.03 12,2.03C15.43,2.03 18.24,4.69 18.5,8.06L19,8.03A4,4 0 0,1 23,12.03C23,14.23 21.21,16.03 19,16.03H18C17.45,16.03 17,15.58 17,15.03C17,14.47 17.45,14.03 18,14.03H19A2,2 0 0,0 21,12.03A2,2 0 0,0 19,10.03H17V9.03C17,6.27 14.76,4.03 12,4.03C9.5,4.03 7.45,5.84 7.06,8.21C6.73,8.09 6.37,8.03 6,8.03A3,3 0 0,0 3,11.03A3,3 0 0,0 6,14.03M12,14.15C12.18,14.39 12.37,14.66 12.56,14.94C13,15.56 14,17.03 14,18C14,19.11 13.1,20 12,20A2,2 0 0,1 10,18C10,17.03 11,15.56 11.44,14.94C11.63,14.66 11.82,14.4 12,14.15M12,11.03L11.5,11.59C11.5,11.59 10.65,12.55 9.79,13.81C8.93,15.06 8,16.56 8,18A4,4 0 0,0 12,22A4,4 0 0,0 16,18C16,16.56 15.07,15.06 14.21,13.81C13.35,12.55 12.5,11.59 12.5,11.59',
  rain: 'M9,12C9.53,12.14 9.85,12.69 9.71,13.22L8.41,18.05C8.27,18.59 7.72,18.9 7.19,18.76C6.65,18.62 6.34,18.07 6.5,17.54L7.78,12.71C7.92,12.17 8.47,11.86 9,12M13,12C13.53,12.14 13.85,12.69 13.71,13.22L11.64,20.95C11.5,21.5 10.95,21.8 10.41,21.66C9.88,21.5 9.56,20.97 9.7,20.43L11.78,12.71C11.92,12.17 12.47,11.86 13,12M17,12C17.53,12.14 17.85,12.69 17.71,13.22L16.41,18.05C16.27,18.59 15.72,18.9 15.19,18.76C14.65,18.62 14.34,18.07 14.5,17.54L15.78,12.71C15.92,12.17 16.47,11.86 17,12M17,10V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,13.08 4.5,13.6V13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.43 4,15.6 3.5,15.32V15.33C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12C23,13.5 22.2,14.77 21,15.46V15.46C20.5,15.73 19.91,15.57 19.63,15.09C19.36,14.61 19.5,14 20,13.72V13.73C20.6,13.39 21,12.74 21,12A2,2 0 0,0 19,10H17Z',
  snow: 'M6,14A1,1 0 0,1 7,15A1,1 0 0,1 6,16A5,5 0 0,1 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16H18A1,1 0 0,1 17,15A1,1 0 0,1 18,14H19A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11A3,3 0 0,0 6,14M7.88,18.07L10.07,17.5L8.46,15.88C8.07,15.5 8.07,14.86 8.46,14.46C8.85,14.07 9.5,14.07 9.88,14.46L11.5,16.07L12.07,13.88C12.21,13.34 12.76,13.03 13.29,13.17C13.83,13.31 14.14,13.86 14,14.4L13.41,16.59L15.6,16C16.14,15.86 16.69,16.17 16.83,16.71C16.97,17.24 16.66,17.79 16.12,17.93L13.93,18.5L15.54,20.12C15.93,20.5 15.93,21.15 15.54,21.54C15.15,21.93 14.5,21.93 14.12,21.54L12.5,19.93L11.93,22.12C11.79,22.66 11.24,22.97 10.71,22.83C10.17,22.69 9.86,22.14 10,21.6L10.59,19.41L8.4,20C7.86,20.14 7.31,19.83 7.17,19.29C7.03,18.76 7.34,18.21 7.88,18.07Z',
  sleet: 'M18.5,18.67C18.5,19.96 17.5,21 16.25,21C15,21 14,19.96 14,18.67C14,17.12 16.25,14.5 16.25,14.5C16.25,14.5 18.5,17.12 18.5,18.67M4,17.36C3.86,16.82 4.18,16.25 4.73,16.11L7,15.5L5.33,13.86C4.93,13.46 4.93,12.81 5.33,12.4C5.73,12 6.4,12 6.79,12.4L8.45,14.05L9.04,11.8C9.18,11.24 9.75,10.92 10.29,11.07C10.85,11.21 11.17,11.78 11,12.33L10.42,14.58L12.67,14C13.22,13.83 13.79,14.15 13.93,14.71C14.08,15.25 13.76,15.82 13.2,15.96L10.95,16.55L12.6,18.21C13,18.6 13,19.27 12.6,19.67C12.2,20.07 11.54,20.07 11.15,19.67L9.5,18L8.89,20.27C8.75,20.83 8.18,21.14 7.64,21C7.08,20.86 6.77,20.29 6.91,19.74L7.5,17.5L5.26,18.09C4.71,18.23 4.14,17.92 4,17.36M1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16A1,1 0 0,1 18,15A1,1 0 0,1 19,14A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,11.85 3.35,12.61 3.91,13.16C4.27,13.55 4.26,14.16 3.88,14.54C3.5,14.93 2.85,14.93 2.47,14.54C1.56,13.63 1,12.38 1,11Z',
  storm: 'M4.5,13.59C5,13.87 5.14,14.5 4.87,14.96C4.59,15.44 4,15.6 3.5,15.33V15.33C2,14.47 1,12.85 1,11A5,5 0 0,1 6,6C7,3.65 9.3,2 12,2C15.43,2 18.24,4.66 18.5,8.03L19,8A4,4 0 0,1 23,12A4,4 0 0,1 19,16A1,1 0 0,1 18,15A1,1 0 0,1 19,14A2,2 0 0,0 21,12A2,2 0 0,0 19,10H17V9A5,5 0 0,0 12,4C9.5,4 7.45,5.82 7.06,8.19C6.73,8.07 6.37,8 6,8A3,3 0 0,0 3,11C3,12.11 3.6,13.08 4.5,13.6V13.59M9.5,11H12.5L10.5,15H12.5L8.75,22L9.5,17H7L9.5,11M17.5,18.67C17.5,19.96 16.5,21 15.25,21C14,21 13,19.96 13,18.67C13,17.12 15.25,14.5 15.25,14.5C15.25,14.5 17.5,17.12 17.5,18.67Z',
  food: 'M11,9H9V2H7V9H5V2H3V9C3,11.12 4.66,12.84 6.75,12.97V22H9.25V12.97C11.34,12.84 13,11.12 13,9V2H11V9M16,6V14H18.5V22H21V2C18.24,2 16,4.24 16,6Z',
  hotel: 'M7 14C8.66 14 10 12.66 10 11C10 9.34 8.66 8 7 8C5.34 8 4 9.34 4 11C4 12.66 5.34 14 7 14M7 10C7.55 10 8 10.45 8 11C8 11.55 7.55 12 7 12C6.45 12 6 11.55 6 11C6 10.45 6.45 10 7 10M19 7H11V15H3V5H1V20H3V17H21V20H23V11C23 8.79 21.21 7 19 7M21 15H13V9H19C20.1 9 21 9.9 21 11Z',
  bank: 'M11.5,1L2,6V8H21V6M16,10V17H19V10M2,22H21V19H2M10,10V17H13V10M4,10V17H7V10H4Z',
  hospital: 'M2,22V7A1,1 0 0,1 3,6H7V2H17V6H21A1,1 0 0,1 22,7V22H14V17H10V22H2M9,4V10H11V8H13V10H15V4H13V6H11V4H9M4,20H8V17H4V20M4,15H8V12H4V15M16,20H20V17H16V20M16,15H20V12H16V15M10,15H14V12H10V15Z',
  pharmacy: 'M4.22,11.29L11.29,4.22C13.64,1.88 17.43,1.88 19.78,4.22C22.12,6.56 22.12,10.36 19.78,12.71L12.71,19.78C10.36,22.12 6.56,22.12 4.22,19.78C1.88,17.43 1.88,13.64 4.22,11.29M5.64,12.71C4.59,13.75 4.24,15.24 4.6,16.57L10.59,10.59L14.83,14.83L18.36,11.29C19.93,9.73 19.93,7.2 18.36,5.64C16.8,4.07 14.27,4.07 12.71,5.64L5.64,12.71Z',
  history: 'M7 8H17C17.3 8 17.6 8.1 17.8 8.1C17.9 7.8 18 7.4 18 7.1C18 5.8 17.4 4.6 16.3 3.9L12 1L7.7 3.8C6.7 4.6 6 5.8 6 7.1C6 7.5 6.1 7.8 6.2 8.1C6.4 8.1 6.7 8 7 8M24 7C24 5.9 22 4 22 4S20 5.9 20 7C20 7.7 20.4 8.4 21 8.7V13H19V11C19 9.9 18.1 9 17 9H7C5.9 9 5 9.9 5 11V13H3V8.7C3.6 8.4 4 7.7 4 7C4 5.9 2 4 2 4S0 5.9 0 7C0 7.7 .4 8.4 1 8.7V21H10V17C10 15.9 10.9 15 12 15S14 15.9 14 17V21H23V8.7C23.6 8.4 24 7.7 24 7Z',
  museum: 'M6.5,10H4.5V17H6.5V10M12.5,10H10.5V17H12.5V10M21,19H2V21H21V19M18.5,10H16.5V17H18.5V10M11.5,3.26L16.71,6H6.29L11.5,3.26M11.5,1L2,6V8H21V6L11.5,1Z',
  attract: 'M12,19C12.86,19 13.59,19.54 13.87,20.29C14.42,20.17 14.95,20 15.46,19.77L13.7,15.62C13.18,15.87 12.61,16 12,16C11.39,16 10.82,15.87 10.3,15.62L8.54,19.77C9.05,20 9.58,20.17 10.13,20.29C10.41,19.54 11.14,19 12,19M18.25,17.76C18,17.42 17.81,17 17.81,16.5C17.81,15.41 18.71,14.5 19.81,14.5L20.12,14.53C20.37,13.73 20.5,12.88 20.5,12C20.5,11.12 20.37,10.27 20.12,9.5H19.81C18.7,9.5 17.81,8.61 17.81,7.5C17.81,7 17.97,6.59 18.25,6.24C17.1,5 15.59,4.09 13.87,3.71C13.59,4.46 12.86,5 12,5C11.14,5 10.41,4.46 10.13,3.71C8.41,4.09 6.9,5 5.75,6.24C6.03,6.59 6.2,7.03 6.2,7.5C6.2,8.61 5.3,9.5 4.2,9.5H3.88C3.63,10.28 3.5,11.12 3.5,12C3.5,12.89 3.64,13.74 3.89,14.55L4.2,14.5C5.31,14.5 6.2,15.42 6.2,16.5C6.2,17 6.04,17.43 5.76,17.77C6.08,18.12 6.44,18.44 6.81,18.73L8.71,14.27C8.26,13.62 8,12.84 8,12A4,4 0 0,1 12,8A4,4 0 0,1 16,12C16,12.84 15.74,13.62 15.29,14.27L17.19,18.73C17.57,18.44 17.92,18.11 18.25,17.76M12,23C11,23 10.16,22.26 10,21.29C9.37,21.16 8.75,20.95 8.15,20.69L7.17,23H5L6.41,19.68C5.88,19.3 5.39,18.86 4.96,18.37C4.72,18.47 4.47,18.5 4.2,18.5A2,2 0 0,1 2.2,16.5C2.2,15.88 2.5,15.32 2.97,14.95C2.66,14 2.5,13.03 2.5,12C2.5,11 2.66,10 2.96,9.08C2.5,8.71 2.2,8.15 2.2,7.5C2.2,6.41 3.09,5.5 4.2,5.5C4.46,5.5 4.71,5.56 4.93,5.65C6.25,4.18 8,3.13 10,2.71C10.16,1.74 11,1 12,1C13,1 13.84,1.74 14,2.71C16,3.13 17.74,4.18 19.06,5.64C19.29,5.55 19.54,5.5 19.81,5.5A2,2 0 0,1 21.81,7.5C21.81,8.14 21.5,8.71 21.04,9.07C21.34,10 21.5,11 21.5,12C21.5,13 21.34,14 21.04,14.93C21.5,15.3 21.81,15.87 21.81,16.5C21.81,17.62 20.92,18.5 19.81,18.5C19.54,18.5 19.29,18.46 19.05,18.36C18.61,18.85 18.12,19.29 17.59,19.68L19,23H16.83L15.85,20.69C15.25,20.95 14.63,21.16 14,21.29C13.84,22.26 13,23 12,23Z',
  park: 'M11,21V16.74C10.53,16.91 10.03,17 9.5,17C7,17 5,15 5,12.5C5,11.23 5.5,10.09 6.36,9.27C6.13,8.73 6,8.13 6,7.5C6,5 8,3 10.5,3C12.06,3 13.44,3.8 14.25,5C14.33,5 14.41,5 14.5,5A5.5,5.5 0 0,1 20,10.5A5.5,5.5 0 0,1 14.5,16C14,16 13.5,15.93 13,15.79V21H11Z',
  walk: 'M14.12,10H19V8.2H15.38L13.38,4.87C13.08,4.37 12.54,4.03 11.92,4.03C11.74,4.03 11.58,4.06 11.42,4.11L6,5.8V11H7.8V7.33L9.91,6.67L6,22H7.8L10.67,13.89L13,17V22H14.8V15.59L12.31,11.05L13.04,8.18M14,3.8C15,3.8 15.8,3 15.8,2C15.8,1 15,0.2 14,0.2C13,0.2 12.2,1 12.2,2C12.2,3 13,3.8 14,3.8Z',
  taxi: 'M5,11L6.5,6.5H17.5L19,11M17.5,16A1.5,1.5 0 0,1 16,14.5A1.5,1.5 0 0,1 17.5,13A1.5,1.5 0 0,1 19,14.5A1.5,1.5 0 0,1 17.5,16M6.5,16A1.5,1.5 0 0,1 5,14.5A1.5,1.5 0 0,1 6.5,13A1.5,1.5 0 0,1 8,14.5A1.5,1.5 0 0,1 6.5,16M18.92,6C18.72,5.42 18.16,5 17.5,5H15V3H9V5H6.5C5.84,5 5.28,5.42 5.08,6L3,12V20A1,1 0 0,0 4,21H5A1,1 0 0,0 6,20V19H18V20A1,1 0 0,0 19,21H20A1,1 0 0,0 21,20V12L18.92,6Z',
  bus: 'M22 7V16C22 16.71 21.62 17.36 21 17.72V19.25C21 19.66 20.66 20 20.25 20H19.75C19.34 20 19 19.66 19 19.25V18H12V19.25C12 19.66 11.66 20 11.25 20H10.75C10.34 20 10 19.66 10 19.25V17.72C9.39 17.36 9 16.71 9 16V7C9 4 12 4 15.5 4S22 4 22 7M13 15C13 14.45 12.55 14 12 14S11 14.45 11 15 11.45 16 12 16 13 15.55 13 15M20 15C20 14.45 19.55 14 19 14S18 14.45 18 15 18.45 16 19 16 20 15.55 20 15M20 7H11V11H20V7M7 9.5C6.97 8.12 5.83 7 4.45 7.05C3.07 7.08 1.97 8.22 2 9.6C2.03 10.77 2.86 11.77 4 12V20H5V12C6.18 11.76 7 10.71 7 9.5Z',
  metro: 'M18,11H13V6H18M16.5,17A1.5,1.5 0 0,1 15,15.5A1.5,1.5 0 0,1 16.5,14A1.5,1.5 0 0,1 18,15.5A1.5,1.5 0 0,1 16.5,17M11,11H6V6H11M7.5,17A1.5,1.5 0 0,1 6,15.5A1.5,1.5 0 0,1 7.5,14A1.5,1.5 0 0,1 9,15.5A1.5,1.5 0 0,1 7.5,17M12,2C7.58,2 4,2.5 4,6V15.5A3.5,3.5 0 0,0 7.5,19L6,20.5V21H18V20.5L16.5,19A3.5,3.5 0 0,0 20,15.5V6C20,2.5 16.42,2 12,2Z',
  fuel: 'M18,10A1,1 0 0,1 17,9A1,1 0 0,1 18,8A1,1 0 0,1 19,9A1,1 0 0,1 18,10M12,10H6V5H12M19.77,7.23L19.78,7.22L16.06,3.5L15,4.56L17.11,6.67C16.17,7 15.5,7.93 15.5,9A2.5,2.5 0 0,0 18,11.5C18.36,11.5 18.69,11.42 19,11.29V18.5A1,1 0 0,1 18,19.5A1,1 0 0,1 17,18.5V14C17,12.89 16.1,12 15,12H14V5C14,3.89 13.1,3 12,3H6C4.89,3 4,3.89 4,5V21H14V13.5H15.5V18.5A2.5,2.5 0 0,0 18,21A2.5,2.5 0 0,0 20.5,18.5V9C20.5,8.31 20.22,7.68 19.77,7.23Z',
  mahalla: 'M17,16H15V22H12V17H8V22H5V16H3L10,10L17,16M6,2L10,6H9V9H7V6H5V9H3V6H2L6,2M18,3L23,8H22V12H19V9H17V12H15.34L14,10.87V8H13L18,3Z',
  inter: 'M12,2C8,2 4,2.5 4,6V15.5A3.5,3.5 0 0,0 7.5,19L6,20.5V21H8.23L10.23,19H14L16,21H18V20.5L16.5,19A3.5,3.5 0 0,0 20,15.5V6C20,2.5 16.42,2 12,2M7.5,17A1.5,1.5 0 0,1 6,15.5A1.5,1.5 0 0,1 7.5,14A1.5,1.5 0 0,1 9,15.5A1.5,1.5 0 0,1 7.5,17M11,10H6V6H11V10M13,10V6H18V10H13M16.5,17A1.5,1.5 0 0,1 15,15.5A1.5,1.5 0 0,1 16.5,14A1.5,1.5 0 0,1 18,15.5A1.5,1.5 0 0,1 16.5,17Z',
};
// Matn konteynerga sig'masa — harf o'lchamini kichraytirish
function fitText(el, min = 11) {
  if (!el) return; el.style.fontSize = ''; el.style.whiteSpace = 'nowrap';
  requestAnimationFrame(() => { let f = parseFloat(getComputedStyle(el).fontSize); const w = el.clientWidth || el.parentElement.clientWidth;
    while (el.scrollWidth > w + 1 && f > min) { f -= 1; el.style.fontSize = f + 'px'; } });
}
const tS = k => (window.I18N[S.lang] && window.I18N[S.lang]['s_' + k]) || t(k);  // qisqa nom (tugmalar uchun)
const svg = k => `<svg class="mdi" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="${IC[k] || ''}"/></svg>`;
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
const FILEPATH = (f, w) => 'https://commons.wikimedia.org/wiki/Special:FilePath/' + encodeURIComponent(f) + '?width=' + w;
const imgQ = s => s.img ? 'File:' + s.img : siteQ(s);  // obidaga aniq biriktirilgan foto bo'lsa — o'sha
function setImg(img, q, big) {
  if (!img) return;
  img.classList.remove('ld');
  if (q && q.startsWith('File:')) { img.onload = () => img.classList.add('ld'); img.onerror = null; img.src = FILEPATH(q.slice(5), big ? 1280 : 480); return; }
  wiki(q).then(o => { const src = o && (big ? (o.img || o.big) : o.img); if (!src) return; img.onload = () => img.classList.add('ld'); img.src = src; if (img.complete) img.classList.add('ld'); });
}

/* ---------- Til ---------- */
function applyLang() {
  const L = LANGS.find(l => l[0] === S.lang) || LANGS[0];
  document.documentElement.lang = S.lang;
  document.documentElement.dir = S.lang === 'ar' ? 'rtl' : 'ltr';
  $('#langBtn').innerHTML = `<i class="fl fl-${L[0]}"></i> ${L[0].toUpperCase()}`;
  $$('[data-t]').forEach(el => el.textContent = t(el.dataset.t));
  $$('[data-ph]').forEach(el => el.placeholder = t(el.dataset.ph));
  $('#langMenu').innerHTML = LANGS.map(l => `<button data-l="${l[0]}" class="${l[0] === S.lang ? 'on' : ''}"><i class="fl fl-${l[0]}"></i> ${l[1]}</button>`).join('');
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
  setTimeout(prefetchCity, 2500);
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
    S.heroCredit = { title: o.title, by: o.by, lic: o.lic, page: o.page || 'https://commons.wikimedia.org' };  // litsenziya: Profil → Ilova haqida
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
  setImg($('#fImg'), sites[0] ? siteQ(sites[0]) : (c.hero || r.hero[0]), true);
  startHero(); renderWeather(); renderCountry(); renderNear(); renderTrip(); renderPop(); renderLeisure(); renderQuick(); renderOffCard();
}
const WMO = (c, night) => svg(c <= 1 ? (night ? 'moon' : 'sun') : c === 2 ? (night ? 'partlyN' : 'partly') : c === 3 ? 'cloud' : c <= 48 ? 'fog' : c <= 57 ? 'drizzle' : c <= 67 ? 'rain' : c <= 77 ? 'snow' : c <= 82 ? 'rain' : c <= 86 ? 'sleet' : 'storm');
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
  $('#wIc').innerHTML = WMO(r.current.weather_code, !r.current.is_day);
  $('#wT').textContent = Math.round(r.current.temperature_2m) + '°';
  $('#wD').textContent = t('now');
  const i0 = Math.max(0, r.hourly.time.indexOf(r.current.time.slice(0, 13) + ':00'));
  $('#wH').innerHTML = [0, 3, 6, 9, 12].map(k => { const i = i0 + k; if (i >= r.hourly.time.length) return ''; const h = +r.hourly.time[i].slice(11, 13);
    return `<div><small>${k ? String(h).padStart(2, '0') + ':00' : esc(t('now'))}</small><span>${WMO(r.hourly.weather_code[i], h < 6 || h >= 20)}</span><b>${Math.round(r.hourly.temperature_2m[i])}°</b></div>`; }).join('');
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
  setImg($('#nBody img'), imgQ(s)); $('#nBody').onclick = () => openSite(s);
}
function siteCard(s, cls = 'pc') {
  const on = S.saved.some(x => x.id === siteId(s));
  const sub = (cls === 'pc' ? '' : ic('pin')) + `${esc(cname(cityById(s.city)))}${s.y ? ' · ' + esc(s.y) : ''}`;
  return `<div class="${cls}" data-site="${esc(siteId(s))}"><div class="im"><img alt="" data-q="${esc(imgQ(s))}"></div>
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
  const c = city(), r = regionOf(c), ref = S.me && dist([S.me.lat, S.me.lon], c.c) < 40000 ? [S.me.lat, S.me.lon] : c.c;
  const inReg = s => (cityById(s.city) || {}).r === r.id;
  let list = D.sites.filter(inReg).sort((a, b) => (b.city === c.id) - (a.city === c.id) || dist(ref, a.c) - dist(ref, b.c));
  if (list.length < 4) list = list.concat(D.sites.filter(s => !inReg(s)).sort((a, b) => dist(c.c, a.c) - dist(c.c, b.c)).slice(0, 8 - list.length));
  $('#popH').textContent = t('popular') + ' · ' + nameL(r);
  $('#pRow').innerHTML = list.slice(0, 16).map(s => siteCard(s)).join(''); hookCards($('#pRow'));
}
// Dam olish joylari (bog'lar, sayilgohlar, muzeylar) — tanlangan shahar yoki eng yaqinlari
function renderLeisure() {
  const c = city(), ref = S.me && dist([S.me.lat, S.me.lon], c.c) < 40000 ? [S.me.lat, S.me.lon] : c.c;
  const notSite = o => !D.sites.some(x => dist(x.c, o.c) < 250);  // "Turistik joylar"da bor bo'lsa takrorlamaymiz
  let l = (D.leisure || []).filter(o => o.city === c.id && notSite(o));
  if (l.length < 3) l = l.concat((D.leisure || []).filter(o => o.city !== c.id && notSite(o) && (cityById(o.city) || {}).r === c.r));
  l = l.map(o => [o, dist(ref, o.c)]).sort((a, b) => a[1] - b[1]).slice(0, 8);
  $('#leiCard').hidden = !l.length;
  $('#lRow').innerHTML = l.map(([o, d], i) => `<button data-li="${i}"><span class="li" style="background:${CATS[o.k].col}1f;color:${CATS[o.k].col}">${CATS[o.k].ic}</span><span><b>${esc(o[S.lang] || (S.lang === 'uz' ? o.uz : o.en))}</b><small>${esc(t(o.k))} · ${fmtD(d)}</small></span></button>`).join('');
  $('#lRow').onclick = e => { const b = e.target.closest('[data-li]'); if (!b) return; const o = l[+b.dataset.li][0];
    go('map'); map.setView(o.c, 16); setCat(o.k); setTimeout(() => { const p = lastPois.find(x => x.id === 'cur:' + o.c.join(',')); if (p) L.popup({ maxWidth: 290 }).setLatLng(o.c).setContent(poiHtml(p)).openOn(map); }, 400); };
  $('#leiCard [data-lei]').onclick = () => { go('map'); map.setView(c.c, 13); setCat('park'); };
}
const QUICK = ['history', 'museum', 'attract', 'park', 'food', 'hotel', 'bank', 'hospital', 'pharmacy', 'taxi', 'metro', 'fuel', 'bus'];
function renderQuick() {
  $('#qRow').innerHTML = QUICK.filter(k => k !== 'metro' || city().metro).map(k => `<button class="qb" data-q="${k}"><span style="background:${CATS[k].col}1f;color:${CATS[k].col}">${CATS[k].ic}</span>${esc(tS(k))}</button>`).join('') +
    `<button class="qb" data-x="inter"><span style="background:#3d6fb61f;color:#3d6fb6">${svg('inter')}</span>${esc(tS('intercity'))}</button><button class="qb" data-go="tr"><span style="background:#8e44ad1f;color:#8e44ad">${svg('tr')}</span>${esc(t('trNav'))}</button>`;
  $('#qRow').onclick = e => {
    const x = e.target.closest('[data-x]'); if (x) { go('map'); tab('inter'); return; }
    const b = e.target.closest('[data-q]'); if (!b) return; go('map'); map.setView(S.me && dist([S.me.lat, S.me.lon], city().c) < 30000 ? [S.me.lat, S.me.lon] : city().c, 15); setCat(b.dataset.q);
  };
}
function renderOffCard() { /* yuklab olish bo'limi olib tashlandi: ilova o'zi internetsiz ishlaydi */ }

/* ---------- Obida oynasi + audio gid ---------- */
function openSite(s) {
  const c = cityById(s.city), on = S.saved.some(x => x.id === siteId(s));
  $('#modal').hidden = false; setImg($('#mImg'), imgQ(s), true);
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
// Eng sifatli ovozni tanlash: neyron/onlayn ovozlar birinchi
const VOICES = () => (window.speechSynthesis && speechSynthesis.getVoices && speechSynthesis.getVoices()) || [];
const voicesReady = () => new Promise(r => { if (VOICES().length) return r(); const tm = setTimeout(r, 1500); if (window.speechSynthesis) speechSynthesis.addEventListener('voiceschanged', () => { clearTimeout(tm); r(); }, { once: true }); });
const vScore = (v, l) => { const n = v.name.toLowerCase(), lg = (v.lang || '').toLowerCase().replace('_', '-');
  if (!lg.startsWith(l)) return -1;
  return (lg === (BCP[l] || '').toLowerCase() ? 3 : 0) + (/natural|neural/.test(n) ? 10 : 0) + (/online/.test(n) ? 4 : 0) + (/google/.test(n) ? 6 : 0) + (/premium|enhanced|siri/.test(n) ? 5 : 0) + (/madina|sardor|svetlana|dariya|dmitry|milena/.test(n) ? 2 : 0) - (/compact|espeak/.test(n) ? 8 : 0); };
const voiceFor = l => VOICES().map(v => [v, vScore(v, l)]).filter(x => x[1] >= 0).sort((a, b) => b[1] - a[1])[0]?.[0] || null;
if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {};
// O'zbekcha raqamlar so'z bilan
const UZ1 = ['', 'bir', 'ikki', 'uch', "to'rt", 'besh', 'olti', 'yetti', 'sakkiz', "to'qqiz"], UZ10 = ['', "o'n", 'yigirma', "o'ttiz", 'qirq', 'ellik', 'oltmish', 'yetmish', 'sakson', "to'qson"];
function uzNum(n) {
  n = Math.floor(+n); if (!n) return 'nol';
  const part = x => { let w = []; if (x >= 100) { w.push((x >= 200 ? UZ1[Math.floor(x / 100)] + ' ' : '') + 'yuz'); x %= 100; } if (x >= 10) { w.push(UZ10[Math.floor(x / 10)]); x %= 10; } if (x) w.push(UZ1[x]); return w.join(' '); };
  const w = []; if (n >= 1e6) { w.push(part(Math.floor(n / 1e6)) + ' million'); n %= 1e6; } if (n >= 1000) { w.push((n >= 2000 ? part(Math.floor(n / 1000)) + ' ' : 'bir ') + 'ming'); n %= 1000; } if (n) w.push(part(n));
  return w.join(' ');
}
const uzOrd = n => { const w = uzNum(n); return /[aeiou]$/.test(w) ? w + 'nchi' : w + 'inchi'; };
const ROM = s => { const v = { I: 1, V: 5, X: 10, L: 50, C: 100 }; let r = 0; for (let i = 0; i < s.length; i++) { const a = v[s[i]], b = v[s[i + 1]] || 0; r += a < b ? -a : a; } return r; };
function speechText(text, l) {
  let x = String(text).replace(/\[[^\]]*\]/g, '').replace(/\([^)]*\)/g, '').replace(/\s*[—–]\s*/g, ', ').replace(/[«»"“”„]/g, '').replace(/\s+/g, ' ');
  if (l === 'uz') {
    x = x.replace(/\bh\.\s?k\./g, 'hokazo').replace(/\bva b\./g, 'va boshqalar').replace(/(\d+)\s?km\b/g, '$1 kilometr').replace(/(\d+)\s?m\b/g, '$1 metr').replace(/(\d+)\s?ga\b/g, '$1 gektar')
      .replace(/\b([IVXLC]+)\s?[-–]\s?([IVXLC]+)\s+(asr)/g, (m, a, b, c) => uzOrd(ROM(a)) + ' va ' + uzOrd(ROM(b)) + ' ' + c)
      .replace(/\b([IVXLC]+)\s+(asr)/g, (m, a, c) => uzOrd(ROM(a)) + ' ' + c)
      .replace(/(\d+)\s?[-–]\s?(\d+)-yillar/g, (m, a, b) => uzOrd(a) + ', ' + uzOrd(b) + ' yillar')
      .replace(/(\d+)-(yil|asr|son|qavat|uy)/g, (m, a, c) => uzOrd(a) + ' ' + c)
      .replace(/\d[\d\s]*\d|\d/g, m => uzNum(m.replace(/\s/g, '')));
  } else if (l === 'ru') x = x.replace(/\b([IVXLC]+)(?=\s?(век|в\.|вв))/g, m => ROM(m));
  else x = x.replace(/\b([IVXLC]{2,})(?=\s?(century|centuries|siècle|Jh|yüzyıl|siglo))/g, m => ROM(m));
  return x.replace(/\s+([.,;:!?])/g, '$1').replace(/([.,])\1+/g, '$1').trim();
}
// O'zbekcha (lotin) → rus o'qiy oladigan kirill (o'zbekcha ovoz bo'lmaganda)
function uzToRuCyr(x) {
  const R = [[/o['ʻʼ‘’]/gi, 'о'], [/g['ʻʼ‘’]/gi, 'г'], [/sh/gi, 'ш'], [/ch/gi, 'ч'], [/ng\b/gi, 'нг'], [/yo/gi, 'ё'], [/yu/gi, 'ю'], [/ya/gi, 'я'], [/(^|[\s,.;:!?-])ye/gi, '$1е'], [/(^|[\s,.;:!?-])e/gi, '$1э'], [/['ʻʼ‘’]/g, ''],
    [/a/gi, 'а'], [/b/gi, 'б'], [/d/gi, 'д'], [/e/gi, 'е'], [/f/gi, 'ф'], [/g/gi, 'г'], [/h/gi, 'х'], [/i/gi, 'и'], [/j/gi, 'ж'], [/k/gi, 'к'], [/l/gi, 'л'], [/m/gi, 'м'], [/n/gi, 'н'], [/o/gi, 'о'], [/p/gi, 'п'], [/q/gi, 'к'], [/r/gi, 'р'], [/s/gi, 'с'], [/t/gi, 'т'], [/u/gi, 'у'], [/v/gi, 'в'], [/x/gi, 'х'], [/y/gi, 'й'], [/z/gi, 'з'], [/c/gi, 'к'], [/w/gi, 'в']];
  return R.reduce((s, [a, b]) => s.replace(a, b), x);
}
function speak(text, l, onend) {
  if (!window.speechSynthesis) { toast(t('error')); return false; }
  speechSynthesis.cancel();
  let v = voiceFor(l), say = speechText(text, l), lang = BCP[l] || l;
  if (!v && l === 'uz') { const ru = voiceFor('ru'); if (ru) { v = ru; say = uzToRuCyr(say); lang = 'ru-RU'; } }
  if (!v && l !== 'en') return false;
  // Gaplarga bo'lib o'qiymiz (Chrome uzun matnni ~15 s da kesadi)
  const parts = (say.match(/[^.!?。！？]+[.!?。！？]?/g) || [say]).map(p => p.trim()).filter(Boolean);
  parts.forEach((p, i) => { const u = new SpeechSynthesisUtterance(p); u.lang = v ? v.lang : lang; if (v) u.voice = v; u.rate = l === 'uz' && v && !/^uz/i.test(v.lang) ? .9 : .95; u.pitch = 1;
    if (i === parts.length - 1 && onend) u.onend = onend; speechSynthesis.speak(u); });
  S.voiceName = v ? v.name : '';
  return true;
}
const stopSpeak = () => { window.speechSynthesis && speechSynthesis.cancel(); $('#player').hidden = true; };
$('#pStop').onclick = stopSpeak;
async function playGuide(s, auto) {
  await voicesReady();
  const o = await wiki(siteQ(s), S.lang, true);
  let lang = S.lang, text = `${sname(s)}. ${sdesc(s)} ${o && o.lang === S.lang ? o.text : (S.lang === 'en' && o ? o.text : '')}`;
  if (!voiceFor(lang) && !(lang === 'uz' && voiceFor('ru'))) { lang = 'en'; text = `${s.en}. ${s.d[1]} ${o ? (o.en || '') : ''}`; toast(t('noVoice')); }
  $('#player').hidden = false; $('#pName').textContent = sname(s);
  if (!speak(text, lang, () => $('#player').hidden = true)) { $('#player').hidden = true; toast(t('noVoice')); return; }
  $('#pSub').textContent = (auto ? t('nearSite') + ' · ' : '') + t('audioGuide') + (S.voiceName ? ' · ' + S.voiceName.replace(/^(Microsoft|Google)\s*/, '').replace(/\s*\(.*$/, '').replace(/ - .*$/, '') : '');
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
    return `<li><span class="tn">${i + 1}</span><div class="item"><div class="nb sm"><img alt="" data-q="${esc(imgQ(s))}"></div><div class="bd"><b>${esc(sname(s))}</b><small>${esc(cname(cityById(s.city)))}${d ? ' · ' + fmtD(d) : ''}${s.y ? ' · ' + esc(s.y) : ''}</small>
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
  $('#profBody').innerHTML = `<section class="card"><div class="chead"><h3>🌐 ${esc(t('language'))}</h3></div><div class="lgrid">${LANGS.map(l => `<button data-l="${l[0]}" class="${l[0] === S.lang ? 'on' : ''}"><span><i class="fl fl-${l[0]}"></i></span>${l[1]}</button>`).join('')}</div></section>
    <section class="card"><div class="chead"><h3>⚙️ ${esc(t('settings'))}</h3></div>
      <label class="fld wide"><span>🏙️ ${esc(t('city'))}</span><select id="profCity" class="citysel">${$('#citySel').innerHTML}</select></label>
      <label class="sw"><input type="checkbox" id="profAudio" ${S.audioAuto ? 'checked' : ''}><span></span>🎧 ${esc(t('audioAuto'))}</label>
      <div class="acts"><button class="btn call" data-go="tickets">🎫 ${esc(t('tickets'))}</button><button class="btn" data-go="saved">♡ ${esc(t('savedNav'))} (${S.saved.length})</button><button class="btn red" data-go="sos">🆘 SOS</button></div></section>
    <section class="card"><div class="chead"><h3>ℹ️ ${esc(t('about'))}</h3></div><p class="note">UZB Map · OpenStreetMap, Nominatim, OSRM, Overpass, Wikipedia / Wikimedia Commons, Open-Meteo, Photon, Esri, MyMemory, Natural Earth.${S.heroCredit ? `<br>📷 ${esc(S.heroCredit.title)}${S.heroCredit.by ? ' · ' + esc(S.heroCredit.by) : ''}${S.heroCredit.lic ? ' · ' + esc(S.heroCredit.lic) : ''} · <a href="${esc(S.heroCredit.page)}" target="_blank" rel="noopener">Wikimedia Commons</a>` : ''}</p></section>`;
  $('#profCity').value = S.city; $('#profCity').onchange = e => setCity(e.target.value, false);
  $('#profAudio').onchange = e => setAudioAuto(e.target.checked);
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
    return `<div class="item"><div class="ic" style="background:var(--tealS)">${s ? svg('landmark') : (CATS[o.cat]?.ic || svg('pin'))}</div><div class="bd"><b>${esc(nm)}</b>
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
  food: { ph: [['restaurant','ресторан','restoran','cafe','кафе','kafe','oshxona','choyxona','чайхана','pizza','burger','lavash'], ['amenity:restaurant','amenity:cafe','amenity:fast_food']], ic: svg('food'), col: '#e67e22', z: 15, q: ['nwr["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]'], m: t => /^(restaurant|cafe|fast_food|food_court)$/.test(t.amenity) },
  hotel: { ph: [['hotel','отель','гостиница','mehmonxona','hostel','guest house','inn'], ['tourism:hotel','tourism:hostel','tourism:guest_house']], ic: svg('hotel'), col: '#8e44ad', z: 13, q: ['nwr["tourism"~"^(hotel|hostel|guest_house|motel|apartment)$"]'], m: t => /^(hotel|hostel|guest_house|motel|apartment)$/.test(t.tourism) },
  bank: { ph: [['bank','банк','atm','банкомат','bankomat'], ['amenity:bank','amenity:atm']], ic: svg('bank'), col: '#2c7be5', z: 15, q: ['nwr["amenity"~"^(bank|atm|bureau_de_change)$"]'], m: t => /^(bank|atm|bureau_de_change)$/.test(t.amenity) },
  hospital: { ph: [['hospital','больница','клиника','shifoxona','klinika','poliklinika','медицинский'], ['amenity:hospital','amenity:clinic','healthcare:hospital','healthcare:clinic']], ic: svg('hospital'), col: '#d64545', z: 13, q: ['nwr["amenity"~"^(hospital|clinic|doctors)$"]', 'nwr["healthcare"~"^(hospital|clinic|centre)$"]'], m: t => /^(hospital|clinic|doctors)$/.test(t.amenity) || /^(hospital|clinic|centre)$/.test(t.healthcare) },
  pharmacy: { ph: [['apteka','аптека','dorixona','pharmacy'], ['amenity:pharmacy']], ic: svg('pharmacy'), col: '#16a085', z: 15, q: ['nwr["amenity"="pharmacy"]'], m: t => t.amenity === 'pharmacy' },
  history: { ph: [['madrasa','медресе','masjid','мечеть','mosque','maqbara','мавзолей','mausoleum','minor','минарет'], ['historic']], ic: svg('history'), col: '#b8860b', z: 13, q: ['nwr["historic"]["name"]["historic"!~"^(memorial|wayside_cross|boundary_stone|milestone)$"]', 'nwr["heritage"]["name"]'], m: t => !!((t.historic && !/^(memorial|wayside_cross|boundary_stone|milestone)$/.test(t.historic)) || t.heritage) && !!t.name && !/^(museum|gallery)$/.test(t.tourism) },
  museum: { ph: [['museum','музей','muzey','teatr','театр','gallery','галерея'], ['tourism:museum','tourism:gallery','amenity:theatre']], ic: svg('museum'), col: '#7d4e9e', z: 12, q: ['nwr["tourism"~"^(museum|gallery)$"]["name"]', 'nwr["amenity"~"^(arts_centre|theatre|planetarium)$"]["name"]'], m: t => !!t.name && (/^(museum|gallery)$/.test(t.tourism) || /^(arts_centre|theatre|planetarium)$/.test(t.amenity)) },
  attract: { ph: [['park','парк','land','city','tower','башня','zoo','зоопарк','aqua'], ['tourism:attraction','tourism:theme_park','tourism:zoo','tourism:viewpoint','leisure:water_park']], ic: svg('attract'), col: '#d4537e', z: 12, q: ['nwr["tourism"~"^(attraction|viewpoint|theme_park|zoo|aquarium)$"]["name"]["historic"!~"."]', 'nwr["leisure"~"^(water_park|amusement_arcade|stadium|marina)$"]["name"]', 'nwr["man_made"="tower"]["tourism"]["name"]'], m: t => !!t.name && !t.historic && (/^(attraction|viewpoint|theme_park|zoo|aquarium)$/.test(t.tourism) || /^(water_park|amusement_arcade|stadium|marina)$/.test(t.leisure)) },
  park: { ph: [['park','парк','bog','сад','garden','istirohat','сквер','skver'], ['leisure:park','leisure:garden']], ic: svg('park'), col: '#3b8b3b', z: 13, q: ['nwr["leisure"~"^(park|garden|nature_reserve)$"]["name"]', 'nwr["landuse"="recreation_ground"]["name"]'], m: t => !!t.name && (/^(park|garden|nature_reserve)$/.test(t.leisure) || t.landuse === 'recreation_ground') },
  taxi: { ic: svg('taxi'), col: '#e8b10e', z: 13, q: ['nwr["amenity"="taxi"]', 'nwr["office"="taxi"]'], m: t => t.amenity === 'taxi' || t.office === 'taxi' },
  bus: { ic: svg('bus'), col: '#1a9ad6', z: 16, q: ['node["highway"="bus_stop"]', 'node["public_transport"="platform"]["bus"="yes"]'], m: t => t.highway === 'bus_stop' },
  metro: { ic: svg('metro'), col: '#c0392b', z: 12, q: ['nwr["station"="subway"]', 'nwr["railway"="station"]["subway"="yes"]'], m: t => t.station === 'subway' || t.subway === 'yes' },
  fuel: { ph: [['азс','fuel','zapravka','metan','propan','benzin'], ['amenity:fuel']], ic: svg('fuel'), col: '#34495e', z: 14, q: ['nwr["amenity"="fuel"]'], m: t => t.amenity === 'fuel' },
  mahalla: { ic: svg('mahalla'), col: '#27ae60', z: 14, q: ['nwr["place"~"^(neighbourhood|quarter|suburb)$"]', 'rel["boundary"="administrative"]["admin_level"~"^(9|10)$"]', 'nwr["name"~"[Mm]ahalla|[Мм]ахалл"]', 'way["landuse"="residential"]["name"]'], m: t => /^(neighbourhood|quarter|suburb)$/.test(t.place) || (t.landuse === 'residential' && t.name) || (t.boundary && t.name) },
};
function renderCats() {
  $('#cats').innerHTML = Object.keys(CATS).filter(k => k !== 'mahalla' && (k !== 'metro' || city().metro)).map(k => `<button data-c="${k}" class="${S.cat === k ? 'on' : ''}"><span class="ce" style="background:${CATS[k].col}22;color:${CATS[k].col}">${CATS[k].ic}</span>${esc(tS(k))}</button>`).join('');
}
$('#cats').onclick = e => { const b = e.target.closest('[data-c]'); if (b) setCat(S.cat === b.dataset.c ? null : b.dataset.c); };
function setCat(k) {
  S.cat = k; renderCats(); tab('places');
  if (!k) { poiLayer && poiLayer.clearLayers(); renderPlaces([]); return; }
  loadPois();
}
const OVERPASS = ['https://overpass-api.de/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter'];
const OVC = new Map();  // so'rov keshi (10 daqiqa)
// Serverlar band bo'lsa ham tez: bir vaqtda (1,2 s oraliq bilan) so'raladi, birinchi to'g'ri javob olinadi, qolganlari bekor qilinadi
// Navbat: serverlar bir vaqtda ko'p so'rovga 429 beradi — bittadan yuboramiz, foydalanuvchi so'rovi fondagidan oldin
const OVQ = { hi: [], lo: [], busy: false };
function overpass(q, low, stale) {
  const hit = OVC.get(q); if (hit && Date.now() - hit.t < 6e5) return Promise.resolve(hit.r);
  return new Promise((res, rej) => { (low ? OVQ.lo : OVQ.hi).push({ q, res, rej, stale }); ovPump(); });
}
async function ovPump() {
  if (OVQ.busy) return; const job = OVQ.hi.shift() || OVQ.lo.shift(); if (!job) return;
  if (job.stale && job.stale()) { job.rej('stale'); return ovPump(); }
  OVQ.busy = true;
  try { job.res(await overpassRaw(job.q)); } catch (e) { job.rej(e); } finally { OVQ.busy = false; ovPump(); }
}
function overpassRaw(q) {
  const hit = OVC.get(q); if (hit && Date.now() - hit.t < 6e5) return Promise.resolve(hit.r);
  const ctls = [];
  return new Promise((res, rej) => {
    let left = OVERPASS.length, done = false;
    OVERPASS.forEach((u, i) => setTimeout(async () => {
      if (done) { left--; return; }
      const c = new AbortController(); ctls.push(c); const to = setTimeout(() => c.abort(), 22000);
      try {
        const r = await fetch(u, { method: 'POST', body: 'data=' + encodeURIComponent(q), headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, signal: c.signal });
        if (!r.ok) throw r.status;
        const j = await r.json(); if (done) return;
        done = true; OVC.set(q, { t: Date.now(), r: j }); ctls.forEach(x => x !== c && x.abort()); res(j);
      } catch (e) { if (--left === 0 && !done) rej(e); } finally { clearTimeout(to); }
    }, i * 1200));
  });
}
// Photon (komoot) — tez nom bo'yicha qidiruv (≈0,5–1 s)
const PH_T = { N: 'node', W: 'way', R: 'relation' };
const withTimeout = (ms, outer) => { const c = new AbortController(); const tm = setTimeout(() => c.abort(), ms); outer && outer.addEventListener('abort', () => c.abort()); c.signal.addEventListener('abort', () => clearTimeout(tm)); return c.signal; };
async function photon(params, signal) {
  const r = await fetchJ('https://photon.komoot.io/api/?' + new URLSearchParams(params), { signal: withTimeout(2500, signal) });
  return (r.features || []).map(f => { const p = f.properties || {}; return { id: (PH_T[p.osm_type] || 'node') + '/' + p.osm_id, lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0],
    tags: { name: p.name, [p.osm_key]: p.osm_value, 'addr:street': p.street, 'addr:housenumber': p.housenumber, 'addr:city': p.city }, p }; }).filter(o => o.tags.name);
}
// Internetsiz modul
const Off = OfflineMod({ t, overpass, dist, lang: () => S.lang });
let poiReq = 0, poiT, lastPois = [];
async function quickPois(C, k, bb) {
  const [s0, w0, n0, e0] = bb.split(',').map(Number), words = C.ph[0].slice(0, 2);  // Photon cheklovi: kamroq so'rov
  const qs = words.map(w => { const p = new URLSearchParams({ q: w, bbox: [w0, s0, e0, n0].join(','), limit: '40' }); C.ph[1].forEach(tg => p.append('osm_tag', tg)); return p; });
  const all = await Promise.all(qs.map(p => fetchJ('https://photon.komoot.io/api/?' + p, { signal: withTimeout(5000) }).catch(() => ({ features: [] }))));
  const seen = new Set(), out = [];
  all.forEach(r => (r.features || []).forEach(f => { const p = f.properties || {}; const id = (PH_T[p.osm_type] || 'node') + '/' + p.osm_id; if (!p.name || seen.has(id)) return; seen.add(id);
    out.push({ id, lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0], tags: { name: p.name, [p.osm_key]: p.osm_value, 'addr:street': p.street, 'addr:housenumber': p.housenumber }, cat: k }); }));
  return out;
}
// Qo'lda tekshirilgan dam olish joylari (data.js → leisure) — xaritada darhol, internetsiz ham
function curatedIn(k, b) {
  return (D.leisure || []).filter(o => o.k === k && b.contains(o.c)).map(o => ({ id: 'cur:' + o.c.join(','), lat: o.c[0], lon: o.c[1], cat: k, cur: true,
    tags: { name: o[S.lang] || (S.lang === 'uz' ? o.uz : o.en) || o.uz, 'name:uz': o.uz, 'name:en': o.en, 'name:ru': o.ru, description: S.lang === 'uz' ? o.d && o.d[0] : o.d && o.d[1], website: o.w } }));
}
// Joylar keshi (qurilmada, 3 kun): qayta ochilganda darhol, internetsiz ham ko'rinadi
const PC_KEY = 'poiC', PC_TTL = 3 * 864e5;
let PCm = null;
const pcAll = () => PCm || (PCm = LS.get(PC_KEY, {}));
function pcGet(key, b) { const e = pcAll()[key]; if (!e || Date.now() - e.t > PC_TTL * 3) return []; return e.l.filter(o => !b || b.contains([o.lat, o.lon])); }
function pcPut(key, items) {
  const all = pcAll(), old = (all[key] && all[key].l) || [], m = new Map(old.map(o => [o.id, o]));
  items.forEach(o => { if (o.lat == null || String(o.id).startsWith('cur:')) return; const tg = {}; ['name', 'name:uz', 'name:ru', 'name:en', 'amenity', 'tourism', 'leisure', 'historic', 'healthcare', 'shop', 'phone', 'contact:phone', 'opening_hours', 'website', 'stars', 'cuisine', 'addr:street', 'addr:housenumber', 'operator', 'brand', 'fuel:cng', 'fuel:lpg'].forEach(k => { if (o.tags[k]) tg[k] = o.tags[k]; }); m.set(o.id, { id: o.id, lat: o.lat, lon: o.lon, cat: o.cat, tags: tg }); });
  all[key] = { t: Date.now(), l: [...m.values()].slice(-700) };
  const keys = Object.keys(all).sort((a, b) => all[b].t - all[a].t); keys.slice(30).forEach(k => delete all[k]);
  try { LS.set(PC_KEY, all); } catch { delete all[keys[keys.length - 1]]; try { LS.set(PC_KEY, all); } catch {} }
}
// Shahar xaritasini fonda saqlash (11–14 daraja, ≈150 plitka) — internetsiz ham xarita ochiladi
const tileXY = (lat, lon, z) => { const n = 2 ** z, x = Math.floor((lon + 180) / 360 * n), r = lat * Math.PI / 180; return [x, Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n)]; };
function prefetchTiles() {
  const c = city(), done = LS.get('tilesDone', {}); if (!online() || done[c.id] || !('serviceWorker' in navigator)) return;
  const urls = []; [[11, 1], [12, 1], [13, 2], [14, 4]].forEach(([z, R]) => { const [x0, y0] = tileXY(c.c[0], c.c[1], z);
    for (let x = x0 - R; x <= x0 + R; x++) for (let y = y0 - R; y <= y0 + R; y++) urls.push(`https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/${z}/${y}/${x}`); });
  (async () => { for (let i = 0; i < urls.length; i += 6) { if (!online()) return; await Promise.all(urls.slice(i, i + 6).map(u => fetch(u, { mode: 'no-cors' }).catch(() => {}))); await new Promise(r => setTimeout(r, 250)); }
    done[c.id] = Date.now(); LS.set('tilesDone', done); })();
}
// Shahar uchun asosiy joylarni fonda oldindan yuklash (mehmonxona, shifoxona, dorixona, bank, ovqat)
let prefDone = {};
function prefetchCity() {
  const c = city(); if (!online() || prefDone[c.id]) return; prefDone[c.id] = 1;
  setTimeout(prefetchTiles, 8000);
  const d = c.id === 'tashkent' ? .07 : .05, bb = [c.c[0] - d, c.c[1] - d * 1.3, c.c[0] + d, c.c[1] + d * 1.3].map(x => x.toFixed(4)).join(',');
  const cats = ['hotel', 'hospital', 'pharmacy', 'bank', 'food', 'fuel'];
  (async () => { for (const k of cats) {
    const key = c.id + '|' + k, e = pcAll()[key]; if (e && Date.now() - e.t < PC_TTL) continue;
    try { const r = await overpass(`[out:json][timeout:30];(${CATS[k].q.map(x => x + '(' + bb + ');').join('')});out center tags 500;`, true);
      pcPut(key, r.elements.map(e => ({ id: e.type + '/' + e.id, lat: e.lat ?? e.center?.lat, lon: e.lon ?? e.center?.lon, tags: e.tags || {}, cat: k })).filter(x => x.lat != null && x.tags.name)); } catch {}
    await new Promise(r => setTimeout(r, 1500));
  } })();
}
async function loadPois() {
  const k = S.cat; if (!k || !map) return;
  const C = CATS[k];
  if (map.getZoom() < C.z) {  // avtomatik yaqinlashtirish (moveend → qayta yuklanadi)
    const me = S.me && map.getBounds().contains([S.me.lat, S.me.lon]) ? [S.me.lat, S.me.lon] : map.getCenter();
    $('#pane-places').innerHTML = `<p class="empty">${esc(t('loading'))}</p>`; map.setView(me, C.z); return; }
  const b = map.getBounds(), bb = [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].map(x => x.toFixed(5)).join(',');
  const id = ++poiReq; $('#pane-places').innerHTML = `<p class="empty">${esc(t('loading'))}</p>`;
  const fromOffline = () => {
    const items = Off.poisIn(b, C.m).map(o => ({ ...o, cat: k, off: true }));
    lastPois = items; drawPois(items); renderPlaces(items, true); return items.length;
  };
  const pkey = S.city + '|' + k, cached = pcGet(pkey, b).map(o => ({ ...o, cat: k }));
  if (!online()) {
    const cur0 = curatedIn(k, b), items = cur0.concat(cached);
    if (items.length) { lastPois = items; drawPois(items); renderPlaces(items); return; }
    if (!fromOffline()) $('#pane-places').innerHTML = `<p class="empty">${esc(t('offNoData'))}</p>`; return; }
  const q = `[out:json][timeout:25];(${C.q.map(x => x + '(' + bb + ');').join('')});out center tags 300;`;
  // 1) tezkor natija: Photon (≈1 s), 2) to'liq ro'yxat: Overpass — kelganda almashtiradi
  let full = false, quick = [];
  const cur = curatedIn(k, b);
  { const seen0 = new Set(cur.map(o => (o.tags.name || '').toLowerCase())); quick = cur.concat(cached.filter(o => !seen0.has((o.tags.name || '').toLowerCase()))); }
  if (quick.length) { lastPois = quick; drawPois(quick); renderPlaces(quick); }
  if (C.ph) quickPois(C, k, bb).then(items => {
    if (full || id !== poiReq || !items.length) return;
    const seen = new Set(quick.map(o => (o.tags.name || '').toLowerCase()));
    quick = quick.concat(items.filter(o => !seen.has((o.tags.name || '').toLowerCase())));
    lastPois = quick; drawPois(quick); renderPlaces(quick);
  }).catch(() => {});
  try {
    const r = await overpass(q, false, () => id !== poiReq); if (id !== poiReq) return; full = true;
    let items = r.elements.map(e => ({ id: e.type + '/' + e.id, lat: e.lat ?? e.center?.lat, lon: e.lon ?? e.center?.lon, tags: e.tags || {}, cat: k })).filter(x => x.lat != null && (x.tags.name || /^(bus|bank|fuel|pharmacy|taxi)$/.test(k)));
    const seen = new Set(items.map(o => (o.tags.name || '').toLowerCase()));
    items = cur.filter(o => !seen.has((o.tags.name || '').toLowerCase())).concat(items);
    pcPut(pkey, items);
    lastPois = items; drawPois(items); renderPlaces(items);
  } catch { if (id === poiReq && !quick.length && !fromOffline()) $('#pane-places').innerHTML = `<p class="empty">${esc(t('error'))}</p>`; }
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
  if (!S.cat) { el.innerHTML = `<div class="hint">${Object.keys(CATS).filter(k => k !== 'mahalla').map(k => `<button data-c2="${k}"><span style="background:${CATS[k].col}22;color:${CATS[k].col}">${CATS[k].ic}</span>${esc(tS(k))}</button>`).join('')}</div>`;
    el.onclick = e => { const b = e.target.closest('[data-c2]'); if (b) setCat(b.dataset.c2); }; return; }
  el.onclick = null;
  if (!items.length) { el.innerHTML = `<p class="empty">${esc(t('nothing'))}</p>`; return; }
  const ref = S.me && map.getBounds().contains([S.me.lat, S.me.lon]) ? [S.me.lat, S.me.lon] : [map.getCenter().lat, map.getCenter().lng];
  const list = items.map(p => [p, dist(ref, [p.lat, p.lon])]).sort((a, b) => a[1] - b[1]).slice(0, 80);
  el.innerHTML = `<p class="note">${items.length} · ${off ? '📦 ' + esc(t('offUsing')) : esc(t('places'))}</p>` + list.map(([p, d]) => {
    const ph = phones(p.tags);
    return `<div class="item"><div class="ic" style="background:${CATS[p.cat].col}22;color:${CATS[p.cat].col}">${CATS[p.cat].ic}</div><div class="bd"><b>${esc(poiTitle(p))}</b>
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
let map, routeLayer, meMarker, layers = {}, offLayer, siteLayer, mhlLayer;
// Mahallalar nomi to'g'ridan-to'g'ri xaritada (alohida bo'lim o'rniga). 13-darajali plitka bo'yicha, 7 kun saqlanadi.
const MHL = LS.get('mhl', {}), MHL_DONE = new Set();
function mhlDraw() {
  if (!mhlLayer) return; mhlLayer.clearLayers(); if (map.getZoom() < 14) return;
  const b = map.getBounds().pad(.2), seen = new Set();
  for (const k in MHL) for (const o of MHL[k].l) {
    if (!b.contains([o[0], o[1]]) || seen.has(o[2])) continue; seen.add(o[2]);
    L.marker([o[0], o[1]], { interactive: false, keyboard: false, icon: L.divIcon({ className: 'mhl', html: '<span>' + esc(o[2]) + '</span>', iconSize: null }) }).addTo(mhlLayer);
  }
}
async function mhlUpdate() {
  if (!map || !mhlLayer) return; mhlDraw();
  if (map.getZoom() < 14 || !online()) return;
  const n = 2 ** 13, c = map.getCenter(), x = Math.floor((c.lng + 180) / 360 * n), r = c.lat * Math.PI / 180, y = Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n), key = x + '/' + y;
  if (MHL_DONE.has(key) || (MHL[key] && Date.now() - MHL[key].t < 7 * 864e5)) return; MHL_DONE.add(key);
  const lon = i => i / n * 360 - 180, lat = j => Math.atan(Math.sinh(Math.PI * (1 - 2 * j / n))) * 180 / Math.PI;
  const bb = [lat(y + 1), lon(x), lat(y), lon(x + 1)].map(v => v.toFixed(4)).join(',');
  try {
    const r2 = await overpass(`[out:json][timeout:25];(nwr["place"~"^(neighbourhood|quarter)$"]["name"](${bb});rel["boundary"="administrative"]["admin_level"~"^(9|10)$"]["name"](${bb}););out center tags 300;`, true);
    const nm = tg => tg['name:' + S.lang] || (S.lang === 'uz' ? tg['name:uz'] : '') || tg.name;
    MHL[key] = { t: Date.now(), l: r2.elements.map(e => [e.lat ?? e.center?.lat, e.lon ?? e.center?.lon, nm(e.tags || {})]).filter(o => o[0] != null && o[2]) };
    const ks = Object.keys(MHL); if (ks.length > 60) ks.sort((p, q) => MHL[p].t - MHL[q].t).slice(0, ks.length - 60).forEach(k => delete MHL[k]);
    LS.set('mhl', MHL); mhlDraw();
  } catch { MHL_DONE.delete(key); }
}
// Sun'iy yo'ldosh: har bir joy uchun eng aniq mavjud rasm. Esri ba'zi hududlarda 19-darajada "rasm yo'q" plitkasini beradi —
// shunda 18/17-darajadagi haqiqiy rasm tiniq kattalashtiriladi (bo'sh kulrang ekran o'rniga).
const SAT_URL = (z, y, x) => `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${y}/${x}`;
const SatLayer = L.GridLayer.extend({
  // Rasm xiralashmasin: bu hududdagi eng aniq daraja aniqlansa, undan ortiq yaqinlashtirilmaydi
  onAdd(m) {
    L.GridLayer.prototype.onAdd.call(this, m);
    this.on('loading', () => { this._nat = null; });
    this.on('load', () => { const z = m.getZoom(); if (this._nat != null && this._nat >= 17 && this._nat < z) { m.setMaxZoom(this._nat); m.setZoom(this._nat); toast('🛰️ ' + t('satMax')); } });
    this._unlock = () => { if (m.getMaxZoom() < 21) m.setMaxZoom(21); };
    m.on('dragend', this._unlock);
  },
  onRemove(m) { m.off('dragend', this._unlock); m.setMaxZoom(21); L.GridLayer.prototype.onRemove.call(this, m); },
  createTile(c, done) {
    const cv = document.createElement('canvas'); cv.width = cv.height = 256; const ctx = cv.getContext('2d');
    (async () => {
      for (let z = Math.min(c.z, 19); z >= Math.max(0, c.z - 6); z--) {
        const f = 2 ** (c.z - z), x = Math.floor(c.x / f), y = Math.floor(c.y / f);
        try {
          const r = await fetch(SAT_URL(z, y, x)); if (!r.ok) continue;
          const b = await r.blob(); if (b.size < 3000 && z >= 17) continue;  // "Map data not yet available"
          const im = await createImageBitmap(b), s = 256 / f;
          ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
          ctx.drawImage(im, (c.x % f) * s, (c.y % f) * s, s, s, 0, 0, 256, 256);
          if (this._map && c.z === this._map.getZoom()) this._nat = Math.max(this._nat == null ? -1 : this._nat, z);
          return done(null, cv);
        } catch {}
      }
      done(null, cv);
    })();
    return cv;
  },
});
function initMap() {
  if (map) return;
  // Popup sarlavha va pastki panel ostida qolmasin
  L.Popup.prototype.options.autoPanPaddingTopLeft = L.point(16, 130);
  L.Popup.prototype.options.autoPanPaddingBottomRight = L.point(70, innerWidth < 900 ? Math.round(innerHeight * .42) + 90 : 30);
  map = L.map('map', { zoomControl: false, attributionControl: false,  // manbalar ⓘ tugmasi ortida
  preferCanvas: true, maxZoom: 21 }).setView(city().c, city().z);
  L.control.zoom({ position: 'bottomright' }).addTo(map);
  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);
  // Manbalar — faqat ⓘ bosilganda ko'rinadi (OSM/Esri litsenziyasi talabi)
  const Info = L.Control.extend({ options: { position: 'bottomleft' }, onAdd() {
    const d = L.DomUtil.create('div', 'mapinfo-wrap'); L.DomEvent.disableClickPropagation(d);
    d.innerHTML = '<button class="mapinfo" aria-label="info">i</button><span class="creditspop" hidden>© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> · Esri · OSRM · Photon · Wikimedia · Open-Meteo</span>';
    d.firstChild.onclick = () => { d.lastChild.hidden = !d.lastChild.hidden; }; return d; } });
  new Info().addTo(map);
  // CARTO endi API kalit talab qiladi (2026-11) — asosiy qatlam: Esri World Street Map (kalitsiz)
  layers.voyager = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', { maxZoom: 21, maxNativeZoom: 19, attribution: '© Esri, HERE, Garmin, © OpenStreetMap' });
  layers.osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 21, maxNativeZoom: 19, attribution: '© OpenStreetMap' });
  layers.sat = L.layerGroup([new SatLayer({ maxZoom: 21, attribution: '© Esri, Maxar, Earthstar Geographics' }),
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', { maxZoom: 21, maxNativeZoom: 19 })]);
  layers.off = offLayer = Off.makeLayer();
  setLayer('osm');  // xarita doim batafsil holatda ochiladi
  poiLayer = L.layerGroup().addTo(map); routeLayer = L.layerGroup().addTo(map);
  siteLayer = L.layerGroup().addTo(map); mhlLayer = L.layerGroup().addTo(map); setTimeout(mhlUpdate, 1500);
  D.sites.forEach(s => {
    const el = document.createElement('div'); el.className = 'sitepin'; el.innerHTML = '<img alt=""><span>' + svg('landmark') + '</span>';
    L.marker(s.c, { icon: L.divIcon({ html: el, className: '', iconSize: [44, 52], iconAnchor: [22, 50] }), title: s.en, zIndexOffset: 200 }).on('click', () => openSite(s)).addTo(siteLayer);
    if (s.img) { const im = el.querySelector('img'); im.onload = () => el.classList.add('ph'); im.src = FILEPATH(s.img, 120); }
    else wiki(siteQ(s)).then(o => { if (o && o.img) { const im = el.querySelector('img'); im.onload = () => el.classList.add('ph'); im.src = o.img; } });
  });
  map.on('moveend', () => { clearTimeout(poiT); if (S.cat) poiT = setTimeout(loadPois, 350); mhlUpdate();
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
  if (!layers[k]) k = 'osm';
  // Internetsiz: batafsil xarita o'rniga oldindan saqlangan Esri plitkalari ko'rsatiladi
  const use = k === 'osm' && !online() ? 'voyager' : k;
  for (const x in layers) if (map.hasLayer(layers[x])) map.removeLayer(layers[x]);
  layers[use].addTo(map); if (layers[use].bringToBack) layers[use].bringToBack();
  if (k !== 'off') { S.layer = k; LS.set('layer', k); }
  $$('#lyMenu [data-ly]').forEach(b => b.classList.toggle('on', b.dataset.ly === k));
  $('#offBadge').hidden = k !== 'off';
}
$('#lyBtn').onclick = e => { e.stopPropagation(); $('#lyMenu').hidden = !$('#lyMenu').hidden; };
$('#lyMenu').onclick = e => { const b = e.target.closest('[data-ly]'); if (!b) return; $('#lyMenu').hidden = true;
  if (b.dataset.ly === '3d') { Map3D.active() ? Map3D.exit() : Map3D.enter(); return; }
  if (Map3D.active()) Map3D.exit(); setLayer(b.dataset.ly === 'sat' && S.layer === 'sat' ? 'osm' : b.dataset.ly); };  // qayta bosilsa — batafsil xaritaga qaytadi
addEventListener('offline', () => { toast('📦 ' + t('offMode')); if (map && S.layer === 'osm') setLayer('osm'); });  // saqlangan plitkalar bilan xarita ishlashda davom etadi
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
let sT, searchHits = [], sCtl, sSeq = 0;
const SCACHE = new Map();
$('#q').addEventListener('input', () => { clearTimeout(sT); const v = $('#q').value.trim(); if (v.length < 2) { $('#sugg').hidden = true; return; } sT = setTimeout(() => search(v), 280); });
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter') { clearTimeout(sT); search($('#q').value.trim()); } });
const norm = x => String(x || '').toLowerCase().replace(/[ʻʼ‘’`']/g, '').replace(/ё/g, 'е');
// "restoran", "mehmonxona", "park"... — kategoriya taklifi (darhol, internetsiz)
function catIntent(v) {
  const low = norm(v); if (low.length < 3) return [];
  return Object.keys(CATS).filter(k => { if (k === 'mahalla') return false; const C = CATS[k]; const words = [...(C.ph ? C.ph[0] : []), t(k)]; return words.some(w => { w = norm(w); return w.startsWith(low) || low.startsWith(w.slice(0, Math.max(4, w.length - 2))) || w.split(' ').some(x => x.length > 3 && x.startsWith(low)); }); })
    .slice(0, 2).map(k => ({ id: 'cat:' + k, cat: k, name: t(k), sub: '📍 ' + t('nearby') + ' · ' + cname(city()), ic: CATS[k].ic }));
}
function localHits(v) {
  const low = norm(v);
  const cities = D.cities.filter(c => [c.uz, c.en, c.ru].some(x => norm(x).includes(low))).slice(0, 3).map(c => ({ id: 'city:' + c.id, lat: c.c[0], lon: c.c[1], name: cname(c), sub: '🏙️ ' + nameL(regionOf(c)), cityId: c.id }));
  const sites = D.sites.filter(s => norm(s.uz + ' ' + s.en).includes(low)).slice(0, 4).map(s => ({ id: siteId(s), lat: s.c[0], lon: s.c[1], name: sname(s), sub: '🕌 ' + cname(cityById(s.city)), site: s }));
  const lei = (D.leisure || []).filter(o => norm([o.uz, o.en, o.ru].join(' ')).includes(low)).slice(0, 4).map(o => ({ id: 'cur:' + o.c.join(','), lat: o.c[0], lon: o.c[1], name: o[S.lang] || (S.lang === 'uz' ? o.uz : o.en), sub: t(o.k) + ' · ' + cname(cityById(o.city) || city()) }));
  return [...catIntent(v), ...cities, ...sites, ...lei, ...Off.search(v).slice(0, 5)];
}
function drawSugg(hits, loading) {
  const box = $('#sugg'); box.hidden = false; searchHits = hits;
  box.innerHTML = (hits.length ? hits.map((h, i) => `<div data-h="${i}"${h.cat ? ' class="scat"' : ''}>${h.ic ? `<span class="sic" style="color:${CATS[h.cat].col}">${h.ic}</span>` : ''}<b>${esc(h.name)}</b><small>${esc(h.sub || '')}</small></div>`).join('') : '')
    + (loading ? `<div><small>${esc(t('loading'))}</small></div>` : (hits.length ? '' : `<div><small>${esc(online() ? t('nothing') : t('offNoPack'))}</small></div>`));
}
async function search(v) {
  if (!v) return;
  const seq = ++sSeq; sCtl && sCtl.abort();
  const loc = localHits(v);
  const key = v.toLowerCase() + '|' + S.city;
  if (SCACHE.has(key)) { drawSugg([...loc, ...SCACHE.get(key)]); return; }
  drawSugg(loc, online());
  if (!online()) return;
  sCtl = new AbortController();
  const c = map ? map.getCenter() : { lat: city().c[0], lng: city().c[1] };
  let net = [];
  try {
    net = (await photon({ q: v, lat: c.lat, lon: c.lng, limit: '8', bbox: '55.9,37.1,73.2,45.6' }, sCtl.signal))
      .map(o => ({ id: o.id, lat: o.lat, lon: o.lon, name: o.p.name, sub: [o.p.street && (o.p.street + (o.p.housenumber ? ' ' + o.p.housenumber : '')), o.p.district, o.p.city || o.p.county, o.p.osm_value && o.p.osm_value.replace(/_/g, ' ')].filter(Boolean).join(', '), tags: o.tags }));
  } catch (e) {
    if (sCtl.signal.aborted) return;
    try {  // zaxira: Nominatim
      const vb = [c.lng - .6, c.lat + .4, c.lng + .6, c.lat - .4].join(',');
      const r = await fetchJ('https://nominatim.openstreetmap.org/search?' + new URLSearchParams({ format: 'jsonv2', q: v, countrycodes: 'uz', 'accept-language': S.lang, limit: '8', viewbox: vb, namedetails: '1' }), { signal: sCtl.signal });
      net = r.map(x => ({ id: x.osm_type + '/' + x.osm_id, lat: +x.lat, lon: +x.lon, name: x.name || x.display_name.split(',')[0], sub: x.display_name.split(',').slice(1, 4).join(','), tags: { name: x.name } }));
    } catch {}
  }
  if (seq !== sSeq) return;
  const seen = new Set(loc.map(h => norm(h.name)));
  net = net.filter(h => !seen.has(norm(h.name)));
  SCACHE.set(key, net); drawSugg([...loc, ...net]);
}
$('#sugg').onclick = e => {
  const el = e.target.closest('[data-h]'); if (!el) return; const h = searchHits[+el.dataset.h]; $('#sugg').hidden = true; $('#q').blur();
  if (h.cat) { go('map'); map.setView(S.me && dist([S.me.lat, S.me.lon], city().c) < 30000 ? [S.me.lat, S.me.lon] : city().c, Math.max(CATS[h.cat].z + 1, 14)); setCat(h.cat); return; }
  if (h.cityId) { setCity(h.cityId, false); go('map'); map.setView(cityById(h.cityId).c, cityById(h.cityId).z); return; }
  if (h.site) { openSite(h.site); return; }
  go('map'); map.setView([h.lat, h.lon], 17);
  L.popup({ maxWidth: 290 }).setLatLng([h.lat, h.lon]).setContent(`<div class="pop"><b>${esc(h.name)}</b><br><small>${esc(h.sub)}</small><div class="acts"><button class="btn call" data-rt="${esc(h.id)}">🧭 ${esc(t('dir'))}</button><button class="btn" data-drv="${esc(h.id)}">🚕 ${esc(t('showDriver'))}</button></div></div>`).openOn(map);
};

/* ---------- Yo'nalish ---------- */
function setFrom(p, l) { S.from = { ...p, label: l || p.label }; $('#rFrom').value = S.from.label || ''; }
function setTo(p) { S.to = p; $('#rTo').value = p.label || ''; }
function setMode(m) { S.mode = m; $$('#modes button').forEach(b => b.classList.toggle('on', b.dataset.m === m)); }
$('#modes').onclick = e => { const b = e.target.closest('[data-m]'); if (b) { setMode(b.dataset.m); if (S.from && S.to) runRoute(); else if (b.dataset.m === 'bus') showCityBuses($('#rOut')); } };
// Shahar avtobus yo'nalishlari ro'yxati: tasdiqlangan (data.js) + OSM (bor bo'lsa), 7 kun kesh
async function cityBusRoutes(c) {
  const cur = (D.buses && D.buses[c.id]) || [], key = 'busR_' + c.id, hit = LS.get(key, null);
  let osm = hit && Date.now() - hit.t < 7 * 864e5 ? hit.l : null;
  if (!osm && online()) { try { const d = .15; const r = await overpass(`[out:json][timeout:25];rel["type"="route"]["route"~"^(bus|trolleybus|minibus)$"](${c.c[0] - d},${c.c[1] - d},${c.c[0] + d},${c.c[1] + d});out tags;`, true);
    osm = r.elements.map(e => ({ n: e.tags.ref || '', a: e.tags.from || '', b: e.tags.to || '', nm: e.tags.name || '' })).filter(x => x.n || x.nm); LS.set(key, { t: Date.now(), l: osm }); } catch { osm = []; } }
  const seen = new Set(cur.map(x => x.n)), out = cur.slice();
  (osm || []).forEach(x => { if (x.n && seen.has(x.n)) return; seen.add(x.n); out.push(x); });
  return out.sort((a, b) => (parseInt(a.n) || 9999) - (parseInt(b.n) || 9999) || String(a.n).localeCompare(b.n));
}
function busListHtml(list, c) {
  if (!list.length) return `<p class="note">🚌 ${esc(t('busNoData'))}</p>`;
  return `<h4 class="bh">🚌 ${esc(t('cityBuses'))} · ${esc(cname(c))} <small>(${list.length})</small></h4><div class="blist">` + list.map(x => `<div class="bl"><b>${esc(x.n || '—')}</b><span>${esc(x.a && x.b ? x.a + ' → ' + x.b : (x.nm || x.a || x.b))}</span>${x.h ? `<small>🕒 ${esc(x.h)}</small>` : ''}</div>`).join('') + '</div>';
}
async function showCityBuses(out, prefix = '') {
  const c = city(), cur = (D.buses && D.buses[c.id]) || [];
  out.innerHTML = prefix + (cur.length ? busListHtml(cur, c) : '') + (online() ? `<p class="note">${esc(t('loading'))}</p>` : (cur.length ? '' : busListHtml([], c)));
  const l = await cityBusRoutes(c); if (S.mode !== 'bus' || S.from && S.to && !prefix) return;
  out.innerHTML = prefix + busListHtml(l, c);
}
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
  S.lastRoute = r;
  out.innerHTML = html + `<button class="btn primary navgo" id="navGo">${svg('nav')} ${esc(nw().go)}</button>` + stepsHtml(r);
  $('#navGo').onclick = () => navStart();
}

/* ---------- Jonli navigator: GPS bo'yicha ergashish, ovozli ko'rsatmalar, yo'ldan chiqsa qayta hisoblash ---------- */
const NAVW = {
  uz: { left: 'chapga buriling', right: "o'ngga buriling", 'slight left': 'biroz chapga oling', 'slight right': "biroz o'ngga oling", 'sharp left': 'keskin chapga buriling', 'sharp right': "keskin o'ngga buriling", straight: "to'g'riga yuring", uturn: 'orqaga qayriling', round: "aylanma yo'lga kiring", arrive: 'Manzilga yetib keldingiz', in: d => `${d} metrdan keyin`, now: 'Hozir', onto: n => `, ${n} bo'ylab`, start: "Yo'lga chiqdik", reroute: "Yo'l qayta hisoblanmoqda", stop: "To'xtatish", go: 'Boshlash', left2: 'qoldi', gps: 'GPS kutilmoqda…' },
  ru: { left: 'поверните налево', right: 'поверните направо', 'slight left': 'держитесь левее', 'slight right': 'держитесь правее', 'sharp left': 'резко налево', 'sharp right': 'резко направо', straight: 'двигайтесь прямо', uturn: 'развернитесь', round: 'въезжайте на круговое движение', arrive: 'Вы прибыли', in: d => `Через ${d} метров`, now: 'Сейчас', onto: n => `, на ${n}`, start: 'Поехали', reroute: 'Перестраиваю маршрут', stop: 'Стоп', go: 'Начать', left2: 'осталось', gps: 'Ожидание GPS…' },
  en: { left: 'turn left', right: 'turn right', 'slight left': 'keep left', 'slight right': 'keep right', 'sharp left': 'turn sharp left', 'sharp right': 'turn sharp right', straight: 'continue straight', uturn: 'make a U-turn', round: 'enter the roundabout', arrive: 'You have arrived', in: d => `In ${d} meters`, now: 'Now', onto: n => ` onto ${n}`, start: "Let's go", reroute: 'Rerouting', stop: 'Stop', go: 'Start', left2: 'left', gps: 'Waiting for GPS…' },
};
const nw = () => NAVW[S.lang] || NAVW.en;
let NAV = null;
const navSteps = r => r.legs[0].steps.filter(x => x.distance > 0 || x.maneuver.type === 'arrive');
function navPhrase(st, d) {
  const w = nw(), m = st.maneuver; if (m.type === 'arrive') return w.arrive;
  const a = /roundabout|rotary/.test(m.type) ? w.round : (w[m.modifier] || w.straight);
  const lead = d > 35 ? w.in(Math.round(d / 50) * 50 || 50) + ' ' + a : w.now + ', ' + a;
  return lead.charAt(0).toUpperCase() + lead.slice(1) + (st.name ? w.onto(st.name) : '');
}
function navUi() {
  let bar = $('#navBar'); if (!bar) { bar = document.createElement('div'); bar.id = 'navBar'; bar.className = 'navbar'; $('#map').parentElement.appendChild(bar); }
  return bar;
}
function navStart() {
  const r = S.lastRoute; if (!r || !navigator.geolocation) { toast(t('error')); return; }
  navStop(true);
  NAV = { r, steps: navSteps(r), i: 1, said: {}, off: 0, lastRe: 0, mode: S.mode === 'foot' ? 'foot' : 'car' };
  document.body.classList.add('navon'); document.documentElement.style.setProperty('--sheetH', '0px'); setTimeout(() => map.invalidateSize(), 250);
  navUi().innerHTML = `<div class="nvi">${svg('nav')}</div><div class="nvt"><b>${esc(nw().gps)}</b><small></small></div><button class="nvx" id="navX">${esc(nw().stop)}</button>`;
  $('#navX').onclick = () => navStop();
  try { navigator.wakeLock && navigator.wakeLock.request('screen').then(l => NAV && (NAV.lock = l)).catch(() => {}); } catch {}
  speak(nw().start, S.lang);
  NAV.watch = navigator.geolocation.watchPosition(navTick, () => toast(t('error')), { enableHighAccuracy: true, maximumAge: 2000, timeout: 15000 });
}
function navStop(silent) {
  if (!NAV) return; navigator.geolocation.clearWatch(NAV.watch); try { NAV.lock && NAV.lock.release(); } catch {}
  NAV = null; document.body.classList.remove('navon'); const bar = $('#navBar'); if (bar) bar.remove();
  document.documentElement.style.removeProperty('--sheetH'); setTimeout(() => map && map.invalidateSize(), 250);
  if (!silent && window.speechSynthesis) speechSynthesis.cancel();
}
async function navTick(pos) {
  if (!NAV) return;
  const p = [pos.coords.latitude, pos.coords.longitude], N = NAV;
  S.me = { lat: p[0], lon: p[1], label: t('myLocation') }; drawMe();
  map.setView(p, Math.max(map.getZoom(), N.mode === 'foot' ? 17 : 16), { animate: true });
  // manzilga yetdikmi
  if (appr(p, [S.to.lat, S.to.lon]) < (N.mode === 'foot' ? 20 : 35)) { speak(nw().arrive, S.lang); toast('🏁 ' + nw().arrive); navStop(true); return; }
  // yo'ldan chiqish
  const g = N.r.geometry.coordinates; let md = 1e9; for (let k = 0; k < g.length; k += 1) { const d = appr(p, [g[k][1], g[k][0]]); if (d < md) md = d; }
  if (md > (N.mode === 'foot' ? 40 : 70)) N.off++; else N.off = 0;
  if (N.off >= 2 && Date.now() - N.lastRe > 15000 && online()) {
    N.lastRe = Date.now(); N.off = 0; speak(nw().reroute, S.lang);
    const r = await osrm(N.mode, { lat: p[0], lon: p[1] }, S.to);
    if (r && NAV === N) { N.r = r; N.steps = navSteps(r); N.i = 1; N.said = {}; S.lastRoute = r; routeLayer.clearLayers(); endMarkers();
      L.geoJSON(r.geometry, { style: { color: N.mode === 'foot' ? '#1a9ad6' : '#1f6f66', weight: 7, opacity: .92 } }).addTo(routeLayer); }
    return;
  }
  // keyingi manyovr
  let st = N.steps[N.i]; if (!st) return;
  let dm = appr(p, [st.maneuver.location[1], st.maneuver.location[0]]);
  if (dm < (N.mode === 'foot' ? 12 : 22) && N.i < N.steps.length - 1) { N.i++; st = N.steps[N.i]; dm = appr(p, [st.maneuver.location[1], st.maneuver.location[0]]); }
  const far = N.mode === 'foot' ? 120 : 450, near = N.mode === 'foot' ? 35 : 110, key = N.i;
  if (!N.said[key + 'a'] && dm < far && dm > near * 1.6) { N.said[key + 'a'] = 1; speak(navPhrase(st, dm), S.lang); }
  if (!N.said[key + 'b'] && dm <= near) { N.said[key + 'b'] = 1; speak(navPhrase(st, 0), S.lang); }
  const rest = N.steps.slice(N.i + 1).reduce((a, x) => a + x.distance, 0) + dm;
  const spd = N.mode === 'foot' ? 1.35 : (N.r.distance / Math.max(N.r.duration, 1));
  const ty = st.maneuver.type, e = ty === 'arrive' ? '🏁' : /roundabout|rotary/.test(ty) ? '🔃' : ARW(st.maneuver.modifier);
  navUi().querySelector('.nvi').textContent = e;
  navUi().querySelector('.nvt').innerHTML = `<b>${fmtD(dm)} · ${esc(navPhrase(st, 0).replace(/^[^,]+,\s*/, ''))}</b><small>${fmtD(rest)} · ${fmtT(rest / spd)} ${esc(nw().left2)}</small>`;
}

/* ---------- Aqlli avtobus navigatsiyasi: to'g'ri + bitta o'tishli, yo'l haqi, real vaqt ---------- */
const appr = (a, b) => { const k = Math.cos(a[0] * Math.PI / 180); return Math.hypot((b[0] - a[0]) * 111320, (b[1] - a[1]) * 111320 * k); };
async function busRoute(out) {
  if (!online()) { showCityBuses(out); return; }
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
  if (!list.length) { showCityBuses(out, `<p class="empty">🚌 ${esc(t('busNone'))}</p><div class="acts">${realtime}</div>`); return; }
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
      <small class="kick"><i class="fl fl-uz"></i> Haydovchi uchun · Для водителя</small>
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
    (online() ? L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', { maxZoom: 19 }) : Off.makeLayer()).addTo(trMini);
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
setTimeout(prefetchCity, 5000);  // fon: asosiy joylarni oldindan yuklash
if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
// 3D moduli (map3d.js) uchun ko'prik
window.UZ = { get map() { return map; }, get S() { return S; }, get D() { return D; }, LS, toast, svg, FILEPATH, openSite, $ };
})();
