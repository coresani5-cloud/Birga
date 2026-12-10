"""Boshqaruv sozlamalari (boshliq ilovadan o'zgartiradi; `kv conn:biznes`, doimiy omborda ham).

- ai_pauza: true — MUDIR o'zi hech narsa yubormaydi (avtomatlar, SMS, xodimlarga reja/eslatma, avto-vazifa to'xtaydi);
  boshliqqa hisobot va ogohlantirishlar davom etadi, savollarga javob beradi.
- nasiya_sms: "ochiq" | "tasdiq" | "avto" — haridorlarga nasiya muddati SMS (telefon ilovasi orqali).
- nasiya_kun: nasiya standart muddati (kun); sms_shablon: SMS matni ({ism}, {qarz}, {muddat}, {kompaniya}).
- xodim_reja: har ish kuni ertalab har bir xodimga botda bugungi rejasi.
- limit_foiz: ta'minotchi qarzi limitning shu foiziga yetsa ogohlantirish.
"""
from . import db

KEY = "conn:biznes"
DEFAULT = {
    "ai_pauza": False,
    "nasiya_sms": "tasdiq",
    "nasiya_kun": 30,
    "sms_eslatma_kun": 3,
    "sms_shablon": ("Hurmatli {ism}! {kompaniya}dan nasiya qarzingiz {qarz} so'm, to'lov muddati {muddat}. "
                    "Iltimos, o'z vaqtida to'lang. Rahmat!"),
    "xodim_reja": True,
    "limit_foiz": 90,
}


def get() -> dict:
    out = dict(DEFAULT)
    out.update({k: v for k, v in (db.kv_get(KEY) or {}).items() if k in DEFAULT})
    return out


def set(**kw) -> dict:  # noqa: A001
    cur = db.kv_get(KEY) or {}
    for k, v in kw.items():
        if k not in DEFAULT or v is None:
            continue
        if k == "nasiya_sms" and v not in ("ochiq", "tasdiq", "avto"):
            continue
        if k in ("nasiya_kun", "sms_eslatma_kun", "limit_foiz"):
            v = max(1, min(int(v), 365))
        cur[k] = v
    db.kv_set(KEY, cur)
    db.audit("boshliq", "biznes_sozlama", cur)
    return get()


def paused() -> bool:
    """AI to'xtatilgan — o'zicha (avtomatik) harakatlar bajarilmaydi."""
    return bool(get().get("ai_pauza"))
