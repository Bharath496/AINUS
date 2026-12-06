import pytest
from fastapi.testclient import TestClient

from ainus.api import app
from ainus import auth
from ainus.config import Settings
from ainus.storage import EventStore

from ainus.event_inference import event_to_observation
from ainus.event_schema import CanonicalSensorEvent, SensorMeasurement


def make_event():
    return CanonicalSensorEvent(
        event_id="evt-infer-1",
        organization_id="org-a",
        site_id="site-a",
        asset_id="motor-a",
        source_id="gateway-a",
        observed_at="2026-01-01T00:00:00Z",
        measurements={
            "temperature_c": {"value": 300, "unit": "K", "quality": "good"},
            "vibration_mm_s": {"value": 0.001, "unit": "m/s", "quality": "good"},
            "pressure_bar": {"value": 500, "unit": "kPa", "quality": "good"},
            "current_a": {"value": 12000, "unit": "mA", "quality": "good"},
            "operating_hours": {"value": 3600, "unit": "s", "quality": "good"},
        },
    )


def test_canonical_event_is_converted_to_model_units():
    observation = event_to_observation(make_event(), user_role="technician")
    assert observation.temperature == pytest.approx(26.85)
    assert observation.vibration == pytest.approx(1.0)
    assert observation.pressure == pytest.approx(5.0)
    assert observation.current == pytest.approx(12.0)
    assert observation.operating_hours == pytest.approx(1.0)
    assert observation.user_role == "technician"


def test_inference_rejects_missing_channels_and_unknown_units():
    event = make_event()
    event.measurements.pop("pressure_bar")
    with pytest.raises(ValueError, match="pressure"):
        event_to_observation(event)

    event = make_event()
    event.measurements["temperature_c"] = SensorMeasurement(
        value=300, unit="unknown-unit", quality="good"
    )
    with pytest.raises(ValueError, match="Unsupported unit"):
        event_to_observation(event)



def test_stored_event_inference_api_uses_persisted_event(tmp_path, monkeypatch):
    path = tmp_path / "api.sqlite3"
    store = EventStore(path)
    event = make_event()
    store.insert_event(event)
    demo_settings = Settings(environment="demo", database_path=str(path))
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    monkeypatch.setattr("ainus.api.event_store", store)
    with TestClient(app) as client:
        response = client.post(
            f"/api/events/{event.event_id}/predict",
            params={"organization_id": "org-a", "user_role": "technician"},
        )
    assert response.status_code == 200
    assert response.json()["event_id"] == event.event_id
    assert response.json()["prediction"]["requires_human_review"] is True


def test_storage_migration_adds_cloud_outbox_to_existing_v1_database(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        INSERT INTO schema_migrations(version, applied_at)
        VALUES (1, CURRENT_TIMESTAMP);
        CREATE TABLE sensor_events (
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
        );
        CREATE TABLE csv_import_batches (
            batch_id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL,
            source_name TEXT NOT NULL,
            total_rows INTEGER NOT NULL,
            accepted_rows INTEGER NOT NULL,
            duplicate_rows INTEGER NOT NULL,
            rejected_rows INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    connection.commit()
    connection.close()

    migrated = EventStore(path)
    assert migrated.cloud_sync_stats() == {
        "total": 0, "synced": 0, "pending": 0, "failed": 0
    }
