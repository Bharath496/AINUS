"""SQLite event store with idempotent event IDs and versioned migrations."""
import hashlib
import json
import sqlite3
from uuid import uuid4
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path

from .event_schema import CanonicalSensorEvent


class EventStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        bootstrap = sqlite3.connect(self.database_path, timeout=30)
        try:
            bootstrap.execute("PRAGMA journal_mode = WAL")
            bootstrap.execute("PRAGMA synchronous = FULL")
            bootstrap.execute("PRAGMA busy_timeout = 30000")
        finally:
            bootstrap.close()
        self._migrate()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA busy_timeout = 30000")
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
            if 2 not in applied:
                columns = {
                    row["name"]
                    for row in connection.execute("PRAGMA table_info(sensor_events)")
                }
                if "cloud_synced_at" not in columns:
                    connection.execute(
                        "ALTER TABLE sensor_events ADD COLUMN cloud_synced_at TEXT"
                    )
                if "cloud_sync_attempts" not in columns:
                    connection.execute(
                        "ALTER TABLE sensor_events ADD COLUMN cloud_sync_attempts INTEGER NOT NULL DEFAULT 0"
                    )
                if "cloud_sync_error" not in columns:
                    connection.execute(
                        "ALTER TABLE sensor_events ADD COLUMN cloud_sync_error TEXT"
                    )
                connection.execute(
                    """CREATE INDEX IF NOT EXISTS idx_events_cloud_pending
                    ON sensor_events (cloud_synced_at, id)"""
                )
                connection.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (2, CURRENT_TIMESTAMP)"
                )
            if 3 not in applied:
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS mqtt_rejections (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        topic TEXT NOT NULL,
                        payload_sha256 TEXT NOT NULL,
                        payload_size_bytes INTEGER NOT NULL,
                        error TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )"""
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_mqtt_rejections_created ON mqtt_rejections(created_at)"
                )
                connection.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (3, CURRENT_TIMESTAMP)"
                )

            if 4 not in applied:
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS inference_runs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        organization_id TEXT NOT NULL,
                        event_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        model_version TEXT NOT NULL,
                        prediction_json TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (organization_id, event_id, model_version),
                        FOREIGN KEY (organization_id, event_id)
                            REFERENCES sensor_events (organization_id, event_id)
                    )"""
                )
                connection.execute(
                    """CREATE INDEX IF NOT EXISTS idx_inference_asset_time
                    ON inference_runs (organization_id, asset_id, created_at)"""
                )
                connection.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (4, CURRENT_TIMESTAMP)"
                )

            if 5 not in applied:
                columns = {
                    row["name"]
                    for row in connection.execute("PRAGMA table_info(inference_runs)")
                }
                if "cloud_synced_at" not in columns:
                    connection.execute("ALTER TABLE inference_runs ADD COLUMN cloud_synced_at TEXT")
                if "cloud_sync_attempts" not in columns:
                    connection.execute(
                        "ALTER TABLE inference_runs ADD COLUMN cloud_sync_attempts INTEGER NOT NULL DEFAULT 0"
                    )
                if "cloud_sync_error" not in columns:
                    connection.execute("ALTER TABLE inference_runs ADD COLUMN cloud_sync_error TEXT")
                connection.execute(
                    """CREATE INDEX IF NOT EXISTS idx_inference_cloud_pending
                    ON inference_runs (cloud_synced_at, id)"""
                )
                connection.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (5, CURRENT_TIMESTAMP)"
                )

            if 6 not in applied:
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS feedback_records (
                        id TEXT PRIMARY KEY,
                        organization_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        observation_id TEXT NOT NULL,
                        outcome TEXT NOT NULL,
                        reviewer_role TEXT NOT NULL,
                        feedback_json TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )"""
                )
                connection.execute(
                    """CREATE INDEX IF NOT EXISTS idx_feedback_org_time
                    ON feedback_records (organization_id, created_at DESC)"""
                )
                connection.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (6, CURRENT_TIMESTAMP)"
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

    def get_event(self, organization_id: str, event_id: str) -> dict | None:
        with self._connection() as connection:
            row = connection.execute(
                """SELECT event_json FROM sensor_events
                WHERE organization_id = ? AND event_id = ?""",
                (organization_id, event_id),
            ).fetchone()
        return json.loads(row["event_json"]) if row else None

    def list_pending_cloud_events(self, limit: int = 500) -> list[dict]:
        bounded_limit = max(1, min(limit, 5000))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT id, event_json FROM sensor_events
                WHERE cloud_synced_at IS NULL
                ORDER BY id LIMIT ?""",
                (bounded_limit,),
            ).fetchall()
        return [
            {"local_id": int(row["id"]), "event": json.loads(row["event_json"])}
            for row in rows
        ]

    def mark_cloud_synced(self, local_ids: list[int]) -> int:
        if not local_ids:
            return 0
        placeholders = ",".join("?" for _ in local_ids)
        with self._connection() as connection:
            cursor = connection.execute(
                f"""UPDATE sensor_events
                SET cloud_synced_at = CURRENT_TIMESTAMP, cloud_sync_error = NULL
                WHERE id IN ({placeholders}) AND cloud_synced_at IS NULL""",
                local_ids,
            )
            return max(0, cursor.rowcount)

    def record_cloud_sync_failure(self, local_ids: list[int], error: str) -> None:
        if not local_ids:
            return
        placeholders = ",".join("?" for _ in local_ids)
        with self._connection() as connection:
            connection.execute(
                f"""UPDATE sensor_events
                SET cloud_sync_attempts = cloud_sync_attempts + 1,
                    cloud_sync_error = ?
                WHERE id IN ({placeholders}) AND cloud_synced_at IS NULL""",
                [error[:1000], *local_ids],
            )

    def cloud_sync_stats(self) -> dict:
        with self._connection() as connection:
            row = connection.execute(
                """SELECT COUNT(*) AS total,
                    SUM(CASE WHEN cloud_synced_at IS NOT NULL THEN 1 ELSE 0 END) AS synced,
                    SUM(CASE WHEN cloud_synced_at IS NULL THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN cloud_sync_attempts > 0 AND cloud_synced_at IS NULL
                        THEN 1 ELSE 0 END) AS failed
                FROM sensor_events"""
            ).fetchone()
        return {
            "total": int(row["total"] or 0),
            "synced": int(row["synced"] or 0),
            "pending": int(row["pending"] or 0),
            "failed": int(row["failed"] or 0),
        }


    def get_inference(self, organization_id: str, event_id: str, model_version: str) -> dict | None:
        with self._connection() as connection:
            row = connection.execute(
                """SELECT id, prediction_json, created_at FROM inference_runs
                WHERE organization_id = ? AND event_id = ? AND model_version = ?""",
                (organization_id, event_id, model_version),
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": int(row["id"]),
            "created_at": row["created_at"],
            "prediction": json.loads(row["prediction_json"]),
        }

    def count_inference_runs(self, organization_id: str | None = None) -> int:
        with self._connection() as connection:
            if organization_id:
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM inference_runs WHERE organization_id = ?",
                    (organization_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM inference_runs"
                ).fetchone()
        return int(row["count"])

    def save_inference(
        self, organization_id: str, event_id: str, asset_id: str,
        model_version: str, prediction: dict,
    ) -> dict:
        payload = json.dumps(prediction, separators=(",", ":"), sort_keys=True)
        with self._connection() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO inference_runs
                (organization_id, event_id, asset_id, model_version, prediction_json)
                VALUES (?, ?, ?, ?, ?)""",
                (organization_id, event_id, asset_id, model_version, payload),
            )
            row = connection.execute(
                """SELECT id, prediction_json, created_at FROM inference_runs
                WHERE organization_id = ? AND event_id = ? AND model_version = ?""",
                (organization_id, event_id, model_version),
            ).fetchone()
        return {
            "run_id": int(row["id"]),
            "created_at": row["created_at"],
            "prediction": json.loads(row["prediction_json"]),
        }

    def list_pending_cloud_inferences(self, limit: int = 500) -> list[dict]:
        bounded_limit = max(1, min(limit, 5000))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT id, organization_id, event_id, asset_id, model_version,
                    prediction_json, created_at FROM inference_runs
                WHERE cloud_synced_at IS NULL ORDER BY id LIMIT ?""",
                (bounded_limit,),
            ).fetchall()
        return [
            {
                "local_id": int(row["id"]),
                "organization_id": row["organization_id"],
                "event_id": row["event_id"],
                "asset_id": row["asset_id"],
                "model_version": row["model_version"],
                "prediction": json.loads(row["prediction_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def mark_cloud_inferences_synced(self, local_ids: list[int]) -> int:
        if not local_ids:
            return 0
        placeholders = ",".join("?" for _ in local_ids)
        with self._connection() as connection:
            cursor = connection.execute(
                f"""UPDATE inference_runs
                SET cloud_synced_at = CURRENT_TIMESTAMP, cloud_sync_error = NULL
                WHERE id IN ({placeholders}) AND cloud_synced_at IS NULL""",
                local_ids,
            )
            return max(0, cursor.rowcount)

    def record_cloud_inference_sync_failure(self, local_ids: list[int], error: str) -> None:
        if not local_ids:
            return
        placeholders = ",".join("?" for _ in local_ids)
        with self._connection() as connection:
            connection.execute(
                f"""UPDATE inference_runs
                SET cloud_sync_attempts = cloud_sync_attempts + 1,
                    cloud_sync_error = ?
                WHERE id IN ({placeholders}) AND cloud_synced_at IS NULL""",
                [error[:1000], *local_ids],
            )

    def cloud_inference_sync_stats(self) -> dict:
        with self._connection() as connection:
            row = connection.execute(
                """SELECT COUNT(*) AS total,
                    SUM(CASE WHEN cloud_synced_at IS NOT NULL THEN 1 ELSE 0 END) AS synced,
                    SUM(CASE WHEN cloud_synced_at IS NULL THEN 1 ELSE 0 END) AS pending,
                    SUM(CASE WHEN cloud_sync_attempts > 0 AND cloud_synced_at IS NULL
                        THEN 1 ELSE 0 END) AS failed
                FROM inference_runs"""
            ).fetchone()
        return {
            "total": int(row["total"] or 0),
            "synced": int(row["synced"] or 0),
            "pending": int(row["pending"] or 0),
            "failed": int(row["failed"] or 0),
        }

    def list_inference_runs(self, organization_id: str, limit: int = 100) -> list[dict]:
        bounded_limit = max(1, min(limit, 500))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT id, event_id, asset_id, model_version, prediction_json, created_at
                FROM inference_runs WHERE organization_id = ?
                ORDER BY created_at DESC, id DESC LIMIT ?""",
                (organization_id, bounded_limit),
            ).fetchall()
        return [
            {
                "run_id": int(row["id"]),
                "event_id": row["event_id"],
                "asset_id": row["asset_id"],
                "model_version": row["model_version"],
                "created_at": row["created_at"],
                "prediction": json.loads(row["prediction_json"]),
            }
            for row in rows
        ]

    def list_unpredicted_events(
        self, organization_id: str, model_version: str, limit: int = 100,
    ) -> list[dict]:
        bounded_limit = max(1, min(limit, 200))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT e.event_id, e.event_json FROM sensor_events e
                LEFT JOIN inference_runs p
                  ON p.organization_id = e.organization_id
                 AND p.event_id = e.event_id AND p.model_version = ?
                WHERE e.organization_id = ? AND p.id IS NULL
                ORDER BY e.observed_at, e.id LIMIT ?""",
                (model_version, organization_id, bounded_limit),
            ).fetchall()
        return [
            {"event_id": row["event_id"], "event": json.loads(row["event_json"])}
            for row in rows
        ]

    def source_health(self, organization_id: str, stale_after_seconds: int = 300) -> list[dict]:
        threshold = max(1, min(stale_after_seconds, 86400))
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT source_id, site_id, COUNT(*) AS event_count,
                    MAX(received_at) AS last_received_at,
                    MAX(observed_at) AS last_observed_at,
                    SUM(CASE WHEN quality != 'good' THEN 1 ELSE 0 END) AS non_good_events
                FROM sensor_events
                WHERE organization_id = ?
                GROUP BY source_id, site_id
                ORDER BY source_id, site_id""",
                (organization_id,),
            ).fetchall()
        result = []
        now = datetime.now(timezone.utc)
        for row in rows:
            last_received = datetime.fromisoformat(row["last_received_at"])
            age_seconds = max(0, int((now - last_received).total_seconds()))
            result.append({
                "source_id": row["source_id"],
                "site_id": row["site_id"],
                "event_count": int(row["event_count"]),
                "last_received_at": row["last_received_at"],
                "last_observed_at": row["last_observed_at"],
                "non_good_events": int(row["non_good_events"] or 0),
                "seconds_since_last_event": age_seconds,
                "status": "stale" if age_seconds > threshold else "receiving",
            })
        return result

    def save_feedback(self, record: dict) -> dict:
        feedback_id = str(uuid4())
        payload = dict(record)
        payload["feedback_id"] = feedback_id
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO feedback_records
                (id, organization_id, asset_id, observation_id, outcome,
                 reviewer_role, feedback_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    feedback_id, payload["organization_id"], payload["asset_id"],
                    payload["observation_id"], payload["outcome"],
                    payload["reviewer_role"],
                    json.dumps(payload, separators=(",", ":"), sort_keys=True),
                ),
            )
            row = connection.execute(
                "SELECT created_at FROM feedback_records WHERE id = ?",
                (feedback_id,),
            ).fetchone()
        return {"feedback_id": feedback_id, "created_at": row["created_at"]}

    def list_feedback(self, organization_id: str | None = None, limit: int = 20) -> list[dict]:
        bounded_limit = max(1, min(limit, 100))
        with self._connection() as connection:
            if organization_id:
                rows = connection.execute(
                    """SELECT feedback_json, created_at FROM feedback_records
                    WHERE organization_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?""",
                    (organization_id, bounded_limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT feedback_json, created_at FROM feedback_records
                    ORDER BY created_at DESC, rowid DESC LIMIT ?""",
                    (bounded_limit,),
                ).fetchall()
        return [
            {**json.loads(row["feedback_json"]), "created_at": row["created_at"]}
            for row in rows
        ]

    def count_feedback(self, organization_id: str | None = None) -> int:
        with self._connection() as connection:
            if organization_id:
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM feedback_records WHERE organization_id = ?",
                    (organization_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT COUNT(*) AS count FROM feedback_records"
                ).fetchone()
        return int(row["count"])

    def record_mqtt_rejection(self, topic: str, payload: bytes, error: str) -> None:
        digest = hashlib.sha256(payload).hexdigest()
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO mqtt_rejections
                (topic, payload_sha256, payload_size_bytes, error)
                VALUES (?, ?, ?, ?)""",
                (topic[:512], digest, len(payload), error[:1000]),
            )

    def count_mqtt_rejections(self) -> int:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM mqtt_rejections"
            ).fetchone()
        return int(row["count"])
