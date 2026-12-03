"""AQLon HTTP API (FastAPI) + boshliq ilovasini (app/) tarqatish."""
from __future__ import annotations

import base64
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import alerts, backup, db, demo_data, features, forecast, reports, security, voice
from .agent import get_agent
from .config import settings
from .pc_hub import PCUlanmagan, hub
from .security import api_limiter, login_himoya, parol_togri, sessiya_och, sessiya_tekshir, sessiya_yop
from .timeutil import bugun_str, hozir_str
from .tools import tasdiqni_bajar

log = logging.getLogger("aqlon.api")


def _ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    security.parol_tekshiruvi()
    if settings.demo and demo_data.seed():
        log.info("Demo ma'lumotlar yuklandi")
    from . import scheduler, telegram_bot
    app.state.bot = telegram_bot.start()
    app.state.scheduler = scheduler.start()
    yield
    for k in ("bot", "scheduler"):
        t = getattr(app.state, k, None)
        if t:
            t.stop.set()


app = FastAPI(title="AQLon", version="1.0", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def himoya(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        ok, kut = api_limiter.ruxsat(_ip(request))
        if not ok:
            return JSONResponse({"detail": "Juda ko'p so'rov. Biroz kuting."}, status_code=429,
                                headers={"Retry-After": str(kut)})
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    return resp


def auth(request: Request) -> str:
    h = request.headers.get("authorization", "")
    token = h[7:].strip() if h.lower().startswith("bearer ") else ""
    if not sessiya_tekshir(token):
        raise HTTPException(401, "Avval tizimga kiring")
    return token


# ------------------------------------------------------------------ Modellar
class LoginIn(BaseModel):
    parol: str = Field("", max_length=500)


class ChatIn(BaseModel):
    xabar: str = Field(..., max_length=4000)
    sessiya: str = Field("boshliq", max_length=64)


class TasdiqIn(BaseModel):
    qaror: bool


class XodimIn(BaseModel):
    ism: str = Field(..., min_length=2, max_length=120)
    lavozim: str = Field("", max_length=120)
    telefon: str = Field("", max_length=40)
    menejer: bool = False
    hodim_id: str | None = None


class XodimPatch(BaseModel):
    faol: bool | None = None
    lavozim: str | None = None
    telefon: str | None = None


class VazifaIn(BaseModel):
    sarlavha: str = Field(..., min_length=2, max_length=300)
    xodim_id: int | None = None
    muddat: str | None = None
    muhimlik: str = Field("orta", pattern="^(past|orta|yuqori)$")
    tavsif: str = Field("", max_length=2000)


class VazifaPatch(BaseModel):
    holat: str | None = Field(None, pattern="^(ochiq|jarayonda|bajarildi|bekor)$")
    baho: int | None = Field(None, ge=1, le=5)


class BuyruqIn(BaseModel):
    sarlavha: str = Field(..., min_length=2, max_length=300)
    matn: str = Field("", max_length=8000)
    raqam: str = Field("", max_length=40)
    turi: str = Field("buyruq", pattern="^(buyruq|qonun)$")


class SyncIn(BaseModel):
    tizim: str = Field("1c", pattern="^(1c|ksb|hodim|instagram)$")


class PostIn(BaseModel):
    brend: str
    tovar_id: int | None = None
    mavzu: str = ""
    platforma: str = Field("telegram", pattern="^(instagram|telegram)$")


# ------------------------------------------------------------------ Kirish
@app.get("/api/health")
def health():
    return {"ok": True, "vaqt": hozir_str(), "demo": settings.demo}


@app.post("/api/login")
def login(body: LoginIn, request: Request):
    ip = _ip(request)
    kut = login_himoya.bloklangan(ip)
    if kut:
        db.audit("login_bloklandi", "", ip)
        return JSONResponse({"detail": f"Juda ko'p noto'g'ri urinish. {kut // 60 + 1} daqiqadan keyin urinib ko'ring."},
                            status_code=429, headers={"Retry-After": str(kut)})
    if not parol_togri(body.parol):
        login_himoya.xato(ip)
        db.audit("login_xato", "", ip)
        raise HTTPException(401, "Parol noto'g'ri")
    login_himoya.muvaffaqiyat(ip)
    db.audit("login", "", ip)
    return {"token": sessiya_och(ip), "demo": settings.demo}


@app.post("/api/logout")
def logout(token: str = Depends(auth)):
    sessiya_yop(token)
    return {"ok": True}


@app.get("/api/me")
def me(_: str = Depends(auth)):
    return {"demo": settings.demo, "ai": get_agent().jonli, "ovoz": voice.mavjud(),
            "telegram": bool(settings.tg_token), "pc": hub.ulangan(), "model": settings.model}


# ------------------------------------------------------------------ Bosh sahifa va chat
def _pc_holat() -> dict:
    h = hub.holat()
    if not h["ulangan"] and settings.demo:
        h.update({"demo": True, "nomi": "KASSA-PC (demo)", "oxirgi_aloqa": hozir_str(), "tizim": "Windows 10",
                  "papkalar": ["C:\\KSB\\export", "C:\\1C\\Reports"]})
    h["sinxron"] = {t: db.get_setting(f"sync:{t}") for t in ("1c", "ksb", "hodim", "instagram")}
    return h


@app.get("/api/dashboard")
def dashboard(_: str = Depends(auth)):
    d = reports.dashboard(_pc_holat())
    d["demo"] = settings.demo
    return d


@app.post("/api/chat")
def chat(body: ChatIn, _: str = Depends(auth)):
    return get_agent().javob(body.xabar, body.sessiya)


@app.get("/api/chat/tarix")
def chat_tarix(sessiya: str = "boshliq", _: str = Depends(auth)):
    return db.query("SELECT rol, matn, created_at FROM chat_tarix WHERE sessiya=? ORDER BY id DESC LIMIT 40",
                    (sessiya,))[::-1]


@app.post("/api/voice")
async def voice_chat(audio: UploadFile = File(...), sessiya: str = Form("boshliq"), matn: str = Form(""),
                     _: str = Depends(auth)):
    from starlette.concurrency import run_in_threadpool
    data = await audio.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "Audio juda katta")
    savol = matn.strip() or await run_in_threadpool(voice.matnga, data, audio.filename or "ovoz.webm",
                                                    audio.content_type or "audio/webm")
    if not savol:
        return {"xato": "Ovozni tanib bo'lmadi. ElevenLabs kaliti (ELEVENLABS_API_KEY) ulanmagan yoki "
                        "ovoz juda qisqa — matn bilan yozib ko'ring." if not voice.mavjud()
                else "Ovozni tanib bo'lmadi, qaytadan gapiring."}
    r = await run_in_threadpool(get_agent().javob, savol, sessiya)
    r["matn"] = savol
    r["audio_b64"] = await run_in_threadpool(voice.ovozga, r["javob"])
    return r


@app.post("/api/tasdiq/{tid}")
def tasdiq(tid: int, body: TasdiqIn, _: str = Depends(auth)):
    return tasdiqni_bajar(tid, body.qaror)


@app.get("/api/tasdiqlar")
def tasdiqlar(_: str = Depends(auth)):
    return db.query("SELECT id, tool, tavsif, holat, created_at FROM tasdiqlar ORDER BY id DESC LIMIT 50")


# ------------------------------------------------------------------ Xodimlar
@app.get("/api/xodimlar")
def xodimlar(_: str = Depends(auth)):
    kpi = {r["id"]: r for r in reports.kpi_reyting()}
    dav = reports.davomat_hisobot()
    dmap = {r["id"]: r for r in dav["xodimlar"]}
    bugun = {r["id"]: r["holat"] for r in db.query(
        "SELECT x.id, d.holat FROM xodimlar x LEFT JOIN davomat d ON d.xodim_id=x.id AND d.sana=?", (bugun_str(),))}
    out = []
    for x in db.query("SELECT id, ism, lavozim, telefon, telegram_id, link_code, menejer, faol FROM xodimlar "
                      "ORDER BY faol DESC, ism"):
        k = kpi.get(x["id"], {})
        out.append({**x, "telegram": bool(x.pop("telegram_id")), "kpi": k.get("ball"),
                    "davomat_foiz": dmap.get(x["id"], {}).get("foiz"), "bugun": bugun.get(x["id"]) or "malumot_yoq",
                    "kechikish": dmap.get(x["id"], {}).get("kechikdi", 0),
                    "kelmagan": dmap.get(x["id"], {}).get("kelmadi", 0)})
    return out


@app.post("/api/xodimlar")
def xodim_qosh(body: XodimIn, _: str = Depends(auth)):
    import secrets
    kod = "AQ" + "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(5))
    xid = db.execute("INSERT INTO xodimlar(ism,lavozim,telefon,menejer,hodim_id,link_code) VALUES(?,?,?,?,?,?)",
                     (body.ism.strip(), body.lavozim, body.telefon, int(body.menejer), body.hodim_id, kod))
    db.audit("xodim_qoshildi", body.ism)
    return {"id": xid, "link_code": kod,
            "izoh": f"Xodim Telegram botga /start {kod} yuborib ulanadi."}


@app.patch("/api/xodimlar/{xid}")
def xodim_ozgartir(xid: int, body: XodimPatch, _: str = Depends(auth)):
    for k, v in body.model_dump(exclude_none=True).items():
        db.execute(f"UPDATE xodimlar SET {k}=? WHERE id=?", (int(v) if isinstance(v, bool) else v, xid))
    db.audit("xodim_ozgardi", f"#{xid} {body.model_dump(exclude_none=True)}")
    return {"ok": True}


# ------------------------------------------------------------------ Vazifalar va buyruqlar
@app.get("/api/vazifalar")
def vazifalar(filtr: str = "ochiq", _: str = Depends(auth)):
    from .tools import _vazifalar_royxati
    return _vazifalar_royxati(filtr)


@app.post("/api/vazifalar")
def vazifa_qosh(body: VazifaIn, _: str = Depends(auth)):
    from .tools import _vazifa_yaratish
    r = _vazifa_yaratish(body.sarlavha, body.xodim_id, body.muddat, body.muhimlik, body.tavsif)
    db.audit("vazifa_qoshildi", body.sarlavha)
    return r


@app.patch("/api/vazifalar/{vid}")
def vazifa_ozgartir(vid: int, body: VazifaPatch, _: str = Depends(auth)):
    if not db.one("SELECT id FROM vazifalar WHERE id=?", (vid,)):
        raise HTTPException(404, "Vazifa topilmadi")
    if body.holat:
        db.execute("UPDATE vazifalar SET holat=?, bajarilgan_at=? WHERE id=?",
                   (body.holat, hozir_str() if body.holat == "bajarildi" else None, vid))
    if body.baho:
        db.execute("UPDATE vazifalar SET baho=? WHERE id=?", (body.baho, vid))
    db.audit("vazifa_ozgardi", f"#{vid} {body.model_dump(exclude_none=True)}")
    return {"ok": True}


@app.get("/api/buyruqlar")
def buyruqlar(_: str = Depends(auth)):
    xodimlar_ = db.query("SELECT id, ism FROM xodimlar WHERE faol=1 ORDER BY ism")
    out = []
    for b in db.query("SELECT * FROM buyruqlar ORDER BY id DESC"):
        tan = {r["xodim_id"]: r["tanishgan_at"] for r in
               db.query("SELECT xodim_id, tanishgan_at FROM tanishuv WHERE buyruq_id=?", (b["id"],))}
        b["tanishganlar"] = [{"ism": x["ism"], "vaqt": tan[x["id"]]} for x in xodimlar_ if x["id"] in tan]
        b["tanishmaganlar"] = [x["ism"] for x in xodimlar_ if x["id"] not in tan]
        out.append(b)
    return out


@app.post("/api/buyruqlar")
def buyruq_qosh(body: BuyruqIn, _: str = Depends(auth)):
    from . import notify
    bid = db.execute("INSERT INTO buyruqlar(raqam,turi,sarlavha,matn) VALUES(?,?,?,?)",
                     (body.raqam, body.turi, body.sarlavha, body.matn))
    yuborildi = 0
    for x in db.query("SELECT telegram_id FROM xodimlar WHERE faol=1 AND telegram_id IS NOT NULL"):
        if notify.yubor(x["telegram_id"], f"📜 Yangi {body.turi}: {body.raqam} {body.sarlavha}\n\n{body.matn}",
                        [[{"text": "📖 Tanishdim", "callback_data": f"tanish:{bid}"}]]):
            yuborildi += 1
    db.audit("buyruq_qoshildi", body.sarlavha)
    return {"id": bid, "yuborildi": yuborildi}


# ------------------------------------------------------------------ Hisobotlar
@app.get("/api/hisobot/{turi}")
def hisobot(turi: str, dan: str | None = None, gacha: str | None = None, _: str = Depends(auth)):
    try:
        if turi == "savdo":
            return reports.savdo_hisobot(dan, gacha)
        if turi == "ombor":
            return reports.ombor_hisobot()
        if turi == "qarzdorlar":
            return reports.qarzdorlar()
        if turi == "audit":
            return reports.buxgalteriya_audit(dan, gacha)
        if turi == "davomat":
            return reports.davomat_hisobot(dan, gacha)
        if turi == "kpi":
            return reports.kpi_reyting(dan, gacha)
    except ValueError:
        raise HTTPException(400, "Sana formati: YYYY-MM-DD")
    raise HTTPException(404, "Bunday hisobot yo'q")


@app.get("/api/ijtimoiy")
def ijtimoiy(kunlar: int = 30, _: str = Depends(auth)):
    r = reports.ijtimoiy_xulosa(max(7, min(kunlar, 90)))
    r["postlar"] = db.query("SELECT id, brend, platforma, matn, holat, created_at FROM postlar ORDER BY id DESC LIMIT 20")
    return r


@app.get("/api/prognoz")
def prognoz(kunlar: int = 7, _: str = Depends(auth)):
    return forecast.savdo_prognozi(kunlar)


@app.get("/api/buyurtma")
def buyurtma(_: str = Depends(auth)):
    return forecast.buyurtma_tavsiyasi()


@app.get("/api/ogohlantirishlar")
def ogohlantirishlar(_: str = Depends(auth)):
    return reports.ogohlantirishlar(50)


@app.post("/api/ogohlantirishlar/tekshir")
def ogoh_tekshir(_: str = Depends(auth)):
    return {"yangi": alerts.tekshir()}


@app.post("/api/qarz/eslatmalar")
def qarz_eslatmalar(_: str = Depends(auth)):
    return features.qarz_eslatmalari()


@app.get("/api/brifing")
def brifing(_: str = Depends(auth)):
    return {"matn": features.ertalabki_brifing()}


@app.get("/api/guruh-tahlili")
def guruh(kunlar: int = 7, _: str = Depends(auth)):
    return features.guruh_tahlili(kunlar)


@app.get("/api/tovarlar")
def tovarlar(_: str = Depends(auth)):
    return db.query("SELECT id, nomi, brend, kategoriya, narx FROM tovarlar ORDER BY brend, nomi")


@app.post("/api/kontent/tayyorla")
def kontent(body: PostIn, _: str = Depends(auth)):
    return features.post_tayyorla(body.brend, body.tovar_id, body.mavzu, body.platforma)


@app.post("/api/kontent/{pid}/joylash")
def kontent_joylash(pid: int, _: str = Depends(auth)):
    """Joylash tashqi ta'sir — shuning uchun avval tasdiq navbatiga qo'yiladi."""
    from .tools import run_tool
    if not db.one("SELECT id FROM postlar WHERE id=?", (pid,)):
        raise HTTPException(404, "Post topilmadi")
    return run_tool("post_joylash", {"post_id": pid})


@app.get("/api/audit")
def audit_log(limit: int = 200, _: str = Depends(auth)):
    return db.query("SELECT id, vaqt, ip, harakat, tafsilot FROM audit_log ORDER BY id DESC LIMIT ?",
                    (max(1, min(limit, 1000)),))


@app.post("/api/zaxira")
def zaxira(request: Request, _: str = Depends(auth)):
    return {"fayl": Path(backup.zaxira_ol()).name}


# ------------------------------------------------------------------ Kompyuter (PC agent)
@app.get("/api/status")
def status(_: str = Depends(auth)):
    return _pc_holat()


DEMO_EKRAN = """<svg xmlns='http://www.w3.org/2000/svg' width='1280' height='720'><rect width='1280' height='720'
fill='#0b1630'/><rect x='0' y='680' width='1280' height='40' fill='#13224a'/><rect x='60' y='60' width='760'
height='520' rx='8' fill='#f3f5fb'/><rect x='60' y='60' width='760' height='36' rx='8' fill='#ffd34d'/><text x='80'
y='84' font-family='Arial' font-size='18'>1C:Predpriyatie — Savdo hisoboti</text><g font-family='Arial'
font-size='15' fill='#333'><text x='90' y='140'>Hujjat</text><text x='300' y='140'>Mijoz</text><text x='600'
y='140'>Summa</text></g><g fill='#dfe5f2'><rect x='80' y='155' width='720' height='28'/><rect x='80' y='215'
width='720' height='28'/><rect x='80' y='275' width='720' height='28'/></g><rect x='860' y='60' width='360'
height='300' rx='8' fill='#1d2b55'/><text x='880' y='100' fill='#9ecbff' font-family='Arial' font-size='18'>KSB
eksport</text><text x='540' y='705' fill='#9ecbff' font-family='Arial' font-size='14'>DEMO ekran rasmi</text></svg>"""


@app.post("/api/pc/screenshot")
async def pc_screenshot(_: str = Depends(auth)):
    if not hub.ulangan():
        if settings.demo:
            return {"ok": True, "demo": True, "mime": "image/svg+xml",
                    "image_b64": base64.b64encode(DEMO_EKRAN.encode()).decode()}
        raise HTTPException(503, "Kompyuter (PC agent) ulanmagan")
    try:
        r = await hub.request("screenshot", timeout=40)
    except (PCUlanmagan, RuntimeError, TimeoutError) as e:
        raise HTTPException(502, f"PC agent javob bermadi: {e}")
    db.audit("screenshot")
    return {"ok": True, "mime": r.get("mime", "image/png"), "image_b64": r.get("image_b64")}


@app.post("/api/pc/ping")
async def pc_ping(_: str = Depends(auth)):
    try:
        return await hub.request("ping", timeout=10)
    except PCUlanmagan:
        raise HTTPException(503, "Kompyuter (PC agent) ulanmagan")


@app.post("/api/pc/sync")
def pc_sync(body: SyncIn, _: str = Depends(auth)):
    from .integrations import sinxronlash
    try:
        return sinxronlash(body.tizim, hub)
    except PCUlanmagan as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        return {"ok": False, "xato": f"{type(e).__name__}: {e}"}


@app.websocket("/ws/pc")
async def ws_pc(ws: WebSocket):
    import hmac
    token = ws.query_params.get("token", "")
    if not settings.pc_token or not hmac.compare_digest(token.encode(), settings.pc_token.encode()):
        await ws.close(code=4403)
        db.audit("pc_ruxsatsiz", "", ws.client.host if ws.client else "")
        return
    await hub.handle(ws)


# ------------------------------------------------------------------ Ilova (PWA)
_app_dir = Path(settings.app_dir)
if _app_dir.exists():
    @app.get("/sw.js", include_in_schema=False)
    def sw():
        return FileResponse(_app_dir / "sw.js", media_type="application/javascript",
                            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

    app.mount("/", StaticFiles(directory=str(_app_dir), html=True), name="app")
