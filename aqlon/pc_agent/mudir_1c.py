"""MUDIR ofis qismi: 1C (COM, faqat o'qish), KSB eksport fayllari va 1C hodisalari (events papkasi).

mudir_agent.py dan chaqiriladi. config.json da "onec" (connection_string), "ksb_export_dir", "events_dir" bo'lsagina ishlaydi.
"""
import asyncio
import csv
import glob
import io
import json
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

log = logging.getLogger("mudir-1c")
CFG: dict = {}
BASE = Path(".")
ACTIONS = ("onec_query", "onec_report", "ksb_read_exports")


def init(cfg: dict, base: Path):
    global CFG, BASE
    CFG, BASE = cfg, base


def enabled() -> bool:
    return bool((CFG.get("onec") or {}).get("connection_string") or CFG.get("ksb_export_dir") or CFG.get("events_dir"))


# ------------------------------------------------------------------ 1C (COM)
_onec = None


def onec_conn():
    global _onec
    if _onec is None:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        connector = win32com.client.Dispatch((CFG.get("onec") or {}).get("com_progid", "V83.COMConnector"))
        cs = (CFG.get("onec") or {}).get("connection_string")
        if not cs:
            raise RuntimeError("1C ulanmagan: config.json -> onec.connection_string (MUDIR Sozlamalar → Ulanishlar → Ofis kompyuteri)")
        _onec = connector.Connect(cs)
        log.info("1C ga ulandi")
    return _onec


def _val(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if hasattr(v, "year") and hasattr(v, "month"):
        return datetime(v.year, v.month, v.day, getattr(v, "hour", 0), getattr(v, "minute", 0),
                        getattr(v, "second", 0)).strftime("%Y-%m-%dT%H:%M:%S")
    return str(v)


def onec_query(query: str, params: dict | None = None, limit: int = 50000):
    global _onec
    try:
        c = onec_conn()
        q = c.NewObject("Запрос")
        q.Text = query
        for k, v in (params or {}).items():
            if isinstance(v, str) and len(v) >= 10 and v[4] == "-":
                v = datetime.fromisoformat(v)
            q.SetParameter(k, v)
        table = q.Execute().Unload()
        cols = [table.Columns.Get(i).Name for i in range(table.Columns.Count())]
        rows = []
        for i in range(min(table.Count(), limit)):
            row = table.Get(i)
            rows.append({col: _val(row.Get(j)) for j, col in enumerate(cols)})
        return rows
    except Exception:
        _onec = None  # keyingi safar qayta ulanadi
        raise


ONEC_REPORTS = {
    "sales": ("""ВЫБРАТЬ Р.Номер КАК doc_no, Р.Дата КАК date, Р.Партнер.Наименование КАК client,
                 Р.СуммаДокумента КАК total ИЗ Документ.РеализацияТоваровУслуг КАК Р
                 ГДЕ Р.Дата >= НАЧАЛОПЕРИОДА(&Сегодня, ДЕНЬ) И Р.Проведен""", True),
    "stock": ("""ВЫБРАТЬ ПЕРВЫЕ 500 О.Номенклатура.Код КАК code, О.Номенклатура.Наименование КАК name,
                 О.ВНаличииОстаток КАК stock ИЗ РегистрНакопления.ТоварыНаСкладах.Остатки КАК О
                 УПОРЯДОЧИТЬ ПО О.ВНаличииОстаток""", False),
    "debts": ("""ВЫБРАТЬ ПЕРВЫЕ 50 Д.Партнер.Наименование КАК client, Д.СуммаОстаток КАК debt
                 ИЗ РегистрНакопления.РасчетыСКлиентами.Остатки КАК Д УПОРЯДОЧИТЬ ПО Д.СуммаОстаток УБЫВ""", False),
}


# ------------------------------------------------------------------ KSB eksport
def ksb_read_exports(aliases: dict):
    folder = CFG.get("ksb_export_dir")
    if not folder or not os.path.isdir(folder):
        raise FileNotFoundError("config.json -> ksb_export_dir papkasi topilmadi")
    out = {"sales": [], "stock": [], "files": []}
    done = BASE / "ksb_done"
    done.mkdir(exist_ok=True)
    for f in sorted(glob.glob(os.path.join(folder, "*.*"))):
        ext = f.lower().rsplit(".", 1)[-1]
        if ext not in ("xlsx", "csv"):
            continue
        rows = _read_table(f, ext)
        if not rows:
            continue
        header = [str(h or "").strip().lower() for h in rows[0]]
        colmap = {}
        for key, names in aliases.items():
            for i, h in enumerate(header):
                if any(n in h for n in names):
                    colmap.setdefault(key, i)
        kind = "stock" if "stock" in colmap and "doc_no" not in colmap else "sales"
        for r in rows[1:]:
            item = {k: (r[i] if i < len(r) else None) for k, i in colmap.items()}
            if any(v not in (None, "") for v in item.values()):
                out[kind].append({k: _val(v) for k, v in item.items()})
        out["files"].append(os.path.basename(f))
        shutil.move(f, done / os.path.basename(f))   # qayta o'qilmasligi uchun
    return out


def _read_table(f, ext):
    if ext == "csv":
        raw = open(f, "rb").read()
        text = raw.decode("utf-8-sig", errors="ignore") if raw[:3] == b"\xef\xbb\xbf" else raw.decode("cp1251", errors="ignore")
        return list(csv.reader(io.StringIO(text), delimiter=";" if text.count(";") > text.count(",") else ","))
    import openpyxl
    ws = openpyxl.load_workbook(f, read_only=True, data_only=True).active
    return [list(r) for r in ws.iter_rows(values_only=True)]


def handle(action: str, p: dict):
    if action == "onec_query":
        return onec_query(p["query"], p.get("params"))
    if action == "onec_report":
        q, needs_today = ONEC_REPORTS[p.get("report", "sales")]
        return onec_query(q, {"Сегодня": datetime.now()} if needs_today else {})
    if action == "ksb_read_exports":
        return ksb_read_exports(p.get("aliases", {}))
    raise ValueError(f"Noma'lum amal: {action}")


async def watch_events(ws):
    """1C kengaytmasi har o'tkazilgan Реализация uchun events papkasiga JSON yozadi (docs/1C_kengaytma.bsl)."""
    if not CFG.get("events_dir"):
        return
    folder = Path(CFG["events_dir"])
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        for f in sorted(folder.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8-sig"))
                await ws.send(json.dumps({"type": "event", "data": data}, ensure_ascii=False))
                f.unlink()
            except Exception as e:  # noqa
                log.warning("event xato %s: %s", f.name, e)
        await asyncio.sleep(3)
