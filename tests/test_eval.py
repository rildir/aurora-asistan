import json
from pathlib import Path
from typing import Any

from aurora.eval import compare, details, load_cases, report, run
from aurora.invoice import Invoice

EVAL_SET = Path(__file__).parent.parent / "samples/eval"
SAMPLE = Path(__file__).parent.parent / "samples/invoices/kzr-2026-0001.expected.json"


def invoice(**changes: Any) -> Invoice:
    return Invoice.model_validate({**json.loads(SAMPLE.read_text(encoding="utf-8")), **changes})


class Answers:
    """Answers each image with the text prepared for it."""

    def __init__(self, by_image: dict[bytes, str]) -> None:
        self.by_image = by_image

    def read_json(self, prompt: str, image: bytes, schema: dict[str, Any]) -> str:
        return self.by_image[image]


def test_the_committed_set_has_50_invoices_and_every_answer_passes_the_checks() -> None:
    from aurora.invoice import check_invoice

    cases = load_cases(EVAL_SET)
    assert len(cases) == 50
    assert sum(case.name.endswith("photo") for case in cases) == 20
    for case in cases:
        errors = [f for f in check_invoice(case.expected) if f.severity == "error"]
        assert errors == [], case.name


def test_an_identical_reading_is_right_in_every_field() -> None:
    counts, wrong = compare(invoice(), invoice())
    assert wrong == []
    assert counts["fatura_no"] == [1, 1]
    assert counts["kalem.tutar"] == [3, 3]


def test_one_wrong_field_is_counted_once_and_named() -> None:
    counts, wrong = compare(invoice(), invoice(fatura_no="KZR2020600004871"))
    assert wrong == ["fatura_no"]
    assert counts["fatura_no"] == [0, 1]
    assert counts["satici_vkn"] == [1, 1]


def test_a_missing_line_makes_all_its_fields_wrong() -> None:
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    data["kalemler"] = data["kalemler"][:2]
    counts, wrong = compare(invoice(), Invoice.model_validate(data))
    assert counts["kalem.ad"] == [2, 3]
    assert "kalemler[2].tutar" in wrong


def test_no_reading_at_all_is_wrong_everywhere() -> None:
    counts, _ = compare(invoice(), None)
    assert all(right == 0 for right, _ in counts.values())


def test_a_run_reports_right_wrong_stopped_and_unreadable(tmp_path: Path) -> None:
    good = SAMPLE.read_text(encoding="utf-8")
    answers = {}
    for name, answer in [
        ("001-clean", good),
        ("002-clean", good.replace("KZR2026000004871", "KZR2020600004871")),  # caught by the year
        ("003-photo", good.replace("KZR2026000004871", "KZR2026000004817")),  # nothing catches it
        ("004-photo", "okuyamadım"),
    ]:
        (tmp_path / f"{name}.png").write_bytes(name.encode())
        (tmp_path / f"{name}.json").write_text(good, encoding="utf-8")
        answers[name.encode()] = answer

    results = list(run(load_cases(tmp_path), Answers(answers)))

    assert [(r.correct, r.flagged, r.unreadable) for r in results] == [
        (True, False, False),
        (False, True, False),
        (False, False, False),
        (False, False, True),
    ]
    text = report(results, "test-model")
    assert "| all | 4 | 1/4 (25%) | 1 |" in text
    assert "that were stopped (a failed check, or no usable answer): 2/3 (67%)" in text
    assert "that passed every check: 1" in text
    assert "| fatura_no | 1/4 (25%) |" in text
    assert "- 003-photo (PASSED): fatura_no" in text
    assert details(results) == [
        {
            "name": "002-clean",
            "state": "stopped",
            "wrong": {"fatura_no": {"expected": "KZR2026000004871", "got": "KZR2020600004871"}},
        },
        {
            "name": "003-photo",
            "state": "passed",
            "wrong": {"fatura_no": {"expected": "KZR2026000004871", "got": "KZR2026000004817"}},
        },
        {
            "name": "004-photo",
            "state": "unreadable",
            "error": "The answer is not JSON: Expecting value",
            "raw": "okuyamadım",
        },
    ]
