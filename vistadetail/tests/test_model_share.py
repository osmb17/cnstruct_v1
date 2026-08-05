"""
Tests for the AR share-link flow (api/main.py).

POST /api/share/model mints an unguessable token and stashes the GLB in a
TTL'd file cache; GET /api/model/{token}.glb serves it publicly (Scene
Viewer / Quick Look can't send auth headers, so the token IS the gate).
"""
from __future__ import annotations

import os
import pathlib
import sys
import time

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")
pytest.importorskip("httpx", reason="TestClient needs httpx")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import api.main as api_main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

BC_REQ = {
    "template": "Box Culvert",
    "inputs": {"span_ft": "8", "height_ft": "6", "barrel_length_ft": "20",
               "max_earth_cover_ft": "10"},
    "call_ai": False,
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_main, "_MODEL_CACHE_DIR", str(tmp_path / "models"))
    return TestClient(api_main.app)


def test_share_then_get_roundtrip(client):
    r = client.post("/api/share/model", json=BC_REQ)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["template"] == "Box Culvert"
    assert body["glb_path"] == f"/api/model/{body['token']}.glb"
    assert body["expires_in"] > 0

    g = client.get(body["glb_path"])
    assert g.status_code == 200
    assert g.headers["content-type"] == "model/gltf-binary"
    assert g.content[:4] == b"glTF"          # valid GLB magic

    # The AR page probes liveness with HEAD (FastAPI doesn't auto-HEAD).
    assert client.head(body["glb_path"]).status_code == 200
    assert client.head("/api/model/AAAAAAAAAAAAAAAA.glb").status_code == 404

    # Same bytes the direct export produces (single source of truth).
    e = client.post("/api/export/glb", json=BC_REQ)
    assert e.status_code == 200
    assert g.content == e.content


def test_cold_cache_without_recipe_404s(client):
    """No DB locally: once the disk cache goes stale the link is dead (and
    the 404 says how to get a fresh one)."""
    token = client.post("/api/share/model", json=BC_REQ).json()["token"]
    path = os.path.join(api_main._MODEL_CACHE_DIR, f"{token}.glb")
    old = time.time() - api_main._MODEL_CACHE_TTL_S - 60
    os.utime(path, (old, old))
    r = client.get(f"/api/model/{token}.glb")
    assert r.status_code == 404
    assert "expired" in r.json()["detail"].lower()
    # ...and the next mint prunes the stale file off disk.
    client.post("/api/share/model", json=BC_REQ)
    assert not os.path.exists(path)


def test_recipe_rebuilds_after_cache_wipe(client, monkeypatch):
    """The deploy-survival property (field failure 2026-08-04): with the
    recipe persisted, wiping the disk cache — what a deploy does — must NOT
    kill the link; the GET rebuilds identical bytes from (template, inputs).
    """
    import api.db as db
    store: dict = {}
    monkeypatch.setattr(db, "HAS_DB", True)
    monkeypatch.setattr(db, "save_model_share",
                        lambda tok, tpl, inp, ttl: store.update({tok: (tpl, inp)}))
    monkeypatch.setattr(db, "get_model_share",
                        lambda tok, ttl: store.get(tok))

    body = client.post("/api/share/model", json=BC_REQ).json()
    token = body["token"]
    assert body["expires_in"] == api_main._MODEL_SHARE_TTL_S   # days, not 1h
    first = client.get(body["glb_path"]).content

    # simulate a deploy: the whole cache directory disappears
    import shutil
    shutil.rmtree(api_main._MODEL_CACHE_DIR)
    assert client.head(body["glb_path"]).status_code == 200    # probe: no engine
    r = client.get(body["glb_path"])
    assert r.status_code == 200 and r.content == first         # rebuilt
    assert os.path.exists(os.path.join(api_main._MODEL_CACHE_DIR,
                                       f"{token}.glb"))        # re-cached

    # a recipe past its TTL (store miss) is a clean 404
    store.clear()
    shutil.rmtree(api_main._MODEL_CACHE_DIR)
    assert client.get(body["glb_path"]).status_code == 404


def test_model_get_is_public_but_minting_is_not():
    """Prod gate: the phone (Scene Viewer / Quick Look) has no Clerk session,
    so GET /api/model/* must be public — the token is the gate. Minting a
    share stays session-authed."""
    from api.auth import _is_public
    assert _is_public("/api/model/abc123DEF456.glb")
    assert not _is_public("/api/share/model")
    assert not _is_public("/api/modelx")          # segment boundary respected


def test_bogus_tokens_404_without_touching_disk(client):
    # Traversal-shaped and malformed tokens must die at the regex, not open().
    for token in ("shorttok", "..%2F..%2Fetc%2Fpasswd", "a" * 65,
                  "has.dots.glb", "AAAAAAAAAAAAAAAA!"):
        assert client.get(f"/api/model/{token}.glb").status_code == 404


def test_unsupported_template_shares_nothing(client, tmp_path):
    # Unknown template name: 404 from template resolution.
    r = client.post("/api/share/model",
                    json={"template": "Sound Wall", "inputs": {}})
    assert r.status_code == 404
    # Registered template without a 3D layout: 400 from the 3D gate.
    r = client.post("/api/share/model",
                    json={"template": "Circular Cage", "inputs": {}})
    assert r.status_code in (400, 422)
    models = tmp_path / "models"
    assert not models.exists() or os.listdir(models) == []
