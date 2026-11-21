"""
Whole-job PDF export (Stages B + C): package assembly, job-wide marks, the
combined PDF and its audit record.

Synthetic job only: template defaults for G2 Inlet, Straight Headwall (twice,
as two instances) and Junction Structure, saved under one Project + Job #.
Runs through the real API (TestClient) on an isolated SQLite store.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import re
from dataclasses import asdict

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")
pypdf = pytest.importorskip("pypdf", reason="pypdf not installed")

from fastapi.testclient import TestClient  # noqa: E402

from api import classic_evidence, db, history, main  # noqa: E402
from api.auth import require_user  # noqa: E402

JOB = {"Project": "Synthetic Job A", "Job #": "T-100", "Detailer": "QA"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _generate(client, template, inputs=None):
    r = client.post("/api/generate", json={"template": template, "inputs": inputs or {}})
    assert r.status_code == 200, r.text
    return r.json()


def _save(client, template, run, inputs=None, run_id=None, job=JOB):
    body = {"template": template, "inputs": inputs or {}, "job_info": job,
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"], "source_run_id": run["source_run_id"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _approve(client, template, run, bars, run_id=None, inputs=None, job=JOB):
    # Review & Correct: DRAFT rows are struck before approval (DRAFT gate)
    bars = [b for b in bars if not str(b.get("review_flag") or "").lstrip().upper().startswith("DRAFT")]
    body = {"template": template, "inputs": inputs or {}, "job_info": job, "bars": bars,
            "edited_by": "QA", "source_run_id": run["source_run_id"],
            "source_input_revision": run["source_input_revision"],
            "mark_count": run["mark_count"], "total_bars": run["total_bars"],
            "total_weight_lb": run["total_weight_lb"]}
    if run_id is not None:
        body["run_id"] = run_id
    r = client.post("/api/history/approve", json=body)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def job(client):
    """Four instances in one job: G2 Inlet (edited/added/deleted rows),
    Straight Headwall x2, Junction Structure; all approved."""
    out = {}
    g2 = _generate(client, "G2 Inlet")
    out["g2"] = _save(client, "G2 Inlet", g2)
    bars = copy.deepcopy(g2["bars"])
    bars[0]["qty"] = bars[0]["qty"] + 3                       # edited
    added = copy.deepcopy(bars[1])
    added.pop("source_row_id")
    added["mark"] = "EXTRA"
    added["qty"] = 2
    removed = bars.pop()                                      # deleted
    bars.append(added)                                        # added
    _approve(client, "G2 Inlet", g2, bars)
    out["g2_rows"], out["g2_removed"] = bars, removed

    hw = _generate(client, "Straight Headwall")
    out["hw1"] = _save(client, "Straight Headwall", hw)
    _approve(client, "Straight Headwall", hw, hw["bars"], run_id=out["hw1"])
    out["hw2"] = client.post(f"/api/history/{out['hw1']}/duplicate").json()["id"]
    hw2 = _generate(client, "Straight Headwall", {"wall_height_ft": 6})
    _save(client, "Straight Headwall", hw2, {"wall_height_ft": 6}, run_id=out["hw2"])
    _approve(client, "Straight Headwall", hw2, hw2["bars"], run_id=out["hw2"], inputs={"wall_height_ft": 6})

    js = _generate(client, "Junction Structure")
    out["js"] = _save(client, "Junction Structure", js)
    _approve(client, "Junction Structure", js, js["bars"])

    labels = {"g2": ("G2-1 at Sta 10+00", "045", "A"), "hw1": ("HW north", "046", "B"),
              "hw2": ("HW south", "046", "C"), "js": ("JS-1", "047", "")}
    for key, (label, bid, sub) in labels.items():
        r = client.patch(f"/api/history/{out[key]}/meta",
                         json={"structure_label": label, "bid_item": bid, "sub_code": sub})
        assert r.status_code == 200
    out["order"] = [out["g2"], out["hw1"], out["hw2"], out["js"]]
    return out


def _package_body(job, order=None):
    return {"project": JOB["Project"], "job_number": JOB["Job #"],
            "run_ids": order if order is not None else job["order"]}


def _approved_payloads():
    return sorted(json.dumps(r, sort_keys=True) for r in classic_evidence.read(None, kind="approved"))


# ── listing / eligibility ────────────────────────────────────────────────────

def test_job_lists_every_instance_with_eligibility(client, job):
    r = client.get("/api/jobs/package", params={"project": JOB["Project"], "job_number": JOB["Job #"]})
    assert r.status_code == 200, r.text
    rows = {s["run_id"]: s for s in r.json()["structures"]}
    assert set(rows) == set(job["order"])
    assert all(s["eligible"] for s in rows.values())
    assert len({s["structure_instance_id"] for s in rows.values()}) == 4
    assert rows[job["hw2"]]["duplicated_from"] == rows[job["hw1"]]["structure_instance_id"]


# ── preview: marks, calculations, approved rows ──────────────────────────────

def test_preview_marks_are_unique_and_follow_package_order(client, job):
    r = client.post("/api/jobs/package/preview", json=_package_body(job))
    assert r.status_code == 200, r.text
    p = r.json()
    marks = [m for s in p["structures"] for m in s["marks"]]
    assert len(marks) == len(set(marks))
    assert [s["run_id"] for s in p["structures"]] == job["order"]
    assert len(p["mark_map"]) == len(marks)
    assert {m["structure_instance_id"] for m in p["mark_map"]} == {s["structure_instance_id"] for s in p["structures"]}
    # Order matters: reversing the package renumbers, never collides.
    r2 = client.post("/api/jobs/package/preview", json=_package_body(job, list(reversed(job["order"]))))
    marks2 = [m for s in r2.json()["structures"] for m in s["marks"]]
    assert len(marks2) == len(set(marks2)) and marks2 != marks


def test_package_rows_are_the_approved_rows_with_only_marks_changed(client, job):
    body = _package_body(job)
    req = main.JobPackageRequest(**body)
    package = main._build_job_package(req, None)
    for s in package.structures:
        run = main._load_structure(None, s.run_id)
        approved = run["approved"]
        bars, _rec = classic_evidence.resolve(None, s.template_name, run["inputs"], approved["source_run_id"],
                                              approved["source_input_revision"], approved["rows"])
        assert len(bars) == len(s.bars)
        for before, after in zip(bars, s.bars):
            a, b = asdict(before), asdict(after)
            a.pop("mark"), b.pop("mark")
            assert a == b                                     # qty, size, legs, length, flags, provenance
    g2 = package.structures[0]
    assert g2.bars[0].qty == job["g2_rows"][0]["qty"]                     # edited qty kept
    assert any(b.source_row_id is None for b in g2.bars)                  # added row kept
    assert job["g2_removed"]["source_row_id"] not in {b.source_row_id for b in g2.bars}   # deleted stays out
    assert "EXTRA" in g2.original_marks


def test_combined_weight_matches_each_structures_pdf_takeoff(client, job):
    from web.pdf_gen import takeoff_by_size
    package = main._build_job_package(main.JobPackageRequest(**_package_body(job)), None)
    combined = {r["size"]: r for r in takeoff_by_size([b for s in package.structures for b in s.bars])}
    per = {}
    for s in package.structures:
        for r in takeoff_by_size(s.bars):
            per[r["size"]] = per.get(r["size"], 0.0) + r["weight_lb"]
    assert set(per) == set(combined)
    for size, w in per.items():
        assert combined[size]["weight_lb"] == pytest.approx(w, abs=1e-6)
    # Renumbering cannot move weight: same takeoff as the un-renumbered approved rows.
    g2 = package.structures[0]
    run = main._load_structure(None, g2.run_id)
    a = run["approved"]
    original, _ = classic_evidence.resolve(None, g2.template_name, run["inputs"], a["source_run_id"],
                                           a["source_input_revision"], a["rows"])
    assert takeoff_by_size(original) == takeoff_by_size(g2.bars)


# ── blocking ────────────────────────────────────────────────────────────────

def test_stale_or_unapproved_structures_block_with_a_reason(client, job):
    # Regenerate + autosave the junction structure: its approval is now superseded.
    js = _generate(client, "Junction Structure", {"hb_ft": 6.0})
    _save(client, "Junction Structure", js, {"hb_ft": 6.0})
    # A fresh, never-approved instance.
    new = client.post(f"/api/history/{job['hw1']}/duplicate").json()["id"]
    r = client.post("/api/jobs/package/preview", json=_package_body(job, job["order"] + [new]))
    assert r.status_code == 422
    problems = r.json()["detail"]["problems"]
    reasons = {p["run_id"]: p["reason"] for p in problems}
    assert "out of date" in reasons[job["js"]]
    assert "not approved" in reasons[new]
    assert client.post("/api/export/job-pdf", json=_package_body(job, job["order"] + [new])).status_code == 422


def test_foreign_or_out_of_job_structures_are_refused(client, job):
    other = _generate(client, "Straight Headwall")
    elsewhere = _save(client, "Straight Headwall", other, job={**JOB, "Job #": "T-999"})
    r = client.post("/api/jobs/package/preview", json=_package_body(job, [job["g2"], elsewhere]))
    assert r.status_code == 422 and "different job" in json.dumps(r.json())
    assert client.post("/api/jobs/package/preview", json=_package_body(job, [job["g2"], job["g2"]])).status_code == 422
    assert client.post("/api/jobs/package/preview", json=_package_body(job, [987654])).status_code == 422
    # Another user: their evidence store holds none of these approvals.
    main.app.dependency_overrides[require_user] = lambda: "someone-else"
    r = client.post("/api/export/job-pdf", json=_package_body(job))
    assert r.status_code == 422
    assert all("approval" in p["reason"] for p in r.json()["detail"]["problems"])


# ── the PDF and its audit record ─────────────────────────────────────────────

def test_job_pdf_cover_marks_tags_and_sheet_numbers(client, job, monkeypatch):
    import web.pdf_shopdrawings as shop
    tagged = []
    real = shop.TaggedDiagram

    class Spy(real):
        def __init__(self, png, zones, tags, *a, **k):
            tagged.extend(bar for _zone, bar, _note in tags)
            super().__init__(png, zones, tags, *a, **k)

    monkeypatch.setattr(shop, "TaggedDiagram", Spy)
    approved_before = _approved_payloads()
    r = client.post("/api/export/job-pdf", json=_package_body(job))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="T-100_Synthetic_Job_A_job_barlist.pdf"' in r.headers["content-disposition"]

    preview = client.post("/api/jobs/package/preview", json=_package_body(job)).json()
    job_marks = {m for s in preview["structures"] for m in s["marks"]}

    # Every shop-sheet tag prints its bar's job mark (never a per-structure one).
    assert tagged
    assert {b.mark for b in tagged} <= job_marks
    package = main._build_job_package(main.JobPackageRequest(**_package_body(job)), None)
    expected = {(b.source_run_id, b.source_row_id): b.mark
                for s in package.structures for b in s.bars if b.source_row_id}
    for b in tagged:
        if b.source_row_id:
            assert b.mark == expected[(b.source_run_id, b.source_row_id)]
    renumbered = [s for s in package.structures if [b.mark for b in s.bars] != s.original_marks]
    assert renumbered                                # the later structures really were renumbered

    reader = pypdf.PdfReader(io.BytesIO(r.content))
    pages = [p.extract_text() or "" for p in reader.pages]
    n = len(pages)
    for i, text in enumerate(pages, 1):
        assert f"Sheet {i} of {n}" in text, (i, text[-200:])
    cover = pages[0]
    for label in ("STRUCTURE INDEX", "COMBINED MATERIAL TAKEOFF", "G2-1 at Sta 10+00", "HW north",
                  "HW south", "JS-1", "045", "046", "047"):
        assert label in cover, label
    # Each structure section names itself in its header and footer.
    body = "\n".join(pages[1:])
    for label in ("Structure", "Bid item", "Sub code", "HW south"):
        assert label in body
    # Every shop sheet names its structure instance in the sheet header.
    shop_pages = [t for t in pages[1:] if "MARK" not in t and "TAKEOFF" not in t]
    assert shop_pages
    for t in shop_pages:
        assert re.search(r"\b[1-4]\. (G2-1 at Sta 10\+00|HW north|HW south|JS-1)\b", t), t[:200]
    assert any("Bid 046 / Sub C" in t and "3. HW south" in t for t in shop_pages)
    # The barlist tables carry the job marks.
    found = set(re.findall(r"\bS?\d{3,5}\b", body))
    assert {m for m in job_marks if len(m) <= 6} & found

    # Audit record: identities, mark map, fingerprint; approvals untouched.
    rec_id = r.headers["X-CNSTRUCT-Evidence-ID"]
    (rec,) = classic_evidence.read(None, rec_id, "job_export")
    assert rec["artifact_sha256"] == hashlib.sha256(r.content).hexdigest()
    assert [s["structure_instance_id"] for s in rec["structures"]] == \
        [s["structure_instance_id"] for s in preview["structures"]]
    assert all(s["approved_id"] for s in rec["structures"])
    assert len(rec["mark_map"]) == sum(s["row_count"] for s in rec["structures"])
    assert {"structure_instance_id", "original_mark", "exported_mark"} <= set(rec["mark_map"][0])
    assert _approved_payloads() == approved_before


def test_single_structure_pdf_is_unchanged_by_the_story_mode():
    """make_pdf's default path builds exactly what it did; story mode returns
    the same flowables without building."""
    from reportlab import rl_config
    from web.pdf_gen import make_pdf
    tpl = main._resolve_registry_name("Straight Headwall")
    bars, params, _ = main._generate_bars(tpl, {}, False)
    old = rl_config.invariant
    rl_config.invariant = 1
    try:
        a = make_pdf(bars, tpl.name, dict(JOB), params, tpl)
        b = make_pdf(bars, tpl.name, dict(JOB), params, tpl, extra_meta=None)
    finally:
        rl_config.invariant = old
    assert a == b
    story = make_pdf(bars, tpl.name, dict(JOB), params, tpl, as_story=True)
    assert isinstance(story, list) and story


# ── cover summaries: instance numbering and weight tables ───────────────────

def test_instance_titles_number_unlabelled_repeats_only():
    from types import SimpleNamespace as NS
    from web.pdf_job import instance_titles
    s = lambda tpl, label="": NS(template_name=tpl, label=label)
    assert instance_titles([s("G2 Inlet"), s("Straight Headwall"), s("G2 Inlet"), s("G2 Inlet", "North")]) == \
        ["G2 Inlet (1 of 2)", "Straight Headwall", "G2 Inlet (2 of 2)", "North"]
    assert instance_titles([s("G2 Inlet")]) == ["G2 Inlet"]
    assert instance_titles([]) == []


@pytest.fixture()
def unlabelled_job(client):
    """Two unlabelled G2 Inlets and a headwall with a bid item: the case where
    two cover rows would otherwise read the same."""
    out = []
    g2 = _generate(client, "G2 Inlet")
    first = _save(client, "G2 Inlet", g2)
    _approve(client, "G2 Inlet", g2, g2["bars"], run_id=first)
    second = client.post(f"/api/history/{first}/duplicate").json()["id"]
    g2b = _generate(client, "G2 Inlet", {"wall_height_ft": 5})
    _save(client, "G2 Inlet", g2b, {"wall_height_ft": 5}, run_id=second)
    _approve(client, "G2 Inlet", g2b, g2b["bars"], run_id=second, inputs={"wall_height_ft": 5})
    hw = _generate(client, "Straight Headwall")
    third = _save(client, "Straight Headwall", hw)
    _approve(client, "Straight Headwall", hw, hw["bars"], run_id=third)
    assert client.patch(f"/api/history/{third}/meta",
                        json={"structure_label": "", "bid_item": "046", "sub_code": ""}).status_code == 200
    out = [first, second, third]
    return out


def _cover_text(client, order):
    r = client.post("/api/export/job-pdf", json={"project": JOB["Project"], "job_number": JOB["Job #"],
                                                 "run_ids": order})
    assert r.status_code == 200, r.text
    reader = pypdf.PdfReader(io.BytesIO(r.content))
    return [p.extract_text() or "" for p in reader.pages]


def test_job_pdf_cover_numbers_repeated_structures_and_sums_weights(client, unlabelled_job):
    pages = _cover_text(client, unlabelled_job)
    cover = pages[0]
    preview = client.post("/api/jobs/package/preview", json={
        "project": JOB["Project"], "job_number": JOB["Job #"], "run_ids": unlabelled_job}).json()
    weights = [s["weight_lb"] for s in preview["structures"]]
    total = sum(r["weight_lb"] for r in preview["takeoff"])

    # Two unlabelled G2 Inlets are told apart everywhere the package names them.
    assert "G2 Inlet (1 of 2)" in cover and "G2 Inlet (2 of 2)" in cover
    body = "\n".join(pages[1:])
    assert "1. G2 Inlet (1 of 2)" in body and "2. G2 Inlet (2 of 2)" in body
    assert "3. Straight Headwall" in body

    # Structure index total, weight by size per structure, weight by bid item:
    # every total is the same takeoff the combined table already prints.
    for heading in ("STRUCTURE INDEX", "COMBINED MATERIAL TAKEOFF", "WEIGHT BY SIZE", "WEIGHT BY BID ITEM"):
        assert heading in cover, heading
    assert f"{total:,.1f}" in cover
    assert cover.count(f"{total:,.1f}") >= 3          # index total, combined total, by-size total
    for w in weights:
        assert f"{w:,.1f}" in cover
    assert "046" in cover and "No bid item" in cover
    g2_weight = weights[0] + weights[1]
    assert f"{g2_weight:,.1f}" in cover                # the two unassigned G2s roll up together
    assert f"{weights[2]:,.1f}" in cover


def test_job_pdf_cover_leaves_out_bid_items_when_none_are_set(client, job):
    for run_id in job["order"]:
        client.patch(f"/api/history/{run_id}/meta", json={"structure_label": "X", "bid_item": "", "sub_code": ""})
    cover = _cover_text(client, job["order"])[0]
    assert "WEIGHT BY SIZE" in cover
    assert "WEIGHT BY BID ITEM" not in cover


def test_job_pdf_cover_prints_customer_and_ship_to_only_when_given(client, job):
    body = _package_body(job)
    plain = client.post("/api/export/job-pdf", json=body)
    assert plain.status_code == 200, plain.text
    cover = pypdf.PdfReader(io.BytesIO(plain.content)).pages[0].extract_text() or ""
    assert "Customer" not in cover and "Ship to" not in cover

    # A pasted address arrives with line breaks; the cover prints one line.
    r = client.post("/api/export/job-pdf", json={**body, "customer": "  Synthetic Builders Inc ",
                                                 "ship_to": "100 Example Rd\nTestville, CA"})
    assert r.status_code == 200, r.text
    cover = pypdf.PdfReader(io.BytesIO(r.content)).pages[0].extract_text() or ""
    assert "Synthetic Builders Inc" in cover
    assert "100 Example Rd Testville, CA" in cover
    # Customer details label the package; they never change which bars are in it.
    assert len(r.content) != len(plain.content)
    assert client.post("/api/jobs/package/preview", json={**body, "customer": "X"}).json() == \
        client.post("/api/jobs/package/preview", json=body).json()
