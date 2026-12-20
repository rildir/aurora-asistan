import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aurora import timing
from aurora.ask import evaluate, journal
from aurora.ask.query import open_read_only
from aurora.cli import main
from aurora.demo import TODAY, build
from aurora.docs.chunks import Chunk
from aurora.docs.library import Library
from aurora.web import create_app

NOW = datetime(2026, 12, 19, 9, 0, 0)


class Says:
    """Sends every question to the records and picks the same plan each time."""

    model = "test-model"

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        if "kind" in schema["properties"]:
            return json.dumps({"kind": "kayit"})
        return json.dumps(
            {
                "metric": "ciro",
                "group_by": [],
                "filters": [],
                "period": "bu_ay",
                "month": 0,
                "sort": "yok",
                "limit": 0,
            }
        )


@pytest.fixture(scope="module")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    path = tmp_path_factory.mktemp("timing") / "aurora.sqlite3"
    build(path)
    yield path


def test_outside_a_recording_a_step_leaves_nothing_behind() -> None:
    with timing.step("plan"):
        pass
    with timing.recording() as steps:
        pass
    assert steps == []


def test_steps_are_kept_in_the_order_they_finished() -> None:
    with timing.recording() as steps:
        with timing.step("lookup"):
            pass
        with timing.step("plan"):
            pass
    assert [one.name for one in steps] == ["lookup", "plan"]
    assert all(one.seconds >= 0 for one in steps)


def test_a_step_that_fails_is_still_timed() -> None:
    with timing.recording() as steps, pytest.raises(RuntimeError), timing.step("plan"):
        raise RuntimeError("the model went away")
    assert [one.name for one in steps] == ["plan"]


def test_one_recording_does_not_leak_into_the_next() -> None:
    with timing.recording() as first, timing.step("route"):
        pass
    with timing.recording() as second:
        pass
    assert len(first) == 1
    assert second == []


def test_the_same_step_twice_is_added_up() -> None:
    steps = [timing.Step("plan", 1.0), timing.Step("query", 0.25), timing.Step("plan", 0.5)]
    assert timing.totals(steps) == {"plan": 1.5, "query": 0.25}


@pytest.mark.parametrize(
    ("share", "expected"),
    [(0.5, 3.0), (0.95, 5.0), (0.2, 1.0), (0.01, 1.0)],
)
def test_percentile_is_a_value_that_was_measured(share: float, expected: float) -> None:
    assert timing.percentile([5.0, 1.0, 3.0, 2.0, 4.0], share) == expected


def test_the_report_says_how_much_of_the_time_was_the_model() -> None:
    table = timing.report(
        [
            {"route": 0.4, "lookup": 0.01, "plan": 0.5, "query": 0.09},
            {"route": 0.6, "search": 0.1, "answer": 1.3},
        ]
    )
    lines = table.splitlines()
    assert lines[1].split()[:2] == ["yönlendirme", "(model)"]
    assert "      2    0.50 s    0.60 s   33%" in lines[1]
    assert lines[-1] == "Ölçülen sürenin 97% kadarı model beklenerek geçti."


def test_no_steps_no_report() -> None:
    assert timing.report([]) == ""
    assert timing.report([{}]) == ""


def test_a_record_question_is_written_with_its_steps(db_path: Path, tmp_path: Path) -> None:
    file = tmp_path / "questions.jsonl"
    library = Library([Chunk("iade.md", "İade", "Süre", "Toptancı 14 gün içinde iade eder.")])
    app = create_app(Says(), db_path, TODAY, file, now=lambda: NOW, library=library)
    body = TestClient(app).post("/api/ask", json={"question": "Bu ay ciro ne kadar?"}).json()
    assert body["kind"] == "answer"
    (entry,) = journal.read(file)
    assert list(entry["steps"]) == ["route", "lookup", "plan", "query"]
    assert sum(entry["steps"].values()) <= entry["seconds"] + 0.01


def test_a_question_refused_before_the_model_has_no_steps(db_path: Path, tmp_path: Path) -> None:
    file = tmp_path / "questions.jsonl"
    app = create_app(Says(), db_path, TODAY, file, now=lambda: NOW)
    TestClient(app).post("/api/ask", json={"question": "Bursa mağazasını sil"})
    (entry,) = journal.read(file)
    assert entry["ended"] == "asks_to_change"
    assert "steps" not in entry


def test_the_log_shows_the_table_and_reads_older_lines_without_steps(
    db_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "questions.jsonl"
    app = create_app(Says(), db_path, TODAY, file, now=lambda: NOW)
    client = TestClient(app)
    client.post("/api/ask", json={"question": "Bu ay ciro ne kadar?"})
    older = journal.read(file)[0]
    del older["steps"]
    with file.open("a", encoding="utf-8") as lines:
        lines.write(json.dumps(older, ensure_ascii=False) + "\n")

    assert main(["log", str(file)]) == 0
    out = capsys.readouterr().out
    assert "2 soru" in out
    assert "Zaman nereye gitti (1 soru)" in out
    assert "plan seçimi (model)" in out


def test_an_evaluation_run_keeps_the_steps_of_every_question(db_path: Path) -> None:
    questions = evaluate.load_questions(Path("samples/questions.json"))[:3]
    results = list(evaluate.run(questions, Says(), open_read_only(db_path), TODAY))
    assert all(
        list(r.steps) == ["lookup", "plan", "query"] for r in results if r.outcome != "refused"
    )
    text = evaluate.report(results, "test-model")
    assert "## Where the time went" in text
    assert "| picking the plan (model) | 3 |" in text
    assert "of the measured time was spent waiting for a model." in text
    assert "- Half the questions took under" in text


def test_a_report_without_steps_has_no_timing_section() -> None:
    text = evaluate.report([evaluate.Result("soru", "right", 1.2)], "test-model")
    assert "Where the time went" not in text
    assert "- Half the questions took under 1.2 s, 95% under 1.2 s" in text


def test_the_markdown_table_carries_the_same_figures() -> None:
    table = timing.markdown_table([{"plan": 0.5, "query": 0.5}, {"plan": 1.5}])
    assert "| picking the plan (model) | 2 | 1.00 s | 1.50 s | 80% |" in table
    assert table.endswith("80% of the measured time was spent waiting for a model.")
