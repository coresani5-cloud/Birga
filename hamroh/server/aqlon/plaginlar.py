"""Plaginlar — Claude'dagi kabi MCP (Model Context Protocol) serverlarini ulash.

Egasi ilovada (Sozlamalar → Plaginlar) katalogdan tanlaydi yoki o'z MCP manzilini qo'yadi. Ulash usullari:
  - ochiq (kalitsiz), - token (Bearer API kalit), - OAuth (MCP spec: protected-resource metadata → avtorizatsiya
    serveri → dinamik ro'yxatdan o'tish → PKCE → /api/plaginlar/callback).
Ulangan plaginning asboblari `plagin` agent asbobi orqali chaqiriladi; faqat o'qiydigan (readOnlyHint) bo'lmagan
asboblar egasining tasdig'i bilan ishlaydi.

Ma'lumot `conn:plaginlar` kalitida (shifrlangan omborga ham sinxronlanadi): url, tokenlar, asboblar ro'yxati.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
import time
from urllib.parse import urlencode, urlparse

import httpx

from . import db

log = logging.getLogger("hamroh.plaginlar")
KEY = "conn:plaginlar"
PROTO = "2025-06-18"
UA = {"User-Agent": "HAMROH/1.0"}

# Ishonchli ochiq MCP manzillari. auth: ochiq | token | oauth (token — API kalit/PAT; oauth — kirish oynasi)
KATALOG = [
    {"id": "github", "nom": "GitHub", "url": "https://api.githubcopilot.com/mcp/", "auth": "token",
     "tavsif": "Repolar, issue, PR, kod qidirish, fayl o'zgartirish", "kalit_havola": "https://github.com/settings/tokens/new?scopes=repo,workflow,user&description=HAMROH"},
    {"id": "notion", "nom": "Notion", "url": "https://mcp.notion.com/mcp", "auth": "oauth",
     "tavsif": "Sahifalar, bazalar, eslatmalar — o'qish, yozish, qidirish"},
    {"id": "linear", "nom": "Linear", "url": "https://mcp.linear.app/mcp", "auth": "oauth",
     "tavsif": "Vazifalar, loyihalar, sprintlar"},
    {"id": "sentry", "nom": "Sentry", "url": "https://mcp.sentry.dev/mcp", "auth": "oauth",
     "tavsif": "Ilova xatolari va ularni tahlil qilish"},
    {"id": "huggingface", "nom": "Hugging Face", "url": "https://huggingface.co/mcp", "auth": "token",
     "tavsif": "AI modellar, datasetlar, Spaces (rasm/ovoz modellari)", "kalit_havola": "https://huggingface.co/settings/tokens"},
    {"id": "vercel", "nom": "Vercel", "url": "https://mcp.vercel.com", "auth": "oauth",
     "tavsif": "Saytlarni joylash, domenlar, loglar"},
    {"id": "supabase", "nom": "Supabase", "url": "https://mcp.supabase.com/mcp", "auth": "oauth",
     "tavsif": "Ma'lumotlar bazasi, SQL, jadvallar"},
    {"id": "cloudflare", "nom": "Cloudflare", "url": "https://mcp.cloudflare.com/mcp", "auth": "oauth",
     "tavsif": "Workerlar, DNS, saqlash (KV, R2, D1)"},
    {"id": "render", "nom": "Render", "url": "https://mcp.render.com/mcp", "auth": "token",
     "tavsif": "Serverlar, deploy, loglar", "kalit_havola": "https://dashboard.render.com/u/settings#api-keys"},
    {"id": "stripe", "nom": "Stripe", "url": "https://mcp.stripe.com", "auth": "token",
     "tavsif": "To'lovlar, mijozlar, hisob-fakturalar", "kalit_havola": "https://dashboard.stripe.com/apikeys"},
    {"id": "canva", "nom": "Canva", "url": "https://mcp.canva.com/mcp", "auth": "oauth",
     "tavsif": "Dizaynlar yaratish va tahrirlash, eksport"},
    {"id": "figma", "nom": "Figma", "url": "https://mcp.figma.com/mcp", "auth": "oauth",
     "tavsif": "Dizayn fayllari, komponentlar, dizayndan kod"},
    {"id": "elevenlabs", "nom": "ElevenLabs", "url": "https://api.elevenlabs.io/v1/mcp", "auth": "oauth",
     "tavsif": "Ovoz yaratish, ovozli agentlar, transkripsiya"},
    {"id": "zapier", "nom": "Zapier (8000+ ilova)", "url": "", "auth": "ochiq",
     "tavsif": "Gmail, Google Sheets, Calendar, Slack, Trello… — mcp.zapier.com da shaxsiy manzil oling va shu yerga qo'ying",
     "kalit_havola": "https://mcp.zapier.com"},
    {"id": "deepwiki", "nom": "DeepWiki", "url": "https://mcp.deepwiki.com/mcp", "auth": "ochiq",
     "tavsif": "Istalgan ochiq GitHub loyihasi bo'yicha savol-javob (kalitsiz)"},
    {"id": "context7", "nom": "Context7", "url": "https://mcp.context7.com/mcp", "auth": "ochiq",
     "tavsif": "Dasturlash kutubxonalarining eng yangi hujjatlari (kalitsiz)"},
]
BY_KAT = {k["id"]: k for k in KATALOG}


class AuthNeeded(Exception):
    def __init__(self, www: str = ""):
        super().__init__("Avtorizatsiya kerak")
        self.www = www


class McpError(Exception):
    pass


# ------------------------------------------------------------------ saqlash
def _all() -> dict:
    v = db.kv_get(KEY)
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:  # noqa
            v = {}
    return v if isinstance(v, dict) else {}


def _save(d: dict) -> None:
    db.kv_set(KEY, d)


def get(pid: str) -> dict | None:
    p = _all().get(pid)
    if p is not None:
        t = db.kv_get(f"plagin_tools:{pid}")         # asboblar ro'yxati alohida (katta; omborga yuborilmaydi)
        p = {**p, "tools": t.get("tools") if isinstance(t, dict) else p.get("tools"),
             "tools_at": t.get("at") if isinstance(t, dict) else p.get("tools_at")}
    return p


def _put(pid: str, p: dict) -> None:
    """Kalit va tokenlar — conn:plaginlar (shifrlangan omborga); asboblar ro'yxati — mahalliy kesh
    (ombor 256 KB dan katta qiymatni qabul qilmaydi; deploydan keyin asboblar birinchi ishlatilganda qayta olinadi)."""
    p = dict(p)
    tools = p.pop("tools", None)
    at = p.pop("tools_at", None)
    if tools is not None:
        db.kv_set(f"plagin_tools:{pid}", {"tools": tools, "at": at}, sync=False)
    p["has_tools"] = tools is not None or p.get("has_tools", False)
    d = _all()
    d[pid] = p
    _save(d)


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return s[:30] or "plagin"


def public(p: dict, pid: str) -> dict:
    return {"id": pid, "nom": p.get("nom"), "url": p.get("url"), "auth": p.get("auth"),
            "ulangan": bool((p.get("tools") is not None or p.get("has_tools")) and not p.get("xato")), "xato": p.get("xato"),
            "asboblar_soni": len(p.get("tools") or []), "asboblar": [t["name"] for t in (p.get("tools") or [])][:80],
            "yangilangan": p.get("tools_at")}


def listing() -> dict:
    d = _all()
    return {"ulangan": [public(get(k), k) for k in d],
            "katalog": [{**k, "bor": k["id"] in d} for k in KATALOG]}


def summary() -> str:
    """Agent uchun qisqa: qaysi plaginlar ulangan va ularda qanday asboblar bor."""
    rows = []
    for k in _all():
        p = get(k) or {}
        if p.get("tools"):
            rows.append(f"{k} ({p.get('nom')}): " + ", ".join(t["name"] for t in p["tools"][:25]))
        elif p.get("has_tools") and not p.get("xato"):
            rows.append(f"{k} ({p.get('nom')}): asboblarini ko'rish — plagin amal=asboblar")
    return "\n".join(rows)


# ------------------------------------------------------------------ MCP transport
def _headers(p: dict, sid: str | None = None) -> dict:
    h = {**UA, "Accept": "application/json, text/event-stream", "Content-Type": "application/json",
         "MCP-Protocol-Version": PROTO}
    tok = p.get("access_token") or p.get("token")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    if sid:
        h["Mcp-Session-Id"] = sid
    return h


def _parse(r: httpx.Response, want_id: int | None):
    ct = r.headers.get("content-type", "")
    if "text/event-stream" in ct:
        msgs = []
        for block in r.text.split("\n\n"):
            data = "\n".join(line[5:].lstrip() for line in block.splitlines() if line.startswith("data:"))
            if data:
                try:
                    msgs.append(json.loads(data))
                except Exception:  # noqa
                    pass
        for m in msgs:
            if isinstance(m, dict) and (want_id is None or m.get("id") == want_id) and ("result" in m or "error" in m):
                return m
        return msgs[-1] if msgs else {}
    if not r.content:
        return {}
    return r.json()


async def _refresh(p: dict) -> bool:
    if not (p.get("refresh_token") and p.get("token_endpoint") and p.get("client_id")):
        return False
    data = {"grant_type": "refresh_token", "refresh_token": p["refresh_token"], "client_id": p["client_id"],
            "resource": p["url"]}
    if p.get("client_secret"):
        data["client_secret"] = p["client_secret"]
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(p["token_endpoint"], data=data, headers={**UA, "Accept": "application/json"})
        if r.status_code >= 400:
            return False
        _store_tokens(p, r.json())
        return True
    except Exception as e:  # noqa
        log.info("refresh: %s", e)
        return False


def _store_tokens(p: dict, t: dict) -> None:
    p["access_token"] = t.get("access_token")
    if t.get("refresh_token"):
        p["refresh_token"] = t["refresh_token"]
    p["expires_at"] = time.time() + float(t.get("expires_in") or 3600) - 60


class _Session:
    """Bitta ish uchun MCP sessiyasi (Streamable HTTP; eski SSE transporti ham)."""

    def __init__(self, pid: str, p: dict):
        self.pid, self.p, self.sid, self.n = pid, p, None, 0
        self.c: httpx.AsyncClient | None = None
        self.sse = None
        self.sse_post = None
        self.sse_iter = None

    async def __aenter__(self):
        if self.p.get("expires_at") and time.time() > self.p["expires_at"]:
            if await _refresh(self.p):
                _put(self.pid, self.p)
        self.c = httpx.AsyncClient(timeout=httpx.Timeout(90, connect=15), follow_redirects=True)
        await self._init()
        return self

    async def __aexit__(self, *a):
        try:
            if self.sse is not None:
                await self.sse.aclose()
        except Exception:  # noqa
            pass
        await self.c.aclose()

    async def _init(self):
        try:
            r = await self.request("initialize", {"protocolVersion": PROTO, "capabilities": {},
                                                  "clientInfo": {"name": "HAMROH", "version": "1.0"}})
        except McpError as e:
            if "405" in str(e) or "404" in str(e) or self.p["url"].rstrip("/").endswith("/sse"):
                await self._open_sse()
                r = await self.request("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                                      "clientInfo": {"name": "HAMROH", "version": "1.0"}})
            else:
                raise
        self.info = r
        await self.notify("notifications/initialized")

    async def _open_sse(self):
        """Eski HTTP+SSE transporti: GET oqim ochiladi, birinchi 'endpoint' hodisasi POST manzilini beradi."""
        req = self.c.build_request("GET", self.p["url"], headers={**_headers(self.p), "Accept": "text/event-stream"})
        self.sse = await self.c.send(req, stream=True)
        if self.sse.status_code == 401:
            raise AuthNeeded(self.sse.headers.get("www-authenticate", ""))
        if self.sse.status_code >= 400:
            raise McpError(f"SSE {self.sse.status_code}")
        self.sse_iter = self._events()
        async for ev, data in self.sse_iter:
            if ev == "endpoint":
                u = urlparse(self.p["url"])
                self.sse_post = data if data.startswith("http") else f"{u.scheme}://{u.netloc}{data}"
                return
        raise McpError("SSE endpoint kelmadi")

    async def _events(self):
        ev, buf = "message", []
        async for line in self.sse.aiter_lines():
            if not line:
                if buf:
                    yield ev, "\n".join(buf)
                ev, buf = "message", []
            elif line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                buf.append(line[5:].lstrip())

    async def notify(self, method: str, params: dict | None = None):
        body = {"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})}
        try:
            await self.c.post(self.sse_post or self.p["url"], json=body, headers=_headers(self.p, self.sid))
        except Exception:  # noqa
            pass

    async def request(self, method: str, params: dict | None = None):
        self.n += 1
        body = {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}
        if self.sse_post:
            r = await self.c.post(self.sse_post, json=body, headers=_headers(self.p, self.sid))
            if r.status_code >= 400:
                raise McpError(f"{r.status_code}: {r.text[:200]}")
            async for ev, data in self.sse_iter:
                try:
                    m = json.loads(data)
                except Exception:  # noqa
                    continue
                if m.get("id") == self.n:
                    return self._result(m)
            raise McpError("Javob kelmadi")
        for attempt in (0, 1):
            r = await self.c.post(self.p["url"], json=body, headers=_headers(self.p, self.sid))
            if r.status_code == 401:
                if attempt == 0 and await _refresh(self.p):
                    _put(self.pid, self.p)
                    continue
                raise AuthNeeded(r.headers.get("www-authenticate", ""))
            break
        if r.status_code >= 400:
            raise McpError(f"{r.status_code}: {r.text[:300]}")
        if r.headers.get("mcp-session-id"):
            self.sid = r.headers["mcp-session-id"]
        return self._result(_parse(r, self.n))

    @staticmethod
    def _result(m: dict):
        if m.get("error"):
            e = m["error"]
            raise McpError(e.get("message") if isinstance(e, dict) else str(e))
        return m.get("result") or {}

    async def tools(self) -> list:
        out, cur = [], None
        for _ in range(10):
            r = await self.request("tools/list", {"cursor": cur} if cur else {})
            out += r.get("tools") or []
            cur = r.get("nextCursor")
            if not cur:
                break
        return out


def _compact_tool(t: dict) -> dict:
    ann = t.get("annotations") or {}
    return {"name": t.get("name"), "description": (t.get("description") or "")[:600],
            "inputSchema": t.get("inputSchema") or {"type": "object"},
            "readOnly": bool(ann.get("readOnlyHint")), "title": ann.get("title") or t.get("title")}


async def refresh_tools(pid: str) -> dict:
    p = get(pid)
    if not p:
        return {"ok": False, "error": "Plagin topilmadi"}
    try:
        async with _Session(pid, p) as s:
            tools = [_compact_tool(t) for t in await s.tools()]
        p.update({"tools": tools, "tools_at": time.strftime("%Y-%m-%d %H:%M"), "xato": None,
                  "server": (getattr(s, "info", {}) or {}).get("serverInfo")})
        _put(pid, p)
        return {"ok": True, **public(p, pid)}
    except AuthNeeded as e:
        p.update({"xato": "Kirish kerak", "www": e.www})
        _put(pid, p)
        return {"ok": False, "kirish_kerak": True, "error": "Bu plagin uchun hisobingizga kirish kerak"}
    except Exception as e:  # noqa
        p["xato"] = str(e)[:300]
        _put(pid, p)
        return {"ok": False, "error": f"Ulanib bo'lmadi: {str(e)[:300]}"}


async def add(url: str, nom: str = "", token: str = "", katalog_id: str = "") -> dict:
    k = BY_KAT.get(katalog_id) or {}
    url = (url or k.get("url") or "").strip()
    if not url.startswith("https://"):
        return {"ok": False, "error": "MCP manzili https:// bilan boshlanishi kerak"}
    pid = katalog_id or _slug(nom or urlparse(url).netloc.replace("mcp.", "").split(".")[0])
    old = get(pid) or {}
    p = {**old, "nom": nom or k.get("nom") or urlparse(url).netloc, "url": url,
         "auth": "token" if token else (k.get("auth") or old.get("auth") or "ochiq")}
    if token:
        p["token"] = token.strip()
        p.pop("access_token", None)
    _put(pid, p)
    r = await refresh_tools(pid)
    return {**r, "id": pid}


def remove(pid: str) -> dict:
    d = _all()
    d.pop(pid, None)
    _save(d)
    db.kv_set(f"plagin_tools:{pid}", None, sync=False)
    return {"ok": True}


# ------------------------------------------------------------------ OAuth (MCP avtorizatsiya)
def _pkce() -> tuple[str, str]:
    v = secrets.token_urlsafe(48)
    c = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip("=")
    return v, c


async def _json(c: httpx.AsyncClient, url: str) -> dict | None:
    try:
        r = await c.get(url, headers={**UA, "Accept": "application/json"})
        if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
            return r.json()
    except Exception:  # noqa
        pass
    return None


async def oauth_start(pid: str, callback: str) -> dict:
    p = get(pid)
    if not p:
        return {"ok": False, "error": "Plagin topilmadi"}
    u = urlparse(p["url"])
    origin = f"{u.scheme}://{u.netloc}"
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
        prm = None
        m = re.search(r'resource_metadata="([^"]+)"', p.get("www") or "")
        if m:
            prm = await _json(c, m.group(1))
        if not prm:
            path = u.path.rstrip("/")
            for cand in ([f"{origin}/.well-known/oauth-protected-resource{path}"] if path else []) + \
                        [f"{origin}/.well-known/oauth-protected-resource"]:
                prm = await _json(c, cand)
                if prm:
                    break
        issuer = ((prm or {}).get("authorization_servers") or [origin])[0].rstrip("/")
        iu = urlparse(issuer)
        ipath = iu.path.rstrip("/")
        meta = None
        for cand in [f"{iu.scheme}://{iu.netloc}/.well-known/oauth-authorization-server{ipath}",
                     f"{iu.scheme}://{iu.netloc}/.well-known/openid-configuration{ipath}",
                     f"{issuer}/.well-known/openid-configuration", f"{issuer}/.well-known/oauth-authorization-server"]:
            meta = await _json(c, cand)
            if meta and meta.get("authorization_endpoint"):
                break
        if not meta or not meta.get("authorization_endpoint"):
            return {"ok": False, "error": "Bu plagin kirish (OAuth) manzilini bermadi — token/API kalit bilan ulang."}
        client_id, client_secret = p.get("client_id"), p.get("client_secret")
        if not client_id or p.get("client_cb") != callback:
            if not meta.get("registration_endpoint"):
                return {"ok": False, "error": "Bu xizmat begona ilovalarni o'zi ro'yxatdan o'tkazmaydi — token/API kalit bilan ulang."}
            r = await c.post(meta["registration_endpoint"], json={
                "client_name": "HAMROH", "redirect_uris": [callback], "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"], "token_endpoint_auth_method": "none"}, headers=UA)
            if r.status_code >= 400:
                return {"ok": False, "error": f"Xizmat HAMROH'ni ro'yxatdan o'tkazmadi ({r.status_code}). Ba'zi xizmatlar "
                        "faqat tasdiqlangan ilovalarga ruxsat beradi — token bilan ulang."}
            reg = r.json()
            client_id, client_secret = reg.get("client_id"), reg.get("client_secret")
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(24)
    p.update({"client_id": client_id, "client_secret": client_secret, "client_cb": callback,
              "token_endpoint": meta.get("token_endpoint"), "auth": "oauth"})
    _put(pid, p)
    db.kv_set(f"plagin_oauth:{state}", json.dumps({"pid": pid, "verifier": verifier, "cb": callback,
                                                   "t": time.time()}), sync=False)
    q = {"response_type": "code", "client_id": client_id, "redirect_uri": callback, "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256", "resource": p["url"]}
    sc = (prm or {}).get("scopes_supported") or []
    if sc:
        q["scope"] = " ".join(sc)
    return {"ok": True, "auth_url": meta["authorization_endpoint"] + ("&" if "?" in meta["authorization_endpoint"] else "?")
            + urlencode(q)}


async def oauth_finish(state: str, code: str) -> dict:
    raw = db.kv_get(f"plagin_oauth:{state}")
    if not raw:
        return {"ok": False, "error": "Kirish muddati o'tgan — qaytadan «Ulash» ni bosing."}
    db.kv_del(f"plagin_oauth:{state}")
    st = json.loads(raw) if isinstance(raw, str) else raw
    if time.time() - st.get("t", 0) > 1800:
        return {"ok": False, "error": "Kirish muddati o'tgan — qaytadan «Ulash» ni bosing."}
    pid = st["pid"]
    p = get(pid)
    if not p:
        return {"ok": False, "error": "Plagin topilmadi"}
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": st["cb"], "client_id": p["client_id"],
            "code_verifier": st["verifier"], "resource": p["url"]}
    if p.get("client_secret"):
        data["client_secret"] = p["client_secret"]
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(p["token_endpoint"], data=data, headers={**UA, "Accept": "application/json"})
    if r.status_code >= 400:
        return {"ok": False, "error": f"Token olinmadi ({r.status_code}): {r.text[:200]}"}
    _store_tokens(p, r.json())
    p.pop("token", None)
    _put(pid, p)
    res = await refresh_tools(pid)
    return {**res, "id": pid, "nom": p.get("nom")}


# ------------------------------------------------------------------ agent uchun
def find_tool(pid: str, name: str) -> dict | None:
    p = get(pid) or {}
    return next((t for t in (p.get("tools") or []) if t["name"] == name), None)


def _content_to_py(r: dict) -> dict:
    out, files = [], []
    for c in r.get("content") or []:
        if c.get("type") == "text":
            out.append(c.get("text") or "")
        elif c.get("type") in ("image", "audio") and c.get("data"):
            try:
                from . import media
                rid = media.save(base64.b64decode(c["data"]), c.get("mimeType") or "image/png", "plagin", "plagin")
                files.append(rid)
                out.append(f"[{c['type']} saqlandi: id={rid}]")
            except Exception:  # noqa
                out.append(f"[{c['type']}]")
        elif c.get("type") == "resource_link":
            out.append(f"[havola: {c.get('uri')}]")
        elif c.get("type") == "resource":
            res = c.get("resource") or {}
            out.append(res.get("text") or f"[resurs: {res.get('uri')}]")
    text = "\n".join(out)
    res = {"ok": not r.get("isError"), "natija": text[:12000] + ("…" if len(text) > 12000 else "")}
    if r.get("structuredContent") is not None:
        res["tuzilgan"] = r["structuredContent"]
    if files:
        res["fayllar"] = files
    return res


async def call(pid: str, name: str, args: dict) -> dict:
    p = get(pid)
    if not p:
        return {"ok": False, "error": f"'{pid}' plagini ulanmagan", "ulangan": list(_all())}
    try:
        async with _Session(pid, p) as s:
            r = await s.request("tools/call", {"name": name, "arguments": args or {}})
        return _content_to_py(r)
    except AuthNeeded:
        return {"ok": False, "kirish_kerak": True,
                "error": f"{p.get('nom')} plaginiga qaytadan kirish kerak: Sozlamalar → Plaginlar → «Ulash»."}
    except Exception as e:  # noqa
        return {"ok": False, "error": str(e)[:400]}
