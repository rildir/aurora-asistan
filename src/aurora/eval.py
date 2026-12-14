"""Measure the reader on a folder of invoices whose right answers are known.

A case is an image with a JSON file of the same name beside it. Every field is compared exactly:
a name with one wrong letter is wrong. Two things are counted, because they are different claims.
How often a field is read right, and how often a wrong invoice is stopped by the checks before a
person has to notice.
"""

import json
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from aurora.invoice.reader import UnreadableInvoice, read_invoice
from aurora.invoice.schema import Invoice
from aurora.llm import VisionModel

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
HEADER_FIELDS = (
    "satici_adi",
    "satici_vkn",
    "alici_adi",
    "alici_vkn",
    "fatura_no",
    "fatura_tarihi",
    "siparis_no",
    "ara_toplam",
    "kdv",
    "odenecek_tutar",
)
LINE_FIELDS = ("ad", "miktar", "birim", "birim_fiyat", "tutar")


@dataclass(frozen=True)
class Case:
    name: str
    image: Path
    expected: Invoice


@dataclass
class CaseResult:
    name: str
    seconds: float
    # field name -> [right, total]; a line field is counted once per expected line
    fields: dict[str, list[int]] = field(default_factory=dict)
    wrong: list[str] = field(default_factory=list)
    flagged: bool = False
    unreadable: bool = False
    expected: Invoice | None = None
    got: Invoice | None = None
    # why there is no reading, and what the model said instead
    error: str = ""
    raw: str = ""

    @property
    def correct(self) -> bool:
        return not self.wrong and not self.unreadable


def load_cases(folder: Path) -> list[Case]:
    cases = []
    for image in sorted(folder.iterdir()):
        answer = image.with_suffix(".json")
        if image.suffix.lower() in IMAGES and answer.is_file():
            data = json.loads(answer.read_text(encoding="utf-8"), parse_float=Decimal)
            cases.append(Case(image.stem, image, Invoice.model_validate(data)))
    return cases


def compare(expected: Invoice, got: Invoice | None) -> tuple[dict[str, list[int]], list[str]]:
    """Per field, how many were right out of how many; and where the wrong ones are."""
    counts: dict[str, list[int]] = {}
    wrong: list[str] = []

    def count(name: str, where: str, right: bool) -> None:
        tally = counts.setdefault(name, [0, 0])
        tally[0] += right
        tally[1] += 1
        if not right:
            wrong.append(where)

    for name in HEADER_FIELDS:
        count(name, name, got is not None and getattr(got, name) == getattr(expected, name))
    for index, line in enumerate(expected.kalemler):
        other = got.kalemler[index] if got is not None and index < len(got.kalemler) else None
        for name in LINE_FIELDS:
            right = other is not None and getattr(other, name) == getattr(line, name)
            count(f"kalem.{name}", f"kalemler[{index}].{name}", right)
    if got is not None and len(got.kalemler) > len(expected.kalemler):
        wrong.append("kalemler: extra line")
    return counts, wrong


def run(
    cases: list[Case],
    model: VisionModel,
    pause: float = 0.0,
    clock: Callable[[], float] = time.perf_counter,
) -> Iterator[CaseResult]:
    for case in cases:
        started = clock()
        try:
            reading = read_invoice(case.image.read_bytes(), model)
        except UnreadableInvoice as error:
            counts, wrong = compare(case.expected, None)
            yield CaseResult(
                case.name,
                clock() - started,
                counts,
                wrong,
                unreadable=True,
                expected=case.expected,
                error=str(error),
                raw=error.raw,
            )
        else:
            counts, wrong = compare(case.expected, reading.invoice)
            flagged = any(finding.severity == "error" for finding in reading.findings)
            yield CaseResult(
                case.name,
                clock() - started,
                counts,
                wrong,
                flagged,
                expected=case.expected,
                got=reading.invoice,
            )
        if pause:
            time.sleep(pause)


_LINE = re.compile(r"kalemler\[(\d+)\]\.(\w+)")


def _value(invoice: Invoice | None, where: str) -> str | None:
    if invoice is None:
        return None
    match = _LINE.fullmatch(where)
    if match is None:
        value = getattr(invoice, where, None)
    else:
        index = int(match.group(1))
        line = invoice.kalemler[index] if index < len(invoice.kalemler) else None
        value = getattr(line, match.group(2), None)
    return None if value is None else str(value)


def details(results: list[CaseResult]) -> list[dict[str, Any]]:
    """For every invoice that was not read right: what was expected and what came back."""
    out: list[dict[str, Any]] = []
    for result in results:
        if result.correct:
            continue
        entry: dict[str, Any] = {
            "name": result.name,
            "state": "unreadable"
            if result.unreadable
            else "stopped"
            if result.flagged
            else "passed",
        }
        if result.unreadable:
            entry["error"] = result.error
            entry["raw"] = result.raw
        else:
            entry["wrong"] = {
                where: {
                    "expected": _value(result.expected, where),
                    "got": _value(result.got, where),
                }
                for where in result.wrong
            }
        out.append(entry)
    return out


def _share(right: int, total: int) -> str:
    return f"{right}/{total} ({100 * right / total:.0f}%)" if total else "0/0"


def report(results: list[CaseResult], model_name: str) -> str:
    groups = {
        "all": results,
        "clean": [r for r in results if r.name.endswith("clean")],
        "photo": [r for r in results if r.name.endswith("photo")],
    }
    lines = [f"# Reader evaluation: {model_name}", ""]
    lines += [
        "| | Invoices | Fully correct | Unreadable | Seconds each |",
        "| --- | --- | --- | --- | --- |",
    ]
    for label, group in groups.items():
        if not group:
            continue
        seconds = sum(r.seconds for r in group) / len(group)
        lines.append(
            f"| {label} | {len(group)} | {_share(sum(r.correct for r in group), len(group))} "
            f"| {sum(r.unreadable for r in group)} | {seconds:.1f} |"
        )

    bad = [r for r in results if not r.correct]
    good = [r for r in results if r.correct]
    lines += ["", "## What the checks did", ""]
    lines.append(
        f"- Invoices with a wrong field that were stopped (a failed check, or no usable answer): "
        f"{_share(sum(r.flagged or r.unreadable for r in bad), len(bad))}"
    )
    lines.append(
        f"- Invoices with a wrong field that passed every check: "
        f"{sum(not (r.flagged or r.unreadable) for r in bad)}"
    )
    lines.append(
        f"- Correct invoices stopped by mistake: {_share(sum(r.flagged for r in good), len(good))}"
    )

    totals: dict[str, list[int]] = {}
    for result in results:
        for name, (right, total) in result.fields.items():
            tally = totals.setdefault(name, [0, 0])
            tally[0] += right
            tally[1] += total
    lines += ["", "## By field", "", "| Field | Right |", "| --- | --- |"]
    lines += [f"| {name} | {_share(right, total)} |" for name, (right, total) in totals.items()]

    if bad:
        lines += ["", "## Wrong fields", ""]
        for result in bad:
            state = "unreadable" if result.unreadable else "stopped" if result.flagged else "PASSED"
            shown = ", ".join(result.wrong[:6]) + (" …" if len(result.wrong) > 6 else "")
            lines.append(f"- {result.name} ({state}): {shown}")
    return "\n".join(lines) + "\n"
