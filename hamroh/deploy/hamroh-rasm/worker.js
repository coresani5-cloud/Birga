// hamroh-rasm: HAMROH uchun rasm yasash (Workers AI). POST {prompt, model?, width?, height?, steps?, seed?}
// Authorization: Bearer <TOKEN>. Javob: rasm baytlari (image/jpeg yoki image/png).
const MODELS = {
  "flux": "@cf/black-forest-labs/flux-1-schnell",
  "sdxl": "@cf/bytedance/stable-diffusion-xl-lightning",
  "sdxl-base": "@cf/stabilityai/stable-diffusion-xl-base-1.0",
  "lucid": "@cf/leonardo/lucid-origin",
  "phoenix": "@cf/leonardo/phoenix-1.0",
};
function b64ToBytes(b64) {
  const bin = atob(b64); const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u;
}
async function toBytes(out) {
  if (out instanceof ReadableStream) return new Uint8Array(await new Response(out).arrayBuffer());
  if (out instanceof ArrayBuffer) return new Uint8Array(out);
  if (out instanceof Uint8Array) return out;
  if (out && typeof out.image === "string") return b64ToBytes(out.image);
  throw new Error("noma'lum javob");
}
function mimeOf(b) {
  if (b[0] === 0x89 && b[1] === 0x50) return "image/png";
  if (b[0] === 0xff && b[1] === 0xd8) return "image/jpeg";
  if (b[0] === 0x52 && b[1] === 0x49) return "image/webp";
  return "application/octet-stream";
}
export default {
  async fetch(req, env) {
    if (req.method === "GET") return new Response("hamroh-rasm ok");
    if (req.method !== "POST") return new Response("method", { status: 405 });
    const auth = req.headers.get("authorization") || "";
    if (!env.TOKEN || auth !== "Bearer " + env.TOKEN) return new Response("unauthorized", { status: 401 });
    let a; try { a = await req.json(); } catch { return new Response("bad json", { status: 400 }); }
    const prompt = String(a.prompt || "").slice(0, 2000);
    if (prompt.length < 3) return new Response("prompt kerak", { status: 400 });
    const all = ["flux", "lucid", "phoenix", "sdxl", "sdxl-base"];
    const order = a.model && MODELS[a.model] ? [a.model, ...all.filter(x => x !== a.model)] : all;
    const errs = [];
    for (const k of order) {
      const inp = k === "flux" ? { prompt, steps: Math.min(Math.max(a.steps | 0 || 6, 1), 8) }
        : { prompt, width: Math.min(a.width | 0 || 1024, 1536), height: Math.min(a.height | 0 || 1024, 1536) };
      try {
        const b = await toBytes(await env.AI.run(MODELS[k], inp));
        const m = mimeOf(b);
        if (b.length > 1000 && m.startsWith("image/")) return new Response(b, { headers: { "content-type": m, "x-model": k } });
        errs.push(k + ": rasm emas");
      } catch (e) { errs.push(k + ": " + String(e && e.message || e).slice(0, 200)); }
    }
    return new Response(JSON.stringify({ error: errs }), { status: 502, headers: { "content-type": "application/json" } });
  },
};
