"""HAMROH — shaxsiy hayot uchun: ishlar ro'yxati, kirim-chiqim (xarajatlar), kun rejasi, ob-havo.

Barcha funksiyalar agent asboblari (agent/tools.py), REST API (api.py) va ertalabki brifing (scheduler.py) uchun umumiy.
"""
from datetime import datetime, timedelta

import httpx

from . import db

PRIORITIES = ("past", "oddiy", "muhim")
EXP_CATS = ("oziq-ovqat", "transport", "uy-joy", "kommunal", "aloqa", "sog'liq", "kiyim", "oila", "ta'lim",
            "ko'ngilochar", "sovg'a", "qarz", "jamg'arma", "ish haqi", "boshqa")


def _now() -> str:
    return db.local_now().strftime("%Y-%m-%d %H:%M")


def _norm_due(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip().replace("T", " ")
    for fmt, n in (("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(v[:n], fmt).strftime(fmt)
        except ValueError:
            continue
    raise ValueError("Sana formati: YYYY-MM-DD yoki YYYY-MM-DD HH:MM")


# ------------------------------------------------------------------ ishlar
def todo_add(title: str, due: str | None = None, priority: str = "oddiy", lst: str = "umumiy", note: str = "") -> dict:
    title = (title or "").strip()
    if not title:
        return {"ok": False, "error": "Ish nomi bo'sh"}
    try:
        due = _norm_due(due)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    priority = priority if priority in PRIORITIES else "oddiy"
    tid = db.ex("INSERT INTO todos(title, note, due, priority, list, created) VALUES (?,?,?,?,?,?)",
                (title[:300], (note or "")[:2000], due, priority, (lst or "umumiy").strip().lower()[:40], _now()))
    return {"ok": True, "id": tid, "ish": title, "muddat": due, "muhimlik": priority, "royxat": lst or "umumiy"}


def todo_list(holat: str = "ochiq", lst: str | None = None, limit: int = 100) -> dict:
    today = db.today()
    w, p = [], []
    if holat == "bajarilgan":
        w.append("done=1")
    elif holat == "bugun":
        w.append("done=0 AND due IS NOT NULL AND substr(due,1,10)<=?")
        p.append(today)
    elif holat == "muddati_otgan":
        w.append("done=0 AND due IS NOT NULL AND substr(due,1,10)<?")
        p.append(today)
    elif holat != "hammasi":
        w.append("done=0")
    if lst:
        w.append("list=?")
        p.append(lst.strip().lower())
    sql = ("SELECT id, title AS ish, note AS izoh, due AS muddat, priority AS muhimlik, list AS royxat, done AS bajarildi "
           "FROM todos" + (" WHERE " + " AND ".join(w) if w else "") +
           " ORDER BY done, CASE priority WHEN 'muhim' THEN 0 WHEN 'oddiy' THEN 1 ELSE 2 END, "
           "COALESCE(due,'9999'), id LIMIT ?")
    rows = db.q(sql, p + [int(limit)])
    for r in rows:
        r["muddati_otgan"] = bool(r["muddat"] and not r["bajarildi"] and r["muddat"][:10] < today)
    stats = db.q1("SELECT SUM(done=0) ochiq, SUM(done=1) bajarilgan, "
                  "SUM(done=0 AND due IS NOT NULL AND substr(due,1,10)<?) muddati_otgan FROM todos", (today,)) or {}
    return {"ishlar": rows, "jami": {k: int(v or 0) for k, v in stats.items()}}


def todo_update(tid: int, done: bool | None = None, title: str | None = None, due: str | None = None,
                priority: str | None = None, delete: bool = False) -> dict:
    row = db.q1("SELECT * FROM todos WHERE id=?", (int(tid),))
    if not row:
        return {"ok": False, "error": f"#{tid} raqamli ish topilmadi"}
    if delete:
        db.ex("DELETE FROM todos WHERE id=?", (int(tid),))
        return {"ok": True, "ochirildi": row["title"]}
    sets, p = [], []
    if done is not None:
        sets += ["done=?", "done_at=?"]
        p += [1 if done else 0, _now() if done else None]
    if title:
        sets.append("title=?")
        p.append(title.strip()[:300])
    if due is not None:
        try:
            sets.append("due=?")
            p.append(_norm_due(due) if due else None)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
    if priority in PRIORITIES:
        sets.append("priority=?")
        p.append(priority)
    if not sets:
        return {"ok": False, "error": "O'zgartiriladigan narsa berilmadi"}
    db.ex(f"UPDATE todos SET {', '.join(sets)} WHERE id=?", p + [int(tid)])
    return {"ok": True, "id": int(tid), "ish": title or row["title"], "bajarildi": bool(done) if done is not None else bool(row["done"])}


# ------------------------------------------------------------------ kirim-chiqim
def expense_add(amount: float, category: str = "boshqa", note: str = "", day: str | None = None,
                kind: str = "chiqim", currency: str = "UZS") -> dict:
    try:
        amount = abs(float(str(amount).replace(" ", "").replace(",", ".")))
    except ValueError:
        return {"ok": False, "error": "Summa son bo'lishi kerak"}
    if amount <= 0:
        return {"ok": False, "error": "Summa noldan katta bo'lsin"}
    day = (day or db.today()).strip()[:10]
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return {"ok": False, "error": "Sana formati: YYYY-MM-DD"}
    kind = "kirim" if kind == "kirim" else "chiqim"
    cat = (category or "boshqa").strip().lower()[:40]
    eid = db.ex("INSERT INTO expenses(day, amount, kind, category, note, currency, created) VALUES (?,?,?,?,?,?,?)",
                (day, amount, kind, cat, (note or "")[:300], (currency or "UZS").upper()[:3], _now()))
    return {"ok": True, "id": eid, "sana": day, "summa": amount, "tur": kind, "kategoriya": cat, "valyuta": currency.upper()}


def _range(period: str) -> tuple[str, str, str]:
    t = db.local_now().date()
    if period == "bugun":
        a = b = t
    elif period == "kecha":
        a = b = t - timedelta(days=1)
    elif period == "hafta":
        a, b = t - timedelta(days=t.weekday()), t
    elif period == "7kun":
        a, b = t - timedelta(days=6), t
    elif period == "otgan_oy":
        first = t.replace(day=1)
        b = first - timedelta(days=1)
        a = b.replace(day=1)
    elif period == "30kun":
        a, b = t - timedelta(days=29), t
    elif period == "yil":
        a, b = t.replace(month=1, day=1), t
    else:
        period = "oy"
        a, b = t.replace(day=1), t
    return a.isoformat(), b.isoformat(), period


def expense_report(period: str = "oy", category: str | None = None) -> dict:
    a, b, period = _range(period or "oy")
    w, p = "day BETWEEN ? AND ? AND currency='UZS'", [a, b]
    if category:
        w += " AND category=?"
        p.append(category.strip().lower())
    tot = db.q1(f"SELECT COALESCE(SUM(CASE WHEN kind='chiqim' THEN amount END),0) chiqim, "
                f"COALESCE(SUM(CASE WHEN kind='kirim' THEN amount END),0) kirim, COUNT(*) soni FROM expenses WHERE {w}", p)
    cats = db.q(f"SELECT category kategoriya, SUM(amount) summa, COUNT(*) soni FROM expenses WHERE {w} AND kind='chiqim' "
                f"GROUP BY category ORDER BY summa DESC", p)
    days = db.q(f"SELECT day sana, SUM(CASE WHEN kind='chiqim' THEN amount ELSE 0 END) chiqim, "
                f"SUM(CASE WHEN kind='kirim' THEN amount ELSE 0 END) kirim FROM expenses WHERE {w} GROUP BY day ORDER BY day", p)
    last = db.q(f"SELECT id, day sana, kind tur, amount summa, category kategoriya, note izoh FROM expenses WHERE {w} "
                f"ORDER BY day DESC, id DESC LIMIT 15", p)
    other = db.q("SELECT currency valyuta, kind tur, SUM(amount) summa FROM expenses WHERE day BETWEEN ? AND ? "
                 "AND currency<>'UZS' GROUP BY currency, kind", (a, b))
    n_days = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).days + 1
    ch = float(tot["chiqim"] or 0)
    for c in cats:
        c["ulush_foiz"] = round(c["summa"] * 100 / ch, 1) if ch else 0
    return {"davr": period, "dan": a, "gacha": b, "valyuta": "so'm",
            "jami": {"chiqim": ch, "kirim": float(tot["kirim"] or 0), "qoldiq": float(tot["kirim"] or 0) - ch,
                     "yozuvlar": tot["soni"], "kunlik_ortacha_chiqim": round(ch / n_days) if n_days else 0},
            "kategoriyalar": cats, "kunlik": days, "oxirgi_yozuvlar": last,
            **({"boshqa_valyutada": other} if other else {})}


def expense_delete(eid: int) -> dict:
    row = db.q1("SELECT * FROM expenses WHERE id=?", (int(eid),))
    if not row:
        return {"ok": False, "error": f"#{eid} yozuv topilmadi"}
    db.ex("DELETE FROM expenses WHERE id=?", (int(eid),))
    return {"ok": True, "ochirildi": {"sana": row["day"], "summa": row["amount"], "kategoriya": row["category"]}}


# ------------------------------------------------------------------ ob-havo (Open-Meteo, kalitsiz)
WMO = {0: "ochiq osmon", 1: "asosan ochiq", 2: "biroz bulutli", 3: "bulutli", 45: "tuman", 48: "qirov tumani",
       51: "mayda yomg'ir", 53: "mayda yomg'ir", 55: "kuchli mayda yomg'ir", 61: "yengil yomg'ir", 63: "yomg'ir",
       65: "kuchli yomg'ir", 71: "yengil qor", 73: "qor", 75: "kuchli qor", 77: "qor donalari", 80: "jala",
       81: "kuchli jala", 82: "juda kuchli jala", 85: "qor yog'ishi", 86: "kuchli qor yog'ishi", 95: "momaqaldiroq",
       96: "do'l bilan momaqaldiroq", 99: "kuchli do'l"}


async def weather(city: str = "") -> dict:
    city = (city or db.kv_get("hamroh:shahar") or "Toshkent").strip()
    try:
        async with httpx.AsyncClient(timeout=12) as c:
            g = (await c.get("https://geocoding-api.open-meteo.com/v1/search",
                             params={"name": city, "count": 1, "language": "uz"})).json()
            if not g.get("results"):
                return {"ok": False, "error": f"'{city}' shahri topilmadi"}
            loc = g["results"][0]
            w = (await c.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto", "forecast_days": 3,
                "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"})).json()
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Ob-havo xizmati javob bermadi: {type(e).__name__}"}
    cur, d = w.get("current", {}), w.get("daily", {})
    days = [{"sana": d["time"][i], "holat": WMO.get(d["weather_code"][i], "—"),
             "min": round(d["temperature_2m_min"][i]), "max": round(d["temperature_2m_max"][i]),
             "yogingarchilik_ehtimoli_foiz": d.get("precipitation_probability_max", [None] * 3)[i]}
            for i in range(len(d.get("time", [])))]
    return {"ok": True, "manba": "Open-Meteo", "shahar": loc.get("name", city),
            "hozir": {"harorat": round(cur.get("temperature_2m", 0)), "his_qilinadi": round(cur.get("apparent_temperature", 0)),
                      "holat": WMO.get(cur.get("weather_code"), "—"), "shamol_kmh": cur.get("wind_speed_10m"),
                      "namlik_foiz": cur.get("relative_humidity_2m")},
            "kunlar": days}


# ------------------------------------------------------------------ kun rejasi / bosh sahifa
def day_plan() -> dict:
    today = db.today()
    now = _now()
    todos = todo_list("bugun", limit=30)["ishlar"]
    rem = db.q("SELECT id, due AS vaqt, text AS matn FROM reminders WHERE done=0 AND substr(due,1,10)=? ORDER BY due",
               (today,))
    upcoming = db.q("SELECT id, due AS vaqt, text AS matn FROM reminders WHERE done=0 AND due>? ORDER BY due LIMIT 5", (now,))
    exp = expense_report("bugun")["jami"]
    month = expense_report("oy")["jami"]
    return {"sana": today, "bugungi_ishlar": todos, "bugungi_eslatmalar": rem, "keyingi_eslatmalar": upcoming,
            "bugungi_xarajat": exp["chiqim"], "oy_xarajati": month["chiqim"], "oy_kirimi": month["kirim"],
            "ochiq_ishlar_soni": todo_list("ochiq", limit=1)["jami"].get("ochiq", 0)}


def office_metrics() -> dict:
    """Ofis sahnasi: muddati o'tgan ochiq ishlar soni va bugun muddati kelgan ishlarning necha foizi bajarilgani."""
    today = db.today()
    overdue = db.q("SELECT COUNT(*) AS n FROM todos WHERE done=0 AND due IS NOT NULL AND substr(due,1,10)<?", (today,))[0]["n"]
    t = db.q("SELECT COUNT(*) AS n, COALESCE(SUM(done),0) AS d FROM todos WHERE substr(due,1,10)=?", (today,))[0]
    since = (db.local_now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M")
    try:
        alerts = db.q("SELECT COUNT(*) AS n FROM alerts_log WHERE ts>=?", (since,))[0]["n"]
    except Exception:  # noqa
        alerts = 0
    return {"muddati_otgan": overdue, "bugun_foiz": round(t["d"] * 100 / t["n"]) if t["n"] else None,
            "ogohlantirishlar_24s": alerts}


def dashboard() -> dict:
    from .pc_hub import hub
    plan = day_plan()
    socials = db.q("SELECT platform, metric, value, date FROM social_stats WHERE date>=? ORDER BY date",
                   ((db.local_now() - timedelta(days=30)).strftime("%Y-%m-%d"),))
    soc: dict = {}
    for r in socials:
        m = soc.setdefault(r["platform"], {}).setdefault(r["metric"], {"boshida": r["value"], "oxirgi": r["value"]})
        m["oxirgi"] = r["value"]
    for pl in soc.values():
        for m in pl.values():
            m["ozgarish"] = (m["oxirgi"] or 0) - (m["boshida"] or 0)
    return {**plan, "kunlik_xarajat_30": expense_report("30kun")["kunlik"],
            "oy_kategoriyalar": expense_report("oy")["kategoriyalar"][:6],
            "ijtimoiy": soc, "qurilmalar": [{"nomi": n, "turi": hub.kind(n)} for n in hub.online],
            "ogohlantirishlar": db.q("SELECT ts, text FROM alerts_log WHERE key NOT LIKE 'budget:%' ORDER BY ts DESC LIMIT 5")}
