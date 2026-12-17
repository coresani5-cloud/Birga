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
FIELDS = ("qurilma", "ip", "port", "http_port", "login", "kanallar", "oraliq", "hajm_gb", "url", "ijro_url", "utc")


def cfg() -> dict:
    c = db.kv_get(KEY) or {}
    c.setdefault("nomlar", {})
    c.setdefault("kanallar", 4)
    c.setdefault("oraliq", 60)
    c.setdefault("hajm_gb", 3)
    return c


def public() -> dict:
    c = cfg()
    return {**{k: c.get(k) for k in FIELDS}, "nomlar": c.get("nomlar") or {}, "sozlangan": bool(c.get("ip")),
            "kameralar": cameras()}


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
    out = {"ok": bool(d.get("ishladi")), **{k: v for k, v in d.items() if k != "image_b64"}}
    log.info("CCTV tekshiruv: ishladi=%s ishlamadi=%s usul=%s yollar=%s onvif=%s/%s %ss", d.get("ishladi"), d.get("ishlamadi"),
             d.get("usul"), d.get("yollar"), d.get("onvif_port"), d.get("onvif_xato"), d.get("soniya"))
    if d.get("image_b64"):
        rid = media.save(base64.b64decode(d["image_b64"]), "image/jpeg", "cctv-sinov", "cctv")
        out.update(fayl_id=rid, url=f"/api/file/{rid}")
    return out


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
    if not cfg().get("ip"):
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    if not ch:
        return {"ok": False, "qaysi_kamera": True, "kameralar": cams,
                "korsatma": "Boshliqdan qaysi kamera ekanini so'rang (raqami yoki nomi)."}
    r = await call("cctv_snapshot", {"kanal": ch}, timeout=60)
    d = r.get("data") or {}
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
           "jami_kadr": d.get("jami"), "rasm_vaqtlari": [it["vaqt"] for it in d["rasmlar"]]}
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


def _nom(ch: int) -> str:
    return next((c["nom"] for c in cameras() if c["kanal"] == ch), f"{ch}-kamera")


async def live(kamera, w: int = 960, q: int = 60, sifat: str = "sub") -> dict:
    """Jonli kuzatish uchun bitta kadr (saqlanmaydi). Agent kamera oqimini ochiq ushlab turadi — tez."""
    ch, _ = resolve(kamera)
    if not ch:
        return {"ok": False, "error": "Kamera topilmadi"}
    r = await call("cctv_live", {"kanal": ch, "max_width": max(160, min(int(w), 1920)), "quality": max(20, min(int(q), 90)),
                                 "sifat": "main" if sifat == "main" else "sub"}, timeout=25)
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error")}
    return {"ok": True, "kanal": ch, "nom": _nom(ch), **(r.get("data") or {})}


async def grid(w: int = 480, q: int = 50) -> dict:
    """Barcha kameralardan bir vaqtda eng so'nggi kadr — jonli panel (bitta so'rov)."""
    if not cfg().get("ip"):
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    r = await call("cctv_grid", {"max_width": max(160, min(int(w), 1280)), "quality": max(20, min(int(q), 85))}, timeout=40)
    if not r.get("ok"):
        import time as _t
        if _t.time() - _GLOG[0] > 60:
            _GLOG[0] = _t.time()
            log.warning("CCTV jonli xato: %s", str(r.get("error"))[:300])
        return {"ok": False, "error": r.get("error")}
    out = [{**k, "nom": _nom(int(k.get("kanal") or 0))} for k in (r.get("data") or {}).get("kameralar") or []]
    import time as _t
    if _t.time() - _GLOG[0] > 120:                     # diagnostika: 2 daqiqada bir marta qaysi kamera ishlayapti
        _GLOG[0] = _t.time()
        log.info("CCTV jonli: %s", "; ".join(f"{k['kanal']}:{'ok' if k.get('b64') else k.get('xato')}" for k in out))
    return {"ok": True, "kameralar": out}


async def record(kamera, sekund: int = 15) -> dict:
    """Kameradan N soniyalik video (asosiy oqim) -> MP4 fayl."""
    if not cfg().get("ip"):
        return {"ok": False, "error": "CCTV ulanmagan: Sozlamalar → Ulanishlar → 📹 CCTV kameralar"}
    ch, cams = resolve(kamera)
    if not ch:
        return {"ok": False, "qaysi_kamera": True, "kameralar": cams,
                "korsatma": "Boshliqdan qaysi kameradan video kerakligini so'rang (raqami yoki nomi)."}
    sekund = max(3, min(int(sekund or 15), 120))
    r = await call("cctv_record", {"kanal": ch, "sekund": sekund, "fps": 8}, timeout=sekund + 90)
    d = r.get("data") or {}
    if not r.get("ok") or not d.get("kadrlar"):
        return {"ok": False, "error": r.get("error") or "Video olinmadi"}
    from .ekran import encode_mp4
    fr = [base64.b64decode(x) for x in d["kadrlar"]]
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
