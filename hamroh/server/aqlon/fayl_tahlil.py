"""File Intelligence — katta hujjatlarni (PDF, Word, Excel, PowerPoint, CSV, TXT) to'liq o'qib tahlil qilish.

Qisqa hujjat — bir martada. Uzun hujjat — bo'laklarga bo'linadi, har bo'lakdan savolga oid faktlar olinadi (map),
keyin yagona javob yoziladi (reduce). Javobda sahifa/slayd raqamlari ko'rsatiladi.
"""
import asyncio
import logging

from . import media

log = logging.getLogger("hamroh.fayl")
ONE_SHOT = 45_000
CHUNK = 30_000
MAX_CHUNKS = 10
DEFAULT_Q = ("Hujjatni to'liq tahlil qil: 1) nima haqida (3–5 jumla), 2) asosiy raqamlar, sanalar, summalar, shartlar, "
             "3) muhim/xavfli joylar (majburiyat, jarima, muddat), 4) qilinishi kerak bo'lgan ishlar.")


def chunks(text: str, size: int = CHUNK) -> list[str]:
    out, cur = [], ""
    for para in text.split("\n"):
        if len(cur) + len(para) + 1 > size and cur:
            out.append(cur)
            cur = ""
        while len(para) > size:
            out.append(para[:size])
            para = para[size:]
        cur += para + "\n"
    if cur.strip():
        out.append(cur)
    return out


async def analyze(fayl, savol: str = "") -> dict:
    from .agent.core import complete
    fid = str(fayl or "").strip().lstrip("#")
    g = media.get(fid) if fid else None
    if not g:
        return {"ok": False, "error": f"Fayl topilmadi: {fid or '(ID yo`q)'}. Avval ilovada 📎 bilan yoki Telegramda yuboring."}
    data, mime, name = g
    if mime in media.MIMES or mime in media.AV:
        return {"ok": False, "error": "Bu rasm/audio/video — hujjat emas. Rasmni suhbatga biriktirsangiz o'zim ko'raman."}
    text = media.full_text(data, mime).strip()
    if len(text) < 30:
        return {"ok": False, "error": "Hujjatdan matn chiqmadi (skanerlangan PDF bo'lishi mumkin). Uni suhbatga biriktiring — "
                                      "rasm sifatida ko'rib chiqaman."}
    q = (savol or "").strip() or DEFAULT_Q
    sysmsg = "Sen sinchkov hujjat tahlilchisisan. Faqat hujjatda bor narsani yoz; har fakt yonida (Sahifa N / Slayd N) bo'lsa ko'rsat."
    parts = chunks(text)
    if len(text) <= ONE_SHOT:
        ans = await complete(f"HUJJAT: {name}\n\n{text}\n\nSAVOL/VAZIFA: {q}\n\nO'zbek tilida aniq javob ber.",
                             "fayl_tahlil", 2500, system=sysmsg)
        return {"ok": bool(ans), "fayl": name, "belgilar": len(text), "bolaklar": 1, "javob": ans or "AI javob bermadi"}
    used = parts[:MAX_CHUNKS]
    sem = asyncio.Semaphore(2)

    async def mapper(i, part):
        async with sem:
            try:
                return await complete(
                    f"HUJJAT: {name} — {i}/{len(used)}-bo'lak\n\n{part}\n\nSAVOL/VAZIFA: {q}\n\nShu bo'lakdan savolga oid BARCHA "
                    "faktlarni qisqa punktlar bilan yoz (raqam, sana, nom, sahifa). Oid narsa bo'lmasa: 'yo'q'.",
                    "fayl_tahlil_bolak", 1200, system=sysmsg)
            except Exception as e:  # noqa
                log.info("bo'lak %s: %s", i, e)
                return ""
    notes = await asyncio.gather(*(mapper(i, p) for i, p in enumerate(used, 1)))
    joined = "\n\n".join(f"[{i}-bo'lak]\n{n}" for i, n in enumerate(notes, 1) if n and n.strip().lower() != "yo'q")
    ans = await complete(f"HUJJAT: {name} ({len(text)} belgi, {len(used)} bo'lak)\n\nBO'LAKLARDAN TOPILGANLAR:\n{joined[:40000]}\n\n"
                         f"SAVOL/VAZIFA: {q}\n\nYagona, tartibli javob yoz (o'zbekcha).", "fayl_tahlil", 2500, system=sysmsg)
    res = {"ok": bool(ans or joined), "fayl": name, "belgilar": len(text), "bolaklar": len(used), "javob": ans or joined[:6000]}
    if len(parts) > MAX_CHUNKS:
        res["eslatma"] = f"Hujjat juda katta: birinchi {MAX_CHUNKS} bo'lak ({MAX_CHUNKS * CHUNK // 1000}k belgi) tahlil qilindi."
    return res
