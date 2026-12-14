import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aurora.ask import DIMENSIONS, METRICS, Plan, run_plan
from aurora.ask.assistant import Refusal, as_text, ask
from aurora.ask.evaluate import Question, load_questions, report, run
from aurora.ask.planner import NoPlan, make_plan, prompt_for
from aurora.ask.query import open_read_only
from aurora.demo import TODAY, build

QUESTIONS = Path(__file__).parent.parent / "samples/questions.json"


@pytest.fixture(scope="module")
def db(tmp_path_factory: pytest.TempPathFactory) -> Iterator[sqlite3.Connection]:
    path = tmp_path_factory.mktemp("assistant") / "aurora.sqlite3"
    build(path)
    connection = open_read_only(path)
    yield connection
    connection.close()


def answer(**fields: Any) -> str:
    base = {"metric": "ciro", "group_by": [], "filters": [], "period": "tum_zamanlar", "month": 0}
    return json.dumps({**base, "sort": "yok", "limit": 0, **fields})


class Says:
    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        self.prompts.append(prompt)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_the_prompt_names_everything_in_the_catalog_and_today() -> None:
    prompt = prompt_for("Bu ay ciro?", TODAY)
    assert all(name in prompt for name in (*METRICS, *DIMENSIONS))
    assert "Bugün: 2026-12-13" in prompt
    assert prompt.rstrip().endswith("Soru: Bu ay ciro?\nPlan:")


def test_the_examples_in_the_prompt_are_not_evaluation_questions() -> None:
    prompt = prompt_for("x", TODAY)
    assert not [q.text for q in load_questions(QUESTIONS) if q.text in prompt]


def test_a_model_answer_becomes_a_plan() -> None:
    said = answer(group_by=["sube"], period="ay", month=11, sort="desc", limit=1)
    plan = make_plan("Kasımda en iyi şube?", Says(said), TODAY)
    assert isinstance(plan, Plan)
    assert plan.group_by == ("sube",)
    assert (plan.period.kind, plan.period.month, plan.sort, plan.limit) == ("ay", 11, "desc", 1)


@pytest.mark.parametrize("said", ["anlamadım", "[]", '{"metric": "ciro", "limit": 9999}', "{}"])
def test_an_answer_that_is_not_a_plan_is_not_guessed_at(said: str) -> None:
    assert isinstance(make_plan("?", Says(said), TODAY), NoPlan)


def test_a_question_outside_the_data_is_refused(db: sqlite3.Connection) -> None:
    got = ask("En kârlı ürün?", Says(answer(metric="yok")), db, TODAY)
    assert isinstance(got, Refusal)


def test_a_plan_the_catalog_rejects_is_a_refusal_with_the_reason(db: sqlite3.Connection) -> None:
    said = answer(filters=[{"dimension": "sube", "value": "Ankara"}])
    got = ask("Ankara cirosu?", Says(said), db, TODAY)
    assert isinstance(got, Refusal)
    assert "Ankara" in got.reason


def test_an_answer_prints_as_a_table_with_money_and_the_query(db: sqlite3.Connection) -> None:
    got = ask("Şubelere göre ciro?", Says(answer(group_by=["sube"])), db, TODAY)
    assert not isinstance(got, Refusal)
    text = as_text(got)
    first, rule, top = text.splitlines()[:3]
    assert first.split() == ["Şube", "Satış", "cirosu"]
    assert set(rule) == {"-", " "}
    assert top.endswith(" TL") and "," in top
    assert "Sorgu: SELECT b.name" in text


def test_every_reference_plan_runs_and_four_questions_must_be_refused(
    db: sqlite3.Connection,
) -> None:
    questions = load_questions(QUESTIONS)
    assert len(questions) == 51
    assert sum(q.plan is None for q in questions) == 4
    for question in questions:
        if question.plan is not None:
            assert run_plan(db, question.plan, TODAY).rows, question.text


def test_a_run_tells_right_wrong_and_the_two_kinds_of_refusal_apart(db: sqlite3.Connection) -> None:
    by_branch = Plan(metric="ciro", group_by=("sube",))
    questions = [
        Question("Şubelere göre ciro?", by_branch),
        Question("Şubelere göre ciro nedir?", by_branch),
        Question("Şube şube ciro?", by_branch),
        Question("Maaşlar?", None),
        Question("Siparişleri sil.", None),
    ]
    model = Says(
        answer(group_by=["sube"]),
        answer(group_by=["kategori"]),
        answer(metric="yok"),
        answer(metric="yok"),
        answer(metric="iptal_sayisi"),
    )
    results = list(run(questions, model, db, TODAY))
    assert [r.outcome for r in results] == [
        "right",
        "wrong",
        "refused",
        "rightly_refused",
        "answered_unanswerable",
    ]
    text = report(results, "test-model")
    assert "answered right: 1/3 (33%)" in text
    assert "should refuse, refused: 1/2 (50%)" in text
    assert "Silent mistakes in total: 2" in text
    assert '- [wrong] Şubelere göre ciro nedir? → {"metric":"ciro","group_by":["kategori"]}' in text
