from fastapi.testclient import TestClient

from ainus.api import app
from ainus import intelligence_api
from ainus.consent import ConsentStore
from ainus.feedback import FeedbackStore
from ainus.intelligence import IntelligenceStore


def test_personal_assessment_requires_consent_and_returns_explainable_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(intelligence_api, "_require_demo", lambda: None)
    monkeypatch.setattr(intelligence_api, "store", IntelligenceStore(tmp_path / "intel.sqlite3"))
    monkeypatch.setattr(intelligence_api, "consent_store", ConsentStore(tmp_path / "intel.sqlite3"))
    monkeypatch.setattr(intelligence_api, "feedback_store", FeedbackStore(tmp_path / "intel.sqlite3"))
    client = TestClient(app)
    observation = {
        "organization_id": "org-api", "entity_type": "individual", "entity_id": "person-api",
        "domain": "personal", "observation_id": "obs-api",
        "features": {"daily_steps": 4200.0}, "context": {"source": "test"},
    }
    denied = client.post("/api/intelligence/assess", json=observation)
    assert denied.status_code == 403
    consent = {
        "organization_id": "org-api", "entity_type": "individual", "entity_id": "person-api",
        "purpose": "personalization", "policy_version": "test-v1",
        "granted": True, "recorded_by": "person-api",
    }
    assert client.post("/api/intelligence/consent", json=consent).status_code == 200
    accepted = client.post("/api/intelligence/assess", json=observation)
    assert accepted.status_code == 200
    payload = accepted.json()
    assert payload["human_review_required"] is True
    assert payload["recommendation_engine"]["feedback_used_as_training_label"] is False


def test_adaptive_learning_path_api_uses_learner_mastery(tmp_path, monkeypatch):
    monkeypatch.setattr(intelligence_api, "_require_demo", lambda: None)
    monkeypatch.setattr(intelligence_api, "store", IntelligenceStore(tmp_path / "learning.sqlite3"))
    client = TestClient(app)
    payload = {
        "organization_id": "org-learning", "learner_id": "learner-api",
        "curriculum": [
            {"skill_id": "basics", "prerequisites": []},
            {"skill_id": "advanced", "prerequisites": ["basics"]},
        ],
        "target_skill": "advanced",
    }
    response = client.post("/api/intelligence/learning/path", json=payload)
    assert response.status_code == 200
    assert response.json()["recommended_next_skill"] == "basics"
