import sqlite3
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from aurora.ask.query import open_read_only
from aurora.brief import Finding, as_text, brief
from aurora.cli import main
from aurora.demo import TODAY, build
from aurora.demo.data import SCHEMA


@pytest.fixture(scope="module")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("brief") / "aurora.sqlite3"
    build(path)
    return path


@pytest.fixture(scope="module")
def found(db_path: Path) -> Iterator[dict[str, Finding]]:
    db = open_read_only(db_path)
    yield {finding.kind: finding for finding in brief(db, TODAY)}
    db.close()


def test_it_finds_everything_that_was_planted(found: dict[str, Finding]) -> None:
    assert list(found) == ["low_stock", "overdue", "price_jump", "invoice_mismatch"]


def test_the_three_neglected_products_are_named_emptiest_first(found: dict[str, Finding]) -> None:
    low = found["low_stock"]
    assert low.title == "3 ürün asgari stoğun altında"
    assert {line.split(":")[0] for line in low.lines} == {
        "Streç film 50 cm",
        "Şeker 25 kg",
        "Çekmece rayı 45 cm",
    }
    assert low.lines[-1].startswith("Şeker 25 kg")


def test_overdue_money_adds_up_to_what_the_invoices_say(
    found: dict[str, Finding], db_path: Path
) -> None:
    db = sqlite3.connect(db_path)
    customers, kurus = db.execute(
        "SELECT count(DISTINCT o.customer_id), sum(i.amount_kurus) FROM invoices i"
        " JOIN sales_orders o ON o.id = i.order_id WHERE i.paid_date IS NULL AND i.due_date < ?",
        (TODAY.isoformat(),),
    ).fetchone()
    whole, cents = divmod(kurus, 100)
    title = found["overdue"].title
    assert title.startswith(f"{customers} müşteride")
    assert f"{whole:,}".replace(",", ".") + f",{cents:02d} TL" in title
    assert len(found["overdue"].lines) == 6
    assert found["overdue"].lines[-1] == f"ve {customers - 5} müşteri daha"


def test_only_sunflower_oil_got_dearer(found: dict[str, Finding]) -> None:
    (line,) = found["price_jump"].lines
    assert line.startswith("Ayçiçek yağı 18 L")
    assert "%18 artış" in line


def test_each_wrong_invoice_shows_both_amounts_and_the_gap(found: dict[str, Finding]) -> None:
    wrong = found["invoice_mismatch"]
    assert wrong.title == "3 faturanın tutarı siparişiyle uyuşmuyor"
    assert any("fark 1.000,00 TL" in line for line in wrong.lines)
    assert sum("fark -" in line for line in wrong.lines) == 2


def test_every_finding_carries_the_query_that_found_it(
    found: dict[str, Finding], db_path: Path
) -> None:
    db = open_read_only(db_path)
    since = (TODAY - timedelta(days=90)).isoformat()
    for finding in found.values():
        names = {"today": TODAY.isoformat(), "since": since}
        used = {name: value for name, value in names.items() if f":{name}" in finding.sql}
        assert db.execute(finding.sql, used).fetchall()
    db.close()


def test_a_quiet_company_gets_one_calm_line() -> None:
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    assert brief(db, TODAY) == []
    assert as_text([], TODAY) == "13 Aralık 2026: bugün dikkat isteyen bir şey görünmüyor."


def test_the_command_prints_the_findings(db_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["brief", "--db", str(db_path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("13 Aralık 2026 sabahı, bakılması gereken 4 konu")
    assert "  - Ayçiçek yağı 18 L" in out
    assert "SELECT" not in out
