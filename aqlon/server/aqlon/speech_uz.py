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
    return re.sub(r"\s{2,}", " ", t).strip()
