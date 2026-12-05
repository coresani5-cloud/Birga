"""KSB integratsiyasi.

KSB'ning ochiq API'si bo'lmagani uchun eng ishonchli yo'l — PC agent orqali:
  * KSB'dan Excel/CSV eksport papkasi (avtomatik eksport yoki qo'lda saqlangan fayllar), yoki
  * KSB bazasiga to'g'ridan-to'g'ri SQL (agar KSB MS SQL / Firebird ishlatsa, pc_agent/config.json da ulanish).
PC agent fayllarni o'qib, ustunlarini quyidagi nomlarga keltirib yuboradi.
"""
from .. import db
from ..pc_hub import hub

# KSB eksportidagi ustun nomlari -> MUDIR nomlari (ruscha/o'zbekcha variantlar)
COLUMN_ALIASES = {
    "doc_no": ["номер", "№", "hujjat", "doc", "nomer"],
    "date": ["дата", "sana", "date"],
    "client": ["контрагент", "клиент", "mijoz", "покупатель"],
    "code": ["код", "артикул", "kod"],
    "name": ["наименование", "товар", "nomi", "mahsulot"],
    "qty": ["количество", "кол-во", "soni", "miqdor"],
    "price": ["цена", "narx"],
    "total": ["сумма", "summa", "итого"],
    "stock": ["остаток", "qoldiq"],
}


async def sync() -> dict:
    if not hub.online:
        return {"ok": False, "error": "KSB uchun PC agent ulanmagan"}
    res = await hub.call("ksb_read_exports", {"aliases": COLUMN_ALIASES}, timeout=180)
    if not res["ok"]:
        return res
    data = res["data"] or {}
    n_sales = n_stock = 0
    with db.tx() as c:
        for r in data.get("sales", []):
            client = r.get("client") or "Noma'lum"
            row = c.execute("SELECT id FROM clients WHERE name=?", (client,)).fetchone()
            cid = row[0] if row else c.execute("INSERT INTO clients(name, ext_id) VALUES (?,?)",
                                               (client, "KSB:" + client)).lastrowid
            c.execute("""INSERT INTO sales(doc_no,date,client_id,total,source) VALUES (?,?,?,?, 'KSB')
                         ON CONFLICT(doc_no,source) DO UPDATE SET total=excluded.total""",
                      (str(r.get("doc_no")), str(r.get("date")), cid, float(r.get("total") or 0)))
            n_sales += 1
        for r in data.get("stock", []):
            c.execute("""INSERT INTO products(code,name,stock,source,updated_at) VALUES (?,?,?,'KSB',?)
                         ON CONFLICT(code) DO UPDATE SET stock=excluded.stock, updated_at=excluded.updated_at""",
                      (str(r.get("code")), r.get("name") or "", float(r.get("stock") or 0), db.now()))
            n_stock += 1
    out = {"ok": True, "sales": n_sales, "stock": n_stock, "files": data.get("files", [])}
    db.kv_set("last_sync_ksb", {"at": db.now(), **out})
    return out
