import csv
import json
import io

import pytest

from fastapi.testclient import TestClient

from ainus.api import app
from ainus import auth
from ainus.config import Settings
from ainus.event_schema import CanonicalSensorEvent
from ainus.ingestion import import_csv_text
from ainus.storage import EventStore


def csv_text(event_id="event-1", organization="org-a", observed_at="2026-01-01T10:00:00Z"):
    measurements = {
        "temperature_c": {"value": 70.0, "unit": "Cel", "quality": "good"},
        "vibration_mm_s": {"value": 0.4, "unit": "mm/s", "quality": "good"},
    }
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[
        "event_id", "organization_id", "site_id", "asset_id", "source_id",
        "observed_at", "measurements_json",
    ])
    writer.writeheader()
    writer.writerow({
        "event_id": event_id, "organization_id": organization, "site_id": "site-1",
        "asset_id": "motor-1", "source_id": "csv-import",
        "observed_at": observed_at,
        "measurements_json": json.dumps(measurements),
    })
    return output.getvalue()


def test_canonical_event_requires_timezone_and_rejects_extra_fields():
    payload = {
        "organization_id": "org-a", "site_id": "site-1", "asset_id": "motor-1",
        "source_id": "gateway-1", "observed_at": "2026-01-01T10:00:00Z",
        "measurements": {"temperature_c": {"value": 60, "unit": "Cel"}},
    }
    event = CanonicalSensorEvent.model_validate(payload)
    assert event.observed_at.tzinfo is not None
    payload["unexpected"] = "not allowed"
    with pytest.raises(Exception):
        CanonicalSensorEvent.model_validate(payload)


def test_canonical_event_rejects_naive_timestamp():
    payload = {
        "organization_id": "org-a", "site_id": "site-1", "asset_id": "motor-1",
        "source_id": "gateway-1", "observed_at": "2026-01-01T10:00:00",
        "measurements": {"temperature_c": {"value": 60, "unit": "Cel"}},
    }
    with pytest.raises(Exception):
        CanonicalSensorEvent.model_validate(payload)


def test_sqlite_event_store_persists_and_deduplicates(tmp_path):
    path = tmp_path / "nested" / "events.sqlite3"
    store = EventStore(path)
    first = import_csv_text(csv_text(), store)
    second = import_csv_text(csv_text(), store)
    assert first["accepted_rows"] == 1
    assert second["duplicate_rows"] == 1
    reopened = EventStore(path)
    assert reopened.count_events("org-a") == 1
    assert reopened.list_events("org-a")[0]["asset_id"] == "motor-1"


def test_csv_rejects_mixed_organizations_before_writing(tmp_path):
    store = EventStore(tmp_path / "events.sqlite3")
    mixed = csv_text() + csv_text("event-2", "org-b").splitlines(keepends=True)[1]
    try:
        import_csv_text(mixed, store)
    except ValueError as error:
        assert "exactly one organization" in str(error)
    else:
        raise AssertionError("Mixed-organization CSV must be rejected")
    assert store.count_events() == 0


def test_csv_api_imports_and_reports_duplicates(tmp_path, monkeypatch):
    demo_settings = Settings(environment="demo", database_path=str(tmp_path / "api.sqlite3"))
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    monkeypatch.setattr("ainus.api.event_store", EventStore(tmp_path / "api.sqlite3"))
    with TestClient(app) as client:
        payload = csv_text()
        first = client.post("/api/ingest/csv?filename=fixture.csv", content=payload)
        second = client.post("/api/ingest/csv?filename=fixture.csv", content=payload)
        assert first.status_code == 200
        assert first.json()["accepted_rows"] == 1
        assert second.json()["duplicate_rows"] == 1
        assert client.get("/api/storage/stats").json()["backend"] == "sqlite"


def test_missing_measurement_is_explicit_and_never_mapped_as_a_feature():
    event = CanonicalSensorEvent(
        organization_id="org-a",
        site_id="site-1",
        asset_id="motor-1",
        source_id="gateway-1",
        observed_at="2026-01-01T10:00:00Z",
        measurements={
            "temperature_c": {"value": None, "unit": "Cel", "quality": "missing"}
        },
    )
    assert event.model_feature_values() == {}
    with pytest.raises(Exception):
        CanonicalSensorEvent(
            organization_id="org-a", site_id="site-1", asset_id="motor-1",
            source_id="gateway-1", observed_at="2026-01-01T10:00:00Z",
            measurements={"temperature_c": {"value": None, "unit": "Cel", "quality": "good"}},
        )


def test_canonical_event_api_persists_and_deduplicates(tmp_path, monkeypatch):
    demo_settings = Settings(environment="demo", database_path=str(tmp_path / "direct.sqlite3"))
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    monkeypatch.setattr("ainus.api.event_store", EventStore(tmp_path / "direct.sqlite3"))
    payload = {
        "event_id": "direct-event-1",
        "organization_id": "org-direct",
        "site_id": "site-direct",
        "asset_id": "pump-01",
        "source_id": "gateway-01",
        "source_protocol": "opcua",
        "observed_at": "2026-01-01T10:00:00Z",
        "measurements": {
            "temperature_c": {"value": 66.5, "unit": "Cel", "quality": "good"}
        },
    }
    with TestClient(app) as client:
        first = client.post("/api/events/ingest", json=payload)
        second = client.post("/api/events/ingest", json=payload)
    assert first.status_code == 200
    assert first.json()["accepted"] is True
    assert second.json()["duplicate"] is True


def test_ingestion_is_disabled_by_default_outside_demo(tmp_path, monkeypatch):
    production_settings = Settings(environment="production", database_path=str(tmp_path / "production.sqlite3"))
    monkeypatch.setattr("ainus.api.settings", production_settings)
    monkeypatch.setattr(auth, "settings", production_settings)
    with TestClient(app) as client:
        event_response = client.post("/api/events/ingest", json={
            "organization_id": "org-a",
            "site_id": "site-a",
            "asset_id": "asset-a",
            "source_id": "source-a",
            "observed_at": "2026-01-01T00:00:00Z",
            "measurements": {"temperature_c": {"value": 50, "unit": "Cel"}},
        })
        csv_response = client.post(
            "/api/ingest/csv",
            content="event_id,organization_id,site_id,asset_id,source_id,observed_at,measurements_json",
        )
    assert event_response.status_code == 401
    assert csv_response.status_code == 401


def test_event_rows_and_import_audit_commit_as_one_transaction(tmp_path):
    store = EventStore(tmp_path / "atomic.sqlite3")
    first_event = CanonicalSensorEvent(
        event_id="atomic-1", organization_id="org-a", site_id="site-a",
        asset_id="asset-a", source_id="source-a",
        observed_at="2026-01-01T00:00:00Z",
        measurements={"temperature_c": {"value": 50, "unit": "Cel"}},
    )
    second_event = first_event.model_copy(update={"event_id": "atomic-2"})
    store.persist_import_batch([first_event], "batch-one", "org-a", "first.csv", 1, 0)
    with pytest.raises(Exception):
        store.persist_import_batch([second_event], "batch-one", "org-a", "second.csv", 1, 0)
    assert store.count_events("org-a") == 1


def test_csv_rejects_unheaded_extra_values(tmp_path):
    store = EventStore(tmp_path / "extra.sqlite3")
    lines = csv_text().splitlines()
    lines[1] += ",unexpected-value"
    result = import_csv_text("\n".join(lines), store)
    assert result["accepted_rows"] == 0
    assert result["rejected_rows"] == 1
    assert store.count_events() == 0
