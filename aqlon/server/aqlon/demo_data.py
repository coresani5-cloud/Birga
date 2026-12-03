"""Demo ma'lumotlar: integratsiyalarsiz ilovani sinash uchun. Natijalar takrorlanuvchan (seed)."""
from __future__ import annotations

import random
from datetime import timedelta

from . import db
from .timeutil import bugun, hozir

XODIMLAR = [
    ("Akmal Yusupov", "Savdo menejeri", "+998901112233", 1),
    ("Dilnoza Karimova", "Kassir", "+998901112234", 0),
    ("Jasur Rahimov", "Omborchi", "+998901112235", 0),
    ("Malika Tursunova", "Buxgalter", "+998901112236", 0),
    ("Sardor Aliyev", "Sotuvchi", "+998901112237", 0),
    ("Nodira Ismoilova", "SMM mutaxassisi", "+998901112238", 0),
    ("Bekzod Qodirov", "Haydovchi", "+998901112239", 0),
    ("Gulnora Xasanova", "Sotuvchi", "+998901112240", 0),
    ("Otabek Nazarov", "Montajchi", "+998901112241", 0),
    ("Shahzoda Ergasheva", "Operator", "+998901112242", 0),
]

TOVARLAR = [
    # kod, nomi, kategoriya, brend, narx, tannarx, min, yetkazish
    ("K-001", "Unitaz KOER Classic", "Santexnika", "KOER Namangan", 1_450_000, 1_050_000, 8, 10),
    ("K-002", "Rakovina KOER 60 sm", "Santexnika", "KOER Namangan", 620_000, 430_000, 10, 10),
    ("K-003", "Vanna akril 170x70", "Santexnika", "KOER Namangan", 2_300_000, 1_700_000, 4, 14),
    ("K-004", "Smesitel oshxona KOER", "Santexnika", "KOER Namangan", 380_000, 240_000, 15, 7),
    ("K-005", "Dush kabina 90x90", "Santexnika", "KOER Namangan", 4_100_000, 3_200_000, 2, 21),
    ("K-006", "Polotensesushitel", "Santexnika", "KOER Namangan", 750_000, 520_000, 6, 10),
    ("K-007", "Kafel devor 30x60 oq", "Kafel", "KOER Namangan", 95_000, 64_000, 120, 14),
    ("K-008", "Kafel pol 60x60 granit", "Kafel", "KOER Namangan", 145_000, 101_000, 100, 14),
    ("K-009", "Mozaika shisha", "Kafel", "KOER Namangan", 210_000, 150_000, 30, 21),
    ("K-010", "Kafel yelim 25 kg", "Qurilish", "KOER Namangan", 78_000, 52_000, 60, 5),
    ("K-011", "Zatirka 2 kg", "Qurilish", "KOER Namangan", 32_000, 19_000, 80, 5),
    ("S-001", "Suv isitgich SaniCore 80L", "Isitish", "SaniCore", 2_650_000, 2_050_000, 5, 14),
    ("S-002", "Suv isitgich SaniCore 50L", "Isitish", "SaniCore", 2_150_000, 1_650_000, 5, 14),
    ("S-003", "Radiator alyumin 10 sek", "Isitish", "SaniCore", 1_250_000, 920_000, 8, 10),
    ("S-004", "Kotyol gazli 24 kVt", "Isitish", "SaniCore", 7_900_000, 6_300_000, 2, 21),
    ("S-005", "PPR quvur 20 mm (4 m)", "Quvurlar", "SaniCore", 28_000, 17_000, 300, 5),
    ("S-006", "PPR quvur 25 mm (4 m)", "Quvurlar", "SaniCore", 41_000, 26_000, 200, 5),
    ("S-007", "Fitinglar to'plami", "Quvurlar", "SaniCore", 65_000, 38_000, 50, 5),
    ("S-008", "Kran sharli 1/2", "Quvurlar", "SaniCore", 45_000, 27_000, 60, 7),
    ("S-009", "Nasos sirkulyatsion", "Isitish", "SaniCore", 1_180_000, 870_000, 4, 14),
    ("S-010", "Filtr suv 3 bosqichli", "Santexnika", "SaniCore", 890_000, 610_000, 6, 10),
    ("S-011", "Kanalizatsiya quvuri 110", "Quvurlar", "SaniCore", 52_000, 33_000, 80, 7),
    ("S-012", "Germetik silikon", "Qurilish", "SaniCore", 36_000, 21_000, 70, 5),
    ("S-013", "Issiq pol to'plami 5 m2", "Isitish", "SaniCore", 1_650_000, 1_200_000, 3, 14),
]

MIJOZLAR = [
    ("Ravshan Qurilish MChJ", "+998935550101", 18_400_000, 41),
    ("Usta Bahodir", "+998935550102", 2_750_000, 9),
    ("Namangan Remont", "+998935550103", 9_300_000, 27),
    ("Shoxrux aka", "+998935550104", 0, 3),
    ("Bunyodkor Servis", "+998935550105", 5_120_000, 19),
    ("Iroda opa", "+998935550106", 640_000, 35),
    ("Chust Santex", "+998935550107", 12_900_000, 52),
    ("Mehmonxona Zarafshon", "+998935550108", 0, 2),
    ("Usta Alisher", "+998935550109", 1_480_000, 16),
    ("Yangi Uy MChJ", "+998935550110", 7_600_000, 22),
    ("Naqd mijoz", "", 0, None),
]

VAZIFALAR = [
    ("Ombordagi qoldiqni inventarizatsiya qilish", 2, 3, "yuqori"),
    ("Chust Santex bilan qarz bo'yicha uchrashuv", 0, 1, "yuqori"),
    ("Instagram uchun 3 ta Reels tayyorlash", 5, 4, "orta"),
    ("Kafel yetkazib beruvchiga buyurtma berish", 2, -1, "yuqori"),
    ("Kassa hisobotini topshirish", 1, 0, "orta"),
    ("Yangi suv isitgichlar narxini yangilash", 3, 2, "orta"),
    ("Mijozlarga yangi kolleksiya haqida SMS", 9, -2, "past"),
    ("Vitrina joylashuvini yangilash", 4, 5, "past"),
    ("Oylik soliq hisobotini tayyorlash", 3, 6, "yuqori"),
    ("Montaj: Ravshan Qurilish obyekti", 8, -3, "yuqori"),
    ("Telegram kanalga aksiya posti", 5, 1, "orta"),
    ("Yetkazib berish marshrutini rejalash", 6, 0, "orta"),
]

BUYRUQLAR = [
    ("B-12", "buyruq", "Ish vaqti 08:30 dan boshlanadi",
     "Barcha xodimlar 08:30 da ish joyida bo'lishi shart. Kechikish KPI ga ta'sir qiladi."),
    ("B-13", "buyruq", "Nasiya savdo faqat menejer ruxsati bilan",
     "Nasiyaga tovar berish faqat savdo menejeri tasdig'idan keyin amalga oshiriladi."),
    ("Q-3", "qonun", "Mehnat xavfsizligi qoidalari",
     "Omborda ishlashda himoya qo'lqoplari va poyabzal majburiy."),
]

TG_XABARLAR = [
    ("Jasur Rahimov", "Kafel yelim omborda tugab qoldi, qachon keladi?"),
    ("Dilnoza Karimova", "Kassa apparati yana ishlamayapti, chek chiqmayapti"),
    ("Sardor Aliyev", "Mijoz suv isitgich kafolati necha yil deb so'rayapti?"),
    ("Akmal Yusupov", "Bugun Chust Santex bilan uchrashuv 15:00 da"),
    ("Gulnora Xasanova", "Vitrina chiroqlari buzilgan, almashtirish kerak"),
    ("Bekzod Qodirov", "Mashinaga yoqilg'i puli qachon beriladi?"),
    ("Otabek Nazarov", "Montaj uchun asboblar yetishmayapti, perforator buzildi"),
    ("Nodira Ismoilova", "Yangi post joylandi, ko'rib chiqinglar"),
    ("Dilnoza Karimova", "Terminal orqali to'lov kech o'tyapti, mijozlar shikoyat qilyapti"),
    ("Jasur Rahimov", "Inventarizatsiya ertaga boshlanadimi?"),
    ("Shahzoda Ergasheva", "Mijozlar yetkazib berish kech bo'layotganidan norozi"),
    ("Sardor Aliyev", "Rahmat, bugun savdo yaxshi bo'ldi!"),
]


def bosh_bormi() -> bool:
    return db.scalar("SELECT COUNT(*) FROM xodimlar") == 0


def seed(force: bool = False) -> bool:
    """Demo ma'lumotlarni yuklaydi. Baza bo'sh bo'lsa (yoki force) — True."""
    db.init()
    if not force and not bosh_bormi():
        return False
    if force:
        for t in ("tanishuv", "buyruqlar", "vazifalar", "davomat", "savdo", "mijozlar", "tovarlar",
                  "ijtimoiy", "telegram_xabarlar", "ogohlantirishlar", "postlar", "tasdiqlar",
                  "chat_tarix", "xodimlar"):
            db.execute(f"DELETE FROM {t}")
    rnd = random.Random(42)
    today = bugun()
    now = hozir()

    for i, (ism, lav, tel, men) in enumerate(XODIMLAR, 1):
        tg = f"10000{i}" if i % 3 != 0 else None
        db.execute("INSERT INTO xodimlar(id,ism,lavozim,telefon,telegram_id,link_code,menejer) VALUES(?,?,?,?,?,?,?)",
                   (i, ism, lav, tel, tg, f"AQ{1000 + i * 7}", men))
    n_x = len(XODIMLAR)

    for i, (kod, nomi, kat, brend, narx, tan, mn, yet) in enumerate(TOVARLAR, 1):
        qoldiq = rnd.randint(int(mn * 0.3), int(mn * 4) + 3)
        db.execute("INSERT INTO tovarlar(id,kod,nomi,kategoriya,brend,qoldiq,min_qoldiq,narx,tannarx,yetkazish_kun,birlik)"
                   " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (i, kod, nomi, kat, brend, qoldiq, mn, narx, tan, yet,
                    "m2" if kat == "Kafel" else "dona"))
    # Bir tovarni manfiy qoldiqqa tushiramiz (buxgalteriya xatosi demo)
    db.execute("UPDATE tovarlar SET qoldiq=-3 WHERE kod='S-008'")
    db.execute("UPDATE tovarlar SET qoldiq=1 WHERE kod='K-005'")
    db.execute("UPDATE tovarlar SET qoldiq=40 WHERE kod='K-007'")

    for i, (nomi, tel, qarz, kun_oldin) in enumerate(MIJOZLAR, 1):
        ot = (today - timedelta(days=kun_oldin)).isoformat() if kun_oldin is not None else None
        db.execute("INSERT INTO mijozlar(id,nomi,telefon,qarz,oxirgi_tolov) VALUES(?,?,?,?,?)",
                   (i, nomi, tel, qarz, ot))
    n_m = len(MIJOZLAR)

    # Savdo: oxirgi 90 kun
    hafta_koef = [1.0, 0.95, 1.0, 1.05, 1.15, 1.35, 0.55]
    rows = []
    hujjat_no = 1000
    for d_off in range(89, -1, -1):
        d = today - timedelta(days=d_off)
        trend = 1 + (89 - d_off) * 0.002
        n_doc = int(rnd.randint(14, 22) * hafta_koef[d.weekday()] * trend)
        if d_off == 0:
            frac = max(0.35, min(1.0, (now.hour - 8) / 11))
            n_doc = max(5, int(n_doc * frac))
        for _ in range(n_doc):
            hujjat_no += 1
            hh = rnd.randint(9, 19)
            vaqt = f"{hh:02d}:{rnd.randint(0, 59):02d}"
            if d_off == 0 and hh > max(9, now.hour):
                vaqt = f"{max(9, now.hour - 1):02d}:{rnd.randint(0, 59):02d}"
            mijoz = rnd.randint(1, n_m) if rnd.random() < 0.45 else n_m
            xodim = rnd.choice([1, 2, 5, 8])
            nasiya = 1 if (mijoz != n_m and rnd.random() < 0.25) else 0
            for _ in range(rnd.randint(1, 3)):
                t_id = rnd.randint(1, len(TOVARLAR))
                t = TOVARLAR[t_id - 1]
                miqdor = rnd.randint(5, 40) if t[2] in ("Kafel", "Quvurlar") else rnd.randint(1, 3)
                narx = t[4]
                cheg = 0.0
                if rnd.random() < 0.12:
                    cheg = round(narx * miqdor * rnd.choice([0.03, 0.05, 0.07]))
                summa = narx * miqdor - cheg
                rows.append((f"R-{hujjat_no}", d.isoformat(), vaqt, t_id, miqdor, narx, t[5], cheg, summa,
                             mijoz, xodim, nasiya, "demo"))
    # Buxgalteriya xatolari (demo uchun ataylab)
    y = (today - timedelta(days=1)).isoformat()
    t = TOVARLAR[3]
    rows.append(("R-9001", y, "23:41", 4, 2, t[4], t[5], 0, t[4] * 2, n_m, 5, 0, "demo"))          # kech tungi hujjat
    rows.append(("R-9002", y, "14:10", 1, 1, 980_000, 1_050_000, 0, 980_000, 2, 8, 0, "demo"))   # tannarxdan past
    t = TOVARLAR[11]
    rows.append(("R-9003", today.isoformat(), "11:05", 12, 1, t[4], t[5], round(t[4] * 0.32), round(t[4] * 0.68),
                 3, 5, 1, "demo"))                                                               # katta chegirma
    rows.append(("R-9004", y, "16:20", 7, 20, 95_000, 64_000, 0, 1_900_000, n_m, 2, 1, "demo"))  # nasiya, mijozsiz
    db.executemany("INSERT OR IGNORE INTO savdo(hujjat,sana,vaqt,tovar_id,miqdor,narx,tannarx,chegirma,summa,"
                   "mijoz_id,xodim_id,nasiya,manba) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)

    # Davomat: oxirgi 45 kun, yakshanba dam
    drows = []
    for d_off in range(44, -1, -1):
        d = today - timedelta(days=d_off)
        if d.weekday() == 6:
            continue
        for x in range(1, n_x + 1):
            r = rnd.random()
            if d_off == 0 and x in (3, 7):
                holat = "kelmadi"
            elif d_off == 0 and x == 9:
                holat = "kechikdi"
            elif r < 0.05:
                holat = "kelmadi"
            elif r < 0.05 + (0.18 if x in (7, 9) else 0.07):
                holat = "kechikdi"
            else:
                holat = "keldi"
            kelgan = None
            if holat == "keldi":
                kelgan = f"08:{rnd.randint(5, 29):02d}"
            elif holat == "kechikdi":
                kelgan = f"{rnd.choice([8, 9]):02d}:{rnd.randint(31, 59):02d}"
            ketgan = None if d_off == 0 else f"18:{rnd.randint(0, 40):02d}" if holat != "kelmadi" else None
            drows.append((x, d.isoformat(), kelgan, ketgan, holat))
    db.executemany("INSERT OR IGNORE INTO davomat(xodim_id,sana,kelgan,ketgan,holat) VALUES(?,?,?,?,?)", drows)

    # Vazifalar: joriy + tarixiy (KPI uchun)
    for sarl, xi, muddat_off, muh in VAZIFALAR:
        x_id = xi + 1
        holat = "ochiq" if muddat_off >= 0 else rnd.choice(["ochiq", "jarayonda"])
        if muddat_off in (0, 2):
            holat = "jarayonda"
        db.execute("INSERT INTO vazifalar(sarlavha,xodim_id,muddat,muhimlik,holat,created_at) VALUES(?,?,?,?,?,?)",
                   (sarl, x_id, (today + timedelta(days=muddat_off)).isoformat(), muh, holat,
                    (now - timedelta(days=rnd.randint(1, 6))).strftime("%Y-%m-%d %H:%M:%S")))
    for k in range(60):
        x_id = rnd.randint(1, n_x)
        m = today - timedelta(days=rnd.randint(1, 40))
        bajardi = rnd.random() < (0.55 if x_id in (7, 9) else 0.88)
        kech = rnd.random() < 0.2
        baj_at = (m + timedelta(days=1 if kech else 0)).isoformat() + " 17:00:00" if bajardi else None
        db.execute("INSERT INTO vazifalar(sarlavha,xodim_id,muddat,muhimlik,holat,baho,created_at,bajarilgan_at)"
                   " VALUES(?,?,?,?,?,?,?,?)",
                   (f"Kundalik topshiriq #{k + 1}", x_id, m.isoformat(), rnd.choice(["past", "orta", "yuqori"]),
                    "bajarildi" if bajardi else "ochiq",
                    rnd.randint(3, 5) if bajardi and x_id not in (7, 9) else (rnd.randint(2, 4) if bajardi else None),
                    (m - timedelta(days=3)).isoformat() + " 09:00:00", baj_at))

    for i, (raqam, turi, sarl, matn) in enumerate(BUYRUQLAR, 1):
        db.execute("INSERT INTO buyruqlar(id,raqam,turi,sarlavha,matn,created_at) VALUES(?,?,?,?,?,?)",
                   (i, raqam, turi, sarl, matn,
                    (now - timedelta(days=12 - i * 3)).strftime("%Y-%m-%d %H:%M:%S")))
        for x in range(1, n_x + 1):
            if rnd.random() < (0.85 if i == 1 else 0.55):
                db.execute("INSERT OR IGNORE INTO tanishuv(buyruq_id,xodim_id) VALUES(?,?)", (i, x))

    # Ijtimoiy tarmoqlar: 60 kun
    ig, tg = 8420, 3150
    srows = []
    for d_off in range(59, -1, -1):
        d = (today - timedelta(days=d_off)).isoformat()
        ig += rnd.randint(-4, 28)
        tg += rnd.randint(-3, 14)
        srows.append((d, "instagram", ig, rnd.randint(2500, 9000), rnd.randint(150, 700), rnd.randint(8, 60),
                      rnd.choice([0, 1, 1, 2])))
        srows.append((d, "telegram", tg, rnd.randint(1200, 3400), rnd.randint(40, 260), rnd.randint(0, 25),
                      rnd.choice([1, 2, 3])))
    db.executemany("INSERT OR IGNORE INTO ijtimoiy(sana,platforma,obunachilar,qamrov,reaksiyalar,izohlar,postlar)"
                   " VALUES(?,?,?,?,?,?,?)", srows)

    ismdan_id = {x[0]: i for i, x in enumerate(XODIMLAR, 1)}
    for k, (muallif, matn) in enumerate(TG_XABARLAR):
        vaqt = (now - timedelta(days=rnd.randint(0, 6), hours=rnd.randint(0, 8))).strftime("%Y-%m-%d %H:%M:%S")
        db.execute("INSERT INTO telegram_xabarlar(chat_id,xodim_id,muallif,matn,sana) VALUES(?,?,?,?,?)",
                   ("-100demo", ismdan_id.get(muallif), muallif, matn, vaqt))
    db.set_setting("demo_seeded", now.isoformat())
    return True
