"""The one place that talks to a model.

Everything else asks for `VisionModel`, so tests run without a model and another provider can be
added without touching the reader.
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
