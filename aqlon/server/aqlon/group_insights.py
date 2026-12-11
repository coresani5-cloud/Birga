"""Ishchilar Telegram guruhi tahlili.

Bot guruhdagi xabarlarni ko'rishi uchun BotFather'da: /setprivacy -> Disable.
Xodimlarga guruh yozishmalari ish tahlili uchun saqlanishini oldindan ayting.
Xabarlar 60 kundan keyin avtomatik o'chiriladi.
"""
from datetime import timedelta

from . import db
from .bots import messenger
from .config import settings

KEEP_DAYS = 180


def log_message(chat_id: int, author: str, tg_id: int, text: str) -> None:
    if not text or text.startswith("/"):
        return
    emp = db.q1("SELECT id FROM employees WHERE tg_id=?", (tg_id,))
    db.ex("INSERT INTO group_messages(chat_id, ts, author, employee_id, text) VALUES (?,?,?,?,?)",
          (chat_id, db.now(), author, emp["id"] if emp else None, text[:3000]))


def cleanup() -> int:
    cut = (db.local_now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    before = db.q1("SELECT COUNT(*) n FROM group_messages")["n"]
    db.ex("DELETE FROM group_messages WHERE ts<?", (cut,))
    return before - db.q1("SELECT COUNT(*) n FROM group_messages")["n"]


def _messages(days: int) -> list[dict]:
    since = (db.local_now() - timedelta(days=days)).strftime("%Y-%m-%d")
    return db.q("SELECT ts, author, text FROM group_messages WHERE ts>=? ORDER BY ts", (since,))


async def weekly_digest(days: int = 7, send: bool = True) -> str:
    from . import tg_user
    await tg_user.fresh()                      # akkaunt ulangan bo'lsa — eng yangi xabarlar va mavzular arxivdan
    rows = _messages(days)
    if not rows:
        from . import tg_conn
        c = tg_conn.get() or {}
        if not c.get("group"):
            return ("Ishchilar guruhi hali ulanmagan. Botni guruhga qo'shing va guruhda /ulash yozing "
                    "(yoki Sozlamalar → Telegram ga guruh havolasini qo'ying).")
        acc = {}
        try:
            acc = await tg_conn.group_access(c)
        except Exception:  # noqa
            pass
        if acc and not acc.get("guruh_oqiydi"):
            return acc["maslahat"]
        return (f"«{c.get('group_title') or 'guruh'}» ulangan, lekin oxirgi {days} kunda saqlangan xabar yo'q. "
                "Bot faqat ulangandan keyingi xabarlarni ko'radi. Eski yozishmalar va hamma mavzular uchun Sozlamalar → "
                "Telegram → «👤 Telegram akkaunt orqali arxiv» ni ulang.")
    active = {}
    for r in rows:
        active[r["author"]] = active.get(r["author"], 0) + 1
    top = ", ".join(f"{a} ({n})" for a, n in sorted(active.items(), key=lambda x: -x[1])[:5])
    text_block = "\n".join(f"[{r['ts'][5:16]}] {r['author']}: {r['text']}" for r in rows)[-60_000:]
    from .agent.core import complete
    summary = await complete(
        f"Bu — {settings.company} ishchilar Telegram guruhining oxirgi {days} kunlik yozishmalari. Boshliq uchun "
        "o'zbek tilida qisqa xulosa yoz (Telegram, *qalin* markdown, 12-18 qator):\n"
        "1) Eng ko'p takrorlangan savollar va muammolar\n2) Shikoyatlar va ziddiyatlar (kim, nima haqida)\n"
        "3) Javobsiz qolgan yoki hal qilinmagan masalalar\n4) Ijobiy holatlar\n5) Boshliq uchun 2-3 ta aniq tavsiya "
        "(masalan, qaysi qoidani aniqlashtirish kerak).\n"
        "«[rasm]/[ovozli xabar]/[video]/[fayl] ... — mazmuni: ...» — fayl ichidagi narsa (rasm tavsifi, ovoz matni); ularni ham tahlil qil.\nXabar boshidagi «#Nom:» — forum mavzusi; muhim mavzular bo'yicha ham alohida 1-2 qator yoz.\n"
        "Shaxsiy hayotga oid narsalarni xulosaga kiritma.\n\n"
        + text_block, purpose="guruh_tahlili", max_tokens=1400)
    if not summary:
        summary = f"Guruhda {len(rows)} ta xabar. Eng faollar: {top}. (Batafsil tahlil uchun AI kaliti kerak.)"
    else:
        summary = f"👥 *Ishchilar guruhi — {days} kunlik tahlil* ({len(rows)} xabar; faollar: {top})\n\n" + summary
    if send:
        await messenger.notify_boss(summary)
    return summary


# ------------------------------------------------------------------ eski yozishmalarni import (Telegram Desktop eksporti)
MEDIA_NAMES = {"voice_message": "ovozli xabar", "audio_file": "audio", "video_file": "video", "video_message": "video xabar",
               "sticker": "stiker", "animation": "gif"}
MEDIA_EXT = {".jpg": ("rasm", "image/jpeg"), ".jpeg": ("rasm", "image/jpeg"), ".png": ("rasm", "image/png"),
             ".ogg": ("ovoz", "audio/ogg"), ".oga": ("ovoz", "audio/ogg"), ".mp3": ("ovoz", "audio/mpeg"),
             ".m4a": ("ovoz", "audio/mp4"), ".mp4": ("video", "video/mp4")}
IMPORT_MEDIA_MAX = 80          # bitta importda ichi tahlil qilinadigan fayllar (Gemini kvotasini asrash uchun)


def _plain(t) -> str:
    if isinstance(t, str):
        return t
    if isinstance(t, list):
        return "".join(x if isinstance(x, str) else str(x.get("text", "")) for x in t)
    return ""


def parse_export(data: bytes) -> tuple[dict, dict]:
    """Telegram Desktop eksporti: `result.json` yoki shu va media fayllari bo'lgan ZIP. -> (json, {yo'l: bayt})."""
    import io
    import json
    import zipfile
    files: dict[str, bytes] = {}
    if data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist()
        jname = next((n for n in names if n.endswith("result.json")), None)
        if not jname:
            raise ValueError("ZIP ichida result.json topilmadi (Telegram Desktop → Export chat history → JSON)")
        root = jname[: -len("result.json")]
        for n in names:
            low = n.lower()
            if n != jname and any(low.endswith(e) for e in MEDIA_EXT) and z.getinfo(n).file_size <= 19 * 1024 * 1024:
                files[n[len(root):]] = z.read(n)
        data = z.read(jname)
    try:
        j = json.loads(data.decode("utf-8-sig"))
    except Exception as e:  # noqa
        raise ValueError("Fayl Telegram eksporti emas: JSON formatida eksport qiling") from e
    if not isinstance(j, dict) or not isinstance(j.get("messages"), list):
        raise ValueError("Bu Telegram chat eksporti emas (messages topilmadi)")
    return j, files


def import_export(data: bytes, days: int = KEEP_DAYS) -> dict:
    """Eski guruh yozishmalarini (mavzulari bilan) bazaga qo'shadi. Takrorlanganlari qo'shilmaydi.
    Ichi tahlil qilinadigan media ro'yxati `_pending` qaytariladi (fonda `analyze_imported`)."""
    j, files = parse_export(data)
    chat = int(settings.tg_group_id) if str(settings.tg_group_id or "").lstrip("-").isdigit() else -(10 ** 12 + int(j.get("id") or 0))
    since = (db.local_now() - timedelta(days=days)).strftime("%Y-%m-%d")
    topics: dict[int, str] = {}
    topic_of: dict[int, str] = {}
    known = {(r["ts"], r["author"], r["text"].split(" — mazmuni: ")[0]) for r in db.q("SELECT ts, author, text FROM group_messages")}
    emp_by_name = {r["name"].lower(): r["id"] for r in db.q("SELECT id, name FROM employees")}
    added, skipped, pending = 0, 0, []
    for msg in j["messages"]:
        mid, rep = msg.get("id"), msg.get("reply_to_message_id")
        if msg.get("type") == "service":
            if msg.get("action") in ("topic_created", "topic_edit") and msg.get("title"):
                topics[mid] = msg["title"]
                if rep in topics and msg.get("action") == "topic_edit":
                    topics[rep] = msg["title"]
            continue
        topic = topics.get(rep) or topic_of.get(rep) or ""
        if topic:
            topic_of[mid] = topic
        ts = str(msg.get("date") or "").replace("T", " ")[:19]
        if not ts or ts < since:
            continue
        text = _plain(msg.get("text")).strip()
        rel = msg.get("photo") or msg.get("file") or ""
        kind = "rasm" if msg.get("photo") else MEDIA_NAMES.get(msg.get("media_type") or "", "fayl" if msg.get("file") else "")
        if kind:
            text = f"[{kind}] {text}".strip()
        if not text:
            continue
        text = (f"#{topic}: " if topic else "") + text
        author = str(msg.get("from") or msg.get("actor") or "?")
        if (ts, author, text) in known:
            skipped += 1
            continue
        rid = db.ex("INSERT INTO group_messages(chat_id, ts, author, employee_id, text) VALUES (?,?,?,?,?)",
                    (chat, ts, author, emp_by_name.get(author.lower()), text[:3000]))
        known.add((ts, author, text))
        added += 1
        low = rel.lower()
        ext = next((e for e in MEDIA_EXT if low.endswith(e)), None)
        if ext and rel in files and len(pending) < IMPORT_MEDIA_MAX:
            pending.append((rid, files[rel], *MEDIA_EXT[ext]))
    db.audit("boshliq", "guruh_import", {"qoshildi": added, "takror": skipped, "mavzular": len(topics)})
    return {"ok": True, "qoshildi": added, "takror": skipped, "mavzular": sorted(set(topics.values())),
            "fayl_tahlili": len(pending), "_pending": pending,
            "izoh": "" if files else "Rasm/ovozlar ichini ham tahlil qilish uchun eksportni media bilan ZIP qilib yuklang."}


async def analyze_imported(pending: list) -> int:
    """Import qilingan rasm/ovoz/video ichini tahlil qilib, yozuvga «— mazmuni: …» qo'shadi."""
    from . import guruh_media, voice
    done = 0
    for rid, data, kind, mime in pending:
        try:
            if kind == "ovoz" and mime == "audio/ogg":
                about = await voice.stt(data, "voice.ogg")
            else:
                about = await guruh_media._gemini(data, mime, guruh_media.PROMPTS[kind])
        except Exception:  # noqa
            about = ""
        if about:
            row = db.q1("SELECT text FROM group_messages WHERE id=?", (rid,))
            if row:
                db.ex("UPDATE group_messages SET text=? WHERE id=?", ((row["text"] + f" — mazmuni: {about}")[:3000], rid))
                done += 1
    return done
