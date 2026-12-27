"""CCTV kameralar (Seetong / TOPSEE va boshqa DVR/NVR) — ofis kompyuteridagi MUDIR agenti orqali.

DVR lokal tarmoqda, server esa bulutda — shuning uchun hamma ish DVR bilan bitta tarmoqdagi kompyuter agentida
(`pc_agent/mudir_cctv.py`): RTSP/ONVIF bilan ulanish, hozirgi kadr, har N soniyada arxiv kadri, vaqt oralig'idagi kadrlar.

Sozlama `kv conn:cctv` (doimiy omborda): {qurilma, ip, port, http_port, login, kanallar, oraliq, hajm_gb, url, ijro_url,
nomlar {"1": "Kassa", ...}}. **Parol serverda saqlanmaydi** — faqat agentga bir marta `config` xabarida yuboriladi va u
o'z config.json iga yozadi.
"""
import base64
import json
import logging
import re
from datetime import datetime

from . import db, media
from .pc_hub import hub

log = logging.getLogger("aqlon.cctv")
KEY = "conn:cctv"
_GLOG = [0.0]
_DOWN: dict = {}
FIELDS = ("qurilma", "ip", "port", "http_port", "login", "kanallar", "oraliq", "hajm_gb", "url", "ijro_url", "utc")


def cfg() -> dict:
    c = db.kv_get(KEY) or {}
    c.setdefault("nomlar", {})
    c.setdefault("kanallar", 4)
    if c.get("oraliq") in (None, 60):        # eski standart 60 s juda siyrak edi — 10 s
        c["oraliq"] = 10
    if c.get("hajm_gb") in (None, 3):
        c["hajm_gb"] = 25
    return c


def public() -> dict:
    c = cfg()
    t = c.get("tashqi") or {}
    return {**{k: c.get(k) for k in FIELDS}, "nomlar": c.get("nomlar") or {}, "sozlangan": bool(c.get("ip")),
            "kameralar": cameras(), "ofis_ip": db.kv_get("ofis_ip") or "",
            "tashqi": {"host": t.get("host", ""), "portlar": t.get("portlar") or {}, "login": t.get("login", "admin"),
                       "parol_bor": bool(t.get("parol")), "ichki": t.get("ichki") or {}, "yollar_bor": sorted((t.get("yollar") or {}).keys()),
                       "ishladi": t.get("ishladi") or []}}


def cameras() -> list[dict]:
    c = cfg()
    n = int(c.get("kanallar") or 0)
    names = c.get("nomlar") or {}
    return [{"kanal": i, "nom": names.get(str(i)) or f"{i}-kamera"} for i in range(1, n + 1)]


def _agent_cfg(c: dict, parol: str = "") -> dict:
    out = {k: c.get(k) for k in FIELDS if k != "qurilma" and c.get(k) not in (None, "")}
    if parol:
        out["parol"] = parol
    return out


def _dev(c: dict | None = None) -> str | None:
    c = c or cfg()
    want = c.get("qurilma")
    if want:
        found = hub.find(want)
        if found:
            return found
    return hub.pick("kompyuter")


async def push(name: str, ws, parol: str = "") -> None:
    """Ulanishda: sozlangan kompyuterga CCTV sozlamasi (parolsiz — agentdagi parol saqlanib qoladi)."""
    c = cfg()
    if not c.get("ip"):
        return
    if c.get("qurilma") and hub.find(c["qurilma"]) != name:
        return
    if not c.get("qurilma") and hub.kind(name) == "telefon":
        return
    try:
        await ws.send_text(json.dumps({"type": "config", "cctv": _agent_cfg(c, parol)}))
    except Exception:  # noqa
        pass


async def save(body: dict) -> dict:
    c = cfg()
    for k in FIELDS:
        if k in body:
            v = body[k]
            if k in ("port", "http_port", "kanallar", "oraliq", "utc"):
                v = int(v or 0)
            if k == "hajm_gb":
                v = float(v or 3)
            c[k] = v.strip() if isinstance(v, str) else v
    c["kanallar"] = max(1, min(int(c.get("kanallar") or 4), 64))
    c["oraliq"] = max(0, min(int(c.get("oraliq") or 0), 3600))
    if isinstance(body.get("nomlar"), dict):
        c["nomlar"] = {str(k): str(v).strip()[:40] for k, v in body["nomlar"].items() if str(v).strip()}
    if c.get("ip") and not re.match(r"^[\w.\-]+$", str(c["ip"])):
        return {"ok": False, "error": "IP manzil noto'g'ri (masalan 192.168.1.108)"}
    db.kv_set(KEY, c)
    db.audit("boshliq", "cctv_sozlama", {k: c.get(k) for k in ("ip", "kanallar", "oraliq", "qurilma")})
    dev = _dev(c)
    sent = False
    if dev and c.get("ip"):
        ws = hub.agents.get(dev)
        if ws:
            await ws.send_text(json.dumps({"type": "config", "cctv": _agent_cfg(c, str(body.get("parol") or ""))}))
            sent = True
    return {"ok": True, "sozlama": public(), "kompyuter": dev, "yuborildi": sent,
            **({} if sent else {"eslatma": "Ofis kompyuteri hozir ulanmagan — sozlama u ulanganda yuboriladi (parolni o'shanda qayta kiriting)."})}


def _grow(n) -> None:
    """Kompyuter tarmoqdan ko'proq kamera topgan bo'lsa — kameralar sonini oshiramiz (ilova hammasini ko'rsatsin)."""
    try:
        n = min(int(n or 0), 64)
    except (TypeError, ValueError):
        return
    c = cfg()
    if n > 0 and n != int(c.get("kanallar") or 0):      # kompyuter haqiqatda nechta kamera borligini biladi
        c["kanallar"] = n
        db.kv_set(KEY, c)
        log.info("CCTV: kameralar soni %s (kompyuter topgani)", n)


def _no_pc() -> dict:
    return {"ok": False, "error": "DVR bilan bitta tarmoqdagi ofis kompyuteri MUDIR ga ulanmagan. Kompyuterda MUDIR ishlab turganini "
                                  "tekshiring (Qurilmalar)."}


def _old(res: dict) -> dict:
    err = str(res.get("error") or "")
    if "Noma'lum amal" in err:
        res["error"] = "Kompyuterdagi MUDIR eski — u 5 daqiqa ichida o'zi yangilanadi (yoki Qurilmalar → ⬆️ Yangilash), keyin qayta urining."
    return res


async def call(action: str, params: dict | None = None, timeout: float = 90) -> dict:
    dev = _dev()
    if not dev:
        return _no_pc()
    return _old(await hub.call(action, params or {}, pc=dev, timeout=timeout))


async def scan() -> dict:
    r = await call("cctv_scan", timeout=60)
    return {"ok": r.get("ok"), **(r.get("data") or {}), **({"error": r["error"]} if not r.get("ok") else {}), "kompyuter": r.get("pc")}


async def test(parol: str = "") -> dict:
    c = cfg()
    if not c.get("ip"):
        return {"ok": False, "error": "Avval DVR IP manzilini kiriting"}
    r = await call("cctv_test", {"cctv": _agent_cfg(c, parol), "kanallar": c.get("kanallar")}, timeout=480)
    if not r.get("ok"):
        return r
    d = r.get("data") or {}
    _grow(d.get("kanallar"))
    out = {"ok": bool(d.get("ishladi")), **{k: v for k, v in d.items() if k != "image_b64"}}
    log.info("CCTV tekshiruv: ishladi=%s ishlamadi=%s usul=%s yollar=%s onvif=%s/%s %ss", d.get("ishladi"), d.get("ishlamadi"),
             d.get("usul"), d.get("yollar"), d.get("onvif_port"), d.get("onvif_xato"), d.get("soniya"))
    if d.get("image_b64"):
        rid = media.save(base64.b64decode(d["image_b64"]), "image/jpeg", "cctv-sinov", "cctv")
        out.update(fayl_id=rid, url=f"/api/file/{rid}")
    return out


async def replay_video(ch: int, nom: str, t1: str, t2: str, soni: int = 6) -> dict:
    """Qattiq diskdagi (registrator) yoki kamera xotira kartasidagi haqiqiy yozuv -> MP4 (haqiqiy tezlikda) + rasmlar."""
    sek = (datetime.strptime(t2, "%Y-%m-%d %H:%M") - datetime.strptime(t1, "%Y-%m-%d %H:%M")).total_seconds()
    r = await call("cctv_replay", {"kanal": ch, "dan": t1, "gacha": t2, "fps": 4 if sek <= 120 else 2},
                   timeout=min(sek, 300) * 1.5 + 150)
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error")}
    d = r.get("data") or {}
    if len(d.get("video") or []) < 2:
        return {"ok": False, "error": "yozuvdan kadr kelmadi"}
    from .ekran import encode_mp4
    try:
        mp4 = encode_mp4([base64.b64decode(x) for x in d["video"]], float(d.get("sekund") or sek))
    except Exception as e:  # noqa
        return {"ok": False, "error": f"video yig'ilmadi: {e}"}
    vid = media.save(mp4, "video/mp4", f"cctv-{nom}-{t1[:10]}_{t1[11:16].replace(':', '')}-yozuv.mp4", "cctv")
    ids = [media.save(base64.b64decode(x), "image/jpeg", f"cctv-{nom}-{t1[:10]}-{i + 1}.jpg", "cctv")
           for i, x in enumerate((d.get("rasmlar") or [])[:max(1, min(int(soni or 6), 6))])]
    db.audit("boshliq", "cctv_yozuv", {"kanal": ch, "dan": t1, "gacha": t2, "qurilma": d.get("qurilma")})
    return {"ok": True, "kamera": nom, "kanal": ch, "dan": d.get("dan") or t1, "gacha": d.get("gacha") or t2, "manba": "yozuv",
            "qurilma": d.get("qurilma"), "yozuv": d.get("yozuv"), "sekund": d.get("sekund"), "video_fayl_id": vid,
            "fayl_idlar": [vid] + ids, "fayl_id": vid,
            "izoh": f"Haqiqiy yozuv {d.get('qurilma')} qurilmasining xotirasidan (qattiq disk / xotira kartasi)."}


async def recordings() -> dict:
    """Yozuvlar qaysi qurilmada saqlanadi (registrator HDD yoki kamera xotira kartasi)."""
    r = await call("cctv_yozuvlar", timeout=120)
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error")}
    d = r.get("data") or {}
    q = d.get("qurilmalar") or []
    return {"ok": True, "qurilmalar": q, "xatolar": d.get("xatolar") or {},
            "xulosa": (f"Yozuv {len(q)} ta qurilmada topildi: " + "; ".join(f"{x['ip']} ({x['soni']} ta yozuv, {x.get('dan', '')[:10]} dan)" for x in q))
            if q else "Hech bir kamera yoki registrator ONVIF orqali yozuvni bermadi (Profile G yo'q yoki o'chiq). "
                      "Yozuvlar faqat Seetong ilovasi → Playback da ko'rinadi; MUDIR o'z arxividagi kadrlardan foydalanadi."}


async def speakers() -> dict:
    """Qaysi kameralarda dinamik bor (ovoz yuborish mumkin)."""
    r = await call("cctv_dinamiklar", timeout=120)
    if not r.get("ok"):
        return {"ok": False, "error": _old(r).get("error")}
    d = r.get("data") or {}
    ok = [f"{_nom(k)}" for k in d.get("dinamikli") or []]
    log.info("CCTV dinamiklar: %s", [(x.get("kanal"), x.get("usul")) for x in d.get("kameralar") or [] if x.get("dinamik")])
    return {"ok": True, "dinamikli_kameralar": ok, "tafsilot": d.get("kameralar"),
            "xulosa": ("Dinamikli (gapirish mumkin): " + ", ".join(ok)) if ok else
                      "Hech bir kamera tashqaridan ovoz qabul qilmaydi (ONVIF ovoz kanali ham, XMeye porti ham yo'q)."}


async def _audio_diag(ch: int, nom: str):
    try:
        r = await call("cctv_ovoz_tahlil", {"kanal": ch}, timeout=120)
        log.info("CCTV ovoz tahlili (%s): %s", nom, json.dumps(r.get("data") if r.get("ok") else r.get("error"), ensure_ascii=False)[:1500])
    except Exception as e:  # noqa
        log.info("CCTV ovoz tahlili (%s): %s", nom, e)


async def talk(kamera, matn: str) -> dict:
    """Matnni ovozga aylantirib, kamera dinamigidan aytadi (kamerada ikki tomonlama ovoz bo'lsa)."""
    ch, cams = resolve(kamera)
    if not ch:
        return {"ok": False, "qaysi_kamera": True, "kameralar": cams, "korsatma": "Qaysi kamerada gapirish kerakligini so'rang."}
    matn = (matn or "").strip()[:600]
    if not matn:
        return {"ok": False, "error": "Nima deyish kerakligini yozing"}
    from . import voice
    mp3 = await voice.tts(matn)
    if not mp3:
        return {"ok": False, "error": "Ovoz yasab bo'lmadi (TTS ishlamadi)"}
    try:
        import subprocess
        import imageio_ffmpeg
        p = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "8000",
                            "-af", "volume=1.6,alimiter=limit=0.95", "-t", "60", "-f", "s16le", "pipe:1"],
                           input=mp3, capture_output=True, timeout=60)
        pcm = p.stdout
    except Exception as e:  # noqa
        return {"ok": False, "error": f"Ovozni tayyorlab bo'lmadi: {e}"}
    if len(pcm) < 1600:
        return {"ok": False, "error": "Ovoz bo'sh chiqdi"}
    r = await call("cctv_gapir", {"kanal": ch, "pcm": base64.b64encode(pcm).decode()}, timeout=len(pcm) / 16000 + 60)
    nom = _nom(ch)
    if not r.get("ok"):
        log.warning("CCTV gapirish (%s): %s", nom, str(r.get("error"))[:300])
        import asyncio as _a
        _a.create_task(_audio_diag(ch, nom))             # fonda: kamera ovozni qaysi yo'l bilan olishi mumkinligini aniqlash
        return {"ok": False, "kamera": nom, "error": _old(r).get("error")}
    log.info("CCTV gapirish (%s): %s", nom, r.get("data"))
    db.audit("boshliq", "cctv_gapir", {"kanal": ch, "matn": matn[:120]})
    return {"ok": True, "kamera": nom, "aytildi": matn, "sekund": (r.get("data") or {}).get("sekund")}


def resolve(kamera) -> tuple[int | None, list[dict]]:
    """Kamera raqami yoki nomi -> kanal. Topilmasa (None, ro'yxat)."""
    cams = cameras()
    if kamera in (None, "", 0, "0"):
        return (cams[0]["kanal"], cams) if len(cams) == 1 else (None, cams)
    s = str(kamera).strip().lower()
    m = re.match(r"^(\d+)", s)
    if m and 1 <= int(m.group(1)) <= len(cams):
        return int(m.group(1)), cams
    for cm in cams:
        if s in cm["nom"].lower() or cm["nom"].lower() in s:
            return cm["kanal"], cams
    return None, cams


async def snapshot(kamera) -> dict:
    ch, cams = resolve(kamera)
    if not cfg().get("ip") and not _tashqi():
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    if not ch:
        return {"ok": False, "qaysi_kamera": True, "kameralar": cams,
                "korsatma": "Boshliqdan qaysi kamera ekanini so'rang (raqami yoki nomi)."}
    r = await call("cctv_snapshot", {"kanal": ch}, timeout=60) if _agent_on() else {}
    d = r.get("data") or {}
    if (not r.get("ok") or not d.get("image_b64")) and _tashqi():
        img = await _direct(ch)
        if img:
            r, d = {"ok": True}, {"image_b64": base64.b64encode(img).decode()}
    if not r.get("ok") or not d.get("image_b64"):
        return {"ok": False, "error": r.get("error") or "Kadr olinmadi"}
    nom = next((c["nom"] for c in cams if c["kanal"] == ch), f"{ch}-kamera")
    rid = media.save(base64.b64decode(d["image_b64"]), "image/jpeg", f"cctv-{nom}-{db.now()[:16].replace(':', '-')}.jpg", "cctv")
    db.audit("boshliq", "cctv_rasm", {"kanal": ch})
    return {"ok": True, "kamera": nom, "kanal": ch, "fayl_id": rid, "url": f"/api/file/{rid}"}


def _when(sana: str, vaqt: str) -> str:
    sana = (sana or "").strip() or db.local_now().strftime("%Y-%m-%d")
    vaqt = (vaqt or "").strip()
    if re.match(r"^\d{1,2}$", vaqt):
        vaqt += ":00"
    return datetime.strptime(f"{sana} {vaqt}", "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M")


async def frames(kamera, sana: str, dan: str, gacha: str, soni: int = 8, video: bool = True) -> dict:
    """Kun va vaqt oralig'idagi kadrlar: `soni` ta rasm + qisqa tezlashtirilgan video (timelapse)."""
    if not cfg().get("ip"):
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    ch, cams = resolve(kamera)
    if not ch:
        return {"ok": False, "qaysi_kamera": True, "kameralar": cams,
                "korsatma": "Boshliqdan qaysi kameradan kerakligini so'rang (raqami yoki nomi), keyin shu asbobni kamera bilan qayta chaqiring."}
    try:
        t1, t2 = _when(sana, dan), _when(sana, gacha)
    except ValueError:
        return {"ok": False, "error": "Sana YYYY-MM-DD, vaqt HH:MM ko'rinishida bo'lsin (masalan sana=2026-12-13, dan=01:00, gacha=04:00)"}
    if t2 <= t1:
        return {"ok": False, "error": "«gacha» vaqti «dan» dan keyin bo'lishi kerak"}
    nom0 = next((c["nom"] for c in cams if c["kanal"] == ch), f"{ch}-kamera")
    yozuv_xato = ""
    if video:                                        # avval haqiqiy video: registrator HDD / kamera xotira kartasidan (ONVIF)
        rv = await replay_video(ch, nom0, t1, t2, soni)
        if rv.get("ok"):
            return rv
        yozuv_xato = rv.get("error") or ""
    r = await call("cctv_frames", {"kanal": ch, "dan": t1, "gacha": t2, "soni": max(1, min(int(soni or 8), 20)),
                                   "video_kadr": 240 if video else 0}, timeout=180)
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error")}
    d = r.get("data") or {}
    nom = next((c["nom"] for c in cams if c["kanal"] == ch), f"{ch}-kamera")
    if d.get("xato") or not d.get("rasmlar"):
        return {"ok": False, "kamera": nom, "error": d.get("xato") or "Bu oraliqda kadr topilmadi"}
    ids = []
    for it in d["rasmlar"]:
        ids.append(media.save(base64.b64decode(it["b64"]), "image/jpeg",
                              f"cctv-{nom}-{it['vaqt'].replace(':', '-').replace(' ', '_')}.jpg", "cctv"))
    out = {"ok": True, "kamera": nom, "kanal": ch, "dan": t1, "gacha": t2, "manba": d.get("manba"),
           "jami_kadr": d.get("jami"), "rasm_vaqtlari": [it["vaqt"] for it in d["rasmlar"]],
           **({"izoh": "Registrator/kamera yozuvidan olinmadi (" + yozuv_xato[:200] + ") — MUDIR arxividagi kadrlardan tezlashtirilgan video."}
              if yozuv_xato else {})}
    vid = None
    if video and len(d.get("video") or []) >= 4:
        try:
            from .ekran import encode_mp4
            fr = [base64.b64decode(x) for x in d["video"]]
            mp4 = encode_mp4(fr, max(4.0, len(fr) / 8))          # ~8 kadr/s — 3 soat bir necha soniyada
            vid = media.save(mp4, "video/mp4", f"cctv-{nom}-{t1[:10]}_{t1[11:16].replace(':', '')}-{t2[11:16].replace(':', '')}.mp4", "cctv")
            out["video_fayl_id"] = vid
        except Exception as e:  # noqa
            log.warning("CCTV video yig'ilmadi: %s", e)
    out["fayl_idlar"] = ([vid] if vid else []) + ids
    out["fayl_id"] = out["fayl_idlar"][0]
    db.audit("boshliq", "cctv_kadrlar", {"kanal": ch, "dan": t1, "gacha": t2, "soni": len(ids)})
    return out


# ---------------------------------------------------------------- internet orqali (kompyutersiz) ko'rish
# Routerda har kameraning HTTP porti tashqariga ochiladi (port forwarding). Server kameradan JPEG rasmini to'g'ridan-to'g'ri
# oladi — kompyuter o'chiq bo'lsa ham. Kamera paroli shu rejim uchun serverda (shifrlangan doimiy omborda) saqlanadi.
def _tashqi() -> dict:
    t = cfg().get("tashqi") or {}
    return t if t.get("host") and t.get("portlar") else {}


SNAP_PATHS = ["/img/snapshot.cgi?size=2", "/cgi-bin/snapshot.cgi?loginuse={u}&loginpas={p}", "/snapshot.jpg", "/cgi-bin/snapshot.cgi",
              "/tmpfs/auto.jpg", "/ISAPI/Streaming/channels/101/picture", "/webcapture.jpg?command=snap&channel=1", "/snap.jpg",
              "/image.jpg", "/onvif/snapshot", "/cgi-bin/api.cgi?cmd=Snap&channel=0&user={u}&password={p}"]


async def _get_jpeg(cl, url: str, user: str, pw: str) -> bytes | None:
    import httpx
    for auth in (httpx.DigestAuth(user, pw), httpx.BasicAuth(user, pw)):
        try:
            r = await cl.get(url, auth=auth)
        except Exception:  # noqa — port yopiq / javob yo'q
            return None
        if r.status_code == 200 and r.content[:2] == b"\xff\xd8":
            return r.content
        if r.status_code == 404:
            return None
    return None


async def _direct(ch: int, timeout: float = 8) -> bytes | None:
    """Kamera rasmini internet orqali olish. Yo'l noma'lum bo'lsa — odatiy yo'llar sinab ko'riladi va topilgani eslab qolinadi."""
    import httpx
    from urllib.parse import quote
    t = _tashqi()
    port = (t.get("portlar") or {}).get(str(ch))
    if not port:
        return None
    user, pw = t.get("login") or "admin", t.get("parol") or ""
    base = f"http://{t['host']}:{int(port)}"
    yol = (t.get("yollar") or {}).get(str(ch))
    import asyncio as _a
    import time as _t
    key = f"{t['host']}:{port}"
    if _DOWN.get(key, 0) > _t.time():                   # yaqinda yopiq chiqdi — har so'rovda kutib o'tirmaymiz
        return None
    try:                                                # avval port ochiqmi (yopiq bo'lsa 11 ta yo'lni kutmaymiz)
        _r, w = await _a.wait_for(_a.open_connection(t["host"], int(port)), 4)
        w.close()
    except Exception:  # noqa
        _DOWN[key] = _t.time() + 30
        return None
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as cl:
        if yol:
            img = await _get_jpeg(cl, base + yol, user, pw)
            if img:
                return img
        for pth in SNAP_PATHS:                          # yo'lni topish (bir marta), keyin eslab qolinadi
            pth = pth.replace("{u}", quote(user, safe="")).replace("{p}", quote(pw, safe=""))
            if pth == yol:
                continue
            img = await _get_jpeg(cl, base + pth, user, pw)
            if img:
                c = cfg()
                c.setdefault("tashqi", {}).setdefault("yollar", {})[str(ch)] = pth
                db.kv_set(KEY, c)
                log.info("CCTV internet: %s-kamera rasm yo'li topildi", ch)
                return img
    return None


def _agent_on() -> bool:
    return bool(_dev())


async def tashqi_save(body: dict) -> dict:
    """Internet orqali ko'rish sozlamasi: tashqi manzil, har kamera porti, login/parol; kompyuterdan rasm yo'llari olinadi."""
    c = cfg()
    t = dict(c.get("tashqi") or {})
    if "host" in body:
        h = str(body.get("host") or "").strip().replace("http://", "").replace("https://", "").strip("/")
        import ipaddress as _ip
        try:
            if _ip.ip_address(h.split(":")[0]).is_private:
                return {"ok": False, "error": f"{h} — bu ofis ichidagi manzil, internetdan ko'rinmaydi. Ofisning TASHQI IP sini yozing "
                                              f"(hozirgisi: {db.kv_get('ofis_ip') or 'kompyuter ulanganda aniqlanadi'}) yoki DDNS nomini."}
        except ValueError:
            pass
        t["host"] = h
    if isinstance(body.get("portlar"), dict):
        t["portlar"] = {str(k): int(v) for k, v in body["portlar"].items() if str(v).strip().isdigit() and 0 < int(v) < 65536}
    if body.get("login"):
        t["login"] = str(body["login"]).strip()
    if body.get("parol"):
        t["parol"] = str(body["parol"])
    info = None
    if _agent_on():                                     # kompyuter yoqiq — kameralarning ichki IP si va rasm yo'llari
        r = await call("cctv_snapinfo", timeout=120)
        if r.get("ok"):
            info = r.get("data") or {}
            t["yollar"] = {k: v.get("yol") for k, v in (info.get("kameralar") or {}).items()}
            t["ichki"] = {k: f"{v.get('ip')}:{v.get('port')}" for k, v in (info.get("kameralar") or {}).items()}
            t["login"] = t.get("login") or info.get("login") or "admin"
    c["tashqi"] = t
    db.kv_set(KEY, c)
    ishladi, xato = [], {}
    if t.get("host") and t.get("portlar"):
        import asyncio as _a
        res = await _a.gather(*[_direct(int(ch)) for ch in t["portlar"]])
        for ch, img in zip(t["portlar"], res):
            (ishladi.append(ch) if img else xato.__setitem__(ch, "rasm kelmadi"))
    t["ishladi"] = sorted(ishladi, key=int)
    c["tashqi"] = t
    db.kv_set(KEY, c)
    log.info("CCTV internet: host=%s portlar=%s ishladi=%s ichki=%s", t.get("host"), t.get("portlar"), ishladi, t.get("ichki"))
    return {"ok": True, "ishladi": t["ishladi"], "xato": xato, "ichki": t.get("ichki") or {}, "kompyuter": _agent_on(),
            "sozlama": public()}


def _nom(ch: int) -> str:
    return next((c["nom"] for c in cameras() if c["kanal"] == ch), f"{ch}-kamera")


async def live(kamera, w: int = 960, q: int = 60, sifat: str = "sub") -> dict:
    """Jonli kuzatish uchun bitta kadr (saqlanmaydi). Agent kamera oqimini ochiq ushlab turadi — tez."""
    ch, _ = resolve(kamera)
    if not ch:
        return {"ok": False, "error": "Kamera topilmadi"}
    if not _agent_on() and _tashqi():
        img = await _direct(ch)
        if img:
            return {"ok": True, "kanal": ch, "nom": _nom(ch), "image_b64": base64.b64encode(img).decode(), "manba": "internet"}
        return {"ok": False, "error": f"{_nom(ch)}: internet orqali rasm kelmadi (router porti ochiqmi?)"}
    r = await call("cctv_live", {"kanal": ch, "max_width": max(160, min(int(w), 1920)), "quality": max(20, min(int(q), 90)),
                                 "sifat": "main" if sifat == "main" else "sub"}, timeout=25)
    if not r.get("ok"):
        img = await _direct(ch) if _tashqi() else None
        if img:
            return {"ok": True, "kanal": ch, "nom": _nom(ch), "image_b64": base64.b64encode(img).decode(), "manba": "internet"}
        return {"ok": False, "error": r.get("error")}
    return {"ok": True, "kanal": ch, "nom": _nom(ch), **(r.get("data") or {})}


async def grid(w: int = 480, q: int = 50) -> dict:
    """Barcha kameralardan bir vaqtda eng so'nggi kadr — jonli panel (bitta so'rov)."""
    if not cfg().get("ip") and not _tashqi():
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    if not _agent_on() and _tashqi():
        return await _direct_grid()
    r = await call("cctv_grid", {"max_width": max(160, min(int(w), 1280)), "quality": max(20, min(int(q), 85))}, timeout=45)
    if not r.get("ok"):
        import time as _t
        if _t.time() - _GLOG[0] > 60:
            _GLOG[0] = _t.time()
            log.warning("CCTV jonli xato: %s", str(r.get("error"))[:300])
        if _tashqi():
            return await _direct_grid()
        return {"ok": False, "error": r.get("error")}
    _grow((r.get("data") or {}).get("kanallar"))
    out = [{**k, "nom": _nom(int(k.get("kanal") or 0))} for k in (r.get("data") or {}).get("kameralar") or []]
    if _tashqi() and any(not k.get("b64") for k in out):      # kompyuter bergan xato kameralarni internetdan to'ldiramiz
        import asyncio as _a
        miss = [k for k in out if not k.get("b64")]
        res = await _a.gather(*[_direct(int(k["kanal"]), 6) for k in miss])
        for k, img in zip(miss, res):
            if img:
                k.pop("xato", None)
                k["b64"], k["manba"] = base64.b64encode(img).decode(), "internet"
    import time as _t
    if _t.time() - _GLOG[0] > 120:                     # diagnostika: 2 daqiqada bir marta qaysi kamera ishlayapti
        _GLOG[0] = _t.time()
        log.info("CCTV jonli: %s", "; ".join(f"{k['kanal']}[{k.get('qurilma', '')}]:{'ok' if k.get('b64') else k.get('xato')}" for k in out))
        if (r.get("data") or {}).get("tarmoq"):
            log.info("CCTV tarmoq: %s", r["data"]["tarmoq"])
    res = {"ok": True, "kameralar": out}
    if any(k.get("b64") and k.get("manba") != "internet" for k in out):
        _LAST_GRID[0], _LAST_GRID[1] = _t.time(), res
    return res


_WATCH: dict = {}                       # kanal -> ketma-ket ishlamagan tekshiruvlar soni
_WATCH_PAUSE = [0.0]
_LAST_GRID: list = [0.0, None]          # oxirgi kompyuter grid natijasi (vaqt, javob)


async def watch() -> list[str]:
    """Doimiy nazorat (har 15 daq): barcha kameralar tekshiriladi; kamera ~1 soat ishlamasa boshliqqa bir marta xabar,
    tiklansa — yana xabar. Agent o'zi ishlamagan kamerani qayta qidiradi (`_auto_find`)."""
    import time as _t
    from . import alerts
    if not cfg().get("ip") or not _agent_on() or _t.time() < _WATCH_PAUSE[0]:
        return []
    if _LAST_GRID[1] and _t.time() - _LAST_GRID[0] < 600:
        r = _LAST_GRID[1]                              # ilovada jonli panel ochiq — kompyuterni qayta yuklamaymiz
    else:
        try:
            r = await grid(w=200, q=30)
        except Exception as e:  # noqa
            log.info("CCTV nazorat: %s", e)
            return []
    if not r.get("ok") or r.get("manba") == "internet" or not any(k.get("b64") for k in r.get("kameralar") or []):
        _WATCH_PAUSE[0] = _t.time() + 3600             # kompyuter band/javob bermadi — 1 soat tinch qo'yamiz
        log.info("CCTV nazorat: kompyuter javob bermadi — 1 soat to'xtatildi")
        return []
    out, bad = [], []
    for k in r.get("kameralar") or []:
        ch = int(k.get("kanal") or 0)
        if k.get("b64"):
            if _WATCH.get(ch, 0) >= 4:
                out.append(f"✅ *{_nom(ch)}* yana ishlayapti.")
                db.ex("DELETE FROM alerts_log WHERE key=?", (f"cctv:{ch}",))
            _WATCH[ch] = 0
        else:
            _WATCH[ch] = _WATCH.get(ch, 0) + 1
            bad.append(ch)
            if _WATCH[ch] == 4:
                a = alerts._new(f"cctv:{ch}", f"📹 *{_nom(ch)}* ~1 soatdan beri rasm bermayapti ({k.get('xato') or 'javob yo`q'}). "
                                              "Kamera toki, kabeli yoki Wi-Fi ni tekshiring.")
                a and out.append(a)
    log.info("CCTV nazorat: %d ta kamera, ishlamayapti: %s", len(r.get("kameralar") or []), bad or "yo'q")
    if out:
        await alerts.messenger.notify_boss("📹 *Kameralar nazorati*\n\n" + "\n\n".join(out))
    return out


async def _direct_grid() -> dict:
    import asyncio as _a
    cams = cameras()
    res = await _a.gather(*[_direct(k["kanal"], 6) for k in cams])
    out = [{"kanal": k["kanal"], "nom": k["nom"], **({"b64": base64.b64encode(img).decode(), "manba": "internet"} if img else
                                                      {"xato": "internet orqali rasm kelmadi (kompyuter o'chiq, router porti tekshirilsin)"})}
           for k, img in zip(cams, res)]
    return {"ok": True, "kameralar": out, "manba": "internet"}


async def _direct_record(ch: int, sekund: int) -> list[bytes]:
    import asyncio as _a
    import time as _t
    frames, end = [], _t.time() + sekund
    while _t.time() < end:
        t0 = _t.time()
        img = await _direct(ch, 5)
        if img:
            frames.append(img)
        await _a.sleep(max(0.0, 0.5 - (_t.time() - t0)))
    return frames


async def record(kamera, sekund: int = 15) -> dict:
    """Kameradan N soniyalik video (asosiy oqim) -> MP4 fayl."""
    if not cfg().get("ip") and not _tashqi():
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    ch, cams = resolve(kamera)
    if not ch:
        return {"ok": False, "qaysi_kamera": True, "kameralar": cams,
                "korsatma": "Boshliqdan qaysi kameradan video kerakligini so'rang (raqami yoki nomi)."}
    sekund = max(3, min(int(sekund or 15), 120))
    from .ekran import encode_mp4
    if _agent_on():
        r = await call("cctv_record", {"kanal": ch, "sekund": sekund, "fps": 8}, timeout=sekund + 90)
        d = r.get("data") or {}
        fr = [base64.b64decode(x) for x in d.get("kadrlar") or []] if r.get("ok") else []
    else:
        r, d, fr = {}, {"sekund": sekund}, []
    if len(fr) < 2 and _tashqi():                       # kompyuter yo'q — internet orqali kadrlar (~2 kadr/s)
        fr = await _direct_record(ch, sekund)
        d = {"sekund": sekund}
    if len(fr) < 2:
        return {"ok": False, "error": r.get("error") or "Video olinmadi"}
    mp4 = encode_mp4(fr, float(d.get("sekund") or sekund))
    nom = _nom(ch)
    rid = media.save(mp4, "video/mp4", f"cctv-{nom}-{db.now()[:16].replace(':', '-')}.mp4", "cctv")
    db.audit("boshliq", "cctv_video", {"kanal": ch, "sekund": sekund})
    return {"ok": True, "kamera": nom, "kanal": ch, "sekund": d.get("sekund"), "fayl_id": rid, "url": f"/api/file/{rid}"}


async def snapshot_all() -> dict:
    """Barcha kameralardan bittadan rasm (saqlanadi) — «hamma kameralardan rasm yubor»."""
    g = await grid(1280, 80)
    if not g.get("ok"):
        return g
    ids, xato = [], []
    for k in g["kameralar"]:
        if k.get("b64"):
            ids.append(media.save(base64.b64decode(k["b64"]), "image/jpeg",
                                  f"cctv-{k['nom']}-{db.now()[:16].replace(':', '-')}.jpg", "cctv"))
        else:
            xato.append(f"{k['nom']}: {k.get('xato')}")
    if not ids:
        return {"ok": False, "error": "; ".join(xato) or "Kadr olinmadi"}
    return {"ok": True, "fayl_idlar": ids, "fayl_id": ids[0], "kameralar": [k["nom"] for k in g["kameralar"] if k.get("b64")],
            **({"ishlamadi": xato} if xato else {})}


async def off() -> dict:
    r = await call("cctv_off", timeout=10)
    return {"ok": bool(r.get("ok"))}


async def status() -> dict:
    r = await call("cctv_status", timeout=20)
    if r.get("ok"):
        d = r.get("data") or {}
        log.info("CCTV holat: aniqlangan=%s yollar=%s sub=%s jonli=%s xatolar=%s", d.get("aniqlangan"), d.get("yollar"), d.get("sub"),
                 d.get("jonli"), d.get("xatolar"))
    return {"sozlama": public(), "kompyuter": r.get("pc") or _dev(), "holat": r.get("data") if r.get("ok") else None,
            **({"xato": r.get("error")} if not r.get("ok") else {})}
