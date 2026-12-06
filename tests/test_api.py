from fastapi.testclient import TestClient

from ainus.api import app, encode_sse
from ainus import auth
from ainus.config import Settings
from ainus.storage import EventStore


def test_health_and_assets(monkeypatch):
    demo_settings = Settings(environment="demo")
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["service"] == "AINUS"
        assert client.get("/api/assets").json()["assets"]


def test_prediction_endpoint(monkeypatch):
    demo_settings = Settings(environment="demo")
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    payload = {
        "organization_id": "demo-factory",
        "asset_id": "api-test",
        "temperature": 72,
        "vibration": 0.4,
        "pressure": 5.1,
        "current": 11.2,
        "operating_hours": 1500,
    }
    with TestClient(app) as client:
        response = client.post("/api/predict", json=payload)
        assert response.status_code == 200
        assert response.json()["requires_human_review"] is True


def test_feedback_not_automatically_a_label(tmp_path, monkeypatch):
    payload = {
        "organization_id": "demo-factory",
        "asset_id": "press-01",
        "observation_id": "test-event",
        "outcome": "confirmed_issue",
        "notes": "Reviewed by technician",
    }
    store = EventStore(tmp_path / "feedback.sqlite3")
    demo_settings = Settings(environment="demo", database_path=str(tmp_path / "feedback.sqlite3"))
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    monkeypatch.setattr("ainus.api.event_store", store)
    with TestClient(app) as client:
        response = client.post("/api/feedback", json=payload)
        assert response.status_code == 200
        assert response.json()["accepted"] is True
        assert store.count_feedback("demo-factory") == 1


def test_event_stream_rejects_unknown_roles(monkeypatch):
    demo_settings = Settings(environment="demo")
    monkeypatch.setattr("ainus.api.settings", demo_settings)
    monkeypatch.setattr(auth, "settings", demo_settings)
    with TestClient(app) as client:
        response = client.get("/api/events?user_role=administrator")
        assert response.status_code == 422


def test_server_sent_event_has_protocol_terminator():
    frame = encode_sse({"value": 1})
    assert frame.startswith("data: {")
    assert frame.endswith("\n\n")


def test_dashboard_serves_role_selector_and_frontend_assets():
    with TestClient(app) as client:
        dashboard = client.get("/")
        script = client.get("/static/app.js")
        stylesheet = client.get("/static/styles.css")
        assert dashboard.status_code == 200
        assert 'id="role-select"' in dashboard.text
        assert 'id="csv-file"' in dashboard.text
        assert 'id="csv-import"' in dashboard.text
        assert script.status_code == 200
        assert "user_role" in script.text
        assert stylesheet.status_code == 200
