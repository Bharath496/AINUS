"""Neon-compatible PostgreSQL replica for canonical sensor events and inference history.

The local SQLite store remains the edge-first write path. Cloud writes are
idempotent so an interrupted sync can safely replay a batch.
"""
import json
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from .event_schema import CanonicalSensorEvent


class PostgresCloudStore:
    def __init__(self, database_url: str):
        parsed = urlsplit(database_url)
        sslmode = parse_qs(parsed.query).get("sslmode", [""])[0]
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
            raise ValueError("AINUS_CLOUD_DATABASE_URL must be a PostgreSQL URL")
        if sslmode not in {"require", "verify-ca", "verify-full"}:
            raise ValueError("Cloud PostgreSQL connections must require TLS (sslmode=require or stronger)")
        try:
            import psycopg
        except ImportError as error:
            raise RuntimeError(
                "Cloud sync dependencies are missing. Install AINUS with: pip install -e '.[cloud]'"
            ) from error
        self._psycopg = psycopg
        self.database_url = database_url
        self._ensure_schema()

    def _connect(self):
        return self._psycopg.connect(self.database_url, connect_timeout=10)

    def _ensure_schema(self):
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS ainus_sensor_events (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    organization_id TEXT NOT NULL,
                    site_id TEXT NOT NULL,
                    asset_id TEXT NOT NULL,
                    observed_at TIMESTAMPTZ NOT NULL,
                    received_at TIMESTAMPTZ NOT NULL,
                    source_id TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    quality TEXT NOT NULL,
                    event_json JSONB NOT NULL,
                    cloud_received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (organization_id, event_id)
                )"""
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_ainus_cloud_asset_time
                ON ainus_sensor_events (organization_id, asset_id, observed_at DESC)"""
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_ainus_cloud_site_time
                ON ainus_sensor_events (organization_id, site_id, observed_at DESC)"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS ainus_inference_runs (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    organization_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    asset_id TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    prediction_json JSONB NOT NULL,
                    inference_created_at TIMESTAMPTZ NOT NULL,
                    cloud_received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (organization_id, event_id, model_version)
                )"""
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_ainus_cloud_inference_asset_time
                ON ainus_inference_runs (organization_id, asset_id, inference_created_at DESC)"""
            )

    def insert_events(self, events: list[CanonicalSensorEvent]) -> int:
        if not events:
            return 0
        rows = []
        for event in events:
            payload = event.model_dump(mode="json")
            rows.append((
                event.event_id,
                event.organization_id,
                event.site_id,
                event.asset_id,
                event.observed_at,
                event.received_at,
                event.source_id,
                event.schema_version,
                event.quality,
                json.dumps(payload, separators=(",", ":"), sort_keys=True),
            ))
        inserted = 0
        with self._connect() as connection:
            for row in rows:
                cursor = connection.execute(
                    """INSERT INTO ainus_sensor_events
                    (event_id, organization_id, site_id, asset_id, observed_at,
                     received_at, source_id, schema_version, quality, event_json)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (organization_id, event_id) DO NOTHING""",
                    row,
                )
                inserted += max(0, cursor.rowcount)
        return inserted

    def insert_inference_runs(self, runs: list[dict]) -> int:
        if not runs:
            return 0
        inserted = 0
        with self._connect() as connection:
            for run in runs:
                cursor = connection.execute(
                    """INSERT INTO ainus_inference_runs
                    (organization_id, event_id, asset_id, model_version,
                     prediction_json, inference_created_at)
                    VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (organization_id, event_id, model_version) DO NOTHING""",
                    (
                        run["organization_id"], run["event_id"], run["asset_id"],
                        run["model_version"],
                        json.dumps(run["prediction"], separators=(",", ":"), sort_keys=True),
                        datetime.fromisoformat(run["created_at"]).replace(tzinfo=timezone.utc),
                    ),
                )
                inserted += max(0, cursor.rowcount)
        return inserted

    def count_events(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM ainus_sensor_events"
            ).fetchone()
        return int(row[0])
