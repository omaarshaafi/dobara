"""Cases live in SQLite under an unguessable id and are deleted after a day."""

from __future__ import annotations

import secrets
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import settings
from app.schemas import Case


class Store:
    def __init__(self, path: Path) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA secure_delete=ON")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, body TEXT NOT NULL, "
                "vectors BLOB, expires REAL NOT NULL)")

    def new_case(self, **fields) -> Case:
        now = datetime.now(UTC)
        case = Case(
            id=secrets.token_urlsafe(18), status="processing", created_at=now.isoformat(),
            expires_at=(now + timedelta(hours=settings.case_ttl_hours)).isoformat(), **fields)
        self.save(case)
        return case

    def save(self, case: Case, vectors: bytes | None = None) -> None:
        expires = datetime.fromisoformat(case.expires_at).timestamp()
        with self._lock:
            self._db.execute(
                "INSERT INTO cases (id, body, vectors, expires) VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                "body = excluded.body, vectors = COALESCE(excluded.vectors, cases.vectors)",
                (case.id, case.model_dump_json(), vectors, expires))

    def get(self, case_id: str) -> tuple[Case, bytes | None] | None:
        now = datetime.now(UTC).timestamp()
        with self._lock:
            row = self._db.execute(
                "SELECT body, vectors FROM cases WHERE id = ? AND expires > ?", (case_id, now)).fetchone()
        return (Case.model_validate_json(row[0]), row[1]) if row else None

    def exists(self, case_id: str) -> bool:
        return self.get(case_id) is not None

    def delete(self, case_id: str) -> bool:
        with self._lock:
            return self._db.execute("DELETE FROM cases WHERE id = ?", (case_id,)).rowcount > 0

    def purge(self) -> int:
        with self._lock:
            return self._db.execute(
                "DELETE FROM cases WHERE expires <= ?", (datetime.now(UTC).timestamp(),)).rowcount

    def close(self) -> None:
        self._db.close()
