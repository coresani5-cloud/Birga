"""MUDIR Telegram boti: ishchilar vazifa oladi/topshiradi, buyruqlar bilan tanishadi;
boshliq esa shu botda ham agent bilan (matn yoki ovoz) gaplasha oladi."""
import logging
import re

from aiogram import Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardRemove,
                           KeyboardButton, Message, ReplyKeyboardMarkup)

from .. import db, ops, voice
from ..agent import core
from ..config import settings
from . import messenger

dp = Dispatcher()
log = logging.getLogger("aqlon.bot")
_waiting_proof: dict[int, int] = {}   # tg_id -> task_id
_waiting_req: dict[int, str] = {}     # tg_id -> murojaat turi (matnini kutyapmiz)

WORKER_KB = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text="📋 Vazifalarim"), KeyboardButton(text="📜 Qoidalar")],
    [KeyboardButton(text="🕘 Davomatim"), KeyboardButton(text="❓ Savol berish")],
    [KeyboardButton(text="✉️ Rahbarga murojaat"), KeyboardButton(text="🏖 Ruxsat so'rash")]])
BOSS_KB = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
    [KeyboardButton(text="📊 Bugungi hisobot"), KeyboardButton(text="⚠️ Xatolar")],
    [KeyboardButton(text="👥 Davomat"), KeyboardButton(text="🏆 KPI")]])
PHONE_KB = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True,
                               keyboard=[[KeyboardButton(text="📱 Raqamni yuborish", request_contact=True)]])


GROUP_TYPES = ("group", "supergroup")
MEDIA_KIND = (("photo", "rasm"), ("video", "video"), ("document", "fayl"), ("voice", "ovozli xabar"), ("audio", "audio"),
              ("video_note", "video xabar"), ("sticker", "stiker"), ("animation", "gif"), ("poll", "so'rovnoma"),
              ("location", "joylashuv"), ("contact", "kontakt"))


async def group_watch(m: Message) -> None:
    """Guruhdagi HAR bir xabar (matn, izohli rasm/video/fayl ...) haftalik tahlil uchun yoziladi.
    Guruh supergroup'ga aylansa (ID o'zgaradi) — yangi ID ga o'tkaziladi; guruh hali ulanmagan bo'lsa — ulanadi."""
    from .. import tg_conn
    if m.migrate_to_chat_id:                       # eski guruh -> supergroup
        tg_conn.migrate(m.chat.id, m.migrate_to_chat_id)
        return
    if m.migrate_from_chat_id:
        tg_conn.migrate(m.migrate_from_chat_id, m.chat.id)
        return
    if not settings.tg_group_id:
        if await tg_conn.maybe_bind(m.chat.id, m.chat.title or "", m.chat.type) or \
                tg_conn.bind_first_group(m.chat.id, m.chat.title or ""):
            await tg_conn.refresh_access()
    if not settings.tg_group_id or str(m.chat.id) != str(settings.tg_group_id) or not m.from_user or m.from_user.is_bot:
        return
    text = m.text or m.caption or ""
    kind = next((name for attr, name in MEDIA_KIND if getattr(m, attr, None)), "")
    if kind:
        text = f"[{kind}] {text}".strip()
    topic = _topic_name(m)
    if not text or text.startswith("/"):
        return
    prefix = f"#{topic}: " if topic else ""
    from .. import guruh_media
    if guruh_media.pick(m) and m.bot:           # rasm/ovoz/video/hujjat — mazmuni fonda tahlil qilinib yoziladi
        import asyncio
        asyncio.create_task(_log_media(m, prefix + text, topic))
        return
    from ..group_insights import log_message
    log_message(m.chat.id, m.from_user.full_name, m.from_user.id, prefix + text)
    log.info("guruh xabari yozildi (mavzu: %s)", topic or "umumiy")


async def _log_media(m: Message, text: str, topic: str):
    from .. import guruh_media
    from ..group_insights import log_message
    about = ""
    try:
        about = await guruh_media.understand(m.bot, m)
    except Exception as e:  # noqa
        log.warning("guruh fayli: %s", e)
    log_message(m.chat.id, m.from_user.full_name, m.from_user.id, text + (f" — mazmuni: {about}" if about else ""))
    log.info("guruh fayli yozildi (mavzu: %s, tahlil: %s)", topic or "umumiy", "ha" if about else "yo'q")


def _topic_name(m: Message) -> str:
    """Forum (mavzuli) guruhda xabar qaysi mavzudan — nomi `kv tg_mavzular` da eslab qolinadi."""
    if not getattr(m, "is_topic_message", None) or not m.message_thread_id:
        return ""
    names = db.kv_get("tg_mavzular") or {}
    key = str(m.message_thread_id)
    for src in (m, m.reply_to_message):
        created = getattr(src, "forum_topic_created", None) if src else None
        if created and created.name and names.get(key) != created.name:
            names[key] = created.name
            db.kv_set("tg_mavzular", names)
    edited = getattr(m, "forum_topic_edited", None)
    if edited and edited.name:
        names[key] = edited.name
        db.kv_set("tg_mavzular", names)
    return names.get(key) or f"mavzu {key}"


@dp.message.outer_middleware()
async def _group_mw(handler, event, data):
    if isinstance(event, Message) and event.chat.type in GROUP_TYPES:
        try:
            await group_watch(event)
        except Exception as e:  # noqa
            log.warning("guruh xabari yozilmadi: %s", e)
    return await handler(event, data)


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
        await m.answer("✅ Ulandingiz! Endi MUDIR sizga shu yerga hisobot, rasm, video, hujjat va ovozli xabar yuboradi. "
                       "Savolingizni yozing yoki ovoz yuboring.", reply_markup=BOSS_KB)
        return
    if code.startswith("x") and m.chat.type == "private" and not is_boss(m.from_user.id):
        e = ops.bind_employee(code, m.from_user.id)
        if e:
            await m.answer(f"✅ {e['name']}, siz MUDIR tizimiga ulandingiz! Vazifalar, buyruqlar va rejangiz shu yerga keladi.",
                           reply_markup=WORKER_KB)
            await messenger.notify_boss(f"👤 {e['name']} ({e['role']}) botga ulandi (taklif havolasi orqali).")
            return
        await m.answer("Bu havola eskirgan yoki noto'g'ri. Xavotir olmang — pastdagi «📱 Raqamni yuborish» tugmasini bosing, "
                       "raqamingiz bo'yicha sizni taniyman.", reply_markup=PHONE_KB)
        return
    if is_boss(m.from_user.id):
        await m.answer("Assalomu alaykum! Men *MUDIR* — sizning boshqaruv yordamchingizman. "
                       "Savolingizni yozing yoki ovozli xabar yuboring.", reply_markup=BOSS_KB)
    elif worker(m.from_user.id):
        await m.answer("Xush kelibsiz! Vazifalaringiz shu yerga keladi.", reply_markup=WORKER_KB)
    else:
        await m.answer("Assalomu alaykum! Men MUDIR — SaniCore boshqaruv yordamchisiman.\n\n"
                       "Xodim sifatida ulanish uchun pastdagi «📱 Raqamni yuborish» tugmasini bosing — raqamingizni "
                       "ro'yxat bilan solishtirib, sizni darhol taniyman.", reply_markup=PHONE_KB)


@dp.message(F.contact)
async def contact(m: Message):
    c = m.contact
    if c.user_id and c.user_id != m.from_user.id:      # birovning kontaktini yuborib ulanib bo'lmaydi
        await m.answer("Iltimos, o'zingizning raqamingizni pastdagi «📱 Raqamni yuborish» tugmasi bilan yuboring.",
                       reply_markup=PHONE_KB)
        return
    tg_name = " ".join(x for x in (m.from_user.first_name, m.from_user.last_name) if x)
    if m.from_user.username:
        tg_name += f" (@{m.from_user.username})"
    e = ops.bind_by_phone(c.phone_number, m.from_user.id, tg_name)
    if e:
        await m.answer(f"✅ {e['name']}, siz MUDIR tizimiga ulandingiz! Vazifalar, buyruqlar va rejangiz shu yerga keladi.",
                       reply_markup=WORKER_KB)
        await messenger.notify_boss(f"👤 {e['name']} ({e['role']}) botga ulandi — raqami {c.phone_number} bo'yicha topildi.")
        return
    await m.answer("Raqamingiz qabul qilindi ✅\nRahbaringiz ilovada sizning raqamingizni kiritishi bilan avtomatik ulanasiz "
                   "— qayta hech narsa bosish shart emas.", reply_markup=ReplyKeyboardRemove())
    await messenger.notify_boss(f"📱 Ro'yxatda yo'q raqam botga kirdi: {c.phone_number} — {tg_name or 'ismsiz'}.\n"
                                "Ilovada Xodimlar → «✏️ Telefon / Telegram» ga shu raqamni yozsangiz, darhol ulanadi.")


@dp.callback_query(F.data.startswith("t:"))
async def task_cb(c: CallbackQuery):
    _, tid, status = c.data.split(":")
    w = worker(c.from_user.id)
    t = db.q1("SELECT * FROM tasks WHERE id=?", (int(tid),))
    if not w or not t or t["assignee_id"] != w["id"]:
        await c.answer("Bu vazifa sizga tegishli emas", show_alert=True)
        return
    if status == "bajarildi" and t["turi"] == "doimiy":
        await c.answer("Bu doimiy vazifa — u tugatilmaydi, har kuni bajariladi", show_alert=True)
        return
    await ops.update_task(int(tid), status, actor=w["name"])
    await c.message.edit_reply_markup(reply_markup=messenger.task_kb(int(tid), status))
    if status == "bajarildi":
        _waiting_proof[c.from_user.id] = int(tid)
        await c.message.answer("👍 Rahmat! Endi natija dalilini — rasm yoki video yuboring. Dalilsiz yopish: /skip (rahbarga bildiriladi).")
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


@dp.my_chat_member()
async def added_to_chat(u: ChatMemberUpdated):
    """Bot guruh/kanalga qo'shildi — Sozlamalarda taklif havolasi qo'yilgan bo'lsa, shu chat o'zi ulanadi."""
    if u.new_chat_member.status not in ("member", "administrator"):
        return
    from .. import tg_conn
    field = await tg_conn.maybe_bind(u.chat.id, u.chat.title or "", u.chat.type)
    if not field and u.chat.type in GROUP_TYPES and tg_conn.bind_first_group(u.chat.id, u.chat.title or ""):
        field = "group"
    if u.chat.type in GROUP_TYPES and str(u.chat.id) == str(settings.tg_group_id):
        acc = await tg_conn.refresh_access()          # bot admin qilinganda ham qayta tekshiriladi
        if field == "group":
            note = ("\n\n⚠️ " + acc["maslahat"]) if acc and not acc.get("guruh_oqiydi") else ""
            await u.bot.send_message(u.chat.id, "✅ Guruh MUDIR ga ulandi. Endi e'lon, rasm, video va hujjatlar shu yerga yuboriladi." + note)


@dp.channel_post()
async def channel_post(m: Message):
    """Bot kanalda admin bo'lsa, har bir post tahlil uchun yoziladi (tg_tahlil)."""
    if not settings.tg_channel_id:
        from .. import tg_conn
        await tg_conn.maybe_bind(m.chat.id, m.chat.title or "", "channel")
    if settings.tg_channel_id and str(m.chat.id) == str(settings.tg_channel_id):
        from .. import tg_tahlil
        kind = next((k for k in ("photo", "video", "animation", "audio", "voice", "document", "poll") if getattr(m, k, None)), "matn")
        tg_tahlil.log_post(m.chat.id, m.message_id, kind, m.text or m.caption or "")


BOSS_MEDIA = F.chat.type == "private"


@dp.message(BOSS_MEDIA, F.photo | F.video | F.document | F.audio | F.animation | F.video_note,
            F.from_user.func(lambda u: is_boss(u.id)), F.func(lambda m: m.from_user.id not in _waiting_proof))
async def boss_media(m: Message):
    """Boshliq botga rasm/video/fayl/audio yuboradi -> MUDIR ko'radi/o'qiydi va izohdagi buyruqni bajaradi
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
    res = await core.ask(cap, session=f"tg:{m.from_user.id}", images=[rid])   # rasm ko'riladi, hujjat o'qiladi
    await reply_long(m, res["text"])


@dp.message(F.photo | F.video | F.document | F.video_note, F.from_user.func(lambda u: u.id in _waiting_proof))
async def proof(m: Message):
    """Vazifa bajarildi — natija dalili (rasm, video yoki hujjat) rahbarga boradi."""
    tid = _waiting_proof.pop(m.from_user.id, None)
    w = worker(m.from_user.id)
    if not (tid and w):
        return
    if m.photo:
        fid, send = m.photo[-1].file_id, "send_photo"
    elif m.video:
        fid, send = m.video.file_id, "send_video"
    elif m.video_note:
        fid, send = m.video_note.file_id, "send_video_note"
    else:
        fid, send = m.document.file_id, "send_document"
    await ops.update_task(tid, proof=fid, actor=w["name"])
    cap = f"📸 {w['name']}: vazifa #{tid} natijasi (dalil)"
    for bid in settings.tg_boss_ids:
        try:
            fn = getattr(messenger.bot(), send)
            await (fn(bid, fid) if send == "send_video_note" else fn(bid, fid, caption=cap))
        except Exception as e:  # noqa
            log.warning("dalil yuborilmadi: %s", e)
    await m.answer("Dalil qabul qilindi ✅ Rahbarga yuborildi.")


@dp.message(F.photo, F.chat.type == "private")
async def photo(m: Message):
    w = worker(m.from_user.id)
    if w:
        await m.answer("Rasm qaysi vazifaga tegishli? Avval «📋 Vazifalarim» dan vazifani «🏁 Bajarildi» qiling, keyin rasm yuboring.")


@dp.message(Command("skip"))
async def skip(m: Message):
    tid = _waiting_proof.pop(m.from_user.id, None)
    w = worker(m.from_user.id)
    if tid and w:
        await messenger.notify_boss(f"⚠️ {w['name']} vazifa #{tid} ni *dalilsiz* (rasm/videosiz) yopdi.")
        await m.answer("Mayli. Rahbarga vazifa dalilsiz yopilgani haqida xabar berildi.")
    else:
        await m.answer("Mayli 👌")


REQ_KINDS = {"taklif": "💡 Taklif", "shikoyat": "⚠️ Shikoyat", "murojaat": "✉️ Boshqa murojaat",
             "ruxsat": "🚪 Ruxsat (bir necha soat/kun)", "tatil": "🏖 Ta'til / dam olish"}


@dp.message(F.text == "✉️ Rahbarga murojaat")
async def req_menu(m: Message):
    if not worker(m.from_user.id):
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=REQ_KINDS[k], callback_data=f"q:{k}")]
                                               for k in ("taklif", "shikoyat", "murojaat")])
    await m.answer("Murojaat turini tanlang:", reply_markup=kb)


@dp.message(F.text == "🏖 Ruxsat so'rash")
async def leave_menu(m: Message):
    if not worker(m.from_user.id):
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=REQ_KINDS[k], callback_data=f"q:{k}")]
                                               for k in ("ruxsat", "tatil")])
    await m.answer("Nima so'raysiz?", reply_markup=kb)


@dp.callback_query(F.data.startswith("q:"))
async def req_kind(c: CallbackQuery):
    kind = c.data.split(":")[1]
    if not worker(c.from_user.id) or kind not in REQ_KINDS:
        await c.answer()
        return
    _waiting_req[c.from_user.id] = kind
    hint = ("Qaysi kun(lar), soat va sababini yozing. Masalan: «12-dekabr, 14:00–17:00, shifokorga boraman»"
            if kind in ("ruxsat", "tatil") else "Matnini yozib yuboring. Bekor qilish: /bekor")
    await c.message.answer(f"{REQ_KINDS[kind]}\n{hint}")
    await c.answer()


@dp.message(Command("bekor"))
async def req_cancel(m: Message):
    _waiting_req.pop(m.from_user.id, None)
    await m.answer("Bekor qilindi.")


@dp.callback_query(F.data.startswith("r:"))
async def req_answer_cb(c: CallbackQuery):
    """Boshliq xodim murojaatiga Telegramda javob beradi."""
    if not is_boss(c.from_user.id):
        await c.answer("Faqat rahbar javob bera oladi", show_alert=True)
        return
    _, rid, status = c.data.split(":")
    from .. import nazorat
    res = await nazorat.request_answer(int(rid), status)
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa
        pass
    await c.message.answer(f"#{rid}: {res.get('holat', 'xato')}" + ("" if res.get("xodimga_yuborildi") else " (xodimga yuborilmadi)"))
    await c.answer("Saqlandi")


@dp.message(F.text == "📋 Vazifalarim")
async def my_tasks(m: Message):
    w = worker(m.from_user.id)
    if not w:
        return
    rows = db.q("SELECT * FROM tasks WHERE assignee_id=? AND status NOT IN ('bajarildi','rad') ORDER BY id DESC", (w["id"],))
    if not rows:
        await m.answer("Hozircha ochiq vazifa yo'q 🎉")
    for t in rows:
        await m.answer(("♾ " if t["turi"] == "doimiy" else "") + f"#{t['id']} *{t['title']}*\nHolat: {t['status']}" +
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


QUICK = {"📊 Bugungi hisobot": "Bugungi savdo hisobotini qisqa ayt",
         "⚠️ Xatolar": "Oxirgi 30 kun buxgalteriya xatolarini tekshir",
         "👥 Davomat": "Bugungi davomat qanday?", "🏆 KPI": "Xodimlar KPI reytingini ko'rsat"}


async def _answer(m: Message, text: str, as_voice: bool = False):
    """Javob: matn bilan yozilsa — matn; ovoz bilan gapirilsa — ilovadagidek jonli ovozli xabar (+ matni)."""
    uid = m.from_user.id
    await m.bot.send_chat_action(m.chat.id, "record_voice" if as_voice else "typing")
    try:
        if is_boss(uid):
            res = await core.ask(QUICK.get(text, text), session=f"tg:{uid}")
        else:
            w = worker(uid)
            if not w:
                await m.answer("Avval ulaning: pastdagi «📱 Raqamni yuborish» tugmasini bosing.", reply_markup=PHONE_KB)
                return
            res = await core.ask(text, session=f"tgw:{uid}", worker=w)
    except Exception as e:  # noqa — AI band bo'lsa ham bot jim qolmaydi
        from ..api import ai_error_text
        res = {"text": ai_error_text(e)}
    answer = res.get("text") or "…"
    if not as_voice:
        await reply_long(m, answer)
        return
    mp3 = await voice.tts(answer, human=True)
    if not mp3:
        await reply_long(m, answer)
        return
    ogg = voice.to_ogg(mp3)
    cap = answer if len(answer) <= 1000 else None
    try:
        if ogg:
            await m.answer_voice(BufferedInputFile(ogg, "mudir.ogg"), caption=cap)
        else:
            await m.answer_audio(BufferedInputFile(mp3, "MUDIR.mp3"), caption=cap, title="MUDIR", performer="MUDIR")
    except Exception:  # noqa — masalan, caption formati
        await (m.answer_voice(BufferedInputFile(ogg, "mudir.ogg")) if ogg else m.answer_audio(BufferedInputFile(mp3, "MUDIR.mp3")))
        cap = None
    if cap is None:
        await reply_long(m, answer)


@dp.message((F.voice | F.audio.func(lambda a: a is not None and (a.duration or 0) <= 300)) & F.chat.type.in_({"private"}) & ~F.caption)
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
    await m.answer("Savolingizni yozing yoki ovozli xabar yuboring (masalan: «Grohe smesitel bormi?»)")


@dp.message(Command("ulash"))
async def bind_group(m: Message):
    """Boshliq botni guruhga qo'shib /ulash yozadi — MUDIR shu guruhga yubora boshlaydi."""
    from .. import tg_conn
    if m.chat.type not in ("group", "supergroup"):
        await m.answer("Bu buyruqni ishchilar guruhida yozing (avval botni guruhga qo'shing).")
        return
    allowed = is_boss(m.from_user.id)
    if not allowed:                                  # boshliq botga hali bog'lanmagan — guruh egasi/admini ham ulay oladi
        try:
            mem = await m.bot.get_chat_member(m.chat.id, m.from_user.id)
            allowed = mem.status in ("creator", "administrator")
        except Exception as e:  # noqa
            log.warning("guruh a'zoligi tekshirilmadi: %s", e)
    if not allowed:
        await m.answer("Guruhni faqat boshliq yoki shu guruhning egasi/admini ulay oladi.")
        return
    tg_conn.bind_group(m.chat.id, m.chat.title or "")
    db.audit("boshliq" if is_boss(m.from_user.id) else "guruh_admin", "tg_guruh_ulash",
             {"chat": m.chat.id, "nom": m.chat.title, "tg_id": m.from_user.id})
    acc = await tg_conn.refresh_access()
    note = ("\n\n⚠️ " + acc["maslahat"]) if acc and not acc.get("guruh_oqiydi") else \
        "\nGuruh yozishmalari haftalik tahlil uchun saqlanadi."
    if not settings.tg_boss_ids:
        note += ("\n\nℹ️ Boshliq hali botga bog'lanmagan: MUDIR ilovasi → Sozlamalar → Telegram dagi «boshliq havolasi» ni "
                 "oching va Start bosing — hisobot va ogohlantirishlar sizga keladi.")
    await m.answer("✅ Guruh MUDIR ga ulandi. Endi e'lon, rasm, video va hujjatlar shu yerga yuboriladi." + note)


@dp.message(F.text)
async def text_msg(m: Message):
    if m.chat.type != "private":
        return          # guruhda suhbatga aralashmaydi — xabar `group_watch` da tahlil uchun yozilgan
    kind = _waiting_req.pop(m.from_user.id, None)
    w = worker(m.from_user.id) if kind else None
    if kind and w:
        from .. import nazorat
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", m.text)
        res = await nazorat.request_create(w, kind, m.text, dates[0] if dates else None, dates[1] if len(dates) > 1 else None)
        await m.answer(f"✅ {REQ_KINDS[kind]} #{res['id']} rahbarga yuborildi. Javob shu yerga keladi.")
        return
    await _answer(m, m.text)


async def run():
    b = messenger.bot()
    if not b:
        return
    try:
        from .. import tg_conn
        if (tg_conn.get() or {}).get("group"):
            await tg_conn.refresh_access()               # privacy/admin holati Sozlamalarda ko'rinadi
    except Exception:  # noqa
        pass
    updates = sorted(set(dp.resolve_used_update_types()) | {"message", "edited_message", "callback_query", "my_chat_member",
                                                            "chat_member", "channel_post"})
    await dp.start_polling(b, handle_signals=False, allowed_updates=updates)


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
