/* Birga — klient ilovasi (v2) */
'use strict';
try { Object.assign(I18N.uz, { install_app: 'Ilovani o‘rnatish', call_failed: 'Qo‘ng‘iroqni boshlab bo‘lmadi. Qayta urinib ko‘ring' }); Object.assign(I18N.ru, { install_app: 'Установить приложение', call_failed: 'Не удалось начать звонок. Попробуйте ещё раз' }); Object.assign(I18N.en, { install_app: 'Install the app', call_failed: 'Could not start the call. Please try again' }); } catch {}
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const icon = (id, cls = '') => `<svg class="${cls}"><use href="#i-${id}"/></svg>`;
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch {} },
  del: (k) => { try { localStorage.removeItem(k); } catch {} },
};
const PN = window.libphonenumber;
document.addEventListener('error', (e) => { const el = e.target; if (el?.tagName === 'IMG' && el.dataset?.fb && !el.dataset.fbd) { el.dataset.fbd = '1'; el.src = el.dataset.fb; el.classList.add('still'); } }, true);
const Rec = { active: false }; // ovoz/video yozish holati
const isTouch = () => matchMedia('(pointer:coarse)').matches;

// Boshqa odamga o'zim qo'ygan ism (faqat menga ko'rinadi). S.users'ga yozilganda avtomatik qo'llanadi.
const ALIAS = new Map();
class AliasMap extends Map {
  set(id, u) {
    if (u && typeof u === 'object') {
      u = { ...u };
      if ('contactName' in u) { if (u.contactName) ALIAS.set(id, u.contactName); else ALIAS.delete(id); }
      const al = ALIAS.get(id);
      if (al) { if (u.name !== al) u.realName = u.name; else u.realName ||= al; u.name = al; }
      else if (u.realName) { u.name = u.realName; delete u.realName; }
    }
    return super.set(id, u);
  }
}

const S = {
  token: store.get('birga_token'),
  me: null,
  chats: new Map(), msgs: new Map(), users: new AliasMap(),
  current: null, replyTo: null, typing: new Map(),
  config: {}, socket: null,
};

/* ---------- yordamchilar ---------- */
function toast(text, ms = 2600) {
  const el = $('#toast'); el.textContent = text; el.classList.remove('hidden');
  clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.add('hidden'), ms);
}
async function api(path, opts = {}) {
  const headers = {};
  if (S.token) headers.Authorization = 'Bearer ' + S.token;
  let body = opts.body;
  if (body && !(body instanceof FormData)) { headers['Content-Type'] = 'application/json'; body = JSON.stringify({ lang: LANG, ...body }); }
  let r;
  try { r = await fetch(path, { method: opts.method || (body ? 'POST' : 'GET'), headers, body, credentials: 'same-origin' }); }
  catch { throw new Error(t('net_err')); }
  // Server uxlab yotganda hosting o'z HTML sahifasini qaytaradi — buni tarmoq xatosi deb hisoblaymiz
  if (!(r.headers.get('content-type') || '').includes('json') && !r.headers.get('x-birga')) throw new Error(t('net_err'));
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && S.token && !opts.noLogout) { toast(t('session_end')); logout(true); throw new Error(t('session_end')); }
  if (!r.ok) { const e = new Error(j.error || t('err')); e.data = j; e.status = r.status; throw e; }
  return j;
}
function uploadFile(file, onProgress, kind = '') {
  return new Promise((res, rej) => {
    const fd = new FormData(); fd.append('file', file, file.name || 'file');
    const x = new XMLHttpRequest();
    x.open('POST', '/api/upload?kind=' + kind); x.setRequestHeader('Authorization', 'Bearer ' + S.token);
    x.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    x.timeout = 180e3 + (file.size || 0) / 30; // server videoni qayta ishlashi ham hisobga olingan // ~30 KB/s dan sekin bo'lsa — qayta urinish
    x.onload = () => {
      if (x.status < 300) { try { return res(JSON.parse(x.responseText)); } catch {} }
      let msg = t('upload_fail'); try { msg = JSON.parse(x.responseText).error || msg; } catch {}
      const e = new Error(msg); e.status = x.status; e.fatal = x.status === 413 || x.status === 415 || x.status === 401; rej(e);
    };
    x.onerror = () => rej(new Error(t('net_err')));
    x.ontimeout = () => rej(new Error(t('net_err')));
    x.send(fd);
  });
}
const GRADS = [['#00A8D6', '#1F6BFF'], ['#1F6BFF', '#8A2BE2'], ['#8A2BE2', '#C04BD8'], ['#F59E0B', '#EF6B4A'], ['#22C3D6', '#3B82F6'], ['#10B981', '#27B8A0'], ['#EC6B9A', '#7D58C6']];
function avatar(u, cls = '') {
  if (!u) return `<div class="av ${cls}"></div>`;
  if (u.self) return `<div class="av ${cls}" style="background:var(--grad)">${icon('bookmark')}</div>`;
  const on = u.online && u.id !== S.me?.id ? ' online' : '';
  if (u.avatar) return `<div class="av ${cls}${on}" style="background-image:url('${esc(u.avatar)}')"></div>`;
  const g = GRADS[(u.id || 0) % GRADS.length];
  const ini = (u.name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  return `<div class="av ${cls}${on}" style="background:linear-gradient(135deg,${g[0]},${g[1]})">${esc(ini)}</div>`;
}
const pad = (n) => String(n).padStart(2, '0');
const fmtDur = (s) => { s = Math.max(0, Math.round(s || 0)); return `${Math.floor(s / 60)}:${pad(s % 60)}`; };
const fmtTime = (ts) => { const d = new Date(ts); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
function fmtDay(ts) {
  const d = new Date(ts), n = new Date();
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(n) - day(d)) / 864e5);
  if (diff === 0) return t('today');
  if (diff === 1) return t('yesterday');
  return I18N[LANG].fmt_day(d.getDate(), t('months')[d.getMonth()], d.getFullYear() !== n.getFullYear() ? d.getFullYear() : '');
}
function fmtListTime(ts) {
  if (!ts) return '';
  const d = new Date(ts), n = new Date();
  if (d.toDateString() === n.toDateString()) return fmtTime(ts);
  if (n - d < 6 * 864e5) return t('days')[d.getDay()];
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}`;
}
function lastSeen(u) {
  if (!u) return '';
  if (u.online) return t('online');
  if (!u.last_seen) return t('seen_recently');
  const m = Math.floor((Date.now() - u.last_seen) / 60000);
  if (m < 1) return t('seen_now');
  if (m < 60) return t('seen_min', { n: m });
  if (new Date(u.last_seen).toDateString() === new Date().toDateString()) return t('seen_today', { t: fmtTime(u.last_seen) });
  return t('seen_date', { d: fmtDay(u.last_seen), t: fmtTime(u.last_seen) });
}
function fmtPhone(p) {
  if (!p) return '';
  try { return PN.parsePhoneNumberFromString(p)?.formatInternational() || p; } catch { return p; }
}
const fmtSize = (b) => (!b ? '0 KB' : b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB');
function linkify(s) { return esc(s).replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>'); }
function preview(m) {
  if (!m) return '';
  if (m.deleted) return t('deleted');
  const tag = (x) => `<span class="tag">${x}</span>`;
  switch (m.type) {
    case 'image': return tag(t('t_photo')) + (m.text ? ', ' + esc(m.text) : '');
    case 'video': return tag(t('t_video')) + (m.text ? ', ' + esc(m.text) : '');
    case 'voice': return tag(t('t_voice')) + ' ' + fmtDur(m.duration);
    case 'round': return tag(t('t_round')) + ' ' + fmtDur(m.duration);
    case 'file': return tag(t('t_file')) + ' ' + esc(m.meta?.name || '');
    case 'call': return tag(m.meta?.video ? t('t_vcall') : t('t_call'));
    case 'sticker': return (m.meta?.e || '') + ' ' + tag(t('t_sticker'));
    case 'gif': return tag('GIF');
    case 'service': return `<i>${esc(serviceText(m))}</i>`;
    default: return esc(m.text);
  }
}
const stripTags = (h) => h.replace(/<[^>]+>/g, '');

/* ---------- mavzu va til ---------- */
const THEMES = ['auto', 'light', 'dark'];
function applyTheme(th) {
  if (th === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = th;
  $('#theme-label').textContent = t('theme_' + th);
  store.set('birga_theme', th);
}
function renderLangSwitch() {
  $('#lang-switch').innerHTML = `<button type="button" data-lpick class="on">🌐 ${esc(LANG_NAMES[LANG] || LANG)} ▾</button>`;
}
function langPicker() {
  modal(`<h3>${t('language')} <button class="icon-btn" data-close>${icon('close')}</button></h3><input class="field lang-q" id="lang-q" placeholder="🔎" autocomplete="off"><div class="lang-opts">${LANG_LIST.map(([l, n]) => `<button data-l="${l}" class="${l === LANG ? 'on' : ''}" dir="auto">${esc(n)}<span>${l.toUpperCase()}</span></button>`).join('')}</div>`);
  $('.lang-opts').onclick = (e) => { const x = e.target.closest('[data-l]'); if (x) { closeModal(); changeLang(x.dataset.l); } };
  $('#lang-q').oninput = (e) => { const q = e.target.value.trim().toLowerCase(); $$('.lang-opts [data-l]').forEach((b) => (b.style.display = !q || b.textContent.toLowerCase().includes(q) ? '' : 'none')); };
}
$('#lang-switch').onclick = (e) => { if (e.target.closest('[data-lpick]')) langPicker(); };
function changeLang(l) {
  const prev = LANG;
  if (l !== prev && (!LANG_BUILTIN.includes(l) || !LANG_BUILTIN.includes(prev) || LANG_RTL.includes(l) !== LANG_RTL.includes(prev))) { // yangi til to'liq qo'llanishi uchun sahifa qayta yuklanadi
    if (!setLang(l) && LANG !== l) return toast(t('net_err'));
    const go = () => setTimeout(() => location.reload(), 300); // oyna yopilishi (history.back) tugagach
    if (S.me && S.token) api('/api/profile/lang', { body: { lang: l } }).catch(() => {}).finally(go); else go();
    return;
  }
  setLang(l); renderLangSwitch(); applyTheme(store.get('birga_theme') || 'auto');
  updateResend();
  if (S.me && S.token) { api('/api/profile/lang', { body: { lang: l } }).catch(() => {}); renderSettings(); renderChatList(); renderHeader(); Stories.render(); if (S.current) renderMessages(); if (TAB === 'profile') setTab('profile'); }
}
applyI18n(); renderLangSwitch(); applyTheme(store.get('birga_theme') || 'auto');

/* ======================= YORDAMCHI: davlat ======================= */
const flag = (cc) => String.fromCodePoint(...[...cc].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65));
function countryName(cc) {
  for (const l of [LANG, 'en']) { try { const n = new Intl.DisplayNames([l], { type: 'region' }).of(cc); if (n && n !== cc) return n; } catch {} }
  return cc;
}
const auth = { email: store.get('birga_email') || '', timer: null, wait: 0 };

/* ======================= KIRISH: EMAIL + KOD ======================= */
function showStep(name) {
  $$('.step').forEach((s) => s.classList.add('hidden'));
  $('#step-' + name).classList.remove('hidden');
  setTimeout(() => { if (!$('#step-' + name).contains(document.activeElement) && !isTouch()) ({ email: $('#email'), code: $('#code-boxes input'), profile: $('#reg-name') }[name])?.focus(); }, 60);
}
$$('[data-back]').forEach((b) => (b.onclick = () => showStep(b.dataset.back)));
$('#email').value = auth.email;
const EMAIL_OK = /^[^\s@]{1,64}@[^\s@]{1,190}\.[a-z]{2,}$/i;
// tez-tez uchraydigan xatolarni tuzatish: gmail.co, gmial.com ...
function fixEmail(e) {
  e = e.trim().toLowerCase().replace(/\s+/g, '');
  return e.replace(/@(gmial|gmal|gmaill|gnail|gamil)\.(com|co)$/, '@gmail.com').replace(/@gmail\.(co|cm|con|om)$/, '@gmail.com').replace(/@(mail|yandex|inbox|bk|list)\.(r|ry|ruu)$/, '@$1.ru');
}
$('#email').addEventListener('input', () => $('.email-field').classList.remove('bad'));
async function sendCode(isResend) {
  const email = isResend ? auth.email : fixEmail($('#email').value);
  if (!EMAIL_OK.test(email)) { $('.email-field').classList.add('bad'); toast(t('enter_email')); return; }
  $('#email').value = email;
  const btn = $('#btn-send-code'); btn.disabled = true; btn.classList.add('loading');
  try {
    const r = await api('/api/auth/email/send', { body: { email } });
    auth.email = r.email; store.set('birga_email', r.email);
    $('#code-target').textContent = r.email; triedCodes.clear();
    boxes.forEach((i) => (i.value = '')); $('#code-err').textContent = '';
    if (r.devCode) { $('#dev-code').innerHTML = `${esc(t('dev_code_email'))} <b>${r.devCode}</b>`; $('#dev-code').classList.remove('hidden'); }
    else $('#dev-code').classList.add('hidden');
    $('#mail-open').classList.toggle('hidden', !!r.devCode || !mailLink(r.email));
    showStep('code'); startResendTimer(r.timeout || 60);
    if (isResend) toast(t('code_resent'));
  } catch (e) {
    if (e.data?.wait) { auth.email = e.data.email || email; $('#code-target').textContent = auth.email; showStep('code'); startResendTimer(e.data.wait); }
    else if (e.status === 429) { // limit: foydalanuvchi boshqa email bilan darrov davom eta olsin
      const hint = { uz: 'Boshqa email bilan kirib ko‘ring', ru: 'Попробуйте войти с другим email', en: 'Try another email address' }[LANG] || 'Try another email address';
      toast(`${e.message} — ${hint}`, 5000);
      showStep('email'); const em = $('#email'); if (em) { em.select?.(); em.focus?.(); }
    } else toast(e.status ? e.message : (e.message || t('err')), 3500);
  } finally { btn.disabled = false; btn.classList.remove('loading'); }
}
// pochta ilovasini ochish havolasi
function mailLink(e) {
  const d = (e.split('@')[1] || '').toLowerCase();
  return { 'gmail.com': 'https://mail.google.com/mail/u/0/#search/Birga', 'googlemail.com': 'https://mail.google.com/', 'mail.ru': 'https://e.mail.ru/inbox/', 'bk.ru': 'https://e.mail.ru/inbox/', 'list.ru': 'https://e.mail.ru/inbox/', 'inbox.ru': 'https://e.mail.ru/inbox/',
    'yandex.ru': 'https://mail.yandex.ru/', 'ya.ru': 'https://mail.yandex.ru/', 'yandex.com': 'https://mail.yandex.com/', 'outlook.com': 'https://outlook.live.com/mail/', 'hotmail.com': 'https://outlook.live.com/mail/', 'live.com': 'https://outlook.live.com/mail/',
    'icloud.com': 'https://www.icloud.com/mail/', 'yahoo.com': 'https://mail.yahoo.com/' }[d];
}
$('#mail-open').onclick = () => { const u = mailLink(auth.email); if (u) window.open(u, '_blank', 'noopener'); };
$('#step-email').onsubmit = (e) => { e.preventDefault(); sendCode(); };
$('#btn-resend').onclick = () => sendCode(true);
function updateResend() {
  const b = $('#btn-resend');
  if (auth.wait > 0) { b.disabled = true; b.textContent = t('resend_in', { t: fmtDur(auth.wait) }); }
  else { b.disabled = false; b.textContent = t('resend'); }
}
function startResendTimer(sec) {
  clearInterval(auth.timer); auth.wait = sec; updateResend();
  auth.timer = setInterval(() => { auth.wait--; updateResend(); if (auth.wait <= 0) clearInterval(auth.timer); }, 1000);
}

const boxes = $$('#code-boxes input');
function fillCode(v) { v.split('').slice(0, 5).forEach((c, k) => boxes[k] && (boxes[k].value = c)); if (v.length >= 5) verifyCode(v.slice(0, 5)); else boxes[v.length]?.focus(); }
boxes.forEach((inp, i) => {
  inp.addEventListener('input', () => {
    const v = inp.value.replace(/\D/g, '');
    if (v.length > 1) return fillCode(v);
    inp.value = v; if (v && boxes[i + 1]) boxes[i + 1].focus();
    const code = boxes.map((b) => b.value).join('');
    if (code.length === 5) verifyCode(code);
  });
  inp.addEventListener('keydown', (e) => { if (e.key === 'Backspace' && !inp.value && boxes[i - 1]) boxes[i - 1].focus(); });
  inp.addEventListener('paste', (e) => { e.preventDefault(); fillCode((e.clipboardData.getData('text') || '').replace(/\D/g, '')); });
});
// Pochtadan nusxalangan kodni avtomatik qo'yish (sahifaga qaytganda)
document.addEventListener('visibilitychange', async () => {
  if (document.hidden || $('#step-code').classList.contains('hidden') || boxes.some((b) => b.value)) return;
  try { const txt = await navigator.clipboard.readText(); const m = (txt || '').match(/\b\d{5}\b/); if (m && !triedCodes.has(m[0])) fillCode(m[0]); } catch {}
});
let verifying = false;
// Bir xil kod ikki marta yuborilmaydi: aks holda eski/noto'g'ri kod buferdan qayta-qayta tekshirilib, urinishlar tugab "429" chiqardi
const triedCodes = new Set();
async function verifyCode(code) {
  if (verifying) return;
  if (triedCodes.has(code)) { $('#code-err').textContent = t('err'); boxes.forEach((b) => (b.value = '')); boxes[0].focus(); return; }
  verifying = true; triedCodes.add(code);
  $('#code-err').textContent = '';
  try {
    const r = await api('/api/auth/email/verify', { body: { email: auth.email, code } });
    clearInterval(auth.timer);
    if (r.need2fa) { ask2fa(r); return; }
    loginDone(r);
  } catch (e) {
    $('#code-err').textContent = e.message;
    if (e.status === 429) { clearInterval(auth.timer); auth.wait = 0; updateResend(); } // urinishlar tugadi — darrov yangi kod so'rash mumkin
    const cb = $('#code-boxes'); cb.classList.remove('shake'); void cb.offsetWidth; cb.classList.add('shake');
    boxes.forEach((b) => (b.value = '')); boxes[0].focus();
  } finally { verifying = false; }
}

function loginDone(r) {
  S.token = r.token; store.set('birga_token', r.token); S.me = r.user;
  navigator.storage?.persist?.().catch(() => {});
  if (r.isNew || !r.user.name) showStep('profile'); else startApp();
}
// xavfsizlik kodi qo'yilgan akkaunt: email kodidan keyin shu kod so'raladi
function ask2fa(r) {
  auth.ticket = r.ticket;
  $('#tf-pass').value = ''; $('#tf-err').textContent = '';
  $('#tf-hint').textContent = r.hint ? t('tf_hint_is', { h: r.hint }) : ''; $('#tf-hint').classList.toggle('hidden', !r.hint);
  showStep('2fa'); setTimeout(() => $('#tf-pass').focus(), 80);
}
$('#step-2fa').onsubmit = async (e) => {
  e.preventDefault();
  const btn = $('#tf-go'); if (btn.disabled) return;
  btn.disabled = true; btn.classList.add('loading'); $('#tf-err').textContent = '';
  try { loginDone(await api('/api/auth/2fa', { body: { ticket: auth.ticket, password: $('#tf-pass').value } })); }
  catch (er) {
    if (er.data?.expired) { showStep('email'); toast(er.message, 3500); return; }
    $('#tf-err').textContent = er.message; $('#tf-pass').select();
  } finally { btn.disabled = false; btn.classList.remove('loading'); }
};

let regAvatarFile = null;
$('#reg-avatar').onchange = (e) => {
  regAvatarFile = e.target.files[0];
  if (regAvatarFile) { const p = $('#reg-avatar-preview'); p.style.backgroundImage = `url(${URL.createObjectURL(regAvatarFile)})`; p.innerHTML = ''; }
};
$('#step-profile').onsubmit = async (e) => {
  e.preventDefault(); $('#reg-err').textContent = '';
  try {
    S.me = await api('/api/profile', { body: { name: $('#reg-name').value, username: $('#reg-username').value } });
    if (regAvatarFile) { const fd = new FormData(); fd.append('file', await compressImage(regAvatarFile, 800)); S.me = await api('/api/profile/avatar', { body: fd }); }
    startApp();
  } catch (err) { $('#reg-err').textContent = err.message; }
};

async function logout(silent) {
  if (!silent && !confirm(t('confirm_logout'))) return;
  try { const reg = await navigator.serviceWorker?.getRegistration(); const sub = await reg?.pushManager?.getSubscription(); if (sub) { await api('/api/push/unsubscribe', { body: { endpoint: sub.endpoint } }).catch(() => {}); await sub.unsubscribe(); } } catch {}
  await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' }).catch(() => {});
  store.del('birga_token'); S.token = null; S.socket?.disconnect(); location.href = '/';
}

/* ======================= ILOVA ======================= */
async function boot() {
  $('#boot').classList.remove('hidden');
  try { S.config = await api('/api/config'); } catch {}
  Updater.init(document.querySelector('meta[name="app-version"]')?.content || S.config?.v);
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
  const jq = new URLSearchParams(location.search).get('join'); if (jq) store.set('birga_join', jq); // ro'yxatdan keyin qo'shiladi
  // Sessiya: localStorage'dagi token yoki (u o'chib ketgan bo'lsa) serverdagi doimiy cookie
  for (let i = 0; ; i++) {
    try {
      const me = await api('/api/me', { noLogout: true });
      if (me.token) { S.token = me.token; store.set('birga_token', me.token); }
      S.me = me; break;
    } catch (e) {
      if (e.status === 401) { S.token = null; store.del('birga_token'); $('#auth').classList.remove('hidden'); $('#boot').classList.add('hidden'); showStep('email'); return; }
      // tarmoq yoki server uyg'onmoqda — profil saqlanadi, qayta urinamiz
      $('#boot').classList.remove('hidden'); $('#boot-msg').textContent = t(i > 2 ? 'boot_slow' : 'connecting');
      await new Promise((r) => setTimeout(r, Math.min(8000, 1500 * (i + 1))));
    }
  }
  $('#boot').classList.add('hidden');
  if (!S.config?.v) { try { S.config = await api('/api/config'); } catch {} }
  Updater.seen(S.config?.v);
  navigator.storage?.persist?.().catch(() => {});
  if (!S.me.name) { $('#auth').classList.remove('hidden'); showStep('profile'); return; }
  if (S.me.lang && S.me.lang !== LANG && !store.get('birga_lang')) changeLang(S.me.lang);
  startApp();
}

async function startApp() {
  await Media.init();
  $('#auth').classList.add('hidden'); $('#app').classList.remove('hidden');
  S.users.set(S.me.id, S.me);
  renderNavMe(); setTab('chats');
  await loadChats().catch(() => {});
  Stories.load();
  connectSocket();
  Media.syncPending();
  setupPush(false);
  const qs = new URLSearchParams(location.search);
  const want = qs.get('chat');
  if (want && S.chats.has(+want)) openChat(+want);
  const join = qs.get('join') || store.get('birga_join');
  if (join) { store.del('birga_join'); joinPreview(join); }
  if (location.search) history.replaceState(null, '', '/');
  // eski (raqam bilan kirgan) profillar: emailni bog'lash taklifi — keyin shu email bilan kiradi
  if (!S.me.email && !sessionStorage.getItem('birga_ask_email')) { try { sessionStorage.setItem('birga_ask_email', '1'); } catch {} setTimeout(() => bindEmailModal(true), 1200); }
}

async function loadChats() {
  const list = await api('/api/chats');
  list.forEach(upsertChat); renderChatList();
}
function upsertChat(c) {
  if (c.peer) { c.peer.self = c.self; S.users.set(c.peer.id, { ...S.users.get(c.peer.id), ...c.peer }); }
  S.chats.set(c.id, c);
}

function loadScript(src) { return new Promise((res, rej) => { const el = document.createElement('script'); el.src = src; el.onload = res; el.onerror = rej; document.head.appendChild(el); }); }
async function connectSocket() {
  // sahifa server uxlab yotganda ochilgan bo'lsa socket.io skripti yuklanmagan bo'ladi — qayta yuklaymiz
  for (let i = 0; typeof io === 'undefined'; i++) { try { await loadScript('/socket.io/socket.io.js?r=' + i); } catch { await new Promise((r) => setTimeout(r, 3000)); } }
  const s = io({ auth: { token: S.token }, transports: ['websocket', 'polling'] });
  S.socket = s;
  s.on('app:version', ({ v }) => Updater.seen(v));
  s.on('connect', () => {
    $('#conn-bar').classList.add('hidden'); if (S.current) loadMessages(S.current); loadChats().catch(() => {});
    if (Call.active) setTimeout(() => Call.iceRestart(), 500);
    setTimeout(() => { Outbox.restore().catch(() => {}); retryT = 0; retryFailed(); loadAliases(); installBanner(); }, 600);
  });
  s.on('disconnect', (reason) => { $('#conn-bar').classList.remove('hidden'); if (reason === 'io server disconnect') setTimeout(() => s.connect(), 800); }); // server uzgan (masalan akkaunt bloklangan) — qayta tekshiradi
  s.on('connect_error', (e) => { if (e.message === 'unauthorized') logout(true); $('#conn-bar').classList.remove('hidden'); });

  s.on('message:new', ({ message, chat }) => {
    Media.track([message]);
    upsertChat(chat); addMessage(message); renderChatList();
    if (message.sender_id !== S.me.id) {
      S.typing.delete(message.chat_id);
      if (!S.users.has(message.sender_id)) ensureUser(message.sender_id);
      if (S.current === message.chat_id && !document.hidden) markRead(); else notify(chat, message);
    }
  });
  s.on('message:deleted', ({ id, chatId }) => removeMessage(id, chatId));
  s.on('chat:read', ({ chatId, messageId }) => {
    const c = S.chats.get(chatId); if (!c) return;
    c.peerReadId = Math.max(c.peerReadId || 0, messageId);
    renderChatList(); if (S.current === chatId) $$('.msg.out').forEach(updateTicks);
  });
  s.on('message:reactions', onReactions);
  s.on('user:update', (u) => {
    S.users.set(u.id, { ...S.users.get(u.id), ...u });
    S.chats.forEach((c) => { if (c.peer?.id === u.id) c.peer = { ...c.peer, ...u, self: c.self }; });
    if (u.id === S.me.id) { S.me = { ...S.me, ...u }; renderNavMe(); }
    renderChatList(); renderHeader();
  });
  s.on('story:new', () => Stories.load());
  s.on('story:view', ({ storyId }) => {
    const mine = Stories.groups.find((g) => g.user.id === S.me.id);
    const st = mine?.stories.find((x) => x.id === storyId); if (st) st.views = (st.views || 0) + 1;
    if (!$('#story-viewer').classList.contains('hidden') && Stories.list?.[Stories.gi]?.stories[Stories.si]?.id === storyId) {
      const b = $('#sv-foot [data-sv="viewers"]'); if (b) b.innerHTML = `${icon('eye')}${t('views_n', { n: st?.views || 0 })}`;
    }
  });
  s.on('message:edited', ({ message }) => {
    const arr = S.msgs.get(message.chat_id); const i = arr?.findIndex((x) => x.id === message.id);
    if (i >= 0) arr[i] = { ...arr[i], ...message };
    const c = S.chats.get(message.chat_id); if (c?.last?.id === message.id) c.last = message;
    if (S.current === message.chat_id) renderMessages(); renderChatList();
  });
  s.on('chat:update', (c) => { upsertChat({ ...S.chats.get(c.id), ...c }); renderChatList(); if (S.current === c.id) renderHeader(); });
  s.on('chat:removed', ({ chatId }) => { S.chats.delete(chatId); S.msgs.delete(chatId); if (S.current === chatId) { S.current = null; closeChat(); ['#chat-head', '#messages', '#composer', '#channel-bar'].forEach((x) => $(x).classList.add('hidden')); $('#chat-empty').classList.remove('hidden'); } renderChatList(); });
  s.on('typing', ({ chatId, kind, userId }) => {
    S.typing.set(chatId, { kind, userId, until: Date.now() + 4000 });
    renderChatList(); renderHeader();
    setTimeout(() => { renderChatList(); renderHeader(); }, 4100);
  });
  Call.bind(s);
}

/* ---------- bildirishnomalar ---------- */
// Brauzer ovozni faqat foydalanuvchi bir marta bosgandan keyin ruxsat beradi — qo'ng'iroq ohangi eshitilishi uchun
document.addEventListener('pointerdown', function unlockAudio() { try { ctx(); } catch {} document.removeEventListener('pointerdown', unlockAudio); }, { once: true });
let audioCtx;
function ctx() { audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)(); if (audioCtx.state === 'suspended') audioCtx.resume(); return audioCtx; }
function beep(freqs = [880, 1320], dur = 0.09, vol = 0.07) {
  try {
    const a = ctx(); let tt = a.currentTime;
    freqs.forEach((f) => { const o = a.createOscillator(), g = a.createGain(); o.frequency.value = f;
      g.gain.setValueAtTime(vol, tt); g.gain.exponentialRampToValueAtTime(0.0001, tt + dur); o.connect(g).connect(a.destination); o.start(tt); o.stop(tt + dur); tt += dur; });
  } catch {}
}
function notify(chat, m) {
  if (chat.muted) return;
  beep();
  if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
    try {
      const n = new Notification(chatTitle(chat), { body: (chat.type === 'group' ? (S.users.get(m.sender_id)?.name || '') + ': ' : '') + stripTags(preview(m)), icon: chatAv(chat) || '/icons/icon-192.png', badge: '/icons/badge-96.png', tag: 'chat' + chat.id });
      n.onclick = () => { window.focus(); openChat(chat.id); n.close(); };
    } catch {}
  }
}
function b64ToU8(b) { const p = '='.repeat((4 - (b.length % 4)) % 4); const r = atob((b + p).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from([...r].map((c) => c.charCodeAt(0))); }
async function setupPush(ask) {
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window) || !S.config.pushKey) return;
  let perm = Notification.permission;
  if (perm === 'default' && !ask) { if (!store.get('birga_notif_dismiss')) $('#notif-bar').classList.remove('hidden'); return; }
  if (perm === 'default') perm = await Notification.requestPermission();
  $('#notif-bar').classList.add('hidden');
  if (perm !== 'granted') return;
  try {
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToU8(S.config.pushKey) });
    await api('/api/push/subscribe', { body: sub.toJSON() });
    if (ask) toast(t('notif_on'));
  } catch (e) { console.warn('push', e); }
}
$('#notif-enable').onclick = () => setupPush(true);
$('#notif-close').onclick = () => { $('#notif-bar').classList.add('hidden'); store.set('birga_notif_dismiss', '1'); };
navigator.serviceWorker?.addEventListener('message', (e) => { if (e.data?.openChat && S.chats.has(+e.data.openChat)) openChat(+e.data.openChat); });

/* ======================= PASTKI MENYU (TABLAR) ======================= */
let TAB = 'chats';
function setTab(name) {
  TAB = name;
  $$('#bottom-nav [data-tab]').forEach((b) => b.classList.toggle('on', b.dataset.tab === name));
  ['chats', 'reels', 'contacts', 'settings', 'profile'].forEach((n) => $('#pane-' + n).classList.toggle('hidden', n !== name));
  if (name === 'reels') Reels.open(); else Reels.pause?.();
  if (name === 'contacts') loadContacts();
  if (name === 'settings') renderSettings();
  if (name === 'profile') renderProfile($('#my-profile'), S.me, { self: true });
}
$('#bottom-nav').onclick = (e) => { const b = e.target.closest('[data-tab]'); if (b) setTab(b.dataset.tab); };
function renderNavMe() { $('#nav-me').innerHTML = avatar({ ...S.me, online: false }); }

/* ---------- Sozlamalar ---------- */
function notifState() { return 'Notification' in window && Notification.permission === 'granted' ? t('state_on') : t('state_off'); }
function renderSettings() {
  $('#set-me').innerHTML = `${avatar({ ...S.me, online: false })}<div><b>${esc(S.me.name)}</b><small>${esc(S.me.email || fmtPhone(S.me.phone))}${S.me.username ? ' · @' + esc(S.me.username) : ''}</small></div>`;
  $('#set-lang').textContent = LANG_NAMES[LANG];
  $('#set-notif').textContent = notifState();
  $('#set-email').textContent = S.me.email || t('email_not_set');
  Media.usage().then((u) => { const el = $('#set-storage'); if (el) el.textContent = fmtSize(u.size || 0) + (Media.dir ? ' · ' + (Media.dirOk ? '📁 ' + Media.dir.name : t('folder_paused')) : ''); });
  applyTheme(store.get('birga_theme') || 'auto');
}
$('#set-me').onclick = () => setTab('profile');
$$('[data-set]').forEach((b) => (b.onclick = async () => {
  const a = b.dataset.set;
  if (a === 'theme') { const cur = store.get('birga_theme') || 'auto'; applyTheme(THEMES[(THEMES.indexOf(cur) + 1) % 3]); }
  if (a === 'logout') logout();
  if (a === 'email') bindEmailModal();
  if (a === 'storage') storageModal();
  if (a === 'saved') { setTab('chats'); startChatWith(S.me.id); }
  if (a === 'invite') invite();
  if (a === 'notif') { await setupPush(true); renderSettings(); }
  if (a === 'lang') langPicker();
}));
async function invite() {
  const url = location.origin;
  const text = t('invite_text') + url;
  try { if (navigator.share) { await navigator.share({ title: 'Birga', text, url }); return; } } catch { return; }
  try { await navigator.clipboard.writeText(text); toast(t('link_copied')); } catch { toast(url, 5000); }
}
$('#btn-invite').onclick = invite;

/* ---------- Kontaktlar ---------- */
function personHTML(u) {
  const st = u.online ? `<small class="on">${t('online')}</small>` : `<small>${u.username ? '@' + esc(u.username) : esc(lastSeen(u))}</small>`;
  return `<div class="person" data-uid="${u.id}">${avatar(u)}<div style="min-width:0"><b>${esc(u.name)}</b>${st}</div></div>`;
}
async function loadContacts() {
  const list = await api('/api/contacts').catch(() => []);
  list.forEach((u) => S.users.set(u.id, { ...S.users.get(u.id), ...u }));
  list.sort((a, b) => (b.online - a.online) || a.name.localeCompare(b.name));
  $('#contact-list').innerHTML = list.length ? `<div class="sub">${t('tab_contacts')} · ${list.length}</div>` + list.map(personHTML).join('') : `<p class="empty-note">${esc(t('no_contacts'))}</p>`;
}
const searchUsers = (q) => api('/api/users/search?q=' + encodeURIComponent(q)).catch(() => []);
let csT;
$('#contact-search').oninput = (e) => {
  clearTimeout(csT);
  const q = e.target.value.trim();
  if (!q) { $('#contact-results').innerHTML = ''; return; }
  csT = setTimeout(async () => {
    const res = await searchUsers(q);
    $('#contact-results').innerHTML = `<div class="sub">${t('global_search')}</div>` + (res.length ? res.map(personHTML).join('') : `<p class="empty-note">${esc(t('no_results'))}</p>`);
  }, 300);
};
$('#pane-contacts').addEventListener('click', (e) => { const p = e.target.closest('.person'); if (p) openProfile(+p.dataset.uid); });

/* ---------- Suhbatlar ro'yxati ---------- */
let FILTER = 'all';
$('#filters').onclick = (e) => { const c = e.target.closest('[data-f]'); if (!c) return; FILTER = c.dataset.f; $$('#filters .chip').forEach((x) => x.classList.toggle('on', x === c)); renderChatList(); };
function typingText(chatId) {
  const ty = S.typing.get(chatId);
  if (!ty || ty.until < Date.now()) return null;
  const txt = t({ text: 'typing', voice: 'rec_voice', round: 'rec_round', file: 'sending_file' }[ty.kind] || 'typing');
  const c = S.chats.get(chatId);
  return c && c.type === 'group' && ty.userId ? `${(S.users.get(ty.userId)?.name || '').split(' ')[0]} ${txt}` : txt;
}
function renderChatList() {
  const q = $('#chat-search').value.trim().toLowerCase().replace(/^@/, '');
  const all = [...S.chats.values()].filter((c) => c.last || c.id === S.current);
  const unreadChats = all.filter((c) => c.unread && c.id !== S.current);
  const totalUnread = all.filter((c) => !c.muted && !c.archived).reduce((n, c) => n + (c.id !== S.current ? c.unread || 0 : 0), 0);
  $('#unread-count').textContent = unreadChats.length || '';
  try { const tot = totalUnread; document.title = tot ? `(${tot > 999 ? '999+' : tot}) Birga` : 'Birga'; if (navigator.setAppBadge) (tot ? navigator.setAppBadge(tot) : navigator.clearAppBadge()).catch(() => {}); window.BirgaNative?.setBadge?.(tot); } catch {}
  $('#nav-badge').textContent = totalUnread > 99 ? '99+' : totalUnread;
  $('#nav-badge').classList.toggle('hidden', !totalUnread);
  const archived = all.filter((c) => c.archived);
  if (S.archView && !archived.length) S.archView = false;
  const list = all
    .filter((c) => q || (S.archView ? c.archived : !c.archived))
    .filter((c) => FILTER !== 'unread' || (c.unread && c.id !== S.current))
    .filter((c) => !q || (chatTitle(c) + ' ' + (c.peer?.username || c.username || '')).toLowerCase().includes(q))
    .sort((a, b) => (q || S.archView ? 0 : (b.pinned || 0) - (a.pinned || 0)) || (b.last?.created_at || 0) - (a.last?.created_at || 0));
  $('#list-empty').classList.toggle('hidden', list.length > 0 || !!q || FILTER !== 'all' || S.archView || archived.length > 0);
  const archUnread = archived.reduce((n, c) => n + (c.id !== S.current ? c.unread || 0 : 0), 0);
  const head = q ? '' : S.archView
    ? `<li class="arch-head" data-arch="0">${icon('back')}<b>${esc(t('archive'))}</b><small>${archived.length}</small></li>`
    : archived.length && FILTER === 'all' ? `<li class="chat-item arch-row" data-arch="1"><div class="av arch-av">${icon('archive')}</div><div class="ci-body"><div class="ci-row"><span class="ci-name">${esc(t('archive'))}</span></div>
        <div class="ci-row"><span class="ci-sub">${esc(archived.slice(0, 4).map(chatTitle).join(', '))}</span>${archUnread ? `<span class="badge muted">${archUnread > 99 ? '99+' : archUnread}</span>` : ''}</div></div></li>` : '';
  $('#chat-list').innerHTML = head + list.map((c) => {
    const tt = typingText(c.id);
    const mine = c.last && c.last.sender_id === S.me.id && !c.self && c.last.type !== 'service' && c.type !== 'channel';
    const ticks = mine ? icon(c.peerReadId >= c.last.id ? 'check2' : 'check') : '';
    const who = c.type === 'group' && c.last && !mine && c.last.type !== 'service' ? `<span class="tag">${esc((c.last.sender_name || S.users.get(c.last.sender_id)?.name || '').split(' ')[0])}:</span> ` : '';
    return `<li class="chat-item${c.id === S.current ? ' active' : ''}" data-id="${c.id}">
      ${chatAvatar(c)}
      <div class="ci-body">
        <div class="ci-row"><span class="ci-name">${c.type !== 'private' ? icon(c.type === 'channel' ? 'megaphone' : 'group', 'type-ic') : ''}${esc(chatTitle(c))}${c.muted ? icon('bell-off', 'mute-ic') : ''}</span><span class="ci-time">${c.pinned && !S.archView ? icon('pin', 'pin-ic') : ''}${ticks}${fmtListTime(c.last?.created_at)}</span></div>
        <div class="ci-row"><span class="ci-sub">${tt ? `<span class="tag">${tt}</span>` : (mine ? `<span class="tag">${t('you')}:</span> ` : who) + preview(c.last)}</span>
        ${c.unread && c.id !== S.current ? `<span class="badge${c.muted ? ' muted' : ''}">${c.unread > 99 ? '99+' : c.unread}</span>` : ''}</div>
      </div></li>`;
  }).join('');
}
$('#chat-list').onclick = (e) => {
  const ar = e.target.closest('[data-arch]'); if (ar) { S.archView = ar.dataset.arch === '1'; renderChatList(); $('#chat-list').scrollTop = 0; return; }
  const li = e.target.closest('.chat-item'); if (li) openChat(+li.dataset.id);
};
$('#chat-list').addEventListener('contextmenu', (e) => {
  const li = e.target.closest('.chat-item'); if (!li) return; e.preventDefault();
  chatMenu(+li.dataset.id, e.clientX, e.clientY);
});
function chatMenu(chatId, x, y) {
  const c = S.chats.get(chatId); if (!c) return;
  const el = $('#ctx');
  el.innerHTML = `${c.self ? '' : `<button data-a="profile">${icon(c.type === 'private' ? 'user' : 'group')}${t(c.type === 'private' ? 'view_profile' : 'info')}</button>`}
    <button data-a="pin">${icon('pin')}${t(c.pinned ? 'unpin_chat' : 'pin_chat')}</button>
    <button data-a="archive">${icon('archive')}${t(c.archived ? 'unarchive' : 'to_archive')}</button>
    <button data-a="mute">${icon(c.muted ? 'bell' : 'bell-off')}${t(c.muted ? 'unmute' : 'mute')}</button>`;
  el.classList.remove('hidden');
  const r = { width: el.offsetWidth, height: el.offsetHeight }; // animatsiya (scale) o'lchamni buzmasligi uchun
  el.style.left = Math.max(8, Math.min(x, innerWidth - r.width - 8)) + 'px';
  el.style.top = Math.max(8, Math.min(y, innerHeight - r.height - 8)) + 'px';
  el.onclick = (ev) => {
    const a = ev.target.closest('[data-a]')?.dataset.a; el.classList.add('hidden');
    if (a === 'profile') { if (c.type === 'private') openProfile(c.peer.id); else openGroupInfo(chatId); }
    if (a === 'mute') setMuted(chatId, !c.muted);
    if (a === 'pin' || a === 'archive') chatFlag(chatId, a, !(a === 'pin' ? c.pinned : c.archived));
  };
}
// mobil: chatni uzoq bosish = menyu
let clT;
$('#chat-list').addEventListener('touchstart', (e) => {
  const li = e.target.closest('.chat-item'); if (!li) return;
  const tc = e.touches[0];
  clT = setTimeout(() => { navigator.vibrate?.(15); chatMenu(+li.dataset.id, tc.clientX, tc.clientY); li.dataset.lp = 1; }, 520);
}, { passive: true });
['touchend', 'touchmove', 'touchcancel'].forEach((ev) => $('#chat-list').addEventListener(ev, () => clearTimeout(clT), { passive: true }));
$('#chat-list').addEventListener('click', (e) => { const li = e.target.closest('.chat-item'); if (li?.dataset.lp) { delete li.dataset.lp; e.stopImmediatePropagation(); } }, true);

async function setMuted(chatId, muted) {
  await api(`/api/chats/${chatId}/mute`, { body: { muted } }).catch(() => {});
  const c = S.chats.get(chatId); if (c) c.muted = muted;
  toast(t(muted ? 'muted_ok' : 'unmuted_ok')); renderChatList();
  if (PP.user && PP.chatId === chatId) renderProfile(PP.el, PP.user, PP.opts);
  if (GI.chatId === chatId && !$('#profile-page').classList.contains('hidden')) openGroupInfo(chatId, true);
}

// Qidiruv: o'z chatlaringiz + global qidiruv (username, ism, raqam)
let gsT;
$('#chat-search').oninput = () => {
  renderChatList();
  clearTimeout(gsT);
  const q = $('#chat-search').value.trim();
  if (!q) { $('#global-box').classList.add('hidden'); return; }
  gsT = setTimeout(async () => {
    const [res, chats] = await Promise.all([searchUsers(q).then((r) => r.filter((u) => u.id !== S.me.id)), api('/api/chats/search?q=' + encodeURIComponent(q)).catch(() => [])]);
    res.forEach((u) => S.users.set(u.id, { ...S.users.get(u.id), ...u }));
    const chatHTML = chats.map((c) => `<div class="person" data-join="${esc(c.username)}">${chatAvatar(c)}<div style="min-width:0"><b>${icon(c.type === 'channel' ? 'megaphone' : 'group', 'type-ic')}${esc(c.title)}</b><small>@${esc(c.username)} · ${t('n_members', { n: c.members })}</small></div></div>`).join('');
    $('#global-results').innerHTML = res.length || chats.length ? chatHTML + res.map(personHTML).join('') : `<p class="empty-note">${esc(t('no_results'))}</p>`;
    $('#global-box').classList.remove('hidden');
  }, 300);
};
$('#global-results').onclick = (e) => { const j = e.target.closest('[data-join]'); if (j) { joinPreview(j.dataset.join); return; } const p = e.target.closest('.person'); if (p) { $('#chat-search').value = ''; $('#global-box').classList.add('hidden'); startChatWith(+p.dataset.uid); } };

/* ---------- modal ---------- */
function modal(html) { $('#modal-card').innerHTML = html; $('#modal').classList.remove('hidden'); }
function closeModal() { $('#modal').classList.add('hidden'); }
$('#modal').onclick = (e) => { if (e.target.id === 'modal' || e.target.closest('[data-close]')) closeModal(); };

function newChatModal() {
  modal(`<h3>${t('new_chat')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="search"><svg><use href="#i-search"/></svg><input id="ns-q" placeholder="${esc(t('search_users'))}" autocapitalize="off"></div>
    <div class="sub">${t('results')}</div><div id="ns-res"><div class="result" data-uid="${S.me.id}">${avatar({ self: true }, 'sm')}<div><b>${t('saved')}</b><small>${t('saved_hint')}</small></div></div></div>`);
  const inp = $('#ns-q'); if (!isTouch()) inp.focus();
  let tm;
  inp.oninput = () => { clearTimeout(tm); tm = setTimeout(async () => {
    const q = inp.value.trim(); if (!q) return;
    const res = await searchUsers(q);
    $('#ns-res').innerHTML = res.length ? res.map((u) => `<div class="result" data-uid="${u.id}">${avatar(u, 'sm')}<div><b>${esc(u.name)}</b><small>${u.username ? '@' + esc(u.username) : esc(lastSeen(u))}</small></div></div>`).join('')
      : `<p class="muted" style="text-align:center">${esc(t('not_found_user'))}</p>`;
  }, 300); };
  $('#ns-res').onclick = (e) => { const r = e.target.closest('.result'); if (r) { closeModal(); startChatWith(+r.dataset.uid); } };
}
$('#btn-new').onclick = () => createMenu();
$('#btn-new-top').onclick = () => createMenu();
async function startChatWith(uid) {
  try { const c = await api('/api/chats', { body: { userId: uid } }); upsertChat(c); setTab('chats'); renderChatList(); closeProfilePage(); openChat(c.id); return c; }
  catch (e) { toast(e.message); }
}

/* ======================= PROFIL SAHIFASI ======================= */
const PP = { user: null, chatId: null, el: null, opts: null, tab: 'posts' };
async function openProfile(uid) {
  const u = S.users.get(uid) || { id: uid };
  $('#profile-page').classList.remove('hidden');
  pushOverlay('profile');
  await renderProfile($('#profile-inner'), u, { self: uid === S.me.id });
}
function closeProfilePage() { if (!$('#profile-page').classList.contains('hidden')) { $('#profile-page').classList.add('hidden'); popOverlay('profile'); } PP.user = null; }
$('#profile-page').onclick = (e) => { if (e.target.id === 'profile-page') closeProfilePage(); };

async function renderProfile(el, user, opts = {}) {
  const self = !!opts.self;
  PP.el = el; PP.opts = opts;
  let u = self ? S.me : user;
  if (!self) { try { u = await api('/api/users/' + user.id); S.users.set(u.id, { ...S.users.get(u.id), ...u }); } catch {} }
  PP.user = u; PP.chatId = self ? null : u.chatId || Call.chatIdFor(u.id); GI.chatId = null;
  const chat = PP.chatId && S.chats.get(PP.chatId);
  const g = GRADS[(u.id || 0) % GRADS.length];
  const ini = (u.name || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  const cover = u.avatar ? `style="background-image:url('${esc(u.avatar)}')"` : `style="background:linear-gradient(135deg,${g[0]},${g[1]})"`;
  const status = self ? t('online_now') : lastSeen(u);
  const actions = self
    ? `<button data-pa="edit">${icon('pen')}${t('edit_profile')}</button><button data-pa="story">${icon('plus')}${t('add_story')}</button><button data-pa="saved">${icon('bookmark')}${t('saved')}</button><button data-pa="photo">${icon('camera')}${t('photo_short')}</button>`
    : `<button data-pa="msg">${icon('chats')}${t('message')}</button><button data-pa="mute">${icon(chat?.muted ? 'bell-off' : 'bell')}${t(chat?.muted ? 'unmute' : 'mute')}</button><button data-pa="call">${icon('phone')}${t('call')}</button><button data-pa="video">${icon('video')}${t('video')}</button>`;
  const rows = [];
  if (self) { if (u.email) rows.push(`<div class="info-row"><small>Email</small>${esc(u.email)}</div>`); if (u.phone) rows.push(`<div class="info-row"><small>${t('phone')}</small>${esc(fmtPhone(u.phone))}</div>`); }
  if (u.username) rows.push(`<div class="info-row"><small>Username</small>@${esc(u.username)}</div>`);
  if (u.bio) rows.push(`<div class="info-row"><small>${t('bio')}</small>${esc(u.bio)}</div>`);
  if (u.country) rows.push(`<div class="info-row"><small>${t('country')}</small>${flag(u.country)} ${esc(countryName(u.country))}</div>`);
  const tabs = self ? ['posts', 'reels'] : ['posts', 'reels', 'media', 'voice', 'files', 'links'];
  if (!tabs.includes(PP.tab)) PP.tab = 'posts';
  el.innerHTML = `<div class="pp-cover" ${cover}>
      ${u.avatar ? '' : `<div class="ini">${esc(ini)}</div>`}
      <div class="pp-top">${self ? '<span></span>' : `<button class="icon-btn" data-pa="back">${icon('back')}</button>`}<span class="pp-tr"><button class="icon-btn pp-qr" data-pa="qr" title="QR">${PQR_IC}</button><button class="icon-btn pp-sh" data-pa="share" title="${esc(t('pq_share'))}">${PSH_IC}</button></span><input type="file" accept="image/*" id="pp-photo" hidden></div>
      <h1 class="pp-name">${esc(u.name || '')}</h1>
      <p class="pp-status${!self && u.online ? ' on' : ''}">${esc(status)}</p>
      <div class="pp-actions">${actions}</div>
    </div>
    <div class="pp-edit hidden" id="pp-edit"></div>
    <div class="pp-card">${rows.join('')}</div>
    <div class="pp-tabs">${tabs.map((k) => `<button data-pt="${k}" class="${k === PP.tab ? 'on' : ''}">${t('tab_' + k)}</button>`).join('')}</div>
    <div id="pp-content"></div>`;
  el.querySelector('.pp-top [data-pa="back"]')?.addEventListener('click', closeProfilePage);
  el.querySelector('.pp-tr').onclick = (e) => { const a = e.target.closest('[data-pa]')?.dataset.pa; if (a) { e.stopPropagation(); ProfShare[a](u); } };
  el.querySelector('.pp-actions').onclick = (e) => { const a = e.target.closest('[data-pa]')?.dataset.pa; if (a) profileAction(a, u); };
  el.querySelector('.pp-tabs').onclick = (e) => { const b = e.target.closest('[data-pt]'); if (!b) return; PP.tab = b.dataset.pt; el.querySelectorAll('.pp-tabs button').forEach((x) => x.classList.toggle('on', x === b)); loadProfileTab(u); };
  el.querySelector('#pp-photo').onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append('file', await compressImage(f, 1000));
    try { S.me = await api('/api/profile/avatar', { body: fd }); renderNavMe(); renderProfile(el, S.me, opts); } catch (er) { toast(er.message); }
  };
  loadProfileTab(u);
}
function profileAction(a, u) {
  if (a === 'msg') startChatWith(u.id);
  if (a === 'call') Call.start(u, false);
  if (a === 'video') Call.start(u, true);
  if (a === 'mute') { if (PP.chatId) setMuted(PP.chatId, !S.chats.get(PP.chatId)?.muted); else startChatWith(u.id); }
  if (a === 'story') pickStory();
  if (a === 'saved') startChatWith(S.me.id);
  if (a === 'photo') PP.el.querySelector('#pp-photo').click();
  if (a === 'edit') {
    const box = PP.el.querySelector('#pp-edit');
    box.classList.toggle('hidden');
    box.innerHTML = `<input class="field" id="pf-name" value="${esc(u.name)}" placeholder="${esc(t('name'))}">
      <div class="field-wrap"><span>@</span><input class="field" id="pf-user" value="${esc(u.username || '')}" placeholder="username" autocapitalize="off"></div>
      <input class="field" id="pf-bio" value="${esc(u.bio || '')}" placeholder="${esc(t('about'))}" maxlength="140">
      <p class="err" id="pf-err"></p><button class="btn-primary" id="pf-save">${t('save')}</button>`;
    box.querySelector('#pf-save').onclick = async () => {
      try { S.me = await api('/api/profile', { body: { name: box.querySelector('#pf-name').value, username: box.querySelector('#pf-user').value, bio: box.querySelector('#pf-bio').value } });
        toast(t('saved_ok')); renderNavMe(); renderProfile(PP.el, S.me, PP.opts); }
      catch (e) { box.querySelector('#pf-err').textContent = e.message; }
    };
  }
}
const ago = (ts) => { const m = Math.floor((Date.now() - ts) / 60000); return m < 1 ? t('just_now') : m < 60 ? t('min_ago', { n: m }) : m < 1440 ? t('hours_ago', { n: Math.floor(m / 60) }) : fmtDay(ts); };
async function loadProfileTab(u) {
  const box = PP.el.querySelector('#pp-content'); if (!box) return;
  const empty = `<p class="empty-note">${t('empty_tab')}</p>`;
  const tab = PP.tab;
  if (tab === 'posts') {
    const posts = await api(`/api/users/${u.id}/posts`).catch(() => []);
    if (PP.tab !== tab) return;
    PP.posts = posts;
    const addTile = u.id === S.me.id ? `<div class="cell add-tile" data-addpost="1">${icon('plus')}<b>${t('add_story')}</b></div>` : '';
    box.innerHTML = posts.length || addTile ? `<div class="pp-grid">${addTile}${posts.map((p, i) => `<div class="cell" data-post="${i}">${p.mime.startsWith('video') ? `<video src="${esc(p.file)}#t=0.1" muted playsinline preload="metadata"></video><span>${icon('play')}${fmtDur(p.duration)}</span>` : `<img src="${esc(p.file)}" loading="lazy" alt="">`}</div>`).join('')}</div>` : empty;
    box.onclick = (e) => { if (e.target.closest('[data-addpost]')) return pickStory(); const c = e.target.closest('[data-post]'); if (c) Stories.open([{ user: u, stories: PP.posts }], 0, +c.dataset.post, { posts: true }); };
    return;
  }
  if (!PP.chatId) { box.innerHTML = empty; return; }
  const items = await api(`/api/chats/${PP.chatId}/shared?kind=${tab}`).catch(() => []);
  if (PP.tab !== tab) return;
  if (!items.length) { box.innerHTML = empty; return; }
  if (tab === 'media') {
    box.innerHTML = `<div class="pp-grid sq">${items.map((m) => `<div class="cell${m.type === 'round' ? ' round' : ''}" data-src="${esc(mediaSrc(m))}" data-kind="${m.type === 'image' ? 'image' : 'video'}">${m.type === 'image' ? `<img src="${esc(m.file)}" loading="lazy" alt="">` : `<video src="${esc(mediaSrc(m))}#t=0.1" muted playsinline preload="metadata"></video><span>${icon(m.type === 'round' ? 'round' : 'play')}${fmtDur(m.duration)}</span>`}</div>`).join('')}</div>`;
    box.onclick = (e) => { const c = e.target.closest('[data-src]'); if (!c) return; openViewer(c.dataset.kind, c.dataset.src); };
  } else if (tab === 'voice') {
    box.innerHTML = `<div class="pp-list">${items.map((m) => `<div class="item" data-audio="${esc(mediaSrc(m))}"><button class="vplay">${icon('play')}</button><div><b>${esc(m.sender_id === S.me.id ? t('you') : u.name)}</b><small>${fmtDur(m.duration)} · ${fmtDay(m.created_at)} ${fmtTime(m.created_at)}</small></div></div>`).join('')}</div>`;
    let cur = null;
    box.onclick = (e) => {
      const it = e.target.closest('[data-audio]'); if (!it) return;
      if (cur?.it === it) { if (cur.a.paused) { cur.a.play(); it.querySelector('.vplay').innerHTML = icon('pause'); } else { cur.a.pause(); it.querySelector('.vplay').innerHTML = icon('play'); } return; }
      if (cur) { cur.a.pause(); cur.it.querySelector('.vplay').innerHTML = icon('play'); }
      const a = new Audio(it.dataset.audio); cur = { a, it }; a.play().catch(() => toast(t('play_fail'))); it.querySelector('.vplay').innerHTML = icon('pause');
      a.onended = () => { it.querySelector('.vplay').innerHTML = icon('play'); cur = null; };
    };
  } else if (tab === 'files') {
    box.innerHTML = `<div class="pp-list">${items.map((m) => `<a class="item" href="${esc(m.file)}" target="_blank" download="${esc(m.meta?.name || 'file')}"><span class="fi">${icon('file')}</span><div><b>${esc(m.meta?.name || t('t_file'))}</b><small>${fmtSize(m.size || 0)} · ${fmtDay(m.created_at)}</small></div></a>`).join('')}</div>`;
  } else if (tab === 'links') {
    const links = [];
    items.forEach((m) => (m.text.match(/https?:\/\/[^\s<]+/g) || []).forEach((l) => links.push({ l, m })));
    box.innerHTML = `<div class="pp-list">${links.map(({ l, m }) => `<a class="item" href="${esc(l)}" target="_blank" rel="noopener"><span class="fi">${icon('link')}</span><div><b>${esc(l.replace(/^https?:\/\//, ''))}</b><small>${fmtDay(m.created_at)}</small></div></a>`).join('')}</div>`;
  }
}

/* ---------- orqaga tugmasi (Android) bilan oynalarni yopish ---------- */
// Har bir ochilgan oyna tarixga bitta qadam qo'shadi: "orqaga" faqat oxirgi oynani yopadi (ilovadan chiqib ketmaydi).
const overlays = [];
const OV_CLOSE = {}; // nom -> yopish funksiyasi (orqaga bosilganda)
let pendingBack = 0; const pushQ = [];
function pushOverlay(name) { overlays.push(name); if (pendingBack) pushQ.push(name); else history.pushState({ ov: name }, ''); }
function popOverlay(name) {
  const i = overlays.lastIndexOf(name); if (i < 0) return;
  overlays.splice(i, 1);
  const q = pushQ.lastIndexOf(name); if (q >= 0) { pushQ.splice(q, 1); return; }
  if (history.state?.ov) { pendingBack++; history.back(); }
}
window.addEventListener('popstate', () => {
  if (pendingBack) { pendingBack--; if (!pendingBack) while (pushQ.length) history.pushState({ ov: pushQ.shift() }, ''); return; }
  const top = overlays.pop();
  if (!top) return;
  if (top === 'profile') { $('#profile-page').classList.add('hidden'); PP.user = null; return; }
  if (top === 'story') { Stories.close(true); return; }
  if (top === 'map') { MapView.close(true); return; }
  if (top === 'chat') { closeChatRaw(); return; }
  if (top.startsWith('tab:')) { setTab.raw?.(top.slice(4)); return; }
  OV_CLOSE[top]?.();
});

/* ======================= HIKOYALAR ======================= */
const Stories = {
  groups: [],
  async load() {
    this.groups = await api('/api/stories').catch(() => []);
    this.render();
  },
  render() {
    const mine = this.groups.find((g) => g.user.id === S.me.id);
    const others = this.groups.filter((g) => g.user.id !== S.me.id);
    const me = `<button class="st" data-me="1"><span class="ring${mine ? (mine.stories.length ? ' new' : '') : ''}">${avatar({ ...S.me, online: false })}<span class="plus" data-add="1">${icon('plus')}</span></span><span class="nm">${t('my_story')}</span></button>`;
    $('#stories').innerHTML = me + others.map((g) => `<button class="st" data-uid="${g.user.id}"><span class="ring${g.allSeen ? '' : ' new'}">${avatar({ ...g.user, online: false })}</span><span class="nm">${esc((g.user.name || '').split(' ')[0])}</span></button>`).join('');
  },
  open(groups, gi = 0, si = null, opts = {}) {
    this.list = groups; this.gi = gi; this.opts = opts;
    const g = groups[gi];
    this.si = si ?? Math.max(0, g.stories.findIndex((s) => !s.seen));
    if (this.si < 0 || this.si >= g.stories.length) this.si = 0;
    $('#story-viewer').classList.remove('hidden');
    pushOverlay('story');
    this.show();
  },
  show() {
    clearTimeout(this.timer); cancelAnimationFrame(this.raf);
    const g = this.list[this.gi], s = g.stories[this.si];
    const own = g.user.id === S.me.id;
    $('#sv-bars').innerHTML = g.stories.map((_, i) => `<i><b style="width:${i < this.si ? 100 : 0}%"></b></i>`).join('');
    $('#sv-user').innerHTML = `${avatar({ ...g.user, online: false })}<div><b>${esc(own ? t('my_story') : g.user.name)}</b><small>${ago(s.created_at)}</small></div>`;
    $('#sv-caption').textContent = s.caption || '';
    const isVid = s.mime.startsWith('video');
    $('#sv-media').innerHTML = isVid ? `<video src="${esc(s.file)}" playsinline autoplay></video>` : `<img src="${esc(s.file)}" alt="">`;
    $('#sv-foot').innerHTML = own
      ? (this.opts.posts ? `<span class="grow"></span>` : `<button class="sv-btn" data-sv="viewers">${icon('eye')}${t('views_n', { n: s.views || 0 })}</button><span class="grow"></span>`) + `<button class="sv-btn" data-sv="delete">${icon('trash')}${t('delete_story')}</button>`
      : `<input id="sv-reply" placeholder="${esc(t('reply_story'))}"><button class="send-btn" data-sv="reply" data-mode="send">${icon('send', 'ic-send')}</button>`;
    if (!own && !s.seen && !this.opts.posts) { s.seen = true; api(`/api/stories/${s.id}/view`, { method: 'POST' }).catch(() => {}); }
    this.paused = false; this.elapsed = 0;
    const bar = $('#sv-bars').children[this.si]?.firstChild;
    const run = (dur) => {
      let last = performance.now();
      const step = (now) => {
        if (!this.paused) this.elapsed += now - last;
        last = now;
        if (bar) bar.style.width = Math.min(100, (this.elapsed / dur) * 100) + '%';
        if (this.elapsed >= dur) return this.next();
        this.raf = requestAnimationFrame(step);
      };
      this.raf = requestAnimationFrame(step);
    };
    if (isVid) {
      const v = $('#sv-media video');
      v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
      v.onloadedmetadata = () => run(Math.min(60, isFinite(v.duration) ? v.duration : s.duration || 15) * 1000);
      v.onerror = () => run(5000);
    } else run(5000);
  },
  pause(p) { this.paused = p; const v = $('#sv-media video'); if (v) p ? v.pause() : v.play().catch(() => {}); },
  next() { const g = this.list[this.gi]; if (this.si < g.stories.length - 1) { this.si++; this.show(); } else if (this.gi < this.list.length - 1) { this.gi++; this.si = Math.max(0, this.list[this.gi].stories.findIndex((s) => !s.seen)); this.show(); } else this.close(); },
  prev() { if (this.si > 0) { this.si--; this.show(); } else if (this.gi > 0) { this.gi--; this.si = 0; this.show(); } else { this.elapsed = 0; this.show(); } },
  close(fromPop) {
    clearTimeout(this.timer); cancelAnimationFrame(this.raf);
    $('#sv-media').innerHTML = ''; $('#story-viewer').classList.add('hidden');
    if (!fromPop) popOverlay('story');
    this.render();
  },
};
$('#stories').onclick = (e) => {
  const st = e.target.closest('.st'); if (!st) return;
  if (st.dataset.me) {
    const mine = Stories.groups.find((g) => g.user.id === S.me.id);
    if (e.target.closest('[data-add]') || !mine) return pickStory();
    return Stories.open([mine], 0, 0);
  }
  const others = Stories.groups.filter((g) => g.user.id !== S.me.id);
  Stories.open(others, others.findIndex((g) => g.user.id === +st.dataset.uid));
};
// bosish: chap — oldingi, o'ng — keyingi; bosib turish — pauza
(() => {
  const stage = $('#sv-stage'); let downT = 0, lp = false, pt;
  stage.addEventListener('pointerdown', (e) => {
    if (e.target.closest('#sv-foot, #sv-close')) return;
    downT = Date.now(); lp = false; pt = setTimeout(() => { lp = true; Stories.pause(true); }, 220);
  });
  stage.addEventListener('pointerup', (e) => {
    if (e.target.closest('#sv-foot, #sv-close')) return;
    clearTimeout(pt);
    if (lp) { Stories.pause(false); return; }
    const r = stage.getBoundingClientRect();
    if (e.clientX - r.left < r.width / 3) Stories.prev(); else Stories.next();
  });
  $('#sv-close').onclick = () => Stories.close();
  $('#sv-foot').addEventListener('focusin', () => Stories.pause(true));
  $('#sv-foot').addEventListener('focusout', () => Stories.pause(false));
  $('#sv-foot').onclick = async (e) => {
    const a = e.target.closest('[data-sv]')?.dataset.sv; if (!a) return;
    const g = Stories.list[Stories.gi], s = g.stories[Stories.si];
    if (a === 'reply') {
      const txt = $('#sv-reply').value.trim(); if (!txt) return;
      $('#sv-reply').value = '';
      const c = await api('/api/chats', { body: { userId: g.user.id } }).catch(() => null);
      if (c) { upsertChat(c); if (!S.msgs.has(c.id)) S.msgs.set(c.id, []); await emitSend({ chatId: c.id, type: 'text', text: t('story_reply_prefix') + txt }).catch(() => {}); toast(t('sent_ok')); }
      Stories.pause(false);
    }
    if (a === 'viewers') {
      Stories.pause(true);
      const list = await api(`/api/stories/${s.id}/viewers`).catch(() => []);
      modal(`<h3>${t('viewers')} <button class="icon-btn" data-close>${icon('close')}</button></h3>${list.length ? list.map((u) => `<div class="person">${avatar(u)}<div><b>${esc(u.name)}</b><small>${ago(u.viewed_at)}</small></div></div>`).join('') : `<p class="empty-note">${t('no_viewers')}</p>`}`);
    }
    if (a === 'delete' && confirm(t('confirm_delete_story'))) {
      await api(`/api/stories/${s.id}`, { method: 'DELETE' }).catch(() => {});
      toast(t('story_deleted'));
      g.stories.splice(Stories.si, 1);
      if (PP.posts) PP.posts = PP.posts.filter((p) => p.id !== s.id);
      Stories.close(); Stories.load(); if (PP.user) loadProfileTab(PP.user);
    }
  };
})();
// Yangi hikoya: rasm yoki video tanlash → izoh → joylash
function pickStory() {
  const inp = document.createElement('input'); inp.type = 'file'; inp.accept = 'image/*,video/*';
  inp.onchange = () => { const f = inp.files[0]; if (f) storyComposer(f); };
  inp.click();
}
async function storyComposer(file) {
  const max = S.config.maxUploadMb || 50;
  if (file.size > max * 1048576) return toast(t('too_big', { n: max }), 3500);
  const isVid = file.type.startsWith('video');
  const url = URL.createObjectURL(file);
  modal(`<h3>${t('add_story')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    ${isVid ? `<video class="story-prev" src="${url}" controls playsinline></video>` : `<img class="story-prev" src="${url}" alt="">`}
    <input class="field" id="sc-cap" placeholder="${esc(t('story_caption'))}" maxlength="300">
    <label class="check"><input type="checkbox" id="sc-pin" checked> ${t('keep_profile')}</label>
    <div class="progress hidden" id="sc-prog"><b></b></div>
    <button class="btn-primary" id="sc-go">${t('publish')}</button>`);
  $('#sc-go').onclick = async () => {
    const btn = $('#sc-go'); btn.disabled = true; btn.textContent = t('uploading');
    $('#sc-prog').classList.remove('hidden');
    try {
      const f = isVid ? file : await compressImage(file, 1600);
      const dur = isVid ? await videoDuration(file) : null;
      const up = await uploadFile(f, (p) => ($('#sc-prog b').style.width = Math.round(p * 100) + '%'), isVid ? 'video' : '');
      await api('/api/stories', { body: { file: up.url, mime: up.mime || f.type, caption: $('#sc-cap').value, duration: up.duration || dur, pinned: $('#sc-pin').checked } });
      closeModal(); toast(t('story_posted')); Stories.load();
      if (PP.user?.id === S.me.id) loadProfileTab(S.me);
    } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = t('publish'); }
  };
}

/* ======================= SUHBAT ======================= */
function currentPeer() { const c = S.chats.get(S.current); return c && c.peer && (S.users.get(c.peer.id) || c.peer); }

async function openChat(id) {
  const first = S.current !== id;
  S.current = id; S.replyTo = null; S.editing = null; $('#reply-bar').classList.add('hidden');
  ['#chat-head', '#messages', '#composer'].forEach((s) => $(s).classList.remove('hidden'));
  $('#chat-empty').classList.add('hidden');
  const c = S.chats.get(id);
  const callable = c?.type === 'private' && !c.self;
  $('#btn-audio-call').classList.toggle('hidden', !callable);
  $('#btn-video-call').classList.toggle('hidden', !callable);
  const readOnly = c?.type === 'channel' && !['owner', 'admin'].includes(c.role);
  $('#composer').classList.toggle('hidden', readOnly); $('#channel-bar').classList.toggle('hidden', !readOnly);
  if (readOnly) renderChannelBar(c);
  closePanel();
  if (c && c.type === 'group') api(`/api/chats/${id}/info`).then((info) => { info.memberList.forEach((u) => S.users.set(u.id, { ...S.users.get(u.id), ...u })); if (S.current === id) renderMessages(); }).catch(() => {});
  if (matchMedia('(max-width:760px)').matches && !$('#app').classList.contains('show-chat') && !overlays.includes('chat')) pushOverlay('chat');
  $('#app').classList.add('show-chat');
  renderHeader(); renderChatList();
  if (first) $('#messages').innerHTML = '';
  await loadMessages(id);
  if (!isTouch()) $('#text').focus();
}
function closeChatRaw() { $('#app').classList.remove('show-chat'); }
function closeChat() { closeChatRaw(); popOverlay('chat'); }
$('#btn-back').onclick = () => closeChat();

function renderHeader() {
  const c = S.chats.get(S.current); if (!c) return;
  if (c.type !== 'private') {
    const tt = typingText(c.id);
    const sub = tt || t(c.type === 'channel' ? 'n_subscribers' : 'n_members', { n: c.members || 0 });
    $('#peer-info').innerHTML = `${chatAvatar(c, 'sm')}<div style="min-width:0"><b>${esc(c.title)}</b><span class="${tt ? 'on' : ''}">${esc(sub)}</span></div>`;
    return;
  }
  const p = currentPeer();
  const tt = typingText(c.id);
  const st = c.self ? '' : tt || lastSeen(p);
  $('#peer-info').innerHTML = `${avatar({ ...p, self: c.self }, 'sm')}<div style="min-width:0"><b>${esc(c.self ? t('saved') : p.name)}</b><span class="${tt || p.online ? 'on' : ''}">${esc(st)}</span></div>`;
}
$('#peer-info').onclick = () => { const c = S.chats.get(S.current); if (!c || c.self) return; if (c.type === 'private') openProfile(c.peer.id); else openGroupInfo(c.id); };
$('#btn-audio-call').onclick = () => Call.start(currentPeer(), false);
$('#btn-video-call').onclick = () => Call.start(currentPeer(), true);

async function loadMessages(id) {
  const had = (S.msgs.get(id) || []).some((m) => m.id);
  const list = await api(`/api/chats/${id}/messages`).catch(() => null);
  if (!list || S.current !== id) return;
  const pending = [...S.outbox.values()].filter((m) => m.chat_id === id && !list.some((x) => x.id && x.id === m.id));
  S.msgs.set(id, [...list, ...pending.sort((a, b) => a.created_at - b.created_at)]);
  renderMessages(!had); markRead(); Media.track(list);
}

$('#messages').addEventListener('scroll', async (e) => {
  const el = e.target;
  if (el.scrollTop > 80 || S.loadingOld || S.noMore?.[S.current]) return;
  const arr = S.msgs.get(S.current); const first = arr?.find((m) => m.id); if (!first) return;
  S.loadingOld = true;
  const older = await api(`/api/chats/${S.current}/messages?before=${first.id}`).catch(() => []);
  S.loadingOld = false;
  if (!older.length) { (S.noMore ||= {})[S.current] = true; return; }
  const h = el.scrollHeight;
  S.msgs.set(S.current, [...older, ...arr]); renderMessages();
  el.scrollTop = el.scrollHeight - h;
});

function addMessage(m) {
  const arr = S.msgs.get(m.chat_id); if (!arr || arr.some((x) => x.id === m.id)) return;
  arr.push(m);
  if (S.current === m.chat_id) {
    const el = $('#messages');
    renderMessages(el.scrollHeight - el.scrollTop - el.clientHeight < 160 || m.sender_id === S.me.id);
  }
}
function markRead() {
  const arr = S.msgs.get(S.current); const c = S.chats.get(S.current);
  const last = arr?.filter((m) => m.id).at(-1);
  if (!last || !c) return;
  if (c.unread) { c.unread = 0; renderChatList(); }
  S.socket?.emit('chat:read', { chatId: S.current, messageId: last.id });
}
document.addEventListener('visibilitychange', () => { if (!document.hidden && S.current) markRead(); });

function renderMessages(scrollBottom) {
  const el = $('#messages'); const arr = (S.msgs.get(S.current) || []).filter((m) => !m.deleted);
  const c = S.chats.get(S.current);
  if (roundPlaying && roundPlaying.isConnected) { S.needRender = true; return; } // video xabar tugagach yangilanadi
  S.needRender = false;
  const prevTop = el.scrollTop, wasBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 90;
  let html = '', prevDay = '', prev = null;
  arr.forEach((m, i) => {
    const day = fmtDay(m.created_at);
    if (day !== prevDay) { html += `<div class="day-sep">${day}</div>`; prevDay = day; prev = null; }
    const next = arr[i + 1];
    const tail = !next || next.sender_id !== m.sender_id || fmtDay(next.created_at) !== day;
    html += msgHTML(m, c, tail, !prev || prev.sender_id !== m.sender_id);
    prev = m;
  });
  el.innerHTML = html;
  if (player) {
    const v = [...el.querySelectorAll('.voice')].find((x) => x.dataset.src === player.src);
    if (v) { player.el = v; v.querySelector('.vplay').innerHTML = icon(player.audio.paused ? 'play' : 'pause'); player.audio.ontimeupdate?.(); }
  }
  if (scrollBottom || wasBottom) { el.scrollTop = el.scrollHeight; S.stick = true; } else el.scrollTop = prevTop;
}
function ticksFor(m, c) {
  if (m.sender_id !== S.me.id || c?.self) return '';
  if (m.failed) return `<span class="fail-ic">!</span>`;
  if (m.pending) return `<svg style="width:14px;height:14px"><circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 7v5l3 2" stroke="currentColor" stroke-width="2" fill="none"/></svg>`;
  return c && c.peerReadId >= m.id ? `<span class="read">${icon('check2')}</span>` : icon('check');
}
function updateTicks(el) {
  const m = S.msgs.get(S.current)?.find((x) => x.id === +el.dataset.id);
  const tk = el.querySelector('.tk'); if (m && tk) tk.innerHTML = ticksFor(m, S.chats.get(S.current));
}
function msgHTML(m, c, tail, gap) {
  if (m.type === 'service') return `<div class="svc" data-id="${m.id}">${esc(serviceText(m))}</div>`;
  let inner = msgInner(m, c, tail, gap);
  const rx = m.id && !m.deleted && m.reactions ? reactsHTML(m) : '';
  const fail = m.failed && m.tempId ? `<div class="retry-row"><button data-retry="${m.tempId}">${icon('refresh')}${esc(t('retry_send'))}</button><button data-discard="${m.tempId}">${icon('trash')}</button></div>` : '';
  if (rx || fail) inner = `<div class="msg-fail-wrap${m.sender_id === S.me.id ? ' out' : ''}${gap ? ' gap' : ''}">${inner}${rx}${fail}</div>`;
  const grp = c?.type === 'group' && m.sender_id !== S.me.id;
  if (!grp) return inner;
  const u = S.users.get(m.sender_id) || { id: m.sender_id, name: '?' };
  return `<div class="grp-row${gap ? ' gap' : ''}"><div class="grp-av" data-uid="${u.id}">${tail ? avatar({ ...u, online: false }, 'xs') : ''}</div>${inner}</div>`;
}
const NAME_COLORS = ['#E5484D', '#F59E0B', '#10B981', '#3B82F6', '#8B5CF6', '#EC4899', '#14B8A6', '#6366F1'];
function msgInner(m, c, tail, gap) {
  const out = m.sender_id === S.me.id;
  const cls = `msg ${out ? 'out' : 'in'}${tail ? ' tail' : ''}${gap ? ' gap' : ''}${m.failed ? ' failed' : ''}`;
  const meta = (over) => `<span class="meta${over ? ' over' : ''}">${m.edited ? `<span class="ed">${t('edited')}</span>` : ''}${fmtTime(m.created_at)}<span class="tk">${ticksFor(m, c)}</span></span>`;
  const attrs = `class="${cls}" data-id="${m.id || ''}"${m.tempId && !m.id ? ` data-tmp="${m.tempId}"` : ''}`;
  if (m.deleted) return `<div ${attrs}><div class="bubble"><span class="deleted">${t('deleted')}</span>${meta()}</div></div>`;
  let reply = '';
  // guruhda yuboruvchi ismi va uzatilgan xabar belgisi
  if (c?.type === 'group' && !out && gap) { const nm = S.users.get(m.sender_id)?.name || ''; reply += `<div class="sender" style="color:${NAME_COLORS[m.sender_id % NAME_COLORS.length]}">${esc(nm)}</div>`; }
  if (m.meta?.fwd) reply += `<div class="fwd">${icon('forward')}${t('forwarded_from')} <b>${esc(m.meta.fwd.name || '')}</b></div>`;
  if (m.reply_to) {
    const r = (S.msgs.get(m.chat_id) || []).find((x) => x.id === m.reply_to);
    if (r) reply += `<div class="reply-q" data-goto="${r.id}">${replyThumb(r)}<div><b>${esc(r.sender_id === S.me.id ? t('you') : S.users.get(r.sender_id)?.name || '')}</b><span>${stripTags(preview(r)) || '…'}</span></div></div>`;
  }
  const prog = m.pending && !m.failed && m.progress != null ? `<div class="upload-ov"${m.type === 'round' ? ' style="border-radius:50%"' : ''}>${m.progress >= 1 ? t('processing') : Math.round(m.progress * 100) + '%'}</div>` : '';
  const src = esc(m.localUrl || mediaSrc(m));
  if (m.gone && !m.localUrl && !Media.has(m)) { // serverdan o'chgan, qurilmada yo'q: ↓ bosilsa boshqa qurilmadan qayta yuklanadi
    const dl = `<button class="vplay vdl" data-mr="${m.id}" aria-label="download"><svg viewBox="0 0 24 24" width="24" height="24"><path fill="currentColor" d="M11 4h2v9.2l3.6-3.6 1.4 1.4-6 6-6-6 1.4-1.4 3.6 3.6z"/><path fill="currentColor" d="M5 19h14v2H5z"/></svg></button>`;
    if (m.type === 'voice' || m.type === 'round') { const wf = m.meta?.waveform || Array.from({ length: 40 }, (_, i) => 0.25 + 0.2 * Math.abs(Math.sin(i * 1.7))); return `<div ${attrs}><div class="bubble">${reply}<div class="voice gone-v">${dl}<div class="vbody"><div class="wave">${wf.map((v) => `<i style="height:${Math.max(12, Math.round(v * 100))}%"></i>`).join('')}</div><span class="vdur">${fmtDur(m.duration)}</span></div></div>${meta()}</div></div>`; }
    return `<div ${attrs}><div class="bubble">${reply}<div class="voice gone-v">${dl}<div class="vbody"><b class="gone-n">${esc(m.type === 'file' ? m.meta?.name || t('t_file') : m.type === 'video' ? t('t_video') || '🎬' : t('t_photo') || '🖼')}</b><span class="vdur">${esc(t('mr_btn'))}</span></div></div>${meta()}</div></div>`;
  }
  switch (m.type) {
    case 'image':
      return `<div ${attrs}><div class="bubble media">${reply}<img src="${src}" data-view="image" alt=""${ratioAttr(m, src)}>${prog}
        ${m.text ? `<div class="cap txt">${linkify(m.text)}${meta()}</div>` : meta(true)}</div></div>`;
    case 'video':
      return `<div ${attrs}><div class="bubble media">${reply}<video src="${src}#t=0.1" preload="metadata" playsinline muted data-view="video"${ratioAttr(m, src)}></video>${prog}
        <span class="meta over" style="left:10px;right:auto">${icon('play')}${m.duration ? fmtDur(m.duration) : t('t_video')}</span>
        ${m.text ? `<div class="cap txt">${linkify(m.text)}${meta()}</div>` : meta(true)}</div></div>`;
    case 'voice': {
      const wf = m.meta?.waveform || Array.from({ length: 40 }, () => 0.3);
      return `<div ${attrs}><div class="bubble">${reply}<div class="voice" data-src="${src}" data-dur="${m.duration || 0}">
        <button class="vplay" aria-label="play">${icon('play')}</button>
        <div class="vbody"><div class="wave">${wf.map((v) => `<i style="height:${Math.max(12, Math.round(v * 100))}%"></i>`).join('')}</div>
        <span class="vdur">${m.pending && m.progress >= 1 ? t('processing') : fmtDur(m.duration)}</span><button class="vspeed" type="button">${fmtRate(voiceRate())}</button></div></div>${meta()}</div></div>`;
    }
    case 'round':
      return `<div ${attrs}>${reply ? `<div class="bubble mini">${reply}</div>` : ''}<div class="round-msg" data-dur="${m.duration || 0}">
        <video src="${src}#t=0.1" muted loop playsinline preload="metadata"></video>
        <svg class="rp" viewBox="0 0 100 100"><circle cx="50" cy="50" r="48.5" stroke-dasharray="304.7" stroke-dashoffset="304.7"/></svg>${prog}
        <span class="rmeta">${icon('mic-off')}${fmtDur(m.duration)}</span><span class="rmeta rtime">${fmtTime(m.created_at)}<span class="tk">${ticksFor(m, c)}</span></span></div></div>`;
    case 'file':
      return `<div ${attrs}><div class="bubble">${reply}<a class="filebox" href="${esc(m.file || '#')}" download="${esc(m.meta?.name || 'file')}" target="_blank">
        <div class="fi">${icon('file')}</div><div><b>${esc(m.meta?.name || t('t_file'))}</b><span>${m.pending ? Math.round((m.progress || 0) * 100) + '%' : fmtSize(m.size || 0)}</span></div></a>
        ${m.text ? `<div class="txt">${linkify(m.text)}</div>` : ''}${meta()}</div></div>`;
    case 'call': {
      const st = m.meta?.status; const v = m.meta?.video;
      const label = out ? (v ? t('out_vcall') : t('out_call')) : (v ? t('in_vcall') : t('in_call'));
      const sub = st === 'answered' ? fmtDur(m.duration) : out ? (st === 'rejected' ? t('rejected') : t('no_answer')) : t('missed');
      return `<div ${attrs}><div class="bubble"><div class="callbox"><div class="ci">${icon(v ? 'video' : 'phone')}</div>
        <div><b>${label}</b><span class="${st !== 'answered' && !out ? 'missed' : ''}">${icon('call-in')}${sub}</span></div></div>${meta()}</div></div>`;
    }
    case 'sticker': {
      const cp = m.meta?.cp || emojiCp(m.meta?.e || '');
      return `<div ${attrs}><div class="sticker-wrap">${reply ? `<div class="bubble mini">${reply}</div>` : ''}${stickerImg(m.meta?.e, cp, 'sticker')}<span class="meta stk">${fmtTime(m.created_at)}<span class="tk">${ticksFor(m, c)}</span></span></div></div>`;
    }
    case 'location': return locMsgHTML(m, attrs, reply, meta());
    case 'game': return gameMsgHTML(m, attrs, reply, meta());
    case 'poll': return Polls.html(m, attrs, reply, meta());
    case 'gif':
      return `<div ${attrs}><div class="bubble media">${reply}<video class="gif" src="${esc(m.meta?.gif || '')}" autoplay loop muted playsinline></video>${meta(true)}</div></div>`;
    default: {
      const big = isEmojiOnly(m.text);
      if (big && !reply) return `<div ${attrs}><div class="big-emoji n${big}">${esc(m.text)}<span class="meta stk">${fmtTime(m.created_at)}<span class="tk">${ticksFor(m, c)}</span></span></div></div>`;
      return `<div ${attrs}><div class="bubble">${reply}<span class="txt">${linkify(m.text)}</span>${igCard(m.text)}${meta()}</div></div>`;
    }
  }
}

/* ---------- media ijrosi ---------- */
// AAC/H.264 ni qo'llamaydigan brauzerlar uchun asl (webm) faylga qaytish
const canPlayCache = {};
function mediaSrc(m) {
  if (!m.meta?.alt || !m.mime) return m.file;
  const q = m.mime === 'audio/mp4' ? 'audio/mp4; codecs="mp4a.40.2"' : 'video/mp4; codecs="avc1.42E01E, mp4a.40.2"';
  if (!(q in canPlayCache)) canPlayCache[q] = !!document.createElement(m.mime.startsWith('audio') ? 'audio' : 'video').canPlayType(q);
  return canPlayCache[q] ? m.file : m.meta.alt;
}
let player = null;
function stopPlayer() {
  if (!player) return;
  player.audio.pause();
  if (player.el?.isConnected) { player.el.querySelector('.vplay').innerHTML = icon('play'); player.el.querySelectorAll('.wave i').forEach((i) => i.classList.remove('on')); player.el.querySelector('.vdur').textContent = fmtDur(+player.el.dataset.dur); }
  player = null;
}
let roundPlaying = null;
function stopRound() {
  if (!roundPlaying) return;
  const v = roundPlaying.querySelector('video'); v.muted = true; v.loop = true; delete v.dataset.playing;
  roundPlaying.querySelector('circle').style.strokeDashoffset = 304.7; roundPlaying = null;
  if (S.needRender) renderMessages();
}
$('#messages').addEventListener('click', (e) => {
  const ga = e.target.closest('.grp-av[data-uid]'); if (ga && ga.innerHTML) { openProfile(+ga.dataset.uid); return; }
  const v = e.target.closest('.voice');
  if (v) {
    if (e.target.closest('.wave') && player?.el === v) {
      const r = e.target.closest('.wave').getBoundingClientRect();
      const d = isFinite(player.audio.duration) ? player.audio.duration : +v.dataset.dur;
      player.audio.currentTime = Math.max(0, ((e.clientX - r.left) / r.width) * d); return;
    }
    if (player?.el === v) {
      if (player.audio.paused) { player.audio.play(); v.querySelector('.vplay').innerHTML = icon('pause'); } else { player.audio.pause(); v.querySelector('.vplay').innerHTML = icon('play'); }
      return;
    }
    stopPlayer(); stopRound();
    const a = new Audio(v.dataset.src); player = { audio: a, el: v, src: v.dataset.src }; a.defaultPlaybackRate = a.playbackRate = voiceRate();
    v.querySelector('.vplay').innerHTML = icon('pause');
    a.ontimeupdate = () => {
      const el = player?.el; if (!el) return;
      const bs = [...el.querySelectorAll('.wave i')];
      const d = isFinite(a.duration) ? a.duration : +el.dataset.dur || 1;
      const k = Math.floor((a.currentTime / d) * bs.length);
      bs.forEach((b, i) => b.classList.toggle('on', i <= k));
      el.querySelector('.vdur').textContent = fmtDur(a.currentTime);
    };
    a.onended = () => stopPlayer();
    a.play().catch(() => { toast(t('play_fail')); stopPlayer(); });
    return;
  }
  const r = e.target.closest('.round-msg');
  if (r) {
    const vid = r.querySelector('video');
    if (roundPlaying === r) { if (vid.paused) vid.play(); else vid.pause(); return; }
    stopPlayer(); stopRound(); roundPlaying = r;
    vid.dataset.playing = 1; vid.muted = false; vid.loop = false; vid.currentTime = 0; vid.play().catch(() => {});
    const circ = r.querySelector('circle');
    vid.ontimeupdate = () => { const d = isFinite(vid.duration) ? vid.duration : +r.dataset.dur || 1; circ.style.strokeDashoffset = 304.7 * (1 - vid.currentTime / d); };
    vid.onended = () => stopRound();
    return;
  }
  const media = e.target.closest('[data-view]');
  if (media) {
    stopPlayer();
    const src = (media.currentSrc || media.src).split('#')[0];
    $('#viewer-body').innerHTML = media.dataset.view === 'image' ? `<img src="${src}" alt="">` : `<video src="${src}" controls autoplay playsinline></video>`;
    $('#viewer').classList.remove('hidden'); return;
  }
  const g = e.target.closest('[data-goto]');
  if (g) { const tg = $(`.msg[data-id="${g.dataset.goto}"]`); tg?.scrollIntoView({ behavior: 'smooth', block: 'center' }); tg?.animate([{ opacity: 0.4 }, { opacity: 1 }], 900); }
});
$('#viewer').onclick = (e) => { if (e.target.closest('#viewer-close') || e.target.id === 'viewer') { $('#viewer').classList.add('hidden'); $('#viewer-body').innerHTML = ''; } };
const roundObserver = new IntersectionObserver((ents) => ents.forEach((en) => {
  const v = en.target; if (v.dataset.playing) return;
  if (en.isIntersecting) v.play().catch(() => {}); else v.pause();
}), { threshold: 0.6 });
new MutationObserver(() => $$('.round-msg video').forEach((v) => roundObserver.observe(v))).observe($('#messages'), { childList: true });
// Rasm/video yuklanganda: haqiqiy o'lchamni eslab qolamiz va pastda turgan bo'lsak pastda qolamiz
function onMediaSize(e) {
  const x = e.target; if (!x.dataset?.view) return;
  const w = x.naturalWidth || x.videoWidth, h = x.naturalHeight || x.videoHeight;
  if (w && h) { Dims.put((x.currentSrc || x.src).split('#')[0], w, h); x.style.aspectRatio = `${w} / ${h}`; }
  const el = $('#messages'); if (S.stick) el.scrollTop = el.scrollHeight;
}
$('#messages').addEventListener('load', onMediaSize, true);
$('#messages').addEventListener('loadedmetadata', onMediaSize, true);
$('#messages').addEventListener('scroll', () => { const el = $('#messages'); S.stick = el.scrollHeight - el.scrollTop - el.clientHeight < 90; }, { passive: true });

/* ---------- kontekst menyu ---------- */
function openCtx(x, y, m) {
  const out = m.sender_id === S.me.id;
  const el = $('#ctx');
  S.ctxMsg = m;
  el.innerHTML = m.type === 'call' ? `<button data-a="del" class="danger">${icon('trash')}${t('delete')}</button>` : `${m.id && !m.deleted ? `<div class="rx-bar">${REACTS.map((e) => `<button data-r="${e}" class="${myReaction(m) === e ? 'me' : ''}">${e}</button>`).join('')}</div>` : ''}<button data-a="reply">${icon('reply')}${t('reply')}</button>
    ${m.text ? `<button data-a="copy">${icon('copy')}${t('copy')}</button>` : ''}
    ${out && m.type === 'text' ? `<button data-a="edit">${icon('pen')}${t('edit')}</button>` : ''}
    <button data-a="fwd">${icon('forward')}${t('forward')}</button>
    ${m.file && (!m.gone || Media.has(m)) ? `<button data-a="save">${icon('download')}${t('save_device')}</button>` : ''}
    ${m.id ? `<button data-a="del" class="danger">${icon('trash')}${t('delete')}</button>` : ''}`;
  el.classList.remove('hidden');
  const r = { width: el.offsetWidth, height: el.offsetHeight }; // animatsiya (scale) o'lchamni buzmasligi uchun
  el.style.left = Math.max(8, Math.min(x, innerWidth - r.width - 8)) + 'px';
  el.style.top = Math.max(8, Math.min(y, innerHeight - r.height - 8)) + 'px';
  el.onclick = (e) => {
    const a = e.target.closest('[data-a]')?.dataset.a; el.classList.add('hidden');
    if (a === 'reply') setReply(m);
    if (a === 'edit') setEdit(m);
    if (a === 'fwd') forwardModal([m.id]);
    if (a === 'save') Media.saveAs(m);
    if (a === 'copy') navigator.clipboard?.writeText(m.text).then(() => toast(t('copied'))).catch(() => {});
    if (a === 'del') deleteDialog(m);
  };
}
document.addEventListener('pointerdown', (e) => { if (!e.target.closest('#ctx')) $('#ctx').classList.add('hidden'); });
const msgOf = (el) => S.msgs.get(S.current)?.find((m) => m.id === +el.dataset.id);
$('#messages').addEventListener('contextmenu', (e) => {
  const el = e.target.closest('.msg'); const m = el && msgOf(el); if (!m || m.deleted || m.type === 'service') return;
  e.preventDefault(); openCtx(e.clientX, e.clientY, m);
});
// mobil: uzoq bosish = menyu
let lpTimer;
$('#messages').addEventListener('touchstart', (e) => {
  const el = e.target.closest('.msg'); if (!el) return;
  const tch = e.touches[0];
  lpTimer = setTimeout(() => { const m = msgOf(el); if (m && !m.deleted) { navigator.vibrate?.(15); openCtx(tch.clientX, tch.clientY, m); } }, 480);
}, { passive: true });
['touchend', 'touchmove', 'touchcancel'].forEach((ev) => $('#messages').addEventListener(ev, () => clearTimeout(lpTimer), { passive: true }));
$('#messages').addEventListener('dblclick', (e) => { const el = e.target.closest('.msg'); const m = el && msgOf(el); if (m && !m.deleted && m.type !== 'call') setReply(m); });

function setEdit(m) {
  S.replyTo = null; S.editing = m;
  $('#reply-icon').innerHTML = '<use href="#i-pen"/>';
  $('#reply-name').textContent = t('editing');
  $('#reply-text').textContent = m.text;
  $('#reply-bar').classList.remove('hidden');
  textEl.value = m.text; textEl.dispatchEvent(new Event('input')); textEl.focus();
}
function setReply(m) {
  S.editing = null; $('#reply-icon').innerHTML = '<use href="#i-reply"/>';
  S.replyTo = m;
  $('#reply-name').textContent = m.sender_id === S.me.id ? t('you') : S.users.get(m.sender_id)?.name || '';
  $('#reply-text').innerHTML = replyThumb(m) + esc(stripTags(preview(m)));
  $('#reply-bar').classList.remove('hidden'); if (!isTouch()) $('#text').focus();
  navigator.vibrate?.(10);
}
$('#reply-cancel').onclick = () => { if (S.editing) { textEl.value = ''; textEl.dispatchEvent(new Event('input')); } S.replyTo = null; S.editing = null; $('#reply-icon').innerHTML = '<use href="#i-reply"/>'; $('#reply-bar').classList.add('hidden'); };

/* ======================= XABAR YUBORISH ======================= */
const textEl = $('#text'), actionBtn = $('#btn-action');
function updateAction() { const has = !!textEl.value.trim(); actionBtn.dataset.mode = has ? 'send' : 'voice'; $('#btn-round').classList.toggle('hidden', has || !!Rec?.active); }
updateAction();
let lastTyping = 0;
textEl.addEventListener('input', () => {
  textEl.style.height = 'auto'; textEl.style.height = Math.min(textEl.scrollHeight, 160) + 'px';
  updateAction();
  if (Date.now() - lastTyping > 2500 && textEl.value) { lastTyping = Date.now(); S.socket?.emit('typing', { chatId: S.current, kind: 'text' }); }
});
textEl.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !isTouch()) { e.preventDefault(); sendText(); } });

/* ---------- Yuborish: qayta urinish + chiquvchi navbat (ilova yopilsa ham yo'qolmaydi) ---------- */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const newTempId = () => 't' + Date.now() + '_' + Math.floor(Math.random() * 1e6);
function waitConnected(ms = 25000) {
  return new Promise((res, rej) => {
    if (S.socket?.connected) return res();
    if (!S.socket) return rej(new Error(t('net_err')));
    const on = () => { clearTimeout(tm); res(); };
    const tm = setTimeout(() => { S.socket.off('connect', on); rej(new Error(t('net_err'))); }, ms);
    S.socket.once('connect', on);
  });
}
async function emitSend(payload) {
  await waitConnected();
  return new Promise((res, rej) => S.socket.timeout(20000).emit('message:send', payload, (err, r) => {
    if (err) return rej(err);
    if (r?.error) { const e = new Error(r.error === 'forbidden' ? t('not_sent') : r.error); e.fatal = true; return rej(e); }
    res(r.message);
  }));
}
// Chiquvchi navbat IndexedDB'da: ovozli/video xabar yozib, ilovani darhol yopsa ham keyin yuboriladi
const Outbox = {
  q: Promise.resolve(),
  run(fn) { this.q = this.q.then(fn).catch(() => {}); return this.q; },
  save(m) {
    return this.run(async () => {
      const rec = { tempId: m.tempId, cid: m.cid, chat_id: m.chat_id, type: m.type, text: m.text, duration: m.duration, meta: m.meta, size: m.size,
        reply_to: m.reply_to, created_at: m.created_at, blob: m.up ? null : m.blob || null, up: m.up || null, name: m.blob?.name || '', mime: m.blob?.type || '' };
      await idb('put', 'ob:' + m.tempId, rec);
      const l = (await idb('get', 'ob-index').catch(() => null)) || [];
      if (!l.includes(m.tempId)) { l.push(m.tempId); await idb('put', 'ob-index', l); }
    });
  },
  del(id) {
    return this.run(async () => {
      await idb('del', 'ob:' + id);
      const l = (await idb('get', 'ob-index').catch(() => null)) || [];
      await idb('put', 'ob-index', l.filter((x) => x !== id));
    });
  },
  restored: false,
  async restore() {
    if (this.restored || !S.me) return; this.restored = true;
    const l = (await idb('get', 'ob-index').catch(() => null)) || [];
    for (const id of l) {
      if (S.outbox.has(id)) continue;
      const r = await idb('get', 'ob:' + id).catch(() => null);
      if (!r || Date.now() - r.created_at > 7 * 864e5 || (!r.blob && !r.up && r.type !== 'text')) { this.del(id); continue; }
      const temp = { ...r, pending: true, progress: r.up ? 1 : 0, sender_id: S.me.id };
      if (r.blob) { temp.blob = r.blob instanceof File ? r.blob : new File([r.blob], r.name || 'file', { type: r.mime || r.blob.type }); temp.localUrl = URL.createObjectURL(temp.blob); }
      delete temp.name; delete temp.mime;
      pushPending(temp); deliver(temp);
    }
  },
};
S.outbox = new Map();
const upKind = (type) => (['voice', 'round', 'video'].includes(type) ? type : '');
function paintProgress(m) {
  if (S.current !== m.chat_id) return;
  const el = document.querySelector(`.msg[data-tmp="${m.tempId}"]`); if (!el) return;
  const txt = m.progress >= 1 ? t('processing') : Math.round((m.progress || 0) * 100) + '%';
  const ov = el.querySelector('.upload-ov'); if (ov) ov.textContent = txt;
  const vd = el.querySelector('.vdur'); if (vd && m.type === 'voice') vd.textContent = m.progress >= 1 ? t('processing') : txt;
  const fs = el.querySelector('.filebox span'); if (fs) fs.textContent = txt;
}
const repaint = (m) => { if (S.current === m.chat_id) renderMessages(); };
async function deliver(temp) {
  if (temp.sending || !S.outbox.has(temp.tempId)) return;
  temp.sending = true;
  if (temp.failed) { temp.failed = false; repaint(temp); }
  const chatId = temp.chat_id;
  try {
    for (let attempt = 0; ; attempt++) {
      try {
        if (temp.type !== 'text' && !temp.up) {
          temp.up = await uploadFile(temp.blob, (p) => { temp.progress = p; paintProgress(temp); }, upKind(temp.type));
          temp.progress = 1; paintProgress(temp);
          Media.putLocal(temp.blob, temp.up.url, temp.up.alt, temp.type); // yuborganning o'zida ham qurilmada saqlanadi
          Outbox.save(temp); // qayta urinishda fayl qayta yuklanmaydi
        }
        const up = temp.up;
        const payload = temp.type === 'text'
          ? { chatId, type: 'text', text: temp.text, replyTo: temp.reply_to, cid: temp.cid }
          : { chatId, type: temp.type, file: up.url, mime: up.mime, size: up.size, text: temp.text, duration: up.duration || temp.duration,
              meta: up.alt ? { ...(temp.meta || {}), alt: up.alt } : temp.meta, replyTo: temp.reply_to, cid: temp.cid };
        const m = await emitSend(payload);
        temp.sending = false; S.outbox.delete(temp.tempId); Outbox.del(temp.tempId);
        resolvePending(temp, m); return;
      } catch (e) {
        if (e.fatal || attempt >= 2) throw e;
        if (e.expired) temp.up = null; // server faylni topmadi — qayta yuklaymiz
        await sleep([1500, 4000][attempt]);
      }
    }
  } catch (e) {
    temp.sending = false;
    if (e.fatal) { toast(e.message || t('not_sent'), 3000); S.outbox.delete(temp.tempId); Outbox.del(temp.tempId); dropPending(temp); return; }
    temp.failed = true; repaint(temp);
  }
}
let retryT = 0;
function retryFailed() {
  if (Date.now() - retryT < 2000) return; retryT = Date.now();
  for (const m of S.outbox.values()) if (m.failed && !m.sending) deliver(m);
}
window.addEventListener('online', () => setTimeout(retryFailed, 800));
document.addEventListener('visibilitychange', () => { if (!document.hidden && S.socket?.connected) retryFailed(); });

async function sendText() {
  const txt = textEl.value.trim(); if (!txt || !S.current) return;
  if (S.editing) { // xabarni tahrirlash
    const m = S.editing; S.socket.emit('message:edit', { id: m.id, text: txt });
    textEl.value = ''; textEl.style.height = 'auto'; S.editing = null; $('#reply-cancel').click(); updateAction(); return;
  }
  textEl.value = ''; textEl.style.height = 'auto'; updateAction();
  const replyTo = S.replyTo?.id; $('#reply-cancel').click();
  const id = newTempId();
  const temp = { tempId: id, cid: id, pending: true, chat_id: S.current, sender_id: S.me.id, type: 'text', text: txt, reply_to: replyTo, created_at: Date.now() };
  pushPending(temp); Outbox.save(temp); deliver(temp);
}
function pushPending(m) {
  S.outbox.set(m.tempId, m);
  const arr = S.msgs.get(m.chat_id); if (!arr) return;
  if (!arr.includes(m)) arr.push(m);
  if (S.current === m.chat_id) renderMessages(true);
}
function resolvePending(temp, real) {
  S.outbox.delete(temp.tempId);
  const arr = S.msgs.get(temp.chat_id); if (!arr) return;
  const i = arr.indexOf(temp);
  const ex = arr.find((x) => x.id === real.id);
  if (real.file && temp.localUrl) (ex || real).localUrl = temp.localUrl; // qurilmadagi nusxa — qayta yuklanmaydi, o'lcham sakramaydi
  if (ex) { if (i >= 0) arr.splice(i, 1); } else if (i >= 0) arr[i] = real; else arr.push(real);
  if (S.current === temp.chat_id) renderMessages();
}
function dropPending(temp) { S.outbox.delete(temp.tempId); const arr = S.msgs.get(temp.chat_id); const i = arr?.indexOf(temp); if (i >= 0) arr.splice(i, 1); if (S.current === temp.chat_id) renderMessages(); }

async function sendMedia(blob, type, extra = {}) {
  const chatId = extra.chatId || S.current; if (!chatId || !blob) return;
  const id = newTempId();
  const temp = { tempId: id, cid: id, pending: true, progress: 0, chat_id: chatId, sender_id: S.me.id, type, blob, localUrl: URL.createObjectURL(blob),
    text: extra.text || '', duration: extra.duration, meta: extra.meta, size: blob.size, reply_to: extra.replyTo, created_at: Date.now() };
  pushPending(temp);
  S.socket?.emit('typing', { chatId, kind: type === 'voice' ? 'voice' : type === 'round' ? 'round' : 'file' });
  Outbox.save(temp);
  deliver(temp);
}

/* ---------- fayl biriktirish ---------- */
$('#btn-attach').onclick = () => $('#file-input').click();
$('#file-input').onchange = (e) => { const files = [...e.target.files]; e.target.value = ''; if (files.length) attachPreview(files); };
$('#chat').addEventListener('dragover', (e) => e.preventDefault());
$('#chat').addEventListener('drop', (e) => { e.preventDefault(); if (S.current && e.dataTransfer.files.length) attachPreview([...e.dataTransfer.files]); });
textEl.addEventListener('paste', (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); attachPreview(f); } });

function videoInfo(file) {
  return new Promise((res) => {
    const v = document.createElement('video'); v.preload = 'metadata'; v.muted = true;
    const done = (o) => { clearTimeout(tm); URL.revokeObjectURL(v.src); res(o); };
    const tm = setTimeout(() => done({ duration: 0 }), 8000);
    v.onloadedmetadata = () => done({ duration: isFinite(v.duration) ? v.duration : 0, w: v.videoWidth, h: v.videoHeight });
    v.onerror = () => done({ duration: 0 });
    v.src = URL.createObjectURL(file);
  });
}
const videoDuration = async (file) => (await videoInfo(file)).duration;
async function imageDims(file) { try { const b = await createImageBitmap(file); const o = { w: b.width, h: b.height }; b.close?.(); return o; } catch { return {}; } }
function attachPreview(files) {
  const items = files.map((f, i) => {
    const u = URL.createObjectURL(f);
    if (f.type.startsWith('image/') && f.type !== 'image/gif' && f.type !== 'image/svg+xml') return `<div class="pv-item"><img src="${u}" alt=""><button class="pv-edit" type="button" data-edit="${i}" title="${esc(t('edit_photo'))}">${icon('brush')}</button></div>`;
    if (f.type.startsWith('image/')) return `<img src="${u}" alt="">`;
    if (f.type.startsWith('video/')) return `<video src="${u}#t=0.1" muted></video>`;
    return `<div>${icon('file')}<br>${esc(f.name)}</div>`;
  }).join('');
  modal(`<h3>${t('send_files', { n: files.length })} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="preview-grid">${items}</div>
    <input class="field" id="att-cap" placeholder="${esc(t('add_caption'))}">
    <button class="btn-primary" id="att-send">${t('send')}</button>`);
  if (!isTouch()) $('#att-cap').focus();
  $('#modal-card .preview-grid').onclick = async (e) => {
    const b = e.target.closest('[data-edit]'); if (!b) return;
    const i = +b.dataset.edit; const f = await photoEditor(files[i]);
    if (f) { files[i] = f; b.parentElement.querySelector('img').src = URL.createObjectURL(f); }
  };
  $('#att-cap').onkeydown = (e) => { if (e.key === 'Enter') $('#att-send').click(); };
  $('#att-send').onclick = async () => {
    const cap = $('#att-cap').value.trim(); closeModal();
    const replyTo = S.replyTo?.id; $('#reply-cancel').click(); const chatId = S.current;
    for (const [i, f] of files.entries()) {
      const text = i === files.length - 1 ? cap : '';
      if (f.type.startsWith('image/') && f.type !== 'image/svg+xml') { const img = await compressImage(f); const d = await imageDims(img); sendMedia(img, 'image', { chatId, text, replyTo, meta: d.w ? d : undefined }); }
      else if (f.type.startsWith('video/')) { const vi = await videoInfo(f); sendMedia(f, 'video', { chatId, text, duration: vi.duration, replyTo, meta: vi.w ? { w: vi.w, h: vi.h } : undefined }); }
      else sendMedia(f, 'file', { chatId, text, meta: { name: f.name }, replyTo });
    }
  };
}
async function compressImage(file, max = 2048) {
  if ((file.size < 600 * 1024 && max >= 2048) || file.type === 'image/gif') return file;
  try {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const cv = Object.assign(document.createElement('canvas'), { width: Math.round(bmp.width * k), height: Math.round(bmp.height * k) });
    cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height);
    const b = await new Promise((r) => cv.toBlob(r, 'image/jpeg', 0.86));
    return new File([b], (file.name || 'photo').replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' });
  } catch { return file; }
}

/* ---------- ovozli va yumaloq video xabar (haqiqiy yozib olish) ---------- */
function pickMime(kind) {
  const list = kind === 'audio'
    ? ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/webm']
    : ['video/mp4;codecs=avc1,mp4a', 'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/mp4', 'video/webm'];
  return list.find((x) => window.MediaRecorder && MediaRecorder.isTypeSupported(x)) || '';
}
let pressT = 0, startX = 0, startY = 0, holdTimer = null;
// Ikki tugma: 🎤 ovozli xabar va ⏺ video xabar.
// Bir marta bosish — yozish boshlanadi (qo'l bo'sh), yana bosish — yuboriladi.
// Bosib turish — yozadi, qo'yib yuborilsa yuboriladi; chapga surish — bekor, yuqoriga — qulflash.
function bindRec(btn, kind) {
  btn.addEventListener('pointerdown', (e) => {
    if ((btn === actionBtn && actionBtn.dataset.mode === 'send') || Rec.locked) return;
    e.preventDefault();
    pressT = Date.now(); startX = e.clientX; startY = e.clientY;
    try { btn.setPointerCapture(e.pointerId); } catch {}
    ctx(); // AudioContext'ni foydalanuvchi harakati bilan ochish
    holdTimer = setTimeout(() => startRecording(kind, { hold: true }), 260);
  });
  btn.addEventListener('pointermove', (e) => {
    if (!Rec.active || !Rec.hold || Rec.locked) return;
    const dx = e.clientX - startX, dy = e.clientY - startY;
    $('#rec-hint').style.transform = `translateX(${Math.min(0, dx)}px)`;
    if (dx < -110) stopRecording(false); else if (dy < -70) lockRecording();
  });
  btn.addEventListener('pointerup', () => {
    clearTimeout(holdTimer);
    if (Rec.justLocked) { Rec.justLocked = false; return; } // qulflangandan keyin barmoq qo'yildi — yozish davom etadi
    if (Rec.locked) { if (btn === actionBtn) stopRecording(true); return; }
    if (btn === actionBtn && actionBtn.dataset.mode === 'send') return sendText();
    if (Rec.active && Rec.hold) return stopRecording(true);
    if (!Rec.active && Date.now() - pressT < 260) startRecording(kind, { tap: true });
  });
  btn.addEventListener('pointercancel', () => { clearTimeout(holdTimer); if (Rec.active && !Rec.mr) { Rec.hold = false; Rec.pendingLock = true; return; } if (Rec.active && Rec.hold && !Rec.locked) stopRecording(false); });
  btn.addEventListener('contextmenu', (e) => e.preventDefault());
}
bindRec(actionBtn, 'voice');
bindRec($('#btn-round'), 'round');
$('#rec-cancel').onclick = () => stopRecording(false);
$('#round-cancel').onclick = () => stopRecording(false);
$('#round-send').onclick = () => stopRecording(true);

// Yumaloq video: kamera tasviri kanvasda 480x480 kvadratga kesiladi (old kamera ko'zgu ko'rinishida),
// shuning uchun yozish davomida kamerani almashtirish ham mumkin.
function makeRoundComposer(camStream, facing) {
  const cv = document.createElement('canvas'); cv.width = 480; cv.height = 480;
  const g = cv.getContext('2d');
  const vid = document.createElement('video'); vid.muted = true; vid.playsInline = true; vid.srcObject = camStream; vid.play().catch(() => {});
  const comp = { canvas: cv, vid, facing, running: true };
  const draw = () => {
    if (!comp.running) return;
    const vw = vid.videoWidth, vh = vid.videoHeight;
    if (vw && vh) {
      const s = Math.min(vw, vh);
      g.save();
      if (comp.facing === 'user') { g.translate(480, 0); g.scale(-1, 1); }
      g.drawImage(vid, (vw - s) / 2, (vh - s) / 2, s, s, 0, 0, 480, 480);
      g.restore();
    }
  };
  comp.timer = setInterval(draw, 1000 / 30);
  comp.stream = cv.captureStream(30);
  comp.stop = () => { comp.running = false; clearInterval(comp.timer); comp.stream.getTracks().forEach((x) => x.stop()); };
  return comp;
}
const camConstraints = (facing) => ({ facingMode: facing, width: { ideal: 720 }, height: { ideal: 720 }, frameRate: { ideal: 30 } });

async function startRecording(kind, opts = {}) {
  if (Rec.active || Call.active) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { toast(t('need_https'), 3500); return; }
  $('#round-actions').classList.add('hidden');
  Object.assign(Rec, { active: true, kind, hold: !!opts.hold, locked: false, justLocked: false, pendingLock: false, facing: 'user', chunks: [], levels: [], t0: Date.now(), mr: null, stream: null, comp: null });
  try {
    Rec.stream = await navigator.mediaDevices.getUserMedia(kind === 'voice'
      ? { audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }
      : { audio: { echoCancellation: true, noiseSuppression: true }, video: camConstraints('user') });
  } catch { Rec.active = false; toast(t(kind === 'voice' ? 'allow_mic' : 'allow_cam'), 3000); return; }
  if (!Rec.active) { Rec.stream.getTracks().forEach((x) => x.stop()); return; } // tugma qo'yib yuborilgan

  let recStream = Rec.stream;
  if (kind === 'round' && HTMLCanvasElement.prototype.captureStream) {
    Rec.comp = makeRoundComposer(new MediaStream(Rec.stream.getVideoTracks()), 'user');
    recStream = new MediaStream([...Rec.comp.stream.getVideoTracks(), ...Rec.stream.getAudioTracks()]);
    $('#round-preview').srcObject = Rec.comp.stream; $('#round-preview').classList.add('raw');
  } else if (kind === 'round') {
    $('#round-preview').srcObject = Rec.stream; $('#round-preview').classList.remove('raw');
  }
  const mime = pickMime(kind === 'voice' ? 'audio' : 'video');
  try { Rec.mr = new MediaRecorder(recStream, mime ? { mimeType: mime, videoBitsPerSecond: 1_000_000, audioBitsPerSecond: 64_000 } : undefined); }
  catch { Rec.mr = new MediaRecorder(recStream); }
  Rec.mr.ondataavailable = (e) => e.data.size && Rec.chunks.push(e.data);
  Rec.mr.start(250);
  Rec.t0 = Date.now();
  try {
    const a = ctx(); const src = a.createMediaStreamSource(new MediaStream(Rec.stream.getAudioTracks())); const an = a.createAnalyser(); an.fftSize = 512; src.connect(an);
    const buf = new Uint8Array(an.fftSize);
    Rec.levelT = setInterval(() => { an.getByteTimeDomainData(buf); let s = 0; for (const v of buf) s += ((v - 128) / 128) ** 2; Rec.levels.push(Math.sqrt(s / buf.length)); }, 60);
  } catch {}
  navigator.vibrate?.(20);
  actionBtn.classList.add('recording');
  $('#composer-row').classList.add('hidden'); $('#rec-row').classList.remove('hidden'); $('#rec-lock').classList.remove('hidden');
  $('#rec-hint').classList.remove('hidden'); $('#rec-cancel').classList.add('hidden'); $('#rec-hint').style.transform = '';
  if (kind === 'round') $('#round-rec').classList.remove('hidden');
  $('#btn-round').classList.add('hidden');
  if (opts.tap || Rec.pendingLock) { lockRecording(); Rec.justLocked = false; } // bir marta bosilgan — qo'l bo'sh rejim
  S.socket.emit('typing', { chatId: S.current, kind });
  const MAX = 60;
  Rec.tick = setInterval(() => {
    const s = (Date.now() - Rec.t0) / 1000;
    $('#rec-time').textContent = $('#round-time').textContent = fmtDur(s);
    $('#round-prog').style.strokeDashoffset = 301.6 * (1 - Math.min(1, s / MAX));
    if (Math.floor(s * 5) % 15 === 0) S.socket.emit('typing', { chatId: S.current, kind });
    if (s >= MAX) stopRecording(true);
  }, 200);
}
function lockRecording() {
  Rec.locked = true; Rec.justLocked = true; navigator.vibrate?.(15);
  $('#round-actions').classList.remove('hidden'); actionBtn.classList.remove('recording'); actionBtn.classList.add('locked');
  actionBtn.dataset.mode = 'send'; $('#rec-lock').classList.add('hidden');
  $('#rec-hint').classList.add('hidden'); $('#rec-cancel').classList.remove('hidden');
}
$('#round-flip').onclick = async () => {
  if (!Rec.active || Rec.kind !== 'round') return;
  const facing = Rec.facing === 'user' ? 'environment' : 'user';
  try {
    if (Rec.comp) {
      const old = Rec.comp.vid.srcObject;
      old?.getTracks().forEach((x) => x.stop()); // ba'zi telefonlar ikki kamerani birga ochmaydi
      const ns = await navigator.mediaDevices.getUserMedia({ video: camConstraints(facing) });
      Rec.comp.vid.srcObject = ns; Rec.comp.vid.play().catch(() => {}); Rec.comp.facing = facing;
      Rec.extra = [...(Rec.extra || []), ...ns.getTracks()];
    } else { // eski brauzerlar: faqat ko'rinish
      const ns = await navigator.mediaDevices.getUserMedia({ video: camConstraints(facing) });
      $('#round-preview').srcObject = ns; Rec.extra = [...(Rec.extra || []), ...ns.getTracks()];
    }
    Rec.facing = facing;
  } catch { toast(t('cam_switch_fail')); }
};
function stopRecording(send) {
  if (!Rec.active) return;
  if (!Rec.mr) { // mikrofon/kamera hali ochilmoqda (masalan ruxsat oynasi chiqdi) — yozuvni tashlab yubormaymiz
    clearTimeout(holdTimer);
    if (send) { Rec.hold = false; Rec.pendingLock = true; } else Rec.active = false;
    return;
  }
  clearInterval(Rec.tick); clearInterval(Rec.levelT); clearTimeout(holdTimer);
  const dur = (Date.now() - Rec.t0) / 1000; const kind = Rec.kind; const replyTo = S.replyTo?.id; const chatId = S.current;
  Rec.active = false; Rec.locked = false;
  actionBtn.classList.remove('recording', 'locked'); updateAction();
  $('#composer-row').classList.remove('hidden'); $('#rec-row').classList.add('hidden'); $('#rec-lock').classList.add('hidden'); $('#round-rec').classList.add('hidden');
  const finish = () => {
    Rec.stream?.getTracks().forEach((x) => x.stop()); Rec.comp?.stop();
    (Rec.extra || []).forEach((x) => x.stop()); Rec.extra = [];
    $('#round-preview').srcObject = null;
    if (!send || dur < 0.8 || !Rec.chunks.length) { if (send && dur < 0.8) toast(t(kind === 'voice' ? 'hold_voice' : 'hold_round'), 1800); return; }
    const type = (Rec.mr.mimeType || (kind === 'voice' ? 'audio/webm' : 'video/webm')).split(';')[0];
    const ext = type.includes('mp4') ? (kind === 'voice' ? 'm4a' : 'mp4') : type.includes('ogg') ? 'ogg' : 'webm';
    const file = new File(Rec.chunks, `${kind}-${Date.now()}.${ext}`, { type });
    if (replyTo) $('#reply-cancel').click();
    sendMedia(file, kind, { chatId, duration: dur, replyTo, meta: kind === 'voice' ? { waveform: waveform(Rec.levels, 40) } : undefined });
  };
  if (Rec.mr && Rec.mr.state !== 'inactive') { Rec.mr.onstop = finish; Rec.mr.stop(); } else finish();
}
function waveform(levels, n) {
  if (!levels.length) return Array(n).fill(0.2);
  const out = []; const step = levels.length / n;
  for (let i = 0; i < n; i++) { const sl = levels.slice(Math.floor(i * step), Math.max(Math.floor((i + 1) * step), Math.floor(i * step) + 1)); out.push(Math.max(...sl, 0)); }
  const mx = Math.max(...out, 0.01);
  return out.map((v) => +Math.min(1, Math.max(0.12, v / mx)).toFixed(2));
}

/* ======================= QO'NG'IROQLAR (WebRTC, xalqaro) ======================= */
const Call = {
  active: false,
  bind(s) {
    this.s = s;
    s.on('call:offer', (p) => this.onOffer(p));
    s.on('call:answer', async (p) => {
      if (p.callId !== this.id || !this.pc || this.pc.signalingState !== 'have-local-offer') return;
      try { await this.pc.setRemoteDescription(p.sdp); } catch (e) { console.warn('answer', e); return; }
      this.flushIce(); this.connected();
    });
    s.on('call:ice', async (p) => {
      if (p.callId !== this.id) return;
      if (this.pc?.remoteDescription) this.pc.addIceCandidate(p.candidate).catch(() => {}); else (this.iceQ ||= []).push(p.candidate);
    });
    s.on('call:renego', (p) => { if (p.callId === this.id) this.onRenego(p.sdp); });
    s.on('call:ringing', (p) => { if (p.callId === this.id && !this.startedAt) $('#call-status').textContent = t('ringing'); });
    s.on('call:status', (p) => { if (p.callId === this.id && !this.startedAt && p.status === 'offline') $('#call-status').textContent = t('reaching'); });
    s.on('call:busy', (p) => { if (p.callId === this.id && this.outgoing && !this.startedAt) { $('#call-status').textContent = t('busy'); this.s.emit('call:end', { to: this.peer.id, callId: this.id }); this.finish('busy', 1500); } });
    s.on('call:reject', (p) => { if (p.callId === this.id) { $('#call-status').textContent = t('rejected'); this.finish('rejected', 1200); } });
    s.on('call:end', (p) => { if (p.callId === this.id) this.finish(this.startedAt ? 'answered' : 'missed'); });
    s.on('call:handled', (p) => { if (p.callId === this.id && !this.outgoing && !this.startedAt) this.cleanup(); });
    s.on('call:media', (p) => { if (p.callId === this.id) { this.remoteVideo = p.video; this.layout(); } });
  },
  getMedia(video) {
    return navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      video: video ? { facingMode: this.facing || 'user', width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } } : false,
    });
  },
  async iceServers() {
    try { return (await api('/api/ice')).iceServers; } catch { return [{ urls: 'stun:stun.l.google.com:19302' }]; }
  },
  async createPC() {
    const pc = new RTCPeerConnection({ iceServers: await this.iceServers(), iceCandidatePoolSize: 4, bundlePolicy: 'max-bundle' });
    this.pc = pc; this.negReady = false; this.makingOffer = false;
    this.hasRelay = false;
    pc.onicecandidate = (e) => { if (!e.candidate) return; if (/ typ relay /.test(e.candidate.candidate)) this.hasRelay = true; this.s.emit('call:ice', { to: this.peer.id, callId: this.id, candidate: e.candidate }); };
    pc.ontrack = (e) => {
      const st = e.streams[0] || new MediaStream([e.track]);
      const ra = $('#remote-audio'); if (ra.srcObject !== st) { ra.srcObject = st; ra.play().catch(() => {}); }
      if (e.track.kind === 'audio') Speaker.attach();
      if (e.track.kind === 'video') {
        const rv = $('#remote-video'); rv.muted = true; rv.srcObject = st; rv.play().catch(() => {});
        this.remoteVideo = true; this.layout();
        e.track.onunmute = () => this.layout(); e.track.onmute = () => this.layout();
      }
    };
    // qayta kelishuv (kamerani yoqish, tarmoq o'zgarishi)
    pc.onnegotiationneeded = async () => {
      if (!this.negReady) return;
      try { this.makingOffer = true; await pc.setLocalDescription(); this.s.emit('call:renego', { to: this.peer.id, callId: this.id, sdp: pc.localDescription }); }
      catch (e) { console.warn(e); } finally { this.makingOffer = false; }
    };
    pc.onconnectionstatechange = () => {
      const st = pc.connectionState;
      if (st === 'connected') { clearTimeout(this.failT); this.failT = null; clearTimeout(this.restartT); this.restarts = 0; this.wasConnected = true; this.tickStatus(); }
      if (st === 'disconnected' || st === 'failed') {
        $('#call-status').textContent = t('reconnecting');
        // tarmoq almashsa (Wi-Fi ↔ mobil) yoki bir zum uzilsa — ICE qayta ishga tushiriladi
        clearTimeout(this.restartT); this.restartT = setTimeout(() => this.iceRestart(), st === 'failed' ? 0 : 2500);
        if (!this.failT) this.failT = setTimeout(() => { this.failT = null; if (pc.connectionState !== 'connected' && this.active) { $('#call-status').textContent = t('conn_lost'); toast(t(this.hasRelay ? 'conn_lost' : 'call_need_turn'), 5000); this.end(); } }, 45000);
      }
    };
    this.local.getTracks().forEach((tr) => pc.addTrack(tr, this.local));
    return pc;
  },
  async onRenego(desc) {
    const pc = this.pc; if (!pc) return;
    try {
      if (desc.type === 'offer') {
        const collision = this.makingOffer || pc.signalingState !== 'stable';
        if (collision && this.outgoing) return; // qo'ng'iroq qiluvchi "qat'iy", qabul qiluvchi "muloyim" tomon
        await pc.setRemoteDescription(desc); // kerak bo'lsa avtomatik rollback
        await pc.setLocalDescription();
        this.s.emit('call:renego', { to: this.peer.id, callId: this.id, sdp: pc.localDescription });
      } else await pc.setRemoteDescription(desc);
      this.flushIce();
    } catch (e) { console.warn('renego', e); }
  },
  iceRestart() {
    const pc = this.pc; if (!pc || !this.active || !this.negReady || pc.connectionState === 'connected') return;
    this.restarts = (this.restarts || 0) + 1;
    try { pc.restartIce(); } catch {}
    clearTimeout(this.restartT);
    if (this.restarts < 6) this.restartT = setTimeout(() => this.iceRestart(), 7000);
  },
  flushIce() { if (!this.pc?.remoteDescription) return; (this.iceQ || []).forEach((c) => this.pc.addIceCandidate(c).catch(() => {})); this.iceQ = []; },
  show(peer, status) {
    $('#call-avatar').innerHTML = avatar(peer); $('#call-name').textContent = peer.name; $('#call-status').textContent = status;
    $('#call').classList.remove('hidden', 'has-video', 'local-video'); $('#call').classList.add('ringing');
  },
  layout() {
    const rv = $('#remote-video').srcObject?.getVideoTracks?.()[0];
    $('#call').classList.toggle('has-video', !!this.remoteVideo && !!rv && !rv.muted && !!this.startedAt);
    const camOn = !!this.local?.getVideoTracks().some((x) => x.enabled && x.readyState === 'live');
    $('#call').classList.toggle('local-video', camOn);
    if ($('#local-video').srcObject !== this.local) $('#local-video').srcObject = this.local;
    $('#c-flip').classList.toggle('hidden', !camOn);
    $('#c-cam').classList.toggle('off', !camOn);
    $('#c-cam').innerHTML = `${icon(camOn ? 'video' : 'video-off')}<span>${t('camera')}</span>`;
  },
  chatIdFor(peerId) { for (const c of S.chats.values()) if (c.type !== 'group' && c.type !== 'channel' && c.peer?.id === peerId && !c.self) return c.id; return null; },
  async start(peer, video) {
    if (this.active || !peer) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) return toast(t('need_https'), 3500);
    this.reset(); this.active = true; this.outgoing = true; this.peer = peer; this.video = video;
    this.id = crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random();
    this.chatId = this.chatIdFor(peer.id);
    this.show(peer, t('calling')); this.controls(false);
    const id = this.id; const alive = () => this.active && this.id === id;
    let stream;
    try { stream = await this.getMedia(video); }
    catch { toast(t(video ? 'allow_cam' : 'allow_mic'), 3000); if (alive()) this.cleanup(); return; }
    if (!alive()) { stream.getTracks().forEach((x) => x.stop()); return; } // kutish paytida bekor qilindi
    this.local = stream;
    try {
      this.layout(); this.wake();
      const pc = await this.createPC();
      if (!alive()) { try { pc.close(); } catch {} return; }
      await pc.setLocalDescription(await pc.createOffer());
      if (!alive()) return;
      this.s.emit('call:offer', { to: peer.id, callId: this.id, sdp: pc.localDescription, video, chatId: this.chatId });
    } catch (e) { console.warn('call start', e); toast(t('call_failed'), 3000); return this.cleanup(); }
    this.tone('ringback');
    this.timeout = setTimeout(() => { if (!this.startedAt && this.active) { $('#call-status').textContent = t('no_answer'); this.s.emit('call:end', { to: peer.id, callId: this.id }); this.finish('missed', 1200); } }, 45000);
  },
  onOffer(p) {
    if (!$('#story-viewer').classList.contains('hidden')) Stories.close(); // hikoya ochiq bo'lsa qo'ng'iroq ustida qolmasin
    if (this.active) { if (p.callId !== this.id) this.s.emit('call:busy', { to: p.from, callId: p.callId }); return; }
    this.reset(); this.active = true; this.outgoing = false; this.peer = p.fromUser; this.video = p.video; this.id = p.callId; this.offer = p.sdp; this.chatId = p.chatId;
    S.users.set(p.fromUser.id, { ...S.users.get(p.fromUser.id), ...p.fromUser });
    this.show(p.fromUser, t(p.video ? 'incoming_vcall' : 'incoming_call'));
    this.controls(true);
    this.s.emit('call:ringing', { to: p.from, callId: p.callId });
    this.tone('ring'); navigator.vibrate?.([400, 200, 400]);
    this.timeout = setTimeout(() => { if (!this.startedAt && this.active) this.cleanup(); }, 45000);
  },
  async accept() {
    if (!this.active || this.accepting) return;
    this.accepting = true; clearTimeout(this.timeout);
    this.tone(null); this.controls(false); $('#call-status').textContent = t('connecting_call');
    const id = this.id; const alive = () => this.active && this.id === id;
    let stream;
    try { stream = await this.getMedia(this.video); }
    catch { try { stream = await this.getMedia(false); this.video = false; } catch { this.accepting = false; toast(t('allow_mic'), 3000); return alive() && this.reject(); } }
    if (!alive()) { stream.getTracks().forEach((x) => x.stop()); this.accepting = false; return; } // qo'ng'iroq qiluvchi kutish paytida qo'ydi
    this.local = stream;
    try {
      this.layout(); this.wake();
      const pc = await this.createPC();
      if (!alive()) { try { pc.close(); } catch {} return; }
      await pc.setRemoteDescription(this.offer); this.flushIce();
      await pc.setLocalDescription(await pc.createAnswer());
      if (!alive()) return;
      this.s.emit('call:answer', { to: this.peer.id, callId: this.id, sdp: pc.localDescription });
      this.connected();
    } catch (e) { console.warn('call accept', e); toast(t('call_failed'), 3000); this.end(); }
    finally { this.accepting = false; }
  },
  reject() { this.s.emit('call:reject', { to: this.peer.id, callId: this.id }); this.finish('rejected'); },
  connected() {
    if (this.startedAt) return;
    clearTimeout(this.timeout); this.tone(null);
    this.startedAt = Date.now(); $('#call').classList.remove('ringing');
    this.layout(); this.tickStatus();
    this.timer = setInterval(() => this.tickStatus(), 1000);
    const ready = () => { if (!this.active) return; if (this.pc?.signalingState === 'stable') this.negReady = true; else setTimeout(ready, 300); };
    setTimeout(ready, 300);
    // ulanish 40 soniyada o'rnatilmasa — qo'ng'iroq osilib qolmasin
    clearTimeout(this.connT);
    this.connT = setTimeout(() => { if (this.active && !this.wasConnected && this.pc?.connectionState !== 'connected') { toast(t(this.hasRelay ? 'conn_lost' : 'call_need_turn'), 5000); this.end(); } }, 40000);
  },
  tickStatus() {
    const st = this.pc?.connectionState; if (!this.startedAt || st === 'disconnected' || st === 'failed') return;
    $('#call-status').textContent = st === 'connected' || this.wasConnected ? fmtDur((Date.now() - this.startedAt) / 1000) : t('connecting_call');
  },
  end() { if (!this.active) return; this.s.emit('call:end', { to: this.peer.id, callId: this.id }); this.finish(this.startedAt ? 'answered' : 'cancelled'); },
  finish(status, delay = 0) {
    if (!this.active) return;
    const dur = this.startedAt ? (Date.now() - this.startedAt) / 1000 : 0;
    if (this.outgoing) this.s.emit('call:log', { chatId: this.chatId, peerId: this.peer.id, video: this.video, duration: dur, status: status === 'answered' ? 'answered' : status });
    this.active = false; this.tone(null); clearTimeout(this.timeout); clearTimeout(this.failT); clearInterval(this.timer);
    $('#call-controls').classList.add('hidden'); $('#call-incoming').classList.add('hidden');
    if (this.startedAt) $('#call-status').textContent = `${t('ended')} · ${fmtDur(dur)}`;
    setTimeout(() => this.cleanup(), delay || 800);
  },
  cleanup() {
    this.active = false; this.accepting = false; clearTimeout(this.connT); this.tone(null); clearTimeout(this.timeout); clearTimeout(this.failT); this.failT = null; clearTimeout(this.restartT); clearInterval(this.timer);
    this.local?.getTracks().forEach((x) => x.stop()); try { this.pc?.close(); } catch {}
    this.pc = null; this.local = null;
    $('#call').classList.add('hidden');
    ['#remote-video', '#remote-audio', '#local-video'].forEach((s) => ($(s).srcObject = null));
    this.wakeLock?.release?.().catch(() => {}); this.wakeLock = null;
  },
  reset() { this.startedAt = null; this.wasConnected = false; this.restarts = 0; clearTimeout(this.restartT); this.failT = null; this.remoteVideo = false; this.iceQ = []; this.muted = false; this.facing = 'user'; $('#c-mute').classList.remove('off'); $('#c-mute').innerHTML = `${icon('mic')}<span>${t('mic')}</span>`; },
  controls(incoming) { $('#call-incoming').classList.toggle('hidden', !incoming); $('#call-controls').classList.toggle('hidden', incoming); },
  async wake() { try { this.wakeLock = await navigator.wakeLock?.request('screen'); } catch {} },
  toggleMute() {
    this.muted = !this.muted; this.local?.getAudioTracks().forEach((x) => (x.enabled = !this.muted));
    $('#c-mute').classList.toggle('off', this.muted); $('#c-mute').innerHTML = `${icon(this.muted ? 'mic-off' : 'mic')}<span>${t('mic')}</span>`;
  },
  async toggleCam() {
    if (!this.local || !this.pc) return;
    const tr = this.local.getVideoTracks()[0];
    if (!tr) { // audio qo'ng'iroqni video qo'ng'iroqqa aylantirish (qayta kelishuv orqali)
      try {
        const vs = await navigator.mediaDevices.getUserMedia({ video: { facingMode: this.facing, width: { ideal: 1280 }, height: { ideal: 720 } } });
        const nt = vs.getVideoTracks()[0];
        this.local.addTrack(nt); this.pc.addTrack(nt, this.local); this.video = true;
      } catch { return toast(t('allow_cam'), 3000); }
    } else tr.enabled = !tr.enabled;
    const on = this.local.getVideoTracks().some((x) => x.enabled);
    this.s.emit('call:media', { to: this.peer.id, callId: this.id, video: on });
    this.layout();
  },
  async flip() {
    const old = this.local?.getVideoTracks()[0]; if (!old) return;
    this.facing = this.facing === 'user' ? 'environment' : 'user';
    try {
      old.stop(); // ba'zi telefonlar ikki kamerani birga ochmaydi
      const ns = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { exact: this.facing } } }).catch(() => navigator.mediaDevices.getUserMedia({ video: { facingMode: this.facing } }));
      const nt = ns.getVideoTracks()[0];
      await this.pc.getSenders().find((s) => s.track === old || s.track?.kind === 'video')?.replaceTrack(nt);
      this.local.removeTrack(old); this.local.addTrack(nt);
      $('#local-video').srcObject = null; $('#local-video').srcObject = this.local;
      $('#local-video').classList.toggle('back', this.facing !== 'user');
    } catch { toast(t('cam_switch_fail')); }
  },
  tone(kind) {
    clearInterval(this.toneT); this.toneT = null;
    if (!kind) return;
    const play = () => (kind === 'ring' ? beep([660, 880, 660, 880], 0.18, 0.12) : beep([425], 1.0, 0.05));
    play(); this.toneT = setInterval(play, kind === 'ring' ? 2200 : 3500);
  },
};
$('#c-end').onclick = () => Call.end();
// internet qaytsa yoki signal serveriga qayta ulansa — faol qo'ng'iroqni tiklash
window.addEventListener('online', () => { if (Call.active) setTimeout(() => Call.iceRestart(), 800); });
navigator.connection?.addEventListener?.('change', () => { if (Call.active && Call.pc?.connectionState !== 'connected') Call.iceRestart(); });
$('#c-accept').onclick = () => Call.accept();
$('#c-reject').onclick = () => Call.reject();
$('#c-mute').onclick = () => Call.toggleMute();
$('#c-cam').onclick = () => Call.toggleCam();
$('#c-flip').onclick = () => Call.flip();
window.addEventListener('pagehide', () => { if (Call.active) Call.end(); });

/* ======================= QO'SHIMCHALAR: yuklab olish, ism o'zgartirish, karnay ======================= */
try {
  Object.assign(I18N.uz, { retry_send: 'Qayta yuborish', rename_contact: 'Ismini o‘zgartirish', rename_hint: 'Bu ism faqat sizga ko‘rinadi', real_name: 'Asl ismi',
    reset_name: 'Asl ismga qaytarish', dl_photo: 'Rasmni yuklab olish', download: 'Yuklab olish', speaker: 'Karnay', not_sent_kept: 'Yuborilmadi — internet tiklanganda qayta yuboriladi' });
  Object.assign(I18N.ru, { retry_send: 'Отправить снова', rename_contact: 'Изменить имя', rename_hint: 'Это имя видите только вы', real_name: 'Настоящее имя',
    reset_name: 'Вернуть настоящее имя', dl_photo: 'Скачать фото', download: 'Скачать', speaker: 'Динамик', not_sent_kept: 'Не отправлено — отправим, когда появится интернет' });
  Object.assign(I18N.en, { retry_send: 'Retry', rename_contact: 'Rename contact', rename_hint: 'Only you will see this name', real_name: 'Real name',
    reset_name: 'Restore real name', dl_photo: 'Download photo', download: 'Download', speaker: 'Speaker', not_sent_kept: 'Not sent — will retry when online' });
} catch {}

document.head.insertAdjacentHTML('beforeend', `<style id="birga-ext">
.msg-fail-wrap { display: flex; flex-direction: column; align-items: flex-start; max-width: min(78%, 520px); }
.msg-fail-wrap.out { align-self: flex-end; align-items: flex-end; }
.msg-fail-wrap > .msg { max-width: 100%; }
.msg.failed .bubble, .msg.failed .round-msg { opacity: .75; }
.retry-row { display: flex; gap: 6px; margin: 4px 2px 2px; }
.retry-row button { display: flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 600; padding: 5px 11px; border-radius: 14px; background: rgba(229,72,77,.12); color: var(--danger, #E5484D); }
.retry-row button svg { width: 15px; height: 15px; }
.fail-ic { display: inline-grid; place-items: center; width: 15px; height: 15px; border-radius: 50%; background: var(--danger, #E5484D); color: #fff; font-size: 11px; font-weight: 800; line-height: 1; }
.bubble.media img, .bubble.media video { height: auto; }
.viewer #viewer-dl { position: absolute; top: 14px; right: 66px; }
.pp-card .act { display: flex; align-items: center; gap: 10px; width: 100%; text-align: left; font: inherit; color: var(--blue, #1F6BFF); font-weight: 600; background: none; }
.pp-card .act svg { width: 20px; height: 20px; flex: none; }
.pp-cover.has-photo { cursor: zoom-in; }
.rn-hint { color: var(--muted); font-size: 13.5px; margin: 0 0 10px; }
.rn-reset { margin-top: 8px; width: 100%; height: 46px; border-radius: 14px; font-weight: 600; color: var(--muted); background: var(--panel-2, rgba(127,127,127,.12)); }
.cbtn.on svg { background: #fff; color: var(--blue, #1F6BFF); }
#call-controls { gap: 14px; flex-wrap: nowrap; padding-left: 10px; padding-right: 10px; }
#call-controls .cbtn { min-width: 0; flex: 0 1 62px; }
#call-controls .cbtn span { white-space: nowrap; }
@media (max-width: 380px) { #call-controls { gap: 8px; } #call-controls .cbtn svg { width: 54px; height: 54px; padding: 15px; } }
</style>`);
// karnay belgisi
document.querySelector('symbol#i-mic')?.parentNode.insertAdjacentHTML('beforeend',
  '<symbol id="i-speaker" viewBox="0 0 24 24"><path fill="currentColor" d="M11.3 4.3a1 1 0 0 1 1.7.7v14a1 1 0 0 1-1.7.7L7.6 16H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h2.6l3.7-3.7Zm4.8 3.3a1 1 0 0 1 1.4 0 6.2 6.2 0 0 1 0 8.8 1 1 0 1 1-1.4-1.4 4.2 4.2 0 0 0 0-6 1 1 0 0 1 0-1.4Zm2.8-2.8a1 1 0 0 1 1.4 0 10.2 10.2 0 0 1 0 14.4 1 1 0 0 1-1.4-1.4 8.2 8.2 0 0 0 0-11.6 1 1 0 0 1 0-1.4Z"/></symbol>');

/* --- o'lchamlar keshi: rasm/video joyi oldindan ajratiladi, chat sakramaydi --- */
const Dims = {
  m: (() => { try { return new Map(JSON.parse(localStorage.getItem('birga_dims') || '[]')); } catch { return new Map(); } })(),
  t: null,
  key: (src) => { try { return new URL(src, location.href).pathname.split('/').pop(); } catch { return src; } },
  get(src) { return this.m.get(this.key(src)); },
  put(src, w, h) {
    if (!src || src.startsWith('blob:')) return;
    const k = this.key(src); const r = Math.round((w / h) * 1000) / 1000; if (this.m.get(k) === r) return;
    this.m.set(k, r); clearTimeout(this.t);
    this.t = setTimeout(() => { const a = [...this.m].slice(-600); store.set('birga_dims', JSON.stringify(a)); }, 1500);
  },
};
function ratioAttr(m, src) {
  let r = m.meta?.w && m.meta?.h ? m.meta.w / m.meta.h : Dims.get(src) || Dims.get(m.file || '');
  if (!r) r = m.type === 'video' ? 16 / 9 : 4 / 3; // taxminiy — yuklangach aniq o'lchamga o'tadi
  r = Math.max(0.5, Math.min(2.4, r));
  return ` style="aspect-ratio:${Math.round(r * 1000) / 1000}"`;
}

/* --- yuborilmagan xabar: qayta yuborish / o'chirish --- */
$('#messages').addEventListener('click', (e) => {
  const r = e.target.closest('[data-retry]'), d = e.target.closest('[data-discard]');
  if (!r && !d) return;
  e.stopImmediatePropagation();
  const m = S.outbox.get((r || d).dataset.retry || (r || d).dataset.discard); if (!m) return;
  if (r) { deliver(m); return; }
  S.outbox.delete(m.tempId); Outbox.del(m.tempId); dropPending(m);
}, true);

/* --- ko'rish oynasi + yuklab olish --- */
async function saveUrl(url, name) {
  try {
    const r = await fetch(url, { credentials: 'same-origin' }); if (!r.ok) throw 0;
    const blob = await r.blob();
    const ext = (blob.type.split('/')[1] || 'bin').split(';')[0].replace('jpeg', 'jpg').replace('quicktime', 'mov');
    const file = new File([blob], /\.\w{2,4}$/.test(name) ? name : `${name}.${ext}`, { type: blob.type });
    if (isTouch() && navigator.canShare?.({ files: [file] })) { try { await navigator.share({ files: [file] }); return; } catch (e) { if (e.name === 'AbortError') return; } }
    const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = file.name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch { window.open(url, '_blank'); }
}
const Viewer = { m: null, src: '', kind: '', name: '' };
function openViewer(kind, src, m = null, name = '') {
  stopPlayer?.();
  Object.assign(Viewer, { m, src, kind, name });
  $('#viewer-body').innerHTML = kind === 'image' ? `<img src="${esc(src)}" alt="">` : `<video src="${esc(src)}" controls autoplay playsinline></video>`;
  $('#viewer').classList.remove('hidden');
}
$('#viewer-close').insertAdjacentHTML('afterend', `<button class="icon-btn light" id="viewer-dl" title="${esc(t('download'))}">${icon('download')}</button>`);
$('#viewer-dl').addEventListener('click', (e) => {
  e.stopPropagation();
  const src = Viewer.src || $('#viewer-body img, #viewer-body video')?.src || ''; if (!src) return;
  if (Viewer.m?.file) Media.saveAs(Viewer.m); else saveUrl(src.split('#')[0], Viewer.name || 'Birga_' + Date.now());
});
// chatdagi rasm/video — ochilganda qaysi xabarligini eslab qolamiz (qurilmadagi nusxadan saqlanadi)
$('#messages').addEventListener('click', (e) => {
  const media = e.target.closest('[data-view]'); if (!media) return;
  const el = media.closest('.msg'); const m = el && msgOf(el);
  const src = (media.currentSrc || media.src).split('#')[0];
  Object.assign(Viewer, { m: m?.id ? m : null, src, kind: media.dataset.view, name: '' });
}, true);
new MutationObserver(() => { if ($('#viewer').classList.contains('hidden')) Object.assign(Viewer, { m: null, src: '', name: '' }); })
  .observe($('#viewer'), { attributes: true, attributeFilter: ['class'] });

/* --- profil: ismni o'zgartirish, rasmni ko'rish/yuklab olish --- */
function renameContact(u) {
  const cur = S.users.get(u.id) || u;
  const real = cur.realName || u.realName || u.name || '';
  modal(`<h3>${t('rename_contact')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <p class="rn-hint">${esc(t('rename_hint'))} · ${esc(t('real_name'))}: <b>${esc(real)}</b></p>
    <input class="field" id="rn-name" maxlength="64" value="${esc(ALIAS.get(u.id) || '')}" placeholder="${esc(real)}">
    <p class="err" id="rn-err"></p>
    <button class="btn-primary" id="rn-save">${t('save')}</button>
    ${ALIAS.has(u.id) ? `<button class="rn-reset" id="rn-reset">${t('reset_name')}</button>` : ''}`);
  const inp = $('#rn-name'); if (!isTouch()) inp.focus();
  const save = async (name) => {
    try {
      const r = await api(`/api/contacts/${u.id}/name`, { body: { name } });
      S.users.set(u.id, { ...(S.users.get(u.id) || u), name: real, contactName: r.contactName });
      closeModal(); toast(t('saved_ok'));
      renderChatList(); if (S.current) { renderHeader?.(); renderMessages(); }
      if (PP.user?.id === u.id && PP.el) renderProfile(PP.el, PP.user, PP.opts);
    } catch (e) { $('#rn-err').textContent = e.message; }
  };
  inp.onkeydown = (e) => { if (e.key === 'Enter') save(inp.value.trim()); };
  $('#rn-save').onclick = () => save(inp.value.trim());
  $('#rn-reset')?.addEventListener('click', () => save(''));
}
const renderProfileBase = renderProfile;
renderProfile = async function (el, user, opts = {}) {
  await renderProfileBase(el, user, opts);
  const u = PP.user; if (!u || PP.el !== el) return;
  const self = !!opts.self;
  if (!self) {
    if ('contactName' in u) S.users.set(u.id, { ...S.users.get(u.id), ...u });
    const al = ALIAS.get(u.id);
    if (al) el.querySelector('.pp-name').textContent = al;
  }
  const card = el.querySelector('.pp-card'); if (!card) return;
  let extra = '';
  if (!self && ALIAS.has(u.id)) extra += `<div class="info-row"><small>${t('real_name')}</small>${esc(u.realName || u.name)}</div>`;
  if (!self) extra += `<button class="info-row act" data-x="rename">${icon('pen')}${t('rename_contact')}</button>`;
  if (u.avatar) extra += `<button class="info-row act" data-x="dlphoto">${icon('download')}${t('dl_photo')}</button>`;
  card.insertAdjacentHTML(self ? 'beforeend' : 'afterbegin', extra);
  const fname = 'Birga_' + String(ALIAS.get(u.id) || u.name || 'photo').replace(/[^\p{L}\p{N}_-]+/gu, '_');
  card.addEventListener('click', (e) => {
    const x = e.target.closest('[data-x]')?.dataset.x;
    if (x === 'rename') renameContact(u);
    if (x === 'dlphoto') saveUrl(u.avatar, fname);
  });
  const cover = el.querySelector('.pp-cover');
  if (u.avatar && cover) {
    cover.classList.add('has-photo');
    cover.addEventListener('click', (e) => { if (e.target.closest('button, input, .pp-actions')) return; openViewer('image', u.avatar, null, fname); });
  }
};
// kontaktlarga qo'yilgan ismlarni oldindan yuklash
let aliasesLoaded = false;
async function loadAliases() {
  if (aliasesLoaded) return; aliasesLoaded = true;
  const list = await api('/api/contacts').catch(() => null);
  if (!list) { aliasesLoaded = false; return; }
  let any = false;
  list.forEach((u) => { if (u.contactName) any = true; S.users.set(u.id, { ...S.users.get(u.id), ...u }); });
  if (any) { renderChatList(); if (S.current) renderHeader?.(); }
}

/* --- qo'ng'iroq: karnay (ovozni kuchaytirish + baland dinamik) --- */
const Speaker = {
  on: false, fresh: true, nodes: null,
  init() {
    if ($('#c-speaker')) return;
    $('#c-end').insertAdjacentHTML('beforebegin', `<button class="cbtn" id="c-speaker">${icon('speaker')}<span>${t('speaker')}</span></button>`);
    $('#c-speaker').onclick = () => { ctx(); this.set(!this.on); };
  },
  paint() { const b = $('#c-speaker'); if (b) b.classList.toggle('on', this.on); },
  teardown() {
    if (!this.nodes) return;
    try { this.nodes.src.disconnect(); this.nodes.gain.disconnect(); this.nodes.comp.disconnect(); } catch {}
    this.nodes = null;
  },
  async route(on) { // mavjud bo'lsa — telefonning baland dinamigini tanlash
    try {
      const ra = $('#remote-audio');
      if (!ra.setSinkId || !navigator.mediaDevices?.enumerateDevices) return;
      const outs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audiooutput');
      const pick = on ? outs.find((d) => /speaker|динамик|громкоговор|karnay/i.test(d.label)) : outs.find((d) => d.deviceId === 'default');
      if (pick) { await ra.setSinkId(pick.deviceId).catch(() => {}); await audioCtx?.setSinkId?.(pick.deviceId).catch(() => {}); }
    } catch {}
  },
  async set(on) {
    this.on = on; this.paint();
    const ra = $('#remote-audio'); const st = ra.srcObject;
    this.teardown();
    // Karnay o'chiq — sokinroq (quloqqa tutib gaplashish kabi); yoqiq — eng baland
    ra.volume = 1; // karnay o'chiq bo'lsa ham to'liq ovoz (avval 0.4 edi — bir tomonda past eshitilardi)
    if (!on || !st || !st.getAudioTracks().length) { ra.muted = false; this.route(false); return; }
    try {
      const a = ctx(); if (a.state !== 'running') await a.resume().catch(() => {});
      if (a.state !== 'running') throw new Error('suspended');
      const src = a.createMediaStreamSource(st);
      const gain = a.createGain(); gain.gain.value = 4.5;
      const comp = a.createDynamicsCompressor(); // baland ovozda xirillamasligi uchun
      comp.threshold.value = -16; comp.knee.value = 10; comp.ratio.value = 6; comp.attack.value = 0.003; comp.release.value = 0.2;
      src.connect(gain); gain.connect(comp); comp.connect(a.destination);
      this.nodes = { src, gain, comp };
      ra.muted = true; // ovoz WebAudio orqali (kuchaytirilgan) chiqadi; element oqimni "tirik" ushlab turadi
      ra.play().catch(() => {});
    } catch { this.teardown(); ra.muted = false; ra.volume = 1; }
    this.route(true);
  },
  attach() { // yangi trek kelganda
    if (this.fresh) { this.fresh = false; this.on = !!Call.video; }
    this.set(this.on);
  },
  reset() { this.teardown(); this.on = false; this.fresh = true; this.paint(); const ra = $('#remote-audio'); if (ra) { ra.muted = false; ra.volume = 1; } },
};
Speaker.init();
{
  const baseReset = Call.reset.bind(Call), baseCleanup = Call.cleanup.bind(Call);
  Call.reset = function () { baseReset(); Speaker.reset(); };
  Call.cleanup = function () { Speaker.reset(); baseCleanup(); };
}
// qo'ng'iroq oynasidagi "Karnay" yozuvi tilga qarab
setInterval(() => { const sp = $('#c-speaker span'); if (sp && sp.textContent !== t('speaker')) sp.textContent = t('speaker'); }, 3000);

/* ======================= v6: reaksiyalar, qidiruv, qadash/arxiv, maxfiylik, akkauntni o'chirish, ovoz tezligi, rasmga chizish ======================= */
try {
  Object.assign(I18N.uz, { archive: 'Arxiv', to_archive: 'Arxivlash', unarchive: 'Arxivdan chiqarish', pin_chat: 'Tepaga qadash', unpin_chat: 'Qadashni olib tashlash',
    search_chat: 'Chatdan qidirish', no_results: 'Hech narsa topilmadi', privacy: 'Oxirgi faollik vaqti', seen_all: 'Hammaga ko‘rinadi', seen_hidden: 'Yashirilgan',
    privacy_on: 'Endi boshqalar sizni “yaqinda bo‘lgan” deb ko‘radi', privacy_off: 'Oxirgi faollik vaqtingiz yana ko‘rinadi',
    del_account: 'Akkauntni o‘chirish', del_word: 'O‘CHIRISH', del_title: 'Akkauntni butunlay o‘chirish',
    del_text: 'Profilingiz, ismingiz, rasmingiz, hikoyalaringiz, kontaktlaringiz va “Saqlangan xabarlar” butunlay o‘chiriladi. Guruh va kanallardan chiqasiz. Suhbatdoshlaringizda yozishmalar “O‘chirilgan akkaunt” nomi bilan qoladi. Buni qaytarib bo‘lmaydi.',
    del_type: 'Tasdiqlash uchun {w} deb yozing', del_btn: 'Butunlay o‘chirish', deleted_account: 'O‘chirilgan akkaunt', peer_deleted: 'Bu akkaunt o‘chirilgan',
    draw: 'Chizish', add_text: 'Matn', undo: 'Orqaga', done: 'Tayyor', text_ph: 'Matn yozing…', edit_photo: 'Tahrirlash', pin_limit: 'Ko‘pi bilan 5 ta chatni qadash mumkin' });
  Object.assign(I18N.ru, { archive: 'Архив', to_archive: 'В архив', unarchive: 'Вернуть из архива', pin_chat: 'Закрепить', unpin_chat: 'Открепить',
    search_chat: 'Поиск в чате', no_results: 'Ничего не найдено', privacy: 'Время последнего визита', seen_all: 'Видят все', seen_hidden: 'Скрыто',
    privacy_on: 'Теперь другие видят «был(а) недавно»', privacy_off: 'Время последнего визита снова видно',
    del_account: 'Удалить аккаунт', del_word: 'УДАЛИТЬ', del_title: 'Удалить аккаунт навсегда',
    del_text: 'Профиль, имя, фото, истории, контакты и «Избранное» будут удалены навсегда. Вы выйдете из групп и каналов. У собеседников переписка останется от «Удалённого аккаунта». Это нельзя отменить.',
    del_type: 'Для подтверждения напишите {w}', del_btn: 'Удалить навсегда', deleted_account: 'Удалённый аккаунт', peer_deleted: 'Этот аккаунт удалён',
    draw: 'Рисовать', add_text: 'Текст', undo: 'Отменить', done: 'Готово', text_ph: 'Введите текст…', edit_photo: 'Изменить', pin_limit: 'Можно закрепить не более 5 чатов' });
  Object.assign(I18N.en, { archive: 'Archive', to_archive: 'Archive', unarchive: 'Unarchive', pin_chat: 'Pin', unpin_chat: 'Unpin',
    search_chat: 'Search in chat', no_results: 'Nothing found', privacy: 'Last seen', seen_all: 'Everybody', seen_hidden: 'Hidden',
    privacy_on: 'Others now see “last seen recently”', privacy_off: 'Your last seen time is visible again',
    del_account: 'Delete account', del_word: 'DELETE', del_title: 'Delete account permanently',
    del_text: 'Your profile, name, photo, stories, contacts and Saved Messages will be deleted forever. You will leave all groups and channels. Your chats will remain for others as “Deleted Account”. This cannot be undone.',
    del_type: 'Type {w} to confirm', del_btn: 'Delete forever', deleted_account: 'Deleted Account', peer_deleted: 'This account was deleted',
    draw: 'Draw', add_text: 'Text', undo: 'Undo', done: 'Done', text_ph: 'Type text…', edit_photo: 'Edit', pin_limit: 'You can pin up to 5 chats' });
} catch {}
document.querySelector('symbol#i-mic')?.parentNode.insertAdjacentHTML('beforeend',
  '<symbol id="i-archive" viewBox="0 0 24 24"><path fill="currentColor" d="M4 3h16a2 2 0 0 1 2 2v2a2 2 0 0 1-1 1.7V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8.7A2 2 0 0 1 2 7V5a2 2 0 0 1 2-2Zm1 6v10h14V9H5Zm-1-4v2h16V5H4Zm5 6h6a1 1 0 1 1 0 2H9a1 1 0 1 1 0-2Z"/></symbol>' +
  '<symbol id="i-pin" viewBox="0 0 24 24"><path fill="currentColor" d="M15.6 2.6a1 1 0 0 1 1.4 0l4.4 4.4a1 1 0 0 1-.3 1.6l-2.8 1.3-3 3 .4 3.6a1 1 0 0 1-.3.8l-1.4 1.4a1 1 0 0 1-1.4 0L9.5 15.5l-5.8 5.8a1 1 0 0 1-1.4-1.4l5.8-5.8-3.2-3.2a1 1 0 0 1 0-1.4L6.3 8.1a1 1 0 0 1 .8-.3l3.6.4 3-3 1.3-2.8a1 1 0 0 1 .6-.5Z"/></symbol>' +
  '<symbol id="i-brush" viewBox="0 0 24 24"><path fill="currentColor" d="M20.7 3.3a1 1 0 0 1 0 1.4l-9 9-2.4-2.4 9-9a1.7 1.7 0 0 1 2.4 1ZM7.5 13.2a3 3 0 0 1 3.3 3.3c-.2 2.3-2.1 4.5-6.8 4.5a.9.9 0 0 1-.7-1.4c.8-1.1.9-2 1-3 .2-1.7 1.4-3.1 3.2-3.4Z"/></symbol>' +
  '<symbol id="i-undo" viewBox="0 0 24 24"><path fill="currentColor" d="M9.7 4.3a1 1 0 0 1 0 1.4L7.4 8H14a6 6 0 0 1 0 12h-3a1 1 0 1 1 0-2h3a4 4 0 0 0 0-8H7.4l2.3 2.3a1 1 0 0 1-1.4 1.4l-4-4a1 1 0 0 1 0-1.4l4-4a1 1 0 0 1 1.4 0Z"/></symbol>' +
  '<symbol id="i-up" viewBox="0 0 24 24"><path fill="currentColor" d="M12 7.6 5.7 13.9a1 1 0 0 0 1.4 1.4L12 10.4l4.9 4.9a1 1 0 0 0 1.4-1.4L12 7.6Z"/></symbol>' +
  '<symbol id="i-down" viewBox="0 0 24 24"><path fill="currentColor" d="M12 16.4 5.7 10.1a1 1 0 0 1 1.4-1.4l4.9 4.9 4.9-4.9a1 1 0 0 1 1.4 1.4L12 16.4Z"/></symbol>');

document.head.insertAdjacentHTML('beforeend', `<style id="birga-v6">
.msg-fail-wrap.gap { margin-top: 6px; }
.msg-fail-wrap > .msg.gap { margin-top: 0; }
.reacts { display: flex; flex-wrap: wrap; gap: 4px; margin: 3px 2px 1px; }
.reacts .rx { display: inline-flex; align-items: center; gap: 4px; height: 26px; padding: 0 9px 0 7px; border-radius: 13px; background: var(--panel); box-shadow: 0 1px 2px rgba(0,0,0,.08); font-size: 15px; line-height: 1; border: 1px solid var(--line); }
.reacts .rx b { font-size: 12.5px; font-weight: 700; color: var(--muted); }
.reacts .rx.me { background: var(--blue, #1F6BFF); border-color: transparent; }
.reacts .rx.me b { color: #fff; }
.rx-bar { display: flex; gap: 2px; padding: 2px 2px 6px; margin-bottom: 4px; border-bottom: 1px solid var(--line); overflow-x: auto; scrollbar-width: none; max-width: min(92vw, 340px); }
.ctx .rx-bar button { width: 38px; height: 38px; padding: 0; flex: none; justify-content: center; font-size: 22px; border-radius: 50%; transition: transform .1s; }
.ctx .rx-bar button:active { transform: scale(1.25); }
.ctx .rx-bar button.me { background: var(--hover); }
.rx-pop { animation: rxPop .35s ease; }
@keyframes rxPop { 0% { transform: scale(.6); } 60% { transform: scale(1.2); } 100% { transform: scale(1); } }
.vbody { position: relative; }
.vspeed { position: absolute; right: 0; bottom: -1px; font-size: 11px; font-weight: 800; padding: 1px 6px; border-radius: 8px; background: rgba(127,127,127,.18); color: inherit; line-height: 16px; }
.msg.out .vspeed { background: rgba(255,255,255,.25); }
.arch-row .arch-av { background: var(--panel-2, #E8EEF6); color: var(--muted); display: grid; place-items: center; }
.arch-row .arch-av svg { width: 26px; height: 26px; }
.arch-head { display: flex; align-items: center; gap: 12px; padding: 12px 16px; cursor: pointer; font-size: 16px; border-bottom: 1px solid var(--line); }
.arch-head svg { width: 22px; height: 22px; }
.arch-head small { margin-left: auto; color: var(--muted); }
.ci-time .pin-ic { width: 14px; height: 14px; color: var(--muted); margin-right: 4px; vertical-align: -2px; }
.chat-find { position: absolute; inset: 0; display: flex; align-items: center; gap: 4px; padding: 8px 10px; background: var(--panel); z-index: 3; }
.chat-find input { flex: 1; min-width: 0; height: 40px; border-radius: 20px; padding: 0 14px; background: var(--panel-2, rgba(127,127,127,.1)); border: 0; font: inherit; color: inherit; outline: none; }
.chat-find .cf-n { font-size: 13px; color: var(--muted); min-width: 44px; text-align: center; white-space: nowrap; }
.chat-head { position: relative; }
.msg.hit .bubble { box-shadow: 0 0 0 3px rgba(31,107,255,.45); }
mark.hl { background: #FFE066; color: #000; border-radius: 3px; padding: 0 1px; }
.pv-item { position: relative; padding: 0 !important; }
.pv-item img { width: 100%; height: 100%; object-fit: cover; display: block; }
.pv-edit { position: absolute; right: 6px; bottom: 6px; width: 32px; height: 32px; border-radius: 50%; background: rgba(0,0,0,.55); color: #fff; display: grid; place-items: center; }
.pv-edit svg { width: 18px; height: 18px; }
.ped { position: fixed; inset: 0; z-index: 95; background: #000; display: flex; flex-direction: column; touch-action: none; }
.ped-top, .ped-bot { display: flex; align-items: center; gap: 8px; padding: 10px 12px; color: #fff; }
.ped-top { padding-top: calc(10px + env(safe-area-inset-top)); }
.ped-bot { padding-bottom: calc(12px + env(safe-area-inset-bottom)); flex-wrap: wrap; justify-content: center; }
.ped-top button, .ped-bot button.tool { height: 40px; min-width: 40px; padding: 0 12px; border-radius: 20px; background: rgba(255,255,255,.14); color: #fff; font-weight: 700; display: inline-flex; align-items: center; gap: 6px; }
.ped-top button svg, .ped-bot button svg { width: 20px; height: 20px; }
.ped-top .grow { flex: 1; }
.ped-top .ped-done { background: var(--blue, #1F6BFF); }
.ped button.on { background: #fff; color: #000; }
.ped-stage { flex: 1; min-height: 0; display: grid; place-items: center; position: relative; overflow: hidden; }
.ped-stage canvas { max-width: 100%; max-height: 100%; touch-action: none; }
.ped-colors { display: flex; gap: 8px; }
.ped-colors i { width: 26px; height: 26px; border-radius: 50%; border: 2px solid rgba(255,255,255,.7); cursor: pointer; }
.ped-colors i.on { outline: 3px solid #fff; outline-offset: 2px; }
.ped-text { position: absolute; left: 50%; top: 40%; transform: translate(-50%, -50%); width: min(86%, 420px); }
.ped-text input { width: 100%; height: 48px; border-radius: 12px; border: 0; padding: 0 14px; font: 600 18px inherit; text-align: center; }
</style>`);

/* --- reaksiyalar --- */
const REACTS = ['👍', '❤️', '😂', '😮', '😢', '🙏', '🔥', '👏', '🎉', '😡'];
function myReaction(m) { for (const [e, ids] of Object.entries(m.reactions || {})) if (ids.includes(S.me.id)) return e; return null; }
function reactsHTML(m) {
  const ent = Object.entries(m.reactions || {}).filter(([, ids]) => ids.length).sort((a, b) => b[1].length - a[1].length);
  if (!ent.length) return '';
  return `<div class="reacts">${ent.map(([e, ids]) => `<button class="rx${ids.includes(S.me.id) ? ' me' : ''}" data-rx="${e}" data-mid="${m.id}" title="${esc(ids.map((id) => (id === S.me.id ? t('you') : S.users.get(id)?.name || '')).join(', '))}">${e}<b>${ids.length}</b></button>`).join('')}</div>`;
}
function findMsg(id, chatId) { const arr = chatId ? S.msgs.get(chatId) : [...S.msgs.values()].flat(); return arr?.find((x) => x.id === id); }
function react(m, emoji) {
  if (!m?.id || !S.socket) return;
  // darhol ko'rsatamiz, server tasdiqlaydi
  const r = {}; let toggledOff = false;
  for (const [e, ids] of Object.entries(m.reactions || {})) { const rest = ids.filter((x) => x !== S.me.id); if (e === emoji && rest.length !== ids.length) toggledOff = true; if (rest.length) r[e] = rest; }
  if (!toggledOff) r[emoji] = [...(r[emoji] || []), S.me.id];
  m.reactions = r; S.lastReact = { id: m.id, e: emoji };
  if (S.current === m.chat_id) renderMessages();
  navigator.vibrate?.(10);
  S.socket.emit('message:react', { id: m.id, emoji });
}
function onReactions({ id, chatId, reactions, by }) {
  const m = findMsg(id, chatId); if (!m) return;
  m.reactions = reactions;
  if (by !== S.me.id) S.lastReact = { id, e: Object.keys(reactions).find((e) => reactions[e].includes(by)) };
  if (S.current === chatId) renderMessages();
}
// yangi reaksiya kichik "sakrash" animatsiyasi
new MutationObserver(() => {
  const lr = S.lastReact; if (!lr) return; S.lastReact = null;
  const b = document.querySelector(`.rx[data-mid="${lr.id}"][data-rx="${lr.e}"]`); if (b) b.classList.add('rx-pop');
}).observe($('#messages'), { childList: true });
$('#ctx').addEventListener('click', (e) => {
  const r = e.target.closest('[data-r]'); if (!r) return;
  e.stopImmediatePropagation(); $('#ctx').classList.add('hidden');
  react(S.ctxMsg, r.dataset.r);
}, true);
$('#messages').addEventListener('click', (e) => {
  const sp = e.target.closest('.vspeed');
  if (sp) { e.stopImmediatePropagation(); setVoiceRate(); return; }
  const rx = e.target.closest('[data-rx]'); if (!rx) return;
  e.stopImmediatePropagation();
  react(findMsg(+rx.dataset.mid, S.current), rx.dataset.rx);
}, true);
// ikki marta bosish — ❤️
$('#messages').addEventListener('dblclick', (e) => {
  if (e.target.closest('[data-view], .voice, .round-msg, a, button, .reacts')) return;
  const el = e.target.closest('.msg'); const m = el && msgOf(el);
  if (!m || !m.id || m.deleted || m.type === 'service' || m.type === 'call') return;
  window.getSelection?.()?.removeAllRanges?.();
  if (myReaction(m) !== '❤️') react(m, '❤️');
});

/* --- ovozli xabar tezligi: 1x → 1.5x → 2x --- */
const RATES = [1, 1.5, 2];
function voiceRate() { const r = Number(store.get('birga_vrate')); return RATES.includes(r) ? r : 1; }
const fmtRate = (r) => (r === 1 ? '1x' : r + 'x');
function setVoiceRate() {
  const r = RATES[(RATES.indexOf(voiceRate()) + 1) % RATES.length];
  store.set('birga_vrate', String(r));
  if (player?.audio) { player.audio.defaultPlaybackRate = r; player.audio.playbackRate = r; }
  $$('.vspeed').forEach((b) => (b.textContent = fmtRate(r)));
}

/* --- chatni qadash / arxivlash --- */
async function chatFlag(chatId, kind, on) {
  try {
    const c = await api(`/api/chats/${chatId}/${kind}`, { body: { on } });
    const old = S.chats.get(chatId); S.chats.set(chatId, { ...old, pinned: c.pinned, archived: c.archived });
    if (kind === 'archive' && on && S.current === chatId && matchMedia('(max-width:760px)').matches) closeChat();
    renderChatList();
  } catch (e) { toast(e.message); }
}

/* --- chat ichida qidiruv --- */
const Find = { res: [], i: -1, q: '', t: null };
$('#btn-audio-call').insertAdjacentHTML('beforebegin', `<button class="icon-btn" id="btn-find" title="${esc(t('search_chat'))}">${icon('search')}</button>`);
$('#chat-head').insertAdjacentHTML('beforeend', `<div class="chat-find hidden" id="chat-find">
  <button class="icon-btn" id="cf-close">${icon('back')}</button>
  <input id="cf-q" type="search" autocomplete="off" enterkeyhint="search">
  <span class="cf-n" id="cf-n"></span>
  <button class="icon-btn" id="cf-up">${icon('up')}</button><button class="icon-btn" id="cf-down">${icon('down')}</button></div>`);
function openFind() { $('#cf-q').placeholder = t('search_chat'); $('#chat-find').classList.remove('hidden'); $('#cf-q').value = ''; $('#cf-n').textContent = ''; Object.assign(Find, { res: [], i: -1, q: '' }); setTimeout(() => $('#cf-q').focus(), 50); }
function closeFind() { $('#chat-find').classList.add('hidden'); Object.assign(Find, { res: [], i: -1, q: '' }); S.hl = ''; $$('.msg.hit').forEach((x) => x.classList.remove('hit')); if (S.current) renderMessages(); }
$('#btn-find').onclick = openFind;
$('#cf-close').onclick = closeFind;
$('#cf-q').addEventListener('input', () => { clearTimeout(Find.t); Find.t = setTimeout(runFind, 350); });
$('#cf-q').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); if (Find.q !== $('#cf-q').value.trim()) runFind(); else stepFind(1); } if (e.key === 'Escape') closeFind(); });
$('#cf-up').onclick = () => stepFind(1);   // eskiroq
$('#cf-down').onclick = () => stepFind(-1); // yangiroq
async function runFind() {
  const q = $('#cf-q').value.trim(); Find.q = q; S.hl = q.length >= 2 ? q : '';
  if (q.length < 2) { Find.res = []; $('#cf-n').textContent = ''; renderMessages(); return; }
  const chatId = S.current;
  const res = await api(`/api/chats/${chatId}/search?q=${encodeURIComponent(q)}`).catch(() => []);
  if (Find.q !== q || S.current !== chatId) return;
  Find.res = res; Find.i = res.length ? 0 : -1;
  if (!res.length) { $('#cf-n').textContent = '0'; toast(t('no_results')); renderMessages(); return; }
  gotoFind();
}
function stepFind(d) { if (!Find.res.length) return; Find.i = Math.max(0, Math.min(Find.res.length - 1, Find.i + d)); gotoFind(); }
async function gotoFind() {
  const r = Find.res[Find.i]; if (!r) return;
  $('#cf-n').textContent = `${Find.i + 1}/${Find.res.length}`;
  await jumpTo(r.id);
}
async function jumpTo(id) {
  const chatId = S.current; let arr = S.msgs.get(chatId) || [];
  if (!arr.some((m) => m.id === id)) {
    const list = await api(`/api/chats/${chatId}/messages?around=${id}`).catch(() => null);
    if (!list || S.current !== chatId) return;
    const pending = [...S.outbox.values()].filter((m) => m.chat_id === chatId);
    S.msgs.set(chatId, [...list, ...pending]); (S.noMore ||= {})[chatId] = false; Media.track(list);
  }
  S.stick = false; renderMessages();
  const el = $(`.msg[data-id="${id}"]`); if (!el) return;
  $$('.msg.hit').forEach((x) => x.classList.remove('hit'));
  el.classList.add('hit'); el.scrollIntoView({ block: 'center' });
  setTimeout(() => el.classList.remove('hit'), 2200);
}
// topilgan so'zni sariq bilan belgilash
{
  const baseLinkify = linkify;
  linkify = function (txt) {
    const h = baseLinkify(txt); const q = S.hl; if (!q) return h;
    const rx = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'), 'gi');
    return h.split(/(<[^>]+>)/).map((part) => (part.startsWith('<') ? part : part.replace(rx, (x) => `<mark class="hl">${x}</mark>`))).join('');
  };
}
{ const baseOpen = openChat; openChat = async function (id) { if (S.current !== id && !$('#chat-find').classList.contains('hidden')) closeFind(); return baseOpen(id); }; }

/* --- o'chirilgan akkaunt --- */
{
  const baseSet = AliasMap.prototype.set;
  AliasMap.prototype.set = function (id, u) { if (u && typeof u === 'object' && u.deleted) u = { ...u, name: t('deleted_account'), avatar: null, contactName: null }; return baseSet.call(this, id, u); };
  const baseOpen = openChat;
  openChat = async function (id) {
    const r = await baseOpen(id);
    const c = S.chats.get(id); const p = c?.type === 'private' && !c.self && (S.users.get(c.peer?.id) || c.peer);
    if (p?.deleted && S.current === id) {
      $('#composer').classList.add('hidden'); $('#btn-audio-call').classList.add('hidden'); $('#btn-video-call').classList.add('hidden');
      $('#channel-bar').classList.remove('hidden'); $('#channel-bar').innerHTML = `<span class="muted-note">${esc(t('peer_deleted'))}</span>`;
    }
    return r;
  };
}

{ const baseLS = lastSeen; lastSeen = function (u) { return u?.deleted ? '' : baseLS(u); }; }
/* --- sozlamalar: maxfiylik va akkauntni o'chirish --- */
{
  const g = $('[data-set="storage"]')?.parentElement;
  g?.insertAdjacentHTML('beforeend', `<button class="row-btn" id="set-privacy"><span class="ri c2"><svg><use href="#i-eye"/></svg></span><span><span data-t6="privacy"></span><small id="set-privacy-v"></small></span></button>`);
  $('[data-set="logout"]')?.insertAdjacentHTML('afterend', `<button class="row-btn danger" id="set-delacc"><span class="ri c7"><svg><use href="#i-trash"/></svg></span><span data-t6="del_account"></span></button>`);
  const paint = () => {
    $$('[data-t6]').forEach((x) => (x.textContent = t(x.dataset.t6)));
    const v = $('#set-privacy-v'); if (v && S.me) { const pv = S.me.priv || { seen: S.me.hide_seen ? 'nobody' : 'all', story: 'all' }; v.textContent = `${t('pv_seen')}: ${t('pv_' + pv.seen)} · ${t('pv_story')}: ${t('pv_' + pv.story)}`; }
  };
  const baseRS = renderSettings; renderSettings = function () { baseRS(); paint(); };
  setTimeout(paint, 0);
  $('#set-privacy').onclick = () => Privacy.open().catch((e) => toast(e.message));
  window.__privPaint = paint;
  $('#set-delacc').onclick = () => {
    const w = t('del_word');
    modal(`<h3>${t('del_title')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <p class="rn-hint" style="line-height:1.45">${esc(t('del_text'))}</p>
      <p class="rn-hint"><b>${esc(t('del_type', { w }))}</b></p>
      <input class="field" id="da-w" autocomplete="off" autocapitalize="characters" placeholder="${esc(w)}">
      <p class="err" id="da-err"></p>
      <button class="btn-primary" id="da-go" disabled style="background:var(--danger,#E5484D);box-shadow:none">${t('del_btn')}</button>`);
    const inp = $('#da-w'), go = $('#da-go');
    const norm = (x) => x.trim().toUpperCase().replace(/[ʻʼ‘’'`]/g, '');
    inp.oninput = () => (go.disabled = norm(inp.value) !== norm(w));
    go.onclick = async () => {
      go.disabled = true;
      try { await api('/api/me/delete', { body: { confirm: 'DELETE' } }); closeModal(); try { await idb('del', 'ob-index'); } catch {} logout(true); }
      catch (e) { $('#da-err').textContent = e.message; go.disabled = false; }
    };
  };
}

/* --- rasmga chizish va matn yozish (yuborishdan oldin) --- */
function photoEditor(file) {
  return new Promise(async (resolve) => {
    let bmp; try { bmp = await createImageBitmap(file); } catch { return resolve(null); }
    const k = Math.min(1, 2048 / Math.max(bmp.width, bmp.height));
    const W = Math.round(bmp.width * k), H = Math.round(bmp.height * k);
    const COLORS = ['#FFFFFF', '#000000', '#E5484D', '#F59E0B', '#22C55E', '#1F6BFF', '#C04BD8'];
    const ops = []; let color = '#E5484D', mode = 'draw', cur = null, drag = null;
    const wrap = document.createElement('div'); wrap.className = 'ped';
    wrap.innerHTML = `<div class="ped-top"><button data-p="cancel">${icon('close')}</button><span class="grow"></span>
        <button data-p="undo">${icon('undo')}</button><button data-p="done" class="ped-done">${icon('check')}${esc(t('done'))}</button></div>
      <div class="ped-stage"><canvas></canvas></div>
      <div class="ped-bot"><button class="tool on" data-p="draw">${icon('brush')}${esc(t('draw'))}</button><button class="tool" data-p="text">Aa ${esc(t('add_text'))}</button>
        <div class="ped-colors">${COLORS.map((c) => `<i data-c="${c}" style="background:${c}" class="${c === color ? 'on' : ''}"></i>`).join('')}</div></div>`;
    document.body.appendChild(wrap);
    const cv = wrap.querySelector('canvas'); cv.width = W; cv.height = H; const g = cv.getContext('2d');
    const lw = Math.max(4, Math.round(Math.max(W, H) / 160)), fs = Math.max(28, Math.round(Math.max(W, H) / 16));
    const draw = () => {
      g.drawImage(bmp, 0, 0, W, H);
      for (const o of ops) {
        if (o.type === 'line') { g.strokeStyle = o.color; g.lineWidth = lw; g.lineCap = g.lineJoin = 'round'; g.beginPath(); o.pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); if (o.pts.length === 1) g.lineTo(o.pts[0][0] + 0.1, o.pts[0][1]); g.stroke(); }
        else {
          g.font = `800 ${fs}px system-ui, sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle';
          const light = ['#FFFFFF', '#F59E0B', '#22C55E'].includes(o.color);
          g.lineWidth = Math.max(3, fs / 9); g.strokeStyle = light ? 'rgba(0,0,0,.65)' : 'rgba(255,255,255,.85)'; g.strokeText(o.text, o.x, o.y);
          g.fillStyle = o.color; g.fillText(o.text, o.x, o.y);
        }
      }
    };
    draw();
    const pt = (e) => { const r = cv.getBoundingClientRect(); return [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H]; };
    const hitText = ([x, y]) => { g.font = `800 ${fs}px system-ui, sans-serif`; for (let i = ops.length - 1; i >= 0; i--) { const o = ops[i]; if (o.type !== 'text') continue; const w = g.measureText(o.text).width / 2 + 20; if (Math.abs(x - o.x) < w && Math.abs(y - o.y) < fs * 0.8) return o; } return null; };
    cv.addEventListener('pointerdown', (e) => {
      e.preventDefault(); cv.setPointerCapture(e.pointerId); const p = pt(e);
      const tx = hitText(p); if (tx) { drag = { o: tx, dx: tx.x - p[0], dy: tx.y - p[1] }; return; }
      if (mode === 'draw') { cur = { type: 'line', color, pts: [p] }; ops.push(cur); draw(); }
    });
    cv.addEventListener('pointermove', (e) => {
      if (drag) { const p = pt(e); drag.o.x = p[0] + drag.dx; drag.o.y = p[1] + drag.dy; draw(); return; }
      if (cur) { cur.pts.push(pt(e)); draw(); }
    });
    const up = () => { cur = null; drag = null; };
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
    const askText = () => {
      const box = document.createElement('div'); box.className = 'ped-text'; box.innerHTML = `<input maxlength="80" placeholder="${esc(t('text_ph'))}">`;
      wrap.querySelector('.ped-stage').appendChild(box); const inp = box.querySelector('input'); inp.focus();
      let fired = false;
      const fin = () => { if (fired) return; fired = true; const v = inp.value.trim(); box.remove(); if (v) { ops.push({ type: 'text', text: v, color, x: W / 2, y: H / 2 }); draw(); } setMode('draw'); };
      inp.onkeydown = (e) => { if (e.key === 'Enter') fin(); if (e.key === 'Escape') { fired = true; box.remove(); setMode('draw'); } };
      inp.onblur = fin;
    };
    const setMode = (m) => { mode = m; wrap.querySelectorAll('[data-p="draw"],[data-p="text"]').forEach((b) => b.classList.toggle('on', b.dataset.p === m)); };
    const close = (v) => { wrap.remove(); bmp.close?.(); resolve(v); };
    wrap.addEventListener('click', async (e) => {
      const c = e.target.closest('[data-c]');
      if (c) { color = c.dataset.c; wrap.querySelectorAll('[data-c]').forEach((x) => x.classList.toggle('on', x === c)); return; }
      const a = e.target.closest('[data-p]')?.dataset.p; if (!a) return;
      if (a === 'cancel') close(null);
      if (a === 'undo') { ops.pop(); draw(); }
      if (a === 'draw') setMode('draw');
      if (a === 'text') { setMode('text'); askText(); }
      if (a === 'done') {
        if (!ops.length) return close(null);
        const b = await new Promise((r) => cv.toBlob(r, 'image/jpeg', 0.9));
        close(b ? new File([b], (file.name || 'photo').replace(/\.\w+$/, '') + '-edit.jpg', { type: 'image/jpeg' }) : null);
      }
    });
  });
}

/* ======================= v7: BIRGA XARITA (OpenStreetMap + MapLibre, 3D, qidiruv, yo'nalish, navigatsiya) ======================= */
try {
  Object.assign(I18N.uz, { map: 'Xarita', map_search: 'Manzil yoki joy qidirish', my_location: 'Mening joylashuvim', dropped_pin: 'Belgilangan joy', route: 'Yo‘nalish',
    send_chat: 'Chatga yuborish', copy_coords: 'Koordinata', share: 'Ulashish', m_car: 'Mashina', m_foot: 'Piyoda', m_bike: 'Velosiped', start_nav: 'Boshlash', steps: 'Qadamlar',
    end_nav: 'Tugatish', from_where: 'Qayerdan', to_where: 'Qayerga', choose_point: 'Joyni qidiring yoki xaritani bosib turing', no_route: 'Yo‘nalish topilmadi', map_fail: 'Xarita xizmatiga ulanib bo‘lmadi',
    loc_denied: 'Joylashuvga ruxsat bering (brauzer/telefon sozlamalarida)', arrived: 'Manzilga yetib keldingiz!', rerouting: 'Yo‘nalish qayta hisoblanmoqda…', fastest: 'Eng tez', location: 'Joylashuv',
    open_map: 'Xaritada ochish', loc_sent: 'Joylashuv yuborildi', layer_map: 'Sxema', layer_sat: 'Sputnik', min: 'daq', hour: 'soat', km: 'km', m: 'm', choose_chat: 'Qaysi chatga?', eta: 'Yetib borish' });
  Object.assign(I18N.ru, { map: 'Карта', map_search: 'Поиск адреса или места', my_location: 'Моё местоположение', dropped_pin: 'Отмеченное место', route: 'Маршрут',
    send_chat: 'Отправить в чат', copy_coords: 'Координаты', share: 'Поделиться', m_car: 'Авто', m_foot: 'Пешком', m_bike: 'Велосипед', start_nav: 'Поехали', steps: 'Шаги',
    end_nav: 'Завершить', from_where: 'Откуда', to_where: 'Куда', choose_point: 'Найдите место или зажмите точку на карте', no_route: 'Маршрут не найден', map_fail: 'Не удалось подключиться к картам',
    loc_denied: 'Разрешите доступ к геопозиции в настройках', arrived: 'Вы прибыли!', rerouting: 'Перестраиваем маршрут…', fastest: 'Быстрее всего', location: 'Геопозиция',
    open_map: 'Открыть на карте', loc_sent: 'Геопозиция отправлена', layer_map: 'Схема', layer_sat: 'Спутник', min: 'мин', hour: 'ч', km: 'км', m: 'м', choose_chat: 'В какой чат?', eta: 'Прибытие' });
  Object.assign(I18N.en, { map: 'Map', map_search: 'Search address or place', my_location: 'My location', dropped_pin: 'Dropped pin', route: 'Directions',
    send_chat: 'Send to chat', copy_coords: 'Coordinates', share: 'Share', m_car: 'Car', m_foot: 'Walk', m_bike: 'Bike', start_nav: 'Start', steps: 'Steps',
    end_nav: 'End', from_where: 'From', to_where: 'To', choose_point: 'Search a place or long-press the map', no_route: 'No route found', map_fail: 'Could not reach map services',
    loc_denied: 'Allow location access in settings', arrived: 'You have arrived!', rerouting: 'Rerouting…', fastest: 'Fastest', location: 'Location',
    open_map: 'Open in map', loc_sent: 'Location sent', layer_map: 'Map', layer_sat: 'Satellite', min: 'min', hour: 'h', km: 'km', m: 'm', choose_chat: 'Send to which chat?', eta: 'Arrival' });
} catch {}
document.querySelector('symbol#i-mic')?.parentNode.insertAdjacentHTML('beforeend',
  '<symbol id="i-map" viewBox="0 0 24 24"><path fill="currentColor" d="M9 3.2a1 1 0 0 1 .7 0L15 5.4l5.6-2.2A1 1 0 0 1 22 4v14a1 1 0 0 1-.6.9l-6 2.4a1 1 0 0 1-.7 0L9.4 19l-5.8 2.3A1 1 0 0 1 2 20.4V6.4a1 1 0 0 1 .6-.9l6-2.3h.4ZM10 5.5v11.9l4 1.6V7.1l-4-1.6Zm-2 0L4 7.1v11.8l4-1.6V5.5Zm8 1.6v11.8l4-1.6V5.5l-4 1.6Z"/></symbol>' +
  '<symbol id="i-locate" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2a1 1 0 0 1 1 1v1.1A8 8 0 0 1 19.9 11H21a1 1 0 1 1 0 2h-1.1A8 8 0 0 1 13 19.9V21a1 1 0 1 1-2 0v-1.1A8 8 0 0 1 4.1 13H3a1 1 0 1 1 0-2h1.1A8 8 0 0 1 11 4.1V3a1 1 0 0 1 1-1Zm0 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12Zm0 3a3 3 0 1 1 0 6 3 3 0 0 1 0-6Z"/></symbol>' +
  '<symbol id="i-route" viewBox="0 0 24 24"><path fill="currentColor" d="M6 3a3 3 0 0 1 1 5.8V14a3 3 0 0 0 3 3h3.2A3 3 0 1 1 13 19h-3a5 5 0 0 1-5-5V8.8A3 3 0 0 1 6 3Zm11 0a1 1 0 0 1 .7.3l3 3a1 1 0 0 1 0 1.4l-3 3a1 1 0 0 1-1.4-1.4L17.6 8H14a1 1 0 0 0-1 1v3a1 1 0 1 1-2 0V9a3 3 0 0 1 3-3h3.6l-1.3-1.3A1 1 0 0 1 17 3Z"/></symbol>' +
  '<symbol id="i-pinpt" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2a7 7 0 0 1 7 7c0 4.8-5.3 11.2-6.3 12.4a1 1 0 0 1-1.4 0C10.3 20.2 5 13.8 5 9a7 7 0 0 1 7-7Zm0 4.3a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4Z"/></symbol>' +
  '<symbol id="i-layers" viewBox="0 0 24 24"><path fill="currentColor" d="M11.6 2.1a1 1 0 0 1 .8 0l9 4.5a1 1 0 0 1 0 1.8l-9 4.5a1 1 0 0 1-.8 0l-9-4.5a1 1 0 0 1 0-1.8l9-4.5Zm-8 9.5 8.4 4.2 8.4-4.2 1 .5a1 1 0 0 1 0 1.8l-9 4.5a1 1 0 0 1-.8 0l-9-4.5a1 1 0 0 1 0-1.8l1-.5Zm0 4 8.4 4.2 8.4-4.2 1 .5a1 1 0 0 1 0 1.8l-9 4.5a1 1 0 0 1-.8 0l-9-4.5a1 1 0 0 1 0-1.8l1-.5Z"/></symbol>' +
  '<symbol id="i-swap" viewBox="0 0 24 24"><path fill="currentColor" d="M7.3 3.3a1 1 0 0 1 1.4 0l3 3a1 1 0 0 1-1.4 1.4L9 6.4V17a1 1 0 1 1-2 0V6.4L5.7 7.7a1 1 0 0 1-1.4-1.4l3-3ZM16 6a1 1 0 0 1 1 1v10.6l1.3-1.3a1 1 0 0 1 1.4 1.4l-3 3a1 1 0 0 1-1.4 0l-3-3a1 1 0 0 1 1.4-1.4l1.3 1.3V7a1 1 0 0 1 1-1Z"/></symbol>' +
  '<symbol id="i-car" viewBox="0 0 24 24"><path fill="currentColor" d="M7.4 4h9.2a2 2 0 0 1 1.9 1.4L20 10h.5a1.5 1.5 0 0 1 1.5 1.5V17a1 1 0 0 1-1 1h-1v1a1 1 0 0 1-1 1h-1a1 1 0 0 1-1-1v-1H7v1a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-1H3a1 1 0 0 1-1-1v-5.5A1.5 1.5 0 0 1 3.5 10H4l1.5-4.6A2 2 0 0 1 7.4 4Zm0 2-1.3 4h11.8l-1.3-4H7.4ZM6.5 12.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Zm11 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Z"/></symbol>' +
  '<symbol id="i-walk" viewBox="0 0 24 24"><path fill="currentColor" d="M13.5 2a2 2 0 1 1 0 4 2 2 0 0 1 0-4Zm-2.8 5.2a2 2 0 0 1 1.6-.2l2.3.7a2 2 0 0 1 1.2 1l1.2 2.6 1.6.8a1 1 0 0 1-.9 1.8l-1.9-1a1 1 0 0 1-.4-.4l-.6-1.2-.9 3.6 2.4 2.4a1 1 0 0 1 .3.6l.7 4a1 1 0 0 1-2 .3l-.6-3.7-2-2-1.2 4.6a1 1 0 0 1-1.6.4L6.7 18a1 1 0 1 1 1.3-1.6l1.5.9 2-8.3-1.2.6-1 2.3a1 1 0 0 1-1.8-.8l1.1-2.6a1 1 0 0 1 .5-.5l1.6-.8Z"/></symbol>' +
  '<symbol id="i-bike" viewBox="0 0 24 24"><path fill="currentColor" d="M15 3a2 2 0 1 1 0 4 2 2 0 0 1 0-4ZM5.5 12a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9Zm13 0a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9Zm-13 2a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5Zm13 0a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5ZM10.3 7.3a1 1 0 0 1 1.3-.1l2.6 2L16 10.8a1 1 0 0 1-1.2 1.6l-1.6-1.1-1.8 1.5 1.3 1.4a1 1 0 0 1 .3.7V18a1 1 0 1 1-2 0v-2.6l-2-2.1a1 1 0 0 1 0-1.4l1.3-4.6Z"/></symbol>');

document.head.insertAdjacentHTML('beforeend', `<style id="birga-v7">
.map-page { position: fixed; inset: 0; z-index: 35; background: #e9eef3; }
#map-canvas { position: absolute; inset: 0; }
.map-page .mp-top { position: absolute; top: 0; left: 0; right: 0; display: flex; gap: 8px; padding: calc(10px + env(safe-area-inset-top)) 12px 8px; z-index: 3; }
.mp-btn { width: 46px; height: 46px; border-radius: 50%; background: var(--panel, #fff); color: var(--text, #111); box-shadow: 0 2px 10px rgba(0,0,0,.18); display: grid; place-items: center; flex: none; }
.mp-btn svg { width: 22px; height: 22px; }
.mp-btn.on { background: var(--blue, #1F6BFF); color: #fff; }
.mp-search { flex: 1; min-width: 0; display: flex; align-items: center; height: 46px; border-radius: 23px; background: var(--panel, #fff); box-shadow: 0 2px 10px rgba(0,0,0,.18); padding: 0 6px 0 16px; }
.mp-search input { flex: 1; min-width: 0; border: 0; background: none; font: inherit; font-size: 15.5px; color: var(--text, #111); outline: none; }
.mp-search button { width: 34px; height: 34px; display: grid; place-items: center; color: var(--muted); }
.mp-search button svg { width: 18px; height: 18px; }
.mp-results { position: absolute; top: calc(64px + env(safe-area-inset-top)); left: 12px; right: 12px; max-height: 55vh; overflow: auto; background: var(--panel, #fff); border-radius: 18px; box-shadow: 0 8px 30px rgba(0,0,0,.2); z-index: 4; }
.mp-results button { display: flex; gap: 12px; align-items: center; width: 100%; text-align: left; padding: 11px 14px; border-bottom: 1px solid var(--line); }
.mp-results button:last-child { border-bottom: 0; }
.mp-results .ri { width: 36px; height: 36px; border-radius: 50%; background: var(--panel-2, #eef2f7); display: grid; place-items: center; color: var(--blue, #1F6BFF); flex: none; }
.mp-results .ri svg { width: 18px; height: 18px; }
.mp-results b { display: block; font-weight: 650; }
.mp-results small { display: block; color: var(--muted); font-size: 12.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mp-results .rd { margin-left: auto; font-size: 12px; color: var(--muted); white-space: nowrap; padding-left: 8px; }
.mp-results .mp-empty { padding: 16px; color: var(--muted); text-align: center; }
.mp-side { position: absolute; right: 12px; top: calc(70px + env(safe-area-inset-top)); display: flex; flex-direction: column; gap: 10px; z-index: 2; }
.mp-side .mp-btn { width: 44px; height: 44px; font-weight: 800; font-size: 13px; }
.mp-locbtn { position: absolute; right: 12px; z-index: 2; bottom: calc(24px + env(safe-area-inset-bottom)); transition: bottom .2s; }
.mp-sheet { position: absolute; left: 0; right: 0; bottom: 0; z-index: 3; background: var(--panel, #fff); border-radius: 22px 22px 0 0; box-shadow: 0 -6px 30px rgba(0,0,0,.18); padding: 8px 16px calc(14px + env(safe-area-inset-bottom)); max-height: 62vh; overflow: auto; color: var(--text, #111); }
.mp-sheet::before { content: ''; display: block; width: 40px; height: 4px; border-radius: 2px; background: var(--line, #ddd); margin: 0 auto 10px; }
@media (min-width: 761px) { .mp-sheet { left: 12px; right: auto; width: 400px; bottom: 12px; border-radius: 20px; max-height: calc(100vh - 110px); } .mp-results { right: auto; width: 400px; } .map-page .mp-top { right: auto; width: 424px; } }
.mp-place h3 { margin: 2px 0 4px; font-size: 19px; }
.mp-place p { margin: 0 0 4px; color: var(--muted); font-size: 14px; line-height: 1.4; }
.mp-place .coords { font-size: 12.5px; color: var(--muted); }
.mp-acts { display: flex; gap: 8px; margin-top: 12px; overflow-x: auto; scrollbar-width: none; }
.mp-acts button { flex: none; display: inline-flex; align-items: center; gap: 7px; height: 42px; padding: 0 16px; border-radius: 21px; font-weight: 700; background: var(--panel-2, #eef2f7); color: var(--blue, #1F6BFF); }
.mp-acts button.pri { background: var(--blue, #1F6BFF); color: #fff; }
.mp-acts button svg { width: 18px; height: 18px; }
.rp-pts { display: grid; grid-template-columns: 1fr auto; gap: 6px 8px; align-items: center; }
.rp-pts .pt { display: flex; align-items: center; gap: 10px; height: 44px; padding: 0 12px; border-radius: 12px; background: var(--panel-2, #eef2f7); text-align: left; min-width: 0; font-weight: 600; }
.rp-pts .pt span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.rp-pts .pt i { width: 10px; height: 10px; border-radius: 50%; flex: none; background: #1F6BFF; box-shadow: 0 0 0 3px rgba(31,107,255,.25); }
.rp-pts .pt.to i { background: #E5484D; box-shadow: 0 0 0 3px rgba(229,72,77,.25); }
.rp-pts .pt.empty span { color: var(--muted); font-weight: 500; }
.rp-pts .pt.sel { outline: 2px solid var(--blue, #1F6BFF); }
.rp-pts .sw { grid-row: 1 / span 2; grid-column: 2; width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; background: var(--panel-2, #eef2f7); }
.rp-pts .sw svg { width: 20px; height: 20px; }
.rp-modes { display: flex; gap: 6px; margin: 12px 0 8px; }
.rp-modes button { flex: 1; display: flex; align-items: center; justify-content: center; gap: 6px; height: 40px; border-radius: 20px; font-weight: 700; font-size: 13.5px; background: var(--panel-2, #eef2f7); color: var(--muted); }
.rp-modes button svg { width: 19px; height: 19px; }
.rp-modes button.on { background: var(--blue, #1F6BFF); color: #fff; }
.rp-alts { display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none; }
.rp-alts button { flex: none; text-align: left; padding: 10px 14px; border-radius: 14px; border: 2px solid var(--line, #ddd); min-width: 120px; }
.rp-alts button.on { border-color: var(--blue, #1F6BFF); }
.rp-alts b { display: block; font-size: 18px; }
.rp-alts small { color: var(--muted); font-size: 12.5px; }
.rp-alts .fast { color: #16A34A; font-weight: 700; font-size: 11.5px; display: block; }
.rp-steps { margin-top: 10px; border-top: 1px solid var(--line); }
.rp-steps div { display: flex; gap: 12px; align-items: center; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
.rp-steps svg { width: 22px; height: 22px; flex: none; color: var(--blue, #1F6BFF); }
.rp-steps small { margin-left: auto; color: var(--muted); white-space: nowrap; padding-left: 8px; }
.mp-msg { color: var(--muted); padding: 10px 0 2px; font-size: 14px; }
.nav-top { position: absolute; top: 0; left: 0; right: 0; z-index: 4; padding: calc(10px + env(safe-area-inset-top)) 12px 0; }
.nav-card { display: flex; align-items: center; gap: 14px; background: #0F7B4F; color: #fff; border-radius: 18px; padding: 14px 16px; box-shadow: 0 6px 24px rgba(0,0,0,.25); }
.nav-card svg { width: 40px; height: 40px; flex: none; }
.nav-card b { display: block; font-size: 26px; line-height: 1.1; }
.nav-card span { font-size: 16px; opacity: .95; }
.nav-bot { display: flex; align-items: center; gap: 12px; }
.nav-bot .nb-info { flex: 1; }
.nav-bot .nb-info b { font-size: 20px; color: #0F7B4F; display: block; }
.nav-bot .nb-info small { color: var(--muted); font-size: 14px; }
.nav-bot button { height: 46px; padding: 0 20px; border-radius: 23px; background: var(--danger, #E5484D); color: #fff; font-weight: 800; }
.me-dot { width: 20px; height: 20px; border-radius: 50%; background: #1F6BFF; border: 3px solid #fff; box-shadow: 0 0 0 6px rgba(31,107,255,.22), 0 2px 6px rgba(0,0,0,.3); }
.me-dot.nav { width: 0; height: 0; border-radius: 0; background: none; box-shadow: none; border: 14px solid transparent; border-bottom: 34px solid #1F6BFF; border-top: 0; filter: drop-shadow(0 2px 3px rgba(0,0,0,.35)); transform-origin: 50% 70%; }
.pin-mk { width: 34px; height: 44px; color: #E5484D; filter: drop-shadow(0 3px 4px rgba(0,0,0,.3)); }
.pin-mk.from { color: #1F6BFF; }
.pin-mk svg { width: 100%; height: 100%; }
.maplibregl-ctrl-bottom-right { bottom: calc(80px + env(safe-area-inset-bottom)); }
.maplibregl-ctrl-attrib { font-size: 10px; }
.locbox { display: flex; gap: 12px; align-items: center; padding: 4px 2px; cursor: pointer; min-width: 220px; max-width: 290px; }
.locbox .lic { width: 52px; height: 52px; border-radius: 14px; flex: none; display: grid; place-items: center; color: #fff; background: linear-gradient(135deg, #22C3D6, #1F6BFF); }
.msg.out .locbox .lic { background: rgba(255,255,255,.25); }
.locbox .lic svg { width: 28px; height: 28px; }
.locbox b { display: block; font-size: 14.5px; }
.locbox small { display: block; font-size: 12.5px; opacity: .8; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.locbox u { font-size: 12.5px; font-weight: 700; text-decoration: none; opacity: .95; }
.chat-pick { max-height: 55vh; overflow: auto; margin-top: 6px; }
.chat-pick button { display: flex; align-items: center; gap: 12px; width: 100%; padding: 8px 4px; border-radius: 12px; text-align: left; }
.chat-pick button:hover { background: var(--hover); }
</style>`);

/* --- yordamchilar --- */
const fmtDist = (m) => (m < 950 ? `${Math.max(10, Math.round(m / 10) * 10)} ${t('m')}` : `${(m / 1000).toFixed(m < 9950 ? 1 : 0)} ${t('km')}`);
const fmtTimeLen = (s) => { const mm = Math.max(1, Math.round(s / 60)); return mm < 60 ? `${mm} ${t('min')}` : `${Math.floor(mm / 60)} ${t('hour')} ${mm % 60 ? (mm % 60) + ' ' + t('min') : ''}`.trim(); };
function haversine(a, b) { const R = 6371e3, r = Math.PI / 180; const dl = (b[1] - a[1]) * r, dn = (b[0] - a[0]) * r; const x = Math.sin(dl / 2) ** 2 + Math.cos(a[1] * r) * Math.cos(b[1] * r) * Math.sin(dn / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); }
function bearing(a, b) { const r = Math.PI / 180; const y = Math.sin((b[0] - a[0]) * r) * Math.cos(b[1] * r); const x = Math.cos(a[1] * r) * Math.sin(b[1] * r) - Math.sin(a[1] * r) * Math.cos(b[1] * r) * Math.cos((b[0] - a[0]) * r); return (Math.atan2(y, x) / r + 360) % 360; }
function distToLine(p, line) { // metr: nuqtadan chiziqqacha (taxminiy, kichik masofalarda yetarli)
  let best = Infinity; const k = Math.cos(p[1] * Math.PI / 180) * 111320, kl = 110540;
  for (let i = 0; i < line.length - 1; i++) {
    const ax = (line[i][0] - p[0]) * k, ay = (line[i][1] - p[1]) * kl, bx = (line[i + 1][0] - p[0]) * k, by = (line[i + 1][1] - p[1]) * kl;
    const dx = bx - ax, dy = by - ay; const tt = Math.max(0, Math.min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy || 1)));
    best = Math.min(best, Math.hypot(ax + tt * dx, ay + tt * dy));
  }
  return best;
}
const ROT = { left: -90, right: 90, 'slight left': -45, 'slight right': 45, 'sharp left': -135, 'sharp right': 135, uturn: 180, straight: 0 };
const stepIcon = (st) => `<svg style="transform:rotate(${st.type === 'arrive' ? 0 : ROT[st.mod] || 0}deg)"><use href="#i-${st.type === 'arrive' ? 'pinpt' : st.type === 'roundabout' || st.type === 'rotary' || st.type === 'exit roundabout' ? 'refresh' : 'up'}"/></svg>`;
const STEP_T = {
  uz: { left: 'Chapga buriling', right: 'O‘ngga buriling', 'slight left': 'Biroz chapga buriling', 'slight right': 'Biroz o‘ngga buriling', 'sharp left': 'Keskin chapga buriling', 'sharp right': 'Keskin o‘ngga buriling', uturn: 'Orqaga qayriling', straight: 'To‘g‘ri yuring',
    depart: 'Yo‘lga chiqing', arrive: 'Manzilga yetib keldingiz', round: (n) => `Aylanmada ${n || 1}-chiqishdan chiqing`, along: 'bo‘ylab', onto: '—' },
  ru: { left: 'Поверните налево', right: 'Поверните направо', 'slight left': 'Держитесь левее', 'slight right': 'Держитесь правее', 'sharp left': 'Резко налево', 'sharp right': 'Резко направо', uturn: 'Развернитесь', straight: 'Двигайтесь прямо',
    depart: 'Начните движение', arrive: 'Вы прибыли', round: (n) => `На круге — ${n || 1}-й съезд`, along: 'по', onto: 'на' },
  en: { left: 'Turn left', right: 'Turn right', 'slight left': 'Bear left', 'slight right': 'Bear right', 'sharp left': 'Sharp left', 'sharp right': 'Sharp right', uturn: 'Make a U-turn', straight: 'Continue straight',
    depart: 'Head out', arrive: 'You have arrived', round: (n) => `At the roundabout take exit ${n || 1}`, along: 'on', onto: 'onto' },
};
function stepText(st) {
  const L = STEP_T[LANG] || STEP_T.uz; const nm = st.name || st.ref;
  if (st.type === 'arrive') return L.arrive;
  if (st.type === 'depart') return nm ? (LANG === 'uz' ? `${nm} ${L.along} yo‘lga chiqing` : `${L.depart} ${L.along} ${nm}`) : L.depart;
  if (st.type === 'roundabout' || st.type === 'rotary') return L.round(st.exit) + (nm ? ` ${L.onto} ${nm}` : '');
  const base = L[st.mod] || L.straight;
  return nm ? `${base} ${L.onto} ${nm}` : base;
}

/* --- xarita moduli --- */
const MapView = {
  map: null, loading: null, me: null, meAcc: 0, meHead: null, meMk: null, watch: null, placeMk: null, fromMk: null,
  place: null, from: 'me', to: null, mode: 'car', routes: [], sel: 0, pick: null, nav: null, sat: false, d3: true, sheet: null,
  lib() {
    if (window.maplibregl) return Promise.resolve();
    if (this.loading) return this.loading;
    const css = (h) => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = h; document.head.appendChild(l); };
    this.loading = (async () => {
      css('/vendor/maplibre/maplibre-gl.css');
      try { await loadScript('/vendor/maplibre/maplibre-gl.js'); }
      catch { css('https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css'); await loadScript('https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js'); }
    })().catch((e) => { this.loading = null; throw e; });
    return this.loading;
  },
  build() {
    if ($('#map-page')) return;
    document.body.insertAdjacentHTML('beforeend', `<div class="map-page hidden" id="map-page">
      <div id="map-canvas"></div>
      <div class="mp-top"><button class="mp-btn" id="mp-back">${icon('back')}</button>
        <div class="mp-search"><input id="mp-q" type="search" autocomplete="off" enterkeyhint="search"><button id="mp-clear" class="hidden">${icon('close')}</button></div></div>
      <div class="mp-results hidden" id="mp-results"></div>
      <div class="mp-side"><button class="mp-btn" id="mp-layer" title="">${icon('layers')}</button><button class="mp-btn on" id="mp-3d">3D</button></div>
      <button class="mp-btn mp-locbtn" id="mp-loc">${icon('locate')}</button>
      <div class="nav-top hidden" id="nav-top"></div>
      <div class="mp-sheet hidden" id="mp-sheet"></div>
    </div>`);
    $('#mp-back').onclick = () => (this.nav ? this.endNav() : this.close());
    const q = $('#mp-q');
    q.addEventListener('input', () => { $('#mp-clear').classList.toggle('hidden', !q.value); clearTimeout(this.qt); this.qt = setTimeout(() => this.search(q.value), 320); });
    q.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); clearTimeout(this.qt); this.search(q.value, true); } if (e.key === 'Escape') this.hideResults(); });
    q.addEventListener('focus', () => { if (q.value.trim().length >= 2 && this.lastRes) this.renderResults(this.lastRes); });
    $('#mp-clear').onclick = () => { q.value = ''; $('#mp-clear').classList.add('hidden'); this.hideResults(); q.focus(); };
    $('#mp-results').onclick = (e) => { const b = e.target.closest('[data-i]'); if (!b) return; const p = b.dataset.i === 'me' ? 'me' : this.lastRes[+b.dataset.i]; this.hideResults(); q.blur(); this.choose(p); };
    $('#mp-loc').onclick = () => this.locate(true);
    $('#mp-3d').onclick = () => this.set3d(!this.d3);
    $('#mp-layer').onclick = () => this.setSat(!this.sat);
    $('#mp-sheet').onclick = (e) => this.sheetClick(e);
  },
  paintTexts() { $('#mp-q').placeholder = this.pick ? t(this.pick === 'from' ? 'from_where' : 'to_where') + '…' : t('map_search'); $('#mp-layer').title = t(this.sat ? 'layer_map' : 'layer_sat'); },
  async open(opts = {}) {
    this.build();
    $('#map-page').classList.remove('hidden'); pushOverlay('map'); this.paintTexts();
    try { await this.lib(); } catch { toast(t('map_fail'), 3000); return; }
    if (!this.map) this.init(opts);
    else { this.map.resize(); this.applyOpts(opts); }
  },
  close(fromPop) {
    if (this.nav) this.endNav();
    $('#map-page')?.classList.add('hidden'); this.hideResults();
    if (!fromPop) popOverlay('map');
    if (this.watch != null && !this.nav) { navigator.geolocation.clearWatch(this.watch); this.watch = null; }
  },
  init(opts) {
    const saved = (() => { try { return JSON.parse(store.get('birga_mapview') || 'null'); } catch { return null; } })();
    const map = new maplibregl.Map({
      container: 'map-canvas', style: 'https://tiles.openfreemap.org/styles/liberty',
      center: saved?.c || [71.6726, 40.9983], zoom: saved?.z ?? 12, pitch: 45, maxPitch: 75, attributionControl: { compact: true }, dragRotate: true,
    });
    this.map = map;
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true, showZoom: !isTouch() }), 'bottom-right');
    map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left');
    map.on('moveend', () => { const c = map.getCenter(); store.set('birga_mapview', JSON.stringify({ c: [c.lng, c.lat], z: map.getZoom() })); });
    map.on('load', () => {
      this.localize(); this.set3d(true, true); this.addRouteLayers();
      this.applyOpts(opts);
      if (!opts.place && !saved) this.locate(true, true); else this.locate(false, true);
    });
    map.on('error', (e) => { if (!this.styleErr && /style|tiles/i.test(String(e?.error?.message || ''))) { this.styleErr = true; toast(t('map_fail'), 3000); } });
    map.on('click', (e) => this.onClick(e));
    map.on('contextmenu', (e) => this.dropPin(e.lngLat));
    // telefonda: bosib turish = joy belgilash
    let lp = null, start = null;
    const cv = map.getCanvasContainer();
    cv.addEventListener('touchstart', (e) => { if (e.touches.length !== 1) return clearTimeout(lp); const tch = e.touches[0]; start = [tch.clientX, tch.clientY];
      lp = setTimeout(() => { const r = cv.getBoundingClientRect(); navigator.vibrate?.(20); this.dropPin(map.unproject([start[0] - r.left, start[1] - r.top])); }, 550); }, { passive: true });
    cv.addEventListener('touchmove', (e) => { const tch = e.touches[0]; if (!start || Math.hypot(tch.clientX - start[0], tch.clientY - start[1]) > 10) clearTimeout(lp); }, { passive: true });
    ['touchend', 'touchcancel'].forEach((ev) => cv.addEventListener(ev, () => clearTimeout(lp), { passive: true }));
  },
  applyOpts(opts) {
    if (opts.place) this.showPlace(opts.place, true);
    if (opts.routeTo) { this.to = opts.routeTo; this.from = 'me'; this.openRoute(); }
  },
  localize() { // joy nomlari tanlangan tilda (bo'lmasa — mahalliy nom)
    const lang = LANG === 'uz' ? 'uz' : LANG;
    for (const l of this.map.getStyle().layers) {
      if (l.type !== 'symbol') continue;
      const tf = this.map.getLayoutProperty(l.id, 'text-field'); if (!tf || !JSON.stringify(tf).includes('name')) continue;
      try { this.map.setLayoutProperty(l.id, 'text-field', ['coalesce', ['get', 'name:' + lang], ['get', 'name:latin'], ['get', 'name']]); } catch {}
    }
  },
  firstSymbol() { return this.map.getStyle().layers.find((l) => l.type === 'symbol')?.id; },
  set3d(on, quiet) {
    this.d3 = on; $('#mp-3d').classList.toggle('on', on);
    const map = this.map; if (!map?.isStyleLoaded()) return;
    let ext = map.getStyle().layers.filter((l) => l.type === 'fill-extrusion').map((l) => l.id);
    if (!ext.length && map.getSource('openmaptiles')) {
      try {
        map.addLayer({ id: 'birga-3d', type: 'fill-extrusion', source: 'openmaptiles', 'source-layer': 'building', minzoom: 14,
          paint: { 'fill-extrusion-color': '#d6d3cf', 'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 8], 'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0], 'fill-extrusion-opacity': 0.85 } }, this.firstSymbol());
        ext = ['birga-3d'];
      } catch {}
    }
    ext.forEach((id) => map.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none'));
    if (!quiet && !this.nav) map.easeTo({ pitch: on ? 55 : 0, bearing: on ? map.getBearing() : 0, duration: 700 });
  },
  setSat(on) {
    this.sat = on; $('#mp-layer').classList.toggle('on', on); this.paintTexts();
    const map = this.map; if (!map) return;
    if (!map.getSource('sat')) {
      map.addSource('sat', { type: 'raster', tileSize: 256, maxzoom: 19, attribution: 'Imagery © Esri, Maxar, Earthstar Geographics',
        tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'] });
      map.addLayer({ id: 'sat', type: 'raster', source: 'sat', layout: { visibility: 'none' } }, map.getStyle().layers.find((l) => l.type !== 'background')?.id);
    }
    map.setLayoutProperty('sat', 'visibility', on ? 'visible' : 'none');
  },
  addRouteLayers() {
    const map = this.map; const empty = { type: 'FeatureCollection', features: [] };
    map.addSource('route', { type: 'geojson', data: empty });
    const before = this.firstSymbol();
    map.addLayer({ id: 'route-alt', type: 'line', source: 'route', filter: ['!=', ['get', 'sel'], true], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#8FA3B8', 'line-width': 6, 'line-opacity': 0.85 } }, before);
    map.addLayer({ id: 'route-case', type: 'line', source: 'route', filter: ['==', ['get', 'sel'], true], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#0B4FC8', 'line-width': 10 } }, before);
    map.addLayer({ id: 'route-line', type: 'line', source: 'route', filter: ['==', ['get', 'sel'], true], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': ['case', ['==', ['get', 'mode'], 'foot'], '#22A06B', '#1F6BFF'], 'line-width': 7, 'line-dasharray': ['case', ['==', ['get', 'mode'], 'foot'], ['literal', [0.1, 1.6]], ['literal', [1, 0]]] } }, before);
    map.on('click', 'route-alt', (e) => { const i = e.features?.[0]?.properties?.i; if (i != null && !this.nav) { this.sel = +i; this.drawRoutes(); this.renderRoute(); } });
  },
  /* --- joylashuv --- */
  locate(fly, silent) {
    if (!navigator.geolocation) { if (!silent) toast(t('loc_denied'), 3000); return Promise.resolve(null); }
    return new Promise((res) => {
      navigator.geolocation.getCurrentPosition((p) => { this.onPos(p); if (fly) this.map?.flyTo({ center: this.me, zoom: Math.max(this.map.getZoom(), 15.5), duration: 900 }); this.ensureWatch(); res(this.me); },
        () => { if (!silent) toast(t('loc_denied'), 3500); res(null); }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 15000 });
    });
  },
  ensureWatch() { if (this.watch == null && navigator.geolocation) this.watch = navigator.geolocation.watchPosition((p) => this.onPos(p), () => {}, { enableHighAccuracy: true, maximumAge: 2000 }); },
  onPos(p) {
    const prev = this.me; this.me = [p.coords.longitude, p.coords.latitude]; this.meAcc = p.coords.accuracy || 0;
    if (p.coords.heading != null && !isNaN(p.coords.heading) && (p.coords.speed || 0) > 0.8) this.meHead = p.coords.heading;
    else if (prev && haversine(prev, this.me) > 4) this.meHead = bearing(prev, this.me);
    if (!this.map) return;
    if (!this.meMk) { const el = document.createElement('div'); el.className = 'me-dot'; el.onclick = (e) => { e.stopPropagation(); this.showPlace({ name: t('my_location'), lat: this.me[1], lng: this.me[0], me: true }); }; this.meMk = new maplibregl.Marker({ element: el, rotationAlignment: 'map', pitchAlignment: 'map' }).setLngLat(this.me).addTo(this.map); }
    this.meMk.setLngLat(this.me);
    if (this.nav) this.navTick();
  },
  /* --- qidiruv --- */
  async search(q, enter) {
    q = q.trim(); if (q.length < 2) { this.hideResults(); return; }
    const c = this.me || (this.map ? [this.map.getCenter().lng, this.map.getCenter().lat] : null);
    const tag = (this.qid = (this.qid || 0) + 1);
    let res = [];
    try { res = await api(`/api/map/search?q=${encodeURIComponent(q)}${c ? `&lat=${c[1]}&lon=${c[0]}` : ''}`); } catch { if (tag === this.qid) { toast(t('map_fail')); } return; }
    if (tag !== this.qid) return;
    this.lastRes = res; this.renderResults(res);
    if (enter && res.length === 1) { this.hideResults(); this.choose(res[0]); }
  },
  renderResults(res) {
    const el = $('#mp-results');
    const meRow = this.pick === 'from' ? `<button data-i="me"><span class="ri">${icon('locate')}</span><span><b>${esc(t('my_location'))}</b></span></button>` : '';
    el.innerHTML = meRow + (res.length ? res.map((p, i) => `<button data-i="${i}"><span class="ri">${icon('pinpt')}</span><span style="min-width:0"><b>${esc(p.name || p.addr)}</b><small>${esc(p.addr || '')}</small></span>${this.me ? `<span class="rd">${fmtDist(haversine(this.me, [p.lng, p.lat]))}</span>` : ''}</button>`).join('') : `<div class="mp-empty">${esc(t('no_results'))}</div>`);
    el.classList.remove('hidden');
  },
  hideResults() { $('#mp-results')?.classList.add('hidden'); },
  choose(p) {
    if (this.pick) { const k = this.pick; this.pick = null; this[k] = p; $('#mp-q').value = ''; $('#mp-clear').classList.add('hidden'); this.paintTexts(); this.openRoute(); return; }
    if (p === 'me') return this.locate(true);
    this.showPlace(p, true);
  },
  /* --- joy kartochkasi --- */
  async onClick(e) {
    this.hideResults(); $('#mp-q').blur();
    if (this.nav) return;
    const f = this.map.queryRenderedFeatures(e.point).find((x) => x.layer.type === 'symbol' && x.properties?.name && !/road|highway|street|transportation_name/i.test(x.layer.id));
    if (f) {
      const p = { name: f.properties['name:' + LANG] || f.properties['name:latin'] || f.properties.name, lat: e.lngLat.lat, lng: e.lngLat.lng, kind: f.properties.class || '' };
      if (f.geometry?.type === 'Point') [p.lng, p.lat] = f.geometry.coordinates;
      if (this.pick) return this.choose(p);
      this.showPlace(p); this.fillAddr(p);
    } else if (this.pick) this.dropPin(e.lngLat);
  },
  async dropPin(ll) {
    if (this.nav) return;
    const p = { name: t('dropped_pin'), lat: ll.lat, lng: ll.lng, pin: true };
    if (this.pick) { await this.fillAddr(p, true); return this.choose(p); }
    this.showPlace(p); this.fillAddr(p);
  },
  async fillAddr(p, wait) {
    const job = api(`/api/map/reverse?lat=${p.lat}&lon=${p.lng}&lang=${LANG}`).then((r) => {
      if (r.addr) p.addr = r.addr; if (p.pin && r.name) p.name = r.name;
      if (this.place === p && this.sheet === 'place') this.renderPlace();
    }).catch(() => {});
    if (wait) await job;
  },
  setMarker(kind, p) {
    const key = kind === 'from' ? 'fromMk' : 'placeMk';
    if (!p) { this[key]?.remove(); this[key] = null; return; }
    if (!this[key]) { const el = document.createElement('div'); el.className = 'pin-mk' + (kind === 'from' ? ' from' : ''); el.innerHTML = icon('pinpt'); this[key] = new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat([p.lng, p.lat]).addTo(this.map); }
    this[key].setLngLat([p.lng, p.lat]);
  },
  showPlace(p, fly) {
    this.place = p; this.clearRoute();
    if (!p.me) this.setMarker('to', p); else this.setMarker('to', null);
    if (fly && this.map) this.map.flyTo({ center: [p.lng, p.lat], zoom: Math.max(this.map.getZoom(), 16), duration: 900, offset: [0, -80] });
    this.renderPlace();
  },
  renderPlace() {
    const p = this.place; this.sheet = 'place';
    const d = this.me && !p.me ? ` · ${fmtDist(haversine(this.me, [p.lng, p.lat]))}` : '';
    this.showSheet(`<div class="mp-place"><h3>${esc(p.name || t('dropped_pin'))}</h3>${p.addr ? `<p>${esc(p.addr)}</p>` : ''}<div class="coords">${p.lat.toFixed(6)}, ${p.lng.toFixed(6)}${d}</div>
      <div class="mp-acts">${p.me ? '' : `<button class="pri" data-a="route">${icon('route')}${t('route')}</button>`}<button data-a="send">${icon('send')}${t('send_chat')}</button>
      <button data-a="share">${icon('share')}${t('share')}</button><button data-a="copy">${icon('copy')}${t('copy_coords')}</button></div></div>`);
  },
  showSheet(html) { const s = $('#mp-sheet'); s.innerHTML = html; s.classList.remove('hidden'); requestAnimationFrame(() => { $('#mp-loc').style.bottom = `calc(${s.offsetHeight + 14}px)`; }); },
  hideSheet() { $('#mp-sheet').classList.add('hidden'); $('#mp-loc').style.bottom = ''; this.sheet = null; },
  async sheetClick(e) {
    const a = e.target.closest('[data-a]')?.dataset.a; if (!a) return;
    const p = this.place;
    if (a === 'route') { this.to = p; this.from = 'me'; this.openRoute(); }
    if (a === 'send') sendLocation(p);
    if (a === 'copy') { navigator.clipboard?.writeText(`${p.lat.toFixed(6)}, ${p.lng.toFixed(6)}`).then(() => toast(t('copied'))).catch(() => {}); }
    if (a === 'share') {
      const url = `https://www.openstreetmap.org/?mlat=${p.lat.toFixed(6)}&mlon=${p.lng.toFixed(6)}#map=17/${p.lat.toFixed(6)}/${p.lng.toFixed(6)}`;
      const text = [p.name, p.addr].filter(Boolean).join('\n');
      if (navigator.share) navigator.share({ title: p.name || 'Birga', text, url }).catch(() => {}); else navigator.clipboard?.writeText(text + '\n' + url).then(() => toast(t('copied')));
    }
    if (a === 'close') { this.clearRoute(); this.hideSheet(); this.setMarker('to', null); this.setMarker('from', null); }
    if (a === 'pfrom' || a === 'pto') { this.pick = a === 'pfrom' ? 'from' : 'to'; this.paintTexts(); this.renderRoute(); $('#mp-q').focus(); toast(t('choose_point'), 2500); }
    if (a === 'swap') { [this.from, this.to] = [this.to || 'me', this.from === 'me' ? 'me' : this.from]; if (this.to === 'me') this.to = null; this.openRoute(); }
    if (a.startsWith('mode:')) { this.mode = a.slice(5); this.openRoute(); }
    if (a.startsWith('alt:')) { this.sel = +a.slice(4); this.drawRoutes(); this.renderRoute(); }
    if (a === 'steps') { this.showSteps = !this.showSteps; this.renderRoute(); }
    if (a === 'go') this.startNav();
    if (a === 'endnav') this.endNav();
  },
  /* --- yo'nalish --- */
  ptName(p) { return p === 'me' ? t('my_location') : p ? p.name || p.addr || `${p.lat.toFixed(4)}, ${p.lng.toFixed(4)}` : ''; },
  async ptCoords(p) { if (p === 'me') return this.me || (await this.locate(false)); return p ? [p.lng, p.lat] : null; },
  async openRoute() {
    this.sheet = 'route'; this.routes = []; this.sel = 0; this.err = '';
    this.renderRoute(true);
    const a = await this.ptCoords(this.from), b = await this.ptCoords(this.to);
    this.setMarker('from', this.from !== 'me' ? this.from : null); this.setMarker('to', this.to || null);
    if (!a || !b) { this.loadingRoute = false; this.renderRoute(); return; }
    this.loadingRoute = true; this.renderRoute();
    const tag = (this.rid = (this.rid || 0) + 1);
    try {
      const r = await api(`/api/map/route?mode=${this.mode}&pts=${a.join(',')};${b.join(',')}`);
      if (tag !== this.rid) return;
      this.routes = r.routes || [];
    } catch { if (tag !== this.rid) return; this.routes = []; this.err = t('no_route'); }
    this.loadingRoute = false; this.drawRoutes(true); this.renderRoute();
  },
  drawRoutes(fit) {
    const src = this.map?.getSource('route'); if (!src) return;
    src.setData({ type: 'FeatureCollection', features: this.routes.map((r, i) => ({ type: 'Feature', properties: { i, sel: i === this.sel, mode: this.mode }, geometry: r.geometry })).sort((x) => (x.properties.sel ? 1 : -1)) });
    const r = this.routes[this.sel];
    if (fit && r) {
      const b = new maplibregl.LngLatBounds(); r.geometry.coordinates.forEach((c) => b.extend(c));
      const sh = $('#mp-sheet').offsetHeight || 0; const desk = innerWidth > 760;
      this.map.fitBounds(b, { padding: { top: 90, bottom: desk ? 40 : sh + 30, left: desk ? 440 : 40, right: 60 }, duration: 900, pitch: 0, bearing: 0 });
    }
  },
  clearRoute() { this.routes = []; this.map?.getSource('route')?.setData({ type: 'FeatureCollection', features: [] }); this.setMarker('from', null); },
  renderRoute() {
    const fr = this.from, to = this.to, sel = this.routes[this.sel];
    const pt = (k, p) => `<button class="pt ${k}${p ? '' : ' empty'}${this.pick === k ? ' sel' : ''}" data-a="p${k}"><i></i><span>${esc(p ? this.ptName(p) : t(k === 'from' ? 'from_where' : 'to_where'))}</span></button>`;
    const modes = [['car', 'car', 'm_car'], ['foot', 'walk', 'm_foot'], ['bike', 'bike', 'm_bike']].map(([k, ic, lb]) => `<button data-a="mode:${k}" class="${this.mode === k ? 'on' : ''}">${icon(ic)}${t(lb)}</button>`).join('');
    const minT = Math.min(...this.routes.map((r) => r.duration));
    const alts = this.routes.length ? `<div class="rp-alts">${this.routes.map((r, i) => `<button data-a="alt:${i}" class="${i === this.sel ? 'on' : ''}">${this.routes.length > 1 && r.duration === minT ? `<span class="fast">${t('fastest')}</span>` : ''}<b>${fmtTimeLen(r.duration)}</b><small>${fmtDist(r.distance)}</small></button>`).join('')}</div>` : '';
    const msg = this.loadingRoute ? `<div class="mp-msg">…</div>` : this.err ? `<div class="mp-msg">${esc(this.err)}</div>` : !to || !fr ? `<div class="mp-msg">${esc(t('choose_point'))}</div>` : '';
    const steps = sel && this.showSteps ? `<div class="rp-steps">${sel.steps.map((s) => `<div>${stepIcon(s)}<span>${esc(stepText(s))}</span><small>${s.d > 0 ? fmtDist(s.d) : ''}</small></div>`).join('')}</div>` : '';
    this.showSheet(`<div class="rp-pts">${pt('from', fr)}<button class="sw" data-a="swap">${icon('swap')}</button>${pt('to', to)}</div>
      <div class="rp-modes">${modes}</div>${msg}${alts}
      <div class="mp-acts">${sel ? `<button class="pri" data-a="go">${icon('route')}${t('start_nav')}</button><button data-a="steps">${t('steps')}</button>` : ''}<button data-a="close">${icon('close')}</button></div>${steps}`);
  },
  /* --- navigatsiya (yo'lda kuzatib borish) --- */
  async startNav() {
    const r = this.routes[this.sel]; if (!r) return;
    if (this.from !== 'me') { this.from = 'me'; await this.openRoute(); if (!this.routes.length) return; }
    if (!this.me) { await this.locate(false); if (!this.me) return; }
    this.nav = { r: this.routes[this.sel], step: 1, off: 0, t0: Date.now() };
    this.ensureWatch();
    try { this.wake = await navigator.wakeLock?.request('screen'); } catch {}
    this.meMk?.getElement().classList.add('nav');
    $('#mp-q').closest('.mp-top').classList.add('hidden'); $('.mp-side').classList.add('hidden');
    this.routes = [this.nav.r]; this.sel = 0; this.drawRoutes();
    this.navTick(true);
  },
  endNav() {
    this.nav = null; this.wake?.release?.().catch(() => {}); this.wake = null;
    this.meMk?.getElement().classList.remove('nav'); if (this.meMk) this.meMk.setRotation(0);
    $('#nav-top').classList.add('hidden'); $('#mp-q').closest('.mp-top').classList.remove('hidden'); $('.mp-side').classList.remove('hidden');
    this.map?.easeTo({ pitch: this.d3 ? 45 : 0, bearing: 0, duration: 600 });
    if (this.to) this.openRoute(); else this.hideSheet();
  },
  async navTick(first) {
    const n = this.nav; if (!n || !this.me) return;
    const line = n.r.geometry.coordinates, steps = n.r.steps;
    // manzilga yetdikmi
    const dest = line[line.length - 1];
    if (haversine(this.me, dest) < 30) { toast(t('arrived'), 4000); navigator.vibrate?.([200, 100, 200]); this.to = null; this.endNav(); this.clearRoute(); return; }
    // yo'ldan chiqib ketdikmi — qayta hisoblash
    const off = distToLine(this.me, line);
    n.off = off > 55 ? n.off + 1 : 0;
    if (n.off >= 3 && !n.rerouting) {
      n.rerouting = true; toast(t('rerouting'), 2000);
      try { const r = await api(`/api/map/route?mode=${this.mode}&pts=${this.me.join(',')};${dest.join(',')}`); if (this.nav === n && r.routes?.[0]) { n.r = r.routes[0]; n.step = 1; n.off = 0; this.routes = [n.r]; this.drawRoutes(); } } catch {}
      n.rerouting = false;
    }
    // keyingi manevr
    while (n.step < steps.length - 1 && haversine(this.me, steps[n.step].loc) < 22) n.step++;
    const next = steps[n.step] || steps[steps.length - 1];
    const dNext = haversine(this.me, next.loc);
    let remain = dNext; for (let i = n.step; i < steps.length; i++) remain += steps[i].d;
    const remainT = n.r.duration * Math.min(1, remain / Math.max(1, n.r.distance));
    const eta = new Date(Date.now() + remainT * 1000);
    $('#nav-top').innerHTML = `<div class="nav-card">${stepIcon(next)}<div><b>${fmtDist(dNext)}</b><span>${esc(stepText(next))}</span></div></div>`;
    $('#nav-top').classList.remove('hidden');
    this.sheet = 'nav';
    this.showSheet(`<div class="nav-bot"><div class="nb-info"><b>${fmtTimeLen(remainT)}</b><small>${fmtDist(remain)} · ${t('eta')} ${fmtTime(eta.getTime())}</small></div><button data-a="endnav">${t('end_nav')}</button></div>`);
    const head = this.meHead ?? bearing(this.me, line[Math.min(line.length - 1, 1)]);
    this.meMk?.setRotation(0);
    this.map.easeTo({ center: this.me, zoom: this.mode === 'foot' ? 18 : 17, pitch: 58, bearing: head, duration: first ? 1200 : 900, offset: [0, Math.round(innerHeight * 0.18)] });
  },
};

/* --- pastki menyuga "Xarita" --- */
$('#bottom-nav [data-tab="settings"]')?.insertAdjacentHTML('beforebegin', `<button data-tab="map"><span class="nb">${icon('map')}</span><span data-t7="map"></span></button>`);
{
  const paint7 = () => $$('[data-t7]').forEach((x) => (x.textContent = t(x.dataset.t7)));
  paint7(); setInterval(paint7, 4000);
  const baseTab = setTab;
  setTab = function (name) { if (name === 'map') { MapView.open(); return; } return baseTab(name); };
}

/* --- joylashuvni chatga yuborish --- */
function sendLocation(p, chatId) {
  const loc = { lat: p.lat, lng: p.lng, name: p.me ? '' : p.name || '', addr: p.addr || '' };
  const go = async (cid) => {
    closeModal();
    try { await emitSend({ chatId: cid, type: 'location', meta: { loc } }); toast(t('loc_sent')); } catch (e) { toast(e.message || t('not_sent')); }
  };
  if (chatId) return go(chatId);
  const list = [...S.chats.values()].filter((c) => !(c.type === 'channel' && !['owner', 'admin'].includes(c.role)) && (c.last || c.self))
    .sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0)).slice(0, 60);
  modal(`<h3>${t('choose_chat')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="chat-pick">${list.map((c) => `<button data-cid="${c.id}">${chatAvatar(c, 'sm')}<b>${esc(chatTitle(c))}</b></button>`).join('')}</div>`);
  $('#modal-card .chat-pick').onclick = (e) => { const b = e.target.closest('[data-cid]'); if (b) go(+b.dataset.cid); };
}
function locMsgHTML(m, attrs, reply, metaHtml) {
  const l = m.meta?.loc || {};
  return `<div ${attrs}><div class="bubble">${reply}<div class="locbox" data-loc="${l.lat},${l.lng}"><div class="lic">${icon('pinpt')}</div>
    <div style="min-width:0"><b>${esc(l.name || t('location'))}</b>${l.addr ? `<small>${esc(l.addr)}</small>` : ''}<u>${esc(t('open_map'))} ›</u></div></div>${metaHtml}</div></div>`;
}
$('#messages').addEventListener('click', (e) => {
  const b = e.target.closest('[data-loc]'); if (!b) return;
  e.stopImmediatePropagation();
  const m = msgOf(b.closest('.msg')); const l = m?.meta?.loc; if (!l) return;
  MapView.open({ place: { name: l.name || t('location'), addr: l.addr, lat: l.lat, lng: l.lng } });
}, true);
{
  const basePrev = preview;
  preview = function (m) { if (m && !m.deleted && m.type === 'location') return `<span class="tag">📍 ${esc(t('location'))}</span>` + (m.meta?.loc?.name ? ' ' + esc(m.meta.loc.name) : ''); return basePrev(m); };
}

/* ======================= v8: "orqaga" — faqat bitta oldingi oynaga; profil rasmini qo'shish/tahrirlash/o'chirish ======================= */
try {
  Object.assign(I18N.uz, { av_title: 'Profil rasmi', av_new: 'Yangi rasm qo‘yish', av_edit: 'Rasmni tahrirlash', av_del: 'Rasmni o‘chirish', av_view: 'Rasmni ko‘rish',
    av_del_q: 'Profil rasmi o‘chirilsinmi?', av_saved: 'Profil rasmi yangilandi', av_deleted: 'Profil rasmi o‘chirildi', rotate: 'Burish', crop_hint: 'Suring va kattalashtiring' });
  Object.assign(I18N.ru, { av_title: 'Фото профиля', av_new: 'Новое фото', av_edit: 'Редактировать фото', av_del: 'Удалить фото', av_view: 'Посмотреть фото',
    av_del_q: 'Удалить фото профиля?', av_saved: 'Фото профиля обновлено', av_deleted: 'Фото профиля удалено', rotate: 'Повернуть', crop_hint: 'Двигайте и масштабируйте' });
  Object.assign(I18N.en, { av_title: 'Profile photo', av_new: 'Set new photo', av_edit: 'Edit photo', av_del: 'Delete photo', av_view: 'View photo',
    av_del_q: 'Delete your profile photo?', av_saved: 'Profile photo updated', av_deleted: 'Profile photo deleted', rotate: 'Rotate', crop_hint: 'Drag and zoom' });
} catch {}

/* --- orqaga tugmasi: oynalarni kuzatish --- */
function popOverlays(pred) { // bir nechta qadamni bitta harakatda olib tashlash
  let n = 0;
  for (let i = overlays.length - 1; i >= 0; i--) if (pred(overlays[i])) { const q = pushQ.lastIndexOf(overlays[i]); if (q >= 0) pushQ.splice(q, 1); else n++; overlays.splice(i, 1); }
  if (n) { pendingBack++; history.go(-n); }
}
function trackEl(el, name, close) {
  if (!el) return; OV_CLOSE[name] = close;
  const sync = () => { const open = !el.classList.contains('hidden'); const has = overlays.includes(name); if (open && !has) pushOverlay(name); else if (!open && has) popOverlay(name); };
  new MutationObserver(sync).observe(el, { attributes: true, attributeFilter: ['class'] });
}
trackEl($('#modal'), 'modal', () => closeModal());
trackEl($('#viewer'), 'viewer', () => $('#viewer-close').click());
trackEl($('#emoji-panel'), 'emoji', () => closePanel());
trackEl($('#chat-find'), 'find', () => closeFind());
OV_CLOSE.ped = () => document.querySelector('.ped [data-p="cancel"], .crop [data-c="cancel"]')?.click();
new MutationObserver((recs) => {
  for (const r of recs) {
    for (const n of r.addedNodes) if (n.classList?.contains('ped') || n.classList?.contains('crop')) pushOverlay('ped');
    for (const n of r.removedNodes) if (n.classList?.contains('ped') || n.classList?.contains('crop')) popOverlay('ped');
  }
}).observe(document.body, { childList: true });
// arxiv ko'rinishi
OV_CLOSE.arch = () => { S.archView = false; renderChatList(); };
{
  const baseRCL = renderChatList;
  renderChatList = function () { baseRCL(); const has = overlays.includes('arch'); if (S.archView && !has) pushOverlay('arch'); else if (!S.archView && has) popOverlay('arch'); };
}
// pastki menyu bo'limlari: orqaga — oldingi bo'limga
{
  const inner = setTab;
  setTab = function (name) {
    if (name === 'map' || name === TAB) return inner(name);
    if (name === 'chats') popOverlays((x) => x.startsWith('tab:'));
    else pushOverlay('tab:' + TAB);
    return inner(name);
  };
  setTab.raw = (name) => inner(name);
}

/* --- profil rasmi: kesish (kvadrat), burish, kattalashtirish --- */
function cropImage(src) {
  return new Promise(async (resolve) => {
    let bmp;
    try { const blob = src instanceof Blob ? src : await (await fetch(src)).blob(); bmp = await createImageBitmap(blob); } catch { toast(t('upload_fail')); return resolve(null); }
    const wrap = document.createElement('div'); wrap.className = 'ped crop';
    wrap.innerHTML = `<div class="ped-top"><button data-c="cancel">${icon('close')}</button><span class="grow" style="text-align:center;opacity:.8;font-size:14px">${esc(t('crop_hint'))}</span>
        <button data-c="done" class="ped-done">${icon('check')}${esc(t('done'))}</button></div>
      <div class="ped-stage"><canvas></canvas></div>
      <div class="ped-bot"><button class="tool" data-c="rot">${icon('refresh')}${esc(t('rotate'))}</button><input type="range" min="1" max="4" step="0.01" value="1" class="crop-zoom"><button class="tool" data-c="draw">${icon('brush')}${esc(t('draw'))}</button></div>`;
    document.body.appendChild(wrap);
    const stage = wrap.querySelector('.ped-stage'), cv = wrap.querySelector('canvas'), g = cv.getContext('2d'), zoomEl = wrap.querySelector('.crop-zoom');
    let rot = 0, zoom = 1, ox = 0, oy = 0, S0 = 0;
    const size = () => { const r = stage.getBoundingClientRect(); const s = Math.floor(Math.min(r.width, r.height) - 16); const d = devicePixelRatio || 1; cv.width = cv.height = s * d; cv.style.width = cv.style.height = s + 'px'; S0 = s; };
    const dims = () => (rot % 180 ? [bmp.height, bmp.width] : [bmp.width, bmp.height]);
    const base = () => { const [w, h] = dims(); return Math.max(S0 / w, S0 / h); }; // kvadratni to'liq qoplash
    const clamp = () => { const [w, h] = dims(); const k = base() * zoom; const mx = Math.max(0, (w * k - S0) / 2), my = Math.max(0, (h * k - S0) / 2); ox = Math.max(-mx, Math.min(mx, ox)); oy = Math.max(-my, Math.min(my, oy)); };
    const paint = (ctx, s, mask) => {
      const k = (base() * zoom * s) / S0;
      ctx.save(); ctx.fillStyle = '#000'; ctx.fillRect(0, 0, s, s);
      ctx.translate(s / 2 + (ox * s) / S0, s / 2 + (oy * s) / S0); ctx.rotate((rot * Math.PI) / 180); ctx.scale(k, k);
      ctx.drawImage(bmp, -bmp.width / 2, -bmp.height / 2); ctx.restore();
      if (mask) { ctx.save(); ctx.fillStyle = 'rgba(0,0,0,.5)'; ctx.beginPath(); ctx.rect(0, 0, s, s); ctx.arc(s / 2, s / 2, s / 2 - 1, 0, Math.PI * 2, true); ctx.fill('evenodd'); ctx.strokeStyle = 'rgba(255,255,255,.8)'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(s / 2, s / 2, s / 2 - 1, 0, Math.PI * 2); ctx.stroke(); ctx.restore(); }
    };
    const draw = () => { clamp(); paint(g, cv.width, true); };
    size(); draw(); addEventListener('resize', () => { size(); draw(); });
    const pts = new Map(); let pinch = null;
    cv.style.touchAction = 'none';
    cv.addEventListener('pointerdown', (e) => { cv.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: zoom }; } });
    cv.addEventListener('pointermove', (e) => {
      if (!pts.has(e.pointerId)) return; const prev = pts.get(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 2 && pinch) { const [a, b] = [...pts.values()]; zoom = Math.max(1, Math.min(4, (pinch.z * Math.hypot(a[0] - b[0], a[1] - b[1])) / pinch.d)); zoomEl.value = zoom; }
      else if (pts.size === 1) { ox += e.clientX - prev[0]; oy += e.clientY - prev[1]; }
      draw();
    });
    const up = (e) => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; };
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
    cv.addEventListener('wheel', (e) => { e.preventDefault(); zoom = Math.max(1, Math.min(4, zoom * (e.deltaY < 0 ? 1.08 : 0.93))); zoomEl.value = zoom; draw(); }, { passive: false });
    zoomEl.oninput = () => { zoom = +zoomEl.value; draw(); };
    const result = async () => { const out = document.createElement('canvas'); out.width = out.height = 800; paint(out.getContext('2d'), 800, false); return new Promise((r) => out.toBlob((b) => r(b ? new File([b], 'avatar.jpg', { type: 'image/jpeg' }) : null), 'image/jpeg', 0.9)); };
    const close = (v) => { wrap.remove(); bmp.close?.(); resolve(v); };
    wrap.addEventListener('click', async (e) => {
      const a = e.target.closest('[data-c]')?.dataset.c; if (!a) return;
      if (a === 'cancel') close(null);
      if (a === 'rot') { rot = (rot + 90) % 360; ox = oy = 0; draw(); }
      if (a === 'done') close(await result());
      if (a === 'draw') { const f = await result(); wrap.style.visibility = 'hidden'; const ed = await photoEditor(f); wrap.style.visibility = ''; close(ed || f); }
    });
  });
}
async function uploadAvatar(file) {
  if (!file) return;
  const fd = new FormData(); fd.append('file', file, 'avatar.jpg');
  try { S.me = await api('/api/profile/avatar', { body: fd }); renderNavMe(); toast(t('av_saved')); refreshMyProfile(); } catch (e) { toast(e.message); }
}
function refreshMyProfile() { if (PP.el && PP.opts?.self) renderProfile(PP.el, S.me, PP.opts); if (TAB === 'settings') renderSettings(); }
function pickAvatarFile() {
  const inp = document.createElement('input'); inp.type = 'file'; inp.accept = 'image/*';
  inp.onchange = async () => { const f = inp.files[0]; if (f) uploadAvatar(await cropImage(f)); };
  inp.click();
}
function avatarMenu() {
  const has = !!S.me.avatar;
  modal(`<h3>${t('av_title')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="av-menu">
      ${has ? `<button data-av="view">${icon('eye')}${t('av_view')}</button>` : ''}
      <button data-av="new">${icon('camera')}${t('av_new')}</button>
      ${has ? `<button data-av="edit">${icon('pen')}${t('av_edit')}</button><button data-av="del" class="danger">${icon('trash')}${t('av_del')}</button>` : ''}
    </div>`);
  $('#modal-card .av-menu').onclick = async (e) => {
    const a = e.target.closest('[data-av]')?.dataset.av; if (!a) return;
    closeModal();
    if (a === 'view') openViewer('image', S.me.avatar, null, 'Birga_' + (S.me.name || 'photo'));
    if (a === 'new') pickAvatarFile();
    if (a === 'edit') uploadAvatar(await cropImage(S.me.avatar));
    if (a === 'del' && confirm(t('av_del_q'))) {
      try { S.me = await api('/api/profile/avatar/delete', { body: {} }); renderNavMe(); toast(t('av_deleted')); refreshMyProfile(); } catch (er) { toast(er.message); }
    }
  };
}
{
  const basePA = profileAction;
  profileAction = function (a, u) { if (a === 'photo') return avatarMenu(); return basePA(a, u); };
  // o'z profilida rasmni bosish ham shu menyuni ochadi
  const baseRP = renderProfile;
  renderProfile = async function (el, user, opts = {}) {
    await baseRP(el, user, opts);
    if (!opts.self || PP.el !== el) return;
    const cover = el.querySelector('.pp-cover'); if (!cover) return;
    cover.classList.add('has-photo');
    cover.addEventListener('click', (e) => { if (e.target.closest('button, input, .pp-actions')) return; e.stopImmediatePropagation(); avatarMenu(); }, true);
    el.querySelector('.pp-card [data-x="dlphoto"]')?.remove();
  };
}
document.head.insertAdjacentHTML('beforeend', `<style id="birga-v8">
.av-menu { display: flex; flex-direction: column; gap: 4px; }
.av-menu button { display: flex; align-items: center; gap: 14px; padding: 12px 10px; border-radius: 12px; font-weight: 600; text-align: left; }
.av-menu button:hover { background: var(--hover); }
.av-menu button svg { width: 22px; height: 22px; color: var(--muted); }
.av-menu button.danger, .av-menu button.danger svg { color: var(--danger, #E5484D); }
.crop .ped-stage { padding: 8px; }
.crop .ped-bot { gap: 14px; }
.crop-zoom { width: min(46vw, 260px); accent-color: #fff; }
</style>`);

/* ======================= v9: xabarni o'chirish (menda / hammada), qo'ng'iroq ovozlari, tug'ilgan kun ======================= */
try {
  Object.assign(I18N.uz, { del_msg_title: 'Xabarni o‘chirish', del_msg_q: 'Bu xabarni o‘chirmoqchimisiz?', del_for_me: 'Faqat mendan o‘chirish', del_for_all: 'Hammadan o‘chirish',
    del_for_all_p: '{n}dan ham o‘chirish', cancel_btn: 'Bekor qilish', del_saved: 'O‘chirish',
    bday: 'Tug‘ilgan kun', bday_set: 'Tug‘ilgan kunni belgilash', bday_day: 'Kun', bday_month: 'Oy', bday_year: 'Yil (ixtiyoriy)', bday_noyear: '— ko‘rsatilmasin —', bday_remove: 'Olib tashlash',
    bday_saved: 'Tug‘ilgan kun saqlandi', bday_today_one: 'Bugun {n}ning tug‘ilgan kuni!', bday_today_many: 'Bugun {n}ning tug‘ilgan kuni!', bday_congrats: 'Tabriklash', bday_msg: 'Tug‘ilgan kuningiz bilan! 🎉🎂',
    bday_self: 'Tug‘ilgan kuningiz bilan, {n}! 🎉', bday_is_today: 'Bugun tug‘ilgan kuni! 🎉', years_old: '{n} yosh', bday_hint: 'Tug‘ilgan kuningizda kontaktlaringizga eslatma boradi',
    months: ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'] });
  Object.assign(I18N.ru, { del_msg_title: 'Удалить сообщение', del_msg_q: 'Вы хотите удалить это сообщение?', del_for_me: 'Удалить только у меня', del_for_all: 'Удалить у всех',
    del_for_all_p: 'Удалить также у {n}', cancel_btn: 'Отмена', del_saved: 'Удалить',
    bday: 'День рождения', bday_set: 'Указать день рождения', bday_day: 'День', bday_month: 'Месяц', bday_year: 'Год (необязательно)', bday_noyear: '— не показывать —', bday_remove: 'Убрать',
    bday_saved: 'День рождения сохранён', bday_today_one: 'Сегодня день рождения у {n}!', bday_today_many: 'Сегодня день рождения у {n}!', bday_congrats: 'Поздравить', bday_msg: 'С днём рождения! 🎉🎂',
    bday_self: 'С днём рождения, {n}! 🎉', bday_is_today: 'Сегодня день рождения! 🎉', years_old: '{n} лет', bday_hint: 'В ваш день рождения контакты получат напоминание',
    months: ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'] });
  Object.assign(I18N.en, { del_msg_title: 'Delete message', del_msg_q: 'Do you want to delete this message?', del_for_me: 'Delete for me', del_for_all: 'Delete for everyone',
    del_for_all_p: 'Also delete for {n}', cancel_btn: 'Cancel', del_saved: 'Delete',
    bday: 'Birthday', bday_set: 'Set birthday', bday_day: 'Day', bday_month: 'Month', bday_year: 'Year (optional)', bday_noyear: '— hide —', bday_remove: 'Remove',
    bday_saved: 'Birthday saved', bday_today_one: 'Today is {n}’s birthday!', bday_today_many: 'Today is {n}’s birthday!', bday_congrats: 'Congratulate', bday_msg: 'Happy birthday! 🎉🎂',
    bday_self: 'Happy birthday, {n}! 🎉', bday_is_today: 'Birthday today! 🎉', years_old: '{n} years old', bday_hint: 'Your contacts get a reminder on your birthday',
    months: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'] });
} catch {}
const tm = (k) => (I18N[LANG] || I18N.uz)[k] || I18N.uz[k];
document.head.insertAdjacentHTML('beforeend', `<style id="birga-v9">
.del-opts { display: flex; flex-direction: column; gap: 8px; margin-top: 6px; }
.del-opts button { height: 48px; border-radius: 14px; font-weight: 700; background: var(--panel-2, rgba(127,127,127,.12)); }
.del-opts button.danger { background: var(--danger, #E5484D); color: #fff; }
.del-opts button.soft-danger { color: var(--danger, #E5484D); }
.bday-bar { display: flex; align-items: center; gap: 12px; margin: 8px 12px 4px; padding: 12px 14px; border-radius: 16px; background: linear-gradient(135deg, #FFE4F1, #E8E4FF); color: #3A2A55; box-shadow: 0 2px 10px rgba(138,43,226,.12); }
.bday-bar .bd-ic { font-size: 28px; line-height: 1; }
.bday-bar .bd-tx { flex: 1; min-width: 0; font-size: 14px; line-height: 1.35; }
.bday-bar .bd-tx b { font-weight: 800; }
.bday-bar .bd-go { height: 34px; padding: 0 14px; border-radius: 17px; background: #8A2BE2; color: #fff; font-weight: 700; font-size: 13px; flex: none; }
.bday-bar .bd-x { width: 28px; height: 28px; display: grid; place-items: center; color: #6b5a86; flex: none; }
.bday-bar .bd-x svg { width: 16px; height: 16px; }
.bd-form { display: grid; grid-template-columns: 80px 1fr; gap: 8px; }
.bd-form select { height: 46px; border-radius: 12px; border: 1px solid var(--line); background: var(--panel); color: inherit; padding: 0 10px; font: inherit; }
.bd-form .full { grid-column: 1 / -1; }
.bd-form label { font-size: 12.5px; color: var(--muted); margin: 4px 2px -4px; }
.info-row.bd-today { background: linear-gradient(90deg, rgba(255,105,180,.12), transparent); }
</style>`);

/* --- xabarni o'chirish --- */
function removeMessage(id, chatId) {
  const arr = S.msgs.get(chatId); const i = arr ? arr.findIndex((x) => x.id === id) : -1;
  if (i >= 0) arr.splice(i, 1);
  const c = S.chats.get(chatId);
  if (c?.last?.id === id) { c.last = arr?.filter((x) => x.id && !x.deleted).at(-1) || c.last; loadChats().catch(() => {}); }
  if (S.current === chatId) renderMessages();
  renderChatList();
}
function deleteDialog(m) {
  const c = S.chats.get(m.chat_id) || {}; const out = m.sender_id === S.me.id;
  const send = (forAll) => {
    closeModal();
    S.socket.emit('message:delete', { id: m.id, forAll }, (r) => { if (r?.error) { toast(t('not_sent')); loadMessages(m.chat_id); } });
    removeMessage(m.id, m.chat_id);
  };
  if (c.self) { // "Saqlangan xabarlar" — faqat o'zingizda
    modal(`<h3>${tm('del_msg_title')}</h3><p class="rn-hint">${esc(tm('del_msg_q'))}</p><div class="del-opts"><button class="danger" data-d="all">${tm('del_saved')}</button><button data-close>${tm('cancel_btn')}</button></div>`);
  } else {
    const canAll = out || c.type === 'private' || ['owner', 'admin'].includes(c.role);
    const peer = c.type === 'private' ? S.users.get(c.peer?.id)?.name || c.peer?.name : '';
    const allLabel = peer ? tm('del_for_all_p').replace('{n}', peer) : tm('del_for_all');
    modal(`<h3>${tm('del_msg_title')}</h3><p class="rn-hint">${esc(tm('del_msg_q'))}</p>
      <div class="del-opts">${canAll ? `<button class="danger" data-d="all">${esc(allLabel)}</button>` : ''}<button class="soft-danger" data-d="me">${tm('del_for_me')}</button><button data-close>${tm('cancel_btn')}</button></div>`);
  }
  $('#modal-card .del-opts').addEventListener('click', (e) => { const d = e.target.closest('[data-d]')?.dataset.d; if (d) send(d === 'all'); });
}

/* --- qo'ng'iroq ovozlari (baland, ilova ichida yaratiladi — fayl kerak emas) --- */
const Ring = {
  el: null, urls: {}, vibT: null,
  wav(fn, secs, rate = 22050) {
    const n = Math.floor(secs * rate), buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    const str = (o, s) => [...s].forEach((ch, i) => v.setUint8(o + i, ch.charCodeAt(0)));
    str(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); str(8, 'WAVE'); str(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) { const s = Math.max(-1, Math.min(1, fn(i / rate))); v.setInt16(44 + i * 2, s * 32767, true); }
    return URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
  },
  build() {
    if (this.urls.in) return;
    const tone = (f, tt) => Math.sin(2 * Math.PI * f * tt) + 0.35 * Math.sin(4 * Math.PI * f * tt) + 0.15 * Math.sin(6 * Math.PI * f * tt);
    // kiruvchi: ikki marta "trel" (balandroq), keyin tanaffus
    this.urls.in = this.wav((x) => {
      const seg = x < 1 ? x : x >= 1.2 && x < 2.2 ? x - 1.2 : -1; if (seg < 0) return 0;
      const note = Math.floor(seg / 0.065) % 2 ? 1046.5 : 784; const env = Math.min(1, seg / 0.02, (1 - seg) / 0.05);
      return 0.92 * env * Math.tanh(1.8 * tone(note, x));
    }, 3.4);
    // chiquvchi (chaqirilmoqda): 425 Hz, 1 s ovoz — 3 s jimlik
    this.urls.out = this.wav((x) => (x < 1 ? 0.55 * Math.min(1, x / 0.02, (1 - x) / 0.02) * Math.sin(2 * Math.PI * 425 * x) : 0), 4);
  },
  unlock() { // birinchi bosishda ovoz elementini "ruxsat etilgan" qilib qo'yamiz (keyin o'zi chalinishi uchun)
    this.build(); if (this.el) return;
    this.el = new Audio(); this.el.preload = 'auto'; this.el.src = this.urls.out; this.el.muted = true;
    this.el.play().then(() => { this.el.pause(); this.el.muted = false; }).catch(() => { this.el.muted = false; });
  },
  async play(kind) {
    this.build(); if (!this.el) { this.el = new Audio(); }
    const a = this.el; a.muted = false; a.loop = true; a.volume = 1; a.src = this.urls[kind]; a.currentTime = 0;
    if (kind === 'in') { navigator.vibrate?.([700, 300, 700]); this.vibT = setInterval(() => navigator.vibrate?.([700, 300, 700]), 3400); }
    await a.play();
  },
  stop() { clearInterval(this.vibT); this.vibT = null; navigator.vibrate?.(0); if (this.el) { this.el.pause(); this.el.loop = false; } },
};
document.addEventListener('pointerdown', () => Ring.unlock(), { once: true, capture: true });
{
  const baseTone = Call.tone.bind(Call);
  Call.tone = function (kind) {
    baseTone(null); Ring.stop(); Ring.cur = kind || null;
    if (!kind) return;
    Ring.cur = kind;
    Ring.play(kind === 'ring' ? 'in' : 'out').catch((e) => { if (e?.name !== 'AbortError' && Ring.cur === kind && Call.active && !Call.startedAt) baseTone(kind); }); // ruxsat bo'lmasa — eski signal
  };
}

/* --- tug'ilgan kun --- */
const pad2 = (n) => String(n).padStart(2, '0');
const todayMD = () => { const d = new Date(); return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; };
function fmtBday(b, withAge = true) {
  if (!b) return '';
  const [y, mo, d] = b.split('-').map(Number); const months = tm('months');
  let s = LANG === 'en' ? `${months[mo - 1]} ${d}` : LANG === 'ru' ? `${d} ${months[mo - 1]}` : `${d}-${months[mo - 1]}`;
  if (y) { s += ' ' + y; if (withAge) { const n = new Date(); let age = n.getFullYear() - y; if (n.getMonth() + 1 < mo || (n.getMonth() + 1 === mo && n.getDate() < d)) age--; s += ` (${tm('years_old').replace('{n}', age)})`; } }
  return s;
}
const isBdayToday = (b) => !!b && b.slice(5) === todayMD();
function birthdayModal() {
  const cur = S.me.birthday ? S.me.birthday.split('-').map(Number) : [0, 0, 0];
  const months = tm('months'); const yNow = new Date().getFullYear();
  modal(`<h3>${tm('bday')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <p class="rn-hint">${esc(tm('bday_hint'))}</p>
    <div class="bd-form">
      <label>${tm('bday_day')}</label><label>${tm('bday_month')}</label>
      <select id="bd-d">${Array.from({ length: 31 }, (_, i) => `<option value="${i + 1}" ${cur[2] === i + 1 ? 'selected' : ''}>${i + 1}</option>`).join('')}</select>
      <select id="bd-m">${months.map((m, i) => `<option value="${i + 1}" ${cur[1] === i + 1 ? 'selected' : ''}>${m}</option>`).join('')}</select>
      <label class="full">${tm('bday_year')}</label>
      <select id="bd-y" class="full"><option value="0">${tm('bday_noyear')}</option>${Array.from({ length: yNow - 1929 }, (_, i) => yNow - i).map((y) => `<option value="${y}" ${cur[0] === y ? 'selected' : ''}>${y}</option>`).join('')}</select>
    </div>
    <p class="err" id="bd-err"></p>
    <button class="btn-primary" id="bd-save">${t('save')}</button>
    ${S.me.birthday ? `<button class="rn-reset" id="bd-del">${tm('bday_remove')}</button>` : ''}`);
  const save = async (date) => {
    try { S.me = await api('/api/profile/birthday', { body: { date } }); closeModal(); toast(tm('bday_saved')); refreshMyProfile(); Birthdays.render(); }
    catch (e) { $('#bd-err').textContent = e.message; }
  };
  $('#bd-save').onclick = () => { const y = +$('#bd-y').value, m = +$('#bd-m').value, d = +$('#bd-d').value; save(`${y ? y : '0000'}-${pad2(m)}-${pad2(d)}`); };
  $('#bd-del')?.addEventListener('click', () => save(''));
}
{
  const baseRP = renderProfile;
  renderProfile = async function (el, user, opts = {}) {
    await baseRP(el, user, opts);
    const u = opts.self ? S.me : PP.user; if (!u || PP.el !== el) return;
    const card = el.querySelector('.pp-card'); if (!card) return;
    const today = isBdayToday(u.birthday);
    if (opts.self) {
      card.insertAdjacentHTML('afterbegin', `<button class="info-row act" data-x9="bday">🎂 ${u.birthday ? `${tm('bday')}: ${esc(fmtBday(u.birthday))}` : tm('bday_set')}</button>`);
      card.querySelector('[data-x9="bday"]').onclick = birthdayModal;
    } else if (u.birthday) {
      card.insertAdjacentHTML('beforeend', `<div class="info-row${today ? ' bd-today' : ''}"><small>🎂 ${tm('bday')}</small>${esc(fmtBday(u.birthday))}${today ? `<br><b>${tm('bday_is_today')}</b>` : ''}</div>`);
    }
    if (today) { const nm = el.querySelector('.pp-name'); if (nm && !nm.textContent.includes('🎂')) nm.textContent += ' 🎂'; }
  };
}
const Birthdays = {
  list: [], md: '',
  async load() {
    this.md = todayMD();
    this.list = await api('/api/birthdays?md=' + this.md).catch(() => []);
    this.list.forEach((u) => S.users.set(u.id, { ...S.users.get(u.id), ...u }));
    this.render();
  },
  render() {
    let bar = $('#bday-bar');
    if (!bar) { $('#chat-list').insertAdjacentHTML('beforebegin', '<div class="bday-bar hidden" id="bday-bar"></div>'); bar = $('#bday-bar'); }
    const key = 'birga_bday_hide'; const hidden = store.get(key) === new Date().toDateString();
    const people = this.list.map((u) => S.users.get(u.id) || u).filter((u) => !u.deleted);
    const self = isBdayToday(S.me?.birthday);
    if (hidden || (!people.length && !self)) { bar.classList.add('hidden'); return; }
    let html;
    if (people.length) {
      const names = people.slice(0, 3).map((u) => `<b>${esc(u.name)}</b>`).join(', ') + (people.length > 3 ? ` +${people.length - 3}` : '');
      html = `<span class="bd-ic">🎂</span><span class="bd-tx">${tm(people.length > 1 ? 'bday_today_many' : 'bday_today_one').replace('{n}', names)}</span><button class="bd-go" data-bd="${people[0].id}">${tm('bday_congrats')}</button>`;
    } else html = `<span class="bd-ic">🎉</span><span class="bd-tx">${tm('bday_self').replace('{n}', `<b>${esc(S.me.name || '')}</b>`)}</span>`;
    bar.innerHTML = html + `<button class="bd-x" data-bdx="1">${icon('close')}</button>`;
    bar.classList.remove('hidden');
    bar.onclick = async (e) => {
      if (e.target.closest('[data-bdx]')) { store.set(key, new Date().toDateString()); bar.classList.add('hidden'); return; }
      const g = e.target.closest('[data-bd]'); if (!g) return;
      // bir nechta odam bo'lsa — navbatma-navbat tabriklash uchun ro'yxat
      const go = async (uid) => { closeModal(); const c = await startChatWith(uid); if (c) setTimeout(() => { textEl.value = tm('bday_msg'); textEl.dispatchEvent(new Event('input')); textEl.focus(); }, 400); };
      if (people.length === 1) return go(people[0].id);
      modal(`<h3>🎂 ${tm('bday_congrats')} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="chat-pick">${people.map((u) => `<button data-uid="${u.id}">${avatar(u, 'sm')}<b>${esc(u.name)}</b></button>`).join('')}</div>`);
      $('#modal-card .chat-pick').onclick = (ev) => { const b = ev.target.closest('[data-uid]'); if (b) go(+b.dataset.uid); };
    };
  },
};
{
  const baseLA = loadAliases;
  loadAliases = async function () { await baseLA(); Birthdays.load(); };
  // kun almashsa (ilova ochiq qolgan bo'lsa) — qayta tekshirish
  document.addEventListener('visibilitychange', () => { if (!document.hidden && S.me && Birthdays.md && Birthdays.md !== todayMD()) Birthdays.load(); });
}

/* ======================= v11: Birga foydalanuvchilari soni (tepa o'ng burchakda, jonli) ======================= */
try {
  Object.assign(I18N.uz, { users_count_title: 'Birga foydalanuvchilari', users_count_text: 'Hozir Birga’dan {n} kishi foydalanmoqda', users_count_hint: 'Har bir yangi ro‘yxatdan o‘tgan odam bilan bu son o‘sib boradi.', invite_friends: 'Do‘stlarni taklif qilish' });
  Object.assign(I18N.ru, { users_count_title: 'Пользователи Birga', users_count_text: 'Сейчас Birga пользуются {n} человек', users_count_hint: 'С каждой новой регистрацией число растёт.', invite_friends: 'Пригласить друзей' });
  Object.assign(I18N.en, { users_count_title: 'Birga users', users_count_text: '{n} people are using Birga', users_count_hint: 'The number grows with every new sign-up.', invite_friends: 'Invite friends' });
} catch {}
document.head.insertAdjacentHTML('beforeend', `<style id="birga-v11">
.user-count { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 12px 0 10px; border-radius: 18px; background: var(--active, rgba(31,107,255,.1)); color: var(--blue, #1F6BFF); font-weight: 800; font-size: 14.5px; white-space: nowrap; flex: none; }
.user-count svg { width: 19px; height: 19px; }
.user-count b { font-variant-numeric: tabular-nums; }
.user-count.bump { animation: ucBump .7s ease; }
@keyframes ucBump { 0% { transform: scale(1); } 30% { transform: scale(1.18); background: #22C55E; color: #fff; } 100% { transform: scale(1); } }
.uc-big { text-align: center; padding: 6px 0 4px; }
.uc-big b { display: block; font-size: 44px; font-weight: 900; background: var(--grad, linear-gradient(135deg,#00A8D6,#1F6BFF,#8A2BE2)); -webkit-background-clip: text; background-clip: text; color: transparent; line-height: 1.1; }
.uc-big p { margin: 6px 0 0; color: var(--muted); font-size: 14px; }
</style>`);
const UserCount = {
  n: null,
  fmt(n) { return n >= 100000 ? Math.floor(n / 1000) + 'K' : n.toLocaleString('ru-RU').replace(/ /g, ' '); },
  set(n) {
    n = Number(n); if (!isFinite(n)) return;
    const up = this.n != null && n > this.n; this.n = n;
    const b = $('#btn-new-top'); if (!b) return;
    if (!b.classList.contains('user-count')) { b.className = 'user-count'; b.title = t('users_count_title'); }
    b.innerHTML = `${icon('group')}<b>${this.fmt(n)}</b>`;
    if (up) { b.classList.remove('bump'); void b.offsetWidth; b.classList.add('bump'); }
  },
  async load() { try { const r = await fetch('/api/stats/users', { cache: 'no-store' }).then((x) => x.json()); this.set(r.n); } catch {} },
  info() {
    modal(`<h3>${t('users_count_title')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="uc-big"><b>${this.n != null ? this.fmt(this.n) : '…'}</b><p>${esc(t('users_count_text').replace('{n}', this.n != null ? this.fmt(this.n) : '…'))}</p><p>${esc(t('users_count_hint'))}</p></div>
      <button class="btn-primary" id="uc-invite" style="margin-top:14px">${icon('share')} ${t('invite_friends')}</button>`);
    $('#uc-invite').onclick = () => { closeModal(); invite(); };
  },
};
$('#btn-new-top').onclick = () => UserCount.info();
UserCount.load();
{
  const baseCS = connectSocket;
  connectSocket = async function () { await baseCS(); S.socket?.on('stats:users', ({ n }) => UserCount.set(n)); };
}

/* ======================= v12: bloklash/shikoyat, admin panel, O'yinlar bo'limi, yangi pastki menyu ======================= */
try {
  Object.assign(I18N.uz, { block: 'Bloklash', unblock: 'Blokdan chiqarish', report: 'Shikoyat qilish', blocked_list: 'Bloklanganlar', no_blocked: 'Hech kim bloklanmagan',
    block_q: '{n} bloklansinmi? U sizga yoza va qo‘ng‘iroq qila olmaydi.', blocked_ok: 'Bloklandi', unblocked_ok: 'Blokdan chiqarildi', you_blocked_bar: 'Siz bu foydalanuvchini bloklagansiz',
    cant_send_blocked: 'Xabar yuborib bo‘lmaydi: foydalanuvchi sizni bloklagan', you_blocked_msg: 'Avval blokdan chiqaring',
    report_title: 'Shikoyat', report_why: 'Sababini tanlang', r_spam: 'Spam / reklama', r_abuse: 'Haqorat yoki tahdid', r_fraud: 'Firibgarlik', r_adult: 'Nomaqbul (18+) kontent', r_violence: 'Zo‘ravonlik', r_other: 'Boshqa',
    report_details: 'Izoh (ixtiyoriy)', report_block: 'Shu bilan birga bloklash', report_send: 'Yuborish', report_ok: 'Shikoyat yuborildi. Rahmat!',
    games: 'O‘yinlar', games_sub: 'Do‘stlaringiz bilan rekord uchun bellashing', admin: 'Admin panel', a_stats: 'Statistika', a_users: 'Foydalanuvchilar', a_reports: 'Shikoyatlar',
    a_total: 'Jami foydalanuvchi', a_today: 'Bugun yangi', a_week: '7 kunda yangi', a_active: '24 soatda faol', a_online: 'Hozir onlayn', a_msgs: 'Bugungi xabarlar', a_msgs_all: 'Jami xabarlar',
    a_groups: 'Guruhlar', a_channels: 'Kanallar', a_banned: 'Bloklangan akkauntlar', a_signups: 'Ro‘yxatdan o‘tish (30 kun)', a_ban: 'Bloklash', a_unban: 'Blokdan chiqarish', a_ban_q: '{n} akkaunti butunlay bloklansinmi? U Birga’ga kira olmaydi.',
    a_no_reports: 'Ochiq shikoyat yo‘q', a_dismiss: 'Rad etish', a_del_msg: 'Xabarni o‘chirish', a_ban_user: 'Akkauntni bloklash', a_reporter: 'Shikoyatchi', a_joined: 'Qo‘shilgan', a_seen: 'Oxirgi', a_search: 'Ism, @username yoki email' });
  Object.assign(I18N.ru, { block: 'Заблокировать', unblock: 'Разблокировать', report: 'Пожаловаться', blocked_list: 'Заблокированные', no_blocked: 'Никто не заблокирован',
    block_q: 'Заблокировать {n}? Он не сможет писать и звонить вам.', blocked_ok: 'Заблокирован', unblocked_ok: 'Разблокирован', you_blocked_bar: 'Вы заблокировали этого пользователя',
    cant_send_blocked: 'Нельзя отправить: пользователь вас заблокировал', you_blocked_msg: 'Сначала разблокируйте',
    report_title: 'Жалоба', report_why: 'Выберите причину', r_spam: 'Спам / реклама', r_abuse: 'Оскорбления или угрозы', r_fraud: 'Мошенничество', r_adult: 'Неприемлемый (18+) контент', r_violence: 'Насилие', r_other: 'Другое',
    report_details: 'Комментарий (необязательно)', report_block: 'Также заблокировать', report_send: 'Отправить', report_ok: 'Жалоба отправлена. Спасибо!',
    games: 'Игры', games_sub: 'Соревнуйтесь с друзьями за рекорд', admin: 'Админ-панель', a_stats: 'Статистика', a_users: 'Пользователи', a_reports: 'Жалобы',
    a_total: 'Всего пользователей', a_today: 'Новых сегодня', a_week: 'Новых за 7 дней', a_active: 'Активны за 24 ч', a_online: 'Сейчас онлайн', a_msgs: 'Сообщений сегодня', a_msgs_all: 'Всего сообщений',
    a_groups: 'Группы', a_channels: 'Каналы', a_banned: 'Заблокированные аккаунты', a_signups: 'Регистрации (30 дней)', a_ban: 'Заблокировать', a_unban: 'Разблокировать', a_ban_q: 'Заблокировать аккаунт {n}? Он не сможет войти в Birga.',
    a_no_reports: 'Открытых жалоб нет', a_dismiss: 'Отклонить', a_del_msg: 'Удалить сообщение', a_ban_user: 'Заблокировать аккаунт', a_reporter: 'Пожаловался', a_joined: 'Регистрация', a_seen: 'Был(а)', a_search: 'Имя, @username или email' });
  Object.assign(I18N.en, { block: 'Block', unblock: 'Unblock', report: 'Report', blocked_list: 'Blocked users', no_blocked: 'No blocked users',
    block_q: 'Block {n}? They won’t be able to message or call you.', blocked_ok: 'Blocked', unblocked_ok: 'Unblocked', you_blocked_bar: 'You blocked this user',
    cant_send_blocked: 'Can’t send: this user has blocked you', you_blocked_msg: 'Unblock first',
    report_title: 'Report', report_why: 'Choose a reason', r_spam: 'Spam / ads', r_abuse: 'Abuse or threats', r_fraud: 'Fraud', r_adult: 'Inappropriate (18+) content', r_violence: 'Violence', r_other: 'Other',
    report_details: 'Comment (optional)', report_block: 'Also block this user', report_send: 'Send', report_ok: 'Report sent. Thank you!',
    games: 'Games', games_sub: 'Compete with friends for the high score', admin: 'Admin panel', a_stats: 'Statistics', a_users: 'Users', a_reports: 'Reports',
    a_total: 'Total users', a_today: 'New today', a_week: 'New in 7 days', a_active: 'Active in 24h', a_online: 'Online now', a_msgs: 'Messages today', a_msgs_all: 'Total messages',
    a_groups: 'Groups', a_channels: 'Channels', a_banned: 'Banned accounts', a_signups: 'Sign-ups (30 days)', a_ban: 'Ban', a_unban: 'Unban', a_ban_q: 'Ban {n}’s account? They won’t be able to sign in.',
    a_no_reports: 'No open reports', a_dismiss: 'Dismiss', a_del_msg: 'Delete message', a_ban_user: 'Ban account', a_reporter: 'Reporter', a_joined: 'Joined', a_seen: 'Seen', a_search: 'Name, @username or email' });
} catch {}
document.querySelector('symbol#i-mic')?.parentNode.insertAdjacentHTML('beforeend',
  '<symbol id="i-game" viewBox="0 0 24 24"><path fill="currentColor" d="M7.5 6h9a5.5 5.5 0 0 1 5.4 6.6l-1 5a3 3 0 0 1-5.2 1.5L14 17h-4l-1.7 2.1a3 3 0 0 1-5.2-1.5l-1-5A5.5 5.5 0 0 1 7.5 6ZM8 9a1 1 0 0 0-1 1v1H6a1 1 0 1 0 0 2h1v1a1 1 0 1 0 2 0v-1h1a1 1 0 1 0 0-2H9v-1a1 1 0 0 0-1-1Zm8.5 0a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5Zm-2 3a1.25 1.25 0 1 0 0 2.5 1.25 1.25 0 0 0 0-2.5Z"/></symbol>' +
  '<symbol id="i-shield" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2.2a1 1 0 0 1 .4.1l7 3a1 1 0 0 1 .6.9V11c0 4.9-3.4 9.3-7.8 10.8a1 1 0 0 1-.6 0C7.4 20.3 4 15.9 4 11V6.2a1 1 0 0 1 .6-.9l7-3a1 1 0 0 1 .4-.1Zm3.7 6.6a1 1 0 0 0-1.4 0L11 12.1l-1.3-1.3a1 1 0 0 0-1.4 1.4l2 2a1 1 0 0 0 1.4 0l4-4a1 1 0 0 0 0-1.4Z"/></symbol>' +
  '<symbol id="i-block" viewBox="0 0 24 24"><path fill="currentColor" d="M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20Zm5.3 4.3L6.3 17.3A8 8 0 0 0 17.3 6.3ZM12 4a8 8 0 0 0-6.3 12.9L16.9 5.7A8 8 0 0 0 12 4Z"/></symbol>' +
  '<symbol id="i-flag" viewBox="0 0 24 24"><path fill="currentColor" d="M5 2a1 1 0 0 1 1 1v.4c1.7-.8 3.7-.9 5.6-.1 1.6.6 3.3.6 4.9 0l1.1-.4A1 1 0 0 1 19 3.8v9a1 1 0 0 1-.6.9l-1.2.5c-2 .8-4.2.8-6.2 0-1.6-.6-3.4-.5-5 .3V21a1 1 0 1 1-2 0V3a1 1 0 0 1 1-1Z"/></symbol>');

document.head.insertAdjacentHTML('beforeend', `<style id="birga-v12">
/* --- yangi pastki menyu: tugmalar ko'p bo'lsa ham kichraymaydi, yonga suriladi --- */
.bottom-nav { display: flex; justify-content: flex-start; gap: 2px; overflow-x: auto; overflow-y: hidden; scroll-snap-type: x proximity; scrollbar-width: none; -webkit-overflow-scrolling: touch;
  padding: 6px 6px calc(6px + env(safe-area-inset-bottom)); position: relative; mask-image: linear-gradient(90deg, transparent 0, #000 10px, #000 calc(100% - 18px), transparent 100%); -webkit-mask-image: linear-gradient(90deg, transparent 0, #000 10px, #000 calc(100% - 18px), transparent 100%); }
.bottom-nav::-webkit-scrollbar { display: none; }
.bottom-nav button { flex: 1 0 70px; min-width: 70px; max-width: 110px; scroll-snap-align: center; gap: 3px; padding: 7px 4px 6px; border-radius: 16px; font-size: 11.5px; letter-spacing: -.1px; transition: background .15s, color .15s, transform .1s; }
.bottom-nav button > span:last-child { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.bottom-nav button:active { transform: scale(.94); }
.bottom-nav .nb { height: 28px; width: 46px; border-radius: 14px; transition: background .15s; }
.bottom-nav .nb svg { width: 25px; height: 25px; }
.bottom-nav button.on { background: none; }
.bottom-nav button.on .nb { background: var(--active, rgba(31,107,255,.12)); }
.bottom-nav button.on span:last-child { font-weight: 800; }
/* --- o'yinlar --- */
#pane-games .scroll { padding: 4px 14px 90px; }
.gm-sub { color: var(--muted); font-size: 14px; margin: -2px 0 12px; }
.gm-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.gm-tile { position: relative; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 14px; min-height: 118px; border-radius: 20px; color: #fff; text-align: left; overflow: hidden;
  background: linear-gradient(140deg, var(--g1), var(--g2)); box-shadow: 0 8px 20px rgba(15,23,42,.14); transition: transform .12s; }
.gm-tile:active { transform: scale(.96); }
.gm-tile .gm-e { font-size: 40px; line-height: 1; margin-bottom: auto; filter: drop-shadow(0 3px 4px rgba(0,0,0,.25)); }
.gm-tile b { font-size: 16px; font-weight: 800; }
.gm-tile small { font-size: 12.5px; opacity: .9; font-weight: 700; }
.gm-tile::after { content: ''; position: absolute; right: -24px; top: -24px; width: 90px; height: 90px; border-radius: 50%; background: rgba(255,255,255,.14); }
.gm-page { position: fixed; inset: 0; z-index: 36; display: flex; flex-direction: column; background: linear-gradient(160deg, var(--g1, #1F6BFF), var(--g2, #8A2BE2)); color: #fff; }
.gm-head { display: flex; align-items: center; gap: 10px; padding: calc(8px + env(safe-area-inset-top)) 10px 6px; }
.gm-title { flex: 1; font-weight: 800; font-size: 17px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gm-stats { display: flex; align-items: center; gap: 8px; }
.gm-stats #gm-info { font-weight: 700; font-size: 13.5px; opacity: .95; }
.gm-sc { display: flex; flex-direction: column; align-items: center; min-width: 50px; padding: 3px 8px; border-radius: 12px; background: rgba(0,0,0,.2); }
.gm-sc small { font-size: 10.5px; opacity: .85; } .gm-sc b { font-size: 17px; line-height: 1.1; }
.gm-extra { display: flex; justify-content: center; } .gm-extra:empty { display: none; }
.gm-extra button { margin: 2px 0 4px; padding: 7px 16px; border-radius: 18px; background: rgba(0,0,0,.25); color: #fff; font-weight: 700; }
.gm-stage { flex: 1; min-height: 0; display: grid; place-items: center; padding-bottom: env(safe-area-inset-bottom); }
.gm-cv { border-radius: 16px; box-shadow: 0 12px 34px rgba(0,0,0,.35); touch-action: none; user-select: none; -webkit-user-select: none; }
.gm-over { position: absolute; inset: 0; display: grid; place-items: center; background: rgba(2,6,23,.55); backdrop-filter: blur(3px); padding: 20px; }
.gm-card { width: min(340px, 100%); background: var(--panel, #fff); color: var(--text, #111); border-radius: 24px; padding: 22px; text-align: center; box-shadow: 0 20px 50px rgba(0,0,0,.35); animation: pop .2s; }
.gm-card h3 { margin: 0; font-size: 18px; color: var(--muted); }
.gm-big { font-size: 64px; font-weight: 900; line-height: 1.1; background: linear-gradient(135deg, var(--g1), var(--g2)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.gm-rec { margin: 4px 0; font-weight: 800; } .gm-rank { margin: 0 0 14px; color: var(--muted); font-size: 14px; min-height: 18px; }
.gm-row { display: flex; gap: 8px; margin-top: 8px; }
.gm-row button { flex: 1; height: 44px; border-radius: 14px; font-weight: 700; background: var(--panel-2, rgba(127,127,127,.12)); display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
.gm-row button svg { width: 17px; height: 17px; }
.gm-top { max-height: 60vh; overflow: auto; }
.gm-tr { display: flex; align-items: center; gap: 10px; padding: 8px 6px; border-radius: 12px; }
.gm-tr.me { background: var(--active, rgba(31,107,255,.1)); }
.gm-tr b { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gm-pos { width: 28px; text-align: center; font-weight: 800; } .gm-pts { font-weight: 800; color: var(--blue, #1F6BFF); }
/* --- bloklash / shikoyat --- */
.rep-list { display: flex; flex-direction: column; gap: 6px; margin: 6px 0 10px; }
.rep-list label { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.08)); cursor: pointer; font-weight: 600; }
.rep-list input { accent-color: var(--danger, #E5484D); width: 18px; height: 18px; }
.rep-chk { display: flex; align-items: center; gap: 10px; margin: 8px 2px 12px; font-size: 14px; }
.blk-bar { display: flex; align-items: center; justify-content: center; gap: 12px; flex-wrap: wrap; }
.pp-card .act.danger { color: var(--danger, #E5484D); }
.bl-row { display: flex; align-items: center; gap: 10px; padding: 8px 2px; }
.bl-row b { flex: 1; }
.bl-row button { padding: 7px 12px; border-radius: 12px; font-weight: 700; background: var(--panel-2, rgba(127,127,127,.12)); }
/* --- admin panel --- */
.adm-page { position: fixed; inset: 0; z-index: 37; background: var(--bg, #F3F6FA); display: flex; flex-direction: column; color: var(--text); }
.adm-head { display: flex; align-items: center; gap: 10px; padding: calc(8px + env(safe-area-inset-top)) 12px 8px; background: var(--panel); border-bottom: 1px solid var(--line); }
.adm-head h2 { margin: 0; font-size: 19px; flex: 1; display: flex; align-items: center; gap: 8px; } .adm-head h2 svg { width: 22px; height: 22px; color: var(--blue); }
.adm-tabs { display: flex; gap: 6px; padding: 8px 12px; background: var(--panel); border-bottom: 1px solid var(--line); overflow-x: auto; }
.adm-tabs button { padding: 8px 14px; border-radius: 18px; font-weight: 700; background: var(--panel-2, rgba(127,127,127,.1)); white-space: nowrap; }
.adm-tabs button.on { background: var(--blue, #1F6BFF); color: #fff; }
.adm-tabs .cnt { display: inline-block; min-width: 18px; padding: 0 5px; margin-left: 4px; border-radius: 9px; background: var(--danger, #E5484D); color: #fff; font-size: 11px; }
.adm-body { flex: 1; overflow: auto; padding: 12px 12px 40px; max-width: 900px; width: 100%; margin: 0 auto; }
.adm-kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; }
.adm-kpi { background: var(--panel); border-radius: 16px; padding: 12px 14px; box-shadow: 0 1px 3px rgba(0,0,0,.05); }
.adm-kpi small { color: var(--muted); font-size: 12.5px; display: block; } .adm-kpi b { font-size: 26px; font-weight: 900; }
.adm-chart { background: var(--panel); border-radius: 16px; padding: 14px; margin-top: 12px; }
.adm-chart h4 { margin: 0 0 10px; font-size: 14px; color: var(--muted); }
.adm-bars { display: flex; align-items: flex-end; gap: 3px; height: 120px; }
.adm-bars i { flex: 1; background: linear-gradient(180deg, #1F6BFF, #00A8D6); border-radius: 4px 4px 1px 1px; min-height: 2px; position: relative; }
.adm-bars i[data-n]:hover::after { content: attr(data-n); position: absolute; bottom: 100%; left: 50%; transform: translateX(-50%); font-size: 11px; background: #0F172A; color: #fff; padding: 2px 5px; border-radius: 5px; white-space: nowrap; }
.adm-axis { display: flex; justify-content: space-between; font-size: 11px; color: var(--muted); margin-top: 4px; }
.adm-search { width: 100%; height: 44px; border-radius: 14px; border: 1px solid var(--line); background: var(--panel); padding: 0 14px; font: inherit; color: inherit; margin-bottom: 10px; }
.adm-u, .adm-r { display: flex; gap: 10px; align-items: center; background: var(--panel); border-radius: 14px; padding: 10px 12px; margin-bottom: 8px; }
.adm-u .inf, .adm-r .inf { flex: 1; min-width: 0; }
.adm-u b, .adm-r b { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.adm-u small, .adm-r small { display: block; color: var(--muted); font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; }
.adm-u .tag-ban { color: #fff; background: var(--danger, #E5484D); border-radius: 8px; padding: 1px 6px; font-size: 11px; margin-left: 6px; }
.adm-u .tag-rep { color: #B45309; font-weight: 700; }
.adm-btn { padding: 8px 12px; border-radius: 12px; font-weight: 700; font-size: 13px; background: var(--panel-2, rgba(127,127,127,.12)); white-space: nowrap; }
.adm-btn.danger { background: var(--danger, #E5484D); color: #fff; }
.adm-r { flex-direction: column; align-items: stretch; }
.adm-r .snap { background: var(--panel-2, rgba(127,127,127,.08)); border-radius: 10px; padding: 8px 10px; font-size: 14px; white-space: pre-wrap; word-break: break-word; }
.adm-r .acts { display: flex; gap: 6px; flex-wrap: wrap; }
.adm-r .why { display: inline-block; padding: 2px 8px; border-radius: 8px; background: rgba(229,72,77,.12); color: var(--danger, #E5484D); font-weight: 700; font-size: 12.5px; }
</style>`);

/* --- yuborishda bloklash xabarlari --- */
{
  const map = { blocked: 'cant_send_blocked', you_blocked: 'you_blocked_msg' };
  const baseEmit = emitSend;
  emitSend = async function (payload) {
    try { return await baseEmit(payload); }
    catch (e) { if (map[e.message]) { e.message = t(map[e.message]); e.fatal = true; } throw e; }
  };
}

/* --- bloklash --- */
const Blocks = {
  set: new Set(),
  async load() { try { const l = await api('/api/blocks'); this.set = new Set(l.map((u) => u.id)); l.forEach((u) => S.users.set(u.id, { ...S.users.get(u.id), ...u })); } catch {} },
  has: (id) => Blocks.set.has(id),
  async toggle(u, on, silent) {
    if (on && !silent && !confirm(t('block_q').replace('{n}', u.name || ''))) return false;
    try { await api('/api/blocks/' + u.id, { body: { on } }); } catch (e) { toast(e.message); return false; }
    if (on) this.set.add(u.id); else this.set.delete(u.id);
    toast(t(on ? 'blocked_ok' : 'unblocked_ok'));
    const c = S.current && S.chats.get(S.current); if (c?.peer?.id === u.id) openChat(S.current);
    return true;
  },
};
function reportDialog(target) {
  const reasons = ['spam', 'abuse', 'fraud', 'adult', 'violence', 'other'];
  modal(`<h3>${t('report_title')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <p class="rn-hint">${t('report_why')}</p>
    <div class="rep-list">${reasons.map((r, i) => `<label><input type="radio" name="rep" value="${r}" ${i === 0 ? 'checked' : ''}>${t('r_' + r)}</label>`).join('')}</div>
    <input class="field" id="rep-d" maxlength="500" placeholder="${esc(t('report_details'))}">
    <label class="rep-chk"><input type="checkbox" id="rep-b" checked> ${t('report_block')}</label>
    <button class="btn-primary" id="rep-go" style="background:var(--danger,#E5484D);box-shadow:none">${t('report_send')}</button>`);
  $('#rep-go').onclick = async () => {
    const reason = $('#modal-card input[name="rep"]:checked')?.value || 'other'; const block = $('#rep-b').checked;
    try { await api('/api/reports', { body: { ...target, reason, details: $('#rep-d').value, block } }); closeModal(); toast(t('report_ok'), 2500);
      if (block) { const uid = target.userId || findMsg(target.messageId, S.current)?.sender_id; if (uid) { Blocks.set.add(uid); const c = S.current && S.chats.get(S.current); if (c?.peer?.id === uid) openChat(S.current); } } }
    catch (e) { toast(e.message); }
  };
}
// xabar menyusida "Shikoyat qilish"
$('#ctx').addEventListener('click', (e) => {
  const b = e.target.closest('[data-a="report"]'); if (!b) return;
  e.stopImmediatePropagation(); $('#ctx').classList.add('hidden'); if (S.ctxMsg?.id) reportDialog({ messageId: S.ctxMsg.id });
}, true);
{
  const baseCtx = openCtx;
  openCtx = function (x, y, m) {
    baseCtx(x, y, m);
    if (m.sender_id !== S.me.id && m.id && m.type !== 'call' && m.type !== 'service') {
      const del = $('#ctx [data-a="del"]');
      (del || $('#ctx')).insertAdjacentHTML(del ? 'beforebegin' : 'beforeend', `<button data-a="report" class="danger">${icon('flag')}${t('report')}</button>`);
      const el = $('#ctx'); const r = el.getBoundingClientRect(); el.style.top = Math.max(8, Math.min(r.top, innerHeight - el.offsetHeight - 8)) + 'px';
    }
  };
}
// profil: bloklash va shikoyat
{
  const baseRP = renderProfile;
  renderProfile = async function (el, user, opts = {}) {
    await baseRP(el, user, opts);
    const u = PP.user; if (opts.self || !u || PP.el !== el || u.deleted) return;
    const card = el.querySelector('.pp-card'); if (!card) return;
    const b = Blocks.has(u.id);
    card.insertAdjacentHTML('beforeend', `<button class="info-row act danger" data-x12="block">${icon('block')}${t(b ? 'unblock' : 'block')}</button><button class="info-row act danger" data-x12="report">${icon('flag')}${t('report')}</button>`);
    card.querySelector('[data-x12="block"]').onclick = async () => { if (await Blocks.toggle(u, !Blocks.has(u.id))) renderProfile(el, user, opts); };
    card.querySelector('[data-x12="report"]').onclick = () => reportDialog({ userId: u.id });
  };
}
// bloklangan odam bilan chat: yozish o'rniga "blokdan chiqarish"
{
  const baseOpen = openChat;
  openChat = async function (id) {
    const r = await baseOpen(id);
    const c = S.chats.get(id); const pid = c?.type === 'private' && !c.self ? c.peer?.id : null;
    if (pid && S.current === id && Blocks.has(pid)) {
      $('#composer').classList.add('hidden'); $('#btn-audio-call').classList.add('hidden'); $('#btn-video-call').classList.add('hidden');
      const bar = $('#channel-bar'); bar.classList.remove('hidden');
      bar.innerHTML = `<div class="blk-bar"><span class="muted-note">${esc(t('you_blocked_bar'))}</span><button class="link-btn" id="blk-un">${t('unblock')}</button></div>`;
      $('#blk-un').onclick = () => Blocks.toggle(S.users.get(pid) || c.peer, false);
    } else if (pid && S.current === id && !(S.users.get(pid) || c.peer)?.deleted && $('#channel-bar .blk-bar')) {
      $('#channel-bar').classList.add('hidden'); $('#composer').classList.remove('hidden'); $('#btn-audio-call').classList.remove('hidden'); $('#btn-video-call').classList.remove('hidden');
    }
    return r;
  };
}
// sozlamalar: bloklanganlar ro'yxati va admin panel
function blockedModal() {
  const draw = async () => {
    await Blocks.load();
    const list = [...Blocks.set].map((id) => S.users.get(id)).filter(Boolean);
    modal(`<h3>${t('blocked_list')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      ${list.length ? list.map((u) => `<div class="bl-row">${avatar({ ...u, online: false }, 'sm')}<b>${esc(u.name || '')}</b><button data-ub="${u.id}">${t('unblock')}</button></div>`).join('') : `<p class="empty-note">${esc(t('no_blocked'))}</p>`}`);
    $('#modal-card').onclick = async (e) => { const b = e.target.closest('[data-ub]'); if (!b) return; if (await Blocks.toggle(S.users.get(+b.dataset.ub) || { id: +b.dataset.ub }, false)) draw(); };
  };
  draw();
}
{
  $('#set-privacy')?.insertAdjacentHTML('afterend', `<button class="row-btn" id="set-blocked"><span class="ri c7"><svg><use href="#i-block"/></svg></span><span data-t12="blocked_list"></span></button>`);
  $('[data-set="email"]')?.parentElement?.insertAdjacentHTML('beforebegin', `<div class="group hidden" id="adm-group"><button class="row-btn" id="set-admin"><span class="ri c1"><svg><use href="#i-shield"/></svg></span><span><span data-t12="admin"></span><small id="adm-badge"></small></span></button></div>`);
  $('#set-blocked').onclick = blockedModal;
  $('#set-admin').onclick = () => Admin.open();
  const paint = () => { $$('[data-t12]').forEach((x) => (x.textContent = t(x.dataset.t12))); $('#adm-group')?.classList.toggle('hidden', !S.me?.isAdmin); };
  const baseRS = renderSettings; renderSettings = function () { baseRS(); paint(); if (S.me?.isAdmin) api('/api/admin/stats').then((s) => { const b = $('#adm-badge'); if (b) b.textContent = `${s.users} · ${s.reportsOpen ? '⚠️ ' + s.reportsOpen : '✓'}`; }).catch(() => {}); };
  setTimeout(paint, 0);
}

/* --- admin panel --- */
const Admin = {
  tab: 'stats',
  open() {
    if (!$('#adm-page')) {
      document.body.insertAdjacentHTML('beforeend', `<div class="adm-page hidden" id="adm-page"><div class="adm-head"><button class="icon-btn" id="adm-back">${icon('back')}</button><h2>${icon('shield')}<span>${t('admin')}</span></h2><button class="icon-btn" id="adm-ref">${icon('refresh')}</button></div>
        <div class="adm-tabs" id="adm-tabs"></div><div class="adm-body" id="adm-body"></div></div>`);
      $('#adm-back').onclick = () => $('#adm-page').classList.add('hidden');
      $('#adm-ref').onclick = () => this.render();
      $('#adm-tabs').onclick = (e) => { const b = e.target.closest('[data-at]'); if (b) { this.tab = b.dataset.at; this.render(); } };
      trackEl($('#adm-page'), 'admin', () => $('#adm-page').classList.add('hidden'));
    }
    $('#adm-page').classList.remove('hidden'); this.render();
  },
  async render() {
    const tabs = [['stats', t('a_stats')], ['users', t('a_users')], ['reports', t('a_reports')]];
    let stats = null; try { stats = await api('/api/admin/stats'); } catch (e) { $('#adm-body').innerHTML = `<p class="empty-note">${esc(e.message)}</p>`; return; }
    $('#adm-tabs').innerHTML = tabs.map(([k, n]) => `<button data-at="${k}" class="${this.tab === k ? 'on' : ''}">${n}${k === 'reports' && stats.reportsOpen ? `<span class="cnt">${stats.reportsOpen}</span>` : ''}</button>`).join('');
    const body = $('#adm-body');
    if (this.tab === 'stats') {
      const k = (n, v) => `<div class="adm-kpi"><small>${t(n)}</small><b>${v}</b></div>`;
      const max = Math.max(1, ...stats.signups.map((d) => d.n));
      body.innerHTML = `<div class="adm-kpis">${k('a_total', stats.users)}${k('a_today', stats.newToday)}${k('a_week', stats.new7)}${k('a_active', stats.active24)}${k('a_online', stats.online)}${k('a_msgs', stats.msgsToday)}${k('a_msgs_all', stats.msgsTotal)}${k('a_groups', stats.groups)}${k('a_channels', stats.channels)}${k('a_banned', stats.banned)}</div>
        <div class="adm-chart"><h4>${t('a_signups')}</h4><div class="adm-bars">${stats.signups.map((d) => `<i style="height:${Math.round((d.n / max) * 100)}%" data-n="${d.d.slice(5)}: ${d.n}"></i>`).join('')}</div>
        <div class="adm-axis"><span>${stats.signups[0].d.slice(5)}</span><span>${stats.signups[29].d.slice(5)}</span></div></div>`;
    }
    if (this.tab === 'users') {
      body.innerHTML = `<input class="adm-search" id="adm-q" placeholder="${esc(t('a_search'))}" value="${esc(this.q || '')}"><div id="adm-ul"></div>`;
      const load = async () => {
        const list = await api('/api/admin/users?q=' + encodeURIComponent(this.q || '')).catch(() => []);
        $('#adm-ul').innerHTML = list.map((u) => `<div class="adm-u">${avatar({ ...u, online: false }, 'sm')}<div class="inf"><b>${esc(u.name || '')}${u.banned ? `<span class="tag-ban">BAN</span>` : ''}${u.admin ? ' 🛡' : ''}</b>
          <small>${u.username ? '@' + esc(u.username) + ' · ' : ''}${esc(u.email || '')}</small><small>${t('a_joined')}: ${fmtDay(u.created_at)} · ${t('a_seen')}: ${u.last_seen ? fmtDay(u.last_seen) + ' ' + fmtTime(u.last_seen) : '—'}${u.reports ? ` · <span class="tag-rep">⚠️ ${u.reports}</span>` : ''}</small></div>
          ${u.admin ? '' : `<button class="adm-btn${u.banned ? '' : ' danger'}" data-ban="${u.id}" data-on="${u.banned ? 0 : 1}" data-n="${esc(u.name || '')}">${t(u.banned ? 'a_unban' : 'a_ban')}</button>`}</div>`).join('') || `<p class="empty-note">—</p>`;
      };
      let qt; $('#adm-q').oninput = (e) => { this.q = e.target.value; clearTimeout(qt); qt = setTimeout(load, 300); };
      body.onclick = async (e) => {
        const b = e.target.closest('[data-ban]'); if (!b) return; const on = b.dataset.on === '1';
        if (on && !confirm(t('a_ban_q').replace('{n}', b.dataset.n))) return;
        try { await api(`/api/admin/users/${b.dataset.ban}/ban`, { body: { on } }); load(); } catch (er) { toast(er.message); }
      };
      load();
    } else body.onclick = null;
    if (this.tab === 'reports') {
      const list = await api('/api/admin/reports').catch(() => []);
      const snap = (s) => (s ? (s.text ? esc(s.text) : '') + (s.file ? `${s.text ? '\n' : ''}📎 ${esc(s.type)}` : '') : '');
      body.innerHTML = list.length ? list.map((r) => `<div class="adm-r"><div style="display:flex;gap:10px;align-items:center">${avatar({ ...(r.user || {}), online: false }, 'sm')}<div class="inf"><b>${esc(r.user?.name || '?')}${r.user?.banned ? ' <span class="tag-ban">BAN</span>' : ''}</b>
          <small><span class="why">${t('r_' + r.reason)}</span> · ${fmtDay(r.created_at)} ${fmtTime(r.created_at)} · ${t('a_reporter')}: ${esc(r.reporter?.name || '?')}</small></div></div>
          ${r.snapshot ? `<div class="snap">${snap(r.snapshot)}</div>` : ''}${r.details ? `<small>💬 ${esc(r.details)}</small>` : ''}
          <div class="acts"><button class="adm-btn" data-ra="dismiss" data-id="${r.id}">${t('a_dismiss')}</button>${r.message_id ? `<button class="adm-btn" data-ra="delete_msg" data-id="${r.id}">${t('a_del_msg')}</button>` : ''}<button class="adm-btn danger" data-ra="ban" data-id="${r.id}">${t('a_ban_user')}</button></div></div>`).join('')
        : `<p class="empty-note">✓ ${esc(t('a_no_reports'))}</p>`;
      body.onclick = async (e) => {
        const b = e.target.closest('[data-ra]'); if (!b) return;
        if (b.dataset.ra === 'ban' && !confirm(t('a_ban_q').replace('{n}', ''))) return;
        try { await api('/api/admin/reports/' + b.dataset.id, { body: { action: b.dataset.ra } }); this.render(); } catch (er) { toast(er.message); }
      };
    }
  },
};

/* --- O'yinlar bo'limi --- */
{
  $('.sidebar #pane-settings')?.insertAdjacentHTML('beforebegin', `<section class="pane hidden" id="pane-games"><header class="pane-head"><h2 data-t12="games"></h2></header>
    <div class="scroll"><p class="gm-sub" data-t12="games_sub"></p><div class="gm-lobby" id="games-grid"></div></div></section>`);
  $('#bottom-nav [data-tab="chats"]')?.insertAdjacentHTML('afterend', `<button data-tab="games"><span class="nb">${icon('game')}</span><span data-t12="games"></span></button>`);
  $$('[data-t12]').forEach((x) => (x.textContent = t(x.dataset.t12)));
  let gamesLib = null;
  const loadGames = () => (window.BirgaGames ? Promise.resolve() : (gamesLib ||= loadScript('/games.js?v=' + (S.config?.v || Date.now().toString(36))).catch((e) => { gamesLib = null; throw e; })));
  const showGames = () => {
    $$('.sidebar .pane').forEach((p) => p.classList.toggle('hidden', p.id !== 'pane-games'));
    $$('#bottom-nav [data-tab]').forEach((b) => b.classList.toggle('on', b.dataset.tab === 'games'));
    TAB = 'games'; try { Reels.pause?.(); } catch {}
    $$('[data-t12]').forEach((x) => (x.textContent = t(x.dataset.t12)));
    loadGames().then(() => BirgaGames.renderLobby()).catch(() => toast(t('net_err')));
  };
  const inner = setTab, innerRaw = setTab.raw;
  setTab = function (name) {
    if (name === 'games') { if (TAB !== 'games') pushOverlay('tab:' + TAB); showGames(); return; }
    $('#pane-games')?.classList.add('hidden');
    return inner(name);
  };
  setTab.raw = (name) => { if (name === 'games') return showGames(); $('#pane-games')?.classList.add('hidden'); return innerRaw ? innerRaw(name) : inner(name); };
  // tanlangan bo'lim pastki menyuda doim ko'rinib tursin
  new MutationObserver(() => { const on = $('#bottom-nav button.on'); on?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' }); })
    .observe($('#bottom-nav'), { subtree: true, attributes: true, attributeFilter: ['class'] });
}
{
  const baseLA = loadAliases;
  loadAliases = async function () { await baseLA(); Blocks.load(); };
}

/* ======================= ILOVANI TELEFONGA O'RNATISH (PWA) ======================= */
let installPrompt = null;
// Android ilovasi (APK) — GitHub'dan to'g'ridan-to'g'ri yuklab olinadi
const APK_URL = 'https://raw.githubusercontent.com/coresani5-cloud/Birga/main/birga.apk';
const APK_T = {
  uz: { title: 'Birga ilovasini yuklab olish', btn: 'Ilovani yuklab olish (APK)', size: 'Android · 2.3 · 87 KB · brauzer kerak emas',
    steps: ['<b>“Ilovani yuklab olish”</b> ni bosing — <b>Birga.apk</b> yuklanadi', 'Yuklangan faylni oching', 'Telefon so‘rasa: <b>Sozlamalar → “Shu manbadan ruxsat berish”</b> ni yoqing', '<b>O‘rnatish</b> ni bosing — Birga ilovalar ro‘yxatida paydo bo‘ladi'],
    alt: 'Yoki brauzer orqali o‘rnatish', iosOnly: 'iPhone uchun APK yo‘q — quyidagi usul bilan o‘rnating:' },
  ru: { title: 'Скачать приложение Birga', btn: 'Скачать приложение (APK)', size: 'Android · 2.3 · 87 КБ · без браузера',
    steps: ['Нажмите <b>«Скачать приложение»</b> — загрузится <b>Birga.apk</b>', 'Откройте скачанный файл', 'Если телефон спросит: <b>Настройки → «Разрешить из этого источника»</b>', 'Нажмите <b>Установить</b> — Birga появится в списке приложений'],
    alt: 'Или установить через браузер', iosOnly: 'Для iPhone APK нет — установите так:' },
  en: { title: 'Download the Birga app', btn: 'Download app (APK)', size: 'Android · 2.3 · 87 KB · no browser needed',
    steps: ['Tap <b>“Download app”</b> — <b>Birga.apk</b> will download', 'Open the downloaded file', 'If asked: <b>Settings → “Allow from this source”</b>', 'Tap <b>Install</b> — Birga appears in your app list'],
    alt: 'Or install via the browser', iosOnly: 'There is no APK for iPhone — install like this:' },
};
const isAndroid = () => /android/i.test(navigator.userAgent);
// Birga ilovasi (APK) ichida ochilganmi?
try { if (document.referrer.startsWith('android-app://uz.birga.app')) store.set('birga_in_app', '1'); } catch {}
const inApp = () => store.get('birga_in_app') === '1';
const isStandalone = () => inApp() || matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
function refreshInstall() { $$('[data-install]').forEach((b) => b.classList.toggle('hidden', isStandalone())); }
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installPrompt = e; refreshInstall(); });
window.addEventListener('appinstalled', () => { installPrompt = null; toast(t('installed_ok')); refreshInstall(); });
async function pwaInstall() {
  if (installPrompt) { closeModal(); installPrompt.prompt(); await installPrompt.userChoice.catch(() => {}); installPrompt = null; return true; }
  return false;
}
// Ilovani o'rnatish: APK fayl emas — brauzerning o'zi bitta bosishda haqiqiy ilova sifatida o'rnatadi (Android Chrome: WebAPK)
const INST = {
  uz: { title: 'Birga ilovasini o‘rnatish', btn: 'O‘rnatish', sub: 'Fayl yuklab olinmaydi · bir necha soniyada o‘rnatiladi · ilovalar ro‘yxatida paydo bo‘ladi',
    done: 'Birga allaqachon o‘rnatilgan — uni bosh ekrandan oching', open_chrome: 'Chrome’da ochish', chrome_hint: 'Eng oson yo‘l — Chrome brauzerida ochib, “O‘rnatish”ni bosish.',
    samsung: ['Pastdagi menyu (<b>≡</b>) ni oching', '<b>“Sahifani qo‘shish” → “Bosh ekran”</b> ni tanlang', '<b>Qo‘shish</b> ni bosing'],
    desktop: ['Manzil satrining o‘ng tomonidagi <b>⊕ O‘rnatish</b> belgisini bosing', '<b>O‘rnatish</b> ni tasdiqlang'],
    other: 'Boshqa usul: Android ilova fayli (APK)', banner: 'Birga’ni telefoningizga ilova qilib o‘rnating', banner_btn: 'O‘rnatish' },
  ru: { title: 'Установить Birga', btn: 'Установить', sub: 'Без скачивания файлов · за пару секунд · появится в списке приложений',
    done: 'Birga уже установлен — откройте его с главного экрана', open_chrome: 'Открыть в Chrome', chrome_hint: 'Проще всего — открыть в Chrome и нажать «Установить».',
    samsung: ['Откройте меню (<b>≡</b>) внизу', 'Выберите <b>«Добавить страницу» → «Главный экран»</b>', 'Нажмите <b>Добавить</b>'],
    desktop: ['Нажмите значок <b>⊕ Установить</b> справа в адресной строке', 'Подтвердите <b>Установить</b>'],
    other: 'Другой способ: файл приложения Android (APK)', banner: 'Установите Birga как приложение', banner_btn: 'Установить' },
  en: { title: 'Install Birga', btn: 'Install', sub: 'No file download · installs in seconds · appears in your app list',
    done: 'Birga is already installed — open it from your home screen', open_chrome: 'Open in Chrome', chrome_hint: 'Easiest: open in Chrome and tap “Install”.',
    samsung: ['Open the menu (<b>≡</b>) at the bottom', 'Choose <b>“Add page to” → “Home screen”</b>', 'Tap <b>Add</b>'],
    desktop: ['Click the <b>⊕ Install</b> icon at the right of the address bar', 'Confirm <b>Install</b>'],
    other: 'Other way: Android app file (APK)', banner: 'Install Birga as an app', banner_btn: 'Install' },
};
async function installApp() {
  const I = INST[LANG] || INST.en, L = APK_T[LANG] || APK_T.en;
  const ua = navigator.userAgent;
  const hero = `<div class="install-hero"><img src="/icons/icon-192.png" alt=""><div><b>Birga</b><br><small class="muted">${esc(I.sub)}</small></div></div>`;
  const apkLink = isAndroid() ? `<button class="link-btn inst-apk" id="inst-apk">${esc(I.other)}</button>` : '';
  const bindApk = () => $('#inst-apk')?.addEventListener('click', () => {
    modal(`<h3>${L.title} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <a class="btn-primary" href="${APK_URL}" download="Birga.apk" style="display:flex;align-items:center;justify-content:center;gap:10px;text-decoration:none">${icon('download')}<span>${L.btn}</span></a>
      <ol class="install-steps">${L.steps.map((x) => `<li><span>${x}</span></li>`).join('')}</ol>`);
  });
  if (isStandalone()) { toast(I.done, 3000); return; }
  if (installPrompt) { // Chrome: bitta bosish
    modal(`<h3>${I.title} <button class="icon-btn" data-close>${icon('close')}</button></h3>${hero}
      <button class="btn-primary inst-go" id="inst-go">${icon('download')}<span>${I.btn}</span></button>${apkLink}`);
    $('#inst-go').onclick = () => pwaInstall();
    bindApk(); return;
  }
  if (isIOS()) {
    const notSafari = /crios|fxios|edgios|opios/i.test(ua);
    modal(`<h3>${I.title} <button class="icon-btn" data-close>${icon('close')}</button></h3>${hero}
      ${notSafari ? `<p class="muted">${t('ios_safari_only')}</p>` : `<ol class="install-steps">${t('ios_steps').map((x) => `<li><span>${x}</span></li>`).join('')}</ol>`}
      <button class="btn-primary" data-close>${t('got_it')}</button>`);
    return;
  }
  if (isAndroid()) {
    const samsung = /SamsungBrowser/i.test(ua), chrome = /Chrome\//.test(ua) && !/EdgA|SamsungBrowser|YaBrowser|OPR|Firefox|MiuiBrowser|UCBrowser/i.test(ua);
    const steps = samsung ? I.samsung : t('and_steps');
    modal(`<h3>${I.title} <button class="icon-btn" data-close>${icon('close')}</button></h3>${hero}
      ${chrome || samsung ? '' : `<p class="muted">${esc(I.chrome_hint)}</p><a class="btn-primary" style="display:flex;align-items:center;justify-content:center;gap:10px;text-decoration:none;margin-bottom:12px" href="intent://${location.host}${location.pathname}#Intent;scheme=https;package=com.android.chrome;end">${icon('globe')}<span>${esc(I.open_chrome)}</span></a>`}
      <ol class="install-steps">${steps.map((x) => `<li><span>${x}</span></li>`).join('')}</ol>${apkLink}`);
    bindApk(); return;
  }
  modal(`<h3>${I.title} <button class="icon-btn" data-close>${icon('close')}</button></h3>${hero}
    <ol class="install-steps">${I.desktop.map((x) => `<li><span>${x}</span></li>`).join('')}</ol><button class="btn-primary" data-close>${t('got_it')}</button>`);
}
// Telefon brauzerida ochilgan bo'lsa — chatlar tepasida "O'rnatish" taklifi (7 kunga yopsa bo'ladi)
function installBanner() {
  const I = INST[LANG] || INST.en;
  let bar = $('#inst-bar');
  const hideUntil = Number(store.get('birga_inst_hide')) || 0;
  const show = !isStandalone() && (isAndroid() || isIOS()) && Date.now() > hideUntil && S.me;
  if (!show) { bar?.remove(); return; }
  if (!bar) { $('#chat-list')?.insertAdjacentHTML('beforebegin', `<div class="inst-bar" id="inst-bar"></div>`); bar = $('#inst-bar'); if (!bar) return; }
  bar.innerHTML = `<img src="/icons/icon-192.png" alt=""><span>${esc(I.banner)}</span><button class="ib-go">${esc(I.banner_btn)}</button><button class="ib-x" aria-label="close">${icon('close')}</button>`;
  bar.querySelector('.ib-go').onclick = () => installApp();
  bar.querySelector('.ib-x').onclick = () => { store.set('birga_inst_hide', String(Date.now() + 7 * 864e5)); bar.remove(); };
}
window.addEventListener('beforeinstallprompt', () => setTimeout(installBanner, 0));
window.addEventListener('appinstalled', () => $('#inst-bar')?.remove());
document.head.insertAdjacentHTML('beforeend', `<style>
.inst-go { display: flex; align-items: center; justify-content: center; gap: 10px; height: 54px; font-size: 17px; }
.inst-apk { display: block; width: 100%; margin-top: 14px; text-align: center; font-size: 13.5px; color: var(--muted); }
.inst-bar { display: flex; align-items: center; gap: 10px; margin: 8px 12px 4px; padding: 10px 10px 10px 12px; border-radius: 16px; background: linear-gradient(135deg, rgba(0,168,214,.12), rgba(138,43,226,.12)); }
.inst-bar img { width: 36px; height: 36px; border-radius: 10px; }
.inst-bar span { flex: 1; font-size: 13.5px; font-weight: 600; line-height: 1.3; }
.inst-bar .ib-go { height: 34px; padding: 0 14px; border-radius: 17px; background: var(--grad); color: #fff; font-weight: 800; font-size: 13px; flex: none; }
.inst-bar .ib-x { width: 28px; height: 28px; display: grid; place-items: center; color: var(--muted); flex: none; } .inst-bar .ib-x svg { width: 16px; height: 16px; }
</style>`);
$$('[data-install]').forEach((b) => (b.onclick = installApp));
refreshInstall();

/* ======================= v4: GURUHLAR, KANALLAR, STIKERLAR, UZATISH ======================= */
function chatTitle(c) { if (!c) return ''; if (c.type && c.type !== 'private') return c.title || ''; return c.self ? t('saved') : (S.users.get(c.peer?.id)?.name || c.peer?.name || ''); }
function chatAv(c) { return c?.type && c.type !== 'private' ? c.avatar : S.users.get(c?.peer?.id)?.avatar || c?.peer?.avatar; }
function chatAvatar(c, cls = '') {
  if (!c) return avatar(null, cls);
  if (!c.type || c.type === 'private') { const p = S.users.get(c.peer?.id) || c.peer; return avatar({ ...p, self: c.self }, cls); }
  if (c.avatar) return `<div class="av ${cls}" style="background-image:url('${esc(c.avatar)}')"></div>`;
  const g = GRADS[(c.id || 0) % GRADS.length];
  const ini = (c.title || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  return `<div class="av ${cls}" style="background:linear-gradient(135deg,${g[0]},${g[1]})">${esc(ini)}</div>`;
}
function serviceText(m) {
  const who = m.sender_id === S.me.id ? t('you') : (S.users.get(m.sender_id)?.name || '');
  const names = (m.meta?.names || []).filter(Boolean).join(', ');
  switch (m.meta?.action) {
    case 'created': return t(m.meta.type === 'channel' ? 'svc_channel_created' : 'svc_group_created', { who });
    case 'added': return t('svc_added', { who, names });
    case 'removed': return t('svc_removed', { who, names });
    case 'joined': return t('svc_joined', { names });
    case 'left': return t('svc_left', { names });
    default: return m.text || '';
  }
}
const pendingUsers = new Set();
async function ensureUser(id) {
  if (!id || S.users.has(id) || pendingUsers.has(id)) return;
  pendingUsers.add(id);
  try { const u = await api('/api/users/' + id); S.users.set(u.id, { ...S.users.get(u.id), ...u }); if (S.current) renderMessages(); renderChatList(); } catch {}
  pendingUsers.delete(id);
}
function replyThumb(r) {
  if (!r) return '';
  const src = esc(r.localUrl || r.file || '');
  if (r.type === 'image') return `<img class="rq-th" src="${src}" alt="">`;
  if (r.type === 'video' || r.type === 'round') return `<video class="rq-th${r.type === 'round' ? ' round' : ''}" src="${esc(r.localUrl || mediaSrc(r))}#t=0.1" muted playsinline preload="metadata"></video>`;
  if (r.type === 'sticker') return `<span class="rq-th emo">${esc(r.meta?.e || '')}</span>`;
  return '';
}
const emojiCp = (e) => [...String(e)].map((ch) => ch.codePointAt(0).toString(16)).filter((x) => x !== 'fe0f').join('-');
// Stiker: Google Noto animatsion emoji (CC BY 4.0), yuklanmasa — serverdagi Noto rasm
function stickerImg(e, cp, cls = '') {
  cp = cp || emojiCp(e || '');
  return `<img class="${cls}" src="https://fonts.gstatic.com/s/e/notoemoji/latest/${cp.replace(/-/g, '_')}/512.webp" alt="${esc(e || '')}" loading="lazy" data-fb="/stickers/${cp}.svg">`;
}
function isEmojiOnly(text) {
  const s = String(text || '').trim();
  if (!s || s.length > 24) return 0;
  const m = s.match(/\p{Extended_Pictographic}(️|‍\p{Extended_Pictographic}|\p{Emoji_Modifier})*/gu);
  if (!m || m.length > 3 || m.join('') !== s.replace(/\s/g, '')) return 0;
  return m.length;
}

/* ---------- Yaratish menyusi ---------- */
function createMenu() {
  modal(`<h3>${t('create')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="group menu-list">
      <button class="row-btn" data-cm="chat"><span class="ri c2">${icon('pen')}</span><span>${t('new_chat')}<small>${t('new_chat_hint')}</small></span></button>
      <button class="row-btn" data-cm="group"><span class="ri c5">${icon('group')}</span><span>${t('new_group')}<small>${t('new_group_hint')}</small></span></button>
      <button class="row-btn" data-cm="channel"><span class="ri c6">${icon('megaphone')}</span><span>${t('new_channel')}<small>${t('new_channel_hint')}</small></span></button>
    </div>`);
  $('.menu-list').onclick = (e) => { const b = e.target.closest('[data-cm]'); if (!b) return; const k = b.dataset.cm; if (k === 'chat') newChatModal(); else createGroupModal(k); };
}
async function createGroupModal(type) {
  const isCh = type === 'channel';
  const people = await api('/api/contacts').catch(() => []);
  const sel = new Set();
  modal(`<h3>${t(isCh ? 'new_channel' : 'new_group')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <input class="field" id="cg-title" maxlength="80" placeholder="${esc(t(isCh ? 'channel_name' : 'group_name'))}">
    ${isCh ? `<input class="field" id="cg-about" maxlength="255" placeholder="${esc(t('description'))}">
      <div class="field-wrap"><span>@</span><input class="field" id="cg-user" maxlength="32" autocapitalize="off" placeholder="${esc(t('public_link_opt'))}"></div>` : ''}
    <div class="sub">${t(isCh ? 'invite_subscribers' : 'add_members')}</div>
    <div class="search"><svg><use href="#i-search"/></svg><input id="cg-q" placeholder="${esc(t('search_users'))}" autocapitalize="off"></div>
    <div id="cg-list" class="pick-list"></div>
    <p class="err" id="cg-err"></p>
    <button class="btn-primary" id="cg-go">${t('create')}</button>`);
  const draw = (list) => {
    $('#cg-list').innerHTML = list.length ? list.map((u) => `<label class="person pick"><input type="checkbox" value="${u.id}" ${sel.has(u.id) ? 'checked' : ''}>${avatar(u, 'sm')}<div><b>${esc(u.contactName || u.name)}</b><small>${u.username ? '@' + esc(u.username) : esc(lastSeen(u))}</small></div></label>`).join('')
      : `<p class="empty-note">${esc(t('no_contacts'))}</p>`;
  };
  draw(people);
  $('#cg-list').onchange = (e) => { const v = +e.target.value; if (e.target.checked) sel.add(v); else sel.delete(v); };
  let tm;
  $('#cg-q').oninput = (e) => { clearTimeout(tm); const q = e.target.value.trim(); tm = setTimeout(async () => { draw(q ? await searchUsers(q) : people); }, 300); };
  $('#cg-go').onclick = async () => {
    try {
      const c = await api('/api/groups', { body: { type, title: $('#cg-title').value, about: $('#cg-about')?.value, username: $('#cg-user')?.value, members: [...sel] } });
      upsertChat(c); closeModal(); setTab('chats'); renderChatList(); openChat(c.id);
      if (isCh) setTimeout(() => shareInvite(c), 600);
    } catch (e) { $('#cg-err').textContent = e.message; }
  };
}
const inviteUrl = (c) => `${location.origin}/?join=${encodeURIComponent(c.username || c.invite)}`;
async function shareInvite(c) {
  const url = inviteUrl(c);
  modal(`<h3>${t('invite_link')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <p class="muted">${esc(t('invite_link_hint'))}</p><div class="link-box" id="il">${esc(url)}</div>
    <div style="display:flex;gap:10px"><button class="btn-primary" id="il-copy">${t('copy')}</button>${navigator.share ? `<button class="btn-primary" id="il-share">${t('share')}</button>` : ''}</div>`);
  $('#il-copy').onclick = async () => { try { await navigator.clipboard.writeText(url); toast(t('link_copied')); } catch { getSelection().selectAllChildren($('#il')); } };
  $('#il-share')?.addEventListener('click', () => navigator.share({ title: c.title, text: c.title, url }).catch(() => {}));
}
async function joinPreview(code) {
  try {
    const c = await api('/api/join/' + encodeURIComponent(code));
    if (c.joined) { await loadChats(); return openChat(c.id); }
    modal(`<div class="join-card">${chatAvatar(c, 'xl')}<h3>${esc(c.title)}</h3><small class="muted">${t(c.type === 'channel' ? 'n_subscribers' : 'n_members', { n: c.members })}</small>
      ${c.about ? `<p>${esc(c.about)}</p>` : ''}<button class="btn-primary" id="jp-go">${t(c.type === 'channel' ? 'subscribe' : 'join_group')}</button></div>`);
    $('#jp-go').onclick = async () => { const s = await api('/api/join/' + encodeURIComponent(code), { body: {} }); upsertChat(s); closeModal(); setTab('chats'); renderChatList(); openChat(s.id); };
  } catch { toast(t('link_invalid')); }
}
function renderChannelBar(c) {
  $('#channel-bar').innerHTML = `<button class="link-btn" id="cb-mute">${icon(c.muted ? 'bell' : 'bell-off')} ${t(c.muted ? 'unmute' : 'mute')}</button>`;
  $('#cb-mute').onclick = () => setMuted(c.id, !c.muted).then(() => renderChannelBar(S.chats.get(c.id)));
}

/* ---------- Guruh / kanal ma'lumotlari ---------- */
const GI = { chatId: null, tab: 'members' };
async function openGroupInfo(chatId, refresh) {
  let info;
  try { info = await api(`/api/chats/${chatId}/info`); } catch (e) { return toast(e.message); }
  info.memberList.forEach((u) => S.users.set(u.id, { ...S.users.get(u.id), ...u }));
  GI.chatId = chatId; PP.user = null;
  const c = { ...S.chats.get(chatId), ...info };
  const admin = ['owner', 'admin'].includes(info.role), owner = info.role === 'owner';
  if (!refresh) { $('#profile-page').classList.remove('hidden'); pushOverlay('profile'); }
  const el = $('#profile-inner');
  const g = GRADS[(c.id || 0) % GRADS.length];
  const cover = c.avatar ? `style="background-image:url('${esc(c.avatar)}')"` : `style="background:linear-gradient(135deg,${g[0]},${g[1]})"`;
  const ini = (c.title || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  const tabs = [...(info.memberList.length ? ['members'] : []), 'media', 'voice', 'files', 'links'];
  if (!tabs.includes(GI.tab)) GI.tab = tabs[0];
  el.innerHTML = `<div class="pp-cover" ${cover}>${c.avatar ? '' : `<div class="ini">${esc(ini)}</div>`}
      <div class="pp-top"><button class="icon-btn" data-ga="back">${icon('back')}</button><input type="file" accept="image/*" id="gi-photo" hidden></div>
      <h1 class="pp-name">${icon(c.type === 'channel' ? 'megaphone' : 'group', 'type-ic big')}${esc(c.title)}</h1>
      <p class="pp-status">${t(c.type === 'channel' ? 'n_subscribers' : 'n_members', { n: c.members })}</p>
      <div class="pp-actions">
        <button data-ga="msg">${icon('chats')}${t('message')}</button>
        <button data-ga="mute">${icon(S.chats.get(chatId)?.muted ? 'bell-off' : 'bell')}${t(S.chats.get(chatId)?.muted ? 'unmute' : 'mute')}</button>
        ${admin || c.type === 'group' ? `<button data-ga="add">${icon('plus')}${t('add')}</button>` : ''}
        ${admin ? `<button data-ga="link">${icon('link')}${t('link')}</button>` : `<button data-ga="leave">${icon('logout')}${t('leave')}</button>`}
      </div></div>
    <div class="pp-edit hidden" id="gi-edit"></div>
    <div class="pp-card">
      ${c.about ? `<div class="info-row"><small>${t('description')}</small>${linkify(c.about)}</div>` : ''}
      ${c.username ? `<div class="info-row"><small>${t('link')}</small>${esc(location.host)}/?join=${esc(c.username)}</div>` : ''}
      ${admin ? `<button class="row-btn" data-ga="edit">${icon('pen')}${t('edit')}</button><button class="row-btn" data-ga="photo">${icon('camera')}${t('photo_short')}</button>` : ''}
      ${admin ? `<button class="row-btn" data-ga="leave">${icon('logout')}${t('leave')}</button>` : ''}
      ${owner ? `<button class="row-btn danger" data-ga="delete">${icon('trash')}${t(c.type === 'channel' ? 'delete_channel' : 'delete_group')}</button>` : ''}
    </div>
    <div class="pp-tabs">${tabs.map((k) => `<button data-gt="${k}" class="${k === GI.tab ? 'on' : ''}">${t('tab_' + k)}</button>`).join('')}</div>
    <div id="pp-content"></div>`;
  PP.el = el; PP.chatId = chatId;
  el.onclick = async (e) => {
    const tb = e.target.closest('[data-gt]');
    if (tb) { GI.tab = tb.dataset.gt; el.querySelectorAll('[data-gt]').forEach((x) => x.classList.toggle('on', x === tb)); return loadGroupTab(info); }
    const mem = e.target.closest('[data-member]');
    if (mem) return memberMenu(info, +mem.dataset.member, e);
    const a = e.target.closest('[data-ga]')?.dataset.ga; if (!a) return;
    if (a === 'back') closeProfilePage();
    if (a === 'msg') { closeProfilePage(); openChat(chatId); }
    if (a === 'mute') setMuted(chatId, !S.chats.get(chatId)?.muted);
    if (a === 'link') shareInvite({ ...c, invite: info.invite });
    if (a === 'photo') el.querySelector('#gi-photo').click();
    if (a === 'add') addMembersModal(chatId);
    if (a === 'leave' && confirm(t('confirm_leave'))) { await api(`/api/chats/${chatId}/leave`, { body: {} }); S.chats.delete(chatId); closeProfilePage(); if (S.current === chatId) { S.current = null; closeChat(); } renderChatList(); }
    if (a === 'delete' && confirm(t('confirm_delete_group'))) { await api(`/api/chats/${chatId}/delete`, { body: {} }); closeProfilePage(); }
    if (a === 'edit') {
      const box = el.querySelector('#gi-edit'); box.classList.toggle('hidden');
      box.innerHTML = `<input class="field" id="ge-title" value="${esc(c.title)}"><input class="field" id="ge-about" value="${esc(c.about || '')}" placeholder="${esc(t('description'))}">
        <div class="field-wrap"><span>@</span><input class="field" id="ge-user" value="${esc(c.username || '')}" placeholder="${esc(t('public_link_opt'))}" autocapitalize="off"></div>
        <p class="err" id="ge-err"></p><button class="btn-primary" id="ge-save">${t('save')}</button>`;
      box.querySelector('#ge-save').onclick = async () => {
        try { const s = await api(`/api/chats/${chatId}/edit`, { body: { title: $('#ge-title').value, about: $('#ge-about').value, username: $('#ge-user').value } }); upsertChat(s); toast(t('saved_ok')); openGroupInfo(chatId, true); renderChatList(); renderHeader(); }
        catch (er) { $('#ge-err').textContent = er.message; }
      };
    }
  };
  el.querySelector('#gi-photo').onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const fd = new FormData(); fd.append('file', await compressImage(f, 1000));
    try { const s = await api(`/api/chats/${chatId}/avatar`, { body: fd }); upsertChat(s); openGroupInfo(chatId, true); renderChatList(); } catch (er) { toast(er.message); }
  };
  loadGroupTab(info);
}
function loadGroupTab(info) {
  const box = PP.el.querySelector('#pp-content');
  if (GI.tab !== 'members') { PP.tab = GI.tab; return loadProfileTab({ id: 0 }); }
  box.onclick = null;
  box.innerHTML = info.memberList.map((u) => `<div class="person" data-member="${u.id}">${avatar(u)}<div style="min-width:0;flex:1"><b>${esc(u.id === S.me.id ? t('you') : u.name)}</b><small class="${u.online ? 'on' : ''}">${esc(u.online ? t('online') : lastSeen(u))}</small></div>${u.role !== 'member' ? `<span class="role">${t('role_' + u.role)}</span>` : ''}</div>`).join('');
}
function memberMenu(info, uid, e) {
  if (uid === S.me.id) return;
  const target = info.memberList.find((u) => u.id === uid);
  const myRole = info.role;
  const el = $('#ctx');
  const canRemove = ['owner', 'admin'].includes(myRole) && target.role !== 'owner' && !(target.role === 'admin' && myRole !== 'owner');
  el.innerHTML = `<button data-a="profile">${icon('user')}${t('view_profile')}</button><button data-a="msg">${icon('chats')}${t('message')}</button>
    ${myRole === 'owner' ? `<button data-a="admin">${icon('gear')}${t(target.role === 'admin' ? 'remove_admin' : 'make_admin')}</button>` : ''}
    ${canRemove ? `<button data-a="remove" class="danger">${icon('trash')}${t('remove_member')}</button>` : ''}`;
  el.classList.remove('hidden');
  const r = { width: el.offsetWidth, height: el.offsetHeight }; // animatsiya (scale) o'lchamni buzmasligi uchun
  el.style.left = Math.max(8, Math.min(e.clientX, innerWidth - r.width - 8)) + 'px';
  el.style.top = Math.max(8, Math.min(e.clientY, innerHeight - r.height - 8)) + 'px';
  el.onclick = async (ev) => {
    const a = ev.target.closest('[data-a]')?.dataset.a; el.classList.add('hidden');
    if (a === 'profile') openProfile(uid);
    if (a === 'msg') startChatWith(uid);
    if (a === 'admin') { await api(`/api/chats/${GI.chatId}/role`, { body: { userId: uid, admin: target.role !== 'admin' } }).catch((er) => toast(er.message)); openGroupInfo(GI.chatId, true); }
    if (a === 'remove' && confirm(t('confirm_remove'))) { await api(`/api/chats/${GI.chatId}/remove`, { body: { userId: uid } }).catch((er) => toast(er.message)); openGroupInfo(GI.chatId, true); }
  };
}
async function addMembersModal(chatId) {
  const people = await api('/api/contacts').catch(() => []);
  const sel = new Set();
  modal(`<h3>${t('add_members')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="search"><svg><use href="#i-search"/></svg><input id="am-q" placeholder="${esc(t('search_users'))}" autocapitalize="off"></div>
    <div id="am-list" class="pick-list"></div><button class="btn-primary" id="am-go">${t('add')}</button>`);
  const draw = (list) => { $('#am-list').innerHTML = list.map((u) => `<label class="person pick"><input type="checkbox" value="${u.id}" ${sel.has(u.id) ? 'checked' : ''}>${avatar(u, 'sm')}<div><b>${esc(u.contactName || u.name)}</b><small>${u.username ? '@' + esc(u.username) : ''}</small></div></label>`).join('') || `<p class="empty-note">${esc(t('no_contacts'))}</p>`; };
  draw(people);
  $('#am-list').onchange = (e) => { const v = +e.target.value; if (e.target.checked) sel.add(v); else sel.delete(v); };
  let tm; $('#am-q').oninput = (e) => { clearTimeout(tm); const q = e.target.value.trim(); tm = setTimeout(async () => draw(q ? await searchUsers(q) : people), 300); };
  $('#am-go').onclick = async () => { await api(`/api/chats/${chatId}/members`, { body: { userIds: [...sel] } }).catch((er) => toast(er.message)); closeModal(); openGroupInfo(chatId, true); };
}

/* ---------- Xabarni uzatish ---------- */
function forwardModal(ids) {
  const sel = new Set();
  const chats = [...S.chats.values()].filter((c) => c.type !== 'channel' || ['owner', 'admin'].includes(c.role)).sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0));
  modal(`<h3>${t('forward_to')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="search"><svg><use href="#i-search"/></svg><input id="fw-q" placeholder="${esc(t('search'))}"></div>
    <div id="fw-list" class="pick-list"></div><button class="btn-primary" id="fw-go" disabled>${t('send')}</button>`);
  const draw = (q = '') => {
    q = q.toLowerCase();
    $('#fw-list').innerHTML = chats.filter((c) => !q || chatTitle(c).toLowerCase().includes(q)).map((c) => `<label class="person pick"><input type="checkbox" value="${c.id}" ${sel.has(c.id) ? 'checked' : ''}>${chatAvatar(c, 'sm')}<div><b>${esc(chatTitle(c))}</b></div></label>`).join('');
  };
  draw();
  $('#fw-q').oninput = (e) => draw(e.target.value);
  $('#fw-list').onchange = (e) => { const v = +e.target.value; if (e.target.checked) sel.add(v); else sel.delete(v); $('#fw-go').disabled = !sel.size; };
  $('#fw-go').onclick = () => {
    S.socket.timeout(15000).emit('message:forward', { ids, to: [...sel] }, (err, r) => { if (err || r?.error) return toast(t('not_sent')); toast(t('forwarded_ok')); });
    closeModal();
    if (sel.size === 1) { const id = [...sel][0]; if (id !== S.current) openChat(id); }
  };
}

/* ---------- Surib javob berish (mobil) ---------- */
(() => {
  let sx = 0, sy = 0, el = null, dx = 0;
  const box = $('#messages');
  box.addEventListener('touchstart', (e) => { el = e.target.closest('.msg'); if (!el) return; sx = e.touches[0].clientX; sy = e.touches[0].clientY; dx = 0; }, { passive: true });
  box.addEventListener('touchmove', (e) => {
    if (!el) return;
    const x = e.touches[0].clientX - sx, y = e.touches[0].clientY - sy;
    if (Math.abs(y) > 30 && Math.abs(y) > Math.abs(x)) { el.style.transform = ''; el = null; return; }
    dx = Math.max(-80, Math.min(0, x));
    if (dx < -8) el.style.transform = `translateX(${dx}px)`;
  }, { passive: true });
  box.addEventListener('touchend', () => {
    if (!el) return;
    const m = msgOf(el); el.style.transition = 'transform .15s'; el.style.transform = '';
    const target = el; setTimeout(() => (target.style.transition = ''), 160);
    if (dx < -55 && m && !m.deleted && m.type !== 'call' && m.type !== 'service') setReply(m);
    el = null;
  }, { passive: true });
})();

/* ---------- Emoji / Stiker / GIF paneli ---------- */
const STICKERS = {
  laugh: '😀 😃 😄 😁 😆 😅 🤣 😂 🙂 🙃 😉 😊 😇 😋 😛 😜 🤪 😝 🤑 🤗 🤭 😎 🤓 🥳 🤠 🤡 🥸',
  love: '🥰 😍 🤩 😘 😗 😚 ☺️ ❤️ 🧡 💛 💚 💙 💜 🖤 🤍 💕 💞 💓 💗 💖 💘 💝 💋 🌹 💐 😻 💑',
  sad: '🥲 🥺 😢 😭 😞 😔 😟 😕 🙁 ☹️ 😣 😖 😫 😩 😿 💔 😥 😓 😪',
  angry: '😤 😠 😡 🤬 👿 😈 💢 😾 🙄 😒 😑 😐 😶 😬',
  shock: '😮 😯 😲 😳 😱 😨 😰 🤯 😵 😵‍💫 🫨 🙀 🤐 🫢 🫣',
  think: '🤔 🧐 🤨 🫡 🤫 😏 😌 😴 🥱 🤤 😷 🤒 🤕 🤢 🤮 🤧 🥵 🥶 🥴',
  hands: '👋 👍 👎 👏 🙌 🙏 🤝 💪 👌 🤌 ✌️ 🤞 🤟 🤘 🤙 👊 ✊ 🫶 🫰 👀',
  party: '🎉 🎊 🎁 🎂 🥂 🍾 🎈 ✨ 🔥 💯 ⭐ 🌟 💫 ⚡ 💥 🏆 🥇 🎶 ☕ 🍕 🚀 🌈 ☀️ 🌙 💤 👻 💀 🤖 👽 💩 🐱 🐶 🦄',
};
const EMO_GROUPS = ['smileys_emotion', 'people_body', 'animals_nature', 'food_drink', 'travel_places', 'activities', 'objects', 'symbols', 'flags'];
const EMO_ICON = { recent: '🕘', smileys_emotion: '😀', people_body: '👋', animals_nature: '🐻', food_drink: '🍔', travel_places: '✈️', activities: '⚽', objects: '💡', symbols: '❤️', flags: '🏳️' };
let EMOJI = null;
const P = { open: false, tab: 'emoji' };
function recentEmoji() { try { return JSON.parse(store.get('birga_recent_emoji') || '[]'); } catch { return []; } }
function pushRecent(e) { const r = recentEmoji().filter((x) => x !== e); r.unshift(e); store.set('birga_recent_emoji', JSON.stringify(r.slice(0, 32))); }
async function openPanel(tab) {
  P.open = true; P.tab = tab || P.tab;
  $('#emoji-panel').classList.remove('hidden'); $('#btn-emoji').classList.add('on');
  $('#ep-tabs').innerHTML = ['emoji', 'stickers', ...(S.config.gifs ? ['gif'] : [])].map((k) => `<button data-ep="${k}" class="${k === P.tab ? 'on' : ''}">${t('ep_' + k)}</button>`).join('');
  if (P.tab === 'emoji') {
    if (!EMOJI) EMOJI = await fetch('/vendor/emoji.json').then((r) => r.json()).catch(() => []);
    const rec = recentEmoji();
    $('#ep-cats').innerHTML = (rec.length ? ['recent'] : []).concat(EMO_GROUPS).map((g) => `<button data-cat="${g}">${EMO_ICON[g]}</button>`).join('');
    $('#ep-cats').classList.remove('hidden'); $('#ep-search').classList.remove('hidden');
    $('#ep-search').placeholder = t('search');
    drawEmoji('');
  } else if (P.tab === 'stickers') {
    $('#ep-cats').classList.add('hidden'); $('#ep-search').classList.add('hidden');
    $('#ep-body').innerHTML = Object.entries(STICKERS).map(([k, list]) => `<div class="ep-sec">${t('st_' + k)}</div><div class="st-grid">${list.split(' ').map((e) => `<button data-st="${e}">${stickerImg(e, null, 'st-img')}</button>`).join('')}</div>`).join('');
  } else {
    $('#ep-cats').classList.add('hidden'); $('#ep-search').classList.remove('hidden'); $('#ep-search').placeholder = t('gif_search');
    drawGifs('');
  }
}
function closePanel() { P.open = false; $('#emoji-panel')?.classList.add('hidden'); $('#btn-emoji')?.classList.remove('on'); }
function drawEmoji(q) {
  q = q.trim().toLowerCase();
  const rec = recentEmoji();
  let html = '';
  if (q) {
    const found = []; (EMOJI || []).forEach((g) => g.e.forEach(([e, n]) => { if (n.includes(q)) found.push(e); }));
    html = `<div class="emo-grid">${found.slice(0, 300).map((e) => `<button data-emo="${e}">${e}</button>`).join('')}</div>`;
  } else {
    if (rec.length) html += `<div class="ep-sec" id="cat-recent">${t('ep_recent')}</div><div class="emo-grid">${rec.map((e) => `<button data-emo="${e}">${e}</button>`).join('')}</div>`;
    (EMOJI || []).forEach((g) => { html += `<div class="ep-sec" id="cat-${g.g}">${t('emo_' + g.g)}</div><div class="emo-grid">${g.e.map(([e]) => `<button data-emo="${e}">${e}</button>`).join('')}</div>`; });
  }
  $('#ep-body').innerHTML = html;
}
let gifT;
async function drawGifs(q) {
  clearTimeout(gifT);
  gifT = setTimeout(async () => {
    const list = await api('/api/gifs?q=' + encodeURIComponent(q)).catch(() => []);
    $('#ep-body').innerHTML = `<div class="gif-grid">${list.map((g) => `<button data-gif="${esc(g.mp4)}" data-w="${g.w || ''}" data-h="${g.h || ''}"><img src="${esc(g.preview)}" loading="lazy" alt=""></button>`).join('')}</div><p class="tiny muted" style="text-align:center">Powered by Tenor</p>`;
  }, 300);
}
function sendSticker(e) {
  if (!S.current) return;
  const replyTo = S.replyTo?.id; if (replyTo) $('#reply-cancel').click();
  const temp = { tempId: 't' + Date.now(), pending: true, chat_id: S.current, sender_id: S.me.id, type: 'sticker', meta: { e, cp: emojiCp(e) }, reply_to: replyTo, created_at: Date.now() };
  pushPending(temp);
  emitSend({ chatId: S.current, type: 'sticker', meta: { e, cp: emojiCp(e) }, replyTo }).then((m) => resolvePending(temp, m)).catch(() => { toast(t('not_sent')); dropPending(temp); });
}
function sendGif(url, w, h) {
  if (!S.current) return;
  const replyTo = S.replyTo?.id; if (replyTo) $('#reply-cancel').click();
  emitSend({ chatId: S.current, type: 'gif', meta: { gif: url, w, h }, replyTo }).then((m) => addMessage(m)).catch(() => toast(t('not_sent')));
  closePanel();
}
$('#btn-emoji').onclick = () => (P.open ? closePanel() : openPanel());
$('#ep-tabs').onclick = (e) => { const b = e.target.closest('[data-ep]'); if (b) openPanel(b.dataset.ep); };
$('#ep-cats').onclick = (e) => { const b = e.target.closest('[data-cat]'); if (b) $('#cat-' + b.dataset.cat)?.scrollIntoView({ block: 'start' }); };
$('#ep-search').oninput = (e) => (P.tab === 'gif' ? drawGifs(e.target.value) : drawEmoji(e.target.value));
$('#ep-body').onclick = (e) => {
  const em = e.target.closest('[data-emo]');
  if (em) {
    const v = em.dataset.emo; pushRecent(v);
    const st = textEl.selectionStart ?? textEl.value.length, en = textEl.selectionEnd ?? st;
    textEl.value = textEl.value.slice(0, st) + v + textEl.value.slice(en);
    textEl.dispatchEvent(new Event('input'));
    if (!isTouch()) { textEl.focus(); textEl.selectionStart = textEl.selectionEnd = st + v.length; }
    return;
  }
  const s = e.target.closest('[data-st]'); if (s) { sendSticker(s.dataset.st); closePanel(); return; }
  const g = e.target.closest('[data-gif]'); if (g) sendGif(g.dataset.gif, +g.dataset.w, +g.dataset.h);
};
textEl.addEventListener('focus', () => { if (isTouch()) closePanel(); });

/* ---------- Telefon kontaktlaridan Birga'dagilarni topish ---------- */
const canPickContacts = 'contacts' in navigator && 'ContactsManager' in window;
$('#btn-sync').classList.toggle('hidden', !canPickContacts);
$('#btn-sync').onclick = async () => {
  try {
    const list = await navigator.contacts.select(['name', 'tel'], { multiple: true });
    if (!list.length) return;
    const r = await api('/api/contacts/match', { body: { contacts: list.map((c) => ({ name: (c.name || [])[0] || '', tel: c.tel || [] })) } });
    toast(t('contacts_found', { n: r.found.length, m: r.checked }), 4000);
    loadContacts();
  } catch (e) { if (e.name !== 'AbortError' && e.name !== 'InvalidStateError') toast(e.message || t('err')); }
};

/* ---------- Profilga email bog'lash ---------- */
function bindEmailModal(prompted) {
  let email = '';
  modal(`<h3>${t('email_bind_title')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <p class="muted">${esc(t(prompted ? 'email_bind_why' : 'email_bind_hint'))}</p>
    <div id="eb-1"><input class="field" id="eb-mail" type="email" inputmode="email" autocapitalize="off" placeholder="you@gmail.com" value="${esc(S.me.email || '')}">
      <p class="err" id="eb-err"></p><button class="btn-primary" id="eb-send">${t('get_code')}</button></div>
    <div id="eb-2" class="hidden"><input class="field" id="eb-code" inputmode="numeric" maxlength="5" placeholder="12345" autocomplete="one-time-code">
      <div id="eb-dev" class="dev-code hidden"></div><p class="err" id="eb-err2"></p><button class="btn-primary" id="eb-ok">${t('confirm')}</button></div>`);
  $('#eb-send').onclick = async () => {
    email = fixEmail($('#eb-mail').value); $('#eb-err').textContent = '';
    if (!EMAIL_OK.test(email)) { $('#eb-err').textContent = t('enter_email'); return; }
    try {
      const r = await api('/api/me/email/send', { body: { email } });
      $('#eb-1').classList.add('hidden'); $('#eb-2').classList.remove('hidden'); $('#eb-code').focus();
      if (r.devCode) { $('#eb-dev').innerHTML = `${esc(t('dev_code_email'))} <b>${r.devCode}</b>`; $('#eb-dev').classList.remove('hidden'); }
    } catch (e) { $('#eb-err').textContent = e.message; }
  };
  $('#eb-ok').onclick = async () => {
    try { S.me = { ...S.me, ...(await api('/api/me/email/verify', { body: { email, code: $('#eb-code').value.trim() } })) }; store.set('birga_email', email); closeModal(); toast(t('saved_ok')); if (TAB === 'settings') renderSettings(); }
    catch (e) { $('#eb-err2').textContent = e.message; }
  };
}

/* ---------- Ovoz yozishda jonli to'lqin ---------- */
setInterval(() => {
  if (!Rec.active || Rec.kind !== 'voice') return;
  const lv = Rec.levels.slice(-28); const box = $('#rec-wave'); if (!box) return;
  const mx = Math.max(0.02, ...lv);
  box.innerHTML = lv.map((v) => `<i style="height:${Math.max(10, Math.min(100, (v / mx) * 100))}%"></i>`).join('');
}, 120);



/* ======================= MEDIA QURILMADA SAQLANADI ======================= */
// Har bir rasm, video, ovozli xabar va fayl qurilmaga (ilova xotirasiga) yuklab olinadi va o'sha yerdan ochiladi.
// Hamma qabul qiluvchi yuklab olgach server faylni o'chiradi — server to'lmaydi, trafik kamayadi.
// Kompyuterda (Chrome/Edge) xohlasa tanlangan papkaga avtomatik ham yoziladi: Birga/Rasmlar, Videolar, ...
const MEDIA_CACHE = 'birga-media';
const MEDIA_TYPES = ['image', 'video', 'voice', 'round', 'file'];
const FOLDERS = { image: 'Rasmlar', video: 'Videolar', voice: 'Ovozli xabarlar', round: 'Video xabarlar', file: 'Fayllar' };
const Media = {
  keys: new Set(), queue: [], busy: 0, acks: new Set(), ackT: null, dir: null, dirOk: false, ready: null,
  abs: (u) => (u ? new URL(u, location.href).href : ''),
  has(m) { return [m.file, m.meta?.alt].some((u) => u && this.keys.has(this.abs(u))); },
  auto() { return store.get('birga_autodl') !== '0'; },
  init() {
    if (this.ready) return this.ready;
    this.ready = (async () => {
      if (!('caches' in window)) return;
      try { const c = await caches.open(MEDIA_CACHE); (await c.keys()).forEach((r) => this.keys.add(r.url)); } catch {}
      this.dir = await idb('get', 'dir').catch(() => null);
      if (this.dir) this.dirOk = (await this.dir.queryPermission?.({ mode: 'readwrite' }).catch(() => 'denied')) === 'granted';
    })();
    return this.ready;
  },
  async put(url, blob) {
    try { const c = await caches.open(MEDIA_CACHE); await c.put(this.abs(url), new Response(blob, { headers: { 'Content-Type': blob.type || 'application/octet-stream', 'Content-Length': String(blob.size) } })); this.keys.add(this.abs(url)); return true; }
    catch { return false; }
  },
  async get(m) {
    if (!('caches' in window)) return null;
    const c = await caches.open(MEDIA_CACHE);
    for (const u of [m.file, m.meta?.alt]) { if (!u) continue; const r = await c.match(this.abs(u)); if (r) return r.blob(); }
    return null;
  },
  putLocal(blob, url, alt, type) {
    if (!url) return;
    this.put(url, blob); if (alt) this.put(alt, blob);
    this.exportFile({ type, file: url, created_at: Date.now(), id: 'my' + Date.now(), meta: {} }, blob);
  },
  track(list) {
    for (const m of list || []) {
      if (!m?.id || !m.file || m.deleted || !MEDIA_TYPES.includes(m.type) || m.sender_id === S.me?.id) continue;
      if (this.has(m)) { this.ack(m.id); continue; }
      if (m.gone || !this.auto() || this.queue.some((x) => x.id === m.id)) continue;
      this.queue.push(m);
    }
    this.pump();
  },
  async pump() {
    while (this.busy < 2 && this.queue.length) {
      const m = this.queue.shift(); this.busy++;
      this.fetchOne(m).finally(() => { this.busy--; this.pump(); });
    }
  },
  async fetchOne(m) {
    const url = mediaSrc(m);
    try {
      const r = await fetch(this.abs(url), { mode: 'cors', credentials: 'omit' });
      if (!r.ok) return;
      const blob = await r.blob();
      if (await this.put(url, blob)) { this.ack(m.id); this.exportFile(m, blob); }
    } catch {}
  },
  ack(id) {
    this.acks.add(id); clearTimeout(this.ackT);
    this.ackT = setTimeout(() => { const ids = [...this.acks]; this.acks.clear(); if (ids.length) api('/api/media/ack', { body: { ids } }).catch(() => ids.forEach((i) => this.acks.add(i))); }, 1500);
  },
  async syncPending() { try { this.track(await api('/api/media/pending')); } catch {} },
  // ---- papkaga saqlash (kompyuterda Chrome/Edge) ----
  canFolder: () => 'showDirectoryPicker' in window && !isTouch(),
  async pickFolder() {
    try {
      const root = await window.showDirectoryPicker({ id: 'birga', mode: 'readwrite', startIn: 'documents' });
      this.dir = await root.getDirectoryHandle('Birga', { create: true });
      for (const f of Object.values(FOLDERS)) await this.dir.getDirectoryHandle(f, { create: true });
      await idb('set', 'dir', this.dir); this.dirOk = true;
      toast(t('folder_ready'), 3500);
      const c = await caches.open(MEDIA_CACHE); let n = 0; // mavjud fayllarni ham yozib chiqamiz
      for (const list of S.msgs.values()) for (const m of list) { if (!m.file || !MEDIA_TYPES.includes(m.type)) continue; const b = await this.get(m); if (b) { await this.exportFile(m, b); n++; } }
      if (n) toast(t('folder_copied', { n }));
    } catch (e) { if (e.name !== 'AbortError') toast(e.message); }
    renderSettings();
  },
  async resumeFolder() { if (!this.dir) return; this.dirOk = (await this.dir.requestPermission({ mode: 'readwrite' }).catch(() => 'denied')) === 'granted'; renderSettings(); },
  async exportFile(m, blob) {
    if (!this.dir || !this.dirOk) return;
    try {
      const sub = await this.dir.getDirectoryHandle(FOLDERS[m.type] || 'Fayllar', { create: true });
      const ext = (m.meta?.name || '').match(/\.[\w]{1,6}$/)?.[0] || '.' + ((blob.type.split('/')[1] || 'bin').split(';')[0].replace('mpeg', 'mp3').replace('quicktime', 'mov'));
      const d = new Date(m.created_at || Date.now()), pad = (x) => String(x).padStart(2, '0');
      const name = (m.type === 'file' && m.meta?.name ? m.meta.name.replace(/[\\/:*?"<>|]/g, '_') : `Birga_${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}_${m.id}${ext}`);
      const fh = await sub.getFileHandle(name, { create: true }); const w = await fh.createWritable(); await w.write(blob); await w.close();
    } catch (e) { if (e.name === 'NotAllowedError') this.dirOk = false; }
  },
  async saveAs(m) {
    const blob = (await this.get(m)) || (m.gone ? null : await fetch(this.abs(mediaSrc(m))).then((r) => (r.ok ? r.blob() : null)).catch(() => null));
    if (!blob) return toast(t('media_gone'));
    const name = m.meta?.name || `Birga_${m.id}.${(blob.type.split('/')[1] || 'bin').split(';')[0]}`;
    const file = new File([blob], name, { type: blob.type });
    // telefonda: "Ulashish" oynasi orqali galereyaga / Fayllarga saqlash
    if (isTouch() && navigator.canShare?.({ files: [file] })) { try { await navigator.share({ files: [file] }); return; } catch (e) { if (e.name === 'AbortError') return; } }
    const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  },
  async usage() {
    let size = 0, n = 0;
    try { const c = await caches.open(MEDIA_CACHE); for (const r of await c.keys()) { const res = await c.match(r); size += Number(res.headers.get('Content-Length')) || 0; n++; } } catch {}
    return { size, n };
  },
  async clear() { await caches.delete(MEDIA_CACHE).catch(() => {}); this.keys.clear(); if (S.current) renderMessages(); },
};
// Service worker boshqarmagan holatda ham: server o'chirgan fayl qurilmadan ochiladi
document.addEventListener('error', async (e) => {
  const el = e.target; if (!['IMG', 'VIDEO', 'AUDIO'].includes(el?.tagName) || !el.src || el.src.startsWith('blob:') || el.dataset.fb) return;
  el.dataset.fb = '1';
  try { const r = await (await caches.open(MEDIA_CACHE)).match(el.src.split('#')[0].split('?')[0]); if (r) el.src = URL.createObjectURL(await r.blob()); } catch {}
}, true);
// IndexedDB (papka ruxsatini saqlash uchun)
function idb(op, key, val) {
  return new Promise((res, rej) => {
    const o = indexedDB.open('birga', 1);
    o.onupgradeneeded = () => o.result.createObjectStore('kv');
    o.onerror = () => rej(o.error);
    o.onsuccess = () => { const tx = o.result.transaction('kv', op === 'get' ? 'readonly' : 'readwrite'); const st = tx.objectStore('kv'); const r = op === 'get' ? st.get(key) : op === 'del' ? st.delete(key) : st.put(val, key); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); };
  });
}
// Sozlamalar: "Xotira va media"
async function storageModal() {
  const u = await Media.usage();
  const est = await navigator.storage?.estimate?.().catch(() => null);
  const persisted = await navigator.storage?.persisted?.().catch(() => false);
  modal(`<h3>${t('storage_title')} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="stor-big"><b>${fmtSize(u.size || 0)}</b><small>${t('storage_files', { n: u.n })}${est?.quota ? ' · ' + t('storage_free', { s: fmtSize(Math.max(0, est.quota - est.usage)) }) : ''}</small></div>
    <p class="muted small">${esc(t('storage_explain'))}</p>
    <label class="toggle-row"><span>${t('auto_download')}<small>${t('auto_download_hint')}</small></span><input type="checkbox" id="st-auto" ${Media.auto() ? 'checked' : ''}></label>
    ${Media.canFolder() ? `<div class="sub">${t('folder_title')}</div><p class="muted small">${esc(t('folder_hint'))}</p>
      ${Media.dir ? `<div class="folder-row">${icon('file')}<b>${esc(Media.dir.name)}</b><span class="${Media.dirOk ? 'on' : ''}">${t(Media.dirOk ? 'state_on' : 'folder_paused')}</span></div>` : ''}
      <button class="btn-ghost" id="st-folder">${t(Media.dir ? (Media.dirOk ? 'folder_change' : 'folder_resume') : 'folder_pick')}</button>`
      : `<p class="muted small">${esc(t('phone_save_hint'))}</p>`}
    ${persisted ? '' : `<p class="tiny muted">${esc(t('storage_not_persist'))}</p>`}
    <button class="row-btn danger" id="st-clear" style="margin-top:12px">${icon('trash')}${t('storage_clear')}</button>`);
  $('#st-auto').onchange = (e) => { store.set('birga_autodl', e.target.checked ? '1' : '0'); if (e.target.checked) Media.syncPending(); };
  $('#st-folder')?.addEventListener('click', () => { closeModal(); (Media.dir && !Media.dirOk) ? Media.resumeFolder() : Media.pickFolder(); });
  $('#st-clear').onclick = async () => { if (!confirm(t('storage_clear_confirm'))) return; await Media.clear(); closeModal(); toast(t('done')); };
}


/* ======================= AVTOMATIK YANGILANISH ======================= */
// Yangi versiya joylansa (deploy), ilova o'zi yangilanadi: bo'sh paytda — darhol, band bo'lsa — tugma chiqadi.
const Updater = {
  v: null, pending: false,
  init(v) {
    if (this.inited) return; this.inited = true; this.v = v && !v.startsWith('__') ? v : null;
    setInterval(() => this.check(), 3 * 60e3);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) { this.check(); if (S.me) softRefresh(); } });
    window.addEventListener('online', () => { this.check(); if (S.me) softRefresh(); });
    // faqat avval boshqa SW bo'lgan bo'lsa (birinchi ochilishda emas) — yangi SW = yangi versiya
    if (navigator.serviceWorker?.controller) navigator.serviceWorker.addEventListener('controllerchange', () => this.later());
  },
  async check() {
    try { const r = await fetch('/api/version', { cache: 'no-store' }).then((x) => x.json()); this.seen(r.v); } catch {}
    try { (await navigator.serviceWorker?.getRegistration())?.update(); } catch {}
  },
  seen(v) { if (!v) return; if (!this.v) { this.v = v; return; } if (v !== this.v) this.later(); },
  busy() {
    return (typeof Call !== 'undefined' && Call.active) || Rec.active || !$('#modal').classList.contains('hidden') || !$('#round-rec').classList.contains('hidden')
      || (textEl?.value || '').trim() || [...S.msgs.values()].some((l) => l.some((m) => m.pending))
      || (!$('#auth').classList.contains('hidden') && (!!$('#email').value.trim() || $('#step-email').classList.contains('hidden')));
  },
  later() {
    if (this.pending) return; this.pending = true;
    const go = async () => {
      // halqa bo'lib qolmasligi uchun: 1 daqiqada ko'pi bilan 2 marta
      let n = []; try { n = JSON.parse(sessionStorage.getItem('birga_reloads') || '[]').filter((x) => Date.now() - x < 60000); } catch {}
      if (n.length >= 2) return;
      try { sessionStorage.setItem('birga_reloads', JSON.stringify([...n, Date.now()])); sessionStorage.setItem('birga_updated', '1'); } catch {}
      const sw = navigator.serviceWorker?.controller;
      if (sw) await new Promise((res) => { const t0 = setTimeout(res, 5000); navigator.serviceWorker.addEventListener('message', (e) => { if (e.data === 'shell-ready') { clearTimeout(t0); res(); } }); sw.postMessage('refresh-shell'); });
      location.reload();
    };
    if (!this.busy()) return go();
    const bar = $('#update-bar'); bar.classList.remove('hidden'); bar.onclick = go;
    const t2 = setInterval(() => { if (!this.busy() && document.hidden) { clearInterval(t2); go(); } }, 5000); // fonga o'tganda jimgina yangilanadi
  },
};
try { if (sessionStorage.getItem('birga_updated')) { sessionStorage.removeItem('birga_updated'); setTimeout(() => toast(t('updated_ok')), 1200); } } catch {}

// Ilova qayta ochilganda / internet qaytganda — yangi xabarlarni darhol olish
let softT = 0;
async function softRefresh() {
  if (Date.now() - softT < 3000) return; softT = Date.now();
  await loadChats().catch(() => {});
  if (S.current) loadMessages(S.current);
  Stories.load(); Media.syncPending();
  if (S.socket && !S.socket.connected) S.socket.connect();
}

/* ======================= PASTGA TORTIB YANGILASH ======================= */
/* ======================= INSTAGRAM REELS: Birga ichida ko'rish ======================= */
try {
  Object.assign(I18N.uz, { ig_watch: 'Birga ichida ko‘rish', ig_open: 'Instagram’da ochish', ig_reel: 'Instagram Reels', ig_post: 'Instagram post' });
  Object.assign(I18N.ru, { ig_watch: 'Смотреть в Birga', ig_open: 'Открыть в Instagram', ig_reel: 'Instagram Reels', ig_post: 'Пост Instagram' });
  Object.assign(I18N.en, { ig_watch: 'Watch in Birga', ig_open: 'Open in Instagram', ig_reel: 'Instagram Reels', ig_post: 'Instagram post' });
} catch {}
// instagram.com/reel/ID, /reels/ID, /p/ID, /tv/ID, /username/reel/ID, instagr.am/...
const IG_RX = /https?:\/\/(?:www\.|m\.)?(?:instagram\.com|instagr\.am)\/(?:[\w.]+\/)?(reels?|p|tv)\/([\w-]{5,})/i;
function igParse(url) {
  const m = IG_RX.exec(url || ''); if (!m) return null;
  const kind = m[1].toLowerCase().startsWith('reel') ? 'reel' : m[1].toLowerCase();
  return { kind, code: m[2] };
}
function igCard(text) {
  const ig = igParse(text); if (!ig) return '';
  return `<button class="ig-card" data-ig-kind="${ig.kind}" data-ig-code="${esc(ig.code)}"><span class="ig-logo">${icon('play')}</span>`
    + `<span class="ig-txt"><b>${t(ig.kind === 'reel' || ig.kind === 'tv' ? 'ig_reel' : 'ig_post')}</b><small>${t('ig_watch')}</small></span></button>`;
}
function openIg(kind, code) {
  stopPlayer?.();
  const path = `${kind}/${encodeURIComponent(code)}`;
  Object.assign(Viewer, { m: null, src: '', kind: 'ig', name: '' });
  $('#viewer-body').innerHTML = `<div class="ig-view"><iframe src="https://www.instagram.com/${path}/embed/" allow="autoplay; encrypted-media; picture-in-picture; clipboard-write" allowfullscreen loading="eager" referrerpolicy="strict-origin-when-cross-origin"></iframe>`
    + `<a class="ig-ext" href="https://www.instagram.com/${path}/" target="_blank" rel="noopener">${t('ig_open')}</a></div>`;
  $('#viewer').classList.add('ig');
  $('#viewer').classList.remove('hidden');
}
new MutationObserver(() => { const v = $('#viewer'); if (v.classList.contains('hidden') && v.classList.contains('ig')) v.classList.remove('ig'); })
  .observe($('#viewer'), { attributes: true, attributeFilter: ['class'] });
// karta yoki chatdagi Instagram havolasi bosilganda — tashqi brauzerga emas, Birga ichida ochamiz
document.addEventListener('click', (e) => {
  if (e.target.closest('.ig-ext')) return;
  const card = e.target.closest('.ig-card');
  if (card) { e.preventDefault(); e.stopPropagation(); openIg(card.dataset.igKind, card.dataset.igCode); return; }
  const a = e.target.closest('a[href]'); if (!a || !a.closest('#messages, .info-row')) return;
  const ig = igParse(a.href); if (!ig) return;
  e.preventDefault(); e.stopPropagation(); openIg(ig.kind, ig.code);
}, true);
document.head.insertAdjacentHTML('beforeend', `<style id="birga-ig">
.ig-card { display: flex; align-items: center; gap: 10px; width: 100%; min-width: 220px; margin: 6px 0 2px; padding: 8px 10px; border: 0; border-radius: 12px; cursor: pointer; text-align: left; font: inherit; color: inherit; background: rgba(127,127,127,.12); }
.ig-card:hover { background: rgba(127,127,127,.2); }
.ig-logo { flex: none; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 11px; color: #fff; background: radial-gradient(circle at 30% 107%, #fdf497 0%, #fd5949 45%, #d6249f 60%, #285AEB 90%); }
.ig-logo svg { width: 20px; height: 20px; }
.ig-txt { display: flex; flex-direction: column; min-width: 0; }
.ig-txt b { font-size: 14px; }
.ig-txt small { font-size: 12.5px; opacity: .7; }
.viewer.ig #viewer-dl { display: none; }
.ig-view { display: flex; flex-direction: column; align-items: center; gap: 10px; }
.ig-view iframe { width: min(400px, 94vw); height: min(720px, calc(100dvh - 110px)); border: 0; border-radius: 12px; background: #fff; }
.ig-ext { color: #fff; font-size: 14px; font-weight: 600; opacity: .85; text-decoration: none; }
.ig-ext:hover { opacity: 1; text-decoration: underline; }
</style>`);

/* ======================= REELS BO'LIMI (pastki menyu) ======================= */
// Lentada faqat foydalanuvchilar O'ZLARI joylagan Reels bor: yuklangan video yoki o'z Instagram havolasi.
try {
  Object.assign(I18N.uz, { tab_reels: 'Reels', reels_empty: 'Hali hech kim Reels joylamagan. Birinchi bo‘ling!', reels_add: 'Reels joylash', reels_video: 'Video yuklash', reels_video_hint: 'Telefoningizdagi qisqa video',
    reels_ig: 'Instagram yoki YouTube Shorts havolasi', reels_ig_hint: 'O‘zingizning Instagram Reels havolangiz', reels_bad: 'Bu Instagram Reels havolasi emas', reels_posted: 'Reels joylandi', reels_more: 'Yana yuklash',
    reels_del_confirm: 'Bu Reels o‘chirilsinmi?', reels_public: 'Reels Birga’dagi hamma foydalanuvchiga ko‘rinadi.' });
  Object.assign(I18N.ru, { tab_reels: 'Reels', reels_empty: 'Пока никто не опубликовал Reels. Будьте первым!', reels_add: 'Опубликовать Reels', reels_video: 'Загрузить видео', reels_video_hint: 'Короткое видео с телефона',
    reels_ig: 'Ссылка Instagram', reels_ig_hint: 'Ссылка на ваш Instagram Reels', reels_bad: 'Это не ссылка на Instagram Reels', reels_posted: 'Reels опубликован', reels_more: 'Загрузить ещё',
    reels_del_confirm: 'Удалить этот Reels?', reels_public: 'Reels видят все пользователи Birga.' });
  Object.assign(I18N.en, { tab_reels: 'Reels', reels_empty: 'Nobody has posted Reels yet. Be the first!', reels_add: 'Post Reels', reels_video: 'Upload video', reels_video_hint: 'A short video from your phone',
    reels_ig: 'Instagram or YouTube Shorts link', reels_ig_hint: 'A Reels or Shorts link', reels_bad: 'This is not an Instagram Reels link', reels_posted: 'Reels posted', reels_more: 'Load more',
    reels_del_confirm: 'Delete this Reels?', reels_public: 'Reels are visible to everyone on Birga.' });
  $$('[data-i18n="tab_reels"]').forEach((el) => { el.textContent = t('tab_reels'); });
} catch {}
const Reels = {
  items: [], next: null, busy: false, loaded: false, io: null, muted: true,
  async open() { if (!this.loaded) { this.loaded = true; await this.load(true); } else this.observe(); },
  pause() { this.io?.disconnect(); $$('#reels-feed .reel-slot.live').forEach((s) => this.unmount(s)); },
  async load(reset) {
    if (this.busy) return; this.busy = true;
    try {
      const r = await api('/api/reels' + (!reset && this.next ? '?before=' + this.next : ''));
      this.items = reset ? r.items : this.items.concat(r.items); this.next = r.next; this.render();
    } catch (e) { toast(e.message); } finally { this.busy = false; }
  },
  render() {
    const feed = $('#reels-feed');
    if (!this.items.length) { feed.innerHTML = `<div class="reels-empty">${icon('reels')}<p>${esc(t('reels_empty'))}</p><button class="btn-primary" id="reels-empty-add">${esc(t('reels_add'))}</button></div>`; return; }
    feed.innerHTML = this.items.map((it, i) => `<div class="reel-slot" data-i="${i}"><div class="reel-ph">${icon('reels')}</div>
      <div class="reel-meta"><button class="reel-user" data-uid="${it.user.id}">${avatar(it.user, 'sm')}<b>${esc(it.user.name || '')}</b></button>${it.kind === 'yt' ? `<a class="reel-src yt" href="https://www.youtube.com/${it.igKind === 'ytl' ? 'watch?v=' : 'shorts/'}${encodeURIComponent(it.igCode)}" target="_blank" rel="noopener">▶ YouTube</a>` : it.kind === 'ig' ? `<a class="reel-src ig" href="https://www.instagram.com/${esc(it.igKind)}/${encodeURIComponent(it.igCode)}/" target="_blank" rel="noopener">◎ Instagram</a>` : ''}
        ${it.mine ? `<button class="icon-btn light reel-del" title="${esc(t('delete'))}">${icon('trash')}</button>` : ''}</div>
      ${it.caption ? `<div class="reel-cap">${linkify(it.caption)}</div>` : ''}</div>`).join('')
      + (this.next ? `<div class="reel-more"><button class="btn-ghost" id="reels-more">${esc(t('reels_more'))}</button></div>` : '');
    this.observe();
  },
  observe() {
    this.io?.disconnect();
    const feed = $('#reels-feed');
    // faqat ekrandagi Reels yuklanadi/o'ynaydi — qolganlari bo'shatiladi
    this.io = new IntersectionObserver((es) => es.forEach((e) => (e.intersectionRatio >= 0.6 ? this.mount(e.target) : this.unmount(e.target))), { root: feed, threshold: [0, 0.6] });
    $$('#reels-feed .reel-slot').forEach((s) => this.io.observe(s));
  },
  mount(slot) {
    if (slot.classList.contains('live') || TAB !== 'reels') return;
    const it = this.items[+slot.dataset.i]; if (!it) return;
    slot.classList.add('live');
    slot.querySelector('.reel-ph').outerHTML = it.kind === 'yt'
      ? `<iframe class="reel-frame" src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(it.igCode)}?autoplay=1&mute=${this.muted ? 1 : 0}&loop=1&playlist=${encodeURIComponent(it.igCode)}&playsinline=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>`
      : it.kind === 'ig'
      ? `<iframe class="reel-frame" src="https://www.instagram.com/${it.igKind}/${encodeURIComponent(it.igCode)}/embed/" allow="autoplay; encrypted-media; picture-in-picture; clipboard-write" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>`
      : `<video class="reel-frame reel-video" src="${esc(it.file)}" playsinline loop autoplay ${this.muted ? 'muted' : ''}></video>`;
  },
  unmount(slot) {
    if (!slot.classList.contains('live')) return;
    slot.classList.remove('live');
    const f = slot.querySelector('.reel-frame'); if (f?.pause) f.pause();
    f?.replaceWith(Object.assign(document.createElement('div'), { className: 'reel-ph', innerHTML: icon('reels') }));
  },
  add() {
    modal(`<h3>${esc(t('reels_add'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <p class="muted tiny">${esc(t('reels_public'))}</p>
      <div class="reels-pick"><button id="reels-pick-video">${icon('video')}<span><b>${esc(t('reels_video'))}</b><small>${esc(t('reels_video_hint'))}</small></span></button>
      <button id="reels-pick-ig">${icon('link')}<span><b>${esc(t('reels_ig'))}</b><small>${esc(t('reels_ig_hint'))}</small></span></button></div>`);
    $('#reels-pick-video').onclick = () => { const inp = Object.assign(document.createElement('input'), { type: 'file', accept: 'video/*' }); inp.onchange = () => inp.files[0] && this.addVideo(inp.files[0]); inp.click(); };
    $('#reels-pick-ig').onclick = () => this.addIg();
  },
  addVideo(file) {
    const max = S.config.maxUploadMb || 50;
    if (!file.type.startsWith('video')) return toast(t('reels_video_hint'));
    if (file.size > max * 1048576) return toast(t('too_big', { n: max }), 3500);
    const url = URL.createObjectURL(file);
    modal(`<h3>${esc(t('reels_video'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <video class="story-prev" src="${url}" controls playsinline></video>
      <input class="field" id="rv-cap" placeholder="${esc(t('story_caption'))}" maxlength="300">
      <div class="progress hidden" id="rv-prog"><b></b></div>
      <button class="btn-primary" id="rv-go">${t('publish')}</button>`);
    $('#rv-go').onclick = async () => {
      const btn = $('#rv-go'); btn.disabled = true; btn.textContent = t('uploading'); $('#rv-prog').classList.remove('hidden');
      try {
        const dur = await videoDuration(file);
        const up = await uploadFile(file, (p) => ($('#rv-prog b').style.width = Math.round(p * 100) + '%'), 'video');
        await api('/api/reels', { body: { file: up.url, mime: up.mime || file.type, duration: up.duration || dur, caption: $('#rv-cap').value } });
        this.posted();
      } catch (e) { toast(e.message); btn.disabled = false; btn.textContent = t('publish'); }
    };
  },
  addIg() {
    modal(`<h3>${esc(t('reels_ig'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <input class="field" id="ri-url" type="url" placeholder="instagram.com/reel/…  /  youtube.com/shorts/…" autocomplete="off">
      <input class="field" id="ri-cap" placeholder="${esc(t('story_caption'))}" maxlength="300">
      <button class="btn-primary" id="ri-go">${t('publish')}</button>`);
    $('#ri-url').focus();
    $('#ri-go').onclick = async () => {
      const ig = $('#ri-url').value.trim(); if (!igParse(ig) && !/youtu\.?be|youtube\.com\/(shorts|watch|embed)/i.test(ig)) return toast(t('reels_bad'));
      try { await api('/api/reels', { body: { ig, caption: $('#ri-cap').value, lang: S.me?.lang } }); this.posted(); } catch (e) { toast(e.message); }
    };
  },
  async posted() { closeModal(); toast(t('reels_posted')); this.loaded = true; await this.load(true); $('#reels-feed').scrollTo({ top: 0 }); },
  async del(i) {
    const it = this.items[i]; if (!it || !confirm(t('reels_del_confirm'))) return;
    try { await api('/api/reels/' + it.id, { method: 'DELETE' }); this.items.splice(i, 1); this.render(); } catch (e) { toast(e.message); }
  },
};
$('#reels-add').onclick = () => Reels.add();
$('#reels-feed').addEventListener('click', (e) => {
  if (e.target.closest('#reels-empty-add')) return Reels.add();
  if (e.target.closest('#reels-more')) return Reels.load(false);
  const slot = e.target.closest('.reel-slot'); if (!slot) return;
  if (e.target.closest('.reel-del')) return Reels.del(+slot.dataset.i);
  const u = e.target.closest('.reel-user'); if (u) return openProfile(+u.dataset.uid);
  // videoni bosish: ovozni yoqish/o'chirish (Instagram kabi)
  const v = e.target.closest('.reel-video');
  if (v) { Reels.muted = !Reels.muted; $$('#reels-feed .reel-video').forEach((x) => { x.muted = Reels.muted; }); if (v.paused) v.play().catch(() => {}); }
});
document.head.insertAdjacentHTML('beforeend', `<style id="birga-reels">
.reels-feed { flex: 1; overflow-y: auto; scroll-snap-type: y mandatory; overscroll-behavior: contain; background: #000; }
.reel-slot { position: relative; height: 100%; scroll-snap-align: start; scroll-snap-stop: always; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 8px 0; box-sizing: border-box; }
.reel-frame { flex: 1; min-height: 0; width: min(420px, 100%); border: 0; border-radius: 12px; }
iframe.reel-frame { background: #fff; }
video.reel-frame { object-fit: contain; background: #000; cursor: pointer; }
.reel-ph { flex: 1; width: min(420px, 100%); display: grid; place-items: center; color: #555; }
.reel-ph svg { width: 48px; height: 48px; }
.reel-meta { display: flex; justify-content: space-between; align-items: center; gap: 10px; width: min(420px, 100%); padding: 8px 10px 0; box-sizing: border-box; color: #eee; }
.reel-user { display: flex; align-items: center; gap: 8px; min-width: 0; color: inherit; font: inherit; font-size: 14px; }
.reel-user b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reel-cap { width: min(420px, 100%); padding: 4px 10px 0; box-sizing: border-box; color: #ddd; font-size: 13.5px; line-height: 1.4; max-height: 3.2em; overflow: hidden; }
.reel-cap a { color: #8FB4FF; }
.reel-more { height: 100%; display: grid; place-items: center; scroll-snap-align: start; }
.reel-more .btn-ghost { width: auto; padding: 0 24px; }
.reels-empty { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 24px; text-align: center; color: #ccc; }
.reels-empty svg { width: 56px; height: 56px; opacity: .6; }
.reels-empty p { max-width: 320px; margin: 0; line-height: 1.45; }
.reels-empty .btn-primary { width: auto; padding: 0 24px; }
.reels-pick { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.reels-pick button { display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 14px; background: var(--active); color: inherit; font: inherit; text-align: left; }
.reels-pick button > svg { width: 26px; height: 26px; color: var(--blue); flex: none; }
.reels-pick span { display: flex; flex-direction: column; }
.reels-pick small { color: var(--muted); font-size: 12.5px; }
</style>`);

/* ======================= XAVFSIZLIK KODI (ikki bosqichli himoya) ======================= */
try {
  Object.assign(I18N.uz, { tf_title: 'Xavfsizlik kodi', tf_enter: 'Akkauntingiz qo‘shimcha kod bilan himoyalangan. Kirish uchun o‘zingiz qo‘ygan xavfsizlik kodini kiriting.', tf_continue: 'Davom etish',
    tf_forgot: 'Kodni unutgan bo‘lsangiz, akkauntga kirib bo‘lmaydi — uni hech kimga aytmang va yodda saqlang.', tf_hint_is: 'Eslatma: {h}', tf_on: 'Yoqilgan', tf_off: 'O‘chirilgan',
    tf_about: 'Yoqilsa, yangi qurilmadan kirishda emaildagi koddan tashqari shu kod ham so‘raladi. Emailingizga kimdir kirib olsa ham akkauntingizga kira olmaydi.',
    tf_new: 'Yangi kod (kamida 6 belgi)', tf_repeat: 'Kodni takrorlang', tf_hint: 'Eslatma (ixtiyoriy)', tf_current: 'Joriy kod', tf_mismatch: 'Kodlar bir xil emas',
    tf_set_ok: 'Xavfsizlik kodi o‘rnatildi', tf_changed: 'Xavfsizlik kodi almashtirildi', tf_off_ok: 'Xavfsizlik kodi o‘chirildi', tf_change: 'Kodni almashtirish', tf_disable: 'Kodni o‘chirish', tf_enable: 'Kodni yoqish' });
  Object.assign(I18N.ru, { tf_title: 'Код безопасности', tf_enter: 'Ваш аккаунт защищён дополнительным кодом. Введите код безопасности, который вы установили.', tf_continue: 'Продолжить',
    tf_forgot: 'Если вы забудете код, войти в аккаунт будет нельзя — никому его не сообщайте и запомните.', tf_hint_is: 'Подсказка: {h}', tf_on: 'Включён', tf_off: 'Выключен',
    tf_about: 'При входе с нового устройства, кроме кода из email, будет запрашиваться этот код. Даже получив доступ к вашей почте, никто не войдёт в аккаунт.',
    tf_new: 'Новый код (минимум 6 символов)', tf_repeat: 'Повторите код', tf_hint: 'Подсказка (необязательно)', tf_current: 'Текущий код', tf_mismatch: 'Коды не совпадают',
    tf_set_ok: 'Код безопасности установлен', tf_changed: 'Код безопасности изменён', tf_off_ok: 'Код безопасности отключён', tf_change: 'Изменить код', tf_disable: 'Отключить код', tf_enable: 'Включить код' });
  Object.assign(I18N.en, { tf_title: 'Security code', tf_enter: 'Your account is protected with an extra code. Enter the security code you set.', tf_continue: 'Continue',
    tf_forgot: 'If you forget the code you will not be able to sign in — keep it safe and never share it.', tf_hint_is: 'Hint: {h}', tf_on: 'On', tf_off: 'Off',
    tf_about: 'When signing in on a new device, this code will be asked in addition to the email code. Even someone with access to your email cannot get into your account.',
    tf_new: 'New code (at least 6 characters)', tf_repeat: 'Repeat the code', tf_hint: 'Hint (optional)', tf_current: 'Current code', tf_mismatch: 'Codes do not match',
    tf_set_ok: 'Security code set', tf_changed: 'Security code changed', tf_off_ok: 'Security code turned off', tf_change: 'Change code', tf_disable: 'Turn off code', tf_enable: 'Turn on code' });
} catch {}
{
  $('#set-privacy')?.insertAdjacentHTML('afterend', `<button class="row-btn" id="set-2fa"><span class="ri c2"><svg><use href="#i-lock"/></svg></span><span><span data-t7="tf_title"></span><small id="set-2fa-v"></small></span></button>`);
  const paint = () => {
    $$('[data-t7]').forEach((x) => (x.textContent = t(x.dataset.t7)));
    const v = $('#set-2fa-v'); if (v && S.me) v.textContent = t(S.me.has2fa ? 'tf_on' : 'tf_off');
  };
  const baseRS = renderSettings; renderSettings = function () { baseRS(); paint(); };
  const baseCL = changeLang; changeLang = function (...a) { const r = baseCL(...a); paint(); return r; };
  setTimeout(paint, 0);
  const pw = (id, ph, ac) => `<input class="field" id="${id}" type="password" maxlength="64" autocomplete="${ac}" placeholder="${esc(t(ph))}">`;
  const save = async (body, okKey) => {
    try { const u = await api('/api/me/2fa', { body }); S.me = { ...S.me, ...u }; closeModal(); paint(); toast(t(okKey), 2500); }
    catch (e) { const er = $('#tf-m-err'); if (er) er.textContent = e.message; }
  };
  function form(mode) { // mode: set | change | off
    const has = !!S.me.has2fa;
    modal(`<h3>${esc(t(mode === 'off' ? 'tf_disable' : mode === 'change' ? 'tf_change' : 'tf_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      ${mode === 'set' ? `<p class="rn-hint" style="line-height:1.45">${esc(t('tf_about'))}</p>` : ''}
      ${has ? pw('tf-cur', 'tf_current', 'current-password') : ''}
      ${mode !== 'off' ? pw('tf-new', 'tf_new', 'new-password') + pw('tf-rep', 'tf_repeat', 'new-password') + `<input class="field" id="tf-hnt" maxlength="64" autocomplete="off" placeholder="${esc(t('tf_hint'))}">` : ''}
      ${mode !== 'off' ? `<p class="tiny muted" style="margin-top:10px">${esc(t('tf_forgot'))}</p>` : ''}
      <p class="err" id="tf-m-err"></p>
      <button class="btn-primary" id="tf-m-go">${esc(t(mode === 'off' ? 'tf_disable' : 'save'))}</button>`);
    setTimeout(() => $('#modal-card input')?.focus(), 60);
    $('#tf-m-go').onclick = () => {
      const cur = $('#tf-cur')?.value;
      if (mode === 'off') return save({ off: true, current: cur }, 'tf_off_ok');
      const a = $('#tf-new').value, b = $('#tf-rep').value;
      if (a !== b) { $('#tf-m-err').textContent = t('tf_mismatch'); return; }
      save({ password: a, hint: $('#tf-hnt').value, current: cur }, has ? 'tf_changed' : 'tf_set_ok');
    };
    $('#modal-card').onkeydown = (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') $('#tf-m-go').click(); };
  }
  $('#set-2fa').onclick = () => {
    if (!S.me.has2fa) return form('set');
    modal(`<h3>${esc(t('tf_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <p class="rn-hint" style="line-height:1.45">${esc(t('tf_about'))}</p>
      <div class="pp-card"><button class="act" id="tf-a-change">${icon('pen')}${esc(t('tf_change'))}</button><button class="act" id="tf-a-off" style="color:var(--danger,#E5484D)">${icon('lock')}${esc(t('tf_disable'))}</button></div>`);
    $('#tf-a-change').onclick = () => form('change');
    $('#tf-a-off').onclick = () => form('off');
  };
}

function pullToRefresh(pane, onRefresh) {
  const scroller = pane.querySelector('.scroll');
  const ind = document.createElement('div'); ind.className = 'ptr'; ind.innerHTML = `<div class="ptr-spin">${icon('refresh')}</div>`;
  pane.appendChild(ind);
  let y0 = null, dy = 0, busy = false;
  const set = (h, rot) => { ind.style.transform = `translateY(${h}px)`; ind.style.opacity = Math.min(1, h / 40); ind.querySelector('svg').style.transform = `rotate(${rot}deg)`; ind.classList.toggle('ready', h >= 64); };
  pane.addEventListener('touchstart', (e) => { if (busy || scroller.scrollTop > 0 || e.target.closest('.stories, input, .modal')) { y0 = null; return; } y0 = e.touches[0].clientY; dy = 0; }, { passive: true });
  pane.addEventListener('touchmove', (e) => {
    if (y0 == null) return;
    dy = e.touches[0].clientY - y0;
    if (dy <= 0 || scroller.scrollTop > 0) { set(0, 0); return; }
    const h = Math.min(90, dy * 0.5); set(h, dy * 1.6);
    if (h > 8 && e.cancelable) e.preventDefault();
  }, { passive: false });
  pane.addEventListener('touchend', async () => {
    if (y0 == null) return; y0 = null;
    if (Math.min(90, dy * 0.5) < 64) { ind.classList.add('back'); set(0, 0); setTimeout(() => ind.classList.remove('back'), 250); return; }
    busy = true; ind.classList.add('loading'); set(56, 0);
    navigator.vibrate?.(15);
    const t0 = Date.now();
    try { await onRefresh(); } catch {}
    await new Promise((r) => setTimeout(r, Math.max(0, 600 - (Date.now() - t0))));
    ind.classList.remove('loading'); ind.classList.add('back'); set(0, 0); setTimeout(() => ind.classList.remove('back'), 250); busy = false;
  });
}
const fullRefresh = async () => { softT = 0; await Promise.all([softRefresh(), Updater.check()]); };
pullToRefresh($('#pane-chats'), fullRefresh);
pullToRefresh($('#pane-contacts'), async () => { await loadContacts(); await Updater.check(); });

/* ======================= v14: 2 kishilik o'yinlar, Birga yordamchi, qadamlar, haqiqiy ilova o'rnatish ======================= */
try {
  Object.assign(I18N.uz, { ai_t_img: 'Rasm chizish', ai_t_photo: 'Rasmni tahlil', ai_t_tr: 'Tarjima', ai_t_write: 'Matn yozish', ai_t_math: 'Hisob-kitob', ai_t_news: 'Yangiliklar',
    ai_t_tr_p: 'Ingliz tiliga tarjima qil: ', ai_t_write_p: 'Menga chiroyli matn yozib ber: ', ai_t_math_p: 'Bosqichma-bosqich yechib ber: ', ai_t_news_p: 'Bugun O‘zbekistonda qanday muhim yangiliklar bor?',
    ai_draw_ph: 'Nimani chizay? Masalan: tog‘lar orasida quyosh botishi', ai_img_q: 'Bu rasmda nima bor?', ai_no_mic: 'Ovozli kiritish bu brauzerda ishlamaydi', ai_no_tts: 'Ovozli o‘qish bu qurilmada yo‘q',
    ai_share: 'Chatga yuborish', ai_again: 'Qayta javob', ai_copy_t: 'Nusxa olish', ai_say: 'Ovoz chiqarib o‘qish', ai_limit: 'Birga yordamchi ga juda ko‘p so‘rov yuborildi. Birozdan keyin qayta urinib ko‘ring.',
    ai_drawing: 'Rasm chizilmoqda… (10–30 soniya)', ai_no_chats: 'Hali chatlar yo‘q — avval kimgadir yozing.', ai_img_err: 'Rasm chizib bo‘lmadi. Birozdan keyin qayta urinib ko‘ring.',
    att_file: 'Rasm, video yoki fayl', att_game: 'O‘yinga taklif qilish', att_game_sub: 'Shaxmat, shashka, dengiz jangi…', att_title: 'Yuborish',
    ai_name: 'Birga yordamchi', ai_sub: 'Har qanday savolingizga javob beraman', ai_ph: 'Savolingizni yozing…', ai_hello: 'Salom! Men **Birga yordamchi** — aqlli yordamchingizman. 🤖\nSavol bering, rasm yuboring — tahlil qilaman, 🎨 rasm chizaman, tarjima qilaman, matn yozaman, masala yechaman, internetdan eng so‘nggi ma’lumotni topaman. 🎤 bilan gapirib ham so‘rashingiz mumkin.',
    ai_clear: 'Suhbatni tozalash', ai_err: 'Birga yordamchi hozir javob bera olmadi. Birozdan keyin qayta urinib ko‘ring.', ai_think: 'O‘ylayapman…', ai_copy: 'Nusxa olindi', ai_note: 'Birga yordamchi xato qilishi mumkin — muhim ma’lumotlarni tekshiring.',
    ai_ex: ['Bugun nima pishirsam bo‘ladi?', '/rasm Samarqanddagi Registon tunda, chiroyli', 'Ingliz tilini qanday tez o‘rgansam bo‘ladi?', 'Menga tug‘ilgan kun tabrigi yozib ber'],
    st_title: 'Qadamlar hisoblagichi', st_on: 'Yoqilgan · do‘stlaringiz bugungi qadamlaringizni ko‘radi', st_off: 'O‘chirilgan', st_note: 'Telefon datchigi orqali sanaydi. Brauzer cheklovi tufayli faqat Birga ochiq turganda hisoblanadi.',
    st_enable: 'Yoqish', st_disable: 'O‘chirish', st_noperm: 'Harakat datchigiga ruxsat berilmadi', st_nosensor: 'Bu qurilmada harakat datchigi topilmadi', st_today: 'bugun {n} qadam', steps_word: 'qadam',
    st_note_app: 'Telefoningizning o‘z qadam datchigi orqali sanaydi (Samsung Health kabi aniq). Birga yopiq bo‘lsa ham, ekran o‘chiq bo‘lsa ham hisoblanadi. Telefon “Jismoniy faollik” ruxsatini so‘raydi — “Ruxsat berish” ni bosing.',
    st_on_bg: 'Yoqilgan · ilova yopiq bo‘lsa ham sanaydi', st_bg_on: 'Telefon datchigi orqali sanalmoqda — Birga yopiq bo‘lsa ham', st_synced: 'Oxirgi yangilanish',
    st_bg_need: 'Hozir faqat sahifa ochiq turganda sanaydi. Ilova yopiq bo‘lsa ham aniq sanashi uchun Birga ilovasini o‘rnating.', st_bg_btn: 'Birga ilovasini o‘rnatish',
    st_ios: 'iPhone’da brauzer cheklovi tufayli faqat Birga ochiq turganda sanaydi.', st_e_perm: 'Ruxsat berilmagan: Sozlamalar → Ilovalar → Birga → Ruxsatlar → “Jismoniy faollik” ni yoqing, so‘ng hisoblagichni qayta yoqing.',
    st_e_sensor: 'Bu telefonda qadam datchigi topilmadi.', st_upd: 'Ilova yopiq bo‘lsa ham qadamlarni sanash uchun Birga ilovasining yangi versiyasini (2.0) o‘rnating. Eski ilova ustidan o‘rnatiladi — ma’lumotlar saqlanib qoladi.', st_upd_btn: 'Yangi versiyani yuklab olish',
    inst_real: 'Birga ilovasini o‘rnatish', inst_real_sub: 'Haqiqiy ilova — brauzer belgisisiz, o‘z belgisi bilan, to‘liq ekranda', inst_badge: 'Hozirgi belgi brauzer (Yandex/Chrome) orqali qo‘shilgan. Uni o‘chirib, haqiqiy Birga ilovasini o‘rnating:',
    inst_dl: 'Birga ilovasini yuklab olish', inst_chrome2: 'Yoki Chrome orqali o‘rnatish', inst_open_app: 'Birga ilovasida ochish', inst_has_app: 'Birga ilovasi o‘rnatilgan', inst_bar_real: 'Brauzersiz, haqiqiy Birga ilovasini o‘rnating',
    inst_del_old: 'Eski belgini (brauzer belgisi bilan) bosh ekrandan o‘chirib tashlang: belgini bosib turing → “O‘chirish”.' });
  Object.assign(I18N.ru, { ai_t_img: 'Нарисовать', ai_t_photo: 'Анализ фото', ai_t_tr: 'Перевод', ai_t_write: 'Написать текст', ai_t_math: 'Расчёты', ai_t_news: 'Новости',
    ai_t_tr_p: 'Переведи на английский: ', ai_t_write_p: 'Напиши красивый текст: ', ai_t_math_p: 'Реши пошагово: ', ai_t_news_p: 'Какие важные новости сегодня в Узбекистане?',
    ai_draw_ph: 'Что нарисовать? Например: закат в горах', ai_img_q: 'Что на этом фото?', ai_no_mic: 'Голосовой ввод не работает в этом браузере', ai_no_tts: 'Озвучка недоступна на этом устройстве',
    ai_share: 'Отправить в чат', ai_again: 'Ответить заново', ai_copy_t: 'Копировать', ai_say: 'Прочитать вслух', ai_limit: 'Слишком много запросов к Birga yordamchi. Попробуйте чуть позже.',
    ai_drawing: 'Рисую… (10–30 секунд)', ai_no_chats: 'Пока нет чатов — сначала напишите кому-нибудь.', ai_img_err: 'Не удалось нарисовать. Попробуйте чуть позже.',
    att_file: 'Фото, видео или файл', att_game: 'Пригласить в игру', att_game_sub: 'Шахматы, шашки, морской бой…', att_title: 'Отправить',
    ai_name: 'Birga yordamchi', ai_sub: 'Отвечу на любой ваш вопрос', ai_ph: 'Напишите вопрос…', ai_hello: 'Привет! Я **Birga yordamchi** — ваш умный помощник. 🤖\nСпрашивайте, присылайте фото — разберу, 🎨 нарисую картинку, переведу, напишу текст, решу задачу, найду свежую информацию в интернете. Можно спрашивать голосом 🎤.',
    ai_clear: 'Очистить диалог', ai_err: 'Birga yordamchi сейчас не смог ответить. Попробуйте чуть позже.', ai_think: 'Думаю…', ai_copy: 'Скопировано', ai_note: 'Birga yordamchi может ошибаться — проверяйте важное.',
    ai_ex: ['Что приготовить сегодня?', 'Как быстро выучить английский?', 'Напиши поздравление', 'Переведи «спасибо» на 5 языков'],
    st_title: 'Счётчик шагов', st_on: 'Включён · друзья видят ваши шаги за сегодня', st_off: 'Выключен', st_note: 'Считает по датчику телефона. Из-за ограничений браузера — только пока Birga открыт.',
    st_enable: 'Включить', st_disable: 'Выключить', st_noperm: 'Нет доступа к датчику движения', st_nosensor: 'На этом устройстве нет датчика движения', st_today: 'сегодня {n} шагов', steps_word: 'шагов',
    st_note_app: 'Считает встроенным датчиком шагов телефона (точно, как Samsung Health) — даже когда Birga закрыт и экран выключен. Телефон попросит разрешение «Физическая активность» — нажмите «Разрешить».',
    st_on_bg: 'Включён · считает даже когда приложение закрыто', st_bg_on: 'Считает датчик телефона — даже когда Birga закрыт', st_synced: 'Последнее обновление',
    st_bg_need: 'Сейчас считает только пока страница открыта. Чтобы считать точно и в фоне, установите приложение Birga.', st_bg_btn: 'Установить приложение Birga',
    st_ios: 'На iPhone из-за ограничений браузера считает только пока Birga открыт.', st_e_perm: 'Нет разрешения: Настройки → Приложения → Birga → Разрешения → «Физическая активность», затем включите счётчик снова.',
    st_e_sensor: 'На этом телефоне нет датчика шагов.', st_upd: 'Чтобы считать шаги в фоне, установите новую версию приложения Birga (2.0). Ставится поверх старой — данные сохранятся.', st_upd_btn: 'Скачать новую версию',
    inst_real: 'Установить приложение Birga', inst_real_sub: 'Настоящее приложение — без значка браузера, на весь экран', inst_badge: 'Текущий значок добавлен через браузер (Яндекс/Chrome). Удалите его и установите настоящее приложение Birga:',
    inst_dl: 'Скачать приложение Birga', inst_chrome2: 'Или установить через Chrome', inst_open_app: 'Открыть в приложении Birga', inst_has_app: 'Приложение Birga установлено', inst_bar_real: 'Установите настоящее приложение Birga без браузера',
    inst_del_old: 'Удалите старый значок (со значком браузера): удерживайте его → «Удалить».' });
  Object.assign(I18N.en, { ai_t_img: 'Draw', ai_t_photo: 'Analyze photo', ai_t_tr: 'Translate', ai_t_write: 'Write', ai_t_math: 'Math', ai_t_news: 'News',
    ai_t_tr_p: 'Translate into Uzbek: ', ai_t_write_p: 'Write a nice text for me: ', ai_t_math_p: 'Solve step by step: ', ai_t_news_p: 'What are today’s important news in Uzbekistan?',
    ai_draw_ph: 'What should I draw? E.g. a sunset in the mountains', ai_img_q: 'What is in this picture?', ai_no_mic: 'Voice input is not supported in this browser', ai_no_tts: 'Read-aloud is not available on this device',
    ai_share: 'Send to chat', ai_again: 'Regenerate', ai_copy_t: 'Copy', ai_say: 'Read aloud', ai_limit: 'Too many requests to Birga yordamchi. Please try again later.',
    ai_drawing: 'Drawing… (10–30 seconds)', ai_no_chats: 'No chats yet — message someone first.', ai_img_err: 'Could not draw the picture. Please try again later.',
    att_file: 'Photo, video or file', att_game: 'Invite to a game', att_game_sub: 'Chess, checkers, battleship…', att_title: 'Send',
    ai_name: 'Birga yordamchi', ai_sub: 'Ask me anything', ai_ph: 'Type your question…', ai_hello: 'Hi! I am **Birga yordamchi** — your smart assistant. 🤖\nAsk anything, send a photo to analyze, 🎨 ask me to draw, translate, write, solve problems or find fresh info on the web. You can also ask by voice 🎤.',
    ai_clear: 'Clear conversation', ai_err: 'Birga yordamchi could not answer right now. Please try again later.', ai_think: 'Thinking…', ai_copy: 'Copied', ai_note: 'Birga yordamchi can make mistakes — check important info.',
    ai_ex: ['What should I cook today?', 'How can I learn English fast?', 'Write me a greeting message', 'Translate “thank you” into 5 languages'],
    st_title: 'Step counter', st_on: 'On · friends see your steps today', st_off: 'Off', st_note: 'Counts with the phone sensor. Due to browser limits it only counts while Birga is open.',
    st_enable: 'Turn on', st_disable: 'Turn off', st_noperm: 'Motion sensor permission denied', st_nosensor: 'No motion sensor on this device', st_today: '{n} steps today', steps_word: 'steps',
    st_note_app: 'Uses your phone’s built-in step sensor (as accurate as Samsung Health) — even when Birga is closed and the screen is off. Your phone will ask for “Physical activity” permission — tap “Allow”.',
    st_on_bg: 'On · counts even when the app is closed', st_bg_on: 'Counting with the phone sensor — even when Birga is closed', st_synced: 'Last update',
    st_bg_need: 'Right now it only counts while the page is open. Install the Birga app to count accurately in the background.', st_bg_btn: 'Install the Birga app',
    st_ios: 'On iPhone, browser limits mean it only counts while Birga is open.', st_e_perm: 'Permission missing: Settings → Apps → Birga → Permissions → “Physical activity”, then turn the counter on again.',
    st_e_sensor: 'This phone has no step sensor.', st_upd: 'To count steps in the background, install the new Birga app (2.0). It installs over the old one — your data stays.', st_upd_btn: 'Download the new version',
    inst_real: 'Install the Birga app', inst_real_sub: 'A real app — no browser badge, its own icon, full screen', inst_badge: 'Your current icon was added by a browser (Yandex/Chrome). Remove it and install the real Birga app:',
    inst_dl: 'Download the Birga app', inst_chrome2: 'Or install via Chrome', inst_open_app: 'Open in the Birga app', inst_has_app: 'The Birga app is installed', inst_bar_real: 'Install the real Birga app, no browser',
    inst_del_old: 'Remove the old icon (with the browser badge): long-press it → “Remove”.' });
} catch {}

/* --- o'yin taklifi xabari --- */
const MPN = { chess: ['♟️', 'Shaxmat', 'Шахматы', 'Chess'], checkers: ['⚪', 'Shashka', 'Шашки', 'Checkers'], battleship: ['🚢', 'Dengiz jangi', 'Морской бой', 'Battleship'], connect4: ['🔴', '4 qator', '4 в ряд', 'Connect Four'], gomoku: ['⚫', '5 qator', 'Гомоку', 'Gomoku'] };
const MPC = { chess: ['#78350F', '#1C1917'], checkers: ['#B91C1C', '#7F1D1D'], battleship: ['#0369A1', '#1E3A8A'], connect4: ['#2563EB', '#7C3AED'], gomoku: ['#A16207', '#713F12'] };
const mpName = (g) => (MPN[g] || ['🎮', g])[1 + Math.max(0, ['uz', 'ru', 'en'].indexOf(LANG))] || g;
let gamesLib14 = null;
const loadGames14 = () => (window.BirgaGames ? Promise.resolve() : (gamesLib14 ||= loadScript('/games.js?v=' + (S.config?.v || Date.now().toString(36))).catch((e) => { gamesLib14 = null; throw e; })));
function gameMsgHTML(m, attrs, reply, metaHtml) {
  const gm = m.meta?.game || {}; const e = (MPN[gm.g] || ['🎮'])[0], c = MPC[gm.g] || ['#1F6BFF', '#8A2BE2'];
  if (gm.room) loadGames14().then(() => { BirgaGames.GameCards.want(gm.room); BirgaGames.GameCards.paint(gm.room); }).catch(() => {});
  return `<div ${attrs}><div class="bubble">${reply}<div class="game-card" data-groom="${esc(gm.room || '')}" style="--g1:${c[0]};--g2:${c[1]}"><span class="gc-e">${e}</span>
    <div class="gc-t"><small>🎮 ${esc(PREV14[0])}</small><b>${esc(mpName(gm.g))}</b><span class="gc-st"></span></div><button class="gc-go">▶</button></div>${metaHtml}</div></div>`;
}
const PREV14 = { get 0() { return { uz: 'O‘yinga taklif', ru: 'Приглашение в игру', en: 'Game invite' }[LANG] || 'O‘yinga taklif'; } };
$('#messages').addEventListener('click', (e) => {
  const b = e.target.closest('[data-groom]'); if (!b) return;
  e.stopImmediatePropagation();
  const room = b.dataset.groom; if (!room) return;
  loadGames14().then(() => BirgaGames.openRoom(room)).catch(() => toast(t('net_err')));
}, true);
{
  const basePrev = preview;
  preview = function (m) { if (m && !m.deleted && m.type === 'game') return `<span class="tag">🎮 ${esc(PREV14[0])}</span> ${esc(mpName(m.meta?.game?.g))}`; return basePrev(m); };
}
{
  const baseCS14 = connectSocket;
  connectSocket = async function () {
    await baseCS14();
    S.socket?.on('game:state', (st) => { try { window.BirgaGames?.GameCards.set(st.id, st); } catch {} });
  };
}

/* --- biriktirish menyusi: fayl yoki o'yin --- */
$('#btn-attach').onclick = () => {
  const c = S.chats.get(S.current);
  const canGame = c && c.type !== 'channel' && !c.self;
  if (!canGame) return $('#file-input').click();
  modal(`<h3>${esc(t('att_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="att-sheet"><button class="row-btn" data-at="file"><span class="ri c2">${icon('clip')}</span><span>${esc(t('att_file'))}</span></button>
    <button class="row-btn" data-at="game"><span class="ri c5">🎮</span><span>${esc(t('att_game'))}<small>${esc(t('att_game_sub'))}</small></span></button></div>
    <div class="att-games hidden">${Object.keys(MPN).map((g) => `<button data-g="${g}" style="--g1:${MPC[g][0]};--g2:${MPC[g][1]}"><span>${MPN[g][0]}</span><b>${esc(mpName(g))}</b></button>`).join('')}</div>`);
  const card = $('#modal-card');
  card.onclick = (e) => {
    const a = e.target.closest('[data-at]')?.dataset.at;
    if (a === 'file') { closeModal(); $('#file-input').click(); return; }
    if (a === 'game') { card.querySelector('.att-sheet').classList.add('hidden'); card.querySelector('.att-games').classList.remove('hidden'); return; }
    const g = e.target.closest('[data-g]')?.dataset.g;
    if (g) { const cid = S.current; closeModal(); loadGames14().then(() => BirgaGames.invite(g, cid)).catch(() => toast(t('net_err'))); }
  };
};

/* ======================= BIRGA AI ======================= */
const AI_LOGO = 'data:image/webp;base64,UklGRi4WAABXRUJQVlA4ICIWAABQWwCdASrAAMAAPj0cjEOiIaGnKHPLKOAHiWgDsB5TwDq9uXda/Ir8p/lU4N6T+8Hdb+x/+T/F/IfyT588ybyL9Y/2/9t/c7+9/AD/Y+zf8+f8n3B/00/tH9U/wf/b/u/de8yf8r/qn/p/uPun/6H/Tf533Uf4P9wPcA/xn+s6yr0Fv5P/ff//7Of/E/dD4OP2r/bz4Ff5p/df/F+f/fkfwDMR8vX7i6B32I/Gf1rkZ4AX4l/Kv75+TH9e/dLnrrP+gd7H/Vf9l6UU1nqi9wDhLKAn5t/33p7/9P+Q8+P0n/4P8T8BH81/sv/C/wHaP/cn2bv23//5le3RIRAI4rmxS+Rn61wcrz3T7bmaem5M4bmw17ZMmD8eEqqKSRqUBu+ZEbs9zbVvv53M3q9b9uUE4Vc49XXuTXCFEjXpgdtKUCBDwGtI70om9Yoei70iZSqA2QmpkcbOykBqcBmRF7V/5zYIomyOkXqqVagGYW+qo6w7Ml/UcVAz9jxCNivg9VEjT1E2lJjTQRj+NAXc8zr4GDT0hxGGW/9MJHdE0LiNwoy+PyWah2OBqw1tkyORZA/jC0Kops7/CFl+oovgXzgK96ZNCvX7hX2lbr2CylGEgd/Pn7XJMafuVFx0uYi9W+yyHklXrIukCtLnCYdVcA6VCbvyZ9/YO9fc/wcTj5L81ugxB4XymTAOYRoELaScuK+Toj9vFMrT8a94BEL2Fi1xNXen5MZt26pYH284inRYSbFT88mOaE1eEFocWoLwyqOYLZMlat9tO/RsE8Qebhvxpk19eCeTdiU/Rj0ZMhqjbItcrpJSPTdyofJr88301mkm05Ny0E1qIfdC+yOaqfN9WjPv+zkSkjezQjcXxp5aK5L/TJaUmgrLumnflKmf9Vtuw1///qIAXXxYdNDKPgPqBAFZZdrA3M/TWxZ+Gx+/Pb1SkBJxwWL+r7w/a31kl6Qehrrwv77Gn1M2HQ1KZV2oBu4AAP788MWVdpsZG0XSVfvlmIoKXKamoihXmryHHOR+ggyoRhJy0WqllCBHfwKqHhzkMlibKdqNgfbu326L+rtn8CvQYvZUERbJp86lnshi7suLELCI0f4PSSBRzxLXCA7iI0qRY6n6ExkuJHZ4AN+RVU083HKBPBx+OBiEG359P0C//738Rs/hynz7gAdYaR0ZThrhTEaoYdNh9a3fvyCUk3L69AoM7w0nHvDAt3pUb7jjidO4eLjDgILU7qHuTHK7idjiTWI5D3OWLVSRfaaxDkjnqx0Mdq3MOerodJlDJJlJdFgXLRNIhadGIH7IoFgm6ZFUwKao48jy/dWuRYw9euPHFwx3TlxDIqcB1REowPXnvExWmimYXW24ZgqiR/8NK0Y5o5LbQvcl1bEoC/0zW80e5v5Nt9cqPXwhUKOPkXuh0svTbQT/6rwfR8LOVlNikT0M0hv/6xmF2hYMc/Yr7uA6xRSheeJtCwc85j8petN7iN3DOPi3n+k/rZogkLEEqWwyViqdTdz0mxnrCqZ59/b3BMBFOuLsFWUdVjh+s6bWtPRBOG/LTyszWIWhMNVgfNn95hL7pwfO6IwyZaKHdlQJsF7kON29XBnooIKhr6UyFNG+oL+Hv/jm+Stb8b1sO6IuzRTNZY/IEMC4v7/nJfASAQCtF+hS6CRahvw3ueYfX9O4fiQktplquUzYjvSIzBHbmpwHd8zpwfTYF30tme5NjJ9GicDoyo5sGKvSdNOSGH2VHPmxibqZNC6+qPXOiImwweX5WCwY/sz7/oHg2bFPlYWwS6WlFdTSZA4Ccs6CwATHi1f+1+kPCeqJVBK8ja+C3e6+zxZ+h/vcsqQXs4UWMAJM3M+LbFoGCvnFfe8Nr0z3adKYNs/LBwJt6yq2fx2ayVy7AX8RRJqN2rdbdT9YJ/L3G5UEwzPb5kwvb0sczJKMpbPKRPvsf1aX1O2iH5/wFp5qR71KZjmN3D1mTavw+BqKfN3qX0X9ns89Uqo7Ve5Yfb4WOz5Y9lNlcsnc/TMdHvLjgJvrFJv7AOfqTwEbeld9PEUxxFyU7CUVvlRoUL0U4C8yfc62S2ALJU5mLL8xcO47QpuLtXNnLkBijgNxhRoRTV2cCJuQ9KFUfF+NKuLpk/sCPj8j0oGaODZB/ohAUEyJFyv4tOh1Ujm9JTh8O9FEnQOCz9VqJD8P8LbXOPRUOmwww8ffYAACS2PxBRSFwSqvLbj2QUypevtK0Z4dfeQJ0IpTr0QAJexYCkKtkha3qnG5Yf4ybkSWRG/X6VV6gM3YbVoNmrnyVEeetmtnbNsRkCq+5byAT4wejBwZdnILmnsbz+6l/kZXYcQmyY0+GSPTAptSsVcrzrCZzdTUwz3VjlgboFYTn1PMbpzH3+A1muG3z3eR9nvaSzcKJyzLm+sFTWGHKfTtr9CpR80chuu5ey22eQhqKetdpMm+6VtwH9xHpGVZqOfkPy8lXpo+0TNpafxim5LWLsIr8J/IZ6+wtSHSMsXVdOH5JS/kyaUHNPUFbFXPGXsJxvqd/eYEsbBhUORWdk7Wqpy04j78mPd0P6hUy6oPvLR08Jh6bEmQ//3ywPJ6KjtTfp8LhBnk+/HP96zpTyNEx3+jy2KOGd1SXDwpq9aRguITyeWWl0a/BklOuXAiCCEwL8Jbr5Pv/0Vk2yrWtt1c0jG2edq66YpqSPq+0gnECstAVbagIgECERQ6nBp5CYEey3q31m6SsE4w0I94UzBSlVf9qxHxfRyeZQbj6rJmOyAEBV7f/5queoeJtikVf78D0GU1SEB7QgmcvS5Ky7b5KEfZ2/5VBDzyDani86k6ZylHfakLuQ1K2ZX/4jjllAmremn2bqZ3s8Hzx/iZR1L3P1S5oI+zxzp/z1HCqGDebR5gRJMFCKF1Pg3SXunp91xhTplgbqf6F+4wO5ohMWDQ2Opos3ZUqgaenaaPKjGkhIxm2KzoUEiYDGqrtXkzU48R14vMxsF+uoKitZikV8zq/KpkupUtijyTD4fOxgyeD6A27hP2wGyhaZ/ehXpR7UKqZzxs2dx4umUYxLf1ERJu7DyyaAHHmzp4uZLTr88WdyeLT/99UM5Ko3gLl/lL/4YkwheGdAFQ+GEQGHm+AYlkGA8h+TJXG5hK1YJbx6S+nnNI+vmlj0wsjcCLvd0zNGA1YgCDwHlrijzzYDw/PaxLSQ45Tx1IGfpd8hs5hp3bluNr+TBhDT+7sy8tp3Xpt8RkWlqmdWCj18giiJRJWtErRYW0cDu9+k1k9GC7SCkUUG92Z6mDP03bvvzdZZzOLJ5ZcHyhsErJGOuwvdpLMKhN6l55p6Hkw7GcnS9z1Xs8ym4CB2IUMSYmm0OMCCGf7jF0l7j1nC3heZyDh6NoZ11PMcGKZh1McBRy4/nKenG/svPftL8UC8KsZ0GQ43UFToQlJjwzEFOwPhm6fpFIU33v5GjnLfs9a578Llq71YmVrfbAGkSM3xEJK6krh+W1P4K3euCMz2umeJiv1ibHBPYb+F8aE1h+EOwZPmA/5dcJUSWivgFkWHvhbD70LLnw7OHdkRiAoeYaybcf68JGqhRboy6m2mW97pvBnt9D7WQT1whDmEzKZpL5TnIF6kD1d3+HOTRpIYtO7UOy4c+IqC2lQ0j+ht6kPMPFNdQGVlHn4CqgG4BM+1FDe3fw2bEpFFhoZlv8WVlU0dpN5FrpFnYmA/V0DgutR2qhbksQSd9k3vWI1sac8HhvZY6bcjo/MQVtauHKEEmfmTPqlwBYl00DCFNXBAq07xGJzvVFtbEmPM8JU6WzpTB7bdnHJ9KmEctZKzrbSwGNWDaNlFpcNV2jNrtqG5qqROSBhulP75EVurxR/N8mmBZYAim4c3ghARZXbOaOhMHo1g5TGpDpmiYBwDNx6xjaBMkBuvf0Q/Q5lkQcY89NP8ytLDISA+X8qwDq9ckXb2hF3pjqS0lGvyhzKDn0O/W45j2u5hArpBUHfeT4UuM8KLJPNxuXPxbHdbUbBdsnFMdOF+gt4VLh++SAbskzt6866KjiwP3konEzFGnWUhx1MCjIKBq0aKeAZMGSWYrBhciVGT4A0vPKYtoylS39fFPVRRY/Z5edRxi8blb/kfobaXVn0mi5oci7izfHFA9VXoSiLc7vkiWhkmemp2qS8aWddJgF6O67XRV3n6jLrF6O/+lr1dEZcphwzX7+zXAAGCOPPMnvdyHGjUau9C6h5eVnXg3FDqMapU8BkvkAb/InrATMcDS8PZTnEJ+0T6GOuY0sSOpUsAyxCYaRLSqyIW6Cv7tgdQynmfx2/HWZNgbrZC4oOkH2dtQd40nIJ/701IWifPFeYD7WFWKNMOz0sMbvhuKs9qDvSaqNgcTl3R+3f3VItATgd8sjta/jcShx4SN9O4YxBUpdE9LCbC3H8GhBW4ikUTL0RH4dAQsDIMljHBkIhZT96hFfrUWSZgWHKmtdT1LLc3J1yuT7qU7oRiLLfKn3ae0XRlL+31vgKtfW8dDVv1ridBBFhSedqHQiXz466p2dZrf1zHxIrlYl7uDuIZDmRtk4aOvpX2yNZL85k0NJVDtzSbSJY/TxGZate64faR1seyU0S4BBprby7mlbdi6Kf7ojjgQ4jQan+bl5ckL53PxCnPOztpUsUEVdNQP4oGU2OPd60UOtVjWW32iASmTKuA17qsMIT3kQ76SEo1vVK8nqlPigh8f+KMvvnyYzuQ9FusAEDU9yYuZPC9BBQOXXRuQX2jaEQ06qfH/laPbb8lfxSzxJhAQwhkFr+VR5lExFNwW6cksNqQVGxSMmOhrJzDSGXRDAgfCksD+RyyQaDsnOCVKB8wbf7mOGobM+xVEKG1qoQPv/6A8ZLZziN8bPcJSqbFjMXpJLiSUBxkvbqilPvK38BVVNjU9leDjnaIJqnzTuz29MUdUb3+li8xbsCvuHII0eX4/AgPyNYx+prES0MiIFDoRD3Vsa115mtY3H99JDUj/Pn34kNZYZ4xegfPOWgWkiAVWVa5/u4Bt5o9IhbjqI9LXrPbk05u/Cxf9qWZXbGEVhX1eYOtbcZ/ujOu78/uxTmJcl3FhhhEOsnBOwh8hWeXtYgs8gbL18Ab2WxL6l55xP7Aofioj4qnZE5SDSgFF74zXHztPzYpTxBWz7JmxNP/XOQ6CB8tqVtE6W7q+/8D7feoi3JPvKPuTA6OkULNPO+4dvArGX8M7yqpBO4u/i2cgnXoIOnLlHQVYRDJNKWqZ6LEYIwo2K047bBA/P67M4Q8xG8Armfuvq2EY8G89czPujMgmT+zINGzcKqMgz2l3lf1N2RaTQwUpVzl+Fb4fSQIfTb1HrTD+USifyi0zmgWmKXfm/fyHI9jw55QxmVu7kj93sRC04A5xaQ72oHEikAz1SRBDZp8g8n0N/v5meZqZhyhc+iVNTmTU303wetzYqMejHJ/n/R1K/eIH3KYpIvaBzv8YS8pt9fdI9w/n80HUffUCjSGkhVhKtk6F2B+Zktr/VGHtiBgXQemqPRBQh04AwoGz4YTTpCO7Dw/y7SDbNlgfM8eBBQxz7f6k8+0/W9femPvboNCslSyK8FKX+I/Zpq0derME+9RGsWnD+N2uhD6uY3unuocnkgzxnmb5kE0oH0/mDNTKepioyEjPc4Gyn1Ey5i4Yhjw2VQcQ+WEkihGv9anK/gtmQAULGoHWllzbzHEPVplqiWhLm+KAroeccvU/6dOofW+D5I+nM5/zYUKrJOxdChVIuYEfmKf6aNnmalmujzk+/PdVzxxCcjIuaAiPk5juOlMY0DqViLMfNAW/UG4jgBU8ovF7f8zLPIEkxPENj45j0/xsIMFVntCDR1WzwgRzTTGK2oFQVPmdsWJjJnDpHVhQrAO2ZLIAiNtI2HWI9/lvzfCgl/WHCInUGbZw6JLt+9flEU8Bn/k9QfR9R8Mp/itRWS0nw6I/+vnaadqxRKfhpgxaHCMDxEwRHHHwEh121GnJytLiQRr72AWKQW4UdDgbpCnVkHDtm/Eg8DhokPNLiC0DPkSNZ3FaMoQkFtPZc+PVEsLhS/ZpQIwQO6VgwL+G9iuGZIA1PCAR9+FOPBYIxxqieYt839HJSDB3fRDO1rRSglSI5vnr1kXXJkyndC4p8zU2+qJXiNXzX+pd4KiX/g6nXiLWHOdPV9njU/X1CArUOOKVdbtirFU13UT9lMCwIwCCfYt/V0uQTIHYEGHHDDfY6qyGtUk6ZjVAv/bxu7WZf8So4/aoHeZd150GHmiJFu5eErOtQM6Hi6kM7RlT3MZv91kFJFotqe7cHGw0NNjtIBP83W3FeqA7Y2hsCplo1pm9EKrEu3fcAXZUcGETvJjfD2nDCcO3X1n80jEdHrue+XvifxsbubCjL0MZ60EvQYSBoVb48BjL4TE9ifpHHWRu+M3YvexOG/qXNSx9fetZMG3HuUftMZ4+kjNQLyWuw35pieA7Hg/fFw8TqNUnJ35TyJ8ocjtNVKV73JIVCu3A0RkGI9PYdMeRnkewRgse2yj1fRzboe56k7nCH8bEDWLTIjxAjFZ+7hT28VC4PkbdsK/jWpb3W63l1klWGKdw968d4QhfHiViYDg+5exuW+7IhMpbTNWrgxcLXyi5zfm/vu0PzNb+mNeTWyZYIYo4zL66RjR/pRtaZhzpO/VcVEn7d2oN8kWy9yBCDPhXrp2DhRYqCZvHZA+xbkUi3QBMcF1wdVB5NsaX5wKZGs3LsEwu7Iro7I/UlmB60PkkgbpKDJZfkYhpbF8oRc0kmWOhgjLCB3e6CNQh9QIEFDBANKtz2yg+TbHvlS0yZyGJ2EKywwumX7s7Gk4N2ko/C5X6uITPB9OIj/rxYZ1cAtc/TDa28/qOrAumM+lbpqWQvv2lyJ/uaOUy8DqKLpfGgsgaMF05V9VWvLvOK6tipVZVJz8uiYi06rsIpTDpSiNaNWJA5Qb+t4bYqOF19Ms+OcYbDBObllZ7KoxdxWUd5qhPBSVBYwUudG1qjUwEgOC0lgMVTvbOFMPvnGz0nrQW8V+4c0Uy72qvLx95CM0JRLU+pA76LWzMfy/oGnV89BvS8ktbN/PY4JYfvDnul93VbUYqjWVJpXGIERp7Z6z4wd8gLgqZHF34FM7Gu1720lWhAgmJdG+dt47TR+bDZjXSNK9vVA9GyVuv8s4omaklDqEDtRJ9JObzSXRXrR11eXFpoOP2xuKyxKu6MGA1r7x94bvnqb2cVnEAK/insyeablLOLupV8WioNU6xZsJHGH3enPPATrDPc3QlVp7lVbZc2CBGBzcljpqT/J3GDGroTRYbDX7GTDXh9P8BL/MDTVBQbSXohEVArYiPOd627ihKRjwXuLJl3pQYYvifT7CBI1M77wQq7lgy14y7PjWomiPi683k3T4Lr2hPkKMANVJ/385sElB1jaE3TTdpJUK1tafHPX+iNCTeCKGyWeK/GEV2tyr/ZM5m05PbmLS326l0GJ4nNqiXS5HywOku9QJGkusvNpOOimoaLbelWL3Y0KXtDzoeMBtsLX43hMtyusKWpvux36i/tvPEKEaafrDBu+IGf2xYmff2eoz+AAA==';
const aiAv = (cls = 'ai-av') => `<img class="${cls}" src="${AI_LOGO}" alt="Birga yordamchi">`;
const AI = {
  key: () => 'birga_ai_' + (S.me?.id || 0),
  hist: [], busy: false, img: null, rec: null, speaking: -1,
  load() { try { this.hist = JSON.parse(store.get(this.key()) || '[]'); } catch { this.hist = []; } },
  save() { for (let n = 40; n >= 6; n -= 8) { try { store.set(this.key(), JSON.stringify(this.hist.slice(-n))); return; } catch {} } },
  md(s) {
    let h = esc(s);
    h = h.replace(/```(\w*)\n?([\s\S]*?)```/g, (_, l, c) => `<pre><code>${c.replace(/\n$/, '')}</code></pre>`);
    h = h.replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?:;]|$)/g, '$1<i>$2</i>');
    h = h.replace(/\[([^\]\n]{1,120})\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    h = h.replace(/^#{1,4}\s+(.+)$/gm, '<b class="ai-h">$1</b>').replace(/^\s*[-*•]\s+(.+)$/gm, '<span class="ai-li">• $1</span>').replace(/^\s*(\d+)[.)]\s+(.+)$/gm, '<span class="ai-li"><b>$1.</b> $2</span>');
    return h.replace(/\n/g, '<br>').replace(/<\/pre><br>/g, '</pre>').replace(/<\/span><br>/g, '</span>');
  },
  ensure() {
    if ($('#ai-page')) return;
    document.body.insertAdjacentHTML('beforeend', `<div class="ai-page hidden" id="ai-page">
      <header class="ai-head"><button class="icon-btn" id="ai-back">${icon('back')}</button>${aiAv()}<div class="ai-tt"><b>Birga yordamchi</b><small id="ai-st"></small></div><button class="icon-btn" id="ai-clear" title="">${icon('trash')}</button></header>
      <div class="ai-msgs" id="ai-msgs"></div>
      <div class="ai-tools" id="ai-tools"></div>
      <div class="ai-prev hidden" id="ai-prev"></div>
      <footer class="ai-comp"><button class="ai-ic" id="ai-att" title="">${icon('clip')}</button><input type="file" id="ai-file" accept="image/*" hidden>
        <textarea id="ai-in" rows="1"></textarea><button class="ai-ic" id="ai-mic">${icon('mic')}</button><button class="ai-send" id="ai-send">${icon('send')}</button></footer></div>`);
    $('#ai-back').onclick = () => this.close();
    $('#ai-clear').onclick = () => { if (!this.hist.length || !confirm(t('ai_clear') + '?')) return; this.hist = []; this.save(); this.render(); };
    const inp = $('#ai-in');
    const grow = () => { inp.style.height = 'auto'; inp.style.height = Math.min(140, inp.scrollHeight) + 'px'; this.sendState(); };
    inp.addEventListener('input', grow);
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !('ontouchstart' in window)) { e.preventDefault(); this.send(); } });
    $('#ai-send').onclick = () => this.send();
    $('#ai-att').onclick = () => $('#ai-file').click();
    $('#ai-file').onchange = async (e) => { const f = e.target.files[0]; e.target.value = ''; if (f) this.setImage(f); };
    inp.addEventListener('paste', (e) => { const f = [...(e.clipboardData?.files || [])].find((x) => /^image\//.test(x.type)); if (f) { e.preventDefault(); this.setImage(f); } });
    $('#ai-prev').onclick = (e) => { if (e.target.closest('[data-x]')) { this.img = null; this.paintPrev(); } };
    $('#ai-mic').onclick = () => this.listen();
    $('#ai-tools').onclick = (e) => { const b = e.target.closest('[data-tool]'); if (!b) return; const k = b.dataset.tool; if (k === 'img') { this.mode = this.mode === 'draw' ? '' : 'draw'; this.paintTools(); inp.focus(); return; } if (k === 'photo') { $('#ai-file').click(); return; } inp.value = t('ai_t_' + k + '_p'); grow(); inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); };
    $('#ai-msgs').onclick = (e) => {
      const ex = e.target.closest('[data-ex]'); if (ex) { inp.value = ex.dataset.ex; this.send(); return; }
      const a = e.target.closest('[data-act]'); if (!a) return; const i = +a.dataset.i, m = this.hist[i];
      if (a.dataset.act === 'copy') navigator.clipboard?.writeText(m?.content || '').then(() => toast(t('ai_copy'))).catch(() => {});
      if (a.dataset.act === 'say') this.say(i);
      if (a.dataset.act === 'again') this.again(i);
      if (a.dataset.act === 'share') this.share(m);
      if (a.dataset.act === 'img') openViewer('image', m.gen || m.image);
    };
    trackEl($('#ai-page'), 'ai', () => this.close());
  },
  mode: '',
  paintTools() {
    const tl = [['img', '🎨'], ['photo', '📷'], ['tr', '🌐'], ['write', '✍️'], ['math', '🧮'], ['news', '📰']];
    $('#ai-tools').innerHTML = tl.map(([k, e]) => `<button data-tool="${k}" class="${k === 'img' && this.mode === 'draw' ? 'on' : ''}">${e} ${esc(t('ai_t_' + k))}</button>`).join('');
    $('#ai-in').placeholder = this.mode === 'draw' ? t('ai_draw_ph') : t('ai_ph');
  },
  sendState() { $('#ai-send')?.classList.toggle('off', !($('#ai-in').value.trim() || this.img) || this.busy); },
  async setImage(f) {
    if (!/^image\//.test(f.type)) return;
    try { this.img = { full: await this.shrink(f, 1280, 0.82), thumb: await this.shrink(f, 360, 0.7) }; } catch { toast(t('err')); return; }
    if (this.mode === 'draw') { this.mode = ''; this.paintTools(); }
    this.paintPrev();
  },
  shrink(f, max, q) {
    return new Promise((res, rej) => { const u = URL.createObjectURL(f); const im = new Image(); im.onload = () => { const k = Math.min(1, max / Math.max(im.width, im.height)); const c = document.createElement('canvas'); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k); const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(u); res(c.toDataURL('image/jpeg', q)); }; im.onerror = () => { URL.revokeObjectURL(u); rej(); }; im.src = u; });
  },
  paintPrev() { const p = $('#ai-prev'); p.classList.toggle('hidden', !this.img); p.innerHTML = this.img ? `<img src="${this.img.thumb}" alt=""><span>${esc(t('ai_img_q'))}</span><button data-x="1">${icon('close')}</button>` : ''; this.sendState(); },
  listen() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { toast(t('ai_no_mic'), 3000); return; }
    if (this.rec) { this.rec.stop(); return; }
    const r = new SR(); this.rec = r; r.lang = srTag(); r.interimResults = true; r.continuous = false;
    const inp = $('#ai-in'), base = inp.value ? inp.value + ' ' : '';
    $('#ai-mic').classList.add('rec');
    r.onresult = (e) => { inp.value = base + [...e.results].map((x) => x[0].transcript).join(''); inp.dispatchEvent(new Event('input')); };
    r.onerror = (e) => { if (e.error === 'not-allowed') toast(t('ai_no_mic'), 3000); };
    r.onend = () => { this.rec = null; $('#ai-mic')?.classList.remove('rec'); };
    try { r.start(); } catch { this.rec = null; $('#ai-mic').classList.remove('rec'); }
  },
  say(i) {
    if (!window.speechSynthesis) return toast(t('ai_no_tts'), 3000);
    speechSynthesis.cancel(); if (this.speaking === i) { this.speaking = -1; this.render(); return; }
    const m = this.hist[i]; const txt = String(m?.content || '').replace(/```[\s\S]*?```/g, '').replace(/[*#`_>\[\]()]/g, '').slice(0, 4000);
    const u = new SpeechSynthesisUtterance(txt); const lang = { uz: 'uz', ru: 'ru', en: 'en' }[LANG] || 'uz';
    const v = speechSynthesis.getVoices().find((x) => x.lang.toLowerCase().startsWith(lang)) || (lang === 'uz' ? speechSynthesis.getVoices().find((x) => /^(tr|ru)/i.test(x.lang)) : null);
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = lang;
    u.onend = u.onerror = () => { this.speaking = -1; this.render(false); };
    this.speaking = i; speechSynthesis.speak(u); this.render(false);
  },
  share(m) {
    if (!m) return;
    const list = [...S.chats.values()].filter((c) => !(c.type === 'channel' && !['owner', 'admin'].includes(c.role)) && (c.last || c.self)).sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0)).slice(0, 60);
    modal(`<h3>${esc(t('ai_share'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="chat-pick">${list.map((c) => `<button data-cid="${c.id}">${chatAvatar(c, 'sm')}<b>${esc(chatTitle(c))}</b></button>`).join('') || `<p class="empty-note">${esc(t('ai_no_chats'))}</p>`}</div>`);
    $('#modal-card .chat-pick').onclick = async (e) => {
      const b = e.target.closest('[data-cid]'); if (!b) return; closeModal();
      try {
        if (m.gen) await emitSend({ chatId: +b.dataset.cid, type: 'image', file: m.gen, mime: m.mime || 'image/jpeg', size: m.size || 0, text: '🎨 Birga yordamchi', meta: { w: 1024, h: 1024 } });
        else await emitSend({ chatId: +b.dataset.cid, type: 'text', text: '✦ Birga yordamchi:\n' + m.content.slice(0, 4000) });
        toast('✓');
      } catch (er) { toast(er.message || t('not_sent')); }
    };
  },
  open() {
    this.ensure(); this.load();
    $('#ai-st').textContent = t('ai_sub'); $('#ai-clear').title = t('ai_clear'); $('#ai-att').title = t('ai_t_photo');
    this.paintTools();
    $('#ai-page').classList.remove('hidden'); this.render(); this.sendState();
    if (!('ontouchstart' in window)) setTimeout(() => $('#ai-in').focus(), 50);
  },
  close() { try { speechSynthesis?.cancel(); } catch {} this.speaking = -1; this.rec?.stop(); $('#ai-page')?.classList.add('hidden'); },
  render(scroll = true) {
    const box = $('#ai-msgs'); if (!box) return;
    const hello = `<div class="ai-m bot">${aiAv('ai-mav')}<div class="ai-b">${this.md(t('ai_hello'))}</div></div>`;
    const ex = this.hist.length ? '' : `<div class="ai-ex">${t('ai_ex').map((x) => `<button data-ex="${esc(x)}">${esc(x)}</button>`).join('')}</div>`;
    const lastBot = this.hist.map((m) => m.role).lastIndexOf('assistant');
    box.innerHTML = hello + ex + this.hist.map((m, i) => {
      if (m.role === 'user') return `<div class="ai-m me"><div class="ai-b">${m.image ? `<img class="ai-ui" src="${m.image}" data-act="img" data-i="${i}" alt="">` : ''}${m.draw ? '🎨 ' : ''}${esc(m.content).replace(/\n/g, '<br>')}</div></div>`;
      const acts = m.err ? (i === lastBot ? `<div class="ai-acts"><button data-act="again" data-i="${i}">${icon('refresh')} ${esc(t('ai_again'))}</button></div>` : '')
        : `<div class="ai-acts">${m.gen ? '' : `<button data-act="copy" data-i="${i}" title="${esc(t('ai_copy_t'))}">${icon('copy')}</button><button data-act="say" data-i="${i}" class="${this.speaking === i ? 'on' : ''}" title="${esc(t('ai_say'))}">🔊</button>`}
          <button data-act="share" data-i="${i}" title="${esc(t('ai_share'))}">${icon('forward') || '↗'}</button>${i === lastBot ? `<button data-act="again" data-i="${i}" title="${esc(t('ai_again'))}">${icon('refresh')}</button>` : ''}</div>`;
      const src = m.sources?.length ? `<div class="ai-src">${m.sources.map((s, k) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${k + 1}. ${esc(s.title || new URL(s.url).hostname)}</a>`).join('')}</div>` : '';
      const body = m.gen ? `<img class="ai-gen" src="${esc(m.gen)}" data-act="img" data-i="${i}" alt="">${m.content ? `<div class="ai-cap">${esc(m.content)}</div>` : ''}` : this.md(m.content);
      return `<div class="ai-m bot${m.err ? ' err' : ''}">${aiAv('ai-mav')}<div class="ai-col"><div class="ai-b">${body}${src}</div>${acts}</div></div>`;
    }).join('')
      + (this.busy ? `<div class="ai-m bot">${aiAv('ai-mav')}<div class="ai-b ai-dots">${this.busy === 'draw' ? `<span class="ai-drawing">🎨 ${esc(t('ai_drawing'))}</span>` : '<i></i><i></i><i></i>'}</div></div>` : '') + `<p class="ai-note">${esc(t('ai_note'))}</p>`;
    if (scroll) box.scrollTop = box.scrollHeight;
  },
  drawIntent: (q) => /^(\/rasm|\/draw|rasm(ini)?\s+(chiz|yarat|chizib)|surat(ini)?\s+(chiz|yarat)|нарисуй|сгенерируй (картинку|изображение)|draw\b|generate (an? )?(image|picture))/i.test(q),
  async send() {
    const inp = $('#ai-in'); const q = inp.value.trim(); if ((!q && !this.img) || this.busy) return;
    inp.value = ''; inp.style.height = 'auto';
    this.hist = this.hist.filter((m) => !m.err);
    if (!this.img && (this.mode === 'draw' || this.drawIntent(q))) return this.draw(q);
    const img = this.img; this.img = null; this.paintPrev();
    this.hist.push({ role: 'user', content: q || t('ai_img_q'), ...(img ? { image: img.thumb } : {}) });
    return this.ask(img?.full);
  },
  async ask(fullImg) {
    this.busy = true; this.save(); this.render(); this.sendState();
    try {
      const msgs = this.hist.filter((m) => !m.gen && !m.err).slice(-16).map(({ role, content }) => ({ role, content }));
      if (fullImg) msgs[msgs.length - 1].image = fullImg;
      const r = await api('/api/ai', { body: { messages: msgs } });
      this.hist.push({ role: 'assistant', content: r.text, sources: r.sources || [] });
    } catch (e) { this.hist.push({ role: 'assistant', content: e.status === 429 ? t('ai_limit') : t('ai_err'), err: 1 }); }
    this.busy = false; this.save(); this.render(); this.sendState();
  },
  async draw(q) {
    const prompt = q.replace(/^\/(rasm|draw)\s*/i, '').trim() || q;
    this.hist.push({ role: 'user', content: prompt, draw: 1 }); this.busy = 'draw'; this.save(); this.render(); this.sendState();
    try { const r = await api('/api/ai/image', { body: { prompt } }); this.hist.push({ role: 'assistant', content: prompt, gen: r.url, mime: r.mime, size: r.size }); }
    catch (e) { this.hist.push({ role: 'assistant', content: e.status === 429 ? t('ai_limit') : t('ai_img_err'), err: 1 }); }
    if (this.mode === 'draw') { this.mode = ''; this.paintTools(); }
    this.busy = false; this.save(); this.render(); this.sendState();
  },
  again(i) {
    if (this.busy) return;
    const u = this.hist.slice(0, i).map((m) => m.role).lastIndexOf('user'); if (u < 0) return;
    const um = this.hist[u]; this.hist = this.hist.slice(0, u + 1);
    if (um.draw) { this.hist.pop(); return this.draw(um.content); }
    this.ask();
  },
};
{
  const baseRCL14 = renderChatList;
  renderChatList = function () {
    baseRCL14();
    const q = $('#chat-search').value.trim().toLowerCase();
    if (S.archView || FILTER !== 'all' || (q && !'birga ai'.includes(q) && !q.includes('ai'))) return;
    const last = AI.hist.length ? AI.hist[AI.hist.length - 1] : null;
    $('#chat-list').insertAdjacentHTML('afterbegin', `<li class="chat-item ai-row" data-ai="1">${aiAv('av ai-av2')}<div class="ci-body"><div class="ci-row"><span class="ci-name">Birga yordamchi<span class="ai-tag">AI</span></span></div>
      <div class="ci-row"><span class="ci-sub">${esc(last ? (last.gen ? '🎨 ' + last.content : last.content).slice(0, 80) : t('ai_sub'))}</span></div></div></li>`);
    $('#list-empty')?.classList.add('hidden');
  };
}
$('#chat-list').addEventListener('click', (e) => { if (e.target.closest('[data-ai]')) { e.stopImmediatePropagation(); AI.open(); } }, true);
setTimeout(() => { try { if (S.me) { AI.load(); renderChatList(); } } catch {} }, 1500);

/* ======================= KUNLIK QADAMLAR ======================= */
const STEPS_UPD = /[?&]steps_update=1/.test(location.search);
if (STEPS_UPD) try { history.replaceState(history.state, '', location.pathname); } catch {}
const Steps = {
  on: false, list: [], n: 0, day: '', sent: -1, ok: false, f: 9.8, base: 9.8, above: false, lastT: 0, timer: null, dev: null,
  streak: 0, hold: 0, // ketma-ket qadamlar: tasodifiy silkinishlar sanalmasin
  today() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; },
  restore() { const d = this.today(); try { const o = JSON.parse(store.get('birga_steps_d') || '{}'); this.n = o.day === d ? Number(o.n) || 0 : 0; } catch { this.n = 0; } this.day = d; },
  persist() { try { store.set('birga_steps_d', JSON.stringify({ day: this.day, n: this.n })); } catch {} },
  native() { return !!this.dev?.linked && isAndroid() && inApp(); }, // Birga ilovasi telefon datchigi orqali sanayapti
  async init() {
    this.restore();
    try { const r = await api('/api/steps?day=' + this.today()); this.on = r.on; this.list = r.list || []; this.dev = r.device; } catch {}
    if (this.on && !this.native()) this.start(false);
    this.paint(); Stories.render();
    setInterval(() => this.refresh(), 90e3);
    if (STEPS_UPD) setTimeout(() => this.needUpdate(), 600);
  },
  async refresh() { try { const r = await api('/api/steps?day=' + this.today()); this.list = r.list || []; this.dev = r.device; if (this.native()) this.stop(); Stories.render(); this.paint(); } catch {} },
  handler: null,
  async start(gesture) {
    if (this.handler) return true;
    if (typeof DeviceMotionEvent === 'undefined') { if (gesture) toast(t('st_nosensor'), 3000); return false; }
    if (gesture && typeof DeviceMotionEvent.requestPermission === 'function') {
      try { if ((await DeviceMotionEvent.requestPermission()) !== 'granted') { toast(t('st_noperm'), 3000); return false; } } catch { toast(t('st_noperm'), 3000); return false; }
    }
    this.handler = (e) => {
      const a = e.accelerationIncludingGravity; if (!a || a.x == null) return;
      this.ok = true;
      const m = Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z);
      this.f = this.f * 0.75 + m * 0.25; this.base = this.base * 0.98 + m * 0.02;
      const d = this.f - this.base, now = performance.now();
      if (!this.above && d > 1.1 && d < 12 && now - this.lastT > 260) { this.above = true; this.peak(now); }
      else if (this.above && d < 0.3) this.above = false;
    };
    addEventListener('devicemotion', this.handler);
    clearInterval(this.timer); this.timer = setInterval(() => this.flush(), 30e3);
    return true;
  },
  // Faqat bir maromda (0.26–1.6 soniya oralig'ida) kamida 4 ta ketma-ket qadam bo'lsa sanaladi — telefonni silkitish, mashinada tebranish hisobga kirmaydi
  peak(now) {
    const gap = now - this.lastT; this.lastT = now;
    if (gap > 1600) { this.streak = 1; this.hold = 1; return; }
    this.streak++;
    if (this.streak < 4) { this.hold++; return; }
    const add = this.streak === 4 ? this.hold + 1 : 1; this.hold = 0;
    for (let i = 0; i < add; i++) this.step();
  },
  stop() { if (this.handler) removeEventListener('devicemotion', this.handler); this.handler = null; clearInterval(this.timer); },
  step() {
    const d = this.today(); if (d !== this.day) { this.day = d; this.n = 0; this.sent = -1; }
    this.n++; if (this.n % 10 === 0) { this.persist(); this.paintMine(); }
  },
  async flush() {
    if (!this.on || this.n === this.sent || this.native()) return; this.persist();
    try { await api('/api/steps', { body: { day: this.day, steps: this.n } }); this.sent = this.n; const me = this.list.find((x) => x.user.id === S.me.id); if (me) me.steps = Math.max(me.steps, this.n); this.paintMine(); } catch {}
  },
  mine() { const me = this.list.find((x) => x.user.id === S.me?.id); return Math.max(this.native() ? 0 : this.n, me?.steps || 0); },
  paintMine() { const el = $('#stories [data-me] .st-n'); if (el) el.textContent = '👟 ' + fmtSteps(this.mine()); },
  appLink(path) { return `intent://${path}#Intent;scheme=birgasteps;package=uz.birga.app;S.browser_fallback_url=${encodeURIComponent(location.origin + '/?steps_update=1')};end`; },
  needUpdate() {
    modal(`<h3>👟 ${esc(t('st_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p>${esc(t('st_upd'))}</p>
      <a class="btn-primary inst-go" href="${APK_SELF}" download="Birga.apk">${icon('download')}<span>${esc(t('st_upd_btn'))}</span></a>`);
  },
  async toggle() {
    const want = !this.on;
    if (want && isAndroid() && inApp()) { // Birga ilovasi: telefonning qadam datchigi, ilova yopiq bo'lsa ham
      let tok; try { tok = (await api('/api/steps/device-token', { body: {} })).token; } catch (e) { toast(e.message || t('net_err')); return; }
      this.on = true; this.dev = { linked: true, last: null }; this.stop(); this.paint(); Stories.render();
      location.href = this.appLink('on?t=' + tok);
      [4e3, 12e3, 30e3].forEach((ms) => setTimeout(() => this.refresh(), ms));
      return;
    }
    if (want && !(await this.start(true))) return;
    try { await api('/api/steps/toggle', { body: { on: want } }); } catch (e) { toast(e.message || t('net_err')); return; }
    const wasNative = this.native();
    this.on = want; if (!want) { this.stop(); if (wasNative || (isAndroid() && inApp())) location.href = `intent://off#Intent;scheme=birgasteps;package=uz.birga.app;end`; }
    else { this.flush(); setTimeout(() => { if (!this.ok) toast(t('st_nosensor'), 3500); }, 4000); }
    await this.refresh(); this.paint();
  },
  status() {
    if (!this.on) return '';
    if (this.native()) {
      const d = this.dev;
      if (d.err === 'noperm') return `<p class="st-warn">${esc(t('st_e_perm'))}</p>`;
      if (d.err === 'nosensor') return `<p class="st-warn">${esc(t('st_e_sensor'))}</p>`;
      return `<p class="st-okk">✅ ${esc(t('st_bg_on'))}${d.last ? `<br><small>${esc(t('st_synced'))}: ${esc(fmtTime(d.last))}</small>` : ''}</p>`;
    }
    return isAndroid() ? `<p class="st-warn">${esc(t('st_bg_need'))}</p><button class="btn-ghost14" id="st-inst">${icon('download')} ${esc(t('st_bg_btn'))}</button>` : isIOS() ? `<p class="st-warn">${esc(t('st_ios'))}</p>` : '';
  },
  paint() { const v = $('#set-steps-v'); if (v) v.textContent = t(this.on ? (this.native() ? 'st_on_bg' : 'st_on') : 'st_off'); const sw = $('#set-steps .sw14'); if (sw) sw.classList.toggle('on', this.on); },
};
const fmtSteps = (n) => (n >= 10000 ? (n / 1000).toFixed(1).replace('.0', '') + 'k' : n.toLocaleString('ru-RU').replace(/,/g, ' '));
{
  const baseSR = Stories.render.bind(Stories);
  Stories.render = function () {
    baseSR();
    const box = $('#stories'); if (!box || !S.me) return;
    const map = new Map(Steps.list.map((x) => [x.user.id, x]));
    if (Steps.on) { const mb = box.querySelector('[data-me]'); if (mb && !mb.querySelector('.st-n')) mb.insertAdjacentHTML('beforeend', `<span class="st-n">👟 ${fmtSteps(Steps.mine())}</span>`); }
    box.querySelectorAll('.st[data-uid]').forEach((b) => { const x = map.get(+b.dataset.uid); if (x) { b.insertAdjacentHTML('beforeend', `<span class="st-n">👟 ${fmtSteps(x.steps)}</span>`); map.delete(x.user.id); } });
    map.delete(S.me.id);
    const rest = [...map.values()].sort((a, b) => b.steps - a.steps);
    box.insertAdjacentHTML('beforeend', rest.map((x) => `<button class="st st-plain" data-suid="${x.user.id}"><span class="st-av">${avatar({ ...x.user, online: false })}</span><span class="nm">${esc((S.users.get(x.user.id)?.name || x.user.name || '').split(' ')[0])}</span><span class="st-n">👟 ${fmtSteps(x.steps)}</span></button>`).join(''));
    box.classList.toggle('has-steps', Steps.on || Steps.list.length > 0);
  };
}
$('#stories').addEventListener('click', (e) => {
  const b = e.target.closest('[data-suid]'); if (!b) return; e.stopImmediatePropagation();
  const x = Steps.list.find((y) => y.user.id === +b.dataset.suid); if (x) toast(`${S.users.get(x.user.id)?.name || x.user.name}: ${t('st_today').replace('{n}', x.steps.toLocaleString('ru-RU'))}`, 2500);
}, true);
{
  const g = $('#set-privacy')?.parentElement;
  g?.insertAdjacentHTML('beforeend', `<button class="row-btn" id="set-steps"><span class="ri c3">👟</span><span><span data-t14="st_title"></span><small id="set-steps-v"></small></span><i class="sw14"></i></button>`);
  const paint = () => { $$('[data-t14]').forEach((x) => (x.textContent = t(x.dataset.t14))); Steps.paint(); };
  const baseRS14 = renderSettings; renderSettings = function () { baseRS14(); paint(); };
  setTimeout(paint, 0);
  $('#set-steps')?.addEventListener('click', () => {
    const km = (Steps.mine() * 0.75 / 1000).toFixed(2);
    modal(`<h3>👟 ${esc(t('st_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      ${Steps.on ? `<div class="st-big">${fmtSteps(Steps.mine())}<small>${esc(t('steps_word'))} · ≈ ${km} km</small></div>${Steps.status()}` : `<p class="muted">${esc(t(isAndroid() && inApp() ? 'st_note_app' : 'st_note'))}</p>`}
      <button class="btn-primary" id="st-tg">${esc(t(Steps.on ? 'st_disable' : 'st_enable'))}</button>`);
    $('#st-tg').onclick = async () => { closeModal(); await Steps.toggle(); };
    $('#st-inst')?.addEventListener('click', () => { closeModal(); installApp(); });
  });}
document.addEventListener('visibilitychange', () => { if (document.hidden) Steps.flush(); else if (Steps.on) Steps.refresh(); });
{
  const baseLA14 = loadAliases;
  let started = false;
  loadAliases = async function () { await baseLA14(); if (!started) { started = true; Steps.init(); AI.load(); renderChatList(); } };
}

/* ======================= ILOVA: brauzer belgisisiz haqiqiy Birga ilovasi ======================= */
const APK_SELF = '/birga.apk';
const uaNow = navigator.userAgent;
const realChrome = () => /Chrome\//.test(uaNow) && !/EdgA|SamsungBrowser|YaBrowser|YaApp|OPR|Firefox|MiuiBrowser|UCBrowser|HeyTap|VivoBrowser|Version\/[\d.]+ Chrome/i.test(uaNow);
// Brauzer yorlig'i (Yandex/Samsung va h.k.) orqali ochilgan — belgida brauzer nishoni bor
const badgedLaunch = () => isAndroid() && !inApp() && !(realChrome() && matchMedia('(display-mode: standalone)').matches);
let appInstalled = false;
(async () => { try { const r = await navigator.getInstalledRelatedApps?.(); appInstalled = !!r?.some((a) => a.id === 'uz.birga.app'); if (appInstalled) installBanner(); } catch {} })();
const openInApp = `intent://${location.host}/#Intent;scheme=https;package=uz.birga.app;S.browser_fallback_url=${encodeURIComponent(location.origin + APK_SELF)};end`;
const installApp14base = installApp;
installApp = async function () {
  const I = INST[LANG] || INST.en, L = APK_T[LANG] || APK_T.en;
  if (!isAndroid()) return installApp14base(); // iPhone va kompyuter — avvalgi usul
  if (inApp()) { toast(I.done, 3000); return; }
  if (installPrompt && realChrome() && !appInstalled) return installApp14base(); // Chrome: bitta bosishda haqiqiy ilova (WebAPK, belgisiz)
  const hero = `<div class="install-hero"><img src="/icons/icon-192.png" alt=""><div><b>Birga</b><br><small class="muted">${esc(t('inst_real_sub'))}</small></div></div>`;
  const viaChrome = installPrompt ? `<button class="link-btn inst-apk" id="inst-pwa">${esc(t('inst_chrome2'))}</button>`
    : !realChrome() ? `<a class="link-btn inst-apk" href="intent://${location.host}${location.pathname}#Intent;scheme=https;package=com.android.chrome;end">${esc(t('inst_chrome2'))}</a>` : '';
  modal(`<h3>${esc(t('inst_real'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>${hero}
    ${appInstalled ? `<a class="btn-primary inst-go" href="${openInApp}">${icon('download')}<span>${esc(t('inst_open_app'))}</span></a>` : `
    ${matchMedia('(display-mode: standalone)').matches || !realChrome() ? `<p class="inst-warn">${esc(t('inst_badge'))}</p>` : ''}
    <a class="btn-primary inst-go" href="${APK_SELF}" download="Birga.apk">${icon('download')}<span>${esc(t('inst_dl'))}</span></a>
    <p class="muted inst-size">${esc(L.size)}</p>
    <ol class="install-steps">${L.steps.map((x) => `<li><span>${x}</span></li>`).join('')}<li><span>${esc(t('inst_del_old'))}</span></li></ol>`}
    ${appInstalled ? '' : viaChrome}`);
  $('#inst-pwa')?.addEventListener('click', () => pwaInstall());
};
installBanner = function () {
  let bar = $('#inst-bar');
  const hideUntil = Number(store.get('birga_inst_hide')) || 0;
  const android = badgedLaunch() || (isAndroid() && !inApp() && !matchMedia('(display-mode: standalone)').matches);
  const show = S.me && Date.now() > hideUntil && (android || (isIOS() && !isStandalone()));
  if (!show) { bar?.remove(); return; }
  if (!bar) { $('#chat-list')?.insertAdjacentHTML('beforebegin', `<div class="inst-bar" id="inst-bar"></div>`); bar = $('#inst-bar'); if (!bar) return; }
  const I = INST[LANG] || INST.en;
  const txt = appInstalled ? t('inst_has_app') : isAndroid() ? t('inst_bar_real') : I.banner;
  bar.innerHTML = `<img src="/icons/icon-192.png" alt=""><span>${esc(txt)}</span>${appInstalled ? `<a class="ib-go" href="${openInApp}">${esc(t('inst_open_app').split(' ').slice(-2).join(' '))}</a>` : `<button class="ib-go">${esc(I.banner_btn)}</button>`}<button class="ib-x" aria-label="close">${icon('close')}</button>`;
  bar.querySelector('button.ib-go')?.addEventListener('click', () => installApp());
  bar.querySelector('.ib-x').onclick = () => { store.set('birga_inst_hide', String(Date.now() + 3 * 864e5)); bar.remove(); };
};
$$('[data-install]').forEach((b) => (b.onclick = () => installApp()));
setTimeout(() => { try { installBanner(); } catch {} }, 2500);

document.head.insertAdjacentHTML('beforeend', `<style>
.inst-warn { background: rgba(245,158,11,.14); color: var(--text); border-radius: 14px; padding: 10px 12px; font-size: 13.5px; line-height: 1.4; margin: 0 0 12px; }
.inst-go { display: flex; align-items: center; justify-content: center; gap: 10px; height: 54px; font-size: 17px; text-decoration: none; }
.inst-size { text-align: center; font-size: 12.5px; margin: 6px 0 4px; }
/* o'yin kartochkasi */
.game-card { display: flex; align-items: center; gap: 10px; min-width: 220px; padding: 10px; margin: 2px 0 4px; border-radius: 16px; color: #fff; background: linear-gradient(135deg, var(--g1), var(--g2)); cursor: pointer; }
.game-card .gc-e { font-size: 34px; width: 46px; height: 46px; display: grid; place-items: center; background: rgba(255,255,255,.16); border-radius: 14px; }
.game-card .gc-t { flex: 1; min-width: 0; display: flex; flex-direction: column; } .game-card small { opacity: .85; font-size: 11.5px; font-weight: 700; } .game-card b { font-size: 16px; }
.game-card .gc-st { font-size: 12px; opacity: .9; min-height: 14px; }
.game-card .gc-go { height: 36px; min-width: 36px; padding: 0 12px; border-radius: 18px; background: #fff; color: #111; font-weight: 800; font-size: 13px; }
.att-sheet { display: flex; flex-direction: column; gap: 4px; }
.att-games { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.att-games button { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; padding: 12px; border-radius: 16px; color: #fff; background: linear-gradient(135deg, var(--g1), var(--g2)); text-align: left; }
.att-games button span { font-size: 30px; } .att-games button b { font-size: 15px; }
/* o'yinlar lobbisi */
.gm-lobby { display: block; }
.gm-h { margin: 18px 2px 4px; font-size: 16px; font-weight: 800; } .gm-h:first-child { margin-top: 4px; }
.gm-hs { margin: 0 2px 10px; color: var(--muted); font-size: 13px; }
.gm-tile.big { grid-column: span 2; min-height: 130px; }
.gm-tile .gm-2p { position: absolute; right: 10px; bottom: 10px; font-size: 11.5px; font-weight: 800; background: rgba(0,0,0,.22); padding: 3px 8px; border-radius: 10px; }
.gm-room { width: 100%; display: flex; align-items: center; gap: 10px; padding: 10px; border-radius: 16px; background: var(--panel-2, rgba(127,127,127,.1)); margin-bottom: 8px; text-align: left; }
.gm-e2 { width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; font-size: 22px; flex: none; }
.gm-rt { flex: 1; min-width: 0; display: flex; flex-direction: column; } .gm-rt small { color: var(--muted); }
.gm-dot { width: 10px; height: 10px; border-radius: 50%; background: #22C55E; flex: none; } .gm-go { color: var(--blue, #1F6BFF); font-weight: 800; font-size: 13px; }
.gm-stage { position: relative; }
.gm-stage-pad { padding-bottom: calc(150px + env(safe-area-inset-bottom)); }
.gm-pad { position: absolute; left: 0; right: 0; bottom: 0; height: 150px; display: flex; align-items: center; justify-content: space-between; padding: 0 18px calc(10px + env(safe-area-inset-bottom)); pointer-events: none; }
.gm-joy { width: 120px; height: 120px; border-radius: 50%; background: rgba(255,255,255,.14); border: 2px solid rgba(255,255,255,.3); position: relative; pointer-events: auto; touch-action: none; }
.gm-joy i { position: absolute; left: 50%; top: 50%; width: 52px; height: 52px; margin: -26px; border-radius: 50%; background: rgba(255,255,255,.85); box-shadow: 0 4px 12px rgba(0,0,0,.3); }
.gm-btns { display: flex; align-items: center; gap: 12px; pointer-events: auto; }
.gm-btns button { width: 62px; height: 62px; border-radius: 50%; background: rgba(255,255,255,.2); border: 2px solid rgba(255,255,255,.4); font-size: 24px; touch-action: none; user-select: none; -webkit-user-select: none; }
.gm-btns button.big { width: 84px; height: 84px; font-size: 32px; background: rgba(239,68,68,.55); }
.gm-btns button.on { transform: scale(.92); background: rgba(255,255,255,.45); }
/* 2 kishilik o'yin oynasi */
.mp-bar { display: flex; align-items: center; justify-content: center; gap: 10px; padding: 2px 10px 6px; width: 100%; }
.mp-p { display: flex; align-items: center; gap: 6px; padding: 4px 10px 4px 4px; border-radius: 22px; background: rgba(0,0,0,.2); max-width: 42%; border: 2px solid transparent; transition: .2s; }
.mp-p.on { border-color: #FDE047; background: rgba(0,0,0,.35); box-shadow: 0 0 0 4px rgba(253,224,71,.18); }
.mp-p b { font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .mp-p .av { width: 28px; height: 28px; font-size: 12px; }
.mp-q { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; background: rgba(255,255,255,.2); font-weight: 800; }
.mp-vs { font-weight: 900; opacity: .8; font-size: 12px; }
.gm-extra:has(.mp-bar) { flex-direction: column; align-items: center; }
.mp-turn { font-weight: 800; font-size: 14px; min-height: 20px; opacity: .9; } .mp-turn.me { color: #FDE047; } .mp-turn.flash { animation: pop .3s; color: #FCA5A5; }
.mp-resign { padding: 4px 10px; border-radius: 14px; background: rgba(0,0,0,.25); font-size: 15px; }
.mp-wait { text-align: center; padding: 30px; max-width: 340px; } .mp-wait h3 { margin: 14px 0 6px; } .mp-wait p { opacity: .9; line-height: 1.45; }
.mp-spin { font-size: 64px; animation: mpb 1.4s ease-in-out infinite; } @keyframes mpb { 50% { transform: translateY(-10px) rotate(-8deg); } }
.gm-bsbar { position: absolute; left: 0; right: 0; bottom: calc(10px + env(safe-area-inset-bottom)); display: flex; justify-content: center; gap: 10px; }
.gm-bsbar:empty { display: none; }
.gm-bsbar button { height: 44px; padding: 0 18px; border-radius: 22px; font-weight: 800; color: #fff; }
.gm-ghost { background: rgba(0,0,0,.3); } .gm-solid { background: #22C55E; }
/* Birga yordamchi */
.ai-row .ai-av2, .ai-av { width: 54px; height: 54px; border-radius: 50%; object-fit: cover; background: #fff; box-shadow: 0 0 0 1px rgba(31,107,255,.15); flex: none; }
.ai-mav { width: 28px; height: 28px; border-radius: 50%; object-fit: cover; background: #fff; flex: none; align-self: flex-start; box-shadow: 0 0 0 1px rgba(31,107,255,.15); }
.ai-col { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.ai-acts { display: flex; gap: 2px; padding-left: 4px; } .ai-acts button { height: 28px; min-width: 28px; padding: 0 6px; border-radius: 14px; color: var(--muted); display: inline-flex; align-items: center; gap: 4px; font-size: 12.5px; }
.ai-acts button svg { width: 15px; height: 15px; } .ai-acts button.on { color: var(--blue, #1F6BFF); background: rgba(31,107,255,.1); } .ai-acts button:active { background: rgba(127,127,127,.15); }
.ai-src { display: flex; flex-direction: column; gap: 2px; margin-top: 8px; padding-top: 6px; border-top: 1px solid rgba(127,127,127,.2); font-size: 12.5px; } .ai-src a { color: var(--blue, #1F6BFF); text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ai-b a { color: var(--blue, #1F6BFF); }
.ai-ui { display: block; max-width: 220px; max-height: 260px; border-radius: 12px; margin-bottom: 6px; cursor: pointer; }
.ai-gen { display: block; width: min(280px, 70vw); aspect-ratio: 1; object-fit: cover; border-radius: 14px; cursor: pointer; background: rgba(127,127,127,.15); }
.ai-cap { font-size: 12.5px; color: var(--muted); margin-top: 6px; }
.ai-drawing { font-size: 14px; animation: aid 1.2s infinite; }
.ai-tools { display: flex; gap: 6px; overflow-x: auto; padding: 6px 10px 2px; scrollbar-width: none; } .ai-tools::-webkit-scrollbar { display: none; }
.ai-tools button { flex: none; height: 32px; padding: 0 12px; border-radius: 16px; font-size: 13px; font-weight: 600; background: var(--panel-2, rgba(127,127,127,.1)); white-space: nowrap; }
.ai-tools button.on { background: linear-gradient(135deg, #1F6BFF, #8A2BE2); color: #fff; }
.ai-prev { display: flex; align-items: center; gap: 10px; margin: 6px 10px 0; padding: 6px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.1)); } .ai-prev img { width: 48px; height: 48px; border-radius: 10px; object-fit: cover; } .ai-prev span { flex: 1; font-size: 13px; color: var(--muted); } .ai-prev button { width: 30px; height: 30px; display: grid; place-items: center; } .ai-prev button svg { width: 16px; height: 16px; }
.ai-ic { width: 40px; height: 44px; display: grid; place-items: center; color: var(--muted); flex: none; } .ai-ic svg { width: 22px; height: 22px; } .ai-ic.rec { color: #EF4444; animation: aid 1s infinite; }
.ai-send.off { opacity: .45; }
.ai-tag { margin-left: 6px; font-size: 10px; font-weight: 900; padding: 2px 6px; border-radius: 8px; color: #fff; background: linear-gradient(135deg, #1F6BFF, #8A2BE2); vertical-align: 2px; }
.ai-page { position: fixed; inset: 0; z-index: 35; display: flex; flex-direction: column; background: var(--bg, #fff); color: var(--text); }
.ai-head { display: flex; align-items: center; gap: 10px; padding: calc(8px + env(safe-area-inset-top)) 8px 8px; border-bottom: 1px solid var(--line, rgba(127,127,127,.15)); }
.ai-head .ai-av { width: 40px; height: 40px; } .ai-tt { flex: 1; display: flex; flex-direction: column; min-width: 0; } .ai-tt small { color: var(--muted); font-size: 12.5px; }
.ai-msgs { flex: 1; overflow-y: auto; padding: 14px 12px; display: flex; flex-direction: column; gap: 10px; }
.ai-m { display: flex; align-items: flex-end; gap: 4px; max-width: 88%; } .ai-m.me { align-self: flex-end; } .ai-m.bot { align-self: flex-start; }
.ai-b { padding: 10px 13px; border-radius: 18px; line-height: 1.45; font-size: 15px; word-break: break-word; }
.ai-m.me .ai-b { background: var(--grad, #1F6BFF); color: #fff; border-bottom-right-radius: 6px; }
.ai-m.bot .ai-b { background: var(--panel-2, rgba(127,127,127,.12)); border-bottom-left-radius: 6px; }
.ai-m.err .ai-b { background: rgba(239,68,68,.12); color: #DC2626; }
.ai-b pre { background: rgba(0,0,0,.75); color: #E5E7EB; padding: 10px; border-radius: 10px; overflow-x: auto; font-size: 13px; margin: 6px 0; white-space: pre; }
.ai-b code { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px; background: rgba(127,127,127,.18); padding: 1px 5px; border-radius: 6px; } .ai-b pre code { background: none; padding: 0; }
.ai-b .ai-h { display: block; margin: 4px 0 2px; } .ai-b .ai-li { display: block; padding-left: 4px; }
.ai-cp { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; color: var(--muted); flex: none; } .ai-cp svg { width: 15px; height: 15px; }
.ai-ex { display: flex; flex-wrap: wrap; gap: 8px; } .ai-ex button { padding: 8px 12px; border-radius: 16px; border: 1px solid var(--line, rgba(127,127,127,.25)); font-size: 13.5px; text-align: left; }
.ai-dots { display: flex; gap: 4px; padding: 14px 16px; } .ai-dots i { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); animation: aid 1s infinite; } .ai-dots i:nth-child(2) { animation-delay: .15s; } .ai-dots i:nth-child(3) { animation-delay: .3s; }
@keyframes aid { 50% { opacity: .25; transform: translateY(-3px); } }
.ai-note { text-align: center; color: var(--muted); font-size: 11.5px; margin: 6px 0 0; }
.ai-comp { display: flex; align-items: flex-end; gap: 8px; padding: 8px 10px calc(8px + env(safe-area-inset-bottom)); border-top: 1px solid var(--line, rgba(127,127,127,.15)); }
.ai-comp textarea { flex: 1; resize: none; border-radius: 20px; padding: 10px 14px; font: inherit; font-size: 15px; background: var(--panel-2, rgba(127,127,127,.1)); color: inherit; border: 0; max-height: 140px; outline: none; }
.ai-send { width: 44px; height: 44px; border-radius: 50%; background: var(--grad, #1F6BFF); color: #fff; display: grid; place-items: center; flex: none; } .ai-send svg { width: 20px; height: 20px; }
/* qadamlar */
.stories.has-steps .st { min-height: 96px; }
.st .st-n { display: block; font-size: 11px; font-weight: 800; color: #16A34A; margin-top: 1px; white-space: nowrap; }
.st-plain .st-av { display: inline-grid; padding: 3px; } .st-plain .st-av .av { width: 56px; height: 56px; }
.sw14 { margin-left: auto; width: 42px; height: 24px; border-radius: 12px; background: rgba(127,127,127,.35); position: relative; flex: none; transition: .2s; }
.sw14::after { content: ''; position: absolute; left: 3px; top: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff; transition: .2s; }
.sw14.on { background: #22C55E; } .sw14.on::after { left: 21px; }
.st-big { text-align: center; font-size: 44px; font-weight: 900; color: #16A34A; margin: 8px 0 14px; } .st-big small { display: block; font-size: 14px; color: var(--muted); font-weight: 700; }
.st-okk { background: rgba(34,197,94,.12); color: #15803D; border-radius: 14px; padding: 10px 12px; font-size: 13.5px; font-weight: 600; margin: 0 0 12px; } .st-okk small { color: var(--muted); font-weight: 500; }
.st-warn { background: rgba(245,158,11,.14); border-radius: 14px; padding: 10px 12px; font-size: 13.5px; line-height: 1.4; margin: 0 0 10px; }
.btn-ghost14 { width: 100%; height: 44px; border-radius: 14px; margin-bottom: 10px; font-weight: 700; color: var(--blue, #1F6BFF); background: rgba(31,107,255,.1); display: flex; align-items: center; justify-content: center; gap: 8px; } .btn-ghost14 svg { width: 18px; height: 18px; }
</style>`);

/* ======================= v15: taklif havolasi, kontaktlar, PIN qulf, rejalashtirilgan xabar, so'rovnoma, chat foni, chatda AI ======================= */
try {
  Object.assign(I18N.uz, {
    inv_title: 'Do‘stlarni taklif qilish', inv_sub: 'Havolangiz orqali qo‘shilgan do‘stlar avtomatik sizga yozadi', inv_count: 'Siz taklif qilganlar: {n}', inv_text: 'Men Birga messenjeridan foydalanyapman — tezkor chat, qo‘ng‘iroqlar, o‘yinlar va Birga yordamchi. Qo‘shil: ',
    inv_by: '{n} sizni Birga’ga taklif qildi 🎁', inv_none: 'Hali hech kim qo‘shilmagan — havolani do‘stlaringizga yuboring!',
    cs_title: 'Telefon kontaktlaridan topish', cs_sub: 'Kontaktlaringizdan kim Birga’da borligini ko‘ring', cs_found: 'Birga’da topildi: {n}', cs_checked: '{n} ta kontakt tekshirildi. Kontaktlar serverda saqlanmaydi.',
    cs_none: 'Tanlangan kontaktlardan hech kim hali Birga’da emas. Ularni taklif qiling!', cs_unsup: 'Bu brauzer telefon kontaktlarini ochishga ruxsat bermaydi. Android’da Birga ilovasi yoki Chrome orqali ishlaydi. Hozircha do‘stlaringizga taklif havolasini yuboring:', cs_write: 'Yozish',
    pin_title: 'Ekran qulfi (PIN kod)', pin_on: 'Yoqilgan', pin_off: 'O‘chirilgan', pin_new: 'Yangi PIN kod (4 raqam)', pin_again: 'PIN kodni qayta kiriting', pin_enter: 'PIN kodni kiriting', pin_wrong: 'PIN kod noto‘g‘ri', pin_mismatch: 'Kodlar mos kelmadi, qaytadan',
    pin_set: 'Ekran qulfi yoqildi 🔒', pin_forgot: 'PIN kodni unutdingizmi?', pin_forgot_q: 'PIN kodni tiklash uchun akkauntdan chiqib, email kodi bilan qayta kirasiz. Davom etilsinmi?', pin_wait: '{n} soniyadan keyin urinib ko‘ring',
    pin_change: 'PIN kodni o‘zgartirish', pin_disable: 'Qulfni o‘chirish', pin_when: 'Qachon qulflansin', pin_now: 'Darhol', pin_1m: '1 daqiqadan keyin', pin_5m: '5 daqiqadan keyin', pin_1h: '1 soatdan keyin',
    pin_bio: 'Barmoq izi / yuz bilan ochish', pin_bio_on: 'Barmoq izi yoqildi', pin_bio_fail: 'Barmoq izini ulab bo‘lmadi', pin_cur: 'Joriy PIN kodni kiriting', pin_hint: 'Birga har ochilganda PIN kod so‘raladi — telefoningizni olgan begona odam chatlaringizni ko‘ra olmaydi.',
    sc_title: 'Keyinroq yuborish', sc_1h: '1 soatdan keyin', sc_tonight: 'Bugun 20:00 da', sc_morning: 'Ertaga 09:00 da', sc_custom: 'Sana va vaqtni tanlash', sc_ok: 'Rejalashtirish', sc_done: '🕒 Xabar rejalashtirildi: {t}',
    sc_bar: '🕒 Rejalashtirilgan xabarlar: {n}', sc_list: 'Rejalashtirilgan xabarlar', sc_send_now: 'Hozir yuborish', sc_del: 'O‘chirish', sc_empty_text: 'Avval xabar matnini yozing', sc_bad_time: 'Kelajakdagi vaqtni tanlang', sc_hint: 'Yuborish tugmasini bosib turing — xabarni keyinroq yuborish uchun',
    poll: 'So‘rovnoma', poll_new: 'Yangi so‘rovnoma', poll_q: 'Savol', poll_opt: 'Variant {n}', poll_add: '+ Variant qo‘shish', poll_multi: 'Bir nechta javob tanlash mumkin', poll_quiz: 'Viktorina (to‘g‘ri javob bor)', poll_quiz_pick: 'To‘g‘ri javobni belgilang',
    poll_send: 'Yuborish', poll_votes: '{n} ovoz', poll_vote: 'Ovoz berish', poll_retract: 'Ovozni bekor qilish', poll_open: 'Ochiq so‘rovnoma', poll_quiz_l: 'Viktorina', poll_need: 'Savol va kamida 2 ta variant kiriting', poll_right: 'To‘g‘ri! 🎉', poll_wrong: 'Noto‘g‘ri 😔',
    bg_title: 'Chat foni', bg_all: 'Barcha chatlar uchun', bg_this: 'Faqat shu chat uchun', bg_upload: 'O‘z rasmingizni qo‘yish', bg_default: 'Standart', bg_saved: 'Fon o‘zgartirildi', bg_reset: 'Umumiy fonga qaytarish',
    ai_chat: 'Birga yordamchi’dan so‘rash', ai_chat_sub: 'Ikkalangizga ham javob beradi — “@ai savol”', ai_thinking: 'Birga yordamchi javob yozmoqda…', att_sched: 'Keyinroq yuborish', att_sched_sub: 'Belgilangan vaqtda o‘zi yuboriladi', att_poll_sub: 'Ovoz berish, savol-javob, viktorina' });
  Object.assign(I18N.ru, {
    inv_title: 'Пригласить друзей', inv_sub: 'Друзья, пришедшие по вашей ссылке, сразу вам напишут', inv_count: 'Вы пригласили: {n}', inv_text: 'Я пользуюсь мессенджером Birga — быстрый чат, звонки, игры и Birga yordamchi. Присоединяйся: ',
    inv_by: '{n} приглашает вас в Birga 🎁', inv_none: 'Пока никто не присоединился — отправьте ссылку друзьям!',
    cs_title: 'Найти из контактов телефона', cs_sub: 'Узнайте, кто из ваших контактов уже в Birga', cs_found: 'Найдено в Birga: {n}', cs_checked: 'Проверено контактов: {n}. Контакты не сохраняются на сервере.',
    cs_none: 'Из выбранных контактов пока никого нет в Birga. Пригласите их!', cs_unsup: 'Этот браузер не даёт доступ к контактам телефона. Работает на Android в приложении Birga или Chrome. Пока отправьте друзьям ссылку-приглашение:', cs_write: 'Написать',
    pin_title: 'Блокировка экрана (PIN)', pin_on: 'Включена', pin_off: 'Выключена', pin_new: 'Новый PIN-код (4 цифры)', pin_again: 'Повторите PIN-код', pin_enter: 'Введите PIN-код', pin_wrong: 'Неверный PIN-код', pin_mismatch: 'Коды не совпали, ещё раз',
    pin_set: 'Блокировка включена 🔒', pin_forgot: 'Забыли PIN-код?', pin_forgot_q: 'Чтобы сбросить PIN, вы выйдете из аккаунта и войдёте снова по коду из email. Продолжить?', pin_wait: 'Попробуйте через {n} сек',
    pin_change: 'Изменить PIN-код', pin_disable: 'Выключить блокировку', pin_when: 'Когда блокировать', pin_now: 'Сразу', pin_1m: 'Через 1 минуту', pin_5m: 'Через 5 минут', pin_1h: 'Через 1 час',
    pin_bio: 'Открывать отпечатком / лицом', pin_bio_on: 'Отпечаток подключён', pin_bio_fail: 'Не удалось подключить отпечаток', pin_cur: 'Введите текущий PIN-код', pin_hint: 'При каждом открытии Birga спросит PIN — посторонний с вашим телефоном не увидит переписку.',
    sc_title: 'Отправить позже', sc_1h: 'Через 1 час', sc_tonight: 'Сегодня в 20:00', sc_morning: 'Завтра в 09:00', sc_custom: 'Выбрать дату и время', sc_ok: 'Запланировать', sc_done: '🕒 Сообщение запланировано: {t}',
    sc_bar: '🕒 Запланировано сообщений: {n}', sc_list: 'Запланированные сообщения', sc_send_now: 'Отправить сейчас', sc_del: 'Удалить', sc_empty_text: 'Сначала напишите текст', sc_bad_time: 'Выберите время в будущем', sc_hint: 'Удерживайте кнопку отправки, чтобы отправить позже',
    poll: 'Опрос', poll_new: 'Новый опрос', poll_q: 'Вопрос', poll_opt: 'Вариант {n}', poll_add: '+ Добавить вариант', poll_multi: 'Можно выбрать несколько', poll_quiz: 'Викторина (есть правильный ответ)', poll_quiz_pick: 'Отметьте правильный ответ',
    poll_send: 'Отправить', poll_votes: '{n} голосов', poll_vote: 'Голосовать', poll_retract: 'Отменить голос', poll_open: 'Открытый опрос', poll_quiz_l: 'Викторина', poll_need: 'Введите вопрос и минимум 2 варианта', poll_right: 'Верно! 🎉', poll_wrong: 'Неверно 😔',
    bg_title: 'Фон чата', bg_all: 'Для всех чатов', bg_this: 'Только для этого чата', bg_upload: 'Свой фон из фото', bg_default: 'Стандартный', bg_saved: 'Фон изменён', bg_reset: 'Вернуть общий фон',
    ai_chat: 'Спросить Birga yordamchi', ai_chat_sub: 'Ответит вам обоим — «@ai вопрос»', ai_thinking: 'Birga yordamchi пишет ответ…', att_sched: 'Отправить позже', att_sched_sub: 'Отправится в выбранное время', att_poll_sub: 'Голосование, вопрос-ответ, викторина' });
  Object.assign(I18N.en, {
    inv_title: 'Invite friends', inv_sub: 'Friends who join with your link message you automatically', inv_count: 'You invited: {n}', inv_text: 'I use the Birga messenger — fast chat, calls, games and Birga yordamchi. Join me: ',
    inv_by: '{n} invites you to Birga 🎁', inv_none: 'Nobody has joined yet — send the link to your friends!',
    cs_title: 'Find from phone contacts', cs_sub: 'See which of your contacts are on Birga', cs_found: 'Found on Birga: {n}', cs_checked: '{n} contacts checked. Contacts are not stored on the server.',
    cs_none: 'None of the selected contacts are on Birga yet. Invite them!', cs_unsup: 'This browser cannot open phone contacts. It works on Android in the Birga app or Chrome. For now, send friends your invite link:', cs_write: 'Message',
    pin_title: 'Screen lock (PIN)', pin_on: 'On', pin_off: 'Off', pin_new: 'New PIN (4 digits)', pin_again: 'Enter the PIN again', pin_enter: 'Enter PIN', pin_wrong: 'Wrong PIN', pin_mismatch: 'PINs didn’t match, try again',
    pin_set: 'Screen lock is on 🔒', pin_forgot: 'Forgot PIN?', pin_forgot_q: 'To reset the PIN you will log out and sign in again with an email code. Continue?', pin_wait: 'Try again in {n} s',
    pin_change: 'Change PIN', pin_disable: 'Turn off lock', pin_when: 'Lock after', pin_now: 'Immediately', pin_1m: '1 minute', pin_5m: '5 minutes', pin_1h: '1 hour',
    pin_bio: 'Unlock with fingerprint / face', pin_bio_on: 'Fingerprint enabled', pin_bio_fail: 'Could not enable fingerprint', pin_cur: 'Enter your current PIN', pin_hint: 'Birga will ask for the PIN every time it opens — a stranger with your phone can’t read your chats.',
    sc_title: 'Send later', sc_1h: 'In 1 hour', sc_tonight: 'Today at 20:00', sc_morning: 'Tomorrow at 09:00', sc_custom: 'Pick date and time', sc_ok: 'Schedule', sc_done: '🕒 Message scheduled: {t}',
    sc_bar: '🕒 Scheduled messages: {n}', sc_list: 'Scheduled messages', sc_send_now: 'Send now', sc_del: 'Delete', sc_empty_text: 'Type a message first', sc_bad_time: 'Pick a time in the future', sc_hint: 'Press and hold the send button to send later',
    poll: 'Poll', poll_new: 'New poll', poll_q: 'Question', poll_opt: 'Option {n}', poll_add: '+ Add option', poll_multi: 'Allow multiple answers', poll_quiz: 'Quiz (has a correct answer)', poll_quiz_pick: 'Mark the correct answer',
    poll_send: 'Send', poll_votes: '{n} votes', poll_vote: 'Vote', poll_retract: 'Retract vote', poll_open: 'Poll', poll_quiz_l: 'Quiz', poll_need: 'Enter a question and at least 2 options', poll_right: 'Correct! 🎉', poll_wrong: 'Wrong 😔',
    bg_title: 'Chat background', bg_all: 'For all chats', bg_this: 'Only this chat', bg_upload: 'Use my photo', bg_default: 'Default', bg_saved: 'Background changed', bg_reset: 'Use the common background',
    ai_chat: 'Ask Birga yordamchi', ai_chat_sub: 'Answers both of you — “@ai question”', ai_thinking: 'Birga yordamchi is typing…', att_sched: 'Send later', att_sched_sub: 'Sent automatically at the chosen time', att_poll_sub: 'Voting, Q&A, quiz' });
} catch {}
const tf = (k, o = {}) => Object.entries(o).reduce((s, [a, b]) => s.replaceAll('{' + a + '}', b), t(k));
const emitAck = (ev, p) => new Promise((res, rej) => { if (!S.socket) return rej(new Error(t('net_err'))); S.socket.timeout(15000).emit(ev, p, (err, r) => (err ? rej(new Error(t('net_err'))) : r?.error ? rej(Object.assign(new Error(r.error), { code: r.error })) : res(r))); });

/* ---------- 1) Do'stlarni taklif qilish ---------- */
{
  const ref = new URLSearchParams(location.search).get('ref');
  if (ref && /^[a-z0-9]{6,12}$/i.test(ref)) {
    store.set('birga_ref', ref.toLowerCase());
    if (!S.token) fetch('/api/invite/' + encodeURIComponent(ref)).then((r) => (r.ok ? r.json() : null)).then((u) => {
      if (!u?.name) return;
      $('#step-email')?.insertAdjacentHTML('afterbegin', `<div class="ref-card">${avatar({ id: 1, name: u.name, avatar: u.avatar, online: false }, 'sm')}<span>${esc(tf('inv_by', { n: u.name }))}</span></div>`);
    }).catch(() => {});
  }
}
const Invite = {
  async open() {
    modal(`<h3>🎁 ${esc(t('inv_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('inv_sub'))}</p><div id="inv-body"><p class="empty-note">…</p></div>`);
    let r; try { r = await api('/api/invite'); } catch (e) { $('#inv-body').innerHTML = `<p class="empty-note">${esc(e.message)}</p>`; return; }
    const msg = t('inv_text') + r.link;
    $('#inv-body').innerHTML = `<div class="link-box" id="inv-link">${esc(r.link)}</div>
      <div class="inv-btns"><button class="btn-primary" id="inv-share">${icon('share')} ${esc(t('share'))}</button><button class="btn-ghost14" id="inv-copy">${icon('copy')} ${esc(t('copy'))}</button></div>
      <div class="inv-apps"><a target="_blank" rel="noopener" href="https://t.me/share/url?url=${encodeURIComponent(r.link)}&text=${encodeURIComponent(t('inv_text'))}">Telegram</a><a target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(msg)}">WhatsApp</a><a href="sms:?body=${encodeURIComponent(msg)}">SMS</a></div>
      <h4 class="inv-h">${esc(tf('inv_count', { n: r.count }))}</h4>
      <div class="inv-list">${r.list.length ? r.list.map((u) => `<button data-uid="${u.id}">${avatar({ ...u, online: false }, 'sm')}<b>${esc(u.name)}</b></button>`).join('') : `<p class="empty-note">${esc(t('inv_none'))}</p>`}</div>`;
    $('#inv-copy').onclick = async () => { try { await navigator.clipboard.writeText(r.link); toast(t('link_copied')); } catch { getSelection().selectAllChildren($('#inv-link')); } };
    $('#inv-share').onclick = async () => { try { if (navigator.share) return await navigator.share({ title: 'Birga', text: t('inv_text'), url: r.link }); } catch { return; } try { await navigator.clipboard.writeText(msg); toast(t('link_copied')); } catch {} };
    $('#inv-body .inv-list').onclick = async (e) => { const b = e.target.closest('[data-uid]'); if (!b) return; closeModal(); const c = await api('/api/chats', { body: { userId: +b.dataset.uid } }); upsertChat(c); setTab('chats'); openChat(c.id); };
  },
};
{
  // ro'yxatdan o'tishda taklif kodi yuboriladi
  const baseApi = api;
  api = function (path, opts = {}) {
    if (path === '/api/profile' && opts.body && !(opts.body instanceof FormData) && !S.me?.name && store.get('birga_ref')) { opts = { ...opts, body: { ...opts.body, ref: store.get('birga_ref') } }; return baseApi(path, opts).then((r) => { store.del('birga_ref'); return r; }); }
    return baseApi(path, opts);
  };
}
$('#btn-invite').onclick = () => Invite.open();

/* ---------- 2) Kontaktlarni sinxronlash ---------- */
const ContactSync = {
  supported: () => 'contacts' in navigator && 'ContactsManager' in window,
  async run() {
    if (!this.supported()) {
      modal(`<h3>📇 ${esc(t('cs_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('cs_unsup'))}</p><button class="btn-primary" id="cs-inv">🎁 ${esc(t('inv_title'))}</button>`);
      $('#cs-inv').onclick = () => Invite.open(); return;
    }
    let picked;
    try { picked = await navigator.contacts.select(['name', 'tel', 'email'], { multiple: true }); } catch { return; }
    if (!picked?.length) return;
    const phones = picked.flatMap((c) => c.tel || []), emails = picked.flatMap((c) => c.email || []);
    let r; try { r = await api('/api/contacts/match', { body: { phones, emails } }); } catch (e) { toast(e.message); return; }
    r.users.forEach((u) => S.users.set(u.id, { ...(S.users.get(u.id) || {}), ...u }));
    modal(`<h3>📇 ${esc(tf('cs_found', { n: r.users.length }))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="cs-list">${r.users.map((u) => `<div class="cs-row">${avatar({ ...u, online: false }, 'sm')}<span><b>${esc(u.name)}</b>${u.username ? `<small>@${esc(u.username)}</small>` : ''}</span><button data-uid="${u.id}">${esc(t('cs_write'))}</button></div>`).join('') || `<p class="empty-note">${esc(t('cs_none'))}</p>`}</div>
      <p class="muted cs-note">${esc(tf('cs_checked', { n: r.checked }))}</p><button class="btn-ghost14" id="cs-inv">🎁 ${esc(t('inv_title'))}</button>`);
    $('#cs-inv').onclick = () => Invite.open();
    $('#modal-card .cs-list').onclick = async (e) => { const b = e.target.closest('[data-uid]'); if (!b) return; closeModal(); const c = await api('/api/chats', { body: { userId: +b.dataset.uid } }); upsertChat(c); setTab('chats'); renderChatList(); openChat(c.id); };
  },
};
$('#btn-invite')?.insertAdjacentHTML('afterend', `<button class="row-btn" id="btn-csync"><span class="ri c3">📇</span><span><span data-t15="cs_title"></span><small data-t15="cs_sub"></small></span></button>`);
$('#btn-csync')?.addEventListener('click', () => ContactSync.run());
{
  const baseCM = createMenu;
  createMenu = function () {
    baseCM();
    $('.menu-list')?.insertAdjacentHTML('beforeend', `<button class="row-btn" data-cm15="sync"><span class="ri c3">📇</span><span>${esc(t('cs_title'))}<small>${esc(t('cs_sub'))}</small></span></button>
      <button class="row-btn" data-cm15="invite"><span class="ri c1">🎁</span><span>${esc(t('inv_title'))}<small>${esc(t('inv_sub'))}</small></span></button>`);
    $('#modal-card').addEventListener('click', (e) => { const b = e.target.closest('[data-cm15]'); if (!b) return; e.stopPropagation(); const k = b.dataset.cm15; closeModal(); setTimeout(() => (k === 'sync' ? ContactSync.run() : Invite.open()), 50); }, true);
  };
}

/* ---------- 3) Ekran qulfi (PIN kod) ---------- */
const Lock = {
  cfg() { try { return JSON.parse(store.get('birga_pin') || 'null'); } catch { return null; } },
  saveCfg(c) { if (c) store.set('birga_pin', JSON.stringify(c)); else store.del('birga_pin'); },
  async hash(pin, salt) { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(salt + ':' + pin)); return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join(''); },
  locked: false, hiddenAt: 0,
  show() {
    const c = this.cfg(); if (!c || this.locked) return;
    this.locked = true;
    let el = $('#pin-lock');
    if (!el) { document.body.insertAdjacentHTML('beforeend', `<div class="pin-lock" id="pin-lock"></div>`); el = $('#pin-lock'); }
    el.innerHTML = `<div class="pl-top"><img src="${typeof AI_LOGO !== 'undefined' ? AI_LOGO : '/icons/icon-192.png'}" alt=""><b>Birga</b><p id="pl-msg">${esc(t('pin_enter'))}</p><div class="pl-dots" id="pl-dots">${'<i></i>'.repeat(4)}</div></div>
      <div class="pl-pad">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<button data-n="${n}">${n}</button>`).join('')}<button data-bio="1" class="${c.bio ? '' : 'inv'}">${c.bio ? '👆' : ''}</button><button data-n="0">0</button><button data-del="1">⌫</button></div>
      <button class="pl-forgot" id="pl-forgot">${esc(t('pin_forgot'))}</button>`;
    el.classList.remove('hidden'); document.documentElement.classList.add('pin-on');
    let v = '';
    const dots = () => $$('#pl-dots i').forEach((d, i) => d.classList.toggle('on', i < v.length));
    const tryPin = async () => {
      const wait = Number(store.get('birga_pin_wait')) || 0;
      if (Date.now() < wait) { $('#pl-msg').textContent = tf('pin_wait', { n: Math.ceil((wait - Date.now()) / 1000) }); v = ''; dots(); return; }
      if ((await this.hash(v, c.s)) === c.h) { store.del('birga_pin_fails'); this.unlock(); return; }
      const f = (Number(store.get('birga_pin_fails')) || 0) + 1; store.set('birga_pin_fails', String(f));
      if (f % 5 === 0) store.set('birga_pin_wait', String(Date.now() + 30e3 * (f / 5)));
      navigator.vibrate?.(200); $('#pl-dots').classList.add('shake'); setTimeout(() => $('#pl-dots')?.classList.remove('shake'), 400);
      $('#pl-msg').textContent = t('pin_wrong'); v = ''; dots();
    };
    el.onclick = (e) => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.n && v.length < 4) { v += b.dataset.n; dots(); if (v.length === 4) setTimeout(tryPin, 80); }
      else if (b.dataset.del) { v = v.slice(0, -1); dots(); }
      else if (b.dataset.bio && c.bio) this.bio();
      else if (b.id === 'pl-forgot' && confirm(t('pin_forgot_q'))) { this.saveCfg(null); this.unlock(); logout(true); }
    };
    this.keys = (e) => { if (!this.locked) return; if (/^\d$/.test(e.key)) el.querySelector(`[data-n="${e.key}"]`)?.click(); if (e.key === 'Backspace') el.querySelector('[data-del]')?.click(); };
    addEventListener('keydown', this.keys);
    if (c.bio) setTimeout(() => this.bio(), 300);
  },
  unlock() { this.locked = false; $('#pin-lock')?.classList.add('hidden'); document.documentElement.classList.remove('pin-on'); removeEventListener('keydown', this.keys); },
  b64: (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))), unb64: (s) => Uint8Array.from(atob(s), (ch) => ch.charCodeAt(0)),
  async bio() {
    const c = this.cfg(); if (!c?.bio) return;
    try { await navigator.credentials.get({ publicKey: { challenge: crypto.getRandomValues(new Uint8Array(32)), allowCredentials: [{ type: 'public-key', id: this.unb64(c.bio) }], userVerification: 'required', timeout: 60000 } }); this.unlock(); } catch {}
  },
  async bioAvailable() { try { return !!(window.PublicKeyCredential && (await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable())); } catch { return false; } },
  async enableBio() {
    try {
      const cred = await navigator.credentials.create({ publicKey: { challenge: crypto.getRandomValues(new Uint8Array(32)), rp: { name: 'Birga', id: location.hostname },
        user: { id: crypto.getRandomValues(new Uint8Array(16)), name: S.me?.username || 'birga', displayName: S.me?.name || 'Birga' },
        pubKeyCredParams: [{ type: 'public-key', alg: -7 }, { type: 'public-key', alg: -257 }], authenticatorSelection: { authenticatorAttachment: 'platform', userVerification: 'required', residentKey: 'discouraged' }, timeout: 60000 } });
      const c = this.cfg(); c.bio = this.b64(cred.rawId); this.saveCfg(c); toast(t('pin_bio_on')); return true;
    } catch { toast(t('pin_bio_fail')); return false; }
  },
  // PIN kiritish oynasi (sozlash uchun)
  ask(title) {
    return new Promise((res) => {
      modal(`<h3>🔒 ${esc(title)} <button class="icon-btn" data-close>${icon('close')}</button></h3><input class="pin-in" id="pin-in" type="password" inputmode="numeric" maxlength="4" pattern="[0-9]*" autocomplete="off"><p class="pin-err" id="pin-err"></p>`);
      const inp = $('#pin-in'); setTimeout(() => inp.focus(), 60); let done = false;
      inp.oninput = () => { inp.value = inp.value.replace(/\D/g, '').slice(0, 4); if (inp.value.length === 4 && !done) { done = true; const v = inp.value; closeModal(); res(v); } };
      const mo = new MutationObserver(() => { if ($('#modal').classList.contains('hidden') && !done) { done = true; mo.disconnect(); res(null); } }); mo.observe($('#modal'), { attributes: true, attributeFilter: ['class'] });
    });
  },
  async setup() {
    const a = await this.ask(t('pin_new')); if (!a) return;
    await new Promise((r) => setTimeout(r, 250));
    const b = await this.ask(t('pin_again')); if (!b) return;
    if (a !== b) { toast(t('pin_mismatch'), 2500); return this.setup(); }
    const s = [...crypto.getRandomValues(new Uint8Array(12))].map((x) => x.toString(16).padStart(2, '0')).join('');
    this.saveCfg({ h: await this.hash(a, s), s, d: 0, bio: null }); toast(t('pin_set')); paint15();
    if (await this.bioAvailable()) setTimeout(() => this.settings(), 400);
  },
  async verify() { const c = this.cfg(); const p = await this.ask(t('pin_cur')); if (!p) return false; if ((await this.hash(p, c.s)) !== c.h) { toast(t('pin_wrong')); return false; } return true; },
  async settings() {
    const c = this.cfg(); if (!c) return this.setup();
    const bioOk = await this.bioAvailable();
    modal(`<h3>🔒 ${esc(t('pin_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('pin_hint'))}</p>
      <h4 class="inv-h">${esc(t('pin_when'))}</h4><div class="pin-when">${[[0, 'pin_now'], [60e3, 'pin_1m'], [300e3, 'pin_5m'], [3600e3, 'pin_1h']].map(([d, k]) => `<button data-d="${d}" class="${(c.d || 0) === d ? 'on' : ''}">${esc(t(k))}</button>`).join('')}</div>
      ${bioOk ? `<button class="row-btn" id="pin-bio"><span class="ri c3">👆</span><span>${esc(t('pin_bio'))}</span><i class="sw14${c.bio ? ' on' : ''}"></i></button>` : ''}
      <button class="row-btn" id="pin-ch"><span class="ri c2">🔑</span><span>${esc(t('pin_change'))}</span></button>
      <button class="row-btn danger" id="pin-off"><span class="ri c7">🔓</span><span>${esc(t('pin_disable'))}</span></button>`);
    $('#modal-card .pin-when').onclick = (e) => { const b = e.target.closest('[data-d]'); if (!b) return; c.d = +b.dataset.d; this.saveCfg(c); $$('#modal-card .pin-when button').forEach((x) => x.classList.toggle('on', x === b)); };
    $('#pin-bio')?.addEventListener('click', async () => { if (c.bio) { c.bio = null; this.saveCfg(c); $('#pin-bio .sw14').classList.remove('on'); } else if (await this.enableBio()) $('#pin-bio .sw14')?.classList.add('on'); });
    $('#pin-ch').onclick = async () => { closeModal(); await new Promise((r) => setTimeout(r, 200)); if (await this.verify()) { await new Promise((r) => setTimeout(r, 250)); this.setup(); } };
    $('#pin-off').onclick = async () => { closeModal(); await new Promise((r) => setTimeout(r, 200)); if (await this.verify()) { this.saveCfg(null); paint15(); toast(t('pin_off')); } };
  },
};
if (Lock.cfg() && store.get('birga_token')) Lock.show(); // ilova ochilishi bilan — hech narsa ko'rinmasidan oldin
document.addEventListener('visibilitychange', () => {
  const c = Lock.cfg(); if (!c || !S.me) return;
  if (document.hidden) { Lock.hiddenAt = Date.now(); if (!c.d) Lock.show(); } // "darhol" — yaqinda ochilganlar ro'yxatida ham ko'rinmaydi
  else if (!Lock.locked && Lock.hiddenAt && Date.now() - Lock.hiddenAt >= (c.d || 0)) Lock.show();
});
{
  const baseLogout = logout;
  logout = async function (silent) { if (!silent && !confirm(t('confirm_logout'))) return; Lock.saveCfg(null); store.del('birga_pin_fails'); store.del('birga_pin_wait'); return baseLogout(true); };
}

/* ---------- 4) Rejalashtirilgan xabarlar ---------- */
const Sched = {
  count: 0,
  pad: (n) => String(n).padStart(2, '0'),
  local: (d) => `${d.getFullYear()}-${Sched.pad(d.getMonth() + 1)}-${Sched.pad(d.getDate())}T${Sched.pad(d.getHours())}:${Sched.pad(d.getMinutes())}`,
  fmt(at) { const d = new Date(at), n = new Date(); const same = d.toDateString() === n.toDateString(); return (same ? '' : d.toLocaleDateString(locTag(), { day: 'numeric', month: 'short' }) + ', ') + Sched.pad(d.getHours()) + ':' + Sched.pad(d.getMinutes()); },
  open(text) {
    text = (text ?? textEl.value).trim();
    if (!text) { toast(t('sc_empty_text')); return; }
    const n = new Date(); const opts = [[Date.now() + 3600e3, 'sc_1h']];
    const tn = new Date(n); tn.setHours(20, 0, 0, 0); if (tn > n) opts.push([+tn, 'sc_tonight']);
    const tm = new Date(n); tm.setDate(tm.getDate() + 1); tm.setHours(9, 0, 0, 0); opts.push([+tm, 'sc_morning']);
    modal(`<h3>🕒 ${esc(t('sc_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="sc-prev">${esc(text.slice(0, 200))}</div>
      <div class="sc-opts">${opts.map(([at, k]) => `<button data-at="${at}"><b>${esc(t(k))}</b><small>${esc(Sched.fmt(at))}</small></button>`).join('')}</div>
      <label class="sc-custom"><span>${esc(t('sc_custom'))}</span><input type="datetime-local" id="sc-dt" min="${Sched.local(new Date(Date.now() + 60e3))}" value="${Sched.local(new Date(Date.now() + 2 * 3600e3))}"></label>
      <button class="btn-primary" id="sc-go">${esc(t('sc_ok'))}</button>`);
    const go = async (at) => {
      if (!(at > Date.now() + 20e3)) { toast(t('sc_bad_time')); return; }
      try { await emitAck('msg:schedule', { chatId: S.current, text, at, replyTo: S.replyTo?.id }); closeModal(); if (textEl.value.trim() === text) { textEl.value = ''; textEl.dispatchEvent(new Event('input')); } if (S.replyTo) $('#reply-cancel').click(); toast(tf('sc_done', { t: Sched.fmt(at) }), 3000); this.refresh(); }
      catch (e) { toast(e.code === 'bad_time' ? t('sc_bad_time') : e.message); }
    };
    $('#modal-card .sc-opts').onclick = (e) => { const b = e.target.closest('[data-at]'); if (b) go(+b.dataset.at); };
    $('#sc-go').onclick = () => go(new Date($('#sc-dt').value).getTime());
  },
  async refresh() {
    const cid = S.current; if (!cid) return;
    try { const r = await emitAck('msg:schedlist', { chatId: cid }); if (cid !== S.current) return; this.list = r.list; this.count = r.list.length; } catch { this.count = 0; this.list = []; }
    let bar = $('#sched-bar');
    if (!bar) { $('#composer')?.insertAdjacentHTML('beforebegin', `<button class="sched-bar hidden" id="sched-bar"></button>`); bar = $('#sched-bar'); bar.onclick = () => this.manage(); }
    bar.textContent = tf('sc_bar', { n: this.count }); bar.classList.toggle('hidden', !this.count || $('#composer').classList.contains('hidden'));
  },
  manage() {
    modal(`<h3>🕒 ${esc(t('sc_list'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="sc-list">${(this.list || []).map((m) => `<div class="sc-item"><small>${esc(Sched.fmt(m.at))}</small><p>${esc(m.text)}</p><div><button data-now="${m.id}">${esc(t('sc_send_now'))}</button><button data-del="${m.id}" class="danger">${esc(t('sc_del'))}</button></div></div>`).join('')}</div>`);
    $('#modal-card .sc-list').onclick = async (e) => { const b = e.target.closest('[data-now],[data-del]'); if (!b) return; b.disabled = true; try { await emitAck('msg:unschedule', { id: +(b.dataset.now || b.dataset.del), sendNow: !!b.dataset.now }); b.closest('.sc-item').remove(); await this.refresh(); if (!this.count) closeModal(); } catch (er) { toast(er.message); } };
  },
};
{
  // yuborish tugmasini bosib turish — keyinroq yuborish
  let lp = null, fired = false;
  const start = () => { fired = false; if (actionBtn.dataset.mode !== 'send') return; lp = setTimeout(() => { fired = true; navigator.vibrate?.(20); Sched.open(); }, 550); };
  const end = () => clearTimeout(lp);
  actionBtn.addEventListener('pointerdown', start); ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => actionBtn.addEventListener(ev, end));
  actionBtn.addEventListener('click', (e) => { if (fired) { e.stopImmediatePropagation(); e.preventDefault(); fired = false; } }, true);
  actionBtn.addEventListener('contextmenu', (e) => { if (actionBtn.dataset.mode === 'send') { e.preventDefault(); Sched.open(); } });
}

/* ---------- 5) So'rovnoma ---------- */
const Polls = {
  st: new Map(), q: new Set(), tm: null, sel: new Map(),
  want(id) { if (!id || this.st.has(id)) return; this.q.add(id); clearTimeout(this.tm); this.tm = setTimeout(() => this.flush(), 80); },
  async flush() { const ids = [...this.q]; this.q.clear(); if (!ids.length) return; try { const r = await emitAck('poll:peek', { ids }); Object.entries(r || {}).forEach(([k, v]) => { this.st.set(+k, v); this.paint(+k); }); } catch {} },
  paint(id) { const m = (S.msgs.get(S.current) || []).find((x) => x.id === id); const el = document.querySelector(`.poll[data-poll="${id}"]`); if (m && el) el.outerHTML = this.inner(m); },
  inner(m) {
    const p = m.meta?.poll || {}; const st = this.st.get(m.id); const mine = st?.mine || []; const voted = mine.length > 0;
    const total = st?.voters || 0; const sum = (st?.counts || []).reduce((a, b) => a + b, 0) || 1; const quiz = p.quiz !== undefined;
    const show = voted || m.sender_id === S.me.id && total > 0; const sel = this.sel.get(m.id) || new Set();
    const rows = (p.opts || []).map((o, i) => {
      const n = st?.counts?.[i] || 0, pc = Math.round((n / sum) * 100);
      const cls = [voted && mine.includes(i) ? 'mine' : '', quiz && voted && i === p.quiz ? 'right' : '', quiz && voted && mine.includes(i) && i !== p.quiz ? 'wrong' : '', sel.has(i) ? 'sel' : ''].join(' ');
      return `<button class="po ${cls}" data-popt="${i}" data-pid="${m.id}"${voted && (quiz || !p.multi) ? ' data-done="1"' : ''}>${show ? `<i style="width:${pc}%"></i>` : ''}<span class="po-c">${p.multi && !voted ? (sel.has(i) ? '☑' : '☐') : voted && mine.includes(i) ? '✓' : quiz && voted && i === p.quiz ? '✓' : '○'}</span><span class="po-t">${esc(o)}</span>${show ? `<b>${pc}%</b>` : ''}</button>`;
    }).join('');
    const foot = `<div class="po-foot"><small>${esc(quiz ? t('poll_quiz_l') : t('poll_open'))} · ${esc(tf('poll_votes', { n: total }))}</small>${p.multi && !voted ? `<button data-pvote="${m.id}"${sel.size ? '' : ' disabled'}>${esc(t('poll_vote'))}</button>` : ''}${voted && !quiz ? `<button data-pretract="${m.id}">${esc(t('poll_retract'))}</button>` : ''}</div>`;
    const res = quiz && voted ? `<div class="po-res ${mine.includes(p.quiz) ? 'ok' : 'no'}">${esc(t(mine.includes(p.quiz) ? 'poll_right' : 'poll_wrong'))}${p.expl ? ' — ' + esc(p.expl) : ''}</div>` : '';
    return `<div class="poll" data-poll="${m.id}"><div class="po-q">📊 ${esc(p.q || m.text)}</div>${rows}${res}${foot}</div>`;
  },
  html(m, attrs, reply, metaHtml) { if (m.id) this.want(m.id); return `<div ${attrs}><div class="bubble poll-b">${reply}${this.inner(m)}${metaHtml}</div></div>`; },
  async vote(id, opts) {
    try { const r = await emitAck('poll:vote', { id, opts }); this.st.set(id, { counts: r.counts, voters: r.voters, mine: r.mine }); this.sel.delete(id); this.paint(id); navigator.vibrate?.(15); }
    catch (e) { toast(e.code === 'already' ? '✓' : e.message); }
  },
  create(chatId = S.current) {
    modal(`<h3>📊 ${esc(t('poll_new'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <input class="pl-in" id="pq" maxlength="300" placeholder="${esc(t('poll_q'))}"><div id="popts"></div><button class="link-btn" id="padd">${esc(t('poll_add'))}</button>
      <label class="pl-tg"><input type="checkbox" id="pmulti"> ${esc(t('poll_multi'))}</label><label class="pl-tg"><input type="checkbox" id="pquiz"> ${esc(t('poll_quiz'))}</label><p class="muted hidden" id="pqhint">${esc(t('poll_quiz_pick'))}</p>
      <p class="pin-err" id="perr"></p><button class="btn-primary" id="psend">${esc(t('poll_send'))}</button>`);
    let right = 0;
    const add = () => { const n = $$('#popts .pl-opt').length; if (n >= 10) return; $('#popts').insertAdjacentHTML('beforeend', `<div class="pl-opt"><input type="radio" name="pright" value="${n}"${n === right ? ' checked' : ''}><input class="pl-in" maxlength="100" placeholder="${esc(tf('poll_opt', { n: n + 1 }))}"></div>`); };
    add(); add();
    $('#padd').onclick = add;
    $('#popts').addEventListener('input', (e) => { const all = $$('#popts .pl-opt .pl-in'); if (e.target === all[all.length - 1] && e.target.value && all.length < 10) add(); });
    $('#popts').onchange = (e) => { if (e.target.name === 'pright') right = +e.target.value; };
    const sync = () => { $('#modal-card').classList.toggle('quiz', $('#pquiz').checked); $('#pqhint').classList.toggle('hidden', !$('#pquiz').checked); if ($('#pquiz').checked) $('#pmulti').checked = false; };
    $('#pquiz').onchange = sync; $('#pmulti').onchange = () => { if ($('#pmulti').checked) { $('#pquiz').checked = false; sync(); } };
    setTimeout(() => $('#pq').focus(), 60);
    $('#psend').onclick = async () => {
      const q = $('#pq').value.trim(); const items = $$('#popts .pl-opt').map((d, i) => ({ i, v: d.querySelector('.pl-in').value.trim() })).filter((x) => x.v);
      if (!q || items.length < 2) { $('#perr').textContent = t('poll_need'); return; }
      const poll = { q, opts: items.map((x) => x.v), multi: $('#pmulti').checked };
      if ($('#pquiz').checked) { const k = items.findIndex((x) => x.i === right); poll.quiz = k >= 0 ? k : 0; }
      $('#psend').disabled = true;
      try { await emitSend({ chatId, type: 'poll', text: q, meta: { poll } }); closeModal(); } catch (e) { $('#perr').textContent = e.message; $('#psend').disabled = false; }
    };
  },
};
$('#messages').addEventListener('click', (e) => {
  const o = e.target.closest('[data-popt]'), v = e.target.closest('[data-pvote]'), r = e.target.closest('[data-pretract]');
  if (!o && !v && !r) return; e.stopImmediatePropagation();
  if (r) return Polls.vote(+r.dataset.pretract, []);
  if (v) return Polls.vote(+v.dataset.pvote, [...(Polls.sel.get(+v.dataset.pvote) || [])]);
  if (o.dataset.done) return;
  const id = +o.dataset.pid, i = +o.dataset.popt, m = (S.msgs.get(S.current) || []).find((x) => x.id === id); if (!m) return;
  const st = Polls.st.get(id);
  if (m.meta?.poll?.multi && !(st?.mine?.length)) { const s = Polls.sel.get(id) || new Set(); s.has(i) ? s.delete(i) : s.add(i); Polls.sel.set(id, s); Polls.paint(id); return; }
  Polls.vote(id, [i]);
}, true);
{
  const basePrev = preview;
  preview = function (m) {
    if (m && !m.deleted && m.type === 'poll') return `<span class="tag">📊 ${esc(t('poll'))}:</span> ${esc(m.meta?.poll?.q || m.text || '')}`;
    if (m && !m.deleted && m.meta?.ai) return `<span class="tag">✦ Birga yordamchi:</span> ${esc(String(m.text || '').replace(/[*#`_]/g, '').slice(0, 90))}`;
    return basePrev(m);
  };
}

/* ---------- 6) Chat foni ---------- */
const BG = {
  presets: [
    ['', null],
    ['sky', 'linear-gradient(160deg,#CFE8FF 0%,#E9D8FF 100%)'],
    ['mint', 'linear-gradient(160deg,#D9F7E8 0%,#C9ECFF 100%)'],
    ['peach', 'linear-gradient(160deg,#FFE3D3 0%,#FFD1E8 100%)'],
    ['sunset', 'linear-gradient(170deg,#FF9A8B 0%,#FF6A88 55%,#FF99AC 100%)'],
    ['ocean', 'linear-gradient(170deg,#2E3192 0%,#1BFFFF 100%)'],
    ['night', 'linear-gradient(170deg,#0F2027 0%,#203A43 50%,#2C5364 100%)'],
    ['purple', 'linear-gradient(160deg,#4C1D95 0%,#7C3AED 50%,#DB2777 100%)'],
    ['forest', 'linear-gradient(170deg,#134E5E 0%,#71B280 100%)'],
    ['dots', 'radial-gradient(rgba(31,107,255,.18) 1.6px, transparent 1.8px) 0 0/18px 18px, linear-gradient(#F3F7FF,#F3F7FF)'],
    ['grid', 'linear-gradient(rgba(138,43,226,.10) 1px, transparent 1px) 0 0/22px 22px, linear-gradient(90deg, rgba(138,43,226,.10) 1px, transparent 1px) 0 0/22px 22px, linear-gradient(#FAF7FF,#FAF7FF)'],
    ['uzb', `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60"><g fill="none" stroke="#1F6BFF" stroke-opacity=".14" stroke-width="2"><path d="M30 6l7 17 17 7-17 7-7 17-7-17-17-7 17-7z"/><circle cx="30" cy="30" r="5"/></g></svg>')}") 0 0/60px 60px, linear-gradient(#F4F8FF,#F4F8FF)`],
  ],
  get() { try { return JSON.parse(store.get('birga_bg') || '{}'); } catch { return {}; } },
  set(o) { store.set('birga_bg', JSON.stringify(o)); },
  css(v) { if (!v) return ''; if (v.startsWith('img:')) return `url("${v.slice(4).replace(/"/g, '%22')}") center/cover no-repeat`; return (this.presets.find((p) => p[0] === v) || [])[1] || ''; },
  apply() { const o = this.get(); const v = (S.current && o.chats?.[S.current] !== undefined ? o.chats[S.current] : o.all) || ''; const c = $('#chat'); const css = this.css(v); c.style.background = css; c.classList.toggle('has-bg', !!css); c.classList.toggle('bg-dark', /night|ocean|purple|forest|sunset/.test(v) || v.startsWith('img:')); },
  pick(chatId) {
    const o = this.get(); const cur = chatId ? o.chats?.[chatId] ?? null : o.all || '';
    modal(`<h3>🖼 ${esc(t('bg_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t(chatId ? 'bg_this' : 'bg_all'))}</p>
      <div class="bg-grid">${this.presets.map(([k, css]) => `<button data-bg="${k}" class="${(cur || '') === k ? 'on' : ''}" style="background:${css ? css.replace(/"/g, '&quot;') : 'var(--chat-bg)'}">${k ? '' : esc(t('bg_default'))}</button>`).join('')}
        <button data-bg="upload" class="bg-up${cur?.startsWith?.('img:') ? ' on' : ''}"${cur?.startsWith?.('img:') ? ` style="background:${this.css(cur).replace(/"/g, '&quot;')}"` : ''}>📷<small>${esc(t('bg_upload'))}</small></button></div>
      ${chatId && cur !== null ? `<button class="link-btn" id="bg-reset">${esc(t('bg_reset'))}</button>` : ''}<input type="file" id="bg-file" accept="image/*" hidden>`);
    const save = (v) => { const o2 = this.get(); if (chatId) { o2.chats = o2.chats || {}; if (v === null) delete o2.chats[chatId]; else o2.chats[chatId] = v; } else o2.all = v; this.set(o2); this.apply(); closeModal(); toast(t('bg_saved')); };
    $('#modal-card .bg-grid').onclick = (e) => { const b = e.target.closest('[data-bg]'); if (!b) return; if (b.dataset.bg === 'upload') return $('#bg-file').click(); save(b.dataset.bg); };
    $('#bg-reset')?.addEventListener('click', () => save(null));
    $('#bg-file').onchange = async (e) => {
      const f = e.target.files[0]; if (!f) return; toast('…', 8000);
      try { const small = await compressImage(f, 1600); const r = await uploadFile(small, null, 'bg'); save('img:' + (r.url || r.file)); } catch (er) { toast(er.message || t('upload_fail')); }
    };
  },
};
{
  const baseOC15 = openChat;
  openChat = async function (id, ...rest) { const r = await baseOC15(id, ...rest); BG.apply(); Sched.refresh(); AIChat.paint(); return r; };
  const baseCM15 = chatMenu;
  chatMenu = function (chatId, x, y) { baseCM15(chatId, x, y); const el = $('#ctx'); el.insertAdjacentHTML('beforeend', `<button data-a15="bg">🖼 ${esc(t('bg_title'))}</button>`); el.querySelector('[data-a15]').onclick = (e) => { e.stopPropagation(); el.classList.add('hidden'); BG.pick(chatId); }; };
}

/* ---------- 7) Chat ichida Birga yordamchi ---------- */
const AIChat = {
  on: new Set(),
  paint() {
    $('#ai-typing')?.remove();
    if (!S.current || !this.on.has(S.current)) return;
    $('#messages').insertAdjacentHTML('beforeend', `<div class="msg in ai-msg" id="ai-typing"><img class="ai-mav" src="${AI_LOGO}" alt=""><div class="bubble"><div class="ai-name">✦ Birga yordamchi</div><div class="ai-dots"><i></i><i></i><i></i></div></div></div>`);
    const box = $('#messages'); if (box.scrollHeight - box.scrollTop - box.clientHeight < 300) box.scrollTop = box.scrollHeight;
  },
};
{
  const baseMI = msgInner;
  msgInner = function (m, c, tail, gap) {
    if (!m.meta?.ai || m.deleted) return baseMI(m, c, tail, gap);
    const meta = `<span class="meta">${fmtTime(m.created_at)}</span>`;
    return `<div class="msg in ai-msg${gap ? ' gap' : ''}" data-id="${m.id || ''}"><img class="ai-mav" src="${AI_LOGO}" alt=""><div class="bubble"><div class="ai-name">✦ Birga yordamchi</div><div class="txt ai-txt">${AI.md(m.text || '')}</div>${meta}</div></div>`;
  };
  const baseMH = msgHTML;
  msgHTML = function (m, c, tail, gap) {
    if (!m.meta?.ai || m.deleted) return baseMH(m, c, tail, gap);
    const rx = m.id && m.reactions ? reactsHTML(m) : '';
    const inner = msgInner(m, c, tail, gap); return rx ? `<div class="msg-fail-wrap${gap ? ' gap' : ''}">${inner}${rx}</div>` : inner;
  };
}
{
  const baseCS15 = connectSocket;
  connectSocket = async function () {
    await baseCS15();
    S.socket?.on('ai:thinking', ({ chatId, on }) => { if (on) AIChat.on.add(chatId); else AIChat.on.delete(chatId); if (chatId === S.current) AIChat.paint(); });
    S.socket?.on('message:new', ({ message }) => { if (message?.meta?.ai) { AIChat.on.delete(message.chat_id); if (message.chat_id === S.current) setTimeout(() => AIChat.paint(), 0); } });
    S.socket?.on('poll:update', ({ id, counts, voters }) => { const st = Polls.st.get(id) || { mine: [] }; Polls.st.set(id, { ...st, counts, voters }); Polls.paint(id); });
    S.socket?.on('msg:scheduled', ({ chatId }) => { if (chatId === S.current) Sched.refresh(); });
  };
}

/* ---------- biriktirish menyusi: fayl, so'rovnoma, keyinroq yuborish, AI, o'yin ---------- */
$('#btn-attach').onclick = () => {
  const c = S.chats.get(S.current); if (!c) return;
  const canGame = c.type !== 'channel' && !c.self;
  const hasText = !!textEl.value.trim();
  modal(`<h3>${esc(t('att_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
    <div class="att-sheet"><button class="row-btn" data-at="file"><span class="ri c2">${icon('clip')}</span><span>${esc(t('att_file'))}</span></button>
    <button class="row-btn" data-at="poll"><span class="ri c4">📊</span><span>${esc(t('poll'))}<small>${esc(t('att_poll_sub'))}</small></span></button>
    ${c.type !== 'channel' ? `<button class="row-btn" data-at="ai"><span class="ri c1 ai-ri"><img src="${AI_LOGO}" alt=""></span><span>${esc(t('ai_chat'))}<small>${esc(t('ai_chat_sub'))}</small></span></button>` : ''}
    <button class="row-btn" data-at="sched"${hasText ? '' : ' disabled'}><span class="ri c6">🕒</span><span>${esc(t('att_sched'))}<small>${esc(hasText ? t('att_sched_sub') : t('sc_hint'))}</small></span></button>
    ${canGame ? `<button class="row-btn" data-at="game"><span class="ri c5">🎮</span><span>${esc(t('att_game'))}<small>${esc(t('att_game_sub'))}</small></span></button>` : ''}</div>
    <div class="att-games hidden">${Object.keys(MPN).map((g) => `<button data-g="${g}" style="--g1:${MPC[g][0]};--g2:${MPC[g][1]}"><span>${MPN[g][0]}</span><b>${esc(mpName(g))}</b></button>`).join('')}</div>`);
  const card = $('#modal-card');
  card.onclick = (e) => {
    const a = e.target.closest('[data-at]')?.dataset.at;
    if (a === 'file') { closeModal(); $('#file-input').click(); return; }
    if (a === 'poll') { closeModal(); setTimeout(() => Polls.create(), 60); return; }
    if (a === 'sched') { closeModal(); setTimeout(() => Sched.open(), 60); return; }
    if (a === 'ai') { closeModal(); if (!/^\s*@ai\b/i.test(textEl.value)) textEl.value = '@ai ' + textEl.value; textEl.dispatchEvent(new Event('input')); textEl.focus(); return; }
    if (a === 'game') { card.querySelector('.att-sheet').classList.add('hidden'); card.querySelector('.att-games').classList.remove('hidden'); return; }
    const g = e.target.closest('[data-g]')?.dataset.g;
    if (g) { const cid = S.current; closeModal(); loadGames14().then(() => BirgaGames.invite(g, cid)).catch(() => toast(t('net_err'))); }
  };
};

/* ---------- sozlamalar ---------- */
{
  const g = $('#set-steps')?.parentElement || $('#set-privacy')?.parentElement;
  g?.insertAdjacentHTML('beforeend', `<button class="row-btn" id="set-pin"><span class="ri c7">🔒</span><span><span data-t15="pin_title"></span><small id="set-pin-v"></small></span></button>
    <button class="row-btn" id="set-bg"><span class="ri c4">🖼</span><span data-t15="bg_title"></span></button>
    <button class="row-btn" id="set-inv"><span class="ri c1">🎁</span><span><span data-t15="inv_title"></span><small data-t15="inv_sub"></small></span></button>`);
  $('#set-pin')?.addEventListener('click', () => Lock.settings());
  $('#set-bg')?.addEventListener('click', () => BG.pick(null));
  $('#set-inv')?.addEventListener('click', () => Invite.open());
  const baseRS15 = renderSettings; renderSettings = function () { baseRS15(); paint15(); };
}
function paint15() { $$('[data-t15]').forEach((x) => (x.textContent = t(x.dataset.t15))); const v = $('#set-pin-v'); if (v) v.textContent = t(Lock.cfg() ? 'pin_on' : 'pin_off'); }
setTimeout(paint15, 0);

document.head.insertAdjacentHTML('beforeend', `<style>
.ref-card { display: flex; align-items: center; gap: 10px; padding: 10px 12px; margin-bottom: 14px; border-radius: 14px; background: linear-gradient(135deg, rgba(31,107,255,.12), rgba(138,43,226,.12)); font-weight: 600; font-size: 14px; }
.inv-btns { display: flex; gap: 10px; margin: 10px 0; } .inv-btns > * { flex: 1; display: flex; align-items: center; justify-content: center; gap: 8px; margin: 0; } .inv-btns svg { width: 18px; height: 18px; }
.inv-apps { display: flex; gap: 8px; } .inv-apps a { flex: 1; text-align: center; padding: 9px 0; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.1)); font-weight: 700; font-size: 13px; color: inherit; text-decoration: none; }
.inv-h { margin: 16px 0 8px; font-size: 14px; } .inv-list { display: flex; flex-wrap: wrap; gap: 8px; max-height: 30vh; overflow: auto; }
.inv-list button { display: flex; align-items: center; gap: 6px; padding: 4px 10px 4px 4px; border-radius: 20px; background: var(--panel-2, rgba(127,127,127,.1)); } .inv-list b { font-size: 13px; }
.cs-list { display: flex; flex-direction: column; gap: 4px; max-height: 55vh; overflow: auto; } .cs-row { display: flex; align-items: center; gap: 10px; padding: 6px; border-radius: 12px; }
.cs-row span { flex: 1; min-width: 0; display: flex; flex-direction: column; } .cs-row small { color: var(--muted); } .cs-row button { padding: 7px 14px; border-radius: 16px; background: var(--grad, #1F6BFF); color: #fff; font-weight: 700; font-size: 13px; }
.cs-note { font-size: 12.5px; margin: 10px 0; }
html.pin-on body > *:not(#pin-lock):not(#toast):not(#modal) { visibility: hidden; }
.pin-lock { position: fixed; inset: 0; z-index: 2147483000; display: flex; flex-direction: column; align-items: center; justify-content: space-between; padding: calc(40px + env(safe-area-inset-top)) 20px calc(20px + env(safe-area-inset-bottom)); background: linear-gradient(170deg, #0B1B3F 0%, #1F2A6B 55%, #4B1D8F 100%); color: #fff; visibility: visible !important; }
.pin-lock.hidden { display: none; } .pl-top { display: flex; flex-direction: column; align-items: center; gap: 8px; } .pl-top img { width: 76px; height: 76px; border-radius: 22px; background: #fff; }
.pl-top b { font-size: 22px; letter-spacing: 2px; } .pl-top p { margin: 10px 0 4px; opacity: .9; min-height: 20px; }
.pl-dots { display: flex; gap: 16px; } .pl-dots i { width: 14px; height: 14px; border-radius: 50%; border: 2px solid rgba(255,255,255,.7); } .pl-dots i.on { background: #fff; border-color: #fff; }
.pl-dots.shake { animation: plsh .35s; } @keyframes plsh { 25% { transform: translateX(-10px); } 75% { transform: translateX(10px); } }
.pl-pad { display: grid; grid-template-columns: repeat(3, 76px); gap: 16px 28px; } .pl-pad button { width: 76px; height: 76px; border-radius: 50%; background: rgba(255,255,255,.12); color: #fff; font-size: 28px; font-weight: 600; }
.pl-pad button:active { background: rgba(255,255,255,.3); } .pl-pad button.inv { visibility: hidden; } .pl-forgot { color: rgba(255,255,255,.75); font-size: 14px; padding: 10px; }
.pin-in { width: 100%; height: 56px; font-size: 32px; letter-spacing: 18px; text-align: center; border-radius: 14px; border: 1px solid var(--line, rgba(127,127,127,.3)); background: var(--panel-2, rgba(127,127,127,.08)); color: inherit; }
.pin-err { color: #EF4444; min-height: 18px; font-size: 13px; margin: 6px 0; }
.pin-when { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 12px; } .pin-when button { padding: 10px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.1)); font-weight: 600; font-size: 13px; } .pin-when button.on { background: var(--grad, #1F6BFF); color: #fff; }
.sc-prev { padding: 10px 12px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.1)); font-size: 14px; margin-bottom: 12px; max-height: 90px; overflow: auto; white-space: pre-wrap; }
.sc-opts { display: flex; flex-direction: column; gap: 6px; } .sc-opts button { display: flex; justify-content: space-between; align-items: center; padding: 12px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.1)); } .sc-opts small { color: var(--muted); }
.sc-custom { display: flex; flex-direction: column; gap: 6px; margin: 12px 0; font-size: 13px; color: var(--muted); } .sc-custom input { height: 44px; border-radius: 12px; border: 1px solid var(--line, rgba(127,127,127,.3)); padding: 0 10px; background: transparent; color: var(--text); font: inherit; font-size: 15px; }
.sched-bar { display: block; width: calc(100% - 20px); margin: 4px 10px; padding: 8px 12px; border-radius: 14px; background: rgba(31,107,255,.12); color: var(--blue, #1F6BFF); font-weight: 700; font-size: 13.5px; text-align: left; position: relative; z-index: 2; }
.sc-list { display: flex; flex-direction: column; gap: 8px; max-height: 60vh; overflow: auto; } .sc-item { padding: 10px 12px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.1)); }
.sc-item small { color: var(--blue, #1F6BFF); font-weight: 700; } .sc-item p { margin: 4px 0 8px; white-space: pre-wrap; word-break: break-word; } .sc-item div { display: flex; gap: 8px; } .sc-item button { padding: 6px 12px; border-radius: 12px; background: rgba(31,107,255,.12); color: var(--blue, #1F6BFF); font-weight: 700; font-size: 13px; } .sc-item button.danger { background: rgba(239,68,68,.12); color: #EF4444; }
.poll-b { min-width: min(280px, 72vw); } .poll { display: flex; flex-direction: column; gap: 6px; } .po-q { font-weight: 800; font-size: 15px; margin-bottom: 2px; }
.po { position: relative; display: flex; align-items: center; gap: 8px; width: 100%; padding: 9px 10px; border-radius: 12px; background: rgba(127,127,127,.12); text-align: left; overflow: hidden; font-size: 14px; color: inherit; }
.po i { position: absolute; left: 0; top: 0; bottom: 0; background: rgba(31,107,255,.22); border-radius: 12px; transition: width .4s; } .msg.out .po i { background: rgba(255,255,255,.28); }
.po > span, .po > b { position: relative; } .po-t { flex: 1; min-width: 0; word-break: break-word; } .po b { font-size: 13px; } .po-c { width: 16px; text-align: center; opacity: .8; }
.po.mine { box-shadow: inset 0 0 0 2px rgba(31,107,255,.6); } .msg.out .po.mine { box-shadow: inset 0 0 0 2px rgba(255,255,255,.8); }
.po.right i { background: rgba(34,197,94,.35) !important; } .po.wrong i { background: rgba(239,68,68,.35) !important; } .po.sel { box-shadow: inset 0 0 0 2px rgba(31,107,255,.6); }
.po-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 2px; } .po-foot small { opacity: .75; font-size: 12px; }
.po-foot button { padding: 5px 12px; border-radius: 12px; font-weight: 700; font-size: 12.5px; background: rgba(31,107,255,.15); color: inherit; } .po-foot button:disabled { opacity: .5; }
.po-res { font-weight: 700; font-size: 13px; padding: 6px 8px; border-radius: 10px; } .po-res.ok { background: rgba(34,197,94,.18); } .po-res.no { background: rgba(239,68,68,.15); }
.pl-in { width: 100%; height: 44px; border-radius: 12px; border: 1px solid var(--line, rgba(127,127,127,.3)); padding: 0 12px; margin-bottom: 8px; background: transparent; color: var(--text); font: inherit; font-size: 15px; box-sizing: border-box; }
.pl-opt { display: flex; align-items: center; gap: 8px; } .pl-opt input[type=radio] { display: none; width: 20px; height: 20px; flex: none; margin: 0 0 8px; } #modal-card.quiz .pl-opt input[type=radio] { display: block; }
.pl-tg { display: flex; align-items: center; gap: 8px; margin: 10px 0 0; font-size: 14px; } .pl-tg input { width: 18px; height: 18px; }
.bg-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; } .bg-grid button { aspect-ratio: 9 / 14; border-radius: 12px; border: 2px solid transparent; font-size: 11px; font-weight: 700; color: var(--muted); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; box-shadow: inset 0 0 0 1px rgba(127,127,127,.25); }
.bg-grid button.on { border-color: var(--blue, #1F6BFF); } .bg-up { font-size: 22px !important; background: var(--panel-2, rgba(127,127,127,.1)); } .bg-up small { font-size: 10px; text-align: center; padding: 0 4px; }
.chat.has-bg .chat-head, .chat.has-bg .composer { position: relative; z-index: 1; }
.chat.bg-dark .svc, .chat.bg-dark .day-sep, .chat.bg-dark .date-chip { background: rgba(0,0,0,.35); color: #fff; }
.msg.ai-msg { align-items: flex-end; gap: 6px; flex-direction: row; } .msg.ai-msg .bubble { background: linear-gradient(135deg, rgba(31,107,255,.10), rgba(138,43,226,.12)), var(--in-bg, #fff); border: 1px solid rgba(31,107,255,.25); max-width: min(560px, 82%); }
.ai-name { font-size: 12.5px; font-weight: 800; background: linear-gradient(90deg, #1F6BFF, #8A2BE2); -webkit-background-clip: text; background-clip: text; color: transparent; margin-bottom: 2px; }
.ai-txt pre { background: rgba(0,0,0,.75); color: #E5E7EB; padding: 8px; border-radius: 8px; overflow-x: auto; font-size: 12.5px; white-space: pre; } .ai-txt code { font-size: 12.5px; background: rgba(127,127,127,.18); padding: 1px 4px; border-radius: 5px; } .ai-txt pre code { background: none; }
.ai-txt .ai-li { display: block; } .ai-txt .ai-h { display: block; } .ai-txt a { color: var(--blue, #1F6BFF); }
#ai-typing .ai-dots { display: flex; gap: 4px; padding: 4px 2px; } #ai-typing .ai-dots i { width: 7px; height: 7px; border-radius: 50%; background: var(--muted); animation: aid 1s infinite; } #ai-typing .ai-dots i:nth-child(2) { animation-delay: .15s; } #ai-typing .ai-dots i:nth-child(3) { animation-delay: .3s; }
.ai-ri { overflow: hidden; background: #fff !important; } .ai-ri img { width: 100%; height: 100%; object-fit: cover; }
.row-btn:disabled { opacity: .55; }
</style>`);

/* ======================= v16: Birga yordamchi o'zbekcha neyron ovozi, chat ichidagi ⋮ menyu ======================= */
try {
  Object.assign(I18N.uz, { ai_set: 'Birga yordamchi sozlamalari', ai_voice: 'Ovoz', ai_v0: 'Madina (ayol ovozi)', ai_v1: 'Sardor (erkak ovozi)', ai_auto: 'Javoblarni avtomatik ovoz chiqarib o‘qish',
    ai_voice_basic: 'Hozir telefoningizning oddiy ovozi ishlatilmoqda. Tabiiy o‘zbekcha ovoz (Madina / Sardor) uchun administrator Azure Speech kalitini ulashi kerak.', ai_voice_neural: '✅ Tabiiy o‘zbekcha neyron ovoz ulangan',
    cm_search: 'Chatda qidirish', cm_bg: 'Chat foni', cm_mute: 'Ovozsiz qilish', cm_unmute: 'Ovozni yoqish', cm_pin: 'Tepaga qadash', cm_unpin: 'Qadashni olib tashlash', cm_sched: 'Rejalashtirilgan xabarlar', cm_poll: 'So‘rovnoma yaratish',
    cm_sum: 'Birga yordamchi: chat xulosasi', cm_media: 'Media, fayllar va havolalar', cm_info: 'Ma’lumot', cm_clear: 'Chat tarixini tozalash', cm_clear_q: 'Bu chatdagi barcha xabarlar faqat siz uchun o‘chiriladi. Suhbatdoshingizda qoladi. Davom etilsinmi?',
    cm_cleared: 'Chat tarixi tozalandi', cm_export: 'Chatni saqlab olish (.txt)', cm_sum_t: 'Chat xulosasi', cm_sum_empty: 'Chatda hali xabar yo‘q', cm_sum_wait: 'Birga yordamchi chatni o‘qimoqda…', cm_ai_ask: 'Birga yordamchi’dan so‘rash' });
  Object.assign(I18N.ru, { ai_set: 'Настройки Birga yordamchi', ai_voice: 'Голос', ai_v0: 'Мадина (женский)', ai_v1: 'Сардор (мужской)', ai_auto: 'Автоматически озвучивать ответы',
    ai_voice_basic: 'Сейчас используется стандартный голос телефона. Для естественного узбекского голоса (Мадина / Сардор) администратору нужно подключить ключ Azure Speech.', ai_voice_neural: '✅ Подключён естественный нейронный голос',
    cm_search: 'Поиск в чате', cm_bg: 'Фон чата', cm_mute: 'Без звука', cm_unmute: 'Включить звук', cm_pin: 'Закрепить', cm_unpin: 'Открепить', cm_sched: 'Запланированные сообщения', cm_poll: 'Создать опрос',
    cm_sum: 'Birga yordamchi: краткое содержание', cm_media: 'Медиа, файлы и ссылки', cm_info: 'Информация', cm_clear: 'Очистить историю', cm_clear_q: 'Все сообщения этого чата будут удалены только у вас. У собеседника они останутся. Продолжить?',
    cm_cleared: 'История очищена', cm_export: 'Сохранить чат (.txt)', cm_sum_t: 'Краткое содержание чата', cm_sum_empty: 'В чате пока нет сообщений', cm_sum_wait: 'Birga yordamchi читает чат…', cm_ai_ask: 'Спросить Birga yordamchi' });
  Object.assign(I18N.en, { ai_set: 'Birga yordamchi settings', ai_voice: 'Voice', ai_v0: 'Madina (female)', ai_v1: 'Sardor (male)', ai_auto: 'Read answers aloud automatically',
    ai_voice_basic: 'Your phone’s basic voice is used now. For a natural Uzbek voice (Madina / Sardor) the admin needs to connect an Azure Speech key.', ai_voice_neural: '✅ Natural neural voice is connected',
    cm_search: 'Search in chat', cm_bg: 'Chat background', cm_mute: 'Mute', cm_unmute: 'Unmute', cm_pin: 'Pin chat', cm_unpin: 'Unpin chat', cm_sched: 'Scheduled messages', cm_poll: 'Create poll',
    cm_sum: 'Birga yordamchi: chat summary', cm_media: 'Media, files and links', cm_info: 'Info', cm_clear: 'Clear chat history', cm_clear_q: 'All messages in this chat will be removed only for you. The other person keeps them. Continue?',
    cm_cleared: 'Chat history cleared', cm_export: 'Save chat (.txt)', cm_sum_t: 'Chat summary', cm_sum_empty: 'No messages in this chat yet', cm_sum_wait: 'Birga yordamchi is reading the chat…', cm_ai_ask: 'Ask Birga yordamchi' });
} catch {}

/* --- Ovoz: tabiiy o'zbekcha neyron ovoz (server orqali), bo'lmasa telefon ovozi --- */
const Voice = {
  neural: null, audio: null, cfg() { try { return { v: 0, auto: false, ...JSON.parse(store.get('birga_ai_voice') || '{}') }; } catch { return { v: 0, auto: false }; } },
  setCfg(c) { store.set('birga_ai_voice', JSON.stringify(c)); },
  async check() { if (this.neural !== null) return this.neural; try { this.neural = !!(await api('/api/ai/voice')).neural; } catch { this.neural = false; } return this.neural; },
  lang(txt) {
    if (/[а-яё]/i.test(txt)) return /[ўқғҳ]/i.test(txt) ? 'uz' : 'ru';
    if (/[oOgG][‘'ʻ’`]|\b(va|bilan|uchun|emas|ham|lekin|qanday|nima|siz|men|bu|bor|yo‘q|kerak)\b/i.test(txt)) return 'uz';
    return LANG === 'en' ? 'en' : LANG === 'ru' ? 'en' : 'uz';
  },
  stop() { try { this.audio?.pause(); } catch {} this.audio = null; try { speechSynthesis?.cancel(); } catch {} },
  async speak(text, onEnd) {
    this.stop();
    const clean = String(text || '').replace(/```[\s\S]*?```/g, ' ').replace(/https?:\/\/\S+/g, ' ').replace(/[*#`_>\[\]()|]/g, '').trim().slice(0, 2500);
    const lang = this.lang(clean);
    if (await this.check()) {
      try {
        const r = await fetch('/api/ai/tts', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + S.token }, body: JSON.stringify({ text: clean, lang, voice: this.cfg().v }) });
        if (r.ok) { const url = URL.createObjectURL(await r.blob()); const a = new Audio(url); this.audio = a; a.onended = a.onerror = () => { URL.revokeObjectURL(url); if (this.audio === a) this.audio = null; onEnd?.(); }; await a.play(); return; }
      } catch {}
    }
    if (!window.speechSynthesis) { toast(t('ai_no_tts'), 3000); onEnd?.(); return; }
    const u = new SpeechSynthesisUtterance(clean); const vs = speechSynthesis.getVoices();
    const v = vs.find((x) => x.lang.toLowerCase().startsWith(lang)) || (lang === 'uz' ? vs.find((x) => /^tr/i.test(x.lang)) || vs.find((x) => /^ru/i.test(x.lang)) : null);
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = lang; u.rate = 0.98;
    u.onend = u.onerror = () => onEnd?.(); speechSynthesis.speak(u);
  },
};
AI.say = function (i) {
  if (this.speaking === i) { Voice.stop(); this.speaking = -1; this.render(false); return; }
  this.speaking = i; this.render(false);
  Voice.speak(this.hist[i]?.content, () => { if (this.speaking === i) { this.speaking = -1; this.render(false); } });
};
{
  const baseClose = AI.close.bind(AI); AI.close = function () { Voice.stop(); return baseClose(); };
  const baseAsk = AI.ask.bind(AI);
  AI.ask = async function (img) { await baseAsk(img); const last = this.hist[this.hist.length - 1]; if (Voice.cfg().auto && last?.role === 'assistant' && !last.err && !$('#ai-page')?.classList.contains('hidden')) this.say(this.hist.length - 1); };
  const baseEnsure = AI.ensure.bind(AI);
  AI.ensure = function () {
    const first = !$('#ai-page'); baseEnsure();
    if (first) { $('#ai-clear').insertAdjacentHTML('beforebegin', `<button class="icon-btn" id="ai-set">⚙️</button>`); $('#ai-set').onclick = () => AI.settings(); }
  };
  AI.settings = async function () {
    const c = Voice.cfg(); const neural = await Voice.check();
    modal(`<h3>⚙️ ${esc(t('ai_set'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <p class="${neural ? 'st-okk' : 'st-warn'}">${esc(t(neural ? 'ai_voice_neural' : 'ai_voice_basic'))}</p>
      <h4 class="inv-h">${esc(t('ai_voice'))}</h4><div class="pin-when vc">${[0, 1].map((v) => `<button data-v="${v}" class="${c.v === v ? 'on' : ''}">${v ? '👨' : '👩'} ${esc(t('ai_v' + v))}</button>`).join('')}</div>
      <button class="row-btn" id="ai-auto"><span class="ri c3">🔊</span><span>${esc(t('ai_auto'))}</span><i class="sw14${c.auto ? ' on' : ''}"></i></button>`);
    $('#modal-card .vc').onclick = (e) => { const b = e.target.closest('[data-v]'); if (!b) return; c.v = +b.dataset.v; Voice.setCfg(c); $$('#modal-card .vc button').forEach((x) => x.classList.toggle('on', x === b)); Voice.speak(c.v ? 'Salom! Men Birga yordamchi man, Sardor ovozidaman.' : 'Salom! Men Birga yordamchi man, Madina ovozidaman.'); };
    $('#ai-auto').onclick = () => { c.auto = !c.auto; Voice.setCfg(c); $('#ai-auto .sw14').classList.toggle('on', c.auto); };
  };
}

/* --- Chat ichida ⋮ menyu (qo'ng'iroq tugmalari oldida) --- */
$('#btn-find')?.classList.add('hidden');
$('#btn-audio-call').insertAdjacentHTML('beforebegin', `<button class="icon-btn" id="btn-more" aria-label="menu"><svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="2" fill="currentColor"/><circle cx="12" cy="12" r="2" fill="currentColor"/><circle cx="12" cy="19" r="2" fill="currentColor"/></svg></button>`);
$('#set-bg')?.remove(); // fon endi chat ichidagi menyuda
const ChatMore = {
  open() {
    const c = S.chats.get(S.current); if (!c) return;
    const peer = c.type === 'private' && !c.self ? currentPeer() : null; const admin = ['owner', 'admin'].includes(c.role);
    const canPost = c.type !== 'channel' || admin;
    const it = [
      ['search', '🔍', 'cm_search'],
      ['bg', '🖼', 'cm_bg'],
      ['mute', c.muted ? '🔔' : '🔕', c.muted ? 'cm_unmute' : 'cm_mute'],
      ['pin', '📌', c.pinned ? 'cm_unpin' : 'cm_pin'],
      ...(Sched.count ? [['sched', '🕒', 'cm_sched']] : []),
      ...(canPost ? [['poll', '📊', 'cm_poll']] : []),
      ...(canPost && c.type !== 'channel' ? [['ai', '✦', 'cm_ai_ask']] : []),
      ['sum', '🧠', 'cm_sum'],
      [c.self ? 'export' : 'media', c.self ? '💾' : '🗂', c.self ? 'cm_export' : 'cm_media'],
      ...(c.self ? [] : [['export', '💾', 'cm_export']]),
      ...(peer ? [['block', '🚫', Blocks.has(peer.id) ? 'unblock' : 'block'], ['report', '⚠️', 'report']] : []),
      ['clear', '🧹', 'cm_clear'],
    ];
    const el = $('#ctx');
    el.innerHTML = it.map(([k, e, l]) => `<button data-cm="${k}" class="${['clear', 'block', 'report'].includes(k) ? 'danger' : ''}"><span class="cm-e">${e}</span>${esc(t(l))}</button>`).join('');
    el.classList.remove('hidden'); el.classList.add('chat-more');
    const r = $('#btn-more').getBoundingClientRect();
    el.style.left = Math.max(8, Math.min(r.right - el.offsetWidth, innerWidth - el.offsetWidth - 8)) + 'px'; el.style.top = r.bottom + 4 + 'px';
    el.onclick = (ev) => { const k = ev.target.closest('[data-cm]')?.dataset.cm; if (!k) return; el.classList.add('hidden'); el.classList.remove('chat-more'); this.act(k, c, peer); };
  },
  async act(k, c, peer) {
    if (k === 'search') return openFind();
    if (k === 'bg') return BG.pick(c.id);
    if (k === 'mute') return setMuted(c.id, !c.muted);
    if (k === 'pin') return chatFlag(c.id, 'pin', !c.pinned);
    if (k === 'sched') return Sched.manage();
    if (k === 'poll') return Polls.create(c.id);
    if (k === 'ai') { if (!/^\s*@ai\b/i.test(textEl.value)) textEl.value = '@ai ' + textEl.value; textEl.dispatchEvent(new Event('input')); return textEl.focus(); }
    if (k === 'media') return c.type === 'private' ? openProfile(peer?.id || c.peer.id) : openGroupInfo(c.id);
    if (k === 'block') return Blocks.toggle(peer, !Blocks.has(peer.id));
    if (k === 'report') return reportDialog({ userId: peer.id });
    if (k === 'sum') return this.summary(c);
    if (k === 'export') return this.exportTxt(c);
    if (k === 'clear') {
      if (!confirm(t('cm_clear_q'))) return;
      try { await api(`/api/chats/${c.id}/clear`, { body: {} }); S.msgs.set(c.id, []); toast(t('cm_cleared')); openChat(c.id); } catch (e) { toast(e.message); }
    }
  },
  async summary(c) {
    modal(`<h3>🧠 ${esc(t('cm_sum_t'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="sum-box" id="sum-box"><div class="ai-dots sum-wait"><i></i><i></i><i></i></div><p class="muted">${esc(t('cm_sum_wait'))}</p></div>`);
    try {
      const r = await api('/api/ai/summary', { body: { chatId: c.id } });
      const box = $('#sum-box'); if (!box) return;
      box.innerHTML = r.text ? `<div class="sum-head">${aiAv('ai-mav')}<b>Birga yordamchi</b><button class="icon-btn" id="sum-say">🔊</button><button class="icon-btn" id="sum-copy">${icon('copy')}</button></div><div class="ai-txt">${AI.md(r.text)}</div>` : `<p class="empty-note">${esc(t('cm_sum_empty'))}</p>`;
      $('#sum-copy')?.addEventListener('click', () => navigator.clipboard?.writeText(r.text).then(() => toast(t('ai_copy'))).catch(() => {}));
      $('#sum-say')?.addEventListener('click', () => Voice.speak(r.text));
    } catch (e) { const box = $('#sum-box'); if (box) box.innerHTML = `<p class="empty-note">${esc(e.status === 429 ? t('ai_limit') : t('ai_err'))}</p>`; }
  },
  exportTxt(c) {
    const list = (S.msgs.get(c.id) || []).filter((m) => m.id && !m.deleted);
    const name = (m) => (m.meta?.ai ? 'Birga yordamchi' : m.sender_id === S.me.id ? S.me.name : S.users.get(m.sender_id)?.name || '?');
    const body = list.map((m) => `[${new Date(m.created_at).toLocaleString('ru-RU')}] ${name(m)}: ${m.type === 'text' ? m.text : stripTags(preview(m))}`).join('\n');
    const blob = new Blob([`Birga — ${chatTitle(c)}\n${'='.repeat(30)}\n${body}\n`], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `Birga-${chatTitle(c).replace(/[^\wЀ-ӿ‘ʼ -]/g, '').slice(0, 40) || 'chat'}.txt`; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  },
};
$('#btn-more').onclick = (e) => { e.stopPropagation(); ChatMore.open(); };
new MutationObserver(() => { const c = $('#ctx').classList; if (c.contains('hidden') && c.contains('chat-more')) c.remove('chat-more'); }).observe($('#ctx'), { attributes: true, attributeFilter: ['class'] });
{
  // kanal va saqlangan xabarlarda ham menyu ko'rinsin (qo'ng'iroq tugmalari yashirilsa ham)
  const fix = () => { const c = S.chats.get(S.current); $('#btn-more')?.classList.toggle('hidden', !c); };
  const baseOC16 = openChat; openChat = async function (...a) { const r = await baseOC16(...a); fix(); return r; };
}
document.head.insertAdjacentHTML('beforeend', `<style>
#btn-more svg { width: 22px; height: 22px; }
#ctx.chat-more { min-width: 240px; max-height: calc(100vh - 90px); overflow-y: auto; }
#ctx.chat-more button { display: flex; align-items: center; gap: 12px; } .cm-e { width: 22px; text-align: center; font-size: 17px; }
.sum-box { min-height: 120px; max-height: 65vh; overflow: auto; } .sum-wait { display: flex; gap: 5px; justify-content: center; padding: 20px 0 6px; } .sum-wait i { width: 9px; height: 9px; border-radius: 50%; background: var(--blue, #1F6BFF); animation: aid 1s infinite; } .sum-wait i:nth-child(2) { animation-delay: .15s; } .sum-wait i:nth-child(3) { animation-delay: .3s; }
.sum-box .muted { text-align: center; } .sum-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; } .sum-head b { flex: 1; } .sum-box .ai-txt { line-height: 1.5; font-size: 15px; }
</style>`);

/* ======================= v17: tarjima, ovozdan matn, qadash, papkalar, joylashuv, guruh qo'ng'irog'i, qo'ng'iroqlar tarixi, stikerlar, ob-havo ======================= */
try {
  // "Birga yordamchi" endi "Birga yordamchi"
  for (const L of ['uz', 'ru', 'en']) for (const k of Object.keys(I18N[L] || {})) { const v = I18N[L][k]; if (typeof v === 'string' && v.includes('Birga yordamchi')) I18N[L][k] = v.replaceAll('Birga yordamchi', 'Birga yordamchi'); else if (Array.isArray(v)) I18N[L][k] = v.map((x) => (typeof x === 'string' ? x.replaceAll('Birga yordamchi', 'Birga yordamchi') : x)); }
  Object.assign(I18N.uz, { tr: 'Tarjima qilish', tr_to: 'Qaysi tilga tarjima qilay?', tr_wait: 'Tarjima qilinmoqda…', tr_err: 'Tarjima qilib bo‘lmadi', tr_hide: 'Yopish', stt: 'Matnga aylantirish', stt_wait: 'Ovoz matnga aylantirilmoqda…', stt_err: 'Matnga aylantirib bo‘lmadi', stt_empty: 'Nutq aniqlanmadi', stt_no: 'Ovozni matnga aylantirish uchun administrator GEMINI_API_KEY yoki GROQ_API_KEY ulashi kerak',
    pin_msg: 'Qadash', unpin_msg: 'Qadashni olib tashlash', pinned_msg: 'Qadalgan xabar', pin_admin: 'Guruhda faqat adminlar qadashi mumkin',
    fld_all: 'Hammasi', fld_new: 'Yangi papka', fld_name: 'Papka nomi', fld_types: 'Avtomatik qo‘shilsin', fld_t_private: 'Shaxsiy chatlar', fld_t_group: 'Guruhlar', fld_t_channel: 'Kanallar', fld_t_unread: 'O‘qilmaganlar', fld_chats: 'Chatlarni tanlang', fld_save: 'Saqlash', fld_del: 'Papkani o‘chirish', fld_del_q: 'Papka o‘chirilsinmi? Chatlar o‘chmaydi.', fld_add: 'Papkaga qo‘shish', fld_sugg: 'Tayyor papkalar', fld_edit: 'Papkani tahrirlash', fld_empty: 'Bu papkada hali chat yo‘q',
    loc_title: 'Joylashuv yuborish', loc_now: 'Hozirgi joylashuvim', loc_now_sub: 'Manzili bilan bir marta yuboriladi', loc_live: 'Jonli joylashuv', loc_live_sub: 'Harakatlansangiz ham xaritada yangilanib turadi', loc_map: 'Xaritadan tanlash', loc_min: '{n} daqiqa', loc_getting: 'Joylashuv aniqlanmoqda…', loc_denied: 'Joylashuvga ruxsat berilmadi',
    loc_live_on: '🔴 Jonli · {n} daqiqa qoldi', loc_live_off: 'Jonli joylashuv tugadi', loc_stop: 'To‘xtatish', loc_upd: 'yangilandi {t}', loc_live_note: 'Birga ochiq turganda yangilanadi',
    gc_start: 'Guruh qo‘ng‘irog‘ini boshlash', gc_ring: '{n} guruh qo‘ng‘irog‘ini boshladi', gc_join: 'Qo‘shilish', gc_decline: 'Rad etish', gc_live: 'Jonli qo‘ng‘iroq', gc_n: '{n} kishi', gc_ended: 'Guruh qo‘ng‘irog‘i', gc_full: 'Qo‘ng‘iroqda joy yo‘q (10 kishi)', gc_leave: 'Chiqish', gc_waiting: 'Boshqalar qo‘shilishini kutmoqda…', gc_banner: '🔴 Jonli qo‘ng‘iroq · {n} kishi', gc_q: 'Guruh qo‘ng‘irog‘i boshlansinmi? Barcha a’zolarga xabar boradi.',
    calls: 'Qo‘ng‘iroqlar', calls_empty: 'Hali qo‘ng‘iroqlar yo‘q', calls_today: 'Bugun', calls_total: 'Jami suhbat', calls_top: 'Eng ko‘p gaplashganlar', calls_missed: 'O‘tkazib yuborilgan', calls_in: 'Kiruvchi', calls_out: 'Chiquvchi', calls_n: '{n} ta qo‘ng‘iroq',
    stk_birga: 'Birga stikerlari', stk_mine: 'Mening stikerlarim', stk_make: 'Stiker yaratish', stk_from_photo: 'Rasmdan', stk_from_ai: 'Birga yordamchi chizsin', stk_prompt: 'Qanday stiker? Masalan: choy ichayotgan mushuk', stk_shape: 'Shakl', stk_circle: 'Doira', stk_round: 'Burchakli', stk_text: 'Yozuv (ixtiyoriy)', stk_save: 'Stikerni saqlash', stk_saved: 'Stiker saqlandi ✨', stk_drawing: 'Stiker chizilmoqda…', stk_del: 'O‘chirish', stk_err: 'Stiker yaratib bo‘lmadi',
    wx_title: 'Ob-havo', wx_region: 'Hududingizni tanlang', wx_region_sub: 'Profilingizda va bosh sahifada shu hudud ob-havosi ko‘rsatiladi', wx_my: 'Joylashuvim bo‘yicha aniqlash', wx_search: 'Boshqa shahar qidirish', wx_later: 'Keyinroq', wx_feels: 'Sezilishi', wx_hum: 'Namlik', wx_wind: 'Shamol', wx_change: 'Hududni o‘zgartirish', wx_err: 'Ob-havo ma’lumotini olib bo‘lmadi', wx_rain: 'Yog‘ingarchilik', wx_ms: 'm/s',
    att_loc: 'Joylashuv', att_loc_sub: 'Manzil yoki jonli joylashuv' });
  Object.assign(I18N.ru, { tr: 'Перевести', tr_to: 'На какой язык перевести?', tr_wait: 'Перевожу…', tr_err: 'Не удалось перевести', tr_hide: 'Скрыть', stt: 'Расшифровать', stt_wait: 'Расшифровываю голосовое…', stt_err: 'Не удалось расшифровать', stt_empty: 'Речь не распознана', stt_no: 'Для расшифровки администратор должен подключить GEMINI_API_KEY или GROQ_API_KEY',
    pin_msg: 'Закрепить', unpin_msg: 'Открепить', pinned_msg: 'Закреплённое сообщение', pin_admin: 'В группе закреплять могут только админы',
    fld_all: 'Все', fld_new: 'Новая папка', fld_name: 'Название папки', fld_types: 'Добавлять автоматически', fld_t_private: 'Личные чаты', fld_t_group: 'Группы', fld_t_channel: 'Каналы', fld_t_unread: 'Непрочитанные', fld_chats: 'Выберите чаты', fld_save: 'Сохранить', fld_del: 'Удалить папку', fld_del_q: 'Удалить папку? Чаты не удалятся.', fld_add: 'Добавить в папку', fld_sugg: 'Готовые папки', fld_edit: 'Изменить папку', fld_empty: 'В этой папке пока нет чатов',
    loc_title: 'Отправить геопозицию', loc_now: 'Моё местоположение', loc_now_sub: 'Отправится один раз с адресом', loc_live: 'Трансляция геопозиции', loc_live_sub: 'Обновляется на карте, пока вы двигаетесь', loc_map: 'Выбрать на карте', loc_min: '{n} минут', loc_getting: 'Определяю местоположение…', loc_denied: 'Нет доступа к геопозиции',
    loc_live_on: '🔴 В эфире · осталось {n} мин', loc_live_off: 'Трансляция завершена', loc_stop: 'Остановить', loc_upd: 'обновлено {t}', loc_live_note: 'Обновляется, пока Birga открыт',
    gc_start: 'Начать групповой звонок', gc_ring: '{n} начал(а) групповой звонок', gc_join: 'Присоединиться', gc_decline: 'Отклонить', gc_live: 'Идёт звонок', gc_n: '{n} чел.', gc_ended: 'Групповой звонок', gc_full: 'В звонке нет мест (10 чел.)', gc_leave: 'Выйти', gc_waiting: 'Ждём участников…', gc_banner: '🔴 Идёт звонок · {n} чел.', gc_q: 'Начать групповой звонок? Все участники получат уведомление.',
    calls: 'Звонки', calls_empty: 'Звонков пока нет', calls_today: 'Сегодня', calls_total: 'Всего разговоров', calls_top: 'Чаще всего', calls_missed: 'Пропущенные', calls_in: 'Входящий', calls_out: 'Исходящий', calls_n: '{n} звонков',
    stk_birga: 'Стикеры Birga', stk_mine: 'Мои стикеры', stk_make: 'Создать стикер', stk_from_photo: 'Из фото', stk_from_ai: 'Нарисует Birga yordamchi', stk_prompt: 'Какой стикер? Например: кот пьёт чай', stk_shape: 'Форма', stk_circle: 'Круг', stk_round: 'Скруглённый', stk_text: 'Надпись (необязательно)', stk_save: 'Сохранить стикер', stk_saved: 'Стикер сохранён ✨', stk_drawing: 'Рисую стикер…', stk_del: 'Удалить', stk_err: 'Не удалось создать стикер',
    wx_title: 'Погода', wx_region: 'Выберите ваш регион', wx_region_sub: 'В профиле и на главной будет погода этого региона', wx_my: 'Определить по геопозиции', wx_search: 'Найти другой город', wx_later: 'Позже', wx_feels: 'Ощущается', wx_hum: 'Влажность', wx_wind: 'Ветер', wx_change: 'Сменить регион', wx_err: 'Не удалось получить погоду', wx_rain: 'Осадки', wx_ms: 'м/с',
    att_loc: 'Геопозиция', att_loc_sub: 'Адрес или трансляция' });
  Object.assign(I18N.en, { tr: 'Translate', tr_to: 'Translate into…', tr_wait: 'Translating…', tr_err: 'Could not translate', tr_hide: 'Hide', stt: 'Transcribe', stt_wait: 'Transcribing voice message…', stt_err: 'Could not transcribe', stt_empty: 'No speech detected', stt_no: 'The admin needs to connect GEMINI_API_KEY or GROQ_API_KEY for transcription',
    pin_msg: 'Pin', unpin_msg: 'Unpin', pinned_msg: 'Pinned message', pin_admin: 'Only admins can pin in groups',
    fld_all: 'All', fld_new: 'New folder', fld_name: 'Folder name', fld_types: 'Include automatically', fld_t_private: 'Private chats', fld_t_group: 'Groups', fld_t_channel: 'Channels', fld_t_unread: 'Unread', fld_chats: 'Choose chats', fld_save: 'Save', fld_del: 'Delete folder', fld_del_q: 'Delete this folder? Chats are kept.', fld_add: 'Add to folder', fld_sugg: 'Suggested folders', fld_edit: 'Edit folder', fld_empty: 'No chats in this folder yet',
    loc_title: 'Send location', loc_now: 'My current location', loc_now_sub: 'Sent once, with the address', loc_live: 'Live location', loc_live_sub: 'Keeps updating on the map while you move', loc_map: 'Pick on the map', loc_min: '{n} minutes', loc_getting: 'Getting your location…', loc_denied: 'Location permission denied',
    loc_live_on: '🔴 Live · {n} min left', loc_live_off: 'Live location ended', loc_stop: 'Stop', loc_upd: 'updated {t}', loc_live_note: 'Updates while Birga is open',
    gc_start: 'Start group call', gc_ring: '{n} started a group call', gc_join: 'Join', gc_decline: 'Decline', gc_live: 'Call in progress', gc_n: '{n} people', gc_ended: 'Group call', gc_full: 'The call is full (10 people)', gc_leave: 'Leave', gc_waiting: 'Waiting for others to join…', gc_banner: '🔴 Live call · {n} people', gc_q: 'Start a group call? All members will be notified.',
    calls: 'Calls', calls_empty: 'No calls yet', calls_today: 'Today', calls_total: 'Total talk time', calls_top: 'Most talked with', calls_missed: 'Missed', calls_in: 'Incoming', calls_out: 'Outgoing', calls_n: '{n} calls',
    stk_birga: 'Birga stickers', stk_mine: 'My stickers', stk_make: 'Create sticker', stk_from_photo: 'From photo', stk_from_ai: 'Let Birga yordamchi draw', stk_prompt: 'What sticker? E.g. a cat drinking tea', stk_shape: 'Shape', stk_circle: 'Circle', stk_round: 'Rounded', stk_text: 'Caption (optional)', stk_save: 'Save sticker', stk_saved: 'Sticker saved ✨', stk_drawing: 'Drawing the sticker…', stk_del: 'Delete', stk_err: 'Could not create the sticker',
    wx_title: 'Weather', wx_region: 'Choose your region', wx_region_sub: 'Its weather is shown in your profile and on the home screen', wx_my: 'Use my location', wx_search: 'Search another city', wx_later: 'Later', wx_feels: 'Feels like', wx_hum: 'Humidity', wx_wind: 'Wind', wx_change: 'Change region', wx_err: 'Could not load the weather', wx_rain: 'Precipitation', wx_ms: 'm/s',
    att_loc: 'Location', att_loc_sub: 'Address or live location' });
} catch {}

/* ---------- xabar ostidagi qo'shimchalar (tarjima, ovozdan matn) — qayta chizilganda ham saqlanadi ---------- */
const Extra = {
  map: new Map(), // id -> {tr:{to,text}|'…', stt:text|'…'}
  get(id) { if (!this.map.has(id)) this.map.set(id, {}); return this.map.get(id); },
  paint() {
    const box = $('#messages'); if (!box) return;
    for (const el of box.querySelectorAll('.msg[data-id]')) {
      const id = +el.dataset.id; const m = this.map.get(id);
      const vb = el.querySelector('.voice .vbody, .round-msg');
      if (vb && !el.querySelector('.stt-btn') && !m?.stt) vb.insertAdjacentHTML(vb.classList.contains('round-msg') ? 'afterend' : 'beforeend', `<button class="stt-btn" data-stt="${id}" title="${esc(t('stt'))}">Aa</button>`);
      el.querySelector('.x-box')?.remove();
      if (!m || (!m.tr && !m.stt)) continue;
      const parts = [];
      if (m.stt) parts.push(`<div class="x-stt">${m.stt === '…' ? `<i class="x-wait">${esc(t('stt_wait'))}</i>` : esc(m.stt).replace(/\n/g, '<br>')}</div>`);
      if (m.tr) parts.push(`<div class="x-tr"><small>🌐 ${esc(TR_L[m.tr.to]?.[1] || '')}</small>${m.tr.text === '…' ? `<i class="x-wait">${esc(t('tr_wait'))}</i>` : esc(m.tr.text).replace(/\n/g, '<br>')}<button class="x-close" data-xclose="${id}">✕</button></div>`);
      const bub = el.querySelector('.bubble') || el.querySelector('.round-msg') || el;
      bub.insertAdjacentHTML('beforeend', `<div class="x-box">${parts.join('')}</div>`);
    }
  },
};
new MutationObserver(() => { clearTimeout(Extra.t); Extra.t = setTimeout(() => Extra.paint(), 30); }).observe($('#messages'), { childList: true });
const TR_L = { uz: ['🇺🇿', 'O‘zbekcha'], ru: ['🇷🇺', 'Русский'], en: ['🇬🇧', 'English'], tr: ['🇹🇷', 'Türkçe'] };
async function translateMsg(m, to) {
  const x = Extra.get(m.id); x.tr = { to, text: '…' }; Extra.paint(); store.set('birga_tr_last', to);
  try { const r = await api('/api/ai/translate', { body: { id: m.id, to } }); x.tr = { to, text: r.text }; } catch (e) { delete x.tr; toast(e.status === 400 ? t('tr_err') : e.status === 429 ? t('ai_limit') : t('tr_err')); }
  Extra.paint();
}
function pickLang(m) {
  modal(`<h3>🌐 ${esc(t('tr_to'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="tr-langs">${Object.entries(TR_L).map(([k, [f, n]]) => `<button data-to="${k}" class="${store.get('birga_tr_last') === k ? 'on' : ''}"><span>${f}</span><b>${n}</b></button>`).join('')}</div>`);
  $('#modal-card .tr-langs').onclick = (e) => { const b = e.target.closest('[data-to]'); if (!b) return; closeModal(); translateMsg(m, b.dataset.to); };
}
async function transcribeMsg(id) {
  const x = Extra.get(id); if (x.stt && x.stt !== '…') { delete x.stt; Extra.paint(); return; }
  x.stt = '…'; Extra.paint();
  try { const r = await api('/api/ai/transcribe', { body: { id } }); x.stt = r.text || '🔇 ' + t('stt_empty'); }
  catch (e) { delete x.stt; toast(e.data?.error === 'no_stt' ? t('stt_no') : e.status === 429 ? t('ai_limit') : t('stt_err'), 4000); }
  Extra.paint();
}
$('#messages').addEventListener('click', (e) => {
  const s = e.target.closest('[data-stt]'); if (s) { e.stopImmediatePropagation(); return transcribeMsg(+s.dataset.stt); }
  const c = e.target.closest('[data-xclose]'); if (c) { e.stopImmediatePropagation(); const x = Extra.get(+c.dataset.xclose); delete x.tr; Extra.paint(); }
}, true);

/* ---------- xabar menyusi: tarjima, matnga aylantirish, qadash ---------- */
{
  const baseOpenCtx = openCtx;
  openCtx = function (x, y, m) {
    baseOpenCtx(x, y, m);
    if (!m.id || m.deleted || m.type === 'call') return;
    const el = $('#ctx'); const c = S.chats.get(m.chat_id);
    const pinned = (Pins.list.get(m.chat_id) || []).some((p) => p.id === m.id);
    const canPin = c && (c.type === 'private' || ['owner', 'admin'].includes(c.role));
    const hasText = (m.type === 'text' && m.text) || m.type === 'poll' || (['voice', 'round'].includes(m.type) && Extra.get(m.id).stt && Extra.get(m.id).stt !== '…');
    const add = `${hasText ? `<button data-a17="tr">🌐 ${esc(t('tr'))}</button>` : ''}${['voice', 'round'].includes(m.type) ? `<button data-a17="stt">📝 ${esc(t('stt'))}</button>` : ''}${canPin ? `<button data-a17="pin">📌 ${esc(t(pinned ? 'unpin_msg' : 'pin_msg'))}</button>` : ''}`;
    const ref = el.querySelector('[data-a="fwd"]'); if (ref) ref.insertAdjacentHTML('afterend', add); else el.insertAdjacentHTML('beforeend', add);
    el.querySelectorAll('[data-a17]').forEach((b) => b.addEventListener('click', (ev) => {
      ev.stopPropagation(); el.classList.add('hidden'); const k = b.dataset.a17;
      if (k === 'tr') { const last = store.get('birga_tr_last'); if (last && ev.detail !== 0 && false) return translateMsg(m, last); pickLang(m); }
      if (k === 'stt') transcribeMsg(m.id);
      if (k === 'pin') Pins.toggle(m, !pinned);
    }));
    const r = el.getBoundingClientRect(); if (r.bottom > innerHeight - 8) el.style.top = Math.max(8, innerHeight - r.height - 8) + 'px';
  };
}

/* ---------- qadalgan xabarlar ---------- */
const Pins = {
  list: new Map(), idx: 0,
  async load(chatId) { try { const r = await emitAck('chat:pins', { chatId }); this.list.set(chatId, r.pins || []); } catch {} if (chatId === S.current) this.paint(); },
  async toggle(m, on) { try { const r = await emitAck('msg:pin', { id: m.id, on }); this.list.set(m.chat_id, r.pins); this.idx = 0; this.paint(); toast(on ? '📌' : '✓'); } catch (e) { toast(e.code === 'admin_only' ? t('pin_admin') : e.message); } },
  paint() {
    let bar = $('#pin-bar');
    if (!bar) { $('#chat-head').insertAdjacentHTML('afterend', `<div class="pin-bar hidden" id="pin-bar"></div>`); bar = $('#pin-bar'); bar.onclick = (e) => this.click(e); }
    const l = this.list.get(S.current) || [];
    if (!l.length || !S.current) { bar.classList.add('hidden'); return; }
    if (this.idx >= l.length) this.idx = 0;
    const p = l[this.idx]; const c = S.chats.get(S.current); const canPin = c && (c.type === 'private' || ['owner', 'admin'].includes(c.role));
    bar.innerHTML = `<div class="pb-lines">${l.length > 1 ? l.map((_, i) => `<i class="${i === this.idx ? 'on' : ''}"></i>`).join('') : '<i class="on"></i>'}</div><div class="pb-t"><b>📌 ${esc(t('pinned_msg'))}${l.length > 1 ? ` ${this.idx + 1}/${l.length}` : ''}</b><span>${p.type === 'text' ? esc(p.text) : stripTags(preview(p))}</span></div>${canPin ? `<button class="pb-x" data-unpin="${p.id}">✕</button>` : ''}`;
    bar.classList.remove('hidden');
  },
  click(e) {
    const x = e.target.closest('[data-unpin]'); const l = this.list.get(S.current) || [];
    if (x) { const m = (S.msgs.get(S.current) || []).find((y) => y.id === +x.dataset.unpin) || { id: +x.dataset.unpin, chat_id: S.current }; return this.toggle(m, false); }
    const p = l[this.idx]; if (p) jumpTo(p.id);
    if (l.length > 1) { this.idx = (this.idx + 1) % l.length; setTimeout(() => this.paint(), 300); }
  },
};

/* ---------- chat papkalari ---------- */
const Folders = {
  list: [], cur: null,
  async load() { try { this.list = (await api('/api/folders')).folders || []; } catch {} this.chips(); },
  async save() { try { this.list = (await api('/api/folders', { body: { folders: this.list } })).folders; } catch (e) { toast(e.message); } this.chips(); renderChatList(); },
  has(f, c) { if (f.chats.includes(c.id)) return true; const ty = f.types || []; if (ty.includes('unread') && c.unread) return true; return (ty.includes('private') && c.type === 'private' && !c.self) || (ty.includes('group') && c.type === 'group') || (ty.includes('channel') && c.type === 'channel'); },
  chips() {
    const f = $('#filters'); if (!f) return;
    f.querySelectorAll('.fld-chip, .fld-add').forEach((x) => x.remove());
    f.insertAdjacentHTML('beforeend', this.list.map((x) => `<button class="chip fld-chip${this.cur === x.id ? ' on' : ''}" data-fld="${x.id}">${esc(x.emoji)} ${esc(x.name)}</button>`).join('') + `<button class="chip fld-add" title="${esc(t('fld_new'))}">＋</button>`);
    if (this.cur) f.querySelectorAll('[data-f]').forEach((x) => x.classList.remove('on'));
  },
  apply() {
    const f = this.list.find((x) => x.id === this.cur); const box = $('#chat-list'); if (!box) return;
    box.querySelector('.fld-empty')?.remove();
    if (!f) return;
    let shown = 0;
    box.querySelectorAll('li').forEach((li) => { if (!li.dataset.id) { li.style.display = 'none'; return; } const c = S.chats.get(+li.dataset.id); const ok = c && this.has(f, c); li.style.display = ok ? '' : 'none'; if (ok) shown++; });
    if (!shown) box.insertAdjacentHTML('beforeend', `<li class="fld-empty">${esc(t('fld_empty'))}<button class="link-btn" data-fedit="${f.id}">${esc(t('fld_edit'))}</button></li>`);
  },
  edit(id) {
    const f = id ? JSON.parse(JSON.stringify(this.list.find((x) => x.id === id))) : { id: 'f' + Date.now().toString(36), name: '', emoji: '📁', chats: [], types: [] };
    const chats = [...S.chats.values()].filter((c) => c.last || c.self).sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0));
    const EMO = ['📁', '💼', '👨‍👩‍👧', '🏪', '🎓', '👥', '⭐', '❤️', '🏠', '⚽', '🛒', '📚'];
    const SUG = [['💼', { uz: 'Ish', ru: 'Работа', en: 'Work' }], ['👨‍👩‍👧', { uz: 'Oila', ru: 'Семья', en: 'Family' }], ['🏪', { uz: 'Biznes', ru: 'Бизнес', en: 'Business' }], ['👥', { uz: 'Do‘stlar', ru: 'Друзья', en: 'Friends' }], ['🎓', { uz: 'O‘qish', ru: 'Учёба', en: 'Study' }]];
    modal(`<h3>📁 ${esc(t(id ? 'fld_edit' : 'fld_new'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      ${id ? '' : `<p class="muted fld-h">${esc(t('fld_sugg'))}</p><div class="fld-sugg">${SUG.map(([e, n]) => `<button data-sg="${e}|${esc(n[LANG] || n.uz)}">${e} ${esc(n[LANG] || n.uz)}</button>`).join('')}</div>`}
      <div class="fld-name"><button id="fld-emo">${esc(f.emoji)}</button><input class="pl-in" id="fld-n" maxlength="24" placeholder="${esc(t('fld_name'))}" value="${esc(f.name)}"></div>
      <div class="fld-emos hidden" id="fld-emos">${EMO.map((e) => `<button data-e="${e}">${e}</button>`).join('')}</div>
      <p class="muted fld-h">${esc(t('fld_types'))}</p><div class="fld-types">${['private', 'group', 'channel', 'unread'].map((k) => `<label><input type="checkbox" value="${k}"${f.types.includes(k) ? ' checked' : ''}> ${esc(t('fld_t_' + k))}</label>`).join('')}</div>
      <p class="muted fld-h">${esc(t('fld_chats'))}</p><div class="fld-chats">${chats.map((c) => `<label>${chatAvatar(c, 'sm')}<b>${esc(chatTitle(c))}</b><input type="checkbox" value="${c.id}"${f.chats.includes(c.id) ? ' checked' : ''}></label>`).join('')}</div>
      <button class="btn-primary" id="fld-save">${esc(t('fld_save'))}</button>${id ? `<button class="link-btn danger fld-del" id="fld-del">${esc(t('fld_del'))}</button>` : ''}`);
    const card = $('#modal-card');
    card.querySelector('.fld-sugg')?.addEventListener('click', (e) => { const b = e.target.closest('[data-sg]'); if (!b) return; const [em, nm] = b.dataset.sg.split('|'); f.emoji = em; $('#fld-emo').textContent = em; $('#fld-n').value = nm; });
    $('#fld-emo').onclick = () => $('#fld-emos').classList.toggle('hidden');
    $('#fld-emos').onclick = (e) => { const b = e.target.closest('[data-e]'); if (!b) return; f.emoji = b.dataset.e; $('#fld-emo').textContent = f.emoji; $('#fld-emos').classList.add('hidden'); };
    $('#fld-save').onclick = () => {
      f.name = $('#fld-n').value.trim(); if (!f.name) return $('#fld-n').focus();
      f.types = $$('#modal-card .fld-types input:checked').map((x) => x.value); f.chats = $$('#modal-card .fld-chats input:checked').map((x) => +x.value);
      const i = this.list.findIndex((x) => x.id === f.id); if (i >= 0) this.list[i] = f; else this.list.push(f);
      closeModal(); this.cur = f.id; this.save();
    };
    $('#fld-del')?.addEventListener('click', () => { if (!confirm(t('fld_del_q'))) return; this.list = this.list.filter((x) => x.id !== f.id); if (this.cur === f.id) this.cur = null; closeModal(); $$('#filters [data-f]')[0]?.classList.add('on'); this.save(); });
  },
  addChat(chatId) {
    if (!this.list.length) return this.edit();
    modal(`<h3>📁 ${esc(t('fld_add'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="fld-pick">${this.list.map((f) => `<button data-fid="${f.id}" class="${f.chats.includes(chatId) ? 'on' : ''}">${esc(f.emoji)} ${esc(f.name)}${f.chats.includes(chatId) ? ' ✓' : ''}</button>`).join('')}<button data-fid="">＋ ${esc(t('fld_new'))}</button></div>`);
    $('#modal-card .fld-pick').onclick = (e) => { const b = e.target.closest('[data-fid]'); if (!b) return; closeModal(); if (!b.dataset.fid) return this.edit(); const f = this.list.find((x) => x.id === b.dataset.fid); f.chats = f.chats.includes(chatId) ? f.chats.filter((x) => x !== chatId) : [...f.chats, chatId]; this.save(); };
  },
};
$('#filters').addEventListener('click', (e) => {
  const fc = e.target.closest('[data-fld]'), add = e.target.closest('.fld-add');
  if (add) { e.stopImmediatePropagation(); return Folders.edit(); }
  if (fc) { e.stopImmediatePropagation(); Folders.cur = fc.dataset.fld; FILTER = 'all'; $$('#filters .chip').forEach((x) => x.classList.toggle('on', x === fc)); renderChatList(); return; }
  if (e.target.closest('[data-f]')) { Folders.cur = null; $$('#filters .fld-chip').forEach((x) => x.classList.remove('on')); }
}, true);
{
  let lp; // papka chipini bosib turish — tahrirlash
  $('#filters').addEventListener('pointerdown', (e) => { const fc = e.target.closest('[data-fld]'); if (!fc) return; lp = setTimeout(() => { navigator.vibrate?.(15); Folders.edit(fc.dataset.fld); }, 600); });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => $('#filters').addEventListener(ev, () => clearTimeout(lp)));
  $('#filters').addEventListener('contextmenu', (e) => { const fc = e.target.closest('[data-fld]'); if (fc) { e.preventDefault(); Folders.edit(fc.dataset.fld); } });
  $('#chat-list').addEventListener('click', (e) => { const b = e.target.closest('[data-fedit]'); if (b) { e.stopImmediatePropagation(); Folders.edit(b.dataset.fedit); } }, true);
  const baseRCL17 = renderChatList;
  renderChatList = function () { baseRCL17(); Folders.apply(); };
  const baseCM17 = chatMenu;
  chatMenu = function (chatId, x, y) { baseCM17(chatId, x, y); const el = $('#ctx'); el.insertAdjacentHTML('beforeend', `<button data-a17f="1">📁 ${esc(t('fld_add'))}</button>`); el.querySelector('[data-a17f]').onclick = (ev) => { ev.stopPropagation(); el.classList.add('hidden'); Folders.addChat(chatId); }; };
}

/* ---------- joylashuv: manzil bilan va jonli (15/30/50 daqiqa) ---------- */
const LiveLoc = {
  act: new Map(), // msgId -> {until, watch, lastSent, last}
  key: () => 'birga_live_' + (S.me?.id || 0),
  persist() { try { store.set(this.key(), JSON.stringify([...this.act.entries()].map(([id, a]) => [id, a.until]))); } catch {} },
  resume() { try { for (const [id, until] of JSON.parse(store.get(this.key()) || '[]')) if (until > Date.now()) this.track(id, until); } catch {} },
  pos(opts = {}) { return new Promise((res, rej) => { if (!navigator.geolocation) return rej(new Error('no')); navigator.geolocation.getCurrentPosition(res, rej, { enableHighAccuracy: true, timeout: 15000, maximumAge: 5000, ...opts }); }); },
  async addr(lat, lng) { try { const r = await api(`/api/map/reverse?lat=${lat}&lon=${lng}`); return r; } catch { return { name: '', addr: '' }; } },
  sheet(chatId = S.current) {
    modal(`<h3>📍 ${esc(t('loc_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="att-sheet"><button class="row-btn" data-lc="now"><span class="ri c2">📍</span><span>${esc(t('loc_now'))}<small>${esc(t('loc_now_sub'))}</small></span></button>
      <div class="loc-live"><div class="ll-h"><span class="ri c7">🔴</span><span><b>${esc(t('loc_live'))}</b><small>${esc(t('loc_live_sub'))}</small></span></div><div class="ll-btns">${[15, 30, 50].map((n) => `<button data-lc="${n}">${esc(tf('loc_min', { n }))}</button>`).join('')}</div></div>
      <button class="row-btn" data-lc="map"><span class="ri c3">🗺</span><span>${esc(t('loc_map'))}</span></button></div><p class="muted loc-note" id="loc-note"></p>`);
    $('#modal-card').onclick = async (e) => {
      const b = e.target.closest('[data-lc]'); if (!b) return; const k = b.dataset.lc;
      if (k === 'map') { closeModal(); return MapView.open(); }
      $('#loc-note').textContent = t('loc_getting'); b.disabled = true;
      let p; try { p = await this.pos(); } catch { $('#loc-note').textContent = t('loc_denied'); b.disabled = false; return; }
      const { latitude: lat, longitude: lng, accuracy } = p.coords; const a = await this.addr(lat, lng);
      const loc = { lat, lng, name: a.name || '', addr: a.addr || '', acc: Math.round(accuracy || 0) };
      if (k !== 'now') loc.liveMin = +k;
      try { const m = await emitSend({ chatId, type: 'location', meta: { loc } }); closeModal(); if (k !== 'now' && m?.meta?.loc?.live) { this.track(m.id, m.meta.loc.live); toast('🔴 ' + t('loc_live'), 2500); } }
      catch (er) { $('#loc-note').textContent = er.message; b.disabled = false; }
    };
  },
  track(id, until) {
    if (this.act.has(id)) return;
    const a = { until, lastSent: 0, last: null, watch: null };
    this.act.set(id, a); this.persist();
    const send = async (p, force) => {
      if (Date.now() > a.until) return this.stop(id, true);
      const { latitude: lat, longitude: lng, accuracy } = p.coords;
      const moved = !a.last || Math.hypot((lat - a.last[0]) * 111e3, (lng - a.last[1]) * 111e3 * Math.cos(lat * Math.PI / 180)) > 15;
      if (!force && Date.now() - a.lastSent < (moved ? 8000 : 30000)) return;
      a.lastSent = Date.now(); a.last = [lat, lng];
      let addr; if (moved && (!a.addrAt || Date.now() - a.addrAt > 60e3)) { a.addrAt = Date.now(); addr = (await this.addr(lat, lng)).addr; }
      emitAck('loc:update', { id, lat, lng, acc: accuracy, ...(addr ? { addr } : {}) }).catch((e) => { if (e.code === 'ended' || e.code === 'forbidden') this.stop(id, true); });
    };
    if (navigator.geolocation) a.watch = navigator.geolocation.watchPosition((p) => send(p), () => {}, { enableHighAccuracy: true, maximumAge: 5000, timeout: 30000 });
    a.timer = setInterval(() => { if (Date.now() > a.until) return this.stop(id, true); this.pos({ maximumAge: 10000 }).then((p) => send(p, true)).catch(() => {}); }, 45000);
  },
  stop(id, silent) {
    const a = this.act.get(id); if (a) { if (a.watch != null) navigator.geolocation.clearWatch(a.watch); clearInterval(a.timer); this.act.delete(id); this.persist(); }
    if (!silent) emitAck('loc:update', { id, lat: 0, lng: 0, stop: 1 }).catch(() => {});
  },
};
{
  const baseLoc = locMsgHTML;
  locMsgHTML = function (m, attrs, reply, metaHtml) {
    const l = m.meta?.loc || {};
    if (!l.live) return baseLoc(m, attrs, reply, metaHtml);
    const left = Math.ceil((l.live - Date.now()) / 60e3); const on = left > 0;
    const mine = m.sender_id === S.me.id;
    const st = on ? tf('loc_live_on', { n: left }) : t('loc_live_off');
    const tm = l.upd ? tf('loc_upd', { t: fmtTime(l.upd) }) : '';
    return `<div ${attrs}><div class="bubble">${reply}<div class="locbox live${on ? ' on' : ''}" data-loc="${l.lat},${l.lng}"><div class="lic">${on ? '<span class="pulse"></span>' : ''}${icon('pinpt')}</div>
      <div style="min-width:0"><b class="ll-st">${esc(st)}</b>${l.addr ? `<small>${esc(l.addr)}</small>` : ''}<small class="ll-t">${esc(tm)}${on ? ' · ' + esc(t('loc_live_note')) : ''}</small><u>${esc(t('open_map'))} ›</u></div></div>
      ${mine && on ? `<button class="ll-stop" data-llstop="${m.id}">⏹ ${esc(t('loc_stop'))}</button>` : ''}${metaHtml}</div></div>`;
  };
}
$('#messages').addEventListener('click', (e) => { const b = e.target.closest('[data-llstop]'); if (!b) return; e.stopImmediatePropagation(); LiveLoc.stop(+b.dataset.llstop); }, true);
setInterval(() => { if (S.current && (S.msgs.get(S.current) || []).some((m) => m.meta?.loc?.live && m.meta.loc.live > Date.now() - 70e3)) renderMessages(); }, 60e3);

/* ---------- Guruh qo'ng'irog'i (jonli, 10 kishigacha) ---------- */
const GCall = {
  chatId: null, pcs: new Map(), local: null, mic: true, cam: false, facing: 'user', ice: null, live: new Map(), started: 0, timer: null,
  async iceServers() { if (this.ice) return this.ice; try { this.ice = (await api('/api/ice')).iceServers; } catch { this.ice = [{ urls: 'stun:stun.l.google.com:19302' }]; } setTimeout(() => (this.ice = null), 30 * 60e3); return this.ice; },
  async start(chatId, video) {
    if (this.chatId || Call.active) return;
    const st = this.live.get(chatId);
    if (!st?.active && !confirm(t('gc_q'))) return;
    try { const r = await emitAck('gcall:start', { chatId, video }); } catch (e) { return toast(e.message); }
    this.join(chatId, video);
  },
  async join(chatId, video) {
    if (this.chatId) return; this.ring(null);
    if (!navigator.mediaDevices?.getUserMedia) return toast(t('need_https'), 3500);
    try { this.local = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }, video: video ? { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 360 }, frameRate: { ideal: 20, max: 24 } } : false }); }
    catch { try { this.local = await navigator.mediaDevices.getUserMedia({ audio: true }); video = false; } catch { return toast(t('call_failed'), 3500); } }
    this.cam = !!video; this.mic = true; this.chatId = chatId;
    let r; try { r = await emitAck('gcall:join', { chatId }); } catch (e) { this.cleanup(); return toast(e.code === 'full' ? t('gc_full') : e.code === 'ended' ? t('gc_ended') : e.message); }
    this.started = r.started || Date.now(); this.ui(); this.tile(S.me.id, this.local, true);
    for (const peer of r.peers) this.connect(peer, true);
    this.timer = setInterval(() => this.tick(), 1000); this.tick();
    Speaker?.attach?.();
  },
  async connect(peer, initiator) {
    if (this.pcs.has(peer)) return this.pcs.get(peer);
    const pc = new RTCPeerConnection({ iceServers: await this.iceServers(), bundlePolicy: 'max-bundle' });
    const st = { pc, polite: S.me.id > peer, making: false, ignore: false, q: [] }; this.pcs.set(peer, st);
    this.local.getTracks().forEach((tr) => pc.addTrack(tr, this.local));
    pc.onicecandidate = (e) => e.candidate && S.socket.emit('gcall:signal', { chatId: this.chatId, to: peer, data: { cand: e.candidate } });
    pc.ontrack = (e) => this.tile(peer, e.streams[0] || new MediaStream([e.track]));
    pc.onnegotiationneeded = async () => { try { st.making = true; await pc.setLocalDescription(); S.socket.emit('gcall:signal', { chatId: this.chatId, to: peer, data: { desc: pc.localDescription } }); } catch {} finally { st.making = false; } };
    pc.onconnectionstatechange = () => {
      const s = pc.connectionState; this.tileState(peer, s);
      if (s === 'failed') { try { pc.setConfiguration({ iceServers: this.ice || [], iceTransportPolicy: 'relay' }); pc.restartIce(); } catch {} }
      if (s === 'disconnected') setTimeout(() => { if (pc.connectionState === 'disconnected') try { pc.restartIce(); } catch {} }, 3000);
    };
    return st;
  },
  async onSignal({ chatId, from, data }) {
    if (chatId !== this.chatId) return;
    const st = this.pcs.get(from) || (await this.connect(from, false)); const pc = st.pc;
    try {
      if (data.desc) {
        const collision = data.desc.type === 'offer' && (st.making || pc.signalingState !== 'stable');
        st.ignore = !st.polite && collision; if (st.ignore) return;
        await pc.setRemoteDescription(data.desc);
        if (data.desc.type === 'offer') { await pc.setLocalDescription(); S.socket.emit('gcall:signal', { chatId, to: from, data: { desc: pc.localDescription } }); }
        st.q.forEach((c) => pc.addIceCandidate(c).catch(() => {})); st.q = [];
      } else if (data.cand) { if (pc.remoteDescription) await pc.addIceCandidate(data.cand).catch(() => {}); else st.q.push(data.cand); }
    } catch (e) { console.warn('gcall', e); }
  },
  drop(uid) { const st = this.pcs.get(uid); if (st) { try { st.pc.close(); } catch {} this.pcs.delete(uid); } $(`#gc-grid [data-gu="${uid}"]`)?.remove(); this.layout(); },
  leave() { if (!this.chatId) return; S.socket?.emit('gcall:leave', { chatId: this.chatId }); this.cleanup(); },
  cleanup() {
    this.pcs.forEach((st) => { try { st.pc.close(); } catch {} }); this.pcs.clear();
    this.local?.getTracks().forEach((tr) => tr.stop()); this.local = null; this.chatId = null; clearInterval(this.timer);
    $('#gcall')?.remove(); document.documentElement.classList.remove('in-gcall');
  },
  ui() {
    const c = S.chats.get(this.chatId);
    $('#gcall')?.remove();
    document.body.insertAdjacentHTML('beforeend', `<div class="gcall" id="gcall"><header><div><b>${esc(chatTitle(c))}</b><small id="gc-time">00:00</small></div><span class="gc-n" id="gc-n"></span></header>
      <div class="gc-grid" id="gc-grid"></div>
      <footer><button data-g="mic" class="on">${icon('mic')}</button><button data-g="cam" class="${this.cam ? 'on' : ''}">${icon('video')}</button><button data-g="flip">🔄</button><button data-g="spk">🔊</button><button data-g="leave" class="end">${icon('phone')}</button></footer></div>`);
    document.documentElement.classList.add('in-gcall');
    $('#gcall footer').onclick = async (e) => {
      const b = e.target.closest('[data-g]'); if (!b) return; const k = b.dataset.g;
      if (k === 'leave') return this.leave();
      if (k === 'mic') { this.mic = !this.mic; this.local.getAudioTracks().forEach((x) => (x.enabled = this.mic)); b.classList.toggle('on', this.mic); }
      if (k === 'cam') await this.toggleCam(b);
      if (k === 'flip') await this.flip();
      if (k === 'spk') { try { Speaker.toggle?.(); } catch {} b.classList.toggle('on'); }
      S.socket.emit('gcall:media', { chatId: this.chatId, mic: this.mic, cam: this.cam });
    };
  },
  async toggleCam(b) {
    let vt = this.local.getVideoTracks()[0];
    if (!vt) {
      try { const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: this.facing, width: { ideal: 640 }, height: { ideal: 360 }, frameRate: { ideal: 20, max: 24 } } }); vt = s.getVideoTracks()[0]; this.local.addTrack(vt); this.pcs.forEach((st) => st.pc.addTrack(vt, this.local)); }
      catch { return toast(t('call_failed')); }
      this.cam = true;
    } else { this.cam = !vt.enabled; vt.enabled = this.cam; }
    b.classList.toggle('on', this.cam); this.tile(S.me.id, this.local, true);
  },
  async flip() {
    const vt = this.local.getVideoTracks()[0]; if (!vt) return;
    this.facing = this.facing === 'user' ? 'environment' : 'user';
    try { const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: this.facing, width: { ideal: 640 }, height: { ideal: 360 } } }); const nt = s.getVideoTracks()[0];
      this.pcs.forEach((st) => st.pc.getSenders().find((x) => x.track?.kind === 'video')?.replaceTrack(nt)); this.local.removeTrack(vt); vt.stop(); this.local.addTrack(nt); this.tile(S.me.id, this.local, true); } catch {}
  },
  tile(uid, stream, me) {
    const grid = $('#gc-grid'); if (!grid) return;
    let el = grid.querySelector(`[data-gu="${uid}"]`);
    const u = uid === S.me.id ? S.me : S.users.get(uid) || { id: uid, name: '…' };
    if (!el) { grid.insertAdjacentHTML('beforeend', `<div class="gc-tile" data-gu="${uid}"><video autoplay playsinline ${me ? 'muted' : ''}></video><div class="gc-av">${avatar({ ...u, online: false }, 'xl')}</div><span class="gc-name">${esc(me ? t('you') : u.name || '')}<i class="gc-st"></i></span></div>`); el = grid.querySelector(`[data-gu="${uid}"]`); }
    const v = el.querySelector('video'); if (v.srcObject !== stream) { v.srcObject = stream; v.play().catch(() => {}); }
    const hasV = stream.getVideoTracks().some((x) => x.enabled && x.readyState === 'live' && !x.muted);
    el.classList.toggle('vid', hasV); stream.getVideoTracks().forEach((x) => { x.onunmute = x.onmute = () => this.tile(uid, stream, me); });
    if (!me) { let a = el.querySelector('audio'); if (!a) { a = document.createElement('audio'); a.autoplay = true; el.appendChild(a); } if (a.srcObject !== stream) { a.srcObject = stream; a.play().catch(() => {}); } }
    this.layout();
  },
  tileState(uid, s) { const el = $(`#gc-grid [data-gu="${uid}"] .gc-st`); if (el) el.textContent = s === 'connected' ? '' : ' · …'; },
  layout() { const g = $('#gc-grid'); if (!g) return; const n = g.children.length; g.dataset.n = Math.min(n, 10); const nEl = $('#gc-n'); if (nEl) nEl.textContent = tf('gc_n', { n }); if (n === 1) { if (!g.querySelector('.gc-wait')) g.insertAdjacentHTML('beforeend', `<p class="gc-wait">${esc(t('gc_waiting'))}</p>`); } else g.querySelector('.gc-wait')?.remove(); },
  tick() { const s = Math.floor((Date.now() - this.started) / 1000); const el = $('#gc-time'); if (el) el.textContent = `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; },
  ring(ev) {
    $('#gc-ring')?.remove(); Ring.stop?.();
    if (!ev) return;
    if (this.chatId || Call.active) return;
    const c = S.chats.get(ev.chatId);
    document.body.insertAdjacentHTML('beforeend', `<div class="gc-ring" id="gc-ring">${chatAvatar(c || { type: 'group', title: ev.title }, 'sm')}<div><b>${esc(ev.title || chatTitle(c))}</b><small>${esc(tf('gc_ring', { n: ev.name || '' }))}</small></div><button class="gr-no">${esc(t('gc_decline'))}</button><button class="gr-yes">${icon(ev.video ? 'video' : 'phone')} ${esc(t('gc_join'))}</button></div>`);
    Ring.play?.('in').catch?.(() => {});
    const done = () => { $('#gc-ring')?.remove(); Ring.stop?.(); };
    $('#gc-ring .gr-no').onclick = done;
    $('#gc-ring .gr-yes').onclick = () => { done(); this.join(ev.chatId, ev.video); };
    setTimeout(done, 40000);
  },
  banner() {
    const c = S.chats.get(S.current); let b = $('#gc-banner');
    const st = c?.type === 'group' && this.live.get(c.id);
    if (!st?.active || this.chatId === c.id) { b?.remove(); return; }
    if (!b) { $('#chat-head').insertAdjacentHTML('afterend', `<button class="gc-banner" id="gc-banner"></button>`); b = $('#gc-banner'); }
    b.innerHTML = `<span>${esc(tf('gc_banner', { n: st.count }))}</span><b>${esc(t('gc_join'))}</b>`;
    b.onclick = () => this.join(c.id, st.video);
  },
};
{
  // guruhda qo'ng'iroq tugmalari — guruh qo'ng'irog'i
  const wrapBtn = (sel, video) => { const b = $(sel); const base = b.onclick; b.onclick = (e) => { const c = S.chats.get(S.current); if (c?.type === 'group') return GCall.start(c.id, video); return base?.call(b, e); }; };
  wrapBtn('#btn-audio-call', false); wrapBtn('#btn-video-call', true);
  const baseOC17 = openChat;
  openChat = async function (id, ...rest) {
    const r = await baseOC17(id, ...rest); const c = S.chats.get(id);
    if (c?.type === 'group') { $('#btn-audio-call').classList.remove('hidden'); $('#btn-video-call').classList.remove('hidden'); emitAck('gcall:state', { chatId: id }).then((st) => { GCall.live.set(id, st); GCall.banner(); }).catch(() => {}); }
    else $('#gc-banner')?.remove();
    Pins.idx = 0; Pins.load(id);
    return r;
  };
  // guruh qo'ng'irog'i xabari
  const baseMI17 = msgInner;
  msgInner = function (m, c, tail, gap) {
    if (m.type !== 'call' || !m.meta?.group || m.deleted) {
      if (m.type === 'sticker' && (m.meta?.sk || m.meta?.su) && !m.deleted) {
        const src = m.meta.su || Stk.src(m.meta.sk); const out = m.sender_id === S.me.id;
        return `<div class="msg ${out ? 'out' : 'in'}${gap ? ' gap' : ''}" data-id="${m.id || ''}"${m.tempId && !m.id ? ` data-tmp="${m.tempId}"` : ''}><div class="sticker-wrap"><img class="sticker bstk" src="${esc(src)}" alt="${esc(m.meta.e || '')}" loading="lazy"><span class="meta stk">${fmtTime(m.created_at)}<span class="tk">${ticksFor(m, c)}</span></span></div></div>`;
      }
      return baseMI17(m, c, tail, gap);
    }
    const live = m.meta.status === 'live'; const out = m.sender_id === S.me.id;
    const who = out ? t('you') : S.users.get(m.sender_id)?.name || '';
    return `<div class="msg ${out ? 'out' : 'in'}${gap ? ' gap' : ''}" data-id="${m.id}"><div class="bubble"><div class="callbox gcb"><div class="ci">${icon(m.meta.video ? 'video' : 'phone')}</div>
      <div><b>${esc(live ? t('gc_live') : t('gc_ended'))}</b><span>${esc(who)}${live ? '' : ' · ' + fmtDur(m.duration || 0)}</span></div>${live ? `<button class="gcb-join" data-gjoin="${m.chat_id}" data-gv="${m.meta.video ? 1 : 0}">${esc(t('gc_join'))}</button>` : ''}</div><span class="meta">${fmtTime(m.created_at)}</span></div></div>`;
  };
}
$('#messages').addEventListener('click', (e) => { const b = e.target.closest('[data-gjoin]'); if (!b) return; e.stopImmediatePropagation(); GCall.join(+b.dataset.gjoin, b.dataset.gv === '1'); }, true);

/* ---------- Qo'ng'iroqlar tarixi ---------- */
const Calls = {
  async render() {
    const box = $('#calls-body'); if (!box) return;
    box.innerHTML = `<p class="empty-note">…</p>`;
    let r; try { r = await api('/api/calls'); } catch (e) { box.innerHTML = `<p class="empty-note">${esc(e.message)}</p>`; return; }
    const L = r.calls; if (!L.length) { box.innerHTML = `<p class="empty-note">📞<br>${esc(t('calls_empty'))}</p>`; return; }
    const day = new Date().toDateString();
    const today = L.filter((c) => new Date(c.at).toDateString() === day);
    const total = L.reduce((s, c) => s + (c.status === 'answered' || c.group ? c.duration : 0), 0);
    const per = new Map(); for (const c of L) { if (!c.peer || c.status !== 'answered') continue; const p = per.get(c.peer.id) || { u: c.peer, s: 0, n: 0 }; p.s += c.duration; p.n++; per.set(c.peer.id, p); }
    const top = [...per.values()].sort((a, b) => b.s - a.s).slice(0, 5);
    const hm = (s) => (s >= 3600 ? `${Math.floor(s / 3600)} soat ${Math.floor((s % 3600) / 60)} daq` : s >= 60 ? `${Math.floor(s / 60)} daq ${s % 60} s` : `${s} s`);
    const row = (c) => {
      const missed = !c.out && !c.group && c.status !== 'answered'; const name = c.peer ? S.users.get(c.peer.id)?.name || c.peer.name : c.chat?.title;
      const sub = c.group ? `${t('gc_ended')} · ${fmtDur(c.duration)}` : c.status === 'answered' ? `${t(c.out ? 'calls_out' : 'calls_in')} · ${fmtDur(c.duration)}` : c.out ? (c.status === 'rejected' ? t('rejected') : t('no_answer')) : t('missed');
      const d = new Date(c.at); const when = d.toDateString() === day ? fmtTime(c.at) : d.toLocaleDateString(locTag(), { day: 'numeric', month: 'short' }) + ' ' + fmtTime(c.at);
      return `<div class="cl-row" data-chat="${c.chatId}">${c.peer ? avatar({ ...c.peer, online: false }, 'sm') : chatAvatar({ ...c.chat }, 'sm')}<div class="cl-t"><b class="${missed ? 'missed' : ''}">${esc(name || '')}</b><small><span class="cl-dir ${missed ? 'missed' : c.out ? 'out' : 'in'}">${c.out ? '↗' : '↙'}</span> ${esc(sub)}</small></div><span class="cl-when">${esc(when)}</span>${c.peer ? `<button class="cl-call" data-cpeer="${c.peer.id}" data-cv="${c.video ? 1 : 0}">${icon(c.video ? 'video' : 'phone')}</button>` : ''}</div>`;
    };
    box.innerHTML = `<div class="cl-sum"><div><b>${today.length}</b><small>${esc(t('calls_today'))}</small></div><div><b>${esc(hm(total))}</b><small>${esc(t('calls_total'))}</small></div><div><b>${L.filter((c) => !c.out && !c.group && c.status !== 'answered').length}</b><small>${esc(t('calls_missed'))}</small></div></div>
      ${top.length ? `<h4 class="cl-h">${esc(t('calls_top'))}</h4><div class="cl-top">${top.map((p) => `<button data-cpeer="${p.u.id}" data-cv="0" class="cl-tp">${avatar({ ...p.u, online: false }, 'sm')}<b>${esc((S.users.get(p.u.id)?.name || p.u.name || '').split(' ')[0])}</b><small>${esc(hm(p.s))}</small></button>`).join('')}</div>` : ''}
      <h4 class="cl-h">${esc(tf('calls_n', { n: L.length }))}</h4>${L.map(row).join('')}`;
  },
};
{
  $('.sidebar #pane-settings')?.insertAdjacentHTML('beforebegin', `<section class="pane hidden" id="pane-calls"><header class="pane-head"><h2 data-t17="calls"></h2></header><div class="scroll" id="calls-body"></div></section>`);
  $('#bottom-nav [data-tab="chats"]')?.insertAdjacentHTML('afterend', `<button data-tab="calls"><span class="nb">${icon('phone')}</span><span data-t17="calls"></span></button>`);
  const show = () => { $$('.sidebar .pane').forEach((p) => p.classList.toggle('hidden', p.id !== 'pane-calls')); $$('#bottom-nav [data-tab]').forEach((b) => b.classList.toggle('on', b.dataset.tab === 'calls')); TAB = 'calls'; try { Reels.pause?.(); } catch {} Calls.render(); };
  const inner = setTab, innerRaw = setTab.raw;
  setTab = function (name) { if (name === 'calls') { if (TAB !== 'calls') pushOverlay('tab:' + TAB); show(); return; } $('#pane-calls')?.classList.add('hidden'); return inner(name); };
  setTab.raw = (name) => { if (name === 'calls') return show(); $('#pane-calls')?.classList.add('hidden'); return innerRaw ? innerRaw(name) : inner(name); };
  $('#calls-body').addEventListener('click', async (e) => {
    const cb = e.target.closest('[data-cpeer]');
    if (cb) { const u = S.users.get(+cb.dataset.cpeer) || { id: +cb.dataset.cpeer }; return Call.start(u, cb.dataset.cv === '1'); }
    const r = e.target.closest('[data-chat]'); if (r) { setTab('chats'); openChat(+r.dataset.chat); }
  });
}

/* ---------- Stikerlar: Birga to'plami (o'z personajimiz) + o'zim yasagan stikerlar ---------- */
const Stk = {
  pack: [
    ['salom', 'Salom!', '#22C55E', 'wave'], ['rahmat', 'Rahmat!', '#EC4899', 'heart'], ['zor', 'Zo‘r!', '#F59E0B', 'thumb'], ['kulgi', 'Ha-ha-ha!', '#F97316', 'laugh'],
    ['sevaman', 'Sevaman', '#EF4444', 'love'], ['xafa', 'Xafa bo‘ldim', '#3B82F6', 'sad'], ['jahl', 'Jahlim chiqdi!', '#DC2626', 'angry'], ['uyqu', 'Uxlayman…', '#6366F1', 'sleep'],
    ['choy', 'Choy ichamizmi?', '#14B8A6', 'tea'], ['tabrik', 'Tabriklayman!', '#A855F7', 'party'], ['xayr', 'Xayr!', '#0EA5E9', 'wave2'], ['mayli', 'Mayli', '#10B981', 'ok'],
    ['nima', 'Nima?!', '#F59E0B', 'shock'], ['kutyapman', 'Kutyapman…', '#64748B', 'wait'], ['kechir', 'Kechirasiz', '#8B5CF6', 'sorry'], ['qoyil', 'Qoyil!', '#EAB308', 'star'],
  ],
  cache: new Map(),
  svg([id, text, col, kind]) {
    const eyes = { laugh: '<path d="M88 112q12-12 24 0M144 112q12-12 24 0" stroke="#1E1B4B" stroke-width="7" fill="none" stroke-linecap="round"/>', love: '<path d="M100 104c-8-12-26-2-14 12l14 12 14-12c12-14-6-24-14-12zM156 104c-8-12-26-2-14 12l14 12 14-12c12-14-6-24-14-12z" fill="#EF4444"/>',
      sleep: '<path d="M86 112h28M142 112h28" stroke="#1E1B4B" stroke-width="7" stroke-linecap="round"/>', angry: '<path d="M84 96l26 10M172 96l-26 10" stroke="#1E1B4B" stroke-width="7" stroke-linecap="round"/><circle cx="100" cy="116" r="9" fill="#1E1B4B"/><circle cx="156" cy="116" r="9" fill="#1E1B4B"/>',
      shock: '<circle cx="100" cy="110" r="16" fill="#fff"/><circle cx="156" cy="110" r="16" fill="#fff"/><circle cx="100" cy="112" r="7" fill="#1E1B4B"/><circle cx="156" cy="112" r="7" fill="#1E1B4B"/>', star: '<path d="M100 98l4 9 10 1-8 6 3 10-9-6-9 6 3-10-8-6 10-1z M156 98l4 9 10 1-8 6 3 10-9-6-9 6 3-10-8-6 10-1z" fill="#FDE047" stroke="#B45309" stroke-width="2"/>' }[kind]
      || '<ellipse cx="100" cy="112" rx="13" ry="16" fill="#fff"/><ellipse cx="156" cy="112" rx="13" ry="16" fill="#fff"/><circle cx="103" cy="115" r="7" fill="#1E1B4B"/><circle cx="159" cy="115" r="7" fill="#1E1B4B"/><circle cx="106" cy="111" r="2.5" fill="#fff"/><circle cx="162" cy="111" r="2.5" fill="#fff"/>';
    const mouth = { sad: '<path d="M110 152q18-14 36 0" stroke="#1E1B4B" stroke-width="7" fill="none" stroke-linecap="round"/>', angry: '<path d="M108 154q20-10 40 0" stroke="#1E1B4B" stroke-width="7" fill="none" stroke-linecap="round"/>', shock: '<ellipse cx="128" cy="152" rx="11" ry="14" fill="#1E1B4B"/>',
      sleep: '<ellipse cx="128" cy="150" rx="8" ry="6" fill="#1E1B4B"/>', laugh: '<path d="M104 138h48q-4 28-24 28t-24-28z" fill="#1E1B4B"/><path d="M114 154q14 10 28 0" fill="#F472B6"/>', wait: '<path d="M114 148h28" stroke="#1E1B4B" stroke-width="7" stroke-linecap="round"/>' }[kind]
      || '<path d="M106 140q22 22 44 0" stroke="#1E1B4B" stroke-width="7" fill="none" stroke-linecap="round"/>';
    const extra = { wave: '<g transform="rotate(-20 200 90)"><rect x="186" y="60" width="26" height="46" rx="13" fill="url(#g)"/><circle cx="199" cy="58" r="15" fill="url(#g)"/></g><path d="M222 40q8 8 4 18M232 30q12 12 6 28" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/>', wave2: '<g transform="rotate(20 56 90)"><circle cx="56" cy="58" r="15" fill="url(#g)"/><rect x="43" y="60" width="26" height="46" rx="13" fill="url(#g)"/></g>',
      heart: '<path d="M200 70c-10-16-36-4-20 16l20 18 20-18c16-20-10-32-20-16z" fill="#EF4444" stroke="#fff" stroke-width="5"/>', thumb: '<g transform="translate(184 64)"><rect x="0" y="18" width="40" height="34" rx="10" fill="#FCD34D" stroke="#fff" stroke-width="4"/><rect x="10" y="-6" width="16" height="30" rx="8" fill="#FCD34D" stroke="#fff" stroke-width="4"/></g>',
      sad: '<path d="M88 132q-4 12 4 16q8-4 4-16l-4-8z" fill="#60A5FA"/>', angry: '<path d="M196 50l10 10M206 50l-10 10M214 64l10 10M224 64l-10 10" stroke="#EF4444" stroke-width="6" stroke-linecap="round"/>',
      sleep: '<text x="188" y="70" font-size="30" font-weight="900" fill="#fff" stroke="#6366F1" stroke-width="3" paint-order="stroke" font-family="Arial Black, Arial">Z</text><text x="212" y="44" font-size="22" font-weight="900" fill="#fff" stroke="#6366F1" stroke-width="3" paint-order="stroke" font-family="Arial Black, Arial">z</text>',
      tea: '<g transform="translate(176 120)"><path d="M0 0h44v26q0 18-22 18t-22-18z" fill="#fff" stroke="#14B8A6" stroke-width="5"/><path d="M44 8q16 0 12 14t-12 6" fill="none" stroke="#14B8A6" stroke-width="5"/><path d="M12-10q4-8 0-14M28-10q4-8 0-14" stroke="#94A3B8" stroke-width="4" fill="none" stroke-linecap="round"/></g>',
      party: '<path d="M96 52l32-44 32 44z" fill="#F472B6" stroke="#fff" stroke-width="5"/><circle cx="128" cy="8" r="9" fill="#FDE047"/><circle cx="58" cy="54" r="6" fill="#22C55E"/><circle cx="206" cy="40" r="6" fill="#3B82F6"/><rect x="214" y="80" width="10" height="10" fill="#F59E0B" transform="rotate(30 219 85)"/>',
      ok: '<circle cx="206" cy="86" r="20" fill="none" stroke="#FCD34D" stroke-width="9"/>', love: '<path d="M206 46c-6-10-22-2-12 10l12 10 12-10c10-12-6-20-12-10z" fill="#EF4444"/>', shock: '<path d="M206 40v30M206 82v4" stroke="#F59E0B" stroke-width="9" stroke-linecap="round"/>',
      wait: '<g transform="translate(186 50)"><circle cx="20" cy="20" r="22" fill="#fff" stroke="#64748B" stroke-width="5"/><path d="M20 8v13l9 6" stroke="#64748B" stroke-width="5" fill="none" stroke-linecap="round"/></g>', sorry: '<path d="M60 118q-14-6-10-20M196 118q14-6 10-20" stroke="#fff" stroke-width="6" fill="none" stroke-linecap="round"/>',
      star: '<path d="M206 36l7 15 17 2-12 11 3 17-15-8-15 8 3-17-12-11 17-2z" fill="#FDE047" stroke="#fff" stroke-width="4"/>' }[kind] || '';
    const blush = kind === 'angry' || kind === 'sad' ? '' : '<ellipse cx="80" cy="136" rx="11" ry="7" fill="#F9A8D4" opacity=".75"/><ellipse cx="176" cy="136" rx="11" ry="7" fill="#F9A8D4" opacity=".75"/>';
    const fs = text.length > 11 ? 24 : text.length > 8 ? 28 : 34;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#22D3EE"/><stop offset=".55" stop-color="#3B82F6"/><stop offset="1" stop-color="#8B5CF6"/></linearGradient></defs>
      <path d="M128 30c62 0 92 40 92 88s-34 86-92 86-92-38-92-86 30-88 92-88z" fill="url(#g)" stroke="#fff" stroke-width="10"/><path d="M78 56q30-18 70-10" stroke="#fff" stroke-opacity=".45" stroke-width="10" fill="none" stroke-linecap="round"/>
      ${eyes}${blush}${mouth}${extra}
      <text x="128" y="236" text-anchor="middle" font-family="Arial Black, Arial, sans-serif" font-weight="900" font-size="${fs}" fill="${col}" stroke="#fff" stroke-width="9" paint-order="stroke" stroke-linejoin="round">${text.replace(/&/g, '&amp;')}</text></svg>`;
  },
  src(sk) { const id = String(sk || '').split('/')[1]; if (this.cache.has(id)) return this.cache.get(id); const s = this.pack.find((x) => x[0] === id); if (!s) return ''; const u = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(this.svg(s)); this.cache.set(id, u); return u; },
  mine: [],
  async loadMine() { try { this.mine = (await api('/api/stickers/mine')).list || []; } catch {} },
  send(meta) {
    if (!S.current) return;
    const replyTo = S.replyTo?.id; if (replyTo) $('#reply-cancel').click();
    const temp = { tempId: 't' + Date.now(), pending: true, chat_id: S.current, sender_id: S.me.id, type: 'sticker', meta, reply_to: replyTo, created_at: Date.now() };
    pushPending(temp);
    emitSend({ chatId: S.current, type: 'sticker', meta, replyTo }).then((m) => resolvePending(temp, m)).catch(() => { toast(t('not_sent')); dropPending(temp); });
  },
  panelHTML() {
    return `<div class="ep-sec">${esc(t('stk_mine'))}</div><div class="st-grid"><button class="stk-make" data-stkmake="1">＋<small>${esc(t('stk_make'))}</small></button>${this.mine.map((u) => `<button data-su="${esc(u)}"><img class="st-img" src="${esc(u)}" loading="lazy" alt=""></button>`).join('')}</div>
      <div class="ep-sec">${esc(t('stk_birga'))}</div><div class="st-grid">${this.pack.map((s) => `<button data-sk="birga/${s[0]}"><img class="st-img" src="${this.src('birga/' + s[0])}" alt="${esc(s[1])}"></button>`).join('')}</div>`;
  },
  // oq fonni olib tashlash (chetlaridan to'ldirish) + oq kontur
  async cutout(dataUrl) {
    const img = await new Promise((r, j) => { const i = new Image(); i.onload = () => r(i); i.onerror = j; i.src = dataUrl; });
    const N = 512, c = document.createElement('canvas'); c.width = c.height = N; const g = c.getContext('2d'); g.drawImage(img, 0, 0, N, N);
    const d = g.getImageData(0, 0, N, N), px = d.data, seen = new Uint8Array(N * N), q = [];
    const white = (i) => px[i * 4] > 232 && px[i * 4 + 1] > 232 && px[i * 4 + 2] > 232;
    for (let x = 0; x < N; x++) { q.push(x, (N - 1) * N + x); } for (let y = 0; y < N; y++) { q.push(y * N, y * N + N - 1); }
    while (q.length) { const i = q.pop(); if (seen[i] || !white(i)) continue; seen[i] = 1; px[i * 4 + 3] = 0; const x = i % N, y = (i / N) | 0; if (x > 0) q.push(i - 1); if (x < N - 1) q.push(i + 1); if (y > 0) q.push(i - N); if (y < N - 1) q.push(i + N); }
    g.putImageData(d, 0, 0);
    return this.outline(c);
  },
  outline(src, pad = 10) {
    const N = src.width, o = document.createElement('canvas'); o.width = o.height = N; const g = o.getContext('2d');
    const m = document.createElement('canvas'); m.width = m.height = N; const mg = m.getContext('2d'); mg.drawImage(src, 0, 0); mg.globalCompositeOperation = 'source-in'; mg.fillStyle = '#fff'; mg.fillRect(0, 0, N, N);
    g.shadowColor = 'rgba(0,0,0,.25)'; g.shadowBlur = 8;
    for (let a = 0; a < 360; a += 30) g.drawImage(m, Math.cos(a * Math.PI / 180) * pad, Math.sin(a * Math.PI / 180) * pad);
    g.shadowBlur = 0; g.drawImage(src, 0, 0);
    return o;
  },
  fromPhoto(file, shape, caption) {
    return new Promise((res, rej) => {
      const u = URL.createObjectURL(file); const img = new Image();
      img.onload = () => {
        const N = 512, P = 26, c = document.createElement('canvas'); c.width = c.height = N; const g = c.getContext('2d');
        const s = Math.min(img.width, img.height), sx = (img.width - s) / 2, sy = (img.height - s) / 2;
        g.save(); g.beginPath(); if (shape === 'circle') g.arc(N / 2, N / 2, N / 2 - P, 0, 7); else { const x = P, y = P, w = N - 2 * P, h = w, r = 70; g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); } g.clip(); g.drawImage(img, sx, sy, s, s, P, P, N - 2 * P, N - 2 * P); g.restore();
        const out = this.outline(c, 12);
        if (caption) { const og = out.getContext('2d'); og.font = '900 54px Arial Black, Arial, sans-serif'; og.textAlign = 'center'; og.lineJoin = 'round'; og.lineWidth = 14; og.strokeStyle = '#fff'; og.fillStyle = '#1F6BFF'; og.strokeText(caption, N / 2, N - 40); og.fillText(caption, N / 2, N - 40); }
        URL.revokeObjectURL(u); res(out);
      };
      img.onerror = rej; img.src = u;
    });
  },
  async saveCanvas(cv) {
    const blob = await new Promise((r) => cv.toBlob(r, 'image/png')); const file = new File([blob], 'sticker.png', { type: 'image/png' });
    const r = await uploadFile(file, null, 'sticker'); await api('/api/stickers/mine', { body: { url: r.url } }); this.mine.unshift(r.url); return r.url;
  },
  maker() {
    modal(`<h3>✨ ${esc(t('stk_make'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="stk-tabs"><button data-mk="photo" class="on">📷 ${esc(t('stk_from_photo'))}</button><button data-mk="ai">🎨 ${esc(t('stk_from_ai'))}</button></div>
      <div class="stk-pane" data-pane="photo"><input type="file" id="stk-file" accept="image/*" hidden><div class="stk-prev" id="stk-prev"><span>📷</span></div>
        <div class="pin-when stk-shape"><button data-sh="circle" class="on">${esc(t('stk_circle'))}</button><button data-sh="round">${esc(t('stk_round'))}</button></div><input class="pl-in" id="stk-cap" maxlength="18" placeholder="${esc(t('stk_text'))}"></div>
      <div class="stk-pane hidden" data-pane="ai"><input class="pl-in" id="stk-q" maxlength="200" placeholder="${esc(t('stk_prompt'))}"><div class="stk-prev" id="stk-prev2"><span>🎨</span></div></div>
      <p class="pin-err" id="stk-err"></p><button class="btn-primary" id="stk-go">${esc(t('stk_save'))}</button>`);
    let mode = 'photo', shape = 'circle', file = null, aiCanvas = null;
    const prev = async () => { if (!file) return; const cv = await this.fromPhoto(file, shape, $('#stk-cap').value.trim()); $('#stk-prev').innerHTML = ''; cv.className = 'stk-cv'; $('#stk-prev').appendChild(cv); return cv; };
    $('#modal-card .stk-tabs').onclick = (e) => { const b = e.target.closest('[data-mk]'); if (!b) return; mode = b.dataset.mk; $$('#modal-card .stk-tabs button').forEach((x) => x.classList.toggle('on', x === b)); $$('#modal-card .stk-pane').forEach((p) => p.classList.toggle('hidden', p.dataset.pane !== mode)); $('#stk-go').textContent = mode === 'ai' && !aiCanvas ? '🎨 ' + t('ai_t_img') : t('stk_save'); };
    $('#stk-prev').onclick = () => $('#stk-file').click();
    $('#stk-file').onchange = (e) => { file = e.target.files[0]; prev(); };
    $('#modal-card .stk-shape').onclick = (e) => { const b = e.target.closest('[data-sh]'); if (!b) return; shape = b.dataset.sh; $$('#modal-card .stk-shape button').forEach((x) => x.classList.toggle('on', x === b)); prev(); };
    $('#stk-cap').oninput = () => { clearTimeout(this.ct); this.ct = setTimeout(prev, 250); };
    $('#stk-go').onclick = async () => {
      const btn = $('#stk-go'); $('#stk-err').textContent = '';
      try {
        if (mode === 'photo') { if (!file) return $('#stk-file').click(); btn.disabled = true; const cv = await prev(); await this.saveCanvas(cv); }
        else {
          if (!aiCanvas) { const q = $('#stk-q').value.trim(); if (!q) return $('#stk-q').focus(); btn.disabled = true; $('#stk-prev2').innerHTML = `<span class="ai-drawing">🎨 ${esc(t('stk_drawing'))}</span>`;
            const r = await api('/api/ai/sticker', { body: { prompt: q } }); aiCanvas = await this.cutout(r.data); aiCanvas.className = 'stk-cv'; $('#stk-prev2').innerHTML = ''; $('#stk-prev2').appendChild(aiCanvas); btn.disabled = false; btn.textContent = t('stk_save'); return; }
          btn.disabled = true; await this.saveCanvas(aiCanvas);
        }
        closeModal(); toast(t('stk_saved')); if (P.open) openPanel('stickers');
      } catch (e) { $('#stk-err').textContent = e.status === 429 ? t('ai_limit') : t('stk_err'); btn.disabled = false; if (mode === 'ai' && !aiCanvas) $('#stk-prev2').innerHTML = '<span>🎨</span>'; }
    };
  },
};
{
  const baseOP = openPanel;
  openPanel = async function (tab) {
    await baseOP(tab);
    if (P.tab === 'stickers') { if (!Stk.loaded) { Stk.loaded = true; await Stk.loadMine(); } $('#ep-body').insertAdjacentHTML('afterbegin', Stk.panelHTML()); }
  };
  $('#ep-body').addEventListener('click', (e) => {
    const mk = e.target.closest('[data-stkmake]'), sk = e.target.closest('[data-sk]'), su = e.target.closest('[data-su]');
    if (!mk && !sk && !su) return; e.stopImmediatePropagation();
    if (mk) return Stk.maker();
    if (sk) { Stk.send({ e: '🙂', sk: sk.dataset.sk }); closePanel(); }
    if (su) { Stk.send({ e: '🖼', su: su.dataset.su }); closePanel(); }
  }, true);
  // o'z stikerini bosib turish — o'chirish
  let lp; $('#ep-body').addEventListener('pointerdown', (e) => { const su = e.target.closest('[data-su]'); if (!su) return; lp = setTimeout(async () => { if (!confirm(t('stk_del') + '?')) return; await api('/api/stickers/mine', { body: { url: su.dataset.su, remove: 1 } }).catch(() => {}); Stk.mine = Stk.mine.filter((x) => x !== su.dataset.su); openPanel('stickers'); }, 650); });
  ['pointerup', 'pointerleave'].forEach((ev) => $('#ep-body').addEventListener(ev, () => clearTimeout(lp)));
}

/* ---------- Hudud va ob-havo ---------- */
const WX = {
  data: null,
  CITIES: [['Toshkent', 41.311, 69.279], ['Andijon', 40.783, 72.344], ['Namangan', 40.998, 71.672], ['Farg‘ona', 40.389, 71.783], ['Samarqand', 39.654, 66.976], ['Buxoro', 39.768, 64.455], ['Navoiy', 40.103, 65.374],
    ['Qarshi', 38.861, 65.789], ['Termiz', 37.224, 67.278], ['Jizzax', 40.116, 67.842], ['Guliston', 40.49, 68.785], ['Nukus', 42.46, 59.61], ['Urganch', 41.55, 60.631], ['Nurafshon', 41.04, 69.36], ['Qo‘qon', 40.529, 70.943], ['Chirchiq', 41.469, 69.582]],
  ico(code, day = true) { const c = Number(code); return c === 0 ? (day ? '☀️' : '🌙') : c <= 2 ? (day ? '🌤' : '☁️') : c === 3 ? '☁️' : c <= 48 ? '🌫' : c <= 57 ? '🌦' : c <= 67 ? '🌧' : c <= 77 ? '🌨' : c <= 82 ? '🌧' : c <= 86 ? '🌨' : '⛈'; },
  desc(code) {
    const c = Number(code); const L = LANG === 'ru' ? 1 : LANG === 'en' ? 2 : 0;
    const d = [[0, 'Ochiq osmon', 'Ясно', 'Clear'], [2, 'Qisman bulutli', 'Переменная облачность', 'Partly cloudy'], [3, 'Bulutli', 'Пасмурно', 'Overcast'], [48, 'Tuman', 'Туман', 'Fog'], [57, 'Mayda yomg‘ir', 'Морось', 'Drizzle'], [67, 'Yomg‘ir', 'Дождь', 'Rain'], [77, 'Qor', 'Снег', 'Snow'], [82, 'Jala', 'Ливень', 'Showers'], [86, 'Qor yog‘ishi', 'Снегопад', 'Snow showers'], [99, 'Momaqaldiroq', 'Гроза', 'Thunderstorm']];
    return (d.find((x) => c <= x[0]) || d[d.length - 1])[1 + L];
  },
  chip() {
    let b = $('#wx-chip'); const top = $('#btn-new-top'); if (!top) return;
    if (!b) { top.insertAdjacentHTML('beforebegin', `<button class="wx-chip" id="wx-chip"></button>`); b = $('#wx-chip'); b.onclick = () => (S.me?.region ? this.open() : this.pick()); }
    const d = this.data;
    b.innerHTML = d?.cur ? `<span>${this.ico(d.cur.code, d.cur.day)}</span><b>${Math.round(d.cur.t)}°</b>` : `<span>🌤</span>`;
    b.title = d?.region?.name || t('wx_title');
  },
  async load() { if (!S.me?.region) { this.chip(); return; } try { this.data = await api('/api/weather'); } catch { this.data = null; } this.chip(); this.settingsRow(); },
  async set(name, lat, lon) { try { const r = await api('/api/profile/region', { body: { name, lat, lon } }); S.me = { ...S.me, region: r.region }; closeModal(); await this.load(); this.open(); } catch (e) { toast(e.message); } },
  pick() {
    store.set('birga_wx_asked', '1');
    modal(`<h3>📍 ${esc(t('wx_region'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('wx_region_sub'))}</p>
      <button class="btn-ghost14" id="wx-my">📍 ${esc(t('wx_my'))}</button>
      <div class="wx-cities">${this.CITIES.map(([n, la, lo]) => `<button data-c="${esc(n)}|${la}|${lo}" class="${S.me?.region?.name === n ? 'on' : ''}">${esc(n)}</button>`).join('')}</div>
      <input class="pl-in" id="wx-q" placeholder="🔍 ${esc(t('wx_search'))}"><div class="wx-res" id="wx-res"></div>`);
    $('#modal-card .wx-cities').onclick = (e) => { const b = e.target.closest('[data-c]'); if (!b) return; const [n, la, lo] = b.dataset.c.split('|'); this.set(n, +la, +lo); };
    $('#wx-my').onclick = async () => { $('#wx-my').disabled = true; try { const p = await LiveLoc.pos({ enableHighAccuracy: false }); const a = await LiveLoc.addr(p.coords.latitude, p.coords.longitude); const nm = (a.addr || '').split(',').map((x) => x.trim()).filter(Boolean).slice(-3, -2)[0] || a.name || 'Mening hududim'; this.set(nm, p.coords.latitude, p.coords.longitude); } catch { toast(t('loc_denied')); $('#wx-my').disabled = false; } };
    let tm; $('#wx-q').oninput = (e) => { clearTimeout(tm); const q = e.target.value.trim(); if (q.length < 2) { $('#wx-res').innerHTML = ''; return; } tm = setTimeout(async () => { const l = await api('/api/map/search?q=' + encodeURIComponent(q)).catch(() => []); $('#wx-res').innerHTML = (l || []).slice(0, 6).map((p) => `<button data-c="${esc(p.name || q)}|${p.lat}|${p.lng}"><b>${esc(p.name || q)}</b><small>${esc(p.addr || '')}</small></button>`).join(''); }, 400); };
    $('#wx-res').onclick = (e) => { const b = e.target.closest('[data-c]'); if (!b) return; const [n, la, lo] = b.dataset.c.split('|'); this.set(n, +la, +lo); };
  },
  async open() {
    if (!S.me?.region) return this.pick();
    if (!this.data || Date.now() - (this.data.at || 0) > 15 * 60e3) await this.load();
    const d = this.data;
    if (!d?.cur) { modal(`<h3>🌤 ${esc(t('wx_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="empty-note">${esc(t('wx_err'))}</p><button class="btn-ghost14" id="wx-ch">📍 ${esc(t('wx_change'))}</button>`); $('#wx-ch').onclick = () => this.pick(); return; }
    const dn = (s) => new Date(s).toLocaleDateString(locTag(), { weekday: 'short' });
    modal(`<h3>🌤 ${esc(d.region.name)} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="wx-now"><span class="wx-big">${this.ico(d.cur.code, d.cur.day)}</span><div><b>${Math.round(d.cur.t)}°C</b><span>${esc(this.desc(d.cur.code))}</span></div></div>
      <div class="wx-grid"><div><small>${esc(t('wx_feels'))}</small><b>${Math.round(d.cur.feels)}°</b></div><div><small>${esc(t('wx_hum'))}</small><b>${d.cur.hum}%</b></div><div><small>${esc(t('wx_wind'))}</small><b>${Math.round(d.cur.wind)} ${esc(t('wx_ms'))}</b></div></div>
      <div class="wx-days">${d.days.map((x, i) => `<div><small>${i ? esc(dn(x.d)) : esc(t('calls_today'))}</small><span>${this.ico(x.code)}</span><b>${Math.round(x.max)}° <i>${Math.round(x.min)}°</i></b>${x.rain != null ? `<small>💧${x.rain}%</small>` : ''}</div>`).join('')}</div>
      <button class="btn-ghost14" id="wx-ch">📍 ${esc(t('wx_change'))}</button><p class="tiny muted" style="text-align:center">Open-Meteo</p>`);
    $('#wx-ch').onclick = () => this.pick();
  },
  settingsRow() {
    let r = $('#set-wx'); const g = $('#set-pin')?.parentElement; if (!g) return;
    if (!r) { g.insertAdjacentHTML('afterbegin', `<button class="row-btn" id="set-wx"><span class="ri c2">🌤</span><span><span>${esc(t('wx_title'))}</span><small id="set-wx-v"></small></span></button>`); r = $('#set-wx'); r.onclick = () => this.open(); }
    const d = this.data; $('#set-wx-v').textContent = S.me?.region ? `${S.me.region.name}${d?.cur ? ` · ${this.ico(d.cur.code, d.cur.day)} ${Math.round(d.cur.t)}°C, ${this.desc(d.cur.code)}` : ''}` : t('wx_region');
  },
};
{
  const baseUC = UserCount.set.bind(UserCount);
  UserCount.set = function (n) { baseUC(n); WX.chip(); };
  const baseRS17 = renderSettings; renderSettings = function () { baseRS17(); WX.settingsRow(); $$('[data-t17]').forEach((x) => (x.textContent = t(x.dataset.t17))); };
  setInterval(() => { if (S.me?.region && !document.hidden) WX.load(); }, 20 * 60e3);
}

/* ---------- Qo'ng'iroq sifati: xorijiy aloqalar uchun ---------- */
{
  Call.getMedia = function (video) {
    return navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      video: video ? { facingMode: this.facing || 'user', width: { ideal: 960 }, height: { ideal: 540 }, frameRate: { ideal: 24, max: 30 } } : false,
    });
  };
  const baseRestart = Call.iceRestart.bind(Call);
  Call.iceRestart = function () {
    // 2-urinishdan keyin faqat TURN (relay) orqali — xorijiy operatorlar va qattiq NAT orqasida ham ulanadi
    if ((this.restarts || 0) >= 1 && this.pc && !this.relayOnly) { try { const cfg = this.pc.getConfiguration(); this.pc.setConfiguration({ ...cfg, iceTransportPolicy: 'relay' }); this.relayOnly = true; } catch {} }
    return baseRestart();
  };
  const baseReset = Call.reset?.bind(Call); if (baseReset) Call.reset = function () { this.relayOnly = false; return baseReset(); };
  // ulanish bo'lgach — tarmoqqa mos bitreyt (sekin xalqaro kanallarda qotib qolmasligi uchun)
  setInterval(async () => {
    const pc = Call.pc; if (!pc || pc.connectionState !== 'connected' || Call._tuned === pc) return; Call._tuned = pc;
    for (const s of pc.getSenders()) { if (!s.track) continue; try { const p = s.getParameters(); p.encodings = p.encodings?.length ? p.encodings : [{}]; if (s.track.kind === 'video') { p.encodings[0].maxBitrate = 900000; p.degradationPreference = 'balanced'; } else p.encodings[0].maxBitrate = 48000; await s.setParameters(p); } catch {} }
  }, 3000);
}

/* ---------- biriktirish menyusiga joylashuv ---------- */
{
  const base = $('#btn-attach').onclick;
  $('#btn-attach').onclick = (e) => {
    base(e);
    const sheet = $('#modal-card .att-sheet'); if (!sheet) return;
    sheet.querySelector('[data-at="poll"]')?.insertAdjacentHTML('afterend', `<button class="row-btn" data-at17="loc"><span class="ri c7">📍</span><span>${esc(t('att_loc'))}<small>${esc(t('att_loc_sub'))}</small></span></button>`);
    sheet.querySelector('[data-at17="loc"]').addEventListener('click', (ev) => { ev.stopPropagation(); closeModal(); setTimeout(() => LiveLoc.sheet(), 60); });
  };
}

/* ---------- socket hodisalari va ishga tushirish ---------- */
{
  const baseCS17 = connectSocket;
  connectSocket = async function () {
    await baseCS17();
    const s = S.socket; if (!s) return;
    s.on('chat:pins', ({ chatId, pins }) => { Pins.list.set(chatId, pins); if (chatId === S.current) Pins.paint(); });
    s.on('loc:moved', ({ id, chatId, loc }) => { const m = findMsg(id, chatId); if (m) { m.meta = { ...(m.meta || {}), loc }; if (chatId === S.current) renderMessages(); } });
    s.on('gcall:ring', (ev) => GCall.ring(ev));
    s.on('gcall:update', (st) => { GCall.live.set(st.chatId, st); if (st.chatId === S.current) GCall.banner(); if (!st.active && $('#gc-ring')) GCall.ring(null); });
    s.on('gcall:joined', ({ chatId, uid }) => { if (chatId === GCall.chatId) GCall.tile(uid, new MediaStream()); });
    s.on('gcall:left', ({ chatId, uid }) => { if (chatId === GCall.chatId) GCall.drop(uid); });
    s.on('gcall:signal', (p) => GCall.onSignal(p));
    s.on('connect', () => { if (GCall.chatId) emitAck('gcall:join', { chatId: GCall.chatId }).catch(() => GCall.cleanup()); });
  };
  const baseLA17 = loadAliases; let started = false;
  loadAliases = async function () {
    await baseLA17();
    if (started) return; started = true;
    Folders.load(); LiveLoc.resume(); WX.load();
    if (!S.me?.region && !store.get('birga_wx_asked') && !navigator.webdriver) setTimeout(() => { if (!$('#modal').classList.contains('hidden') || Lock.locked) return; WX.pick(); }, 4000);
  };
  $$('[data-t17]').forEach((x) => (x.textContent = t(x.dataset.t17)));
}

document.head.insertAdjacentHTML('beforeend', `<style>
.stt-btn { margin-left: 6px; height: 26px; min-width: 30px; padding: 0 6px; border-radius: 13px; background: rgba(127,127,127,.18); font-weight: 800; font-size: 12px; color: inherit; flex: none; }
.round-msg + .stt-btn { display: block; margin: 4px auto 0; }
.x-box { margin-top: 6px; display: flex; flex-direction: column; gap: 6px; } .x-stt, .x-tr { position: relative; font-size: 14px; line-height: 1.45; padding: 7px 10px; border-radius: 10px; background: rgba(127,127,127,.12); word-break: break-word; }
.msg.out .x-stt, .msg.out .x-tr { background: rgba(255,255,255,.18); } .x-tr small { display: block; font-size: 11px; font-weight: 800; opacity: .75; margin-bottom: 2px; } .x-wait { opacity: .7; } .x-close { position: absolute; right: 4px; top: 2px; font-size: 12px; opacity: .6; padding: 2px 4px; }
.tr-langs { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; } .tr-langs button { display: flex; align-items: center; gap: 10px; padding: 14px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.1)); font-size: 15px; } .tr-langs button span { font-size: 24px; } .tr-langs button.on { box-shadow: inset 0 0 0 2px var(--blue, #1F6BFF); }
.pin-bar { display: flex; align-items: center; gap: 10px; padding: 6px 12px; background: var(--panel, #fff); border-bottom: 1px solid var(--line, rgba(127,127,127,.15)); cursor: pointer; position: relative; z-index: 2; }
.pb-lines { display: flex; flex-direction: column; gap: 2px; height: 34px; justify-content: center; } .pb-lines i { width: 3px; flex: 1; max-height: 34px; border-radius: 2px; background: rgba(31,107,255,.3); } .pb-lines i.on { background: var(--blue, #1F6BFF); }
.pb-t { flex: 1; min-width: 0; display: flex; flex-direction: column; } .pb-t b { font-size: 13px; color: var(--blue, #1F6BFF); } .pb-t span { font-size: 13.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .pb-x { width: 30px; height: 30px; color: var(--muted); }
#filters { overflow-x: auto; scrollbar-width: none; flex-wrap: nowrap; } #filters::-webkit-scrollbar { display: none; } #filters .chip { flex: none; white-space: nowrap; } .fld-add { font-weight: 800; }
.fld-empty { list-style: none; text-align: center; padding: 30px 16px; color: var(--muted); display: flex; flex-direction: column; gap: 8px; align-items: center; }
.fld-h { margin: 12px 0 6px; font-size: 13px; } .fld-sugg { display: flex; flex-wrap: wrap; gap: 6px; } .fld-sugg button, .fld-pick button { padding: 8px 12px; border-radius: 16px; background: var(--panel-2, rgba(127,127,127,.1)); font-weight: 600; font-size: 13.5px; }
.fld-name { display: flex; gap: 8px; margin-top: 12px; } .fld-name button { width: 44px; height: 44px; border-radius: 12px; font-size: 22px; background: var(--panel-2, rgba(127,127,127,.1)); flex: none; } .fld-name .pl-in { margin: 0; }
.fld-emos { display: grid; grid-template-columns: repeat(6, 1fr); gap: 6px; margin-top: 8px; } .fld-emos button { height: 40px; font-size: 22px; border-radius: 10px; background: var(--panel-2, rgba(127,127,127,.1)); }
.fld-types { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; } .fld-types label { display: flex; align-items: center; gap: 6px; font-size: 14px; }
.fld-chats { max-height: 32vh; overflow: auto; display: flex; flex-direction: column; gap: 2px; margin-bottom: 12px; } .fld-chats label { display: flex; align-items: center; gap: 10px; padding: 6px; border-radius: 10px; } .fld-chats b { flex: 1; font-size: 14px; } .fld-chats input { width: 20px; height: 20px; }
.fld-del { display: block; width: 100%; margin-top: 10px; text-align: center; color: #EF4444; } .fld-pick { display: flex; flex-direction: column; gap: 6px; } .fld-pick button { text-align: left; padding: 12px; border-radius: 12px; } .fld-pick button.on { box-shadow: inset 0 0 0 2px var(--blue, #1F6BFF); }
.loc-live { padding: 10px; border-radius: 14px; background: rgba(239,68,68,.08); } .ll-h { display: flex; align-items: center; gap: 12px; } .ll-h span:last-child { display: flex; flex-direction: column; } .ll-h small { color: var(--muted); font-size: 12.5px; }
.ll-btns { display: flex; gap: 8px; margin-top: 10px; } .ll-btns button { flex: 1; padding: 10px 0; border-radius: 12px; background: #EF4444; color: #fff; font-weight: 800; font-size: 13.5px; } .ll-btns button:disabled { opacity: .5; } .loc-note { text-align: center; font-size: 13px; min-height: 18px; }
.locbox.live .lic { position: relative; } .locbox.live.on .lic { background: #EF4444; } .pulse { position: absolute; inset: -4px; border-radius: 50%; border: 3px solid #EF4444; animation: llp 1.6s infinite; } @keyframes llp { 0% { transform: scale(.8); opacity: 1; } 100% { transform: scale(1.6); opacity: 0; } }
.ll-st { color: #EF4444; } .locbox:not(.on) .ll-st { color: var(--muted); } .ll-t { opacity: .75; font-size: 11.5px !important; } .ll-stop { margin-top: 6px; width: 100%; padding: 7px; border-radius: 10px; background: rgba(239,68,68,.15); color: #EF4444; font-weight: 800; font-size: 13px; }
.gcall { position: fixed; inset: 0; z-index: 60; background: #0B1220; color: #fff; display: flex; flex-direction: column; }
.gcall header { display: flex; align-items: center; justify-content: space-between; padding: calc(12px + env(safe-area-inset-top)) 16px 8px; } .gcall header div { display: flex; flex-direction: column; } .gcall header small { opacity: .7; } .gc-n { font-size: 13px; opacity: .8; }
.gc-grid { flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 6px; padding: 6px; overflow-y: auto; align-content: center; } .gc-grid[data-n="1"], .gc-grid[data-n="2"] { grid-template-columns: 1fr; }
.gc-tile { position: relative; aspect-ratio: 3 / 4; border-radius: 16px; overflow: hidden; background: #1E293B; display: grid; place-items: center; } .gc-grid[data-n="2"] .gc-tile { aspect-ratio: 16 / 10; }
.gc-tile video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: 0; } .gc-tile.vid video { opacity: 1; } .gc-tile.vid .gc-av { display: none; } .gc-tile audio { display: none; }
.gc-name { position: absolute; left: 8px; bottom: 8px; font-size: 12.5px; font-weight: 700; background: rgba(0,0,0,.45); padding: 3px 8px; border-radius: 10px; } .gc-wait { grid-column: 1 / -1; text-align: center; opacity: .7; }
.gcall footer { display: flex; justify-content: center; gap: 14px; padding: 12px 12px calc(16px + env(safe-area-inset-bottom)); } .gcall footer button { width: 56px; height: 56px; border-radius: 50%; background: rgba(255,255,255,.12); color: #fff; display: grid; place-items: center; font-size: 22px; }
.gcall footer button.on { background: rgba(255,255,255,.3); } .gcall footer button svg { width: 24px; height: 24px; } .gcall footer .end { background: #EF4444; } .gcall footer .end svg { transform: rotate(135deg); }
.gc-ring { position: fixed; left: 10px; right: 10px; top: calc(10px + env(safe-area-inset-top)); z-index: 61; display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 18px; background: #0B1220; color: #fff; box-shadow: 0 10px 30px rgba(0,0,0,.35); animation: pop .25s; }
.gc-ring > div { flex: 1; min-width: 0; display: flex; flex-direction: column; } .gc-ring small { opacity: .8; } .gc-ring button { padding: 9px 12px; border-radius: 14px; font-weight: 800; font-size: 13px; display: flex; gap: 6px; align-items: center; } .gr-no { background: rgba(255,255,255,.15); color: #fff; } .gr-yes { background: #22C55E; color: #fff; } .gr-yes svg { width: 16px; height: 16px; }
.gc-banner { display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 9px 14px; background: #22C55E; color: #fff; font-weight: 700; font-size: 13.5px; position: relative; z-index: 2; } .gc-banner b { background: rgba(255,255,255,.25); padding: 4px 12px; border-radius: 12px; }
.gcb { align-items: center; } .gcb-join { margin-left: auto; padding: 7px 14px; border-radius: 14px; background: #22C55E; color: #fff; font-weight: 800; font-size: 13px; }
.cl-sum { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 8px 12px; } .cl-sum div { padding: 12px 8px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.08)); text-align: center; display: flex; flex-direction: column; } .cl-sum b { font-size: 17px; } .cl-sum small { color: var(--muted); font-size: 12px; }
.cl-h { margin: 14px 16px 6px; font-size: 14px; color: var(--muted); } .cl-top { display: flex; gap: 8px; overflow-x: auto; padding: 0 12px 4px; } .cl-tp { display: flex; flex-direction: column; align-items: center; gap: 2px; min-width: 76px; padding: 8px 4px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.08)); } .cl-tp b { font-size: 13px; } .cl-tp small { font-size: 11px; color: var(--muted); }
.cl-row { display: flex; align-items: center; gap: 10px; padding: 8px 14px; cursor: pointer; } .cl-row:active { background: rgba(127,127,127,.08); } .cl-t { flex: 1; min-width: 0; display: flex; flex-direction: column; } .cl-t b.missed { color: #EF4444; } .cl-t small { color: var(--muted); font-size: 12.5px; }
.cl-dir { font-weight: 900; } .cl-dir.in { color: #22C55E; } .cl-dir.out { color: var(--blue, #1F6BFF); } .cl-dir.missed { color: #EF4444; } .cl-when { font-size: 12px; color: var(--muted); } .cl-call { width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; color: var(--blue, #1F6BFF); background: rgba(31,107,255,.1); } .cl-call svg { width: 18px; height: 18px; }
.stk-make { display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 26px; font-weight: 800; color: var(--blue, #1F6BFF); border: 2px dashed rgba(31,107,255,.4) !important; border-radius: 14px; } .stk-make small { font-size: 10px; text-align: center; }
img.sticker.bstk { width: 160px; height: 160px; object-fit: contain; }
.stk-tabs { display: flex; gap: 6px; margin-bottom: 10px; } .stk-tabs button { flex: 1; padding: 10px 6px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.1)); font-weight: 700; font-size: 13px; } .stk-tabs button.on { background: var(--grad, #1F6BFF); color: #fff; }
.stk-prev { width: 200px; height: 200px; margin: 0 auto 10px; border-radius: 20px; display: grid; place-items: center; background: repeating-conic-gradient(rgba(127,127,127,.12) 0 25%, transparent 0 50%) 0 0/20px 20px; cursor: pointer; font-size: 40px; overflow: hidden; } .stk-cv { width: 100%; height: 100%; }
.wx-chip { display: flex; align-items: center; gap: 4px; height: 36px; padding: 0 10px; border-radius: 18px; background: rgba(31,107,255,.1); color: var(--text); font-weight: 800; font-size: 14px; margin-right: 6px; } .wx-chip span { font-size: 17px; }
.wx-cities { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin: 10px 0; } .wx-cities button { padding: 9px 4px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.1)); font-weight: 600; font-size: 13px; } .wx-cities button.on { background: var(--grad, #1F6BFF); color: #fff; }
.wx-res { display: flex; flex-direction: column; gap: 4px; } .wx-res button { text-align: left; padding: 8px 10px; border-radius: 10px; background: var(--panel-2, rgba(127,127,127,.08)); display: flex; flex-direction: column; } .wx-res small { color: var(--muted); font-size: 12px; }
.wx-now { display: flex; align-items: center; gap: 16px; margin: 6px 0 12px; } .wx-big { font-size: 64px; } .wx-now div { display: flex; flex-direction: column; } .wx-now b { font-size: 40px; line-height: 1; } .wx-now span { color: var(--muted); }
.wx-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 12px; } .wx-grid div, .wx-days div { padding: 10px 6px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.08)); text-align: center; display: flex; flex-direction: column; gap: 2px; }
.wx-grid small, .wx-days small { color: var(--muted); font-size: 12px; } .wx-days { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 12px; } .wx-days span { font-size: 24px; } .wx-days b { font-size: 14px; } .wx-days i { color: var(--muted); font-style: normal; font-weight: 500; }
</style>`);


/* ======================= v18: haqiqiy email kodi + majburiy xavfsizlik kodi, qurilmalar, shriftlar, ovozlar, Birga ilovasi (brauzersiz) ======================= */
const IS_NATIVE = !!window.BirgaNative || /BirgaApp\//.test(navigator.userAgent);
if (IS_NATIVE) { try { store.set('birga_in_app', '1'); } catch {} document.documentElement.classList.add('native-app'); }
try {
  Object.assign(I18N.uz, { dev_code_email: 'Email xizmati hozir band — kod shu yerda:', auth_how: 'Kirish 2 bosqichdan iborat:', auth_s1: 'Emailingizga 5 xonali kod yuboriladi (Spam / Promotions papkasini ham tekshiring).', auth_s2: 'Keyin o‘zingiz o‘ylab topgan xavfsizlik kodini kiritasiz — bu emailni kim yozsa ham, shu kodni bilmasdan akkauntga kira olmaydi.',
    code_how: 'Emailingizga kelgan 5 xonali kodni kiriting. Xat kelmasa — Spam papkasini tekshiring yoki 1 daqiqadan keyin qayta yuboring.', tf_must_t: 'Xavfsizlik kodini o‘rnating', tf_must: 'Akkauntingizni himoyalash uchun o‘zingiz uchun xavfsizlik kodi o‘ylab toping. Har safar yangi qurilmadan kirishda emaildagi koddan keyin shu kod so‘raladi — emailingizni bilgan begona odam ham kira olmaydi. Kodni hech kimga aytmang!',
    dv_title: 'Qurilmalar', dv_sub: 'Akkauntingiz ochiq turgan qurilmalar', dv_this: 'Shu qurilma', dv_online: 'onlayn', dv_last: 'oxirgi faollik {t}', dv_out: 'Chiqarish', dv_out_q: 'Shu qurilmadan akkauntdan chiqarilsinmi?', dv_out_all: 'Boshqa barcha qurilmalardan chiqish', dv_out_all_q: 'Boshqa barcha qurilmalardagi kirishlar yopilsinmi?', dv_done: 'Qurilma chiqarildi', dv_reg: 'Ro‘yxatdan o‘tilgan', dv_reg_unknown: 'Ro‘yxatdan o‘tish joyi ma’lum emas', dv_n: '{n} ta qurilma', dv_unknown_place: 'Joylashuv aniqlanmadi', dv_since: 'kirgan: {t}',
    fn_title: 'Yozishma shrifti', fn_sub: 'Tanlagan shriftingizda yozasiz — xabarlaringiz suhbatdoshingizga ham shu shriftda ko‘rinadi', fn_default: 'Standart', fn_sample: 'Salom! Birga’da yozishamiz 😊', fn_saved: 'Shrift tanlandi',
    snd_title: 'Ovozlar', snd_sub: 'Qo‘ng‘iroq va xabar ovozlari', snd_in: 'Kiruvchi qo‘ng‘iroq', snd_out: 'Chiquvchi qo‘ng‘iroq signali', snd_msg: 'Xabar ovozi', snd_off: 'Ovozsiz', snd_saved: 'Saqlandi', snd_stop: 'To‘xtatish',
    nat_bg: 'Ilova yopiq bo‘lsa ham xabarlar', nat_bg_sub: 'Birga ilovasi fonda ulanib turadi va yangi xabar hamda qo‘ng‘iroqlar haqida darhol xabar beradi' });
  Object.assign(I18N.ru, { dev_code_email: 'Почтовый сервис сейчас занят — код здесь:', auth_how: 'Вход в 2 шага:', auth_s1: 'На вашу почту придёт 5-значный код (проверьте и папку «Спам»).', auth_s2: 'Затем вы вводите свой код безопасности — даже зная ваш email, без этого кода никто не войдёт в аккаунт.',
    code_how: 'Введите 5-значный код из письма. Если письма нет — проверьте «Спам» или отправьте код снова через минуту.', tf_must_t: 'Установите код безопасности', tf_must: 'Придумайте личный код безопасности. При каждом входе с нового устройства после кода из email будет запрашиваться этот код — посторонний, знающий ваш email, не войдёт. Никому его не сообщайте!',
    dv_title: 'Устройства', dv_sub: 'Устройства, на которых открыт ваш аккаунт', dv_this: 'Это устройство', dv_online: 'в сети', dv_last: 'был(а) {t}', dv_out: 'Завершить', dv_out_q: 'Выйти из аккаунта на этом устройстве?', dv_out_all: 'Выйти на всех других устройствах', dv_out_all_q: 'Завершить все другие сеансы?', dv_done: 'Сеанс завершён', dv_reg: 'Регистрация', dv_reg_unknown: 'Место регистрации неизвестно', dv_n: 'Устройств: {n}', dv_unknown_place: 'Место не определено', dv_since: 'вход: {t}',
    fn_title: 'Шрифт переписки', fn_sub: 'Вы пишете выбранным шрифтом — собеседник тоже видит ваши сообщения этим шрифтом', fn_default: 'Стандартный', fn_sample: 'Привет! Пишем в Birga 😊', fn_saved: 'Шрифт выбран',
    snd_title: 'Звуки', snd_sub: 'Звуки звонков и сообщений', snd_in: 'Входящий звонок', snd_out: 'Сигнал исходящего звонка', snd_msg: 'Звук сообщения', snd_off: 'Без звука', snd_saved: 'Сохранено', snd_stop: 'Стоп',
    nat_bg: 'Сообщения при закрытом приложении', nat_bg_sub: 'Приложение Birga остаётся на связи в фоне и сразу сообщает о новых сообщениях и звонках' });
  Object.assign(I18N.en, { dev_code_email: 'The email service is busy — your code:', auth_how: 'Sign-in takes 2 steps:', auth_s1: 'A 5-digit code is sent to your email (check Spam too).', auth_s2: 'Then you enter your own security code — even someone who knows your email can’t get in without it.',
    code_how: 'Enter the 5-digit code from the email. No email? Check Spam or resend in a minute.', tf_must_t: 'Set your security code', tf_must: 'Create a personal security code. Each time you sign in on a new device it is asked after the email code — a stranger who knows your email can’t get in. Never share it!',
    dv_title: 'Devices', dv_sub: 'Devices where your account is signed in', dv_this: 'This device', dv_online: 'online', dv_last: 'last active {t}', dv_out: 'Sign out', dv_out_q: 'Sign out of this device?', dv_out_all: 'Sign out all other devices', dv_out_all_q: 'End all other sessions?', dv_done: 'Device signed out', dv_reg: 'Registered', dv_reg_unknown: 'Registration place unknown', dv_n: '{n} devices', dv_unknown_place: 'Location unknown', dv_since: 'signed in {t}',
    fn_title: 'Chat font', fn_sub: 'You write in the chosen font — your messages appear in it for others too', fn_default: 'Default', fn_sample: 'Hi! Let’s chat on Birga 😊', fn_saved: 'Font selected',
    snd_title: 'Sounds', snd_sub: 'Call and message sounds', snd_in: 'Incoming call', snd_out: 'Outgoing call tone', snd_msg: 'Message sound', snd_off: 'Silent', snd_saved: 'Saved', snd_stop: 'Stop',
    nat_bg: 'Messages while the app is closed', nat_bg_sub: 'The Birga app stays connected in the background and instantly notifies about new messages and calls' });
} catch {}
const fmtWhen = (ts) => { if (!ts) return '—'; const d = new Date(ts), n = new Date(); return d.toDateString() === n.toDateString() ? fmtTime(ts) : d.toLocaleDateString(locTag(), { day: 'numeric', month: 'short', year: d.getFullYear() !== n.getFullYear() ? 'numeric' : undefined }) + ' ' + fmtTime(ts); };

/* ---------- 1) Kirish: tushuntirish va majburiy xavfsizlik kodi ---------- */
{
  const how = () => `<div class="auth-how"><b>🔐 ${esc(t('auth_how'))}</b><ol><li>${esc(t('auth_s1'))}</li><li>${esc(t('auth_s2'))}</li></ol></div>`;
  const put = () => {
    $('#step-email .auth-how')?.remove(); $('#btn-send-code')?.insertAdjacentHTML('beforebegin', how());
    let c = $('#step-code .code-how'); if (!c) { $('#code-boxes')?.insertAdjacentHTML('beforebegin', `<p class="code-how"></p>`); c = $('#step-code .code-how'); } if (c) c.textContent = t(c.dataset.k || 'code_how');
  };
  put(); setTimeout(put, 600);
  const baseCL18 = changeLang; changeLang = function (...a) { const r = baseCL18(...a); put(); return r; };
}
const Must2FA = {
  check() {
    if (!S.me || S.me.has2fa || $('#tf-must')) return;
    if (navigator.webdriver && !store.get('birga_test_2fa')) return; // avtotestlar uchun
    if (Lock.locked) return setTimeout(() => this.check(), 1500);
    document.body.insertAdjacentHTML('beforeend', `<div class="tf-must" id="tf-must"><div class="tf-card"><div class="tf-ic">🔐</div><h3>${esc(t('tf_must_t'))}</h3><p>${esc(t('tf_must'))}</p>
      <input class="field" id="tfm-new" type="password" maxlength="64" autocomplete="new-password" placeholder="${esc(t('tf_new'))}"><input class="field" id="tfm-rep" type="password" maxlength="64" autocomplete="new-password" placeholder="${esc(t('tf_repeat'))}">
      <input class="field" id="tfm-hint" maxlength="64" autocomplete="off" placeholder="${esc(t('tf_hint'))}"><p class="err" id="tfm-err"></p><button class="btn-primary" id="tfm-go">${esc(t('save'))}</button><p class="tiny muted">${esc(t('tf_forgot'))}</p></div></div>`);
    setTimeout(() => $('#tfm-new')?.focus(), 100);
    $('#tfm-go').onclick = async () => {
      const a = $('#tfm-new').value, b = $('#tfm-rep').value;
      if (a.length < 6) { $('#tfm-err').textContent = t('tf_new'); return; }
      if (a !== b) { $('#tfm-err').textContent = t('tf_mismatch'); return; }
      try { const u = await api('/api/me/2fa', { body: { password: a, hint: $('#tfm-hint').value.trim() } }); S.me = { ...S.me, ...u }; $('#tf-must').remove(); toast(t('tf_set_ok'), 2500); try { renderSettings(); } catch {} }
      catch (e) { $('#tfm-err').textContent = e.message; }
    };
  },
};

/* ---------- 2) Qurilmalar ---------- */
const Devices = {
  async open() {
    modal(`<h3>📱 ${esc(t('dv_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('dv_sub'))}</p><div id="dv-body"><p class="empty-note">…</p></div>`);
    let r; try { r = await api('/api/sessions'); } catch (e) { $('#dv-body').innerHTML = `<p class="empty-note">${esc(e.message)}</p>`; return; }
    const ico = (d) => (/ilovasi/.test(d.app) ? '📲' : /Android|iOS|iPadOS/.test(d.os) ? '📱' : '💻');
    const place = (d) => [d.city, d.country].filter(Boolean).join(', ') || t('dv_unknown_place');
    const row = (d) => { const me = d.id === r.current;
      return `<div class="dv-row${me ? ' me' : ''}"><span class="dv-ic">${ico(d)}</span><div class="dv-t"><b>${esc([d.model, d.os].filter(Boolean).join(' · ') || d.app)}</b><small>${esc(d.app)} · 📍 ${esc(place(d))}</small>
        <small>${me ? `<i class="dv-me">● ${esc(t('dv_this'))}</i>` : d.online ? `<i class="dv-on">● ${esc(t('dv_online'))}</i>` : esc(tf('dv_last', { t: fmtWhen(d.last) }))} · ${esc(tf('dv_since', { t: fmtWhen(d.created) }))}</small></div>${me ? '' : `<button class="dv-out" data-out="${d.id}">${esc(t('dv_out'))}</button>`}</div>`; };
    const reg = r.reg ? `${esc(fmtWhen(r.reg.at))} · ${esc([r.reg.model, r.reg.os].filter(Boolean).join(' · ') || r.reg.app || '')} · 📍 ${esc([r.reg.city, r.reg.country].filter(Boolean).join(', ') || t('dv_unknown_place'))}` : r.created ? `${esc(fmtWhen(r.created))} · ${esc(t('dv_reg_unknown'))}` : esc(t('dv_reg_unknown'));
    $('#dv-body').innerHTML = `<div class="dv-reg"><b>📝 ${esc(t('dv_reg'))}</b><small>${reg}</small></div><h4 class="inv-h">${esc(tf('dv_n', { n: r.list.length }))}</h4>${r.list.map(row).join('')}
      ${r.list.length > 1 ? `<button class="btn-ghost14 dv-all" id="dv-all">🚪 ${esc(t('dv_out_all'))}</button>` : ''}`;
    $('#dv-body').onclick = async (e) => {
      const o = e.target.closest('[data-out]'); const all = e.target.closest('#dv-all');
      if (o && confirm(t('dv_out_q'))) { await api('/api/sessions/revoke', { body: { id: o.dataset.out } }).catch(() => {}); toast(t('dv_done')); this.open(); }
      if (all && confirm(t('dv_out_all_q'))) { await api('/api/sessions/revoke', { body: { others: 1 } }).catch(() => {}); toast(t('dv_done')); this.open(); }
    };
  },
};

/* ---------- 3) Yozishma shriftlari (20 ta) ---------- */
const Fonts = {
  list: [['', 'fn_default', ''], ['inter', 'Inter', 'Inter'], ['roboto', 'Roboto', 'Roboto'], ['montserrat', 'Montserrat', 'Montserrat'], ['nunito', 'Nunito', 'Nunito'], ['rubik', 'Rubik', 'Rubik'], ['exo2', 'Exo 2', 'Exo 2'],
    ['comfortaa', 'Comfortaa', 'Comfortaa'], ['ubuntu', 'Ubuntu', 'Ubuntu'], ['oswald', 'Oswald', 'Oswald'], ['ptserif', 'PT Serif', 'PT Serif'], ['lora', 'Lora', 'Lora'], ['playfair', 'Playfair Display', 'Playfair Display'],
    ['philosopher', 'Philosopher', 'Philosopher'], ['caveat', 'Caveat', 'Caveat'], ['marck', 'Marck Script', 'Marck Script'], ['pacifico', 'Pacifico', 'Pacifico'], ['lobster', 'Lobster', 'Lobster'], ['neucha', 'Neucha', 'Neucha'],
    ['amatic', 'Amatic SC', 'Amatic SC'], ['pixel', 'Press Start 2P', 'Press Start 2P']],
  loaded: new Set(),
  fam(id) { return this.list.find((x) => x[0] === id)?.[2] || ''; },
  load(id) { const f = this.fam(id); if (!f || this.loaded.has(f)) return; this.loaded.add(f); const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(f).replace(/%20/g, '+')}:wght@400;700&display=swap`; if (/Press Start|Pacifico|Lobster|Marck|Neucha|Amatic|Philosopher/.test(f)) l.href = `https://fonts.googleapis.com/css2?family=${f.replace(/ /g, '+')}&display=swap`; document.head.appendChild(l); },
  css(id) { const f = this.fam(id); return f ? `font-family:'${f}',system-ui,sans-serif;${id === 'pixel' ? 'font-size:.78em;line-height:1.7;' : id === 'amatic' ? 'font-size:1.35em;' : id === 'caveat' || id === 'marck' ? 'font-size:1.15em;' : ''}` : ''; },
  mine() { return store.get('birga_font') || ''; },
  apply() { const id = this.mine(); this.load(id); const ta = $('#text'); if (ta) ta.style.cssText = ta.style.cssText.replace(/font-family:[^;]+;?/g, '') + (id ? `font-family:'${this.fam(id)}',system-ui,sans-serif;` : ''); },
  open() {
    this.list.forEach(([id]) => this.load(id));
    const cur = this.mine();
    modal(`<h3>🔤 ${esc(t('fn_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('fn_sub'))}</p>
      <div class="fn-list">${this.list.map(([id, name]) => `<button data-fn="${id}" class="${cur === id ? 'on' : ''}"><small>${esc(id ? name : t(name))}</small><span style="${this.css(id)}">${esc(t('fn_sample'))}</span></button>`).join('')}</div>`);
    $('#modal-card .fn-list').onclick = (e) => { const b = e.target.closest('[data-fn]'); if (!b) return; store.set('birga_font', b.dataset.fn); $$('#modal-card .fn-list button').forEach((x) => x.classList.toggle('on', x === b)); this.apply(); toast(t('fn_saved')); setTimeout(closeModal, 350); };
  },
};
{
  // matnli xabarlarga tanlangan shrift qo'shiladi
  const baseES = emitSend;
  emitSend = function (payload) { const f = Fonts.mine(); if (f && payload?.type === 'text' && !AI_TRIGGER_RE.test(payload.text || '')) payload = { ...payload, meta: { ...(payload.meta || {}), font: f } }; return baseES(payload); };
  const baseMI18 = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI18(m, c, tail, gap);
    const f = m.meta?.font || (m.tempId && !m.id && m.type === 'text' ? Fonts.mine() : '');
    if (!f || m.type !== 'text' || m.deleted || m.meta?.ai) return h;
    Fonts.load(f); return h.replace('<span class="txt">', `<span class="txt" style="${Fonts.css(f)}">`).replace(/class="big-emoji/, `style="${Fonts.css(f)}" class="big-emoji`);
  };
}
const AI_TRIGGER_RE = /^\s*(@ai\b|@yordamchi\b|@birga\s*(ai|yordamchi)\b|\/ai\b)/i;

/* ---------- 4) Ovozlar: qo'ng'iroq va xabar ovozlari (har biridan 10–15 ta) ---------- */
const Sounds = {
  N: { C4: 261.63, D4: 293.66, E4: 329.63, F4: 349.23, G4: 392, A4: 440, B4: 493.88, C5: 523.25, D5: 587.33, E5: 659.25, F5: 698.46, G5: 783.99, A5: 880, B5: 987.77, C6: 1046.5, D6: 1174.66, E6: 1318.5, G6: 1568 },
  // asboblar: ovoz rangi
  inst: {
    bell: (f, x) => Math.exp(-x * 4) * (Math.sin(2 * Math.PI * f * x) + 0.6 * Math.sin(2 * Math.PI * f * 2.76 * x) * Math.exp(-x * 6) + 0.3 * Math.sin(2 * Math.PI * f * 5.4 * x) * Math.exp(-x * 9)),
    marimba: (f, x) => Math.exp(-x * 9) * (Math.sin(2 * Math.PI * f * x) + 0.25 * Math.sin(2 * Math.PI * f * 4 * x) * Math.exp(-x * 25)),
    piano: (f, x) => Math.exp(-x * 3) * (Math.sin(2 * Math.PI * f * x) + 0.45 * Math.sin(4 * Math.PI * f * x) + 0.2 * Math.sin(6 * Math.PI * f * x)) * Math.min(1, x / 0.005),
    retro: (f, x) => (Math.sin(2 * Math.PI * f * x) > 0 ? 0.55 : -0.55) * Math.min(1, x / 0.005) * Math.exp(-x * 1.5),
    flute: (f, x) => Math.min(1, x / 0.06) * (Math.sin(2 * Math.PI * f * x + 0.3 * Math.sin(2 * Math.PI * 5 * x)) + 0.1 * Math.sin(4 * Math.PI * f * x)),
    pluck: (f, x) => Math.exp(-x * 5) * (Math.sin(2 * Math.PI * f * x) + 0.5 * Math.sin(2 * Math.PI * f * 2.01 * x) + 0.3 * Math.sin(2 * Math.PI * f * 3 * x)) * Math.min(1, x / 0.003),
    synth: (f, x) => Math.min(1, x / 0.01) * Math.exp(-x * 2) * Math.tanh(2.2 * (Math.sin(2 * Math.PI * f * x) + 0.5 * Math.sin(2 * Math.PI * f * 1.005 * x))),
    soft: (f, x) => Math.min(1, x / 0.03) * Math.exp(-x * 2.5) * Math.sin(2 * Math.PI * f * x),
  },
  // ohang: [nota, boshlanish (s), davomiylik (s)]
  seq(notes, inst, total, gain = 0.85) {
    const N = this.N, I = this.inst[inst];
    return Ring.wav((x) => { let v = 0; for (const [n, st, d] of notes) { if (x >= st && x < st + d + 0.6) { const f = typeof n === 'number' ? n : N[n]; v += I(f, x - st) * (x < st + d ? 1 : Math.max(0, 1 - (x - st - d) / 0.6)); } } return Math.tanh(v * gain); }, total);
  },
  arp(ns, step, inst, rep = 1, gap = 0.6) { const out = []; let t0 = 0; for (let r = 0; r < rep; r++) { ns.forEach((n, i) => out.push([n, t0 + i * step, step * 1.6])); t0 += ns.length * step + gap; } return [out, inst, t0 + 0.4]; },
  RINGS: null, OUTS: null, MSGS: null,
  defs() {
    if (this.RINGS) return;
    const S2 = this;
    this.RINGS = [
      ['melody', 'Birga melodiyasi', () => S2.seq([['E5', 0, 0.16], ['G5', 0.17, 0.16], ['B5', 0.34, 0.16], ['E6', 0.51, 0.4], ['D6', 0.98, 0.16], ['B5', 1.15, 0.16], ['G5', 1.32, 0.16], ['A5', 1.49, 0.55], ['E5', 2.3, 0.16], ['G5', 2.47, 0.16], ['B5', 2.64, 0.16], ['E6', 2.81, 0.3], ['G6', 3.14, 0.6]], 'marimba', 4.6, 0.75)],
      ['classic', 'Klassik trel', () => Ring.urls.in_base],
      ['marimba', 'Marimba', () => S2.seq(...S2.arp(['E5', 'G5', 'C6', 'G5', 'E5', 'C6'], 0.15, 'marimba', 2, 0.5))],
      ['bells', 'Qo‘ng‘iroqchalar', () => S2.seq(...S2.arp(['C6', 'G5', 'E5', 'G5'], 0.28, 'bell', 2, 0.4))],
      ['piano', 'Pianino', () => S2.seq(...S2.arp(['C5', 'E5', 'G5', 'C6', 'B5', 'G5'], 0.22, 'piano', 2, 0.5))],
      ['retro', 'Retro telefon', () => S2.seq([...[0, 0.08, 0.16, 0.24, 0.32, 0.4, 0.48, 0.56].map((s, i) => [i % 2 ? 'A5' : 'E5', s, 0.07]), ...[1.2, 1.28, 1.36, 1.44, 1.52, 1.6, 1.68, 1.76].map((s, i) => [i % 2 ? 'A5' : 'E5', s, 0.07])], 'retro', 3.2, 0.6)],
      ['flute', 'Nay', () => S2.seq([['G5', 0, 0.35], ['A5', 0.35, 0.2], ['C6', 0.55, 0.5], ['A5', 1.1, 0.3], ['G5', 1.4, 0.6]], 'flute', 2.8, 0.7)],
      ['rise', 'Ko‘tarilish', () => S2.seq(...S2.arp(['C5', 'D5', 'E5', 'G5', 'A5', 'C6', 'E6'], 0.11, 'pluck', 2, 0.5))],
      ['dutor', 'Dutor ohangi', () => S2.seq([['D5', 0, 0.2], ['D5', 0.22, 0.1], ['F5', 0.34, 0.2], ['E5', 0.56, 0.2], ['D5', 0.78, 0.2], ['A4', 1.0, 0.4], ['D5', 1.5, 0.2], ['F5', 1.72, 0.2], ['G5', 1.94, 0.2], ['A5', 2.16, 0.5]], 'pluck', 3.2)],
      ['morning', 'Tong', () => S2.seq([['G4', 0, 0.4], ['C5', 0.4, 0.4], ['E5', 0.8, 0.4], ['G5', 1.2, 0.8], ['E5', 2.1, 0.3], ['G5', 2.4, 0.9]], 'soft', 3.8, 1)],
      ['electro', 'Elektron', () => S2.seq(...S2.arp(['A4', 'A5', 'E5', 'A5', 'C6', 'A5'], 0.12, 'synth', 2, 0.4), 0.7)],
      ['urgent', 'Shoshilinch', () => S2.seq(...S2.arp(['A5', 'E6', 'A5', 'E6'], 0.1, 'retro', 3, 0.25), 0.6)],
      ['harp', 'Arfa', () => S2.seq(...S2.arp(['C5', 'E5', 'G5', 'B5', 'D6', 'G6'], 0.09, 'pluck', 2, 0.7))],
      ['lullaby', 'Mayin ohang', () => S2.seq([['E5', 0, 0.5], ['D5', 0.5, 0.5], ['C5', 1.0, 0.5], ['D5', 1.5, 0.5], ['E5', 2.0, 0.4], ['E5', 2.4, 0.4], ['E5', 2.8, 0.8]], 'bell', 4.2, 0.8)],
      ['cosmic', 'Kosmik', () => S2.seq(...S2.arp(['C6', 'G5', 'D6', 'A5', 'E6', 'B5'], 0.14, 'synth', 2, 0.6), 0.6)],
      ['birga', 'Birga', () => S2.seq([['C5', 0, 0.15], ['E5', 0.15, 0.15], ['G5', 0.3, 0.3], ['E5', 0.7, 0.15], ['G5', 0.85, 0.15], ['C6', 1.0, 0.5], ['G5', 1.7, 0.15], ['C6', 1.85, 0.15], ['E6', 2.0, 0.6]], 'marimba', 3.2)],
    ];
    const pulse = (f, on, off, n, inst = 'soft') => { const out = []; for (let i = 0; i < n; i++) out.push([f, i * (on + off), on]); return [out, inst, n * (on + off) + 0.5]; };
    this.OUTS = [
      ['classic', 'Klassik (tu-tu)', () => Ring.urls.out_base],
      ['euro', 'Yevropa', () => S2.seq(...pulse(425, 0.4, 0.2, 2), 0.5)],
      ['double', 'Ikki karra', () => S2.seq([[400, 0, 0.4], [450, 0, 0.4], [400, 0.6, 0.4], [450, 0.6, 0.4]], 'soft', 3.4, 0.5)],
      ['soft', 'Yumshoq', () => S2.seq([['E5', 0, 0.6], ['C5', 0.7, 0.8]], 'soft', 3.2, 0.5)],
      ['bell', 'Qo‘ng‘iroqcha', () => S2.seq([['G5', 0, 0.3], ['E5', 0.4, 0.4]], 'bell', 3, 0.6)],
      ['marimba', 'Marimba', () => S2.seq(...S2.arp(['C5', 'G5'], 0.2, 'marimba', 1, 2.4))],
      ['beep', 'Qisqa signal', () => S2.seq(...pulse('A5', 0.12, 0.12, 3, 'retro'), 0.4)],
      ['wave', 'To‘lqin', () => Ring.wav((x) => (x < 1.4 ? 0.45 * Math.sin(Math.PI * x / 1.4) * Math.sin(2 * Math.PI * (380 + 60 * Math.sin(2 * Math.PI * 1.5 * x)) * x) : 0), 3.4)],
      ['piano', 'Pianino', () => S2.seq([['C5', 0, 0.3], ['E5', 0.3, 0.3], ['G5', 0.6, 0.6]], 'piano', 3.2, 0.6)],
      ['pluck', 'Tor', () => S2.seq(...S2.arp(['D5', 'A5', 'D6'], 0.15, 'pluck', 1, 2.5))],
    ];
    this.MSGS = [
      ['pop', 'Pop', () => S2.seq([['G5', 0, 0.05], ['C6', 0.06, 0.08]], 'marimba', 0.5)],
      ['ding', 'Ding', () => S2.seq([['E6', 0, 0.2]], 'bell', 0.9)],
      ['chime', 'Chime', () => S2.seq([['C6', 0, 0.1], ['G6', 0.1, 0.25]], 'bell', 0.9)],
      ['note', 'Nota', () => S2.seq([['A5', 0, 0.1], ['E6', 0.12, 0.15]], 'pluck', 0.7)],
      ['bubble', 'Pufak', () => Ring.wav((x) => (x < 0.18 ? 0.6 * Math.sin(2 * Math.PI * (300 + 2200 * x) * x) * Math.exp(-x * 14) : 0), 0.3)],
      ['glass', 'Shisha', () => S2.seq([['G6', 0, 0.3]], 'bell', 1.1, 0.6)],
      ['tik', 'Tik', () => Ring.wav((x) => (x < 0.03 ? Math.sin(2 * Math.PI * 1800 * x) * (1 - x / 0.03) : 0), 0.1)],
      ['twinkle', 'Yulduzcha', () => S2.seq(...S2.arp(['C6', 'E6', 'G6'], 0.07, 'bell', 1, 0.2))],
      ['knock', 'Taqillatish', () => Ring.wav((x) => { const k = (s) => (x >= s && x < s + 0.05 ? Math.sin(2 * Math.PI * 180 * (x - s)) * Math.exp(-(x - s) * 60) : 0); return 0.9 * (k(0) + k(0.14)); }, 0.35)],
      ['duet', 'Duet', () => S2.seq([['E5', 0, 0.12], ['G5', 0.12, 0.12], ['C6', 0.24, 0.2]], 'marimba', 0.8)],
      ['retro', 'Retro', () => S2.seq([['A5', 0, 0.06], ['E6', 0.08, 0.08]], 'retro', 0.4, 0.4)],
      ['soft', 'Mayin', () => S2.seq([['C5', 0, 0.2], ['G5', 0.15, 0.3]], 'soft', 0.9, 0.7)],
      ['harp', 'Arfa', () => S2.seq(...S2.arp(['G5', 'B5', 'D6', 'G6'], 0.05, 'pluck', 1, 0.3))],
      ['classic', 'Klassik', () => 'beep'],
    ];
  },
  cache: new Map(),
  url(kind, id) { this.defs(); const L = kind === 'in' ? this.RINGS : kind === 'out' ? this.OUTS : this.MSGS; const d = L.find((x) => x[0] === id) || L[0]; const k = kind + ':' + d[0]; if (!this.cache.has(k)) this.cache.set(k, d[2]()); return this.cache.get(k); },
  cfg() { try { return { in: 'melody', out: 'soft', msg: 'pop', ...JSON.parse(store.get('birga_sounds') || '{}') }; } catch { return { in: 'melody', out: 'soft', msg: 'pop' }; } },
  set(k, v) { const c = this.cfg(); c[k] = v; store.set('birga_sounds', JSON.stringify(c)); this.applyRing(); },
  applyRing() { Ring.build(); const c = this.cfg(); if (!Ring.urls.in_base) { Ring.urls.in_base = Ring.urls.in; Ring.urls.out_base = Ring.urls.out; } Ring.urls.in = c.in === 'off' ? Ring.wav(() => 0, 1) : this.url('in', c.in); Ring.urls.out = c.out === 'off' ? Ring.wav(() => 0, 1) : this.url('out', c.out); },
  msgEl: null,
  playMsg() {
    const c = this.cfg(); if (c.msg === 'off') return false;
    const u = this.url('msg', c.msg); if (u === 'beep') return false;
    try { this.msgEl = this.msgEl || new Audio(); this.msgEl.src = u; this.msgEl.volume = 0.8; this.msgEl.play().catch(() => {}); } catch {}
    return true;
  },
  prev: null,
  preview(kind, id) {
    try { this.prev?.pause(); } catch {}
    if (id === 'off') return;
    const u = this.url(kind, id); if (u === 'beep') return baseBeep();
    this.prev = new Audio(u); this.prev.play().catch(() => {}); setTimeout(() => { try { this.prev?.pause(); } catch {} }, kind === 'msg' ? 1500 : 4200);
  },
  open() {
    this.defs(); const c = this.cfg();
    const sec = (kind, L, title) => `<h4 class="inv-h">${esc(t(title))}</h4><div class="snd-list" data-kind="${kind}">${L.map(([id, name]) => `<button data-snd="${id}" class="${c[kind] === id ? 'on' : ''}"><span class="snd-pl">▶</span>${esc(name)}</button>`).join('')}<button data-snd="off" class="${c[kind] === 'off' ? 'on' : ''}"><span class="snd-pl">🔇</span>${esc(t('snd_off'))}</button></div>`;
    modal(`<h3>🔊 ${esc(t('snd_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>${sec('in', this.RINGS, 'snd_in')}${sec('out', this.OUTS, 'snd_out')}${sec('msg', this.MSGS, 'snd_msg')}`);
    $('#modal-card').addEventListener('click', (e) => { const b = e.target.closest('[data-snd]'); if (!b) return; const kind = b.closest('[data-kind]').dataset.kind; this.set(kind, b.dataset.snd); b.parentElement.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b)); this.preview(kind, b.dataset.snd); });
    const mo = new MutationObserver(() => { if ($('#modal').classList.contains('hidden')) { try { this.prev?.pause(); } catch {} mo.disconnect(); } }); mo.observe($('#modal'), { attributes: true, attributeFilter: ['class'] });
  },
};
const baseBeep = beep;
beep = function (...a) { if (!a.length && Sounds.playMsg()) return; if (!a.length && Sounds.cfg().msg === 'off') return; return baseBeep(...a); };
{ const baseBuild = Ring.build.bind(Ring); let busy = false; Ring.build = function () { baseBuild(); if (busy) return; busy = true; try { if (!Ring.urls.in_base) { Ring.urls.in_base = Ring.urls.in; Ring.urls.out_base = Ring.urls.out; const c = Sounds.cfg(); if (c.in !== 'classic' || c.out !== 'classic') Sounds.applyRing(); } } finally { busy = false; } }; }

/* ---------- 5) Birga ilovasi (brauzersiz, WebView) bilan bog'lanish ---------- */
const Native = {
  async register() {
    if (!window.BirgaNative || !S.me) return;
    try { const r = await api('/api/native/register', { body: { model: navigator.userAgent.match(/Android [\d.]+; ([^;)]+)/)?.[1] || '' } }); window.BirgaNative.setToken?.(r.token); } catch {}
  },
  async save(href, name, mime) {
    try {
      if (/^https?:/.test(href) && !href.startsWith(location.origin)) { window.BirgaNative.download?.(href, name || '', mime || ''); return; }
      const blob = await fetch(href).then((r) => r.blob());
      const b64 = await new Promise((res) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result).split(',')[1] || ''); fr.readAsDataURL(blob); });
      window.BirgaNative.saveFile?.(name || 'Birga-file', mime || blob.type || 'application/octet-stream', b64);
    } catch (e) { toast(t('net_err')); }
  },
};
if (window.BirgaNative) {
  // yuklab olish: WebView "download" havolalarini o'zi saqlay olmaydi — ilovaga uzatamiz
  document.addEventListener('click', (e) => {
    const a = e.target.closest?.('a[download], a[href^="blob:"]'); if (!a) return;
    e.preventDefault(); e.stopPropagation(); Native.save(a.href, a.getAttribute('download') || '', a.type || '');
  }, true);
  const baseClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () { if (this.hasAttribute('download') || /^blob:/.test(this.href)) return Native.save(this.href, this.getAttribute('download') || '', this.type || ''); return baseClick.call(this); };
  const baseLogout18 = logout;
  logout = async function (silent) { try { window.BirgaNative.clearToken?.(); } catch {} return baseLogout18(silent); };
}
window.birgaOpenChat = (id) => { id = +id; if (S.me && S.chats.has(id)) openChat(id); };
if (IS_NATIVE) document.head.insertAdjacentHTML('beforeend', `<style>#inst-bar, [data-install], #notif-bar { display: none !important; }</style>`);

/* ---------- sozlamalar qatorlari ---------- */
{
  const g = $('#set-pin')?.parentElement || $('#set-privacy')?.parentElement;
  g?.insertAdjacentHTML('beforeend', `<button class="row-btn" id="set-dev"><span class="ri c3">📱</span><span><span data-t18="dv_title"></span><small data-t18="dv_sub"></small></span></button>
    <button class="row-btn" id="set-snd"><span class="ri c6">🔊</span><span><span data-t18="snd_title"></span><small data-t18="snd_sub"></small></span></button>
    <button class="row-btn" id="set-font"><span class="ri c5">🔤</span><span><span data-t18="fn_title"></span><small id="set-font-v"></small></span></button>`);
  $('#set-dev')?.addEventListener('click', () => Devices.open());
  $('#set-snd')?.addEventListener('click', () => Sounds.open());
  $('#set-font')?.addEventListener('click', () => Fonts.open());
  const paint = () => { $$('[data-t18]').forEach((x) => (x.textContent = t(x.dataset.t18))); const v = $('#set-font-v'); if (v) { const id = Fonts.mine(); v.textContent = id ? Fonts.fam(id) : t('fn_default'); } };
  const baseRS18 = renderSettings; renderSettings = function () { baseRS18(); paint(); };
  setTimeout(paint, 0);
}
{
  const baseLA18 = loadAliases; let started = false;
  loadAliases = async function () { await baseLA18(); if (started) return; started = true; Fonts.apply(); Native.register(); setTimeout(() => Must2FA.check(), 1200); };
}
document.head.insertAdjacentHTML('beforeend', `<style>
.auth-how { text-align: left; background: rgba(31,107,255,.08); border-radius: 14px; padding: 10px 12px; margin: 10px 0 12px; font-size: 13px; line-height: 1.45; } .auth-how ol { margin: 6px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; }
.code-how { font-size: 13px; color: var(--muted); margin: 4px 0 10px; line-height: 1.4; }
.tf-must { position: fixed; inset: 0; z-index: 2147482000; background: rgba(2,6,23,.6); display: grid; place-items: center; padding: 16px; backdrop-filter: blur(4px); }
.tf-card { width: min(420px, 100%); background: var(--panel, #fff); color: var(--text); border-radius: 22px; padding: 20px; text-align: center; box-shadow: 0 20px 50px rgba(0,0,0,.35); max-height: 92vh; overflow: auto; }
.tf-card .tf-ic { font-size: 44px; } .tf-card h3 { margin: 6px 0; } .tf-card p { font-size: 14px; line-height: 1.45; color: var(--muted); } .tf-card .field { width: 100%; margin: 6px 0; box-sizing: border-box; }
.dv-reg { display: flex; flex-direction: column; gap: 2px; padding: 10px 12px; border-radius: 14px; background: rgba(31,107,255,.08); margin: 8px 0; } .dv-reg small { color: var(--muted); }
.dv-row { display: flex; align-items: center; gap: 10px; padding: 10px; border-radius: 14px; margin-bottom: 6px; background: var(--panel-2, rgba(127,127,127,.08)); } .dv-row.me { box-shadow: inset 0 0 0 2px rgba(34,197,94,.5); }
.dv-ic { font-size: 26px; } .dv-t { flex: 1; min-width: 0; display: flex; flex-direction: column; } .dv-t small { color: var(--muted); font-size: 12px; } .dv-me, .dv-on { color: #16A34A; font-style: normal; font-weight: 700; }
.dv-out { padding: 7px 12px; border-radius: 12px; background: rgba(239,68,68,.12); color: #EF4444; font-weight: 700; font-size: 12.5px; } .dv-all { margin-top: 8px; color: #EF4444 !important; background: rgba(239,68,68,.1) !important; }
.fn-list { display: flex; flex-direction: column; gap: 6px; max-height: 62vh; overflow: auto; } .fn-list button { text-align: left; padding: 10px 12px; border-radius: 14px; background: var(--panel-2, rgba(127,127,127,.08)); display: flex; flex-direction: column; gap: 2px; }
.fn-list button.on { box-shadow: inset 0 0 0 2px var(--blue, #1F6BFF); } .fn-list small { color: var(--muted); font-size: 11.5px; } .fn-list span { font-size: 17px; }
.snd-list { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; } .snd-list button { display: flex; align-items: center; gap: 8px; padding: 9px 10px; border-radius: 12px; background: var(--panel-2, rgba(127,127,127,.08)); text-align: left; font-size: 13.5px; font-weight: 600; }
.snd-list button.on { background: var(--grad, #1F6BFF); color: #fff; } .snd-pl { width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; background: rgba(127,127,127,.15); font-size: 10px; flex: none; }
</style>`);


/* ======================= v19: kirish kodi, Reels, galereya, to'g'ridan-to'g'ri yuklash, ilova o'rnatish ======================= */
try {
  Object.assign(I18N.uz, {
    auth_how: 'Kirish 2 bosqichda:', auth_s1: 'Haqiqiy emailingizni yozing — 5 xonali kirish kodi shu yerning o‘zida avtomatik ko‘rsatiladi.',
    auth_s2: 'Kodni kiritgach, o‘zingiz o‘ylab qo‘ygan xavfsizlik kodingiz so‘raladi (yangi akkauntda — uni o‘rnatasiz). Emailingizni bilgan begona odam usiz kira olmaydi.',
    dev_code_email: 'Sizning kirish kodingiz:',
    code_how: 'Quyidagi 5 xonali kodni kataklarga kiriting. Keyingi qadamda o‘zingizning xavfsizlik kodingiz so‘raladi — uni hech kimga aytmang.',
    code_how_new: 'Quyidagi 5 xonali kodni kataklarga kiriting. Keyin profilingizni to‘ldirib, o‘zingiz uchun xavfsizlik kodi o‘rnatasiz.',
    code_how_dev: 'Bu akkaunt boshqa qurilmada ochiq. Kirish kodi o‘sha qurilmadagi Birga ilovasiga yuborildi — o‘sha yerdan ko‘rib, shu yerga kiriting.',
    code_how_mail: 'Emailingizga yuborilgan 5 xonali kodni kiriting (Spam papkasini ham tekshiring).',
    sec_code_t: 'Kirish kodi', sec_code: 'Kimdir (ehtimol o‘zingiz) akkauntingizga boshqa qurilmadan kirmoqchi. Kirish kodi:',
    sec_code_warn: 'Agar bu siz bo‘lmasangiz — kodni hech kimga bermang va Sozlamalar → Xavfsizlik kodi o‘rnating.',
    sec_login: 'Akkauntingizga yangi qurilmadan kirildi', sec_login_btn: 'Qurilmalarni ko‘rish',
    rl_like: 'Yoqdi', rl_com: 'Izohlar', rl_share: 'Ulashish', rl_sound: 'Ovozni yoqish uchun bosing', rl_com_ph: 'Izoh yozing…', rl_com_empty: 'Hali izoh yo‘q. Birinchi bo‘ling!',
    rl_to_chat: 'Chatga yuborish', rl_copy: 'Havolani nusxalash', rl_other: 'Boshqa ilovalar orqali', rl_copied: 'Havola nusxalandi', rl_sent: 'Yuborildi', rl_pick: 'Kimga yuboramiz?', rl_msg: '🎬 Reels',
    gl_title: 'Galereya', gl_file: 'Fayl', gl_send: 'Yuborish', gl_perm: 'Rasm va videolarni tanlash uchun galereyaga ruxsat bering', gl_empty: 'Galereyada rasm yoki video topilmadi', gl_max: 'Bir martada 10 tagacha',
    gal_auto: 'Galereyaga avtomatik saqlash', gal_auto_hint: 'Kelgan rasm va videolar telefoningiz galereyasiga (Birga albomi) o‘zi tushadi',
    up_big: 'Fayl juda katta (eng ko‘pi {n} MB)',
    ia_title: 'Birga ilovasi yuklanmoqda', ia_sub: 'Haqiqiy ilova · brauzer kerak emas · 87 KB',
    ia_s: ['<b>Birga.apk</b> yuklab olinmoqda — tugagach, bildirishnomani yoki <b>Yuklanmalar</b>dagi faylni bosing', 'Telefon so‘rasa: <b>Sozlamalar → “Shu manbadan ruxsat berish”</b> ni yoqing va orqaga qayting', '<b>O‘rnatish</b> ni bosing', '“Play Himoya” ogohlantirsa: <b>Batafsil → Baribir o‘rnatish</b>', 'Brauzer orqali qo‘shilgan eski Birga yorlig‘i bo‘lsa — uni o‘chiring'],
    ia_again: 'Yuklanmadimi? Qayta yuklash', ia_open: 'Birga ilovasini ochish',
  });
  Object.assign(I18N.ru, {
    auth_how: 'Вход в 2 шага:', auth_s1: 'Введите настоящий email — 5-значный код входа автоматически появится прямо здесь.',
    auth_s2: 'После кода спросим ваш личный код безопасности (в новом аккаунте вы его создадите). Посторонний, знающий ваш email, без него не войдёт.',
    dev_code_email: 'Ваш код входа:', code_how: 'Введите 5-значный код ниже. Затем спросим ваш код безопасности — никому его не сообщайте.',
    code_how_new: 'Введите 5-значный код ниже. Затем заполните профиль и создайте свой код безопасности.',
    code_how_dev: 'Этот аккаунт открыт на другом устройстве. Код входа отправлен в приложение Birga на нём — посмотрите там и введите здесь.',
    code_how_mail: 'Введите 5-значный код из письма (проверьте и «Спам»).',
    sec_code_t: 'Код входа', sec_code: 'Кто-то (возможно, вы) входит в аккаунт с другого устройства. Код:', sec_code_warn: 'Если это не вы — никому не сообщайте код и установите код безопасности.',
    sec_login: 'Вход в аккаунт с нового устройства', sec_login_btn: 'Посмотреть устройства',
    rl_like: 'Нравится', rl_com: 'Комментарии', rl_share: 'Поделиться', rl_sound: 'Нажмите, чтобы включить звук', rl_com_ph: 'Комментарий…', rl_com_empty: 'Комментариев пока нет',
    rl_to_chat: 'Отправить в чат', rl_copy: 'Копировать ссылку', rl_other: 'Другие приложения', rl_copied: 'Ссылка скопирована', rl_sent: 'Отправлено', rl_pick: 'Кому отправить?', rl_msg: '🎬 Reels',
    gl_title: 'Галерея', gl_file: 'Файл', gl_send: 'Отправить', gl_perm: 'Разрешите доступ к галерее, чтобы выбрать фото и видео', gl_empty: 'В галерее нет фото и видео', gl_max: 'До 10 за раз',
    gal_auto: 'Автосохранение в галерею', gal_auto_hint: 'Полученные фото и видео сами попадают в галерею (альбом Birga)',
    up_big: 'Файл слишком большой (максимум {n} МБ)',
    ia_title: 'Загрузка приложения Birga', ia_sub: 'Настоящее приложение · без браузера · 87 КБ',
    ia_s: ['Скачивается <b>Birga.apk</b> — по окончании нажмите уведомление или файл в <b>Загрузках</b>', 'Если телефон спросит: <b>Настройки → «Разрешить из этого источника»</b> и вернитесь', 'Нажмите <b>Установить</b>', 'Если «Play Защита» предупредит: <b>Подробнее → Всё равно установить</b>', 'Если есть старый ярлык Birga из браузера — удалите его'],
    ia_again: 'Не скачалось? Скачать снова', ia_open: 'Открыть приложение Birga',
  });
  Object.assign(I18N.en, {
    auth_how: 'Sign-in takes 2 steps:', auth_s1: 'Enter your real email — the 5-digit sign-in code appears right here automatically.',
    auth_s2: 'Then you enter your own security code (in a new account you create it). A stranger who knows your email can’t get in without it.',
    dev_code_email: 'Your sign-in code:', code_how: 'Enter the 5-digit code below. Next you’ll be asked your security code — never share it.',
    code_how_new: 'Enter the 5-digit code below. Then fill in your profile and set your own security code.',
    code_how_dev: 'This account is open on another device. The sign-in code was sent to the Birga app there — check it and enter it here.',
    code_how_mail: 'Enter the 5-digit code from the email (check Spam too).',
    sec_code_t: 'Sign-in code', sec_code: 'Someone (maybe you) is signing in to your account on another device. Code:', sec_code_warn: 'If this isn’t you — don’t share the code and set a security code.',
    sec_login: 'New sign-in to your account', sec_login_btn: 'See devices',
    rl_like: 'Like', rl_com: 'Comments', rl_share: 'Share', rl_sound: 'Tap for sound', rl_com_ph: 'Add a comment…', rl_com_empty: 'No comments yet',
    rl_to_chat: 'Send to chat', rl_copy: 'Copy link', rl_other: 'Other apps', rl_copied: 'Link copied', rl_sent: 'Sent', rl_pick: 'Send to whom?', rl_msg: '🎬 Reels',
    gl_title: 'Gallery', gl_file: 'File', gl_send: 'Send', gl_perm: 'Allow gallery access to pick photos and videos', gl_empty: 'No photos or videos found', gl_max: 'Up to 10 at once',
    gal_auto: 'Auto-save to gallery', gal_auto_hint: 'Received photos and videos go to your phone gallery (Birga album)',
    up_big: 'File is too large (max {n} MB)',
    ia_title: 'Downloading the Birga app', ia_sub: 'Real app · no browser · 87 KB',
    ia_s: ['<b>Birga.apk</b> is downloading — when done, tap the notification or the file in <b>Downloads</b>', 'If asked: <b>Settings → “Allow from this source”</b>, then go back', 'Tap <b>Install</b>', 'If “Play Protect” warns: <b>More details → Install anyway</b>', 'If you have an old Birga shortcut added via the browser — remove it'],
    ia_again: 'Didn’t download? Try again', ia_open: 'Open the Birga app',
  });
} catch {}
const REEL_LINK = new URLSearchParams(location.search).get('reel');
const b64ofBlob = (blob) => new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result).split(',')[1] || ''); fr.onerror = () => rej(fr.error); fr.readAsDataURL(blob); });

/* ---------- 1) Kirish kodi ekranda + xavfsizlik kodi ---------- */
sendCode = async function (isResend) {
  const email = isResend ? auth.email : fixEmail($('#email').value);
  if (!EMAIL_OK.test(email)) { $('.email-field').classList.add('bad'); toast(t('enter_email')); return; }
  $('#email').value = email;
  const btn = $('#btn-send-code'); btn.disabled = true; btn.classList.add('loading');
  try {
    const r = await api('/api/auth/email/send', { body: { email } });
    auth.email = r.email; store.set('birga_email', r.email);
    $('#code-target').textContent = r.email; triedCodes.clear();
    boxes.forEach((i) => (i.value = '')); $('#code-err').textContent = '';
    if (r.devCode) { $('#dev-code').innerHTML = `${esc(t('dev_code_email'))} <b>${r.devCode}</b>`; $('#dev-code').classList.remove('hidden'); }
    else $('#dev-code').classList.add('hidden');
    $('#mail-open').classList.toggle('hidden', !r.sent || !!r.devCode || !mailLink(r.email));
    showStep('code'); startResendTimer(r.timeout || 60);
    const how = $('#step-code .code-how'); if (how) { how.dataset.k = r.toDevices ? 'code_how_dev' : r.devCode ? (r.isNew ? 'code_how_new' : 'code_how') : 'code_how_mail'; how.textContent = t(how.dataset.k); }
    $('#step-code').classList.toggle('code-on-screen', !!r.devCode); $('#step-code').classList.toggle('code-no-mail', !r.sent);
    if (isResend) toast(t('code_resent'));
  } catch (e) {
    if (e.data?.wait) { auth.email = e.data.email || email; $('#code-target').textContent = auth.email; showStep('code'); startResendTimer(e.data.wait); }
    else if (e.status === 429) { // limit: foydalanuvchi boshqa email bilan darrov davom eta olsin
      const hint = { uz: 'Boshqa email bilan kirib ko‘ring', ru: 'Попробуйте войти с другим email', en: 'Try another email address' }[LANG] || 'Try another email address';
      toast(`${e.message} — ${hint}`, 5000);
      showStep('email'); const em = $('#email'); if (em) { em.select?.(); em.focus?.(); }
    } else toast(e.message, 3500);
  } finally { btn.disabled = false; btn.classList.remove('loading'); }
};
{
  const baseCS19 = connectSocket;
  connectSocket = async function (...a) {
    const r = await baseCS19(...a); const s = S.socket;
    if (s && !s._v19) {
      s._v19 = true;
      s.on('security:code', ({ code }) => {
        modal(`<h3>🔐 ${esc(t('sec_code_t'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p>${esc(t('sec_code'))}</p>
          <div class="sec-code">${esc(String(code))}</div><p class="muted small">${esc(t('sec_code_warn'))}</p><button class="btn-ghost14" id="sec-dev">📱 ${esc(t('sec_login_btn'))}</button>`);
        $('#sec-dev').onclick = () => Devices.open();
      });
      s.on('security:login', (d) => {
        modal(`<h3>🔐 ${esc(t('sec_login'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
          <p><b>${esc(d.device || '')}</b>${d.place ? `<br><span class="muted">📍 ${esc(d.place)}</span>` : ''}<br><span class="muted">${esc(fmtWhen(d.at))}</span></p>
          <p class="muted small">${esc(t('sec_code_warn'))}</p><button class="btn-primary" id="sec-dev">📱 ${esc(t('sec_login_btn'))}</button>`);
        $('#sec-dev').onclick = () => Devices.open();
      });
    }
    return r;
  };
}

/* ---------- 2) Birga yordamchi javobi chatda ko'rinmasdi (qorong'i mavzuda oq fon + oq yozuv) ---------- */
document.head.insertAdjacentHTML('beforeend', `<style id="v19-css">
.msg.ai-msg .bubble { background: linear-gradient(135deg, rgba(31,107,255,.10), rgba(138,43,226,.14)), var(--bubble-in) !important; color: var(--bubble-in-text) !important; }
.msg.ai-msg .ai-txt, .msg.ai-msg .ai-txt * { color: inherit; } .msg.ai-msg .ai-txt a { color: var(--blue, #1F6BFF); }
.sec-code { font: 800 34px/1.2 ui-monospace, Menlo, monospace; letter-spacing: 8px; text-align: center; padding: 14px; margin: 8px 0 10px; border-radius: 16px; background: var(--active, rgba(127,127,127,.12)); }
#step-code.code-no-mail [data-i18n="check_spam"], #step-code.code-no-mail [data-i18n="code_sent_email"] { display: none; } #step-code.code-on-screen #dev-code { font-size: 15px; } #dev-code b { font-size: 22px; letter-spacing: 3px; }
/* Reels: o'ng tomondagi tugmalar */
.reel-slot { position: relative; }
.reel-side { position: absolute; right: max(8px, calc(50% - 210px + 8px)); bottom: 96px; display: flex; flex-direction: column; align-items: center; gap: 16px; z-index: 3; }
.reel-side button { display: flex; flex-direction: column; align-items: center; gap: 3px; color: #fff; font: 700 12px var(--font, system-ui); text-shadow: 0 1px 3px rgba(0,0,0,.6); background: none; }
.reel-side button svg { width: 32px; height: 32px; filter: drop-shadow(0 1px 3px rgba(0,0,0,.55)); }
.reel-side button.on svg { color: #FF3B5C; } .reel-side button.on svg path { fill: #FF3B5C; }
.reel-side .rs-snd svg { width: 26px; height: 26px; }
.reel-hint { position: absolute; left: 50%; top: 16px; transform: translateX(-50%); background: rgba(0,0,0,.6); color: #fff; padding: 6px 12px; border-radius: 16px; font-size: 13px; z-index: 3; pointer-events: none; }
.reel-heart { position: absolute; left: 50%; top: 45%; width: 110px; height: 110px; margin: -55px; color: #FF3B5C; z-index: 4; pointer-events: none; animation: rlHeart .8s ease forwards; }
@keyframes rlHeart { 0% { transform: scale(.3); opacity: 0; } 25% { transform: scale(1.15); opacity: 1; } 60% { transform: scale(1); opacity: 1; } 100% { transform: scale(1.1); opacity: 0; } }
.rc-list { max-height: 52vh; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; margin: 6px 0 10px; }
.rc-row { display: flex; gap: 10px; align-items: flex-start; } .rc-row .av { width: 34px; height: 34px; flex: none; }
.rc-b { flex: 1; min-width: 0; font-size: 14px; line-height: 1.4; } .rc-b b { font-size: 13px; } .rc-b small { color: var(--muted); margin-left: 6px; }
.rc-del { color: var(--muted); font-size: 12px; background: none; }
.rc-in { display: flex; gap: 8px; } .rc-in input { flex: 1; } .rc-in button { width: 46px; flex: none; border-radius: 14px; background: var(--grad); color: #fff; display: grid; place-items: center; } .rc-in button svg { width: 20px; height: 20px; }
.rs-sheet { display: flex; flex-direction: column; gap: 6px; } .rs-sheet button { display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 14px; background: var(--active); color: inherit; font: inherit; text-align: left; }
.pick1 { max-height: 55vh; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; } .pick1 button { display: flex; align-items: center; gap: 10px; padding: 8px; border-radius: 12px; background: none; color: inherit; text-align: left; font: inherit; } .pick1 button:active { background: var(--active); }
/* Birga galereyasi */
.gl-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 3px; max-height: 62vh; overflow-y: auto; margin: 0 -6px 10px; }
.gl-grid button { position: relative; aspect-ratio: 1; background: rgba(127,127,127,.15); padding: 0; overflow: hidden; border-radius: 4px; }
.gl-grid img { width: 100%; height: 100%; object-fit: cover; display: block; }
.gl-grid .gl-d { position: absolute; left: 4px; bottom: 4px; color: #fff; font-size: 11.5px; font-weight: 700; background: rgba(0,0,0,.55); border-radius: 8px; padding: 1px 6px; }
.gl-grid .gl-n { position: absolute; right: 5px; top: 5px; width: 24px; height: 24px; border-radius: 50%; border: 2px solid #fff; background: rgba(0,0,0,.25); color: #fff; font: 800 12px/20px system-ui; text-align: center; }
.gl-grid button.sel .gl-n { background: var(--blue, #1F6BFF); } .gl-grid button.sel img { transform: scale(.9); border-radius: 6px; }
.gl-bar { display: flex; gap: 8px; } .gl-bar .btn-ghost14 { width: auto; flex: none; padding: 0 16px; margin: 0; } .gl-bar .btn-primary { flex: 1; }
.ia-steps li { margin-bottom: 4px; }
</style>`);

/* ---------- 3) Ob-havo: server ishlamasa — telefonning o'zidan to'g'ridan-to'g'ri ---------- */
{
  async function wxDirect(reg) {
    const u = `https://api.open-meteo.com/v1/forecast?latitude=${reg.lat}&longitude=${reg.lon}&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,is_day&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset&timezone=auto&forecast_days=4&wind_speed_unit=ms`;
    const j = await fetch(u).then((r) => { if (!r.ok) throw new Error('wx'); return r.json(); });
    return { region: reg, src: 'Open-Meteo', at: Date.now(), cur: { t: j.current.temperature_2m, feels: j.current.apparent_temperature, hum: j.current.relative_humidity_2m, code: j.current.weather_code, wind: j.current.wind_speed_10m, day: !!j.current.is_day },
      days: j.daily.time.map((d, i) => ({ d, code: j.daily.weather_code[i], max: j.daily.temperature_2m_max[i], min: j.daily.temperature_2m_min[i], rain: j.daily.precipitation_probability_max?.[i] ?? null })), sun: { rise: j.daily.sunrise?.[0], set: j.daily.sunset?.[0] } };
  }
  const baseWXL = WX.load.bind(WX);
  WX.load = async function () {
    await baseWXL();
    if (S.me?.region && !this.data?.cur) { try { this.data = await wxDirect(S.me.region); } catch {} this.chip(); this.settingsRow(); }
  };
}

/* ---------- 4) Reels: yoqdi, izoh, ulashish; video ovozli boshlanadi ---------- */
{
  const SVG = {
    heart: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 21s-7.5-4.6-10-9.3C.4 8.6 2.2 4.5 6 4.5c2.2 0 3.6 1.2 4.3 2.3h3.4C14.4 5.7 15.8 4.5 18 4.5c3.8 0 5.6 4.1 4 7.2C19.5 16.4 12 21 12 21Z"/></svg>',
    heartO: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" d="M12 20s-7-4.3-9.2-8.7C1.4 8.4 3 5 6.2 5c2 0 3.3 1.1 3.9 2.2h3.8C14.5 6.1 15.8 5 17.8 5 21 5 22.6 8.4 21.2 11.3 19 15.7 12 20 12 20Z"/></svg>',
    com: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M4 5h16v11H9l-5 4z"/></svg>',
    share: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" d="M21 3 3 10.5l7 2.5 2.5 7z M10 13l11-10"/></svg>',
    on: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M4 9h4l5-4v14l-5-4H4z"/><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/></svg>',
    off: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M4 9h4l5-4v14l-5-4H4z"/><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="m16 9 6 6m0-6-6 6"/></svg>',
  };
  const nfmt = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1) + 'K' : String(n || 0));
  try { Reels.muted = store.get('birga_reels_muted') === '1'; } catch { Reels.muted = false; }
  const side = (it) => `<div class="reel-side">
    <button class="rs-like${it.liked ? ' on' : ''}" title="${esc(t('rl_like'))}">${it.liked ? SVG.heart : SVG.heartO}<span>${nfmt(it.likes)}</span></button>
    <button class="rs-com" title="${esc(t('rl_com'))}">${SVG.com}<span>${nfmt(it.comments)}</span></button>
    <button class="rs-share" title="${esc(t('rl_share'))}">${SVG.share}<span>${esc(t('rl_share'))}</span></button>
    <button class="rs-snd">${Reels.muted ? SVG.off : SVG.on}</button></div>`;
  const baseRender = Reels.render.bind(Reels);
  Reels.render = function () {
    baseRender();
    $$('#reels-feed .reel-slot').forEach((s) => { const it = this.items[+s.dataset.i]; if (it && !s.querySelector('.reel-side')) s.insertAdjacentHTML('beforeend', side(it)); });
  };
  Reels.paintSide = function (i) { const s = $(`#reels-feed .reel-slot[data-i="${i}"]`); const it = this.items[i]; if (!s || !it) return; s.querySelector('.reel-side')?.remove(); s.insertAdjacentHTML('beforeend', side(it)); };
  Reels.setMuted = function (m) {
    this.muted = m; try { store.set('birga_reels_muted', m ? '1' : '0'); } catch {}
    $$('#reels-feed .reel-video').forEach((x) => { x.muted = m; }); $$('#reels-feed .rs-snd').forEach((b) => (b.innerHTML = m ? SVG.off : SVG.on));
    $$('#reels-feed .reel-hint').forEach((h) => h.remove());
  };
  const baseMount = Reels.mount.bind(Reels);
  Reels.mount = function (slot) {
    baseMount(slot);
    const v = slot.querySelector('video.reel-video'); if (!v) return;
    v.muted = this.muted;
    const p = v.play(); if (p?.catch) p.catch(() => { // brauzer ovozli avtomatik ijroga ruxsat bermadi — ovozsiz boshlaymiz, bitta bosish bilan ovoz yoqiladi
      v.muted = true; v.play().catch(() => {});
      if (!this.muted && !slot.querySelector('.reel-hint')) slot.insertAdjacentHTML('beforeend', `<div class="reel-hint">🔇 ${esc(t('rl_sound'))}</div>`);
    });
  };
  Reels.like = async function (i, force) {
    const it = this.items[i]; if (!it) return;
    if (force && it.liked) return;
    const on = force ? true : !it.liked; it.liked = on; it.likes = Math.max(0, (it.likes || 0) + (on ? 1 : -1)); this.paintSide(i);
    try { const r = await api(`/api/reels/${it.id}/like`, { body: { on } }); it.liked = r.liked; it.likes = r.likes; this.paintSide(i); } catch (e) { toast(e.message); }
  };
  Reels.comments = async function (i) {
    const it = this.items[i]; if (!it) return;
    modal(`<h3>💬 ${esc(t('rl_com'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="rc-list" id="rc-list"><p class="empty-note">…</p></div>
      <form class="rc-in" id="rc-form"><input class="field" id="rc-text" maxlength="500" autocomplete="off" placeholder="${esc(t('rl_com_ph'))}"><button type="submit">${icon('send')}</button></form>`);
    const draw = (list) => { $('#rc-list').innerHTML = list.length ? list.map((c) => `<div class="rc-row">${avatar(c.user)}<div class="rc-b"><b>${esc(c.user?.name || '')}</b><small>${esc(fmtWhen(c.at))}</small><br>${linkify(c.text)}</div>${c.canDel ? `<button class="rc-del" data-cdel="${c.id}">✕</button>` : ''}</div>`).join('') : `<p class="empty-note">${esc(t('rl_com_empty'))}</p>`; const l = $('#rc-list'); l.scrollTop = l.scrollHeight; };
    let list = [];
    try { list = (await api(`/api/reels/${it.id}/comments`)).comments; draw(list); } catch (e) { $('#rc-list').innerHTML = `<p class="empty-note">${esc(e.message)}</p>`; }
    $('#rc-form').onsubmit = async (e) => {
      e.preventDefault(); const tx = $('#rc-text').value.trim(); if (!tx) return; $('#rc-text').value = '';
      try { const r = await api(`/api/reels/${it.id}/comments`, { body: { text: tx } }); list.push(r.comment); it.comments = r.comments; draw(list); this.paintSide(i); } catch (er) { toast(er.message); }
    };
    $('#rc-list').onclick = async (e) => {
      const b = e.target.closest('[data-cdel]'); if (!b) return;
      try { const r = await api(`/api/reels/${it.id}/comments/${b.dataset.cdel}`, { method: 'DELETE' }); list = list.filter((c) => String(c.id) !== b.dataset.cdel); it.comments = r.comments; draw(list); this.paintSide(i); } catch (er) { toast(er.message); }
    };
    if (!isTouch()) $('#rc-text').focus();
  };
  Reels.share = function (i) {
    const it = this.items[i]; if (!it) return;
    const link = `${location.origin}/?reel=${it.id}`;
    modal(`<h3>${esc(t('rl_share'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="rs-sheet">
      <button data-rs="chat">💬 ${esc(t('rl_to_chat'))}</button><button data-rs="copy">🔗 ${esc(t('rl_copy'))}</button>${navigator.share ? `<button data-rs="other">📤 ${esc(t('rl_other'))}</button>` : ''}</div>`);
    $('#modal-card .rs-sheet').onclick = async (e) => {
      const k = e.target.closest('[data-rs]')?.dataset.rs; if (!k) return;
      if (k === 'copy') { try { await navigator.clipboard.writeText(link); toast(t('rl_copied')); } catch { prompt('', link); } closeModal(); }
      if (k === 'other') { closeModal(); navigator.share({ title: 'Birga Reels', text: it.caption || '', url: link }).catch(() => {}); }
      if (k === 'chat') {
        const chats = [...S.chats.values()].filter((c) => c.type !== 'channel' || ['owner', 'admin'].includes(c.role)).sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0));
        modal(`<h3>${esc(t('rl_pick'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="pick1">${chats.map((c) => `<button data-c="${c.id}">${chatAvatar ? chatAvatar(c) : ''}<b>${esc(chatTitle(c))}</b></button>`).join('')}</div>`);
        $('#modal-card .pick1').onclick = async (ev) => {
          const id = +ev.target.closest('[data-c]')?.dataset.c; if (!id) return; closeModal();
          try { await emitSend({ chatId: id, type: 'text', text: `${t('rl_msg')}${it.caption ? ': ' + it.caption.slice(0, 120) : ''}\n${link}` }); toast(t('rl_sent')); } catch (er) { toast(er.message); }
        };
      }
    };
  };
  // bosish: ovoz yoqish/o'chirish; ikki marta bosish: yoqdi (Instagram kabi). Asl ishlovchidan oldin ushlaymiz.
  let tapT = null;
  $('#reels-feed').addEventListener('click', (e) => {
    const slot = e.target.closest('.reel-slot'); if (!slot) return; const i = +slot.dataset.i;
    if (e.target.closest('.rs-like')) { e.stopPropagation(); return Reels.like(i); }
    if (e.target.closest('.rs-com')) { e.stopPropagation(); return Reels.comments(i); }
    if (e.target.closest('.rs-share')) { e.stopPropagation(); return Reels.share(i); }
    if (e.target.closest('.rs-snd')) { e.stopPropagation(); return Reels.setMuted(!Reels.muted); }
    const v = e.target.closest('.reel-video'); if (!v) return;
    e.stopPropagation();
    if (tapT) { clearTimeout(tapT); tapT = null; slot.insertAdjacentHTML('beforeend', `<div class="reel-heart">${SVG.heart}</div>`); setTimeout(() => slot.querySelector('.reel-heart')?.remove(), 900); return Reels.like(i, true); }
    tapT = setTimeout(() => { tapT = null; const hint = slot.querySelector('.reel-hint'); if (hint) { Reels.setMuted(false); v.muted = false; } else Reels.setMuted(!Reels.muted); if (v.paused) v.play().catch(() => {}); }, 260);
  }, true);
  // boshqalar yoqdi/izoh yozdi — sonlar jonli yangilanadi
  const baseCS19r = connectSocket;
  connectSocket = async function (...a) {
    const r = await baseCS19r(...a); const s = S.socket;
    if (s && !s._v19r) { s._v19r = true; s.on('reel:stat', (d) => { const i = Reels.items.findIndex((x) => x.id === d.id); if (i < 0) return; const it = Reels.items[i]; if (d.likes != null) it.likes = d.likes; if (d.comments != null) it.comments = d.comments; Reels.paintSide(i); }); }
    return r;
  };
  // ?reel=ID havolasi — Reels ochiladi va shu video ko'rsatiladi
  if (REEL_LINK) {
    const go = async () => {
      if (!S.me) return setTimeout(go, 800);
      try {
        const it = await api('/api/reels/' + Number(REEL_LINK));
        Reels.loaded = true; await Reels.load(true);
        let i = Reels.items.findIndex((x) => x.id === it.id); if (i < 0) { Reels.items.unshift(it); Reels.render(); i = 0; }
        setTab('reels'); setTimeout(() => $(`#reels-feed .reel-slot[data-i="${i}"]`)?.scrollIntoView(), 200);
      } catch {}
    };
    setTimeout(go, 1500);
  }
}

/* ---------- 5) Android: "O'rnatish" bosilganda darhol haqiqiy ilova (APK) yuklanadi — brauzer yorlig'i emas ---------- */
if (isAndroid() && !IS_NATIVE) {
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installPrompt = null; }); // brauzerning "bosh ekranga qo'shish" taklifi chiqmaydi
  const dlApk = () => { const a = document.createElement('a'); a.href = APK_SELF + '?v=' + Date.now().toString(36); a.download = 'Birga.apk'; document.body.appendChild(a); a.click(); a.remove(); };
  installApp = async function () {
    if (appInstalled) { location.href = openInApp; return; }
    dlApk();
    modal(`<h3>${esc(t('ia_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="install-hero"><img src="/icons/icon-192.png" alt=""><div><b>Birga</b><br><small class="muted">${esc(t('ia_sub'))}</small></div></div>
      <ol class="install-steps ia-steps">${t('ia_s').map((x) => `<li><span>${x}</span></li>`).join('')}</ol>
      <button class="btn-ghost14" id="ia-again">${icon('download')} ${esc(t('ia_again'))}</button>
      <a class="link-btn inst-apk" href="${openInApp}">${esc(t('ia_open'))}</a>`);
    $('#ia-again').onclick = dlApk;
  };
  $$('[data-install]').forEach((b) => (b.onclick = () => installApp()));
}

/* ---------- 6) Birga ilovasi: galereya ichkarida, saqlash — galereyaga ---------- */
const NatGal = {
  ok: () => !!window.BirgaNative?.hasGallery,
  items: [], sel: [], end: false,
  async open(fallback) {
    let st = 'ask'; try { st = window.BirgaNative.galleryState(); } catch {}
    if (st !== 'granted') {
      const g = await new Promise((r) => { window.birgaGalleryPerm = r; try { window.BirgaNative.requestGallery(); } catch { r(false); } setTimeout(() => r(false), 60000); });
      if (!g) { toast(t('gl_perm'), 3000); return fallback(); }
    }
    this.items = []; this.sel = []; this.end = false; this.fallback = fallback;
    modal(`<h3>🖼 ${esc(t('gl_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="gl-grid" id="gl-grid"></div>
      <div class="gl-bar"><button class="btn-ghost14" id="gl-file">📁 ${esc(t('gl_file'))}</button><button class="btn-primary" id="gl-send" disabled>${esc(t('gl_send'))}</button></div>`);
    this.more();
    if (!this.items.length) $('#gl-grid').innerHTML = `<p class="empty-note" style="grid-column:1/-1">${esc(t('gl_empty'))}</p>`;
    $('#gl-grid').onscroll = (e) => { const g = e.target; if (g.scrollTop + g.clientHeight > g.scrollHeight - 300) this.more(); };
    $('#gl-grid').onclick = (e) => {
      const b = e.target.closest('[data-g]'); if (!b) return; const i = +b.dataset.g; const k = this.sel.indexOf(i);
      if (k >= 0) this.sel.splice(k, 1); else { if (this.sel.length >= 10) return toast(t('gl_max')); this.sel.push(i); }
      $$('#gl-grid [data-g]').forEach((x) => { const n = this.sel.indexOf(+x.dataset.g); x.classList.toggle('sel', n >= 0); x.querySelector('.gl-n').textContent = n >= 0 ? n + 1 : ''; });
      $('#gl-send').disabled = !this.sel.length; $('#gl-send').textContent = t('gl_send') + (this.sel.length ? ` (${this.sel.length})` : '');
    };
    $('#gl-file').onclick = () => { closeModal(); fallback(); };
    $('#gl-send').onclick = () => this.send();
  },
  more() {
    if (this.end) return;
    let arr = []; try { arr = JSON.parse(window.BirgaNative.listMedia(this.items.length, 60) || '[]'); } catch {}
    if (arr.length < 60) this.end = true;
    const start = this.items.length; this.items.push(...arr);
    $('#gl-grid')?.insertAdjacentHTML('beforeend', arr.map((it, k) => `<button data-g="${start + k}"><img loading="lazy" src="/__nat/thumb/${it.type}/${it.id}" alt="">${it.type === 'video' ? `<span class="gl-d">▶ ${fmtDur((it.dur || 0) / 1000)}</span>` : ''}<i class="gl-n"></i></button>`).join(''));
  },
  async send() {
    const pick = this.sel.map((i) => this.items[i]).filter(Boolean); if (!pick.length) return;
    $('#gl-send').disabled = true; $('#gl-send').textContent = '…';
    const files = [];
    for (const it of pick) {
      try { const b = await fetch(`/__nat/media/${it.type}/${it.id}`).then((r) => { if (!r.ok) throw new Error('read'); return r.blob(); }); files.push(new File([b], it.name || `Birga_${it.id}.${(it.mime.split('/')[1] || 'bin').replace('jpeg', 'jpg')}`, { type: it.mime || b.type })); } catch {}
    }
    closeModal(); if (files.length) attachPreview(files); else toast(t('upload_fail'));
  },
};
if (NatGal.ok()) {
  const fi = $('#file-input'); const origClick = fi.click.bind(fi);
  fi.click = () => NatGal.open(origClick);
}
const NatSave = {
  ok: () => !!window.BirgaNative?.saveBegin,
  auto: () => store.get('birga_gal_auto') !== '0',
  done: (() => { try { return new Set(JSON.parse(store.get('birga_gal_done') || '[]')); } catch { return new Set(); } })(),
  mark(id) { this.done.add(id); try { store.set('birga_gal_done', JSON.stringify([...this.done].slice(-2000))); } catch {} },
  async perm() {
    if (window.BirgaNative.canSave()) return true;
    return new Promise((r) => { window.birgaSavePerm = r; window.BirgaNative.requestSave(); setTimeout(() => r(false), 60000); });
  },
  async blob(blob, name, quiet) {
    if (!(await this.perm())) return false;
    const id = window.BirgaNative.saveBegin(name, blob.type || 'application/octet-stream'); if (!id) return false;
    const CH = 3 * 174762; // 3 ga karrali — har bir bo'lak alohida base64
    for (let o = 0; o < blob.size; o += CH) { if (!window.BirgaNative.saveChunk(id, await b64ofBlob(blob.slice(o, o + CH)))) { window.BirgaNative.saveEnd(id, true); return false; } }
    return window.BirgaNative.saveEnd(id, !!quiet);
  },
  name(m, type) {
    const d = new Date(m.created_at || Date.now()), p = (x) => String(x).padStart(2, '0');
    const ext = (type || '').split('/')[1]?.split(';')[0].replace('jpeg', 'jpg').replace('quicktime', 'mov') || 'bin';
    return m.type === 'file' && m.meta?.name ? m.meta.name : `Birga_${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}_${String(m.id).slice(-5)}.${ext}`;
  },
};
if (NatSave.ok()) {
  Media.saveAs = async function (m) {
    const blob = await this.get(m);
    if (blob) return NatSave.blob(blob, NatSave.name(m, blob.type), false);
    if (m.gone) return toast(t('media_gone'));
    window.BirgaNative.saveUrl(this.abs(mediaSrc(m)), NatSave.name(m, m.mime || ''), m.mime || '', false);
  };
  saveUrl = function (src, name) { if (/^blob:|^data:/.test(src)) return fetch(src).then((r) => r.blob()).then((b) => NatSave.blob(b, name, false)); window.BirgaNative.saveUrl(new URL(src, location.href).href, name, '', false); };
  // kelgan rasm/video galereyaga o'zi tushadi (WhatsApp kabi) — sozlamada o'chirsa bo'ladi
  const baseExp = Media.exportFile.bind(Media);
  Media.exportFile = async function (m, blob) {
    await baseExp(m, blob);
    if (!NatSave.auto() || !['image', 'video'].includes(m.type) || String(m.id).startsWith('my') || m.sender_id === S.me?.id || NatSave.done.has(m.id)) return;
    if (await NatSave.blob(blob, NatSave.name(m, blob.type), true)) NatSave.mark(m.id);
  };
  const baseSM = storageModal;
  storageModal = async function () {
    await baseSM();
    $('#st-auto')?.closest('.toggle-row')?.insertAdjacentHTML('afterend', `<label class="toggle-row"><span>${esc(t('gal_auto'))}<small>${esc(t('gal_auto_hint'))}</small></span><input type="checkbox" id="st-gal" ${NatSave.auto() ? 'checked' : ''}></label>`);
    $('#st-gal').onchange = (e) => store.set('birga_gal_auto', e.target.checked ? '1' : '0');
  };
}

/* ---------- 7) Video va fayllar to'g'ridan-to'g'ri omborga yuklanadi (server orqali emas — tez, uzilmaydi) ---------- */
{
  const baseUF19 = uploadFile;
  uploadFile = function (file, onProgress, kind = '') {
    if (kind === 'voice' || kind === 'round') return baseUF19(file, onProgress, kind);
    return (async () => {
      let s;
      try { s = await api('/api/upload/sign', { body: { name: file.name || '', mime: file.type || '', size: file.size || 0, kind } }); }
      catch (e) { if (e.status === 413) { const er = new Error(e.message); er.fatal = true; throw er; } return baseUF19(file, onProgress, kind); }
      if (!s?.direct) return baseUF19(file, onProgress, kind);
      await new Promise((res, rej) => {
        const x = new XMLHttpRequest();
        x.open('PUT', s.upload);
        x.setRequestHeader('Content-Type', file.type || 'application/octet-stream'); x.setRequestHeader('x-upsert', 'true'); x.setRequestHeader('cache-control', 'max-age=31536000');
        x.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
        x.timeout = 120e3 + (file.size || 0) / 20;
        x.onload = () => {
          if (x.status < 300) return res();
          const e = new Error(x.status === 413 || /size|large/i.test(x.responseText) ? tf('up_big', { n: S.config.maxUploadMb || 50 }) : t('upload_fail'));
          e.status = x.status; e.fatal = x.status === 413 || x.status === 400; rej(e);
        };
        x.onerror = () => rej(new Error(t('net_err'))); x.ontimeout = () => rej(new Error(t('net_err')));
        x.send(file);
      });
      return { url: s.url, mime: file.type || 'application/octet-stream', size: file.size, name: file.name || '' };
    })();
  };
}


/* ======================= v20: ovozli xabarni tahrirlash, pul o'tkazmalari, do'stlar xaritasi, yordamchi bilan ovozli suhbat ======================= */
try {
  Object.assign(I18N.uz, {
    ve_title: 'Ovozli xabarni tahrirlash', ve_hint: 'Chetlaridagi tutqichlarni surib, keraksiz joyni kesing', ve_play: 'Tinglash', ve_stop: 'To‘xtatish', ve_boost: 'Ovozni kuchaytirish', ve_send: 'Yuborish', ve_del: 'O‘chirish', ve_fail: 'Ovozni ochib bo‘lmadi — o‘zgarishsiz yuboriladi', ve_edit: 'Tahrirlash',
    pay_att: 'Pul o‘tkazmasi', pay_att_sub: 'Karta yuborish, pul yuborish yoki so‘rash', pay_mycard: 'Kartamni yuborish', pay_mycard_sub: 'Sizga pul o‘tkazishlari uchun', pay_send: 'Pul yuborish', pay_send_sub: 'Bank ilovangiz orqali — Birga ichidan',
    pay_req: 'Pul so‘rash', pay_req_sub: 'Summani yozing — suhbatdosh bir bosishda to‘laydi', pay_amount: 'Summa (so‘m)', pay_note: 'Izoh (ixtiyoriy)', pay_add_card: 'Karta qo‘shish', pay_card_num: 'Karta raqami (16 xona)', pay_card_holder: 'Karta egasi (ixtiyoriy)',
    pay_bad_card: 'Karta raqami noto‘g‘ri', pay_cards: 'Mening kartalarim', pay_cards_sub: 'Faqat shu telefonda saqlanadi. CVV va muddat hech qachon so‘ralmaydi.', pay_no_card: 'Suhbatdosh hali kartasini yubormagan. Undan karta so‘rang yoki raqamni o‘zingiz yozing.',
    pay_ask_card: 'Kartangizni yuboring', pay_to_card: 'Qaysi kartaga', pay_app: 'Qaysi ilova orqali o‘tkazasiz?', pay_copied: 'Karta raqami nusxalandi — bank ilovasida “O‘tkazma” ga qo‘ying', pay_done_q: 'Pulni o‘tkazdingizmi?', pay_done: 'Ha, o‘tkazdim',
    pay_sent_t: 'Pul o‘tkazildi', pay_req_t: 'Pul so‘raldi', pay_st_new: 'Tasdiq kutilmoqda', pay_st_paid: 'To‘landi — tasdiq kutilmoqda', pay_st_got: '✅ Qabul qilindi', pay_st_no: '⚠️ Kelmadi', pay_btn_pay: 'To‘lash', pay_btn_paid: 'To‘ladim', pay_btn_got: 'Oldim', pay_btn_no: 'Kelmadi',
    pay_copy: 'Nusxalash', pay_card_t: 'Karta', pay_safe: 'Birga pulingizni ushlab turmaydi: o‘tkazma sizning bank ilovangizda (Click, Payme, Uzum…) amalga oshadi. Faqat ishonchli odamga o‘tkazing.', pay_other: 'Boshqa bank ilovasi',
    fl_title: 'Hayot lentasi', fl_sub: 'Do‘stlaringiz hozir qayerda', fl_share: 'Joylashuvimni do‘stlarimga ko‘rsatish', fl_share_sub: 'Faqat shaxsiy chatingiz bor odamlar ko‘radi. Istalgan vaqtda o‘chirasiz.',
    fl_on_q: 'Do‘stlaringiz (shaxsiy chatingiz bor odamlar) sizning aniq joylashuvingizni xaritada ko‘radi — Birga ochiq paytda yangilanib turadi. Yoqasizmi?', fl_on: 'Yoqildi — do‘stlaringiz sizni ko‘radi', fl_off: 'O‘chirildi — joylashuvingiz o‘chirildi',
    fl_empty: 'Hozircha joylashuvini ko‘rsatayotgan do‘st yo‘q. Ular ham Sozlamalarda “Hayot lentasi”ni yoqishi kerak.', fl_ago: '{t} oldin', fl_now: 'hozir', fl_need_on: 'Do‘stlaringizni ko‘rish uchun avval o‘zingiz ham joylashuvni yoqing', fl_open: 'Xaritada', fl_route: 'Yo‘nalish', fl_chat: 'Yozish', fl_bat: 'Batareya',
    av_title: 'Ovozli suhbat', av_listen: 'Tinglayapman… gapiring', av_think: 'O‘ylayapman…', av_speak: 'Gapiryapman… (to‘xtatish uchun bosing)', av_tap: 'Gapirish uchun bosing', av_stop: 'Tugatish', av_no_mic: 'Mikrofonga ruxsat bering', av_no_stt: 'Ovozni matnga aylantirish xizmati ulanmagan (GEMINI_API_KEY)', av_heard: 'Eshitilmadi — qaytadan gapiring',
  });
  Object.assign(I18N.ru, {
    ve_title: 'Редактировать голосовое', ve_hint: 'Сдвиньте края, чтобы обрезать лишнее', ve_play: 'Слушать', ve_stop: 'Стоп', ve_boost: 'Сделать громче', ve_send: 'Отправить', ve_del: 'Удалить', ve_fail: 'Не удалось открыть — отправим без изменений', ve_edit: 'Изменить',
    pay_att: 'Денежный перевод', pay_att_sub: 'Отправить карту, перевести или запросить деньги', pay_mycard: 'Отправить мою карту', pay_mycard_sub: 'Чтобы вам могли перевести', pay_send: 'Перевести деньги', pay_send_sub: 'Через ваше банковское приложение — из Birga',
    pay_req: 'Запросить деньги', pay_req_sub: 'Укажите сумму — собеседник оплатит в одно нажатие', pay_amount: 'Сумма (сум)', pay_note: 'Комментарий (необязательно)', pay_add_card: 'Добавить карту', pay_card_num: 'Номер карты (16 цифр)', pay_card_holder: 'Владелец (необязательно)',
    pay_bad_card: 'Неверный номер карты', pay_cards: 'Мои карты', pay_cards_sub: 'Хранятся только на этом телефоне. CVV и срок никогда не запрашиваются.', pay_no_card: 'Собеседник ещё не отправил карту. Попросите карту или введите номер сами.',
    pay_ask_card: 'Отправьте вашу карту', pay_to_card: 'На какую карту', pay_app: 'Через какое приложение переведёте?', pay_copied: 'Номер карты скопирован — вставьте в «Перевод» в банковском приложении', pay_done_q: 'Вы перевели деньги?', pay_done: 'Да, перевёл(а)',
    pay_sent_t: 'Деньги переведены', pay_req_t: 'Запрос денег', pay_st_new: 'Ждёт подтверждения', pay_st_paid: 'Оплачено — ждёт подтверждения', pay_st_got: '✅ Получено', pay_st_no: '⚠️ Не пришло', pay_btn_pay: 'Оплатить', pay_btn_paid: 'Оплатил(а)', pay_btn_got: 'Получил(а)', pay_btn_no: 'Не пришло',
    pay_copy: 'Копировать', pay_card_t: 'Карта', pay_safe: 'Birga не держит ваши деньги: перевод выполняется в вашем банковском приложении (Click, Payme, Uzum…). Переводите только надёжным людям.', pay_other: 'Другое приложение банка',
    fl_title: 'Лента жизни', fl_sub: 'Где сейчас ваши друзья', fl_share: 'Показывать друзьям, где я', fl_share_sub: 'Видят только люди, с которыми у вас личный чат. Можно выключить в любой момент.',
    fl_on_q: 'Друзья (у кого с вами личный чат) будут видеть ваше точное местоположение на карте — обновляется, пока открыт Birga. Включить?', fl_on: 'Включено — друзья видят вас', fl_off: 'Выключено — местоположение удалено',
    fl_empty: 'Пока никто из друзей не показывает местоположение. Им тоже нужно включить «Ленту жизни» в настройках.', fl_ago: '{t} назад', fl_now: 'сейчас', fl_need_on: 'Чтобы видеть друзей, сначала включите и своё местоположение', fl_open: 'На карте', fl_route: 'Маршрут', fl_chat: 'Написать', fl_bat: 'Батарея',
    av_title: 'Голосовой разговор', av_listen: 'Слушаю… говорите', av_think: 'Думаю…', av_speak: 'Говорю… (нажмите, чтобы остановить)', av_tap: 'Нажмите и говорите', av_stop: 'Завершить', av_no_mic: 'Разрешите доступ к микрофону', av_no_stt: 'Сервис распознавания речи не подключён (GEMINI_API_KEY)', av_heard: 'Не расслышал — повторите',
  });
  Object.assign(I18N.en, {
    ve_title: 'Edit voice message', ve_hint: 'Drag the edges to trim', ve_play: 'Play', ve_stop: 'Stop', ve_boost: 'Make louder', ve_send: 'Send', ve_del: 'Delete', ve_fail: 'Could not open — sending unchanged', ve_edit: 'Edit',
    pay_att: 'Money transfer', pay_att_sub: 'Send your card, send or request money', pay_mycard: 'Send my card', pay_mycard_sub: 'So others can pay you', pay_send: 'Send money', pay_send_sub: 'Via your bank app — from Birga',
    pay_req: 'Request money', pay_req_sub: 'Enter an amount — they pay in one tap', pay_amount: 'Amount (UZS)', pay_note: 'Note (optional)', pay_add_card: 'Add card', pay_card_num: 'Card number (16 digits)', pay_card_holder: 'Card holder (optional)',
    pay_bad_card: 'Invalid card number', pay_cards: 'My cards', pay_cards_sub: 'Stored only on this phone. CVV and expiry are never asked.', pay_no_card: 'They haven’t sent a card yet. Ask for it or type the number yourself.',
    pay_ask_card: 'Please send your card', pay_to_card: 'To which card', pay_app: 'Which app will you use?', pay_copied: 'Card number copied — paste it into “Transfer” in your bank app', pay_done_q: 'Did you send the money?', pay_done: 'Yes, I sent it',
    pay_sent_t: 'Money sent', pay_req_t: 'Money request', pay_st_new: 'Awaiting confirmation', pay_st_paid: 'Paid — awaiting confirmation', pay_st_got: '✅ Received', pay_st_no: '⚠️ Not received', pay_btn_pay: 'Pay', pay_btn_paid: 'I paid', pay_btn_got: 'Received', pay_btn_no: 'Not received',
    pay_copy: 'Copy', pay_card_t: 'Card', pay_safe: 'Birga never holds your money: the transfer happens in your bank app (Click, Payme, Uzum…). Only send to people you trust.', pay_other: 'Other bank app',
    fl_title: 'Life feed', fl_sub: 'Where your friends are now', fl_share: 'Show friends where I am', fl_share_sub: 'Only people you have a private chat with can see it. Turn off anytime.',
    fl_on_q: 'Friends (people you have a private chat with) will see your exact location on the map — updated while Birga is open. Turn on?', fl_on: 'On — friends can see you', fl_off: 'Off — your location was deleted',
    fl_empty: 'No friends are sharing their location yet. They also need to turn on “Life feed” in Settings.', fl_ago: '{t} ago', fl_now: 'now', fl_need_on: 'To see friends, first turn on your own location too', fl_open: 'On map', fl_route: 'Route', fl_chat: 'Message', fl_bat: 'Battery',
    av_title: 'Voice chat', av_listen: 'Listening… speak', av_think: 'Thinking…', av_speak: 'Speaking… (tap to stop)', av_tap: 'Tap and speak', av_stop: 'End', av_no_mic: 'Allow microphone access', av_no_stt: 'Speech-to-text service is not connected (GEMINI_API_KEY)', av_heard: 'Didn’t catch that — please repeat',
  });
} catch {}
const fmtSum = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
const agoTxt = (ts) => { const s = Math.max(0, (Date.now() - ts) / 1000); if (s < 90) return t('fl_now'); const m = Math.round(s / 60); return tf('fl_ago', { t: m < 60 ? m + ' ' + t('min') : Math.round(m / 60) + ' ' + t('hour') }); };
document.head.insertAdjacentHTML('beforeend', `<style id="v20-css">
.ve-wave { position: relative; height: 96px; margin: 8px 0 6px; border-radius: 14px; background: var(--active, rgba(127,127,127,.12)); touch-action: none; overflow: hidden; }
.ve-wave canvas { width: 100%; height: 100%; display: block; }
.ve-h { position: absolute; top: 0; bottom: 0; width: 22px; margin-left: -11px; cursor: ew-resize; display: grid; place-items: center; }
.ve-h::before { content: ''; width: 6px; height: 54px; border-radius: 3px; background: var(--blue, #1F6BFF); box-shadow: 0 0 0 3px rgba(255,255,255,.7); }
.ve-sh { position: absolute; top: 0; bottom: 0; background: rgba(0,0,0,.35); pointer-events: none; }
.ve-ph { position: absolute; top: 0; bottom: 0; width: 2px; background: #EF4444; pointer-events: none; }
.ve-info { display: flex; justify-content: space-between; color: var(--muted); font-size: 13px; margin-bottom: 10px; }
.ve-row { display: flex; gap: 8px; margin-bottom: 8px; } .ve-row button { flex: 1; } .ve-row .btn-ghost14 { margin: 0; }
#rec-edit { margin-left: auto; margin-right: 6px; }
.pay-card { min-width: 220px; max-width: 290px; border-radius: 16px; padding: 12px 14px; margin: 2px 0 4px; color: #fff; background: linear-gradient(135deg, #0F766E, #1D4ED8); box-shadow: 0 6px 16px rgba(29,78,216,.25); }
.pay-card.uzcard { background: linear-gradient(135deg, #0EA5E9, #1E3A8A); } .pay-card.humo { background: linear-gradient(135deg, #F97316, #B91C1C); } .pay-card.visa { background: linear-gradient(135deg, #1E293B, #4338CA); } .pay-card.mc { background: linear-gradient(135deg, #111827, #B45309); }
.pay-card .pc-top { display: flex; justify-content: space-between; font-size: 12.5px; font-weight: 700; opacity: .9; }
.pay-card .pc-num { font: 800 19px/1.3 ui-monospace, Menlo, monospace; letter-spacing: 1.5px; margin: 14px 0 4px; }
.pay-card .pc-h { font-size: 12.5px; opacity: .85; text-transform: uppercase; letter-spacing: .5px; min-height: 15px; }
.pay-card .pc-acts { display: flex; gap: 6px; margin-top: 10px; flex-wrap: wrap; } .pay-card .pc-acts button { flex: 1; min-width: 80px; height: 34px; border-radius: 17px; background: rgba(255,255,255,.2); color: #fff; font-weight: 800; font-size: 13px; }
.pay-card.pay { background: linear-gradient(135deg, #059669, #0D9488); } .pay-card.pay.req { background: linear-gradient(135deg, #7C3AED, #DB2777); }
.pay-card .pp-amt { font: 900 26px/1.15 system-ui; margin: 4px 0 2px; } .pay-card .pp-k { font-size: 12.5px; font-weight: 700; opacity: .9; } .pay-card .pp-note { font-size: 14px; margin-top: 6px; opacity: .95; }
.pay-card .pp-st { display: inline-block; margin-top: 8px; font-size: 12.5px; font-weight: 800; background: rgba(0,0,0,.18); padding: 3px 10px; border-radius: 10px; }
.pay-opts { display: flex; flex-direction: column; gap: 6px; } .pay-opts button { display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 14px; background: var(--active); color: inherit; text-align: left; font: inherit; }
.pay-opts button > span:first-child { font-size: 24px; width: 34px; text-align: center; } .pay-opts small { display: block; color: var(--muted); font-size: 12.5px; }
.pay-safe { font-size: 12.5px; color: var(--muted); background: rgba(245,158,11,.12); border-radius: 12px; padding: 8px 10px; margin: 10px 0 0; line-height: 1.4; }
.pay-mini { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 14px; background: var(--active); margin-bottom: 6px; width: 100%; text-align: left; color: inherit; font: inherit; } .pay-mini b { font-family: ui-monospace, Menlo, monospace; } .pay-mini small { color: var(--muted); display: block; }
.pay-mini .pm-x { margin-left: auto; color: var(--muted); background: none; font-size: 16px; }
.pay-apps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 8px 0; } .pay-apps button { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 12px 6px; border-radius: 14px; background: var(--active); color: inherit; font: 700 13px system-ui; }
.pay-apps button span { width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center; color: #fff; font-weight: 900; font-size: 15px; }
.fl-list { display: flex; flex-direction: column; gap: 6px; max-height: 46vh; overflow-y: auto; }
.fl-row { display: flex; align-items: center; gap: 10px; padding: 8px; border-radius: 14px; background: var(--active); } .fl-row .av { width: 42px; height: 42px; flex: none; }
.fl-t { flex: 1; min-width: 0; } .fl-t b { display: block; } .fl-t small { color: var(--muted); font-size: 12.5px; display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fl-row button { height: 32px; padding: 0 10px; border-radius: 16px; background: var(--blue, #1F6BFF); color: #fff; font-weight: 800; font-size: 12.5px; flex: none; }
.fl-mk { width: 46px; height: 46px; border-radius: 50%; border: 3px solid #fff; box-shadow: 0 4px 14px rgba(0,0,0,.35); background-size: cover; background-position: center; display: grid; place-items: center; color: #fff; font-weight: 800; position: relative; cursor: pointer; }
.fl-mk i { position: absolute; bottom: -18px; left: 50%; transform: translateX(-50%); white-space: nowrap; font: 700 11px system-ui; color: #111; background: #fff; padding: 1px 6px; border-radius: 8px; font-style: normal; }
.fl-tog { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 14px; background: rgba(31,107,255,.08); margin-bottom: 10px; } .fl-tog span { flex: 1; font-size: 14px; } .fl-tog small { display: block; color: var(--muted); font-size: 12px; }
.ai-bigmic { position: absolute; left: 50%; bottom: calc(76px + env(safe-area-inset-bottom)); transform: translateX(-50%); width: 76px; height: 76px; border-radius: 50%; background: var(--grad, linear-gradient(135deg, #1F6BFF, #8A2BE2)); color: #fff; display: grid; place-items: center; box-shadow: 0 10px 28px rgba(31,107,255,.45); z-index: 5; }
.ai-bigmic svg { width: 34px; height: 34px; } .ai-page { position: fixed; } .ai-msgs { padding-bottom: 110px !important; }
.av-ov { position: absolute; inset: 0; z-index: 30; background: radial-gradient(circle at 50% 45%, rgba(31,107,255,.35), rgba(8,12,28,.96) 65%), #0B1022; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 22px; color: #fff; padding: 24px; text-align: center; }
.av-orb { width: 170px; height: 170px; border-radius: 50%; background: radial-gradient(circle at 35% 35%, #fff 0, #8FB4FF 18%, #1F6BFF 55%, #8A2BE2 100%); box-shadow: 0 0 60px rgba(31,107,255,.7); transition: transform .12s; display: grid; place-items: center; }
.av-orb img { width: 70px; height: 70px; border-radius: 50%; } .av-ov.think .av-orb { animation: avSpin 1.2s linear infinite; } .av-ov.speak .av-orb { animation: avPulse .9s ease-in-out infinite; }
@keyframes avSpin { to { transform: rotate(360deg); } } @keyframes avPulse { 50% { transform: scale(1.08); } }
.av-st { font-size: 18px; font-weight: 800; min-height: 26px; } .av-tx { font-size: 15px; opacity: .85; max-width: 520px; max-height: 26vh; overflow: auto; line-height: 1.45; }
.av-btns { display: flex; gap: 14px; } .av-btns button { height: 52px; padding: 0 24px; border-radius: 26px; background: rgba(255,255,255,.14); color: #fff; font-weight: 800; font-size: 15px; } .av-btns .av-end { background: #EF4444; }
</style>`);

/* ---------- 1) Ovozli xabarni tahrirlab yuborish (qo'l bo'sh rejimda ✂️ tugmasi) ---------- */
const VoiceEdit = {
  async open(file, opts) {
    let buf;
    try { buf = await ctx().decodeAudioData(await file.arrayBuffer()); } catch { toast(t('ve_fail'), 2500); return sendMedia(file, 'voice', opts); }
    const D = buf.duration; let s0 = 0, s1 = D, boost = false, src = null, playT = 0, raf = 0;
    const ch = buf.getChannelData(0), N = 120, peaks = [];
    for (let i = 0; i < N; i++) { let m = 0; const a = Math.floor((i / N) * ch.length), b = Math.floor(((i + 1) / N) * ch.length); for (let k = a; k < b; k += 32) m = Math.max(m, Math.abs(ch[k])); peaks.push(m); }
    const pm = Math.max(...peaks, 0.01);
    modal(`<h3>✂️ ${esc(t('ve_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted small">${esc(t('ve_hint'))}</p>
      <div class="ve-wave" id="ve-wave"><canvas id="ve-cv"></canvas><div class="ve-sh" id="ve-shl"></div><div class="ve-sh" id="ve-shr"></div><div class="ve-ph hidden" id="ve-ph"></div><div class="ve-h" id="ve-h0"></div><div class="ve-h" id="ve-h1"></div></div>
      <div class="ve-info"><span id="ve-a">0:00</span><b id="ve-len"></b><span id="ve-b"></span></div>
      <div class="ve-row"><button class="btn-ghost14" id="ve-play">▶️ ${esc(t('ve_play'))}</button><button class="btn-ghost14" id="ve-boost">🔊 ${esc(t('ve_boost'))}</button></div>
      <div class="ve-row"><button class="btn-ghost14" id="ve-del">🗑 ${esc(t('ve_del'))}</button><button class="btn-primary" id="ve-send">${icon('send')} ${esc(t('ve_send'))}</button></div>`);
    const wv = $('#ve-wave'), cv = $('#ve-cv');
    const draw = () => {
      const w = wv.clientWidth, h = wv.clientHeight; cv.width = w * devicePixelRatio; cv.height = h * devicePixelRatio; const g = cv.getContext('2d'); g.scale(devicePixelRatio, devicePixelRatio);
      const bw = (w - 24) / N; g.translate(12, 0); for (let i = 0; i < N; i++) { const v = (peaks[i] / pm) * (boost ? 1 : 0.85), bh = Math.max(3, v * (h - 16)); const tt = (i / N) * D; g.fillStyle = tt >= s0 && tt <= s1 ? '#1F6BFF' : '#94A3B8'; g.fillRect(i * bw + 1, (h - bh) / 2, Math.max(1, bw - 2), bh); }
      const x0 = 12 + (s0 / D) * (w - 24), x1 = 12 + (s1 / D) * (w - 24); $('#ve-h0').style.left = x0 + 'px'; $('#ve-h1').style.left = x1 + 'px';
      $('#ve-shl').style.cssText = `left:0;width:${x0}px`; $('#ve-shr').style.cssText = `left:${x1}px;right:0`;
      $('#ve-a').textContent = fmtDur(s0); $('#ve-b').textContent = fmtDur(s1); $('#ve-len').textContent = fmtDur(s1 - s0);
    };
    requestAnimationFrame(draw);
    const drag = (el, which) => {
      el.addEventListener('pointerdown', (e) => { e.preventDefault(); el.setPointerCapture(e.pointerId); stopPlay(); });
      el.addEventListener('pointermove', (e) => { if (!el.hasPointerCapture(e.pointerId)) return; const r = wv.getBoundingClientRect(); const tt = Math.max(0, Math.min(D, ((e.clientX - r.left - 12) / (r.width - 24)) * D)); if (which) s1 = Math.max(s0 + 0.5, tt); else s0 = Math.min(s1 - 0.5, tt); draw(); });
    };
    drag($('#ve-h0'), 0); drag($('#ve-h1'), 1);
    const stopPlay = () => { try { src?.stop(); } catch {} src = null; cancelAnimationFrame(raf); $('#ve-ph')?.classList.add('hidden'); const b = $('#ve-play'); if (b) b.textContent = '▶️ ' + t('ve_play'); };
    $('#ve-play').onclick = () => {
      if (src) return stopPlay();
      const a = ctx(); src = a.createBufferSource(); src.buffer = buf; const gn = a.createGain(); gn.gain.value = boost ? Math.min(4, 0.95 / pm) : 1; src.connect(gn).connect(a.destination);
      src.start(0, s0, s1 - s0); playT = a.currentTime; src.onended = stopPlay; $('#ve-play').textContent = '⏹ ' + t('ve_stop'); $('#ve-ph').classList.remove('hidden');
      const tick = () => { if (!src) return; const tt = s0 + (a.currentTime - playT); $('#ve-ph').style.left = 12 + (tt / D) * (wv.clientWidth - 24) + 'px'; raf = requestAnimationFrame(tick); }; tick();
    };
    $('#ve-boost').onclick = () => { boost = !boost; $('#ve-boost').classList.toggle('on', boost); $('#ve-boost').textContent = (boost ? '✅ ' : '🔊 ') + t('ve_boost'); draw(); };
    $('#ve-del').onclick = () => { stopPlay(); closeModal(); };
    $('#ve-send').onclick = async () => {
      stopPlay(); $('#ve-send').disabled = true;
      try {
        const rate = 24000, len = Math.max(1, Math.round((s1 - s0) * rate));
        const off = new OfflineAudioContext(1, len, rate); const sn = off.createBufferSource(); sn.buffer = buf; const gn = off.createGain(); gn.gain.value = boost ? Math.min(4, 0.95 / pm) : 1; sn.connect(gn).connect(off.destination); sn.start(0, s0, s1 - s0);
        const out = await off.startRendering(); const wav = VoiceEdit.wav(out.getChannelData(0), rate);
        const wf = []; const d2 = out.getChannelData(0); for (let i = 0; i < 40; i++) { let m = 0; const a = Math.floor((i / 40) * d2.length), b = Math.floor(((i + 1) / 40) * d2.length); for (let k = a; k < b; k += 16) m = Math.max(m, Math.abs(d2[k])); wf.push(m); }
        const mx = Math.max(...wf, 0.01);
        closeModal(); sendMedia(new File([wav], `voice-${Date.now()}.wav`, { type: 'audio/wav' }), 'voice', { ...opts, duration: s1 - s0, meta: { waveform: wf.map((v) => +Math.min(1, Math.max(0.12, v / mx)).toFixed(2)) } });
      } catch { closeModal(); sendMedia(file, 'voice', opts); }
    };
    new MutationObserver((_, o) => { if ($('#modal').classList.contains('hidden')) { stopPlay(); o.disconnect(); } }).observe($('#modal'), { attributes: true, attributeFilter: ['class'] });
  },
  wav(f32, rate) {
    const n = f32.length, b = new ArrayBuffer(44 + n * 2), v = new DataView(b); const w = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
    w(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) { const s = Math.max(-1, Math.min(1, f32[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true); }
    return new Blob([b], { type: 'audio/wav' });
  },
};
{
  $('#rec-cancel')?.insertAdjacentHTML('beforebegin', `<button class="link-btn hidden" id="rec-edit">✂️ <span data-t20="ve_edit"></span></button>`);
  $$('[data-t20]').forEach((x) => (x.textContent = t(x.dataset.t20)));
  const baseLock = lockRecording; lockRecording = function () { baseLock(); if (Rec.kind === 'voice') $('#rec-edit')?.classList.remove('hidden'); };
  const baseStop = stopRecording; stopRecording = function (send) { $('#rec-edit')?.classList.add('hidden'); return baseStop(send); };
  $('#rec-edit')?.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); if (!Rec.active || Rec.kind !== 'voice') return; Rec.editNext = true; stopRecording(true); });
  const baseSM20 = sendMedia;
  sendMedia = function (blob, type, extra = {}) {
    if (type === 'voice' && Rec.editNext) { Rec.editNext = false; return VoiceEdit.open(blob, extra); }
    return baseSM20(blob, type, extra);
  };
}

/* ---------- 2) Pul o'tkazmalari: karta yuborish, pul yuborish (bank ilovasi orqali), pul so'rash ---------- */
const Pay = {
  luhn(n) { let s = 0; for (let i = 0; i < n.length; i++) { let d = +n[n.length - 1 - i]; if (i % 2) { d *= 2; if (d > 9) d -= 9; } s += d; } return s % 10 === 0; },
  bank(n) { return /^(8600|5614|6262)/.test(n) ? ['Uzcard', 'uzcard'] : /^9860/.test(n) ? ['Humo', 'humo'] : /^4/.test(n) ? ['Visa', 'visa'] : /^(5[1-5]|2[2-7])/.test(n) ? ['Mastercard', 'mc'] : [t('pay_card_t'), '']; },
  fmt: (n) => n.replace(/(\d{4})(?=\d)/g, '$1 '),
  mask: (n) => n.slice(0, 4) + ' •••• •••• ' + n.slice(-4),
  cards() { try { return JSON.parse(store.get('birga_cards') || '[]'); } catch { return []; } },
  setCards(l) { store.set('birga_cards', JSON.stringify(l.slice(0, 6))); },
  APPS: [['click', 'Click', '#00A3FF', 'air.com.ssdsoftwaresolutions.clickuz', 'https://my.click.uz/'], ['payme', 'Payme', '#33CCCC', 'uz.dida.payme', 'https://payme.uz/'], ['uzum', 'Uzum Bank', '#7000FF', 'uz.uzum.bank', 'https://uzumbank.uz/']],
  openApp(id) {
    const a = this.APPS.find((x) => x[0] === id); if (!a) return;
    if (isAndroid()) location.href = `intent://#Intent;action=android.intent.action.MAIN;category=android.intent.category.LAUNCHER;package=${a[3]};S.browser_fallback_url=${encodeURIComponent(a[4])};end`;
    else window.open(a[4], '_blank', 'noopener');
  },
  sheet() {
    modal(`<h3>💳 ${esc(t('pay_att'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="pay-opts">
      <button data-p="card"><span>💳</span><span><b>${esc(t('pay_mycard'))}</b><small>${esc(t('pay_mycard_sub'))}</small></span></button>
      <button data-p="send"><span>💸</span><span><b>${esc(t('pay_send'))}</b><small>${esc(t('pay_send_sub'))}</small></span></button>
      <button data-p="req"><span>🧾</span><span><b>${esc(t('pay_req'))}</b><small>${esc(t('pay_req_sub'))}</small></span></button></div><p class="pay-safe">🔒 ${esc(t('pay_safe'))}</p>`);
    $('#modal-card .pay-opts').onclick = (e) => { const k = e.target.closest('[data-p]')?.dataset.p; if (k === 'card') this.myCard(); if (k === 'send') this.send(); if (k === 'req') this.request(); };
  },
  cardForm(onDone) {
    modal(`<h3>➕ ${esc(t('pay_add_card'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <input class="field" id="pc-n" inputmode="numeric" autocomplete="cc-number" maxlength="19" placeholder="${esc(t('pay_card_num'))}">
      <input class="field" id="pc-h" maxlength="40" autocomplete="cc-name" placeholder="${esc(t('pay_card_holder'))}"><p class="err" id="pc-err"></p>
      <button class="btn-primary" id="pc-ok">${esc(t('save'))}</button><p class="pay-safe">🔒 ${esc(t('pay_cards_sub'))}</p>`);
    $('#pc-n').oninput = (e) => { const d = e.target.value.replace(/\D/g, '').slice(0, 16); e.target.value = this.fmt(d); };
    $('#pc-ok').onclick = () => {
      const n = $('#pc-n').value.replace(/\D/g, ''); if (n.length !== 16 || !this.luhn(n)) { $('#pc-err').textContent = t('pay_bad_card'); return; }
      const c = { n, h: $('#pc-h').value.trim().slice(0, 40), b: this.bank(n)[0] }; const l = this.cards().filter((x) => x.n !== n); l.unshift(c); this.setCards(l); onDone(c);
    };
    setTimeout(() => $('#pc-n')?.focus(), 80);
  },
  myCard() {
    const l = this.cards();
    const send = (c) => { closeModal(); emitSend({ chatId: S.current, type: 'text', text: `💳 ${this.fmt(c.n)}${c.h ? ' — ' + c.h : ''}`, meta: { card: c } }).catch((e) => toast(e.message)); };
    if (!l.length) return this.cardForm(send);
    modal(`<h3>💳 ${esc(t('pay_cards'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div id="pc-list">${l.map((c, i) => `<button class="pay-mini" data-i="${i}">💳<span><b>${esc(this.mask(c.n))}</b><small>${esc([c.b, c.h].filter(Boolean).join(' · '))}</small></span><span class="pm-x" data-x="${i}">✕</span></button>`).join('')}</div>
      <button class="btn-ghost14" id="pc-add">➕ ${esc(t('pay_add_card'))}</button><p class="pay-safe">🔒 ${esc(t('pay_cards_sub'))}</p>`);
    $('#pc-list').onclick = (e) => { const x = e.target.closest('[data-x]'); if (x) { e.stopPropagation(); const l2 = this.cards(); l2.splice(+x.dataset.x, 1); this.setCards(l2); return this.myCard(); } const b = e.target.closest('[data-i]'); if (b) send(l[+b.dataset.i]); };
    $('#pc-add').onclick = () => this.cardForm(send);
  },
  peerCards(chatId) {
    const seen = new Map();
    for (const m of [...(S.msgs.get(chatId) || [])].reverse()) if (m.meta?.card && m.sender_id !== S.me.id && !m.deleted && !seen.has(m.meta.card.n)) seen.set(m.meta.card.n, m.meta.card);
    return [...seen.values()];
  },
  amountForm(title, cb, preset = {}) {
    modal(`<h3>${title} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <input class="field" id="pa-amt" inputmode="numeric" placeholder="${esc(t('pay_amount'))}" value="${preset.amt ? fmtSum(preset.amt) : ''}">
      <input class="field" id="pa-note" maxlength="120" placeholder="${esc(t('pay_note'))}" value="${esc(preset.note || '')}"><button class="btn-primary" id="pa-ok">OK</button>`);
    $('#pa-amt').oninput = (e) => { const d = e.target.value.replace(/\D/g, '').slice(0, 11); e.target.value = d ? fmtSum(+d) : ''; };
    $('#pa-ok').onclick = () => { const amt = +$('#pa-amt').value.replace(/\D/g, ''); if (!(amt > 0)) return $('#pa-amt').focus(); cb(amt, $('#pa-note').value.trim()); };
    setTimeout(() => $('#pa-amt')?.focus(), 80);
  },
  request() {
    this.amountForm('🧾 ' + esc(t('pay_req')), (amt, note) => { closeModal(); emitSend({ chatId: S.current, type: 'text', text: `🧾 ${fmtSum(amt)} so‘m${note ? ' — ' + note : ''}`, meta: { pay: { k: 'req', amt, cur: 'UZS', note } } }).catch((e) => toast(e.message)); });
  },
  // pul yuborish: summa → kimning kartasiga → qaysi ilova (karta raqami nusxalanadi va ilova ochiladi) → "o'tkazdim" kartochkasi
  send(preset = {}, reqMsg = null) {
    const chatId = S.current;
    const go = (amt, note) => {
      const cards = preset.cards || this.peerCards(chatId);
      const pickApp = (card) => {
        modal(`<h3>💸 ${fmtSum(amt)} so‘m <button class="icon-btn" data-close>${icon('close')}</button></h3>
          ${card ? `<div class="pay-mini">💳<span><b>${esc(this.fmt(card.n))}</b><small>${esc([card.b, card.h].filter(Boolean).join(' · '))}</small></span></div>` : ''}
          <p class="muted small">${esc(t('pay_app'))}</p><div class="pay-apps">${this.APPS.map(([id, n, col]) => `<button data-app="${id}"><span style="background:${col}">${n[0]}</span>${esc(n)}</button>`).join('')}</div>
          <button class="btn-ghost14" data-app="other">🏦 ${esc(t('pay_other'))}</button><p class="pay-safe">🔒 ${esc(t('pay_safe'))}</p>`);
        $('#modal-card').onclick = async (e) => {
          const b = e.target.closest('[data-app]'); if (!b) return; const app = b.dataset.app;
          if (card) { try { await navigator.clipboard.writeText(card.n); } catch {} toast(t('pay_copied'), 4000); }
          if (app !== 'other') setTimeout(() => this.openApp(app), 400);
          setTimeout(() => this.confirmSent(chatId, amt, note, app, card, reqMsg), 900);
        };
      };
      if (cards.length === 1) return pickApp(cards[0]);
      if (cards.length > 1) {
        modal(`<h3>${esc(t('pay_to_card'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>${cards.map((c, i) => `<button class="pay-mini" data-i="${i}">💳<span><b>${esc(this.fmt(c.n))}</b><small>${esc([c.b, c.h].filter(Boolean).join(' · '))}</small></span></button>`).join('')}`);
        $('#modal-card').onclick = (e) => { const b = e.target.closest('[data-i]'); if (b) pickApp(cards[+b.dataset.i]); };
        return;
      }
      modal(`<h3>💳 ${esc(t('pay_to_card'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('pay_no_card'))}</p>
        <button class="btn-ghost14" id="pn-ask">🙏 ${esc(t('pay_ask_card'))}</button><input class="field" id="pn-n" inputmode="numeric" maxlength="19" placeholder="${esc(t('pay_card_num'))}"><p class="err" id="pn-err"></p><button class="btn-primary" id="pn-ok">OK</button>`);
      $('#pn-ask').onclick = () => { closeModal(); emitSend({ chatId, type: 'text', text: '🙏 ' + t('pay_ask_card') + ' 💳' }).catch(() => {}); };
      $('#pn-n').oninput = (e) => { e.target.value = this.fmt(e.target.value.replace(/\D/g, '').slice(0, 16)); };
      $('#pn-ok').onclick = () => { const n = $('#pn-n').value.replace(/\D/g, ''); if (n.length !== 16 || !this.luhn(n)) { $('#pn-err').textContent = t('pay_bad_card'); return; } pickApp({ n, h: '', b: this.bank(n)[0] }); };
    };
    if (preset.amt) return go(preset.amt, preset.note || '');
    this.amountForm('💸 ' + esc(t('pay_send')), go);
  },
  confirmSent(chatId, amt, note, app, card, reqMsg) {
    modal(`<h3>💸 ${fmtSum(amt)} so‘m <button class="icon-btn" data-close>${icon('close')}</button></h3><p>${esc(t('pay_done_q'))}</p><button class="btn-primary" id="pd-ok">✅ ${esc(t('pay_done'))}</button>`);
    $('#pd-ok').onclick = async () => {
      closeModal();
      try {
        if (reqMsg) await new Promise((res, rej) => S.socket.timeout(15000).emit('pay:status', { id: reqMsg.id, st: 'paid' }, (e, r) => (e || r?.error ? rej(e || new Error(r.error)) : res(r))));
        else await emitSend({ chatId, type: 'text', text: `💸 ${fmtSum(amt)} so‘m${note ? ' — ' + note : ''}`, meta: { pay: { k: 'sent', amt, cur: 'UZS', note, app, card: card?.n.slice(-4) } } });
      } catch (e) { toast(e.message || t('not_sent')); }
    };
  },
  html(m) {
    const out = m.sender_id === S.me?.id;
    if (m.meta?.card) {
      const c = m.meta.card, [bn, cls] = this.bank(c.n);
      return `<div class="pay-card ${cls}" data-pid="${m.id}"><div class="pc-top"><span>💳 ${esc(c.b || bn)}</span><span>Birga</span></div><div class="pc-num">${esc(this.fmt(c.n))}</div><div class="pc-h">${esc(c.h || '')}</div>
        <div class="pc-acts"><button data-pc="copy">${esc(t('pay_copy'))}</button>${out ? '' : `<button data-pc="send">💸 ${esc(t('pay_send'))}</button>`}</div></div>`;
    }
    const p = m.meta.pay, st = p.st || 'new';
    const btns = p.k === 'req'
      ? (!out && st === 'new' ? `<button data-pc="pay">💸 ${esc(t('pay_btn_pay'))}</button>` : '') + (out && st === 'paid' ? `<button data-pc="got">✅ ${esc(t('pay_btn_got'))}</button><button data-pc="no">${esc(t('pay_btn_no'))}</button>` : '')
      : (!out && st === 'new' ? `<button data-pc="got">✅ ${esc(t('pay_btn_got'))}</button><button data-pc="no">${esc(t('pay_btn_no'))}</button>` : '');
    return `<div class="pay-card pay ${p.k}" data-pid="${m.id}"><div class="pp-k">${p.k === 'req' ? '🧾 ' + esc(t('pay_req_t')) : '💸 ' + esc(t('pay_sent_t'))}${p.card ? ' · •••• ' + esc(p.card) : ''}${p.app ? ' · ' + esc(this.APPS.find((a) => a[0] === p.app)?.[1] || '') : ''}</div>
      <div class="pp-amt">${fmtSum(p.amt)} so‘m</div>${p.note ? `<div class="pp-note">${esc(p.note)}</div>` : ''}<span class="pp-st">${esc(t('pay_st_' + st))}</span>${btns ? `<div class="pc-acts">${btns}</div>` : ''}</div>`;
  },
};
{
  const baseMI20 = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI20(m, c, tail, gap);
    if (m.deleted || m.type !== 'text' || !(m.meta?.card || m.meta?.pay)) return h;
    return h.replace(/<span class="txt"[^>]*>[\s\S]*?<\/span>(?=<span class="meta)/, Pay.html(m));
  };
  $('#messages').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-pc]'); if (!b) return; e.stopPropagation();
    const id = +b.closest('[data-pid]').dataset.pid; const m = (S.msgs.get(S.current) || []).find((x) => x.id === id); if (!m) return;
    const k = b.dataset.pc;
    if (k === 'copy') { try { await navigator.clipboard.writeText(m.meta.card.n); toast(t('pay_copied'), 3000); } catch { prompt('', m.meta.card.n); } }
    if (k === 'send') Pay.send({ cards: [m.meta.card] });
    if (k === 'pay') Pay.send({ amt: m.meta.pay.amt, note: m.meta.pay.note, cards: Pay.peerCards(S.current) }, m);
    if (k === 'got' || k === 'no') S.socket.timeout(15000).emit('pay:status', { id, st: k }, (er, r) => { if (er || r?.error) toast(t('not_sent')); });
  }, true);
  const baseAttach20 = $('#btn-attach').onclick;
  $('#btn-attach').onclick = (e) => {
    baseAttach20(e);
    const sheet = $('#modal-card .att-sheet'); const c = S.chats.get(S.current); if (!sheet || !c || c.type === 'channel') return;
    sheet.querySelector('[data-at17="loc"], [data-at="poll"]')?.insertAdjacentHTML('afterend', `<button class="row-btn" data-at20="pay"><span class="ri c3">💳</span><span>${esc(t('pay_att'))}<small>${esc(t('pay_att_sub'))}</small></span></button>`);
    sheet.querySelector('[data-at20="pay"]')?.addEventListener('click', (ev) => { ev.stopPropagation(); Pay.sheet(); });
  };
}

/* ---------- 3) Hayot lentasi: do'stlar qayerda (rozilik bilan) ---------- */
const FriendsLoc = {
  on: () => !!S.me?.locShare, list: [], mk: new Map(), watch: null, lastSent: 0, lastPos: null, lastPlace: '', placeAt: 0,
  async toggle(on) {
    if (on && !confirm(t('fl_on_q'))) return false;
    try { const r = await api('/api/friends/share', { body: { on } }); S.me = { ...S.me, locShare: r.on }; toast(t(r.on ? 'fl_on' : 'fl_off'), 2500); this.sync(); return true; } catch (e) { toast(e.message); return false; }
  },
  sync() {
    if (this.on() && !document.hidden && navigator.geolocation) {
      if (this.watch == null) this.watch = navigator.geolocation.watchPosition((p) => this.got(p), () => {}, { enableHighAccuracy: true, maximumAge: 20000, timeout: 30000 });
    } else if (this.watch != null) { navigator.geolocation.clearWatch(this.watch); this.watch = null; }
  },
  async got(p) {
    const { latitude: lat, longitude: lon, accuracy: acc } = p.coords; const now = Date.now();
    const moved = !this.lastPos || Math.hypot((lat - this.lastPos[0]) * 111e3, (lon - this.lastPos[1]) * 85e3) > 30;
    if (now - this.lastSent < (moved ? 20e3 : 90e3)) return;
    this.lastSent = now; this.lastPos = [lat, lon];
    if (now - this.placeAt > 5 * 60e3 && typeof LiveLoc !== 'undefined') { this.placeAt = now; try { const a = await LiveLoc.addr(lat, lon); this.lastPlace = (a.name || a.addr || '').split(',').slice(0, 2).join(','); } catch {} }
    let bat; try { const b = await navigator.getBattery?.(); if (b) bat = Math.round(b.level * 100); } catch {}
    api('/api/friends/loc', { body: { lat, lon, acc, bat, place: this.lastPlace } }).catch(() => {});
  },
  async open() {
    await MapView.open(); await Promise.race([new Promise((r) => (MapView.map?.loaded() ? r() : MapView.map?.once('load', r))), new Promise((r) => setTimeout(r, 2500))]);
    try { const r = await api('/api/friends/loc'); this.list = r.friends; } catch { this.list = []; }
    this.paint(); this.sheet();
  },
  sheet() {
    const L = this.list.slice().sort((a, b) => b.at - a.at);
    const sh = $('#mp-sheet'); if (!sh) return;
    sh.innerHTML = `<div class="mp-sh-in"><h3 style="margin:0 0 8px">📍 ${esc(t('fl_title'))}</h3>
      <label class="fl-tog"><span>${esc(t('fl_share'))}<small>${esc(t('fl_share_sub'))}</small></span><input type="checkbox" id="fl-sw" ${this.on() ? 'checked' : ''}></label>
      ${!this.on() ? `<p class="muted small">${esc(t('fl_need_on'))}</p>` : ''}
      <div class="fl-list">${L.length ? L.map((f) => `<div class="fl-row" data-fu="${f.user.id}">${avatar({ ...f.user, online: false })}<div class="fl-t"><b>${esc(S.users.get(f.user.id)?.name || f.user.name)}</b><small>📍 ${esc(f.place || `${f.lat.toFixed(4)}, ${f.lon.toFixed(4)}`)}</small><small>🕒 ${esc(agoTxt(f.at))}${f.bat != null ? ` · 🔋 ${f.bat}%` : ''}</small></div><button data-fa="map">${esc(t('fl_open'))}</button><button data-fa="chat">${esc(t('fl_chat'))}</button></div>`).join('') : `<p class="empty-note">${esc(t('fl_empty'))}</p>`}</div></div>`;
    sh.classList.remove('hidden'); sh.dataset.fl = '1';
    $('#fl-sw').onchange = async (e) => { const ok = await this.toggle(e.target.checked); if (!ok) e.target.checked = this.on(); this.open(); };
    sh.querySelector('.fl-list').onclick = (e) => {
      const b = e.target.closest('[data-fa]'); if (!b) return; e.stopPropagation(); const uid = +b.closest('[data-fu]').dataset.fu; const f = this.list.find((x) => x.user.id === uid); if (!f) return;
      if (b.dataset.fa === 'map') MapView.map?.flyTo({ center: [f.lon, f.lat], zoom: 16 });
      if (b.dataset.fa === 'chat') { MapView.close(); typeof openUserChat === 'function' ? openUserChat(uid) : api('/api/chats', { body: { userId: uid } }).then(async (c) => { await loadChats(); openChat(c.id); }); }
    };
  },
  paint() {
    if (!MapView.map || !window.maplibregl) return;
    const ids = new Set(this.list.map((f) => f.user.id));
    for (const [id, m] of this.mk) if (!ids.has(id)) { m.remove(); this.mk.delete(id); }
    for (const f of this.list) {
      let m = this.mk.get(f.user.id);
      if (!m) {
        const el = document.createElement('div'); el.className = 'fl-mk'; const u = f.user;
        if (u.avatar) el.style.backgroundImage = `url('${u.avatar}')`; else { el.style.background = 'var(--grad)'; el.textContent = (u.name || '?').trim()[0]?.toUpperCase() || '?'; }
        el.insertAdjacentHTML('beforeend', `<i>${esc((u.name || '').split(' ')[0])}</i>`);
        el.onclick = (e) => { e.stopPropagation(); MapView.map.flyTo({ center: [f.lon, f.lat], zoom: 16 }); };
        m = new maplibregl.Marker({ element: el }).setLngLat([f.lon, f.lat]).addTo(MapView.map); this.mk.set(f.user.id, m);
      } else m.setLngLat([f.lon, f.lat]);
    }
    if (this.list.length && !this.fitted) { this.fitted = true; const b = new maplibregl.LngLatBounds(); this.list.forEach((f) => b.extend([f.lon, f.lat])); if (MapView.me) b.extend([MapView.me[0], MapView.me[1]]); MapView.map.fitBounds(b, { padding: 80, maxZoom: 15 }); }
  },
  upd(d) {
    if (d.off) this.list = this.list.filter((f) => f.user.id !== d.id);
    else { const u = S.users.get(d.id) || this.list.find((f) => f.user.id === d.id)?.user || { id: d.id, name: '' }; const f = { user: u, ...d }; delete f.id; const i = this.list.findIndex((x) => x.user.id === d.id); if (i >= 0) this.list[i] = { ...this.list[i], ...f, user: this.list[i].user }; else this.list.push(f); }
    if (!$('#map-page')?.classList.contains('hidden')) { this.paint(); if ($('#mp-sheet')?.dataset.fl === '1') this.sheet(); }
  },
};
{
  document.addEventListener('visibilitychange', () => FriendsLoc.sync());
  setInterval(() => { if (FriendsLoc.on() && !document.hidden && navigator.geolocation) navigator.geolocation.getCurrentPosition((p) => FriendsLoc.got(p), () => {}, { enableHighAccuracy: true, maximumAge: 15000, timeout: 20000 }); }, 30000);
  const baseLA20 = loadAliases; let started20 = false;
  loadAliases = async function () { await baseLA20(); if (!started20) { started20 = true; setTimeout(() => FriendsLoc.sync(), 2000); } };
  const baseCS20 = connectSocket;
  connectSocket = async function (...a) { const r = await baseCS20(...a); const s = S.socket; if (s && !s._v20) { s._v20 = true; s.on('friend:loc', (d) => FriendsLoc.upd(d)); } return r; };
  // xaritada "do'stlar" tugmasi
  const baseBuild = MapView.build.bind(MapView);
  MapView.build = function () { const first = !$('#map-page'); baseBuild(); if (first) { $('#mp-layer').insertAdjacentHTML('beforebegin', `<button class="mp-btn" id="mp-friends" title="">👥</button>`); $('#mp-friends').onclick = () => FriendsLoc.open(); } };
  // sozlamalarda
  const baseRS20 = renderSettings;
  renderSettings = function () {
    baseRS20();
    if (!$('#set-fl')) { const g = $('#set-privacy')?.parentElement; g?.insertAdjacentHTML('beforeend', `<button class="row-btn" id="set-fl"><span class="ri c7">📍</span><span><span data-t20="fl_title"></span><small id="set-fl-v"></small></span></button>`); $('#set-fl')?.addEventListener('click', () => FriendsLoc.open()); }
    $$('[data-t20]').forEach((x) => (x.textContent = t(x.dataset.t20))); const v = $('#set-fl-v'); if (v) v.textContent = FriendsLoc.on() ? t('fl_on').split(' — ')[0] + ' ✓' : t('fl_sub');
  };
}

/* ---------- 4) Birga yordamchi: pastda katta mikrofon — ovozli suhbat; chat tozalanmaguncha hammasini eslab qoladi ---------- */
{
  AI.save = function () { for (let n = 300; n >= 20; n = Math.floor(n / 2)) { try { store.set(this.key(), JSON.stringify(this.hist.slice(-n).map((m, i, a) => (i < a.length - 6 && m.image ? { ...m, image: undefined } : m)))); return; } catch {} } };
  const memMsgs = (hist) => {
    const all = hist.filter((m) => !m.gen && !m.err).map(({ role, content }) => ({ role, content: String(content || '') }));
    if (all.length <= 40) return all;
    const old = all.slice(0, -36), recent = all.slice(-36);
    let sum = old.map((m) => (m.role === 'user' ? 'Foydalanuvchi: ' : 'Yordamchi: ') + m.content.replace(/\s+/g, ' ').slice(0, 220)).join('\n');
    if (sum.length > 12000) sum = '…' + sum.slice(-12000);
    const first = { role: 'user', content: `(Avvalgi suhbatimizdan eslatma — buni eslab qol va kerak bo‘lsa foydalan, javob berma:)\n${sum}` };
    return [first, { role: 'assistant', content: 'Yaxshi, eslab qoldim.' }, ...(recent[0]?.role === 'assistant' ? recent.slice(1) : recent)];
  };
  AI.memMsgs = memMsgs;
  AI.ask = async function (fullImg) {
    this.busy = true; this.save(); this.render(); this.sendState();
    try {
      const msgs = memMsgs(this.hist);
      if (fullImg) msgs[msgs.length - 1].image = fullImg;
      const r = await api('/api/ai', { body: { messages: msgs, voice: this.hist[this.hist.length - 1]?.voice ? 1 : 0 } });
      this.hist.push({ role: 'assistant', content: r.text, sources: r.sources || [] });
    } catch (e) { this.hist.push({ role: 'assistant', content: e.status === 429 ? t('ai_limit') : t('ai_err'), err: 1 }); }
    this.busy = false; this.save(); this.render(); this.sendState();
    const last = this.hist[this.hist.length - 1];
    if (!AIVoice.on && Voice.cfg().auto && last?.role === 'assistant' && !last.err && !$('#ai-page')?.classList.contains('hidden')) this.say(this.hist.length - 1);
    return last;
  };
}
const AIVoice = {
  on: false, mr: null, stream: null, state: '',
  btn() {
    if ($('#ai-bigmic') || !$('#ai-page')) return;
    $('#ai-page').insertAdjacentHTML('beforeend', `<button class="ai-bigmic" id="ai-bigmic" aria-label="mic">${icon('mic')}</button>`);
    $('#ai-bigmic').onclick = () => this.start();
  },
  ui(state, txt = '') {
    this.state = state; let ov = $('#av-ov');
    if (!ov) { $('#ai-page').insertAdjacentHTML('beforeend', `<div class="av-ov" id="av-ov"><div class="av-st" id="av-st"></div><button class="av-orb" id="av-orb"><img src="${AI_LOGO}" alt=""></button><div class="av-tx" id="av-tx"></div><div class="av-btns"><button class="av-end" id="av-end">✕ ${esc(t('av_stop'))}</button></div></div>`); ov = $('#av-ov');
      $('#av-end').onclick = () => this.stop(); $('#av-orb').onclick = () => this.tapOrb(); }
    ov.className = 'av-ov ' + state; $('#av-st').textContent = t({ listen: 'av_listen', think: 'av_think', speak: 'av_speak', idle: 'av_tap' }[state] || 'av_tap'); if (txt != null) $('#av-tx').textContent = txt;
  },
  tapOrb() { if (this.state === 'speak') { Voice.stop(); this.listen(); } else if (this.state === 'listen') this.finish(); else if (this.state === 'idle') this.listen(); },
  async start() { if (this.on) return; this.on = true; Voice.stop(); this.ui('idle', ''); this.listen(); },
  stop() { this.on = false; this.kill(); Voice.stop(); $('#av-ov')?.remove(); },
  kill() { try { this.rec?.abort?.(); } catch {} this.rec = null; clearInterval(this.vad); try { if (this.mr && this.mr.state !== 'inactive') { this.mr.onstop = null; this.mr.stop(); } } catch {} this.mr = null; this.stream?.getTracks().forEach((x) => x.stop()); this.stream = null; },
  async listen() {
    if (!this.on) return; this.kill(); this.ui('listen', '');
    // server STT bo'lsa — yozib olib yuboramiz (har qanday telefonda, Birga ilovasida ham); bo'lmasa — brauzerning nutqni tanish xizmati
    if (!S.config.stt) {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { toast(t('av_no_stt'), 3500); return this.ui('idle', ''); }
      const r = new SR(); this.rec = r; r.lang = srTag(); r.interimResults = true; r.continuous = false; let txt = '';
      r.onresult = (e) => { txt = [...e.results].map((x) => x[0].transcript).join(''); $('#av-tx').textContent = txt; };
      r.onerror = (e) => { if (e.error === 'not-allowed') { toast(t('av_no_mic'), 3000); this.stop(); } };
      r.onend = () => { if (this.rec !== r) return; this.rec = null; if (!this.on) return; if (txt.trim()) this.ask(txt.trim()); else this.ui('idle', t('av_heard')); };
      try { r.start(); } catch { this.ui('idle', ''); }
      return;
    }
    try { this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); } catch { toast(t('av_no_mic'), 3000); return this.stop(); }
    if (!this.on) return this.kill();
    const chunks = []; const mime = pickMime('audio');
    try { this.mr = new MediaRecorder(this.stream, mime ? { mimeType: mime, audioBitsPerSecond: 48000 } : undefined); } catch { this.mr = new MediaRecorder(this.stream); }
    this.mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    this.mr.onstop = () => this.transcribe(new Blob(chunks, { type: (this.mr?.mimeType || 'audio/webm').split(';')[0] }));
    this.mr.start(250);
    // ovoz faolligi: gapirib bo'lgach ~1.3 soniya jim tursa — avtomatik to'xtaydi
    try {
      const a = ctx(), src = a.createMediaStreamSource(this.stream), an = a.createAnalyser(); an.fftSize = 512; src.connect(an); const buf = new Uint8Array(an.fftSize);
      let spoke = false, quiet = 0, t0 = Date.now(), base = 0.012;
      this.vad = setInterval(() => {
        an.getByteTimeDomainData(buf); let s = 0; for (const v of buf) s += ((v - 128) / 128) ** 2; const lvl = Math.sqrt(s / buf.length);
        const orb = $('#av-orb'); if (orb) orb.style.transform = `scale(${1 + Math.min(0.35, lvl * 4)})`;
        if (Date.now() - t0 < 500) { base = Math.max(base, lvl * 1.6); return; }
        if (lvl > base * 1.8 + 0.01) { spoke = true; quiet = 0; } else if (spoke) quiet += 80;
        if ((spoke && quiet > 850) || Date.now() - t0 > 30000 || (!spoke && Date.now() - t0 > 9000)) this.finish(spoke);
      }, 80);
    } catch {}
  },
  finish(spoke = true) { clearInterval(this.vad); if (this.rec) { try { this.rec.stop(); } catch {} return; } if (!this.mr) return; if (!spoke) { this.mr.onstop = null; this.kill(); return this.ui('idle', t('av_heard')); } try { this.mr.stop(); } catch {} this.stream?.getTracks().forEach((x) => x.stop()); },
  async transcribe(blob) {
    this.mr = null; if (!this.on) return; if (blob.size < 1500) return this.ui('idle', t('av_heard'));
    this.ui('think', '');
    try {
      // bitta so'rovda: ovoz → matn → javob (ikki marta borib-kelmaslik uchun — tezroq)
      const fd = new FormData(); fd.append('ask', '1'); try { fd.append('messages', JSON.stringify(AI.memMsgs ? AI.memMsgs(AI.hist.filter((m) => !m.err)) : [])); } catch {}
      fd.append('file', new File([blob], 'q.' + (blob.type.includes('mp4') ? 'm4a' : blob.type.includes('ogg') ? 'ogg' : 'webm'), { type: blob.type }));
      const r = await fetch('/api/ai/stt', { method: 'POST', headers: { Authorization: 'Bearer ' + S.token }, body: fd }); const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error === 'no_stt' ? t('av_no_stt') : t('ai_err'));
      const txt = String(j.text || '').trim(); if (!txt) return this.ui('idle', t('av_heard'));
      if (j.answer?.text) return this.answered(txt, j.answer);
      this.ask(txt);
    } catch (e) { toast(e.message, 3000); this.ui('idle', ''); }
  },
  answered(txt, ans) {
    if (!this.on) return;
    AI.hist = AI.hist.filter((m) => !m.err); AI.hist.push({ role: 'user', content: txt, voice: 1 }, { role: 'assistant', content: ans.text, sources: ans.sources || [] });
    try { AI.save(); AI.render(); AI.sendState(); } catch {}
    this.ui('speak', ans.text.replace(/[*#`_]/g, '').slice(0, 600));
    Voice.speak(ans.text, () => { if (this.on && this.state === 'speak') this.listen(); });
  },
  async ask(txt) {
    if (!this.on) return; this.ui('think', '“' + txt + '”');
    AI.hist = AI.hist.filter((m) => !m.err); AI.hist.push({ role: 'user', content: txt, voice: 1 });
    const last = await AI.ask();
    if (!this.on) return;
    if (!last || last.err || last.role !== 'assistant') return this.ui('idle', last?.content || '');
    this.ui('speak', last.content.replace(/[*#`_]/g, '').slice(0, 600));
    Voice.speak(last.content, () => { if (this.on && this.state === 'speak') this.listen(); });
  },
};
{
  const baseEnsure20 = AI.ensure.bind(AI);
  AI.ensure = function () { baseEnsure20(); AIVoice.btn(); };
  const baseClose20 = AI.close.bind(AI);
  AI.close = function () { AIVoice.stop(); return baseClose20(); };
}

/* ---------- 5) Birga ilovasida: telefonning o'z nutqni tanish va ovozli o'qish xizmati (kalitlarsiz ham ishlaydi) ---------- */
const NatSR = {
  ok: () => !!window.BirgaNative?.hasSpeech,
  cb: null,
  listen(h) { this.cb = h; window.birgaSR = (o) => this.cb?.(o); window.BirgaNative.listen(srTag()); },
  stop() { try { window.BirgaNative.stopListen(); } catch {} },
  cancel() { this.cb = null; try { window.BirgaNative.cancelListen(); } catch {} },
};
if (NatSR.ok()) {
  const baseKill = AIVoice.kill.bind(AIVoice);
  AIVoice.kill = function () { if (this.nat) { this.nat = false; NatSR.cancel(); } return baseKill(); };
  const baseListen = AIVoice.listen.bind(AIVoice);
  AIVoice.listen = async function () {
    if (S.config.stt || !this.on) return baseListen();
    this.kill(); this.ui('listen', ''); this.nat = true; let txt = '';
    NatSR.listen((o) => {
      if (!this.on || !this.nat) return;
      if (o.p != null) { txt = o.p; $('#av-tx').textContent = txt; }
      if (o.f != null) { this.nat = false; txt = o.f || txt; if (txt.trim()) this.ask(txt.trim()); else this.ui('idle', t('av_heard')); }
      if (o.e != null) { this.nat = false; if (o.e === 'perm') { toast(t('av_no_mic'), 3000); return this.stop(); } if (o.e === 'na') toast(t('av_no_stt'), 3500); if (txt.trim()) this.ask(txt.trim()); else this.ui('idle', t('av_heard')); }
    });
  };
  const baseFinish = AIVoice.finish.bind(AIVoice);
  AIVoice.finish = function (spoke) { if (this.nat) { NatSR.stop(); return; } return baseFinish(spoke); };
  // kichik mikrofon (yozish maydonida) — gapirganni matnga
  AI.listen = function () {
    if (this.natRec) { NatSR.stop(); return; }
    const inp = $('#ai-in'), base = inp.value ? inp.value + ' ' : ''; this.natRec = true; $('#ai-mic').classList.add('rec');
    const end = () => { this.natRec = false; $('#ai-mic')?.classList.remove('rec'); };
    NatSR.listen((o) => { const tx = o.f ?? o.p; if (tx != null) { inp.value = base + tx; inp.dispatchEvent(new Event('input')); } if (o.f != null || o.e != null) { end(); if (o.e === 'perm') toast(t('ai_no_mic'), 3000); } });
  };
}
if (window.BirgaNative?.speak) {
  const baseSpeak = Voice.speak.bind(Voice), baseStop = Voice.stop.bind(Voice);
  Voice.stop = function () { try { window.BirgaNative.stopSpeak(); } catch {} return baseStop(); };
  Voice.speak = async function (text, onEnd) {
    if (await this.check()) return baseSpeak(text, onEnd); // Azure o'zbekcha neyron ovozi ulangan — u eng yaxshisi
    this.stop();
    const clean = String(text || '').replace(/```[\s\S]*?```/g, ' ').replace(/https?:\/\/\S+/g, ' ').replace(/[*#`_>\[\]()|]/g, '').trim().slice(0, 3500);
    window.birgaTTS = () => { window.birgaTTS = null; onEnd?.(); };
    window.BirgaNative.speak(clean, this.lang(clean));
  };
}


/* ======================= v21: Hayot lentasi (yangi dizayn, pastki menyuda), Hamyon va pul o'tkazmalari hamma joyda ======================= */
try {
  Object.assign(I18N.uz, { tab_life: 'Hayot', lf_title: 'Hayot lentasi', lf_n: '{n} do‘st xaritada', lf_none: 'Hozircha hech kim', lf_vis: 'Ko‘rinaman', lf_hid: 'Yashirin', lf_far: '{d} uzoqda', lf_here: 'yoningizda', lf_write: 'Yozish', lf_go: 'Yo‘l', lf_off_t: 'Do‘stlaringiz qayerda?', lf_off: 'Joylashuvingizni do‘stlaringizga ko‘rsatishni yoqing — ular ham sizni ko‘radi. Faqat shaxsiy chatingiz bor odamlar ko‘radi, istalgan payt o‘chirasiz.', lf_on_btn: '📍 Yoqish', lf_empty_t: 'Do‘stlaringiz hali ko‘rinmayapti', lf_empty: 'Ular ham Birga’da “Hayot lentasi”ni yoqishi kerak. Do‘stingizni taklif qiling!', lf_invite: '🎁 Do‘stni taklif qilish', lf_me: 'Siz',
    pay_menu: 'Pul o‘tkazish', w_title: 'Hamyon', w_sub: 'Kartalaringiz va pul o‘tkazmalari', w_cards: 'Mening kartalarim', w_hist: 'O‘tkazmalar tarixi', w_none: 'Hali o‘tkazma yo‘q', w_send: '💸 Pul yuborish', w_req: '🧾 Pul so‘rash', w_pick: 'Kimga?', w_def: 'Asosiy', w_out: 'Yuborildi', w_in: 'Keldi', w_rq_out: 'So‘radingiz', w_rq_in: 'Sizdan so‘radi', w_how: 'Qanday ishlaydi: kartangizni qo‘shasiz → do‘stingizga yuborasiz yoki undan so‘raysiz → pul Click / Payme / Uzum ilovangizda o‘tadi, Birga chatida kvitansiya qoladi.', w_profile: '💸 Pul yuborish' });
  Object.assign(I18N.ru, { tab_life: 'Жизнь', lf_title: 'Лента жизни', lf_n: '{n} друзей на карте', lf_none: 'Пока никого', lf_vis: 'Видно', lf_hid: 'Скрыто', lf_far: '{d} от вас', lf_here: 'рядом', lf_write: 'Написать', lf_go: 'Маршрут', lf_off_t: 'Где ваши друзья?', lf_off: 'Включите показ местоположения друзьям — и вы увидите их. Видят только люди, с кем у вас личный чат. Отключить можно в любой момент.', lf_on_btn: '📍 Включить', lf_empty_t: 'Друзей пока не видно', lf_empty: 'Им тоже нужно включить «Ленту жизни». Пригласите друга!', lf_invite: '🎁 Пригласить друга', lf_me: 'Вы',
    pay_menu: 'Денежный перевод', w_title: 'Кошелёк', w_sub: 'Ваши карты и переводы', w_cards: 'Мои карты', w_hist: 'История переводов', w_none: 'Переводов пока нет', w_send: '💸 Отправить деньги', w_req: '🧾 Запросить деньги', w_pick: 'Кому?', w_def: 'Основная', w_out: 'Отправлено', w_in: 'Получено', w_rq_out: 'Вы запросили', w_rq_in: 'Запрос к вам', w_how: 'Как это работает: добавьте карту → отправьте другу или запросите → деньги переводятся в Click / Payme / Uzum, а в чате Birga остаётся квитанция.', w_profile: '💸 Отправить деньги' });
  Object.assign(I18N.en, { tab_life: 'Life', lf_title: 'Life feed', lf_n: '{n} friends on the map', lf_none: 'Nobody yet', lf_vis: 'Visible', lf_hid: 'Hidden', lf_far: '{d} away', lf_here: 'nearby', lf_write: 'Message', lf_go: 'Route', lf_off_t: 'Where are your friends?', lf_off: 'Turn on sharing your location with friends — and see theirs. Only people you have a private chat with can see it. Turn off anytime.', lf_on_btn: '📍 Turn on', lf_empty_t: 'No friends visible yet', lf_empty: 'They also need to turn on “Life feed”. Invite a friend!', lf_invite: '🎁 Invite a friend', lf_me: 'You',
    pay_menu: 'Money transfer', w_title: 'Wallet', w_sub: 'Your cards and transfers', w_cards: 'My cards', w_hist: 'Transfer history', w_none: 'No transfers yet', w_send: '💸 Send money', w_req: '🧾 Request money', w_pick: 'To whom?', w_def: 'Main', w_out: 'Sent', w_in: 'Received', w_rq_out: 'You requested', w_rq_in: 'Requested from you', w_how: 'How it works: add your card → send to a friend or request → money moves in Click / Payme / Uzum, a receipt stays in the Birga chat.', w_profile: '💸 Send money' });
} catch {}
document.head.insertAdjacentHTML('beforeend', `<style id="v21-css">
.life-page { position: fixed; inset: 0; z-index: 60; background: #0B1022; color: #fff; overflow: hidden; }
#life-map { position: absolute; inset: 0; }
#life-map .maplibregl-canvas { filter: invert(.93) hue-rotate(195deg) saturate(.75) brightness(1.05) contrast(.95); }
.life-page .maplibregl-ctrl-attrib { background: rgba(0,0,0,.35) !important; } .life-page .maplibregl-ctrl-attrib a { color: #aab; }
.lf-top { position: absolute; left: 12px; right: 12px; top: calc(10px + env(safe-area-inset-top)); display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 22px; background: rgba(15,23,42,.62); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); box-shadow: 0 10px 30px rgba(0,0,0,.35); z-index: 2; }
.lf-top .lf-x { width: 38px; height: 38px; border-radius: 50%; background: rgba(255,255,255,.1); color: #fff; display: grid; place-items: center; flex: none; } .lf-top .lf-x svg { width: 20px; height: 20px; }
.lf-tt { flex: 1; min-width: 0; } .lf-tt b { display: block; font-size: 17px; background: linear-gradient(90deg, #67E8F9, #A78BFA, #F472B6); -webkit-background-clip: text; background-clip: text; color: transparent; } .lf-tt small { color: #CBD5E1; font-size: 12.5px; }
.lf-pill { display: flex; align-items: center; gap: 6px; height: 34px; padding: 0 12px; border-radius: 17px; font-weight: 800; font-size: 12.5px; background: rgba(255,255,255,.1); color: #E2E8F0; flex: none; }
.lf-pill i { width: 9px; height: 9px; border-radius: 50%; background: #64748B; } .lf-pill.on { background: rgba(34,197,94,.18); color: #86EFAC; } .lf-pill.on i { background: #22C55E; box-shadow: 0 0 0 4px rgba(34,197,94,.25); animation: lfBlink 1.6s infinite; }
@keyframes lfBlink { 50% { box-shadow: 0 0 0 8px rgba(34,197,94,0); } }
.lf-me-btn { position: absolute; right: 14px; bottom: calc(196px + env(safe-area-inset-bottom)); width: 48px; height: 48px; border-radius: 50%; background: rgba(15,23,42,.7); backdrop-filter: blur(10px); color: #fff; display: grid; place-items: center; font-size: 20px; z-index: 2; box-shadow: 0 6px 18px rgba(0,0,0,.35); }
.lf-cards { position: absolute; left: 0; right: 0; bottom: calc(12px + env(safe-area-inset-bottom)); display: flex; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory; padding: 4px 16px 8px; z-index: 2; scrollbar-width: none; } .lf-cards::-webkit-scrollbar { display: none; }
.lf-card { flex: 0 0 min(300px, 82vw); scroll-snap-align: center; border-radius: 24px; padding: 14px; background: linear-gradient(160deg, rgba(30,41,59,.88), rgba(15,23,42,.92)); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); box-shadow: 0 14px 36px rgba(0,0,0,.45); border: 1px solid rgba(255,255,255,.08); color: #fff; text-align: left; }
.lf-card.sel { border-color: rgba(103,232,249,.7); box-shadow: 0 0 0 2px rgba(103,232,249,.35), 0 14px 36px rgba(0,0,0,.45); }
.lf-ch { display: flex; align-items: center; gap: 12px; } .lf-ch .av { width: 52px; height: 52px; flex: none; box-shadow: 0 0 0 3px var(--fr, #22C55E); }
.lf-cn { flex: 1; min-width: 0; } .lf-cn b { display: block; font-size: 16px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .lf-cn small { display: block; color: #94A3B8; font-size: 12.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lf-meta { display: flex; gap: 6px; flex-wrap: wrap; margin: 10px 0; } .lf-meta span { font-size: 12px; font-weight: 700; padding: 4px 9px; border-radius: 12px; background: rgba(255,255,255,.08); color: #E2E8F0; }
.lf-acts { display: flex; gap: 8px; } .lf-acts button { flex: 1; height: 38px; border-radius: 19px; font-weight: 800; font-size: 13px; color: #fff; background: rgba(255,255,255,.1); } .lf-acts button.pr { background: linear-gradient(90deg, #06B6D4, #8B5CF6); }
.lf-empty { flex: 0 0 min(340px, 90vw); margin: 0 auto; border-radius: 26px; padding: 18px; text-align: center; background: linear-gradient(160deg, rgba(30,41,59,.9), rgba(49,46,129,.9)); box-shadow: 0 14px 36px rgba(0,0,0,.45); }
.lf-empty .lf-ill { font-size: 46px; margin-bottom: 6px; } .lf-empty b { font-size: 17px; } .lf-empty p { color: #CBD5E1; font-size: 13.5px; line-height: 1.45; margin: 6px 0 12px; }
.lf-empty button { height: 44px; padding: 0 22px; border-radius: 22px; font-weight: 800; color: #fff; background: linear-gradient(90deg, #06B6D4, #8B5CF6); }
.lf-mk { position: relative; width: 56px; height: 56px; cursor: pointer; }
.lf-mk .r { position: absolute; inset: 0; border-radius: 50%; padding: 3px; background: conic-gradient(var(--fr, #22C55E), #A78BFA, var(--fr, #22C55E)); box-shadow: 0 8px 22px rgba(0,0,0,.5); }
.lf-mk .a { width: 100%; height: 100%; border-radius: 50%; background: #1E293B center/cover; display: grid; place-items: center; font: 900 20px system-ui; color: #fff; border: 2px solid #0B1022; box-sizing: border-box; }
.lf-mk .p { position: absolute; inset: -10px; border-radius: 50%; border: 2px solid var(--fr, #22C55E); opacity: 0; animation: lfPulse 2.2s infinite; } .lf-mk.old .p { display: none; }
@keyframes lfPulse { 0% { transform: scale(.7); opacity: .8; } 100% { transform: scale(1.4); opacity: 0; } }
.lf-mk .t { position: absolute; left: 50%; top: 62px; transform: translateX(-50%); white-space: nowrap; font: 800 11.5px system-ui; color: #fff; background: rgba(15,23,42,.8); padding: 3px 8px; border-radius: 10px; }
.lf-mk .t em { font-style: normal; color: #94A3B8; font-weight: 600; margin-left: 4px; }
.lf-mk.sel .r { transform: scale(1.12); } .lf-me { width: 22px; height: 22px; border-radius: 50%; background: #38BDF8; border: 3px solid #fff; box-shadow: 0 0 0 8px rgba(56,189,248,.25), 0 4px 12px rgba(0,0,0,.4); }
/* Hamyon */
.w-cards { display: flex; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory; padding: 4px 2px 10px; margin: 0 -2px; }
.w-card { flex: 0 0 260px; height: 156px; scroll-snap-align: start; border-radius: 20px; padding: 16px; color: #fff; position: relative; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 10px 24px rgba(0,0,0,.25); }
.w-card::after { content: ''; position: absolute; right: -40px; top: -40px; width: 160px; height: 160px; border-radius: 50%; background: rgba(255,255,255,.12); }
.w-card.uzcard { background: linear-gradient(135deg, #0EA5E9, #1E3A8A); } .w-card.humo { background: linear-gradient(135deg, #F97316, #B91C1C); } .w-card.visa { background: linear-gradient(135deg, #1E40AF, #0F172A); } .w-card.mc { background: linear-gradient(135deg, #DC2626, #F59E0B); } .w-card.other { background: linear-gradient(135deg, #475569, #0F172A); }
.w-card .wb { font-weight: 900; font-size: 15px; display: flex; justify-content: space-between; } .w-card .wc { width: 38px; height: 28px; border-radius: 6px; background: linear-gradient(135deg, #FDE68A, #D97706); margin: 12px 0 8px; }
.w-card .wn { font: 800 18px/1.2 ui-monospace, Menlo, monospace; letter-spacing: 1.5px; } .w-card .wh { margin-top: auto; font-size: 12.5px; opacity: .9; text-transform: uppercase; display: flex; justify-content: space-between; align-items: center; }
.w-card .wx { position: relative; z-index: 1; background: rgba(0,0,0,.2); color: #fff; border-radius: 12px; padding: 2px 8px; font-size: 12px; }
.w-add { flex: 0 0 140px; height: 156px; border-radius: 20px; border: 2px dashed var(--line, rgba(127,127,127,.4)); display: grid; place-items: center; color: var(--muted); font-weight: 800; background: none; }
.w-btns { display: flex; gap: 8px; margin: 4px 0 8px; } .w-btns button { flex: 1; height: 46px; border-radius: 16px; font-weight: 800; background: var(--active); color: inherit; } .w-btns button.pr { background: var(--grad); color: #fff; }
.w-hist { display: flex; flex-direction: column; gap: 6px; max-height: 34vh; overflow-y: auto; }
.w-row { display: flex; align-items: center; gap: 10px; padding: 8px; border-radius: 14px; background: var(--active); width: 100%; text-align: left; color: inherit; font: inherit; } .w-row .av { width: 38px; height: 38px; flex: none; }
.w-row .wt { flex: 1; min-width: 0; } .w-row .wt b { display: block; font-size: 14px; } .w-row .wt small { color: var(--muted); font-size: 12px; }
.w-row .wa { font-weight: 900; font-size: 15px; } .w-row .wa.in { color: #16A34A; } .w-row .wa.out { color: #DC2626; }
.pp-pay { background: linear-gradient(90deg, #059669, #0D9488) !important; color: #fff !important; }
</style>`);

/* ---------- Hamyon ---------- */
const Wallet = {
  async open() {
    const cards = Pay.cards();
    modal(`<h3>💳 ${esc(t('w_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted small">${esc(t('w_sub'))}</p>
      <h4 class="inv-h">${esc(t('w_cards'))}</h4><div class="w-cards" id="w-cards">${cards.map((c, i) => { const [bn, cls] = Pay.bank(c.n); return `<div class="w-card ${cls}"><div class="wb"><span>${esc(bn)}</span><span>Birga</span></div><div class="wc"></div><div class="wn">${esc(Pay.fmt(c.n))}</div><div class="wh"><span>${esc(c.h || '')}${i === 0 ? ` · ${esc(t('w_def'))}` : ''}</span><button class="wx" data-wx="${i}">✕</button></div></div>`; }).join('')}<button class="w-add" id="w-add">➕ ${esc(t('pay_add_card'))}</button></div>
      <div class="w-btns"><button class="pr" id="w-send">${esc(t('w_send'))}</button><button id="w-req">${esc(t('w_req'))}</button></div>
      <p class="pay-safe">🔒 ${esc(t('w_how'))}</p>
      <h4 class="inv-h">${esc(t('w_hist'))}</h4><div class="w-hist" id="w-hist"><p class="empty-note">…</p></div>`);
    $('#w-add').onclick = () => Pay.cardForm(() => this.open());
    $('#w-cards').onclick = (e) => { const x = e.target.closest('[data-wx]'); if (!x) return; if (!confirm(t('delete') + '?')) return; const l = Pay.cards(); l.splice(+x.dataset.wx, 1); Pay.setCards(l); this.open(); };
    $('#w-send').onclick = () => this.pickChat((id) => Pay.send());
    $('#w-req').onclick = () => this.pickChat((id) => Pay.request());
    try {
      const { list } = await api('/api/pay/history');
      $('#w-hist').innerHTML = list.length ? list.map((x) => { const p = x.pay; const out = (p.k === 'sent') === x.mine; const lbl = p.k === 'req' ? (x.mine ? 'w_rq_out' : 'w_rq_in') : (x.mine ? 'w_out' : 'w_in');
        return `<button class="w-row" data-wc="${x.chatId}">${avatar(x.who)}<span class="wt"><b>${esc(x.who?.name || '')}</b><small>${esc(t(lbl))} · ${esc(fmtWhen(x.at))}${p.note ? ' · ' + esc(p.note) : ''}</small></span><span class="wa ${p.k === 'req' ? '' : out ? 'out' : 'in'}">${p.k === 'req' ? '' : out ? '−' : '+'}${fmtSum(p.amt)}</span></button>`; }).join('') : `<p class="empty-note">${esc(t('w_none'))}</p>`;
      $('#w-hist').onclick = (e) => { const b = e.target.closest('[data-wc]'); if (b) { closeModal(); openChat(+b.dataset.wc); } };
    } catch { $('#w-hist').innerHTML = `<p class="empty-note">${esc(t('w_none'))}</p>`; }
  },
  pickChat(cb) {
    const chats = [...S.chats.values()].filter((c) => c.type === 'private' && !c.self).sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0));
    modal(`<h3>${esc(t('w_pick'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="pick1">${chats.map((c) => `<button data-c="${c.id}">${chatAvatar(c)}<b>${esc(chatTitle(c))}</b></button>`).join('') || `<p class="empty-note">—</p>`}</div>`);
    $('#modal-card .pick1').onclick = async (e) => { const id = +e.target.closest('[data-c]')?.dataset.c; if (!id) return; closeModal(); await openChat(id); setTimeout(() => cb(id), 250); };
  },
};
{
  // ⋮ menyu (chat ichida) — birinchi qatorda "Pul o'tkazish"
  const baseOpen = ChatMore.open.bind(ChatMore);
  ChatMore.open = function () {
    baseOpen(); const c = S.chats.get(S.current); const el = $('#ctx');
    if (!c || c.type === 'channel' || c.self || !el.classList.contains('chat-more')) return;
    el.insertAdjacentHTML('afterbegin', `<button data-cm="pay21"><span class="cm-e">💳</span>${esc(t('pay_menu'))}</button>`);
    el.querySelector('[data-cm="pay21"]').addEventListener('click', (e) => { e.stopPropagation(); el.classList.add('hidden'); el.classList.remove('chat-more'); Pay.sheet(); }, true);
  };
  // Sozlamalar — "Hamyon"
  const baseRS21 = renderSettings;
  renderSettings = function () {
    baseRS21();
    if (!$('#set-wallet')) { const g = $('#set-privacy')?.parentElement || $('#set-pin')?.parentElement; g?.insertAdjacentHTML('afterbegin', `<button class="row-btn" id="set-wallet"><span class="ri c3">💳</span><span><span data-t21="w_title"></span><small data-t21="w_sub"></small></span></button>`); $('#set-wallet')?.addEventListener('click', () => Wallet.open()); }
    $$('[data-t21]').forEach((x) => (x.textContent = t(x.dataset.t21)));
  };
  // Profil — "Pul yuborish" tugmasi
  const baseOP21 = openProfile;
  openProfile = async function (uid) {
    const r = await baseOP21(uid);
    if (uid && uid !== S.me?.id) setTimeout(() => {
      const acts = [...document.querySelectorAll('[data-pa="msg"]')].pop()?.parentElement; if (!acts || acts.querySelector('[data-pa="pay21"]')) return;
      acts.insertAdjacentHTML('beforeend', `<button data-pa="pay21" class="pp-pay">💸 ${esc(t('pay_send'))}</button>`);
      acts.querySelector('[data-pa="pay21"]').addEventListener('click', async (e) => { e.stopPropagation(); try { const c = await api('/api/chats', { body: { userId: uid } }); await loadChats(); closeProfilePage(); await openChat(c.id); setTimeout(() => Pay.send(), 250); } catch (er) { toast(er.message); } }, true);
    }, 60);
    return r;
  };
}

/* ---------- Hayot lentasi: alohida sahifa, pastki menyuda "Xarita" oldida ---------- */
const LifeFeed = {
  map: null, mk: new Map(), meMk: null, sel: 0, me: null,
  build() {
    if ($('#life-page')) return;
    document.body.insertAdjacentHTML('beforeend', `<div class="life-page hidden" id="life-page"><div id="life-map"></div>
      <div class="lf-top"><button class="lf-x" id="lf-back">${icon('back')}</button><div class="lf-tt"><b id="lf-t"></b><small id="lf-n"></small></div><button class="lf-pill" id="lf-pill"><i></i><span></span></button></div>
      <button class="lf-me-btn" id="lf-me">🎯</button><div class="lf-cards" id="lf-cards"></div></div>`);
    $('#lf-back').onclick = () => this.close();
    $('#lf-pill').onclick = async () => { await FriendsLoc.toggle(!FriendsLoc.on()); this.refresh(); };
    $('#lf-me').onclick = () => this.locate(true);
    $('#lf-cards').addEventListener('click', (e) => {
      const a = e.target.closest('[data-lf]'); const card = e.target.closest('[data-u]');
      if (a?.dataset.lf === 'on') { FriendsLoc.toggle(true).then(() => this.refresh()); return; }
      if (a?.dataset.lf === 'inv') { this.close(); typeof Invite !== 'undefined' ? Invite.open?.() : null; return; }
      if (!card) return; const f = FriendsLoc.list.find((x) => x.user.id === +card.dataset.u); if (!f) return;
      if (a?.dataset.lf === 'chat') { this.close(); api('/api/chats', { body: { userId: f.user.id } }).then(async (c) => { await loadChats(); openChat(c.id); }); return; }
      if (a?.dataset.lf === 'go') { this.close(); MapView.open({ place: { lat: f.lat, lng: f.lon, name: f.user.name, addr: f.place || '' } }); return; }
      this.focus(f.user.id, true);
    });
    let st; $('#lf-cards').addEventListener('scroll', () => { clearTimeout(st); st = setTimeout(() => { const box = $('#lf-cards'); const cs = [...box.querySelectorAll('[data-u]')]; const mid = box.scrollLeft + box.clientWidth / 2; const best = cs.sort((a, b) => Math.abs(a.offsetLeft + a.offsetWidth / 2 - mid) - Math.abs(b.offsetLeft + b.offsetWidth / 2 - mid))[0]; if (best && +best.dataset.u !== this.sel) this.focus(+best.dataset.u, false); }, 160); });
  },
  async open() {
    this.build(); $('#life-page').classList.remove('hidden'); pushOverlay('life'); this.paintTop(); this.cards();
    try { await MapView.lib(); } catch { toast(t('map_fail'), 3000); }
    if (!this.map && window.maplibregl) {
      this.map = new maplibregl.Map({ container: 'life-map', style: 'https://tiles.openfreemap.org/styles/positron', center: [71.6726, 40.9983], zoom: 11, pitch: 30, attributionControl: { compact: true } });
      await new Promise((r) => { this.map.once('load', r); setTimeout(r, 3000); });
    } else this.map?.resize();
    this.locate(false); this.refresh(true);
  },
  close(fromPop) { $('#life-page')?.classList.add('hidden'); if (!fromPop) popOverlay('life'); },
  async refresh(fit) { try { const r = await api('/api/friends/loc'); FriendsLoc.list = r.friends; } catch {} this.paint(); this.cards(); if (fit) this.fit(); },
  paintTop() {
    if (!$('#lf-t')) return;
    $('#lf-t').textContent = '✨ ' + t('lf_title'); const n = FriendsLoc.list.length; $('#lf-n').textContent = n ? tf('lf_n', { n }) : t('lf_none');
    const on = FriendsLoc.on(); $('#lf-pill').classList.toggle('on', on); $('#lf-pill span').textContent = t(on ? 'lf_vis' : 'lf_hid');
  },
  fresh(at) { const m = (Date.now() - at) / 60000; return m < 5 ? '#22C55E' : m < 60 ? '#F59E0B' : '#94A3B8'; },
  dist(f) { if (!this.me) return null; const d = Math.hypot((f.lat - this.me[1]) * 111.2, (f.lon - this.me[0]) * 111.2 * Math.cos((f.lat * Math.PI) / 180)); return d < 0.15 ? t('lf_here') : tf('lf_far', { d: d < 1 ? Math.round(d * 1000) + ' m' : d < 20 ? d.toFixed(1).replace('.', ',') + ' km' : Math.round(d) + ' km' }); },
  locate(fly) {
    navigator.geolocation?.getCurrentPosition((p) => {
      this.me = [p.coords.longitude, p.coords.latitude]; if (!this.map) return;
      if (!this.meMk) { const el = document.createElement('div'); el.className = 'lf-me'; this.meMk = new maplibregl.Marker({ element: el }).setLngLat(this.me).addTo(this.map); } else this.meMk.setLngLat(this.me);
      if (fly) this.map.flyTo({ center: this.me, zoom: 15 }); this.cards();
    }, () => {}, { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 });
  },
  paint() {
    this.paintTop(); if (!this.map || !window.maplibregl) return;
    const L = FriendsLoc.list, ids = new Set(L.map((f) => f.user.id));
    for (const [id, m] of this.mk) if (!ids.has(id)) { m.remove(); this.mk.delete(id); }
    for (const f of L) {
      const u = S.users.get(f.user.id) || f.user; let m = this.mk.get(f.user.id); const col = this.fresh(f.at);
      if (!m) {
        const el = document.createElement('div'); el.className = 'lf-mk';
        el.innerHTML = `<i class="p"></i><div class="r"><div class="a"></div></div><span class="t"></span>`;
        el.onclick = (e) => { e.stopPropagation(); this.focus(f.user.id, true, true); };
        m = new maplibregl.Marker({ element: el, anchor: 'center' }).setLngLat([f.lon, f.lat]).addTo(this.map); this.mk.set(f.user.id, m);
      } else m.setLngLat([f.lon, f.lat]);
      const el = m.getElement(); el.style.setProperty('--fr', col); el.classList.toggle('old', col === '#94A3B8'); el.classList.toggle('sel', this.sel === f.user.id);
      const a = el.querySelector('.a'); if (u.avatar) { a.style.backgroundImage = `url('${u.avatar}')`; a.textContent = ''; } else { a.style.background = 'linear-gradient(135deg,#06B6D4,#8B5CF6)'; a.textContent = (u.name || '?').trim()[0]?.toUpperCase() || '?'; }
      el.querySelector('.t').innerHTML = `${esc((u.name || '').split(' ')[0])}<em>${esc(agoTxt(f.at))}</em>`;
    }
  },
  cards() {
    const box = $('#lf-cards'); if (!box) return;
    const L = FriendsLoc.list.slice().sort((a, b) => b.at - a.at);
    const offCard = `<div class="lf-empty"><div class="lf-ill">🗺️✨</div><b>${esc(t('lf_off_t'))}</b><p>${esc(t('lf_off'))}</p><button data-lf="on">${esc(t('lf_on_btn'))}</button></div>`;
    if (!FriendsLoc.on() && !L.length) { box.innerHTML = offCard; return; }
    if (!L.length) { box.innerHTML = `<div class="lf-empty"><div class="lf-ill">👋🌍</div><b>${esc(t('lf_empty_t'))}</b><p>${esc(t('lf_empty'))}</p><button data-lf="inv">${esc(t('lf_invite'))}</button></div>`; return; }
    box.innerHTML = L.map((f) => { const u = S.users.get(f.user.id) || f.user; const d = this.dist(f);
      return `<div class="lf-card${this.sel === f.user.id ? ' sel' : ''}" data-u="${f.user.id}" style="--fr:${this.fresh(f.at)}"><div class="lf-ch">${avatar({ ...u, online: false })}<div class="lf-cn"><b>${esc(u.name || '')}</b><small>📍 ${esc(f.place || `${f.lat.toFixed(4)}, ${f.lon.toFixed(4)}`)}</small></div></div>
        <div class="lf-meta"><span>🕒 ${esc(agoTxt(f.at))}</span>${d ? `<span>🧭 ${esc(d)}</span>` : ''}${f.bat != null ? `<span>${f.bat < 20 ? '🪫' : '🔋'} ${f.bat}%</span>` : ''}${f.acc ? `<span>± ${f.acc} m</span>` : ''}</div>
        <div class="lf-acts"><button class="pr" data-lf="chat">💬 ${esc(t('lf_write'))}</button><button data-lf="go">🧭 ${esc(t('lf_go'))}</button></div></div>`; }).join('') + (FriendsLoc.on() ? '' : offCard);
  },
  focus(uid, fly, scroll) {
    this.sel = uid; const f = FriendsLoc.list.find((x) => x.user.id === uid); if (!f) return;
    if (fly && this.map) this.map.flyTo({ center: [f.lon, f.lat], zoom: 15.5, speed: 1.4 });
    this.paint(); $$('#lf-cards [data-u]').forEach((c) => c.classList.toggle('sel', +c.dataset.u === uid));
    if (scroll) $(`#lf-cards [data-u="${uid}"]`)?.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
  },
  fit() {
    const L = FriendsLoc.list; if (!this.map || !L.length) return;
    const b = new maplibregl.LngLatBounds(); L.forEach((f) => b.extend([f.lon, f.lat])); if (this.me) b.extend(this.me);
    this.map.fitBounds(b, { padding: { top: 110, bottom: 230, left: 50, right: 50 }, maxZoom: 15, duration: 900 });
  },
};
{
  // pastki menyu: "Hayot" — "Xarita" dan oldin
  const mapBtn = $('#bottom-nav [data-tab="map"]');
  (mapBtn || $('#bottom-nav [data-tab="settings"]'))?.insertAdjacentHTML('beforebegin', `<button data-tab="life"><span class="nb"><svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 2a7 7 0 0 1 7 7c0 4.6-5.1 10.7-6.2 12a1 1 0 0 1-1.6 0C10.1 19.7 5 13.6 5 9a7 7 0 0 1 7-7Zm0 4a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z"/><circle cx="19" cy="4.5" r="2.5" fill="#22C55E"/></svg></span><span data-t21="tab_life"></span></button>`);
  $$('[data-t21]').forEach((x) => (x.textContent = t(x.dataset.t21)));
  const baseTab21 = setTab, baseRaw21 = setTab.raw; setTab = function (name) { if (name === 'life') { LifeFeed.open(); return; } return baseTab21(name); }; setTab.raw = baseRaw21;
  $('#bottom-nav [data-tab="life"]')?.addEventListener('click', (e) => { e.stopPropagation(); LifeFeed.open(); }, true);
  // orqaga tugmasi
  OV_CLOSE.life = () => LifeFeed.close(true);
  // jonli yangilanish, xaritadagi 👥 tugmasi ham shu sahifani ochadi
  const baseUpd = FriendsLoc.upd.bind(FriendsLoc);
  FriendsLoc.upd = function (d) { baseUpd(d); const lp = $('#life-page'); if (lp && !lp.classList.contains('hidden')) { LifeFeed.paint(); LifeFeed.cards(); } };
  FriendsLoc.open = () => LifeFeed.open();
}


/* ======================= v22: mini pleyer, namoz vaqtlari, valyuta kursi, chatni o'chirish, bir nechta akkaunt, telefon kontaktlari, qo'ng'iroq sifati ======================= */
try {
  Object.assign(I18N.uz, { mp_at: '{t} da', pr_title: 'Namoz vaqtlari', pr_bomdod: 'Bomdod', pr_quyosh: 'Quyosh', pr_peshin: 'Peshin', pr_asr: 'Asr', pr_shom: 'Shom', pr_xufton: 'Xufton', pr_left: '{t} qoldi', pr_now: 'hozir', pr_src: 'Manba', pr_err: 'Namoz vaqtlarini olib bo‘lmadi', pr_need: 'Avval hududingizni tanlang', pr_h: 'soat', ac_back: 'Akkauntga qaytish',
    fx_title: 'Valyuta kurslari', fx_sub: 'Markaziy bankning bugungi rasmiy kursi', fx_err: 'Kursni olib bo‘lmadi', fx_calc: 'Hisoblash', fx_sum: 'so‘m',
    dc_title: 'Chatni o‘chirish', dc_q: 'Bu chat va yozishmalar ro‘yxatingizdan o‘chiriladi. Foydalanuvchi bloklanmaydi — yozsa, chat qayta paydo bo‘ladi.', dc_both: '{n} uchun ham o‘chirish', dc_ok: 'O‘chirish', dc_done: 'Chat o‘chirildi',
    ac_title: 'Akkauntlar', ac_add: 'Akkaunt qo‘shish', ac_max: 'Ko‘pi bilan 5 ta akkaunt', ac_cur: 'hozirgi', ac_sw: 'Akkaunt almashtirildi', ac_rm: 'Ro‘yxatdan olib tashlash',
    kc_title: 'Kontaktlaringiz Birga’da', kc_sub: 'Telefoningizdagi kontaktlardan Birga’dan foydalanayotganlar', kc_none: 'Telefon kontaktlaringizdan hali hech kim Birga’da emas — ularni taklif qiling!', kc_btn: '📇 Telefon kontaktlarini ulash', kc_perm: 'Kontaktlarga ruxsat berilmadi', kc_write: 'Yozish' });
  Object.assign(I18N.ru, { mp_at: 'в {t}', pr_title: 'Время намаза', pr_bomdod: 'Фаджр', pr_quyosh: 'Восход', pr_peshin: 'Зухр', pr_asr: 'Аср', pr_shom: 'Магриб', pr_xufton: 'Иша', pr_left: 'через {t}', pr_now: 'сейчас', pr_src: 'Источник', pr_err: 'Не удалось получить время намаза', pr_need: 'Сначала выберите регион', pr_h: 'ч', ac_back: 'Вернуться в аккаунт',
    fx_title: 'Курсы валют', fx_sub: 'Официальный курс Центрального банка на сегодня', fx_err: 'Не удалось получить курс', fx_calc: 'Посчитать', fx_sum: 'сум',
    dc_title: 'Удалить чат', dc_q: 'Чат и переписка удалятся из вашего списка. Пользователь не блокируется — если напишет, чат появится снова.', dc_both: 'Удалить и для {n}', dc_ok: 'Удалить', dc_done: 'Чат удалён',
    ac_title: 'Аккаунты', ac_add: 'Добавить аккаунт', ac_max: 'Не больше 5 аккаунтов', ac_cur: 'текущий', ac_sw: 'Аккаунт переключён', ac_rm: 'Убрать из списка',
    kc_title: 'Ваши контакты в Birga', kc_sub: 'Кто из контактов телефона пользуется Birga', kc_none: 'Из ваших контактов пока никого нет в Birga — пригласите их!', kc_btn: '📇 Подключить контакты телефона', kc_perm: 'Нет доступа к контактам', kc_write: 'Написать' });
  Object.assign(I18N.en, { mp_at: 'at {t}', pr_title: 'Prayer times', pr_bomdod: 'Fajr', pr_quyosh: 'Sunrise', pr_peshin: 'Dhuhr', pr_asr: 'Asr', pr_shom: 'Maghrib', pr_xufton: 'Isha', pr_left: 'in {t}', pr_now: 'now', pr_src: 'Source', pr_err: 'Could not load prayer times', pr_need: 'Choose your region first', pr_h: 'h', ac_back: 'Back to account',
    fx_title: 'Exchange rates', fx_sub: 'Today’s official Central Bank rate', fx_err: 'Could not load rates', fx_calc: 'Convert', fx_sum: 'UZS',
    dc_title: 'Delete chat', dc_q: 'The chat and messages are removed from your list. The user is not blocked — if they write, the chat comes back.', dc_both: 'Also delete for {n}', dc_ok: 'Delete', dc_done: 'Chat deleted',
    ac_title: 'Accounts', ac_add: 'Add account', ac_max: 'Up to 5 accounts', ac_cur: 'current', ac_sw: 'Account switched', ac_rm: 'Remove from list',
    kc_title: 'Your contacts on Birga', kc_sub: 'Phone contacts who use Birga', kc_none: 'None of your phone contacts are on Birga yet — invite them!', kc_btn: '📇 Connect phone contacts', kc_perm: 'No access to contacts', kc_write: 'Message' });
} catch {}
document.head.insertAdjacentHTML('beforeend', `<style id="v22-css">
.mini-pl { display: flex; align-items: center; gap: 10px; height: 46px; padding: 0 12px; background: var(--panel, #fff); border-bottom: 1px solid var(--line, rgba(127,127,127,.18)); position: relative; z-index: 4; }
.mini-pl .mpp { width: 34px; height: 34px; display: grid; place-items: center; color: var(--blue, #1F6BFF); background: none; flex: none; } .mini-pl .mpp svg { width: 22px; height: 22px; }
.mini-pl .mpt { flex: 1; min-width: 0; text-align: left; background: none; color: inherit; font: inherit; } .mini-pl .mpt b { font-size: 14.5px; } .mini-pl .mpt span { color: var(--muted); font-size: 13.5px; margin-left: 6px; }
.mini-pl .mps { height: 24px; padding: 0 7px; border: 2px solid var(--blue, #1F6BFF); color: var(--blue, #1F6BFF); border-radius: 8px; font-weight: 900; font-size: 12px; background: none; flex: none; }
.mini-pl .mpx { width: 32px; height: 32px; display: grid; place-items: center; color: var(--muted); background: none; flex: none; } .mini-pl .mpx svg { width: 18px; height: 18px; }
.mini-pl i { position: absolute; left: 0; bottom: 0; height: 2px; background: var(--blue, #1F6BFF); width: 0; }
#pane-chats .pane-head { gap: 6px; } #pane-chats .pane-head .brand { margin-right: auto; min-width: 0; }
.tchip { display: flex; align-items: center; gap: 4px; height: 34px; padding: 0 9px; border-radius: 17px; background: rgba(31,107,255,.1); color: var(--text); font-weight: 800; font-size: 13px; flex: none; white-space: nowrap; } .tchip span { font-size: 16px; } .tchip small { font-size: 11px; font-weight: 700; color: var(--muted); }
#pane-chats .wx-chip { margin-right: 0; height: 34px; padding: 0 9px; font-size: 13px; }
#pane-chats .pane-head { padding-left: 12px; padding-right: 10px; } .tchip { padding: 0 8px; } .pr2 { display: flex; flex-direction: column; line-height: 1.05; font-style: normal; } .pr2 small { font-size: 10px; font-weight: 800; color: #059669; } .pr2 b { font-size: 13px; }
@media (max-width: 420px) { #pane-chats .brand span { font-size: 19px; } #pane-chats .brand img { width: 30px; height: 30px; } .tchip, #pane-chats .wx-chip, #pane-chats #btn-new-top { padding: 0 7px; } }
.pr-list { display: flex; flex-direction: column; gap: 6px; margin: 8px 0; }
.pr-row { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 16px; background: var(--active, rgba(127,127,127,.1)); } .pr-row b { flex: 1; font-size: 15.5px; } .pr-row span { font: 800 18px ui-monospace, Menlo, monospace; } .pr-row em { font-style: normal; font-size: 20px; width: 28px; text-align: center; }
.pr-row.next { background: linear-gradient(90deg, #059669, #0D9488); color: #fff; box-shadow: 0 8px 20px rgba(5,150,105,.3); } .pr-row.next small { color: #D1FAE5; } .pr-row.past { opacity: .55; } .pr-row small { display: block; font-size: 12px; font-weight: 600; color: var(--muted); }
.pr-head { text-align: center; } .pr-head b { font-size: 26px; display: block; } .pr-head small { color: var(--muted); }
.fx-list { display: flex; flex-direction: column; gap: 6px; margin: 8px 0; }
.fx-row { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 14px; background: var(--active, rgba(127,127,127,.1)); } .fx-row .fl { font-size: 24px; width: 32px; text-align: center; } .fx-row .fn { flex: 1; min-width: 0; } .fx-row .fn b { display: block; } .fx-row .fn small { color: var(--muted); font-size: 12px; }
.fx-row .fr { text-align: right; } .fx-row .fr b { font: 800 16px ui-monospace, Menlo, monospace; display: block; } .fx-row .fr small { font-size: 12px; font-weight: 700; } .fx-up { color: #16A34A; } .fx-dn { color: #DC2626; }
.fx-calc { display: flex; gap: 8px; align-items: center; margin-top: 6px; } .fx-calc input { flex: 1; } .fx-calc select { height: 46px; border-radius: 14px; padding: 0 8px; background: var(--active); color: inherit; border: 0; font: inherit; } .fx-out { font-weight: 900; font-size: 18px; text-align: center; margin: 8px 0 0; }
.ac-list { display: flex; flex-direction: column; gap: 6px; } .ac-row { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 14px; background: var(--active); width: 100%; color: inherit; font: inherit; text-align: left; } .ac-row .av { width: 40px; height: 40px; flex: none; }
.ac-row .at { flex: 1; min-width: 0; } .ac-row .at b { display: block; } .ac-row .at small { color: var(--muted); font-size: 12px; } .ac-row .ac-on { color: #16A34A; font-weight: 800; font-size: 12px; } .ac-row .ac-x { background: none; color: var(--muted); font-size: 16px; padding: 4px 8px; }
.pp-acc { margin: 12px 16px; padding: 12px; border-radius: 18px; background: var(--panel, rgba(127,127,127,.06)); } .pp-acc h4 { margin: 0 0 8px; font-size: 14px; color: var(--muted); }
.kc-box { margin: 8px 12px; padding: 12px; border-radius: 18px; background: linear-gradient(135deg, rgba(31,107,255,.08), rgba(138,43,226,.08)); } .kc-box h4 { margin: 0; font-size: 15px; } .kc-box > small { color: var(--muted); font-size: 12.5px; }
.kc-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; } .kc-row .av { width: 42px; height: 42px; flex: none; } .kc-row .kt { flex: 1; min-width: 0; } .kc-row .kt small { color: var(--muted); display: block; font-size: 12px; } .kc-row button { height: 32px; padding: 0 12px; border-radius: 16px; background: var(--grad); color: #fff; font-weight: 800; font-size: 12.5px; }
.dc-both { display: flex; align-items: center; gap: 10px; margin: 10px 0 14px; font-weight: 600; }
</style>`);
const hhmm = (d) => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;

/* ---------- 1) Ovozli / video xabar uchun mini pleyer (Telegram kabi): kim, qachon, tezlik, yopish ---------- */
const MiniPl = {
  info: null, src: null,
  ensure() {
    let b = $('#mini-pl'); if (b) return b;
    document.body.insertAdjacentHTML('beforeend', `<div class="mini-pl hidden" id="mini-pl"><button class="mpp" id="mp-pp"></button><button class="mpt" id="mp-t"></button><button class="mps" id="mp-sp"></button><button class="mpx" id="mp-x">${icon('close')}</button><i id="mp-bar"></i></div>`);
    b = $('#mini-pl');
    $('#mp-pp').onclick = () => { const a = this.media(); if (!a) return; a.paused ? a.play().catch(() => {}) : a.pause(); this.paint(); };
    $('#mp-sp').onclick = () => { setVoiceRate(); const r = voiceRate(); const a = this.media(); if (a && roundPlaying) a.playbackRate = r; this.paint(); };
    $('#mp-x').onclick = () => { stopPlayer(); stopRound(); this.hide(); };
    $('#mp-t').onclick = async () => { const i = this.info; if (!i) return; if (S.current !== i.chatId) await openChat(i.chatId); setTimeout(() => { const el = $(`.msg[data-id="${i.id}"]`); el?.scrollIntoView({ behavior: 'smooth', block: 'center' }); el?.animate([{ opacity: 0.4 }, { opacity: 1 }], 900); }, 300); };
    return b;
  },
  media() { return player?.audio || roundPlaying?.querySelector('video') || null; },
  host() { return $('#app').classList.contains('show-chat') || matchMedia('(min-width: 761px)').matches && S.current ? $('#chat-head') : $('#pane-chats .pane-head'); },
  hide() { $('#mini-pl')?.classList.add('hidden'); this.info = null; this.src = null; },
  paint() {
    const a = this.media(); const el = player?.el || roundPlaying;
    if (!a) return this.hide();
    const b = this.ensure();
    const key = player?.src || a.currentSrc || a.src;
    if (key !== this.src) { // yangi ijro — kim va qachon yuborganini eslab qolamiz
      this.src = key; const msgEl = el?.closest?.('.msg'); const m = msgEl && msgOf(msgEl);
      if (m) { const u = m.sender_id === S.me?.id ? S.me : S.users.get(m.sender_id); this.info = { id: m.id, chatId: m.chat_id || S.current, name: u?.name || chatTitle(S.chats.get(S.current)) || '', at: m.created_at }; }
      else this.info = { name: '', at: Date.now(), chatId: S.current };
    }
    const host = this.host(); if (host && b.previousElementSibling !== host) host.insertAdjacentElement('afterend', b);
    b.classList.remove('hidden');
    $('#mp-pp').innerHTML = icon(a.paused ? 'play' : 'pause');
    $('#mp-t').innerHTML = `<b>${esc(this.info?.name || '')}</b><span>${esc(tf('mp_at', { t: fmtTime(this.info?.at || Date.now()) }))}</span>`;
    $('#mp-sp').textContent = (voiceRate() === 1 ? '1' : voiceRate()) + 'X';
    const d = isFinite(a.duration) && a.duration > 0 ? a.duration : 0; $('#mp-bar').style.width = d ? (a.currentTime / d) * 100 + '%' : '0';
  },
};
setInterval(() => { try { if (player || roundPlaying || !$('#mini-pl')?.classList.contains('hidden')) MiniPl.paint(); } catch {} }, 250);

/* ---------- 2) Namoz vaqtlari (muslim.uz) va 3) valyuta kursi (Markaziy bank) — tepada, ob-havo oldida ---------- */
const PR_KEYS = ['bomdod', 'quyosh', 'peshin', 'asr', 'shom', 'xufton'];
const PR_ICO = { bomdod: '🌄', quyosh: '☀️', peshin: '🕛', asr: '🌤', shom: '🌇', xufton: '🌙' };
const Prayer = {
  data: null,
  chip() {
    let b = $('#pr-chip'); const wx = $('#wx-chip') || $('#btn-new-top'); if (!wx) return;
    if (!b) { wx.insertAdjacentHTML('beforebegin', `<button class="tchip" id="pr-chip"></button>`); b = $('#pr-chip'); b.onclick = () => this.open(); }
    const n = this.next();
    b.innerHTML = n ? `<span>🕌</span><i class="pr2"><small>${esc(t('pr_' + n.k))}</small><b>${esc(n.t)}</b></i>` : `<span>🕌</span>`;
    b.title = t('pr_title');
  },
  times() { // bugungi vaqtlar (Date)
    const d = this.data; if (!d?.times) return [];
    const base = new Date(); return PR_KEYS.map((k) => { const [h, m] = d.times[k].split(':').map(Number); const x = new Date(base); x.setHours(h, m, 0, 0); return { k, t: d.times[k], at: x }; });
  },
  next() { const L = this.times().filter((x) => x.k !== 'quyosh'); if (!L.length) return null; const nowT = Date.now(); return L.find((x) => x.at.getTime() > nowT) || { ...L[0], tomorrow: true }; },
  async load() { if (!S.me?.region) { this.data = null; this.chip(); return; } try { const d = await api('/api/prayer'); this.data = d.times ? d : null; } catch { this.data = null; } this.chip(); },
  async open() {
    if (!S.me?.region) { toast(t('pr_need')); return WX.pick(); }
    if (!this.data) await this.load();
    const d = this.data; if (!d) return modal(`<h3>🕌 ${esc(t('pr_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="empty-note">${esc(t('pr_err'))}</p>`);
    const n = this.next(), nowT = Date.now();
    const left = n ? Math.max(0, Math.round(((n.tomorrow ? n.at.getTime() + 864e5 : n.at.getTime()) - nowT) / 60000)) : 0;
    const lt = left >= 60 ? `${Math.floor(left / 60)} ${t('pr_h')} ${left % 60} ${t('min')}` : `${left} ${t('min')}`;
    modal(`<h3>🕌 ${esc(t('pr_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="pr-head"><small>📍 ${esc(d.region || d.place || '')} · ${esc(new Date().toLocaleDateString(locTag(), { day: 'numeric', month: 'long' }))}${d.hijri ? ' · ' + esc(d.hijri) : ''}</small>
      ${n ? `<b>${esc(t('pr_' + n.k))} — ${esc(n.t)}</b><small>${esc(tf('pr_left', { t: lt }))}</small>` : ''}</div>
      <div class="pr-list">${this.times().map((x) => `<div class="pr-row${n && x.k === n.k && !n.tomorrow ? ' next' : x.at.getTime() < nowT ? ' past' : ''}"><em>${PR_ICO[x.k]}</em><b>${esc(t('pr_' + x.k))}</b><span>${esc(x.t)}</span></div>`).join('')}</div>
      <p class="tiny muted" style="text-align:center">${esc(t('pr_src'))}: ${esc(d.src || '')}</p>
      <button class="btn-ghost14" id="pr-reg">📍 ${esc(t('wx_change'))}</button>`);
    $('#pr-reg').onclick = () => WX.pick();
  },
};
const FX_FLAG = { USD: '🇺🇸', EUR: '🇪🇺', RUB: '🇷🇺', GBP: '🇬🇧', CNY: '🇨🇳', KZT: '🇰🇿', TRY: '🇹🇷', KRW: '🇰🇷', AED: '🇦🇪' };
const Rates = {
  data: null,
  chip() {
    let b = $('#fx-chip'); const before = $('#pr-chip') || $('#wx-chip') || $('#btn-new-top'); if (!before) return;
    if (!b) { before.insertAdjacentHTML('beforebegin', `<button class="tchip" id="fx-chip"><span>💱</span></button>`); b = $('#fx-chip'); b.onclick = () => this.open(); }
    b.title = t('fx_title');
  },
  async load() { try { this.data = await api('/api/rates'); } catch { this.data = null; } this.chip(); },
  name(x) { return LANG === 'ru' ? x.ru : LANG === 'en' ? x.en : x.uz; },
  async open() {
    if (!this.data || Date.now() - (this.loadedAt || 0) > 3600e3) { await this.load(); this.loadedAt = Date.now(); }
    const d = this.data; if (!d?.list) return modal(`<h3>💱 ${esc(t('fx_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="empty-note">${esc(t('fx_err'))}</p>`);
    const f = (n) => Number(n).toLocaleString('ru-RU', { maximumFractionDigits: 2 }).replace(/,/g, '.');
    modal(`<h3>💱 ${esc(t('fx_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted small">${esc(t('fx_sub'))} · ${esc(d.date || '')}</p>
      <div class="fx-list">${d.list.map((x) => `<div class="fx-row"><span class="fl">${FX_FLAG[x.c] || '💵'}</span><span class="fn"><b>${x.nominal > 1 ? x.nominal + ' ' : '1 '}${esc(x.c)}</b><small>${esc(this.name(x) || '')}</small></span><span class="fr"><b>${f(x.rate)}</b><small class="${x.diff > 0 ? 'fx-up' : x.diff < 0 ? 'fx-dn' : ''}">${x.diff > 0 ? '▲ +' : x.diff < 0 ? '▼ ' : ''}${x.diff ? f(x.diff) : '—'}</small></span></div>`).join('')}</div>
      <div class="fx-calc"><input class="field" id="fx-n" inputmode="decimal" placeholder="100" value="100"><select id="fx-c">${d.list.map((x) => `<option value="${x.c}">${x.c}</option>`).join('')}</select></div><p class="fx-out" id="fx-out"></p>
      <p class="tiny muted" style="text-align:center">${esc(t('pr_src'))}: ${esc(d.src)} (cbu.uz)</p>`);
    const calc = () => { const x = d.list.find((y) => y.c === $('#fx-c').value); const n = Number(String($('#fx-n').value).replace(',', '.')) || 0; $('#fx-out').textContent = `${f(n)} ${x.c} = ${f(Math.round((n * x.rate) / x.nominal))} ${t('fx_sum')}`; };
    $('#fx-n').oninput = calc; $('#fx-c').onchange = calc; calc();
  },
};
{
  const baseUC22 = UserCount.set.bind(UserCount);
  UserCount.set = function (n) { baseUC22(n); Prayer.chip(); Rates.chip(); };
  const baseWXL22 = WX.load.bind(WX); WX.load = async function () { await baseWXL22(); Prayer.load(); };
  setInterval(() => { if (!document.hidden) Prayer.chip(); }, 30000);
  const baseLA22 = loadAliases; let st22 = false;
  loadAliases = async function () { await baseLA22(); if (!st22) { st22 = true; Rates.chip(); Prayer.load(); } };
}

/* ---------- 4) Chatni o'chirish (bloklamasdan) ---------- */
const DelChat = {
  open(chatId) {
    const c = S.chats.get(chatId); if (!c) return; const peer = c.type === 'private' && !c.self ? (S.users.get(c.peer?.id) || c.peer) : null;
    modal(`<h3>🗑 ${esc(t('dc_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('dc_q'))}</p>
      ${peer ? `<label class="dc-both"><input type="checkbox" id="dc-both"> ${esc(tf('dc_both', { n: peer.name || '' }))}</label>` : ''}
      <button class="btn-primary" id="dc-ok" style="background:#DC2626">🗑 ${esc(t('dc_ok'))}</button>`);
    $('#dc-ok').onclick = async () => {
      try { await api(`/api/chats/${chatId}/delete`, { body: { both: !!$('#dc-both')?.checked } }); closeModal(); this.removed(chatId); toast(t('dc_done')); } catch (e) { toast(e.message); }
    };
  },
  removed(chatId) { S.chats.delete(chatId); S.msgs.delete(chatId); if (S.current === chatId) { S.current = null; closeChat(); } renderChatList(); },
};
{
  const baseCM22 = chatMenu;
  chatMenu = function (chatId, x, y) {
    baseCM22(chatId, x, y); const c = S.chats.get(chatId); if (!c || c.self || c.type !== 'private') return; const el = $('#ctx');
    el.insertAdjacentHTML('beforeend', `<button data-a22="del" class="danger">🗑 ${esc(t('dc_title'))}</button>`);
    el.querySelector('[data-a22]').onclick = (e) => { e.stopPropagation(); el.classList.add('hidden'); DelChat.open(chatId); };
  };
  const baseCMo22 = ChatMore.open.bind(ChatMore);
  ChatMore.open = function () {
    baseCMo22(); const c = S.chats.get(S.current); const el = $('#ctx'); if (!c || c.self || c.type !== 'private' || !el.classList.contains('chat-more')) return;
    el.insertAdjacentHTML('beforeend', `<button data-cm="del22" class="danger"><span class="cm-e">🗑</span>${esc(t('dc_title'))}</button>`);
    el.querySelector('[data-cm="del22"]').addEventListener('click', (e) => { e.stopPropagation(); el.classList.add('hidden'); el.classList.remove('chat-more'); DelChat.open(c.id); }, true);
  };
  const baseCS22 = connectSocket;
  connectSocket = async function (...a) { const r = await baseCS22(...a); const s = S.socket; if (s && !s._v22) { s._v22 = true; s.on('chat:removed', ({ chatId }) => DelChat.removed(chatId)); } return r; };
}

/* ---------- 5) Bir nechta akkaunt (5 tagacha) ---------- */
const Accts = {
  list() { try { return JSON.parse(store.get('birga_accts') || '[]').filter((a) => a && a.token && a.id); } catch { return []; } },
  save(l) { store.set('birga_accts', JSON.stringify(l.slice(0, 5))); },
  upsert() {
    if (!S.me?.id || !S.token) return; const l = this.list().filter((a) => a.id !== S.me.id);
    l.unshift({ id: S.me.id, token: S.token, name: S.me.name || '', email: S.me.email || '', avatar: S.me.avatar || null }); this.save(l);
  },
  switchTo(id) {
    const a = this.list().find((x) => x.id === id); if (!a || a.id === S.me?.id) return;
    this.upsert(); try { window.BirgaNative?.clearToken?.(); } catch {}
    store.set('birga_token', a.token); store.set('birga_acc_sw', '1'); location.href = '/';
  },
  async add() {
    if (this.list().length >= 5) return toast(t('ac_max'), 3000);
    this.upsert(); try { window.BirgaNative?.clearToken?.(); } catch {}
    await fetch('/api/auth/forget', { method: 'POST', credentials: 'same-origin' }).catch(() => {});
    store.del('birga_token'); store.set('birga_adding', '1'); location.href = '/';
  },
  remove(id) { this.save(this.list().filter((a) => a.id !== id)); },
  html() {
    const l = this.list(); const cur = S.me?.id;
    return `<div class="ac-list">${l.map((a) => `<div class="ac-row" data-ac="${a.id}">${avatar({ id: a.id, name: a.name, avatar: a.avatar })}<span class="at"><b>${esc(a.name || a.email || '')}</b><small>${esc(a.email || '')}</small></span>${a.id === cur ? `<span class="ac-on">● ${esc(t('ac_cur'))}</span>` : `<button class="ac-x" data-acx="${a.id}" title="${esc(t('ac_rm'))}">✕</button>`}</div>`).join('')}</div>
      ${l.length < 5 ? `<button class="btn-ghost14" id="ac-add" style="margin-top:8px">➕ ${esc(t('ac_add'))}</button>` : `<p class="tiny muted">${esc(t('ac_max'))}</p>`}`;
  },
  bind(root) {
    root.querySelector('.ac-list')?.addEventListener('click', (e) => { const x = e.target.closest('[data-acx]'); if (x) { e.stopPropagation(); this.remove(+x.dataset.acx); root.querySelector('.pp-acc-in').innerHTML = this.html(); this.bind(root); return; } const r = e.target.closest('[data-ac]'); if (r) this.switchTo(+r.dataset.ac); });
    root.querySelector('#ac-add')?.addEventListener('click', () => this.add());
  },
};
{
  const baseRP22 = renderProfile;
  renderProfile = async function (el, user, opts = {}) {
    const r = await baseRP22(el, user, opts);
    if (opts.self && el && !el.querySelector('.pp-acc')) {
      Accts.upsert();
      const anchor = el.querySelector('.pp-cover'); anchor?.insertAdjacentHTML('afterend', `<div class="pp-acc"><h4>👥 ${esc(t('ac_title'))}</h4><div class="pp-acc-in">${Accts.html()}</div></div>`);
      Accts.bind(el.querySelector('.pp-acc'));
    }
    return r;
  };
  const baseLA22b = loadAliases; let st22b = false;
  loadAliases = async function () {
    await baseLA22b(); if (st22b) return; st22b = true; Accts.upsert();
    if (store.get('birga_acc_sw')) { store.del('birga_acc_sw'); toast(t('ac_sw'), 2000); }
    store.del('birga_adding');
  };
  // chiqishda — ro'yxatdagi boshqa akkauntga o'tadi
  const baseLogout22 = logout;
  logout = async function (silent) {
    const others = Accts.list().filter((a) => a.id !== S.me?.id);
    if (!others.length) { Accts.save([]); return baseLogout22(silent); }
    if (!silent && !confirm(t('confirm_logout'))) return;
    try { window.BirgaNative?.clearToken?.(); } catch {}
    await fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + S.token }, credentials: 'same-origin' }).catch(() => {});
    Accts.save(others); store.set('birga_token', others[0].token); location.href = '/';
  };
}

/* ---------- 6) Telefon kontaktlaridagi Birga foydalanuvchilari — Kontaktlar bo'limida ---------- */
const PhoneCt = {
  can: () => !!window.BirgaNative?.contacts || ('contacts' in navigator && 'ContactsManager' in window),
  cache() { try { return JSON.parse(store.get('birga_pct') || 'null'); } catch { return null; } },
  async read() {
    if (window.BirgaNative?.contacts) return new Promise((res) => { window.birgaContacts = (j) => { window.birgaContacts = null; res(j); }; window.BirgaNative.contacts(); setTimeout(() => res(null), 30000); });
    try { return (await navigator.contacts.select(['name', 'tel', 'email'], { multiple: true })).map((c) => ({ n: c.name?.[0] || '', p: c.tel || [], e: c.email || [] })); } catch { return null; }
  },
  async sync(user) {
    const list = await this.read(); if (!list) { if (user) toast(t('kc_perm'), 3000); return; }
    const phones = list.flatMap((c) => c.p || []), emails = list.flatMap((c) => c.e || []);
    try { const r = await api('/api/contacts/match', { body: { phones: [], emails, contacts: list.map((c) => ({ name: c.n || '', tel: c.p || [] })) } }); const names = new Map(); list.forEach((c) => [...(c.p || []), ...(c.e || [])].forEach((x) => names.set(String(x).replace(/\D/g, '').slice(-9) || String(x).toLowerCase(), c.n)));
      store.set('birga_pct', JSON.stringify({ at: Date.now(), users: r.users, checked: list.length })); r.users.forEach((u) => S.users.set(u.id, { ...(S.users.get(u.id) || {}), ...u })); this.paint(); } catch (e) { if (user) toast(e.message); }
  },
  paint() {
    const host = $('#contact-results'); if (!host) return; $('#kc-box')?.remove();
    const c = this.cache();
    const body = c ? (c.users.length ? c.users.map((u) => `<div class="kc-row">${avatar(u)}<span class="kt"><b>${esc(u.name)}</b><small>${u.username ? '@' + esc(u.username) : esc(lastSeen(S.users.get(u.id) || u))}</small></span><button data-kcu="${u.id}">${esc(t('kc_write'))}</button></div>`).join('') : `<p class="muted small">${esc(t('kc_none'))}</p>`)
      : `<button class="btn-ghost14" id="kc-go" style="margin-top:8px">${esc(t('kc_btn'))}</button>`;
    host.insertAdjacentHTML('beforebegin', `<div class="kc-box" id="kc-box"><h4>📇 ${esc(t('kc_title'))}${c ? ` · ${c.users.length}` : ''}</h4><small>${esc(t('kc_sub'))}</small>${body}</div>`);
    $('#kc-go')?.addEventListener('click', () => this.sync(true));
    $('#kc-box').addEventListener('click', async (e) => { const b = e.target.closest('[data-kcu]'); if (!b) return; const ch = await api('/api/chats', { body: { userId: +b.dataset.kcu } }); upsertChat(ch); setTab('chats'); openChat(ch.id); });
  },
};
{
  const baseTab22 = setTab, baseRaw22 = setTab.raw;
  const hook = () => { if (TAB === 'contacts' && PhoneCt.can()) { PhoneCt.paint(); const c = PhoneCt.cache(); if (window.BirgaNative?.contacts && (!c || Date.now() - c.at > 864e5)) PhoneCt.sync(false); } };
  setTab = function (name) { const r = baseTab22(name); setTimeout(hook, 50); return r; }; setTab.raw = baseRaw22 ? (n) => { const r = baseRaw22(n); setTimeout(hook, 50); return r; } : undefined;
}

/* ---------- 7) Xorijiy qo'ng'iroqlar: tarmoqqa qarab sifatni avtomatik moslash (qotib qolmasligi uchun) ---------- */
{
  let lvl = -1, last = null;
  setInterval(async () => {
    const pc = Call.pc; if (!pc || pc.connectionState !== 'connected') { lvl = -1; return; }
    try {
      const st = await pc.getStats(); let rtt = 0, lost = 0, sent = 0;
      st.forEach((r) => { if (r.type === 'candidate-pair' && r.nominated && r.currentRoundTripTime) rtt = r.currentRoundTripTime; if (r.type === 'remote-inbound-rtp') { lost += r.packetsLost || 0; } if (r.type === 'outbound-rtp') sent += r.packetsSent || 0; });
      const loss = last && sent > last.sent ? Math.max(0, (lost - last.lost) / (sent - last.sent)) : 0; last = { lost, sent };
      const want = rtt > 0.6 || loss > 0.12 ? 3 : rtt > 0.35 || loss > 0.05 ? 2 : rtt > 0.2 || loss > 0.02 ? 1 : 0;
      if (want === lvl) return; lvl = want;
      const V = [[900000, 1, 24], [500000, 1.5, 20], [250000, 2, 15], [120000, 3, 10]][want];
      for (const s of pc.getSenders()) {
        if (!s.track) continue; const p = s.getParameters(); p.encodings = p.encodings?.length ? p.encodings : [{}];
        if (s.track.kind === 'video') { p.encodings[0].maxBitrate = V[0]; p.encodings[0].scaleResolutionDownBy = V[1]; p.encodings[0].maxFramerate = V[2]; p.degradationPreference = 'maintain-framerate'; }
        else { p.encodings[0].maxBitrate = 32000; p.encodings[0].priority = 'high'; p.encodings[0].networkPriority = 'high'; }
        await s.setParameters(p).catch(() => {});
      }
    } catch {}
  }, 3000);
}

// akkaunt qo'shayotganda kirish oynasida — avvalgi akkauntga qaytish
if (!store.get('birga_token') && Accts.list().length) {
  const a = Accts.list()[0];
  $('#auth')?.insertAdjacentHTML('beforeend', `<button class="link-btn" id="ac-back" style="position:fixed;left:50%;bottom:calc(14px + env(safe-area-inset-bottom));transform:translateX(-50%);z-index:5">← ${esc(t('ac_back'))}: ${esc(a.name || a.email || '')}</button>`);
  $('#ac-back')?.addEventListener('click', () => { store.set('birga_token', a.token); location.href = '/'; });
}


/* ---------- Maxfiylik: kim oxirgi faollik vaqtimni va hikoyalarimni ko'radi ---------- */
Object.assign(I18N.uz, { pv_title: 'Maxfiylik', pv_seen: 'Oxirgi faollik vaqti', pv_story: 'Hikoyalarim', pv_who_seen: 'Oxirgi faollik vaqtimni kim ko‘radi?', pv_who_story: 'Hikoyalarimni kim ko‘radi?',
  pv_all: 'Hamma', pv_contacts: 'Kontaktlarim', pv_nobody: 'Hech kim', pv_custom: 'Faqat tanlanganlar', pv_contacts_hint: 'Saqlangan kontaktlaringiz va yozishgan odamlaringiz', pv_pick: 'Kimlar ko‘ra oladi', pv_pick_n: '{n} kishi tanlandi', pv_saved: 'Maxfiylik sozlamalari saqlandi', pv_seen_note: 'Ko‘ra olmaydiganlarga “yaqinda faol edi” deb ko‘rinadi', pv_none: 'Hali hech kim bilan yozishmagansiz' });
Object.assign(I18N.ru, { pv_title: 'Конфиденциальность', pv_seen: 'Время последней активности', pv_story: 'Мои истории', pv_who_seen: 'Кто видит время моей последней активности?', pv_who_story: 'Кто видит мои истории?',
  pv_all: 'Все', pv_contacts: 'Мои контакты', pv_nobody: 'Никто', pv_custom: 'Только выбранные', pv_contacts_hint: 'Сохранённые контакты и люди, с которыми вы переписывались', pv_pick: 'Кто может видеть', pv_pick_n: 'Выбрано: {n}', pv_saved: 'Настройки конфиденциальности сохранены', pv_seen_note: 'Остальные увидят «был(а) недавно»', pv_none: 'Вы ещё ни с кем не переписывались' });
Object.assign(I18N.en, { pv_title: 'Privacy', pv_seen: 'Last seen', pv_story: 'My stories', pv_who_seen: 'Who can see my last seen time?', pv_who_story: 'Who can see my stories?',
  pv_all: 'Everybody', pv_contacts: 'My contacts', pv_nobody: 'Nobody', pv_custom: 'Only selected people', pv_contacts_hint: 'Your saved contacts and people you have chatted with', pv_pick: 'Who can see', pv_pick_n: '{n} selected', pv_saved: 'Privacy settings saved', pv_seen_note: 'Others will see “last seen recently”', pv_none: 'You haven’t chatted with anyone yet' });
const Privacy = {
  st: null,
  async open() {
    const r = await api('/api/profile/privacy');
    this.st = { seen: { m: r.seen.m, sel: new Map(r.seen.users.map((u) => [u.id, u])) }, story: { m: r.story.m, sel: new Map(r.story.users.map((u) => [u.id, u])) } };
    this.paint();
  },
  people() {
    const m = new Map();
    for (const c of S.chats.values()) if (c.type === 'private' && !c.self && c.peer && !c.peer.deleted) m.set(c.peer.id, S.users.get(c.peer.id) || c.peer);
    for (const k of ['seen', 'story']) for (const [id, u] of this.st[k].sel) if (!m.has(id)) m.set(id, u);
    return [...m.values()].sort((a, b) => String(a.name || '').localeCompare(String(b.name || '')));
  },
  sec(k) {
    const st = this.st[k]; const ppl = this.people();
    return `<div class="pv-sec" data-k="${k}"><h4>${esc(t(k === 'seen' ? 'pv_who_seen' : 'pv_who_story'))}</h4>
      ${['all', 'contacts', 'nobody', 'custom'].map((m) => `<label class="pv-opt${st.m === m ? ' on' : ''}"><input type="radio" name="pv-${k}" value="${m}" ${st.m === m ? 'checked' : ''}><span><b>${esc(t('pv_' + m))}</b>${m === 'contacts' ? `<small>${esc(t('pv_contacts_hint'))}</small>` : ''}</span></label>`).join('')}
      ${k === 'seen' ? `<p class="pv-note">${esc(t('pv_seen_note'))}</p>` : ''}
      ${st.m === 'custom' ? `<div class="pv-pick"><small>${esc(t('pv_pick'))} · ${esc(t('pv_pick_n', { n: st.sel.size }))}</small>${ppl.length ? ppl.map((u) => `<label class="pv-u"><input type="checkbox" data-u="${u.id}" ${st.sel.has(u.id) ? 'checked' : ''}>${avatar({ ...u, online: false }, 'sm')}<b>${esc(u.name || '')}</b></label>`).join('') : `<p class="empty-note">${esc(t('pv_none'))}</p>`}</div>` : ''}</div>`;
  },
  paint() {
    modal(`<h3>🔒 ${esc(t('pv_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="pv-wrap">${this.sec('seen')}${this.sec('story')}</div><button class="btn-primary" id="pv-save">${esc(t('save'))}</button>`);
    const card = $('#modal-card');
    card.onchange = (e) => {
      const sec = e.target.closest('.pv-sec'); if (!sec) return; const st = this.st[sec.dataset.k];
      if (e.target.type === 'radio') { st.m = e.target.value; const y = card.querySelector('.pv-wrap')?.scrollTop || 0; this.paint(); const w = $('#modal-card .pv-wrap'); if (w) w.scrollTop = y; return; }
      if (e.target.dataset.u) { const id = +e.target.dataset.u; if (e.target.checked) st.sel.set(id, this.people().find((u) => u.id === id)); else st.sel.delete(id); const sm = sec.querySelector('.pv-pick small'); if (sm) sm.textContent = `${t('pv_pick')} · ${t('pv_pick_n', { n: st.sel.size })}`; }
    };
    $('#pv-save').onclick = async () => {
      try {
        const body = {}; for (const k of ['seen', 'story']) body[k] = { m: this.st[k].m, list: [...this.st[k].sel.keys()] };
        const u = await api('/api/profile/privacy', { body }); S.me = { ...S.me, ...u }; closeModal(); toast(t('pv_saved'), 2500); window.__privPaint?.();
      } catch (e) { toast(e.message); }
    };
  },
};
try { const st = document.createElement('style'); st.textContent = `.pv-wrap{display:grid;gap:14px;max-height:60vh;overflow:auto;margin-bottom:12px}.pv-sec h4{margin:4px 0 8px;font-size:15px}.pv-opt{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border-radius:12px;background:var(--panel-2);margin-bottom:6px;cursor:pointer}.pv-opt.on{outline:2px solid var(--accent,#2563EB)}.pv-opt small{display:block;color:var(--muted);font-size:12px;margin-top:2px}.pv-opt input{margin-top:3px}.pv-note{font-size:12px;color:var(--muted);margin:2px 4px 0}.pv-pick{display:grid;gap:4px;padding:8px;border-radius:12px;background:var(--panel-2)}.pv-pick small{color:var(--muted)}.pv-u{display:flex;align-items:center;gap:10px;padding:6px;border-radius:10px;cursor:pointer}.pv-u .av{width:32px;height:32px}`; document.head.appendChild(st); } catch {}
try { if (typeof I18N_PACK !== 'undefined' && I18N_PACK?.x) { if (I18N_PACK.x.inst) INST[LANG] = { ...INST.en, ...I18N_PACK.x.inst }; if (I18N_PACK.x.apk) APK_T[LANG] = { ...APK_T.en, ...I18N_PACK.x.apk }; } } catch {}
/* ---------- Huquqiy hujjatlar: maxfiylik siyosati va foydalanish shartlari ---------- */
try {
  Object.assign(I18N.uz, { lg_priv: 'Maxfiylik siyosati', lg_terms: 'Foydalanish shartlari', lg_docs: 'Huquqiy hujjatlar', lg_agree: 'Davom etish orqali siz {t} va {p}ga rozilik bildirasiz' });
  Object.assign(I18N.ru, { lg_priv: 'Политика конфиденциальности', lg_terms: 'Условия использования', lg_docs: 'Правовые документы', lg_agree: 'Продолжая, вы принимаете: {t}, {p}' });
  Object.assign(I18N.en, { lg_priv: 'Privacy Policy', lg_terms: 'Terms of Use', lg_docs: 'Legal', lg_agree: 'By continuing you agree to the {t} and {p}' });
} catch {}
const Legal = {
  lang: () => { const l = String(LANG || 'uz'); return l.startsWith('uz') || l === 'kaa' ? 'uz' : (l === 'ru' || (typeof LANG_FB !== 'undefined' && LANG_FB[l] === 'ru')) ? 'ru' : 'en'; },
  url: (k) => `/${k}.html#${Legal.lang()}`,
  a: (k, txt) => `<a href="${Legal.url(k)}" target="_blank" rel="noopener">${esc(txt)}</a>`,
  put() {
    const b = $('#btn-send-code'); if (b && !$('#lg-agree')) b.insertAdjacentHTML('afterend', '<p class="tiny muted lg-agree" id="lg-agree"></p>');
    const ag = $('#lg-agree'); if (ag) ag.innerHTML = LANG_BUILTIN.includes(LANG) ? esc(t('lg_agree')).replace('{t}', this.a('terms', t('lg_terms'))).replace('{p}', this.a('privacy', t('lg_priv'))) : `${esc(t('terms'))}<br>${this.a('terms', t('lg_terms'))} · ${this.a('privacy', t('lg_priv'))}`;
    const old = document.querySelector('p[data-i18n="terms"]'); if (old) old.style.display = 'none';
    const pv = $('#set-privacy'); if (pv && !$('#set-legal')) pv.insertAdjacentHTML('afterend', `<button class="row-btn" id="set-legal"><span class="ri c2"><svg><use href="#i-eye"/></svg></span><span><span data-lg="docs"></span><small><span data-lg="priv"></span> · <span data-lg="terms"></span></small></span></button>`);
    document.querySelectorAll('[data-lg]').forEach((e) => { e.textContent = t('lg_' + e.dataset.lg); });
    const sl = $('#set-legal'); if (sl) sl.onclick = () => modal(`<h3>📄 ${esc(t('lg_docs'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="lg-list">${this.a('privacy', '🔒 ' + t('lg_priv'))}${this.a('terms', '📜 ' + t('lg_terms'))}</div>`);
  },
};
try { const st = document.createElement('style'); st.textContent = `.lg-agree{text-align:center;margin:10px 4px 0;line-height:1.4}.lg-agree a{color:var(--accent,#3B82F6)}.lg-list{display:grid;gap:10px;margin:8px 0}.lg-list a{display:block;padding:14px;border-radius:12px;background:var(--bg2,#0001);text-decoration:none;color:inherit;font-weight:600}`; document.head.appendChild(st); } catch {}
try { Legal.put(); setTimeout(() => Legal.put(), 700); const baseRSlg = renderSettings; renderSettings = function (...a) { const r = baseRSlg.apply(this, a); try { Legal.put(); } catch {} return r; }; const baseCLlg = changeLang; changeLang = function (...a) { const r = baseCLlg.apply(this, a); try { Legal.put(); } catch {} return r; }; } catch {}
/* ======================= BILIM SINOVI: fanlar, qiziqishlar, aralash, IQ + reyting ======================= */
try {
  Object.assign(I18N.uz, { qz_title: 'Bilim sinovi', qz_sub: 'Bilimingiz va zehningizni sinang', qz_sci: 'Fanlar', qz_int: 'Qiziqishlar', qz_mix: 'Aralash', qz_mix_d: 'Hamma fanlardan aralash savollar', qz_iq: 'IQ test', qz_iq_d: 'Mantiq, so‘z va sonlar: 20 ta savol', qz_top: 'Reyting', qz_all: 'Umumiy',
    qz_pts: 'ball', qz_rank: 'O‘rningiz', qz_of: '{n} kishidan', qz_none: 'Hali hech kim o‘ynamagan — birinchi bo‘ling!', qz_again: 'Yana o‘ynash', qz_home: 'Bosh sahifa', qz_src: 'Manba', qz_time: 'Vaqt tugadi', qz_correct: 'To‘g‘ri javoblar', qz_new: 'Yangi', qz_start: 'Boshlash',
    qz_iq_res: 'Taxminiy IQ', qz_iq_note: 'Bu ko‘ngilochar mantiqiy test, rasmiy psixologik IQ test emas.', qz_acc: 'aniqlik', qz_games: 'o‘yin', qz_q: 'Savol', qz_loading: 'Savollar tayyorlanmoqda…', qz_quit: 'Testdan chiqasizmi? Natija saqlanmaydi.', qz_info: '20 ta savol · har biriga 20 soniya · ko‘rilgan savollar takrorlanmaydi', qz_lvl: 'Daraja', qz_l0: 'Aralash', qz_l1: 'Oson', qz_l2: 'O‘rta', qz_l3: 'Qiyin', qz_l4: 'Ekspert',
    qz_geography: 'Geografiya', qz_physics: 'Fizika', qz_chemistry: 'Kimyo', qz_biology: 'Biologiya', qz_astronomy: 'Astronomiya', qz_math: 'Matematika', qz_history: 'Tarix', qz_literature: 'Adabiyot', qz_uzbekistan: 'O‘zbekiston', qz_tech: 'Texnologiya', qz_sport: 'Sport', qz_animals: 'Hayvonot olami', qz_general: 'Umumiy bilim',
    qz_lv0: 'Yangi boshlovchi', qz_lv1: 'Havaskor', qz_lv2: 'Bilimdon', qz_lv3: 'Ekspert', qz_lv4: 'Akademik', qz_lv5: 'Daho', qz_iq0: 'Mashq qiling', qz_iq1: 'O‘rta', qz_iq2: 'O‘rtadan yuqori', qz_iq3: 'Yuqori', qz_iq4: 'Juda yuqori' });
  Object.assign(I18N.ru, { qz_title: 'Проверка знаний', qz_sub: 'Проверьте свои знания и интеллект', qz_sci: 'Науки', qz_int: 'Интересы', qz_mix: 'Микс', qz_mix_d: 'Вопросы из всех предметов', qz_iq: 'IQ-тест', qz_iq_d: 'Логика, слова и числа: 20 вопросов', qz_top: 'Рейтинг', qz_all: 'Общий',
    qz_pts: 'очк.', qz_rank: 'Ваше место', qz_of: 'из {n}', qz_none: 'Пока никто не играл — станьте первым!', qz_again: 'Ещё раз', qz_home: 'На главную', qz_src: 'Источник', qz_time: 'Время вышло', qz_correct: 'Правильных ответов', qz_new: 'Новое', qz_start: 'Начать',
    qz_iq_res: 'Примерный IQ', qz_iq_note: 'Это развлекательный логический тест, а не официальный психологический IQ-тест.', qz_acc: 'точность', qz_games: 'игр', qz_q: 'Вопрос', qz_loading: 'Готовим вопросы…', qz_quit: 'Выйти из теста? Результат не сохранится.', qz_info: '20 вопросов · 20 секунд на каждый · пройденные вопросы не повторяются', qz_lvl: 'Уровень', qz_l0: 'Смешанный', qz_l1: 'Лёгкий', qz_l2: 'Средний', qz_l3: 'Сложный', qz_l4: 'Эксперт',
    qz_geography: 'География', qz_physics: 'Физика', qz_chemistry: 'Химия', qz_biology: 'Биология', qz_astronomy: 'Астрономия', qz_math: 'Математика', qz_history: 'История', qz_literature: 'Литература', qz_uzbekistan: 'Узбекистан', qz_tech: 'Технологии', qz_sport: 'Спорт', qz_animals: 'Мир животных', qz_general: 'Эрудиция',
    qz_lv0: 'Новичок', qz_lv1: 'Любитель', qz_lv2: 'Знаток', qz_lv3: 'Эксперт', qz_lv4: 'Академик', qz_lv5: 'Гений', qz_iq0: 'Тренируйтесь', qz_iq1: 'Средний', qz_iq2: 'Выше среднего', qz_iq3: 'Высокий', qz_iq4: 'Очень высокий' });
  Object.assign(I18N.en, { qz_title: 'Knowledge test', qz_sub: 'Test your knowledge and brainpower', qz_sci: 'Sciences', qz_int: 'Interests', qz_mix: 'Mixed', qz_mix_d: 'Questions from all subjects', qz_iq: 'IQ test', qz_iq_d: 'Logic, words and numbers: 20 questions', qz_top: 'Leaderboard', qz_all: 'Overall',
    qz_pts: 'pts', qz_rank: 'Your rank', qz_of: 'of {n}', qz_none: 'Nobody has played yet — be the first!', qz_again: 'Play again', qz_home: 'Home', qz_src: 'Source', qz_time: 'Time is up', qz_correct: 'Correct answers', qz_new: 'New', qz_start: 'Start',
    qz_iq_res: 'Estimated IQ', qz_iq_note: 'This is a fun logic test, not an official psychological IQ test.', qz_acc: 'accuracy', qz_games: 'games', qz_q: 'Question', qz_loading: 'Preparing questions…', qz_quit: 'Leave the test? Your result will not be saved.', qz_info: '20 questions · 20 seconds each · questions you have seen are not repeated', qz_lvl: 'Level', qz_l0: 'Mixed', qz_l1: 'Easy', qz_l2: 'Medium', qz_l3: 'Hard', qz_l4: 'Expert',
    qz_geography: 'Geography', qz_physics: 'Physics', qz_chemistry: 'Chemistry', qz_biology: 'Biology', qz_astronomy: 'Astronomy', qz_math: 'Mathematics', qz_history: 'History', qz_literature: 'Literature', qz_uzbekistan: 'Uzbekistan', qz_tech: 'Technology', qz_sport: 'Sport', qz_animals: 'Animal world', qz_general: 'General knowledge',
    qz_lv0: 'Beginner', qz_lv1: 'Amateur', qz_lv2: 'Knowledgeable', qz_lv3: 'Expert', qz_lv4: 'Academic', qz_lv5: 'Genius', qz_iq0: 'Keep practising', qz_iq1: 'Average', qz_iq2: 'Above average', qz_iq3: 'High', qz_iq4: 'Very high' });
} catch {}
const Quiz = {
  SCI: ['geography', 'physics', 'chemistry', 'biology', 'astronomy', 'math', 'history', 'literature'],
  INT: ['uzbekistan', 'tech', 'sport', 'animals', 'general'],
  IC: { geography: '🌍', physics: '⚛️', chemistry: '🧪', biology: '🧬', astronomy: '🔭', math: '➗', history: '🏛️', literature: '📚', uzbekistan: '🇺🇿', tech: '💻', sport: '⚽', animals: '🐾', general: '💡', mix: '🔀', iq: '🧠', all: '🏆' },
  LV: [0, 150, 400, 900, 1800, 3500], LVI: ['🌱', '📘', '🎯', '🏅', '🎓', '👑'],
  me: null, s: null, timer: null, lvl: (() => { try { return Number(localStorage.getItem('birga_qz_lvl')) || 0; } catch { return 0; } })(),
  name(c) { return c === 'mix' ? t('qz_mix') : c === 'iq' ? t('qz_iq') : c === 'all' ? t('qz_all') : t('qz_' + c); },
  level(pts, all) { const k = all ? 4 : 1; let i = 0; this.LV.forEach((v, j) => { if (pts >= v * k) i = j; }); return { i, ic: this.LVI[i], name: t('qz_lv' + i), next: this.LV[i + 1] ? this.LV[i + 1] * k : null }; },
  iqLevel(iq) { const i = iq >= 130 ? 4 : iq >= 120 ? 3 : iq >= 110 ? 2 : iq >= 90 ? 1 : 0; return { i, name: t('qz_iq' + i), ic: ['🌱', '🙂', '😎', '🚀', '🧠'][i] }; },
  badge(pts, all) { const l = this.level(pts, all); return `<span class="qz-badge lv${l.i}">${l.ic} ${esc(l.name)}</span>`; },
  el() { let e = $('#quiz-ov'); if (!e) { document.body.insertAdjacentHTML('beforeend', '<div class="quiz-ov hidden" id="quiz-ov"></div>'); e = $('#quiz-ov'); } return e; },
  open() { const e = this.el(); if (e.classList.contains('hidden')) { e.classList.remove('hidden'); pushOverlay('quiz'); } this.home(); },
  close(fromBack) { clearInterval(this.timer); this.s = null; this.el().classList.add('hidden'); if (!fromBack) popOverlay('quiz'); },
  head(title, right = '') { return `<header class="qz-head"><button class="icon-btn" data-qz="back">${icon('close')}</button><h2>${title}</h2>${right}</header>`; },
  async home() {
    const e = this.el();
    e.innerHTML = this.head(`🎓 ${esc(t('qz_title'))}`, `<button class="qz-topbtn" data-qz="top">🏆 ${esc(t('qz_top'))}</button>`) + `<div class="qz-body"><p class="qz-loading">${esc(t('qz_loading'))}</p></div>`;
    this.me = await api('/api/quiz/me').catch(() => ({ cats: {}, all: {} }));
    const c = this.me.cats || {}, all = this.me.all || {};
    const tile = (k) => { const p = c[k]?.pts || 0; return `<button class="qz-tile" data-cat="${k}"><span class="qz-ic">${this.IC[k]}</span><b>${esc(this.name(k))}</b><small>${p ? `${this.level(p).ic} ${p} ${esc(t('qz_pts'))}` : esc(t('qz_new'))}</small></button>`; };
    const iq = this.me.iq;
    e.querySelector('.qz-body').innerHTML = `
      <div class="qz-me"><div><small>${esc(t('qz_all'))}</small><b>${all.score || 0} <span>${esc(t('qz_pts'))}</span></b>${this.badge(all.score || 0, true)}</div>
        <div><small>${esc(t('qz_rank'))}</small><b>${all.rank ? '#' + all.rank : '—'}</b><span class="muted tiny">${all.players ? esc(t('qz_of', { n: all.players })) : ''}</span></div>
        <div><small>IQ</small><b>${iq || '—'}</b>${iq ? `<span class="qz-badge">${this.iqLevel(iq).ic} ${esc(this.iqLevel(iq).name)}</span>` : ''}</div></div>
      <p class="qz-info">${esc(t('qz_info'))}</p><div class="qz-lvls"><span>${esc(t('qz_lvl'))}:</span>${[0, 1, 2, 3, 4].map((k) => `<button class="chip${this.lvl === k ? ' on' : ''}" data-lvl="${k}">${esc(t('qz_l' + k))}</button>`).join('')}</div>
      <div class="qz-big"><button class="qz-card mix" data-cat="mix"><span>🔀</span><div><b>${esc(t('qz_mix'))}</b><small>${esc(t('qz_mix_d'))}</small></div></button>
        <button class="qz-card iq" data-cat="iq"><span>🧠</span><div><b>${esc(t('qz_iq'))}</b><small>${esc(t('qz_iq_d'))}</small></div></button></div>
      <h3 class="qz-h">📖 ${esc(t('qz_sci'))}</h3><div class="qz-grid">${this.SCI.map(tile).join('')}</div>
      <h3 class="qz-h">✨ ${esc(t('qz_int'))}</h3><div class="qz-grid">${this.INT.map(tile).join('')}</div>`;
  },
  async start(cat) {
    const e = this.el(); clearInterval(this.timer);
    e.innerHTML = this.head(`${this.IC[cat]} ${esc(this.name(cat))}`) + `<div class="qz-body"><p class="qz-loading">${esc(t('qz_loading'))}</p></div>`;
    try { const r = await api('/api/quiz/start', { body: { cat, lang: LANG, level: cat === 'iq' ? 0 : this.lvl } }); this.s = { ...r, i: 0, total: 0, ok: 0, lock: false }; this.show(); }
    catch (er) { toast(er.message); this.home(); }
  },
  show() {
    const s = this.s, q = s.qs[s.i], e = this.el(); s.lock = false;
    e.innerHTML = this.head(`${this.IC[s.cat]} ${esc(this.name(s.cat))}`, `<span class="qz-score">⭐ ${s.total}</span>`) + `<div class="qz-body qz-play">
      <div class="qz-prog"><span>${esc(t('qz_q'))} ${s.i + 1}/${s.qs.length}</span><span class="qz-dots">${s.qs.map((_, j) => `<i class="${j < s.i ? (s.res?.[j] ? 'ok' : 'no') : j === s.i ? 'cur' : ''}"></i>`).join('')}</span></div>
      <div class="qz-timer"><i id="qz-bar"></i></div>
      <div class="qz-q">${esc(q.q)}</div>
      <div class="qz-opts">${q.o.map((o, j) => `<button class="qz-opt" data-pick="${j}"><span>${'ABCD'[j]}</span>${esc(o)}</button>`).join('')}</div>
      <p class="qz-src" id="qz-src"></p></div>`;
    const t0 = Date.now(), lim = s.limit, bar = $('#qz-bar');
    clearInterval(this.timer);
    this.timer = setInterval(() => { const f = Math.max(0, 1 - (Date.now() - t0) / lim); if (bar) { bar.style.width = f * 100 + '%'; bar.classList.toggle('low', f < 0.3); } if (f <= 0) { clearInterval(this.timer); this.pick(-1); } }, 100);
  },
  async pick(j) {
    const s = this.s; if (!s || s.lock) return; s.lock = true; clearInterval(this.timer);
    let r; try { r = await api('/api/quiz/answer', { body: { sid: s.sid, i: s.i, pick: j } }); } catch (er) { toast(er.message); s.lock = false; return; }
    s.res = s.res || []; s.res[s.i] = r.ok; s.total = r.total; if (r.ok) s.ok++;
    const bs = [...document.querySelectorAll('.qz-opt')]; bs.forEach((b, k) => { b.disabled = true; if (k === r.a) b.classList.add('right'); else if (k === j) b.classList.add('wrong'); });
    const sc = $('.qz-score'); if (sc) sc.textContent = '⭐ ' + s.total;
    const src = $('#qz-src'); if (src) src.innerHTML = `${j < 0 ? `<b>⏰ ${esc(t('qz_time'))}</b> · ` : r.ok ? `<b class="ok">+${r.pts}</b> · ` : ''}📚 ${esc(t('qz_src'))}: ${esc(r.src || '')}`;
    try { navigator.vibrate?.(r.ok ? 20 : [40, 40, 40]); } catch {}
    setTimeout(() => { if (this.s !== s) return; if (r.done) this.result(r.done); else { s.i++; this.show(); } }, r.ok ? 1100 : 1700);
  },
  result(d) {
    const s = this.s, e = this.el(), cat = s.cat; this.s = null;
    const lv = cat === 'iq' ? null : this.level(d.catPts);
    const pct = Math.round((100 * d.correct) / d.n);
    const big = cat === 'iq' ? `<div class="qz-iq"><small>${esc(t('qz_iq_res'))}</small><b>${d.iq}</b><span class="qz-badge">${this.iqLevel(d.iq).ic} ${esc(this.iqLevel(d.iq).name)}</span><p class="muted tiny">${esc(t('qz_iq_note'))}</p></div>`
      : `<div class="qz-res-pts">+${d.pts} <span>${esc(t('qz_pts'))}</span></div><div class="qz-lv">${lv.ic} <b>${esc(lv.name)}</b> · ${d.catPts} ${esc(t('qz_pts'))}${lv.next ? `<div class="qz-lvbar"><i style="width:${Math.min(100, Math.round((100 * d.catPts) / lv.next))}%"></i></div>` : ''}</div>`;
    e.innerHTML = this.head(`${this.IC[cat]} ${esc(this.name(cat))}`) + `<div class="qz-body qz-result">
      <div class="qz-emo">${pct >= 90 ? '🏆' : pct >= 70 ? '🎉' : pct >= 40 ? '👍' : '📚'}</div>${big}
      <div class="qz-stats"><div><b>${d.correct}/${d.n}</b><small>${esc(t('qz_correct'))}</small></div><div><b>${d.rank ? '#' + d.rank : '—'}</b><small>${esc(t('qz_rank'))} ${d.players ? esc(t('qz_of', { n: d.players })) : ''}</small></div></div>
      <div class="qz-btns"><button class="btn-primary" data-cat="${cat}">🔁 ${esc(t('qz_again'))}</button><button class="btn-ghost" data-qz="top" data-tc="${cat}">🏆 ${esc(t('qz_top'))}</button><button class="btn-ghost" data-qz="home">${esc(t('qz_home'))}</button></div></div>`;
  },
  async top(cat = 'all') {
    const e = this.el(); clearInterval(this.timer); this.s = null;
    const chips = ['all', 'iq', 'mix', ...this.SCI, ...this.INT].map((k) => `<button class="chip${k === cat ? ' on' : ''}" data-tc="${k}">${this.IC[k]} ${esc(this.name(k))}</button>`).join('');
    e.innerHTML = this.head(`🏆 ${esc(t('qz_top'))}`) + `<div class="qz-chips">${chips}</div><div class="qz-body"><p class="qz-loading">…</p></div>`;
    e.querySelector('.qz-chips .on')?.scrollIntoView({ inline: 'center', block: 'nearest' });
    const r = await api('/api/quiz/top?cat=' + encodeURIComponent(cat)).catch(() => ({ list: [], me: {} }));
    const unit = cat === 'iq' ? 'IQ' : t('qz_pts');
    const row = (x, i) => `<div class="qz-row${x.user.id === S.me.id ? ' me' : ''}" data-uid="${x.user.id}"><span class="qz-pos">${i < 3 ? ['🥇', '🥈', '🥉'][i] : i + 1}</span>${avatar(x.user, 'sm')}<div class="qz-who"><b>${esc(x.user.name || '')}</b>${cat === 'iq' ? `<span class="qz-badge">${this.iqLevel(x.score).ic} ${esc(this.iqLevel(x.score).name)}</span>` : this.badge(x.score, cat === 'all')}</div><div class="qz-sc"><b>${x.score}</b><small>${esc(unit)}${cat !== 'iq' ? ` · ${x.acc}%` : ''}</small></div></div>`;
    e.querySelector('.qz-body').innerHTML = (r.list.length ? r.list.map(row).join('') : `<p class="qz-empty">${esc(t('qz_none'))}</p>`) +
      (r.me?.rank ? `<div class="qz-myrank">${esc(t('qz_rank'))}: <b>#${r.me.rank}</b> ${esc(t('qz_of', { n: r.me.players }))} · ${r.me.score} ${esc(unit)}</div>` : '') +
      (cat !== 'all' ? `<button class="btn-primary qz-play-btn" data-cat="${cat}">${this.IC[cat]} ${esc(t('qz_start'))}</button>` : '');
  },
};
OV_CLOSE.quiz = () => Quiz.close(true);
document.addEventListener('click', (ev) => {
  const ov = ev.target.closest('#quiz-ov'); if (!ov) return;
  const b = ev.target.closest('button'); if (!b) { const u = ev.target.closest('.qz-row[data-uid]'); if (u && +u.dataset.uid !== S.me.id) { try { openProfile(+u.dataset.uid); } catch {} } return; }
  if (b.dataset.pick != null) return Quiz.pick(+b.dataset.pick);
  if (b.dataset.lvl != null) { Quiz.lvl = +b.dataset.lvl; try { localStorage.setItem('birga_qz_lvl', Quiz.lvl); } catch {} ov.querySelectorAll('[data-lvl]').forEach((x) => x.classList.toggle('on', x === b)); return; }
  if (b.dataset.qz === 'back') { if (Quiz.s && Quiz.s.i < Quiz.s.qs.length && !confirm(t('qz_quit'))) return; return Quiz.s ? (clearInterval(Quiz.timer), (Quiz.s = null), Quiz.home()) : $('#quiz-ov .qz-chips') || $('#quiz-ov .qz-result') ? Quiz.home() : Quiz.close(); }
  if (b.dataset.qz === 'home') return Quiz.home();
  if (b.dataset.qz === 'top') return Quiz.top(b.dataset.tc && b.dataset.tc !== 'mix' ? b.dataset.tc : 'all');
  if (b.dataset.tc) return Quiz.top(b.dataset.tc);
  if (b.dataset.cat) return Quiz.start(b.dataset.cat);
});
document.addEventListener('keydown', (ev) => { if (!Quiz.s || $('#quiz-ov')?.classList.contains('hidden')) return; const k = 'abcd1234'.indexOf(ev.key.toLowerCase()); if (k >= 0) Quiz.pick(k % 4); });
try {
  const fab = $('#btn-new'); if (fab && !$('#btn-quiz')) { fab.insertAdjacentHTML('beforebegin', `<button class="fab fab-quiz" id="btn-quiz" title="${esc(t('qz_title'))}" aria-label="${esc(t('qz_title'))}">🎓</button>`); $('#btn-quiz').onclick = () => Quiz.open(); }
  const st = document.createElement('style'); st.textContent = `
.fab.fab-quiz{bottom:94px;right:25px;width:48px;height:48px;font-size:24px;background:linear-gradient(135deg,#F59E0B,#EF4444);box-shadow:0 8px 20px rgba(239,68,68,.35)}
@media (max-width:760px){.fab.fab-quiz{bottom:88px}}
.quiz-ov{position:fixed;inset:0;z-index:60;background:var(--bg);color:var(--text);display:flex;flex-direction:column}
.quiz-ov.hidden{display:none}
.qz-head{display:flex;align-items:center;gap:10px;padding:12px 14px;padding-top:max(12px,env(safe-area-inset-top));border-bottom:1px solid var(--line);background:var(--panel)}
.qz-head h2{flex:1;margin:0;font-size:18px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.qz-topbtn{padding:7px 12px;border-radius:20px;background:var(--grad-soft);font-weight:700;font-size:14px;color:inherit}
.qz-score{font-weight:800;font-size:16px}
.qz-body{flex:1;overflow:auto;padding:14px 16px 28px;max-width:720px;width:100%;margin:0 auto;box-sizing:border-box}
.qz-loading,.qz-empty{text-align:center;color:var(--muted);margin-top:40px}
.qz-me{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;background:var(--grad);color:#fff;border-radius:18px;padding:14px}
.qz-me>div{display:flex;flex-direction:column;align-items:flex-start;gap:3px;min-width:0}
.qz-me small{opacity:.85;font-size:12px}.qz-me b{font-size:22px;line-height:1.1}.qz-me b span{font-size:12px;font-weight:600;opacity:.85}
.qz-me .qz-badge{background:rgba(255,255,255,.22);color:#fff;white-space:normal;font-size:11px}
.qz-info{color:var(--muted);font-size:13px;margin:10px 2px}.qz-lvls{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 12px}.qz-lvls span{font-size:13px;font-weight:700}.qz-lvls .chip{padding:6px 12px;border-radius:16px;background:var(--panel);border:1px solid var(--line);color:inherit;font-size:13px}.qz-lvls .chip.on{background:var(--blue);color:#fff;border-color:transparent}
.qz-badge{display:inline-block;font-size:11.5px;font-weight:700;padding:2px 8px;border-radius:12px;background:var(--grad-soft);white-space:nowrap;max-width:100%;overflow:hidden;text-overflow:ellipsis}
.qz-big{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.qz-card{display:flex;gap:10px;align-items:center;text-align:left;padding:14px;border-radius:16px;color:#fff;min-width:0}
.qz-card.mix{background:linear-gradient(135deg,#06B6D4,#3B82F6)}.qz-card.iq{background:linear-gradient(135deg,#8B5CF6,#EC4899)}
.qz-card>span{font-size:30px}.qz-card b{display:block;font-size:16px}.qz-card small{opacity:.9;font-size:12px;display:block}
.qz-h{margin:18px 2px 8px;font-size:15px}
.qz-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.qz-tile{display:flex;flex-direction:column;align-items:flex-start;gap:2px;padding:12px;border-radius:14px;background:var(--panel);border:1px solid var(--line);color:inherit;text-align:left;min-width:0}
.qz-tile:hover{background:var(--hover)}.qz-ic{font-size:26px}.qz-tile b{font-size:14.5px}.qz-tile small{color:var(--muted);font-size:12px}
.qz-play{display:flex;flex-direction:column;gap:12px}
.qz-prog{display:flex;justify-content:space-between;align-items:center;font-size:13px;color:var(--muted);gap:8px}
.qz-dots{display:flex;gap:4px;flex-wrap:wrap;justify-content:flex-end}.qz-dots i{width:9px;height:9px;border-radius:50%;background:var(--line)}
.qz-dots i.cur{background:var(--blue)}.qz-dots i.ok{background:#22C55E}.qz-dots i.no{background:#EF4444}
.qz-timer{height:6px;border-radius:4px;background:var(--line);overflow:hidden}.qz-timer i{display:block;height:100%;width:100%;background:var(--grad);transition:width .1s linear}.qz-timer i.low{background:#EF4444}
.qz-q{font-size:20px;font-weight:700;line-height:1.35;padding:16px;border-radius:16px;background:var(--panel);border:1px solid var(--line)}
.qz-opts{display:grid;gap:9px}
.qz-opt{display:flex;align-items:center;gap:12px;text-align:left;padding:13px 14px;border-radius:14px;background:var(--panel);border:2px solid var(--line);color:inherit;font-size:16px;font-weight:600}
.qz-opt span{flex:none;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--grad-soft);font-size:13px}
.qz-opt:not(:disabled):hover{border-color:var(--blue)}.qz-opt.right{border-color:#22C55E;background:rgba(34,197,94,.15)}.qz-opt.wrong{border-color:#EF4444;background:rgba(239,68,68,.13)}
.qz-src{font-size:12.5px;color:var(--muted);min-height:18px;margin:0}.qz-src .ok{color:#16A34A}
.qz-result{text-align:center;display:flex;flex-direction:column;align-items:center;gap:12px}
.qz-emo{font-size:64px;margin-top:10px}.qz-res-pts{font-size:40px;font-weight:900;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}.qz-res-pts span{font-size:18px}
.qz-lv{font-size:15px;width:100%;max-width:340px}.qz-lvbar{height:8px;border-radius:5px;background:var(--line);margin-top:6px;overflow:hidden}.qz-lvbar i{display:block;height:100%;background:var(--grad)}
.qz-iq{display:flex;flex-direction:column;align-items:center;gap:6px}.qz-iq b{font-size:56px;line-height:1}.qz-iq p{max-width:320px}
.qz-stats{display:grid;grid-template-columns:1fr 1fr;gap:10px;width:100%;max-width:380px}.qz-stats div{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:10px;display:flex;flex-direction:column}
.qz-stats b{font-size:22px}.qz-stats small{color:var(--muted);font-size:12px}
.qz-btns{display:grid;gap:8px;width:100%;max-width:380px}.qz-btns .btn-ghost{padding:12px;border-radius:12px;background:var(--panel);border:1px solid var(--line);color:inherit;font-weight:600}
.qz-chips{display:flex;gap:6px;overflow-x:auto;padding:10px 14px;border-bottom:1px solid var(--line);scrollbar-width:none}
.qz-chips .chip{flex:none;padding:7px 12px;border-radius:18px;background:var(--panel);border:1px solid var(--line);color:inherit;font-size:13px;white-space:nowrap}.qz-chips .chip.on{background:var(--blue);color:#fff;border-color:transparent}
.qz-row{display:flex;align-items:center;gap:10px;padding:9px 6px;border-bottom:1px solid var(--line);cursor:pointer}.qz-row.me{background:var(--grad-soft);border-radius:12px}
.qz-pos{width:28px;text-align:center;font-weight:800;flex:none}.qz-who{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}.qz-who b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.qz-sc{text-align:right;flex:none}.qz-sc b{display:block;font-size:17px}.qz-sc small{color:var(--muted);font-size:11.5px}
.qz-myrank{position:sticky;bottom:0;margin-top:12px;padding:12px;border-radius:14px;background:var(--panel);border:1px solid var(--line);text-align:center;box-shadow:var(--shadow)}
.qz-play-btn{margin-top:14px;width:100%}`;
  document.head.appendChild(st);
} catch {}

/* ======================= MEDIA: qurilmada saqlash + o'chgan faylni qayta yuklash ======================= */
try {
  Object.assign(I18N.uz, { mr_btn: 'Qayta yuklash', mr_wait: 'Fayl chatdagi qurilmalardan so‘raldi…', mr_none: 'Hozir bu fayl hech kimning onlayn qurilmasida topilmadi. Egasi ilovani ochganda avtomatik yuklanadi.', mr_ok: 'Fayl qurilmangizga yuklandi' });
  Object.assign(I18N.ru, { mr_btn: 'Загрузить снова', mr_wait: 'Файл запрошен у устройств в чате…', mr_none: 'Сейчас файла нет ни на одном устройстве онлайн. Он загрузится автоматически, когда владелец откроет приложение.', mr_ok: 'Файл загружен на устройство' });
  Object.assign(I18N.en, { mr_btn: 'Download again', mr_wait: 'Requested the file from devices in this chat…', mr_none: 'No online device has this file right now. It will download automatically when its owner opens the app.', mr_ok: 'File downloaded to your device' });
} catch {}
const MRestore = {
  wait: new Set(), sock: null,
  find(id) { for (const list of S.msgs.values()) { const m = list.find((x) => x.id === id); if (m) return m; } return null; },
  async ask(id) {
    if (this.wait.has(id)) return toast(t('mr_wait'));
    this.wait.add(id); this.paint(id);
    try { const r = await api('/api/media/restore', { body: { id, sock: S.socket?.id || '' } }); if (r.ready) return this.back({ id, file: r.file }); toast(r.asked ? t('mr_wait') : t('mr_none'), 4500); }
    catch (e) { this.wait.delete(id); this.paint(id); toast(e.message); }
  },
  paint(id) { document.querySelectorAll(`[data-mr="${id}"]`).forEach((b) => { b.classList.toggle('busy', this.wait.has(id)); b.disabled = this.wait.has(id); }); },
  async back({ id, file }) {
    const m = this.find(id) || { id, file, meta: {} };
    try {
      const r = await fetch(Media.abs(file), { mode: 'cors', credentials: 'omit', cache: 'no-store' }); if (!r.ok) throw new Error(r.status);
      const blob = await r.blob(); await Media.put(file, blob); if (m.meta?.alt && m.meta.alt !== file) await Media.put(m.meta.alt, blob);
      if (m.sender_id !== S.me?.id) Media.ack(id); Media.exportFile(m, blob);
      const was = this.wait.delete(id); if (was) toast(t('mr_ok'));
      if (S.current && (m.chat_id === S.current)) renderMessages();
    } catch { this.wait.delete(id); this.paint(id); }
  },
  async need(d) { // boshqa foydalanuvchi so'radi: fayl shu qurilmada bo'lsa qayta yuklaymiz
    try {
      await Media.init(); const blob = await Media.get({ file: d.file, meta: { alt: d.alt } }); if (!blob) return;
      const s = await api('/api/media/restore/sign', { body: { id: d.id } }); if (s.done) return;
      if (s.direct) { const r = await fetch(s.upload, { method: 'PUT', headers: { 'Content-Type': blob.type || 'application/octet-stream', 'x-upsert': 'true', 'cache-control': 'max-age=31536000' }, body: blob }); if (!r.ok) return; }
      else { const r = await fetch(s.upload, { method: 'POST', headers: { Authorization: 'Bearer ' + S.token, 'Content-Type': 'application/octet-stream' }, body: blob }); if (!r.ok) return; }
      await api('/api/media/restore/done', { body: { id: d.id } });
    } catch {}
  },
  bind() {
    if (!S.socket || S.socket === this.sock) return; this.sock = S.socket;
    S.socket.on('media:need', (d) => this.need(d)); S.socket.on('media:back', (d) => this.back(d));
  },
};
setInterval(() => MRestore.bind(), 1000);
// O'chgan media qutisiga "Qayta yuklash" tugmasi
try {
  const baseRM_mr = renderMessages; renderMessages = function (...a) { const r = baseRM_mr.apply(this, a); try { MRestore.decorate(); } catch {} return r; };
  MRestore.decorate = function () {
    document.querySelectorAll('#messages .gone-box').forEach((g) => {
      if (g.querySelector('[data-mr]')) return; const row = g.closest('[data-id]'); const id = Number(row?.dataset.id); if (!id) return;
      g.insertAdjacentHTML('beforeend', `<button class="mr-btn${this.wait.has(id) ? ' busy' : ''}" data-mr="${id}" title="${esc(t('mr_btn'))}">↻ ${esc(t('mr_btn'))}</button>`);
    });
  };
  document.addEventListener('click', (e) => { const b = e.target.closest('[data-mr]'); if (!b) return; e.stopPropagation(); MRestore.ask(Number(b.dataset.mr)); }, true);
  const st = document.createElement('style'); st.textContent = `.gone-v .vdl.busy{animation:mrspin 1s linear infinite}@keyframes mrspin{to{transform:rotate(360deg)}}.gone-n{display:block;font-size:14px;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.gone-box{flex-wrap:wrap}.mr-btn{margin-top:4px;padding:6px 12px;border-radius:16px;background:var(--grad);color:#fff;font-weight:700;font-size:13px}.mr-btn.busy{opacity:.6;animation:mrp 1.2s infinite}@keyframes mrp{50%{opacity:.35}}`; document.head.appendChild(st);
} catch {}
// Brauzer xotirani tozalab yubormasligi uchun doimiy saqlash; ovozli va video-xabarlar har doim qurilmaga yuklanadi
try { navigator.storage?.persist?.().catch(() => {}); } catch {}
try {
  const baseTrack_mr = Media.track.bind(Media);
  Media.track = function (list) {
    baseTrack_mr(list);
    if (this.auto()) return;
    for (const m of list || []) { if (!m?.id || !m.file || m.deleted || m.gone || !['voice', 'round'].includes(m.type) || m.sender_id === S.me?.id || this.has(m) || this.queue.some((x) => x.id === m.id)) continue; this.queue.push(m); }
    this.pump();
  };
} catch {}

/* ---------- Admin: AI reels'ni hozir yaratish ---------- */
try {
  const putAir = () => { if (!S.me?.isAdmin || $('#reels-ai')) return; $('#reels-add')?.insertAdjacentHTML('beforebegin', '<button class="icon-btn" id="reels-ai" title="AI reels">✨</button>'); $('#reels-ai').onclick = async () => { try { const s = await api('/api/admin/ai-reel'); if (s.busy) return toast('⏳ AI reels tayyorlanmoqda…'); await api('/api/admin/ai-reel', { body: {} }); api('/api/admin/yt-reel', { body: {} }).then((r) => { if (r?.result) { toast('📺 YouTube Shorts qo‘shildi', 3000); Reels.load(true); } }).catch(() => {}); toast('✨ AI reels tayyorlanmoqda — 1–5 daqiqada lentada chiqadi', 4000); } catch (e) { toast(e.message); } }; };
  setInterval(putAir, 3000);
} catch {}
// Chatdagi "O'yinga taklif" ro'yxati — o'yinlar bo'limidagi joriy ro'yxatdan (o'chirilgan o'yinlar ko'rinmaydi)
try { const syncMP = (k = 0) => { const LS = window.BirgaMP?.list; if (!LS) { if (k < 40) setTimeout(() => syncMP(k + 1), 500); return; } for (const x of Object.keys(MPN)) delete MPN[x]; for (const x of Object.keys(MPC)) delete MPC[x]; LS.forEach((m) => { MPN[m.id] = [m.e, m.n.uz, m.n.ru, m.n.en]; MPC[m.id] = m.c; }); }; syncMP(); } catch {}
/* ---------- Qo'ng'iroq davomida ilovada yurish: oynani kichraytirish (suzuvchi oyna) ---------- */
try {
  Object.assign(I18N.uz, { call_min: 'Kichraytirish', call_back: 'Qo‘ng‘iroqqa qaytish' }); Object.assign(I18N.ru, { call_min: 'Свернуть', call_back: 'Вернуться к звонку' }); Object.assign(I18N.en, { call_min: 'Minimize', call_back: 'Back to call' });
} catch {}
const CallMini = {
  add(el) {
    if (!el || el.querySelector('.call-minbtn')) return;
    el.insertAdjacentHTML('afterbegin', `<button class="call-minbtn" type="button" title="${esc(t('call_min'))}" aria-label="${esc(t('call_min'))}"><svg viewBox="0 0 24 24" width="26" height="26"><path fill="currentColor" d="M7.4 8.6 12 13.2l4.6-4.6L18 10l-6 6-6-6z"/></svg></button><button class="call-miniend" type="button" aria-label="end"><svg viewBox="0 0 24 24" width="18" height="18"><path fill="currentColor" d="M12 9c-1.6 0-3.1.3-4.6.8v3.1c0 .4-.2.7-.6.9-1 .5-1.8 1.1-2.6 1.8-.2.2-.4.3-.7.3s-.5-.1-.7-.3L.3 13.1c-.2-.2-.3-.4-.3-.7s.1-.5.3-.7C3.3 8.8 7.4 7 12 7s8.7 1.8 11.7 4.7c.2.2.3.4.3.7s-.1.5-.3.7l-2.5 2.5c-.2.2-.4.3-.7.3s-.5-.1-.7-.3c-.8-.7-1.7-1.3-2.6-1.8-.3-.2-.6-.5-.6-.9V9.8C15.1 9.3 13.6 9 12 9z"/></svg></button>`);
    el.querySelector('.call-minbtn').addEventListener('click', (e) => { e.stopPropagation(); this.min(el, true); });
    el.querySelector('.call-miniend').addEventListener('click', (e) => { e.stopPropagation(); this.min(el, false); (el.id === 'call' ? $('#c-end') : el.querySelector('#gc-leave, .gc-end, [data-gc="leave"]'))?.click(); });
    el.addEventListener('click', (e) => { if (el.classList.contains('mini') && !e.target.closest('.call-miniend')) { e.preventDefault(); e.stopPropagation(); this.min(el, false); } }, true);
  },
  min(el, on) { el.classList.toggle('mini', on); document.body.classList.toggle('call-minimized', on); if (on) { try { closeModal(); } catch {} } },
  watch() {
    this.add($('#call'));
    const g = $('#gcall'); if (g) this.add(g);
    const c = $('#call'); if (c && c.classList.contains('hidden') && c.classList.contains('mini')) this.min(c, false);
    if (!g && document.body.classList.contains('call-minimized') && (!c || c.classList.contains('hidden'))) document.body.classList.remove('call-minimized');
  },
};
setInterval(() => CallMini.watch(), 800); CallMini.watch();
try { const st = document.createElement('style'); st.textContent = `
.call-minbtn{position:absolute;top:max(14px,env(safe-area-inset-top));left:14px;z-index:5;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;background:rgba(0,0,0,.28);color:#fff;backdrop-filter:blur(6px)}
.call-miniend{display:none}
.call.mini,.gcall.mini{position:fixed!important;inset:auto!important;right:12px!important;bottom:calc(84px + env(safe-area-inset-bottom))!important;top:auto!important;left:auto!important;width:118px!important;height:164px!important;border-radius:22px!important;z-index:80!important;box-shadow:0 10px 30px rgba(0,0,0,.45),0 0 0 3px #22C55E;overflow:hidden!important;cursor:pointer;animation:cmpop .25s ease}
@keyframes cmpop{from{transform:scale(.6);opacity:0}}
.call.mini .call-controls,.call.mini #call-incoming,.call.mini .call-minbtn,.call.mini #local-video,.call.mini h2,.gcall.mini .call-minbtn,.gcall.mini footer,.gcall.mini header .gc-n,.gcall.mini .gc-controls{display:none!important}
.call.mini .call-info{transform:scale(.5);transform-origin:center 30%;margin:0!important;padding-top:6px}
.call.mini #call-status{font-size:22px;font-weight:700}
.call.mini #remote-video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.call.mini .call-miniend,.gcall.mini .call-miniend{display:grid;place-items:center;position:absolute;bottom:8px;left:50%;transform:translateX(-50%);width:40px;height:40px;border-radius:50%;background:#EF4444;color:#fff;z-index:6}
.gcall.mini .gc-grid{grid-template-columns:1fr!important;height:100%!important}.gcall.mini .gc-tile:not(:first-child){display:none}
.gcall.mini header{font-size:11px;padding:4px!important}`; document.head.appendChild(st); } catch {}
/* ---------- Telefon raqamni ulash (Telegram orqali tasdiqlanadi) — kontaktlardagi do'stlar sizni avtomatik topadi ---------- */
try {
  Object.assign(I18N.uz, { ph_title: 'Telefon raqamni ulash', ph_sub: 'Raqamingizni saqlagan do‘stlaringiz sizni Birga’da avtomatik ko‘radi', ph_linked: 'Ulangan: {t}', ph_how: 'Telegram ochiladi: «Raqamni ulashish» tugmasini bosing, so‘ng Birga’ga qayting.', ph_ok: '✅ Raqam ulandi: {t}', ph_unlink: 'Raqamni uzish', ph_unlink_q: 'Raqam hisobingizdan uzilsinmi?', ph_open: 'Telegram’da ochish' });
  Object.assign(I18N.ru, { ph_title: 'Привязать номер телефона', ph_sub: 'Друзья, у которых сохранён ваш номер, увидят вас в Birga автоматически', ph_linked: 'Привязан: {t}', ph_how: 'Откроется Telegram: нажмите «Поделиться номером» и вернитесь в Birga.', ph_ok: '✅ Номер привязан: {t}', ph_unlink: 'Отвязать номер', ph_unlink_q: 'Отвязать номер от аккаунта?', ph_open: 'Открыть в Telegram' });
  Object.assign(I18N.en, { ph_title: 'Link phone number', ph_sub: 'Friends who saved your number will see you on Birga automatically', ph_linked: 'Linked: {t}', ph_how: 'Telegram opens: tap “Share number”, then come back to Birga.', ph_ok: '✅ Number linked: {t}', ph_unlink: 'Unlink number', ph_unlink_q: 'Unlink the number from your account?', ph_open: 'Open in Telegram' });
} catch {}
const PhoneLink = {
  put() {
    const anchor = $('#set-privacy'); if (!anchor || $('#set-phone')) { this.paint(); return; }
    anchor.insertAdjacentHTML('beforebegin', `<button class="row-btn" id="set-phone"><span class="ri c4">📞</span><span><span id="ph-t"></span><small id="ph-v"></small></span></button>`);
    $('#set-phone').onclick = () => this.open(); this.paint();
  },
  paint() { const a = $('#ph-t'), v = $('#ph-v'); if (!a) return; a.textContent = t('ph_title'); v.textContent = S.me?.tel ? t('ph_linked', { t: S.me.tel }) : t('ph_sub'); },
  async open() {
    if (S.me?.tel) { if (confirm(t('ph_unlink_q'))) { await api('/api/phone/unlink', { body: {} }).catch(() => {}); S.me.tel = null; this.paint(); } return; }
    let r; try { r = await api('/api/phone/link', { body: {} }); } catch (e) { return toast(e.message, 4500); }
    modal(`<h3>📞 ${esc(t('ph_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted">${esc(t('ph_how'))}</p><a class="btn-primary" style="display:block;text-align:center;text-decoration:none;margin-top:12px" href="${esc(r.url)}" target="_blank" rel="noopener">✈️ ${esc(t('ph_open'))}</a>`);
  },
  bind() { if (!S.socket || this.sock === S.socket) return; this.sock = S.socket; S.socket.on('phone:linked', (d) => { if (S.me) S.me.tel = d.tel; closeModal(); toast(t('ph_ok', { t: d.tel }), 4000); this.paint(); }); },
};
setInterval(() => { PhoneLink.bind(); if ($('#set-privacy') && !$('#set-phone')) PhoneLink.put(); }, 1200);
try { const st = document.createElement('style'); st.textContent = '.reel-src{margin-left:8px;padding:4px 10px;border-radius:14px;font-size:12px;font-weight:800;color:#fff;text-decoration:none;white-space:nowrap}.reel-src.yt{background:#FF0000}.reel-src.ig{background:linear-gradient(45deg,#F58529,#DD2A7B,#8134AF)}'; document.head.appendChild(st); } catch {}
/* ==================== v33: profil QR/ulashish, Reels ko'rishlar/layklar, chatda Reels video, musiqa pleyer, kutubxona ==================== */
const U_LINK = (() => { try { const v = new URLSearchParams(location.search).get('u'); if (v) sessionStorage.setItem('birga_ulink', v); return v || sessionStorage.getItem('birga_ulink'); } catch { return null; } })();
const PQR_IC = '<svg viewBox="0 0 24 24" width="22" height="22"><path fill="currentColor" d="M3 3h8v8H3zm2 2v4h4V5zm8-2h8v8h-8zm2 2v4h4V5zM3 13h8v8H3zm2 2v4h4v-4zm8-2h2v2h-2zm2 2h2v2h-2zm2-2h4v2h-4zm2 2h2v2h-2zm-4 2h2v4h-2zm2 2h4v2h-4zm2-2h2v2h-2z"/></svg>';
const PSH_IC = '<svg viewBox="0 0 24 24" width="22" height="22"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M12 3v12M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg>';
{
  const D = {
    uz: { pq_share: 'Profilni ulashish', pq_title: 'QR-kod', pq_hint: 'Kamerani QR-kodga qarating — profil Birga’da ochiladi', pq_copy: 'Havolani nusxalash', pq_copied: 'Havola nusxalandi', pq_dl: 'Rasm sifatida saqlash', pq_scan: 'QR skanerlash', pq_scan_h: 'Birga QR-kodini kameraga tuting', pq_to_chat: 'Chatga yuborish', pq_msg: 'Birga’dagi profil', pq_sent: 'Yuborildi', pq_noscan: 'Bu qurilmada QR skaner yo‘q', tab_reels: 'Reels',
      rv_views: 'ko‘rishlar', rv_likers: 'Kimlar yoqtirdi', rv_nolikes: 'Hali hech kim yoqtirmadi', rv_open: 'Reelsni ochish', rv_gone: 'Reels o‘chirilgan',
      mp_title: 'Musiqa', mp_send: 'Musiqa', mp_send_sub: 'MP3 va boshqa audio fayllar', mp_local: 'Qurilmadan qo‘shish', mp_queue: 'Navbat', mp_empty: 'Navbat bo‘sh', mp_unknown: 'Noma’lum ijrochi', mp_fail: 'Bu faylni ijro etib bo‘lmadi',
      lb_title: 'Kutubxona', lb_sub: 'Elektron kitoblar: adabiyot va diniy kitoblar', lb_uz: 'O‘zbek adabiyoti', lb_ar: 'Arab adabiyoti', lb_ru: 'Rus adabiyoti', lb_en: 'Ingliz adabiyoti', lb_din: 'Diniy kitoblar', lb_din_d: 'Qur’on, hadislar, Imom Buxoriy', lb_books: '{n} ta kitob', lb_search: 'Kitob yoki muallif qidirish', lb_read: 'O‘qish', lb_cont: 'Davom ettirish', lb_recent: 'Oxirgi o‘qilganlar', lb_ch: 'Bo‘limlar', lb_src: 'Manba', lb_prev: 'Oldingi', lb_next: 'Keyingi', lb_tr: 'Tarjima', lb_loading: 'Yuklanmoqda…', lb_err: 'Yuklab bo‘lmadi', lb_retry: 'Qayta urinish', lb_note: 'Faqat mualliflik huquqi tugagan yoki ochiq litsenziyali kitoblar (Project Gutenberg, Vikimanba, alquran.cloud, hadith-api).' },
    ru: { pq_share: 'Поделиться профилем', pq_title: 'QR-код', pq_hint: 'Наведите камеру на QR-код — профиль откроется в Birga', pq_copy: 'Скопировать ссылку', pq_copied: 'Ссылка скопирована', pq_dl: 'Сохранить как картинку', pq_scan: 'Сканировать QR', pq_scan_h: 'Наведите камеру на QR-код Birga', pq_to_chat: 'Отправить в чат', pq_msg: 'Профиль в Birga', pq_sent: 'Отправлено', pq_noscan: 'На этом устройстве нет сканера QR', tab_reels: 'Reels',
      rv_views: 'просмотров', rv_likers: 'Кому понравилось', rv_nolikes: 'Пока никому не понравилось', rv_open: 'Открыть Reels', rv_gone: 'Reels удалён',
      mp_title: 'Музыка', mp_send: 'Музыка', mp_send_sub: 'MP3 и другие аудиофайлы', mp_local: 'Добавить с устройства', mp_queue: 'Очередь', mp_empty: 'Очередь пуста', mp_unknown: 'Неизвестный исполнитель', mp_fail: 'Не удалось воспроизвести файл',
      lb_title: 'Библиотека', lb_sub: 'Электронные книги: литература и религиозные книги', lb_uz: 'Узбекская литература', lb_ar: 'Арабская литература', lb_ru: 'Русская литература', lb_en: 'Английская литература', lb_din: 'Религиозные книги', lb_din_d: 'Коран, хадисы, Имам Бухари', lb_books: '{n} книг', lb_search: 'Поиск книги или автора', lb_read: 'Читать', lb_cont: 'Продолжить', lb_recent: 'Недавно читали', lb_ch: 'Разделы', lb_src: 'Источник', lb_prev: 'Назад', lb_next: 'Далее', lb_tr: 'Перевод', lb_loading: 'Загрузка…', lb_err: 'Не удалось загрузить', lb_retry: 'Повторить', lb_note: 'Только книги в общественном достоянии или под открытой лицензией (Project Gutenberg, Викитека, alquran.cloud, hadith-api).' },
    en: { pq_share: 'Share profile', pq_title: 'QR code', pq_hint: 'Point a camera at the QR code to open the profile in Birga', pq_copy: 'Copy link', pq_copied: 'Link copied', pq_dl: 'Save as image', pq_scan: 'Scan QR', pq_scan_h: 'Point the camera at a Birga QR code', pq_to_chat: 'Send to chat', pq_msg: 'Profile on Birga', pq_sent: 'Sent', pq_noscan: 'QR scanning is not supported on this device', tab_reels: 'Reels',
      rv_views: 'views', rv_likers: 'Liked by', rv_nolikes: 'No likes yet', rv_open: 'Open Reels', rv_gone: 'Reels deleted',
      mp_title: 'Music', mp_send: 'Music', mp_send_sub: 'MP3 and other audio files', mp_local: 'Add from device', mp_queue: 'Queue', mp_empty: 'Queue is empty', mp_unknown: 'Unknown artist', mp_fail: 'Could not play this file',
      lb_title: 'Library', lb_sub: 'E-books: literature and religious books', lb_uz: 'Uzbek literature', lb_ar: 'Arabic literature', lb_ru: 'Russian literature', lb_en: 'English literature', lb_din: 'Religious books', lb_din_d: 'Quran, hadith, Imam Bukhari', lb_books: '{n} books', lb_search: 'Search a book or author', lb_read: 'Read', lb_cont: 'Continue', lb_recent: 'Recently read', lb_ch: 'Sections', lb_src: 'Source', lb_prev: 'Previous', lb_next: 'Next', lb_tr: 'Translation', lb_loading: 'Loading…', lb_err: 'Could not load', lb_retry: 'Retry', lb_note: 'Only public-domain or openly licensed books (Project Gutenberg, Wikisource, alquran.cloud, hadith-api).' },
  };
  Object.assign(I18N.uz, D.uz); Object.assign(I18N.ru, D.ru); Object.assign(I18N.en, D.en);
}
/* qrcode-generator 1.4.4 — (c) 2009 Kazuhiko Arase, MIT License — https://github.com/kazuhikoarase/qrcode-generator */
var qrcode=function(){var t=function(t,r){var e=t,n=g[r],o=null,i=0,a=null,u=[],f={},c=function(t,r){o=function(t){for(var r=new Array(t),e=0;e<t;e+=1){r[e]=new Array(t);for(var n=0;n<t;n+=1)r[e][n]=null}return r}(i=4*e+17),l(0,0),l(i-7,0),l(0,i-7),s(),h(),d(t,r),e>=7&&v(t),null==a&&(a=p(e,n,u)),w(a,r)},l=function(t,r){for(var e=-1;e<=7;e+=1)if(!(t+e<=-1||i<=t+e))for(var n=-1;n<=7;n+=1)r+n<=-1||i<=r+n||(o[t+e][r+n]=0<=e&&e<=6&&(0==n||6==n)||0<=n&&n<=6&&(0==e||6==e)||2<=e&&e<=4&&2<=n&&n<=4)},h=function(){for(var t=8;t<i-8;t+=1)null==o[t][6]&&(o[t][6]=t%2==0);for(var r=8;r<i-8;r+=1)null==o[6][r]&&(o[6][r]=r%2==0)},s=function(){for(var t=B.getPatternPosition(e),r=0;r<t.length;r+=1)for(var n=0;n<t.length;n+=1){var i=t[r],a=t[n];if(null==o[i][a])for(var u=-2;u<=2;u+=1)for(var f=-2;f<=2;f+=1)o[i+u][a+f]=-2==u||2==u||-2==f||2==f||0==u&&0==f}},v=function(t){for(var r=B.getBCHTypeNumber(e),n=0;n<18;n+=1){var a=!t&&1==(r>>n&1);o[Math.floor(n/3)][n%3+i-8-3]=a}for(n=0;n<18;n+=1){a=!t&&1==(r>>n&1);o[n%3+i-8-3][Math.floor(n/3)]=a}},d=function(t,r){for(var e=n<<3|r,a=B.getBCHTypeInfo(e),u=0;u<15;u+=1){var f=!t&&1==(a>>u&1);u<6?o[u][8]=f:u<8?o[u+1][8]=f:o[i-15+u][8]=f}for(u=0;u<15;u+=1){f=!t&&1==(a>>u&1);u<8?o[8][i-u-1]=f:u<9?o[8][15-u-1+1]=f:o[8][15-u-1]=f}o[i-8][8]=!t},w=function(t,r){for(var e=-1,n=i-1,a=7,u=0,f=B.getMaskFunction(r),c=i-1;c>0;c-=2)for(6==c&&(c-=1);;){for(var g=0;g<2;g+=1)if(null==o[n][c-g]){var l=!1;u<t.length&&(l=1==(t[u]>>>a&1)),f(n,c-g)&&(l=!l),o[n][c-g]=l,-1==(a-=1)&&(u+=1,a=7)}if((n+=e)<0||i<=n){n-=e,e=-e;break}}},p=function(t,r,e){for(var n=A.getRSBlocks(t,r),o=b(),i=0;i<e.length;i+=1){var a=e[i];o.put(a.getMode(),4),o.put(a.getLength(),B.getLengthInBits(a.getMode(),t)),a.write(o)}var u=0;for(i=0;i<n.length;i+=1)u+=n[i].dataCount;if(o.getLengthInBits()>8*u)throw"code length overflow. ("+o.getLengthInBits()+">"+8*u+")";for(o.getLengthInBits()+4<=8*u&&o.put(0,4);o.getLengthInBits()%8!=0;)o.putBit(!1);for(;!(o.getLengthInBits()>=8*u||(o.put(236,8),o.getLengthInBits()>=8*u));)o.put(17,8);return function(t,r){for(var e=0,n=0,o=0,i=new Array(r.length),a=new Array(r.length),u=0;u<r.length;u+=1){var f=r[u].dataCount,c=r[u].totalCount-f;n=Math.max(n,f),o=Math.max(o,c),i[u]=new Array(f);for(var g=0;g<i[u].length;g+=1)i[u][g]=255&t.getBuffer()[g+e];e+=f;var l=B.getErrorCorrectPolynomial(c),h=k(i[u],l.getLength()-1).mod(l);for(a[u]=new Array(l.getLength()-1),g=0;g<a[u].length;g+=1){var s=g+h.getLength()-a[u].length;a[u][g]=s>=0?h.getAt(s):0}}var v=0;for(g=0;g<r.length;g+=1)v+=r[g].totalCount;var d=new Array(v),w=0;for(g=0;g<n;g+=1)for(u=0;u<r.length;u+=1)g<i[u].length&&(d[w]=i[u][g],w+=1);for(g=0;g<o;g+=1)for(u=0;u<r.length;u+=1)g<a[u].length&&(d[w]=a[u][g],w+=1);return d}(o,n)};f.addData=function(t,r){var e=null;switch(r=r||"Byte"){case"Numeric":e=M(t);break;case"Alphanumeric":e=x(t);break;case"Byte":e=m(t);break;case"Kanji":e=L(t);break;default:throw"mode:"+r}u.push(e),a=null},f.isDark=function(t,r){if(t<0||i<=t||r<0||i<=r)throw t+","+r;return o[t][r]},f.getModuleCount=function(){return i},f.make=function(){if(e<1){for(var t=1;t<40;t++){for(var r=A.getRSBlocks(t,n),o=b(),i=0;i<u.length;i++){var a=u[i];o.put(a.getMode(),4),o.put(a.getLength(),B.getLengthInBits(a.getMode(),t)),a.write(o)}var g=0;for(i=0;i<r.length;i++)g+=r[i].dataCount;if(o.getLengthInBits()<=8*g)break}e=t}c(!1,function(){for(var t=0,r=0,e=0;e<8;e+=1){c(!0,e);var n=B.getLostPoint(f);(0==e||t>n)&&(t=n,r=e)}return r}())},f.createTableTag=function(t,r){t=t||2;var e="";e+='<table style="',e+=" border-width: 0px; border-style: none;",e+=" border-collapse: collapse;",e+=" padding: 0px; margin: "+(r=void 0===r?4*t:r)+"px;",e+='">',e+="<tbody>";for(var n=0;n<f.getModuleCount();n+=1){e+="<tr>";for(var o=0;o<f.getModuleCount();o+=1)e+='<td style="',e+=" border-width: 0px; border-style: none;",e+=" border-collapse: collapse;",e+=" padding: 0px; margin: 0px;",e+=" width: "+t+"px;",e+=" height: "+t+"px;",e+=" background-color: ",e+=f.isDark(n,o)?"#000000":"#ffffff",e+=";",e+='"/>';e+="</tr>"}return e+="</tbody>",e+="</table>"},f.createSvgTag=function(t,r,e,n){var o={};"object"==typeof arguments[0]&&(t=(o=arguments[0]).cellSize,r=o.margin,e=o.alt,n=o.title),t=t||2,r=void 0===r?4*t:r,(e="string"==typeof e?{text:e}:e||{}).text=e.text||null,e.id=e.text?e.id||"qrcode-description":null,(n="string"==typeof n?{text:n}:n||{}).text=n.text||null,n.id=n.text?n.id||"qrcode-title":null;var i,a,u,c,g=f.getModuleCount()*t+2*r,l="";for(c="l"+t+",0 0,"+t+" -"+t+",0 0,-"+t+"z ",l+='<svg version="1.1" xmlns="http://www.w3.org/2000/svg"',l+=o.scalable?"":' width="'+g+'px" height="'+g+'px"',l+=' viewBox="0 0 '+g+" "+g+'" ',l+=' preserveAspectRatio="xMinYMin meet"',l+=n.text||e.text?' role="img" aria-labelledby="'+y([n.id,e.id].join(" ").trim())+'"':"",l+=">",l+=n.text?'<title id="'+y(n.id)+'">'+y(n.text)+"</title>":"",l+=e.text?'<description id="'+y(e.id)+'">'+y(e.text)+"</description>":"",l+='<rect width="100%" height="100%" fill="white" cx="0" cy="0"/>',l+='<path d="',a=0;a<f.getModuleCount();a+=1)for(u=a*t+r,i=0;i<f.getModuleCount();i+=1)f.isDark(a,i)&&(l+="M"+(i*t+r)+","+u+c);return l+='" stroke="transparent" fill="black"/>',l+="</svg>"},f.createDataURL=function(t,r){t=t||2,r=void 0===r?4*t:r;var e=f.getModuleCount()*t+2*r,n=r,o=e-r;return I(e,e,function(r,e){if(n<=r&&r<o&&n<=e&&e<o){var i=Math.floor((r-n)/t),a=Math.floor((e-n)/t);return f.isDark(a,i)?0:1}return 1})},f.createImgTag=function(t,r,e){t=t||2,r=void 0===r?4*t:r;var n=f.getModuleCount()*t+2*r,o="";return o+="<img",o+=' src="',o+=f.createDataURL(t,r),o+='"',o+=' width="',o+=n,o+='"',o+=' height="',o+=n,o+='"',e&&(o+=' alt="',o+=y(e),o+='"'),o+="/>"};var y=function(t){for(var r="",e=0;e<t.length;e+=1){var n=t.charAt(e);switch(n){case"<":r+="&lt;";break;case">":r+="&gt;";break;case"&":r+="&amp;";break;case'"':r+="&quot;";break;default:r+=n}}return r};return f.createASCII=function(t,r){if((t=t||1)<2)return function(t){t=void 0===t?2:t;var r,e,n,o,i,a=1*f.getModuleCount()+2*t,u=t,c=a-t,g={"██":"█","█ ":"▀"," █":"▄","  ":" "},l={"██":"▀","█ ":"▀"," █":" ","  ":" "},h="";for(r=0;r<a;r+=2){for(n=Math.floor((r-u)/1),o=Math.floor((r+1-u)/1),e=0;e<a;e+=1)i="█",u<=e&&e<c&&u<=r&&r<c&&f.isDark(n,Math.floor((e-u)/1))&&(i=" "),u<=e&&e<c&&u<=r+1&&r+1<c&&f.isDark(o,Math.floor((e-u)/1))?i+=" ":i+="█",h+=t<1&&r+1>=c?l[i]:g[i];h+="\n"}return a%2&&t>0?h.substring(0,h.length-a-1)+Array(a+1).join("▀"):h.substring(0,h.length-1)}(r);t-=1,r=void 0===r?2*t:r;var e,n,o,i,a=f.getModuleCount()*t+2*r,u=r,c=a-r,g=Array(t+1).join("██"),l=Array(t+1).join("  "),h="",s="";for(e=0;e<a;e+=1){for(o=Math.floor((e-u)/t),s="",n=0;n<a;n+=1)i=1,u<=n&&n<c&&u<=e&&e<c&&f.isDark(o,Math.floor((n-u)/t))&&(i=0),s+=i?g:l;for(o=0;o<t;o+=1)h+=s+"\n"}return h.substring(0,h.length-1)},f.renderTo2dContext=function(t,r){r=r||2;for(var e=f.getModuleCount(),n=0;n<e;n++)for(var o=0;o<e;o++)t.fillStyle=f.isDark(n,o)?"black":"white",t.fillRect(n*r,o*r,r,r)},f};t.stringToBytes=(t.stringToBytesFuncs={default:function(t){for(var r=[],e=0;e<t.length;e+=1){var n=t.charCodeAt(e);r.push(255&n)}return r}}).default,t.createStringToBytes=function(t,r){var e=function(){for(var e=S(t),n=function(){var t=e.read();if(-1==t)throw"eof";return t},o=0,i={};;){var a=e.read();if(-1==a)break;var u=n(),f=n()<<8|n();i[String.fromCharCode(a<<8|u)]=f,o+=1}if(o!=r)throw o+" != "+r;return i}(),n="?".charCodeAt(0);return function(t){for(var r=[],o=0;o<t.length;o+=1){var i=t.charCodeAt(o);if(i<128)r.push(i);else{var a=e[t.charAt(o)];"number"==typeof a?(255&a)==a?r.push(a):(r.push(a>>>8),r.push(255&a)):r.push(n)}}return r}};var r,e,n,o,i,a=1,u=2,f=4,c=8,g={L:1,M:0,Q:3,H:2},l=0,h=1,s=2,v=3,d=4,w=5,p=6,y=7,B=(r=[[],[6,18],[6,22],[6,26],[6,30],[6,34],[6,22,38],[6,24,42],[6,26,46],[6,28,50],[6,30,54],[6,32,58],[6,34,62],[6,26,46,66],[6,26,48,70],[6,26,50,74],[6,30,54,78],[6,30,56,82],[6,30,58,86],[6,34,62,90],[6,28,50,72,94],[6,26,50,74,98],[6,30,54,78,102],[6,28,54,80,106],[6,32,58,84,110],[6,30,58,86,114],[6,34,62,90,118],[6,26,50,74,98,122],[6,30,54,78,102,126],[6,26,52,78,104,130],[6,30,56,82,108,134],[6,34,60,86,112,138],[6,30,58,86,114,142],[6,34,62,90,118,146],[6,30,54,78,102,126,150],[6,24,50,76,102,128,154],[6,28,54,80,106,132,158],[6,32,58,84,110,136,162],[6,26,54,82,110,138,166],[6,30,58,86,114,142,170]],e=1335,n=7973,i=function(t){for(var r=0;0!=t;)r+=1,t>>>=1;return r},(o={}).getBCHTypeInfo=function(t){for(var r=t<<10;i(r)-i(e)>=0;)r^=e<<i(r)-i(e);return 21522^(t<<10|r)},o.getBCHTypeNumber=function(t){for(var r=t<<12;i(r)-i(n)>=0;)r^=n<<i(r)-i(n);return t<<12|r},o.getPatternPosition=function(t){return r[t-1]},o.getMaskFunction=function(t){switch(t){case l:return function(t,r){return(t+r)%2==0};case h:return function(t,r){return t%2==0};case s:return function(t,r){return r%3==0};case v:return function(t,r){return(t+r)%3==0};case d:return function(t,r){return(Math.floor(t/2)+Math.floor(r/3))%2==0};case w:return function(t,r){return t*r%2+t*r%3==0};case p:return function(t,r){return(t*r%2+t*r%3)%2==0};case y:return function(t,r){return(t*r%3+(t+r)%2)%2==0};default:throw"bad maskPattern:"+t}},o.getErrorCorrectPolynomial=function(t){for(var r=k([1],0),e=0;e<t;e+=1)r=r.multiply(k([1,C.gexp(e)],0));return r},o.getLengthInBits=function(t,r){if(1<=r&&r<10)switch(t){case a:return 10;case u:return 9;case f:case c:return 8;default:throw"mode:"+t}else if(r<27)switch(t){case a:return 12;case u:return 11;case f:return 16;case c:return 10;default:throw"mode:"+t}else{if(!(r<41))throw"type:"+r;switch(t){case a:return 14;case u:return 13;case f:return 16;case c:return 12;default:throw"mode:"+t}}},o.getLostPoint=function(t){for(var r=t.getModuleCount(),e=0,n=0;n<r;n+=1)for(var o=0;o<r;o+=1){for(var i=0,a=t.isDark(n,o),u=-1;u<=1;u+=1)if(!(n+u<0||r<=n+u))for(var f=-1;f<=1;f+=1)o+f<0||r<=o+f||0==u&&0==f||a==t.isDark(n+u,o+f)&&(i+=1);i>5&&(e+=3+i-5)}for(n=0;n<r-1;n+=1)for(o=0;o<r-1;o+=1){var c=0;t.isDark(n,o)&&(c+=1),t.isDark(n+1,o)&&(c+=1),t.isDark(n,o+1)&&(c+=1),t.isDark(n+1,o+1)&&(c+=1),0!=c&&4!=c||(e+=3)}for(n=0;n<r;n+=1)for(o=0;o<r-6;o+=1)t.isDark(n,o)&&!t.isDark(n,o+1)&&t.isDark(n,o+2)&&t.isDark(n,o+3)&&t.isDark(n,o+4)&&!t.isDark(n,o+5)&&t.isDark(n,o+6)&&(e+=40);for(o=0;o<r;o+=1)for(n=0;n<r-6;n+=1)t.isDark(n,o)&&!t.isDark(n+1,o)&&t.isDark(n+2,o)&&t.isDark(n+3,o)&&t.isDark(n+4,o)&&!t.isDark(n+5,o)&&t.isDark(n+6,o)&&(e+=40);var g=0;for(o=0;o<r;o+=1)for(n=0;n<r;n+=1)t.isDark(n,o)&&(g+=1);return e+=Math.abs(100*g/r/r-50)/5*10},o),C=function(){for(var t=new Array(256),r=new Array(256),e=0;e<8;e+=1)t[e]=1<<e;for(e=8;e<256;e+=1)t[e]=t[e-4]^t[e-5]^t[e-6]^t[e-8];for(e=0;e<255;e+=1)r[t[e]]=e;var n={glog:function(t){if(t<1)throw"glog("+t+")";return r[t]},gexp:function(r){for(;r<0;)r+=255;for(;r>=256;)r-=255;return t[r]}};return n}();function k(t,r){if(void 0===t.length)throw t.length+"/"+r;var e=function(){for(var e=0;e<t.length&&0==t[e];)e+=1;for(var n=new Array(t.length-e+r),o=0;o<t.length-e;o+=1)n[o]=t[o+e];return n}(),n={getAt:function(t){return e[t]},getLength:function(){return e.length},multiply:function(t){for(var r=new Array(n.getLength()+t.getLength()-1),e=0;e<n.getLength();e+=1)for(var o=0;o<t.getLength();o+=1)r[e+o]^=C.gexp(C.glog(n.getAt(e))+C.glog(t.getAt(o)));return k(r,0)},mod:function(t){if(n.getLength()-t.getLength()<0)return n;for(var r=C.glog(n.getAt(0))-C.glog(t.getAt(0)),e=new Array(n.getLength()),o=0;o<n.getLength();o+=1)e[o]=n.getAt(o);for(o=0;o<t.getLength();o+=1)e[o]^=C.gexp(C.glog(t.getAt(o))+r);return k(e,0).mod(t)}};return n}var A=function(){var t=[[1,26,19],[1,26,16],[1,26,13],[1,26,9],[1,44,34],[1,44,28],[1,44,22],[1,44,16],[1,70,55],[1,70,44],[2,35,17],[2,35,13],[1,100,80],[2,50,32],[2,50,24],[4,25,9],[1,134,108],[2,67,43],[2,33,15,2,34,16],[2,33,11,2,34,12],[2,86,68],[4,43,27],[4,43,19],[4,43,15],[2,98,78],[4,49,31],[2,32,14,4,33,15],[4,39,13,1,40,14],[2,121,97],[2,60,38,2,61,39],[4,40,18,2,41,19],[4,40,14,2,41,15],[2,146,116],[3,58,36,2,59,37],[4,36,16,4,37,17],[4,36,12,4,37,13],[2,86,68,2,87,69],[4,69,43,1,70,44],[6,43,19,2,44,20],[6,43,15,2,44,16],[4,101,81],[1,80,50,4,81,51],[4,50,22,4,51,23],[3,36,12,8,37,13],[2,116,92,2,117,93],[6,58,36,2,59,37],[4,46,20,6,47,21],[7,42,14,4,43,15],[4,133,107],[8,59,37,1,60,38],[8,44,20,4,45,21],[12,33,11,4,34,12],[3,145,115,1,146,116],[4,64,40,5,65,41],[11,36,16,5,37,17],[11,36,12,5,37,13],[5,109,87,1,110,88],[5,65,41,5,66,42],[5,54,24,7,55,25],[11,36,12,7,37,13],[5,122,98,1,123,99],[7,73,45,3,74,46],[15,43,19,2,44,20],[3,45,15,13,46,16],[1,135,107,5,136,108],[10,74,46,1,75,47],[1,50,22,15,51,23],[2,42,14,17,43,15],[5,150,120,1,151,121],[9,69,43,4,70,44],[17,50,22,1,51,23],[2,42,14,19,43,15],[3,141,113,4,142,114],[3,70,44,11,71,45],[17,47,21,4,48,22],[9,39,13,16,40,14],[3,135,107,5,136,108],[3,67,41,13,68,42],[15,54,24,5,55,25],[15,43,15,10,44,16],[4,144,116,4,145,117],[17,68,42],[17,50,22,6,51,23],[19,46,16,6,47,17],[2,139,111,7,140,112],[17,74,46],[7,54,24,16,55,25],[34,37,13],[4,151,121,5,152,122],[4,75,47,14,76,48],[11,54,24,14,55,25],[16,45,15,14,46,16],[6,147,117,4,148,118],[6,73,45,14,74,46],[11,54,24,16,55,25],[30,46,16,2,47,17],[8,132,106,4,133,107],[8,75,47,13,76,48],[7,54,24,22,55,25],[22,45,15,13,46,16],[10,142,114,2,143,115],[19,74,46,4,75,47],[28,50,22,6,51,23],[33,46,16,4,47,17],[8,152,122,4,153,123],[22,73,45,3,74,46],[8,53,23,26,54,24],[12,45,15,28,46,16],[3,147,117,10,148,118],[3,73,45,23,74,46],[4,54,24,31,55,25],[11,45,15,31,46,16],[7,146,116,7,147,117],[21,73,45,7,74,46],[1,53,23,37,54,24],[19,45,15,26,46,16],[5,145,115,10,146,116],[19,75,47,10,76,48],[15,54,24,25,55,25],[23,45,15,25,46,16],[13,145,115,3,146,116],[2,74,46,29,75,47],[42,54,24,1,55,25],[23,45,15,28,46,16],[17,145,115],[10,74,46,23,75,47],[10,54,24,35,55,25],[19,45,15,35,46,16],[17,145,115,1,146,116],[14,74,46,21,75,47],[29,54,24,19,55,25],[11,45,15,46,46,16],[13,145,115,6,146,116],[14,74,46,23,75,47],[44,54,24,7,55,25],[59,46,16,1,47,17],[12,151,121,7,152,122],[12,75,47,26,76,48],[39,54,24,14,55,25],[22,45,15,41,46,16],[6,151,121,14,152,122],[6,75,47,34,76,48],[46,54,24,10,55,25],[2,45,15,64,46,16],[17,152,122,4,153,123],[29,74,46,14,75,47],[49,54,24,10,55,25],[24,45,15,46,46,16],[4,152,122,18,153,123],[13,74,46,32,75,47],[48,54,24,14,55,25],[42,45,15,32,46,16],[20,147,117,4,148,118],[40,75,47,7,76,48],[43,54,24,22,55,25],[10,45,15,67,46,16],[19,148,118,6,149,119],[18,75,47,31,76,48],[34,54,24,34,55,25],[20,45,15,61,46,16]],r=function(t,r){var e={};return e.totalCount=t,e.dataCount=r,e},e={};return e.getRSBlocks=function(e,n){var o=function(r,e){switch(e){case g.L:return t[4*(r-1)+0];case g.M:return t[4*(r-1)+1];case g.Q:return t[4*(r-1)+2];case g.H:return t[4*(r-1)+3];default:return}}(e,n);if(void 0===o)throw"bad rs block @ typeNumber:"+e+"/errorCorrectionLevel:"+n;for(var i=o.length/3,a=[],u=0;u<i;u+=1)for(var f=o[3*u+0],c=o[3*u+1],l=o[3*u+2],h=0;h<f;h+=1)a.push(r(c,l));return a},e}(),b=function(){var t=[],r=0,e={getBuffer:function(){return t},getAt:function(r){var e=Math.floor(r/8);return 1==(t[e]>>>7-r%8&1)},put:function(t,r){for(var n=0;n<r;n+=1)e.putBit(1==(t>>>r-n-1&1))},getLengthInBits:function(){return r},putBit:function(e){var n=Math.floor(r/8);t.length<=n&&t.push(0),e&&(t[n]|=128>>>r%8),r+=1}};return e},M=function(t){var r=a,e=t,n={getMode:function(){return r},getLength:function(t){return e.length},write:function(t){for(var r=e,n=0;n+2<r.length;)t.put(o(r.substring(n,n+3)),10),n+=3;n<r.length&&(r.length-n==1?t.put(o(r.substring(n,n+1)),4):r.length-n==2&&t.put(o(r.substring(n,n+2)),7))}},o=function(t){for(var r=0,e=0;e<t.length;e+=1)r=10*r+i(t.charAt(e));return r},i=function(t){if("0"<=t&&t<="9")return t.charCodeAt(0)-"0".charCodeAt(0);throw"illegal char :"+t};return n},x=function(t){var r=u,e=t,n={getMode:function(){return r},getLength:function(t){return e.length},write:function(t){for(var r=e,n=0;n+1<r.length;)t.put(45*o(r.charAt(n))+o(r.charAt(n+1)),11),n+=2;n<r.length&&t.put(o(r.charAt(n)),6)}},o=function(t){if("0"<=t&&t<="9")return t.charCodeAt(0)-"0".charCodeAt(0);if("A"<=t&&t<="Z")return t.charCodeAt(0)-"A".charCodeAt(0)+10;switch(t){case" ":return 36;case"$":return 37;case"%":return 38;case"*":return 39;case"+":return 40;case"-":return 41;case".":return 42;case"/":return 43;case":":return 44;default:throw"illegal char :"+t}};return n},m=function(r){var e=f,n=t.stringToBytes(r),o={getMode:function(){return e},getLength:function(t){return n.length},write:function(t){for(var r=0;r<n.length;r+=1)t.put(n[r],8)}};return o},L=function(r){var e=c,n=t.stringToBytesFuncs.SJIS;if(!n)throw"sjis not supported.";!function(){var t=n("友");if(2!=t.length||38726!=(t[0]<<8|t[1]))throw"sjis not supported."}();var o=n(r),i={getMode:function(){return e},getLength:function(t){return~~(o.length/2)},write:function(t){for(var r=o,e=0;e+1<r.length;){var n=(255&r[e])<<8|255&r[e+1];if(33088<=n&&n<=40956)n-=33088;else{if(!(57408<=n&&n<=60351))throw"illegal char at "+(e+1)+"/"+n;n-=49472}n=192*(n>>>8&255)+(255&n),t.put(n,13),e+=2}if(e<r.length)throw"illegal char at "+(e+1)}};return i},D=function(){var t=[],r={writeByte:function(r){t.push(255&r)},writeShort:function(t){r.writeByte(t),r.writeByte(t>>>8)},writeBytes:function(t,e,n){e=e||0,n=n||t.length;for(var o=0;o<n;o+=1)r.writeByte(t[o+e])},writeString:function(t){for(var e=0;e<t.length;e+=1)r.writeByte(t.charCodeAt(e))},toByteArray:function(){return t},toString:function(){var r="";r+="[";for(var e=0;e<t.length;e+=1)e>0&&(r+=","),r+=t[e];return r+="]"}};return r},S=function(t){var r=t,e=0,n=0,o=0,i={read:function(){for(;o<8;){if(e>=r.length){if(0==o)return-1;throw"unexpected end of file./"+o}var t=r.charAt(e);if(e+=1,"="==t)return o=0,-1;t.match(/^\s$/)||(n=n<<6|a(t.charCodeAt(0)),o+=6)}var i=n>>>o-8&255;return o-=8,i}},a=function(t){if(65<=t&&t<=90)return t-65;if(97<=t&&t<=122)return t-97+26;if(48<=t&&t<=57)return t-48+52;if(43==t)return 62;if(47==t)return 63;throw"c:"+t};return i},I=function(t,r,e){for(var n=function(t,r){var e=t,n=r,o=new Array(t*r),i={setPixel:function(t,r,n){o[r*e+t]=n},write:function(t){t.writeString("GIF87a"),t.writeShort(e),t.writeShort(n),t.writeByte(128),t.writeByte(0),t.writeByte(0),t.writeByte(0),t.writeByte(0),t.writeByte(0),t.writeByte(255),t.writeByte(255),t.writeByte(255),t.writeString(","),t.writeShort(0),t.writeShort(0),t.writeShort(e),t.writeShort(n),t.writeByte(0);var r=a(2);t.writeByte(2);for(var o=0;r.length-o>255;)t.writeByte(255),t.writeBytes(r,o,255),o+=255;t.writeByte(r.length-o),t.writeBytes(r,o,r.length-o),t.writeByte(0),t.writeString(";")}},a=function(t){for(var r=1<<t,e=1+(1<<t),n=t+1,i=u(),a=0;a<r;a+=1)i.add(String.fromCharCode(a));i.add(String.fromCharCode(r)),i.add(String.fromCharCode(e));var f,c,g,l=D(),h=(f=l,c=0,g=0,{write:function(t,r){if(t>>>r!=0)throw"length over";for(;c+r>=8;)f.writeByte(255&(t<<c|g)),r-=8-c,t>>>=8-c,g=0,c=0;g|=t<<c,c+=r},flush:function(){c>0&&f.writeByte(g)}});h.write(r,n);var s=0,v=String.fromCharCode(o[s]);for(s+=1;s<o.length;){var d=String.fromCharCode(o[s]);s+=1,i.contains(v+d)?v+=d:(h.write(i.indexOf(v),n),i.size()<4095&&(i.size()==1<<n&&(n+=1),i.add(v+d)),v=d)}return h.write(i.indexOf(v),n),h.write(e,n),h.flush(),l.toByteArray()},u=function(){var t={},r=0,e={add:function(n){if(e.contains(n))throw"dup key:"+n;t[n]=r,r+=1},size:function(){return r},indexOf:function(r){return t[r]},contains:function(r){return void 0!==t[r]}};return e};return i}(t,r),o=0;o<r;o+=1)for(var i=0;i<t;i+=1)n.setPixel(i,o,e(i,o));var a=D();n.write(a);for(var u=function(){var t=0,r=0,e=0,n="",o={},i=function(t){n+=String.fromCharCode(a(63&t))},a=function(t){if(t<0);else{if(t<26)return 65+t;if(t<52)return t-26+97;if(t<62)return t-52+48;if(62==t)return 43;if(63==t)return 47}throw"n:"+t};return o.writeByte=function(n){for(t=t<<8|255&n,r+=8,e+=1;r>=6;)i(t>>>r-6),r-=6},o.flush=function(){if(r>0&&(i(t<<6-r),t=0,r=0),e%3!=0)for(var o=3-e%3,a=0;a<o;a+=1)n+="="},o.toString=function(){return n},o}(),f=a.toByteArray(),c=0;c<f.length;c+=1)u.writeByte(f[c]);return u.flush(),"data:image/gif;base64,"+u};return t}();qrcode.stringToBytesFuncs["UTF-8"]=function(t){return function(t){for(var r=[],e=0;e<t.length;e++){var n=t.charCodeAt(e);n<128?r.push(n):n<2048?r.push(192|n>>6,128|63&n):n<55296||n>=57344?r.push(224|n>>12,128|n>>6&63,128|63&n):(e++,n=65536+((1023&n)<<10|1023&t.charCodeAt(e)),r.push(240|n>>18,128|n>>12&63,128|n>>6&63,128|63&n))}return r}(t)};
const lsGet = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };
const nfmt33 = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, '') + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'K' : String(n || 0));

/* ---------- 1) Profil QR-kodi va ulashish ---------- */
const ProfShare = {
  link: (u) => `${location.origin}/?u=${u.id}`,
  svg(text, px = 240) {
    const q = qrcode(0, 'M'); q.addData(text); q.make(); const n = q.getModuleCount(); let d = '';
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) d += `M${c},${r}h1v1h-1z`;
    return `<svg class="pq-svg" viewBox="-2 -2 ${n + 4} ${n + 4}" width="${px}" height="${px}" shape-rendering="crispEdges"><rect x="-2" y="-2" width="${n + 4}" height="${n + 4}" fill="#fff"/><path d="${d}" fill="#111827"/></svg>`;
  },
  qr(u) {
    const link = this.link(u);
    modal(`<h3>${esc(t('pq_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <div class="pq-card"><div class="pq-u">${avatar(u)}<div><b>${esc(u.name || '')}</b>${u.username ? `<small>@${esc(u.username)}</small>` : ''}</div></div>
      <div class="pq-box">${this.svg(link)}<span class="pq-logo">B</span></div><p class="muted tiny">${esc(t('pq_hint'))}</p></div>
      <div class="rs-sheet pq-acts"><button data-pq="copy">🔗 ${esc(t('pq_copy'))}</button><button data-pq="share">📤 ${esc(t('pq_share'))}</button><button data-pq="png">🖼 ${esc(t('pq_dl'))}</button>${'BarcodeDetector' in window ? `<button data-pq="scan">📷 ${esc(t('pq_scan'))}</button>` : ''}</div>`);
    $('#modal-card .pq-acts').onclick = (e) => { const k = e.target.closest('[data-pq]')?.dataset.pq; if (!k) return; if (k === 'copy') this.copy(link); if (k === 'share') this.share(u); if (k === 'png') this.png(u); if (k === 'scan') this.scan(); };
  },
  async copy(link) { try { await navigator.clipboard.writeText(link); toast(t('pq_copied')); } catch { prompt('', link); } },
  share(u) {
    const link = this.link(u);
    modal(`<h3>${esc(t('pq_share'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="rs-sheet pq-sh">
      <button data-ps="chat">💬 ${esc(t('pq_to_chat'))}</button><button data-ps="copy">🔗 ${esc(t('pq_copy'))}</button><button data-ps="qr">${PQR_IC} ${esc(t('pq_title'))}</button>${navigator.share ? `<button data-ps="other">📤 ${esc(t('rl_other') || 'Boshqa')}</button>` : ''}</div>`);
    $('#modal-card .pq-sh').onclick = (e) => {
      const k = e.target.closest('[data-ps]')?.dataset.ps; if (!k) return;
      if (k === 'copy') { closeModal(); this.copy(link); }
      if (k === 'qr') this.qr(u);
      if (k === 'other') { closeModal(); navigator.share({ title: u.name || 'Birga', text: `${t('pq_msg')}: ${u.name || ''}`, url: link }).catch(() => {}); }
      if (k === 'chat') pickChat33(async (id) => { try { await emitSend({ chatId: id, type: 'text', text: `👤 ${t('pq_msg')}: ${u.name || ''}${u.username ? ' (@' + u.username + ')' : ''}\n${link}` }); toast(t('pq_sent')); } catch (er) { toast(er.message); } });
    };
  },
  png(u) {
    const q = qrcode(0, 'M'); q.addData(this.link(u)); q.make(); const n = q.getModuleCount(); const s = 12, pad = 4 * s, W = n * s + pad * 2;
    const cv = Object.assign(document.createElement('canvas'), { width: W, height: W + 90 }); const g = cv.getContext('2d');
    g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.fillStyle = '#111827';
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) g.fillRect(pad + c * s, pad + r * s, s, s);
    g.font = 'bold 30px system-ui, sans-serif'; g.textAlign = 'center'; g.fillText(u.name || 'Birga', W / 2, W + 30); g.font = '22px system-ui, sans-serif'; g.fillStyle = '#6B7280'; g.fillText(u.username ? '@' + u.username + ' · Birga' : 'Birga', W / 2, W + 64);
    cv.toBlob((b) => { const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `Birga_${(u.username || u.id)}_QR.png`; document.body.appendChild(a); a.click(); a.remove(); }, 'image/png');
  },
  async scan() {
    if (!('BarcodeDetector' in window)) return toast(t('pq_noscan'));
    let st; try { st = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }); } catch (e) { return toast(e.message); }
    modal(`<h3>${esc(t('pq_scan'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="pq-cam"><video playsinline muted autoplay></video><i></i></div><p class="muted tiny">${esc(t('pq_scan_h'))}</p>`);
    const v = $('#modal-card .pq-cam video'); v.srcObject = st; const det = new BarcodeDetector({ formats: ['qr_code'] }); let on = true;
    const stop = () => { on = false; st.getTracks().forEach((x) => x.stop()); };
    const mo = new MutationObserver(() => { if ($('#modal').classList.contains('hidden') || !document.body.contains(v)) { stop(); mo.disconnect(); } }); mo.observe($('#modal'), { attributes: true, childList: true, subtree: true });
    const tick = async () => { if (!on) return; try { const r = await det.detect(v); const raw = r[0]?.rawValue; if (raw) { const m = raw.match(/[?&]u=(\d+)/), mr = raw.match(/[?&]reel=(\d+)/); if (m || mr) { stop(); closeModal(); if (m) return openProfile(+m[1]); return ReelView.openId(+mr[1]); } if (/^https?:\/\//.test(raw)) { stop(); closeModal(); window.open(raw, '_blank', 'noopener'); return; } } } catch {} setTimeout(tick, 350); };
    v.onloadedmetadata = () => tick();
  },
};
function pickChat33(cb) {
  const chats = [...S.chats.values()].filter((c) => c.type !== 'channel' || ['owner', 'admin'].includes(c.role)).sort((a, b) => (b.last?.created_at || 0) - (a.last?.created_at || 0));
  modal(`<h3>${esc(t('rl_pick') || t('pq_to_chat'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="pick1">${chats.map((c) => `<button data-c="${c.id}">${typeof chatAvatar === 'function' ? chatAvatar(c) : ''}<b>${esc(chatTitle(c))}</b></button>`).join('')}</div>`);
  $('#modal-card .pick1').onclick = (ev) => { const id = +ev.target.closest('[data-c]')?.dataset.c; if (!id) return; closeModal(); cb(id); };
}
// ?u=ID havolasi — kirgandan keyin profil ochiladi
if (U_LINK && /^\d+$/.test(U_LINK)) { const go = () => { if (!S.me) return setTimeout(go, 700); try { sessionStorage.removeItem('birga_ulink'); } catch {} if (+U_LINK !== S.me.id) openProfile(+U_LINK); }; setTimeout(go, 1200); }

/* ---------- 2) Reels: ko'rishlar, kim yoqtirdi, profil Reels bo'limi, alohida ko'ruvchi ---------- */
const ReelCache = { m: new Map(), get(id) { if (!this.m.has(id)) this.m.set(id, api('/api/reels/' + id).catch((e) => { this.m.delete(id); throw e; })); return this.m.get(id); } };
const reelView = (it, cb) => { if (!it || it._seen) return; it._seen = true; api(`/api/reels/${it.id}/view`, { body: {} }).then((r) => { if (r?.views != null) { it.views = r.views; cb?.(); } }).catch(() => {}); };
const reelThumb = (it) => it.kind === 'yt' ? `<img src="https://i.ytimg.com/vi/${encodeURIComponent(it.igCode)}/hqdefault.jpg" alt="" loading="lazy">` : it.kind === 'ig' ? `<div class="rt-ig">📸<small>Instagram</small></div>` : `<video src="${esc(it.file)}#t=0.1" muted playsinline preload="metadata"></video>`;
const Likers = {
  async open(it) {
    modal(`<h3>❤️ ${esc(t('rv_likers'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted tiny">👁 ${nfmt33(it.views)} ${esc(t('rv_views'))} · ❤️ ${nfmt33(it.likes)}</p><div class="lk-list"><p class="empty-note">…</p></div>`);
    try { const r = await api(`/api/reels/${it.id}/likes`); const box = $('#modal-card .lk-list'); if (!box) return;
      box.innerHTML = r.likes.length ? r.likes.map((x) => `<button class="lk-row" data-uid="${x.user.id}">${avatar(x.user)}<div><b>${esc(x.user.name || '')}</b>${x.user.username ? `<small>@${esc(x.user.username)}</small>` : ''}</div><small class="muted">${x.at ? esc(ago(x.at)) : ''}</small></button>`).join('') : `<p class="empty-note">${esc(t('rv_nolikes'))}</p>`;
      box.onclick = (e) => { const b = e.target.closest('[data-uid]'); if (b) { closeModal(); ReelView.close(); openProfile(+b.dataset.uid); } };
    } catch (e) { const box = $('#modal-card .lk-list'); if (box) box.innerHTML = `<p class="empty-note">${esc(e.message)}</p>`; }
  },
};
// asosiy lentaga ko'rishlar soni va egasi uchun "kim yoqtirdi"
{
  const deco = (slot, it) => { const sd = slot?.querySelector('.reel-side'); if (!sd || !it) return; sd.querySelector('.rs-views')?.remove(); sd.insertAdjacentHTML('afterbegin', `<button class="rs-views${it.mine ? ' mine' : ''}" title="${esc(it.mine ? t('rv_likers') : t('rv_views'))}"><svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3" fill="currentColor"/></svg><span>${nfmt33(it.views)}</span></button>`); };
  const decoAll = () => $$('#reels-feed .reel-slot').forEach((s) => deco(s, Reels.items[+s.dataset.i]));
  const bR = Reels.render.bind(Reels); Reels.render = function () { bR(); decoAll(); };
  const bP = Reels.paintSide.bind(Reels); Reels.paintSide = function (i) { bP(i); deco($(`#reels-feed .reel-slot[data-i="${i}"]`), this.items[i]); };
  const bM = Reels.mount.bind(Reels); Reels.mount = function (slot) { bM(slot); const i = +slot.dataset.i; reelView(this.items[i], () => Reels.paintSide(i)); };
  $('#reels-feed').addEventListener('click', (e) => { const b = e.target.closest('.rs-views'); if (!b) return; e.stopPropagation(); const it = Reels.items[+b.closest('.reel-slot').dataset.i]; if (it?.mine) Likers.open(it); else toast(`👁 ${nfmt33(it?.views)} ${t('rv_views')}`); }, true);
  // egasi yurakni bosib turadi — kim yoqtirgani ochiladi
  let lp = null; $('#reels-feed').addEventListener('pointerdown', (e) => { const b = e.target.closest('.rs-like'); if (!b) return; const it = Reels.items[+b.closest('.reel-slot').dataset.i]; if (!it?.mine) return; lp = setTimeout(() => { lp = 'done'; Likers.open(it); }, 550); });
  ['pointerup', 'pointercancel', 'pointerleave'].forEach((ev) => $('#reels-feed').addEventListener(ev, () => { if (lp && lp !== 'done') clearTimeout(lp); setTimeout(() => (lp = null), 0); }));
  $('#reels-feed').addEventListener('click', (e) => { if (lp === 'done' && e.target.closest('.rs-like')) { e.stopPropagation(); lp = null; } }, true);
}
// Bitta yoki bir nechta Reels uchun to'liq ekranli ko'ruvchi (profil, chat)
const ReelView = {
  list: [], i: 0,
  el() { let e = $('#rv-ov'); if (!e) { document.body.insertAdjacentHTML('beforeend', '<div class="rv-ov hidden" id="rv-ov"></div>'); e = $('#rv-ov'); this.bind(e); } return e; },
  open(list, i = 0) { this.list = list; this.i = i; const e = this.el(); if (e.classList.contains('hidden')) { e.classList.remove('hidden'); pushOverlay('reelview'); } Reels.pause?.(); this.paint(); },
  async openId(id) { try { const it = await ReelCache.get(id); this.open([it], 0); } catch { toast(t('rv_gone')); } },
  close(fromBack) { const e = $('#rv-ov'); if (!e || e.classList.contains('hidden')) return; e.querySelector('video')?.pause(); e.innerHTML = ''; e.classList.add('hidden'); if (!fromBack) popOverlay('reelview'); },
  ctx() { return { items: this.list, paintSide: () => this.side() }; },
  paint() {
    const it = this.list[this.i]; const e = this.el(); if (!it) return this.close();
    const media = it.kind === 'yt' ? `<iframe class="rv-media" src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(it.igCode)}?autoplay=1&loop=1&playlist=${encodeURIComponent(it.igCode)}&playsinline=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>`
      : it.kind === 'ig' ? `<iframe class="rv-media" src="https://www.instagram.com/${it.igKind}/${encodeURIComponent(it.igCode)}/embed/" allow="autoplay; encrypted-media; picture-in-picture; clipboard-write" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>`
      : `<video class="rv-media rv-video" src="${esc(it.file)}" playsinline loop autoplay></video>`;
    e.innerHTML = `<div class="rv-top"><button class="icon-btn light" data-rv="close">${icon('back')}</button>${this.list.length > 1 ? `<span>${this.i + 1} / ${this.list.length}</span>` : '<span></span>'}</div>${media}
      <div class="rv-meta"><button class="reel-user" data-rvu="${it.user?.id}">${avatar(it.user || {}, 'sm')}<b>${esc(it.user?.name || '')}</b></button>${it.kind === 'yt' ? `<a class="reel-src yt" href="https://www.youtube.com/${it.igKind === 'ytl' ? 'watch?v=' : 'shorts/'}${encodeURIComponent(it.igCode)}" target="_blank" rel="noopener">▶ YouTube</a>` : it.kind === 'ig' ? '<span class="reel-src ig">Instagram</span>' : ''}${it.caption ? `<div class="reel-cap">${linkify(it.caption)}</div>` : ''}</div>
      <div class="rv-side"></div>${this.i > 0 ? '<button class="rv-nav up" data-rv="prev">⌃</button>' : ''}${this.i < this.list.length - 1 ? '<button class="rv-nav dn" data-rv="next">⌄</button>' : ''}`;
    const v = e.querySelector('video'); if (v) v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
    this.side(); reelView(it, () => this.side());
  },
  side() {
    const it = this.list[this.i]; const s = $('#rv-ov .rv-side'); if (!s || !it) return;
    s.innerHTML = `<button data-rv="views" class="${it.mine ? 'mine' : ''}"><span class="ic">👁</span><span>${nfmt33(it.views)}</span></button><button data-rv="like" class="${it.liked ? 'on' : ''}"><span class="ic">${it.liked ? '❤️' : '🤍'}</span><span>${nfmt33(it.likes)}</span></button><button data-rv="com"><span class="ic">💬</span><span>${nfmt33(it.comments)}</span></button><button data-rv="share"><span class="ic">📤</span></button>${it.mine ? `<button data-rv="likers"><span class="ic">👥</span><span>${esc(t('rv_likers'))}</span></button>` : ''}`;
  },
  bind(e) {
    e.addEventListener('click', (ev) => {
      const u = ev.target.closest('[data-rvu]'); if (u) { this.close(); return openProfile(+u.dataset.rvu); }
      const k = ev.target.closest('[data-rv]')?.dataset.rv; if (!k) { const v = ev.target.closest('.rv-video'); if (v) v.paused ? v.play() : v.pause(); return; }
      const it = this.list[this.i];
      if (k === 'close') return this.close();
      if (k === 'prev' && this.i > 0) { this.i--; return this.paint(); }
      if (k === 'next' && this.i < this.list.length - 1) { this.i++; return this.paint(); }
      if (k === 'like') return Reels.like.call(this.ctx(), this.i);
      if (k === 'com') return Reels.comments.call(this.ctx(), this.i);
      if (k === 'share') return Reels.share.call(this.ctx(), this.i);
      if (k === 'likers' || (k === 'views' && it.mine)) return Likers.open(it);
      if (k === 'views') toast(`👁 ${nfmt33(it.views)} ${t('rv_views')}`);
    });
    let y0 = null; e.addEventListener('touchstart', (ev) => { y0 = ev.touches[0].clientY; }, { passive: true });
    e.addEventListener('touchend', (ev) => { if (y0 == null) return; const dy = ev.changedTouches[0].clientY - y0; y0 = null; if (Math.abs(dy) < 70) return; if (dy < 0 && this.i < this.list.length - 1) { this.i++; this.paint(); } else if (dy > 0 && this.i > 0) { this.i--; this.paint(); } });
    document.addEventListener('keydown', (ev) => { if (e.classList.contains('hidden')) return; if (ev.key === 'ArrowDown' && this.i < this.list.length - 1) { this.i++; this.paint(); } if (ev.key === 'ArrowUp' && this.i > 0) { this.i--; this.paint(); } if (ev.key === 'Escape') this.close(); });
  },
};
OV_CLOSE.reelview = () => ReelView.close(true);
// Profil — Reels bo'limi
{
  const baseLPT = loadProfileTab;
  loadProfileTab = async function (u) {
    if (PP.tab !== 'reels') return baseLPT(u);
    const box = PP.el.querySelector('#pp-content'); if (!box) return; box.innerHTML = `<p class="empty-note">…</p>`;
    const r = await api(`/api/users/${u.id}/reels`).catch(() => ({ items: [] }));
    if (PP.tab !== 'reels') return; PP.reels = r.items || [];
    box.innerHTML = PP.reels.length ? `<div class="pp-rgrid">${PP.reels.map((it, i) => `<div class="cell" data-ri="${i}">${reelThumb(it)}<span class="rg-v">👁 ${nfmt33(it.views)}</span><span class="rg-l">❤ ${nfmt33(it.likes)}</span>${it.kind === 'yt' ? '<span class="rg-k">▶</span>' : ''}</div>`).join('')}</div>` : `<p class="empty-note">${esc(t('empty_tab'))}</p>`;
    box.onclick = (e) => { const c = e.target.closest('[data-ri]'); if (c) ReelView.open(PP.reels, +c.dataset.ri); };
  };
}
// Reels ulashish: chatga ilova ichidagi video sifatida yuboriladi
{
  const baseShare = Reels.share;
  Reels.share = function (i) {
    baseShare.call(this, i); const it = this.items[i]; const sheet = $('#modal-card .rs-sheet'); if (!sheet || !it) return;
    sheet.addEventListener('click', (e) => {
      if (e.target.closest('[data-rs]')?.dataset.rs !== 'chat') return; e.stopImmediatePropagation();
      const link = `${location.origin}/?reel=${it.id}`;
      pickChat33(async (id) => { try { await emitSend({ chatId: id, type: 'text', text: `🎬 Reels${it.caption ? ': ' + it.caption.slice(0, 120) : ''}\n${link}`, meta: { reel: { id: it.id } } }); toast(t('rl_sent')); } catch (er) { toast(er.message); } });
    }, true);
  };
  const reelIdOf = (m) => { if (m.deleted || m.type !== 'text') return 0; if (m.meta?.reel?.id) return +m.meta.reel.id; const x = (m.text || '').match(/https?:\/\/[^\s/]+\/\?reel=(\d+)/); return x && x[0].includes(location.host) ? +x[1] : 0; };
  const baseMI33 = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI33(m, c, tail, gap); const id = reelIdOf(m); if (!id) return h;
    const cap = (m.text || '').replace(/https?:\/\/\S+/g, '').replace(/^🎬 Reels:?\s*/, '').trim();
    const card = `<div class="rm-card" data-rmid="${id}"><div class="rm-media"><div class="rm-ph">🎬</div></div><div class="rm-foot"><b>🎬 Reels</b>${cap ? `<span>${esc(cap.slice(0, 90))}</span>` : ''}</div></div>`;
    return h.replace('<div class="bubble">', '<div class="bubble rm-b">' + card);
  };
  const fill = async (el) => {
    el.dataset.ok = '1'; const id = +el.dataset.rmid;
    try { const it = await ReelCache.get(id); const md = el.querySelector('.rm-media');
      md.innerHTML = it.kind === 'video' || it.file ? `<video src="${esc(it.file)}#t=0.1" muted playsinline preload="metadata" loop></video>` : reelThumb(it);
      md.insertAdjacentHTML('beforeend', `<span class="rm-play">▶</span><span class="rm-st">👁 ${nfmt33(it.views)} · ❤ ${nfmt33(it.likes)}</span>`);
      el.querySelector('.rm-foot b').innerHTML = `${avatar(it.user || {}, 'xs')} ${esc(it.user?.name || 'Reels')}`;
    } catch { el.classList.add('gone'); el.querySelector('.rm-media').innerHTML = `<div class="rm-ph">🚫<small>${esc(t('rv_gone'))}</small></div>`; }
  };
  const scan = () => $$('#messages .rm-card:not([data-ok])').forEach(fill);
  new MutationObserver(() => { clearTimeout(scan.t); scan.t = setTimeout(scan, 60); }).observe($('#messages'), { childList: true, subtree: true });
  $('#messages').addEventListener('click', async (e) => {
    const card = e.target.closest('.rm-card'); const a = e.target.closest('a[href]');
    if (card && !card.classList.contains('gone')) { e.preventDefault(); e.stopImmediatePropagation(); return ReelView.openId(+card.dataset.rmid); }
    if (!a) return; let u; try { u = new URL(a.href); } catch { return; } if (u.host !== location.host) return;
    const uid = u.searchParams.get('u'), rid = u.searchParams.get('reel');
    if (uid && /^\d+$/.test(uid)) { e.preventDefault(); e.stopImmediatePropagation(); openProfile(+uid); }
    else if (rid && /^\d+$/.test(rid)) { e.preventDefault(); e.stopImmediatePropagation(); ReelView.openId(+rid); }
  }, true);
}

/* ---------- 3) Musiqa pleyer: chatdagi audio fayllar, fon rejimida ijro (Media Session) ---------- */
const AUD_RX = /\.(mp3|m4a|aac|ogg|oga|opus|wav|flac|weba|amr|wma)$/i;
const isMusic = (m) => !m.deleted && m.type === 'file' && (m.meta?.music || AUD_RX.test(m.meta?.name || '') || /^audio\//.test(m.mime || ''));
const musTags = (name) => { const b = String(name || '').replace(/\.[a-z0-9]{2,5}$/i, '').replace(/[_]+/g, ' ').trim(); const p = b.split(/\s+[-–—]\s+/); return p.length > 1 ? { a: p[0].trim().slice(0, 80), t: p.slice(1).join(' - ').trim().slice(0, 120) } : { t: b.slice(0, 120), a: '' }; };
const MP = {
  q: [], i: -1, a: null, shuffle: false, rep: 0,
  audio() {
    if (this.a) return this.a; const a = this.a = new Audio(); a.preload = 'auto'; a.id = 'mz-audio'; document.body.appendChild(a);
    a.addEventListener('timeupdate', () => this.prog()); a.addEventListener('play', () => this.paint()); a.addEventListener('pause', () => this.paint());
    a.addEventListener('ended', () => { if (this.rep === 2) { a.currentTime = 0; a.play(); } else this.next(true); });
    a.addEventListener('error', () => { if (this.cur()) { toast(t('mp_fail')); setTimeout(() => this.next(true), 600); } });
    a.addEventListener('loadedmetadata', () => this.ms());
    return a;
  },
  cur() { return this.q[this.i]; },
  play(list, i) { this.q = list; this.i = i; this.load(); },
  load() {
    const it = this.cur(); if (!it) return this.stop(); const a = this.audio();
    $$('audio, video').forEach((x) => { if (x !== a && !x.paused && !x.closest('#call-screen, .call-mini')) x.pause(); });
    a.src = it.src; a.play().catch(() => {}); this.bar(); this.ms(); this.paint();
  },
  toggle() { const a = this.audio(); if (!this.cur()) return; a.paused ? a.play().catch(() => {}) : a.pause(); },
  next(auto) { if (!this.q.length) return; if (this.shuffle && this.q.length > 1) { let j; do j = Math.floor(Math.random() * this.q.length); while (j === this.i); this.i = j; } else if (this.i < this.q.length - 1) this.i++; else if (this.rep === 1 || !auto) this.i = 0; else { this.a.pause(); this.paint(); return; } this.load(); },
  prev() { const a = this.audio(); if (a.currentTime > 4 || this.i <= 0) { a.currentTime = 0; return; } this.i--; this.load(); },
  stop() { if (this.a) { this.a.pause(); this.a.removeAttribute('src'); this.a.load(); } this.q = []; this.i = -1; $('#mz-bar')?.remove(); try { navigator.mediaSession.metadata = null; navigator.mediaSession.playbackState = 'none'; } catch {} this.paint(); },
  ms() {
    const it = this.cur(); if (!it || !('mediaSession' in navigator)) return; const s = navigator.mediaSession;
    try { s.metadata = new MediaMetadata({ title: it.t, artist: it.a || 'Birga', album: 'Birga', artwork: [{ src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' }, { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' }] }); } catch {}
    if (!this._msb) { this._msb = true; const h = (k, f) => { try { s.setActionHandler(k, f); } catch {} };
      h('play', () => this.a.play()); h('pause', () => this.a.pause()); h('nexttrack', () => this.next()); h('previoustrack', () => this.prev()); h('stop', () => this.stop());
      h('seekbackward', (d) => { this.a.currentTime = Math.max(0, this.a.currentTime - (d.seekOffset || 10)); }); h('seekforward', (d) => { this.a.currentTime = Math.min(this.a.duration || 0, this.a.currentTime + (d.seekOffset || 10)); });
      h('seekto', (d) => { if (d.fastSeek && 'fastSeek' in this.a) this.a.fastSeek(d.seekTime); else this.a.currentTime = d.seekTime; }); }
  },
  bar() {
    if ($('#mz-bar')) return; document.body.insertAdjacentHTML('beforeend', `<div class="mz-bar" id="mz-bar"><div class="mz-disc">♪</div><div class="mz-txt" data-mp="full"><b></b><small></small></div><button data-mp="prev" class="mz-b">⏮</button><button data-mp="tog" class="mz-b mz-tog">▶</button><button data-mp="next" class="mz-b">⏭</button><button data-mp="close" class="mz-b mz-x">✕</button><i class="mz-line"></i></div>`);
    const bar = $('#mz-bar'); const pos = lsGet('birga_mp_pos', null); if (pos != null) bar.style.bottom = Math.max(8, Math.min(innerHeight - 70, pos)) + 'px';
    bar.addEventListener('click', (e) => { const k = e.target.closest('[data-mp]')?.dataset.mp; if (k === 'tog') this.toggle(); if (k === 'next') this.next(); if (k === 'prev') this.prev(); if (k === 'close') this.stop(); if (k === 'full') this.full(); });
    // yuqori-pastga surib joyini o'zgartirish
    let y0 = null, b0 = 0, moved = false; const disc = bar.querySelector('.mz-disc');
    disc.addEventListener('pointerdown', (e) => { y0 = e.clientY; b0 = parseFloat(getComputedStyle(bar).bottom); moved = false; disc.setPointerCapture(e.pointerId); });
    disc.addEventListener('pointermove', (e) => { if (y0 == null) return; const dy = y0 - e.clientY; if (Math.abs(dy) > 4) moved = true; bar.style.bottom = Math.max(8, Math.min(innerHeight - 70, b0 + dy)) + 'px'; });
    disc.addEventListener('pointerup', () => { if (y0 != null && moved) lsSet('birga_mp_pos', parseFloat(bar.style.bottom)); else if (y0 != null) this.full(); y0 = null; });
  },
  paint() {
    const it = this.cur(); const bar = $('#mz-bar'); const on = it && this.a && !this.a.paused;
    if (bar && it) { bar.querySelector('.mz-txt b').textContent = it.t; bar.querySelector('.mz-txt small').textContent = it.a || t('mp_unknown'); bar.querySelector('.mz-tog').textContent = on ? '⏸' : '▶'; bar.classList.toggle('on', !!on); }
    try { if ('mediaSession' in navigator && it) navigator.mediaSession.playbackState = on ? 'playing' : 'paused'; } catch {}
    $$('.mus[data-mus]').forEach((el) => { const me = it && String(it.id) === el.dataset.mus; el.classList.toggle('cur', !!me); el.querySelector('.mus-pl').textContent = me && on ? '⏸' : '▶'; if (!me) el.querySelector('.mus-pr i').style.width = '0'; });
    const f = $('#modal-card .mpf'); if (f && it) { f.querySelector('.mpf-t').textContent = it.t; f.querySelector('.mpf-a').textContent = it.a || t('mp_unknown'); f.querySelector('[data-mf="tog"]').textContent = on ? '⏸' : '▶'; f.querySelector('.mpf-disc').classList.toggle('spin', !!on); this.qpaint(); }
  },
  prog() {
    const a = this.a, it = this.cur(); if (!a || !it) return; const p = a.duration ? a.currentTime / a.duration : 0;
    const l = $('#mz-bar .mz-line'); if (l) l.style.width = (p * 100).toFixed(1) + '%';
    const el = $(`.mus[data-mus="${it.id}"] .mus-pr i`); if (el) el.style.width = (p * 100).toFixed(1) + '%';
    const f = $('#modal-card .mpf'); if (f) { const r = f.querySelector('.mpf-seek'); if (!r._drag) r.value = Math.round(p * 1000); f.querySelector('.mpf-c').textContent = fmtDur(a.currentTime); f.querySelector('.mpf-d').textContent = fmtDur(a.duration || 0); }
    if ('mediaSession' in navigator && a.duration && isFinite(a.duration) && !(this._pt > Date.now() - 4000)) { this._pt = Date.now(); try { navigator.mediaSession.setPositionState({ duration: a.duration, position: Math.min(a.currentTime, a.duration), playbackRate: a.playbackRate }); } catch {} }
  },
  full() {
    const it = this.cur();
    modal(`<h3>🎵 ${esc(t('mp_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="mpf">
      <div class="mpf-disc">♪</div><b class="mpf-t">${esc(it?.t || '—')}</b><small class="mpf-a">${esc(it?.a || '')}</small>
      <input type="range" class="mpf-seek" min="0" max="1000" value="0"><div class="mpf-tm"><span class="mpf-c">0:00</span><span class="mpf-d">0:00</span></div>
      <div class="mpf-ctl"><button data-mf="shuf" class="${this.shuffle ? 'on' : ''}">🔀</button><button data-mf="prev">⏮</button><button data-mf="tog" class="big">▶</button><button data-mf="next">⏭</button><button data-mf="rep" class="${this.rep ? 'on' : ''}">${this.rep === 2 ? '🔂' : '🔁'}</button></div>
      <div class="mpf-qh"><b>${esc(t('mp_queue'))}</b><button data-mf="local">📁 ${esc(t('mp_local'))}</button></div><div class="mpf-q"></div></div>`);
    const f = $('#modal-card .mpf'); const r = f.querySelector('.mpf-seek');
    r.addEventListener('input', () => { r._drag = true; }); r.addEventListener('change', () => { r._drag = false; if (this.a?.duration) this.a.currentTime = (r.value / 1000) * this.a.duration; });
    f.addEventListener('click', (e) => {
      const q = e.target.closest('[data-qi]'); if (q) { this.i = +q.dataset.qi; return this.load(); }
      const k = e.target.closest('[data-mf]')?.dataset.mf; if (!k) return;
      if (k === 'tog') this.toggle(); if (k === 'next') this.next(); if (k === 'prev') this.prev();
      if (k === 'shuf') { this.shuffle = !this.shuffle; e.target.classList.toggle('on', this.shuffle); }
      if (k === 'rep') { this.rep = (this.rep + 1) % 3; e.target.classList.toggle('on', !!this.rep); e.target.textContent = this.rep === 2 ? '🔂' : '🔁'; }
      if (k === 'local') this.pickLocal();
    });
    this.paint(); this.prog();
  },
  qpaint() { const b = $('#modal-card .mpf-q'); if (!b) return; b.innerHTML = this.q.length ? this.q.map((x, i) => `<button data-qi="${i}" class="${i === this.i ? 'on' : ''}"><span>${i === this.i ? '▶' : i + 1}</span><div><b>${esc(x.t)}</b><small>${esc(x.a || t('mp_unknown'))}</small></div></button>`).join('') : `<p class="empty-note">${esc(t('mp_empty'))}</p>`; },
  pickLocal() {
    const inp = Object.assign(document.createElement('input'), { type: 'file', accept: 'audio/*', multiple: true });
    inp.onchange = () => { const add = [...inp.files].map((f, k) => ({ id: 'l' + Date.now() + k, src: URL.createObjectURL(f), ...musTags(f.name) })); if (!add.length) return; const start = this.q.length; this.q = this.q.concat(add); if (!this.cur() || this.a?.paused) { this.i = start; this.load(); } else this.paint(); };
    inp.click();
  },
};
{
  // audio fayl yuborilganda ijrochi/nom saqlanadi
  const baseSM = sendMedia;
  sendMedia = function (blob, type, extra = {}) {
    if (type === 'file' && blob && (/^audio\//.test(blob.type) || AUD_RX.test(blob.name || ''))) extra = { ...extra, meta: { ...(extra.meta || {}), name: extra.meta?.name || blob.name, music: musTags(blob.name) } };
    return baseSM(blob, type, extra);
  };
  // xabarda musiqa kartasi
  const baseMI_mp = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI_mp(m, c, tail, gap); if (!isMusic(m) || (m.gone && !m.localUrl)) return h;
    const tg = m.meta?.music?.t ? m.meta.music : musTags(m.meta?.name); const cur = MP.cur() && String(MP.cur().id) === String(m.id || m.tempId);
    const card = `<div class="mus${cur ? ' cur' : ''}" data-mus="${m.id || m.tempId}"><button class="mus-pl" type="button">${cur && MP.a && !MP.a.paused ? '⏸' : '▶'}</button><div class="mus-b"><b>${esc(tg.t || t('t_file'))}</b><small>${esc(tg.a || t('mp_unknown'))} · ${m.pending ? Math.round((m.progress || 0) * 100) + '%' : fmtSize(m.size || 0)}</small><span class="mus-pr"><i></i></span></div><a class="mus-dl" href="${esc(m.file || '#')}" download="${esc(m.meta?.name || 'audio')}" target="_blank" title="⬇">⬇</a></div>`;
    return h.replace(/<a class="filebox"[\s\S]*?<\/a>/, card);
  };
  $('#messages').addEventListener('click', (e) => {
    const card = e.target.closest('.mus[data-mus]'); if (!card || e.target.closest('.mus-dl')) return; e.preventDefault(); e.stopImmediatePropagation();
    const id = card.dataset.mus; if (MP.cur() && String(MP.cur().id) === id) return MP.toggle();
    const list = (S.msgs.get(S.current) || []).filter(isMusic).filter((m) => m.file || m.localUrl).map((m) => { const tg = m.meta?.music?.t ? m.meta.music : musTags(m.meta?.name); return { id: String(m.id || m.tempId), src: m.localUrl || mediaSrc(m) || m.file, t: tg.t || 'Audio', a: tg.a || '' }; });
    const i = list.findIndex((x) => x.id === id); if (i >= 0) MP.play(list, i);
  }, true);
  const basePV33 = preview;
  preview = function (m) { if (m && isMusic(m)) { const tg = m.meta?.music?.t ? m.meta.music : musTags(m.meta?.name); return `<span class="tag">🎵 ${esc(t('mp_title'))}</span> ${esc((tg.a ? tg.a + ' — ' : '') + (tg.t || ''))}`; } if (m && !m.deleted && m.type === 'text' && m.meta?.reel) return `<span class="tag">🎬 Reels</span>`; return basePV33(m); };
  // biriktirish menyusiga "Musiqa"
  const baseAtt33 = $('#btn-attach').onclick;
  $('#btn-attach').onclick = (e) => {
    baseAtt33(e); const sheet = $('#modal-card .att-sheet'); if (!sheet || sheet.querySelector('[data-at33]')) return;
    sheet.insertAdjacentHTML('beforeend', `<button class="row-btn" data-at33="mus"><span class="ri c2">🎵</span><span>${esc(t('mp_send'))}<small>${esc(t('mp_send_sub'))}</small></span></button>`);
    sheet.querySelector('[data-at33]').addEventListener('click', (ev) => {
      ev.stopPropagation(); closeModal(); const chatId = S.current;
      const inp = Object.assign(document.createElement('input'), { type: 'file', accept: 'audio/*,.mp3,.m4a,.ogg,.wav,.flac,.aac,.opus', multiple: true });
      inp.onchange = () => [...inp.files].forEach((f) => sendMedia(f, 'file', { chatId, meta: { name: f.name } })); inp.click();
    });
  };
}

/* ---------- 4) Kutubxona (Bilim bo'limi ichida) ---------- */
const CYR2LAT = { а: 'a', б: 'b', в: 'v', г: 'g', д: 'd', е: 'e', ё: 'yo', ж: 'j', з: 'z', и: 'i', й: 'y', к: 'k', л: 'l', м: 'm', н: 'n', о: 'o', п: 'p', р: 'r', с: 's', т: 't', у: 'u', ф: 'f', х: 'x', ц: 's', ч: 'ch', ш: 'sh', щ: 'sh', ъ: '’', ы: 'i', ь: '', э: 'e', ю: 'yu', я: 'ya', ў: 'o‘', қ: 'q', ғ: 'g‘', ҳ: 'h' };
const uzLat = (s) => String(s).replace(/(^|[^а-яёўқғҳ])е/gi, (m, p, o, str) => p + (m.slice(-1) === 'Е' ? 'Ye' : 'ye')).replace(/[а-яёўқғҳ]/gi, (ch) => { const lo = ch.toLowerCase(); const r = CYR2LAT[lo] ?? ch; return ch === lo ? r : r.charAt(0).toUpperCase() + r.slice(1); });
const Lib = {
  CATS: [['uz', '🇺🇿'], ['ar', '🕌'], ['ru', '🇷🇺'], ['en', '🇬🇧'], ['din', '☪️']], lists: {}, fs: lsGet('birga_lib_fs', 18), th: lsGet('birga_lib_th', 'light'),
  pos: () => lsGet('birga_lib_pos', {}),
  el: () => Quiz.el(),
  head(title, back) { return `<header class="qz-head"><button class="icon-btn" data-lb="${back}">${icon('back')}</button><h2>${title}</h2></header>`; },
  cover(b) { const g = GRADS[[...String(b.id)].reduce((s, c) => s + c.charCodeAt(0), 0) % GRADS.length]; return `<div class="lb-cv" style="background:linear-gradient(150deg,${g[0]},${g[1]})">${b.img ? `<img src="${esc(b.img)}" alt="" loading="lazy" onerror="this.remove()">` : ''}<span>${esc(b.ic || '')}</span><b>${esc((b.t || '').slice(0, 60))}</b></div>`; },
  home() {
    const e = this.el(); const pos = this.pos(); const rec = Object.entries(pos).sort((a, b) => b[1].at - a[1].at).slice(0, 8);
    e.innerHTML = this.head(`📚 ${esc(t('lb_title'))}`, 'quiz') + `<div class="qz-body lb-body"><p class="qz-info">${esc(t('lb_sub'))}</p>
      <div class="lb-cats">${this.CATS.map(([k, ic]) => `<button class="lb-cat c-${k}" data-lc="${k}"><span>${ic}</span><b>${esc(t('lb_' + k))}</b><small>${k === 'din' ? esc(t('lb_din_d')) : this.lists[k] ? esc(t('lb_books', { n: this.lists[k].length })) : '100+'}</small></button>`).join('')}</div>
      ${rec.length ? `<h3 class="qz-h">🕮 ${esc(t('lb_recent'))}</h3><div class="lb-rec">${rec.map(([id, p]) => `<button data-lr="${esc(id)}" data-ch="${p.ch}">${this.cover({ id, t: p.t, img: p.img })}<small>${esc(p.ct || '')}</small></button>`).join('')}</div>` : ''}
      <p class="muted tiny lb-note">${esc(t('lb_note'))}</p></div>`;
  },
  async cat(k) {
    const e = this.el(); this.curCat = k;
    e.innerHTML = this.head(`${this.CATS.find((x) => x[0] === k)[1]} ${esc(t('lb_' + k))}`, 'home') + `<div class="qz-body lb-body"><input class="field lb-q" placeholder="${esc(t('lb_search'))}" type="search"><div class="lb-grid"><p class="qz-loading">${esc(t('lb_loading'))}</p></div></div>`;
    try { if (!this.lists[k]) this.lists[k] = (await api('/api/lib/list?cat=' + k)).items; }
    catch (er) { if (this.curCat === k) e.querySelector('.lb-grid').innerHTML = `<p class="empty-note">${esc(er.message)}</p><button class="btn-ghost" data-lc="${k}">${esc(t('lb_retry'))}</button>`; return; }
    if (this.curCat !== k || !e.querySelector('.lb-grid')) return;
    const draw = (q) => { const L = this.lists[k].filter((b) => !q || (b.t + ' ' + b.a).toLowerCase().includes(q)); e.querySelector('.lb-grid').innerHTML = L.map((b) => `<button class="lb-bk" data-lb-id="${esc(b.id)}">${this.cover(b)}<b>${esc(b.t)}</b><small>${esc(b.a || b.src || '')}</small></button>`).join('') || `<p class="empty-note">—</p>`; };
    draw(''); e.querySelector('.lb-q').oninput = (ev) => draw(ev.target.value.trim().toLowerCase());
  },
  async book(id) {
    const e = this.el(); this.curBook = id;
    e.innerHTML = this.head(`📖 ${esc(t('lb_title'))}`, this.curCat ? 'cat' : 'home') + `<div class="qz-body lb-body"><p class="qz-loading">${esc(t('lb_loading'))}</p></div>`;
    let b; try { b = await api('/api/lib/book?id=' + encodeURIComponent(id)); } catch (er) { if (this.curBook === id) e.querySelector('.lb-body').innerHTML = `<p class="empty-note">${esc(er.message)}</p><button class="btn-ghost" data-lb-id="${esc(id)}">${esc(t('lb_retry'))}</button>`; return; }
    if (this.curBook !== id) return; this.b = b; const p = this.pos()[id];
    const meta = (this.lists[this.curCat] || []).find((x) => x.id === id) || {};
    e.querySelector('.lb-body').innerHTML = `<div class="lb-hd">${this.cover({ ...meta, ...b, img: meta.img })}<div><h3>${esc(b.t)}</h3>${b.a ? `<p>${esc(b.a)}</p>` : ''}<small class="muted">${esc(t('lb_src'))}: ${esc(b.src)}</small>
      <button class="btn-primary" data-lch="${p ? p.ch : 0}">${esc(p ? t('lb_cont') + ' · ' + (b.ch[p.ch]?.t || '') : t('lb_read'))}</button></div></div>
      <h3 class="qz-h">${esc(t('lb_ch'))} (${b.ch.length})</h3><div class="lb-chs">${b.ch.map((c, i) => `<button data-lch="${i}" class="${p && p.ch === i ? 'on' : ''}">${esc(uzLatIf(c.t))}</button>`).join('')}</div>`;
  },
  async read(id, ch, y = 0) {
    const e = this.el(); if (!this.b || this.b.id !== id) { try { this.b = await api('/api/lib/book?id=' + encodeURIComponent(id)); } catch (er) { return toast(er.message); } }
    const b = this.b; ch = Math.max(0, Math.min(b.ch.length - 1, ch)); this.ch = ch; const tr = lsGet('birga_lib_tr_' + (id === 'q' ? 'q' : 'h'), id === 'q' ? 'uz.sodik' : (b.tr || [])[0]);
    e.innerHTML = `<header class="qz-head lb-rh"><button class="icon-btn" data-lb="book">${icon('back')}</button><h2>${esc(uzLatIf(b.ch[ch]?.t || b.t))}</h2><button class="lb-tb" data-lf="-">A−</button><button class="lb-tb" data-lf="+">A+</button><button class="lb-tb" data-lth>${this.th === 'dark' ? '☀️' : this.th === 'sepia' ? '🌙' : '📜'}</button></header>
      ${b.tr?.length ? `<div class="lb-trs"><span>${esc(t('lb_tr'))}:</span>${b.tr.map((x) => `<button class="chip${x === tr ? ' on' : ''}" data-ltr="${x}">${esc({ 'uz.sodik': 'O‘zbekcha', 'ru.kuliev': 'Русский', 'en.sahih': 'English', eng: 'English', rus: 'Русский', tur: 'Türkçe', urd: 'اردو' }[x] || x)}</button>`).join('')}</div>` : ''}
      <div class="lb-reader th-${this.th}" style="--lfs:${this.fs}px"><p class="qz-loading">${esc(t('lb_loading'))}</p></div>`;
    let r; try { r = await api(`/api/lib/read?id=${encodeURIComponent(id)}&ch=${ch}&tr=${encodeURIComponent(tr || '')}`); } catch (er) { const rd = e.querySelector('.lb-reader'); if (rd) rd.innerHTML = `<p class="empty-note">${esc(er.message)}</p><button class="btn-ghost" data-lch="${ch}">${esc(t('lb_retry'))}</button>`; return; }
    const rd = e.querySelector('.lb-reader'); if (!rd || this.ch !== ch) return;
    const tx = (s) => esc(LANG === 'uz' && /[а-яё]/i.test(s) && (tr === 'uz.sodik') ? uzLat(s) : s);
    let body = '';
    if (r.ayat) body = (ch !== 0 && ch !== 8 ? '<p class="lb-bsm" dir="rtl">بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ</p>' : '') + r.ayat.map((a) => `<div class="lb-ay"><p class="lb-ar" dir="rtl">${esc(ch !== 0 && a.n === 1 ? a.ar.replace(/^﻿?بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ\s*/, '') : a.ar)} <span class="lb-n">﴿${a.n}﴾</span></p><p class="lb-tr">${a.n}. ${tx(a.tr)}</p></div>`).join('');
    else if (r.hadis) body = r.hadis.map((h) => `<div class="lb-ay"><b class="lb-hn">№ ${esc(String(h.n))}</b>${h.ar ? `<p class="lb-ar" dir="rtl">${esc(h.ar)}</p>` : ''}${h.tr ? `<p class="lb-tr" dir="auto">${esc(h.tr)}</p>` : ''}${h.g ? `<small class="muted">${esc(h.g)}</small>` : ''}</div>`).join('');
    else body = String(r.text || '').split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean).map((p) => `<p dir="auto">${esc(p)}</p>`).join('');
    rd.innerHTML = body + `<div class="lb-pn">${ch > 0 ? `<button class="btn-ghost" data-lch="${ch - 1}">← ${esc(t('lb_prev'))}</button>` : '<span></span>'}<small>${ch + 1} / ${b.ch.length}</small>${ch < b.ch.length - 1 ? `<button class="btn-primary" data-lch="${ch + 1}">${esc(t('lb_next'))} →</button>` : '<span></span>'}</div>`;
    const sc = e.querySelector('.lb-reader'); sc.scrollTop = y * (sc.scrollHeight - sc.clientHeight);
    const meta = Object.values(this.lists).flat().find((x) => x.id === id) || {};
    const save = () => { const p = this.pos(); p[id] = { ch, y: sc.scrollHeight > sc.clientHeight ? sc.scrollTop / (sc.scrollHeight - sc.clientHeight) : 0, t: b.t, ct: uzLatIf(b.ch[ch]?.t || ''), img: meta.img || p[id]?.img || '', at: Date.now() }; const ks = Object.keys(p).sort((a, c) => p[c].at - p[a].at); ks.slice(40).forEach((k) => delete p[k]); lsSet('birga_lib_pos', p); };
    save(); let tm; sc.onscroll = () => { clearTimeout(tm); tm = setTimeout(save, 400); };
  },
};
const uzLatIf = (s) => (LANG === 'uz' && /[а-яё]/i.test(s) && !/[ыщ]/i.test(s) ? uzLat(s) : s);
{
  const baseHome = Quiz.home.bind(Quiz);
  Quiz.home = async function () {
    await baseHome(); const body = $('#quiz-ov .qz-body'); if (!body || body.querySelector('.lb-entry')) return;
    body.insertAdjacentHTML('afterbegin', `<button class="lb-entry" data-lb="home"><span>📚</span><div><b>${esc(t('lb_title'))}</b><small>${esc(t('lb_sub'))}</small></div><i>›</i></button>`);
  };
  document.addEventListener('click', (ev) => {
    const ov = ev.target.closest('#quiz-ov'); if (!ov) return; const b = ev.target.closest('button'); if (!b) return;
    const d = b.dataset; let hit = true;
    if (d.lb === 'quiz') Quiz.home(); else if (d.lb === 'home') Lib.home(); else if (d.lb === 'cat') Lib.cat(Lib.curCat); else if (d.lb === 'book') Lib.book(Lib.b?.id || Lib.curBook);
    else if (d.lc) Lib.cat(d.lc); else if (d.lbId) Lib.book(d.lbId); else if (d.lr) { const p = Lib.pos()[d.lr]; Lib.curBook = d.lr; Lib.read(d.lr, p?.ch || 0, p?.y || 0); }
    else if (d.lch != null) Lib.read(Lib.b?.id || Lib.curBook, +d.lch, +d.lch === Lib.pos()[Lib.b?.id]?.ch ? Lib.pos()[Lib.b.id].y : 0);
    else if (d.lf) { Lib.fs = Math.max(13, Math.min(34, Lib.fs + (d.lf === '+' ? 2 : -2))); lsSet('birga_lib_fs', Lib.fs); $('#quiz-ov .lb-reader')?.style.setProperty('--lfs', Lib.fs + 'px'); }
    else if (d.lth != null) { Lib.th = { light: 'sepia', sepia: 'dark', dark: 'light' }[Lib.th]; lsSet('birga_lib_th', Lib.th); const r = $('#quiz-ov .lb-reader'); if (r) r.className = 'lb-reader th-' + Lib.th; b.textContent = Lib.th === 'dark' ? '☀️' : Lib.th === 'sepia' ? '🌙' : '📜'; }
    else if (d.ltr) { lsSet('birga_lib_tr_' + (Lib.b.id === 'q' ? 'q' : 'h'), d.ltr); Lib.read(Lib.b.id, Lib.ch, 0); }
    else hit = false;
    if (hit) { ev.stopPropagation(); ev.preventDefault(); }
  }, true);
}

document.head.insertAdjacentHTML('beforeend', `<style>
.pp-top{display:flex;justify-content:space-between;align-items:center}.pp-tr{display:flex;gap:6px}.pp-tr .icon-btn{background:rgba(0,0,0,.28);color:#fff;border-radius:50%;width:40px;height:40px;display:grid;place-items:center;backdrop-filter:blur(6px)}
.pq-card{display:flex;flex-direction:column;align-items:center;gap:12px;text-align:center;padding:4px 0 10px}.pq-u{display:flex;align-items:center;gap:10px;text-align:left}.pq-u small{display:block;color:var(--muted)}
.pq-box{position:relative;background:#fff;border-radius:22px;padding:14px;box-shadow:0 10px 30px rgba(0,0,0,.18)}.pq-svg{display:block;width:min(64vw,240px);height:auto}
.pq-logo{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:44px;height:44px;border-radius:12px;background:var(--grad,#6D5DF6);color:#fff;font:800 24px/44px system-ui;text-align:center;border:4px solid #fff}
.pq-cam{position:relative;border-radius:16px;overflow:hidden;background:#000;aspect-ratio:1}.pq-cam video{width:100%;height:100%;object-fit:cover}.pq-cam i{position:absolute;inset:18%;border:3px solid #fff;border-radius:18px;box-shadow:0 0 0 999px rgba(0,0,0,.35)}
.rs-sheet button svg{vertical-align:-5px}
.reel-side .rs-views{display:flex;flex-direction:column;align-items:center;gap:2px;color:#fff;background:none;font-size:12px;font-weight:700}.reel-side .rs-views svg{width:30px;height:30px;filter:drop-shadow(0 1px 3px rgba(0,0,0,.5))}.reel-side .rs-views.mine span::after{content:' ›'}
.lk-list{max-height:60vh;overflow:auto;display:flex;flex-direction:column;gap:2px}.lk-row{display:flex;align-items:center;gap:10px;padding:8px;border-radius:12px;text-align:left;background:none;color:inherit}.lk-row:hover{background:var(--hover,rgba(0,0,0,.05))}.lk-row div{flex:1;min-width:0}.lk-row small{display:block;color:var(--muted)}
.pp-rgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:3px;padding:3px}.pp-rgrid .cell{position:relative;aspect-ratio:9/16;background:#111;overflow:hidden;border-radius:6px;cursor:pointer}.pp-rgrid .cell video,.pp-rgrid .cell img{width:100%;height:100%;object-fit:cover;display:block}
.pp-rgrid span{position:absolute;color:#fff;font-size:12px;font-weight:700;text-shadow:0 1px 3px rgba(0,0,0,.8)}.rg-v{left:6px;bottom:5px}.rg-l{right:6px;bottom:5px}.rg-k{right:6px;top:5px;background:#f00;border-radius:4px;padding:0 4px;text-shadow:none}
.rt-ig{width:100%;height:100%;display:grid;place-items:center;align-content:center;font-size:34px;color:#fff;background:linear-gradient(160deg,#F58529,#DD2A7B,#8134AF)}.rt-ig small{font-size:12px}
.rv-ov{position:fixed;inset:0;z-index:70;background:#000;color:#fff;display:flex;align-items:center;justify-content:center}.rv-ov.hidden{display:none}.rv-media{width:100%;height:100%;max-width:min(100vw,calc(100vh*9/16));border:0;object-fit:contain;background:#000}
.rv-top{position:absolute;top:0;left:0;right:0;display:flex;justify-content:space-between;align-items:center;padding:calc(env(safe-area-inset-top) + 8px) 10px 8px;z-index:2;background:linear-gradient(rgba(0,0,0,.5),transparent)}.rv-top span{font-weight:700;opacity:.85;margin-right:8px}
.rv-meta{position:absolute;left:12px;right:84px;bottom:calc(env(safe-area-inset-bottom) + 16px);z-index:2;text-shadow:0 1px 3px rgba(0,0,0,.8)}.rv-meta .reel-user{display:flex;align-items:center;gap:8px;background:none;color:#fff}.rv-meta .reel-cap{margin-top:6px;max-height:30vh;overflow:auto}.rv-meta .reel-src{display:inline-block;margin-top:6px;color:#fff;font-size:12px;background:rgba(255,255,255,.18);padding:2px 8px;border-radius:10px;text-decoration:none}
.rv-side{position:absolute;right:8px;bottom:calc(env(safe-area-inset-bottom) + 90px);display:flex;flex-direction:column;gap:14px;z-index:2}.rv-side button{display:flex;flex-direction:column;align-items:center;gap:2px;background:none;color:#fff;font-size:12px;font-weight:700;max-width:72px;text-align:center;text-shadow:0 1px 3px rgba(0,0,0,.7)}.rv-side .ic{font-size:28px;line-height:1}
.rv-nav{position:absolute;right:14px;z-index:2;width:40px;height:40px;border-radius:50%;background:rgba(255,255,255,.16);color:#fff;font-size:22px}.rv-nav.up{top:30%}.rv-nav.dn{top:calc(30% + 50px)}
.bubble.rm-b{padding:4px 4px 6px;max-width:min(78vw,270px)}.rm-card{cursor:pointer;border-radius:14px;overflow:hidden;background:#000;margin-bottom:4px}.rm-media{position:relative;aspect-ratio:9/14;background:#111;display:grid;place-items:center}
.rm-media video,.rm-media img,.rm-media .rt-ig{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.rm-ph{color:#fff;font-size:38px;display:grid;place-items:center;gap:4px}.rm-ph small{font-size:12px}
.rm-play{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:54px;height:54px;border-radius:50%;background:rgba(0,0,0,.45);color:#fff;font-size:22px;display:grid;place-items:center;backdrop-filter:blur(4px);padding-left:4px}
.rm-st{position:absolute;left:8px;bottom:6px;color:#fff;font-size:12px;font-weight:700;text-shadow:0 1px 3px rgba(0,0,0,.8)}.rm-foot{padding:6px 8px;color:#fff;background:#111;display:flex;flex-direction:column;gap:2px}.rm-foot b{display:flex;align-items:center;gap:6px;font-size:13px}.rm-foot span{font-size:12px;opacity:.8}
.rm-b .txt a[href*="?reel="]{display:none}
.mus{display:flex;align-items:center;gap:10px;min-width:230px;max-width:290px;cursor:pointer}.mus-pl{width:44px;height:44px;border-radius:50%;flex:none;background:var(--grad,#6D5DF6);color:#fff;font-size:18px;display:grid;place-items:center}.msg.out .mus-pl{background:#fff;color:var(--blue,#3B82F6)}
.mus-b{flex:1;min-width:0;display:flex;flex-direction:column}.mus-b b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mus-b small{opacity:.7;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mus-pr{height:3px;border-radius:2px;background:rgba(127,127,127,.3);margin-top:5px;overflow:hidden}.mus-pr i{display:block;height:100%;width:0;background:currentColor}
.mus-dl{text-decoration:none!important;opacity:.6;font-size:18px;padding:4px}.mus.cur b{color:var(--blue,#3B82F6)}.msg.out .mus.cur b{color:inherit}
.mz-bar{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom) + 132px);z-index:65;width:min(94vw,420px);display:flex;align-items:center;gap:4px;padding:6px 8px;border-radius:18px;background:var(--card,#fff);color:var(--text,#111);box-shadow:0 8px 28px rgba(0,0,0,.25);overflow:hidden;border:1px solid rgba(127,127,127,.18)}
.mz-disc{width:38px;height:38px;border-radius:50%;flex:none;background:conic-gradient(#6D5DF6,#EC4899,#F59E0B,#6D5DF6);color:#fff;display:grid;place-items:center;font-weight:800;cursor:grab;touch-action:none}.mz-bar.on .mz-disc,.mpf-disc.spin{animation:mpspin 3s linear infinite}@keyframes mpspin{to{transform:rotate(360deg)}}
.mz-txt{flex:1;min-width:0;cursor:pointer;padding:0 4px}.mz-txt b,.mz-txt small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mz-txt small{opacity:.65;font-size:12px}.mz-b{background:none;color:inherit;font-size:18px;width:34px;height:34px;border-radius:50%}.mz-x{font-size:14px;opacity:.6}
.mz-line{position:absolute;left:0;bottom:0;height:3px;background:linear-gradient(90deg,#6D5DF6,#EC4899);width:0}
.mpf{display:flex;flex-direction:column;align-items:center;gap:6px;text-align:center}.mpf-disc{width:130px;height:130px;border-radius:50%;background:conic-gradient(#6D5DF6,#EC4899,#F59E0B,#22C55E,#6D5DF6);display:grid;place-items:center;font-size:44px;color:#fff;margin:6px 0 10px;box-shadow:0 10px 30px rgba(109,93,246,.35)}
.mpf-t{font-size:18px}.mpf-a{opacity:.65}.mpf-seek{width:100%;accent-color:#6D5DF6;margin-top:8px}.mpf-tm{width:100%;display:flex;justify-content:space-between;font-size:12px;opacity:.65}
.mpf-ctl{display:flex;gap:10px;align-items:center;margin:6px 0}.mpf-ctl button{width:46px;height:46px;border-radius:50%;background:rgba(127,127,127,.12);color:inherit;font-size:20px}.mpf-ctl .big{width:62px;height:62px;background:var(--grad,#6D5DF6);color:#fff;font-size:26px}.mpf-ctl .on{background:rgba(109,93,246,.25)}
.mpf-qh{width:100%;display:flex;justify-content:space-between;align-items:center;margin-top:6px}.mpf-qh button{background:none;color:var(--blue,#3B82F6);font-weight:600}.mpf-q{width:100%;max-height:30vh;overflow:auto;display:flex;flex-direction:column;gap:2px;text-align:left}
.mpf-q button{display:flex;gap:10px;align-items:center;padding:6px 8px;border-radius:10px;background:none;color:inherit;text-align:left}.mpf-q button.on{background:rgba(109,93,246,.14)}.mpf-q span{width:22px;text-align:center;opacity:.6}.mpf-q div{min-width:0}.mpf-q b,.mpf-q small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mpf-q small{opacity:.6;font-size:12px}
.lb-entry{display:flex;align-items:center;gap:12px;width:100%;padding:14px 16px;margin:4px 0 14px;border-radius:18px;color:#fff;text-align:left;background:linear-gradient(135deg,#0EA5E9,#6D5DF6 55%,#A855F7);box-shadow:0 8px 24px rgba(109,93,246,.3)}.lb-entry span{font-size:34px}.lb-entry div{flex:1}.lb-entry b{display:block;font-size:17px}.lb-entry small{opacity:.9}.lb-entry i{font-style:normal;font-size:28px;opacity:.8}
.lb-body{padding-bottom:30px}.lb-cats{display:grid;grid-template-columns:1fr 1fr;gap:10px}.lb-cat{display:flex;flex-direction:column;align-items:flex-start;gap:4px;padding:14px;border-radius:18px;color:#fff;text-align:left;min-height:108px}.lb-cat span{font-size:30px}.lb-cat b{font-size:15px}.lb-cat small{opacity:.85;font-size:12px}
.c-uz{background:linear-gradient(135deg,#0EA5E9,#22C55E)}.c-ar{background:linear-gradient(135deg,#B45309,#F59E0B)}.c-ru{background:linear-gradient(135deg,#1D4ED8,#EF4444)}.c-en{background:linear-gradient(135deg,#334155,#6366F1)}.c-din{background:linear-gradient(135deg,#065F46,#10B981);grid-column:1/-1}
.lb-rec{display:flex;gap:10px;overflow-x:auto;padding-bottom:6px}.lb-rec button{flex:none;width:96px;background:none;color:inherit;text-align:left}.lb-rec small{display:block;font-size:11px;opacity:.7;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lb-cv{position:relative;aspect-ratio:2/3;border-radius:10px;overflow:hidden;color:#fff;display:flex;flex-direction:column;justify-content:flex-end;padding:8px;box-shadow:0 4px 14px rgba(0,0,0,.18)}.lb-cv img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.lb-cv span{position:absolute;top:8px;left:8px;font-size:22px}.lb-cv b{position:relative;font-size:12px;line-height:1.25;text-shadow:0 1px 3px rgba(0,0,0,.5);display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}.lb-cv img+span,.lb-cv img~b{display:none}
.lb-q{margin:0 0 12px}.lb-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:12px}.lb-bk{background:none;color:inherit;text-align:left;display:flex;flex-direction:column;gap:4px}.lb-bk>b{font-size:13px;line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.lb-bk>small{font-size:11px;opacity:.65;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lb-hd{display:flex;gap:14px;align-items:flex-start}.lb-hd>.lb-cv{width:110px;flex:none}.lb-hd h3{margin:0 0 4px}.lb-hd p{margin:0 0 6px;opacity:.8}.lb-hd .btn-primary{margin-top:10px;width:100%}
.lb-chs{display:flex;flex-direction:column;gap:2px}.lb-chs button{text-align:left;padding:10px 12px;border-radius:10px;background:rgba(127,127,127,.08);color:inherit}.lb-chs button.on{background:rgba(109,93,246,.18);font-weight:700}
.lb-rh h2{flex:1;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.lb-tb{background:rgba(127,127,127,.12);color:inherit;border-radius:10px;padding:6px 9px;font-weight:700;margin-left:4px}
.lb-trs{display:flex;gap:6px;align-items:center;padding:6px 12px;overflow-x:auto;font-size:13px}.lb-trs span{opacity:.7}
.lb-reader{flex:1;overflow:auto;padding:16px 18px 40px;font-size:var(--lfs,18px);line-height:1.65;font-family:Georgia,'Times New Roman',serif}.lb-reader p{margin:0 0 .9em}.lb-reader.th-sepia{background:#F4ECD8;color:#3B2F1E}.lb-reader.th-dark{background:#111418;color:#D6D9DE}
.lb-ay{padding:10px 0;border-bottom:1px solid rgba(127,127,127,.18)}.lb-ar{font-family:'Amiri','Scheherazade New','Noto Naskh Arabic',serif;font-size:1.45em;line-height:2;text-align:right;margin:0 0 .4em}.lb-tr{margin:0;font-family:system-ui,sans-serif;font-size:.92em}.lb-n{color:#10B981;font-size:.8em}.lb-bsm{text-align:center;font-size:1.5em;font-family:'Amiri',serif;color:#10B981}.lb-hn{display:block;color:#10B981;font-family:system-ui;font-size:.8em}
body:has(#mz-bar) .lb-reader,body:has(#mz-bar) .qz-body{padding-bottom:120px}.lb-pn small{white-space:nowrap}.lb-pn{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:20px;font-family:system-ui}.lb-note{margin-top:18px}
</style>`);

/* ==================== v34: pastki menyu 2 qator, telefon raqam (Telegram'siz), kontaktlar, papka sanoqlari, musiqa tanlash, katta fayllar (qurilmadan qurilmaga), kutubxona tarjimasi, admin panel ==================== */
const ADM_PATH = /^\/admin\/?$/.test(location.pathname);
{
  const D = {
    uz: { ph_conf: 'Tasdiqlash', ph_title: 'Telefon raqam', ph_sub: 'Raqamingizni saqlagan do‘stlaringiz sizni Birga’da ko‘radi', ph_add: 'Raqam qo‘shish', ph_save: 'Saqlash', ph_send: 'Kod yuborish', ph_code: 'SMS kod', ph_ok2: 'Raqam saqlandi', ph_unver: 'tasdiqlanmagan', ph_unver_h: 'SMS xizmati ulanmaguncha raqam tasdiqlanmagan holda saqlanadi. Kontaktlaringiz sizni Birga’da ko‘radi.', ph_change: 'O‘zgartirish', ph_del: 'Raqamni o‘chirish', ph_sync: 'Kontaktlarni moslash',
      mz_pick: 'Musiqa yuborish', mz_search: 'Musiqa qidirish', mz_dev: 'Qurilmadagi musiqa', mz_shared: 'Chatlardagi musiqa', mz_files: 'Fayllardan tanlash', mz_files_h: 'Telefon xotirasidagi MP3 va audio fayllar', mz_send: 'Yuborish ({n})', mz_none: 'Musiqa topilmadi', mz_perm: 'Musiqalarni ko‘rish uchun ruxsat bering', mz_app: 'Qurilmadagi barcha musiqani ro‘yxat qilib ko‘rish uchun Birga ilovasining yangi versiyasini o‘rnating',
      p2_title: 'Katta fayl', p2_dl: 'Qabul qilish', p2_wait: 'Ulanmoqda…', p2_off: 'Yuboruvchi hozir onlayn emas. U Birga’ni ochganda qayta urinib ko‘ring', p2_gone: 'Fayl yuboruvchining qurilmasida topilmadi', p2_done: 'Qabul qilindi ✓', p2_saved: 'Saqlandi: Yuklanmalar', p2_note: 'Serverga yuklanmaydi — to‘g‘ridan-to‘g‘ri qurilmadan qurilmaga. Yuboruvchi onlayn bo‘lishi kerak.', p2_repick: 'Faylni qayta tanlash', p2_mine: 'Siz yubordingiz · qabul qiluvchi yuklab olguncha Birga ochiq tursin', p2_err: 'Uzatish uzildi', p2_play: 'Ko‘rish',
      lb_trn: 'Tarjima: {l}', lb_orig: 'Asl nusxa', lb_trw: 'Tarjima qilinmoqda… (birinchi marta 1 daqiqagacha)', lb_add: 'Kitob qo‘shish', lb_add_h: 'Faqat sizda huquqi bo‘lgan yoki muallif ruxsat bergan kitoblarni qo‘shing (TXT, PDF, EPUB).', lb_t: 'Kitob nomi', lb_a: 'Muallif', lb_open: 'Ochish',
      ad_title: 'Boshqaruv paneli', ad_over: 'Umumiy', ad_users: 'Foydalanuvchilar', ad_risk: 'Shubhali', ad_rate: 'Reyting', ad_reels: 'Reels', ad_lib: 'Kutubxona', ad_rep: 'Shikoyatlar' },
    ru: { ph_conf: 'Подтвердить', ph_title: 'Номер телефона', ph_sub: 'Друзья, сохранившие ваш номер, увидят вас в Birga', ph_add: 'Добавить номер', ph_save: 'Сохранить', ph_send: 'Отправить код', ph_code: 'Код из SMS', ph_ok2: 'Номер сохранён', ph_unver: 'не подтверждён', ph_unver_h: 'Пока SMS-сервис не подключён, номер сохраняется без подтверждения. Ваши контакты увидят вас в Birga.', ph_change: 'Изменить', ph_del: 'Удалить номер', ph_sync: 'Найти контакты',
      mz_pick: 'Отправить музыку', mz_search: 'Поиск музыки', mz_dev: 'Музыка на устройстве', mz_shared: 'Музыка из чатов', mz_files: 'Выбрать из файлов', mz_files_h: 'MP3 и аудиофайлы в памяти телефона', mz_send: 'Отправить ({n})', mz_none: 'Музыка не найдена', mz_perm: 'Разрешите доступ к музыке', mz_app: 'Чтобы видеть всю музыку устройства списком, установите новую версию приложения Birga',
      p2_title: 'Большой файл', p2_dl: 'Получить', p2_wait: 'Соединение…', p2_off: 'Отправитель сейчас не в сети. Попробуйте, когда он откроет Birga', p2_gone: 'Файл не найден на устройстве отправителя', p2_done: 'Получено ✓', p2_saved: 'Сохранено: Загрузки', p2_note: 'Не загружается на сервер — напрямую с устройства на устройство. Отправитель должен быть в сети.', p2_repick: 'Выбрать файл снова', p2_mine: 'Вы отправили · держите Birga открытым, пока получатель не скачает', p2_err: 'Передача прервалась', p2_play: 'Смотреть',
      lb_trn: 'Перевод: {l}', lb_orig: 'Оригинал', lb_trw: 'Переводим… (в первый раз до 1 минуты)', lb_add: 'Добавить книгу', lb_add_h: 'Добавляйте только книги, на которые у вас есть права или разрешение автора (TXT, PDF, EPUB).', lb_t: 'Название', lb_a: 'Автор', lb_open: 'Открыть',
      ad_title: 'Панель управления', ad_over: 'Обзор', ad_users: 'Пользователи', ad_risk: 'Подозрительные', ad_rate: 'Рейтинг', ad_reels: 'Reels', ad_lib: 'Библиотека', ad_rep: 'Жалобы' },
    en: { ph_conf: 'Confirm', ph_title: 'Phone number', ph_sub: 'Friends who saved your number will see you on Birga', ph_add: 'Add number', ph_save: 'Save', ph_send: 'Send code', ph_code: 'SMS code', ph_ok2: 'Number saved', ph_unver: 'unverified', ph_unver_h: 'Until an SMS service is connected, the number is saved unverified. Your contacts will see you on Birga.', ph_change: 'Change', ph_del: 'Remove number', ph_sync: 'Find contacts',
      mz_pick: 'Send music', mz_search: 'Search music', mz_dev: 'Music on device', mz_shared: 'Music from chats', mz_files: 'Choose from files', mz_files_h: 'MP3 and audio files on your phone', mz_send: 'Send ({n})', mz_none: 'No music found', mz_perm: 'Allow access to music', mz_app: 'Install the new Birga app version to list all music on the device',
      p2_title: 'Large file', p2_dl: 'Receive', p2_wait: 'Connecting…', p2_off: 'The sender is offline. Try again when they open Birga', p2_gone: 'The file is no longer on the sender’s device', p2_done: 'Received ✓', p2_saved: 'Saved to Downloads', p2_note: 'Not uploaded to the server — device to device. The sender must be online.', p2_repick: 'Pick the file again', p2_mine: 'Sent by you · keep Birga open until it is downloaded', p2_err: 'Transfer interrupted', p2_play: 'Watch',
      lb_trn: 'Translation: {l}', lb_orig: 'Original', lb_trw: 'Translating… (first time up to a minute)', lb_add: 'Add book', lb_add_h: 'Only add books you own the rights to or have the author’s permission for (TXT, PDF, EPUB).', lb_t: 'Title', lb_a: 'Author', lb_open: 'Open',
      ad_title: 'Control panel', ad_over: 'Overview', ad_users: 'Users', ad_risk: 'Suspicious', ad_rate: 'Ranking', ad_reels: 'Reels', ad_lib: 'Library', ad_rep: 'Reports' },
  };
  Object.assign(I18N.uz, D.uz); Object.assign(I18N.ru, D.ru); Object.assign(I18N.en, D.en);
}
const LANGN = { uz: 'O‘zbekcha', ru: 'Русский', en: 'English', ar: 'العربية', tr: 'Türkçe', kk: 'Қазақша', ky: 'Кыргызча', tg: 'Тоҷикӣ' };

/* ---------- 1) Kontaktlar: profil nomi + oxirgi faollik aniq ko'rinadi ---------- */
personHTML = function (u) {
  const seen = u.online ? `<small class="on">● ${esc(t('online'))}</small>` : `<small>${esc(lastSeen(u))}</small>`;
  const cn = u.contactName && u.contactName !== u.name ? `<span class="pc-cn">${esc(u.contactName)}</span>` : '';
  return `<div class="person" data-uid="${u.id}">${avatar(u)}<div style="min-width:0;flex:1"><b>${esc(u.name || '')}</b>${cn}${seen}${u.username ? `<small class="pc-un">@${esc(u.username)}</small>` : ''}</div></div>`;
};

/* ---------- 2) Chat papkalarida o'qilmaganlar soni (Telegram kabi) ---------- */
{
  const baseRCL34 = renderChatList;
  renderChatList = function (...a) {
    const r = baseRCL34.apply(this, a);
    try {
      const all = [...S.chats.values()].filter((c) => !c.archived && c.unread && c.id !== S.current);
      const put = (el, n, muted) => { if (!el) return; el.querySelector('.chip-n')?.remove(); if (n) el.insertAdjacentHTML('beforeend', `<span class="chip-n${muted ? ' mu' : ''}">${n > 99 ? '99+' : n}</span>`); };
      put($('#filters [data-f="all"]'), all.length, all.every((c) => c.muted)); const uc = $('#unread-count'); if (uc) uc.textContent = ''; put($('#filters [data-f="unread"]'), all.length, all.every((c) => c.muted));
      if (typeof Folders !== 'undefined') $$('#filters [data-fld]').forEach((b) => { const f = Folders.list.find((x) => x.id === b.dataset.fld); const l = f ? all.filter((c) => Folders.has(f, c)) : []; put(b, l.length, l.every((c) => c.muted)); });
    } catch {}
    return r;
  };
  setTimeout(() => { try { renderChatList(); } catch {} }, 1500);
}

/* ---------- 3) Telefon raqam — Telegram'siz (SMS xizmati ulangan bo'lsa kod bilan) ---------- */
PhoneLink.paint = function () { const a = $('#ph-t'), v = $('#ph-v'); if (!a) return; a.textContent = t('ph_title'); const n = S.me?.tel || S.me?.phone; v.textContent = n ? fmtPhone(n) + (S.me?.tel && !S.me?.tel_ok && !S.me?.phone ? ' · ' + t('ph_unver') : '') : t('ph_sub'); };
PhoneLink.open = function () {
  const cur = S.me?.tel || S.me?.phone || '';
  modal(`<h3>📞 ${esc(t('ph_title'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted tiny">${esc(t('ph_sub'))}</p>
    <input class="field" id="ph-in" type="tel" inputmode="tel" autocomplete="tel" placeholder="+998 90 123 45 67" value="${esc(cur || '+998')}"><div id="ph-code-w" class="hidden"><input class="field" id="ph-code" inputmode="numeric" maxlength="6" placeholder="${esc(t('ph_code'))}"></div>
    <p class="err" id="ph-err"></p><button class="btn-primary" id="ph-go">${esc(t('ph_save'))}</button>${S.me?.tel ? `<button class="link-btn danger" id="ph-del" style="margin-top:8px">${esc(t('ph_del'))}</button>` : ''}`);
  let step = 'num';
  $('#ph-go').onclick = async () => {
    const err = $('#ph-err'); err.textContent = '';
    try {
      if (step === 'num') {
        const r = await api('/api/phone/start', { body: { phone: $('#ph-in').value } });
        if (r.sms) { step = 'code'; $('#ph-code-w').classList.remove('hidden'); $('#ph-go').textContent = t('ph_conf'); if (r.devCode) $('#ph-code').value = r.devCode; $('#ph-code').focus(); return; }
        S.me = { ...S.me, tel: r.tel, tel_ok: false }; closeModal(); toast(`✅ ${t('ph_ok2')} — ${t('ph_unver')}`, 3500); afterSet(); return;
      }
      const r = await api('/api/phone/confirm', { body: { code: $('#ph-code').value } }); S.me = { ...S.me, tel: r.tel, tel_ok: true }; closeModal(); toast('✅ ' + t('ph_ok2'), 3000); afterSet();
    } catch (e) { err.textContent = e.message; }
  };
  $('#ph-del')?.addEventListener('click', async () => { await api('/api/phone/unlink', { body: {} }).catch(() => {}); S.me = { ...S.me, tel: null, tel_ok: false }; closeModal(); afterSet(); });
  const afterSet = () => { PhoneLink.paint(); if (PP.user?.id === S.me.id && PP.el) renderProfile(PP.el, S.me, PP.opts); try { if (PhoneCt.can()) PhoneCt.sync(false); } catch {} };
};
{
  const baseRP34 = renderProfile;
  renderProfile = async function (el, user, opts = {}) {
    const r = await baseRP34(el, user, opts);
    if (opts.self && el.querySelector('.pp-card') && !el.querySelector('.pp-phone')) {
      const n = S.me?.phone || S.me?.tel;
      el.querySelector('.pp-card').insertAdjacentHTML('afterbegin', `<button class="info-row pp-phone" type="button"><small>📞 ${esc(t('phone') || t('ph_title'))}</small>${n ? esc(fmtPhone(n)) + (S.me?.tel && !S.me?.tel_ok && !S.me?.phone ? ` <span class="ph-unv">${esc(t('ph_unver'))}</span>` : '') : `<span class="ph-add">＋ ${esc(t('ph_add'))}</span>`}</button>`);
      el.querySelector('.pp-phone').onclick = () => PhoneLink.open();
    }
    return r;
  };
}

/* ---------- 4) Musiqa tanlash — Telegram kabi ro'yxat (qurilmadagi + chatlardagi), qidiruv ---------- */
const MusicPick = {
  sel: new Map(), dev: [], shared: [],
  async open(chatId) {
    this.chatId = chatId || S.current; this.sel.clear();
    modal(`<h3>🎵 ${esc(t('mz_pick'))} <button class="icon-btn" data-close>${icon('close')}</button></h3>
      <input class="field mzp-q" type="search" placeholder="🔍 ${esc(t('mz_search'))}">
      <button class="mzp-files" type="button"><span>📁</span><div><b>${esc(t('mz_files'))}</b><small>${esc(t('mz_files_h'))}</small></div></button>
      <div class="mzp-list"><p class="empty-note">…</p></div><button class="btn-primary mzp-send hidden" type="button"></button>`);
    const card = $('#modal-card');
    card.querySelector('.mzp-files').onclick = () => { const inp = Object.assign(document.createElement('input'), { type: 'file', multiple: true }); inp.onchange = () => { const fs = [...inp.files]; if (!fs.length) return; closeModal(); fs.forEach((f) => sendMedia(f, 'file', { chatId: this.chatId, meta: { name: f.name } })); }; inp.click(); };
    card.querySelector('.mzp-q').oninput = () => this.draw();
    card.querySelector('.mzp-send').onclick = () => this.send();
    card.querySelector('.mzp-list').onclick = (e) => {
      const pl = e.target.closest('[data-mzplay]'); const row = e.target.closest('[data-mzk]'); if (!row) return; const it = this.find(row.dataset.mzk); if (!it) return;
      if (pl) { if (MP.cur()?.id === it.key) return MP.toggle(); return MP.play([{ id: it.key, src: it.src, t: it.t, a: it.a }], 0); }
      if (this.sel.has(it.key)) this.sel.delete(it.key); else this.sel.set(it.key, it); row.classList.toggle('on', this.sel.has(it.key)); this.btn();
    };
    this.shared = []; const seen = new Set();
    for (const [, list] of S.msgs) for (const m of list || []) if (isMusic(m) && m.file && !seen.has(m.file)) { seen.add(m.file); const tg = m.meta?.music?.t ? m.meta.music : musTags(m.meta?.name); this.shared.push({ key: 's' + m.id, src: mediaSrc(m) || m.file, t: tg.t || m.meta?.name || 'Audio', a: tg.a || '', size: m.size || 0, msg: m }); }
    this.dev = []; this.devState = 'none';
    if (window.BirgaNative?.listAudio) {
      try {
        if (window.BirgaNative.audioState?.() === 'ask') { this.devState = 'ask'; window.BirgaNative.requestAudio?.(); window.birgaAudioPerm = () => this.open(this.chatId); }
        else { this.dev = JSON.parse(window.BirgaNative.listAudio(0, 2000) || '[]').map((x) => ({ key: 'd' + x.id, src: location.origin + '/__nat/media/audio/' + x.id, t: x.title || (x.name || '').replace(/\.[^.]+$/, ''), a: x.artist && x.artist !== '<unknown>' ? x.artist : '', dur: x.dur, size: x.size, name: x.name, mime: x.mime })); this.devState = 'ok'; }
      } catch {}
    }
    this.draw();
  },
  find(k) { return this.dev.find((x) => x.key === k) || this.shared.find((x) => x.key === k); },
  btn() { const b = $('#modal-card .mzp-send'); if (!b) return; b.classList.toggle('hidden', !this.sel.size); b.textContent = t('mz_send', { n: this.sel.size }); },
  draw() {
    const box = $('#modal-card .mzp-list'); if (!box) return; const q = ($('#modal-card .mzp-q')?.value || '').trim().toLowerCase();
    const f = (l) => l.filter((x) => !q || (x.t + ' ' + x.a).toLowerCase().includes(q));
    const row = (x) => `<div class="mzp-row${this.sel.has(x.key) ? ' on' : ''}" data-mzk="${esc(x.key)}"><button class="mzp-pl" data-mzplay type="button">▶</button><div class="mzp-b"><b>${esc(x.t)}</b><small>${esc(x.a || t('mp_unknown'))}${x.dur ? ' · ' + fmtDur(x.dur / 1000) : x.size ? ' · ' + fmtSize(x.size) : ''}</small></div><i class="mzp-ck">✓</i></div>`;
    const dev = f(this.dev), sh = f(this.shared);
    box.innerHTML = (this.devState === 'ok' ? `<h4>📱 ${esc(t('mz_dev'))} · ${dev.length}</h4>${dev.map(row).join('') || `<p class="empty-note">${esc(t('mz_none'))}</p>`}` : this.devState === 'ask' ? `<p class="muted tiny">${esc(t('mz_perm'))}</p>` : (IS_NATIVE ? `<p class="muted tiny">${esc(t('mz_app'))}</p>` : ''))
      + (sh.length ? `<h4>💬 ${esc(t('mz_shared'))} · ${sh.length}</h4>${sh.map(row).join('')}` : '') + (!dev.length && !sh.length && this.devState !== 'ok' ? `<p class="empty-note">${esc(t('mz_none'))}</p>` : '');
  },
  async send() {
    const items = [...this.sel.values()]; const chatId = this.chatId; closeModal();
    for (const it of items) {
      if (it.msg) { try { await emitSend({ chatId, type: 'file', file: it.msg.file, size: it.msg.size, mime: it.msg.mime, text: '', meta: { name: it.msg.meta?.name, music: it.msg.meta?.music || musTags(it.msg.meta?.name) } }); } catch { try { const b = await (await fetch(it.src)).blob(); sendMedia(new File([b], it.msg.meta?.name || 'audio.mp3', { type: b.type || 'audio/mpeg' }), 'file', { chatId, meta: { name: it.msg.meta?.name } }); } catch (e) { toast(e.message); } } continue; }
      try { const b = await (await fetch(it.src)).blob(); const name = it.name || `${it.a ? it.a + ' - ' : ''}${it.t}.mp3`; sendMedia(new File([b], name, { type: it.mime || b.type || 'audio/mpeg' }), 'file', { chatId, meta: { name, music: { t: it.t, a: it.a } } }); } catch (e) { toast(e.message); }
    }
  },
};
{
  // biriktirish menyusidagi "Musiqa" endi ro'yxatni ochadi
  const baseAtt34 = $('#btn-attach').onclick;
  $('#btn-attach').onclick = (e) => {
    baseAtt34(e); const b = $('#modal-card [data-at33="mus"]'); if (!b) return;
    const nb = b.cloneNode(true); b.replaceWith(nb); nb.addEventListener('click', (ev) => { ev.stopPropagation(); MusicPick.open(S.current); });
  };
}

/* ---------- 5) Katta fayllar (video, hujjat, ilova — GB'gacha): serverga yuklanmaydi, qurilmadan qurilmaga (WebRTC) ---------- */
const P2P = {
  files: new Map(), runs: new Map(), CH: 64 * 1024,
  limit: () => Math.min((S.config?.maxUploadMb || 50) * 0.9, 38) * 1048576, // 38 MB dan katta fayllar serverga emas, to'g'ridan-to'g'ri
  sig(to, sid, t, d) { S.socket?.emit('p2p:sig', { to, sid, t, d }); },
  async offer(file, chatId, replyTo) {
    const sid = Array.from(crypto.getRandomValues(new Uint8Array(10)), (b) => b.toString(36).padStart(2, '0')).join('').slice(0, 16);
    this.files.set(sid, file); this.keep(sid, file);
    try { await emitSend({ chatId, type: 'text', text: `📦 ${file.name || 'file'} · ${fmtSize(file.size)}`, replyTo, meta: { p2p: { id: sid, name: file.name || 'file', size: file.size, mime: file.type || '' } } }); } catch (e) { toast(e.message); }
  },
  keep(sid, file) { try { const r = indexedDB.open('birga-p2p', 1); r.onupgradeneeded = () => r.result.createObjectStore('f'); r.onsuccess = () => { try { r.result.transaction('f', 'readwrite').objectStore('f').put(file, sid); } catch {} }; } catch {} },
  restore(sid) { return new Promise((res) => { try { const r = indexedDB.open('birga-p2p', 1); r.onupgradeneeded = () => r.result.createObjectStore('f'); r.onsuccess = () => { try { const q = r.result.transaction('f').objectStore('f').get(sid); q.onsuccess = () => res(q.result || null); q.onerror = () => res(null); } catch { res(null); } }; r.onerror = () => res(null); } catch { res(null); } }); },
  async ice() { try { return (await api('/api/ice')).iceServers; } catch { return [{ urls: 'stun:stun.l.google.com:19302' }]; } },
  ui(sid, st, p) { const el = $(`.p2p[data-p2="${sid}"]`); if (!el) return; const s = el.querySelector('.p2p-st'); if (s) s.textContent = st; const b = el.querySelector('.p2p-bar i'); if (b && p != null) b.style.width = (p * 100).toFixed(1) + '%'; el.classList.toggle('busy', p != null && p < 1); },
  // qabul qiluvchi
  async get(m) {
    const meta = m.meta.p2p; const sid = meta.id; if (this.runs.has(sid)) return;
    const run = { sid, from: m.sender_id, meta, got: 0, t0: Date.now(), role: 'rx' }; this.runs.set(sid, run); this.ui(sid, t('p2_wait'), 0);
    run.sink = await this.sink(meta); if (!run.sink) { this.runs.delete(sid); return; }
    this.sig(run.from, sid, 'req'); run.tm = setTimeout(() => { if (!run.pc) this.fail(sid, t('p2_off')); }, 25000);
  },
  async sink(meta) {
    const N = window.BirgaNative;
    if (N?.saveBegin) { const id = N.saveBegin(meta.name, meta.mime || 'application/octet-stream'); if (id) return { kind: 'nat', write: async (u8) => { let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); N.saveChunk(id, btoa(s)); }, close: async () => N.saveEnd(id, false), abort: () => { try { N.saveEnd(id, true); } catch {} } }; }
    if (window.showSaveFilePicker && !isTouch()) { try { const h = await showSaveFilePicker({ suggestedName: meta.name }); const w = await h.createWritable(); return { kind: 'fs', write: (u8) => w.write(u8), close: () => w.close(), abort: () => w.abort?.() }; } catch (e) { if (e.name === 'AbortError') return null; } }
    const ctl = navigator.serviceWorker?.controller;
    if (ctl && meta.size > 200 * 1048576) {
      const ch = new MessageChannel(); const id = meta.id + Date.now().toString(36);
      const ready = new Promise((r) => { ch.port1.onmessage = (e) => { if (e.data?.t === 'ready') r(true); }; setTimeout(() => r(false), 3000); });
      ctl.postMessage({ t: 'p2p-dl', id, name: meta.name, size: meta.size, mime: meta.mime }, [ch.port2]);
      if (await ready) { const f = Object.assign(document.createElement('iframe'), { hidden: true, src: '/__p2pdl/' + id }); document.body.appendChild(f); setTimeout(() => f.remove(), 120e3);
        return { kind: 'sw', write: async (u8) => { const b = u8.slice().buffer; ch.port1.postMessage(b, [b]); }, close: async () => ch.port1.postMessage('end'), abort: () => ch.port1.postMessage('abort') }; }
    }
    const parts = []; return { kind: 'mem', write: async (u8) => parts.push(u8.slice()), close: async () => { const b = new Blob(parts, { type: meta.mime || 'application/octet-stream' }); parts.length = 0; return b; }, abort: () => (parts.length = 0) };
  },
  fail(sid, msg) { const r = this.runs.get(sid); if (!r) return; clearTimeout(r.tm); try { r.pc?.close(); } catch {} if (r.role === 'rx') try { r.sink?.abort(); } catch {} this.runs.delete(sid); this.ui(sid, msg, null); if (r.role === 'rx') toast(msg, 4000); },
  async pc(run) {
    const pc = new RTCPeerConnection({ iceServers: await this.ice() }); run.pc = pc;
    pc.onicecandidate = (e) => { if (e.candidate) this.sig(run.peer, run.sid, 'ice', e.candidate.toJSON()); };
    pc.onconnectionstatechange = () => { if (['failed', 'closed'].includes(pc.connectionState) && this.runs.get(run.sid) === run && !run.done) this.fail(run.sid, t('p2_err')); };
    return pc;
  },
  async onSig(d) {
    const sid = d.sid; let run = this.runs.get(sid);
    if (d.t === 'req') { // men yuboruvchiman
      let file = this.files.get(sid) || (await this.restore(sid)); if (!file) return this.sig(d.from, sid, 'gone');
      this.files.set(sid, file); try { this.runs.get(sid)?.pc?.close(); } catch {}
      run = { sid, peer: d.from, file, role: 'tx', sent: 0 }; this.runs.set(sid, run);
      const pc = await this.pc(run); const dc = pc.createDataChannel('f', { ordered: true }); dc.binaryType = 'arraybuffer'; dc.bufferedAmountLowThreshold = 1 << 20;
      dc.onopen = () => this.push(run, dc);
      await pc.setLocalDescription(await pc.createOffer()); this.sig(d.from, sid, 'offer', pc.localDescription.toJSON()); return;
    }
    if (!run) return;
    if (d.t === 'offer' && run.role === 'rx') {
      clearTimeout(run.tm); run.peer = d.from; const pc = await this.pc(run);
      pc.ondatachannel = (e) => { const dc = e.channel; dc.binaryType = 'arraybuffer'; dc.onmessage = (ev) => this.recv(run, ev.data); };
      await pc.setRemoteDescription(d.d); await pc.setLocalDescription(await pc.createAnswer()); this.sig(d.from, sid, 'ans', pc.localDescription.toJSON()); (run.iq || []).forEach((c) => pc.addIceCandidate(c).catch(() => {})); return;
    }
    if (d.t === 'ans' && run.pc) { await run.pc.setRemoteDescription(d.d); (run.iq || []).forEach((c) => run.pc.addIceCandidate(c).catch(() => {})); return; }
    if (d.t === 'ice') { if (run.pc?.remoteDescription) run.pc.addIceCandidate(d.d).catch(() => {}); else (run.iq ||= []).push(d.d); return; }
    if (d.t === 'off') return this.fail(sid, t('p2_off'));
    if (d.t === 'gone') return this.fail(sid, t('p2_gone'));
  },
  async push(run, dc) {
    const f = run.file; dc.send(JSON.stringify({ h: 1, size: f.size, name: f.name, mime: f.type }));
    let off = 0; const wait = () => new Promise((r) => { if (dc.bufferedAmount < 4 << 20) return r(); dc.onbufferedamountlow = () => { dc.onbufferedamountlow = null; r(); }; });
    try {
      while (off < f.size) { if (dc.readyState !== 'open') throw new Error('closed'); await wait(); const buf = await f.slice(off, off + this.CH).arrayBuffer(); dc.send(buf); off += buf.byteLength; if ((off / this.CH) % 32 === 0) this.ui(run.sid, `⬆ ${Math.round((off / f.size) * 100)}%`, off / f.size); }
      dc.send(JSON.stringify({ end: 1 })); run.done = true; this.ui(run.sid, t('p2_mine'), 1); setTimeout(() => { try { run.pc.close(); } catch {} this.runs.delete(run.sid); }, 15000);
    } catch { if (!run.done) this.ui(run.sid, t('p2_err'), null); }
  },
  async recv(run, data) {
    if (typeof data === 'string') { const j = JSON.parse(data); if (j.end) { run.done = true; const out = await run.sink.close(); this.runs.delete(run.sid); try { run.pc.close(); } catch {} this.finish(run, out); } return; }
    run.q = (run.q || Promise.resolve()).then(() => run.sink.write(new Uint8Array(data))); run.got += data.byteLength;
    const now2 = Date.now(); if (!run.lu || now2 - run.lu > 300) { run.lu = now2; const sp = run.got / Math.max(1, (now2 - run.t0) / 1000); this.ui(run.sid, `⬇ ${Math.round((run.got / run.meta.size) * 100)}% · ${fmtSize(sp)}/s`, run.got / run.meta.size); }
  },
  async finish(run, out) {
    await run.q; this.ui(run.sid, run.sink.kind === 'mem' ? t('p2_done') : t('p2_saved'), 1);
    if (out instanceof Blob) { const u = URL.createObjectURL(out); P2P.blobs.set(run.sid, u); const a = document.createElement('a'); a.href = u; a.download = run.meta.name; document.body.appendChild(a); a.click(); a.remove(); renderMessages(); }
  },
  blobs: new Map(),
  html(m) {
    const p = m.meta.p2p; const mine = m.sender_id === S.me.id; const vid = /^video\//.test(p.mime); const b = this.blobs.get(p.id);
    return `<div class="p2p" data-p2="${esc(p.id)}"><div class="p2p-top"><span class="p2p-ic">${vid ? '🎬' : /^audio\//.test(p.mime) ? '🎵' : /android|apk/.test(p.mime + p.name) ? '📱' : '📦'}</span><div class="p2p-b"><b>${esc(p.name)}</b><small>${fmtSize(p.size)} · ${esc(t('p2_title'))}</small></div>
      ${mine ? `<button class="p2p-btn ghost" data-p2re="${esc(p.id)}" type="button" title="${esc(t('p2_repick'))}">↻</button>` : b ? (vid ? `<button class="p2p-btn" data-p2play="${esc(p.id)}" type="button">▶ ${esc(t('p2_play'))}</button>` : '') : `<button class="p2p-btn" data-p2get="${m.id}" type="button">⬇ ${esc(t('p2_dl'))}</button>`}</div>
      <div class="p2p-bar"><i></i></div><small class="p2p-st">${esc(mine ? t('p2_mine') : b ? t('p2_done') : t('p2_note'))}</small></div>`;
  },
};
{
  const baseSM34 = sendMedia;
  sendMedia = function (blob, type, extra = {}) {
    if (blob && blob.size > P2P.limit() && ['video', 'file', 'image'].includes(type)) return P2P.offer(blob instanceof File ? blob : new File([blob], extra.meta?.name || 'video.mp4', { type: blob.type }), extra.chatId || S.current, extra.replyTo);
    return baseSM34(blob, type, extra);
  };
  const baseMI34 = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI34(m, c, tail, gap); if (m.deleted || m.type !== 'text' || !m.meta?.p2p) return h;
    return h.replace(/<span class="txt"[^>]*>[\s\S]*?<\/span>(?=<span class="meta)|<div class="txt"[^>]*>[\s\S]*?<\/div>(?=<span class="meta)/, P2P.html(m));
  };
  $('#messages').addEventListener('click', async (e) => {
    const g = e.target.closest('[data-p2get]'), pl = e.target.closest('[data-p2play]'), re = e.target.closest('[data-p2re]'); if (!g && !pl && !re) return; e.stopImmediatePropagation(); e.preventDefault();
    if (g) { const m = (S.msgs.get(S.current) || []).find((x) => x.id === +g.dataset.p2get); if (m) P2P.get(m); }
    if (pl) openViewer('video', P2P.blobs.get(pl.dataset.p2play));
    if (re) { const inp = Object.assign(document.createElement('input'), { type: 'file' }); inp.onchange = () => { const f = inp.files[0]; if (f) { P2P.files.set(re.dataset.p2re, f); P2P.keep(re.dataset.p2re, f); toast('✓'); } }; inp.click(); }
  }, true);
  const baseCS34 = connectSocket;
  connectSocket = async function (...a) { const r = await baseCS34(...a); const s = S.socket; if (s && !s._p2p) { s._p2p = true; s.on('p2p:sig', (d) => P2P.onSig(d).catch(() => {})); } return r; };
  // preview: chat ro'yxatida
  const basePV34 = preview; preview = function (m) { if (m && !m.deleted && m.meta?.p2p) return `<span class="tag">📦 ${esc(t('p2_title'))}</span> ${esc(m.meta.p2p.name)}`; return basePV34(m); };
}

/* ---------- 6) Kutubxona: ilova tilida o'qish (tarjima) + "Asl nusxa"; admin kitob qo'shadi ---------- */
{
  const baseRead = Lib.read.bind(Lib);
  Lib.read = async function (id, ch, y = 0) {
    if (!this.b || this.b.id !== id) { try { this.b = await api('/api/lib/book?id=' + encodeURIComponent(id)); } catch (er) { return toast(er.message); } }
    const b = this.b; if (b.file) return window.open(b.file, '_blank');
    const meta = Object.values(this.lists).flat().find((x) => x.id === id) || {};
    const lang = b.lang || meta.lang || ''; const tl = lsGet('birga_lib_tl', {});
    const can = lang && lang !== LANG && id !== 'q' && !id.startsWith('h:');
    window.__libTo = can && tl[id] !== 'orig' ? LANG : null;
    await baseRead(id, ch, y); window.__libTo = null;
    const head = $('#quiz-ov .lb-rh'); if (!can || !head || $('#quiz-ov .lb-tlbar')) return;
    const on = tl[id] !== 'orig';
    head.insertAdjacentHTML('afterend', `<div class="lb-trs lb-tlbar"><span>🌐</span><button class="chip${on ? ' on' : ''}" data-ltl="tr">${esc(t('lb_trn', { l: LANGN[LANG] || LANG }))}</button><button class="chip${on ? '' : ' on'}" data-ltl="orig">${esc(t('lb_orig'))} · ${esc(LANGN[lang] || lang)}</button></div>`);
  };
  // /api/lib/read so'roviga ?to= qo'shiladi
  const baseApi34 = api;
  api = function (url, opts) { if (typeof url === 'string' && url.startsWith('/api/lib/read?') && window.__libTo) { url += '&to=' + encodeURIComponent(window.__libTo); const rd = $('#quiz-ov .lb-reader'); if (rd) rd.innerHTML = `<p class="qz-loading">🌐 ${esc(t('lb_trw'))}</p>`; } return baseApi34(url, opts).then((r) => { if (r && r.trErr) toast(r.trErr, 3500); return r; }); };
  document.addEventListener('click', (ev) => {
    const b = ev.target.closest('#quiz-ov [data-ltl], #quiz-ov [data-lbadd], #quiz-ov [data-lbopen]'); if (!b) return; ev.stopPropagation(); ev.preventDefault();
    if (b.dataset.ltl) { const tl = lsGet('birga_lib_tl', {}); tl[Lib.b.id] = b.dataset.ltl === 'orig' ? 'orig' : 'tr'; lsSet('birga_lib_tl', tl); Lib.read(Lib.b.id, Lib.ch, 0); }
    if (b.dataset.lbadd != null) LibAdmin.add(Lib.curCat);
    if (b.dataset.lbopen) window.open(b.dataset.lbopen, '_blank');
  }, true);
  const baseCat = Lib.cat.bind(Lib);
  Lib.cat = async function (k) { await baseCat(k); if (S.me?.isAdmin && !$('#quiz-ov [data-lbadd]')) $('#quiz-ov .lb-q')?.insertAdjacentHTML('afterend', `<button class="btn-ghost lb-addb" data-lbadd type="button">＋ ${esc(t('lb_add'))}</button>`); };
  const baseBook = Lib.book.bind(Lib);
  Lib.book = async function (id) { await baseBook(id); if (this.b?.file) { const p = $('#quiz-ov .lb-hd .btn-primary'); if (p) { p.removeAttribute('data-lch'); p.dataset.lbopen = this.b.file; p.textContent = '📄 ' + t('lb_open'); } } };
}
const LibAdmin = {
  add(cat) {
    modal(`<h3>📚 ${esc(t('lb_add'))} <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted tiny">${esc(t('lb_add_h'))}</p>
      <input class="field" id="lba-t" placeholder="${esc(t('lb_t'))}" maxlength="200"><input class="field" id="lba-a" placeholder="${esc(t('lb_a'))}" maxlength="120">
      <select class="field" id="lba-c">${Lib.CATS.map(([k]) => `<option value="${k}"${k === cat ? ' selected' : ''}>${esc(t('lb_' + k))}</option>`).join('')}</select>
      <input class="field" id="lba-f" type="file" accept=".txt,.pdf,.epub,text/plain,application/pdf,application/epub+zip"><p class="err" id="lba-e"></p><button class="btn-primary" id="lba-go">${esc(t('ph_save'))}</button>`);
    $('#lba-go').onclick = async () => {
      const f = $('#lba-f').files[0]; if (!f || !$('#lba-t').value.trim()) return ($('#lba-e').textContent = t('lb_t') + ' + 📄');
      const fd = new FormData(); fd.append('file', f); fd.append('title', $('#lba-t').value.trim()); fd.append('author', $('#lba-a').value.trim()); fd.append('cat', $('#lba-c').value);
      $('#lba-go').disabled = true; try { await api('/api/admin/lib/upload', { body: fd }); closeModal(); toast('✓'); delete Lib.lists[$('#lba-c').value]; Lib.cat($('#lba-c').value); } catch (e) { $('#lba-e').textContent = e.message; $('#lba-go').disabled = false; }
    };
  },
};

/* ---------- 7) Reels: admin tugmasi faqat YouTube Shorts qo'shadi (AI o'zi video yasamaydi) ---------- */
setInterval(() => { const b = $('#reels-ai'); if (!b || b._v34) return; b._v34 = true; b.textContent = '📺'; b.title = 'YouTube Shorts'; b.onclick = async () => { toast('📺 …', 1500); try { const r = await api('/api/admin/yt-reel', { body: {} }); if (r?.result) { toast('📺 YouTube Shorts qo‘shildi', 3000); Reels.load(true); } else toast(r?.err || '—', 4000); } catch (e) { toast(e.message); } }; }, 2000);

/* ---------- 8) Admin boshqaruv paneli: birga.onrender.com/admin ---------- */
const AdminDash = {
  tab: 'over', sort: 'new', q: '',
  el() { let e = $('#ad-ov'); if (!e) { document.body.insertAdjacentHTML('beforeend', '<div class="ad-ov hidden" id="ad-ov"></div>'); e = $('#ad-ov'); e.addEventListener('click', (ev) => this.click(ev)); } return e; },
  open(tab) { if (!S.me?.isAdmin) return toast('403'); const e = this.el(); if (tab) this.tab = tab; if (e.classList.contains('hidden')) { e.classList.remove('hidden'); pushOverlay('admdash'); } this.render(); },
  close(fromBack) { const e = $('#ad-ov'); if (!e || e.classList.contains('hidden')) return; e.classList.add('hidden'); if (!fromBack) popOverlay('admdash'); if (ADM_PATH) history.replaceState(history.state, '', '/'); },
  T: [['over', 'ad_over', '📊'], ['users', 'ad_users', '👥'], ['risk', 'ad_risk', '⚠️'], ['rate', 'ad_rate', '🏆'], ['reels', 'ad_reels', '🎬'], ['rep', 'ad_rep', '🚩'], ['lib', 'ad_lib', '📚']],
  shell(body) { return `<header class="ad-hd"><button class="icon-btn" data-ad="close">${icon('back')}</button><h2>🛡 ${esc(t('ad_title'))}</h2><button class="icon-btn" data-ad="ref">${icon('refresh')}</button></header><nav class="ad-tabs">${this.T.map(([k, n, ic]) => `<button class="${k === this.tab ? 'on' : ''}" data-adt="${k}">${ic} ${esc(t(n))}</button>`).join('')}</nav><div class="ad-body">${body}</div>`; },
  when: (ts) => (ts ? `${fmtDay(+ts)} ${fmtTime(+ts)}` : '—'),
  uRow(u) { const rk = u.risk?.score || 0; const reg = u.reg ? [u.reg.city, u.reg.country].filter(Boolean).join(', ') : ''; const dev = u.reg ? [u.reg.model || u.reg.os, u.reg.app].filter(Boolean).join(' · ') : ''; const c = u.c || {};
    return `<div class="ad-u" data-adu="${u.id}">${avatar({ ...u, online: u.online })}<div class="ad-ub"><b>${esc(u.name)}${u.admin ? ' 🛡' : ''}${u.banned ? ' ⛔' : ''}</b><small>${u.username ? '@' + esc(u.username) + ' · ' : ''}${esc(u.email || fmtPhone(u.phone || u.tel || '') || '')}</small>
      <small>📝 ${esc(this.when(u.created_at))}${reg ? ' · 📍 ' + esc(reg) : ''}${dev ? ' · 📱 ' + esc(dev) : ''}</small><small>${u.online ? '🟢 onlayn' : '⏱ ' + esc(this.when(u.last_seen))} · 💬 ${c.msgs || 0} · 🖼 ${(c.image || 0) + (c.video || 0)} · 🎤 ${(c.voice || 0) + (c.round || 0)} · 📞 ${c.calls || 0} (${c.callMin || 0} daq) · 🎬 ${u.reels || 0}</small>
      ${u.risk?.flags?.length ? `<small class="ad-flags">⚠️ ${esc(u.risk.flags.join(' · '))}</small>` : ''}</div><span class="ad-risk r${rk >= 60 ? 3 : rk >= 30 ? 2 : rk ? 1 : 0}">${rk}</span></div>`; },
  bars(days, k, col) { const mx = Math.max(1, ...days.map((d) => d[k])); return `<div class="ad-bars">${days.map((d) => `<i style="height:${Math.max(2, (d[k] / mx) * 100)}%;background:${col}" title="${d.d}: ${d[k]}"></i>`).join('')}</div>`; },
  async render() {
    const e = this.el(); e.innerHTML = this.shell('<p class="qz-loading">…</p>'); const body = () => e.querySelector('.ad-body'); const tab = this.tab;
    try {
      if (tab === 'over' || tab === 'rate') {
        const d = await api('/api/admin/dash'); if (this.tab !== tab) return; const s = d.st;
        if (tab === 'over') body().innerHTML = `<div class="ad-cards">${[['👥', 'Foydalanuvchilar', s.users], ['🟢', 'Hozir onlayn', s.online], ['🆕', 'Bugun yangi', s.newToday], ['📈', '7 kunda yangi', s.new7], ['🔥', 'Faol (24 soat)', s.active24], ['📅', 'Faol (7 kun)', s.active7], ['💬', 'Xabarlar (bugun)', s.msgsToday], ['🖼', 'Media (bugun)', s.mediaToday], ['📞', 'Qo‘ng‘iroqlar (bugun)', `${s.callsToday} · ${s.callMinToday} daq`], ['👨‍👩‍👧', 'Guruhlar / kanallar', `${s.groups} / ${s.channels}`], ['🎬', 'Reels', s.reels], ['🚩', 'Ochiq shikoyatlar', s.reportsOpen], ['⛔', 'Bloklangan', s.banned]].map(([i, n, v]) => `<div class="ad-card"><span>${i}</span><b>${esc(String(v))}</b><small>${esc(n)}</small></div>`).join('')}</div>
          <h3>Ro‘yxatdan o‘tish (30 kun)</h3>${this.bars(d.days, 'u', '#3B82F6')}<h3>Xabarlar (30 kun)</h3>${this.bars(d.days, 'm', '#10B981')}
          <div class="ad-two"><div><h3>📍 Qayerdan ro‘yxatdan o‘tgan</h3>${d.geo.map((x) => `<div class="ad-kv"><span>${esc(x.k)}</span><b>${x.n}</b></div>`).join('')}</div><div><h3>📱 Qurilmalar</h3>${d.dev.map((x) => `<div class="ad-kv"><span>${esc(x.k)}</span><b>${x.n}</b></div>`).join('')}</div></div>
          <p class="muted tiny">🔒 Maxfiylik: shaxsiy xabarlar matni, shaxsiy rasm/video va qo‘ng‘iroq mazmuni ko‘rsatilmaydi — faqat statistika, ochiq kontent (Reels) va shikoyat qilingan xabarlar.</p>`;
        else body().innerHTML = `<h3>🔥 Eng faol (7 kun)</h3>${d.activeTop.map((x, i) => `<div class="ad-kv" data-adu="${x.user.id}"><span>${i + 1}. ${esc(x.user.name || '')}</span><b>💬 ${x.msgs} · 📞 ${x.calls}</b></div>`).join('') || '—'}
          <h3>🎬 Eng ko‘p ko‘rilgan Reels</h3>${d.reelTop.map((x, i) => `<div class="ad-kv"><span>${i + 1}. ${esc(x.user?.name || '')} — ${esc(x.caption || x.kind)}</span><b>👁 ${x.views} · ❤ ${x.likes}</b></div>`).join('') || '—'}`;
      } else if (tab === 'users' || tab === 'risk') {
        const r = await api(`/api/admin/people?sort=${tab === 'risk' ? 'risk' : this.sort}&q=${encodeURIComponent(this.q)}`); if (this.tab !== tab) return;
        const list = tab === 'risk' ? r.users.filter((u) => u.risk.score > 0) : r.users;
        body().innerHTML = (tab === 'users' ? `<div class="ad-tools"><input class="field" id="ad-q" type="search" placeholder="🔍 ism, @username, email, telefon" value="${esc(this.q)}"><select class="field" id="ad-sort">${[['new', 'Yangilari'], ['seen', 'Oxirgi faol'], ['active', 'Eng ko‘p yozgan'], ['media', 'Ko‘p media'], ['calls', 'Ko‘p qo‘ng‘iroq'], ['risk', 'Shubhali']].map(([k, n]) => `<option value="${k}"${k === this.sort ? ' selected' : ''}>${n}</option>`).join('')}</select></div><p class="muted tiny">Jami: ${r.total} · faollik — so‘nggi 30 kun</p>` : `<p class="muted tiny">Shubhali belgilar: ko‘p shikoyat, ko‘p bloklangan, yangi akkaunt ko‘p odamga yozishi, juda ko‘p xabar, ko‘p qurilma/davlat.</p>`)
          + (list.map((u) => this.uRow(u)).join('') || '<p class="empty-note">—</p>');
        const q = $('#ad-q'); if (q) { let tm; q.oninput = () => { clearTimeout(tm); tm = setTimeout(() => { this.q = q.value.trim(); this.render(); }, 400); }; $('#ad-sort').onchange = (ev) => { this.sort = ev.target.value; this.render(); }; }
      } else if (tab === 'reels') {
        const [r, yc] = await Promise.all([api('/api/admin/reels'), api('/api/admin/yt/channels').catch(() => ({ channels: [] }))]); if (this.tab !== tab) return;
        body().innerHTML = `<div class="ad-box"><b>📺 YouTube Shorts</b><small>${r.yt.key ? 'API kalit bor' : 'Kalitsiz (kanallar RSS lentasi)'} · oxirgi: ${esc(this.when(r.yt.last))}${r.yt.err ? ' · ⚠️ ' + esc(r.yt.err) : ''}</small>
            <div class="ad-tools"><input class="field" id="ad-yt" placeholder="youtube.com/@kanal yoki kanal havolasi"><button class="btn-primary" data-ad="ytadd">＋</button></div>
            <div class="ad-chs">${yc.channels.map((c) => `<span class="ad-ch${c.err ? ' bad' : ''}" title="${esc(c.err || '')}">${esc(c.name || c.q || c.h || c.id)}${c.n != null ? ` · ${c.n}` : ''}<button data-ytdel="${esc(c.id || c.q || c.h)}">✕</button></span>`).join('')}</div>
            <div class="ad-tools"><button class="btn-ghost" data-ad="ytnow">📺 Hozir Shorts qo‘shish</button><button class="btn-ghost danger" data-ad="aidel">🗑 AI yasagan videolarni o‘chirish</button></div><small class="muted">Instagram: avtomatik olish rasmiy ruxsat (API) talab qiladi — Instagram reels havolasini “Reels → ＋ → Instagram/YouTube havola” orqali qo‘shing.</small></div>
          ${r.items.map((it) => `<div class="ad-u"><div class="ad-rth">${reelThumb(it)}</div><div class="ad-ub"><b>${esc(it.user?.name || '')}${it.ai ? ' · Birga AI' : ''} · ${esc(it.kind)}</b><small>${esc((it.caption || '').slice(0, 120))}</small><small>👁 ${it.views} · ❤ ${it.likes} · 💬 ${it.comments} · ${esc(this.when(it.created_at))}</small></div><button class="btn-ghost danger" data-rdel="${it.id}">🗑</button></div>`).join('')}`;
      } else if (tab === 'rep') {
        const l = await api('/api/admin/reports'); if (this.tab !== tab) return;
        body().innerHTML = l.map((r) => `<div class="ad-u"><div class="ad-ub"><b>🚩 ${esc(r.reason || '')} → ${esc(r.user?.name || '')}</b><small>${esc(r.reporter?.name || '')} · ${esc(this.when(r.created_at))}</small>${r.snapshot?.text ? `<small>“${esc(String(r.snapshot.text).slice(0, 200))}”</small>` : ''}</div><div class="ad-acts"><button class="btn-ghost" data-rep="${r.id}" data-ra="delete_msg">🗑</button><button class="btn-ghost" data-rep="${r.id}" data-ra="ban">⛔</button><button class="btn-ghost" data-rep="${r.id}" data-ra="dismiss">✓</button></div></div>`).join('') || '<p class="empty-note">—</p>';
      } else if (tab === 'lib') {
        const s = await api('/api/admin/lib/status'); if (this.tab !== tab) return;
        body().innerHTML = `<div class="ad-box"><b>📚 Manbalar holati</b>${Object.entries(s.src).map(([k, v]) => `<div class="ad-kv"><span>${v.ok ? '✅' : '❌'} ${esc(k)}</span><b>${esc(String(v.info))}</b></div>`).join('') || '—'}<div class="ad-tools"><button class="btn-ghost" data-ad="librf">🔄 Ro‘yxatlarni yangilash</button><button class="btn-primary" data-ad="libadd">＋ ${esc(t('lb_add'))}</button></div></div>`;
      }
    } catch (er) { body().innerHTML = `<p class="empty-note">${esc(er.message)}</p>`; }
  },
  pcode() {
    modal(`<h3>🔐 Alohida nazorat paneli <button class="icon-btn" data-close>${icon('close')}</button></h3><p class="muted tiny">Panel manzili: <b>${esc(location.origin)}/panel</b> — u yerga faqat siz tanlagan kod bilan kiriladi (kamida 8 belgi). Kodni hech kimga bermang.</p>
      <input class="field" id="pc1" type="password" autocomplete="new-password" placeholder="Yangi panel kodi"><input class="field" id="pc2" type="password" autocomplete="new-password" placeholder="Kodni takrorlang"><p class="err" id="pce"></p>
      <button class="btn-primary" id="pcs">Kodni saqlash</button><a class="btn-ghost" href="/panel" target="_blank" rel="noopener" style="display:block;text-align:center;margin-top:8px;text-decoration:none">Panelni ochish ↗</a>`);
    $('#pcs').onclick = async () => { if ($('#pc1').value !== $('#pc2').value) return ($('#pce').textContent = 'Kodlar bir xil emas'); try { await api('/api/panel/code', { body: { code: $('#pc1').value } }); closeModal(); toast('✅ Panel kodi saqlandi', 3000); } catch (e) { $('#pce').textContent = e.message; } };
  },
  async person(id) {
    let d; try { d = await api('/api/admin/person/' + id); } catch (e) { return toast(e.message); }
    const u = d.user; const a = d.all || {}, m = d.m30 || {};
    modal(`<h3>${esc(u.name || '')} <button class="icon-btn" data-close>${icon('close')}</button></h3><div class="ad-pd">${avatar(u)}<div><small>${u.username ? '@' + esc(u.username) : ''} · ID ${u.id}</small><small>${esc(u.email || '')} ${esc(fmtPhone(u.phone || u.tel || ''))}</small><small>📝 ${esc(this.when(u.created_at))}${d.reg ? ` · 📍 ${esc([d.reg.city, d.reg.country].filter(Boolean).join(', '))} · 📱 ${esc([d.reg.model, d.reg.os, d.reg.app].filter(Boolean).join(' · '))}` : ''}</small></div></div>
      <div class="ad-cards sm">${[['💬', 'Xabar', a.msgs, m.msgs], ['🖼', 'Rasm', a.image, m.image], ['🎬', 'Video', a.video, m.video], ['🎤', 'Ovozli', (a.voice || 0) + (a.round || 0), (m.voice || 0) + (m.round || 0)], ['📎', 'Fayl', a.file, m.file], ['📞', 'Qo‘ng‘iroq', `${a.calls || 0} · ${a.callMin || 0} daq`, m.calls]].map(([i, n, v, v30]) => `<div class="ad-card"><span>${i}</span><b>${esc(String(v || 0))}</b><small>${n} · 30 kun: ${v30 || 0}</small></div>`).join('')}<div class="ad-card"><span>👨‍👩‍👧</span><b>${d.groups}</b><small>guruh</small></div></div>
      <h4>📱 Qurilmalar va kirishlar</h4>${d.sessions.map((s) => `<div class="ad-kv"><span>${esc([s.model || s.os, s.app].filter(Boolean).join(' · ') || '—')} · ${esc([s.city, s.country].filter(Boolean).join(', '))}${s.revoked ? ' (chiqqan)' : ''}</span><b>${esc(this.when(s.last))}</b></div>`).join('') || '—'}
      ${d.reports.length ? `<h4>🚩 Shikoyatlar</h4>${d.reports.map((r) => `<div class="ad-kv"><span>${esc(r.reason || '')}</span><b>${esc(r.status)}</b></div>`).join('')}` : ''}
      ${d.reels.length ? `<h4>🎬 Reels (${d.reels.length})</h4><div class="pp-rgrid">${d.reels.map((it) => `<div class="cell">${reelThumb(it)}<span class="rg-v">👁 ${it.views}</span><button class="ad-rx" data-rdel="${it.id}">🗑</button></div>`).join('')}</div>` : ''}
      ${u.admin ? '' : `<button class="btn-ghost danger" data-uban="${u.id}" data-on="${u.banned ? 0 : 1}" style="margin-top:10px">${u.banned ? '✅ Blokdan chiqarish' : '⛔ Bloklash'}</button>`}`);
  },
  async click(ev) {
    const b = ev.target.closest('[data-adt],[data-ad],[data-adu],[data-rdel],[data-ytdel],[data-rep],[data-uban]'); if (!b) return; const d = b.dataset;
    try {
      if (d.adt) { this.tab = d.adt; return this.render(); }
      if (d.ad === 'close') return this.close(); if (d.ad === 'ref') return this.render();
      if (d.adu) return this.person(+d.adu);
      if (d.rdel) { if (!confirm('O‘chirilsinmi?')) return; await api(`/api/admin/reels/${d.rdel}/delete`, { body: {} }); toast('🗑'); closeModal(); return this.render(); }
      if (d.ytdel) { await api('/api/admin/yt/channels/remove', { body: { id: d.ytdel } }); return this.render(); }
      if (d.ad === 'ytadd') { const r = await api('/api/admin/yt/channels', { body: { url: $('#ad-yt').value } }); toast(`✓ ${r.channel.name || r.channel.id} · ${r.channel.n} Shorts`, 3000); return this.render(); }
      if (d.ad === 'ytnow') { toast('📺 …'); const r = await api('/api/admin/yt-reel', { body: {} }); toast(r.result ? '✓ Shorts qo‘shildi' : r.err || '—', 4000); return this.render(); }
      if (d.ad === 'aidel') { if (!confirm('Birga AI yasagan barcha videolar o‘chirilsinmi? (YouTube/Instagram qoladi)')) return; const r = await api('/api/admin/reels/delete-ai-videos', { body: {} }); toast('🗑 ' + r.deleted); return this.render(); }
      if (d.rep) { await api('/api/admin/reports/' + d.rep, { body: { action: d.ra } }); return this.render(); }
      if (d.ad === 'librf') { await api('/api/admin/lib/refresh', { body: {} }); Lib.lists = {}; toast('✓'); return; }
      if (d.ad === 'libadd') return LibAdmin.add('uz');
      if (d.ad === 'pcode') return this.pcode();
    } catch (e) { toast(e.message); }
  },
};
document.addEventListener('click', (ev) => { const b = ev.target.closest('#modal-card [data-rdel], #modal-card [data-uban]'); if (!b) return; ev.stopPropagation(); if (b.dataset.rdel) return AdminDash.click(ev); (async () => { try { await api(`/api/admin/users/${b.dataset.uban}/ban`, { body: { on: b.dataset.on === '1' } }); closeModal(); toast('✓'); AdminDash.render(); } catch (e) { toast(e.message); } })(); }, true);
OV_CLOSE.admdash = () => AdminDash.close(true);
// Egasining e'loni — ilova tepasida banner (bir marta yopiladi)
const Announce = {
  show(a) { if (!a?.text) { $('#ann-bar')?.remove(); return; } let seen = ''; try { seen = localStorage.getItem('birga_ann') || ''; } catch {} if (seen === a.id) return; $('#ann-bar')?.remove();
    document.body.insertAdjacentHTML('beforeend', `<div class="ann-bar" id="ann-bar"><span>📣</span><div>${linkify(a.text)}</div><button type="button" aria-label="close">✕</button></div>`);
    $('#ann-bar button').onclick = () => { try { localStorage.setItem('birga_ann', a.id); } catch {} $('#ann-bar')?.remove(); }; },
};
setTimeout(() => api('/api/announce').then((r) => Announce.show(r.ann)).catch(() => {}), 2500);
{ const baseCS35 = connectSocket; connectSocket = async function (...a) { const r = await baseCS35(...a); const s = S.socket; if (s && !s._ann) { s._ann = true; s.on('birga:announce', (x) => Announce.show(x)); } return r; }; }
document.head.insertAdjacentHTML('beforeend', '<style>.ann-bar{position:fixed;left:50%;transform:translateX(-50%);top:calc(env(safe-area-inset-top) + 8px);z-index:80;width:min(94vw,560px);display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border-radius:14px;background:linear-gradient(90deg,#2563EB,#7C3AED);color:#fff;box-shadow:0 10px 30px rgba(0,0,0,.3);font-size:14px}.ann-bar div{flex:1;white-space:pre-wrap}.ann-bar a{color:#fff;text-decoration:underline}.ann-bar button{background:rgba(255,255,255,.2);color:#fff;border-radius:50%;width:26px;height:26px;flex:none}</style>');
document.addEventListener('click', (e) => {
  if (e.target.closest('[data-pa="edit"]')) setTimeout(() => { const box = $('#pp-edit'); if (!box || box.classList.contains('hidden') || box.querySelector('#pf-g')) return; const g = S.me?.gender || '';
    box.querySelector('#pf-bio')?.insertAdjacentHTML('afterend', `<select class="field" id="pf-g"><option value=""${!g ? ' selected' : ''}>${esc({ uz: 'Jins (ixtiyoriy)', ru: 'Пол (необязательно)', en: 'Gender (optional)' }[LANG] || 'Gender')}</option><option value="m"${g === 'm' ? ' selected' : ''}>${esc({ uz: 'Erkak', ru: 'Мужской', en: 'Male' }[LANG] || 'Male')}</option><option value="f"${g === 'f' ? ' selected' : ''}>${esc({ uz: 'Ayol', ru: 'Женский', en: 'Female' }[LANG] || 'Female')}</option></select>`); }, 0);
  if (e.target.closest('#pf-save')) { const g = $('#pf-g')?.value; if (g != null && g !== (S.me?.gender || '')) api('/api/profile/gender', { body: { g } }).then(() => { S.me = { ...S.me, gender: g }; }).catch(() => {}); }
}, true);
document.addEventListener('error', (e) => { const el = e.target; if (el?.tagName === 'IMG' && el.closest?.('.lb-cv, .ad-rth, .pp-rgrid, .rm-media')) el.remove(); }, true); // CSP: inline onerror ishlamaydi
Admin.open = () => AdminDash.open();
if (ADM_PATH) { const go = (k = 0) => { if (!S.me) return k < 200 && setTimeout(() => go(k + 1), 600); if (S.me.isAdmin) AdminDash.open(); else toast('🛡 403'); }; setTimeout(go, 800); }

document.head.insertAdjacentHTML('beforeend', `<style>
.bottom-nav{display:grid!important;grid-template-columns:repeat(5,minmax(0,1fr));gap:2px 2px;overflow:visible!important;mask-image:none!important;-webkit-mask-image:none!important;padding:4px 4px calc(4px + env(safe-area-inset-bottom))!important}
.bottom-nav button{min-width:0!important;max-width:none!important;padding:4px 0 3px!important;font-size:10.5px!important;gap:1px!important}.bottom-nav .nb{height:24px!important;width:40px!important}.bottom-nav .nb svg{width:22px!important;height:22px!important}.bottom-nav .nb .av{width:23px;height:23px}
.chip-n{display:inline-grid;place-items:center;min-width:19px;height:19px;padding:0 5px;margin-left:6px;border-radius:10px;background:var(--blue,#3B82F6);color:#fff;font-size:11.5px;font-weight:800;line-height:1}.chip-n.mu{background:#94A3B8}.chip.on .chip-n{background:#fff;color:var(--blue,#3B82F6)}
.person .pc-cn{display:block;font-size:12px;color:var(--muted);margin-top:-1px}.person small.on{color:#22C55E;font-weight:700}.person .pc-un{display:block;opacity:.7}
.pp-phone{width:100%;text-align:left;background:none;color:inherit;cursor:pointer;display:block}.pp-phone .ph-add{color:var(--blue,#3B82F6);font-weight:700}.ph-unv{font-size:11px;background:#F59E0B22;color:#B45309;padding:1px 6px;border-radius:8px;margin-left:6px}
.mzp-files{display:flex;align-items:center;gap:12px;width:100%;padding:10px 12px;margin:8px 0;border-radius:14px;background:rgba(59,130,246,.1);color:inherit;text-align:left}.mzp-files span{font-size:26px}.mzp-files small{display:block;opacity:.7}
.mzp-list{max-height:52vh;overflow:auto}.mzp-list h4{margin:10px 2px 4px;font-size:13px;opacity:.7}.mzp-row{display:flex;align-items:center;gap:10px;padding:6px 4px;border-radius:12px;cursor:pointer}.mzp-row.on{background:rgba(59,130,246,.12)}
.mzp-pl{width:42px;height:42px;border-radius:50%;flex:none;background:var(--grad,#3B82F6);color:#fff;font-size:15px}.mzp-b{flex:1;min-width:0}.mzp-b b,.mzp-b small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mzp-b small{opacity:.65;font-size:12px}
.mzp-ck{width:24px;height:24px;border-radius:50%;border:2px solid #CBD5E1;display:grid;place-items:center;font-style:normal;color:transparent;font-size:13px;flex:none}.mzp-row.on .mzp-ck{background:var(--blue,#3B82F6);border-color:var(--blue,#3B82F6);color:#fff}.mzp-send{margin-top:8px;width:100%}
.p2p{min-width:240px;max-width:300px}.p2p-top{display:flex;align-items:center;gap:10px}.p2p-ic{font-size:30px}.p2p-b{flex:1;min-width:0}.p2p-b b,.p2p-b small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.p2p-b small{opacity:.7;font-size:12px}
.p2p-btn{padding:7px 12px;border-radius:12px;background:var(--grad,#3B82F6);color:#fff;font-weight:700;font-size:13px;white-space:nowrap}.p2p-btn.ghost{background:rgba(127,127,127,.18);color:inherit}.msg.out .p2p-btn{background:#fff;color:var(--blue,#3B82F6)}
.p2p-bar{height:4px;border-radius:2px;background:rgba(127,127,127,.25);margin:8px 0 4px;overflow:hidden}.p2p-bar i{display:block;height:100%;width:0;background:#22C55E;transition:width .3s}.p2p-st{display:block;font-size:11.5px;opacity:.75}
.lb-addb{margin:0 0 12px;width:100%}
.ad-ov{position:fixed;inset:0;z-index:62;background:var(--bg);color:var(--text);display:flex;flex-direction:column}.ad-ov.hidden{display:none}.ad-hd{display:flex;align-items:center;gap:8px;padding:calc(env(safe-area-inset-top) + 8px) 10px 8px;border-bottom:1px solid var(--line)}.ad-hd h2{flex:1;margin:0;font-size:18px}
.ad-tabs{display:flex;gap:6px;overflow-x:auto;padding:8px 10px;border-bottom:1px solid var(--line)}.ad-tabs button{white-space:nowrap;padding:7px 12px;border-radius:14px;background:rgba(127,127,127,.1);color:inherit;font-weight:700;font-size:13px}.ad-tabs button.on{background:var(--blue,#3B82F6);color:#fff}
.ad-body{flex:1;overflow:auto;padding:12px 12px 60px;max-width:1100px;width:100%;margin:0 auto;box-sizing:border-box}.ad-body h3{margin:18px 0 8px;font-size:15px}
.ad-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}.ad-cards.sm{grid-template-columns:repeat(auto-fill,minmax(110px,1fr));margin:10px 0}.ad-card{background:var(--panel,#fff);border:1px solid var(--line);border-radius:14px;padding:10px;display:flex;flex-direction:column;gap:2px}.ad-card span{font-size:20px}.ad-card b{font-size:20px}.ad-card small{opacity:.7;font-size:12px}
.ad-bars{display:flex;align-items:flex-end;gap:2px;height:90px;padding:6px;border:1px solid var(--line);border-radius:12px;background:var(--panel,#fff)}.ad-bars i{flex:1;border-radius:3px 3px 0 0;min-width:3px}
.ad-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}.ad-kv{display:flex;justify-content:space-between;gap:10px;padding:6px 8px;border-bottom:1px solid var(--line);font-size:13.5px;cursor:default}.ad-kv[data-adu]{cursor:pointer}.ad-kv span{min-width:0;overflow:hidden;text-overflow:ellipsis}
.ad-tools{display:flex;gap:8px;margin:8px 0;flex-wrap:wrap}.ad-tools .field{flex:1;min-width:160px;margin:0}.ad-u{display:flex;align-items:flex-start;gap:10px;padding:10px 6px;border-bottom:1px solid var(--line);cursor:pointer}.ad-ub{flex:1;min-width:0}.ad-ub b{display:block}.ad-ub small{display:block;opacity:.75;font-size:12px;line-height:1.45}.ad-flags{color:#DC2626;opacity:1!important;font-weight:600}
.ad-risk{min-width:34px;height:26px;border-radius:13px;display:grid;place-items:center;font-weight:800;font-size:12px;background:#E2E8F0;color:#334155}.ad-risk.r1{background:#FEF3C7;color:#92400E}.ad-risk.r2{background:#FED7AA;color:#9A3412}.ad-risk.r3{background:#FECACA;color:#991B1B}
.ad-box{background:var(--panel,#fff);border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:12px}.ad-box>small{display:block;opacity:.75;margin-top:2px}.ad-chs{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.ad-ch{background:rgba(127,127,127,.12);border-radius:12px;padding:4px 4px 4px 10px;font-size:12.5px}.ad-ch.bad{background:#FEE2E2}.ad-ch button{margin-left:4px;background:none;color:inherit;opacity:.6}
.ad-rth{width:54px;height:90px;border-radius:8px;overflow:hidden;background:#111;flex:none}.ad-rth video,.ad-rth img,.ad-rth .rt-ig{width:100%;height:100%;object-fit:cover}.ad-acts{display:flex;gap:4px}.btn-ghost.danger{color:#DC2626}
.ad-pd{display:flex;gap:12px;align-items:center}.ad-pd small{display:block;opacity:.75;font-size:12px}.ad-rx{position:absolute;top:4px;right:4px;background:rgba(0,0,0,.55);color:#fff;border-radius:8px;padding:2px 6px}
</style>`);

/* ==================== v40: pastki menyu (markazda Profil), Saqlangan xabarlar, musiqa pleyer (tepada ixcham + yangi to'liq pleyer), katta fayllar (bo'lib yuklash) ==================== */
const MZI = {
  play: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M8 5.2v13.6a1 1 0 0 0 1.5.86l11-6.8a1 1 0 0 0 0-1.72l-11-6.8A1 1 0 0 0 8 5.2Z"/></svg>',
  pause: '<svg viewBox="0 0 24 24"><rect x="6" y="4.5" width="4" height="15" rx="1.4" fill="currentColor"/><rect x="14" y="4.5" width="4" height="15" rx="1.4" fill="currentColor"/></svg>',
  prev: '<svg viewBox="0 0 24 24"><rect x="4.5" y="5" width="2.6" height="14" rx="1.1" fill="currentColor"/><path fill="currentColor" d="M19.5 6.1v11.8a1 1 0 0 1-1.55.83L9.3 12.83a1 1 0 0 1 0-1.66l8.65-5.9a1 1 0 0 1 1.55.83Z"/></svg>',
  next: '<svg viewBox="0 0 24 24"><rect x="16.9" y="5" width="2.6" height="14" rx="1.1" fill="currentColor"/><path fill="currentColor" d="M4.5 6.1v11.8a1 1 0 0 0 1.55.83l8.65-5.9a1 1 0 0 0 0-1.66l-8.65-5.9A1 1 0 0 0 4.5 6.1Z"/></svg>',
  rep: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M17 2.5 20 5.5l-3 3M4 11V9.5a4 4 0 0 1 4-4h12M7 21.5 4 18.5l3-3M20 13v1.5a4 4 0 0 1-4 4H4"/></svg>',
  rep1: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M17 2.5 20 5.5l-3 3M4 11V9.5a4 4 0 0 1 4-4h12M7 21.5 4 18.5l3-3M20 13v1.5a4 4 0 0 1-4 4H4"/><text x="12" y="14.6" font-size="7.5" font-weight="800" text-anchor="middle" fill="currentColor" font-family="system-ui">1</text></svg>',
  shuf: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/></svg>',
  more: '<svg viewBox="0 0 24 24"><circle cx="12" cy="5" r="2" fill="currentColor"/><circle cx="12" cy="12" r="2" fill="currentColor"/><circle cx="12" cy="19" r="2" fill="currentColor"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" d="M6 6l12 12M18 6 6 18"/></svg>',
  note: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M9 17.5V6.6a1 1 0 0 1 .76-.97l9-2.2A1 1 0 0 1 20 4.4v10.6a3 3 0 1 1-2-2.83V7.3l-7 1.7v8.5a3 3 0 1 1-2-2.83Z"/></svg>',
};
{
  const D = { uz: { sv_title: 'Saqlangan xabarlar', sv_sub: 'Eslatmalar, fayllar va havolalarni shu yerda saqlang', mz_shuf: 'Aralash ijro', mz_add: 'Qurilmadan qo‘shish', mz_send: 'Chatga yuborish', bg_watch: 'Ko‘rish', bg_save: 'Saqlash', bg_load: 'Yuklanmoqda {p}%', bg_done: 'Saqlandi ✓', bg_err: 'Yuklab bo‘lmadi' },
    ru: { sv_title: 'Избранное', sv_sub: 'Сохраняйте заметки, файлы и ссылки здесь', mz_shuf: 'Перемешать', mz_add: 'Добавить с устройства', mz_send: 'Отправить в чат', bg_watch: 'Смотреть', bg_save: 'Сохранить', bg_load: 'Загрузка {p}%', bg_done: 'Сохранено ✓', bg_err: 'Не удалось загрузить' },
    en: { sv_title: 'Saved Messages', sv_sub: 'Keep notes, files and links here', mz_shuf: 'Shuffle', mz_add: 'Add from device', mz_send: 'Send to chat', bg_watch: 'Watch', bg_save: 'Save', bg_load: 'Loading {p}%', bg_done: 'Saved ✓', bg_err: 'Could not download' } };
  Object.assign(I18N.uz, D.uz); Object.assign(I18N.ru, D.ru); Object.assign(I18N.en, D.en);
}

/* ---------- 1) Saqlangan xabarlar — Birga yordamchi ostida ---------- */
{
  const baseRCL40 = renderChatList;
  renderChatList = function (...a) {
    const r = baseRCL40.apply(this, a);
    try {
      const box = $('#chat-list'); if (!box || S.archView || FILTER !== 'all' || (typeof Folders !== 'undefined' && Folders.cur)) { box?.querySelector('.saved-row')?.remove(); return r; }
      const ai = box.querySelector('.ai-row'); const self = [...S.chats.values()].find((c) => c.self);
      let li = self ? box.querySelector(`.chat-item[data-id="${self.id}"]`) : null;
      if (!li) { box.querySelector('.saved-row')?.remove(); box.insertAdjacentHTML('afterbegin', `<li class="chat-item saved-row" data-saved="1"><div class="av sv-av"><svg viewBox="0 0 24 24"><path fill="currentColor" d="M6 3h12a1 1 0 0 1 1 1v16.3a.7.7 0 0 1-1.1.57L12 17l-5.9 3.87A.7.7 0 0 1 5 20.3V4a1 1 0 0 1 1-1Z"/></svg></div><div class="ci-body"><div class="ci-row"><span class="ci-name">${esc(t('sv_title'))}</span></div><div class="ci-row"><span class="ci-sub">${esc(t('sv_sub'))}</span></div></div></li>`); li = box.querySelector('.saved-row'); }
      else { li.classList.add('saved-row'); const avEl = li.querySelector('.av'); if (avEl && !avEl.classList.contains('sv-av')) { avEl.className = 'av sv-av'; avEl.innerHTML = '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M6 3h12a1 1 0 0 1 1 1v16.3a.7.7 0 0 1-1.1.57L12 17l-5.9 3.87A.7.7 0 0 1 5 20.3V4a1 1 0 0 1 1-1Z"/></svg>'; } const nm = li.querySelector('.ci-name'); if (nm) nm.textContent = t('sv_title'); }
      if (ai) ai.after(li); else box.prepend(li);
    } catch {}
    return r;
  };
  $('#chat-list').addEventListener('click', (e) => { const li = e.target.closest('[data-saved]'); if (!li) return; e.stopImmediatePropagation(); startChatWith(S.me.id); }, true);
  setTimeout(() => { try { renderChatList(); } catch {} }, 1800);
}

/* ---------- 2) Musiqa: tepada ixcham satr (Telegram kabi) + yangi to'liq pleyer ---------- */
{
  const ART = (it) => { const g = GRADS[[...String(it?.t || 'a')].reduce((s, c) => s + c.charCodeAt(0), 0) % GRADS.length]; return `<span class="mz-art" style="background:linear-gradient(135deg,${g[0]},${g[1]})">${esc((it?.a || it?.t || '♪').trim().charAt(0).toUpperCase())}</span>`; };
  MP.bar = function () {
    if ($('#mz-bar')) return this.place();
    document.body.insertAdjacentHTML('beforeend', `<div class="mz-top" id="mz-bar"><button class="mz-tg" data-mp="tog" type="button" aria-label="play">${MZI.play}</button><div class="mz-tt" data-mp="full"><b></b><span></span></div><button class="mz-x" data-mp="close" type="button" aria-label="close">${MZI.x}</button><i class="mz-line"></i></div>`);
    $('#mz-bar').addEventListener('click', (e) => { const k = e.target.closest('[data-mp]')?.dataset.mp; if (k === 'tog') this.toggle(); if (k === 'close') this.stop(); if (k === 'full') this.full(); });
    this.place(); if (!this._pl) this._pl = setInterval(() => this.place(), 500); window.addEventListener('resize', () => this.place());
  };
  // satr ko'rinib turgan sarlavha ostiga joylashadi (chat ichida — chat sarlavhasi ostida)
  MP.place = function () {
    const bar = $('#mz-bar'); if (!bar) { clearInterval(this._pl); this._pl = null; return; }
    const cands = [$('#chat-head'), ...$$('.sidebar .pane:not(.hidden) .pane-head')].filter((h) => h && !h.classList.contains('hidden') && h.offsetParent);
    let hd = null; for (const h of cands) { const r = h.getBoundingClientRect(); if (r.width < 50 || r.bottom <= 0 || r.top > innerHeight / 2) continue; const el = document.elementsFromPoint(Math.min(innerWidth - 2, r.left + r.width / 2), r.top + Math.min(8, r.height / 2)).find((x) => !bar.contains(x)); if (el && h.contains(el)) { hd = r; break; } }
    if ($('#mz-sheet')) { bar.style.display = 'none'; return; }
    const ov = $$('.quiz-ov:not(.hidden), .rv-ov:not(.hidden), .ad-ov:not(.hidden), #call-screen:not(.hidden)').length;
    if (ov && !hd) { bar.style.display = 'none'; return; } bar.style.display = '';
    const top = hd ? hd.bottom : 0, left = hd ? hd.left : 0, w = hd ? hd.width : innerWidth;
    bar.style.top = top + 'px'; bar.style.left = left + 'px'; bar.style.width = w + 'px'; bar.classList.toggle('safe', !hd);
  };
  MP.paint = function () {
    const it = this.cur(); const on = it && this.a && !this.a.paused; const bar = $('#mz-bar');
    if (bar && it) { bar.querySelector('.mz-tt b').textContent = it.a || t('mp_unknown'); bar.querySelector('.mz-tt span').textContent = ' – ' + it.t; bar.querySelector('.mz-tg').innerHTML = on ? MZI.pause : MZI.play; bar.classList.toggle('on', !!on); }
    try { if ('mediaSession' in navigator && it) navigator.mediaSession.playbackState = on ? 'playing' : 'paused'; } catch {}
    $$('.mus[data-mus]').forEach((el) => { const me = it && String(it.id) === el.dataset.mus; el.classList.toggle('cur', !!me); el.querySelector('.mus-pl').textContent = me && on ? '⏸' : '▶'; if (!me) el.querySelector('.mus-pr i').style.width = '0'; });
    const sh = $('#mz-sheet'); if (sh && it) { sh.querySelector('.mzs-t').textContent = it.t; sh.querySelector('.mzs-a').textContent = it.a || t('mp_unknown'); sh.querySelector('[data-ms="tog"]').innerHTML = on ? MZI.pause : MZI.play; sh.querySelector('[data-ms="rep"]').innerHTML = this.rep === 2 ? MZI.rep1 : MZI.rep; sh.querySelector('[data-ms="rep"]').classList.toggle('on', !!this.rep); this.qpaint(); }
  };
  MP.prog = function () {
    const a = this.a, it = this.cur(); if (!a || !it) return; const p = a.duration ? a.currentTime / a.duration : 0;
    const l = $('#mz-bar .mz-line'); if (l) l.style.width = (p * 100).toFixed(1) + '%';
    const el = $(`.mus[data-mus="${it.id}"] .mus-pr i`); if (el) el.style.width = (p * 100).toFixed(1) + '%';
    const sh = $('#mz-sheet'); if (sh) { const r = sh.querySelector('.mzs-seek'); if (!r._drag) { r.value = Math.round(p * 1000); r.style.setProperty('--p', (p * 100).toFixed(1) + '%'); } sh.querySelector('.mzs-c').textContent = fmtDur(a.currentTime); sh.querySelector('.mzs-d').textContent = fmtDur(a.duration || 0); }
    if ('mediaSession' in navigator && a.duration && isFinite(a.duration) && !(this._pt > Date.now() - 4000)) { this._pt = Date.now(); try { navigator.mediaSession.setPositionState({ duration: a.duration, position: Math.min(a.currentTime, a.duration), playbackRate: a.playbackRate }); } catch {} }
  };
  MP.qpaint = function () {
    const b = $('#mz-sheet .mzs-q'); if (!b) return;
    b.innerHTML = this.q.map((x, i) => `<button class="mzs-row${i === this.i ? ' on' : ''}" data-qi="${i}" type="button">${ART(x)}<span class="mzs-pi">${i === this.i && this.a && !this.a.paused ? MZI.pause : MZI.play}</span><span class="mzs-rb"><b>${esc(x.t)}</b><small>${esc(x.a || t('mp_unknown'))}</small></span></button>`).join('') || `<p class="empty-note">${esc(t('mp_empty'))}</p>`;
    const on = b.querySelector('.on'); if (on && !b._sc) { b._sc = 1; on.scrollIntoView({ block: 'nearest' }); }
  };
  MP.full = function () {
    if (!this.cur()) return; $('#mz-sheet')?.remove();
    document.body.insertAdjacentHTML('beforeend', `<div class="mzs-bd" id="mz-sheet"><div class="mzs" role="dialog" aria-label="${esc(t('mp_title'))}"><div class="mzs-grip"></div>
      <div class="mzs-q"></div>
      <div class="mzs-now"><div class="mzs-tw"><b class="mzs-t"></b></div><span class="mzs-a"></span></div>
      <input class="mzs-seek" type="range" min="0" max="1000" value="0" aria-label="seek"><div class="mzs-tm"><span class="mzs-c">0:00</span><span class="mzs-d">0:00</span></div>
      <div class="mzs-ctl"><button data-ms="rep" class="sm" type="button" aria-label="repeat">${MZI.rep}</button><button data-ms="prev" type="button" aria-label="prev">${MZI.prev}</button><button data-ms="tog" class="big" type="button" aria-label="play">${MZI.play}</button><button data-ms="next" type="button" aria-label="next">${MZI.next}</button><button data-ms="more" class="sm" type="button" aria-label="more">${MZI.more}</button></div>
      <div class="mzs-menu hidden"><button data-ms="shuf" type="button">${MZI.shuf}<span>${esc(t('mz_shuf'))}</span></button><button data-ms="add" type="button">${MZI.note}<span>${esc(t('mz_add'))}</span></button><button data-ms="stop" type="button">${MZI.x}<span>${esc({ uz: 'Yopish', ru: 'Закрыть', en: 'Close' }[LANG] || 'Close')}</span></button></div></div></div>`);
    const bd = $('#mz-sheet'), sh = bd.querySelector('.mzs'); requestAnimationFrame(() => bd.classList.add('in'));
    const close = () => { bd.classList.remove('in'); setTimeout(() => bd.remove(), 220); popOverlay('mzsheet'); };
    pushOverlay('mzsheet'); OV_CLOSE.mzsheet = () => { bd.classList.remove('in'); setTimeout(() => bd.remove(), 220); };
    bd.addEventListener('click', (e) => {
      if (e.target === bd) return close();
      const q = e.target.closest('[data-qi]'); if (q) { if (+q.dataset.qi === this.i) return this.toggle(); this.i = +q.dataset.qi; return this.load(); }
      const k = e.target.closest('[data-ms]')?.dataset.ms; if (!k) return;
      if (k === 'tog') this.toggle(); if (k === 'next') this.next(); if (k === 'prev') this.prev();
      if (k === 'rep') { this.rep = (this.rep + 1) % 3; this.paint(); }
      if (k === 'more') sh.querySelector('.mzs-menu').classList.toggle('hidden');
      if (k === 'shuf') { this.shuffle = !this.shuffle; e.target.closest('button').classList.toggle('on', this.shuffle); }
      if (k === 'add') this.pickLocal();
      if (k === 'stop') { close(); this.stop(); }
    });
    sh.querySelector('[data-ms="shuf"]').classList.toggle('on', this.shuffle);
    const r = sh.querySelector('.mzs-seek'); r.addEventListener('input', () => { r._drag = true; r.style.setProperty('--p', r.value / 10 + '%'); }); r.addEventListener('change', () => { r._drag = false; if (this.a?.duration) this.a.currentTime = (r.value / 1000) * this.a.duration; });
    let y0 = null; sh.querySelector('.mzs-grip').addEventListener('pointerdown', (e) => { y0 = e.clientY; }); window.addEventListener('pointerup', (e) => { if (y0 != null && e.clientY - y0 > 60) close(); y0 = null; }, { once: false });
    this.paint(); this.prog();
  };
  if ($('#mz-bar')) { $('#mz-bar').remove(); if (MP.cur()) MP.bar(); }
}

/* ---------- 3) Katta video/fayllar: bo'laklarga bo'lib to'g'ridan-to'g'ri omborga yuklanadi — oddiy xabar kabi (GB'lab ham) ---------- */
const BIG = {
  PART: 30 * 1048576, urls: new Map(), runs: new Map(),
  limit: () => Math.min((S.config?.maxUploadMb || 50) * 0.9, 38) * 1048576,
  async send(file, type, extra = {}) {
    const chatId = extra.chatId || S.current; if (!chatId) return;
    const vid = type === 'video' || /^video\//.test(file.type); const id = newTempId();
    const V = extra._v || {}; const meta = { name: file.name || (vid ? 'video.mp4' : 'file'), big: 1, vid: vid ? 1 : 0, bmime: file.type || '', ...(V.thumb ? { thumb: V.thumb } : {}), ...(V.w ? { w: V.w, h: V.h } : {}) };
    const temp = { tempId: id, cid: id, pending: true, progress: 0, chat_id: chatId, sender_id: S.me.id, type: 'file', blob: file, localUrl: URL.createObjectURL(file), text: extra.text || '', meta, size: file.size, duration: V.duration || 0, reply_to: extra.replyTo, created_at: Date.now() };
    pushPending(temp); this.urls.set(id, temp.localUrl);
    try {
      const PART = Math.max(262144, Math.min(this.PART, Math.floor((S.config?.maxUploadMb || 50) * 0.8 * 1048576))); const parts = []; const n = Math.ceil(file.size / PART);
      for (let i = 0; i < n; i++) {
        const part = new File([file.slice(i * PART, Math.min(file.size, (i + 1) * PART))], `${meta.name}.part${i + 1}`, { type: 'application/octet-stream' });
        let up = null; for (let a = 0; a < 4 && !up; a++) { try { up = await uploadFile(part, (p) => { temp.progress = (i + p) / n; paintProgress(temp); }, ''); } catch (e) { if (e.fatal || a === 3) throw e; await sleep(2000 * (a + 1)); } }
        parts.push(up.url); temp.progress = (i + 1) / n; paintProgress(temp);
      }
      const m = await emitSend({ chatId, type: 'file', file: parts[0], mime: file.type || 'application/octet-stream', size: file.size, duration: V.duration || undefined, text: temp.text, meta: { ...meta, parts }, replyTo: temp.reply_to, cid: temp.cid });
      if (m?.id) this.urls.set(String(m.id), temp.localUrl);
      resolvePending(temp, m);
    } catch (e) { toast(e.message || t('upload_fail'), 4000); dropPending(temp); }
  },
  html(m) {
    const p = m.meta; const vid = !!p.vid; const run = this.runs.get(String(m.id)); const pend = m.pending && !m.id;
    return `<div class="bigf${vid ? ' v' : ''}" data-big="${m.id || m.tempId}"><div class="bigf-top"><span class="bigf-ic">${vid ? '🎬' : /\.(apk)$/i.test(p.name) ? '📱' : /\.(zip|rar|7z)$/i.test(p.name) ? '🗜' : '📄'}</span><div class="bigf-b"><b>${esc(p.name)}</b><small>${fmtSize(m.size || 0)}${pend ? ' · ' + Math.round((m.progress || 0) * 100) + '%' : ''}</small></div></div>
      ${pend ? `<div class="bigf-bar"><i style="width:${Math.round((m.progress || 0) * 100)}%"></i></div>` : `<div class="bigf-acts">${vid ? `<button class="bigf-btn" data-bigplay="${m.id}" type="button">▶ ${esc(t('bg_watch'))}</button>` : ''}<button class="bigf-btn g" data-bigsave="${m.id}" type="button">⬇ ${esc(t('bg_save'))}</button></div><div class="bigf-bar${run ? '' : ' hidden'}"><i></i></div><small class="bigf-st">${run ? esc(run.st || '') : ''}</small>`}</div>`;
  },
  ui(id, st, p) { const el = $(`.bigf[data-big="${id}"]`); if (!el) return; const b = el.querySelector('.bigf-bar'); b?.classList.remove('hidden'); if (b && p != null) b.querySelector('i').style.width = (p * 100).toFixed(1) + '%'; const s = el.querySelector('.bigf-st'); if (s) s.textContent = st; },
  async get(m, play) {
    const key = String(m.id); if (this.runs.has(key)) return; const meta = m.meta; const total = m.size || 0;
    if (play && this.urls.has(key)) return openViewer('video', this.urls.get(key), m, meta.name);
    const sink = play ? null : await P2P.sink({ id: key + 'b', name: meta.name, size: total, mime: meta.bmime }); if (!play && !sink) return;
    const run = { st: '' }; this.runs.set(key, run); const chunks = []; let got = 0;
    try {
      for (const u of meta.parts) {
        const r = await fetch(u + (u.includes('?') ? '&' : '?') + 'bp=1', { cache: 'no-store' }); if (!r.ok || !r.body) throw new Error(r.status);
        const rd = r.body.getReader(); for (;;) { const { done, value } = await rd.read(); if (done) break; got += value.length; if (play) chunks.push(value); else await sink.write(value); const now2 = Date.now(); if (!run.lu || now2 - run.lu > 250) { run.lu = now2; run.st = tf('bg_load', { p: Math.round((got / Math.max(1, total)) * 100) }); this.ui(key, run.st, got / Math.max(1, total)); } }
      }
      if (play) { const url = URL.createObjectURL(new Blob(chunks, { type: meta.bmime || 'video/mp4' })); chunks.length = 0; this.urls.set(key, url); this.ui(key, '', 1); openViewer('video', url, m, meta.name); }
      else { const out = await sink.close(); if (out instanceof Blob) { const a = document.createElement('a'); a.href = URL.createObjectURL(out); a.download = meta.name; document.body.appendChild(a); a.click(); a.remove(); } this.ui(key, t('bg_done'), 1); }
    } catch (e) { try { sink?.abort(); } catch {} this.ui(key, t('bg_err'), null); toast(t('bg_err'), 3000); }
    finally { this.runs.delete(key); }
  },
};
{
  const baseSM40 = sendMedia;
  sendMedia = function (blob, type, extra = {}) {
    if (blob && blob.size > BIG.limit() && ['video', 'file', 'image'].includes(type)) return BIG.send(blob instanceof File ? blob : new File([blob], extra.meta?.name || 'video.mp4', { type: blob.type }), type, extra);
    return baseSM40(blob, type, extra);
  };
  const baseMI40 = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI40(m, c, tail, gap); if (m.deleted || m.type !== 'file' || !m.meta?.big) return h;
    return h.replace(/<a class="filebox"[\s\S]*?<\/a>/, BIG.html(m));
  };
  $('#messages').addEventListener('click', (e) => {
    const b = e.target.closest('[data-bigplay],[data-bigsave]'); if (!b) return; e.preventDefault(); e.stopImmediatePropagation();
    const id = +(b.dataset.bigplay || b.dataset.bigsave); const m = (S.msgs.get(S.current) || []).find((x) => x.id === id); if (m) BIG.get(m, !!b.dataset.bigplay);
  }, true);
  const basePV40 = preview; preview = function (m) { if (m && !m.deleted && m.meta?.big) return `<span class="tag">${m.meta.vid ? '🎬 ' + esc(t('t_video') || 'Video') : '📄 ' + esc(t('t_file'))}</span> ${esc(m.meta.name || '')}`; return basePV40(m); };
}

document.head.insertAdjacentHTML('beforeend', `<style>
/* pastki menyu: 2 qator, markazda katta Profil */
.bottom-nav{grid-template-columns:1fr 1fr 1.25fr 1fr 1fr!important;grid-auto-rows:auto;gap:0 2px!important;padding:3px 4px calc(3px + env(safe-area-inset-bottom))!important;align-items:center}
.bottom-nav button{padding:3px 0 2px!important;font-size:9.5px!important;font-weight:600!important;gap:0!important;letter-spacing:0!important}.bottom-nav button>span:last-child{font-size:9.5px}
.bottom-nav .nb{height:22px!important;width:36px!important;border-radius:11px!important}.bottom-nav .nb svg{width:19px!important;height:19px!important}
.bottom-nav [data-tab="chats"]{grid-column:1;grid-row:1}.bottom-nav [data-tab="calls"]{grid-column:2;grid-row:1}.bottom-nav [data-tab="reels"]{grid-column:4;grid-row:1}.bottom-nav [data-tab="contacts"]{grid-column:5;grid-row:1}
.bottom-nav [data-tab="life"]{grid-column:1;grid-row:2}.bottom-nav [data-tab="map"]{grid-column:2;grid-row:2}.bottom-nav [data-tab="settings"]{grid-column:4;grid-row:2}.bottom-nav [data-tab="games"]{grid-column:5;grid-row:2}
.bottom-nav [data-tab="profile"]{grid-column:3;grid-row:1 / span 2;align-self:center;padding:4px 0!important}
.bottom-nav [data-tab="profile"] .nb{height:50px!important;width:50px!important;border-radius:50%!important;box-shadow:0 0 0 2px var(--blue,#3B82F6),0 6px 18px rgba(59,130,246,.35);margin-bottom:3px}
.bottom-nav [data-tab="profile"] .nb .av{width:46px!important;height:46px!important;font-size:16px}.bottom-nav [data-tab="profile"]>span:last-child{font-size:11.5px!important;font-weight:800}
.bottom-nav [data-tab="profile"].on .nb{background:none!important;box-shadow:0 0 0 2.5px var(--blue,#3B82F6),0 6px 22px rgba(59,130,246,.55)}
/* Saqlangan xabarlar */
.sv-av{display:grid;place-items:center;background:linear-gradient(135deg,#38BDF8,#2563EB)!important;color:#fff}.sv-av svg{width:26px;height:26px}
/* musiqa: tepada ixcham satr */
.mz-top{position:fixed;z-index:58;height:40px;display:flex;align-items:center;gap:6px;padding:0 6px 0 8px;background:var(--panel,#fff);color:var(--text,#111);border-bottom:1px solid var(--line,rgba(127,127,127,.2));box-shadow:0 4px 14px rgba(0,0,0,.12);box-sizing:border-box}
.mz-top.safe{padding-top:env(safe-area-inset-top);height:calc(40px + env(safe-area-inset-top))}
.mz-top button{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;background:none;color:var(--blue,#3B82F6);flex:none}.mz-top button svg{width:18px;height:18px}.mz-top .mz-x{color:var(--muted,#94A3B8)}
.mz-tt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14px;cursor:pointer}.mz-tt b{font-weight:700}.mz-tt span{color:var(--muted,#94A3B8)}
.mz-line{position:absolute;left:0;bottom:-1px;height:2px;background:var(--blue,#3B82F6);width:0}
/* musiqa: to'liq pleyer (pastdan chiqadigan oyna) */
.mzs-bd{position:fixed;inset:0;z-index:66;background:rgba(2,6,23,0);transition:background .2s;display:flex;align-items:flex-end;justify-content:center}.mzs-bd.in{background:rgba(2,6,23,.55)}
.mzs{width:min(100%,560px);max-height:92vh;display:flex;flex-direction:column;background:var(--panel,#fff);color:var(--text,#111);border-radius:22px 22px 0 0;padding:8px 16px calc(14px + env(safe-area-inset-bottom));transform:translateY(100%);transition:transform .22s ease-out;box-shadow:0 -10px 40px rgba(0,0,0,.3)}.mzs-bd.in .mzs{transform:none}
.mzs-grip{width:44px;height:5px;border-radius:3px;background:var(--line,rgba(127,127,127,.35));margin:2px auto 10px;cursor:grab;touch-action:none}
.mzs-q{overflow:auto;max-height:38vh;margin:0 -8px;display:flex;flex-direction:column}
.mzs-row{display:flex;align-items:center;gap:12px;padding:7px 8px;border-radius:12px;background:none;color:inherit;text-align:left;position:relative}.mzs-row.on{background:rgba(59,130,246,.1)}.mzs-row+.mzs-row .mzs-rb{border-top:1px solid var(--line,rgba(127,127,127,.15))}
.mz-art{width:48px;height:48px;border-radius:50%;flex:none;display:grid;place-items:center;color:#fff;font-weight:800;font-size:18px}
.mzs-pi{position:absolute;left:8px;width:48px;height:48px;display:grid;place-items:center;color:#fff}.mzs-pi svg{width:18px;height:18px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.4))}
.mzs-rb{flex:1;min-width:0;padding:4px 0}.mzs-rb b,.mzs-rb small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mzs-rb b{font-size:15px}.mzs-rb small{color:var(--muted,#94A3B8);font-size:13px;margin-top:1px}.mzs-row.on .mzs-rb b{color:var(--blue,#3B82F6)}
.mzs-now{margin-top:12px;padding-top:12px;border-top:1px solid var(--line,rgba(127,127,127,.15))}.mzs-tw{overflow:hidden;white-space:nowrap}.mzs-t{display:inline-block;font-size:19px;font-weight:800;padding-right:30px}.mzs-a{display:block;color:var(--muted,#94A3B8);font-size:14px;margin-top:2px}
.mzs-seek{-webkit-appearance:none;appearance:none;width:100%;height:4px;margin:16px 0 6px;border-radius:2px;background:linear-gradient(90deg,var(--blue,#3B82F6) var(--p,0%),var(--line,rgba(127,127,127,.3)) var(--p,0%));outline:none}
.mzs-seek::-webkit-slider-thumb{-webkit-appearance:none;width:16px;height:16px;border-radius:50%;background:var(--blue,#3B82F6);box-shadow:0 0 0 4px rgba(59,130,246,.2)}.mzs-seek::-moz-range-thumb{width:16px;height:16px;border:0;border-radius:50%;background:var(--blue,#3B82F6)}
.mzs-tm{display:flex;justify-content:space-between;font-size:12px;color:var(--muted,#94A3B8);font-variant-numeric:tabular-nums}
.mzs-ctl{display:flex;align-items:center;justify-content:space-between;margin:10px 4px 2px}.mzs-ctl button{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;background:none;color:var(--text,#111)}.mzs-ctl button svg{width:30px;height:30px}
.mzs-ctl .sm svg{width:24px;height:24px}.mzs-ctl .sm{color:var(--muted,#94A3B8)}.mzs-ctl .sm.on{color:var(--blue,#3B82F6)}.mzs-ctl .big{width:66px;height:66px;background:var(--blue,#3B82F6);color:#fff;box-shadow:0 8px 22px rgba(59,130,246,.4)}.mzs-ctl .big svg{width:30px;height:30px}
.mzs-menu{display:flex;gap:8px;justify-content:center;margin-top:10px;flex-wrap:wrap}.mzs-menu button{display:flex;align-items:center;gap:6px;padding:8px 12px;border-radius:12px;background:rgba(127,127,127,.12);color:inherit;font-size:13px}.mzs-menu button svg{width:16px;height:16px}.mzs-menu button.on{color:var(--blue,#3B82F6)}
/* katta fayl kartasi */
.bigf{min-width:230px;max-width:290px}.bigf-top{display:flex;align-items:center;gap:10px}.bigf-ic{font-size:30px}.bigf-b{flex:1;min-width:0}.bigf-b b,.bigf-b small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bigf-b small{opacity:.7;font-size:12px}
.bigf-acts{display:flex;gap:6px;margin-top:8px}.bigf-btn{flex:1;padding:8px 10px;border-radius:12px;background:var(--blue,#3B82F6);color:#fff;font-weight:700;font-size:13px}.bigf-btn.g{background:rgba(127,127,127,.18);color:inherit}.msg.out .bigf-btn{background:#fff;color:var(--blue,#3B82F6)}.msg.out .bigf-btn.g{background:rgba(255,255,255,.22);color:#fff}
.bigf-bar{height:4px;border-radius:2px;background:rgba(127,127,127,.25);margin:8px 0 3px;overflow:hidden}.bigf-bar i{display:block;height:100%;width:0;background:#22C55E;transition:width .3s}.bigf-st{display:block;font-size:11.5px;opacity:.75}
</style>`);

/* ==================== v41: ixchamroq menyu va hikoyalar; katta video — oddiy katta video xabar ko'rinishida ==================== */
// videodan muqova (birinchi kadr) va o'lchamlarni olish
function videoPoster(file) {
  return new Promise((res) => {
    const v = document.createElement('video'); v.muted = true; v.playsInline = true; v.preload = 'auto'; const u = URL.createObjectURL(file); let done = false;
    const fin = (o) => { if (done) return; done = true; clearTimeout(tm); try { v.removeAttribute('src'); v.load(); } catch {} URL.revokeObjectURL(u); res(o); };
    const tm = setTimeout(() => fin({}), 15000);
    v.onloadedmetadata = () => { try { v.currentTime = Math.min(1, (v.duration || 2) / 3); } catch { fin({ w: v.videoWidth, h: v.videoHeight, duration: v.duration }); } };
    v.onseeked = () => { try { const k = Math.min(1, 640 / Math.max(v.videoWidth, v.videoHeight)); const c = Object.assign(document.createElement('canvas'), { width: Math.round(v.videoWidth * k), height: Math.round(v.videoHeight * k) }); c.getContext('2d').drawImage(v, 0, 0, c.width, c.height); c.toBlob((b) => fin({ w: v.videoWidth, h: v.videoHeight, duration: isFinite(v.duration) ? v.duration : 0, poster: b }), 'image/jpeg', 0.78); } catch { fin({ w: v.videoWidth, h: v.videoHeight, duration: v.duration }); } };
    v.onerror = () => fin({}); v.src = u;
  });
}
{
  const baseSend = BIG.send.bind(BIG);
  BIG.send = async function (file, type, extra = {}) {
    const vid = type === 'video' || /^video\//.test(file.type);
    if (!vid) return baseSend(file, type, extra);
    const info = await videoPoster(file).catch(() => ({}));
    let thumb = null; if (info.poster) { try { thumb = (await uploadFile(new File([info.poster], 'poster.jpg', { type: 'image/jpeg' }), null, '')).url; } catch {} }
    return baseSend(file, type, { ...extra, _v: { thumb, w: info.w || 0, h: info.h || 0, duration: info.duration || 0 } });
  };
}
{
  const dur = (s) => (s ? fmtDur(s) : '');
  BIG.vhtml = function (m) {
    const p = m.meta; const id = m.id || m.tempId; const pend = m.pending && !m.id; const local = this.urls.get(String(m.id)) || this.urls.get(m.tempId) || m.localUrl;
    const w = Number(p.w) || 16, h = Number(p.h) || 9; const ar = Math.max(0.56, Math.min(1.8, w / h));
    const media = p.thumb ? `<img src="${esc(p.thumb)}" alt="" loading="lazy">` : local ? `<video src="${esc(local)}#t=0.5" muted playsinline preload="metadata"></video>` : `<div class="bigv-ph">🎬</div>`;
    const run = this.runs.get(String(m.id));
    const prog = pend ? Math.round((m.progress || 0) * 100) : null;
    return `<div class="bigv" data-bigv="${id}" style="aspect-ratio:${ar.toFixed(3)}">${media}
      <button class="bigv-play" ${pend ? '' : `data-bigplay="${m.id}"`} type="button" aria-label="play">${pend || run ? `<svg class="bigv-ring" viewBox="0 0 48 48"><circle cx="24" cy="24" r="21" pathLength="100" style="stroke-dashoffset:${100 - (prog ?? 0)}"/></svg><span class="bigv-pct">${prog ?? 0}%</span>` : MZI.play}</button>
      <span class="bigv-inf">${pend ? '⬆ ' : ''}${dur(m.duration) ? dur(m.duration) + ' · ' : ''}${fmtSize(m.size || 0)}</span>
      ${pend ? '' : `<button class="bigv-dl" data-bigsave="${m.id}" type="button" aria-label="save">⬇</button>`}</div>`;
  };
  const baseHtml = BIG.html.bind(BIG); BIG.html = function (m) { return m.meta?.vid ? this.vhtml(m) : baseHtml(m); };
  const baseMI41 = msgInner;
  msgInner = function (m, c, tail, gap) {
    const h = baseMI41(m, c, tail, gap); if (m.deleted || m.type !== 'file' || !m.meta?.big || !m.meta.vid) return h;
    let out = h;
    out = out.replace('<div class="bubble">', '<div class="bubble media bigv-b">');
    if (!m.text) { const i = out.lastIndexOf('<span class="meta">'); if (i >= 0) out = out.slice(0, i) + '<span class="meta over">' + out.slice(i + 19); }
    return out;
  };
  // yuklanish jarayoni muqova ustidagi doirada
  const baseUi = BIG.ui.bind(BIG);
  BIG.ui = function (id, st, p) {
    baseUi(id, st, p); const el = $(`.bigv[data-bigv="${id}"]`); if (!el) return;
    const btn = el.querySelector('.bigv-play');
    if (p != null && p < 1) { if (!btn.querySelector('.bigv-ring')) btn.innerHTML = '<svg class="bigv-ring" viewBox="0 0 48 48"><circle cx="24" cy="24" r="21" pathLength="100"/></svg><span class="bigv-pct"></span>'; btn.querySelector('circle').style.strokeDashoffset = 100 - p * 100; btn.querySelector('.bigv-pct').textContent = Math.round(p * 100) + '%'; }
    else btn.innerHTML = MZI.play;
  };
  // yuborishda ham doira ichida foiz
  const basePP = paintProgress;
  paintProgress = function (m) { const el = m?.meta?.big && m.meta.vid && $(`.bigv[data-bigv="${m.tempId}"]`); if (el) { const p = Math.round((m.progress || 0) * 100); const c = el.querySelector('circle'); if (c) c.style.strokeDashoffset = 100 - p; const t2 = el.querySelector('.bigv-pct'); if (t2) t2.textContent = p + '%'; return; } return basePP(m); };
  $('#messages').addEventListener('click', (e) => { const v = e.target.closest('.bigv'); if (!v || e.target.closest('[data-bigsave]')) return; const b = v.querySelector('[data-bigplay]'); if (b && !e.target.closest('[data-bigplay]')) { e.stopImmediatePropagation(); b.click(); } }, true);
}

document.head.insertAdjacentHTML('beforeend', `<style>
/* ixchamroq pastki menyu */
.bottom-nav{padding:2px 4px calc(2px + env(safe-area-inset-bottom))!important}
.bottom-nav button{padding:2px 0 1px!important;font-size:9px!important}.bottom-nav button>span:last-child{font-size:9px}
.bottom-nav .nb{height:19px!important;width:32px!important}.bottom-nav .nb svg{width:17px!important;height:17px!important}
.bottom-nav [data-tab="profile"] .nb{height:44px!important;width:44px!important;margin-bottom:2px}.bottom-nav [data-tab="profile"] .nb .av{width:40px!important;height:40px!important;font-size:15px}.bottom-nav [data-tab="profile"]>span:last-child{font-size:10.5px!important}
/* ixchamroq hikoyalar va qadamlar */
.stories{gap:10px!important;padding:2px 12px 4px!important;min-height:0!important}.stories.has-steps .st{min-height:0!important}
.st{width:56px!important;gap:2px!important;font-size:11px!important}.st .ring{width:52px!important;height:52px!important;padding:2.5px!important}.st .ring .av{border-width:2.5px!important;font-size:17px!important}
.st span.nm{max-width:56px!important}.st .plus{width:19px!important;height:19px!important}.st .plus svg{width:12px!important;height:12px!important}.st .st-n{font-size:10px!important;margin-top:0!important}
/* katta video — oddiy video xabar kabi */
.bubble.bigv-b{padding:3px;overflow:hidden}.bigv{position:relative;width:min(70vw,290px);max-height:380px;border-radius:14px;overflow:hidden;background:#0B1220;cursor:pointer}
.bigv img,.bigv video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}.bigv-ph{position:absolute;inset:0;display:grid;place-items:center;font-size:46px;color:#fff;background:linear-gradient(135deg,#1E293B,#0F172A)}
.bigv-play{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:56px;height:56px;border-radius:50%;background:rgba(0,0,0,.5);color:#fff;display:grid;place-items:center;backdrop-filter:blur(4px)}.bigv-play>svg:not(.bigv-ring){width:24px;height:24px;margin-left:3px}
.bigv-ring{position:absolute;inset:0;width:56px;height:56px;transform:rotate(-90deg)}.bigv-ring circle{fill:none;stroke:#fff;stroke-width:3;stroke-dasharray:100;stroke-linecap:round;transition:stroke-dashoffset .3s}.bigv-pct{font-size:12px;font-weight:800}
.bigv-inf{position:absolute;left:8px;top:8px;padding:2px 8px;border-radius:10px;background:rgba(0,0,0,.5);color:#fff;font-size:12px;font-weight:700}
.bigv-dl{position:absolute;right:8px;top:8px;width:32px;height:32px;border-radius:50%;background:rgba(0,0,0,.5);color:#fff;font-size:15px;display:grid;place-items:center}
.bigv-b .bigf-st,.bigv-b .bigf-bar{display:none}
</style>`);

/* ==================== v42: musiqa satri hech narsani to'smaydi; audio fayllar — musiqa kartasi, qurilmadan qayta eshitiladi ==================== */
// 1) Mini pleyer satri — sahifa oqimida: chatlar ro'yxatida "Hammasi" ostida, chat/AI ichida sarlavha ostida
MP.place = function () {
  const bar = $('#mz-bar'); if (!bar) { clearInterval(this._pl); this._pl = null; return; }
  if ($('#mz-sheet')) { bar.style.display = 'none'; return; }
  const onTop = (el) => {
    if (!el || el.classList.contains('hidden') || !el.offsetParent) return false; const r = el.getBoundingClientRect();
    if (r.width < 50 || r.height < 4 || r.bottom <= 0 || r.top > innerHeight * 0.6 || r.right <= 2 || r.left >= innerWidth - 2) return false;
    const x = Math.max(r.left + 2, Math.min(innerWidth - 2, r.left + r.width / 2)), y = r.top + Math.min(6, r.height / 2);
    const top = document.elementsFromPoint(x, y).find((z) => !bar.contains(z)); return !!top && el.contains(top);
  };
  const ai = $('#ai-page:not(.hidden) .ai-head');
  const pane = $$('.sidebar .pane:not(.hidden)')[0];
  const slots = [ai, $('#chat-head'), pane?.id === 'pane-chats' ? $('#filters') : pane?.querySelector('.pane-head')];
  const anchor = slots.find(onTop);
  if (!anchor) { bar.style.display = 'none'; return; }
  bar.style.display = ''; bar.removeAttribute('style'); bar.classList.remove('safe');
  if (bar.previousElementSibling !== anchor) anchor.after(bar);
};
document.head.insertAdjacentHTML('beforeend', `<style>
.mz-top{position:relative!important;top:auto!important;left:auto!important;width:auto!important;flex:none;z-index:1;box-shadow:none;border-top:1px solid var(--line,rgba(127,127,127,.15));margin:0}
#pane-chats>.mz-top{margin:0 0 2px}
</style>`);
if ($('#mz-bar')) MP.place();

// 2) Audio fayllar (eski xabarlar ham) — musiqa kartasi; birinchi eshitishda qurilmaga saqlanadi
{
  const AUD2 = /\.(mp3|m4a|m4b|aac|ogg|oga|opus|wav|flac|weba|amr|wma|aif|aiff|mka|mid|midi|3ga)(\s|$)/i;
  const KEY = 'birga_aud_ids'; let AUDX = new Set(lsGet(KEY, []).map(String));
  const markAud = (id) => { AUDX.add(String(id)); try { localStorage.setItem(KEY, JSON.stringify([...AUDX].slice(-500))); } catch {} };
  const audLike = (m) => m && !m.deleted && m.type === 'file' && !m.meta?.big && (AUDX.has(String(m.id)) || /^audio\//.test(m.mime || m.meta?.mime || '') || AUD2.test(String(m.meta?.name || '').trim()));
  const findMsg = (id) => (S.msgs.get(S.current) || []).find((x) => String(x.id) === String(id) || x.tempId === id);
  const baseMI42 = msgInner;
  msgInner = function (m, c, tail, gap) {
    if (audLike(m) && !m.meta?.music) m.meta = { ...(m.meta || {}), music: musTags(m.meta?.name) };
    if (m.meta?.music && m.gone && !m.localUrl && Media.has(m)) return baseMI42({ ...m, gone: false }, c, tail, gap); // qurilmada bor — server kerak emas
    return baseMI42(m, c, tail, gap);
  };
  // faylni qurilma xotirasiga (Media keshiga) to'liq yozib qo'yish
  const keep = async (m) => {
    if (!m?.file || Media.has(m) || m.gone || m.pending) return null;
    try { const u = mediaSrc(m); const r = await fetch(Media.abs(u), { mode: 'cors', credentials: 'omit' }); if (r.status === 404 || r.status === 400) { m.gone = true; return 'gone'; } if (!r.ok) return null; const b = await r.blob(); await Media.put(u, b); if (u !== m.file) await Media.put(m.file, b); if (m.sender_id !== S.me?.id) Media.ack(m.id); return b; } catch { return null; }
  };
  const sniff = async (b) => {
    if (/^audio\//.test(b.type)) return true; if (/^(video|image|text)\//.test(b.type)) return false;
    try { const u = new Uint8Array(await b.slice(0, 12).arrayBuffer()); const s = String.fromCharCode(...u);
      return s.startsWith('ID3') || (u[0] === 0xff && (u[1] & 0xe0) === 0xe0) || s.startsWith('OggS') || s.startsWith('fLaC') || (s.startsWith('RIFF') && s.slice(8, 12) === 'WAVE') || /^....ftyp(M4A|M4B|mp42|isom|dash)/.test(s) || s.startsWith('#!AMR'); } catch { return false; }
  };
  document.addEventListener('click', (e) => {
    // musiqa kartasi bosilganda — fonda qurilmaga saqlanadi (keyin internet/serversiz ham eshitiladi)
    const card = e.target.closest('#messages .mus[data-mus]');
    if (card && !e.target.closest('.mus-dl')) {
      const m = findMsg(card.dataset.mus); if (!m) return;
      if (m.gone && !m.localUrl && !Media.has(m)) { e.preventDefault(); e.stopImmediatePropagation(); MRestore.ask(Number(m.id)); return; }
      keep(m).then((r) => { if (r === 'gone') { renderMessages(false); MRestore.ask(Number(m.id)); } });
      return;
    }
    const dl = e.target.closest('#messages .mus-dl');
    if (dl) { const m = findMsg(dl.closest('.mus')?.dataset.mus); if (m) { e.preventDefault(); e.stopImmediatePropagation(); Media.saveAs(m); } return; }
    // oddiy fayl: brauzerda xom havola (404) ochilmasin — qurilmadagi nusxa ishlatiladi
    const fb = e.target.closest('#messages a.filebox'); if (!fb) return;
    const row = fb.closest('[data-id]'); const m = row && findMsg(row.dataset.id); if (!m || m.pending) return;
    e.preventDefault(); e.stopImmediatePropagation();
    (async () => {
      let b = await Media.get(m); if (!b) { const r = await keep(m); if (r === 'gone') { renderMessages(false); return MRestore.ask(Number(m.id)); } b = r instanceof Blob ? r : null; }
      if (!b) return toast(t('media_gone'));
      if (await sniff(b)) { markAud(m.id); renderMessages(false); requestAnimationFrame(() => $(`#messages .mus[data-mus="${m.id}"] .mus-pl`)?.click()); return; }
      Media.saveAs(m);
    })();
  }, true);
}

boot();
