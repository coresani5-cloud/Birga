"""Elchi — savdo agentlari ilovasi (SFA) bilan ulanish.

Boshliq Elchi boshliq panelida «🤖 MUDIR ga ulash» → kalit oladi (`elchi_` + 43 belgi) va MUDIR → Sozlamalar → «API kalitlar»
ga qo'yadi. Elchi Agent API faqat o'qiydi: `GET /api/agent/info`, `GET /api/agent/data?days=N` (agentlar, joylashuv,
do'konlar, tashriflar, zakazlar). MUDIR shu ma'lumotni tahlil qiladi: agentlar samaradorligi, zakazlar, mahsulotlar,
raqobatchilar, shikoyatlar, qarzdorlar, e'tibordan chetda qolgan do'konlar.
"""
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import httpx

DEFAULT_URL = "https://elchi.coresani5.workers.dev"
UA = "MUDIR-agent/1.0"
TZ = timezone(timedelta(hours=5))               # Toshkent
_CACHE: dict = {}


def _err(msg: str) -> dict:
    return {"ok": False, "error": msg}


def _creds() -> tuple[str, str]:
    from .. import connections
    c = connections.creds("elchi")
    return c if c else ("", "")


def enabled() -> bool:
    return all(_creds())


async def call(action: str, params: dict | None = None, url: str | None = None, key: str | None = None) -> dict:
    if url is None or key is None:
        url, key = _creds()
    if not url or not key:
        return _err("Elchi ulanmagan: Elchi boshliq panelida «🤖 MUDIR ga ulash» → API kalit oling va MUDIR → Sozlamalar → "
                    "«API kalitlar» ga qo'ying.")
    try:
        async with httpx.AsyncClient(timeout=30, headers={"Authorization": f"Bearer {key}", "User-Agent": UA}) as c:
            r = await c.get(url.rstrip("/") + "/api/agent/" + action, params=params or {})
    except httpx.TimeoutException:
        return _err("Elchi serveri 30 soniyada javob bermadi. Birozdan keyin qayta urining.")
    except httpx.HTTPError as e:
        return _err(f"Elchi serveriga ulanib bo'lmadi ({type(e).__name__}).")
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code == 401:
        return _err("Elchi kaliti noto'g'ri yoki bekor qilingan — Elchi boshliq panelidan yangi kalit oling.")
    if r.status_code == 429:
        return _err("Elchi ko'p noto'g'ri urinish sababli 15 daqiqaga blokladi.")
    if r.status_code >= 400 or not isinstance(j, dict):
        return _err("Elchi: " + str((j or {}).get("error") if isinstance(j, dict) else f"xato {r.status_code}"))
    return j


async def data(days: int = 30) -> dict:
    days = max(1, min(int(days or 30), 365))
    k = (days, _creds()[1][-6:])
    c = _CACHE.get(k)
    if c and time.time() - c[0] < 180:                  # 3 daqiqa kesh — ketma-ket savollarda tez
        return c[1]
    d = await call("data", {"days": days})
    if d.get("ok"):
        _CACHE.clear()
        _CACHE[k] = (time.time(), d)
    return d


def _day(ms) -> str:
    return datetime.fromtimestamp((ms or 0) / 1000, TZ).strftime("%Y-%m-%d")


def _hm(ms) -> str:
    return datetime.fromtimestamp((ms or 0) / 1000, TZ).strftime("%Y-%m-%d %H:%M") if ms else ""


def _sum(o: dict) -> float:
    return sum(float(i.get("qty") or 0) * float(i.get("price") or 0) for i in o.get("items") or [])


def _match(name: str, q: str) -> bool:
    return bool(q) and q.lower() in (name or "").lower()


async def analyze(days: int = 7, agent: str = "", qism: str = "umumiy") -> dict:
    """Elchi tahlili. qism: umumiy | agentlar | zakazlar | mahsulotlar | mijozlar | raqobat | shikoyatlar | joylashuv."""
    d = await data(max(int(days or 7), 1))
    if not d.get("ok"):
        return d
    now = time.time() * 1000
    users = {u["id"]: u for u in d.get("agentlar") or []}
    vis = d.get("tashriflar") or []
    ords = d.get("zakazlar") or []
    cl = d.get("mijozlar") or []
    brands = {b["id"]: b.get("name") for b in d.get("brendlar") or []}
    if agent:
        vis = [v for v in vis if _match(v.get("agentName") or users.get(v.get("agent_id"), {}).get("name", ""), agent)]
        ords = [o for o in ords if _match(o.get("agentName") or users.get(o.get("agent_id"), {}).get("name", ""), agent)]
    out = {"ok": True, "davr": f"oxirgi {d.get('kunlar')} kun", "dan": _day(d.get("dan")), "gacha": _day(now),
           **({"agent_filtri": agent} if agent else {})}

    jami_summa = sum(_sum(o) for o in ords)
    ord_v = sum(1 for v in vis if v.get("orderId"))
    out["jami"] = {"tashriflar": len(vis), "zakazlar": len(ords), "zakaz_summasi": round(jami_summa),
                   "tashrifdan_zakaz_foiz": round(ord_v / len(vis) * 100) if vis else 0,
                   "ortacha_tashrif_daq": round(sum(v.get("durationSec") or 0 for v in vis) / len(vis) / 60, 1) if vis else 0,
                   "yigilgan_tolov": round(sum(float(v.get("payment") or 0) for v in vis)),
                   "ortacha_baho": round(sum(v.get("rating") or 0 for v in vis if v.get("rating")) /
                                         max(1, sum(1 for v in vis if v.get("rating"))), 1),
                   "zakaz_holati": dict(Counter({"new": "yangi", "handed": "korxonaga topshirilgan", "accepted": "qabul qilingan"}
                                                .get(o.get("status"), o.get("status") or "?") for o in ords)),
                   "narxsiz_pozitsiyalar": sum(1 for o in ords for i in o.get("items") or [] if not i.get("price"))}

    if qism in ("umumiy", "agentlar", "joylashuv"):
        per = defaultdict(lambda: {"tashrif": 0, "zakaz": 0, "summa": 0.0, "daqiqa": 0.0, "tolov": 0.0, "joyida_emas": 0,
                                   "dokonlar": set(), "kunlar": set()})
        for v in vis:
            a = per[v.get("agentName") or users.get(v.get("agent_id"), {}).get("name", "?")]
            a["tashrif"] += 1
            a["daqiqa"] += (v.get("durationSec") or 0) / 60
            a["tolov"] += float(v.get("payment") or 0)
            a["dokonlar"].add(v.get("clientId"))
            a["kunlar"].add(_day(v.get("start")))
            if v.get("real") is False:
                a["joyida_emas"] += 1
        for o in ords:
            a = per[o.get("agentName") or users.get(o.get("agent_id"), {}).get("name", "?")]
            a["zakaz"] += 1
            a["summa"] += _sum(o)
        rows = []
        for name, a in per.items():
            rows.append({"agent": name, "tashrif": a["tashrif"], "zakaz": a["zakaz"], "summa": round(a["summa"]),
                         "konversiya_foiz": round(a["zakaz"] / a["tashrif"] * 100) if a["tashrif"] else 0,
                         "ortacha_daq": round(a["daqiqa"] / a["tashrif"], 1) if a["tashrif"] else 0,
                         "dokonlar": len(a["dokonlar"] - {None}), "ish_kunlari": len(a["kunlar"]),
                         "tolov": round(a["tolov"]), **({"joyida_emas_tashrif": a["joyida_emas"]} if a["joyida_emas"] else {})})
        out["agentlar"] = sorted(rows, key=lambda r: -r["summa"])
        nofaol = [u["name"] for u in users.values() if u.get("role") == "agent" and u.get("active")
                  and u["name"] not in per and (not agent or _match(u["name"], agent))]
        if nofaol:
            out["bu_davrda_ishlamagan_agentlar"] = nofaol
        loc = []
        for u in users.values():
            j = u.get("joylashuv") or {}
            if u.get("role") != "agent" or not u.get("active") or (agent and not _match(u["name"], agent)):
                continue
            age = (now - (j.get("at") or 0)) / 60000 if j.get("at") else None
            cur = next((c.get("name") for c in cl if c.get("id") == j.get("active_client")), j.get("active_client")) if j.get("active_client") else ""
            loc.append({"agent": u["name"], "oxirgi_signal": _hm(j.get("at")) or "yo'q",
                        "holat": "onlayn" if age is not None and age < 15 else ("signal yo'q" if age is None else f"{round(age)} daq oldin"),
                        **({"hozir_dokonda": cur} if cur else {}),
                        **({"xarita": f"https://maps.google.com/?q={j['lat']},{j['lng']}"} if j.get("lat") else {})})
        out["joylashuv"] = loc

    if qism in ("umumiy", "zakazlar", "mahsulotlar"):
        pq, ps, bq = defaultdict(float), defaultdict(float), defaultdict(float)
        for o in ords:
            for i in o.get("items") or []:
                n = i.get("name") or "?"
                pq[(n, i.get("unit") or "dona")] += float(i.get("qty") or 0)
                ps[n] += float(i.get("qty") or 0) * float(i.get("price") or 0)
                bq[brands.get(i.get("brand"), i.get("brand") or "boshqa")] += float(i.get("qty") or 0) * float(i.get("price") or 0) or 0
        out["top_mahsulotlar_miqdor"] = [{"nomi": n, "miqdor": round(q, 2), "birlik": u} for (n, u), q in
                                         sorted(pq.items(), key=lambda x: -x[1])[:10]]
        if any(ps.values()):
            out["top_mahsulotlar_summa"] = [{"nomi": n, "summa": round(s)} for n, s in sorted(ps.items(), key=lambda x: -x[1])[:10] if s]
            out["brendlar_ulushi_summa"] = {b: round(s) for b, s in sorted(bq.items(), key=lambda x: -x[1]) if s}
        stale = [o for o in ords if o.get("status") == "handed" and now - (o.get("handedAt") or o.get("date") or now) > 24 * 3600e3]
        if stale:
            out["qabul_qilinmagan_zakazlar_24s"] = [{"dokon": o.get("clientName"), "agent": o.get("agentName"),
                                                     "topshirilgan": _hm(o.get("handedAt") or o.get("date"))} for o in stale[:15]]
        days_ = defaultdict(lambda: {"tashrif": 0, "zakaz": 0, "summa": 0.0})
        for v in vis:
            days_[_day(v.get("start"))]["tashrif"] += 1
        for o in ords:
            days_[_day(o.get("date"))]["zakaz"] += 1
            days_[_day(o.get("date"))]["summa"] += _sum(o)
        out["kunlik"] = [{"sana": k, **{kk: round(vv) if kk == "summa" else vv for kk, vv in v.items()}} for k, v in sorted(days_.items())][-31:]
        if qism == "zakazlar":
            out["zakazlar"] = [{"sana": _hm(o.get("date")), "dokon": o.get("clientName"), "agent": o.get("agentName"),
                                "holat": o.get("status"), "pozitsiya": len(o.get("items") or []), "summa": round(_sum(o)),
                                **({"izoh": o["note"]} if o.get("note") else {})}
                               for o in sorted(ords, key=lambda o: -(o.get("date") or 0))[:40]]

    if qism in ("umumiy", "raqobat", "shikoyatlar"):
        out["tashrif_natijalari"] = dict(Counter(v.get("result") or "belgilanmagan" for v in vis).most_common())
        comp = Counter(c for v in vis for c in (v.get("competitors") or []))
        if comp:
            out["raqobatchilar_sabablari"] = dict(comp.most_common())
        notes = [{"dokon": v.get("clientName"), "agent": v.get("agentName"), "izoh": v.get("competitorNote")}
                 for v in vis if v.get("competitorNote")]
        if notes:
            out["raqobatchi_izohlari"] = notes[-15:]
        comps = [{"sana": _hm(v.get("start")), "dokon": v.get("clientName"), "agent": v.get("agentName"), "shikoyat": v.get("complaint")}
                 for v in sorted(vis, key=lambda v: v.get("start") or 0) if v.get("complaint")]
        if comps:
            out["shikoyatlar"] = comps[-20:]

    if qism in ("umumiy", "mijozlar"):
        since = d.get("dan") or 0
        debt = sorted([c for c in cl if (c.get("debt") or 0) > 0], key=lambda c: -(c.get("debt") or 0))
        old = [c for c in cl if not c.get("lastVisit") or now - c["lastVisit"] > 14 * 86400e3]
        late = [c for c in cl if c.get("nextVisit") and c["nextVisit"] < now - 86400e3]
        out["mijozlar"] = {"jami_dokonlar": len(cl), "yangi_qoshilgan": sum(1 for c in cl if (c.get("createdAt") or 0) >= since),
                           "jami_qarz": round(sum(c.get("debt") or 0 for c in cl)),
                           "eng_katta_qarzdorlar": [{"dokon": c.get("name"), "qarz": round(c.get("debt") or 0)} for c in debt[:8]],
                           "14_kundan_beri_borilmagan": len(old),
                           "borilmagan_misollar": [{"dokon": c.get("name"), "oxirgi_tashrif": _day(c["lastVisit"]) if c.get("lastVisit") else "hech qachon"}
                                                   for c in sorted(old, key=lambda c: c.get("lastVisit") or 0)[:10]],
                           "rejadagi_tashrifi_otib_ketgan": len(late)}
    return out


async def check() -> dict:
    return await call("info")
