"""Telegram AKKAUNT orqali guruh arxivini o'qish (MTProto, Telethon).

Telegram Bot API botga eski xabarlarni bermaydi (faqat bot qo'shilgandan keyingi yangilarini). Boshliqning o'z
Telegram akkaunti esa guruhning butun tarixini, hamma forum mavzularini va fayllarini ko'ra oladi. Shu yo'l:

1. Boshliq my.telegram.org → API development tools dan `api_id` va `api_hash` oladi;
2. Sozlamalarda ular bilan telefon raqamini yozadi → Telegram ilovasiga kod keladi → kodni (2 bosqichli parol bo'lsa
   — parolni ham) yozadi;
3. Sessiya (`StringSession`) `kv conn:tg_user` da saqlanadi — doimiy omborga shifrlangan holda ketadi, tashqariga
   hech qachon chiqmaydi;
4. `sync()` ulangan ishchilar guruhining oxirgi N kunlik barcha xabarlarini (mavzu nomlari bilan) `group_messages`
   ga yozadi, rasm/ovoz/video/hujjat ichini tahlil qiladi; keyingi safar faqat yangilari (oxirgi xabar ID dan keyin).

MUDIR bu akkauntdan faqat O'QIYDI — hech narsa yubormaydi, o'chirmaydi.
"""
import asyncio
import logging
import re
import time
from datetime import timedelta

from . import db
from .config import settings

log = logging.getLogger("aqlon.tg_user")
KEY = "conn:tg_user"
MAX_MESSAGES = 20000          # bitta sinxronlashda ko'pi bilan
MEDIA_MAX = 60                # bitta sinxronlashda ichi tahlil qilinadigan fayllar
_login: dict = {}             # kod kutilayotgan kirish jarayoni (xotirada; client obyekti bilan)
_lock = asyncio.Lock()
_state: dict = {"ishlayapti": False}

ERR = {
    "ApiIdInvalidError": "api_id yoki api_hash noto'g'ri — my.telegram.org dagi qiymatlarni qayta ko'chiring",
    "PhoneNumberInvalidError": "Telefon raqami noto'g'ri (masalan +998901234567)",
    "PhoneNumberBannedError": "Bu raqam Telegramda bloklangan",
    "PhoneCodeInvalidError": "Kod noto'g'ri",
    "PhoneCodeExpiredError": "Kodning muddati o'tdi — «Kod yuborish» ni qayta bosing",
    "PasswordHashInvalidError": "2 bosqichli parol noto'g'ri",
    "FloodWaitError": "Telegram juda ko'p urinish deb vaqtincha to'xtatdi — keyinroq urinib ko'ring",
    "AuthKeyUnregisteredError": "Sessiya bekor qilingan (Telegramda «Qurilmalar» dan chiqarilgan) — qayta ulang",
    "SessionRevokedError": "Sessiya bekor qilingan — qayta ulang",
    "AuthRestartError": "Telegram kirishni qayta boshlashni so'radi — «Kod yuborish» ni qayta bosing",
}


def _err(e: Exception) -> str:
    n = type(e).__name__
    if n == "FloodWaitError":
        return f"Telegram vaqtincha to'xtatdi — {getattr(e, 'seconds', 60)} soniyadan keyin urinib ko'ring"
    return ERR.get(n) or f"Telegram xatosi ({n})"


def available() -> bool:
    try:
        import telethon  # noqa: F401
        return True
    except Exception:  # noqa
        return False


def get() -> dict:
    return db.kv_get(KEY) or {}


def _mask(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    return f"+{d[:3]} ** *** {d[-4:-2]} {d[-2:]}" if len(d) >= 9 else ""


def public() -> dict:
    c = get()
    return {"mavjud": available(), "ulangan": bool(c.get("session")), "ism": c.get("ism", ""),
            "telefon": _mask(c.get("phone", "")), "ulangan_vaqt": c.get("ulangan", ""),
            "oxirgi_sinx": c.get("oxirgi_sinx", ""), "jami": c.get("jami", 0), "xato": c.get("xato", ""),
            "kod_kutilmoqda": bool(_login), "parol_kerak": bool(_login.get("parol")),
            "ishlayapti": _state["ishlayapti"], "natija": _state.get("natija")}


def _client(api_id, api_hash: str, session: str = ""):
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    return TelegramClient(StringSession(session), int(api_id), api_hash, device_model="MUDIR server",
                          system_version="Linux", app_version="MUDIR 1.0", receive_updates=False)


async def _drop_login():
    cl = _login.get("client")
    _login.clear()
    if cl:
        try:
            await cl.disconnect()
        except Exception:  # noqa
            pass


async def start(api_id, api_hash: str, phone: str) -> dict:
    """1-qadam: Telegram ilovasiga kirish kodi yuboriladi."""
    if not available():
        return {"ok": False, "error": "Serverda Telethon o'rnatilmagan"}
    api_id, api_hash = str(api_id or "").strip(), str(api_hash or "").strip()
    phone = "+" + re.sub(r"\D", "", phone or "")
    if not api_id.isdigit() or not re.fullmatch(r"[0-9a-f]{32}", api_hash):
        return {"ok": False, "error": "api_id (raqam) va api_hash (32 belgi) ni my.telegram.org dan ko'chiring"}
    if len(phone) < 10:
        return {"ok": False, "error": "Telefon raqamini to'liq yozing: +998901234567"}
    await _drop_login()
    cl = _client(api_id, api_hash)
    try:
        await cl.connect()
        sent = await cl.send_code_request(phone)
    except Exception as e:  # noqa
        try:
            await cl.disconnect()
        except Exception:  # noqa
            pass
        log.warning("tg akkaunt: kod yuborilmadi: %s", type(e).__name__)
        return {"ok": False, "error": _err(e)}
    _login.update(client=cl, api_id=api_id, api_hash=api_hash, phone=phone, hash=sent.phone_code_hash, ts=time.time())
    return {"ok": True, "kod_yuborildi": True,
            "izoh": "Telegram ilovangizga (yoki SMS ga) kirish kodi keldi — shu kodni yozing. Kodni hech kimga yubormang."}


async def confirm(code: str = "", password: str = "") -> dict:
    """2-qadam: kod (va kerak bo'lsa 2 bosqichli parol) bilan kirish; sessiya saqlanadi va arxiv o'qiladi."""
    if not _login or time.time() - _login.get("ts", 0) > 15 * 60:
        await _drop_login()
        return {"ok": False, "error": "Avval «Kod yuborish» ni bosing"}
    cl = _login["client"]
    from telethon.errors import SessionPasswordNeededError
    try:
        if not _login.get("parol"):
            code = re.sub(r"\D", "", code or "")
            if not code:
                return {"ok": False, "error": "Telegram yuborgan kodni yozing"}
            try:
                await cl.sign_in(_login["phone"], code, phone_code_hash=_login["hash"])
            except SessionPasswordNeededError:
                _login["parol"] = True
                if not password:
                    return {"ok": False, "parol_kerak": True,
                            "error": "Akkauntda 2 bosqichli parol bor — parolni ham yozing"}
        if _login.get("parol"):
            if not password:
                return {"ok": False, "parol_kerak": True, "error": "2 bosqichli parolni yozing"}
            await cl.sign_in(password=password)
        me = await cl.get_me()
        session = cl.session.save()
    except Exception as e:  # noqa
        log.warning("tg akkaunt: kirish xatosi: %s", type(e).__name__)
        if type(e).__name__ in ("PhoneCodeExpiredError", "AuthRestartError"):
            await _drop_login()
        return {"ok": False, "parol_kerak": bool(_login.get("parol")), "error": _err(e)}
    ism = " ".join(x for x in (me.first_name, me.last_name) if x) or (me.username or "")
    db.kv_set(KEY, {"api_id": _login["api_id"], "api_hash": _login["api_hash"], "phone": _login["phone"],
                    "session": session, "ism": ism, "ulangan": db.now(), "last_id": {}})
    await _drop_login()
    db.audit("boshliq", "tg_akkaunt_ulandi", {"ism": ism})
    asyncio.create_task(sync_safe(media_max=200))
    return {"ok": True, "ism": ism, "izoh": "Ulandi. Guruh arxivi fonda o'qilmoqda — bir necha daqiqa."}


async def remove() -> dict:
    """Sessiyani Telegramdan ham chiqaradi (log_out) va o'chiradi."""
    c = get()
    await _drop_login()
    if c.get("session") and available():
        cl = _client(c["api_id"], c["api_hash"], c["session"])
        try:
            await cl.connect()
            await cl.log_out()
        except Exception:  # noqa
            pass
        finally:
            try:
                await cl.disconnect()
            except Exception:  # noqa
                pass
    db.kv_del(KEY)
    db.audit("boshliq", "tg_akkaunt_uzildi", {})
    return {"ok": True}


# ---------------------------------------------------------------- xabarlarni o'girish (sof funksiyalar — testlanadi)
def media_kind(msg) -> str:
    """Telethon xabari -> `[tur]` nomi (bot yozadigan nomlar bilan bir xil)."""
    for attr, name in (("photo", "rasm"), ("video_note", "video xabar"), ("voice", "ovozli xabar"), ("gif", "gif"),
                       ("sticker", "stiker"), ("video", "video"), ("audio", "audio"), ("poll", "so'rovnoma"),
                       ("geo", "joylashuv"), ("contact", "kontakt"), ("document", "fayl")):
        if getattr(msg, attr, None):
            return name
    return ""


def topic_id(msg, forum: bool) -> int | None:
    """Forum guruhida xabar qaysi mavzuga tegishli (1 — «General»)."""
    if not forum:
        return None
    r = getattr(msg, "reply_to", None)
    if r is not None and getattr(r, "forum_topic", False):
        return getattr(r, "reply_to_top_id", None) or getattr(r, "reply_to_msg_id", None)
    return 1


def author_of(sender) -> tuple[str, bool]:
    """(ism, botmi) — bot yozadigan `full_name` bilan bir xil ko'rinishda."""
    if sender is None:
        return "?", False
    name = " ".join(x for x in (getattr(sender, "first_name", None), getattr(sender, "last_name", None)) if x)
    return (name or getattr(sender, "title", None) or getattr(sender, "username", None) or "?",
            bool(getattr(sender, "bot", False)))


def local_ts(dt) -> str:
    try:
        from zoneinfo import ZoneInfo
        dt = dt.astimezone(ZoneInfo(settings.timezone))
    except Exception:  # noqa
        pass
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _near(a: str, b: str, sec: int = 180) -> bool:
    from datetime import datetime
    try:
        return abs((datetime.fromisoformat(a) - datetime.fromisoformat(b)).total_seconds()) <= sec
    except Exception:  # noqa
        return a == b


class _Known:
    """Bot jonli yozgan xabar bilan arxivdagisi takrorlanmasin: muallif + matn bir xil va vaqti ±3 daqiqa."""

    def __init__(self, chat_id: int):
        self.d: dict = {}
        for r in db.q("SELECT ts, author, text FROM group_messages WHERE chat_id=?", (chat_id,)):
            self.d.setdefault((r["author"], r["text"].split(" — mazmuni: ")[0]), []).append(r["ts"])

    def has(self, ts, author, text) -> bool:
        return any(_near(ts, t) for t in self.d.get((author, text), ()))

    def add(self, ts, author, text):
        self.d.setdefault((author, text), []).append(ts)


def store(chat_id: int, items: list[dict], topics: dict[int, str], stat: dict | None = None) -> tuple[int, list]:
    """items: {id, ts, author, bot, text, kind, topic} -> group_messages. (qo'shildi, [(rowid, item)]).
    `stat` ga o'tkazilganlar sababi bilan yoziladi: bot, bosh (matnsiz/buyruq), takror."""
    stat = stat if stat is not None else {}
    known = _Known(chat_id)
    emp = {r["name"].lower(): r["id"] for r in db.q("SELECT id, name FROM employees")}
    added, rows = 0, []
    for it in sorted(items, key=lambda x: x["id"]):
        if it.get("bot"):
            stat["bot"] = stat.get("bot", 0) + 1
            continue
        text = (it.get("text") or "").strip()
        if it.get("kind"):
            text = f"[{it['kind']}] {text}".strip()
        if not text or text.startswith("/"):
            stat["bosh"] = stat.get("bosh", 0) + 1
            continue
        tname = topics.get(it["topic"]) if it.get("topic") is not None else ""
        if it.get("topic") == 1 and not tname:
            tname = "General"
        text = (f"#{tname}: " if tname else "") + text
        if known.has(it["ts"], it["author"], text):
            stat["takror"] = stat.get("takror", 0) + 1
            continue
        rid = db.ex("INSERT INTO group_messages(chat_id, ts, author, employee_id, text) VALUES (?,?,?,?,?)",
                    (chat_id, it["ts"], it["author"], emp.get(it["author"].lower()), text[:3000]))
        known.add(it["ts"], it["author"], text)
        added += 1
        rows.append((rid, it))
    return added, rows


# ---------------------------------------------------------------- sinxronlash
async def _topics(cl, entity) -> dict[int, str]:
    from telethon.tl import functions
    out: dict[int, str] = {}
    off_date, off_id, off_topic = None, 0, 0
    for _ in range(20):
        try:
            res = await cl(functions.messages.GetForumTopicsRequest(peer=entity, offset_date=off_date, offset_id=off_id,
                                                                     offset_topic=off_topic, limit=100))
        except Exception as e:  # noqa
            log.info("forum mavzulari olinmadi: %s", type(e).__name__)
            break
        ts = [t for t in res.topics if getattr(t, "title", None)]
        for t in ts:
            out[t.id] = t.title
        if len(res.topics) < 100 or not ts:
            break
        last = ts[-1]
        off_topic, off_id, off_date = last.id, getattr(last, "top_message", 0), getattr(last, "date", None)
    if out:
        cache = db.kv_get("tg_mavzular") or {}
        for tid, title in out.items():
            cache[str(tid)] = title
        db.kv_set("tg_mavzular", cache, sync=False)
    return out


async def _analyze(cl, rows: list, limit: int) -> int:
    """Arxivdagi rasm/ovoz/video/hujjat ichi — yozuvga «— mazmuni: …»."""
    from . import guruh_media, media, voice
    done = tried = 0
    for rid, it in rows:
        if tried >= limit or guruh_media._used_today() >= guruh_media.DAILY_LIMIT:
            break
        msg, kind = it.get("_msg"), it.get("kind")
        if msg is None or kind not in ("rasm", "ovozli xabar", "audio", "video", "video xabar", "fayl"):
            continue
        f = getattr(msg, "file", None)
        size, mime = (getattr(f, "size", 0) or 0), (getattr(f, "mime_type", "") or "")
        if size > guruh_media.MAX_BYTES:
            continue
        doc = kind == "fayl"
        if not doc and not (settings.gemini_key or settings.gemini_key2):
            continue
        try:
            data = await cl.download_media(msg, file=bytes)
        except Exception as e:  # noqa
            log.info("arxiv fayli yuklanmadi: %s", type(e).__name__)
            continue
        if not data:
            continue
        tried += 1
        guruh_media._count()
        try:
            if doc:
                about = " ".join((media.full_text(data, mime) or "").split())[:1500]
            elif kind in ("ovozli xabar", "audio") and mime.startswith("audio/ogg"):
                about = await voice.stt(data, "voice.ogg")
            else:
                k = "rasm" if kind == "rasm" else "video" if "video" in kind else "ovoz"
                about = await guruh_media._gemini(data, "image/jpeg" if k == "rasm" else mime or guruh_media.MIME[k],
                                                  guruh_media.PROMPTS[k])
        except Exception as e:  # noqa
            log.info("arxiv fayli tahlil qilinmadi: %s", type(e).__name__)
            about = ""
        if about:
            row = db.q1("SELECT text FROM group_messages WHERE id=?", (rid,))
            if row:
                db.ex("UPDATE group_messages SET text=? WHERE id=?", ((row["text"] + f" — mazmuni: {about}")[:3000], rid))
                done += 1
                if isinstance(_state.get("natija"), dict):
                    _state["natija"]["fayl_tahlili"] = done
    log.info("arxiv fayllari: %s ochildi, %s tasining ichi tahlil qilindi", tried, done)
    return done


async def _read(cl, ent, forum: bool, topics: dict, since: str, items: list, **kw) -> tuple[int, int, bool]:
    """Xabarlarni `items` ga yig'adi. (eng katta id, eng kichik id, davr boshigacha yetdimi)."""
    hi, lo, n = 0, 0, 0
    async for msg in cl.iter_messages(ent, limit=MAX_MESSAGES, **kw):
        n += 1
        if local_ts(msg.date) < since:
            return hi, lo, True
        hi, lo = max(hi, msg.id), min(lo or msg.id, msg.id)
        act = getattr(msg, "action", None)
        if act is not None:                      # xizmat xabari: yangi mavzu nomi va h.k.
            if type(act).__name__ == "MessageActionTopicCreate" and getattr(act, "title", None):
                topics.setdefault(msg.id, act.title)
            continue
        author, is_bot = author_of(msg.sender)
        items.append({"id": msg.id, "ts": local_ts(msg.date), "author": author, "bot": is_bot,
                      "text": msg.message or "", "kind": media_kind(msg), "topic": topic_id(msg, forum), "_msg": msg})
    return hi, lo, n < MAX_MESSAGES          # chegaraga yetmay tugadi — guruh boshigacha o'qildi


async def _find_group(cl):
    gid = str(settings.tg_group_id or "").strip()
    if not gid.lstrip("-").isdigit():
        return None
    gid = int(gid)
    async for d in cl.iter_dialogs(limit=500):
        if d.id == gid:
            return d.entity
    try:
        return await cl.get_entity(gid)
    except Exception:  # noqa
        return None


async def sync(days: int = 0, media: bool = True, media_max: int = MEDIA_MAX) -> dict:
    """Ishchilar guruhining arxivini (hamma mavzular) o'qib bazaga qo'shadi. Keyingi safar — faqat yangilari."""
    from .group_insights import KEEP_DAYS
    days = min(days or KEEP_DAYS, KEEP_DAYS)
    c = get()
    if not c.get("session"):
        return {"ok": False, "error": "Telegram akkaunt ulanmagan (Sozlamalar → Telegram → «Akkaunt orqali arxiv»)"}
    if not available():
        return {"ok": False, "error": "Serverda Telethon o'rnatilmagan"}
    if _lock.locked():
        return {"ok": False, "band": True, "error": "Arxiv hozir o'qilmoqda — biroz kuting"}
    async with _lock:
        _state["ishlayapti"] = True
        cl = _client(c["api_id"], c["api_hash"], c["session"])
        try:
            await cl.connect()
            if not await cl.is_user_authorized():
                c["xato"] = ERR["AuthKeyUnregisteredError"]
                db.kv_set(KEY, c)
                return {"ok": False, "error": c["xato"]}
            ent = await _find_group(cl)
            if ent is None:
                return {"ok": False, "error": "Ishchilar guruhi topilmadi: guruh MUDIR ga ulanganmi (/ulash) va bu akkaunt "
                                              "o'sha guruh a'zosimi?"}
            chat_id = int(settings.tg_group_id)
            forum = bool(getattr(ent, "forum", False))
            topics = await _topics(cl, ent) if forum else {}
            key = str(chat_id)
            last_id = int((c.get("last_id") or {}).get(key) or 0)
            back = (c.get("eski") or {}).get(key) or {}
            if last_id and key not in (c.get("eski") or {}):    # eski versiya: qayerda to'xtagani yozilmagan — taxminan
                back = {"id": max(1, last_id - MAX_MESSAGES), "tayyor": False}
            have = db.q1("SELECT COUNT(*) n FROM group_messages WHERE chat_id=?", (chat_id,))["n"]
            if last_id and have < 0.5 * int((c.get("bazada") or {}).get(key) or 0):
                log.info("tg akkaunt: baza tozalangan (%s ta qolgan) — arxiv qayta o'qiladi", have)
                last_id, back = 0, {}
            since_s = (db.local_now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
            items: list = []
            hi, lo, full = await _read(cl, ent, forum, topics, since_s, items, min_id=last_id)
            max_id = max(last_id, hi)
            if not last_id:                                    # birinchi o'qish
                back = {"id": lo, "tayyor": full}
            elif back and not back.get("tayyor") and back.get("id"):   # avvalgi safar chegaraga yetgan — eskilarini davom
                _, lo2, full2 = await _read(cl, ent, forum, topics, since_s, items, offset_id=int(back["id"]))
                back = {"id": lo2 or back["id"], "tayyor": full2}
            stat: dict = {}
            added, rows = store(chat_id, items, topics, stat)
            _state["natija"] = {"ok": True, "korildi": len(items), "qoshildi": added, "mavzular": sorted(set(topics.values())),
                                "fayl_tahlili": 0, "jarayonda": bool(media and rows), "guruh": getattr(ent, "title", ""),
                                "vaqt": db.now()}
            log.info("tg akkaunt arxivi: %s xabar o'qildi, %s qo'shildi (o'tkazildi: %s), %s mavzu, arxiv to'liq: %s",
                     len(items), added, stat, len(set(topics.values())), back.get("tayyor"))
            analysed = await _analyze(cl, rows, media_max) if media and rows else 0
            c = get() or c
            c.setdefault("last_id", {})[key] = max_id
            c.setdefault("eski", {})[key] = back
            c.setdefault("bazada", {})[key] = db.q1("SELECT COUNT(*) n FROM group_messages WHERE chat_id=?", (chat_id,))["n"]
            c.update(oxirgi_sinx=db.now(), jami=int(c.get("jami") or 0) + added, xato="")
            db.kv_set(KEY, c)
            res = {"ok": True, "korildi": len(items), "qoshildi": added, "mavzular": sorted(set(topics.values())),
                   "fayl_tahlili": analysed, "guruh": getattr(ent, "title", ""), "otkazildi": stat,
                   "arxiv_toliq": bool(back.get("tayyor"))}
            _state["natija"] = {**res, "vaqt": db.now()}
            log.info("tg akkaunt arxivi: %s ko'rildi, %s qo'shildi, %s fayl tahlili", len(items), added, analysed)
            return res
        except Exception as e:  # noqa
            log.warning("tg akkaunt sinxron xatosi: %s", type(e).__name__)
            msg = _err(e)
            if type(e).__name__ in ("AuthKeyUnregisteredError", "SessionRevokedError", "UserDeactivatedError"):
                c["xato"] = msg
                db.kv_set(KEY, c)
            return {"ok": False, "error": msg}
        finally:
            _state["ishlayapti"] = False
            try:
                await cl.disconnect()
            except Exception:  # noqa
                pass


async def sync_safe(**kw) -> dict:
    try:
        return await sync(**kw)
    except Exception as e:  # noqa
        log.warning("tg akkaunt: %s", type(e).__name__)
        return {"ok": False, "error": type(e).__name__}


async def auto_sync():
    """Scheduler: har 30 daqiqada yangi xabarlar (akkaunt ulangan bo'lsa)."""
    if get().get("session") and not get().get("xato"):
        await sync_safe(days=7)


async def fresh(timeout: float = 25) -> None:
    """Guruh tahlilidan oldin: oxirgi sinxron 10 daqiqadan eski bo'lsa tez yangilaydi (fayllarsiz)."""
    c = get()
    if not c.get("session") or c.get("xato"):
        return
    last = c.get("oxirgi_sinx") or ""
    if last and last > (db.local_now() - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S"):
        return
    try:
        await asyncio.wait_for(sync_safe(media=False), timeout)
    except Exception:  # noqa
        pass
