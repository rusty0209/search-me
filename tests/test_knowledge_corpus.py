"""Guardrails for the checked-in knowledge corpus."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from searchme_kb.chunking import chunk_document
from searchme_kb.loaders import load_path
from searchme_kb.pipeline import discover, load_knowledge, validate

KNOWLEDGE = Path(__file__).resolve().parents[1] / "knowledge"

FORBIDDEN = [
    re.compile(r"\bdart\b", re.IGNORECASE),
    re.compile(r"nowsupport", re.IGNORECASE),
    re.compile(r"@servicenow\.com", re.IGNORECASE),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    re.compile(r"\b\d{3}[-.]\d{3}[-.]\d{4}\b"),
]

REQUIRED_DOC_TYPES = {
    "professional_experience",
    "project",
    "architecture",
    "technology",
    "evaluation",
    "education",
    "repository",
    "narrative",
    "source_document",
}


@pytest.fixture(scope="module")
def corpus():
    docs, errors = load_knowledge(KNOWLEDGE)
    assert errors == [], f"corpus failed to load: {errors}"
    return docs


def test_corpus_has_no_load_errors_or_duplicates():
    report = validate(KNOWLEDGE)
    assert report["errors"] == []
    assert report["duplicates"] == {}


def test_corpus_covers_every_document_type(corpus):
    assert {doc.meta.doc_type for doc in corpus} >= REQUIRED_DOC_TYPES


def test_every_document_has_attribution_and_version(corpus):
    for doc in corpus:
        assert doc.meta.origin, doc.doc_id
        assert doc.meta.version, doc.doc_id
        assert re.match(r"^\d{4}-\d{2}-\d{2}$", doc.meta.updated_at), doc.doc_id


def test_claim_status_mix_includes_unverified_material(corpus):
    statuses = {doc.meta.claim_status for doc in corpus}
    assert "needs_evidence" in statuses
    assert "verified" in statuses


def test_no_sensitive_tokens_or_contact_details():
    for path in discover(KNOWLEDGE):
        if path.suffix.lower() == ".pdf":
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in FORBIDDEN:
            assert not pattern.search(text), f"{path.name} matches {pattern.pattern}"


def test_no_excluded_source_documents_are_indexed():
    names = {path.name for path in discover(KNOWLEDGE)}
    assert "Interview-Prep.md" not in names
    assert "Variational-Quantum-Computing.pdf" not in names
    assert "Rusty_Parker_Resume_Full_Page_Nov_2026.pdf" not in names
    assert "Master-Project-Timeline-2023-2026.pdf" not in names


def test_chunks_preserve_offsets_and_size_limits(corpus):
    for doc in corpus:
        chunks = chunk_document(doc, max_chars=1000, min_chars=200)
        assert chunks, doc.doc_id
        units = {unit.locator: unit.text for unit in doc.units}
        for chunk in chunks:
            assert len(chunk.text) <= 1000, doc.doc_id
            assert chunk.text == units[chunk.locator][chunk.char_start : chunk.char_end]


def test_every_document_is_retrievable_with_section_metadata(corpus):
    for doc in corpus:
        chunks = chunk_document(doc, max_chars=1000, min_chars=200)
        assert any(chunk.section_path for chunk in chunks), doc.doc_id


def test_pdf_source_document_is_present_and_described():
    pdf = KNOWLEDGE / "sources/papers/Popularity-Aware-Reciprocal-Rank-Fusion.pdf"
    sidecar = pdf.with_name(pdf.name + ".meta.json")
    assert pdf.exists() and pdf.stat().st_size > 0
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    assert meta["doc_id"] == "source.popularity-rrf-paper"
    assert meta["claim_status"] == "verified"

    docs = load_path(pdf, KNOWLEDGE)
    assert docs[0].meta.doc_id == "source.popularity-rrf-paper"
    assert len(docs[0].units) >= 2


def test_known_gaps_document_is_retrievable(corpus):
    gaps = [doc for doc in corpus if doc.doc_id == "narrative.known-gaps"]
    assert len(gaps) == 1
    assert gaps[0].meta.claim_status == "needs_evidence"


def test_evidence_grades_separate_production_from_experiment_and_coursework(corpus):
    by_id = {doc.doc_id: doc for doc in corpus}
    assert by_id["experience.service-now-ml-engineer"].meta.evidence_grade == "production"
    assert by_id["project.sliding-window-reranker"].meta.evidence_grade == "experiment"
    assert by_id["project.llm-model-serving"].meta.evidence_grade == "prototype"
    assert by_id["education.cornell-university"].meta.evidence_grade == "coursework"


def test_every_project_has_unique_id_period_and_technologies(corpus):
    projects = [doc for doc in corpus if doc.meta.doc_type == "project"]
    assert projects
    ids = [doc.doc_id for doc in projects]
    assert len(ids) == len(set(ids))
    for doc in projects:
        assert doc.meta.period, doc.doc_id
        assert doc.meta.technologies, doc.doc_id


def test_background_sourced_documents_cite_the_background_label(corpus):
    required = {
        "experience.service-now-ml-engineer",
        "evaluation.rewrite-evaluation",
        "project.query-rewrite",
        "project.popularity-reranking",
        "project.now-assist-search",
    }
    by_id = {doc.doc_id: doc for doc in corpus}
    for doc_id in required:
        assert "background.2026-12-16" in by_id[doc_id].meta.derived_from, doc_id
