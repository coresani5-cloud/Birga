"""Anomaliya ogohlantirishlari: g'ayrioddiy tushum, katta chegirma, kech tungi hujjat."""
from __future__ import annotations

from datetime import timedelta

from . import db, notify
from .reports import kun_xulosa
from .timeutil import bugun, hozir


def _qosh(turi: str, daraja: str, matn: str, kalit: str) -> dict | None:
    """Bir xil ogohlantirishni ikki marta yubormaslik uchun `kalit` bo'yicha takrorlanmas."""
    if db.one("SELECT id FROM ogohlantirishlar WHERE kalit=?", (kalit,)):
        return None
    oid = db.execute("INSERT INTO ogohlantirishlar(turi,daraja,matn,kalit) VALUES(?,?,?,?)",
                     (turi, daraja, matn, kalit))
    return {"id": oid, "turi": turi, "daraja": daraja, "matn": matn}


def tushum_anomaliyasi(sana: str | None = None, chegara: float = 0.30, kun_tugadi: bool | None = None) -> dict | None:
    """Kunlik tushum oxirgi 4 haftaning shu hafta kunidagi o'rtachasidan ±30% farq qilsa."""
    from datetime import date
    d = date.fromisoformat(sana) if sana else bugun()
    if kun_tugadi is None:
        kun_tugadi = d < bugun() or hozir().hour >= 20
    if not kun_tugadi:
        return None
    oldingi = [kun_xulosa((d - timedelta(days=7 * i)).isoformat())["tushum"] for i in range(1, 5)]
    oldingi = [x for x in oldingi if x > 0]
    if len(oldingi) < 2:
        return None
    ortacha = sum(oldingi) / len(oldingi)
    t = kun_xulosa(d.isoformat())["tushum"]
    farq = (t - ortacha) / ortacha
    if abs(farq) < chegara:
        return None
    yon = "past" if farq < 0 else "yuqori"
    s = lambda n: f"{n:,.0f}".replace(",", " ")
    matn = (f"{d.isoformat()} kungi tushum odatdagidan {abs(farq) * 100:.0f}% {yon}: {s(t)} so'm "
            f"(odatda {s(ortacha)} so'm).")
    return _qosh("tushum", "yuqori" if farq < 0 else "orta", matn, f"tushum:{d.isoformat()}")


def hujjat_anomaliyalari(sana: str | None = None, chegirma_chegara: float = 0.2) -> list[dict]:
    s = sana or bugun().isoformat()
    out = []
    for r in db.query("SELECT hujjat, SUM(chegirma) cheg, SUM(summa+chegirma) asl, MAX(x.ism) xodim FROM savdo "
                      "LEFT JOIN xodimlar x ON x.id=savdo.xodim_id WHERE sana=? GROUP BY hujjat "
                      "HAVING asl>0 AND cheg*1.0/asl > ?", (s, chegirma_chegara)):
        a = _qosh("chegirma", "orta", f"Katta chegirma: {r['hujjat']} — {r['cheg'] / r['asl'] * 100:.0f}% "
                  f"({r['xodim'] or 'nomaʼlum'}).", f"chegirma:{r['hujjat']}")
        if a:
            out.append(a)
    for r in db.query("SELECT hujjat, vaqt, MAX(x.ism) xodim FROM savdo LEFT JOIN xodimlar x ON x.id=savdo.xodim_id "
                      "WHERE sana=? AND (vaqt >= '22:00' OR vaqt < '06:00') GROUP BY hujjat", (s,)):
        a = _qosh("kech_hujjat", "orta", f"Kech tungi hujjat: {r['hujjat']} soat {r['vaqt']} "
                  f"({r['xodim'] or 'nomaʼlum'}).", f"kech:{r['hujjat']}")
        if a:
            out.append(a)
    return out


def tekshir(sana: str | None = None, yubor: bool = True) -> list[dict]:
    """Barcha tekshiruvlar; yangi ogohlantirishlar boshliqqa darhol Telegramda yuboriladi."""
    yangi = [a for a in [tushum_anomaliyasi(sana)] if a] + hujjat_anomaliyalari(sana)
    if sana is None:
        kecha = (bugun() - timedelta(days=1)).isoformat()
        yangi += hujjat_anomaliyalari(kecha)
        a = tushum_anomaliyasi(kecha)
        if a:
            yangi.append(a)
    if yubor:
        for a in yangi:
            if notify.boshliqqa(f"🚨 AQLon ogohlantirish\n{a['matn']}"):
                db.execute("UPDATE ogohlantirishlar SET yuborildi=1 WHERE id=?", (a["id"],))
    return yangi
