"""Telegram akkaunt orqali guruh arxivi (Telethon soxta mijoz bilan)."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from aqlon import db, guruh_media, tg_user
from aqlon.config import settings

GID = -1001234567890


def _msg(mid, text="", sender=None, minutes_ago=10, top=None, **kw):
    reply = NS(forum_topic=True, reply_to_top_id=None, reply_to_msg_id=top) if top else None
    return NS(id=mid, message=text, sender=sender, reply_to=reply, action=None, file=None,
              date=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago), **kw)


class FakeClient:
    def __init__(self, msgs):
        self.msgs = msgs
        self.min_ids = []

    async def connect(self):
        pass

    async def disconnect(self):
        pass

    async def is_user_authorized(self):
        return True

    async def iter_dialogs(self, limit=None):
        yield NS(id=GID, entity=NS(title="SaniCore ishchilar", forum=True))

    async def iter_messages(self, ent, min_id=0, offset_id=0, limit=None):
        self.min_ids.append(min_id)
        n = 0
        for m in sorted(self.msgs, key=lambda x: -x.id):
            if m.id > min_id and (not offset_id or m.id < offset_id):
                if limit and n >= limit:
                    return
                n += 1
                yield m

    async def download_media(self, msg, file=None):
        return b"\xff\xd8jpeg"


@pytest.fixture
def tu(monkeypatch):
    db.ex("DELETE FROM group_messages")
    monkeypatch.setattr(settings, "tg_group_id", str(GID))
    monkeypatch.setattr(settings, "gemini_key", "k")
    monkeypatch.setattr(tg_user, "available", lambda: True)

    async def topics(cl, ent):
        return {5: "КИРИМ булган товарлар"}
    monkeypatch.setattr(tg_user, "_topics", topics)

    async def gem(data, mime, prompt):
        return "Qutilarda kranlar"
    monkeypatch.setattr(guruh_media, "_gemini", gem)
    db.kv_set(tg_user.KEY, {"api_id": "1", "api_hash": "a" * 32, "phone": "+998901234567", "session": "S",
                            "ism": "Boshliq", "last_id": {}})
    yield monkeypatch
    db.kv_del(tg_user.KEY)
    db.ex("DELETE FROM group_messages")


def test_media_va_mavzu_aniqlash():
    assert tg_user.media_kind(NS(photo=1)) == "rasm"
    assert tg_user.media_kind(NS(voice=1, document=1)) == "ovozli xabar"
    assert tg_user.media_kind(NS(video_note=1, video=1, document=1)) == "video xabar"
    assert tg_user.media_kind(NS(document=1)) == "fayl" and tg_user.media_kind(NS()) == ""
    assert tg_user.topic_id(NS(reply_to=None), True) == 1                          # General
    assert tg_user.topic_id(NS(reply_to=NS(forum_topic=True, reply_to_top_id=5, reply_to_msg_id=9)), True) == 5
    assert tg_user.topic_id(NS(reply_to=NS(forum_topic=True, reply_to_top_id=None, reply_to_msg_id=5)), True) == 5
    assert tg_user.topic_id(NS(reply_to=None), False) is None
    assert tg_user.author_of(NS(first_name="Jalol", last_name="Aka", bot=False)) == ("Jalol Aka", False)


def test_akkaunt_arxivi_hamma_mavzular(tu):
    jalol, bot = NS(first_name="Jalol", last_name="Aka", bot=False), NS(first_name="MUDIR", last_name=None, bot=True)
    msgs = [
        _msg(10, "Yangi partiya", jalol, top=5, photo=1),
        _msg(11, "Brak kelgan", jalol, top=5),
        _msg(12, "Salom hammaga", jalol),
        _msg(13, "bot javobi", bot),
        _msg(14, "", jalol),                                                    # bo'sh — o'tkaziladi
        _msg(3, "juda eski", jalol, minutes_ago=60 * 24 * 400),
    ]
    msgs[0].file = NS(size=1000, mime_type="image/jpeg")
    # bot jonli yozgan nusxa — takrorlanmasligi kerak
    db.ex("INSERT INTO group_messages(chat_id, ts, author, text) VALUES (?,?,?,?)",
          (GID, tg_user.local_ts(msgs[2].date + timedelta(seconds=40)), "Jalol Aka", "#General: Salom hammaga"))
    fc = FakeClient(msgs)
    tu.setattr(tg_user, "_client", lambda *a, **k: fc)
    r = asyncio.run(tg_user.sync())
    assert r["ok"] and r["qoshildi"] == 2 and r["fayl_tahlili"] == 1, r
    texts = sorted(x["text"] for x in db.q("SELECT text FROM group_messages"))
    assert texts == ["#General: Salom hammaga", "#КИРИМ булган товарлар: Brak kelgan",
                     "#КИРИМ булган товарлар: [rasm] Yangi partiya — mazmuni: Qutilarda kranlar"]
    c = tg_user.get()
    assert c["last_id"][str(GID)] == 14 and c["oxirgi_sinx"] and c["session"] == "S"
    # keyingi safar faqat yangilari
    msgs.append(_msg(15, "Yana savol", jalol, minutes_ago=1))
    r2 = asyncio.run(tg_user.sync())
    assert r2["qoshildi"] == 1 and fc.min_ids[-1] == 14
    pub = tg_user.public()
    assert pub["ulangan"] and "session" not in pub and "api_hash" not in pub and "S" not in str(pub.get("telefon"))


def test_api_holat_va_himoya(tu):
    from fastapi.testclient import TestClient
    from aqlon.api import app
    c = TestClient(app)
    assert c.get("/api/tg-user").status_code == 401
    h = {"Authorization": "Bearer test-token"}
    j = c.get("/api/tg-user", headers=h).json()
    assert j["ulangan"] and j["ism"] == "Boshliq" and "a" * 32 not in str(j)
    r = c.post("/api/tg-user/start", headers=h, json={"api_id": "x", "api_hash": "y", "phone": "1"}).json()
    assert not r["ok"] and "my.telegram.org" in r["error"]
    assert not c.post("/api/tg-user/code", headers=h, json={"code": "12345"}).json()["ok"]


def test_katta_arxiv_bolib_oqiladi(tu):
    jalol = NS(first_name="Jalol", last_name="Aka", bot=False)
    msgs = [_msg(i, f"xabar {i}", jalol, minutes_ago=100 - i) for i in range(1, 8)]
    fc = FakeClient(msgs)
    tu.setattr(tg_user, "_client", lambda *a, **k: fc)
    tu.setattr(tg_user, "MAX_MESSAGES", 3)
    r = asyncio.run(tg_user.sync(media=False))
    assert r["qoshildi"] == 3 and not r["arxiv_toliq"]                      # 7, 6, 5
    r = asyncio.run(tg_user.sync(media=False))                              # yangi yo'q -> eskilari davom: 4, 3, 2
    assert r["qoshildi"] == 3 and not r["arxiv_toliq"]
    r = asyncio.run(tg_user.sync(media=False))                              # 1 — oxiri
    assert r["qoshildi"] == 1 and r["arxiv_toliq"]
    assert db.q1("SELECT COUNT(*) n FROM group_messages")["n"] == 7
    # baza tozalansa (Render) — arxiv qaytadan o'qiladi
    db.ex("DELETE FROM group_messages")
    r = asyncio.run(tg_user.sync(media=False))
    assert r["qoshildi"] == 3
