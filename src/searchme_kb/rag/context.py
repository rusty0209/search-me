"""Context selection and token budgeting.

Why this stage exists: retrieval returns candidates ranked for relevance, but a prompt
has a hard token budget and duplicate or same-document chunks crowd out diversity. This
stage bounds how many chunks and tokens reach the model, enforces a per-document cap,
and records what was dropped. It never invents text: a truncated chunk is marked and
the original text remains in ``retrieved_chunks``.
"""

from __future__ import annotations

from .text import estimate_tokens
from .types import ContextChunk, ContextSelection, RankedChunk


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    window = text[:max_chars]
    cut = window.rfind(" ")
    if cut >= max_chars // 2:
        window = window[:cut]
    return window.rstrip()


def select_context(
    chunks: list[RankedChunk],
    *,
    max_chunks: int = 6,
    max_tokens: int = 3000,
    per_doc_limit: int = 3,
    chars_per_token: int = 4,
) -> ContextSelection:
    selection = ContextSelection()
    if max_chunks <= 0 or max_tokens <= 0:
        selection.dropped_chunks = [
            {"chunk_id": chunk.record.chunk_id, "reason": "zero_budget"} for chunk in chunks
        ]
        return selection

    per_doc: dict[str, int] = {}
    for chunk in chunks:
        if len(selection.chunks) >= max_chunks:
            selection.dropped_chunks.append(
                {"chunk_id": chunk.record.chunk_id, "reason": "max_chunks"}
            )
            continue
        doc_id = chunk.record.doc_id
        if per_doc.get(doc_id, 0) >= per_doc_limit:
            selection.dropped_chunks.append(
                {"chunk_id": chunk.record.chunk_id, "reason": "per_document_limit"}
            )
            continue

        text = chunk.record.text
        tokens = estimate_tokens(text, chars_per_token)
        if selection.total_tokens + tokens > max_tokens:
            if selection.chunks:
                selection.dropped_chunks.append(
                    {"chunk_id": chunk.record.chunk_id, "reason": "token_budget"}
                )
                continue
            # Always allow one shortened passage so a single long chunk can still be
            # answered from instead of failing the request outright.
            budget_chars = max_tokens * max(1, chars_per_token)
            text = _truncate(text, budget_chars)
            tokens = estimate_tokens(text, chars_per_token)
            if not text:
                selection.dropped_chunks.append(
                    {"chunk_id": chunk.record.chunk_id, "reason": "token_budget"}
                )
                continue
            selection.chunks.append(
                ContextChunk(ranked=chunk, text=text, estimated_tokens=tokens, truncated=True)
            )
            selection.total_tokens += tokens
            per_doc[doc_id] = per_doc.get(doc_id, 0) + 1
            continue

        selection.chunks.append(
            ContextChunk(ranked=chunk, text=text, estimated_tokens=tokens, truncated=False)
        )
        selection.total_tokens += tokens
        per_doc[doc_id] = per_doc.get(doc_id, 0) + 1
    return selection
