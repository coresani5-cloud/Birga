"""Instagram tahlili Windsor.ai orqali (tarmoqsiz, MockTransport)."""
import asyncio

import httpx
import pytest

from aqlon import db, ulanish
from aqlon.agent import tools
from aqlon.config import settings
from aqlon.integrations import instagram, windsor

KEY = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"
PROF = [{"account_name": "sardorxoon", "username": "sardorxoon", "followers_count": 4902, "follows_count": 10, "media_count": 46},
        {"account_name": "sanicore_uz", "username": "sanicore_uz", "followers_count": 76, "follows_count": 5, "media_count": 2}]


def rows_for(fields):
    if "followers_count" in fields:
        return PROF
    if "follower_count" in fields:
        return [{"account_name": a, "date": f"2026-12-0{d}", "reach": 100 * d, "follower_count": d}
                for a in ("sanicore_uz", "sardorxoon") for d in (1, 2, 3)]
    if "views" in fields:
        return [{"account_name": "sanicore_uz", "date": "2026-12-01", "views": 500, "accounts_engaged": 40, "likes": 30,
                 "comments": 4, "saves": 3, "shares": 2, "total_interactions": 39}]
    return [{"account_name": "sanicore_uz", "date": "2026-12-0%d" % i, "media_type": t, "media_caption": f"Post {i}",
             "media_permalink": f"https://instagram.com/p/{i}", "media_reach": r, "media_views": r * 2,
             "media_like_count": i, "media_comments_count": 1, "media_saved": 0, "media_shares": 0}
            for i, (t, r) in enumerate([("REEL", 900), ("IMAGE", 50), ("CAROUSEL_ALBUM", 300), ("REEL", 700), ("IMAGE", 20)], 1)]


@pytest.fixture
def ws(monkeypatch):
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        if req.url.params.get("api_key") != KEY:
            return httpx.Response(401, json={"error": "invalid api key"})
        return httpx.Response(200, json={"data": rows_for(req.url.params.get("fields", "").split(","))})
    real = httpx.AsyncClient
    monkeypatch.setattr(windsor.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "company", "SaniCore")
    monkeypatch.setattr(settings, "ig_token", "")
    yield seen
    db.kv_del("conn:windsor")
    ulanish.apply()


def run(c):
    return asyncio.run(c)


def test_connect_picks_company_account(ws):
    assert not run(ulanish.windsor_add("bad"))["ok"]
    r = run(ulanish.windsor_add("b" * 32))
    assert not r["ok"] and "noto'g'ri" in r["error"]
    r = run(ulanish.windsor_add(KEY))
    assert r["ok"] and r["ulanish"]["username"] == "sanicore_uz" and "@sardorxoon" in r["tahlil"]
    assert KEY not in str(r) and settings.windsor_key == KEY and instagram.enabled()
    assert db.q1("SELECT value FROM social_stats WHERE platform='instagram' AND metric='followers' AND date=?",
                 (db.today(),))["value"] == 76
    assert ulanish.listing()["windsor"]["akkauntlar"] == ["sardorxoon", "sanicore_uz"]


def test_analyze_and_tool(ws):
    run(ulanish.windsor_add(KEY))
    r = run(tools.run_tool("instagram_tahlil", {"kunlar": 30}))
    assert r["ok"] and r["akkaunt"] == "@sanicore_uz" and r["yangi_obunachilar"] == 6 and r["korishlar"] == 500
    assert r["eng_yaxshi_postlar"][0]["qamrov"] == 900 and r["eng_past_postlar"][0]["qamrov"] == 20
    assert r["post_turlari"]["REEL"] == {"soni": 2, "ortacha_qamrov": 800}
    assert "date_preset=last_30d" in str(ws[-1].url)
    assert ulanish.windsor_set_account("sardorxoon")["ok"] and windsor.account() == "sardorxoon"
    assert not ulanish.windsor_set_account("begona")["ok"]
    p = run(tools.run_tool("instagram_postlar", {"soni": 2}))
    assert p["ok"] and p["manba"] == "Windsor.ai"


def test_not_connected_message(monkeypatch):
    monkeypatch.setattr(settings, "windsor_key", "")
    r = run(windsor.analyze())
    assert not r["ok"] and "Windsor.ai" in r["error"]


def test_windsor_key_in_any_field(ws):
    from fastapi.testclient import TestClient
    from aqlon import api as apimod
    r = run(ulanish.instagram_add(KEY))                         # eski «Instagram token» maydoniga qo'yilsa ham
    assert r["ok"] and r["ulanish"]["app"] == "windsor"
    db.kv_del("conn:windsor")
    apimod._fails.clear()
    c, h = TestClient(apimod.app), {"Authorization": "Bearer test-token"}
    j = c.post("/api/keys", json={"key": KEY}, headers=h).json()  # «API kalitlar» maydoniga qo'yilsa ham
    assert j["ok"] and j["ulanish"]["username"] == "sanicore_uz"
    assert not ulanish.looks_windsor("IGAA" + "x" * 30) and not ulanish.looks_windsor("123:abc")
