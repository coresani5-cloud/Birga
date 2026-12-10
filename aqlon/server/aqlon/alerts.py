"""Darhol ogohlantirishlar: g'ayrioddiy holatlar boshliqqa shu zahoti Telegram orqali yuboriladi.

Har bir hodisa bir marta yuboriladi (alerts_log jadvali takrorlanishni oldini oladi).
"""
from datetime import datetime, timedelta

from . import db
from .bots import messenger
from .config import settings
from .pc_hub import hub


def _hm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    return int(h), int(m)


def in_work_hours(now: datetime | None = None) -> bool:
    now = now or db.local_now()
    if now.weekday() == 6:
        return False
    s, e = _hm(settings.work_start), _hm(settings.work_end)
    return (now.hour, now.minute) >= s and (now.hour, now.minute) <= e


def _new(key: str, text: str) -> str | None:
    if db.q1("SELECT 1 x FROM alerts_log WHERE key=?", (key,)):
        return None
    db.ex("INSERT INTO alerts_log(key, ts, text) VALUES (?,?,?)", (key, db.now(), text))
    return text


def _fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def check_revenue(now: datetime) -> list[str]:
    """Bugungi tushum shu vaqtgacha o'tgan 4 ta shu hafta kunidagi o'rtachadan keskin farq qilsa."""
    sh, sm = _hm(settings.work_start)
    if (now - now.replace(hour=sh, minute=sm)).total_seconds() < 2 * 3600 or now.weekday() == 6:
        return []
    t = now.strftime("%H:%M:%S")
    today = db.q1("SELECT COALESCE(SUM(total),0) r FROM sales WHERE posted=1 AND date>=? AND date<=?",
                  (now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d ") + t))["r"]
    past = []
    for w in range(1, 5):
        d = (now - timedelta(weeks=w)).strftime("%Y-%m-%d")
        past.append(db.q1("SELECT COALESCE(SUM(total),0) r FROM sales WHERE posted=1 AND date>=? AND date<=?",
                          (d, f"{d} {t}"))["r"])
    past = [p for p in past if p > 0]
    if len(past) < 2:
        return []
    avg = sum(past) / len(past)
    out = []
    drop = settings.alert_drop_pct / 100
    if today < avg * (1 - drop):
        a = _new(f"drop:{now:%Y-%m-%d}", f"📉 *Savdo past:* soat {now:%H:%M} gacha {_fmt(today)} so'm — odatdagidan "
                                          f"{(1 - today / avg) * 100:.0f}% kam (o'rtacha {_fmt(avg)} so'm).")
        a and out.append(a)
    elif today > avg * (1 + drop * 1.5):
        a = _new(f"surge:{now:%Y-%m-%d}", f"📈 *Savdo yuqori:* soat {now:%H:%M} gacha {_fmt(today)} so'm — odatdagidan "
                                           f"{(today / avg - 1) * 100:.0f}% ko'p. Ombor qoldiqlarini tekshiring.")
        a and out.append(a)
    return out


def check_documents(now: datetime) -> list[str]:
    out = []
    since = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    disc = settings.alert_discount_pct / 100
    rows = db.q("""SELECT s.doc_no, s.date, e.name manager, p.name product, i.price, p.sale_price, i.cost, i.qty
                   FROM sale_items i JOIN sales s ON s.id=i.sale_id JOIN products p ON p.code=i.product_code
                   LEFT JOIN employees e ON e.id=s.manager_id
                   WHERE s.date>=? AND (i.price < i.cost OR (p.sale_price>0 AND i.price < p.sale_price*?))""",
                (since, 1 - disc))
    for r in rows:
        if r["price"] < r["cost"]:
            a = _new(f"loss:{r['doc_no']}:{r['product']}", f"🔻 *Zarar bilan sotuv:* {r['doc_no']} ({r['manager'] or '—'}) — "
                                                          f"{r['product']}: narx {_fmt(r['price'])}, tannarx {_fmt(r['cost'])}.")
        else:
            pct = (1 - r["price"] / r["sale_price"]) * 100
            a = _new(f"disc:{r['doc_no']}:{r['product']}", f"🏷 *Katta chegirma {pct:.0f}%:* {r['doc_no']} ({r['manager'] or '—'}) — "
                                                          f"{r['product']}: {_fmt(r['price'])} (narx {_fmt(r['sale_price'])}).")
        a and out.append(a)
    # Ish vaqtidan tashqari o'tkazilgan hujjatlar
    sh, _ = _hm(settings.work_start)
    eh, _ = _hm(settings.work_end)
    night = db.q("""SELECT doc_no, date, total FROM sales WHERE date>=? AND
                    (CAST(substr(date,12,2) AS INTEGER) < ? OR CAST(substr(date,12,2) AS INTEGER) >= ?)""",
                 (since, max(0, sh - 1), min(24, eh + 2)))
    for r in night:
        a = _new(f"night:{r['doc_no']}", f"🌙 *Ish vaqtidan tashqari hujjat:* {r['doc_no']} — {r['date'][11:16]}, "
                                         f"{_fmt(r['total'])} so'm.")
        a and out.append(a)
    for r in db.q("SELECT code, name, stock FROM products WHERE stock<0"):
        a = _new(f"neg:{r['code']}:{now:%Y-%m-%d}", f"📦 *Manfiy qoldiq:* {r['name']} ({r['code']}): {r['stock']}")
        a and out.append(a)
    week = now.strftime("%G-W%V")
    for r in db.q("SELECT name, debt, credit_limit FROM clients WHERE credit_limit>0 AND debt>credit_limit"):
        a = _new(f"limit:{r['name']}:{week}", f"💳 *Kredit limitidan oshdi:* {r['name']} — qarz {_fmt(r['debt'])}, "
                                              f"limit {_fmt(r['credit_limit'])} so'm.")
        a and out.append(a)
    return out


def check_pc(now: datetime) -> list[str]:
    """Ofis kompyuteri ish vaqtida 15 daqiqadan ko'p uzilib qolsa (1C ma'lumoti yangilanmay qoladi)."""
    if settings.demo_mode or hub.online or not in_work_hours(now):
        return []
    last = hub.last_seen or db.kv_get("pc_last_seen")
    if not last:
        return []
    gone = (now - datetime.fromisoformat(last)).total_seconds() / 60
    if gone < 15:
        return []
    a = _new(f"pc:{now:%Y-%m-%d %H}", f"🖥 *Ofis kompyuteri uzilgan* ({gone:.0f} daqiqa). 1C va KSB ma'lumotlari "
                                       f"yangilanmayapti. Kompyuter yoqiqligini va MUDIR agentini tekshiring.")
    return [a] if a else []


def check_money() -> list[str]:
    """Ta'minotchi limiti va to'lov muddatlari, haridor limitdan oshishi."""
    from . import moliya
    out = []
    try:
        for key, text in moliya.check_alerts():
            a = _new(key, text)
            a and out.append(a)
        for c in db.q("SELECT id, name, debt, credit_limit FROM clients WHERE credit_limit>0 AND debt>credit_limit"):
            a = _new(f"clim:{c['id']}:{db.today()[:7]}", f"💳 *Haridor limitdan oshdi:* {c['name']} — qarzi {_fmt(c['debt'])} "
                                                         f"so'm, limit {_fmt(c['credit_limit'])} so'm. Yangi nasiya bermang.")
            a and out.append(a)
    except Exception as e:  # noqa
        __import__("logging").getLogger("aqlon.alerts").warning("pul tekshiruvi: %s", e)
    return out


async def run_checks(send: bool = True) -> list[str]:
    now = db.local_now()
    alerts = check_revenue(now) + check_documents(now) + check_pc(now) + check_money()
    if alerts and send:
        head = "🚨 *MUDIR ogohlantirishi*\n\n"
        for i in range(0, len(alerts), 12):   # juda ko'p bo'lsa bo'lib yuboradi
            await messenger.notify_boss(head + "\n\n".join(alerts[i:i + 12]))
    return alerts
