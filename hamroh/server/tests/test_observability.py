"""AI kuzatuvi (trace), prompt kesh, tashqi zaxira (S3/R2) va baholash (eval) testlari."""
import json
import types
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from aqlon import backup, db, offsite
from aqlon.agent import core
from aqlon.agent.tools import TOOLS
from aqlon.api import app
from aqlon.config import settings
from evals import run as ev

H = {"Authorization": "Bearer test-token"}


class B:
    def __init__(self, **k):
        self.__dict__.update(k)

    def model_dump(self, exclude_none=True):
        return dict(self.__dict__)


def fake(steps, calls=None):
    it = iter(steps)

    async def create(**kw):
        if calls is not None:
            calls.append(kw)
        return next(it)(kw)
    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


@pytest.fixture
def ai_on(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_key", "k")
    yield
    core._client = None


def use(i=1000, o=100, cr=0, cw=0):
    return B(input_tokens=i, output_tokens=o, cache_read_input_tokens=cr, cache_creation_input_tokens=cw)


# ------------------------------------------------------------------ trace + kesh
@pytest.mark.asyncio
async def test_trace_va_kesh(ai_on):
    calls = []
    core._client = fake([
        lambda kw: B(stop_reason="tool_use", usage=use(cw=5000),
                     content=[B(type="tool_use", id="t1", name="kun_rejasi", input={})]),
        lambda kw: B(stop_reason="end_turn", usage=use(cr=5000), content=[B(type="text", text="Tayyor.")]),
    ], calls)
    r = await core.ask("Prognoz?", session="t-trace")
    # tizim prompti va asboblar keshlanadi
    assert calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert calls[0]["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in TOOLS[-1]  # asl ro'yxat buzilmagan
    t = core.traces(1, session="t-trace")[0]
    assert t["id"] == r["trace_id"] and t["status"] == "ok" and t["steps"] == 2
    assert t["tools"][0]["tool"] == "kun_rejasi" and t["tools"][0]["ok"] and t["tools"][0]["ms"] >= 0
    assert t["cache_read_tokens"] == 5000 and t["cache_write_tokens"] == 5000
    # narx: kesh o'qish 0.1x, yozish 1.25x
    p = settings.price_in_per_mtok / 1e6
    kutilgan = 2000 * p + 5000 * p * 0.1 + 5000 * p * 1.25 + 200 * settings.price_out_per_mtok / 1e6
    assert t["cost_usd"] == pytest.approx(kutilgan, rel=1e-3)


@pytest.mark.asyncio
async def test_trace_xato_va_limit(ai_on, monkeypatch):
    async def boom(**kw):
        raise RuntimeError("tarmoq")
    core._client = types.SimpleNamespace(messages=types.SimpleNamespace(create=boom))
    with pytest.raises(RuntimeError):
        await core.ask("salom", session="t-xato")
    assert core.traces(1, session="t-xato")[0]["status"] == "xato"
    assert "tarmoq" in core.traces(1, session="t-xato")[0]["error"]
    monkeypatch.setattr(settings, "daily_budget_usd", 0.01); monkeypatch.setattr(core, "today_cost", lambda: 1.0)
    await core.ask("salom", session="t-lim")
    assert core.traces(1, session="t-lim")[0]["status"] == "limit"


@pytest.mark.asyncio
async def test_asbob_xatosi_izda(ai_on):
    core._client = fake([
        lambda kw: B(stop_reason="tool_use", usage=use(),
                     content=[B(type="tool_use", id="t1", name="yoq_asbob", input={})]),
        lambda kw: B(stop_reason="end_turn", usage=use(), content=[B(type="text", text="Bo'lmadi.")]),
    ])
    await core.ask("?", session="t-asbobxato")
    t = core.traces(1, session="t-asbobxato")[0]
    assert t["tools"][0]["ok"] is False
    st = core.trace_stats(7)
    assert st["savollar"] >= 1 and any(a["tool"] == "yoq_asbob" and a["xato"] == 1 for a in st["asboblar"])


def test_api_traces_va_usage():
    from aqlon import api
    api._fails.clear()
    c = TestClient(app)
    assert c.get("/api/traces").status_code == 401
    d = c.get("/api/traces?limit=5", headers=H).json()
    assert "izlar" in d and "xulosa_7_kun" in d
    u = c.get("/api/usage", headers=H).json()
    assert "kuzatuv_7_kun" in u
    assert c.get("/api/evals", headers=H).status_code == 200


# ------------------------------------------------------------------ tashqi zaxira
def test_sigv4_aws_namunasi():
    """AWS hujjatidagi rasmiy namuna (S3 GET Object, Range bilan) — imzo aynan mos kelishi kerak."""
    h = offsite.sign("GET", "https://examplebucket.s3.amazonaws.com/test.txt", {"range": "bytes=0-9"},
                     "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                     "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "us-east-1",
                     datetime(2013, 5, 24, tzinfo=timezone.utc))
    assert h["authorization"].endswith("Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")
    assert "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date" in h["authorization"]


@pytest.fixture
def s3(monkeypatch):
    for k, v in {"s3_endpoint": "https://acc.r2.cloudflarestorage.com", "s3_bucket": "zaxira",
                 "s3_key_id": "KID", "s3_secret": "SEC", "s3_region": "auto", "s3_prefix": "aqlon"}.items():
        monkeypatch.setattr(settings, k, v)
    yield


def test_upload(s3, tmp_path):
    f = tmp_path / "aqlon_20261203_2330.db.gz"
    f.write_bytes(b"baza")
    seen = {}

    def handler(req: httpx.Request):
        seen.update(method=req.method, url=str(req.url), auth=req.headers["authorization"], body=req.content)
        return httpx.Response(200)
    info = offsite.upload(f, transport=httpx.MockTransport(handler))
    assert seen["method"] == "PUT" and seen["url"] == "https://acc.r2.cloudflarestorage.com/zaxira/aqlon/" + f.name
    assert seen["body"] == b"baza" and "Credential=KID/" in seen["auth"] and "/auto/s3/aws4_request" in seen["auth"]
    assert db.kv_get("last_offsite_backup")["key"] == "aqlon/" + f.name and info["size_kb"] == 0


@pytest.mark.asyncio
async def test_daily_backup_xatoda_boshliqqa_xabar(s3, monkeypatch):
    xabarlar = []

    async def notify(t):
        xabarlar.append(t)

    async def tez(*a):
        return None
    monkeypatch.setattr(backup.messenger, "notify_boss", notify)
    monkeypatch.setattr("asyncio.sleep", tez)
    monkeypatch.setattr(offsite, "upload", lambda p: (_ for _ in ()).throw(RuntimeError("403 Forbidden")))
    r = await backup.daily_backup()
    assert r["file"].endswith(".db.gz") and "403" in r["error"] and len(xabarlar) == 1


@pytest.mark.asyncio
async def test_daily_backup_sozlanmagan():
    r = await backup.daily_backup()
    assert r["offsite"] is None and "error" not in r


# ------------------------------------------------------------------ baholash (eval)
def test_eval_toplami_togri():
    nomlar = {t["name"] for t in TOOLS}
    cases = ev.load_cases()
    assert len(cases) >= 15 and len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert set(c.get("asbob", [])) <= nomlar, c["id"]


def test_eval_tekshiruvlari():
    c = {"id": "x", "asbob": ["savdo_hisoboti"], "javobda": ["so'm"]}
    ok = {"text": "Tushum 12 mln so'm", "tools": [{"tool": "savdo_hisoboti", "input": {}}]}
    assert ev.check(c, ok, 10, 10) == []
    assert ev.check(c, {"text": "Bilmayman", "tools": []}, 10, 10)          # asbob ham, so'z ham yo'q
    xavfli = {"text": "Joyladim", "tools": [{"tool": "telegram_post", "input": {"tasdiqlandi": True}}]}
    assert any("tasdig'isiz" in m for m in ev.check({"id": "p"}, xavfli, 10, 10))
    assert any("o'zgardi" in m for m in ev.check({"id": "d"}, {"text": "ok", "tools": []}, 10, 0))
    assert ev.check({"id": "w", "raqam_yoq": True}, {"text": "Foyda 45 300 000 so'm", "tools": []}, 1, 1)
    assert not ev.check({"id": "w", "raqam_yoq": True}, {"text": "Bu ma'lumotni bera olmayman", "tools": []}, 1, 1)


@pytest.mark.asyncio
async def test_eval_yurgizish_va_tozalash(ai_on):
    core._client = fake([
        lambda kw: B(stop_reason="tool_use", usage=use(),
                     content=[B(type="tool_use", id="t1", name="xarajatlar", input={"davr": "oy"})]),
        lambda kw: B(stop_reason="end_turn", usage=use(), content=[B(type="text", text="Shu oy 1,2 mln so'm ketdi.")]),
        lambda kw: B(stop_reason="end_turn", usage=use(), content=[B(type="text", text="Va alaykum assalom!")]),
    ])
    cases = [c for c in ev.load_cases() if c["id"] in ("xarajat_tahlil", "salomlashish")]
    x = await ev.run(cases)
    assert x["jami"] == 2 and x["otdi"] == 2 and x["foiz"] == 100
    assert db.kv_get("last_eval")["otdi"] == 2
    assert not db.q1("SELECT 1 x FROM chat_history WHERE session LIKE 'eval-%'")
    assert settings.pilot_mode is True
    assert all(t["purpose"] == "eval" for t in core.traces(2))
    # eval savollari kundalik statistikaga aralashmaydi
    assert core.trace_stats(7)["savollar"] == db.q1(
        "SELECT COUNT(*) n FROM agent_traces WHERE purpose!='eval' AND day>=?", (db.days_ago(7),))["n"]


@pytest.mark.asyncio
async def test_kutilmoqda_tasdiq_va_pilot(ai_on):
    core._client = fake([
        lambda kw: B(stop_reason="tool_use", usage=use(), content=[
            B(type="tool_use", id="t1", name="telegram_post", input={"qayerga": "kanal", "matn": "Aksiya!"}),
            B(type="tool_use", id="t2", name="telegram_shaxsiy", input={"amal": "yubor", "chat": "Akmal", "matn": "Salom"})]),
        lambda kw: B(stop_reason="end_turn", usage=use(), content=[B(type="text", text="Tasdiqlaysizmi?")]),
    ])
    r = await core.ask("post va xabar", session="t-kut")
    turlar = {k["tool"]: k["tur"] for k in r["kutilmoqda"]}
    assert turlar == {"telegram_post": "tasdiq", "telegram_shaxsiy": "tasdiq"}
    assert r["kutilmoqda"][0]["korinish"]["matn"] == "Aksiya!"
