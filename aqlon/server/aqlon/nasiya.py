"""Nasiya muddatini haridorlarga SMS orqali eslatish — boshliqning Android telefonidagi MUDIR ilovasi yuboradi
(alohida SMS xizmati va mijozlar uchun bot shart emas).

Kimga: qarzi bor va telefoni yozilgan mijozlar —
  * eslatma: muddatga `sms_eslatma_kun` kun qoldi;  * bugun: muddat bugun;
  * kechikdi: muddat o'tgan (har 3 kunda bir martadan ko'p emas).
Rejim (`biznes.nasiya_sms`): ochiq — yuborilmaydi; tasdiq — boshliqqa ro'yxat, u tasdiqlasa yuboriladi; avto — o'zi yuboradi.
Pilot rejimi yoki AI to'xtatilgan bo'lsa — hech narsa yuborilmaydi.
"""
import re
from datetime import timedelta

from . import biznes, db
from .config import settings
from .mijozlar import due_info
from .pc_hub import hub


def _fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def _phone(p: str | None) -> str | None:
    d = re.sub(r"\D", "", p or "")
    if len(d) == 9:
        d = "998" + d
    return "+" + d if len(d) == 12 and d.startswith("998") else None


def _text(c: dict, d: dict) -> str:
    st = biznes.get()
    try:
        return st["sms_shablon"].format(ism=c["name"], qarz=_fmt(c["debt"]), muddat=d.get("muddat") or "—",
                                        kompaniya=settings.company)
    except (KeyError, IndexError, ValueError):
        return biznes.DEFAULT["sms_shablon"].format(ism=c["name"], qarz=_fmt(c["debt"]), muddat=d.get("muddat") or "—",
                                                    kompaniya=settings.company)


def candidates() -> list[dict]:
    st = biznes.get()
    since = (db.local_now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for c in db.q("SELECT * FROM clients WHERE debt>0 AND phone IS NOT NULL AND phone<>'' ORDER BY debt DESC"):
        ph = _phone(c["phone"])
        if not ph:
            continue
        d = due_info(c, st["nasiya_kun"])
        if not d.get("muddat"):
            continue
        if d["otgan_kun"] > 0:
            why = "kechikdi"
        elif d.get("qolgan_kun") == 0:
            why = "bugun"
        elif d.get("qolgan_kun") == st["sms_eslatma_kun"]:
            why = "eslatma"
        else:
            continue
        if db.q1("SELECT 1 x FROM sms_log WHERE client_id=? AND status='yuborildi' AND ts>=?", (c["id"], since)):
            continue
        out.append({"id": c["id"], "mijoz": c["name"], "telefon": ph, "qarz": round(c["debt"]), "muddat": d["muddat"],
                    "otgan_kun": d["otgan_kun"], "sabab": why, "matn": _text(c, d)})
    return out


async def send(ids: list[int] | None = None, tasdiqlandi: bool = False) -> dict:
    rows = candidates()
    if ids:
        rows = [r for r in rows if r["id"] in set(ids)]
    if not rows:
        return {"ok": True, "yuborildi": 0, "izoh": "Hozir SMS kerak bo'lgan haridor yo'q (muddati yaqin/o'tgan, telefoni bor)."}
    if not tasdiqlandi:
        return {"tasdiq_kerak": True, "soni": len(rows), "korinish": rows[:15],
                "korsatma": "Boshliqqa ro'yxat va namunaviy matnni ko'rsat; 'ha' desa tasdiqlandi=true bilan qayta chaqir."}
    if settings.pilot_mode:
        return {"ok": False, "pilot": True, "soni": len(rows),
                "izoh": "Pilot rejimi yoqiq — SMS yuborilmadi (Sozlamalar → Telegram → «Haqiqiy yuborish»)."}
    dev = hub.pick("telefon")
    if not dev:
        return {"ok": False, "error": "Telefon ulanmagan: SMS telefoningizdagi MUDIR ilovasi orqali ketadi. "
                                      "Qurilmalar → Qurilma ulash dan telefonni ulang.", "soni": len(rows)}
    sent, failed = 0, []
    for r in rows:
        res = await hub.call("sms_send", {"raqam": r["telefon"], "text": r["matn"]}, pc=dev, timeout=40)
        ok = bool(res.get("ok"))
        db.ex("INSERT INTO sms_log(ts, client_id, phone, text, status) VALUES (?,?,?,?,?)",
              (db.now(), r["id"], r["telefon"], r["matn"], "yuborildi" if ok else "xato"))
        if ok:
            sent += 1
        else:
            failed.append({"mijoz": r["mijoz"], "xato": res.get("error")})
    db.audit("MUDIR", "nasiya_sms", {"yuborildi": sent, "xato": len(failed)})
    return {"ok": sent > 0, "yuborildi": sent, "xatolar": failed[:10]}


def history(limit: int = 30) -> dict:
    return {"sms": db.q("""SELECT l.ts, c.name mijoz, l.phone, l.status, l.text FROM sms_log l LEFT JOIN clients c ON c.id=l.client_id
                           ORDER BY l.id DESC LIMIT ?""", (limit,))}


async def job() -> dict:
    """Ish kunlari 10:30: rejimga qarab SMS yuboradi yoki boshliqqa ro'yxat beradi."""
    from .bots import messenger
    st = biznes.get()
    if st["nasiya_sms"] == "ochiq" or biznes.paused():
        return {"skip": True}
    rows = candidates()
    if not rows:
        return {"soni": 0}
    if st["nasiya_sms"] == "avto" and not settings.pilot_mode and hub.pick("telefon"):
        res = await send(tasdiqlandi=True)
        await messenger.notify_boss(f"📱 *Nasiya SMS:* {res.get('yuborildi', 0)} ta haridorga muddat eslatmasi yuborildi.")
        return res
    lines = "\n".join(f"• {r['mijoz']} — {_fmt(r['qarz'])} so'm, muddat {r['muddat']}"
                      + (f" ({r['otgan_kun']} kun o'tdi)" if r["otgan_kun"] else "") for r in rows[:15])
    text = (f"📱 *Nasiya SMS kerak — {len(rows)} ta haridor:*\n{lines}\n\n"
            "Yuborish uchun MUDIR ga «nasiya SMS larni yubor» deng yoki ilovada Moliya → Nasiya SMS.")
    db.ex("INSERT OR REPLACE INTO alerts_log(key, ts, text) VALUES (?,?,?)", (f"nasiya:{db.today()}", db.now(), text))
    await messenger.notify_boss(text)
    return {"soni": len(rows), "kutilmoqda": True}
