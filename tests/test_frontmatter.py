from __future__ import annotations

import pytest

from searchme_kb.errors import DocumentError
from searchme_kb.frontmatter import parse_meta, split_frontmatter


def test_split_frontmatter_returns_meta_and_body():
    meta, body = split_frontmatter("---\ndoc_id: a.b\ntitle: T\n---\n\n# Heading\n\ntext\n")
    assert meta["doc_id"] == "a.b"
    assert body.strip().startswith("# Heading")


def test_split_frontmatter_requires_block():
    with pytest.raises(DocumentError, match="missing YAML frontmatter"):
        split_frontmatter("# no frontmatter\n")


def test_split_frontmatter_rejects_unterminated():
    with pytest.raises(DocumentError, match="unterminated"):
        split_frontmatter("---\ndoc_id: a\n")


def test_parse_meta_applies_defaults_and_sidecar_title():
    meta = parse_meta(
        {"title": "Sidecar Title", "updated_at": "2026-05-05"},
        source_path="sources/file.txt",
        default_doc_id="sources-file",
    )
    assert meta.doc_id == "sources-file"
    assert meta.doc_type == "reference"
    assert meta.evidence_grade == "reference"
    assert meta.claim_status == "needs_evidence"
    assert meta.visibility == "private"
    assert meta.updated_at == "2026-05-05"


def test_parse_meta_rejects_bad_doc_id():
    with pytest.raises(DocumentError, match="invalid doc_id"):
        parse_meta(
            {
                "doc_id": "Bad ID",
                "title": "T",
                "doc_type": "project",
                "evidence_grade": "prototype",
                "claim_status": "verified",
                "visibility": "public",
                "version": "1",
                "updated_at": "2026-01-01",
            },
            source_path="x.md",
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("doc_type", "blogpost"),
        ("evidence_grade", "shipped"),
        ("claim_status", "probably"),
        ("visibility", "internal"),
    ],
)
def test_parse_meta_rejects_unknown_enum(field, value):
    raw = {
        "doc_id": "doc.one",
        "title": "T",
        "doc_type": "project",
        "evidence_grade": "prototype",
        "claim_status": "verified",
        "visibility": "public",
        "version": "1",
        "updated_at": "2026-01-01",
    }
    raw[field] = value
    with pytest.raises(DocumentError, match=f"invalid {field}"):
        parse_meta(raw, source_path="x.md")


def test_parse_meta_rejects_bad_date():
    with pytest.raises(DocumentError, match="updated_at"):
        parse_meta(
            {
                "doc_id": "doc.one",
                "title": "T",
                "doc_type": "project",
                "evidence_grade": "prototype",
                "claim_status": "verified",
                "visibility": "public",
                "version": "1",
                "updated_at": "January 2026",
            },
            source_path="x.md",
        )


def test_parse_meta_flattens_attribution_and_extra_fields():
    meta = parse_meta(
        {
            "doc_id": "doc.one",
            "title": "T",
            "doc_type": "project",
            "evidence_grade": "prototype",
            "claim_status": "verified",
            "visibility": "public",
            "version": "1",
            "updated_at": "2026-01-01",
            "attribution": {"origin": "user reflection", "derived_from": ["src.a"], "urls": "https://example.com"},
            "technologies": "Python",
            "custom": "kept",
        },
        source_path="x.md",
    )
    assert meta.origin == "user reflection"
    assert meta.derived_from == ["src.a"]
    assert meta.urls == ["https://example.com"]
    assert meta.technologies == ["Python"]
    assert meta.extra == {"custom": "kept"}
