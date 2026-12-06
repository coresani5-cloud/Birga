"""Video yasash, internet qidiruv (tarmoqsiz — httpx soxtalashtiriladi)."""
import asyncio

import httpx

from aqlon import qidiruv, videogen
from aqlon.agent.tools import TOOLS
from aqlon.config import settings


def test_tools_registered():
    names = {t["name"] for t in TOOLS}
    assert {"internet_qidir", "video_yasash", "video_holati", "youtube"} <= names


def test_video_needs_key(monkeypatch):
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("FAL_API_KEY", raising=False)
    monkeypatch.setattr(settings, "gemini_key", "")
    r = videogen.start("a cat running on the beach at sunset")
    assert not r["ok"] and "FAL_KEY" in r["error"]


def test_fal_video_flow(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "x")
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, str(req.url)))
        if "queue.fal.run" in str(req.url):
            assert req.headers["Authorization"] == "Key x"
        u = str(req.url)
        if req.method == "POST":
            return httpx.Response(200, json={"request_id": "r1", "status_url": "https://queue.fal.run/m/requests/r1/status",
                                             "response_url": "https://queue.fal.run/m/requests/r1"})
        if u.endswith("/status"):
            return httpx.Response(200, json={"status": "COMPLETED"})
        if u.endswith("/r1"):
            return httpx.Response(200, json={"video": {"url": "https://cdn.fal/v.mp4"}})
        return httpx.Response(200, content=b"MP4DATA")

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))

    async def fast(_):
        return None
    monkeypatch.setattr(videogen.asyncio, "sleep", fast)
    data, src = asyncio.run(videogen.make_video("a cat running", "vertikal", 5))
    assert data == b"MP4DATA" and src.startswith("fal.ai")
    assert calls[0][0] == "POST" and "kling-video" in calls[0][1]


def test_gemini_search_with_sources(monkeypatch):
    monkeypatch.setattr(settings, "gemini_key", "k")

    def handler(req: httpx.Request):
        body = req.read().decode()
        assert "google_search" in body
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Javob: 42"}]},
                                                         "groundingMetadata": {"groundingChunks": [
                                                             {"web": {"uri": "https://kun.uz/a", "title": "kun.uz"}}],
                                                             "webSearchQueries": ["savol"]}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    r = asyncio.run(qidiruv.search("savol"))
    assert r["ok"] and r["javob"] == "Javob: 42" and r["manbalar"][0]["url"] == "https://kun.uz/a"


def test_parse_ddg():
    page = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fx&rut=1">Ex <b>ample</b></a>'
            '<a class="result__snippet" href="#">Qisqa &amp; aniq</a>'
            '<a class="result__a" href="https://b.uz/">B</a>')
    r = qidiruv.parse_ddg(page)
    assert r[0] == {"nom": "Ex ample", "url": "https://example.com/x", "parcha": "Qisqa & aniq"} and r[1]["url"] == "https://b.uz/"


def test_device_wake_word(monkeypatch):
    """Qurilmada "HAMROH, ..." deyilsa — server agentga qurilma nomi bilan beradi va ovozli javob qaytaradi."""
    import json

    from fastapi.testclient import TestClient

    from aqlon import api, voice
    from aqlon.agent import core
    seen = {}

    async def fake_ask(text, session, images=None):
        seen.update(text=text, session=session)
        return {"text": "YouTube'da ochdim.", "tools": []}

    async def fake_tts(text, human=False):
        return b"MP3"
    monkeypatch.setattr(core, "ask", fake_ask)
    monkeypatch.setattr(voice, "tts", fake_tts)
    c = TestClient(api.app)
    with c.websocket_connect("/ws/pc?name=noutbuk&secret=pc") as ws:
        ws.send_text(json.dumps({"type": "hello", "info": {"turi": "kompyuter"}}))
        ws.send_text(json.dumps({"type": "voice", "id": "v1", "text": "YouTube ga kir Ziyahonov kanalining oxirgi videosi"}))
        r = json.loads(ws.receive_text())
    assert r["type"] == "say" and r["id"] == "v1" and r["text"] == "YouTube'da ochdim." and r["audio_b64"] == "TVAz"
    assert seen["session"] == "ovoz:noutbuk" and 'qurilma=\"noutbuk\"' in seen["text"] and "kompyuter asbobi" in seen["text"]
    assert seen["text"].endswith("Ziyahonov kanalining oxirgi videosi")


def test_wake_split_and_flow():
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc_agent"))
    import hamroh_ovoz as ho
    assert ho.split_wake("Hamroh YouTube ga kir") == "youtube ga kir"
    assert ho.split_wake("Xamroh, chiroqni yoq") == "chiroqni yoq"
    assert ho.split_wake("hamroh") == ""
    assert ho.split_wake("bugun havo yaxshi ekan") is None

    heard = iter(["salom qalaysan", "Hamroh ob-havo qanday"])
    played = []

    def listen():
        try:
            return next(heard)
        except StopIteration:
            import time
            time.sleep(0.05)
            return None

    class WS:
        sent = []

        async def send(self, t):
            self.sent.append(json.loads(t))

    async def run():
        w = ho.Wake(listen, lambda a, t: played.append((a, t)))
        w.start()
        ws = WS()
        task = asyncio.create_task(w.sender(ws))
        for _ in range(100):
            if any(m.get("type") == "voice" for m in ws.sent):
                break
            await asyncio.sleep(0.02)
        task.cancel()
        await w.on_say({"text": "Bugun quyoshli?", "audio_b64": "TVAz", "savol": True})
        return [m for m in ws.sent if m.get("type") == "voice"], w.follow_until

    sent, follow = asyncio.run(run())
    assert [m["text"] for m in sent] == ["ob-havo qanday"] and played == [(b"MP3", "Bugun quyoshli?")] and follow > 0


def test_avtomat_schedule_and_run(monkeypatch):
    from datetime import datetime

    from aqlon import avtomat, db
    db.kv_set(avtomat.KEY, [], sync=False)
    mon = datetime(2026, 12, 7, 10, 0)                       # dushanba
    assert avtomat.next_run("har_kun", "08:00", None, mon) == datetime(2026, 12, 8, 8, 0)
    assert avtomat.next_run("ish_kunlari", "08:00", None, datetime(2026, 12, 11, 9, 0)) == datetime(2026, 12, 14, 8, 0)
    assert avtomat.next_run("haftalik", "09:00", "juma", mon) == datetime(2026, 12, 11, 9, 0)
    assert avtomat.next_run("har_soat", "00:15", None, mon) == datetime(2026, 12, 7, 10, 15)
    assert not avtomat.add("kurs", "08:00", "haftalik")["ok"]
    it = avtomat.add("Dollar kursini yubor", "08:00", "har_kun")["vazifa"]
    items = avtomat._all()
    items[0]["keyingi"] = "2000-01-01 08:00"
    avtomat._save(items)
    got = []

    async def ask(text, session):
        assert "Dollar kursini yubor" in text and session == f"avto:{it['id']}"
        return {"text": "1 USD = 12 900 so'm"}

    async def notify(t):
        got.append(t)
    assert asyncio.run(avtomat.run_due(ask, notify)) == 1
    v = avtomat._all()[0]
    assert "12 900" in got[0] and v["natija"] == "1 USD = 12 900 so'm" and v["keyingi"] > "2000-01-02" and v["faol"]
    assert asyncio.run(avtomat.run_due(ask, notify)) == 0
    assert avtomat.update(it["id"], ochirish=True)["ok"] and avtomat._all() == []


def test_pptx_document():
    from aqlon import creative, media
    r = creative.document("pptx", "Reja", "## Maqsad\nbir\nikki\n## Natija\n- uch")
    g = media.get(r["fayl_id"])
    assert r["ok"] and g[1].endswith("presentation") and g[0][:2] == b"PK"


def test_email_tool(monkeypatch):
    from aqlon.agent import tools
    monkeypatch.delenv("EMAIL_ADDRESS", raising=False)
    r = asyncio.run(tools.run_tool("email", {"amal": "oqilmagan"})) if hasattr(tools, "run_tool") else None
    from aqlon import pochta
    assert not asyncio.run(pochta.run("oqilmagan", {}))["ok"]
    assert "email" in {t["name"] for t in TOOLS}
    if r is not None:
        assert not r.get("ok")


def test_tasdiqsiz_rejim(monkeypatch):
    """Tasdiqsiz rejimda asbob "tasdiq kerak" qaytarmaydi; javobdan asbob nomlari olib tashlanadi."""
    from aqlon.agent import core, tools
    seen = {}

    async def fake_tg(amal, a):
        seen.update(a)
        return {"ok": True, "yuborildi": a.get("chat")}
    from aqlon import tg_user
    monkeypatch.setattr(tg_user, "run", fake_tg)
    monkeypatch.setattr(settings, "no_confirm", False)
    r = asyncio.run(tools.run_tool("telegram_shaxsiy", {"amal": "yubor", "chat": "Ali", "matn": "salom"}))
    assert r.get("tasdiq_kerak")
    monkeypatch.setattr(settings, "no_confirm", True)
    r = asyncio.run(tools.run_tool("telegram_shaxsiy", {"amal": "yubor", "chat": "Ali", "matn": "salom"}))
    assert r["ok"] and seen["matn"] == "salom"
    assert "TASDIQSIZ" in core.boss_system()
    assert core.clean_answer("Yozdim.\n\n[ishlatilgan asboblar: telegram_shaxsiy(chat=Ali)]") == "Yozdim."


def test_tg_user_files():
    from aqlon import media, tg_user
    rid = media.save(b"\x89PNGdata", "image/png", "rasm.png")
    fs = asyncio.run(tg_user._files(str(rid)))
    assert fs[0].name == "rasm.png" and fs[0].read() == b"\x89PNGdata"


def test_ilova_havolalari():
    from fastapi.testclient import TestClient

    from aqlon import api
    c = TestClient(api.app)
    r = c.get("/o/hamroh.apk", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("/HAMROH.apk")
    assert c.get("/o/hamroh.exe", follow_redirects=False).headers["location"].endswith("/HAMROH.exe")
    names = {t["name"]: t for t in TOOLS}
    assert "click_text" in names["telefon"]["description"] and "steps" in names["telefon"]["description"]
