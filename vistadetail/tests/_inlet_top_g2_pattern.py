"""Shared checks for the one-file-per-top tests of the DRAFT inlet tops
built on the G2 Inlet Top pattern (owner, 2026-11-22).

Not collected by pytest (leading underscore).  Each test_inlet_top_g2_<x>.py
file pins its own top's numbers and calls these checks.  Values are
synthetic: default inputs only, no job data.
"""
import contextlib
import io

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import is_draft_row
from vistadetail.engine.templates import TEMPLATE_REGISTRY

DECK_MARKS = {"A1", "B1", "RA1", "HP1", "HP2"}   # the G2 top's deck steel


def run(label, **over):
    t = TEMPLATE_REGISTRY[f"{label} Inlet Top"]
    raw = t.input_defaults()
    raw.update(over)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    return bars, {b.rule_mark: b for b in bars}, out.getvalue()


def check_full_draft_barlist(label, marks, vb):
    """Default top (H = 2'-0", the plan interior): every expected row, the
    G2 top's straight vertical at H + 1'-0", every row DRAFT (none on an
    approved top), no deck."""
    bars, by, log = run(label)
    assert set(by) == set(marks), sorted(by)
    size, qty = vb
    v = by["VB"]
    assert (v.size, v.qty, v.length_in, v.shape) == (size, qty, 24.0 + 12.0, "Str")
    assert not DECK_MARKS & set(by)
    assert "No deck steel" in log and "NOT generated" not in log
    from api.main import _approval_blockers
    from vistadetail.engine.rules.inlet_top_draft_rules import APPROVED_TOPS
    if label in APPROVED_TOPS:      # owner 2026-11-26: G-inlet tops approved
        for m, b in by.items():
            assert not is_draft_row(b), m
        assert "DRAFT" not in (_approval_blockers(bars) or "")
        return by
    for m, b in by.items():
        assert is_draft_row(b), m
    assert _approval_blockers(bars) == ""          # DRAFT rows approve (owner 2026-12-02)
    return by


def check_horizontals_g2_form(label):
    """Every horizontal is a U with 1'-0" legs at each end (type 17 after the
    relabel, except where the whole unit keeps its own type on purpose)."""
    _, by, _ = run(label)
    for m, b in by.items():
        if b.rule_mark in ("VB", "CV", "CL", "CH", "CS", "W6"):   # verticals / curb rows / W6 bars
            continue
        assert b.shape == "U", m
        legs = sorted(x for x in (b.leg_a_in, b.leg_b_in, b.leg_c_in,
                                  b.leg_d_in, b.leg_g_in) if x is not None)
        assert legs[:2] == [12.0, 12.0], (m, legs)


def check_vertical_follows_height_and_lap(label):
    _, tall, _ = run(label, wall_height_ft=4.0)
    assert tall["VB"].length_in == 48.0 + 12.0           # H + 1'-0"
    _, lap, _ = run(label, wall_height_ft=4.0, vert_lap_in=18)
    assert lap["VB"].length_in == 48.0 + 18.0            # entered lap wins
    assert lap["VB"].qty == tall["VB"].qty
