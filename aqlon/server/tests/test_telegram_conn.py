"""Telegram botni ilovadan ulash: token aniqlash, boshliq havolasi, guruh, fayl yuborish."""
import asyncio
import json

import httpx
import pytest

from aqlon import connections, db, media, tg_conn
from aqlon.agent import tools
from aqlon.bots import messenger, worker_bot
from aqlon.config import settings

TOKEN = "123456789:AAH" + "x" * 32


@pytest.fixture
def tgmock(monkeypatch):
    seen = []

    def handler(req):
        method = req.url.path.rsplit("/", 1)[-1]
        seen.append((method, json.loads(req.content or b"{}")))
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"id": 42, "username": "mudir_test_bot", "first_name": "MUDIR"}})
        if method == "getChat":
            return httpx.Response(200, json={"ok": True, "result": {"id": -1001234567890, "title": "SaniCore kanal"}})
        return httpx.Response(404, json={"ok": False})
    real = httpx.AsyncClient
    monkeypatch.setattr(tg_conn.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler)))

    async def norestart():
        return None
    monkeypatch.setattr(worker_bot, "restart", norestart)
    for k in ("tg_token", "tg_boss_ids", "tg_group_id", "tg_channel_id"):
        monkeypatch.setattr(settings, k, [] if k == "tg_boss_ids" else "")
    tg_conn._ENV.clear()
    yield seen
    db.ex("DELETE FROM kv WHERE key='conn:telegram'")
    tg_conn._ENV.clear()


def test_token_ulash_va_boshliq_havolasi(tgmock):
    r = asyncio.run(connections.add(TOKEN))
    assert r["ok"] and r["ulanish"]["bot"] == "mudir_test_bot" and TOKEN not in json.dumps(r)
    link = r["ulanish"]["boshliq_havola"]
    assert link.startswith("https://t.me/mudir_test_bot?start=")
    assert settings.tg_token == TOKEN
    code = link.split("start=")[1]
    assert not tg_conn.bind_boss("notogri", 777)             # begona kod — boshliq bo'lmaydi
    assert tg_conn.bind_boss(code, 777) and settings.tg_boss_ids == [777]
    r = asyncio.run(tg_conn.set_config(channel="@sanicore"))
    assert r["ok"] and settings.tg_channel_id == "-1001234567890"
    tg_conn.bind_group(-100555, "Ishchilar")
    assert settings.tg_group_id == "-100555"
    assert all(TOKEN not in json.dumps(x) for x in connections.listing())
    asyncio.run(connections.remove("telegram"))
    assert settings.tg_token == "" and settings.tg_boss_ids == []


def test_guruh_taklif_havolasi(tgmock):
    asyncio.run(connections.add(TOKEN))
    r = asyncio.run(tg_conn.set_config(group="https://t.me/+B6RNVU23oHVhZmZi"))
    u = r["ulanish"]
    assert r["ok"] and u["guruh_havola"] == "https://t.me/+B6RNVU23oHVhZmZi" and not u["guruh"]
    assert asyncio.run(tg_conn.maybe_bind(-100777, "Kanal emas", "private")) is None
    assert asyncio.run(tg_conn.maybe_bind(-100777, "SaniCore ishchilar", "supergroup")) == "group"
    assert settings.tg_group_id == "-100777" and tg_conn.public(tg_conn.get())["guruh_nomi"] == "SaniCore ishchilar"
    assert asyncio.run(tg_conn.maybe_bind(-100888, "Boshqa guruh", "group")) is None     # ulangani almashmaydi
    # guruh havolasi kanal maydoniga yozilsa ham — bot guruhga qo'shilganda guruh sifatida ulanadi
    asyncio.run(tg_conn.set_config(group=""))
    asyncio.run(tg_conn.set_config(channel="t.me/+AbCdEfGhIjKl"))
    assert asyncio.run(tg_conn.maybe_bind(-100999, "Ishchilar", "group")) == "group" and settings.tg_group_id == "-100999"
    r = asyncio.run(tg_conn.set_config(channel="https://t.me/sanicore_uz"))           # ochiq havola -> @nom
    assert r["ok"] and settings.tg_channel_id == "-1001234567890"
    assert not asyncio.run(tg_conn.set_config(group="salom dunyo"))["ok"]


def test_fayl_yuborish_asbobi(tgmock, monkeypatch):
    asyncio.run(connections.add(TOKEN))
    tg_conn.bind_boss(tg_conn.get()["code"], 777)
    vid = media.save(b"\x00" * 3000, "video/mp4", "reklama.mp4")
    aud = media.save(b"\x00" * 2000, "audio/mpeg", "xabar.mp3")
    sent = []

    async def fake(chat, data, mime, name, caption=""):
        sent.append((chat, mime, name, caption))
        return {"ok": True, "message_id": 1}
    monkeypatch.setattr(messenger, "send_file", fake)
    r = asyncio.run(tools.run_tool("telegram_fayl_yubor", {"fayl": f"{vid},{aud}", "kimga": "boshliq", "izoh": "Mana"}))
    assert r["ok"] and sent == [(777, "video/mp4", "reklama.mp4", "Mana"), (777, "audio/mpeg", "xabar.mp3", "")]
    r = asyncio.run(tools.run_tool("telegram_fayl_yubor", {"fayl": str(vid), "kimga": "kanal"}))
    assert not r.get("ok") and ("tasdiq_kerak" in r or "error" in r)       # kanalga — tasdiqsiz yuborilmaydi
    assert "video «reklama.mp4»" in media.describe(vid)


def _gmsg(chat_id, text=None, **kw):
    from datetime import datetime
    from aiogram.types import Chat, Message, User
    return Message(message_id=1, date=datetime.now(), chat=Chat(id=chat_id, type="supergroup", title="Ishchilar"),
                   from_user=User(id=555, is_bot=False, first_name="Ali"), text=text, **kw)


def test_guruh_xabarlari_yoziladi_va_kochadi(tgmock):
    from aiogram.types import PhotoSize
    asyncio.run(connections.add(TOKEN))
    db.ex("DELETE FROM group_messages")
    # guruh ham, havola ham yo'q — birinchi guruh o'zi ulanadi va xabar yoziladi
    asyncio.run(worker_bot.group_watch(_gmsg(-100500, "Bugun yuk keladimi?")))
    assert settings.tg_group_id == "-100500"
    asyncio.run(worker_bot.group_watch(_gmsg(-100500, caption="Mana tovar",
                                             photo=[PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)])))
    asyncio.run(worker_bot.group_watch(_gmsg(-100500, "/ulash")))                       # buyruq yozilmaydi
    asyncio.run(worker_bot.group_watch(_gmsg(-100600, "Boshqa guruh")))                 # ulanmagan guruh
    rows = db.q("SELECT chat_id, author, text FROM group_messages ORDER BY id")
    assert [r["text"] for r in rows] == ["Bugun yuk keladimi?", "[rasm] Mana tovar"] and rows[0]["author"] == "Ali"
    # guruh supergroup'ga aylandi — ID va saqlangan xabarlar ko'chadi
    asyncio.run(worker_bot.group_watch(_gmsg(-100500, migrate_to_chat_id=-100777)))
    assert settings.tg_group_id == "-100777"
    assert {r["chat_id"] for r in db.q("SELECT chat_id FROM group_messages")} == {-100777}
    db.ex("DELETE FROM group_messages")


def test_guruhni_oqiy_olmasa_maslahat(tgmock):
    asyncio.run(connections.add(TOKEN))
    tg_conn.bind_group(-100500, "Ishchilar")
    acc = asyncio.run(tg_conn.group_access(tg_conn.get()))
    assert not acc["guruh_oqiydi"] and "ADMIN" in acc["maslahat"]


def test_ulash_guruh_admini_ham(tgmock, monkeypatch):
    from types import SimpleNamespace as NS
    asyncio.run(connections.add(TOKEN))
    answers = []

    def make(status):
        async def gcm(chat, uid):
            return NS(status=status)

        async def answer(t):
            answers.append(t)
        return NS(chat=NS(id=-100321, type="supergroup", title="Ishchilar"), from_user=NS(id=999),
                  bot=NS(get_chat_member=gcm), answer=answer)
    asyncio.run(worker_bot.bind_group(make("member")))
    assert "egasi/admini" in answers[-1] and settings.tg_group_id != "-100321"
    asyncio.run(worker_bot.bind_group(make("creator")))
    assert settings.tg_group_id == "-100321" and "ulandi" in answers[-1] and "boshliq havolasi" in answers[-1]


def test_forum_mavzu_nomi_yoziladi(tgmock):
    from aiogram.types import ForumTopicCreated
    asyncio.run(connections.add(TOKEN))
    db.ex("DELETE FROM group_messages"); db.kv_del("tg_mavzular")
    tg_conn.bind_group(-100500, "Ishchilar")
    root = _gmsg(-100500, forum_topic_created=ForumTopicCreated(name="Ombor", icon_color=1), message_thread_id=7)
    asyncio.run(worker_bot.group_watch(_gmsg(-100500, "Yuk keldi", is_topic_message=True, message_thread_id=7,
                                             reply_to_message=root)))
    asyncio.run(worker_bot.group_watch(_gmsg(-100500, "Narx?", is_topic_message=True, message_thread_id=7)))
    assert [r["text"] for r in db.q("SELECT text FROM group_messages ORDER BY id")] == ["#Ombor: Yuk keldi", "#Ombor: Narx?"]
    db.ex("DELETE FROM group_messages")


def test_guruh_rasm_mazmuni_tahlil(tgmock, monkeypatch):
    from aiogram.types import PhotoSize, Voice
    from aqlon import guruh_media
    asyncio.run(connections.add(TOKEN))
    db.ex("DELETE FROM group_messages"); db.kv_del("guruh_media_kun")
    tg_conn.bind_group(-100500, "Ishchilar")
    monkeypatch.setattr(settings, "gemini_key", "g")

    class Bot:
        async def download(self, fid, destination):
            destination.write(b"\xff\xd8rasm")

    async def fake_gemini(data, mime, prompt):
        return "Singan smesitel qutisi, ustida 'Grohe' yozuvi."

    async def fake_stt(data, name):
        return "Ertaga yuk keladi"
    monkeypatch.setattr(guruh_media, "_gemini", fake_gemini)
    monkeypatch.setattr("aqlon.voice.stt", fake_stt)
    photo = _gmsg(-100500, caption="Brak", photo=[PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)])
    voice = _gmsg(-100500, voice=Voice(file_id="v", file_unique_id="vu", duration=3, mime_type="audio/ogg"))
    asyncio.run(worker_bot._log_media(photo.as_(Bot()), "[rasm] Brak", ""))
    asyncio.run(worker_bot._log_media(voice.as_(Bot()), "[ovozli xabar]", ""))
    rows = [r["text"] for r in db.q("SELECT text FROM group_messages ORDER BY id")]
    assert rows == ["[rasm] Brak — mazmuni: Singan smesitel qutisi, ustida 'Grohe' yozuvi.",
                    "[ovozli xabar] — mazmuni: Ertaga yuk keladi"]
    db.ex("DELETE FROM group_messages")


def test_guruh_eksport_import(tgmock, monkeypatch):
    import io
    import zipfile
    from aqlon import group_insights, guruh_media
    db.ex("DELETE FROM group_messages")
    d = db.today()
    msgs = [
        {"id": 1, "type": "service", "action": "topic_created", "title": "КИРИМ булган товарлар", "date": f"{d}T08:00:00"},
        {"id": 2, "type": "message", "from": "Abdulahad aka", "date": f"{d}T09:00:00", "reply_to_message_id": 1,
         "photo": "photos/p1.jpg", "text": "Yangi partiya"},
        {"id": 3, "type": "message", "from": "Jalol Aka", "date": f"{d}T09:05:00", "reply_to_message_id": 2,
         "text": [{"type": "plain", "text": "Brak kelgan "}, "tepasi yoq"]},
        {"id": 4, "type": "message", "from": "Bekzod", "date": f"{d}T09:10:00", "text": "Salom hammaga"},
        {"id": 5, "type": "message", "from": "Eski", "date": "2020-01-01T09:00:00", "text": "juda eski"},
    ]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("ChatExport/result.json", json.dumps({"name": "SaniCore", "id": 77, "messages": msgs}))
        z.writestr("ChatExport/photos/p1.jpg", b"\xff\xd8jpeg")
    r = group_insights.import_export(buf.getvalue())
    assert r["qoshildi"] == 3 and r["mavzular"] == ["КИРИМ булган товарлар"] and len(r["_pending"]) == 1
    texts = [x["text"] for x in db.q("SELECT text FROM group_messages ORDER BY ts")]
    assert texts == ["#КИРИМ булган товарлар: [rasm] Yangi partiya", "#КИРИМ булган товарлар: Brak kelgan tepasi yoq",
                     "Salom hammaga"]

    async def fake(data, mime, prompt):
        return "Qutilarda kranlar"
    monkeypatch.setattr(guruh_media, "_gemini", fake)
    assert asyncio.run(group_insights.analyze_imported(r["_pending"])) == 1
    assert "mazmuni: Qutilarda kranlar" in db.q1("SELECT text FROM group_messages WHERE text LIKE '%rasm%'")["text"]
    assert group_insights.import_export(buf.getvalue())["qoshildi"] == 0          # takror qo'shilmaydi
    db.ex("DELETE FROM group_messages")
