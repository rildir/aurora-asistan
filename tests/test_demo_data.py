import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from aurora.demo import TODAY, build


@pytest.fixture(scope="module")
def db(tmp_path_factory: pytest.TempPathFactory) -> Iterator[sqlite3.Connection]:
    path = tmp_path_factory.mktemp("demo") / "aurora.sqlite3"
    build(path)
    connection = sqlite3.connect(path)
    yield connection
    connection.close()


def one(db: sqlite3.Connection, sql: str) -> int:
    return int(db.execute(sql).fetchone()[0])


def test_the_same_seed_builds_the_same_company(tmp_path: Path) -> None:
    build(tmp_path / "a.sqlite3")
    build(tmp_path / "b.sqlite3")
    dump = [
        list(sqlite3.connect(tmp_path / name).iterdump()) for name in ("a.sqlite3", "b.sqlite3")
    ]
    assert dump[0] == dump[1]


def test_there_is_a_year_of_business_and_nothing_after_today(db: sqlite3.Connection) -> None:
    assert one(db, "SELECT count(*) FROM sales_orders") > 2000
    assert one(db, "SELECT count(DISTINCT substr(order_date, 1, 7)) FROM sales_orders") == 12
    assert db.execute("SELECT max(order_date) FROM sales_orders").fetchone()[0] <= TODAY.isoformat()
    assert one(db, f"SELECT count(*) FROM invoices WHERE paid_date > '{TODAY.isoformat()}'") == 0


def test_stock_never_goes_below_zero(db: sqlite3.Connection) -> None:
    running: dict[int, int] = {}
    for product_id, quantity in db.execute(
        "SELECT product_id, quantity FROM stock_movements ORDER BY id"
    ):
        running[product_id] = running.get(product_id, 0) + quantity
        assert running[product_id] >= 0


def test_an_invoice_is_the_sum_of_its_order_lines_except_the_three_planted(
    db: sqlite3.Connection,
) -> None:
    assert (
        one(
            db,
            "SELECT count(*) FROM invoices i WHERE amount_kurus !="
            " (SELECT sum(quantity * unit_price_kurus)"
            " FROM sales_lines l WHERE l.order_id = i.order_id)",
        )
        == 3
    )
    assert one(db, "SELECT count(*) FROM invoices WHERE amount_kurus <= 0") == 0
    assert (
        one(
            db,
            "SELECT count(*) FROM invoices i JOIN sales_orders o ON o.id = i.order_id"
            " WHERE o.status = 'iptal'",
        )
        == 0
    )


def test_the_three_neglected_products_end_below_their_minimum(db: sqlite3.Connection) -> None:
    low = {
        row[0]
        for row in db.execute(
            "SELECT p.name FROM products p JOIN stock_movements m ON m.product_id = p.id"
            " GROUP BY p.id HAVING sum(m.quantity) < p.min_stock"
        )
    }
    assert low == {"Streç film 50 cm", "Şeker 25 kg", "Çekmece rayı 45 cm"}


def test_sunflower_oil_costs_18_percent_more_from_november(db: sqlite3.Connection) -> None:
    prices = [
        row[0]
        for row in db.execute(
            "SELECT DISTINCT l.unit_price_kurus FROM purchase_lines l"
            " JOIN products p ON p.id = l.product_id"
            " JOIN purchase_orders o ON o.id = l.order_id"
            " WHERE p.name = 'Ayçiçek yağı 18 L' ORDER BY o.order_date"
        )
    ]
    assert len(prices) == 2
    assert prices[1] / prices[0] == pytest.approx(1.18, abs=0.001)


def test_some_invoices_are_more_than_a_month_overdue(db: sqlite3.Connection) -> None:
    overdue = one(
        db,
        "SELECT count(*) FROM invoices WHERE paid_date IS NULL"
        f" AND julianday('{TODAY.isoformat()}') - julianday(due_date) > 30",
    )
    assert 20 < overdue < 400


def test_venues_are_busiest_in_summer(db: sqlite3.Connection) -> None:
    by_month = dict(
        db.execute("SELECT substr(event_date, 6, 2), count(*) FROM venue_bookings GROUP BY 1")
    )
    assert max(by_month, key=lambda month: by_month[month]) in {"06", "07", "08"}
    assert by_month["07"] > 3 * by_month.get("01", 0)
