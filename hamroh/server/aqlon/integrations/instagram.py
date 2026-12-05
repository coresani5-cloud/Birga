"""Instagram Graph API (Business/Creator akkaunt) — statistika va postlar tahlili.

Kerak: Meta Developer'da ilova, instagram_business_basic + instagram_business_manage_insights ruxsatlari,
uzoq muddatli access token. Eslatma: ba'zi metrikalar 100 dan kam obunachida chiqmaydi,
ma'lumot 48 soatgacha kechikishi mumkin.
"""
import httpx

from .. import db
from ..config import settings


def meta_enabled() -> bool:
    return bool(settings.ig_user_id and settings.ig_token)


def enabled() -> bool:
    from . import windsor
    return meta_enabled() or windsor.enabled()


def _base():
    return f"https://graph.instagram.com/{settings.ig_version}"


async def _get(path: str, **params):
    params["access_token"] = settings.ig_token
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{_base()}/{path}", params=params)
        r.raise_for_status()
        return r.json()


async def sync() -> dict:
    if not meta_enabled():
        from . import windsor
        return await windsor.sync()
    if not enabled():
        return {"ok": False, "error": "Instagram sozlanmagan"}
    try:
        prof = await _get(settings.ig_user_id, fields="followers_count,media_count,username")
        day = db.today()
        db.ex("INSERT OR REPLACE INTO social_stats VALUES ('instagram','followers',?,?)", (prof["followers_count"], day))
        ins = await _get(f"{settings.ig_user_id}/insights", metric="reach,profile_views,accounts_engaged,total_interactions",
                         period="day", metric_type="total_value")
        for m in ins.get("data", []):
            v = (m.get("total_value") or {}).get("value")
            if v is None and m.get("values"):
                v = m["values"][-1]["value"]
            if v is not None:
                db.ex("INSERT OR REPLACE INTO social_stats VALUES ('instagram',?,?,?)", (m["name"], v, day))
        return {"ok": True, "username": prof.get("username"), "followers": prof["followers_count"]}
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Instagram xatosi: {e}"}


async def recent_posts(limit: int = 10) -> dict:
    if not meta_enabled():
        from . import windsor
        if windsor.enabled():
            return await windsor.recent_posts(limit)
    if not enabled():
        return {"ok": False, "error": "Instagram ulanmagan: Sozlamalar → Ulanishlar markazi → Instagram ga Windsor.ai API kalitini qo'ying."}
    try:
        media = await _get(f"{settings.ig_user_id}/media",
                           fields="id,caption,media_type,timestamp,like_count,comments_count,permalink", limit=limit)
        posts = []
        for m in media.get("data", []):
            item = {k: m.get(k) for k in ("caption", "media_type", "timestamp", "like_count", "comments_count", "permalink")}
            item["caption"] = (item["caption"] or "")[:120]
            try:
                ins = await _get(f"{m['id']}/insights", metric="reach,saved,shares,views")
                for x in ins.get("data", []):
                    item[x["name"]] = x["values"][0]["value"] if x.get("values") else None
            except Exception:
                pass
            posts.append(item)
        return {"ok": True, "posts": posts}
    except Exception as e:  # noqa
        return {"ok": False, "error": str(e)}
