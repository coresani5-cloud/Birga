"""Hisobotlar: bosh sahifa, savdo, ombor, qarzdorlar, buxgalteriya auditi, davomat, KPI, ijtimoiy tarmoqlar."""
from __future__ import annotations

from datetime import date, timedelta

from . import db
from .timeutil import bugun, chiroyli_sana, hozir, parse_date


def _davr(dan: str | None, gacha: str | None, default_kun: int = 30) -> tuple[str, str]:
    g = parse_date(gacha, bugun())
    d = parse_date(dan, g - timedelta(days=default_kun - 1))
    if d > g:
        d, g = g, d
    return d.isoformat(), g.isoformat()


def _foiz(a: float, b: float) -> float | None:
    if not b:
        return None
    return round((a - b) / b * 100, 1)


# ---------------------------------------------------------------- Savdo
def kunlik_savdo(dan: str, gacha: str) -> list[dict]:
    rows = db.query(
        "SELECT sana, SUM(summa) tushum, SUM(summa - tannarx*miqdor) foyda, COUNT(DISTINCT hujjat) cheklar "
        "FROM savdo WHERE sana BETWEEN ? AND ? GROUP BY sana ORDER BY sana", (dan, gacha))
    by = {r["sana"]: r for r in rows}
    out = []
    d, g = date.fromisoformat(dan), date.fromisoformat(gacha)
    while d <= g:
        r = by.get(d.isoformat(), {})
        out.append({"sana": d.isoformat(), "tushum": round(r.get("tushum") or 0),
                    "foyda": round(r.get("foyda") or 0), "cheklar": r.get("cheklar") or 0})
        d += timedelta(days=1)
    return out


def kun_xulosa(sana: str, vaqtgacha: str | None = None) -> dict:
    r = db.one("SELECT COALESCE(SUM(summa),0) tushum, COALESCE(SUM(summa - tannarx*miqdor),0) foyda, "
               "COUNT(DISTINCT hujjat) cheklar FROM savdo WHERE sana=? AND vaqt <= ?", (sana, vaqtgacha or "99:99"))
    t, f = r["tushum"], r["foyda"]
    return {"sana": sana, "tushum": round(t), "foyda": round(f), "cheklar": r["cheklar"],
            "marja": round(f / t * 100, 1) if t else 0.0,
            "ortacha_chek": round(t / r["cheklar"]) if r["cheklar"] else 0}


def bugungi_xulosa() -> dict:
    b = bugun()
    x = kun_xulosa(b.isoformat())
    # Adolatli solishtirish: o'tgan haftaning shu kunini hozirgi soatgacha olamiz
    otgan_hafta = kun_xulosa((b - timedelta(days=7)).isoformat(), hozir().strftime("%H:%M"))
    kecha = kun_xulosa((b - timedelta(days=1)).isoformat())
    x["osish_foiz"] = _foiz(x["tushum"], otgan_hafta["tushum"])
    x["taqqoslash"] = "o'tgan haftaning shu kuni"
    x["kecha"] = kecha
    return x


def kategoriyalar(dan: str, gacha: str) -> list[dict]:
    rows = db.query(
        "SELECT t.kategoriya nomi, SUM(s.summa) summa, SUM(s.summa - s.tannarx*s.miqdor) foyda "
        "FROM savdo s JOIN tovarlar t ON t.id=s.tovar_id WHERE s.sana BETWEEN ? AND ? "
        "GROUP BY t.kategoriya ORDER BY summa DESC", (dan, gacha))
    jami = sum(r["summa"] or 0 for r in rows) or 1
    return [{"nomi": r["nomi"], "summa": round(r["summa"]), "foyda": round(r["foyda"]),
             "ulush": round(r["summa"] / jami * 100, 1)} for r in rows]


def savdo_hisobot(dan: str | None = None, gacha: str | None = None) -> dict:
    dan, gacha = _davr(dan, gacha)
    kun = kunlik_savdo(dan, gacha)
    jami_t = sum(k["tushum"] for k in kun)
    jami_f = sum(k["foyda"] for k in kun)
    top = db.query(
        "SELECT t.nomi, t.brend, SUM(s.miqdor) miqdor, SUM(s.summa) summa FROM savdo s JOIN tovarlar t "
        "ON t.id=s.tovar_id WHERE s.sana BETWEEN ? AND ? GROUP BY t.id ORDER BY summa DESC LIMIT 10", (dan, gacha))
    xodim = db.query(
        "SELECT x.ism, SUM(s.summa) summa, COUNT(DISTINCT s.hujjat) cheklar FROM savdo s JOIN xodimlar x "
        "ON x.id=s.xodim_id WHERE s.sana BETWEEN ? AND ? GROUP BY x.id ORDER BY summa DESC", (dan, gacha))
    brend = db.query(
        "SELECT t.brend nomi, SUM(s.summa) summa FROM savdo s JOIN tovarlar t ON t.id=s.tovar_id "
        "WHERE s.sana BETWEEN ? AND ? GROUP BY t.brend ORDER BY summa DESC", (dan, gacha))
    return {
        "dan": dan, "gacha": gacha,
        "jami": {"tushum": jami_t, "foyda": jami_f, "marja": round(jami_f / jami_t * 100, 1) if jami_t else 0,
                 "cheklar": sum(k["cheklar"] for k in kun)},
        "kunlik": kun, "kategoriyalar": kategoriyalar(dan, gacha),
        "top_tovarlar": [{**r, "summa": round(r["summa"])} for r in top],
        "xodimlar": [{**r, "summa": round(r["summa"])} for r in xodim],
        "brendlar": [{**r, "summa": round(r["summa"])} for r in brend],
    }


# ---------------------------------------------------------------- Ombor
def ombor_hisobot() -> dict:
    rows = db.query("SELECT id, kod, nomi, kategoriya, brend, qoldiq, min_qoldiq, narx, tannarx, birlik "
                    "FROM tovarlar ORDER BY kategoriya, nomi")
    for r in rows:
        if r["qoldiq"] < 0:
            r["holat"] = "manfiy"
        elif r["qoldiq"] == 0:
            r["holat"] = "tugagan"
        elif r["qoldiq"] < r["min_qoldiq"]:
            r["holat"] = "kam"
        else:
            r["holat"] = "yetarli"
        r["qiymat"] = round(max(r["qoldiq"], 0) * r["tannarx"])
    return {"tovarlar": rows,
            "jami_qiymat": sum(r["qiymat"] for r in rows),
            "kam_qolgan": [r for r in rows if r["holat"] in ("kam", "tugagan", "manfiy")]}


def kam_qolganlar(limit: int = 8) -> list[dict]:
    rows = db.query("SELECT nomi, qoldiq, min_qoldiq, birlik FROM tovarlar WHERE qoldiq < min_qoldiq "
                    "ORDER BY (qoldiq*1.0/NULLIF(min_qoldiq,0)) ASC LIMIT ?", (limit,))
    return rows


# ---------------------------------------------------------------- Qarzdorlar
def qarzdorlar() -> dict:
    b = bugun()
    rows = db.query("SELECT id, nomi, telefon, telegram_id, qarz, oxirgi_tolov FROM mijozlar WHERE qarz > 0 "
                    "ORDER BY qarz DESC")
    for r in rows:
        r["kun"] = (b - date.fromisoformat(r["oxirgi_tolov"])).days if r["oxirgi_tolov"] else None
        r["daraja"] = "yuqori" if (r["kun"] or 0) > 30 or r["qarz"] > 10_000_000 else \
            ("orta" if (r["kun"] or 0) > 14 else "past")
    return {"mijozlar": rows, "jami": round(sum(r["qarz"] for r in rows))}


# ---------------------------------------------------------------- Buxgalteriya auditi
def buxgalteriya_audit(dan: str | None = None, gacha: str | None = None) -> dict:
    dan, gacha = _davr(dan, gacha, 7)
    m: list[dict] = []

    def add(daraja, turi, matn, hujjatlar=None):
        m.append({"daraja": daraja, "turi": turi, "matn": matn, "hujjatlar": hujjatlar or []})

    for r in db.query("SELECT s.hujjat, s.sana, t.nomi, s.narx, s.tannarx FROM savdo s JOIN tovarlar t "
                      "ON t.id=s.tovar_id WHERE s.sana BETWEEN ? AND ? AND s.narx < s.tannarx", (dan, gacha)):
        add("yuqori", "tannarxdan_past", f"{r['hujjat']} ({chiroyli_sana(r['sana'])}): «{r['nomi']}» tannarxdan "
            f"past sotilgan ({r['narx']:,.0f} < {r['tannarx']:,.0f})".replace(",", " "), [r["hujjat"]])
    for r in db.query("SELECT nomi, qoldiq FROM tovarlar WHERE qoldiq < 0"):
        add("yuqori", "manfiy_qoldiq", f"«{r['nomi']}» qoldig'i manfiy: {r['qoldiq']:g}. Kirim hujjati "
            "yo'q yoki savdo noto'g'ri tovarga yozilgan.")
    for r in db.query("SELECT hujjat, sana, vaqt, SUM(summa) summa FROM savdo WHERE sana BETWEEN ? AND ? "
                      "AND (vaqt >= '22:00' OR vaqt < '06:00') GROUP BY hujjat", (dan, gacha)):
        add("orta", "kech_hujjat", f"{r['hujjat']} {chiroyli_sana(r['sana'])} soat {r['vaqt']} da kiritilgan "
            "(ish vaqtidan tashqari).", [r["hujjat"]])
    for r in db.query("SELECT hujjat, sana, SUM(chegirma) cheg, SUM(summa+chegirma) asl FROM savdo "
                      "WHERE sana BETWEEN ? AND ? GROUP BY hujjat HAVING asl>0 AND cheg*1.0/asl > 0.2", (dan, gacha)):
        add("orta", "katta_chegirma", f"{r['hujjat']}: {r['cheg'] / r['asl'] * 100:.0f}% chegirma berilgan "
            f"({r['cheg']:,.0f} so'm).".replace(",", " "), [r["hujjat"]])
    for r in db.query("SELECT s.hujjat, s.sana FROM savdo s LEFT JOIN mijozlar m ON m.id=s.mijoz_id "
                      "WHERE s.sana BETWEEN ? AND ? AND s.nasiya=1 AND (m.id IS NULL OR m.nomi='Naqd mijoz') "
                      "GROUP BY s.hujjat", (dan, gacha)):
        add("yuqori", "nasiya_mijozsiz", f"{r['hujjat']}: nasiya savdo mijoz ko'rsatilmasdan rasmiylashtirilgan.",
            [r["hujjat"]])
    for r in db.query("SELECT hujjat, COUNT(DISTINCT sana) n FROM savdo WHERE sana BETWEEN ? AND ? "
                      "GROUP BY hujjat HAVING n > 1", (dan, gacha)):
        add("orta", "takroriy_raqam", f"{r['hujjat']} raqami turli sanalarda takrorlangan.", [r["hujjat"]])
    for r in db.query("SELECT nomi, qarz FROM mijozlar WHERE qarz < 0"):
        add("past", "manfiy_qarz", f"«{r['nomi']}» qarzi manfiy ({r['qarz']:,.0f}) — avans yoki xato.".replace(",", " "))
    tartib = {"yuqori": 0, "orta": 1, "past": 2}
    m.sort(key=lambda x: tartib[x["daraja"]])
    soni = {k: sum(1 for x in m if x["daraja"] == k) for k in tartib}
    return {"dan": dan, "gacha": gacha, "muammolar": m, "soni": soni}


# ---------------------------------------------------------------- Davomat
def bugungi_davomat() -> dict:
    s = bugun().isoformat()
    rows = db.query("SELECT x.id, x.ism, x.lavozim, d.holat, d.kelgan FROM xodimlar x LEFT JOIN davomat d "
                    "ON d.xodim_id=x.id AND d.sana=? WHERE x.faol=1 ORDER BY x.ism", (s,))
    for r in rows:
        r["holat"] = r["holat"] or "malumot_yoq"
    return {"sana": s,
            "kelmaganlar": [r for r in rows if r["holat"] == "kelmadi"],
            "kechikkanlar": [r for r in rows if r["holat"] == "kechikdi"],
            "keldi": sum(1 for r in rows if r["holat"] in ("keldi", "kechikdi")),
            "jami": len(rows)}


def davomat_hisobot(dan: str | None = None, gacha: str | None = None) -> dict:
    dan, gacha = _davr(dan, gacha)
    rows = db.query(
        "SELECT x.id, x.ism, x.lavozim, "
        "SUM(d.holat='keldi') keldi, SUM(d.holat='kechikdi') kechikdi, SUM(d.holat='kelmadi') kelmadi, "
        "COUNT(d.id) kunlar FROM xodimlar x LEFT JOIN davomat d ON d.xodim_id=x.id AND d.sana BETWEEN ? AND ? "
        "WHERE x.faol=1 GROUP BY x.id ORDER BY kelmadi DESC, kechikdi DESC", (dan, gacha))
    for r in rows:
        for k in ("keldi", "kechikdi", "kelmadi"):
            r[k] = r[k] or 0
        r["foiz"] = round((r["keldi"] + r["kechikdi"]) / r["kunlar"] * 100) if r["kunlar"] else 0
    return {"dan": dan, "gacha": gacha, "xodimlar": rows, "bugun": bugungi_davomat()}


# ---------------------------------------------------------------- KPI
def kpi_reyting(dan: str | None = None, gacha: str | None = None) -> list[dict]:
    """KPI 0–100: vazifa bajarish 40%, o'z vaqtida 20%, o'rtacha baho 20%, davomat 20%."""
    dan, gacha = _davr(dan, gacha)
    out = []
    for x in db.query("SELECT id, ism, lavozim FROM xodimlar WHERE faol=1"):
        v = db.one("SELECT COUNT(*) jami, SUM(holat='bajarildi') bajarildi, "
                   "SUM(holat='bajarildi' AND substr(bajarilgan_at,1,10) <= muddat) vaqtida, AVG(baho) baho "
                   "FROM vazifalar WHERE xodim_id=? AND muddat BETWEEN ? AND ? AND holat!='bekor'",
                   (x["id"], dan, gacha))
        d = db.one("SELECT COUNT(*) kun, SUM(holat='keldi') keldi, SUM(holat='kechikdi') kech FROM davomat "
                   "WHERE xodim_id=? AND sana BETWEEN ? AND ?", (x["id"], dan, gacha))
        jami, baj = v["jami"] or 0, v["bajarildi"] or 0
        bajarish = baj / jami if jami else 1.0
        vaqtida = (v["vaqtida"] or 0) / baj if baj else (1.0 if not jami else 0.0)
        baho = (v["baho"] or 4) / 5
        davomat = ((d["keldi"] or 0) + 0.5 * (d["kech"] or 0)) / d["kun"] if d["kun"] else 1.0
        ball = round(100 * (0.4 * bajarish + 0.2 * vaqtida + 0.2 * baho + 0.2 * davomat))
        out.append({"id": x["id"], "ism": x["ism"], "lavozim": x["lavozim"], "ball": max(0, min(100, ball)),
                    "vazifalar": jami, "bajarildi": baj, "ortacha_baho": round(v["baho"], 1) if v["baho"] else None,
                    "davomat_foiz": round(davomat * 100)})
    out.sort(key=lambda r: -r["ball"])
    return out


# ---------------------------------------------------------------- Vazifalar
def vazifalar_holati() -> dict:
    b = bugun().isoformat()
    r = db.one("SELECT SUM(holat='ochiq') ochiq, SUM(holat='jarayonda') jarayonda, "
               "SUM(holat='bajarildi' AND substr(bajarilgan_at,1,10) >= date(?, '-30 days')) bajarildi, "
               "SUM(holat IN ('ochiq','jarayonda') AND muddat < ?) muddati_otgan FROM vazifalar", (b, b))
    return {k: r[k] or 0 for k in ("ochiq", "jarayonda", "bajarildi", "muddati_otgan")}


# ---------------------------------------------------------------- Ijtimoiy
def ijtimoiy_xulosa(kunlar: int = 30) -> dict:
    g = bugun()
    d = (g - timedelta(days=kunlar - 1)).isoformat()
    out = {}
    for p in ("instagram", "telegram"):
        rows = db.query("SELECT sana, obunachilar, qamrov, reaksiyalar, izohlar, postlar FROM ijtimoiy "
                        "WHERE platforma=? AND sana BETWEEN ? AND ? ORDER BY sana", (p, d, g.isoformat()))
        if not rows:
            out[p] = {"ulangan": False, "kunlik": []}
            continue
        q = sum(r["qamrov"] for r in rows)
        reak = sum(r["reaksiyalar"] + r["izohlar"] for r in rows)
        out[p] = {"ulangan": True, "obunachilar": rows[-1]["obunachilar"],
                  "osish": rows[-1]["obunachilar"] - rows[0]["obunachilar"],
                  "qamrov": q, "postlar": sum(r["postlar"] for r in rows),
                  "engagement": round(reak / q * 100, 2) if q else 0, "kunlik": rows}
    return out


# ---------------------------------------------------------------- Bosh sahifa
def ogohlantirishlar(limit: int = 10) -> list[dict]:
    return db.query("SELECT id, turi, daraja, matn, created_at FROM ogohlantirishlar ORDER BY id DESC LIMIT ?",
                    (limit,))


def dashboard(pc_holat: dict | None = None) -> dict:
    g = bugun()
    oy_bosh = (g - timedelta(days=29)).isoformat()
    audit = buxgalteriya_audit()
    dav = bugungi_davomat()
    ij = ijtimoiy_xulosa(30)
    for p in ij.values():
        p.pop("kunlik", None)
    return {
        "sana": g.isoformat(),
        "bugun": bugungi_xulosa(),
        "oylik": kunlik_savdo(oy_bosh, g.isoformat()),
        "kategoriyalar": kategoriyalar(oy_bosh, g.isoformat()),
        "vazifalar": vazifalar_holati(),
        "davomat": dav,
        "buxgalteriya": {"muammolar": audit["muammolar"][:8], "soni": audit["soni"]},
        "kam_qolgan": kam_qolganlar(),
        "kpi": kpi_reyting()[:10],
        "ijtimoiy": ij,
        "qarz_jami": qarzdorlar()["jami"],
        "ogohlantirishlar": ogohlantirishlar(5),
        "pc": pc_holat or {"ulangan": False},
    }


def matnli_xulosa() -> str:
    """Telegram va brifing uchun qisqa matn."""
    b = bugungi_xulosa()
    k = b["kecha"]
    dav = bugungi_davomat()
    v = vazifalar_holati()
    a = buxgalteriya_audit()
    s = lambda n: f"{n:,.0f}".replace(",", " ")
    lines = [
        f"📊 Bugun: tushum {s(b['tushum'])} so'm, foyda {s(b['foyda'])} (marja {b['marja']}%), {b['cheklar']} chek.",
        f"Kecha: tushum {s(k['tushum'])} so'm, foyda {s(k['foyda'])}.",
        f"👥 Kelmaganlar: {', '.join(x['ism'] for x in dav['kelmaganlar']) or 'yo‘q'}; "
        f"kechikkanlar: {', '.join(x['ism'] for x in dav['kechikkanlar']) or 'yo‘q'}.",
        f"✅ Vazifalar: {v['ochiq']} ochiq, {v['jarayonda']} jarayonda, {v['muddati_otgan']} muddati o'tgan.",
        f"⚠️ Buxgalteriya: {a['soni']['yuqori']} jiddiy, {a['soni']['orta']} o'rta muammo.",
    ]
    return "\n".join(lines)
