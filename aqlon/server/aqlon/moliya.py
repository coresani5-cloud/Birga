"""Pul nazorati: ta'minotchilar (mol yetkazib beruvchilar) limiti va muddatlari, xarajatlar, foyda, pul oqimi prognozi,
tejash takliflari. Ma'lumot: savdo/to'lov — 1C/KSB dan; ta'minotchi xaridi/to'lovi va xarajatlar — boshliq ilovada,
botda yoki agentga aytib kiritadi (masalan "Artel'dan 40 mln ga mol oldik, 15 kun muddat").
"""
from datetime import datetime, timedelta

from . import biznes, db
from .analytics.reports import _f, _pct, period_range

XARAJAT_TURLARI = ["ijara", "maosh", "kommunal", "transport", "yoqilgi", "soliq", "reklama", "aloqa", "oziq-ovqat",
                   "ta'mirlash", "bank", "boshqa"]


def _fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def _sup(name_or_id) -> dict | None:
    if name_or_id is None or name_or_id == "":
        return None
    if str(name_or_id).isdigit():
        r = db.q1("SELECT * FROM suppliers WHERE id=?", (int(name_or_id),))
        if r:
            return r
    s = str(name_or_id).strip()
    return (db.q1("SELECT * FROM suppliers WHERE lower(name)=lower(?)", (s,)) or
            db.q1("SELECT * FROM suppliers WHERE lower(name) LIKE lower(?) ORDER BY length(name) LIMIT 1", (f"%{s}%",)))


def supplier_save(name: str, phone: str | None = None, limit: float | None = None, terms_days: int | None = None,
                  note: str | None = None, active: bool | None = None) -> dict:
    if not (name or "").strip():
        return {"ok": False, "error": "Ta'minotchi nomi kerak"}
    s = db.q1("SELECT * FROM suppliers WHERE lower(name)=lower(?)", (name.strip(),)) or (
        db.q1("SELECT * FROM suppliers WHERE id=?", (int(name),)) if str(name).isdigit() else None)
    if not s:
        sid = db.ex("INSERT INTO suppliers(name, phone, credit_limit, terms_days, note) VALUES (?,?,?,?,?)",
                    (name.strip(), phone, float(limit or 0), int(terms_days or 0), note))
    else:
        sid = s["id"]
        db.ex("""UPDATE suppliers SET phone=COALESCE(?,phone), credit_limit=COALESCE(?,credit_limit),
                 terms_days=COALESCE(?,terms_days), note=COALESCE(?,note), active=COALESCE(?,active) WHERE id=?""",
              (phone, None if limit is None else float(limit), None if terms_days is None else int(terms_days), note,
               None if active is None else int(bool(active)), sid))
    db.audit("boshliq", "taminotchi", {"id": sid, "nomi": name, "limit": limit, "muddat": terms_days})
    return {"ok": True, "taminotchi": supplier_status(sid)}


def supplier_txn(name: str, kind: str, amount: float, date: str | None = None, note: str | None = None,
                 due_date: str | None = None, source: str = "boshliq") -> dict:
    kind = {"xarid": "xarid", "mol": "xarid", "olish": "xarid", "tolov": "tolov", "to'lov": "tolov",
            "pul": "tolov"}.get((kind or "").lower(), "")
    if not kind:
        return {"ok": False, "error": "tur: xarid (mol oldik) yoki tolov (pul berdik)"}
    if not amount or float(amount) <= 0:
        return {"ok": False, "error": "Summa musbat bo'lishi kerak"}
    s = _sup(name)
    if not s:
        supplier_save(name)
        s = _sup(name)
    date = (date or db.today())[:10]
    if kind == "xarid" and not due_date and s["terms_days"]:
        due_date = (datetime.fromisoformat(date) + timedelta(days=int(s["terms_days"]))).strftime("%Y-%m-%d")
    before = supplier_status(s["id"])
    tid = db.ex("INSERT INTO supplier_txn(supplier_id, date, kind, amount, due_date, note, source) VALUES (?,?,?,?,?,?,?)",
                (s["id"], date, kind, float(amount), due_date, note, source))
    db.audit(source, f"taminotchi_{kind}", {"id": tid, "taminotchi": s["name"], "summa": amount})
    after = supplier_status(s["id"])
    out = {"ok": True, "id": tid, "taminotchi": after}
    if kind == "xarid" and after["limit"] and after["qarz"] > after["limit"]:
        out["ogohlantirish"] = (f"DIQQAT: {s['name']} oldidagi qarz {_fmt(after['qarz'])} so'm — limitdan "
                                f"{_fmt(after['qarz'] - after['limit'])} so'm oshdi (limit {_fmt(after['limit'])}).")
    elif kind == "xarid" and after["limit"] and before["qarz"] < after["limit"] * biznes.get()["limit_foiz"] / 100 <= after["qarz"]:
        out["ogohlantirish"] = f"{s['name']}: limitning {after['limit_foiz']}% i ishlatildi."
    return out


def _open_purchases(sid: int) -> tuple[list[dict], float]:
    """FIFO: to'lovlar eng eski xaridlarni yopadi; ochiq qolgan xaridlar (qoldiq summa bilan) va jami qarz."""
    buys = db.q("SELECT id, date, amount, due_date FROM supplier_txn WHERE supplier_id=? AND kind='xarid' ORDER BY date, id", (sid,))
    paid = db.q1("SELECT COALESCE(SUM(amount),0) s FROM supplier_txn WHERE supplier_id=? AND kind='tolov'", (sid,))["s"]
    out = []
    for b in buys:
        rest = b["amount"] - paid
        paid = max(0.0, paid - b["amount"])
        if rest > 0.5:
            out.append({**b, "qoldiq": round(rest)})
    debt = sum(b["qoldiq"] for b in out) - paid      # ortiqcha to'lov bo'lsa manfiy (avans)
    return out, round(debt)


def supplier_status(sid: int) -> dict:
    s = db.q1("SELECT * FROM suppliers WHERE id=?", (sid,))
    opens, debt = _open_purchases(sid)
    today = db.today()
    overdue = sum(b["qoldiq"] for b in opens if b["due_date"] and b["due_date"] < today)
    nxt = next((b for b in opens if b["due_date"] and b["due_date"] >= today), None)
    last_pay = db.q1("SELECT date, amount FROM supplier_txn WHERE supplier_id=? AND kind='tolov' ORDER BY date DESC, id DESC LIMIT 1", (sid,))
    lim = s["credit_limit"] or 0
    return {"id": s["id"], "nomi": s["name"], "telefon": s["phone"], "limit": lim, "muddat_kun": s["terms_days"],
            "qarz": debt, "limit_foiz": round(debt / lim * 100) if lim else None,
            "limitgacha_qoldi": round(lim - debt) if lim else None,
            "muddati_otgan": round(overdue),
            "keyingi_tolov": {"sana": nxt["due_date"], "summa": nxt["qoldiq"]} if nxt else None,
            "oxirgi_tolov": last_pay, "izoh": s["note"], "faol": bool(s["active"])}


def suppliers(only_debt: bool = False) -> dict:
    rows = [supplier_status(r["id"]) for r in db.q("SELECT id FROM suppliers WHERE active=1 ORDER BY name")]
    if only_debt:
        rows = [r for r in rows if r["qarz"] > 0]
    rows.sort(key=lambda r: (-(r["muddati_otgan"] or 0), -(r["limit_foiz"] or 0), -r["qarz"]))
    tot = sum(max(0, r["qarz"]) for r in rows)
    return {"taminotchilar": rows, "jami_qarzimiz": tot,
            "muddati_otgan_jami": sum(r["muddati_otgan"] for r in rows),
            "limitdan_oshgan": [r["nomi"] for r in rows if r["limit"] and r["qarz"] > r["limit"]],
            "limitga_yaqin": [r["nomi"] for r in rows if r["limit_foiz"] and biznes.get()["limit_foiz"] <= r["limit_foiz"] <= 100]}


def supplier_history(name: str, limit: int = 30) -> dict:
    s = _sup(name)
    if not s:
        return {"ok": False, "error": f"'{name}' ta'minotchi topilmadi"}
    rows = db.q("SELECT id, date, kind, amount, due_date, note FROM supplier_txn WHERE supplier_id=? ORDER BY date DESC, id DESC LIMIT ?",
                (s["id"], limit))
    return {"ok": True, "taminotchi": supplier_status(s["id"]), "amallar": rows}


def txn_delete(tid: int) -> dict:
    r = db.q1("SELECT * FROM supplier_txn WHERE id=?", (tid,))
    if not r:
        return {"ok": False, "error": "Yozuv topilmadi"}
    db.ex("DELETE FROM supplier_txn WHERE id=?", (tid,))
    db.audit("boshliq", "taminotchi_amal_ochirildi", r)
    return {"ok": True}


# ------------------------------------------------------------------ xarajatlar
def expense_add(category: str, amount: float, date: str | None = None, note: str | None = None,
                source: str = "boshliq") -> dict:
    if not amount or float(amount) <= 0:
        return {"ok": False, "error": "Summa musbat bo'lishi kerak"}
    cat = (category or "boshqa").strip().lower()
    eid = db.ex("INSERT INTO expenses(date, category, amount, note, source) VALUES (?,?,?,?,?)",
                ((date or db.today())[:10], cat, float(amount), note, source))
    db.audit(source, "xarajat", {"id": eid, "tur": cat, "summa": amount, "izoh": note})
    return {"ok": True, "id": eid, "oy_boshidan_shu_tur": db.q1(
        "SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE category=? AND date>=?", (cat, db.today()[:8] + "01"))["s"]}


def expense_delete(eid: int) -> dict:
    r = db.q1("SELECT * FROM expenses WHERE id=?", (eid,))
    if not r:
        return {"ok": False, "error": "Xarajat topilmadi"}
    db.ex("DELETE FROM expenses WHERE id=?", (eid,))
    db.audit("boshliq", "xarajat_ochirildi", r)
    return {"ok": True}


def expenses(period: str = "oy", date_from=None, date_to=None, limit: int = 50) -> dict:
    s, e, label = period_range(period, date_from, date_to)
    rng = (s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
    rows = db.q("SELECT id, date, category, amount, note FROM expenses WHERE date>=? AND date<? ORDER BY date DESC, id DESC LIMIT ?",
                (*rng, limit))
    by_cat = db.q("SELECT category, SUM(amount) jami, COUNT(*) soni FROM expenses WHERE date>=? AND date<? GROUP BY category ORDER BY jami DESC", rng)
    return {"davr": label, "jami": sum(c["jami"] for c in by_cat), "turlar": by_cat, "royxat": rows}


# ------------------------------------------------------------------ moliyaviy hisobot
def _block(s: datetime, e: datetime) -> dict:
    rng, drng = (_f(s), _f(e)), (s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
    sal = db.q1("""SELECT COALESCE(SUM(total),0) tushum, COALESCE(SUM(cost_total),0) tannarx, COALESCE(SUM(paid),0) naqd,
                   COALESCE(SUM(discount),0) chegirma, COUNT(*) hujjat FROM sales WHERE posted=1 AND date>=? AND date<?""", rng)
    pay = db.q1("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE date>=? AND date<?", rng)["s"]
    exp = db.q1("SELECT COALESCE(SUM(amount),0) s FROM expenses WHERE date>=? AND date<?", drng)["s"]
    sup = db.q1("""SELECT COALESCE(SUM(CASE WHEN kind='xarid' THEN amount END),0) xarid,
                   COALESCE(SUM(CASE WHEN kind='tolov' THEN amount END),0) tolov FROM supplier_txn WHERE date>=? AND date<?""", drng)
    gross = sal["tushum"] - sal["tannarx"]
    return {"tushum": sal["tushum"], "tannarx": sal["tannarx"], "yalpi_foyda": gross,
            "xarajatlar": exp, "sof_foyda": gross - exp,
            "sof_marja_foiz": round((gross - exp) / sal["tushum"] * 100, 1) if sal["tushum"] else 0,
            "kassaga_tushgan": sal["naqd"] + pay, "nasiyaga_ketgan": sal["tushum"] - sal["naqd"],
            "chegirmalar": sal["chegirma"], "hujjatlar": sal["hujjat"],
            "taminotchidan_xarid": sup["xarid"], "taminotchiga_tolov": sup["tolov"],
            "pul_oqimi": sal["naqd"] + pay - exp - sup["tolov"]}


def report(period: str = "oy", date_from=None, date_to=None) -> dict:
    s, e, label = period_range(period, date_from, date_to)
    cur, prev = _block(s, e), _block(s - (e - s), s)
    drng = (s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
    by_cat = db.q("SELECT category, SUM(amount) jami FROM expenses WHERE date>=? AND date<? GROUP BY category ORDER BY jami DESC", drng)
    debt = db.q1("SELECT COALESCE(SUM(debt),0) s FROM clients WHERE debt>0")["s"]
    sup = suppliers()
    return {"davr": label, "dan": drng[0], "gacha": (e - timedelta(days=1)).strftime("%Y-%m-%d"),
            "joriy": cur, "oldingi_davr": prev,
            "ozgarish_foiz": {k: _pct(cur[k], prev[k]) for k in ("tushum", "yalpi_foyda", "xarajatlar", "sof_foyda")},
            "xarajat_turlari": by_cat, "haridorlar_qarzi": debt, "taminotchilarga_qarzimiz": sup["jami_qarzimiz"],
            "taminotchi_muddati_otgan": sup["muddati_otgan_jami"], "valyuta": "so'm",
            "eslatma": None if cur["xarajatlar"] or by_cat else
            "Bu davrda xarajat kiritilmagan — sof foyda faqat yalpi foyda. Xarajatlarni «xarajat qo'sh» bilan kiriting."}


def forecast(days: int = 30) -> dict:
    """Pul oqimi prognozi: oxirgi 60 kun o'rtachasi + ma'lum to'lov muddatlari (taxmin)."""
    days = max(7, min(int(days or 30), 120))
    t = db.local_now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    s = t - timedelta(days=60)
    b = _block(s, t)
    k = days / 60
    sup_due, upcoming = 0.0, []
    end = (t + timedelta(days=days)).strftime("%Y-%m-%d")
    for r in db.q("SELECT id FROM suppliers WHERE active=1"):
        opens, _ = _open_purchases(r["id"])
        name = db.q1("SELECT name FROM suppliers WHERE id=?", (r["id"],))["name"]
        for o in opens:
            if not o["due_date"] or o["due_date"] <= end:
                sup_due += o["qoldiq"]
                upcoming.append({"taminotchi": name, "sana": o["due_date"] or "muddatsiz", "summa": o["qoldiq"]})
    inflow = b["kassaga_tushgan"] * k
    out_exp = b["xarajatlar"] * k
    upcoming.sort(key=lambda x: x["sana"])
    return {"kun": days, "asos": "oxirgi 60 kun o'rtachasi (taxmin)",
            "kutilayotgan_tushum": round(inflow), "kutilayotgan_xarajat": round(out_exp),
            "taminotchilarga_tolov_kerak": round(sup_due), "taminotchi_muddatlari": upcoming[:20],
            "kutilayotgan_tushum_tannarx_bilan_foyda": round(b["yalpi_foyda"] * k),
            "taxminiy_sof_pul_oqimi": round(inflow - out_exp - sup_due),
            "oraliq": {"past": round((inflow * 0.85) - out_exp - sup_due), "yuqori": round((inflow * 1.15) - out_exp - sup_due)}}


def savings() -> dict:
    """Tejash takliflari uchun dalillar: o'sgan xarajat turlari, harakatsiz tovarga qotgan pul, chegirmalar, limit."""
    t = db.local_now()
    a, b, c = (t - timedelta(days=30)).strftime("%Y-%m-%d"), (t - timedelta(days=60)).strftime("%Y-%m-%d"), t.strftime("%Y-%m-%d 99")
    cur = {r["category"]: r["s"] for r in db.q("SELECT category, SUM(amount) s FROM expenses WHERE date>=? AND date<? GROUP BY category", (a, c))}
    old = {r["category"]: r["s"] for r in db.q("SELECT category, SUM(amount) s FROM expenses WHERE date>=? AND date<? GROUP BY category", (b, a))}
    grew = [{"tur": k, "oxirgi_30_kun": v, "oldingi_30_kun": old.get(k, 0), "osish_foiz": _pct(v, old.get(k, 0))}
            for k, v in cur.items() if old.get(k) and v > old[k] * 1.2]
    dead = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(stock*cost_price),0) qiymat FROM products WHERE stock>0 AND code NOT IN
                    (SELECT DISTINCT i.product_code FROM sale_items i JOIN sales s ON s.id=i.sale_id WHERE s.date>=?)""",
                 ((t - timedelta(days=60)).strftime("%Y-%m-%d"),))
    disc = db.q1("SELECT COALESCE(SUM(discount),0) s FROM sales WHERE posted=1 AND date>=?", (a,))["s"]
    loss = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(i.qty*(i.cost-i.price)),0) s FROM sale_items i JOIN sales s ON s.id=i.sale_id
                    WHERE s.posted=1 AND s.date>=? AND i.price<i.cost""", (a,))
    return {"osgan_xarajatlar": grew, "harakatsiz_tovar_60_kun": dead, "chegirmalar_30_kun": disc,
            "zarar_bilan_sotuv_30_kun": loss, "taminotchilar": suppliers(only_debt=True)["limitdan_oshgan"],
            "korsatma": "Shu dalillardan 3-5 ta aniq tejash taklifi tuz (har biriga taxminiy summa)."}


def check_alerts() -> list[tuple[str, str]]:
    """Ogohlantirishlar uchun (kalit, matn): limitga yaqin/oshgan ta'minotchi, to'lov muddati yaqin/o'tgan."""
    out = []
    pct = biznes.get()["limit_foiz"]
    today = db.today()
    soon = (db.local_now() + timedelta(days=3)).strftime("%Y-%m-%d")
    for r in suppliers()["taminotchilar"]:
        if r["limit"] and r["qarz"] > r["limit"]:
            out.append((f"suplim:{r['id']}:{today[:7]}:{int(r['qarz'] // 1_000_000)}",
                        f"🚨 *Ta'minotchi limiti oshdi:* {r['nomi']} — qarzimiz {_fmt(r['qarz'])} so'm, limit {_fmt(r['limit'])} so'm."))
        elif r["limit_foiz"] and r["limit_foiz"] >= pct:
            out.append((f"supnear:{r['id']}:{today[:7]}", f"⚠️ *Limitga yaqin:* {r['nomi']} — limitning {r['limit_foiz']}% i "
                                                         f"ishlatildi ({_fmt(r['qarz'])} / {_fmt(r['limit'])} so'm)."))
        if r["muddati_otgan"] > 0:
            out.append((f"supover:{r['id']}:{today}", f"⏰ *Ta'minotchiga to'lov kechikdi:* {r['nomi']} — {_fmt(r['muddati_otgan'])} so'm."))
        nx = r.get("keyingi_tolov")
        if nx and nx["sana"] <= soon:
            out.append((f"supdue:{r['id']}:{nx['sana']}", f"📅 *To'lov yaqin:* {r['nomi']} — {nx['sana']} gacha {_fmt(nx['summa'])} so'm."))
    return out
