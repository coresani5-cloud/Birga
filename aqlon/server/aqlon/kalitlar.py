"""API kalitlari — ilovadagi Sozlamalar → Kalitlar dan kiritiladi (Render sozlamalariga kirish shart emas).

Kalit serverda saqlanadi (`conn:kalitlar`; ombor sozlangan bo'lsa shifrlangan holda unga ham) va darhol ishga tushadi —
qayta ishga tushirish kerak emas. Kalitning o'zi hech qachon qaytarilmaydi: faqat bor/yo'qligi va oxirgi 4 belgisi.
Render bepul tarifida disk vaqtinchalik: server tozalansa, ilova o'zida saqlangan kalitlarni qayta yuboradi.
"""
import os

import httpx

from . import db
from .config import settings

KV = "conn:kalitlar"
KEYS = [
    {"id": "GEMINI_API_KEY", "attr": "gemini_key", "nom": "Google Gemini", "muhim": True,
     "tavsif": "Asosiy AI «miya»: suhbat, Google qidiruv, rasm yasash, ovozni tanish. Bepul.",
     "havola": "https://aistudio.google.com/apikey", "namuna": "AIza..."},
    {"id": "GEMINI_API_KEY_2", "attr": "gemini_key2", "nom": "Gemini 2-kalit (zaxira)",
     "tavsif": "Boshqa Google akkaunt yoki yangi loyihadan olingan Gemini kaliti — limiti alohida. Bepul.",
     "havola": "https://aistudio.google.com/apikey", "namuna": "AIza..."},
    {"id": "CEREBRAS_API_KEY", "attr": "cerebras_key", "nom": "Cerebras (juda tez zaxira AI)",
     "tavsif": "Eng tez javob beradigan bepul AI (kuniga ~1 mln token). Kartasiz.",
     "havola": "https://cloud.cerebras.ai/platform", "namuna": "csk-..."},
    {"id": "GITHUB_MODELS_TOKEN", "attr": "github_models_key", "nom": "GitHub Models (zaxira AI)",
     "tavsif": "GitHub akkauntingiz bilan bepul GPT-4.1 mini. «olish» → Token name: MUDIR → Expiration: No expiration → "
               "Permissions → «Models: Read-only» → Generate token → nusxalab shu yerga qo'ying.", "havola": "https://github.com/settings/personal-access-tokens/new",
     "namuna": "github_pat_..."},
    {"id": "MISTRAL_API_KEY", "attr": "mistral_key", "nom": "Mistral (zaxira AI)",
     "tavsif": "Bepul. «olish» → ro'yxatdan o'ting → «Experiment» (bepul) tarifni tanlang, telefon raqamni tasdiqlang → "
               "«Create new key» → nusxalab shu yerga qo'ying.",
     "havola": "https://console.mistral.ai/api-keys", "namuna": ""},
    {"id": "GROQ_API_KEY", "attr": "groq_key", "nom": "Groq (zaxira AI)",
     "tavsif": "Gemini band bo'lganda tez zaxira AI. Bepul.", "havola": "https://console.groq.com/keys", "namuna": "gsk_..."},
    {"id": "OPENROUTER_API_KEY", "attr": "openrouter_key", "nom": "OpenRouter (zaxira AI)",
     "tavsif": "Yana bir zaxira AI (bepul modellar bor).", "havola": "https://openrouter.ai/keys", "namuna": "sk-or-..."},
    {"id": "ANTHROPIC_API_KEY", "attr": "anthropic_key", "nom": "Anthropic Claude",
     "tavsif": "Eng aqlli AI (pullik). Qo'yilsa — asosiy miya shu bo'ladi.", "havola": "https://console.anthropic.com/settings/keys",
     "namuna": "sk-ant-..."},
    {"id": "FAL_KEY", "attr": None, "nom": "fal.ai (video va Flux rasm)",
     "tavsif": "AI video (Kling, Hailuo, Veo) va eng sifatli rasm (Flux). Pullik: video ~0,3–1,5 $.",
     "havola": "https://fal.ai/dashboard/keys", "namuna": "xxxxxxxx-...:xxxx"},
    {"id": "EMAIL_ADDRESS", "attr": None, "nom": "Email manzil", "maxfiy": False,
     "tavsif": "Gmail manzilingiz (xatlarni o'qish va yuborish uchun).", "havola": "", "namuna": "ism@gmail.com"},
    {"id": "EMAIL_APP_PASSWORD", "attr": None, "nom": "Email ilova paroli",
     "tavsif": "Oddiy parol emas: Google akkaunt → Xavfsizlik → 2 bosqichli tasdiq → Ilova parollari (16 harf).",
     "havola": "https://myaccount.google.com/apppasswords", "namuna": "abcd efgh ijkl mnop"},
    {"id": "ELEVENLABS_API_KEY", "attr": "eleven_key", "nom": "ElevenLabs (jonli ovoz)",
     "tavsif": "Tabiiyroq ovoz va nutqni tanish. Ixtiyoriy — bo'lmasa bepul Edge ovozi ishlaydi.",
     "havola": "https://elevenlabs.io/app/settings/api-keys", "namuna": "sk_..."},
    {"id": "ELEVENLABS_VOICE_ID", "attr": "eleven_voice", "nom": "ElevenLabs ovoz ID", "maxfiy": False,
     "tavsif": "ElevenLabs'dagi tanlangan ovoz ID si.", "havola": "https://elevenlabs.io/app/voice-library", "namuna": ""},
    {"id": "HF_TOKEN", "attr": None, "nom": "Hugging Face (Mening ovozim)",
     "tavsif": "Ixtiyoriy, bepul. «Mening ovozim» tezroq ishlashi uchun: Hugging Face akkauntingizning tekin GPU vaqti ishlatiladi. "
               "«olish» → Create new token → Token type: Read → Create → nusxalab shu yerga qo'ying.",
     "havola": "https://huggingface.co/settings/tokens", "namuna": "hf_..."},
    {"id": "WINDSOR_API_KEY", "attr": "windsor_key", "nom": "Windsor.ai (Instagram tahlili)",
     "tavsif": "Instagram statistikasi (obunachilar, qamrov, postlar).", "havola": "https://onboard.windsor.ai/", "namuna": ""},
]
BY_ID = {k["id"]: k for k in KEYS}
_OPENAI_CHECK = {"GROQ_API_KEY": "https://api.groq.com/openai/v1/models",
                 "CEREBRAS_API_KEY": "https://api.cerebras.ai/v1/models",
                 "MISTRAL_API_KEY": "https://api.mistral.ai/v1/models",
                 "GITHUB_MODELS_TOKEN": "https://models.github.ai/catalog/models",
                 "HF_TOKEN": "https://huggingface.co/api/whoami-v2"}
_ORIG = {k["id"]: os.getenv(k["id"], "") for k in KEYS}       # Render Environment dagi qiymat (o'chirilsa shunga qaytadi)


def _saved() -> dict:
    return db.kv_get(KV) or {}


def _apply(kid: str, value: str):
    k = BY_ID[kid]
    if value:
        os.environ[kid] = value
    else:
        os.environ.pop(kid, None)
    if k["attr"]:
        setattr(settings, k["attr"], value)
    if kid.startswith("ELEVENLABS"):
        from . import gmodel
        gmodel.el_reset()
    if kid == "ANTHROPIC_API_KEY":
        from .agent import core
        core._client = None


def load():
    """Server ishga tushganda: ilovadan kiritilgan kalitlarni qo'llash."""
    for kid, v in _saved().items():
        if kid in BY_ID and v:
            _apply(kid, v)


def _mask(k: dict, v: str) -> str:
    if not v:
        return ""
    if k.get("maxfiy") is False:
        return v
    return "••••" + v[-4:] if len(v) > 8 else "••••"


def listing() -> list[dict]:
    saved = _saved()
    out = []
    for k in KEYS:
        v = os.getenv(k["id"], "")
        out.append({"id": k["id"], "nom": k["nom"], "tavsif": k["tavsif"], "havola": k["havola"], "namuna": k["namuna"],
                    "muhim": bool(k.get("muhim")), "maxfiy": k.get("maxfiy", True), "bor": bool(v),
                    "manba": "ilova" if saved.get(k["id"]) else ("render" if v else ""), "korinish": _mask(k, v)})
    return out


async def _eleven_why(c: httpx.AsyncClient, key: str, r: httpx.Response) -> str:
    """ElevenLabs rad etsa — sababini o'zbekcha va o'z akkauntida ishlaydigan ovozlar ro'yxati bilan."""
    import logging
    logging.getLogger("mudir.kalit").warning("ElevenLabs %s: %s", r.status_code, r.text[:300])
    t = r.text.lower()
    if r.status_code == 401 or "invalid_api_key" in t:
        return "ElevenLabs API kaliti noto'g'ri — qaytadan nusxalab qo'ying."
    ok = []
    try:
        v = await c.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key})
        ok = [f"{x.get('name')} — {x.get('voice_id')}" for x in (v.json().get("voices") or [])
              if x.get("category") in ("premade", "cloned", "generated", "professional")][:8]
    except Exception:  # noqa
        pass
    tip = (" Akkauntingizda ishlaydigan ovozlar: " + "; ".join(ok) + ".") if ok else ""
    if r.status_code == 402 or "paid" in t or "library" in t:
        return ("Bu ovoz ElevenLabs «Voice Library» dan — bepul tarifda kutubxona ovozlari API orqali ishlamaydi (pullik "
                "Starter, 5 $/oy kerak). Bepul variant: ElevenLabs'dagi standart (premade) ovoz ID sini qo'ying yoki "
                "«Voice Design» da o'z ovozingizni yarating." + tip)
    if r.status_code == 404 or "voice_not_found" in t:
        return "Bunday ovoz ID topilmadi — ElevenLabs → Voices → ovoz → «ID» ni nusxalang." + tip
    if "quota" in t or "credits" in t:
        return "ElevenLabs oylik belgi limiti tugagan." + tip
    return f"ElevenLabs ovoz ID ni qabul qilmadi (HTTP {r.status_code})." + tip


async def check(kid: str, v: str) -> str | None:
    """Kalitni tez tekshirish (mumkin bo'lganlarda). Xato bo'lsa — tushunarli matn, aks holda None."""
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            if kid == "GEMINI_API_KEY":
                r = await c.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": v})
            elif kid == "GEMINI_API_KEY_2":
                r = await c.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": v})
            elif kid in _OPENAI_CHECK:
                r = await c.get(_OPENAI_CHECK[kid], headers={"Authorization": f"Bearer {v}"})
            elif kid in ("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID"):
                key = v if kid == "ELEVENLABS_API_KEY" else settings.eleven_key
                voice = v if kid == "ELEVENLABS_VOICE_ID" else settings.eleven_voice
                if not key or not voice:
                    return None
                r = await c.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}", headers={"xi-api-key": key},
                                 json={"text": "Salom", "model_id": settings.eleven_tts_model})
                if r.status_code < 400:
                    return None
                return await _eleven_why(c, key, r)
            elif kid == "OPENROUTER_API_KEY":
                r = await c.get("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {v}"})
            else:
                return None
    except Exception:  # noqa
        return None                                  # tarmoq xatosi — kalitni rad etmaymiz
    if r.status_code in (400, 401, 403):
        return "Kalit noto'g'ri yoki faol emas — qaytadan nusxalab qo'ying."
    return None


async def set_key(kid: str, value: str, tekshir: bool = True) -> dict:
    if kid not in BY_ID:
        return {"ok": False, "error": "Noma'lum kalit"}
    value = (value or "").strip().strip('"').strip()
    if kid == "EMAIL_APP_PASSWORD":
        value = value.replace(" ", "")
    if len(value) > 500:
        return {"ok": False, "error": "Kalit juda uzun"}
    if value and tekshir:
        err = await check(kid, value)
        if err:
            return {"ok": False, "error": err}
    saved = _saved()
    if value:
        saved[kid] = value
    else:
        saved.pop(kid, None)
    db.kv_set(KV, saved)
    _apply(kid, value or _ORIG.get(kid, ""))
    from .agent import llm
    llm.reset()                                       # yangi kalit — chetga surilgan AI lar qayta sinaladi
    db.audit("boshliq", "kalit", {"id": kid, "holat": "qo'yildi" if value else "o'chirildi"})
    return {"ok": True, "kalit": next(x for x in listing() if x["id"] == kid)}


async def restore(items: dict) -> list[str]:
    """Ilova o'zida saqlagan kalitlar (server tozalangan bo'lsa): serverda yo'qlarini qaytaradi."""
    saved, done = _saved(), []
    for kid, v in (items or {}).items():
        if kid in BY_ID and isinstance(v, str) and v.strip() and not saved.get(kid):
            await set_key(kid, v, tekshir=False)
            done.append(kid)
    return done
