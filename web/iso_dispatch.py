"""
iso_dispatch.py -- Map a template + its live inputs to the matching isometric
("3D-fold") view, returning PNG bytes.

Returns None when the template has no iso, or if rendering fails for any reason
(non-fatal — mirrors diagram_gen.get_diagram_live). The app shows the iso below
the flat 2D diagram when one is available.
"""

from __future__ import annotations

import os
import sys

# Allow `from web.x import ...` both as an app import and when run standalone.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _num(v, default=0.0):
    """Parse a value that may be '24\"', "5'-0\"", 5, 5.0, None -> float."""
    if v is None:
        return default
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s in ("", "None", "-"):
        return default
    s = s.replace('"', "").strip()
    if "'" in s:                       # feet-inch like 5'-0"
        ft_part, _, in_part = s.partition("'")
        try:
            return float(ft_part) * 12.0 + (float(in_part.replace("-", " ").strip() or 0))
        except ValueError:
            return default
    try:
        return float(s)
    except ValueError:
        return default


def _yes(v) -> bool:
    return str(v).strip().lower() in ("yes", "true", "1")


# ── per-template builders ─────────────────────────────────────────────────────

def _headwall(p, straight=False):
    from web.l_headwall_iso import l_headwall_iso
    l2 = 0.0 if straight else _num(p.get("l2_ft"), 0.0)
    return l_headwall_iso(
        L1=_num(p.get("wall_width_ft"), 8.0),
        L2=l2,
        H=_num(p.get("wall_height_ft"), 5.0),
        pipe_qty=int(_num(p.get("pipe_qty"), 0)),
        pipe_od_ft=_num(p.get("pipe_dia_in"), 24.0) / 12.0,
        case=str(p.get("loading_case", "D89A")),
    )


def _box(p, ncells):
    from web.box_culvert_iso import iso_from_inputs
    return iso_from_inputs(
        span_ft=_num(p.get("span_ft"), 8.0),
        height_ft=_num(p.get("height_ft"), 6.0),
        cover_ft=int(_num(p.get("max_earth_cover_ft"), 10)),
        ncells=ncells,
    )


def _junction(p):
    from web.junction_iso import iso_from_inputs, junction_iso
    side = p.get("side_pipe_dia_in")
    side_in = None if (not side or str(side) == "None") else _num(side)
    base = dict(
        span_ft=_num(p.get("span_ft"), 5.0),
        length_ft=_num(p.get("length_ft"), 5.0),
        hb_ft=_num(p.get("hb_ft"), 5.5),
        d1_in=int(_num(p.get("d1_in"), 36)),
        d2_in=int(_num(p.get("d2_in"), 48)),
        has_manhole=_yes(p.get("has_manhole", "yes")),
        side_pipe_in=side_in,
        cover_ft=int(_num(p.get("max_earth_cover_ft"), 10)),
    )
    if _yes(p.get("use_custom_params", "no")):
        return junction_iso(
            t_in=_num(p.get("custom_t_in"), 8),
            ts_in=_num(p.get("custom_ts_in"), 8),
            bs_in=_num(p.get("custom_bs_in"), 8),
            plan="custom", **base,
        )
    return iso_from_inputs(**base)


def _g2_inlet(p):
    """G2 drainage inlet (catch basin) — regular OR expanded. One builder covers
    both: an expanded inlet just supplies y_expanded_ft > y. Top-slab variants
    render the same box (the top slab is the grate-bearing lid)."""
    from web.inlet_iso import g2_inlet_iso
    x = _num(p.get("x_dim_ft"), 5.667)
    t = _num(p.get("wall_thick_in"), 9)
    y = _num(p.get("y_dim_ft"), (36.0 + 2 * t) / 12.0)
    yexp = _num(p.get("y_expanded_ft"), 0.0)
    return g2_inlet_iso(
        x_ft=x,
        y_ft=y if y > 1 else x,
        h_ft=_num(p.get("wall_height_ft"), 5.0),
        t_in=_num(p.get("wall_thick_in"), 9),
        grate_type=str(p.get("grate_type", "Type 24")),
        y_expanded_ft=(yexp if yexp > y + 0.05 else None),
        plan="D72B",
    )


def _g2_exp_top(p):
    """G2 Expanded Inlet Top: Y Expanded is not an input (the engine uses Y), so
    any stale y_expanded_ft on a saved run is ignored. The top carries no pipe;
    the existing box is ghosted under it when Total Height is given."""
    from web.inlet_iso import g2_inlet_iso
    x = _num(p.get("x_dim_ft"), 5.667)
    y = _num(p.get("y_dim_ft"), x)
    total = _num(p.get("total_height_ft"), 0.0)
    return g2_inlet_iso(
        x_ft=x,
        y_ft=y if y > 1 else x,
        h_ft=_num(p.get("wall_height_ft"), 5.917),
        t_in=_num(p.get("wall_thick_in"), 9),
        grate_type=str(p.get("grate_type", "Type 24")),
        outlet_in=None,
        total_h_ft=(total if total > 0 else None),
        kind="G2 EXPANDED INLET TOP",
        plan="D72B",
    )


def _ret_wall(p):
    from web.ret_wall_iso import ret_wall_iso
    case_raw = str(p.get("wall_case", "case_1")).strip().lower()
    case = int(case_raw.rsplit("_", 1)[-1]) if case_raw else 1
    return ret_wall_iso(
        design_h_ft=_num(p.get("design_h_ft"), 10.0),
        wall_len_ft=_num(p.get("wall_length_ft"), 50.0),
        case=case if case in (1, 2, 3) else 1,
        shear_key=_yes(p.get("shear_key", "no")),
    )


def _wingwall(p):
    from web.wingwall_iso import wingwall_iso
    wt = str(p.get("wingwall_type", "A")).strip().upper() or "A"
    return wingwall_iso(
        H=_num(p.get("wall_height_ft"), 8.0),
        low_ft=_num(p.get("wall_length_ft"), 12.0),
        wtype=wt,
        load_case=int(_num(p.get("load_case"), 1)),
        plan=("D84" if wt in ("A", "B", "C") else "D85"),
        box_span=_num(p.get("box_span_ft"), 8.0),
        box_height=_num(p.get("box_height_ft"), 5.0),
    )


_DISPATCH = {
    "L Headwall":          lambda p: _headwall(p),
    "Straight Headwall":   lambda p: _headwall(p, straight=True),
    "Box Culvert":         lambda p: _box(p, 1),
    "Double Box Culvert":  lambda p: _box(p, 2),
    "Junction Structure":  _junction,
    "G2 Inlet":            _g2_inlet,
    "G2 Inlet Top":        _g2_inlet,
    "G2 Expanded Inlet":   _g2_inlet,
    "G2 Expanded Inlet Top": _g2_exp_top,
    "Box Culvert Wingwall": _wingwall,
    "Retaining Wall Type 1": _ret_wall,
}


def has_iso(template_name: str) -> bool:
    return template_name in _DISPATCH


def get_iso_live(template_name: str, params: dict | None) -> bytes | None:
    """PNG bytes for the template's iso from live inputs, or None (no iso / fail).

    Clears the zone buffers first, the way every other view entry point does.
    Without it an iso that registers no zones of its own was served whatever the
    previous render left behind -- the flat section's anchors, in the flat
    section's frame -- so every tag on it pointed at a meaningless spot.
    """
    from web import diagram_gen
    diagram_gen._ZONES.clear()
    diagram_gen._ZONES_PENDING.clear()
    builder = _DISPATCH.get(template_name)
    if builder is None:
        return None
    try:
        return builder(params or {})
    except Exception:
        # A failed iso must never break the page, but it must not leave half
        # its anchors behind for the next view to pick up either.
        diagram_gen._ZONES.clear()
        diagram_gen._ZONES_PENDING.clear()
        return None
