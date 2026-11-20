"""Circular Cage callout: eight real customer descriptions (2026-10-24).

The callout reader only fills form fields; the barlist still comes from the
validated Circular Cage engine. So every test here is one of:

  * what the reader filled (and what it refused to fill), per example;
  * parity: parsed fields and the same values typed by hand give the same
    barlist, row for row;
  * hand-checked barlists for the hole-size examples, so a reader change can
    never quietly move a ring count or a cut length;
  * G06 / G07 locked-input replays, unchanged.
"""

from __future__ import annotations

import contextlib
import io
import math

import pytest

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules.cage_lingo import parse_cage_lingo
from vistadetail.engine.rules.cage_rules import _LAP_FT
from vistadetail.engine.templates.cage import CageTemplate

EX = {
    1: "width cage 1-6’’ verticals 8 #5 @6’ tall, #3 rings with 4 in the top 12’’, "
       "and then after rings on 12’’oc",
    2: "cage hole 3’ wide by 7’ tall hole, 6#6 verts, and #4 rings 3 in top 5 inches, "
       "rest at 9oc.",
    3: "cage width 2’-6’’ by 5_6’’ tall, 4#4 verts, and #4 rings with 4 rings in the "
       "top 12 inches, and there after rings on the top 12 oc",
    4: "3-6’ wide cage by 10’ tall with 10#6 verticals and 2 #5 rings and the top 2 "
       "inches, and there after #5 rings at 6oc",
    5: "hole width 4’ wide by 8’ tall, 6#6 verticals and #5 rings with 3 rings in the "
       "top 9 inches and #5 rings at 12 inches on center there after",
    6: "hole width 1-6’’ by 3’ deep with 4#4 verticals and 2 #4 rings on top and bottom "
       "of the cage, 1#4 rings evenly spaced in the middle",
    7: "2’ wide hole, by 6’ tall hole with 6#5 verts and rings at 9 on center with 2 "
       "extra rings in the top 2 inches",
    8: "2 foot wide cage with and height 5’ cage, 4#5 verticals and #3 rings with 3 "
       "rings in the top 6 inches and there after #3 rings with 6oc",
}

# What each example verifiably says. hole = filled as the hole size; cage =
# stated as a CAGE size and held for confirmation (not filled).
EXPECT = {
    1: dict(dims=("cage", 1.5, 6.0), verts=(8, "#5"), ring="#3", sched="4@3, bal@12",
            top=(4, 12.0), rest=12.0),
    2: dict(dims=("hole", 3.0, 7.0), verts=(6, "#6"), ring="#4", sched="3@1.66667, bal@9",
            top=(3, 5.0), rest=9.0),
    3: dict(dims=("cage", 2.5, 5.5), verts=(4, "#4"), ring="#4", sched="4@3, bal@12",
            top=(4, 12.0), rest=12.0),
    4: dict(dims=("cage", 3.5, 10.0), verts=(10, "#6"), ring="#5", sched="2@1, bal@6",
            top=(2, 2.0), rest=6.0),
    5: dict(dims=("hole", 4.0, 8.0), verts=(6, "#6"), ring="#5", sched="3@3, bal@12",
            top=(3, 9.0), rest=12.0),
    6: dict(dims=("hole", 1.5, 3.0), verts=(4, "#4"), ring="#4", sched=None,
            top=(2, None), rest=None),
    7: dict(dims=("hole", 2.0, 6.0), verts=(6, "#5"), ring=None, sched="2@1, bal@9",
            top=(2, 2.0), rest=9.0),
    8: dict(dims=("cage", 2.0, 5.0), verts=(4, "#5"), ring="#3", sched="3@2, bal@6",
            top=(3, 6.0), rest=6.0),
}


def _p(n, **kw):
    return parse_cage_lingo(EX[n], **kw)


def _confirm(r, cid):
    return next((c for c in r["needs_confirmation"] if c["id"] == cid), None)


def _bars(inputs):
    t = CageTemplate()
    raw = {f.name: f.default for f in t.inputs if f.default is not None}
    raw.update(inputs)
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, ReasoningLogger(sheet=None), call_ai=False)
    return [(b.mark, b.size, b.qty, round(b.length_in, 4), b.shape, b.bend_type,
             b.leg_a_in, b.leg_b_in, b.leg_c_in, b.leg_g_in, b.leg_k_in, b.leg_o_in,
             b.notes) for b in bars]


def _roles(inputs):
    """Rows by role. The calculator renames marks (V1 -> S400 ...), so key by shape."""
    out = {}
    for b in _bars(inputs):
        role = {"Str": "V", "Rng": "H", "SPI": "H", "U": "B", "Z": "B"}[b[4]]
        out[role] = b
    return out


# ---------------------------------------------------------------------------
# 1-6. Per-example reading
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n", sorted(EX))
class TestCustomerExamples:

    def test_dimensions(self, n):
        kind, w, h = EXPECT[n]["dims"]
        r = _p(n)
        f = r["fields"]
        if kind == "hole":
            assert (f["hole_diameter_ft"], f["cage_depth_ft"]) == (w, h)
            assert _confirm(r, "cage_dims") is None
        else:
            # A cage size is never silently used as the hole size.
            assert "hole_diameter_ft" not in f and "cage_depth_ft" not in f
            c = _confirm(r, "cage_dims")
            as_hole, as_cage = (o["fields"] for o in c["options"])
            assert as_hole == {"hole_diameter_ft": w, "cage_depth_ft": h}
            # cage size + 2 x 3" cover, + 3" top + 3" bottom clearance (form defaults)
            assert as_cage == {"hole_diameter_ft": round(w + 0.5, 4),
                               "cage_depth_ft": round(h + 0.5, 4)}

    def test_vertical_bars(self, n):
        f = _p(n)["fields"]
        assert (f["vert_count"], f["vert_bar_size"]) == EXPECT[n]["verts"]

    def test_ring_size(self, n):
        r = _p(n)
        ring = EXPECT[n]["ring"]
        if ring:
            assert r["fields"]["ring_bar_size"] == ring       # never the verts' size
        else:
            # Example 7 never states a ring size: not invented, reported missing.
            assert "ring_bar_size" not in r["fields"]
            assert any(m["field"] == "ring_bar_size" for m in r["missing"])

    def test_top_zone_is_a_count_within_a_depth(self, n):
        """'3 rings in the top 6 inches' is 3 rings, not rings 6" apart."""
        plan = _p(n)["ring_plan"]
        count, within = EXPECT[n]["top"]
        assert plan["top"]["count"] == count
        if within is not None:
            assert plan["top"]["within_in"] == within
            assert "spacing_in" not in plan["top"]

    def test_regular_spacing_and_engine_schedule(self, n):
        r = _p(n)
        sched, rest = EXPECT[n]["sched"], EXPECT[n]["rest"]
        if sched is None:
            assert "ring_schedule" not in r["fields"]
        elif n == 7:
            # "extra" rings: held for confirmation, offered as the one reading
            # the engine can place; never filled silently.
            assert "ring_schedule" not in r["fields"]
            assert _confirm(r, "extra_rings")["options"][0]["fields"] == {"ring_schedule": sched}
            assert r["ring_plan"]["middle"] == {"spacing_in": rest}
        else:
            assert r["fields"]["ring_schedule"] == sched
            assert r["ring_plan"]["middle"] == {"spacing_in": rest}
            assert r["ring_plan"]["representable"] is True

    def test_nothing_left_unread(self, n):
        assert _p(n)["unparsed"] == ""

    def test_repeated_parsing_is_identical(self, n):
        assert _p(n) == _p(n)


def test_example6_top_bottom_and_middle_kept_separate():
    r = _p(6)
    plan = r["ring_plan"]
    assert plan["top"] == {"count": 2}
    assert plan["bottom"] == {"count": 2}
    assert plan["middle"] == {"evenly_spaced_count": 1}
    assert plan["total_rings"] == 5 and plan["representable"] is False
    c = _confirm(r, "ring_schedule")
    assert c and "cannot place" in c["message"] and "EACH" in c["message"]
    assert "ring_schedule" not in r["fields"]          # engine schedule not invented


def test_example7_extra_rings_require_confirmation():
    """"extra" stays meaningful: the engine cannot tell whether the 2 rings are
    the top zone or additional to the @9 rings, so nothing is filled."""
    r = _p(7)
    assert "ring_schedule" not in r["fields"]
    assert r["ring_plan"]["top"] == {"count": 2, "within_in": 2.0, "extra": True}
    assert r["ring_plan"]["pending"] == "extra_rings"
    c = _confirm(r, "extra_rings")
    assert '"2 extra rings in the top 2 inches"' in c["message"]
    assert "in addition to the regular rings @9" in c["message"]
    # only the reading the engine can place is offered as a button
    (opt,) = c["options"]
    assert opt["label"].startswith("They are the top zone")
    rows = _roles({**r["fields"], **opt["fields"], "ring_bar_size": "#4"})
    run = 6 * 12 - 6                                   # 66" vertical run
    assert rows["H"][2] == 2 + math.floor((run - 1) / 9)   # 9: the 2 are not counted twice


def test_extra_rings_top_and_bottom_is_still_the_engine_rule():
    """The established phrase keeps its engine meaning (2 at each end)."""
    f = parse_cage_lingo('3 ft dia x 12 ft deep, 10-#6 vert, #4 ties @9 oc, '
                         '2 extra rings top and bottom')["fields"]
    assert f["ring_schedule"] == "2 extra rings top and bottom, bal@9"


def test_example4_typo_and_the_top_is_reported():
    assert any('"rings in the top"' in n for n in _p(4)["notes"])


def test_shorthand_feet_inches_are_reported():
    notes = " | ".join(_p(1)["notes"] + _p(3)["notes"] + _p(4)["notes"])
    for bit in ("1'-6\"", "5'-6\"", "3'-6\""):
        assert bit in notes, bit


def test_cage_size_option_uses_the_forms_cover_and_clearances():
    r = _p(8, current={"cover_in": 4, "top_clear_in": 2, "bot_clear_in": 3})
    as_cage = _confirm(r, "cage_dims")["options"][1]["fields"]
    assert as_cage == {"hole_diameter_ft": round(2 + 8 / 12, 4),
                       "cage_depth_ft": round(5 + 5 / 12, 4)}


# ---------------------------------------------------------------------------
# 7-8. Ambiguity and missing information
# ---------------------------------------------------------------------------

def test_spacing_vs_count_within_depth_are_different_readings():
    within = parse_cage_lingo('30" dia hole 5\' deep, 3 #3 rings in the top 6 inches, rest @12 oc')
    apart  = parse_cage_lingo('30" dia hole 5\' deep, 3 #3 rings @6 oc top, rest @12 oc')
    assert within["fields"]["ring_schedule"] == "3@2, bal@12"
    assert apart["fields"]["ring_schedule"] == "3@6, bal@12"


def test_bottom_zone_is_held_not_placed():
    r = parse_cage_lingo('24" dia hole 6\' deep, 6 #5 verts, #4 rings @12 oc, '
                         '3 #4 rings in the bottom 6 inches')
    assert "ring_schedule" not in r["fields"]
    assert r["ring_plan"]["bottom"] == {"count": 3, "within_in": 6.0}
    assert _confirm(r, "ring_schedule")


def test_missing_required_inputs_are_listed_not_defaulted():
    r = parse_cage_lingo("6 #5 verts")
    missing = {m["field"] for m in r["missing"]}
    assert missing == {"hole_diameter_ft", "cage_depth_ft", "ring_bar_size", "ring_schedule"}
    assert set(r["fields"]) == {"vert_count", "vert_bar_size"}


def test_hole_subject_still_fills_directly():
    f = parse_cage_lingo('24" Diameter Concrete Pier, 5\' Emb., (6) #5 Vertical Bars, '
                         '#3 Rings @ 12" O.C., (3) #3 Rings @ 3" O.C. Top')["fields"]
    assert (f["hole_diameter_ft"], f["cage_depth_ft"]) == (2.0, 5.0)
    assert f["ring_schedule"] == "3@3, bal@12"


# ---------------------------------------------------------------------------
# 10-11. Manual edits after parsing, and barlist parity
# ---------------------------------------------------------------------------

def test_manual_edits_after_parsing_are_what_generates():
    """Apply fills the form; a later hand edit wins and changes only its field."""
    form = {f.name: f.default for f in CageTemplate().inputs if f.default is not None}
    form.update(_p(5)["fields"])
    form["vert_count"] = 8                               # detailer edits the count
    rows = _roles(form)
    assert rows["V"][2] == 8
    assert rows["H"][2] == 10                           # rings untouched


def test_reapplying_does_not_touch_fields_the_callout_omits():
    form = {"top_clear_in": 2.0, "brace_count": 0.0, "ring_bar_size": "#6"}
    for _ in range(2):
        form.update(_p(7)["fields"])
    assert form["top_clear_in"] == 2.0 and form["brace_count"] == 0.0
    assert form["ring_bar_size"] == "#6"                 # Ex 7 states no ring size


# Each example, resolved the way a detailer would answer the prompts
# ("hole size"; ring size #4 for Example 7), against the same values typed by
# hand -- including the schedule typed in shop lingo in the Ring Schedule box.
MANUAL = {
    1: dict(hole_diameter_ft=1.5, cage_depth_ft=6, vert_count=8, vert_bar_size="#5",
            ring_bar_size="#3", ring_schedule="4 #3 rings in the top 12in, #3 rings @12oc"),
    2: dict(hole_diameter_ft=3, cage_depth_ft=7, vert_count=6, vert_bar_size="#6",
            ring_bar_size="#4", ring_schedule="3 #4 rings in the top 5in, #4 rings @9oc"),
    3: dict(hole_diameter_ft=2.5, cage_depth_ft=5.5, vert_count=4, vert_bar_size="#4",
            ring_bar_size="#4", ring_schedule="4 #4 rings in the top 12in, #4 rings @12oc"),
    4: dict(hole_diameter_ft=3.5, cage_depth_ft=10, vert_count=10, vert_bar_size="#6",
            ring_bar_size="#5", ring_schedule="2 #5 rings in the top 2in, #5 rings @6oc"),
    5: dict(hole_diameter_ft=4, cage_depth_ft=8, vert_count=6, vert_bar_size="#6",
            ring_bar_size="#5", ring_schedule="3 #5 rings in the top 9in, #5 rings @12oc"),
    7: dict(hole_diameter_ft=2, cage_depth_ft=6, vert_count=6, vert_bar_size="#5",
            ring_bar_size="#4", ring_schedule="2 rings in the top 2in, rings @9oc"),
    8: dict(hole_diameter_ft=2, cage_depth_ft=5, vert_count=4, vert_bar_size="#5",
            ring_bar_size="#3", ring_schedule="3 #3 rings in the top 6in, #3 rings @6oc"),
}


@pytest.mark.parametrize("n", sorted(MANUAL))
def test_parsed_and_manual_inputs_give_identical_barlists(n):
    r = _p(n)
    parsed = dict(r["fields"])
    c = _confirm(r, "cage_dims")
    if c:
        parsed.update(c["options"][0]["fields"])          # "treat as hole size"
    if n == 7:
        parsed.update(_confirm(r, "extra_rings")["options"][0]["fields"])
        parsed["ring_bar_size"] = "#4"                     # the missing size, picked
    assert _bars(parsed) == _bars(MANUAL[n])


# Hand-checked from the engine's documented formulas (cage_rules docstring):
# verts = depth - 3 - 3; ring OD = hole - 6; T3 ring = pi*OD + default lap;
# first ring at the top; balance = floor((run - last top ring) / spacing).
@pytest.mark.parametrize("n,v1,h1_qty,h1_size,h1_len,b1_len", [
    (2, (6, "#6", 78.0),  3 + math.floor((78 - 10 / 3) / 9), "#4", math.pi * 30 + _LAP_FT * 12, 29 + 24),
    (5, (6, "#6", 90.0),  3 + math.floor((90 - 6) / 12),     "#5", math.pi * 42 + _LAP_FT * 12, 41 + 24),
])
def test_hole_examples_hand_checked(n, v1, h1_qty, h1_size, h1_len, b1_len):
    rows = _roles(_p(n)["fields"])
    assert rows["V"][1:4] == (v1[1], v1[0], v1[2])
    assert (rows["H"][1], rows["H"][2]) == (h1_size, h1_qty)
    assert rows["H"][3] == pytest.approx(h1_len, abs=1e-3)
    assert rows["B"][3] == pytest.approx(b1_len)


# ---------------------------------------------------------------------------
# 12. G06 / G07 locked inputs (blind reproduction, 2026-10-08): unchanged
# ---------------------------------------------------------------------------

G06 = dict(hole_diameter_ft=2.5, cage_depth_ft=10, vert_bar_size="#4", vert_count=18,
           top_clear_in=2, bot_clear_in=3, cover_in=3, ring_bar_size="#4",
           transverse_type="Spiral", ring_spacing_in=3, spiral_end_turns=1.5)


def test_g06_locked_inputs_unchanged():
    rows = _roles(G06)
    assert rows["V"][1:4] == ("#4", 18, 115.0)                       # 9'-7"
    sp = rows["H"]
    assert (sp[1], sp[2], sp[4]) == ("#4", 1, "SPI")
    assert (sp[6], sp[7], sp[8]) == (115.0, 24.0, 3.0)                # A height, B OD, C pitch
    assert rows["B"][1:5] == ("#4", 2, 47.0, "U")                    # 401: 1'-0" + 1'-11" + 1'-0"


def test_g06_callout_reaches_the_same_barlist():
    r = parse_cage_lingo('30" dia hole 10\' deep, 18 #4 verts, #4 spiral @ 3" pitch')
    form = dict(r["fields"], top_clear_in=2, bot_clear_in=3, spiral_end_turns=1.5)
    assert _bars(form) == _bars(G06)


def test_g07_rectangular_locked_inputs_unchanged():
    from vistadetail.engine.templates.rectangular_cage import RectangularCageTemplate
    g07 = dict(section_width_in=30, section_depth_in=30, cage_length_ft=5.25,
               long_bar_size="#6", long_count=12, tie_bar_size="#4", tie_spacing_in=12,
               cover_in=3, tie_ear_in=3, tie_bend_type="T2", brace_count=0,
               has_confinement_zone=1)
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(RectangularCageTemplate(), g07, ReasoningLogger(None),
                                call_ai=False)
    rows = {b.mark: b for b in bars}
    assert (rows["S600"].qty, rows["S600"].length_in) == (12, 57.0)  # 12 #6 @ 4'-9"
    assert rows["400"].qty == 7                                        # 7 #4 ties


# ---------------------------------------------------------------------------
# API: the callout route and the simplified form schema
# ---------------------------------------------------------------------------

def test_callout_route_passes_only_cover_and_clearances():
    from api.main import CageCalloutRequest, cage_callout
    r = cage_callout(CageCalloutRequest(text=EX[8], current={
        "cover_in": 4, "top_clear_in": 2, "bot_clear_in": 3, "hole_diameter_ft": 99}))
    (item,) = [c for c in r["needs_confirmation"] if c["id"] == "cage_dims"]
    assert item["options"][1]["fields"]["hole_diameter_ft"] == round(2 + 8 / 12, 4)
    assert "hole_diameter_ft" not in r["fields"]
    # an old client (text only) still works
    assert cage_callout(CageCalloutRequest(text=EX[5]))["fields"]["hole_diameter_ft"] == 4.0


def test_circular_cage_form_shows_the_demo_fields_and_keeps_the_rest():
    from api.main import get_template
    inputs = {d["name"]: d for d in get_template("Circular Cage")["inputs"]}
    visible = [n for n, d in inputs.items() if not d["advanced"]]
    assert visible == ["description", "cage_depth_ft", "hole_diameter_ft",
                       "vert_bar_size", "vert_count", "top_clear_in", "bot_clear_in",
                       "transverse_type", "ring_bar_size", "ring_schedule", "brace_type"]
    for n in ("top_clear_in", "bot_clear_in", "transverse_type", "brace_type"):
        assert inputs[n]["group"] == "Additional Configuration"
    # every engine input is still in the schema (Advanced), none removed
    assert set(inputs) == {f.name for f in CageTemplate().inputs}
    assert inputs["cover_in"]["advanced"] and inputs["ring_spacing_in"]["advanced"]
