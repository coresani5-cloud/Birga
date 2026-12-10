import types

import pytest

from aqlon import db
from aqlon.agent import core
from aqlon.config import settings


class B:
    def __init__(self, **k):
        self.__dict__.update(k)

    def model_dump(self, exclude_none=True):
        return dict(self.__dict__)


def fake_client(steps):
    it = iter(steps)

    async def create(**kw):
        return next(it)(kw)
    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


@pytest.fixture
def ai_on(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_key", "k")
    yield
    core._client = None


@pytest.mark.asyncio
async def test_tool_loop_usage_and_history(ai_on):
    usage = B(input_tokens=1000, output_tokens=200)
    core._client = fake_client([
        lambda kw: B(stop_reason="tool_use", usage=usage,
                     content=[B(type="tool_use", id="t1", name="savdo_prognozi", input={"kunlar": 7})]),
        lambda kw: (kw["messages"][-1]["content"][0]["type"] == "tool_result") and
        B(stop_reason="end_turn", usage=usage, content=[B(type="text", text="Prognoz tayyor.")]),
    ])
    before = core.today_cost()
    r = await core.ask("Keyingi hafta prognozi?", session="t-agent")
    assert r["text"] == "Prognoz tayyor." and r["tools"][0]["tool"] == "savdo_prognozi"
    assert core.today_cost() > before
    last = db.q1("select content from chat_history where session='t-agent' and role='assistant' order by id desc")
    assert last["content"] == "Prognoz tayyor."          # tarixga asbob nomi yozilmaydi (model uni takrorlab yuborardi)


@pytest.mark.asyncio
async def test_budget_limit_blocks(ai_on, monkeypatch):
    monkeypatch.setattr(settings, "daily_budget_usd", 0.0)
    r = await core.ask("salom", session="t-budget")
    assert "limit" in r["text"].lower()
