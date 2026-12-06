"""OIDC JWT verification and tenant-scope enforcement for AINUS APIs."""
from __future__ import annotations
import json
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from .config import settings


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: str
    organization_id: str
    roles: tuple[str, ...]


current_identity: ContextVar[VerifiedIdentity | None] = ContextVar("ainus_identity", default=None)


@lru_cache(maxsize=4)
def _jwks_client(url: str):
    return jwt.PyJWKClient(url, cache_jwk_set=True, lifespan=300)


def verify_bearer_token(token: str) -> VerifiedIdentity:
    if not settings.oidc_issuer or not settings.oidc_audience or not settings.oidc_jwks_url:
        raise RuntimeError("OIDC issuer, audience and JWKS URL must be configured.")
    key = _jwks_client(settings.oidc_jwks_url).get_signing_key_from_jwt(token).key
    claims: dict[str, Any] = jwt.decode(
        token, key, algorithms=["RS256", "ES256"],
        issuer=settings.oidc_issuer, audience=settings.oidc_audience,
        options={"require": ["exp", "sub", "iss", "aud"]}, leeway=30,
    )
    organization_id = claims.get("organization_id") or claims.get("org_id")
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("OIDC subject claim is missing.")
    if not isinstance(organization_id, str) or not organization_id.strip():
        raise ValueError("A verified organization_id or org_id claim is required.")
    roles = claims.get("roles", [])
    if not isinstance(roles, list) or not roles or any(not isinstance(role, str) or not role.strip() for role in roles):
        raise ValueError("OIDC roles claim must be a non-empty list of role strings.")
    return VerifiedIdentity(subject=subject, organization_id=organization_id, roles=tuple(roles))


def require_api_access(allowed_roles: tuple[str, ...] = ()) -> VerifiedIdentity | None:
    if settings.environment == "demo":
        return None
    identity = current_identity.get()
    if identity is None:
        raise HTTPException(status_code=401, detail="Verified OIDC authentication is required.")
    if allowed_roles and not set(allowed_roles).intersection(identity.roles):
        raise HTTPException(status_code=403, detail="Your verified role is not permitted to perform this action.")
    return identity


async def oidc_tenant_middleware(request: Request, call_next):
    if settings.environment == "demo" or not request.url.path.startswith("/api/") or request.url.path == "/api/health":
        return await call_next(request)
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return JSONResponse(status_code=401, content={"detail": "Bearer access token required."})
    try:
        identity = verify_bearer_token(token.strip())
    except RuntimeError as error:
        return JSONResponse(status_code=503, content={"detail": str(error)})
    except Exception:
        return JSONResponse(status_code=401, content={"detail": "Access token is invalid or expired."})
    requested_org = request.query_params.get("organization_id")
    if requested_org and requested_org != identity.organization_id:
        return JSONResponse(status_code=403, content={"detail": "Token organization does not match requested organization."})
    if request.method in {"POST", "PUT", "PATCH"}:
        body = await request.body()
        if body and "application/json" in request.headers.get("content-type", ""):
            try:
                payload = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                payload = None
            if isinstance(payload, dict):
                body_org = payload.get("organization_id")
                if body_org and body_org != identity.organization_id:
                    return JSONResponse(status_code=403, content={"detail": "Token organization does not match payload organization."})
    context_token = current_identity.set(identity)
    try:
        return await call_next(request)
    finally:
        current_identity.reset(context_token)
