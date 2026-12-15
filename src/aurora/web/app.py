"""One page, one endpoint. The page asks; the endpoint answers with the proof attached."""

import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from aurora.ask import journal as journal_file
from aurora.ask.assistant import Refusal, ask_traced, number
from aurora.ask.describe import day_text, describe
from aurora.ask.query import open_read_only
from aurora.brief import brief
from aurora.llm import ModelError, TextModel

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
) -> FastAPI:
    """`journal`: a file that gets one line per question. Left out, nothing is written."""
    app = FastAPI(title="Aurora Asistan", docs_url=None, redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE.read_text(encoding="utf-8")

    @app.post("/api/ask")
    def answer(asked: Asked) -> dict[str, Any]:
        started = time.perf_counter()
        # A connection per request: SQLite connections do not cross threads, and opening is cheap.
        db = open_read_only(db_path)
        try:
            got, trace = ask_traced(asked.question.strip(), model, db, today, checker)
        except ModelError as error:
            return {"kind": "error", "message": f"Modele ulaşılamadı. {error}"}
        finally:
            db.close()
        elapsed = time.perf_counter() - started
        if journal is not None:
            journal_file.write(journal, trace, elapsed, str(getattr(model, "model", "?")), now())
        seconds = round(elapsed, 1)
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
