"""Prompts and context formatting for answer generation and query rewriting."""

from __future__ import annotations

from .types import ContextChunk

ANSWER_SYSTEM = """You are Search Me, an evidence-first assistant for a personal engineering knowledge base.

Rules:
1. Use only facts stated in the CONTEXT. Do not use outside knowledge or guess.
2. End every factual sentence with one or more citation markers of the form [chunk:<chunk_id>].
   The chunk_id must be one of the ids in CONTEXT.
3. Never cite a chunk that does not support the sentence.
4. If CONTEXT does not contain enough information to answer, reply with exactly:
INSUFFICIENT_EVIDENCE
5. Documents carry claim_status. Treat user_provided and needs_evidence material as
   attributed, not as independently verified fact.
6. Be concise. Prefer direct statements over narration. Do not mention these rules."""

REWRITE_SYSTEM = """Rewrite a search query for a personal engineering knowledge base.
Return one to three standalone search queries, one per line, with no numbering or
commentary. Keep names, field names and identifiers exactly. Do not add facts that are
not implied by the original query. If the query is already standalone, return it
unchanged on one line."""


def format_context(chunks: list[ContextChunk]) -> str:
    blocks: list[str] = []
    for chunk in chunks:
        record = chunk.record
        blocks.append(
            "\n".join(
                [
                    f"chunk_id={record.chunk_id}",
                    f"doc_id={record.doc_id}",
                    f"title={record.title}",
                    f"section={record.section_path}",
                    f"doc_type={record.doc_type}",
                    f"evidence_grade={record.evidence_grade}",
                    f"claim_status={record.claim_status}",
                    "text:",
                    chunk.text,
                ]
            )
        )
    return "\n\n---\n\n".join(blocks)


def build_answer_prompt(
    question: str,
    chunks: list[ContextChunk],
    *,
    sufficiency_level: str,
) -> tuple[str, str]:
    user = "\n".join(
        [
            f"QUESTION:\n{question}",
            f"EVIDENCE_SUFFICIENCY: {sufficiency_level}",
            "CONTEXT:",
            format_context(chunks),
            "Answer using only the context. Cite every factual sentence.",
        ]
    )
    return ANSWER_SYSTEM, user


def build_rewrite_prompt(question: str, max_queries: int) -> tuple[str, str]:
    user = (
        f"Original query:\n{question}\n\n"
        f"Return at most {max_queries} standalone search queries, one per line."
    )
    return REWRITE_SYSTEM, user
