"""Avtomatlashtirish va kuzatuv: takroriy ishlarni MUDIR o'zi bajaradi.

Misollar: "har kuni 8:00 da dollar kursi va ob-havoni yubor", "har dushanba 9:00 da o'tgan haftalik xarajat tahlili",
"har soatda Telegramdagi o'qilmagan muhim xabarlarni tekshir", "har kuni 21:00 da bajarilmagan ishlarimni ayt".
Vaqti kelganda buyruq agentga beriladi (barcha asboblar bilan), natija egasining Telegramiga va ilovaga yuboriladi.
"""
import logging
from datetime import datetime, timedelta

from . import db

log = logging.getLogger("aqlon.avtomat")
KEY = "conn:avtomat"          # conn:* — Render qayta ishga tushsa ham omborda saqlanadi
TAKROR = ("bir_marta", "har_kun", "ish_kunlari", "dam_olish", "haftalik", "har_soat")
KUNLAR = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]


def _all() -> list[dict]:
    return db.kv_get(KEY) or []


def _save(items: list[dict]):
    db.kv_set(KEY, items)


def next_run(takror: str, vaqt: str, kun: str | None, after: datetime) -> datetime | None:
    hh, mm = (int(x) for x in vaqt.split(":")[:2])
    if takror == "har_soat":
        t = after.replace(minute=mm, second=0, microsecond=0)
        return t if t > after else t + timedelta(hours=1)
    t = after.replace(hour=hh, minute=mm, second=0, microsecond=0)
    for _ in range(9):
        if t > after:
            wd = t.weekday()
            if (takror in ("har_kun", "bir_marta") or (takror == "ish_kunlari" and wd < 5)
                    or (takror == "dam_olish" and wd >= 5) or (takror == "haftalik" and KUNLAR[wd] == (kun or "dushanba"))):
                return t
        t += timedelta(days=1)
    return None


def add(buyruq: str, vaqt: str, takror: str = "har_kun", kun: str | None = None, nom: str = "") -> dict:
    buyruq = (buyruq or "").strip()
    if len(buyruq) < 3:
        return {"ok": False, "error": "Nima qilish kerakligi (buyruq) yozilmagan"}
    takror = takror if takror in TAKROR else "har_kun"
    kun = (kun or "").lower().strip() or None
    if takror == "haftalik" and kun not in KUNLAR:
        return {"ok": False, "error": f"Haftalik uchun kun kerak: {', '.join(KUNLAR)}"}
    try:
        if len(vaqt.strip()) > 5:                        # bir martalik: YYYY-MM-DD HH:MM
            first = datetime.strptime(vaqt.strip()[:16], "%Y-%m-%d %H:%M")
            takror, vaqt = "bir_marta", first.strftime("%H:%M")
        else:
            first = next_run(takror, vaqt.strip(), kun, db.local_now())
    except ValueError:
        return {"ok": False, "error": "Vaqt: HH:MM (takroriy) yoki YYYY-MM-DD HH:MM (bir martalik)"}
    items = _all()
    nid = max([i["id"] for i in items], default=0) + 1
    it = {"id": nid, "nom": nom or buyruq[:40], "buyruq": buyruq, "vaqt": vaqt.strip()[:5], "takror": takror, "kun": kun,
          "keyingi": first.strftime("%Y-%m-%d %H:%M") if first else None, "faol": True, "oxirgi": None, "natija": None}
    items.append(it)
    _save(items)
    return {"ok": True, "vazifa": it}


def listing() -> dict:
    return {"vazifalar": _all()}


def update(vid: int, faol: bool | None = None, ochirish: bool = False) -> dict:
    items = _all()
    it = next((i for i in items if i["id"] == int(vid)), None)
    if not it:
        return {"ok": False, "error": f"#{vid} avtomatik vazifa topilmadi"}
    if ochirish:
        items.remove(it)
    elif faol is not None:
        it["faol"] = bool(faol)
        if faol:
            n = next_run(it["takror"], it["vaqt"], it.get("kun"), db.local_now())
            it["keyingi"] = n.strftime("%Y-%m-%d %H:%M") if n else None
    _save(items)
    return {"ok": True, "ochirildi": ochirish, "vazifa": None if ochirish else it}


async def run_due(ask=None, notify=None):
    """Har daqiqada (scheduler): vaqti kelgan vazifalarni bajaradi."""
    now = db.local_now()
    stamp = now.strftime("%Y-%m-%d %H:%M")
    items = _all()
    due = [i for i in items if i.get("faol") and i.get("keyingi") and i["keyingi"] <= stamp]
    if not due:
        return 0
    if ask is None:
        from .agent import core
        ask = core.ask
    if notify is None:
        from .bots import messenger
        notify = messenger.notify_boss
    for it in due:                                     # avval keyingi vaqtni yozamiz — xato bo'lsa ham qayta-qayta ishlamasin
        n = None if it["takror"] == "bir_marta" else next_run(it["takror"], it["vaqt"], it.get("kun"), now)
        it["keyingi"] = n.strftime("%Y-%m-%d %H:%M") if n else None
        it["faol"] = bool(n)
        it["oxirgi"] = stamp
    _save(items)
    for it in due:
        try:
            if it.get("jarayon"):                      # Workflow Builder: vaqti kelgan ish jarayoni
                from . import jarayon
                r = await jarayon.wf_run(it["jarayon"], notify=False)
                text = (r.get("yakuniy") or r.get("error") or "").strip()
            else:
                r = await ask(f"[Avtomatik vazifa #{it['id']} — boshliq oldindan buyurgan, hozir o'zing bajar. Tasdiq so'rash "
                              f"kerak bo'lgan amalni bajarma, faqat taklif qil. Natijani qisqa va aniq yoz.]\n{it['buyruq']}",
                              session=f"avto:{it['id']}")
                text = (r.get("text") or "").strip()
        except Exception as e:  # noqa
            log.warning("Avtomatik vazifa #%s: %s", it["id"], e)
            text = f"Bajarib bo'lmadi: {str(e)[:200]}"
        it["natija"] = text[:500]
        msg = f"🤖 {it['nom']}\n\n{text}"
        await notify(msg)
        db.ex("INSERT OR REPLACE INTO alerts_log(key, ts, text) VALUES (?,?,?)", (f"avto:{it['id']}:{stamp}", stamp, msg[:1000]))
    _save([next((d for d in due if d["id"] == i["id"]), i) for i in _all()])
    return len(due)
