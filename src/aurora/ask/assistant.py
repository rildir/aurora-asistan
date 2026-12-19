"""Ask a question, get an answer with its proof, or a plain reason why not."""

import sqlite3
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal

from aurora.ask.linking import asks_to_change, mentions, not_recorded, refers_back
from aurora.ask.mend import mend
from aurora.ask.plan import Plan, PlanError
from aurora.ask.planner import NoPlan, make_plan
from aurora.ask.query import Answer, run_plan
from aurora.ask.verify import answers_it, calculation_text
from aurora.llm import TextModel
from aurora.timing import step

Ended = Literal[
    "asks_to_change",
    "refers_back",
    "not_recorded",
    "no_plan",
    "plan_error",
    "not_what_was_asked",
    "answered",
    "rule_answered",
    "rule_not_covered",
]


@dataclass(frozen=True)
class Refusal:
    reason: str


@dataclass(frozen=True)
class Trace:
    """Where a question went. `picked` is the model's plan, `ran` is the plan after mending."""

    question: str
    ended: Ended
    picked: Plan | None = None
    ran: Plan | None = None
    rows: int | None = None
    reason: str | None = None


def second_look(
    answer: Answer, trace: Trace, checker: TextModel, today: date
) -> tuple[Answer | Refusal, Trace]:
    """Let a second model say whether the calculation is what the question asked for."""
    with step("check"):
        right = answers_it(trace.question, answer, checker, today)
    if right:
        return answer, trace
    reason = "Bunu tam karşılayan bir hesabım yok. En yakını şuydu: " + calculation_text(
        answer, today
    )
    return Refusal(reason), replace(trace, ended="not_what_was_asked", reason=reason)


def ask_traced(
    question: str,
    model: TextModel,
    db: sqlite3.Connection,
    today: date,
    checker: TextModel | None = None,
) -> tuple[Answer | Refusal, Trace]:
    """`checker`: a second, usually larger model that looks at the finished calculation."""

    def refuse(ended: Ended, reason: str, picked: Plan | None = None) -> tuple[Refusal, Trace]:
        return Refusal(reason), Trace(question, ended, picked, reason=reason)

    if asks_to_change(question):
        return refuse(
            "asks_to_change",
            "Ben veriyi yalnızca okuyabilirim. Kayıt ekleyemem, değiştiremem, silemem.",
        )
    if refers_back(question):
        return refuse(
            "refers_back",
            "Önceki cevabı hatırlamıyorum, her soruyu tek başına okuyorum."
            " Neyi kastettiğini sorunun içine yazarsan bakarım.",
        )
    missing = not_recorded(question)
    if missing is not None:
        return refuse("not_recorded", missing)
    with step("lookup"):
        known = mentions(db, question)
    with step("plan"):
        plan = make_plan(question, model, today, known)
    if isinstance(plan, NoPlan):
        return refuse("no_plan", plan.reason)
    try:
        with step("query"):
            answer = run_plan(db, mend(db, plan, question, known), today)
    except PlanError as error:
        return refuse("plan_error", str(error), plan)
    trace = Trace(question, "answered", plan, answer.plan, len(answer.rows))
    return (answer, trace) if checker is None else second_look(answer, trace, checker, today)


def ask(
    question: str,
    model: TextModel,
    db: sqlite3.Connection,
    today: date,
    checker: TextModel | None = None,
) -> Answer | Refusal:
    return ask_traced(question, model, db, today, checker)[0]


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
