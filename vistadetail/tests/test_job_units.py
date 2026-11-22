"""
Units of a job: separate barlists, separate approvals, one optional summary.

A job that declares units (api/job_units.py) keeps every unit's saved
structure, approval and PDF apart. Runs through the real API (TestClient) on an
isolated SQLite store. Every name here is synthetic: no customer, job name or
job number from a real request.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import db, history, job_units, main  # noqa: E402

TEMPLATE = "Straight Headwall"
PROJECT, JOB_NO = "Sample Rd Storm Drain", "T-1001"
EXTRA = {"label": "Additional #4 straight bars", "bars": [
    {"qty": 13, "size": "#4", "length_in": 264, "shape": "Str",
     "as_written": "extra #4 rebars, 22 ft long, 13 EA"}]}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _job(unit):
    return {"Project": PROJECT, "Job #": JOB_NO, "Detailer": "QA", "Unit": unit}


def _generate(client, inputs):
    r = client.post("/api/generate", json={"template": TEMPLATE, "inputs": inputs})
    assert r.status_code == 200, r.text
    return r.json()


def _body(run, inputs, unit, run_id):
    body = {"template": TEMPLATE, "inputs": inputs, "job_info": _job(unit),
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}
    if run_id is not None:
        body["run_id"] = run_id
    return body


def _save(client, unit, inputs, run_id=None):
    run = _generate(client, inputs)
    r = client.post("/api/history", json=_body(run, inputs, unit, run_id))
    assert r.status_code == 200, r.text
    return r.json()["id"], run


def _approve(client, unit, inputs, run, run_id):
    body = {**_body(run, inputs, unit, run_id), "bars": run["bars"], "edited_by": "QA",
            "source_input_revision": run["source_input_revision"]}
    r = client.post("/api/history/approve", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _board(client):
    r = client.get("/api/jobs/units", params={"project": PROJECT, "job_number": JOB_NO})
    assert r.status_code == 200, r.text
    return r.json()


def _put(client, roster, revision):
    return client.put("/api/jobs/units", json={"project": PROJECT, "job_number": JOB_NO,
                                               "roster": roster, "revision": revision})


def _declare(client, labels=("DI 1", "DI 2", "DI 3"), sections=()):
    r = _put(client, {"units": [{"label": x} for x in labels], "sections": list(sections)}, 0)
    assert r.status_code == 200, r.text
    return r.json()


def _unit(board, label):
    return next(u for u in board["units"] if u["label"] == label)


A = {"wall_width_ft": 8.0, "wall_height_ft": 5.0}
B = {"wall_width_ft": 10.0, "wall_height_ft": 6.0}


# ── Roster ────────────────────────────────────────────────────────────────────

def test_units_are_listed_by_their_own_labels_in_document_order(client):
    labels = ("DI 12b", "DS-4 Lt", "Inlet 7")
    board = _declare(client, labels)
    assert [u["label"] for u in board["units"]] == list(labels)
    assert board["revision"] == 1


def test_a_unit_with_no_structure_is_unresolved_not_guessed(client):
    board = _declare(client, ("DI 1",))
    u = _unit(board, "DI 1")
    assert u["state"] == "unresolved" and u["structures"] == []
    assert any("nothing is assumed" in t for t in u["open_items"])
    assert board["summary"]["unresolved"] == 1 and board["summary"]["approved_weight_lb"] == 0


@pytest.mark.parametrize("roster, said", [
    ({"units": [{"label": "DI 1"}, {"label": "DI 1"}]}, "listed twice"),
    ({"units": [{"label": "  "}]}, "no label"),
    ({"units": [{"label": "DI 1"}], "sections": [{**EXTRA, "unit": "DI 9"}]}, "not in this job"),
    ({"sections": [{"label": "x", "bars": [{"qty": 13, "size": "#4", "length_in": 0}]}]}, "length"),
    ({"sections": [{"label": "x", "bars": [{"qty": 1.5, "size": "#4", "length_in": 264}]}]}, "quantity"),
])
def test_a_roster_that_cannot_be_read_is_refused_whole(client, roster, said):
    r = _put(client, roster, 0)
    assert r.status_code == 422 and said in r.json()["detail"]
    assert _board(client)["revision"] == 0


def test_a_stale_copy_of_the_roster_is_refused(client):
    _declare(client, ("DI 1",))
    assert _put(client, {"units": [{"label": "DI 1"}, {"label": "DI 2"}]}, 0).status_code == 409
    assert [u["label"] for u in _board(client)["units"]] == ["DI 1"]


def test_saving_the_roster_touches_no_structure_or_approval(client):
    _declare(client)
    rid, run = _save(client, "DI 1", A)
    approved_id = _approve(client, "DI 1", A, run, rid)["approved_id"]
    r = _put(client, {"units": [{"label": x} for x in ("DI 1", "DI 2", "DI 3", "DI 4")]}, 1)
    assert r.status_code == 200, r.text
    reopened = client.get(f"/api/history/{rid}").json()
    assert reopened["approved"]["status"] == "current"
    assert reopened["approved"]["approved_id"] == approved_id


# ── Unit separation ───────────────────────────────────────────────────────────

def test_the_next_unit_never_overwrites_the_one_before_it(client):
    """The workspace still holds DI 1's saved row when the detailer types the
    next label and generates: that must start DI 2, not rewrite DI 1."""
    _declare(client)
    first, _ = _save(client, "DI 1", A)
    second, _ = _save(client, "DI 2", B, run_id=first)
    assert second != first
    one, two = (client.get(f"/api/history/{i}").json() for i in (first, second))
    assert one["job_info"]["Unit"] == "DI 1" and one["inputs"] == A
    assert two["job_info"]["Unit"] == "DI 2" and two["inputs"] == B
    assert one["structure_instance_id"] != two["structure_instance_id"]


def test_a_unit_saves_onto_its_own_row_again(client):
    _declare(client)
    first, _ = _save(client, "DI 1", A)
    second, _ = _save(client, "DI 2", B)
    again, _ = _save(client, "DI 1", B)             # no run id: found by its label
    assert again == first
    assert client.get(f"/api/history/{second}").json()["inputs"] == B
    assert len(_board(client)["units"][0]["structures"]) == 1


def test_a_forgotten_unit_label_cannot_overwrite_or_blank_a_unit(client):
    _declare(client)
    first, _ = _save(client, "DI 1", A)
    loose, _ = _save(client, "", B, run_id=first)
    assert loose != first
    assert client.get(f"/api/history/{first}").json()["job_info"]["Unit"] == "DI 1"
    board = _board(client)
    assert [s["run_id"] for s in board["no_unit"]] == [loose]


def test_a_label_outside_the_list_is_shown_and_flagged(client):
    _declare(client, ("DI 1",))
    _save(client, "DI-1", A)
    stray = _unit(_board(client), "DI-1")
    assert stray["declared"] is False and "Not in the job's unit list" in stray["open_items"][0]


def test_a_job_without_a_unit_list_keeps_the_old_save_rule(client):
    first, _ = _save(client, "Unit 3", A)
    assert _save(client, "Unit 4", B)[0] == first


# ── Independent approval ──────────────────────────────────────────────────────

def test_approving_one_unit_approves_only_that_unit(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, _ = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    board = _board(client)
    assert _unit(board, "DI 1")["state"] == "approved"
    assert _unit(board, "DI 2")["state"] == "needs_review"
    assert _unit(board, "DI 3")["state"] == "unresolved"
    assert board["summary"]["approved"] == 1 and board["summary"]["complete"] is False


def test_editing_one_unit_leaves_another_units_approval_and_rows_alone(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    a1 = _approve(client, "DI 1", A, run1, one)["approved_id"]
    _approve(client, "DI 2", B, run2, two)
    before = client.get(f"/api/history/{one}").json()

    changed = {"wall_width_ft": 12.0, "wall_height_ft": 6.0}
    assert _save(client, "DI 2", changed, run_id=two)[0] == two

    after = client.get(f"/api/history/{one}").json()
    assert after["approved"]["approved_id"] == a1 and after["approved"]["status"] == "current"
    assert after["approved"]["rows"] == before["approved"]["rows"]
    assert after["inputs"] == A
    board = _board(client)
    assert _unit(board, "DI 1")["state"] == "approved"
    assert _unit(board, "DI 2")["state"] == "needs_review"
    assert _unit(board, "DI 2")["structures"][0]["status"] == "stale"


def test_nothing_is_approved_automatically(client):
    _declare(client, sections=[EXTRA])
    _save(client, "DI 1", A)
    board = _board(client)
    assert board["summary"]["approved"] == 0
    assert all(s["state"] == "needs_review" for s in board["sections"])


# ── Per-unit PDF ──────────────────────────────────────────────────────────────

def _unit_pdf(client, run_id):
    return client.post("/api/export/unit-pdf", json={"project": PROJECT, "job_number": JOB_NO,
                                                     "run_id": run_id})


def test_each_approved_unit_exports_its_own_pdf(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    _approve(client, "DI 2", B, run2, two)
    first, second = _unit_pdf(client, one), _unit_pdf(client, two)
    for r, unit in ((first, "DI_1"), (second, "DI_2")):
        assert r.status_code == 200, r.text
        assert r.content.startswith(b"%PDF")
        assert unit in r.headers["Content-Disposition"]
        assert r.headers["X-CNSTRUCT-Evidence-ID"]
    assert first.content != second.content


def test_a_unit_that_is_not_approved_has_no_pdf(client):
    _declare(client)
    one, _ = _save(client, "DI 1", A)
    r = _unit_pdf(client, one)
    assert r.status_code == 422 and "not approved" in r.json()["detail"]


def test_a_unit_pdf_is_refused_for_another_job(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    _approve(client, "DI 1", A, run1, one)
    r = client.post("/api/export/unit-pdf", json={"project": PROJECT, "job_number": "T-9999", "run_id": one})
    assert r.status_code == 422


# ── Manual bars ───────────────────────────────────────────────────────────────

def test_extra_bars_stay_in_their_own_flagged_section(client):
    board = _declare(client, sections=[EXTRA])
    (section,) = board["sections"]
    assert section["label"] == EXTRA["label"]
    assert section["route_label"] == "Manual bars, to be entered in Bar Entry"
    assert section["state"] == "needs_review"
    (bar,) = section["bars"]
    assert (bar["qty"], bar["size"], bar["length_in"]) == (13, "#4", 264.0)
    assert bar["grade"] is None                      # not stated: never defaulted
    assert "grade not stated" in bar["open_items"]
    assert "no bar mark assigned" in bar["open_items"]
    assert "Not assigned to a unit" in section["open_items"]
    # 13 bars x 22 ft x 0.668 lb/ft
    assert section["weight_lb"] == pytest.approx(191.0, abs=0.1)


def test_a_section_keeps_only_the_link_to_its_bar_entry_job(client):
    board = _declare(client, sections=[EXTRA])
    assert board["sections"][0]["bar_entry_job"] == ""
    roster = board["roster"]
    linked = {**roster, "sections": [{**roster["sections"][0], "bar_entry_job": "fs_0123456789abcdef"}]}
    r = _put(client, linked, board["revision"])
    assert r.status_code == 200, r.text
    (section,) = r.json()["sections"]
    assert section["bar_entry_job"] == "fs_0123456789abcdef"
    # The bars, their open items and the review state stay as they were: the
    # link does not approve anything here.
    assert section["state"] == "needs_review" and section["bars"][0]["grade"] is None
    revision = r.json()["revision"]
    for bad in ("fs_123", "../x", 7):
        wrong = {**roster, "sections": [{**roster["sections"][0], "bar_entry_job": bad}]}
        r = _put(client, wrong, revision)
        assert r.status_code == 422 and "Bar Entry" in r.json()["detail"]


def test_extra_bars_belong_to_no_units_barlist(client):
    _declare(client, sections=[EXTRA])
    one, run1 = _save(client, "DI 1", A)
    _approve(client, "DI 1", A, run1, one)
    board = _board(client)
    structure = _unit(board, "DI 1")["structures"][0]
    assert structure["row_count"] == len(run1["bars"])
    assert board["summary"]["approved_bars"] == sum(b["qty"] for b in run1["bars"])


# ── Summary ───────────────────────────────────────────────────────────────────

def test_summary_adds_up_approved_units_only_and_keeps_manual_bars_apart(client):
    _declare(client, sections=[EXTRA])
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    s = _board(client)["summary"]
    assert (s["units"], s["approved"], s["needs_review"], s["unresolved"]) == (3, 1, 1, 1)
    assert s["approved_weight_lb"] == pytest.approx(run1["total_weight_lb"], abs=0.5)
    assert s["manual_bars"] == 13 and s["manual_weight_lb"] == pytest.approx(191.0, abs=0.1)
    assert [(p["label"], p["weight_lb"] is None) for p in s["per_unit"]] == [
        ("DI 1", False), ("DI 2", True), ("DI 3", True)]

    _approve(client, "DI 2", B, run2, two)
    s = _board(client)["summary"]
    assert s["approved_weight_lb"] == pytest.approx(
        run1["total_weight_lb"] + run2["total_weight_lb"], abs=1.0)
    assert s["manual_weight_lb"] == pytest.approx(191.0, abs=0.1)
    assert s["complete"] is False                    # DI 3 is still unresolved
    assert "each unit's own approved barlist" in s["note"]


def test_pick_unit_row_refuses_to_choose_between_two_rows_of_one_unit():
    rows = [(2, "si_b", "DI 1"), (1, "si_a", "DI 1")]
    with pytest.raises(db.AmbiguousStructure):
        job_units.pick_unit_row(rows, None, "DI 1")
    assert job_units.pick_unit_row(rows, 1, "DI 1") == ("update", 1)
    assert job_units.pick_unit_row(rows, 1, "DI 2") == ("insert", "si_b")


# ── Owner checklist, 2026-11-19 ───────────────────────────────────────────────

def test_unit_labels_are_kept_exactly_as_written(client):
    """Case, hyphens and inner spacing are the contractor's: never normalized,
    and two labels that differ only in those stay two units."""
    labels = ("DS9-m", "DS9-M", "DS 9-m", "Ds9 - m", "9m (north)")
    board = _declare(client, labels)
    assert [u["label"] for u in board["units"]] == list(labels)
    rid, _ = _save(client, "DS9-m", A)
    board = _board(client)
    assert [s["run_id"] for s in _unit(board, "DS9-m")["structures"]] == [rid]
    assert all(_unit(board, x)["structures"] == [] for x in labels[1:])
    assert client.get(f"/api/history/{rid}").json()["job_info"]["Unit"] == "DS9-m"


def test_re_approving_one_unit_writes_a_new_approval_for_that_unit_only(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    a1 = _approve(client, "DI 1", A, run1, one)["approved_id"]
    a2 = _approve(client, "DI 2", B, run2, two)["approved_id"]

    changed = {"wall_width_ft": 12.0, "wall_height_ft": 6.0}
    _, run2b = _save(client, "DI 2", changed, run_id=two)
    a2b = _approve(client, "DI 2", changed, run2b, two)["approved_id"]

    assert a2b != a2
    assert client.get(f"/api/history/{one}").json()["approved"]["approved_id"] == a1
    board = _board(client)
    assert [_unit(board, x)["state"] for x in ("DI 1", "DI 2")] == ["approved", "approved"]
    assert _unit(board, "DI 2")["structures"][0]["weight_lb"] == pytest.approx(
        run2b["total_weight_lb"], abs=0.5)


def test_an_unsupported_variant_gets_no_geometry_bars_or_weight(client):
    """A unit whose structure no generator covers is kept as written, with
    nothing generated for it: no structure, no rows, no weight, no PDF."""
    r = _put(client, {"units": [
        {"label": "DI 1"},
        {"label": "DI 7", "structure": "Type X Mod (double grate); OD 60\"x48\", T 6\", H 11\"",
         "open_items": ["No verified generator for this top"]}]}, 0)
    assert r.status_code == 200, r.text
    one, run1 = _save(client, "DI 1", A)
    _approve(client, "DI 1", A, run1, one)
    board = _board(client)
    mod = _unit(board, "DI 7")
    assert mod["state"] == "unresolved" and mod["structures"] == [] and mod["template"] == ""
    assert mod["structure"].startswith("Type X Mod")          # kept as written
    assert "No verified generator for this top" in mod["open_items"]
    entry = next(p for p in board["summary"]["per_unit"] if p["label"] == "DI 7")
    assert entry["bars"] is None and entry["weight_lb"] is None
    assert board["summary"]["approved_weight_lb"] == pytest.approx(run1["total_weight_lb"], abs=0.5)
    assert board["summary"]["complete"] is False
    assert len(client.get("/api/history").json()["runs"]) == 1  # nothing was created for DI 7


def test_nothing_is_counted_twice(client):
    """Manual bars assigned to a unit stay out of that unit's barlist and out
    of the approved total; the approved total is the sum of the unit lines."""
    _declare(client, sections=[{**EXTRA, "unit": "DI 1"}])
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    _approve(client, "DI 2", B, run2, two)
    board = _board(client)
    s = board["summary"]
    assert _unit(board, "DI 1")["structures"][0]["weight_lb"] == pytest.approx(
        run1["total_weight_lb"], abs=0.5)                      # 191 lb of manual bars not added
    lines = [p for p in s["per_unit"] if p["weight_lb"] is not None]
    assert s["approved_weight_lb"] == pytest.approx(sum(p["weight_lb"] for p in lines), abs=0.2)
    assert s["approved_bars"] == sum(p["bars"] for p in lines) == run1["total_bars"] + run2["total_bars"]
    assert s["approved_bars"] == sum(t["bars"] for t in s["approved_takeoff"])
    assert (s["manual_bars"], s["manual_weight_lb"]) == (13, pytest.approx(191.0, abs=0.1))
    assert board["sections"][0]["unit"] == "DI 1"


def test_summary_leaves_out_a_unit_whose_approval_went_stale(client):
    _declare(client, ("DI 1", "DI 2"))
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    _approve(client, "DI 2", B, run2, two)
    assert _board(client)["summary"]["complete"] is True
    _save(client, "DI 2", {"wall_width_ft": 12.0, "wall_height_ft": 6.0}, run_id=two)
    s = _board(client)["summary"]
    assert (s["approved"], s["needs_review"], s["complete"]) == (1, 1, False)
    assert s["approved_weight_lb"] == pytest.approx(run1["total_weight_lb"], abs=0.5)
    assert _unit_pdf(client, two).status_code == 422          # no PDF from a stale approval


def test_a_unit_pdf_holds_only_that_units_rows(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    _approve(client, "DI 2", B, run2, two)
    from api import classic_evidence as evidence
    ids = [_unit_pdf(client, r).headers["X-CNSTRUCT-Evidence-ID"] for r in (one, two)]
    records = [evidence.read(None, i, "unit_export")[0] for i in ids]
    assert [(r["unit"], r["run_id"], r["row_count"]) for r in records] == [
        ("DI 1", one, len(run1["bars"])), ("DI 2", two, len(run2["bars"]))]
    assert records[0]["approved_id"] != records[1]["approved_id"]
    assert records[0]["artifact_sha256"] != records[1]["artifact_sha256"]


# ── Dane's call notes (2026-11-20): dimensions, labels, one XML, customer ─────

def test_each_structure_shows_its_own_size_and_height_as_entered(client):
    _declare(client)
    _save(client, "DI 1", A)
    _save(client, "DI 2", B)
    board = _board(client)
    one = _unit(board, "DI 1")["structures"][0]["dims"]
    two = _unit(board, "DI 2")["structures"][0]["dims"]
    assert [d["text"] for d in one["size"]] == ["8'-0\""] and [d["text"] for d in one["height"]] == ["5'-0\""]
    assert [d["text"] for d in two["size"]] == ["10'-0\""] and [d["text"] for d in two["height"]] == ["6'-0\""]
    assert one["size"][0]["label"] and one["size"][0]["field"] == "wall_width_ft"
    # This structure has no wall-thickness input: nothing is invented for it.
    assert one["thickness"] == []


def test_dims_never_invent_a_value_the_inputs_do_not_hold():
    assert job_units.structure_dims("No Such Structure", {"wall_height_ft": 5}) == {
        "size": [], "height": [], "thickness": []}
    # An input the save did not carry reads the template's own default (the
    # value the engine generated with), and a field with no default stays out.
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    fields = {f.name: f for f in TEMPLATE_REGISTRY[TEMPLATE].inputs}
    dims = job_units.structure_dims(TEMPLATE, {"wall_height_ft": "", "wall_width_ft": None})
    assert [d["field"] for d in dims["height"]] == (
        ["wall_height_ft"] if fields["wall_height_ft"].default not in (None, "") else [])
    top = job_units.structure_dims("G2 Inlet Top", {"x_dim_ft": 5.5})
    assert [d["label"] for d in top["size"]][0] == "X" and top["size"][0]["text"] == "5'-6\""
    assert "total_height_ft" not in [d["field"] for d in top["height"]]      # optional, no default
    # The form saves feet fields as typed text; they read the same as numbers.
    typed = job_units.structure_dims("G2 Inlet Top", {"x_dim_ft": "7'-2\"", "wall_height_ft": "1'-8\"",
                                                      "wall_thick_in": 10, "y_dim_ft": "not a length"})
    assert [(d["label"], d["text"]) for d in typed["size"]] == [("X", "7'-2\"")]
    assert typed["height"][0]["text"] == "1'-8\"" and typed["thickness"][0]["text"] == '10"'


def _rename(client, unit, new_label, revision):
    return client.post("/api/jobs/units/rename", json={
        "project": PROJECT, "job_number": JOB_NO, "unit": unit, "new_label": new_label, "revision": revision})


def test_renaming_a_unit_moves_its_structure_and_keeps_its_approval(client):
    rev = _declare(client, sections=[{**EXTRA, "unit": "DI 1"}])["revision"]
    one, run1 = _save(client, "DI 1", A)
    two, _ = _save(client, "DI 2", B)
    approved_id = _approve(client, "DI 1", A, run1, one)["approved_id"]
    r = _rename(client, "DI 1", "DS-4 Lt", rev)
    assert r.status_code == 200, r.text
    board = r.json()
    assert [u["label"] for u in board["units"]] == ["DS-4 Lt", "DI 2", "DI 3"]
    renamed = _unit(board, "DS-4 Lt")
    assert renamed["state"] == "approved" and renamed["structures"][0]["run_id"] == one
    assert board["sections"][0]["unit"] == "DS-4 Lt"
    assert _unit(board, "DI 2")["structures"][0]["run_id"] == two
    run = client.get(f"/api/history/{one}").json()
    assert run["job_info"]["Unit"] == "DS-4 Lt" and run["approved"]["approved_id"] == approved_id
    assert _unit_pdf(client, one).status_code == 200


def test_a_rename_never_merges_two_units(client):
    rev = _declare(client)["revision"]
    _save(client, "DI 1", A)
    _save(client, "DI 2", B)
    r = _rename(client, "DI 1", "DI 2", rev)
    assert r.status_code == 422 and "already in this job" in r.json()["detail"]
    assert _rename(client, "DI 1", "  ", rev).status_code == 422
    assert _rename(client, "DI 9", "DI 10", rev).status_code == 404
    assert _rename(client, "DI 1", "DI 1a", rev + 5).status_code == 409
    board = _board(client)
    assert [u["label"] for u in board["units"]] == ["DI 1", "DI 2", "DI 3"]
    assert len(_unit(board, "DI 1")["structures"]) == 1


def _units_xml(client, run_ids):
    return client.post("/api/export/units-xml", json={"project": PROJECT, "job_number": JOB_NO,
                                                      "run_ids": run_ids})


def test_selected_units_export_as_one_xml_each_with_its_own_rows(client):
    from xml.etree import ElementTree as ET
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, run2 = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    _approve(client, "DI 2", B, run2, two)
    r = _units_xml(client, [two, one])
    assert r.status_code == 200, r.text
    assert "2_units.xml" in r.headers["Content-Disposition"] and r.headers["X-CNSTRUCT-Evidence-ID"]
    root = ET.fromstring(r.text)
    assert root.tag == "job_barlists" and root.get("units") == "2"
    # The customer is typed once, on the job PDF export; it is not repeated here.
    assert root.get("customer") is None and root.get("job_num") == JOB_NO
    lists = root.findall("barlist")
    assert [b.find("job").get("unit") for b in lists] == ["DI 2", "DI 1"]      # the order selected
    for el, run in zip(lists, (run2, run1)):
        assert [(b.get("mark"), b.get("qty")) for b in el.findall("bar")] == [
            (b["mark"], str(b["qty"])) for b in run["bars"]]
        assert el.find("takeoff").get("total_bars") == str(sum(b["qty"] for b in run["bars"]))
    # Each unit is the same element its own XML export writes: nothing merged.
    assert len(root.findall("./barlist/takeoff")) == 2 and root.find("takeoff") is None


def test_one_xml_is_refused_while_any_selected_unit_is_not_approved(client):
    _declare(client)
    one, run1 = _save(client, "DI 1", A)
    two, _ = _save(client, "DI 2", B)
    _approve(client, "DI 1", A, run1, one)
    r = _units_xml(client, [one, two])
    assert r.status_code == 422
    assert "DI 2 " in r.json()["detail"] and "DI 1 " not in r.json()["detail"]
    assert _units_xml(client, []).status_code == 422
    assert _units_xml(client, [one, one]).status_code == 422
    assert _units_xml(client, [one]).status_code == 200


def test_the_single_unit_xml_is_unchanged_by_the_shared_writer():
    from types import SimpleNamespace
    from web.exporters import make_units_xml, make_xml
    bar = SimpleNamespace(mark="A1", size="#4", qty=3, length_in=120.0, length_ft_in="10'-0\"", shape="Str",
                          bend_type="", length_withheld=False, review_flag="", notes="",
                          leg_a_in=None, leg_b_in=None, leg_c_in=None, leg_d_in=None, leg_g_in=None,
                          leg_j_in=None, leg_h_in=None, leg_k_in=None, leg_o_in=None)
    single = make_xml([bar], TEMPLATE, {"Project": PROJECT, "Unit": "DI 1"})
    assert single.startswith('<?xml version="1.0" ?>\n<barlist ')
    both = make_units_xml([([bar], TEMPLATE, {"Unit": "DI 1"}), ([bar], TEMPLATE, {"Unit": "DI 2"})],
                          {"Project": PROJECT, "Customer": ""})
    assert both.count("<barlist ") == 2 and "customer=" not in both

