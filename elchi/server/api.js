// Elchi umumiy baza: Cloudflare Worker + D1.
// Barcha agentlar va rahbar bir xil ma'lumotni ko'radi (mijozlar, tashriflar, zakazlar, joylashuv).
// Statik fayllar (STATIC) build.py tomonidan shu fayl oldiga qo'shiladi.

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, pin_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL, created INTEGER NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS docs (kind TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL, user_id TEXT, updated INTEGER NOT NULL, deleted INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (kind, id))`,
  `CREATE INDEX IF NOT EXISTS docs_updated ON docs(updated)`,
  `CREATE TABLE IF NOT EXISTS pings (user_id TEXT PRIMARY KEY, lat REAL, lng REAL, acc REAL, at INTEGER, active_client TEXT, active_since INTEGER)`,
  `CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS fails (ip TEXT NOT NULL, at INTEGER NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS api_keys (id TEXT PRIMARY KEY, name TEXT NOT NULL, prefix TEXT NOT NULL, hash TEXT NOT NULL UNIQUE, scope TEXT NOT NULL, created INTEGER NOT NULL, created_by TEXT, last_used INTEGER, uses INTEGER NOT NULL DEFAULT 0, revoked INTEGER NOT NULL DEFAULT 0)`,
  `CREATE TABLE IF NOT EXISTS media (key TEXT NOT NULL, idx INTEGER NOT NULL, mime TEXT, data BLOB NOT NULL, created INTEGER NOT NULL, PRIMARY KEY (key, idx))`,
];
const KINDS = new Set(['client', 'visit', 'order', 'route', 'product', 'brand']);
const CHUNK = 900 * 1024;
const MAX_MEDIA = 12 * 1024 * 1024;

let ready = false;
async function init(db) {
  if (ready) return;
  await db.batch(SCHEMA.map(s => db.prepare(s)));
  // Eski bazaga yangi ustunlar (bir marta; mavjud bo'lsa xato e'tiborsiz)
  for (const q of ['ALTER TABLE users ADD COLUMN pending INTEGER NOT NULL DEFAULT 0', 'ALTER TABLE users ADD COLUMN phone TEXT']) { try { await db.prepare(q).run(); } catch {} }
  ready = true;
}

const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
const err = (msg, status = 400) => json({ error: msg }, status);
const rid = (n = 16) => [...crypto.getRandomValues(new Uint8Array(n))].map(b => b.toString(16).padStart(2, '0')).join('');
async function hashPin(userId, pin) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('elchi:' + userId + ':' + pin));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}
const validPin = p => typeof p === 'string' && /^\d{4,8}$/.test(p);
const validCode = p => typeof p === 'string' && /^\d{6,12}$/.test(p);   // boshliq kodi
const pinOk = (role, p) => role === 'manager' ? validCode(p) : validPin(p);
async function tooMany(req, db) {
  const ip = req.headers.get('cf-connecting-ip') || 'x';
  const since = Date.now() - 15 * 60e3;
  await db.prepare('DELETE FROM fails WHERE at < ?').bind(since).run();
  const r = await db.prepare('SELECT COUNT(*) AS n FROM fails WHERE ip = ?').bind(ip).first();
  return r.n >= 8;
}
const failed = (req, db) => db.prepare('INSERT INTO fails (ip, at) VALUES (?, ?)').bind(req.headers.get('cf-connecting-ip') || 'x', Date.now()).run();
async function newSession(db, id) {
  const token = rid(24);
  await db.prepare('INSERT INTO sessions (token, user_id, created) VALUES (?, ?, ?)').bind(token, id, Date.now()).run();
  return token;
}
const cleanName = n => String(n || '').trim().slice(0, 60);

// --- Telegram bot: zakaz korxonaga topshirilganda botga /start bosgan profillarga yuboriladi ---
async function tg(token, method, body) {
  try {
    const r = await fetch(`https://api.telegram.org/bot${token}/${method}`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body || {}) });
    return await r.json();
  } catch (e) { return { ok: false, description: 'Telegramga ulanib bo‘lmadi' }; }
}
async function tgCfg(db) {
  const r = await db.prepare("SELECT v FROM settings WHERE k = 'tgbot'").first();
  return r ? JSON.parse(r.v) : null;
}
const fmtQ = q => (Math.round(q * 100) / 100).toLocaleString('ru-RU');
const UNIT = { dona: 'dona', m: 'm', metr: 'm', pachka: 'pachka', karobka: 'karobka', kg: 'kg', to_plam: 'to‘plam' };
const tgEsc = s => String(s ?? '').replace(/[<>&]/g, c => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;' }[c]));
function orderMsg(o, agent) {
  const d = new Date((o.handedAt || o.date || Date.now()) + 5 * 3600e3);   // Toshkent vaqti
  const dt = d.toISOString().slice(0, 16).replace('T', ' ');
  const lines = (o.items || []).map((i, n) => `${n + 1}. ${tgEsc(i.name)}${i.sku ? ` <i>[${tgEsc(i.sku)}]</i>` : ''} — <b>${fmtQ(i.qty)} ${tgEsc(UNIT[i.unit] || i.unit || 'dona')}</b>` + (i.note ? `\n    💬 ${tgEsc(i.note)}` : ''));
  return `🧾 <b>Yangi zakaz</b> — ${tgEsc(dt)}\n🏪 <b>${tgEsc(o.clientName || 'Do‘kon')}</b>` +
    (o.clientAddress ? `\n📍 ${tgEsc(o.clientAddress)}` : '') + (o.clientPhone ? `\n📞 ${tgEsc(o.clientPhone)}` : '') +
    `\n🚶 Agent: ${tgEsc(o.agentName || agent || '')}\n\n${lines.join('\n')}\n\nJami: ${(o.items || []).length} pozitsiya` +
    (o.note ? `\n💬 Izoh: ${tgEsc(o.note)}` : '');
}
// Qabul qiluvchilar: botga /start bosgan shaxsiy profillar (cfg.subs). /stop — chiqish.
const saveCfg = (db, cfg) => db.prepare('INSERT INTO settings (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v').bind('tgbot', JSON.stringify(cfg)).run();
async function hookSecret(token) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('elchi-hook:' + token));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 48);
}
// Bitta Telegram xabarini qayta ishlaydi; o'zgarsa true
async function tgHandle(cfg, msg) {
  const c = msg?.chat; if (!c || c.type !== 'private' || typeof msg.text !== 'string') return false;
  cfg.subs ||= [];
  const name = [c.first_name, c.last_name].filter(Boolean).join(' ') || c.username || String(c.id);
  if (/^\/start\b/.test(msg.text)) {
    const had = cfg.subs.find(x => x.id === c.id);
    if (!had) cfg.subs.push({ id: c.id, name, user: c.username || '' }); else had.name = name;
    await tg(cfg.token, 'sendMessage', { chat_id: c.id, text: '✅ Siz ulandingiz. Agentlar zakazni «Korxonaga topshirish» qilganda zakaz shu yerga keladi.\n\nTo‘xtatish: /stop' });
    return true;
  }
  if (/^\/stop\b/.test(msg.text)) {
    cfg.subs = cfg.subs.filter(x => x.id !== c.id);
    await tg(cfg.token, 'sendMessage', { chat_id: c.id, text: '⏹ Zakazlar endi sizga yuborilmaydi. Qayta ulanish: /start' });
    return true;
  }
  return false;
}
// Botni tayyorlaydi: bot nomi, avval bosilgan /start lar (getUpdates) va webhook (/api/tghook)
async function tgSetup(db, cfg, origin) {
  if (!cfg.bot) { const r = await tg(cfg.token, 'getMe'); if (r.ok) cfg.bot = r.result.username; else return { error: r.description || 'token xato' }; }
  const url = origin + '/api/tghook';
  if (cfg.hook !== url || cfg.hookv !== 2) {
    await tg(cfg.token, 'deleteWebhook', {});
    const up = await tg(cfg.token, 'getUpdates', { limit: 100, allowed_updates: ['message', 'callback_query'] });
    for (const u of up.result || []) await tgHandle(cfg, u.message);
    const w = await tg(cfg.token, 'setWebhook', { url, secret_token: await hookSecret(cfg.token), allowed_updates: ['message', 'callback_query'], drop_pending_updates: true });
    if (w.ok) { cfg.hook = url; cfg.hookv = 2; }
  }
  await saveCfg(db, cfg);
  return { ok: true };
}

const tgPublic = c => ({ ulangan: !!c.token, bot: c.bot || '', subs: (c.subs || []).map(x => x.name + (x.user ? ' (@' + x.user + ')' : '')) });

// Telegram'ga fayl (multipart). Bir marta yuklangan fayl keyingi qabul qiluvchilarga file_id bilan yuboriladi.
async function tgFile(token, method, fields, field, blob, name) {
  const fd = new FormData();
  for (const [k, v] of Object.entries(fields)) if (v != null) fd.append(k, typeof v === 'object' ? JSON.stringify(v) : String(v));
  if (blob) fd.append(field, blob, name);
  try { const r = await fetch(`https://api.telegram.org/bot${token}/${method}`, { method: 'POST', body: fd }); return await r.json(); }
  catch (e) { return { ok: false }; }
}
async function mediaBlob(db, key) {
  if (!/^[A-Za-z0-9_-]{16,80}$/.test(key || '')) return null;
  const { results } = await db.prepare('SELECT mime, data FROM media WHERE key = ? ORDER BY idx').bind(key).all();
  if (!results.length) return null;
  return new Blob(results.map(r => new Uint8Array(r.data)), { type: results[0].mime || 'application/octet-stream' });
}
const extOf = t => (/png/.test(t) ? 'png' : /webp/.test(t) ? 'webp' : /mp4|m4a|aac/.test(t) ? 'm4a' : /ogg/.test(t) ? 'ogg' : /mpeg|mp3/.test(t) ? 'mp3' : /webm/.test(t) ? 'webm' : 'jpg');
const fmtMinSec = s => { s = Math.max(0, Math.round(s || 0)); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return h ? `${h} soat ${m} daq` : `${m} daq ${s % 60} s`; };
const hm = t => new Date(t + 5 * 3600e3).toISOString().slice(11, 16);
// Tashrif hisoboti: vaqt, natija, izoh, raqobatchilar, keyingi tashrif
const som = n => Math.round(+n || 0).toLocaleString('ru-RU').replace(/\u00a0/g, ' ') + ' so‘m';
function visitMsg(v, cl, noTitle) {
  if (!v) return '';
  const L = noTitle ? [''] : ['', '📋 <b>Tashrif hisoboti</b>'];
  if (+v.payment > 0) L.push(`💵 <b>Olingan to‘lov: ${som(v.payment)}</b>`);
  if (cl && +cl.debt > 0) L.push(`⚠️ Qolgan qarz: ${som(cl.debt)}`);
  if (v.start && v.end) L.push(`⏱ ${hm(v.start)}–${hm(v.end)} (${fmtMinSec(v.durationSec ?? (v.end - v.start) / 1000)})`);
  if (v.result) L.push(`✅ Natija: ${tgEsc(v.result)}`);
  if (v.rating) L.push(`⭐ Baho: ${'★'.repeat(Math.min(5, v.rating))}${'☆'.repeat(Math.max(0, 5 - v.rating))}`);
  if (v.note) L.push(`💬 Agent izohi: ${tgEsc(v.note)}`);
  if (Array.isArray(v.competitors) && v.competitors.length) L.push(`🏷 Raqobatchilar: ${tgEsc(v.competitors.join(', '))}`);
  if (v.competitorNote) L.push(`   ${tgEsc(v.competitorNote)}`);
  if (v.complaint) L.push(`⚠️ Shikoyat: ${tgEsc(v.complaint)}`);
  if (v.distance != null && isFinite(v.distance)) L.push(`📍 Do‘kondan masofa: ${v.distance < 1000 ? Math.round(v.distance) + ' m' : (v.distance / 1000).toFixed(1) + ' km'}${v.real === false ? ' (GPS aniq emas)' : ''}`);
  if (v.nextVisit) L.push(`📅 Keyingi tashrif: ${typeof v.nextVisit === 'number' ? new Date(v.nextVisit + 5 * 3600e3).toISOString().slice(0, 10).split('-').reverse().join('.') : tgEsc(v.nextVisit)}`);
  L.push(`📷 Rasm: ${(v.photos || []).length} ta · 🎙 Audio izoh: ${(v.audios || []).length} ta`);
  return L.join('\n');
}

// --- Audio: brauzer (Chrome/Android) yozgan WebM/Opus → Telegram ovozli xabari uchun OGG/Opus (qayta kodlamasdan, faqat konteyner) ---
const CRC_T = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let r = i << 24; for (let j = 0; j < 8; j++) r = r & 0x80000000 ? (r << 1) ^ 0x04C11DB7 : r << 1; t[i] = r >>> 0; } return t; })();
function oggCrc(b) { let c = 0; for (let i = 0; i < b.length; i++) c = ((c << 8) ^ CRC_T[((c >>> 24) ^ b[i]) & 255]) >>> 0; return c; }
function opusSamples(p) {
  if (!p.length) return 0;
  const toc = p[0], cfg = toc >> 3, c = toc & 3;
  const dur = cfg < 12 ? [480, 960, 1920, 2880][cfg & 3] : cfg < 16 ? [480, 960][cfg & 1] : [120, 240, 480, 960][cfg & 3];
  const n = c === 0 ? 1 : c < 3 ? 2 : (p[1] || 0) & 63;
  return n * dur;
}
function webmToOgg(buf) {
  const u = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  const MASTER = new Set([0x1A45DFA3, 0x18538067, 0x1F43B675, 0x1654AE6B, 0xAE, 0xA0, 0xE1]);
  const vint = (i, keep) => { const b = u[i]; if (b === undefined || b === 0) return null; let len = 1, m = 0x80; while (!(b & m)) { m >>= 1; len++; } if (len > 8) return null;
    let v = keep ? b : b & (m - 1), allOnes = (b & (m - 1)) === m - 1; for (let k = 1; k < len; k++) { v = v * 256 + u[i + k]; if (u[i + k] !== 255) allOnes = false; } return { v, len, unknown: !keep && allOnes }; };
  let i = 0, head = null, channels = 1; const packets = [];
  while (i < u.length) {
    const id = vint(i, true); if (!id) break; const sz = vint(i + id.len, false); if (!sz) break;
    const start = i + id.len + sz.len;
    if (MASTER.has(id.v)) { i = start; continue; }
    const end = sz.unknown ? u.length : Math.min(u.length, start + sz.v);
    if (id.v === 0x63A2) head = u.slice(start, end);
    else if (id.v === 0x9F) { let v = 0; for (let k = start; k < end; k++) v = v * 256 + u[k]; channels = v || 1; }
    else if (id.v === 0xA3 || id.v === 0xA1) {
      const tn = vint(start, false); if (tn) { const fl = u[start + tn.len + 2]; if (!(fl & 0x06)) packets.push(u.slice(start + tn.len + 3, end)); }
    }
    i = end;
  }
  if (!packets.length) return null;
  if (!head || String.fromCharCode(...head.slice(0, 8)) !== 'OpusHead') {
    head = new Uint8Array(19); head.set([79, 112, 117, 115, 72, 101, 97, 100, 1, channels]); new DataView(head.buffer).setUint32(12, 48000, true);
  }
  const tags = new Uint8Array([...'OpusTags'].map(c => c.charCodeAt(0)).concat([5, 0, 0, 0, 69, 108, 99, 104, 105, 0, 0, 0, 0]));
  const serial = (Math.random() * 2 ** 32) >>> 0; const pages = []; let seq = 0;
  const page = (pk, granule, type) => {
    const lace = []; for (const p of pk) { let n = p.length; while (n >= 255) { lace.push(255); n -= 255; } lace.push(n); }
    const data = pk.reduce((s, p) => s + p.length, 0), out = new Uint8Array(27 + lace.length + data), dv = new DataView(out.buffer);
    out.set([79, 103, 103, 83, 0, type]); dv.setUint32(6, granule % 2 ** 32, true); dv.setUint32(10, Math.floor(granule / 2 ** 32), true);
    dv.setUint32(14, serial, true); dv.setUint32(18, seq++, true); out[26] = lace.length; out.set(lace, 27);
    let o = 27 + lace.length; for (const p of pk) { out.set(p, o); o += p.length; }
    dv.setUint32(22, oggCrc(out), true); pages.push(out);
  };
  page([head], 0, 2); page([tags], 0, 0);
  let gran = 0, cur = [], segs = 0;
  packets.forEach((p, k) => {
    const ls = Math.floor(p.length / 255) + 1;
    if (cur.length && segs + ls > 255) { page(cur, gran, 0); cur = []; segs = 0; }
    cur.push(p); segs += ls; gran += opusSamples(p);
    if (k === packets.length - 1) page(cur, gran, 4);
    else if (cur.length >= 50) { page(cur, gran, 0); cur = []; segs = 0; }
  });
  const tot = pages.reduce((s, p) => s + p.length, 0), res = new Uint8Array(tot); let o = 0;
  for (const p of pages) { res.set(p, o); o += p.length; }
  return res;
}

async function getDoc(db, kind, id) {
  if (!id) return null;
  const r = await db.prepare('SELECT data FROM docs WHERE kind = ? AND id = ? AND deleted = 0').bind(kind, String(id)).first();
  return r ? JSON.parse(r.data) : null;
}
// Matnni 4096 belgi chegarasiga qarab bo'lib, hamma qabul qiluvchiga yuboradi
async function tgText(cfg, to, text) {
  const parts = [''];
  for (const line of text.split('\n')) {
    if ((parts[parts.length - 1] + line).length > 3800) parts.push('');
    parts[parts.length - 1] += (parts[parts.length - 1] ? '\n' : '') + line;
  }
  let n = 0;
  for (const s of to) for (const part of parts) {
    const r = await tg(cfg.token, 'sendMessage', { chat_id: s.id, text: part, parse_mode: 'HTML', disable_web_page_preview: true });
    if (r.ok) n++;
  }
  return n;
}
// Tashrif rasmlari (albom) va audio izohlari (ovozli xabar)
async function tgVisitMedia(db, cfg, to, v, shop) {
  const cap = `🏪 ${shop || 'Do‘kon'} — tashrif`;
  const photos = (v.photos || []).slice(0, 10);
  let ids = null;
  for (const s of to) {
    if (!photos.length) break;
    if (ids) { await tg(cfg.token, 'sendMediaGroup', { chat_id: s.id, media: ids.map((id, i) => ({ type: 'photo', media: id, ...(i ? {} : { caption: cap }) })) }); continue; }
    const fd = {}; const media = [];
    for (const [i, k] of photos.entries()) { const b = await mediaBlob(db, k); if (b) { media.push({ type: 'photo', media: 'attach://p' + i, ...(media.length ? {} : { caption: cap }) }); fd['p' + i] = b; } }
    if (!media.length) break;
    const f = new FormData(); f.append('chat_id', String(s.id)); f.append('media', JSON.stringify(media));
    for (const [k, b] of Object.entries(fd)) f.append(k, b, k + '.' + extOf(b.type));
    try {
      const r = await (await fetch(`https://api.telegram.org/bot${cfg.token}/sendMediaGroup`, { method: 'POST', body: f })).json();
      if (r.ok) ids = r.result.map(x => x.photo.at(-1).file_id);
    } catch (e) {}
  }
  for (const [i, a] of (v.audios || []).slice(0, 5).entries()) {
    let b = await mediaBlob(db, a.key); if (!b) continue;
    if (/webm/.test(b.type)) { try { const ogg = webmToOgg(new Uint8Array(await b.arrayBuffer())); if (ogg) b = new Blob([ogg], { type: 'audio/ogg' }); } catch (e) {} }
    const capA = `🎙 ${shop || 'Do‘kon'} — audio izoh${(v.audios.length > 1) ? ' ' + (i + 1) : ''}`;
    let fid = null, kind = null;
    for (const s of to) {
      if (fid) { await tg(cfg.token, kind === 'voice' ? 'sendVoice' : kind === 'audio' ? 'sendAudio' : 'sendDocument', { chat_id: s.id, [kind]: fid, caption: capA }); continue; }
      let r = await tgFile(cfg.token, 'sendVoice', { chat_id: s.id, caption: capA, duration: a.sec ? Math.round(a.sec) : null }, 'voice', b, 'izoh.' + extOf(b.type));
      if (r.ok && r.result.voice) { fid = r.result.voice.file_id; kind = 'voice'; continue; }
      if (r.ok && r.result.audio) { fid = r.result.audio.file_id; kind = 'audio'; continue; }
      if (r.ok) continue;
      r = await tgFile(cfg.token, 'sendDocument', { chat_id: s.id, caption: capA }, 'document', b, 'audio-izoh.' + extOf(b.type));
      if (r.ok && r.result.document) { fid = r.result.document.file_id; kind = 'document'; }
    }
  }
}
const tgTo = cfg => (cfg?.token && cfg.subs) || [];

// --- Zakaz bosqichlari: botdagi tugmalar va ilovada bir xil ---
const STAGES = [['handed', '📤', 'Yuborildi'], ['accepted', '✅', 'Qabul qilindi'], ['processing', '⚙️', 'Tayyorlanmoqda'], ['shipping', '🚚', 'Yo‘lda'], ['delivered', '🏁', 'Yetib bordi']];
const ST_ALL = new Set([...STAGES.map(x => x[0]), 'cancelled']);
const stName = k => k === 'cancelled' ? '❌ Bekor qilindi' : (STAGES.find(x => x[0] === k) || ['', '', k]).slice(1).join(' ');
const tme = t => { const d = new Date(t + 5 * 3600e3).toISOString(); return d.slice(8, 10) + '.' + d.slice(5, 7) + ' ' + d.slice(11, 16); };
function statusMsg(o) {
  const cur = o.status, ci = STAGES.findIndex(x => x[0] === cur), H = o.history || [];
  const when = k => { const h = [...H].reverse().find(x => x.s === k); return h ? ` — ${tme(h.at)}${h.by ? ' · ' + tgEsc(h.by) : ''}` : ''; };
  const lines = STAGES.map(([k, e, t], i) => cur === 'cancelled' ? `▫️ ${t}${when(k)}` : i < ci ? `✔️ ${t}${when(k)}` : i === ci ? `${e} <b>${t}</b>${when(k)}` : `▫️ ${t}`);
  if (cur === 'cancelled') lines.push(`❌ <b>Bekor qilindi</b>${when('cancelled')}`);
  return `📦 <b>Zakaz holati</b> — ${tgEsc(o.clientName || 'Do‘kon')}\n🚶 ${tgEsc(o.agentName || '')}\n\n${lines.join('\n')}\n\n<i>Holatni o‘zgartirish uchun tugmani bosing</i>`;
}
function statusKb(id, cur) {
  const b = (k, t) => ({ text: (k === cur ? '● ' : '') + t, callback_data: `os:${id}:${k}` });
  const s = STAGES.slice(1);
  return { inline_keyboard: [[b(s[0][0], s[0][1] + ' ' + s[0][2]), b(s[1][0], s[1][1] + ' ' + s[1][2])], [b(s[2][0], s[2][1] + ' ' + s[2][2]), b(s[3][0], s[3][1] + ' ' + s[3][2])], [b('cancelled', '❌ Bekor qilish')]] };
}
// Bot xabarlaridagi holat kartasini yangilaydi (barcha qabul qiluvchilarda)
async function tgRefreshStatus(cfg, id, o) {
  if (!cfg?.token) return;
  for (const [chat, mid] of o.tgMsgs || []) await tg(cfg.token, 'editMessageText', { chat_id: chat, message_id: mid, text: statusMsg(o), parse_mode: 'HTML', reply_markup: statusKb(id, o.status) });
}
// Botdagi tugma bosildi: zakaz holatini o'zgartiradi
async function tgCallback(db, cfg, q) {
  const ans = text => tg(cfg.token, 'answerCallbackQuery', { callback_query_id: q.id, text });
  const m = /^os:([A-Za-z0-9_-]{1,60}):([a-z]+)$/.exec(q.data || '');
  if (!m || !ST_ALL.has(m[2])) return ans('Noma’lum tugma');
  const sub = (cfg.subs || []).find(x => x.id === q.from?.id);
  if (!sub) return ans('Sizga ruxsat yo‘q. Avval botga /start yuboring');
  const r = await db.prepare("SELECT data FROM docs WHERE kind = 'order' AND id = ? AND deleted = 0").bind(m[1]).first();
  if (!r) return ans('Zakaz topilmadi (o‘chirilgan bo‘lishi mumkin)');
  const o = JSON.parse(r.data);
  if (o.status === m[2]) { await tgRefreshStatus(cfg, m[1], o); return ans('Holat allaqachon: ' + stName(m[2])); }
  const now = Date.now(), by = [q.from.first_name, q.from.last_name].filter(Boolean).join(' ') || sub.name || 'Telegram';
  o.status = m[2]; o.statusAt = now; o.history = [...(o.history || []), { s: m[2], at: now, by }];
  if (m[2] === 'accepted' && !o.acceptedAt) { o.acceptedAt = now; o.acceptedBy = by; }
  await db.prepare("UPDATE docs SET data = ?, updated = ? WHERE kind = 'order' AND id = ?").bind(JSON.stringify(o), now, m[1]).run();
  await tgRefreshStatus(cfg, m[1], o);
  return ans(stName(m[2]));
}

async function sendOrders(db, list, agent) {
  const cfg = await tgCfg(db), to = tgTo(cfg);
  if (!to.length) return 0;
  let n = 0;
  for (const o of list) {
    const v = await getDoc(db, 'visit', o.visitId), cl = await getDoc(db, 'client', o.clientId);
    n += await tgText(cfg, to, orderMsg(o, agent) + visitMsg(v, cl));
    if (v) await tgVisitMedia(db, cfg, to, v, o.clientName);
    if (!o.id) continue;
    // Eng pastida: holat kartasi va bosqich tugmalari
    const msgs = [];
    for (const s of to) {
      const r = await tg(cfg.token, 'sendMessage', { chat_id: s.id, text: statusMsg(o), parse_mode: 'HTML', reply_markup: statusKb(o.id, o.status) });
      if (r.ok) msgs.push([s.id, r.result.message_id]);
    }
    if (msgs.length) {
      const cur = await db.prepare("SELECT data FROM docs WHERE kind = 'order' AND id = ?").bind(o.id).first();
      if (cur) { const d = JSON.parse(cur.data); d.tgMsgs = msgs; await db.prepare("UPDATE docs SET data = ? WHERE kind = 'order' AND id = ?").bind(JSON.stringify(d), o.id).run(); }
    }
  }
  return n;
}
// Zakazsiz tashrif (masalan faqat to'lov olingan yoki izoh qoldirilgan) — tugatilganda darhol yuboriladi
async function sendVisits(db, list, agent) {
  const cfg = await tgCfg(db), to = tgTo(cfg);
  if (!to.length) return 0;
  let n = 0;
  for (const v of list) {
    const cl = await getDoc(db, 'client', v.clientId);
    const dt = new Date((v.end || Date.now()) + 5 * 3600e3).toISOString().slice(0, 16).replace('T', ' ');
    const head = `${+v.payment > 0 ? '💵' : '📋'} <b>Tashrif${+v.payment > 0 ? ' — to‘lov olindi' : ' (zakazsiz)'}</b> — ${tgEsc(dt)}\n🏪 <b>${tgEsc(cl?.name || v.clientName || 'Do‘kon')}</b>` +
      (cl?.address ? `\n📍 ${tgEsc(cl.address)}` : '') + (cl?.phone && cl.phone !== '—' ? `\n📞 ${tgEsc(cl.phone)}` : '') + `\n🚶 Agent: ${tgEsc(v.agentName || agent || '')}`;
    n += await tgText(cfg, to, head + visitMsg(v, cl, true));
    await tgVisitMedia(db, cfg, to, v, cl?.name || v.clientName);
  }
  return n;
}

async function auth(req, db) {
  const h = req.headers.get('authorization') || '';
  const token = h.startsWith('Bearer ') ? h.slice(7) : '';
  if (!token) return null;
  return db.prepare('SELECT u.id, u.name, u.role FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ? AND u.active = 1').bind(token).first();
}

async function handleApi(req, env, path) {
  const db = env.DB;
  await init(db);
  const m = req.method;

  // --- Kirish ---
  if (path === '/api/users' && m === 'GET') {
    const { results } = await db.prepare('SELECT id, name, role FROM users WHERE active = 1 ORDER BY role DESC, name').all();
    return json({ users: results, setup: results.length === 0 && !(await db.prepare('SELECT 1 FROM users LIMIT 1').first()) });
  }
  if (path === '/api/setup' && m === 'POST') {
    // Birinchi ishga tushirish: rahbar akkaunti (faqat bitta ham foydalanuvchi bo'lmasa)
    if (await db.prepare('SELECT 1 FROM users LIMIT 1').first()) return err('Tizim allaqachon sozlangan', 409);
    const b = await req.json();
    const name = cleanName(b.name);
    if (!name || !validCode(b.pin)) return err('Ism va 6–12 xonali boshliq kodi kerak');
    const id = 'u' + rid(6);
    await db.prepare('INSERT INTO users (id, name, role, pin_hash, created) VALUES (?, ?, ?, ?, ?)').bind(id, name, 'manager', await hashPin(id, b.pin), Date.now()).run();
    const token = rid(24);
    await db.prepare('INSERT INTO sessions (token, user_id, created) VALUES (?, ?, ?)').bind(token, id, Date.now()).run();
    return json({ token, user: { id, name, role: 'manager' } });
  }
  if (path === '/api/register' && m === 'POST') {
    // Agent o'zi ro'yxatdan o'tadi -> boshliq tasdiqlaguncha kira olmaydi
    if (await tooMany(req, db)) return err('Juda ko‘p urinish. 15 daqiqadan keyin qayta urining', 429);
    const b = await req.json();
    const name = cleanName(b.name), phone = String(b.phone || '').replace(/[^\d+ ]/g, '').slice(0, 20);
    if (!name || !validPin(b.pin)) return err('Ism va 4–8 xonali PIN kerak');
    const pend = await db.prepare('SELECT COUNT(*) AS n FROM users WHERE pending = 1').first();
    if (pend.n >= 30) return err('Tasdiqlanmagan so‘rovlar juda ko‘p. Boshliqqa murojaat qiling', 429);
    const id = 'u' + rid(6);
    await db.prepare('INSERT INTO users (id, name, role, pin_hash, active, pending, phone, created) VALUES (?, ?, ?, ?, 0, 1, ?, ?)').bind(id, name, 'agent', await hashPin(id, b.pin), phone, Date.now()).run();
    return json({ ok: true, pending: true });
  }
  if (path === '/api/login' && m === 'POST') {
    if (await tooMany(req, db)) return err('Juda ko‘p urinish. 15 daqiqadan keyin qayta urining', 429);
    const b = await req.json();
    const u = await db.prepare("SELECT id, name, role, pin_hash FROM users WHERE id = ? AND active = 1 AND role = 'agent'").bind(String(b.userId || '')).first();
    if (!u && b.name) {
      const pu = await db.prepare("SELECT id, pin_hash FROM users WHERE pending = 1 AND name = ? COLLATE NOCASE").bind(cleanName(b.name)).first();
      if (pu && validPin(b.pin) && (await hashPin(pu.id, b.pin)) === pu.pin_hash) return err('Boshliq hali tasdiqlamagan. Tasdiqlangach kira olasiz', 403);
    }
    if (!u || !validPin(b.pin) || (await hashPin(u.id, b.pin)) !== u.pin_hash) { await failed(req, db); return err('PIN noto‘g‘ri', 401); }
    return json({ token: await newSession(db, u.id), user: { id: u.id, name: u.name, role: u.role } });
  }
  if (path === '/api/login-code' && m === 'POST') {
    // Boshliq paneli: faqat kod bilan kirish
    if (await tooMany(req, db)) return err('Juda ko‘p urinish. 15 daqiqadan keyin qayta urining', 429);
    const b = await req.json();
    if (typeof b.code === 'string' && /^\d{4,12}$/.test(b.code)) {   // eski 4–8 xonali kodlar ham ishlaydi
      const { results } = await db.prepare("SELECT id, name, role, pin_hash FROM users WHERE active = 1 AND role = 'manager'").all();
      for (const u of results) if ((await hashPin(u.id, b.code)) === u.pin_hash) return json({ token: await newSession(db, u.id), user: { id: u.id, name: u.name, role: u.role } });
    }
    await failed(req, db);
    return err('Kod noto‘g‘ri', 401);
  }

  // --- Media (rasm, audio): kalit tasodifiy va uzun, o'qish ochiq ---
  const mm = path.match(/^\/api\/media\/([A-Za-z0-9_-]{16,80})$/);
  if (mm && m === 'GET') {
    const { results } = await db.prepare('SELECT mime, data FROM media WHERE key = ? ORDER BY idx').bind(mm[1]).all();
    if (!results.length) return new Response('Topilmadi', { status: 404 });
    const parts = results.map(r => new Uint8Array(r.data));
    const total = parts.reduce((s, p) => s + p.length, 0); const out = new Uint8Array(total); let o = 0;
    for (const p of parts) { out.set(p, o); o += p.length; }
    return new Response(out, { headers: { 'content-type': results[0].mime || 'application/octet-stream', 'cache-control': 'public, max-age=31536000, immutable' } });
  }

  if (path === '/api/tghook' && m === 'POST') {
    const cfg = await tgCfg(db);
    if (!cfg?.token || req.headers.get('x-telegram-bot-api-secret-token') !== (await hookSecret(cfg.token))) return err('Ruxsat yo‘q', 403);
    const u = await req.json().catch(() => ({}));
    if (u.callback_query) { try { await tgCallback(db, cfg, u.callback_query); } catch (e) {} return json({ ok: true }); }
    if (await tgHandle(cfg, u.message)) await saveCfg(db, cfg);
    return json({ ok: true });
  }
  if (path === '/api/v1' || path.startsWith('/api/v1/')) return handleV1(req, db, path);
  const me = await auth(req, db);
  if (!me) return err('Kirish talab qilinadi', 401);

  // --- AI agent API kalitlari (faqat boshliq) ---
  if (path === '/api/keys' || path.startsWith('/api/keys/')) {
    if (me.role !== 'manager') return err('Faqat boshliq', 403);
    if (path === '/api/keys' && m === 'GET') {
      const { results } = await db.prepare('SELECT id, name, prefix, scope, created, created_by, last_used, uses, revoked FROM api_keys ORDER BY revoked, created DESC').all();
      return json({ keys: results });
    }
    if (path === '/api/keys' && m === 'POST') {
      const b = await req.json();
      const name = String(b.name || '').trim().slice(0, 60); if (!name) return err('Kalit nomini kiriting');
      const n = await db.prepare('SELECT COUNT(*) AS n FROM api_keys WHERE revoked = 0').first(); if (n.n >= 20) return err('Faol kalitlar 20 tadan oshmasin — keraksizini bekor qiling');
      const key = 'elchi_' + rid(20), id = 'k' + rid(6), scope = b.scope === 'write' ? 'write' : 'read';
      await db.prepare('INSERT INTO api_keys (id, name, prefix, hash, scope, created, created_by) VALUES (?, ?, ?, ?, ?, ?, ?)').bind(id, name, key.slice(0, 12), await sha256hex(key), scope, Date.now(), me.name).run();
      return json({ ok: true, id, key, scope, name });
    }
    const km = path.match(/^\/api\/keys\/(k[0-9a-f]{12})$/);
    if (km && m === 'DELETE') { await db.prepare('UPDATE api_keys SET revoked = 1 WHERE id = ?').bind(km[1]).run(); return json({ ok: true }); }
    return err('Topilmadi', 404);
  }

  if (mm && m === 'PUT') {
    const buf = new Uint8Array(await req.arrayBuffer());
    if (!buf.length || buf.length > MAX_MEDIA) return err('Fayl hajmi noto‘g‘ri');
    if (await db.prepare('SELECT 1 FROM media WHERE key = ? LIMIT 1').bind(mm[1]).first()) return json({ ok: true });
    const mime = (req.headers.get('content-type') || 'application/octet-stream').slice(0, 80);
    const st = [];
    for (let i = 0, k = 0; i < buf.length; i += CHUNK, k++) st.push(db.prepare('INSERT INTO media (key, idx, mime, data, created) VALUES (?, ?, ?, ?, ?)').bind(mm[1], k, mime, buf.slice(i, i + CHUNK), Date.now()));
    await db.batch(st);
    return json({ ok: true });
  }

  if (path === '/api/me' && m === 'GET') return json({ user: me });
  if (path === '/api/settings' && m === 'PUT') {
    // Faqat boshliq: xarita provayderi va API kaliti (kalit brauzerda xarita plitkalari uchun ishlatiladi)
    if (me.role !== 'manager') return err('Faqat boshliq', 403);
    const b = await req.json();
    const prov = ['osm', 'maptiler', 'stadia', 'mapbox', 'carto'].includes(b.provider) ? b.provider : 'osm';
    const key = String(b.key || '').trim().slice(0, 300);
    if (prov !== 'osm' && !/^[A-Za-z0-9._\-]+$/.test(key)) return err('API kalit noto‘g‘ri ko‘rinishda');
    await db.prepare('INSERT INTO settings (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v').bind('map', JSON.stringify({ provider: prov, key: prov === 'osm' ? '' : key, at: Date.now() })).run();
    return json({ ok: true });
  }
  if (path === '/api/tgbot' && m === 'POST') {
    // Boshliq: @BotFather tokeni. Zakazlar botga /start bosgan shaxsiy profillarga yuboriladi.
    if (me.role !== 'manager') return err('Faqat boshliq', 403);
    const b = await req.json();
    const cur = (await tgCfg(db)) || {};
    if (b.remove) { if (cur.token) await tg(cur.token, 'deleteWebhook', {}); await db.prepare("DELETE FROM settings WHERE k = 'tgbot'").run(); return json({ ok: true }); }
    const token = String(b.token || cur.token || '').trim();
    if (!/^\d{6,12}:[A-Za-z0-9_-]{30,50}$/.test(token)) return err('Bot tokeni noto‘g‘ri (@BotFather bergan: 123456:ABC…)');
    const cfg = token === cur.token ? { ...cur, bot: '', hook: '' } : { token, subs: [] };
    const r = await tgSetup(db, cfg, new URL(req.url).origin);
    if (r.error) return err('Telegram tokenni qabul qilmadi: ' + r.error);
    return json({ ok: true, ...tgPublic(cfg) });
  }
  if (path === '/api/logout' && m === 'POST') {
    await db.prepare('DELETE FROM sessions WHERE token = ?').bind((req.headers.get('authorization') || '').slice(7)).run();
    return json({ ok: true });
  }

  // --- Sinxronlash ---
  if (path === '/api/sync' && m === 'GET') {
    const since = Number(new URL(req.url).searchParams.get('since') || 0);
    const now = Date.now();
    const { results: docs } = await db.prepare('SELECT kind, id, data, user_id, updated, deleted FROM docs WHERE updated > ? ORDER BY updated LIMIT 5000').bind(since).all();
    const { results: users } = await db.prepare('SELECT id, name, role, active, pending, phone FROM users ORDER BY name').all();
    const { results: pings } = await db.prepare('SELECT * FROM pings').all();
    const { results: st } = await db.prepare('SELECT k, v FROM settings').all();
    const settings = Object.fromEntries(st.map(r => [r.k, JSON.parse(r.v)]));
    if (settings.tgbot?.token && (!settings.tgbot.hook || !settings.tgbot.bot || settings.tgbot.hookv !== 2) && !(settings.tgbot.tried > now - 60000)) {
      // Token bazaga qo'yilgan, bot hali sozlanmagan — ilova sinxronlanganda bir urinish (daqiqada 1)
      settings.tgbot.tried = now;
      await tgSetup(db, settings.tgbot, new URL(req.url).origin);
    }
    if (settings.tgbot) settings.tgbot = tgPublic(settings.tgbot);
    const more = docs.length === 5000;
    return json({ docs: docs.map(d => ({ ...d, data: JSON.parse(d.data) })), users, pings, now: more ? docs[docs.length - 1].updated : now, more, me, settings });
  }
  if (path === '/api/docs' && m === 'POST') {
    const list = await req.json();
    if (!Array.isArray(list) || list.length > 200) return err('Noto‘g‘ri so‘rov');
    const now = Date.now(); const st = []; const out = []; const handed = []; const visitsNew = []; const stChanged = [];
    for (const d of list) {
      if (!d || !KINDS.has(d.kind) || typeof d.id !== 'string' || d.id.length > 80) return err('Noto‘g‘ri hujjat');
      // Agent yangi mahsulot/bo'lim qo'sha oladi (o'zi qo'shganini o'zgartiradi); asosiy katalogni faqat rahbar
      if ((d.kind === 'product' || d.kind === 'brand') && me.role !== 'manager' && !new RegExp('^' + d.kind[0] + '[0-9a-f]{24}$').test(d.id)) return err('Katalogni faqat rahbar o‘zgartiradi', 403);
      let obj = d.data || {};
      if (d.kind === 'order' && !d.deleted) {
        const ex = await db.prepare('SELECT data FROM docs WHERE kind = ? AND id = ?').bind(d.kind, d.id).first();
        const old = ex ? JSON.parse(ex.data) : {};
        // Holat tarixi va bot xabarlari serverda yuritiladi (eski nusxa ustidan yozib yubormasin)
        obj = { ...obj, history: old.history || [] };
        if (old.tgMsgs) obj.tgMsgs = old.tgMsgs;
        // Agent faqat «Yuborildi» qila oladi; keyingi bosqichlar — boshliq yoki bot. Yuborilgan zakaz holatini agent nusxasi qaytarmaydi.
        if (me.role !== 'manager' && (ST_ALL.has(old.status) || (obj.status !== 'handed' && ST_ALL.has(obj.status))))
          obj = { ...obj, status: old.status || 'new', statusAt: old.statusAt, acceptedAt: old.acceptedAt, acceptedBy: old.acceptedBy, handedAt: old.handedAt || obj.handedAt };
        if (old.status !== obj.status && obj.status !== 'draft' && obj.status !== 'new') {
          obj.history = [...obj.history, { s: obj.status, at: now, by: me.name }]; obj.statusAt = now;
          if (obj.status === 'handed' && !ST_ALL.has(old.status)) handed.push({ ...obj, id: d.id });
          else if (obj.tgMsgs) stChanged.push([d.id, obj]);
        }
      }
      const data = JSON.stringify(obj);
      if (data.length > 200000) return err('Hujjat juda katta');
      // Agent faqat o'z hujjatini o'zgartiradi (mijozlar umumiy); rahbar hammasini
      if (me.role !== 'manager' && d.kind !== 'client') {
        const ex = await db.prepare('SELECT user_id FROM docs WHERE kind = ? AND id = ?').bind(d.kind, d.id).first();
        if (ex && ex.user_id && ex.user_id !== me.id) return err('Bu hujjat boshqa agentniki', 403);
      }
      if (d.kind === 'visit' && !d.deleted && d.data && d.data.end && !d.data.orderId) {
        const ex = await db.prepare('SELECT 1 FROM docs WHERE kind = ? AND id = ?').bind(d.kind, d.id).first();
        if (!ex) visitsNew.push(d.data);
      }
      if (d.deleted && d.kind === 'client' && me.role !== 'manager') {
        const ex = await db.prepare('SELECT user_id FROM docs WHERE kind = ? AND id = ?').bind(d.kind, d.id).first();
        if (ex && ex.user_id !== me.id) return err('Bu do‘konni faqat qo‘shgan agent yoki boshliq o‘chiradi', 403);
      }
      st.push(db.prepare(`INSERT INTO docs (kind, id, data, user_id, updated, deleted) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(kind, id) DO UPDATE SET data = excluded.data, updated = excluded.updated, deleted = excluded.deleted`).bind(d.kind, d.id, data, me.id, now, d.deleted ? 1 : 0));
      out.push({ kind: d.kind, id: d.id, updated: now });
    }
    if (st.length) await db.batch(st);
    let tgSent = 0;
    if (handed.length) { try { tgSent = await sendOrders(db, handed, me.name); } catch (e) {} }
    if (visitsNew.length) { try { tgSent += await sendVisits(db, visitsNew, me.name); } catch (e) {} }
    if (stChanged.length) { try { const cfg = await tgCfg(db); for (const [id, o] of stChanged) await tgRefreshStatus(cfg, id, o); } catch (e) {} }
    return json({ ok: true, saved: out, now, tgSent });
  }
  if (path === '/api/ping' && m === 'POST') {
    const b = await req.json();
    const num = v => (typeof v === 'number' && isFinite(v) ? v : null);
    await db.prepare(`INSERT INTO pings (user_id, lat, lng, acc, at, active_client, active_since) VALUES (?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(user_id) DO UPDATE SET lat = COALESCE(excluded.lat, lat), lng = COALESCE(excluded.lng, lng), acc = excluded.acc, at = excluded.at, active_client = excluded.active_client, active_since = excluded.active_since`)
      .bind(me.id, num(b.lat), num(b.lng), num(b.acc), Date.now(), b.activeClient ? String(b.activeClient).slice(0, 80) : null, num(b.activeSince)).run();
    return json({ ok: true });
  }

  // --- Foydalanuvchilar (faqat rahbar) ---
  if (path === '/api/users' && m === 'POST') {
    if (me.role !== 'manager') return err('Faqat rahbar', 403);
    const b = await req.json();
    const name = cleanName(b.name), role = b.role === 'manager' ? 'manager' : 'agent';
    if (!name || !pinOk(role, b.pin)) return err(role === 'manager' ? 'Boshliq uchun 6–12 xonali kod kerak' : 'Ism va 4–8 xonali PIN kerak');
    const id = 'u' + rid(6);
    await db.prepare('INSERT INTO users (id, name, role, pin_hash, created) VALUES (?, ?, ?, ?, ?)').bind(id, name, role, await hashPin(id, b.pin), Date.now()).run();
    return json({ user: { id, name, role } });
  }
  const um = path.match(/^\/api\/users\/(u[a-f0-9]{12})$/);
  if (um && m === 'PUT') {
    if (me.role !== 'manager') return err('Faqat rahbar', 403);
    const b = await req.json();
    if (b.pin !== undefined) {
      const t = await db.prepare('SELECT role FROM users WHERE id = ?').bind(um[1]).first();
      if (!t || !pinOk(t.role, b.pin)) return err(t?.role === 'manager' ? '6–12 xonali kod kerak' : '4–8 xonali PIN kerak');
      await db.prepare('UPDATE users SET pin_hash = ? WHERE id = ?').bind(await hashPin(um[1], b.pin), um[1]).run();
      await db.prepare('DELETE FROM sessions WHERE user_id = ?').bind(um[1]).run();
    }
    if (b.approve !== undefined) {
      if (b.approve) await db.prepare('UPDATE users SET active = 1, pending = 0 WHERE id = ?').bind(um[1]).run();
      else await db.prepare('DELETE FROM users WHERE id = ? AND pending = 1').bind(um[1]).run();
      return json({ ok: true });
    }
    if (b.active !== undefined) {
      if (um[1] === me.id) return err('O‘zingizni o‘chira olmaysiz');
      await db.prepare('UPDATE users SET active = ? WHERE id = ?').bind(b.active ? 1 : 0, um[1]).run();
      if (!b.active) await db.prepare('DELETE FROM sessions WHERE user_id = ?').bind(um[1]).run();
    }
    if (b.name !== undefined && cleanName(b.name)) await db.prepare('UPDATE users SET name = ? WHERE id = ?').bind(cleanName(b.name), um[1]).run();
    return json({ ok: true });
  }
  return err('Topilmadi', 404);
}

function serveStatic(path, url) {
  if (path === '/boshliq/') return Response.redirect(new URL('/boshliq', url).href, 301);
  if (path === '/boshliq') path = '/index.html';
  if (path === '/demo/') return Response.redirect(new URL('/demo', url).href, 301);
  if (path === '/demo') path = '/index.html';
  if (path.endsWith('/')) path += 'index.html';
  const f = STATIC[path];
  if (!f) return new Response('Topilmadi', { status: 404 });
  const bin = Uint8Array.from(atob(f[1]), c => c.charCodeAt(0));
  return new Response(bin, { headers: {
    'content-type': f[0],
    'cache-control': /\.(jpg|png|webp|woff2)$/.test(path) ? 'public, max-age=604800' : 'no-cache',
    'permissions-policy': 'geolocation=(self), microphone=(self), camera=(self)',
    'x-content-type-options': 'nosniff',
  } });
}

export default {
  async fetch(req, env) {
    const path = new URL(req.url).pathname;
    if (path === '/mcp' || path.startsWith('/mcp/')) {
      try { return await handleMcp(req, env, path); }
      catch (e) { return cjson({ jsonrpc: '2.0', id: null, error: { code: -32603, message: 'Server xatosi: ' + (e && e.message || e) } }, 500); }
    }
    if (path.startsWith('/api/')) {
      try { return await handleApi(req, env, path); }
      catch (e) { return err('Server xatosi: ' + (e && e.message || e), 500); }
    }
    return serveStatic(path, req.url);
  },
};

// ===================== AI agent uchun API (kalit bilan) =====================
// Boshliq panelda kalit yaratadi. Agent (Claude, ChatGPT, n8n, Make, o'z dasturi) shu kalit bilan:
//   REST:  /api/v1/...   (Authorization: Bearer elchi_...)
//   MCP:   /mcp          (Authorization: Bearer ...)  yoki  /mcp/<kalit>  (sarlavha qo'yib bo'lmaydigan ilovalar uchun)
// Kalitning o'zi saqlanmaydi — faqat SHA-256 izi.
const sha256hex = async s => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)))].map(b => b.toString(16).padStart(2, '0')).join('');
const CORS = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'authorization, content-type, mcp-session-id, mcp-protocol-version', 'access-control-allow-methods': 'GET, POST, OPTIONS', 'access-control-expose-headers': 'mcp-session-id' };
const cjson = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...CORS } });
async function keyAuth(db, key) {
  if (!/^elchi_[0-9a-f]{40}$/.test(key || '')) return null;
  const k = await db.prepare('SELECT id, name, scope, last_used FROM api_keys WHERE hash = ? AND revoked = 0').bind(await sha256hex(key)).first();
  if (!k) return null;
  const now = Date.now();
  if (!k.last_used || now - k.last_used > 60000) await db.prepare('UPDATE api_keys SET last_used = ?, uses = uses + 1 WHERE id = ?').bind(now, k.id).run();
  return k;
}
const TZ = 5 * 3600e3;
const isoT = t => t ? new Date(t + TZ).toISOString().slice(0, 16).replace('T', ' ') : null;
const dayOf = t => new Date(t + TZ).toISOString().slice(0, 10);
const dayStart = s => Date.parse(s + 'T00:00:00Z') - TZ;          // 'YYYY-MM-DD' Toshkent vaqtida
const ST_LABEL = { draft: 'Qoralama', new: 'Yangi (yuborilmagan)', handed: 'Yuborildi', accepted: 'Qabul qilindi', processing: 'Tayyorlanmoqda', shipping: 'Yo‘lda', delivered: 'Yetib bordi', cancelled: 'Bekor qilindi' };
async function allDocs(db, kind) {
  const { results } = await db.prepare('SELECT id, data, user_id, updated FROM docs WHERE kind = ? AND deleted = 0').bind(kind).all();
  return results.map(r => ({ ...JSON.parse(r.data), id: r.id, _by: r.user_id, _upd: r.updated }));
}
async function userMap(db) { const { results } = await db.prepare('SELECT id, name, role, active FROM users').all(); return Object.fromEntries(results.map(u => [u.id, u])); }
const lc = s => String(s || '').toLowerCase();
function rangeOf(a) {
  const from = a.from ? dayStart(a.from) : a.days ? Date.now() - a.days * 864e5 : 0;
  const to = a.to ? dayStart(a.to) + 864e5 : Infinity;
  return [from, to];
}
const outOrder = (o, U, origin, full) => ({
  id: o.id, holat: o.status, holat_nomi: ST_LABEL[o.status] || o.status, dokon: o.clientName, dokon_id: o.clientId, manzil: o.clientAddress || '', telefon: o.clientPhone || '',
  agent: o.agentName || U[o._by]?.name || '', sana: isoT(o.date), yuborilgan: isoT(o.handedAt), pozitsiyalar: (o.items || []).length,
  ...(full ? { mahsulotlar: (o.items || []).map(i => ({ nomi: i.name, kod: i.sku || '', brend: i.brand || '', miqdor: i.qty, birlik: i.unit || 'dona', izoh: i.note || '' })), izoh: o.note || '',
    tarix: (o.history || []).map(h => ({ holat: ST_LABEL[h.s] || h.s, vaqt: isoT(h.at), kim: h.by || '' })), tashrif_id: o.visitId || null } : { mahsulotlar: (o.items || []).map(i => `${i.name}${i.sku ? ' [' + i.sku + ']' : ''} — ${i.qty} ${i.unit || 'dona'}`) }),
});
const outVisit = (v, U, origin) => ({
  id: v.id, dokon: v.clientName, dokon_id: v.clientId, agent: v.agentName || U[v._by]?.name || '', boshlandi: isoT(v.start), tugadi: isoT(v.end),
  davomiylik_daq: v.durationSec ? Math.round(v.durationSec / 60) : null, natija: v.result || '', baho: v.rating || null, izoh: v.note || '', shikoyat: v.complaint || '',
  raqobatchilar: [...(v.competitors || []), v.competitorNote].filter(Boolean), olingan_tolov: +v.payment || 0, dokondan_masofa_m: v.distance != null && isFinite(v.distance) ? Math.round(v.distance) : null,
  gps_aniq: v.real !== false, zakaz_id: v.orderId || null, keyingi_tashrif: v.nextVisit ? dayOf(v.nextVisit) : null,
  rasmlar: (v.photos || []).map(k => origin + '/api/media/' + k), audio_izohlar: (v.audios || []).map(a => ({ url: origin + '/api/media/' + a.key, soniya: a.sec || null })),
});
const outShop = (c, U) => ({ id: c.id, nomi: c.name, egasi: c.owner || '', telefon: c.phone && c.phone !== '—' ? c.phone : '', manzil: c.address || '', turi: c.type || '',
  joylashuv: c.lat != null && c.lng != null && c.lat !== '' ? { lat: +c.lat, lng: +c.lng } : null, qarz: +c.debt || 0, keyingi_tashrif: c.nextVisit ? dayOf(c.nextVisit) : null, oxirgi_tashrif: isoT(c.lastVisit), qoshgan: U[c._by]?.name || '' });
let CATALOG = null;
function baseCatalog() {
  if (CATALOG) return CATALOG;
  CATALOG = [];
  for (const f of ['/catalog-hydroplast.js', '/catalog-waterpro.js']) {
    try { const t = new TextDecoder().decode(Uint8Array.from(atob(STATIC[f][1]), c => c.charCodeAt(0))); CATALOG.push(...JSON.parse(t.slice(t.indexOf('['), t.lastIndexOf(']') + 1))); } catch (e) {}
  }
  return CATALOG;
}

// Agent bajara oladigan amallar (REST ham, MCP ham shulardan foydalanadi)
const TOOLS = [
  { name: 'elchi_xulosa', title: 'Kunlik xulosa', description: 'Elchi bo‘yicha qisqa xulosa: tanlangan kundagi tashriflar, zakazlar (holatlar bo‘yicha), olingan to‘lovlar, har bir agent natijasi, umumiy qarz va do‘konlar soni. Kun ko‘rsatilmasa — bugun (Toshkent vaqti).',
    inputSchema: { type: 'object', properties: { sana: { type: 'string', description: 'YYYY-MM-DD (ixtiyoriy)' } } } },
  { name: 'zakazlar', title: 'Zakazlar ro‘yxati', description: 'Zakazlar ro‘yxati (yangisi birinchi). Holat, agent, do‘kon nomi va sana oralig‘i bo‘yicha filtrlash mumkin. Holatlar: new (yuborilmagan), handed (yuborildi), accepted, processing, shipping, delivered, cancelled.',
    inputSchema: { type: 'object', properties: { holat: { type: 'string', enum: ['new', 'handed', 'accepted', 'processing', 'shipping', 'delivered', 'cancelled'] }, agent: { type: 'string', description: 'Agent ismi (qismi)' }, dokon: { type: 'string', description: 'Do‘kon nomi (qismi)' }, from: { type: 'string', description: 'YYYY-MM-DD' }, to: { type: 'string', description: 'YYYY-MM-DD' }, limit: { type: 'integer', minimum: 1, maximum: 200 } } } },
  { name: 'zakaz', title: 'Bitta zakaz', description: 'Bitta zakazning to‘liq ma’lumoti: mahsulotlar, miqdorlar, izohlar, holat tarixi.',
    inputSchema: { type: 'object', properties: { id: { type: 'string' } }, required: ['id'] } },
  { name: 'zakaz_holatini_ozgartirish', title: 'Zakaz holatini o‘zgartirish', description: 'Zakaz bosqichini o‘zgartiradi (kalitda «yozish» ruxsati kerak). Telegram botdagi holat kartasi ham yangilanadi, agent ilovasida ko‘rinadi.',
    inputSchema: { type: 'object', properties: { id: { type: 'string' }, holat: { type: 'string', enum: ['accepted', 'processing', 'shipping', 'delivered', 'cancelled'] } }, required: ['id', 'holat'] }, write: true },
  { name: 'dokonlar', title: 'Do‘konlar', description: 'Do‘konlar (mijozlar) ro‘yxati: nomi, egasi, telefon, manzil, joylashuv, qarz, keyingi tashrif. Qidiruv, faqat qarzdorlar yoki joylashuvsizlar bo‘yicha filtr.',
    inputSchema: { type: 'object', properties: { q: { type: 'string', description: 'Nomi/manzil/telefon bo‘yicha qidiruv' }, qarzdorlar: { type: 'boolean' }, joylashuvsiz: { type: 'boolean' }, limit: { type: 'integer', minimum: 1, maximum: 500 } } } },
  { name: 'tashriflar', title: 'Tashriflar', description: 'Agentlarning do‘konlarga tashriflari: vaqt, davomiylik, natija, izoh, shikoyat, raqobatchilar, olingan to‘lov, rasm va audio izoh havolalari.',
    inputSchema: { type: 'object', properties: { agent: { type: 'string' }, dokon: { type: 'string' }, from: { type: 'string', description: 'YYYY-MM-DD' }, to: { type: 'string', description: 'YYYY-MM-DD' }, limit: { type: 'integer', minimum: 1, maximum: 200 } } } },
  { name: 'agentlar', title: 'Agentlar', description: 'Xodimlar ro‘yxati va oxirgi GPS signali, hozir qaysi do‘konda tashrifda ekani.',
    inputSchema: { type: 'object', properties: {} } },
  { name: 'mahsulotlar', title: 'Katalog', description: 'Katalogdagi mahsulotlarni qidirish (HydroPlast, WaterPro, Sanicore va boshqalar): nomi, kodi, brend, kategoriya, birlik.',
    inputSchema: { type: 'object', properties: { q: { type: 'string' }, brend: { type: 'string' }, limit: { type: 'integer', minimum: 1, maximum: 200 } } } },
];
async function runTool(db, name, a, key, origin) {
  a = a || {};
  const U = await userMap(db), lim = (n, d) => Math.min(Math.max(+n || d, 1), 500);
  if (name === 'elchi_xulosa') {
    const day = /^\d{4}-\d{2}-\d{2}$/.test(a.sana || '') ? a.sana : dayOf(Date.now()), t0 = dayStart(day), t1 = t0 + 864e5;
    const [O, V, Cl] = [await allDocs(db, 'order'), await allDocs(db, 'visit'), await allDocs(db, 'client')];
    const dv = V.filter(v => v.start >= t0 && v.start < t1), dor = O.filter(o => o.status !== 'draft' && o.date >= t0 && o.date < t1);
    const byS = {}; O.filter(o => o.status !== 'draft').forEach(o => byS[ST_LABEL[o.status] || o.status] = (byS[ST_LABEL[o.status] || o.status] || 0) + 1);
    const ag = {}; for (const v of dv) { const n = v.agentName || U[v._by]?.name || '?'; (ag[n] ||= { tashrif: 0, zakaz: 0, tolov: 0, daqiqa: 0 }); ag[n].tashrif++; ag[n].tolov += +v.payment || 0; ag[n].daqiqa += Math.round((v.durationSec || 0) / 60); if (v.orderId) ag[n].zakaz++; }
    return { sana: day, tashriflar: dv.length, zakazlar: dor.length, olingan_tolov_jami: dv.reduce((s, v) => s + (+v.payment || 0), 0), agentlar: ag,
      barcha_zakazlar_holati: byS, dokonlar: Cl.length, joylashuvsiz_dokonlar: Cl.filter(c => c.lat == null || c.lat === '').length, umumiy_qarz: Cl.reduce((s, c) => s + (+c.debt || 0), 0),
      shikoyatlar: dv.filter(v => v.complaint).map(v => ({ dokon: v.clientName, shikoyat: v.complaint })) };
  }
  if (name === 'zakazlar') {
    const [f, t] = rangeOf(a);
    let L = (await allDocs(db, 'order')).filter(o => o.status !== 'draft' && (o.date || 0) >= f && (o.date || 0) < t);
    if (a.holat) L = L.filter(o => o.status === a.holat);
    if (a.agent) L = L.filter(o => lc(o.agentName || U[o._by]?.name).includes(lc(a.agent)));
    if (a.dokon) L = L.filter(o => lc(o.clientName).includes(lc(a.dokon)));
    L.sort((x, y) => (y.date || 0) - (x.date || 0));
    return { jami: L.length, zakazlar: L.slice(0, lim(a.limit, 50)).map(o => outOrder(o, U, origin)) };
  }
  if (name === 'zakaz') {
    const o = (await allDocs(db, 'order')).find(x => x.id === a.id); if (!o) throw new Error('Zakaz topilmadi: ' + a.id);
    const v = o.visitId ? (await allDocs(db, 'visit')).find(x => x.id === o.visitId) : null;
    return { ...outOrder(o, U, origin, true), tashrif: v ? outVisit(v, U, origin) : null };
  }
  if (name === 'zakaz_holatini_ozgartirish') {
    if (key.scope !== 'write') throw new Error('Bu kalitda faqat o‘qish ruxsati bor. Boshliq panelida «o‘qish va yozish» kalitini yarating.');
    if (!['accepted', 'processing', 'shipping', 'delivered', 'cancelled'].includes(a.holat)) throw new Error('Holat noto‘g‘ri');
    const r = await db.prepare("SELECT data FROM docs WHERE kind = 'order' AND id = ? AND deleted = 0").bind(String(a.id)).first();
    if (!r) throw new Error('Zakaz topilmadi: ' + a.id);
    const o = JSON.parse(r.data);
    if (!ST_ALL.has(o.status)) throw new Error('Zakaz hali korxonaga yuborilmagan (holati: ' + (ST_LABEL[o.status] || o.status) + ')');
    if (o.status !== a.holat) {
      const now = Date.now(), by = 'AI agent · ' + key.name;
      o.status = a.holat; o.statusAt = now; o.history = [...(o.history || []), { s: a.holat, at: now, by }];
      if (a.holat === 'accepted' && !o.acceptedAt) { o.acceptedAt = now; o.acceptedBy = by; }
      await db.prepare("UPDATE docs SET data = ?, updated = ? WHERE kind = 'order' AND id = ?").bind(JSON.stringify(o), now, String(a.id)).run();
      try { await tgRefreshStatus(await tgCfg(db), String(a.id), o); } catch (e) {}
    }
    return { ok: true, id: a.id, holat: o.status, holat_nomi: ST_LABEL[o.status] };
  }
  if (name === 'dokonlar') {
    let L = await allDocs(db, 'client');
    if (a.q) L = L.filter(c => lc([c.name, c.owner, c.address, c.phone].join(' ')).includes(lc(a.q)));
    if (a.qarzdorlar) L = L.filter(c => +c.debt > 0).sort((x, y) => y.debt - x.debt);
    if (a.joylashuvsiz) L = L.filter(c => c.lat == null || c.lat === '');
    return { jami: L.length, dokonlar: L.slice(0, lim(a.limit, 100)).map(c => outShop(c, U)) };
  }
  if (name === 'tashriflar') {
    const [f, t] = rangeOf(a);
    let L = (await allDocs(db, 'visit')).filter(v => (v.start || 0) >= f && (v.start || 0) < t);
    if (a.agent) L = L.filter(v => lc(v.agentName || U[v._by]?.name).includes(lc(a.agent)));
    if (a.dokon) L = L.filter(v => lc(v.clientName).includes(lc(a.dokon)));
    L.sort((x, y) => (y.start || 0) - (x.start || 0));
    return { jami: L.length, tashriflar: L.slice(0, lim(a.limit, 50)).map(v => outVisit(v, U, origin)) };
  }
  if (name === 'agentlar') {
    const { results: P } = await db.prepare('SELECT * FROM pings').all(); const cl = Object.fromEntries((await allDocs(db, 'client')).map(c => [c.id, c.name]));
    return { agentlar: Object.values(U).filter(u => u.active !== 0).map(u => { const p = P.find(x => x.user_id === u.id);
      return { ism: u.name, rol: u.role === 'manager' ? 'Boshliq' : 'Agent', oxirgi_signal: p ? isoT(p.at) : null, joylashuv: p && p.lat != null ? { lat: p.lat, lng: p.lng } : null, hozir_tashrifda: p?.active_client ? (cl[p.active_client] || p.active_client) : null }; }) };
  }
  if (name === 'mahsulotlar') {
    const map = new Map(baseCatalog().map(p => [p.id, p]));
    const { results } = await db.prepare("SELECT id, data, deleted FROM docs WHERE kind = 'product'").all();
    for (const r of results) { if (r.deleted) map.delete(r.id); else map.set(r.id, { ...(map.get(r.id) || {}), ...JSON.parse(r.data), id: r.id }); }
    let L = [...map.values()];
    if (a.brend) L = L.filter(p => lc(p.brand).includes(lc(a.brend)));
    if (a.q) { const w = lc(a.q).split(/\s+/).filter(Boolean); L = L.filter(p => { const s = lc([p.name, p.sku, p.cat, p.brand].join(' ')); return w.every(x => s.includes(x)); }); }
    return { jami: L.length, mahsulotlar: L.slice(0, lim(a.limit, 50)).map(p => ({ id: p.id, nomi: p.name, kod: p.sku || '', brend: p.brand || '', kategoriya: p.cat || '', birlik: p.unit || 'dona', ...(p.price ? { narx: p.price } : {}) })) };
  }
  throw new Error('Noma’lum amal: ' + name);
}

// MCP (Model Context Protocol, Streamable HTTP, JSON javob) — Claude, ChatGPT, Cursor, n8n kabi agentlar uchun
async function handleMcp(req, env, path) {
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  const db = env.DB; await init(db);
  const origin = new URL(req.url).origin;
  const h = req.headers.get('authorization') || '';
  const key = await keyAuth(db, h.startsWith('Bearer ') ? h.slice(7).trim() : path.slice(5));
  if (!key) return new Response(JSON.stringify({ error: 'API kalit noto‘g‘ri yoki bekor qilingan' }), { status: 401, headers: { 'content-type': 'application/json', 'www-authenticate': 'Bearer', ...CORS } });
  if (req.method === 'GET') return new Response('SSE qo‘llanmaydi — POST ishlating', { status: 405, headers: { allow: 'POST', ...CORS } });
  if (req.method === 'DELETE') return new Response(null, { status: 204, headers: CORS });
  if (req.method !== 'POST') return new Response(null, { status: 405, headers: CORS });
  let body; try { body = await req.json(); } catch { return cjson({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } }, 400); }
  const one = async m => {
    if (!m || m.jsonrpc !== '2.0' || typeof m.method !== 'string') return { jsonrpc: '2.0', id: m?.id ?? null, error: { code: -32600, message: 'Invalid Request' } };
    if (m.id === undefined) return null;                                       // bildirishnoma
    const ok = result => ({ jsonrpc: '2.0', id: m.id, result });
    if (m.method === 'initialize') {
      const want = m.params?.protocolVersion, sup = ['2025-06-18', '2025-03-26', '2024-11-05'];
      return ok({ protocolVersion: sup.includes(want) ? want : sup[0], capabilities: { tools: { listChanged: false } }, serverInfo: { name: 'elchi', title: 'Elchi — savdo agentlari', version: '1.0.0' },
        instructions: 'Elchi — santexnika savdo agentlari tizimi (do‘konlar, tashriflar, zakazlar, to‘lovlar, katalog). Vaqtlar Toshkent vaqtida. Javoblarni o‘zbek tilida bering. ' + (key.scope === 'write' ? 'Bu kalit zakaz holatini o‘zgartira oladi — o‘zgartirishdan oldin foydalanuvchidan tasdiq oling.' : 'Bu kalit faqat o‘qish uchun.') });
    }
    if (m.method === 'ping') return ok({});
    if (m.method === 'tools/list') return ok({ tools: TOOLS.filter(t => !t.write || key.scope === 'write').map(({ write, ...t }) => ({ ...t, annotations: { readOnlyHint: !write, destructiveHint: false, openWorldHint: false } })) });
    if (m.method === 'tools/call') {
      const t = TOOLS.find(x => x.name === m.params?.name);
      if (!t || (t.write && key.scope !== 'write')) return { jsonrpc: '2.0', id: m.id, error: { code: -32602, message: 'Noma’lum amal: ' + m.params?.name } };
      try { const r = await runTool(db, t.name, m.params?.arguments, key, origin); return ok({ content: [{ type: 'text', text: JSON.stringify(r, null, 1) }], structuredContent: r, isError: false }); }
      catch (e) { return ok({ content: [{ type: 'text', text: 'Xato: ' + (e.message || e) }], isError: true }); }
    }
    if (m.method === 'resources/list') return ok({ resources: [] });
    if (m.method === 'prompts/list') return ok({ prompts: [] });
    return { jsonrpc: '2.0', id: m.id, error: { code: -32601, message: 'Method not found: ' + m.method } };
  };
  if (Array.isArray(body)) { const out = (await Promise.all(body.map(one))).filter(Boolean); return out.length ? cjson(out) : new Response(null, { status: 202, headers: CORS }); }
  const r = await one(body);
  return r ? cjson(r) : new Response(null, { status: 202, headers: CORS });
}

// REST: /api/v1/<amal>  (GET — so'rov parametrlari, POST — JSON tana)
async function handleV1(req, db, path) {
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  const origin = new URL(req.url).origin, h = req.headers.get('authorization') || '';
  if (path === '/api/v1' || path === '/api/v1/') return cjson({ nomi: 'Elchi API v1', mcp: origin + '/mcp', kirish: 'Authorization: Bearer elchi_…', amallar: TOOLS.map(t => ({ url: origin + '/api/v1/' + t.name, metod: t.write ? 'POST' : 'GET', tavsif: t.description, parametrlar: t.inputSchema.properties })) });
  const key = await keyAuth(db, h.startsWith('Bearer ') ? h.slice(7).trim() : '');
  if (!key) return cjson({ error: 'API kalit noto‘g‘ri yoki bekor qilingan' }, 401);
  const t = TOOLS.find(x => '/api/v1/' + x.name === path);
  if (!t) return cjson({ error: 'Topilmadi. Ro‘yxat: ' + origin + '/api/v1' }, 404);
  let args = {};
  if (req.method === 'POST') args = await req.json().catch(() => ({}));
  else for (const [k, v] of new URL(req.url).searchParams) args[k] = v === 'true' ? true : v === 'false' ? false : v;
  if (t.write && req.method !== 'POST') return cjson({ error: 'POST ishlating' }, 405);
  try { return cjson(await runTool(db, t.name, args, key, origin)); } catch (e) { return cjson({ error: e.message || String(e) }, 400); }
}
