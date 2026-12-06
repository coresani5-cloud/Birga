"""Doimiy kalit ombori — ulanishlar (HODIM kaliti, Telegram bot) server qayta ishga tushganda yo'qolmasligi uchun.

Render bepul tarifida disk vaqtinchalik: har deploy/uyg'onishda SQLite bazasi tozalanadi. Shu sababli `conn:*`
yozuvlari Cloudflare'dagi `mudir-uygoq` workeriga (D1 bazasi) ham yoziladi va server ishga tushganda qaytariladi.

Xavfsizlik:
- Qiymat serverdan chiqishdan OLDIN shifrlanadi (HMAC-SHA256 kalit oqimi + HMAC tekshiruv); worker faqat shifrlangan
  matnni ko'radi.
- Shifr kaliti va ombor nomi `AQLON_BOSS_TOKEN` dan hosil qilinadi — token bilmagan odam na o'qiy, na topa oladi.
- Token standart ("change-me") bo'lsa ombor o'chiq.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import threading

import httpx

from . import db
from .config import settings

log = logging.getLogger("aqlon.vault")
PREFIX = "conn:"


def _url() -> str:
    return settings.vault_url.rstrip("/")


def enabled() -> bool:
    return bool(_url()) and settings.boss_token not in ("", "change-me")


def _keys() -> tuple[bytes, bytes, str]:
    root = hashlib.sha256(("mudir-ombor|" + settings.boss_token).encode()).digest()
    enc = hmac.new(root, b"enc", hashlib.sha256).digest()
    mac = hmac.new(root, b"mac", hashlib.sha256).digest()
    ns = hmac.new(root, b"ns", hashlib.sha256).hexdigest()
    return enc, mac, ns


def _stream(key: bytes, nonce: bytes, n: int) -> bytes:
    out, i = bytearray(), 0
    while len(out) < n:
        out += hmac.new(key, nonce + i.to_bytes(8, "big"), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def seal(obj) -> str:
    enc, mac, _ = _keys()
    data = json.dumps(obj, ensure_ascii=False, default=str).encode()
    nonce = os.urandom(16)
    ct = bytes(a ^ b for a, b in zip(data, _stream(enc, nonce, len(data))))
    tag = hmac.new(mac, nonce + ct, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + ct).decode()


def unseal(s: str):
    enc, mac, _ = _keys()
    raw = base64.urlsafe_b64decode(s.encode())
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    if not hmac.compare_digest(tag, hmac.new(mac, nonce + ct, hashlib.sha256).digest()):
        raise ValueError("ombor: buzilgan yoki boshqa token")
    return json.loads(bytes(a ^ b for a, b in zip(ct, _stream(enc, nonce, len(ct)))))


def _headers() -> dict:
    return {"X-Ombor": _keys()[2], "User-Agent": "MUDIR-ombor"}


def _send(method: str, k: str, body: str | None = None) -> None:
    try:
        with httpx.Client(timeout=15) as c:
            r = c.request(method, f"{_url()}/{k}", content=body, headers=_headers())
        if r.status_code >= 300:
            log.warning("ombor %s %s: %s", method, k, r.status_code)
    except Exception as e:  # noqa
        log.warning("ombor %s %s: %s", method, k, type(e).__name__)


def _bg(fn, *a):
    if settings.vault_sync:
        fn(*a)
    else:
        threading.Thread(target=fn, args=a, daemon=True).start()


def on_set(key: str, value) -> None:
    if enabled() and key.startswith(PREFIX):
        _bg(_send, "PUT", key[len(PREFIX):], seal(value))


def on_del(key: str) -> None:
    if enabled() and key.startswith(PREFIX):
        _bg(_send, "DELETE", key[len(PREFIX):])


async def restore() -> list[str]:
    """Server ishga tushganda: mahalliy bazada yo'q ulanishlarni ombordan qaytaradi. Tiklangan ilovalar ro'yxati."""
    if not enabled():
        return []
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(_url(), headers=_headers())
        items = r.json().get("items") or {} if r.status_code == 200 else {}
    except Exception as e:  # noqa
        log.warning("ombor o'qilmadi: %s", type(e).__name__)
        return []
    done = []
    for k, v in items.items():
        if db.kv_get(PREFIX + k) is not None:
            continue
        try:
            db.kv_set(PREFIX + k, unseal(v), sync=False)
            done.append(k)
        except Exception as e:  # noqa
            log.warning("ombor %s: %s", k, e)
    if done:
        log.info("Ombordan tiklandi: %s", ", ".join(done))
    # omborda hali yo'q mahalliy ulanishlar (masalan, ombor endi yoqilgan bo'lsa) — ularni ham yozib qo'yamiz
    try:
        rows = db.q("SELECT key, value FROM kv WHERE key LIKE 'conn:%'")
        for r in rows:
            k = r["key"][len(PREFIX):]
            if k not in items:
                _bg(_send, "PUT", k, seal(json.loads(r["value"])))
    except Exception as e:  # noqa
        log.warning("ombor yuklash: %s", e)
    log.info("Ombor yoqilgan: %d ta ulanish saqlangan", len(items) + 0)
    return done
