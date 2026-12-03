"""Instagram Graph API: obunachilar va kunlik qamrov. Token: Meta Business -> Instagram Graph API (long-lived)."""
from __future__ import annotations

import httpx

from .. import db
from ..config import settings
from ..timeutil import bugun_str

GRAPH = "https://graph.facebook.com/v21.0"


def sinxron() -> dict:
    p = {"access_token": settings.ig_token}
    u = httpx.get(f"{GRAPH}/{settings.ig_user}", params={**p, "fields": "followers_count,media_count"}, timeout=30)
    u.raise_for_status()
    ins = httpx.get(f"{GRAPH}/{settings.ig_user}/insights",
                    params={**p, "metric": "reach,accounts_engaged", "period": "day"}, timeout=30)
    qamrov = reak = 0
    if ins.status_code == 200:
        for m in ins.json().get("data", []):
            v = (m.get("values") or [{}])[-1].get("value", 0)
            if m["name"] == "reach":
                qamrov = v
            elif m["name"] == "accounts_engaged":
                reak = v
    db.execute("INSERT INTO ijtimoiy(sana,platforma,obunachilar,qamrov,reaksiyalar) VALUES(?,?,?,?,?) "
               "ON CONFLICT(sana,platforma) DO UPDATE SET obunachilar=excluded.obunachilar, qamrov=excluded.qamrov, "
               "reaksiyalar=excluded.reaksiyalar",
               (bugun_str(), "instagram", u.json().get("followers_count", 0), qamrov, reak))
    return {"ok": True, "manba": "instagram", "yangi": 1}


def telegram_kanal_sinxron(kanal: str) -> dict:
    """Telegram kanal obunachilari soni (bot kanalda admin bo'lishi kerak)."""
    from ..notify import tg
    r = tg("getChatMemberCount", chat_id=kanal) or {}
    if not r.get("ok"):
        return {"ok": False}
    db.execute("INSERT INTO ijtimoiy(sana,platforma,obunachilar) VALUES(?,?,?) ON CONFLICT(sana,platforma) "
               "DO UPDATE SET obunachilar=excluded.obunachilar", (bugun_str(), "telegram", r["result"]))
    return {"ok": True, "obunachilar": r["result"]}
