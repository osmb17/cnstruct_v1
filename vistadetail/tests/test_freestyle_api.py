"""Barlist Inputter persistence API (api/freestyle.py), on the SQLite store."""
from __future__ import annotations

import copy
import json
import sqlite3

import pytest
from fastapi import HTTPException, Request     # module level: the fake dependency's annotation must resolve

URL = "/api/freestyle/jobs"
DOC = {
    "job": {"job_name": "Test Creek Headwall", "customer": "Synthetic Builders", "job_number": "T-3151"},
    "bars": [{"mark": "A1", "size": "#5", "qty": 12, "length": "8'-9\""},
             {"mark": "B1", "size": "#4", "qty": 4, "note": "café ½\""}],
    "settings": {"nested": [1, 2.5, None, True]},
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api import auth, db, freestyle
    monkeypatch.setenv("CNSTRUCT_FREESTYLE_DB", str(tmp_path / "freestyle.db"))
    monkeypatch.setattr(db, "HAS_DB", False)
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
    app = FastAPI()
    app.include_router(freestyle.router)
    return TestClient(app)


def _create(c, doc=DOC):
    r = c.post(URL, json={"doc": doc})
    assert r.status_code == 201, r.text
    return r.json()


def _tables(tmp_path):
    path = tmp_path / "freestyle.db"
    if not path.exists():
        return 0, 0
    conn = sqlite3.connect(str(path))
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        return tuple(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if t in names else 0
                     for t in ("freestyle_jobs", "freestyle_revisions"))
    finally:
        conn.close()


# -- create / list / get ---------------------------------------------------------------

def test_create_list_get_round_trip(client):
    assert client.get(URL).json() == {"jobs": []}
    job = _create(client)
    assert job["id"].startswith("fs_") and len(job["id"]) == 19
    assert (job["status"], job["version"], job["updated_by"]) == ("draft", 1, "local")
    assert job["doc"] == DOC and job["revisions"] == []
    assert job["created_at"] == job["updated_at"] and job["created_at"].endswith("+00:00")
    assert client.get(f"{URL}/{job['id']}").json() == job
    assert client.get(URL).json() == {"jobs": [{
        "id": job["id"], "title": "Test Creek Headwall", "customer": "Synthetic Builders", "job_number": "T-3151",
        "status": "draft", "version": 1, "updated_at": job["updated_at"], "updated_by": "local", "bars": 2}]}


def test_labels_are_denormalised_and_never_fail(client):
    job = _create(client, {"job": {"job_name": "  Culvert 4  ", "customer": None, "job_number": 3151}, "bars": []})
    assert (job["title"], job["customer"], job["job_number"]) == ("Culvert 4", "", "3151")
    bare = _create(client, {"job": {"job_name": ["x"], "customer": {"a": 1}}, "bars": []})
    assert (bare["title"], bare["customer"], bare["job_number"]) == ("", "", "")
    # a save re-reads them from the new doc
    doc = {"job": {"job_name": "Renamed", "customer": "Vista"}, "bars": []}
    saved = client.put(f"{URL}/{bare['id']}", json={"doc": doc, "expected_version": 1}).json()
    assert (saved["title"], saved["customer"]) == ("Renamed", "Vista")


def test_list_is_newest_updated_first(client, monkeypatch):
    from api import freestyle
    stamps = iter(f"2026-11-18T10:00:0{i}.000000+00:00" for i in range(9))
    monkeypatch.setattr(freestyle, "_now", lambda: next(stamps))
    a, b = _create(client), _create(client)
    assert [j["id"] for j in client.get(URL).json()["jobs"]] == [b["id"], a["id"]]
    client.put(f"{URL}/{a['id']}", json={"doc": DOC, "expected_version": 1})
    assert [j["id"] for j in client.get(URL).json()["jobs"]] == [a["id"], b["id"]]


@pytest.mark.parametrize("doc,needle", [
    ({"job": {}}, "bars"),
    ({"job": {}, "bars": {}}, "bars"),
    ({"bars": []}, "job"),
    ({"job": "x", "bars": []}, "job"),
    ([1, 2], "object"),
    ("text", "object"),
    (None, "object"),
    ({"job": {}, "bars": [{}] * 2001}, "2000"),
    ({"job": {}, "bars": [], "pad": "x" * 1_000_000}, "1000000"),
    ({"job": {}, "bars": [], "pad": "é" * 500_000}, "1000000"),      # counted in UTF-8 bytes
])
def test_invalid_docs_are_422(client, tmp_path, doc, needle):
    r = client.post(URL, json={"doc": doc})
    assert r.status_code == 422 and needle in r.json()["detail"]
    job = _create(client)
    r = client.put(f"{URL}/{job['id']}", json={"doc": doc, "expected_version": 1})
    assert r.status_code == 422 and needle in r.json()["detail"]
    assert client.get(f"{URL}/{job['id']}").json() == job
    assert _tables(tmp_path) == (1, 0)


def test_limits_are_inclusive(client):
    assert _create(client, {"job": {}, "bars": [{}] * 2000})["doc"]["bars"] == [{}] * 2000
    pad = "x" * (1_000_000 - len('{"job":{},"bars":[],"pad":""}'))
    assert _create(client, {"job": {}, "bars": [], "pad": pad})["doc"]["pad"] == pad


def test_non_finite_numbers_are_rejected(client):
    r = client.post(URL, content='{"doc": {"job": {}, "bars": [NaN]}}', headers={"content-type": "application/json"})
    assert r.status_code == 422


# -- save ------------------------------------------------------------------------------

def test_put_bumps_version_and_stale_version_is_409(client):
    job = _create(client)
    doc = copy.deepcopy(DOC)
    doc["bars"].append({"mark": "C1"})
    r = client.put(f"{URL}/{job['id']}", json={"doc": doc, "expected_version": 1, "status": "review"})
    assert r.status_code == 200
    saved = r.json()
    assert (saved["version"], saved["status"], saved["doc"]) == (2, "review", doc)
    assert saved["created_at"] == job["created_at"] and saved["updated_at"] >= job["updated_at"]
    # status is kept when the body does not name one
    assert client.put(f"{URL}/{job['id']}", json={"doc": doc, "expected_version": 2}).json()["status"] == "review"

    stale = client.put(f"{URL}/{job['id']}", json={"doc": DOC, "expected_version": 1})
    assert stale.status_code == 409
    assert stale.json()["detail"] == "This job was changed elsewhere. Reload it before saving."
    now = client.get(f"{URL}/{job['id']}").json()
    assert (now["version"], now["doc"]) == (3, doc)


def test_put_cannot_approve(client):
    job = _create(client)
    for status in ("approved", "exported", ""):
        r = client.put(f"{URL}/{job['id']}", json={"doc": DOC, "expected_version": 1, "status": status})
        assert r.status_code == 422, status
    assert client.get(f"{URL}/{job['id']}").json()["status"] == "draft"


# -- revisions -------------------------------------------------------------------------

def test_approve_snapshots_and_a_later_edit_reopens_the_job(client):
    job = _create(client)
    url = f"{URL}/{job['id']}"
    r = client.post(f"{url}/revisions", json={"kind": "approved", "expected_version": 1})
    assert r.status_code == 200
    approved = r.json()
    assert (approved["status"], approved["version"], approved["doc"]) == ("approved", 2, DOC)
    assert approved["revisions"] == [{"rev": 1, "kind": "approved", "status": "approved",
                                      "created_at": approved["updated_at"], "created_by": "local", "note": ""}]
    snap = client.get(f"{url}/revisions/1")
    original = snap.content
    assert snap.json() == {"job_id": job["id"], "rev": 1, "kind": "approved", "status": "approved",
                           "created_at": approved["updated_at"], "created_by": "local", "note": "", "doc": DOC}

    # the same doc saved again stays approved
    same = client.put(url, json={"doc": DOC, "expected_version": 2}).json()
    assert (same["status"], same["version"]) == ("approved", 3)

    changed = copy.deepcopy(DOC)
    changed["bars"][0]["qty"] = 13
    edited = client.put(url, json={"doc": changed, "expected_version": 3}).json()
    assert (edited["status"], edited["version"], edited["doc"]) == ("draft", 4, changed)
    assert [r["rev"] for r in edited["revisions"]] == [1]
    assert client.get(f"{url}/revisions/1").content == original           # byte-for-byte
    assert client.get(f"{url}/revisions/1").json()["doc"] == DOC


def test_changed_doc_on_an_approved_job_is_draft_even_if_review_is_asked(client):
    job = _create(client)
    url = f"{URL}/{job['id']}"
    client.post(f"{url}/revisions", json={"kind": "approved", "expected_version": 1})
    changed = dict(DOC, bars=[])
    assert client.put(url, json={"doc": changed, "expected_version": 2, "status": "review"}).json()["status"] == "draft"


def test_exported_revision_leaves_status_and_version(client):
    job = _create(client)
    url = f"{URL}/{job['id']}"
    client.put(url, json={"doc": DOC, "expected_version": 1, "status": "review"})
    out = client.post(f"{url}/revisions", json={"kind": "exported", "expected_version": 2}).json()
    assert (out["status"], out["version"]) == ("review", 2)
    assert out["revisions"] == [{"rev": 1, "kind": "exported", "status": "review",
                                 "created_at": out["revisions"][0]["created_at"], "created_by": "local", "note": ""}]


def test_revisions_are_numbered_listed_newest_first_and_carry_no_docs(client):
    job = _create(client)
    url = f"{URL}/{job['id']}"
    client.post(f"{url}/revisions", json={"kind": "exported", "expected_version": 1})
    client.post(f"{url}/revisions", json={"kind": "approved", "expected_version": 1})
    doc2 = dict(DOC, bars=[{"mark": "Z"}])
    client.put(url, json={"doc": doc2, "expected_version": 2})
    out = client.post(f"{url}/revisions", json={"kind": "exported", "expected_version": 3}).json()
    assert [(r["rev"], r["kind"], r["status"]) for r in out["revisions"]] == [
        (3, "exported", "draft"), (2, "approved", "approved"), (1, "exported", "draft")]
    assert all("doc" not in r for r in out["revisions"])
    assert client.get(f"{url}/revisions/3").json()["doc"] == doc2
    assert client.get(f"{url}/revisions/2").json()["doc"] == DOC
    assert client.get(f"{url}/revisions/4").status_code == 404


def test_revision_conflicts_and_bad_kinds(client, tmp_path):
    job = _create(client)
    url = f"{URL}/{job['id']}/revisions"
    for kind in ("approved", "exported"):
        r = client.post(url, json={"kind": kind, "expected_version": 7})
        assert r.status_code == 409 and "Reload" in r.json()["detail"]
    assert client.post(url, json={"kind": "draft", "expected_version": 1}).status_code == 422
    assert client.post(url, json={"expected_version": 1}).status_code == 422
    assert _tables(tmp_path) == (1, 0)
    assert client.get(f"{URL}/{job['id']}").json() == job


# -- delete / ids ----------------------------------------------------------------------

def test_delete_removes_job_and_revisions(client, tmp_path):
    job, other = _create(client), _create(client)
    url = f"{URL}/{job['id']}"
    client.post(f"{url}/revisions", json={"kind": "approved", "expected_version": 1})
    client.post(f"{URL}/{other['id']}/revisions", json={"kind": "exported", "expected_version": 1})
    assert _tables(tmp_path) == (2, 2)
    assert client.delete(url).json() == {"deleted": True}
    assert _tables(tmp_path) == (1, 1)
    assert client.get(url).status_code == 404
    assert client.get(f"{url}/revisions/1").status_code == 404
    assert client.delete(url).status_code == 404
    assert [j["id"] for j in client.get(URL).json()["jobs"]] == [other["id"]]


@pytest.mark.parametrize("bad", ["fs_0000000000000000", "fs_123", "fs_ABCDEF0123456789", "fs_0123456789abcdeg",
                                 "xx_0123456789abcdef", "fs_0123456789abcdef0", "1 OR 1=1"])
def test_unknown_or_malformed_ids_are_404(client, bad):
    _create(client)
    body = {"doc": DOC, "expected_version": 1}
    assert client.get(f"{URL}/{bad}").status_code == 404
    assert client.put(f"{URL}/{bad}", json=body).status_code == 404
    assert client.post(f"{URL}/{bad}/revisions", json={"kind": "approved", "expected_version": 1}).status_code == 404
    assert client.get(f"{URL}/{bad}/revisions/1").status_code == 404
    assert client.delete(f"{URL}/{bad}").status_code == 404
    assert len(client.get(URL).json()["jobs"]) == 1


# -- authorization ---------------------------------------------------------------------

def _server_mode(monkeypatch, auth, user, admin):
    monkeypatch.setattr(auth, "CLERK_DOMAIN", "example.clerk.accounts.dev")
    monkeypatch.setattr(auth, "ADMIN_IDS", {"admin_1"} if admin else set())

    def fake_require_user(request: Request):
        if user is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        request.state.clerk_email, request.state.clerk_admin = None, False
        return user
    return fake_require_user


@pytest.mark.parametrize("user,admin,code", [(None, False, 401), ("cust_1", False, 403), ("admin_1", True, 200)])
def test_server_requires_vista_staff_on_every_route(client, tmp_path, monkeypatch, user, admin, code):
    from api import auth
    job = _create(client)                                                  # seeded in local mode
    url = f"{URL}/{job['id']}"
    client.post(f"{url}/revisions", json={"kind": "exported", "expected_version": 1})
    client.app.dependency_overrides[auth.require_user] = _server_mode(monkeypatch, auth, user, admin)

    assert client.get(URL).status_code == code
    assert client.get(url).status_code == code
    assert client.get(f"{url}/revisions/1").status_code == code
    assert client.post(URL, json={"doc": DOC}).status_code == (201 if code == 200 else code)
    assert client.put(url, json={"doc": DOC, "expected_version": 1}).status_code == code
    assert client.post(f"{url}/revisions", json={"kind": "approved", "expected_version": 2}).status_code == code
    if code != 200:
        assert client.delete(url).status_code == code
        assert _tables(tmp_path) == (1, 1)                                 # nothing written
        client.app.dependency_overrides.clear()
        monkeypatch.setattr(auth, "CLERK_DOMAIN", "")
        assert client.get(url).json()["version"] == 1
    else:
        got = client.get(url).json()
        assert (got["status"], got["version"], got["updated_by"]) == ("approved", 3, "admin_1")
        assert got["revisions"][0]["created_by"] == "admin_1"
        assert client.delete(url).status_code == 200


def test_every_route_is_staff_gated():
    from api import freestyle
    from api.bids import vista_staff
    for route in freestyle.router.routes:
        assert any(d.call is vista_staff for d in route.dependant.dependencies), route.path


# ── one unit's approval is recoverable after another unit changes ────────────
def _unit_doc(a_len="5-0", b_len="6-0", a_approved=False):
    bar = lambda bid, unit, length, ok: {"id": bid, "unit": unit, "code": "3-60", "qty": "4", "operation": "shear",  # noqa: E731
                                         "shape": "straight", "dims": {"L": length}, "approved": ok}
    return {"job": {"job_name": "Two unit job", "customer": "Synthetic Builders", "job_number": "T-9"},
            "bars": [bar("a1", "DI-1", a_len, a_approved), bar("b1", "DI-2", b_len, False)],
            "unitInfo": {"DI-1": {"approvedBy": "local", "approvedAt": "2026-11-19T10:00:00+00:00"}} if a_approved else {}}


def test_a_unit_approval_snapshot_survives_changes_to_another_unit(client):
    job = _create(client, _unit_doc())
    approved_doc = _unit_doc(a_approved=True)                       # unit DI-1 approved, DI-2 untouched
    job = client.put(f"{URL}/{job['id']}", json={"doc": approved_doc, "expected_version": job["version"]}).json()
    r = client.post(f"{URL}/{job['id']}/revisions",
                    json={"kind": "unit_approved", "note": "DI-1", "expected_version": job["version"]})
    assert r.status_code == 200
    job = r.json()
    assert job["status"] == "draft"                                 # approving one unit does not approve the job
    assert [(v["rev"], v["kind"], v["note"]) for v in job["revisions"]] == [(1, "unit_approved", "DI-1")]

    # another unit changes, twice; then even the approved unit is edited later
    for doc in (_unit_doc(b_len="7-0", a_approved=True), _unit_doc(b_len="9-9", a_approved=True),
                _unit_doc(a_len="1-0", b_len="9-9")):
        job = client.put(f"{URL}/{job['id']}", json={"doc": doc, "expected_version": job["version"]}).json()
    assert job["doc"]["bars"][0]["dims"] == {"L": "1-0"}

    snap = client.get(f"{URL}/{job['id']}/revisions/1").json()
    assert snap["doc"] == approved_doc                              # exactly what was approved, unit DI-1 included
    assert (snap["kind"], snap["note"]) == ("unit_approved", "DI-1")
    assert snap["doc"]["bars"][0]["dims"] == {"L": "5-0"} and snap["doc"]["bars"][0]["approved"] is True


def test_each_unit_gets_its_own_snapshot_and_a_label_is_required(client):
    job = _create(client, _unit_doc(a_approved=True))
    job = client.post(f"{URL}/{job['id']}/revisions",
                      json={"kind": "unit_approved", "note": "DI-1", "expected_version": job["version"]}).json()
    job = client.post(f"{URL}/{job['id']}/revisions",
                      json={"kind": "unit_approved", "note": "DI-2", "expected_version": job["version"]}).json()
    assert [(v["rev"], v["note"]) for v in job["revisions"]] == [(2, "DI-2"), (1, "DI-1")]
    bad = client.post(f"{URL}/{job['id']}/revisions", json={"kind": "unit_approved", "expected_version": job["version"]})
    assert bad.status_code == 422 and "unit label" in bad.json()["detail"]
    assert client.post(f"{URL}/{job['id']}/revisions",
                       json={"kind": "delete", "expected_version": job["version"]}).status_code == 422
    assert len(client.get(f"{URL}/{job['id']}").json()["revisions"]) == 2      # nothing written by the refusals


def test_a_revisions_table_made_before_the_note_column_keeps_working(client, tmp_path):
    # the table as the first pilot build created it: no `note` column, one revision already in it
    conn = sqlite3.connect(str(tmp_path / "freestyle.db"))
    conn.execute("CREATE TABLE freestyle_jobs (id TEXT PRIMARY KEY, owner TEXT, title TEXT, customer TEXT, job_number TEXT, "
                 "status TEXT, version INTEGER, doc TEXT, created_at TEXT, updated_at TEXT, updated_by TEXT)")
    conn.execute("CREATE TABLE freestyle_revisions (job_id TEXT, rev INTEGER, kind TEXT, status TEXT, doc TEXT, "
                 "created_at TEXT, created_by TEXT, PRIMARY KEY (job_id, rev))")
    jid = "fs_0123456789abcdef"
    conn.execute("INSERT INTO freestyle_jobs VALUES (?, 'local', 't', 'c', 'n', 'draft', 3, ?, 'x', 'x', 'local')", (jid, json.dumps(DOC)))
    conn.execute("INSERT INTO freestyle_revisions VALUES (?, 1, 'exported', 'draft', ?, 'x', 'local')", (jid, json.dumps(DOC)))
    conn.commit()
    conn.close()
    job = client.get(f"{URL}/{jid}").json()
    assert [(v["rev"], v["kind"], v["note"]) for v in job["revisions"]] == [(1, "exported", None)]
    job = client.post(f"{URL}/{jid}/revisions", json={"kind": "unit_approved", "note": "DI-1", "expected_version": 3}).json()
    assert [(v["rev"], v["note"]) for v in job["revisions"]] == [(2, "DI-1"), (1, None)]
    assert client.get(f"{URL}/{jid}/revisions/1").json()["doc"] == DOC          # the old snapshot is untouched
