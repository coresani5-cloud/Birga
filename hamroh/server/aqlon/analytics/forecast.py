"""Savdo prognozi va tovar buyurtma tavsiyasi.

Usul oddiy va tushunarli (boshliq tekshira olishi uchun):
  * Kunlik tushum = oxirgi 28 kunlik o'rtacha daraja × hafta kuni koeffitsienti (oxirgi 8 hafta).
  * Tovar talabi = oxirgi 14 kun (60%) va undan oldingi 42 kun (40%) o'rtacha sotuvi.
  * Buyurtma = talab × (yetkazib berish muddati + zaxira kunlar) − joriy qoldiq.
"""
import math
from datetime import timedelta

from .. import db

WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]


def _settings():
    s = db.kv_get("forecast_settings", {}) or {}
    return {"lead_days": int(s.get("lead_days", 14)), "safety_days": int(s.get("safety_days", 7))}


def set_settings(lead_days: int | None = None, safety_days: int | None = None) -> dict:
    s = _settings()
    if lead_days is not None:
        s["lead_days"] = int(lead_days)
    if safety_days is not None:
        s["safety_days"] = int(safety_days)
    db.kv_set("forecast_settings", s)
    return s


def _daily_revenue(days: int) -> dict[str, float]:
    start = (db.local_now() - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = db.q("""SELECT substr(date,1,10) d, SUM(total) r FROM sales WHERE posted=1 AND date>=? AND date<?
                   GROUP BY d""", (start, db.today()))
    return {r["d"]: r["r"] for r in rows}


def sales_forecast(days: int = 7) -> dict:
    hist = _daily_revenue(56)
    today = db.local_now().replace(hour=0, minute=0, second=0, microsecond=0)
    series = []
    for i in range(56, 0, -1):
        d = today - timedelta(days=i)
        series.append((d, hist.get(d.strftime("%Y-%m-%d"), 0.0)))
    if not any(v for _, v in series):
        return {"ok": False, "error": "Prognoz uchun kamida 2-3 haftalik savdo ma'lumoti kerak"}
    overall = sum(v for _, v in series) / len(series)
    wd_sum, wd_n = [0.0] * 7, [0] * 7
    for d, v in series:
        wd_sum[d.weekday()] += v
        wd_n[d.weekday()] += 1
    factor = [(wd_sum[i] / wd_n[i] / overall) if wd_n[i] and overall else 1 for i in range(7)]
    last28 = [v for _, v in series[-28:]]
    level = sum(last28) / 28
    # Trend: oxirgi 14 kun va oldingi 14 kun nisbati (yumshatilgan, ±15% bilan cheklangan)
    a, b = sum(last28[14:]), sum(last28[:14])
    trend = max(-0.15, min(0.15, (a - b) / b * 0.5)) if b else 0
    resid = [v - level * factor[d.weekday()] for d, v in series[-28:]]
    sd = math.sqrt(sum(x * x for x in resid) / len(resid))
    out, total = [], 0
    for i in range(days):
        d = today + timedelta(days=i)
        val = max(0, level * factor[d.weekday()] * (1 + trend))
        total += val
        out.append({"sana": d.strftime("%Y-%m-%d"), "kun": WEEKDAYS[d.weekday()], "tushum": round(val, -3),
                    "past": round(max(0, val - sd), -3), "yuqori": round(val + sd, -3)})
    best = max(range(7), key=lambda i: factor[i])
    worst = min((i for i in range(7) if wd_n[i] and factor[i] > 0.05), key=lambda i: factor[i], default=best)
    return {"ok": True, "kunlar": days, "jami_prognoz": round(total, -3),
            "kunlik_ortacha_daraja": round(level, -3), "trend_foiz": round(trend * 100, 1),
            "eng_kuchli_kun": WEEKDAYS[best], "eng_kuchsiz_ish_kuni": WEEKDAYS[worst],
            "prognoz": out, "usul": "28 kunlik daraja × hafta kuni koeffitsienti × trend; oraliq ±1 standart og'ish"}


def reorder_plan(limit: int = 30, category: str | None = None) -> dict:
    cfg = _settings()
    horizon = cfg["lead_days"] + cfg["safety_days"]
    d14 = (db.local_now() - timedelta(days=14)).strftime("%Y-%m-%d")
    d56 = (db.local_now() - timedelta(days=56)).strftime("%Y-%m-%d")
    sql = """SELECT p.code, p.name, p.category, p.stock, p.cost_price, p.unit,
             COALESCE(SUM(CASE WHEN s.date>=? THEN i.qty END),0) q14,
             COALESCE(SUM(CASE WHEN s.date<? THEN i.qty END),0) q42
             FROM products p JOIN sale_items i ON i.product_code=p.code
             JOIN sales s ON s.id=i.sale_id AND s.posted=1 AND s.date>=?"""
    params = [d14, d14, d56]
    if category:
        sql += " WHERE p.category LIKE ?"
        params.append(f"%{category}%")
    sql += " GROUP BY p.code"
    rows = []
    for r in db.q(sql, params):
        daily = 0.6 * r["q14"] / 14 + 0.4 * r["q42"] / 42
        if daily <= 0:
            continue
        need = daily * horizon - max(r["stock"], 0)
        days_left = max(r["stock"], 0) / daily
        if need <= 0 and days_left > horizon:
            continue
        qty = math.ceil(max(need, 0))
        rows.append({"kod": r["code"], "nomi": r["name"], "kategoriya": r["category"], "qoldiq": r["stock"],
                     "kunlik_sotuv": round(daily, 2), "necha_kunga_yetadi": round(days_left, 1),
                     "buyurtma_miqdori": qty, "birlik": r["unit"], "taxminiy_summa": round(qty * (r["cost_price"] or 0), -3),
                     "shoshilinch": days_left < cfg["lead_days"]})
    rows.sort(key=lambda x: (not x["shoshilinch"], x["necha_kunga_yetadi"], -x["kunlik_sotuv"]))
    rows = rows[:limit]
    return {"sozlama": {**cfg, "izoh": "lead_days — yetkazib berish muddati, safety_days — zaxira kunlar"},
            "jami_pozitsiya": len(rows), "jami_summa": sum(r["taxminiy_summa"] for r in rows),
            "shoshilinch_soni": sum(1 for r in rows if r["shoshilinch"]), "tovarlar": rows}


def sales_plan() -> dict:
    """Kunlik savdo rejasi: boshliq qo'ygan summa, bo'lmasa bugungi prognoz. Bajarilish foizi bilan."""
    from . import reports
    manual = db.kv_get("kunlik_reja")
    if manual and float(manual) > 0:
        plan, src = float(manual), "boshliq"
    else:
        fc = sales_forecast(1)
        plan, src = (fc["prognoz"][0]["tushum"] if fc.get("ok") else 0), "prognoz"
    fact = reports.sales_report("bugun")["jami"]["revenue"]
    return {"reja": round(plan, -3), "manba": src, "bugun": round(fact, -3),
            "bajarildi_foiz": round(fact / plan * 100, 1) if plan else None}


def set_sales_plan(summa: float) -> dict:
    db.kv_set("kunlik_reja", str(max(0.0, float(summa or 0))))
    return {"ok": True, **sales_plan()}
