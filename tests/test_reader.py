import base64
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from aurora.invoice import UnreadableInvoice, read_invoice
from aurora.invoice.reader import EXTRACTION_SCHEMA
from aurora.llm import ModelError, OllamaModel, OpenAIEmbedder, OpenAIModel, chat_model

EXPECTED = (
    Path(__file__).parent.parent / "samples/invoices/kzr-2026-0001.expected.json"
).read_text(encoding="utf-8")


class Says:
    """A model that answers with a fixed text, and remembers what it was asked."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.asked: list[tuple[str, bytes, dict[str, Any]]] = []

    def read_json(self, prompt: str, image: bytes, schema: dict[str, Any]) -> str:
        self.asked.append((prompt, image, schema))
        return self.answer


def test_a_good_answer_becomes_an_invoice_with_no_findings() -> None:
    model = Says(EXPECTED)
    reading = read_invoice(b"png bytes", model)
    assert reading.invoice.fatura_no == "KZR2026000004871"
    assert not reading.needs_attention
    assert model.asked[0][1:] == (b"png bytes", EXTRACTION_SCHEMA)


def test_amounts_keep_their_digits() -> None:
    reading = read_invoice(b"", Says(EXPECTED))
    assert reading.invoice.kalemler[0].birim_fiyat == Decimal("18.40")
    assert str(reading.invoice.kalemler[0].birim_fiyat) == "18.40"


def test_the_first_run_misread_comes_back_flagged() -> None:
    answer = EXPECTED.replace("KZR2026000004871", "KZR2020600004871")
    reading = read_invoice(b"", Says(answer))
    assert reading.needs_attention
    assert [f.field for f in reading.findings] == ["fatura_no"]


@pytest.mark.parametrize(
    "answer",
    [
        "Üzgünüm, bu görüntüyü okuyamıyorum.",
        '{"satici_adi": "Yalnız ad"}',
        "[]",
        '{"kalemler": []}',
    ],
)
def test_an_answer_that_is_not_an_invoice_is_refused_with_what_the_model_said(answer: str) -> None:
    with pytest.raises(UnreadableInvoice) as caught:
        read_invoice(b"", Says(answer))
    assert caught.value.raw == answer


def ollama(handler: Any) -> OllamaModel:
    return OllamaModel(
        model="gemma3:4b",
        host="http://ollama.test",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_ollama_is_asked_for_a_repeatable_structured_answer_about_the_image() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": EXPECTED}})

    answer = ollama(handler).read_json("oku", b"\x89PNG", {"type": "object"})

    assert answer == EXPECTED
    assert seen["url"] == "http://ollama.test/api/chat"
    body = seen["body"]
    assert (body["model"], body["stream"], body["format"]) == (
        "gemma3:4b",
        False,
        {"type": "object"},
    )
    assert body["options"] == {"temperature": 0}
    assert body["messages"][0]["images"] == [base64.b64encode(b"\x89PNG").decode()]


def test_ollama_not_running_is_said_plainly() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(ModelError, match="not running at http://ollama.test"):
        ollama(handler).read_json("oku", b"", {})


def test_an_error_from_ollama_is_a_model_error() -> None:
    with pytest.raises(ModelError):
        ollama(lambda request: httpx.Response(404, json={"error": "model not found"})).read_json(
            "oku", b"", {}
        )


def openai_server(seen: list[httpx.Request], body: dict[str, Any]) -> httpx.Client:
    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)

    return httpx.Client(transport=httpx.MockTransport(respond))


def test_openai_model_sends_the_schema_and_the_key_as_a_header() -> None:
    seen: list[httpx.Request] = []
    body = {"choices": [{"message": {"content": '{"ok": true}'}}]}
    model = OpenAIModel(
        model="some-model", base="http://server/v1/", key="s3cret", client=openai_server(seen, body)
    )
    assert model.answer_json("soru", {"type": "object"}) == '{"ok": true}'
    sent = json.loads(seen[0].content)
    assert str(seen[0].url) == "http://server/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer s3cret"
    assert sent["temperature"] == 0
    assert sent["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert "s3cret" not in seen[0].content.decode()


def test_openai_model_keeps_the_reply_out_of_the_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key s3cret"})

    client = httpx.Client(transport=httpx.MockTransport(refuse))
    model = OpenAIModel(model="m", base="http://server/v1", key="s3cret", client=client)
    with pytest.raises(ModelError) as caught:
        model.answer_json("soru", {})
    assert "401" in str(caught.value)
    assert "s3cret" not in str(caught.value)


def test_openai_embedder_puts_vectors_back_in_order() -> None:
    body = {"data": [{"index": 1, "embedding": [2, 2]}, {"index": 0, "embedding": [1, 1]}]}
    got = OpenAIEmbedder(model="e", base="http://server/v1", client=openai_server([], body)).embed(
        ["bir", "iki"]
    )
    assert got == [[1.0, 1.0], [2.0, 2.0]]


def test_provider_is_ollama_unless_told_otherwise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AURORA_PROVIDER", raising=False)
    assert isinstance(chat_model("gemma3:4b"), OllamaModel)
    monkeypatch.setenv("AURORA_PROVIDER", "openai")
    assert isinstance(chat_model("some-model"), OpenAIModel)
    monkeypatch.setenv("AURORA_PROVIDER", "elsewhere")
    with pytest.raises(ModelError):
        chat_model("x")
