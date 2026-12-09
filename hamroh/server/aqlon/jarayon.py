"""AutoPilot va Workflow Builder.

AutoPilot: egasi maqsad aytadi ("raqobatchilarni o'rganib, 1 haftalik kontent reja tuzib, Telegramga yubor") — HAMROH uni
qadamlarga bo'ladi va orqa fonda o'zi bajaradi (barcha asboblar bilan), har qadamda Telegramga qisqa xabar beradi.

Ish jarayonlari (workflow): nomlangan, qayta ishlatiladigan qadamlar zanjiri. Har qadam oldingi qadam natijasini oladi.
Qo'lda ("ishga tushir") yoki vaqt bo'yicha (avtomat jadvali orqali) ishlaydi.
"""
import asyncio
import json
import logging
import re

from . import db

log = logging.getLogger("hamroh.jarayon")
AP_KEY = "autopilot"
WF_KEY = "ish_jarayonlari"
MAX_STEPS = 8
_tasks: dict[int, asyncio.Task] = {}          # ishlayotgan avtopilotlar (to'xtatish uchun)
STEP_NOTE = ("[{kind} — egam oldindan buyurgan, hozir o'zing bajar. Tasdiq kerak bo'ladigan amal (boshqalarga yuborish, "
             "o'chirish, to'lov) chiqsa — BAJARMA, faqat tayyorlab qo'y va natijada 'tasdiq kerak' deb yoz. Natijani aniq va "
             "qisqa yoz: nima qilindi, nima topildi, fayl/havola bo'lsa ID/URL.]")


def _now() -> str:
    return db.local_now().strftime("%Y-%m-%d %H:%M")


async def _notify(text: str):
    try:
        from . import lenta
        lenta.emit("xabar", text[:600], session="app")        # ilovadagi jarayon lentasida ham ko'rinadi
    except Exception:  # noqa
        pass
    try:
        from .bots import messenger
        await messenger.notify_boss(text[:3900])
    except Exception as e:  # noqa
        log.info("notify: %s", e)


def _steps_from(text: str) -> list[str]:
    m = re.search(r"\[.*\]", text or "", re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except ValueError:
        items = []
    if not items:
        items = [re.sub(r"^[\s\-\d.)•*]+", "", x).strip() for x in (text or "").splitlines()]
    return [str(x).strip() for x in items if len(str(x).strip()) > 3][:MAX_STEPS]


async def _run_chain(steps: list[str], goal: str, session: str, kind: str, on_step=None, ask=None) -> list[dict]:
    """Qadamlarni ketma-ket agentga beradi; har biriga maqsad va oldingi natijalar qo'shiladi."""
    if ask is None:
        from .agent.core import ask
    done = []
    for i, st in enumerate(steps, 1):
        prev = "\n".join(f"{d['n']}. {d['qadam']} → {d['natija'][:600]}" for d in done[-4:])
        prompt = (STEP_NOTE.format(kind=kind) + f"\nUMUMIY MAQSAD: {goal}\n"
                  + (f"OLDINGI QADAMLAR NATIJASI:\n{prev}\n" if prev else "")
                  + f"HOZIRGI QADAM ({i}/{len(steps)}): {st}")
        try:
            r = await ask(prompt, session=session, max_steps=14, purpose=kind.lower())
            text = (r.get("text") or "").strip() or "(javob bo'sh)"
            files = [f["id"] for f in r.get("fayllar") or []]
        except Exception as e:  # noqa
            text, files = f"Xato: {str(e)[:200]}", []
        done.append({"n": i, "qadam": st, "natija": text[:2000], "fayllar": files})
        if on_step:
            await on_step(done[-1], len(steps))
    return done


# ---------------------------------------------------------------- AutoPilot
def _ap_all() -> list[dict]:
    return db.kv_get(AP_KEY) or []


def _ap_put(item: dict):
    items = [i for i in _ap_all() if i["id"] != item["id"]] + [item]
    db.kv_set(AP_KEY, items[-20:])


async def plan(goal: str) -> list[str]:
    from .agent.core import complete
    txt = await complete(
        f"MAQSAD: {goal}\n\nBu maqsadga yetish uchun 2–{MAX_STEPS} ta aniq, bajariladigan qadam yoz. Har qadam HAMROH asboblari "
        "bilan bajariladigan bitta ish bo'lsin (internet qidiruv, chuqur tadqiqot, skill o'qish, rasm/hujjat/sayt yasash, "
        "ishlar ro'yxati, eslatma, Telegramga yuborish ...). Oxirgi qadam — natijani egasiga qisqa hisobot qilib yuborish. "
        "FAQAT JSON ro'yxat: [\"...\", \"...\"]", "autopilot_reja", 700, system="Sen rejalashtiruvchisan.")
    return _steps_from(txt) or [goal]


async def _ap_worker(item: dict, ask=None):
    async def on_step(d, total):
        item["qadamlar"][d["n"] - 1].update(natija=d["natija"], fayllar=d["fayllar"], holat="bajarildi")
        item["joriy"] = d["n"]
        _ap_put(item)
        await _notify(f"🤖 AutoPilot #{item['id']} · {d['n']}/{total}: {d['qadam']}\n\n{d['natija'][:900]}")
    try:
        await _notify(f"🚀 AutoPilot #{item['id']} boshlandi: {item['maqsad']}\n\nReja:\n" +
                      "\n".join(f"{i}. {s['qadam']}" for i, s in enumerate(item["qadamlar"], 1)))
        done = await _run_chain([s["qadam"] for s in item["qadamlar"]], item["maqsad"], f"autopilot:{item['id']}",
                                "AutoPilot", on_step, ask)
        item["holat"], item["tugadi"] = "tugadi", _now()
        item["xulosa"] = done[-1]["natija"][:1500] if done else ""
        _ap_put(item)
        await _notify(f"✅ AutoPilot #{item['id']} tugadi: {item['maqsad']}\n\n{item['xulosa'][:1500]}")
    except asyncio.CancelledError:
        item["holat"] = "toxtatildi"
        _ap_put(item)
        raise
    except Exception as e:  # noqa
        item["holat"], item["xato"] = "xato", str(e)[:300]
        _ap_put(item)
        await _notify(f"⚠️ AutoPilot #{item['id']} to'xtadi: {str(e)[:300]}")
    finally:
        _tasks.pop(item["id"], None)


async def autopilot_start(goal: str, qadamlar=None, ask=None) -> dict:
    goal = (goal or "").strip()
    if len(goal) < 5:
        return {"ok": False, "error": "AutoPilot uchun maqsad kerak"}
    if len(_tasks) >= 2:
        return {"ok": False, "error": "Hozir 2 ta AutoPilot ishlayapti — biri tugashini kuting yoki to'xtating."}
    steps = _steps_from(json.dumps(qadamlar, ensure_ascii=False)) if qadamlar else await plan(goal)
    nid = max([i["id"] for i in _ap_all()], default=0) + 1
    item = {"id": nid, "maqsad": goal, "holat": "ishlayapti", "boshlandi": _now(), "joriy": 0,
            "qadamlar": [{"qadam": s, "holat": "kutilmoqda"} for s in steps]}
    _ap_put(item)
    _tasks[nid] = asyncio.create_task(_ap_worker(item, ask))
    return {"ok": True, "id": nid, "reja": steps,
            "eslatma": "Orqa fonda bajarilmoqda; har qadam natijasi egasining Telegramiga keladi. Egasiga rejani qisqa ayt."}


def autopilot_status(aid: int | None = None) -> dict:
    items = _ap_all()
    if aid:
        it = next((i for i in items if i["id"] == int(aid)), None)
        return {"ok": bool(it), **(it or {"error": "Topilmadi"})}
    return {"ok": True, "avtopilotlar": [{k: i.get(k) for k in ("id", "maqsad", "holat", "joriy", "boshlandi", "tugadi")}
                                         | {"qadamlar_soni": len(i["qadamlar"])} for i in items[-10:]]}


def autopilot_stop(aid: int) -> dict:
    t = _tasks.get(int(aid or 0))
    if not t:
        return {"ok": False, "error": "Bu raqamli ishlayotgan AutoPilot yo'q"}
    t.cancel()
    return {"ok": True, "id": int(aid), "holat": "to'xtatildi"}


# ---------------------------------------------------------------- Ish jarayonlari (workflow)
def _wf_all() -> list[dict]:
    return db.kv_get(WF_KEY) or []


def _wf_save(items: list[dict]):
    db.kv_set(WF_KEY, items)


def wf_get(key) -> dict | None:
    key = str(key or "").strip().lower()
    return next((w for w in _wf_all() if str(w["id"]) == key or w["nom"].lower() == key), None)


def wf_create(nom: str, qadamlar, vaqt: str | None = None, takror: str | None = None, kun: str | None = None) -> dict:
    steps = qadamlar if isinstance(qadamlar, list) else _steps_from(str(qadamlar or ""))
    steps = [str(s).strip() for s in steps if str(s).strip()][:12]
    nom = (nom or "").strip() or (steps[0][:40] if steps else "")
    if len(steps) < 1 or not nom:
        return {"ok": False, "error": "Nom va kamida bitta qadam kerak"}
    items = _wf_all()
    if any(w["nom"].lower() == nom.lower() for w in items):
        return {"ok": False, "error": f"«{nom}» nomli jarayon bor — boshqa nom bering yoki avval o'chiring"}
    wid = max([w["id"] for w in items], default=0) + 1
    w = {"id": wid, "nom": nom, "qadamlar": steps, "yaratildi": _now(), "ishladi": 0}
    if vaqt:
        from . import avtomat
        r = avtomat.add(f"«{nom}» ish jarayoni", vaqt, takror or "har_kun", kun, f"Jarayon: {nom}")
        if not r.get("ok", True) or r.get("error"):
            return {"ok": False, "error": "Vaqt noto'g'ri: " + str(r.get("error"))}
        aid = r.get("id") or (r.get("vazifa") or {}).get("id")
        _link_avtomat(aid, wid)
        w["avtomat_id"] = aid
        w["jadval"] = {"vaqt": vaqt, "takror": takror or "har_kun", "kun": kun}
    items.append(w)
    _wf_save(items)
    return {"ok": True, "jarayon": w}


def _link_avtomat(aid, wid):
    from . import avtomat
    items = avtomat._all()
    for it in items:
        if it["id"] == aid:
            it["jarayon"] = wid
    avtomat._save(items)


def wf_list() -> dict:
    return {"ok": True, "jarayonlar": [{k: w.get(k) for k in ("id", "nom", "qadamlar", "jadval", "ishladi", "oxirgi")}
                                       for w in _wf_all()]}


def wf_delete(key) -> dict:
    w = wf_get(key)
    if not w:
        return {"ok": False, "error": "Jarayon topilmadi", **wf_list()}
    if w.get("avtomat_id"):
        from . import avtomat
        avtomat.update(int(w["avtomat_id"]), ochirish=True)
    _wf_save([x for x in _wf_all() if x["id"] != w["id"]])
    return {"ok": True, "ochirildi": w["nom"]}


async def wf_run(key, kirish: str = "", ask=None, notify: bool = True) -> dict:
    w = wf_get(key)
    if not w:
        return {"ok": False, "error": "Jarayon topilmadi", **wf_list()}
    goal = f"«{w['nom']}» ish jarayoni" + (f" (kirish: {kirish})" if kirish else "")

    async def on_step(d, total):
        if notify and total > 1:
            await _notify(f"⚙️ {w['nom']} · {d['n']}/{total}: {d['qadam']}\n{d['natija'][:500]}")
    done = await _run_chain(w["qadamlar"], goal, f"jarayon:{w['id']}", "Ish jarayoni", on_step, ask)
    items = _wf_all()
    for x in items:
        if x["id"] == w["id"]:
            x["ishladi"] = x.get("ishladi", 0) + 1
            x["oxirgi"] = _now()
            x["natija"] = done[-1]["natija"][:500] if done else ""
    _wf_save(items)
    files = [f for d in done for f in d["fayllar"]]
    return {"ok": True, "jarayon": w["nom"], "natijalar": done, "yakuniy": done[-1]["natija"] if done else "",
            **({"fayl_idlar": files, "fayl_id": files[0]} if files else {})}
