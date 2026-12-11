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
    {"id": "GEMINI_API_KEY", "attr": "gemini_key", "nom": "Google Gemini", "muhim": True, "bolim": "miya",
     "tavsif": "Asosiy AI «miya»: suhbat, Google qidiruv, rasm yasash, ovozni tanish. Bepul.",
     "havola": "https://aistudio.google.com/apikey", "namuna": "AIza..."},
    {"id": "FAL_KEY", "attr": None, "nom": "fal.ai (video va Flux rasm)",
     "tavsif": "AI video (Kling, Hailuo, Veo) va eng sifatli rasm (Flux). Pullik: video ~0,3–1,5 $.",
     "havola": "https://fal.ai/dashboard/keys", "namuna": "xxxxxxxx-...:xxxx"},
    {"id": "EMAIL_ADDRESS", "attr": None, "nom": "Email manzil", "maxfiy": False,
     "tavsif": "Gmail manzilingiz (xatlarni o'qish va yuborish uchun).", "havola": "", "namuna": "ism@gmail.com"},
    {"id": "EMAIL_APP_PASSWORD", "attr": None, "nom": "Email ilova paroli",
     "tavsif": "Oddiy parol emas: Google akkaunt → Xavfsizlik → 2 bosqichli tasdiq → Ilova parollari (16 harf).",
     "havola": "https://myaccount.google.com/apppasswords", "namuna": "abcd efgh ijkl mnop"},
    {"id": "GEMINI_API_KEY_2", "attr": "gemini_key2", "nom": "Gemini 2-kalit (qo'shimcha miya)", "bolim": "miya",
     "tavsif": "Boshqa Google akkaunt yoki yangi loyihadan olingan Gemini kaliti — limiti alohida, birinchisi tugasa shu ishlaydi. Bepul.",
     "havola": "https://aistudio.google.com/apikey", "namuna": "AIza..."},
    {"id": "CEREBRAS_API_KEY", "attr": "cerebras_key", "nom": "Cerebras (eng tez miya)", "bolim": "miya",
     "tavsif": "Eng tez javob beradigan bepul AI (kuniga ~1 mln token). Kartasiz.",
     "havola": "https://cloud.cerebras.ai/platform", "namuna": "csk-..."},
    {"id": "GITHUB_MODELS_TOKEN", "attr": "github_models_key", "nom": "GitHub Models (qo'shimcha miya)", "bolim": "miya",
     "tavsif": "GitHub akkauntingiz bilan bepul GPT-4.1 mini. «olish» → Token name: HAMROH → Expiration: No expiration → "
               "Permissions → «Models: Read-only» → Generate token → nusxalab shu yerga qo'ying.",
     "havola": "https://github.com/settings/personal-access-tokens/new", "namuna": "github_pat_..."},
    {"id": "MISTRAL_API_KEY", "attr": "mistral_key", "nom": "Mistral (qo'shimcha miya)", "bolim": "miya",
     "tavsif": "Bepul. «olish» → ro'yxatdan o'ting → «Experiment» (bepul) tarifni tanlang, telefon raqamni tasdiqlang → "
               "«Create new key» → nusxalab shu yerga qo'ying.",
     "havola": "https://console.mistral.ai/api-keys", "namuna": ""},
    {"id": "DEEPSEEK_API_KEY", "attr": "deepseek_key", "nom": "DeepSeek (qo'shimcha miya)", "bolim": "miya",
     "tavsif": "Arzon, pullik (kamida 2$ to'ldiriladi). «olish» → ro'yxatdan o'ting → Top up → «API keys» → «Create new API key» → "
               "nusxalab shu yerga qo'ying.",
     "havola": "https://platform.deepseek.com/api_keys", "namuna": "sk-..."},
    {"id": "GROQ_API_KEY", "attr": "groq_key", "nom": "Groq (tez miya)", "bolim": "miya",
     "tavsif": "Gemini band bo'lganda tez zaxira AI. Bepul.", "havola": "https://console.groq.com/keys", "namuna": "gsk_..."},
    {"id": "SAMBANOVA_API_KEY", "attr": "sambanova_key", "nom": "SambaNova (tez bepul miya)", "bolim": "miya",
     "tavsif": "Juda tez, bepul (Llama 3.3 70B). Kartasiz. «olish» → ro'yxatdan o'ting → «API Keys» → «Generate new key» → "
               "nusxalab shu yerga qo'ying.", "havola": "https://cloud.sambanova.ai/apis", "namuna": ""},
    {"id": "NVIDIA_API_KEY", "attr": "nvidia_key", "nom": "NVIDIA NIM (bepul miya)", "bolim": "miya",
     "tavsif": "NVIDIA bepul AI (Llama 3.3 70B va b.). Kartasiz, saxiy limit. «olish» → ro'yxatdan o'ting → istalgan modelda "
               "«Get API Key» → «Generate Key» → nusxalab shu yerga qo'ying.", "havola": "https://build.nvidia.com/", "namuna": "nvapi-..."},
    {"id": "CHUTES_API_KEY", "attr": "chutes_key", "nom": "Chutes (bepul miya)", "bolim": "miya",
     "tavsif": "Bepul ochiq AI (DeepSeek V3, GLM va b.). «olish» → ro'yxatdan o'ting → «API Keys» → yangi kalit → "
               "nusxalab shu yerga qo'ying.", "havola": "https://chutes.ai/app/api", "namuna": "cpk_..."},
    {"id": "OPENROUTER_API_KEY", "attr": "openrouter_key", "nom": "OpenRouter (qo'shimcha miya)", "bolim": "miya",
     "tavsif": "Yana bir zaxira AI (bepul modellar bor).", "havola": "https://openrouter.ai/keys", "namuna": "sk-or-..."},
    {"id": "ANTHROPIC_API_KEY", "attr": "anthropic_key", "nom": "Anthropic Claude (eng aqlli, pullik)", "bolim": "miya",
     "tavsif": "Eng aqlli AI (pullik). Qo'yilsa — asosiy miya shu bo'ladi.", "havola": "https://console.anthropic.com/settings/keys",
     "namuna": "sk-ant-..."},
    {"id": "ELEVENLABS_API_KEY", "attr": "eleven_key", "nom": "ElevenLabs (jonli ovoz)",
     "tavsif": "Tabiiyroq ovoz va nutqni tanish. Ixtiyoriy — bo'lmasa bepul Edge ovozi ishlaydi.",
     "havola": "https://elevenlabs.io/app/settings/api-keys", "namuna": "sk_..."},
    {"id": "ELEVENLABS_VOICE_ID", "attr": "eleven_voice", "nom": "ElevenLabs ovoz ID", "maxfiy": False,
     "tavsif": "ElevenLabs'dagi tanlangan ovoz ID si.", "havola": "https://elevenlabs.io/app/voice-library", "namuna": ""},
    {"id": "GITHUB_TOKEN", "attr": None, "nom": "GitHub (shaxsiy akkaunt)",
     "tavsif": "HAMROH GitHub'ingizni ko'radi, tahlil qiladi va O'ZGARTIRADI: fayl, sayt kodi, repo, branch, PR (yozish — "
               "faqat tasdiq bilan). Eng oson: havolani oching → Generate token → nusxani shu yerga qo'ying (klassik "
               "token: repo, workflow, user huquqlari belgilangan). Fine-grained token bo'lsa — Contents, Issues, Pull "
               "requests, Administration, Workflows: Read and write.",
     "havola": "https://github.com/settings/tokens/new?scopes=repo,workflow,user&description=HAMROH", "namuna": "ghp_..."},
    {"id": "WINDSOR_API_KEY", "attr": "windsor_key", "nom": "Windsor.ai (Instagram tahlili)",
     "tavsif": "Instagram statistikasi (obunachilar, qamrov, postlar).", "havola": "https://onboard.windsor.ai/", "namuna": ""},
]
BY_ID = {k["id"]: k for k in KEYS}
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
                    "muhim": bool(k.get("muhim")), "bolim": k.get("bolim", "xizmat"), "maxfiy": k.get("maxfiy", True), "bor": bool(v),
                    "manba": "ilova" if saved.get(k["id"]) else ("render" if v else ""), "korinish": _mask(k, v)})
    return out


_OPENAI_CHECK = {"GROQ_API_KEY": "https://api.groq.com/openai/v1/models",
                 "CEREBRAS_API_KEY": "https://api.cerebras.ai/v1/models",
                 "MISTRAL_API_KEY": "https://api.mistral.ai/v1/models",
                 "DEEPSEEK_API_KEY": "https://api.deepseek.com/models",
                 "SAMBANOVA_API_KEY": "https://api.sambanova.ai/v1/models",
                 "NVIDIA_API_KEY": "https://integrate.api.nvidia.com/v1/models",
                 "CHUTES_API_KEY": "https://llm.chutes.ai/v1/models",
                 "GITHUB_MODELS_TOKEN": "https://models.github.ai/catalog/models"}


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
                if r.status_code >= 400:
                    from .voice import el_reason
                    return el_reason(r)
                return None
            elif kid == "GITHUB_TOKEN":
                r = await c.get("https://api.github.com/user", headers={"Authorization": f"Bearer {v}",
                                                                       "Accept": "application/vnd.github+json"})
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
    db.audit("boshliq", "kalit", {"id": kid, "holat": "qo'yildi" if value else "o'chirildi"})
    from .agent import llm
    llm.reset()                                       # yangi kalit — chetga surilgan miyalar qayta sinaladi
    return {"ok": True, "kalit": next(x for x in listing() if x["id"] == kid)}


async def restore(items: dict) -> list[str]:
    """Ilova o'zida saqlagan kalitlar (server tozalangan bo'lsa): serverda yo'qlarini qaytaradi."""
    saved, done = _saved(), []
    for kid, v in (items or {}).items():
        if kid in BY_ID and isinstance(v, str) and v.strip() and not saved.get(kid):
            await set_key(kid, v, tekshir=False)
            done.append(kid)
    return done
