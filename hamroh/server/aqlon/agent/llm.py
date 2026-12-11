"""AI "miya" tanlovi: Anthropic (pullik) yoki tekin muqobillar — Google Gemini, Groq, OpenRouter.

Barchasi OpenAI-mos /chat/completions orqali chaqiriladi. Bu modul Anthropic formatidagi so'rovni
(system, tools, messages) o'sha formatga o'giradi va javobni yana Anthropic ko'rinishiga qaytaradi,
shuning uchun core.py dagi agent tsikli o'zgarishsiz ishlaydi.

Tartib (AQLON_LLM=auto): Anthropic kaliti bo'lsa — avval u; kredit tugasa / kalit xato bo'lsa / band bo'lsa —
keyingi tekin provayderga o'tadi. Maxfiy kalitlar faqat .env / Render sozlamalarida turadi.
"""
from __future__ import annotations

import asyncio
import json
import os
import logging
import time
import uuid
from dataclasses import dataclass, field

import httpx

from ..config import settings

log = logging.getLogger("aqlon.llm")


# ------------------------------------------------------------------ javob obyektlari (Anthropic ko'rinishida)
@dataclass
class Block:
    type: str
    text: str | None = None
    id: str | None = None
    name: str | None = None
    input: dict | None = None
    extra: dict | None = None      # Gemini thought_signature kabi qo'shimcha maydonlar (qaytarib yuboriladi)

    def model_dump(self, exclude_none: bool = True) -> dict:
        d = {"type": self.type, "text": self.text, "id": self.id, "name": self.name, "input": self.input,
             "extra": self.extra}
        return {k: v for k, v in d.items() if v is not None} if exclude_none else d


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class Resp:
    content: list[Block]
    stop_reason: str
    usage: Usage = field(default_factory=Usage)
    free: bool = True
    provider: str = ""


# ------------------------------------------------------------------ provayderlar
# Tekin OpenAI-mos zaxira provayderlar: (nomi, sozlama atributi, base URL, model atributi)
EXTRA = [
    ("gemini2", "gemini_key2", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini_model"),
    ("groq", "groq_key", "https://api.groq.com/openai/v1", "groq_model"),
    ("cerebras", "cerebras_key", "https://api.cerebras.ai/v1", "cerebras_model"),
    ("github", "github_models_key", "https://models.github.ai/inference", "github_model"),
    ("mistral", "mistral_key", "https://api.mistral.ai/v1", "mistral_model"),
    ("deepseek", "deepseek_key", "https://api.deepseek.com/v1", "deepseek_model"),
    ("sambanova", "sambanova_key", "https://api.sambanova.ai/v1", "sambanova_model"),
    ("nvidia", "nvidia_key", "https://integrate.api.nvidia.com/v1", "nvidia_model"),
    ("chutes", "chutes_key", "https://llm.chutes.ai/v1", "chutes_model"),
    ("openrouter", "openrouter_key", "https://openrouter.ai/api/v1", "openrouter_model"),
]
FREE = {"gemini", "gemini-lite", "gemini2-lite"} | {e[0] for e in EXTRA}
LITE = os.getenv("AQLON_GEMINI_LITE", "1") != "0"
LITE_MODEL = "gemini-flash-lite-latest"
_cooldown: dict[str, float] = {}     # provayder -> shu vaqtgacha chaqirilmaydi (kunlik limit tugagan)
COOLDOWN = 15 * 60


def kind(p: dict) -> str:
    """gemini2 — ikkinchi Gemini kaliti (boshqa Google loyihasi = alohida limit), xatti-harakati Gemini bilan bir xil."""
    return "gemini" if p["name"].startswith("gemini") else p["name"]


def providers() -> list[dict]:
    """Ulangan provayderlar, ishlatilish tartibida."""
    s = settings
    out = []
    if s.anthropic_key:
        out.append({"name": "anthropic"})
    if s.gemini_key:
        out.append({"name": "gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai",
                    "key": s.gemini_key, "model": s.gemini_model})
    for name, attr, base, mattr in EXTRA:
        key = getattr(s, attr, "")
        if key:
            out.append({"name": name, "base": base, "key": key, "model": getattr(s, mattr)})
    if LITE:                                        # har Gemini kalitiga yengil, eng tez model — alohida navbat/limit
        for g in [p for p in out if kind(p) == "gemini"]:
            out.insert(out.index(g) + 1, {**g, "name": g["name"] + "-lite", "model": LITE_MODEL})
    pref = (s.llm or "auto").lower()
    if pref in FREE:                                # tekin rejim: Anthropic umuman chaqirilmaydi
        out = [p for p in out if p["name"] != "anthropic"]
    if pref != "auto":
        out.sort(key=lambda p: p["name"] != pref)
    return out


# Tezlik bo'yicha tanlash: har provayderning o'rtacha javob vaqti (s). O'lchov bo'lmaguncha — taxminiy qiymat.
PRIOR = {"cerebras": 0.8, "gemini-lite": 0.9, "gemini2-lite": 1.0, "groq": 1.0, "gemini": 1.6, "gemini2": 1.7,
         "sambanova": 1.3, "nvidia": 2.0, "mistral": 2.2, "deepseek": 2.4, "github": 2.5, "chutes": 2.8,
         "anthropic": 3.0, "openrouter": 4.0}
_speed: dict[str, float] = {}
BUSY_PAUSE = 60                      # band/osilgan provayder shuncha soniya chetga suriladi
KEY_PAUSE = 6 * 3600                 # kalit noto'g'ri/faol emas (401/402/403) — yangi kalit qo'yilguncha deyarli ishlatilmaydi
_fails: dict[str, int] = {}


def _pause(name: str, e: Exception) -> float:
    """Xato bergan AI qancha chetda turadi: kalit xatosi 6 soat, qolgani har ketma-ket xatoda 2 baravar (1 daq -> 1 soat)."""
    msg = str(e)
    if any(f"{name} {c}" in msg for c in (401, 402, 403)) or "Wrong API Key" in msg or "subscription" in msg:
        return KEY_PAUSE
    n = _fails[name] = _fails.get(name, 0) + 1
    return min(BUSY_PAUSE * 2 ** (n - 1), 3600)


def reset(name: str | None = None):
    """Yangi kalit qo'yilganda — chetga surilganlar qayta sinaladi."""
    for d in (_cooldown, _fails):
        d.clear() if name is None else d.pop(name, None)
QUICK_TIMEOUT = httpx.Timeout(15, connect=5)   # boshqa AI bor bo'lsa — uzoq kutmaymiz


def note_speed(name: str, secs: float):
    old = _speed.get(name)
    _speed[name] = secs if old is None else old * 0.7 + secs * 0.3


def speed_of(name: str) -> float:
    return _speed.get(name, PRIOR.get(name, 3.0))


def _ordered(ps: list[dict]) -> list[dict]:
    """Eng tez javob berayotgan AI birinchi. Band yoki limiti tugaganlari oxiriga — kutib o'tirmaymiz."""
    now = time.monotonic()
    return sorted(ps, key=lambda p: (_cooldown.get(p["name"], 0) > now, speed_of(p["name"])))


def speed_table() -> list[dict]:
    now = time.monotonic()
    return [{"ai": p["name"], "soniya": round(speed_of(p["name"]), 2), "olchangan": p["name"] in _speed,
             "dam_olmoqda": _cooldown.get(p["name"], 0) > now} for p in _ordered(providers())]


def available() -> bool:
    return bool(providers())


def active_name() -> str:
    p = providers()
    return p[0]["name"] if p else ""


def _fallback_worthy(e: Exception) -> bool:
    m = str(e).lower()
    return any(k in m for k in ("credit balance", "authentication", "api key", "x-api-key", "rate limit",
                                "rate_limit", "overloaded", "quota", "429", "529", "503", "permission",
                                "billing", "connect", "timeout", "500", "502", "504", "unavailable",
                                "remoteprotocol", "readerror"))


# ------------------------------------------------------------------ format o'girish
def _sys_text(system) -> str:
    if isinstance(system, str):
        return system
    return "\n\n".join(b.get("text", "") for b in (system or []) if isinstance(b, dict))


def _clean_schema(s):
    if isinstance(s, dict):
        return {k: _clean_schema(v) for k, v in s.items() if k not in ("cache_control", "$schema")}
    if isinstance(s, list):
        return [_clean_schema(x) for x in s]
    return s


def to_openai_tools(tools: list[dict] | None) -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                              "parameters": _clean_schema(t.get("input_schema") or
                                                                          {"type": "object", "properties": {}})}}
            for t in (tools or [])]


def _img_url(b: dict) -> str | None:
    src = b.get("source") or {}
    if src.get("type") == "base64":
        return f"data:{src.get('media_type', 'image/png')};base64,{src.get('data', '')}"
    if src.get("type") == "url":
        return src.get("url")
    return None


def _result_text(content) -> tuple[str, list[str]]:
    """tool_result ichidagi matn va rasmlar."""
    if isinstance(content, str):
        return content, []
    texts, imgs = [], []
    for c in content or []:
        if c.get("type") == "text":
            texts.append(c.get("text", ""))
        elif c.get("type") == "image" and (u := _img_url(c)):
            imgs.append(u)
    return "\n".join(texts), imgs


def to_openai_messages(system, messages: list[dict]) -> list[dict]:
    out = [{"role": "system", "content": _sys_text(system)}]
    for m in messages:
        role, content = m["role"], m["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        if role == "assistant":
            text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
            calls = []
            for b in content:
                if b.get("type") == "tool_use":
                    c = {"id": b["id"], "type": "function",
                         "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {}, ensure_ascii=False)}}
                    if b.get("extra"):
                        c["extra_content"] = b["extra"]
                    calls.append(c)
            msg = {"role": "assistant", "content": text or None}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        # user: matn/rasm qismlari yoki asbob natijalari
        parts, later_imgs = [], []
        for b in content:
            t = b.get("type")
            if t == "tool_result":
                txt, imgs = _result_text(b.get("content"))
                out.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": txt or "ok"})
                later_imgs += imgs
            elif t == "text":
                parts.append({"type": "text", "text": b.get("text", "")})
            elif t == "image" and (u := _img_url(b)):
                parts.append({"type": "image_url", "image_url": {"url": u}})
        if later_imgs:   # asbob qaytargan rasm (masalan skrinshot) — model ko'rishi uchun alohida xabar
            parts = [{"type": "text", "text": "[Asbob natijasidagi rasm]"}] + \
                    [{"type": "image_url", "image_url": {"url": u}} for u in later_imgs] + parts
        if parts:
            out.append({"role": "user", "content": parts})
    return out


def from_openai(data: dict, provider: str) -> Resp:
    ch = (data.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    blocks: list[Block] = []
    if msg.get("content"):
        txt = msg["content"] if isinstance(msg["content"], str) else \
            "".join(p.get("text", "") for p in msg["content"] if isinstance(p, dict))
        if txt.strip():
            blocks.append(Block("text", text=txt))
    for c in msg.get("tool_calls") or []:
        f = c.get("function") or {}
        try:
            args = json.loads(f.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        blocks.append(Block("tool_use", id=c.get("id") or "call_" + uuid.uuid4().hex[:12], name=f.get("name"),
                            input=args if isinstance(args, dict) else {}, extra=c.get("extra_content")))
    u = data.get("usage") or {}
    stop = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    return Resp(blocks, stop, Usage(u.get("prompt_tokens", 0) or 0, u.get("completion_tokens", 0) or 0),
                free=True, provider=provider)


_auto_model: dict[str, str] = {}   # provayder -> o'zi topgan ishlaydigan model


def pick_model(ids: list[str], name: str) -> str | None:
    """Mavjud modellar ro'yxatidan eng mos (tez, tekin, matn+asbob) modelni tanlash."""
    ids = [i.split("/", 1)[1] if i.startswith("models/") else i for i in ids]
    bad = ("embed", "image", "tts", "audio", "live", "vision", "imagen", "veo", "aqa", "learnlm", "gemma", "robotics",
           "computer", "native", "thinking", "exp")
    good = [i for i in ids if not any(b in i.lower() for b in bad)]
    if name == "gemini":
        for pref in ("gemini-flash-latest",):
            if pref in good:
                return pref
        flash = [i for i in good if "flash" in i and "lite" not in i] or [i for i in good if "flash" in i]
        stable = [i for i in flash if "preview" not in i] or flash
        if stable:
            import re
            ver = lambda i: [int(x) for x in re.findall(r"\d+", i)[:2]] or [0]
            return sorted(stable, key=ver, reverse=True)[0]
    return good[0] if good else None


def model_chain(ids: list[str], name: str, first: str) -> list[str]:
    """Band/yo'q bo'lsa navbat bilan sinaladigan modellar: avval tanlangani, keyin boshqa flash/lite modellar."""
    import re
    ids = [i.split("/", 1)[1] if i.startswith("models/") else i for i in ids]
    bad = ("embed", "image", "tts", "audio", "live", "vision", "imagen", "veo", "aqa", "learnlm", "gemma", "robotics",
           "computer", "native", "thinking", "exp")
    good = [i for i in ids if not any(b in i.lower() for b in bad)]
    if name == "gemini":
        good = [i for i in good if "flash" in i]
    ver = lambda i: [int(x) for x in re.findall(r"\d+", i)[:2]] or [0]
    rank = lambda i: ("preview" in i, "lite" in i, [-v for v in ver(i)])
    out = [first]
    if name == "gemini":
        out += ["gemini-flash-lite-latest"]
    out += sorted(good, key=rank)
    seen, res = set(), []
    for m in out:
        if m and m not in seen:
            seen.add(m); res.append(m)
    return res[:5]


_models_cache: dict[str, list[str]] = {}


async def _list_models(p: dict, c: httpx.AsyncClient, headers: dict) -> list[str]:
    if p["name"] not in _models_cache:
        try:
            r = await c.get(p["base"] + "/models", headers=headers)
            _models_cache[p["name"]] = [m.get("id", "") for m in (r.json().get("data") or [])] if r.status_code < 400 else []
        except Exception:  # noqa
            _models_cache[p["name"]] = []
    return _models_cache[p["name"]]


RETRY = {404, 429, 500, 502, 503, 504}
TEMPERATURE = 0.4   # past — raqam va faktlarni to'qimaydi, lekin suhbat jonli qoladi
CALL_TIMEOUT = httpx.Timeout(50, connect=10)   # bitta model uchun; osilib qolsa keyingisiga o'tadi
DEADLINE = 110                                 # bitta javob uchun umumiy chegara (s)


async def _post(c: httpx.AsyncClient, url: str, body: dict, headers: dict) -> httpx.Response:
    """Tarmoq xatosi yoki timeout ham "band" (504) deb qaraladi — shunda keyingi modelga o'tiladi."""
    try:
        r = await c.post(url, json=body, headers=headers)
        if r.status_code == 400 and "reasoning" in r.text.lower() and body.pop("reasoning_effort", None):
            r = await c.post(url, json=body, headers=headers)      # model "o'ylash" sozlamasini qo'llamaydi
        return r
    except (httpx.TimeoutException, httpx.TransportError) as e:
        log.warning("LLM '%s' tarmoq/timeout: %s", body.get("model"), type(e).__name__)
        return httpx.Response(504, text=f"{type(e).__name__}: javob kelmadi (timeout)")


def _quota_out(r: httpx.Response) -> bool:
    """Kunlik/oylik limit tugagan (vaqtincha band emas) — boshqa modelni kutib o'tirish foydasiz."""
    if r.status_code not in (429, 402, 403):
        return False
    t = r.text.lower()
    return any(k in t for k in ("quota", "exceeded your current", "insufficient", "credits", "per day", "daily"))


async def _openai_call(p: dict, model, max_tokens, system, messages, tools, quick: bool = False) -> Resp:
    """Model band (503/429), osilib qolgan (timeout) yoki yo'q (404) bo'lsa: qayta urinadi, boshqa modellarga o'tadi,
    hammasi band bo'lsa biroz kutib yana bir aylanadi (umumiy chegara DEADLINE)."""
    import asyncio
    body = {"max_tokens": max_tokens, "messages": to_openai_messages(system, messages), "temperature": TEMPERATURE}
    if tools:
        body["tools"] = to_openai_tools(tools)
    if kind(p) == "gemini" or "gpt-oss" in str(p.get("model")):
        if "lite" not in str(_auto_model.get(p["name"]) or p.get("model")):
            body["reasoning_effort"] = "low"      # lite modelda o'ylash o'zi o'chiq; boshqasida qisqa o'ylash
    headers = {"Authorization": f"Bearer {p['key']}"}
    if p["name"] == "openrouter":
        headers.update({"HTTP-Referer": "https://aqlon.app", "X-Title": "HAMROH"})
    first = _auto_model.get(p["name"]) or p["model"]
    url = p["base"] + "/chat/completions"
    t0 = time.monotonic()
    async with httpx.AsyncClient(timeout=QUICK_TIMEOUT if quick else CALL_TIMEOUT) as c:
        body["model"] = first
        r = await _post(c, url, body, headers)
        if quick and r.status_code in RETRY and r.status_code != 404:
            # boshqa AI lar bor — bu band bo'lsa kutmasdan keyingisiga o'tamiz
            _cooldown[p["name"]] = time.monotonic() + (COOLDOWN if _quota_out(r) else BUSY_PAUSE)
            note_speed(p["name"], speed_of(p["name"]) + 3)
            log.warning("%s band (%s) — keyingi AI", p["name"], r.status_code)
            raise RuntimeError(f"{p['name']} {r.status_code}: band")
        if r.status_code in (429, 503):                      # vaqtincha band — 1,5 s kutib qayta
            await asyncio.sleep(1.5)
            r = await _post(c, url, body, headers)
        for rnd in range(3):
            if r.status_code not in RETRY or (rnd and _quota_out(r)):
                break
            chain = model_chain(await _list_models(p, c, headers), kind(p), first)
            for m in chain[1:] if rnd == 0 else chain:
                if time.monotonic() - t0 > DEADLINE:
                    break
                log.warning("%s: '%s' ishlamadi (%s), '%s' sinab ko'rilmoqda", p["name"], body["model"], r.status_code, m)
                body["model"] = m
                r = await _post(c, url, body, headers)
                if r.status_code < 400:
                    if r.status_code != 404:
                        _auto_model[p["name"]] = m          # ishlagan modelni eslab qoladi
                    break
                if r.status_code not in RETRY:
                    break
            if r.status_code < 400 or _quota_out(r) or time.monotonic() - t0 > DEADLINE - 10:
                break
            await asyncio.sleep(3 + 4 * rnd)                 # hamma model band — biroz kutib yana bir aylanish
    if r.status_code >= 400 and _quota_out(r):
        _cooldown[p["name"]] = time.monotonic() + COOLDOWN
        log.warning("%s: limit tugagan — %d daqiqa keyingi AI ishlatiladi", p["name"], COOLDOWN // 60)
    elif r.status_code < 400:
        _cooldown.pop(p["name"], None)
    if r.status_code >= 400:
        log.error("%s %s: %s", p["name"], r.status_code, r.text[:300].replace("\n", " "))
        raise RuntimeError(f"{p['name']} {r.status_code}: {r.text[:400]}")
    try:
        return from_openai(r.json(), p["name"])
    except (ValueError, AttributeError) as e:
        raise RuntimeError(f"{p['name']} 502: tushunarsiz javob ({type(e).__name__})") from e


# ------------------------------------------------------------------ Anthropic bilan bir xil interfeys
HEDGE_MIN, HEDGE_MAX = 1.2, 4.0   # shu vaqtda javob bo'lmasa keyingi AI ham parallel so'raladi


def _hedge_after(name: str) -> float:
    return max(HEDGE_MIN, min(HEDGE_MAX, speed_of(name) * 1.4))


class _Messages:
    async def _one(self, p, model, max_tokens, system, messages, tools, quick):
        t0 = time.monotonic()
        try:
            if p["name"] == "anthropic":
                from .core import anthropic_client
                args = {"model": model or settings.model, "max_tokens": max_tokens, "system": system,
                        "messages": messages, "temperature": TEMPERATURE}
                if tools:
                    args["tools"] = tools
                resp = await anthropic_client().messages.create(**args)
            else:
                resp = await _openai_call(p, model, max_tokens, system, messages or [], tools, quick)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa
            if p["name"] not in _cooldown or _cooldown[p["name"]] < time.monotonic():
                _cooldown[p["name"]] = time.monotonic() + _pause(p["name"], e)
            log.warning("LLM %s ishlamadi (%s): %s", p["name"], type(e).__name__, str(e)[:300])
            msgs = messages or []
            if " 400" in str(e) and len(msgs) > 1 and isinstance(msgs[-1].get("content"), (str, list)) \
                    and p["name"] != "anthropic" \
                    and not any(isinstance(x, dict) and x.get("type") == "tool_result"
                                for x in (msgs[-1]["content"] if isinstance(msgs[-1]["content"], list) else [])):
                # eski suhbat tarixi modelga yoqmadi — faqat oxirgi savol bilan qayta
                resp = await _openai_call(p, model, max_tokens, system, msgs[-1:], tools)
            else:
                raise
        dt = time.monotonic() - t0
        note_speed(p["name"], dt)
        _cooldown.pop(p["name"], None)
        _fails.pop(p["name"], None)
        log.info("LLM %s %.1fs", p["name"], dt)
        return resp

    async def create(self, model=None, max_tokens=1024, system=None, messages=None, tools=None, **kw):
        """Eng tez AI birinchi so'raladi; u HEDGE vaqtida javob bermasa keyingisi ham parallel so'raladi —
        qaysi biri birinchi javob bersa o'sha olinadi, qolganlari bekor qilinadi. Xato bo'lsa darhol keyingisi."""
        last: Exception | None = None
        order = _ordered(providers())
        if not order:
            raise RuntimeError("AI kaliti ulanmagan (ANTHROPIC_API_KEY yoki GEMINI_API_KEY)")
        running: dict = {}
        nxt = 0

        def launch():
            nonlocal nxt
            p = order[nxt]
            quick = nxt < len(order) - 1           # oxirgisi emas — band bo'lsa darhol keyingisiga
            nxt += 1
            t = asyncio.ensure_future(self._one(p, model, max_tokens, system, messages, tools, quick))
            running[t] = p
            return p

        try:
            p_last = launch()
            while running:
                timeout = _hedge_after(p_last["name"]) if nxt < len(order) else None
                done, _ = await asyncio.wait(running, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
                if not done:                         # sekin — keyingi AI ni ham ishga tushiramiz
                    p_last = launch()
                    log.info("LLM javob sekin — %s ham parallel so'raldi", p_last["name"])
                    continue
                for t in done:
                    running.pop(t)
                    if t.exception() is None:
                        return t.result()
                    last = t.exception()     # har qanday xato — boshqa AI baribir javob berishi mumkin
                if nxt < len(order):
                    p_last = launch()            # biri yiqildi — darhol keyingisi
        finally:
            for t in running:
                t.cancel()
        if last:
            raise last
        raise RuntimeError("AI kaliti ulanmagan (ANTHROPIC_API_KEY yoki GEMINI_API_KEY)")


class Router:
    messages = _Messages()


router = Router()
