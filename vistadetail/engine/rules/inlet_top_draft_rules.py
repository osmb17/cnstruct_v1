"""
Rule functions for the DRAFT inlet tops: GDO, GO and OS Inlet Top.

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
     not have.  How far a top's verticals lap into the existing box is not
     established, so it is an input with no default: until it is entered no
     vertical row is emitted (a missing bar an estimator adds beats an
     invented one).

The OS whole unit measures its cage over H + 4"(rim) + 10"(slab).  A top has
no slab of its own, so the OS top runs the same rule over the top's height.

Every row carries a DRAFT review flag, which blocks approval and shop release.
"""

from __future__ import annotations
import math
from typing import Callable
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.rules import go_inlet_rules as _go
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
                vert=(_go._VERT_SIZE, _go._VERT_SP)),
    "GO":  dict(sheet="D72E", w_int=_go._GO_CFG["GO"]["w_int"],
                l_int=_go._GO_L_INT, t_nom=_go._GO_CFG["GO"]["t_nom"],
                horiz=lambda p, log: _go._go_horizontals(p, log, "GO"),
                vert=(_go._VERT_SIZE, _go._VERT_SP)),
    "OS":  dict(sheet="D72A", w_int=_os._OS_W_INT, l_int=_os._OS_L_INT,
                t_nom=_os._T_NOM, horiz=_os.rule_os_horizontals,
                vert=(_os._VERT_SIZE, _os._VERT_SP)),
}


class _Quiet:
    """Stand-in log for the 2'-0" reference run of a short top, so the trace
    shows only the clamped rows the barlist actually carries."""
    def __getattr__(self, _name):
        return lambda *a, **k: None


def _draft(label: str) -> str:
    return (f"DRAFT - NEEDS ENGINEERING REVIEW: {label} top by itself has no "
            f"barlist; this is the whole-unit {label} wall steel "
            f"({TOP_CFG[label]['sheet']}) over the top's height")


def _geometry(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Interior (entered) + 2T - 6" bar lengths; height of the top alone."""
    w_int = p.int_width_ft * 12.0
    l_int = p.int_length_ft * 12.0
    t_in = float(p.wall_thick_in)
    h_in = p.wall_height_ft * 12.0
    w_len = math.ceil(w_int + 2.0 * t_in - 6.0 - 1e-9)
    l_len = math.ceil(l_int + 2.0 * t_in - 6.0 - 1e-9)

    setattr(p, "h_in", h_in)
    setattr(p, "box_h", h_in)   # OS rule reads box_h; a top has no slab below
    setattr(p, "t_in", t_in)
    setattr(p, "w_len", float(w_len))
    setattr(p, "l_len", float(l_len))
    setattr(p, "n_struct", 1)   # rules build PER UNIT; calculator applies n

    log.step(
        f"{label} top geometry: interior {fmt_inches(w_int)} x "
        f"{fmt_inches(l_int)}, T={t_in:g}\", top height {fmt_inches(h_in)} "
        f"(top of existing box to top of grade). Bar lengths = interior + 2T "
        f"- 6\"(clr): {fmt_inches(w_len)} x {fmt_inches(l_len)}",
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
            f"is not the {cfg['sheet']} interior ({fmt_inches(cfg['w_int'])} x "
            f"{fmt_inches(cfg['l_int'])}). Lengths follow the entered "
            f"interior; the grate / cover and frame fit is not checked.",
            source=src)
    if float(p.wall_thick_in) < cfg["t_nom"]:
        log.warn(f"{label} top: T={p.wall_thick_in:g}\" is below the "
                 f"{cfg['t_nom']:.0f}\" plan nominal.", source=src)
    return []


def _horizontals(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """The whole unit's own horizontal rule, run over the top's height.

    H >= 2'-0": its rows as they come.  H < 2'-0": the rule is run at exactly
    2'-0" for the band bar (size, length, legs), the below-top rows are
    dropped, and the band count is clamped to one course per full 6" of wall.
    """
    cfg = TOP_CFG[label]
    rule = f"rule_{label.lower()}top_horizontals"
    flag = _draft(label)
    h_in = p.h_in
    short = h_in < _BAND_IN - 1e-9

    if short:
        setattr(p, "h_in", _BAND_IN)
        setattr(p, "box_h", _BAND_IN)
    rows = cfg["horiz"](p, _Quiet() if short else log)
    if short:
        setattr(p, "h_in", h_in)
        setattr(p, "box_h", h_in)
        courses = max(1, int(math.floor(h_in / _BAND_SP + 1e-9)))
        rows = [r for r in rows if r.mark.endswith("T")]
        for r in rows:
            r.qty = courses * 2
            # the whole unit's note says "top 2ft"; this wall is shorter than that
            r.notes = r.notes.replace("Horizontal top 2ft", f"Horizontal, wall {fmt_inches(h_in)} (under 2ft)")
        flag += (". Top under 2'-0\": band clamped to the wall, one course "
                 "per full 6\" (not confirmed for this unit)")
        log.step(
            f"{label} top horiz: wall {fmt_inches(h_in)} is under the 2'-0\" "
            f"band -> clamp, floor({h_in:g}/{_BAND_SP:.0f}) = {courses} "
            f"course(s) x 2 walls, no below-top tier (DRAFT). Bar size, "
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


def _verticals(p: Params, log: ReasoningLogger, label: str) -> list[BarRow]:
    """Whole-unit count all around; straight, top height + the entered lap.

    No lap entered -> no row: the lap into the existing box is not established
    anywhere, so it is never assumed.
    """
    size, sp = TOP_CFG[label]["vert"]
    src = f"{label}TopVerticals"
    perim = 2.0 * (p.w_len + p.l_len)
    qty = int(round(perim / sp)) + 2
    lap = getattr(p, "vert_lap_in", None)
    if lap is None:
        log.warn(
            f"{label} top: Verticals NOT generated. {qty} x {size} "
            f"@{sp:.0f}oc are needed around the walls, but their length "
            f"depends on the lap into the existing box, which is not on the "
            f"standard. Enter the lap to add the row.", source=src)
        return []
    length = p.h_in + float(lap)
    log.step(
        f"{label} top verticals {size}@{sp:.0f}oc: perim={fmt_inches(perim)} "
        f"-> qty=round(perim/{sp:.0f})+2={qty}; straight, top "
        f"{fmt_inches(p.h_in)} + entered lap {fmt_inches(lap)} = "
        f"{fmt_inches(length)} (DRAFT)", source=src)
    log.result("VB", f"{size} x {qty} @ {fmt_inches(length)}",
               "Verticals all around", source=src)
    return [BarRow(
        mark="VB", size=size, qty=qty, length_in=length, shape="Str",
        notes=f"Verticals all around @{sp:.0f}oc, straight: "
              f"H(={fmt_inches(p.h_in)}) + lap(={fmt_inches(lap)})",
        source_rule=f"rule_{label.lower()}top_verticals",
        review_flag=_draft(label) + (
            ". Vertical = straight bar, top height + the ENTERED lap into "
            "the existing box; shape, lap and cover are not confirmed"))]


def _bind(fn: Callable, label: str, kind: str) -> Callable:
    def rule(p: Params, log: ReasoningLogger) -> list[BarRow]:
        return fn(p, log, label)
    rule.__name__ = f"rule_{label.lower()}top_{kind}"
    rule.__doc__ = f"{label} Inlet Top (DRAFT): {kind}. See the module docstring."
    return rule


# rule_gdotop_validate, rule_gotop_geometry, rule_ostop_verticals, ...
TOP_RULES: dict[str, Callable] = {}
for _label in TOP_CFG:
    for _kind, _fn in (("validate", _validate), ("geometry", _geometry),
                       ("verticals", _verticals), ("horizontals", _horizontals)):
        _r = _bind(_fn, _label, _kind)
        TOP_RULES[_r.__name__] = _r
