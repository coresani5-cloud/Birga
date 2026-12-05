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
    assert (await run_tool("telegram_post", {"qayerga": "kanal", "matn": "x", "tasdiqlandi": True})).get("pilot_rejimi")




@pytest.mark.asyncio
async def test_confirmation_required_for_post_and_risky_device(monkeypatch):
    from aqlon.pc_hub import hub
    assert (await run_tool("telegram_post", {"qayerga": "kanal", "matn": "x"}))["tasdiq_kerak"]
    assert (await run_tool("telegram_shaxsiy", {"amal": "yubor", "chat": "Onam", "matn": "salom"}))["tasdiq_kerak"]
    # qurilma ulanmagan bo'lsa — tushunarli xato
    r = await run_tool("telefon", {"amal": "battery"})
    assert r["ok"] is False and "Telefon agenti ulanmagan" in r["error"]
    monkeypatch.setitem(hub.agents, "noutbuk", object())
    monkeypatch.setitem(hub.agents, "telefon", object())
    monkeypatch.setitem(hub.info, "telefon", {"turi": "telefon"})
    monkeypatch.setitem(hub.info, "noutbuk", {"turi": "noutbuk"})
    assert hub.pick("telefon") == "telefon" and hub.pick("kompyuter") == "noutbuk"
    assert (await run_tool("kompyuter", {"amal": "run_command", "params": {"cmd": "dir"}}))["tasdiq_kerak"]
    assert (await run_tool("kompyuter", {"amal": "shutdown"}))["tasdiq_kerak"]
    r = await run_tool("telefon", {"amal": "sms_send", "params": {"raqam": "+998901234567", "text": "salom"}})
    assert r["tasdiq_kerak"] and r["korinish"]["qurilma"] == "telefon"
    assert (await run_tool("telefon", {"amal": "call", "params": {"raqam": "+998901234567"}}))["tasdiq_kerak"]


@pytest.mark.asyncio
async def test_long_term_memory():
    r = await run_tool("eslab_qol", {"matn": "Ulgurji chegirma 50 mln dan oshsa 5%", "kategoriya": "shaxsiy"})
    assert "Ulgurji chegirma" in core.knowledge_block()
    assert "Ulgurji chegirma" in core.boss_system()
    await run_tool("unut", {"id": r["id"]})
    assert "Ulgurji chegirma" not in core.knowledge_block()




@pytest.mark.asyncio
async def test_new_tools_run():
    assert "bugun_usd" in await run_tool("ai_xarajat", {})
    # MUDIR biznes asboblari HAMROH da yo'q
    for nom in ("savdo_prognozi", "vazifa_berish", "xodimga_xabar", "solishtirish_1c", "onec_sorov"):
        assert (await run_tool(nom, {}))["ok"] is False
