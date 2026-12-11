"""Boshliqning o'z ovozi — Hugging Face Gradio xizmatlari soxta (httpx.MockTransport), audio haqiqiy (ffmpeg)."""
import asyncio
import json
import subprocess

import httpx
import pytest

from aqlon import ovozim, voice

H = {"Authorization": "Bearer test-token"}
REAL = httpx.AsyncClient


def _tone(sec: int, fmt: str = "wav") -> bytes:
    import imageio_ffmpeg
    args = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i",
            f"sine=frequency=180:duration={sec}", "-ac", "1"]
    args += ["-c:a", "libmp3lame", "-f", "mp3"] if fmt == "mp3" else ["-f", "wav"]
    return subprocess.run(args + ["pipe:1"], capture_output=True, check=True).stdout


INFO = {
    "Plachta/Seed-VC": {"named_endpoints": {
        "/predict": {"parameters": [{"label": "Source Audio / 源音频", "component": "Audio"},
                                    {"label": "Reference Audio / 参考音频", "component": "Audio"}] +
                                   [{"label": f"x{i}", "component": "Slider", "parameter_default": i} for i in range(9)]},
        "/predict_1": {"parameters": [{"label": "Source Audio / 源音频", "component": "Audio"},
                                      {"label": "Reference Audio / 参考音频", "component": "Audio"},
                                      {"label": "Diffusion Steps", "component": "Slider", "parameter_default": 10}]}}},
    "Chuatury/OpenVoice": {"named_endpoints": {
        "/predict": {"parameters": [{"label": "Reference Audio", "component": "Audio"},
                                    {"label": "Transform Audio", "component": "Audio"}]}}},
}


def _gradio(monkeypatch, broken=()):
    monkeypatch.setenv("AQLON_OVOZ_SPACES", ",".join(INFO))
    calls, wav = [], _tone(2)
    hosts = {ovozim._base(s).split("//")[1]: s for s in INFO}

    def handler(req):
        sp = hosts[req.url.host]
        path = req.url.path
        calls.append((sp, path))
        if sp in broken:
            return httpx.Response(503, text="sleeping")
        if path == "/gradio_api/info":
            return httpx.Response(200, json=INFO[sp])
        if path == "/gradio_api/upload":
            name = b"boshliq" if b"boshliq.wav" in req.content else b"javob"
            return httpx.Response(200, json=["/tmp/gradio/" + name.decode() + ".wav"])
        if path.startswith("/gradio_api/call/") and req.method == "POST":
            data = json.loads(req.content)["data"]
            calls.append((sp, "data", [d["path"] if isinstance(d, dict) else d for d in data]))
            return httpx.Response(200, json={"event_id": "e1"})
        if path.startswith("/gradio_api/call/"):
            out = [{"path": "/tmp/s.mp3", "url": None, "is_stream": True},
                   {"path": "/tmp/out.wav", "url": f"https://{req.url.host}/gradio_api/file=/tmp/out.wav"}]
            body = "event: generating\ndata: null\n\nevent: complete\ndata: " + json.dumps(out) + "\n\n"
            return httpx.Response(200, text=body)
        if path.startswith("/gradio_api/file="):
            return httpx.Response(200, content=wav)
        return httpx.Response(404)

    def make(*a, **k):
        k.pop("timeout", None)
        return REAL(transport=httpx.MockTransport(handler), timeout=5, follow_redirects=True)
    monkeypatch.setattr(ovozim.httpx, "AsyncClient", make)
    return calls


@pytest.fixture(autouse=True)
def clean():
    ovozim.remove()
    ovozim._fail.clear()
    ovozim._api.clear()
    yield
    ovozim.remove()
    ovozim._fail.clear()
    ovozim._api.clear()


def test_namuna_qisqa_va_saqlanadi():
    r = asyncio.run(ovozim.learn(_tone(3)))
    assert not r["ok"] and "qisqa" in r["error"]
    r = asyncio.run(ovozim.learn(_tone(40)))
    assert r["ok"] and r["bor"] and r["yoqiq"] and r["soniya"] == pytest.approx(40, abs=1)
    assert len(ovozim.get()["ref"]) < 60_000          # vault qiymati ≤64 KB


def test_seedvc_bilan_ogirish(monkeypatch):
    calls = _gradio(monkeypatch)
    asyncio.run(ovozim.learn(_tone(30)))

    async def raw(text, human=False):
        return _tone(3, "mp3"), "edge:uz-UZ-SardorNeural"
    monkeypatch.setattr(voice, "_tts_raw", raw)
    out = asyncio.run(voice.tts("Salom"))
    assert out[:3] == b"ID3" or out[:2] == b"\xff\xfb" or out[:2] == b"\xff\xf3"   # MP3 qaytdi
    data = [c for c in calls if c[1] == "data"][0]
    assert data[0] == "Plachta/Seed-VC"
    assert data[2] == ["/tmp/gradio/javob.wav", "/tmp/gradio/boshliq.wav", 10]   # kam parametrli (v1) usul tanlandi
    assert ovozim.last["xizmat"] == "Plachta/Seed-VC" and not ovozim.last["xato"]

    ovozim.set_opts(yoqiq=False)                                                   # o'chirilgan — asl ovoz
    n = len(calls)
    asyncio.run(voice.tts("Salom"))
    assert len(calls) == n


def test_band_bolsa_zaxira_va_asl_ovoz(monkeypatch):
    calls = _gradio(monkeypatch, broken={"Plachta/Seed-VC"})
    asyncio.run(ovozim.learn(_tone(30)))
    src = _tone(3, "mp3")

    async def raw(text, human=False):
        return src, "edge:x"
    monkeypatch.setattr(voice, "_tts_raw", raw)
    asyncio.run(voice.tts("Salom"))
    data = [c for c in calls if c[1] == "data"][0]
    assert data[0] == "Chuatury/OpenVoice"
    assert data[2] == ["/tmp/gradio/boshliq.wav", "/tmp/gradio/javob.wav"]        # yorliq bo'yicha: Reference birinchi

    calls.clear()
    _gradio(monkeypatch, broken=set(INFO))
    ovozim._fail.clear()
    assert asyncio.run(voice.tts("Salom")) == src                                  # hammasi band — asl ovoz
    t = list(ovozim._fail)
    assert asyncio.run(voice.tts("Yana")) == src and list(ovozim._fail) == t      # band xizmatlar biroz chaqirilmaydi


def test_api_ovozim(monkeypatch):
    from fastapi.testclient import TestClient
    from aqlon.api import app
    _gradio(monkeypatch)

    async def raw(text, human=False):
        return _tone(3, "mp3"), "edge:x"
    monkeypatch.setattr(voice, "_tts_raw", raw)
    c = TestClient(app)
    assert c.get("/api/ovozim", headers=H).json()["bor"] is False
    assert c.patch("/api/ovozim", json={"yoqiq": True}, headers=H).status_code == 400
    assert c.post("/api/ovozim", files={"file": ("q.wav", _tone(2), "audio/wav")}, headers=H).status_code == 400
    r = c.post("/api/ovozim", files={"file": ("men.wav", _tone(25), "audio/wav")}, headers=H)
    assert r.status_code == 200 and r.json()["bor"]
    s = c.post("/api/ovozim/sinov", json={}, headers=H).json()
    assert s["audio_b64"] and s["xizmat"] == "Plachta/Seed-VC"
    assert c.patch("/api/ovozim", json={"yoqiq": False}, headers=H).json()["yoqiq"] is False
    assert c.delete("/api/ovozim", headers=H).json()["bor"] is False
