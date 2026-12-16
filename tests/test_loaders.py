from __future__ import annotations

import json

import pytest

from searchme_kb.errors import DocumentError
from searchme_kb.loaders import load_path
from searchme_kb.loaders.markdown_loader import load as load_markdown
from searchme_kb.loaders.pdf_loader import load as load_pdf
from conftest import build_pdf, write_doc


def test_markdown_loader_strips_frontmatter(knowledge_dir):
    path = write_doc(knowledge_dir, "projects/one.md", "# Heading\n\nBody text.\n", doc_id="project.one")
    doc = load_markdown(path, "projects/one.md")
    assert doc.doc_id == "project.one"
    assert "---" not in doc.units[0].text
    assert doc.units[0].mode == "markdown"
    assert doc.meta.origin == "test fixture"


def test_markdown_loader_rejects_missing_frontmatter(knowledge_dir):
    path = knowledge_dir / "plain.md"
    path.write_text("# no metadata\n", encoding="utf-8")
    with pytest.raises(DocumentError, match="missing YAML frontmatter"):
        load_markdown(path, "plain.md")


def test_markdown_loader_rejects_empty_body(knowledge_dir):
    path = write_doc(knowledge_dir, "empty.md", "   \n\n")
    with pytest.raises(DocumentError, match="body is empty"):
        load_markdown(path, "empty.md")


def test_text_loader_uses_sidecar_defaults(knowledge_dir):
    path = knowledge_dir / "notes.txt"
    path.write_text("Some plain notes.\n", encoding="utf-8")
    (knowledge_dir / "notes.txt.meta.json").write_text(
        json.dumps({"title": "Notes", "updated_at": "2026-02-03", "claim_status": "user_provided"}),
        encoding="utf-8",
    )
    doc = load_path(path, knowledge_dir)[0]
    assert doc.doc_id == "notes"
    assert doc.meta.title == "Notes"
    assert doc.meta.doc_type == "reference"
    assert doc.meta.claim_status == "user_provided"


def test_sidecar_files_are_not_loaded_as_documents(knowledge_dir):
    path = knowledge_dir / "notes.txt"
    path.write_text("text\n", encoding="utf-8")
    (knowledge_dir / "notes.txt.meta.json").write_text("{}", encoding="utf-8")
    from searchme_kb.pipeline import discover

    assert [p.name for p in discover(knowledge_dir)] == ["notes.txt"]


def test_json_loader_reads_single_object_sections(knowledge_dir):
    path = knowledge_dir / "one.json"
    path.write_text(
        json.dumps(
            {
                "doc_id": "json.one",
                "title": "JSON Doc",
                "doc_type": "evaluation",
                "evidence_grade": "experiment",
                "claim_status": "needs_evidence",
                "visibility": "public",
                "version": "1.0.0",
                "updated_at": "2026-03-04",
                "sections": [{"heading": "Method", "text": "rank fusion"}, {"heading": "", "text": "note"}],
            }
        ),
        encoding="utf-8",
    )
    docs = load_path(path, knowledge_dir)
    assert len(docs) == 1
    assert "## Method" in docs[0].units[0].text
    assert docs[0].meta.doc_id == "json.one"


def test_json_loader_reads_document_list_with_generated_ids(knowledge_dir):
    path = knowledge_dir / "many.json"
    path.write_text(
        json.dumps({"documents": [{"text": "first"}, {"text": "second"}]}), encoding="utf-8"
    )
    (knowledge_dir / "many.json.meta.json").write_text(
        json.dumps(
            {
                "title": "Many",
                "doc_type": "reference",
                "evidence_grade": "reference",
                "claim_status": "needs_evidence",
                "visibility": "private",
                "version": "1.0.0",
                "updated_at": "2026-01-01",
            }
        ),
        encoding="utf-8",
    )
    docs = load_path(path, knowledge_dir)
    assert [doc.meta.doc_id for doc in docs] == ["many", "many-2"]


def test_json_loader_requires_text(knowledge_dir):
    path = knowledge_dir / "bad.json"
    path.write_text(json.dumps([{"doc_id": "x"}]), encoding="utf-8")
    with pytest.raises(DocumentError, match="needs 'text' or 'sections'"):
        load_path(path, knowledge_dir)


def test_pdf_loader_creates_one_unit_per_page(knowledge_dir):
    path = build_pdf(knowledge_dir / "paper.pdf", ["Page one content", "Page two content"])
    (knowledge_dir / "paper.pdf.meta.json").write_text(
        json.dumps(
            {
                "doc_id": "source.paper",
                "title": "Paper",
                "doc_type": "source_document",
                "evidence_grade": "reference",
                "claim_status": "verified",
                "visibility": "public",
                "version": "1.0.0",
                "updated_at": "2026-01-01",
            }
        ),
        encoding="utf-8",
    )
    doc = load_pdf(path, "paper.pdf")
    assert doc.meta.doc_id == "source.paper"
    assert [unit.locator for unit in doc.units] == ["page-1", "page-2"]
    assert "Page one content" in doc.units[0].text


def test_pdf_loader_without_sidecar_falls_back_to_path(knowledge_dir):
    path = build_pdf(knowledge_dir / "sources/papers/some-paper.pdf", ["Body"])
    with pytest.raises(DocumentError, match="missing required metadata"):
        load_pdf(path, "sources/papers/some-paper.pdf")


def test_unsupported_suffix_is_rejected(knowledge_dir):
    path = knowledge_dir / "file.csv"
    path.write_text("a,b\n", encoding="utf-8")
    with pytest.raises(DocumentError, match="unsupported file type"):
        load_path(path, knowledge_dir)
