"""Vector stores: an in-memory fake for tests and a persistent local FAISS-backed store."""

from __future__ import annotations

import json
import math
import os
import uuid
from pathlib import Path
from typing import Any, Protocol

from .config import Settings
from .models import SearchHit, VectorPoint

_NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")


def point_id(chunk_id: str) -> str:
    """Deterministic point id for a chunk id (a UUID in a fixed namespace)."""
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


def matches_payload_filters(payload: dict[str, Any], filters: dict[str, list[str]] | None) -> bool:
    """True when every requested field matches at least one requested value.

    Lists are OR within a field and AND across fields. Array payload fields (tags,
    technologies) match when any element matches, .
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


class LocalVectorStore:
    """Persistent local vector store: exact cosine search on disk, no server and no API key.

    Vectors live in a FAISS ``IndexFlatIP`` over L2-normalised vectors, so inner product equals
    cosine similarity. When ``faiss`` is not installed the same files are searched with NumPy.
    Payloads, point ids, the vector dimension and the embedding model are stored next to the
    index in ``records.json``. Every mutation is written atomically, so the index survives a
    restart. Exact search is appropriate for a personal corpus of thousands of chunks.
    """

    SCHEMA = 1

    def __init__(self, settings: Settings) -> None:
        try:
            import numpy as np
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "The local vector store needs numpy and faiss-cpu: pip install 'searchme-kb[local]'"
            ) from exc
        self._np = np
        try:
            import faiss
        except ImportError:  # pragma: no cover - numpy fallback
            faiss = None
        self._faiss = faiss
        self.backend = "faiss" if faiss is not None else "numpy"
        self.directory = Path(settings.index_dir) / settings.collection
        self._ids: list[str] = []
        self._payloads: list[dict[str, Any]] = []
        self._matrix = np.zeros((0, 0), dtype="float32")
        self._index: Any = None
        self.dim: int | None = None
        self.model: str | None = None
        self._load()

    # --- persistence ---------------------------------------------------------------
    @property
    def _records_path(self) -> Path:
        return self.directory / "records.json"

    @property
    def _index_path(self) -> Path:
        return self.directory / "vectors.npy"

    def _load(self) -> None:
        if not self._records_path.exists() or not self._index_path.exists():
            return
        records = json.loads(self._records_path.read_text(encoding="utf-8"))
        matrix = self._np.load(self._index_path)
        if records.get("schema") != self.SCHEMA or matrix.shape[0] != len(records["ids"]):
            raise RuntimeError(
                f"local index at {self.directory} is corrupt or from another version; "
                "rebuild it with `python -m searchme_kb reindex --reset`"
            )
        self._ids = list(records["ids"])
        self._payloads = list(records["payloads"])
        self.dim = records.get("dim")
        self.model = records.get("model")
        self._matrix = matrix.astype("float32", copy=False)
        self._rebuild_index()

    def _rebuild_index(self) -> None:
        if self._faiss is not None and self._matrix.size:
            self._index = self._faiss.IndexFlatIP(self._matrix.shape[1])
            self._index.add(self._matrix)
        else:
            self._index = None

    def _save(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        records = {
            "schema": self.SCHEMA,
            "dim": self.dim,
            "model": self.model,
            "ids": self._ids,
            "payloads": self._payloads,
        }
        for path, writer in (
            (self._index_path, lambda handle: self._np.save(handle, self._matrix)),
            (self._records_path, lambda handle: handle.write(json.dumps(records).encode("utf-8"))),
        ):
            tmp = path.with_suffix(path.suffix + ".tmp")
            with tmp.open("wb") as handle:
                writer(handle)
            os.replace(tmp, path)

    def _normalise(self, vectors: Any) -> Any:
        np = self._np
        array = np.asarray(vectors, dtype="float32")
        if array.ndim == 1:
            array = array.reshape(1, -1)
        norms = np.linalg.norm(array, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return array / norms

    # --- VectorStore protocol -----------------------------------------------------
    def _models(self) -> set[str]:
        return {str(p.get("embedding_model") or "") for p in self._payloads} - {""}

    def compatibility(self, dim: int, model: str) -> str | None:
        if not self._ids:
            return None
        return mismatch_message(self.dim, self._models(), dim, model)

    def ensure(self, dim: int, model: str) -> None:
        problem = self.compatibility(dim, model)
        if problem:
            raise EmbeddingMismatchError(f"{problem}. {REINDEX_HINT}")
        self.dim = dim
        self.model = model

    def upsert(self, points: list[VectorPoint]) -> None:
        if not points:
            return
        np = self._np
        positions = {point_id_: i for i, point_id_ in enumerate(self._ids)}
        new_rows = self._normalise([point.vector for point in points])
        if self._matrix.size and self._matrix.shape[1] != new_rows.shape[1]:
            raise EmbeddingMismatchError(
                f"collection vectors have {self._matrix.shape[1]} dimensions but new vectors have "
                f"{new_rows.shape[1]}. {REINDEX_HINT}"
            )
        matrix = self._matrix if self._matrix.size else np.zeros((0, new_rows.shape[1]), dtype="float32")
        appended: list[Any] = []
        for point, row in zip(points, new_rows):
            if point.id in positions:
                matrix[positions[point.id]] = row
                self._payloads[positions[point.id]] = dict(point.payload)
            else:
                positions[point.id] = len(self._ids) + len(appended)
                self._ids.append(point.id)
                self._payloads.append(dict(point.payload))
                appended.append(row)
        if appended:
            matrix = np.vstack([matrix, np.vstack(appended)])
        self._matrix = matrix
        if self.dim is None:
            self.dim = int(matrix.shape[1])
        self._rebuild_index()
        self._save()

    def delete_doc(self, doc_id: str) -> None:
        keep = [i for i, p in enumerate(self._payloads) if p.get("doc_id") != doc_id]
        if len(keep) == len(self._ids):
            return
        self._ids = [self._ids[i] for i in keep]
        self._payloads = [self._payloads[i] for i in keep]
        self._matrix = self._matrix[keep] if keep else self._np.zeros((0, 0), dtype="float32")
        self._rebuild_index()
        self._save()

    def count(self) -> int:
        return len(self._ids)

    def doc_ids(self) -> set[str]:
        return {str(p.get("doc_id")) for p in self._payloads}

    def reset(self) -> None:
        self._ids, self._payloads = [], []
        self._matrix = self._np.zeros((0, 0), dtype="float32")
        self._index = None
        self.dim = None
        self.model = None
        for path in (self._records_path, self._index_path):
            if path.exists():
                path.unlink()

    def search(
        self,
        vector: list[float],
        limit: int,
        filters: dict[str, list[str]] | None = None,
    ) -> list[SearchHit]:
        if not self._ids or limit <= 0:
            return []
        query = self._normalise(vector)
        if query.shape[1] != self._matrix.shape[1]:
            return []
        # Exact search over everything, then filter: payload filters are rare and the corpus
        # is small, so this stays simple and returns the true top ``limit`` after filtering.
        total = len(self._ids)
        if self._index is not None:
            scores, rows = self._index.search(query, total)
            ranked = [(int(r), float(s)) for r, s in zip(rows[0], scores[0]) if r >= 0]
        else:
            all_scores = (self._matrix @ query[0]).tolist()
            ranked = sorted(enumerate(all_scores), key=lambda item: -item[1])
        hits: list[SearchHit] = []
        for row, score in ranked:
            payload = self._payloads[row]
            if not matches_payload_filters(payload, filters):
                continue
            hits.append(SearchHit(id=self._ids[row], score=score, payload=dict(payload)))
            if len(hits) >= limit:
                break
        hits.sort(key=lambda hit: (-hit.score, hit.id))
        return hits

    def payloads(self) -> list[dict[str, Any]]:
        return [dict(p) for p in self._payloads]


def build_store(name: str, settings: Settings) -> VectorStore:
    if name == "memory":
        return InMemoryVectorStore()
    if name in {"local", "faiss"}:
        return LocalVectorStore(settings)
    raise ValueError(f"unknown store {name!r}")
