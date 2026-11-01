"""Clerk session-token verification for the CNSTRUCT API.

Enabled only when CLERK_DOMAIN is set (the web server on Fly). When unset
(local dev), require_user is a no-op so the API runs open on localhost.
The engine is untouched; security is opt-in per env.

Fail-closed: a server deploy (Fly sets FLY_APP_NAME) refuses to boot if
CLERK_DOMAIN is missing, so a forgotten env var can never silently ship an open
API again.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import Depends, Header, HTTPException, Request

log = logging.getLogger("cnstruct.auth")

CLERK_DOMAIN = os.environ.get("CLERK_DOMAIN", "").strip()
_ISSUER = f"https://{CLERK_DOMAIN}" if CLERK_DOMAIN else ""
_JWKS_URL = f"https://{CLERK_DOMAIN}/.well-known/jwks.json" if CLERK_DOMAIN else ""

# True on the hosted server (Fly sets FLY_APP_NAME) or when explicitly flagged.
IS_SERVER = bool(os.environ.get("FLY_APP_NAME") or os.environ.get("CNSTRUCT_ENV") == "server")

# Clerk user ids that are always treated as Pro and may grant access to others
# (you + your boss). Comma-separated. Bootstrap admins without paying.
ADMIN_IDS = {i.strip() for i in os.environ.get("CNSTRUCT_ADMIN_IDS", "").split(",") if i.strip()}

# Admins may also be listed by email (case-insensitive) — the preferred path:
# it survives Clerk instance rebuilds and needs no opaque user-id lookup, so
# adding a teammate is just appending their email. Requires the Clerk session
# token to carry an 'email' claim (Dashboard -> Sessions -> customize session
# token). Falls back cleanly to id-based admin when the claim is absent.
ADMIN_EMAILS = {e.strip().lower() for e in os.environ.get("CNSTRUCT_ADMIN_EMAILS", "").split(",") if e.strip()}

if ADMIN_EMAILS:
    logging.getLogger(__name__).warning(
        "CNSTRUCT_ADMIN_EMAILS is ignored: admins are listed by Clerk user id in "
        "CNSTRUCT_ADMIN_IDS or by a public-metadata role.")

# Fail closed: never run a server with auth disabled.
if IS_SERVER and not CLERK_DOMAIN:
    raise RuntimeError(
        "CLERK_DOMAIN is required in server mode (refusing to start an open API). "
        "Set it as a Fly secret: fly secrets set CLERK_DOMAIN=<your>.clerk.accounts.dev"
    )

# Reachable without a session: health, read-only metadata, API docs. Matched by
# exact path or a real path-segment boundary (p + '/'), so a future sensitive
# route sharing one of these prefixes can never auto-exempt.
_PUBLIC_PREFIXES = ("/api/health", "/api/ready", "/api/templates", "/api/standard-table",
                    "/api/mascot", "/api/stripe",  # stripe webhook is signature-verified, not Clerk-authed
                    "/api/order-form",  # contractor order form; gated by the link token, not a session
                    "/api/model",  # AR share models; gated by the unguessable token — the
                                   # phone / Scene Viewer / Quick Look has no session to send
                    "/api/bend-figure")  # bar-bend chart figures; the same generic line art
                                         # for every user, no customer data, and loaded by an
                                         # <img> tag that cannot carry a bearer token
_PUBLIC_EXACT = {"/", "/docs", "/redoc", "/openapi.json"}


def _is_public(path: str) -> bool:
    if path in _PUBLIC_EXACT:
        return True
    return any(path == p or path.startswith(p + "/") for p in _PUBLIC_PREFIXES)


def _extract_email(claims: dict) -> Optional[str]:
    """Pull a normalized email from Clerk session-token claims, if present.

    Clerk's default session token does NOT include email; it appears only if the
    instance is configured to add it. We check the common claim names and
    normalize (lower/strip) so admin-by-email matching is stable.
    """
    for key in ("email", "email_address", "primary_email", "primary_email_address"):
        val = claims.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().lower()
    return None


_ADMIN_ROLES = {"admin", "owner"}

# Session-token claims that may carry an admin role. Both must be mapped from
# the user's PUBLIC metadata in the Clerk session template (Dashboard ->
# Sessions -> customize session token), e.g. {"metadata": "{{user.public_metadata}}"}.
# Public metadata can only be written from the Clerk dashboard / backend API.
# unsafe_metadata (user-writable from the browser) and top-level role/admin
# claims are never read.
_TRUSTED_ROLE_CLAIMS = ("public_metadata", "metadata")
_warned_unsafe_claim = False


def _extract_admin(claims: dict) -> bool:
    """True if the verified session token marks this user as an admin through
    admin-controlled public metadata (see _TRUSTED_ROLE_CLAIMS)."""
    global _warned_unsafe_claim
    if "unsafe_metadata" in claims and not _warned_unsafe_claim:
        _warned_unsafe_claim = True
        log.warning("Session token carries unsafe_metadata; it is ignored for authorization. "
                    "Map only user.public_metadata into the token.")
    for container_key in _TRUSTED_ROLE_CLAIMS:
        meta = claims.get(container_key)
        if isinstance(meta, dict):
            role = meta.get("role") or meta.get("Role")
            if isinstance(role, str) and role.strip().lower() in _ADMIN_ROLES:
                return True
            if meta.get("admin") is True:
                return True
    return False


_jwks_client = None


def _get_jwks_client():
    # Imported lazily so local dev (no CLERK_DOMAIN) never needs PyJWT.
    global _jwks_client
    if _jwks_client is None:
        from jwt import PyJWKClient
        _jwks_client = PyJWKClient(_JWKS_URL)
    return _jwks_client


def require_user(request: Request, authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    """FastAPI dependency: require a valid Clerk session token.

    Returns the Clerk user id (the token's non-empty 'sub'), or None when auth is
    disabled or the path is public. Raises 401 for a missing/invalid token, 503
    if the signing keys can't be fetched.
    """
    if not CLERK_DOMAIN:
        return None  # auth disabled (local dev)
    if request.method == "OPTIONS":
        return None
    if _is_public(request.url.path):
        return None

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.split(" ", 1)[1]

    import jwt
    try:
        signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
    except Exception as exc:
        # Distinguish a real transport failure (can't reach the JWKS endpoint —
        # our problem, 503) from a malformed token or an unresolvable key id
        # (the caller's problem, 401). Only a network/connection error is a 503;
        # everything else (bad JWT shape, missing/unknown kid) is a bad token.
        from urllib.error import URLError
        transport_errs = (URLError,)
        conn_err = getattr(jwt.exceptions, "PyJWKClientConnectionError", None)
        if conn_err is not None:
            transport_errs = transport_errs + (conn_err,)
        if isinstance(exc, transport_errs):
            log.warning("JWKS transport failure: %s", exc)
            raise HTTPException(status_code=503, detail="Auth temporarily unavailable")
        log.info("Token rejected (key resolution): %s", exc)
        raise HTTPException(status_code=401, detail="Invalid session")

    try:
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],  # pin RS256: rejects alg=none and HS256 confusion
            issuer=_ISSUER,
            leeway=10,
            options={"verify_aud": False},  # Clerk session tokens carry no aud
        )
    except Exception as exc:
        log.info("Token rejected: %s", exc)
        raise HTTPException(status_code=401, detail="Invalid session")

    sub = claims.get("sub")
    if not sub or not isinstance(sub, str):
        raise HTTPException(status_code=401, detail="Invalid session")
    # Stash the verified identity so downstream admin checks (gate, require_admin,
    # /api/me) can decide without re-decoding. Email / role appear only when the
    # Clerk session token includes them; id-based admin still works without them.
    request.state.clerk_user_id = sub
    request.state.clerk_email = _extract_email(claims)
    request.state.clerk_admin = _extract_admin(claims)
    return sub


def require_plan(plan: str = "pro"):
    """Dependency factory: require the caller's subscription plan, server-side.

    The plan is read from the database (the source of truth, written by Stripe),
    never from the client or a JWT claim the client could influence. This is the
    gate that a browser/devtools cannot bypass.

    Server (DB configured): raises 402 unless the verified user is on `plan`.
    Local/no-DB (desktop): allows, since the desktop tool is unmetered.
    """
    def _dep(user: Optional[str] = Depends(require_user)) -> Optional[str]:
        from api import db
        if not db.HAS_DB:
            return user  # desktop / local: no entitlement gating
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required")
        if db.get_plan(user) != plan:
            raise HTTPException(status_code=402, detail=f"This feature requires the {plan} plan.")
        return user

    return _dep


def is_admin(user_id: Optional[str], email: Optional[str] = None,
             role_admin: bool = False) -> bool:
    """Admin only for a verified Clerk user (non-empty id) that is either on
    the server-side allowlist (CNSTRUCT_ADMIN_IDS) or carries an admin role in
    admin-controlled public metadata (role_admin, computed by require_user from
    the verified token via _extract_admin -- never from request input).

    Email addresses are ignored: an email claim is not proof of a verified
    mailbox and depends on the session template. Admin also means the Pro plan
    (effective_plan), so this is a billing boundary as well.
    """
    if not user_id:
        return False
    return user_id in ADMIN_IDS or role_admin is True


def effective_plan(user_id: Optional[str], email: Optional[str] = None,
                   role_admin: bool = False) -> str:
    """The user's plan, with admins always Pro. DB is the source of truth."""
    if is_admin(user_id, email, role_admin):
        return "pro"
    if not user_id:
        return "free"
    from api import db
    return db.get_plan(user_id)


def require_admin(request: Request, user: Optional[str] = Depends(require_user)) -> Optional[str]:
    email = getattr(request.state, "clerk_email", None)
    role_admin = getattr(request.state, "clerk_admin", False)
    if not is_admin(user, email, role_admin):
        raise HTTPException(status_code=403, detail="Admin only")
    return user


# Paths that require an active Pro plan (everything that does real work).
_PRO_PREFIXES = ("/api/generate", "/api/diagram", "/api/export", "/api/assistant", "/api/history",
                 "/api/cut-plan")


def gate(request: Request, authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    """App-level policy: authenticate, then require Pro on the real-work paths.

    Public/metadata paths stay open; authenticated-but-free paths (e.g. /api/me)
    need only a valid session; the Pro paths need an active Pro plan (admins
    always pass). No-op locally (no CLERK_DOMAIN).
    """
    user = require_user(request, authorization)
    if user is None:
        return None  # public path or local/desktop (unmetered)
    path = request.url.path
    if any(path == p or path.startswith(p) for p in _PRO_PREFIXES):
        email = getattr(request.state, "clerk_email", None)
        role_admin = getattr(request.state, "clerk_admin", False)
        if effective_plan(user, email, role_admin) != "pro":
            raise HTTPException(status_code=402, detail="This feature requires the Pro plan.")
    return user
