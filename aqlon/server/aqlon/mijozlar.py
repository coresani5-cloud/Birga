"""Haridorlarni toifalarga ajratish (mijozlar uchun bot yo'q — faqat tahlil va SMS eslatma).

1) To'lov intizomi: vaqtida_tolaydi | qarzdor (muddati hali bor) | muddati_otgan | limitdan_oshgan | umidsiz (90+ kun).
2) Aylanma (oxirgi 90 kun, ABC): A — savdoning 80% ini beradiganlar, B — keyingi 15%, C — qolgani, faol_emas — savdo yo'q.
3) Bo'lim: eng ko'p oladigan mahsulot kategoriyasi; turi: ulgurji / chakana (o'rtacha chek bo'yicha).
Nasiya muddati: oxirgi to'lovdan keyingi eng eski to'lanmagan savdo sanasi + `biznes.nasiya_kun`.
"""
from datetime import datetime, timedelta

from . import biznes, db

TOLOV = {"vaqtida_tolaydi": "Vaqtida to'laydi", "qarzdor": "Qarzdor (muddati bor)", "muddati_otgan": "Muddati o'tgan",
         "limitdan_oshgan": "Limitdan oshgan", "umidsiz": "Umidsiz (90+ kun)"}
ULGURJI_CHEK = 3_000_000          # o'rtacha chek shundan katta — ulgurji


def due_info(c: dict, nasiya_kun: int | None = None) -> dict:
    """Mijozning nasiya muddati: qachondan beri qarzda, qachon to'lashi kerak, necha kun o'tdi."""
    nasiya_kun = nasiya_kun or biznes.get()["nasiya_kun"]
    if (c.get("debt") or 0) <= 0:
        return {"muddat": None, "otgan_kun": 0}
    lp = c.get("last_payment_date") or ""
    r = db.q1("SELECT MIN(date) d FROM sales WHERE client_id=? AND posted=1 AND total-paid>1 AND date>?", (c["id"], lp or "0"))
    base = (r and r["d"]) or lp or None
    if not base:
        return {"muddat": None, "otgan_kun": 0}
    due = datetime.fromisoformat(base[:10]) + timedelta(days=nasiya_kun)
    late = (db.local_now().replace(hour=0, minute=0, second=0, microsecond=0) - due).days
    return {"qarz_boshlangan": base[:10], "muddat": due.strftime("%Y-%m-%d"), "otgan_kun": max(0, late),
            "qolgan_kun": max(0, -late)}


def segments() -> list[dict]:
    st = biznes.get()
    t = db.local_now()
    d90, d180 = (t - timedelta(days=90)).strftime("%Y-%m-%d"), (t - timedelta(days=180)).strftime("%Y-%m-%d")
    turn = {r["client_id"]: r for r in db.q("""SELECT client_id, SUM(total) s, COUNT(*) n FROM sales WHERE posted=1 AND date>=?
                                                 GROUP BY client_id""", (d90,))}
    cats: dict = {}
    for r in db.q("""SELECT s.client_id, p.category, SUM(i.qty*i.price) s FROM sale_items i JOIN sales s ON s.id=i.sale_id
                     LEFT JOIN products p ON p.code=i.product_code WHERE s.posted=1 AND s.date>=?
                     GROUP BY s.client_id, p.category""", (d180,)):
        if r["client_id"] not in cats or r["s"] > cats[r["client_id"]][1]:
            cats[r["client_id"]] = (r["category"] or "—", r["s"])
    clients = db.q(f"""SELECT * FROM clients WHERE debt>0 OR id IN (SELECT DISTINCT client_id FROM sales WHERE date>=?)""", (d180,))
    total = sum(v["s"] for v in turn.values()) or 1
    ranked = sorted(turn.items(), key=lambda kv: -kv[1]["s"])
    abc, acc = {}, 0.0
    for cid, v in ranked:
        acc += v["s"]
        abc[cid] = "A" if acc / total <= 0.8 or not abc else ("B" if acc / total <= 0.95 else "C")
    out = []
    for c in clients:
        d = due_info(c, st["nasiya_kun"])
        debt = c["debt"] or 0
        if c["credit_limit"] and debt > c["credit_limit"]:
            tol = "limitdan_oshgan"
        elif debt > 0 and d["otgan_kun"] > 90:
            tol = "umidsiz"
        elif debt > 0 and d["otgan_kun"] > 0:
            tol = "muddati_otgan"
        elif debt > 0:
            tol = "qarzdor"
        else:
            tol = "vaqtida_tolaydi"
        tv = turn.get(c["id"]) or {"s": 0, "n": 0}
        avg = tv["s"] / tv["n"] if tv["n"] else 0
        out.append({"id": c["id"], "nomi": c["name"], "telefon": c["phone"], "hudud": c["region"],
                    "tolov_toifa": tol, "aylanma_90_kun": round(tv["s"]), "xaridlar_90_kun": tv["n"],
                    "abc": abc.get(c["id"], "faol_emas"), "bolim": (cats.get(c["id"]) or ("—",))[0],
                    "turi": ("ulgurji" if avg >= ULGURJI_CHEK else "chakana") if tv["n"] else "—",
                    "qarz": round(debt), "limit": c["credit_limit"] or 0, **{k: d.get(k) for k in ("muddat", "otgan_kun")}})
    return out


def report(toifa: str | None = None, abc: str | None = None, bolim: str | None = None, limit: int = 30) -> dict:
    rows = segments()
    summary = {
        "tolov_boyicha": {k: {"nomi": TOLOV[k], "soni": sum(1 for r in rows if r["tolov_toifa"] == k),
                                     "qarz": sum(r["qarz"] for r in rows if r["tolov_toifa"] == k)} for k in TOLOV},
        "aylanma_boyicha": {g: {"soni": sum(1 for r in rows if r["abc"] == g),
                                "aylanma": sum(r["aylanma_90_kun"] for r in rows if r["abc"] == g)} for g in ("A", "B", "C", "faol_emas")},
        "bolimlar": {},
    }
    for r in rows:
        b = summary["bolimlar"].setdefault(r["bolim"], {"soni": 0, "aylanma": 0})
        b["soni"] += 1
        b["aylanma"] += r["aylanma_90_kun"]
    sel = rows
    if toifa:
        key = toifa.lower().replace("'", "").replace(" ", "_")
        sel = [r for r in sel if r["tolov_toifa"] == key or TOLOV.get(r["tolov_toifa"], "").lower() == toifa.lower()]
    if abc:
        sel = [r for r in sel if r["abc"].lower() == abc.lower()]
    if bolim:
        sel = [r for r in sel if bolim.lower() in (r["bolim"] or "").lower()]
    sel.sort(key=lambda r: (-r["qarz"], -r["aylanma_90_kun"]))
    return {"jami_mijoz": len(rows), "xulosa": summary, "royxat": sel[:limit], "royxatda": len(sel),
            "izoh": "A — savdoning 80% ini beruvchi asosiy mijozlar; aylanma oxirgi 90 kun; nasiya muddati "
                    f"{biznes.get()['nasiya_kun']} kun (Sozlamalar → Boshqaruv)."}
