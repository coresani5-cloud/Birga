"""Tashqi tizimlar bilan sinxronlash: 1C (OData yoki PC agent orqali COM), KSB eksport, Hodim, Instagram.

Muhim qoida: 1C ga HECH QACHON yozilmaydi — faqat o'qiladi.
"""
from __future__ import annotations

import logging

from .. import db
from ..config import settings
from ..timeutil import hozir_str

log = logging.getLogger("aqlon.integrations")


def import_savdo(rows: list[dict], manba: str) -> int:
    """Savdo qatorlarini idempotent tarzda yozadi. Har bir qator:
    {hujjat, sana, vaqt, tovar_kod, tovar_nomi, miqdor, narx, summa, chegirma?, mijoz?, xodim?, nasiya?}
    Natija: yangi qo'shilgan qatorlar soni."""
    yangi = 0
    for r in rows:
        kod = str(r.get("tovar_kod") or r.get("tovar_nomi") or "").strip()
        if not kod:
            continue
        t = db.one("SELECT id, tannarx FROM tovarlar WHERE kod=?", (kod,))
        if not t:
            tid = db.execute("INSERT INTO tovarlar(kod,nomi,kategoriya,narx) VALUES(?,?,?,?)",
                             (kod, r.get("tovar_nomi") or kod, r.get("kategoriya") or "Boshqa", r.get("narx") or 0))
            t = {"id": tid, "tannarx": 0}
        mijoz_id = None
        if r.get("mijoz"):
            m = db.one("SELECT id FROM mijozlar WHERE nomi=?", (r["mijoz"],))
            mijoz_id = m["id"] if m else db.execute("INSERT INTO mijozlar(nomi) VALUES(?)", (r["mijoz"],))
        xodim_id = None
        if r.get("xodim"):
            x = db.one("SELECT id FROM xodimlar WHERE ism=?", (r["xodim"],))
            xodim_id = x["id"] if x else None
        before = db.conn().total_changes
        db.execute("INSERT OR IGNORE INTO savdo(hujjat,sana,vaqt,tovar_id,miqdor,narx,tannarx,chegirma,summa,"
                   "mijoz_id,xodim_id,nasiya,manba) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (str(r["hujjat"]), str(r["sana"])[:10], str(r.get("vaqt") or "12:00")[:5], t["id"],
                    float(r["miqdor"]), float(r["narx"]), float(r.get("tannarx") or t["tannarx"] or 0),
                    float(r.get("chegirma") or 0), float(r["summa"]), mijoz_id, xodim_id,
                    1 if r.get("nasiya") else 0, manba))
        yangi += db.conn().total_changes - before
    return yangi


def import_qoldiq(rows: list[dict]) -> int:
    n = 0
    for r in rows:
        kod = str(r.get("tovar_kod") or "").strip()
        if not kod:
            continue
        if db.one("SELECT id FROM tovarlar WHERE kod=?", (kod,)):
            db.execute("UPDATE tovarlar SET qoldiq=?, tannarx=COALESCE(?,tannarx), narx=COALESCE(?,narx) WHERE kod=?",
                       (float(r.get("qoldiq") or 0), r.get("tannarx"), r.get("narx"), kod))
        else:
            db.execute("INSERT INTO tovarlar(kod,nomi,kategoriya,qoldiq,tannarx,narx) VALUES(?,?,?,?,?,?)",
                       (kod, r.get("tovar_nomi") or kod, r.get("kategoriya") or "Boshqa",
                        float(r.get("qoldiq") or 0), r.get("tannarx") or 0, r.get("narx") or 0))
        n += 1
    return n


def sinxronlash(tizim: str, hub=None) -> dict:
    """tizim: '1c' | 'ksb' | 'hodim' | 'instagram'. Natija: {ok, yangi, manba, ...}."""
    from . import hodim, instagram, ksb, onec
    tizim = (tizim or "").lower()
    natija: dict
    if tizim == "1c":
        if settings.onec_url:
            natija = onec.odata_sinxron()
        elif hub is not None and hub.ulangan():
            res = hub.request_sync("sync_1c", timeout=120)
            natija = {"ok": True, "manba": "1c-com", "yangi": import_savdo(res.get("savdo", []), "1c"),
                      "qoldiq": import_qoldiq(res.get("qoldiq", []))}
        elif settings.demo:
            natija = {"ok": True, "demo": True, "yangi": 0, "izoh": "Demo rejim: 1C ulanmagan."}
        else:
            return {"ok": False, "xato": "1C ulanmagan: ONEC_ODATA_URL yoki PC agent kerak."}
    elif tizim == "ksb":
        if settings.ksb_dir:
            natija = ksb.papkadan_sinxron(settings.ksb_dir)
        elif hub is not None and hub.ulangan():
            res = hub.request_sync("sync_ksb", timeout=120)
            natija = {"ok": True, "manba": "ksb-pc", "yangi": import_savdo(ksb.qatorlar(res.get("csv", "")), "ksb")}
        elif settings.demo:
            natija = {"ok": True, "demo": True, "yangi": 0, "izoh": "Demo rejim: KSB ulanmagan."}
        else:
            return {"ok": False, "xato": "KSB ulanmagan: KSB_EXPORT_DIR yoki PC agent kerak."}
    elif tizim == "hodim":
        natija = hodim.sinxron() if settings.hodim_url else {"ok": settings.demo, "demo": True, "yangi": 0}
    elif tizim == "instagram":
        natija = instagram.sinxron() if settings.ig_token else {"ok": settings.demo, "demo": True, "yangi": 0}
    else:
        return {"ok": False, "xato": f"Noma'lum tizim: {tizim}"}
    db.set_setting(f"sync:{tizim}", hozir_str())
    db.audit("sinxronlash", f"{tizim}: {natija}")
    return natija
