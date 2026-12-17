"""MUDIR — CCTV (Seetong / TOPSEE va boshqa DVR/NVR, IP kameralar) ofis kompyuteri orqali.

Seetong ilovasi bulut (P2P) orqali ishlaydi va tashqi API bermaydi. Lekin DVR/NVR o'zi lokal tarmoqda RTSP (odatda 554-port)
va ko'pincha ONVIF beradi. MUDIR agenti DVR bilan bitta tarmoqdagi kompyuterda ishlaydi va:
  * `cctv_scan`     — tarmoqdan DVR/kameralarni topadi (ONVIF WS-Discovery + 554/2001/8554/34567/80 portlari);
  * `cctv_test`     — login/parol bilan ulanib, har kanalning RTSP manzilini aniqlaydi (ONVIF GetStreamUri yoki ma'lum yo'llar);
  * `cctv_snapshot` — kameradan hozirgi kadr;
  * arxiv           — har N soniyada har kameradan kichik kadr diskka (`%LOCALAPPDATA%/MUDIR/cctv/<kanal>/<sana>/<vaqt>.jpg`),
                      eng eskisi hajm chegarasida o'chadi (internet bo'lmasa ham yozadi);
  * `cctv_frames`   — berilgan kun va vaqt oralig'idagi kadrlar (arxivdan; arxiv bo'lmasa — DVR ijro (playback) manzili
                      shabloni berilgan bo'lsa, o'sha oraliqdan namunalar).
DVR paroli faqat shu kompyuterdagi config.json da saqlanadi (serverga yozilmaydi).
"""
import base64
import hashlib
import logging
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit
import urllib.request
import xml.etree.ElementTree as ET

log = logging.getLogger("mudir.cctv")
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000|timeout;5000000")

ACTIONS = {"cctv_scan", "cctv_test", "cctv_snapshot", "cctv_frames", "cctv_status", "cctv_live", "cctv_grid", "cctv_record",
           "cctv_off"}
_S = {"cfg": None, "save": None, "dir": None, "lock": threading.Lock(), "xato": {}}

# Ma'lum RTSP yo'llari ({ch} — 1 dan; {ch0} — 0 dan; {u}/{p} — login/parol). Seetong/TOPSEE birinchi.
RTSP_PATHS = [
    "/mpeg4", "/mpeg4cif", "/live/ch{ch0}_0", "/ch{ch2}/0", "/ch{ch2}/main/av_stream",
    "/h264/ch{ch}/main/av_stream", "/Streaming/Channels/{ch}01",                  # Hikvision va o'xshashlar
    "/cam/realmonitor?channel={ch}&subtype=0",                                      # Dahua va o'xshashlar
    "/user={u}&password={p}&channel={ch}&stream=0.sdp?",                            # XMeye / Sofia
    "/live/main?channel={ch}", "/{ch}", "/stream{ch}", "/h264_stream", "/11", "/live/ch{ch}",
]


def init(cfg: dict, save_fn, base: Path):
    _S.update(cfg=cfg, save=save_fn, dir=base / "cctv")
    threading.Thread(target=archive_loop, daemon=True).start()


def cfg() -> dict:
    c = dict((_S["cfg"] or {}).get("cctv") or {})
    c.setdefault("port", 554)
    c.setdefault("http_port", 80)
    c.setdefault("kanallar", 4)
    c.setdefault("oraliq", 60)            # arxiv: har necha soniyada bitta kadr (0 — o'chiq)
    c.setdefault("hajm_gb", 3)
    if not c.get("parol"):
        c["parol"] = "123456"             # Seetong DVR/NVR standart paroli (admin / 123456)
    return c


def update_cfg(new: dict) -> dict:
    """Serverdan kelgan sozlama: parol bo'sh bo'lsa eskisi saqlanadi; manzil o'zgarsa topilgan RTSP yo'llari tozalanadi."""
    cur = dict((_S["cfg"] or {}).get("cctv") or {})
    new = dict(new or {})
    if not new.get("parol"):
        new["parol"] = cur.get("parol", "")
    if any(str(new.get(k, "")) != str(cur.get(k, "")) for k in ("ip", "port", "login", "parol", "http_port", "url")):
        new["uris"] = {}
    else:
        new["uris"] = cur.get("uris") or {}
    _S["cfg"]["cctv"] = new
    _S["save"]()
    return status()


def status() -> dict:
    c = cfg()
    d = _S["dir"]
    n, size, oldest = 0, 0, None
    if d and d.exists():
        for f in d.rglob("*.jpg"):
            n += 1
            size += f.stat().st_size
        days = sorted(p.name for p in d.glob("*/*") if p.is_dir())
        oldest = days[0] if days else None
    return {"ip": c.get("ip", ""), "kanallar": c["kanallar"], "oraliq": c["oraliq"], "aniqlangan": sorted((c.get("uris") or {}).keys(), key=int),
            "arxiv_kadr": n, "arxiv_mb": round(size / 1048576, 1), "arxiv_boshi": oldest, "xatolar": _S["xato"]}


# ------------------------------------------------------------------ tarmoqdan qidirish
def _local_ips() -> list[str]:
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:  # noqa
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                ips.add(ip)
    except Exception:  # noqa
        pass
    return sorted(ips)


def _ws_discovery(timeout: float = 3.0) -> dict:
    """ONVIF qurilmalarini multicast so'rov bilan topadi: {ip: xaddr}."""
    msg = f"""<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
 xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
<e:Header><w:MessageID>uuid:{uuid.uuid4()}</w:MessageID><w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
<w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>
<e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body></e:Envelope>""".encode()
    found = {}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        s.settimeout(0.5)
        s.sendto(msg, ("239.255.255.250", 3702))
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = s.recvfrom(65535)
            except socket.timeout:
                continue
            txt = data.decode(errors="ignore")
            x = ""
            if "XAddrs>" in txt:
                x = txt.split("XAddrs>")[1].split("<")[0].split()[0]
            found[addr[0]] = x
        s.close()
    except Exception as e:  # noqa
        log.info("WS-Discovery: %s", e)
    return found


def _port_open(ip: str, port: int, t: float = 0.35) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=t):
            return True
    except Exception:  # noqa
        return False


def scan() -> dict:
    onvif = _ws_discovery()
    nets = {".".join(ip.split(".")[:3]) for ip in _local_ips()}
    ports = [554, 2001, 8554, 34567, 37777, 8000]
    cand = [f"{n}.{i}" for n in nets for i in range(1, 255)]
    res = {}

    def probe(ip):
        op = [p for p in ports if _port_open(ip, p)]
        if op:
            res[ip] = op
    with ThreadPoolExecutor(64) as ex:
        list(ex.map(probe, cand))
    out = []
    for ip in sorted(set(res) | set(onvif), key=lambda x: tuple(int(p) for p in x.split("."))):
        op = res.get(ip, [])
        turi = "XMeye DVR" if 34567 in op else "Dahua" if 37777 in op else "Hikvision" if 8000 in op else "DVR/kamera"
        out.append({"ip": ip, "portlar": op, "onvif": bool(onvif.get(ip)) or ip in onvif, "turi": turi})
    return {"tarmoq": sorted(nets), "topildi": out,
            "maslahat": "DVR odatda 554 (RTSP) portli qurilma. Seetong DVR ekranida: Menu → Network (IP manzil) ni ham tekshiring."}


# ------------------------------------------------------------------ ONVIF (GetProfiles / GetStreamUri)
def _onvif(url: str, body: str, user: str, pw: str) -> ET.Element:
    nonce = os.urandom(16)
    created = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S.000Z")
    digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + pw.encode()).digest()).decode()
    env = f"""<?xml version="1.0" encoding="UTF-8"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope">
<s:Header><Security s:mustUnderstand="1" xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
<UsernameToken><Username>{user}</Username><Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">{digest}</Password>
<Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">{base64.b64encode(nonce).decode()}</Nonce>
<Created xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd">{created}</Created></UsernameToken></Security></s:Header>
<s:Body>{body}</s:Body></s:Envelope>"""
    req = urllib.request.Request(url, env.encode(), {"Content-Type": "application/soap+xml; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=6) as r:
        return ET.fromstring(r.read())


def _onvif_uris(c: dict) -> dict:
    """ONVIF orqali har kanalning asosiy oqim manzili: {"1": "rtsp://...", ...}."""
    base = f"http://{c['ip']}:{c.get('http_port') or 80}/onvif/device_service"
    user, pw = c.get("login") or "admin", c.get("parol") or ""
    media = base
    try:
        root = _onvif(base, '<GetCapabilities xmlns="http://www.onvif.org/ver10/device/wsdl"><Category>Media</Category></GetCapabilities>', user, pw)
        for el in root.iter():
            if el.tag.endswith("XAddr") and "media" in (el.text or "").lower():
                media = el.text.strip()
                break
    except Exception:  # noqa
        pass
    root = _onvif(media, '<GetProfiles xmlns="http://www.onvif.org/ver10/media/wsdl"/>', user, pw)
    profiles = []
    for el in root.iter():
        if el.tag.endswith("}Profiles") and el.get("token"):
            src = ""
            for sub in el.iter():
                if sub.tag.endswith("SourceConfiguration") and sub.tag.endswith("VideoSourceConfiguration"):
                    for s2 in sub:
                        if s2.tag.endswith("SourceToken"):
                            src = s2.text or ""
            w = 0
            for sub in el.iter():
                if sub.tag.endswith("}Width"):
                    try:
                        w = max(w, int(sub.text))
                    except Exception:  # noqa
                        pass
            profiles.append((el.get("token"), src, w))
    by_src, small = {}, {}
    for tok, src, w in profiles:                       # har video manbadan eng katta (asosiy) va eng kichik (sub) oqim
        if src not in by_src or w > by_src[src][1]:
            by_src[src] = (tok, w)
        if src not in small or w < small[src][1]:
            small[src] = (tok, w)
    out = {}
    for i, (src, (tok, _)) in enumerate(by_src.items(), 1):
        body = ('<GetStreamUri xmlns="http://www.onvif.org/ver10/media/wsdl"><StreamSetup><Stream xmlns="http://www.onvif.org/ver10/schema">'
                'RTP-Unicast</Stream><Transport xmlns="http://www.onvif.org/ver10/schema"><Protocol>RTSP</Protocol></Transport></StreamSetup>'
                f'<ProfileToken>{tok}</ProfileToken></GetStreamUri>')
        try:
            r = _onvif(media, body, user, pw)
            for el in r.iter():
                if el.tag.endswith("}Uri") and el.text:
                    out[str(i)] = el.text.strip()
                    break
        except Exception:  # noqa
            pass
        if small.get(src) and small[src][0] != tok:          # yengil (sub) oqim — jonli panel uchun
            body2 = body.replace(f"<ProfileToken>{tok}</ProfileToken>", f"<ProfileToken>{small[src][0]}</ProfileToken>")
            try:
                for el in _onvif(media, body2, user, pw).iter():
                    if el.tag.endswith("}Uri") and el.text:
                        _S.setdefault("sub_uris", {})[str(i)] = el.text.strip()
                        break
            except Exception:  # noqa
                pass
    return out


def _with_auth(uri: str, c: dict) -> str:
    p = urlsplit(uri)
    if p.username:
        return uri
    host = p.hostname or c["ip"]
    if host in ("0.0.0.0", "127.0.0.1"):
        host = c["ip"]
    net = f"{quote(c.get('login') or 'admin', safe='')}:{quote(c.get('parol') or '', safe='')}@{host}:{p.port or c.get('port') or 554}"
    return urlunsplit((p.scheme, net, p.path, p.query, p.fragment))


def _fill(path: str, ch: int, c: dict) -> str:
    return (path.replace("{ch}", str(ch)).replace("{ch0}", str(ch - 1)).replace("{ch2}", f"{ch:02d}")
            .replace("{u}", quote(c.get("login") or "admin", safe="")).replace("{p}", quote(c.get("parol") or "", safe="")))


def _cv2():
    try:
        import cv2
        return cv2
    except ImportError:
        raise RuntimeError("Bu MUDIR versiyasida video moduli yo'q — MUDIR o'zi yangilanadi")


def _grab(url: str, max_width: int = 960, quality: int = 70, tries: int = 6) -> bytes | None:
    cv2 = _cv2()
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    try:
        if not cap.isOpened():
            return None
        frame = None
        for _ in range(tries):                 # birinchi kadrlar ba'zan buzuq/kulrang bo'ladi
            ok, f = cap.read()
            if ok and f is not None:
                frame = f
        if frame is None:
            return None
        h, w = frame.shape[:2]
        if w > max_width:
            frame = cv2.resize(frame, (max_width, int(h * max_width / w)))
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        return buf.tobytes() if ok else None
    finally:
        cap.release()


def _uri(ch: int, c: dict | None = None) -> str:
    c = c or cfg()
    if not c.get("ip"):
        raise RuntimeError("CCTV sozlanmagan: MUDIR → Sozlamalar → CCTV kameralar ga DVR IP manzilini kiriting")
    u = (c.get("uris") or {}).get(str(ch))
    if u:
        return u
    if c.get("url"):                                  # qo'lda berilgan shablon: rtsp://{u}:{p}@ip:554/...{ch}...
        return _fill(c["url"], ch, c)
    raise RuntimeError(f"{ch}-kanal manzili hali aniqlanmagan — Sozlamalar → CCTV → «Tekshirish» ni bosing")


def test(kanallar: int | None = None) -> dict:
    """Har kanalga ulanib ko'radi va ishlagan manzilni eslab qoladi."""
    c = cfg()
    if not c.get("ip"):
        raise RuntimeError("DVR IP manzili kiritilmagan")
    n = max(1, min(int(kanallar or c["kanallar"]), 64))
    uris, usul = {}, ""
    try:
        uris = {k: _with_auth(v, c) for k, v in _onvif_uris(c).items()}
        usul = "ONVIF" if uris else ""
    except Exception as e:  # noqa
        log.info("ONVIF ishlamadi: %s", e)
    natija, rasm1 = {}, None
    good_path = None
    for ch in range(1, n + 1):
        tried = []
        if str(ch) in uris:
            tried.append(uris[str(ch)])
        if c.get("url"):
            tried.append(_fill(c["url"], ch, c))
        paths = [good_path] if good_path else []
        paths += [p for p in RTSP_PATHS if p != good_path]
        for port in ([int(c["port"])] + ([554] if int(c["port"]) != 554 else [2001])):
            for p in paths:
                tried.append(f"rtsp://{quote(c.get('login') or 'admin', safe='')}:{quote(c.get('parol') or '', safe='')}@{c['ip']}:{port}"
                             + _fill(p, ch, c))
        ok_url = None
        for u in tried[:30]:
            img = _grab(u, 640, 60, tries=3)
            if img:
                ok_url = u
                rasm1 = rasm1 or img
                for p in RTSP_PATHS:                  # keyingi kanallar uchun shu yo'l birinchi sinaladi
                    if u.endswith(_fill(p, ch, c)):
                        good_path = p
                break
        natija[str(ch)] = bool(ok_url)
        if ok_url:
            uris[str(ch)] = ok_url
        elif ch > 1 and not any(natija.values()):
            break                                     # 1-2 kanal ham ishlamasa — davom etmaymiz (login/parol xato bo'lishi mumkin)
    c["uris"] = {k: v for k, v in uris.items() if natija.get(k)}
    c["sub_uris"] = {k: _with_auth(v, c) for k, v in (_S.get("sub_uris") or {}).items() if k in c["uris"]}
    c.pop("sub_yoq", None)
    _S["cfg"]["cctv"] = c
    _S["save"]()
    ishladi = [k for k, v in natija.items() if v]
    out = {"ishladi": ishladi, "ishlamadi": [k for k, v in natija.items() if not v], "usul": usul or ("RTSP" if ishladi else "")}
    if rasm1:
        out["image_b64"] = base64.b64encode(rasm1).decode()
    if not ishladi:
        out["maslahat"] = ("Ulanib bo'lmadi. Tekshiring: 1) IP to'g'ri va kompyuter DVR bilan bitta tarmoqda; 2) login/parol (DVR "
                           "ekranidagi admin paroli); 3) DVR menyusida RTSP/ONVIF yoqilgan (Network → RTSP / Platform → ONVIF); "
                           "4) port (odatda 554, ba'zan 2001).")
    return out


def snapshot(ch: int, max_width: int = 1280, quality: int = 80) -> dict:
    c = cfg()
    img = _grab(_uri(int(ch), c), max(320, min(int(max_width), 1920)), quality)
    if not img:
        raise RuntimeError(f"{ch}-kameradan kadr olinmadi (kamera o'chiq yoki DVR band)")
    return {"image_b64": base64.b64encode(img).decode(), "mime": "image/jpeg", "kanal": int(ch)}


# ------------------------------------------------------------------ arxiv
def _trim(limit_gb: float):
    d = _S["dir"]
    days = sorted(d.glob("*/*"), key=lambda p: p.name)     # <kanal>/<YYYYMMDD>
    total = sum(f.stat().st_size for f in d.rglob("*.jpg"))
    lim = max(0.2, float(limit_gb)) * 1024 ** 3
    by_day = sorted({p.name for p in days})
    while total > lim and by_day:
        day = by_day.pop(0)
        for p in d.glob(f"*/{day}"):
            for f in p.glob("*.jpg"):
                total -= f.stat().st_size
                f.unlink(missing_ok=True)
            try:
                p.rmdir()
            except OSError:
                pass


def archive_loop():
    """Har `oraliq` soniyada har kameradan kichik kadr — internet bo'lmasa ham. DVR o'z yozuvidan tashqari, MUDIR uchun."""
    last, n = 0.0, 0
    while True:
        time.sleep(5)
        c = cfg()
        iv = int(c.get("oraliq") or 0)
        if not iv or not c.get("ip") or not (c.get("uris") or c.get("url")) or time.time() - last < iv:
            continue
        last = time.time()
        now = datetime.now()
        for ch in range(1, int(c["kanallar"]) + 1):
            if c.get("uris") and str(ch) not in c["uris"] and not c.get("url"):
                continue
            try:
                img = _grab(_uri(ch, c), 640, 55, tries=3)
            except Exception as e:  # noqa
                img, err = None, str(e)
            else:
                err = "kadr olinmadi"
            if img:
                p = _S["dir"] / str(ch) / now.strftime("%Y%m%d")
                p.mkdir(parents=True, exist_ok=True)
                (p / (now.strftime("%H%M%S") + ".jpg")).write_bytes(img)
                _S["xato"].pop(str(ch), None)
            else:
                _S["xato"][str(ch)] = f"{now:%H:%M} {err}"[:120]
        n += 1
        if n % 30 == 1:
            try:
                _trim(c.get("hajm_gb") or 3)
            except Exception as e:  # noqa
                log.warning("CCTV arxivini tozalash: %s", e)


def _parse_dt(s: str) -> datetime:
    s = str(s).strip().replace("T", " ")
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s[:19] if f.endswith("%S") else s[:16], f)
        except ValueError:
            pass
    raise ValueError(f"Vaqt noto'g'ri: {s} (kerak: YYYY-MM-DD HH:MM)")


def frames(ch: int, dan: str, gacha: str, soni: int = 12, video_kadr: int = 0) -> dict:
    """Oraliqdagi kadrlar: `soni` ta rasm (teng taqsimlangan) + xohlansa `video_kadr` ta kichik kadr (timelapse uchun)."""
    ch = int(ch)
    t1, t2 = _parse_dt(dan), _parse_dt(gacha)
    if t2 <= t1:
        raise ValueError("Tugash vaqti boshlanishdan keyin bo'lishi kerak")
    files = []
    d = _S["dir"] / str(ch)
    day = t1.date()
    while day <= t2.date():
        p = d / day.strftime("%Y%m%d")
        if p.exists():
            for f in sorted(p.glob("*.jpg")):
                try:
                    t = datetime.strptime(day.strftime("%Y%m%d") + f.stem[:6], "%Y%m%d%H%M%S")
                except ValueError:
                    continue
                if t1 <= t <= t2:
                    files.append((t, f))
        day += timedelta(days=1)

    def pick(lst, k):
        if k <= 0 or not lst:
            return []
        if len(lst) <= k:
            return lst
        return [lst[round(i * (len(lst) - 1) / (k - 1))] if k > 1 else lst[0] for i in range(k)]
    out = {"kanal": ch, "dan": f"{t1:%Y-%m-%d %H:%M}", "gacha": f"{t2:%Y-%m-%d %H:%M}", "manba": "arxiv", "jami": len(files)}
    if files:
        out["rasmlar"] = [{"vaqt": f"{t:%Y-%m-%d %H:%M:%S}", "b64": base64.b64encode(f.read_bytes()).decode()}
                          for t, f in pick(files, max(1, min(int(soni), 30)))]
        if video_kadr:
            out["video"] = [base64.b64encode(f.read_bytes()).decode() for _, f in pick(files, min(int(video_kadr), 600))]
            out["video_vaqt"] = [f"{t:%H:%M:%S}" for t, _ in pick(files, min(int(video_kadr), 600))]
        return out
    # Arxivda yo'q — DVR ijro manzili (shablon) bo'lsa, o'sha vaqtlardan namunalar
    c = cfg()
    tpl = c.get("ijro_url") or ""
    if tpl:
        k = max(1, min(int(soni), 20))
        rasmlar = []
        for i in range(k):
            t = t1 + (t2 - t1) * (i / max(1, k - 1))
            e = t + timedelta(seconds=20)
            u = (_fill(tpl, ch, c).replace("{start}", t.strftime("%Y%m%dT%H%M%S")).replace("{end}", e.strftime("%Y%m%dT%H%M%S"))
                 .replace("{start_utc}", (t - timedelta(hours=int(c.get("utc", 5)))).strftime("%Y%m%dt%H%M%Sz"))
                 .replace("{end_utc}", (e - timedelta(hours=int(c.get("utc", 5)))).strftime("%Y%m%dt%H%M%Sz"))
                 .replace("{ip}", c["ip"]))
            img = _grab(u, 960, 70, tries=4)
            if img:
                rasmlar.append({"vaqt": f"{t:%Y-%m-%d %H:%M:%S}", "b64": base64.b64encode(img).decode()})
        if rasmlar:
            out.update(manba="dvr", rasmlar=rasmlar, jami=len(rasmlar))
            return out
    have = sorted(p.name for p in d.glob("*") if p.is_dir()) if d.exists() else []
    out["xato"] = ("Bu vaqt uchun yozuv yo'q. " + (f"MUDIR arxivi {have[0][:4]}-{have[0][4:6]}-{have[0][6:]} dan boshlab bor." if have
                   else "MUDIR arxivi hali bo'sh — kadrlar sozlangandan keyingi vaqtdan yig'iladi.")
                   + " Oldingi yozuvlar faqat DVR ning o'zida (Seetong ilovasi → Playback).")
    return out



# ------------------------------------------------------------------ jonli kuzatish (har kamera — fon o'quvchisi)
# Har kamera uchun RTSP oqimi bir marta ochiladi va fon oqimi doim eng so'nggi kadrni saqlaydi — so'rov kelganda darhol
# beriladi (bufer to'planib kechikmaydi). Jonli ko'rish uchun yengil «sub» oqim (bo'lsa), video/rasm uchun asosiy oqim.
# 30 soniya so'rov bo'lmasa oqim o'zi yopiladi (kompyuter va tarmoq yuklanmaydi).
SUB_MAP = [("/mpeg4cif", "/mpeg4cif"), ("/mpeg4", "/mpeg4cif"), ("/main/av_stream", "/sub/av_stream"), ("subtype=0", "subtype=1"),
           ("stream=0", "stream=1"), ("_0", "_1")]
_LV = {}                     # (kanal, sifat) -> {"cap", "frame", "ts", "last", "err", "stop"}
_LV_LOCK = threading.Lock()


def _sub_uri(u: str) -> str | None:
    c = cfg()
    subs = c.get("sub_uris") or {}
    for k, v in (c.get("uris") or {}).items():
        if v == u and subs.get(k):
            return subs[k]
    for a, b in SUB_MAP:
        if a in u and a != b:
            return u.replace(a, b, 1)
    import re as _re
    m = _re.search(r"/Streaming/Channels/(\d+)01", u)
    if m:
        return u.replace(f"/Streaming/Channels/{m.group(1)}01", f"/Streaming/Channels/{m.group(1)}02")
    m = _re.search(r"/ch(\d\d)/0$", u)
    if m:
        return u[:-1] + "1"
    return None


def _reader(key, url: str):
    cv2 = _cv2()
    st = _LV[key]
    fails = 0
    while not st["stop"]:
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:  # noqa
            pass
        if not cap.isOpened():
            st["err"] = "oqim ochilmadi"
            fails += 1
            cap.release()
            if fails >= 3:
                st["dead"], st["dead_at"] = True, time.time()     # 20 s qayta urinilmaydi (jonli panel sekinlashmasin)
                return
            time.sleep(2)
            continue
        st["cap"] = cap
        st.pop("err", None)
        while not st["stop"]:
            ok, f = cap.read()
            if not ok or f is None:
                st["err"] = "kadr kelmayapti"
                break
            st["frame"], st["ts"] = f, time.time()
            fails = 0
            if time.time() - st["last"] > 30:          # hech kim ko'rmayapti — yopamiz
                st["stop"] = True
        cap.release()
        st["cap"] = None
        if not st["stop"]:
            time.sleep(1)
    with _LV_LOCK:
        if _LV.get(key) is st:
            _LV.pop(key, None)


def _live_state(ch: int, sifat: str):
    """Kamera oqimini ochadi (yoki bor oqimni qaytaradi). sifat: 'sub' — yengil, 'main' — asosiy."""
    key = (int(ch), sifat)
    with _LV_LOCK:
        st = _LV.get(key)
        if st and (not st.get("dead") or time.time() - st.get("dead_at", 0) < 20):
            st["last"] = time.time()
            return st
        url = main = _uri(int(ch))
        if sifat == "sub" and str(ch) not in (cfg().get("sub_yoq") or []):
            url = _sub_uri(main) or main
        st = {"frame": None, "ts": 0, "last": time.time(), "stop": False, "url": url, "main": main}
        _LV[key] = st
        threading.Thread(target=_reader, args=(key, url), daemon=True).start()
        return st


def _no_sub(ch: int):
    c = cfg()
    c.setdefault("sub_yoq", [])
    if str(ch) not in c["sub_yoq"]:
        c["sub_yoq"].append(str(ch))
        _S["cfg"]["cctv"] = c
        _S["save"]()


def _jpeg(frame, w: int, q: int) -> bytes:
    cv2 = _cv2()
    h, fw = frame.shape[:2]
    if fw > w:
        frame = cv2.resize(frame, (w, int(h * w / fw)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), q])
    if not ok:
        raise RuntimeError("Kadr kodlanmadi")
    return buf.tobytes()


def live(ch: int, w: int = 960, q: int = 60, sifat: str = "sub", kut: float = 8.0) -> dict:
    st = _live_state(ch, "main" if sifat == "main" else "sub")
    end = time.time() + kut
    while st["frame"] is None and time.time() < end and not st.get("dead"):
        time.sleep(0.05)
    if st["frame"] is None:
        if sifat != "main" and st.get("dead") and st["url"] != st["main"]:
            _no_sub(ch)                                 # yengil oqim ishlamadi — bundan buyon asosiy oqim
            with _LV_LOCK:
                _LV.pop((int(ch), "sub"), None)
            return live(ch, w, q, "sub", kut)
        raise RuntimeError(f"{ch}-kameradan kadr kelmadi ({st.get('err') or 'kutish tugadi'})")
    data = _jpeg(st["frame"], max(160, min(int(w), 1920)), max(20, min(int(q), 90)))
    return {"image_b64": base64.b64encode(data).decode(), "mime": "image/jpeg", "kanal": int(ch),
            "yoshi": round(time.time() - st["ts"], 1)}


def grid(kanallar: list | None = None, w: int = 480, q: int = 50) -> dict:
    """Bir nechta kameradan bir vaqtda eng so'nggi kadr (jonli panel uchun bitta so'rov)."""
    c = cfg()
    chs = [int(x) for x in (kanallar or range(1, int(c["kanallar"]) + 1))][:16]
    for ch in chs:                                   # avval hammasini ochamiz — parallel ulanadi
        try:
            _live_state(ch, "sub")
        except Exception:  # noqa
            pass
    out = []
    for ch in chs:
        try:
            r = live(ch, w, q, "sub", kut=6.0)
            out.append({"kanal": ch, "b64": r["image_b64"], "yoshi": r["yoshi"]})
        except Exception as e:  # noqa
            out.append({"kanal": ch, "xato": str(e)[:160]})
    return {"kameralar": out}


def record(ch: int, sekund: int = 15, fps: int = 8, w: int = 960) -> dict:
    """Asosiy oqimdan N soniya video: kadrlar serverda MP4 ga yig'iladi."""
    sekund = max(3, min(int(sekund), 120))
    fps = max(2, min(int(fps), 12))
    w = 854 if sekund > 60 else w
    st = _live_state(ch, "main")
    frames, last_ts = [], 0.0
    end = time.time() + sekund + 8
    t_start = None
    while time.time() < end:
        st["last"] = time.time()
        if st["frame"] is not None and st["ts"] != last_ts:
            t_start = t_start or time.time()
            last_ts = st["ts"]
            frames.append(base64.b64encode(_jpeg(st["frame"], w, 60)).decode())
            if time.time() - t_start >= sekund:
                break
        time.sleep(1 / fps)
        if st.get("dead"):
            break
    if len(frames) < 2:
        raise RuntimeError(f"{ch}-kameradan video olinmadi ({st.get('err') or 'kadr kelmadi'})")
    return {"kadrlar": frames, "sekund": round(time.time() - (t_start or time.time()), 1), "kanal": int(ch)}


def live_off() -> dict:
    with _LV_LOCK:
        for st in _LV.values():
            st["stop"] = True
    return {"yopildi": True}


def handle(action: str, p: dict):
    if action == "cctv_status":
        return status()
    if action == "cctv_scan":
        return scan()
    if action == "cctv_test":
        if isinstance(p.get("cctv"), dict):
            update_cfg(p["cctv"])
        return test(p.get("kanallar"))
    if action == "cctv_snapshot":
        return snapshot(p.get("kanal") or 1, p.get("max_width") or 1280, p.get("quality") or 80)
    if action == "cctv_live":
        return live(p.get("kanal") or 1, p.get("max_width") or 960, p.get("quality") or 60, p.get("sifat") or "sub")
    if action == "cctv_grid":
        return grid(p.get("kanallar"), p.get("max_width") or 480, p.get("quality") or 50)
    if action == "cctv_record":
        return record(p.get("kanal") or 1, p.get("sekund") or 15, p.get("fps") or 8)
    if action == "cctv_off":
        return live_off()
    if action == "cctv_frames":
        return frames(p.get("kanal") or 1, p["dan"], p["gacha"], p.get("soni") or 12, p.get("video_kadr") or 0)
    raise ValueError(f"Noma'lum amal: {action}")
