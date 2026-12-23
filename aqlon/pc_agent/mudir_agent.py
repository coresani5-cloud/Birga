"""MUDIR kompyuter agenti — ofis kompyuteri yoki boshliq noutbukida ishlaydi (Windows, macOS, Linux).

Ofis kompyuterida config.json da 1C/KSB bo'lsa (Sozlamalar → Ulanishlar → Ofis kompyuteri) — 1C dan o'qish, KSB eksport
fayllari va 1C hodisalari ham shu dastur orqali (mudir_1c.py).

Vazifasi:
  * Serverga xavfsiz WebSocket orqali ulanadi (routerda port ochish kerak emas)
  * Egasi buyrug'i bilan: ekran rasmi, ekran videosi (record_screen), jonli kuzatish, veb-kamera (camera_photo/camera_record), tizim holati, dastur/sayt ochish, ruxsat berilgan papkalarda fayl topish va o'qish,
    ovoz balandligi, bufer (clipboard), bildirishnoma, ekranni qulflash, o'chirish
  * Xavfli amallar (o'chirish, qulflash, buyruq, klaviatura/sichqoncha) server tomonida egasidan tasdiq so'ralgandan keyin keladi

Ovoz: noutbuk yonida "MUDIR, YouTube'ga kir, ... kanalining oxirgi videosini och" deyilsa — ilovani ochmasdan bajaradi
(SpeechRecognition + PyAudio; o'chirish: config.json da "ovoz": false yoki --no-voice).

Ishga tushirish:  python mudir_agent.py   (Windows: install.bat, macOS/Linux: install.sh — avtomatik ishga tushishga qo'shadi)
"""
import asyncio
import base64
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

DEFAULT_SERVER = "https://mudir-5sth.onrender.com"
FROZEN = getattr(sys, "frozen", False)          # MUDIR.exe (PyInstaller) sifatida ishlayapti
if sys.stdout is None:                          # oynasiz .exe da print() xato bermasin
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _base() -> Path:
    if not FROZEN:
        return Path(__file__).resolve().parent
    base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "MUDIR"
    base.mkdir(parents=True, exist_ok=True)
    cfg_file = base / "config.json"
    if not cfg_file.exists():
        cfg = json.loads((Path(getattr(sys, "_MEIPASS", base)) / "app_config.json").read_text(encoding="utf-8"))
        # Ofis kompyuteri: Sozlamalarda yuklab olingan config.json (1C, KSB) MUDIR.exe yonida yoki eski agent papkasida bo'lsa —
        # ulanish kaliti va 1C sozlamalari o'shandan olinadi (qayta ulash shart emas)
        for old in (Path(sys.executable).resolve().parent / "config.json", Path.home() / "mudir_pc_agent" / "config.json",
                    Path.home() / "mudir_agent" / "config.json"):
            try:
                o = json.loads(old.read_text(encoding="utf-8-sig"))
            except Exception:  # noqa
                continue
            if o.get("secret") and "ozgartiring" not in o["secret"]:
                cfg.update({k: o[k] for k in ("server_url", "secret", "name", "onec", "ksb_export_dir", "events_dir",
                                              "allowed_dirs", "apps") if o.get(k)})
                if o.get("onec") or o.get("ksb_export_dir"):
                    cfg["turi"] = "kompyuter"
                break
        if "SIZNING" in cfg.get("server_url", "SIZNING"):
            cfg["server_url"] = DEFAULT_SERVER
        cfg_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return base


BASE = _base()
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
OS = platform.system()          # Windows | Darwin | Linux
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(BASE / "agent.log", encoding="utf-8"), logging.StreamHandler()])
TURI = CFG.get("turi") or "noutbuk"
log = logging.getLogger("mudir-pc")


def _version() -> str:
    try:
        import mudir_versiya                      # yig'ishda yoziladi (GitHub Actions run raqami)
        return str(mudir_versiya.VERSION)
    except Exception:  # noqa
        pass
    for d in (Path(getattr(sys, "_MEIPASS", "")), Path(__file__).resolve().parent):
        try:
            return (d / "versiya.txt").read_text(encoding="utf-8").strip() or "dev"
        except Exception:  # noqa
            continue
    return "dev"


VERSION = _version()
UPDATE_URL = "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest/MUDIR.exe"

import mudir_1c  # noqa: E402
import mudir_cctv  # noqa: E402

mudir_1c.init(CFG, BASE)


def _roots() -> list[Path]:
    return [Path(r).expanduser().resolve() for r in CFG.get("allowed_dirs", [])]


def _allowed_path(p: str) -> Path:
    path = Path(p).expanduser().resolve()
    for root in _roots():
        try:
            path.relative_to(root)
            return path
        except ValueError:
            continue
    raise PermissionError(f"Bu papkaga ruxsat yo'q: {path}. config.json -> allowed_dirs ga qo'shing")


def _run(cmd: list[str], timeout: int = 20) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "xato").strip()[:500])
    return r.stdout.strip()


# ------------------------------------------------------------------ amallar
def _cursor_pos():
    """Sichqoncha joyi (ekran pikselida) — faqat Windows."""
    if OS != "Windows":
        return None
    try:
        import ctypes

        class PT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        p = PT()
        return (p.x, p.y) if ctypes.windll.user32.GetCursorPos(ctypes.byref(p)) else None
    except Exception:  # noqa
        return None


def _draw_cursor(img, x: float, y: float, scale: float = 1.0):
    """Kadrga sichqoncha ko'rsatkichini (oq strelka, qora chegara) chizadi — mss ko'rsatkichni rasmga olmaydi."""
    from PIL import ImageDraw
    k = max(0.8, scale)
    pts = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
    poly = [(x + px * k, y + py * k) for px, py in pts]
    d = ImageDraw.Draw(img)
    d.polygon(poly, fill=(255, 255, 255), outline=(0, 0, 0))
    d.line(poly + [poly[0]], fill=(0, 0, 0), width=1)


def _grab(sct, max_width: int, quality: int) -> tuple[bytes, tuple]:
    from PIL import Image
    mon = sct.monitors[0]
    shot = sct.grab(mon)
    img = Image.frombytes("RGB", shot.size, shot.rgb)
    cur = _cursor_pos()
    if cur:
        _draw_cursor(img, cur[0] - mon["left"], cur[1] - mon["top"], img.width / 1600)
    if img.width > max_width:
        img = img.resize((max_width, int(img.height * max_width / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), img.size


def _locked() -> bool:
    """Windows qulflanganmi (yoki kirish/UAC oynasi) — u holda ekranni rasmga olib bo'lmaydi."""
    if OS != "Windows":
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
        h = u.OpenInputDesktop(0, False, 0x0100)          # DESKTOP_SWITCHDESKTOP
        if not h:
            return True
        ok = u.SwitchDesktop(h)
        u.CloseDesktop(h)
        return not ok
    except Exception:  # noqa
        return False


def screenshot(max_width: int = 1600, quality: int = 70):
    import mss
    max_width, quality = max(320, min(int(max_width), 3840)), max(20, min(int(quality), 95))
    try:
        with mss.mss() as s:
            data, size = _grab(s, max_width, quality)
    except Exception as e:  # noqa
        if _locked():
            raise RuntimeError("ekran qulflangan — kompyuterda qulfni oching") from e
        from PIL import ImageGrab                         # zaxira usul
        img = ImageGrab.grab(all_screens=True).convert("RGB")
        if img.width > max_width:
            img = img.resize((max_width, int(img.height * max_width / img.width)))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        data, size = buf.getvalue(), img.size
    return {"image_b64": base64.b64encode(data).decode(), "mime": "image/jpeg", "size": size}


def record_screen(seconds: int = 15, fps: int = 5, max_width: int = 1100):
    """Ekranni videoga yozish uchun kadrlar (server MP4 ga yig'adi). Hajm ~9 MB dan oshsa kadrlar siyraklashtiriladi."""
    import time

    import mss
    seconds, fps = max(1, min(int(seconds), 120)), max(1, min(int(fps), 10))
    frames, budget = [], 9 * 1024 * 1024
    step, end = 1.0 / fps, time.monotonic() + seconds
    with mss.mss() as s:
        while time.monotonic() < end:
            t0 = time.monotonic()
            data, _ = _grab(s, max_width, 45)
            frames.append(data)
            if sum(map(len, frames)) > budget:          # juda katta — har ikkinchi kadr tashlanadi, tezlik yarmiga
                frames = frames[::2]
                step *= 2
            time.sleep(max(0.0, step - (time.monotonic() - t0)))
    return {"frames": [base64.b64encode(f).decode() for f in frames], "sekund": seconds}


# ------------------------------------------------------------------ kompyuter kamerasi (veb-kamera)
import threading  # noqa: E402

_CAM = {"cap": None, "idx": None, "last": 0.0, "lock": threading.Lock()}


def _cv2():
    try:
        import cv2
        return cv2
    except ImportError:
        raise RuntimeError("Bu MUDIR versiyasida kamera moduli yo'q — MUDIR o'zi yangilanadi (yoki Qurilmalar → ⬆️ Yangilash)")


def _cam_open(idx: int):
    cv2 = _cv2()
    if _CAM["cap"] is not None and _CAM["idx"] == idx and _CAM["cap"].isOpened():
        return _CAM["cap"]
    _cam_close()
    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY] if OS == "Windows" else [cv2.CAP_ANY]
    for be in backends:
        cap = cv2.VideoCapture(idx, be)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            for _ in range(5):                 # birinchi kadrlar qorong'i bo'ladi (avto-yorug'lik)
                cap.read()
            _CAM.update(cap=cap, idx=idx)
            threading.Thread(target=_cam_idle, daemon=True).start()
            return cap
        cap.release()
    raise RuntimeError("Kamera topilmadi yoki band (boshqa dastur ishlatayotgan bo'lishi mumkin). "
                       "Windows: Sozlamalar → Maxfiylik → Kamera → ilovalarga ruxsat bering")


def _cam_close():
    if _CAM["cap"] is not None:
        try:
            _CAM["cap"].release()
        except Exception:  # noqa
            pass
    _CAM.update(cap=None, idx=None)


def _cam_idle():
    """Jonli kuzatish to'xtagach kamera 15 soniyada o'zi yopiladi (chiroq o'chadi)."""
    import time
    while _CAM["cap"] is not None:
        time.sleep(3)
        with _CAM["lock"]:
            if _CAM["cap"] is not None and time.time() - _CAM["last"] > 15:
                _cam_close()
                return


def _cam_jpeg(frame, max_width: int, quality: int) -> bytes:
    cv2 = _cv2()
    h, w = frame.shape[:2]
    if w > max_width:
        frame = cv2.resize(frame, (max_width, int(h * max_width / w)))
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Kadr kodlanmadi")
    return buf.tobytes()


def camera_photo(idx: int = 0, max_width: int = 1280, quality: int = 80):
    import time
    with _CAM["lock"]:
        cap = _cam_open(int(idx))
        ok, frame = cap.read()
        _CAM["last"] = time.time()
        if not ok or frame is None:
            _cam_close()
            raise RuntimeError("Kameradan kadr olinmadi")
        data = _cam_jpeg(frame, max(240, min(int(max_width), 1920)), max(20, min(int(quality), 95)))
    return {"image_b64": base64.b64encode(data).decode(), "mime": "image/jpeg", "manba": "kamera"}


def camera_record(seconds: int = 15, fps: int = 10, idx: int = 0, max_width: int = 960):
    """Kamera videosi uchun kadrlar (server MP4 ga yig'adi), ~9 MB dan oshsa siyraklashtiriladi."""
    import time
    seconds, fps = max(1, min(int(seconds), 120)), max(1, min(int(fps), 15))
    frames, budget, step = [], 9 * 1024 * 1024, 1.0 / fps
    with _CAM["lock"]:
        cap = _cam_open(int(idx))
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            t0 = time.monotonic()
            ok, frame = cap.read()
            if ok and frame is not None:
                frames.append(_cam_jpeg(frame, max_width, 55))
                if sum(map(len, frames)) > budget:
                    frames, step = frames[::2], step * 2
            time.sleep(max(0.0, step - (time.monotonic() - t0)))
        _CAM["last"] = time.time()
    if not frames:
        raise RuntimeError("Kameradan kadr olinmadi")
    return {"frames": [base64.b64encode(f).decode() for f in frames], "sekund": seconds}


def cameras():
    """Ulangan kameralar ro'yxati (0, 1, 2 ...)."""
    cv2 = _cv2()
    found = []
    with _CAM["lock"]:
        _cam_close()
        for i in range(4):
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW if OS == "Windows" else cv2.CAP_ANY)
            if cap.isOpened():
                found.append(i)
            cap.release()
    return {"kameralar": found}


def system_info():
    import psutil
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\" if OS == "Windows" else "/")
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    top = sorted(psutil.process_iter(["name", "memory_percent"]), key=lambda p: p.info.get("memory_percent") or 0,
                 reverse=True)[:12]
    return {"host": platform.node(), "os": platform.platform(), "cpu_%": psutil.cpu_percent(1),
            "ram_%": psutil.virtual_memory().percent, "disk_free_gb": round(disk.free / 1e9, 1),
            "batareya_%": round(bat.percent) if bat else None, "quvvatda": bool(bat.power_plugged) if bat else None,
            "yoqilgan": datetime.fromtimestamp(psutil.boot_time()).strftime("%Y-%m-%d %H:%M"),
            "eng_kop_xotira": [p.info["name"] for p in top if p.info.get("name")]}


def open_target(target: str):
    if OS == "Windows":
        os.startfile(target)  # noqa
    elif OS == "Darwin":
        subprocess.Popen(["open", "-a", target] if not os.path.exists(target) else ["open", target])
    else:
        subprocess.Popen([target] if shutil.which(target) else ["xdg-open", target])
    return {"opened": target}


def open_app(name: str):
    return open_target(CFG.get("apps", {}).get(name.lower(), name))


def list_files(path: str):
    p = _allowed_path(path)
    return [{"name": x.name, "dir": x.is_dir(), "size": x.stat().st_size,
             "modified": datetime.fromtimestamp(x.stat().st_mtime).strftime("%Y-%m-%d %H:%M")} for x in p.iterdir()][:300]


def find_files(pattern: str):
    res = []
    for root in _roots():
        res += glob.glob(os.path.join(str(root), "**", pattern), recursive=True)[:100]
    return res[:200]


def read_file(path: str):
    p = _allowed_path(path)
    if p.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        ws = load_workbook(p, read_only=True, data_only=True).active
        return {"rows": [list(r) for r in ws.iter_rows(values_only=True)][:300]}
    return {"text": p.read_text(encoding="utf-8", errors="ignore")[:20000]}


def volume(level: int):
    level = max(0, min(100, int(level)))
    if OS == "Darwin":
        _run(["osascript", "-e", f"set volume output volume {level}"])
    elif OS == "Linux":
        _run(["amixer", "-D", "pulse", "sset", "Master", f"{level}%"])
    else:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        dev = AudioUtilities.GetSpeakers()
        vol = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))
        vol.SetMasterVolumeLevelScalar(level / 100, None)
    return {"volume": level}


def clipboard(text: str | None = None):
    import pyperclip
    if text is None:
        return {"text": (pyperclip.paste() or "")[:5000]}
    pyperclip.copy(text)
    return {"copied": len(text)}


def notify(title: str, text: str):
    if OS == "Darwin":
        _run(["osascript", "-e", f'display notification {json.dumps(text)} with title {json.dumps(title)}'])
    elif OS == "Linux":
        _run(["notify-send", title, text])
    else:
        from plyer import notification
        notification.notify(title=title, message=text, app_name="MUDIR", timeout=10)
    return {"shown": True}


def lock():
    if OS == "Windows":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
    elif OS == "Darwin":
        _run(["pmset", "displaysleepnow"])
    else:
        _run(["loginctl", "lock-session"])
    return {"locked": True}


def shutdown(minutes: int = 1):
    minutes = max(0, int(minutes))
    if OS == "Windows":
        _run(["shutdown", "/s", "/t", str(minutes * 60)])
    else:
        _run(["shutdown", "-h", f"+{minutes}"])
    return {"shutdown_in_min": minutes}


def run_command(cmd: str):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60, errors="ignore")
    return {"code": r.returncode, "out": r.stdout[-5000:], "err": r.stderr[-2000:]}


def _type(text: str):
    """Har qanday tilda yozish (o'zbek/rus harflari ham): bufer orqali qo'yiladi."""
    import pyautogui
    if text.isascii():
        pyautogui.write(text, interval=0.02)
        return
    import pyperclip
    old = None
    try:
        old = pyperclip.paste()
    except Exception:  # noqa
        pass
    pyperclip.copy(text)
    pyautogui.hotkey("command" if OS == "Darwin" else "ctrl", "v")
    import time
    time.sleep(0.2)
    if old is not None:
        try:
            pyperclip.copy(old)
        except Exception:  # noqa
            pass


def gui(action: str, params: dict):
    """Klaviatura va sichqoncha: yozish, tugma, tugmalar birikmasi, bosish, aylantirish (scroll)."""
    import time

    import pyautogui
    pyautogui.FAILSAFE = False
    n = max(1, min(int(params.get("marta") or params.get("times") or 1), 200))
    gap = float(params.get("oraliq") or params.get("interval") or 0.3)
    if action == "type_text":
        _type(params.get("text", ""))
        if params.get("enter"):
            pyautogui.press("enter")
    elif action == "hotkey":
        keys = params.get("keys") or str(params.get("key", "")).split("+")
        pyautogui.hotkey(*[k.strip().lower() for k in keys if k.strip()])
    elif action == "press":
        for i in range(n):
            pyautogui.press(str(params.get("key", "down")).lower())
            if i < n - 1:
                time.sleep(gap)
    elif action == "click":
        if "x" in params:
            pyautogui.click(int(params["x"]), int(params["y"]), clicks=int(params.get("clicks", 1)))
        else:
            pyautogui.click(clicks=int(params.get("clicks", 1)))
    elif action == "scroll":
        amount = int(params.get("miqdor") or params.get("amount") or -5)        # manfiy — pastga
        for i in range(n):
            pyautogui.scroll(amount * 100 if abs(amount) < 20 else amount)
            if i < n - 1:
                time.sleep(gap)
    elif action == "wait":
        time.sleep(max(0.0, min(float(params.get("sekund") or params.get("seconds") or 1), 120)))
    return {"done": action, "marta": n}


# ------------------------------------------------------------------ to'liq masofaviy boshqaruv
def _screen_box() -> dict:
    """Ekran rasmi olinadigan maydon (barcha monitorlar) — nisbiy (0–1) koordinatani pikselga o'girish uchun."""
    import mss
    with mss.mss() as s:
        m = s.monitors[0]
    return {"left": m["left"], "top": m["top"], "width": m["width"], "height": m["height"]}


def _xy(params: dict, kx="x", ky="y") -> tuple[int, int]:
    x, y = float(params.get(kx, 0.5)), float(params.get(ky, 0.5))
    if 0 <= x <= 1 and 0 <= y <= 1 and params.get("piksel") is not True:
        b = _screen_box()
        return int(b["left"] + x * (b["width"] - 1)), int(b["top"] + y * (b["height"] - 1))
    return int(x), int(y)


def mouse(params: dict):
    """Sichqoncha: harakat = click | double | right | move | down | up | drag (x2,y2) | scroll (miqdor).
    x, y — 0..1 nisbiy (ekran rasmidagi joy) yoki piksel ("piksel": true)."""
    import pyautogui
    pyautogui.FAILSAFE = False
    h = str(params.get("harakat") or params.get("action") or "click")
    btn = "right" if h == "right" or params.get("tugma") in ("right", "o'ng") else "left"
    if h == "scroll":
        x, y = _xy(params)
        pyautogui.moveTo(x, y)
        amount = int(params.get("miqdor") or -3)
        pyautogui.scroll(amount * 120)
        return {"scroll": amount}
    x, y = _xy(params)
    if h == "move":
        pyautogui.moveTo(x, y, duration=0.05)
    elif h == "down":
        pyautogui.mouseDown(x, y, button=btn)
    elif h == "up":
        pyautogui.mouseUp(x, y, button=btn)
    elif h == "drag":
        x2, y2 = _xy(params, "x2", "y2")
        pyautogui.moveTo(x, y)
        pyautogui.dragTo(x2, y2, duration=0.4, button=btn)
    else:
        pyautogui.click(x, y, clicks=2 if h == "double" else int(params.get("marta") or 1), button=btn)
    return {"harakat": h, "x": x, "y": y}


def key(params: dict):
    """Bitta tugma yoki birikma: {"key": "enter"} | {"keys": ["ctrl", "c"]} | {"text": "salom"}."""
    import pyautogui
    pyautogui.FAILSAFE = False
    if params.get("text"):
        _type(str(params["text"]))
        return {"yozildi": len(str(params["text"]))}
    keys = params.get("keys") or [k for k in str(params.get("key", "")).split("+") if k]
    keys = [str(k).strip().lower() for k in keys]
    if len(keys) > 1:
        pyautogui.hotkey(*keys)
    elif keys:
        pyautogui.press(keys[0])
    return {"bosildi": "+".join(keys)}


def show_image(params: dict):
    """Ekranga rasm (va matn) chiqarish: to'liq ekran, eng ustda; bosilsa yoki Esc — yopiladi; `soniya` dan keyin o'zi yopiladi."""
    import tempfile
    data = base64.b64decode(params["image_b64"]) if params.get("image_b64") else None
    if data is None and params.get("url"):
        import urllib.request
        with urllib.request.urlopen(params["url"], timeout=30) as r:
            data = r.read(30 * 1024 * 1024)
    if not data:
        raise ValueError("Rasm berilmadi (image_b64 yoki url)")
    secs = max(0, min(int(params.get("soniya") or 30), 3600))
    text = str(params.get("matn") or "")[:300]

    def run():
        try:
            import tkinter as tk

            from PIL import Image, ImageTk
            root = tk.Tk()
            root.title("MUDIR")
            root.attributes("-fullscreen", True)
            root.attributes("-topmost", True)
            root.configure(bg="black")
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((sw, sh - (60 if text else 0)))
            ph = ImageTk.PhotoImage(img)
            tk.Label(root, image=ph, bg="black").pack(expand=True)
            if text:
                tk.Label(root, text=text, fg="white", bg="black", font=("Segoe UI", 20), wraplength=sw - 80).pack(pady=10)
            root.bind("<Escape>", lambda e: root.destroy())
            root.bind("<Button-1>", lambda e: root.destroy())
            if secs:
                root.after(secs * 1000, root.destroy)
            root.focus_force()
            root.mainloop()
        except Exception as e:  # noqa — tkinter bo'lmasa oddiy rasm ko'ruvchida
            log.warning("Rasm oynasi: %s", e)
            f = Path(tempfile.gettempdir()) / "mudir_rasm.jpg"
            f.write_bytes(data)
            open_target(str(f))
    threading.Thread(target=run, daemon=True).start()
    return {"korsatildi": True, "soniya": secs}


def power(params: dict):
    """Quvvat: shutdown (o'chirish), restart (qayta yoqish), sleep (uyqu), hibernate, cancel (bekor), logoff."""
    a = str(params.get("amal") or "")
    sec = max(0, min(int(params.get("soniya") if params.get("soniya") is not None else 30), 3600))
    if OS != "Windows":
        cmds = {"shutdown": ["shutdown", "-h", f"+{max(1, sec // 60)}"], "restart": ["shutdown", "-r", f"+{max(1, sec // 60)}"],
                "cancel": ["shutdown", "-c"]}
        if a not in cmds:
            raise ValueError("Bu amal faqat Windows'da")
        _run(cmds[a])
        return {"amal": a}
    if a == "shutdown":
        _run(["shutdown", "/s", "/t", str(sec), "/c", "MUDIR: kompyuter o'chiriladi"])
    elif a == "restart":
        _run(["shutdown", "/r", "/t", str(sec), "/c", "MUDIR: kompyuter qayta yoqiladi"])
    elif a == "cancel":
        _run(["shutdown", "/a"])
    elif a == "logoff":
        _run(["shutdown", "/l"])
    elif a in ("sleep", "hibernate"):
        def later():
            import time
            time.sleep(3)
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "1" if a == "hibernate" else "0", "1", "0"])
        threading.Thread(target=later, daemon=True).start()
    else:
        raise ValueError("amal: shutdown | restart | sleep | hibernate | cancel | logoff")
    return {"amal": a, "soniya": sec}


def wake_on_lan(params: dict):
    """Shu tarmoqdagi o'chiq kompyuterni yoqish (Wake-on-LAN «sehrli paket»). BIOS/tarmoq kartasida WOL yoqiq bo'lishi kerak."""
    import socket
    mac = "".join(ch for ch in str(params.get("mac") or "") if ch.isalnum())
    if len(mac) != 12:
        raise ValueError("MAC manzil noto'g'ri")
    pkt = bytes.fromhex("FF" * 6 + mac * 16)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for port in (9, 7):
            sk.sendto(pkt, (params.get("broadcast") or "255.255.255.255", port))
    return {"yuborildi": mac}


def _mac() -> str:
    import uuid
    n = uuid.getnode()
    return ":".join(f"{(n >> s) & 0xff:02x}" for s in range(40, -1, -8))


def steps(items: list):
    """Ketma-ket amallar bitta buyruqda: [{"amal": "open_url", "params": {...}, "kut": 5}, ...] — har biridan keyin kut (s)."""
    import time
    out = []
    for i, st in enumerate((items or [])[:60]):
        act, prm = st.get("amal") or st.get("action"), st.get("params") or {}
        try:
            r = handle(act, prm)
            out.append({"qadam": i + 1, "amal": act, "ok": True})
        except Exception as e:  # noqa
            out.append({"qadam": i + 1, "amal": act, "ok": False, "xato": str(e)[:200]})
            if st.get("muhim", True) is True and act in ("open_url", "open_app"):
                break
        time.sleep(max(0.0, min(float(st.get("kut") or st.get("wait") or 0.5), 120)))
    return {"bajarildi": sum(1 for x in out if x["ok"]), "jami": len(out), "qadamlar": out}


# ------------------------------------------------------------------ o'zini yangilash
def self_update(url: str = ""):
    """Yangi MUDIR.exe ni yuklab, o'zini almashtiradi va qayta ishga tushadi (alohida cmd oynasidagi .bat — Windows curl)."""
    if OS != "Windows" or not FROZEN:
        raise RuntimeError("O'zini yangilash faqat Windows MUDIR.exe da ishlaydi")
    import tempfile
    exe = Path(sys.executable).resolve()
    pub = os.environ.get("PUBLIC") or ""
    bat = Path(pub if pub and " " not in pub else tempfile.gettempdir()) / "mudir_yangilash.bat"
    bat.write_text(UPDATE_BAT.replace("__URL__", url or UPDATE_URL).replace("__DIR__", str(exe.parent)), encoding="ascii",
                   errors="ignore")
    # Task Scheduler orqali — MUDIR jarayonidan butunlay mustaqil (MUDIR to'xtaganda yangilovchi ham o'lib qolmasin)
    subprocess.Popen(f'schtasks /create /f /tn "MUDIR yangilash" /sc once /st 00:00 /tr "{bat}" >nul 2>&1 && '
                     f'schtasks /run /tn "MUDIR yangilash" >nul 2>&1 || start "MUDIR yangilanmoqda" /min "{bat}"', shell=True)
    return {"yangilanmoqda": True, "versiya": VERSION}


UPDATE_BAT = """@echo off
set MUDIRYDIR=__DIR__
mkdir "%MUDIRYDIR%\\yangilash.lock" 2>nul || (echo boshqa yangilash ishlayapti >> "%MUDIRYDIR%\\yangilash.log" & exit /b)
set NEWF=%MUDIRYDIR%\\MUDIR.new%RANDOM%.exe
echo boshlandi > "%MUDIRYDIR%\\yangilash.log"
curl.exe -fsSL --retry 3 --connect-timeout 30 --limit-rate 60k --max-time 3600 -o "%NEWF%" __URL__ >> "%MUDIRYDIR%\\yangilash.log" 2>&1
if errorlevel 1 goto xato
echo yuklandi >> "%MUDIRYDIR%\\yangilash.log"
schtasks /change /tn "MUDIR nazorat" /disable > nul 2>&1
taskkill /f /im MUDIR.exe >> "%MUDIRYDIR%\\yangilash.log" 2>&1
ping -n 5 127.0.0.1 > nul
copy /y "%MUDIRYDIR%\\MUDIR.exe" "%MUDIRYDIR%\\MUDIR.old.exe" > nul 2>&1
move /y "%NEWF%" "%MUDIRYDIR%\\MUDIR.exe" >> "%MUDIRYDIR%\\yangilash.log" 2>&1
start "" "%MUDIRYDIR%\\MUDIR.exe" --yashirin
ping -n 25 127.0.0.1 > nul
tasklist /fi "imagename eq MUDIR.exe" | find /i "MUDIR.exe" > nul || (echo yangisi ishga tushmadi - eskisi qaytarildi >> "%MUDIRYDIR%\\yangilash.log" & copy /y "%MUDIRYDIR%\\MUDIR.old.exe" "%MUDIRYDIR%\\MUDIR.exe" > nul & start "" "%MUDIRYDIR%\\MUDIR.exe" --yashirin)
schtasks /change /tn "MUDIR nazorat" /enable > nul 2>&1
echo ishga tushirildi >> "%MUDIRYDIR%\\yangilash.log"
rmdir "%MUDIRYDIR%\\yangilash.lock" > nul 2>&1
schtasks /delete /tn "MUDIR yangilash" /f > nul 2>&1
exit
:xato
echo yuklab bolmadi >> "%MUDIRYDIR%\\yangilash.log"
del /f /q "%NEWF%" > nul 2>&1
schtasks /change /tn "MUDIR nazorat" /enable > nul 2>&1
rmdir "%MUDIRYDIR%\\yangilash.lock" > nul 2>&1
schtasks /delete /tn "MUDIR yangilash" /f > nul 2>&1
"""


VERSION_URL = "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest/windows-versiya.txt"
SERVER_FILE_URL = "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest/server-manzil.txt"


def _vnum(v: str) -> tuple:
    try:
        return tuple(int(x) for x in v.strip().split("."))
    except Exception:  # noqa
        return (0,)


def auto_update_loop():
    """Har 5 daqiqada relizdagi versiyani tekshiradi; yangisi chiqsa — o'zi yuklab o'rnatadi (serverga bog'liq emas)."""
    import time
    import urllib.request
    if OS != "Windows" or not FROZEN or VERSION == "dev" or CFG.get("avto_yangilash") is False:
        return
    time.sleep(90)
    tried = ""
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(VERSION_URL, headers={"User-Agent": "MUDIR"}), timeout=20) as r:
                new = r.read(40).decode().strip()
            if new and _vnum(new) > _vnum(VERSION) and new != tried:
                tried = new
                log.info("Yangi versiya %s (hozirgi %s) — o'zi yangilanmoqda", new, VERSION)
                self_update()
        except Exception as e:  # noqa
            log.info("Yangilanish tekshiruvi: %s", type(e).__name__)
        time.sleep(300)


def server_url_loop():
    """Server ko'chirilsa: relizdagi `server-manzil.txt` dagi yangi manzilga o'zi o'tadi (serverga bog'liq emas).
    Faqat standart (…onrender.com) manzilda ishlayotgan qurilmalar o'zgaradi — qo'lda boshqa manzil qo'yilgan bo'lsa tegmaydi."""
    import time
    import urllib.request
    time.sleep(30)
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(SERVER_FILE_URL, headers={"User-Agent": "MUDIR"}), timeout=20) as r:
                new = r.read(200).decode().strip().rstrip("/")
            cur = str(CFG.get("server_url") or "").rstrip("/")
            if new.startswith("https://") and " " not in new and new != cur and ".onrender.com" in cur:
                CFG["server_url"] = new
                _save_cfg()
                log.info("Server manzili yangilandi: %s -> %s", cur, new)
        except Exception as e:  # noqa
            log.info("Server manzili tekshiruvi: %s", type(e).__name__)
        time.sleep(300)


# ------------------------------------------------------------------ kuzatuv (internet bo'lmasa ham)
KUZ_DIR = BASE / "kuzatuv"
KUZ_MAX_MB = 300


def _active_window() -> str:
    if OS != "Windows":
        return ""
    try:
        import ctypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return buf.value[:200]
    except Exception:  # noqa
        return ""


def _idle_minutes() -> float | None:
    if OS != "Windows":
        return None
    try:
        import ctypes

        class LII(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        li = LII()
        li.cbSize = ctypes.sizeof(LII)
        ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
        return round((ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 60000, 1)
    except Exception:  # noqa
        return None


def kuzatuv_cfg() -> dict:
    k = CFG.get("kuzatuv") or {}
    return {"daqiqa": max(0, min(int(k.get("daqiqa") or 0), 120)), "kamera": bool(k.get("kamera")),
            "ekran": k.get("ekran", True) is not False}


def kuzatuv_snapshot() -> dict:
    """Bitta kuzatuv yozuvi: ekran (va xohlansa kamera) rasmi, faol oyna, harakatsizlik."""
    import mss
    k = kuzatuv_cfg()
    item = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "oyna": _active_window(), "bosh_daq": _idle_minutes()}
    if k["ekran"]:
        with mss.mss() as sct:
            data, _ = _grab(sct, 960, 45)
        item["ekran_b64"] = base64.b64encode(data).decode()
    if k["kamera"]:
        try:
            item["kamera_b64"] = camera_photo(0, 640, 50)["image_b64"]
            with _CAM["lock"]:
                _cam_close()
        except Exception as e:  # noqa
            item["kamera_xato"] = str(e)[:120]
    return item


def _kuz_trim():
    files = sorted(KUZ_DIR.glob("*.json"))
    total = sum(f.stat().st_size for f in files)
    while files and total > KUZ_MAX_MB * 1024 * 1024:
        f = files.pop(0)
        total -= f.stat().st_size
        f.unlink(missing_ok=True)


def kuzatuv_loop():
    """Fon oqimi: har N daqiqada yozuv diskka saqlanadi — internet bo'lmasa ham; ulanganda serverga yuboriladi."""
    import time
    KUZ_DIR.mkdir(parents=True, exist_ok=True)
    last = 0.0
    while True:
        time.sleep(15)
        n = kuzatuv_cfg()["daqiqa"]
        if not n or time.time() - last < n * 60:
            continue
        last = time.time()
        try:
            item = kuzatuv_snapshot()
            name = item["ts"].replace(":", "").replace(" ", "_").replace("-", "")
            (KUZ_DIR / f"{name}.json").write_text(json.dumps(item), encoding="utf-8")
            _kuz_trim()
        except Exception as e:  # noqa
            log.warning("Kuzatuv yozuvi olinmadi: %s", e)


async def kuzatuv_sender(ws):
    """Saqlangan (oflayn paytdagi ham) kuzatuv yozuvlarini serverga yuboradi; yuborilgani diskdan o'chadi."""
    while True:
        files = sorted(KUZ_DIR.glob("*.json"))[:5] if KUZ_DIR.exists() else []
        if not files:
            await asyncio.sleep(20)
            continue
        items = []
        for f in files:
            try:
                items.append(json.loads(f.read_text(encoding="utf-8")))
            except Exception:  # noqa
                f.unlink(missing_ok=True)
        if items:
            await ws.send(json.dumps({"type": "kuzatuv", "items": items}))
            for f in files:
                f.unlink(missing_ok=True)
        await asyncio.sleep(1)


def handle(action: str, p: dict):
    if action == "ping":
        return "pong"
    if action == "screenshot":
        return screenshot(p.get("max_width") or 1600, p.get("quality") or 70)
    if action in ("camera_photo", "photo"):
        return camera_photo(p.get("kamera") or 0, p.get("max_width") or 1280, p.get("quality") or 80)
    if action == "camera_record":
        return camera_record(p.get("sekund") or 15, p.get("fps") or 10, p.get("kamera") or 0, p.get("max_width") or 960)
    if action == "mouse":
        return mouse(p)
    if action == "key":
        return key(p)
    if action == "show_image":
        return show_image(p)
    if action == "power":
        return power(p)
    if action == "restart":
        return power({"amal": "restart", "soniya": p.get("soniya", 30)})
    if action == "sleep":
        return power({"amal": "sleep"})
    if action == "wake_on_lan":
        return wake_on_lan(p)
    if action == "screen_info":
        return _screen_box()
    if action == "self_update":
        return self_update(p.get("url") or "")
    if action == "kuzatuv_now":
        return kuzatuv_snapshot()
    if action == "cameras":
        return cameras()
    if action == "camera_off":
        with _CAM["lock"]:
            _cam_close()
        return {"yopildi": True}
    if action == "record_screen":
        return record_screen(p.get("sekund") or 15, p.get("fps") or 5, p.get("max_width") or 1100)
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
        f = str(_allowed_path(p["path"]))
        if OS == "Windows":
            os.startfile(f, "print")  # noqa
        else:
            _run(["lp", f])
        return {"printing": p["path"]}
    if action == "volume":
        return volume(p.get("level", 50))
    if action == "clipboard_get":
        return clipboard()
    if action == "clipboard_set":
        return clipboard(p.get("text", ""))
    if action == "notify":
        return notify(p.get("title", "MUDIR"), p.get("text", ""))
    if action == "lock":
        return lock()
    if action == "shutdown":
        return shutdown(p.get("minutes", 1))
    if action == "run_command":
        if CFG.get("block_commands"):
            raise PermissionError("Buyruq bajarish o'chirilgan (config.json -> block_commands)")
        return run_command(p["cmd"])
    if action in ("type_text", "hotkey", "click", "press", "scroll", "wait"):
        return gui(action, p)
    if action == "steps":
        return steps(p.get("qadamlar") or p.get("steps") or [])
    if action in mudir_cctv.ACTIONS:
        return mudir_cctv.handle(action, p)
    if action in mudir_1c.ACTIONS:
        return mudir_1c.handle(action, p)
    raise ValueError(f"Noma'lum amal: {action}")


# ------------------------------------------------------------------ ichki kod bilan ulash
def _ws_base(url: str) -> str:
    """https://aqlon.onrender.com yoki wss://…/ws/pc — ikkalasi ham bo'ladi."""
    url = url.strip().rstrip("/")
    if url.startswith("http"):
        url = "ws" + url[4:]
    for tail in ("/ws/pc", "/ws/pair"):
        if url.endswith(tail):
            url = url[: -len(tail)]
    return url


def _save_cfg():
    (BASE / "config.json").write_text(json.dumps(CFG, ensure_ascii=False, indent=2), encoding="utf-8")


async def pair_once(show_code) -> bool:
    """Qurilma 6 belgili ichki kod yaratadi va kutadi; egasi kodni MUDIR Sozlamalariga kiritgach doimiy kalit keladi."""
    import secrets
    abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = CFG.get("pair_code") or "".join(secrets.choice(abc) for _ in range(6))
    if CFG.get("pair_code") != code:          # kod saqlanadi: qayta ishga tushsa ham, internet uzilsa ham o'zgarmaydi
        CFG["pair_code"] = code
        _save_cfg()
    shown = code[:3] + "-" + code[3:]
    url = f"{_ws_base(CFG['server_url'])}/ws/pair?code={code}&turi={TURI}&name={CFG.get('name') or TURI}"
    print("⏳ MUDIR serveriga ulanmoqda... (server uxlab qolgan bo'lsa 1 daqiqagacha kuting)", flush=True)
    async with websockets.connect(url, ping_interval=25, open_timeout=90) as ws:
        show_code(shown)
        raw = await ws.recv()                 # muddatsiz: egasi kodni kiritguncha kutadi
    msg = json.loads(raw)
    if msg.get("type") != "paired":
        return False
    CFG["secret"], CFG["name"] = msg["secret"], msg["name"]
    CFG.pop("pair_code", None)
    _save_cfg()
    log.info("✅ Akkauntga ulandi: %s. Endi bu qurilma doimiy ulangan.", msg["name"])
    return True


def setup_server_url():
    if len(sys.argv) > 1 and sys.argv[1].startswith(("http", "ws")):
        CFG["server_url"] = sys.argv[1]
        _save_cfg()
    if "SIZNING" in CFG.get("server_url", "SIZNING"):
        CFG["server_url"] = input("MUDIR sayt manzili (masalan https://aqlon.onrender.com): ").strip()
        _save_cfg()


def _show(code):
    line = "=" * 46
    print(f"\n{line}\n  MUDIR ICHKI KODI:   {code}\n  MUDIR → Sozlamalar → Qurilmalar → «Qurilma ulash» ga kiriting.\n  Kod siz kiritmaguningizcha amal qiladi.\n{line}\n", flush=True)
    try:
        notify("MUDIR ichki kodi", code)
    except Exception:  # noqa
        pass


# ------------------------------------------------------------------ "MUDIR, ..." (uyg'otuvchi so'z)
_REC = {}


def _record_phrase(max_s: float = 12.0) -> tuple[bytes, int] | None:
    """sounddevice bilan mikrofondan bitta gapni yozib olish (PyAudio shart emas; Python 3.13 da ham ishlaydi).

    Shovqin darajasi avtomatik o'lchanadi; ovoz shundan baland bo'lsa gap boshlandi, 0,9 s jimlik — gap tugadi.
    """
    import numpy as np
    import sounddevice as sd
    rate, block = 16000, 1600                                    # 0,1 s bloklar
    if "noise" not in _REC:
        with sd.InputStream(samplerate=rate, channels=1, dtype="int16", blocksize=block) as st:
            lv = [float(np.abs(st.read(block)[0]).mean()) for _ in range(10)]
        _REC["noise"] = max(sorted(lv)[len(lv) // 2], 60.0)
        log.info("Mikrofon tayyor (shovqin darajasi %.0f)", _REC["noise"])
    frames, pre, speaking, silent = [], [], False, 0
    with sd.InputStream(samplerate=rate, channels=1, dtype="int16", blocksize=block) as st:
        while True:
            data = st.read(block)[0].copy()
            level = float(np.abs(data).mean())
            loud = level > _REC["noise"] * 2.0
            if not speaking:
                pre = (pre + [data])[-4:]                        # gap boshi kesilmasin
                if loud:
                    speaking, frames = True, list(pre)
                else:
                    _REC["noise"] = _REC["noise"] * 0.97 + level * 0.03    # shovqinga moslashish
                continue
            frames.append(data)
            silent = 0 if loud else silent + 1
            if silent >= 9 or len(frames) * 0.1 >= max_s:
                break
    if len(frames) < 6:                                          # 0,6 s dan qisqa — tasodifiy tovush
        return None
    return np.concatenate(frames).tobytes(), rate


def mic_listen() -> list[str] | None:
    """Mikrofondan bitta gap -> matn variantlari (Google bepul nutq tanish, o'zbekcha)."""
    import speech_recognition as sr
    r = _REC.setdefault("r", sr.Recognizer())
    try:
        rec = _record_phrase()
        if not rec:
            return None
        audio = sr.AudioData(rec[0], rec[1], 2)
    except ImportError:                                          # sounddevice yo'q — eski usul (PyAudio)
        if "m" not in _REC:
            r.dynamic_energy_threshold, r.pause_threshold = True, 0.8
            _REC["m"] = sr.Microphone()
            with _REC["m"] as src:
                r.adjust_for_ambient_noise(src, duration=1)
        with _REC["m"] as src:
            try:
                audio = r.listen(src, timeout=None, phrase_time_limit=12)
            except sr.WaitTimeoutError:
                return None
    try:                                     # bir nechta variant: "MUDIR" birinchisida bo'lmasa ham topiladi
        res = r.recognize_google(audio, language=CFG.get("ovoz_tili", "uz-UZ"), show_all=True)
        alts = [a.get("transcript", "") for a in (res or {}).get("alternative", [])] if isinstance(res, dict) else []
        if alts:
            log.info("Eshitildi: %s", " | ".join(alts[:3]))
        return alts or None
    except sr.UnknownValueError:
        return None
    except sr.RequestError as e:
        log.warning("Nutq tanish xizmati: %s", e)
        raise RuntimeError(f"nutq tanish xizmati (Google) ishlamadi — internetni tekshiring: {str(e)[:80]}")


def play_audio(audio: bytes | None, text: str):
    """Javobni ovoz bilan aytish: server yuborgan MP3 yoki (bo'lmasa) tizim ovozi."""
    import tempfile
    if audio:
        f = Path(tempfile.gettempdir()) / "mudir_javob.mp3"
        f.write_bytes(audio)
        if OS == "Windows":
            ps = ("Add-Type -AssemblyName PresentationCore; $p=New-Object System.Windows.Media.MediaPlayer; "
                  f"$p.Open([uri]'{f}'); $p.Play(); Start-Sleep -Milliseconds 700; "
                  "while(-not $p.NaturalDuration.HasTimeSpan){Start-Sleep -Milliseconds 100}; "
                  "Start-Sleep -Milliseconds ([int]$p.NaturalDuration.TimeSpan.TotalMilliseconds); $p.Close()")
            subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return
        for cmd in (["afplay", str(f)], ["mpg123", "-q", str(f)], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(f)]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, timeout=180)
                return
    if text:
        if OS == "Windows":
            t = text.replace("'", " ")
            subprocess.run(["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Speech; "
                            f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{t}')"], timeout=120,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        elif OS == "Darwin":
            subprocess.run(["say", text], timeout=120)
        elif shutil.which("espeak"):
            subprocess.run(["espeak", text], timeout=120)


def make_wake():
    if "--no-voice" in sys.argv or CFG.get("ovoz") is False:
        _REC["off"] = "Ovozli chaqiruv sozlamada o'chirilgan"
        return None
    try:
        import speech_recognition  # noqa: F401
    except ImportError:
        log.warning("Ovoz rejimi o'chiq: 'pip install SpeechRecognition sounddevice numpy' kerak")
        _REC["off"] = "Nutq tanish kutubxonasi yo'q (SpeechRecognition) — MUDIR.exe ni o'rnating"
        return None
    try:
        import sounddevice as sd
        sd.query_devices(kind="input")                           # mikrofon bormi
    except ImportError:
        try:
            import pyaudio  # noqa: F401
        except ImportError:
            log.warning("Ovoz rejimi o'chiq: 'pip install sounddevice numpy' kerak")
            _REC["off"] = "Mikrofon kutubxonasi yo'q (sounddevice) — MUDIR.exe ni o'rnating"
            return None
    except Exception as e:  # noqa
        log.warning("Mikrofon topilmadi yoki ruxsat yo'q (Windows: Sozlamalar → Maxfiylik → Mikrofon → "
                    "«Ish stoli ilovalariga ruxsat»): %s", e)
        _REC["off"] = ("Mikrofon topilmadi yoki ruxsat yo'q — Windows Sozlamalar → Maxfiylik → Mikrofon → "
                       "«Ish stoli ilovalariga ruxsat» ni yoqing")
        return None
    from mudir_ovoz import Wake
    return Wake(mic_listen, play_audio)


def _rejected(e) -> bool:
    """Server kalitni rad etdimi (403/401) — server uxlab yotgani (502/503) yoki internet uzilishidan farqli."""
    st = getattr(getattr(e, "response", None), "status_code", None) or getattr(e, "status_code", None)
    return st in (401, 403)


async def pair_loop():
    while not CFG.get("secret") or "Sozlamalar" in CFG.get("secret", ""):
        try:
            await pair_once(_show)
        except Exception as e:  # noqa
            log.warning("Serverga ulanib bo'lmadi (%s). Internetni tekshiring. 10 soniyadan keyin yana urinaman...", e)
            await asyncio.sleep(10)


def _agent_url() -> str:
    return f"{_ws_base(CFG['server_url'])}/ws/pc?name={CFG.get('name', TURI)}&secret={CFG['secret']}"


def keep_awake():
    """Kompyuter uyquga ketib MUDIR uzilib qolmasligi uchun (ekran o'chishi mumkin). O'chirish: config "uyqusiz": false."""
    if OS != "Windows" or CFG.get("uyqusiz") is False:
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except Exception as e:  # noqa
        log.warning("Uyqusiz rejim yoqilmadi: %s", e)


from concurrent.futures import ThreadPoolExecutor  # noqa: E402
CALL_POOL = ThreadPoolExecutor(max_workers=48, thread_name_prefix="mudir-call")   # buyruqlar uchun (asyncio ning o'zi band bo'lmasin)
ALIVE = BASE / "alive.txt"


def heartbeat_loop():
    """Har 20 s «tirikman» belgisi: nazorat vazifasi osilib qolgan nusxani taniydi va qayta ishga tushiradi."""
    import time
    while True:
        try:
            ALIVE.write_text(f"{os.getpid()} {int(time.time())} {int(_HB['loop'])}", encoding="utf-8")
        except Exception:  # noqa
            pass
        time.sleep(20)


_HB = {"loop": 0.0}


async def _loop_beat():
    """asyncio sikli ishlayotganini belgilaydi (sikl osilsa — bu qiymat yangilanmaydi)."""
    import time
    while True:
        _HB["loop"] = time.time()
        await asyncio.sleep(10)


async def _run_call(ws, msg: dict):
    try:
        data = await asyncio.get_running_loop().run_in_executor(CALL_POOL, handle, msg["action"], msg.get("params") or {})
        res = {"type": "result", "id": msg["id"], "ok": True, "data": data}
    except Exception as e:  # noqa
        res = {"type": "result", "id": msg["id"], "ok": False, "error": f"{type(e).__name__}: {e}"}
    try:
        await ws.send(json.dumps(res, ensure_ascii=False, default=str))
    except Exception as e:  # noqa
        log.info("Natija yuborilmadi: %s", e)


def _clear_update_lock():
    """Uzilib qolgan yangilashdan qolgan qulf (90 daqiqadan eski) — keyingi yangilashlarni to'smasin."""
    import time
    lock = BASE / "yangilash.lock"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime > 5400:
            lock.rmdir()
    except OSError:
        pass


async def main():
    _clear_update_lock()
    threading.Thread(target=heartbeat_loop, daemon=True).start()          # osilib qolsa nazorat qayta ishga tushiradi
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=16, thread_name_prefix="mudir-io"))
    asyncio.create_task(_loop_beat())
    setup_server_url()
    keep_awake()
    await pair_loop()
    if "--pair-only" in sys.argv:          # install.bat: faqat ulash (kod ekranda ko'rinadi), keyin fon rejimida ishlaydi
        return
    wake = make_wake()
    if wake:
        wake.start()
    threading.Thread(target=kuzatuv_loop, daemon=True).start()
    mudir_cctv.init(CFG, _save_cfg, BASE)
    threading.Thread(target=auto_update_loop, daemon=True).start()
    threading.Thread(target=server_url_loop, daemon=True).start()
    rejects = 0
    while True:
        sender = events = kuz = None
        url = _agent_url()                 # har ulanishda — server manzili o'zgargan bo'lishi mumkin
        try:
            async with websockets.connect(url, max_size=50 * 1024 * 1024, ping_interval=25) as ws:
                log.info("Serverga ulandi: %s", CFG["server_url"])
                await ws.send(json.dumps({"type": "hello", "info": {"turi": TURI, "ofis_1c": mudir_1c.enabled(), "host": platform.node(),
                                                                    "os": OS, "py": sys.version[:6], "ovoz": bool(wake),
                                                                    "ilova": "MUDIR.exe" if FROZEN else "Python agent",
                                                                    "versiya": VERSION, "kuzatuv": kuzatuv_cfg(), "mac": _mac(), "cctv": bool(mudir_cctv.cfg().get("ip")),
                                                                    "ovoz_holat": "Tinglamoqda" if wake else _REC.get("off", "")}}))
                if wake:
                    sender = asyncio.create_task(wake.sender(ws))
                events = asyncio.create_task(mudir_1c.watch_events(ws))
                kuz = asyncio.create_task(kuzatuv_sender(ws))
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg.get("type") == "say" and wake:
                        asyncio.create_task(wake.on_say(msg))
                        continue
                    if msg.get("type") == "config":
                        if isinstance(msg.get("kuzatuv"), dict) and msg["kuzatuv"] != CFG.get("kuzatuv"):
                            CFG["kuzatuv"] = msg["kuzatuv"]
                            _save_cfg()
                            log.info("Kuzatuv sozlamasi: %s", kuzatuv_cfg())
                        if isinstance(msg.get("cctv"), dict):
                            mudir_cctv.update_cfg(msg["cctv"])
                            log.info("CCTV sozlamasi yangilandi: %s", msg["cctv"].get("ip"))
                        continue
                    if msg.get("type") != "call":
                        continue
                    log.info("Buyruq: %s", msg["action"])
                    asyncio.create_task(_run_call(ws, msg))   # parallel: uzoq video yozish jonli kadrlarni to'xtatmaydi
        except Exception as e:  # noqa
            if _rejected(e):
                rejects += 1
                if rejects < 4:                   # server endi ishga tushayotgan bo'lishi mumkin — darhol kalitni o'chirmaymiz
                    log.warning("Server kalitni qabul qilmadi (%s/4) — 20 s dan keyin qayta urinish", rejects)
                    await asyncio.sleep(20)
                    continue
            else:
                rejects = 0
            if _rejected(e):                      # kalit bekor qilingan / yaroqsiz — qayta ulash kodi chiqadi
                log.warning("Server bu qurilma kalitini qabul qilmadi — yangi ulash kodi ko'rsatiladi")
                CFG["secret"] = ""
                _save_cfg()
                await pair_loop()
                url = _agent_url()
                continue
            log.warning("Ulanish uzildi (%s). 3 soniyadan keyin qayta urinish...", e)
            await asyncio.sleep(3)
        finally:
            if sender:
                sender.cancel()
            if events:
                events.cancel()
            if kuz:
                kuz.cancel()


if __name__ == "__main__":
    asyncio.run(main())
