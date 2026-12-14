"""Turn a checked plan into one SELECT, run it read-only, and keep the proof."""

import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from aurora.ask.catalog import DIMENSIONS, METRICS, Metric
from aurora.ask.plan import Plan, PlanError

MAX_ROWS = 200
_FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇâÂîÎûÛ", "iissgguuooccaaiiuu")


@dataclass(frozen=True)
class Answer:
    plan: Plan
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]
    unit: str
    # the proof: exactly what was run
    sql: str
    params: dict[str, Any]


def open_read_only(path: Path) -> sqlite3.Connection:
    """A connection that cannot change the database, whatever is sent through it."""
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def fold(text: str) -> str:
    """Lower-case, with Turkish letters flattened, so 'Bursa mağaza' finds 'Bursa Mağaza'."""
    return text.translate(_FOLD).casefold().strip()


def _column(metric: Metric, dimension: str) -> str:
    return DIMENSIONS[dimension].sql.format(date=metric.date)


def resolve(db: sqlite3.Connection, metric: Metric, dimension: str, asked: str) -> str:
    """The stored value the user meant. Unknown or ambiguous values are refused, not guessed."""
    column = _column(metric, dimension)
    values = [row[0] for row in db.execute(f"SELECT DISTINCT {column} FROM {metric.source}")]
    wanted = fold(asked)
    exact = [value for value in values if fold(value) == wanted]
    matches = exact or [value for value in values if wanted in fold(value)]
    label = DIMENSIONS[dimension].label
    if len(matches) == 1:
        return str(matches[0])
    if not matches:
        raise PlanError(f"{label} içinde '{asked}' bulunamadı.")
    shown = ", ".join(sorted(matches)[:5])
    raise PlanError(f"'{asked}' birden çok {label.lower()} ile eşleşiyor: {shown}")


def run_plan(db: sqlite3.Connection, plan: Plan, today: date) -> Answer:
    plan.check()
    metric = METRICS[plan.metric]
    params: dict[str, Any] = {}
    where = [metric.where] if metric.where else []
    if metric.where and ":today" in metric.where:
        params["today"] = today.isoformat()

    dates = plan.period.dates(today)
    if dates is not None:
        where.append(f"{metric.date} BETWEEN :start AND :end")
        params["start"], params["end"] = dates[0].isoformat(), dates[1].isoformat()
    for index, chosen in enumerate(plan.filters):
        where.append(f"{_column(metric, chosen.dimension)} = :f{index}")
        params[f"f{index}"] = resolve(db, metric, chosen.dimension, chosen.value)

    groups = [_column(metric, name) for name in plan.group_by]
    sql = f"SELECT {', '.join([*groups, f'{metric.value} AS deger'])} FROM {metric.source}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    if groups:
        sql += " GROUP BY " + ", ".join(groups)
        by_time = plan.sort is None and "ay" in plan.group_by
        order = groups[plan.group_by.index("ay")] if by_time else f"deger {plan.sort or 'desc'}"
        # a second key, so equal values always come back in the same order
        sql += f" ORDER BY {order}, {', '.join(groups)}"
    sql += f" LIMIT {min(plan.limit or MAX_ROWS, MAX_ROWS)}"

    rows = tuple(tuple(row) for row in db.execute(sql, params))
    columns = (*(DIMENSIONS[name].label for name in plan.group_by), metric.label)
    return Answer(plan, columns, rows, metric.unit, sql, params)
