# AQLon — biznes uchun sun'iy intellekt yordamchi

AQLon — KOER Namangan va SaniCore do'konlari boshlig'i uchun shaxsiy AI yordamchi. U savdo, ombor, qarzdorlar,
xodimlar davomati va vazifalarini bir joyda ko'rsatadi, 1C/KSB/Hodim tizimlaridan ma'lumot oladi, Telegram orqali
xodimlar bilan ishlaydi va ovozli buyruqlarni tushunadi. Barcha interfeys — o'zbek tilida.

## Imkoniyatlar

- **Boshliq ilovasi (PWA)** — telefon va noutbukda ishlaydi, o'rnatiladi, oflayn ochiladi:
  - **Bosh sahifa**: bugungi tushum, foyda, o'tgan haftaga solishtirish, 30 kunlik grafik, kategoriyalar,
    kam qolgan tovarlar, KPI reyting.
  - **AQLon chat**: savol bering — "Bugungi hisobot", "Kim kechikdi?", "Qarzdorlar ro'yxati", "Haftalik KPI".
    Ovozli xabar (mikrofon tugmasi), javobni ovozda eshitish.
  - **Xodimlar**, **Vazifalar**, **buyruqlar/qonunlar** (kim tanishgan/tanishmagan).
  - **Hisobotlar**: savdo, ombor, qarzdorlar, buxgalteriya auditi, davomat, prognoz, buyurtma tavsiyasi + CSV.
  - **Ijtimoiy tarmoqlar**: Instagram/Telegram statistikasi va kontent yordamchi.
  - **Kompyuter**: ofis kompyuteri holati, ekran rasmi, 1C/KSB sinxronlash, audit jurnali, zaxira.
- **Aqlli tahlil**:
  - savdo prognozi (hafta kuni koeffitsienti va trend bilan);
  - buyurtma tavsiyasi;
  - buxgalteriya xatolarini topish (tannarxdan past sotuv, katta chegirma, tungi hujjat, manfiy qoldiq).
- **Ogohlantirishlar Telegram'ga**:
  - tushum odatdagidan ±30% farq qilsa;
  - 20% dan katta chegirma;
  - 22:00–06:00 oralig'idagi hujjatlar.
- **Har kuni 08:30 da ertalabki brifing**: kechagi natija, bugun kelmaganlar, muddati o'tgan vazifalar, qarzlar.
- **Qarz undirish**: qarzdorlarga eslatma matni tayyorlanadi. Boshliq tasdiqlagach yuboriladi, menejerga qo'ng'iroq vazifasi qo'yiladi.
- **Telegram guruh tahlili** (har dushanba): eng ko'p savollar, shikoyatlar, faol a'zolar.
- **Kontent yordamchi**: KOER Namangan va SaniCore uchun alohida uslubda post. Ikki brend hech qachon aralashtirilmaydi.
- **Xavfsizlik**:
  - parolli kirish, 15 daqiqada 5 xato urinishdan keyin blok;
  - API so'rovlar chegarasi;
  - audit jurnali, kunlik zaxira;
  - tashqi harakatlar (xabar, post, eslatma) faqat boshliq **Tasdiqlayman** tugmasini bosgandan keyin bajariladi.

## Tezkor ishga tushirish (sinov rejimi)

```bash
cd server
pip install -r requirements.txt
AQLON_DEMO=1 AQLON_TOKEN=demo123 PYTHONPATH=. python main.py
```

`http://localhost:8000` → parol `demo123`. Demo rejimda namunaviy ma'lumotlar yuklanadi. API kalit bo'lmasa
AQLon chat oddiy qoidalar asosida javob beradi.

Testlar:

```bash
cd server && pip install -r requirements-dev.txt && python -m pytest -q
```

Serverga (VPS, domen, HTTPS) o'rnatish: **[deploy/README.md](deploy/README.md)**.

## Ulash bosqichlari

Barcha sozlamalar `.env` faylida (namuna: `.env.example`). **Maxfiy kalitlarni hech qachon kodga yoki git ga yozmang.**

### 1. Claude (AQLon aqli)

[console.anthropic.com](https://console.anthropic.com) → API Keys → kalit yarating. Uni `.env` ga yozing:

```
ANTHROPIC_API_KEY=...
```

### 2. 1C — ikki usuldan biri

> ⚠️ **Muhim:** AQLon 1C ga **hech qachon yozmaydi**, faqat o'qiydi. Shunga qaramay, 1C da AQLon uchun **alohida
> foydalanuvchi** (masalan `aqlon_oqish`) yarating va unga **faqat o'qish huquqini** bering. Hujjat yaratish,
> o'zgartirish va o'chirish huquqlari berilmasin. Bu COM ulanish uchun ham, OData uchun ham majburiy.

**A) OData (1C veb-serverda nashr qilingan bo'lsa)**

1. Konfiguratorda: *Администрирование → Публикация на веб-сервере* → "Публиковать стандартный интерфейс OData" belgisini qo'ying.
2. *Все функции → Обработки → Настройка автоматического REST-сервиса* da kerakli obyektlarni yoqing:
   `Документ.РеализацияТоваровУслуг`, `Справочник.Номенклатура`.
3. `.env`:
   ```
   ONEC_ODATA_URL=http://1c-server/baza/odata/standard.odata
   ONEC_USER=aqlon_oqish
   ONEC_PASSWORD=...
   ```

**B) COM (1C fayl bazasi ofis kompyuterida bo'lsa)** — PC agent orqali:

1. Ofis kompyuterida 1C platformasi o'rnatilgan bo'lsin. `comcntr.dll` ni administrator sifatida ro'yxatdan o'tkazing:
   `regsvr32 "C:\Program Files\1cv8\<versiya>\bin\comcntr.dll"`.
2. 1C da faqat o'qish huquqli `aqlon_oqish` foydalanuvchisini yarating (yuqoridagi ogohlantirishga qarang).
3. PC agent `config.json` dagi `onec.ulanish` maydoniga yozing:
   `File="C:\1C\Baza";Usr="aqlon_oqish";Pwd="..."`.
   Server bazasi uchun: `Srvr="server";Ref="baza";Usr="aqlon_oqish";Pwd="..."`.

### 3. KSB

KSB dasturida savdo hisobotini **CSV** formatida avtomatik eksport qilishni sozlang (masalan `C:\KSB\export`).
Ustunlar nomi o'zbek, rus yoki ingliz tilida bo'lishi mumkin: hujjat/номер, sana/дата, kod/код, nomi/товар,
miqdor/количество, narx/цена, summa/сумма.

- Fayllar ofis kompyuterida bo'lsa — PC agent `ksb_papka` orqali o'qiydi.
- Fayllar serverda bo'lsa — `.env` ga `KSB_EXPORT_DIR=/yo'l/papka` yozing.

### 4. Hodim (davomat / turniket)

```
HODIM_API_URL=https://hodim.example.uz/api
HODIM_TOKEN=...
```

AQLon `GET {HODIM_API_URL}/attendance?date=YYYY-MM-DD` so'rovini yuboradi va quyidagi javobni kutadi:
`[{"employee_id":"17","in":"08:21","out":"18:05"}]`.
Ilovadagi **Xodimlar → Tahrirlash** oynasida har bir xodimga Hodim'dagi ID sini kiriting. 08:30 dan keyin kelganlar
"kechikdi", 10:00 gacha kelmaganlar "kelmadi" deb belgilanadi.

### 5. Instagram

1. Instagram akkauntni **Business** yoki **Creator** turiga o'tkazing va Facebook sahifasiga bog'lang.
2. [developers.facebook.com](https://developers.facebook.com) → ilova yarating → *Instagram Graph API* qo'shing.
3. `instagram_basic`, `instagram_manage_insights`, `pages_read_engagement` ruxsatlari bilan
   **uzoq muddatli (long-lived) token** oling.
4. `.env` ga yozing:
   ```
   INSTAGRAM_TOKEN=...
   INSTAGRAM_USER_ID=1784...
   ```
   Long-lived token 60 kunda tugaydi, uni yangilab turing.

### 6. ElevenLabs (ovoz)

[elevenlabs.io](https://elevenlabs.io) → Profile → API Keys. Ovoz tanlash: Voices → yoqqan ovozning **Voice ID** si.

```
ELEVENLABS_API_KEY=...
ELEVENLABS_VOICE_ID=...
```

Kalit bo'lmasa ham ovozli javob ishlaydi — brauzerning o'z nutq sintezi (speechSynthesis) ishlatiladi.

### 7. Telegram bot

1. [@BotFather](https://t.me/BotFather) → `/newbot` → nom: **AQLon** → tokenni `.env` ga `TELEGRAM_BOT_TOKEN=` qilib yozing.
2. **Avatar**: BotFather → `/setuserpic` → botni tanlang → `brand/telegram_avatar.png` faylini yuboring.
3. Boshliq chat ID si: botga `/start` yozing. Keyin `https://api.telegram.org/bot<TOKEN>/getUpdates` dan
   `chat.id` ni oling va `.env` ga `TELEGRAM_BOSS_CHAT_ID=` qilib yozing.
4. Guruh tahlili uchun:
   - botni guruhga qo'shing;
   - BotFather → `/setprivacy` → **Disable** qiling (bot guruhdagi xabarlarni ko'rishi uchun);
   - guruh ID sini `.env` ga `TELEGRAM_GROUP_ID=` qilib yozing.
5. Kanallarga post joylash uchun:
   - botni kanallarga admin qilib qo'shing;
   - `TELEGRAM_CHANNEL_KOER=@...` va `TELEGRAM_CHANNEL_SANICORE=@...` ni yozing.

### 8. Ofis kompyuteri (PC agent)

1. `pc_agent` papkasini Windows kompyuterga ko'chiring. Python 3.11+ o'rnatilgan bo'lsa, `build_exe.bat` ni ishga tushiring.
   Natijada `dist\AQLonAgent.exe` hosil bo'ladi.
2. `dist\config.json` ni to'ldiring:
   - `server` — `https://aqlon.sizning-domen.uz`;
   - `token` — `.env` dagi `PC_AGENT_TOKEN`;
   - `papkalar` — agent faqat shu papkalarni ko'ra oladi;
   - `onec` — 1C ga ulanish satri.
3. Avtomatik ishga tushishi uchun: `Win+R` → `shell:startup` → `AQLonAgent.exe` ga yorliq (shortcut) qo'ying.
4. Ilovadagi **Kompyuter** sahifasida "Ulangan" yozuvi chiqadi.

Agent faqat cheklangan buyruqlarni bajaradi: ping, holat, ekran rasmi, papka ro'yxati, 1C/KSB sinxron.
Ixtiyoriy buyruq bajarish imkoniyati yo'q.

## Xodimlarni botga ulash

1. Ilovada **Xodimlar → + Xodim qo'shish** → ism va lavozimni kiriting. Saqlangach xodimga **ulanish kodi** beriladi
   (masalan `AQ4821`).
2. Xodim Telegram'da botni topadi va yozadi: `/start AQ4821`.
3. Bot "Ulandingiz" deb javob beradi. Endi xodim:
   - yangi vazifa va buyruqlarni botdan oladi;
   - "✅ Bajarildi" va "Tanishdim" tugmalarini bosadi;
   - `/vazifalar` va `/buyruqlar` buyruqlari bilan ro'yxatni ko'radi.
4. Xodim ishdan ketsa — **Xodimlar** sahifasida uni nofaol qiling. Bot unga boshqa xabar yubormaydi.

## Ko'p so'raladigan savollar (FAQ)

**AQLon 1C dagi ma'lumotlarni buzib qo'yishi mumkinmi?**
Yo'q. Kodda 1C ga faqat o'qish so'rovlari (OData GET, COM orqali `ВЫБРАТЬ` so'rovlari) bor. Qo'shimcha himoya
sifatida 1C foydalanuvchisiga faqat o'qish huquqi bering.

**AI o'zi xodimlarga xabar yuborib yuboradimi?**
Yo'q. Xabar, post va qarz eslatmasi kabi tashqi harakatlar avval "Tasdiqlaysizmi?" ko'rinishida chiqadi. Faqat siz
**Tasdiqlayman** tugmasini bosgandan keyin bajariladi.

**AI bazadagi ma'lumotni o'chira oladimi?**
Yo'q. AI'ning SQL tahlil asbobi faqat o'qish rejimida ochilgan ulanishda ishlaydi va faqat `SELECT` so'rovlariga
ruxsat beradi. Parol va sessiya jadvallarini ko'ra olmaydi.

**Internet o'chsa nima bo'ladi?**
Ilova oxirgi ochilgan holatda ochiladi, lekin yangi ma'lumot kelmaydi. PC agent internet qaytgach o'zi qayta ulanadi.

**Parolni unutdim.**
VPS da `.env` dagi `AQLON_TOKEN` ni o'zgartiring va `docker compose up -d` ni ishga tushiring. Parol o'zgargani aniqlanganda barcha eski sessiyalar (boshqa qurilmalardagi kirishlar ham) avtomatik yopiladi.

**Login "Juda ko'p urinish" deyapti.**
15 daqiqada 5 marta noto'g'ri parol kiritilgan. 15 daqiqa kuting. Har bir urinish audit jurnalida yoziladi.

**Vaqt noto'g'ri ko'rsatilyapti.**
AQLon hamma joyda Toshkent vaqtidan (UTC+5) foydalanadi. Server vaqt mintaqasi muhim emas.

**Qaysi model ishlatiladi?**
`.env` dagi `AQLON_MODEL` (standart qiymat `.env.example` da).

**Zaxira qayerda?**
Docker'da `/data/backups`. Har kuni 03:00 da olinadi. Batafsil: [deploy/README.md](deploy/README.md#6-zaxira-backup).

## Tuzilma

```
aqlon/
├── app/            Boshliq ilovasi (index.html — bitta fayl PWA, manifest, sw.js, ikonlar)
├── server/
│   ├── aqlon/      FastAPI server: api, agent, tools, reports, forecast, alerts, features, telegram_bot, scheduler…
│   ├── tests/      pytest testlari
│   └── main.py
├── pc_agent/       Ofis kompyuteri agenti (AQLonAgent.exe)
├── deploy/         Caddyfile va o'rnatish qo'llanmasi
├── brand/          Telegram avatar
├── Dockerfile, docker-compose.yml, .env.example
```
