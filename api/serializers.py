"""
Serializers — turn engine objects (InputField, BarRow) into plain JSON-safe
dicts.  Kept separate from the FastAPI routes so they are easy to unit-test.
"""

from __future__ import annotations

from typing import Any

from vistadetail.engine.schema import BarRow, InputField

# web/shapes.py is Streamlit-free (base64 / math / pathlib only), so the API can
# reuse the exact same shape thumbnails the Streamlit Type column renders.
from web.shapes import bar_shape_uri, bend_num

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
        # Same data URI (PNG thumbnail or inline SVG fallback) used by Streamlit.
        "shape_uri": bar_shape_uri(b.shape),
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
            "r": {"in": b.leg_r_in, "fmt": b.leg_r_ft_in},
        },
        "notes": b.notes,
        "ref": b.ref,
        "review_flag": b.review_flag,
        "source_rule": b.source_rule,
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
