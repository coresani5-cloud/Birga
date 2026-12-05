"""Ilovadan kiritiladigan AI va xizmat kalitlari."""
import os

from fastapi.testclient import TestClient

from aqlon import kalitlar
from aqlon.config import settings

H = {"Authorization": "Bearer test-token"}


def test_set_list_restore(monkeypatch):
    async def ok(kid, v):
        return None
    monkeypatch.setattr(kalitlar, "check", ok)
    old = settings.gemini_key
    c = TestClient(__import__("aqlon.api", fromlist=["app"]).app)
    r = c.post("/api/kalitlar", json={"id": "GEMINI_API_KEY", "qiymat": "AIzaTEST1234567wxyz"}, headers=H)
    assert r.status_code == 200 and settings.gemini_key == "AIzaTEST1234567wxyz"
    lst = c.get("/api/kalitlar", headers=H).json()["kalitlar"]
    g = next(x for x in lst if x["id"] == "GEMINI_API_KEY")
    assert g["bor"] and g["manba"] == "ilova" and g["korinish"] == "••••wxyz" and "AIzaTEST" not in str(lst)
    assert c.post("/api/kalitlar", json={"id": "NOMALUM", "qiymat": "x"}, headers=H).status_code == 400
    c.post("/api/kalitlar", json={"id": "FAL_KEY", "qiymat": "fal-abc"}, headers=H)
    assert os.environ["FAL_KEY"] == "fal-abc"
    c.post("/api/kalitlar", json={"id": "FAL_KEY", "qiymat": ""}, headers=H)
    assert "FAL_KEY" not in os.environ
    # server tozalandi -> ilova qayta yuboradi
    from aqlon import db
    db.kv_set(kalitlar.KV, {}, sync=False)
    r = c.post("/api/kalitlar/tiklash", json={"items": {"FAL_KEY": "fal-xyz", "BOSHQA": "x"}}, headers=H).json()
    assert r["tiklandi"] == ["FAL_KEY"] and os.environ["FAL_KEY"] == "fal-xyz"
    c.post("/api/kalitlar", json={"id": "FAL_KEY", "qiymat": ""}, headers=H)
    settings.gemini_key = old
    db.kv_set(kalitlar.KV, {}, sync=False)
    assert c.get("/api/kalitlar").status_code == 401


def test_tts_falls_back_when_elevenlabs_fails(monkeypatch):
    """ElevenLabs kaliti ishlamasa (401) — javob 500 bo'lmaydi, Edge ovozi ishlatiladi."""
    import asyncio

    from aqlon import voice

    async def bad(text):
        raise RuntimeError("401 Unauthorized")

    async def edge(text, human=False):
        return b"EDGE"
    monkeypatch.setattr(settings, "eleven_key", "x")
    monkeypatch.setattr(settings, "eleven_voice", "v")
    monkeypatch.setattr(settings, "edge_tts", True)
    monkeypatch.setattr(voice, "_eleven", bad)
    monkeypatch.setattr(voice, "_edge", edge)
    monkeypatch.setattr(voice, "_edge_available", lambda: True)
    assert asyncio.run(voice.tts("Salom")) == b"EDGE"
