"""Ishchilar Telegram guruhi tahlili.

Bot guruhdagi xabarlarni ko'rishi uchun BotFather'da: /setprivacy -> Disable.
Xodimlarga guruh yozishmalari ish tahlili uchun saqlanishini oldindan ayting.
Xabarlar 60 kundan keyin avtomatik o'chiriladi.
"""
from datetime import timedelta

from . import db
from .bots import messenger
from .config import settings

KEEP_DAYS = 60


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
                "Xabarlar bot ulangandan keyin yozila boshlaydi.")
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
