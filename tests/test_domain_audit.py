from types import SimpleNamespace

from fastapi.testclient import TestClient

from ainus import auth, intelligence_api
from ainus.api import app
from ainus.audit import AuditStore
from ainus.consent import ConsentStore


def test_consent_lifecycle_writes_domain_audit_event(monkeypatch, tmp_path):
    database = tmp_path / "domain-audit.sqlite3"
    monkeypatch.setattr(auth, "settings", SimpleNamespace(environment="production"))
    monkeypatch.setattr(auth, "verify_bearer_token", lambda token: auth.VerifiedIdentity(
        subject="admin-1", organization_id="org-a", roles=("org_admin",)
    ))
    monkeypatch.setattr(intelligence_api, "audit_store", AuditStore(database))
    monkeypatch.setattr(intelligence_api, "consent_store", ConsentStore(database))
    client = TestClient(app)

    response = client.post(
        "/api/intelligence/consent",
        headers={"Authorization": "Bearer test-token"},
        json={
            "organization_id": "org-a", "entity_type": "learner",
            "entity_id": "learner-1", "purpose": "learning_analytics",
            "policy_version": "v1", "granted": False, "recorded_by": "spoofed-user",
        },
    )
    assert response.status_code == 200
    assert intelligence_api.consent_store.is_granted(
        "org-a", "learner", "learner-1", "learning_analytics"
    ) is False
    events = intelligence_api.audit_store.list_events("org-a")
    lifecycle = [event for event in events if event["action"] == "CONSENT_WITHDRAW"]
    assert len(lifecycle) == 1
    assert lifecycle[0]["actor_subject"] == "admin-1"
    assert lifecycle[0]["resource"] == "learner/learner-1/learning_analytics"
