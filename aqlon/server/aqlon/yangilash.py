"""Qurilma ilovalarini masofadan yangilash (qayta o'rnatishsiz).

- Eng yangi versiya: relizdagi `windows-versiya.txt` / `android-versiya.txt` (GitHub Actions har yig'ishda yozadi).
- Kompyuter (MUDIR.exe): yangi agentda `self_update` amali; ESKI agentda (unda bu amal yo'q) — `run_command` orqali xuddi
  shu PowerShell skripti: yangi exe ni yuklaydi, eskisini to'xtatib almashtiradi va qayta ishga tushiradi. Ulanish kaliti
  `%LOCALAPPDATA%/MUDIR/config.json` da qoladi — qayta ulash shart emas.
- Avtomatik: kompyuter ulanganda versiyasi eski bo'lsa o'zi yangilanadi (bir kompyuterga 3 soatda ko'pi bilan 1 urinish).
  `kv conn:sozlama` -> `avto_yangilash` (standart yoqiq).
- Telefon: Android ilovani jimgina o'rnatib bo'lmaydi — telefonda yangi APK yuklab olish sahifasi ochiladi, egasi «O'rnatish» bosadi.
"""
import asyncio
import base64
import logging
import os
import time

import httpx

from . import db

log = logging.getLogger("aqlon.yangilash")
RELEASE_URL = os.getenv("MUDIR_RELEASE_URL", "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest")
_cache: dict = {}
_tried: dict = {}
RETRY_SEC = 3 * 3600

UPDATE_PS = r"""
$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$p = Get-Process MUDIR -ErrorAction SilentlyContinue | Where-Object { $_.Path } | Select-Object -First 1
$exe = if ($p) { $p.Path } else { Join-Path $env:LOCALAPPDATA 'MUDIR\MUDIR.exe' }
$d = Split-Path $exe; $new = Join-Path $d 'MUDIR.new.exe'
Invoke-WebRequest -UseBasicParsing -Uri '__URL__' -OutFile $new
if ((Get-Item $new).Length -lt 20MB) { Remove-Item $new -Force; exit 1 }
Start-Sleep 2
Get-Process MUDIR -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 3
Move-Item -Force $new $exe
Start-Process $exe -ArgumentList '--yashirin'
"""


def update_command() -> str:
    """Eski agent uchun `run_command` (cmd) buyrug'i: yangilovchi PowerShell alohida, yashirin jarayonda ishga tushadi."""
    enc = base64.b64encode(UPDATE_PS.replace("__URL__", f"{RELEASE_URL}/MUDIR.exe").encode("utf-16-le")).decode()
    inner = f"-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -EncodedCommand {enc}"
    return ("powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "
            f"\"Start-Process powershell -WindowStyle Hidden -ArgumentList '{inner}'\"")


async def latest(kind: str = "windows") -> str:
    """Relizdagi eng yangi versiya ("1.57"), 10 daqiqa kesh; bilinmasa ""."""
    if not RELEASE_URL or os.getenv("MUDIR_UPDATE_CHECK", "1") == "0":
        return ""
    c = _cache.get(kind)
    if c and time.time() - c[1] < 600:
        return c[0]
    v = ""
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as cl:
            r = await cl.get(f"{RELEASE_URL}/{kind}-versiya.txt")
        if r.status_code == 200 and len(r.text) < 40:
            v = r.text.strip()
    except Exception as e:  # noqa
        log.info("versiya olinmadi: %s", type(e).__name__)
    _cache[kind] = (v, time.time())
    return v


def version_of(info: dict) -> str:
    """Qurilma versiyasi: kompyuter — hello `versiya`; telefon — `ilova` "MUDIR 1.57"."""
    v = str((info or {}).get("versiya") or "")
    if not v and str((info or {}).get("ilova") or "").startswith("MUDIR "):
        v = str(info["ilova"]).split(" ", 1)[1]
    return "" if v in ("dev", "") else v


def _num(v: str) -> tuple:
    try:
        return tuple(int(x) for x in v.split("."))
    except Exception:  # noqa
        return (0,)


def outdated(have: str, new: str) -> bool:
    return bool(new) and (not have or _num(have) < _num(new))


def auto_enabled() -> bool:
    return (db.kv_get("conn:sozlama") or {}).get("avto_yangilash", True) is not False


async def update(name: str) -> dict:
    """Bitta qurilmani yangilash."""
    from .pc_hub import hub
    if name not in hub.agents:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    info = hub.info.get(name) or {}
    if hub.kind(name) == "telefon":
        res = await hub.call("open_url", {"url": f"{RELEASE_URL}/MUDIR.apk"}, pc=name, timeout=30)
        if res.get("ok"):
            res["izoh"] = "Telefonda yangi MUDIR yuklab olinmoqda — tugagach bildirishnomadan «O'rnatish» ni bosing"
        return res
    if str(info.get("os") or "Windows") != "Windows" or "exe" not in str(info.get("ilova") or "MUDIR.exe").lower():
        return {"ok": False, "error": "Bu kompyuterda MUDIR.exe emas (Python agent) — yangilash faqat MUDIR.exe uchun"}
    _tried[name] = time.time()
    res = await hub.call("self_update", {"url": f"{RELEASE_URL}/MUDIR.exe"}, pc=name, timeout=40)
    if not res.get("ok") and "Noma'lum amal" in str(res.get("error")):
        res = await hub.call("run_command", {"cmd": update_command()}, pc=name, timeout=60)
    db.audit("server", "qurilma_yangilash", {"qurilma": name, "ok": res.get("ok"), "xato": res.get("error")})
    if res.get("ok"):
        res["izoh"] = "Yangilanmoqda: yangi MUDIR yuklab olinib, 1–3 daqiqada o'zi qayta ulanadi"
    return res


async def on_connect(name: str, wait: float = 5) -> None:
    """Kompyuter ulanganda: versiyasi eski bo'lsa (va avto yoqiq bo'lsa) o'zi yangilanadi."""
    from .pc_hub import hub
    if wait:
        await asyncio.sleep(wait)
    if name not in hub.agents or hub.kind(name) == "telefon" or not auto_enabled():
        return
    info = hub.info.get(name) or {}
    if "exe" not in str(info.get("ilova") or "").lower():
        return
    new = await latest("windows")
    if not outdated(version_of(info), new) or time.time() - _tried.get(name, 0) < RETRY_SEC:
        return
    log.info("Qurilma %s eski (%s < %s) — avtomatik yangilanmoqda", name, version_of(info) or "?", new)
    r = await update(name)
    log.info("Qurilma %s yangilash: %s", name, r.get("izoh") or r.get("error"))


async def check_all() -> None:
    """Scheduler: ulangan kompyuterlardan eskisi bo'lsa yangilanadi (yangi versiya chiqqanda ulanishni kutmasdan)."""
    from .pc_hub import hub
    for name in list(hub.agents):
        if hub.kind(name) != "telefon":
            try:
                await on_connect(name, wait=0)
            except Exception as e:  # noqa
                log.warning("yangilash tekshiruvi (%s): %s", name, e)
