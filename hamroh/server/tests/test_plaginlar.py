"""Plaginlar (MCP mijoz): soxta MCP server bilan — ulash, asboblar, chaqirish, SSE javob, 401 -> kirish kerak, tasdiq."""
import asyncio
import json

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from aqlon import plaginlar as pl

mock = FastAPI()
STATE = {"auth": False}
TOOLS = [{"name": "qidir", "description": "Qidiradi", "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}},
          "annotations": {"readOnlyHint": True}},
         {"name": "yoz", "description": "Sahifa yozadi", "inputSchema": {"type": "object"}}]


@mock.post("/mcp")
async def mcp(req: Request):
    if STATE["auth"] and req.headers.get("authorization") != "Bearer sir":
        return Response(status_code=401, headers={"www-authenticate": 'Bearer resource_metadata="https://x/.well-known/oauth-protected-resource"'})
    m = await req.json()
    if "id" not in m:
        return Response(status_code=202)
    if m["method"] == "initialize":
        return JSONResponse({"jsonrpc": "2.0", "id": m["id"], "result": {"serverInfo": {"name": "mock"}}},
                            headers={"mcp-session-id": "s1"})
    assert req.headers.get("mcp-session-id") == "s1"
    if m["method"] == "tools/list":
        return JSONResponse({"jsonrpc": "2.0", "id": m["id"], "result": {"tools": TOOLS}})
    if m["method"] == "tools/call":
        body = {"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": "topildi: " + json.dumps(m["params"]["arguments"])}]}}
        return Response("event: message\ndata: " + json.dumps(body) + "\n\n", media_type="text/event-stream")
    return JSONResponse({"jsonrpc": "2.0", "id": m["id"], "error": {"message": "yo'q"}})


def _patch(monkeypatch):
    real = httpx.AsyncClient

    def fake(*a, **kw):
        kw["transport"] = httpx.ASGITransport(app=mock)
        return real(*a, **kw)
    monkeypatch.setattr(pl.httpx, "AsyncClient", fake)


def test_plagin_ulash_va_chaqirish(monkeypatch):
    _patch(monkeypatch)
    STATE["auth"] = False
    r = asyncio.run(pl.add("https://mock.test/mcp", "Mock"))
    assert r["ok"] and r["asboblar_soni"] == 2 and r["id"] == "mock"
    assert "qidir" in pl.summary()
    x = asyncio.run(pl.call("mock", "qidir", {"q": "salom"}))
    assert x["ok"] and "salom" in x["natija"]
    pl.remove("mock")
    assert pl.listing()["ulangan"] == []


def test_plagin_token_va_kirish(monkeypatch):
    _patch(monkeypatch)
    STATE["auth"] = True
    r = asyncio.run(pl.add("https://mock.test/mcp", "Maxfiy"))
    assert not r["ok"] and r.get("kirish_kerak")
    r = asyncio.run(pl.add("https://mock.test/mcp", "Maxfiy", token="sir"))
    assert r["ok"] and r["asboblar_soni"] == 2
    pl.remove(r["id"])
    STATE["auth"] = False


def test_plagin_asbobi_tasdiq(monkeypatch):
    from aqlon.agent.tools import _personal_tool
    _patch(monkeypatch)
    STATE["auth"] = False
    asyncio.run(pl.add("https://mock.test/mcp", "Mock"))
    r = asyncio.run(_personal_tool("plagin", {"amal": "chaqir", "plagin": "mock", "asbob": "yoz", "argumentlar": {"a": 1}}))
    assert r.get("tasdiq_kerak")
    r = asyncio.run(_personal_tool("plagin", {"amal": "chaqir", "plagin": "Mock", "asbob": "qidir", "argumentlar": {"q": "x"}}))
    assert r["ok"] and "topildi" in r["natija"]
    r = asyncio.run(_personal_tool("plagin", {"amal": "royxat"}))
    assert r["ulangan"][0]["asboblar_soni"] == 2
    pl.remove("mock")


@mock.get("/.well-known/oauth-protected-resource/mcp")
async def prm():
    return {"resource": "https://mock.test/mcp", "authorization_servers": ["https://mock.test"], "scopes_supported": ["read"]}


@mock.get("/.well-known/oauth-authorization-server")
async def asm():
    return {"issuer": "https://mock.test", "authorization_endpoint": "https://mock.test/authorize",
            "token_endpoint": "https://mock.test/token", "registration_endpoint": "https://mock.test/register"}


@mock.post("/register")
async def register(req: Request):
    b = await req.json()
    assert b["redirect_uris"] == ["https://hamroh.test/api/plaginlar/callback"]
    return {"client_id": "cid"}


@mock.post("/token")
async def token(req: Request):
    f = await req.form()
    assert f["client_id"] == "cid" and f["code"] == "kod" and len(f["code_verifier"]) > 40
    return {"access_token": "sir", "refresh_token": "r", "expires_in": 3600}


def test_plagin_oauth(monkeypatch):
    from urllib.parse import parse_qs, urlparse
    _patch(monkeypatch)
    STATE["auth"] = True
    r = asyncio.run(pl.add("https://mock.test/mcp", "Oauth"))
    assert r.get("kirish_kerak")
    o = asyncio.run(pl.oauth_start(r["id"], "https://hamroh.test/api/plaginlar/callback"))
    assert o["ok"], o
    q = parse_qs(urlparse(o["auth_url"]).query)
    assert q["client_id"] == ["cid"] and q["code_challenge_method"] == ["S256"] and q["scope"] == ["read"]
    f = asyncio.run(pl.oauth_finish(q["state"][0], "kod"))
    assert f["ok"] and f["asboblar_soni"] == 2
    assert asyncio.run(pl.oauth_finish(q["state"][0], "kod"))["ok"] is False      # state bir martalik
    pl.remove(r["id"])
    STATE["auth"] = False
