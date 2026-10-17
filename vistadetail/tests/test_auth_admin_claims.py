"""Classic admin = server-side allowlist of verified Clerk user ids only.

Admin also implies the Pro plan, so this is both an authorization and a
billing boundary. Token role claims (including user-writable unsafe_metadata)
and email addresses never grant it.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api import auth  # noqa: E402


@pytest.fixture(autouse=True)
def _allowlist(monkeypatch):
    monkeypatch.setattr(auth, "ADMIN_IDS", {"user_admin"})
    monkeypatch.setattr(auth, "ADMIN_EMAILS", {"boss@vista.test"})


def test_allowlisted_user_id_is_admin_and_pro():
    assert auth.is_admin("user_admin") is True
    assert auth.effective_plan("user_admin") == "pro"


@pytest.mark.parametrize("claims", [
    {"unsafe_metadata": {"role": "admin"}}, {"unsafe_metadata": {"admin": True}},
    {"public_metadata": {"role": "admin"}}, {"metadata": {"role": "owner"}},
    {"role": "admin"}, {"admin": True},
])
def test_role_claims_never_grant_admin(claims):
    role_admin = auth._extract_admin(claims)
    assert auth.is_admin("user_x", None, role_admin) is False


def test_email_never_grants_admin():
    assert auth.is_admin("user_x", "boss@vista.test", False) is False
    assert auth.is_admin(None, "boss@vista.test", True) is False


def test_non_admin_plan_comes_from_the_database(monkeypatch):
    from api import db
    monkeypatch.setattr(db, "get_plan", lambda uid: "free")
    assert auth.effective_plan("user_x", "boss@vista.test", True) == "free"
