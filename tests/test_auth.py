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
