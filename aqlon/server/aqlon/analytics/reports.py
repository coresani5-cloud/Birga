"""Hisobotlar, buxgalteriya tekshiruvi va xodimlar KPI.

Hamma funksiyalar oddiy dict qaytaradi — agent ularni o'zbek tilida tushuntiradi,
ilova esa grafik qilib chizadi.
"""
from datetime import datetime, timedelta

from .. import db

PERIOD_NAMES = {
    "bugun": "Bugun", "kecha": "Kecha", "hafta": "Shu hafta", "otgan_hafta": "O'tgan hafta",
    "oy": "Shu oy", "otgan_oy": "O'tgan oy", "yil": "Shu yil", "30kun": "Oxirgi 30 kun", "7kun": "Oxirgi 7 kun",
}


def period_range(period: str = "bugun", date_from: str | None = None, date_to: str | None = None):
    """Davr nomidan [boshlanish, tugash) sanalarini qaytaradi."""
    if date_from:
        start = datetime.fromisoformat(date_from)
        end = datetime.fromisoformat(date_to) + timedelta(days=1) if date_to else start + timedelta(days=1)
        return start, end, f"{date_from} — {date_to or date_from}"
    t = db.local_now().replace(hour=0, minute=0, second=0, microsecond=0)
    p = (period or "bugun").lower()
    if p == "kecha":
        s, e = t - timedelta(days=1), t
    elif p == "hafta":
        s, e = t - timedelta(days=t.weekday()), t + timedelta(days=1)
    elif p == "otgan_hafta":
        s = t - timedelta(days=t.weekday() + 7)
        e = s + timedelta(days=7)
    elif p == "oy":
        s, e = t.replace(day=1), t + timedelta(days=1)
    elif p == "otgan_oy":
        e = t.replace(day=1)
        s = (e - timedelta(days=1)).replace(day=1)
    elif p == "yil":
        s, e = t.replace(month=1, day=1), t + timedelta(days=1)
    elif p == "7kun":
        s, e = t - timedelta(days=6), t + timedelta(days=1)
    elif p == "30kun":
        s, e = t - timedelta(days=29), t + timedelta(days=1)
    else:
        s, e = t, t + timedelta(days=1)
    return s, e, PERIOD_NAMES.get(p, p)


def _f(d: datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


def _totals(s, e) -> dict:
    r = db.q1("""SELECT COUNT(*) docs, COALESCE(SUM(total),0) revenue, COALESCE(SUM(cost_total),0) cost,
                 COALESCE(SUM(paid),0) paid FROM sales WHERE posted=1 AND date>=? AND date<?""", (_f(s), _f(e)))
    r["profit"] = r["revenue"] - r["cost"]
    r["margin_pct"] = round(r["profit"] / r["revenue"] * 100, 1) if r["revenue"] else 0
    r["avg_check"] = round(r["revenue"] / r["docs"]) if r["docs"] else 0
    r["unpaid"] = r["revenue"] - r["paid"]
    return r


def _pct(a, b):
    return round((a - b) / b * 100, 1) if b else None


def sales_report(period="bugun", date_from=None, date_to=None, top=5) -> dict:
    s, e, label = period_range(period, date_from, date_to)
    cur = _totals(s, e)
    span = e - s
    prev = _totals(s - span, s)
    rng = (_f(s), _f(e))
    top_products = db.q("""SELECT p.name, p.category, SUM(i.qty) qty, SUM(i.qty*i.price) revenue,
                           SUM(i.qty*(i.price-i.cost)) profit
                           FROM sale_items i JOIN sales s ON s.id=i.sale_id LEFT JOIN products p ON p.code=i.product_code
                           WHERE s.posted=1 AND s.date>=? AND s.date<? GROUP BY i.product_code
                           ORDER BY revenue DESC LIMIT ?""", (*rng, top))
    by_cat = db.q("""SELECT p.category, SUM(i.qty*i.price) revenue, SUM(i.qty*(i.price-i.cost)) profit
                     FROM sale_items i JOIN sales s ON s.id=i.sale_id LEFT JOIN products p ON p.code=i.product_code
                     WHERE s.posted=1 AND s.date>=? AND s.date<? GROUP BY p.category ORDER BY revenue DESC""", rng)
    top_clients = db.q("""SELECT c.name, c.region, COUNT(*) docs, SUM(s.total) revenue, SUM(s.total-s.paid) unpaid
                          FROM sales s JOIN clients c ON c.id=s.client_id WHERE s.posted=1 AND s.date>=? AND s.date<?
                          GROUP BY c.id ORDER BY revenue DESC LIMIT ?""", (*rng, top))
    by_manager = db.q("""SELECT e.name, COUNT(*) docs, SUM(s.total) revenue, SUM(s.total-s.cost_total) profit
                         FROM sales s JOIN employees e ON e.id=s.manager_id WHERE s.posted=1 AND s.date>=? AND s.date<?
                         GROUP BY e.id ORDER BY revenue DESC""", rng)
    by_source = db.q("""SELECT source, COUNT(*) docs, SUM(total) revenue FROM sales
                        WHERE posted=1 AND date>=? AND date<? GROUP BY source""", rng)
    daily = db.q("""SELECT substr(date,1,10) day, SUM(total) revenue, SUM(total-cost_total) profit, COUNT(*) docs
                    FROM sales WHERE posted=1 AND date>=? AND date<? GROUP BY day ORDER BY day""", rng)
    return {
        "davr": label, "dan": s.strftime("%Y-%m-%d"), "gacha": (e - timedelta(days=1)).strftime("%Y-%m-%d"),
        "jami": cur, "oldingi_davr": prev,
        "osish_foiz": {"tushum": _pct(cur["revenue"], prev["revenue"]), "foyda": _pct(cur["profit"], prev["profit"])},
        "top_mahsulotlar": top_products, "kategoriyalar": by_cat, "top_mijozlar": top_clients,
        "menejerlar": by_manager, "manbalar": by_source, "kunlik": daily, "valyuta": "so'm",
    }


def stock_report(limit=15) -> dict:
    low = db.q("""SELECT code, name, category, stock, min_stock FROM products
                  WHERE stock>0 AND stock<min_stock ORDER BY stock*1.0/min_stock LIMIT ?""", (limit,))
    out = db.q("""SELECT p.code, p.name, p.category, COALESCE(SUM(i.qty),0) sold_30d FROM products p
                  JOIN sale_items i ON i.product_code=p.code JOIN sales s ON s.id=i.sale_id
                  WHERE p.stock=0 AND s.date>=date('now','-30 day') GROUP BY p.code ORDER BY sold_30d DESC LIMIT ?""",
               (limit,))
    dead = db.q("""SELECT code, name, category, stock, stock*cost_price frozen FROM products p
                   WHERE stock>0 AND NOT EXISTS (SELECT 1 FROM sale_items i JOIN sales s ON s.id=i.sale_id
                   WHERE i.product_code=p.code AND s.date>=date('now','-60 day'))
                   ORDER BY frozen DESC LIMIT ?""", (limit,))
    summ = db.q1("""SELECT COUNT(*) products, SUM(stock*cost_price) stock_value,
                    SUM(CASE WHEN stock<=0 THEN 1 ELSE 0 END) zero, SUM(CASE WHEN stock<0 THEN 1 ELSE 0 END) negative
                    FROM products""")
    return {"umumiy": summ, "kam_qolgan": low, "tugagan_lekin_talab_bor": out, "harakatsiz_60kun": dead}


def debt_report(limit=15) -> dict:
    top = db.q("""SELECT name, region, phone, debt, credit_limit, last_payment_date FROM clients
                  WHERE debt>0 ORDER BY debt DESC LIMIT ?""", (limit,))
    overdue = db.q("""SELECT name, region, phone, debt, last_payment_date FROM clients WHERE debt>0
                      AND (last_payment_date IS NULL OR last_payment_date < date('now','-30 day'))
                      ORDER BY debt DESC LIMIT ?""", (limit,))
    over_limit = db.q("""SELECT name, debt, credit_limit FROM clients WHERE credit_limit>0 AND debt>credit_limit
                         ORDER BY debt-credit_limit DESC LIMIT ?""", (limit,))
    total = db.q1("SELECT COALESCE(SUM(debt),0) total, COUNT(*) n FROM clients WHERE debt>0")
    return {"jami_debitorlik": total, "eng_katta_qarzdorlar": top, "30_kundan_tolanmagan": overdue,
            "limitdan_oshgan": over_limit}


def accounting_audit(period="30kun", date_from=None, date_to=None) -> dict:
    """Buxgalteriyadagi ehtimoliy xatolarni topadi."""
    s, e, label = period_range(period, date_from, date_to)
    rng = (_f(s), _f(e))
    issues = []

    def add(level, kind, text, rows):
        if rows:
            issues.append({"daraja": level, "tur": kind, "izoh": text, "soni": len(rows), "misollar": rows[:10]})

    add("yuqori", "zarar_bilan_sotuv", "Tannarxdan arzon sotilgan pozitsiyalar",
        db.q("""SELECT s.doc_no, s.date, p.name, i.qty, i.price, i.cost FROM sale_items i JOIN sales s ON s.id=i.sale_id
                LEFT JOIN products p ON p.code=i.product_code WHERE i.price<i.cost AND s.date>=? AND s.date<?""", rng))
    add("yuqori", "manfiy_qoldiq", "Ombor qoldig'i manfiy (kirim kiritilmagan yoki ortiqcha chiqim)",
        db.q("SELECT code, name, stock FROM products WHERE stock<0"))
    add("yuqori", "takror_hujjat", "Bir xil raqamli hujjat 1C va KSB da ikki marta kiritilgan",
        db.q("""SELECT doc_no, COUNT(*) n, GROUP_CONCAT(source) manbalar, SUM(total) jami FROM sales
                WHERE date>=? AND date<? GROUP BY doc_no HAVING n>1""", rng))
    add("orta", "otkazilmagan", "O'tkazilmagan (проведен emas) savdo hujjatlari",
        db.q("SELECT doc_no, date, total, source FROM sales WHERE posted=0 AND date>=? AND date<?", rng))
    add("orta", "tolov_ortiqcha", "To'lov summasi hujjat summasidan katta",
        db.q("SELECT doc_no, date, total, paid FROM sales WHERE paid>total+1 AND date>=? AND date<?", rng))
    add("orta", "nol_summa", "Summasi 0 bo'lgan savdo hujjatlari",
        db.q("SELECT doc_no, date, source FROM sales WHERE total<=0 AND date>=? AND date<?", rng))
    add("past", "narxsiz_mahsulot", "Sotuv narxi yoki tannarxi kiritilmagan mahsulotlar",
        db.q("SELECT code, name, cost_price, sale_price FROM products WHERE cost_price<=0 OR sale_price<=0 LIMIT 50"))
    add("past", "limitdan_oshgan_qarz", "Kredit limitidan oshib ketgan mijozlar",
        db.q("SELECT name, debt, credit_limit FROM clients WHERE credit_limit>0 AND debt>credit_limit"))
    order = {"yuqori": 0, "orta": 1, "past": 2}
    issues.sort(key=lambda x: order[x["daraja"]])
    return {"davr": label, "topilgan_muammolar": len(issues), "muammolar": issues}


def attendance_report(period="bugun", date_from=None, date_to=None, employee_id=None) -> dict:
    s, e, label = period_range(period, date_from, date_to)
    rng = [s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d")]
    extra = ""
    if employee_id:
        extra = " AND a.employee_id=?"
        rng.append(employee_id)
    rows = db.q(f"""SELECT e.id, e.name, e.role, COUNT(a.date) days,
                    SUM(CASE WHEN a.status='kechikdi' THEN 1 ELSE 0 END) late_days,
                    COALESCE(SUM(a.late_minutes),0) late_minutes,
                    SUM(CASE WHEN a.status='kelmadi' THEN 1 ELSE 0 END) absent
                    FROM employees e LEFT JOIN attendance a ON a.employee_id=e.id AND a.date>=? AND a.date<? {extra}
                    WHERE e.active=1 GROUP BY e.id ORDER BY late_minutes DESC""", rng)
    today_rows = db.q("""SELECT e.name, e.role, a.check_in, a.check_out, a.late_minutes, a.status FROM employees e
                         LEFT JOIN attendance a ON a.employee_id=e.id AND a.date=? WHERE e.active=1""", (db.today(),))
    return {"davr": label, "xodimlar": rows, "bugun": today_rows,
            "bugun_kelmaganlar": [r["name"] for r in today_rows if not r["check_in"]]}


def employee_kpi(period="30kun", employee_id=None) -> dict:
    """Har bir xodim uchun 0-100 ball: vazifalar (50%), davomat (30%), buyruqlarga rioya (20%)."""
    s, e, label = period_range(period)
    emps = db.q("SELECT id, name, role, hodim_id FROM employees WHERE active=1" + (" AND id=?" if employee_id else ""),
                (employee_id,) if employee_id else ())
    att = {r["id"]: r for r in attendance_report(period)["xodimlar"]}
    n_dir = db.q1("SELECT COUNT(*) n FROM directives WHERE active=1 AND requires_ack=1")["n"]
    result = []
    for emp in emps:
        t = db.q1("""SELECT COUNT(*) total,
                     SUM(CASE WHEN status='bajarildi' THEN 1 ELSE 0 END) done,
                     SUM(CASE WHEN status='bajarildi' AND (deadline IS NULL OR done_at<=deadline) THEN 1 ELSE 0 END) on_time,
                     SUM(CASE WHEN status='kechikdi' OR (status NOT IN ('bajarildi','rad') AND deadline<?) THEN 1 ELSE 0 END) overdue,
                     SUM(CASE WHEN status IN ('yangi','qabul','jarayonda') THEN 1 ELSE 0 END) open
                     FROM tasks WHERE assignee_id=? AND created_at>=?""", (db.now(), emp["id"], _f(s)))
        a = att.get(emp["id"], {})
        manba = "mudir"
        if emp.get("hodim_id"):
            from ..integrations import hodim as _h
            hm = _h.month_stats(dict(emp))
            if hm:                                        # HODIM ilovasidagi aynan shu oylik raqamlar
                a, manba = hm, "hodim_oy"
        acks = db.q1("SELECT COUNT(*) n FROM directive_acks WHERE employee_id=?", (emp["id"],))["n"]
        judged = (t["done"] or 0) + (t["overdue"] or 0)  # ochiq vazifalar hali baholanmaydi
        task_score = 100 if not judged else max(0, (t["on_time"] or 0) / judged * 100 - (t["overdue"] or 0) * 5)
        days = a.get("days") or 0
        att_score = 100 if not days else max(0, 100 - (a.get("late_days") or 0) / days * 60 - (a.get("absent") or 0) * 8)
        ack_score = 100 if not n_dir else acks / n_dir * 100
        score = round(task_score * .5 + att_score * .3 + ack_score * .2)
        result.append({"id": emp["id"], "ism": emp["name"], "lavozim": emp["role"], "ball": score,
                       "vazifalar": t, "davomat": {**{k: a.get(k) for k in ("days", "late_days", "late_minutes", "absent")}, "manba": manba},
                       "buyruqlar_tanishgan": f"{acks}/{n_dir}"})
    result.sort(key=lambda r: -r["ball"])
    return {"davr": label, "formula": "vazifalar 50% + davomat 30% + buyruqlarga rioya 20%", "xodimlar": result}


def social_report(days=30) -> dict:
    out = {}
    for pl in ("instagram", "telegram"):
        rows = db.q("""SELECT metric, date, value FROM social_stats WHERE platform=? AND date>=date('now', ?)
                       ORDER BY date""", (pl, f"-{days} day"))
        series = {}
        for r in rows:
            series.setdefault(r["metric"], []).append({"date": r["date"], "value": r["value"]})
        summ = {}
        for m, pts in series.items():
            if pts:
                summ[m] = {"oxirgi": pts[-1]["value"], "boshida": pts[0]["value"],
                           "ozgarish": pts[-1]["value"] - pts[0]["value"],
                           "ortacha": round(sum(p["value"] for p in pts) / len(pts))}
        out[pl] = {"xulosa": summ, "seriya": series}
    return out


def dashboard() -> dict:
    today = sales_report("bugun")
    month = sales_report("oy", top=5)
    tasks = db.q1("""SELECT COUNT(*) total, SUM(CASE WHEN status='bajarildi' THEN 1 ELSE 0 END) done,
                     SUM(CASE WHEN status IN ('yangi','qabul','jarayonda') THEN 1 ELSE 0 END) open,
                     SUM(CASE WHEN status='kechikdi' OR (status NOT IN ('bajarildi','rad') AND deadline<?) THEN 1 ELSE 0 END) overdue
                     FROM tasks""", (db.now(),))
    att = attendance_report("bugun")
    audit = accounting_audit("30kun")
    stock = stock_report(5)
    debts = debt_report(5)
    kpi = employee_kpi("30kun")
    social = social_report(30)
    return {
        "bugun": today["jami"], "bugun_osish": today["osish_foiz"],
        "oy": month["jami"], "oy_kunlik": month["kunlik"], "oy_kategoriyalar": month["kategoriyalar"][:6],
        "top_mahsulotlar": month["top_mahsulotlar"], "menejerlar": month["menejerlar"],
        "vazifalar": tasks, "davomat_bugun": att["bugun"], "kelmaganlar": att["bugun_kelmaganlar"],
        "muammolar": [{"daraja": i["daraja"], "izoh": i["izoh"], "soni": i["soni"]} for i in audit["muammolar"]],
        "ombor": stock["umumiy"], "kam_qolgan": stock["kam_qolgan"], "qarz": debts["jami_debitorlik"],
        "kpi": [{"ism": k["ism"], "ball": k["ball"], "lavozim": k["lavozim"]} for k in kpi["xodimlar"]],
        "ijtimoiy": {pl: v["xulosa"] for pl, v in social.items()},
        "oxirgi_sinx": db.kv_get("last_sync"),
    }
