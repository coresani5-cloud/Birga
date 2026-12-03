"""Savdo prognozi va buyurtma tavsiyasi.

Prognoz: oxirgi 28 kunlik harakatlanuvchi o'rtacha × hafta kuni mavsumiyligi koeffitsienti
(oxirgi 8 haftada o'sha hafta kunining o'rtachasi / umumiy o'rtacha).
Buyurtma: sotuv tezligi × (yetkazib berish muddati + zaxira kunlari) − joriy qoldiq.
"""
from __future__ import annotations

import math
from datetime import timedelta

from . import db
from .reports import kunlik_savdo
from .timeutil import HAFTA_KUNLARI, bugun


def hafta_koeffitsientlari(kunlik: list[dict]) -> list[float]:
    from datetime import date
    sums, counts = [0.0] * 7, [0] * 7
    for r in kunlik:
        wd = date.fromisoformat(r["sana"]).weekday()
        sums[wd] += r["tushum"]
        counts[wd] += 1
    avg = [sums[i] / counts[i] if counts[i] else 0 for i in range(7)]
    umumiy = sum(sums) / sum(counts) if sum(counts) else 0
    if not umumiy:
        return [1.0] * 7
    return [round(a / umumiy, 3) if a else 1.0 for a in avg]


def savdo_prognozi(kunlar: int = 7) -> dict:
    kunlar = max(1, min(int(kunlar), 90))
    g = bugun()
    # Bugungi kun hali tugamagan, shuning uchun kechagacha olamiz
    oxirgi = g - timedelta(days=1)
    tarix56 = kunlik_savdo((oxirgi - timedelta(days=55)).isoformat(), oxirgi.isoformat())
    tarix28 = tarix56[-28:]
    if not any(r["tushum"] for r in tarix28):
        return {"kunlar": kunlar, "prognoz": [], "jami": 0, "izoh": "Prognoz uchun savdo tarixi yetarli emas."}
    koef = hafta_koeffitsientlari(tarix56)
    baza = sum(r["tushum"] for r in tarix28) / len(tarix28)
    # trend: oxirgi 14 kun / oldingi 14 kun (cheklangan)
    a = sum(r["tushum"] for r in tarix28[14:]) or 1
    b = sum(r["tushum"] for r in tarix28[:14]) or 1
    trend = max(0.85, min(1.15, a / b))
    kunlik_trend = trend ** (1 / 14)
    out = []
    for i in range(kunlar):
        d = g + timedelta(days=i)
        q = baza * koef[d.weekday()] * (kunlik_trend ** (i + 7))
        out.append({"sana": d.isoformat(), "hafta_kuni": HAFTA_KUNLARI[d.weekday()], "tushum": round(q)})
    return {"kunlar": kunlar, "prognoz": out, "jami": sum(r["tushum"] for r in out),
            "ortacha_kunlik": round(baza), "hafta_koeffitsientlari": dict(zip(HAFTA_KUNLARI, koef)),
            "trend_foiz": round((trend - 1) * 100, 1),
            "usul": "28 kunlik harakatlanuvchi o'rtacha × hafta kuni mavsumiyligi × trend"}


def buyurtma_tavsiyasi(zaxira_kun: int = 7, tahlil_kun: int = 28) -> list[dict]:
    g = bugun()
    dan = (g - timedelta(days=tahlil_kun)).isoformat()
    rows = db.query(
        "SELECT t.id, t.kod, t.nomi, t.brend, t.qoldiq, t.min_qoldiq, t.yetkazish_kun, t.tannarx, t.birlik, "
        "COALESCE(SUM(s.miqdor),0) sotildi FROM tovarlar t LEFT JOIN savdo s ON s.tovar_id=t.id "
        "AND s.sana >= ? AND s.sana < ? GROUP BY t.id", (dan, g.isoformat()))
    out = []
    for r in rows:
        tezlik = r["sotildi"] / tahlil_kun
        kerak = tezlik * (r["yetkazish_kun"] + zaxira_kun) - max(r["qoldiq"], 0)
        if r["qoldiq"] < r["min_qoldiq"]:
            kerak = max(kerak, r["min_qoldiq"] - max(r["qoldiq"], 0))
        if kerak <= 0:
            continue
        miqdor = math.ceil(kerak)
        qolgan_kun = (max(r["qoldiq"], 0) / tezlik) if tezlik else None
        out.append({"id": r["id"], "kod": r["kod"], "nomi": r["nomi"], "brend": r["brend"],
                    "qoldiq": r["qoldiq"], "sotuv_tezligi": round(tezlik, 2),
                    "yetkazish_kun": r["yetkazish_kun"], "buyurtma": miqdor, "birlik": r["birlik"],
                    "taxminiy_summa": round(miqdor * r["tannarx"]),
                    "yetadi_kun": round(qolgan_kun, 1) if qolgan_kun is not None else None,
                    "shoshilinch": qolgan_kun is not None and qolgan_kun < r["yetkazish_kun"]})
    out.sort(key=lambda r: (not r["shoshilinch"], r["yetadi_kun"] if r["yetadi_kun"] is not None else 999))
    return out
