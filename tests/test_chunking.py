from __future__ import annotations

from searchme_kb.chunking import chunk_document
from searchme_kb.frontmatter import parse_meta
from searchme_kb.hashing import content_hash, fingerprint
from searchme_kb.models import LoadedDoc, SourceUnit


def make_doc(text: str, *, mode: str = "markdown", locator: str = "body") -> LoadedDoc:
    meta = parse_meta(
        {
            "doc_id": "doc.one",
            "title": "Doc One",
            "doc_type": "project",
            "evidence_grade": "prototype",
            "claim_status": "user_provided",
            "visibility": "public",
            "version": "1",
            "updated_at": "2026-01-01",
        },
        source_path="doc.md",
    )
    units = [SourceUnit(locator=locator, text=text, mode=mode)]
    return LoadedDoc(meta, units, content_hash(units), fingerprint(meta, units))


def test_chunk_text_matches_source_offsets():
    text = "# A\n\nFirst paragraph here.\n\nSecond paragraph follows.\n\n## B\n\nThird one.\n"
    doc = make_doc(text)
    for chunk in chunk_document(doc, max_chars=200, min_chars=10):
        assert chunk.text == doc.units[0].text[chunk.char_start : chunk.char_end]


def test_section_paths_follow_heading_stack():
    text = "# Alpha\n\none\n\n## Beta\n\ntwo\n\n### Gamma\n\nthree\n\n# Delta\n\nfour\n"
    paths = {c.section_path for c in chunk_document(make_doc(text), max_chars=200, min_chars=1)}
    assert paths == {"Alpha", "Alpha > Beta", "Alpha > Beta > Gamma", "Delta"}


def test_headings_inside_fences_are_not_sections():
    text = "# Real\n\n```\n# fake heading\n```\n\nbody text\n"
    chunks = chunk_document(make_doc(text), max_chars=200, min_chars=1)
    assert {c.section_path for c in chunks} == {"Real"}
    assert "# fake heading" in "".join(c.text for c in chunks)


def test_preamble_before_first_heading_is_named():
    text = "Loose intro paragraph.\n\n# Heading\n\nbody\n"
    chunks = chunk_document(make_doc(text), max_chars=200, min_chars=1)
    assert "preamble" in {c.section_path for c in chunks}


def test_chunks_respect_max_chars_and_split_long_paragraphs():
    sentence = "This sentence exists to make the paragraph long enough to require a split. "
    text = "# Long\n\n" + sentence * 12
    chunks = chunk_document(make_doc(text), max_chars=240, min_chars=40)
    assert len(chunks) > 1
    assert all(len(c.text) <= 240 for c in chunks)


def test_short_trailing_chunk_merges_when_it_fits():
    body = "# S\n\n" + ("A" * 150) + "\n\nshort tail\n"
    chunks = chunk_document(make_doc(body), max_chars=400, min_chars=100)
    assert len(chunks) == 1
    assert "short tail" in chunks[0].text


def test_ordinals_are_document_wide_and_unique():
    doc = make_doc("# One\n\nalpha\n\n# Two\n\nbeta\n", mode="plain")
    chunks = chunk_document(doc, max_chars=100, min_chars=1)
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_plain_units_use_locator_as_section_path():
    doc = make_doc("page one text " * 40, mode="plain", locator="page-2")
    chunks = chunk_document(doc, max_chars=120, min_chars=20)
    assert chunks
    assert all(c.locator == "page-2" for c in chunks)
    assert all(c.section_path == "page-2" for c in chunks)


def test_chunk_ids_are_stable_for_same_input():
    doc = make_doc("# A\n\nstable text\n")
    first = [c.chunk_id for c in chunk_document(doc, max_chars=200, min_chars=1)]
    second = [c.chunk_id for c in chunk_document(doc, max_chars=200, min_chars=1)]
    assert first == second
