"""Telegram orqali xabar yuborish (Bot API). Token bo'lmasa — jim o'tkazib yuboradi (demo)."""
from __future__ import annotations

import json
import logging

import httpx

from .config import settings

log = logging.getLogger("aqlon.notify")
API = "https://api.telegram.org/bot{token}/{method}"


def tg(method: str, **params) -> dict | None:
    if not settings.tg_token:
        return None
    try:
        r = httpx.post(API.format(token=settings.tg_token, method=method), json=params, timeout=40)
        data = r.json()
        if not data.get("ok"):
            log.warning("Telegram %s xato: %s", method, data.get("description"))
        return data
    except Exception as e:  # tarmoq xatosi serverni to'xtatmasin
        log.warning("Telegram %s ulanmadi: %s", method, e)
        return None


def yubor(chat_id: str | int, matn: str, tugmalar: list[list[dict]] | None = None) -> bool:
    if not chat_id:
        return False
    params = {"chat_id": chat_id, "text": matn[:4000], "disable_web_page_preview": True}
    if tugmalar:
        params["reply_markup"] = json.dumps({"inline_keyboard": tugmalar})
    r = tg("sendMessage", **params)
    return bool(r and r.get("ok"))


def boshliqqa(matn: str, tugmalar: list[list[dict]] | None = None) -> bool:
    return yubor(settings.tg_boss, matn, tugmalar)
