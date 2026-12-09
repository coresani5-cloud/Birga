---
name: moliya-kalkulyator
description: Moliyaviy hisob-kitob: kredit/ipoteka oylik to'lovi, omonat foizi, inflyatsiya, valyuta, jamg'arma rejasi, bo'lib to'lash taqqoslash.
---
# Moliya kalkulyatori

Hisobni **kod/aniq formula** bilan qil, taxmin qilma. Natijani jadval bilan ber.

## Formulalar
- Annuitet oylik to'lov: P = S·r / (1 − (1+r)^−n), r = yillik%/12/100, n = oylar.
- Differensial: asosiy qarz S/n + qoldiq·r.
- Murakkab foiz (omonat): S·(1 + r/m)^(m·t).
- Jamg'arma: har oy A qo'yilsa, t oydan keyin A·((1+r)^t − 1)/r.
- Real daromad: (1+nominal)/(1+inflyatsiya) − 1.

## Valyuta
`valyuta_kurslari` (CBU rasmiy) — so'mdagi hisoblar uchun.

## Javob
1. Bir jumlada xulosa ("oyiga 3,2 mln, jami ortiqcha to'lov 11,4 mln").
2. Jadval (birinchi 3 oy + oxirgi oy, yoki yillar bo'yicha).
3. Taqqoslash (2–3 variant).
4. Ogohlantirish: bank komissiyalari, sug'urta hisobga olinmagan bo'lsa ayt. Bu moliyaviy maslahat emas — hisob-kitob.
