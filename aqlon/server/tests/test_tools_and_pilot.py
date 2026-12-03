import pytest

from aqlon import db
from aqlon.agent import core
from aqlon.agent.tools import run_tool


@pytest.mark.asyncio
async def test_sql_only_select():
    assert (await run_tool("sql_tahlil", {"sql": "select count(*) n from sales"}))["qatorlar"][0]["n"] > 0
    assert not (await run_tool("sql_tahlil", {"sql": "delete from sales"}))["ok"]
    assert not (await run_tool("sql_tahlil", {"sql": "select 1; drop table sales"}))["ok"]


@pytest.mark.asyncio
async def test_pilot_blocks_outgoing_actions():
    n = db.q1("select count(*) n from tasks")["n"]
    r = await run_tool("vazifa_berish", {"sarlavha": "Test", "xodim": "Jasur"})
    assert r.get("pilot_rejimi") and r["korinish"]["xodim"].startswith("Jasur")
    assert db.q1("select count(*) n from tasks")["n"] == n          # bazaga yozilmadi
    r = await run_tool("buyruq_elon_qilish", {"sarlavha": "S", "matn": "M", "tasdiqlandi": True})
    assert r.get("pilot_rejimi")
    assert (await run_tool("xodimga_xabar", {"xodim": "Jasur", "matn": "salom"})).get("pilot_rejimi")
    assert (await run_tool("telegram_post", {"qayerga": "kanal", "matn": "x", "tasdiqlandi": True})).get("pilot_rejimi")


@pytest.mark.asyncio
async def test_task_created_when_pilot_off(pilot_off):
    r = await run_tool("vazifa_berish", {"sarlavha": "Haqiqiy vazifa", "xodim": "Jasur"})
    assert r["ok"] and r["task_id"]


@pytest.mark.asyncio
async def test_confirmation_required_for_post_and_risky_pc():
    assert (await run_tool("telegram_post", {"qayerga": "kanal", "matn": "x"}))["tasdiq_kerak"]
    assert (await run_tool("kompyuter", {"amal": "run_command", "params": {"cmd": "dir"}}))["tasdiq_kerak"]


@pytest.mark.asyncio
async def test_long_term_memory():
    r = await run_tool("eslab_qol", {"matn": "Ulgurji chegirma 50 mln dan oshsa 5%", "kategoriya": "narx"})
    assert "Ulgurji chegirma" in core.knowledge_block()
    assert "Ulgurji chegirma" in core.boss_system()
    await run_tool("unut", {"id": r["id"]})
    assert "Ulgurji chegirma" not in core.knowledge_block()


@pytest.mark.asyncio
async def test_worker_sees_only_rules():
    await run_tool("eslab_qol", {"matn": "Ombor 8:30 da ochiladi", "kategoriya": "qoida"})
    await run_tool("eslab_qol", {"matn": "Tannarx siri: 12%", "kategoriya": "narx"})
    w = core.knowledge_block(("qoida",))
    assert "Ombor 8:30" in w and "Tannarx siri" not in w


@pytest.mark.asyncio
async def test_new_tools_run():
    assert (await run_tool("savdo_prognozi", {"kunlar": 30}))["ok"]
    assert "tovarlar" in await run_tool("buyurtma_tavsiyasi", {"soni": 5})
    assert "bugun_usd" in await run_tool("ai_xarajat", {})
    rec = await run_tool("solishtirish_1c", {})
    assert rec["ok"] is False and "1C ga ulanish yo'q" in rec["error"]
