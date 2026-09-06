"""
Serializers — turn engine objects (InputField, BarRow) into plain JSON-safe
dicts.  Kept separate from the FastAPI routes so they are easy to unit-test.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from vistadetail.engine.schema import BarRow, InputField

# We use web/shapes.py's programmatic inline-SVG renderer (_svg_fallback) for
# most shapes so the barlist Type column shows crisp vector line-art (the
# diagrams / "S" standee look) instead of the old PNG thumbnails.
from web.shapes import _svg_fallback, bend_num

# Coil/hoop variants without a dedicated drawing reuse the closest one.
_SVG_SHAPE_ALIAS = {"Hoop": "Rect", "Spiral": "Rng"}

# Hand-drawn PNGs supplied by the user for a few shapes. J-bars share engine
# shape "C" with C-bars and use the same drawing (Caltrans bend type 11).
# Missing file -> falls back to the SVG drawing.
_DESKTOP_SHAPES_DIR = Path(__file__).parent.parent / "static" / "shapes" / "desktop"
_SHAPES_DIR = Path(__file__).parent.parent / "static" / "shapes"
_PNG_OVERRIDE = {"C": "cbar.png", "S6": "s6.png", "T14": "t14.png"}

# Per-rule PNG overrides (files live in static/shapes/). Lets the same engine
# shape ("C") show a template-specific drawing — e.g. box-culvert 'a' bars use a
# single-hook image, double-box 'a' bars a two-hook image. Takes priority over
# the shape-based override below.
# NOTE: the PNG filenames don't match their drawings — mapped here by content:
#   singleboxculverthaunchbar.png = single-hook  -> single box 'a' bars
#   singleboxculvertabar.png      = U / stirrup   -> single box haunch (type 16)
#   doubleboxculverthaunchbar.png = two C-hooks   -> double box 'a' bars
_RULE_PNG_OVERRIDE = {
    "rule_bc_a_bars":       "singleboxculverthaunchbar.png",
    "rule_dbc_a_bars":      "doubleboxculverthaunchbar.png",
    "rule_bc_haunch_bars":  "singleboxculvertabar.png",
}
# Small Type-column symbol keyed by BEND TYPE. Needed where a shape is shared
# by unrelated bars: the G-inlet curb splice dowel carries shape "S", which the
# shape lookup resolves to the S-standee picture. The bend type is specific to
# the bar, so it picks the right symbol (Waldo, 2026-09-05).
#
# These point at the CLEAN, undimensioned exports. The annotated artwork
# (detailAginlet.png) stays in web/shapes.py SHAPE_FIGURE_FILES for the
# expanded view, where there is room to read the 2" and 6" callouts.
#
# Naming runs opposite to the t1drawing/t1clickable pair elsewhere in
# static/shapes: here "clickable" is the clean thumbnail and the bare name is
# the annotated one. Kept as exported rather than renamed, so a re-export from
# the .af source drops straight in.
_BEND_TYPE_PNG_OVERRIDE = {
    "0":  "detailAginletclickable.png",
    "0B": "detailBginletclickable.png",
}
_PNG_CACHE: dict[str, str] = {}


def _png_uri_from(dir_path: Path, fn: str, cache_key: str) -> str | None:
    if cache_key in _PNG_CACHE:
        return _PNG_CACHE[cache_key]
    path = dir_path / fn
    if path.exists():
        uri = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
        _PNG_CACHE[cache_key] = uri
        return uri
    return None


def _override_png_uri(shape: str) -> str | None:
    fn = _PNG_OVERRIDE.get(shape)
    return _png_uri_from(_DESKTOP_SHAPES_DIR, fn, f"shape:{shape}") if fn else None


def _rule_png_uri(source_rule: str) -> str | None:
    fn = _RULE_PNG_OVERRIDE.get(source_rule)
    return _png_uri_from(_SHAPES_DIR, fn, f"rule:{source_rule}") if fn else None


def _bend_type_png_uri(bend_type: str) -> str | None:
    fn = _BEND_TYPE_PNG_OVERRIDE.get((bend_type or "").strip())
    return _png_uri_from(_SHAPES_DIR, fn, f"btype:{bend_type}") if fn else None


def bar_shape_svg_uri(shape: str, notes: str = "", source_rule: str = "",
                      bend_type: str = "") -> str:
    """Data URI for a shape thumbnail.

    Bend-type symbol first (the only key specific enough when a shape is shared
    by unrelated bars), then per-rule PNG, then shape PNG, then the SVG.
    A missing symbol file simply falls through, so wiring one up before the
    artwork lands changes nothing.
    """
    s = (shape or "Str").strip()
    btype_png = _bend_type_png_uri(bend_type)
    if btype_png:
        return btype_png
    rule_png = _rule_png_uri(source_rule)
    if rule_png:
        return rule_png
    png = _override_png_uri(s)
    if png:
        return png
    return _svg_fallback(_SVG_SHAPE_ALIAS.get(s, s))

# Map Python types used by InputField.dtype to JSON-friendly names.
_DTYPE_NAMES = {float: "float", int: "int", str: "str", bool: "bool"}


def dtype_name(dtype: type) -> str:
    return _DTYPE_NAMES.get(dtype, getattr(dtype, "__name__", "str"))


def input_field_to_dict(f: InputField) -> dict[str, Any]:
    """Serialize one InputField into the schema a frontend needs to render it."""
    return {
        "name": f.name,
        "dtype": dtype_name(f.dtype),
        "label": f.label or f.name,
        "min": f.min,
        "max": f.max,
        "choices": list(f.choices) if f.choices else None,
        "choice_labels": dict(f.choice_labels) if f.choice_labels else None,
        "default": f.default,
        "hint": f.hint,
        "group": f.group,
        # Convenience flag: the web UI treats *_ft float fields as feet-inches
        # text inputs.  Surface it so any frontend can do the same.
        "is_feet_inches": f.dtype == float and f.name.endswith("_ft"),
    }


def bar_row_to_dict(b: BarRow) -> dict[str, Any]:
    """Serialize one BarRow with both raw (inches) and formatted (ft-in) values."""
    return {
        "mark": b.mark,
        "size": b.size,
        "qty": b.qty,
        "length_in": round(b.length_in, 4),
        "length": b.length_ft_in,
        "shape": b.shape,
        "bend_type": b.bend_type,
        # Crisp inline-SVG line-art (not the PNG thumbnails).
        "shape_uri": bar_shape_svg_uri(b.shape, b.notes, b.source_rule,
                                       b.bend_type),
        "bend_num": bend_num(b),
        "legs": {
            "a": {"in": b.leg_a_in, "fmt": b.leg_a_ft_in},
            "b": {"in": b.leg_b_in, "fmt": b.leg_b_ft_in},
            "c": {"in": b.leg_c_in, "fmt": b.leg_c_ft_in},
            "d": {"in": b.leg_d_in, "fmt": b.leg_d_ft_in},
            "e": {"in": b.leg_e_in, "fmt": b.leg_e_ft_in},
            "f": {"in": b.leg_f_in, "fmt": b.leg_f_ft_in},
            "g": {"in": b.leg_g_in, "fmt": b.leg_g_ft_in},
            "o": {"in": b.leg_o_in, "fmt": b.leg_o_ft_in},
            "k": {"in": b.leg_k_in, "fmt": b.leg_k_ft_in},
            "j": {"in": b.leg_j_in, "fmt": b.leg_j_ft_in},
            "r": {"in": b.leg_r_in, "fmt": b.leg_r_ft_in},
        },
        "notes": b.notes,
        "ref": b.ref,
        "review_flag": b.review_flag,
        "source_rule": b.source_rule,
        # The rule's own name (V1, HP1, BM1). Pairs with source_rule to key the
        # diagram bar-tag zones; `mark` is positional and cannot.
        "rule_mark": b.rule_mark,
    }


def bar_row_from_dict(d: dict[str, Any]) -> BarRow:
    """Inverse of bar_row_to_dict — rebuild a BarRow from client JSON.

    Used by the export endpoints when the client sends its on-screen (possibly
    user-edited) rows instead of re-running the engine. Reads the raw inch
    values; the formatted strings are display-only and ignored.
    """
    legs = d.get("legs") or {}

    def _leg(k: str) -> float | None:
        v = legs.get(k)
        v = v.get("in") if isinstance(v, dict) else v
        return float(v) if v is not None else None

    return BarRow(
        mark=str(d.get("mark") or ""),
        size=str(d.get("size") or ""),
        qty=int(d.get("qty") or 0),
        length_in=float(d.get("length_in") or 0.0),
        shape=str(d.get("shape") or "Str"),
        bend_type=str(d.get("bend_type") or ""),
        leg_a_in=_leg("a"), leg_b_in=_leg("b"), leg_c_in=_leg("c"),
        leg_d_in=_leg("d"), leg_e_in=_leg("e"), leg_f_in=_leg("f"),
        leg_g_in=_leg("g"), leg_o_in=_leg("o"), leg_k_in=_leg("k"),
        leg_j_in=_leg("j"), leg_r_in=_leg("r"),
        notes=str(d.get("notes") or ""),
        ref=str(d.get("ref") or ""),
        review_flag=str(d.get("review_flag") or ""),
        source_rule=str(d.get("source_rule") or "edited_rows"),
        rule_mark=str(d.get("rule_mark") or ""),
    )


def cut_plan_to_dict(
    plan,
    requests=None,
    stock_len_ft: float = 60.0,
    kerf_in: float = 0.0,
) -> dict[str, Any]:
    """Serialize a CutPlan into the shape the Cut Plan panel renders.

    Organised by bar size, then by shear LOAD rather than by individual stock
    bar: the shear stacks bars and cuts them together, so one load is one trip
    to the machine and is the unit an operator actually works from.
    """
    from vistadetail.engine.cut_optimizer import BUNDLE_CAPACITY, DEFAULT_BUNDLE_CAPACITY
    from vistadetail.engine.schema import fmt_inches

    stock_in = stock_len_ft * 12.0
    sizes: list[dict[str, Any]] = []

    for size in sorted(plan.by_size):
        bars = plan.by_size[size]
        if not bars:
            continue
        loads = []
        for load in plan.bundle_loads(size):
            p = load.pattern
            loads.append({
                "seq": load.seq,
                "bars": load.bars,
                "cuts": p.describe(),
                # Strokes AND yield. One stroke cuts the whole stack, so on a
                # 4-bar load a single cut at 6'-7" drops four pieces — reporting
                # only the per-bar count reads as "1 piece" to the operator.
                "cut_items": [
                    {
                        "length_in": ln,
                        "length": fmt_inches(ln),
                        "cuts": n,
                        "pieces": pieces,
                    }
                    for ln, n, pieces in load.steps()
                ],
                "pieces_per_bar": len(p.cuts),
                "pieces": len(p.cuts) * load.bars,
                "strokes": load.strokes,
                "drop_in": round(p.drop_in, 4),
                "drop": fmt_inches(p.drop_in),
                "drop_pct": round(100.0 * p.drop_in / p.stock_len_in, 1) if p.stock_len_in else 0.0,
                # Over the threshold it is stock going back on the rack, so it
                # must not be presented to the shop as waste.
                "is_remnant": p.is_remnant(plan.remnant_min_in),
            })

        drop_in = sum(b.waste_in for b in bars)
        waste_in = plan.total_waste_in().get(size, 0.0)
        remnant_in = plan.total_remnant_in().get(size, 0.0)
        lb = plan.lower_bound.get(size)
        sizes.append({
            "size": size,
            "bars": len(bars),
            "pieces": sum(len(b.cuts) for b in bars),
            "lower_bound": lb,
            # Only ever true when the plan actually reaches a proven floor. A
            # bound that is not reached is NOT evidence a better plan exists,
            # so the UI must not present it as a target.
            "is_minimal": plan.is_material_optimal(size),
            "bundle_capacity": BUNDLE_CAPACITY.get(size, DEFAULT_BUNDLE_CAPACITY),
            "known_capacity": size in BUNDLE_CAPACITY,
            "drop_in": round(drop_in, 4),
            "drop": fmt_inches(drop_in),
            "drop_pct": plan.waste_pct().get(size, 0.0),
            "waste_in": round(waste_in, 4),
            "waste": fmt_inches(waste_in),
            "remnant_in": round(remnant_in, 4),
            "remnant": fmt_inches(remnant_in),
            "loads": loads,
        })

    return {
        "stock_len_ft": stock_len_ft,
        "stock_len": fmt_inches(stock_in),
        "kerf_in": kerf_in,
        "total_weight_lb": plan.total_weight_lb(),
        "scrap_weight_lb": plan.scrap_weight_lb(),
        "remnant_weight_lb": plan.remnant_weight_lb(),
        "remnant_min_in": plan.remnant_min_in,
        "total_bars": sum(s["bars"] for s in sizes),
        "total_loads": sum(len(s["loads"]) for s in sizes),
        "sizes": sizes,
        "notes": plan.generate_notes(requests, stock_lengths_ft=[int(stock_len_ft)]),
    }


def log_lines_to_list(lines) -> list[dict[str, str]]:
    """Serialize ReasoningLogger 5-tuples into labelled dicts."""
    out = []
    for ln in lines:
        ts, tag, msg, detail, source = (list(ln) + ["", "", "", "", ""])[:5]
        out.append({
            "timestamp": ts,
            "tag": tag,
            "message": msg,
            "detail": detail,
            "source": source,
        })
    return out
