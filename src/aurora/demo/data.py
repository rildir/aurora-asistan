"""Aurora Dağıtım ve Ticaret A.Ş.: a made-up company with a year of made-up business.

`build` writes it into a SQLite file. The same seed always gives the same company, so a question
has one right answer and the evaluation can check it.

Money is stored in kuruş as whole numbers. SQLite has no decimal type, and sums of floats drift.

A few things are planted on purpose, so the assistant has something real to find:
- three products end the year below their minimum stock,
- one product's purchase price jumps 18% in November,
- some invoices are long overdue,
- three recent invoices do not match their orders,
- venue bookings peak in summer.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

START = date(2026, 1, 1)
TODAY = date(2026, 12, 13)
SEED = 20261214

SCHEMA = """
CREATE TABLE branches (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('depo', 'magaza', 'mekan'))
);
CREATE TABLE customers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL,
    segment TEXT NOT NULL CHECK (segment IN ('perakende', 'toptan', 'kurumsal'))
);
CREATE TABLE suppliers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL);
CREATE TABLE products (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL,
    list_price_kurus INTEGER NOT NULL, supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    min_stock INTEGER NOT NULL
);
CREATE TABLE sales_orders (
    id INTEGER PRIMARY KEY, order_date TEXT NOT NULL,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    branch_id INTEGER NOT NULL REFERENCES branches(id),
    status TEXT NOT NULL CHECK (status IN ('tamamlandi', 'iptal'))
);
CREATE TABLE sales_lines (
    order_id INTEGER NOT NULL REFERENCES sales_orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL, unit_price_kurus INTEGER NOT NULL
);
CREATE TABLE purchase_orders (
    id INTEGER PRIMARY KEY, order_date TEXT NOT NULL,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id)
);
CREATE TABLE purchase_lines (
    order_id INTEGER NOT NULL REFERENCES purchase_orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL, unit_price_kurus INTEGER NOT NULL
);
CREATE TABLE stock_movements (
    id INTEGER PRIMARY KEY, movement_date TEXT NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('acilis', 'alis', 'satis'))
);
CREATE TABLE invoices (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES sales_orders(id),
    invoice_date TEXT NOT NULL, due_date TEXT NOT NULL,
    amount_kurus INTEGER NOT NULL, paid_date TEXT
);
CREATE TABLE venue_bookings (
    id INTEGER PRIMARY KEY, branch_id INTEGER NOT NULL REFERENCES branches(id),
    event_date TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('dugun', 'nisan', 'kurumsal', 'mezuniyet')),
    guests INTEGER NOT NULL, revenue_kurus INTEGER NOT NULL
);
CREATE INDEX sales_orders_date ON sales_orders(order_date);
CREATE INDEX sales_lines_order ON sales_lines(order_id);
CREATE INDEX stock_movements_product ON stock_movements(product_id);
"""

BRANCHES = [
    ("Kütahya Merkez Depo", "Kütahya", "depo"),
    ("Bursa Mağaza", "Bursa", "magaza"),
    ("Kütahya Mağaza", "Kütahya", "magaza"),
    ("Bandırma Mağaza", "Bandırma", "magaza"),
    ("Aurora Bahçe", "Bursa", "mekan"),
    ("Aurora Köşk", "Kütahya", "mekan"),
]
SUPPLIERS = [
    ("Kuzeyrüzgâr Ambalaj", "Eskişehir"),
    ("Değirmenönü Kırtasiye", "Bursa"),
    ("Çınaraltı Hırdavat", "Kütahya"),
    ("Yıldıztepe Gıda", "Balıkesir"),
    ("Akçağlayan Temizlik", "Bilecik"),
    ("Özışık Elektrik", "Afyonkarahisar"),
    ("Gökçeöz Mobilya Aksesuar", "Bandırma"),
]
# name, category, unit, list price in TL, supplier index, how many sell on an ordinary day
PRODUCTS = [
    ("Oluklu mukavva koli 40x30x25", "Ambalaj", "adet", 24.90, 0, 60),
    ("Streç film 50 cm", "Ambalaj", "rulo", 289.00, 0, 9),
    ("Koli bandı 45 mm", "Ambalaj", "adet", 42.50, 0, 30),
    ("Balonlu naylon 1 m", "Ambalaj", "rulo", 365.00, 0, 5),
    ("A4 fotokopi kâğıdı", "Kırtasiye", "paket", 179.00, 1, 22),
    ("Tükenmez kalem mavi 50'li", "Kırtasiye", "kutu", 115.00, 1, 8),
    ("Klasör geniş", "Kırtasiye", "adet", 58.00, 1, 14),
    ("Çelik dübel 10x100", "Hırdavat", "kutu", 329.00, 2, 6),
    ("Ahşap vidası 4x40", "Hırdavat", "kg", 129.00, 2, 11),
    ("Silikon şeffaf", "Hırdavat", "adet", 96.00, 2, 13),
    ("Matkap ucu seti", "Hırdavat", "set", 445.00, 2, 3),
    ("Şeker 25 kg", "Gıda", "çuval", 1590.00, 3, 4),
    ("Ayçiçek yağı 18 L", "Gıda", "teneke", 1890.00, 3, 5),
    ("Pirinç baldo 25 kg", "Gıda", "çuval", 2140.00, 3, 3),
    ("Çay 5 kg", "Gıda", "paket", 1275.00, 3, 4),
    ("Yüzey temizleyici 5 L", "Temizlik", "bidon", 219.00, 4, 10),
    ("Kâğıt havlu 6'lı", "Temizlik", "koli", 415.00, 4, 9),
    ("Sıvı sabun 5 L", "Temizlik", "bidon", 189.00, 4, 8),
    ("Çöp torbası jumbo", "Temizlik", "koli", 268.00, 4, 7),
    ("LED ampul 9 W", "Elektrik", "adet", 56.00, 5, 25),
    ("Uzatma kablosu 5 m", "Elektrik", "adet", 249.00, 5, 6),
    ("Priz topraklı", "Elektrik", "adet", 78.00, 5, 12),
    ("Menteşe 35 mm frenli", "Mobilya Aksesuar", "adet", 31.50, 6, 70),
    ("Kulp 128 mm mat siyah", "Mobilya Aksesuar", "adet", 49.90, 6, 45),
    ("Çekmece rayı 45 cm", "Mobilya Aksesuar", "takım", 164.00, 6, 18),
    ("Raf pimi 5 mm 100'lü", "Mobilya Aksesuar", "paket", 72.00, 6, 9),
]
RUNS_LOW = {"Streç film 50 cm", "Şeker 25 kg", "Çekmece rayı 45 cm"}
PRICE_JUMP = ("Ayçiçek yağı 18 L", date(2026, 11, 1), 1.18)
FIRST = ["Yılmaz", "Demir", "Kaya", "Şahin", "Çelik", "Arslan", "Doğan", "Aydın", "Öztürk", "Koç"]
TRADE = ["Market", "Yapı", "Ofis", "Otel", "Restoran", "Mobilya", "Tekstil", "Lojistik", "Kafe"]
CITIES = ["Bursa", "Kütahya", "Bandırma", "Eskişehir", "Balıkesir", "Bilecik", "Uşak"]
# How busy each month is compared to an ordinary one.
SEASON = [0.8, 0.85, 0.95, 1.0, 1.1, 1.15, 1.05, 1.0, 1.15, 1.2, 1.25, 1.3]
VENUE_SEASON = [0.2, 0.2, 0.4, 0.8, 1.6, 2.2, 2.4, 2.3, 1.8, 0.9, 0.4, 0.3]


def _kurus(lira: float) -> int:
    return round(lira * 100)


def build(path: Path, seed: int = SEED) -> None:
    """Write the company into `path`, replacing what is there."""
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)

    db.executemany("INSERT INTO branches (name, city, kind) VALUES (?, ?, ?)", BRANCHES)
    db.executemany("INSERT INTO suppliers (name, city) VALUES (?, ?)", SUPPLIERS)
    customers = []
    for index in range(80):
        segment = rng.choices(["perakende", "toptan", "kurumsal"], [5, 3, 2])[0]
        name = f"{rng.choice(FIRST)} {rng.choice(TRADE)} {index + 1:02d}"
        customers.append((name, rng.choice(CITIES), segment))
    db.executemany("INSERT INTO customers (name, city, segment) VALUES (?, ?, ?)", customers)
    for name, category, unit, price, supplier, daily in PRODUCTS:
        db.execute(
            "INSERT INTO products (name, category, unit, list_price_kurus, supplier_id, min_stock)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (name, category, unit, _kurus(price), supplier + 1, daily * 5),
        )

    shops = [index + 1 for index, branch in enumerate(BRANCHES) if branch[2] == "magaza"]
    venues = [index + 1 for index, branch in enumerate(BRANCHES) if branch[2] == "mekan"]
    stock = {}
    for product_id, product in enumerate(PRODUCTS, 1):
        stock[product_id] = product[5] * 21
        db.execute(
            "INSERT INTO stock_movements (movement_date, product_id, quantity, kind)"
            " VALUES (?, ?, ?, 'acilis')",
            (START.isoformat(), product_id, stock[product_id]),
        )

    day = START
    while day <= TODAY:
        iso = day.isoformat()
        busy = SEASON[day.month - 1] * (0.35 if day.weekday() == 6 else 1.0)

        for _ in range(round(rng.uniform(5, 9) * busy)):
            customer_id = rng.randrange(1, len(customers) + 1)
            segment = customers[customer_id - 1][2]
            status = "iptal" if rng.random() < 0.04 else "tamamlandi"
            order_id = db.execute(
                "INSERT INTO sales_orders (order_date, customer_id, branch_id, status)"
                " VALUES (?, ?, ?, ?)",
                (iso, customer_id, rng.choice(shops), status),
            ).lastrowid
            total = 0
            for product_id in rng.sample(
                range(1, len(PRODUCTS) + 1), rng.choice([1, 1, 2, 2, 3, 4])
            ):
                daily = PRODUCTS[product_id - 1][5]
                size = {"perakende": 0.75, "toptan": 3.0, "kurumsal": 1.75}[segment]
                quantity = max(1, round(daily * size * rng.uniform(0.5, 1.5)))
                if status == "tamamlandi":
                    quantity = min(quantity, stock[product_id])
                    if quantity == 0:
                        continue
                    stock[product_id] -= quantity
                    db.execute(
                        "INSERT INTO stock_movements (movement_date, product_id, quantity, kind)"
                        " VALUES (?, ?, ?, 'satis')",
                        (iso, product_id, -quantity),
                    )
                discount = {"perakende": 1.0, "toptan": 0.88, "kurumsal": 0.93}[segment]
                price = round(_kurus(PRODUCTS[product_id - 1][3]) * discount)
                total += quantity * price
                db.execute(
                    "INSERT INTO sales_lines (order_id, product_id, quantity, unit_price_kurus)"
                    " VALUES (?, ?, ?, ?)",
                    (order_id, product_id, quantity, price),
                )
            if status == "tamamlandi" and total:
                due = day + timedelta(days=30)
                late = rng.random()
                paid = None
                if late < 0.80:
                    paid = day + timedelta(days=rng.randrange(1, 30))
                elif late < 0.93:
                    paid = day + timedelta(days=rng.randrange(31, 75))
                db.execute(
                    "INSERT INTO invoices"
                    " (order_id, invoice_date, due_date, amount_kurus, paid_date)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        order_id,
                        iso,
                        due.isoformat(),
                        total,
                        paid.isoformat() if paid and paid <= TODAY else None,
                    ),
                )

        if day.weekday() == 0:  # the buyer places orders on Mondays
            by_supplier: dict[int, list[tuple[int, int, int]]] = {}
            for product_id, (name, _, _, price, supplier, daily) in enumerate(PRODUCTS, 1):
                neglected = name in RUNS_LOW and day > TODAY - timedelta(days=35)
                if stock[product_id] < daily * 25 and not neglected:
                    cost = _kurus(price) * 0.68
                    if name == PRICE_JUMP[0] and day >= PRICE_JUMP[1]:
                        cost *= PRICE_JUMP[2]
                    by_supplier.setdefault(supplier + 1, []).append(
                        (product_id, daily * 21, round(cost))
                    )
            for supplier_id, lines in by_supplier.items():
                order_id = db.execute(
                    "INSERT INTO purchase_orders (order_date, supplier_id) VALUES (?, ?)",
                    (iso, supplier_id),
                ).lastrowid
                for product_id, quantity, cost in lines:
                    stock[product_id] += quantity
                    db.execute(
                        "INSERT INTO purchase_lines"
                        " (order_id, product_id, quantity, unit_price_kurus)"
                        " VALUES (?, ?, ?, ?)",
                        (order_id, product_id, quantity, cost),
                    )
                    db.execute(
                        "INSERT INTO stock_movements (movement_date, product_id, quantity, kind)"
                        " VALUES (?, ?, ?, 'alis')",
                        (iso, product_id, quantity),
                    )

        for venue in venues:
            weekend = 1.0 if day.weekday() >= 5 else 0.12
            if rng.random() < 0.42 * VENUE_SEASON[day.month - 1] * weekend:
                kind = rng.choices(["dugun", "nisan", "kurumsal", "mezuniyet"], [6, 2, 2, 1])[0]
                guests = rng.randrange(8, 60) * 10
                per_guest = {"dugun": 950, "nisan": 720, "kurumsal": 1150, "mezuniyet": 640}[kind]
                db.execute(
                    "INSERT INTO venue_bookings"
                    " (branch_id, event_date, kind, guests, revenue_kurus)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (venue, iso, kind, guests, _kurus(guests * per_guest * rng.uniform(0.9, 1.15))),
                )
        day += timedelta(days=1)

    # The mistakes a tired hand makes: the discount taken twice, a thousand lira too many, a line
    # left out.
    recent = [
        (invoice_id, amount, smallest)
        for invoice_id, amount, smallest in db.execute(
            "SELECT i.id, i.amount_kurus, min(l.quantity * l.unit_price_kurus) FROM invoices i"
            " JOIN sales_lines l ON l.order_id = i.order_id WHERE i.invoice_date >= ?"
            " GROUP BY i.id HAVING count(*) > 1 ORDER BY i.id",
            ((TODAY - timedelta(days=45)).isoformat(),),
        )
    ]
    for (invoice_id, amount, smallest), mistake in zip(
        rng.sample(recent, 3), range(3), strict=True
    ):
        wrong = (round(amount * 0.88), amount + 100_000, amount - smallest)[mistake]
        db.execute("UPDATE invoices SET amount_kurus = ? WHERE id = ?", (wrong, invoice_id))

    db.commit()
    db.close()
