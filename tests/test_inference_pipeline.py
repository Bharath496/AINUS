from fastapi.testclient import TestClient

from ainus.api import app
from ainus import auth
from ainus.config import Settings
from ainus.event_schema import CanonicalSensorEvent
from ainus.storage import EventStore


def event(event_id="evt-pipeline-1"):
    return CanonicalSensorEvent(
        event_id=event_id,
        organization_id="org-pipeline",
        site_id="site-1",
        asset_id="motor-1",
        source_id="gateway-1",
        observed_at="2026-01-01T00:00:00Z",
        measurements={
            "temperature_c": {"value": 75, "unit": "degC"},
            "vibration_mm_s": {"value": 2.1, "unit": "mm/s"},
            "pressure_bar": {"value": 5.0, "unit": "bar"},
            "current_a": {"value": 12.0, "unit": "A"},
            "operating_hours": {"value": 1200, "unit": "h"},
        },
    )


def configure_demo(tmp_path, monkeypatch):
    store = EventStore(tmp_path / "pipeline.sqlite3")
    demo_settings = Settings(environment="demo", database_path=str(tmp_path / "pipeline.sqlite3"))
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    monkeypatch.setattr("ainus.api.event_store", store)
    return store


def test_inference_history_is_idempotent(tmp_path):
    store = EventStore(tmp_path / "history.sqlite3")
    item = event()
    store.insert_event(item)
    prediction = {"risk_level": "low", "requires_human_review": True}

    first = store.save_inference(
        item.organization_id, item.event_id, item.asset_id, "model-v1", prediction
    )
    second = store.save_inference(
        item.organization_id, item.event_id, item.asset_id, "model-v1",
        {"risk_level": "high"},
    )

    assert first["run_id"] == second["run_id"]
    assert second["prediction"] == prediction
    assert store.get_inference(item.organization_id, item.event_id, "model-v1")["prediction"] == prediction


def test_stored_prediction_endpoint_returns_persisted_result(tmp_path, monkeypatch):
    store = configure_demo(tmp_path, monkeypatch)
    item = event()
    store.insert_event(item)

    with TestClient(app) as client:
        first = client.post(
            f"/api/events/{item.event_id}/predict",
            params={"organization_id": item.organization_id},
        )
        second = client.post(
            f"/api/events/{item.event_id}/predict",
            params={"organization_id": item.organization_id, "user_role": "technician"},
        )

    assert first.status_code == second.status_code == 200
    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    assert first.json()["inference_run_id"] == second.json()["inference_run_id"]
    assert any("Technician view" in action for action in second.json()["prediction"]["recommended_actions"])
    assert store.count_inference_runs(item.organization_id) == 1


def test_replay_processes_unpredicted_events_once(tmp_path, monkeypatch):
    store = configure_demo(tmp_path, monkeypatch)
    store.insert_events([event("evt-a"), event("evt-b")])

    with TestClient(app) as client:
        first = client.post(
            "/api/inference/replay",
            params={"organization_id": "org-pipeline", "limit": 10},
        )
        second = client.post(
            "/api/inference/replay",
            params={"organization_id": "org-pipeline", "limit": 10},
        )

    assert first.status_code == second.status_code == 200
    assert len(first.json()["completed"]) == 2
    assert second.json()["scanned"] == 0
    assert store.count_inference_runs("org-pipeline") == 2


def test_source_health_reports_receiving_source(tmp_path, monkeypatch):
    store = configure_demo(tmp_path, monkeypatch)
    store.insert_event(event())

    with TestClient(app) as client:
        response = client.get(
            "/api/sources/health",
            params={"organization_id": "org-pipeline", "stale_after_seconds": 300},
        )

    assert response.status_code == 200
    source = response.json()["sources"][0]
    assert source["source_id"] == "gateway-1"
    assert source["status"] == "receiving"
    assert source["event_count"] == 1


def test_feedback_is_persisted_and_never_marked_as_training_label(tmp_path, monkeypatch):
    configure_demo(tmp_path, monkeypatch)
    payload = {
        "organization_id": "org-pipeline",
        "asset_id": "motor-1",
        "observation_id": "prediction-1",
        "outcome": "confirmed_issue",
        "notes": "Technician verified abnormal vibration.",
        "reviewer_role": "technician",
    }

    with TestClient(app) as client:
        response = client.post("/api/feedback", json=payload)
        summary = client.get(
            "/api/feedback/summary",
            params={"organization_id": "org-pipeline"},
        )

    assert response.status_code == 200
    assert response.json()["accepted"] is True
    assert response.json()["feedback_id"]
    assert summary.status_code == 200
    assert summary.json()["total"] == 1
    assert summary.json()["records"][0]["stored_as_training_label"] is False

    reopened = EventStore(tmp_path / "pipeline.sqlite3")
    assert reopened.count_feedback("org-pipeline") == 1
    assert reopened.list_feedback("org-pipeline")[0]["outcome"] == "confirmed_issue"
