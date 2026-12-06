"""Persistent human feedback; feedback is never silently converted into labels."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class FeedbackStore:
    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS recommendation_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id TEXT NOT NULL,
                entity_type TEXT NOT NULL, entity_id TEXT NOT NULL,
                recommendation_code TEXT NOT NULL, outcome TEXT NOT NULL,
                reviewer_id TEXT NOT NULL, notes TEXT NOT NULL, created_at TEXT NOT NULL
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_recommendation_feedback_entity
                ON recommendation_feedback(organization_id, entity_type, entity_id, created_at)""")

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
            cursor = db.execute("""INSERT INTO recommendation_feedback
                (organization_id, entity_type, entity_id, recommendation_code, outcome, reviewer_id, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (item["organization_id"], item["entity_type"], item["entity_id"],
                 item["recommendation_code"], item["outcome"], item["reviewer_id"],
                 item.get("notes", ""), now))
            return {"feedback_id": cursor.lastrowid, "created_at": now, "used_as_training_label": False}

    def summary(self, organization_id: str, entity_type: str, entity_id: str) -> dict:
        with self._connection() as db:
            rows = db.execute("""SELECT outcome, COUNT(*) AS total FROM recommendation_feedback
                WHERE organization_id=? AND entity_type=? AND entity_id=? GROUP BY outcome""",
                (organization_id, entity_type, entity_id)).fetchall()
        counts = {row["outcome"]: int(row["total"]) for row in rows}
        return {"helpful": counts.get("helpful", 0), "not_helpful": counts.get("not_helpful", 0),
                "not_applicable": counts.get("not_applicable", 0), "feedback_is_not_ground_truth": True}

    def export_entity(self, organization_id: str, entity_type: str, entity_id: str) -> list[dict]:
        with self._connection() as db:
            rows = db.execute("""SELECT recommendation_code, outcome, reviewer_id, notes, created_at
                FROM recommendation_feedback WHERE organization_id=? AND entity_type=? AND entity_id=?
                ORDER BY created_at""", (organization_id, entity_type, entity_id)).fetchall()
        return [dict(row) for row in rows]

    def delete_entity(self, organization_id: str, entity_type: str, entity_id: str) -> int:
        with self._connection() as db:
            cursor = db.execute("""DELETE FROM recommendation_feedback
                WHERE organization_id=? AND entity_type=? AND entity_id=?""",
                (organization_id, entity_type, entity_id))
            return max(0, cursor.rowcount)
