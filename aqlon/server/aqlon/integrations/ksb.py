"""KSB eksport fayllarini (CSV, ; yoki , ajratgich) o'qish.

Kutilgan ustunlar (sarlavha nomlari katta-kichik harfga sezgir emas):
hujjat, sana, vaqt, tovar_kod, tovar_nomi, miqdor, narx, summa, chegirma, mijoz, xodim, nasiya
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

USTUN_SINONIMLARI = {
    "hujjat": ["hujjat", "doc", "номер", "chek"], "sana": ["sana", "date", "дата"], "vaqt": ["vaqt", "time", "время"],
    "tovar_kod": ["tovar_kod", "kod", "code", "код", "artikul"], "tovar_nomi": ["tovar_nomi", "nomi", "name", "товар"],
    "miqdor": ["miqdor", "qty", "количество", "soni"], "narx": ["narx", "price", "цена"],
    "summa": ["summa", "sum", "сумма"], "chegirma": ["chegirma", "discount", "скидка"],
    "mijoz": ["mijoz", "client", "клиент"], "xodim": ["xodim", "kassir", "seller", "продавец"],
    "nasiya": ["nasiya", "credit", "долг"],
}


def _son(v) -> float:
    try:
        return float(str(v).replace(" ", "").replace(",", ".") or 0)
    except ValueError:
        return 0.0


def qatorlar(matn: str) -> list[dict]:
    if not matn.strip():
        return []
    dialect = csv.Sniffer().sniff(matn.splitlines()[0], delimiters=";,\t")
    reader = csv.DictReader(io.StringIO(matn), dialect=dialect)
    xarita = {}
    for col in reader.fieldnames or []:
        c = col.strip().lower()
        for k, sin in USTUN_SINONIMLARI.items():
            if c in sin:
                xarita[col] = k
    out = []
    for r in reader:
        q = {xarita[k]: v for k, v in r.items() if k in xarita}
        if not q.get("hujjat") or not q.get("sana"):
            continue
        sana = q["sana"].strip()
        if "." in sana:  # 25.11.2026 -> 2026-11-25
            d, m, y = sana[:10].split(".")
            sana = f"{y}-{m}-{d}"
        q["sana"] = sana
        for k in ("miqdor", "narx", "summa", "chegirma"):
            q[k] = _son(q.get(k, 0))
        if not q["summa"]:
            q["summa"] = q["miqdor"] * q["narx"] - q["chegirma"]
        q["nasiya"] = str(q.get("nasiya", "")).strip().lower() in ("1", "ha", "true", "да")
        out.append(q)
    return out


def papkadan_sinxron(papka: str) -> dict:
    from . import import_savdo
    p = Path(papka)
    fayllar = sorted(p.glob("*.csv"), key=lambda f: f.stat().st_mtime)[-5:] if p.exists() else []
    yangi = 0
    for f in fayllar:
        raw = f.read_bytes()
        for enc in ("utf-8-sig", "cp1251"):
            try:
                yangi += import_savdo(qatorlar(raw.decode(enc)), "ksb")
                break
            except UnicodeDecodeError:
                continue
    return {"ok": True, "manba": "ksb-papka", "fayllar": len(fayllar), "yangi": yangi}
