"""Command line interface: validate, ingest, reindex, status."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import Settings
from .errors import KnowledgeError
from .ledger import Ledger
from .pipeline import ingest, validate
from .store import build_store

EXIT_OK = 0
EXIT_DOCUMENT_FAILURE = 1
EXIT_CONFIG_ERROR = 2


def _print(payload: dict, as_json: bool, human: list[str]) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        for line in human:
            print(line)


def _resolve_store(args: argparse.Namespace, settings: Settings):
    name = args.store
    if name == "auto":
        name = "qdrant" if settings.qdrant_url else "memory"
    if name == "memory" and not args.dry_run:
        print("note: using in-memory store, nothing is persisted", file=sys.stderr)
    return build_store(name, settings)


def cmd_validate(args: argparse.Namespace) -> int:
    report = validate(args.knowledge)
    human = [
        f"documents: {report['documents']}",
        f"errors: {len(report['errors'])}",
        f"duplicates: {len(report['duplicates'])}",
        "claim status: "
        + ", ".join(f"{k}={v}" for k, v in report["claim_statuses"].items()),
        "evidence grade: "
        + ", ".join(f"{k}={v}" for k, v in report["evidence_grades"].items()),
    ]
    for error in report["errors"]:
        human.append(f"  error {error['path']}: {error['error']}")
    for doc_id, canonical in report["duplicates"].items():
        human.append(f"  duplicate {doc_id} -> {canonical}")
    _print(report, args.json, human)
    if report["errors"]:
        return EXIT_DOCUMENT_FAILURE
    if args.strict and report["duplicates"]:
        return EXIT_DOCUMENT_FAILURE
    return EXIT_OK


def _run_ingest(args: argparse.Namespace, *, mode: str, force: bool) -> int:
    settings = Settings.from_env()
    if args.collection:
        settings.collection = args.collection
    ledger_path = Path(args.ledger) if args.ledger else settings.ledger_path
    ledger = Ledger(ledger_path)
    store = None
    try:
        if not args.dry_run:
            store = _resolve_store(args, settings)
        result = ingest(
            args.knowledge,
            store=store,
            ledger=ledger,
            settings=settings,
            prune=args.prune or mode == "reindex",
            dry_run=args.dry_run,
            force=force,
            include_private=not args.public_only,
            reset=bool(getattr(args, "reset", False)),
        )
        run_id = None if args.dry_run else ledger.start_run(mode)
        if run_id is not None:
            ledger.finish_run(run_id, result.stats.as_dict())
    finally:
        ledger.close()

    stats = result.stats.as_dict()
    human = [
        f"mode: {mode}{' (dry run)' if args.dry_run else ''}",
        f"documents: {len(result.documents)}",
        f"chunks: {result.chunks_total}",
        "added={added} updated={updated} unchanged={unchanged} duplicates={duplicates} "
        "deleted={deleted} failed={failed} missing={missing_from_source} "
        "chunks_written={chunks_written}".format(**stats),
    ]
    for error in stats["errors"]:
        human.append(f"  error {error['path']}: {error['error']}")
    _print({**result.as_dict(), "mode": mode, "dry_run": args.dry_run}, args.json, human)
    if stats["failed"]:
        return EXIT_DOCUMENT_FAILURE
    return EXIT_OK


def cmd_ingest(args: argparse.Namespace) -> int:
    return _run_ingest(args, mode="ingest", force=False)


def cmd_reindex(args: argparse.Namespace) -> int:
    return _run_ingest(args, mode="reindex", force=True)


def cmd_status(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    ledger_path = Path(args.ledger) if args.ledger else settings.ledger_path
    if not ledger_path.exists():
        _print(
            {"ledger": str(ledger_path), "documents": 0, "runs": 0},
            args.json,
            [f"ledger: {ledger_path} (not created yet)", "documents: 0"],
        )
        return EXIT_OK
    with Ledger(ledger_path) as ledger:
        records = ledger.all()
        statuses: dict[str, int] = {}
        chunks = 0
        for record in records.values():
            statuses[record.status] = statuses.get(record.status, 0) + 1
            chunks += record.chunk_count
    payload = {
        "ledger": str(ledger_path),
        "documents": len(records),
        "chunks": chunks,
        "statuses": dict(sorted(statuses.items())),
    }
    human = [
        f"ledger: {ledger_path}",
        f"documents: {len(records)}",
        f"chunks: {chunks}",
        "statuses: " + ", ".join(f"{k}={v}" for k, v in payload["statuses"].items()),
    ]
    _print(payload, args.json, human)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="searchme-kb", description="Search Me knowledge base ingestion"
    )
    parser.add_argument("--knowledge", default="knowledge", help="knowledge directory")
    parser.add_argument("--ledger", default=None, help="SQLite ledger path")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    validate_parser = sub.add_parser("validate", help="check metadata and chunking offline")
    validate_parser.add_argument(
        "--strict", action="store_true", help="fail when duplicate documents exist"
    )
    validate_parser.set_defaults(func=cmd_validate)

    for name, func, help_text in (
        ("ingest", cmd_ingest, "index new and changed documents"),
        ("reindex", cmd_reindex, "rebuild every current document and prune removed ones"),
    ):
        sub_parser = sub.add_parser(name, help=help_text)
        sub_parser.add_argument("--dry-run", action="store_true", help="no store or ledger writes")
        sub_parser.add_argument("--prune", action="store_true", help="delete documents that vanished")
        sub_parser.add_argument("--public-only", action="store_true", help="skip private documents")
        sub_parser.add_argument("--collection", default=None, help="override Qdrant collection")
        sub_parser.add_argument(
            "--store", choices=["auto", "memory", "qdrant"], default="auto", help="vector store"
        )
        sub_parser.add_argument(
            "--reset",
            action="store_true",
            help="drop and rebuild the collection first (required after changing the embedding model)",
        )
        sub_parser.set_defaults(func=func)

    status_parser = sub.add_parser("status", help="show ledger state")
    status_parser.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (KnowledgeError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG_ERROR
