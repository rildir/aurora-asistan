"""Find the passages most likely to hold the answer. Three ways, so they can be compared.

- by words (BM25): the passages that share the question's rarer words,
- by meaning: the passages whose embedding is closest to the question's,
- both: each makes its own ranking and the two are merged.

Words need no model and cannot find "geri vermek" when the passage says "iade". Meaning can, and
can also drift to a passage that merely sounds alike. Which is better here is measured.
"""

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from aurora.ask.linking import fold
from aurora.docs.chunks import Chunk
from aurora.llm import Embedder

Method = Literal["words", "meaning", "both"]

# Turkish hangs its grammar on the end of the word: iade, iadesi, iadeler, iadelerde. Keeping the
# first five letters is a crude way to treat them as one word. It is wrong for some words and
# needs no dictionary.
STEM = 5
_STOP = {"ve", "ile", "icin", "bir", "bu", "da", "de", "mi", "mu", "ne", "kac", "var", "ya"}
K1, B = 1.5, 0.75
RRF = 60


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9]+", fold(text))
    return [word[:STEM] for word in found if word not in _STOP]


def by_words(chunks: Sequence[Chunk], question: str) -> list[int]:
    """Chunk indexes, best first. A chunk sharing no word with the question is left out."""
    bags = [Counter(words(chunk.searchable)) for chunk in chunks]
    mean = sum(sum(bag.values()) for bag in bags) / len(bags)
    asked = set(words(question))
    scores = []
    for index, bag in enumerate(bags):
        length = sum(bag.values())
        score = 0.0
        for word in asked:
            holding = sum(word in other for other in bags)
            if not bag[word]:
                continue
            rarity = math.log(1 + (len(bags) - holding + 0.5) / (holding + 0.5))
            often = bag[word] * (K1 + 1) / (bag[word] + K1 * (1 - B + B * length / mean))
            score += rarity * often
        if score > 0:
            scores.append((score, index))
    return [index for _, index in sorted(scores, key=lambda pair: (-pair[0], pair[1]))]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1.0)


def passage_key(made_by: str, text: str) -> str:
    return hashlib.sha256(f"{made_by}\n{text}".encode()).hexdigest()


class Vectors:
    """The embedding of every passage, kept in a file so a passage is embedded once."""

    def __init__(self, embedder: Embedder, cache: Path | None = None) -> None:
        self.embedder = embedder
        self.cache = cache
        self._known: dict[str, list[float]] = {}
        if cache is not None and cache.is_file():
            self._known = json.loads(cache.read_text(encoding="utf-8"))

    def of(self, texts: Sequence[str]) -> list[list[float]]:
        # The embedder's name is part of the key: vectors from two models cannot be compared.
        made_by = str(getattr(self.embedder, "model", ""))
        keys = [passage_key(made_by, text) for text in texts]
        new = {key: text for key, text in zip(keys, texts, strict=True) if key not in self._known}
        if new:
            embedded = self.embedder.embed(list(new.values()))
            self._known.update(zip(new, embedded, strict=True))
            if self.cache is not None:
                self.cache.parent.mkdir(parents=True, exist_ok=True)
                self.cache.write_text(json.dumps(self._known), encoding="utf-8")
        return [self._known[key] for key in keys]

    def nearest(self, texts: Sequence[str], question: str) -> list[int]:
        """Indexes into `texts`, closest to the question first."""
        stored = self.of(texts)
        (asked,) = self.embedder.embed([question])
        scores = [(_cosine(asked, vector), index) for index, vector in enumerate(stored)]
        return [index for _, index in sorted(scores, key=lambda pair: (-pair[0], pair[1]))]


def by_meaning(chunks: Sequence[Chunk], question: str, vectors: Vectors) -> list[int]:
    return vectors.nearest([chunk.searchable for chunk in chunks], question)


def merged(rankings: Sequence[Sequence[int]]) -> list[int]:
    """Reciprocal rank fusion: a passage near the top of either list ends near the top."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for place, index in enumerate(ranking):
            scores[index] = scores.get(index, 0.0) + 1 / (RRF + place + 1)
    return [index for index, _ in sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))]


def search(
    chunks: Sequence[Chunk],
    question: str,
    method: Method = "words",
    vectors: Vectors | None = None,
    top: int = 3,
) -> list[Chunk]:
    if method != "words" and vectors is None:
        raise ValueError("Searching by meaning needs an embedding model.")
    if method == "words":
        ranking = by_words(chunks, question)
    elif method == "meaning":
        assert vectors is not None
        ranking = by_meaning(chunks, question, vectors)
    else:
        assert vectors is not None
        ranking = merged([by_words(chunks, question), by_meaning(chunks, question, vectors)])
    return [chunks[index] for index in ranking[:top]]
