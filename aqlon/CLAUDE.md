# MUDIR — loyiha xaritasi (Claude Code uchun)

> Mahsulot nomi **MUDIR** (avval AQLon edi). Python paketi, `AQLON_*` sozlamalar va `pc_agent/config.json` tarixiy sabab bilan
> `aqlon` deb qolgan — nomini o'zgartirmang. Ovozda "MUDIR" so'z sifatida ("Mudir") o'qiladi.

MUDIR — SaniCore (Namangan, santexnika ulgurji savdo, 2000+ mahsulot, 10+ xodim) uchun AI boshqaruv agenti.
Boshliq noutbuk va telefondagi ilovada (PWA) ishlaydi, ishchilar Telegram bot orqali boshqariladi.
Asosiy til: **o'zbek (lotin)**. Barcha UI matnlari, bot xabarlari va agent javoblari o'zbekcha.

## Arxitektura
```
[Boshliq PWA: app/]  ──HTTPS──►  [Bulut server: server/]  ◄──WSS──  [Ofis Windows PC: pc_agent/]
[Ishchilar: Telegram bot] ──────►   FastAPI + Claude agent           1C (COM) · KSB eksport · ekran
                                    SQLite · APScheduler             1C kengaytma -> events/*.json
                                    Hodim API · Instagram Graph API
```

## Papkalar
- `server/main.py` — bitta jarayonda: API (port `PORT` yoki 8080) + PWA statik fayllar + Telegram bot + scheduler.
- `server/aqlon/config.py` — `.env` dan sozlamalar (`.env.example` ga qarang).
- `server/aqlon/db.py` — SQLite sxema va yordamchilar (`q`, `q1`, `ex`, `tx`, `audit`, `kv_*`, `local_now`, `today`).
- `server/aqlon/demo_data.py` — 2100 mahsulot, 12 xodim, 120 kun savdo + ataylab qo'yilgan buxgalteriya xatolari.
- `server/aqlon/analytics/reports.py` — savdo, ombor, qarz, buxgalteriya auditi, davomat, KPI, ijtimoiy, `dashboard()`.
- `server/aqlon/agent/core.py` — Claude tool-use sikli (`ask()`), boshliq/ishchi rejimlari, `summarize_report()`.
- `server/aqlon/agent/llm.py` — "miya" tanlovi: Anthropic -> tekin Gemini (`GEMINI_API_KEY`) -> Gemini 2-kalit (`GEMINI_API_KEY_2`) -> Groq ->
  Cerebras (`CEREBRAS_API_KEY`) -> GitHub Models (`GITHUB_MODELS_TOKEN`) -> Mistral -> OpenRouter (`llm.EXTRA`). **Tartib tezlik bo'yicha** (`llm._ordered`): har AI ning o'rtacha javob vaqti
  `_speed` (EWMA, boshida `PRIOR`), eng tezi birinchi; har Gemini kalitiga `-lite` egizak (`gemini-flash-lite-latest`, o'ylashsiz, alohida limit; `AQLON_GEMINI_LITE=0` — o'chirish); **poyga**: u `_hedge_after` (o'rtacha×1,4, 1,2–4 s) ichida javob bermasa keyingisi ham parallel so'raladi, birinchi javob olinadi, qolgani bekor; xato bo'lsa darhol keyingisi; noto'g'ri kalit (401/402/403) 6 soat chetda; oxirgisidan boshqasi `quick` — 429/5xx/timeout(25 s) bo'lsa kutmasdan keyingisiga,
  band AI 60 s, limiti tugagani 15 daq `_cooldown` da; `/api/status` -> `ai_tezlik` (OpenAI-mos
  `/chat/completions`, Anthropic formatiga o'giriladi; kredit/kalit/limit xatosida keyingisiga o'tadi, `AQLON_LLM` bilan tartib). Tekinlarning narxi 0.
- `server/aqlon/agent/tools.py` — 22 ta asbob. Xavfli amallar `tasdiqlandi=true` siz bajarilmaydi.
- `server/aqlon/ops.py` — vazifa, buyruq/qonun, xodim amallari (agent, API va bot shu yerdan foydalanadi).
  **Vazifa turi** (`tasks.turi`: `vaqtinchalik` | `doimiy`; eski bazaga `db._migrate` ustun qo'shadi): doimiy — muddatsiz, kechikmaydi
  (`mark_overdue` o'tkazadi), botda «🏁 Bajarildi» tugmasi yo'q (`messenger.task_kb`, `task_cb` ham rad etadi). `ops.edit_task`
  (nomi, tavsif, xodim — boshqasiga o'tkazish, muddat, muhimlik, turi, o'chirish; xodimga yangilangan karta/bekor xabari):
  `PATCH /api/tasks/{id}` (yangi maydonlar), `DELETE /api/tasks/{id}`, asbob `vazifani_tahrirlash`, `vazifa_berish.turi`;
  ilova Vazifalar: «♾ Doimiy»/«Vaqtinchalik» filtrlari, ✏️ Tahrirlash oynasi.
- `server/aqlon/bots/messenger.py` — Telegram yuborish; `bots/worker_bot.py` — aiogram 3 bot.
- `server/aqlon/integrations/` — `onec.py` (OData + COM), `ksb.py`, `hodim.py`, `instagram.py`.
- **HODIM davomat** (`hodim.py`): HODIM worker'ning Agent API si (`HODIM_API_URL` = `.../api/agent`, `HODIM_AGENT_KEY`, Bearer,
  15 s, o'zbekcha xatolar, `User-Agent: MUDIR-agent` — Cloudflare Python UA ni bloklaydi). 12 asbob `hodim_*`;
  `hodim_notice/telegram/push/decide` faqat `tasdiqlandi=true` bilan. `scheduler.hodim_morning` — dush–shan 09:30
  (`HODIM_MORNING_TIME`) boshliqqa bugungi davomat. Worker kodi: `coresani5-cloud/davomat` (`worker/index.js`, `agentApi`).
- `/api/status` da `ulanishlar` (agentga ulangan ilovalar, kalitsiz) va `tizim`; Sozlamalar sahifasi shularni ixcham ko'rsatadi.
- **API kalitlar** (`connections.py`, `kv` da `conn:<ilova>`): boshliq Sozlamalar → «API kalitlar» ga ilovadan olingan kalitni qo'yadi;
  ilova kalit ko'rinishidan aniqlanadi (`hodim_<kompaniya>_<43 belgi>` — HODIM admin panelidagi «🤖 API kalit»), `info` bilan
  tekshiriladi, birinchi tahlil qaytariladi, 30 kunlik davomat fonda bazaga tortiladi. `GET/POST /api/keys`, `POST /api/keys/{app}/check`,
  `DELETE /api/keys/{app}`. Kalit tashqariga faqat `hint` (niqoblangan) bo'lib chiqadi. Ilova kalitni telefonda ham saqlaydi va
  server bazasi tozalansa (Render bepul tarifi) o'zi qayta ulaydi. `.env` dagi `HODIM_AGENT_KEY` — zaxira yo'l.
- **Doimiy kalit ombori** (`aqlon/vault.py`): Render diski vaqtinchalik, shuning uchun `conn:*` (HODIM kaliti, Telegram bot)
  `db.kv_set`/`db.kv_del` orqali avtomatik `mudir-uygoq` workerining `/ombor` (D1 `mudir-ombor`) ga ham yoziladi. Shifrlash
  serverda (HMAC-SHA256 oqim + MAC), kalit va ombor nomi `AQLON_BOSS_TOKEN` dan; token o'zgarsa eski nusxa o'qilmaydi.
  `main.py` ishga tushishda `vault.restore()`. `AQLON_VAULT_URL=""` — o'chiq (testlarda shunday).
- **Telegram bot ilovadan** (`aqlon/tg_conn.py`): @BotFather tokeni «API kalitlar» ga qo'yiladi → getMe; boshliq
  `t.me/<bot>?start=<kod>` havolasi bilan bog'lanadi; guruhda `/ulash` (boshliq yoki guruh egasi/admini) yoki Sozlamalarda guruh/kanal havolasi (`t.me/+…` yopiq
  taklif havolasi saqlanadi va bot shu chatga qo'shilganda/birinchi xabarda `tg_conn.maybe_bind` o'zi ulaydi; `t.me/nom` -> `@nom`); kanal Sozlamalarda. Asbob `telegram_fayl_yubor`
  (rasm/video/audio/hujjat; boshliqdan boshqaga — tasdiq bilan). Ilovaga video/audio yuklash 45 MB gacha.
- **Ulanishlar markazi** (Sozlamalar; `aqlon/ulanish.py`, `GET/POST/DELETE /api/ulanish/{instagram|onec|pc}`): Instagram tokeni
  (IGAA…, `/me` bilan tekshiriladi), 1C OData (ilovada faqat URL+parol; login kerak bo'lsa URL ichida `https://LOGIN@server/...`, ichki IP rad etiladi — kompyuter orqali), ofis kompyuteri:
  har biriga `mudirpc_…` kalit + `config.json` (1C COM, KSB papka) brauzerda yuklab olinadi, 1C paroli serverda saqlanmaydi;
  `/ws/pc` shu kalitlarni yoki `AQLON_PC_SECRET` ni qabul qiladi; `GET /api/pc-agent.zip`. `ulanish.apply()` -> `settings`.
  Telegram tahlili `tg_tahlil.py` (`telegram_tahlil` asbobi, `GET /api/telegram/tahlil`): kanal postlari `tg_posts`
  (`channel_post`), a'zolar soni kunlik `social_stats` (21:05). Boshliq botga rasm/video/fayl/audio yuborsa — agent ko'radi
  va izohdagi buyruqni bajaradi (`worker_bot.boss_media`).
- **Ijod asboblari** (`aqlon/creative.py`): `rasm_yasash` (Gemini rasm modeli -> zaxira Pollinations `enhance`+`seed`, kalitsiz;
  tavsif inglizcha; `shakl` kvadrat/post 4:5/vertikal 9:16/gorizontal 16:9/banner, `uslub` realistik/mahsulot/reklama/3d/
  minimalist/kinematografik/illyustratsiya/neon, `soni` 1–4 variant -> `fayl_idlar`, `manba_rasm` — rasmni tahrirlash, faqat Gemini),
  `grafik_yasash` (QuickChart PNG, brend ranglari, qiymat yorliqlari), `ovoz_yasash` (`voice.tts` MP3), `hujjat_yasash`
  (pdf/docx/xlsx/csv/txt — kutubxonasiz; PDF: ko'k sarlavha tasmasi, jadval har sahifada sarlavhali, sahifa raqami;
  Word: rangli sarlavha va jadval; Excel: ko'k sarlavha, chegaralar, `#,##0`, ustun kengligi, muzlatilgan 1-qator).
  Natija `media.save` -> `fayl_id`; `tools._deliver`: Telegram sessiyasidan (`tg:<uid>`, `tools.SESSION` ContextVar) so'ralsa
  o'sha chatga o'zi yuboriladi, `yuborish` = boshliq/guruh/kanal/xodim (guruh/kanal/xodim — tasdiq va pilot bilan).
  `core.ask` javobida `fayllar` -> ilova chatida rasm/audio/yuklab olish (`GET /api/file/{id}`).
  Sozlamalar → Telegram: «Aytgan joyimga darhol yuborsin» (`settings.auto_send_files` — fayllar guruh/kanal/xodimga
  tasdiqsiz) va «Haqiqiy yuborish» (pilot rejimini ilovadan o'chirish); `POST /api/sozlama {pilot, avto_fayl}`,
  `kv conn:sozlama` (doimiy omborda), `ulanish.apply()` qo'llaydi (yo'q bo'lsa `.env` dagi `AQLON_PILOT_MODE`).
- **Instagram Windsor.ai orqali** (`integrations/windsor.py`, Meta tokeni shart emas): Sozlamalar → Ulanishlar markazi → Instagram ga
  Windsor.ai API kaliti (`POST /api/ulanish/windsor {token}`, `kv conn:windsor`, `settings.windsor_key`, env `WINDSOR_API_KEY`).
  `GET connectors.windsor.ai/instagram?api_key&fields&date_preset`. Bir kalitda bir nechta akkaunt — kompaniya nomli akkaunt
  avtomatik tanlanadi, Sozlamalarda almashtiriladi (`{akkaunt}`). Asbob `instagram_tahlil` (obunachi, qamrov, ko'rish, faollik,
  post turlari, eng yaxshi/past postlar); `instagram.sync/recent_posts` Meta bo'lmasa Windsor'ga o'tadi (`social_stats`).
- **Haqiqiy rejim** (Render: `AQLON_DEMO_MODE=false`, `AQLON_PILOT_MODE=false`): demo ma'lumot yuklanmaydi, `sync_all` har 15 daq.
  1C/KSB ulanmagan bo'lsa promptga `NO_DATA_NOTE` (savdo/ombor raqamini to'qimaydi). **Xodimlar = HODIM**: `hodim.sync()`
  HODIM ro'yxatidagilarni faol qiladi (ism/lavozim yangilanadi), qolganlarini `active=0` (bo'sh ro'yxatda hech kim o'chmaydi).
- **Bot ovozi**: ovozli xabar `voice.stt` (ElevenLabs/Muxlisa bo'lmasa agentning Gemini kaliti bilan, modellar ketma-ket) ->
  agent -> javob `voice.tts(human=True)` -> `voice.to_ogg` (imageio-ffmpeg, libopus) -> Telegram «ovozli xabar»; uzun javob matn ham.
- **Telefon unumdorligi**: zarrachali yuz va avatar ~30 kadr/s, sahifa/yuz ko'rinmasa chizilmaydi, kam xotirali qurilmada
  `dpr<=1.5`, `shadowBlur` yo'q; ovoz Blob URL (eskisi bo'shatiladi); chatda ko'pi bilan 80 xabar.
- **Server joyi (dekabr 2026 dan)**: Render workspace `mudir2` (`tea-dch2spuq1p3s73fvb4ag`), servis `mudir`
  (`srv-dch2tnivcj2c739ngt10`) — **https://mudir-5sth.onrender.com**, bepul tarif (workspace'da yolg'iz — oyiga 750 soat yetadi),
  autoDeploy o'chiq: push'dan keyin `trigger_deploy`. Eski `aqlon.onrender.com` (`srv-dc8gpl2fngtc7390qgv0`, «mudir space»)
  bepul soat limiti tugab to'xtatilgan. **Server ko'chirilsa**: `aqlon/server-manzil.txt` ga yangi manzil -> workflow uni
  relizga qo'yadi; kompyuter agenti (`server_url_loop`) va telefon (`Updater.checkServer`) har 5 daqiqada o'qib, standart
  `…onrender.com` manzilda bo'lsa yangisiga o'zi o'tadi (qurilma kalitlari omborda — qayta ulash shart emas).
- **Uyg'oqlik**: Render bepul tarifi 15 daqiqa so'rovsiz serverni uxlatadi. `deploy/keepalive/` — Cloudflare cron worker
  `mudir-uygoq` har 10 daqiqada `/healthz` ga so'rov yuboradi. PWA `api()` 502/503/504 yoki tarmoq xatosida ~70 s qayta urinadi va
  «Server uyg'onmoqda» yozuvini ko'rsatadi; ilova ochilganda `wakePing()`. Zaxira: `scheduler.self_ping` har 9 daqiqada `RENDER_EXTERNAL_URL/healthz`.
- **AI barqarorligi** (`llm._openai_call`): model band (429/5xx) yoki osilib qolsa (50 s timeout) keyingi modelga o'tadi,
  hammasi band bo'lsa kutib yana aylanadi (jami ≤110 s); 400 da tarixsiz qayta so'raydi. `api.safe_ask` — xato bo'lsa ham
  200 + tushunarli o'zbekcha javob (`xato: true`), xom xato matni ko'rsatilmaydi, istisno logga yoziladi.
- **Qurilmalar (telefon va kompyuter)** — HAMROH'dan ko'chirilgan: `pc_hub.py` (`/ws/pc` ulangan, `/ws/pair` — ilova 6 belgili
  ichki kod ko'rsatadi, boshliq «Qurilmalar → Qurilma ulash» ga yozadi, `POST /api/devices/pair`, `GET /api/devices[/waiting]`,
  `DELETE /api/devices/{name}`). Kalit imzolangan (`hs1.`, `ulanish.signed_key`) — Render bazasi tozalansa ham qurilma qayta kiradi;
  uzilgani `conn:pc_bekor`. `hub.kind()` telefon/kompyuter, `hub.pick()`; `hub.call(pc=None)` standart — ofis kompyuteri (1C/KSB).
  **Bir nechta qurilma**: `POST /api/pc/{action}?pc=<nom>` aynan o'sha qurilmada (`hub.find`: nom, katta-kichik harfsiz, kompyuter
  nomi `host` yoki nom qismi); ikki kompyuter bitta kalit/config.json bilan ulansa ikkinchisi `nom-HOST` bo'ladi (`hub.unique_name`,
  `serve` birinchi `hello` ni kutadi). **Ekran** (`aqlon/ekran.py`, kompyuter va telefon): `POST /api/devices/{nom}/shot` (rasm ->
  fayl_id), `/record {sekund 3–120}` (kompyuter agentining `record_screen` kadrlari yoki eski agent/telefon — server ketma-ket
  `screenshot`; ffmpeg bilan MP4), `/lock`; jonli kuzatish — ilova `screenshot?pc=` ni `max_width/quality` bilan qayta-qayta so'raydi.
  **Kamera** (`manba=kamera`): kompyuter veb-kamerasi — agent `camera_photo`/`camera_record`/`cameras`/`camera_off` (OpenCV,
  `opencv-python-headless`; jonli kuzatishda kamera ochiq turadi, 15 s so'rovsiz o'zi yopiladi), telefonda `photo`.
  `POST /api/devices/{nom}/frame?manba=&w=&q=` (jonli kadr, saqlanmaydi), `/shot?manba=kamera`, `/record {manba}`, `/camera-off`.
  Asboblarda `amal: video` / `kamera_video` / `camera_photo`. Qurilmalar sahifasida har qurilmaga: Ekran, 🔴 Jonli, 📸 Rasm, 🎥 Video,
  📹 Kamera jonli, 📷 Kamera rasm, 🎞 Kamera video, 🔒 Qulflash.
  uvicorn `ws_max_size` 32 MB (video kadrlari).
  **To'liq boshqaruv** (`aqlon/boshqaruv.py`): `POST /api/devices/{nom}/input {tur: click|double|right|drag|scroll|text|key|back|home|recents, x, y (0..1), x2, y2, key/keys, text}`
  — kompyuter agent `mouse`/`key` (nisbiy koordinata `_screen_box` = mss monitors[0]), telefon `tap`/`long_press`/`swipe`/`type_text`;
  jonli oynada «🖱 Boshqarish» (bosish, 2 marta, o'ng/uzoq bosish, sudrash, g'ildirak, klaviatura to'g'ridan-to'g'ri, tugmalar Enter/Ctrl+C...).
  `/show {fayl_id|image_b64, matn, soniya}` — ekranga rasm (kompyuter: tkinter to'liq ekran, eng ustda; telefon: `TYPE_ACCESSIBILITY_OVERLAY`).
  `/power {amal: shutdown|restart|sleep|cancel|lock|wake}` — kompyuter agent `power`; telefon — `power_menu` (Android o'zi o'chirmaydi);
  `wake` — o'chiq kompyuterni Wake-on-LAN (MAC hello da, `kv conn:qurilma_mac`; paketni shu tarmoqdagi boshqa onlayn kompyuter yuboradi).
  Asboblarda `mouse`, `key`, `power` — xavfli (tasdiq), `show_image`, `yoqish`.
  **Masofadan yangilash** (`aqlon/yangilash.py`): workflow relizga `windows-versiya.txt`/`android-versiya.txt` ("1.<run>") yozadi,
  EXE ichida `mudir_versiya.py` (+`versiya.txt`) -> hello `versiya`. Kompyuter ulanganda va har 5 daq (`check_all`) eski bo'lsa o'zi yangilanadi
  (`kv conn:sozlama.avto_yangilash`, standart yoqiq; bir qurilmaga 15 daqiqada 1 urinish; yangi agent o'zi ham har 5 daq `auto_update_loop`): yangi agentda `self_update`, ESKI agentda
  `run_command` orqali %TEMP% ga .bat (Windows `curl.exe` bilan yuklab -> taskkill -> exe almashtiriladi -> `--yashirin` bilan qayta ishga tushadi; natija `yangilash.log`, 4 daq ichida qayta ulanmasa server o'qib `info.yangilash_xato` ga yozadi;
  config.json/kalit saqlanadi). Telefon — eski ilovaga har yangi versiyada bir marta `open_url` APK (`phone_check`); yangi ilova `Updater.kt` har 5 daq tekshiradi, PackageInstaller sessiyasi bilan yuklab o'rnatish oynasini chiqaradi (`REQUEST_INSTALL_PACKAGES`, `UpdateReceiver`). `POST /api/devices/{nom}/update`,
  `POST /api/devices-avto-yangilash {yoqiq}`, `/api/devices` da `versiya`, `eski`, `eng_yangi`. Testlarda `MUDIR_UPDATE_CHECK=0`.
  **Oflayn kuzatuv** (`aqlon/kuzatuv.py`, `qurilma_kuzatuv` jadvali, 14 kun): agent `kuzatuv_loop` har N daqiqada ekran (+kamera),
  faol oyna, harakatsizlik (GetLastInputInfo) ni `%LOCALAPPDATA%/MUDIR/kuzatuv/*.json` ga yozadi (300 MB gacha, internet shart emas),
  ulanganda `kuzatuv_sender` -> `{"type":"kuzatuv","items"}`. Sozlama `kv conn:kuzatuv {daqiqa, kamera}` -> ulanishda `config` xabari
  (agent config.json ga saqlaydi). `GET /api/kuzatuv?qurilma=&sana=`, `POST /api/kuzatuv/sozlama`. Qurilmalar → «🕒 Kuzatuv tarixi».
  Qurilmada "MUDIR, ..." ovozli buyruq -> `api.device_voice` (`hub.on_voice`). Asboblar: `kompyuter`, `telefon` (xavfli amallar,
  `sms_send`/`call` — tasdiq bilan), `qurilmalar`.
  **Doim ulangan**: MUDIR.exe o'rnatilganda Windows vazifasi «MUDIR nazorat» (har 5 daq `--yashirin`, `_single_instance` ikkinchi nusxani
  yopadi) — jarayon to'xtasa qayta ishga tushadi; yangilash .bat i uni vaqtincha o'chiradi. Uzilgach 3 s da qayta ulanadi.
  Har qurilmaning oxirgi uzilgan vaqti `kv qurilma_oxirgi` -> `/api/devices` `oxirgi`. `main._HideSecrets` — uvicorn logida
  `secret=/token=/key=` niqoblanadi (qurilma kaliti URL da keladi).
  Jonli oyna: 2 ta parallel kadr so'rovi (eskirgani tashlanadi), boshqaruvda standart «Tez» (720 px), oddiy strelka kursor;
  agent kadrga sichqoncha ko'rsatkichini chizadi (`_cursor_pos`/`_draw_cursor` — mss uni olmaydi).
  Ilovalar: `android/` (Kotlin, `uz.mudir.app`, `Cfg.DEFAULT_SERVER = https://aqlon.onrender.com`, Accessibility orqali ekranni
  boshqarish, `app/mudir.keystore` — doimiy imzo, `MUDIR_KEYSTORE_PASS` bilan almashtirish mumkin) va `pc_agent/mudir_app.py` +
  `mudir_agent.py` + `mudir_ovoz.py` (Windows EXE, tray) + `mudir_1c.py` (1C COM, KSB eksport, events — eski `aqlon_pc_agent.py` dan).
  EXE birinchi ochilganda yonidagi `config.json` (Sozlamalar → Ofis kompyuteri) ni oladi. `.github/workflows/mudir-ilovalar.yml`
  -> `mudir-latest` relizi (MUDIR.apk, MUDIR.exe); server `/o/mudir.apk`, `/o/mudir.exe`, `/o/windows.bat` (redirect/yuklash).
  PWA: «Qurilmalar» sahifasi — ulanganlar, ulash kodi, o'rnatish (APK/EXE/PWA `beforeinstallprompt`, iPhone ko'rsatmasi), avtomatlar.
- **Ofis asboblari (HAMROH'dan)**: `internet_qidir` (`qidiruv.py`, Gemini Google qidiruv -> zaxira DuckDuckGo/RSS), `chuqur_tadqiqot`
  (`tadqiqot.py`, Word hisobot), `fayl_tahlil` (`fayl_tahlil.py`, PDF/Word/Excel/PowerPoint to'liq, `media.full_text`, pypdf),
  `ob_havo` (`obhavo.py`, Open-Meteo, standart Namangan), `youtube`, `email` (`pochta.py`, Gmail IMAP/SMTP, yuborish — tasdiq bilan),
  `video_yasash`/`video_holati` (`videogen.py`, fal.ai yoki pullik Gemini Veo, tayyor video boshliq Telegramiga),
  `avtomat_qosh`/`avtomatlar`/`avtomat_ozgartir` (`avtomat.py`, `kv conn:avtomat`, `scheduler.avtomat_job` har daqiqa, natija Telegramga;
  `GET/POST /api/avtomat`, `PATCH /api/avtomat/{id}`), `hujjat_yasash` da `pptx` (taqdimot, `## Slayd` bilan).
  **AI va xizmat kalitlari** (`kalitlar.py`, `kv conn:kalitlar`, `GET/POST /api/kalitlar`, `/api/kalitlar/tiklash`): Gemini (+2-kalit), fal.ai,
  Gmail, Groq, Cerebras, GitHub Models, Mistral, OpenRouter, Anthropic, ElevenLabs, Hugging Face (`HF_TOKEN`), Windsor — Sozlamalarda qo'yiladi, `main.py` da `kalitlar.load()`; ilova kalitni
  telefonda ham saqlaydi va server tozalansa qayta yuboradi. **Akkaunt** (`account.py`): email + parol (PBKDF2), har qurilmaga
  `hs_…` sessiya; `POST /api/login {email,password}`, `GET/POST /api/account`, `DELETE /api/account/session/{id}`; `api.auth` ikkalasini qabul qiladi.
- **Boshqaruv (boshliq javoblari asosida, dekabr 2026)** — PWA «Moliya va nazorat» sahifasi + 21 asbob (`agent/tools_biznes.py`):
  `moliya.py` — pul nazorati: ta'minotchilar (`suppliers`, `supplier_txn`: xarid/tolov, FIFO bilan qarz, limit %, muddati o'tgan,
  keyingi to'lov), xarajatlar (`expenses`), `report()` sof foyda/kassa/nasiya/pul oqimi, `forecast()` 30 kun, `savings()`,
  `check_alerts()` (alerts.py `check_money` — limitga yaqin/oshgan, to'lov muddati, haridor limitdan oshgan).
  `mijozlar.py` — haridor toifalari: to'lov intizomi (vaqtida/qarzdor/muddati o'tgan/limitdan oshgan/umidsiz), ABC aylanma
  (90 kun), bo'lim, ulgurji/chakana; nasiya muddati = oxirgi to'lovdan keyingi eng eski to'lanmagan savdo + `nasiya_kun`.
  `nasiya.py` — haridorlarga nasiya SMS boshliq telefonidagi Android ilova orqali (`sms_send`), rejim ochiq/tasdiq/avto,
  har 3 kunda 1 martadan ko'p emas, `sms_log`; `scheduler.nasiya_job` 10:30. `nazorat.py` — xodimga ertalabki reja (08:40, botga),
  `employee_day` (kim nima qildi: davomat, `task_log`, savdo, guruh), murojaatlar (`requests`: taklif/shikoyat/ruxsat/ta'til —
  bot tugmalari «✉️ Rahbarga murojaat», «🏖 Ruxsat so'rash»; boshliq Telegram inline yoki ilovada javob beradi), maosh
  (`kv conn:maosh`, taxminiy). Vazifa bajarilganda bot dalil (rasm/video/hujjat) so'raydi, /skip — boshliqqa «dalilsiz».
  `biznes.py` (`kv conn:biznes`) — `ai_pauza` (MUDIR o'zicha hech narsa yubormaydi), nasiya sozlamalari, `xodim_reja`, `limit_foiz`.
  `GET /api/harakatlar` — audit tarixi. Dushanba 09:15 `weekly_insights` — biznes tahlili va takliflar. Prompt: uz/ru/en,
  muhim qarorda 2–3 variant.
  **Xodimni botga ulash** (Xodimlar sahifasi): telefon, Telegram ID (`PATCH /api/employees/{id}`) yoki shaxsiy havola
  `t.me/<bot>?start=x<h+HODIM ID yoki id>_<hmac(kalit+ism)>` (`ops.employee_invite`/`bind_employee`, `GET /api/employees/{id}/taklif`) —
  baza tozalanib ID lar surilsa ham faqat o'z egasiga ulaydi, ism mos kelmasa rad etadi va raqam so'raydi. `main.py`: scheduler
  tiklashdan keyin ishga tushadi; `doimiy` xodimlar jadvali band bo'lsa telefon/Telegram ni HODIM ID bo'yicha qaytaradi.
  **Raqam bo'yicha**: botda «📱 Raqamni yuborish» -> `ops.bind_by_phone` (har raqamning oxirgi 9 ta raqami, bir kartada bir nechta
  raqam bo'lishi mumkin; faqat o'z kontakti). Topilmasa — `kv tg_kutish` + boshliqqa xabar; ilovada shu raqam kiritilishi bilan
  (`PATCH/POST /api/employees` -> `ops.bind_pending`) darhol ulanadi va botda kutib olinadi. `GET /api/employees` da `kutayotganlar`.
  Bir raqam ikki faol xodimga yozilmaydi.
  **Doimiy jadvallar** (`doimiy.py`): Render diski vaqtinchalik — xodimlar, vazifalar, buyruqlar, eslatmalar, xotira, ta'minotchilar,
  xarajatlar, murojaatlar, SMS, suhbat har 2 daqiqada bitta siqilgan to'plam `kv conn:jadval0..3` -> vault (ombor: kalit
  `[a-z0-9_-]`, ≤64 KB, ≤20 kalit); ishga tushishda bo'sh jadval tiklanadi.
- **Mening ovozim** (`aqlon/ovozim.py`, Sozlamalar → «🎙 Mening ovozim»): boshliq namunani yozadi/yuklaydi -> eng toza 18 s
  OGG/Opus 16k (`kv conn:ovozim` `ref`, ≈40 KB, doimiy omborda). `voice.tts` har javobni Hugging Face'dagi ochiq, tekin Gradio
  xizmatlari orqali boshliq ovoziga o'giradi (server tomonda — hamma qurilmada bir xil): `Plachta/Seed-VC` (ZeroGPU; `HF_TOKEN` kalit
  bo'lsa boshliq akkauntining tekin GPU kvotasi) (boshqa nusxalar — `Uniaff/Seed-VC` 404, `Chuatury/OpenVoice` xato bergani uchun ro'yxatdan olindi; sinovda 5–6 s). `/gradio_api/info` dan 2 audio parametrli eng
  qisqa usul tanlanadi (yorliqda Reference -> namuna), upload -> call -> SSE -> fayl. Jami ≤45 s, band xizmat 3 daq (kvota 30 daq) dam,
  hammasi band bo'lsa asl ovoz. `AQLON_OVOZ_SPACES` — ro'yxat, `AQLON_OVOZ_SELFTEST=1` — ishga tushganda log sinovi.
  `GET/POST/PATCH {yoqiq}/DELETE /api/ovozim`, `POST /api/ovozim/sinov` -> `{audio_b64, soniya, xizmat}`; `device_voice` javobida `ovozim: true`.
  (O'z Docker Space'imiz HF da PRO talab qiladi — shuning uchun ochiq xizmatlar.)
- **CCTV (Seetong / DVR / NVR)** (`aqlon/cctv.py` + `pc_agent/mudir_cctv.py`): Seetong bulut ilovasi API bermaydi, shuning uchun DVR
  bilan bitta tarmoqdagi ofis kompyuteri agenti lokal RTSP/ONVIF orqali ulanadi. Sozlama `kv conn:cctv` (ip, port, login, kanallar,
  `nomlar {"1":"Kassa"}`, `oraliq` s, `hajm_gb`, `url`/`ijro_url` shablonlari, `qurilma`) — **parol serverda saqlanmaydi**, faqat
  `config` xabarida agentga (agent config.json `cctv`; parolsiz kelsa eskisini saqlaydi). Agent: `cctv_scan` (WS-Discovery + port skan),
  `cctv_test` (ONVIF GetProfiles/GetStreamUri, bo'lmasa ma'lum RTSP yo'llari — Seetong `/mpeg4`, XMeye, Hikvision, Dahua...; ishlagani `uris`),
  `cctv_snapshot`, `cctv_frames` (arxivdan; bo'lmasa `ijro_url` {ch}{start}{end} shabloni bilan DVR dan), arxiv — har `oraliq` s da
  har kameradan 640 px kadr `%LOCALAPPDATA%/MUDIR/cctv/<kanal>/<YYYYMMDD>/<HHMMSS>.jpg` (hajm chegarasida eski kunlar o'chadi).
  `GET/POST /api/cctv`, `/api/cctv/scan|test|snapshot|kadrlar`; asbob `cctv` (kameralar|rasm|kadrlar|holat): kamera aytilmasa va
  bir nechta bo'lsa `qaysi_kamera` qaytadi — agent so'raydi; kadrlar = N rasm + timelapse MP4 (`ekran.encode_mp4`), `_deliver` bilan.
  Ilova: Sozlamalar → Ulanishlar markazi → «📹 CCTV kameralar». EXE: `--hidden-import mudir_cctv`, selftest cv2 FFMPEG backend.
  **Jonli kuzatish**: agent har kamera uchun RTSP oqimini fon o'quvchisida ochiq ushlaydi (eng so'nggi kadr darhol; 30 s so'rovsiz
  yopiladi; ochilmasa 20 s qayta urinmaydi), jonli panelga yengil «sub» oqim (ONVIF eng kichik profil yoki `/mpeg4cif`, `…02`,
  `subtype=1` …; ishlamasa `sub_yoq` -> asosiy), rasm/video — asosiy oqim. Agent amallari `cctv_live`, `cctv_grid` (hamma kamera
  bitta so'rovda), `cctv_record` (sekund 3–120, 8 kadr/s -> server `encode_mp4`), `cctv_off`. Agent buyruqlarni parallel bajaradi
  (`_run_call` task). `POST /api/cctv/live|grid|record|off`; asbob `cctv` amallari `hammasi`, `video` ham.
  Ilova: Qurilmalar → «📹 Kuzatuv kameralari» — hammasi bitta ekranda (`cctvGrid`), bosilsa katta jonli (`cctvOne`), 📸/🎥/🎞 Arxiv.
  **Alohida IP kameralar** (Seetong: har kamera o'z IP sida, ONVIF bitta profil): agent `_other_cameras` tarmoqdan topib 2..N kanallarga
  biriktiradi (`kamera_ip`); topilmagan kanalni jonli panelda fonda o'zi qidiradi (`_auto_find`, 10 daq bir marta). DVR boshida bo'sh kadr
  beradi — o'qish 8–12 s kutadi. Sahifa: «Kameralar (jonli)» (`pKameralar`, ochilishi bilan jonli).
  **Internet orqali (kompyutersiz)**: routerda har kameraning HTTP porti ochiladi; `kv conn:cctv.tashqi {host, portlar, login, parol, yollar, ichki}`
  (bu rejim uchun parol serverda — shifrlangan omborda). Agent `cctv_snapinfo` ONVIF GetSnapshotUri/`snapshot.cgi` yo'llarini topadi.
  Server `_direct` (httpx Digest/Basic JPEG): kompyuter o'chiq yoki xato bersa live/grid/snapshot/record (~2 kadr/s) shu yo'l bilan;
  arxiv faqat kompyuterda. `POST /api/cctv/tashqi`; Sozlamalar → CCTV → «🌍 Internet orqali ko'rish». `kv ofis_ip` — kompyuter ulangan tashqi IP.
- **CCTV ovoz va yozuvlar** (agent o'z RTSP mijozi `_Rtsp`: Digest/Basic, interleaved TCP): `talk` — ONVIF backchannel
  (`Require: www.onvif.org/ver20/backchannel`, SDP `a=sendonly` audio, G.711 PCMU/PCMA `_lin2ulaw/_lin2alaw` = audioop bilan bir xil);
  server `cctv.talk` matn -> `voice.tts` -> ffmpeg 8 kHz s16le -> `cctv_gapir`. `recordings` — ONVIF GetServices/GetRecordings/
  GetRecordingSummary (registrator HDD yoki kamera xotira kartasi), `replay` — GetReplayUri + `Require: onvif-replay`,
  `Range: clock=UTC`, `Rate-Control: no`, RTP H.264/H.265 -> Annex-B fayl -> cv2. `cctv.frames(video=True)` avval `replay_video`,
  bo'lmasa MUDIR arxivi (`izoh`). Asbob `cctv` amallari `gapir`, `yozuvlar`; `POST /api/cctv/gapir`, `GET /api/cctv/yozuvlar`; kamera oynasida 🔊.
- **Atrofdagi qurilmalar** (`aqlon/tarmoq.py` + agent `mudir_cctv.nearby`, amal `tarmoq_qurilmalar`): ofis kompyuteri o'z /24 tarmog'ini
  port skan (`SCAN_PORTS`) + ARP (`arp -a`, MAC -> `OUI` ishlab chiqaruvchi) + SSDP/UPnP + WS-Discovery bilan ko'radi, nomi (rDNS), turi
  (`_guess`: router/kamera/registrator/printer/kompyuter/telefon…) va `netsh wlan` dan atrofdagi Wi-Fi (SSID, signal, kanal). Faqat o'qiydi.
  `GET /api/tarmoq` (oxirgi natija, `kv tarmoq_oxirgi`), `POST /api/tarmoq/skan`; `kv tarmoq_tanish` — yangi qurilmaga «yangi» belgisi.
  Sozlamalar → «📡 Atrofdagi qurilmalar». CCTV: takror kameralar `_dedupe`, registrator kanallari `_dvr_channels` (ONVIF/XMeye, bir nechta parol).
- **Elchi (savdo agentlari, SFA)** (`integrations/elchi.py`, `connections.APPS['elchi']`): Elchi boshliq paneli → «🤖 MUDIR ga ulash» →
  kalit `elchi_<43>` (Elchi'da faqat SHA-256 xeshi `settings.mudirkey`) → MUDIR «API kalitlar». Elchi Agent API (faqat o'qish):
  `GET /api/agent/info`, `GET /api/agent/data?days=N` (agentlar+joylashuv, do'konlar, tashriflar, zakazlar). `elchi.analyze(kunlar, agent, qism)`
  — agentlar samaradorligi, zakazlar/mahsulotlar/brendlar, raqobatchilar, shikoyatlar, qarzdorlar, borilmagan do'konlar, joylashuv. Asbob `elchi`.
  Kod: `elchi/server/api.js` (`agentApi`, `/api/mudirkey`), joylash: `python3 elchi/server/build.py && cd elchi/server && npx wrangler deploy`.
- `server/aqlon/pc_hub.py` — PC agent WebSocket markazi (`last_seen`); `events.py` — 1C hodisalari -> omborchiga avto-vazifa.
- `server/aqlon/analytics/forecast.py` — savdo prognozi (28 kunlik daraja × hafta kuni × trend) va buyurtma tavsiyasi.
- `server/aqlon/alerts.py` — darhol ogohlantirishlar (savdo tushishi/oshishi, zarar, chegirma, tungi hujjat, manfiy qoldiq,
  kredit limiti, PC uzilishi); `alerts_log` jadvali takrorlanishni oldini oladi.
- `server/aqlon/group_insights.py` — ishchilar guruhi xabarlari (180 kun saqlanadi, `doimiy` omborda 2500 tagacha) va haftalik xulosa.
  `worker_bot.group_watch` (`dp.message.outer_middleware`) guruhdagi har xabarni (matn, izohli rasm/video/fayl -> `[rasm] ...`; forum mavzusi -> `#Nom: ...`, nomlar `kv tg_mavzular`)
  yozadi; guruh ulanmagan va havola yo'q bo'lsa birinchi guruh o'zi ulanadi (`tg_conn.bind_first_group`); supergroup'ga aylansa
  (`migrate_to_chat_id`) ID va xabarlar ko'chadi (`tg_conn.migrate`). Privacy yoqiq va bot admin bo'lmasa Telegram oddiy xabarni
  yubormaydi — `tg_conn.group_access` (getMe `can_read_all_group_messages` + getChatMember) tekshiradi, `/ulash` javobi va
  Sozlamalar (`guruh_oqiydi`, `guruh_maslahat`) ogohlantiradi. `allowed_updates` aniq ro'yxat (message, chat_member ...).
  Fayl ichi (`aqlon/guruh_media.py`): rasm -> Gemini tavsif/OCR, ovoz -> `voice.stt`, video -> gap + nima ko'rsatilgan, hujjat -> matn;
  fonda (`worker_bot._log_media`), yozuvga `— mazmuni: …`; ≤19 MB, kuniga 400 ta (`kv guruh_media_kun`).
  Eski yozishmalar (Telegram botga tarix bermaydi): Telegram Desktop eksporti (`result.json` yoki media bilan ZIP) ->
  `POST /api/guruh/import` (`group_insights.import_export`: forum mavzulari `topic_created` + `reply_to_message_id` zanjiri,
  takrorsiz; 80 tagacha rasm/ovoz ichi `analyze_imported` fonda); Sozlamalar → Telegram → «📥 Eski yozishmalarni yuklash».
  **Akkaunt orqali arxiv** (`aqlon/tg_user.py`, Telethon/MTProto, faqat o'qiydi): boshliq my.telegram.org dan `api_id`/`api_hash` +
  telefon -> `POST /api/tg-user/start` (kod Telegramga) -> `POST /api/tg-user/code {code, password}` (2 bosqichli parol bo'lsa);
  `StringSession` `kv conn:tg_user` da (doimiy omborda shifrlangan, tashqariga chiqmaydi; `GET /api/tg-user` faqat holat).
  `sync()` ulangan guruhni topadi, forum mavzulari (`messages.GetForumTopicsRequest`, General = 1), 180 kungacha butun tarix,
  botlar o'tkaziladi, bot jonli yozgan nusxa bilan takrorlanmaydi (muallif+matn, ±3 daq), fayl ichi (`_analyze`, birinchi safar 200 tagacha);
  keyingi safar `last_id` dan keyingilari; bir o'qishda 20 000 tagacha, chegaraga yetsa qolgan eskilari keyingi safar (`eski`), baza tozalansa qayta o'qiladi (`bazada`). `scheduler` har 30 daq `auto_sync`; `weekly_digest`/`guruh_tahlili` oldidan `fresh()`.
  `POST /api/tg-user/sync {kunlar}`, `DELETE /api/tg-user` (Telegramdan log_out). Sozlamalar → Telegram → «👤 Telegram akkaunt orqali arxiv».
- `server/aqlon/backup.py` — kunlik SQLite zaxira (gzip, 14 ta), shanba kuni boshliq Telegramiga.
- Uzoq muddatli xotira: `knowledge` jadvali, `eslab_qol`/`unut` asboblari; system promptga qo'shiladi
  (ishchilarga faqat `qoida` kategoriyasi). AI xarajati: `ai_usage` jadvali, kunlik limit `AQLON_DAILY_BUDGET_USD`.
- **AI kuzatuvi**: har bir savol `agent_traces` jadvaliga yoziladi — qadamlar, har asbobning vaqti va ok/xato,
  tokenlar (kesh o'qish/yozish alohida), narx, holat (`ok|xato|limit|qadam_kop`). `core.traces()`, `core.trace_stats()`.
- **Prompt kesh**: tizim prompti va asboblar `cache_control` bilan yuboriladi (`_cached_system`, `_cached_tools`);
  narx hisobida kesh o'qish 0.1x, yozish 1.25x.
- **Tashqi zaxira**: `offsite.py` — S3-mos saqlash (Cloudflare R2/AWS S3/B2), qo'shimcha kutubxonasiz SigV4.
  `backup.daily_backup()` (23:30) lokal nusxa + `BACKUP_S3_*` sozlangan bo'lsa tashqariga; 3 urinishdan keyin boshliqqa xabar.
- **Baholash (eval)**: `server/evals/cases.json` (20 savol) + `python -m evals.run` (haqiqiy model, pilot majburan yoqiladi,
  eval tarixi tozalanadi). Natija `kv.last_eval` va `/api/evals`. Prompt yoki asboblarni o'zgartirgandan keyin ishga tushiring.
- **Pilot rejimi** (`AQLON_PILOT_MODE=true`, standart): vazifa, buyruq, xabar, post yuborilmaydi — `ops.pilot_blocked()`
  nima yuborilishini qaytaradi. `onec.reconcile()` / `solishtirish_1c` 1C bilan kunlik summani solishtiradi.
- `server/tests/` — pytest (170 test): `cd server && python -m pytest`.
- `server/aqlon/api.py` — REST API (Bearer `AQLON_BOSS_TOKEN`), `/ws/pc`, `/` -> `app/index.html`.
- **Jonli yuz** (bosh va chat sahifasi tepasida): zarrachali robot-odam yuzi — `app/face_data.js` (zarrachalar, manba
  `brand/face/make_face_particles.py`) + `app/face_portrait.js` (`FacePortrait(canvas)`, `setState(idle|thinking|speaking|listening)`,
  `setMouth(fn)`). Og'iz haqiqiy ovozdan ochiladi: viseme chastotalardan aniqlanadi (usul: github.com/Amoner/lipsync-engine, MIT),
  ovoz tahlili bo'lmasa tasodifiy bo'g'in. Ko'z pirpiraydi, atrofdagi halqa, nur va zarrachalar ovozga mos harakatlanadi (`--amp`).
  `icons/avatar.webp` — eski surat-avatar, endi ishlatilmaydi.
  Ovoz: `voice.tts()` — ElevenLabs (kalit bo'lsa) -> Edge o'zbek neyron ovozi `uz-UZ-SardorNeural` (kalitsiz, `AQLON_EDGE_TTS`,
  `EDGE_TTS_VOICE`) -> brauzerdagi faqat o'zbek ovozi. `POST /api/tts {text, human}` -> `{audio_b64}` (ilova chatda avval matnni ko'rsatadi, ovozni keyin shu yerdan oladi); `/api/status` da `tts`.
  **Talaffuz** (`speech_uz.normalize`, `clean_for_speech` ichida): raqam/sana/vaqt/foiz/valyuta/qisqartma -> o'zbekcha so'z
  (`0`->nol, `mln`->million, `12,4`->o'n ikki butun o'ndan to'rt, `2026-12-04`->...yil to'rtinchi dekabr, `4-dekabr`->to'rtinchi,
  `10–20`->o'ndan yigirmagacha, `$`->dollar, telefon guruhlab). `/api/chat` va `/api/voice` javobida `speech` — brauzer ovozi uchun.
  **Jonli nutq** (`speech_uz.humanize`, faqat suhbat javoblarida `voice.tts(..., human=True)`): ba'zan boshida "Hmm/Xo'sh/Aa",
  uzun javob o'rtasida bir marta "aa...", `;`/`:` -> pauza; Edge'da gaplar ~220 belgilik bo'laklarga bo'linib, har biri biroz boshqa
  tezlik/ohangda (savol — balandroq, oxiri sekinroq) o'qiladi va MP3 ulanadi. Eslatmalar va `/api/tts` — oddiy rejim.
- **Aniqlik**: `BOSS_PROMPT` dagi «Aniqlik» bo'limi (kompaniya faktlari faqat shu savoldagi asbobdan, eski raqamni qayta ishlatmaslik,
  asbob xatosini ochiq aytish, umumiy bilimda "aniq bilmayman", ovozdan xato tanilgan ismni aniqlashtirish); demo rejimda `DEMO_NOTE`;
  hafta kuni o'zbekcha; `llm.TEMPERATURE=0.4`.
- **Javob tozaligi va tezlik**: `core.clean_answer` javobdan ichki eslatma/asbob nomlarini olib tashlaydi (tarixga asbob nomi yozilmaydi — model takrorlardi; "tekshirib ko'raman" deb to'xtasa bir marta undaladi),
  ilova ham asbob nomlarini ko'rsatmaydi. Boshliq aniq buyursa (`core.explicit_command`: yubor/joyla/vazifa ber/ha ...) asbobga
  `tasdiqlandi=true` o'zi qo'yiladi — qayta tasdiq so'ralmaydi (`kompyuter`/`telefon` bundan mustasno; pilot rejimi baribir to'xtatadi).
  Gemini'ga `reasoning_effort=low` (qo'llamasa olib tashlanadi). Ilova `md()`: havola bosiladi, rasm/mp4/YouTube ko'rinadi;
  ofis kartasida fayllar va tasdiq kartalari (`pendingCards`). Zoom: `touch-action: pan-x pan-y`, Ctrl+g'ildirak/klavisha bloklangan.
- **Rasmlar** (`media.py`, `uploads` jadvali, fayllar bazaning yonidagi `uploads/` da): boshliq ilovada 📎 bilan rasm
  biriktiradi (`POST /api/upload`) -> `/api/chat {images:[id]}` -> agent rasmni ko'radi (vision) va `xodimga_xabar` /
  `telegram_post` / `boshliqqa_yuborish` ga `rasm` (ID) bilan yuboradi. Kompyuter ekran rasmi ham avtomatik saqlanadi (`rasm_id`).
  `xodimga_xabar` bir nechta xodim (vergul) yoki `hammaga` (tasdiq bilan) qabul qiladi; `ovozli: true` — matn `voice.tts` (boshliq ovozi bo'lsa o'shanda) -> OGG -> botdan «ovozli xabar» (boshliq «qo'ng'iroq qil / aytib qo'y» desa; Telegram bot qo'ng'iroq qila olmaydi).
- **Shaxsiy yordamchi**: `eslatma_qoy` / `eslatmalar` / `eslatmani_ochir` (`reminders` jadvali, `scheduler.reminders_job` har daqiqa —
  boshliq Telegramiga + `alerts_log` `rem:ID`; ilova ochiq bo'lsa avatar ovoz bilan aytadi). `valyuta_kurslari` — cbu.uz (kalitsiz, 1 soat kesh).
- **Uzluksiz suhbat** (ilovada tugma): javob ovozi tugagach mikrofon o'zi yoqiladi, gap tugab 1,5 s jimlikda o'zi yuboradi.
  Ovoz yumshoq: `EDGE_TTS_RATE=-6%`, `EDGE_TTS_PITCH=-2Hz`; ElevenLabs `voice_settings` (stability 0.7).
- **MUDIR ofisi** (`app/office.js`, pastki paneldagi «Ofis»): savolga qarab izometrik AI-xodim (Buxgalter, Kadrlar, Maslahatchi,
  Boshqaruvchi) kompyuter, arxiv, kitob javoni, statistika doskasi, ombor yoki Hodim terminaliga boradi (asbob nomi -> joy, `hodim_*` ->
  Kadrlar + terminal); javobni zarrachali yuz ovoz bilan aytadi. Ofisda matn, ovoz, rasm va hujjat (PDF/Word/Excel/CSV/TXT, `media.py`).
  Pastki panel markazida — mikrofon (ovozli suhbat). PWA ikonkalari: `icons/mudir-*.png` (bosh belgisi).
- `pc_agent/` — Windows: yangi `mudir_app.py`/`mudir_agent.py` (EXE) va eski ofis agenti `aqlon_pc_agent.py` (`config.json`, `install.bat`).
- `app/index.html` — boshliq PWA (bitta fayl, tashqi kutubxonasiz): 12 sahifa (+ «Moliya va nazorat») — bosh, chat (+ovoz; server ovozi bo'lmasa
  brauzer nutq tanishi), xodimlar, vazifalar+buyruqlar, hisobotlar (+CSV), prognoz va buyurtma, ijtimoiy, ogohlantirishlar,
  xotira, kompyuter, sozlamalar/holat (xarajat, kuzatuv, zaxira, 1C solishtirish). Chat `kutilmoqda` kartalari: tasdiq / pilot.
- `brand/mudir/` — TASDIQLANGAN yakuniy logo ("MUDIR" yozuvi, "I" — yoqish belgisi tayoqchasi kabi oq yonadi; bosh + piksel
  belgisi o'zgarmagan). `brand/README.md` da qaysi fayl qayerga ekani yozilgan. `brand/final/` — eski AQLon varianti; v1_eski, v2, v3 — eski.
- `docs/1C_kengaytma.bsl` — 1C kengaytmasi (Реализация o'tkazilganda JSON yozadi).

## API (barchasi `Authorization: Bearer <token>`)
`POST /api/login {token}` · `GET /api/status` · `GET /api/dashboard` · `POST /api/chat {text,session,speak}` ·
`POST /api/voice (multipart file) ?speak=true` -> `{transcript,text,audio_b64}` ·
`GET /api/reports/{sales|stock|debts|audit|attendance|kpi|social}?period=` ·
`GET/POST /api/tasks` · `PATCH /api/tasks/{id}` · `GET/POST /api/employees` · `GET/POST /api/directives` ·
`POST /api/sync` · `POST /api/pc/{action}` (screenshot, system_info, open_app ...) ·
`GET /api/forecast?days=` · `GET /api/reorder?category=&limit=&lead_days=&safety_days=` · `GET/POST /api/knowledge` ·
`DELETE /api/knowledge/{id}` · `GET /api/alerts` · `GET /api/usage` (+`kuzatuv_7_kun`, `oxirgi_baholash`) ·
`GET /api/traces?limit=&session=&status=` -> `{izlar, xulosa_7_kun}` · `GET /api/evals` ·
`POST /api/reconcile?date=` · `POST /api/backup` -> `{file, offsite}`. `/api/status` da `last_offsite_backup`.
Login/auth: 10 daqiqada 5 ta noto'g'ri urinishdan keyin 429.
Davrlar: `bugun, kecha, hafta, otgan_hafta, oy, otgan_oy, 7kun, 30kun, yil`.
JSON kalitlari o'zbekcha (`jami`, `kunlik`, `muammolar`, `xodimlar` ...) — `reports.py` dan aniq shaklini ko'ring.

## Ishga tushirish va tekshirish
```bash
cd server && pip install -r requirements.txt && cp .env.example .env
PYTHONPATH=. python main.py          # http://localhost:8080 , demo rejimda o'zi ishlaydi
```
Tez test: `PYTHONPATH=. python -c "from aqlon import demo_data; from aqlon.analytics import reports as r; demo_data.seed(True); print(r.dashboard()['bugun'])"`

## Qoidalar
- 1C ga hech qachon yozilmaydi — faqat o'qish (COM so'rovlarda УДАЛИТЬ/ЗАПИСАТЬ bloklangan).
- Telegram kanalga post, hammaga buyruq, PC da xavfli amal — faqat boshliq tasdig'idan keyin.
- Ishchi rejimida agent tannarx, foyda va boshqa xodimlar haqida ma'lumot bermaydi.
- Maxfiy kalitlar faqat `.env` da; `.env` ni git ga qo'shmang.
- Dizayn: to'q ko'k-qora fon `#05081a`, ko'k gradient `#93c5fd → #2563eb` (logo yozuvi), `#38bdf8 → #1e40af` (bosh belgisi),
  to'q chet `#040a1c`. Urg'u: yoqish belgisi (⏻) — oq tayoqcha yengil nur bilan yonadi; bu motivni UI da ishlating
  (MUDIR mikrofon tugmasi, "agent yoqilgan" holati). Shrift: **Sora** (`app/fonts/*.woff2`), zaxira Inter/system-ui.
  Glassmorphism kartalar (namuna: foydalanuvchi bergan neon dashboard skrinshoti).
  Logolar `app/icons/`: UI da shaffof variantlar — `logo-transparent.svg`, `logo-horizontal-transparent.svg` (fonsiz, quti ko.rinmaydi); `logo.svg` (to'q, vertikal), `logo-light.svg`, `logo-horizontal.svg`, `logo-horizontal-light.svg`,
  `wordmark.svg`, `icon.svg`, `icon-192/512.png`, `apple-touch-icon.png`, `favicon-32.png`. Logoni qayta chizmang.
