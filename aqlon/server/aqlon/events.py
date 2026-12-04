"""PC agentdan keladigan hodisalar.

Masalan: 1C da menejer "Провести и закрыть" bosdi -> PC agent hujjat ma'lumotini yuboradi ->
MUDIR omborchilarga yig'ish vazifasini avtomatik beradi (avvalgi 1C order-dispatch tizimining davomi).
"""
from . import db, ops
from .bots import messenger


async def on_pc_event(pc: str, data: dict):
    kind = data.get("kind")
    if kind == "onec_order_closed":
        doc = data.get("doc_no", "?")
        client = data.get("client", "")
        items = data.get("items", [])
        lines = "\n".join(f"• {i.get('name')} — {i.get('qty')} {i.get('unit', '')}" for i in items[:30])
        pickers = db.q("SELECT * FROM employees WHERE active=1 AND role='omborchi' AND tg_id IS NOT NULL")
        if not pickers:
            await messenger.notify_boss(f"⚠️ {doc} buyurtma keldi, lekin botga ulangan omborchi yo'q.")
            return
        # Eng kam ochiq vazifasi bor omborchiga beriladi
        load = {p["id"]: db.q1("SELECT COUNT(*) n FROM tasks WHERE assignee_id=? AND status IN ('yangi','qabul','jarayonda')",
                               (p["id"],))["n"] for p in pickers}
        picker = min(pickers, key=lambda p: load[p["id"]])
        await ops.create_task(f"Buyurtma {doc} ni yig'ish ({client})", picker["id"], lines, None, "yuqori",
                              created_by="1C avto")
    elif kind == "alert":
        await messenger.notify_boss(f"🖥 {pc}: {data.get('text')}")
