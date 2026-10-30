"""Classic no longer signs PRO job URLs.

It used to hand any signed-in user a signature for ANY PRO job id, because
Classic has no view of PRO job ownership. PRO now mints its own owner-checked,
read-only links; this route stays only so older web builds fall back cleanly.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import main  # noqa: E402


def test_job_token_never_signs(monkeypatch):
    from api import pro_signing
    monkeypatch.setattr(pro_signing, "SIGNING_SECRET", "configured-secret")
    with TestClient(main.app) as c:
        r = c.get("/api/pro/job-token/CN_20261015_000000_someone_elses_job")
    assert r.status_code == 200
    body = r.json()
    assert body["enabled"] is False and body.get("retired") is True
    assert "sig" not in body and "query" not in body
