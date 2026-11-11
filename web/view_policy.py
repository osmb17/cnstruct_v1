"""Bar-mark visibility policy: ONE answer, per rendered view, to
"may this drawing carry bar marks?"

Rule (Waldo, 2026-09-22): a mark needs visible physical steel. A bar being in
the barlist does not earn it a leader on every drawing; only a view that
actually draws identifiable reinforcement may be tagged.

This registry is the single authority. diagram_gallery.render_gallery applies
it to every view it returns, which is the shared path for the app (/api
diagram) and the PDF shop sheets, so neither consumer -- nor any bar-zone
fallback map -- can put a mark on a view whose policy says no.

Key: (template, variant, view). ``variant`` is "*" unless the template draws
different structures under one view name; the G Inlet's "2D Detail" is a G1,
G3, G4, G5 or G6 drawing depending on ``inlet_type``.

Phase 1 encodes only the approved ZERO decisions plus the known-valid
reinforcement sections. Views not listed resolve to the reviewed default
(marks allowed, evidence UNREVIEWED) so Phase 1 changes no other view.
AMBIGUOUS views (Junction plan, Wingwall D/E) are deliberately
not decided here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

EXPLICIT = "EXPLICIT"
NONE = "NONE"
AMBIGUOUS = "AMBIGUOUS"
UNREVIEWED = "UNREVIEWED"


@dataclass(frozen=True)
class ViewPolicy:
    supports_bar_marks: bool
    steel_evidence: str
    reason: str = ""
    explicit: bool = True          # False = resolved by the reviewed default


def _zero(reason: str) -> ViewPolicy:
    return ViewPolicy(False, NONE, reason)


def _marks(reason: str) -> ViewPolicy:
    return ViewPolicy(True, EXPLICIT, reason)


_G_TYPES = ("G1", "G3", "G4", "G5", "G6")
_G_PLAN_NO_STEEL = "D72B plan: concrete, grate and pipe only -- no steel drawn"

# Which variant field selects the structure, per template.
VARIANT_FIELD: dict[str, str] = {"G Inlet": "inlet_type"}
VARIANT_DEFAULT: dict[str, str] = {"G Inlet": "G1"}

VIEW_POLICY: dict[tuple[str, str, str], ViewPolicy] = {}

# -- G Inlet (G1/G3/G4/G5/G6): 2D Detail and D72B plans carry no steel ------
for _t in _G_TYPES:
    VIEW_POLICY[("G Inlet", _t, "2D Detail")] = _zero(
        f"{_t} 2D Detail: concrete plan and grate only")
    VIEW_POLICY[("G Inlet", _t, "Standard Plan (D72B)")] = _zero(_G_PLAN_NO_STEEL)
    VIEW_POLICY[("G Inlet", _t, "Standard Plan, No Pipe (D72B)")] = _zero(
        _G_PLAN_NO_STEEL)
# Their reinforcement sections draw the steel (dots/lines) and stay tagged.
for _t, _sects in {"G1": ("Section A-A (D72B)",),
                   "G3": ("Section B-B (D72B)",),
                   "G4": ("Section C-C (D72B)", "Section H-H (D72B)"),
                   "G5": ("Section D-D (D72B)",),
                   "G6": ("Section E-E (D72B)",)}.items():
    for _s in _sects:
        VIEW_POLICY[("G Inlet", _t, _s)] = _marks("reinforcement section")

# -- G2 / G2 Expanded ------------------------------------------------------
for _tpl in ("G2 Inlet", "G2 Expanded Inlet"):
    VIEW_POLICY[(_tpl, "*", "Plan & Section")] = _zero(
        "plan view: concrete, grate and dimensions only")
    VIEW_POLICY[(_tpl, "*", "Standard Plan (D72B)")] = _zero(_G_PLAN_NO_STEEL)
    for _s in ("Section C-C (D72B)", "Section H-H (D72B)"):
        VIEW_POLICY[(_tpl, "*", _s)] = _marks("reinforcement section")
for _s in ("Section G-G (D72B)", "Section F-F (D72B)"):
    VIEW_POLICY[("G2 Expanded Inlet", "*", _s)] = _marks("reinforcement section")

# -- G2 Top / G2 Expanded Top ---------------------------------------------
for _tpl in ("G2 Inlet Top", "G2 Expanded Inlet Top"):
    VIEW_POLICY[(_tpl, "*", "Top Slab Plan")] = _zero(
        "top slab plan: concrete and grate only")
# The plain Top carries the G2 Inlet sections (2026-09-28).
for _s in ("Section C-C (D72B)", "Section H-H (D72B)"):
    VIEW_POLICY[("G2 Inlet Top", "*", _s)] = _marks("reinforcement section")
# The Expanded Top carries the G2 Expanded Inlet pages too (2026-09-25).
VIEW_POLICY[("G2 Expanded Inlet Top", "*", "Standard Plan (D72B)")] = _zero(_G_PLAN_NO_STEEL)
for _s in ("Section C-C (D72B)", "Section H-H (D72B)",
           "Section G-G (D72B)", "Section F-F (D72B)"):
    VIEW_POLICY[("G2 Expanded Inlet Top", "*", _s)] = _marks("reinforcement section")

# -- Carried over unchanged from bar_zones.NO_MARK_VIEWS -------------------
for _tpl in ("GO Inlet", "GDO Inlet"):
    VIEW_POLICY[(_tpl, "*", "Standard Plan (D72E)")] = _zero(
        "D72E plan: no steel drawn")
VIEW_POLICY[("Box Culvert", "*", "Typical Section")] = _zero(
    "hatched overview section: no identifiable bars")
VIEW_POLICY[("Straight Headwall", "*", "Elevation & Section")] = _zero(
    "front elevation: no steel (Waldo 2026-09-13)")
VIEW_POLICY[("L Headwall", "*", "Plan & Section")] = _zero(
    "L-headwall plan: no independently identifiable reinforcement")

# -- Double Box Culvert / Box Culvert Wingwall (2026-11-10) ---------------
# The live D81 "Typical Section" is the same hatched overview as D80's: one
# continuous schematic bar line per face, a/b/e/f not separable.
VIEW_POLICY[("Double Box Culvert", "*", "Typical Section")] = _zero(
    "hatched overview section: schematic bar lines, families not separable")
# D84 prints no wingwall stem steel: the A/B end elevations show concrete and
# the box outline only; A-A and B-B draw the box-end junction steel (#5 @ 8,
# #8 Tot 7, #6 @ 4 ...) that no wingwall rule emits; C-C says "Reinforcing
# steel in wingwall not shown for clarity". The engine's A/B/C rows are the
# B3-1A stem families, tagged on the live Typical Section.
for _s, _why in (
        ("Type A Elevation (D84)", "end elevation: concrete and box outline only"),
        ("Type B Elevation (D84)", "end elevation: concrete and box outline only"),
        ("Section A-A (D84)", "box-end junction steel, not a wingwall rule's"),
        ("Section B-B (D84)", "box-end junction steel, not a wingwall rule's"),
        ("Section C-C (D84)", "D84: wingwall steel not shown for clarity")):
    VIEW_POLICY[("Box Culvert Wingwall", "*", _s)] = _zero(_why)
for _s in ("Section B-B (D85)", "Section C-C (D85)"):
    VIEW_POLICY[("Box Culvert Wingwall", "*", _s)] = _marks(
        "D85 Type D reinforcement section")

_ISO = ViewPolicy(False, NONE, "isometric = structure/orientation view")
_DEFAULT = ViewPolicy(True, UNREVIEWED, "not yet reviewed; Phase 1 default",
                      explicit=False)


def variant_of(template_name: str, params: Mapping[str, Any] | None) -> str:
    field = VARIANT_FIELD.get(template_name)
    if not field:
        return "*"
    raw = (params or {}).get(field) or VARIANT_DEFAULT.get(template_name, "*")
    return str(raw).strip().upper()


def resolve(template_name: str, view_name: str, kind: str = "",
            params: Mapping[str, Any] | None = None) -> ViewPolicy:
    """The policy for one rendered view. Never raises."""
    if kind == "iso":
        return _ISO
    var = variant_of(template_name, params)
    for key in ((template_name, var, view_name), (template_name, "*", view_name)):
        pol = VIEW_POLICY.get(key)
        if pol is not None:
            return pol
    return _DEFAULT


def supports_bar_marks(template_name: str, view_name: str, kind: str = "",
                       params: Mapping[str, Any] | None = None) -> bool:
    return resolve(template_name, view_name, kind, params).supports_bar_marks
