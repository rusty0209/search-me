"""Heading-aware and paragraph chunking with exact character offsets.

Invariant relied on by the answer layer later: ``chunk.text`` is exactly
``unit.text[chunk.char_start:chunk.char_end]``. Citations can therefore be re-hydrated
from the source instead of trusting model output.
"""

from __future__ import annotations

import hashlib
import re

from .models import Chunk, LoadedDoc, SourceUnit

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


def _chunk_id(doc_id: str, locator: str, section_path: str, ordinal: int, text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    key = f"{doc_id}|{locator}|{section_path}|{ordinal}|{digest}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:32]


def _paragraph_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    span = text[start:end]
    spans: list[tuple[int, int]] = []
    cursor = 0
    for part in span.split("\n\n"):
        if part.strip():
            lead = len(part) - len(part.lstrip())
            s = start + cursor + lead
            spans.append((s, s + len(part.strip())))
        cursor += len(part) + 2
    return spans


def _split_long(text: str, s: int, e: int, max_chars: int) -> list[tuple[int, int]]:
    """Split an oversized span on sentence boundaries, hard-cutting when needed."""
    pieces: list[tuple[int, int]] = []
    while e - s > max_chars:
        window = text[s : s + max_chars]
        cut = max(
            window.rfind(". "),
            window.rfind("! "),
            window.rfind("? "),
            window.rfind("; "),
            window.rfind("\n"),
        )
        cut = cut + 1 if cut >= max_chars // 2 else max_chars
        pieces.append((s, s + cut))
        s += cut
        while s < e and text[s].isspace():
            s += 1
    if e > s:
        pieces.append((s, e))
    return pieces


def _pack(
    text: str,
    spans: list[tuple[int, int]],
    *,
    max_chars: int,
    min_chars: int,
) -> list[tuple[int, int]]:
    pieces: list[tuple[int, int]] = []
    for s, e in spans:
        pieces.extend(_split_long(text, s, e, max_chars))

    packed: list[tuple[int, int]] = []
    current: list[int] | None = None
    for s, e in pieces:
        if current is None:
            current = [s, e]
        elif e - current[0] <= max_chars:
            current[1] = e
        else:
            packed.append((current[0], current[1]))
            current = [s, e]
    if current is not None:
        packed.append((current[0], current[1]))

    if len(packed) > 1 and (packed[-1][1] - packed[-1][0]) < min_chars:
        if packed[-1][1] - packed[-2][0] <= max_chars:
            last = packed.pop()
            prev = packed.pop()
            packed.append((prev[0], last[1]))
    return packed


def _markdown_sections(text: str) -> list[tuple[str, int, int]]:
    """Yield ``(section_path, start, end)`` for heading-delimited sections."""
    sections: list[tuple[str, int, int]] = []
    stack: list[tuple[int, str]] = []
    offset = 0
    content_start = 0
    in_fence = False

    def path() -> str:
        return " > ".join(title for _, title in stack) if stack else "preamble"

    for line in text.splitlines(keepends=True):
        line_start = offset
        offset += len(line)
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING.match(line.rstrip("\n"))
        if not match:
            continue
        end = line_start
        if text[content_start:end].strip():
            sections.append((path(), content_start, end))
        level = len(match.group(1))
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, match.group(2).strip()))
        content_start = offset

    if text[content_start:].strip():
        sections.append((path(), content_start, len(text)))
    return sections


def _chunk_unit(
    unit: SourceUnit,
    doc_id: str,
    *,
    start_ordinal: int,
    max_chars: int,
    min_chars: int,
) -> list[Chunk]:
    text = unit.text
    if unit.mode == "markdown":
        regions = _markdown_sections(text)
    else:
        regions = [(unit.locator, 0, len(text))]

    chunks: list[Chunk] = []
    ordinal = start_ordinal
    for section_path, region_start, region_end in regions:
        spans = _paragraph_spans(text, region_start, region_end)
        for s, e in _pack(text, spans, max_chars=max_chars, min_chars=min_chars):
            if e <= s:
                continue
            body = text[s:e]
            if not body.strip():
                continue
            chunks.append(
                Chunk(
                    chunk_id=_chunk_id(doc_id, unit.locator, section_path, ordinal, body),
                    doc_id=doc_id,
                    ordinal=ordinal,
                    text=body,
                    section_path=section_path,
                    locator=unit.locator,
                    char_start=s,
                    char_end=e,
                )
            )
            ordinal += 1
    return chunks


def chunk_document(
    doc: LoadedDoc,
    *,
    max_chars: int = 1000,
    min_chars: int = 200,
) -> list[Chunk]:
    """Chunk every unit of a document, numbering chunks across the whole document."""
    chunks: list[Chunk] = []
    for unit in doc.units:
        chunks.extend(
            _chunk_unit(
                unit,
                doc.doc_id,
                start_ordinal=len(chunks),
                max_chars=max_chars,
                min_chars=min_chars,
            )
        )
    return chunks
