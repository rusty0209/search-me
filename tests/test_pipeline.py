from __future__ import annotations

from pathlib import Path

from conftest import write_doc
from searchme_kb.ledger import Ledger
from searchme_kb.pipeline import ingest, validate

BODY_A = "# Section A\n\nAlpha content about retrieval.\n\n# Section B\n\nBeta content about ranking.\n"
BODY_B = "# Other\n\nGamma content about evaluation.\n"


def run(root: Path, settings, store, ledger, **kwargs):
    return ingest(
        root,
        settings=settings,
        store=store,
        ledger=ledger,
        **kwargs,
    )


def test_ingest_adds_documents_and_vectors(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    write_doc(knowledge_dir, "b.md", BODY_B, doc_id="doc.b")

    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.added == 2
    assert result.stats.failed == 0
    assert result.stats.chunks_written == store.count() > 0
    assert store.doc_ids() == {"doc.a", "doc.b"}
    record = ledger.get("doc.a")
    assert record is not None and record.status == "indexed"
    assert record.chunk_count > 0


def test_payload_carries_metadata_and_offsets(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a", claim_status="needs_evidence")
    run(knowledge_dir, settings, store, ledger)
    point = next(iter(store.points.values()))
    payload = point.payload
    assert payload["doc_id"] == "doc.a"
    assert payload["claim_status"] == "needs_evidence"
    assert payload["attribution_origin"] == "test fixture"
    assert payload["embedding_model"] == settings.embedding_model
    assert payload["section_path"]
    assert payload["char_end"] > payload["char_start"]


def test_second_run_is_unchanged(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    run(knowledge_dir, settings, store, ledger)
    before = store.count()

    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.unchanged == 1
    assert result.stats.added == 0 and result.stats.updated == 0
    assert result.stats.chunks_written == 0
    assert store.count() == before


def test_text_change_updates_document(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    run(knowledge_dir, settings, store, ledger)
    first_ids = set(store.points)

    write_doc(knowledge_dir, "a.md", BODY_A + "\n# Section C\n\nNew material.\n", doc_id="doc.a")
    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.updated == 1
    assert store.doc_ids() == {"doc.a"}
    assert set(store.points) - first_ids  # new chunks appeared
    assert all(p.payload["doc_id"] == "doc.a" for p in store.points.values())


def test_metadata_only_change_reindexes(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a", title="Old Title")
    run(knowledge_dir, settings, store, ledger)

    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a", title="New Title")
    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.updated == 1
    assert {p.payload["title"] for p in store.points.values()} == {"New Title"}


def test_identical_text_is_indexed_once(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    write_doc(knowledge_dir, "b.md", BODY_A, doc_id="doc.b")

    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.added == 1
    assert result.stats.duplicates == 1
    assert store.doc_ids() == {"doc.a"}
    assert ledger.get("doc.b").status == "duplicate"
    assert ledger.get("doc.b").duplicate_of == "doc.a"


def test_duplicate_doc_id_across_files_is_an_error(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.same")
    write_doc(knowledge_dir, "b.md", BODY_B, doc_id="doc.same")

    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.failed == 1
    assert "duplicate doc_id" in result.stats.errors[0]["error"]
    assert result.stats.added == 1
    assert len(result.documents) == 1


def test_bad_document_does_not_block_others(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "good.md", BODY_A, doc_id="doc.good")
    (knowledge_dir / "bad.md").write_text("# no metadata\n", encoding="utf-8")

    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.failed == 1
    assert result.stats.added == 1
    assert result.stats.errors[0]["path"] == "bad.md"


def test_missing_document_is_marked_without_prune(knowledge_dir, settings, store, ledger):
    path = write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    write_doc(knowledge_dir, "b.md", BODY_B, doc_id="doc.b")
    run(knowledge_dir, settings, store, ledger)
    path.unlink()

    result = run(knowledge_dir, settings, store, ledger)

    assert result.stats.missing_from_source == 1
    assert ledger.get("doc.a").status == "missing_from_source"
    assert "doc.a" in store.doc_ids()


def test_prune_removes_vectors_and_ledger_rows(knowledge_dir, settings, store, ledger):
    path = write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    write_doc(knowledge_dir, "b.md", BODY_B, doc_id="doc.b")
    run(knowledge_dir, settings, store, ledger)
    path.unlink()

    result = run(knowledge_dir, settings, store, ledger, prune=True)

    assert result.stats.deleted == 1
    assert ledger.get("doc.a") is None
    assert store.doc_ids() == {"doc.b"}


def test_dry_run_writes_nothing(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")

    result = ingest(knowledge_dir, settings=settings, store=None, ledger=ledger, dry_run=True)

    assert result.stats.added == 1
    assert result.stats.chunks_written == 0
    assert store.count() == 0
    assert ledger.all() == {}


def test_private_documents_can_be_skipped(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    write_doc(knowledge_dir, "b.md", BODY_B, doc_id="doc.b")
    raw = (knowledge_dir / "b.md").read_text(encoding="utf-8").replace(
        "visibility: public", "visibility: private"
    )
    (knowledge_dir / "b.md").write_text(raw, encoding="utf-8")

    result = run(knowledge_dir, settings, store, ledger, include_private=False)

    assert store.doc_ids() == {"doc.a"}
    assert any(d["status"] == "skipped_private" for d in result.documents)


def test_public_only_prune_does_not_delete_private_documents(
    knowledge_dir, settings, store, ledger
):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a")
    write_doc(knowledge_dir, "b.md", BODY_B, doc_id="doc.b")
    raw = (knowledge_dir / "b.md").read_text(encoding="utf-8").replace(
        "visibility: public", "visibility: private"
    )
    (knowledge_dir / "b.md").write_text(raw, encoding="utf-8")
    run(knowledge_dir, settings, store, ledger)

    result = run(knowledge_dir, settings, store, ledger, include_private=False, prune=True)

    assert store.doc_ids() == {"doc.a", "doc.b"}
    assert ledger.get("doc.b") is not None
    assert ledger.get("doc.b").status == "indexed"
    assert not any(d["status"] == "deleted" for d in result.documents)


def test_validate_reports_structure_without_writing(knowledge_dir, settings, store, ledger):
    write_doc(knowledge_dir, "a.md", BODY_A, doc_id="doc.a", doc_type="project")
    write_doc(knowledge_dir, "b.md", BODY_A, doc_id="doc.b", doc_type="project")
    write_doc(knowledge_dir, "c.md", BODY_B, doc_id="doc.c", doc_type="narrative")

    report = validate(knowledge_dir)

    assert report["documents"] == 3
    assert report["errors"] == []
    assert report["duplicates"] == {"doc.b": "doc.a"}
    assert report["doc_types"] == {"narrative": 1, "project": 2}
    assert all(entry["chunks"] > 0 for entry in report["documents_detail"])
    assert ledger.all() == {}


def test_missing_knowledge_dir_raises(tmp_path, settings, store, ledger):
    import pytest

    from searchme_kb.errors import KnowledgeError

    with pytest.raises(KnowledgeError, match="knowledge directory not found"):
        run(tmp_path / "nope", settings, store, ledger)


def test_authoritative_ingest_replaces_stale_chunks_without_a_ledger(tmp_path, settings, store):
    """A lost ledger must not leave old chunks or removed documents in a persistent store."""
    root = tmp_path / "knowledge"
    root.mkdir()
    write_doc(root, "a.md", "# One\n\nOriginal alpha text about retrieval.\n", doc_id="doc.a")
    write_doc(root, "b.md", "# Two\n\nBeta text that will be removed.\n", doc_id="doc.b")
    private = write_doc(root, "c.md", "# Three\n\nSecret gamma text.\n", doc_id="doc.c")
    private.write_text(private.read_text().replace("visibility: public", "visibility: private"))

    with Ledger(tmp_path / "one.sqlite3") as first:
        ingest(root, settings=settings, store=store, ledger=first, include_private=True)
    assert store.doc_ids() == {"doc.a", "doc.b", "doc.c"}

    (root / "b.md").unlink()
    write_doc(root, "a.md", "# One\n\nRewritten alpha text about ranking.\n", doc_id="doc.a")

    # A fresh ledger models a cold start on an ephemeral disk.
    with Ledger(tmp_path / "two.sqlite3") as second:
        result = ingest(
            root, settings=settings, store=store, ledger=second,
            include_private=False, authoritative=True,
        )

    assert store.doc_ids() == {"doc.a"}
    texts = " ".join(str(p.payload.get("text", "")) for p in store.points.values())
    assert "Rewritten" in texts and "Original" not in texts
    assert {d["doc_id"] for d in result.documents if d["status"] == "deleted_stale"} == {"doc.b", "doc.c"}
