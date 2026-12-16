"""Vector store adapters."""

from __future__ import annotations

import uuid
from typing import Any, Protocol

from .config import Settings
from .models import VectorPoint

_NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")


def point_id(chunk_id: str) -> str:
    """Qdrant accepts UUIDs or integers only, so map chunk ids into a fixed namespace."""
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


class VectorStore(Protocol):
    def ensure(self, dim: int, model: str) -> None: ...
    def upsert(self, points: list[VectorPoint]) -> None: ...
    def delete_doc(self, doc_id: str) -> None: ...
    def count(self) -> int: ...
    def doc_ids(self) -> set[str]: ...
    def reset(self) -> None: ...


class InMemoryVectorStore:
    """Dict-backed store used by unit tests and ``--store memory`` dry runs."""

    def __init__(self) -> None:
        self.points: dict[str, VectorPoint] = {}

    def ensure(self, dim: int, model: str) -> None:
        self.dim = dim
        self.model = model

    def upsert(self, points: list[VectorPoint]) -> None:
        for point in points:
            self.points[point.id] = point

    def delete_doc(self, doc_id: str) -> None:
        for key in [k for k, p in self.points.items() if p.payload.get("doc_id") == doc_id]:
            del self.points[key]

    def count(self) -> int:
        return len(self.points)

    def doc_ids(self) -> set[str]:
        return {str(p.payload.get("doc_id")) for p in self.points.values()}

    def reset(self) -> None:
        self.points.clear()


class QdrantVectorStore:
    """Qdrant adapter. The client is imported lazily so tests need no extra dependency."""

    def __init__(self, settings: Settings) -> None:
        if not settings.qdrant_url:
            raise RuntimeError("QDRANT_URL must be set for the qdrant store")
        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "Qdrant store needs qdrant-client: pip install 'searchme-kb[qdrant]'"
            ) from exc
        self.collection = settings.collection
        self._client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)

    def ensure(self, dim: int, model: str) -> None:
        from qdrant_client import models as qm

        existing = [c.name for c in self._client.get_collections().collections]
        if self.collection not in existing:
            self._client.create_collection(
                collection_name=self.collection,
                vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
            )
        self._client.create_payload_index(
            collection_name=self.collection,
            field_name="doc_id",
            field_schema=qm.PayloadSchemaType.KEYWORD,
        )

    def upsert(self, points: list[VectorPoint]) -> None:
        from qdrant_client import models as qm

        if not points:
            return
        self._client.upsert(
            collection_name=self.collection,
            points=[
                qm.PointStruct(id=point.id, vector=point.vector, payload=point.payload)
                for point in points
            ],
            wait=True,
        )

    def _filter(self, doc_id: str) -> Any:
        from qdrant_client import models as qm

        return qm.Filter(must=[qm.FieldCondition(key="doc_id", match=qm.MatchValue(value=doc_id))])

    def delete_doc(self, doc_id: str) -> None:
        from qdrant_client import models as qm

        condition = self._filter(doc_id)
        if hasattr(qm, "FilterSelector"):
            selector = qm.FilterSelector(filter=condition)
        else:  # newer clients renamed the selector type
            selector = qm.Filter(filter=condition)
        self._client.delete(
            collection_name=self.collection, points_selector=selector, wait=True
        )

    def count(self) -> int:
        return int(self._client.count(collection_name=self.collection, exact=True).count)

    def doc_ids(self) -> set[str]:
        ids: set[str] = set()
        offset = None
        while True:
            records, offset = self._client.scroll(
                collection_name=self.collection,
                with_payload=["doc_id"],
                with_vectors=False,
                limit=512,
                offset=offset,
            )
            for record in records:
                if record.payload and record.payload.get("doc_id"):
                    ids.add(str(record.payload["doc_id"]))
            if offset is None:
                return ids

    def reset(self) -> None:
        from qdrant_client import models as qm

        self._client.delete_collection(collection_name=self.collection)


def build_store(name: str, settings: Settings) -> VectorStore:
    if name == "memory":
        return InMemoryVectorStore()
    if name == "qdrant":
        return QdrantVectorStore(settings)
    raise ValueError(f"unknown store {name!r}")
