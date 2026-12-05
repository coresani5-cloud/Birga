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
