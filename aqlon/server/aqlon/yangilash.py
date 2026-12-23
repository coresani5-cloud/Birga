"""Qurilma ilovalarini masofadan yangilash (qayta o'rnatishsiz).

- Eng yangi versiya: relizdagi `windows-versiya.txt` / `android-versiya.txt` (GitHub Actions har yig'ishda yozadi).
- Kompyuter (MUDIR.exe): yangi agentda `self_update` amali; ESKI agentda (unda bu amal yo'q) — `run_command` orqali
  %TEMP% ga kichik .bat yoziladi: Windows `curl.exe` bilan yangi exe yuklanadi, MUDIR to'xtatilib almashtiriladi va qayta
  ishga tushadi (natija `%LOCALAPPDATA%/MUDIR/yangilash.log`, qayta ulanmasa server o'qib logga yozadi). Ulanish kaliti
  `%LOCALAPPDATA%/MUDIR/config.json` da qoladi — qayta ulash shart emas.
- Avtomatik: kompyuter ulanganda versiyasi eski bo'lsa o'zi yangilanadi (har 5 daqiqada tekshiriladi, bir kompyuterga 15 daqiqada ko'pi bilan 1 urinish).
  `kv conn:sozlama` -> `avto_yangilash` (standart yoqiq).
- Telefon: Android ilovani jimgina o'rnatib bo'lmaydi — telefonda yangi APK yuklab olish sahifasi ochiladi, egasi «O'rnatish» bosadi.
"""
import asyncio
import logging
import os
import time

import httpx

from . import db

log = logging.getLogger("aqlon.yangilash")
RELEASE_URL = os.getenv("MUDIR_RELEASE_URL", "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest")
_cache: dict = {}
_tried: dict = {}
_old_since: dict = {}                 # qurilma qachondan beri eski versiyada (o'zi yangilanishini kutish uchun)
RETRY_SEC = 15 * 60          # bir qurilmaga 15 daqiqada ko'pi bilan 1 urinish



UPDATE_BAT = """@echo off
set MUDIRYDIR=%LOCALAPPDATA%\\MUDIR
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


def _esc(line: str) -> str:
    """cmd `echo` uchun: qo'shtirnoqdan tashqaridagi > & | belgilarini ^ bilan himoyalash."""
    out, quoted = [], False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        if not quoted and ch in "<>&|^()":
            out.append("^")
        out.append(ch)
    return out and "".join(out) or ""


def update_command(url: str = "") -> str:
    """Eski agent uchun `run_command` (cmd): %TEMP% ga kichik .bat yozadi va uni alohida oynada ishga tushiradi —
    Windows'ning o'z `curl.exe` si bilan yuklaydi, MUDIR ni to'xtatib almashtiradi va qayta ishga tushiradi.
    Natija `%LOCALAPPDATA%\\MUDIR\\yangilash.log` da (server keyin o'qib logga yozadi)."""
    bat = UPDATE_BAT.replace("__URL__", url or f"{RELEASE_URL}/MUDIR.exe")
    lines = [ln for ln in bat.splitlines() if ln]
    bat_path = "%PUBLIC%\\mudir_yangilash.bat"          # bo'sh joysiz yo'l — schtasks /tr uchun
    writer = "(" + "& ".join("echo " + _esc(ln) for ln in lines) + f')> "{bat_path}"'
    # Task Scheduler orqali: yangilovchi MUDIR jarayonidan butunlay mustaqil (MUDIR to'xtaganda u ham o'lib qolmaydi)
    return (writer + f' & (schtasks /create /f /tn "MUDIR yangilash" /sc once /st 00:00 /tr {bat_path} >nul 2>&1'
            f' && schtasks /run /tn "MUDIR yangilash" >nul 2>&1 || start "MUDIR yangilanmoqda" /min "{bat_path}")')


LOG_CMD = r'type "%LOCALAPPDATA%\MUDIR\yangilash.log"'


async def latest(kind: str = "windows") -> str:
    """Relizdagi eng yangi versiya ("1.57"), 10 daqiqa kesh; bilinmasa ""."""
    if not RELEASE_URL or os.getenv("MUDIR_UPDATE_CHECK", "1") == "0":
        return ""
    c = _cache.get(kind)
    if c and time.time() - c[1] < 240:
        return c[0]
    v = ""
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as cl:
            r = await cl.get(f"{RELEASE_URL}/{kind}-versiya.txt")
        if r.status_code == 200 and len(r.text) < 40:
            v = r.text.strip()
    except Exception as e:  # noqa
        log.info("versiya olinmadi: %s", type(e).__name__)
    _cache[kind] = (v, time.time())  # 4 daqiqa kesh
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
    res = await hub.call("run_command", {"cmd": update_command()}, pc=name, timeout=60)      # hamma versiyada bor
    if not res.get("ok"):                                                                      # buyruq bloklangan bo'lsa
        res = await hub.call("self_update", {"url": f"{RELEASE_URL}/MUDIR.exe"}, pc=name, timeout=40)
    db.audit("server", "qurilma_yangilash", {"qurilma": name, "ok": res.get("ok"), "xato": res.get("error")})
    log.info("Qurilma %s yangilash buyrug'i: ok=%s %s", name, res.get("ok"), str(res.get("data") or res.get("error"))[:300])
    if res.get("ok"):
        res["izoh"] = "Yangilanmoqda: yangi MUDIR yuklab olinib, 1–3 daqiqada o'zi qayta ulanadi"
        ws = hub.agents.get(name)
        t = asyncio.create_task(_follow_up(name, ws))
        _tasks.add(t)
        t.add_done_callback(_tasks.discard)
    return res


_tasks: set = set()


async def _follow_up(name: str, ws, wait: float = 240) -> None:
    """Yangilash buyrug'idan keyin qurilma qayta ulanmagan bo'lsa — sababini (yangilash.log) o'qib logga yozadi."""
    from .pc_hub import hub
    await asyncio.sleep(wait)
    if hub.agents.get(name) is not ws:          # qayta ulandi — yangilandi
        log.info("Qurilma %s qayta ulandi (versiya: %s)", name, version_of(hub.info.get(name) or {}) or "?")
        return
    r = await hub.call("run_command", {"cmd": LOG_CMD}, pc=name, timeout=30)
    d = r.get("data") or {}
    text = (d.get("out") or "") + (d.get("err") or "") if isinstance(d, dict) else str(d)
    msg = (text or r.get("error") or "log yo'q").strip()[:600]
    (hub.info.setdefault(name, {}))["yangilash_xato"] = msg
    log.warning("Qurilma %s yangilanmadi. yangilash.log: %s", name, msg)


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
    if not outdated(version_of(info), new):
        _old_since.pop(name, None)
        return
    if time.time() - _tried.get(name, 0) < RETRY_SEC:
        return
    # Yangi agent (1.20+) o'zini o'zi yangilaydi (auto_update_loop, har 5 daq). Server ham buyruq bersa ikki yangilovchi
    # bir vaqtda ishlab, bir-birining MUDIR.exe sini buzishi mumkin — server faqat agent 60 daqiqada o'zi uddalamasa aralashadi.
    since = _old_since.setdefault(name, time.time())
    if not outdated(version_of(info), "1.20") and time.time() - since < 60 * 60:
        return
    log.info("Qurilma %s eski (%s < %s) — avtomatik yangilanmoqda", name, version_of(info) or "?", new)
    r = await update(name)
    log.info("Qurilma %s yangilash: %s", name, r.get("izoh") or r.get("error"))


async def check_all() -> None:
    """Scheduler: ulangan kompyuterlardan eskisi bo'lsa yangilanadi (yangi versiya chiqqanda ulanishni kutmasdan)."""
    from .pc_hub import hub
    for name in list(hub.agents):
        try:
            if hub.kind(name) != "telefon":
                await on_connect(name, wait=0)
            else:
                await phone_check(name)
        except Exception as e:  # noqa
            log.warning("yangilash tekshiruvi (%s): %s", name, e)


async def phone_check(name: str) -> None:
    """Eski telefon ilovasi (o'zini tekshira olmaydigan): har yangi versiyada BIR MARTA telefonda APK yuklab olish ochiladi."""
    from .pc_hub import hub
    if not auto_enabled():
        return
    info = hub.info.get(name) or {}
    new = await latest("android")
    if not outdated(version_of(info), new):
        return
    key = f"yangilash_tel:{name}"
    if db.kv_get(key) == new:
        return
    db.kv_set(key, new, sync=False)
    r = await update(name)
    log.info("Telefon %s eski (%s < %s): %s", name, version_of(info) or "?", new, r.get("izoh") or r.get("error"))
