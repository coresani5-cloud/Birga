// MUDIR — uyg'oq ushlab turuvchi (Render bepul tarifi 15 daqiqa so'rovsiz qolsa serverni uxlatadi).
// Har 10 daqiqada /healthz ga so'rov yuboradi. Kalit yo'q, ma'lumot o'qilmaydi.
const TARGET = 'https://aqlon.onrender.com/healthz';
async function ping() {
  const t = Date.now();
  try { const r = await fetch(TARGET, { headers: { 'User-Agent': 'mudir-uygoq' }, cf: { cacheTtl: 0 } }); return `${r.status} ${Date.now() - t}ms`; }
  catch (e) { return 'xato: ' + (e && e.message); }
}
export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(ping()); },
  async fetch() { return new Response('MUDIR uyg‘oq: ' + await ping()); },
};
