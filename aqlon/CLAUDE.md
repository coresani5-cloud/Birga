# AQLon — dasturchi (va Claude Code) uchun eslatmalar

- Til: barcha UI matnlari, xabarlar, loglar va izohlar **o'zbek tilida (lotin)**.
- Ishga tushirish: `cd server && AQLON_DEMO=1 AQLON_TOKEN=demo123 PYTHONPATH=. python main.py` → http://localhost:8000
- Testlar: `cd server && python -m pytest -q` (vaqtinchalik baza, demo ma'lumot, tarmoqsiz).
- Vaqt: har doim Toshkent (UTC+5). Python'da `aqlon.timeutil`, SQL'da `datetime('now','+5 hours')` /
  `date('now','+5 hours')`. Hech qachon yalang'och `date('now')` ishlatmang.
- 1C ga **yozish taqiqlangan** — faqat OData GET yoki COM `ВЫБРАТЬ`.
- Tashqi harakatlar (`tools.TASDIQ_KERAK`) faqat `tasdiqlar` navbati orqali, boshliq tasdiqlagandan keyin bajariladi.
- `sql_tahlil` faqat bitta SELECT/WITH, read-only ulanish + authorizer (sessiyalar/audit_log/sozlamalar yopiq).
- KOER Namangan va SaniCore brendlari kontentda aralashtirilmaydi (`features.brend_tekshir`).
- Maxfiy kalitlar faqat `.env` da (git'da emas). Yangi sozlama qo'shsangiz — `config.py` + `.env.example`.
- Ilova (`app/index.html`) — tashqi kutubxonasiz bitta fayl. Grafiklar o'zimiz chizgan SVG.

## Modullar
| Fayl | Vazifa |
|---|---|
| `server/aqlon/api.py` | FastAPI endpointlar, auth, rate-limit, `/ws/pc` |
| `agent.py` | Claude tool-use sikli (API kalit bo'lmasa demo javoblar), chat tarixi asboblar xulosasi bilan |
| `tools.py` | Agent asboblari, `run_tool`, tasdiq navbati, xavfsiz SQL |
| `reports.py`, `forecast.py`, `alerts.py`, `features.py` | Hisobotlar, prognoz, anomaliyalar, brifing/qarz/guruh/kontent |
| `telegram_bot.py`, `notify.py`, `voice.py` | Telegram bot, xabar yuborish, ElevenLabs STT/TTS |
| `scheduler.py`, `backup.py`, `security.py` | Rejalashtiruvchi (08:30 brifing, 03:00 zaxira…), zaxira, sessiya/limitlar |
| `pc_hub.py` + `pc_agent/agent.py` | Ofis kompyuteri bilan WebSocket (cheklangan buyruqlar, ruxsat etilgan papkalar) |
| `integrations/` | 1C (OData), KSB CSV, Hodim, Instagram, idempotent import |
