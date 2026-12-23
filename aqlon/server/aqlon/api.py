"""Boshliq ilovasi (noutbuk + telefon PWA) uchun API."""
import asyncio
import base64
import hmac
import logging
import os
import time
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, Body, File, Header, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, media, ops, speech_uz, voice
from .agent import core, llm
from .analytics import forecast, reports
from .config import settings
from .integrations import hodim, instagram, onec
from .pc_hub import hub
from .sync import sync_all

log = logging.getLogger("aqlon.api")


def _site() -> str:
    """Serverning tashqi manzili (QR havolalari uchun)."""
    return (os.getenv("RENDER_EXTERNAL_URL") or os.getenv("MUDIR_SITE") or "https://mudir-5sth.onrender.com").rstrip("/")


APP_DIR = Path(__file__).resolve().parent.parent.parent / "app"

app = FastAPI(title="MUDIR", version="1.0")


@app.middleware("http")
async def no_stale_shell(request: Request, call_next):
    """Ilova qobig'i (sahifa, skript, sw.js) brauzerda eski holda qotib qolmasin — har safar tekshirilsin."""
    resp = await call_next(request)
    p = request.url.path
    if p == "/" or p.endswith((".html", ".js", ".json", ".svg")) and not p.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


_fails: dict[str, list[float]] = {}   # IP -> noto'g'ri urinishlar vaqti


def _check_ip(ip: str):
    now = time.time()
    _fails[ip] = [t for t in _fails.get(ip, []) if now - t < 600]
    if len(_fails[ip]) >= 5:
        raise HTTPException(429, "Juda ko'p noto'g'ri urinish. 10 daqiqadan keyin qayta urining.")


def _fail(ip: str):
    _fails.setdefault(ip, []).append(time.time())
    db.audit("api", "auth_fail", ip)


def _token_ok(tok: str) -> bool:
    """Kirish kaliti (AQLON_BOSS_TOKEN) yoki email+parol bilan olingan doimiy sessiya kaliti (hs_...)."""
    from . import account
    return bool(tok) and (hmac.compare_digest(tok, settings.boss_token) or account.session_ok(tok))


def auth(request: Request, authorization: str = Header(default="")):
    ip = request.client.host if request.client else "?"
    _check_ip(ip)
    if not _token_ok(authorization.replace("Bearer ", "").strip()):
        _fail(ip)
        raise HTTPException(401, "Ruxsat yo'q")


class ChatIn(BaseModel):
    text: str
    session: str = "app"
    speak: bool = False
    images: list[int] = []


class TtsIn(BaseModel):
    text: str
    human: bool = False


class TaskIn(BaseModel):
    title: str
    assignee: str
    description: str = ""
    deadline: str | None = None
    priority: str = "oddiy"
    turi: str = "vaqtinchalik"


class TaskPatch(BaseModel):
    status: str | None = None
    comment: str | None = None
    title: str | None = None
    description: str | None = None
    assignee: str | None = None
    deadline: str | None = None
    priority: str | None = None
    turi: str | None = None
    rating: int | None = None


class DirectiveIn(BaseModel):
    title: str
    body: str
    kind: str = "buyruq"
    audience: str = "all"
    requires_ack: bool = True


class EmployeeIn(BaseModel):
    name: str
    role: str = "xodim"
    phone: str | None = None
    tg_id: str | None = None


@app.post("/api/login")
async def login(body: dict, request: Request):
    """Kirish kaliti yoki email + parol (telefon/kompyuterning har biri o'z doimiy sessiyasini oladi)."""
    from . import account
    ip = request.client.host if request.client else "?"
    _check_ip(ip)
    if body.get("email"):
        if not account.check(body.get("email", ""), body.get("password", "")):
            _fail(ip)
            raise HTTPException(401, "Email yoki parol noto'g'ri")
        tok = account.new_session(request.headers.get("user-agent", ""))
        return {"ok": True, "token": tok, "email": account.get()["email"], "company": settings.company}
    if not body.get("token") or not hmac.compare_digest(str(body.get("token")), settings.boss_token):
        _fail(ip)
        raise HTTPException(401, "Parol noto'g'ri")
    return {"ok": True, "token": body["token"], "company": settings.company, "akkaunt_bor": bool(account.get())}


@app.get("/api/account/info")
async def account_info():
    """Kirish ekrani uchun: email bilan kirish yoqilganmi (emailning o'zi ko'rsatilmaydi)."""
    from . import account
    return {"email_kirish": bool(account.get())}


class AccountIn(BaseModel):
    email: str
    password: str


@app.get("/api/account", dependencies=[Depends(auth)])
async def account_get():
    from . import account
    return account.public()


@app.post("/api/account", dependencies=[Depends(auth)])
async def account_set(b: AccountIn, request: Request):
    from . import account
    r = account.setup(b.email, b.password)
    if not r.get("ok"):
        raise HTTPException(400, r["error"])
    r["token"] = account.new_session(request.headers.get("user-agent", ""))
    return r


@app.delete("/api/account/session/{sid}", dependencies=[Depends(auth)])
async def account_session_del(sid: str):
    from . import account
    return account.revoke(sid)


class PairIn(BaseModel):
    code: str
    name: str | None = None


@app.post("/api/devices/pair", dependencies=[Depends(auth)])
async def device_pair(b: PairIn):
    """Telefon yoki kompyuterdagi MUDIR ilovasi ko'rsatgan 6 belgili ichki kod bilan ulash."""
    from . import ulanish
    r = await hub.pair(b.code, lambda n, t: ulanish.pc_make(b.name or n, t))
    if not r.get("ok"):
        raise HTTPException(400, r["error"])
    return r


@app.post("/api/devices/invite", dependencies=[Depends(auth)])
async def device_invite(body: dict = Body(default={})):
    """Telefonni kodsiz ulash: bir martalik taklif havolasi (QR). 48 soat amal qiladi."""
    import secrets as _s
    import time as _t
    tok = _s.token_urlsafe(18)
    inv = {k: v for k, v in (db.kv_get("qurilma_taklif") or {}).items() if _t.time() - v.get("ts", 0) < 48 * 3600}
    inv[tok] = {"ts": _t.time(), "nomi": str(body.get("nomi") or "")[:30], "ip": str(body.get("ip") or "")[:20]}
    db.kv_set("qurilma_taklif", inv)
    return {"ok": True, "token": tok, "url": f"{_site()}/ulash/{tok}"}


class ClaimIn(BaseModel):
    t: str
    name: str | None = None


@app.post("/api/devices/claim")
async def device_claim(b: ClaimIn):
    """Telefondagi MUDIR ilovasi taklif havolasidan kelgan token evaziga doimiy qurilma kalitini oladi (bir marta)."""
    import time as _t
    from . import ulanish
    inv = db.kv_get("qurilma_taklif") or {}
    it = inv.pop(b.t, None)
    if not it or _t.time() - it.get("ts", 0) > 48 * 3600:
        raise HTTPException(400, "Taklif eskirgan yoki ishlatilgan — MUDIR da yangi QR kod oching")
    db.kv_set("qurilma_taklif", inv)
    dev = ulanish.pc_make(it.get("nomi") or b.name or "telefon", "telefon")
    log.info("Telefon taklif orqali ulandi: %s", dev["name"])
    return {"ok": True, "name": dev["name"], "secret": dev["key"], "server": _site()}


@app.get("/ulash/{tok}", response_class=HTMLResponse)
async def device_invite_page(tok: str):
    """QR kod ochadigan sahifa: 1) ilovani o'rnatish, 2) bir bosishda ulash."""
    import html as _h
    import time as _t
    it = (db.kv_get("qurilma_taklif") or {}).get(tok)
    ok = bool(it) and _t.time() - it.get("ts", 0) < 48 * 3600
    site = _site()
    q = f"t={_h.escape(tok)}&s={_h.escape(site)}"
    body = (f"""<h1>MUDIR</h1><p>Telefonni kompaniya MUDIR tizimiga ulash.</p>
<div class=s><b>1.</b> Ilovani o'rnating (o'rnatilgan bo'lsa — o'tkazib yuboring)<br>
<a class=b href="{site}/o/mudir.apk">⬇️ MUDIR ilovasini yuklab olish</a>
<small>Yuklangan faylni oching → «O'rnatish». Telefon so'rasa «Noma'lum manbalar»ga ruxsat bering.</small></div>
<div class=s><b>2.</b> O'rnatilgach, shu sahifaga qaytib bosing:<br>
<a class="b p" href="intent://ulash?{q}#Intent;scheme=mudir;package=uz.mudir.app;end">🔗 MUDIR ga ulash</a>
<small>Ochilmasa: <a href="mudir://ulash?{q}">bu havola</a>.</small></div>
<p><small>Ilova ochilib «✅ MUDIR ga ulandi» chiqadi — rahbar ilovasida telefon darhol ko'rinadi.</small></p>""" if ok else
            """<h1>MUDIR</h1><div class=s>⚠️ Bu taklif eskirgan yoki allaqachon ishlatilgan. Rahbardan yangi QR kod so'rang.</div>""")
    return HTMLResponse(f"""<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MUDIR — telefonni ulash</title><style>body{{font-family:system-ui,sans-serif;background:#05081a;color:#e2e8f0;max-width:520px;margin:auto;padding:22px}}
h1{{color:#60a5fa;margin:0 0 4px}}.s{{background:#0b1430;border:1px solid #1e2b55;border-radius:14px;padding:14px;margin:14px 0;line-height:1.6}}
.b{{display:block;text-align:center;background:#1e293b;color:#fff;text-decoration:none;padding:14px;border-radius:12px;margin:10px 0;font-weight:600}}
.p{{background:linear-gradient(90deg,#3b82f6,#2563eb)}}small{{color:#94a3b8}}a{{color:#93c5fd}}</style></head><body>{body}</body></html>""")


@app.get("/api/devices/waiting", dependencies=[Depends(auth)])
async def devices_waiting():
    """Ulanishni kutayotgan qurilmalar (kodni yozmasdan bir bosishda ulash uchun)."""
    now = __import__("asyncio").get_event_loop().time()
    return {"kutmoqda": [{"kod": k[:3] + "-" + k[3:], "nomi": v["name"], "turi": v["turi"],
                          "daqiqa": int((now - v["ts"]) // 60)} for k, v in hub.waiting.items()]}


@app.get("/api/devices", dependencies=[Depends(auth)])
async def devices_list():
    from . import ulanish
    keys = ulanish.pc_keys()
    known = {d["name"].lower() for d in keys}
    rows = [{"name": d["name"], "turi": d.get("turi") or hub.kind(d["name"]), "qoshilgan": d.get("qoshilgan"),
             "online": hub.is_online(d["name"]), "info": hub.info.get(d["name"], {})} for d in keys]
    rows += [{"name": n, "turi": hub.kind(n), "qoshilgan": None, "online": True, "info": hub.info.get(n, {})}
             for n in hub.online if n.lower() not in known]      # ro'yxatda yo'q, lekin ulangan (umumiy kalit)
    from . import yangilash
    lw, la = await asyncio.gather(yangilash.latest("windows"), yangilash.latest("android"))
    seen = db.kv_get("qurilma_oxirgi") or {}
    for r in rows:
        r["oxirgi"] = None if r["online"] else seen.get(r["name"])
        v = yangilash.version_of(r["info"])
        new = la if r["turi"] == "telefon" else lw
        exe = r["turi"] == "telefon" or "exe" in str(r["info"].get("ilova") or "").lower()
        r.update(versiya=v, eski=bool(r["online"] and exe and yangilash.outdated(v, new)))
    return {"qurilmalar": rows, "eng_yangi": {"windows": lw, "android": la},
            "avto_yangilash": yangilash.auto_enabled(),
            "ulangan": [{"name": n, "turi": hub.kind(n)} for n in hub.online],
            "yuklab_olish": {"android": "/o/mudir.apk", "windows": "/o/mudir.exe", "windows_bat": "/o/windows.bat"}}


@app.delete("/api/devices/{name}", dependencies=[Depends(auth)])
async def devices_remove(name: str):
    from . import ulanish
    return ulanish.pc_remove(name)


# ---- WebSocket to'silgan qurilmalar (VPN, proksi) uchun HTTP long-poll: ulash, salom, buyruq olish, javob yuborish
@app.post("/api/pair/poll")
async def pair_poll(body: dict = Body(default={})):
    r = await hub.pair_poll(str(body.get("code") or ""), str(body.get("turi") or "telefon"), str(body.get("name") or "telefon"),
                            min(float(body.get("kut") or 25), 30))
    if r.get("error"):
        raise HTTPException(400, r["error"])
    return r


def _dev_or_401(body: dict) -> str:
    from . import ulanish
    dev = ulanish.pc_device(str(body.get("secret") or ""))
    if dev is None:
        raise HTTPException(401, "Qurilma kaliti qabul qilinmadi — qayta ulash kerak")
    return dev.get("name") or str(body.get("name") or "telefon")[:40]


@app.post("/api/dev/hello")
async def dev_hello(request: Request, body: dict = Body(default={})):
    name = _dev_or_401(body)
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return {"ok": True, "name": await hub.poll_hello(name, body.get("info") or {}, ip)}


@app.post("/api/dev/poll")
async def dev_poll(body: dict = Body(default={})):
    _dev_or_401(body)
    msgs = await hub.poll_get(str(body.get("name") or ""), min(float(body.get("kut") or 25), 30))
    if msgs is None:
        raise HTTPException(409, "qayta salom kerak")
    return {"msgs": msgs}


@app.post("/api/dev/send")
async def dev_send(body: dict = Body(default={})):
    _dev_or_401(body)
    if not await hub.poll_send(str(body.get("name") or ""), body.get("msgs") or []):
        raise HTTPException(409, "qayta salom kerak")
    return {"ok": True}


@app.websocket("/ws/pair")
async def ws_pair(ws: WebSocket, code: str = "", turi: str = "noutbuk", name: str = ""):
    await hub.wait_pair(ws, code, turi, name or turi)


RELEASE_URL = os.getenv("MUDIR_RELEASE_URL", "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest")


@app.get("/o/mudir.apk")
async def download_apk():
    """MUDIR Android ilovasi."""
    return RedirectResponse(f"{RELEASE_URL}/MUDIR.apk", status_code=302)


@app.get("/o/mudir.exe")
async def download_exe():
    """MUDIR Windows ilovasi (Python o'rnatish shart emas)."""
    return RedirectResponse(f"{RELEASE_URL}/MUDIR.exe", status_code=302)


@app.get("/o/windows.bat")
async def install_windows_bat(request: Request):
    """Faqat cmd bilan o'rnatish: MUDIR.exe ni yuklab, ishga tushiradi."""
    site = f"https://{request.headers.get('host', 'aqlon.onrender.com')}"
    bat = ("@echo off\r\nchcp 65001 >nul\r\necho MUDIR yuklab olinmoqda...\r\n"
           'if not exist "%LOCALAPPDATA%\\MUDIR" mkdir "%LOCALAPPDATA%\\MUDIR"\r\n'
           f'curl -L -o "%LOCALAPPDATA%\\MUDIR\\MUDIR.exe" {site}/o/mudir.exe\r\n'
           'start "" "%LOCALAPPDATA%\\MUDIR\\MUDIR.exe"\r\n')
    return Response(bat, media_type="text/plain; charset=utf-8")


class KalitIn(BaseModel):
    id: str
    qiymat: str = ""


class KalitTiklashIn(BaseModel):
    items: dict = {}


@app.get("/api/kalitlar", dependencies=[Depends(auth)])
async def kalitlar_list():
    """AI va xizmat kalitlari (Gemini, fal.ai, email ...) — faqat bor/yo'qligi va niqoblangan ko'rinishi."""
    from . import kalitlar
    return {"kalitlar": kalitlar.listing()}


@app.post("/api/kalitlar", dependencies=[Depends(auth)])
async def kalitlar_set(b: KalitIn):
    from . import kalitlar
    r = await kalitlar.set_key(b.id, b.qiymat)
    if not r.get("ok"):
        raise HTTPException(400, r.get("error"))
    return r


@app.post("/api/kalitlar/tiklash", dependencies=[Depends(auth)])
async def kalitlar_restore(b: KalitTiklashIn):
    from . import kalitlar
    return {"tiklandi": await kalitlar.restore(b.items)}


class AvtomatIn(BaseModel):
    buyruq: str
    vaqt: str
    takror: str = "har_kun"
    kun: str | None = None
    nom: str = ""


class AvtomatPatch(BaseModel):
    faol: bool | None = None
    ochirish: bool = False


@app.get("/api/avtomat", dependencies=[Depends(auth)])
async def avtomat_list():
    from . import avtomat
    return avtomat.listing()


@app.post("/api/avtomat", dependencies=[Depends(auth)])
async def avtomat_add(b: AvtomatIn):
    from . import avtomat
    r = avtomat.add(b.buyruq, b.vaqt, b.takror, b.kun, b.nom)
    if not r.get("ok", True):
        raise HTTPException(400, r.get("error"))
    return r


@app.patch("/api/avtomat/{vid}", dependencies=[Depends(auth)])
async def avtomat_patch(vid: int, b: AvtomatPatch):
    from . import avtomat
    return avtomat.update(vid, b.faol, b.ochirish)


@app.get("/api/weather", dependencies=[Depends(auth)])
async def weather(city: str = ""):
    from . import obhavo
    return await obhavo.weather(city)


@app.get("/api/status", dependencies=[Depends(auth)])
async def status():
    return {
        "company": settings.company, "demo": settings.demo_mode, "pilot": settings.pilot_mode,
        "ai": llm.available(), "ai_provider": llm.active_name(), "ai_today_usd": round(core.today_cost(), 3),
        "ai_daily_budget_usd": settings.daily_budget_usd, "last_backup": db.kv_get("last_backup"),
        "last_offsite_backup": db.kv_get("last_offsite_backup"),
        "pc_last_seen": hub.last_seen or db.kv_get("pc_last_seen"),
        "reconcile_history": db.kv_get("reconcile_history", []),
        "voice": voice.stt_enabled(), "tts": voice.tts_enabled(), "telegram": bool(settings.tg_token),
        "ai_tezlik": __import__("aqlon.agent.llm", fromlist=["x"]).speed_table(), "onec_odata": onec.odata.enabled, "pc_agents": hub.online, "pc_info": hub.info,
        "hodim": hodim.enabled(), "instagram": instagram.enabled(),
        "sync": {k: db.kv_get(k) for k in ("last_sync", "last_sync_1c", "last_sync_ksb", "last_sync_hodim")},
        "ulanishlar": integrations_info(), "tizim": system_info(),
    }


_STARTED = time.time()


class KeyIn(BaseModel):
    key: str


@app.get("/api/keys", dependencies=[Depends(auth)])
async def keys_list():
    from . import connections
    return {"kalitlar": connections.listing()}


@app.post("/api/keys", dependencies=[Depends(auth)])
async def keys_add(k: KeyIn):
    from . import connections, ulanish
    r = await connections.add(k.key)
    if not r.get("ok") and ulanish.looks_windsor((k.key or "").strip()):   # «API kalitlar» ga Windsor.ai kaliti qo'yilsa
        w = await ulanish.windsor_add(k.key)
        if w.get("ok"):
            return w
        r = {"ok": False, "error": r.get("error", "") + " Windsor.ai sifatida ham tekshirildi: " + w["error"]}
    if not r.get("ok"):
        raise HTTPException(400, r.get("error"))
    if r["ulanish"]["app"] == "hodim":
        import asyncio
        asyncio.create_task(hodim.sync(30))          # 30 kunlik davomat bazaga (hisobot va KPI uchun)
    return r


@app.post("/api/keys/{app_id}/check", dependencies=[Depends(auth)])
async def keys_check(app_id: str):
    from . import connections
    return await connections.check(app_id)


@app.delete("/api/keys/{app_id}", dependencies=[Depends(auth)])
async def keys_remove(app_id: str):
    from . import connections
    return await connections.remove(app_id)


class TgCfgIn(BaseModel):
    group: str | None = None
    channel: str | None = None
    boss_ids: list[int] | None = None


class UlanishIn(BaseModel):
    token: str | None = None          # instagram / windsor
    akkaunt: str | None = None        # windsor: qaysi Instagram akkaunt
    url: str | None = None            # 1C OData
    user: str | None = None
    password: str | None = None
    name: str | None = None           # kompyuter
    onec_path: str | None = None
    ksb_dir: str | None = None


@app.get("/api/ulanish", dependencies=[Depends(auth)])
async def ulanish_list():
    from . import ulanish
    return ulanish.listing()


@app.post("/api/ulanish/{app_id}", dependencies=[Depends(auth)])
async def ulanish_add(app_id: str, b: UlanishIn, request: Request):
    from . import ulanish
    if app_id == "instagram":
        r = await ulanish.instagram_add(b.token or "")
    elif app_id == "windsor":
        r = (ulanish.windsor_set_account(b.akkaunt or "") if not b.token and b.akkaunt
             else await ulanish.windsor_add(b.token or "", b.akkaunt or ""))
    elif app_id == "onec":
        r = await ulanish.onec_add(b.url or "", b.user or "", b.password or "")
    elif app_id == "pc":
        host = request.headers.get("x-forwarded-host") or request.url.netloc
        r = ulanish.pc_new(b.name or "ofis-pc", f"wss://{host}/ws/pc", b.onec_path or "", b.user or "", b.password or "",
                           b.ksb_dir or "")
    else:
        raise HTTPException(404, "Noma'lum ulanish")
    if not r.get("ok"):
        raise HTTPException(400, r.get("error"))
    return r


@app.delete("/api/ulanish/{app_id}", dependencies=[Depends(auth)])
async def ulanish_remove(app_id: str, name: str = ""):
    from . import ulanish
    if app_id == "pc":
        return ulanish.pc_remove(name)
    if app_id not in ("instagram", "onec", "windsor"):
        raise HTTPException(404, "Noma'lum ulanish")
    return ulanish.remove(app_id)


@app.get("/api/pc-agent.zip", dependencies=[Depends(auth)])
async def pc_agent_zip():
    """Ofis kompyuteri uchun agent dasturi (config.json siz — u Sozlamalarda alohida yaratiladi)."""
    import io
    import zipfile
    src = APP_DIR.parent / "pc_agent"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.glob("*")):
            if f.is_file() and not f.name.endswith("config.json") and f.suffix not in (".log", ".ico"):
                z.write(f, "mudir_pc_agent/" + f.name)
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="mudir_pc_agent.zip"'})


class SozlamaIn(BaseModel):
    pilot: bool | None = None
    avto_fayl: bool | None = None


@app.post("/api/sozlama", dependencies=[Depends(auth)])
async def sozlama_set(b: SozlamaIn):
    from . import ulanish
    return ulanish.set_sozlama(b.pilot, b.avto_fayl)


@app.get("/api/telegram/tahlil", dependencies=[Depends(auth)])
async def telegram_tahlil(kim: str = "hammasi", kunlar: int = 7):
    from . import tg_tahlil
    return await tg_tahlil.analyze(kim, kunlar)


@app.post("/api/keys/telegram/config", dependencies=[Depends(auth)])
async def keys_tg_config(b: TgCfgIn):
    """Telegram guruh/kanalni belgilash; server bazasi tozalanganda ilova boshliq ID larini ham qayta tiklaydi."""
    from . import tg_conn
    return await tg_conn.set_config(b.group, b.channel, b.boss_ids)


def _host(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url).netloc if url else ""


def integrations_info() -> list:
    """Agentga ulangan ilovalar (maxfiy kalitlarsiz): nomi, holati, tafsilot, asboblar soni, oxirgi sinxron."""
    from . import offsite
    from .agent.tools import TOOLS
    names = [t["name"] for t in TOOLS]
    cnt = lambda pre: sum(n.startswith(pre) for n in names)   # noqa: E731
    provs = llm.providers()
    ai = ", ".join(p["name"] + (f" ({p['model']})" if p.get("model") else "") for p in provs)
    sync = lambda k: (db.kv_get(k) or {}).get("at") if isinstance(db.kv_get(k), dict) else db.kv_get(k)  # noqa: E731
    tts = ("ElevenLabs" if settings.eleven_key and settings.eleven_voice else
           f"Edge ({settings.edge_voice})" if voice.tts_enabled() else "")
    pcs = hub.online or []
    from . import connections
    hc = connections.get("hodim")
    return [
        {"id": "ai", "nom": "AI miya", "ulangan": bool(provs), "tafsilot": ai or "kalit yo'q (GEMINI_API_KEY)",
         "asboblar": len(names)},
        {"id": "hodim", "nom": "HODIM davomat", "ulangan": hodim.enabled(),
         "tafsilot": ((f"{hc['kompaniya']} · " if hc else "") + ("API kalit (ilovadan)" if hc else ".env kaliti") +
                      f" · har ish kuni {settings.hodim_morning_time} da xulosa")
         if hodim.enabled() else "Sozlamalar → API kalitlar ga HODIM kalitini qo'ying", "asboblar": cnt("hodim_"),
         "oxirgi": sync("last_sync_hodim")},
        {"id": "telegram", "nom": "Telegram bot", "ulangan": bool(settings.tg_token),
         "tafsilot": f"boshliq: {len(settings.tg_boss_ids)} ta · guruh: {'bor' if settings.tg_group_id else 'yo‘q'} · "
                     f"kanal: {'bor' if settings.tg_channel_id else 'yo‘q'} · rasm, video, hujjat, ovoz"
                     if settings.tg_token else "Sozlamalar → API kalitlar ga @BotFather tokenini qo'ying"},
        {"id": "onec", "nom": "1C (faqat o'qish)", "ulangan": bool(onec.odata.enabled or pcs),
         "tafsilot": ("OData: " + _host(settings.onec_odata_url) if onec.odata.enabled else
                      "kompyuter orqali (COM)" if pcs else "ONEC_ODATA_URL yoki ofis kompyuteri yo'q"),
         "oxirgi": sync("last_sync_1c")},
        {"id": "pc", "nom": "Ofis kompyuteri", "ulangan": bool(pcs),
         "tafsilot": ", ".join(map(str, pcs)) if pcs else f"oxirgi: {hub.last_seen or db.kv_get('pc_last_seen') or '—'}"},
        {"id": "ksb", "nom": "KSB eksport", "ulangan": bool(pcs), "tafsilot": "kompyuter orqali" if pcs else "kompyuter ulanmagan",
         "oxirgi": sync("last_sync_ksb")},
        {"id": "instagram", "nom": "Instagram", "ulangan": instagram.enabled(),
         "tafsilot": (f"Graph API {settings.ig_version}" if instagram.meta_enabled() else "Windsor.ai orqali")
         if instagram.enabled() else "ulanmagan"},
        {"id": "voice", "nom": "Ovoz", "ulangan": bool(tts),
         "tafsilot": (tts or "faqat brauzer ovozi") + (" · nutq tanish: " + ("ElevenLabs" if settings.eleven_key else
                                                       "Muxlisa" if settings.muxlisa_key else "brauzer"))},
        {"id": "backup", "nom": "Tashqi zaxira (S3/R2)", "ulangan": offsite.configured(),
         "tafsilot": _host(settings.s3_endpoint) if offsite.configured() else "BACKUP_S3_* yo'q",
         "oxirgi": (db.kv_get("last_offsite_backup") or {}).get("at") if isinstance(db.kv_get("last_offsite_backup"), dict) else None},
    ]


def system_info() -> dict:
    up = int(time.time() - _STARTED)
    dbp = Path(settings.db_path)
    return {"kompaniya": settings.company, "vaqt": db.local_now().strftime("%Y-%m-%d %H:%M"), "mintaqa": settings.timezone,
            "rejim": ("DEMO · " if settings.demo_mode else "") + ("Pilot" if settings.pilot_mode else "Ishchi"),
            "ishlash_vaqti": f"{up // 86400} kun {up % 86400 // 3600} soat" if up >= 86400 else f"{up // 3600} soat {up % 3600 // 60} daq",
            "baza_mb": round(dbp.stat().st_size / 1048576, 1) if dbp.exists() else 0,
            "xodimlar": (db.q1("SELECT COUNT(*) n FROM employees WHERE active=1") or {}).get("n"),
            "mahsulotlar": (db.q1("SELECT COUNT(*) n FROM products") or {}).get("n"),
            "jadval": {"ertalabki_brifing": settings.morning_brief_time, "davomat_xulosa": settings.hodim_morning_time,
                       "kunlik_hisobot": settings.report_daily_time, "zaxira": "23:30"},
            "ai_limit_usd": settings.daily_budget_usd}


@app.get("/api/office", dependencies=[Depends(auth)])
async def office_state():
    """MUDIR ofisi uchun yengil holat: savdo rejasi, kechikkan vazifalar, PC, ogohlantirishlar, kam qolgan tovar."""
    overdue = db.q1("""SELECT COUNT(*) n FROM tasks WHERE status='kechikdi'
                       OR (status NOT IN ('bajarildi','rad') AND deadline IS NOT NULL AND deadline<?)""", (db.now(),))["n"]
    since = (db.local_now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    alerts = db.q1("SELECT COUNT(*) n FROM alerts_log WHERE ts>=? AND key NOT LIKE 'budget:%'", (since,))["n"]
    low = db.q1("SELECT COUNT(*) n FROM products WHERE stock>0 AND stock<min_stock")["n"]
    return {"reja": forecast.sales_plan(), "kechikkan_vazifalar": overdue, "pc_online": hub.online,
            "ogohlantirishlar_24s": alerts, "kam_qolgan": low}


@app.get("/api/dashboard", dependencies=[Depends(auth)])
async def dashboard():
    d = reports.dashboard()
    d["pc_online"] = hub.online
    d["pilot"] = settings.pilot_mode
    fc = forecast.sales_forecast(7)
    d["prognoz_7kun"] = {k: fc.get(k) for k in ("jami_prognoz", "trend_foiz", "prognoz")} if fc.get("ok") else None
    rp = forecast.reorder_plan(10)
    d["buyurtma"] = {"shoshilinch_soni": rp["shoshilinch_soni"], "jami_summa": rp["jami_summa"], "tovarlar": rp["tovarlar"][:6]}
    d["ogohlantirishlar"] = db.q("SELECT ts, text FROM alerts_log WHERE key NOT LIKE 'budget:%' ORDER BY ts DESC LIMIT 8")
    d["ai_xarajat_bugun_usd"] = round(core.today_cost(), 3)
    return d


def ai_error_text(e: Exception) -> str:
    m = str(e).lower()
    if "credit balance" in m:
        return ("AI hisobida mablag' tugagan. console.anthropic.com → Plans & Billing bo'limida "
                "kredit to'ldiring, keyin qayta so'rang.")
    if "authentication" in m or "api key" in m or "x-api-key" in m or "401" in m:
        return "ANTHROPIC_API_KEY noto'g'ri yoki o'chirilgan. Render sozlamalarida kalitni tekshiring."
    if "rate" in m and "limit" in m or "overloaded" in m or "529" in m:
        return "AI hozir band. Bir daqiqadan keyin qayta urinib ko'ring."
    if "anthropic_api_key" in m or "not configured" in m:
        return "AI kaliti ulanmagan (ANTHROPIC_API_KEY)."
    if any(k in m for k in ("503", "504", "500", "502", "timeout", "unavailable", "high demand", "connect", "quota")):
        return ("Kechirasiz, AI xizmati (Google) hozir juda band yoki javob bermadi. "
                "Savolingizni 10–20 soniyadan keyin qayta bering — men tayyorman.")
    return "Kechirasiz, hozir javob tayyorlay olmadim. Savolni boshqacharoq qilib qayta bering."


async def safe_ask(text: str, session: str, images=None) -> dict:
    """Agentga savol. Xato bo'lsa ham ilova to'xtab qolmaydi: tushunarli o'zbekcha javob qaytadi (ovoz bilan aytiladi)."""
    if not (text or "").strip() and not images:
        return {"text": "Gapingizni eshitmadim. Iltimos, yana bir bor ayting.", "tools": [], "xato": True}
    try:
        return await core.ask(text, session=session, images=images or None)
    except Exception as e:  # noqa
        log.exception("AI javobida xato (session=%s)", session)
        return {"text": ai_error_text(e), "tools": [], "kutilmoqda": [], "xato": True}


@app.post("/api/chat", dependencies=[Depends(auth)])
async def chat(body: ChatIn):
    res = await safe_ask(body.text, body.session, body.images)
    res["speech"] = speech_uz.humanize(voice.clean_for_speech(res.get("text") or ""))
    if body.speak:
        audio = await voice.tts(res["text"], human=True)
        res["audio_b64"] = base64.b64encode(audio).decode() if audio else None
    return res


@app.post("/api/upload", dependencies=[Depends(auth)])
async def upload(file: UploadFile = File(...)):
    """Boshliq rasm yuklaydi -> agent ko'radi va kerak bo'lsa Telegramga yuboradi."""
    data = await file.read(media.UPLOAD_MAX + 1)
    try:
        rid = media.save(data, (file.content_type or "").lower(), file.filename or "rasm")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": rid, "name": file.filename}


@app.post("/api/guruh/import", dependencies=[Depends(auth)])
async def guruh_import(file: UploadFile = File(...)):
    """Telegram Desktop eksporti (result.json yoki media bilan ZIP) — eski guruh yozishmalari mavzulari bilan tahlilga."""
    import asyncio
    from . import group_insights
    data = await file.read(200 * 1024 * 1024 + 1)
    if len(data) > 200 * 1024 * 1024:
        raise HTTPException(400, "Fayl 200 MB dan katta — eksportni kichikroq davr yoki media'siz qiling")
    try:
        r = group_insights.import_export(data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    pending = r.pop("_pending")
    if pending:
        asyncio.create_task(group_insights.analyze_imported(pending))
    return r


@app.get("/api/tg-user", dependencies=[Depends(auth)])
async def tg_user_get():
    """Telegram akkaunt (guruh arxivini o'qish) holati — sessiya/kalit tashqariga chiqmaydi."""
    from . import tg_user
    return tg_user.public()


@app.post("/api/tg-user/start", dependencies=[Depends(auth)])
async def tg_user_start(body: dict = Body(...)):
    from . import tg_user
    return await tg_user.start(body.get("api_id"), body.get("api_hash", ""), body.get("phone", ""))


@app.post("/api/tg-user/code", dependencies=[Depends(auth)])
async def tg_user_code(body: dict = Body(...)):
    from . import tg_user
    return await tg_user.confirm(str(body.get("code") or ""), str(body.get("password") or ""))


@app.post("/api/tg-user/sync", dependencies=[Depends(auth)])
async def tg_user_sync(body: dict = Body(default={})):
    """Arxivni qayta o'qish (fonda). Natija `GET /api/tg-user` -> `natija`."""
    import asyncio
    from . import tg_user
    if not tg_user.get().get("session"):
        return {"ok": False, "error": "Telegram akkaunt ulanmagan"}
    if tg_user._lock.locked():
        return {"ok": True, "izoh": "Arxiv allaqachon o'qilmoqda"}
    from .group_insights import KEEP_DAYS
    days = max(1, min(int(body.get("kunlar") or KEEP_DAYS), KEEP_DAYS))
    asyncio.create_task(tg_user.sync_safe(days=days, media_max=200))
    return {"ok": True, "izoh": f"Oxirgi {days} kunlik arxiv fonda o'qilmoqda"}


@app.delete("/api/tg-user", dependencies=[Depends(auth)])
async def tg_user_del():
    from . import tg_user
    return await tg_user.remove()


@app.get("/api/file/{rid}", dependencies=[Depends(auth)])
async def file_get(rid: int):
    """MUDIR yasagan yoki yuklangan fayl (ilovada ko'rsatish/yuklab olish uchun)."""
    g = media.get(rid)
    if not g:
        raise HTTPException(404, "Fayl topilmadi")
    data, mime, name = g
    from urllib.parse import quote
    return Response(data, media_type=mime, headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}",
                                                    "Cache-Control": "private, max-age=86400"})


@app.post("/api/tts", dependencies=[Depends(auth)])
async def tts(body: TtsIn):
    """Matnni o'zbekcha ovozga aylantirish (avatar salomi va qayta o'qish uchun)."""
    audio = await (voice.tts(body.text[:2500], human=True) if body.human else voice.tts(body.text[:2500]))
    return {"audio_b64": base64.b64encode(audio).decode() if audio else None}


# ------------------------------------------------------------------ boshliqning o'z ovozi (OpenVoice, HF Space)
class OvozimIn(BaseModel):
    tau: float | None = None
    yoqiq: bool | None = None


@app.get("/api/ovozim", dependencies=[Depends(auth)])
async def ovozim_get():
    from . import ovozim
    return ovozim.public()


@app.post("/api/ovozim", dependencies=[Depends(auth)])
async def ovozim_learn(file: UploadFile = File(...)):
    """Ovoz namunasi (10 s – 5 daq, wav/mp3/m4a/webm) -> tembr. Faylning o'zi saqlanmaydi."""
    from . import ovozim
    data = await file.read()
    if len(data) > 40 * 1024 * 1024:
        raise HTTPException(413, "Fayl 40 MB dan katta")
    r = await ovozim.learn(data, file.filename or "namuna.wav")
    if not r.get("ok"):
        raise HTTPException(400, r["error"])
    return r


@app.patch("/api/ovozim", dependencies=[Depends(auth)])
async def ovozim_set(b: OvozimIn):
    from . import ovozim
    r = ovozim.set_opts(yoqiq=b.yoqiq)
    if not r.get("ok"):
        raise HTTPException(400, r["error"])
    return r


@app.delete("/api/ovozim", dependencies=[Depends(auth)])
async def ovozim_del():
    from . import ovozim
    return ovozim.remove()


@app.post("/api/ovozim/sinov", dependencies=[Depends(auth)])
async def ovozim_test(b: OvozimIn):
    """Sinov gapini boshliq ovozida aytadi (o'chiq bo'lsa ham) — qaysi xizmat va necha soniyada ishlaganini qaytaradi."""
    from . import ovozim
    mp3, src = await voice._tts_raw("Assalomu alaykum! Men MUDIR, sizning shaxsiy yordamchingizman.")
    if not mp3:
        raise HTTPException(400, "Asl ovoz yasalmadi (Edge/ElevenLabs ishlamayapti)")
    t0 = time.monotonic()
    out = await ovozim.convert(mp3, src, force=True, budget=150)
    if not out:
        raise HTTPException(400, "Ovoz xizmatlari hozir javob bermadi (band yoki uyg'onmoqda) — 1–2 daqiqadan keyin qayta bosing")
    return {"audio_b64": base64.b64encode(out).decode(), "soniya": round(time.monotonic() - t0, 1),
            "xizmat": ovozim.last.get("xizmat")}


@app.post("/api/voice", dependencies=[Depends(auth)])
async def voice_chat(file: UploadFile = File(...), session: str = Query("app"), speak: bool = Query(True)):
    raw = await file.read()
    try:
        text = await voice.stt(raw, file.filename or "voice.webm")
    except Exception as e:  # noqa
        raise HTTPException(400, f"Ovozni tanib bo'lmadi: {e}")
    res = await safe_ask(text, session)
    res["transcript"] = text
    res["speech"] = speech_uz.humanize(voice.clean_for_speech(res.get("text") or ""))
    if speak:
        audio = await voice.tts(res["text"], human=True)
        res["audio_b64"] = base64.b64encode(audio).decode() if audio else None
    return res


@app.get("/api/reports/{kind}", dependencies=[Depends(auth)])
async def report(kind: str, period: str = "bugun", date_from: str | None = None, date_to: str | None = None):
    fn = {"sales": lambda: reports.sales_report(period, date_from, date_to),
          "stock": reports.stock_report, "debts": reports.debt_report,
          "audit": lambda: reports.accounting_audit(period, date_from, date_to),
          "attendance": lambda: reports.attendance_report(period, date_from, date_to),
          "kpi": lambda: reports.employee_kpi(period), "social": lambda: reports.social_report(30)}.get(kind)
    if not fn:
        raise HTTPException(404, "Bunday hisobot yo'q")
    return fn()


class KnowledgeIn(BaseModel):
    text: str
    category: str = "umumiy"


@app.get("/api/forecast", dependencies=[Depends(auth)])
async def get_forecast(days: int = 7):
    return forecast.sales_forecast(max(1, min(60, days)))


@app.get("/api/reorder", dependencies=[Depends(auth)])
async def get_reorder(category: str | None = None, limit: int = 50, lead_days: int | None = None,
                      safety_days: int | None = None):
    if lead_days is not None or safety_days is not None:
        forecast.set_settings(lead_days, safety_days)
    return forecast.reorder_plan(limit, category)


@app.get("/api/knowledge", dependencies=[Depends(auth)])
async def knowledge_list():
    return {"bilimlar": db.q("SELECT id, category, text, created_at FROM knowledge WHERE active=1 ORDER BY id DESC")}


@app.post("/api/knowledge", dependencies=[Depends(auth)])
async def knowledge_add(k: KnowledgeIn):
    kid = db.ex("INSERT INTO knowledge(category, text, created_at) VALUES (?,?,?)", (k.category, k.text.strip(), db.now()))
    return {"ok": True, "id": kid}


@app.delete("/api/knowledge/{kid}", dependencies=[Depends(auth)])
async def knowledge_del(kid: int):
    db.ex("UPDATE knowledge SET active=0 WHERE id=?", (kid,))
    return {"ok": True}


@app.get("/api/alerts", dependencies=[Depends(auth)])
async def alerts_list(limit: int = 50):
    return {"ogohlantirishlar": db.q("SELECT key, ts, text FROM alerts_log WHERE key NOT LIKE 'budget:%' "
                                     "ORDER BY ts DESC LIMIT ?", (limit,))}


@app.get("/api/usage", dependencies=[Depends(auth)])
async def usage(days: int = 30):
    return core.usage_report(days)


@app.post("/api/reconcile", dependencies=[Depends(auth)])
async def reconcile(date: str | None = None):
    return await onec.reconcile(date)


@app.post("/api/backup", dependencies=[Depends(auth)])
async def backup_now():
    from .backup import daily_backup
    r = await daily_backup()
    return {"ok": not r.get("error"), **r}


@app.get("/api/traces", dependencies=[Depends(auth)])
async def traces_list(limit: int = Query(50, ge=1, le=500), session: str | None = None, status: str | None = None):
    """AI kuzatuvi: har bir savol — qadamlar, asboblar va ularning vaqti, tokenlar, narx, holat."""
    return {"izlar": core.traces(limit, session, status), "xulosa_7_kun": core.trace_stats(7)}


@app.get("/api/evals", dependencies=[Depends(auth)])
async def evals_last():
    return db.kv_get("last_eval") or {"izoh": "Hali baholash o'tkazilmagan: cd server && python -m evals.run"}


@app.get("/api/tasks", dependencies=[Depends(auth)])
async def tasks(status: str | None = None, assignee: str | None = None):
    return ops.list_tasks(status, assignee, 100)


@app.post("/api/tasks", dependencies=[Depends(auth)])
async def new_task(t: TaskIn):
    return await ops.create_task(t.title, t.assignee, t.description, t.deadline, t.priority, turi=t.turi)


@app.patch("/api/tasks/{tid}", dependencies=[Depends(auth)])
async def patch_task(tid: int, p: TaskPatch):
    if any(v is not None for v in (p.title, p.description, p.assignee, p.deadline, p.priority, p.turi)):
        r = await ops.edit_task(tid, p.title, p.description, p.assignee, p.deadline, p.priority, p.turi)
        if not r.get("ok") or not (p.status or p.comment or p.rating):
            return r
    return await ops.update_task(tid, p.status, p.comment, p.rating)


@app.delete("/api/tasks/{tid}", dependencies=[Depends(auth)])
async def delete_task(tid: int):
    return await ops.edit_task(tid, delete=True)


@app.get("/api/employees", dependencies=[Depends(auth)])
async def employees():
    return {"xodimlar": db.q("SELECT id,name,role,phone,tg_id IS NOT NULL AS telegram,tg_id,hodim_id FROM employees WHERE active=1"),
            "kpi": reports.employee_kpi("30kun")["xodimlar"], "kutayotganlar": ops.pending_list()}


async def _after_phone(r: dict, eid: int) -> dict:
    """Telefon saqlangach: shu raqam bilan botda kutayotgan odam bo'lsa — darhol ulab, botda kutib oladi."""
    if not r.get("ok", True):
        return r
    e = ops.bind_pending(eid)
    if e:
        from .bots.messenger import send_text
        from .bots.worker_bot import WORKER_KB
        await send_text(e["tg_id"], f"✅ {e['name']}, siz MUDIR tizimiga ulandingiz! Vazifalar, buyruqlar va rejangiz "
                                    "shu yerga keladi.", WORKER_KB)
        r = {**r, "ulandi": True, "xabar": f"{e['name']} botga darhol ulandi (raqami bo'yicha topildi)",
             "xodim": db.q1("SELECT id,name,role,phone,tg_id,active FROM employees WHERE id=?", (eid,))}
    return r


@app.post("/api/employees", dependencies=[Depends(auth)])
async def add_emp(e: EmployeeIn):
    r = ops.add_employee(e.name, e.role, e.phone)
    if e.tg_id:
        ops.update_employee(r["id"], tg_id=e.tg_id)
    r = await _after_phone(r, r["id"])
    return {**r, "taklif": ops.employee_invite(r["id"])}


class EmployeeEditIn(BaseModel):
    name: str | None = None
    role: str | None = None
    phone: str | None = None
    tg_id: str | None = None
    active: bool | None = None


@app.patch("/api/employees/{eid}", dependencies=[Depends(auth)])
async def edit_emp(eid: int, e: EmployeeEditIn):
    r = ops.update_employee(eid, e.name, e.role, e.phone, e.tg_id, e.active)
    return await _after_phone(r, eid) if e.phone else r


@app.get("/api/employees/{eid}/taklif", dependencies=[Depends(auth)])
async def emp_invite(eid: int):
    return ops.employee_invite(eid)


@app.get("/api/directives", dependencies=[Depends(auth)])
async def directives():
    return ops.directive_status()


@app.post("/api/directives", dependencies=[Depends(auth)])
async def new_directive(d: DirectiveIn):
    return await ops.publish_directive(d.title, d.body, d.kind, d.audience, d.requires_ack)


@app.post("/api/sync", dependencies=[Depends(auth)])
async def sync_now():
    return await sync_all()


@app.post("/api/pc/{action}", dependencies=[Depends(auth)])
async def pc_action(action: str, params: dict | None = None, pc: str | None = None):
    """Qurilmada amal. `?pc=<nom>` — aynan qaysi qurilma (bo'lmasa ofis kompyuteri)."""
    dev = hub.pick(hub.kind(pc), pc) if pc else None
    if pc and not dev:
        return {"ok": False, "error": f"'{pc}' qurilmasi hozir ulanmagan. Ulanganlar: {', '.join(hub.online) or 'yoq'}"}
    long = action in ("steps", "record_screen", "camera_record")
    return await hub.call(action, params or {}, pc=dev, timeout=300 if long else 60)


@app.post("/api/devices/{name}/shot", dependencies=[Depends(auth)])
async def device_shot(name: str, manba: str = "ekran"):
    """Ekranni (`?manba=kamera` — kamerani) rasmga olib saqlaydi (fayl_id — yuklab olish/yuborish uchun)."""
    from . import ekran
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    return await ekran.shot(dev, 1280 if manba == "kamera" else 1600, "kamera" if manba == "kamera" else "ekran")


@app.post("/api/devices/{name}/frame", dependencies=[Depends(auth)])
async def device_frame(name: str, manba: str = "ekran", w: int = 1100, q: int = 55):
    """Jonli kuzatish uchun bitta kadr (saqlanmaydi): ekran yoki kamera."""
    from . import ekran
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    m = "kamera" if manba == "kamera" else "ekran"
    res = await hub.call(ekran.frame_action(dev, m), {"max_width": max(240, min(w, 1920)), "quality": max(20, min(q, 90))},
                         pc=dev, timeout=30)
    if not res.get("ok") and m == "kamera" and any(x in str(res.get("error")) for x in ("Noma'lum amal", "cv2", "kamera moduli")):
        res["error"] = "Bu kompyuterdagi MUDIR eski — kamera uchun yangi MUDIR.exe ni o'rnating (Qurilmalar → O'rnatish)"
    return res


@app.post("/api/devices/{name}/camera-off", dependencies=[Depends(auth)])
async def device_camera_off(name: str):
    dev = hub.pick(hub.kind(name), name)
    if not dev or hub.kind(dev) == "telefon":
        return {"ok": True}
    return await hub.call("camera_off", {}, pc=dev, timeout=15)


@app.post("/api/devices/{name}/record", dependencies=[Depends(auth)])
async def device_record(name: str, body: dict = Body(default={})):
    """Ekranni N soniya videoga yozadi (3–120) -> MP4 fayl_id."""
    from . import ekran
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    return await ekran.record(dev, int(body.get("sekund") or 15), int(body.get("fps") or 5),
                              "kamera" if body.get("manba") == "kamera" else "ekran")


@app.post("/api/devices/{name}/update", dependencies=[Depends(auth)])
async def device_update(name: str):
    """Qurilmadagi MUDIR ni masofadan yangilash (kompyuter — o'zi; telefon — APK yuklab olish ochiladi)."""
    from . import yangilash
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    return await yangilash.update(dev)


@app.post("/api/devices-avto-yangilash", dependencies=[Depends(auth)])
async def devices_auto_update(body: dict = Body(...)):
    """Kompyuterlar eski bo'lsa o'zi yangilansinmi (standart: ha)."""
    from . import ulanish
    sz = ulanish.get("sozlama") or {"app": "sozlama"}
    sz["avto_yangilash"] = bool(body.get("yoqiq", True))
    db.kv_set("conn:sozlama", sz)
    db.audit("boshliq", "avto_yangilash", {"yoqiq": sz["avto_yangilash"]})
    return {"ok": True, "avto_yangilash": sz["avto_yangilash"]}


@app.get("/api/kuzatuv", dependencies=[Depends(auth)])
async def kuzatuv_list(qurilma: str = "", sana: str = "", limit: int = 48):
    """Kuzatuv tarixi (internet bo'lmagan paytdagilari ham — ulanganda keladi)."""
    from . import kuzatuv
    return kuzatuv.listing(qurilma, sana, limit)


@app.post("/api/kuzatuv/sozlama", dependencies=[Depends(auth)])
async def kuzatuv_sozlama(body: dict = Body(...)):
    from . import kuzatuv
    return {"ok": True, "sozlama": await kuzatuv.set_cfg(int(body.get("daqiqa") or 0), bool(body.get("kamera")))}


@app.get("/api/cctv", dependencies=[Depends(auth)])
async def cctv_get(holat: bool = False):
    """CCTV (Seetong/DVR) sozlamasi; holat=true — kompyuterdagi arxiv holati ham."""
    from . import cctv
    return await cctv.status() if holat else cctv.public()


@app.post("/api/cctv", dependencies=[Depends(auth)])
async def cctv_save(body: dict = Body(...)):
    from . import cctv
    return await cctv.save(body)


@app.get("/api/tarmoq", dependencies=[Depends(auth)])
async def tarmoq_get():
    from . import tarmoq
    return tarmoq.last()


@app.post("/api/tarmoq/sorov", dependencies=[Depends(auth)])
async def tarmoq_sorov(body: dict = Body(default={})):
    from . import tarmoq
    ips = body.get("ips") or ([body["ip"]] if body.get("ip") else [])
    return await tarmoq.sorov([str(x) for x in ips][:300])


@app.post("/api/tarmoq/skan", dependencies=[Depends(auth)])
async def tarmoq_skan():
    from . import tarmoq
    return await tarmoq.skan()


@app.post("/api/cctv/gapir", dependencies=[Depends(auth)])
async def cctv_gapir(body: dict = Body(default={})):
    from . import cctv
    return await cctv.talk(body.get("kamera"), str(body.get("matn") or ""))


@app.get("/api/cctv/yozuvlar", dependencies=[Depends(auth)])
async def cctv_yozuvlar():
    from . import cctv
    return await cctv.recordings()


@app.post("/api/cctv/scan", dependencies=[Depends(auth)])
async def cctv_scan():
    from . import cctv
    return await cctv.scan()


@app.post("/api/cctv/test", dependencies=[Depends(auth)])
async def cctv_test(body: dict = Body(default={})):
    from . import cctv
    return await cctv.test(str(body.get("parol") or ""))


@app.post("/api/cctv/snapshot", dependencies=[Depends(auth)])
async def cctv_snapshot(body: dict = Body(default={})):
    from . import cctv
    return await cctv.snapshot(body.get("kamera"))


@app.post("/api/cctv/live", dependencies=[Depends(auth)])
async def cctv_live(body: dict = Body(default={})):
    from . import cctv
    return await cctv.live(body.get("kamera"), int(body.get("w") or 960), int(body.get("q") or 60), body.get("sifat") or "sub")


@app.post("/api/cctv/grid", dependencies=[Depends(auth)])
async def cctv_grid(body: dict = Body(default={})):
    from . import cctv
    return await cctv.grid(int(body.get("w") or 480), int(body.get("q") or 50))


@app.post("/api/cctv/record", dependencies=[Depends(auth)])
async def cctv_record(body: dict = Body(...)):
    from . import cctv
    return await cctv.record(body.get("kamera"), int(body.get("sekund") or 15))


@app.post("/api/cctv/tashqi", dependencies=[Depends(auth)])
async def cctv_tashqi(body: dict = Body(...)):
    """Kameralarni internet orqali (kompyutersiz) ko'rish: tashqi manzil, har kamera porti, login/parol."""
    from . import cctv
    return await cctv.tashqi_save(body)


@app.post("/api/cctv/off", dependencies=[Depends(auth)])
async def cctv_off():
    from . import cctv
    return await cctv.off()


@app.post("/api/cctv/kadrlar", dependencies=[Depends(auth)])
async def cctv_kadrlar(body: dict = Body(...)):
    from . import cctv
    return await cctv.frames(body.get("kamera"), body.get("sana") or "", body.get("dan") or "", body.get("gacha") or "",
                             int(body.get("soni") or 8), body.get("video", True) is not False)


@app.post("/api/devices/{name}/input", dependencies=[Depends(auth)])
async def device_input(name: str, body: dict = Body(...)):
    """Jonli oynadan to'liq boshqaruv: {tur: click|double|right|drag|scroll|text|key|back|home|recents, x, y, ...}."""
    from . import boshqaruv
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    return await boshqaruv.input(dev, body)


@app.post("/api/devices/{name}/show", dependencies=[Depends(auth)])
async def device_show(name: str, body: dict = Body(...)):
    """Qurilma ekraniga rasm chiqarish: {fayl_id | image_b64, matn, soniya}."""
    from . import boshqaruv
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    return await boshqaruv.show(dev, body.get("fayl_id"), body.get("image_b64") or "", body.get("matn") or "",
                                int(body.get("soniya") or 30))


@app.post("/api/devices/{name}/power", dependencies=[Depends(auth)])
async def device_power(name: str, body: dict = Body(...)):
    """{amal: shutdown | restart | sleep | cancel | lock | wake}. wake — o'chiq kompyuterni yoqish (Wake-on-LAN)."""
    from . import boshqaruv
    amal = str(body.get("amal") or "")
    if amal == "wake":
        return await boshqaruv.wake(name)
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan (o'chiq bo'lsa — «Yoqish»)"}
    return await boshqaruv.power(dev, amal, int(body.get("soniya") if body.get("soniya") is not None else 30))


@app.post("/api/devices/{name}/lock", dependencies=[Depends(auth)])
async def device_lock(name: str):
    from . import ekran
    dev = hub.pick(hub.kind(name), name)
    if not dev:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    return await ekran.lock(dev)


VOICE_NOTE = ("[Bu buyruq boshliqning {turi}idan ({name}) ovoz bilan, ilovani ochmasdan aytildi: \"MUDIR, ...\". Qurilmada "
              "amal kerak bo'lsa AYNAN SHU qurilmada bajar ({asbob} asbobi, qurilma=\"{name}\"): sayt — open_url, ilova — "
              "open_app. Javobing ovoz bilan o'qiladi: 1-2 qisqa jumla, ro'yxatsiz.]\n")


async def device_voice(name: str, msg: dict) -> dict:
    """Qurilmadagi uyg'otuvchi so'z ("MUDIR, ..."): matn (qurilmada tanilgan) yoki audio (serverda tanib olinadi)."""
    text = (msg.get("text") or "").strip()
    if not text and msg.get("b64"):
        try:
            text = await voice.stt(base64.b64decode(msg["b64"]), msg.get("fayl") or "voice.wav")
        except Exception as e:  # noqa
            return {"text": "Gapingizni tushunmadim, yana bir bor ayting.", "xato": str(e)[:200]}
    if not text:
        return {"text": "Gapingizni eshitmadim."}
    turi = hub.kind(name)
    note = VOICE_NOTE.format(turi="telefon" if turi == "telefon" else "kompyuter", name=name, asbob=turi)
    res = await safe_ask(note + text, "ovoz:" + name)
    out = {"text": res.get("text") or "", "transcript": text,
           "savol": bool(res.get("kutilmoqda")) or (res.get("text") or "").rstrip().endswith("?")}
    out["speech"] = voice.clean_for_speech(out["text"])
    if msg.get("audio", True):
        audio = await voice.tts(out["text"], human=True)
        out["audio_b64"] = base64.b64encode(audio).decode() if audio else None
        from . import ovozim
        out["ovozim"] = bool(audio) and ovozim.active()   # server o'zi o'girdi — qurilma qayta o'girmasin
    db.audit("pc:" + name, "voice", {"q": text[:200]})
    return out


hub.on_voice = device_voice


@app.websocket("/ws/pc")
async def ws_pc(ws: WebSocket, name: str = "ofis-pc", secret: str = ""):
    from . import ulanish
    dev = ulanish.pc_device(secret)                   # ichki kod bilan ulangan qurilma kaliti, Sozlamalardagi kalit yoki AQLON_PC_SECRET
    if dev is None:
        await ws.close(code=4401)
        return
    await hub.serve(ws, dev.get("name") or name)      # qurilma nomi kalitga bog'langan


# ------------------------------------------------------------------ boshqaruv: pul, haridorlar, xodim nazorati
class TaminotchiIn(BaseModel):
    nomi: str
    telefon: str | None = None
    limit: float | None = None
    muddat_kun: int | None = None
    izoh: str | None = None
    faol: bool | None = None


class TaminotchiAmalIn(BaseModel):
    nomi: str
    tur: str
    summa: float
    sana: str | None = None
    muddat: str | None = None
    izoh: str | None = None


class XarajatIn(BaseModel):
    tur: str = "boshqa"
    summa: float
    sana: str | None = None
    izoh: str | None = None


class NasiyaIn(BaseModel):
    ids: list[int] = []


class MurojaatJavobIn(BaseModel):
    holat: str
    javob: str | None = None


@app.get("/api/moliya", dependencies=[Depends(auth)])
async def moliya_get(period: str = "oy", date_from: str | None = None, date_to: str | None = None):
    from . import moliya
    return {**moliya.report(period, date_from, date_to), "prognoz_30": moliya.forecast(30)}


@app.get("/api/taminotchilar", dependencies=[Depends(auth)])
async def taminotchilar_get():
    from . import moliya
    return moliya.suppliers()


@app.post("/api/taminotchilar", dependencies=[Depends(auth)])
async def taminotchilar_post(b: TaminotchiIn):
    from . import moliya
    return moliya.supplier_save(b.nomi, b.telefon, b.limit, b.muddat_kun, b.izoh, b.faol)


@app.post("/api/taminotchilar/amal", dependencies=[Depends(auth)])
async def taminotchi_amal(b: TaminotchiAmalIn):
    from . import moliya
    return moliya.supplier_txn(b.nomi, b.tur, b.summa, b.sana, b.izoh, b.muddat)


@app.get("/api/taminotchilar/tarix", dependencies=[Depends(auth)])
async def taminotchi_tarix(nomi: str):
    from . import moliya
    return moliya.supplier_history(nomi)


@app.delete("/api/taminotchilar/amal/{tid}", dependencies=[Depends(auth)])
async def taminotchi_amal_del(tid: int):
    from . import moliya
    return moliya.txn_delete(tid)


@app.get("/api/xarajatlar", dependencies=[Depends(auth)])
async def xarajatlar_get(period: str = "oy"):
    from . import moliya
    return {**moliya.expenses(period), "turlar_royxati": moliya.XARAJAT_TURLARI}


@app.post("/api/xarajatlar", dependencies=[Depends(auth)])
async def xarajatlar_post(b: XarajatIn):
    from . import moliya
    return moliya.expense_add(b.tur, b.summa, b.sana, b.izoh)


@app.delete("/api/xarajatlar/{eid}", dependencies=[Depends(auth)])
async def xarajatlar_del(eid: int):
    from . import moliya
    return moliya.expense_delete(eid)


@app.get("/api/mijozlar/toifalar", dependencies=[Depends(auth)])
async def mijoz_toifalar(toifa: str | None = None, abc: str | None = None, bolim: str | None = None, limit: int = 50):
    from . import mijozlar
    return mijozlar.report(toifa, abc, bolim, limit)


@app.get("/api/nasiya", dependencies=[Depends(auth)])
async def nasiya_get():
    from . import biznes, nasiya
    return {"sms_kerak": nasiya.candidates(), **nasiya.history(20), "rejim": biznes.get()["nasiya_sms"],
            "telefon_ulangan": bool(hub.pick("telefon"))}


@app.post("/api/nasiya/yubor", dependencies=[Depends(auth)])
async def nasiya_send(b: NasiyaIn):
    from . import nasiya
    return await nasiya.send(b.ids or None, tasdiqlandi=True)


@app.get("/api/murojaatlar", dependencies=[Depends(auth)])
async def murojaatlar_get(holat: str | None = None):
    from . import nazorat
    return nazorat.requests_list(holat, 50)


@app.post("/api/murojaatlar/{rid}", dependencies=[Depends(auth)])
async def murojaat_javob(rid: int, b: MurojaatJavobIn):
    from . import nazorat
    return await nazorat.request_answer(rid, b.holat, b.javob)


@app.get("/api/maosh", dependencies=[Depends(auth)])
async def maosh_get(oy: str | None = None):
    from . import nazorat
    return nazorat.payroll(oy)


class MaoshIn(BaseModel):
    xodim: str
    oylik: float | None = None
    savdo_foiz: float | None = None
    kechikish_jarima: float | None = None
    bonus: float | None = None
    oy: str | None = None


@app.post("/api/maosh", dependencies=[Depends(auth)])
async def maosh_set(b: MaoshIn):
    from . import nazorat
    return nazorat.salary_set(b.xodim, b.oylik, b.savdo_foiz, b.kechikish_jarima, b.bonus, b.oy)


@app.get("/api/xodim-kuni", dependencies=[Depends(auth)])
async def xodim_kuni(xodim: str, sana: str | None = None):
    from . import nazorat
    return nazorat.employee_day(xodim, sana)


@app.get("/api/boshqaruv", dependencies=[Depends(auth)])
async def boshqaruv_get():
    from . import biznes
    return biznes.get()


@app.post("/api/boshqaruv", dependencies=[Depends(auth)])
async def boshqaruv_post(b: dict):
    from . import biznes
    return biznes.set(**{k: v for k, v in (b or {}).items() if k in biznes.DEFAULT})


@app.get("/api/harakatlar", dependencies=[Depends(auth)])
async def harakatlar(limit: int = 50, q: str | None = None):
    from .agent.tools_biznes import audit_log
    return audit_log(limit, q)


@app.get("/healthz")
async def healthz():
    """Uyg'oq ushlab turish (Cloudflare cron har 10 daqiqada) va tez tekshiruv uchun — kalitsiz, yengil."""
    return {"ok": True, "t": int(time.time())}


@app.get("/")
async def index():
    return FileResponse(APP_DIR / "index.html")


if APP_DIR.exists():
    app.mount("/", StaticFiles(directory=APP_DIR), name="app")
