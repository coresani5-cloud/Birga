"""Telegram kanal va ishchilar guruhi tahlili (Bot API orqali — bot kanalda admin, guruhda a'zo bo'lishi kerak).

- Obunachilar/a'zolar soni har kuni `social_stats` ga yoziladi (`telegram_kanal` / `telegram_guruh`) — o'sish shundan hisoblanadi.
- Kanal postlari (bot admin bo'lgach chiqqanlari) `tg_posts` jadvaliga yoziladi: vaqt, turi, matn boshi.
- Guruh xabarlari `group_messages` da (group_insights) — faollik, eng faol a'zolar, soatlar.
Cheklov: Bot API postlarning ko'rishlar sonini bermaydi — bu ochiq aytiladi, taxmin qilinmaydi.
"""
from collections import Counter

from . import db
from .config import settings

def log_post(chat_id, msg_id: int, kind: str, text: str) -> None:
    db.ex("INSERT OR IGNORE INTO tg_posts VALUES (?,?,?,?,?)", (str(chat_id), msg_id, db.now(), kind, (text or "")[:500]))


async def _count(chat: str) -> tuple[int | None, str]:
    from .tg_conn import tg
    if not settings.tg_token or not chat:
        return None, ""
    r = await tg(settings.tg_token, "getChatMemberCount", chat_id=chat)
    c = await tg(settings.tg_token, "getChat", chat_id=chat)
    return (r.get("result") if r.get("ok") else None), ((c.get("result") or {}).get("title") or chat)


def _growth(platform: str, now: int) -> dict:
    out = {}
    for d in (1, 7, 30):
        r = db.q1("SELECT value FROM social_stats WHERE platform=? AND metric='azolar' AND date<=date(?, ?) "
                  "ORDER BY date DESC LIMIT 1", (platform, db.today(), f"-{d} day"))
        if r:
            out[f"{d}_kun"] = int(now - r["value"])
    return out


async def record() -> dict:
    """Kunlik: kanal va guruh a'zolari sonini yozadi (scheduler)."""
    res = {}
    for platform, chat in (("telegram_kanal", settings.tg_channel_id), ("telegram_guruh", settings.tg_group_id)):
        n, _ = await _count(chat)
        if n is not None:
            db.ex("INSERT OR REPLACE INTO social_stats VALUES (?,?,?,?)", (platform, "azolar", n, db.today()))
            res[platform] = n
    return res


async def analyze(kim: str = "hammasi", kunlar: int = 7) -> dict:
    if not settings.tg_token:
        return {"ok": False, "error": "Telegram bot ulanmagan (Sozlamalar → Ulanishlar → Telegram)."}
    kunlar = max(1, min(int(kunlar or 7), 60))
    from datetime import timedelta
    since = (db.local_now() - timedelta(days=kunlar)).strftime("%Y-%m-%d %H:%M")
    out = {"ok": True, "davr_kun": kunlar, "vaqt": db.now()}
    await record()
    if kim in ("kanal", "hammasi"):
        ch = settings.tg_channel_id
        if not ch:
            out["kanal"] = {"ulangan": False, "izoh": "Kanal ulanmagan: botni kanalga admin qiling va Sozlamalarda @nomini yozing."}
        else:
            n, title = await _count(ch)
            posts = db.q("SELECT ts, kind, text FROM tg_posts WHERE chat_id=? AND ts>=? ORDER BY ts DESC", (str(ch), since))
            kinds = Counter(p["kind"] for p in posts)
            hours = Counter(int(p["ts"][11:13]) for p in posts if len(p["ts"]) > 13)
            out["kanal"] = {"nomi": title, "obunachilar": n, "osish": _growth("telegram_kanal", n) if n is not None else {},
                            "postlar_soni": len(posts), "post_turlari": dict(kinds),
                            "eng_kop_post_soati": hours.most_common(1)[0][0] if hours else None,
                            "oxirgi_postlar": [{"vaqt": p["ts"], "turi": p["kind"], "matn": p["text"][:120]} for p in posts[:5]],
                            "izoh": "Ko'rishlar soni Bot API da yo'q. Postlar bot admin bo'lgandan keyin hisoblanadi."}
    if kim in ("guruh", "hammasi"):
        gr = settings.tg_group_id
        if not gr:
            out["guruh"] = {"ulangan": False, "izoh": "Guruh ulanmagan: botni guruhga qo'shib, guruhda /ulash yozing."}
        else:
            n, title = await _count(gr)
            msgs = db.q("SELECT ts, author, text FROM group_messages WHERE chat_id=? AND ts>=?", (int(gr), since))
            authors = Counter(m["author"] for m in msgs)
            hours = Counter(int(m["ts"][11:13]) for m in msgs if m["ts"] and len(m["ts"]) > 13)
            qs = [m["text"][:120] for m in msgs if "?" in (m["text"] or "")][-5:]
            out["guruh"] = {"nomi": title, "azolar": n, "osish": _growth("telegram_guruh", n) if n is not None else {},
                            "xabarlar_soni": len(msgs), "faol_azolar": len(authors),
                            "eng_faollar": [{"ism": a, "xabar": c} for a, c in authors.most_common(5)],
                            "eng_faol_soat": hours.most_common(1)[0][0] if hours else None, "oxirgi_savollar": qs,
                            "izoh": "Xabarlar bot guruhga qo'shilgandan keyin yig'iladi (BotFather → /setprivacy → Disable "
                                    "yoki botni admin qiling, aks holda bot faqat buyruqlarni ko'radi)."}
    return out
