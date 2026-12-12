// HAMROH service worker: ilova qobig'ini keshlaydi (internet uzilsa ham ochiladi).
// Yangi versiya darhol o'rnatiladi (skipWaiting + clients.claim); sahifa va skriptlar avval internetdan olinadi,
// faqat internet bo'lmasa keshdan — shuning uchun yangilanish keshda "qotib" qolmaydi.
const CACHE = "hamroh-v14";
const SHELL = ["/", "/index.html", "/manifest.json", "/icons/logo.png", "/icons/logo-horizontal.png",
  "/face_data.js", "/face_portrait.js", "/characters.js", "/office.js", "/icons/hamroh-192.png", "/fonts/sora-latin-700-normal.woff2"];
self.addEventListener("install", e => { self.skipWaiting(); e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).catch(() => {})); });
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET" || req.url.includes("/api/") || req.url.includes("/ws/")) return;   // API har doim jonli
  const u = new URL(req.url);
  // Yuklab olish (/o/ — APK, EXE), saytlar (/s/, /d/) va boshqa domenlar — brauzerning o'zi ochsin.
  // Aks holda GitHub'ga yo'naltirish xato berib, APK o'rniga bosh sahifa ko'rinib qolardi.
  if (u.origin !== location.origin || /^\/(o|s|d)\//.test(u.pathname) || /\.(apk|exe|zip|bat|ps1)$/i.test(u.pathname)) return;
  const fresh = req.mode === "navigate" || /\.(html|js|json|svg)(\?|$)/.test(new URL(req.url).pathname) || new URL(req.url).pathname === "/";
  if (fresh) {   // tarmoq birinchi
    // brauzerning HTTP keshini ham chetlab o'tamiz (iPhone Safari eski sahifani ushlab qolmasin)
    const net = req.mode === "navigate" ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req, { cache: "no-cache" });
    // Server uyg'onayotgan/yangilanayotgan paytda (502/503) yoki internet yo'q bo'lsa — keshdagi nusxa.
    // Skript o'rniga hech qachon HTML qaytarilmaydi (aks holda yuz va ofis chizilmay qoladi).
    const nav = req.mode === "navigate";
    const fallback = r => caches.match(req).then(c => c || (nav ? caches.match("/") : null)).then(c => c || r || Response.error());
    e.respondWith(net.then(r => {
      if (r.ok) { const c = r.clone(); caches.open(CACHE).then(k => k.put(req, c)); return r; }
      return fallback(r);
    }).catch(() => fallback(null)));
  } else {       // shrift, rasm: kesh birinchi
    e.respondWith(caches.match(req).then(r => r || fetch(req)));
  }
});
