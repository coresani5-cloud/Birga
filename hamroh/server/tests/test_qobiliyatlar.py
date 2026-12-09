"""HAMROH yangi qobiliyatlari: Smart Memory, Research, Multi-Agent, AutoPilot, Workflow, Emergency, File Intelligence,
Voice Clone, Self-Check va Dasturchi skrinshotlari."""
import asyncio
import io
import json

from aqlon import db, media
from aqlon.agent import core
from aqlon.agent.tools import TOOLS, run_tool

NEW = {"xotira_qidir", "chuqur_tadqiqot", "jamoa", "autopilot", "ish_jarayoni", "favqulodda", "fayl_tahlil", "ovoz_klon"}


def test_tools_registered():
    assert NEW <= {t["name"] for t in TOOLS}


# ------------------------------------------------------------------ Smart Memory
def test_zaxira_snapshot_restore_search():
    from aqlon import zaxira
    zaxira._ready, zaxira._last = False, {}
    assert zaxira.snapshot() == []                   # restore() dan oldin bo'sh baza omborga yozilmaydi
    db.ex("INSERT INTO knowledge(category, text, created_at) VALUES ('umumiy','Onamning tug''ilgan kuni 12-mart', ?)",
          (db.now(),))
    zaxira.restore()
    assert "knowledge" in zaxira.snapshot(force=True)
    saved = db.kv_get(zaxira.PREFIX + "knowledge")
    assert any("12-mart" in r["text"] for r in saved)
    db.ex("DELETE FROM knowledge")                   # deploy: baza tozalandi
    assert "knowledge:" in ",".join(zaxira.restore())
    assert db.q1("SELECT COUNT(*) n FROM knowledge")["n"] == len(saved)
    r = asyncio.run(run_tool("xotira_qidir", {"soz": "tug'ilgan kuni onamning"}))
    assert r["ok"] and r["xotira"]


def test_learn_facts():
    from aqlon import zaxira
    for m in ("Men har kuni ertalab 6 da yuguraman", "Qizimning ismi Madina, 5 yoshda"):
        db.ex("INSERT INTO chat_history(session, role, content) VALUES ('boss','user',?)", (m,))

    async def fake(prompt, purpose, max_tokens=0, system=None):
        assert "Madina" in prompt
        return '["Egasi har kuni ertalab 6 da yuguradi", "Egasining qizi Madina, 5 yoshda"]'
    r = asyncio.run(zaxira.learn_facts(fake))
    assert r["yangi"] == 2
    assert asyncio.run(zaxira.learn_facts(fake))["yangi"] == 0          # takrorlanmaydi


# ------------------------------------------------------------------ Smart Research
def test_research(monkeypatch):
    from aqlon import qidiruv, tadqiqot

    async def fake_search(q, qisqa=None):
        return {"ok": True, "natijalar": [{"nom": f"Manba {q}", "url": f"https://ex.uz/{len(q)}", "parcha": "parcha"}]}

    async def fake_fetch(c, url):
        return "Bozor hajmi 2025 yilda 12 mln dollar bo'ldi."

    async def fake_complete(prompt, purpose, max_tokens=0, system=None):
        if purpose == "tadqiqot_reja":
            return '["uzbekistan coffee market size", "kofe do\'konlari raqobat"]'
        assert "12 mln" in prompt
        return "# Qisqa xulosa\nBozor 12 mln $ [1]"
    monkeypatch.setattr(qidiruv, "search", fake_search)
    monkeypatch.setattr(tadqiqot, "_fetch", fake_fetch)
    monkeypatch.setattr(core, "complete", fake_complete)
    r = asyncio.run(run_tool("chuqur_tadqiqot", {"mavzu": "Toshkentda kofe bozori"}))
    assert r["ok"] and r["manbalar_soni"] == 2 and "12 mln" in r["hisobot"] and r["fayl_id"]
    assert media.get(r["fayl_id"])[2].endswith(".docx")
    assert "Narx" not in tadqiqot.page_text("<script>var Narx=1</script><p>" + "Matn juda uzun qator bu yerda turibdi. " * 2 + "</p>")


# ------------------------------------------------------------------ Multi-Agent
def test_jamoa(monkeypatch):
    from aqlon import jamoa
    calls = []

    async def fake(prompt, purpose, max_tokens=0, system=None):
        calls.append(purpose)
        return "YAKUNIY REJA" if purpose == "jamoa_koordinator" else f"{purpose} fikri"
    monkeypatch.setattr(core, "complete", fake)
    assert jamoa.pick("Instagram uchun kontent va sayt") [:2] == ["dasturchi", "smm"]
    assert jamoa.pick("x", ["Marketolog", "smm"]) == ["marketolog", "smm"]
    r = asyncio.run(run_tool("jamoa", {"vazifa": "Kofe do'koni ochish rejasi", "agentlar": ["menejer", "kreativ"]}))
    assert r["ok"] and r["yakuniy"] == "YAKUNIY REJA" and r["jamoa"] == ["Menejer", "Kreativ direktor"]
    assert calls[-1] == "jamoa_koordinator"


# ------------------------------------------------------------------ AutoPilot + Workflow
def test_workflow_and_autopilot(monkeypatch):
    from aqlon import avtomat, jarayon
    seen = []

    async def fake_ask(prompt, session="", max_steps=0, purpose=None):
        seen.append(prompt)
        return {"text": f"natija {len(seen)}", "fayllar": []}

    async def no_notify(text):
        pass
    monkeypatch.setattr(jarayon, "_notify", no_notify)
    db.kv_set(jarayon.WF_KEY, [], sync=False)
    r = jarayon.wf_create("Ertalab", ["ob-havoni ayt", "ishlarni ayt", "hammasini Telegramga yubor"], vaqt="07:30")
    assert r["ok"] and r["jarayon"]["avtomat_id"]
    assert not jarayon.wf_create("ertalab", ["x"])["ok"]                  # nom takrorlanmaydi
    av = next(i for i in avtomat._all() if i["id"] == r["jarayon"]["avtomat_id"])
    assert av["jarayon"] == r["jarayon"]["id"]
    out = asyncio.run(jarayon.wf_run("Ertalab", ask=fake_ask, notify=False))
    assert out["ok"] and len(out["natijalar"]) == 3 and "natija 1" in seen[1]   # keyingi qadam oldingi natijani oladi
    assert jarayon.wf_list()["jarayonlar"][0]["ishladi"] == 1
    assert jarayon.wf_delete("Ertalab")["ok"]
    assert not any(i["id"] == av["id"] for i in avtomat._all())

    async def go():
        r = await jarayon.autopilot_start("Raqobatchilarni o'rganib hisobot yubor", ["qidir", "hisobot yoz"], ask=fake_ask)
        assert r["ok"] and r["reja"] == ["qidir", "hisobot yoz"]
        await jarayon._tasks[r["id"]]
        return r["id"]
    aid = asyncio.run(go())
    st = jarayon.autopilot_status(aid)
    assert st["holat"] == "tugadi" and all(q["holat"] == "bajarildi" for q in st["qadamlar"])
    assert not jarayon.autopilot_stop(aid)["ok"]


# ------------------------------------------------------------------ Emergency
def test_emergency():
    from aqlon import favqulodda
    db.kv_set(favqulodda.KEY, [], sync=False)
    assert not asyncio.run(run_tool("favqulodda", {"amal": "kontakt_qosh", "ism": "Akam"}))["ok"]
    assert asyncio.run(run_tool("favqulodda", {"amal": "kontakt_qosh", "ism": "Akam", "raqam": "+998901234567"}))["ok"]
    r = asyncio.run(run_tool("favqulodda", {"amal": "yubor", "xabar": "Mashina buzildi", "kontaktlarga": True}))
    assert r.get("tasdiq_kerak") and r["korinish"]["kimlarga"] == ["Akam"]            # kontaktlarga — faqat tasdiq bilan

    async def go():
        r = await favqulodda.alert("Test ogohlantirish", takror=1)
        await asyncio.sleep(0)
        return r
    r = asyncio.run(go())
    assert r["ok"] and r["telefon"] == "telefon ulanmagan" and "Telegram" in r["telegram"]


# ------------------------------------------------------------------ File Intelligence
def test_file_text_extraction():
    from pptx import Presentation

    from aqlon import creative
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = "Daromad 2025"
    s.placeholders[1].text = "Sof foyda 340 mln so'm"
    b = io.BytesIO()
    prs.save(b)
    pptx_mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    assert "340 mln" in media.full_text(b.getvalue(), pptx_mime) and "Slayd 1" in media.doc_text(b.getvalue(), pptx_mime)
    pdf = creative.pdf("Shartnoma", "Jarima kechikkan har kun uchun 0,5 foiz.\n" * 30)
    assert "Jarima" in media.pdf_text(pdf)
    rid = media.save(pdf, "application/pdf", "shartnoma.pdf")
    blk = media.content_block(rid)
    assert blk["type"] == "text" and "Jarima" in blk["text"]                 # matnli PDF har qanday AI ga matn bo'lib boradi


def test_file_analyze(monkeypatch):
    from aqlon import fayl_tahlil
    calls = []

    async def fake(prompt, purpose, max_tokens=0, system=None):
        calls.append(purpose)
        return "Muddat: 30 kun" if purpose == "fayl_tahlil" else "- muddat 30 kun"
    monkeypatch.setattr(core, "complete", fake)
    small = media.save("Shartnoma muddati 30 kun. To'lov oldindan.".encode(), "text/plain", "s.txt")
    r = asyncio.run(run_tool("fayl_tahlil", {"fayl": str(small), "savol": "muddat qancha?"}))
    assert r["ok"] and r["bolaklar"] == 1 and calls == ["fayl_tahlil"]
    big = media.save(("Bu qator hujjatning bir qismi, muddat haqida gap bor.\n" * 2500).encode(), "text/plain", "katta.txt")
    calls.clear()
    r = asyncio.run(run_tool("fayl_tahlil", {"fayl": str(big)}))
    assert r["ok"] and r["bolaklar"] >= 4 and calls.count("fayl_tahlil_bolak") == r["bolaklar"] and calls[-1] == "fayl_tahlil"
    img = media.save(b"\x89PNG" + b"0" * 100, "image/png", "r.png")
    assert not asyncio.run(run_tool("fayl_tahlil", {"fayl": str(img)}))["ok"]
    assert len(fayl_tahlil.chunks("a\n" * 50000, 30000)) == 4


# ------------------------------------------------------------------ Voice Clone
def test_voice_clone_needs_consent_and_key():
    from aqlon.config import settings
    r = asyncio.run(run_tool("ovoz_klon", {"amal": "klonla", "fayl": "1"}))
    assert not r["ok"] and r.get("rozilik_kerak")
    old, settings.eleven_key = settings.eleven_key, ""
    try:
        r = asyncio.run(run_tool("ovoz_klon", {"amal": "klonla", "fayl": "1", "rozilik": True}))
        assert not r["ok"] and "kalit" in r["error"]
    finally:
        settings.eleven_key = old
    assert asyncio.run(run_tool("ovoz_klon", {"amal": "holat"}))["klon"] is False


# ------------------------------------------------------------------ Self-Check
def test_self_check(monkeypatch):
    assert not core._needs_check("Salom!", "boss")
    long_ans = "Bu oy jami xarajat 1 250 000 so'm, eng ko'p oziq-ovqat 600 000 so'm. " * 5
    assert core._needs_check(long_ans, "boss") and not core._needs_check(long_ans, "avto:1")

    async def ok(prompt, purpose, max_tokens=0, system=None):
        return "OK"

    async def fix(prompt, purpose, max_tokens=0, system=None):
        assert "1 200 000" in prompt
        return long_ans.replace("1 250 000", "1 200 000")
    monkeypatch.setattr(core, "complete", ok)
    ev = [json.dumps({"jami": "1 200 000"})]
    assert asyncio.run(core.self_check("xarajat?", ev, long_ans)) == (long_ans, True)
    monkeypatch.setattr(core, "complete", fix)
    ans, checked = asyncio.run(core.self_check("xarajat?", ev, long_ans))
    assert checked and "1 200 000" in ans and "1 250 000" not in ans


# ------------------------------------------------------------------ Dasturchi skrinshotlari
def test_build_progress_screenshots(monkeypatch):
    from aqlon import saytlar, skrinshot
    from aqlon.bots import messenger
    from aqlon.config import settings
    sent, photos = [], []

    async def fake_llm(prompt):
        return "```html\n<!DOCTYPE html><html><head><title>T</title></head><body><h1>Salom</h1>" + "<p>x</p>" * 40 + \
               "<script>document.querySelector('h1').onclick=function(){alert(1)}</script></body></html>\n```"

    async def fake_capture(url, mobile=False, wait_ms=0):
        assert url.startswith("https://hamroh.test/d/")
        return b"\x89PNG" + (b"m" if mobile else b"d") * 9000

    async def fake_notify(text):
        sent.append(text)
        return 1

    async def fake_photo(chat, img, caption="", name=""):
        photos.append(caption)
        return True

    async def fake_check(slug):
        return {"holat": "ishlaydi", "muammolar": []}
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://hamroh.test")
    monkeypatch.setattr(saytlar, "_llm", fake_llm)
    monkeypatch.setattr(saytlar, "check", fake_check)
    monkeypatch.setattr(skrinshot, "capture", fake_capture)
    monkeypatch.setattr(messenger, "notify_boss", fake_notify)
    monkeypatch.setattr(messenger, "send_photo", fake_photo)
    monkeypatch.setattr(settings, "tg_boss_ids", [111])
    r = asyncio.run(saytlar.build("Salomlashuv sahifasi", "Salom"))
    assert r["ok"] and len(r["fayl_idlar"]) == 2
    assert any("Kod yozilmoqda" in t for t in sent) and any("Demo tayyor" in t for t in sent)
    assert photos == ["📸 Demo ko'rinishi (kompyuterda)", "📸 Demo ko'rinishi (telefonda)"]
    from aqlon import lenta
    feed = [i["tur"] for i in lenta.since("boss", 0)["items"]]
    assert "xabar" in feed and feed.count("fayl") >= 2
    assert media.get(r["fayl_idlar"][1])[1] == "image/png"
    r2 = asyncio.run(saytlar.build("Yana bir sahifa", "Ikki", skrinshot=False))
    assert "fayl_idlar" not in r2


# ------------------------------------------------------------------ jarayon lentasi, GitHub, Gemini, uyg'otuvchi so'z
def test_lenta_feed():
    from aqlon import lenta
    from aqlon.agent.tools import SESSION
    SESSION.set("t-lenta")
    base = lenta.since("t-lenta", -1)["seq"]
    lenta.emit("qadam", lenta.label("github", {"amal": "umumiy"}), session="t-lenta")
    lenta.tool_done("dastur_yasash", {"ok": True, "demo_havola": "https://x.test/d/a-b/", "nom": "Demo"}, 1500)
    items = lenta.since("t-lenta", base)["items"]
    assert [i["tur"] for i in items] == ["qadam", "tayyor", "havola"]
    assert items[2]["url"] == "https://x.test/d/a-b/" and "1.5s" in items[1]["matn"]
    assert lenta.since("t-lenta", items[-1]["seq"])["items"] == []


def test_github_tool(monkeypatch):
    import httpx
    from aqlon import github
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    calls = []

    def handler(req):
        calls.append((req.method, req.url.path))
        assert req.headers["authorization"] == "Bearer ghp_test"
        p = req.url.path
        if p == "/user":
            return httpx.Response(200, json={"login": "sardor", "name": "Sardor", "public_repos": 3, "followers": 1,
                                             "html_url": "https://github.com/sardor"})
        if p == "/user/repos":
            return httpx.Response(200, json=[{"full_name": "sardor/hamroh", "description": "AI", "language": "Python",
                                              "private": True, "stargazers_count": 2, "pushed_at": "2026-12-01T00:00:00Z",
                                              "html_url": "https://github.com/sardor/hamroh"}])
        if p == "/repos/sardor/hamroh/contents/README.md" and req.method == "GET":
            return httpx.Response(404)
        if p == "/repos/sardor/hamroh/contents/README.md" and req.method == "PUT":
            return httpx.Response(201, json={"commit": {"sha": "abcdef123"}, "content": {"html_url": "https://g/x"}})
        return httpx.Response(404)
    real = httpx.AsyncClient
    monkeypatch.setattr(github.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    github._login.clear()
    r = asyncio.run(run_tool("github", {"amal": "repolar"}))
    assert r["ok"] and r["repolar"][0]["nom"] == "sardor/hamroh"
    w = asyncio.run(run_tool("github", {"amal": "yoz", "repo": "hamroh", "yol": "README.md", "matn": "# Salom"}))
    assert w.get("tasdiq_kerak") and not any(m == "PUT" for m, _ in calls)        # yozish — faqat tasdiq bilan
    w = asyncio.run(run_tool("github", {"amal": "yoz", "repo": "hamroh", "yol": "README.md", "matn": "# Salom",
                                        "tasdiqlandi": True}))
    assert w["ok"] and w["commit"] == "abcdef1" and w["repo"] == "sardor/hamroh"
    monkeypatch.delenv("GITHUB_TOKEN")
    e = asyncio.run(run_tool("github", {"amal": "profil"}))
    assert not e["ok"] and "Sozlamalar" in e["error"]


def test_gemini_media(monkeypatch):
    import base64
    import httpx
    from aqlon import gemini_media, gmodel
    from aqlon.config import settings
    monkeypatch.setattr(settings, "gemini_key", "k")
    gmodel._good.clear(), gmodel._bad.clear()
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        if "tts" in str(req.url):
            pcm = b"\x00\x01" * 24000
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"inlineData": {
                "mimeType": "audio/L16;codec=pcm;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "0:00 — hook"}]}}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(gemini_media.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    r = asyncio.run(run_tool("gemini_media", {"amal": "video_tahlil", "manba": "https://youtu.be/dQw4w9WgXcQ"}))
    assert r["ok"] and "0:00" in r["tahlil"]
    assert seen[0]["contents"][0]["parts"][0]["file_data"]["file_uri"].endswith("v=dQw4w9WgXcQ")
    a = asyncio.run(run_tool("gemini_media", {"amal": "ovoz_oqi", "matn": "A: Salom\nB: Va alaykum", "ikkinchi_ovoz": "erkak"}))
    assert a["ok"] and media.get(a["fayl_id"])[0][:4] == b"RIFF" and a["soniya"] == 1.0
    assert "multiSpeakerVoiceConfig" in seen[1]["generationConfig"]["speechConfig"]
    assert not asyncio.run(run_tool("gemini_media", {"amal": "video_tahlil", "manba": "salom"}))["ok"]


def test_wake_word_variants():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc_agent"))
    from hamroh_ovoz import split_wake
    assert split_wake("Hamrohim ob-havo qanday") == "ob-havo qanday"
    assert split_wake("xamrof chiroqni yoq") == "chiroqni yoq"
    assert split_wake("ham roh musiqa qo'y") == "musiqa qo'y"
    assert split_wake("Хамрох привет") == "привет"
    assert split_wake("hamma narsa joyida") is None and split_wake("xamir tayyor") is None
