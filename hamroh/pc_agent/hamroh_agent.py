"""HAMROH noutbuk agenti — egasining shaxsiy noutbuki/kompyuterida ishlaydi (Windows, macOS, Linux).

Vazifasi:
  * Serverga xavfsiz WebSocket orqali ulanadi (routerda port ochish kerak emas)
  * Egasi buyrug'i bilan: ekran rasmi, tizim holati, dastur/sayt ochish, ruxsat berilgan papkalarda fayl topish va o'qish,
    ovoz balandligi, bufer (clipboard), bildirishnoma, ekranni qulflash, o'chirish
  * Xavfli amallar (o'chirish, qulflash, buyruq, klaviatura/sichqoncha) server tomonida egasidan tasdiq so'ralgandan keyin keladi

Ovoz: noutbuk yonida "HAMROH, YouTube'ga kir, ... kanalining oxirgi videosini och" deyilsa — ilovani ochmasdan bajaradi
(SpeechRecognition + PyAudio; o'chirish: config.json da "ovoz": false yoki --no-voice).

Ishga tushirish:  python hamroh_agent.py   (Windows: install.bat, macOS/Linux: install.sh — avtomatik ishga tushishga qo'shadi)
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

DEFAULT_SERVER = "https://hamroh-i5j5.onrender.com"
FROZEN = getattr(sys, "frozen", False)          # HAMROH.exe (PyInstaller) sifatida ishlayapti
if sys.stdout is None:                          # oynasiz .exe da print() xato bermasin
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _base() -> Path:
    if not FROZEN:
        return Path(__file__).resolve().parent
    base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "HAMROH"
    base.mkdir(parents=True, exist_ok=True)
    cfg_file = base / "config.json"
    if not cfg_file.exists():
        cfg = json.loads((Path(getattr(sys, "_MEIPASS", base)) / "config.json").read_text(encoding="utf-8"))
        old = Path.home() / "hamroh_agent" / "config.json"          # eski (Python) o'rnatishdagi ulanish kaliti saqlanadi
        try:
            o = json.loads(old.read_text(encoding="utf-8-sig"))
            if o.get("secret"):
                cfg.update({k: o[k] for k in ("server_url", "secret", "name") if o.get(k)})
        except Exception:  # noqa
            pass
        if "SIZNING" in cfg.get("server_url", "SIZNING"):
            cfg["server_url"] = DEFAULT_SERVER
        cfg_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return base


BASE = _base()
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
OS = platform.system()          # Windows | Darwin | Linux
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(BASE / "agent.log", encoding="utf-8"), logging.StreamHandler()])
TURI = "noutbuk"
log = logging.getLogger("hamroh-pc")

# O'rnatilgan versiya raqami (CI run raqami); yangilanishni tekshirish uchun. Manbadan ishlasa 0.
AGENT_BUILD = 0
try:
    _vf = Path(getattr(sys, "_MEIPASS", BASE)) / "versiya.txt"
    if _vf.exists():
        AGENT_BUILD = int((_vf.read_text(encoding="utf-8").strip() or "0").split()[0])
except Exception:  # noqa
    AGENT_BUILD = 0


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
def screenshot(max_width: int = 1600, quality: int = 70):
    import mss
    from PIL import Image
    with mss.mss() as s:
        shot = s.grab(s.monitors[0])
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    max_width = max(320, min(int(max_width or 1600), 2560))
    if img.width > max_width:
        img = img.resize((max_width, int(img.height * max_width / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=max(25, min(int(quality or 70), 92)), optimize=False)
    return {"image_b64": base64.b64encode(buf.getvalue()).decode(), "mime": "image/jpeg", "size": img.size}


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
        notification.notify(title=title, message=text, app_name="HAMROH", timeout=10)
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


def _media_dir():
    """Rasm/videolar saqlanadigan papka: ~/HAMROH (bo'lmasa — vaqtinchalik)."""
    import tempfile
    d = Path.home() / "HAMROH"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:  # noqa
        d = Path(tempfile.gettempdir())
    return d


def record_video(seconds=10, fps=10, max_width=1280, source="ekran"):
    """Video yozib ~/HAMROH ga saqlaydi. source='ekran' — ekran; source='kamera' — veb-kamera."""
    if source == "kamera":
        return _record_webcam(seconds, fps)
    import time
    import mss
    import numpy as np
    import cv2
    seconds = max(1, min(int(seconds or 10), 60))
    fps = max(4, min(int(fps or 10), 20))
    path = _media_dir() / f"ekran_{datetime.now():%Y%m%d_%H%M%S}.mp4"
    with mss.mss() as s:
        mon = s.monitors[1] if len(s.monitors) > 1 else s.monitors[0]
        w, h = mon["width"], mon["height"]
        scale = min(1.0, max_width / max(1, w))
        ow, oh = (int(w * scale) // 2) * 2, (int(h * scale) // 2) * 2
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (ow, oh))
        delay = 1.0 / fps
        for _ in range(seconds * fps):
            t0 = time.time()
            frame = cv2.cvtColor(np.array(s.grab(mon)), cv2.COLOR_BGRA2BGR)
            if (ow, oh) != (w, h):
                frame = cv2.resize(frame, (ow, oh))
            vw.write(frame)
            dt = delay - (time.time() - t0)
            if dt > 0:
                time.sleep(dt)
        vw.release()
    return {"saqlandi": True, "galereya": str(path), "soniya": seconds, "kamera": "ekran"}


def _record_webcam(seconds=10, fps=12):
    """Veb-kameradan video yozadi (mp4) va ~/HAMROH ga saqlaydi."""
    import time
    import cv2
    cam_close()                               # jonli ko'rish ochiq bo'lsa — yozish uchun bo'shatamiz
    seconds = max(1, min(int(seconds or 10), 60))
    fps = max(4, min(int(fps or 12), 24))
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        cap.release()
        return {"saqlandi": False, "xato": "Veb-kamera topilmadi yoki boshqa ilova band qilgan"}
    for _ in range(4):
        cap.read()
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640) // 2 * 2
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480) // 2 * 2
    path = _media_dir() / f"kamera_{datetime.now():%Y%m%d_%H%M%S}.mp4"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    end, delay = time.time() + seconds, 1.0 / fps
    while time.time() < end:
        t0 = time.time()
        ok, frame = cap.read()
        if not ok:
            break
        if (frame.shape[1], frame.shape[0]) != (w, h):
            frame = cv2.resize(frame, (w, h))
        vw.write(frame)
        dt = delay - (time.time() - t0)
        if dt > 0:
            time.sleep(dt)
    cap.release()
    vw.release()
    return {"saqlandi": True, "galereya": str(path), "soniya": seconds, "kamera": "veb-kamera"}


# ------------------------------------------------------------------ veb-kamera (jonli ko'rish uchun ochiq turadi)
_CAM = {"cap": None, "last": 0.0, "watch": False}


def _grab_webcam(max_width=720, warmup=1):
    """Umumiy veb-kamera ulanishi: jonli ko'rishda tez bo'lishi uchun ochiq turadi, bo'sh tursa o'zi yopiladi."""
    import time
    import threading
    import cv2
    from PIL import Image
    cap = _CAM["cap"]
    if cap is None or not cap.isOpened():
        cap = cv2.VideoCapture(0)
        _CAM["cap"] = cap
        warmup = max(warmup, 4)
        if not _CAM["watch"]:
            _CAM["watch"] = True
            threading.Thread(target=_cam_watchdog, daemon=True).start()
    _CAM["last"] = time.time()
    if not cap.isOpened():
        return None
    ok = frame = None
    for _ in range(max(1, warmup)):
        ok, frame = cap.read()
    if not ok:
        return None
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    if img.width > max_width:
        img = img.resize((max_width, int(img.height * max_width / img.width)))
    return img


def _cam_watchdog():
    import time
    while True:
        time.sleep(2)
        if _CAM["cap"] is not None and time.time() - _CAM["last"] > 6:
            cam_close()


def cam_close():
    cap = _CAM.get("cap")
    _CAM["cap"] = None
    if cap is not None:
        try:
            cap.release()
        except Exception:  # noqa
            pass
    return {"yopildi": True}


def cam_frame(max_width=720):
    """Jonli ko'rish uchun bitta veb-kamera kadri (ketma-ket chaqirilsa — jonli video)."""
    img = _grab_webcam(max_width, warmup=1)
    if img is None:
        return {"image_b64": "", "xato": "Veb-kamera topilmadi yoki boshqa ilova band qilgan"}
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=68)
    return {"image_b64": base64.b64encode(buf.getvalue()).decode(), "mime": "image/jpeg", "size": img.size}


def webcam_photo(max_width=1280):
    """Noutbuk veb-kamerasidan rasm oladi va ~/HAMROH ga saqlaydi."""
    img = _grab_webcam(max_width, warmup=5)
    if img is None:
        return {"image_b64": "", "xato": "Veb-kamera topilmadi yoki boshqa ilova band qilgan"}
    path = _media_dir() / f"kamera_{datetime.now():%Y%m%d_%H%M%S}.jpg"
    img.save(path, "JPEG", quality=80)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=72)
    return {"image_b64": base64.b64encode(buf.getvalue()).decode(), "mime": "image/jpeg",
            "galereya": str(path), "size": img.size}


def _image_bytes(p: dict) -> bytes:
    """Rasmni b64 (image_b64/data) yoki havoladan (url) oladi."""
    b64 = p.get("image_b64") or p.get("data") or ""
    if b64:
        if "," in b64 and b64[:5] == "data:":
            b64 = b64.split(",", 1)[1]
        return base64.b64decode(b64)
    url = p.get("url") or p.get("havola")
    if url:
        return _http_get(url, 120)
    raise ValueError("Rasm berilmadi (image_b64 yoki url)")


def show_image(p: dict):
    """Berilgan rasmni qurilma ekraniga to'liq ekran (fullscreen) qilib chiqaradi."""
    data = _image_bytes(p)
    path = _media_dir() / f"ekran_{datetime.now():%Y%m%d_%H%M%S}.png"
    path.write_bytes(data)
    seconds = max(1, min(int(p.get("soniya") or p.get("seconds") or 20), 600))
    shown = False
    try:                                              # to'liq ekran — OpenCV (exe ichida bor)
        import threading

        import cv2
        import numpy as np

        def _fs():
            arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if arr is None:
                return
            win = "HAMROH"
            cv2.namedWindow(win, cv2.WINDOW_NORMAL)
            cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
            cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
            cv2.imshow(win, arr)
            end = datetime.now().timestamp() + seconds
            while datetime.now().timestamp() < end:
                if cv2.waitKey(100) != -1:            # istalgan tugma — yopiladi
                    break
            cv2.destroyWindow(win)

        threading.Thread(target=_fs, daemon=True).start()
        shown = True
    except Exception as e:  # noqa
        log.info("Fullscreen (cv2) ishlamadi, ko'ruvchi bilan ochiladi: %s", e)
    if not shown:                                     # zaxira — tizim ko'ruvchisi
        open_target(str(path))
    return {"korsatildi": True, "fullscreen": shown, "soniya": seconds, "fayl": str(path)}


def set_wallpaper(p: dict):
    """Berilgan rasmni ish stoli foni (wallpaper) qilib qo'yadi."""
    data = _image_bytes(p)
    path = _media_dir() / "fon.jpg"
    try:
        from PIL import Image
        Image.open(io.BytesIO(data)).convert("RGB").save(path, "JPEG", quality=92)
    except Exception:  # noqa
        path = _media_dir() / "fon.png"
        path.write_bytes(data)
    if OS == "Windows":
        import ctypes
        ctypes.windll.user32.SystemParametersInfoW(20, 0, str(path), 3)   # SPI_SETDESKWALLPAPER
    elif OS == "Darwin":
        _run(["osascript", "-e", f'tell application "System Events" to set picture of every desktop to "{path}"'])
    else:
        for cmd in (["gsettings", "set", "org.gnome.desktop.background", "picture-uri", f"file://{path}"],
                    ["feh", "--bg-scale", str(path)]):
            if shutil.which(cmd[0]):
                _run(cmd)
                break
    return {"fon_qoyildi": True, "fayl": str(path)}


def sleep_pc():
    if OS == "Windows":
        _run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    elif OS == "Darwin":
        _run(["pmset", "sleepnow"])
    else:
        _run(["systemctl", "suspend"])
    return {"uxladi": True}


def wake_display():
    """Ekranni uyg'otadi (sichqonchani bir piksel suradi). Qulfni ochish uchun parol kerak — buni masofadan qilib bo'lmaydi."""
    try:
        import pyautogui
        pyautogui.FAILSAFE = False
        pyautogui.moveRel(1, 0)
        pyautogui.moveRel(-1, 0)
    except Exception:  # noqa
        pass
    return {"uygotildi": True, "izoh": "Ekran yoqildi. Qulfdan chiqarish uchun parol kerak."}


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
        btn = str(params.get("button") or params.get("tugma") or "left").lower()
        btn = {"chap": "left", "ong": "right", "o'rta": "middle", "orta": "middle"}.get(btn, btn)
        clk = int(params.get("clicks") or params.get("marta_b") or 1)
        if "fx" in params or "fy" in params:                 # nisbiy (0..1) — ekran o'lchamidan qat'i nazar (jonli boshqaruv)
            sw, sh = pyautogui.size()
            x = int(float(params.get("fx", 0.5)) * sw)
            y = int(float(params.get("fy", 0.5)) * sh)
            pyautogui.click(x, y, clicks=clk, button=btn)
        elif "x" in params:
            pyautogui.click(int(params["x"]), int(params["y"]), clicks=clk, button=btn)
        else:
            pyautogui.click(clicks=clk, button=btn)
    elif action == "scroll":
        amount = int(params.get("miqdor") or params.get("amount") or -5)        # manfiy — pastga
        for i in range(n):
            pyautogui.scroll(amount * 100 if abs(amount) < 20 else amount)
            if i < n - 1:
                time.sleep(gap)
    elif action == "wait":
        time.sleep(max(0.0, min(float(params.get("sekund") or params.get("seconds") or 1), 120)))
    return {"done": action, "marta": n}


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


# ------------------------------------------------------------------ tarmoq (WiFi/LAN) qurilmalari
_OUI = {  # MAC prefiksi -> ishlab chiqaruvchi (qisqa ro'yxat; topilmasa bo'sh)
    "001A11": "Google", "F4F5E8": "Google", "3C5AB4": "Google", "DA A1 19": "Google",
    "FCFBFB": "Apple", "A4C361": "Apple", "001EC2": "Apple", "3C0754": "Apple", "F0DBF8": "Apple",
    "D0817A": "Apple", "A85C2C": "Apple", "BCEC5D": "Apple", "8866A5": "Apple",
    "5CF938": "Samsung", "001632": "Samsung", "E8508B": "Samsung", "C8BA94": "Samsung", "D0C1B1": "Samsung",
    "286C07": "Xiaomi", "64B473": "Xiaomi", "F8A45F": "Xiaomi", "7802F8": "Xiaomi", "FC64BA": "Xiaomi",
    "0C1DAF": "Huawei", "48435A": "Huawei", "D4616D": "Huawei", "E0247F": "Huawei",
    "50C7BF": "TP-Link", "C46E1F": "TP-Link", "A42BB0": "TP-Link", "001451": "Intel", "A0A8CD": "Intel",
    "001A2B": "ASUSTek", "2C56DC": "ASUSTek", "D850E6": "ASUSTek", "B06EBF": "ASUSTek",
    "0050F2": "Microsoft", "C83F26": "Microsoft", "001124": "Dell", "B8CA3A": "Dell",
    "000C29": "VMware", "080027": "VirtualBox", "DC A6 32": "Raspberry Pi", "B827EB": "Raspberry Pi",
    "E45F01": "Raspberry Pi", "001788": "Philips Hue", "ECFABC": "Tuya",
}
_PORTS = {22: "SSH", 80: "HTTP", 443: "HTTPS", 445: "SMB", 139: "NetBIOS", 3389: "RDP",
          5555: "ADB", 62078: "iPhone", 8009: "Chromecast", 554: "RTSP(kamera)", 9100: "Printer",
          631: "Printer", 1883: "MQTT", 8008: "Chromecast", 5353: "mDNS", 53: "DNS/Router"}


def _local_ipv4() -> str:
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80)); return s.getsockname()[0]
    except Exception:  # noqa
        return "127.0.0.1"
    finally:
        s.close()


def _ping_one(ip: str) -> bool:
    try:
        if OS == "Windows":
            cmd = ["ping", "-n", "1", "-w", "600", ip]
        else:
            cmd = ["ping", "-c", "1", "-W", "1", ip]
        return subprocess.run(cmd, capture_output=True, timeout=3).returncode == 0
    except Exception:  # noqa
        return False


def _arp_table() -> dict:
    """{ip: MAC} — tizim ARP keshidan (ping'dan keyin to'ladi)."""
    import re as _re
    out = ""
    for cmd in (["arp", "-a"], ["ip", "neigh"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=6).stdout
            if out.strip():
                break
        except Exception:  # noqa
            continue
    res = {}
    for line in out.splitlines():
        ipm = _re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", line)
        macm = _re.search(r"([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})", line)
        if ipm and macm:
            res[ipm.group(1)] = macm.group(1).replace("-", ":").lower()
    return res


def _vendor(mac: str) -> str:
    pref = mac.replace(":", "").replace("-", "").upper()[:6]
    for k, v in _OUI.items():
        if pref == k.replace(" ", ""):
            return v
    return ""


def _probe_ports(ip: str, ports=(80, 443, 22, 445, 3389, 62078, 8009, 554, 9100), timeout=0.35):
    import socket
    found = []
    for pt in ports:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            if s.connect_ex((ip, pt)) == 0:
                found.append(_PORTS.get(pt, str(pt)))
            s.close()
        except Exception:  # noqa
            pass
    return found


def network_scan(timeout: float = 25, xizmat: bool = True) -> dict:
    """Shu WiFi/LAN tarmog'idagi qurilmalar: IP, MAC (ID), nomi, ishlab chiqaruvchi, ochiq xizmatlar.
    Faqat egasining o'z tarmog'ini ko'rish uchun (Fing kabi) — begona qurilmaga kirmaydi."""
    import socket
    from concurrent.futures import ThreadPoolExecutor, as_completed
    me = _local_ipv4()
    if me.startswith("127."):
        return {"xato": "Tarmoq aniqlanmadi (WiFi/LAN ulanmagan bo'lishi mumkin)"}
    base = me.rsplit(".", 1)[0]
    hosts = [f"{base}.{i}" for i in range(1, 255)]
    alive = set()
    with ThreadPoolExecutor(max_workers=80) as ex:
        futs = {ex.submit(_ping_one, h): h for h in hosts}
        for f in as_completed(futs):
            if f.result():
                alive.add(futs[f])
    arp = _arp_table()
    alive |= set(arp.keys()) & set(hosts)        # ARP'da ko'ringan, ping'ga javob bermaganlar ham
    alive.add(me)

    def info(ip):
        try:
            nom = socket.gethostbyaddr(ip)[0]
        except Exception:  # noqa
            nom = ""
        mac = arp.get(ip, "")
        d = {"ip": ip, "mac": mac, "nomi": nom, "ishlab_chiqaruvchi": _vendor(mac) if mac else "",
             "ozim": ip == me, "router": ip.endswith(".1")}
        if xizmat and ip != me:
            d["xizmatlar"] = _probe_ports(ip)
        return d

    out = []
    with ThreadPoolExecutor(max_workers=40) as ex:
        for d in ex.map(info, sorted(alive, key=lambda x: tuple(int(p) for p in x.split(".")))):
            out.append(d)
    return {"mening_ip": me, "tarmoq": base + ".0/24", "soni": len(out), "qurilmalar": out}


def wol(mac: str, ip: str = "") -> dict:
    """Wake-on-LAN: egasining o'z qurilmasini MAC manzili bo'yicha uzoqdan yoqadi (sig'imli bo'lsa)."""
    import socket
    h = "".join(c for c in mac if c in "0123456789abcdefABCDEF")
    if len(h) != 12:
        return {"ok": False, "xato": "MAC manzil noto'g'ri (AA:BB:CC:DD:EE:FF shaklida bo'lsin)"}
    data = bytes.fromhex("f" * 12 + h * 16)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for dst in ("255.255.255.255", (ip.rsplit(".", 1)[0] + ".255") if ip else "255.255.255.255"):
        try:
            s.sendto(data, (dst, 9))
        except Exception:  # noqa
            pass
    s.close()
    return {"ok": True, "yuborildi": mac, "izoh": "Qurilma Wake-on-LAN ni qo'llasa yonadi"}


def handle(action: str, p: dict):
    if action == "ping":
        return "pong"
    if action == "screenshot":
        return screenshot(int(p.get("maxW") or p.get("max_width") or 1600), int(p.get("q") or p.get("quality") or 70))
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
        return notify(p.get("title", "HAMROH"), p.get("text", ""))
    if action == "lock":
        return lock()
    if action == "video":
        src = "kamera" if (p.get("manba") == "kamera" or p.get("kamera")) else "ekran"
        return record_video(p.get("soniya") or p.get("seconds") or 10, p.get("fps") or 10, source=src)
    if action in ("camera", "photo", "webcam"):
        return webcam_photo()
    if action in ("cam_frame", "live_cam"):
        return cam_frame(int(p.get("maxW") or p.get("max_width") or 720))
    if action in ("live_off", "cam_off"):
        return cam_close()
    if action in ("show_image", "ekranga_chiqar", "display_image"):
        return show_image(p)
    if action in ("wallpaper", "fon", "set_wallpaper"):
        return set_wallpaper(p)
    if action in ("tap", "control_click"):          # jonli boshqaruv: nisbiy koordinata bilan bosish
        return gui("click", p)
    if action == "sleep":
        return sleep_pc()
    if action in ("wake", "unlock"):
        return wake_display()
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
    if action in ("network_scan", "tarmoq", "lan", "wifi_qurilmalar", "scan_network"):
        return network_scan(float(p.get("timeout") or 25), p.get("xizmat", True) is not False)
    if action in ("wol", "wake_on_lan", "uyg'ot", "uygot"):
        return wol(p.get("mac") or p.get("id") or "", p.get("ip") or "")
    raise ValueError(f"Noma'lum amal: {action}")


# ------------------------------------------------------------------ ichki kod bilan ulash
def _ws_base(url: str) -> str:
    """https://hamroh.onrender.com yoki wss://…/ws/pc — ikkalasi ham bo'ladi."""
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
    """Qurilma 6 belgili ichki kod yaratadi va kutadi; egasi kodni HAMROH Sozlamalariga kiritgach doimiy kalit keladi."""
    import secrets
    abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = CFG.get("pair_code") or "".join(secrets.choice(abc) for _ in range(6))
    if CFG.get("pair_code") != code:          # kod saqlanadi: qayta ishga tushsa ham, internet uzilsa ham o'zgarmaydi
        CFG["pair_code"] = code
        _save_cfg()
    shown = code[:3] + "-" + code[3:]
    url = f"{_ws_base(CFG['server_url'])}/ws/pair?code={code}&turi={TURI}&name={CFG.get('name') or TURI}"
    link = CFG['server_url'].rstrip('/') + "/?ulan=" + code
    print("⏳ HAMROH serveriga ulanmoqda... (server uxlab qolgan bo'lsa 1 daqiqagacha kuting)", flush=True)
    async with websockets.connect(url, ping_interval=25, open_timeout=90) as ws:
        try:
            show_code(shown, link)            # ko'rsatishdagi xato ulanishni to'xtatmasin
        except Exception as e:  # noqa
            log.warning("Kodni ko'rsatishda xato (e'tiborsiz): %s", e)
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
        CFG["server_url"] = input("HAMROH sayt manzili (masalan https://hamroh.onrender.com): ").strip()
        _save_cfg()


def _show(code, link=None):
    line = "=" * 56
    msg = f"\n{line}\n  HAMROH ICHKI KODI:   {code}\n"
    if link:
        msg += (f"\n  ENG OSONI — shu havolani brauzerda oching (HAMROH'ga kirgan bo'lsangiz\n"
                f"  noutbuk o'zi ulanadi, kod yozish shart emas):\n  {link}\n")
    msg += ("\n  Yoki: HAMROH → Telefon va noutbuk → «Qurilma ulash» ga kodni kiriting.\n"
            f"  Kod siz ulamaguningizcha amal qiladi.\n{line}\n")
    print(msg, flush=True)
    try:
        notify("HAMROH ulash havolasi", link or code)
    except Exception:  # noqa
        pass


# ------------------------------------------------------------------ "HAMROH, ..." (uyg'otuvchi so'z)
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
    try:                                     # bir nechta variant: "HAMROH" birinchisida bo'lmasa ham topiladi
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
        f = Path(tempfile.gettempdir()) / "hamroh_javob.mp3"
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
        _REC["off"] = "Nutq tanish kutubxonasi yo'q (SpeechRecognition) — HAMROH.exe ni o'rnating"
        return None
    try:
        import sounddevice as sd
        sd.query_devices(kind="input")                           # mikrofon bormi
    except ImportError:
        try:
            import pyaudio  # noqa: F401
        except ImportError:
            log.warning("Ovoz rejimi o'chiq: 'pip install sounddevice numpy' kerak")
            _REC["off"] = "Mikrofon kutubxonasi yo'q (sounddevice) — HAMROH.exe ni o'rnating"
            return None
    except Exception as e:  # noqa
        log.warning("Mikrofon topilmadi yoki ruxsat yo'q (Windows: Sozlamalar → Maxfiylik → Mikrofon → "
                    "«Ish stoli ilovalariga ruxsat»): %s", e)
        _REC["off"] = ("Mikrofon topilmadi yoki ruxsat yo'q — Windows Sozlamalar → Maxfiylik → Mikrofon → "
                       "«Ish stoli ilovalariga ruxsat» ni yoqing")
        return None
    from hamroh_ovoz import Wake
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
    """Kompyuter uyquga ketib HAMROH uzilib qolmasligi uchun (ekran o'chishi mumkin). O'chirish: config "uyqusiz": false."""
    if OS != "Windows" or CFG.get("uyqusiz") is False:
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except Exception as e:  # noqa
        log.warning("Uyqusiz rejim yoqilmadi: %s", e)


# ------------------------------------------------------------------ o'zini-yangilash (yangi imkoniyatlar qayta o'rnatishsiz)
def _http_get(url: str, timeout: int = 60) -> bytes:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "HAMROH-agent"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 (o'z serveriga)
        return r.read()


def _remote_build() -> int:
    try:
        txt = _http_get(CFG["server_url"].rstrip("/") + "/o/hamroh-exe-versiya", 20).decode("utf-8", "ignore")
        return int((txt.strip() or "0").split()[0])
    except Exception as e:  # noqa
        log.info("Yangilanish tekshirilmadi (e'tiborsiz): %s", e)
        return 0


def _apply_update() -> bool:
    """Yangi HAMROH.exe ni yuklab olib, o'zini almashtiradi va qayta ishga tushadi (faqat Windows .exe)."""
    exe = Path(sys.executable)
    newf = BASE / "HAMROH-yangi.exe"
    data = _http_get(CFG["server_url"].rstrip("/") + "/o/hamroh.exe", 300)
    if len(data) < 2_000_000 or data[:2] != b"MZ":           # haqiqiy .exe emas (xato sahifa yoki chala yuklangan)
        log.warning("Yangilash fayli yaroqsiz (%d bayt) — o'tkazib yuborildi", len(data))
        return False
    newf.write_bytes(data)
    bat = BASE / "_yangila.bat"
    bat.write_text(                                           # jarayon tugaguncha kutadi, .exe ni almashtiradi, qayta yoqadi
        "@echo off\r\n"
        "ping 127.0.0.1 -n 3 >nul\r\n"
        f':w\r\nmove /y "{newf}" "{exe}" >nul 2>&1 || (ping 127.0.0.1 -n 2 >nul & goto w)\r\n'
        f'start "" "{exe}"\r\n'
        'del "%~f0"\r\n', encoding="utf-8")
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return True


async def self_update_loop():
    """Har 5 daqiqada yangi versiyani tekshiradi; chiqsa o'zi yuklab, almashib, qayta ishga tushadi."""
    if not (FROZEN and OS == "Windows"):      # manbadan ishlayotgan (dev / mac / linux) git bilan yangilanadi
        return
    await asyncio.sleep(30)
    while True:
        try:
            rb = await asyncio.to_thread(_remote_build)
            if rb and rb > AGENT_BUILD:
                log.info("Yangi versiya topildi (%s > %s) — yuklab olinmoqda...", rb, AGENT_BUILD)
                if await asyncio.to_thread(_apply_update):
                    try:
                        notify("HAMROH yangilandi", "Yangi imkoniyatlar qo'shildi — qayta ishga tushmoqda.")
                    except Exception:  # noqa
                        pass
                    log.info("Yangilandi, qayta ishga tushmoqda.")
                    os._exit(0)               # _yangila.bat yangi .exe ni ishga tushiradi
        except Exception as e:  # noqa
            log.info("Yangilanish xatosi (e'tiborsiz): %s", e)
        await asyncio.sleep(300)      # har 5 daqiqada


async def main():
    setup_server_url()
    keep_awake()
    await pair_loop()
    if "--pair-only" in sys.argv:          # install.bat: faqat ulash (kod ekranda ko'rinadi), keyin fon rejimida ishlaydi
        return
    url = _agent_url()
    wake = make_wake()
    if wake:
        wake.start()
    asyncio.create_task(self_update_loop())      # yangi imkoniyatlar qayta o'rnatishsiz qo'shiladi
    while True:
        sender = None
        try:
            async with websockets.connect(url, max_size=50 * 1024 * 1024, ping_interval=25) as ws:
                log.info("Serverga ulandi: %s", CFG["server_url"])
                await ws.send(json.dumps({"type": "hello", "info": {"turi": "noutbuk", "host": platform.node(),
                                                                    "os": OS, "py": sys.version[:6], "ovoz": bool(wake),
                                                                    "ilova": "HAMROH.exe" if FROZEN else "Python agent",
                                                                    "versiya": AGENT_BUILD,
                                                                    "ovoz_holat": "Tinglamoqda" if wake else _REC.get("off", "")}}))
                if wake:
                    sender = asyncio.create_task(wake.sender(ws))
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg.get("type") == "say" and wake:
                        asyncio.create_task(wake.on_say(msg))
                        continue
                    if msg.get("type") != "call":
                        continue
                    log.info("Buyruq: %s", msg["action"])
                    try:
                        data = await asyncio.to_thread(handle, msg["action"], msg.get("params") or {})
                        res = {"type": "result", "id": msg["id"], "ok": True, "data": data}
                    except Exception as e:  # noqa
                        res = {"type": "result", "id": msg["id"], "ok": False, "error": f"{type(e).__name__}: {e}"}
                    await ws.send(json.dumps(res, ensure_ascii=False, default=str))
        except Exception as e:  # noqa
            if _rejected(e):                      # kalit bekor qilingan / yaroqsiz — qayta ulash kodi chiqadi
                log.warning("Server bu qurilma kalitini qabul qilmadi — yangi ulash kodi ko'rsatiladi")
                CFG["secret"] = ""
                _save_cfg()
                await pair_loop()
                url = _agent_url()
                continue
            log.warning("Ulanish uzildi (%s). 10 soniyadan keyin qayta urinish...", e)
            await asyncio.sleep(10)
        finally:
            if sender:
                sender.cancel()


if __name__ == "__main__":
    asyncio.run(main())
