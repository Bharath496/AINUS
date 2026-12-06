"""SQLite event store with idempotent event IDs and versioned migrations."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .event_schema import CanonicalSensorEvent


class EventStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _migrate(self):
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )"""
            )
            applied = {
                row["version"]
                for row in connection.execute("SELECT version FROM schema_migrations")
            }
            if 1 not in applied:
                connection.execute(
                    """CREATE TABLE sensor_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_id TEXT NOT NULL,
                        organization_id TEXT NOT NULL,
                        site_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        observed_at TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        source_id TEXT NOT NULL,
                        schema_version TEXT NOT NULL,
                        quality TEXT NOT NULL,
                        event_json TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (organization_id, event_id)
                    )"""
                )
                connection.execute(
                    """CREATE INDEX idx_events_asset_time
                    ON sensor_events (organization_id, asset_id, observed_at)"""
                )
                connection.execute(
                    """CREATE INDEX idx_events_site_time
                    ON sensor_events (organization_id, site_id, observed_at)"""
                )
                connection.execute(
                    """CREATE TABLE csv_import_batches (
                        batch_id TEXT PRIMARY KEY,
                        organization_id TEXT NOT NULL,
                        source_name TEXT NOT NULL,
                        total_rows INTEGER NOT NULL,
                        accepted_rows INTEGER NOT NULL,
                        duplicate_rows INTEGER NOT NULL,
                        rejected_rows INTEGER NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )"""
                )
                connection.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (1, CURRENT_TIMESTAMP)"
                )

    @staticmethod
    def _event_row(event: CanonicalSensorEvent):
        payload = event.model_dump(mode="json")
        return (
            event.event_id, event.organization_id, event.site_id, event.asset_id,
            event.observed_at.isoformat(), event.received_at.isoformat(),
            event.source_id, event.schema_version, event.quality,
            json.dumps(payload, separators=(",", ":"), sort_keys=True),
        )

    @staticmethod
    def _insert_events(connection, events: list[CanonicalSensorEvent]) -> int:
        if not events:
            return 0
        cursor = connection.executemany(
            """INSERT OR IGNORE INTO sensor_events
            (event_id, organization_id, site_id, asset_id, observed_at,
             received_at, source_id, schema_version, quality, event_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [EventStore._event_row(event) for event in events],
        )
        return max(0, cursor.rowcount)

    def insert_events(self, events: list[CanonicalSensorEvent]) -> int:
        """Insert a batch atomically; return the number of newly stored events."""
        with self._connection() as connection:
            return self._insert_events(connection, events)

    def insert_event(self, event: CanonicalSensorEvent) -> bool:
        return self.insert_events([event]) == 1

    def persist_import_batch(
        self,
        events: list[CanonicalSensorEvent],
        batch_id: str,
        organization_id: str,
        source_name: str,
        total_rows: int,
        rejected_rows: int,
    ) -> tuple[int, int]:
        """Atomically persist accepted events and the import audit record."""
        with self._connection() as connection:
            accepted = self._insert_events(connection, events)
            duplicates = len(events) - accepted
            connection.execute(
                """INSERT INTO csv_import_batches
                (batch_id, organization_id, source_name, total_rows, accepted_rows,
                 duplicate_rows, rejected_rows) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (batch_id, organization_id, source_name, total_rows, accepted,
                 duplicates, rejected_rows),
            )
            return accepted, duplicates

    def count_events(self, organization_id: str | None = None) -> int:
        with self._connection() as connection:
            if organization_id:
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM sensor_events WHERE organization_id = ?",
                    (organization_id,),
                ).fetchone()
            else:
                row = connection.execute("SELECT COUNT(*) AS count FROM sensor_events").fetchone()
            return int(row["count"])

    def list_events(self, organization_id: str, limit: int = 100) -> list[dict]:
        bounded_limit = max(1, min(limit, 1000))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT event_json FROM sensor_events
                WHERE organization_id = ? ORDER BY observed_at DESC, id DESC LIMIT ?""",
                (organization_id, bounded_limit),
            ).fetchall()
        return [json.loads(row["event_json"]) for row in rows]
