"""HAMROH Telegram boti — FAQAT egasi uchun (TELEGRAM_BOSS_IDS / ilovadagi bog'lash havolasi).
Egasi matn, ovoz, rasm, fayl yuboradi -> HAMROH bajaradi. Begona foydalanuvchilarga xizmat qilmaydi."""
import logging
import re

from aiogram import Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, KeyboardButton, Message,
                           ReplyKeyboardMarkup)

from .. import db, ops, voice
from ..agent import core
from ..config import settings
from . import messenger

dp = Dispatcher()
log = logging.getLogger("aqlon.bot")
_waiting_proof: dict[int, int] = {}   # tg_id -> task_id

WORKER_KB = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text="📋 Vazifalarim"), KeyboardButton(text="📜 Qoidalar")],
    [KeyboardButton(text="🕘 Davomatim"), KeyboardButton(text="❓ Savol berish")]])
BOSS_KB = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text="📅 Bugungi reja"), KeyboardButton(text="✅ Ishlarim")],
    [KeyboardButton(text="💸 Xarajatlarim"), KeyboardButton(text="🌤 Ob-havo")]])
STRANGER = ("Assalomu alaykum! Bu — shaxsiy yordamchi bot, u faqat o'z egasi bilan ishlaydi. "
            "O'zingizga shunday yordamchi kerak bo'lsa, egasidan so'rang 🙂")
PHONE_KB = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True,
                               keyboard=[[KeyboardButton(text="📱 Raqamni yuborish", request_contact=True)]])


def is_boss(uid: int) -> bool:
    return uid in settings.tg_boss_ids


def worker(uid: int) -> dict | None:
    return db.q1("SELECT * FROM employees WHERE tg_id=? AND active=1", (uid,))


async def reply_long(m: Message, text: str):
    for i in range(0, len(text), 3900):
        part = text[i:i + 3900]
        try:
            await m.answer(part)
        except Exception:
            await m.answer(part, parse_mode=None)


@dp.message(CommandStart())
async def start(m: Message):
    from .. import tg_conn
    code = (m.text or "").split(maxsplit=1)[1].strip() if len((m.text or "").split()) > 1 else ""
    if code and m.chat.type == "private" and tg_conn.bind_boss(code, m.from_user.id):
        await m.answer("✅ Ulandingiz! Endi HAMROH sizga shu yerga eslatmalar, ertalabki reja, rasm, hujjat va ovozli xabar "
                       "yuboradi. Istalgan narsani yozing yoki ovoz yuboring.", reply_markup=BOSS_KB)
        return
    if is_boss(m.from_user.id):
        await m.answer("Assalomu alaykum! Men *HAMROH* — sizning shaxsiy yordamchingizman. "
                       "Reja, eslatma, xarajat, telefon va noutbuk — nima kerak bo'lsa yozing yoki ovoz yuboring.",
                       reply_markup=BOSS_KB)
    else:
        await m.answer(STRANGER)


@dp.message(F.contact)
async def contact(m: Message):
    if not is_boss(m.from_user.id):
        await m.answer(STRANGER)
        return
    digits = re.sub(r"\D", "", m.contact.phone_number)[-9:]
    for e in db.q("SELECT * FROM employees WHERE active=1"):
        if e["phone"] and re.sub(r"\D", "", e["phone"])[-9:] == digits:
            db.ex("UPDATE employees SET tg_id=? WHERE id=?", (m.from_user.id, e["id"]))
            await m.answer(f"✅ {e['name']}, siz HAMROH tizimiga ulandingiz!", reply_markup=WORKER_KB)
            await messenger.notify_boss(f"👤 {e['name']} ({e['role']}) botga ulandi.")
            return
    await m.answer("Bu raqam xodimlar ro'yxatida topilmadi. Rahbaringizga murojaat qiling.")


@dp.callback_query(F.data.startswith("t:"))
async def task_cb(c: CallbackQuery):
    _, tid, status = c.data.split(":")
    w = worker(c.from_user.id)
    t = db.q1("SELECT * FROM tasks WHERE id=?", (int(tid),))
    if not w or not t or t["assignee_id"] != w["id"]:
        await c.answer("Bu vazifa sizga tegishli emas", show_alert=True)
        return
    await ops.update_task(int(tid), status, actor=w["name"])
    await c.message.edit_reply_markup(reply_markup=messenger.task_kb(int(tid), status))
    if status == "bajarildi":
        _waiting_proof[c.from_user.id] = int(tid)
        await c.message.answer("👍 Rahmat! Agar bo'lsa, natija rasmini yuboring (yoki /skip).")
    await c.answer({"qabul": "Qabul qilindi", "jarayonda": "Omad!", "bajarildi": "Zo'r!", "rad": "Rad etildi"}.get(status, "OK"))


@dp.callback_query(F.data.startswith("d:"))
async def directive_cb(c: CallbackQuery):
    did = int(c.data.split(":")[1])
    w = worker(c.from_user.id)
    if not w:
        await c.answer()
        return
    db.ex("INSERT OR IGNORE INTO directive_acks VALUES (?,?,?)", (did, w["id"], db.now()))
    await c.message.edit_reply_markup(reply_markup=None)
    await c.message.answer("✅ Tanishganingiz qayd etildi.")
    await c.answer()


@dp.channel_post()
async def channel_post(m: Message):
    """Bot kanalda admin bo'lsa, har bir post tahlil uchun yoziladi (tg_tahlil)."""
    if settings.tg_channel_id and str(m.chat.id) == str(settings.tg_channel_id):
        from .. import tg_tahlil
        kind = next((k for k in ("photo", "video", "animation", "audio", "voice", "document", "poll") if getattr(m, k, None)), "matn")
        tg_tahlil.log_post(m.chat.id, m.message_id, kind, m.text or m.caption or "")


BOSS_MEDIA = F.chat.type == "private"


@dp.message(BOSS_MEDIA, F.photo | F.video | F.document | F.audio | F.animation | F.video_note,
            F.from_user.func(lambda u: is_boss(u.id)), F.func(lambda m: m.from_user.id not in _waiting_proof))
async def boss_media(m: Message):
    """Boshliq botga rasm/video/fayl/audio yuboradi -> HAMROH ko'radi/o'qiydi va izohdagi buyruqni bajaradi
    (masalan: «buni guruhga yubor», «shu hisobotni tahlil qil»)."""
    from .. import media
    obj = (m.photo[-1] if m.photo else m.video or m.document or m.audio or m.animation or m.video_note)
    name = getattr(obj, "file_name", None) or ("rasm.jpg" if m.photo else "video.mp4" if (m.video or m.video_note or m.animation)
                                               else "audio.mp3" if m.audio else "fayl")
    mime = getattr(obj, "mime_type", None) or ("image/jpeg" if m.photo else "video/mp4" if (m.video or m.video_note) else "")
    if (getattr(obj, "file_size", 0) or 0) > 20 * 1024 * 1024:
        await m.answer("Fayl 20 MB dan katta — Telegram botlari bunday faylni yuklab ololmaydi. Ilova orqali yuboring.")
        return
    await m.bot.send_chat_action(m.chat.id, "typing")
    try:
        f = await m.bot.get_file(obj.file_id)
        data = (await m.bot.download_file(f.file_path)).read()
        rid = media.save(data, mime, name, source="boshliq-tg")
    except Exception as e:  # noqa
        await m.answer(f"Faylni qabul qilib bo'lmadi: {e}")
        return
    cap = (m.caption or "").strip() or "Shu faylni ko'rib chiq va qisqa xulosa ber."
    try:
        res = await core.ask(cap, session=f"tg:{m.from_user.id}", images=[rid])   # rasm ko'riladi, hujjat o'qiladi
    except Exception as e:  # noqa
        from ..api import ai_error_text
        res = {"text": ai_error_text(e)}
    await reply_long(m, res.get("text") or "…")
    await send_made_files(m, res)


async def send_made_files(m: Message, res: dict):
    """Javobda yasalgan rasm, video, ovoz va hujjatlarni ham botga yuboradi — ilovadagidek."""
    from .. import media
    for f in (res.get("fayllar") or [])[:10]:
        try:
            got = media.get(f.get("id"))
            if not got:
                continue
            data, mime, name = got
            r = await messenger.send_file(m.chat.id, data, mime or f.get("mime") or "", name or f.get("nom") or "fayl")
            if not r.get("ok"):
                await m.answer_document(BufferedInputFile(data, name or "fayl"))
        except Exception as e:  # noqa
            log.warning("Bot fayl yuborish: %s", e)


@dp.message(F.photo)
async def photo(m: Message):
    tid = _waiting_proof.pop(m.from_user.id, None)
    w = worker(m.from_user.id)
    if tid and w:
        fid = m.photo[-1].file_id
        await ops.update_task(tid, proof=fid, actor=w["name"])
        for bid in settings.tg_boss_ids:
            await messenger.bot().send_photo(bid, fid, caption=f"📸 {w['name']}: vazifa #{tid} natijasi")
        await m.answer("Rasm qabul qilindi ✅")


@dp.message(Command("skip"))
async def skip(m: Message):
    _waiting_proof.pop(m.from_user.id, None)
    await m.answer("Mayli 👌")


@dp.message(F.text == "📋 Vazifalarim")
async def my_tasks(m: Message):
    w = worker(m.from_user.id)
    if not w:
        return
    rows = db.q("SELECT * FROM tasks WHERE assignee_id=? AND status NOT IN ('bajarildi','rad') ORDER BY id DESC", (w["id"],))
    if not rows:
        await m.answer("Hozircha ochiq vazifa yo'q 🎉")
    for t in rows:
        await m.answer(f"#{t['id']} *{t['title']}*\nHolat: {t['status']}" +
                       (f"\nMuddat: {t['deadline']}" if t["deadline"] else ""),
                       reply_markup=messenger.task_kb(t["id"], t["status"]))


@dp.message(F.text == "📜 Qoidalar")
async def rules(m: Message):
    rows = db.q("SELECT * FROM directives WHERE active=1 AND kind='qonun' ORDER BY id")
    await reply_long(m, "📜 *Kompaniya qoidalari:*\n\n" + "\n\n".join(f"*{r['title']}*\n{r['body']}" for r in rows)
                     if rows else "Qoidalar hali kiritilmagan.")


@dp.message(F.text == "🕘 Davomatim")
async def my_att(m: Message):
    w = worker(m.from_user.id)
    if not w:
        return
    rows = db.q("SELECT * FROM attendance WHERE employee_id=? ORDER BY date DESC LIMIT 7", (w["id"],))
    late = sum(r["late_minutes"] or 0 for r in rows)
    text = "\n".join(f"{r['date']}: {r['check_in'] or '—'} → {r['check_out'] or '—'} ({r['status']})" for r in rows)
    await m.answer(f"🕘 *Oxirgi 7 kun:*\n{text}\n\nJami kechikish: {late} daqiqa")


QUICK = {"📅 Bugungi reja": "Bugun nima qilishim kerak? Kun rejamni ayt",
         "✅ Ishlarim": "Ochiq ishlarim ro'yxatini ko'rsat",
         "💸 Xarajatlarim": "Bu oy qancha sarfladim? Qisqa tahlil qil", "🌤 Ob-havo": "Bugun ob-havo qanday?"}


async def _answer(m: Message, text: str, as_voice: bool = False):
    """Javob: matn bilan yozilsa — matn; ovoz bilan gapirilsa — ilovadagidek jonli ovozli xabar (+ matni)."""
    uid = m.from_user.id
    await m.bot.send_chat_action(m.chat.id, "record_voice" if as_voice else "typing")
    try:
        if is_boss(uid):
            res = await core.ask(QUICK.get(text, text), session=f"tg:{uid}")
        else:
            await m.answer(STRANGER)
            return
    except Exception as e:  # noqa — AI band bo'lsa ham bot jim qolmaydi
        from ..api import ai_error_text
        res = {"text": ai_error_text(e)}
    answer = res.get("text") or "…"
    if not as_voice:
        await reply_long(m, answer)
        await send_made_files(m, res)
        return
    try:
        mp3 = await voice.tts(answer, human=True)
    except Exception as e:  # noqa
        log.warning("Bot TTS: %s", e)
        mp3 = None
    if not mp3:
        await reply_long(m, answer)
        await send_made_files(m, res)
        return
    ogg = voice.to_ogg(mp3)
    if not ogg:                                   # ikkinchi urinish (fayl orqali) — mp3 pleer emas, haqiqiy ovozli xabar bo'lsin
        try:
            import asyncio
            from .. import mediaconv
            ogg = await asyncio.to_thread(mediaconv.to_voice, mp3, ".mp3")
        except Exception as e:  # noqa
            log.warning("Ovozli xabarga o'girilmadi: %s", e)
    cap = answer if len(answer) <= 1000 else None
    try:
        if ogg:
            await m.answer_voice(BufferedInputFile(ogg, "hamroh.ogg"), caption=cap)
        else:
            await m.answer_audio(BufferedInputFile(mp3, "HAMROH.mp3"), caption=cap, title="HAMROH", performer="HAMROH")
    except Exception:  # noqa — masalan, caption formati
        await (m.answer_voice(BufferedInputFile(ogg, "hamroh.ogg")) if ogg else m.answer_audio(BufferedInputFile(mp3, "HAMROH.mp3")))
        cap = None
    if cap is None:
        await reply_long(m, answer)
    await send_made_files(m, res)


@dp.message(F.func(lambda m: m.chat.type == "private" and (m.voice is not None or (m.audio is not None and not m.caption and (m.audio.duration or 0) <= 300))))
async def voice_msg(m: Message):
    """Ovozli xabar -> agent kaliti (Gemini) bilan matnga -> javob ovoz bilan, xuddi ilovadagidek."""
    obj = m.voice or m.audio
    await m.bot.send_chat_action(m.chat.id, "record_voice")
    try:
        f = await m.bot.get_file(obj.file_id)
        data = await m.bot.download_file(f.file_path)
        text = await voice.stt(data.read(), "voice.ogg" if m.voice else (getattr(obj, "file_name", None) or "audio.mp3"))
    except Exception as e:  # noqa
        log.warning("Bot STT: %s", e)
        await m.answer("Ovozni tanib bo'lmadi 😔 Yana bir bor, sekinroq va aniqroq aytib ko'ring yoki yozib yuboring.")
        return
    if not text:
        await m.answer("Hech narsa eshitilmadi — yana bir bor gapirib ko'ring 🎙")
        return
    await m.answer(f"🎙 _{text[:300]}_")
    await _answer(m, text, as_voice=True)


@dp.message(F.text == "❓ Savol berish")
async def ask_hint(m: Message):
    await m.answer("Savolingizni yozing yoki ovozli xabar yuboring (masalan: «ertaga soat 9 da eslat»)")


@dp.message(Command("ulash"))
async def bind_group(m: Message):
    """Boshliq botni guruhga qo'shib /ulash yozadi — HAMROH shu guruhga yubora boshlaydi."""
    from .. import tg_conn
    if m.chat.type not in ("group", "supergroup"):
        await m.answer("Bu buyruqni guruhda yozing (avval botni guruhga qo'shing).")
        return
    if not is_boss(m.from_user.id):
        await m.answer("Faqat bot egasi guruhni ulay oladi.")
        return
    tg_conn.bind_group(m.chat.id, m.chat.title or "")
    await m.answer("✅ Guruh HAMROH ga ulandi. Endi siz aytgan xabar, rasm va hujjatlar shu yerga ham yuboriladi.")


@dp.message(F.text)
async def text_msg(m: Message):
    if m.chat.type != "private":
        # Guruhda suhbatga aralashmaydi — faqat ishchilar guruhi xabarlarini haftalik tahlil uchun saqlaydi
        if settings.tg_group_id and str(m.chat.id) == str(settings.tg_group_id):
            from ..group_insights import log_message
            log_message(m.chat.id, m.from_user.full_name, m.from_user.id, m.text)
        return
    await _answer(m, m.text)


async def run():
    b = messenger.bot()
    if not b:
        return
    await dp.start_polling(b, handle_signals=False, allowed_updates=dp.resolve_used_update_types())


_task = None


async def restart():
    """Token ilovadan qo'yilgan/almashtirilgan/o'chirilgan bo'lsa, botni qayta ishga tushiradi (server to'xtamaydi)."""
    import asyncio
    global _task
    if _task and not _task.done():
        try:
            await dp.stop_polling()
        except Exception:  # noqa — hali to'liq ishga tushmagan bo'lishi mumkin
            pass
        _task.cancel()
        try:
            await _task
        except BaseException:  # noqa
            pass
    _task = asyncio.create_task(run()) if settings.tg_token else None
