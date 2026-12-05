// HAMROH — uyg'oq ushlab turuvchi (Render bepul tarifi 15 daqiqa so'rovsiz qolsa serverni uxlatadi).
// Har 10 daqiqada /healthz ga so'rov yuboradi. Kalit yo'q, ma'lumot o'qilmaydi.
const TARGET = 'https://hamroh.onrender.com/healthz';
async function ping() {
  const t = Date.now();
  try { const r = await fetch(TARGET, { headers: { 'User-Agent': 'hamroh-uygoq' }, cf: { cacheTtl: 0 } }); return `${r.status} ${Date.now() - t}ms`; }
  catch (e) { return 'xato: ' + (e && e.message); }
}
// /ombor — HAMROH ulanish kalitlarining SHIFRLANGAN nusxasi (Render diski har deployda tozalanadi).
// Shifrlash HAMROH serverida qilinadi; bu yerda faqat shifrlangan matn turadi. Ombor nomi (X-Ombor) — boshliq
// tokenidan hosil qilingan 64 belgili hex, uni bilmagan odam hech narsani o'qiy olmaydi.
const J = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json' } });
async function ombor(req, env, url) {
  const ns = req.headers.get('X-Ombor') || '';
  if (!/^[0-9a-f]{64}$/.test(ns)) return J({ ok: false, error: 'ombor nomi' }, 403);
  const k = decodeURIComponent(url.pathname.slice('/ombor'.length).replace(/^\//, ''));
  if (req.method === 'GET' && !k) {
    const { results } = await env.DB.prepare('SELECT k, v FROM ombor WHERE ns=?').bind(ns).all();
    return J({ ok: true, items: Object.fromEntries(results.map(r => [r.k, r.v])) });
  }
  if (!/^[a-z0-9_-]{1,40}$/.test(k)) return J({ ok: false, error: 'kalit nomi' }, 400);
  if (req.method === 'PUT') {
    const v = await req.text();
    if (!v || v.length > 65536 || !/^[A-Za-z0-9_=-]+$/.test(v)) return J({ ok: false, error: 'qiymat' }, 400);
    const n = await env.DB.prepare('SELECT COUNT(*) AS n FROM ombor WHERE ns=? AND k<>?').bind(ns, k).first('n');
    if (n >= 20) return J({ ok: false, error: 'limit' }, 429);
    await env.DB.prepare('INSERT INTO ombor(ns,k,v,at) VALUES(?,?,?,?) ON CONFLICT(ns,k) DO UPDATE SET v=excluded.v, at=excluded.at')
      .bind(ns, k, v, Date.now()).run();
    return J({ ok: true });
  }
  if (req.method === 'DELETE') {
    await env.DB.prepare('DELETE FROM ombor WHERE ns=? AND k=?').bind(ns, k).run();
    return J({ ok: true });
  }
  return J({ ok: false, error: 'usul' }, 405);
}
export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(ping()); },
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/ombor' || url.pathname.startsWith('/ombor/')) {
      try { return await ombor(req, env, url); } catch (e) { return J({ ok: false, error: 'xato' }, 500); }
    }
    return new Response('HAMROH uyg‘oq: ' + await ping());
  },
};
