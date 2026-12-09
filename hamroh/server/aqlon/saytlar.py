"""Dasturchi: HAMROH sayt, o'yin yoki veb-ilovani OXIRIGACHA yasaydi — kod yozadi, o'z serverida joylaydi
(https://…/s/<nom>/), havola orqali ochib tekshiradi, xato topsa o'zi tuzatadi va ishlaydigan havolani beradi.

- Saqlash: `conn:sayt:<slug>` — shifrlangan omborga ham yoziladi, server yangilansa ham sayt o'chmaydi.
- Xavfsizlik: sahifa `Content-Security-Policy: sandbox` bilan beriladi — u HAMROH ilovasining kalitlariga (localStorage,
  cookie) yeta olmaydi. localStorage o'rniga xotiradagi (yoki sahifa ichidagi) zaxira ishlaydi.
- Tekshiruv: havola ochiladi (HTTP 200), HTML to'liqligi, har bir <script> sintaksisi (qavslar, satrlar), sahifadagi
  fayllar va CDN havolalari ishlashi tekshiriladi. Muammo bo'lsa — AI ga ko'rsatib tuzattiriladi (2 martagacha).
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import secrets

from . import db

log = logging.getLogger("hamroh.sayt")
PREFIX = "conn:sayt:"
MAX_BYTES = 320_000
CSP = ("sandbox allow-scripts allow-forms allow-popups allow-modals allow-downloads allow-pointer-lock "
       "allow-popups-to-escape-sandbox")
# sandbox sahifada localStorage xato beradi — xotiradagi zaxira (ilovalar buzilmasin)
SHIM = ("<script>(function(){try{window.localStorage.getItem('x')}catch(e){var m={},s={getItem:function(k){return k in m?m[k]:null},"
        "setItem:function(k,v){m[k]=String(v)},removeItem:function(k){delete m[k]},clear:function(){m={}},key:function(i){return Object.keys(m)[i]||null},"
        "get length(){return Object.keys(m).length}};['localStorage','sessionStorage'].forEach(function(n){try{Object.defineProperty(window,n,"
        "{value:s,configurable:true})}catch(_){}})}})();</script>")

SYSTEM = """Sen — tajribali frontend dasturchi va dizaynersan. Vazifa: egasi so'ragan sayt / o'yin / veb-ilovani TO'LIQ,
ISHLAYDIGAN holatda bitta index.html faylida yoz.

Qat'iy talablar:
- Faqat bitta to'liq HTML hujjat: <!DOCTYPE html> dan </html> gacha. CSS <style> ichida, JS <script> ichida.
  Tashqi kutubxona kerak bo'lsa faqat CDN (https://cdn.jsdelivr.net, https://unpkg.com, https://cdnjs.cloudflare.com)
  va aniq versiya bilan. Backend yo'q: ma'lumotlar brauzerda (localStorage) saqlanadi.
- Hamma funksiya OXIRIGACHA ishlasin: tugmalar, formalar, hisob-kitob, o'yin qoidalari, natija. "TODO", "bu yerga
  qo'shing", bo'sh funksiya, o'ylab topilgan soxta havola YO'Q. Kod qisqartirilmasin.
- Zamonaviy chiroyli dizayn: aniq ranglar palitrasi, yaxshi shrift (system-ui yoki Google Fonts), bo'shliqlar,
  silliq animatsiyalar, telefonda ham to'g'ri ko'rinsin (responsive, touch bilan ishlasin).
- Interfeys tili — o'zbekcha (lotin), agar boshqasi so'ralmagan bo'lsa.
- JavaScript xatosiz bo'lsin: o'zgaruvchilar e'lon qilingan, DOM elementlari mavjud, hodisalar ulangan.
- Javobda FAQAT kod: ```html ... ``` bloki. Boshqa izoh yozma."""


def _key(slug: str) -> str:
    return PREFIX + slug


def _slug(nom: str) -> str:
    tr = str.maketrans({"ʻ": "", "'": "", "’": "", "‘": "", "ʼ": "", "`": ""})
    s = re.sub(r"[^a-z0-9]+", "-", (nom or "").lower().translate(tr)).strip("-")[:32] or "sayt"
    return s if not db.kv_get(_key(s)) else f"{s}-{secrets.token_hex(2)}"


def get(slug: str) -> dict | None:
    return db.kv_get(_key(slug))


def base_url() -> str:
    return (os.environ.get("RENDER_EXTERNAL_URL") or os.environ.get("HAMROH_PUBLIC_URL") or "").rstrip("/")


def link(slug: str) -> str:
    """Joylangan (ochiq) havola — faqat egasi «joyla» deganidan keyin ishlaydi."""
    return f"{base_url()}/s/{slug}/"


def demo_path(slug: str) -> str:
    it = get(slug) or {}
    return f"/d/{slug}-{it.get('demo_kalit', '')}/"


def demo_link(slug: str) -> str:
    """Demo havola: maxfiy kalitli, faqat egasi ko'radi. Har o'zgartirish shu yerda ko'rinadi."""
    return base_url() + demo_path(slug)


def published(it: dict) -> dict | None:
    """Ochiq havolada beriladigan fayllar: eski saytlar (holat yo'q) — joylangan deb hisoblanadi."""
    if "holat" not in it:
        return it.get("fayllar")
    return it.get("nashr")


def by_demo(token: str) -> str | None:
    """'/d/<slug>-<kalit>/' dan slug ni topadi (kalit mos kelsa)."""
    slug, _, key = token.rpartition("-")
    it = get(slug) if slug else None
    if it and key and secrets.compare_digest(str(it.get("demo_kalit") or ""), key):
        return slug
    return None


def save(slug: str, html: str, **meta) -> dict:
    """Ishchi (demo) versiyani saqlaydi. Joylangan versiya (nashr) faqat publish() bilan o'zgaradi."""
    old = get(slug) or {}
    it = {**old, **meta, "slug": slug, "fayllar": {"index.html": html},
          "yangilandi": db.local_now().strftime("%Y-%m-%d %H:%M")}
    it.setdefault("yaratildi", it["yangilandi"])
    it.setdefault("demo_kalit", secrets.token_urlsafe(9).replace("-", "x"))
    if "holat" not in old and old:              # eski (darhol joylangan) sayt: hozirgi holati nashr bo'lib qoladi
        it["nashr"], it["holat"] = old.get("fayllar"), "joylangan"
    it.setdefault("holat", "demo")
    if it.get("nashr") and it["nashr"] != it["fayllar"]:
        it["ozgarish_bor"] = True
    db.kv_set(_key(slug), it)
    return it


def publish(slug: str) -> dict:
    """Demo versiyani ochiq havolaga joylaydi (egasi aytganda)."""
    it = get(slug)
    if not it:
        return {"ok": False, "error": "Sayt topilmadi", "saytlar": items()}
    it.update(nashr=dict(it.get("fayllar") or {}), holat="joylangan", ozgarish_bor=False,
              joylandi=db.local_now().strftime("%Y-%m-%d %H:%M"))
    db.kv_set(_key(slug), it)
    return {"ok": True, "havola": link(slug), "slug": slug, "nom": it.get("nom"),
            "eslatma": "Joylandi — ochiq havolani egasiga yubor; endi uni boshqalar ham ochishi mumkin."}


def render(slug: str, path: str = "", demo: bool = False) -> tuple[bytes, str] | None:
    it = get(slug)
    if not it:
        return None
    files = (it.get("fayllar") if demo else published(it)) or {}
    name = path.strip("/") or "index.html"
    if name not in files:
        return None
    body = files[name]
    if name.endswith(".html"):
        body = re.sub(r"(<head[^>]*>)", r"\1" + SHIM.replace("\\", "\\\\"), body, count=1, flags=re.I) \
            if re.search(r"<head[^>]*>", body, re.I) else SHIM + body
        return body.encode(), "text/html; charset=utf-8"
    mime = {"css": "text/css", "js": "text/javascript", "json": "application/json", "svg": "image/svg+xml"}
    return body.encode(), mime.get(name.rsplit(".", 1)[-1], "text/plain") + "; charset=utf-8"


def items() -> list[dict]:
    rows = db.q("SELECT key FROM kv WHERE key LIKE ?", (PREFIX + "%",))
    out = []
    for r in rows:
        it = get(r["key"][len(PREFIX):]) or {}
        sl = it.get("slug", "")
        pub = bool(published(it))
        out.append({"nom": it.get("nom"), "slug": sl, "holat": "joylangan" if pub else "demo",
                    **({"havola": link(sl)} if pub else {}), "demo_havola": demo_link(sl) if it.get("demo_kalit") else None,
                    "joylanmagan_ozgarish": bool(it.get("ozgarish_bor")), "yangilandi": it.get("yangilandi"),
                    "tekshiruv": (it.get("tekshiruv") or {}).get("holat")})
    return sorted(out, key=lambda x: x.get("yangilandi") or "", reverse=True)


def delete(slug: str) -> dict:
    if not get(slug):
        return {"ok": False, "error": "Bunday sayt yo'q"}
    db.kv_del(_key(slug))
    return {"ok": True, "ochirildi": slug}


# ------------------------------------------------------------------ tekshiruv
def js_problems(src: str) -> list[str]:
    """Kod to'liqligini tekshiradi: qavslar, satr va izohlar yopilgani (qirqilgan yoki buzilgan kodni topadi)."""
    pairs, stack, i, n = {")": "(", "]": "[", "}": "{"}, [], 0, len(src)
    prev = ""            # oxirgi muhim belgi — "/" regex boshimi yoki bo'lishmi, shunga qarab
    line = 1
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
        if c in " \t\r\n":
            i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                return [f"{line}-qatorda izoh (/* ) yopilmagan"]
            line += src.count("\n", i, j)
            i = j + 2
            continue
        if c in "'\"`":
            j, start = i + 1, line
            while j < n and src[j] != c:
                if src[j] == "\\":
                    j += 1
                elif src[j] == "\n":
                    if c != "`":
                        return [f"{start}-qatorda satr ({c}) yopilmagan"]
                    line += 1
                elif c == "`" and src.startswith("${", j):     # shablon ichidagi ifoda
                    depth, j = 1, j + 2
                    while j < n and depth:
                        depth += {"{": 1, "}": -1}.get(src[j], 0)
                        j += 1
                    continue
                j += 1
            if j >= n:
                return [f"{start}-qatorda satr ({c}) yopilmagan"]
            i, prev = j + 1, "a"
            continue
        if c == "/" and (not prev or prev in "(,=:[!&|?{};+-*%<>~^" or prev == "return"):
            j = i + 1
            cls = False
            while j < n and src[j] != "\n":
                if src[j] == "\\":
                    j += 2
                    continue
                if src[j] == "[":
                    cls = True
                elif src[j] == "]":
                    cls = False
                elif src[j] == "/" and not cls:
                    break
                j += 1
            if j < n and src[j] == "/":
                i, prev = j + 1, "a"
                continue
        if c in "([{":
            stack.append((c, line))
        elif c in ")]}":
            if not stack or stack[-1][0] != pairs[c]:
                return [f"{line}-qatorda ortiqcha yoki noto'g'ri '{c}'"]
            stack.pop()
        m = re.match(r"[A-Za-z_$][\w$]*", src[i:i + 40])
        if m:
            prev = "return" if m.group(0) in ("return", "typeof", "case", "in", "of", "delete", "void", "throw") else "a"
            i += len(m.group(0))
            continue
        prev = c
        i += 1
    if stack:
        ch, ln = stack[-1]
        return [f"{ln}-qatordagi '{ch}' yopilmagan (kod oxirigacha yozilmagan bo'lishi mumkin)"]
    return []


def static_problems(html: str, files: dict | None = None) -> list[str]:
    p = []
    low = html.lower()
    if "<html" not in low or "</html>" not in low:
        p.append("HTML to'liq emas: <html> ... </html> yo'q (kod oxirigacha yozilmagan)")
    if "<body" not in low:
        p.append("<body> yo'q")
    if re.search(r"\bTODO\b|bu yerga (qo'shing|yozing)|your code here", html, re.I):
        p.append("Kodda tugallanmagan joy bor (TODO / 'bu yerga qo'shing')")
    for k, s in enumerate(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S | re.I), 1):
        for e in js_problems(s):
            p.append(f"{k}-<script>: {e}")
    for ref in re.findall(r"""(?:src|href)=["']([^"'#?]+)""", html):
        if not re.match(r"(https?:|data:|mailto:|tel:|javascript:|//|#)", ref) and ref.strip("./") not in (files or {}):
            if ref.strip("./") and ref.strip("./") != "index.html":
                p.append(f"Sahifa '{ref}' faylini so'raydi, lekin u yo'q")
    return p


async def check(slug: str) -> dict:
    """Havolani ochib tekshiradi. Natija: holat (ishlaydi / xato), muammolar, havola."""
    import httpx
    it = get(slug)
    if not it:
        return {"holat": "xato", "muammolar": ["Sayt topilmadi"]}
    url, problems, status = demo_link(slug), [], None
    try:
        if base_url():
            async with httpx.AsyncClient(timeout=40, follow_redirects=True) as c:
                r = await c.get(url)
        else:                                        # mahalliy (test / server manzili noma'lum) — ilovaning o'zidan
            from .api import app
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://hamroh") as c:
                r = await c.get(demo_path(slug))
        status, body = r.status_code, r.text
        if status != 200:
            problems.append(f"Havola ochilmadi: HTTP {status}")
        elif "sandbox" not in r.headers.get("content-security-policy", ""):
            problems.append("Xavfsizlik sarlavhasi yo'q")
    except Exception as e:  # noqa
        problems.append(f"Havola ochilmadi: {type(e).__name__}")
        body = ""
    html = (it.get("fayllar") or {}).get("index.html", "")
    if body and len(body) < len(html) * 0.9:
        problems.append("Sahifa to'liq kelmadi")
    problems += static_problems(html, it.get("fayllar"))
    ext = list(dict.fromkeys(re.findall(r"""<(?:script|link)[^>]+(?:src|href)=["'](https://[^"']+)""", html)))[:8]
    if ext:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
            for u in ext:
                try:
                    rr = await c.get(u)
                    if rr.status_code >= 400:
                        problems.append(f"Tashqi kutubxona ochilmadi ({rr.status_code}): {u}")
                except Exception as e:  # noqa
                    log.info("CDN %s: %s", u, e)
    res = {"holat": "ishlaydi" if not problems else "xato", "havola": url, "http": status, "muammolar": problems,
           "tekshirildi": db.local_now().strftime("%Y-%m-%d %H:%M"),
           "tekshiruvlar": ["havola ochildi (HTTP 200)", "HTML to'liq", "JS sintaksisi (qavs, satr, izoh)",
                            "sahifa fayllari", "CDN kutubxonalar"]}
    it["tekshiruv"] = res
    db.kv_set(_key(slug), it)
    return res


# ------------------------------------------------------------------ yasash
def _extract(text: str) -> str:
    m = re.search(r"```(?:html)?\s*\n(.*?)(?:```|$)", text or "", re.S | re.I)
    code = (m.group(1) if m else text or "").strip()
    i = code.lower().find("<!doctype")
    return code[i:] if i > 0 else code


async def _llm(prompt: str) -> str:
    from .agent.core import complete
    from . import skills
    guide = ""
    for nom in ("frontend-design", "web-design-guidelines"):
        r = skills.read(nom, max_chars=3500)
        if r.get("ok"):
            guide += f"\n\n[{nom} skill — qisqacha]\n{r['matn']}"
    return await complete(prompt, purpose="dastur_yasash", max_tokens=16000, system=SYSTEM + guide)


class Progress:
    """Yasash jarayonini egasiga ko'rsatadi: har bosqichda Telegramga qisqa xabar va ilova skrinshoti."""

    def __init__(self, nom: str, enabled: bool = True):
        self.nom, self.on = nom, enabled and bool(base_url())
        self.bg: set = set()

    async def say(self, text: str):
        from . import lenta
        lenta.emit("xabar", f"🛠 {text}")
        if not self.on:
            return
        try:
            from .bots import messenger
            await messenger.notify_boss(f"🛠 Dasturchi · {self.nom}\n{text}")
        except Exception as e:  # noqa
            log.info("progress: %s", e)

    async def shot(self, slug: str, caption: str, mobile_too: bool = False) -> list[int]:
        """Skrinshot oladi, Telegramga yuboradi va fayl ID larini qaytaradi (ilova suhbatida ham ko'rinadi)."""
        if not self.on:
            return []
        from . import media, skrinshot
        from .bots import messenger
        from .config import settings
        ids = []
        for mobile in ((False, True) if mobile_too else (False,)):
            try:
                img = await skrinshot.capture(demo_link(slug), mobile)
            except Exception as e:  # noqa
                log.info("skrinshot: %s", e)
                img = None
            if not img:
                continue
            kind = "telefon" if mobile else "kompyuter"
            mime = "image/png" if img[:4] == b"\x89PNG" else "image/jpeg"
            ids.append(media.save(img, mime, f"{slug}-{kind}.png", "hamroh"))
            from . import lenta
            lenta.emit("fayl", f"📸 {caption} ({kind}da)", fayl_id=ids[-1], mime=mime, nom=f"{slug}-{kind}.png")
            for b in settings.tg_boss_ids:
                await messenger.send_photo(b, img, f"📸 {caption} ({kind}da)", f"{slug}-{kind}.png")
        return ids

    def later(self, coro):
        t = asyncio.create_task(coro)
        self.bg.add(t)
        t.add_done_callback(self.bg.discard)


async def build(topshiriq: str, nom: str | None = None, slug: str | None = None, skrinshot: bool = True) -> dict:
    """Yangi sayt yasaydi (slug yo'q) yoki mavjudini o'zgartiradi. Joylaydi, tekshiradi, kerak bo'lsa tuzatadi.
    Har bosqichda egasiga xabar va skrinshot yuboradi (skrinshot=False — o'chiq)."""
    topshiriq = (topshiriq or "").strip()
    if len(topshiriq) < 5:
        return {"ok": False, "error": "Nima yasash kerakligini yozing (masalan: 'kofe do'koni uchun landing sahifa')"}
    old = get(slug) if slug else None
    if slug and not old:
        return {"ok": False, "error": f"'{slug}' sayti topilmadi", "saytlar": items()}
    if old:
        prompt = (f"Mavjud ilova kodi:\n```html\n{old['fayllar']['index.html']}\n```\n\nO'zgartirish: {topshiriq}\n\n"
                  f"O'zgartirishni kiritib, YANGI TO'LIQ index.html ni ber (hech narsani qisqartirmasdan).")
    else:
        prompt = f"Topshiriq: {topshiriq}\n\nTo'liq ishlaydigan index.html ni yoz."
    pr = Progress(nom or (old or {}).get("nom") or topshiriq[:40], skrinshot)
    await pr.say(("✏️ O'zgartirish kiritilmoqda: " if old else "✏️ Kod yozilmoqda: ") + topshiriq[:300])
    try:
        html = _extract(await _llm(prompt))
    except Exception as e:  # noqa
        return {"ok": False, "error": f"AI kod yoza olmadi: {e}"}
    if len(html) < 200:
        return {"ok": False, "error": "AI kod yozmadi (javob bo'sh). Qayta urinib ko'ring yoki topshiriqni aniqroq yozing."}
    if len(html.encode()) > MAX_BYTES:
        return {"ok": False, "error": "Kod juda katta (320 KB dan oshdi) — topshiriqni soddaroq qiling"}
    slug = slug or _slug(nom or topshiriq[:40])
    save(slug, html, nom=nom or (old or {}).get("nom") or topshiriq[:60], topshiriq=topshiriq)
    res, tuzatildi = await check(slug), 0
    if res["holat"] != "ishlaydi":            # 1-versiya qanday ko'rinishini ko'rsatamiz, tuzatish orqa fonda davom etadi
        await pr.say("🧪 1-versiya joylandi. Tekshiruvda muammo: " + "; ".join(res["muammolar"][:4])[:500] + "\nTuzatyapman…")
        pr.later(pr.shot(slug, "1-versiya"))
    while res["holat"] != "ishlaydi" and tuzatildi < 2:
        tuzatildi += 1
        fix = (f"Bu ilovani havola orqali tekshirdim, muammolar:\n- " + "\n- ".join(res["muammolar"]) +
               f"\n\nKod:\n```html\n{get(slug)['fayllar']['index.html']}\n```\n\nBarcha muammolarni tuzatib, TO'LIQ "
               f"index.html ni qayta ber.")
        try:
            new = _extract(await _llm(fix))
        except Exception as e:  # noqa
            log.info("tuzatish xato: %s", e)
            break
        if len(new) < 200 or len(new.encode()) > MAX_BYTES:
            break
        save(slug, new)
        res = await check(slug)
        await pr.say(f"🔧 {tuzatildi}-tuzatish: " + ("muammolar hal bo'ldi ✅" if res["holat"] == "ishlaydi" else
                                                    "hali qoldi: " + "; ".join(res["muammolar"][:3])[:400]))
    ok = res["holat"] == "ishlaydi"
    await pr.say(("✅ Demo tayyor va tekshirildi: " if ok else "⚠️ Demo tayyor, lekin muammo qoldi: ") + demo_link(slug))
    shots = await pr.shot(slug, "Demo ko'rinishi", mobile_too=True)
    return {"ok": ok, "demo_havola": demo_link(slug), "slug": slug, "holat": "demo", "tekshiruv": res,
            "tuzatishlar": tuzatildi, "yangi": not old,
            **({"lenta_yuborildi": True, "fayl_idlar": shots, "fayl_id": shots[0], "skrinshotlar": "kompyuter va telefon ko'rinishi Telegramga va "
                "ilovaga yuborildi"} if shots else {}),
            "eslatma": ("DEMO yasaldi, hali ochiq joylanmagan. Egasiga demo havolani ber, nima qila olishini 2-3 jumlada ayt va "
                        "so'ra: o'zgartirish yoki qo'shimcha bormi? Egasi «joyla / serverga qo'y / tayyor, chiqar» desagina "
                        "amal=joyla bilan joylab, ochiq havolani yubor."
                        + ("" if res["holat"] == "ishlaydi" else " Tekshiruvda muammo qoldi — buni ochiq ayt; 'ozgartir' bilan tuzatish mumkin."))}
