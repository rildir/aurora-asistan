"""Measure the two halves apart: was the right passage found, and was the answer right.

A wrong answer from the right passage is the model's fault. A wrong answer because the passage
was never found is the search's. Mixed into one number, nothing can be fixed.
"""

import json
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from aurora.ask.linking import fold
from aurora.docs.answer import DocAnswer, answer
from aurora.docs.chunks import Chunk
from aurora.docs.search import Method, Vectors, search
from aurora.llm import TextModel

Outcome = Literal["right", "wrong", "refused", "rightly_refused", "answered_unanswerable"]
TOP = 3


@dataclass(frozen=True)
class DocQuestion:
    text: str
    doc: str | None  # None: the documents do not cover it
    section: str = ""
    must: tuple[str, ...] = ()  # what a right answer has to contain


@dataclass(frozen=True)
class Result:
    question: str
    outcome: Outcome
    place: int | None  # where the right passage came in the search, from 1; None: not in the top
    seconds: float
    note: str = ""


def load_questions(path: Path) -> list[DocQuestion]:
    items = json.loads(path.read_text(encoding="utf-8"))
    return [
        DocQuestion(item["q"], item["doc"], item.get("section", ""), tuple(item.get("must", ())))
        for item in items
    ]


def place_of(question: DocQuestion, found: Sequence[Chunk]) -> int | None:
    for place, chunk in enumerate(found, 1):
        if (chunk.doc, chunk.section) == (question.doc, question.section):
            return place
    return None


def search_report(
    questions: Sequence[DocQuestion],
    chunks: Sequence[Chunk],
    methods: Sequence[Method],
    vectors: Vectors | None,
) -> str:
    """How often each way of searching puts the right passage first, and in the top three."""
    asked = [question for question in questions if question.doc is not None]
    lines = [
        f"# Search: {len(asked)} questions over {len(chunks)} passages",
        "",
        "| | Right passage first | In the top 3 |",
        "| --- | --- | --- |",
    ]
    missed: list[str] = []
    for method in methods:
        places = [
            place_of(question, search(chunks, question.text, method, vectors, TOP))
            for question in asked
        ]
        first = sum(place == 1 for place in places)
        top = sum(place is not None for place in places)
        lines.append(f"| {method} | {first} of {len(asked)} | {top} of {len(asked)} |")
        missed += [
            f"- [{method}] {question.text}"
            for question, place in zip(asked, places, strict=True)
            if place is None
        ]
    if missed:
        lines += ["", "## Not in the top 3", "", *missed]
    return "\n".join(lines) + "\n"


def run(
    questions: Sequence[DocQuestion],
    chunks: Sequence[Chunk],
    model: TextModel,
    method: Method = "words",
    vectors: Vectors | None = None,
    clock: Callable[[], float] = time.perf_counter,
    top: int = TOP,
) -> Iterator[Result]:
    for question in questions:
        started = clock()
        found = search(chunks, question.text, method, vectors, top)
        got = answer(question.text, found, model)
        seconds = clock() - started
        place = place_of(question, found)
        outcome: Outcome
        if question.doc is None:
            if isinstance(got, DocAnswer):
                outcome = "answered_unanswerable"
                note = f"{got.source.doc} / {got.source.section}: {got.text}"
            else:
                outcome, note = "rightly_refused", ""
        elif not isinstance(got, DocAnswer):
            outcome, note = "refused", got.reason + (f" ← {got.said}" if got.said else "")
        else:
            from_right = (got.source.doc, got.source.section) == (question.doc, question.section)
            said = fold(got.text + " " + got.quote)
            holds = all(fold(needed) in said for needed in question.must)
            outcome = "right" if from_right and holds else "wrong"
            note = (
                "" if outcome == "right" else f"{got.source.doc} / {got.source.section}: {got.text}"
            )
        yield Result(question.text, outcome, place, seconds, note)


def report(results: Sequence[Result], model_name: str, method: Method, top: int = TOP) -> str:
    count = {outcome: sum(r.outcome == outcome for r in results) for outcome in Outcome.__args__}  # type: ignore[attr-defined]
    covered = count["right"] + count["wrong"] + count["refused"]
    uncovered = count["rightly_refused"] + count["answered_unanswerable"]
    searched = [r for r in results if r.outcome in ("right", "wrong", "refused")]
    in_top = sum(r.place is not None for r in searched)
    seconds = sum(r.seconds for r in results) / len(results)

    def share(part: int, whole: int) -> str:
        return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "0/0"

    lines = [
        f"# Document questions: {model_name}, search by {method}, top {top}",
        "",
        f"- Right passage among those shown to the model: {share(in_top, covered)}",
        f"- Answered right, from the right passage: {share(count['right'], covered)}",
        f"- Answered wrong, with a real quote to make it look right: {count['wrong']}",
        f"- Said the documents do not cover it, though they do: {count['refused']}",
        "- Not covered by the documents, and said so: "
        + share(count["rightly_refused"], uncovered),
        f"- Seconds per question: {seconds:.1f}",
    ]
    problems = [r for r in results if r.outcome not in ("right", "rightly_refused")]
    if problems:
        lines += ["", "## Not right", ""]
        for r in problems:
            where = "passage not found" if r.place is None else f"passage was number {r.place}"
            found = "" if r.outcome == "answered_unanswerable" else f" ({where})"
            lines.append(f"- [{r.outcome}] {r.question}{found} → {r.note}")
    return "\n".join(lines) + "\n"
