"""Boshliqning o'z ovozi (OpenVoice HF xizmati) — tarmoq soxta (httpx.MockTransport)."""
import asyncio

import httpx

from aqlon import ovozim, voice

H = {"Authorization": "Bearer test-token"}


def _mock(monkeypatch, handler):
    real = httpx.AsyncClient

    def make(*a, **k):
        k.pop("timeout", None)
        return real(transport=httpx.MockTransport(handler), timeout=5)
    monkeypatch.setattr(ovozim.httpx, "AsyncClient", make)


def test_namuna_tau_va_ogirish(monkeypatch):
    ovozim.remove()
    ovozim._fail_until = 0.0
    seen = []

    def handler(req):
        seen.append(req.url.path)
        if req.url.path == "/se":
            return httpx.Response(200, json={"se": "QUJD", "soniya": 42.0})
        if req.url.path == "/convert":
            assert b'name="se"' in req.content and b"QUJD" in req.content
            return httpx.Response(200, content=b"MENING-OVOZIM", headers={"x-soniya": "3.1"})
        return httpx.Response(404)
    _mock(monkeypatch, handler)

    assert not ovozim.active()
    r = asyncio.run(ovozim.learn(b"RIFF....", "men.wav"))
    assert r["ok"] and r["bor"] and r["yoqiq"] and r["soniya"] == 42.0 and r["tau"] == 0.3
    assert ovozim.set_opts(tau=0.5)["tau"] == 0.5

    async def raw(text, human=False):
        return b"ASL", "edge:uz-UZ-SardorNeural"
    monkeypatch.setattr(voice, "_tts_raw", raw)
    assert asyncio.run(voice.tts("Salom")) == b"MENING-OVOZIM"
    assert asyncio.run(voice.tts("Salom", own=False)) == b"ASL"

    ovozim.set_opts(yoqiq=False)                       # o'chirilgan — asl ovoz
    assert asyncio.run(voice.tts("Salom")) == b"ASL"
    ovozim.set_opts(yoqiq=True)
    assert seen.count("/se") == 1 and seen.count("/convert") == 1
    ovozim.remove()
    assert not ovozim.public()["bor"]


def test_xizmat_ishlamasa_asl_ovoz(monkeypatch):
    ovozim.remove()
    ovozim._fail_until = 0.0
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if req.url.path == "/se":
            return httpx.Response(200, json={"se": "QUJD", "soniya": 20})
        return httpx.Response(503, text="sleeping")
    _mock(monkeypatch, handler)
    asyncio.run(ovozim.learn(b"x"))

    async def raw(text, human=False):
        return b"ASL", "edge:x"
    monkeypatch.setattr(voice, "_tts_raw", raw)
    assert asyncio.run(voice.tts("Salom")) == b"ASL"
    assert asyncio.run(voice.tts("Yana")) == b"ASL"       # 2 daqiqa xizmat chaqirilmaydi — javob kechikmaydi
    assert calls.count("/convert") == 1
    ovozim.remove()
    ovozim._fail_until = 0.0


def test_api_ovozim(monkeypatch):
    from fastapi.testclient import TestClient
    from aqlon.api import app
    ovozim.remove()
    ovozim._fail_until = 0.0

    def handler(req):
        if req.url.path == "/se":
            return httpx.Response(200, json={"se": "QUJD", "soniya": 33})
        return httpx.Response(200, content=b"OV")
    _mock(monkeypatch, handler)

    async def raw(text, human=False):
        return b"ASL", "edge:x"
    monkeypatch.setattr(voice, "_tts_raw", raw)
    c = TestClient(app)
    assert c.get("/api/ovozim", headers=H).json()["bor"] is False
    assert c.patch("/api/ovozim", json={"tau": 0.2}, headers=H).status_code == 400
    r = c.post("/api/ovozim", files={"file": ("men.wav", b"RIFF", "audio/wav")}, headers=H)
    assert r.status_code == 200 and r.json()["bor"]
    assert c.patch("/api/ovozim", json={"tau": 0.2}, headers=H).json()["tau"] == 0.2
    s = c.post("/api/ovozim/sinov", json={"tau": 0.5}, headers=H).json()
    assert s["audio_b64"] == "T1Y="
    assert c.delete("/api/ovozim", headers=H).json()["bor"] is False
