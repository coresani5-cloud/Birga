# UZB Map 🇺🇿

O'zbekiston uchun xarita ilovasi — mahalliy aholi va turistlar uchun. Telefon va kompyuterda ishlaydi (PWA — bosh ekranga o'rnatsa bo'ladi).

**Ochish:** Birga serverida `/uzbmap/` manzili. Yoki `uzbmap/` papkasini istalgan statik hostingga (GitHub Pages, Netlify, Render static) qo'ying — server kerak emas.

## Imkoniyatlar
- **Bosh sahifa**: tanlangan shahar kartasi, avtomatik almashib turadigan fon rasmlari (shahar va uning obidalari), jonli ob-havo, shahar mini-xaritasi, eng yaqin obida, mashhur obidalar kartochkalari, tezkor xizmatlar.
- **Joylashuvga qarab avtomatik**: telefon joylashuvi bo'yicha shahar aniqlanadi; fon, obidalar, taksi, ob-havo o'sha shaharga almashadi. Xaritada boshqa shaharga o'tilsa ham almashadi.
- **11 til** (o'ng yuqori burchakda): o'zbek, ingliz, rus, xitoy, ispan, arab (o'ngdan chapga), hind, fransuz, nemis, turk, yapon. Obidalar haqidagi Vikipediya matni ham tanlangan tilda.
- **Joylar (jonli, OpenStreetMap)**: oshxonalar, mehmonxonalar, banklar/bankomatlar/valyuta, shifoxonalar, dorixonalar, tarixiy joylar va muzeylar, taksi bekatlari, avtobus bekatlari, metro (Toshkent), yoqilg'i (benzin/metan), mahallalar. Har birida manzil, ish vaqti, telefon, sayt, "Shu yerga yo'l".
- **Yo'nalish 4 xil**: 🚶 piyoda, 🚗 mashinada, 🚌 avtobus/metro (yaqin bekatlardan o'tadigan to'g'ri liniyalar: raqami, qaysi bekatda chiqish/tushish, bekatgacha piyoda masofa), 🚕 taksida (yo'l + taxminiy narx + shahar taksi raqamlari va ilovalari). Xaritani bosib turish → o'sha nuqtaga yo'l.
- **Tarixiy obidalar**: 19 shahar, 38 obida — rasm, qisqa ma'lumot, Vikipediyadan tarix, 4 xil yo'l.
- **Taksi**: shahar bo'yicha raqamlar (manbasi bilan; tasdiqlanmaganlari belgilangan) + butun O'zbekiston ilovalari (Yandex Go, MyTaxi, Uklon, Maxim, Online Taxi 1189) + xaritadagi taksi bekatlari.
- **Favqulodda (SOS)**: 112, 101, 102, 103, 104, 1050, turistlar uchun 1173.
- **Saqlanganlar** (♡), sun'iy yo'ldosh rejimi, ko'rilgan xarita qismlari internetsiz ham ochiladi.

## v2 yangiliklari
- **Viloyat fonlari**: 14 hudud (12 viloyat + Qoraqalpog'iston + Toshkent sh.) — joylashuvga qarab fon o'sha viloyat rasmlariga almashadi. Rasmlar Wikimedia'dan (erkin litsenziya, muallif sahifasi havolasi bilan). Pinterest rasmlari mualliflik huquqi tufayli olinmadi.
- **Mahalla navigatori**: xaritaning istalgan nuqtasini bosing → uy raqami, ko'cha, mahalla, tuman, shahar, indeks. Oflayn paketda uy raqamlari va kirishlar xaritada chiziladi, "Navoiy 25" kabi manzil qidiruvi ishlaydi.
- **Internetsiz xarita**: shahar (5 / 12 km) yoki ko'rinayotgan hududni yuklab oling → ko'chalar, joylar, qidiruv, mashina/piyoda yo'li (A*), audio gid matnlari internetsiz ishlaydi.
- **Turist uchun tarjimon**: "Haydovchiga ko'rsatish" kartasi (manzil o'zbek va rus tilida, xarita, ovozli o'qish, to'liq ekran, Yandex Go), 14 ta tayyor ibora 11 tilda, erkin matn/ovozli tarjima (MyMemory, internet bilan).
- **Aqlli avtobus navigatsiyasi**: to'g'ri va bitta o'tishli variantlar, qaysi bekatda chiqish/tushish/o'tish, taxminiy vaqt, yo'l haqi (Toshkent: karta 2 500, naqd 3 000, o'tish 1 500 so'm), real vaqt uchun Yandex Xaritalar havolasi.
- **Audio gid**: har bir obida uchun foydalanuvchi tilida ovozli hikoya (qurilma nutq sintezi). "Obida yonida avtomatik gapirsin" yoqilsa, obidaga 90 m yaqinlashganda o'zi boshlanadi.
- **Shaharlararo**: poyezd (eticket.railway.uz), avtobus (avtoticket.uz), aviachipta (uzairways.com), shahardagi vokzal/avtovokzal/aeroportlar va ularga yo'l.
- **Taksi qisqa raqamlari** viloyatlar bo'yicha: Toshkent 1052/1053/1062/1063, Samarqand 1222/1053, Buxoro 1054, Farg'ona 1063/1303, Andijon 1177/1064, Asaka 1061, Namangan 1177/1189, Urganch 1062/1083/1066, Xiva 1062, Uchquduq 1067 + butun respublika Online Taxi 1189. Har biri manbasi bilan; eski yoki bitta manbadagi raqamlar "tasdiqlanmagan" belgisida.
- **Professional xarita**: CARTO Voyager / batafsil OSM / sun'iy yo'ldosh / oflayn qatlamlar, rasmli obida belgilari, stilizatsiyalangan O'zbekiston xaritasi.

## v3: dizayn (referens asosida, o'zbekona)
- Chap panel (Bosh sahifa, Xarita, Obidalar, Tarjimon, Saqlangan) + pastki «pill» panel (Xarita, Reja, yo'nalish tugmasi, Chiptalar, Profil) va «Yordam» (SOS) tugmasi.
- Bosh sahifa: tanlangan shahar kartasi, ob-havo, rasmli belgili O'zbekiston xaritasi, «Keyingi sayohat», mashhur obidalar; palma o'rniga o'zbek rozetka naqshlari, «Xush kelibsiz» yog'och taxtacha.
- Yangi sahifalar: **Reja** (sana, kishilar soni, obidalar ketma-ketligi, «Qulay tartib») va **Profil** (til, shahar, audio gid, oflayn paketlar).

## Ma'lumot manbalari
| Nima | Manba |
|---|---|
| Xarita, ko'chalar, mahallalar, barcha joylar | OpenStreetMap (Overpass API) |
| Qidiruv / manzil | Nominatim (OSM) |
| Mashina va piyoda yo'li | OSRM |
| Avtobus/metro liniyalari | OSM jamoat transporti marshrutlari |
| Rasmlar va tarix | Vikipediya |
| Ob-havo | Open-Meteo |
| O'zbekiston chegarasi | Natural Earth (world-atlas) |
| Tarjima | MyMemory (mashina tarjimasi) |
| Sun'iy yo'ldosh | Esri World Imagery |
| Favqulodda raqamlar | gov.uz, GOV.UK sayohat maslahati |

## Muhim eslatmalar
- Joylar OSM'da qanchalik to'liq bo'lsa, shunchalik aniq. Toshkent, Samarqand, Buxoro yaxshi to'ldirilgan; kichik shaharlarda kamroq bo'lishi mumkin.
- Avtobus liniyalari faqat OSM'ga kiritilgan marshrutlar bo'yicha topiladi.
- Taksi narxi — **taxminiy** (`data.js` → `fare`). Aniq narx taksi ilovasida.
- Ko'p shaharlar uchun tasdiqlangan shahar taksi raqami topilmadi — u yerda ilovalar ko'rsatiladi. Yangi raqamni `data.js` → `taxi` ga qo'shing.
- Obida koordinatalari ~50–150 m aniqlikda; `data.js` → `sites` da tuzatish mumkin.
- Public API'lar (Overpass, Nominatim, OSRM) bepul, lekin cheklovli. Foydalanuvchi ko'paysa, o'z serveringizni yoki pullik tarif ulang.

## Fayllar
`index.html` · `styles.css` · `app.js` (mantiq) · `offline.js` (internetsiz xarita va yo'l) · `data.js` (shaharlar, obidalar, taksi, SOS) · `i18n.js` (11 til) · `sw.js` (offline) · `manifest.webmanifest` · `icon.svg`
