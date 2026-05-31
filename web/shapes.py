"""web/shapes.py — Bar shape thumbnail rendering for the Streamlit web UI.

Two rendering paths:
  1. Static PNG  — shape name matches a file in static/shapes/<name>.png
                   (e.g. s6.png, t14.png, u.png …).  Drop a file → it
                   appears automatically in the Type column, web AND PDF.
  2. Inline SVG  — fallback for any shape without a matching PNG file.
                   Drawn programmatically on a 92×54 canvas.

Adding a new shape icon:
  • Draw it in your vector app, export as PNG (~1200px wide, tight crop).
  • Save to static/shapes/<lowercase_shape_name>.png
  • The loader picks it up on the next app restart — no code changes needed.
"""

from __future__ import annotations

import base64
import math
from pathlib import Path

# ── Static PNG loader ─────────────────────────────────────────────────────────
_SHAPES_DIR = Path(__file__).parent.parent / "static" / "shapes"

_PNG_CACHE: dict[str, str] = {}   # shape name → data URI (populated on demand)

# Shape names that don't follow the default <shape.lower()>.png naming convention.
# Add entries here when a PNG file has a different name than the shape code.
_PNG_ALIAS: dict[str, str] = {
    "C": "Cbar",       # static/shapes/Cbar.png  (C-bar / hairpin)
    "S": "Standees",   # static/shapes/Standees.png  (S-standee)
}


def _load_png_uri(shape: str) -> str | None:
    """Return a base64 PNG data URI for *shape* if a matching file exists.

    Checks _PNG_ALIAS first so shapes like "C" and "S" can map to
    Cbar.png and Standees.png instead of c.png / s.png.
    """
    cache_key = shape.lower()
    if cache_key in _PNG_CACHE:
        return _PNG_CACHE[cache_key]
    # Resolve filename: use alias if defined, otherwise shape.lower()
    filename = _PNG_ALIAS.get(shape, shape.lower())
    candidate = _SHAPES_DIR / f"{filename}.png"
    if candidate.exists():
        b64 = base64.b64encode(candidate.read_bytes()).decode()
        uri = f"data:image/png;base64,{b64}"
        _PNG_CACHE[cache_key] = uri
        return uri
    return None


# ── Shape → default Bend # ────────────────────────────────────────────────────
# Fallback when a BarRow has no explicit bend_type set.
# Based on SCS Typical Bar Bends chart / Caltrans bend type numbers.
_SHAPE_BEND_DEFAULT: dict[str, str] = {
    "Str":    "1",    # Type 1   — straight bar (standard hooks)
    "L":      "8",    # Type 8   — L-bar, 90° hook one end
    "Hook":   "8",    # Type 8   — same as L-bar
    "U":      "2",    # Type 2   — U-bar / stirrup
    "C":      "11",   # Type 11  — C-bar / hairpin
    "S":      "14",   # Type 14  — S-standee
    "Rng":    "10",   # Type 10  — full circular ring
    "Hoop":   "10",   # Type 10  — also a ring form
    "Rect":   "T1",   # Type T1  — closed rectangular hoop
    "S6":     "S6",   # Type S6  — rectangular hoop variant
    "T14":    "T14",  # Type T14 — notched rectangular hoop (G2 expanded inlet)
    "Spiral": "SP1",  # SP1      — spiral / coil
}


def bend_num(bar) -> str:
    """Return the Bend # string to display for *bar*.

    Explicit bend_type on the BarRow takes priority; otherwise falls back to
    the shape-based default from the SCS Typical Bar Bends chart.
    """
    explicit = (bar.bend_type or "").strip()
    if explicit:
        return explicit
    return _SHAPE_BEND_DEFAULT.get((bar.shape or "").strip(), "")


# ── SVG fallback renderer ─────────────────────────────────────────────────────
_W, _H = 92, 54
_LW    = 2.2
_M     = 9    # margin


def _ln(x1: float, y1: float, x2: float, y2: float) -> str:
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>'


def _arc(cx: float, cy: float, r: float, a0_deg: float, a1_deg: float) -> str:
    """SVG arc from a0 to a1 (degrees, 0=right, clockwise)."""
    a0 = math.radians(a0_deg)
    a1 = math.radians(a1_deg)
    sx = cx + r * math.cos(a0);  sy = cy + r * math.sin(a0)
    ex = cx + r * math.cos(a1);  ey = cy + r * math.sin(a1)
    laf = 1 if abs(a1_deg - a0_deg) > 180 else 0
    return f'<path d="M {sx:.1f},{sy:.1f} A {r},{r} 0 {laf},1 {ex:.1f},{ey:.1f}"/>'


def _svg_fallback(shape: str) -> str:
    """Render *shape* as an inline SVG data URI."""
    W, H, lw, m = _W, _H, _LW, _M
    segs: list[str] = []

    if shape == "Str":
        y = H * 0.44
        segs.append(_ln(m, y, W - m, y))

    elif shape in ("L", "Hook"):
        yt = H * 0.35
        segs.append(_ln(m, yt, W - m, yt))
        segs.append(_ln(m, yt, m, H - m))

    elif shape == "U":
        xl, xr = m + 6, W - m - 6
        yt, yb = m + 4, H - m
        segs.append(_ln(xl, yt, xr, yt))
        segs.append(_ln(xl, yt, xl, yb))
        segs.append(_ln(xr, yt, xr, yb))

    elif shape == "C":
        # C-bar / a-bar: a long, shallow bar that curves down ~90° at the right.
        segs.append('<path d="M 9,15 Q 74,16 80,44"/>')

    elif shape == "Jbar":
        # J-bar (asymmetric hook bar): top leg (O), left leg (B) with a 180°
        # return hook at the top, rounded bottom-left corner (R), bottom leg (D).
        xl = m + 8           # 17  left leg
        yt = m + 4           # 13
        yb = H - m - 4       # 41
        xr = W - m           # 83
        R = 8
        segs.append(_ln(xl, yt, xr, yt))                 # top leg (O)
        segs.append(_ln(xl, yt + 6, xl, yb - R))         # left leg (B)
        segs.append(_arc(xl + R, yb - R, R, 180, 90))    # bottom-left bend (R)
        segs.append(_ln(xl + R, yb, xr, yb))             # bottom leg (D)
        # 180° return hook at the top of the left leg
        segs.append(_arc(xl + 4, yt + 6, 4, 270, 90))

    elif shape == "S6":
        # Rectangular hoop with a lap leg on the right (G2 inlet HP1).
        xl, xr = m + 2, W - m - 2       # 11, 81
        yt, yb = m + 3, H - m - 3       # 12, 42
        segs.append(_ln(xl, yt, xr, yt))
        segs.append(_ln(xr, yt, xr, yb))
        segs.append(_ln(xr, yb, xl, yb))
        segs.append(_ln(xl, yb, xl, yt))
        lap_x = xr - 9                  # 72  lap leg, extends past the bottom
        segs.append(_ln(lap_x, yt + 4, lap_x, yb + 6))

    elif shape == "T14":
        # Notched (stepped) rectangular hoop (G2 expanded inlet HP2).
        segs.append(_ln(44, 10, 83, 10))   # top of upper box
        segs.append(_ln(83, 10, 83, 44))   # right edge
        segs.append(_ln(83, 44, 9, 44))    # bottom edge
        segs.append(_ln(9, 44, 9, 23))     # left edge
        segs.append(_ln(9, 23, 55, 23))    # top of lower box (extends right)
        segs.append(_ln(55, 23, 55, 29))   # notch tongue, right side
        segs.append(_ln(55, 29, 44, 29))   # notch tongue, bottom
        segs.append(_ln(44, 29, 44, 10))   # step riser up to upper box

    elif shape == "S":
        xl  = m + 19;  xr = W - m - 19
        yt  = m + 5;   yk = yt + 19
        lx  = xl + 12; rx = xr + 12
        yb  = yk + 12
        segs.append(_ln(xl, yt, xr, yt))
        segs.append(_ln(xr, yt, xr, yk))
        segs.append(_ln(xr, yk, rx, yb))
        segs.append(_ln(xl, yt, xl, yk))
        segs.append(_ln(xl, yk, lx, yb))

    elif shape == "Hoop":
        xl    = m + 6;  xr = W * 0.60
        yt    = m + 5;  yb = H - m - 5
        x_ext = xr + 16
        gap   = 7
        segs.append(_ln(xl, yt, x_ext, yt))
        segs.append(_ln(xl, yt, xl, yb))
        segs.append(_ln(xl, yb, xr, yb))
        segs.append(_ln(xr, yb, xr, yt + gap))
        segs.append(_ln(x_ext, yt, x_ext, yt + 12))

    elif shape == "Rect":
        xl, xr = m + 4, W - m - 4
        yt, yb = m + 6, H - m - 6
        segs.append(_ln(xl, yt, xr, yt))
        segs.append(_ln(xr, yt, xr, yb))
        segs.append(_ln(xr, yb, xl, yb))
        segs.append(_ln(xl, yb, xl, yt))

    elif shape == "Rng":
        cx, cy = W / 2, H / 2
        r = min(W, H) / 2 - m
        segs.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}"/>')

    else:
        # Unknown — render as straight bar
        y = H * 0.44
        segs.append(_ln(m, y, W - m, y))

    inner = "".join(segs)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        f'<rect width="{W}" height="{H}" fill="white" rx="3"/>'
        f'<g stroke="#1a1d23" stroke-width="{lw}" fill="none" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'{inner}'
        f'</g></svg>'
    )
    b64 = base64.b64encode(svg.encode()).decode()
    return f"data:image/svg+xml;base64,{b64}"


# ── Public API ────────────────────────────────────────────────────────────────

def bar_shape_uri(shape: str) -> str:
    """Return a data URI (PNG or SVG) for the given rebar shape name.

    Tries static/shapes/<name>.png first; falls back to inline SVG.
    This is the single call site used by the Streamlit Type column.
    """
    shape = (shape or "Str").strip()
    png = _load_png_uri(shape)
    if png:
        return png
    return _svg_fallback(shape)
