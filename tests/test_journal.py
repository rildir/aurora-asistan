import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aurora.ask import journal
from aurora.cli import main
from aurora.demo import TODAY, build
from aurora.web import create_app

NOW = datetime(2026, 12, 15, 9, 30, 0)


class Says:
    model = "test-model"

    def __init__(self, **fields: Any) -> None:
        base = {"metric": "ciro", "group_by": [], "filters": [], "period": "tum_zamanlar"}
        self.answer = json.dumps({**base, "month": 0, "sort": "yok", "limit": 0, **fields})

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        return self.answer


@pytest.fixture(scope="module")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    path = tmp_path_factory.mktemp("journal") / "aurora.sqlite3"
    build(path)
    yield path


def asked(db_path: Path, file: Path | None, question: str, **said: Any) -> dict[str, Any]:
    app = create_app(Says(**said), db_path, TODAY, file, now=lambda: NOW)
    body = TestClient(app).post("/api/ask", json={"question": question}).json()
    assert isinstance(body, dict)
    return body


def test_an_answer_is_written_with_the_plan_that_ran(db_path: Path, tmp_path: Path) -> None:
    file = tmp_path / "deep" / "questions.jsonl"
    asked(db_path, file, "Bu ay toplam ciro ne kadar?", period="bu_ay")
    (entry,) = journal.read(file)
    assert entry["at"] == "2026-12-15T09:30:00"
    assert entry["question"] == "Bu ay toplam ciro ne kadar?"
    assert entry["ended"] == "answered"
    assert entry["ran"]["period"] == {"kind": "bu_ay", "month": None}
    assert entry["rows"] == 1
    assert entry["model"] == "test-model"
    assert not journal.mended(entry)


def test_it_shows_when_the_code_changed_what_the_model_picked(
    db_path: Path, tmp_path: Path
) -> None:
    file = tmp_path / "questions.jsonl"
    asked(db_path, file, "Kasım ayında Bursa mağazasının cirosu ne kadar?")
    (entry,) = journal.read(file)
    assert journal.mended(entry)
    assert entry["picked"]["filters"] == []
    assert entry["ran"]["filters"] == [{"dimension": "sube", "value": "Bursa Mağaza"}]
    assert entry["ran"]["period"] == {"kind": "ay", "month": 11}
    text = journal.summary([entry])
    assert "Cevaplananların 1 tanesinde kod modelin planını düzeltti." in text
    assert "Bursa Mağaza" in text


def test_each_kind_of_refusal_is_told_apart(db_path: Path, tmp_path: Path) -> None:
    file = tmp_path / "questions.jsonl"
    asked(db_path, file, "Şekerin fiyatını 1700 lira yap.")
    asked(db_path, file, "bunların toplamı ne kadar")
    asked(db_path, file, "En kârlı ürünümüz hangisi?")
    asked(db_path, file, "Hava nasıl?", metric="yok")
    asked(
        db_path,
        file,
        "Ankara mağazasının cirosu?",
        filters=[{"dimension": "sube", "value": "Ankara"}],
    )
    entries = journal.read(file)
    assert [entry["ended"] for entry in entries] == [
        "asks_to_change",
        "refers_back",
        "not_recorded",
        "no_plan",
        "plan_error",
    ]
    assert entries[4]["picked"]["filters"] == [{"dimension": "sube", "value": "Ankara"}]
    assert all(entry["reason"] and entry["ran"] is None for entry in entries)
    text = journal.summary(entries)
    assert text.startswith("5 soru, 2026-12-15 ile 2026-12-15 arası")
    assert "- Hava nasıl?" in text


def test_without_a_journal_nothing_is_written(db_path: Path, tmp_path: Path) -> None:
    assert asked(db_path, None, "Toplam ciro?")["kind"] == "answer"
    assert list(tmp_path.iterdir()) == []


def test_the_log_command_reads_the_file(
    db_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "questions.jsonl"
    assert main(["log", str(file)]) == 0
    assert capsys.readouterr().out.startswith("Henüz kayıtlı soru yok.")
    asked(db_path, file, "Toplam ciro?")
    assert main(["log", str(file)]) == 0
    assert "1 soru" in capsys.readouterr().out


def test_a_refusal_by_the_second_model_is_its_own_kind(db_path: Path, tmp_path: Path) -> None:
    class No:
        def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
            return '{"verdict": "hayir"}'

    file = tmp_path / "questions.jsonl"
    app = create_app(Says(), db_path, TODAY, file, No(), now=lambda: NOW)
    body = TestClient(app).post("/api/ask", json={"question": "tutarsız ciro var mı"}).json()
    assert body["kind"] == "refusal"
    (entry,) = journal.read(file)
    assert entry["ended"] == "not_what_was_asked"
    assert entry["picked"] == entry["ran"]
    assert "ikinci model" in journal.summary([entry])
