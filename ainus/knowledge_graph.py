"""Tenant-scoped typed relationships across AINUS intelligence domains."""
from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

EntityType = Literal["individual", "learner", "asset", "organization"]
RelationType = Literal["owns", "operates", "maintains", "studies", "depends_on", "observed_on", "mitigates", "belongs_to", "guardian_of"]

class GraphEdgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: str = Field(min_length=1, max_length=100)
    source_type: EntityType
    source_id: str = Field(min_length=1, max_length=128)
    relation: RelationType
    target_type: EntityType
    target_id: str = Field(min_length=1, max_length=128)
    provenance: str = Field(default="", max_length=500)

class KnowledgeGraphStore:
    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS intelligence_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id TEXT NOT NULL,
                source_type TEXT NOT NULL, source_id TEXT NOT NULL, relation TEXT NOT NULL,
                target_type TEXT NOT NULL, target_id TEXT NOT NULL, provenance TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(organization_id, source_type, source_id, relation, target_type, target_id)
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_intelligence_edges_source
                ON intelligence_edges(organization_id, source_type, source_id)""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_intelligence_edges_target
                ON intelligence_edges(organization_id, target_type, target_id)""")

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

    def add_edge(self, item: GraphEdgeInput) -> dict:
        if item.source_type == item.target_type and item.source_id == item.target_id:
            raise ValueError("Self-referential edges are not allowed.")
        with self._connection() as db:
            cursor = db.execute("""INSERT OR IGNORE INTO intelligence_edges
                (organization_id, source_type, source_id, relation, target_type, target_id, provenance)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (item.organization_id, item.source_type, item.source_id, item.relation,
                 item.target_type, item.target_id, item.provenance))
        return {"created": cursor.rowcount == 1, "duplicate": cursor.rowcount == 0}

    def neighborhood(self, organization_id: str, entity_type: str, entity_id: str, limit: int = 100) -> list[dict]:
        bounded = max(1, min(limit, 300))
        with self._connection() as db:
            rows = db.execute("""SELECT source_type, source_id, relation, target_type, target_id, provenance, created_at
                FROM intelligence_edges WHERE organization_id=? AND
                ((source_type=? AND source_id=?) OR (target_type=? AND target_id=?))
                ORDER BY id DESC LIMIT ?""",
                (organization_id, entity_type, entity_id, entity_type, entity_id, bounded)).fetchall()
        return [dict(row) for row in rows]

    def count_edges(self, organization_id: str | None = None) -> int:
        with self._connection() as db:
            if organization_id:
                row = db.execute(
                    "SELECT COUNT(*) AS total FROM intelligence_edges WHERE organization_id=?",
                    (organization_id,),
                ).fetchone()
            else:
                row = db.execute("SELECT COUNT(*) AS total FROM intelligence_edges").fetchone()
        return int(row["total"])
    def delete_entity(self, organization_id: str, entity_type: str, entity_id: str) -> int:
        with self._connection() as db:
            cursor = db.execute("""DELETE FROM intelligence_edges WHERE organization_id=? AND
                ((source_type=? AND source_id=?) OR (target_type=? AND target_id=?))""",
                (organization_id, entity_type, entity_id, entity_type, entity_id))
        return max(0, cursor.rowcount)
