"""web/shapes.py — Bar shape thumbnail rendering for the barlist Type column.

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
import hashlib
import io
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

# ── Static PNG loader ─────────────────────────────────────────────────────────
_SHAPES_DIR = Path(__file__).parent.parent / "static" / "shapes"

_PNG_CACHE: dict[str, str] = {}   # shape name → data URI (populated on demand)

# Shape names that don't follow the default <shape.lower()>.png naming convention.
# Add entries here when a PNG file has a different name than the shape code.
_PNG_ALIAS: dict[str, str] = {
    "C": "Cbar",       # static/shapes/Cbar.png  (C-bar / hairpin)
    "S": "Standees",   # static/shapes/Standees.png  (S-standee)
}

# Shapes that always use the clean SVG fallback — even if a PNG file exists.
# The labeled reference PNGs (str.png, u.png, etc.) look bad at small size.
_SVG_ONLY: set[str] = {"Str", "U", "L", "L13", "Hook", "Hoop", "Rect", "Rng", "Jbar"}


def _load_png_uri(shape: str) -> str | None:
    """Return a base64 PNG data URI for *shape* if a matching file exists.

    Checks _PNG_ALIAS first so shapes like "C" and "S" can map to
    Cbar.png and Standees.png instead of c.png / s.png.
    Shapes in _SVG_ONLY always return None so the SVG fallback is used.
    """
    if shape in _SVG_ONLY:
        return None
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
    "Str":    "",     # straight bar — no bend type (per Dane: leave blank)
    "L":      "8",    # Type 8   — L-bar, 90° hook one end
    "L13":    "13",   # Type 13  — battered leg + radiused 90° hook (R=9")
    "Hook":   "8",    # Type 8   — same as L-bar
    "U":      "2",    # Type 2   — U-bar / stirrup
    "C":      "11",   # Type 11  — C-bar / hairpin
    "S":      "14",   # Type 14  — S-standee
    "Rng":    "10",   # Type 10  — full circular ring
    "Hoop":   "10",   # Type 10  — also a ring form
    "Rect":   "T1",   # Type T1  — closed rectangular hoop
    "S6":     "S6",   # Type S6  — rectangular hoop variant
    "T14":    "T14",  # Type T14 — notched rectangular hoop (G2 expanded inlet)
    "T2":     "T2",   # Type T2  — closed hoop w/ hook tab (Type D parapet)
    "Z":      "30",   # Type 30  — double-angled offset / Z bar (Dane 8-8)
    "T9":     "T9",   # Type T9  — 45deg leg A + horizontal B + down leg G
    "Spiral": "SP1",  # SP1      — spiral / coil
}


# Bends whose chart carries E and F (Dane 2026-11-21, notched hoops: "You need
# input E and F", shown "only when it's for that bend"). Other rows keep their
# E/F values off the printed barlist as before (headwall and wingwall rows use
# them for internal geometry), so the columns are gated on the bend, not on
# whether a value exists.
EF_COLUMN_SHAPES = frozenset({"T14"})
_EF_LEGS = [("E", "leg_e_in"), ("F", "leg_f_in")]


def ef_legs(bars) -> list:
    """[("E", "leg_e_in"), ("F", "leg_f_in")] when a notched hoop is listed, else []."""
    return list(_EF_LEGS) if any((b.shape or "").strip() in EF_COLUMN_SHAPES for b in bars) else []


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


# ── Shape geometry ────────────────────────────────────────────────────────────
#
# A segment is plain data, not a rendered string. The same numbers drive two
# renderers: the small unlabelled Type-column thumbnail (below) and the large
# expanded bend detail in the app, which draws each leg's dimension letter
# beside it. One source of geometry, so the two can never drift.
#
# ``letter`` is the Caltrans/CRSI dimension letter for that leg, taken from the
# SCS "Typical Bar Bends" chart (data/standards/scan_20260131.pdf) and cross-
# checked against BEND_TYPE_DIMS in engine/bend_types.py. It is None where the
# segment carries no dimension of its own, and None throughout for the shapes
# in the "not yet verified" group below.

def _ln(x1: float, y1: float, x2: float, y2: float,
        letter: str | None = None) -> dict:
    return {"kind": "line", "pts": [x1, y1, x2, y2], "letter": letter}


def _arc(cx: float, cy: float, r: float, a0_deg: float, a1_deg: float,
         letter: str | None = None) -> dict:
    """Arc from a0 to a1 (degrees, 0=right, clockwise)."""
    return {"kind": "arc", "pts": [cx, cy, r, a0_deg, a1_deg], "letter": letter}


def _quad(x0: float, y0: float, cx: float, cy: float, x1: float, y1: float,
          letter: str | None = None) -> dict:
    """Quadratic bezier — a radiused corner."""
    return {"kind": "quad", "pts": [x0, y0, cx, cy, x1, y1], "letter": letter}


def _circ(cx: float, cy: float, r: float, letter: str | None = None) -> dict:
    return {"kind": "circle", "pts": [cx, cy, r], "letter": letter}


# Shapes whose drawing has been checked leg-by-leg against the bar-bend chart,
# so their dimension letters are trustworthy. Everything else renders unlabelled
# until its geometry is redrawn to match the chart — a wrong letter on a bend
# detail is worse than no letter. Add a shape here once its drawing matches.
LETTERED_SHAPES: set[str] = {"Str", "U", "T9", "T2"}

# Every shape shape_segments() draws. Drives the geometry payload the app asks
# for; anything not listed still renders (as a straight bar) but is not offered.
_ALL_SHAPES: tuple[str, ...] = (
    "Str", "L", "Hook", "L13", "U", "C", "S", "Hoop", "Rect", "Rng",
    "S6", "T14", "Z", "T2", "T9",
)


# ── Leg paths: the shop-drawing renderer ──────────────────────────────────────
#
# A shape as an ordered walk: each leg says which dimension letter it carries
# and which way it runs, as a unit vector in screen coordinates (y down). Walk
# it with a bar's actual leg values and you get that bar drawn to its own
# proportions, with every value on the correct side. That is the form Dane's
# barlists use — his mk 502 hoop reads 1-5 across the top, 0-6.5 down the left,
# 1-5 along the bottom, 0-5.5 up the right — and it is what a shop drawing
# needs, because a fixed picture cannot carry this bar's numbers.
#
# ``inset`` marks a leg that laps back alongside the bar rather than continuing
# the outline (the tail on a lapped hoop); it is drawn shifted inward so it
# reads as a separate leg instead of covering the one beneath it.
#
# Deliberately only the shapes whose leg order has been checked against a real
# barlist. A shape absent here falls back to the static drawing: a shop drawing
# that confidently puts a value on the wrong leg is worse than no drawing.
BEND_PATHS: dict[str, list[dict]] = {
    # Straight bar: one run, labelled with the bar's overall length.
    "Str":  [{"letter": "A", "dx": 1, "dy": 0, "use_length": True}],

    # Staple / U-bar. Body across the top, a leg dropping at each end. Dane's
    # "Horz mk 601" prints 4-2 across the top with 1-0 down each end.
    "U":    [{"letter": "A", "dx": 0, "dy": -1},
             {"letter": "B", "dx": 1, "dy": 0},
             {"letter": "G", "dx": 0, "dy": 1}],

    # Keyed by BEND TYPE rather than shape, for shapes that mean different
    # geometry under different types. Shape "C" is a hooked straight bar under
    # type 1 but a hairpin under type 11, so the type has to decide. Looked up
    # only when the shape itself has no path.
    "1":    [{"letter": "A", "dx": 0, "dy": -1},
             {"letter": "B", "dx": 1, "dy": 0},
             {"letter": "G", "dx": 0, "dy": 1}],

    # Square U, bend type 17 (Dane 10-23): B up the left, C across, D down
    # the right, the same staple orientation as "U" above. A right-angle bar
    # is a type 17 with D blank, so the same walk draws it as B then C.
    # Keyed by type and listed in TYPE_FIRST_PATHS: the U and L shapes keep
    # their own A/B/G walks for the bars that are still type 2.
    "17":   [{"letter": "B", "dx": 0, "dy": -1},
             {"letter": "C", "dx": 1, "dy": 0},
             {"letter": "D", "dx": 0, "dy": 1}],

    # Bar with a hook at one or both ends (bend types 1 and 8). A leg with no
    # value is skipped, so the same path draws a plain L and a both-ends hook.
    "L":    [{"letter": "A", "dx": 0, "dy": -1},
             {"letter": "B", "dx": 1, "dy": 0},
             {"letter": "G", "dx": 0, "dy": 1}],
    "Hook": [{"letter": "A", "dx": 0, "dy": -1},
             {"letter": "B", "dx": 1, "dy": 0},
             {"letter": "G", "dx": 0, "dy": 1}],

    # S-bar standee. Keyed by bend type, not by shape: shape "S" is also used
    # for the bend 14 trapezoidal curb dowel, which is a different bar.
    #
    # Walked B, C, D, E, F. Both feet slope the same way, not mirrored: the
    # left one turns IN under the bar while the right one runs out, which is
    # how our own standee drawing has always shown it (web/shapes.py's "S"
    # segments put both diagonals to the right). Symmetric in length, so E
    # matches C and F matches B, but not in direction.
    #
    # The diagonals are unit vectors (0.6² + 0.8² = 1) so a foot's drawn length
    # still tracks its real one.
    "27":   [{"letter": "B", "dx": -0.6, "dy": -0.8},
             {"letter": "C", "dx": 0, "dy": -1},
             {"letter": "D", "dx": 1, "dy": 0},
             {"letter": "E", "dx": 0, "dy": 1},
             {"letter": "F", "dx": 0.6, "dy": 0.8}],

    # Circular ring. Not a walk of straight legs: O is the diameter across the
    # middle and K the lap alongside. Typed bend 10 in the engine, but the
    # type 10 figure is a D-shape half-circle hoop, which is the wrong picture
    # for a ring, so this path deliberately wins over that figure.
    "Rng":  [{"letter": "O", "dx": 0, "dy": 0, "kind": "diameter"},
             {"letter": "K", "dx": 0, "dy": 0, "kind": "side"}],

    # Closed rectangular tie: B top, E right, D bottom, C left.
    "Rect": [{"letter": "B", "dx": 1, "dy": 0},
             {"letter": "E", "dx": 0, "dy": 1},
             {"letter": "D", "dx": -1, "dy": 0},
             {"letter": "C", "dx": 0, "dy": -1}],
}


# Shapes whose own drawing must be used even though a figure exists for their
# bend type, because that figure is the wrong picture. Ring bars are typed bend
# 10, but the type 10 figure is a D-shape half-circle hoop.
PATH_FIRST_SHAPES: tuple[str, ...] = ("Rng",)

# Bend types whose own path beats the shape's. A type 17 bar keeps shape "U" or
# "L", but its letters are B/C/D, so the shape's A/B/G walk would draw it with
# the legs in the wrong slots.
TYPE_FIRST_PATHS: tuple[str, ...] = ("17",)


def bend_path(shape: str) -> list[dict] | None:
    """The leg walk for *shape*, or None if it has no checked leg order."""
    return BEND_PATHS.get(shape)


def shape_segments(shape: str) -> list[dict]:
    """Geometry for *shape* on the 92x54 canvas, with dimension letters."""
    W, H, m = _W, _H, _M
    segs: list[dict] = []

    if shape == "Str":
        y = H * 0.44
        segs.append(_ln(m, y, W - m, y))

    elif shape in ("L", "Hook"):
        yt = H * 0.35
        segs.append(_ln(m, yt, W - m, yt))
        segs.append(_ln(m, yt, m, H - m))

    elif shape == "L13":
        # Type 13 — battered stem/dowel bar with a RADIUSED 90deg hook (R=9"),
        # per the B3-1 / D84 wingwall detail. A long leaning leg, a filleted
        # corner, and a perpendicular foot — NOT the sharp straight "L".
        xt, yt = 34, m             # top of the long leg (leans right = battered)
        xk, yk = 23, 37            # leg meets the fillet
        xf     = 29                # fillet meets the foot
        yb     = H - m             # foot runs along the bottom
        xe     = W - m             # foot extends to the right
        segs.append(_ln(xt, yt, xk, yk))          # battered long leg
        segs.append(_quad(xk, yk, 20, yb, xf, yb))  # radiused corner
        segs.append(_ln(xf, yb, xe, yb))          # horizontal foot

    elif shape == "U":
        # Bend type 2 (chart): A = left end leg, B = the long body, G = right
        # end leg. Matches the engine's use — JA1/JA2 set leg_a = leg_g (the
        # two legs) and leg_b (the body).
        xl, xr = m + 6, W - m - 6
        yt, yb = m + 4, H - m
        segs.append(_ln(xl, yt, xr, yt, "B"))
        segs.append(_ln(xl, yt, xl, yb, "A"))
        segs.append(_ln(xr, yt, xr, yb, "G"))

    elif shape == "C":
        R  = 16.0
        xl = m + 3;  xr = W - m - 4
        yt = m + 2;  yb = H - m - 3
        segs.append(_ln(xl, yt, xr - R, yt))
        segs.append(_arc(xr - R, yt + R, R, 270, 360))
        segs.append(_ln(xr, yt + R, xr, yb))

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
        segs.append(_circ(cx, cy, r))

    elif shape == "S6":
        # Rectangular hoop with a lap leg on the right (G2 inlet HP1).
        xl, xr = m + 2, W - m - 2
        yt, yb = m + 3, H - m - 3
        segs.append(_ln(xl, yt, xr, yt))
        segs.append(_ln(xr, yt, xr, yb))
        segs.append(_ln(xr, yb, xl, yb))
        segs.append(_ln(xl, yb, xl, yt))
        lap_x = xr - 9
        segs.append(_ln(lap_x, yt + 4, lap_x, yb + 6))

    elif shape == "T14":
        # Notched (stepped) rectangular hoop (G2 expanded inlet HP2).
        segs.append(_ln(44, 10, 83, 10))   # top of upper box
        segs.append(_ln(83, 10, 83, 44))   # right edge
        segs.append(_ln(83, 44,  9, 44))   # bottom edge
        segs.append(_ln( 9, 44,  9, 23))   # left edge
        segs.append(_ln( 9, 23, 55, 23))   # top of lower box
        segs.append(_ln(55, 23, 55, 29))   # notch tongue, right side
        segs.append(_ln(55, 29, 44, 29))   # notch tongue, bottom
        segs.append(_ln(44, 29, 44, 10))   # step riser

    elif shape == "Z":
        # Z-bar, as the bar-bend chart draws type 16 without its hook foot:
        # a top leg, an inclined leg down to the right, a bottom leg running
        # on. The same outline serves the cage Z rack brace (type 30: two
        # flats and a diagonal). Unlettered (Z is not in LETTERED_SHAPES).
        xl, xr = m + 2, W - m - 2
        yt, yb = m + 4, H - m - 4
        xd0, xd1 = xl + 32, xr - 18           # inclined leg, top-left to bottom-right
        segs.append(_ln(xl, yt, xd0, yt))      # top leg
        segs.append(_ln(xd0, yt, xd1, yb))     # inclined leg
        segs.append(_ln(xd1, yb, xr, yb))      # bottom leg

    elif shape == "T2":
        # Closed rectangular hoop with a short hook tab inside the top-right
        # corner (wingwall Type D parapet hoop). B=top, C=left, D=bottom,
        # E=right, G=inner top return, A=hook tail.
        xl, xr = m + 8, W - m - 8
        yt, yb = m + 5, H - m - 5
        segs.append(_ln(xl, yt, xr, yt, "B"))   # B — top
        segs.append(_ln(xl, yt, xl, yb, "C"))   # C — left
        segs.append(_ln(xl, yb, xr, yb, "D"))   # D — bottom
        segs.append(_ln(xr, yb, xr, yt, "E"))   # E — right
        tab_x = xr - 12
        segs.append(_ln(xr, yt + 5, tab_x, yt + 5, "G"))       # G — inner return
        segs.append(_ln(tab_x, yt + 5, tab_x, yt + 13, "A"))   # A — hook tail

    elif shape == "T9":
        # Angled leg A (45deg, folded inward) + horizontal B + down leg G.
        segs.append(_ln(40, 36, 22, 18, "A"))   # A — 45deg leg tucked in under B
        segs.append(_ln(22, 18, 74, 18, "B"))   # B — horizontal top
        segs.append(_ln(74, 18, 74, 44, "G"))   # G — down leg at right

    else:
        # Unknown — render as straight bar
        y = H * 0.44
        segs.append(_ln(m, y, W - m, y))

    return segs


def seg_polyline(seg: dict, steps: int = 24) -> tuple[list[float], list[float]]:
    """Flatten one segment to (xs, ys). Circles come back closed."""
    kind, p = seg["kind"], seg["pts"]
    if kind == "line":
        return [p[0], p[2]], [p[1], p[3]]
    if kind == "quad":
        x0, y0, cx, cy, x1, y1 = p
        ts = [i / steps for i in range(steps + 1)]
        return ([(1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1 for t in ts],
                [(1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1 for t in ts])
    if kind == "arc":
        cx, cy, r, a0, a1 = p
        ts = [a0 + (a1 - a0) * i / steps for i in range(steps + 1)]
        return ([cx + r * math.cos(math.radians(a)) for a in ts],
                [cy + r * math.sin(math.radians(a)) for a in ts])
    if kind == "circle":
        cx, cy, r = p
        ts = [360 * i / (steps * 2) for i in range(steps * 2 + 1)]
        return ([cx + r * math.cos(math.radians(a)) for a in ts],
                [cy + r * math.sin(math.radians(a)) for a in ts])
    return [], []


def _svg_fallback(shape: str) -> str:
    """Render *shape* as a small unlabelled thumbnail PNG data URI."""
    W, H, lw = _W, _H, _LW
    segs = shape_segments(shape)

    fig, ax = plt.subplots(figsize=(W / 72, H / 72), dpi=144)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0, W); ax.set_ylim(H, 0)
    ax.set_aspect("equal"); ax.axis("off")

    for seg in segs:
        xs, ys = seg_polyline(seg)
        if xs:
            ax.plot(xs, ys, color="#1a1d23", lw=lw * 0.8,
                    solid_capstyle="round", solid_joinstyle="round")

    buf = io.BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight", pad_inches=0,
                facecolor="white", dpi=144)
    plt.close(fig)
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode()
    return f"data:image/png;base64,{b64}"


# ── Public API ────────────────────────────────────────────────────────────────

# ── Ready-made bend-type figures ──────────────────────────────────────────────
# static/shapes/Type<N>.png are the bar-bend chart figures, one per bend type,
# already drawn with their dimension letters in the right places. Where one
# exists it beats anything we draw from shape_segments(): the letters come from
# the chart itself rather than from our reading of it, so it is right for every
# bend type we have a file for, with no per-shape reconciliation needed.
#
# Keyed by BEND TYPE (the number in the Bend # column), not by shape name.
_FIGURE_RE = re.compile(r"^Type(\d+)\.(?:png|svg)$")

# Figures for shapes that have no numeric bend type, so no Type<N>.png. Keyed by
# shape name; the value is a filename in static/shapes. An explicit dict rather
# than a naming convention, so the key can never be caller-supplied text.
SHAPE_FIGURE_FILES: dict[str, str] = {
    "S6":  "s6barlistclickable.png",
    "T14": "t14clickable.png",
    # A numeric key overrides the Type<N>.png that would be found automatically,
    # for when a hand-drawn figure reads better than the chart crop.
    "14":  "type14littleclickable.png",
    # Type 0 — custom detail, no Caltrans chart figure. The G-inlet curb splice
    # dowel: shape "S" maps to bend type 14 for the standee, which put the
    # trapezoid figure on a bar that is not a trapezoid (Waldo, 2026-09-05).
    #
    # Same bar, two curb faces, so the figure follows the inlet: detail A is
    # the stepped/square curb face, detail B the curved one. The rule picks
    # the type, so the Bend # column carries which detail was drawn.
    "0":   "detailAginlet.png",
    "0B":  "detailBginlet.png",
}

# Figures whose artwork already has the dimension letters drawn into it. For
# anything else the app draws the letter alongside the value, since the picture
# is bare line art.
# Figures that beat the drawn vector. Normally the vector wins, because it
# draws THIS bar to its own proportions while a figure is one fixed picture of
# the whole type. A custom detail is the exception: it was drawn for this exact
# bar, and there is no chart entry the vector could be reconstructing.
FIGURE_WINS_OVER_VECTOR: tuple[str, ...] = ("0", "0B")


FIGURE_LETTERS_DRAWN: tuple[str, ...] = (
    "1", "2", "8", "10", "11", "13", "16", "17", "S6", "T14",
)


# Where each dimension letter sits on its figure, as a fraction of the image
# (0,0 top-left). The letters are already drawn into the artwork, so the app
# only has to put THIS bar's value beside the matching letter. Read off each
# PNG by eye; correct a number here if a value lands in the wrong place, which
# is a one-line change and needs no redraw.
#
# Only the types whose figure has actually been looked at. A type absent here
# still shows its figure, just without values printed on it.
BEND_FIGURE_ANCHORS: dict[str, dict[str, tuple[float, float]]] = {
    # Straight bar with a hook each end.
    "1":  {"A": (0.085, 0.20), "J": (0.29, 0.46), "B": (0.50, 0.79), "G": (0.90, 0.22)},
    # Staple / U-bar.
    "2":  {"A": (0.16, 0.36), "B": (0.50, 0.77), "G": (0.82, 0.36)},
    # Z-bar (Type16.svg), drawn as the chart draws type 16 without its hook
    # foot: C top leg, D inclined, E bottom leg, H the vertical rise, K the
    # horizontal run. Letter centres read off the SVG's own coordinates
    # (340 x 195), so they are exact rather than read by eye.
    "16": {"C": (0.294, 0.113), "D": (0.741, 0.410), "E": (0.912, 0.810),
           "H": (0.868, 0.487), "K": (0.647, 0.846)},
    # Square U (B, C, D), drawn open at the top with the letters inside.
    "17": {"B": (0.335, 0.37), "C": (0.50, 0.82), "D": (0.665, 0.37)},
    # Straight bar with an angled hook at each end (box culvert A/E bars).
    "8":  {"A": (0.125, 0.37), "B": (0.53, 0.32), "G": (0.865, 0.65)},
    # Trapezoidal bar. This artwork is bare line art with no letters drawn in,
    # so the app prints "A 2'-6"" rather than the value alone. A and E sit
    # outside the end legs; B, C and D read inside the trapezoid, and O spans
    # the top — the same placement as the chart.
    "14": {"A": (0.135, 0.40), "B": (0.30, 0.53), "C": (0.507, 0.585),
           "D": (0.715, 0.53), "E": (0.865, 0.40), "O": (0.507, 0.30)},
    # D-shape half-circle hoop.
    "10": {"B": (0.48, 0.12), "R": (0.62, 0.55), "A": (0.07, 0.71),
           "C": (0.92, 0.70), "O": (0.50, 0.87)},
    # Hook bar: long bottom run D, vertical B, small hook A/J at the top.
    "11": {"O": (0.56, 0.15), "A": (0.31, 0.30), "J": (0.21, 0.39), "B": (0.12, 0.45),
           "R": (0.25, 0.61), "C": (0.17, 0.78), "D": (0.63, 0.84)},
    # Type 0 — G-inlet curb splice dowel (offset/crank). The 2" cover, 2"
    # offset and 6" diagonal are DRAWN INTO the artwork because they are fixed
    # on the standard, not minimums, so only the vertical leg A is live.
    "0":  {"A": (0.355, 0.62)},
    "0B": {"A": (0.395, 0.60)},
    # Battered stem bar with a hook foot (wingwall c-bar).
    "13": {"K": (0.28, 0.13), "B": (0.22, 0.39), "R": (0.28, 0.58), "C": (0.17, 0.73),
           "J": (0.73, 0.65), "G": (0.90, 0.64), "D": (0.59, 0.76), "O": (0.55, 0.88)},

    # Lapped rectangular hoop, keyed by shape (S6 has no numeric bend type).
    # B top, C left short leg, D bottom, A right short leg, G the lap.
    "S6": {"B": (0.44, 0.09), "C": (0.11, 0.50), "D": (0.45, 0.91),
           "A": (0.89, 0.50), "G": (0.61, 0.50)},

    # Notched (stepped) hoop, G2 expanded inlet. C tops the upper box, B is the
    # step, G tops the lower box, F the left edge, E the bottom, D the right.
    # No A on the artwork, so an A value simply is not placed.
    "T14": {"C": (0.63, 0.04), "B": (0.55, 0.24), "G": (0.32, 0.28),
            "D": (0.88, 0.45), "F": (0.086, 0.55), "E": (0.49, 0.87)},
}


def bend_figure_types() -> list[str]:
    """Bend-type numbers that have a ready-made figure, low to high."""
    nums = []
    for p in _SHAPES_DIR.glob("Type*.*"):
        m = _FIGURE_RE.match(p.name)
        if m and m.group(1) not in nums:      # a .svg and a .png: one figure
            nums.append(m.group(1))
    keys = sorted(nums, key=int)
    # Shape-keyed figures ride the same list and the same endpoint. A key can
    # already be here when an explicit file overrides its Type<N>.png, so skip
    # the ones we have — a duplicate would serve the same figure twice.
    keys += [s for s, f in SHAPE_FIGURE_FILES.items()
             if s not in keys and (_SHAPES_DIR / f).is_file()]
    return keys


def bend_figure_versions() -> dict[str, str]:
    """Short content hash per figure, for cache busting.

    A redrawn figure keeps its filename, so without this a browser holding the
    old bytes under a long max-age would show stale artwork for a day. The hash
    rides in the URL, so redrawing changes the URL and the new image is fetched
    at once while unchanged ones stay cached indefinitely.
    """
    out: dict[str, str] = {}
    for key in bend_figure_types():
        png = bend_figure_bytes(key)
        if png:
            out[key] = hashlib.sha256(png).hexdigest()[:10]
    return out


def figure_media_type(data: bytes) -> str:
    """image/svg+xml for an SVG figure, else image/png."""
    head = data[:256].lstrip()
    return "image/svg+xml" if head.startswith((b"<svg", b"<?xml")) else "image/png"


def bend_figure_bytes(bend_type: str) -> bytes | None:
    """PNG bytes for a bend type's figure, or None if there is no file.

    ``bend_type`` reaches this from a URL path, so it is checked against a
    digits-only pattern before touching the filesystem: anything else (a
    traversal attempt, a letter type like "T14") returns None rather than
    building a path out of caller-supplied text.
    """
    if bend_type in SHAPE_FIGURE_FILES:
        # A shape-keyed figure. The filename comes from the dict above, never
        # from the caller, so the key being arbitrary text is harmless.
        name = SHAPE_FIGURE_FILES[bend_type]
    elif bend_type.isdigit():
        # A drawn SVG beats the PNG of the same type: it is vector line art
        # that stays sharp at any size (Type16.svg, the Section B-B Z-bar).
        svg = f"Type{bend_type}.svg"
        name = svg if (_SHAPES_DIR / svg).is_file() else f"Type{bend_type}.png"
    else:
        return None
    path = _SHAPES_DIR / name
    try:
        # resolve() then verify containment, so a symlink inside the shapes
        # directory cannot point the read somewhere else.
        resolved = path.resolve()
        if resolved.parent != _SHAPES_DIR.resolve() or not resolved.is_file():
            return None
        return resolved.read_bytes()
    except OSError:
        return None


def bend_shape_geometry() -> dict:
    """Every shape's leg geometry + dimension letters, for the app's expanded
    bend detail.

    Served once per session and drawn client-side, so opening a barlist row
    costs no round trip. Always uses the drawn geometry even for shapes whose
    Type-column thumbnail comes from a static PNG — a scan carries no legs to
    label. ``lettered`` says whether this shape's letters have been checked
    against the bar-bend chart; when false the client draws it unlabelled.

    ``figures`` lists the bend types with a ready-made chart figure. The client
    prefers those over the drawn geometry, so it is part of this payload (and
    so of its ETag) rather than something the client has to probe for.
    """
    return {
        "canvas": {"w": _W, "h": _H},
        "figures": bend_figure_types(),
        "anchors": BEND_FIGURE_ANCHORS,
        "figure_letters_drawn": list(FIGURE_LETTERS_DRAWN),
        "figure_wins": list(FIGURE_WINS_OVER_VECTOR),
        "figure_versions": bend_figure_versions(),
        "paths": BEND_PATHS,
        "path_first": list(PATH_FIRST_SHAPES),
        "type_first": list(TYPE_FIRST_PATHS),
        "shapes": {
            name: {
                "lettered": name in LETTERED_SHAPES,
                "segments": shape_segments(name),
            }
            for name in sorted(_ALL_SHAPES)
        },
    }


def bar_shape_uri(shape: str) -> str:
    """Return a data URI (PNG or SVG) for the given rebar shape name.

    Tries static/shapes/<name>.png first; falls back to inline SVG.
    This is the single entry point for Type-column thumbnails.
    """
    shape = (shape or "Str").strip()
    png = _load_png_uri(shape)
    if png:
        return png
    return _svg_fallback(shape)
