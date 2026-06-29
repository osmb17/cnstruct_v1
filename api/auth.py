"""Clerk session-token verification for the CNSTRUCT API.

Enabled only when CLERK_DOMAIN is set (the web server on Fly). When it is unset
(the local desktop sidecar / dev), require_user is a no-op, so the desktop app
keeps working without auth. This keeps the engine untouched and the security
opt-in per environment.
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import Header, HTTPException, Request

CLERK_DOMAIN = os.environ.get("CLERK_DOMAIN", "").strip()
_ISSUER = f"https://{CLERK_DOMAIN}" if CLERK_DOMAIN else ""
_JWKS_URL = f"https://{CLERK_DOMAIN}/.well-known/jwks.json" if CLERK_DOMAIN else ""

# Reachable without a session: health, read-only metadata, and the API docs.
_PUBLIC_PREFIXES = ("/api/health", "/api/templates", "/api/standard-table", "/api/mascot")
_PUBLIC_EXACT = {"/", "/docs", "/redoc", "/openapi.json"}

_jwks_client = None


def _get_jwks_client():
    # Imported lazily so the local sidecar (no CLERK_DOMAIN) never needs PyJWT.
    global _jwks_client
    if _jwks_client is None:
        from jwt import PyJWKClient
        _jwks_client = PyJWKClient(_JWKS_URL)
    return _jwks_client


def require_user(request: Request, authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    """FastAPI dependency: require a valid Clerk session token.

    Returns the Clerk user id (the token's 'sub'), or None when auth is disabled
    or the path is public. Raises 401 when a token is required but missing or
    invalid.
    """
    if not CLERK_DOMAIN:
        return None  # auth disabled (local desktop sidecar)

    if request.method == "OPTIONS":
        return None
    path = request.url.path
    if path in _PUBLIC_EXACT or any(path.startswith(p) for p in _PUBLIC_PREFIXES):
        return None

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.split(" ", 1)[1]

    import jwt
    try:
        signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=_ISSUER,
            leeway=10,
            options={"verify_aud": False},
        )
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid session: {exc}")
    return claims.get("sub")
