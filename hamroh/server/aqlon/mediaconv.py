"""Telegram uchun media aylantirish (ffmpeg — imageio-ffmpeg paketi ichida keladi, alohida o'rnatish shart emas).

* yumaloq video (video_note): kvadrat, 640x640 gacha, 60 soniyagacha, H.264 + AAC
* ovozli xabar (voice): OGG/Opus, mono
"""
import logging
import os
import subprocess
import tempfile

log = logging.getLogger("aqlon.mediaconv")


def _ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run(args: list[str], data: bytes, suffix: str, out_suffix: str, timeout: int = 180, pre: list[str] | None = None) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in" + suffix), os.path.join(d, "out" + out_suffix)
        with open(src, "wb") as f:
            f.write(data)
        p = subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", *(pre or []), "-i", src, *args, dst], capture_output=True, timeout=timeout)
        if p.returncode != 0 or not os.path.exists(dst):
            raise RuntimeError("ffmpeg: " + p.stderr.decode(errors="ignore")[-300:])
        with open(dst, "rb") as f:
            return f.read()


def round_video(data: bytes, size: int = 512, suffix: str = ".mp4") -> bytes:
    """Istalgan videoni Telegram yumaloq videosiga: markazdan kvadrat kesish, 60 soniyagacha."""
    vf = f"crop='min(iw,ih)':'min(iw,ih)',scale={size}:{size},setsar=1"
    return _run(["-t", "59", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart"], data, suffix, ".mp4")


def image_to_round_video(img: bytes, seconds: int = 6, size: int = 512) -> bytes:
    """Rasmdan sekin yaqinlashuvchi (Ken Burns) yumaloq video."""
    frames = seconds * 25
    vf = (f"scale=1600:1600:force_original_aspect_ratio=increase,crop=1600:1600,"
          f"zoompan=z='min(zoom+0.0012,1.25)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={size}x{size}:fps=25")
    return _run(["-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart"], img, ".jpg", ".mp4", pre=["-loop", "1"])


def talking_round_video(img: bytes, audio: bytes | None, size: int = 512, audio_suffix: str = ".mp3") -> bytes:
    """Rasm (HAMROH yuzi) + ovoz -> Telegram yumaloq video xabari: sekin yaqinlashish, ovoz tugaguncha (max 59 s)."""
    secs = min(59.0, (duration(audio, audio_suffix) if audio else 0) or 5.0) + 0.3
    frames = int(secs * 25)
    vf = (f"scale=1200:1200:force_original_aspect_ratio=increase,crop=1200:1200,"
          f"zoompan=z='min(zoom+0.0008,1.15)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={size}x{size}:fps=25")
    with tempfile.TemporaryDirectory() as d:
        im, au, out = os.path.join(d, "in.png"), os.path.join(d, "a" + audio_suffix), os.path.join(d, "out.mp4")
        with open(im, "wb") as f:
            f.write(img)
        args = [_ffmpeg(), "-y", "-loglevel", "error", "-loop", "1", "-i", im]
        if audio:
            with open(au, "wb") as f:
                f.write(audio)
            args += ["-i", au]
        args += ["-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p"]
        if audio:
            args += ["-c:a", "aac", "-b:a", "64k", "-shortest"]
        args += ["-movflags", "+faststart", out]
        p = subprocess.run(args, capture_output=True, timeout=180)
        if p.returncode != 0 or not os.path.exists(out):
            raise RuntimeError("ffmpeg: " + p.stderr.decode(errors="ignore")[-300:])
        with open(out, "rb") as f:
            return f.read()


def duration(data: bytes, suffix: str = ".mp4") -> float:
    """Media davomiyligi (soniya) — ffmpeg chiqishidan; topilmasa 0."""
    import re
    try:
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in" + suffix)
            with open(src, "wb") as f:
                f.write(data)
            p = subprocess.run([_ffmpeg(), "-i", src], capture_output=True, timeout=30)
        m = re.search(rb"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
        return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    except Exception:  # noqa
        return 0.0


def to_voice(data: bytes, suffix: str = ".mp3") -> bytes:
    """Har qanday audio (yoki videoning ovozi) -> Telegram ovozli xabari (OGG/Opus)."""
    return _run(["-vn", "-ac", "1", "-c:a", "libopus", "-b:a", "48k", "-application", "voip"], data, suffix, ".ogg")


def ext(mime: str, name: str = "") -> str:
    if name and "." in name:
        return "." + name.rsplit(".", 1)[-1].lower()[:5]
    return {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm", "audio/mpeg": ".mp3", "audio/ogg": ".ogg",
            "audio/wav": ".wav", "audio/mp4": ".m4a", "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(mime, ".bin")
