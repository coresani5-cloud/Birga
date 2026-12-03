"""Telegram bot (long polling).

- Xodim: `/start AQ1234` — boshliq bergan kod bilan ulanadi. `/vazifalar`, `/buyruqlar`.
  Vazifa ostidagi "✅ Bajardim" va buyruq ostidagi "📖 Tanishdim" tugmalari.
- Boshliq (TELEGRAM_BOSS_CHAT_ID): istalgan savol -> AQLon agenti javob beradi; tasdiq tugmalari.
- Ishchilar guruhi (TELEGRAM_GROUP_ID): xabarlar haftalik tahlil uchun saqlanadi.
"""
from __future__ import annotations

import logging
import threading
import time

from . import db, notify
from .config import settings
from .timeutil import bugun_str, hozir_str

log = logging.getLogger("aqlon.telegram")


def _xodim(chat_id) -> dict | None:
    return db.one("SELECT * FROM xodimlar WHERE telegram_id=? AND faol=1", (str(chat_id),))


def _boshliqmi(chat_id) -> bool:
    return bool(settings.tg_boss) and str(chat_id) == str(settings.tg_boss)


def vazifalar_matni(xodim_id: int) -> tuple[str, list]:
    rows = db.query("SELECT id, sarlavha, muddat, muhimlik FROM vazifalar WHERE xodim_id=? "
                    "AND holat IN ('ochiq','jarayonda') ORDER BY muddat LIMIT 10", (xodim_id,))
    if not rows:
        return "Sizda ochiq vazifa yo'q. 👍", []
    b = bugun_str()
    satrlar, tugmalar = ["📋 Sizning vazifalaringiz:"], []
    for r in rows:
        belgi = "⏰" if r["muddat"] and r["muddat"] < b else ("🔴" if r["muhimlik"] == "yuqori" else "•")
        satrlar.append(f"{belgi} #{r['id']} {r['sarlavha']} — {r['muddat'] or '—'}")
        tugmalar.append([{"text": f"✅ #{r['id']} bajardim", "callback_data": f"vazifa:{r['id']}:bajarildi"}])
    return "\n".join(satrlar), tugmalar


def buyruqlar_matni(xodim_id: int) -> tuple[str, list]:
    rows = db.query("SELECT b.id, b.raqam, b.sarlavha, b.matn FROM buyruqlar b WHERE b.id NOT IN "
                    "(SELECT buyruq_id FROM tanishuv WHERE xodim_id=?) ORDER BY b.id", (xodim_id,))
    if not rows:
        return "Barcha buyruqlar bilan tanishgansiz. ✅", []
    satrlar, tugmalar = ["📜 Tanishishingiz kerak bo'lgan buyruqlar:"], []
    for r in rows:
        satrlar.append(f"\n{r['raqam'] or ''} {r['sarlavha']}\n{r['matn']}")
        tugmalar.append([{"text": f"📖 {r['raqam'] or r['id']} bilan tanishdim", "callback_data": f"tanish:{r['id']}"}])
    return "\n".join(satrlar), tugmalar


def xabar_ishla(msg: dict) -> None:
    chat = msg.get("chat", {})
    chat_id, matn = chat.get("id"), (msg.get("text") or "").strip()
    if chat.get("type") in ("group", "supergroup"):
        if not settings.tg_group or str(chat_id) == str(settings.tg_group):
            u = msg.get("from", {})
            x = _xodim(u.get("id"))
            db.execute("INSERT INTO telegram_xabarlar(chat_id,xodim_id,muallif,matn) VALUES(?,?,?,?)",
                       (str(chat_id), x["id"] if x else None,
                        x["ism"] if x else (u.get("first_name") or "") + " " + (u.get("last_name") or ""), matn))
        return
    if not matn:
        return
    if matn.startswith("/start"):
        kod = matn.split(maxsplit=1)[1].strip() if " " in matn else ""
        if _boshliqmi(chat_id):
            notify.yubor(chat_id, "Assalomu alaykum! Men AQLon. Savolingizni yozing: masalan «Bugungi hisobot».")
            return
        if not kod:
            notify.yubor(chat_id, "Assalomu alaykum! Ulanish uchun boshliqdan olingan kodni yuboring: /start KOD")
            return
        x = db.one("SELECT id, ism FROM xodimlar WHERE link_code=? AND faol=1", (kod.upper(),))
        if not x:
            notify.yubor(chat_id, "❌ Kod noto'g'ri. Boshliqdan qayta so'rang.")
            return
        db.execute("UPDATE xodimlar SET telegram_id=? WHERE id=?", (str(chat_id), x["id"]))
        db.audit("telegram_ulandi", x["ism"])
        notify.yubor(chat_id, f"✅ {x['ism']}, siz AQLon botiga ulandingiz.\n/vazifalar — vazifalarim\n"
                              "/buyruqlar — tanishish kerak bo'lgan buyruqlar")
        return
    if _boshliqmi(chat_id):
        from .agent import get_agent
        r = get_agent().javob(matn, sessiya="telegram")
        tugmalar = [[{"text": f"✅ Tasdiqlayman #{t['id']}", "callback_data": f"tasdiq:{t['id']}:ha"},
                     {"text": "❌ Bekor", "callback_data": f"tasdiq:{t['id']}:yoq"}] for t in r["tasdiqlar"]]
        notify.yubor(chat_id, r["javob"].replace("**", ""), tugmalar or None)
        return
    x = _xodim(chat_id)
    if not x:
        notify.yubor(chat_id, "Siz hali ulanmagansiz. Boshliqdan kod olib, /start KOD yuboring.")
        return
    if matn.startswith("/vazifa"):
        t, k = vazifalar_matni(x["id"])
        notify.yubor(chat_id, t, k or None)
    elif matn.startswith("/buyruq"):
        t, k = buyruqlar_matni(x["id"])
        notify.yubor(chat_id, t, k or None)
    else:
        notify.yubor(chat_id, "Buyruqlar: /vazifalar, /buyruqlar")


def callback_ishla(cb: dict) -> None:
    chat_id = cb.get("from", {}).get("id")
    data = cb.get("data") or ""
    javob = "Bajarildi"
    qism = data.split(":")
    if qism[0] == "vazifa" and len(qism) == 3:
        x = _xodim(chat_id)
        v = db.one("SELECT id, sarlavha, xodim_id FROM vazifalar WHERE id=?", (int(qism[1]),))
        if x and v and v["xodim_id"] == x["id"]:
            db.execute("UPDATE vazifalar SET holat='bajarildi', bajarilgan_at=? WHERE id=?", (hozir_str(), v["id"]))
            javob = "✅ Vazifa bajarildi deb belgilandi"
            notify.boshliqqa(f"✅ {x['ism']} vazifani bajardi: {v['sarlavha']}")
        else:
            javob = "Bu vazifa sizga tegishli emas"
    elif qism[0] == "tanish" and len(qism) == 2:
        x = _xodim(chat_id)
        if x:
            db.execute("INSERT OR IGNORE INTO tanishuv(buyruq_id,xodim_id) VALUES(?,?)", (int(qism[1]), x["id"]))
            javob = "📖 Tanishganingiz qayd etildi"
    elif qism[0] == "tasdiq" and len(qism) == 3 and _boshliqmi(chat_id):
        from .tools import tasdiqni_bajar
        r = tasdiqni_bajar(int(qism[1]), qism[2] == "ha")
        javob = ("✅ " if r.get("ok") else "⚠️ ") + (r.get("holat") or r.get("xato") or "")
        notify.boshliqqa(f"{javob}: {r.get('tavsif', '')}")
    notify.tg("answerCallbackQuery", callback_query_id=cb.get("id"), text=javob[:190])


def update_ishla(u: dict) -> None:
    try:
        if "message" in u:
            xabar_ishla(u["message"])
        elif "callback_query" in u:
            callback_ishla(u["callback_query"])
    except Exception:
        log.exception("Telegram update xatosi")


class Bot(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="aqlon-telegram")
        self.offset = 0
        self.stop = threading.Event()

    def run(self) -> None:
        log.info("Telegram bot ishga tushdi")
        notify.tg("setMyCommands", commands=[{"command": "vazifalar", "description": "Mening vazifalarim"},
                                             {"command": "buyruqlar", "description": "Buyruqlar bilan tanishish"}])
        while not self.stop.is_set():
            r = notify.tg("getUpdates", offset=self.offset, timeout=25,
                          allowed_updates=["message", "callback_query"])
            if not r or not r.get("ok"):
                time.sleep(5)
                continue
            for u in r.get("result", []):
                self.offset = u["update_id"] + 1
                update_ishla(u)


def start() -> Bot | None:
    if not settings.tg_token:
        return None
    b = Bot()
    b.start()
    return b
