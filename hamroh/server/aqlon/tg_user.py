"""Shaxsiy Telegram akkaunti (MTProto, Telethon) — egasining O'Z akkaunti nomidan ishlash.

Bot emas: HAMROH egasining chatlarini o'qiy oladi (o'qilmaganlar, kimdan nima keldi), qidiradi va egasi
tasdiqlagandan keyin uning nomidan xabar yuboradi. Ulash: Sozlamalar → «Shaxsiy Telegram» — telefon raqami,
Telegram yuborgan kod (va 2 bosqichli parol bo'lsa — u ham). api_id/api_hash: my.telegram.org → API development tools
(yoki .env: TELEGRAM_API_ID, TELEGRAM_API_HASH).

Sessiya satri server bazasida saqlanadi — u akkauntga to'liq kirish beradi, shuning uchun hech qachon tashqariga chiqmaydi.
Telegram'da: Sozlamalar → Qurilmalar ro'yxatida "HAMROH" ko'rinadi, istalgan payt o'sha yerdan uzib qo'yish mumkin.
"""
import logging
import os

from . import db

log = logging.getLogger("aqlon.tg_user")
KV = "conn:tguser"
_pending: dict = {}          # telefon -> {"client", "hash", "api_id", "api_hash"}
_client = None


def _cfg() -> dict:
    return db.kv_get(KV) or {}


def enabled() -> bool:
    return bool(_cfg().get("session"))


def public() -> dict:
    c = _cfg()
    return {"ulangan": bool(c.get("session")), "ism": c.get("ism"), "username": c.get("username"),
            "telefon": (c.get("telefon") or "")[:4] + "•••" + (c.get("telefon") or "")[-2:] if c.get("telefon") else None,
            "env_api": bool((os.getenv("TELEGRAM_API_ID") or os.getenv("TG_API_ID")) and (os.getenv("TELEGRAM_API_HASH") or os.getenv("TG_API_HASH")))}


def _api(api_id=None, api_hash=None) -> tuple[int, str]:
    c = _cfg()
    aid = api_id or c.get("api_id") or (os.getenv("TELEGRAM_API_ID") or os.getenv("TG_API_ID"))
    ah = api_hash or c.get("api_hash") or (os.getenv("TELEGRAM_API_HASH") or os.getenv("TG_API_HASH"))
    if not aid or not ah:
        raise ValueError("api_id va api_hash kerak: my.telegram.org → API development tools (bir marta, bepul)")
    return int(aid), str(ah)


def _tl():
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
    except ImportError as e:
        raise RuntimeError("Serverda telethon o'rnatilmagan (requirements.txt)") from e
    return TelegramClient, StringSession


async def start(phone: str, api_id=None, api_hash=None) -> dict:
    TelegramClient, StringSession = _tl()
    try:
        aid, ah = _api(api_id, api_hash)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    phone = "+" + "".join(ch for ch in phone if ch.isdigit())
    cl = TelegramClient(StringSession(), aid, ah, device_model="HAMROH", app_version="1.0")
    await cl.connect()
    try:
        sent = await cl.send_code_request(phone)
    except Exception as e:  # noqa
        await cl.disconnect()
        return {"ok": False, "error": f"Kod yuborilmadi: {e}"}
    _pending[phone] = {"client": cl, "hash": sent.phone_code_hash, "api_id": aid, "api_hash": ah}
    return {"ok": True, "telefon": phone, "izoh": "Telegram ilovangizga kod keldi — uni kiriting."}


async def confirm(phone: str, code: str, password: str = "") -> dict:
    phone = "+" + "".join(ch for ch in phone if ch.isdigit())
    p = _pending.get(phone)
    if not p:
        return {"ok": False, "error": "Avval telefon raqamini kiritib kod so'rang"}
    cl = p["client"]
    try:
        from telethon.errors import SessionPasswordNeededError
        try:
            await cl.sign_in(phone=phone, code=code.strip(), phone_code_hash=p["hash"])
        except SessionPasswordNeededError:
            if not password:
                return {"ok": False, "parol_kerak": True, "error": "Akkauntda 2 bosqichli parol bor — uni ham kiriting"}
            await cl.sign_in(password=password)
        me = await cl.get_me()
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Kirish bo'lmadi: {e}"}
    db.kv_set(KV, {"app": "tguser", "session": cl.session.save(), "api_id": p["api_id"], "api_hash": p["api_hash"],
                   "telefon": phone, "ism": " ".join(x for x in (me.first_name, me.last_name) if x),
                   "username": me.username, "ulangan": db.now()})
    await cl.disconnect()
    _pending.pop(phone, None)
    db.audit("egasi", "tguser_connect", {"username": me.username})
    return {"ok": True, "ism": me.first_name, "username": me.username}


async def disconnect() -> dict:
    global _client
    c = _cfg()
    if c.get("session"):
        try:
            cl = await _get()
            await cl.log_out()
        except Exception:  # noqa
            pass
    _client = None
    db.kv_set(KV, {"app": "tguser"})
    return {"ok": True}


async def _get():
    global _client
    if _client and _client.is_connected():
        return _client
    TelegramClient, StringSession = _tl()
    c = _cfg()
    if not c.get("session"):
        raise RuntimeError("Shaxsiy Telegram ulanmagan: Sozlamalar → Ulanishlar → «Shaxsiy Telegram»")
    _client = TelegramClient(StringSession(c["session"]), int(c["api_id"]), c["api_hash"],
                             device_model="HAMROH", app_version="1.0")
    await _client.connect()
    if not await _client.is_user_authorized():
        log.warning("Shaxsiy Telegram sessiyasi bekor qilingan (Telegram > Qurilmalar dan chiqarilgan yoki boshqa joyda "
                    "bir vaqtda ishlatilgan)")
        raise RuntimeError("Telegram sessiyasi tugagan — Sozlamalarda qayta ulang")
    return _client


async def close() -> None:
    """Server to'xtaganda: aloqani uzish (sessiya saqlanadi, chiqish emas)."""
    global _client
    if _client is not None:
        try:
            await _client.disconnect()
        except Exception:  # noqa
            pass
        _client = None


def _who(e) -> str:
    if e is None:
        return "?"
    t = getattr(e, "title", None)
    if t:
        return t
    n = " ".join(x for x in (getattr(e, "first_name", None), getattr(e, "last_name", None)) if x)
    return n or (("@" + e.username) if getattr(e, "username", None) else str(getattr(e, "id", "?")))


def _kind(d) -> str:
    return "kanal" if d.is_channel and not d.is_group else "guruh" if d.is_group else "shaxsiy"


async def _find(cl, chat: str):
    chat = (chat or "").strip()
    if chat.lstrip("-").isdigit():
        return await cl.get_entity(int(chat))
    if chat.startswith("@") or chat.startswith("+"):
        return await cl.get_entity(chat)
    low = chat.lower()
    async for d in cl.iter_dialogs(limit=300):
        if low in (d.name or "").lower():
            return d.entity
    raise ValueError(f"'{chat}' nomli suhbat topilmadi")


async def _files(ids, korinish: str = "") -> list:
    """Fayl id(lar)i (rasm_yasash, skrinshot, egasi yuborgan fayl) -> Telethon uchun nomli baytlar.
    Audio — ovozli xabar (OGG/Opus), korinish=yumaloq — kvadrat yumaloq video sifatida tayyorlanadi."""
    import asyncio
    import io

    from . import media, mediaconv
    out = []
    for rid in [x.strip() for x in str(ids or "").replace(";", ",").split(",") if x.strip()][:10]:
        g = media.get(rid)
        if not g:
            raise ValueError(f"Fayl topilmadi: {rid}")
        data, mime, name = g[0], g[1] or "", g[2] or f"fayl_{rid}"
        kind = ""
        if korinish == "yumaloq" and (mime.startswith("video/") or mime.startswith("image/")):
            data = await asyncio.to_thread(mediaconv.image_to_round_video if mime.startswith("image/") else mediaconv.round_video,
                                           *((data,) if mime.startswith("image/") else (data, 512, mediaconv.ext(mime, name))))
            name, kind = "hamroh.mp4", "yumaloq"
        elif korinish != "hujjat" and (mime.startswith("audio/") or korinish == "ovozli"):
            if mime != "audio/ogg":
                data = await asyncio.to_thread(mediaconv.to_voice, data, mediaconv.ext(mime, name))
            name, kind = "hamroh.ogg", "ovozli"
        bio = io.BytesIO(data)
        bio.name = name
        bio.kind = kind
        out.append(bio)
    return out


async def run(amal: str, a: dict) -> dict:
    """Agent asbobi: dialoglar | oqilmagan | xabarlar | qidir | yubor."""
    try:
        cl = await _get()
        n = max(1, min(int(a.get("soni") or 15), 50))
        if amal in ("dialoglar", "oqilmagan"):
            out = []
            async for d in cl.iter_dialogs(limit=200 if amal == "oqilmagan" else n):
                if amal == "oqilmagan" and (not d.unread_count or d.archived):
                    continue
                m = d.message
                out.append({"chat": d.name, "id": d.id, "tur": _kind(d), "oqilmagan": d.unread_count,
                            "oxirgi": (m.message or "[media]")[:200] if m else "", "vaqt": m.date.isoformat()[:16] if m else None})
                if len(out) >= n:
                    break
            return {"ok": True, "suhbatlar": out, "jami_oqilmagan": sum(x["oqilmagan"] for x in out)}
        if amal == "xabarlar":
            ent = await _find(cl, a.get("chat", ""))
            msgs = []
            async for m in cl.iter_messages(ent, limit=n):
                msgs.append({"kim": "men" if m.out else _who(await m.get_sender()), "matn": (m.message or "[media]")[:1000],
                             "vaqt": m.date.isoformat()[:16]})
            if a.get("oqildi"):
                await cl.send_read_acknowledge(ent)
            return {"ok": True, "chat": _who(ent), "xabarlar": list(reversed(msgs))}
        if amal == "qidir":
            res = []
            async for m in cl.iter_messages(None, search=a.get("q", ""), limit=n):
                res.append({"chat": _who(await m.get_chat()), "matn": (m.message or "")[:300], "vaqt": m.date.isoformat()[:16]})
            return {"ok": True, "topildi": res}
        if amal == "ovozli_yubor":                    # matnni HAMROH ovozida o'qib, haqiqiy ovozli xabar qilib yuboradi
            import asyncio
            import io

            from . import mediaconv, voice
            if not a.get("matn"):
                return {"ok": False, "error": "Ovozli xabar uchun matn yo'q"}
            ent = await _find(cl, a.get("chat", ""))
            mp3 = await voice.tts(a["matn"])
            if not mp3:
                return {"ok": False, "error": "Ovoz yasab bo'lmadi (TTS ishlamadi) — matn sifatida yuborishim mumkin"}
            bio = io.BytesIO(await asyncio.to_thread(mediaconv.to_voice, mp3, ".mp3"))
            bio.name = "hamroh.ogg"
            m = await cl.send_file(ent, bio, voice_note=True)
            db.audit("hamroh", "tguser_voice", {"chat": _who(ent)})
            return {"ok": True, "yuborildi": _who(ent), "tur": "ovozli xabar", "id": m.id}
        if amal == "kontakt":                         # qo'ng'iroq uchun: username / telefon raqami
            ent = await _find(cl, a.get("chat", ""))
            return {"ok": True, "ism": _who(ent), "username": getattr(ent, "username", None),
                    "telefon": ("+" + ent.phone) if getattr(ent, "phone", None) else None, "id": ent.id}
        if amal == "yubor":
            ent = await _find(cl, a.get("chat", ""))
            files = await _files(a.get("fayl"), a.get("korinish") or "")
            if files:
                special = [f for f in files if f.kind]
                plain = [f for f in files if not f.kind]
                m = None
                for f in special:                       # ovozli / yumaloq — har biri alohida, Telegramning o'z ko'rinishida
                    m = await cl.send_file(ent, f, voice_note=f.kind == "ovozli", video_note=f.kind == "yumaloq")
                if plain:
                    m = await cl.send_file(ent, plain if len(plain) > 1 else plain[0], caption=a.get("matn") or None)
                elif a.get("matn"):
                    await cl.send_message(ent, a["matn"])
                m = m[0] if isinstance(m, list) else m
            else:
                if not a.get("matn"):
                    return {"ok": False, "error": "Yuboriladigan matn yoki fayl yo'q"}
                m = await cl.send_message(ent, a.get("matn", ""))
            db.audit("hamroh", "tguser_send", {"chat": _who(ent)})
            return {"ok": True, "yuborildi": _who(ent), "id": m.id}
        return {"ok": False, "error": f"Noma'lum amal: {amal}"}
    except Exception as e:  # noqa
        log.warning("tg_user %s: %s", amal, e)
        return {"ok": False, "error": str(e)}
