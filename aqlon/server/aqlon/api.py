"""Boshliq ilovasi (noutbuk + telefon PWA) uchun API."""
import base64
import logging
import time
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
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


def auth(request: Request, authorization: str = Header(default="")):
    ip = request.client.host if request.client else "?"
    _check_ip(ip)
    if authorization.replace("Bearer ", "").strip() != settings.boss_token:
        _fail(ip)
        raise HTTPException(401, "Ruxsat yo'q")


class ChatIn(BaseModel):
    text: str
    session: str = "app"
    speak: bool = False
    images: list[int] = []


class TtsIn(BaseModel):
    text: str


class TaskIn(BaseModel):
    title: str
    assignee: str
    description: str = ""
    deadline: str | None = None
    priority: str = "oddiy"


class TaskPatch(BaseModel):
    status: str | None = None
    comment: str | None = None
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


@app.post("/api/login")
async def login(body: dict, request: Request):
    ip = request.client.host if request.client else "?"
    _check_ip(ip)
    if body.get("token") != settings.boss_token:
        _fail(ip)
        raise HTTPException(401, "Parol noto'g'ri")
    return {"ok": True, "company": settings.company}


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
        "onec_odata": onec.odata.enabled, "pc_agents": hub.online, "pc_info": hub.info,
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
            if f.is_file() and f.name != "config.json":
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
    audio = await voice.tts(body.text[:2500])
    return {"audio_b64": base64.b64encode(audio).decode() if audio else None}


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
    return await ops.create_task(t.title, t.assignee, t.description, t.deadline, t.priority)


@app.patch("/api/tasks/{tid}", dependencies=[Depends(auth)])
async def patch_task(tid: int, p: TaskPatch):
    return await ops.update_task(tid, p.status, p.comment, p.rating)


@app.get("/api/employees", dependencies=[Depends(auth)])
async def employees():
    return {"xodimlar": db.q("SELECT id,name,role,phone,tg_id IS NOT NULL AS telegram,hodim_id FROM employees WHERE active=1"),
            "kpi": reports.employee_kpi("30kun")["xodimlar"]}


@app.post("/api/employees", dependencies=[Depends(auth)])
async def add_emp(e: EmployeeIn):
    return ops.add_employee(e.name, e.role, e.phone)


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
async def pc_action(action: str, params: dict | None = None):
    return await hub.call(action, params or {})


@app.websocket("/ws/pc")
async def ws_pc(ws: WebSocket, name: str = "ofis-pc", secret: str = ""):
    from . import ulanish
    if not ulanish.pc_auth(secret):                   # .env dagi AQLON_PC_SECRET yoki ilovada yaratilgan kompyuter kaliti
        await ws.close(code=4401)
        return
    await hub.serve(ws, name)


@app.get("/healthz")
async def healthz():
    """Uyg'oq ushlab turish (Cloudflare cron har 10 daqiqada) va tez tekshiruv uchun — kalitsiz, yengil."""
    return {"ok": True, "t": int(time.time())}


@app.get("/")
async def index():
    return FileResponse(APP_DIR / "index.html")


if APP_DIR.exists():
    app.mount("/", StaticFiles(directory=APP_DIR), name="app")
