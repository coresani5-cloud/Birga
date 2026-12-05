"""Demo ma'lumotlar: 1C/KSB hali ulanmagan paytda tizimni sinab ko'rish uchun.

Ataylab bir nechta "xato" qo'shilgan (tannarxdan arzon sotuv, manfiy qoldiq,
takror hujjat, o'tkazilmagan hujjat) — buxgalteriya tekshiruvi ishlashini ko'rish uchun.
"""
import random
from datetime import timedelta

from . import db

CATS = {
    "Smesitel": (180_000, 1_400_000),
    "Unitaz": (900_000, 4_500_000),
    "Rakovina": (350_000, 2_200_000),
    "PPR truba": (9_000, 95_000),
    "PPR fiting": (2_000, 45_000),
    "Vanna": (1_800_000, 9_000_000),
    "Dush kabina": (2_500_000, 12_000_000),
    "Sharli kran": (25_000, 320_000),
    "Nasos": (650_000, 6_500_000),
    "Suv isitgich": (1_200_000, 7_800_000),
    "Kanalizatsiya": (6_000, 120_000),
    "Radiator": (350_000, 2_400_000),
}
BRANDS = ["KOER", "Grohe", "Hansgrohe", "Vitra", "Pestan", "Valtec", "Wilo", "Ariston", "Kalde", "Ideal Standard"]
EMPLOYEES = [
    ("Akmal Yusupov", "menejer"), ("Dilshod Karimov", "menejer"), ("Sherzod Aliyev", "menejer"),
    ("Nodira Rasulova", "buxgalter"), ("Gulnoza Tursunova", "kassir"), ("Jasur Ergashev", "omborchi"),
    ("Bekzod Mirzaev", "omborchi"), ("Rustam Qodirov", "omborchi"), ("Otabek Nazarov", "haydovchi"),
    ("Sardor Hakimov", "haydovchi"), ("Azizbek Toshpulatov", "yuk tashuvchi"), ("Madina Usmonova", "operator"),
]
REGIONS = ["Namangan sh.", "Chust", "Pop", "Kosonsoy", "To'raqo'rg'on", "Uychi", "Chortoq", "Yangiqo'rg'on",
           "Andijon", "Farg'ona", "Qo'qon", "Toshkent"]


def seed(force: bool = False) -> bool:
    if not force and db.q1("SELECT COUNT(*) c FROM products")["c"] > 0:
        return False
    rnd = random.Random(42)
    today = db.local_now().replace(hour=0, minute=0, second=0, microsecond=0)
    with db.tx() as c:
        for t in ("employees", "products", "clients", "sales", "sale_items", "payments", "tasks",
                  "directives", "directive_acks", "attendance", "social_stats"):
            c.execute(f"DELETE FROM {t}")
        # Xodimlar
        for i, (name, role) in enumerate(EMPLOYEES, 1):
            c.execute("INSERT INTO employees(id,name,role,phone,hodim_id,onec_name) VALUES (?,?,?,?,?,?)",
                      (i, name, role, f"+99890{rnd.randint(1000000, 9999999)}", f"H{100 + i}", name))
        # 2100 mahsulot
        codes = []
        n = 0
        for cat, (lo, hi) in CATS.items():
            for _ in range(175):
                n += 1
                code = f"SC-{n:05d}"
                cost = round(rnd.uniform(lo, hi), -3)
                price = round(cost * rnd.uniform(1.12, 1.38), -3)
                stock = rnd.choice([0, 0, 2, 5, 8, 12, 20, 35, 60, 120, 300])
                minst = rnd.choice([2, 5, 10, 20])
                brand = rnd.choice(BRANDS)
                c.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (code, f"{brand} {cat} {rnd.randint(100, 999)}", cat,
                           "metr" if "truba" in cat else "dona", cost, price, stock, minst,
                           rnd.choice(["1C", "1C", "KSB"]), db.now()))
                codes.append((code, cost, price))
        c.execute("UPDATE products SET stock=-4 WHERE code='SC-00077'")  # xato: manfiy qoldiq
        # Mijozlar
        for i in range(1, 91):
            c.execute("INSERT INTO clients(id,ext_id,name,phone,region,credit_limit) VALUES (?,?,?,?,?,?)",
                      (i, f"K{i:04d}", f"{rnd.choice(['Usta', 'Qurilish', 'Santex', 'Dom', 'Market'])} "
                                       f"{rnd.choice(['Baraka', 'Ziyo', 'Nur', 'Oltin', 'Imkon', 'Mega', 'Sifat'])} {i}",
                       f"+99893{rnd.randint(1000000, 9999999)}", rnd.choice(REGIONS),
                       rnd.choice([0, 0, 300_000_000, 600_000_000, 1_000_000_000])))
        # 120 kunlik savdo
        doc = 0
        for d in range(120, -1, -1):
            day = today - timedelta(days=d)
            if day.weekday() == 6:
                continue
            for _ in range(rnd.randint(14, 32)):
                doc += 1
                cid = rnd.randint(1, 90)
                mid = rnd.choice([1, 2, 3])
                src = rnd.choice(["1C", "1C", "1C", "KSB"])
                cur = c.execute(
                    "INSERT INTO sales(doc_no,date,client_id,manager_id,source) VALUES (?,?,?,?,?)",
                    (f"RN-{doc:06d}", (day + timedelta(hours=rnd.randint(9, 18), minutes=rnd.randint(0, 59)))
                     .strftime("%Y-%m-%d %H:%M:%S"), cid, mid, src))
                sid = cur.lastrowid
                total = cost_total = 0
                for _ in range(rnd.randint(1, 7)):
                    code, cost, price = rnd.choice(codes)
                    qty = rnd.randint(1, 15)
                    c.execute("INSERT INTO sale_items VALUES (?,?,?,?,?)", (sid, code, qty, price, cost))
                    total += qty * price
                    cost_total += qty * cost
                paid = total if rnd.random() < 0.72 else round(total * rnd.uniform(0, 0.7), -3)
                c.execute("UPDATE sales SET total=?, cost_total=?, paid=? WHERE id=?", (total, cost_total, paid, sid))
                if paid:
                    c.execute("INSERT INTO payments(doc_no,date,client_id,amount,method,source) VALUES (?,?,?,?,?,?)",
                              (f"PKO-{doc:06d}", day.strftime("%Y-%m-%d"), cid, paid,
                               rnd.choice(["naqd", "plastik", "o'tkazma"]), src))
        # Ataylab xatolar
        last = c.execute("SELECT id, doc_no FROM sales ORDER BY id DESC LIMIT 3").fetchall()
        c.execute("UPDATE sales SET posted=0 WHERE id=?", (last[0][0],))           # o'tkazilmagan
        c.execute("INSERT INTO sale_items VALUES (?,?,?,?,?)", (last[1][0], "SC-00005", 3, 100_000, 400_000))  # zarar
        c.execute("UPDATE sales SET total=total+300000, cost_total=cost_total+1200000 WHERE id=?", (last[1][0],))
        c.execute("UPDATE sales SET source='1C' WHERE id=?", (last[2][0],))
        c.execute("INSERT INTO sales(doc_no,date,client_id,manager_id,total,cost_total,paid,source) "
                  "SELECT doc_no||'', date, client_id, manager_id, total, cost_total, paid, 'KSB' FROM sales WHERE id=?",
                  (last[2][0],))                                                        # takror (1C va KSB da)
        # Mijoz qarzlari
        c.execute("""UPDATE clients SET debt = COALESCE((SELECT SUM(total-paid) FROM sales s WHERE s.client_id=clients.id),0),
                     last_payment_date = (SELECT MAX(date) FROM payments p WHERE p.client_id=clients.id)""")
        # Davomat (30 kun)
        for d in range(30, -1, -1):
            day = today - timedelta(days=d)
            if day.weekday() == 6:
                continue
            for eid in range(1, 13):
                r = rnd.random()
                if r < 0.04:
                    c.execute("INSERT INTO attendance VALUES (?,?,?,?,?,?)",
                              (eid, day.strftime("%Y-%m-%d"), None, None, 0, "kelmadi"))
                    continue
                late = rnd.choice([0] * 8 + [5, 12, 25, 40]) + (15 if eid == 11 and rnd.random() < .5 else 0)
                cin = (day + timedelta(hours=9, minutes=late - rnd.randint(0, 12) if late == 0 else late))
                cout = day + timedelta(hours=18, minutes=rnd.randint(-20, 40))
                c.execute("INSERT INTO attendance VALUES (?,?,?,?,?,?)",
                          (eid, day.strftime("%Y-%m-%d"), cin.strftime("%H:%M"),
                           None if d == 0 else cout.strftime("%H:%M"), late, "kechikdi" if late else "keldi"))
        # Vazifalar
        demo_tasks = [
            ("Chust mijozlariga yetkazib berish", 9, "yuqori", 0, "bajarildi"),
            ("Ombordagi PPR fitinglarni inventarizatsiya qilish", 6, "oddiy", 1, "jarayonda"),
            ("Qarzdor mijozlarga qo'ng'iroq qilish (10 ta)", 1, "yuqori", 0, "qabul"),
            ("KOER yangi smesitellarini vitrinaga terish", 7, "oddiy", 2, "yangi"),
            ("Oylik solishtirma dalolatnomalarni tayyorlash", 4, "yuqori", -1, "kechikdi"),
            ("Instagram uchun 3 ta mahsulot rasmi", 12, "past", 3, "yangi"),
            ("Andijon buyurtmasini yig'ish", 8, "shoshilinch", 0, "jarayonda"),
        ]
        for title, aid, pr, dl, st in demo_tasks:
            c.execute("INSERT INTO tasks(title,assignee_id,priority,deadline,status,created_at,done_at) VALUES (?,?,?,?,?,?,?)",
                      (title, aid, pr, (today + timedelta(days=dl, hours=18)).strftime("%Y-%m-%d %H:%M"), st,
                       (today - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
                       db.now() if st == "bajarildi" else None))
        c.execute("INSERT INTO directives(kind,title,body) VALUES (?,?,?)",
                  ("qonun", "Ish vaqti", "Ish 09:00 da boshlanadi. 10 daqiqadan ortiq kechikish jarimaga sabab bo'ladi."))
        for eid in (1, 2, 3, 4, 5, 6, 9, 12):
            c.execute("INSERT INTO directive_acks VALUES (1,?,?)", (eid, db.now()))
        # Ijtimoiy tarmoq statistikasi (30 kun)
        f_ig, f_tg = 4800, 2150
        for d in range(30, -1, -1):
            ds = (today - timedelta(days=d)).strftime("%Y-%m-%d")
            f_ig += rnd.randint(-3, 25)
            f_tg += rnd.randint(-2, 12)
            for pl, m, v in (("instagram", "followers", f_ig), ("instagram", "reach", rnd.randint(900, 7000)),
                             ("instagram", "profile_views", rnd.randint(60, 400)),
                             ("telegram", "subscribers", f_tg), ("telegram", "views", rnd.randint(500, 3000))):
                c.execute("INSERT INTO social_stats VALUES (?,?,?,?)", (pl, m, v, ds))
    db.kv_set("last_sync", {"source": "demo", "at": db.now()})
    return True


if __name__ == "__main__":
    print("seeded:", seed(force=True))
