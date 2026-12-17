import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aurora.demo import TODAY, build
from aurora.llm import ModelError
from aurora.web import create_app


class Says:
    def __init__(self, answer: str | Exception) -> None:
        self.answer = answer

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def plan(**fields: Any) -> str:
    base = {"metric": "ciro", "group_by": [], "filters": [], "period": "tum_zamanlar", "month": 0}
    return json.dumps({**base, "sort": "yok", "limit": 0, **fields})


@pytest.fixture(scope="module")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    path = tmp_path_factory.mktemp("web") / "aurora.sqlite3"
    build(path)
    yield path


def client(db_path: Path, said: str | Exception) -> TestClient:
    return TestClient(create_app(Says(said), db_path, TODAY))


def test_the_page_is_served(db_path: Path) -> None:
    response = client(db_path, plan()).get("/")
    assert response.status_code == 200
    assert "Şirkete bir soru sor" in response.text
    assert 'fetch("/api/brief")' in response.text


def test_an_answer_says_what_was_measured_and_carries_its_proof(db_path: Path) -> None:
    said = plan(group_by=["sube"], filters=[{"dimension": "segment", "value": "toptan"}])
    body = (
        client(db_path, said)
        .post("/api/ask", json={"question": "Bu ay toptan müşterilerde şubelere göre ciro?"})
        .json()
    )
    assert body["kind"] == "answer"
    assert body["measure"] == "Satış cirosu"
    assert body["meaning"].endswith("mekanlar dahil değil.")
    assert body["period"] == "Aralık 2026 (1-13)"
    assert body["filters"] == [{"label": "Müşteri segmenti", "value": "toptan"}]
    assert body["columns"] == ["Şube", "Satış cirosu"]
    assert body["rows"][0]["text"].endswith(" TL")
    assert isinstance(body["rows"][0]["value"], int)
    assert body["sql"].startswith("SELECT b.name")
    assert body["params"]["f0"] == "toptan"


@pytest.mark.parametrize(
    ("question", "said", "period"),
    [
        ("Kasım ayında ciro?", plan(), "Kasım 2026"),
        ("Bu yıl ciro?", plan(), "1 Ocak 2026 - 13 Aralık 2026"),
        ("Toplam ciro?", plan(), "Tüm zamanlar"),
        ("Şeker stoğu?", plan(metric="stok"), "Şu anki durum (13 Aralık 2026)"),
    ],
)
def test_the_period_is_spelled_out(db_path: Path, question: str, said: str, period: str) -> None:
    assert (
        client(db_path, said).post("/api/ask", json={"question": question}).json()["period"]
        == period
    )


def test_a_refusal_gives_its_reason(db_path: Path) -> None:
    body = (
        client(db_path, plan(metric="yok"))
        .post("/api/ask", json={"question": "Rakiplerimiz kim?"})
        .json()
    )
    assert body["kind"] == "refusal"
    assert "cevaplayamıyorum" in body["reason"]


def test_a_model_that_is_down_is_an_error_the_page_can_show(db_path: Path) -> None:
    down = ModelError("Ollama is not running at http://localhost:11434.")
    body = client(db_path, down).post("/api/ask", json={"question": "Ciro?"}).json()
    assert body["kind"] == "error"
    assert "Ollama is not running" in body["message"]


@pytest.mark.parametrize("question", ["", "x" * 301])
def test_an_empty_or_huge_question_is_rejected(db_path: Path, question: str) -> None:
    response = client(db_path, plan()).post("/api/ask", json={"question": question})
    assert response.status_code == 422


def test_the_morning_summary_needs_no_model(db_path: Path) -> None:
    body = client(db_path, ModelError("the model is not running")).get("/api/brief").json()
    assert body["day"] == "13 Aralık 2026"
    assert [finding["kind"] for finding in body["findings"]] == [
        "low_stock",
        "overdue",
        "price_jump",
        "invoice_mismatch",
    ]
    assert all(finding["sql"].startswith("SELECT") for finding in body["findings"])


def test_serve_listens_where_it_is_told_to(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A container must listen on 0.0.0.0, a laptop stays on 127.0.0.1 by default."""
    import uvicorn

    from aurora.cli import main

    seen: list[str] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, host, **_: seen.append(host))
    db = str(tmp_path / "demo.sqlite3")
    assert main(["serve", "--no-docs", "--db", db]) == 0
    assert main(["serve", "--no-docs", "--db", db, "--host", "0.0.0.0"]) == 0
    assert seen == ["127.0.0.1", "0.0.0.0"]
