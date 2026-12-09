"""Jarayon lentasi: agent ishlayotganda har qadam (fikr, asbob, havola, rasm/video) ilovada jonli ko'rinadi.

emit() — xotirada, sessiya bo'yicha; ilova GET /api/lenta?session=&after= bilan har soniyada so'raydi.
Claude'dagi «Ran 3 commands…» ro'yxatiga o'xshash: qadamlar, skrinshotlar va bosiladigan havolalar."""
import time
from collections import deque

MAX = 200
_feeds: dict[str, dict] = {}

LABELS = {
    "dastur_yasash": "💻 Dasturchi ishlayapti", "qidiruv": "🔎 Internetdan qidiryapman", "web_qidiruv": "🔎 Internetdan qidiryapman",
    "chuqur_tadqiqot": "📚 Chuqur tadqiqot", "jamoa": "👥 Mutaxassislar jamoasi", "autopilot": "🛫 AutoPilot",
    "ish_jarayoni": "🔁 Ish jarayoni", "rasm_yasash": "🎨 Rasm chizyapman", "video_yasash": "🎬 Video yasayapman",
    "ovoz_yasash": "🔊 Ovoz yasayapman", "telefon": "📱 Telefonda amal", "kompyuter": "💻 Noutbukda amal",
    "github": "🐙 GitHub", "gemini_media": "✨ Gemini", "fayl_tahlil": "📄 Faylni tahlil qilyapman",
    "skill": "🧠 Skill o'qiyapman", "xotira_qidir": "🗂 Xotiradan qidiryapman", "eslab_qol": "🗂 Eslab qolyapman",
    "ishlar": "✅ Ishlar ro'yxati", "xarajat": "💰 Kirim-chiqim", "ob_havo": "🌤 Ob-havo", "kun_rejasi": "🗓 Kun rejasi",
    "telegram_shaxsiy": "✈️ Shaxsiy Telegram", "telegram_post": "✈️ Telegram post", "yangiliklar": "📰 Yangiliklar",
    "favqulodda": "🚨 Favqulodda rejim", "youtube": "▶️ YouTube",
}
LINK_KEYS = ("havola", "link", "url", "demo_havola", "demo", "html_url", "manzil")


def _session(session: str | None) -> str:
    if session:
        return session
    try:
        from .agent.tools import SESSION
        return SESSION.get() or "boss"
    except Exception:  # noqa
        return "boss"


def emit(kind: str, text: str = "", session: str | None = None, url: str | None = None, fayl_id: int | None = None,
         mime: str | None = None, nom: str | None = None) -> dict:
    s = _session(session)
    f = _feeds.setdefault(s, {"seq": 0, "items": deque(maxlen=MAX)})
    f["seq"] += 1
    it = {"seq": f["seq"], "t": round(time.time(), 1), "tur": kind, "matn": (text or "")[:600]}
    if url:
        it["url"] = url
    if fayl_id:
        it.update(fayl_id=fayl_id, mime=mime or "", nom=nom or "")
    f["items"].append(it)
    return it


def since(session: str, after: int = -1) -> dict:
    f = _feeds.get(session) or {"seq": 0, "items": []}
    if after < 0:
        return {"seq": f["seq"], "items": []}
    return {"seq": f["seq"], "items": [i for i in f["items"] if i["seq"] > after]}


def label(name: str, inp: dict | None) -> str:
    base = LABELS.get(name) or f"⚙️ {name.replace('_', ' ')}"
    detail = ""
    for k in ("amal", "topshiriq", "savol", "sorov", "mavzu", "matn", "text", "query", "repo", "nom"):
        v = (inp or {}).get(k)
        if isinstance(v, str) and v.strip():
            detail = v.strip().replace("\n", " ")
            break
    return f"{base}: {detail[:140]}" if detail else base


def links(out, limit: int = 5) -> list[tuple[str, str]]:
    """Asbob natijasidan havolalarni topadi: (nom, url)."""
    found: list[tuple[str, str]] = []

    def walk(o, depth=0):
        if len(found) >= limit or depth > 3:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and v.startswith(("http://", "https://")) and (k in LINK_KEYS or k.endswith("url")):
                    if v not in [u for _, u in found]:
                        found.append((o.get("nom") or o.get("title") or k, v))
                elif isinstance(v, (dict, list)):
                    walk(v, depth + 1)
        elif isinstance(o, list):
            for x in o[:10]:
                walk(x, depth + 1)
    walk(out)
    return found[:limit]


def tool_done(name: str, out, ms: int):
    ok = not (isinstance(out, dict) and out.get("ok") is False)
    sec = f" · {ms / 1000:.1f}s" if ms >= 1000 else ""
    if not ok:
        emit("xato", f"{LABELS.get(name, name)} — {str((out or {}).get('error') or 'xato')[:200]}")
        return
    emit("tayyor", f"{LABELS.get(name, name)} — bajarildi{sec}")
    for nom, u in links(out):
        emit("havola", str(nom)[:80], url=u)
