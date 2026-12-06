"""HAMROH telefon agenti — Android telefonda Termux ichida ishlaydi.

Kerak: Termux va Termux:API ilovalari (F-Droid yoki GitHub dan), `pkg install termux-api python`.
Telefon serverga xavfsiz WebSocket orqali ulanadi va egasi buyrug'i bilan: batareya, joylashuv, bildirishnoma,
sayt/ilova ochish, bufer, fonar, ovoz balandligi, tebranish, ovoz bilan aytish, kamera rasmi, Wi-Fi, kontakt qidirish,
SMS va qo'ng'iroqlar ro'yxati, SMS yuborish va qo'ng'iroq qilish (bu ikkisi server tomonida egasidan tasdiq so'ralgandan keyin).

Ishga tushirish:  python hamroh_phone.py      (yoki: bash install.sh — telefon yoqilganda o'zi ishga tushadi)
"""
import asyncio
import base64
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import websockets

BASE = Path(__file__).resolve().parent
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler(BASE / "agent.log", encoding="utf-8"), logging.StreamHandler()])
TURI = "telefon"
log = logging.getLogger("hamroh-tel")


def sh(*cmd: str, timeout: int = 40, stdin: str | None = None) -> str:
    r = subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout, input=stdin)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or f"{cmd[0]} xato").strip()[:400] +
                           " (Termux:API ilovasi o'rnatilganmi va ruxsat berilganmi?)")
    return r.stdout.strip()


API_HINT = ("Telefon buyruqni qabul qildi, lekin Termux:API ishlamayapti — shuning uchun hech narsa o'zgarmadi. Tuzatish: "
            "1) «Termux:API» ilovasini Termux bilan BIR joydan o'rnating (ikkalasi ham F-Droid'dan; Play Market'dagisi ishlamaydi); "
            "2) Termux'da: pkg install termux-api; 3) Telefon Sozlamalari → Ilovalar → Termux:API → Ruxsatlar: Kamera, "
            "Joylashuv, Kontaktlar, SMS, Telefon — hammasiga ruxsat; Batareya → «Cheklanmagan»; 4) Termux'ni yopib qayta oching.")
_API = {"ok": False}


def api_ok() -> bool:
    """Termux:API haqiqatan ishlayaptimi (batareya holati JSON qaytadimi). Muvaffaqiyat eslab qolinadi."""
    if _API["ok"]:
        return True
    try:
        out = subprocess.run(["termux-battery-status"], capture_output=True, text=True, timeout=15).stdout.strip()
        _API["ok"] = bool(out) and "percentage" in out
    except Exception:  # noqa
        _API["ok"] = False
    return _API["ok"]


def js(*cmd: str, timeout: int = 40):
    out = sh(*cmd, timeout=timeout)
    if not out and cmd[0] != "termux-sms-list":
        raise RuntimeError(API_HINT)
    try:
        return json.loads(out) if out else {}
    except json.JSONDecodeError:
        return {"text": out}


def photo():
    f = Path(tempfile.gettempdir()) / "hamroh_photo.jpg"
    f.unlink(missing_ok=True)
    sh("termux-camera-photo", "-c", str(CFG.get("camera", 0)), str(f), timeout=30)
    if not f.exists() or f.stat().st_size < 2000:
        raise RuntimeError("Kamera rasm olmadi. Telefon Sozlamalari → Ilovalar → Termux:API → Ruxsatlar → Kamera ga ruxsat bering. "
                           + ("" if api_ok() else API_HINT))
    try:
        from PIL import Image
        img = Image.open(f)
        img.thumbnail((1600, 1600))
        img.save(f, "JPEG", quality=75)
    except Exception:  # noqa — Pillow bo'lmasa asl rasm
        pass
    data = base64.b64encode(f.read_bytes()).decode()
    f.unlink(missing_ok=True)
    return {"image_b64": data, "mime": "image/jpeg"}


# Mashhur ilovalar: nomi -> (paket, ochish havolasi yoki tizim amali)
APPS = {
    "youtube": ("com.google.android.youtube", "https://www.youtube.com"),
    "telegram": ("org.telegram.messenger", "tg://"), "instagram": ("com.instagram.android", "https://www.instagram.com"),
    "whatsapp": ("com.whatsapp", "whatsapp://"), "tiktok": ("com.zhiliaoapp.musically", "https://www.tiktok.com"),
    "facebook": ("com.facebook.katana", "https://www.facebook.com"), "chrome": ("com.android.chrome", "https://www.google.com"),
    "google": ("com.google.android.googlequicksearchbox", "https://www.google.com"),
    "xarita": ("com.google.android.apps.maps", "geo:0,0?q="), "maps": ("com.google.android.apps.maps", "geo:0,0?q="),
    "yandex": ("ru.yandex.yandexmaps", "yandexmaps://"), "gmail": ("com.google.android.gm", "mailto:"),
    "play market": ("com.android.vending", "market://search?q=a"), "spotify": ("com.spotify.music", "spotify:"),
    "kamera": ("", "#android.media.action.STILL_IMAGE_CAMERA"), "camera": ("", "#android.media.action.STILL_IMAGE_CAMERA"),
    "sozlamalar": ("", "#android.settings.SETTINGS"), "settings": ("", "#android.settings.SETTINGS"),
    "qo'ng'iroq": ("", "#android.intent.action.DIAL"), "telefon": ("", "#android.intent.action.DIAL"),
    "galereya": ("", "content://media/external/images/media"), "kalkulyator": ("com.google.android.calculator", ""),
    "click": ("air.com.ssdsoftwaresolutions.clickuz", ""), "payme": ("uz.dida.payme", ""),
}
BG_HINT = (" Android orqa fondan oyna ochishni bloklagan bo'lishi mumkin: Sozlamalar → Ilovalar → Termux → "
           "«Boshqa ilovalar ustida ko'rsatish» (Display over other apps) ni yoqing.")


def _am(*args: str) -> str:
    """am start; ba'zi telefonlarda --user 0 shart. Android jim rad etishi mumkin — natija "yuborildi" deb qaytadi."""
    last = ""
    for extra in ((), ("--user", "0")):
        out = sh("am", "start", *extra, *args, timeout=20)
        if not ("Error" in out or "not found" in out.lower() or "Exception" in out):
            return out
        last = out
    raise RuntimeError(last[:300])


def _tap_hint(title: str, cmd: list[str]):
    """Zaxira: bildirishnoma — Android oynani bloklagan bo'lsa ham bitta bosish bilan ochiladi."""
    if CFG.get("ochish_bildirishnoma") is False:
        return
    try:
        sh("termux-notification", "--id", "hamroh-och", "--title", "HAMROH: " + title, "--content",
           "Ochilmagan bo'lsa — shu yerni bosing", "--action", " ".join(cmd), "--priority", "high", timeout=10)
    except Exception:  # noqa
        pass


def _sent(what: str) -> dict:
    return {"yuborildi": what, "holat": "telefonga ochish buyrug'i yuborildi",
            "eslatma": "Ekranda ochilmagan bo'lsa sababi — Termux'ga «Boshqa ilovalar ustida ko'rsatish» ruxsati berilmagan "
                       "(Sozlamalar → Ilovalar → Termux). Bildirishnomadagi tugma orqali ham ochsa bo'ladi."}


def open_url(url: str):
    url = url.strip()
    if not url:
        raise ValueError("url kerak")
    if "://" not in url and not url.startswith(("geo:", "tel:", "mailto:", "market:")):
        url = "https://" + url
    errs = []
    for fn in (lambda: _am("-a", "android.intent.action.VIEW", "-d", url), lambda: sh("termux-open-url", url)):
        try:
            fn()
            _tap_hint(url[:60], ["termux-open-url", url])
            return _sent(url)
        except Exception as e:  # noqa
            errs.append(str(e)[:200])
    raise RuntimeError("Ochilmadi: " + "; ".join(errs) + BG_HINT)


def open_app(name: str):
    key = name.strip().lower()
    pkg, link = APPS.get(key, (name.strip(), ""))
    for k, v in APPS.items():                 # "YouTube ilovasi", "telegramni och" kabi
        if not link and k in key:
            pkg, link = v
    if link.startswith("#"):
        _am("-a", link[1:])
        return {"opened": key}
    errs = []
    if pkg and "." in pkg:
        try:
            if "/" in pkg:
                _am("-n", pkg)
            else:
                _am("-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-p", pkg)
            _tap_hint(key, ["am", "start", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-p", pkg])
            return _sent(key)
        except Exception as e:  # noqa
            errs.append(str(e)[:200])
    if link:
        try:
            return {**open_url(link), "ilova": key}
        except Exception as e:  # noqa
            errs.append(str(e)[:200])
    if not errs:
        raise ValueError(f"'{name}' ilovasi topilmadi — paket nomini ayting (masalan com.google.android.youtube)")
    raise RuntimeError("Ilova ochilmadi: " + "; ".join(errs) + BG_HINT)


NO_API = {"ping", "open_url", "open_app"}


def handle(action: str, p: dict):
    if action == "ping":
        return "pong"
    if action not in NO_API and not api_ok():
        raise RuntimeError(API_HINT)
    if action == "battery":
        return js("termux-battery-status")
    if action == "location":
        return js("termux-location", "-p", p.get("provider", "network"), "-r", "once", timeout=60)
    if action == "notify":
        sh("termux-notification", "--title", p.get("title", "HAMROH"), "--content", p.get("text", ""),
           "--priority", "high", "--id", "hamroh")
        return {"shown": True}
    if action == "open_url":
        return open_url(p.get("url") or p.get("link") or "")
    if action == "open_app":
        return open_app(p.get("package") or p.get("name") or p.get("nomi") or "")
    if action == "clipboard_get":
        return {"text": sh("termux-clipboard-get")[:5000]}
    if action == "clipboard_set":
        sh("termux-clipboard-set", stdin=p.get("text", ""))
        return {"copied": True}
    if action == "torch":
        sh("termux-torch", "on" if p.get("on", True) else "off")
        return {"torch": bool(p.get("on", True))}
    if action == "volume":
        sh("termux-volume", p.get("stream", "music"), str(max(0, min(15, int(p.get("level", 8))))))
        return {"volume": p.get("level", 8)}
    if action == "vibrate":
        sh("termux-vibrate", "-d", str(int(p.get("ms", 600))))
        return {"vibrated": True}
    if action == "tts":
        sh("termux-tts-speak", p.get("text", ""), timeout=90)
        return {"spoken": True}
    if action == "photo":
        return photo()
    if action == "wifi_info":
        return js("termux-wifi-connectioninfo")
    if action == "contacts":
        q = (p.get("q") or "").lower()
        rows = js("termux-contact-list") or []
        rows = [c for c in rows if not q or q in (c.get("name") or "").lower() or q in (c.get("number") or "")]
        return rows[:50]
    if action == "sms_list":
        return js("termux-sms-list", "-l", str(int(p.get("soni", 10))), "-t", p.get("tur", "inbox"))
    if action == "call_log":
        return js("termux-call-log", "-l", str(int(p.get("soni", 10))))
    if action == "sms_send":
        if not CFG.get("allow_sms", True):
            raise PermissionError("SMS yuborish o'chirilgan (config.json -> allow_sms)")
        sh("termux-sms-send", "-n", str(p["raqam"]), p.get("text", ""))
        return {"sent_to": p["raqam"]}
    if action == "call":
        if not CFG.get("allow_call", True):
            raise PermissionError("Qo'ng'iroq o'chirilgan (config.json -> allow_call)")
        sh("termux-telephony-call", str(p["raqam"]))
        return {"calling": p["raqam"]}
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
    print("⏳ HAMROH serveriga ulanmoqda... (server uxlab qolgan bo'lsa 1 daqiqagacha kuting)", flush=True)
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
        CFG["server_url"] = input("HAMROH sayt manzili (masalan https://hamroh.onrender.com): ").strip()
        _save_cfg()


def _show(code):
    line = "=" * 40
    print(f"\n{line}\n  HAMROH ICHKI KODI:  {code}\n  HAMROH ilovasi → Telefon va noutbuk →\n  «Qurilma ulash» ga kiriting.\n{line}\n", flush=True)
    try:
        sh("termux-notification", "--title", "HAMROH ichki kodi", "--content", code, "--id", "hamroh-pair", timeout=5)
    except Exception:  # noqa
        pass


# ------------------------------------------------------------------ "HAMROH, ..." (uyg'otuvchi so'z, ixtiyoriy)
def mic_listen() -> str | None:
    """Android nutq tanish (Termux:API). Har tinglashda tizim oynasi qisqa ko'rinadi."""
    t = sh("termux-speech-to-text", timeout=40).strip()
    return t.splitlines()[-1] if t else None


def play_audio(audio: bytes | None, text: str):
    import time
    if audio:
        f = BASE / "javob.mp3"
        f.write_bytes(audio)
        sh("termux-media-player", "play", str(f), timeout=10)
        time.sleep(1)
        for _ in range(240):
            if "playing" not in sh("termux-media-player", "info", timeout=10).lower():
                return
            time.sleep(0.5)
        return
    if text:
        sh("termux-tts-speak", text, timeout=90)


BUYRUQ = BASE / "buyruq.txt"       # Termux:Widget tugmasi ("HAMROH") aytilgan gapni shu faylga yozadi


def make_wake():
    """Doimiy tinglash (config "ovoz": true) ixtiyoriy; ekrandagi HAMROH tugmasi (widget) doim ishlaydi."""
    from hamroh_ovoz import Wake
    listen = mic_listen if ("--ovoz" in sys.argv or CFG.get("ovoz") is True) else None
    return Wake(listen, play_audio)


async def watch_widget(wake):
    while True:
        await asyncio.sleep(0.5)
        if BUYRUQ.exists():
            try:
                text = BUYRUQ.read_text(encoding="utf-8").strip()
                BUYRUQ.unlink()
            except Exception:  # noqa
                continue
            if text:
                log.info("Tugma orqali buyruq: %s", text)
                from hamroh_ovoz import split_wake
                wake.queue.put_nowait(split_wake(text) or text)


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


async def main():
    setup_server_url()
    await pair_loop()
    if "--pair-only" in sys.argv:          # setup.sh: faqat ulash, keyin fon rejimida ishga tushiriladi
        return
    url = _agent_url()
    try:
        sh("termux-wake-lock", timeout=5)          # Android uxlatib qo'ymasligi uchun
    except Exception:  # noqa
        pass
    wake = make_wake()
    wake.start()
    asyncio.create_task(watch_widget(wake))
    while True:
        sender = None
        try:
            async with websockets.connect(url, max_size=30 * 1024 * 1024, ping_interval=25) as ws:
                log.info("Serverga ulandi: %s", CFG["server_url"])
                await ws.send(json.dumps({"type": "hello", "info": {"turi": "telefon", "os": "Android/Termux", "termux_api": api_ok(),
                                                                    "model": os.environ.get("HOSTNAME", ""), "ovoz": bool(wake)}}))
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
            log.warning("Ulanish uzildi (%s). 15 soniyadan keyin qayta urinish...", e)
            await asyncio.sleep(15)
        finally:
            if sender:
                sender.cancel()


if __name__ == "__main__":
    asyncio.run(main())
