import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aurora.ask import journal
from aurora.demo import TODAY, build
from aurora.docs.chunks import load
from aurora.docs.library import Library
from aurora.route import EXAMPLES, Routed, prompt_for, route
from aurora.route_eval import Case, Result, load_cases, report, run
from aurora.web import create_app

SAMPLES = Path(__file__).parent.parent / "samples"
SETS = [SAMPLES / f"{name}.json" for name in ("questions", "questions-heldout", "questions-user")]
RULES = Library(load(SAMPLES / "docs"), method="words")


class Answers:
    """A model that answers by what it is asked: routing, planning or quoting a rule."""

    def __init__(self, route_to: str, plan: dict[str, Any] | None = None, rule: Any = None):
        self.route_to = route_to
        self.plan = plan or {"metric": "ciro"}
        self.rule = rule
        self.asked: list[str] = []

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        if "kayit" in json.dumps(schema):
            self.asked.append("route")
            return self.route_to
        if "quote" in schema["properties"]:
            self.asked.append("rule")
            return json.dumps(self.rule) if self.rule else '{"found": false}'
        self.asked.append("plan")
        base = {"group_by": [], "filters": [], "period": "tum_zamanlar", "month": 0}
        return json.dumps({**base, "sort": "yok", "limit": 0, **self.plan})


@pytest.mark.parametrize(
    ("said", "routed"),
    [
        ('{"kind": "kural"}', Routed("docs", True)),
        ('{"kind": "kayit"}', Routed("data", True)),
        ('{"kind": "ikisi"}', Routed("data", False)),
        ("not json", Routed("data", False)),
    ],
)
def test_anything_but_a_clear_rule_goes_to_the_records(said: str, routed: Routed) -> None:
    assert route("Vade kaç gün?", Answers(said)) == routed


def test_no_example_in_the_prompt_is_a_question_it_is_measured_on() -> None:
    cases = load_cases(SETS, SAMPLES / "doc-questions.json")
    asked = {case.question.casefold() for case in cases}
    assert not asked & {question.casefold() for question, _ in EXAMPLES}
    assert prompt_for("Soru?").endswith("Soru: Soru?\nCevap:")


def test_only_questions_with_an_answer_are_measured() -> None:
    cases = load_cases(SETS, SAMPLES / "doc-questions.json")
    assert sum(case.belongs == "data" for case in cases) == 47 + 25 + 12
    assert sum(case.belongs == "docs" for case in cases) == 32
    assert Case("En kârlı ürünümüz hangisi?", "data", "questions.json") not in cases


def test_the_report_counts_both_ways_of_being_wrong() -> None:
    cases = [
        Case("Toplam ciro?", "data", "a.json"),
        Case("Vade kaç gün?", "docs", "b.json"),
        Case("İade süresi?", "docs", "b.json"),
    ]
    results = list(run(cases, Answers('{"kind": "kayit"}')))
    assert [result.sent for result in results] == ["data", "data", "data"]
    text = report(results, "test-model")
    assert "- Sent where the answer is: 1/3" in text
    assert "| the rules | 2 | 0 |" in text
    assert "- Vade kaç gün? (b.json) → records" in text
    assert report([Result(cases[0], "data", False, 0.5)], "m").count("sent to the records: 1") == 1


@pytest.fixture(scope="module")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("route") / "aurora.sqlite3"
    build(path)
    return path


def asked(db_path: Path, model: Answers, question: str, file: Path | None = None) -> Any:
    app = create_app(
        model, db_path, TODAY, file, now=lambda: datetime(2026, 12, 16, 9, 0), library=RULES
    )
    return TestClient(app).post("/api/ask", json={"question": question}).json()


def test_a_rule_comes_back_with_its_sentence_and_where_it_stands(
    db_path: Path, tmp_path: Path
) -> None:
    model = Answers(
        '{"kind": "kural"}',
        rule={
            "found": True,
            "source": 1,
            "quote": "30 gün içinde iade edilmeyen her palet için 400 TL fatura edilir.",
            "answer": "Palet başına 400 TL fatura ediyoruz.",
        },
    )
    file = tmp_path / "questions.jsonl"
    body = asked(db_path, model, "Geri getirilmeyen palet için ne kadar kesiyoruz?", file)
    assert model.asked == ["route", "rule"]
    assert body["kind"] == "rule"
    assert body["answer"] == "Palet başına 400 TL fatura ediyoruz."
    assert (body["title"], body["section"]) == ("Sevkiyat ve Teslimat", "Paletler")
    assert body["quote"] in body["passage"]
    (entry,) = journal.read(file)
    assert entry["ended"] == "rule_answered"
    assert entry["reason"] == "Sevkiyat ve Teslimat / Paletler"


def test_a_rule_that_is_not_there_is_a_refusal(db_path: Path, tmp_path: Path) -> None:
    file = tmp_path / "questions.jsonl"
    body = asked(db_path, Answers('{"kind": "kural"}'), "Yıllık izin kaç gün?", file)
    assert body["kind"] == "refusal"
    assert body["reason"] == "Belgelerde bununla ilgili bir kural bulamadım."
    assert journal.read(file)[0]["ended"] == "rule_not_covered"


def test_a_question_for_the_records_is_planned_as_before(db_path: Path) -> None:
    model = Answers('{"kind": "kayit"}', plan={"metric": "siparis_sayisi"})
    body = asked(db_path, model, "Kaç sipariş aldık?")
    assert model.asked == ["route", "plan"]
    assert body["kind"] == "answer"
    assert body["measure"] == "Sipariş sayısı"


@pytest.mark.parametrize("question", ["Şekerin fiyatını 1700 lira yap.", "bunların toplamı?"])
def test_writing_and_these_ones_are_refused_before_anything_is_routed(
    db_path: Path, question: str
) -> None:
    model = Answers('{"kind": "kural"}')
    assert asked(db_path, model, question)["kind"] == "refusal"
    assert model.asked == []


def test_without_the_rules_nothing_is_routed(db_path: Path) -> None:
    model = Answers('{"kind": "kural"}')
    body = TestClient(create_app(model, db_path, TODAY)).post(
        "/api/ask", json={"question": "Kaç sipariş aldık?"}
    )
    assert body.json()["kind"] == "answer"
    assert model.asked == ["plan"]


def test_the_report_counts_each_set_on_its_own() -> None:
    results = [
        Result(Case("a", "data", "one.json"), "data", True, 0.1),
        Result(Case("b", "docs", "two.json"), "data", True, 0.1),
    ]
    text = report(results, "m")
    assert "| one.json | 1/1 |" in text
    assert "| two.json | 0/1 |" in text
