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

## Holat
- Hamma funksiya ishlaydi, lekin faqat soxta (mock) API javoblari bilan sinalgan (Playwright). Jonli internetda hali tekshirilmagan.
- Higgsfield (AI rasm): hisobda kredit yetmagan (≈0,78) — viloyat fonlarini AI bilan chizish kutilmoqda.

## Keyingi qadamlar (foydalanuvchi so'rasa)
1. Jonli internetda sinab ko'rish: rasmlar, Overpass, OSRM, tarjima ishlashini tekshirish.
2. Kredit bo'lsa — 14 viloyat uchun AI fon rasmlari (`data.js` → `regions[].hero` o'rniga yoki qo'shimcha).
3. Yetishmayotgan taksi raqamlari: Nukus, Qarshi, Termiz, Jizzax, Navoiy, Guliston.
4. `main`ga Pull Request va joylash (Render / GitHub Pages).
