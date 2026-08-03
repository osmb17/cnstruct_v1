"""
Rate-limit bucket classification (api/main.py).

Diagram traffic redraws live as users type, so it gets its own budget:
a diagram burst must never starve the bucket that form loads, generates,
and AR share mints live on (field failure, 2026-08-03 — surfaced as
Safari's bare "Load failed" because the 429 also lacked CORS headers;
CORS is now the outermost middleware so limiter responses carry it).
"""
from __future__ import annotations

import pathlib
import sys

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from api.main import _RL_DEFAULT, _RL_HEAVY, _RL_MEDIUM, _rl_bucket  # noqa: E402


def test_diagram_paths_get_their_own_bucket():
    assert _rl_bucket("/api/diagram") == ("med",) + _RL_MEDIUM
    assert _rl_bucket("/api/order-form/tok_123/diagram") == ("med",) + _RL_MEDIUM


def test_engine_and_public_paths_stay_heavy():
    for p in ("/api/generate", "/api/export/pdf", "/api/order-form/tok_123",
              "/api/share/model", "/api/cut-plan/tags"):
        assert _rl_bucket(p) == ("heavy",) + _RL_HEAVY, p


def test_everything_else_is_default():
    for p in ("/api/model/abc.glb", "/api/templates", "/api/history"):
        assert _rl_bucket(p) == ("std",) + _RL_DEFAULT, p


def test_cors_is_outermost_middleware():
    """The 429 (and any middleware-generated response) must pass through
    CORSMiddleware, so CORS has to be the LAST middleware registered —
    Starlette builds outermost-first from the end of the add order."""
    from fastapi.middleware.cors import CORSMiddleware
    from api.main import app
    assert app.user_middleware[0].cls is CORSMiddleware
