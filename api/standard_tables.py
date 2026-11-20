"""
api/standard_tables.py — Caltrans standard-plan tables as clickable pickers.

For templates backed by a Caltrans table, the desktop UI pops the table up and
lets the user drill down across its axes (e.g. Height -> Span -> Max Earth
Cover, or Loading Case -> Height). Each axis is selected independently — any
combination works, even ones not in the standard table. The chosen values fill
the matching input fields; the reinforcement shown is reference.

Self-describing grid:
  axes    : ordered list, each {key, label, field, fmt}
              field = template input the axis fills
              fmt   = "ft" (feet -> N' or ft-in), "ftin" (inches -> ft-in), "str"
  rows    : reference data rows (the body), each {key, label}
  columns : every leaf config, each = {<axis key>: value, ..., "values": {...}}
            (sorted in axis order so the header groups cleanly)

Pure data module; no UI imports.
"""

from __future__ import annotations

from typing import Any


def _bars(size: str, spacing: float) -> str:
    return f"{size} @ {spacing:g}\""


def _in(v: float) -> str:
    return f"{v:g}\""


def _axis(key: str, label: str, field: str, fmt: str = "ft") -> dict[str, str]:
    return {"key": key, "label": label, "field": field, "fmt": fmt}


def _box_culvert(_name: str = "") -> dict[str, Any]:
    from vistadetail.engine.rules.box_culvert_rules import _D80

    columns = []
    for (span, height, cover), d in sorted(_D80.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
        columns.append({
            "height": height, "span": span, "cover": cover,
            "values": {
                "T1": _in(d["T1"]), "T2": _in(d["T2"]), "T3": _in(d["T3"]),
                "a": _bars(d["a_s"], d["a_sp"]), "b": _bars(d["b_s"], d["b_sp"]),
                "e": _bars(d["e_s"], d["e_sp"]), "B": _in(d["B"]),
            },
        })
    return {
        "title": "Caltrans D80 — Single Box Culvert",
        "note": "Pick Height, Span, and Max Earth Cover. The selection fills the inputs; bar sizes shown are the standard-plan reference.",
        "axes": [
            _axis("height", "Height (ft)", "height_ft"),
            _axis("span", "Span (ft)", "span_ft"),
            _axis("cover", "Max Earth Cover (ft)", "max_earth_cover_ft"),
        ],
        "rows": [
            {"key": "T1", "label": "Roof Slab"}, {"key": "T2", "label": "Wall"},
            {"key": "T3", "label": "Invert Slab"}, {"key": "a", "label": "a bars (slabs)"},
            {"key": "b", "label": "b bars (walls)"}, {"key": "e", "label": "e bars (walls vert)"},
            # No weight row: Dane 06-05 asked for it out of the selection
            # popup (it is a plan reference, not something the shop picks by).
            {"key": "B", "label": "Dim B"},
        ],
        "columns": columns,
    }


def _double_box_culvert(_name: str = "") -> dict[str, Any]:
    from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE

    columns = []
    for (span, height, cover), d in sorted(_D81_TABLE.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
        columns.append({
            "height": height, "span": span, "cover": cover,
            "values": {
                "T1": _in(d["T1"]), "T2": _in(d["T2"]), "T3": _in(d["T3"]),
                "a": _bars(d["a_size"], d["a_sp"]), "b": _bars(d["b_size"], d["b_sp"]),
                "e": _bars(d["e_size"], d["e_sp"]), "f": _bars(d["f_size"], d["f_sp"]),
                "h": _bars(d["h_size"], d["h_sp"]), "B": _in(d["B_in"]), "Bm": _in(d["Bm_in"]),
            },
        })
    return {
        "title": "Caltrans D81 — Double Box Culvert",
        "note": "Pick Height, Span, and Max Earth Cover. The selection fills the inputs; bar sizes shown are the standard-plan reference.",
        "axes": [
            _axis("height", "Height (ft)", "height_ft"),
            _axis("span", "Span (ft)", "span_ft"),
            _axis("cover", "Max Earth Cover (ft)", "max_earth_cover_ft"),
        ],
        "rows": [
            {"key": "T1", "label": "Roof Slab"}, {"key": "T2", "label": "Wall"},
            {"key": "T3", "label": "Invert Slab"}, {"key": "a", "label": "a bars (slabs)"},
            {"key": "b", "label": "b bars (ext walls)"}, {"key": "e", "label": "e bars (walls vert)"},
            {"key": "f", "label": "f bars (center wall)"}, {"key": "h", "label": "h bars (center horiz)"},
            {"key": "B", "label": "Dim B"}, {"key": "Bm", "label": "Dim Bm (center wall)"},
        ],
        "columns": columns,
    }


def _junction(_name: str = "") -> dict[str, Any]:
    # Source of truth = the engine's verified D91B table (square plans, Span=Hb;
    # Dane-confirmed against gold barlists). Building the picker from the same
    # table guarantees what the user picks is exactly what the engine generates.
    from vistadetail.engine.rules.junction_structure_rules import _D91B

    columns = []
    for (hb, span, cover), d in sorted(_D91B.items()):
        columns.append({
            "height": hb, "span": span, "cover": cover,
            "values": {
                "ts": _in(d["ts"]), "t": _in(d["t"]), "bs": _in(d["bs"]),
                "a": _bars(d["a_s"], d["a_sp"]), "e": _bars(d["e_s"], d["e_sp"]),
                "b": _bars(d["b_s"], d["b_sp"]), "B": _in(d["B"]),
            },
        })
    return {
        "title": "Caltrans D91 — CIP Junction Structure",
        "note": "Pick Height (Hb), Span, and Max Earth Cover. D91B tabulates square plans (Span = Hb); the thicknesses and bars shown are the exact values used to generate the barlist.",
        "axes": [
            _axis("height", "Height Hb (ft)", "hb_ft"),
            _axis("span", "Span (ft)", "span_ft"),
            _axis("cover", "Max Earth Cover (ft)", "max_earth_cover_ft"),
        ],
        "rows": [
            {"key": "ts", "label": "Top Slab"}, {"key": "t", "label": "Wall"},
            {"key": "bs", "label": "Bottom Slab"}, {"key": "a", "label": "a bars (slabs)"},
            {"key": "e", "label": "e bars (wall ext)"}, {"key": "b", "label": "b bars (wall int)"},
            {"key": "B", "label": "Dim B"},
        ],
        "columns": columns,
    }


def _straight_headwall(_name: str = "") -> dict[str, Any]:
    from vistadetail.engine.rules.headwall_rules import _D89A_ROWS, _D89B_ROWS

    def col(case: str, r: dict) -> dict:
        return {
            "case": case,
            "height": round(r["H"] / 12.0, 4),  # inches -> feet (fmt 'ft' renders ft-in)
            "values": {
                "T": _in(r["T"]), "W": _in(r["W"]), "C": _in(r["C"]),
                "B": _in(r["B"]), "F": _in(r["F"]),
                "c": _bars(r["c_s"], r["c_p"]), "d": _bars(r["d_s"], r["d_p"]),
            },
        }

    columns = []
    # D89A: standard plan tops out at 6'-11" (83"); skip the non-standard tail.
    for r in _D89A_ROWS:
        if r["H"] <= 83:
            columns.append(col("D89A", r))
    for r in _D89B_ROWS:
        columns.append(col("D89B", r))

    return {
        "title": "Caltrans D89 — Reinforced Concrete Headwall",
        "note": "Pick the Loading Case (D89A or D89B), then the wall Height H. The selection fills the inputs; dimensions and bars shown are the standard-plan reference.",
        "axes": [
            _axis("case", "Loading Case", "loading_case", fmt="str"),
            _axis("height", "Height H", "wall_height_ft"),
        ],
        "rows": [
            {"key": "T", "label": "Wall Thickness T"}, {"key": "W", "label": "Width W"},
            {"key": "C", "label": "Dim C"}, {"key": "B", "label": "Dim B"},
            {"key": "F", "label": "Footing F"},
            {"key": "c", "label": "c bars"}, {"key": "d", "label": "d bars"},
        ],
        "columns": columns,
    }


def _wingwall(_name: str = "") -> dict[str, Any]:
    # Source of truth = the engine's verified B3-1A/B/C tables. The straight
    # A/B/C wingwall stem is Retaining Wall Type 1; the design LOAD CASE picks
    # the table (1->B3-1A level, 2->B3-1B 2:1 slope, 3->B3-1C 1.5:1 slope). The
    # flare letter (A/B/C) is independent and does not change the steel, so the
    # picker axes are Load Case + Height (it fills load_case, not wingwall_type).
    from vistadetail.engine.wingwall_tables import DESIGN_H_FT, lookup_case_row
    from vistadetail.engine.schema import fmt_inches

    def zone(spec: str) -> str:
        size, _, sp = (spec or "").partition("@")
        return _bars(size, int(sp)) if sp else (size or "—")

    columns = []
    for case in (1, 2, 3):
        for h in DESIGN_H_FT:
            r = lookup_case_row(case, float(h))
            toe = int(r.get("toe_stirrups", 0) or 0)
            heel = int(r.get("heel_stirrups", 0) or 0)
            columns.append({
                "case": str(case),
                "height": float(h),
                "values": {
                    "W": fmt_inches(r["W"]), "B": fmt_inches(r["B"]),
                    "C": fmt_inches(r["C"]), "F": fmt_inches(r["F"]),
                    "T": fmt_inches(r["T"]), "S": _in(r["S"]),
                    "c": _bars(r["c"], r["S"]), "d": _bars(r["d"], r["S"]),
                    "z1": zone(r["zone1_S"]), "z2": zone(r["zone2_S"]),
                    "stir": (f"toe {toe} / heel {heel}" if (toe or heel) else "—"),
                },
            })
    return {
        "title": "Caltrans B3-1A/B/C — Retaining Wall Type 1 Stem (Wingwall A/B/C)",
        "note": "Straight wingwall (Types A/B/C) stem. Pick the Stem Load Case "
                "(1=B3-1A level, 2=B3-1B 2:1 slope, 3=B3-1C 1.5:1 slope) and the "
                "wall Height H. The selection fills the inputs; dimensions and bars "
                "shown are the standard-plan reference (stem + footing).",
        "axes": [
            _axis("case", "Stem Load Case", "load_case", fmt="str"),
            _axis("height", "Height H", "wall_height_ft"),
        ],
        "rows": [
            {"key": "W", "label": "Footing Width W"}, {"key": "B", "label": "Heel B"},
            {"key": "C", "label": "Toe C"}, {"key": "F", "label": "Footing Thk F"},
            {"key": "T", "label": "Stem Thk T (top)"}, {"key": "S", "label": "Spacing S"},
            {"key": "c", "label": "c bars (back vert)"},
            {"key": "d", "label": "d bars (ftg transv)"},
            {"key": "z1", "label": "Zone 1 s-bars"}, {"key": "z2", "label": "Zone 2 s-bars"},
            {"key": "stir", "label": "Ftg stirrups (toe/heel)"},
        ],
        "columns": columns,
    }


_BUILDERS = {
    "Box Culvert": _box_culvert,
    "Double Box Culvert": _double_box_culvert,
    "Junction Structure": _junction,
    "Straight Headwall": _straight_headwall,
    "Box Culvert Wingwall": _wingwall,
}


def has_table(template_name: str) -> bool:
    return template_name in _BUILDERS


def get_standard_table(template_name: str) -> dict[str, Any] | None:
    builder = _BUILDERS.get(template_name)
    if builder is None:
        return None
    table = builder(template_name)
    table["template"] = template_name
    return table
