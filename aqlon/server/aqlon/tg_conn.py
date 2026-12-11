"""Telegram botni ilovadan ulash (Sozlamalar → «API kalitlar» ga @BotFather bergan token qo'yiladi).

- Token `getMe` bilan tekshiriladi va `kv` da `conn:telegram` sifatida saqlanadi (tashqariga faqat niqoblangan `hint`).
- Boshliq bog'lanishi: ilova bir martalik havola beradi `t.me/<bot>?start=<kod>` — shu havola bilan /start bosgan odam
  boshliq sifatida yoziladi (begona odam botni topib olsa ham boshliq bo'lib qololmaydi).
- Guruh: botni guruhga qo'shib, boshliq guruhda `/ulash` yozadi. Kanal: botni kanalga admin qilib, Sozlamalarda
  `@kanal` yoki `-100…` ID ni yozadi.
- `apply()` saqlangan sozlamani `settings` ga qo'yadi — messenger, bot va asboblar o'zgarishsiz ishlaydi.
  `.env` dagi TELEGRAM_* qiymatlar — zaxira (ilovada ulanmagan bo'lsa).
"""
import re
import secrets

import httpx

from . import db
from .config import settings

TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{30,50}$")
API = "https://api.telegram.org/bot{}/{}"
INVITE_RE = re.compile(r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/(?:\+|joinchat/)([A-Za-z0-9_-]{8,})/?$")
PUBLIC_RE = re.compile(r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/([A-Za-z][A-Za-z0-9_]{3,31})/?$")
_ENV = {}   # .env dagi boshlang'ich qiymatlar (ulanish o'chirilsa qaytariladi)


def _env_backup():
    if not _ENV:
        _ENV.update(token=settings.tg_token, boss=list(settings.tg_boss_ids), group=settings.tg_group_id,
                    channel=settings.tg_channel_id)


def get() -> dict | None:
    return db.kv_get("conn:telegram")


async def tg(token: str, method: str, **params) -> dict:
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(API.format(token, method), json=params)
        return r.json()
    except Exception as e:  # noqa
        return {"ok": False, "description": f"Telegram serveriga ulanib bo'lmadi ({type(e).__name__})"}


def apply():
    """Saqlangan ulanishni ishlayotgan sozlamaga qo'llaydi; bot obyekti yangilanadi."""
    _env_backup()
    c = get()
    if c and c.get("key"):
        settings.tg_token = c["key"]
        settings.tg_boss_ids = sorted({*map(int, c.get("boss_ids") or []), *_ENV["boss"]})
        settings.tg_group_id = c.get("group") or _ENV["group"]
        settings.tg_channel_id = c.get("channel") or _ENV["channel"]
    else:
        settings.tg_token, settings.tg_boss_ids = _ENV["token"], list(_ENV["boss"])
        settings.tg_group_id, settings.tg_channel_id = _ENV["group"], _ENV["channel"]
    from .bots import messenger
    if messenger._bot is not None and getattr(messenger._bot, "token", None) != settings.tg_token:
        messenger._bot = None


def link(c: dict) -> str:
    return f"https://t.me/{c.get('bot')}?start={c.get('code')}" if c.get("bot") and c.get("code") else ""


def public(c: dict) -> dict:
    from .connections import hint
    return {"app": "telegram", "nom": "Telegram bot", "ulangan": True, "hint": hint(c.get("key", "")),
            "bot": c.get("bot"), "bot_nomi": c.get("bot_nomi"), "boshliqlar": len(c.get("boss_ids") or []),
            "boshliq_idlar": list(c.get("boss_ids") or []), "kompaniya": "@" + str(c.get("bot") or ""),
            "guruh": c.get("group") or "", "guruh_nomi": c.get("group_title") or "", "kanal": c.get("channel") or "",
            "kanal_nomi": c.get("channel_title") or "",
            "guruh_havola": c.get("group_link") or "", "kanal_havola": c.get("channel_link") or "", "boshliq_havola": link(c), "qoshilgan": c.get("qoshilgan"),
            "tekshirilgan": c.get("tekshirilgan"), "holat": c.get("holat", "ok"),
            "guruh_oqiydi": (c.get("guruh_kirish") or {}).get("guruh_oqiydi"),
            "guruh_maslahat": (c.get("guruh_kirish") or {}).get("maslahat", "")}


async def add(token: str) -> dict:
    me = await tg(token, "getMe")
    if not me.get("ok"):
        return {"ok": False, "error": "Telegram tokeni ishlamadi: " + str(me.get("description") or "noto'g'ri token")
                + ". @BotFather → /mybots → bot → API Token dan to'liq nusxalang."}
    u = me["result"]
    old = get() or {}
    same = old.get("bot_id") == u.get("id")
    c = {"app": "telegram", "key": token, "bot_id": u.get("id"), "bot": u.get("username"), "bot_nomi": u.get("first_name"),
         "boss_ids": old.get("boss_ids", []) if same else [], "group": old.get("group", "") if same else "",
         "group_title": old.get("group_title", "") if same else "", "channel": old.get("channel", "") if same else "",
         "channel_title": old.get("channel_title", "") if same else "", "code": secrets.token_urlsafe(9).replace("-", "x"),
         "qoshilgan": db.now(), "tekshirilgan": db.now(), "holat": "ok"}
    db.kv_set("conn:telegram", c)
    apply()
    from .bots import worker_bot
    await worker_bot.restart()
    from .connections import hint
    db.audit("boshliq", "connection_add", {"app": "telegram", "bot": c["bot"], "hint": hint(token)})
    return {"ok": True, "ulanish": public(c),
            "tahlil": {"bot": f"@{c['bot']}", "keyingi_qadam": "Telegramda «boshliq havolasi» ni oching va Start bosing — "
                       "shundan keyin MUDIR sizga rasm, video, hujjat va ovoz yubora oladi."}}


async def set_config(group: str | None = None, channel: str | None = None, boss_ids: list | None = None) -> dict:
    """Guruh/kanalni qo'lda belgilash (va server bazasi tozalanganda ilovadan qayta tiklash)."""
    c = get()
    if not c:
        return {"ok": False, "error": "Avval Telegram bot tokenini qo'ying"}
    errs = []
    for field, val in (("group", group), ("channel", channel)):
        if val is None:
            continue
        val = val.strip()
        nom = 'Guruh' if field == 'group' else 'Kanal'
        inv = INVITE_RE.match(val)
        if inv:                                      # yopiq taklif havolasi: bot qo'shilganda o'zi ulanadi (maybe_bind)
            c[field + "_link"] = "https://t.me/+" + inv.group(1)
            c[field], c[field + "_title"] = "", ""
            continue
        pub = PUBLIC_RE.match(val)
        if pub:
            val = "@" + pub.group(1)
        if val and not re.match(r"^(@[A-Za-z0-9_]{4,32}|-?\d{5,20})$", val):
            errs.append(f"{nom}: havola (t.me/…), @nom yoki -100… ID kiriting"); continue
        if val:
            ch = await tg(c["key"], "getChat", chat_id=val)
            if not ch.get("ok"):
                errs.append(f"{'Guruh' if field == 'group' else 'Kanal'} topilmadi yoki bot unga qo'shilmagan: {ch.get('description')}")
                continue
            c[field], c[field + "_title"] = str(ch["result"]["id"]), ch["result"].get("title") or val
            c.pop(field + "_link", None)
        else:
            c[field], c[field + "_title"] = "", ""
            c.pop(field + "_link", None)
    if boss_ids:
        c["boss_ids"] = sorted({*map(int, c.get("boss_ids") or []), *(int(x) for x in boss_ids if str(x).lstrip("-").isdigit())})
    db.kv_set("conn:telegram", c)
    apply()
    return {"ok": not errs, "ulanish": public(c), **({"error": "; ".join(errs)} if errs else {})}


def bind_boss(code: str, uid: int) -> bool:
    c = get()
    if not c or not code or not secrets.compare_digest(code, c.get("code") or ""):
        return False
    c["boss_ids"] = sorted({*map(int, c.get("boss_ids") or []), int(uid)})
    db.kv_set("conn:telegram", c)
    db.audit("boshliq", "tg_boss_bind", {"uid": uid})
    apply()
    return True


async def maybe_bind(chat_id: int, title: str, chat_type: str) -> str | None:
    """Taklif havolasi saqlangan, lekin guruh/kanal hali ulanmagan bo'lsa — bot shu chatga qo'shilganda (yoki u yerdagi
    birinchi xabarda) uni ulaydi. Bot admin bo'lsa getChat havolasi bilan solishtiriladi. Ulangan maydon nomini qaytaradi."""
    c = get()
    field = "channel" if chat_type == "channel" else "group" if chat_type in ("group", "supergroup") else None
    if not c or not field or c.get(field):
        return None
    other = "group" if field == "channel" else "channel"
    if not c.get(field + "_link"):
        if not c.get(other + "_link"):
            return None
        c[field + "_link"] = c.pop(other + "_link")   # guruh havolasi kanal maydoniga yozilgan bo'lsa ham to'g'ri joyga
    try:
        ch = await tg(c["key"], "getChat", chat_id=chat_id)
        own = ((ch.get("result") or {}).get("invite_link") or "").rstrip("/")
    except Exception:  # noqa
        own = ""
    want = c[field + "_link"]
    if own and own.startswith("https://t.me/+") and own != want:
        db.audit("tizim", "tg_havola_mos_emas", {"chat": chat_id, "maydon": field})   # boshqa havola — baribir ulaymiz
    c[field], c[field + "_title"] = str(chat_id), title or ""
    db.kv_set("conn:telegram", c)
    db.audit("tizim", "tg_havola_ulandi", {"chat": chat_id, "maydon": field, "nom": title})
    apply()
    return field


def bind_first_group(chat_id: int, title: str) -> bool:
    """Guruh ham, taklif havolasi ham yo'q — bot qo'shilgan birinchi guruh ishchilar guruhi deb olinadi."""
    c = get()
    if not c or c.get("group") or c.get("group_link") or c.get("channel_link"):
        return False
    bind_group(chat_id, title)
    db.audit("tizim", "tg_guruh_ulandi", {"chat": chat_id, "nom": title})
    return True


def migrate(old_id: int, new_id: int) -> None:
    """Guruh supergroup'ga aylandi — Telegram yangi ID beradi; saqlangan xabarlar ham ko'chadi."""
    c = get()
    if c and str(c.get("group")) == str(old_id):
        c["group"] = str(new_id)
        db.kv_set("conn:telegram", c)
        apply()
    db.ex("UPDATE group_messages SET chat_id=? WHERE chat_id=?", (new_id, old_id))
    db.audit("tizim", "tg_guruh_kochdi", {"eski": old_id, "yangi": new_id})


async def group_access(c: dict) -> dict:
    """Bot guruhdagi oddiy xabarlarni ko'ra oladimi: privacy o'chiq yoki bot guruhda admin bo'lishi kerak."""
    me = await tg(c["key"], "getMe")
    read_all = bool((me.get("result") or {}).get("can_read_all_group_messages"))
    admin = False
    if c.get("group"):
        try:
            r = await tg(c["key"], "getChatMember", chat_id=c["group"], user_id=c.get("bot_id"))
            admin = (r.get("result") or {}).get("status") in ("administrator", "creator")
        except Exception:  # noqa
            pass
    ok = read_all or admin
    return {"guruh_oqiydi": ok, "privacy_ochiq": read_all, "guruhda_admin": admin,
            "maslahat": "" if ok else ("Bot guruhdagi oddiy xabarlarni ko'rmayapti. Yo'li: guruhda botni ADMIN qiling "
                                       "yoki @BotFather → /mybots → bot → Bot Settings → Group Privacy → Turn off, "
                                       "keyin botni guruhdan chiqarib qayta qo'shing.")}


async def refresh_access() -> dict:
    """Guruhni o'qiy olishini tekshirib saqlaydi (Sozlamalarda ogohlantirish uchun)."""
    c = get()
    if not c:
        return {}
    try:
        acc = await group_access(c)
    except Exception:  # noqa
        return {}
    c = get() or c
    c["guruh_kirish"] = acc
    db.kv_set("conn:telegram", c)
    return acc


def bind_group(chat_id: int, title: str) -> None:
    c = get()
    if c:
        c["group"], c["group_title"] = str(chat_id), title or ""
        db.kv_set("conn:telegram", c)
        apply()


async def check() -> dict:
    c = get()
    if not c:
        return {"ok": False, "error": "Ulanmagan"}
    me = await tg(c["key"], "getMe")
    c["tekshirilgan"], c["holat"] = db.now(), "ok" if me.get("ok") else str(me.get("description"))
    if me.get("ok"):
        try:
            c["guruh_kirish"] = await group_access(c)
        except Exception:  # noqa
            pass
    db.kv_set("conn:telegram", c)
    return {"ok": bool(me.get("ok")), "ulanish": public(c), **({} if me.get("ok") else {"error": c["holat"]})}


async def remove() -> dict:
    db.kv_del("conn:telegram")
    db.audit("boshliq", "connection_remove", {"app": "telegram"})
    apply()
    from .bots import worker_bot
    await worker_bot.restart()
    return {"ok": True}
