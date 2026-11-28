"""
Rule functions for the DRAFT inlet tops: GDO, GO, OS (2026-11-20), and
G1, G3, G5, G6, GT1-GT4, OL and GOL Inlet Top (later the same day).

A top built by itself on an existing box: the wall cage only, no bottom mat.
There is NO barlist and no standard detail for any of these tops, so nothing
here is a new engineering rule.  Each row comes out of the whole unit's own
wall rule (go_inlet_rules.py / os_inlet_rules.py), run over the top's height
and interior, and is then flagged DRAFT:

  Bar length   interior + 2T - 6"            (the whole-unit form, unchanged)
  Horizontals  the whole unit's two tiers: #5 @6oc through the top 2'-0",
               #4 below (GDO @6oc, GO @9oc, OS @8oc), 1'-0" corner legs
  Verticals    #4 @6oc all around, qty = round(perimeter / 6) + 2

Three things the whole units do not answer, and how each is handled:

  1. Interior.  The whole units have a fixed interior.  A top is ordered to
     the box it sits on, so both directions are inputs (defaults = the plan).
  2. A top shorter than 2'-0" has no room for the plan's 2'-0" band.  The band
     is clamped to the wall: one course per full 6", no below-top tier.  This
     follows the shallow-box clamp already used on the G2 (2026-08-11) but is
     NOT confirmed for these units.
  3. Vertical length.  The whole unit's leg runs into a bottom slab a top does
     not have.  Owner, 2026-11-22: build the tops the way the G2 Inlet Top is
     built.  The G2 top's grate-side vertical (rule_g2top_verticals, V2) is a
     STRAIGHT bar, H + 1'-0": the 1'-0" laps into the existing box.  Its
     inside vertical adds a 0'-10" foot that bends into the deck slab beside
     the grate.  None of these bodies has a deck (see "G2 pattern" below), so
     every wall is a grate-side wall: straight, H + 1'-0".  The lap is an
     input (default 1'-0", the G2 top's); an entered lap replaces it.

The OS whole unit measures its cage over H + 4"(rim) + 10"(slab).  A top has
no slab of its own, so the OS top runs the same rule over the top's height.

Every row carries a DRAFT review flag, which blocks approval and shop release,
except on the approved tops (APPROVED_TOPS: G1, G3, G5, G6, owner 2026-11-26).

G2 pattern (2026-11-22).  The G2 Inlet Top is: horizontals with 1'-0" legs
EE in the top 2'-0" band and below it; inside verticals (0'-10" foot +
H + 1'-0"); straight grate-side verticals (H + 1'-0"); A/B bars, outside right
angles and S6 hoops over the deck slab between the grate and the wall.  Here:

  Horizontals   already the G2 form in every whole unit (1'-0" corner legs EE,
                band + below-band tiers); the body's own sizes / spacings stay.
  Verticals     the G2 grate-side bar, at the body's own size / spacing /
                count: straight, H + lap (1'-0" default).
  Deck steel    A/B bars, right angles and hoops exist only where a deck slab
                spans from the wall to the grate (G2/G4: "gut" = X_int + T -
                grate - 5").  Every plan sheet here shows the opening closed by
                the grate or cover frame itself (key "cover" below), so the G2
                rule's own gate (gut <= 0 -> skipped) leaves them out.  Said in
                the log; listed as a Dane question, never added on a guess.

The second batch (G1/G3/G5/G6, GT1-GT4, OL/GOL) runs through the same
builder.  Each TOP_CFG entry names the whole unit's own horizontal rule and
the attributes that rule reads, so nothing is restated here:

  G1/G3/G5  _std_wall_horiz: #4 @6 top 2'-0" (TW/TL), #3 @6 below (HW/HL),
            verticals #3 @6 all around (round(perim/6) + 2).  Lengths
            interior + 2T - 6".  G1/G3: the curb rows are not emitted.  G5
            (owner 2026-11-25): its curb horizontal CH and the curved offset
            splice dowel CS ride along, as the whole unit emits them.
  G6        owner 2026-11-25: the G1/G3/G5 pattern (#4 @6 top 2'-0", #3 @6
            below, verticals #3 @6), lengths interior - 6" whole inch up
            (2'-6" U-bar body).  Interior defaults are the whole unit's own
            (2'-11 3/4" x L1 = 4'), the legacy model, not the D72B plan box.
  GT1-GT4   _gt_wall_bars #5 @6 both directions (HW/HL), one tier; verticals
            #5 @6 all around.  The curb rows the whole unit emits ride along
            flagged (GT1/GT2 pinned splice bars + "ADD" longitudinals, GT4
            T-driven L-bar + longitudinals) because the curb sits in the top
            band; GT3's curb vertical is a full-height extended wall vertical
            and is withheld with the verticals (its lap is the same unknown).
  OL/GOL    _box_bars (box walls only): #5 @6 top 2'-0" (HWT/HLT, one bar per
            course per direction), Table C below (HWB/HLB); verticals per
            Table C (OL #4 @6, GOL #5 @8).  The extension's steel is NOT in a
            top's list -- a Dane question (docs/ol_gol_inlet_dane_review.md).

Single-tier units (GT) have no 2'-0" band, so a short top is not clamped:
the whole unit's course formula is run at the top's height as it stands.
"""

from __future__ import annotations
import math
from typing import Callable
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules import g_type_inlet_rules as _g
from vistadetail.engine.rules import go_inlet_rules as _go
from vistadetail.engine.rules import gt_inlet_rules as _gt
from vistadetail.engine.rules import ol_gol_inlet_rules as _ol
from vistadetail.engine.rules import os_inlet_rules as _os
from vistadetail.engine.schema import BarRow, Params, fmt_inches

_BAND_IN: float = 24.0      # the plan's "TOP 2'-0"" band, every unit here
_BAND_SP: float = 6.0       # its spacing, every unit here

# Per unit: the plan interior, the nominal T, the whole unit's own horizontal
# rule, and its vertical size / spacing.  Nothing is restated: the rows come
# from `horiz`, the constants from the whole unit's module.
TOP_CFG: dict[str, dict] = {
    "GDO": dict(sheet="D72E", w_int=_go._GO_CFG["GDO"]["w_int"],
                l_int=_go._GO_L_INT, t_nom=_go._GO_CFG["GDO"]["t_nom"],
                horiz=lambda p, log: _go._go_horizontals(p, log, "GDO"),
                vert=(_go._VERT_SIZE, _go._VERT_SP),
                cover="D72E plan Type GDO: Type 24 grates and frame over the interior, curb opening on one side"),
    "GO":  dict(sheet="D72E", w_int=_go._GO_CFG["GO"]["w_int"],
                l_int=_go._GO_L_INT, t_nom=_go._GO_CFG["GO"]["t_nom"],
                horiz=lambda p, log: _go._go_horizontals(p, log, "GO"),
                vert=(_go._VERT_SIZE, _go._VERT_SP),
                cover="D72E plan Type GO: a Type 24 grate and frame over the interior, curb opening on one side"),
    "OS":  dict(sheet="D72A", w_int=_os._OS_W_INT, l_int=_os._OS_L_INT,
                t_nom=_os._T_NOM, horiz=_os.rule_os_horizontals,
                vert=(_os._VERT_SIZE, _os._VERT_SP),
                cover="D72A plan Type OS: checkered plate cover and frame over the interior, curb opening on one side"),
}

# Optional keys, read with defaults by the rule functions below:
#   attrs      {attr: "w_len" | "l_len" | "h_in" | "h_ft"}: extra names the
#              whole unit's rule reads (G1 reads w_cl/l_cl, G6 w_bar/l_bar,
#              OL/GOL pick the Table C row off y_dim_ft)
#   bar_len    (w_int, l_int, t_in) -> (w_len, l_len, form text); default
#              interior + 2T - 6"
#   band       mark -> bool, the rows of the top 2'-0" band (default: mark
#              ends in "T"); None = one tier, no band, no short-top clamp
#   band_qty   courses -> qty of a clamped band row (default courses x 2)
#   vert_qty   p -> int (default round(perim / vert spacing) + 2)
#   quiet      run the whole unit's rule silently and log the kept rows here
#              (its rule also builds mat / vertical rows a top does not keep)
#   extra      (p, log) -> rows a top keeps besides the walls (the GT curb)
#   t_min      input floor on T (default 6")
#   int_src    where the default interior comes from (default: the sheet)
_STD = dict(w_int=_g._STD_W_INT, l_int=_g._STD_L_INT, t_nom=6.0,
            attrs={"w_cl": "w_len", "l_cl": "l_len"},
            band=lambda m: m.startswith("T"), vert=(_g._STD_BELOW_SIZE, _g._STD_WALL_SP))
for _lbl, _what in (("G1", "no curb"), ("G3", "curb on one 3' wall"),
                    ("G5", "spliced-dowel curb")):
    TOP_CFG[_lbl] = dict(_STD, sheet="D72B",
                         cover=f"D72B plan Type {_lbl}: the grate and frame cover the interior",
                         horiz=(lambda p, log, L=_lbl: _g._std_wall_horiz(p, log, L)))


def _g5_top_curb(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """G5 top: the whole unit's curb horizontal (CH) and the curved offset
    splice dowel (CS, bend type 0).  Owner 2026-11-25: "barlist is right, we
    just need that curved bar" + "the haunch bar"."""
    setattr(p, "inlet_type", "G5")
    return [r for r in _g.rule_g5_wall_bars(p, log) if r.mark in ("CH", "CS")]


TOP_CFG["G5"]["extra"] = _g5_top_curb


def _g6_top_notched(p: Params, log: ReasoningLogger) -> list[BarRow]:
    """G6 top: the "notched bar", the same offset (crank) dowel as the G5's
    CS (bend type 0, B/C/D off the detail), with a 2'-0" tail instead of
    2'-6".  Owner 2026-11-25: "add the notched bars, 2 foot tail ... the
    similar bar to G5".  Counted like the G5's: floor(length bar / 6) + 3."""
    from vistadetail.engine.bend_types import BEND_TYPE_0_FIXED_IN as _T0
    from vistadetail.engine.hooks import bend_reduce
    a = 24.0
    b, c, d = _T0["B"], _T0["C"], _T0["D"]
    qty = math.floor(p.l_len / 6.0) + 3
    stock = a + b + c + d - bend_reduce("shape_2", "#3")
    log.result("CS", f"#3 x {qty} @ {fmt_inches(stock)}",
               "Notched (offset) dowel, 2'-0\" tail (G5 type, owner 2026-11-25)",
               source="G6TopCurb")
    return [BarRow(mark="CS", size="#3", qty=qty, length_in=stock, shape="S", bend_type="0",
                   leg_a_in=a, leg_b_in=b, leg_c_in=c, leg_d_in=d,
                   notes="Notched (offset) dowel @6oc, 2'-0\" tail, as G5",
                   source_rule="rule_g6top_curb")]

TOP_CFG["G5"]["curb_ok"] = "owner 2026-11-25: the G5 top carries the curb bar and the offset splice dowel"

# G6 (owner 2026-11-25): "#3 @ 6 not #4 @ 12, #4 @ 6 for the top 2 feet" and
# "make it 2-6 for the U-bar" -- the whole unit's new D72B pattern (G1/G3/G5
# form, band TW/TL), U-bar body = interior - 6" rounded UP to the inch
# (2'-11 3/4" - 6" = 2'-5 3/4" -> 2'-6").
TOP_CFG["G6"] = dict(
    sheet="D72B", w_int=_g._STD_WIDTH_IN, l_int=48.0, t_nom=9.0, t_min=9.0,
    cover="D72B plan Type G6: the grate and frame cover the interior",
    int_src="the whole-unit G6 default (legacy variable-L model, pending a Dane barlist)",
    bar_len=lambda w, l, t: (math.ceil(w - 6.0 - 1e-9), math.ceil(l - 6.0 - 1e-9),
                             "interior - 6\"(clr), whole inch up (owner 2026-11-25: 2'-6\" U-bar)"),
    attrs={"w_cl": "w_len", "l_cl": "l_len"},
    horiz=lambda p, log: _g._std_wall_horiz(p, log, "G6"),
    band=lambda m: m.startswith("T"), vert=(_g._STD_BELOW_SIZE, _g._STD_WALL_SP))
TOP_CFG["G6"]["extra"] = _g6_top_notched
TOP_CFG["G6"]["curb_ok"] = "owner 2026-11-25: the G6 top carries the notched dowel, the G5's bar with a 2'-0\" tail"


for _lbl in ("GT1", "GT2", "GT3", "GT4"):
    _c = _gt._GT_CFG[_lbl]
    TOP_CFG[_lbl] = dict(
        sheet="D72D", w_int=_c["w_int"], l_int=_gt._GT_L_INT, t_nom=_c["t_nom"],
        cover=f"D72D plan Type {_lbl}: the grates (in tandem) cover the interior",
        horiz=(lambda p, log, L=_lbl: [r for r in _gt._gt_wall_bars(p, log, L) if r.mark != "VB"]),
        quiet=True, band=None, vert=("#5", 6.0),
        vert_qty=(lambda p, L=_lbl: int(round(2.0 * (p.w_len + p.l_len) / 6.0))
                  + _gt._GT_CFG[L].get("vert_qty_add", 2)),
        # curb rows + the 4-#6 x 4'-0" through the W6 web (owner 2026-11-25: every GT)
        extra=(lambda p, log, L=_lbl: _gt._gt_curb(p, log, L) + _gt._gt_w6_bars(p, log, L)))

for _lbl in ("OL", "GOL"):
    _tc = _ol._TABLE_C[_lbl]["low"]           # a top is never over 8'-0"
    TOP_CFG[_lbl] = dict(
        sheet="D72A", w_int=_ol._CFG[_lbl].get("box_w_int", _ol._BOX_W_INT),
        l_int=_ol._CFG[_lbl]["box_l_int"], t_nom=6.0,
        cover=(f"D72A plan Type {_lbl}: the box is closed by its "
               + ("checkered plate cover and frame" if _lbl == "OL" else "Type 24 grate and frame")
               + "; the extension's top slab is not part of a top (Dane question T1)"),
        attrs={"y_dim_ft": "h_ft"},            # _box_bars picks the Table C row off H
        horiz=(lambda p, log, L=_lbl: [r for r in _ol._box_bars(p, log, L) if r.mark.startswith("H")]),
        quiet=True, band=lambda m: m.endswith("T"), band_qty=lambda c: c + 1,
        vert=(_tc[2], _tc[3]))


class _Quiet:
    """Stand-in log for the 2'-0" reference run of a short top, so the trace
    shows only the clamped rows the barlist actually carries."""
    def __getattr__(self, _name):
        return lambda *a, **k: None


# Owner 2026-11-26: "the tops were approved for g inlets so not drafts
# anymore". These tops carry no DRAFT flag; the rest stay DRAFT.
APPROVED_TOPS = frozenset({"G1", "G3", "G5", "G6"})


def _approved(label: str) -> bool:
    return label in APPROVED_TOPS


def _draft(label: str) -> str:
    """The DRAFT review flag, or "" for an approved top."""
    if _approved(label):
        return ""
    return (f"DRAFT - NEEDS ENGINEERING REVIEW: {label} top by itself has no "
            f"barlist; this is the whole-unit {label} wall steel "
            f"({TOP_CFG[label]['sheet']}) over the top's height")


def _flag(*parts: str) -> str:
    """Join the non-empty review-flag parts."""
    return ". ".join(x.strip(". ") for x in parts if x and x.strip(". "))


def _tag(label: str) -> str:
    """' (DRAFT)' for the reasoning log, nothing for an approved top."""
    return "" if _approved(label) else " (DRAFT)"


def _std_bar_len(w_int: float, l_int: float, t_in: float) -> tuple:
    """The family form: interior + 2T - 6" (3" clear each end), whole inch up."""
    return (math.ceil(w_int + 2.0 * t_in - 6.0 - 1e-9),
            math.ceil(l_int + 2.0 * t_in - 6.0 - 1e-9), "interior + 2T - 6\"(clr)")


def _geometry(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Bar lengths in the whole unit's own form; height of the top alone."""
    w_int = p.int_width_ft * 12.0
    l_int = p.int_length_ft * 12.0
    t_in = float(p.wall_thick_in)
    h_in = p.wall_height_ft * 12.0
    form = TOP_CFG[label].get("bar_len", _std_bar_len)
    w_len, l_len, form_txt = form(w_int, l_int, t_in)

    setattr(p, "h_in", h_in)
    setattr(p, "box_h", h_in)   # OS rule reads box_h; a top has no slab below
    setattr(p, "t_in", t_in)
    setattr(p, "w_len", float(w_len))
    setattr(p, "l_len", float(l_len))
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n
    vals = {"w_len": float(w_len), "l_len": float(l_len), "h_in": h_in,
            "h_ft": p.wall_height_ft}
    for name, key in TOP_CFG[label].get("attrs", {}).items():
        setattr(p, name, vals[key])      # the names the whole unit's rule reads

    log.step(
        f"{label} top geometry: interior {fmt_inches(w_int)} x "
        f"{fmt_inches(l_int)}, T={t_in:g}\", top height {fmt_inches(h_in)} "
        f"(top of existing box to top of grade). Bar lengths = {form_txt}: "
        f"{fmt_inches(w_len)} x {fmt_inches(l_len)}",
        source=f"{label}TopGeometry")
    log.result("GEOMETRY",
               f"H={fmt_inches(h_in)}, T={t_in:g}\", bars "
               f"{fmt_inches(w_len)} x {fmt_inches(l_len)}",
               source=f"{label}TopGeometry")
    return []


def _validate(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Say what is unconfirmed: the template, a non-plan interior, a thin wall."""
    cfg = TOP_CFG[label]
    src = f"{label}TopValidate"
    if _approved(label):
        log.ok(f"{label} Inlet Top: approved (owner, 2026-11-26). Rows are the "
               f"whole-unit {label} wall steel ({cfg['sheet']}) over the top's "
               f"height.", source=src)
    else:
        log.warn(
            f"{label} Inlet Top is a DRAFT: no barlist or standard detail exists "
            f"for a {label} top by itself. Rows are the whole-unit {label} wall "
            f"steel ({cfg['sheet']}) over the top's height and cannot be approved "
            f"or released until reviewed.", source=src)
    w_int = p.int_width_ft * 12.0
    l_int = p.int_length_ft * 12.0
    if abs(w_int - cfg["w_int"]) > 0.01 or abs(l_int - cfg["l_int"]) > 0.01:
        log.warn(
            f"{label} top: interior {fmt_inches(w_int)} x {fmt_inches(l_int)} "
            f"is not the {cfg.get('int_src', cfg['sheet'])} interior ({fmt_inches(cfg['w_int'])} x "
            f"{fmt_inches(cfg['l_int'])}). Lengths follow the entered "
            f"interior; the grate / cover and frame fit is not checked.",
            source=src)
    if float(p.wall_thick_in) < cfg["t_nom"]:
        log.warn(f"{label} top: T={p.wall_thick_in:g}\" is below the "
                 f"{cfg['t_nom']:.0f}\" plan nominal.", source=src)
    log.step(
        f"{label} top, G2 Inlet Top pattern: horizontals with 1'-0\" legs EE, "
        f"straight grate-side verticals H + 1'-0\". No deck steel (A/B bars, "
        f"outside right angles, hoops): those span a deck slab between the "
        f"wall and the grate, and {cfg['cover']}, so there is no deck.",
        source=src)
    return []


def _override(p: Params) -> tuple[str, float] | None:
    """(size, spacing) when the engineer entered both, else None (Dane D4)."""
    size = getattr(p, "wall_bar_size", None)
    sp = getattr(p, "wall_bar_sp_in", None)
    if size and sp:
        return str(size), float(sp)
    return None


_OVERRIDE_FLAG = ("Engineer's wall bar size / spacing entered for this top "
                  "(Dane 2026-11-25): one tier at that size and spacing, "
                  "check it against the job's drawing")


def _override_horizontals(p: Params, log: ReasoningLogger, label: str,
                          size: str, sp: float) -> list[BarRow]:
    """Every wall horizontal at the engineer's size / spacing, one tier:
    courses = floor(H / sp) + 1 per wall, 2 walls each way, U-bars with
    1'-0" legs EE (the G2 top form), shop bend deduction."""
    from vistadetail.engine.hooks import bend_reduce
    courses = int(math.floor(p.h_in / sp + 1e-9)) + 1
    rows = []
    for mark, body, walls in (("HW", p.w_len, "width"), ("HL", p.l_len, "length")):
        rows.append(BarRow(
            mark=mark, size=size, qty=courses * 2,
            length_in=body + 24.0 - bend_reduce("shape_2", size),
            shape="U", bend_type="2", leg_a_in=12.0, leg_b_in=body, leg_g_in=12.0,
            notes=f"Horiz {walls} walls @{sp:g}oc (engineer's), 1ft legs EE",
            source_rule=f"rule_{label.lower()}top_horizontals",
            review_flag=_flag(_draft(label), _OVERRIDE_FLAG)))
    log.step(f"{label} top horiz: engineer's {size} @ {sp:g}\" -> floor(H/{sp:g})+1 = "
             f"{courses} course(s) x 2 walls each way (Dane 2026-11-25)",
             source=f"{label}TopHorizontals")
    return rows


def _horizontals(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """The whole unit's own horizontal rule, run over the top's height.

    H >= 2'-0": its rows as they come.  H < 2'-0": the rule is run at exactly
    2'-0" for the band bar (size, length, legs), the below-top rows are
    dropped, and the band count is clamped to one course per full 6" of wall.
    """
    cfg = TOP_CFG[label]
    ov = _override(p)
    if ov:
        return _override_horizontals(p, log, label, *ov)
    rule = f"rule_{label.lower()}top_horizontals"
    flag = _draft(label)
    h_in = p.h_in
    band = cfg.get("band", lambda m: m.endswith("T"))
    quiet = cfg.get("quiet", False)
    short = band is not None and h_in < _BAND_IN - 1e-9

    if short:
        setattr(p, "h_in", _BAND_IN)
        setattr(p, "box_h", _BAND_IN)
    rows = cfg["horiz"](p, _Quiet() if (short or quiet) else log)
    if quiet and not short:
        for r in rows:
            log.result(r.mark, f"{r.size} x {r.qty} @ {fmt_inches(r.length_in)}",
                       r.notes.split(" (mk ")[0], source=f"{label}TopHorizontals")
    if short:
        setattr(p, "h_in", h_in)
        setattr(p, "box_h", h_in)
        courses = max(1, int(math.floor(h_in / _BAND_SP + 1e-9)))
        rows = [r for r in rows if band(r.mark)]
        for r in rows:
            r.qty = cfg.get("band_qty", lambda c: c * 2)(courses)
            # the whole unit's note says "top 2ft"; this wall is shorter than that
            r.notes = r.notes.replace("Horizontal top 2ft", f"Horizontal, wall {fmt_inches(h_in)} (under 2ft)")
        flag = _flag(flag, "Top under 2'-0\": band clamped to the wall, one "
                           "course per full 6\" (not confirmed for this unit)")
        log.step(
            f"{label} top horiz: wall {fmt_inches(h_in)} is under the 2'-0\" "
            f"band -> clamp, floor({h_in:g}/{_BAND_SP:.0f}) = {courses} "
            f"course(s), the whole unit's band count form, no below-top tier"
            f"{_tag(label)}. Bar size, "
            f"length and legs are the whole unit's band bar.",
            source=f"{label}TopHorizontals")
        for r in rows:
            log.result(r.mark, f"{r.size} x {r.qty} @ {fmt_inches(r.length_in)}",
                       "Top band horiz (clamped)",
                       source=f"{label}TopHorizontals")

    for r in rows:
        r.source_rule = rule
        r.review_flag = flag
        r.notes = r.notes.split(" (mk ")[0]     # whole-unit mark numbers do not apply
    return rows


G2_TOP_LAP_IN: float = 12.0   # rule_g2top_verticals: V2 = straight H + 1'-0"


def _lap(p: Params) -> tuple[float, str]:
    """(lap, where it comes from): the entered lap, else the G2 top's 1'-0"."""
    lap = getattr(p, "vert_lap_in", None)
    if lap is None or abs(float(lap) - G2_TOP_LAP_IN) < 1e-9:
        return G2_TOP_LAP_IN, "G2 Inlet Top 1'-0\""
    return float(lap), "entered"


def _verticals(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """The G2 Inlet Top's grate-side vertical at the body's own size, spacing
    and count: straight, top height + the lap into the existing box (1'-0"
    unless another lap is entered).  No 0'-10" foot: on the G2 top it bends
    into the deck slab, and this body has no deck.
    """
    size, sp = TOP_CFG[label]["vert"]
    src = f"{label}TopVerticals"
    perim = 2.0 * (p.w_len + p.l_len)
    qty_fn = TOP_CFG[label].get("vert_qty")
    ov = _override(p)
    if ov:
        size, sp = ov            # engineer's size / spacing (Dane D4)
        qty_fn = None
    qty = qty_fn(p) if qty_fn else int(round(perim / sp)) + 2
    lap, lap_src = _lap(p)
    length = p.h_in + lap
    log.step(
        f"{label} top verticals {size}@{sp:.0f}oc: perim={fmt_inches(perim)} "
        f"-> qty={qty} (the whole unit's count form); G2 Inlet Top grate-side "
        f"vertical: straight, H(={fmt_inches(p.h_in)}) + lap "
        f"({lap_src}, {fmt_inches(lap)}) = {fmt_inches(length)}{_tag(label)}",
        source=src)
    log.result("VB", f"{size} x {qty} @ {fmt_inches(length)}",
               "Verticals all around", source=src)
    return [BarRow(
        mark="VB", size=size, qty=qty, length_in=length, shape="Str",
        notes=f"Verticals all around @{sp:.0f}oc, straight: "
              f"H(={fmt_inches(p.h_in)}) + lap(={fmt_inches(lap)})",
        source_rule=f"rule_{label.lower()}top_verticals",
        review_flag=_flag(
            _draft(label),
            "" if _approved(label) else (
                "Vertical = the G2 Inlet Top grate-side bar: straight, top "
                "height + 1'-0\" lap into the existing box (or the entered lap); "
                "no 0'-10\" foot because there is no deck. Lap and foot are not "
                "confirmed for this unit"),
            _OVERRIDE_FLAG if ov else ""))]


def _curb(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """The curb rows the whole unit emits, flagged DRAFT (GT tops only).

    The curb sits in the top band, so a top carries it.  GT1/GT2: pinned
    splice bars and "ADD" longitudinals; GT4: the T-driven L-bar and the
    longitudinals.  GT3's curb vertical is a full-height extended wall
    vertical whose 1'-0" foot goes into the slab a top does not have.  On a
    top it follows the wall verticals (the G2 top pattern): straight, its
    wall leg (H + 9") + the lap into the existing box in place of the foot.
    """
    cfg = TOP_CFG[label]
    rule = f"rule_{label.lower()}top_curb"
    src = f"{label}TopCurb"
    rows = cfg["extra"](p, _Quiet())
    kept = []
    for r in rows:
        extra = ""
        if r.mark == "CV" and "curb_ext" in _gt._GT_CFG.get(label, {}):     # GT3: H + 9" wall vertical
            lap, lap_src = _lap(p)
            leg = r.leg_a_in
            r.length_in = leg + lap
            r.shape, r.bend_type = "Str", ""
            r.leg_a_in = r.leg_b_in = None
            r.notes = (f"Curb vert @6oc, extended wall vertical, straight: "
                       f"H+9\"(={fmt_inches(leg)}) + lap(={fmt_inches(lap)})")
            extra = (". The whole unit's CV has a 1'-0\" foot into the bottom "
                     "slab; a top has no slab, so the foot becomes the lap into "
                     "the existing box, as the wall verticals (G2 top pattern)")
            log.step(f"{label} top curb vert: the whole unit's extended wall "
                     f"vertical {fmt_inches(leg)} (H + 9\"); foot into the slab "
                     f"replaced by the lap ({lap_src}, {fmt_inches(lap)}) -> "
                     f"straight {fmt_inches(r.length_in)}{_tag(label)}", source=src)
        r.source_rule = rule
        r.notes = r.notes.split(" (mk ")[0]
        why = cfg.get("curb_ok") or ("whether a top built on an existing box "
                                     "carries the curb steel is not confirmed")
        if _approved(label):
            # Approved top: keep only what the whole unit's own rule flagged.
            r.review_flag = _flag(r.review_flag or "")
        else:
            r.review_flag = _flag(_draft(label),
                                  f"Curb row as the whole unit emits it; {why}",
                                  extra, r.review_flag or "")
        log.result(r.mark, f"{r.size} x {r.qty} @ {fmt_inches(r.length_in)}",
                   r.notes, source=src)
        kept.append(r)
    return kept


def _bind(fn: Callable, label: str, kind: str) -> Callable:
    def rule(p: Params, log: ReasoningLogger) -> list[BarRow]:
        return fn(p, log, label)
    rule.__name__ = f"rule_{label.lower()}top_{kind}"
    rule.__doc__ = f"{label} Inlet Top{_tag(label)}: {kind}. See the module docstring."
    return rule


# rule_gdotop_validate, rule_gotop_geometry, rule_ostop_verticals, ...
TOP_RULES: dict[str, Callable] = {}
for _label in TOP_CFG:
    for _kind, _fn in (("validate", _validate), ("geometry", _geometry),
                       ("verticals", _verticals), ("horizontals", _horizontals),
                       ("curb", _curb)):
        if _kind == "curb" and "extra" not in TOP_CFG[_label]:
            continue
        _r = _bind(_fn, _label, _kind)
        TOP_RULES[_r.__name__] = _r
