"""Sozlamalar → «Ulanishlar markazi»: Instagram, 1C (OData), ofis kompyuteri (1C COM + KSB) ni ilovadan ulash.

Har biri `kv` da `conn:<ilova>` sifatida saqlanadi (shifrlangan doimiy omborga ham — `vault`), `apply()` esa saqlangan
qiymatlarni ishlayotgan `settings` ga qo'yadi: mavjud integratsiya kodlari o'zgarishsiz ishlayveradi.
Tashqariga hech qachon to'liq kalit/parol chiqmaydi — faqat niqoblangan ko'rinish.
1C faqat O'QISH uchun ulanadi.
"""
import hmac
import ipaddress
import logging
import re
import secrets
from urllib.parse import urlparse

import httpx

from . import db
from .config import settings

_ENV: dict = {}


log = logging.getLogger('aqlon.ulanish')


def _mask(s: str) -> str:
    return (s[:4] + "…" + s[-4:]) if s and len(s) > 10 else ("•••" if s else "")


def get(app: str) -> dict | None:
    return db.kv_get("conn:" + app)


def apply() -> None:
    """Saqlangan ulanishlarni `settings` ga qo'llaydi (.env qiymatlari — zaxira)."""
    if not _ENV:
        _ENV.update(pilot=settings.pilot_mode, windsor_key=settings.windsor_key,
                    ig_token=settings.ig_token, ig_user_id=settings.ig_user_id, onec_odata_url=settings.onec_odata_url,
                    onec_user=settings.onec_user, onec_password=settings.onec_password)
    ig, oc = get("instagram") or {}, get("onec") or {}
    settings.ig_token = ig.get("key") or _ENV["ig_token"]
    settings.ig_user_id = str(ig.get("user_id") or "") or _ENV["ig_user_id"]
    settings.onec_odata_url = oc.get("url") or _ENV["onec_odata_url"]
    settings.onec_user = oc.get("user") if oc else _ENV["onec_user"]
    settings.onec_password = oc.get("key") if oc else _ENV["onec_password"]
    settings.windsor_key = (get("windsor") or {}).get("key") or _ENV["windsor_key"]
    sz = get("sozlama") or {}
    settings.pilot_mode = bool(sz["pilot"]) if isinstance(sz.get("pilot"), bool) else _ENV["pilot"]
    settings.auto_send_files = bool(sz.get("avto_fayl"))


def sozlama() -> dict:
    return {"pilot": settings.pilot_mode, "avto_fayl": settings.auto_send_files}


def set_sozlama(pilot: bool | None = None, avto_fayl: bool | None = None) -> dict:
    """Boshliq ilovadan: pilot rejimi va fayllarni tasdiqsiz yuborish (doimiy omborda ham saqlanadi)."""
    sz = get("sozlama") or {"app": "sozlama"}
    if pilot is not None:
        sz["pilot"] = bool(pilot)
    if avto_fayl is not None:
        sz["avto_fayl"] = bool(avto_fayl)
    db.kv_set("conn:sozlama", sz)
    db.audit("boshliq", "sozlama", {k: v for k, v in sz.items() if k != "app"})
    apply()
    return {"ok": True, **sozlama()}


def remove(app: str) -> dict:
    db.kv_del("conn:" + app)
    db.audit("boshliq", "connection_remove", {"app": app})
    apply()
    return {"ok": True}


# ------------------------------------------------------------------ Instagram
IG_HELP = ("Instagram Professional (Business/Creator) akkaunt kerak. Meta for Developers → ilova → Instagram → "
           "«API setup with Instagram login» → Generate token (IGAA… bilan boshlanadi).")


def looks_windsor(key: str) -> bool:
    """Windsor.ai kaliti qisqa (16–128) harf-raqam; Meta tokenlari (IGAA…/EAA…) ancha uzun."""
    return bool(re.fullmatch(r"[A-Za-z0-9_\-]{16,128}", key or "")) and not key.startswith(("IGAA", "IGQ", "EAA"))


async def instagram_add(token: str) -> dict:
    token = (token or "").strip()
    if looks_windsor(token):                  # Instagram maydoniga Windsor.ai kaliti qo'yilsa ham — o'zi taniydi
        return await windsor_add(token)
    if not re.fullmatch(r"[A-Za-z0-9_\-|.]{40,600}", token):
        return {"ok": False, "error": "Token noto'g'ri ko'rinishda. " + IG_HELP}
    if token.startswith("EAA"):
        return {"ok": False, "error": "Bu Facebook tokeni. Instagram login tokeni (IGAA…) kerak. " + IG_HELP}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f"https://graph.instagram.com/{settings.ig_version}/me",
                            params={"fields": "user_id,username,followers_count,media_count,account_type",
                                    "access_token": token})
        d = r.json()
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Instagram serveriga ulanib bo'lmadi ({type(e).__name__})"}
    if r.status_code != 200 or not d.get("username"):
        msg = (d.get("error") or {}).get("message") or "token ishlamadi"
        return {"ok": False, "error": f"Instagram: {msg}. " + IG_HELP}
    c = {"app": "instagram", "key": token, "user_id": d.get("user_id") or d.get("id"), "username": d["username"],
         "turi": d.get("account_type"), "obunachilar": d.get("followers_count"), "postlar": d.get("media_count"),
         "qoshilgan": db.now(), "tekshirilgan": db.now()}
    db.kv_set("conn:instagram", c)
    db.audit("boshliq", "connection_add", {"app": "instagram", "username": c["username"]})
    apply()
    from .integrations import instagram
    s = await instagram.sync()
    return {"ok": True, "ulanish": instagram_public(c),
            "tahlil": f"@{c['username']}: {c['obunachilar'] or 0} obunachi, {c['postlar'] or 0} post."
                      + ("" if s.get("ok") else " Statistikani olishda: " + str(s.get("error")))}


def instagram_public(c: dict) -> dict:
    return {"app": "instagram", "nom": "Instagram", "ulangan": True, "hint": _mask(c.get("key", "")),
            "username": c.get("username"), "obunachilar": c.get("obunachilar"), "postlar": c.get("postlar"),
            "qoshilgan": c.get("qoshilgan")}


# ------------------------------------------------------------------ Instagram Windsor.ai orqali
WINDSOR_HELP = ("windsor.ai → Instagram ulangan bo'lsin → o'ng yuqorida profil → «API key» (yoki onboard.windsor.ai → "
                "Settings → API key) — kalitni nusxalab shu yerga qo'ying. Meta tokeni kerak emas.")


async def windsor_add(key: str, akkaunt: str = "") -> dict:
    from .integrations import windsor
    key = (key or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{16,128}", key):
        return {"ok": False, "error": "Kalit noto'g'ri ko'rinishda. " + WINDSOR_HELP}
    try:
        profs = await windsor.profiles(key)
    except RuntimeError as e:
        return {"ok": False, "error": f"{e}. " + WINDSOR_HELP}
    if not profs:
        return {"ok": False, "error": "Kalit ishladi, lekin Windsor.ai da Instagram akkaunt topilmadi — avval Windsor'da Instagram'ni ulang."}
    names = [p["username"] for p in profs]
    akkaunt = akkaunt.strip().lstrip("@")
    acc = akkaunt if akkaunt in names else windsor.pick(profs)
    p = next(x for x in profs if x["username"] == acc)
    c = {"app": "windsor", "key": key, "akkaunt": acc, "akkauntlar": names, "obunachilar": p["obunachilar"],
         "postlar": p["postlar"], "qoshilgan": db.now()}
    db.kv_set("conn:windsor", c)
    db.audit("boshliq", "connection_add", {"app": "windsor", "username": acc})
    apply()
    s = await windsor.sync()
    return {"ok": True, "ulanish": windsor_public(c),
            "tahlil": f"Windsor.ai orqali @{acc}: {p['obunachilar']} obunachi, {p['postlar']} post."
                      + (f" Boshqa akkauntlar: {', '.join('@' + n for n in names if n != acc)}." if len(names) > 1 else "")
                      + ("" if s.get("ok") else " Statistika: " + str(s.get("error")))}


def windsor_set_account(akkaunt: str) -> dict:
    c = get("windsor")
    if not c:
        return {"ok": False, "error": "Windsor.ai ulanmagan"}
    akkaunt = (akkaunt or "").lstrip("@")
    if akkaunt not in (c.get("akkauntlar") or []):
        return {"ok": False, "error": "Bunday akkaunt Windsor.ai da yo'q"}
    c["akkaunt"] = akkaunt
    db.kv_set("conn:windsor", c)
    return {"ok": True, "ulanish": windsor_public(c), "tahlil": f"Endi @{akkaunt} tahlil qilinadi."}


def windsor_public(c: dict) -> dict:
    return {"app": "windsor", "nom": "Instagram (Windsor.ai)", "ulangan": True, "hint": _mask(c.get("key", "")),
            "username": c.get("akkaunt"), "akkauntlar": c.get("akkauntlar") or [], "obunachilar": c.get("obunachilar"),
            "postlar": c.get("postlar"), "qoshilgan": c.get("qoshilgan")}


# ------------------------------------------------------------------ 1C OData (faqat o'qish)
ONEC_HELP = ("1C Konfigurator → Administrirovanie → «Publikaciya na veb-servere» → «Publikovat standartniy "
             "interfeys OData» belgilang. Manzil: https://<server>/<baza>/odata/standard.odata va parol. 1C foydalanuvchi "
             "nomini so'rasa — manzilga qo'shing: https://LOGIN@<server>/<baza>/odata/standard.odata.")


def _private(host: str) -> bool:
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".lan"):
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


async def onec_add(url: str, user: str, password: str) -> dict:
    """1C OData: manzil + parol. Foydalanuvchi nomi alohida so'ralmaydi — kerak bo'lsa manzilda (https://login@server/...),
    bo'lmasa bo'sh nom bilan (1C bazasida foydalanuvchilar ro'yxati bo'lmasa yoki OData uchun bo'sh nomli foydalanuvchi)."""
    url = (url or "").strip().rstrip("/")
    u = urlparse(url)
    if u.username and not user:                                   # https://login:parol@server/... yoki https://login@server/...
        from urllib.parse import unquote
        user = unquote(u.username)
        password = password or unquote(u.password or "")
        url = url.replace(u.netloc, u.hostname + (f":{u.port}" if u.port else ""), 1)
        u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return {"ok": False, "error": "Manzil http(s)://… ko'rinishida bo'lsin. " + ONEC_HELP}
    if _private(u.hostname):
        return {"ok": False, "error": "Bu ichki tarmoq manzili — internetdagi server unga yeta olmaydi. Bunday holda "
                                      "«Ofis kompyuteri» bo'limi orqali ulang (1C shu kompyuterdan o'qiladi)."}
    if not url.lower().endswith("standard.odata"):
        url += "/odata/standard.odata" if "/odata" not in url.lower() else ""
    cands = [url] + ([url.replace("http://", "https://", 1)] if url.startswith("http://") else [])
    tried, r, sets = [], None, None
    async with httpx.AsyncClient(auth=(user or "", password or ""), timeout=25, follow_redirects=True) as cl:
        for cand in cands:
            try:
                r = await cl.get(cand + "/", params={"$format": "json"})
                if r.history and r.status_code == 401:     # boshqa port/hostga yo'naltirilganda httpx parolni olib tashlaydi
                    r = await cl.get(str(r.url))
            except Exception as e:  # noqa
                tried.append(f"{cand}: ulanib bo'lmadi ({type(e).__name__})")
                log.info("1C OData sinov %s: %s", cand, type(e).__name__)
                continue
            final = str(r.url).split("?")[0].rstrip("/")
            ctype = r.headers.get("content-type", "")
            title = ""
            if "html" in ctype:
                m = re.search(r"<title>([^<]{0,80})", r.text or "", re.I)
                title = m.group(1).strip() if m else ""
            info = f"HTTP {r.status_code}" + (f", yo'naltirildi -> {final}" if r.history else "") + \
                (f", veb-sahifa «{title}»" if "html" in ctype else "")
            tried.append(info)
            log.info("1C OData sinov %s: %s (%s)", cand, info, ctype[:40])
            try:
                sets = [x.get("name") or x.get("url") for x in r.json().get("value", [])] if r.status_code == 200 else None
            except Exception:  # noqa
                sets = None
            if sets is not None:
                url = final if final.lower().endswith("standard.odata") else cand
                break
            if r.status_code == 401:
                break
    javob = " Server javobi: " + "; ".join(tried[-3:]) + "." if tried else ""
    if r is None:
        return {"ok": False, "error": "1C serveriga ulanib bo'lmadi." + javob + " " + ONEC_HELP}
    if sets is None:
        if r.status_code == 401:
            return {"ok": False, "error": ("1C: parol noto'g'ri" if user else
                                           "1C parol so'radi, lekin foydalanuvchi nomi kerak — manzilni shunday yozing: "
                                           "https://LOGIN@server/baza (parol — pastdagi maydonda)") + "." + javob}
        if "html" in r.headers.get("content-type", ""):
            return {"ok": False, "error": ("Bu manzil 1C ning veb-sahifasini qaytardi, OData emas — bazada OData yoqilmagan "
                                           "(bulut 1C bo'lsa, xizmat ko'rsatuvchidan «OData publikatsiya» qilib berishni "
                                           "so'rang)." + javob)}
        if r.status_code == 404:
            return {"ok": False, "error": "1C: bu manzilda OData topilmadi (404) — OData yoqilmagan yoki baza nomi xato." + javob}
        return {"ok": False, "error": f"1C OData javob bermadi." + javob + " " + ONEC_HELP}
    c = {"app": "onec", "key": password or "", "user": user or "", "url": url, "jadvallar": len(sets),
         "qoshilgan": db.now(), "tekshirilgan": db.now()}
    db.kv_set("conn:onec", c)
    db.audit("boshliq", "connection_add", {"app": "onec", "host": u.hostname})
    apply()
    kat = [s for s in sets if str(s).startswith(("Catalog_", "Document_", "AccumulationRegister_"))]
    return {"ok": True, "ulanish": onec_public(c),
            "tahlil": f"1C ga ulandi: {len(sets)} ta jadval ({len(kat)} ta katalog/hujjat/registr). Faqat o'qish rejimi."}


def onec_public(c: dict) -> dict:
    return {"app": "onec", "nom": "1C (OData)", "ulangan": True, "host": urlparse(c.get("url", "")).hostname,
            "user": c.get("user"), "hint": _mask(c.get("key", "")), "jadvallar": c.get("jadvallar"),
            "qoshilgan": c.get("qoshilgan")}


# ------------------------------------------------------------------ Ofis kompyuteri (PC agent: 1C COM, KSB, fayllar)
def pc_keys() -> list[dict]:
    return (get("pc") or {}).get("qurilmalar") or []


def pc_auth(secret: str) -> bool:
    return pc_device(secret) is not None


def _sign_root() -> bytes:
    import hashlib
    return hashlib.sha256(("mudir-qurilma|" + settings.boss_token + "|" + settings.pc_secret).encode()).digest()


def signed_key(name: str, turi: str) -> str:
    """Imzolangan qurilma kaliti: server bazasi tozalansa ham (Render bepul tarifi) qurilma o'zi qayta kira oladi."""
    import base64
    body = base64.urlsafe_b64encode(f"{name}|{turi}|{secrets.token_hex(4)}".encode()).decode().rstrip("=")
    sig = hmac.new(_sign_root(), body.encode(), "sha256").hexdigest()[:40]
    return f"hs1.{body}.{sig}"


def _verify_signed(secret: str) -> dict | None:
    import base64
    try:
        _, body, sig = secret.split(".")
        if not hmac.compare_digest(sig, hmac.new(_sign_root(), body.encode(), "sha256").hexdigest()[:40]):
            return None
        name, turi, _n = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode().split("|")
    except Exception:  # noqa
        return None
    if secret in (db.kv_get("conn:pc_bekor") or []):           # egasi uzgan qurilma
        return None
    return {"name": name, "key": secret, "turi": turi}


def pc_device(secret: str) -> dict | None:
    """Kalit egasi: qurilma yozuvi ({"name", "turi"}) yoki .env umumiy kaliti uchun {} ; noto'g'ri bo'lsa None."""
    found = None
    for d in pc_keys():
        if hmac.compare_digest(secret or "", d.get("key", "")):
            found = d
    if found:
        return found
    if (secret or "").startswith("hs1."):
        d = _verify_signed(secret)
        if d:                                                    # baza tozalangan — qurilma ro'yxatga qaytadi
            db.kv_set("conn:pc", {"app": "pc", "qurilmalar": [x for x in pc_keys() if x.get("name") != d["name"]] +
                                  [{**d, "qoshilgan": db.now()}]})
            return d
    if secret and settings.pc_secret and hmac.compare_digest(secret, settings.pc_secret):
        return {}
    return None


def pc_make(name: str, turi: str) -> dict:
    """Ichki kod bilan ulangan qurilma uchun kalit (nom band bo'lsa raqam qo'shiladi)."""
    from .qurilma_nomi import pretty
    base = re.sub(r"[^A-Za-z0-9_-]", "-", pretty((name or turi).strip()))[:26].strip("-") or turi
    names = {d["name"] for d in pc_keys()}
    nm, i = base, 2
    while nm in names:
        nm, i = f"{base}-{i}", i + 1
    key = signed_key(nm, turi)
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": pc_keys() + [{"name": nm, "key": key, "turi": turi, "qoshilgan": db.now()}]})
    db.audit("egasi", "pc_pair", {"name": nm, "turi": turi})
    return {"name": nm, "key": key, "turi": turi}


def pc_new(name: str, server_url: str, onec_path: str = "", onec_user: str = "", onec_password: str = "",
           ksb_dir: str = "") -> dict:
    name = re.sub(r"[^A-Za-z0-9_-]", "-", (name or "ofis-pc").strip())[:30] or "ofis-pc"
    key = "mudirpc_" + secrets.token_urlsafe(32)
    devs = [d for d in pc_keys() if d.get("name") != name] + [{"name": name, "key": key, "turi": "kompyuter",
                                                                    "qoshilgan": db.now()}]
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": devs})
    db.audit("boshliq", "pc_key_new", {"name": name})
    cfg = {"server_url": server_url, "name": name, "secret": key, "turi": "kompyuter",
           "onec": {"com_progid": "V83.COMConnector",
                    "connection_string": (f'File="{onec_path}";Usr="{onec_user}";Pwd="{onec_password}"' if onec_path else "")},
           "ksb_export_dir": ksb_dir or "", "events_dir": "C:\\MUDIR\\events",
           "allowed_dirs": [d for d in [ksb_dir, "C:\\Users\\Public\\Documents"] if d],
           "apps": {"1c": "C:\\Program Files\\1cv8\\common\\1cestart.exe", "excel": "excel", "chrome": "chrome"},
           "allow_commands": False}
    return {"ok": True, "name": name, "config": cfg}


def pc_remove(name: str) -> dict:
    gone = [d.get("key") for d in pc_keys() if d.get("name") == name and str(d.get("key", "")).startswith("hs1.")]
    if gone:
        db.kv_set("conn:pc_bekor", (db.kv_get("conn:pc_bekor") or []) + gone)
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": [d for d in pc_keys() if d.get("name") != name]})
    db.audit("boshliq", "pc_key_remove", {"name": name})
    return {"ok": True}


def listing() -> dict:
    from .pc_hub import hub
    ig, oc, ws = get("instagram"), get("onec"), get("windsor")
    return {"sozlama": sozlama(),
            "windsor": windsor_public(ws) if ws else {"app": "windsor", "ulangan": False, "yordam": WINDSOR_HELP}, "instagram": instagram_public(ig) if ig else {"app": "instagram", "ulangan": False, "yordam": IG_HELP},
            "onec": onec_public(oc) if oc else {"app": "onec", "ulangan": False, "yordam": ONEC_HELP,
                                                "env": bool(_ENV.get("onec_odata_url"))},
            "pc": {"app": "pc", "qurilmalar": [{"name": d["name"], "qoshilgan": d.get("qoshilgan"), "turi": d.get("turi") or "kompyuter",
                                                "online": hub.is_online(d["name"])} for d in pc_keys()],
                   "online": hub.online, "oxirgi": hub.last_seen or db.kv_get("pc_last_seen")}}
