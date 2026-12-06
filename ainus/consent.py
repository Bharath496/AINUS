"""Versioned, purpose-specific consent receipts for demo-mode personal data."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class ConsentStore:
    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS consent_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id TEXT NOT NULL,
                entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, purpose TEXT NOT NULL,
                policy_version TEXT NOT NULL, granted INTEGER NOT NULL,
                recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_consent_current
                ON consent_receipts(organization_id, entity_type, entity_id, purpose, id)""")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        return db

    @contextmanager
    def _connection(self):
        db = self._connect()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def record(self, item: dict) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as db:
            cursor = db.execute("""INSERT INTO consent_receipts
                (organization_id, entity_type, entity_id, purpose, policy_version,
                 granted, recorded_by, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (item["organization_id"], item["entity_type"], item["entity_id"],
                 item["purpose"], item["policy_version"], int(item["granted"]),
                 item["recorded_by"], now))
        return {"consent_id": cursor.lastrowid, "recorded_at": now,
                "granted": item["granted"], "policy_version": item["policy_version"]}

    def is_granted(self, organization_id: str, entity_type: str, entity_id: str, purpose: str) -> bool:
        with self._connection() as db:
            row = db.execute("""SELECT granted FROM consent_receipts
                WHERE organization_id=? AND entity_type=? AND entity_id=? AND purpose=?
                ORDER BY id DESC LIMIT 1""",
                (organization_id, entity_type, entity_id, purpose)).fetchone()
        return bool(row and row["granted"] == 1)

    def delete_entity(self, organization_id: str, entity_type: str, entity_id: str) -> int:
        with self._connection() as db:
            cursor = db.execute("""DELETE FROM consent_receipts
                WHERE organization_id=? AND entity_type=? AND entity_id=?""",
                (organization_id, entity_type, entity_id))
        return max(0, cursor.rowcount)
