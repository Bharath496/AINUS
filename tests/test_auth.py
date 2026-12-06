from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from ainus import auth


def test_oidc_verification_requires_valid_issuer_audience_and_org_claim(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "settings", SimpleNamespace(
        oidc_issuer="https://identity.example.test/",
        oidc_audience="ainus-api",
        oidc_jwks_url="https://identity.example.test/.well-known/jwks.json",
        environment="production",
    ))
    class FakeKey:
        key = private_key.public_key()
    class FakeClient:
        def get_signing_key_from_jwt(self, token):
            return FakeKey()
    monkeypatch.setattr(auth, "_jwks_client", lambda url: FakeClient())
    now = datetime.now(timezone.utc)
    claims = {
        "iss": "https://identity.example.test/", "aud": "ainus-api",
        "sub": "user-123", "org_id": "org-123",
        "iat": now, "exp": now + timedelta(minutes=5), "roles": ["operator"],
    }
    token = jwt.encode(claims, private_key, algorithm="RS256")
    identity = auth.verify_bearer_token(token)
    assert identity.subject == "user-123"
    assert identity.organization_id == "org-123"
    assert identity.roles == ("operator",)


def test_oidc_verification_rejects_missing_organization_claim(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "settings", SimpleNamespace(
        oidc_issuer="https://identity.example.test/",
        oidc_audience="ainus-api",
        oidc_jwks_url="https://identity.example.test/jwks.json",
        environment="production",
    ))
    class FakeKey:
        key = private_key.public_key()
    class FakeClient:
        def get_signing_key_from_jwt(self, token):
            return FakeKey()
    monkeypatch.setattr(auth, "_jwks_client", lambda url: FakeClient())
    now = datetime.now(timezone.utc)
    token = jwt.encode({
        "iss": "https://identity.example.test/", "aud": "ainus-api",
        "sub": "user-123", "iat": now, "exp": now + timedelta(minutes=5),
    }, private_key, algorithm="RS256")
    with pytest.raises(ValueError, match="organization_id or org_id"):
        auth.verify_bearer_token(token)


def test_oidc_middleware_rejects_cross_tenant_query_and_missing_bearer(monkeypatch):
    from fastapi.testclient import TestClient
    from ainus.api import app

    monkeypatch.setattr(auth, "settings", SimpleNamespace(environment="production"))
    monkeypatch.setattr(auth, "verify_bearer_token", lambda token: auth.VerifiedIdentity(
        subject="user-123", organization_id="org-allowed", roles=("operator",)
    ))
    client = TestClient(app)
    missing = client.get("/api/intelligence/summary")
    assert missing.status_code == 401
    mismatch = client.get(
        "/api/intelligence/consent/individual/person-1?organization_id=org-other&purpose=personalization",
        headers={"Authorization": "Bearer valid-test-token"},
    )
    assert mismatch.status_code == 403
    body_mismatch = client.post(
        "/api/intelligence/consent",
        headers={"Authorization": "Bearer valid-test-token"},
        json={"organization_id": "org-other", "entity_type": "individual",
              "entity_id": "person-1", "purpose": "personalization",
              "policy_version": "v1", "granted": True, "recorded_by": "user-123"},
    )
    assert body_mismatch.status_code == 403
    role_denied = client.post(
        "/api/intelligence/graph/edges",
        headers={"Authorization": "Bearer valid-test-token"},
        json={"organization_id": "org-allowed", "source_type": "individual",
              "source_id": "person-1", "relation": "owns",
              "target_type": "asset", "target_id": "asset-1"},
    )
    assert role_denied.status_code == 403


def test_authenticated_same_tenant_json_body_reaches_consent_endpoint(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from ainus.api import app
    from ainus import intelligence_api
    from ainus.consent import ConsentStore

    monkeypatch.setattr(auth, "settings", SimpleNamespace(environment="production"))
    monkeypatch.setattr(auth, "verify_bearer_token", lambda token: auth.VerifiedIdentity(
        subject="admin-1", organization_id="org-allowed", roles=("org_admin",)
    ))
    monkeypatch.setattr(intelligence_api, "consent_store", ConsentStore(tmp_path / "consent.sqlite3"))
    client = TestClient(app)
    response = client.post(
        "/api/intelligence/consent",
        headers={"Authorization": "Bearer valid-test-token"},
        json={"organization_id": "org-allowed", "entity_type": "individual",
              "entity_id": "person-1", "purpose": "personalization",
              "policy_version": "v1", "granted": True, "recorded_by": "admin-1"},
    )
    assert response.status_code == 200
    assert response.json()["granted"] is True
