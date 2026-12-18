"""The one place that talks to a model.

Everything else asks for `VisionModel`, `TextModel` or `Embedder`, so tests run without a model.
Two providers live here: Ollama on this machine (the default), and any server that speaks the
OpenAI chat and embeddings API. `AURORA_PROVIDER` picks one.
"""

import base64
import os
from typing import Any, Protocol

import httpx

# Not "localhost": on Windows that is tried over IPv6 first, and each new connection waits about
# two seconds for it to fail before falling back.
DEFAULT_HOST = "http://127.0.0.1:11434"
DEFAULT_MODEL = "gemma3:4b"
DEFAULT_EMBEDDER = "bge-m3"
DEFAULT_API_BASE = "https://api.openai.com/v1"
PROVIDERS = ("ollama", "openai")


class ModelError(RuntimeError):
    """The model could not be reached or did not answer."""


class VisionModel(Protocol):
    def read_json(self, prompt: str, image: bytes, schema: dict[str, Any]) -> str:
        """Ask about one image and get back text that should be JSON in the given shape."""
        ...


class TextModel(Protocol):
    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        """Ask in words and get back text that should be JSON in the given shape."""
        ...


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        """One vector for each text, in the same order."""
        ...


class OllamaEmbedder:
    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model or os.environ.get("AURORA_EMBEDDER", DEFAULT_EMBEDDER)
        self.host = (host or os.environ.get("OLLAMA_HOST", DEFAULT_HOST)).rstrip("/")
        self._client = client or httpx.Client(timeout=180)

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            response = self._client.post(
                f"{self.host}/api/embed", json={"model": self.model, "input": texts}
            )
            response.raise_for_status()
            vectors = response.json()["embeddings"]
        except httpx.ConnectError as error:
            raise ModelError(f"Ollama is not running at {self.host}.") from error
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ModelError(f"Ollama did not embed: {error}") from error
        if len(vectors) != len(texts):
            raise ModelError(f"Asked for {len(texts)} embeddings, got {len(vectors)}.")
        return [[float(value) for value in vector] for vector in vectors]


class OllamaModel:
    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model or os.environ.get("AURORA_MODEL", DEFAULT_MODEL)
        self.host = (host or os.environ.get("OLLAMA_HOST", DEFAULT_HOST)).rstrip("/")
        # The first call loads the model into memory and can take a minute.
        self._client = client or httpx.Client(timeout=180)

    def read_json(self, prompt: str, image: bytes, schema: dict[str, Any]) -> str:
        encoded = base64.b64encode(image).decode("ascii")
        return self._chat({"role": "user", "content": prompt, "images": [encoded]}, schema)

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        return self._chat({"role": "user", "content": prompt}, schema)

    def _chat(self, message: dict[str, Any], schema: dict[str, Any]) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "format": schema,
            # Reading is not creative work: the same input should give the same answer.
            "options": {"temperature": 0},
            "messages": [message],
        }
        try:
            response = self._client.post(f"{self.host}/api/chat", json=payload)
            response.raise_for_status()
            return str(response.json()["message"]["content"])
        except httpx.ConnectError as error:
            raise ModelError(f"Ollama is not running at {self.host}.") from error
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ModelError(f"Ollama did not answer: {error}") from error


class _OpenAICompatible:
    """What the chat model and the embedder share: where the server is and how to sign in."""

    def __init__(
        self,
        model: str | None,
        model_variable: str,
        base: str | None,
        key: str | None,
        client: httpx.Client | None,
    ) -> None:
        chosen = model or os.environ.get(model_variable)
        if not chosen:
            raise ModelError(f"No model name. Pass one or set {model_variable}.")
        self.model = chosen
        self.base = (base or os.environ.get("AURORA_API_BASE", DEFAULT_API_BASE)).rstrip("/")
        # The key is only ever read from the environment and only ever sent as a header.
        self._key = key or os.environ.get("AURORA_API_KEY", "")
        self._client = client or httpx.Client(timeout=180)

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        try:
            response = self._client.post(f"{self.base}{path}", json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.ConnectError as error:
            raise ModelError(f"No model server at {self.base}.") from error
        except httpx.HTTPStatusError as error:
            # The body can repeat what was sent, so only the status goes into the message.
            raise ModelError(f"The model server answered {error.response.status_code}.") from error
        except (httpx.HTTPError, ValueError) as error:
            raise ModelError(f"The model server did not answer: {error}") from error


class OpenAIModel(_OpenAICompatible):
    def __init__(
        self,
        model: str | None = None,
        base: str | None = None,
        key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        super().__init__(model, "AURORA_MODEL", base, key, client)

    def read_json(self, prompt: str, image: bytes, schema: dict[str, Any]) -> str:
        encoded = base64.b64encode(image).decode("ascii")
        content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
        ]
        return self._chat(content, schema)

    def answer_json(self, prompt: str, schema: dict[str, Any]) -> str:
        return self._chat(prompt, schema)

    def _chat(self, content: Any, schema: dict[str, Any]) -> str:
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "user", "content": content}],
            # Not strict: the schemas here allow optional fields, which strict mode refuses.
            # The answer is validated in code either way.
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": schema, "strict": False},
            },
        }
        body = self._post("/chat/completions", payload)
        try:
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError("The model server sent an answer in an unexpected shape.") from error


class OpenAIEmbedder(_OpenAICompatible):
    def __init__(
        self,
        model: str | None = None,
        base: str | None = None,
        key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        super().__init__(model, "AURORA_EMBEDDER", base, key, client)

    def embed(self, texts: list[str]) -> list[list[float]]:
        body = self._post("/embeddings", {"model": self.model, "input": texts})
        try:
            rows = sorted(body["data"], key=lambda row: int(row["index"]))
            vectors = [[float(value) for value in row["embedding"]] for row in rows]
        except (KeyError, TypeError, ValueError) as error:
            raise ModelError("The model server sent embeddings in an unexpected shape.") from error
        if len(vectors) != len(texts):
            raise ModelError(f"Asked for {len(texts)} embeddings, got {len(vectors)}.")
        return vectors


def provider() -> str:
    chosen = os.environ.get("AURORA_PROVIDER", "ollama").strip().lower()
    if chosen not in PROVIDERS:
        raise ModelError(f"AURORA_PROVIDER is {chosen!r}. It can be: {', '.join(PROVIDERS)}.")
    return chosen


def chat_model(model: str | None = None) -> OllamaModel | OpenAIModel:
    return OpenAIModel(model=model) if provider() == "openai" else OllamaModel(model=model)


def embedder(model: str | None = None) -> OllamaEmbedder | OpenAIEmbedder:
    return OpenAIEmbedder(model=model) if provider() == "openai" else OllamaEmbedder(model=model)
