"""MUDIR PC Agent — ofisdagi Windows kompyuterda (1C va KSB o'rnatilgan) ishlaydi.

Vazifasi:
  * Serverga xavfsiz WebSocket orqali ulanadi (routerda port ochish kerak emas)
  * 1C dan COM (V83.COMConnector) orqali ma'lumot oladi — faqat o'qish
  * KSB eksport fayllarini (Excel/CSV) o'qiydi
  * Boshliq buyrug'i bilan: skrinshot, dastur/sayt ochish, fayl topish, chop etish
  * 1C da hujjat o'tkazilganda (events papkasi) serverga xabar beradi -> omborchiga avtomatik vazifa

Ishga tushirish:  python aqlon_pc_agent.py      (yoki install.bat — avtomatik ishga tushishga qo'shadi)
"""
import asyncio
import base64
import csv
import glob
import io
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

import websockets

BASE = Path(__file__).resolve().parent
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(BASE / "agent.log", encoding="utf-8"), logging.StreamHandler()])
log = logging.getLogger("aqlon-pc")


def _allowed_path(p: str) -> Path:
    path = Path(p).expanduser().resolve()
    for root in CFG.get("allowed_dirs", []):
        try:
            path.relative_to(Path(root).resolve())
            return path
        except ValueError:
            continue
    raise PermissionError(f"Bu papkaga ruxsat yo'q: {path}. config.json -> allowed_dirs ga qo'shing")


# ------------------------------------------------------------------ 1C (COM)
_onec = None


def onec_conn():
    global _onec
    if _onec is None:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        connector = win32com.client.Dispatch(CFG["onec"].get("com_progid", "V83.COMConnector"))
        _onec = connector.Connect(CFG["onec"]["connection_string"])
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


# ------------------------------------------------------------------ Kompyuter amallari
def screenshot(max_width: int = 1600):
    import mss
    from PIL import Image
    with mss.mss() as s:
        shot = s.grab(s.monitors[0])
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    if img.width > max_width:
        img = img.resize((max_width, int(img.height * max_width / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return {"image_b64": base64.b64encode(buf.getvalue()).decode(), "mime": "image/jpeg", "size": img.size}


def system_info():
    import psutil
    procs = sorted({p.info["name"] for p in psutil.process_iter(["name"]) if p.info["name"]})
    return {"host": platform.node(), "os": platform.platform(), "cpu_%": psutil.cpu_percent(1),
            "ram_%": psutil.virtual_memory().percent,
            "disk_free_gb": round(psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\").free / 1e9, 1),
            "onec_running": any("1cv8" in p.lower() for p in procs), "processes": procs[:150]}


def open_app(name: str):
    apps = CFG.get("apps", {})
    target = apps.get(name.lower(), name)
    os.startfile(target)  # noqa
    return {"opened": target}


def list_files(path: str):
    p = _allowed_path(path)
    return [{"name": x.name, "dir": x.is_dir(), "size": x.stat().st_size,
             "modified": datetime.fromtimestamp(x.stat().st_mtime).strftime("%Y-%m-%d %H:%M")} for x in p.iterdir()][:300]


def find_files(pattern: str):
    res = []
    for root in CFG.get("allowed_dirs", []):
        res += glob.glob(os.path.join(root, "**", pattern), recursive=True)[:100]
    return res[:200]


def read_file(path: str):
    p = _allowed_path(path)
    if p.suffix.lower() in (".xlsx", ".csv"):
        return {"rows": _read_table(str(p), p.suffix.lower()[1:])[:300]}
    return {"text": p.read_text(encoding="utf-8", errors="ignore")[:20000]}


def run_command(cmd: str):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60, encoding="cp866", errors="ignore")
    return {"code": r.returncode, "out": r.stdout[-5000:], "err": r.stderr[-2000:]}


def gui(action: str, params: dict):
    import pyautogui
    if action == "type_text":
        pyautogui.write(params["text"], interval=0.02)
    elif action == "hotkey":
        pyautogui.hotkey(*params["keys"])
    elif action == "click":
        pyautogui.click(params["x"], params["y"])
    return {"done": action}


def handle(action: str, p: dict):
    if action == "onec_query":
        return onec_query(p["query"], p.get("params"))
    if action == "onec_report":
        q, needs_today = ONEC_REPORTS[p.get("report", "sales")]
        return onec_query(q, {"Сегодня": datetime.now()} if needs_today else {})
    if action == "ksb_read_exports":
        return ksb_read_exports(p.get("aliases", {}))
    if action == "screenshot":
        return screenshot()
    if action == "system_info":
        return system_info()
    if action == "open_app":
        return open_app(p["name"])
    if action == "open_url":
        webbrowser.open(p["url"])
        return {"opened": p["url"]}
    if action == "list_files":
        return list_files(p["path"])
    if action == "find_files":
        return find_files(p["pattern"])
    if action == "read_file":
        return read_file(p["path"])
    if action == "print_file":
        os.startfile(str(_allowed_path(p["path"])), "print")  # noqa
        return {"printing": p["path"]}
    if action == "run_command":
        if not CFG.get("allow_commands", False):
            raise PermissionError("Buyruq bajarish o'chirilgan (config.json -> allow_commands)")
        return run_command(p["cmd"])
    if action in ("type_text", "hotkey", "click"):
        return gui(action, p)
    if action == "ping":
        return "pong"
    raise ValueError(f"Noma'lum amal: {action}")


# ------------------------------------------------------------------ Hodisalar (1C dan)
async def watch_events(ws):
    """1C kengaytmasi har o'tkazilgan Реализация uchun events papkasiga JSON yozadi (docs/1C_kengaytma.bsl)."""
    folder = Path(CFG.get("events_dir", BASE / "events"))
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


async def main():
    url = f"{CFG['server_url']}?name={CFG.get('name', platform.node())}&secret={CFG['secret']}"
    while True:
        try:
            async with websockets.connect(url, max_size=50 * 1024 * 1024, ping_interval=25) as ws:
                log.info("Serverga ulandi: %s", CFG["server_url"])
                await ws.send(json.dumps({"type": "hello", "info": {"host": platform.node(), "py": sys.version[:6]}}))
                watcher = asyncio.create_task(watch_events(ws))
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("type") != "call":
                            continue
                        log.info("Buyruq: %s", msg["action"])
                        try:
                            data = await asyncio.to_thread(handle, msg["action"], msg.get("params") or {})
                            res = {"type": "result", "id": msg["id"], "ok": True, "data": data}
                        except Exception as e:  # noqa
                            res = {"type": "result", "id": msg["id"], "ok": False, "error": f"{type(e).__name__}: {e}"}
                        await ws.send(json.dumps(res, ensure_ascii=False, default=str))
                finally:
                    watcher.cancel()
        except Exception as e:  # noqa
            log.warning("Ulanish uzildi (%s). 10 soniyadan keyin qayta urinish...", e)
            await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
