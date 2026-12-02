# UZB Map — davom ettirish uchun qo'llanma (yangi sessiya uchun)

Bu fayl yangi Claude sessiyasi (Cowork, Claude Code va h.k.) loyihani noldan emas, shu joydan davom ettirishi uchun.

## Loyiha nima
O'zbekiston uchun xarita ilovasi (PWA), mahalliylar va turistlar uchun. Butunlay statik: `uzbmap/` papkasi, server shart emas.
Birga serverida `/uzbmap/` manzilida ochiladi (`server.js` ichida `app.use('/uzbmap', express.static(...))`).

- GitHub: `coresani5-cloud/Birga`, branch: `claude/adoring-lamport-1gwpe9` (hali `main`ga qo'shilmagan)
- Lokal sinash: `cd uzbmap && python3 -m http.server 8765` → http://localhost:8765/

## Fayllar
| Fayl | Vazifasi |
|---|---|
| `index.html` | Tuzilma: chap panel (`#rail`), pastki panel (`#nav`), "Yordam" tugmasi, ko'rinishlar: `home`, `mapview`, `sites`, `tr` (tarjimon), `plan` (reja), `profile`, `saved` |
| `styles.css` | Dizayn (referens: Bali sayohat ilovasi → o'zbekona: teal ranglar, glass kartalar, o'zbek rozetka naqshi `--orn`, yog'och taxtacha `.sign`) |
| `app.js` | Butun mantiq (bitta IIFE): til, shahar/viloyat, bosh sahifa, xarita, qidiruv, yo'nalish, avtobus (o'tish bilan), taksi, shaharlararo, tarjimon, audio gid, reja, profil |
| `offline.js` | Internetsiz xarita: Overpass'dan hudud yuklash → IndexedDB, o'z vektor xaritasi (canvas GridLayer), A* yo'l topish, oflayn qidiruv, uy raqamlari |
| `data.js` | Qo'lda tekshirilgan ma'lumot: 21 shahar, 14 viloyat (fon rasmlari qidiruvlari), 38 obida, taksi qisqa raqamlari (manbasi bilan, `v:false` = tasdiqlanmagan), SOS raqamlari, Toshkent yo'l haqi, chipta saytlari, aeroport IATA |
| `i18n.js` | 11 til (uz, en, ru, zh, es, ar, hi, fr, de, tr, ja) — kalitlar bir necha blokda (K, K2…K5), `PHRASES` — tarjimon iboralari |
| `sw.js` | Service worker: ilova qobig'i + xarita plitkalari keshi |

## Ma'lumot manbalari (o'zgartirmang, ishonchli va bepul)
OpenStreetMap (Overpass, Nominatim), OSRM, Wikipedia/Wikimedia (rasm + matn), Open-Meteo, CARTO, Esri, MyMemory (tarjima), Natural Earth (`world-atlas`, chegara).

## Qabul qilingan qarorlar
- Pinterest va boshqa saytlardagi mualliflik rasmlari ishlatilmaydi — faqat Wikimedia (erkin litsenziya).
- Taksi raqamlari: faqat manbasi borlari; eski/bitta manbadagilar "tasdiqlanmagan" belgisi bilan.
- Poyezd/avtobus jadvali o'ylab topilmaydi — rasmiy saytlarga havola (eticket.railway.uz, avtoticket.uz, uzairways.com).
- Real vaqt avtobus kuzatuvi uchun ochiq API topilmadi → Yandex Xaritalar havolasi.

## Orqa fon (v4, 2026-11-29)
- Butun ilova foni (`#heroBg`, body darajasida) — tanlangan shahar fotolari; joylashuv yoki shahar almashganda o'zgaradi, har 10 soniyada aylanadi. Xaritada yashirin, boshqa sahifalarda xira shisha (`.herobg::before`) ostida.
- Manba: Wikimedia Commons API (`app.js` → `commons()`, `cityPhotos()`), 1920/1280 px thumb, muallif + litsenziya `#heroCap`da.
- `data.js` → `bg`: har shahar uchun qo'lda ko'rib tanlangan fayllar (`f`), qo'shimcha kategoriyalar (`c`), `same` — boshqa shahar ro'yxati. Barcha 21 shahar jonli API'da tekshirilgan (2026-11-29).
- Oddiy matnli Commons qidiruvi ishlatilmaydi — keraksiz rasmlar (yuk mashinasi, qo'ziqorin, boshqa davlatlar) qaytarardi.
- Kesh: `localStorage` `uzm_bg3` (7 kun), SW `uzbmap-img` (thumb/upload.wikimedia.org, oxirgi 60 ta).
- AI fon: Higgsfield'da 0,78 kredit; Canva AI ishladi, lekin bu muhitga faqat 150 px nusxa keladi (tarmoq cheklovi) — foydalanuvchi haqiqiy fotolarni tanladi.

## Holat
- Hamma funksiya ishlaydi, lekin faqat soxta (mock) API javoblari bilan sinalgan (Playwright). Jonli internetda hali tekshirilmagan.
- Higgsfield (AI rasm): hisobda kredit yetmagan (≈0,78) — viloyat fonlarini AI bilan chizish kutilmoqda.

## Keyingi qadamlar (foydalanuvchi so'rasa)
1. Jonli internetda sinab ko'rish: rasmlar, Overpass, OSRM, tarjima ishlashini tekshirish.
2. Kredit bo'lsa — 14 viloyat uchun AI fon rasmlari (`data.js` → `regions[].hero` o'rniga yoki qo'shimcha).
3. Yetishmayotgan taksi raqamlari: Nukus, Qarshi, Termiz, Jizzax, Navoiy, Guliston.
4. `main`ga Pull Request va joylash (Render / GitHub Pages).

## Holat — 2026-12-02 (vaqtincha to'xtatildi)
Oxirgi commit: 4183b5a (shoxcha `claude/adoring-lamport-1gwpe9`). Shu sessiyada qilinganlar:
- 3D xarita (`map3d.js`, MapLibre 4.7.1): relyef (AWS Terrarium), 3D binolar (OpenFreeMap), Esri sun'iy yo'ldosh. Ilova ichki narsalariga `window.UZ` ko'prigi orqali ulanadi (app.js IIFE ichida).
- Sun'iy yo'ldosh: `SatLayer` — Esri "rasm yo'q" plitkalari o'rniga eng aniq mavjud darajani oladi va undan ortiq yaqinlashtirmaydi (`satMax` xabari).
- Qatlamlar menyusi: faqat Sun'iy yo'ldosh (globe3d.png) va 3D (compass3d.png) — Fluent Emoji, MIT. Asosiy xarita doim `osm` (Batafsil); internetsiz Esri (voyager) ko'rsatiladi.
- Yo'nalish turlari: MDI ikonkalar rangli doirada.
- Mahalla bo'limi olib tashlandi; mahalla nomlari xaritada (`mhlUpdate`, LS `mhl`, 7 kun).
- Overpass: navbat (`OVQ`, ustuvorlik bilan), faqat overpass-api.de va maps.mail.ru (qolganlari CORS bermaydi).

## Keyingi ish (foydalanuvchi tanlagan)
- Poyezd (chipta.railway.uz) va Uzbekistan Airways: "jonli qidiruv + rasmiy to'lov". Saytlar CORS bilan bloklaydi → kichik proksi server kerak (masalan, Cloudflare Worker). Ilovada reys/vaqt/narx/bo'sh joy, oxirgi "Sotib olish" qadami rasmiy saytda.
- 3D yaqinlashish tuzatishini (maxZoom 18.5) telefonda tekshirish.
