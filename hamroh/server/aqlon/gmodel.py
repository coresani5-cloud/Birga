"""Gemini model tanlash: ishlagan modelni eslab birinchi sinaydi, 404 qaytarganlarini tashlab ketadi.
Maqsad — ovoz va qidiruv javobi tez bo'lsin (oldin ishlamaydigan model 60 soniya kutib qolardi)."""
import time

_good: dict[str, str] = {}          # maqsad -> oxirgi ishlagan model
_bad: dict[str, float] = {}         # model -> qachongacha tashlab ketiladi


def order(purpose: str, models: list[str]) -> list[str]:
    now = time.time()
    ms = [m for m in dict.fromkeys(models) if m and _bad.get(m, 0) < now]
    g = _good.get(purpose)
    if g and g in ms:
        ms.remove(g)
        ms.insert(0, g)
    return ms or list(dict.fromkeys(m for m in models if m))


def ok(purpose: str, model: str):
    _good[purpose] = model
    _bad.pop(model, None)


def bad(model: str, status: int | None = None):
    """404 (model yo'q) — 6 soat, boshqa xato/vaqt tugashi — 10 daqiqa tashlab ketiladi."""
    _bad[model] = time.time() + (6 * 3600 if status == 404 else 600)


# ElevenLabs: kalit 401/402/403 qaytarsa 30 daqiqa sinab o'tirmaymiz (har so'rov 1-2 soniya yo'qotardi)
_el_off = 0.0


def el_ok() -> bool:
    return time.time() >= _el_off


def el_fail(status: int | None):
    global _el_off
    if status in (401, 402, 403) or status is None:
        _el_off = time.time() + 1800


def el_reset():
    global _el_off
    _el_off = 0.0
