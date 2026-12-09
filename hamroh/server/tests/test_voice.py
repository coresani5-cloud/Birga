from aqlon import voice


def test_ovoz_uchun_matn_tozalanadi():
    t = voice.clean_for_speech("## Savdo\n- **Bugun:** 12 mln 😀 | ok\n```kod```")
    assert t == "Savdo. Bugun: o'n ikki million ok."


def test_tts_endpoint_ovozsiz_ham_ishlaydi(monkeypatch):
    from fastapi.testclient import TestClient
    from aqlon import api
    from aqlon.config import settings

    async def fake(text):
        return b"ID3"
    monkeypatch.setattr(voice, "tts", fake)
    api._fails.clear()
    r = TestClient(api.app).post("/api/tts", json={"text": "Salom"},
                                 headers={"Authorization": f"Bearer {settings.boss_token}"})
    assert r.status_code == 200 and r.json()["audio_b64"] == "SUQz"


def test_ozbekcha_talaffuz():
    from aqlon.speech_uz import normalize as n, num, ordinal
    assert num(0) == "nol" and num(100) == "yuz" and num(1000) == "ming" and num(2026) == "ikki ming yigirma olti"
    assert num(12450000) == "o'n ikki million to'rt yuz ellik ming"
    assert ordinal(4) == "to'rtinchi" and ordinal(2) == "ikkinchi" and ordinal(50) == "elliginchi" and ordinal(20) == "yigirmanchi"
    assert n("12,4 mln so'm") == "o'n ikki butun o'ndan to'rt million so'm"
    assert n("0 ta qoldiq") == "nol ta qoldiq"
    assert n("15%") == "o'n besh foiz" and n("-3,5%") == "minus uch butun o'ndan besh foiz"
    assert n("2026-12-04") == "ikki ming yigirma oltinchi yil to'rtinchi dekabr"
    assert n("soat 09:30") == "soat to'qqiz o'ttiz" and n("09:05") == "to'qqiz nol besh"
    assert n("10–20 soniya") == "o'ndan yigirmagacha soniya"
    assert n("$120") == "yuz yigirma dollar" and n("12 850,45 so'm") == "o'n ikki ming sakkiz yuz ellik butun yuzdan qirq besh so'm"
    assert n("Nuraliyev 74 daq") == "Nuraliyev yetmish to'rt daqiqa"
    assert n("1,250,000 UZS") == "bir million ikki yuz ellik ming so'm"
    assert "to'qson, yuz yigirma uch" in n("+998 90 123 45 67")


def test_chat_javobida_ovoz_matni(monkeypatch):
    from fastapi.testclient import TestClient
    from aqlon import api
    from aqlon.agent import core
    from aqlon.config import settings

    async def fake(*a, **k):
        return {"text": "Bugun 8 kishi keldi, tushum 12,4 mln so'm.", "tools": []}
    monkeypatch.setattr(core, "ask", fake)
    api._fails.clear()
    r = TestClient(api.app).post("/api/chat", json={"text": "salom"}, headers={"Authorization": f"Bearer {settings.boss_token}"})
    assert r.json()["speech"].endswith("sakkiz kishi keldi, tushum o'n ikki butun o'ndan to'rt million so'm.")


def test_jonli_nutq(monkeypatch):
    import asyncio
    from aqlon import speech_uz
    from aqlon.config import settings
    t = speech_uz.humanize("Bugun to'qqiz kishi keldi. To'rt tasi kechikdi. Ertaga kuzatib boraman. Yana nima qilay?")
    assert t == speech_uz.humanize("Bugun to'qqiz kishi keldi. To'rt tasi kechikdi. Ertaga kuzatib boraman. Yana nima qilay?")
    assert "kechikdi" in t and speech_uz.humanize("Salom!") == "Salom!"
    assert ";" not in speech_uz.humanize("Natija: yaxshi; ertaga davom etamiz va yana ko'ramiz.")
    calls = []

    async def fake(text, rate, pitch):
        calls.append((text, rate, pitch))
        return b"MP3"
    monkeypatch.setattr(voice, "_edge_one", fake)
    monkeypatch.setattr(settings, "eleven_key", "")
    monkeypatch.setattr(settings, "edge_tts", True)
    long = " ".join(["Bu juda uzun gap bo'lib, ovoz uchun bo'laklarga ajratiladi va tabiiy o'qiladi."] * 8) + " Savolingiz bormi?"
    a = asyncio.run(voice.tts(long, human=True))
    assert len(calls) > 1 and a == b"MP3" * len(calls)
    assert calls[-1][2].endswith("Hz") and calls[-1][1].endswith("%")
    calls.clear()
    asyncio.run(voice.tts(long))          # oddiy rejim (eslatmalar) — bitta so'rov, o'ylanish so'zlarisiz
    assert len(calls) == 1 and not calls[0][0].startswith(("Hmm", "Xo'sh", "Aa"))


def test_aralash_til_inglizcha_ovoz(monkeypatch):
    import asyncio
    from aqlon import voice, speech_uz
    calls = []

    async def fake(text, v, rate, pitch):
        calls.append((v, text))
        return b"x"
    monkeypatch.setattr(voice, "_edge_raw", fake)
    monkeypatch.setattr(voice.settings, "edge_voice", "uz-UZ-SardorNeural")
    asyncio.run(voice._edge_one("GitHub dagi loyihani deploy qildim.", "+0%", "+0Hz"))
    en = [t for v, t in calls if v == voice.EN_VOICE]
    uz = [t for v, t in calls if v.startswith("uz-")]
    assert any("GitHub" in t for t in en) and any("deploy" in t for t in en)
    assert any("loyihani" in t for t in uz)
    calls.clear()
    asyncio.run(voice._edge_one("Salom, bugun havo yaxshi.", "+0%", "+0Hz"))
    assert len(calls) == 1 and calls[0][0].startswith("uz-")
    assert not speech_uz.is_english("telegram") and speech_uz.is_english("deploy")
