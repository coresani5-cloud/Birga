"""Doimiy kalit ombori: shifrlash, yozish/o'chirish, qayta ishga tushganda tiklash (tarmoqsiz, MockTransport)."""
import asyncio

import httpx
import pytest

from aqlon import db, vault
from aqlon.config import settings

SECRET = "123456789:" + "S" * 35


@pytest.fixture
def cloud(monkeypatch):
    store, seen = {}, []

    def handler(req: httpx.Request):
        seen.append(req)
        assert len(req.headers["x-ombor"]) == 64
        k = req.url.path.rsplit("/ombor", 1)[-1].lstrip("/")
        if req.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": dict(store)})
        if req.method == "PUT":
            store[k] = req.content.decode()
        else:
            store.pop(k, None)
        return httpx.Response(200, json={"ok": True})

    real_a, real_s = httpx.AsyncClient, httpx.Client
    monkeypatch.setattr(vault.httpx, "AsyncClient", lambda **kw: real_a(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(vault.httpx, "Client", lambda **kw: real_s(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(settings, "vault_url", "https://ombor.test/ombor")
    monkeypatch.setattr(settings, "vault_sync", True)
    return store, seen


def test_seal_roundtrip_and_tamper(monkeypatch):
    s = vault.seal({"key": SECRET})
    assert SECRET not in s and "S" * 10 not in s
    assert vault.unseal(s) == {"key": SECRET}
    monkeypatch.setattr(settings, "boss_token", "boshqa")
    with pytest.raises(ValueError):
        vault.unseal(s)


def test_disabled_by_default_token(monkeypatch, cloud):
    monkeypatch.setattr(settings, "boss_token", "change-me")
    db.kv_set("conn:x", {"key": "a"})
    assert not cloud[1]
    db.kv_del("conn:x")


def test_only_connections_synced_and_restored(cloud):
    store, seen = cloud
    db.kv_set("boshqa", 1)
    assert not seen
    db.kv_set("conn:hodim", {"app": "hodim", "key": SECRET})
    assert "hodim" in store and SECRET not in store["hodim"]
    db.ex("DELETE FROM kv WHERE key=?", ("conn:hodim",))          # Render bazasi tozalandi
    assert asyncio.run(vault.restore()) == ["hodim"]
    assert db.kv_get("conn:hodim")["key"] == SECRET
    assert asyncio.run(vault.restore()) == []                    # mavjudini qayta yozmaydi
    db.kv_del("conn:hodim")
    assert "hodim" not in store


def test_restore_survives_network_error(monkeypatch, cloud):
    monkeypatch.setattr(vault.httpx, "AsyncClient", lambda **kw: (_ for _ in ()).throw(httpx.ConnectError("x")))
    assert asyncio.run(vault.restore()) == []
