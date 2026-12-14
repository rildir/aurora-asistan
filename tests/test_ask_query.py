import sqlite3
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest

from aurora.ask import METRICS, Filter, Period, Plan, PlanError, run_plan
from aurora.ask.query import open_read_only
from aurora.demo import TODAY, build


@pytest.fixture(scope="module")
def db(tmp_path_factory: pytest.TempPathFactory) -> Iterator[sqlite3.Connection]:
    path = tmp_path_factory.mktemp("ask") / "aurora.sqlite3"
    build(path)
    connection = open_read_only(path)
    yield connection
    connection.close()


def one(db: sqlite3.Connection, sql: str) -> Any:
    return db.execute(sql).fetchone()[0]


def test_every_metric_runs_alone_and_with_each_of_its_dimensions(db: sqlite3.Connection) -> None:
    for metric in METRICS.values():
        assert run_plan(db, Plan(metric=metric.name), TODAY).rows[0][0] is not None
        for dimension in metric.dimensions:
            answer = run_plan(db, Plan(metric=metric.name, group_by=(dimension,)), TODAY)
            assert answer.rows, (metric.name, dimension)
            assert len(answer.columns) == 2


def test_revenue_this_month_is_the_sum_of_completed_december_lines(db: sqlite3.Connection) -> None:
    answer = run_plan(db, Plan(metric="ciro", period=Period(kind="bu_ay")), TODAY)
    expected = one(
        db,
        "SELECT sum(l.quantity * l.unit_price_kurus) FROM sales_lines l"
        " JOIN sales_orders o ON o.id = l.order_id"
        " WHERE o.status = 'tamamlandi' AND o.order_date BETWEEN '2026-12-01' AND '2026-12-13'",
    )
    assert answer.rows == ((expected,),)
    assert (answer.unit, answer.params) == ("kurus", {"start": "2026-12-01", "end": "2026-12-13"})


def test_branches_come_back_best_first_and_add_up_to_the_total(db: sqlite3.Connection) -> None:
    by_branch = run_plan(db, Plan(metric="ciro", group_by=("sube",)), TODAY)
    values = [row[1] for row in by_branch.rows]
    assert values == sorted(values, reverse=True)
    assert sum(values) == run_plan(db, Plan(metric="ciro"), TODAY).rows[0][0]
    assert by_branch.columns == ("Şube", "Satış cirosu")


def test_months_come_back_in_calendar_order_unless_a_sort_is_asked(db: sqlite3.Connection) -> None:
    by_month = run_plan(db, Plan(metric="mekan_cirosu", group_by=("ay",)), TODAY)
    months = [row[0] for row in by_month.rows]
    assert months == sorted(months)
    best = run_plan(db, Plan(metric="mekan_cirosu", group_by=("ay",), sort="desc", limit=1), TODAY)
    assert best.rows[0][0] in {"2026-06", "2026-07", "2026-08"}


def test_a_filter_finds_the_stored_value_whatever_the_spelling(db: sqlite3.Connection) -> None:
    plan = Plan(metric="ciro", filters=(Filter(dimension="sube", value="bursa magaza"),))
    answer = run_plan(db, plan, TODAY)
    assert answer.params == {"f0": "Bursa Mağaza"}
    assert "Bursa" not in answer.sql  # values travel as parameters, never inside the SQL text


def test_an_unknown_or_ambiguous_value_is_refused_not_guessed(db: sqlite3.Connection) -> None:
    with pytest.raises(PlanError, match="bulunamadı"):
        run_plan(
            db, Plan(metric="ciro", filters=(Filter(dimension="sube", value="Ankara"),)), TODAY
        )
    with pytest.raises(PlanError, match="birden çok"):
        run_plan(
            db, Plan(metric="ciro", filters=(Filter(dimension="sube", value="mağaza"),)), TODAY
        )


@pytest.mark.parametrize(
    "plan",
    [
        Plan(metric="kar"),
        Plan(metric="stok", group_by=("sube",)),
        Plan(metric="stok", period=Period(kind="bu_ay")),
        Plan(metric="ciro", group_by=("ay", "sube", "urun")),
        Plan(metric="ciro", filters=(Filter(dimension="tedarikci", value="x"),)),
        Plan(metric="ciro", period=Period(kind="ay")),
    ],
)
def test_a_plan_outside_the_catalog_is_refused(db: sqlite3.Connection, plan: Plan) -> None:
    with pytest.raises(PlanError):
        run_plan(db, plan, TODAY)


def test_the_price_jump_shows_in_the_monthly_average(db: sqlite3.Connection) -> None:
    plan = Plan(
        metric="ortalama_alis_fiyati",
        group_by=("ay",),
        filters=(Filter(dimension="urun", value="ayçiçek"),),
    )
    by_month = dict(run_plan(db, plan, TODAY).rows)
    assert by_month["2026-11"] / by_month["2026-10"] == pytest.approx(1.18, abs=0.001)


def test_overdue_is_part_of_open_receivables(db: sqlite3.Connection) -> None:
    open_total = run_plan(db, Plan(metric="acik_alacak"), TODAY).rows[0][0]
    overdue = run_plan(db, Plan(metric="vadesi_gecmis_alacak"), TODAY).rows[0][0]
    assert 0 < overdue < open_total


def test_the_connection_cannot_change_anything(db: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM sales_orders")


@pytest.mark.parametrize(
    ("period", "expected"),
    [
        (Period(kind="gecen_ay"), (date(2026, 11, 1), date(2026, 11, 30))),
        (Period(kind="bu_yil"), (date(2026, 1, 1), date(2026, 12, 13))),
        (Period(kind="son_7_gun"), (date(2026, 12, 7), date(2026, 12, 13))),
        (Period(kind="ay", month=2), (date(2026, 2, 1), date(2026, 2, 28))),
        (Period(kind="ay", month=12), (date(2026, 12, 1), date(2026, 12, 31))),
        (Period(), None),
    ],
)
def test_periods_become_first_and_last_day(period: Period, expected: Any) -> None:
    assert period.dates(TODAY) == expected
