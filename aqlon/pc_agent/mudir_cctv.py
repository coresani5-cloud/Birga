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
import re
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

ACTIONS = {"cctv_snapinfo", "cctv_scan", "cctv_test", "cctv_snapshot", "cctv_frames", "cctv_status", "cctv_live", "cctv_grid", "cctv_record",
           "cctv_off", "tarmoq_qurilmalar", "tarmoq_sorov", "cctv_yozuvlar", "cctv_replay", "cctv_gapir", "cctv_dinamik", "cctv_dinamiklar", "cctv_ovoz_tahlil"}
_S = {"cfg": None, "save": None, "dir": None, "lock": threading.Lock(), "xato": {}}

# Ma'lum RTSP yo'llari ({ch} — 1 dan; {ch0} — 0 dan; {u}/{p} — login/parol). Seetong/TOPSEE birinchi.
RTSP_PATHS = [
    "/mpeg4", "/mpeg4cif", "/live/ch{ch0}_0", "/ch{ch2}/0", "/ch{ch2}/main/av_stream",
    "/h264/ch{ch}/main/av_stream", "/Streaming/Channels/{ch}01",                  # Hikvision va o'xshashlar
    "/cam/realmonitor?channel={ch}&subtype=0",                                      # Dahua va o'xshashlar
    "/user={u}&password={p}&channel={ch}&stream=0.sdp?",                            # XMeye / Sofia
    "/live/main?channel={ch}", "/{ch}", "/stream{ch}", "/live/ch{ch}", "/ch{ch}/main", "/h264/ch{ch}/sub/av_stream",
    "/mpeg4/ch{ch2}/main/av_stream", "/Streaming/Channels/{ch}", "/media/video{ch}", "/channel{ch}", "/live{ch0}.264",
    "/av0_{ch0}", "/{ch}/1", "/cam{ch}/h264", "/live/{ch}/main",
    "/h264_stream", "/11", "/live", "/main", "/video1",
]
NO_CH = {"/mpeg4", "/mpeg4cif", "/h264_stream", "/11", "/live", "/main", "/video1"}   # kanal raqamisiz — faqat 1-kanal uchun


def _mask(u: str) -> str:
    """Logga: parolsiz manzil."""
    u = re.sub(r"//[^@/]*@", "//***@", u or "")
    return re.sub(r"(?i)(password|passwd|pwd|pass)=[^&]*", r"\1=***", u)


def _derive(u: str, ch: int) -> list[str]:
    """1-kanalda ishlagan manzildan boshqa kanal manzillari (raqamni almashtirib)."""
    out = []
    for a, b in ((r"channel=1(?!\d)", f"channel={ch}"), (r"/ch01/", f"/ch{ch:02d}/"), (r"/ch1/", f"/ch{ch}/"),
                 (r"ch00_", f"ch{ch - 1:02d}_"), (r"ch0_", f"ch{ch - 1}_"), (r"/Channels/101", f"/Channels/{ch}01"),
                 (r"/Channels/1(?!\d)", f"/Channels/{ch}"), (r"/1/", f"/{ch}/"), (r"video1", f"video{ch}"), (r"stream1", f"stream{ch}"),
                 (r"av0_0", f"av0_{ch - 1}"), (r"cam1/", f"cam{ch}/"), (r"/live1", f"/live{ch}")):
        v = re.sub(a, b, u, count=1)
        if v != u and v not in out:
            out.append(v)
    return out


def init(cfg: dict, save_fn, base: Path):
    _S.update(cfg=cfg, save=save_fn, dir=base / "cctv")
    threading.Thread(target=archive_loop, daemon=True).start()


def cfg() -> dict:
    c = dict((_S["cfg"] or {}).get("cctv") or {})
    c.setdefault("port", 554)
    c.setdefault("http_port", 80)
    c.setdefault("kanallar", 4)
    if c.get("oraliq") in (None, 60):    # arxiv: har necha soniyada bitta kadr (0 — o'chiq); eski 60 s — juda siyrak edi
        c["oraliq"] = 10
    if c.get("hajm_gb") in (None, 3):
        c["hajm_gb"] = 25
    if not c.get("parol"):
        c["parol"] = "123456"             # Seetong DVR/NVR standart paroli (admin / 123456)
    return c


def update_cfg(new: dict) -> dict:
    """Serverdan kelgan sozlama: parol bo'sh bo'lsa eskisi saqlanadi; manzil o'zgarsa topilgan RTSP yo'llari tozalanadi."""
    cur = dict((_S["cfg"] or {}).get("cctv") or {})
    new = dict(new or {})
    if not new.get("parol"):
        new["parol"] = cur.get("parol", "")
    multi = len(set((cur.get("kamera_ip") or {}).values())) > 1 and cur.get("uris")
    changed = any(str(new.get(k, "")) != str(cur.get(k, "")) for k in ("ip", "port", "login", "parol", "http_port", "url"))
    if changed and multi:                             # har kamera o'z IP sida — ro'yxat saqlanadi, faqat login/parol yangilanadi
        for k in ("uris", "sub_uris", "kamera_ip", "snap"):
            if cur.get(k):
                new[k] = dict(cur[k])
        if any(str(new.get(k, "")) != str(cur.get(k, "")) for k in ("login", "parol")):
            for k in ("uris", "sub_uris"):
                new[k] = {ch: _reauth(u, new) for ch, u in new[k].items()} if new.get(k) else {}
        new["kanallar"] = max([int(k) for k in new.get("uris") or {}] or [int(new.get("kanallar") or 1)])
        live_off()
    elif changed:
        new["uris"] = {}
        live_off()
    else:
        for k in ("uris", "sub_uris", "sub_yoq", "kamera_ip", "snap"):     # topilgan manzillar saqlanadi
            if cur.get(k):
                new[k] = cur[k]
        if len(set((cur.get("kamera_ip") or {}).values())) > 1:          # tarmoqdan topilgan kameralar kamaytirilmaydi
            new["kanallar"] = max([int(k) for k in (cur.get("uris") or {})] or [int(new.get("kanallar") or 1)])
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
    jonli = {f"{k[0]}-{k[1]}": {"kadr": v.get("frame") is not None, "xato": v.get("err"), "olik": bool(v.get("dead")),
                                 "yosh": round(time.time() - v["ts"], 1) if v.get("ts") else None} for k, v in list(_LV.items())}
    return {"ip": c.get("ip", ""), "kanallar": c["kanallar"], "oraliq": c["oraliq"], "aniqlangan": sorted((c.get("uris") or {}).keys(), key=int),
            "yollar": {k: _mask(v) for k, v in (c.get("uris") or {}).items()}, "sub": sorted((c.get("sub_uris") or {}).keys()),
            "sub_yoq": c.get("sub_yoq") or [], "kamera_ip": c.get("kamera_ip") or {}, "jonli": jonli, "qidiruv": {str(k): dict(v) for k, v in _FIND.items()},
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
    with urllib.request.urlopen(req, timeout=4) as r:
        return ET.fromstring(r.read())


def _onvif_uris(c: dict) -> dict:
    """ONVIF: bir nechta odatiy portdan birinchi javob berganida har kanalning manzili."""
    last = None
    for port in dict.fromkeys([int(c.get("http_port") or 80), 80, 8000, 8080, 8899, 2000, 5000]):
        if not _port_open(c["ip"], port, 0.8):
            continue
        try:
            r = _onvif_uris_port(c, port)
            if r:
                _S["onvif_port"] = port
                return r
        except Exception as e:  # noqa
            last = e
    if last:
        raise last
    return {}


def _onvif_uris_port(c: dict, port: int) -> dict:
    base = f"http://{c['ip']}:{port}/onvif/device_service"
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
        try:                                               # kamera tayyorlab beradigan JPEG (internet orqali ko'rish uchun)
            sr = _onvif(media, f'<GetSnapshotUri xmlns="http://www.onvif.org/ver10/media/wsdl"><ProfileToken>{tok}</ProfileToken></GetSnapshotUri>',
                        user, pw)
            for el in sr.iter():
                if el.tag.endswith("}Uri") and el.text:
                    _S.setdefault("snap_onvif", {}).setdefault(c["ip"], {})[str(i)] = el.text.strip()
                    break
        except Exception:  # noqa
            pass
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


def _reauth(uri: str, c: dict) -> str:
    """Manzildagi login/parolni yangisiga almashtiradi (IP va yo'l o'zgarmaydi)."""
    p = urlsplit(uri)
    if not p.username:
        return uri
    net = f"{quote(c.get('login') or 'admin', safe='')}:{quote(c.get('parol') or '', safe='')}@{p.hostname}" + (f":{p.port}" if p.port else "")
    return urlunsplit((p.scheme, net, p.path, p.query, p.fragment))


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


def _open(url: str):
    """RTSP/fayl ochish — ulanish va o'qishga 8 s chegara (javobsiz kamera oqimni abadiy osib qo'ymasin)."""
    cv2 = _cv2()
    try:
        return cv2.VideoCapture(url, cv2.CAP_FFMPEG, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 8000])
    except Exception:  # noqa — eski OpenCV
        return cv2.VideoCapture(url, cv2.CAP_FFMPEG)


def _grab(url: str, max_width: int = 960, quality: int = 70, tries: int = 6) -> bytes | None:
    cv2 = _cv2()
    cap = _open(url)
    try:
        if not cap.isOpened():
            return None
        frame, good, t0 = None, 0, time.time()
        for _ in range(80):                    # DVR boshida bo'sh kadrlar beradi — 8 s gacha kutamiz
            ok, f = cap.read()
            if ok and f is not None:
                frame = f
                good += 1
                if good >= max(1, min(tries, 3)):   # bir-ikkita to'g'ri kadrdan keyin (birinchisi ko'pincha kulrang)
                    break
            elif time.time() - t0 > 8:
                break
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
    _auto_find(int(ch))
    st = _FIND.get(int(ch)) or {}
    if st.get("running"):
        raise RuntimeError(f"{ch}-kanal manzili qidirilmoqda… (bir necha daqiqa)")
    raise RuntimeError(f"{ch}-kanal topilmadi ({st.get('sinaldi', 0)} ta manzil sinaldi) — DVR da shu kanalga kamera ulanganini tekshiring")


# Topilmagan kanalni fonda o'zi qidirish: ishlagan kanal manzilidan (raqamni almashtirib), ONVIF va ma'lum yo'llardan.
_FIND = {}                      # kanal -> {"running", "at", "sinaldi"}
_FIND_LOCK = threading.Lock()


def _candidates(ch: int, c: dict) -> list[str]:
    out = []
    for k, u in sorted((c.get("uris") or {}).items(), key=lambda kv: int(kv[0])):   # ishlagan kanal(lar)dan hosil qilish
        out += _derive(u, ch)
        try:                                                                          # boshqa raqamli kanal -> shu kanal
            k = int(k)
            for a, b in ((f"channel={k}", f"channel={ch}"), (f"/ch{k:02d}/", f"/ch{ch:02d}/"), (f"/Channels/{k}01", f"/Channels/{ch}01"),
                         (f"ch{k - 1:02d}_", f"ch{ch - 1:02d}_"), (f"/{k}/", f"/{ch}/"), (f"video{k}", f"video{ch}")):
                if a in u:
                    out.append(u.replace(a, b, 1))
        except Exception:  # noqa
            pass
    auth = f"{quote(c.get('login') or 'admin', safe='')}:{quote(c.get('parol') or '', safe='')}@{c['ip']}"
    for port in dict.fromkeys([int(c.get("port") or 554), 554, 2001]):
        for pth in RTSP_PATHS:
            if pth not in NO_CH:
                out.append(f"rtsp://{auth}:{port}" + _fill(pth, ch, c))
    known = set((c.get("uris") or {}).values())
    return [u for u in dict.fromkeys(out) if u not in known]          # boshqa kanalning aynan o'zi bo'lmasin


def _find_worker(ch: int):
    st = _FIND[ch]
    try:
        c = cfg()
        if c.get("bitta") or ch > 1 or len(set((c.get("kamera_ip") or {}).values())) > 1:   # avval tarmoqdagi boshqa kameralar
            _IPS["at"] = min(_IPS["at"], time.time() - 600)          # 5 daqiqadan keyin qayta qidirishga ruxsat
            _assign_other_ips()
            if str(ch) in (cfg().get("uris") or {}):
                st["topildi"] = "tarmoqdagi alohida kamera"
                return
            if len(set((c.get("kamera_ip") or {}).values())) > 1:
                return                                               # har kamera o'z IP sida — taxminiy kanal yo'llari takror beradi
        try:                                                         # ONVIF bu kanalni bersa — birinchi
            ou = _onvif_uris(c).get(str(ch))
            cands = ([_with_auth(ou, c)] if ou else []) + _candidates(ch, c)
        except Exception:  # noqa
            cands = _candidates(ch, c)
        for u in cands[:45]:
            st["sinaldi"] = st.get("sinaldi", 0) + 1
            if _grab(u, 320, 40, tries=3):
                c = cfg()
                c.setdefault("uris", {})[str(ch)] = u
                _S["cfg"]["cctv"] = c
                _S["save"]()
                log.info("CCTV: %s-kanal topildi: %s", ch, _mask(u))
                st["topildi"] = _mask(u)
                return
        _assign_other_ips()
        if str(ch) in (cfg().get("uris") or {}):
            st["topildi"] = "tarmoqdagi alohida kamera"
            return
        log.info("CCTV: %s-kanal topilmadi (%s ta manzil)", ch, st.get("sinaldi"))
    finally:
        st["running"] = False
        st["at"] = time.time()


_IPS = {"at": 0.0, "lock": threading.Lock()}


def _assign_other_ips():
    """Yetishmayotgan kanallarga tarmoqdagi boshqa kameralarni biriktiradi (15 daqiqada bir marta)."""
    with _IPS["lock"]:
        if time.time() - _IPS["at"] < 300:
            return
        _IPS["at"] = time.time()
        c = cfg()
        n = int(c.get("kanallar") or 0)
        missing = [str(k) for k in range(1, n + 1) if str(k) not in (c.get("uris") or {})]
        multi = len(set((c.get("kamera_ip") or {}).values())) > 1
        if not (missing or multi):
            return
        used = set((c.get("kamera_ip") or {}).values()) | {c.get("ip")}
        got = _other_cameras(c, 64, used)                 # tarmoqdagi HAMMA kamera (yangi qo'shilganlari ham)
        if not got:
            return
        _add_cameras(got, missing)


def _add_cameras(got: list, missing: list) -> int:
    """Topilgan (ip, url) larni avval bo'sh kanallarga, qolganini yangi kanal sifatida qo'shadi. Yangi kanallar soni."""
    c = cfg()
    c.setdefault("uris", {})
    c.setdefault("kamera_ip", {"1": c.get("ip")})
    _dedupe(c)
    known = {_dkey(u) for u in c["uris"].values()}
    slots = [k for k in missing if k not in c["uris"] and int(k) <= int(c.get("kanallar") or 0)]
    n = int(c.get("kanallar") or 0)
    for ip, u in got:
        if _dkey(u) in known:
            continue
        if slots:
            k = slots.pop(0)
        else:
            n += 1
            k = str(n)
        c["uris"][k] = u
        c["kamera_ip"][k] = ip
        sub = (_S.get("found_sub") or {}).get(u) or _sub_guess(u)
        if sub:
            c.setdefault("sub_uris", {})[k] = sub
        known.add(_dkey(u))
    c["kanallar"] = max(n, int(c.get("kanallar") or 0))
    _S["cfg"]["cctv"] = c
    _S["save"]()
    return c["kanallar"]


def _auto_find(ch: int):
    c = cfg()
    if not c.get("ip") or ch > int(c.get("kanallar") or 0):
        return
    with _FIND_LOCK:
        st = _FIND.get(ch)
        if st and (st.get("running") or time.time() - st.get("at", 0) < 600):    # 10 daqiqada bir marta
            return
        _FIND[ch] = {"running": True, "at": time.time(), "sinaldi": 0}
    threading.Thread(target=_find_worker, args=(ch,), daemon=True).start()


def _other_cameras(c: dict, need: int, skip: set) -> list[tuple[str, str]]:
    """Bitta IP da bitta kamera bo'lsa (Seetong IP kameralar): tarmoqdagi boshqa kameralarni topib, ONVIF manzilini oladi.
    Qaytaradi: [(ip, rtsp_manzil)], IP tartibida, faqat kadr bergani."""
    found, diag = [], []
    _S["tarmoq"] = diag
    try:
        devs = scan().get("topildi") or []
    except Exception as e:  # noqa
        log.info("Tarmoq qidiruvi: %s", e)
        diag.append({"xato": str(e)[:100]})
        return found
    for d in devs:
        ip = d.get("ip")
        if not ip or ip in skip or ip == c.get("ip"):
            continue
        rec = {"ip": ip, "portlar": d.get("portlar"), "onvif": d.get("onvif"), "kamera": False}
        diag.append(rec)
        dvr = _dvr_channels(ip, d, c, rec)
        if dvr:
            found += dvr
            rec["kamera"] = len(dvr)
            if len(found) >= need:
                break
            continue
        cc = {**c, "ip": ip}
        u = None
        try:
            _S["sub_uris"] = {}
            ou = _onvif_uris(cc)
            if ou:
                u = _with_auth(ou.get("1") or next(iter(ou.values())), cc)
                sb = (_S.get("sub_uris") or {}).get("1")
                if sb:
                    _S.setdefault("found_sub", {})[u] = _with_auth(sb, cc)
        except Exception:  # noqa
            pass
        cands = [u] if u else []
        auth = f"{quote(c.get('login') or 'admin', safe='')}:{quote(c.get('parol') or '', safe='')}@{ip}"
        if not u and 554 in (d.get("portlar") or []):
            cands += [f"rtsp://{auth}:554/mpeg4", f"rtsp://{auth}:554/11", f"rtsp://{auth}:554/live/ch00_0"]
        rec["sinaldi"] = len(cands)
        for cu in cands:
            if _grab(cu, 320, 40, tries=2):
                rec["kamera"] = True
                found.append((ip, cu))
                log.info("CCTV: tarmoqda kamera topildi %s", _mask(cu))
                break
        if len(found) >= need:
            break
    return found


XM_RTSP = "rtsp://{ip}:554/user={u}&password={p}&channel={ch}&stream=0.sdp?"


def _mark_dvr(ip: str):
    cc = (_S.get("cfg") or {}).get("cctv")
    if isinstance(cc, dict) and ip not in (cc.get("dvr_ip") or []):
        cc["dvr_ip"] = (cc.get("dvr_ip") or []) + [ip]
        _S["save"]()


def _dvr_channels(ip: str, d: dict, c: dict, rec: dict) -> list[tuple[str, str]]:
    """Ko'p kanalli registrator (DVR/NVR, XMeye 34567, Dahua 37777, Hikvision 8000) — hamma kanallari.
    Parol boshqacha bo'lishi mumkin: sozlangan, bo'sh (XMeye standarti), 123456, admin, 12345 sinaladi."""
    ports = d.get("portlar") or []
    if not any(p in ports for p in (34567, 37777, 8000)):
        return []
    user = c.get("login") or "admin"
    for pw in dict.fromkeys([c.get("parol") or "", "", "123456", "admin", "12345"]):
        cc = {**c, "ip": ip, "parol": pw}
        try:
            ou = _onvif_uris(cc)
        except Exception:  # noqa
            ou = {}
        if ou:
            urls = [_with_auth(ou[k], cc) for k in sorted(ou, key=int)]
            for k in sorted(ou, key=int):
                sb = (_S.get("sub_uris") or {}).get(k)
                if sb:
                    _S.setdefault("found_sub", {})[_with_auth(ou[k], cc)] = _with_auth(sb, cc)
            if _grab(urls[0], 320, 40, tries=2):
                rec.update(usul="ONVIF", kanallar=len(urls))
                if len(urls) > 1:
                    _mark_dvr(ip)
                log.info("CCTV: registrator %s — %s ta kanal (ONVIF)", ip, len(urls))
                return [(ip, u) for u in urls]
        if 34567 in ports:                                   # XMeye
            tm = lambda ch: XM_RTSP.format(ip=ip, u=quote(user, safe=""), p=quote(pw, safe=""), ch=ch)   # noqa: E731
            if _grab(tm(1), 320, 40, tries=2):
                out, miss = [(ip, tm(1))], 0
                for ch in range(2, 33):
                    if _grab(tm(ch), 320, 40, tries=2):
                        out.append((ip, tm(ch)))
                        miss = 0
                    else:
                        miss += 1
                        if miss >= 2:
                            break
                rec.update(usul="XMeye", kanallar=len(out))
                if len(out) > 1:
                    _mark_dvr(ip)
                log.info("CCTV: registrator %s — %s ta kanal (XMeye)", ip, len(out))
                return out
    rec["xato"] = "registratorga ulanib bo'lmadi (login/parol boshqa bo'lishi mumkin)"
    return []


def _key(u: str) -> str:
    """Manzil kaliti (login/parolsiz) — bir kamerani ikki marta qo'shmaslik uchun."""
    p = urlsplit(u)
    return f"{p.hostname}:{p.port or 554}{p.path}?{p.query}".lower()


_CHRE = re.compile(r"(?:channel=|/ch|/Channels/|chID=|/cam)(\d+)", re.I)


def _dkey(u: str) -> str:
    """Qurilma kaliti: IP + (bo'lsa) kanal raqami. Bitta kamera turli yo'l/parol ko'rinishida kelsa ham bir xil bo'ladi.
    Oddiy IP kamerada (registrator emas) kanal raqami e'tiborga olinmaydi — XMeye noto'g'ri kanalga ham o'z rasmini beradi."""
    p = urlsplit(u)
    if p.hostname not in set((_S.get("cfg") or {}).get("cctv", {}).get("dvr_ip") or []):
        return f"{p.hostname}#1"
    m = _CHRE.search((p.path or "") + "?" + (p.query or ""))
    n = int(m.group(1)) if m else 1
    if m and "/Channels/" in m.group(0) and n >= 100:
        n //= 100
    return f"{p.hostname}#{n}"


def _sub_guess(u: str) -> str:
    """Ma'lum kameralarda yengil (sub) oqim manzili."""
    if "stream=0.sdp" in u:
        return u.replace("stream=0.sdp", "stream=1.sdp")
    p = urlsplit(u)
    if p.path.rstrip("/").endswith("/mpeg4"):
        return urlunsplit((p.scheme, p.netloc, p.path.rstrip("/") + "cif", p.query, p.fragment))
    if "subtype=0" in u:
        return u.replace("subtype=0", "subtype=1")
    if re.search(r"/Channels/\d01$", p.path):
        return u[:-1] + "2" if u.endswith("01") else u
    return ""


def _dedupe(c: dict) -> bool:
    """Takror qo'shilgan kameralarni olib tashlab, kanallarni ketma-ket qayta raqamlaydi."""
    uris, ips = c.get("uris") or {}, c.get("kamera_ip") or {}
    seen, keep = set(), []
    for k in sorted(uris, key=int):
        kk = _dkey(uris[k])
        if kk in seen:
            continue
        seen.add(kk)
        keep.append(k)
    if len(keep) == len(uris):
        return False
    c["uris"] = {str(i): uris[k] for i, k in enumerate(keep, 1)}
    c["kamera_ip"] = {str(i): ips.get(k) for i, k in enumerate(keep, 1) if ips.get(k)}
    subs = c.get("sub_uris") or {}
    c["sub_uris"] = {str(i): subs[k] for i, k in enumerate(keep, 1) if subs.get(k)}
    c["sub_yoq"] = []
    c["kanallar"] = len(keep)
    log.info("CCTV: takror kameralar olib tashlandi, %s ta qoldi", len(keep))
    return True


def test(kanallar: int | None = None) -> dict:
    """Har kanalga ulanib ko'radi va ishlagan manzilni eslab qoladi (jonli oqimlar yopiladi — DVR ulanishlari bo'shasin)."""
    live_off()
    c = cfg()
    if not c.get("ip"):
        raise RuntimeError("DVR IP manzili kiritilmagan")
    n = max(1, min(int(kanallar or c["kanallar"]), 64))
    t0 = time.time()
    uris, usul, onvif_xato = {}, "", ""
    _S["sub_uris"] = {}
    try:
        uris = {k: _with_auth(v, c) for k, v in _onvif_uris(c).items()}
        usul = "ONVIF" if uris else ""
    except Exception as e:  # noqa
        onvif_xato = f"{type(e).__name__}: {e}"[:120]
        log.info("ONVIF ishlamadi: %s", e)
    own_sub = dict(_S.get("sub_uris") or {})
    natija, rasm1, good_path, first_ok = {}, None, None, None
    auth = f"{quote(c.get('login') or 'admin', safe='')}:{quote(c.get('parol') or '', safe='')}@{c['ip']}"
    ports = [int(c["port"])] + ([554] if int(c["port"]) != 554 else [2001])
    single = usul == "ONVIF" and len(uris) == 1 and n > 1     # bu IP da bitta kamera — qolganlari boshqa IP larda
    alive = bool(uris) or any(_port_open(c["ip"], p, 1.5) for p in dict.fromkeys([int(c["port"]), 554, 80, 2001]))
    for ch in range(1, n + 1):
        if not alive:                                 # IP o'chiq — vaqt yo'qotmay tarmoqdan qidiramiz
            natija[str(ch)] = False
            continue
        if single and ch > 1:
            natija[str(ch)] = False
            continue
        tried = []
        if str(ch) in uris:
            tried.append(uris[str(ch)])
        if c.get("url"):
            tried.append(_fill(c["url"], ch, c))
        if first_ok and ch > 1:
            tried += _derive(first_ok, ch)
        paths = ([good_path] if good_path else []) + [p for p in RTSP_PATHS if p != good_path]
        for port in ports:
            for pth in paths:
                if ch > 1 and pth in NO_CH:
                    continue
                tried.append(f"rtsp://{auth}:{port}" + _fill(pth, ch, c))
        tried = list(dict.fromkeys(tried))
        ok_url = None
        for u in tried[:28]:
            if time.time() - t0 > 400:
                break
            img = _grab(u, 640, 60, tries=3)
            if img:
                ok_url = u
                rasm1 = rasm1 or img
                if ch == 1:
                    first_ok = u
                for pth in RTSP_PATHS:                # keyingi kanallar uchun shu yo'l birinchi sinaladi
                    if pth not in NO_CH and u.endswith(_fill(pth, ch, c)):
                        good_path = pth
                break
        natija[str(ch)] = bool(ok_url)
        if ok_url:
            uris[str(ch)] = ok_url
        elif ch > 1 and not any(natija.values()) and not single:
            break                                     # 1-2 kanal ham ishlamasa — davom etmaymiz (login/parol xato bo'lishi mumkin)
    missing = [k for k, v in natija.items() if not v] + [str(x) for x in range(len(natija) + 1, n + 1)]
    ips = {}
    if (missing or single) and natija.get("1"):       # har kamera o'z IP sida — tarmoqdagi HAMMASI olinadi
        extra = n
        for ip, u in _other_cameras(c, 64, {c["ip"]}):
            if missing:
                k = missing.pop(0)
            else:
                extra += 1
                k = str(extra)
            uris[k], natija[k], ips[k] = u, True, ip
        n = max(n, extra)
        c["kanallar"] = n
    elif not any(natija.values()):                    # sozlangan IP javob bermadi (IP o'zgargan bo'lishi mumkin) —
        found = _other_cameras(c, 64, set())          # tarmoqdagi hamma kamerani topib 1-kanaldan boshlab qo'yamiz
        for i, (ip, u) in enumerate(found, 1):
            uris[str(i)], natija[str(i)], ips[str(i)] = u, True, ip
        if found:
            n = max(n, len(found))
            c["kanallar"] = n
            log.info("CCTV: sozlangan IP javob bermadi, tarmoqdan %s ta kamera topildi", len(found))
    c["uris"] = {k: v for k, v in uris.items() if natija.get(k)}
    c["kamera_ip"] = {**({} if ips.get("1") else (c.get("kamera_ip") or {})), "1": c["ip"], **ips}
    c["sub_uris"] = {k: _with_auth(v, c) for k, v in own_sub.items() if k in c["uris"] and k not in ips}
    for k in ips:
        sb = (_S.get("found_sub") or {}).get(uris[k]) or _sub_guess(uris[k])
        if sb:
            c["sub_uris"][k] = sb
    _dedupe(c)
    c.pop("sub_yoq", None)
    c["bitta"] = bool(single)
    _S["cfg"]["cctv"] = c
    _S["save"]()
    ishladi = sorted([k for k, v in natija.items() if v], key=int)
    out = {"kanallar": n, "kamera_ip": c.get("kamera_ip"), "ishladi": ishladi, "ishlamadi": [k for k in map(str, range(1, n + 1)) if not natija.get(k)], "usul": usul or ("RTSP" if ishladi else ""),
           "yollar": {k: _mask(v) for k, v in c["uris"].items()}, "sub": sorted(c["sub_uris"]), "onvif_xato": onvif_xato,
           "onvif_port": _S.get("onvif_port"), "soniya": round(time.time() - t0)}
    if rasm1:
        out["image_b64"] = base64.b64encode(rasm1).decode()
    if not ishladi:
        out["maslahat"] = ("Ulanib bo'lmadi. Tekshiring: 1) IP to'g'ri va kompyuter DVR bilan bitta tarmoqda; 2) login/parol (DVR "
                           "ekranidagi admin paroli); 3) DVR menyusida RTSP/ONVIF yoqilgan (Network → RTSP / Platform → ONVIF); "
                           "4) port (odatda 554, ba'zan 2001).")
    elif out["ishlamadi"]:
        out["maslahat"] = ("Ba'zi kanallar topilmadi. DVR menyusida o'sha kanalga kamera ulanganini va ONVIF yoqilganini tekshiring "
                           "(Main Menu → Network → ONVIF / Platform).")
    return out


def snapshot(ch: int, max_width: int = 1280, quality: int = 80) -> dict:
    """Rasm — jonli oqim ochiq bo'lsa undan (DVR ga qo'shimcha ulanish yo'q), bo'lmasa asosiy oqimdan."""
    try:
        r = live(int(ch), max(320, min(int(max_width), 1920)), quality, "main", kut=12)
    except Exception:  # noqa — asosiy oqim band/ochilmasa: yengil oqimdagi so'nggi kadr
        r = live(int(ch), max(320, min(int(max_width), 1920)), quality, "sub", kut=8)
    return {"image_b64": r["image_b64"], "mime": "image/jpeg", "kanal": int(ch)}


# ------------------------------------------------------------------ arxiv
def _trim(limit_gb: float):
    d = _S["dir"]
    days = sorted(d.glob("*/*"), key=lambda p: p.name)     # <kanal>/<YYYYMMDD>
    total = sum(f.stat().st_size for f in d.rglob("*.jpg"))
    lim = max(0.2, float(limit_gb)) * 1024 ** 3
    try:
        import shutil
        free = shutil.disk_usage(str(d)).free
        if free < 5 * 1024 ** 3:                   # diskda joy kam — arxiv kichrayadi
            lim = min(lim, max(0.2 * 1024 ** 3, total - (5 * 1024 ** 3 - free)))
    except Exception:  # noqa
        pass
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


def _adir(ch: int, c: dict | None = None) -> str:
    """Kamera arxivi papkasi: IP (+kanal) bo'yicha barqaror nom; manzil noma'lum bo'lsa kanal raqami."""
    c = c or cfg()
    u = (c.get("uris") or {}).get(str(ch))
    return re.sub(r"[^0-9A-Za-z._-]", "_", _dkey(u)) if u else str(ch)


_SNAP = {"at": 0.0, "run": False}


def _snap_url(ch: int, c: dict) -> str | None:
    """Kanalning HTTP surat manzili (kamera IP si o'zgarmagan bo'lsa)."""
    k = (c.get("snap") or {}).get(str(ch))
    ip = (c.get("kamera_ip") or {}).get(str(ch)) or (c.get("ip") if int(ch) == 1 else None)
    if not k or (ip and k.get("ip") != ip):
        return None
    return f"http://{k['ip']}:{k['port']}{k['yol']}"


def _snap_jpeg(ch: int, c: dict, w: int, q: int) -> bytes | None:
    u = _snap_url(ch, c)
    if not u:
        return None
    data = _http_jpeg(u, c.get("login") or "admin", c.get("parol") or "", timeout=4)
    if not data:
        return None
    try:
        import numpy as np
        cv2 = _cv2()
        fr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_REDUCED_COLOR_2 if w <= 960 else cv2.IMREAD_COLOR)
        return _jpeg(fr, w, q) if fr is not None else None
    except Exception:  # noqa
        return data


def _snap_refresh(force: bool = False):
    """Surat manzillarini fonda aniqlaydi (6 soatda bir marta yoki kamera qo'shilsa)."""
    c = cfg()
    want = len(set((c.get("kamera_ip") or {}).values()) or {c.get("ip")})
    have = len(c.get("snap") or {})
    if _SNAP["run"] or (not force and have >= want and time.time() - _SNAP["at"] < 6 * 3600) or \
            (not force and time.time() - _SNAP["at"] < 900):
        return
    _SNAP.update(run=True, at=time.time())

    def go():
        try:
            r = snapinfo()
            log.info("CCTV: %s ta kameraning surat manzili topildi", len(r.get("kameralar") or {}))
        except Exception as e:  # noqa
            log.info("CCTV surat manzillari: %s", e)
        finally:
            _SNAP["run"] = False
    threading.Thread(target=go, daemon=True).start()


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
        _snap_refresh()
        budget = time.time() + max(20, iv * 0.8)          # bitta aylanish vaqti chegarali — kompyuter yuklanib qolmasin
        for ch in range(1, int(c["kanallar"]) + 1):
            if c.get("uris") and str(ch) not in c["uris"] and not c.get("url"):
                continue
            img, err = None, "kadr olinmadi"
            try:
                for key in ((ch, "main"), (ch, "sub")):       # jonli ko'rilayotgan bo'lsa — o'sha kadr (qo'shimcha ulanishsiz)
                    s2 = _LV.get(key)
                    if s2 and s2.get("frame") is not None and time.time() - s2.get("ts", 0) < 10:
                        img = _jpeg(s2["frame"], 640, 55)
                        break
                if not img:
                    img = _snap_jpeg(ch, c, 640, 55)           # kameraning o'z surati — video dekodlashsiz
                if not img and time.time() < budget:
                    u = (c.get("sub_uris") or {}).get(str(ch)) or _uri(ch, c)
                    img = _grab(u, 640, 55, tries=2)
            except Exception as e:  # noqa
                err = str(e)
            if img:
                p = _S["dir"] / _adir(ch, c) / now.strftime("%Y%m%d")
                p.mkdir(parents=True, exist_ok=True)
                (p / (now.strftime("%H%M%S") + ".jpg")).write_bytes(img)
                _S["xato"].pop(str(ch), None)
            else:
                _S["xato"][str(ch)] = f"{now:%H:%M} {err}"[:120]
        n += 1
        if n % 30 == 1:
            try:
                _trim(c.get("hajm_gb") or 25)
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
    dirs = list(dict.fromkeys([_S["dir"] / _adir(ch), _S["dir"] / str(ch)]))
    day = t1.date()
    while day <= t2.date():
        for d in dirs:
            p = d / day.strftime("%Y%m%d")
            if not p.exists():
                continue
            for f in sorted(p.glob("*.jpg")):
                try:
                    t = datetime.strptime(day.strftime("%Y%m%d") + f.stem[:6], "%Y%m%d%H%M%S")
                except ValueError:
                    continue
                if t1 <= t <= t2:
                    files.append((t, f))
            if files and d == dirs[0]:
                break
        day += timedelta(days=1)
    files.sort(key=lambda x: x[0])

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
    have = sorted({p.name for d in dirs if d.exists() for p in d.glob("*") if p.is_dir()})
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
        cap = _open(url)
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
        bad, t_ok = 0, time.time()
        while not st["stop"]:
            ok, f = cap.read()
            if not ok or f is None:
                # ko'p DVR boshida va kalit-kadrgacha bo'sh kadr beradi — darhol yopmaymiz
                bad += 1
                if bad >= 60 or time.time() - t_ok > 12:
                    st["err"] = "kadr kelmayapti"
                    break
                time.sleep(0.05)
                continue
            bad, t_ok = 0, time.time()
            st["frame"], st["ts"] = f, time.time()
            fails = 0
            if time.time() - st["last"] > (60 if key[1] == "sub" else 30):    # hech kim ko'rmayapti — yopamiz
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
        if sifat == "sub":
            other = _LV.get((int(ch), "main"))
            if other and not other.get("dead"):          # asosiy oqim allaqachon ochiq — o'shandan
                other["last"] = time.time()
                return other
            if str(ch) not in (cfg().get("sub_yoq") or []):
                url = (cfg().get("sub_uris") or {}).get(str(ch)) or main
        else:
            other = _LV.get((int(ch), "sub"))
            if other and not other.get("dead") and other["url"] == main:   # sub o'rnida asosiy oqim ochilgan
                other["last"] = time.time()
                return other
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


def live(ch: int, w: int = 960, q: int = 60, sifat: str = "sub", kut: float = 14.0) -> dict:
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
    if _dedupe(c):
        live_off()
        _S["cfg"]["cctv"] = c
        _S["save"]()
    chs = [int(x) for x in (kanallar or range(1, int(c["kanallar"]) + 1))][:64]
    if len(set((c.get("kamera_ip") or {}).values())) > 1 and time.time() - _IPS["at"] > 900:
        threading.Thread(target=_assign_other_ips, daemon=True).start()     # tarmoqqa yangi kamera qo'shilgan bo'lsa
    _snap_refresh()
    snap = {ch for ch in chs if _snap_url(ch, c)}
    got = {}
    if snap:                                         # kameraning o'z surati: video dekodlashsiz, parallel
        with ThreadPoolExecutor(min(12, len(snap))) as ex:
            for ch, img in zip(sorted(snap), ex.map(lambda x: _snap_jpeg(x, c, w, q), sorted(snap))):
                if img:
                    got[ch] = img
    rtsp = [ch for ch in chs if ch not in got]
    for ch in rtsp:                                  # qolganlari — RTSP (parallel ochiladi)
        try:
            _live_state(ch, "sub")
        except Exception:  # noqa
            pass
    out = []
    end = time.time() + 12                           # hammasi uchun umumiy kutish (ketma-ket emas)
    for ch in chs:
        if ch in got:
            out.append({"kanal": ch, "b64": base64.b64encode(got[ch]).decode(), "yoshi": 0, "manba": "surat"})
        else:
            try:
                r = live(ch, w, q, "sub", kut=max(0.5, end - time.time()))
                out.append({"kanal": ch, "b64": r["image_b64"], "yoshi": r["yoshi"]})
            except Exception as e:  # noqa
                out.append({"kanal": ch, "xato": str(e)[:160]})
        try:                                          # diagnostika: kanal qaysi kamera (IP+kanal), parolsiz
            u = (c.get("uris") or {}).get(str(ch))
            out[-1]["qurilma"] = _dkey(u) if u else ""
        except Exception:  # noqa
            pass
    return {"kameralar": out, "kanallar": int(cfg().get("kanallar") or len(chs)), "tarmoq": (_S.get("tarmoq") or [])[:40]}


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


def live_off(faqat_asosiy: bool = False) -> dict:
    """Jonli oqimlarni yopadi. faqat_asosiy — yengil (sub) oqimlar ochiq qoladi: keyingi ochilish darhol."""
    with _LV_LOCK:
        for (ch, sifat), st in _LV.items():
            if faqat_asosiy and sifat == "sub" and st.get("url") != st.get("main"):
                continue
            st["stop"] = True
    return {"yopildi": True}



# ------------------------------------------------------------------ kamera rasmi HTTP orqali (internetdan, kompyutersiz ko'rish uchun)
SNAP_PATHS = ["/cgi-bin/snapshot.cgi?loginuse={u}&loginpas={p}", "/img/snapshot.cgi?size=2", "/snapshot.jpg",
              "/cgi-bin/snapshot.cgi", "/tmpfs/auto.jpg", "/ISAPI/Streaming/channels/101/picture", "/webcapture.jpg?command=snap&channel=1",
              "/snap.jpg", "/image.jpg"]


def _http_jpeg(url: str, user: str, pw: str, timeout: float = 6) -> bytes | None:
    """HTTP orqali JPEG (Basic yoki Digest parol bilan)."""
    pm = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    pm.add_password(None, url, user, pw)
    op = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(pm), urllib.request.HTTPBasicAuthHandler(pm))
    try:
        with op.open(urllib.request.Request(url, headers={"User-Agent": "MUDIR"}), timeout=timeout) as r:
            data = r.read(6 * 1024 * 1024)
        return data if data[:2] == b"\xff\xd8" else None
    except Exception:  # noqa
        return None


def snapinfo() -> dict:
    """Har kamera uchun HTTP rasm manzili (IP, port, yo'l) — server internet orqali o'zi olishi uchun."""
    c = cfg()
    user, pw = c.get("login") or "admin", c.get("parol") or ""
    ips = dict(c.get("kamera_ip") or {})
    if not ips and c.get("ip"):
        ips = {"1": c["ip"]}
    known = c.get("snap") or {}
    out = {}
    for ch, ip in sorted(ips.items(), key=lambda kv: int(kv[0])):
        k = known.get(ch)
        if k and k.get("ip") == ip and _http_jpeg(f"http://{ip}:{k['port']}{k['yol']}", user, pw):
            out[ch] = k
            continue
        cands = []
        for u in (_S.get("snap_onvif", {}).get(ip) or {}).values():
            sp = urlsplit(u)
            cands.append((sp.port or 80, (sp.path or "/") + (f"?{sp.query}" if sp.query else "")))
        if not cands:
            try:                                            # ONVIF dan so'rab ko'ramiz (GetSnapshotUri)
                _onvif_uris({**c, "ip": ip})
                for u in (_S.get("snap_onvif", {}).get(ip) or {}).values():
                    sp = urlsplit(u)
                    cands.append((sp.port or 80, (sp.path or "/") + (f"?{sp.query}" if sp.query else "")))
            except Exception:  # noqa
                pass
        for port in dict.fromkeys([80, int(c.get("http_port") or 80), 2001, 8080]):
            for pth in SNAP_PATHS:
                cands.append((port, pth.replace("{u}", quote(user, safe="")).replace("{p}", quote(pw, safe=""))))
        for port, pth in list(dict.fromkeys(cands))[:30]:
            if not _port_open(ip, port, 0.6):
                continue
            if _http_jpeg(f"http://{ip}:{port}{pth}", user, pw):
                out[ch] = {"ip": ip, "port": port, "yol": pth}
                break
    c = cfg()
    c["snap"] = out
    _S["cfg"]["cctv"] = c
    _S["save"]()
    return {"kameralar": out, "login": user, "kamera_ip": ips}


# ------------------------------------------------------------------ atrofdagi qurilmalar (tarmoq va Wi-Fi)
OUI = {  # MAC boshi -> ishlab chiqaruvchi (eng ko'p uchraydiganlari)
    "BC:AD:28": "Hikvision", "C0:56:E3": "Hikvision", "44:19:B6": "Hikvision", "4C:BD:8F": "Hikvision", "54:C4:15": "Hikvision",
    "3C:EF:8C": "Dahua", "90:02:A9": "Dahua", "E0:50:8B": "Dahua", "4C:11:BF": "Dahua", "00:12:12": "XMeye/Xiongmai",
    "00:12:16": "XMeye/Xiongmai", "00:12:41": "XMeye/Xiongmai", "00:40:48": "Topsee/Seetong", "E4:24:6C": "Topsee/Seetong",
    "50:C7:BF": "TP-Link", "C0:4A:00": "TP-Link", "98:DA:C4": "TP-Link", "F4:F2:6D": "TP-Link", "60:32:B1": "TP-Link",
    "B0:4E:26": "TP-Link", "14:EB:B6": "TP-Link", "00:E0:4C": "Realtek", "54:E1:AD": "LCFC (Lenovo)", "00:1A:79": "Huawei",
    "48:46:FB": "Huawei", "E8:CD:2D": "Huawei", "28:6E:D4": "Huawei", "64:09:80": "Xiaomi", "28:6C:07": "Xiaomi",
    "78:11:DC": "Xiaomi", "F8:A2:D6": "Xiaomi", "8C:79:F5": "Samsung", "5C:0A:5B": "Samsung", "A8:9C:ED": "Xiaomi",
    "3C:5A:B4": "Google", "F4:F5:D8": "Google", "AC:BC:32": "Apple", "F0:18:98": "Apple", "3C:22:FB": "Apple",
    "00:1B:21": "Intel", "3C:A9:F4": "Intel", "A4:C3:F0": "Intel", "00:15:5D": "Microsoft Hyper-V", "00:50:56": "VMware",
    "00:80:77": "Brother", "30:05:5C": "Brother", "00:1E:0B": "HP", "3C:D9:2B": "HP", "00:00:48": "Epson", "64:EB:8C": "Epson",
    "00:00:85": "Canon", "00:1E:8F": "Canon", "D8:0D:17": "TP-Link", "00:0C:29": "VMware", "B8:27:EB": "Raspberry Pi",
    "DC:A6:32": "Raspberry Pi", "18:FE:34": "Espressif (IoT)", "24:0A:C4": "Espressif (IoT)", "84:F3:EB": "Espressif (IoT)",
    "00:1D:0F": "TP-Link", "E8:48:B8": "TP-Link", "CC:2D:21": "Tenda", "C8:3A:35": "Tenda", "04:95:E6": "Tenda",
    "00:0F:E2": "H3C", "00:E0:FC": "Huawei", "70:4F:57": "TP-Link", "9C:A2:F4": "TP-Link", "D4:6E:0E": "TP-Link",
    "00:26:5A": "D-Link", "1C:7E:E5": "D-Link", "C8:D3:A3": "D-Link", "F0:B4:29": "Xiaomi", "00:23:24": "Mikrotik",
    "4C:5E:0C": "MikroTik", "6C:3B:6B": "MikroTik", "B8:69:F4": "MikroTik", "E4:8D:8C": "MikroTik",
}
SCAN_PORTS = [80, 443, 22, 23, 53, 139, 445, 3389, 554, 8000, 8080, 34567, 37777, 9100, 631, 515, 62078, 5555, 8008, 8009, 1900, 7000]


def _arp() -> dict:
    """Kompyuterning ARP jadvali: {ip: mac} (tarmoqdagi har qurilma yuborgan javobdan)."""
    import subprocess
    out = {}
    try:
        txt = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:  # noqa
        return out
    for m in re.finditer(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", txt):
        mac = m.group(2).upper().replace("-", ":")
        if mac not in ("FF:FF:FF:FF:FF:FF",) and not mac.startswith("01:00:5E"):
            out[m.group(1)] = mac
    return out


def _ssdp(timeout: float = 3.0) -> dict:
    """UPnP/SSDP — televizor, router, media qurilmalar o'zlarini e'lon qiladi: {ip: server matni}."""
    msg = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n").encode()
    res = {}
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sk.settimeout(0.5)
        sk.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        for _ in range(2):
            sk.sendto(msg, ("239.255.255.250", 1900))
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = sk.recvfrom(4096)
            except socket.timeout:
                continue
            t = data.decode(errors="ignore")
            m = re.search(r"(?im)^server:\s*(.+)$", t)
            if m and addr[0] not in res:
                res[addr[0]] = m.group(1).strip()[:80]
            else:
                res.setdefault(addr[0], "UPnP qurilma")
            lm = re.search(r"(?im)^location:\s*(\S+)$", t)
            if lm:
                _S.setdefault("upnp_loc", {}).setdefault(addr[0], lm.group(1).strip())
        sk.close()
    except Exception:  # noqa
        pass
    return res


def _wifi() -> list[dict]:
    """Atrofdagi Wi-Fi tarmoqlari (kompyuterda Wi-Fi adapter bo'lsa): nomi, signal kuchi, kanal, himoya."""
    import subprocess
    try:
        txt = subprocess.run(["netsh", "wlan", "show", "networks", "mode=bssid"], capture_output=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.decode("cp866", errors="ignore")
    except Exception:  # noqa
        return []
    nets, cur = [], None
    for line in txt.splitlines():
        line = line.strip()
        m = re.match(r"^SSID \d+\s*:\s*(.*)$", line)
        if m:
            cur = {"nomi": m.group(1) or "(yashirin)", "nuqtalar": []}
            nets.append(cur)
            continue
        if cur is None or ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        kl = k.lower()
        if kl.startswith("bssid"):
            cur["nuqtalar"].append({"mac": v.upper()})
        elif ("signal" in kl or "сигнал" in kl) and cur["nuqtalar"]:
            cur["nuqtalar"][-1]["signal"] = int(re.sub(r"\D", "", v) or 0)
        elif ("channel" in kl or "канал" in kl) and "band" not in kl and cur["nuqtalar"]:
            cur["nuqtalar"][-1]["kanal"] = v
        elif "authentication" in kl or "проверка подлинности" in kl:
            cur["himoya"] = v
    for n in nets:
        n["signal"] = max([p.get("signal", 0) for p in n["nuqtalar"]] or [0])
    return sorted(nets, key=lambda n: -n["signal"])


# ---- qurilma firmasi va modeli
_OUI_DB = {"d": None, "loading": False}
_BRANDS = {  # uzun rasmiy nom -> qisqa firma nomi
    "samsung": "Samsung", "asustek": "Asus", "asus": "Asus", "lenovo": "Lenovo", "hewlett": "HP", "hp inc": "HP", "dell": "Dell",
    "acer": "Acer", "apple": "Apple", "xiaomi": "Xiaomi", "huawei": "Huawei", "honor": "Honor", "oppo": "Oppo", "vivo": "Vivo",
    "realme": "Realme", "oneplus": "OnePlus", "tecno": "Tecno", "infinix": "Infinix", "itel": "itel", "transsion": "Tecno/Infinix",
    "motorola": "Motorola", "nokia": "Nokia", "sony": "Sony", "lg electronics": "LG", "google": "Google", "microsoft": "Microsoft",
    "intel": "Intel", "realtek": "Realtek", "tp-link": "TP-Link", "tp link": "TP-Link", "d-link": "D-Link", "tenda": "Tenda",
    "mikrotik": "MikroTik", "routerboard": "MikroTik", "zte": "ZTE", "hikvision": "Hikvision", "dahua": "Dahua",
    "xiongmai": "XMeye", "epson": "Epson", "canon": "Canon", "brother": "Brother", "kyocera": "Kyocera", "xerox": "Xerox",
    "msi": "MSI", "micro-star": "MSI", "gigabyte": "Gigabyte", "toshiba": "Toshiba", "fujitsu": "Fujitsu", "panasonic": "Panasonic",
    "hisense": "Hisense", "tcl": "TCL", "artel": "Artel", "shenzhen": "", "espressif": "Espressif (IoT)", "amazon": "Amazon",
    "liteon": "Lite-On", "azurewave": "AzureWave", "hon hai": "Foxconn", "foxconn": "Foxconn", "murata": "Murata",
}
# Samsung model kodlari -> sotuvdagi nomi (eng ko'p uchraydiganlari)
_SM = {"A525": "Galaxy A52", "A526": "Galaxy A52 5G", "A528": "Galaxy A52s", "A536": "Galaxy A53", "A546": "Galaxy A54", "A556": "Galaxy A55",
       "A515": "Galaxy A51", "A505": "Galaxy A50", "A325": "Galaxy A32", "A336": "Galaxy A33", "A346": "Galaxy A34", "A356": "Galaxy A35",
       "A225": "Galaxy A22", "A235": "Galaxy A23", "A245": "Galaxy A24", "A255": "Galaxy A25", "A125": "Galaxy A12", "A135": "Galaxy A13",
       "A145": "Galaxy A14", "A155": "Galaxy A15", "A057": "Galaxy A05s", "A055": "Galaxy A05", "A045": "Galaxy A04", "A035": "Galaxy A03",
       "A715": "Galaxy A71", "A725": "Galaxy A72", "A736": "Galaxy A73", "M325": "Galaxy M32", "M336": "Galaxy M33", "M346": "Galaxy M34",
       "S901": "Galaxy S22", "S906": "Galaxy S22+", "S908": "Galaxy S22 Ultra", "S911": "Galaxy S23", "S918": "Galaxy S23 Ultra",
       "S921": "Galaxy S24", "S928": "Galaxy S24 Ultra", "S711": "Galaxy S23 FE", "G991": "Galaxy S21", "G998": "Galaxy S21 Ultra",
       "G990": "Galaxy S21 FE", "N986": "Galaxy Note20 Ultra", "F936": "Galaxy Z Fold4", "F721": "Galaxy Z Flip4", "X205": "Galaxy Tab A8"}


def _brand(name: str) -> str:
    n = (name or "").lower()
    for k, v in _BRANDS.items():
        if k in n:
            return v
    w = re.sub(r"[,.].*$", "", name or "").strip()
    return " ".join(w.split()[:2])[:24]


def _oui_load():
    """IEEE ning to'liq MAC ro'yxati (30 000+ firma) — bir marta yuklab olinib, kompyuterda saqlanadi."""
    import json as _j
    f = _S["dir"].parent / "oui.json"
    try:
        if f.exists():
            _OUI_DB["d"] = _j.loads(f.read_text(encoding="utf-8"))
            return
    except Exception:  # noqa
        pass
    if _OUI_DB["loading"]:
        return
    _OUI_DB["loading"] = True

    def dl():
        try:
            req = urllib.request.Request("https://standards-oui.ieee.org/oui/oui.txt", headers={"User-Agent": "Mozilla/5.0 MUDIR"})
            with urllib.request.urlopen(req, timeout=90) as r:
                txt = r.read().decode("utf-8", errors="ignore")
            d = {}
            for m in re.finditer(r"^([0-9A-F]{2})-([0-9A-F]{2})-([0-9A-F]{2})\s+\(hex\)\s+(.+)$", txt, re.M):
                b = _brand(m.group(4).strip())
                if b:
                    d[f"{m.group(1)}:{m.group(2)}:{m.group(3)}"] = b
            if len(d) > 1000:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(_j.dumps(d), encoding="utf-8")
                _OUI_DB["d"] = d
                log.info("MAC firmalari ro'yxati yuklandi: %s ta", len(d))
        except Exception as e:  # noqa
            log.info("MAC ro'yxati yuklanmadi: %s", e)
        finally:
            _OUI_DB["loading"] = False
    threading.Thread(target=dl, daemon=True).start()


def _vendor(mac: str) -> str:
    if not mac:
        return ""
    if mac[1] in "26AE":
        return ""                                   # tasodifiy (shaxsiy) MAC — firma yashirilgan
    if _OUI_DB["d"] is None:
        _oui_load()
    return (_OUI_DB["d"] or {}).get(mac[:8]) or OUI.get(mac[:8], "")


def _netbios(ip: str, t: float = 0.8) -> str:
    """Windows kompyuter nomi (NetBIOS NBSTAT so'rovi, UDP 137)."""
    q = (b"\x81\x23\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x20" + b"CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" + b"\x00\x00\x21\x00\x01")
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sk.settimeout(t)
        sk.sendto(q, (ip, 137))
        data, _ = sk.recvfrom(1024)
        n = data[56]
        for i in range(n):
            off = 57 + i * 18
            name = data[off:off + 15].decode("ascii", errors="ignore").strip()
            typ, flags = data[off + 15], data[off + 16]
            if typ == 0 and not (flags & 0x80) and name:
                return name
    except Exception:  # noqa
        return ""
    finally:
        sk.close()
    return ""


def _upnp_desc(loc: str) -> dict:
    """UPnP qurilma tavsifi: friendlyName, manufacturer, modelName (televizor, printer, router...)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(loc, headers={"User-Agent": "MUDIR"}), timeout=3) as r:
            x = r.read(60000).decode("utf-8", errors="ignore")
        g = lambda tag: (re.search(rf"<{tag}>([^<]{{1,80}})</{tag}>", x) or [None, ""])[1].strip()  # noqa: E731
        return {"nomi": g("friendlyName"), "firma": g("manufacturer"), "model": g("modelName")}
    except Exception:  # noqa
        return {}


def _model_name(model: str) -> str:
    """'samsung SM-A525F' -> 'Galaxy A52'."""
    m = re.search(r"SM-([A-Z]\d{3})", model or "", re.I)
    if m and m.group(1).upper() in _SM:
        return _SM[m.group(1).upper()]
    return re.sub(r"^(samsung|xiaomi|redmi|huawei|honor|oppo|vivo|realme|tecno|infinix)\s+", "", (model or "").strip(), flags=re.I)


def _guess(ip: str, ports: list, vendor: str, mac: str, gw: set, upnp: str) -> str:
    v, ps = (vendor or "").lower(), set(ports)
    if ip in gw:
        return "router"
    if ps & {34567, 37777} or (ps & {554} and ps & {8000}):
        return "registrator"
    if 554 in ps or any(x in v for x in ("hikvision", "dahua", "xmeye", "topsee")):
        return "kamera"
    if ps & {9100, 631, 515} or any(x in v for x in ("epson", "canon", "brother")):
        return "printer"
    if 62078 in ps or "apple" in v:
        return "iphone/apple"
    if ps & {8008, 8009} or "google" in v or "tv" in (upnp or "").lower():
        return "televizor/media"
    if ps & {3389, 445, 139}:
        return "kompyuter"
    if 5555 in ps:
        return "android"
    if mac and len(mac) > 1 and mac[1] in "26AE":
        return "telefon (tasodifiy MAC)"
    if "espressif" in v:
        return "aqlli qurilma (IoT)"
    if ps & {22}:
        return "server/linux"
    if ps & {80, 443, 8080}:
        return "veb qurilma"
    return "noma'lum"


def nearby() -> dict:
    """Atrofdagi qurilmalar: ofis tarmog'idagi har IP (MAC, ishlab chiqaruvchi, nomi, ochiq portlar, turi) + Wi-Fi tarmoqlari."""
    t0 = time.time()
    mine = _local_ips()
    nets = {".".join(ip.split(".")[:3]) for ip in mine}
    cand = [f"{n}.{i}" for n in nets for i in range(1, 255)]
    found = {}

    def probe(ip):
        op = [p for p in SCAN_PORTS if _port_open(ip, p, 0.3)]
        if op:
            found[ip] = op
    with ThreadPoolExecutor(96) as ex:
        list(ex.map(probe, cand))
    upnp, onvif = _ssdp(), {}
    try:
        onvif = _ws_discovery()
    except Exception:  # noqa
        pass
    arp = _arp()                                  # skan paytida javob bergan hamma qurilma ARP ga tushadi
    ips = {ip for ip in set(found) | set(arp) | set(upnp) | set(onvif) if ".".join(ip.split(".")[:3]) in nets}
    gw = {f"{n}.1" for n in nets} | {f"{n}.254" for n in nets}

    def name(ip):
        try:
            socket.setdefaulttimeout(1.5)
            return socket.gethostbyaddr(ip)[0]
        except Exception:  # noqa
            return ""
        finally:
            socket.setdefaulttimeout(None)
    with ThreadPoolExecutor(32) as ex:
        names = dict(zip(sorted(ips), ex.map(name, sorted(ips))))
    cams = set((cfg().get("kamera_ip") or {}).values()) | {cfg().get("ip")}
    locs = {ip: u for ip, u in (_S.get("upnp_loc") or {}).items() if ip in ips}
    with ThreadPoolExecutor(32) as ex:
        nb = dict(zip(sorted(ips), ex.map(_netbios, sorted(ips))))
        ud = dict(zip(list(locs), ex.map(_upnp_desc, list(locs.values()))))
    try:
        app = {x["ip"]: x for x in ask_devices(None, 2.5).get("javob_berdi") or []}   # MUDIR ilovasi bor qurilmalar o'z modelini aytadi
    except Exception:  # noqa
        app = {}
    out = []
    for ip in sorted(ips, key=lambda x: tuple(int(p) for p in x.split("."))):
        mac = arp.get(ip, "")
        ven = _vendor(mac)
        ports = found.get(ip, [])
        u = ud.get(ip) or {}
        a = app.get(ip) or {}
        if a.get("model"):
            ven = _brand(a["model"]) or ven
        elif u.get("firma"):
            ven = _brand(u["firma"]) or ven
        model = _model_name(a.get("model", "")) or u.get("model") or ""
        host = (nb.get(ip) or names.get(ip, "")).split(".")[0]
        d = {"ip": ip, "mac": mac, "ishlab_chiqaruvchi": ven, "model": model, "nomi": u.get("nomi") or a.get("nomi") or host,
             "kompyuter_nomi": host, "portlar": ports,
             "turi": "shu kompyuter" if ip in mine else ("telefon" if a else _guess(ip, ports, ven, mac, gw, upnp.get(ip, ""))),
             "upnp": upnp.get(ip, ""), "onvif": ip in onvif, "mudir_kamera": ip in cams,
             "mudir_ilova": a.get("holat") or ""}
        if d["turi"] == "kompyuter" and re.search(r"(?i)laptop|notebook|book|noutbuk", host + model):
            d["turi"] = "noutbuk"
        if not d["turi"].startswith("shu") and d["turi"] in ("noma'lum", "veb qurilma") and ven in ("Samsung", "Xiaomi", "Huawei", "Honor", "Oppo",
                                                                                               "Vivo", "Realme", "Tecno", "Infinix", "OnePlus"):
            d["turi"] = "telefon"
        d["sarlavha"] = " ".join(x for x in [ven, model if model and model.lower() not in ven.lower() else ""] if x).strip()
        if d["onvif"] and d["turi"] in ("noma'lum", "veb qurilma"):
            d["turi"] = "kamera"
        out.append(d)
    return {"tarmoq": sorted(nets), "kompyuter_ip": mine, "qurilmalar": out, "wifi": _wifi(), "soniya": round(time.time() - t0)}


def ask_devices(ips: list | None = None, kut: float = 4.0) -> dict:
    """Tarmoqdagi qurilmalarga MUDIR ulanish so'rovi (UDP 47800). MUDIR ilovasi bor telefon ekranida ulash kodi chiqadi.
    Javob: qaysilari so'rovni qabul qildi (kod tarmoqdan qaytmaydi — faqat qurilma ekranida)."""
    msg = b"MUDIR?ulash"
    targets = [str(x) for x in (ips or []) if re.match(r"^\d+\.\d+\.\d+\.\d+$", str(x))]
    nets = {".".join(ip.split(".")[:3]) for ip in _local_ips()}
    if not targets:                                        # hammasi: tarmoqdagi har IP (+ keng tarqatish)
        targets = [f"{n}.{i}" for n in nets for i in range(1, 255)]
    got = {}
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sk.settimeout(0.3)
        for _ in range(2):
            for ip in targets:
                try:
                    sk.sendto(msg, (ip, 47800))
                except OSError:
                    pass
            if not ips:
                for n in nets:
                    try:
                        sk.sendto(msg, (f"{n}.255", 47800))
                    except OSError:
                        pass
            try:
                sk.sendto(msg, ("255.255.255.255", 47800))
            except OSError:
                pass
            end = time.time() + kut / 2
            while time.time() < end:
                try:
                    data, addr = sk.recvfrom(512)
                except socket.timeout:
                    continue
                except OSError:
                    break
                t = data.decode(errors="ignore")
                if t.startswith("MUDIR!"):
                    holat, _, rest = t[6:].partition("|")
                    nomi, _, model = rest.partition("|")
                    got[addr[0]] = {"ip": addr[0], "holat": holat, "nomi": nomi[:40], "model": model[:40]}
    finally:
        sk.close()
    return {"javob_berdi": sorted(got.values(), key=lambda x: tuple(int(p) for p in x["ip"].split("."))),
            "yuborildi": len(targets)}


# ------------------------------------------------------------------ RTSP mijoz: kamera dinamigiga ovoz (ONVIF backchannel)
# va registrator / kamera xotira kartasidagi yozuvni olish (ONVIF Profile G replay). OpenCV maxsus RTSP sarlavhalarini
# (Require: www.onvif.org/ver20/backchannel, onvif-replay, Range: clock=...) yubora olmaydi — shuning uchun o'z mijozimiz.
class _Rtsp:
    def __init__(self, url: str, user: str = "", pw: str = "", timeout: float = 10):
        from urllib.parse import unquote
        p = urlsplit(url)
        self.host, self.port = p.hostname, p.port or 554
        self.user = user or unquote(p.username or "")
        self.pw = pw if pw else unquote(p.password or "")
        self.url = urlunsplit((p.scheme or "rtsp", f"{p.hostname}:{self.port}", p.path or "/", p.query, ""))
        self.sk = socket.create_connection((self.host, self.port), timeout=timeout)
        self.sk.settimeout(timeout)
        self.cseq, self.auth, self.session, self.buf = 0, None, None, b""

    def close(self):
        try:
            self.sk.close()
        except Exception:  # noqa
            pass

    def _recv(self) -> bytes:
        d = self.sk.recv(65536)
        if not d:
            raise ConnectionError("RTSP ulanish uzildi")
        return d

    def _auth_hdr(self, method: str, uri: str) -> str:
        if not self.auth:
            return ""
        if self.auth[0] == "basic":
            return "Authorization: Basic " + base64.b64encode(f"{self.user}:{self.pw}".encode()).decode()
        realm, nonce = self.auth[1], self.auth[2]
        md5 = lambda s: hashlib.md5(s.encode()).hexdigest()  # noqa: E731
        resp = md5(f"{md5(f'{self.user}:{realm}:{self.pw}')}:{nonce}:{md5(f'{method}:{uri}')}")
        return f'Authorization: Digest username="{self.user}", realm="{realm}", nonce="{nonce}", uri="{uri}", response="{resp}"'

    def _response(self):
        while True:
            if self.buf[:1] == b"$":                       # oraliqda kelgan media paketini o'tkazib yuboramiz
                while len(self.buf) < 4:
                    self.buf += self._recv()
                n = int.from_bytes(self.buf[2:4], "big")
                while len(self.buf) < 4 + n:
                    self.buf += self._recv()
                self.buf = self.buf[4 + n:]
                continue
            if b"\r\n\r\n" in self.buf:
                break
            self.buf += self._recv()
        head, _, rest = self.buf.partition(b"\r\n\r\n")
        lines = head.decode(errors="ignore").split("\r\n")
        try:
            code = int(lines[0].split()[1])
        except Exception:  # noqa
            code = 0
        hdrs = {}
        for ln in lines[1:]:
            k, _, v = ln.partition(":")
            hdrs.setdefault(k.strip().lower(), v.strip())
            if k.strip().lower() == "www-authenticate":
                hdrs.setdefault("_auth", []).append(v.strip())
        n = int(hdrs.get("content-length") or 0)
        while len(rest) < n:
            rest += self._recv()
        self.buf = rest[n:]
        return code, hdrs, rest[:n].decode(errors="ignore")

    def req(self, method: str, uri: str | None = None, headers: dict | None = None, _retry: bool = True):
        uri = uri or self.url
        self.cseq += 1
        lines = [f"{method} {uri} RTSP/1.0", f"CSeq: {self.cseq}", "User-Agent: MUDIR"]
        if self.session:
            lines.append(f"Session: {self.session}")
        a = self._auth_hdr(method, uri)
        if a:
            lines.append(a)
        lines += [f"{k}: {v}" for k, v in (headers or {}).items()]
        self.sk.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        code, hdrs, body = self._response()
        if code == 401 and _retry:
            ch = hdrs.get("_auth") or []
            dg = next((x for x in ch if x.lower().startswith("digest")), None)
            if dg:
                f = dict(re.findall(r'(\w+)="([^"]*)"', dg))
                self.auth = ("digest", f.get("realm", ""), f.get("nonce", ""))
            else:
                self.auth = ("basic",)
            return self.req(method, uri, headers, False)
        if hdrs.get("session"):
            self.session = hdrs["session"].split(";")[0].strip()
        return code, hdrs, body

    def packet(self):
        """Interleaved (TCP) media paketi: (kanal, bayt)."""
        while True:
            while len(self.buf) < 4:
                self.buf += self._recv()
            if self.buf[:1] != b"$":                      # RTSP javobi (masalan keep-alive) — o'tkazamiz
                if b"\r\n\r\n" in self.buf:
                    self._response()
                    continue
                self.buf += self._recv()
                continue
            ch, n = self.buf[1], int.from_bytes(self.buf[2:4], "big")
            while len(self.buf) < 4 + n:
                self.buf += self._recv()
            pkt, self.buf = self.buf[4:4 + n], self.buf[4 + n:]
            return ch, pkt


def _sdp(sdp: str, base: str) -> list[dict]:
    """SDP -> media ro'yxati: {kind, pt, codec, rate, dir, control, fmtp}."""
    out, cur, sess_dir = [], None, ""
    for ln in sdp.splitlines():
        ln = ln.strip()
        if ln.startswith("m="):
            parts = ln[2:].split()
            cur = {"kind": parts[0], "pt": int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0, "codec": "", "rate": 0,
                   "dir": "", "control": "", "fmtp": ""}
            out.append(cur)
        elif ln in ("a=sendonly", "a=recvonly", "a=sendrecv", "a=inactive"):
            if cur is None:
                sess_dir = ln[2:]
            else:
                cur["dir"] = ln[2:]
        elif cur is not None and ln.startswith("a=rtpmap:"):
            m = re.match(r"a=rtpmap:(\d+)\s+([^/]+)/(\d+)", ln)
            if m and int(m.group(1)) == cur["pt"]:
                cur["codec"], cur["rate"] = m.group(2).upper(), int(m.group(3))
        elif cur is not None and ln.startswith("a=fmtp:"):
            cur["fmtp"] = ln.split(" ", 1)[1] if " " in ln else ""
        elif cur is not None and ln.startswith("a=control:"):
            cur["control"] = ln[10:]
    for m in out:
        m["dir"] = m["dir"] or sess_dir
        if not m["codec"] and m["kind"] == "audio":
            m["codec"], m["rate"] = {0: ("PCMU", 8000), 8: ("PCMA", 8000)}.get(m["pt"], ("", 0))
        ctl = m["control"]
        if ctl and not ctl.lower().startswith("rtsp://"):
            m["control"] = base.rstrip("/") + "/" + ctl.lstrip("/")
        elif not ctl:
            m["control"] = base
    return out


_USEG = (0x3F, 0x7F, 0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF, 0x1FFF)


def _lin2ulaw(x: int) -> int:
    """G.711 mu-law (ITU-T, CPython audioop bilan bir xil)."""
    x >>= 2
    if x < 0:
        x, mask = -x, 0x7F
    else:
        mask = 0xFF
    x = min(x, 8159) + 33
    seg = next((i for i, e in enumerate(_USEG) if x <= e), 8)
    if seg >= 8:
        return 0x7F ^ mask
    return ((seg << 4) | ((x >> (seg + 1)) & 0x0F)) ^ mask


_ASEG = (0x1F, 0x3F, 0x7F, 0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF)


def _lin2alaw(x: int) -> int:
    x >>= 3
    if x >= 0:
        mask = 0xD5
    else:
        mask, x = 0x55, -x - 1
    seg = next((i for i, e in enumerate(_ASEG) if x <= e), 8)
    if seg >= 8:
        return 0x7F ^ mask
    a = seg << 4
    a |= (x >> 1) & 0x0F if seg < 2 else (x >> seg) & 0x0F
    return a ^ mask


def _onvif_svc(ip: str, c: dict) -> tuple[dict, int]:
    """ONVIF xizmat manzillari (GetServices): {'recording': url, 'replay': url, 'search': url, 'media': url}."""
    user, pw = c.get("login") or "admin", c.get("parol") or ""
    last = None
    for port in dict.fromkeys([int(c.get("http_port") or 80), 80, 8000, 8080, 8899, 2000, 5000]):
        if not _port_open(ip, port, 0.8):
            continue
        try:
            root = _onvif(f"http://{ip}:{port}/onvif/device_service",
                          '<GetServices xmlns="http://www.onvif.org/ver10/device/wsdl"><IncludeCapability>false</IncludeCapability></GetServices>',
                          user, pw)
        except Exception as e:  # noqa
            last = e
            continue
        out = {}
        for svc in root.iter():
            if not svc.tag.endswith("}Service"):
                continue
            ns = xa = ""
            for el in svc:
                if el.tag.endswith("}Namespace"):
                    ns = (el.text or "").strip()
                elif el.tag.endswith("}XAddr"):
                    xa = (el.text or "").strip()
            for k in ("recording", "replay", "search", "media"):
                if f"/{k}/wsdl" in ns and xa:
                    out.setdefault(k, xa)
        return out, port
    if last:
        raise last
    return {}, 0


def recordings(c: dict | None = None) -> dict:
    """Qaysi qurilmada (registrator HDD yoki kamera xotira kartasi) yozuv bor: ONVIF Recording/Search xizmatlari."""
    c = c or cfg()
    user, pw = c.get("login") or "admin", c.get("parol") or ""
    ips = list(dict.fromkeys([c.get("ip")] + list((c.get("kamera_ip") or {}).values()) +
                             [d["ip"] for d in (_S.get("tarmoq") or []) if isinstance(d, dict) and d.get("ip")]))
    found, xato = [], {}

    def one(ip):
        try:
            sv, port = _onvif_svc(ip, c)
        except Exception as e:  # noqa
            xato[ip] = f"ONVIF javob bermadi ({type(e).__name__})"
            return
        if not sv.get("replay") or not sv.get("recording"):
            xato[ip] = "yozuv xizmati yo'q (Profile G emas)" if sv else "ONVIF yo'q"
            return
        try:
            root = _onvif(sv["recording"], '<GetRecordings xmlns="http://www.onvif.org/ver10/recording/wsdl"/>', user, pw)
        except Exception as e:  # noqa
            xato[ip] = f"yozuvlar ro'yxati olinmadi ({type(e).__name__})"
            return
        recs = []
        for it in root.iter():
            if not it.tag.endswith("}RecordingItem"):
                continue
            rec = {"token": "", "nomi": "", "manba": ""}
            for el in it.iter():
                t = el.tag.split("}")[-1]
                if t == "RecordingToken" and not rec["token"]:
                    rec["token"] = (el.text or "").strip()
                elif t == "Name" and not rec["nomi"]:
                    rec["nomi"] = (el.text or "").strip()
                elif t in ("Address", "SourceId") and not rec["manba"]:
                    rec["manba"] = (el.text or "").strip()
            if rec["token"]:
                recs.append(rec)
        summ = {}
        if sv.get("search"):
            try:
                s = _onvif(sv["search"], '<GetRecordingSummary xmlns="http://www.onvif.org/ver10/search/wsdl"/>', user, pw)
                for el in s.iter():
                    t = el.tag.split("}")[-1]
                    if t in ("DataFrom", "DataUntil", "NumberRecordings"):
                        summ[t] = (el.text or "").strip()
            except Exception:  # noqa
                pass
        if recs:
            found.append({"ip": ip, "port": port, "replay": sv["replay"], "yozuvlar": recs,
                          "dan": summ.get("DataFrom", ""), "gacha": summ.get("DataUntil", "")})
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, [i for i in ips if i]))
    _S["yozuv_qurilma"] = found
    return {"qurilmalar": [{**{k: v for k, v in f.items() if k != "replay"}, "soni": len(f["yozuvlar"])} for f in found],
            "xatolar": xato}


def _rec_for(ch: int, c: dict) -> tuple[dict, dict] | None:
    """Kanal uchun yozuv: avval kameraning o'zi (xotira kartasi), keyin registratorda manbasi shu IP bo'lgan yozuv,
    bo'lmasa registratordagi tartib raqami bo'yicha."""
    devs = _S.get("yozuv_qurilma")
    if devs is None:
        recordings(c)
        devs = _S.get("yozuv_qurilma") or []
    ip = (c.get("kamera_ip") or {}).get(str(ch)) or c.get("ip")
    for d in devs:
        if d["ip"] == ip:
            return d, d["yozuvlar"][0]
    for d in devs:
        for r in d["yozuvlar"]:
            if ip and ip in (r.get("manba") or "") + (r.get("nomi") or ""):
                return d, r
    for d in devs:
        if len(d["yozuvlar"]) >= ch:
            return d, d["yozuvlar"][ch - 1]
    return None


def _nal_from_rtp(pkt: bytes, codec: str, fu: dict) -> list[bytes]:
    """RTP to'plamidan H.264/H.265 NAL bloklari (Annex-B uchun)."""
    if len(pkt) < 12:
        return []
    cc = pkt[0] & 0x0F
    off = 12 + cc * 4
    if pkt[0] & 0x10 and len(pkt) >= off + 4:          # kengaytma sarlavhasi
        off += 4 + int.from_bytes(pkt[off + 2:off + 4], "big") * 4
    p = pkt[off:]
    if pkt[0] & 0x20 and p:                            # to'ldiruvchi baytlar
        p = p[:-p[-1]]
    if not p:
        return []
    out = []
    if codec == "H265":
        t = (p[0] >> 1) & 0x3F
        if t == 48:                                    # AP
            i = 2
            while i + 2 <= len(p):
                n = int.from_bytes(p[i:i + 2], "big")
                out.append(p[i + 2:i + 2 + n])
                i += 2 + n
        elif t == 49 and len(p) > 3:                   # FU
            fh = p[2]
            if fh & 0x80:
                fu["b"] = bytearray(bytes([(p[0] & 0x81) | ((fh & 0x3F) << 1), p[1]])) + p[3:]
            elif "b" in fu:
                fu["b"] += p[3:]
            if fh & 0x40 and "b" in fu:
                out.append(bytes(fu.pop("b")))
        else:
            out.append(p)
    else:
        t = p[0] & 0x1F
        if t == 24:                                    # STAP-A
            i = 1
            while i + 2 <= len(p):
                n = int.from_bytes(p[i:i + 2], "big")
                out.append(p[i + 2:i + 2 + n])
                i += 2 + n
        elif t == 28 and len(p) > 2:                   # FU-A
            fh = p[1]
            if fh & 0x80:
                fu["b"] = bytearray(bytes([(p[0] & 0xE0) | (fh & 0x1F)])) + p[2:]
            elif "b" in fu:
                fu["b"] += p[2:]
            if fh & 0x40 and "b" in fu:
                out.append(bytes(fu.pop("b")))
        elif 1 <= t <= 23:
            out.append(p)
    return out


def _sprops(fmtp: str, codec: str) -> list[bytes]:
    out = []
    keys = ("sprop-vps", "sprop-sps", "sprop-pps") if codec == "H265" else ("sprop-parameter-sets",)
    for k in keys:
        m = re.search(k + r"=([^;\s]+)", fmtp or "")
        if m:
            for part in m.group(1).split(","):
                try:
                    out.append(base64.b64decode(part + "=" * (-len(part) % 4)))
                except Exception:  # noqa
                    pass
    return out


def replay(ch: int, dan: str, gacha: str, fps: int = 4, w: int = 854, max_sec: int = 300) -> dict:
    """Registrator HDD / kamera xotira kartasidagi yozuvdan [dan, gacha] oralig'i: kadrlar (MP4 uchun) + bir nechta rasm."""
    import tempfile
    ch = int(ch)
    c = cfg()
    t1, t2 = _parse_dt(dan), _parse_dt(gacha)
    if t2 <= t1:
        raise ValueError("Tugash vaqti boshlanishdan keyin bo'lishi kerak")
    dur = min((t2 - t1).total_seconds(), max_sec)
    t2 = t1 + timedelta(seconds=dur)
    found = _rec_for(ch, c)
    if not found:
        raise RuntimeError("Yozuv saqlanadigan qurilma topilmadi: kameralar va registrator ONVIF yozuv xizmatini (Profile G) bermadi. "
                           "Yozuv faqat Seetong ilovasi → Playback orqali ko'rinadi.")
    dev, rec = found
    user, pw = c.get("login") or "admin", c.get("parol") or ""
    body = ('<GetReplayUri xmlns="http://www.onvif.org/ver10/replay/wsdl"><StreamSetup><Stream xmlns="http://www.onvif.org/ver10/schema">'
            'RTP-Unicast</Stream><Transport xmlns="http://www.onvif.org/ver10/schema"><Protocol>RTSP</Protocol></Transport></StreamSetup>'
            f'<RecordingToken>{rec["token"]}</RecordingToken></GetReplayUri>')
    uri = ""
    for el in _onvif(dev["replay"], body, user, pw).iter():
        if el.tag.endswith("}Uri") and el.text:
            uri = el.text.strip()
            break
    if not uri:
        raise RuntimeError(f"{dev['ip']} yozuv manzilini (ReplayUri) bermadi")
    utc = int(c.get("utc", 5) or 5)
    a, b = t1 - timedelta(hours=utc), t2 - timedelta(hours=utc)
    r = _Rtsp(uri, user, pw, timeout=15)
    req = {"Require": "onvif-replay"}
    try:
        code, h, sdp = r.req("DESCRIBE", headers={**req, "Accept": "application/sdp"})
        if code != 200:
            raise RuntimeError(f"Yozuv ochilmadi (DESCRIBE {code})")
        media = _sdp(sdp, h.get("content-base") or r.url)
        vid = next((m for m in media if m["kind"] == "video"), None)
        if not vid or vid["codec"] not in ("H264", "H265"):
            raise RuntimeError("Yozuvda H.264/H.265 video topilmadi")
        code, h, _ = r.req("SETUP", vid["control"], {**req, "Transport": "RTP/AVP/TCP;unicast;interleaved=0-1"})
        if code != 200:
            raise RuntimeError(f"Yozuv ochilmadi (SETUP {code})")
        code, h, _ = r.req("PLAY", None, {**req, "Rate-Control": "no",
                                          "Range": f"clock={a:%Y%m%dT%H%M%S}Z-{b:%Y%m%dT%H%M%S}Z"})
        if code != 200:
            raise RuntimeError(f"Bu vaqt uchun yozuv yo'q yoki o'qib bo'lmadi (PLAY {code})")
        fd, path = tempfile.mkstemp(suffix=".h265" if vid["codec"] == "H265" else ".h264")
        os.close(fd)
        fu, ts0, ts_last, n = {}, None, None, 0
        clock = vid["rate"] or 90000
        end_wall = time.time() + max(60, dur * 1.5 + 30)
        with open(path, "wb") as f:
            for ps in _sprops(vid["fmtp"], vid["codec"]):
                f.write(b"\x00\x00\x00\x01" + ps)
            r.sk.settimeout(20)
            while time.time() < end_wall:
                try:
                    chn, pkt = r.packet()
                except (socket.timeout, ConnectionError):
                    break
                if chn != 0 or len(pkt) < 12:
                    continue
                ts = int.from_bytes(pkt[4:8], "big")
                ts0 = ts if ts0 is None else ts0
                ts_last = ts
                for nal in _nal_from_rtp(pkt, vid["codec"], fu):
                    f.write(b"\x00\x00\x00\x01" + nal)
                    n += 1
                if ((ts_last - ts0) & 0xFFFFFFFF) / clock >= dur:
                    break
        try:
            r.req("TEARDOWN")
        except Exception:  # noqa
            pass
    finally:
        r.close()
    got = ((ts_last - ts0) & 0xFFFFFFFF) / clock if ts0 is not None else 0
    try:
        cv2 = _cv2()
        cap = cv2.VideoCapture(path, cv2.CAP_FFMPEG)
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
            if len(frames) > 30 * 320:
                break
        cap.release()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    if not frames:
        raise RuntimeError(f"Yozuvdan kadr o'qilmadi ({n} ta NAL keldi)")
    secs = max(1.0, got or dur)
    k = max(2, min(int(secs * fps), 720))
    idx = [round(i * (len(frames) - 1) / (k - 1)) for i in range(k)] if len(frames) > k else list(range(len(frames)))
    vids = [base64.b64encode(_jpeg(frames[i], w, 60)).decode() for i in idx]
    stills = [base64.b64encode(_jpeg(frames[round(i * (len(frames) - 1) / 5)], 1280, 75)).decode() for i in range(6)] if len(frames) > 6 else vids[:1]
    return {"kanal": ch, "manba": "yozuv", "qurilma": dev["ip"], "yozuv": rec.get("nomi") or rec["token"], "dan": f"{t1:%Y-%m-%d %H:%M:%S}",
            "gacha": f"{t1 + timedelta(seconds=secs):%Y-%m-%d %H:%M:%S}", "sekund": round(secs, 1), "video": vids, "rasmlar": stills}


# ---- XMeye / iCSee / Sofia kameralar: ovoz ONVIF orqali emas, DVRIP (TCP 34567) OPTalk orqali.
# Protokol manbasi: github.com/LucaCraft89/xm-cam-talk (MIT) — login 1000, OPTalk Claim 1434, Start 1430, audio 1430, Stop 1434.
_XM_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _sofia_hash(pw: str) -> str:
    m = hashlib.md5(pw.encode()).digest()
    return "".join(_XM_CHARS[(m[i] + m[i + 1]) % 62] for i in range(0, 16, 2))


class _Dvrip:
    def __init__(self, ip: str, port: int = 34567, timeout: float = 6):
        import json as _json
        self.j = _json
        self.sk = socket.create_connection((ip, port), timeout)
        self.session, self.seq = 0, 0

    def pkt(self, msgid: int, body: bytes):
        import struct
        self.sk.sendall(struct.pack("<BB2xII2xHI", 0xFF, 0, self.session, self.seq, msgid, len(body)) + body)
        self.seq += 1

    def js(self, msgid: int, obj: dict):
        self.pkt(msgid, self.j.dumps(obj, separators=(",", ":")).encode() + b"\x0a\x00")

    def _recvn(self, n: int) -> bytes:
        b = b""
        while len(b) < n:
            d = self.sk.recv(n - len(b))
            if not d:
                raise ConnectionError("DVRIP ulanish uzildi")
            b += d
        return b

    def reply(self) -> dict:
        import struct
        h = self._recvn(20)
        d = self._recvn(struct.unpack("<I", h[16:20])[0])
        try:
            return self.j.loads(d.rstrip(b"\x00\x0a").decode("utf-8", "replace"))
        except ValueError:
            return {}

    def drain(self):
        self.sk.setblocking(False)
        try:
            while self.sk.recv(65536):
                pass
        except (BlockingIOError, OSError):
            pass
        finally:
            self.sk.setblocking(True)

    def login(self, user: str, pw: str) -> bool:
        self.js(1000, {"EncryptType": "MD5", "LoginType": "DVRIP-Web", "UserName": user, "PassWord": _sofia_hash(pw)})
        r = self.reply()
        if r.get("SessionID") and int(r.get("Ret", 100)) in (100, 515):
            self.session = int(str(r["SessionID"]), 16)
        return bool(self.session)

    def close(self):
        try:
            self.sk.close()
        except Exception:  # noqa
            pass


def _xm_info(ip: str, user: str, pws: list) -> dict | None:
    """XMeye SystemInfo (msg 1020): TalkOutChannel > 0 — kamerada dinamik bor."""
    for pw in dict.fromkeys(pws):
        d = None
        try:
            d = _Dvrip(ip, timeout=4)
            if not d.login(user, pw):
                continue
            d.js(1020, {"Name": "SystemInfo", "SessionID": "0x%08X" % d.session})
            r = d.reply()
            return r.get("SystemInfo") or r
        except Exception:  # noqa
            continue
        finally:
            if d:
                d.close()
    return None


def _xm_talk(ip: str, alaw: bytes, user: str, pws: list) -> dict:
    """XMeye kamera dinamigiga A-law ovoz (8 kHz, 40 ms bo'laklar)."""
    last = "login rad etildi"
    for pw in dict.fromkeys(pws):
        d = _Dvrip(ip)
        try:
            if not d.login(user, pw):
                continue
            fmt = {"BitRate": 128, "EncodeType": "G711_ALAW", "SampleBit": 8, "SampleRate": 8}
            sid = "0x%08X" % d.session
            d.js(1434, {"Name": "OPTalk", "SessionID": sid, "OPTalk": {"Action": "Claim", "AudioFormat": fmt}})
            r = d.reply()
            if r and int(r.get("Ret", 100)) not in (100, 515):
                last = f"kamera ovozga ruxsat bermadi (Ret {r.get('Ret')})"
                continue
            d.js(1430, {"Name": "OPTalk", "SessionID": sid, "OPTalk": {"Action": "Start", "AudioFormat": fmt}})
            time.sleep(0.2)
            d.drain()
            t0 = time.time()
            for n, i in enumerate(range(0, len(alaw), 320)):
                ch = alaw[i:i + 320]
                d.pkt(1430, b"\x00\x00\x01\xfa" + bytes([0x0E, 0x02]) + len(ch).to_bytes(2, "little") + ch)
                if n % 5 == 0:
                    d.drain()
                dt = t0 + (n + 1) * 0.04 - time.time()
                if dt > 0:
                    time.sleep(dt)
            time.sleep(0.3)
            d.js(1434, {"Name": "OPTalk", "SessionID": sid, "OPTalk": {"Action": "Stop", "AudioFormat": fmt}})
            return {"usul": "XMeye", "format": "PCMA"}
        except Exception as e:  # noqa
            last = f"{type(e).__name__}: {e}"
        finally:
            d.close()
    raise RuntimeError("XMeye orqali ovoz yuborilmadi: " + last)


def talk(ch: int, pcm_b64: str) -> dict:
    """ONVIF backchannel bo'lmasa — XMeye (DVRIP 34567) usuli."""
    try:
        return _talk_onvif(ch, pcm_b64)
    except Exception as e:  # noqa
        onvif_err = str(e)
    import struct
    c = cfg()
    ip = (c.get("kamera_ip") or {}).get(str(int(ch))) or urlsplit(_uri(int(ch), c)).hostname
    if not ip or not _port_open(ip, 34567, 1.5):
        raise RuntimeError(f"{int(ch)}-kamera ({ip}) ovoz qabul qilmaydi: ONVIF ovoz kanali yo'q va XMeye porti (34567) yopiq. "
                           "Bu kamera (Seetong/Topsee) ovozni faqat o'z bulut ilovasi orqali oladi. Dinamikli kameralar ro'yxati: "
                           "«qaysi kameralarda dinamik bor?»")
    pcm = base64.b64decode(pcm_b64)
    samples = struct.unpack("<%dh" % (len(pcm) // 2), pcm[: len(pcm) // 2 * 2])
    alaw = bytes(_lin2alaw(x) for x in samples)
    try:
        r = _xm_talk(ip, alaw, c.get("login") or "admin", [c.get("parol") or "", "", "123456", "admin", "12345"])
    except Exception as e:  # noqa
        raise RuntimeError(f"ONVIF: {onvif_err}; {e}")
    return {"kanal": int(ch), "sekund": round(len(samples) / 8000, 1), **r}


def _talk_onvif(ch: int, pcm_b64: str) -> dict:
    """Kamera dinamigidan ovoz: 8 kHz mono s16le PCM -> G.711 -> ONVIF backchannel (RTP over RTSP/TCP)."""
    import struct
    ch = int(ch)
    c = cfg()
    pcm = base64.b64decode(pcm_b64)
    if len(pcm) < 1600:
        raise ValueError("Ovoz juda qisqa")
    samples = struct.unpack("<%dh" % (len(pcm) // 2), pcm[: len(pcm) // 2 * 2])
    u = _uri(ch, c)
    r = _Rtsp(u, c.get("login") or "admin", c.get("parol") or "", timeout=10)
    req = {"Require": "www.onvif.org/ver20/backchannel"}
    try:
        code, h, sdp = r.req("DESCRIBE", headers={**req, "Accept": "application/sdp"})
        if code != 200:
            raise RuntimeError(f"Kamera ovoz kanalini bermadi (DESCRIBE {code})")
        media = _sdp(sdp, h.get("content-base") or r.url)
        bc = [m for m in media if m["kind"] == "audio" and m["dir"] == "sendonly"]
        if not bc:
            raise RuntimeError("Bu kamerada dinamik (ikki tomonlama ovoz, ONVIF backchannel) yo'q yoki sozlamada o'chirilgan")
        m = next((x for x in bc if x["codec"] in ("PCMU", "PCMA")), None)
        if not m:
            raise RuntimeError(f"Kamera ovoz formati qo'llanmaydi ({', '.join(x['codec'] or str(x['pt']) for x in bc)}); kerak: G.711")
        code, h, _ = r.req("SETUP", m["control"], {**req, "Transport": "RTP/AVP/TCP;unicast;interleaved=0-1"})
        if code != 200:
            raise RuntimeError(f"Ovoz kanali ochilmadi (SETUP {code})")
        code, h, _ = r.req("PLAY", None, req)
        if code != 200:
            raise RuntimeError(f"Ovoz kanali ochilmadi (PLAY {code})")
        enc = _lin2ulaw if m["codec"] == "PCMU" else _lin2alaw
        data = bytes(enc(x) for x in samples)
        seq, ts, ssrc = 1, 0, int.from_bytes(os.urandom(4), "big")
        t0 = time.time()
        for i in range(0, len(data), 160):             # 20 ms bo'laklar
            chunk = data[i:i + 160]
            rtp = bytes([0x80, m["pt"] & 0x7F]) + seq.to_bytes(2, "big") + ts.to_bytes(4, "big") + ssrc.to_bytes(4, "big") + chunk
            r.sk.sendall(b"$\x00" + len(rtp).to_bytes(2, "big") + rtp)
            seq, ts = (seq + 1) & 0xFFFF, (ts + len(chunk)) & 0xFFFFFFFF
            lag = t0 + (i + 160) / 8000 - time.time()
            if lag > 0:
                time.sleep(lag)
        time.sleep(0.3)
        try:
            r.req("TEARDOWN")
        except Exception:  # noqa
            pass
    finally:
        r.close()
    return {"kanal": ch, "sekund": round(len(samples) / 8000, 1), "format": m["codec"]}


def talk_probe(ch: int) -> dict:
    """Kamerada dinamik bormi (ovoz yuborish mumkinmi)."""
    c = cfg()
    code, h, sdp = 0, {}, ""
    try:
        r = _Rtsp(_uri(int(ch), c), c.get("login") or "admin", c.get("parol") or "", timeout=8)
        try:
            code, h, sdp = r.req("DESCRIBE", headers={"Require": "www.onvif.org/ver20/backchannel", "Accept": "application/sdp"})
        finally:
            r.close()
    except Exception:  # noqa — RTSP javob bermasa ham XMeye portini tekshiramiz
        pass
    bc = [m for m in _sdp(sdp, h.get("content-base") or "") if m["kind"] == "audio" and m["dir"] == "sendonly"] if code == 200 else []
    ip = (c.get("kamera_ip") or {}).get(str(int(ch))) or urlsplit(_uri(int(ch), c)).hostname
    xm, talk_out = bool(ip) and _port_open(ip, 34567, 1.5), None
    if xm:
        info = _xm_info(ip, c.get("login") or "admin", [c.get("parol") or "", "", "123456", "admin", "12345"]) or {}
        if "TalkOutChannel" in info:
            talk_out = int(info.get("TalkOutChannel") or 0)
    dinamik = bool(bc) or (xm and talk_out is not None and talk_out > 0)
    return {"kanal": int(ch), "dinamik": dinamik, "onvif": [m["codec"] for m in bc], "xmeye": xm,
            **({"xmeye_dinamik": talk_out} if talk_out is not None else {"xmeye_dinamik": "noma'lum"} if xm else {})}


def audio_diag(ch: int) -> dict:
    """Kamera ovozni qaysi yo'l bilan qabul qilishi mumkinligini aniqlash uchun tahlil."""
    c = cfg()
    ch = int(ch)
    ip = (c.get("kamera_ip") or {}).get(str(ch)) or urlsplit(_uri(ch, c)).hostname
    user, pw = c.get("login") or "admin", c.get("parol") or ""
    out = {"kanal": ch, "ip": ip}
    ports = []

    def pr(p):
        if _port_open(ip, p, 0.4):
            ports.append(p)
    with ThreadPoolExecutor(200) as ex:
        list(ex.map(pr, list(range(1, 10001)) + [10080, 15000, 18000, 20000, 30000, 34567, 34568, 37777, 49152, 50000, 554, 8554]))
    out["ochiq_portlar"] = sorted(set(ports))
    try:
        sv, port = _onvif_svc(ip, c)
        out["onvif_xizmatlar"] = sorted(sv)
        med = sv.get("media")
        if med:
            for op in ("GetAudioOutputs", "GetAudioOutputConfigurations", "GetAudioDecoderConfigurations"):
                try:
                    r = _onvif(med, f'<{op} xmlns="http://www.onvif.org/ver10/media/wsdl"/>', user, pw)
                    out[op] = len([e for e in r.iter() if e.tag.endswith("}AudioOutputs") or e.tag.endswith("}Configurations")])
                except Exception as e:  # noqa
                    out[op] = f"xato: {type(e).__name__}"
    except Exception as e:  # noqa
        out["onvif"] = f"xato: {type(e).__name__}"
    descr = []
    for u in dict.fromkeys([_uri(ch, c)] + [_with_auth(x, {**c, "ip": ip}) for x in (_onvif_uris({**c, "ip": ip}) or {}).values()]):
        for hdr in ({"Require": "www.onvif.org/ver20/backchannel"}, {}):
            try:
                r = _Rtsp(u, user, pw, timeout=6)
                try:
                    code, h, sdp = r.req("DESCRIBE", headers={**hdr, "Accept": "application/sdp"})
                finally:
                    r.close()
                audio = [ln for ln in sdp.splitlines() if ln.startswith(("m=audio", "a=sendonly", "a=recvonly", "a=sendrecv", "a=rtpmap"))]
                descr.append({"yol": _mask(u)[:80], "require": bool(hdr), "kod": code, "audio": audio[:8]})
            except Exception as e:  # noqa
                descr.append({"yol": _mask(u)[:80], "require": bool(hdr), "xato": type(e).__name__})
    out["rtsp"] = descr
    return out


def speakers() -> dict:
    """Har kamerada dinamik (ovoz yuborish) bormi: ONVIF backchannel yoki XMeye (34567)."""
    c = cfg()
    chs = sorted((int(k) for k in (c.get("uris") or {})), key=int)

    def one(ch):
        try:
            r = talk_probe(ch)
            return {"kanal": ch, "ip": (c.get("kamera_ip") or {}).get(str(ch)) or "", "dinamik": r["dinamik"],
                    "usul": "ONVIF" if r.get("onvif") else ("XMeye" if r.get("xmeye") else "")}
        except Exception as e:  # noqa
            return {"kanal": ch, "dinamik": False, "xato": str(e)[:80]}
    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(one, chs))
    return {"kameralar": out, "dinamikli": [x["kanal"] for x in out if x.get("dinamik")]}


def handle(action: str, p: dict):
    if action == "cctv_ovoz_tahlil":
        return audio_diag(p.get("kanal") or 1)
    if action == "cctv_dinamiklar":
        return speakers()
    if action == "cctv_yozuvlar":
        return recordings()
    if action == "cctv_replay":
        return replay(p.get("kanal") or 1, p["dan"], p["gacha"], int(p.get("fps") or 4))
    if action == "cctv_gapir":
        return talk(p.get("kanal") or 1, p["pcm"])
    if action == "cctv_dinamik":
        return talk_probe(p.get("kanal") or 1)
    if action == "tarmoq_sorov":
        return ask_devices(p.get("ips"), float(p.get("kut") or 4))
    if action == "tarmoq_qurilmalar":
        return nearby()
    if action == "cctv_status":
        return status()
    if action == "cctv_snapinfo":
        return snapinfo()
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
        return live_off(faqat_asosiy=True)
    if action == "cctv_frames":
        return frames(p.get("kanal") or 1, p["dan"], p["gacha"], p.get("soni") or 12, p.get("video_kadr") or 0)
    raise ValueError(f"Noma'lum amal: {action}")
