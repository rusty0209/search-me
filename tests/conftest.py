"""Shared fixtures and helpers."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from searchme_kb.config import Settings  # noqa: E402
from searchme_kb.ledger import Ledger  # noqa: E402
from searchme_kb.store import InMemoryVectorStore  # noqa: E402

FRONTMATTER = """---
doc_id: {doc_id}
title: {title}
doc_type: {doc_type}
evidence_grade: {evidence_grade}
claim_status: {claim_status}
visibility: public
version: "1.0.0"
updated_at: "2026-01-02"
attribution:
  origin: "test fixture"
---

"""


def write_doc(
    root: Path,
    name: str,
    body: str,
    *,
    doc_id: str = "doc.one",
    title: str = "Test Document",
    doc_type: str = "project",
    evidence_grade: str = "prototype",
    claim_status: str = "user_provided",
) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    header = FRONTMATTER.format(
        doc_id=doc_id,
        title=title,
        doc_type=doc_type,
        evidence_grade=evidence_grade,
        claim_status=claim_status,
    )
    path.write_text(header + body, encoding="utf-8")
    return path


def build_pdf(path: Path, pages: list[str]) -> Path:
    """Write a tiny valid PDF with extractable text, to exercise the PDF loader."""
    objects: list[bytes] = []

    def add(payload: bytes) -> int:
        objects.append(payload)
        return len(objects)

    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []
    for text in pages:
        escaped = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
        content_id = add(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        page_ids.append(
            add(
                b"<< /Type /Page /Parent PAGES_ID 0 R /MediaBox [0 0 612 792] "
                b"/Resources << /Font << /F1 " + str(font_id).encode() + b" 0 R >> >> "
                b"/Contents " + str(content_id).encode() + b" 0 R >>"
            )
        )
    pages_id = add(
        b"<< /Type /Pages /Kids ["
        + b" ".join(str(pid).encode() + b" 0 R" for pid in page_ids)
        + b"] /Count "
        + str(len(page_ids)).encode()
        + b" >>"
    )
    for pid in page_ids:
        index = pid - 1
        objects[index] = objects[index].replace(b"PAGES_ID", str(pages_id).encode())
    catalog_id = add(b"<< /Type /Catalog /Pages " + str(pages_id).encode() + b" 0 R >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, payload in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + payload + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        b"trailer\n<< /Size "
        + str(len(objects) + 1).encode()
        + b" /Root "
        + str(catalog_id).encode()
        + b" 0 R >>\nstartxref\n"
        + str(xref_at).encode()
        + b"\n%%EOF\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return path


@pytest.fixture
def knowledge_dir(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"
    root.mkdir()
    return root


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        collection="test_chunks",
        embedding_provider="hashing",
        embedding_model="hashing-64",
        embedding_dim=64,
        ledger_path=tmp_path / "state.sqlite3",
        batch_size=4,
        chunk_max_chars=240,
        chunk_min_chars=60,
    )


@pytest.fixture
def store() -> InMemoryVectorStore:
    return InMemoryVectorStore()


@pytest.fixture
def ledger(settings: Settings) -> Ledger:
    with Ledger(settings.ledger_path) as instance:
        yield instance


@pytest.fixture(autouse=True)
def _offline_test_embeddings(monkeypatch, tmp_path):
    """Tests use the offline hashing embedder and a temporary index, never the real model."""
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hashing")
    monkeypatch.setenv("EMBEDDING_MODEL", "hashing-256")
    monkeypatch.setenv("INDEX_DIR", str(tmp_path / "index"))
