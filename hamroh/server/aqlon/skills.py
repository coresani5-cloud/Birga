"""HAMROH skillari — GitHub'dagi ochiq (MIT / Apache-2.0) agent skillari: marketing, SMM, ssenariy, rasm/video
promptlari, dizayn, dasturlash. Har bir skill — `skills_data/<bo'lim>/<nom>/SKILL.md` (+ references/*.md).

Agent ularni ikki yo'l bilan ishlatadi:
- `context_for(savol)` — savolga eng mos skill avtomatik topilib, uning qo'llanmasi so'rovga qo'shiladi;
- `skill` asbobi — ro'yxat, qidirish, to'liq o'qish (references fayllari bilan).
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "skills_data"

BOLIM = {"marketing": "Marketing (copywriting, reklama, SEO, narx, launch, email)",
         "smm": "SMM (Instagram, TikTok, YouTube, Reels, hook, caption, kontent reja, AI rasm/video/musiqa vositalari)",
         "flux": "Flux — rasm va video generatsiya (Black Forest Labs rasmiy)",
         "gptimage": "GPT Image — rasm promptlari",
         "rejissyor": "Rejissyor — kadr, kamera, storyboard",
         "qisqafilm": "AI qisqa film ssenariy va promptlari",
         "tadqiqot": "Ijtimoiy tarmoq tadqiqoti (trend, raqobatchi, bloger)",
         "uiux": "UI/UX dizayn tizimlari",
         "anthropic": "Anthropic rasmiy: dizayn, frontend, hujjatlar, MCP, API",
         "hamroh": "HAMROH o'z skillari",
         "kundalik": "Kundalik yordamchi: brifing, brauzer/kompyuter boshqaruvi, hujjat, tadbir, moliya, xarid, plaginlar"}

# o'zbekcha / ruscha so'zlar -> skill nomi va tavsifidagi inglizcha so'zlar
SINONIM = {
    "xavfsizlik": "security vulnerability audit", "xavfsizligi": "security vulnerability audit", "xavfsizligini": "security vulnerability audit", "zaiflik": "vulnerability security", "buzish": "security exploit vulnerability",
    "kontekst": "context", "reklama": "ads ad campaign advertising", "drama": "drama short", "serial": "drama series short",
    "rasm": "image prompt picture photo visual", "chiz": "image art illustration", "surat": "image photo", "rassom": "image art prompt",
    "logotip": "logo brand ideogram", "logo": "logo brand ideogram", "poster": "poster design canvas", "banner": "banner design ad",
    "dizayn": "design", "muqova": "thumbnail cover", "prevyu": "thumbnail",
    "video": "video", "rolik": "video reels short", "kino": "film cinematic director", "film": "film cinematic shortfilm",
    "kadr": "shot camera storyboard director", "rejissyor": "director camera shot", "kamera": "camera shot cinematic",
    "ssenariy": "script scripting screenplay storyboard", "senariy": "script scripting screenplay storyboard",
    "stsenariy": "script screenplay", "сценарий": "script screenplay", "skript": "script",
    "hikoya": "storytelling story narrative", "syujet": "story narrative plot",
    "reels": "reels script short-form instagram", "rils": "reels short-form", "shorts": "shorts youtube short-form",
    "tiktok": "tiktok", "instagram": "instagram", "insta": "instagram", "youtube": "youtube", "telegram": "newsletter channel",
    "linkedin": "linkedin", "facebook": "facebook", "pinterest": "pinterest", "threads": "threads",
    "post": "caption post", "caption": "caption", "izoh": "caption", "karusel": "carousel", "hook": "hook",
    "xeshteg": "hashtag", "heshteg": "hashtag", "hashtag": "hashtag",
    "reklama": "ads ad creative advertising", "таргет": "ads targeting", "target": "ads targeting",
    "marketing": "marketing", "smm": "social media content", "kontent": "content", "reja": "plan calendar strategy",
    "kalendar": "calendar", "strategiya": "strategy", "brend": "brand", "auditoriya": "audience customer research",
    "sotuv": "sales copywriting conversion offer", "sotish": "sales copywriting offer", "matn": "copywriting copy",
    "kopirayting": "copywriting", "taklif": "offer", "narx": "pricing price", "chegirma": "offer pricing promo",
    "email": "email newsletter", "pochta": "email", "seo": "seo search", "qidiruv": "seo search",
    "trend": "trend trending viral", "viral": "viral", "raqobatchi": "competitor", "raqib": "competitor",
    "bloger": "influencer creator", "influenser": "influencer", "hamkorlik": "collab partnership influencer",
    "launch": "launch", "ishga": "launch", "kurs": "launch offer course", "voronka": "funnel lead conversion",
    "konversiya": "conversion cro", "lid": "lead", "statistika": "analytics metrics", "tahlil": "analytics analysis audit",
    "musiqa": "music suno sound", "qo'shiq": "music suno song", "ovoz": "voiceover voice audio",
    "diktor": "voiceover narration", "subtitr": "captions subtitles", "montaj": "edit capcut descript clipping",
    "sayt": "website frontend landing web", "landing": "landing page", "dastur": "code programming app",
    "kod": "code programming", "ilova": "app frontend", "interfeys": "ui ux interface", "ui": "ui ux", "ux": "ux ui",
    "api": "api", "mcp": "mcp", "test": "testing", "taqdimot": "presentation pptx slides", "slayd": "slides pptx",
    "prezentatsiya": "presentation pptx", "excel": "xlsx spreadsheet", "jadval": "xlsx spreadsheet", "word": "docx",
    "hujjat": "docx document", "pdf": "pdf", "yangilik": "news trend", "yangiliklar": "news trend",
    "mahsulot": "product", "jonli": "livestream live", "efir": "livestream live", "podkast": "podcast",
    "mem": "meme culture", "fikr": "opinion contrarian", "obzor": "review listicle", "infografika": "infographic data viz",
}

# aniq niyat -> eng to'g'ri skill (qidiruvda ustun turadi)
BOOST = {"logo": "logo-dizayn", "logotip": "logo-dizayn", "logoni": "logo-dizayn", "brend": "logo-dizayn",
         "chiz": "rasm-yasash", "chizib": "rasm-yasash", "rasm": "rasm-yasash", "afisha": "rasm-yasash",
         "banner": "rasm-yasash", "fonini": "rasm-tahrirlash", "tahrirla": "rasm-tahrirlash", "tahrirlab": "rasm-tahrirlash",
         "brifing": "ertalabki-brifing", "ertalabki": "ertalabki-brifing", "plagin": "plaginlar-ishlatish",
         "plaginlar": "plaginlar-ishlatish", "notion": "plaginlar-ishlatish", "zapier": "plaginlar-ishlatish",
         "canva": "plaginlar-ishlatish", "figma": "plaginlar-ishlatish", "kalendar": "plaginlar-ishlatish",
         "obuna": "obuna-bekor-qilish", "obunalar": "obuna-bekor-qilish", "kredit": "moliya-kalkulyator",
         "ipoteka": "moliya-kalkulyator", "foiz": "moliya-kalkulyator", "omonat": "moliya-kalkulyator",
         "to'y": "tadbir-rejalash", "tadbir": "tadbir-rejalash", "menyu": "oziq-ovqat-va-xarid", "shikoyat": "qaytarish-va-shikoyat",
         "qaytarish": "qaytarish-va-shikoyat", "o'rgat": "organish-yordamchisi", "kodimni": "kod-tekshiruvi",
         "loyihamni": "loyiha-xavfsizlik-auditi", "loyihamda": "loyiha-xavfsizlik-auditi",
         "serverimni": "loyiha-xavfsizlik-auditi", "serverimda": "loyiha-xavfsizlik-auditi",
         "auditi": "loyiha-xavfsizlik-auditi", "audit": "loyiha-xavfsizlik-auditi",
         "zaifliklarni": "loyiha-xavfsizlik-auditi", "zaiflik": "loyiha-xavfsizlik-auditi",
         "kirishga": "veb-kirish-sinovi", "sinab": "veb-kirish-sinovi", "sinovdan": "veb-kirish-sinovi",
         "animatsion": "lemo-opuscar-film", "remotion": "video-montaj-setup",
         "github": "github-boshqaruv", "repo": "github-boshqaruv", "repolar": "github-boshqaruv",
         "uslubimda": "gemini-kombinatsiya", "gemini": "gemini-kombinatsiya", "youtube": "gemini-kombinatsiya",
         "ommalashdi": "gemini-kombinatsiya", "uchdi": "gemini-kombinatsiya", "podkast": "gemini-kombinatsiya",
         "hook": "hook-writer", "muqova": "thumbnail-design", "prevyu": "thumbnail-design", "thumbnail": "thumbnail-design",
         "sotuvchi": "copywriting", "kopirayting": "copywriting", "copywriting": "copywriting",
         "ssenariy": "ssenariy-ustasi", "senariy": "ssenariy-ustasi", "сценарий": "ssenariy-ustasi", "stsenariy": "ssenariy-ustasi",
         "rasm": "ai-rassom", "surat": "ai-rassom", "chiz": "ai-rassom", "rassom": "ai-rassom", "logotip": "ideogram", "logo": "ideogram",
         "karusel": "carousel-writer", "caption": "caption-writer", "xeshteg": "hashtag-strategy", "heshteg": "hashtag-strategy",
         "film": "shortfilm-prompt", "kino": "director", "rejissyor": "director", "kadr": "director",
         "hikoya": "storytelling-and-narrative", "reels": "reels-script", "rils": "reels-script", "tiktok": "tiktok-script",
         "musiqa": "suno", "qo'shiq": "suno", "narx": "pricing", "trend": "trend-jacking", "viral": "viral-reverse-engineering",
         "raqobatchi": "competitor-analysis", "raqib": "competitor-analysis", "bloger": "ugc-and-influencer",
         "email": "emails", "seo": "seo-audit", "sayt": "frontend-design", "landing": "frontend-design", "skrinshot": "ilova-yasash-skrinshot", "drama": "short-drama", "serial": "short-drama",
         "taqdimot": "pptx", "slayd": "pptx", "prezentatsiya": "pptx", "excel": "xlsx", "poster": "canvas-design",
         "reklama": "ad-creative", "kontent": "content-strategy", "reja": "content-calendar", "yangilik": "yangiliklar"}

STOP = set("the a an and or for to of in on with your you is are be by as at from this that use when user wants it how "
           "any into not do does can skill skills etc".split())


def _front(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        mm = re.match(r"^(name|description):\s*(.*)$", line)
        if mm:
            meta[mm.group(1)] = mm.group(2).strip().strip("\"'")
    return meta, text[m.end():]


def _words(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-zа-яё0-9'ʼ‘’-]+", s.lower().replace("ʻ", "'").replace("’", "'")) if len(w) > 1]


@lru_cache(maxsize=1)
def index() -> dict:
    """{nom: {"nom", "bolim", "tavsif", "yol", "fayllar"}} — nom takrorlansa `bolim/nom`."""
    out: dict = {}
    if not ROOT.exists():
        return out
    for f in sorted(ROOT.glob("*/*/SKILL.md")):
        meta, _ = _front(f.read_text(encoding="utf-8", errors="ignore"))
        bolim, nom = f.parent.parent.name, f.parent.name
        key = nom if nom not in out else f"{bolim}/{nom}"
        refs = sorted(str(p.relative_to(f.parent)) for p in f.parent.rglob("*.md") if p.name != "SKILL.md")
        out[key] = {"nom": key, "bolim": bolim, "tavsif": (meta.get("description") or "")[:600], "yol": f, "fayllar": refs}
    return out


@lru_cache(maxsize=1)
def _terms() -> dict:
    t = {}
    for k, s in index().items():
        name = set(_words(k.replace("-", " ").replace("/", " ")))
        desc = [w for w in _words(s["tavsif"]) if w not in STOP]
        t[k] = (name, set(desc))
    return t


def search(query: str, k: int = 5) -> list[tuple[float, str]]:
    q = []
    for w in _words(query):
        q.append(w)
        for key, v in SINONIM.items():
            if w == key or (len(key) > 3 and w.startswith(key)):
                q += v.split()
    boost = {BOOST[key] for w in _words(query) for key in BOOST if w == key or (len(key) > 3 and w.startswith(key))}
    q = [w for w in dict.fromkeys(q) if w not in STOP]
    if not q:
        return []
    res = []
    for key, (name, desc) in _terms().items():
        nh, dh = sum(1 for w in q if w in name), sum(1 for w in q if w in desc)
        if nh or dh:
            res.append((3.0 * nh + 2.0 * dh / (1 + 0.03 * len(desc)) + 0.5 * (nh > 1) + 4.0 * (key in boost), key))
    res.sort(reverse=True)
    return res[:k]


def read(nom: str, fayl: str | None = None, max_chars: int = 30000) -> dict:
    s = index().get(nom) or next((v for kk, v in index().items() if kk.endswith("/" + nom)), None)
    if not s:
        alt = [k for _, k in search(nom, 5)]
        return {"ok": False, "error": f"'{nom}' skill topilmadi", "oxshashlari": alt}
    if fayl:
        p = (s["yol"].parent / fayl).resolve()
        if s["yol"].parent.resolve() not in p.parents or not p.exists():
            return {"ok": False, "error": "Fayl topilmadi", "fayllar": s["fayllar"]}
        body = p.read_text(encoding="utf-8", errors="ignore")
    else:
        _, body = _front(s["yol"].read_text(encoding="utf-8", errors="ignore"))
    cut = len(body) > max_chars
    return {"ok": True, "nom": s["nom"], "bolim": BOLIM.get(s["bolim"], s["bolim"]), "matn": body[:max_chars],
            **({"qisqartirildi": True} if cut else {}), "qoshimcha_fayllar": s["fayllar"][:40]}


def catalog() -> dict:
    by: dict = {}
    for k, s in index().items():
        by.setdefault(s["bolim"], []).append(k)
    return {"jami": len(index()), "bolimlar": {BOLIM.get(b, b): v for b, v in by.items()}}


def context_for(text: str, max_chars: int = 7000) -> str:
    """Savolga aniq mos skill bo'lsa — uning qo'llanmasi (qisqartirilgan). Oddiy suhbatda bo'sh."""
    if not text or len(text) < 12:
        return ""
    hits = search(text, 3)
    if not hits or hits[0][0] < 1.2:
        return ""
    top = read(hits[0][1], max_chars=max_chars)
    if not top.get("ok"):
        return ""
    other = ", ".join(k for _, k in hits[1:])
    return (f"\n\n[SKILL qo'llanmasi — «{top['nom']}» ({top['bolim']}). Shu ish bo'yicha mutaxassis usullari: ularga "
            f"tayanib ish sifatini oshir, lekin javobni egasining tilida (o'zbekcha) va uning maqsadiga moslab ber. "
            f"Batafsil kerak bo'lsa `skill` asbobi bilan o'qi"
            f"{' (yana mos: ' + other + ')' if other else ''}"
            f"{'; qo‘shimcha fayllar: ' + ', '.join(top['qoshimcha_fayllar'][:8]) if top['qoshimcha_fayllar'] else ''}.]\n"
            f"{top['matn']}\n[/SKILL]")
