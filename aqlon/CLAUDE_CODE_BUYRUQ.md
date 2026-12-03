# Claude Code uchun buyruq

Loyiha papkasida `claude` ni ishga tushiring va quyidagi matnni to'liq nusxalab yuboring:

---

Sen AQLon loyihasini tugatasan. Avval `CLAUDE.md` ni to'liq o'qi, keyin `server/aqlon/` dagi kodni ko'rib chiq.
Server, agent, integratsiyalar, Telegram bot, PC agent, prognoz, ogohlantirishlar, uzoq muddatli xotira, pilot rejimi,
xarajat nazorati va zaxira nusxa yozilgan; `server/tests/` dagi 21 ta test o'tadi (`cd server && python -m pytest`). Quyidagilarni ketma-ket bajar,
har bosqichdan keyin ishlashini tekshir, so'ng keyingisiga o't. Barcha UI va xabarlar o'zbek tilida (lotin).

## 1-bosqich. Boshliq ilovasi — `app/index.html` (eng muhim)
Bitta fayl (HTML + CSS + JS, tashqi kutubxonasiz, oflayn ishlaydi), noutbuk va telefonga moslashuvchan PWA.
- **Dizayn:** to'q fon `#05081a`, ko'k gradient `#93c5fd → #2563eb`, glassmorphism kartalar.
  Logo (tasdiqlangan, `brand/final/`): kirish ekranida `icons/logo.svg`, sarlavhada `icons/logo-horizontal.svg`,
  favicon `icons/favicon-32.png` va `icons/icon.svg`, iOS uchun `icons/apple-touch-icon.png`.
  Logoni QAYTA CHIZMA, faqat shu fayllarni ishlat.
  Yoqish belgisi (⏻) motivi: AQLon mikrofon tugmasi shu belgi shaklida, bosilganda oq tayoqcha yonadi.
  `manifest.json` va `sw.js` ni ula. Shrift: Sora (`fonts/*.woff2`, @font-face bilan), zaxira Inter/system-ui.
- **Kirish ekrani:** server manzili + parol (token) -> `POST /api/login`, `localStorage` ga saqla (try/catch bilan).
- **Navigatsiya:** noutbukda chap panel, telefonda pastki tab-bar (o'rtada katta AQLon mikrofon tugmasi).
- **Sahifalar:**
  1. *Bosh sahifa* — `/api/dashboard`: bugungi tushum, foyda, marja va o'sish %; oylik kunlik grafik (SVG o'zing chiz);
     kategoriyalar; vazifalar holati; bugun kelmaganlar; buxgalteriya muammolari (rangli darajalar);
     kam qolgan tovarlar; KPI reyting; Instagram/Telegram xulosasi; PC agent holati.
  2. *AQLon chat* — `/api/chat`: xabar pufakchalari, markdown (qalin, ro'yxat), tez savol chiplari
     ("Bugungi hisobot", "Xatolarni tekshir", "Kim kechikdi?", "Haftalik KPI").
     Ovoz: MediaRecorder -> `/api/voice`, to'lqin animatsiyasi; `audio_b64` kelsa ijro et, kelmasa `speechSynthesis`.
     Agent `tasdiq_kerak` qaytarsa "Tasdiqlayman / Bekor" tugmalarini ko'rsat.
  3. *Xodimlar* — ro'yxat, KPI ball (doira), davomat, Telegram ulanganmi; yangi xodim qo'shish formasi.
  4. *Vazifalar* — filtrlar (ochiq, muddati o'tgan, bajarilgan); yangi vazifa formasi (xodim, muddat, muhimlik);
     holat o'zgartirish, 1-5 baho. Buyruqlar/qonunlar: yaratish, kim tanishgan va kim tanishmagan.
  5. *Hisobotlar* — davr tanlash; savdo, ombor, qarzdorlar, buxgalteriya auditi, davomat. CSV ga eksport tugmasi.
  6. *Ijtimoiy tarmoqlar* — Instagram va Telegram grafiklari.
  7. *Kompyuter* — PC holati (`/api/status`), "Ekranni ko'rish" (screenshot rasmini ko'rsat), 1C/KSB sinxronlash tugmasi.
  8. *Prognoz va buyurtma* — `/api/forecast?days=7|30` (chiziqli grafik + past/yuqori oraliq soyasi, trend %),
     `/api/reorder` (jadval: tovar, qoldiq, necha kunga yetadi, buyurtma miqdori, summa; shoshilinchlar qizil;
     yetkazib berish va zaxira kunlarini o'zgartirish maydonlari; CSV eksport).
  9. *Ogohlantirishlar* — `/api/alerts` ro'yxati (turiga qarab ikonka); Bosh sahifada oxirgi 3 tasi.
  10. *AQLon xotirasi* — `/api/knowledge`: kategoriya bo'yicha bilimlar (qoida, narx, mijoz, xodim, qaror), qo'shish va o'chirish.
  11. *Sozlamalar / Holat* — AI xarajati (`/api/usage`: bugun / limit progress bar, 30 kunlik grafik), oxirgi zaxira nusxa,
      "Zaxira olish" (`POST /api/backup`), 1C bilan solishtirish (`POST /api/reconcile`, natijalar tarixi `status.reconcile_history`).
- **Pilot rejimi:** `status.pilot` true bo'lsa, ilova tepasida sariq banner: "Pilot rejimi — AQLon faqat tahlil qiladi,
  xodimlarga hech narsa yuborilmaydi". Agent `pilot_rejimi` qaytarsa, chatda "nima yuborilgan bo'lardi" kartasini ko'rsat.
- **Tekshiruv:** `PYTHONPATH=. python main.py` ni ishga tushir, demo rejimda barcha sahifalar to'g'ri ochilishini
  brauzerda (yoki Playwright skrinshot bilan) 1440px va 390px kengliklarda tekshir. Konsolda xato bo'lmasin.

## 2-bosqich. Sifat
- Mavjud testlar o'tishini tekshir (`cd server && python -m pytest`), keyin qo'sh: PC hub WebSocket testi (ping, ruxsatsiz
  papka rad etilishi), ilova uchun Playwright tutun testi (kirish → har bir sahifa ochiladi, konsolda xato yo'q).
- `reports.py` va `forecast.py` dagi `date('now', ...)` larni Toshkent vaqti (`db.today()`) bilan almashtir (SQLite UTC ishlatadi).
- Audit log sahifasi: `audit_log` jadvali uchun `GET /api/audit` (oxirgi 200 yozuv, filtr) va ilovada ko'rish.

## 3-bosqich. Kontent yordamchisi
- Agent uchun `post_tayyorla` asbobi: mahsulot(lar)ni `mahsulot_qidirish` orqali olib, Instagram/Telegram uchun o'zbekcha
  post matni + hashteglar tayyorlaydi; joylash faqat tasdiqdan keyin (`telegram_post`). Faqat SaniCore nomidan —
  KOER Namangan brendi bilan aralashtirilmasin.

## 4-bosqich. O'rnatish (deploy)
- `Dockerfile` + `docker-compose.yml` (server + Caddy avtomatik HTTPS), `deploy/README.md`:
  VPS (Ubuntu) da o'rnatish, domen ulash, `.env` to'ldirish.
- `pc_agent/` uchun PyInstaller bilan `AQLonAgent.exe` qurish skripti (Windows).
- Telegram bot avatari: `brand/final/telegram_avatar.png` (BotFather -> /setuserpic).
- Asosiy `README.md` (o'zbekcha): nima qila oladi, ulash bosqichlari (1C OData yoki COM, KSB eksport,
  Hodim API, Instagram token, ElevenLabs ovoz), xodimlarni botga ulash, PILOT rejimidan chiqish tartibi
  (1-2 hafta har kuni "solishtirish_1c" mos chiqsa → `AQLON_PILOT_MODE=false`), guruh tahlili uchun BotFather
  `/setprivacy → Disable` va xodimlarni ogohlantirish, tez-tez beriladigan savollar.
- Mijozlar uchun bot QILINMAYDI (boshliq qarori).

## Cheklovlar
- 1C ga yozma; COM foydalanuvchisiga 1C da faqat o'qish huquqini berish kerakligini README ga yoz.
- Maxfiy kalitlarni kodga yozma. `.env` ni `.gitignore` ga qo'sh.
- Har bosqich oxirida nima qilganingni 3-5 qatorda o'zbekcha yoz.
