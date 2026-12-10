"""Ijodiy asboblar: rasm, grafik, ovoz, hujjat yasash va yetkazish (tarmoqsiz)."""
import asyncio
import base64
import io
import zipfile

import httpx
import pytest

from aqlon import creative, media, voice
from aqlon.agent import tools
from aqlon.bots import messenger
from aqlon.config import settings

def _img(fmt: str, w: int = 256, h: int = 256) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), (30, 90, 200)).save(b, fmt)
    return b.getvalue()


PNG = _img("PNG")
JPG = _img("JPEG")


@pytest.fixture
def net(monkeypatch):
    calls = []

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        if "generativelanguage" in str(req.url):
            if "2.5-flash-image" in str(req.url):
                return httpx.Response(429, json={"error": {"message": "quota"}})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [
                {"text": "ok"}, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}}]}}]})
        if "pollinations" in str(req.url):
            return httpx.Response(200, content=JPG, headers={"content-type": "image/jpeg"})
        if "hamroh-rasm" in str(req.url):
            if req.headers.get("authorization") != "Bearer t":
                return httpx.Response(401)
            return httpx.Response(200, content=_img("PNG", 512, 512), headers={"content-type": "image/png"})
        if "quickchart" in str(req.url):
            return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
        return httpx.Response(404)

    real = httpx.AsyncClient
    monkeypatch.setattr(creative.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return calls


def run(c):
    return asyncio.run(c)


def test_image_gemini_then_fallback(net, monkeypatch):
    monkeypatch.setattr(settings, "gemini_key", "k")
    r = run(creative.image("A modern bathroom faucet poster, blue tones"))
    assert r["ok"] and r["manba"] == "Gemini" and media.get(r["fayl_id"])[1] == "image/jpeg"
    monkeypatch.setattr(settings, "gemini_key", "")
    r = run(creative.image("faucet", "vertikal"))
    assert r["ok"] and r["manba"] == "Pollinations" and "height=1600" in net[-1]
    assert not run(creative.image(""))["ok"]


def test_chart(net):
    r = run(creative.chart("bar", "Haftalik savdo", ["Du", "Se"], [{"nomi": "So'm", "qiymatlar": [12, "15"]}]))
    assert r["ok"] and media.get(r["fayl_id"])[0][:4] == b"\x89PNG"
    assert not run(creative.chart("bar", "x", [], []))["ok"]


def test_audio(monkeypatch):
    async def fake_tts(text, human=False):
        return b"ID3" + b"a" * 100
    monkeypatch.setattr(voice, "tts", fake_tts)
    r = run(creative.audio("Ertaga soat 9 da yig'ilish", "eslatma"))
    data, mime, name = media.get(r["fayl_id"])
    assert mime == "audio/mpeg" and name == "eslatma.mp3"


@pytest.mark.parametrize("turi", ["pdf", "docx", "xlsx", "csv", "txt"])
def test_documents_open(turi):
    r = creative.document(turi, "Oylik hisobot — dekabr", "Savdo o'sdi.\nQarzlar kamaydi.",
                          [["Mahsulot", "Soni", "Summa"], ["Smesitel", "12", "1 250 000"], ["Rakovina", 3, 900000.5]])
    data, mime, name = media.get(r["fayl_id"])
    assert name.endswith("." + turi)
    if turi == "pdf":
        assert data.startswith(b"%PDF") and b"Oylik hisobot - dekabr" in data and data.rstrip().endswith(b"%%EOF")
    elif turi in ("docx", "xlsx"):
        text = media.doc_text(data, mime)
        assert "Smesitel" in text and ("Savdo" in text if turi == "docx" else True)
        assert zipfile.ZipFile(io.BytesIO(data)).testzip() is None
    else:
        assert "Smesitel" in data.decode("utf-8") or turi == "txt"


def test_tools_deliver_to_telegram_chat(net, monkeypatch):
    sent = []

    async def fake_send(chat, data, mime, name, caption="", korinish=""):
        sent.append((chat, mime, name, caption))
        return {"ok": True}
    monkeypatch.setattr(messenger, "send_file", fake_send)
    names = {t["name"] for t in tools.TOOLS}
    assert {"rasm_yasash", "grafik_yasash", "ovoz_yasash", "hujjat_yasash"} <= names
    tok = tools.SESSION.set("tg:555")
    try:
        r = run(tools.run_tool("hujjat_yasash", {"turi": "xlsx", "sarlavha": "Qoldiq", "jadval": [["a", "b"], [1, 2]],
                                                 "izoh": "Mana"}))
    finally:
        tools.SESSION.reset(tok)
    assert r["ok"] and "Telegram" in r["yuborildi"] and sent[-1][0] == 555 and sent[-1][3] == "Mana"
    r = run(tools.run_tool("grafik_yasash", {"belgilar": ["a"], "qatorlar": [{"qiymatlar": [1]}]}))
    assert r["ok"] and "ilovada" in r["yuborildi"] and len(sent) == 1               # ilovadan — Telegramga yubormaydi
    monkeypatch.setattr(settings, "tg_token", "1:x")
    r = run(tools.run_tool("grafik_yasash", {"belgilar": ["a"], "qatorlar": [{"qiymatlar": [1]}], "yuborish": "kanal"}))
    assert r["ok"] and isinstance(r["yuborildi"], dict) and len(sent) == 1         # kanal — tasdiqsiz yuborilmaydi


def test_auto_send_setting(net, monkeypatch):
    from fastapi.testclient import TestClient
    from aqlon import api as apimod, db, ulanish
    sent = []

    async def fake_send(chat, data, mime, name, caption="", korinish=""):
        sent.append(chat)
        return {"ok": True}
    monkeypatch.setattr(messenger, "send_file", fake_send)
    monkeypatch.setattr(settings, "tg_token", "1:x")
    monkeypatch.setattr(settings, "tg_group_id", "-100777")
    apimod._fails.clear()
    c, h = TestClient(apimod.app), {"Authorization": "Bearer test-token"}
    pilot0 = settings.pilot_mode
    try:
        assert c.post("/api/sozlama", json={"avto_fayl": True, "pilot": False}, headers=h).json() == \
            {"ok": True, "pilot": False, "avto_fayl": True, "tasdiqsiz": False}
        r = run(tools.run_tool("grafik_yasash", {"belgilar": ["a"], "qatorlar": [{"qiymatlar": [1]}], "yuborish": "guruh"}))
        assert r["yuborildi"]["ok"] and sent == ["-100777"]                       # tasdiqsiz guruhga ketdi
        assert c.get("/api/ulanish", headers=h).json()["sozlama"]["avto_fayl"] is True
        c.post("/api/sozlama", json={"avto_fayl": False}, headers=h)
        r = run(tools.run_tool("grafik_yasash", {"belgilar": ["a"], "qatorlar": [{"qiymatlar": [1]}], "yuborish": "guruh"}))
        assert r["yuborildi"].get("tasdiq_kerak") and len(sent) == 1
    finally:
        db.kv_del("conn:sozlama")
        ulanish.apply()
        settings.pilot_mode = pilot0


def test_image_formats_styles_variants(net, monkeypatch):
    monkeypatch.setattr(settings, "gemini_key", "")
    r = run(creative.image("Chrome faucet on marble", "post", "mahsulot", 3))
    assert r["ok"] and len(r["fayl_idlar"]) == 3 and r["olcham"] == "1080x1350"
    poll = [u for u in net if "pollinations" in u][-3:]
    assert all("enhance=true" in u and "seed=" in u and "studio" in u for u in poll)
    assert len({u.split("seed=")[1].split("&")[0] for u in poll}) == 3          # har variant boshqa seed
    r = run(creative.image("x faucet", "yoq_format", "", 9))
    assert r["shakl"] == "kvadrat" and len(r.get("fayl_idlar") or [1]) == 4      # ko'pi bilan 4
    assert not run(creative.image("faucet", manba_rasm="999999"))["ok"]


def test_image_edit_with_reference(net, monkeypatch):
    monkeypatch.setattr(settings, "gemini_key", "k")
    src = media.save(PNG, "image/png", "src.png")
    r = run(creative.image("Replace background with blue studio", "kvadrat", manba_rasm=str(src)))
    assert r["ok"] and r["manba"] == "Gemini" and "izoh" not in r


def test_variants_delivered_to_telegram(net, monkeypatch):
    sent = []

    async def fake_send(chat, data, mime, name, caption="", korinish=""):
        sent.append((chat, name, caption))
        return {"ok": True}
    monkeypatch.setattr(messenger, "send_file", fake_send)
    monkeypatch.setattr(settings, "gemini_key", "")
    tok = tools.SESSION.set("tg:777")
    try:
        r = run(tools.run_tool("rasm_yasash", {"tavsif": "neon sale poster", "uslub": "neon", "soni": 2, "izoh": "Variantlar"}))
    finally:
        tools.SESSION.reset(tok)
    assert r["ok"] and len(sent) == 2 and sent[0][2] == "Variantlar" and sent[1][2] == ""


def test_gemini_stt_and_ogg(monkeypatch):
    seen = []

    def handler(req):
        seen.append(str(req.url))
        if "gemini-flash-lite-latest" in str(req.url):
            return httpx.Response(404)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Bugun kim kelmadi?"}]}}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(voice.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "eleven_key", "")
    monkeypatch.setattr(settings, "muxlisa_key", "")
    monkeypatch.setattr(settings, "gemini_key", "k")
    monkeypatch.setattr(settings, "gemini_model", "gemini-yaxshi")
    from aqlon import gmodel
    gmodel._good.clear(), gmodel._bad.clear()
    assert run(voice.stt(b"OggS" + b"0" * 100, "voice.ogg")) == "Bugun kim kelmadi?"
    assert "flash-lite" in seen[0] and "gemini-yaxshi" in seen[1]                   # 404 model -> keyingisi
    seen.clear()
    assert run(voice.stt(b"OggS" + b"0" * 100, "voice.ogg")) == "Bugun kim kelmadi?"
    assert len(seen) == 1 and "gemini-yaxshi" in seen[0]                            # ishlagani eslab qolindi
    assert voice.to_ogg(b"not an mp3") is None                                  # buzuq kirish — yiqilmaydi


def test_image_cloudflare_first_and_cropped(net, monkeypatch):
    monkeypatch.setattr(settings, "gemini_key", "k")
    monkeypatch.setattr(settings, "rasm_url", "https://hamroh-rasm.example.workers.dev")
    monkeypatch.setattr(settings, "rasm_token", "t")
    r = run(creative.image("logo, handshake", "post", "minimalist", 2))
    assert r["ok"] and r["manba"] == "Flux (Cloudflare)" and r["tayyor"] == 2 and "izoh_soni" not in r
    from PIL import Image
    im = Image.open(io.BytesIO(media.get(r["fayl_id"])[0]))
    assert abs(im.width / im.height - 1080 / 1350) < 0.02           # 4:5 ga kesildi
    assert not any("generativelanguage" in u for u in net)


def test_image_broken_bytes_rejected_honestly(monkeypatch):
    """Provayder 'image/jpeg' deb buzilgan bayt qaytarsa — saqlanmaydi, agentga 'chizilmadi' deyiladi."""
    def handler(req):
        if "pollinations" in str(req.url):
            return httpx.Response(200, content=b"\xff\xd8\xff" + b"1" * 3000, headers={"content-type": "image/jpeg"})
        return httpx.Response(402)
    real = httpx.AsyncClient
    monkeypatch.setattr(creative.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "gemini_key", "")
    monkeypatch.setattr(settings, "rasm_url", "")
    r = run(creative.image("logo", soni=4))
    assert not r["ok"] and "CHIZILMADI" in r["error"] and "rasm emas" in r["error"]


def test_image_partial_count_reported(monkeypatch):
    n = {"i": 0}

    def handler(req):
        if "pollinations" in str(req.url):
            n["i"] += 1
            if n["i"] == 1:
                return httpx.Response(200, content=JPG, headers={"content-type": "image/jpeg"})
        return httpx.Response(402)
    real = httpx.AsyncClient
    monkeypatch.setattr(creative.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "gemini_key", "")
    monkeypatch.setattr(settings, "rasm_url", "")
    r = run(creative.image("logo", soni=4))
    assert r["ok"] and r["tayyor"] == 1 and r["soralgan"] == 4 and "faqat 1" in r["izoh_soni"]
