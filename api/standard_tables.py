"""
api/standard_tables.py — Caltrans standard-plan tables as clickable pickers.

For templates backed by a Caltrans table, the desktop UI can pop the table up
and let the user drill down (Height -> Span -> Max Earth Cover). The chosen cell
fills the matching input fields; the reinforcement shown is reference.

Each table is returned as a self-describing grid:
  axes     : drill-down order (top-to-bottom header rows), each {key,label}
  inputMap : axis key -> template input field name (what a pick fills)
  rows     : reference data rows (the body), each {key,label}
  columns  : every leaf config, each = {<axis values>, "values": {row_key: str}}

Streamlit-free; safe in the bundled sidecar.
"""

from __future__ import annotations

from typing import Any


def _bars(size: str, spacing: float) -> str:
    return f"{size} @ {spacing:g}\""


def _in(v: float) -> str:
    return f"{v:g}\""


def _box_culvert() -> dict[str, Any]:
    # The engine's own D80 table drives generation, so display it (not the
    # auto-fill table) — what you see is what gets generated.
    from vistadetail.engine.rules.box_culvert_rules import _D80

    columns = []
    # Sort height-first (then span, then cover) so the Height row groups cleanly
    # for the Height -> Span -> Cover drill-down.
    for (span, height, cover), d in sorted(_D80.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
        columns.append({
            "height": height,
            "span": span,
            "cover": cover,
            "values": {
                "T1": _in(d["T1"]), "T2": _in(d["T2"]), "T3": _in(d["T3"]),
                "a": _bars(d["a_s"], d["a_sp"]),
                "b": _bars(d["b_s"], d["b_sp"]),
                "e": _bars(d["e_s"], d["e_sp"]),
                "B": _in(d["B"]),
                "lblf": f"{d['lblf']} lb/lf",
            },
        })
    return {
        "title": "Caltrans D80 — Single Box Culvert",
        "note": "Pick Height, then Span, then Max Earth Cover. The selection fills the inputs; bar sizes shown are the standard-plan reference.",
        "inputMap": {"height": "height_ft", "span": "span_ft", "cover": "max_earth_cover_ft"},
        "axes": [
            {"key": "height", "label": "Height (ft)"},
            {"key": "span", "label": "Span (ft)"},
            {"key": "cover", "label": "Max Earth Cover (ft)"},
        ],
        "rows": [
            {"key": "T1", "label": "Roof Slab"},
            {"key": "T2", "label": "Wall"},
            {"key": "T3", "label": "Invert Slab"},
            {"key": "a", "label": "a bars (slabs)"},
            {"key": "b", "label": "b bars (walls)"},
            {"key": "e", "label": "e bars (walls vert)"},
            {"key": "B", "label": "Dim B"},
            {"key": "lblf", "label": "Weight"},
        ],
        "columns": columns,
    }


def _double_box_culvert() -> dict[str, Any]:
    from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE

    columns = []
    for (span, height, cover), d in sorted(_D81_TABLE.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
        columns.append({
            "height": height,
            "span": span,
            "cover": cover,
            "values": {
                "T1": _in(d["T1"]), "T2": _in(d["T2"]), "T3": _in(d["T3"]),
                "a": _bars(d["a_size"], d["a_sp"]),
                "b": _bars(d["b_size"], d["b_sp"]),
                "e": _bars(d["e_size"], d["e_sp"]),
                "f": _bars(d["f_size"], d["f_sp"]),
                "h": _bars(d["h_size"], d["h_sp"]),
                "B": _in(d["B_in"]),
                "Bm": _in(d["Bm_in"]),
            },
        })
    return {
        "title": "Caltrans D81 — Double Box Culvert",
        "note": "Pick Height, then Span, then Max Earth Cover. The selection fills the inputs; bar sizes shown are the standard-plan reference.",
        "inputMap": {"height": "height_ft", "span": "span_ft", "cover": "max_earth_cover_ft"},
        "axes": [
            {"key": "height", "label": "Height (ft)"},
            {"key": "span", "label": "Span (ft)"},
            {"key": "cover", "label": "Max Earth Cover (ft)"},
        ],
        "rows": [
            {"key": "T1", "label": "Roof Slab"},
            {"key": "T2", "label": "Wall"},
            {"key": "T3", "label": "Invert Slab"},
            {"key": "a", "label": "a bars (slabs)"},
            {"key": "b", "label": "b bars (ext walls)"},
            {"key": "e", "label": "e bars (walls vert)"},
            {"key": "f", "label": "f bars (center wall)"},
            {"key": "h", "label": "h bars (center horiz)"},
            {"key": "B", "label": "Dim B"},
            {"key": "Bm", "label": "Dim Bm (center wall)"},
        ],
        "columns": columns,
    }


def _junction() -> dict[str, Any]:
    from web.caltrans_tables import TABLE_D91B

    columns = []
    for (hb, span), covers in sorted(TABLE_D91B.items()):
        for cover, d in sorted(covers.items()):
            columns.append({
                "height": hb,
                "span": span,
                "cover": cover,
                "values": {
                    "ts": _in(d["ts"]), "t": _in(d["t"]), "bs": _in(d["bs"]),
                    "a": _bars(*d["a"]), "e": _bars(*d["e"]), "b": _bars(*d["b"]),
                    "B": _in(d["B_in"]),
                },
            })
    return {
        "title": "Caltrans D91 — CIP Junction Structure",
        "note": "Pick Height (Hb), then Span, then Max Earth Cover. The selection fills the inputs; thicknesses and bars shown are the standard-plan reference.",
        "inputMap": {"height": "hb_ft", "span": "span_ft", "cover": "max_earth_cover_ft"},
        "axes": [
            {"key": "height", "label": "Height Hb (ft)"},
            {"key": "span", "label": "Span (ft)"},
            {"key": "cover", "label": "Max Earth Cover (ft)"},
        ],
        "rows": [
            {"key": "ts", "label": "Top Slab"},
            {"key": "t", "label": "Wall"},
            {"key": "bs", "label": "Bottom Slab"},
            {"key": "a", "label": "a bars (slabs)"},
            {"key": "e", "label": "e bars (wall ext)"},
            {"key": "b", "label": "b bars (wall int)"},
            {"key": "B", "label": "Dim B"},
        ],
        "columns": columns,
    }


_BUILDERS = {
    "Box Culvert": _box_culvert,
    "Double Box Culvert": _double_box_culvert,
    "Junction Structure": _junction,
}


def has_table(template_name: str) -> bool:
    return template_name in _BUILDERS


def get_standard_table(template_name: str) -> dict[str, Any] | None:
    builder = _BUILDERS.get(template_name)
    if builder is None:
        return None
    table = builder()
    table["template"] = template_name
    return table
