// MUDIR service worker: ilova qobig'ini keshlaydi (internet uzilsa ham ochiladi).
// Yangi versiya darhol o'rnatiladi (skipWaiting + clients.claim); sahifa va skriptlar avval internetdan olinadi,
// faqat internet bo'lmasa keshdan — shuning uchun yangilanish keshda "qotib" qolmaydi.
const CACHE = "mudir-v28";
const SHELL = ["/", "/index.html", "/manifest.json", "/icons/logo-transparent.svg", "/icons/logo-horizontal-transparent.svg",
  "/face_data.js", "/face_portrait.js", "/icons/mudir-192.png", "/office.js", "/characters.js", "/fonts/sora-latin-700-normal.woff2"];
self.addEventListener("install", e => { self.skipWaiting(); e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).catch(() => {})); });
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET" || req.url.includes("/api/") || req.url.includes("/ws/")) return;   // API har doim jonli
  const fresh = req.mode === "navigate" || /\.(html|js|json|svg)(\?|$)/.test(new URL(req.url).pathname) || new URL(req.url).pathname === "/";
  if (fresh) {   // tarmoq birinchi
    // brauzerning HTTP keshini ham chetlab o'tamiz (iPhone Safari eski sahifani ushlab qolmasin)
    const net = req.mode === "navigate" ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req, { cache: "no-cache" });
    e.respondWith(net.then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(k => k.put(req, c)); } return r; })
      .catch(() => caches.match(req).then(r => r || caches.match("/"))));
  } else {       // shrift, rasm: kesh birinchi
    e.respondWith(caches.match(req).then(r => r || fetch(req)));
  }
});
