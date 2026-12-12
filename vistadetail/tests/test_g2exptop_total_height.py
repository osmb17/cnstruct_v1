"""G2 Expanded Inlet Top: Total Height -> D72G Table C row -> wall steel.

Boundary tests (just below / at / just above) around the table's breaks,
driven through the full template -> calculator path, checked against the
Table C already stored in web/caltrans_tables.py, plus proof that the Top
Slab Plan dimensions the SAME box height the engine used.

Encoded rule (inlet_wall_rules.rule_g2exptop_geometry / _verticals):
  H_box = Total Height (ft, bottom of box to top of grade); blank -> H
  H_box <= 8'-0"          -> lower row: verts #5 @ 5",   bodies H + 6"
  8'-0" < H_box (<= 20')  -> upper row: verts #6 @ 4.5", bodies H + 1'-0"
  over 20'-0"             -> upper row + "verify with the engineer" warning
  Horizontals are NOT row-driven (verified sheet, 2026-09-25).
"""
from __future__ import annotations

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from vistadetail.engine.rules import inlet_wall_rules as iwr

TPL = TEMPLATE_REGISTRY["G2 Expanded Inlet Top"]
# 5'-8" sq, T 9", H 5'-11" (the verified top). H alone is in the LOWER row.
BASE = {"x_dim_ft": 68/12, "y_dim_ft": 68/12, "wall_thick_in": 9,
        "wall_height_ft": 71/12, "grate_type": "Type 24", "num_structures": 1}
H_IN = 71.0
EIGHTH = 1/96          # 1/8" in feet


def _run(total=None, **over):
    raw = TPL.input_defaults()
    raw.update(BASE, **over)
    if total is not None:
        raw["total_height_ft"] = total
    log = ReasoningLogger(sheet=None)
    bars = generate_barlist(TPL, raw, log, call_ai=False)
    verts = {b.rule_mark: b for b in bars
             if b.source_rule == "rule_g2exptop_verticals"}
    warns = [ln[2] for ln in log._lines if ln[1] == "WARN"]
    return raw, bars, verts, warns


def _row_of(verts):
    sizes = {b.size for b in verts.values()}
    assert len(sizes) == 1, sizes
    size = sizes.pop()
    sp = "4.5" if all("@4.5oc" in b.notes for b in verts.values()) else (
         "5" if all("@5oc" in b.notes for b in verts.values()) else "?")
    return size, sp


LOW, HIGH = ("#5", "5"), ("#6", "4.5")


@pytest.mark.parametrize("label, total, row", [
    ("8'-0\" - 1\"",   8.0 - 1/12,     LOW),
    ("8'-0\" - 1/8\"", 8.0 - EIGHTH,   LOW),
    ("8'-0\" exact",   8.0,            LOW),     # <= 8'-0" is the lower row
    ("8'-0\" + 1/8\"", 8.0 + EIGHTH,   HIGH),
    ("8'-0\" + 1\"",   8.0 + 1/12,     HIGH),
    ("20'-0\" - 1\"",  20.0 - 1/12,    HIGH),
    ("20'-0\" exact",  20.0,           HIGH),
    ("20'-0\" + 1\"",  20.0 + 1/12,    HIGH),    # past the table: warns
])
def test_total_height_boundaries_pick_table_c_row(label, total, row):
    _, _, verts, warns = _run(total)
    assert set(verts) == {"V1", "V2"}
    assert _row_of(verts) == row, label
    body = H_IN + (12.0 if row == HIGH else 6.0)
    assert verts["V2"].length_in == pytest.approx(body)
    # Inside verts are H + 1'-0" in both rows since 2026-11-20 (Dane's email:
    # "2ft 6in tail if height is 1ft 6in"); the grate verts keep their row's body.
    from vistadetail.engine.bend_types import l_legs_as_written
    assert l_legs_as_written(verts["V1"])[1] == pytest.approx(H_IN + 12.0)
    assert verts["V1"].bend_type == "17"              # every right angle prints as type 17
    over_limit = any("20'-0\" limit" in w for w in warns)
    assert over_limit == (total * 12 > 240 + 1e-6), label


@pytest.mark.parametrize("total", [8.0 - 1/12, 8.0, 8.0 + EIGHTH, 8.0 + 1/12, 20.0])
def test_engine_row_matches_stored_caltrans_table(total):
    """Size/spacing and the break (H > 8.0) agree with web/caltrans_tables."""
    from web.caltrans_tables import TABLE_C, _lookup_table_c
    ref = _lookup_table_c("G2 Expanded Inlet", {"wall_height_ft": total})
    key = "high" if ref["_source"].endswith("H>8") else "low"
    size, sp = TABLE_C["G2"][key]["vert"]
    _, _, verts, _ = _run(total)
    assert _row_of(verts) == (size, f"{sp:g}")


def test_uses_total_height_not_wall_height():
    """H 1'-10" alone is the lower row; Total 8'-1" must move it up."""
    _, _, v_blank, _ = _run(None, wall_height_ft=22/12)
    _, _, v_total, _ = _run(8.0 + 1/12, wall_height_ft=22/12)
    assert _row_of(v_blank) == LOW
    assert _row_of(v_total) == HIGH
    # ...and a tall H does not override a short Total the other way round
    _, _, v, _ = _run(8.0, wall_height_ft=7.5)
    assert _row_of(v) == LOW


def test_blank_total_falls_back_to_h_with_warning():
    assert TPL.input_defaults().get("total_height_ft") is None   # no stale default
    _, _, v, warns = _run(None, wall_height_ft=8.0 + 1/12)
    assert _row_of(v) == HIGH                   # H 8'-1" picks the upper row
    assert any("Total Height not entered" in w for w in warns)


def test_feet_not_inches():
    """Total Height is in FEET: 8.0 is 8'-0" (lower row); 96 would be 96 ft."""
    h, entered = iwr.g2exptop_box_height(8.0, 71/12)
    assert (h, entered) == (8.0, True)
    assert not iwr.g2exptop_table_c_tall(h)
    assert iwr.g2exptop_table_c_tall(8.0 + EIGHTH)


def test_only_wall_verticals_move_with_the_row():
    base = lambda rows: sorted((r.source_rule, r.rule_mark, r.size, r.qty, r.length_in)
                               for r in rows
                               if r.source_rule != "rule_g2exptop_verticals")
    _, lo, _, _ = _run(8.0)
    _, hi, _, _ = _run(8.0 + EIGHTH)
    assert base(lo) == base(hi)


# ── Diagram: the Top Slab Plan dimensions the engine's H_box ─────────────────

def _diagram_texts(monkeypatch, raw):
    from web import diagram_gen as dg
    seen: list[str] = []

    def grab(fig, dpi=200):
        for ax in fig.axes:
            seen.extend(t.get_text() for t in ax.texts)
        import matplotlib.pyplot as plt
        plt.close(fig)
        return b"png"
    monkeypatch.setattr(dg, "_to_png", grab)
    assert dg.get_diagram_live("G2 Expanded Inlet Top", raw) == b"png"
    return seen


@pytest.mark.parametrize("total, shown", [
    (8.0, "8'-0\""), (8.0 + 1/12, "8'-1\""), (12.5, "12'-6\"")])
def test_diagram_total_height_equals_engine_value(monkeypatch, total, shown):
    from web.diagram_gen import _fmt_dim_value
    raw, *_ = _run(total)
    p = TPL.parse_and_validate(dict(raw))
    iwr.rule_g2exptop_geometry(p, ReasoningLogger(sheet=None))
    assert _fmt_dim_value("total_height_ft", p.h_box_ft) == shown
    texts = _diagram_texts(monkeypatch, raw)
    assert f"TOTAL HEIGHT\n{shown}" in texts


def test_diagram_blank_total_shows_label_only(monkeypatch):
    """Blank: TOTAL HEIGHT with no value; the engine still falls back to H."""
    raw, *_ = _run(None)
    texts = _diagram_texts(monkeypatch, raw)
    assert "TOTAL HEIGHT" in texts
    assert not any(t.startswith("TOTAL HEIGHT\n") for t in texts)
    assert not any(t.startswith("Total =") for t in texts)


def test_diagram_reads_the_engine_resolver(monkeypatch):
    """No private recalculation in the drawing: patch the engine resolver and
    the dimension follows it."""
    raw, *_ = _run(8.0)
    monkeypatch.setattr(iwr, "g2exptop_box_height", lambda tot, h: (13.25, True))
    texts = _diagram_texts(monkeypatch, raw)
    assert "TOTAL HEIGHT\n13'-3\"" in texts


# ── C-C uses the same resolved value as the engine and the Top plan ─────────

def _cc_texts(monkeypatch, raw):
    from web import diagram_gen as dg
    seen: list[str] = []
    spots: list[dict] = []
    real_hs = dg._hs

    def grab(fig, dpi=200):
        for ax in fig.axes:
            seen.extend(t.get_text() for t in ax.texts)
        import matplotlib.pyplot as plt
        plt.close(fig)
        return b"png"

    def hs(field, **kw):
        out = real_hs(field, **kw)
        if field == "total_height_ft":
            spots.append(out)
        return out
    monkeypatch.setattr(dg, "_to_png", grab)
    monkeypatch.setattr(dg, "_hs", hs)
    views = dict((v[0], v) for v in dg.get_section_views_live("G2 Expanded Inlet Top", raw))
    assert "Section C-C (D72B)" in views
    return seen, spots


@pytest.mark.parametrize("total, shown", [(8.0, "8'-0\""), (8.0 + 1/12, "8'-1\"")])
def test_cc_total_h_equals_engine_and_top(monkeypatch, total, shown):
    raw, *_ = _run(total)
    p = TPL.parse_and_validate(dict(raw))
    iwr.rule_g2exptop_geometry(p, ReasoningLogger(sheet=None))
    from web.diagram_gen import _fmt_dim_value
    assert _fmt_dim_value("total_height_ft", p.h_box_ft) == shown
    texts, spots = _cc_texts(monkeypatch, raw)
    assert f"Total H\n{shown}" in texts
    assert spots and all(s.get("value") == shown for s in spots)
    assert f"TOTAL HEIGHT\n{shown}" in _diagram_texts(monkeypatch, raw)


def test_cc_blank_total_shows_label_only(monkeypatch):
    raw, *_ = _run(None)
    texts, spots = _cc_texts(monkeypatch, raw)
    assert "Total H" in texts                               # label, no value
    assert "H" not in texts                                 # never the Top's H
    # click-to-edit prefill stays blank: the fallback is not "entered"
    assert spots and all(s.get("value", "") == "" for s in spots)


def test_cc_reads_the_engine_resolver(monkeypatch):
    raw, *_ = _run(8.0)
    monkeypatch.setattr(iwr, "g2exptop_box_height", lambda tot, h: (13.25, True))
    texts, _ = _cc_texts(monkeypatch, raw)
    assert "Total H\n13'-3\"" in texts


# ── API: the Classic form's string -> total_height_ft -> barlist ────────────

@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from api import db, history, main
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
    monkeypatch.setattr(db, "HAS_DB", False)
    return TestClient(main.app)


CLASSIC_FORM = {"x_dim_ft": "5'-8\"", "y_dim_ft": "5'-8\"", "wall_thick_in": "9",
                "wall_height_ft": "5'-11\"", "grate_type": "Type 24",
                "num_structures": "1"}


@pytest.mark.parametrize("typed, feet", [
    ("8'-0\"", 8.0), ("8'-1\"", 8.0 + 1/12), ("8' 1\"", 8.0 + 1/12),
    ("8'-0 1/8\"", 8.0 + EIGHTH), ("97\"", 8.0 + 1/12)])
def test_ft_in_parsing_binds_total_height_ft(typed, feet):
    from api.main import _build_params
    raw = _build_params(TPL, dict(CLASSIC_FORM, total_height_ft=typed))
    assert raw["total_height_ft"] == pytest.approx(feet)


def test_blank_and_missing_stay_blank():
    """Blank input and saved jobs without the key both stay None -- nothing
    is back-filled into total_height_ft."""
    from api.main import _build_params
    assert _build_params(TPL, dict(CLASSIC_FORM, total_height_ft=""))["total_height_ft"] is None
    assert _build_params(TPL, dict(CLASSIC_FORM))["total_height_ft"] is None


def _verts(resp):
    assert resp.status_code == 200, resp.text
    data = resp.json()
    vs = [b for b in data["bars"] if b["source_rule"] == "rule_g2exptop_verticals"]
    return {(b["size"], "@4.5oc" in b["notes"]) for b in vs}, data


def test_api_editing_total_height_changes_v1_v2(client):
    """Case A 8'-0" -> #5 @ 5; Case B, only Total Height changed to 8'-1" ->
    #6 @ 4.5. Same request shape the Classic form sends."""
    a, da = _verts(client.post("/api/generate", json={
        "template": "G2 Expanded Inlet Top",
        "inputs": dict(CLASSIC_FORM, total_height_ft="8'-0\"")}))
    b, db_ = _verts(client.post("/api/generate", json={
        "template": "G2 Expanded Inlet Top",
        "inputs": dict(CLASSIC_FORM, total_height_ft="8'-1\"")}))
    assert a == {("#5", False)}
    assert b == {("#6", True)}
    assert not any("Total Height not entered" in w for w in da["warnings"] + db_["warnings"])


def test_api_saved_job_without_total_height_still_generates(client):
    """An old saved run (no total_height_ft key) loads and falls back to H."""
    v, data = _verts(client.post("/api/generate", json={
        "template": "G2 Expanded Inlet Top", "inputs": dict(CLASSIC_FORM)}))
    assert v == {("#5", False)}
    assert any("Total Height not entered" in w for w in data["warnings"])
    assert "total_height_ft" not in data["source_inputs"]


@pytest.mark.parametrize("total", [10.0, None])
def test_plan_explains_heights_only_in_the_key(monkeypatch, total):
    """The old standalone H arrow/note is gone; H and TOTAL HEIGHT live only
    in the HEIGHTS (N.T.S.) key, H with its input value."""
    raw, *_ = _run(total)
    texts = _diagram_texts(monkeypatch, raw)
    assert not any("from top of existing" in t for t in texts)
    assert not any(t.startswith("H = ") for t in texts)
    assert "H\n5'-11\"" in texts
    assert "HEIGHTS (N.T.S.)" in texts
    assert {"TOP OF GRADE", "BOTTOM\nOF BOX"} <= set(texts)
    assert any(t.startswith("TOTAL HEIGHT") for t in texts)
