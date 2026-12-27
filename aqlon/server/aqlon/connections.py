"""Tashqi ilovalarni API kalit orqali ulash (Sozlamalar → «API kalitlar»).

Boshliq ilovadan olingan kalitni qo'yadi; MUDIR kalit ko'rinishidan ilovani aniqlaydi (masalan `hodim_<kompaniya>_...`),
ulanishni tekshiradi, kompaniyani bilib oladi, ma'lumotlarni bazaga tortadi va qisqa tahlil qaytaradi.
Kalit faqat server bazasida saqlanadi; tashqariga faqat niqoblangan ko'rinishi (`hint`) chiqadi.
"""
import re

from . import db

APPS = {
    "hodim": {
        "nom": "HODIM davomat",
        "re": re.compile(r"^hodim_([a-z0-9-]{1,40})_[A-Za-z0-9_-]{43}$"),
        "url": "https://restless-sea-0d68hodim-push.coresani5.workers.dev/api/agent",
    },
    "elchi": {
        "nom": "Elchi savdo agentlari",
        "re": re.compile(r"^elchi_[A-Za-z0-9_-]{20,80}$"),
        "url": "https://elchi.coresani5.workers.dev",
    },
}


def detect(key: str) -> tuple[str, str] | None:
    """Kalitdan (ilova, kompaniya_kodi) ni aniqlaydi."""
    key = (key or "").strip()
    for app, a in APPS.items():
        m = a["re"].match(key)
        if m:
            return app, (m.group(1) if m.groups() else app)
    return None


def hint(key: str) -> str:
    return key[: key.rfind("_") + 5] + "…" + key[-4:] if key else ""


def get(app: str) -> dict | None:
    return db.kv_get("conn:" + app)


def creds(app: str) -> tuple[str, str] | None:
    c = get(app)
    return (c["url"], c["key"]) if c and c.get("key") else None


def public(c: dict) -> dict:
    return {k: v for k, v in c.items() if k != "key"} | {"hint": hint(c.get("key", ""))}


def listing() -> list:
    from . import tg_conn
    t = tg_conn.get()
    out = [tg_conn.public(t) if t else {"app": "telegram", "nom": "Telegram bot", "ulangan": False}]
    for app, a in APPS.items():
        c = get(app)
        out.append(public(c) if c else {"app": app, "nom": a["nom"], "ulangan": False})
    return out


async def add(key: str) -> dict:
    key = (key or "").strip().strip('"').strip("'")
    if key.lower().startswith("bearer "):
        key = key[7:].strip()
    from . import tg_conn
    if tg_conn.TOKEN_RE.match(key):                 # @BotFather tokeni: 123456789:AA...
        return await tg_conn.add(key)
    found = detect(key)
    if not found:
        return {"ok": False, "error": "Kalit tanilmadi. HODIM kaliti (hodim_... bilan boshlanadi), Elchi kaliti (elchi_...) yoki "
                                      "Telegram bot tokeni (@BotFather bergan 123456789:AA... ko'rinishida) ni to'liq nusxalab qo'ying."}
    app, cid = found
    if app == "elchi":
        return await _add_elchi(key)
    from .integrations import hodim
    url = APPS[app]["url"]
    info = await hodim.call("info", url=url, key=key)
    if not info.get("ok"):
        return {"ok": False, "error": info.get("error") or "Ulanib bo'lmadi"}
    cos = info.get("companies") or []
    co = next((c for c in cos if c.get("cid") == cid), cos[0] if cos else {})
    conn = {"app": app, "nom": APPS[app]["nom"], "ulangan": True, "key": key, "url": url, "cid": co.get("cid", cid),
            "kompaniya": co.get("name") or cid, "ilova": info.get("app"), "versiya": info.get("version"),
            "qoshilgan": db.now(), "tekshirilgan": db.now()}
    db.kv_set("conn:" + app, conn)
    db.audit("boshliq", "connection_add", {"app": app, "cid": conn["cid"], "hint": hint(key)})
    # birinchi tahlil: bugungi holat va oylik jamlanma
    today = await hodim.today()
    month = await hodim.month(db.local_now().strftime("%Y-%m"))
    tahlil = {"bugun": today.get("qisqa") or today.get("error"),
              "oy": ({"o'z_vaqtida_foiz": month["jami"].get("onTimePct"), "kechikishlar": month["jami"].get("lateCount"),
                      "kelmagan_kunlar": month["jami"].get("absent"), "eng_kop_kechikkanlar": month.get("eng_kop_kechikkanlar")}
                     if month.get("ok") else month.get("error"))}
    return {"ok": True, "ulanish": public(conn), "tahlil": tahlil}


async def _add_elchi(key: str) -> dict:
    from .integrations import elchi
    url = APPS["elchi"]["url"]
    info = await elchi.info(url=url, key=key)
    if not info.get("ok"):
        return {"ok": False, "error": info.get("error") or "Elchi ga ulanib bo'lmadi"}
    conn = {"app": "elchi", "nom": APPS["elchi"]["nom"], "ulangan": True, "key": key, "url": url, "cid": "elchi", "api": info.get("api") or "agent",
            "kompaniya": info.get("kompaniya") or "Elchi", "ilova": info.get("app"), "versiya": info.get("version"),
            "qoshilgan": db.now(), "tekshirilgan": db.now()}
    db.kv_set("conn:elchi", conn)
    db.audit("boshliq", "connection_add", {"app": "elchi", "hint": hint(key)})
    t = await elchi.analyze(7)
    if conn["api"] == "v1":
        x = info.get("xulosa") or {}
        tahlil = {"qisqa": (f"Ulandi (Elchi API v1). {x.get('dokonlar', 0)} ta do'kon, bugun {x.get('tashriflar', 0)} tashrif, "
                            f"{x.get('zakazlar', 0)} zakaz. Oxirgi 7 kun: {t.get('tashriflar_soni', 0)} tashrif, {t.get('zakazlar_soni', 0)} zakaz.")
                  if t.get("ok") else t.get("error"), "agentlar": (t.get("agentlar_natijasi") or [])[:5]}
        return {"ok": True, "ulanish": public(conn), "tahlil": tahlil}
    j = t.get("jami") or {}
    tahlil = {"qisqa": (f"{info.get('agentlar', 0)} ta agent, {info.get('mijozlar', 0)} ta do'kon. Oxirgi 7 kun: {j.get('tashriflar', 0)} tashrif, "
                        f"{j.get('zakazlar', 0)} zakaz, tashrifdan zakaz {j.get('tashrifdan_zakaz_foiz', 0)}%.") if t.get("ok") else t.get("error"),
              "agentlar": (t.get("agentlar") or [])[:5]}
    return {"ok": True, "ulanish": public(conn), "tahlil": tahlil}


async def check(app: str) -> dict:
    if app == "telegram":
        from . import tg_conn
        return await tg_conn.check()
    c = get(app)
    if not c:
        return {"ok": False, "error": "Ulanmagan"}
    from .integrations import elchi, hodim
    info = await (elchi.info(url=c["url"], key=c["key"]) if app == "elchi" else hodim.call("info", url=c["url"], key=c["key"]))
    if app == "elchi" and info.get("api"):
        c["api"] = info["api"]
    c["tekshirilgan"] = db.now()
    c["holat"] = "ok" if info.get("ok") else info.get("error")
    db.kv_set("conn:" + app, c)
    return {"ok": bool(info.get("ok")), "ulanish": public(c), **({} if info.get("ok") else {"error": info.get("error")})}


async def remove(app: str) -> dict:
    if app == "telegram":
        from . import tg_conn
        return await tg_conn.remove()
    c = get(app)
    db.kv_del("conn:" + app)
    if c:
        db.audit("boshliq", "connection_remove", {"app": app, "cid": c.get("cid")})
    return {"ok": True}
