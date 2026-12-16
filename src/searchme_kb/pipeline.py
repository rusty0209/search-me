"""Ingestion pipeline: load, validate, chunk, embed, store, record.

Design notes live in ``docs/provenance.md`` and the README. The short version:

* change detection uses a fingerprint over text *and* payload metadata, so a
  frontmatter-only edit re-indexes;
* identical normalized text is indexed once, canonicalised on the smallest ``doc_id``;
* deletions are explicit (``prune=True``); otherwise vanished documents are marked
  ``missing_from_source`` in the ledger and left in the store;
* ``dry_run`` performs no store or ledger writes.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .chunking import chunk_document
from .config import Settings
from .embeddings import Embedder, EmbeddingUnavailable, build_embedder, embedding_text
from .errors import DocumentError, KnowledgeError
from .ledger import Ledger
from .loaders import is_supported, load_path
from .models import Chunk, IngestStats, LoadedDoc, VectorPoint
from .store import VectorStore, build_store, point_id


@dataclass
class IngestResult:
    stats: IngestStats = field(default_factory=IngestStats)
    documents: list[dict] = field(default_factory=list)
    chunks_total: int = 0

    def as_dict(self) -> dict:
        return {
            "stats": self.stats.as_dict(),
            "documents": list(self.documents),
            "chunks_total": self.chunks_total,
        }


def discover(root: Path) -> list[Path]:
    """All supported files under ``root``, sorted for deterministic runs."""
    files = [
        path
        for path in root.rglob("*")
        if path.is_file() and not path.name.startswith(".") and is_supported(path)
    ]
    return sorted(files)


def load_knowledge(root: Path) -> tuple[list[LoadedDoc], list[dict[str, str]]]:
    """Load every document, returning documents and per-file errors.

    A file that fails does not abort the run; a duplicate ``doc_id`` across files is an
    error because silently merging two documents would corrupt provenance.
    """
    if not root.exists():
        raise KnowledgeError(f"knowledge directory not found: {root}")

    docs: list[LoadedDoc] = []
    errors: list[dict[str, str]] = []
    seen: dict[str, str] = {}

    for path in discover(root):
        try:
            loaded = load_path(path, root)
        except DocumentError as exc:
            errors.append({"path": str(path.relative_to(root)), "error": str(exc)})
            continue
        for doc in loaded:
            previous = seen.get(doc.doc_id)
            if previous is not None:
                errors.append(
                    {
                        "path": doc.meta.source_path,
                        "error": f"duplicate doc_id {doc.doc_id!r} also declared by {previous}",
                    }
                )
                continue
            seen[doc.doc_id] = doc.meta.source_path
            docs.append(doc)

    docs.sort(key=lambda doc: doc.doc_id)
    return docs, errors


def _payload(
    chunk: Chunk,
    doc: LoadedDoc,
    content_hash: str,
    embedding_model: str,
) -> dict:
    payload = doc.meta.payload_fields()
    payload.update(
        {
            "chunk_id": chunk.chunk_id,
            "text": chunk.text,
            "ordinal": chunk.ordinal,
            "section_path": chunk.section_path,
            "locator": chunk.locator,
            "char_start": chunk.char_start,
            "char_end": chunk.char_end,
            "content_hash": content_hash,
            "embedding_model": embedding_model,
        }
    )
    return payload


def _points(
    chunks: list[Chunk],
    doc: LoadedDoc,
    embedder: Embedder,
    content_hash: str,
    batch_size: int,
) -> list[VectorPoint]:
    points: list[VectorPoint] = []
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectors = embedder.embed(
            [embedding_text(doc.meta.title, chunk.section_path, chunk.text) for chunk in batch]
        )
        for chunk, vector in zip(batch, vectors):
            points.append(
                VectorPoint(
                    id=point_id(chunk.chunk_id),
                    vector=list(vector),
                    payload=_payload(chunk, doc, content_hash, embedder.model),
                )
            )
    return points


def ingest(
    knowledge_dir: str | Path = "knowledge",
    *,
    store: VectorStore | None = None,
    ledger: Ledger | None = None,
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    prune: bool = False,
    dry_run: bool = False,
    force: bool = False,
    include_private: bool = True,
    authoritative: bool = False,
    reset: bool = False,
) -> IngestResult:
    """Run the ingestion pipeline.

    ``authoritative`` makes the store mirror the knowledge directory without trusting the
    ledger. It is for deployments where the ledger is ephemeral (a free web instance that
    loses its disk) but the vector store is persistent. Each document is replaced rather
    than appended to, so edited documents cannot leave stale chunks behind, and any
    document in the store that is not in the current source set is deleted. That includes
    documents filtered out by ``include_private=False``.
    """
    settings = settings or Settings.from_env()
    root = Path(knowledge_dir)
    result = IngestResult()
    if embedder is None:
        embedder = build_embedder(settings)
    reason = getattr(embedder, "unavailable_reason", None)
    if reason:
        # Refuse before touching the store: a failed model load must never rewrite vectors.
        raise EmbeddingUnavailable(reason)
    if reset and store is not None and not dry_run:
        # Rebuild the collection from scratch, e.g. after changing the embedding model.
        store.reset()
        force = True

    docs, load_errors = load_knowledge(root)
    result.stats.errors.extend(load_errors)
    result.stats.failed += len(load_errors)

    if not include_private:
        skipped = [doc for doc in docs if doc.meta.visibility == "private"]
        docs = [doc for doc in docs if doc.meta.visibility != "private"]
        for doc in skipped:
            result.documents.append(
                {"doc_id": doc.doc_id, "status": "skipped_private", "chunks": 0}
            )

    # Duplicate detection by identical normalized text.
    by_hash: dict[str, list[LoadedDoc]] = defaultdict(list)
    for doc in docs:
        by_hash[doc.content_hash].append(doc)

    canonical: dict[str, LoadedDoc] = {}
    duplicate_of: dict[str, str] = {}
    for group in by_hash.values():
        group.sort(key=lambda doc: doc.doc_id)
        canonical[group[0].doc_id] = group[0]
        for dupe in group[1:]:
            duplicate_of[dupe.doc_id] = group[0].doc_id

    if store is not None and not dry_run:
        store.ensure(embedder.dim, embedder.model)

    current_ids = {doc.doc_id for doc in docs}

    for doc in docs:
        doc_id = doc.doc_id
        previous = ledger.get(doc_id) if ledger else None

        if doc_id in duplicate_of:
            target = duplicate_of[doc_id]
            result.stats.duplicates += 1
            if (
                store is not None
                and not dry_run
                and (authoritative or (previous and previous.status == "indexed"))
            ):
                store.delete_doc(doc_id)
            if ledger and not dry_run:
                ledger.upsert(
                    doc_id=doc_id,
                    path=doc.meta.source_path,
                    content_hash=doc.content_hash,
                    fingerprint=doc.fingerprint,
                    doc_version=doc.meta.version,
                    updated_at=doc.meta.updated_at,
                    chunk_count=0,
                    status="duplicate",
                    duplicate_of=target,
                    visibility=doc.meta.visibility,
                    meta={"title": doc.meta.title, "doc_type": doc.meta.doc_type},
                )
            result.documents.append(
                {"doc_id": doc_id, "status": "duplicate", "duplicate_of": target, "chunks": 0}
            )
            continue

        chunks = chunk_document(
            doc,
            max_chars=settings.chunk_max_chars,
            min_chars=settings.chunk_min_chars,
        )
        result.chunks_total += len(chunks)

        unchanged = (
            not force
            and not authoritative
            and previous is not None
            and previous.status == "indexed"
            and previous.fingerprint == doc.fingerprint
        )
        if unchanged:
            result.stats.unchanged += 1
            result.documents.append(
                {"doc_id": doc_id, "status": "unchanged", "chunks": len(chunks)}
            )
            continue

        status = "updated" if previous is not None else "added"
        if store is not None and not dry_run:
            # Embed first: if the model fails, the old vectors for this document survive.
            points = _points(chunks, doc, embedder, doc.content_hash, settings.batch_size)
            if authoritative or (previous is not None and previous.status == "indexed"):
                store.delete_doc(doc_id)
            store.upsert(points)
            result.stats.chunks_written += len(points)
        if ledger and not dry_run:
            ledger.upsert(
                doc_id=doc_id,
                path=doc.meta.source_path,
                content_hash=doc.content_hash,
                fingerprint=doc.fingerprint,
                doc_version=doc.meta.version,
                updated_at=doc.meta.updated_at,
                chunk_count=len(chunks),
                status="indexed",
                duplicate_of=None,
                visibility=doc.meta.visibility,
                meta={
                    "title": doc.meta.title,
                    "doc_type": doc.meta.doc_type,
                    "evidence_grade": doc.meta.evidence_grade,
                    "claim_status": doc.meta.claim_status,
                },
            )
        if status == "added":
            result.stats.added += 1
        else:
            result.stats.updated += 1
        result.documents.append({"doc_id": doc_id, "status": status, "chunks": len(chunks)})

    if authoritative and store is not None and not dry_run:
        for stale in sorted(store.doc_ids() - current_ids):
            store.delete_doc(stale)
            result.stats.deleted += 1
            result.documents.append({"doc_id": stale, "status": "deleted_stale", "chunks": 0})

    if ledger:
        vanished = [
            record.doc_id
            for record in ledger.all().values()
            if record.doc_id not in current_ids
            and record.status != "missing_from_source"
            # A public-only run is not evidence that a private document vanished.
            and (include_private or record.visibility != "private")
        ]
        vanished = sorted(vanished)
        if prune:
            for doc_id in vanished:
                record = ledger.get(doc_id)
                if store is not None and not dry_run and record and record.status == "indexed":
                    store.delete_doc(doc_id)
                if not dry_run:
                    ledger.delete(doc_id)
                result.stats.deleted += 1
                result.documents.append({"doc_id": doc_id, "status": "deleted", "chunks": 0})
        else:
            result.stats.missing_from_source += len(vanished)
            if not dry_run:
                ledger.mark_missing(vanished)
            for doc_id in vanished:
                result.documents.append(
                    {"doc_id": doc_id, "status": "missing_from_source", "chunks": 0}
                )

    return result


def validate(knowledge_dir: str | Path = "knowledge") -> dict:
    """Check the corpus without touching any store: load errors, duplicates, chunk counts."""
    root = Path(knowledge_dir)
    docs, errors = load_knowledge(root)
    settings = Settings.from_env()

    by_hash: dict[str, list[str]] = defaultdict(list)
    for doc in docs:
        by_hash[doc.content_hash].append(doc.doc_id)
    duplicates = {
        doc_id: sorted(ids)[0]
        for ids in by_hash.values()
        if len(ids) > 1
        for doc_id in sorted(ids)[1:]
    }

    per_doc = []
    for doc in docs:
        chunks = chunk_document(
            doc, max_chars=settings.chunk_max_chars, min_chars=settings.chunk_min_chars
        )
        per_doc.append(
            {
                "doc_id": doc.doc_id,
                "path": doc.meta.source_path,
                "doc_type": doc.meta.doc_type,
                "evidence_grade": doc.meta.evidence_grade,
                "claim_status": doc.meta.claim_status,
                "chunks": len(chunks),
                "max_chunk_chars": max((len(c.text) for c in chunks), default=0),
            }
        )

    return {
        "documents": len(docs),
        "errors": errors,
        "duplicates": duplicates,
        "documents_detail": per_doc,
        "doc_types": _tally(doc.meta.doc_type for doc in docs),
        "evidence_grades": _tally(doc.meta.evidence_grade for doc in docs),
        "claim_statuses": _tally(doc.meta.claim_status for doc in docs),
    }


def _tally(values) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))
