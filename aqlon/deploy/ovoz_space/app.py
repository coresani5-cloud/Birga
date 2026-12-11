"""MUDIR ovoz xizmati: boshliq ovozi tembrini (OpenVoice v2) har qanday MP3/WAV javobga o'tkazadi.

POST /se       (file)                      -> {"se": base64 float16[256], "soniya": n}
POST /convert  (file, se, tau, src, fmt)   -> audio/mpeg (yoki audio/wav)
GET  /healthz                              -> {"ok": true, "tayyor": bool}
MUDIR_KEY muhit o'zgaruvchisi qo'yilsa — "x-mudir-key" sarlavhasi talab qilinadi.
"""
import base64
import os
import subprocess
import threading
import time

import numpy as np
import torch
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from huggingface_hub import hf_hub_download

from openvoice.converter import Converter

torch.set_num_threads(max(1, os.cpu_count() or 2))
app = FastAPI(title="MUDIR ovoz")
_conv: Converter | None = None
_load = threading.Lock()
_work = threading.Lock()                  # CPU bitta — bir vaqtda bitta o'girish
_src: dict[str, torch.Tensor] = {}        # manba ovoz tembri keshi (masalan "edge:uz-UZ-SardorNeural")
KEY = os.getenv("MUDIR_KEY", "")
MAX_IN = 12 * 1024 * 1024


def conv() -> Converter:
    global _conv
    with _load:
        if _conv is None:
            cfg = hf_hub_download("myshell-ai/OpenVoiceV2", "converter/config.json")
            ck = hf_hub_download("myshell-ai/OpenVoiceV2", "converter/checkpoint.pth")
            _conv = Converter(cfg, ck)
    return _conv


@app.on_event("startup")
def _warm():
    threading.Thread(target=conv, daemon=True).start()


def _auth(k: str | None):
    if KEY and k != KEY:
        raise HTTPException(401, "kalit noto'g'ri")


def _decode(data: bytes, sr: int) -> np.ndarray:
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", str(sr), "pipe:1"],
                       input=data, capture_output=True, timeout=120)
    if p.returncode or not p.stdout:
        raise HTTPException(400, "Audio o'qilmadi: " + p.stderr.decode(errors="ignore")[:200])
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def _encode(audio: np.ndarray, sr: int, fmt: str) -> bytes:
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
    args = ["-f", "mp3", "-b:a", "64k"] if fmt == "mp3" else ["-f", "wav"]
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "pipe:0", *args, "pipe:1"],
                       input=pcm, capture_output=True, timeout=120)
    if p.returncode:
        raise HTTPException(500, "Kodlash xatosi")
    return p.stdout


def se_b64(se: torch.Tensor) -> str:
    return base64.b64encode(se.reshape(-1).cpu().numpy().astype(np.float16).tobytes()).decode()


def b64_se(s: str) -> torch.Tensor:
    try:
        a = np.frombuffer(base64.b64decode(s), dtype=np.float16).astype(np.float32)
    except Exception:
        raise HTTPException(400, "se noto'g'ri")
    if a.size != 256:
        raise HTTPException(400, "se uzunligi 256 emas")
    return torch.from_numpy(a.copy()).view(1, 256, 1)


@app.get("/")
@app.get("/healthz")
def health():
    return {"ok": True, "tayyor": _conv is not None, "manbalar": list(_src)}


@app.post("/se")
async def se(file: UploadFile = File(...), x_mudir_key: str | None = Header(None)):
    _auth(x_mudir_key)
    data = await file.read()
    if len(data) > MAX_IN * 3:
        raise HTTPException(413, "Fayl juda katta")
    c = conv()
    audio = _decode(data, c.sr)[: c.sr * 300]
    if len(audio) < c.sr * 5:
        raise HTTPException(400, "Namuna juda qisqa — kamida 10 soniya gapiring")
    with _work:
        g = c.extract_se(audio)
    return {"se": se_b64(g), "soniya": round(len(audio) / c.sr, 1)}


@app.post("/convert")
async def convert(file: UploadFile = File(...), se: str = Form(...), tau: float = Form(0.3), src: str = Form(""),
                  fmt: str = Form("mp3"), x_mudir_key: str | None = Header(None)):
    _auth(x_mudir_key)
    data = await file.read()
    if len(data) > MAX_IN:
        raise HTTPException(413, "Audio juda katta")
    c = conv()
    t0 = time.monotonic()
    audio = _decode(data, c.sr)
    tgt = b64_se(se)
    with _work:
        s = _src.get(src) if src else None
        if s is None:
            s = c.extract_se(audio)
            if src:
                _src[src] = s
        out = c.convert(audio, s, tgt, tau=min(max(tau, 0.0), 1.0))
    body = _encode(out, c.sr, "wav" if fmt == "wav" else "mp3")
    return Response(body, media_type="audio/wav" if fmt == "wav" else "audio/mpeg",
                    headers={"x-soniya": f"{time.monotonic() - t0:.2f}", "x-audio": f"{len(out) / c.sr:.1f}"})
