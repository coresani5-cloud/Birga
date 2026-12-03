from aqlon import voice


def test_ovoz_uchun_matn_tozalanadi():
    t = voice.clean_for_speech("## Savdo\n- **Bugun:** 12 mln 😀 | ok\n```kod```")
    assert t == "Savdo. Bugun: 12 mln ok."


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
