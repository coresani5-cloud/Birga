"""Qurilma ekrani va kamerasi (kompyuter va telefon): rasmga olish, videoga yozish, jonli kuzatish, qulflash.

`manba`: "ekran" (standart) yoki "kamera" — kompyuter veb-kamerasi (`camera_photo`/`camera_record`), telefon — `photo`.

- Rasm: qurilmadan `screenshot` -> `media.save` -> fayl_id (ilovada ko'rsatiladi/yuklab olinadi, Telegramga yuboriladi).
- Video: kompyuter agentining `record_screen` amali (kadrlar qurilmada olinadi, tez); eski agent yoki telefon bo'lsa
  server ketma-ket `screenshot` so'raydi (1–3 kadr/s). Kadrlar serverda ffmpeg (imageio-ffmpeg) bilan MP4 ga yig'iladi.
- Jonli kuzatish: ilova `POST /api/pc/screenshot?pc=<nom>` ni kichik o'lcham/sifat bilan qayta-qayta so'raydi.
"""
import asyncio
import base64
import logging
import subprocess
import tempfile
import time
from pathlib import Path

from . import db, media
from .pc_hub import hub

log = logging.getLogger("aqlon.ekran")
MAX_SECONDS = 120
_busy: set = set()


def _img(res: dict) -> bytes | None:
    d = res.get("data") if isinstance(res, dict) else None
    if isinstance(d, dict) and d.get("image_b64"):
        try:
            return base64.b64decode(d["image_b64"])
        except Exception:  # noqa
            return None
    return None


def frame_action(name: str, manba: str = "ekran") -> str:
    """Bitta kadr olish amali: ekran -> screenshot; kamera -> kompyuterda camera_photo, telefonda photo."""
    if manba == "kamera":
        return "photo" if hub.kind(name) == "telefon" else "camera_photo"
    return "screenshot"


async def shot(name: str, max_width: int = 1600, manba: str = "ekran") -> dict:
    res = await hub.call(frame_action(name, manba), {"max_width": max_width, "quality": 80}, pc=name, timeout=40)
    data = _img(res)
    if not data:
        err = str(res.get("error") or "")
        if manba == "kamera" and ("Noma'lum amal" in err or "cv2" in err or "kamera moduli" in err):
            err = "Bu kompyuterdagi MUDIR eski — kamera uchun yangi MUDIR.exe ni o'rnating (Qurilmalar → O'rnatish)"
        return {"ok": False, "error": err or ("Kamera rasmi olinmadi" if manba == "kamera" else "Ekran rasmi olinmadi")}
    rid = media.save(data, "image/jpeg", f"{manba}-{res.get('pc') or name}-{db.now()[:16].replace(':', '-')}", "qurilma")
    db.audit("boshliq", f"{manba}_rasm", {"qurilma": res.get("pc") or name, "fayl_id": rid})
    return {"ok": True, "fayl_id": rid, "url": f"/api/file/{rid}", "qurilma": res.get("pc") or name,
            "image_b64": base64.b64encode(data).decode()}


def encode_mp4(frames: list[bytes], seconds: float) -> bytes:
    """JPEG kadrlar -> MP4 (H.264). Kadrlar soni / davomiylik = haqiqiy tezlik (video tezlashmaydi)."""
    import imageio_ffmpeg
    if not frames:
        raise ValueError("Kadr yo'q")
    fps = max(0.5, min(30.0, len(frames) / max(seconds, 0.5)))
    with tempfile.TemporaryDirectory() as td:
        for i, f in enumerate(frames):
            Path(td, f"{i:05d}.jpg").write_bytes(f)
        out = Path(td, "out.mp4")
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-framerate", f"{fps:.3f}",
               "-i", str(Path(td, "%05d.jpg")), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=10",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               str(out)]
        p = subprocess.run(cmd, capture_output=True, timeout=180)
        if p.returncode != 0 or not out.exists():
            raise RuntimeError("Video yig'ilmadi: " + p.stderr.decode(errors="ignore")[-300:])
        return out.read_bytes()


async def _frames_by_polling(name: str, seconds: float, max_width: int, act: str = "screenshot") -> list[bytes]:
    frames, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        t0 = time.monotonic()
        res = await hub.call(act, {"max_width": max_width, "quality": 55}, pc=name, timeout=30)
        data = _img(res)
        if data:
            frames.append(data)
        elif not frames and res.get("error"):
            raise RuntimeError(res["error"])
        await asyncio.sleep(max(0.0, 0.33 - (time.monotonic() - t0)))
    return frames


async def record(name: str, seconds: int = 15, fps: int = 5, manba: str = "ekran") -> dict:
    """Ekranni (yoki kamerani) `seconds` soniya videoga yozadi -> MP4 fayl_id."""
    seconds = max(3, min(int(seconds or 15), MAX_SECONDS))
    if name not in hub.agents:
        return {"ok": False, "error": f"'{name}' qurilmasi hozir ulanmagan"}
    key = f"{name}:{manba}"
    if key in _busy:
        return {"ok": False, "error": "Bu qurilmada hozir yozilmoqda — tugashini kuting"}
    _busy.add(key)
    cam = manba == "kamera"
    t0 = time.monotonic()
    try:
        frames: list[bytes] = []
        if hub.kind(name) != "telefon":
            res = await hub.call("camera_record" if cam else "record_screen",
                                 {"sekund": seconds, "fps": 10 if cam else fps, "max_width": 960 if cam else 1100},
                                 pc=name, timeout=seconds + 60)
            d = res.get("data") if res.get("ok") else None
            if isinstance(d, dict) and d.get("frames"):
                frames = [base64.b64decode(x) for x in d["frames"]]
            elif res.get("error") and "Noma'lum amal" not in str(res.get("error")):
                return {"ok": False, "error": res["error"]}
            elif cam and res.get("error"):
                return {"ok": False, "error": "Bu kompyuterdagi MUDIR eski — kamera uchun yangi MUDIR.exe ni o'rnating"}
        real = seconds
        if not frames:                                   # telefon yoki eski kompyuter agenti
            frames = await _frames_by_polling(name, seconds, 900 if hub.kind(name) == "telefon" else 1100,
                                              frame_action(name, manba))
            real = time.monotonic() - t0
        if not frames:
            return {"ok": False, "error": "Ekrandan kadr olinmadi"}
        mp4 = await asyncio.to_thread(encode_mp4, frames, real)
        rid = media.save(mp4, "video/mp4", f"{manba}-video-{name}-{db.now()[:16].replace(':', '-')}.mp4", "qurilma")
        db.audit("boshliq", f"{manba}_video", {"qurilma": name, "soniya": seconds, "kadr": len(frames)})
        return {"ok": True, "fayl_id": rid, "url": f"/api/file/{rid}", "qurilma": name, "soniya": seconds, "manba": manba,
                "kadrlar": len(frames), "hajm_kb": len(mp4) // 1024}
    except Exception as e:  # noqa
        log.warning("ekran video xatosi (%s): %s", name, e)
        return {"ok": False, "error": f"Video yozilmadi: {str(e)[:200]}"}
    finally:
        _busy.discard(key)


async def lock(name: str) -> dict:
    res = await hub.call("lock", {}, pc=name, timeout=30)
    db.audit("boshliq", "qurilma_qulf", {"qurilma": name, "ok": res.get("ok")})
    return res
