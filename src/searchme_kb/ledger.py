"""SQLite ledger tracking indexed documents and ingest runs."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    doc_version TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    chunk_count INTEGER NOT NULL,
    status TEXT NOT NULL,
    duplicate_of TEXT,
    visibility TEXT NOT NULL,
    meta_json TEXT NOT NULL,
    indexed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    mode TEXT NOT NULL,
    added INTEGER NOT NULL DEFAULT 0,
    updated INTEGER NOT NULL DEFAULT 0,
    unchanged INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    chunks_written INTEGER NOT NULL DEFAULT 0
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class LedgerRecord:
    doc_id: str
    path: str
    content_hash: str
    fingerprint: str
    doc_version: str
    updated_at: str
    chunk_count: int
    status: str
    duplicate_of: str | None
    visibility: str
    meta: dict[str, Any]
    indexed_at: str


class Ledger:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Ledger":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def get(self, doc_id: str) -> LedgerRecord | None:
        row = self._conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        if row is None:
            return None
        return LedgerRecord(
            doc_id=row["doc_id"],
            path=row["path"],
            content_hash=row["content_hash"],
            fingerprint=row["fingerprint"],
            doc_version=row["doc_version"],
            updated_at=row["updated_at"],
            chunk_count=row["chunk_count"],
            status=row["status"],
            duplicate_of=row["duplicate_of"],
            visibility=row["visibility"],
            meta=json.loads(row["meta_json"]),
            indexed_at=row["indexed_at"],
        )

    def all(self) -> dict[str, LedgerRecord]:
        rows = self._conn.execute("SELECT * FROM documents ORDER BY doc_id").fetchall()
        return {
            row["doc_id"]: LedgerRecord(
                doc_id=row["doc_id"],
                path=row["path"],
                content_hash=row["content_hash"],
                fingerprint=row["fingerprint"],
                doc_version=row["doc_version"],
                updated_at=row["updated_at"],
                chunk_count=row["chunk_count"],
                status=row["status"],
                duplicate_of=row["duplicate_of"],
                visibility=row["visibility"],
                meta=json.loads(row["meta_json"]),
                indexed_at=row["indexed_at"],
            )
            for row in rows
        }

    def upsert(
        self,
        *,
        doc_id: str,
        path: str,
        content_hash: str,
        fingerprint: str,
        doc_version: str,
        updated_at: str,
        chunk_count: int,
        status: str,
        duplicate_of: str | None,
        visibility: str,
        meta: dict[str, Any],
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO documents (doc_id, path, content_hash, fingerprint, doc_version,
                updated_at, chunk_count, status, duplicate_of, visibility, meta_json, indexed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(doc_id) DO UPDATE SET
                path=excluded.path,
                content_hash=excluded.content_hash,
                fingerprint=excluded.fingerprint,
                doc_version=excluded.doc_version,
                updated_at=excluded.updated_at,
                chunk_count=excluded.chunk_count,
                status=excluded.status,
                duplicate_of=excluded.duplicate_of,
                visibility=excluded.visibility,
                meta_json=excluded.meta_json,
                indexed_at=excluded.indexed_at
            """,
            (
                doc_id,
                path,
                content_hash,
                fingerprint,
                doc_version,
                updated_at,
                chunk_count,
                status,
                duplicate_of,
                visibility,
                json.dumps(meta, sort_keys=True, default=str),
                _now(),
            ),
        )
        self._conn.commit()

    def delete(self, doc_id: str) -> bool:
        cursor = self._conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
        self._conn.commit()
        return cursor.rowcount > 0

    def mark_missing(self, doc_ids: list[str]) -> int:
        changed = 0
        for doc_id in doc_ids:
            cursor = self._conn.execute(
                "UPDATE documents SET status = 'missing_from_source' WHERE doc_id = ?",
                (doc_id,),
            )
            changed += cursor.rowcount
        self._conn.commit()
        return changed

    def start_run(self, mode: str) -> int:
        cursor = self._conn.execute(
            "INSERT INTO runs (started_at, mode) VALUES (?, ?)", (_now(), mode)
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def finish_run(self, run_id: int, stats: dict[str, int]) -> None:
        self._conn.execute(
            """
            UPDATE runs SET finished_at = ?, added = ?, updated = ?, unchanged = ?,
                duplicates = ?, deleted = ?, failed = ?, chunks_written = ?
            WHERE id = ?
            """,
            (
                _now(),
                stats.get("added", 0),
                stats.get("updated", 0),
                stats.get("unchanged", 0),
                stats.get("duplicates", 0),
                stats.get("deleted", 0),
                stats.get("failed", 0),
                stats.get("chunks_written", 0),
                run_id,
            ),
        )
        self._conn.commit()

    def counts(self) -> dict[str, int]:
        total = self._conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"]
        return {"documents": int(total)}
