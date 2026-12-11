import asyncio
import json

from aqlon.agent import llm
from aqlon.config import settings


def test_message_conversion_roundtrip():
    system = [{"type": "text", "text": "Sen MUDIR", "cache_control": {"type": "ephemeral"}}]
    tools = [{"name": "savdo", "description": "d", "input_schema": {"type": "object", "properties": {"p": {"type": "string"}}},
              "cache_control": {"type": "ephemeral"}}]
    msgs = [
        {"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA"}},
                                     {"type": "text", "text": "salom"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "ko'raman"},
                                          {"type": "tool_use", "id": "c1", "name": "savdo", "input": {"p": "bugun"},
                                           "extra": {"google": {"thought_signature": "x"}}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": '{"ok":true}'}]},
    ]
    out = llm.to_openai_messages(system, msgs)
    assert out[0] == {"role": "system", "content": "Sen MUDIR"}
    assert out[1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert out[2]["tool_calls"][0]["function"]["name"] == "savdo"
    assert out[2]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "x"
    assert out[3] == {"role": "tool", "tool_call_id": "c1", "content": '{"ok":true}'}
    t = llm.to_openai_tools(tools)[0]
    assert t["function"]["name"] == "savdo" and "cache_control" not in json.dumps(t)


def test_from_openai_tool_call():
    r = llm.from_openai({"choices": [{"message": {"content": None, "tool_calls": [
        {"id": "a", "function": {"name": "savdo", "arguments": '{"p":"hafta"}'}}]}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3}}, "gemini")
    assert r.stop_reason == "tool_use" and r.content[0].input == {"p": "hafta"} and r.free
    assert r.content[0].model_dump()["type"] == "tool_use"


def test_fallback_to_gemini(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_key", "x")
    monkeypatch.setattr(settings, "gemini_key", "g")
    monkeypatch.setattr(settings, "llm", "auto")

    class Bad:
        class messages:
            @staticmethod
            async def create(**kw):
                raise Exception("Your credit balance is too low to access the Anthropic API")
    from aqlon.agent import core
    monkeypatch.setattr(core, "anthropic_client", lambda: Bad)

    async def fake(p, *a):
        assert p["name"] == "gemini"
        return llm.from_openai({"choices": [{"message": {"content": "Salom!"}}]}, "gemini")
    monkeypatch.setattr(llm, "_openai_call", fake)
    r = asyncio.run(llm.router.messages.create(max_tokens=10, system="s", messages=[{"role": "user", "content": "hi"}]))
    assert r.content[0].text == "Salom!" and r.provider == "gemini"


def test_gemini_only_mode(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_key", "x")
    monkeypatch.setattr(settings, "gemini_key", "g")
    monkeypatch.setattr(settings, "groq_key", "")
    monkeypatch.setattr(settings, "openrouter_key", "")
    monkeypatch.setattr(settings, "llm", "gemini")
    assert [p["name"] for p in llm.providers()] == ["gemini"]


def test_pick_model():
    ids = ["models/gemini-3.0-flash", "models/gemini-2.5-flash-lite", "models/gemini-3.0-flash-image", "models/text-embedding-004",
           "models/gemini-3.0-pro", "models/gemini-3.5-flash-preview-09"]
    assert llm.pick_model(ids, "gemini") == "gemini-3.0-flash"
    assert llm.pick_model(ids + ["models/gemini-flash-latest"], "gemini") == "gemini-flash-latest"


def test_busy_model_falls_back(monkeypatch):
    import httpx
    seen = []

    def handler(req):
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "models/gemini-3.0-flash"}, {"id": "models/gemini-3.0-flash-lite"},
                                                      {"id": "models/text-embedding-004"}]})
        m = json.loads(req.content)["model"]
        seen.append(m)
        if m in ("gemini-flash-latest", "gemini-flash-lite-latest"):
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Salom"}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler)))
    llm._auto_model.clear(); llm._models_cache.clear()
    p = {"name": "gemini", "base": "https://x/v1beta/openai", "key": "k", "model": "gemini-flash-latest"}
    r = asyncio.run(llm._openai_call(p, None, 10, "s", [{"role": "user", "content": "hi"}], None))
    assert r.content[0].text == "Salom"
    assert seen == ["gemini-flash-latest", "gemini-flash-latest", "gemini-flash-lite-latest", "gemini-3.0-flash"]
    assert llm._auto_model["gemini"] == "gemini-3.0-flash"


def test_timeout_and_all_busy_recovers(monkeypatch):
    """Model osilib qolsa (timeout) keyingisiga o'tadi; hammasi band bo'lsa kutib yana aylanadi."""
    import httpx
    calls = []

    async def nosleep(*a):
        return None
    monkeypatch.setattr(asyncio, "sleep", nosleep)

    def handler(req):
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "models/gemini-3.0-flash"}]})
        m = json.loads(req.content)["model"]
        calls.append(m)
        if m == "gemini-flash-latest":
            raise httpx.ReadTimeout("osildi")
        if len(calls) < 6:
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Tayyor"}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler)))
    llm._auto_model.clear(); llm._models_cache.clear()
    p = {"name": "gemini", "base": "https://x/v1beta/openai", "key": "k", "model": "gemini-flash-latest"}
    r = asyncio.run(llm._openai_call(p, None, 10, "s", [{"role": "user", "content": "hi"}], None))
    assert r.content[0].text == "Tayyor" and len(calls) == 6


def test_bad_history_400_retries_last_question(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_key", "")
    monkeypatch.setattr(settings, "gemini_key", "g")
    monkeypatch.setattr(settings, "groq_key", "")
    monkeypatch.setattr(settings, "openrouter_key", "")
    monkeypatch.setattr(settings, "llm", "gemini")
    seen = []

    async def fake(p, model, mt, system, messages, tools, quick=False):
        seen.append(len(messages))
        if len(messages) > 1:
            raise RuntimeError("gemini 400: invalid history")
        return llm.from_openai({"choices": [{"message": {"content": "Ok"}}]}, "gemini")
    monkeypatch.setattr(llm, "_openai_call", fake)
    msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    r = asyncio.run(llm.router.messages.create(max_tokens=10, system="s", messages=msgs))
    assert r.content[0].text == "Ok" and seen == [3, 1]


def test_chat_ai_failure_is_friendly(monkeypatch):
    from fastapi.testclient import TestClient
    from aqlon import api as apimod
    from aqlon.agent import core

    async def boom(*a, **k):
        raise RuntimeError("gemini 503: high demand")
    monkeypatch.setattr(core, "ask", boom)
    monkeypatch.setattr(settings, "boss_token", "t")
    apimod._fails.clear()
    r = TestClient(apimod.app).post("/api/chat", json={"text": "salom"}, headers={"Authorization": "Bearer t"})
    assert r.status_code == 200 and r.json()["xato"] and "band" in r.json()["text"]


def test_zaxira_provayderlar_va_limit(monkeypatch):
    import asyncio
    import httpx
    from aqlon.agent import llm
    for a in ("anthropic_key", "gemini_key", "gemini_key2", "groq_key", "cerebras_key", "github_models_key",
              "mistral_key", "openrouter_key"):
        monkeypatch.setattr(settings, a, "")
    monkeypatch.setattr(settings, "llm", "auto")
    monkeypatch.setattr(settings, "gemini_key", "g1")
    monkeypatch.setattr(settings, "gemini_key2", "g2")
    monkeypatch.setattr(settings, "cerebras_key", "c")
    monkeypatch.setattr(settings, "github_models_key", "gh")
    names = [p["name"] for p in llm.providers()]
    assert names == ["gemini", "gemini2", "cerebras", "github"]
    assert llm.kind({"name": "gemini2"}) == "gemini"

    calls = []

    async def fake_post(c, url, body, headers):
        calls.append((url, body["model"]))
        if "cerebras" in url:
            return httpx.Response(429, text='{"error":{"message":"rate limit, try later"}}')
        if "generativelanguage" in url:
            return httpx.Response(429, text='{"error":{"message":"You exceeded your current quota"}}')
        return httpx.Response(200, json={"choices": [{"message": {"content": "Tez javob"}}]})

    async def no_models(p, c, h):
        return []

    async def no_sleep(*a):
        pass
    monkeypatch.setattr(llm, "_post", fake_post)
    monkeypatch.setattr(llm, "_list_models", no_models)
    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    llm._cooldown.clear(); llm._auto_model.clear(); llm._speed.clear()
    # tartib — eng tezidan: cerebras, gemini, gemini2, github
    assert [p["name"] for p in llm._ordered(llm.providers())] == ["cerebras", "gemini", "gemini2", "github"]
    r = asyncio.run(llm.router.messages.create(messages=[{"role": "user", "content": "salom"}]))
    assert r.content[0].text == "Tez javob" and r.provider == "github"
    assert len(calls) == 4                            # har biriga bittadan urinish, kutishsiz
    assert {"cerebras", "gemini", "gemini2"} <= set(llm._cooldown)
    calls.clear()                                     # keyingi savol band AI larni kutmaydi
    r = asyncio.run(llm.router.messages.create(messages=[{"role": "user", "content": "yana"}]))
    assert r.provider == "github" and len(calls) == 1
    # o'lchangan tezlik tartibni o'zgartiradi
    llm._cooldown.clear(); llm._speed.clear()
    for _ in range(3):
        llm.note_speed("cerebras", 6.0)
    assert llm._ordered(llm.providers())[0]["name"] == "gemini"
    llm._cooldown.clear(); llm._speed.clear()


def test_kalit_xatosi_uzoq_chetga():
    from aqlon.agent import llm
    llm.reset()
    assert llm._pause("cerebras", RuntimeError('cerebras 401: {"message":"Wrong API Key"}')) == llm.KEY_PAUSE
    assert llm._pause("mistral", RuntimeError("mistral 402: You need a subscription")) == llm.KEY_PAUSE
    assert llm._pause("github", RuntimeError("github 502: tushunarsiz")) == 60
    assert llm._pause("github", RuntimeError("github 502: tushunarsiz")) == 120
    llm.reset("github")
    assert llm._pause("github", RuntimeError("github 502")) == 60
    llm.reset()


def test_sekin_ai_parallel_tezi_yutadi(monkeypatch):
    import asyncio
    import httpx
    from aqlon.agent import llm
    for a in ("anthropic_key", "gemini_key", "gemini_key2", "groq_key", "cerebras_key", "github_models_key",
              "mistral_key", "openrouter_key"):
        monkeypatch.setattr(settings, a, "")
    monkeypatch.setattr(settings, "llm", "auto")
    monkeypatch.setattr(settings, "cerebras_key", "c")
    monkeypatch.setattr(settings, "github_models_key", "gh")
    monkeypatch.setattr(llm, "HEDGE_MIN", 0.05)
    monkeypatch.setattr(llm, "HEDGE_MAX", 0.05)
    real_sleep = asyncio.sleep

    async def fake_post(c, url, body, headers):
        if "cerebras" in url:                        # osilib qoldi
            await real_sleep(5)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    async def no_models(p, c, h):
        return []
    monkeypatch.setattr(llm, "_post", fake_post)
    monkeypatch.setattr(llm, "_list_models", no_models)
    llm.reset(); llm._speed.clear()
    import time
    t0 = time.monotonic()
    r = asyncio.run(llm.router.messages.create(messages=[{"role": "user", "content": "salom"}]))
    assert r.provider == "github" and time.monotonic() - t0 < 2
    llm.reset(); llm._speed.clear()


def test_gemini_lite_alohida_navbat(monkeypatch):
    from aqlon.agent import llm
    for a in ("anthropic_key", "gemini_key", "gemini_key2", "groq_key", "cerebras_key", "github_models_key",
              "mistral_key", "openrouter_key"):
        monkeypatch.setattr(settings, a, "")
    monkeypatch.setattr(settings, "llm", "auto")
    monkeypatch.setattr(settings, "gemini_key", "g1")
    monkeypatch.setattr(settings, "gemini_key2", "g2")
    monkeypatch.setattr(llm, "LITE", True)
    ps = llm.providers()
    assert [p["name"] for p in ps] == ["gemini", "gemini-lite", "gemini2", "gemini2-lite"]
    assert ps[1]["model"] == llm.LITE_MODEL and ps[1]["key"] == "g1" and llm.kind(ps[3]) == "gemini"
    llm._speed.clear(); llm.reset()
    assert llm._ordered(ps)[0]["name"] == "gemini-lite"      # eng tezi birinchi
