"""
Shared builder for the DRAFT inlet tops (GDO, GO, OS, G1, G3, G5, G6,
GT1-GT4, OL, GOL Inlet Top).

One top = the whole unit's wall cage built on an existing box, no bottom mat,
interior entered by the detailer, laid out like the G2 Inlet Top (verticals
H + 1'-0", horizontals with 1'-0" legs EE).  DRAFT: no barlist or standard detail exists
for any of these tops; every row is review-flagged and cannot be approved or
released.  Rules: vistadetail/engine/rules/inlet_top_draft_rules.py.
"""

from __future__ import annotations
from vistadetail.engine.rules.inlet_top_draft_rules import APPROVED_TOPS, TOP_CFG
from vistadetail.engine.schema import InputField, fmt_inches
from vistadetail.engine.templates.base import BaseTemplate


class InletTopDraftTemplate(BaseTemplate):
    def __init__(self, label: str, what: str):
        super().__init__()
        cfg = TOP_CFG[label]
        key = label.lower()
        src = cfg.get("int_src", cfg["sheet"])
        self.name = f"{label} Inlet Top"
        self.version = "0.1"
        approved = label in APPROVED_TOPS
        self.description = (
            f"{'' if approved else 'DRAFT -- '}top of a Caltrans {cfg['sheet']} Type {label} inlet "
            f"({what}) by itself, on an existing box, built like the G2 Inlet "
            f"Top: horizontals with 1'-0\" legs EE and straight verticals "
            f"H + 1'-0\", no bottom mat, no deck steel (the grate or cover "
            f"closes the opening). Whole-unit {label} wall schedule"
            + ("." if approved else "; pending review.")
        )
        self.inputs = [
            InputField("int_width_ft", float, label="Interior Width (ft)",
                       min=1.0, max=12.0, default=cfg["w_int"] / 12.0,
                       hint=f"Inside face to inside face. {src}: "
                            f"{fmt_inches(cfg['w_int'])}."),
            InputField("int_length_ft", float, label="Interior Length (ft)",
                       min=1.0, max=12.0, default=cfg["l_int"] / 12.0,
                       hint=f"Inside face to inside face. {src}: "
                            f"{fmt_inches(cfg['l_int'])}."),
            InputField("wall_thick_in", float, label="T -- Wall Thickness (in)",
                       min=cfg.get("t_min", 6.0), max=12.0, default=cfg["t_nom"],
                       hint=f"{cfg['t_nom']:.0f}\" standard per {cfg['sheet']}."),
            InputField("wall_height_ft", float, label="Height",
                       min=0.5, max=8.0, default=2.0,
                       hint="Top of existing box to top of grade."),
            InputField("vert_lap_in", float,
                       label="Vertical Lap into Existing Box (in)",
                       min=0.0, max=60.0, default=12.0, optional=True,
                       hint="12\" = the G2 Inlet Top's verticals (H + 1'-0\"). "
                            "Not on the standard for this unit; change it if "
                            "the job calls another lap."),
            # Dane 2026-11-25 (D4): "be able to put in engineering specifics,
            # 'I want to use GOs #4 @ 6', just for tops".  Both blank = the
            # whole unit's schedule; both filled = every wall bar at that
            # size and spacing (one tier), flagged as the engineer's.
            InputField("wall_bar_size", str, label="Engineer's Wall Bar Size",
                       choices=["#3", "#4", "#5", "#6", "#7"], default=None, optional=True,
                       group="Engineer's specifics (optional)",
                       hint="Leave blank to use the standard schedule. "
                            "Fill size AND spacing to use the job's own."),
            InputField("wall_bar_sp_in", float, label="Engineer's Wall Bar Spacing (in)",
                       min=3.0, max=18.0, default=None, optional=True,
                       group="Engineer's specifics (optional)",
                       hint="Horizontals and verticals, on center."),
            InputField("num_structures", int, label="Number of Tops",
                       min=1, max=50, default=1,
                       hint="Multiply the bar list by this count"),
        ]
        self.rules = [
            f"rule_{key}top_validate",
            f"rule_{key}top_geometry",
            f"rule_{key}top_verticals",
            f"rule_{key}top_horizontals",
        ] + ([f"rule_{key}top_curb"] if "extra" in cfg else [])
