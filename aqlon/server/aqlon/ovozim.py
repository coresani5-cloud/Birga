"""Boshliqning o'z ovozi: MUDIR javoblari (Edge/ElevenLabs MP3) boshliq tembriga o'giriladi — server tomonda, shuning uchun
ilova, Telegram, telefon va kompyuter agentida bir xil.

O'girish — Hugging Face'dagi ochiq, tekin ovoz o'girish xizmatlari (Gradio API) orqali, navbat bilan:
  1) Seed-VC (ZeroGPU, tez; `HF_TOKEN` qo'yilsa boshliq akkauntining tekin GPU kvotasi ishlatiladi),
  2) OpenVoice (CPU, kvotasiz, sekinroq) — zaxira.
`AQLON_OVOZ_SPACES` (vergul bilan `egasi/nomi`) bilan ro'yxatni almashtirish mumkin.

`kv conn:ovozim` (doimiy omborda): {"ref": base64 OGG/Opus ≤18 s, "yoqiq": true, "soniya": n, "sana": ...}.
Namunaning faqat qisqa (≈40 KB) bo'lagi saqlanadi. Xizmat javob bermasa asl ovoz qaytadi — javob jim qolmaydi.
"""
import asyncio
import base64
import json
import logging
import os
import subprocess
import time

import httpx

from . import db

log = logging.getLogger("mudir.ovozim")
KV = "conn:ovozim"
SPACES = ("Plachta/Seed-VC",)   # tekshirilgan; boshqalarini AQLON_OVOZ_SPACES bilan qo'shish mumkin
REF_SEC = 18                 # Seed-VC namunani 25 s gacha kesadi; vault qiymati ≤64 KB
MAX_MP3 = 1_500_000          # ~3 daqiqa — undan uzunini o'girmaymiz (sekin bo'ladi)
BUDGET = 45                  # suhbat javobi uchun jami kutish (s)
_fail: dict[str, float] = {}  # xizmat -> qachongacha chaqirilmaydi
_api: dict[str, tuple] = {}   # xizmat -> (api_name, [parametrlar]) keshi
last: dict = {}               # oxirgi o'girish: xizmat, soniya, xato — Sozlamalarda ko'rsatiladi


def spaces() -> list[str]:
    env = os.getenv("AQLON_OVOZ_SPACES", "")
    return [s.strip() for s in env.split(",") if s.strip()] or list(SPACES)


def _base(space: str) -> str:
    return "https://" + space.lower().replace("/", "-").replace("_", "-").replace(".", "-") + ".hf.space"


def _headers() -> dict:
    t = os.getenv("HF_TOKEN", "")
    return {"Authorization": f"Bearer {t}"} if t else {}


def get() -> dict:
    return db.kv_get(KV) or {}


def active() -> bool:
    d = get()
    return bool(d.get("ref") and d.get("yoqiq", True))


def public() -> dict:
    d = get()
    return {"bor": bool(d.get("ref")), "yoqiq": bool(d.get("ref") and d.get("yoqiq", True)),
            "soniya": d.get("soniya"), "sana": d.get("sana"), "xizmatlar": spaces(),
            "hf_token": bool(os.getenv("HF_TOKEN")), "oxirgi": dict(last)}


# ------------------------------------------------------------------ audio (ffmpeg)
def _ffmpeg(data: bytes, args: list[str], timeout: int = 90) -> bytes:
    import imageio_ffmpeg
    p = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0", *args, "pipe:1"],
                       input=data, capture_output=True, timeout=timeout)
    if p.returncode or not p.stdout:
        raise ValueError(p.stderr.decode(errors="ignore")[-200:] or "ffmpeg")
    return p.stdout


def _duration(data: bytes) -> float:
    pcm = _ffmpeg(data, ["-ac", "1", "-ar", "8000", "-f", "s16le"])
    return len(pcm) / 16000


def make_ref(data: bytes) -> tuple[bytes, float]:
    """Namunadan jimliklarni olib, eng ko'pi 18 s lik OGG/Opus (16 kbit/s) yasaydi."""
    total = _duration(data)
    if total < 8:
        raise ValueError(f"Namuna juda qisqa ({total:.0f} s) — kamida 15–30 soniya gapiring")
    clean = _ffmpeg(data, ["-ac", "1", "-ar", "24000", "-af",
                           "highpass=f=70,silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:"
                           "stop_duration=0.6:stop_threshold=-45dB,loudnorm=I=-18", "-f", "wav"])
    start = 1.0 if _duration(clean) > REF_SEC + 2 else 0.0
    ogg = _ffmpeg(clean, ["-ss", str(start), "-t", str(REF_SEC), "-c:a", "libopus", "-b:a", "16k", "-ac", "1", "-f", "ogg"])
    return ogg, round(total, 1)


def _wav(data: bytes) -> bytes:
    return _ffmpeg(data, ["-ac", "1", "-ar", "22050", "-f", "wav"])


def _mp3(data: bytes) -> bytes:
    return _ffmpeg(data, ["-ac", "1", "-ar", "24000", "-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3"])


async def learn(data: bytes, filename: str = "namuna.wav") -> dict:
    try:
        ogg, sec = await asyncio.to_thread(make_ref, data)
    except ValueError as e:
        msg = str(e)
        return {"ok": False, "error": msg if "qisqa" in msg else "Audio fayl o'qilmadi — boshqa formatda (wav/mp3/m4a) yuboring"}
    except Exception as e:  # noqa
        log.warning("Namuna xatosi: %s", e)
        return {"ok": False, "error": "Audio fayl o'qilmadi — boshqa formatda (wav/mp3/m4a) yuboring"}
    d = get()
    d.update({"ref": base64.b64encode(ogg).decode(), "soniya": sec, "sana": db.now(), "yoqiq": True})
    d.pop("se", None)
    db.kv_set(KV, d)
    db.audit("boshliq", "ovozim_namuna", {"soniya": sec, "kb": len(ogg) // 1024})
    return {"ok": True, **public()}


def set_opts(yoqiq: bool | None = None, **_) -> dict:
    d = get()
    if not d.get("ref"):
        return {"ok": False, "error": "Avval ovoz namunasini yuklang"}
    if yoqiq is not None:
        d["yoqiq"] = bool(yoqiq)
    db.kv_set(KV, d)
    return {"ok": True, **public()}


def remove() -> dict:
    db.kv_del(KV)
    db.audit("boshliq", "ovozim_ochirildi", {})
    return {"ok": True, **public()}


# ------------------------------------------------------------------ Gradio API (Hugging Face Space)
def _is_ref(p: dict) -> bool:
    s = (str(p.get("label", "")) + " " + str(p.get("parameter_name", ""))).lower()
    return any(w in s for w in ("reference", "参考", "target", "speaker", "ref_"))


def _is_audio(p: dict) -> bool:
    return p.get("component") == "Audio" or "file" in json.dumps(p.get("python_type", {})).lower()


async def _endpoint(c: httpx.AsyncClient, space: str) -> tuple[str, list]:
    if space in _api:
        return _api[space]
    r = await c.get(_base(space) + "/gradio_api/info", headers=_headers())
    r.raise_for_status()
    best = None
    for name, ep in (r.json().get("named_endpoints") or {}).items():
        ps = ep.get("parameters") or []
        if sum(_is_audio(p) for p in ps) == 2 and (best is None or len(ps) < len(best[1])):
            best = (name.lstrip("/"), ps)
    if not best:
        raise RuntimeError("ovoz o'girish usuli topilmadi")
    _api[space] = best
    return best


async def _upload(c: httpx.AsyncClient, base: str, name: str, data: bytes) -> dict:
    r = await c.post(base + "/gradio_api/upload", files={"files": (name, data, "audio/wav")}, headers=_headers())
    r.raise_for_status()
    path = r.json()[0]
    return {"path": path, "orig_name": name, "meta": {"_type": "gradio.FileData"}}


def _out_file(data) -> str | None:
    items = data if isinstance(data, list) else [data]
    for it in reversed(items):                         # oxirgisi — to'liq natija (Seed-VC: [oqim, to'liq])
        if isinstance(it, dict) and (it.get("url") or it.get("path")):
            return it.get("url") or it.get("path")
    return None


async def _space_convert(space: str, src_wav: bytes, ref_wav: bytes, timeout: float) -> bytes:
    base = _base(space)
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10), follow_redirects=True) as c:
        api, params = await _endpoint(c, space)
        src = await _upload(c, base, "javob.wav", src_wav)
        ref = await _upload(c, base, "boshliq.wav", ref_wav)
        files = [i for i, p in enumerate(params) if _is_audio(p)]
        ref_i = next((i for i in files if _is_ref(params[i])), files[1])
        data = [p.get("parameter_default") for p in params]
        for i in files:
            data[i] = ref if i == ref_i else src
        r = await c.post(f"{base}/gradio_api/call/{api}", json={"data": data}, headers=_headers())
        r.raise_for_status()
        ev = r.json()["event_id"]
        result, err = None, None
        async with c.stream("GET", f"{base}/gradio_api/call/{api}/{ev}", headers=_headers()) as s:
            kind = ""
            async for line in s.aiter_lines():
                if line.startswith("event:"):
                    kind = line[6:].strip()
                elif line.startswith("data:"):
                    payload = line[5:].strip()
                    if kind == "error":
                        err = payload[:200] or "xato"
                    elif kind in ("complete", "generating") and payload not in ("", "null"):
                        try:
                            result = json.loads(payload)
                        except ValueError:
                            pass
                    if kind in ("complete", "error"):
                        break
        if err:
            raise RuntimeError(f"xizmat xatosi: {err}")
        url = _out_file(result)
        if not url:
            raise RuntimeError("natija bo'sh")
        if not url.startswith("http"):
            url = f"{base}/gradio_api/file={url}"
        a = await c.get(url, headers=_headers())
        a.raise_for_status()
        return a.content


async def convert(mp3: bytes | None, src: str = "", force: bool = False, budget: float = BUDGET) -> bytes | None:
    """MP3 ni boshliq ovoziga o'giradi. Yoqilmagan, hamma xizmat band yoki juda uzun bo'lsa — None (asl ovoz ishlatiladi)."""
    d = get()
    if not mp3 or not d.get("ref") or (not d.get("yoqiq", True) and not force) or len(mp3) > MAX_MP3:
        return None
    try:
        src_wav, ref_wav = await asyncio.to_thread(_wav, mp3), await asyncio.to_thread(_wav, base64.b64decode(d["ref"]))
    except Exception as e:  # noqa
        log.warning("Ovozim: audio tayyorlanmadi: %s", e)
        return None
    t_end = time.monotonic() + budget
    for sp in spaces():
        left = t_end - time.monotonic()
        if left < 8 or (not force and time.monotonic() < _fail.get(sp, 0)):
            continue
        t0 = time.monotonic()
        try:
            out = await asyncio.wait_for(_space_convert(sp, src_wav, ref_wav, left), left)
            out = await asyncio.to_thread(_mp3, out)
            sec = round(time.monotonic() - t0, 1)
            log.info("Ovozim: %s %.1fs", sp, sec)
            _fail.pop(sp, None)
            last.update({"xizmat": sp, "soniya": sec, "xato": None, "vaqt": db.now()})
            return out
        except Exception as e:  # noqa
            msg = f"{type(e).__name__}: {str(e)[:160]}"
            quota = "quota" in msg.lower() or "gpu" in msg.lower() and "exceed" in msg.lower()
            _fail[sp] = time.monotonic() + (1800 if quota else 180)
            _api.pop(sp, None)
            last.update({"xizmat": sp, "soniya": round(time.monotonic() - t0, 1), "xato": msg, "vaqt": db.now()})
            log.warning("Ovozim: %s ishlamadi (%s)", sp, msg)
    return None


async def wake():
    """Xizmatlar uxlab qolmasin (bepul Space 48 soat so'rovsiz uxlaydi) — faqat ovoz qo'yilgan bo'lsa."""
    if not get().get("ref"):
        return
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
        for sp in spaces():
            try:
                await c.get(_base(sp) + "/gradio_api/info", headers=_headers())
            except Exception:  # noqa
                pass


async def selftest():
    """`AQLON_OVOZ_SELFTEST=1` bo'lsa ishga tushganda bir marta: har xizmat Edge ovozlari bilan sinab ko'riladi (log)."""
    from . import voice
    try:
        import edge_tts  # noqa
        async def say(text, v):
            com = edge_tts.Communicate(text, v)
            buf = b""
            async for ch in com.stream():
                if ch["type"] == "audio":
                    buf += ch["data"]
            return buf
        ref = await say("Men bugun ertalab ishga erta keldim. Mijozlar bilan gaplashdim, keyin ombordagi qoldiqni "
                        "tekshirdim. Hammasi joyida, faqat ba'zi kranlar kam qolibdi, ularni buyurtma qilish kerak.",
                        "uz-UZ-MadinaNeural")
        src = await say("Assalomu alaykum! Bugungi savdo hisobotini tayyorladim.", voice.settings.edge_voice)
        rw, sw = await asyncio.to_thread(_wav, ref), await asyncio.to_thread(_wav, src)
    except Exception as e:  # noqa
        log.warning("Ovozim sinovi: Edge ovozi olinmadi: %s", e)
        return
    for sp in spaces():
        t0 = time.monotonic()
        try:
            out = await _space_convert(sp, sw, rw, 120)
            log.info("Ovozim sinovi OK: %s %.1fs, %d bayt", sp, time.monotonic() - t0, len(out))
        except Exception as e:  # noqa
            log.warning("Ovozim sinovi XATO: %s %.1fs %s: %s", sp, time.monotonic() - t0, type(e).__name__, str(e)[:300])
