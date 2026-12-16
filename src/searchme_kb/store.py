"""Vector store adapters."""

from __future__ import annotations

import math
import uuid
from typing import Any, Protocol

from .config import Settings
from .models import SearchHit, VectorPoint

_NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")


def point_id(chunk_id: str) -> str:
    """Qdrant accepts UUIDs or integers only, so map chunk ids into a fixed namespace."""
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


def matches_payload_filters(payload: dict[str, Any], filters: dict[str, list[str]] | None) -> bool:
    """True when every requested field matches at least one requested value.

    Lists are OR within a field and AND across fields. Array payload fields (tags,
    technologies) match when any element matches, mirroring Qdrant ``MatchAny``.
    """
    if not filters:
        return True
    for field, values in filters.items():
        if not values:
            continue
        actual = payload.get(field)
        if isinstance(actual, (list, tuple, set)):
            if not set(map(str, actual)) & set(map(str, values)):
                return False
        elif actual is None or str(actual) not in {str(value) for value in values}:
            return False
    return True


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class EmbeddingMismatchError(RuntimeError):
    """The collection was built with a different embedding model or dimension.

    Vectors from different models are not comparable, so mixing them silently corrupts
    ranking. The fix is a reindex into a rebuilt collection.
    """


def mismatch_message(collection_dim: int | None, collection_models: set[str], dim: int, model: str) -> str | None:
    """Describe an incompatibility between a collection and the active embedder, if any."""
    if dim and collection_dim is not None and collection_dim != dim:
        return (
            f"collection vectors have {collection_dim} dimensions but embedding model "
            f"'{model}' produces {dim}"
        )
    others = sorted(m for m in collection_models if m and m != model)
    if others:
        return (
            f"collection was indexed with embedding model {', '.join(repr(m) for m in others)} "
            f"but the active model is '{model}'"
        )
    return None


REINDEX_HINT = (
    "Reindex required: run `python -m searchme_kb reindex --reset` "
    "(or POST /api/ingest with {\"reset\": true}) to rebuild the collection."
)


class VectorStore(Protocol):
    def ensure(self, dim: int, model: str) -> None: ...
    def compatibility(self, dim: int, model: str) -> str | None: ...
    def upsert(self, points: list[VectorPoint]) -> None: ...
    def delete_doc(self, doc_id: str) -> None: ...
    def count(self) -> int: ...
    def doc_ids(self) -> set[str]: ...
    def reset(self) -> None: ...
    def search(
        self,
        vector: list[float],
        limit: int,
        filters: dict[str, list[str]] | None = None,
    ) -> list[SearchHit]: ...
    def payloads(self) -> list[dict[str, Any]]: ...


class InMemoryVectorStore:
    """Dict-backed store used by unit tests and ``--store memory`` dry runs."""

    def __init__(self) -> None:
        self.points: dict[str, VectorPoint] = {}

    dim: int | None = None
    model: str | None = None

    def _models(self) -> set[str]:
        return {str(p.payload.get("embedding_model") or "") for p in self.points.values()} - {""}

    def compatibility(self, dim: int, model: str) -> str | None:
        if not self.points:
            return None
        return mismatch_message(self.dim, self._models(), dim, model)

    def ensure(self, dim: int, model: str) -> None:
        problem = self.compatibility(dim, model)
        if problem:
            raise EmbeddingMismatchError(f"{problem}. {REINDEX_HINT}")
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
        self.dim = None
        self.model = None

    def search(
        self,
        vector: list[float],
        limit: int,
        filters: dict[str, list[str]] | None = None,
    ) -> list[SearchHit]:
        hits: list[SearchHit] = []
        for point in self.points.values():
            if not matches_payload_filters(point.payload, filters):
                continue
            hits.append(
                SearchHit(id=point.id, score=_cosine(vector, point.vector), payload=dict(point.payload))
            )
        hits.sort(key=lambda hit: (-hit.score, hit.id))
        return hits[: max(0, limit)]

    def payloads(self) -> list[dict[str, Any]]:
        return [dict(point.payload) for point in self.points.values()]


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

    def _collection_exists(self) -> bool:
        return self.collection in [c.name for c in self._client.get_collections().collections]

    def _collection_dim(self) -> int | None:
        params = self._client.get_collection(self.collection).config.params
        vectors = getattr(params, "vectors", None)
        size = getattr(vectors, "size", None)
        if size is None and isinstance(vectors, dict) and vectors:  # named vectors
            size = getattr(next(iter(vectors.values())), "size", None)
        return int(size) if size is not None else None

    def _indexed_models(self, limit: int = 256) -> set[str]:
        """Embedding models recorded in chunk payloads (a bounded sample of the collection)."""
        records, _ = self._client.scroll(
            collection_name=self.collection,
            with_payload=["embedding_model"],
            with_vectors=False,
            limit=limit,
        )
        return {
            str(r.payload["embedding_model"]) for r in records if r.payload and r.payload.get("embedding_model")
        }

    def compatibility(self, dim: int, model: str) -> str | None:
        """Why the active embedder cannot use this collection, or None if it can.

        Dimension comes from the collection config, and the model name from the
        ``embedding_model`` payload written with every chunk.
        """
        if not self._collection_exists():
            return None
        return mismatch_message(self._collection_dim(), self._indexed_models(), dim, model)

    def ensure(self, dim: int, model: str) -> None:
        from qdrant_client import models as qm

        if self._collection_exists():
            problem = self.compatibility(dim, model)
            if problem:
                raise EmbeddingMismatchError(f"{problem}. {REINDEX_HINT}")
        else:
            self._client.create_collection(
                collection_name=self.collection,
                vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
            )
        for field in (
            "doc_id",
            "doc_type",
            "evidence_grade",
            "claim_status",
            "visibility",
            "tags",
            "technologies",
        ):
            self._client.create_payload_index(
                collection_name=self.collection,
                field_name=field,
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

    def _filters(self, filters: dict[str, list[str]] | None) -> Any:
        from qdrant_client import models as qm

        if not filters:
            return None
        conditions = [
            qm.FieldCondition(key=field, match=qm.MatchAny(any=[str(v) for v in values]))
            for field, values in filters.items()
            if values
        ]
        return qm.Filter(must=conditions) if conditions else None

    def search(
        self,
        vector: list[float],
        limit: int,
        filters: dict[str, list[str]] | None = None,
    ) -> list[SearchHit]:
        query_filter = self._filters(filters)
        if hasattr(self._client, "query_points"):
            response = self._client.query_points(
                collection_name=self.collection,
                query=vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
            points = response.points
        else:  # pragma: no cover - older qdrant-client
            points = self._client.search(
                collection_name=self.collection,
                query_vector=vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
        return [
            SearchHit(id=str(point.id), score=float(point.score), payload=dict(point.payload or {}))
            for point in points
        ]

    def payloads(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        offset = None
        seen_offsets: set[str] = set()
        while True:
            page, offset = self._client.scroll(
                collection_name=self.collection,
                with_payload=True,
                with_vectors=False,
                limit=512,
                offset=offset,
            )
            records.extend(dict(record.payload or {}) for record in page)
            if offset is None or str(offset) in seen_offsets:
                return records
            seen_offsets.add(str(offset))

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
