"""Append-only security and governance audit records for AINUS."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


class AuditStore:
    """Stores metadata-only audit events; never persist bearer tokens or request bodies."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS audit_events (
                event_id TEXT PRIMARY KEY,
                occurred_at TEXT NOT NULL,
                organization_id TEXT,
                actor_subject TEXT,
                actor_roles_json TEXT NOT NULL,
                action TEXT NOT NULL,
                resource TEXT NOT NULL,
                outcome TEXT NOT NULL,
                status_code INTEGER NOT NULL,
                request_id TEXT
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_audit_tenant_time
                ON audit_events(organization_id, occurred_at DESC)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS audit_events_no_update
                BEFORE UPDATE ON audit_events BEGIN
                    SELECT RAISE(ABORT, 'audit events are append-only');
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
                BEFORE DELETE ON audit_events BEGIN
                    SELECT RAISE(ABORT, 'audit events are append-only');
                END""")

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def record(
        self, *, action: str, resource: str, outcome: str, status_code: int,
        organization_id: str | None = None, actor_subject: str | None = None,
        actor_roles: tuple[str, ...] = (), request_id: str | None = None,
    ) -> str:
        event_id = str(uuid4())
        with self._connection() as db:
            db.execute(
                """INSERT INTO audit_events
                (event_id, occurred_at, organization_id, actor_subject,
                 actor_roles_json, action, resource, outcome, status_code, request_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (event_id, datetime.now(timezone.utc).isoformat(), organization_id,
                 actor_subject, json.dumps(sorted(actor_roles)), action[:32],
                 resource[:512], outcome[:32], int(status_code), request_id),
            )
        return event_id

    def list_events(self, organization_id: str, limit: int = 100) -> list[dict]:
        bounded = max(1, min(int(limit), 500))
        with self._connection() as db:
            rows = db.execute(
                """SELECT event_id, occurred_at, actor_subject, actor_roles_json,
                   action, resource, outcome, status_code, request_id
                   FROM audit_events WHERE organization_id = ?
                   ORDER BY occurred_at DESC, rowid DESC LIMIT ?""",
                (organization_id, bounded),
            ).fetchall()
        return [{
            "event_id": row["event_id"], "occurred_at": row["occurred_at"],
            "actor_subject": row["actor_subject"],
            "actor_roles": json.loads(row["actor_roles_json"]),
            "action": row["action"], "resource": row["resource"],
            "outcome": row["outcome"], "status_code": row["status_code"],
            "request_id": row["request_id"],
        } for row in rows]
