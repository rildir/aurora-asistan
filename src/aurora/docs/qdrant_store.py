"""The same search by meaning, with the passages kept in Qdrant instead of a JSON file.

Thirty-two passages do not need a vector database. The file and a loop are faster to start and
have nothing to install. This is here so the store can be swapped without touching the search:
set `AURORA_VECTORS=qdrant`, and `QDRANT_URL` if a server is running. Without a URL it keeps
its files in `.aurora/qdrant`.
"""

import os
import re
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from aurora.docs.search import Vectors, passage_key
from aurora.llm import Embedder, ModelError

LOCAL = Path(".aurora/qdrant")


def wanted() -> bool:
    return os.environ.get("AURORA_VECTORS", "file").strip().lower() == "qdrant"


def connect() -> Any:
    try:
        from qdrant_client import QdrantClient
    except ImportError as error:
        raise ModelError(
            'AURORA_VECTORS=qdrant needs the client: pip install "aurora-asistan[qdrant]"'
        ) from error
    url = os.environ.get("QDRANT_URL")
    if url:
        return QdrantClient(url=url, api_key=os.environ.get("QDRANT_API_KEY") or None)
    LOCAL.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(LOCAL))


class QdrantVectors(Vectors):
    """One collection per embedding model, because vectors from two models cannot be compared."""

    def __init__(self, embedder: Embedder, client: Any) -> None:
        super().__init__(embedder)
        self.client = client
        self.made_by = str(getattr(embedder, "model", ""))
        name = re.sub(r"[^a-z0-9]+", "_", self.made_by.lower()).strip("_")
        self.collection = f"aurora_passages_{name}" if name else "aurora_passages"

    def nearest(self, texts: Sequence[str], question: str) -> list[int]:
        from qdrant_client import models

        ids = [str(uuid.uuid5(uuid.NAMESPACE_OID, passage_key(self.made_by, t))) for t in texts]
        self._store_missing(ids, texts)
        (asked,) = self.embedder.embed([question])
        # Only today's passages: the collection may still hold ones from an older document.
        found = self.client.query_points(
            self.collection,
            query=asked,
            query_filter=models.Filter(must=[models.HasIdCondition(has_id=list(ids))]),
            limit=len(ids),
        ).points
        place = {point_id: index for index, point_id in reversed(list(enumerate(ids)))}
        ranking = [place[str(point.id)] for point in found]
        return ranking + [index for index in range(len(ids)) if index not in set(ranking)]

    def _store_missing(self, ids: Sequence[str], texts: Sequence[str]) -> None:
        from qdrant_client import models

        held: set[str] = set()
        if self.client.collection_exists(self.collection):
            got = self.client.retrieve(self.collection, ids=list(ids), with_payload=False)
            held = {str(point.id) for point in got}
        new = {i: t for i, t in zip(ids, texts, strict=True) if i not in held}
        if not new:
            return
        vectors = self.embedder.embed(list(new.values()))
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(
                    size=len(vectors[0]), distance=models.Distance.COSINE
                ),
            )
        self.client.upsert(
            self.collection,
            points=[
                models.PointStruct(id=point_id, vector=vector, payload={"text": text})
                for (point_id, text), vector in zip(new.items(), vectors, strict=True)
            ],
        )
