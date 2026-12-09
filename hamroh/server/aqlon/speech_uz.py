"""O'zbekcha talaffuz uchun matnni tayyorlash (TTS dan oldin).

Ovoz dvigatellari (Edge, ElevenLabs, brauzer) raqam va qisqartmalarni ko'pincha noto'g'ri o'qiydi:
"0" -> "o", "mln" -> "m-l-n", "2026-12-04" -> raqamma-raqam. Bu modul ularni so'zga aylantiradi:

    12 450 000 so'm  -> o'n ikki million to'rt yuz ellik ming so'm
    12,4 mln         -> o'n ikki butun o'ndan to'rt million
    15%              -> o'n besh foiz
    2026-12-04       -> ikki ming yigirma oltinchi yil to'rtinchi dekabr
    09:30            -> to'qqiz o'ttiz
    4-dekabr         -> to'rtinchi dekabr
    10–20            -> o'ndan yigirmagacha
    $120             -> yuz yigirma dollar
"""
import re

ONES = ["nol", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz"]
TENS = ["", "o'n", "yigirma", "o'ttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "to'qson"]
SCALES = [(10 ** 12, "trillion"), (10 ** 9, "milliard"), (10 ** 6, "million"), (1000, "ming")]
MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]


def _under_1000(n: int) -> str:
    h, r = divmod(n, 100)
    t, o = divmod(r, 10)
    w = []
    if h:
        w += ([ONES[h]] if h > 1 else []) + ["yuz"]
    if t:
        w.append(TENS[t])
    if o:
        w.append(ONES[o])
    return " ".join(w)


def num(n: int) -> str:
    """Butun son -> o'zbekcha so'z (manfiy ham)."""
    if n < 0:
        return "minus " + num(-n)
    if n == 0:
        return "nol"
    w = []
    for v, name in SCALES:
        if n >= v:
            q, n = divmod(n, v)
            w.append(name if (q == 1 and v == 1000) else f"{num(q)} {name}")
    if n:
        w.append(_under_1000(n))
    return " ".join(w)


def ordinal(n: int) -> str:
    """4 -> to'rtinchi, 2 -> ikkinchi, 50 -> elliginchi."""
    w = num(n)
    if w.endswith("ellik"):
        return w[:-1] + "ginchi"
    return w + ("nchi" if w[-1] in "aeiou" else "inchi")


def _digits(s: str) -> str:
    return " ".join(ONES[int(c)] for c in s)


def decimal(i: str, f: str) -> str:
    """12,4 -> o'n ikki butun o'ndan to'rt; 3,25 -> uch butun yuzdan yigirma besh."""
    f = f.rstrip("0") or "0"
    base = {1: "o'ndan", 2: "yuzdan", 3: "mingdan"}.get(len(f))
    whole = num(int(i))
    if f == "0":
        return whole
    return f"{whole} butun {base} {num(int(f))}" if base else f"{whole} butun {_digits(f)}"


def _int_word(s: str) -> str:
    s = s.replace(" ", "").replace(" ", "").replace(" ", "")
    if len(s) > 1 and s.startswith("0"):          # 007, 05 — raqamma-raqam
        return _digits(s)
    return num(int(s))


def _with_suffix(word: str, suf: str) -> str:
    """o'n + dan -> o'ndan; yigirma + gacha -> yigirmagacha."""
    return word + suf


ABBR = [  # (andoza, almashtirish) — so'z chegarasida
    (r"\bmlrd\.?", "milliard"), (r"\bmln\.?", "million"), (r"\btrln\.?", "trillion"), (r"\bmld\.?", "milliard"),
    (r"\bming\.", "ming"), (r"\bdaq\.?(?=\s|$|[,;:!?)])", "daqiqa"), (r"\bsek\.?(?=\s|$|[,;:!?)])", "soniya"),
    (r"\bkg\b", "kilogramm"), (r"\bkm\b", "kilometr"), (r"\bmm\b", "millimetr"), (r"\bsm\b", "santimetr"),
    (r"\bm²|\bm2\b|\bkv\.?\s?m\b", "kvadrat metr"), (r"\bm³|\bm3\b", "kub metr"),
    (r"\bva h\.k\.?", "va hokazo"), (r"\bh\.k\.?", "hokazo"), (r"\bt\.b\.?(?=\s|$)", "va boshqalar"),
    (r"\bUZS\b", "so'm"), (r"\bUSD\b", "dollar"), (r"\bEUR\b", "yevro"), (r"\bRUB\b", "rubl"),
    (r"№\s?", "raqam "), (r"\b1C\b", "bir es"),
]
CUR = {"$": "dollar", "€": "yevro", "₽": "rubl", "£": "funt"}
NUMRE = r"\d{1,3}(?:[   ]\d{3})+|\d+"     # 12 450 000 yoki 12450000


def normalize(text: str) -> str:
    t = text or ""
    # gap oxiridagi qisqartma nuqtasini saqlash: "11 daq. Ertaga" -> "11 daq . Ertaga" (keyin tozalanadi)
    t = re.sub(r"\b(mlrd|mln|trln|mld|daq|sek|ming|h\.k)\.(?=\s+[A-ZÀ-ÖØ-Þ]|\s*$)", r"\1 .", t)
    for a, b in ABBR:
        t = re.sub(a, b, t)
    # telefon: +998 90 123 45 67 — guruhlab o'qiladi
    t = re.sub(r"\+?998[\s-]?\(?(\d{2})\)?[\s-]?(\d{3})[\s-]?(\d{2})[\s-]?(\d{2})\b",
               lambda m: "plyus to'qqiz yuz to'qson sakkiz, " + ", ".join(_int_word(g) for g in m.groups()), t)
    # sana: 2026-12-04 yoki 04.12.2026
    def _date(y, m, d):
        if not (1 <= int(m) <= 12 and 1 <= int(d) <= 31):
            return None
        return f"{ordinal(int(y))} yil {ordinal(int(d))} {MONTHS[int(m) - 1]}"
    t = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: _date(*m.groups()) or m.group(0), t)
    t = re.sub(r"\b(\d{2})\.(\d{2})\.(\d{4})\b", lambda m: _date(m[3], m[2], m[1]) or m.group(0), t)
    t = re.sub(r"\b(\d{4})-(\d{2})\b(?!\d)", lambda m: f"{ordinal(int(m[1]))} yil {MONTHS[int(m[2]) - 1]}"
               if 1 <= int(m[2]) <= 12 else m.group(0), t)
    # vaqt: 09:30
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b",
               lambda m: num(int(m[1])) + ("" if m[2] == "00" else " " + (_digits(m[2]) if m[2][0] == "0" else num(int(m[2])))), t)
    # valyuta belgisi: $120 / 120$
    t = re.sub(rf"([$€₽£])\s?((?:{NUMRE})(?:[,.]\d+)?)", lambda m: f"{m[2]} {CUR[m[1]]}", t)
    t = re.sub(r"(\d)\s?([$€₽£])", lambda m: f"{m[1]} {CUR[m[2]]}", t)
    # 1,250,000 (inglizcha ming ajratgich)
    t = re.sub(r"\b\d{1,3}(?:,\d{3}){2,}\b", lambda m: m.group(0).replace(",", ""), t)
    # oraliq: 10–20 (foiz bo'lsa ham)
    t = re.sub(rf"(?<![\d,.])({NUMRE})\s?[–—-]\s?({NUMRE})(?![\d,.])(\s?%)?",
               lambda m: f"{_with_suffix(_int_word(m[1]), 'dan')} {_with_suffix(_int_word(m[2]), 'gacha')}" + (" foiz" if m[3] else ""), t)
    # o'nli kasr: 12,4 / 12.4 (foiz bilan ham)
    t = re.sub(rf"(?<![\d,.])(-?)({NUMRE})[,.](\d+)(?![\d,.])(\s?%)?",
               lambda m: ("minus " if m[1] else "") + decimal(m[2].replace(" ", "").replace("\u00a0", "").replace("\u202f", ""), m[3]) + (" foiz" if m[4] else ""), t)
    # tartib son: 4-dekabr, 2-chorak, 1-o'rin
    t = re.sub(r"\b(\d+)-(?=[A-Za-zʻ'’])", lambda m: ordinal(int(m[1])) + " ", t)
    # manfiy son: " -5"
    t = re.sub(r"(?:(?<=\s)|^)-(\d+)\b", lambda m: "minus " + _int_word(m[1]), t)
    # qolgan butun sonlar (foiz bilan): 12 450 000, 15%
    t = re.sub(rf"(?<![\d])({NUMRE})(?![\d])(\s?%)?", lambda m: _int_word(m[1]) + (" foiz" if m[2] else ""), t)
    t = t.replace("%", " foiz").replace("=", " teng ").replace("+", " plyus ").replace("&", " va ")
    t = re.sub(r"\s+([.,!?])", r"\1", t)
    return re.sub(r"\s{2,}", " ", t).strip()


# ------------------------------------------------------------------ jonli, odamga xos nutq
OPEN_DATA = ["Xo'sh,", "Hmm,", "Qarab chiqdim,", "Demak,"]        # ma'lumotli javob boshida
OPEN_TALK = ["Hmm,", "Aa,", "Xo'sh,", "Bilasizmi,", "Mm,"]          # oddiy suhbatda
THINK = ["aa...", "hmm...", "xo'sh..."]                            # uzun javobda bir marta o'ylanish


def humanize(text: str) -> str:
    """Ovoz uchun tabiiylik: ba'zan o'ylanish so'zi, gaplar orasida pauza.
    Bir xil matn uchun natija bir xil (tasodif matndan olinadi) — takrorlansa ham sakramaydi."""
    import random
    t = (text or "").strip()
    if len(t) < 25:
        return t
    rnd = random.Random(sum(ord(c) for c in t) * 31 + len(t))
    t = re.sub(r"\s*[;:]\s+", ", ", t)                              # ; va : -> qisqa pauza
    low = t[:14].lower()
    already = low.startswith(("hmm", "aa", "xo'sh", "mm", "demak", "kechirasiz", "salom", "assalom", "ha,", "yo'q"))
    if not already and rnd.random() < 0.45:
        data = bool(re.search(r"\d|million|ming|foiz|so'm|kishi|ta ", t[:120]))
        w = rnd.choice(OPEN_DATA if data else OPEN_TALK)
        t = f"{w} {t[0].lower() + t[1:] if t[:2] != t[:2].upper() else t}"
    parts = re.split(r"(?<=[.!?])\s+", t)
    if len(parts) >= 3 and rnd.random() < 0.35:                    # uzun javob o'rtasida bir marta o'ylanib oladi
        i = rnd.randint(1, len(parts) - 2)
        parts[i] = rnd.choice(THINK) + " " + parts[i][0].lower() + parts[i][1:]
    return " ".join(parts)


def chunks(text: str, limit: int = 220) -> list[str]:
    """Gaplarni ~220 belgilik bo'laklarga yig'adi (har bo'lak alohida ohangda o'qiladi)."""
    out, cur = [], ""
    for s in re.split(r"(?<=[.!?…])\s+", text):
        if cur and len(cur) + len(s) + 1 > limit:
            out.append(cur); cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        out.append(cur)
    return out


# ------------------------------------------------------------------ aralash til: inglizcha so'zlar inglizcha o'qilsin
EN_WORDS = {
    "the", "and", "for", "with", "you", "your", "this", "that", "from", "about", "not", "are", "is", "of", "to", "in",
    "on", "by", "or", "all", "new", "pro", "free", "update", "design", "online", "offline", "email", "e-mail", "ok",
    "okay", "cloud", "server", "code", "deploy", "github", "gitlab", "youtube", "google", "chrome", "windows", "android",
    "iphone", "ipad", "macbook", "facebook", "whatsapp", "tiktok", "chatgpt", "claude", "gemini", "openai", "anthropic",
    "landing", "page", "dashboard", "frontend", "backend", "react", "python", "javascript", "typescript", "api", "ai",
    "prompt", "workflow", "autopilot", "smart", "memory", "research", "voice", "clone", "live", "vision", "file",
    "intelligence", "emergency", "mode", "self", "check", "team", "repo", "repository", "commit", "push", "pull",
    "request", "branch", "merge", "issue", "token", "login", "password", "link", "web", "website", "browser", "app",
    "apps", "software", "hardware", "laptop", "notebook", "screenshot", "demo", "feedback", "content", "creator",
    "marketing", "brand", "story", "stories", "reels", "post", "like", "likes", "views", "followers", "hashtag",
    "trend", "trending", "viral", "hook", "call", "action", "skill", "skills", "nano", "banana", "flash", "lite",
    "elevenlabs", "render", "cloudflare", "vercel", "supabase", "figma", "canva", "notion", "slack", "zoom", "teams",
    "microsoft", "apple", "samsung", "xiaomi", "netflix", "spotify", "telegram", "bot", "chatbot", "agent", "agents",
    "office", "excel", "word", "powerpoint", "pdf", "wifi", "bluetooth", "usb", "update", "upgrade", "download",
    "upload", "start", "stop", "play", "pause", "next", "back", "home", "settings", "manager", "developer", "designer",
}
UZ_KEEP = {"telegram", "agent", "agentlar", "bot", "pdf", "excel", "word", "office", "android", "instagram", "internet",
           "server", "kod", "demo", "fayl", "start", "zoom", "teams", "noutbuk", "pleer", "kofe",
           "teatr", "ideal", "koordinator", "kooperativ", "real", "reyting", "video", "audio", "foto", "radio", "taomnoma"}   # o'zbekcha ham shunday o'qiladi
_EN_PAT = re.compile(r"w|th|ee|ea|ou|ck|ph|tion|ight|(?<!s)c(?!h)|[^aeiouy']y$")
_UZ_SUF = re.compile(r"(lar|ning|ni|da|dagi|ga|dan|im|ing|imiz|ingiz|ini|i|si)+$")


def is_english(word: str) -> bool:
    w = word.strip(".,!?;:()\"«»")
    if not w or not re.fullmatch(r"[A-Za-z][A-Za-z\-]*", w):
        return False                                   # o'zbekcha (o', g', ʻ), kirill, raqam — inglizcha emas
    lw = w.lower()
    if lw in UZ_KEEP or _UZ_SUF.sub("", lw) in UZ_KEEP:
        return False
    if lw in EN_WORDS:
        return True
    if re.search(r"[a-z][A-Z]", w):                    # GitHub, YouTube, ChatGPT, iPhone
        return True
    return len(lw) >= 3 and bool(_EN_PAT.search(lw))


def lang_runs(text: str) -> list[tuple[str, str]]:
    """Matnni ('uz' | 'en', bo'lak) larga ajratadi. Inglizcha so'zlar ketma-ket bo'lsa bitta bo'lakka qo'shiladi."""
    runs: list[list] = []
    for tok in re.findall(r"\S+\s*", text or ""):
        core = re.sub(r"[^\w'ʻ’\-]", "", tok)
        lang = "en" if is_english(core) else ("uz" if re.search(r"\w", core) else (runs[-1][0] if runs else "uz"))
        if runs and runs[-1][0] == lang:
            runs[-1][1] += tok
        else:
            runs.append([lang, tok])
    out = [(l, t.strip()) for l, t in runs if t.strip()]
    return out
