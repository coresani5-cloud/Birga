"""1C:Enterprise OData (standard.odata) orqali FAQAT O'QISH.

1C da alohida foydalanuvchi yarating va unga faqat o'qish huquqini bering.
Hujjat va maydon nomlari konfiguratsiyaga qarab farq qilishi mumkin (UT 11, Roznitsa, BP).
Quyidagi nomlar "Управление торговлей 11" uchun; kerak bo'lsa ONEC_* o'zgaruvchilar bilan moslang.
"""
from __future__ import annotations

import os
from datetime import timedelta

import httpx

from ..config import settings
from ..timeutil import bugun

SAVDO_HUJJAT = os.environ.get("ONEC_SALES_DOC", "Document_РеализацияТоваровУслуг")
TOVAR_KATALOG = os.environ.get("ONEC_ITEMS", "Catalog_Номенклатура")


def _get(path: str, params: dict) -> dict:
    """Faqat GET — 1C ga yozish imkoni kodda umuman yo'q."""
    url = settings.onec_url.rstrip("/") + "/" + path
    params = {"$format": "json", **params}
    r = httpx.get(url, params=params, auth=(settings.onec_user, settings.onec_password), timeout=60)
    r.raise_for_status()
    return r.json()


def odata_sinxron(kunlar: int = 3) -> dict:
    from . import import_savdo
    dan = (bugun() - timedelta(days=kunlar)).isoformat()
    tovarlar = {}
    for t in _get(TOVAR_KATALOG, {"$select": "Ref_Key,Code,Description"}).get("value", []):
        tovarlar[t["Ref_Key"]] = (t.get("Code") or t["Ref_Key"][:8], t.get("Description", ""))
    data = _get(SAVDO_HUJJAT, {"$filter": f"Date ge datetime'{dan}T00:00:00' and Posted eq true",
                               "$expand": "Товары"})
    rows = []
    for d in data.get("value", []):
        sana, vaqt = d["Date"][:10], d["Date"][11:16]
        for q in d.get("Товары", []):
            kod, nomi = tovarlar.get(q.get("Номенклатура_Key"), (q.get("Номенклатура_Key", "")[:8], ""))
            summa = float(q.get("Сумма") or 0)
            rows.append({"hujjat": d.get("Number"), "sana": sana, "vaqt": vaqt, "tovar_kod": kod,
                         "tovar_nomi": nomi, "miqdor": q.get("Количество") or 0, "narx": q.get("Цена") or 0,
                         "summa": summa, "chegirma": q.get("СуммаРучнойСкидки") or 0})
    return {"ok": True, "manba": "1c-odata", "yangi": import_savdo(rows, "1c"), "hujjatlar": len(data.get("value", []))}
