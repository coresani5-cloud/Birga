"""http_sinov: domen_mulkim darvozasi va SSRF himoyasi (shaxsiy/loopback IP'ga so'rov yubormaslik)."""
import asyncio

import httpx
import pytest

from aqlon import http_sinov


def run(c):
    return asyncio.run(c)


def test_domen_mulkim_shart():
    r = run(http_sinov.sorov("https://ochiq-domen.test/", domen_mulkim=False))
    assert not r["ok"]
    assert "mulkim" in r["error"] or "tasdiqlan" in r["error"]


def test_loopback_bloklanadi(monkeypatch):
    monkeypatch.setattr(http_sinov.socket, "getaddrinfo",
                        lambda host, port: [(2, 1, 6, "", ("127.0.0.1", 0))])
    r = run(http_sinov.sorov("https://ichki-xost.test/", domen_mulkim=True))
    assert not r["ok"]
    assert "ichki" in r["error"] or "shaxsiy" in r["error"]


def test_metadata_ip_bloklanadi(monkeypatch):
    monkeypatch.setattr(http_sinov.socket, "getaddrinfo",
                        lambda host, port: [(2, 1, 6, "", ("169.254.169.254", 0))])
    r = run(http_sinov.sorov("https://ichki-xost.test/", domen_mulkim=True))
    assert not r["ok"]


def test_ochiq_ip_bilan_muvaffaqiyatli_sorov(monkeypatch):
    monkeypatch.setattr(http_sinov.socket, "getaddrinfo",
                        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))])

    def handler(req: httpx.Request):
        assert req.headers.get("x-test") == "1"
        return httpx.Response(200, headers={"content-type": "text/plain"}, text="salom")

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    r = run(http_sinov.sorov("https://ochiq-domen.test/", headers={"x-test": "1"}, domen_mulkim=True))
    assert r["ok"] and r["holat"] == 200 and r["matn"] == "salom"


def test_redirect_ichki_manzilga_blocklanadi(monkeypatch):
    def fake_getaddrinfo(host, port):
        if host == "ichki.test":
            return [(2, 1, 6, "", ("127.0.0.1", 0))]
        return [(2, 1, 6, "", ("93.184.216.34", 0))]
    monkeypatch.setattr(http_sinov.socket, "getaddrinfo", fake_getaddrinfo)

    def handler(req: httpx.Request):
        return httpx.Response(302, headers={"location": "https://ichki.test/sirli"})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    r = run(http_sinov.sorov("https://ochiq-domen.test/", domen_mulkim=True))
    assert not r["ok"]
    assert "yo'naltirish" in r["error"] or "xavfli" in r["error"]
