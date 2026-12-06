"""Persistent, versioned recommendation lineage for AINUS."""
from __future__ import annotations
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone

class RecommendationStore:
    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS recommendation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id TEXT NOT NULL,
                entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, domain TEXT NOT NULL,
                observation_id TEXT NOT NULL, engine_version TEXT NOT NULL,
                result_json TEXT NOT NULL, created_at TEXT NOT NULL,
                UNIQUE(organization_id, entity_type, entity_id, domain, observation_id, engine_version)
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_recommendation_runs_entity
                ON recommendation_runs(organization_id, entity_type, entity_id, created_at)""")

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

    def save(self, organization_id: str, entity_type: str, entity_id: str, domain: str,
             observation_id: str, engine_version: str, result: dict) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(result, sort_keys=True, separators=(",", ":"))
        with self._connection() as db:
            cursor = db.execute("""INSERT OR IGNORE INTO recommendation_runs
                (organization_id, entity_type, entity_id, domain, observation_id, engine_version, result_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (organization_id, entity_type, entity_id, domain, observation_id, engine_version, payload, now))
            inserted = cursor.rowcount == 1
            row = db.execute("""SELECT id, result_json, created_at FROM recommendation_runs
                WHERE organization_id=? AND entity_type=? AND entity_id=? AND domain=?
                AND observation_id=? AND engine_version=?""",
                (organization_id, entity_type, entity_id, domain, observation_id, engine_version)).fetchone()
        return {"recommendation_run_id": int(row["id"]), "created_at": row["created_at"],
                "duplicate": not inserted, "result": json.loads(row["result_json"])}

    def list_runs(self, organization_id: str, entity_type: str, entity_id: str, limit: int = 50) -> list[dict]:
        bounded = max(1, min(limit, 200))
        with self._connection() as db:
            rows = db.execute("""SELECT id, domain, observation_id, engine_version, result_json, created_at
                FROM recommendation_runs WHERE organization_id=? AND entity_type=? AND entity_id=?
                ORDER BY id DESC LIMIT ?""", (organization_id, entity_type, entity_id, bounded)).fetchall()
        return [{"recommendation_run_id": int(row["id"]), "domain": row["domain"],
                 "observation_id": row["observation_id"], "engine_version": row["engine_version"],
                 "created_at": row["created_at"], "result": json.loads(row["result_json"])} for row in rows]

    def delete_entity(self, organization_id: str, entity_type: str, entity_id: str) -> int:
        with self._connection() as db:
            cursor = db.execute("""DELETE FROM recommendation_runs
                WHERE organization_id=? AND entity_type=? AND entity_id=?""",
                (organization_id, entity_type, entity_id))
        return max(0, cursor.rowcount)
