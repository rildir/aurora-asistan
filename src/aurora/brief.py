"""What someone should know this morning, without having to ask.

No model here. Each finding is one fixed query and a sentence built from its rows, so it is
right every time and it can show how it was found.
"""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from aurora.ask.assistant import number
from aurora.ask.describe import day_text

SHOWN = 5  # rows listed under a finding before "and N more"
PRICE_WINDOW_DAYS = 90
PRICE_JUMP = 0.10


@dataclass(frozen=True)
class Finding:
    kind: str
    title: str
    lines: tuple[str, ...]
    sql: str


LOW_STOCK = (
    "SELECT p.name, p.unit, sum(m.quantity) AS stock, p.min_stock FROM stock_movements m"
    " JOIN products p ON p.id = m.product_id GROUP BY p.id HAVING stock < p.min_stock"
    " ORDER BY 1.0 * stock / p.min_stock"
)
OVERDUE = (
    "SELECT c.name, count(*), sum(i.amount_kurus) AS owed, min(i.due_date) FROM invoices i"
    " JOIN sales_orders o ON o.id = i.order_id JOIN customers c ON c.id = o.customer_id"
    " WHERE i.paid_date IS NULL AND i.due_date < :today GROUP BY c.id ORDER BY owed DESC"
)
PRICES = (
    "SELECT p.name, o.order_date, l.unit_price_kurus FROM purchase_lines l"
    " JOIN purchase_orders o ON o.id = l.order_id JOIN products p ON p.id = l.product_id"
    " WHERE o.order_date >= :since ORDER BY p.name, o.order_date"
)
MISMATCHED = (
    "SELECT i.id, c.name, i.invoice_date, i.amount_kurus, t.total FROM invoices i"
    " JOIN (SELECT order_id, sum(quantity * unit_price_kurus) AS total FROM sales_lines"
    " GROUP BY order_id) t ON t.order_id = i.order_id"
    " JOIN sales_orders o ON o.id = i.order_id JOIN customers c ON c.id = o.customer_id"
    " WHERE i.amount_kurus != t.total ORDER BY i.invoice_date DESC"
)


def _shown(lines: list[str], what: str) -> tuple[str, ...]:
    if len(lines) <= SHOWN:
        return tuple(lines)
    return (*lines[:SHOWN], f"ve {len(lines) - SHOWN} {what} daha")


def _low_stock(db: sqlite3.Connection, today: date) -> Finding | None:
    rows = db.execute(LOW_STOCK).fetchall()
    if not rows:
        return None
    lines = [f"{name}: {stock} {unit} kaldı, asgari {low}" for name, unit, stock, low in rows]
    return Finding(
        "low_stock", f"{len(rows)} ürün asgari stoğun altında", _shown(lines, "ürün"), LOW_STOCK
    )


def _overdue(db: sqlite3.Connection, today: date) -> Finding | None:
    rows = db.execute(OVERDUE, {"today": today.isoformat()}).fetchall()
    if not rows:
        return None
    lines = [
        f"{name}: {count} fatura, {number(owed, 'kurus')},"
        f" en eskisi {(today - date.fromisoformat(due)).days} gün gecikmiş"
        for name, count, owed, due in rows
    ]
    total = number(sum(row[2] for row in rows), "kurus")
    return Finding(
        "overdue",
        f"{len(rows)} müşteride vadesi geçmiş {total} alacak var",
        _shown(lines, "müşteri"),
        OVERDUE,
    )


def _price_jumps(db: sqlite3.Connection, today: date) -> Finding | None:
    since = today - timedelta(days=PRICE_WINDOW_DAYS)
    bought: dict[str, list[tuple[str, int]]] = {}
    for name, day, price in db.execute(PRICES, {"since": since.isoformat()}):
        bought.setdefault(name, []).append((day, price))
    lines = []
    for name, purchases in bought.items():
        before, now = purchases[0][1], purchases[-1][1]
        if now < before * (1 + PRICE_JUMP):
            continue
        first = next(day for day, price in purchases if price == now)
        lines.append(
            f"{name}: {number(before, 'kurus')} iken {number(now, 'kurus')} oldu,"
            f" %{round((now / before - 1) * 100)} artış,"
            f" {day_text(date.fromisoformat(first))} alımından beri"
        )
    if not lines:
        return None
    return Finding(
        "price_jump",
        f"{len(lines)} üründe alış fiyatı son {PRICE_WINDOW_DAYS} günde"
        f" %{round(PRICE_JUMP * 100)} veya daha fazla arttı",
        _shown(lines, "ürün"),
        PRICES,
    )


def _mismatched(db: sqlite3.Connection, today: date) -> Finding | None:
    rows = db.execute(MISMATCHED).fetchall()
    if not rows:
        return None
    lines = [
        f"Fatura {invoice} ({name}, {day_text(date.fromisoformat(day))}):"
        f" fatura {number(amount, 'kurus')}, sipariş {number(total, 'kurus')},"
        f" fark {number(amount - total, 'kurus')}"
        for invoice, name, day, amount, total in rows
    ]
    return Finding(
        "invoice_mismatch",
        f"{len(rows)} faturanın tutarı siparişiyle uyuşmuyor",
        _shown(lines, "fatura"),
        MISMATCHED,
    )


CHECKS: tuple[Callable[[sqlite3.Connection, date], Finding | None], ...] = (
    _low_stock,
    _overdue,
    _price_jumps,
    _mismatched,
)


def brief(db: sqlite3.Connection, today: date) -> list[Finding]:
    found = (check(db, today) for check in CHECKS)
    return [finding for finding in found if finding is not None]


def as_text(findings: list[Finding], today: date) -> str:
    if not findings:
        return f"{day_text(today)}: bugün dikkat isteyen bir şey görünmüyor."
    parts = [f"{day_text(today)} sabahı, bakılması gereken {len(findings)} konu"]
    for finding in findings:
        parts.append("\n".join([finding.title, *(f"  - {line}" for line in finding.lines)]))
    return "\n\n".join(parts)
