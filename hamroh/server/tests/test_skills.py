"""HAMROH skillari va yangiliklarni o'rganish."""
import asyncio

from aqlon import db, skills, yangiliklar
from aqlon.agent import core
from aqlon.agent.tools import TOOLS, run_tool


def test_skills_index_and_search():
    idx = skills.index()
    assert len(idx) >= 200
    for need in ("copywriting", "reels-script", "hook-writer", "image-prompt", "flux-3-prompt-doctor", "director",
                 "shortfilm-prompt", "frontend-design", "ai-rassom", "ssenariy-ustasi", "yangiliklar"):
        assert need in idx, need
    top = lambda q: skills.search(q, 3)[0][1]  # noqa: E731
    assert top("Instagram uchun reels ssenariy yozib ber") == "ssenariy-ustasi"
    assert top("rasm chizib ber mushuk") == "ai-rassom"
    assert top("YouTube muqova") == "thumbnail-design"
    assert top("kursim uchun sotuvchi matn yoz") == "copywriting"
    assert skills.search("salom qalaysan") == [] and skills.context_for("bugun ob-havo qanday") == ""
    ctx = skills.context_for("TikTok uchun hook o'ylab top, kofe do'konim haqida")
    assert "[SKILL" in ctx and len(ctx) < 8500


def test_skill_tool():
    assert {"skill", "yangiliklar"} <= {t["name"] for t in TOOLS}
    r = asyncio.run(run_tool("skill", {"amal": "oqi", "nom": "hook-writer"}))
    assert r["ok"] and len(r["matn"]) > 500
    r = asyncio.run(run_tool("skill", {"amal": "qidir", "soz": "logotip"}))
    assert r["topildi"][0]["nom"] == "ideogram"
    assert asyncio.run(run_tool("skill", {"amal": "royxat"}))["jami"] >= 200
    assert not asyncio.run(run_tool("skill", {"amal": "oqi", "nom": "hook-writer", "fayl": "../../../../config.py"}))["ok"]


def test_news_learn_and_digest(monkeypatch):
    from aqlon import qidiruv
    db.kv_set(yangiliklar.KEY, [], sync=False)

    async def fake(q, qisqa=None):
        return {"ok": True, "javob": "GPT-6 chiqdi. Instagram yangi algoritm.", "manbalar": [{"url": "https://x.uz"}]}
    monkeypatch.setattr(qidiruv, "search", fake)
    r = asyncio.run(yangiliklar.learn())
    assert r["ok"] and len(r["yangilandi"]) == 4
    assert "GPT-6" in yangiliklar.digest() and "SO'NGGI YANGILIKLAR" in core.boss_system()
    assert "MUTAXASSIS SKILLARI" in core.boss_system()
    assert asyncio.run(run_tool("yangiliklar", {"amal": "oqi", "mavzu": "ai"}))["yangiliklar"][0]["mavzu"] == "AI olami"


def test_news_rss_fallback(monkeypatch):
    import httpx

    from aqlon import qidiruv
    rss = ("<rss><channel><item><title>OpenAI releases GPT-6</title><link>https://n.com/a</link>"
           "<pubDate>Sat, 06 Dec 2026 05:00:00 GMT</pubDate><source url='x'>The Verge</source></item></channel></rss>")

    def handler(req: httpx.Request):
        if "duckduckgo" in str(req.url):
            return httpx.Response(403, text="blocked")
        if "news.google.com" in str(req.url):
            return httpx.Response(200, text=rss)
        return httpx.Response(403, text="no")
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings_mod().settings, "gemini_key", "")
    r = asyncio.run(qidiruv.search("uzun savol " * 30, "AI news"))
    assert r["ok"] and r["natijalar"][0] == {"nom": "OpenAI releases GPT-6", "url": "https://n.com/a",
                                             "parcha": "The Verge · Sat, 06 Dec 2026"}


def settings_mod():
    from aqlon import config
    return config
