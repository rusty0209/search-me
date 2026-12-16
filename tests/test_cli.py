from __future__ import annotations

import json

from conftest import write_doc
from searchme_kb.cli import main

BODY = "# Section\n\nSome content that is long enough to become a chunk of text.\n"


def test_validate_cli_success_and_json(knowledge_dir, tmp_path, capsys):
    write_doc(knowledge_dir, "a.md", BODY, doc_id="doc.a")
    code = main(
        ["--knowledge", str(knowledge_dir), "--ledger", str(tmp_path / "l.sqlite3"), "--json", "validate"]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["documents"] == 1
    assert payload["errors"] == []


def test_validate_cli_fails_on_load_error(knowledge_dir, tmp_path, capsys):
    (knowledge_dir / "bad.md").write_text("no frontmatter\n", encoding="utf-8")
    code = main(["--knowledge", str(knowledge_dir), "validate"])
    assert code == 1
    assert "error bad.md" in capsys.readouterr().out


def test_ingest_and_status_cli_round_trip(knowledge_dir, tmp_path, capsys):
    write_doc(knowledge_dir, "a.md", BODY, doc_id="doc.a")
    ledger_path = str(tmp_path / "l.sqlite3")
    assert main(["--knowledge", str(knowledge_dir), "--ledger", ledger_path, "ingest", "--store", "memory"]) == 0
    capsys.readouterr()

    code = main(["--ledger", ledger_path, "--json", "status"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["documents"] == 1
    assert payload["statuses"] == {"indexed": 1}


def test_reindex_cli_forces_rebuild(knowledge_dir, tmp_path, capsys):
    write_doc(knowledge_dir, "a.md", BODY, doc_id="doc.a")
    ledger_path = str(tmp_path / "l.sqlite3")
    main(["--knowledge", str(knowledge_dir), "--ledger", ledger_path, "ingest", "--store", "memory"])
    capsys.readouterr()

    code = main(
        ["--knowledge", str(knowledge_dir), "--ledger", ledger_path, "--json", "reindex", "--store", "memory"]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["stats"]["unchanged"] == 0
    assert payload["stats"]["updated"] == 1


def test_dry_run_cli_reports_without_store(knowledge_dir, tmp_path, capsys):
    write_doc(knowledge_dir, "a.md", BODY, doc_id="doc.a")
    code = main(
        ["--knowledge", str(knowledge_dir), "--ledger", str(tmp_path / "l.sqlite3"), "ingest", "--dry-run"]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "dry run" in out


def test_status_cli_without_ledger(tmp_path, capsys):
    code = main(["--ledger", str(tmp_path / "absent.sqlite3"), "status"])
    assert code == 0
    assert "not created yet" in capsys.readouterr().out
