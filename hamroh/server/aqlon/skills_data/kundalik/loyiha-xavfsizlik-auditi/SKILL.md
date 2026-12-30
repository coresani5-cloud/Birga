---
name: loyiha-xavfsizlik-auditi
description: Butun loyiha (GitHub repo yoki serverga ulangan kod) bo'yicha to'liq xavfsizlik auditi — barcha API yo'llari, autentifikatsiya, sirlar, CORS, fayl yo'li va production'ning repo bilan mosligi. "Loyihamni tekshir", "xavfsizlik auditi qil", "zaifliklarni top", "xatolarni tuzat" (butun loyiha haqida) desa — `kod-tekshiruvi`dan farqli, bu yakka fayl emas, BUTUN tizim uchun.
---
# Loyiha xavfsizlik auditi (to'liq tizim)

`kod-tekshiruvi` bitta fayl/PR uchun. Bu skill — egasi "loyihamni/serverimni tekshir" desa, **butun tizimni** tartib bilan tekshirish uchun. Faqat egasining o'z loyihasi (GitHub repo, `github` asbobi orqali, yoki Render/Vercel kabi ulangan serveri) uchun ishlat — begona saytga tegma.

## Tartib (har bosqichda haqiqiy faylni o'qib, to'qimasdan)

1. **Kirish nuqtalarini sanash.** Barcha HTTP yo'llarini (route) chiqar. Har birida: autentifikatsiya kerakmi (`Depends(auth)` yoki shunga o'xshash)? Kerak bo'lmasa — nega ochiq (ataylabmi: login, taklif havolasi, ommaviy sahifa — yoki unutilganmi)?
2. **Autentifikatsiya va sessiya.** Parol xeshlash kuchlimi (PBKDF2/bcrypt/argon2, tuz bilan)? Solishtirish doimiy-vaqtlimi (`hmac.compare_digest`, oddiy `==` emas)? Sessiya/tasdiqlash kalitlari yetarlicha tasodifiymi (kamida 128 bit)?
3. **CORS va kuki.** `allow_origins` juda keng bo'lsa — autentifikatsiya kuki orqalimi (xavfli) yoki Bearer token orqalimi (unchalik xavfli emas, lekin baribir tor qilish yaxshi)?
4. **Fayl va buyruq xavfsizligi.** Fayl yo'li foydalanuvchi kiritgan bo'lsa — `resolve()` qilib, ruxsat etilgan papkaga `relative_to()` bilan tekshirilganmi (string prefiks solishtirish emas — bu soxta xavfsizlik)? Qobiq buyrug'i foydalanuvchi matnidan tuzilayotgan bo'lsa — qochirilganmi (shell=True + string birlashtirish = command injection xavfi)?
5. **Sirlar.** Kalit/token/parol kodda qattiq yozilganmi (hardcoded)? Bazada shifrlanganmi saqlanishda (AES yoki shunga o'xshash), yoki ochiq matnmi?
6. **OAuth/webhook qaytish manzillari.** `state`/`nonce` bir martalik va tasodiqiymi (CSRF'dan himoya)? `postMessage` kabi brauzer API'lari nishon kelib chiqishini (`'*'` emas, aniq origin) ko'rsatganmi?
7. **Production bilan solishtirish (eng ko'p e'tibordan chetda qoladigan bosqich!).** Agar serverga joylashtirish (deploy) mavjud bo'lsa — **repo'dagi eng so'nggi kod bilan serverda haqiqatda ishlayotgan kommitni solishtir** (masalan Render/Vercel deploy tarixidan). Tuzatish repo'da bo'lib, serverga yetib bormagan bo'lishi odatiy holat — ayniqsa avtomatik deploy (`autoDeploy`) kutilganidek ishlamasa. Buni serverning jonli jurnalidan (xato, 500-javob) ham tasdiqlash mumkin.

## Javob formati

Har topilma: **fayl:qator** — muammo — **qanday haqiqiy holatda ishlaganini dalil bilan** (log satri, kod qatori, yoki aniq misol so'rov) — jiddiyligi (🔴 muhim / 🟡 kichik) — tuzatish (kod bilan, tayyor bo'lsa to'g'ridan-to'g'ri `github` ozgartir orqali tasdiq bilan yoz). Ishonchsiz narsani "ehtimol" deb belgila, hech qachon to'qima dalil yozma. Muammo topilmasa — "tekshirilgan, muammo topilmadi" deb aniq ayt, nimadir topish uchun o'ylab chiqarma.

## Chegaralar

- Faqat egasining o'z loyihasi/serveri. Boshqa odamning saytini skanerlash yoki unga so'rov yuborish — yo'q.
- Hech qachon parol/kalitni to'liq ko'rsatma (faqat qayerda ekanini va shifrlanganmi-yo'qmi ayt).
- Tuzatishni to'g'ridan-to'g'ri joylashtirmasdan oldin — nimani o'zgartirishni qisqa ayt va tasdiq so'ra (tuzatish kodni productionga chiqaradigan bo'lsa).
