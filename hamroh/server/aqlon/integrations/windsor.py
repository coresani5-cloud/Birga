"""Instagram tahlili Windsor.ai orqali (Meta tokeni shart emas).

Boshliq Windsor.ai da Instagram'ni ulaydi, «API key» ni Sozlamalar → Ulanishlar markazi → Instagram ga qo'yadi.
So'rov: GET https://connectors.windsor.ai/instagram?api_key=…&fields=…&date_preset=last_30d -> {"data": [...]}.
Bitta kalitda bir nechta Instagram akkaunt bo'lishi mumkin — `akkaunt` (username) tanlanadi, qatorlar `account_name` bo'yicha ajratiladi.
Faqat o'qish.
"""
import httpx

from .. import db
from ..config import settings

URL = "https://connectors.windsor.ai/instagram"
PROFILE = ["account_name", "username", "followers_count", "follows_count", "media_count"]
DAILY = ["account_name", "date", "reach", "follower_count"]
TOTALS = ["account_name", "date", "views", "accounts_engaged", "likes", "comments", "saves", "shares", "total_interactions"]
MEDIA = ["account_name", "date", "media_type", "media_caption", "media_permalink", "media_reach", "media_views",
         "media_like_count", "media_comments_count", "media_saved", "media_shares"]


def enabled() -> bool:
    return bool(settings.windsor_key)


def account() -> str:
    return (db.kv_get("conn:windsor") or {}).get("akkaunt") or ""


async def query(fields: list[str], date_preset: str = "last_30d", key: str | None = None) -> list[dict]:
    """Windsor so'rovi; xatoda o'zbekcha RuntimeError."""
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.get(URL, params={"api_key": key or settings.windsor_key, "fields": ",".join(fields),
                                         "date_preset": date_preset})
    except httpx.HTTPError as e:
        raise RuntimeError(f"Windsor.ai ga ulanib bo'lmadi ({type(e).__name__})")
    if r.status_code in (401, 403):
        raise RuntimeError("Windsor.ai kaliti noto'g'ri yoki muddati o'tgan")
    if r.status_code != 200:
        raise RuntimeError(f"Windsor.ai javob bermadi (HTTP {r.status_code})")
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError("Windsor.ai tushunarsiz javob qaytardi")
    if isinstance(j, dict) and (j.get("error") or j.get("detail") or j.get("message")) and "data" not in j:
        msg = str(j.get("error") or j.get("detail") or j.get("message"))
        if "key" in msg.lower() or "auth" in msg.lower():
            raise RuntimeError("Windsor.ai kaliti noto'g'ri yoki muddati o'tgan")
        raise RuntimeError(f"Windsor.ai: {msg[:200]}")
    rows = j.get("data") if isinstance(j, dict) else j
    return rows if isinstance(rows, list) else []


def _mine(rows: list[dict], acc: str) -> list[dict]:
    if not acc:
        return rows
    return [r for r in rows if (r.get("account_name") or r.get("username") or acc) == acc]


def _n(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


async def profiles(key: str | None = None) -> list[dict]:
    rows = await query(PROFILE, "last_7d", key)
    seen, out = set(), []
    for r in rows:
        u = r.get("username") or r.get("account_name")
        if u and u not in seen:
            seen.add(u)
            out.append({"username": u, "obunachilar": int(_n(r.get("followers_count"))),
                        "kuzatadi": int(_n(r.get("follows_count"))), "postlar": int(_n(r.get("media_count")))})
    return out


def pick(profs: list[dict]) -> str:
    """Kompaniya akkauntini tanlash: nomida kompaniya nomi bo'lsa — o'sha, aks holda eng ko'p obunachili."""
    comp = "".join(ch for ch in (settings.company or "").lower() if ch.isalnum())
    for p in profs:
        if comp and comp in p["username"].lower().replace("_", "").replace(".", ""):
            return p["username"]
    return max(profs, key=lambda p: p["obunachilar"])["username"] if profs else ""


async def sync() -> dict:
    if not enabled():
        return {"ok": False, "error": "Windsor.ai ulanmagan"}
    try:
        acc = account()
        prof = next((p for p in await profiles() if not acc or p["username"] == acc), None)
        day = db.today()
        if prof:
            db.ex("INSERT OR REPLACE INTO social_stats VALUES ('instagram','followers',?,?)", (prof["obunachilar"], day))
        for r in _mine(await query(DAILY, "last_30d"), acc):
            if r.get("date") and r.get("reach") is not None:
                db.ex("INSERT OR REPLACE INTO social_stats VALUES ('instagram','reach',?,?)", (_n(r["reach"]), r["date"]))
        return {"ok": True, "manba": "Windsor.ai", "username": acc or (prof or {}).get("username"),
                "followers": (prof or {}).get("obunachilar")}
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}


async def analyze(kunlar: int = 30, akkaunt: str = "") -> dict:
    """Instagram profil tahlili: obunachilar, qamrov, ko'rishlar, faollik, eng yaxshi/yomon postlar, post turlari."""
    if not enabled():
        return {"ok": False, "error": "Instagram Windsor.ai orqali ulanmagan: Sozlamalar → Ulanishlar markazi → Instagram "
                                      "ga Windsor.ai API kalitini qo'ying."}
    kunlar = max(1, min(int(kunlar or 30), 90))
    preset = f"last_{kunlar}d"
    try:
        profs = await profiles()
        acc = akkaunt or account() or pick(profs)
        prof = next((p for p in profs if p["username"] == acc), None)
        daily = _mine(await query(DAILY, preset), acc)
        totals = _mine(await query(TOTALS, preset), acc)
        media = _mine(await query(MEDIA, preset), acc)
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}
    s = lambda rows, k: int(sum(_n(r.get(k)) for r in rows))  # noqa: E731
    posts = []
    for m in media:
        reach = _n(m.get("media_reach"))
        eng = _n(m.get("media_like_count")) + _n(m.get("media_comments_count")) + _n(m.get("media_saved")) + _n(m.get("media_shares"))
        posts.append({"sana": m.get("date"), "turi": m.get("media_type"), "matn": (m.get("media_caption") or "")[:90],
                      "havola": m.get("media_permalink"), "qamrov": int(reach), "korish": int(_n(m.get("media_views"))),
                      "like": int(_n(m.get("media_like_count"))), "izoh": int(_n(m.get("media_comments_count"))),
                      "saqlash": int(_n(m.get("media_saved"))), "ulashish": int(_n(m.get("media_shares"))),
                      "faollik_foiz": round(eng / reach * 100, 1) if reach else None})
    by_type: dict = {}
    for p in posts:
        t = by_type.setdefault(p["turi"] or "?", {"soni": 0, "qamrov": 0})
        t["soni"] += 1; t["qamrov"] += p["qamrov"]
    for t in by_type.values():
        t["ortacha_qamrov"] = round(t.pop("qamrov") / t["soni"]) if t["soni"] else 0
    ranked = sorted(posts, key=lambda p: (p["qamrov"], p["like"]), reverse=True)
    reach_days = sorted(daily, key=lambda r: r.get("date") or "")
    return {"ok": True, "manba": "Windsor.ai (Instagram)", "akkaunt": "@" + acc if acc else None, "davr_kun": kunlar,
            "boshqa_akkauntlar": [p["username"] for p in profs if p["username"] != acc],
            "profil": prof, "yangi_obunachilar": s(daily, "follower_count"),
            "qamrov_jami_kunlik_yigindi": s(daily, "reach"),
            "eng_yaxshi_kun": max(reach_days, key=lambda r: _n(r.get("reach")), default={}).get("date"),
            "korishlar": s(totals, "views"), "faol_akkauntlar": s(totals, "accounts_engaged"),
            "like": s(totals, "likes"), "izohlar": s(totals, "comments"), "saqlashlar": s(totals, "saves"),
            "ulashishlar": s(totals, "shares"), "jami_faollik": s(totals, "total_interactions"),
            "postlar_soni": len(posts), "post_turlari": by_type, "eng_yaxshi_postlar": ranked[:3],
            "eng_past_postlar": ranked[-3:][::-1] if len(ranked) > 3 else [],
            "izoh": "Ma'lumot Windsor.ai orqali Instagram'dan; 1–2 kun kechikishi mumkin. Yangi obunachilar 100 dan kam "
                    "obunachili profilda chiqmaydi."}


async def recent_posts(limit: int = 10) -> dict:
    if not enabled():
        return {"ok": False, "error": "Windsor.ai ulanmagan"}
    try:
        media = _mine(await query(MEDIA, "last_90d"), account() or pick(await profiles()))
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}
    media.sort(key=lambda m: m.get("date") or "", reverse=True)
    return {"ok": True, "manba": "Windsor.ai", "posts": [
        {"timestamp": m.get("date"), "media_type": m.get("media_type"), "caption": (m.get("media_caption") or "")[:120],
         "like_count": m.get("media_like_count"), "comments_count": m.get("media_comments_count"),
         "reach": m.get("media_reach"), "views": m.get("media_views"), "saved": m.get("media_saved"),
         "shares": m.get("media_shares"), "permalink": m.get("media_permalink")} for m in media[:limit]]}
