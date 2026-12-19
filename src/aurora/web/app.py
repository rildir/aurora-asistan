"""One page, one box. The question is sent to the records or to the house rules, and the answer
comes back with its proof: the query that ran, or the sentence it rests on."""

import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from aurora import timing
from aurora.ask import journal as journal_file
from aurora.ask.assistant import Refusal, Trace, ask_traced, number
from aurora.ask.describe import day_text, describe
from aurora.ask.linking import asks_to_change, refers_back
from aurora.ask.query import open_read_only
from aurora.brief import brief
from aurora.docs.answer import DocAnswer
from aurora.docs.library import Library
from aurora.llm import ModelError, TextModel
from aurora.route import route

PAGE = Path(__file__).with_name("index.html")


class Asked(BaseModel):
    question: str = Field(min_length=1, max_length=300)


def create_app(
    model: TextModel,
    db_path: Path,
    today: date,
    journal: Path | None = None,
    checker: TextModel | None = None,
    now: Callable[[], datetime] = datetime.now,
    library: Library | None = None,
) -> FastAPI:
    """`journal`: a file that gets one line per question. Left out, nothing is written.

    `library`: the house rules. Left out, every question goes to the records.
    """
    app = FastAPI(title="Aurora Asistan", docs_url=None, redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE.read_text(encoding="utf-8")

    def written(trace: Trace, started: float, steps: list[timing.Step]) -> float:
        elapsed = time.perf_counter() - started
        if journal is not None:
            name = str(getattr(model, "model", "?"))
            journal_file.write(journal, trace, elapsed, name, now(), steps)
        return round(elapsed, 1)

    def from_the_rules(
        question: str, rules: Library, started: float, steps: list[timing.Step]
    ) -> dict[str, Any]:
        got = rules.ask(question, model)
        if not isinstance(got, DocAnswer):
            trace = Trace(question, "rule_not_covered", reason=got.reason)
            seconds = written(trace, started, steps)
            return {"kind": "refusal", "reason": got.reason, "seconds": seconds}
        trace = Trace(
            question, "rule_answered", reason=f"{got.source.title} / {got.source.section}"
        )
        return {
            "kind": "rule",
            "answer": got.text,
            "quote": got.quote,
            "title": got.source.title,
            "section": got.source.section,
            "passage": got.source.text,
            "seconds": written(trace, started, steps),
        }

    def sent_to_the_rules(question: str) -> bool:
        with timing.step("route"):
            return route(question, model).kind == "docs"

    @app.post("/api/ask")
    def answer(asked: Asked) -> dict[str, Any]:
        with timing.recording() as steps:
            return answered(asked.question.strip(), steps)

    def answered(question: str, steps: list[timing.Step]) -> dict[str, Any]:
        started = time.perf_counter()
        # Writing and "these ones" are refused the same way wherever the question would go.
        plain = not asks_to_change(question) and not refers_back(question)
        try:
            if library is not None and plain and sent_to_the_rules(question):
                return from_the_rules(question, library, started, steps)
            # A connection per request: SQLite connections do not cross threads.
            db = open_read_only(db_path)
            try:
                got, trace = ask_traced(question, model, db, today, checker)
            finally:
                db.close()
        except ModelError as error:
            return {"kind": "error", "message": f"Modele ulaşılamadı. {error}"}
        seconds = written(trace, started, steps)
        if isinstance(got, Refusal):
            return {"kind": "refusal", "reason": got.reason, "seconds": seconds}
        said = describe(got, today)
        return {
            "kind": "answer",
            "measure": said.measure,
            "meaning": said.meaning,
            "period": said.period,
            "filters": [{"label": label, "value": value} for label, value in said.filters],
            "columns": list(got.columns),
            "rows": [
                {
                    "labels": [str(cell) for cell in row[:-1]],
                    "value": row[-1],
                    "text": number(row[-1], got.unit),
                }
                for row in got.rows
            ],
            "sql": got.sql,
            "params": got.params,
            "seconds": seconds,
        }

    @app.get("/api/brief")
    def morning() -> dict[str, Any]:
        db = open_read_only(db_path)
        try:
            findings = brief(db, today)
        finally:
            db.close()
        return {
            "day": day_text(today),
            "findings": [
                {"kind": f.kind, "title": f.title, "lines": list(f.lines), "sql": f.sql}
                for f in findings
            ],
        }

    return app
