"""
Approvals across an engine release (CL-53).

engine_version() fingerprints every engine file, so a release that only
reorders the Junction barlist moved the fingerprint for every template. An
approval now survives a fingerprint change only when the current engine,
re-run on that structure's own stored inputs, makes exactly the same run
(template version, parsed params, every row in order). Anything that cannot
be shown identical keeps the old answer: engine_changed / export refused.

A "release" here is simulated the honest way: the fingerprint moves, and the
engine output either stays the same or really changes for one template.
Runs through the real API (TestClient) on an isolated SQLite store.
"""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import classic_evidence, db, history, main  # noqa: E402
from vistadetail.engine import calculator  # noqa: E402
from vistadetail.engine.schema import BarRow  # noqa: E402
from vistadetail.engine.templates import TEMPLATE_REGISTRY  # noqa: E402

JOB = {"Project": "Revalidation", "Job #": "R-1", "Detailer": "QA"}
JUNCTION = "Junction Structure"
HEADWALL = "Straight Headwall"
# Dane's 2026-09-14 junction case.
DANE_0914 = {"span_ft": "7", "d1_in": "36", "d2_in": "48", "length_ft": "6",
             "hb_ft": "7", "max_earth_cover_ft": "10", "has_manhole": "yes",
             "lateral_offset_c_in": "7"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    monkeypatch.delenv(classic_evidence.REVALIDATION_ENV, raising=False)
    return TestClient(main.app)


def _generate(client, template, inputs):
    r = client.post("/api/generate", json={"template": template, "inputs": inputs})
    assert r.status_code == 200, r.text
    return r.json()


def _structure(client, template, inputs=None, edit=None):
    """Generate, save and approve one structure; returns (saved id, run, approved bars)."""
    inputs = inputs or {}
    run = _generate(client, template, inputs)
    body = {"template": template, "inputs": inputs, "job_info": JOB,
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}
    rid = client.post("/api/history", json=body).json()["id"]
    bars = copy.deepcopy(run["bars"])
    if edit:
        edit(bars)
    bars = [b for b in bars if not str(b.get("review_flag") or "").lstrip().upper().startswith("DRAFT")]   # DRAFT rows struck (DRAFT gate)
    r = client.post("/api/history/approve", json={**body, "run_id": rid, "bars": bars, "edited_by": "QA",
                                                  "source_input_revision": run["source_input_revision"]})
    assert r.status_code == 200, r.text
    return rid, run, bars


def _reopen(client, rid):
    r = client.get(f"/api/history/{rid}")
    assert r.status_code == 200, r.text
    return r.json()["approved"]


def _export(client, template, inputs, run, bars):
    return client.post("/api/export/csv", json={
        "template": template, "inputs": inputs, "job_info": JOB, "bars": bars,
        "source_run_id": run["source_run_id"], "source_input_revision": run["source_input_revision"]})


def _stored():
    """Every source/approved record, to prove none is rewritten."""
    return sorted(json.dumps(r, sort_keys=True) for k in ("source", "approved")
                  for r in classic_evidence.read(None, kind=k))


def _release(monkeypatch, change=None):
    """A new engine: the fingerprint moves; `change(template, bars)` (if given)
    is what the new engine does differently to each generated barlist."""
    monkeypatch.setattr(classic_evidence, "engine_version", lambda: "next-engine")
    if change is not None:
        real = calculator.generate_barlist

        def changed(template, params_raw, log, **kw):
            return change(template, real(template, params_raw, log, **kw))
        monkeypatch.setattr(calculator, "generate_barlist", changed)


def _junction_bottom_to_top(template, bars):
    """What PR #18 does: Junction only, rows reordered and two notes reworded."""
    if template.name != JUNCTION:
        return bars
    for b in bars:
        b.notes = b.notes.replace("interior", "verts")
    return bars[::-1]


def _revalidations():
    return classic_evidence.read(None, kind="revalidation")


# ── Unchanged output: the approval carries forward, visibly ─────────────────

def test_identical_output_keeps_the_approval_current(client, monkeypatch):
    def edit(bars):
        bars[0]["qty"] += 3
    rid, run, bars = _structure(client, HEADWALL, edit=edit)
    before = _stored()
    _release(monkeypatch)
    ap = _reopen(client, rid)
    assert ap["status"] == "current"
    assert ap["rows"] == bars                        # the detailer's edit is what comes back
    assert ap["revalidated"]["from_engine_version"] == run["engine_version"]
    assert ap["revalidated"]["to_engine_version"] == "next-engine"
    [rec] = _revalidations()
    assert rec["outcome"] == "unchanged" and rec["source_run_id"] == run["source_run_id"]
    assert ap["revalidated"]["id"] == rec["id"]
    assert _stored() == before                       # approval + source untouched


def test_export_after_carry_forward_names_the_check(client, monkeypatch):
    _rid, run, bars = _structure(client, HEADWALL)
    _release(monkeypatch)
    r = _export(client, HEADWALL, {}, run, bars)
    assert r.status_code == 200, r.text
    [export] = classic_evidence.read(None, r.headers["X-CNSTRUCT-Evidence-ID"])
    assert export["revalidation_id"] == _revalidations()[0]["id"]


def test_repeat_checks_append_one_record(client, monkeypatch):
    rid, _run, _bars = _structure(client, HEADWALL)
    _release(monkeypatch)
    for _ in range(3):
        assert _reopen(client, rid)["status"] == "current"
    assert len(_revalidations()) == 1


# ── Changed output: re-approval is still required, for that structure only ──

def test_junction_change_invalidates_junction_but_not_the_headwall(client, monkeypatch):
    js, js_run, js_bars = _structure(client, JUNCTION, DANE_0914)
    hw, hw_run, hw_bars = _structure(client, HEADWALL)
    _release(monkeypatch, _junction_bottom_to_top)
    assert _reopen(client, js)["status"] == "engine_changed"
    assert "rows" not in _reopen(client, js)
    assert _reopen(client, hw)["status"] == "current"
    assert _export(client, JUNCTION, DANE_0914, js_run, js_bars).status_code == 422
    assert _export(client, HEADWALL, {}, hw_run, hw_bars).status_code == 200
    outcome = {r["template"]: r["outcome"] for r in _revalidations()}
    assert outcome == {JUNCTION: "changed", HEADWALL: "unchanged"}


def test_job_package_blocks_only_the_changed_structure(client, monkeypatch):
    js, *_ = _structure(client, JUNCTION, DANE_0914)
    hw, *_ = _structure(client, HEADWALL)
    _release(monkeypatch, _junction_bottom_to_top)
    r = client.post("/api/jobs/package/preview", json={
        "project": JOB["Project"], "job_number": JOB["Job #"], "run_ids": [hw, js]})
    assert r.status_code == 422
    problems = r.json()["detail"]["problems"]
    assert [p["run_id"] for p in problems] == [js]
    assert "engine changed" in problems[0]["reason"]
    r = client.post("/api/jobs/package/preview", json={
        "project": JOB["Project"], "job_number": JOB["Job #"], "run_ids": [hw]})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("what, change", [
    ("a quantity", lambda t, bars: [BarRow(**{**asdict(b), "qty": b.qty + 1}) if i == 0 else b
                                    for i, b in enumerate(bars)]),
    ("a leg", lambda t, bars: [BarRow(**{**asdict(b), "leg_a_in": (b.leg_a_in or 0) + 1})
                               if i == 0 else b for i, b in enumerate(bars)]),
    ("a bend type", lambda t, bars: [BarRow(**{**asdict(b), "bend_type": "99"}) if i == 0 else b
                                     for i, b in enumerate(bars)]),
    ("a mark", lambda t, bars: [BarRow(**{**asdict(b), "mark": "Z1"}) if i == 0 else b
                                for i, b in enumerate(bars)]),
    ("a review flag", lambda t, bars: [BarRow(**{**asdict(b), "review_flag": "new gate"}) if i == 0 else b
                                       for i, b in enumerate(bars)]),
    ("the row order", lambda t, bars: bars[::-1]),
    ("one row fewer", lambda t, bars: bars[:-1]),
    ("one row more", lambda t, bars: bars + bars[-1:]),
])
def test_any_row_difference_requires_reapproval(client, monkeypatch, what, change):
    rid, *_ = _structure(client, HEADWALL)
    _release(monkeypatch, change)
    assert _reopen(client, rid)["status"] == "engine_changed", what
    assert _revalidations()[0]["outcome"] == "changed"


def test_a_new_row_field_requires_reapproval(client, monkeypatch):
    @dataclass
    class WiderRow(BarRow):
        new_field: str = ""
    rid, *_ = _structure(client, HEADWALL)
    _release(monkeypatch, lambda t, bars: [WiderRow(**asdict(b)) for b in bars])
    assert _reopen(client, rid)["status"] == "engine_changed"


def test_template_version_bump_requires_reapproval(client, monkeypatch):
    rid, *_ = _structure(client, HEADWALL)
    _release(monkeypatch)
    monkeypatch.setattr(TEMPLATE_REGISTRY[HEADWALL], "version", "999")
    assert _reopen(client, rid)["status"] == "engine_changed"


def test_inputs_that_now_parse_differently_require_reapproval(client, monkeypatch):
    rid, *_ = _structure(client, HEADWALL)
    _release(monkeypatch)
    real = main._build_params
    monkeypatch.setattr(main, "_build_params", lambda t, i: {**real(t, i), "new_input": 1})
    assert _reopen(client, rid)["status"] == "engine_changed"


# ── Anything uncertain keeps the strict answer ───────────────────────────────

def test_a_rerun_that_fails_keeps_engine_changed(client, monkeypatch):
    rid, run, bars = _structure(client, HEADWALL)

    def boom(*a, **k):
        raise ValueError("input now out of bounds")
    _release(monkeypatch)
    monkeypatch.setattr(calculator, "generate_barlist", boom)
    assert _reopen(client, rid)["status"] == "engine_changed"
    assert _export(client, HEADWALL, {}, run, bars).status_code == 422
    assert {r["outcome"] for r in _revalidations()} == {"not_checkable"}


def test_a_template_no_longer_registered_keeps_engine_changed(client, monkeypatch):
    rid, *_ = _structure(client, HEADWALL)
    _release(monkeypatch)
    monkeypatch.delitem(TEMPLATE_REGISTRY, HEADWALL)
    assert _reopen(client, rid)["status"] == "engine_changed"
    assert _revalidations()[0]["outcome"] == "not_checkable"


def test_a_run_without_stored_params_keeps_engine_changed(client, monkeypatch):
    """Engine runs recorded without params (direct snapshot callers) are never carried."""
    bars = calculator.generate_barlist(TEMPLATE_REGISTRY[HEADWALL],
                                       main._build_params(TEMPLATE_REGISTRY[HEADWALL], {}),
                                       main.ReasoningLogger(None), call_ai=False)
    source = classic_evidence.snapshot(None, HEADWALL, {}, bars)          # params=None
    rows = [{**main.bar_row_to_dict(b), "source_row_id": r} for r, b in zip(source["row_order"], bars)]
    _release(monkeypatch)
    with pytest.raises(ValueError, match="version changed"):
        classic_evidence.resolve(None, HEADWALL, {}, source["id"], source["source_input_revision"], rows)
    assert _revalidations()[0]["outcome"] == "not_checkable"


def test_failing_to_record_the_check_keeps_engine_changed(client, monkeypatch):
    rid, *_ = _structure(client, HEADWALL)
    _release(monkeypatch)
    real = classic_evidence.append

    def append(owner, records):
        if any(r["kind"] == "revalidation" for r in records):
            raise RuntimeError("db unavailable")
        return real(owner, records)
    monkeypatch.setattr(classic_evidence, "append", append)
    assert _reopen(client, rid)["status"] == "engine_changed"


def test_approval_whose_engine_differs_from_its_run_is_never_carried(client, monkeypatch):
    _structure(client, HEADWALL)
    [a] = classic_evidence.read(None, kind="approved")
    odd = {**a, "id": "odd-approval", "engine_version": "some-other-engine"}
    classic_evidence.append(None, [odd])
    _release(monkeypatch)
    state = classic_evidence.approved_state(None, "odd-approval", {}, a["source_run_id"])
    assert state["status"] == "engine_changed"


# ── Rollback: the strict comparison comes back untouched ─────────────────────

def test_switch_off_restores_the_fingerprint_only_rule(client, monkeypatch):
    rid, run, bars = _structure(client, HEADWALL)
    _release(monkeypatch)
    monkeypatch.setenv(classic_evidence.REVALIDATION_ENV, "off")
    assert _reopen(client, rid)["status"] == "engine_changed"
    assert _export(client, HEADWALL, {}, run, bars).status_code == 422
    assert _revalidations() == []


def test_rolling_back_after_a_carry_forward(client, monkeypatch):
    """Carry forward on the new engine, then go back to the old engine: the
    records are as they were, so the old code's rule applies unchanged."""
    rid, run, _bars = _structure(client, HEADWALL)
    before = _stored()
    with monkeypatch.context() as m:
        m.setattr(classic_evidence, "engine_version", lambda: "next-engine")
        assert _reopen(client, rid)["status"] == "current"
    assert _stored() == before
    # Back on the approval's own engine: current by fingerprint, no new check.
    ap = _reopen(client, rid)
    assert ap["status"] == "current" and "revalidated" not in ap
    assert len(_revalidations()) == 1
    # And the record kinds the old code reads are unaffected by the new kind.
    for kind in ("source", "approved", "correction", "confirmation", "validated_export"):
        assert all(r["kind"] == kind for r in classic_evidence.read(None, kind=kind))


# ── Every template re-makes its own run (no false "changed") ─────────────────

@pytest.mark.parametrize("name", sorted(TEMPLATE_REGISTRY))
def test_every_template_revalidates_its_own_default_run(client, monkeypatch, name):
    run = _generate(client, name, {})
    [source] = classic_evidence.read(None, run["source_run_id"], "source")
    _release(monkeypatch)
    assert classic_evidence.revalidate(None, source) is not None, _revalidations()[0]["detail"]
