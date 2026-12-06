"""Telegram orqali xabar yuborish (ishchilar, boshliq, guruh, kanal)."""
import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, BufferedInputFile

from .. import db
from ..config import settings

_bot: Bot | None = None
log = logging.getLogger("aqlon.messenger")


def bot() -> Bot | None:
    global _bot
    if _bot is None and settings.tg_token:
        _bot = Bot(settings.tg_token, default=DefaultBotProperties(parse_mode="Markdown"))
    return _bot


async def send_text(chat_id, text: str, kb=None) -> bool:
    b = bot()
    if not b or not chat_id:
        return False
    try:
        await b.send_message(chat_id, text, reply_markup=kb)
        return True
    except Exception:
        try:  # Markdown xatosi bo'lsa oddiy matn
            await b.send_message(chat_id, text, reply_markup=kb, parse_mode=None)
            return True
        except Exception as e:  # noqa
            db.audit("bot", "send_fail", {"chat": chat_id, "err": str(e)})
            return False


async def send_photo(chat_id, photo: bytes, caption: str = "", name: str = "rasm.jpg") -> bool:
    b = bot()
    if not b or not chat_id:
        return False
    try:
        await b.send_photo(chat_id, BufferedInputFile(photo, name), caption=caption[:1024] or None)
        db.audit("boshliq", "tg_photo", {"chat": chat_id, "caption": caption[:200]})
        return True
    except Exception as e:  # noqa
        log.warning("Rasm yuborilmadi %s: %s", chat_id, e)
        return False


async def send_file(chat_id, data: bytes, mime: str, name: str, caption: str = "", korinish: str = "") -> dict:
    """Istalgan faylni turiga mos yuborish: rasm, video, audio (mp3/m4a — pleer), ovozli xabar (ogg), qolgani hujjat.
    korinish: "yumaloq" — yumaloq video (video yoki rasmdan), "ovozli" — ovozli xabar (audio yoki videoning ovozidan),
    "hujjat" — o'zgartirmasdan fayl sifatida."""
    import asyncio
    from .. import mediaconv
    b = bot()
    if not b or not chat_id:
        return {"ok": False, "error": "Telegram bot yoki qabul qiluvchi sozlanmagan"}
    cap = (caption or "")[:1024] or None
    try:
        if korinish == "yumaloq":
            if mime.startswith("image/"):
                vid = await asyncio.to_thread(mediaconv.image_to_round_video, data)
            elif mime.startswith("video/"):
                vid = await asyncio.to_thread(mediaconv.round_video, data, 512, mediaconv.ext(mime, name))
            else:
                return {"ok": False, "error": "Yumaloq video faqat video yoki rasmdan yasaladi"}
            m = await b.send_video_note(chat_id, BufferedInputFile(vid, "hamroh.mp4"), length=512,
                                        duration=max(1, int(mediaconv.duration(vid) or 1)))
            if cap:
                await b.send_message(chat_id, cap)
            db.audit("boshliq", "tg_file", {"chat": chat_id, "mime": "video_note", "name": name})
            return {"ok": True, "message_id": m.message_id, "korinish": "yumaloq video"}
        if mime.startswith("audio/") and korinish not in ("musiqa", "hujjat"):
            korinish = "ovozli"                      # ovoz — doim haqiqiy ovozli xabar (to'lqin chizig'i bilan), mp3 pleer emas
        if korinish == "ovozli" and (mime.startswith("audio/") or mime.startswith("video/")):
            ogg = data if mime == "audio/ogg" else await asyncio.to_thread(mediaconv.to_voice, data, mediaconv.ext(mime, name))
            m = await b.send_voice(chat_id, BufferedInputFile(ogg, "hamroh.ogg"), caption=cap)
            db.audit("boshliq", "tg_file", {"chat": chat_id, "mime": "voice", "name": name})
            return {"ok": True, "message_id": m.message_id, "korinish": "ovozli xabar"}
        f = BufferedInputFile(data, name or "fayl")
        if korinish == "hujjat":
            m = await b.send_document(chat_id, f, caption=cap)
        elif mime.startswith("image/") and mime != "image/gif":
            m = await b.send_photo(chat_id, f, caption=cap)
        elif mime == "image/gif":
            m = await b.send_animation(chat_id, f, caption=cap)
        elif mime.startswith("video/"):
            m = await b.send_video(chat_id, f, caption=cap, supports_streaming=True)
        elif mime in ("audio/ogg",):
            m = await b.send_voice(chat_id, f, caption=cap)
        elif mime.startswith("audio/"):
            m = await b.send_audio(chat_id, f, caption=cap)
        else:
            m = await b.send_document(chat_id, f, caption=cap)
        db.audit("boshliq", "tg_file", {"chat": chat_id, "mime": mime, "name": name})
        return {"ok": True, "message_id": m.message_id}
    except Exception as e:  # noqa
        log.warning("Fayl yuborilmadi %s: %s", chat_id, e)
        return {"ok": False, "error": str(e)[:200]}


async def notify_boss(text: str) -> int:
    n = 0
    for bid in settings.tg_boss_ids:
        n += await send_text(bid, text)
    return n


def task_kb(task_id: int, status: str) -> InlineKeyboardMarkup:
    rows = []
    if status == "yangi":
        rows.append([InlineKeyboardButton(text="✅ Qabul qildim", callback_data=f"t:{task_id}:qabul"),
                     InlineKeyboardButton(text="❌ Rad etish", callback_data=f"t:{task_id}:rad")])
    if status in ("yangi", "qabul"):
        rows.append([InlineKeyboardButton(text="🔄 Boshladim", callback_data=f"t:{task_id}:jarayonda")])
    if status in ("qabul", "jarayonda", "kechikdi"):
        rows.append([InlineKeyboardButton(text="🏁 Bajarildi", callback_data=f"t:{task_id}:bajarildi")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def send_task(emp: dict, task_id: int) -> bool:
    t = db.q1("SELECT * FROM tasks WHERE id=?", (task_id,))
    from ..ops import PRIO_ICON
    text = (f"{PRIO_ICON.get(t['priority'], '🔵')} *Yangi vazifa #{t['id']}*\n\n"
            f"📝 {t['title']}\n" + (f"{t['description']}\n" if t["description"] else "") +
            (f"⏳ Muddat: *{t['deadline']}*\n" if t["deadline"] else "") + f"⚡ Muhimlik: {t['priority']}")
    return await send_text(emp.get("tg_id"), text, task_kb(task_id, "yangi"))


async def send_directive(emp: dict, did: int) -> bool:
    d = db.q1("SELECT * FROM directives WHERE id=?", (did,))
    icon = {"qonun": "📜", "buyruq": "📢", "e'lon": "📣"}.get(d["kind"], "📢")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Tanishdim", callback_data=f"d:{did}")]]) \
        if d["requires_ack"] else None
    return await send_text(emp.get("tg_id"), f"{icon} *{d['kind'].upper()}: {d['title']}*\n\n{d['body']}", kb)


async def post(target: str, text: str, photo: bytes | None = None) -> dict:
    """target: 'kanal' | 'guruh' | chat_id"""
    chat = {"kanal": settings.tg_channel_id, "guruh": settings.tg_group_id}.get(target, target)
    b = bot()
    if not b or not chat:
        return {"ok": False, "error": "Telegram bot yoki kanal/guruh ID sozlanmagan"}
    try:
        if photo:
            m = await b.send_photo(chat, BufferedInputFile(photo, "post.jpg"), caption=text[:1024])
        else:
            m = await b.send_message(chat, text)
        db.audit("boshliq", "tg_post", {"chat": chat, "text": text[:200]})
        return {"ok": True, "message_id": m.message_id}
    except Exception as e:  # noqa
        return {"ok": False, "error": str(e)}


async def chat_stats() -> dict:
    b = bot()
    out = {}
    if not b:
        return {"ok": False, "error": "Telegram bot sozlanmagan"}
    for name, cid in (("kanal", settings.tg_channel_id), ("guruh", settings.tg_group_id)):
        if cid:
            try:
                out[name] = {"azolar": await b.get_chat_member_count(cid)}
                db.ex("INSERT OR REPLACE INTO social_stats VALUES ('telegram',?,?,?)",
                      ("subscribers" if name == "kanal" else "group_members", out[name]["azolar"], db.today()))
            except Exception as e:  # noqa
                out[name] = {"xato": str(e)}
    return {"ok": True, **out}
