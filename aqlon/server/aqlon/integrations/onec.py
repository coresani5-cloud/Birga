"""1C:Enterprise integratsiyasi.

Ikki yo'l bor:
 1) OData (tavsiya): 1C bazasi web-serverga (Apache/IIS) publikatsiya qilinadi va
    "Стандартный интерфейс OData" yoqiladi. Server to'g'ridan-to'g'ri o'qiydi.
 2) COM (OData bo'lmasa): ofisdagi PC agent V83.COMConnector orqali 1C so'rov tilida
    (ВЫБРАТЬ ...) ma'lumot oladi va serverga yuboradi.

Obyekt nomlari konfiguratsiyaga bog'liq ("Управление торговлей 11" uchun standart nomlar
quyida). Sizning bazangizda boshqacha bo'lsa — onec_mapping.json faylida o'zgartiring.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from .. import db
from ..config import settings
from ..pc_hub import hub

MAPPING_FILE = Path(__file__).resolve().parent.parent.parent / "onec_mapping.json"
DEFAULT_MAPPING = {
    "products": "Catalog_Номенклатура",
    "clients": "Catalog_Партнеры",
    "sales": "Document_РеализацияТоваровУслуг",
    "sales_items": "Document_РеализацияТоваровУслуг_Товары",
    "payments": "Document_ПриходныйКассовыйОрдер",
    "stock_balance": "AccumulationRegister_ТоварыНаСкладах/Balance",
    "fields": {
        "code": "Code", "name": "Description", "doc_no": "Number", "date": "Date", "posted": "Posted",
        "total": "СуммаДокумента", "client": "Партнер_Key", "manager": "Менеджер_Key",
        "item_product": "Номенклатура_Key", "item_qty": "Количество", "item_price": "Цена",
        "item_sum": "Сумма", "pay_sum": "СуммаДокумента", "stock_product": "Номенклатура_Key",
        "stock_qty": "ВНаличииBalance",
    },
}

# PC agent (COM) uchun 1C so'rovlari — "Управление торговлей 11" uchun namuna
COM_QUERIES = {
    "sales": """ВЫБРАТЬ Р.Номер КАК doc_no, Р.Дата КАК date, Р.Партнер.Наименование КАК client,
        Р.Менеджер.Наименование КАК manager, Р.СуммаДокумента КАК total, Р.Проведен КАК posted
        ИЗ Документ.РеализацияТоваровУслуг КАК Р ГДЕ Р.Дата МЕЖДУ &Нач И &Кон""",
    "sales_items": """ВЫБРАТЬ Т.Ссылка.Номер КАК doc_no, Т.Номенклатура.Код КАК code, Т.Количество КАК qty,
        Т.Цена КАК price, Т.Сумма КАК sum ИЗ Документ.РеализацияТоваровУслуг.Товары КАК Т
        ГДЕ Т.Ссылка.Дата МЕЖДУ &Нач И &Кон""",
    "stock": """ВЫБРАТЬ О.Номенклатура.Код КАК code, О.Номенклатура.Наименование КАК name,
        О.ВНаличииОстаток КАК stock ИЗ РегистрНакопления.ТоварыНаСкладах.Остатки КАК О""",
    "payments": """ВЫБРАТЬ П.Номер КАК doc_no, П.Дата КАК date, П.Контрагент.Наименование КАК client,
        П.СуммаДокумента КАК amount ИЗ Документ.ПриходныйКассовыйОрдер КАК П ГДЕ П.Дата МЕЖДУ &Нач И &Кон""",
}


def mapping() -> dict:
    if MAPPING_FILE.exists():
        return json.loads(MAPPING_FILE.read_text(encoding="utf-8"))
    return DEFAULT_MAPPING


class ODataClient:
    # sozlama ilovadan o'zgarishi mumkin (ulanish.apply) — har safar settings dan o'qiladi
    @property
    def base(self) -> str:
        return (settings.onec_odata_url or "").rstrip("/")

    @property
    def auth(self) -> tuple:
        return (settings.onec_user or "", settings.onec_password or "")

    @property
    def enabled(self) -> bool:
        return bool(self.base)

    async def get(self, entity: str, filter_: str | None = None, select: str | None = None, top: int | None = None):
        params = {"$format": "json"}
        if filter_:
            params["$filter"] = filter_
        if select:
            params["$select"] = select
        if top:
            params["$top"] = str(top)
        async with httpx.AsyncClient(auth=self.auth, timeout=120, follow_redirects=True) as c:
            r = await c.get(f"{self.base}/{entity}", params=params)
            r.raise_for_status()
            return r.json().get("value", [])


odata = ODataClient()


def _upsert_client(name: str) -> int:
    r = db.q1("SELECT id FROM clients WHERE name=?", (name,))
    return r["id"] if r else db.ex("INSERT INTO clients(name, ext_id) VALUES (?,?)", (name, "1C:" + name))


def _employee_by_onec(name: str | None):
    if not name:
        return None
    r = db.q1("SELECT id FROM employees WHERE onec_name=? OR name=?", (name, name))
    return r["id"] if r else None


async def sync_via_com(days: int = 2) -> dict:
    """PC agent orqali oxirgi N kun savdosini va qoldiqlarni oladi."""
    end = db.local_now()
    start = (end - timedelta(days=days)).replace(hour=0, minute=0, second=0)
    p = {"Нач": start.strftime("%Y-%m-%dT%H:%M:%S"), "Кон": end.strftime("%Y-%m-%dT%H:%M:%S")}
    stats = {}
    res = await hub.call("onec_query", {"query": COM_QUERIES["sales"], "params": p}, timeout=180)
    if not res["ok"]:
        return {"ok": False, "error": res["error"]}
    with db.tx() as c:
        for r in res["data"]:
            cid = _upsert_client(r["client"] or "Noma'lum")
            c.execute("""INSERT INTO sales(doc_no,date,client_id,manager_id,total,posted,source) VALUES (?,?,?,?,?,?, '1C')
                         ON CONFLICT(doc_no,source) DO UPDATE SET total=excluded.total, posted=excluded.posted""",
                      (r["doc_no"], r["date"].replace("T", " "), cid, _employee_by_onec(r.get("manager")),
                       r["total"], 1 if r.get("posted") else 0))
    stats["sales"] = len(res["data"])
    items = await hub.call("onec_query", {"query": COM_QUERIES["sales_items"], "params": p}, timeout=180)
    if items["ok"]:
        with db.tx() as c:
            docs = {r["doc_no"] for r in items["data"]}
            for d in docs:
                c.execute("DELETE FROM sale_items WHERE sale_id=(SELECT id FROM sales WHERE doc_no=? AND source='1C')", (d,))
            for r in items["data"]:
                cost = (db.q1("SELECT cost_price FROM products WHERE code=?", (r["code"],)) or {}).get("cost_price", 0)
                c.execute("""INSERT INTO sale_items SELECT id, ?, ?, ?, ? FROM sales WHERE doc_no=? AND source='1C'""",
                          (r["code"], r["qty"], r["price"], cost, r["doc_no"]))
            c.execute("""UPDATE sales SET cost_total=(SELECT COALESCE(SUM(qty*cost),0) FROM sale_items WHERE sale_id=sales.id)
                         WHERE source='1C' AND date>=?""", (start.strftime("%Y-%m-%d"),))
        stats["items"] = len(items["data"])
    stock = await hub.call("onec_query", {"query": COM_QUERIES["stock"]}, timeout=300)
    if stock["ok"]:
        with db.tx() as c:
            for r in stock["data"]:
                c.execute("""INSERT INTO products(code,name,stock,source,updated_at) VALUES (?,?,?,'1C',?)
                             ON CONFLICT(code) DO UPDATE SET stock=excluded.stock, updated_at=excluded.updated_at""",
                          (r["code"], r["name"], r["stock"], db.now()))
        stats["stock"] = len(stock["data"])
    return {"ok": True, "via": "COM", **stats}


async def sync_via_odata(days: int = 2) -> dict:
    m = mapping()
    f = m["fields"]
    since = (db.local_now() - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00")
    docs = await odata.get(m["sales"], filter_=f"{f['date']} ge datetime'{since}'")
    with db.tx() as c:
        for d in docs:
            c.execute("""INSERT INTO sales(doc_no,date,total,posted,source) VALUES (?,?,?,?, '1C')
                         ON CONFLICT(doc_no,source) DO UPDATE SET total=excluded.total, posted=excluded.posted""",
                      (d.get(f["doc_no"]), str(d.get(f["date"], "")).replace("T", " "),
                       d.get(f["total"], 0), 1 if d.get(f["posted"]) else 0))
    stock = await odata.get(m["stock_balance"])
    return {"ok": True, "via": "OData", "sales": len(docs), "stock_rows": len(stock)}


async def sync(days: int = 2) -> dict:
    try:
        if odata.enabled:
            r = await sync_via_odata(days)
        elif hub.online:
            r = await sync_via_com(days)
        else:
            return {"ok": False, "error": "1C ga ulanish sozlanmagan (OData yo'q, PC agent ham ulanmagan)"}
        db.kv_set("last_sync_1c", {"at": db.now(), **r})
        db.kv_set("last_sync", {"source": "1C", "at": db.now()})
        return r
    except Exception as e:  # noqa
        return {"ok": False, "error": f"1C sinxronizatsiya xatosi: {e}"}


async def live_query(query: str, params: dict | None = None) -> dict:
    """Agent uchun: 1C so'rov tilida maxsus (faqat O'QISH) so'rov."""
    up = query.upper()
    for bad in ("УДАЛИТЬ", "ЗАПИСАТЬ", "DELETE", "UPDATE", "INSERT", "DROP"):
        if bad in up:
            return {"ok": False, "error": "Faqat o'qish (ВЫБРАТЬ) so'rovlariga ruxsat bor"}
    return await hub.call("onec_query", {"query": query, "params": params or {}}, timeout=180)


async def reconcile(date: str | None = None) -> dict:
    """Pilot tekshiruvi: MUDIR bazasidagi va 1C dagi kunlik savdo summasini solishtiradi."""
    day = datetime.fromisoformat(date) if date else (db.local_now() - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    d0, d1 = day.strftime("%Y-%m-%d"), (day + timedelta(days=1)).strftime("%Y-%m-%d")
    local = db.q1("""SELECT COUNT(*) docs, COALESCE(SUM(total),0) total FROM sales
                     WHERE source='1C' AND posted=1 AND date>=? AND date<?""", (d0, d1))
    remote = None
    try:
        if odata.enabled:
            m = mapping(); f = m["fields"]
            rows = await odata.get(m["sales"], filter_=f"{f['date']} ge datetime'{d0}T00:00:00' and "
                                                         f"{f['date']} lt datetime'{d1}T00:00:00' and {f['posted']} eq true",
                                   select=f["total"])
            remote = {"docs": len(rows), "total": sum(float(r.get(f["total"]) or 0) for r in rows)}
        elif hub.online:
            q = """ВЫБРАТЬ КОЛИЧЕСТВО(Р.Ссылка) КАК docs, ЕСТЬNULL(СУММА(Р.СуммаДокумента), 0) КАК total
                   ИЗ Документ.РеализацияТоваровУслуг КАК Р ГДЕ Р.Проведен И Р.Дата >= &Нач И Р.Дата < &Кон"""
            res = await hub.call("onec_query", {"query": q, "params": {"Нач": d0 + "T00:00:00", "Кон": d1 + "T00:00:00"}})
            if res["ok"] and res["data"]:
                remote = {"docs": int(res["data"][0]["docs"]), "total": float(res["data"][0]["total"])}
            elif not res["ok"]:
                return {"ok": False, "error": res["error"]}
    except Exception as e:  # noqa
        return {"ok": False, "error": f"1C dan o'qib bo'lmadi: {e}"}
    if remote is None:
        return {"ok": False, "sana": d0, "aqlon": local,
                "error": "1C ga ulanish yo'q (OData sozlanmagan, PC agent ham ulanmagan) — solishtirib bo'lmaydi"}
    diff = local["total"] - remote["total"]
    ok = abs(diff) <= max(1000, remote["total"] * 0.001) and local["docs"] == remote["docs"]
    out = {"ok": True, "sana": d0, "aqlon": local, "1c": remote, "farq_summa": diff,
           "farq_hujjat": local["docs"] - remote["docs"], "mos": ok,
           "xulosa": "Raqamlar mos ✅" if ok else "Farq bor ⚠️ — sinxronizatsiya yoki hujjat moslamasini tekshiring"}
    hist = db.kv_get("reconcile_history", []) or []
    hist = [h for h in hist if h.get("sana") != d0][-29:] + [{"sana": d0, "mos": ok, "farq": diff}]
    db.kv_set("reconcile_history", hist)
    return out
