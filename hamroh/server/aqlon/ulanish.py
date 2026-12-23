"""Sozlamalar → «Ulanishlar markazi»: Instagram, 1C (OData), ofis kompyuteri (1C COM + KSB) ni ilovadan ulash.

Har biri `kv` da `conn:<ilova>` sifatida saqlanadi (shifrlangan doimiy omborga ham — `vault`), `apply()` esa saqlangan
qiymatlarni ishlayotgan `settings` ga qo'yadi: mavjud integratsiya kodlari o'zgarishsiz ishlayveradi.
Tashqariga hech qachon to'liq kalit/parol chiqmaydi — faqat niqoblangan ko'rinish.
1C faqat O'QISH uchun ulanadi.
"""
import hmac
import ipaddress
import re
import secrets
import time
from urllib.parse import urlparse

import httpx

from . import db
from .config import settings

_ENV: dict = {}


def _mask(s: str) -> str:
    return (s[:4] + "…" + s[-4:]) if s and len(s) > 10 else ("•••" if s else "")


def get(app: str) -> dict | None:
    return db.kv_get("conn:" + app)


def apply() -> None:
    """Saqlangan ulanishlarni `settings` ga qo'llaydi (.env qiymatlari — zaxira)."""
    if not _ENV:
        _ENV.update(pilot=settings.pilot_mode, tasdiqsiz=settings.no_confirm, windsor_key=settings.windsor_key,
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
    settings.no_confirm = bool(sz["tasdiqsiz"]) if isinstance(sz.get("tasdiqsiz"), bool) else _ENV["tasdiqsiz"]


def sozlama() -> dict:
    return {"pilot": settings.pilot_mode, "avto_fayl": settings.auto_send_files, "tasdiqsiz": settings.no_confirm}


def set_sozlama(pilot: bool | None = None, avto_fayl: bool | None = None, tasdiqsiz: bool | None = None) -> dict:
    """Boshliq ilovadan: pilot rejimi va fayllarni tasdiqsiz yuborish (doimiy omborda ham saqlanadi)."""
    sz = get("sozlama") or {"app": "sozlama"}
    if pilot is not None:
        sz["pilot"] = bool(pilot)
    if avto_fayl is not None:
        sz["avto_fayl"] = bool(avto_fayl)
    if tasdiqsiz is not None:
        sz["tasdiqsiz"] = bool(tasdiqsiz)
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
             "interfeys OData» belgilang. Manzil: https://<server>/<baza>/odata/standard.odata. Faqat o'qish huquqli "
             "alohida foydalanuvchi oching.")


def _private(host: str) -> bool:
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".lan"):
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


async def onec_add(url: str, user: str, password: str) -> dict:
    url = (url or "").strip().rstrip("/")
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return {"ok": False, "error": "Manzil http(s)://… ko'rinishida bo'lsin. " + ONEC_HELP}
    if _private(u.hostname):
        return {"ok": False, "error": "Bu ichki tarmoq manzili — internetdagi server unga yeta olmaydi. Bunday holda "
                                      "«Ofis kompyuteri» bo'limi orqali ulang (1C shu kompyuterdan o'qiladi)."}
    if not url.lower().endswith("standard.odata"):
        url += "/odata/standard.odata" if "/odata" not in url.lower() else ""
    try:
        async with httpx.AsyncClient(auth=(user or "", password or ""), timeout=25) as c:
            r = await c.get(url + "/", params={"$format": "json"})
    except Exception as e:  # noqa
        return {"ok": False, "error": f"1C serveriga ulanib bo'lmadi ({type(e).__name__}). " + ONEC_HELP}
    if r.status_code == 401:
        return {"ok": False, "error": "1C: login yoki parol noto'g'ri"}
    try:
        sets = [x.get("name") or x.get("url") for x in r.json().get("value", [])]
    except Exception:  # noqa
        sets = None
    if r.status_code != 200 or sets is None:
        return {"ok": False, "error": f"1C OData javob bermadi (HTTP {r.status_code}). " + ONEC_HELP}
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
    return hashlib.sha256(("hamroh-qurilma|" + settings.boss_token + "|" + settings.pc_secret).encode()).digest()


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
    base = re.sub(r"[^A-Za-z0-9_-]", "-", (name or turi).strip())[:26] or turi
    names = {d["name"] for d in pc_keys()}
    nm, i = base, 2
    while nm in names:
        nm, i = f"{base}-{i}", i + 1
    key = signed_key(nm, turi)
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": pc_keys() + [{"name": nm, "key": key, "turi": turi, "qoshilgan": db.now()}]})
    db.audit("egasi", "pc_pair", {"name": nm, "turi": turi})
    return {"name": nm, "key": key, "turi": turi}


def pc_new(name: str, server_url: str, turi: str = "noutbuk") -> dict:
    """Qurilma (noutbuk / telefon / web mehmon) uchun alohida kalit va config.json.
    Kalit IMZOLANGAN (hs1.) — server qayta ishga tushsa yoki bazasi tozalansa ham qurilma o'zi qayta ulanadi."""
    turi = turi if turi in ("telefon", "web") else "noutbuk"
    name = re.sub(r"[^A-Za-z0-9_-]", "-", (name or turi).strip())[:30] or turi
    key = signed_key(name, turi)
    devs = [d for d in pc_keys() if d.get("name") != name] + [{"name": name, "key": key, "turi": turi, "qoshilgan": db.now()}]
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": devs})
    db.audit("boshliq", "pc_key_new", {"name": name, "turi": turi})
    cfg = {"server_url": server_url, "name": name, "secret": key, "turi": turi}
    if turi == "noutbuk":
        cfg.update({"allowed_dirs": ["~/Documents", "~/Downloads", "~/Desktop", "~/Pictures"],
                    "apps": {"chrome": "chrome", "telegram": "telegram", "vscode": "code", "excel": "excel"},
                    "allow_commands": False})
    else:
        cfg.update({"allow_sms": True, "allow_call": True})
    return {"ok": True, "name": name, "turi": turi, "config": cfg}


def pc_remove(name: str) -> dict:
    gone = [d.get("key") for d in pc_keys() if d.get("name") == name and str(d.get("key", "")).startswith("hs1.")]
    if gone:
        db.kv_set("conn:pc_bekor", (db.kv_get("conn:pc_bekor") or []) + gone)
    db.kv_set("conn:pc", {"app": "pc", "qurilmalar": [d for d in pc_keys() if d.get("name") != name]})
    db.audit("boshliq", "pc_key_remove", {"name": name})
    return {"ok": True}


def pc_clean() -> dict:
    """Takroriy/eski nusxalarni tozalaydi: hozir ulanmagan yozuvlarni ro'yxatdan oladi, LEKIN bekor qilmaydi —
    agenti hali o'rnatilgan haqiqiy qurilma imzolangan kaliti (hs1.) bilan qayta ulanganda o'zi ro'yxatga qaytadi."""
    from .pc_hub import hub
    online = set(hub.online)
    keep, olib = [], []
    for d in pc_keys():
        (keep if d.get("name") in online else olib).append(d)
    if olib:
        db.kv_set("conn:pc", {"app": "pc", "qurilmalar": keep})
        db.audit("boshliq", "pc_clean", {"olingan": [d.get("name") for d in olib]})
    return {"ok": True, "tozalandi": len(olib), "qoldi": len(keep),
            "olingan": [d.get("name") for d in olib]}


# ------------------------------------------------------------------ rozilik bilan ulash (taklif havolasi)
# Egasi begona qurilmaga KIRA OLMAYDI. Faqat taklif havolasi yuboradi; qurilma egasi ochib, "roziman"
# desagina — o'sha qurilma uchun kalit beriladi va u HAMROH agentini o'rnatib ulanadi. Rozilik — majburiy.
def _taklif_all() -> dict:
    return db.kv_get("conn:pc_taklif") or {}


def pc_invite(turi: str = "web", izoh: str = "") -> dict:
    """Bir martalik taklif tokeni yaratadi (48 soat amal qiladi)."""
    turi = turi if turi in ("telefon", "noutbuk", "mac", "web") else "web"
    token = secrets.token_urlsafe(12)
    allt = _taklif_all()
    # eski (amali o'tgan yoki ko'p) tokenlarni tozalab turamiz
    now = time.time()
    allt = {k: v for k, v in allt.items() if now - (v.get("ts") or 0) < 48 * 3600}
    allt[token] = {"turi": turi, "izoh": (izoh or "")[:140], "holat": "kutmoqda", "ts": now, "name": ""}
    for k in list(allt)[:-40]:                      # ko'pi bilan 40 ta token saqlaymiz
        allt.pop(k, None)
    db.kv_set("conn:pc_taklif", allt)
    db.audit("boshliq", "pc_invite", {"token": token[:4] + "…", "turi": turi})
    return {"ok": True, "token": token, "turi": turi}


def pc_invite_get(token: str) -> dict | None:
    v = _taklif_all().get(token)
    if not v:
        return None
    if time.time() - (v.get("ts") or 0) >= 48 * 3600:
        return {**v, "holat": "muddati_otgan"}
    return v


def pc_invites() -> list[dict]:
    now = time.time()
    out = []
    for t, v in sorted(_taklif_all().items(), key=lambda kv: -(kv[1].get("ts") or 0)):
        otgan = now - (v.get("ts") or 0) >= 48 * 3600
        out.append({"token": t, "turi": v.get("turi"), "izoh": v.get("izoh"),
                    "holat": "muddati_otgan" if otgan and v.get("holat") == "kutmoqda" else v.get("holat"),
                    "name": v.get("name") or ""})
    return out


def pc_invite_answer(token: str, rozi: bool, name: str, server_url: str) -> dict:
    """Taklif qilingan qurilma egasining javobi. Rozi bo'lsa — o'sha qurilma uchun kalit/config beriladi."""
    allt = _taklif_all()
    v = allt.get(token)
    if not v:
        return {"ok": False, "xato": "Bunday taklif topilmadi"}
    if time.time() - (v.get("ts") or 0) >= 48 * 3600:
        return {"ok": False, "xato": "Taklif muddati o'tgan"}
    if v.get("holat") == "qabul":
        return {"ok": False, "xato": "Bu taklif allaqachon qabul qilingan"}
    if not rozi:
        v["holat"] = "rad"
        db.kv_set("conn:pc_taklif", allt)
        return {"ok": True, "holat": "rad"}
    nd = pc_new(name or ("mehmon-" + token[:4]), server_url, v.get("turi") or "noutbuk")
    v["holat"] = "qabul"
    v["name"] = nd["name"]
    db.kv_set("conn:pc_taklif", allt)
    db.audit("mehmon", "pc_invite_accept", {"name": nd["name"]})
    return {"ok": True, "holat": "qabul", "name": nd["name"], "turi": nd["turi"], "config": nd["config"]}


def listing() -> dict:
    from .pc_hub import hub
    ig, oc, ws = get("instagram"), get("onec"), get("windsor")
    devs = [{"name": d["name"], "qoshilgan": d.get("qoshilgan"), "turi": d.get("turi") or hub.kind(d["name"]),
             "online": d["name"] in hub.online} for d in pc_keys()]
    nomlari = {d["name"] for d in pc_keys()}
    # Bir xil kalit bilan 2 xil jismoniy qurilma ulansa, server ularni avtomatik "-2" kabi
    # nom bilan ajratadi (pc_hub.serve); bunday nomning bazada alohida yozuvi bo'lmaydi —
    # ro'yxatda ko'rinib, boshqarilishi uchun shu yerda "vaqtinchalik" qator sifatida qo'shamiz.
    for nm in hub.online:
        if nm not in nomlari:
            devs.append({"name": nm, "qoshilgan": None, "turi": hub.kind(nm), "online": True, "vaqtinchalik": True})
    return {"sozlama": sozlama(),
            "windsor": windsor_public(ws) if ws else {"app": "windsor", "ulangan": False, "yordam": WINDSOR_HELP}, "instagram": instagram_public(ig) if ig else {"app": "instagram", "ulangan": False, "yordam": IG_HELP},
            "pc": {"app": "pc", "qurilmalar": devs,
                   "online": hub.online, "oxirgi": hub.last_seen or db.kv_get("pc_last_seen")}}
