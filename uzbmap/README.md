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

## Ma'lumot manbalari
| Nima | Manba |
|---|---|
| Xarita, ko'chalar, mahallalar, barcha joylar | OpenStreetMap (Overpass API) |
| Qidiruv / manzil | Nominatim (OSM) |
| Mashina va piyoda yo'li | OSRM |
| Avtobus/metro liniyalari | OSM jamoat transporti marshrutlari |
| Rasmlar va tarix | Vikipediya |
| Ob-havo | Open-Meteo |
| Sun'iy yo'ldosh | Esri World Imagery |
| Favqulodda raqamlar | gov.uz, GOV.UK sayohat maslahati |

## Muhim eslatmalar
- Joylar OSM'da qanchalik to'liq bo'lsa, shunchalik aniq. Toshkent, Samarqand, Buxoro yaxshi to'ldirilgan; kichik shaharlarda kamroq bo'lishi mumkin.
- Avtobus liniyalari faqat OSM'ga kiritilgan marshrutlar bo'yicha topiladi.
- Taksi narxi — **taxminiy** (`data.js` → `fare`). Aniq narx taksi ilovasida.
- Ko'p shaharlar uchun tasdiqlangan shahar taksi raqami topilmadi — u yerda ilovalar ko'rsatiladi. Yangi raqamni `data.js` → `cities[].taxi` ga qo'shing.
- Obida koordinatalari ~50–150 m aniqlikda; `data.js` → `sites` da tuzatish mumkin.
- Public API'lar (Overpass, Nominatim, OSRM) bepul, lekin cheklovli. Foydalanuvchi ko'paysa, o'z serveringizni yoki pullik tarif ulang.

## Fayllar
`index.html` · `styles.css` · `app.js` (mantiq) · `data.js` (shaharlar, obidalar, taksi, SOS) · `i18n.js` (11 til) · `sw.js` (offline) · `manifest.webmanifest` · `icon.svg`
