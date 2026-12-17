"""How often the question is sent where its answer is.

Every question in the data sets that has an answer belongs to the records, every question in the
document set that has an answer belongs to the rules. Questions with no answer anywhere are left
out: there is no right place to send them.
"""

import json
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from aurora.ask.evaluate import load_questions as load_data_questions
from aurora.docs.evaluate import load_questions as load_doc_questions
from aurora.llm import TextModel
from aurora.route import Kind, route


@dataclass(frozen=True)
class Case:
    question: str
    belongs: Kind
    source: str  # the file it came from


@dataclass(frozen=True)
class Result:
    case: Case
    sent: Kind
    sure: bool
    seconds: float


def load_labelled(path: Path) -> list[Case]:
    """Questions written only for this measurement, each with the place its answer is."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Case(item["q"], item["belongs"], path.name) for item in raw]


def load_cases(
    data_sets: Sequence[Path], doc_set: Path, labelled: Path | None = None
) -> list[Case]:
    cases: list[Case] = []
    for path in data_sets:
        cases += [
            Case(q.text, "data", path.name) for q in load_data_questions(path) if q.plan is not None
        ]
    cases += [Case(q.text, "docs", doc_set.name) for q in load_doc_questions(doc_set) if q.doc]
    if labelled is not None:
        cases += load_labelled(labelled)
    return cases


def run(
    cases: Sequence[Case], model: TextModel, clock: Callable[[], float] = time.perf_counter
) -> Iterator[Result]:
    for case in cases:
        started = clock()
        routed = route(case.question, model)
        yield Result(case, routed.kind, routed.sure, clock() - started)


def report(results: Sequence[Result], model_name: str) -> str:
    def count(belongs: Kind, sent: Kind) -> int:
        return sum(r.case.belongs == belongs and r.sent == sent for r in results)

    right = sum(r.case.belongs == r.sent for r in results)
    unsure = sum(not r.sure for r in results)
    seconds = sum(r.seconds for r in results) / len(results) if results else 0.0
    lines = [
        f"# Routing: {model_name}",
        "",
        f"- Sent where the answer is: {right}/{len(results)}",
        f"- No usable answer from the model, sent to the records: {unsure}",
        f"- Seconds per question: {seconds:.1f}",
        "",
        "| Belongs to | Sent to the records | Sent to the rules |",
        "| --- | --- | --- |",
        f"| the records | {count('data', 'data')} | {count('data', 'docs')} |",
        f"| the rules | {count('docs', 'data')} | {count('docs', 'docs')} |",
    ]
    sources = dict.fromkeys(r.case.source for r in results)
    lines += ["", "| Set | Right |", "| --- | --- |"]
    for name in sources:
        inside = [r for r in results if r.case.source == name]
        lines.append(f"| {name} | {sum(r.case.belongs == r.sent for r in inside)}/{len(inside)} |")
    wrong = [r for r in results if r.case.belongs != r.sent]
    if wrong:
        lines += ["", "## Sent to the wrong place", ""]
        lines += [
            f"- {r.case.question} ({r.case.source}) → {'rules' if r.sent == 'docs' else 'records'}"
            for r in wrong
        ]
    return "\n".join(lines) + "\n"
