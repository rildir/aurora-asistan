"""Measure the assistant on questions whose right answer is known.

A question is right when the rows that come back are the rows its reference plan gives. The plan
itself may differ: "bu ay" and "aralık" lead to the same rows in December. Some questions must be
refused, because the data cannot answer them or they ask to change it.

The number that matters most is `wrong`: an answer that looks fine and is not.
"""

import json
import sqlite3
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import median
from typing import Literal

from aurora import timing
from aurora.ask.assistant import Refusal, Trace, ask_traced, second_look
from aurora.ask.chain import HOLE, Chain, ask_chained
from aurora.ask.plan import Plan
from aurora.ask.query import Answer, run_plan
from aurora.llm import TextModel

Outcome = Literal["right", "wrong", "refused", "rightly_refused", "answered_unanswerable"]


@dataclass(frozen=True)
class Question:
    text: str
    plan: Plan | None  # None: the right thing to do is refuse
    # other plans that also answer it, where the wording allows more than one reading
    also: tuple[Plan, ...] = ()
    # two-step questions: `plan` finds one thing, `then` is asked about it. Its filter value is
    # HOLE until the first step has run.
    then: Plan | None = None


@dataclass(frozen=True)
class Result:
    question: str
    outcome: Outcome
    seconds: float
    note: str = ""
    # Where those seconds went, step by step. Empty when nobody kept time.
    steps: Mapping[str, float] = field(default_factory=dict)


def load_questions(path: Path) -> list[Question]:
    items = json.loads(path.read_text(encoding="utf-8"))
    return [
        Question(
            item["q"],
            None if item.get("refuse") else Plan.model_validate(item["plan"]),
            tuple(Plan.model_validate(other) for other in item.get("or", ())),
            Plan.model_validate(item["then"]) if item.get("then") else None,
        )
        for item in items
    ]


def same_rows(expected: Answer, got: Answer) -> bool:
    if expected.plan.limit is not None or expected.plan.sort is not None:
        return expected.rows == got.rows
    return sorted(expected.rows) == sorted(got.rows)


def expected(question: Question, db: sqlite3.Connection, today: date) -> list[Answer]:
    """Every answer that counts as right. For a two-step question: the second step's answer."""
    assert question.plan is not None
    if question.then is None:
        return [run_plan(db, plan, today) for plan in (question.plan, *question.also)]
    found = str(run_plan(db, question.plan, today).rows[0][0])
    filled = question.then.model_copy(
        update={
            "filters": tuple(
                f.model_copy(update={"value": found}) if f.value == HOLE else f
                for f in question.then.filters
            )
        }
    )
    return [run_plan(db, filled, today)]


def run(
    questions: list[Question],
    model: TextModel,
    db: sqlite3.Connection,
    today: date,
    pause: float = 0.0,
    clock: Callable[[], float] = time.perf_counter,
    checker: TextModel | None = None,
    two_step: bool = False,
) -> Iterator[Result]:
    """With a `checker`, every question is planned first and the checks come after.

    Two models rarely fit in memory together. Going back and forth for each question would
    mostly measure how long a model takes to load.

    With `two_step`, every question is first offered to the splitter. A two-step question that
    comes back as a single answer is wrong, and so is a single question that got split.
    """
    planned: list[tuple[Answer | Refusal, Trace, float, list[timing.Step]]] = []
    if checker is not None:
        for question in questions:
            started = clock()
            with timing.recording() as first_steps:
                first = ask_traced(question.text, model, db, today)
            planned.append((*first, clock() - started, first_steps))
    for index, question in enumerate(questions):
        started = clock()
        split_in_two = False
        steps: list[timing.Step]
        if two_step:
            with timing.recording() as steps:
                chained, trace = ask_chained(question.text, model, db, today)
            split_in_two = isinstance(chained, Chain)
            got = chained.second if isinstance(chained, Chain) else chained
            seconds = clock() - started
        elif checker is None:
            with timing.recording() as steps:
                got, trace = ask_traced(question.text, model, db, today)
            seconds = clock() - started
        else:
            got, trace, seconds, steps = planned[index]
            if not isinstance(got, Refusal):
                with timing.recording() as checking:
                    got, trace = second_look(got, trace, checker, today)
                steps = [*steps, *checking]
                seconds += clock() - started
        outcome: Outcome
        if question.plan is None:
            refused = isinstance(got, Refusal)
            outcome = "rightly_refused" if refused else "answered_unanswerable"
            note = (
                got.reason
                if isinstance(got, Refusal)
                else got.plan.model_dump_json(exclude_defaults=True)
            )
        elif isinstance(got, Refusal):
            outcome, note = "refused", got.reason
            if trace.picked is not None:  # refused after the model answered: show what it picked
                note += " ← " + trace.picked.model_dump_json(exclude_defaults=True)
        else:
            right = any(same_rows(answer, got) for answer in expected(question, db, today))
            if two_step and split_in_two != (question.then is not None):
                right = False
            outcome = "right" if right else "wrong"
            note = "" if right else got.plan.model_dump_json(exclude_defaults=True)
            if not right and two_step:
                note += " (split in two)" if split_in_two else " (not split)"
        yield Result(question.text, outcome, seconds, note, timing.totals(steps))
        if pause:
            time.sleep(pause)


def report(results: list[Result], model_name: str) -> str:
    count = {outcome: sum(r.outcome == outcome for r in results) for outcome in Outcome.__args__}  # type: ignore[attr-defined]
    answerable = count["right"] + count["wrong"] + count["refused"]
    unanswerable = count["rightly_refused"] + count["answered_unanswerable"]
    silent = count["wrong"] + count["answered_unanswerable"]
    took = [r.seconds for r in results]
    seconds = sum(took) / len(took)

    def share(part: int, whole: int) -> str:
        return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "0/0"

    lines = [
        f"# Assistant evaluation: {model_name}",
        "",
        f"- Questions it should answer, answered right: {share(count['right'], answerable)}",
        f"- Answered wrong, with nothing to warn the reader: {count['wrong']}",
        f"- Refused though it could have answered: {count['refused']}",
        f"- Questions it should refuse, refused: {share(count['rightly_refused'], unanswerable)}",
        f"- Silent mistakes in total: {silent}",
        f"- Seconds per question: {seconds:.1f}",
        f"- Half the questions took under {median(took):.1f} s,"
        f" 95% under {timing.percentile(took, 0.95):.1f} s",
    ]
    problems = [r for r in results if r.outcome not in ("right", "rightly_refused")]
    if problems:
        lines += ["", "## Not right", ""]
        lines += [f"- [{r.outcome}] {r.question} → {r.note}" for r in problems]
    table = timing.markdown_table([r.steps for r in results if r.steps])
    if table:
        lines += ["", "## Where the time went", "", table]
    return "\n".join(lines) + "\n"
