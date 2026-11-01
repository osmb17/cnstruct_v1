"""
Clerk authorization hardening: who is an admin, and what a token can claim.

Admin (which also means the Pro plan, /api/admin/grant|revoke and /api/bids) is
granted only to a verified Clerk user that is either
  * listed by user id in CNSTRUCT_ADMIN_IDS (server-side), or
  * carries role admin/owner (or admin: true) in the admin-controlled
    public metadata the session template maps into the token
    (`public_metadata` or `metadata`).

Never from: unsafe_metadata (user-writable in Clerk), a top-level role/admin
claim, org_role, an email claim / CNSTRUCT_ADMIN_EMAILS, or anything the
browser sends in headers, query or body.

The end-to-end tests sign real RS256 session tokens with a throwaway key and
run them through the real require_user / gate / require_admin path. No network,
no Clerk, no database.
"""
from __future__ import annotations

import ast
import json
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")
jwt = pytest.importorskip("jwt", reason="PyJWT not installed")
pytest.importorskip("cryptography", reason="cryptography not installed")

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import auth, db, history, main  # noqa: E402

DOMAIN = "test-instance.clerk.accounts.dev"
ISSUER = f"https://{DOMAIN}"
ALLOWLISTED = "user_allowlisted_admin"
PAID = "user_paid"
PAID_B = "user_paid_b"
TEMPLATE = "Straight Headwall"
JOB = {"Project": "Synthetic Authz Job", "Job #": "T-300", "Detailer": "QA"}


# ── unit: _extract_admin / is_admin / effective_plan ──────────────────────────

@pytest.mark.parametrize("claims", [
    {"public_metadata": {"role": "admin"}},
    {"public_metadata": {"role": "Owner"}},
    {"metadata": {"role": "admin"}},
    {"metadata": {"Role": " ADMIN "}},
    {"metadata": {"admin": True}},
])
def test_public_metadata_role_grants_admin(claims):
    assert auth._extract_admin(claims) is True


@pytest.mark.parametrize("claims", [
    {},
    {"unsafe_metadata": {"role": "admin"}},
    {"unsafe_metadata": {"admin": True}},
    {"role": "admin"},
    {"admin": True},
    {"org_role": "org:admin"},
    {"org_role": "admin"},
    {"metadata": {"role": "detailer"}},
    {"metadata": {"role": "administrator"}},
    {"metadata": {"admin": "true"}},
    {"metadata": {"admin": 1}},
    {"metadata": {"role": ["admin"]}},
    {"metadata": "admin"},
    {"metadata": None},
    {"public_metadata": ["admin"]},
    {"unsafe_metadata": {"role": "admin"}, "metadata": {"role": "detailer"}},
])
def test_untrusted_or_non_admin_claims_do_not_grant_admin(claims):
    assert auth._extract_admin(claims) is False


def test_is_admin_rules(monkeypatch):
    monkeypatch.setattr(auth, "ADMIN_IDS", {ALLOWLISTED})
    monkeypatch.setattr(auth, "ADMIN_EMAILS", {"boss@example.com"})
    assert auth.is_admin(ALLOWLISTED) is True
    assert auth.is_admin("user_x", role_admin=True) is True
    # Email never grants, even when it is on the (deprecated) email list.
    assert auth.is_admin("user_x", "boss@example.com") is False
    # No verified user id is never admin, whatever else is claimed.
    assert auth.is_admin(None, "boss@example.com", True) is False
    assert auth.is_admin("", None, True) is False
    # role_admin must be exactly True (no truthy strings).
    assert auth.is_admin("user_x", role_admin="yes") is False


def test_effective_plan_admin_is_pro_others_from_db(monkeypatch):
    monkeypatch.setattr(auth, "ADMIN_IDS", {ALLOWLISTED})
    monkeypatch.setattr(db, "get_plan", lambda uid: {PAID: "pro"}.get(uid, "free"))
    assert auth.effective_plan(ALLOWLISTED) == "pro"
    assert auth.effective_plan("user_x", role_admin=True) == "pro"
    assert auth.effective_plan(PAID) == "pro"
    assert auth.effective_plan("user_x", "boss@example.com") == "free"
    assert auth.effective_plan(None) == "free"


def test_server_refuses_to_start_without_a_scoped_store():
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        main._require_scoped_store_on_server(True, False)
    main._require_scoped_store_on_server(True, True)
    main._require_scoped_store_on_server(False, False)


# ── end to end: real RS256 tokens through require_user / gate ─────────────────

def _rsa():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


_SIGNING = _rsa()
_ATTACKER = _rsa()


class _FakeJwks:
    """Stands in for PyJWKClient: resolves every well-formed token to our key."""

    def get_signing_key_from_jwt(self, token):
        jwt.get_unverified_header(token)  # malformed tokens fail here, like the real client

        class _K:
            key = _SIGNING.public_key()
        return _K()


def _token(sub=PAID, *, key=_SIGNING, alg="RS256", iss=ISSUER, exp_in=300, **claims):
    now = int(time.time())
    body = {"iat": now, "nbf": now, "exp": now + exp_in, "iss": iss, "sid": "sess_test", **claims}
    if sub is not None:
        body["sub"] = sub
    return jwt.encode(body, key, algorithm=alg, headers={"kid": "test-kid"})


def _h(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def clerk(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "CLERK_DOMAIN", DOMAIN)
    monkeypatch.setattr(auth, "_ISSUER", ISSUER)
    monkeypatch.setattr(auth, "_get_jwks_client", lambda: _FakeJwks())
    monkeypatch.setattr(auth, "ADMIN_IDS", {ALLOWLISTED})
    monkeypatch.setattr(auth, "ADMIN_EMAILS", {"boss@example.com"})
    monkeypatch.setattr(db, "get_plan", lambda uid: {PAID: "pro", PAID_B: "pro"}.get(uid, "free"))
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _me(client, token, **kw):
    headers = {**_h(token), **kw.pop("headers", {})}
    r = client.get("/api/me", headers=headers, **kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_public_metadata_role_is_admin_end_to_end(clerk):
    for claims in ({"metadata": {"role": "admin"}}, {"public_metadata": {"role": "owner"}}):
        me = _me(clerk, _token("user_role_admin", **claims))
        assert me["is_admin"] is True and me["plan"] == "pro"


def test_allowlisted_id_is_admin_end_to_end(clerk):
    me = _me(clerk, _token(ALLOWLISTED))
    assert me["is_admin"] is True and me["plan"] == "pro"


@pytest.mark.parametrize("claims", [
    {"unsafe_metadata": {"role": "admin"}},
    {"unsafe_metadata": {"admin": True}},
    {"role": "admin"},
    {"admin": True},
    {"org_role": "org:admin"},
    {"email": "boss@example.com"},
    {"primary_email_address": "boss@example.com"},
    {"metadata": {"role": "detailer"}},
])
def test_user_editable_or_forged_claims_get_nothing(clerk, claims):
    tok = _token("user_attacker", **claims)
    me = _me(clerk, tok)
    assert me["is_admin"] is False and me["plan"] == "free"
    grant = clerk.post("/api/admin/grant", json={"user_id": "user_attacker"}, headers=_h(tok))
    assert grant.status_code == 403
    assert clerk.get("/api/bids/opportunities", headers=_h(tok)).status_code == 403
    gen = clerk.post("/api/generate", json={"template": TEMPLATE, "inputs": {}}, headers=_h(tok))
    assert gen.status_code == 402


def test_browser_supplied_admin_flags_are_ignored(clerk):
    tok = _token("user_attacker")
    headers = {**_h(tok), "X-Admin": "true", "X-Role": "admin", "X-Clerk-User-Id": ALLOWLISTED,
               "X-User-Id": ALLOWLISTED, "X-Plan": "pro"}
    me = _me(clerk, tok, headers=headers, params={"admin": "true", "role": "admin", "user_id": ALLOWLISTED})
    assert me["user_id"] == "user_attacker" and me["is_admin"] is False and me["plan"] == "free"
    grant = clerk.post("/api/admin/grant?admin=true",
                       json={"user_id": "user_attacker", "plan": "pro", "admin": True, "role": "admin"},
                       headers=headers)
    assert grant.status_code == 403


def _hs256_with_public_key():
    pem = _SIGNING.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    try:
        return _token(ALLOWLISTED, key=pem, alg="HS256", metadata={"role": "admin"})
    except Exception:  # PyJWT refuses a PEM as an HMAC secret: the attack can't even be built
        return None


def _alg_none():
    now = int(time.time())
    return jwt.encode({"sub": ALLOWLISTED, "iss": ISSUER, "iat": now, "exp": now + 300,
                       "metadata": {"role": "admin"}}, None, algorithm="none")


@pytest.mark.parametrize("make", [
    lambda: _token(ALLOWLISTED, key=_ATTACKER, metadata={"role": "admin"}),   # wrong key
    _alg_none,                                                                 # alg none
    _hs256_with_public_key,                                                    # alg confusion
    lambda: _token(ALLOWLISTED, iss="https://evil.clerk.accounts.dev"),       # wrong issuer
    lambda: _token(ALLOWLISTED, exp_in=-3600),                                # expired
    lambda: _token(None, metadata={"role": "admin"}),                          # no sub
    lambda: _token("", metadata={"role": "admin"}),                            # empty sub
    lambda: "not.a.jwt",
    lambda: "garbage",
], ids=["attacker-key", "alg-none", "hs256-public-key", "wrong-issuer", "expired",
        "no-sub", "empty-sub", "bad-segments", "garbage"])
def test_forged_tokens_are_rejected(clerk, make):
    tok = make()
    if tok is None:
        pytest.skip("PyJWT refuses to build an HS256 token keyed with a public key")
    assert clerk.get("/api/me", headers=_h(tok)).status_code == 401
    assert clerk.post("/api/admin/grant", json={"user_id": "x"}, headers=_h(tok)).status_code == 401
    assert clerk.post("/api/generate", json={"template": TEMPLATE, "inputs": {}},
                      headers=_h(tok)).status_code == 401


@pytest.mark.parametrize("method,path", [
    ("get", "/api/me"), ("get", "/api/history"), ("post", "/api/generate"),
    ("post", "/api/admin/grant"), ("get", "/api/bids/opportunities"),
    ("get", "/api/classic/evidence/anything"),
])
def test_missing_or_non_bearer_token_is_401(clerk, method, path):
    assert getattr(clerk, method)(path).status_code == 401
    assert getattr(clerk, method)(path, headers={"Authorization": "Basic abc"}).status_code == 401


def _generate(client, tok):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": {}}, headers=_h(tok))
    assert r.status_code == 200, r.text
    return r.json()


def test_paid_user_keeps_the_normal_workflow(clerk):
    tok = _token(PAID)
    me = _me(clerk, tok)
    assert me == {"user_id": PAID, "email": None, "plan": "pro", "is_admin": False}
    run = _generate(clerk, tok)
    assert run["bars"] and run["mark_count"] > 0
    body = {"template": TEMPLATE, "inputs": {}, "job_info": JOB, "mark_count": run["mark_count"],
            "total_bars": run["total_bars"], "total_weight_lb": run["total_weight_lb"],
            "source_run_id": run["source_run_id"]}
    saved = clerk.post("/api/history", json=body, headers=_h(tok))
    assert saved.status_code == 200, saved.text
    assert clerk.get("/api/history", headers=_h(tok)).status_code == 200
    # A paid non-admin is still not an admin.
    assert clerk.post("/api/admin/grant", json={"user_id": PAID}, headers=_h(tok)).status_code == 403


def test_classic_evidence_is_owner_scoped(clerk):
    tok_a, tok_b = _token(PAID), _token(PAID_B)
    evidence_id = _generate(clerk, tok_a)["source_run_id"]
    mine = clerk.get(f"/api/classic/evidence/{evidence_id}", headers=_h(tok_a))
    assert mine.status_code == 200 and mine.json()["id"] == evidence_id
    theirs = clerk.get(f"/api/classic/evidence/{evidence_id}", headers=_h(tok_b))
    assert theirs.status_code == 404
    # Neither an admin role nor an allowlisted id reads someone else's evidence.
    for tok in (_token("user_role_admin", metadata={"role": "admin"}), _token(ALLOWLISTED)):
        assert clerk.get(f"/api/classic/evidence/{evidence_id}", headers=_h(tok)).status_code == 404


def test_approved_structure_cannot_be_deleted_even_by_admins(clerk):
    owner = _token(PAID)
    run = _generate(clerk, owner)
    base = {"template": TEMPLATE, "inputs": {}, "job_info": JOB, "mark_count": run["mark_count"],
            "total_bars": run["total_bars"], "total_weight_lb": run["total_weight_lb"],
            "source_run_id": run["source_run_id"]}
    rid = clerk.post("/api/history", json=base, headers=_h(owner)).json()["id"]
    approve = {**base, "bars": run["bars"], "edited_by": "QA",
               "source_input_revision": run["source_input_revision"], "run_id": rid}
    r = clerk.post("/api/history/approve", json=approve, headers=_h(owner))
    assert r.status_code == 200, r.text
    for tok in (owner,
                _token("user_role_admin", metadata={"role": "admin"}),
                _token(ALLOWLISTED)):
        assert clerk.delete(f"/api/history/{rid}", headers=_h(tok)).status_code == 409
    # A self-promoted "admin" is a free user: stopped at the Pro gate before the guard.
    forged = _token("user_attacker", unsafe_metadata={"role": "admin"})
    assert clerk.delete(f"/api/history/{rid}", headers=_h(forged)).status_code == 402
    assert clerk.get(f"/api/history/{rid}", headers=_h(owner)).json()["approved"]["status"] == "current"
    # A draft still deletes normally.
    other_job = {**base, "job_info": {**JOB, "Job #": "T-301"}}
    draft = clerk.post("/api/history", json=other_job, headers=_h(owner)).json()["id"]
    assert draft != rid
    assert clerk.delete(f"/api/history/{draft}", headers=_h(owner)).status_code == 200


# ── static: every per-user Postgres query is scoped by clerk_user_id ─────────

_USER_TABLES = ("runs", "reviews", "orders", "order_files", "order_links", "subscriptions")


def _sql_strings(node):
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            yield sub.value
        elif isinstance(sub, ast.JoinedStr):
            yield "".join(v.value for v in sub.values if isinstance(v, ast.Constant))


def test_user_scoped_db_functions_filter_by_clerk_user_id():
    src = Path(db.__file__).read_text()
    tree = ast.parse(src)
    checked = 0
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        if "user_id" not in {a.arg for a in fn.args.args}:
            continue
        for sql in _sql_strings(fn):
            upper = sql.upper()
            if not any(k in upper for k in ("SELECT ", "UPDATE ", "DELETE ", "INSERT ")):
                continue
            words = set(sql.replace("(", " ").replace(",", " ").split())
            if not words & set(_USER_TABLES):
                continue
            checked += 1
            assert "clerk_user_id" in sql, f"{fn.name}: unscoped query {sql.strip()[:120]!r}"
    assert checked >= 20, checked  # the scan actually found the queries
