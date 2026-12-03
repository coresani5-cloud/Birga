"""AQLon PC agent — ofis kompyuterida ishlaydi va serverga WebSocket orqali ulanadi.

Faqat oldindan belgilangan buyruqlarni bajaradi: ping, screenshot, status, list_dir, sync_1c, sync_ksb.
Ixtiyoriy buyruq (shell) bajarish imkoniyati YO'Q. Papkalar ro'yxatidan tashqariga chiqilmaydi.
1C ga faqat O'QISH uchun ulanadi (COM foydalanuvchisiga 1C da faqat o'qish huquqi berilishi shart).
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os
import platform
import sys
import time
from datetime import date, timedelta
from pathlib import Path, PureWindowsPath

import websockets

VERSIYA = "1.0"
BAZA = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
log = logging.getLogger("aqlon-agent")


def sozlamalar() -> dict:
    f = BAZA / "config.json"
    if not f.exists():
        raise SystemExit(f"config.json topilmadi: {f}\nconfig.example.json dan nusxa oling va to'ldiring.")
    c = json.loads(f.read_text(encoding="utf-8"))
    c.setdefault("papkalar", [])
    c.setdefault("ksb_papka", c["papkalar"][0] if c["papkalar"] else "")
    c.setdefault("onec", {})
    return c


def papka_ruxsat(yol: str, ruxsatlar: list[str]) -> bool:
    if not yol or ".." in yol.replace("\\", "/").split("/"):
        return False
    p = PureWindowsPath(yol) if os.name == "nt" or "\\" in yol else Path(yol)
    for r in ruxsatlar:
        rp = PureWindowsPath(r) if os.name == "nt" or "\\" in r else Path(r)
        a = [x.lower() for x in p.parts] if os.name == "nt" else list(p.parts)
        b = [x.lower() for x in rp.parts] if os.name == "nt" else list(rp.parts)
        if a[:len(b)] == b and b:
            return True
    return False


# ---------- buyruqlar ----------

def b_ping(cfg, msg):
    return {"pong": True, "vaqt": time.strftime("%Y-%m-%d %H:%M:%S")}


def b_status(cfg, msg):
    out = {"tizim": f"{platform.system()} {platform.release()}", "nomi": platform.node(), "versiya": VERSIYA}
    try:
        import shutil
        d = shutil.disk_usage(Path.home().anchor or "/")
        out["disk_bosh_gb"] = round(d.free / 1e9, 1)
    except Exception:
        pass
    return out


def b_screenshot(cfg, msg):
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=True)
    except Exception as e:
        raise RuntimeError(f"Ekran rasmini olib bo'lmadi: {e}")
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return {"mime": "image/jpeg", "image_b64": base64.b64encode(buf.getvalue()).decode()}


def b_list_dir(cfg, msg):
    yol = msg.get("path", "")
    if not papka_ruxsat(yol, cfg["papkalar"]):
        raise PermissionError("Bu papka ruxsat etilganlar ro'yxatida yo'q")
    p = Path(yol)
    return {"fayllar": sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())[:500]}


def b_sync_ksb(cfg, msg):
    papka = cfg.get("ksb_papka")
    if not papka or not papka_ruxsat(papka, cfg["papkalar"]):
        raise PermissionError("KSB papkasi sozlanmagan yoki ruxsat etilmagan")
    fayllar = sorted(Path(papka).glob("*.csv"), key=lambda f: f.stat().st_mtime, reverse=True)[:3]
    matnlar = []
    for f in fayllar:
        raw = f.read_bytes()
        for enc in ("utf-8-sig", "cp1251"):
            try:
                matnlar.append(raw.decode(enc))
                break
            except UnicodeDecodeError:
                continue
    # bir nechta faylni bitta CSV ga birlashtiramiz (sarlavha bir marta)
    if not matnlar:
        return {"csv": "", "fayllar": []}
    birinchi = matnlar[0].splitlines()
    qator = birinchi[:]
    for m in matnlar[1:]:
        qator += m.splitlines()[1:]
    return {"csv": "\n".join(qator), "fayllar": [f.name for f in fayllar]}


def b_sync_1c(cfg, msg):
    """1C 8.x ga COM (V83.COMConnector) orqali FAQAT O'QISH uchun ulanadi."""
    o = cfg.get("onec") or {}
    if not o.get("ulanish"):
        raise RuntimeError("config.json da onec.ulanish ko'rsatilmagan")
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        raise RuntimeError("pywin32 o'rnatilmagan (faqat Windows)")
    pythoncom.CoInitialize()
    try:
        conn = win32com.client.Dispatch(o.get("com_klass", "V83.COMConnector")).Connect(o["ulanish"])
        kunlar = int(o.get("kunlar", 3))
        dan = (date.today() - timedelta(days=kunlar)).strftime("%Y%m%d")
        q = conn.NewObject("Query")
        q.Text = (
            "ВЫБРАТЬ Р.Ссылка.Номер КАК Номер, Р.Ссылка.Дата КАК Дата, Р.Номенклатура.Код КАК Код, "
            "Р.Номенклатура.Наименование КАК Наим, Р.Количество КАК Кол, Р.Цена КАК Цена, Р.Сумма КАК Сумма, "
            "Р.Ссылка.Контрагент.Наименование КАК Клиент "
            "ИЗ Документ.РеализацияТоваровУслуг.Товары КАК Р "
            "ГДЕ Р.Ссылка.Проведен И Р.Ссылка.Дата >= &Дан")
        q.SetParameter("Дан", _sana_1c(conn, dan))
        sel = q.Execute().Select()
        savdo = []
        while sel.Next():
            d = str(sel.Дата)
            savdo.append({"hujjat": str(sel.Номер).strip(), "sana": d[:10], "vaqt": d[11:16],
                          "tovar_kod": str(sel.Код).strip(), "tovar_nomi": str(sel.Наим),
                          "miqdor": float(sel.Кол), "narx": float(sel.Цена), "summa": float(sel.Сумма),
                          "mijoz": str(sel.Клиент or "") or None})
        q2 = conn.NewObject("Query")
        q2.Text = ("ВЫБРАТЬ О.Номенклатура.Код КАК Код, О.Номенклатура.Наименование КАК Наим, "
                   "О.КоличествоОстаток КАК Ост ИЗ РегистрНакопления.ТоварыНаСкладах.Остатки КАК О")
        sel = q2.Execute().Select()
        qoldiq = []
        while sel.Next():
            qoldiq.append({"tovar_kod": str(sel.Код).strip(), "tovar_nomi": str(sel.Наим), "qoldiq": float(sel.Ост)})
        return {"savdo": savdo, "qoldiq": qoldiq}
    finally:
        pythoncom.CoUninitialize()


def _sana_1c(conn, yyyymmdd: str):
    import datetime as dt
    return dt.datetime.strptime(yyyymmdd, "%Y%m%d")


BUYRUQLAR = {"ping": b_ping, "status": b_status, "screenshot": b_screenshot, "list_dir": b_list_dir,
             "sync_ksb": b_sync_ksb, "sync_1c": b_sync_1c}


async def ishla(cfg: dict) -> None:
    url = cfg["server"].rstrip("/").replace("https://", "wss://").replace("http://", "ws://") + \
        "/ws/pc?token=" + cfg["token"]
    kutish = 3
    while True:
        try:
            async with websockets.connect(url, max_size=20 * 1024 * 1024, ping_interval=25) as ws:
                await ws.send(json.dumps({"type": "hello", "name": cfg.get("nomi") or platform.node(),
                                          "papkalar": cfg["papkalar"], "versiya": VERSIYA,
                                          "tizim": platform.system()}, ensure_ascii=False))
                log.info("Serverga ulandi")
                kutish = 3
                async for raw in ws:
                    msg = json.loads(raw)
                    fn = BUYRUQLAR.get(msg.get("type"))
                    try:
                        if not fn:
                            raise PermissionError("Noma'lum buyruq")
                        res = await asyncio.to_thread(fn, cfg, msg)
                        javob = {"id": msg.get("id"), "ok": True, **res}
                    except Exception as e:
                        log.warning("%s xatosi: %s", msg.get("type"), e)
                        javob = {"id": msg.get("id"), "ok": False, "xato": str(e)}
                    await ws.send(json.dumps(javob, ensure_ascii=False, default=str))
        except Exception as e:
            log.warning("Ulanish uzildi: %s — %s soniyadan keyin qayta urinish", e, kutish)
        await asyncio.sleep(kutish)
        kutish = min(kutish * 2, 60)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(BAZA / "aqlon-agent.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    asyncio.run(ishla(sozlamalar()))


if __name__ == "__main__":
    main()
