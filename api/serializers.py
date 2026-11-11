"""
Serializers — turn engine objects (InputField, BarRow) into plain JSON-safe
dicts.  Kept separate from the FastAPI routes so they are easy to unit-test.
"""

from __future__ import annotations

import functools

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


# Rows whose geometry no renderer draws correctly yet. They get a labelled review
# glyph rather than the nearest shape (the "Hook" SVG is a 90° L; Type1.png is a
# two-hook bar), so a thumbnail never implies a confirmed shape.
_REVIEW_GLYPH_ROWS = {("rule_cage_verticals", "Hook")}   # single 180° J-hook verticals


@functools.lru_cache(maxsize=1)
def _review_glyph_uri() -> str:
    import base64
    import io
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(1.2, 0.45), dpi=144)
    ax.axis("off")
    ax.text(0.5, 0.5, "SHAPE: REVIEW", ha="center", va="center", fontsize=7, weight="bold",
            color="#a33", bbox={"boxstyle": "round,pad=0.3", "fc": "white", "ec": "#a33", "ls": "--"})
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", pad_inches=0.02, facecolor="white")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def bar_shape_svg_uri(shape: str, notes: str = "", source_rule: str = "",
                      bend_type: str = "") -> str:
    """Data URI for a shape thumbnail.

    Bend-type symbol first (the only key specific enough when a shape is shared
    by unrelated bars), then per-rule PNG, then shape PNG, then the SVG.
    A missing symbol file simply falls through, so wiring one up before the
    artwork lands changes nothing.
    """
    s = (shape or "Str").strip()
    if (source_rule, s) in _REVIEW_GLYPH_ROWS:
        return _review_glyph_uri()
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
        "length_in": b.length_in,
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
            "h": {"in": b.leg_h_in, "fmt": b.leg_h_ft_in},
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
    """Strict structural parsing; this function alone grants no provenance.

    Callers must bind rows to server-owned source evidence before exporting.
    Raw values are inches; explicit edit_fields carry review-grid dimension
    text. Other formatted/thumbnail fields are display-only.
    """
    import math
    import re
    import unicodedata
    from decimal import Decimal, InvalidOperation
    from vistadetail.engine.gold_overrides import _row_to_barrow
    from web.shapes import _ALL_SHAPES

    if not isinstance(d, dict):
        raise ValueError("Expected a row object")
    allowed = {"mark", "size", "qty", "length_in", "length", "shape", "bend_type", "shape_uri",
               "bend_num", "legs", "notes", "ref", "review_flag", "source_rule", "rule_mark",
               "source_row_id", "trust_state", "edit_fields"}
    if set(d) - allowed:
        raise ValueError("Unsupported row fields: " + ", ".join(sorted(set(d) - allowed)))
    for key in ("mark", "size", "shape", "bend_type", "notes", "ref", "review_flag", "source_rule", "rule_mark"):
        value = d.get(key, "")
        if not isinstance(value, str) or any(unicodedata.category(c) in {"Cc", "Cs"} for c in value):
            raise ValueError(f"{key}: expected text without control characters")
    for key in ("mark", "size", "shape"):
        if not d.get(key, "").strip():
            raise ValueError(f"{key}: required")
    if d["shape"] not in {*_ALL_SHAPES, "Spiral"}:
        raise ValueError("shape: unsupported representation")
    if isinstance(d.get("qty"), (bool, dict, list)) or d.get("qty") is None:
        raise ValueError("qty: expected a positive integer")
    legs = d.get("legs")
    if not isinstance(legs, dict) or set(legs) - set("abcdefghokjr"):
        raise ValueError("legs: expected named bend dimensions")
    edits = d.get("edit_fields", {})
    if not isinstance(edits, dict) or set(edits) - {"length", *"abcdefghokjr"}:
        raise ValueError("edit_fields: unsupported field")
    if any(not isinstance(v, str) or any(unicodedata.category(c) in {"Cc", "Cs"} for c in v) for v in edits.values()):
        raise ValueError("edit_fields: expected dimension text")

    def raw(value, label):
        if isinstance(value, (bool, dict, list)):
            raise ValueError(f"{label}: expected a numeric dimension")
        return "" if value is None else str(value)

    # Review grid uses feet-inches text; raw *_in values remain inches.
    # Normalize the common 5-3 shorthand to the same strict gold parser. A
    # bare review number retains the existing grid's decimal-feet convention.
    for key, value in edits.items():
        value = value.strip()
        if re.fullmatch(r"\d+\s*-\s*\d+(?:\.\d+)?(?:\s+\d+/\d+)?", value):
            value = value.replace("-", "'-", 1) + '\"'
        elif value and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value):
            value = str(float(value) * 12)
        edits = {**edits, key: value}
    try:
        qty = Decimal(str(d["qty"]))
        if not qty.is_finite() or qty > 9007199254740991:
            raise ValueError("qty: exceeds JSON/JavaScript safe integer representation")
    except InvalidOperation as exc:
        raise ValueError("qty: invalid integer") from exc
    from vistadetail.engine.schema import LENGTH_WITHHELD_TEXT
    if edits.get("length", "").strip().upper() == LENGTH_WITHHELD_TEXT:   # grid echoed the label back
        edits = {k: v for k, v in edits.items() if k != "length"}
    if "length" not in edits and isinstance(d.get("length_in"), (int, float)) and d["length_in"] <= 0:
        raise ValueError(
            f"Mark {d['mark']}: cut length withheld, review required"
            + (f" ({d.get('review_flag')})" if d.get("review_flag") else "")
            + ". Enter the confirmed length in the review grid before exporting.")
    row = {"Mark": d["mark"], "Size": d["size"], "Qty": str(d["qty"]),
           "Length": edits.get("length", raw(d.get("length_in"), "length_in")),
           "Shape": d["shape"], "Bend #": d.get("bend_type", ""),
           "Notes": d.get("notes", ""), "Ref": d.get("ref", "")}
    for letter in "abcdefghokjr":
        value = legs.get(letter)
        if isinstance(value, dict):
            if "in" not in value:
                raise ValueError(f"leg {letter}: missing inches")
            value = value["in"]
        row[f"Leg {letter.upper()}"] = edits.get(letter, raw(value, letter))
    # Reuse the hardened gold-input numeric parser; parsing here confers NO gold
    # provenance. All trust/source labels are assigned by the source-run layer.
    bar = _row_to_barrow(row)
    assert bar is not None
    if not math.isfinite(bar.length_in * bar.qty):
        raise ValueError("length/quantity: numeric overflow")
    for key in ("source_rule", "rule_mark", "review_flag", "notes", "ref"):
        setattr(bar, key, d.get(key, ""))
    return bar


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
