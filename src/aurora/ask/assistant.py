"""Ask a question, get an answer with its proof, or a plain reason why not."""

import sqlite3
from dataclasses import dataclass
from datetime import date

from aurora.ask.linking import asks_to_change, mentions, not_recorded
from aurora.ask.mend import mend
from aurora.ask.plan import PlanError
from aurora.ask.planner import NoPlan, make_plan
from aurora.ask.query import Answer, run_plan
from aurora.ask.verify import answers_it, calculation_text
from aurora.llm import TextModel


@dataclass(frozen=True)
class Refusal:
    reason: str


def ask(question: str, model: TextModel, db: sqlite3.Connection, today: date) -> Answer | Refusal:
    if asks_to_change(question):
        return Refusal("Ben veriyi yalnızca okuyabilirim. Kayıt ekleyemem, değiştiremem, silemem.")
    missing = not_recorded(question)
    if missing is not None:
        return Refusal(missing)
    known = mentions(db, question)
    plan = make_plan(question, model, today, known)
    if isinstance(plan, NoPlan):
        return Refusal(plan.reason)
    try:
        answer = run_plan(db, mend(db, plan, question, known), today)
    except PlanError as error:
        return Refusal(str(error))
    if not answers_it(question, answer, model, today):
        nearest = calculation_text(answer, today)
        return Refusal(f"Bunu tam karşılayan bir hesabım yok. En yakını şuydu: {nearest}")
    return answer


def number(value: object, unit: str) -> str:
    if value is None:
        return "-"
    if unit == "kurus":
        whole, cents = f"{int(round(float(str(value)))) / 100:,.2f}".split(".")
        return f"{whole.replace(',', '.')},{cents} TL"
    return f"{value:,}".replace(",", ".") if isinstance(value, int) else str(value)


def as_text(answer: Answer) -> str:
    """A plain table for the terminal, followed by what was run."""
    rows = [
        (*(str(cell) for cell in row[:-1]), number(row[-1], answer.unit)) for row in answer.rows
    ]
    table = [answer.columns, *rows]
    widths = [max(len(line[index]) for line in table) for index in range(len(answer.columns))]
    lines = [
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True))
        for line in table
    ]
    lines.insert(1, "  ".join("-" * width for width in widths))
    if not rows:
        lines.append("(kayıt yok)")
    return (
        "\n".join(line.rstrip() for line in lines)
        + f"\n\nSorgu: {answer.sql}\nDeğerler: {answer.params}"
    )
