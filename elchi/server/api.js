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
  if (cfg.hook !== url) {
    await tg(cfg.token, 'deleteWebhook', {});
    const up = await tg(cfg.token, 'getUpdates', { limit: 100, allowed_updates: ['message'] });
    for (const u of up.result || []) await tgHandle(cfg, u.message);
    const w = await tg(cfg.token, 'setWebhook', { url, secret_token: await hookSecret(cfg.token), allowed_updates: ['message'], drop_pending_updates: true });
    if (w.ok) cfg.hook = url;
  }
  await saveCfg(db, cfg);
  return { ok: true };
}

const tgPublic = c => ({ ulangan: !!c.token, bot: c.bot || '', subs: (c.subs || []).map(x => x.name + (x.user ? ' (@' + x.user + ')' : '')) });

async function sendOrders(db, list, agent) {
  const cfg = await tgCfg(db);
  const to = (cfg?.token && cfg.subs) || [];
  if (!to.length) return 0;
  let n = 0;
  for (const o of list) {
    const parts = [''];                                    // Telegram: bitta xabar 4096 belgigacha — qatorlab bo'linadi
    for (const line of orderMsg(o, agent).split('\n')) {
      if ((parts[parts.length - 1] + line).length > 3800) parts.push('');
      parts[parts.length - 1] += (parts[parts.length - 1] ? '\n' : '') + line;
    }
    for (const s of to) for (const part of parts) {
      const r = await tg(cfg.token, 'sendMessage', { chat_id: s.id, text: part, parse_mode: 'HTML', disable_web_page_preview: true });
      if (r.ok) n++;
    }
  }
  return n;
}

// --- MUDIR (kompaniya AI boshqaruvchisi) uchun API kalit: faqat o'qish ---
const sha = async t => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode('elchi-mudir:' + t)))].map(b => b.toString(16).padStart(2, '0')).join('');
const b64url = u8 => btoa(String.fromCharCode(...u8)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
async function mudirKey(db) { const r = await db.prepare("SELECT v FROM settings WHERE k = 'mudirkey'").first(); return r ? JSON.parse(r.v) : null; }
const keyPublic = c => c ? { bor: true, hint: c.hint, at: c.at, oxirgi: c.used || null } : { bor: false };
const pick = (o, ks) => Object.fromEntries(ks.filter(k => o[k] !== undefined && o[k] !== '' && o[k] !== null).map(k => [k, o[k]]));

async function agentApi(req, db, what) {
  if (await tooMany(req, db)) return err('Juda ko‘p noto‘g‘ri urinish. 15 daqiqadan keyin qayta urining', 429);
  const h = req.headers.get('authorization') || '';
  const key = h.startsWith('Bearer ') ? h.slice(7).trim() : '';
  const cfg = await mudirKey(db);
  if (!key || !cfg || (await sha(key)) !== cfg.hash) { await failed(req, db); return err('API kalit noto‘g‘ri yoki bekor qilingan (Elchi → Sozlamalar → MUDIR)', 401); }
  if (!cfg.used || Date.now() - cfg.used > 3600e3) { cfg.used = Date.now(); await db.prepare("UPDATE settings SET v = ? WHERE k = 'mudirkey'").bind(JSON.stringify(cfg)).run(); }
  const { results: users } = await db.prepare('SELECT id, name, role, active, pending, phone, created FROM users ORDER BY name').all();
  const cnt = async k => (await db.prepare('SELECT COUNT(*) AS n FROM docs WHERE kind = ? AND deleted = 0').bind(k).first()).n;
  const boss = users.find(u => u.role === 'manager' && u.active);
  if (what === 'info') {
    return json({ ok: true, app: 'Elchi', version: 1, kompaniya: boss ? boss.name : 'Elchi', agentlar: users.filter(u => u.role === 'agent' && u.active).length,
      mijozlar: await cnt('client'), tashriflar: await cnt('visit'), zakazlar: await cnt('order'), vaqt: Date.now() });
  }
  const days = Math.max(1, Math.min(365, Number(new URL(req.url).searchParams.get('days') || 30)));
  const since = Date.now() - days * 86400e3;
  const { results } = await db.prepare("SELECT kind, id, data, user_id, updated FROM docs WHERE deleted = 0 AND kind IN ('client','visit','order','brand')").all();
  const out = { ok: true, app: 'Elchi', kunlar: days, dan: since, vaqt: Date.now(), agentlar: [], mijozlar: [], tashriflar: [], zakazlar: [], brendlar: [] };
  for (const r of results) {
    let d; try { d = JSON.parse(r.data); } catch { continue; }
    if (r.kind === 'client') out.mijozlar.push({ id: r.id, ...pick(d, ['name', 'owner', 'phone', 'address', 'type', 'debt', 'lastVisit', 'nextVisit', 'createdAt', 'lat', 'lng']), qoshgan: r.user_id });
    else if (r.kind === 'brand') out.brendlar.push({ id: r.id, name: d.name });
    else if (r.kind === 'visit' && (d.end || d.start || 0) >= since)
      out.tashriflar.push({ id: r.id, agent_id: r.user_id, ...pick(d, ['clientId', 'clientName', 'agentName', 'start', 'end', 'durationSec', 'result', 'rating', 'competitors', 'competitorNote',
        'complaint', 'note', 'payment', 'orderId', 'real', 'distance', 'nextVisit']), rasmlar: (d.photos || []).length, ovozlar: (d.audios || []).length });
    else if (r.kind === 'order' && (d.date || 0) >= since && d.status !== 'draft')
      out.zakazlar.push({ id: r.id, agent_id: r.user_id, ...pick(d, ['clientId', 'clientName', 'clientAddress', 'agentName', 'date', 'status', 'handedAt', 'acceptedAt', 'acceptedBy', 'note']),
        items: (d.items || []).map(i => pick(i, ['name', 'brand', 'sku', 'unit', 'qty', 'price'])) });
  }
  const { results: pings } = await db.prepare('SELECT * FROM pings').all();
  const pg = Object.fromEntries(pings.map(p => [p.user_id, p]));
  out.agentlar = users.map(u => ({ id: u.id, name: u.name, role: u.role, active: !!u.active, pending: !!u.pending, phone: u.phone || '',
    joylashuv: pg[u.id] ? pick(pg[u.id], ['lat', 'lng', 'acc', 'at', 'active_client', 'active_since']) : null }));
  return json(out);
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
    if (await tgHandle(cfg, u.message)) await saveCfg(db, cfg);
    return json({ ok: true });
  }
  const am = path.match(/^\/api\/agent\/(info|data)$/);
  if (am && m === 'GET') return agentApi(req, db, am[1]);
  const me = await auth(req, db);
  if (!me) return err('Kirish talab qilinadi', 401);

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
  if (path === '/api/mudirkey' && (m === 'POST' || m === 'DELETE' || m === 'GET')) {
    // Boshliq: MUDIR uchun API kalit. Kalit faqat bir marta ko'rsatiladi, bazada uning xeshi saqlanadi.
    if (me.role !== 'manager') return err('Faqat boshliq', 403);
    if (m === 'GET') return json(keyPublic(await mudirKey(db)));
    if (m === 'DELETE') { await db.prepare("DELETE FROM settings WHERE k = 'mudirkey'").run(); return json({ ok: true }); }
    const key = 'elchi_' + b64url(crypto.getRandomValues(new Uint8Array(32)));
    const cfg = { hash: await sha(key), hint: key.slice(0, 10) + '…' + key.slice(-4), at: Date.now() };
    await db.prepare('INSERT INTO settings (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v').bind('mudirkey', JSON.stringify(cfg)).run();
    return json({ ok: true, key, ...keyPublic(cfg) });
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
    if (settings.tgbot?.token && (!settings.tgbot.hook || !settings.tgbot.bot) && !(settings.tgbot.tried > now - 60000)) {
      // Token bazaga qo'yilgan, bot hali sozlanmagan — ilova sinxronlanganda bir urinish (daqiqada 1)
      settings.tgbot.tried = now;
      await tgSetup(db, settings.tgbot, new URL(req.url).origin);
    }
    if (settings.tgbot) settings.tgbot = tgPublic(settings.tgbot);
    if (settings.mudirkey) settings.mudirkey = me.role === 'manager' ? keyPublic(settings.mudirkey) : { bor: true };
    const more = docs.length === 5000;
    return json({ docs: docs.map(d => ({ ...d, data: JSON.parse(d.data) })), users, pings, now: more ? docs[docs.length - 1].updated : now, more, me, settings });
  }
  if (path === '/api/docs' && m === 'POST') {
    const list = await req.json();
    if (!Array.isArray(list) || list.length > 200) return err('Noto‘g‘ri so‘rov');
    const now = Date.now(); const st = []; const out = []; const handed = [];
    for (const d of list) {
      if (!d || !KINDS.has(d.kind) || typeof d.id !== 'string' || d.id.length > 80) return err('Noto‘g‘ri hujjat');
      // Agent yangi mahsulot/bo'lim qo'sha oladi (o'zi qo'shganini o'zgartiradi); asosiy katalogni faqat rahbar
      if ((d.kind === 'product' || d.kind === 'brand') && me.role !== 'manager' && !new RegExp('^' + d.kind[0] + '[0-9a-f]{24}$').test(d.id)) return err('Katalogni faqat rahbar o‘zgartiradi', 403);
      const data = JSON.stringify(d.data || {});
      if (data.length > 200000) return err('Hujjat juda katta');
      // Agent faqat o'z hujjatini o'zgartiradi (mijozlar umumiy); rahbar hammasini
      if (me.role !== 'manager' && d.kind !== 'client') {
        const ex = await db.prepare('SELECT user_id FROM docs WHERE kind = ? AND id = ?').bind(d.kind, d.id).first();
        if (ex && ex.user_id && ex.user_id !== me.id) return err('Bu hujjat boshqa agentniki', 403);
      }
      if (d.kind === 'order' && !d.deleted && d.data && d.data.status === 'handed') {
        const ex = await db.prepare('SELECT data FROM docs WHERE kind = ? AND id = ?').bind(d.kind, d.id).first();
        const prev = ex ? JSON.parse(ex.data).status : null;
        if (prev !== 'handed' && prev !== 'accepted') handed.push(d.data);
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
  if (path.endsWith('/')) path += 'index.html';
  const f = STATIC[path];
  if (!f) return new Response('Topilmadi', { status: 404 });
  const bin = Uint8Array.from(atob(f[1]), c => c.charCodeAt(0));
  return new Response(bin, { headers: {
    'content-type': f[0],
    'cache-control': /\.(jpg|png|webp)$/.test(path) ? 'public, max-age=604800' : 'no-cache',
    'permissions-policy': 'geolocation=(self), microphone=(self), camera=(self)',
    'x-content-type-options': 'nosniff',
  } });
}

export default {
  async fetch(req, env) {
    const path = new URL(req.url).pathname;
    if (path.startsWith('/api/')) {
      try { return await handleApi(req, env, path); }
      catch (e) { return err('Server xatosi: ' + (e && e.message || e), 500); }
    }
    return serveStatic(path, req.url);
  },
};
