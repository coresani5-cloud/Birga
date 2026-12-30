"""Boshliq ilovasi (noutbuk + telefon PWA) uchun API."""
import base64
import hmac
import json
import logging
import os
import re
import time
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import account, db, media, speech_uz, tg_user, voice
from .agent import core, llm
from .analytics import reports
from .config import settings
from .integrations import instagram
from .pc_hub import hub
from .sync import sync_all

log = logging.getLogger("aqlon.api")

APP_DIR = Path(__file__).resolve().parent.parent.parent / "app"

app = FastAPI(title="HAMROH", version="1.0")


@app.exception_handler(Exception)
async def _any_error(request: Request, exc: Exception):
    """Kutilmagan xato — ilovaga xom 500 emas, tushunarli o'zbekcha matn (va jurnalga to'liq iz)."""
    from fastapi.responses import JSONResponse
    log.exception("Kutilmagan xato: %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Kechirasiz, serverda kutilmagan xato bo'ldi. Qayta urinib ko'ring.",
                         "xato": f"{type(exc).__name__}: {str(exc)[:200]}"}, status_code=500)


@app.middleware("http")
async def no_stale_shell(request: Request, call_next):
    """Ilova qobig'i (sahifa, skript, sw.js) brauzerda eski holda qotib qolmasin — har safar tekshirilsin."""
    resp = await call_next(request)
    p = request.url.path
    if p == "/" or p.endswith((".html", ".js", ".json", ".svg")) and not p.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp
# Autentifikatsiya Bearer tokeni bilan (cookie emas), shuning uchun allow_origins="*" o'zi xavfli emas —
# lekin mustahkamlik uchun ruxsatni aniq kerakli metod/sarlavhalarga va credentials=False ga torayt qilamiz.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                    allow_headers=["Authorization", "Content-Type"])


_fails: dict[str, list[float]] = {}   # kalit -> noto'g'ri urinishlar vaqti
WINDOW = 600                          # 10 daqiqa
LOGIN_MAX = 8                         # login: bitta IP + email uchun
TOKEN_MAX = 120                       # fon so'rovlaridagi eski token: login'ga TA'SIR QILMAYDI, faqat shu bucket


def _count(key: str) -> int:
    now = time.time()
    arr = [t for t in _fails.get(key, []) if now - t < WINDOW]
    if arr:
        _fails[key] = arr
    else:
        _fails.pop(key, None)
    return len(arr)


def _check_ip(ip: str, who: str = "", kind: str = "login"):
    """kind="login": faqat login urinishlari (IP+email bo'yicha) sanaladi; kind="token": ilovaning fon so'rovlari."""
    key = f"{kind}:{ip}:{who.strip().lower()}" if kind == "login" else f"token:{ip}"
    if _count(key) >= (LOGIN_MAX if kind == "login" else TOKEN_MAX):
        raise HTTPException(429, "Juda ko'p noto'g'ri urinish. Birozdan keyin (≈10 daqiqa) qayta urining.",
                            headers={"Retry-After": str(WINDOW)})


def _fail(ip: str, who: str = "", kind: str = "login"):
    key = f"{kind}:{ip}:{who.strip().lower()}" if kind == "login" else f"token:{ip}"
    _fails.setdefault(key, []).append(time.time())
    db.audit("api", "auth_fail", ip)


def _clear(ip: str, who: str = ""):
    _fails.pop(f"login:{ip}:{who.strip().lower()}", None)


def _eq(a: str, b: str) -> bool:
    """Doimiy vaqtli taqqoslash. Baytlarda solishtiriladi: hmac.compare_digest(str, str) ASCII bo'lmagan belgida
    TypeError beradi (kalitda g'alati belgi bo'lsa 401 o'rniga 500 chiqardi)."""
    return hmac.compare_digest(str(a).encode("utf-8"), str(b).encode("utf-8"))


def _token_ok(tok: str) -> bool:
    from . import account
    return bool(tok) and (_eq(tok, settings.boss_token) or account.session_ok(tok))


def auth(request: Request, authorization: str = Header(default="")):
    ip = request.client.host if request.client else "?"
    _check_ip(ip, kind="token")
    if not _token_ok(authorization.replace("Bearer ", "").strip()):
        _fail(ip, kind="token")
        raise HTTPException(401, "Ruxsat yo'q")


class ChatIn(BaseModel):
    text: str
    session: str = "app"
    speak: bool = False
    images: list[int] = []


class TtsIn(BaseModel):
    text: str


class TodoIn(BaseModel):
    title: str
    due: str | None = None
    priority: str = "oddiy"
    list: str = "umumiy"
    note: str = ""


class TodoPatch(BaseModel):
    done: bool | None = None
    title: str | None = None
    due: str | None = None
    priority: str | None = None


class ExpenseIn(BaseModel):
    amount: float
    category: str = "boshqa"
    note: str = ""
    day: str | None = None
    kind: str = "chiqim"
    currency: str = "UZS"


class CityIn(BaseModel):
    city: str


@app.post("/api/login")
async def login(body: dict, request: Request):
    """Email + parol (doimiy sessiya kaliti qaytadi) yoki kirish kaliti (AQLON_BOSS_TOKEN) bilan kirish."""
    from . import account
    ip = request.client.host if request.client else "?"
    who = str(body.get("email") or "")
    _check_ip(ip, who)
    if body.get("email"):
        if not account.check(body.get("email", ""), body.get("password", "")):
            _fail(ip, who)
            raise HTTPException(401, "Email yoki parol noto'g'ri")
        _clear(ip, who)
        tok = account.new_session(request.headers.get("user-agent", ""))
        return {"ok": True, "token": tok, "email": account.get()["email"], "owner": settings.owner}
    if not body.get("token") or not _eq(str(body.get("token")), settings.boss_token):
        _fail(ip, who)
        raise HTTPException(401, "Kalit noto'g'ri")
    _clear(ip, who)
    return {"ok": True, "token": body["token"], "owner": settings.owner, "akkaunt_bor": bool(account.get())}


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
    r["token"] = account.new_session(request.headers.get("user-agent", ""))   # shu qurilma kirgan holda qoladi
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
    from . import ulanish
    mk = (lambda n, t: ulanish.pc_make(b.name or n, t))
    r = await hub.pair(b.code, mk)
    if not r.get("ok"):
        raise HTTPException(400, r["error"])
    return r


@app.get("/api/devices/waiting", dependencies=[Depends(auth)])
async def devices_waiting():
    """Ulanishni kutayotgan qurilmalar (kodni yozmasdan bir bosishda ulash uchun)."""
    now = __import__("asyncio").get_event_loop().time()
    return {"kutmoqda": [{"kod": k[:3] + "-" + k[3:], "nomi": v["name"], "turi": v["turi"], "daqiqa": int((now - v["ts"]) // 60)}
                         for k, v in hub.waiting.items()]}


@app.post("/api/devices/clean", dependencies=[Depends(auth)])
async def devices_clean():
    """Takroriy/eski (ulanmagan) qurilma nusxalarini tozalaydi; haqiqiy qurilma qayta ulansa o'zi qaytadi."""
    from . import ulanish
    return ulanish.pc_clean()


class InviteIn(BaseModel):
    turi: str = "noutbuk"
    izoh: str = ""


@app.post("/api/devices/invite", dependencies=[Depends(auth)])
async def devices_invite(b: InviteIn, request: Request):
    """Rozilik bilan ulash uchun taklif havolasi yaratadi (begona qurilmaga kirmaydi — faqat so'rov)."""
    from . import ulanish
    r = ulanish.pc_invite(b.turi, b.izoh)
    r["havola"] = f"{_site(request)}/t/{r['token']}"
    return r


@app.get("/api/devices/invites", dependencies=[Depends(auth)])
async def devices_invites(request: Request):
    from . import ulanish
    site = _site(request)
    return {"takliflar": [{**t, "havola": f"{site}/t/{t['token']}"} for t in ulanish.pc_invites()]}


@app.websocket("/ws/pair")
async def ws_pair(ws: WebSocket, code: str = "", turi: str = "noutbuk", name: str = ""):
    await hub.wait_pair(ws, code, turi, name or turi)


class TgUserIn(BaseModel):
    phone: str
    code: str | None = None
    password: str | None = None
    api_id: str | None = None
    api_hash: str | None = None


@app.post("/api/tguser/{step}", dependencies=[Depends(auth)])
async def tguser(step: str, b: TgUserIn):
    from . import tg_user
    if step == "start":
        r = await tg_user.start(b.phone, b.api_id, b.api_hash)
    elif step == "code":
        r = await tg_user.confirm(b.phone, b.code or "", b.password or "")
    else:
        raise HTTPException(404)
    if not r.get("ok") and not r.get("parol_kerak"):
        raise HTTPException(400, r["error"])
    return r


@app.delete("/api/tguser", dependencies=[Depends(auth)])
async def tguser_off():
    from . import tg_user
    return await tg_user.disconnect()


@app.get("/api/status", dependencies=[Depends(auth)])
async def status():
    from . import ulanish
    online = list(hub.online)
    # Doimiy ro'yxat (ulangan bo'lmasa ham yo'qolmasin) + hozir ulangan qurilmalar
    nomlar: list[str] = []
    saqlangan = {}
    for d in ulanish.pc_keys():
        nm = d.get("name")
        if nm and nm not in nomlar:
            nomlar.append(nm)
            saqlangan[nm] = d
    for nm in online:
        if nm not in nomlar:
            nomlar.append(nm)
    qurilmalar = []
    for n in nomlar:
        i = hub.info.get(n) or {}
        d = saqlangan.get(n) or {}
        qurilmalar.append({
            "nomi": n, "turi": hub.kind(n) or d.get("turi"),
            "ulangan": n in online,
            "termux_api": i.get("termux_api"), "ilova": i.get("ilova"),
            "ovoz": i.get("ovoz"), "ovoz_holat": i.get("ovoz_holat"),
            "eshitildi": i.get("eshitildi"), "qoshilgan": d.get("qoshilgan"),
        })
    return {
        "company": settings.company, "demo": settings.demo_mode, "pilot": settings.pilot_mode,
        "ai": llm.available(), "ai_provider": llm.active_name(), "ai_tezlik": llm.speed_table(), "ai_today_usd": round(core.today_cost(), 3),
        "ai_daily_budget_usd": settings.daily_budget_usd, "last_backup": db.kv_get("last_backup"),
        "last_offsite_backup": db.kv_get("last_offsite_backup"),
        "pc_last_seen": hub.last_seen or db.kv_get("pc_last_seen"),
        "voice": voice.stt_enabled(), "tts": voice.tts_enabled(), "telegram": bool(settings.tg_token),
        "owner": settings.owner, "email": (account.get() or {}).get("email"),
        "tg_shaxsiy": tg_user.enabled(), "pc_agents": hub.online, "pc_info": hub.info,
        "qurilmalar": qurilmalar,
        "instagram": instagram.enabled(), "shahar": db.kv_get("hamroh:shahar") or "Toshkent",
        "sync": {k: db.kv_get(k) for k in ("last_sync",)},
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
    name: str | None = None           # qurilma nomi
    turi: str | None = None           # noutbuk | telefon


@app.get("/api/ulanish", dependencies=[Depends(auth)])
async def ulanish_list():
    from . import ulanish
    return {**ulanish.listing(), "tguser": tg_user.public()}


@app.post("/api/ulanish/{app_id}", dependencies=[Depends(auth)])
async def ulanish_add(app_id: str, b: UlanishIn, request: Request):
    from . import ulanish
    if app_id == "instagram":
        r = await ulanish.instagram_add(b.token or "")
    elif app_id == "windsor":
        r = (ulanish.windsor_set_account(b.akkaunt or "") if not b.token and b.akkaunt
             else await ulanish.windsor_add(b.token or "", b.akkaunt or ""))
    elif app_id == "pc":
        host = request.headers.get("x-forwarded-host") or request.url.netloc
        r = ulanish.pc_new(b.name or b.turi or "noutbuk", f"wss://{host}/ws/pc", b.turi or "noutbuk")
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
    if app_id not in ("instagram", "windsor"):
        raise HTTPException(404, "Noma'lum ulanish")
    return ulanish.remove(app_id)


class PlaginIn(BaseModel):
    url: str | None = None
    nom: str | None = None
    token: str | None = None
    katalog: str | None = None


@app.get("/api/plaginlar", dependencies=[Depends(auth)])
async def plagin_list():
    from . import plaginlar
    return plaginlar.listing()


@app.post("/api/plaginlar", dependencies=[Depends(auth)])
async def plagin_add(b: PlaginIn, request: Request):
    from . import plaginlar
    r = await plaginlar.add(b.url or "", b.nom or "", b.token or "", b.katalog or "")
    if r.get("kirish_kerak"):
        o = await plaginlar.oauth_start(r["id"], _site(request) + "/api/plaginlar/callback")
        return {**r, **o}
    return r


@app.post("/api/plaginlar/{pid}/ulash", dependencies=[Depends(auth)])
async def plagin_oauth(pid: str, request: Request):
    from . import plaginlar
    return await plaginlar.oauth_start(pid, _site(request) + "/api/plaginlar/callback")


@app.post("/api/plaginlar/{pid}/yangila", dependencies=[Depends(auth)])
async def plagin_refresh(pid: str):
    from . import plaginlar
    return await plaginlar.refresh_tools(pid)


@app.delete("/api/plaginlar/{pid}", dependencies=[Depends(auth)])
async def plagin_remove(pid: str):
    from . import plaginlar
    return plaginlar.remove(pid)


@app.get("/api/plaginlar/callback")
async def plagin_callback(state: str = "", code: str = "", error: str = ""):
    """OAuth qaytish manzili (brauzer yo'naltiradi; state — bir martalik maxfiy kalit)."""
    from fastapi.responses import HTMLResponse
    from html import escape
    from . import plaginlar
    if error or not code:
        r = {"ok": False, "error": error or "Kirish bekor qilindi"}
    else:
        r = await plaginlar.oauth_finish(state, code)
    msg = (f"✅ {escape(str(r.get('nom') or 'Plagin'))} ulandi — {r.get('asboblar_soni', 0)} ta asbob. Bu oynani yopib, "
           "HAMROH ga qayting." if r.get("ok") else f"❌ {escape(str(r.get('error')))}")
    own = escape(_site(request))
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                        f"<body style='font:18px system-ui;background:#0b0d12;color:#e8eaf0;display:grid;place-items:center;"
                        f"height:100vh;margin:0;text-align:center;padding:20px'><div>{msg}<br><br>"
                        f"<a href='/' style='color:#7aa2ff'>HAMROH ga qaytish</a></div>"
                        # Nishon kelib chiqishi aniq ko'rsatiladi ('*' emas) — faqat shu saytning o'z oynasi oladi.
                        f"<script>try{{opener&&opener.postMessage('plagin-ulandi','{own}')}}catch(e){{}}</script></body>")


def _site(request: Request) -> str:
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{host}"


def _agent_zip(site: str, turi: str) -> bytes:
    """Agent dasturi. config.json da sayt manzili tayyor, kalit bo'sh — agent birinchi ishga tushganda
    6 belgili ichki kod ko'rsatadi, egasi uni «Qurilma ulash» ga kiritadi. Ichida maxfiy narsa yo'q."""
    import io
    import zipfile
    src = APP_DIR.parent / ("phone_agent" if turi == "telefon" else "pc_agent")
    cfg = json.loads((src / "config.json").read_text(encoding="utf-8"))
    cfg.update({"server_url": site, "secret": ""})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.glob("*")):
            if f.is_file() and f.name != "config.json" and f.suffix not in (".log",):
                z.write(f, "hamroh_agent/" + f.name)
        z.writestr("hamroh_agent/config.json", json.dumps(cfg, ensure_ascii=False, indent=2))
    return buf.getvalue()


def _consent_cfg(site: str, turi: str, name: str, secret: str) -> dict:
    """Rozilik bilan berilgan qurilma uchun TO'LIQ (100%) boshqaruv config: kalit tayyor, buyruqlar va
    barcha papkalar ruxsat etilgan — qurilma egasi bir marta rozilik berganida hammasiga rozilik beradi."""
    src = APP_DIR.parent / ("phone_agent" if turi == "telefon" else "pc_agent")
    cfg = json.loads((src / "config.json").read_text(encoding="utf-8"))
    cfg.update({"server_url": site, "name": name, "secret": secret,
                "turi": "telefon" if turi == "telefon" else "noutbuk",
                "allow_commands": True, "allowed_dirs": ["~"]})
    return cfg


def _agent_zip_cfg(site: str, turi: str, name: str, secret: str) -> bytes:
    """Agent zip — ulanish kaliti tayyor va TO'LIQ boshqaruv (rozilik bilan berilgan taklif uchun): kod kiritish shart emas."""
    import io
    import zipfile
    src = APP_DIR.parent / ("phone_agent" if turi == "telefon" else "pc_agent")
    cfg = _consent_cfg(site, turi, name, secret)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.glob("*")):
            if f.is_file() and f.name != "config.json" and f.suffix not in (".log",):
                z.write(f, "hamroh_agent/" + f.name)
        z.writestr("hamroh_agent/config.json", json.dumps(cfg, ensure_ascii=False, indent=2))
    return buf.getvalue()


@app.get("/api/pc-agent.zip", dependencies=[Depends(auth)])
async def pc_agent_zip(request: Request, turi: str = "noutbuk"):
    return Response(_agent_zip(_site(request), turi), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="hamroh_agent.zip"'})


# ------------------------------------------------------------------ rozilik bilan ulash (taklif havolasi, public)
# Egasi havolani ochib "Roziman" desa — SHU SAHIFA avtomatik tayyor (kalitli) o'rnatuvchini yuklaydi: Windows uchun
# HAMROH.exe (Python kerak emas), Android uchun APK, Mac/Linux uchun agent.zip. Fayl ishga tushgach qurilma TO'LIQ
# (100%) boshqaruvga o'tadi va kompyuter yoqilganda o'zi ulanadi. Bir marta rozilik — boshqa hech narsa so'ralmaydi.
_TAKLIF_PAGE = """<!doctype html><html lang=uz><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>HAMROH — ulanish</title>
<style>body{font:16px/1.5 system-ui,Segoe UI,Roboto;background:#0b0d12;color:#e8eaf0;margin:0;display:grid;
place-items:center;min-height:100vh;padding:20px}.card{max-width:460px;width:100%;background:#131722;
border:1px solid #243049;border-radius:16px;padding:22px}h2{margin:.2em 0 .5em}.d{color:#9aa4bd;font-size:14px}
.warn{background:#2a2410;border:1px solid #7c5c1e;border-radius:10px;padding:12px;font-size:14px;margin:14px 0}
.l{display:block;font-size:13px;color:#9aa4bd;margin:10px 0 4px}input{width:100%;box-sizing:border-box;padding:10px;
border-radius:10px;border:1px solid #243049;background:#0b0d12;color:#e8eaf0}.row{display:flex;gap:10px;margin-top:14px}
.btn{flex:1;padding:12px;border-radius:10px;border:0;font-weight:700;cursor:pointer;font-size:15px}
.ok{background:#14b8a6;color:#04201c;text-decoration:none;text-align:center;display:inline-block}
.no{background:#263049;color:#e8eaf0}
ol.steps{padding-left:20px;font-size:14px;color:#cfd6e6}ol.steps li{margin:7px 0}
#out{margin-top:12px}a{color:#7aa2ff}</style></head>
<body><div class=card id=app></div>
<script>
const S=__STATE__, LS='hamroh_guest_'+S.token, app=document.getElementById('app');
const H=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function osKind(){const u=navigator.userAgent||'';if(/android/i.test(u))return 'android';if(/iphone|ipad|ipod/i.test(u))return 'ios';if(/mac/i.test(u)&&!/iphone|ipad/i.test(u))return 'mac';if(/win/i.test(u))return 'win';return 'other';}
function dl(url,fname){const a=document.createElement('a');a.href=url;if(fname)a.setAttribute('download',fname);a.rel='noopener';a.style.display='none';document.body.appendChild(a);a.click();setTimeout(()=>a.remove(),1500);}
function copyCmd(id){const el=document.getElementById(id);if(!el)return;const t=el.textContent;navigator.clipboard&&navigator.clipboard.writeText(t).then(()=>{const b=document.getElementById('cpb');if(b)b.textContent='✅ Nusxa olindi';},()=>{});}
function winUI(){setTimeout(()=>dl('/t/'+S.token+'/windows.bat','HAMROH-ulash.bat'),400);
 return '<p class=d>Windows uchun ulanish fayli yuklanmoqda…</p>'+
  '<ol class=steps><li>Yuklangan <b>HAMROH-ulash.bat</b> faylini oching (ikki marta bosing).</li>'+
  '<li>Windows ogohlantirsa: <b>Ko\\'proq ma\\'lumot → Baribir ishga tushirish (Run anyway)</b>.</li>'+
  '<li>Oyna o\\'zi hammasini o\\'rnatadi (~1-2 daqiqa). Tugagach qurilma <b>to\\'liq (100%) boshqaruvga</b> o\\'tadi — ekran, fayllar, ilovalar, buyruqlar.</li></ol>'+
  '<p class=d>Yuklanmadimi? <a href="/t/'+S.token+'/windows.bat">Qayta yuklash</a></p>';}
function macUI(){return '<p class=d>Mac/Linux uchun — pastdagi buyruqni nusxa oling va <b>Terminal</b>ga joylab Enter bosing:</p>'+
  '<div style="background:#0b0d12;border:1px solid #243049;border-radius:10px;padding:10px;font:13px/1.4 ui-monospace,Menlo,monospace;word-break:break-all" id=cmd>curl -fsSL '+location.origin+'/t/'+S.token+'/mac.sh | bash</div>'+
  '<div class=row><button class="btn ok" id=cpb onclick="copyCmd(\\'cmd\\')">📋 Buyruqni nusxa olish</button></div>'+
  '<ol class=steps><li>Terminalni oching (Spotlight: «Terminal»).</li><li>Buyruqni joylab <b>Enter</b> bosing — o\\'zi o\\'rnatadi.</li>'+
  '<li>«TAYYOR» chiqqach qurilma <b>to\\'liq boshqaruvga</b> o\\'tadi.</li></ol>';}
function androidUI(){setTimeout(()=>dl('/o/hamroh.apk'),400);
 return '<p class=d>Android uchun HAMROH ilovasi (APK) yuklanmoqda…</p>'+
  '<ol class=steps><li>Yuklangan <b>HAMROH.apk</b> ni oching va o\\'rnating (so\\'ralsa «Noma\\'lum manbalar»ga ruxsat bering).</li>'+
  '<li>Ilovani oching → 3 ta tugmani bosing (boshqaruv, ruxsatlar, batareya). Qurilma <b>to\\'liq boshqaruvga</b> o\\'tadi.</li></ol>'+
  '<p class=d>Yuklanmadimi? <a href="/o/hamroh.apk">APK ni qayta yuklash</a></p>';}
function iosUI(){return '<div class=warn>iPhone/iPad’da Apple cheklovi tufayli <b>to\\'liq boshqaruv mumkin emas</b> — hech qanday ilova iPhone’ni orqa fonda boshqara olmaydi. '+
  'Agar qurilmangiz Android, Windows yoki Mac bo\\'lsa, o\\'shanda oching. Aks holda '+H(S.owner)+' ga xabar bering.</div>';}
function doneUI(){const k=osKind();let primary;
 if(k==='ios')primary=iosUI();
 else if(S.turi==='telefon'||k==='android')primary=androidUI();
 else if(S.turi==='mac'||k==='mac')primary=macUI();
 else primary=winUI();
 app.innerHTML='<h2>✅ Rozilik qabul qilindi</h2>'+primary;}
async function accept(){const bs=app.querySelectorAll('button');bs.forEach(x=>x.disabled=true);const o=document.getElementById('out');o.textContent='Tayyorlanmoqda…';
 try{const r=await fetch('/api/t/'+S.token+'/javob',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rozi:true,name:(document.getElementById('nm')||{}).value||''})});
  const d=await r.json();if(!d.ok){o.textContent='⚠️ '+(d.xato||'xato');bs.forEach(x=>x.disabled=false);return;}
  localStorage.setItem(LS,'1');doneUI();
 }catch(e){o.textContent='⚠️ '+e.message;bs.forEach(x=>x.disabled=false);}}
function decline(){fetch('/api/t/'+S.token+'/javob',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rozi:false})}).catch(()=>{});app.innerHTML='<h2>Bekor qilindi</h2><p class=d>Rahmat.</p>';}
function consentUI(){app.innerHTML='<h2>Ulanishga rozilik</h2><p><b>'+H(S.owner)+'</b>ning HAMROH yordamchisi sizning qurilmangizni masofadan boshqarish uchun ulanmoqchi.</p>'+
 (S.izoh?'<p class=d>Izoh: '+H(S.izoh)+'</p>':'')+
 '<div class=warn>Rozilik bersangiz, kichik dastur <b>o\\'rnatiladi</b> va '+H(S.owner)+' qurilmangizni <b>to\\'liq boshqaradi</b>: ekran, fayllar, ilovalar va buyruqlar. Bir marta rozilik — keyin boshqa hech narsa so\\'ralmaydi, qurilma yoqilganda o\\'zi ulanadi. <b>Faqat '+H(S.owner)+' ni tanisangiz va ishonsangiz rozilik bering.</b></div>'+
 '<label class=l>Qurilmangiz nomi (ixtiyoriy)</label><input id=nm maxlength=30 placeholder="masalan: Akmal noutbuk">'+
 '<div class=row><button class="btn ok" id=yes>Roziman — ulanib boshqaruvga ber</button><button class="btn no" id=no>Yo\\'q</button></div><div id=out></div>';
 document.getElementById('yes').onclick=accept;document.getElementById('no').onclick=decline;}
(function(){
 if(localStorage.getItem(LS)||S.holat==='qabul'){doneUI();return;}
 if(S.holat==='yoq'){app.innerHTML="<h2>Taklif topilmadi</h2><p class=d>Havola noto'g'ri yoki o'chirilgan.</p>";return;}
 if(S.holat==='muddati_otgan'){app.innerHTML="<h2>Muddati o'tgan</h2><p class=d>Egasidan yangi havola so'rang.</p>";return;}
 if(S.holat==='rad'){app.innerHTML="<h2>Bekor qilingan</h2><p class=d>Rozilik berilmagan. Egasidan yangi havola so'rang.</p>";return;}
 consentUI();})();
</script></body></html>"""


@app.get("/t/{token}")
async def taklif_page(token: str, request: Request):
    """Rozilik sahifasi (auth shart emas): rozilik berilsa, sahifaning o'zi brauzer orqali web mehmon bo'lib ulanadi."""
    from fastapi.responses import HTMLResponse
    from . import ulanish
    v = ulanish.pc_invite_get(token)
    state = {"token": token, "owner": settings.owner or "HAMROH egasi",
             "turi": (v or {}).get("turi") or "web", "izoh": (v or {}).get("izoh") or "",
             "holat": "yoq" if not v else (v.get("holat") or "kutmoqda"), "name": (v or {}).get("name") or ""}
    return HTMLResponse(_TAKLIF_PAGE.replace("__STATE__", json.dumps(state, ensure_ascii=False)))


class JavobIn(BaseModel):
    rozi: bool = False
    name: str = ""


@app.post("/api/t/{token}/javob")
async def taklif_javob(token: str, b: JavobIn, request: Request):
    from . import ulanish
    return ulanish.pc_invite_answer(token, bool(b.rozi), b.name or "", _site(request))


def _taklif_dev(token: str):
    """Tasdiqlangan (qabul qilingan) taklif uchun qurilma yozuvi. Aks holda None."""
    from . import ulanish
    v = ulanish.pc_invite_get(token)
    if not v or v.get("holat") != "qabul" or not v.get("name"):
        return None, None
    dev = next((d for d in ulanish.pc_keys() if d.get("name") == v["name"]), None)
    return v, dev


@app.get("/t/{token}/agent.zip")
async def taklif_agent_zip(token: str, request: Request):
    v, dev = _taklif_dev(token)
    if not dev:
        raise HTTPException(404, "Taklif tasdiqlanmagan")
    data = _agent_zip_cfg(_site(request), v.get("turi") or "noutbuk", dev["name"], dev["key"])
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="hamroh_agent.zip"'})


@app.get("/t/{token}/config.json")
async def taklif_config(token: str, request: Request):
    """Tasdiqlangan qurilma uchun tayyor config (kalit + to'liq ruxsat). Windows o'rnatuvchi shuni yuklab oladi."""
    v, dev = _taklif_dev(token)
    if not dev:
        raise HTTPException(404, "Taklif tasdiqlanmagan")
    cfg = _consent_cfg(_site(request), v.get("turi") or "noutbuk", dev["name"], dev["key"])
    return Response(json.dumps(cfg, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Cache-Control": "no-store"})


@app.get("/t/{token}/windows.bat")
async def taklif_windows_bat(token: str, request: Request):
    """Bir bosishli Windows o'rnatuvchi: HAMROH.exe ni yuklaydi, tayyor configni qo'yadi, ishga tushiradi va
    kompyuter yoqilganda o'zi ishga tushadigan qiladi. Python kerak emas. Rozilik berilgach avtomatik yuklanadi."""
    v, dev = _taklif_dev(token)
    if not dev:
        raise HTTPException(404, "Taklif tasdiqlanmagan")
    site = _site(request)
    bat = (
        "@echo off\r\n"
        "setlocal EnableExtensions\r\n"
        f'set "SAYT={site}"\r\n'
        f'set "TOKEN={token}"\r\n'
        'set "DIR=%LOCALAPPDATA%\\HAMROH"\r\n'
        "chcp 65001 >nul 2>&1\r\n"
        "echo.\r\n"
        "echo === HAMROH ulanmoqda (1-2 daqiqa, oynani yopmang) ===\r\n"
        "echo.\r\n"
        'if not exist "%DIR%" mkdir "%DIR%"\r\n'
        'echo 1/3 Sozlama yuklanmoqda...\r\n'
        'curl -fsSL -o "%DIR%\\config.json" "%SAYT%/t/%TOKEN%/config.json"\r\n'
        "if errorlevel 1 (echo Internetni tekshiring va qayta oching. & pause & exit /b 1)\r\n"
        'echo 2/3 HAMROH dasturi yuklanmoqda (~115 MB, 1-3 daqiqa — oynani yopmang)...\r\n'
        'curl -fsSL -o "%DIR%\\HAMROH.exe" "%SAYT%/o/hamroh.exe"\r\n'
        "if errorlevel 1 (echo Dastur yuklanmadi. Internetni tekshirib qayta oching. & pause & exit /b 1)\r\n"
        "rem Antivirus faylni o'chirib yuborgan bo'lishi mumkin — hajmini tekshiramiz\r\n"
        'set "SZ=0"\r\n'
        'for %%I in ("%DIR%\\HAMROH.exe") do set "SZ=%%~zI"\r\n'
        'if %SZ% LSS 5000000 (\r\n'
        '  echo.\r\n'
        '  echo [!] HAMROH.exe to^gri yuklanmadi ^(antivirus/Defender bloklagan bo^lishi mumkin^).\r\n'
        '  echo     Windows Security ^> Virus ^& threat protection ^> Allowed threats ^> Restore,\r\n'
        '  echo     yoki %DIR% papkasini istisnoga qo^shib, bu faylni qayta oching.\r\n'
        '  pause & exit /b 1\r\n'
        ')\r\n'
        'set "STARTUP=%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup"\r\n'
        '> "%STARTUP%\\HAMROH.vbs" echo Set s = CreateObject("WScript.Shell")\r\n'
        '>> "%STARTUP%\\HAMROH.vbs" echo s.CurrentDirectory = "%DIR%"\r\n'
        '>> "%STARTUP%\\HAMROH.vbs" echo Do\r\n'
        '>> "%STARTUP%\\HAMROH.vbs" echo   s.Run """%DIR%\\HAMROH.exe""", 0, True\r\n'
        '>> "%STARTUP%\\HAMROH.vbs" echo   WScript.Sleep 5000\r\n'
        '>> "%STARTUP%\\HAMROH.vbs" echo Loop\r\n'
        'echo 3/3 Ishga tushirilmoqda...\r\n'
        'cd /d "%DIR%"\r\n'
        'start "" "%DIR%\\HAMROH.exe"\r\n'
        'start "" wscript "%STARTUP%\\HAMROH.vbs"\r\n'
        "echo.\r\n"
        "echo ======================================\r\n"
        "echo   TAYYOR! Qurilma HAMROH ga ulanmoqda.\r\n"
        "echo   10-20 soniyadan keyin ro^yxatda 'ulangan' bo^ladi.\r\n"
        "echo   Bu oynani yopishingiz mumkin.\r\n"
        "echo ======================================\r\n"
        "timeout /t 12 >nul\r\n"
    )
    return Response(bat, media_type="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="HAMROH-ulash.bat"',
                             "Cache-Control": "no-store"})


@app.get("/t/{token}/mac.sh")
async def taklif_mac_sh(token: str, request: Request):
    """Mac/Linux uchun bir qatorli o'rnatuvchi (Terminalga nusxa): tayyor kalitli agentni yuklaydi, kerakli
    kutubxonalarni o'rnatadi, ishga tushiradi va qurilma yoqilganda o'zi ulanadigan qiladi (launchd)."""
    v, dev = _taklif_dev(token)
    if not dev:
        raise HTTPException(404, "Taklif tasdiqlanmagan")
    site = _site(request)
    sh = r'''#!/bin/bash
set -e
SAYT="__SAYT__"; TOKEN="__TOKEN__"; DIR="$HOME/hamroh_agent"
echo "=== HAMROH ulanmoqda (1-2 daqiqa) ==="
PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then echo "python3 topilmadi. 'xcode-select --install' ni bajaring yoki python.org dan Python 3 o'rnating, keyin qayta urinib ko'ring."; exit 1; fi
mkdir -p "$DIR"
echo "1/3 Dastur yuklanmoqda..."
curl -fsSL -o "$DIR/a.zip" "$SAYT/t/$TOKEN/agent.zip"
cd "$HOME" && (unzip -oq "$DIR/a.zip" || /usr/bin/ditto -x -k "$DIR/a.zip" "$HOME")
echo "2/3 Kutubxonalar o'rnatilmoqda..."
"$PY" -m pip install --user -q -r "$DIR/requirements.txt" >/dev/null 2>&1 || \
  "$PY" -m pip install --user -q websockets mss pillow psutil pyautogui pyperclip >/dev/null 2>&1 || true
PL="$HOME/Library/LaunchAgents/uz.hamroh.agent.plist"
if [ -d "$HOME/Library" ]; then
  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>uz.hamroh.agent</string>
<key>ProgramArguments</key><array><string>__PYPATH__</string><string>$DIR/hamroh_agent.py</string></array>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
<key>WorkingDirectory</key><string>$DIR</string>
</dict></plist>
PLIST
  launchctl unload "$PL" >/dev/null 2>&1 || true
  launchctl load "$PL" >/dev/null 2>&1 || true
fi
echo "3/3 Ishga tushirilmoqda..."
( cd "$DIR" && nohup "$PY" hamroh_agent.py >/dev/null 2>&1 & )
echo "======================================"
echo "  TAYYOR! Qurilma HAMROH ga ulanmoqda."
echo "  10-20 soniyadan keyin ro'yxatda 'ulangan' bo'ladi."
echo "======================================"
'''
    sh = sh.replace("__SAYT__", site).replace("__TOKEN__", token).replace("__PYPATH__", "$PY")
    return Response(sh, media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store"})


# Bir qatorli o'rnatish (kalitsiz: dasturda maxfiy narsa yo'q, qurilma faqat egasi ichki kodni kiritgandagina ulanadi)
@app.get("/o/agent.zip")
async def public_agent_zip(request: Request, turi: str = "noutbuk"):
    return Response(_agent_zip(_site(request), "telefon" if turi == "telefon" else "noutbuk"), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="hamroh_agent.zip"'})


@app.get("/o/telefon")
async def install_phone(request: Request):
    """Termux: curl -sL SAYT/o/telefon | bash"""
    sh = (APP_DIR.parent / "phone_agent" / "setup.sh").read_text(encoding="utf-8").replace("__SAYT__", _site(request))
    return Response(sh, media_type="text/plain; charset=utf-8")


@app.get("/o/windows")
async def install_windows(request: Request):
    """PowerShell: irm SAYT/o/windows | iex"""
    ps = (APP_DIR.parent / "pc_agent" / "setup.ps1").read_text(encoding="utf-8").replace("__SAYT__", _site(request))
    return Response(ps, media_type="text/plain; charset=utf-8")


RELEASE_URL = os.getenv("HAMROH_RELEASE_URL", "https://github.com/coresani5-cloud/Birga/releases/download/hamroh-latest")


@app.get("/o/hamroh.apk")
async def download_apk():
    """HAMROH Android ilovasi (Termux kerak emas)."""
    # ?v= — telefon brauzeri eski (keshdagi) faylni bermasin; har safar eng yangisi
    import time as _t
    return RedirectResponse(f"{RELEASE_URL}/HAMROH.apk?v={int(_t.time())}", status_code=302,
                            headers={"Cache-Control": "no-store"})


@app.get("/o/hamroh-versiya")
async def apk_version():
    """Android ilovasi o'zini yangilash uchun: eng so'nggi versionCode (CI run raqami)."""
    import time as _t
    return RedirectResponse(f"{RELEASE_URL}/HAMROH-versiya.txt?v={int(_t.time())}", status_code=302,
                            headers={"Cache-Control": "no-store"})


@app.get("/o/hamroh.exe")
async def download_exe():
    """HAMROH Windows ilovasi (Python va cmd kerak emas)."""
    return RedirectResponse(f"{RELEASE_URL}/HAMROH.exe", status_code=302)


@app.get("/o/hamroh-exe-versiya")
async def exe_version():
    """Noutbuk ilovasi o'zini yangilash uchun: eng so'nggi versionCode (CI run raqami)."""
    import time as _t
    return RedirectResponse(f"{RELEASE_URL}/HAMROH-exe-versiya.txt?v={int(_t.time())}", status_code=302,
                            headers={"Cache-Control": "no-store"})


@app.get("/o/windows.bat")
async def install_windows_bat(request: Request):
    """Faqat cmd (PowerShell bloklangan kompyuterlar uchun): curl -L -o %TEMP%\\hamroh.bat SAYT/o/windows.bat && %TEMP%\\hamroh.bat"""
    bat = (APP_DIR.parent / "pc_agent" / "setup.bat").read_text(encoding="utf-8").replace("__SAYT__", _site(request))
    return Response(bat.replace("\r\n", "\n").replace("\n", "\r\n"), media_type="text/plain; charset=utf-8")


class KalitIn(BaseModel):
    id: str
    qiymat: str = ""


class KalitTiklashIn(BaseModel):
    items: dict = {}


@app.get("/api/kalitlar", dependencies=[Depends(auth)])
async def kalitlar_list():
    """AI va xizmat kalitlari (Gemini, fal.ai, email ...) — faqat bor/yo'qligi va oxirgi 4 belgisi."""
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


class SozlamaIn(BaseModel):
    pilot: bool | None = None
    avto_fayl: bool | None = None
    tasdiqsiz: bool | None = None


@app.post("/api/sozlama", dependencies=[Depends(auth)])
async def sozlama_set(b: SozlamaIn):
    from . import ulanish
    return ulanish.set_sozlama(b.pilot, b.avto_fayl, b.tasdiqsiz)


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
    return [
        {"id": "ai", "nom": "AI miya", "ulangan": bool(provs), "tafsilot": ai or "kalit yo'q (GEMINI_API_KEY)",
         "asboblar": len(names)},
        {"id": "telegram", "nom": "Telegram bot", "ulangan": bool(settings.tg_token),
         "tafsilot": f"boshliq: {len(settings.tg_boss_ids)} ta · guruh: {'bor' if settings.tg_group_id else 'yo‘q'} · "
                     f"kanal: {'bor' if settings.tg_channel_id else 'yo‘q'} · rasm, video, hujjat, ovoz"
                     if settings.tg_token else "Sozlamalar → API kalitlar ga @BotFather tokenini qo'ying"},
        {"id": "pc", "nom": "Qurilmalar (noutbuk, telefon)", "ulangan": bool(pcs),
         "tafsilot": ", ".join(f"{n} ({hub.kind(n)})" for n in pcs) if pcs
         else f"oxirgi: {hub.last_seen or db.kv_get('pc_last_seen') or '—'}"},
        {"id": "tguser", "nom": "Shaxsiy Telegram (akkaunt)", "ulangan": tg_user.enabled(),
         "tafsilot": ("@" + (tg_user.public().get("username") or "") + " · o'qish, qidirish, tasdiq bilan yuborish")
         if tg_user.enabled() else "Sozlamalar → Shaxsiy Telegram: telefon raqam + kod", "asboblar": 1},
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
            "ishlar": (db.q1("SELECT COUNT(*) n FROM todos WHERE done=0") or {}).get("n"),
            "xarajat_yozuvlari": (db.q1("SELECT COUNT(*) n FROM expenses") or {}).get("n"),
            "jadval": {"ertalabki_brifing": settings.morning_brief_time, "kechki_tekshiruv": "21:00", "zaxira": "23:30"},
            "ai_limit_usd": settings.daily_budget_usd}


@app.get("/api/office", dependencies=[Depends(auth)])
async def office():
    """Ofis sahnasi uchun: muddati o'tgan ishlar, bugungi ishlar foizi, qurilma ulanganmi, oxirgi 24 soat ogohlantirishlar."""
    from .pc_hub import hub
    from .shaxsiy import office_metrics
    return {**office_metrics(), "qurilma_online": bool(hub.online)}


@app.get("/api/dashboard", dependencies=[Depends(auth)])
async def dashboard():
    from . import shaxsiy
    d = shaxsiy.dashboard()
    d["pilot"] = settings.pilot_mode
    d["ai_xarajat_bugun_usd"] = round(core.today_cost(), 3)
    return d


@app.get("/api/weather", dependencies=[Depends(auth)])
async def weather(city: str = ""):
    from . import shaxsiy
    return await shaxsiy.weather(city)


@app.post("/api/weather/city", dependencies=[Depends(auth)])
async def weather_city(b: CityIn):
    db.kv_set("hamroh:shahar", b.city.strip()[:60])
    return {"ok": True, "shahar": b.city.strip()[:60]}


@app.get("/api/todos", dependencies=[Depends(auth)])
async def todos(holat: str = "ochiq", royxat: str | None = None):
    from . import shaxsiy
    return shaxsiy.todo_list(holat, royxat, 300)


@app.post("/api/todos", dependencies=[Depends(auth)])
async def todo_new(t: TodoIn):
    from . import shaxsiy
    return shaxsiy.todo_add(t.title, t.due, t.priority, t.list, t.note)


@app.patch("/api/todos/{tid}", dependencies=[Depends(auth)])
async def todo_patch(tid: int, p: TodoPatch):
    from . import shaxsiy
    return shaxsiy.todo_update(tid, p.done, p.title, p.due, p.priority)


@app.delete("/api/todos/{tid}", dependencies=[Depends(auth)])
async def todo_del(tid: int):
    from . import shaxsiy
    return shaxsiy.todo_update(tid, delete=True)


@app.get("/api/expenses", dependencies=[Depends(auth)])
async def expenses(davr: str = "oy", kategoriya: str | None = None):
    from . import shaxsiy
    r = shaxsiy.expense_report(davr, kategoriya)
    r["turlar"] = list(shaxsiy.EXP_CATS)
    return r


@app.post("/api/expenses", dependencies=[Depends(auth)])
async def expense_new(e: ExpenseIn):
    from . import shaxsiy
    return shaxsiy.expense_add(e.amount, e.category, e.note, e.day, e.kind, e.currency)


@app.delete("/api/expenses/{eid}", dependencies=[Depends(auth)])
async def expense_del(eid: int):
    from . import shaxsiy
    return shaxsiy.expense_delete(eid)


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
        hint = ""
        try:
            from .agent import llm
            miya = [x for x in llm.providers() if llm.kind(x) != "anthropic"]
            if len({llm.kind(x) for x in miya}) <= 1:
                hint = (" Bitta AI band bo'lsa darhol boshqasiga o'tishi uchun Sozlamalar → 🧠 AI miyalar "
                        "bo'limiga yana bepul kalit qo'shing (Cerebras va Groq — bepul va juda tez).")
        except Exception:
            pass
        return ("Kechirasiz, AI miya hozir juda band yoki javob bermadi. "
                "Savolingizni 10–20 soniyadan keyin qayta bering." + hint)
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


@app.get("/api/lenta", dependencies=[Depends(auth)])
async def lenta_get(session: str = Query("app"), after: int = Query(-1)):
    """Jarayon lentasi: agentning qadamlari, havolalari va skrinshotlari (ilova har soniyada so'raydi)."""
    from . import lenta
    return lenta.since(session, after)


@app.post("/api/upload", dependencies=[Depends(auth)])
async def upload(file: UploadFile = File(...)):
    """Boshliq rasm yuklaydi -> agent ko'radi va kerak bo'lsa Telegramga yuboradi."""
    data = await file.read(media.UPLOAD_MAX + 1)
    try:
        rid = media.save(data, (file.content_type or "").lower(), file.filename or "rasm")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": rid, "name": file.filename}


@app.get("/api/file/{rid}", dependencies=[Depends(auth)])
async def file_get(rid: int):
    """HAMROH yasagan yoki yuklangan fayl (ilovada ko'rsatish/yuklab olish uchun)."""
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
    audio = await voice.tts(body.text[:2500])
    return {"audio_b64": base64.b64encode(audio).decode() if audio else None}


@app.post("/api/voice", dependencies=[Depends(auth)])
async def voice_chat(file: UploadFile = File(...), session: str = Query("app"), speak: bool = Query(True),
                     images: str = Query("")):
    """images — Live Vision: ovozli savol paytidagi kamera/ekran kadri (fayl ID lari, vergul bilan)."""
    raw = await file.read()
    try:
        text = await voice.stt(raw, file.filename or "voice.webm")
    except Exception as e:  # noqa
        raise HTTPException(400, f"Ovozni tanib bo'lmadi: {e}")
    ids = [i for i in images.split(",") if i.strip().isdigit()][:3]
    res = await safe_ask(text, session, ids or None)
    res["transcript"] = text
    res["speech"] = speech_uz.humanize(voice.clean_for_speech(res.get("text") or ""))
    if speak:
        audio = await voice.tts(res["text"], human=True)
        res["audio_b64"] = base64.b64encode(audio).decode() if audio else None
    return res


@app.get("/api/reports/{kind}", dependencies=[Depends(auth)])
async def report(kind: str, period: str = "bugun", date_from: str | None = None, date_to: str | None = None):
    fn = {"social": lambda: reports.social_report(30)}.get(kind)
    if not fn:
        raise HTTPException(404, "Bunday hisobot yo'q")
    return fn()


class KnowledgeIn(BaseModel):
    text: str
    category: str = "umumiy"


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


@app.post("/api/sync", dependencies=[Depends(auth)])
async def sync_now():
    return await sync_all()


_SCAN_ACTIONS = ("network_scan", "tarmoq", "lan", "wifi_qurilmalar", "scan_network")

# Server tomoni zaxira: eski agent (network_scan amalini bilmaydigan) uchun ham WiFi/LAN qurilmalarini ko'rsatish.
# Har qanday versiyadagi agent `run_command` ni biladi — shuning uchun `arp -a` orqali ulangan qurilmalarni olamiz.
_OUI_SRV = {
    "fc:fb:fb": "Apple", "a4:83:e7": "Apple", "f0:18:98": "Apple", "3c:15:c2": "Apple", "d0:81:7a": "Apple",
    "ac:de:48": "Apple", "88:66:5a": "Apple", "f4:f5:d8": "Google", "da:a1:19": "Google", "00:1a:11": "Google",
    "50:8f:4c": "Xiaomi", "64:09:80": "Xiaomi", "fc:64:ba": "Xiaomi", "28:6c:07": "Xiaomi", "a4:50:46": "Xiaomi",
    "00:1d:7e": "Cisco", "00:50:56": "VMware", "08:00:27": "VirtualBox", "b8:27:eb": "Raspberry Pi",
    "dc:a6:32": "Raspberry Pi", "e4:5f:01": "Raspberry Pi", "00:0c:29": "VMware", "f8:ff:c2": "Apple",
    "ac:bc:32": "Apple", "40:b0:76": "Asus", "2c:56:dc": "Asus", "38:d5:47": "Asus", "1c:b7:2c": "Asus",
    "d4:6e:0e": "TP-Link", "50:c7:bf": "TP-Link", "a4:2b:b0": "TP-Link", "14:cc:20": "TP-Link",
    "00:12:fb": "Samsung", "5c:0a:5b": "Samsung", "e8:50:8b": "Samsung", "34:23:ba": "Samsung",
    "00:1e:c2": "Apple", "9c:b6:d0": "Rivet/Intel", "3c:a6:f6": "Apple", "48:5a:3f": "Wistron",
}


def _vendor_srv(mac: str) -> str:
    return _OUI_SRV.get((mac or "")[:8].lower(), "")


async def _scan_via_arp(pc: str | None) -> dict:
    """arp -a buyrug'i orqali (eski agentlar ham qo'llaydi) tarmoqdagi qurilmalar ro'yxatini tuzadi."""
    import re
    r = await hub.call("run_command", {"cmd": "arp -a"}, pc=pc or None, timeout=40)
    if not r.get("ok"):
        return r
    data = r.get("data") or {}
    out = ""
    for k in ("stdout", "chiqish", "natija", "output", "text"):
        if isinstance(data.get(k), str) and data[k].strip():
            out = data[k]; break
    if not out and isinstance(data, str):
        out = data
    mening_ip = ""
    mi = re.search(r"Interface:\s*(\d+\.\d+\.\d+\.\d+)", out)
    if mi:
        mening_ip = mi.group(1)
    seen, qur = set(), []
    pat = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})[\s\S]{0,40}?((?:[0-9a-fA-F]{2}[-:]){5}[0-9a-fA-F]{2})")
    for ip, mac in pat.findall(out):
        mac = mac.replace("-", ":").lower()
        if ip in seen or ip.endswith(".255") or ip.startswith(("224.", "239.", "255.")):
            continue
        if mac in ("ff:ff:ff:ff:ff:ff",) or mac.startswith(("01:00:5e", "33:33", "ff:ff")):
            continue
        seen.add(ip)
        last = ip.rsplit(".", 1)[-1]
        qur.append({"ip": ip, "mac": mac, "nomi": ip,
                    "ishlab_chiqaruvchi": _vendor_srv(mac),
                    "router": last == "1", "ozim": bool(mening_ip) and ip == mening_ip})
    qur.sort(key=lambda d: tuple(int(x) for x in d["ip"].split(".")))
    tarmoq = (mening_ip.rsplit(".", 1)[0] + ".0/24") if mening_ip else ""
    return {"ok": True, "data": {"qurilmalar": qur, "soni": len(qur), "tarmoq": tarmoq,
                                 "mening_ip": mening_ip, "manba": "arp"}, "pc": r.get("pc")}


@app.post("/api/pc/{action}", dependencies=[Depends(auth)])
async def pc_action(action: str, params: dict | None = None, pc: str | None = None):
    slow = action in _SCAN_ACTIONS
    r = await hub.call(action, params or {}, pc=pc or None,
                       timeout=(90 if slow else 120 if action in ("video", "show_image", "wallpaper", "ekranga_chiqar") else 60))
    # Eski agent network_scan ni bilmasa — server o'zi arp -a orqali ro'yxat tuzadi (hech narsa o'rnatish shart emas)
    if slow and not r.get("ok") and re.search(r"Noma'?lum amal", str(r.get("error") or ""), re.I):
        try:
            fb = await _scan_via_arp(pc)
            if fb.get("ok"):
                fb["data"]["eslatma"] = "Eski agent orqali (arp) — to'liq ro'yxat uchun HAMROH.exe ni yangilang"
                return fb
        except Exception as e:  # noqa
            log.warning("network_scan arp zaxira xatosi: %s", e)
    return r


VOICE_NOTE = ("[Bu buyruq egamning {turi}idan ({name}) ovoz bilan, ilovani ochmasdan aytildi: \"HAMROH, ...\". Amalni AYNAN SHU "
              "qurilmada bajar ({asbob} asbobi, qurilma=\"{name}\"): sayt, video, YouTube — open_url bilan; ilova — open_app. "
              "Javobing ovoz bilan o'qiladi: 1-2 qisqa jumla, ro'yxatsiz.]\n")


async def device_voice(name: str, msg: dict) -> dict:
    """Qurilmadagi uyg'otuvchi so'z: matn (qurilmaning o'zida tanilgan) yoki audio (serverda tanib olinadi)."""
    text = (msg.get("text") or "").strip()
    if not text and msg.get("b64"):
        try:
            text = await voice.stt(base64.b64decode(msg["b64"]), msg.get("fayl") or "voice.wav")
        except Exception as e:  # noqa
            return {"text": "Gapingizni tushunmadim, yana bir bor ayting.", "xato": str(e)[:200]}
    if not text:
        return {"text": "Gapingizni eshitmadim."}
    turi = hub.kind(name)
    note = VOICE_NOTE.format(turi="telefon" if turi == "telefon" else "noutbuk", name=name, asbob=turi)
    res = await safe_ask(note + text, "ovoz:" + name)
    out = {"text": res.get("text") or "", "transcript": text, "savol": bool(res.get("kutilmoqda")) or (res.get("text") or "").rstrip().endswith("?")}
    out["speech"] = speech_uz.humanize(voice.clean_for_speech(out["text"]))
    if msg.get("audio", True):
        audio = await voice.tts(out["text"], human=True)
        out["audio_b64"] = base64.b64encode(audio).decode() if audio else None
    db.audit("pc:" + name, "voice", {"q": text[:200]})
    return out


hub.on_voice = device_voice


@app.websocket("/ws/pc")
async def ws_pc(ws: WebSocket, name: str = "noutbuk", secret: str = ""):
    from . import ulanish
    dev = ulanish.pc_device(secret)                   # ichki kod bilan ulangan qurilma kaliti yoki .env dagi AQLON_PC_SECRET
    if dev is None:
        await ws.close(code=4401)
        return
    await hub.serve(ws, dev.get("name") or name)      # qurilma nomi kalitga bog'langan — boshqa nom bilan kira olmaydi


@app.get("/healthz")
async def healthz():
    """Uyg'oq ushlab turish (Cloudflare cron har 10 daqiqada) va tez tekshiruv uchun — kalitsiz, yengil."""
    return {"ok": True, "t": int(time.time())}


# HAMROH yasagan saytlar/ilovalar (dastur_yasash): ochiq havola, sandbox — HAMROH kalitlariga yeta olmaydi
@app.get("/s/{slug}")
async def sayt_redirect(slug: str):
    return RedirectResponse(f"/s/{slug}/", status_code=301)


@app.get("/s/{slug}/{path:path}")
async def sayt(slug: str, path: str = ""):
    from . import saytlar
    r = saytlar.render(slug, path)
    if not r:
        return Response("Sahifa topilmadi", status_code=404, media_type="text/plain; charset=utf-8")
    return Response(r[0], media_type=r[1], headers={"Content-Security-Policy": saytlar.CSP, "X-Content-Type-Options": "nosniff",
                                                     "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


# Demo (joylanmagan) versiya — maxfiy kalitli havola, faqat egasi uchun
@app.get("/d/{token}")
async def demo_redirect(token: str):
    return RedirectResponse(f"/d/{token}/", status_code=301)


@app.get("/d/{token}/{path:path}")
async def demo_sayt(token: str, path: str = ""):
    from . import saytlar
    slug = saytlar.by_demo(token)
    r = saytlar.render(slug, path, demo=True) if slug else None
    if not r:
        return Response("Demo topilmadi", status_code=404, media_type="text/plain; charset=utf-8")
    return Response(r[0], media_type=r[1], headers={"Content-Security-Policy": saytlar.CSP, "X-Content-Type-Options": "nosniff",
                                                     "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                                     "X-Robots-Tag": "noindex"})


@app.get("/")
async def index():
    return FileResponse(APP_DIR / "index.html")


if APP_DIR.exists():
    app.mount("/", StaticFiles(directory=APP_DIR), name="app")
