"""
diagram_gen.py -- Engineering schematic diagrams for each template.
Returns PNG bytes for display via st.image().

Every diagram includes:
  - Proportional concrete geometry with rebar hints
  - Standard engineering dimension lines with extension lines
  - X / Y coordinate axes (bottom-left compass)
  - Template-specific callouts
"""

from __future__ import annotations

import io
import math

import numpy as np
from functools import lru_cache as _lru_cache

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch

from vistadetail.engine.schema import fmt_inches
from vistadetail.engine.rules import ol_gol_inlet_rules as _ol_rules

# -- Style constants -----------------------------------------------------------
_CONCRETE  = "#d4d4d4"   # light gray
_FOOTING   = "#b8b8b8"   # medium gray for footings
_REBAR     = "#333333"   # dark gray bars/dots
_OUTLINE   = "#1a1a1a"   # near black
_DIM       = "#333333"   # dark gray dims
_LABEL     = "#1a1a1a"   # near black labels
_BG        = "white"
_HATCH     = "////"
_SOIL      = "#aaaaaa"   # gray earth hatching
_AXIS_CLR  = "#777777"
_TITLE_CLR = "#111111"


# -- Live annotation context ---------------------------------------------------
# Set by get_diagram_live() before calling a diagram function.
# Maps dimension label string → formatted value string.
_DIM_VALUES: dict[str, str] = {}

# Raw param values from the current live call (field_name → raw float).
# Used by diagram functions that need to compute derived quantities (e.g. H1).
_LIVE_PARAMS: dict = {}


# Standard G-type inlet box width, 2'-11 3/4" (D72D) — see
# g_type_inlet_rules._STD_WIDTH_IN, which drives the bar lengths.
_STD_G_WIDTH_IN: float = 35.75


def _aug_label(label: str) -> str:
    """Return label augmented with its current value if one is set."""
    val = _DIM_VALUES.get(label)
    return f"{label}\n{val}" if val else label


def _ftin(val_ft: float) -> str:
    """Feet value -> feet-inch string to nearest inch, e.g. 5.25 -> 5'-3\"."""
    total = round(val_ft * 12)
    ft, inch = divmod(total, 12)
    return f"{ft}'-{inch}\"" if ft else f"{inch}\""


def _fmt_dim_value(field_name: str, value: float) -> str:
    """Format a parameter value for display on the diagram."""
    if field_name.endswith("_ft"):
        total_in = round(value * 96) / 8  # nearest 1/8"
        ft = int(total_in // 12)
        rem = total_in % 12
        whole = int(rem)
        eighths = round((rem - whole) * 8)
        if eighths >= 8:
            whole += 1
            eighths = 0
        if whole >= 12:
            ft += 1
            whole = 0
        # No quote marks here — every return branch below appends the closing "
        fmap = {0: "", 1: " 1/8", 2: " 1/4", 3: " 3/8",
                4: " 1/2", 5: " 5/8", 6: " 3/4", 7: " 7/8"}
        fs = fmap.get(eighths, "")
        if ft == 0:
            return f"{whole}{fs}\""
        elif whole == 0 and not fs:
            return f"{ft}'-0\""
        elif whole == 0:
            return f"{ft}'-0{fs}\""
        else:
            return f"{ft}'-{whole}{fs}\""
    elif field_name.endswith("_in"):
        v = round(value * 8) / 8
        whole = int(v)
        eighths = round((v - whole) * 8)
        if eighths >= 8:
            whole += 1
            eighths = 0
        fmap = {0: "", 1: " 1/8", 2: " 1/4", 3: " 3/8",
                4: " 1/2", 5: " 5/8", 6: " 3/4", 7: " 7/8"}
        return f"{whole}{fmap.get(eighths, '')}\""
    else:
        return f"{int(value)}" if value == int(value) else f"{value:g}"


# -- Drawing helpers -----------------------------------------------------------

def _fig(w=6.0, h=5.0):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_aspect("equal")
    ax.axis("off")
    fig.patch.set_facecolor(_BG)
    ax.set_facecolor(_BG)
    return fig, ax


def _spot_inches(spot: dict, text: str = ""):
    """Inches a clickable label stands for: its prefilled value (feet-inch on
    *_ft fields, inches on *_in), else the value written on the label's last
    line. None for anything that is not a length (a schedule zone, VARIES)."""
    if not spot or spot.get("mode") == "zone":
        return None
    v = str(spot.get("value") or "").strip()
    if v:
        try:
            if spot.get("field", "").endswith("_in") and "'" not in v:
                f = float(v.rstrip('"'))
                return f if f > 0 else None
        except ValueError:
            pass
        got = _dim_text_inches(None, v)
        if got is not None:
            return got
    return _dim_text_inches(None, str(text).splitlines()[-1]) if text else None


def _drag_on(art, p0, p1, spot: dict, text: str = "", axis: str = "x") -> None:
    """Make a clickable dimension label draggable along the line it labels
    (p0 -> p1, data coordinates of its own axes). Same spec the sheet-page
    dimensions carry (_pl_dim_h / _pl_dim_v); the app turns a pointer drag
    along the line into inches at the line's own scale. A label whose value
    is not a length stays click-only."""
    if art is None:
        return
    inches = _spot_inches(spot, text)
    if inches is not None and (p0 != p1):
        art._cn_dimline = (p0, p1, inches, axis)


def _rect(ax, x, y, w, h, fc=_CONCRETE, ec=_OUTLINE, lw=1.5, zorder=2, hatch=None):
    kw = dict(linewidth=lw, edgecolor=ec, facecolor=fc, zorder=zorder)
    if hatch:
        kw["hatch"] = hatch
    ax.add_patch(mpatches.Rectangle((x, y), w, h, **kw))


def _dim_h(ax, x1, x2, y, label, gap=0.22, fontsize=9, ext_len=0.12, below=False,
           spot=None):
    """Horizontal dimension with extension lines and double-headed arrow.
    below=True places the label below the arrow line instead of above.
    ``spot`` (from _hs) makes the label clickable in the app."""
    label = _aug_label(label)
    # Extension lines
    ax.plot([x1, x1], [y - ext_len, y + ext_len], color=_DIM, lw=0.5, zorder=6)
    ax.plot([x2, x2], [y - ext_len, y + ext_len], color=_DIM, lw=0.5, zorder=6)
    # Arrow
    ax.annotate("", xy=(x2, y), xytext=(x1, y),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0))
    mid = (x1 + x2) / 2
    _draw = _hot if spot else (lambda a, *r, **k: a.text(*r, **k))
    _ty, _va = ((y - gap, "top") if below else (y + gap, "bottom"))
    _args = (ax, mid, _ty, label) + ((spot,) if spot else ())
    art = _draw(*_args, ha="center", va=_va, fontsize=fontsize,
                color=_LABEL, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.92))
    if spot:
        _drag_on(art, (x1, y), (x2, y), spot, label, "x")


def _dim_v(ax, y1, y2, x, label, gap=0.22, fontsize=9, ext_len=0.12, spot=None):
    """Vertical dimension with extension lines and double-headed arrow.
    ``spot`` (from _hs) makes the label clickable in the app."""
    label = _aug_label(label)
    ax.plot([x - ext_len, x + ext_len], [y1, y1], color=_DIM, lw=0.5, zorder=6)
    ax.plot([x - ext_len, x + ext_len], [y2, y2], color=_DIM, lw=0.5, zorder=6)
    ax.annotate("", xy=(x, y2), xytext=(x, y1),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0))
    mid = (y1 + y2) / 2
    _draw = _hot if spot else (lambda a, *r, **k: a.text(*r, **k))
    _args = (ax, x + gap, mid, label) + ((spot,) if spot else ())
    art = _draw(*_args, ha="left", va="center", fontsize=fontsize,
                color=_LABEL, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.92))
    if spot:
        _drag_on(art, (x, y1), (x, y2), spot, label, "y")


def _ext_dim_h(ax, x1, x2, obj_y, dim_y, label, fontsize=9, below=False, spot=None):
    """Horizontal dimension placed away from the object, with long extension lines."""
    for xp in [x1, x2]:
        ax.plot([xp, xp], [obj_y, dim_y], color=_DIM, lw=0.4, zorder=5)
    _dim_h(ax, x1, x2, dim_y, label, fontsize=fontsize, below=below, spot=spot)


def _ext_dim_v(ax, y1, y2, obj_x, dim_x, label, fontsize=9, spot=None):
    """Vertical dimension placed away from the object, with long extension lines."""
    for yp in [y1, y2]:
        ax.plot([obj_x, dim_x], [yp, yp], color=_DIM, lw=0.4, zorder=5)
    _dim_v(ax, y1, y2, dim_x, label, fontsize=fontsize, spot=spot)


def _callout(ax, x, y, label, text, angle=45, dist=0.55, fontsize=8):
    """Leader line callout for thickness or other annotations."""
    display = _DIM_VALUES.get(label, text)
    dx = dist * math.cos(math.radians(angle))
    dy = dist * math.sin(math.radians(angle))
    ax.annotate(
        f"{label} = {display}",
        xy=(x, y), xytext=(x + dx, y + dy),
        fontsize=fontsize, color=_LABEL, fontweight="bold",
        arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.8),
        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=_DIM, lw=0.6, alpha=0.92),
    )


def _axes_compass(ax, ox, oy, length=0.7):
    """Draw X/Y coordinate axes (compass arrows) at origin (ox, oy)."""
    head_w, head_l = 0.08, 0.12
    ax.annotate("", xy=(ox + length, oy), xytext=(ox, oy),
                arrowprops=dict(arrowstyle="-|>", color=_AXIS_CLR, lw=1.2,
                                mutation_scale=12))
    ax.text(ox + length + 0.08, oy, "X", fontsize=8, color=_AXIS_CLR,
            fontweight="bold", va="center", ha="left")
    ax.annotate("", xy=(ox, oy + length), xytext=(ox, oy),
                arrowprops=dict(arrowstyle="-|>", color=_AXIS_CLR, lw=1.2,
                                mutation_scale=12))
    ax.text(ox, oy + length + 0.08, "Y", fontsize=8, color=_AXIS_CLR,
            fontweight="bold", va="bottom", ha="center")


def _title(ax, text, x=0.5, y=0.97):
    ax.text(x, y, text, transform=ax.transAxes, ha="center", va="top",
            fontsize=10, color=_TITLE_CLR, fontweight="bold")


def _subtitle(ax, text, x=0.5, y=0.92):
    ax.text(x, y, text, transform=ax.transAxes, ha="center", va="top",
            fontsize=7.5, color="#777", style="italic")


def _rebar_grid(ax, x0, y0, w, h, nx=5, ny=4, margin=0.15):
    """Draw a mat rebar grid inside a rectangular area."""
    x1, y1 = x0 + margin, y0 + margin
    x2, y2 = x0 + w - margin, y0 + h - margin
    dx = (x2 - x1) / max(nx - 1, 1) if nx > 1 else 0
    dy = (y2 - y1) / max(ny - 1, 1) if ny > 1 else 0
    for i in range(nx):
        xi = x1 + i * dx
        ax.plot([xi, xi], [y1, y2], color=_REBAR, lw=0.8, zorder=4)
    for j in range(ny):
        yj = y1 + j * dy
        ax.plot([x1, x2], [yj, yj], color=_REBAR, lw=0.8, zorder=4)


# -- Bar-tag zones -------------------------------------------------------------
# A diagram registers named points as it draws (zone(ax, "wall_left", x, y)); the
# app turns each into a leader anchor for whichever bars are assigned that zone
# in web/bar_zones.py. Declaring a NAME here instead of an x/y per bar is what
# keeps this from becoming one hand-placed coordinate per bar per view.
#
# Module-level for the same reason _LIVE_PARAMS is: callers hold _DIAGRAM_LOCK.
_ZONES_PENDING: list[dict] = []   # registered during the current render
_ZONES: dict[str, dict] = {}      # harvested, 0..1 of the saved png


def zone(ax, name: str, x: float, y: float, *, frac: bool = False,
         kind: str | None = None, approach: str | None = None,
         segment: tuple | None = None, label_shift: float | None = None) -> None:
    """Register a named point on the drawing being built.

    ``x, y`` are data coordinates by default. Pass ``frac=True`` for the
    image-base views (plan overlays, sections, D89/B3-1 typical sections), whose
    labels already work in 0..1 axes fractions. That flag is the whole reason one
    mechanism can serve both frame families.

    Re-registering a name overwrites it, so a view may refine a zone after
    drawing more of the geometry.
    """
    # ``kind`` is what the anchor sits on ("dot", "hline", "vline", ...): the
    # tag placer approaches a line target from the side it is not running
    # along, so a leader never lies on top of the bar it names.
    # ``segment`` is the whole drawn bar a family anchor chose ((x0, y0, x1,
    # y1), same frame as x, y): the audit's debug view draws it so a reviewer
    # can see WHICH instance of the course the tip landed on, not just that it
    # landed on ink. It is never used for placement.
    _ZONES_PENDING.append({"name": name, "x": float(x), "y": float(y),
                           "frac": bool(frac), "ax": ax, "kind": kind,
                           "from": approach, "segment": segment,
                           "label": label_shift})


def _collect_zones(fig) -> None:
    """Map registered zone points into 0..1 coords of the SAVED png.

    Same tight-bbox + pad correction as _collect_hotspots: savefig crops then
    pads, so a raw canvas fraction is off by several percent. dpi cancels out of
    the ratio, so the save dpi does not have to match fig.dpi.
    """
    if not _ZONES_PENDING:
        return
    try:
        fig.canvas.draw()
        rend = fig.canvas.get_renderer()
        pad = float(plt.rcParams.get("savefig.pad_inches", 0.1))
        dpi = fig.dpi
        tb = fig.get_tightbbox(rend)
        x0, y0 = (tb.x0 - pad) * dpi, (tb.y0 - pad) * dpi
        W, H = (tb.width + 2 * pad) * dpi, (tb.height + 2 * pad) * dpi
        if W <= 0 or H <= 0:
            return
        for z in _ZONES_PENDING:
            ax = z["ax"]
            if getattr(ax, "figure", None) is not fig:
                continue          # belongs to another figure in a composite
            tr = ax.transAxes if z["frac"] else ax.transData
            px, py = tr.transform((z["x"], z["y"]))
            _ZONES[z["name"]] = {"x": round((px - x0) / W, 5),
                                 "y": round(1 - (py - y0) / H, 5)}
            if z.get("kind"):
                _ZONES[z["name"]]["kind"] = z["kind"]
            if z.get("from"):
                _ZONES[z["name"]]["from"] = z["from"]
            if z.get("label") is not None:
                _ZONES[z["name"]]["label"] = float(z["label"])
            if z.get("segment"):
                sx0, sy0, sx1, sy1 = z["segment"]
                (qx0, qy0), (qx1, qy1) = tr.transform((sx0, sy0)), tr.transform((sx1, sy1))
                _ZONES[z["name"]]["seg"] = [round((qx0 - x0) / W, 5), round(1 - (qy0 - y0) / H, 5),
                                            round((qx1 - x0) / W, 5), round(1 - (qy1 - y0) / H, 5)]
    except Exception:
        pass          # a view without usable zones still renders fine
    finally:
        _ZONES_PENDING.clear()


def take_zones() -> dict[str, dict]:
    """Zones recorded by the most recent render. Call immediately after the
    diagram call, while still holding _DIAGRAM_LOCK."""
    return dict(_ZONES)


# Labels a live renderer marked editable via _hot(); drained by _to_png so a
# renderer never has to remember to collect them.
_PENDING_TAGS: list[tuple] = []


def _hot(ax, x, y, text, spot, **kw):
    """ax.text() that is also a clickable hotspot in the app.

    ``spot`` comes from _hs(). The drawn box is measured at save time, so the
    button lands on the label however matplotlib laid it out.
    """
    art = ax.text(x, y, text, **kw)
    _PENDING_TAGS.append((art, spot, text))
    return art


def _to_png(fig, dpi: int = 200) -> bytes:
    """Rasterise a finished diagram.

    200 dpi, matching what the scanned plan overlays already use. At the old 140
    the G2 plan came out 992x944, which is smaller than the expanded view can
    show, so the drawing sat marooned in the middle of a large screen with no
    way to fill it -- CSS will scale a raster down but never up without going
    soft. 200 puts it at 1417x1349 for about 15 KB more, and it is sharper on a
    2x display inline as well.
    """
    _round_drawn_bends(fig)
    _collect_zones(fig)          # every view funnels through here
    if _PENDING_TAGS:
        _collect_hotspots(fig, _PENDING_TAGS)
        _PENDING_TAGS.clear()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor=_BG)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# ==============================================================================
# Individual diagram functions
# ==============================================================================

def _clear_dims(x_ft, y_ft, t_in) -> tuple[float, float]:
    """Live clear interior in INCHES, X then Y -- the same numbers the API
    injects as _inside_x_ft / _inside_y_ft and the engine bars to."""
    ix = max(float(x_ft) * 12.0 - 2 * float(t_in), 0.0)
    # Y is optional on the G2: left blank it takes the D72B fixed 3'-0"
    # interior, which is what the engine uses (_MIN_INTERIOR_Y_IN in
    # inlet_wall_rules). Do NOT fall back to _STD_G_WIDTH_IN here -- that is
    # 2'-11 3/4", the G4 standard box width, and a different number.
    iy = (max(float(y_ft) * 12.0 - 2 * float(t_in), 0.0)
          if y_ft else 36.0)
    return ix, iy


def _interior_notes(x_ft, y_ft, t_in, *, wrap: bool = False) -> tuple[str, str]:
    """The two 'Inside X / Inside Y' notes, with the LIVE clear dimension in
    front of the D72B minimum.

    These were fixed strings reading 3'-0" no matter what was typed, so a box
    whose interior actually worked out to 4'-8" still printed the standard's
    value under its own dimension arrow. The minimum is still worth showing --
    it is what the sheet requires -- so it stays as the parenthetical.
    """
    ix, iy = _clear_dims(x_ft, y_ft, t_in)
    if wrap:                       # narrow margin on the expanded views
        return (f"{_in8(iy)}\n(2'-11 3/8\" min OR\npipe penetration dia\n"
                f"+ 3\" min, 90\" max)",
                f"{_in8(ix)}\n(2'-11 3/8\" min OR\npipe penetration dia\n"
                f"+ 3\" min, 90\" max)")
    return (f"{_in8(iy)}  (2'-11 3/8\" min)",
            f"{_in8(ix)}  (2'-11 3/8\" min)  OR\n"
            f"Pipe penetration dia + 3\" min (90\" max)")


def _interior_label(ax, x, y, text, spot=None, **kw):
    """Emphasize the live value; keep the standard minimum as a smaller note.

    Preserve the existing dimension anchor and attach the edit hotspot to the
    value itself, so clicking it prefills the same number that is drawn.
    """
    value, _, note = text.partition("(")
    size = kw.pop("fontsize", 7)
    kw.pop("linespacing", None)
    kw.pop("color", None)
    if spot is not None:
        art = _hot(ax, x, y, value.strip(), spot, fontsize=10,
                   color=_LABEL, fontweight="bold", **kw)
    else:
        art = ax.text(x, y, value.strip(), fontsize=10,
                      color=_LABEL, fontweight="bold", **kw)
    ax.annotate("(" + note, xy=(x, y), xytext=(0, -15),
                textcoords="offset points", ha=kw.get("ha", "center"),
                va="top", fontsize=size, color=_DIM, linespacing=1.3)
    return art


def _lp_ft(field: str) -> str:
    """A live param formatted for a hotspot prefill, empty when unset."""
    v = _LIVE_PARAMS.get(field)
    try:
        return _fmt_dim_value(field, float(v)) if v is not None else ""
    except (TypeError, ValueError):
        return ""


def _lp_in(field: str) -> str:
    """A live inch param formatted for a hotspot prefill."""
    v = _LIVE_PARAMS.get(field)
    try:
        return f"{float(v):g}" if v is not None else ""
    except (TypeError, ValueError):
        return ""


def _dv_spot(field: str, key: str, label: str, mode: str = "direct") -> dict:
    """Hotspot for a schematic label whose value rides in _DIM_VALUES.

    The expanded/top views draw at fixed proportions and let _aug_label append
    the live value, so the prefill has to come from the same place.
    """
    return _hs(field, mode=mode, label=label,
               value=(_DIM_VALUES.get(key) or "").strip())


def _g2_int_y(y_ext_ft_live: float, y_user, t_in: float) -> str:
    """Interior Y for the hotspot prefill, from whichever Y the view has.

    The derived _y_ext_ft is only set on some paths; a user-entered y_dim_ft
    is always the exterior, so either one gives the interior once 2T is off.
    """
    y_ext_in = (y_ext_ft_live * 12.0 if y_ext_ft_live > 0
                else float(y_user) * 12.0 if y_user is not None else 0.0)
    return _in8(max(0.0, y_ext_in - 2 * t_in)) if y_ext_in > 0 else ""


def _diag_g2_inlet() -> bytes:
    """Plan view of G2 inlet — clean B&W engineering layout."""
    OX, OY = 6.0, 5.0
    T = 0.50
    IX, IY = OX - 2 * T, OY - 2 * T

    # Display the same clear Y and exterior used by the engine and form.
    _y_user = _LIVE_PARAMS.get("y_dim_ft")
    _t_in_live = float(_LIVE_PARAMS.get("wall_thick_in", T * 12))
    _y_ext_ft_live = (float(_y_user) if _y_user is not None
                      else (36.0 + 2 * _t_in_live) / 12.0)
    _y_val = "\n" + _fmt_dim_value("y_dim_ft", _y_ext_ft_live)

    # Live param: L1
    _x_ft_live  = float(_LIVE_PARAMS.get("x_dim_ft", OX))
    _t_in_live  = float(_LIVE_PARAMS.get("wall_thick_in", T * 12))
    _gt_live    = str(_LIVE_PARAMS.get("grate_type", "Type 24"))
    _grate_ded  = {"Type 24": 24.0, "Type 18": 18.0}.get(_gt_live, 24.0)
    _int_x_live = _x_ft_live * 12.0 - 2 * _t_in_live
    if _int_x_live > 0:
        _l1_in  = max(0.0, _int_x_live - _grate_ded)
        _l1_w   = (_l1_in / _int_x_live) * IX
        _l1_str = _in8(_l1_in)
        _l1_label = f"L1\n{_l1_str}"
    else:
        _l1_w     = IX * 0.45
        _l1_label = "L1"
    grate_w = IX - _l1_w

    fig, ax = _fig(9.5, 8.5)
    ax.set_xlim(-2.2, OX + 3.8)
    ax.set_ylim(-3.8, OY + 2.6)

    # Outer concrete walls (thick outline)
    _rect(ax, 0, 0, OX, OY, fc=_CONCRETE, ec=_OUTLINE, lw=2.5)
    # Interior void
    _rect(ax, T, T, IX, IY, fc="white", ec=_OUTLINE, lw=2.0)

    # Grate area — vertical stripes, right portion of interior
    gx = T + _l1_w
    _rect(ax, gx, T, grate_w, IY, fc="white", ec=_OUTLINE, lw=2.0)
    n_grate = 11
    for i in range(n_grate):
        bx = gx + grate_w * (i + 1) / (n_grate + 1)
        ax.plot([bx, bx], [T + 0.07, T + IY - 0.07],
                color=_OUTLINE, lw=0.9, zorder=3)

    # ── Bar-tag zones ────────────────────────────────────────────────────
    # Named points the app hangs bar leaders off (web/bar_zones.py says which
    # bars belong to which name). Proportional to the live geometry, so they
    # track T and L1 instead of drifting when the inputs change.
    zone(ax, "wall_left",       T * 0.5,             T + IY * 0.50)
    zone(ax, "wall_top",        T + IX * 0.75,       OY - T * 0.5)
    zone(ax, "wall_bottom",     T + IX * 0.30,       T * 0.5)
    zone(ax, "wall_grate_side", OX - T * 0.5,        T + IY * 0.50)
    zone(ax, "corner_outside",  OX - T * 0.5,        T * 0.5)
    zone(ax, "grate_level",     T + _l1_w * 0.50,    T + IY * 0.85)
    zone(ax, "gutter",          T + _l1_w * 0.45,    T + IY * 0.55)
    zone(ax, "deck",            T + _l1_w * 0.65,    T + IY * 0.70)
    zone(ax, "floor",           T + _l1_w * 0.35,    T + IY * 0.18)

    # L1 dimension inside open area
    _dim_h(ax, T, T + _l1_w, T + IY * 0.5, _l1_label, gap=0.16, fontsize=9)

    # ── X dimension — arrow line at top, "X" label centered above ─────────
    arr_y = OY + 0.65
    ax.annotate("", xy=(OX, arr_y), xytext=(0, arr_y),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0))
    ax.plot([0,  0],  [OY, arr_y], color=_DIM, lw=0.5)
    ax.plot([OX, OX], [OY, arr_y], color=_DIM, lw=0.5)
    _sx = _hs("x_dim_ft", label="X exterior", value=_fmt_dim_value("x_dim_ft", _x_ft_live))
    _art = _hot(ax, OX / 2, arr_y + 0.28,
                f"X{_DIM_VALUES.get('X', '') and chr(10) + _DIM_VALUES['X']}", _sx,
                ha="center", va="bottom", fontsize=12,
                color=_LABEL, fontweight="bold")
    _drag_on(_art, (0, arr_y), (OX, arr_y), _sx, axis="x")

    # ── Y dimension — arrow line on left, "Y" label to the left ───────────
    arr_x = -0.75
    ax.annotate("", xy=(arr_x, OY), xytext=(arr_x, 0),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0))
    ax.plot([arr_x, 0],  [0,  0],  color=_DIM, lw=0.5)
    ax.plot([arr_x, 0],  [OY, OY], color=_DIM, lw=0.5)
    _sy = _hs("y_dim_ft", label="Y exterior",
              value=(_fmt_dim_value("y_dim_ft", float(_y_user))
                     if _y_user is not None else _y_val.strip()))
    _art = _hot(ax, arr_x - 0.30, OY / 2, f"Y{_y_val}", _sy,
                ha="right", va="center", fontsize=12,
                color=_LABEL, fontweight="bold")
    _drag_on(_art, (arr_x, 0), (arr_x, OY), _sy, axis="y")

    # ── Inside Y Dimension (right) ────────────────────────────────────────
    iy_x = OX + 0.55
    ax.annotate("", xy=(iy_x, T + IY), xytext=(iy_x, T),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                mutation_scale=9, shrinkA=0, shrinkB=0))
    ax.plot([OX, iy_x], [T,      T],      color=_DIM, lw=0.4)
    ax.plot([OX, iy_x], [T + IY, T + IY], color=_DIM, lw=0.4)
    ax.text(iy_x + 0.18, T + IY * 0.60, "Inside Y\nDimension",
            ha="left", va="center", fontsize=8.5, color=_LABEL, fontweight="bold")
    _iy_note, _ix_note = _interior_notes(_x_ft_live, _y_user, _t_in_live)
    _siy = _hs("y_dim_ft", mode="interior", label="Y interior",
               value=_g2_int_y(_y_ext_ft_live, _y_user, _t_in_live))
    _art = _interior_label(ax, iy_x + 0.18, T + IY * 0.28, _iy_note, _siy,
                           ha="left", va="center", fontsize=7, color=_DIM)
    _drag_on(_art, (iy_x, T), (iy_x, T + IY), _siy, axis="y")

    # ── Inside X Dimension (bottom) ───────────────────────────────────────
    ix_y = -0.85
    ax.annotate("", xy=(T + IX, ix_y), xytext=(T, ix_y),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                mutation_scale=9, shrinkA=0, shrinkB=0))
    ax.plot([T,      T],      [0, ix_y], color=_DIM, lw=0.4)
    ax.plot([T + IX, T + IX], [0, ix_y], color=_DIM, lw=0.4)
    ax.text(T + IX / 2, ix_y - 0.22, "Inside X Dimension",
            ha="center", va="top", fontsize=8.5, color=_LABEL, fontweight="bold")
    _six = _hs("x_dim_ft", mode="interior", label="X interior",
               value=_in8(_int_x_live) if _int_x_live > 0 else "")
    _art = _interior_label(ax, T + IX / 2, ix_y - 0.58, _ix_note, _six,
                           ha="center", va="top", fontsize=7, color=_DIM)
    _drag_on(_art, (T, ix_y), (T + IX, ix_y), _six, axis="x")

    # ── T labels: right side vertical (top and bottom wall thickness) ─────
    # T repeats on all four walls, so the value rides only the first label and
    # the rest stay bare letters — same convention the standard plan uses.
    _t_lbl = f"T = {_DIM_VALUES['T']}" if _DIM_VALUES.get("T") else "T"
    _t_val = _DIM_VALUES.get("T") or "T"
    tr_x = OX + 0.15
    for i, (y0, y1) in enumerate([(OY - T, OY), (0, T)]):
        ax.annotate("", xy=(tr_x, y1), xytext=(tr_x, y0),
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8,
                                   mutation_scale=7, shrinkA=0, shrinkB=0))
        _st = _hs("wall_thick_in", label="Wall thickness", value=f"{_t_in_live:g}")
        _art = _hot(ax, tr_x + 0.16, (y0 + y1) / 2, _t_lbl if i == 0 else _t_val, _st,
                    ha="left", va="center", fontsize=8.5, color=_LABEL, fontweight="bold")
        _drag_on(_art, (tr_x, y0), (tr_x, y1), _st, axis="y")

    # ── T labels: bottom horizontal (left and right wall thickness) ───────
    bt_y = -0.28
    for x0, x1 in [(0, T), (OX - T, OX)]:
        ax.annotate("", xy=(x1, bt_y), xytext=(x0, bt_y),
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8,
                                   mutation_scale=7, shrinkA=0, shrinkB=0))
        ax.plot([x0, x0], [0, bt_y], color=_DIM, lw=0.4)
        ax.plot([x1, x1], [0, bt_y], color=_DIM, lw=0.4)
        ax.text((x0 + x1) / 2, bt_y - 0.13, _t_val,
                ha="center", va="top", fontsize=8.5, color=_LABEL, fontweight="bold")

    _title(ax, "G2 INLET  —  PLAN VIEW")
    return _to_png(fig)


def _diag_expanded_inlet() -> bytes:
    """Plan view of G2 expanded inlet -- per Caltrans Expanded G2/G4 standard plan.

    Outer concrete box, Grate Type 24 with horizontal stripes, T labels at
    corners, and L1 / L2 dimension callouts.

    Section-cut callouts (F, H, G, C) are intentionally omitted at this stage --
    they will be added later as proper Caltrans-style section markers
    (circle + arrow tag, NOT a bar-mark circle) when shop drawings are added.
    """
    T   = 0.75   # wall thickness (ft) ≈ 9"
    OX  = 7.5    # exterior X width (ft)
    OY  = 6.5    # exterior Y depth (ft)
    IX  = OX - 2 * T
    IY  = OY - 2 * T

    # Grate Type 24 opening (plan dimensions)
    grate_w = 2.5
    grate_h = 3.5

    # Grate flush with left interior wall — no cavity on left
    grate_x = T
    L2      = (IY - grate_h) / 2          # symmetric top/bottom clearance
    grate_y = T + L2
    grate_cx = grate_x + grate_w / 2
    grate_cy = grate_y + grate_h / 2

    # L1 = open space to the RIGHT of the grate (inside, grate right edge → right interior wall)
    L1 = IX - grate_w

    fig, ax = _fig(10.5, 9.5)
    ax.set_xlim(-3.5, OX + 4.0)
    # Headroom above the box so the X dimension and the title clear each other.
    # The title is drawn at 97% of the axes height, so it lands wherever the top
    # edge is; too tight a limit puts it straight on top of the dimension.
    ax.set_ylim(-3.2, OY + 4.4)

    # ── Outer concrete box ────────────────────────────────────────────────
    _rect(ax, 0, 0, OX, OY, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)

    # ── Interior void ─────────────────────────────────────────────────────
    _rect(ax, T, T, IX, IY, fc="white", ec=_OUTLINE, lw=1.5, zorder=3)
    # ---- Bar-tag zones ----
    # The grate sits at the LEFT here (grate_x = T) with the expanded strips
    # above and below it, so "grate side" is the left wall. Y-direction
    # horizontals lie in the left/right walls and X-direction ones in the top/
    # bottom, which is what separates H1 from H2.
    zone(ax, "wall_grate_side", T * 0.5,                        T + IY * 0.50)
    zone(ax, "grate_level",     grate_x + grate_w * 0.5,        grate_y + grate_h * 0.55)
    zone(ax, "expanded_strip",  grate_x + grate_w * 0.5,        T + L2 * 0.45)
    zone(ax, "wall_bottom",     T + IX * 0.30,                  T * 0.5)
    zone(ax, "floor",           T + grate_w + (IX - grate_w) * 0.35, T + IY * 0.22)
    zone(ax, "gutter",          T + grate_w + (IX - grate_w) * 0.45, T + IY * 0.58)
    zone(ax, "deck",            T + grate_w + (IX - grate_w) * 0.62, T + IY * 0.72)
    zone(ax, "wall_top",        T + IX * 0.72,                  OY - T * 0.5)
    zone(ax, "wall_right",      OX - T * 0.5,                   T + IY * 0.50)
    zone(ax, "corner_outside",  OX - T * 0.5,                   T * 0.5)

    # ── Grate opening (Type 24) with horizontal stripes ───────────────────
    ax.add_patch(mpatches.Rectangle(
        (grate_x, grate_y), grate_w, grate_h,
        linewidth=1.4, edgecolor=_OUTLINE, facecolor="#e0e0e0", zorder=5))
    for i in range(1, 11):
        yy = grate_y + i * grate_h / 11
        ax.plot([grate_x, grate_x + grate_w], [yy, yy],
                color="#999", lw=0.55, zorder=6)
    ax.text(grate_cx, grate_cy, "GRATE\nTYPE 24",
            ha="center", va="center", fontsize=7, color="#333", zorder=7,
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.9))

    # ── Section-cut callouts (F, H, G, C) intentionally omitted ──────────
    # Will be added as Caltrans section markers (circle + tag arrow) when
    # shop drawings are added.

    # ── T labels — vertical at right corners ──────────────────────────────
    tr_x = OX + 0.38
    _t_lbl = f"T = {_DIM_VALUES['T']}" if _DIM_VALUES.get("T") else "T"
    _t_val = _DIM_VALUES.get("T") or "T"
    for i, (y0, y1) in enumerate([(OY - T, OY), (0.0, T)]):
        ax.annotate("", xy=(tr_x, y1), xytext=(tr_x, y0),
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8,
                                   mutation_scale=7))
        ax.text(tr_x + 0.14, (y0 + y1) / 2, _t_lbl if i == 0 else _t_val,
                ha="left", va="center", fontsize=8, color=_LABEL, fontweight="bold")
    # T labels — horizontal at bottom corners
    _ext_dim_h(ax, 0, T, 0, -0.55, _t_val, fontsize=8,
               spot=_dv_spot("wall_thick_in", "T", "Wall thickness"))
    _ext_dim_h(ax, OX - T, OX, 0, -0.55, _t_val, fontsize=8)

    # ── L1 — open space RIGHT of grate ───────────────────────────────────
    if L1 > 0.05:
        _dim_h(ax, grate_x + grate_w, OX - T, grate_cy, "L\u2081", gap=0.14, fontsize=8)

    # ── L2 — symmetric top/bottom clearance (right side of grate) ────────
    rl_x = grate_x + grate_w + 0.25
    if L2 > 0.05:
        _dim_v(ax, T, grate_y, rl_x, "L\u2082", gap=0.12, fontsize=7.5)
        _dim_v(ax, grate_y + grate_h, OY - T, rl_x, "L\u2082",
               gap=0.12, fontsize=7.5)


    # ── X exterior dimension (top of box) ─────────────────────────────────
    _ext_dim_h(ax, 0, OX, OY, OY + 1.5, "X", fontsize=9,
               spot=_dv_spot("x_dim_ft", "X", "X exterior"))

    # ── Y exterior dimension (right side of box) ───────────────────────────
    _ext_dim_v(ax, 0, OY, OX, OX + 2.5, "Y", fontsize=9,
               spot=_dv_spot("y_dim_ft", "Y", "Y exterior"))

    # ── Annotation: 2'-11 3/8" left side (vertical) ───────────────────────
    # Right-anchored just clear of the dimension line at x=-2.1, so the note
    # grows leftward into the margin instead of running into the line.
    # Live clear interior, so the note under each dimension line reads the
    # box that was actually typed. It was a fixed string before, and the
    # fraction in it was 1/8 where D72B (and the comment above) say 3/8.
    _exp_iy_note, _exp_ix_note = _interior_notes(
        _LIVE_PARAMS.get("x_dim_ft", 0), _LIVE_PARAMS.get("y_dim_ft"),
        _LIVE_PARAMS.get("wall_thick_in", 9), wrap=True)
    _ext_dim_v(ax, T, OY - T, 0, -2.1, "")
    _interior_label(ax, -2.35, OY / 2,
            _exp_iy_note,
            ha="right", va="center", fontsize=6.5, color=_DIM, linespacing=1.3)

    # ── Annotation: 2'-11 3/8" bottom (horizontal) ────────────────────────
    _ext_dim_h(ax, T, OX - T, 0, -1.85, "")
    _interior_label(ax, OX / 2, -2.7,
            _exp_ix_note,
            ha="center", va="top", fontsize=6.5, color=_DIM)

    _axes_compass(ax, -3.0, -2.9)
    _title(ax, "G2 EXPANDED INLET \u2014 PLAN VIEW")

    return _to_png(fig)


def _diag_inlet_top() -> bytes:
    """Plan view of G2 inlet top slab -- matches G2 Inlet layout with H dimension."""
    OX, OY = 6.0, 5.0
    T = 0.50
    IX, IY = OX - 2 * T, OY - 2 * T
    H      = float(_LIVE_PARAMS.get("wall_height_ft", 5.917))
    Y_dim  = float(_LIVE_PARAMS.get("y_dim_ft", OY))

    # Labels preserve the entered dimension, including fractional inches.
    _y_label = f"Y\n{_fmt_dim_value('y_dim_ft', Y_dim)}"

    # ── Live params: L1 from actual inputs ─────────────────────────────────
    _x_ft_live = float(_LIVE_PARAMS.get("x_dim_ft", OX))
    _t_in_live = float(_LIVE_PARAMS.get("wall_thick_in", T * 12))
    _gt_live   = str(_LIVE_PARAMS.get("grate_type", "Type 24"))
    _grate_ded = {"Type 24": 24.0, "Type 18": 18.0}.get(_gt_live, 24.0)
    _int_x_live = _x_ft_live * 12.0 - 2 * _t_in_live
    if _int_x_live > 0:
        _l1_in    = max(0.0, _int_x_live - _grate_ded)
        _l1_w     = (_l1_in / _int_x_live) * IX
        _l1_str = _in8(_l1_in)
        _l1_label = f"L1\n{_l1_str}"
    else:
        _l1_w     = IX * 0.45
        _l1_label = "L1"
    grate_w = IX - _l1_w

    fig, ax = _fig(10.0, 7.5)
    ax.set_xlim(-2.5, OX + 5.4)
    ax.set_ylim(-3.0, OY + 2.2)

    # Concrete walls
    _rect(ax, 0, 0, OX, OY, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rect(ax, T, T, IX, IY, fc="white", ec=_OUTLINE, lw=1.5)

    # L1 shaded area (left interior)
    _rect(ax, T, T, _l1_w, IY, fc="#c8c8c8", ec=_OUTLINE, lw=0.5)
    for yy in [T, T + IY]:
        ax.plot([T, T + _l1_w], [yy, yy], color=_OUTLINE, lw=0.8, ls="--", zorder=3)

    # Grate area (right interior -- vertical bar hatching)
    gx = T + _l1_w
    _rect(ax, gx, T, grate_w, IY, fc="white", ec=_OUTLINE, lw=1.2)

    # ---- Bar-tag zones ----
    # Same names as the G2 plan so a bar keeps its zone across both views.
    zone(ax, "wall_left",       T * 0.5,           T + IY * 0.50)
    zone(ax, "wall_top",        T + IX * 0.75,     OY - T * 0.5)
    zone(ax, "wall_bottom",     T + IX * 0.30,     T * 0.5)
    zone(ax, "wall_grate_side", OX - T * 0.5,      T + IY * 0.50)
    zone(ax, "corner_outside",  OX - T * 0.5,      T * 0.5)
    zone(ax, "grate_level",     T + _l1_w * 0.50,  T + IY * 0.85)
    zone(ax, "gutter",          T + _l1_w * 0.45,  T + IY * 0.45)
    zone(ax, "deck",            T + _l1_w * 0.65,  T + IY * 0.62)
    n_grate = 12
    for i in range(n_grate):
        bx = gx + grate_w * (i + 1) / (n_grate + 1)
        ax.plot([bx, bx], [T + 0.08, T + IY - 0.08], color=_OUTLINE, lw=0.7, zorder=3)

    # L1 dimension (inside shaded area — label computed from live params)
    _dim_h(ax, T, T + _l1_w, T + IY * 0.5, _l1_label, gap=0.15, fontsize=9)

    # X dimension (outer, top)
    _ext_dim_h(ax, 0, OX, OY, OY + 0.8, "X",
               spot=_dv_spot("x_dim_ft", "X", "X exterior"))

    # Y dimension (outer, left) — label placed OUTSIDE the arrows
    _ext_dim_v(ax, 0, OY, 0, -0.9, "")   # arrows/lines only, no inline label
    ax.text(-0.9 - 0.15, OY / 2, _y_label,
            ha="right", va="center", fontsize=9,
            color=_LABEL, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.92))

    # Inside Y dimension (right)
    _ext_dim_v(ax, T, T + IY, OX, OX + 1.1, "Inside Y\nDimension")
    _iy_note, _ix_note = _interior_notes(
        _x_ft_live, _LIVE_PARAMS.get("y_dim_ft"), _t_in_live)
    _interior_label(ax, OX + 1.35, T + IY * 0.30, _iy_note,
            ha="left", va="center", fontsize=6.5, color=_DIM)

    # Inside X dimension (bottom)
    _ext_dim_h(ax, T, T + IX, 0, -1.3, "Inside X Dimension", fontsize=8)
    _interior_label(ax, T + IX / 2, -1.7, _ix_note,
            ha="center", va="top", fontsize=6.5, color=_DIM)

    # T repeats on all four walls. Only the top-right callout spells out
    # "T = 9""; the rest print the bare number, so a corner does not stack a
    # letter over a value and read cramped.
    _t_val = _DIM_VALUES.get("T") or "T"

    # T labels (bottom)
    _ext_dim_h(ax, 0, T, 0, -0.45, _t_val, fontsize=8,
               spot=_dv_spot("wall_thick_in", "T", "Wall thickness"))
    _ext_dim_h(ax, OX - T, OX, 0, -0.45, _t_val, fontsize=8)

    # T labels (vertical, right side)
    tr_x = OX + 0.25
    ax.annotate("", xy=(tr_x, OY), xytext=(tr_x, OY - T),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8, mutation_scale=7))
    ax.text(tr_x + 0.12, OY - T / 2,
            f"T = {_DIM_VALUES['T']}" if _DIM_VALUES.get("T") else "T",
            ha="left", va="center", fontsize=8,
            color=_LABEL, fontweight="bold")
    ax.annotate("", xy=(tr_x, T), xytext=(tr_x, 0),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8, mutation_scale=7))
    ax.text(tr_x + 0.12, T / 2, _t_val, ha="left", va="center", fontsize=8,
            color=_LABEL, fontweight="bold")

    # ── Heights: one elevation key (N.T.S.), right of Inside Y ──────────
    # Same key as the G2 Expanded Inlet Top (Waldo 2026-09-28): H on the Top
    # portion, TOTAL HEIGHT bottom of box -> top of grade, value only when
    # entered. It replaces the old standalone H arrow on this plan.
    _draw_g2exptop_height_key(ax, OX + 4.3, H, y_top=OY - 0.5, y_bot=0.6)

    _axes_compass(ax, -2.0, -2.5)
    _title(ax, "G2 INLET TOP -- PLAN VIEW")

    return _to_png(fig)


def _draw_g2exptop_height_key(ax, hx: float, H: float, *,
                              y_top: float = -0.80, y_bot: float = -3.30) -> None:
    """Elevation key for the G2 Inlet Top / G2 Expanded Inlet Top plans: H +
    TOTAL HEIGHT. (On the plain G2 Inlet Top the Total Height is drawings-only;
    the engine there runs off H.)

    Placed by the caller (right of the Y dimension on the Top Slab Plan);
    y_top / y_bot are grade and bottom of box in plot units. Heights come from the engine's
    g2exptop_box_height(), so TOTAL HEIGHT here == the H_box the D72G Table C
    row was picked from. Blank Total Height shows the label with no value
    (the engine's H fallback is reported by the barlist warning instead).
    """
    from vistadetail.engine.rules.inlet_wall_rules import g2exptop_box_height
    h_box, entered = g2exptop_box_height(_LIVE_PARAMS.get("total_height_ft"), H)

    w      = 0.42                      # wall strip width
    x0     = hx - 0.21                 # strip centred on the H arrow line
    span   = y_top - y_bot
    r      = (H / h_box) if (entered and h_box > 0) else 0.45
    r      = max(0.22, min(0.78, r))   # N.T.S.: keep both parts legible
    y_seam = y_top - span * r          # top of existing box / bottom of Top

    # Top extension (solid) and existing box (dashed, ghosted) — elevation.
    _rect(ax, x0, y_seam, w, y_top - y_seam, lw=1.0, zorder=3)
    ax.add_patch(mpatches.Rectangle((x0, y_bot), w, y_seam - y_bot,
                 linewidth=0.8, edgecolor=_DIM, facecolor="#eeeeee",
                 linestyle=(0, (3, 2)), zorder=3))
    # Grade line + earth ticks
    ax.plot([x0 - 0.35, x0 + w + 0.35], [y_top, y_top], color=_OUTLINE, lw=0.9, zorder=4)
    for i in range(5):
        gx = x0 - 0.33 + i * 0.07
        ax.plot([gx, gx + 0.06], [y_top, y_top + 0.06], color=_SOIL, lw=0.7, zorder=4)
    ax.text(x0 - 0.40, y_top + 0.04, "TOP OF GRADE", ha="right", va="bottom",
            fontsize=6, color=_DIM)
    ax.text(x0 - 0.40, y_bot, "BOTTOM\nOF BOX", ha="right", va="bottom",
            fontsize=6, color=_DIM, linespacing=1.1)

    # H on the Top portion (left), TOTAL HEIGHT overall (right) — standard
    # Classic extension + <-> dimension styling via _ext_dim_v/_dim_v.
    hl = x0 - 0.22
    for yp in (y_seam, y_top):
        ax.plot([hl - 0.12, x0], [yp, yp], color=_DIM, lw=0.4, zorder=5)
    ax.annotate("", xy=(hl, y_top), xytext=(hl, y_seam),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0))
    # H is only dimensioned here now, so it carries its value (the input H).
    ax.text(hl - 0.10, (y_seam + y_top) / 2,
            f"H\n{_fmt_dim_value('wall_height_ft', H)}", ha="right", va="center",
            fontsize=8, color=_LABEL, fontweight="bold", linespacing=1.2)

    # Entered: "TOTAL HEIGHT" + its value. Blank: the label alone (Waldo
    # 2026-09-27); the barlist warning already says H picked the Table C row.
    tot_lbl = (f"TOTAL HEIGHT\n{_fmt_dim_value('total_height_ft', h_box)}"
               if entered else "TOTAL HEIGHT")
    _ext_dim_v(ax, y_bot, y_top, x0 + w, x0 + w + 0.40, tot_lbl, fontsize=8,
               spot=_hs("total_height_ft", label="Total Height",
                        value=(_fmt_dim_value('total_height_ft', h_box)
                               if entered else "")))
    ax.text(x0 + w / 2, y_bot - 0.18, "HEIGHTS (N.T.S.)", ha="center", va="top",
            fontsize=6.5, color=_DIM, fontweight="bold")


def _diag_expanded_inlet_top() -> bytes:
    """Plan view of G2 expanded inlet top.

    Same layout as G2 Expanded Inlet (grate, L1/L2, T labels), plus a small
    HEIGHTS (N.T.S.) elevation key at lower right for H and Total Height.

    Section-cut callouts omitted (added later for shop drawings).
    """
    T   = 0.75
    OX  = 7.5
    OY  = 6.5
    IX  = OX - 2 * T
    IY  = OY - 2 * T

    # ── L1 / L2 from the live inputs ──────────────────────────────────────
    # L1 is the clear from the grate to the far interior face across X:
    #     L1 = interior X − grate width
    # the same rule the standard G2 plan already uses (_diag_inlet), where a
    # 4'-0" interior with a Type 24 grate reads L1 = 2'-0".
    #
    # L2 is the matching clear in Y, split above and below the grate:
    #     L2 = (interior Y − 3'-0" grate) / 2
    # The 3'-0" is the standard grate length (_NOTCH_GRATE_HALF_WIDTH is half of
    # it in the engine). It checks out at the standard size: the plain G2 has a
    # fixed 3'-0" interior Y, so L2 falls to zero and the grate spans the full
    # interior — which is exactly why the plain G2 plan carries no L2 dimension.
    # Only the expanded box, whose Y is larger, has any L2 to show.
    _GRATE_LEN_IN = 36.0
    _x_ft   = float(_LIVE_PARAMS.get("x_dim_ft") or 0)
    _y_ft   = float(_LIVE_PARAMS.get("y_dim_ft") or 0)
    _t_in   = float(_LIVE_PARAMS.get("wall_thick_in") or 0)
    _gt     = str(_LIVE_PARAMS.get("grate_type", "Type 24"))
    _gr_ded = {"Type 24": 24.0, "Type 18": 18.0}.get(_gt, 24.0)
    _int_x  = _x_ft * 12.0 - 2 * _t_in
    _int_y  = _y_ft * 12.0 - 2 * _t_in

    if _int_x > 0 and _int_y > 0:
        l1_in = max(0.0, _int_x - _gr_ded)
        l2_in = max(0.0, (_int_y - _GRATE_LEN_IN) / 2.0)
        # Draw the grate to its real share of the interior, so the picture
        # agrees with the numbers instead of being a fixed schematic.
        grate_w = IX * (_gr_ded / _int_x)
        grate_h = IY * (min(_GRATE_LEN_IN, _int_y) / _int_y)
        _DIM_VALUES["L₁"] = _in8(l1_in)
        _DIM_VALUES["L₂"] = _in8(l2_in)
    else:
        grate_w = 2.5
        grate_h = 3.5

    grate_x = T
    L2      = (IY - grate_h) / 2
    grate_y = T + L2
    grate_cx = grate_x + grate_w / 2
    grate_cy = grate_y + grate_h / 2
    L1 = IX - grate_w

    # Live parameter values
    H        = float(_LIVE_PARAMS.get("wall_height_ft", 5.917))

    fig, ax = _fig(10.5, 9.5)
    # Left margin holds the four-line clearance note, which is right-anchored
    # beside the dimension line and grows outward from there.
    ax.set_xlim(-4.8, OX + 5.5)
    # Headroom above the box so the X dimension and the title clear each other.
    # The title is drawn at 97% of the axes height, so it lands wherever the top
    # edge is; too tight a limit puts it straight on top of the dimension.
    ax.set_ylim(-3.2, OY + 4.4)

    # ── Outer concrete box ────────────────────────────────────────────────
    _rect(ax, 0, 0, OX, OY, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rect(ax, T, T, IX, IY, fc="white", ec=_OUTLINE, lw=1.5, zorder=3)
    # ---- Bar-tag zones ----
    # The grate sits at the LEFT here (grate_x = T) with the expanded strips
    # above and below it, so "grate side" is the left wall. Y-direction
    # horizontals lie in the left/right walls and X-direction ones in the top/
    # bottom, which is what separates H1 from H2.
    zone(ax, "wall_grate_side", T * 0.5,                        T + IY * 0.50)
    zone(ax, "grate_level",     grate_x + grate_w * 0.5,        grate_y + grate_h * 0.55)
    zone(ax, "expanded_strip",  grate_x + grate_w * 0.5,        T + L2 * 0.45)
    zone(ax, "wall_bottom",     T + IX * 0.30,                  T * 0.5)
    zone(ax, "floor",           T + grate_w + (IX - grate_w) * 0.35, T + IY * 0.22)
    zone(ax, "gutter",          T + grate_w + (IX - grate_w) * 0.45, T + IY * 0.58)
    zone(ax, "deck",            T + grate_w + (IX - grate_w) * 0.62, T + IY * 0.72)
    zone(ax, "wall_top",        T + IX * 0.72,                  OY - T * 0.5)
    zone(ax, "wall_right",      OX - T * 0.5,                   T + IY * 0.50)
    zone(ax, "corner_outside",  OX - T * 0.5,                   T * 0.5)

    # ── Grate opening (Type 24) with horizontal stripes ───────────────────
    ax.add_patch(mpatches.Rectangle(
        (grate_x, grate_y), grate_w, grate_h,
        linewidth=1.4, edgecolor=_OUTLINE, facecolor="#e0e0e0", zorder=5))
    for i in range(1, 11):
        yy = grate_y + i * grate_h / 11
        ax.plot([grate_x, grate_x + grate_w], [yy, yy],
                color="#999", lw=0.55, zorder=6)
    ax.text(grate_cx, grate_cy, "GRATE\nTYPE 24",
            ha="center", va="center", fontsize=7, color="#333", zorder=7,
            bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.9))

    # ── Section-cut callouts (F, H, G, C) intentionally omitted ──────────
    # Will be added as Caltrans section markers when shop drawings are added.

    # ── T labels ──────────────────────────────────────────────────────────
    tr_x = OX + 0.38
    _t_lbl = f"T = {_DIM_VALUES['T']}" if _DIM_VALUES.get("T") else "T"
    _t_val = _DIM_VALUES.get("T") or "T"
    for i, (y0, y1) in enumerate([(OY - T, OY), (0.0, T)]):
        ax.annotate("", xy=(tr_x, y1), xytext=(tr_x, y0),
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8,
                                   mutation_scale=7))
        ax.text(tr_x + 0.14, (y0 + y1) / 2, _t_lbl if i == 0 else _t_val,
                ha="left", va="center", fontsize=8, color=_LABEL, fontweight="bold")
    _ext_dim_h(ax, 0, T, 0, -0.55, _t_val, fontsize=8,
               spot=_dv_spot("wall_thick_in", "T", "Wall thickness"))
    _ext_dim_h(ax, OX - T, OX, 0, -0.55, _t_val, fontsize=8)

    # ── L1 / L2 dimensions ────────────────────────────────────────────────
    if L1 > 0.05:
        _dim_h(ax, grate_x + grate_w, OX - T, grate_cy, "L\u2081", gap=0.14, fontsize=8)
    rl_x = grate_x + grate_w + 0.25
    if L2 > 0.05:
        _dim_v(ax, T, grate_y, rl_x, "L\u2082", gap=0.12, fontsize=7.5)
        _dim_v(ax, grate_y + grate_h, OY - T, rl_x, "L\u2082", gap=0.12, fontsize=7.5)


    # ── X exterior dimension (top of box) ───────────────────────────────────────
    _ext_dim_h(ax, 0, OX, OY, OY + 1.5, "X", fontsize=9,
               spot=_dv_spot("x_dim_ft", "X", "X exterior"))

    # ── Y exterior dimension (main box, right side) ─────────────────────────
    _ext_dim_v(ax, 0, OY, OX, OX + 2.0, "Y", fontsize=9,
               spot=_dv_spot("y_dim_ft", "Y", "Y exterior"))

    # ── Clearance annotations ─────────────────────────────────────────────
    # Right-anchored just clear of the dimension line at x=-2.1, so the note
    # grows leftward into the margin instead of running into the line.
    # Live clear interior, so the note under each dimension line reads the
    # box that was actually typed. It was a fixed string before, and the
    # fraction in it was 1/8 where D72B (and the comment above) say 3/8.
    _exp_iy_note, _exp_ix_note = _interior_notes(
        _LIVE_PARAMS.get("x_dim_ft", 0), _LIVE_PARAMS.get("y_dim_ft"),
        _LIVE_PARAMS.get("wall_thick_in", 9), wrap=True)
    _ext_dim_v(ax, T, OY - T, 0, -2.1, "")
    _interior_label(ax, -2.35, OY / 2,
            _exp_iy_note,
            ha="right", va="center", fontsize=6.5, color=_DIM, linespacing=1.3)
    _ext_dim_h(ax, T, OX - T, 0, -1.85, "")
    _interior_label(ax, OX / 2, -2.7,
            _exp_ix_note,
            ha="center", va="top", fontsize=6.5, color=_DIM)

    # ── Heights: one elevation key (N.T.S.), right of the Y dimension ────
    # A plan has no vertical to dimension against, so H and the box height
    # live only in this small elevation key: existing box (dashed) + Top (H)
    # up to grade, with TOTAL HEIGHT dimensioned bottom of box -> top of grade.
    # (The old standalone H arrow on the plan's right side was removed,
    # Waldo 2026-09-27: two height explanations on one view.) TOTAL HEIGHT
    # comes from the ENGINE's resolver (the same H_box that picks the D72G
    # Table C row), never recomputed here.
    # Sits beside the plan, right of Y (Waldo 2026-09-27), inset from the
    # plan's top and bottom edges so it never reads as a plan dimension.
    _draw_g2exptop_height_key(ax, OX + 4.8, H, y_top=OY - 0.5, y_bot=0.6)

    _axes_compass(ax, -3.0, -2.9)
    _title(ax, "G2 EXPANDED INLET TOP \u2014 PLAN VIEW")

    return _to_png(fig)


def _draw_hw_section(ax, tx, ty, s, *, T, W, C, B, F, H, H1,
                     F_in, T_in, c_sz, cov, fcov, n_lw, label=True):
    """Draw a D89 headwall TYPICAL SECTION (stem + footing + rebar + dims) at
    (tx, ty) with scale s.  Shared by the straight headwall and the L headwall
    so both render the identical section (it is the same wall cross-section).
    Lettered dims (H/H1/C/B/W) read their values from the _DIM_VALUES context,
    which the caller injects from the D89 table."""
    wx = tx + C * s

    # Footing
    _rect(ax, tx, ty - F*s, W*s, F*s, fc=_FOOTING, ec=_OUTLINE, lw=1.0)

    # Earth hatching (heel side) — runs the full wall height
    earth_x = wx + T*s
    for i in range(9):
        ye = ty - F*s * 0.4 + i * (H*s + F*s * 0.4) / 8
        ax.plot([earth_x + 0.04, earth_x + 0.22], [ye, ye - 0.15],
                color=_SOIL, lw=0.8, alpha=0.7, zorder=1)

    # Wall stem (footing top to top of wall, height H)
    _rect(ax, wx, ty, T*s, H*s)

    # Bar dots both faces
    for i in range(n_lw + 1):
        yy = ty + i * s
        if yy >= ty + H*s: break
        ax.plot(wx + cov*s,       yy, "o", color=_REBAR, ms=4, zorder=5)
        ax.plot(wx + T*s - cov*s, yy, "o", color=_REBAR, ms=4, zorder=5)

    # TW bars at top — 1 on front face, bundled pair on back face
    _tw_y = ty + H*s - cov*s
    _bk_x = wx + T*s - cov*s
    _br   = max(0.09, T*s * 0.32)
    ax.plot(wx + cov*s, _tw_y, "o", color=_REBAR, ms=4, zorder=7)
    ax.add_patch(mpatches.Circle((_bk_x, _tw_y), _br,
                 fill=False, ec=_REBAR, lw=0.9, zorder=6))
    ax.plot(_bk_x, _tw_y + _br * 0.48, "o", color=_REBAR, ms=3, zorder=7)
    ax.plot(_bk_x, _tw_y - _br * 0.48, "o", color=_REBAR, ms=3, zorder=7)

    # ---- Bar-tag zones (shared by the straight and L headwall sections) ----
    # Earth is hatched on the heel side, right of the stem, so the LEFT stem face
    # is the exposed one and the right face is the earth face.
    zone(ax, "stem_face_air",   wx + cov*s,                    ty + H*s * 0.55)
    zone(ax, "stem_face_earth", wx + T*s - cov*s,              ty + H*s * 0.55)
    zone(ax, "stem_base",       wx + T*s * 0.5,                ty + cov*s)
    zone(ax, "footing_toe",     tx + C*s * 0.5,                ty - F*s * 0.35)
    zone(ax, "footing_heel",    wx + T*s + (W - C - T)*s*0.5,  ty - F*s * 0.35)
    zone(ax, "floor",           tx + W*s * 0.5,                ty - F*s * 0.75)

    # TF dots across footing
    n_tf = math.floor(W) + 1
    for i in range(n_tf + 1):
        xx = tx + fcov*s + i * s
        if xx > tx + W*s - fcov*s: break
        ax.plot(xx, ty - F*s / 2, "o", color=_REBAR, ms=3.5, zorder=5)

    # CB c-bar — U-shape, extends to H1 top
    cb_leg  = 14.0 / 12.0 * s
    cb_lx   = wx - cb_leg
    cb_rx   = wx + T*s + cb_leg
    cb_top  = ty + H*s + 0.12
    cb_base = ty + cov*s
    ax.plot([cb_lx, cb_lx], [cb_top, cb_base], color=_REBAR, lw=1.5, zorder=4)
    ax.plot([cb_lx, cb_rx], [cb_base, cb_base], color=_REBAR, lw=1.5, zorder=4)
    ax.plot([cb_rx, cb_rx], [cb_base, cb_top], color=_REBAR, lw=1.5, zorder=4)
    ax.text(cb_lx - 0.08, ty + H*s * 0.75, f'"{c_sz}" C-BAR',
            ha="right", va="center", fontsize=6.5, color=_REBAR, zorder=6,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
    ax.text(cb_rx + 0.08, cb_base + 0.04, "R=9\"",
            ha="left", va="center", fontsize=6, color=_REBAR, zorder=6)

    # Section dimensions — H (footing top to top of wall) on the left;
    # H1 = overall (bottom of footing to top of wall) on the right.
    _ext_dim_v(ax, ty, ty + H*s,       wx,       wx - 0.55, "H")
    _ext_dim_v(ax, ty - F*s, ty + H*s, tx + W*s, tx + W*s + 0.55, "H1")
    _ext_dim_v(ax, ty - F*s, ty,  tx,       tx - 0.80, f"F={fmt_inches(F_in)}", fontsize=7)
    _dim_h(ax, tx, wx,       ty - F*s - 0.14, "C", gap=0.16, fontsize=7, below=True)
    _dim_h(ax, wx, tx + W*s, ty - F*s - 0.14, "B", gap=0.16, fontsize=7, below=True)
    _dim_h(ax, tx, tx + W*s, ty - F*s - 0.70, "W", gap=0.18, fontsize=8, below=True)
    ax.annotate(f"T={fmt_inches(T_in)}", xy=(wx + T*s/2, ty + H*s*0.35),
                xytext=(wx + T*s + 0.75, ty + H*s*0.5),
                fontsize=7.5, color=_LABEL, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7),
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=_DIM, lw=0.5))

    if label:
        ax.text(wx + T*s / 2, ty + H*s + 0.22, "TYPICAL SECTION",
                ha="center", va="bottom", fontsize=8, color=_LABEL,
                fontweight="bold", zorder=6)
    return tx + W*s


# -- Clean CAD-style dimension helpers (thin lines, slim arrows, plain labels) --
def _cad_dim_h(ax, x1, x2, y, label, *, ext=None, fs=9.5, spot=None):
    if ext is not None:
        for xp in (x1, x2):
            ax.plot([xp, xp], [ext, y], color=_OUTLINE, lw=0.5, zorder=5)
    ax.annotate("", xy=(x2, y), xytext=(x1, y), zorder=6,
                arrowprops=dict(arrowstyle="<->", color=_OUTLINE, lw=0.8,
                                mutation_scale=9, shrinkA=0, shrinkB=0))
    _d = _hot if spot else (lambda a, *r, **k: a.text(*r, **k))
    art = _d(*((ax, (x1 + x2) / 2, y + 0.06, label) + ((spot,) if spot else ())),
             ha="center", va="bottom",
             fontsize=fs, color=_OUTLINE, zorder=7)
    if spot:
        _drag_on(art, (x1, y), (x2, y), spot, label, "x")


def _cad_dim_v(ax, y1, y2, x, label, *, ext=None, fs=9.5, side="left", voff=0.0, rot=90, spot=None):
    if ext is not None:
        for yp in (y1, y2):
            ax.plot([ext, x], [yp, yp], color=_OUTLINE, lw=0.5, zorder=5)
    ax.annotate("", xy=(x, y2), xytext=(x, y1), zorder=6,
                arrowprops=dict(arrowstyle="<->", color=_OUTLINE, lw=0.8,
                                mutation_scale=9, shrinkA=0, shrinkB=0))
    lx = (x - 0.12) if side == "left" else (x + 0.12)
    ha = "right" if side == "left" else "left"
    _d = _hot if spot else (lambda a, *r, **k: a.text(*r, **k))
    art = _d(*((ax, lx, (y1 + y2) / 2 + voff, label) + ((spot,) if spot else ())),
             ha=ha, va="center", rotation=rot,
             fontsize=fs, color=_OUTLINE, zorder=7)
    if spot:
        _drag_on(art, (x, y1), (x, y2), spot, label, "y")


def _hw_front_elevation_png(L: float, H: float, F: float, pipe_qty: int,
                            pipe_dia_in, case: str = "D89A") -> bytes:
    """Caltrans-style straight-headwall FRONT ELEVATION: chamfered wall body with
    the selected pipe openings (double-circle, D + PIPE Inv), the 2'-0" top cover,
    and live L / H1 / F dimensions. The pipe crown is anchored a standard 2'-0"
    below the top of wall (kept off the footing on short walls)."""
    try:
        D_in = int(str(pipe_dia_in).replace('"', "").strip() or 0)
    except (ValueError, TypeError):
        D_in = 0
    D = D_in / 12.0
    H1 = F + H                                        # top of wall, above footing bottom
    wall_fc, foot_fc = _CONCRETE, _FOOTING            # match the other diagrams' shading

    fig, ax = _fig(w=8.8, h=8.8 * (H1 + 2.6) / (L + 4.0))

    _rect(ax, 0, 0, L, F, fc=foot_fc, ec=_OUTLINE, lw=1.5, zorder=2)
    _rect(ax, 0, F, L, H, fc=wall_fc, ec=_OUTLINE, lw=1.8, zorder=3)

    if pipe_qty > 0 and D > 0:
        cy = (H1 - 2.0) - D / 2.0                      # crown a standard 2'-0" below top
        cy = max(cy, F + D / 2.0 + 0.18)               # keep the invert off the footing
        top_cover = H1 - (cy + D / 2.0)                # = 2'-0" unless clamped short
        edge = max(D * 0.6, 1.0)
        avail = max(L - 2 * edge, 0.1)
        if pipe_qty == 1:
            xs = [L / 2.0]
        else:
            cc = min(D + max(D / 2.0, 2.0), avail / (pipe_qty - 1))
            cc = max(cc, D * 1.02)
            start = (L - (pipe_qty - 1) * cc) / 2.0
            xs = [start + i * cc for i in range(pipe_qty)]
        for xc in xs:
            ax.add_patch(mpatches.Circle((xc, cy), D / 2.0, fill=True, fc="white",
                                         ec=_OUTLINE, lw=1.7, zorder=5))
            ax.add_patch(mpatches.Circle((xc, cy), max(D / 2.0 - 3 / 12.0, D * 0.34),
                                         fill=False, ec=_OUTLINE, lw=0.9, zorder=5))
            ax.plot([xc, xc], [cy - D * 0.72, cy + D * 0.72], color="#888",
                    lw=0.6, ls="-.", zorder=4)
            ax.annotate("", xy=(xc + D / 2.0, cy), xytext=(xc - D / 2.0, cy), zorder=7,
                        arrowprops=dict(arrowstyle="<->", color=_OUTLINE, lw=0.8,
                                        mutation_scale=7, shrinkA=0, shrinkB=0))
            ax.text(xc, cy + 0.05, "D", ha="center", va="bottom", fontsize=9,
                    color=_OUTLINE, zorder=8)
        x0 = xs[0]; inv = cy - D / 2.0
        ax.annotate("PIPE Inv", xy=(x0, inv), xytext=(x0 + D * 0.55, inv - 0.55),
                    fontsize=8.5, color=_OUTLINE, ha="left", va="top", zorder=8,
                    arrowprops=dict(arrowstyle="->", color=_OUTLINE, lw=0.7))
        # 2'-0" top-cover callout (top-right): pipe crown -> top of wall
        crown = cy + D / 2.0
        xr = L + 0.55
        ax.plot([xs[-1], xr], [crown, crown], color=_OUTLINE, lw=0.5, zorder=5)
        ax.plot([L * 0.90, xr], [H1, H1], color=_OUTLINE, lw=0.5, zorder=5)
        ax.annotate("", xy=(xr, H1), xytext=(xr, crown), zorder=6,
                    arrowprops=dict(arrowstyle="<->", color=_OUTLINE, lw=0.8,
                                    mutation_scale=9, shrinkA=0, shrinkB=0))
        ax.text(xr + 0.13, (crown + H1) / 2.0, fmt_inches(top_cover * 12),
                rotation=90, ha="left", va="center", fontsize=9.5, color=_OUTLINE, zorder=7)
    else:
        ax.text(L / 2.0, F + H / 2.0, "NO PIPE", ha="center", va="center",
                fontsize=10, color="#999", style="italic", zorder=6)

    _cad_dim_h(ax, 0, L, H1 + 1.05, f"L = {fmt_inches(L*12)}", ext=H1,
               spot=_hs("wall_width_ft", label="Wall length",
                        value=_fmt_dim_value("wall_width_ft", L)))
    # H1 runs top of footing -> top of wall with F stacked below it, exactly as
    # the D89 elevation draws it, and equals DESIGN H + the 1'-0" freeboard.
    # It does NOT include F. Waldo 2026-07-20.
    _cad_dim_v(ax, F, H1, -1.85, r"$H_1$ = " + fmt_inches(H * 12 + 12.0),
               ext=0, side="left")
    _cad_dim_v(ax, 0, F, -0.5, f"F = {fmt_inches(F*12)}", ext=0, side="left", rot=0)

    pipe_txt = "NO PIPE" if pipe_qty == 0 else \
        f"{pipe_qty} PIPE{'S' if pipe_qty > 1 else ''} @ {pipe_dia_in} OD"
    ax.text(0.5, 1.055, "STRAIGHT HEADWALL  —  FRONT ELEVATION",
            transform=ax.transAxes, ha="center", va="top", fontsize=11,
            color=_OUTLINE, fontweight="bold", zorder=9)
    ax.text(0.5, 1.0, f"{pipe_txt}   ({case})", transform=ax.transAxes,
            ha="center", va="top", fontsize=8.5, color="#555", zorder=9)

    # Bar-tag zones: bars that read as a run along the wall belong here rather
    # than as a dot in the section.
    zone(ax, "wall_face", L * 0.45, F + H * 0.45)
    zone(ax, "stem_top",  L * 0.62, F + H * 0.92)

    ax.set_xlim(-2.7, L + 1.7)          # room for the horizontal F label
    ax.set_ylim(-1.4, H1 + 2.5)
    return _to_png(fig)


def _hstack_pngs(left: bytes, right: bytes, gap: int = 26, *,
                 zones_left: dict | None = None,
                 zones_right: dict | None = None,
                 spots_left: list | None = None,
                 spots_right: list | None = None) -> bytes:
    """Paste two PNGs side by side, scaled to a common height, on white.

    Each half was rendered as its own figure, so any zones it recorded are in
    ITS 0..1 space. Pass them in and they are remapped into the combined image
    and written back to _ZONES; without that a composite view's leaders all
    point into the left-hand panel.
    """
    try:
        from PIL import Image
    except Exception:
        return right or left
    a = Image.open(io.BytesIO(left)).convert("RGB")
    b = Image.open(io.BytesIO(right)).convert("RGB")
    h = max(a.height, b.height)
    def _sc(im):
        return im if im.height == h else \
            im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)
    a, b = _sc(a), _sc(b)
    if zones_left or zones_right:
        total = a.width + gap + b.width
        _ZONES.clear()
        # Heights are equalised, so y carries over untouched.
        for nm, pt in (zones_left or {}).items():
            _ZONES[nm] = {"x": round(pt["x"] * a.width / total, 5), "y": pt["y"]}
        for nm, pt in (zones_right or {}).items():
            _ZONES[nm] = {"x": round((a.width + gap + pt["x"] * b.width) / total, 5),
                          "y": pt["y"]}
    if spots_left or spots_right:
        # Hotspots need the same remap as zones, or a clickable dimension on
        # the right-hand panel puts its button over the left one.
        total = a.width + gap + b.width
        _HOTSPOTS.clear()
        for sp in (spots_left or []):
            _HOTSPOTS.append({**sp,
                              "x": round(sp["x"] * a.width / total, 5),
                              "w": round(sp["w"] * a.width / total, 5)})
        for sp in (spots_right or []):
            _HOTSPOTS.append({**sp,
                              "x": round((a.width + gap + sp["x"] * b.width) / total, 5),
                              "w": round(sp["w"] * b.width / total, 5)})
    canvas = Image.new("RGB", (a.width + gap + b.width, h), "white")
    canvas.paste(a, (0, 0)); canvas.paste(b, (a.width + gap, 0))
    out = io.BytesIO(); canvas.save(out, format="png")
    return out.getvalue()


def _d89_section_png(case: str, row: dict, H_in: float) -> bytes | None:
    """Straight/L headwall typical section: overlay live T / DESIGN H / C / W / F
    onto the real Caltrans D89A (level backfill) or D89B (fill slope) standard-plan
    drawing. Picks the base by loading case; returns None if the base image is
    missing/blank so callers fall back to the programmatic elevation+section.

    Positions are normalized axes coords (bottom-left origin), calibrated to
    static/diagrams/TypicalSectiond89a.png (D89B shares the same section geometry).
    """
    from pathlib import Path as _Path
    fname = "TypicalSectiond89b.png" if str(case).upper() == "D89B" \
        else "TypicalSectiond89a.png"
    base = _Path(__file__).parent.parent / "static" / "diagrams" / fname
    if not base.exists():
        return None
    img = _load_base_image(base)
    # A blank/white placeholder export → let the caller draw its own section.
    try:
        if int(img[..., :3].min()) >= 250:
            return None
    except Exception:
        pass

    # Shade the concrete gray to match the other diagrams: recolor the light
    # pixels inside the stem (wall) and footing to the standard concrete/footing
    # grays, leaving the black outline + rebar dots untouched. Regions are inset
    # inside the T-shape outline so the surrounding sheet stays white.
    try:
        import numpy as _np
        img = _np.array(img, dtype=_np.uint8, copy=True)
        _ih, _iw = img.shape[0], img.shape[1]
        def _shade(x0, x1, y0, y1, rgb):
            c0, c1 = int(x0 * _iw), int(x1 * _iw)
            r0, r1 = int((1 - y1) * _ih), int((1 - y0) * _ih)   # image rows are top-down
            sub = img[r0:r1, c0:c1]
            light = (sub[..., 0] > 210) & (sub[..., 1] > 210) & (sub[..., 2] > 210)
            sub[light] = rgb
        _shade(0.208, 0.607, 0.298, 0.348, (184, 184, 184))     # footing → _FOOTING
        _shade(0.318, 0.385, 0.350, 0.790, (212, 212, 212))     # stem → _CONCRETE
    except Exception:
        pass

    T = fmt_inches(row["T"]); W = fmt_inches(row["W"]); C = fmt_inches(row["C"])
    B = fmt_inches(row["B"]); F = fmt_inches(row["F"]); Hd = fmt_inches(H_in)
    # H1 = DESIGN H + the 1'-0" Min freeboard above the design line. It runs top
    # of footing -> top of wall, so it does NOT include F (confirmed against the
    # D89 sheet, where H1 and F are stacked). Waldo 2026-07-20.
    H1v = fmt_inches(H_in + 12.0)

    ih, iw = img.shape[0], img.shape[1]
    fig, ax = plt.subplots(figsize=(8.5, 8.5 * ih / iw))
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("TYPICAL SECTION", fontsize=12, fontweight="bold",
                 color=_LABEL, pad=6)

    def _val(x, y, txt, *, fs, rot=0, color=_LABEL, weight="bold"):
        # Live value painted on the drawing's own dimension slot; opaque white
        # background hides the base placeholder ticks underneath.
        ax.text(x, y, txt, transform=ax.transAxes, ha="center", va="center",
                rotation=rot, rotation_mode="anchor", fontsize=fs, color=color,
                fontweight=weight, zorder=6,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.95))

    # All labels sit centered on the drawing's own existing dimension lines.
    _val(0.350, 0.876, f"T = {T}",  fs=9)                  # stem thickness (top)
    _val(0.735, 0.545, f"H = {Hd}", fs=10, rot=90)         # DESIGN H (inner right line)
    _val(0.828, 0.575, f"H1 = {H1v}", fs=10, rot=90)       # overall H1 (right of outer line)
    _val(0.260, 0.160, f"C = {C}",  fs=9)                  # toe C  (left segment, upper row)
    _val(0.462, 0.160, f"B = {B}",  fs=9)                  # heel B (right segment, upper row)
    _val(0.408, 0.115, f"W = {W}",  fs=10)                 # footing width W (lower full row)
    # F (footing thickness) reads as a real dimension on the drawing instead of a
    # corner note: a vertical double arrow in the clear zone right of the footing,
    # spanning the sheet's own top-of-footing and bottom-of-footing extension
    # lines. The label's white bbox breaks the arrow mid-height like a CAD dim.
    # Sits at the outer end of the sheet's OWN footing-face extension lines
    # (they stop at x≈0.737); no extra linework is drawn for it.
    _FX = 0.735
    ax.annotate("", xy=(_FX, 0.3485), xytext=(_FX, 0.2835),
                xycoords="axes fraction", textcoords="axes fraction",
                arrowprops=dict(arrowstyle="<->", color=_LABEL, lw=1.1,
                                mutation_scale=9, shrinkA=0, shrinkB=0), zorder=6)
    _val(_FX + 0.072, 0.316, f"F = {F}", fs=8.5)      # horizontal, right of it

    # ---- Bar-tag zones ----
    # Axes fractions, taken straight off the shading rectangles above, which are
    # the calibrated geometry of this base: footing x 0.208-0.607, y 0.298-0.348;
    # stem x 0.318-0.385, y 0.350-0.790. C (toe) reads left of the stem and B
    # (heel) right, so the earth is on the right and the left face is exposed.
    #
    # Every anchor is resolved on the base's own ink (web/ink_anchors.py), per
    # Waldo's corrected D89 section (2026-09-13): TW on a top-of-wall dot, LW
    # on a front-column dot, VW on the front bar LINE and CB on the back one
    # (the C-bar is the back line that curves into the footing), the d-bars
    # on the footing top line, LI on a footing dot, TF on the bottom line.
    # No spreader or standee anchor: "No call out for standees", and the
    # spreader row was struck.
    _register_ink_zones(ax, img, [
        ("stem_top",        ("dot_in", 0.32, 0.77, 0.38, 0.80, 0)),
        ("wall_face",       ("dot_in", 0.32, 0.60, 0.345, 0.72, -1, "from:left")),
        ("stem_face_air",   ("vline",  0.333, 0.645, 0.008, "from:left")),
        ("stem_face_earth", ("vline",  0.367, 0.645, 0.008, "from:right")),
        ("footing_heel",    ("hline",  0.545, 0.342, 0.010, "from:above")),
        ("footing_toe",     ("dot_in", 0.20, 0.28, 0.32, 0.31, 0)),
        ("floor",           ("hline",  0.560, 0.298, 0.010)),
    ])

    ax.text(0.02, 0.97, str(case).upper(), transform=ax.transAxes,
            ha="left", va="top", fontsize=9, color=_LABEL, fontweight="bold", zorder=6)
    return _to_png(fig)


def _diag_headwall() -> bytes:
    """Combined front elevation + typical section for a D89A straight headwall.

    Both views are drawn to H1 (= H + H1 extension) — the full physical wall height.
    Front elevation: H1 dimension on right side only (per D89A standard plan).
    Typical section: Design H on left, H1 on right.
    Dashed line at H marks the design height boundary in both views.
    H1 extension defaults to 1'-0\" (12\"); reads live value from _LIVE_PARAMS.
    """
    # Default preview dimensions (overridden when called live)
    L    = float(_LIVE_PARAMS.get("wall_width_ft", 8.0))
    H    = float(_LIVE_PARAMS.get("wall_height_ft", 5.917))
    H_in = H * 12.0
    case = str(_LIVE_PARAMS.get("loading_case", "D89A") or "D89A").upper()
    # D89A/D89B table lookup — H rounds UP to the nearest tabulated row
    # (e.g. H=5'-0" uses the 5'-2" row). The loading case picks the table.
    try:
        from vistadetail.engine.rules.headwall_rules import _D89A_ROWS, _D89B_ROWS
        rows = _D89B_ROWS if case == "D89B" else _D89A_ROWS
        row = rows[-1]
        for r in rows:
            if r["H"] >= H_in - 0.1:
                row = r
                break
    except Exception:
        row = {"T": 10, "W": 64, "C": 16, "B": 48, "F": 12, "H": H_in,
               "c_s": "#4", "c_p": 12, "d_s": "#5", "d_p": 8}

    # Use the tabulated (rounded-up) design height.
    H_in = float(row.get("H", H_in))
    H    = H_in / 12.0

    # Preferred: live FRONT ELEVATION (with the selected pipes) beside the real
    # D89A/D89B standard-plan TYPICAL SECTION overlay.
    # Each half is its own figure, so capture its zones before the next render
    # overwrites them, then let _hstack_pngs remap both into the pasted image.
    _ZONES.clear()
    _HOTSPOTS.clear()
    sect = _d89_section_png(case, row, H_in)
    sect_zones = dict(_ZONES)
    sect_spots = list(_HOTSPOTS)
    if sect is not None:
        F_ft     = float(row.get("F", 12)) / 12.0
        pipe_qty = int(_LIVE_PARAMS.get("pipe_qty", 0) or 0)
        pipe_dia = str(_LIVE_PARAMS.get("pipe_dia_in", "24\"") or "24\"")
        _ZONES.clear()
        _HOTSPOTS.clear()
        elev = _hw_front_elevation_png(L, H, F_ft, pipe_qty, pipe_dia, case)
        elev_zones = dict(_ZONES)
        elev_spots = list(_HOTSPOTS)
        return _hstack_pngs(elev, sect,
                            zones_left=elev_zones, zones_right=sect_zones,
                            spots_left=elev_spots, spots_right=sect_spots)

    T_in = row["T"];  W_in = row["W"];  C_in = row["C"]
    B_in = row["B"];  F_in = row["F"]
    c_sp = row["c_p"]; d_sp = row["d_p"]
    c_sz = row["c_s"]; d_sz = row["d_s"]

    T = T_in / 12.0;  W = W_in / 12.0;  C = C_in / 12.0
    B = B_in / 12.0;  F = F_in / 12.0
    cov  = 2.0 / 12.0
    fcov = 3.0 / 12.0

    # H1 = overall height: bottom of footing to top of wall.
    H1_in = H_in + F_in
    H1    = H1_in / 12.0

    # Show the live table value next to every lettered dimension (C/B/W/T/F are
    # derived from the D89 table, so inject them; H1 falls back to H+1'-0").
    # Snapshot/restore so table values never leak into another diagram's labels.
    _saved_dims = dict(_DIM_VALUES)
    _DIM_VALUES["C"] = fmt_inches(C_in)
    _DIM_VALUES["B"] = fmt_inches(B_in)
    _DIM_VALUES["W"] = fmt_inches(W_in)
    _DIM_VALUES.setdefault("T", fmt_inches(T_in))
    _DIM_VALUES.setdefault("F", fmt_inches(F_in))
    _DIM_VALUES["H"]  = fmt_inches(H_in)         # tabulated (rounded-up) height
    _DIM_VALUES["H1"] = fmt_inches(H1_in)
    _DIM_VALUES.setdefault("L", fmt_inches(L * 12.0))

    # Scale to fit the full height (footing + wall)
    s = min(4.5 / max(L, 1.0), 3.0 / max(H + F, 1.0))
    s = max(s, 0.30)

    fig, ax = _fig(w=13.0, h=6.5)

    # ── FRONT ELEVATION ──────────────────────────────────────────────────
    ex = 0.6
    ey = 0.5 + F * s

    # Footing strip
    _rect(ax, ex, ey - F*s, L*s, F*s, fc=_FOOTING, ec=_OUTLINE, lw=1.0)
    # Wall body (height H)
    _rect(ax, ex, ey, L*s, H*s)

    # LW horizontal bars at 12" oc
    n_lw = int(H) + 1
    for i in range(n_lw + 1):
        yy = ey + i * s
        if yy > ey + H*s: break
        ax.plot([ex + cov*s, ex + L*s - cov*s], [yy, yy],
                color=_REBAR, lw=0.7, zorder=4)

    # VW vertical bars at 12" oc
    n_vw = int(L - 2*cov) + 1
    for i in range(n_vw + 1):
        xx = ex + cov*s + i * s
        if xx > ex + L*s - cov*s: break
        ax.plot([xx, xx], [ey + cov*s, ey + H*s - cov*s],
                color=_REBAR, lw=0.7, zorder=4)

    # TW dots — 3 at top of wall
    for frac in [0.25, 0.5, 0.75]:
        ax.plot(ex + L*s * frac, ey + H*s - cov*s, "o",
                color=_REBAR, ms=5, zorder=5)

    # D1 transverse dots at footing junction
    n_d1 = math.floor(L / (d_sp / 12.0)) + 1
    for i in range(n_d1 + 1):
        xx = ex + i * (d_sp / 12.0) * s
        if xx > ex + L*s: break
        ax.plot(xx, ey, "o", color=_REBAR, ms=4, zorder=5)

    # Dimensions — L below (wall width); H1 = overall height (bottom of footing
    # to top of wall) on the left.
    _ext_dim_h(ax, ex, ex + L*s, ey - F*s, ey - F*s - 0.32, "L",
               spot=_dv_spot("wall_width_ft", "L", "Wall length"))
    _ext_dim_v(ax, ey - F*s, ey + H*s, ex, ex - 0.55, "H1")

    # Callouts
    ax.text(ex + L*s * 0.5, ey + H*s + 0.22, "FRONT ELEVATION",
            ha="center", va="bottom", fontsize=8, color=_LABEL,
            fontweight="bold", zorder=6)
    ax.text(ex + L*s * 0.5, ey + H*s + 0.08,
            f"LW/VW #{c_sz[1]}@12\"  |  TW {d_sz} Tot 3  |  D1 {d_sz}@{d_sp}\"",
            ha="center", va="top", fontsize=6.5, color=_REBAR, zorder=6)

    # Elevation-only zones: bars that read as a run along the wall rather than
    # as a dot in the section.
    zone(ax, "wall_face", ex + L*s * 0.45, ey + H*s * 0.45)
    zone(ax, "stem_top",  ex + L*s * 0.62, ey + H*s - 0.18)

    # ── TYPICAL SECTION (shared helper — identical to the L headwall) ────
    gap = 1.2
    tx  = ex + L*s + gap
    ty  = ey
    _draw_hw_section(ax, tx, ty, s, T=T, W=W, C=C, B=B, F=F, H=H, H1=H1,
                     F_in=F_in, T_in=T_in, c_sz=c_sz, cov=cov, fcov=fcov, n_lw=n_lw)

    # ── Bounds ───────────────────────────────────────────────────────────
    ax.set_xlim(ex - 1.6, tx + W*s + 1.7)
    ax.set_ylim(ty - F*s - 1.50, ty + H*s + 1.0)
    _title(ax, "STRAIGHT HEADWALL  (D89A)")

    _DIM_VALUES.clear()
    _DIM_VALUES.update(_saved_dims)
    return _to_png(fig)


def _skew_pipe_plan(ax, xc, y_bot, y_cl, od, length, sk_deg=25.0):
    """Draw one pipe passing through the L1 face on skew, in PLAN: solid barrel
    walls running down from the wall's lower edge, a slanted dash-dot centreline
    rising to the wall centreline, and a rounded (angled) end cap."""
    r = od / 2.0
    rad = math.radians(sk_deg)
    dx, dy = math.sin(rad), -math.cos(rad)        # barrel axis (down & right)
    px, py = math.cos(rad), math.sin(rad)         # perpendicular (across barrel)
    # barrel walls from the wall's lower edge
    ends = []
    for sgn in (-1, 1):
        sx, sy = xc + sgn * r * px, y_bot + sgn * r * py
        ex, ey = sx + dx * length, sy + dy * length
        ax.plot([sx, ex], [sy, ey], color=_OUTLINE, lw=1.1, zorder=3)
        ends.append((ex, ey))
    # slanted centreline — from just above the wall centreline down to the end
    u_top = (y_cl + 0.30 - y_bot) / dy            # dy < 0 → above the wall
    ax.plot([xc + dx * u_top, xc + dx * length],
            [y_cl + 0.30, y_bot + dy * length],
            color=_DIM, lw=0.7, ls="-.", zorder=2)
    # rounded end cap (pipe end seen on skew)
    midx = (ends[0][0] + ends[1][0]) / 2.0
    midy = (ends[0][1] + ends[1][1]) / 2.0
    ax.add_patch(mpatches.Ellipse((midx, midy), od, od * 0.42, angle=sk_deg,
                                  fill=False, ec=_OUTLINE, lw=1.1, zorder=3))


def _draw_l_plan(ax, L1_ft, L2_ft, nP, *, label: bool = True):
    """Schematic top-down PLAN of the L headwall (legs stretched for a clean
    L read; the dimension VALUES are the true table/input values).  L1 is the
    long front leg, L2 the short side wing; toe C sets the stem in from the
    footing edge; nP pipe openings (0-4) run through the L1 face."""
    W = 2.8; C = 0.7; T = 0.5; B = W - C
    L1d = 9.0
    L2d = max(4.2, min(8.0, 9.0 * (L2_ft / max(L1_ft, 0.1))))
    wc = (C + C + T) / 2.0

    # footing L (light) + stem wall L (darker)
    ax.add_patch(mpatches.Polygon(
        [(0, 0), (L1d, 0), (L1d, W), (W, W), (W, L2d), (0, L2d)],
        closed=True, facecolor=_CONCRETE, edgecolor=_OUTLINE, lw=2.0, zorder=2))
    ax.add_patch(mpatches.Polygon(
        [(C, L2d), (C, C), (L1d, C), (L1d, C + T), (C + T, C + T), (C + T, L2d)],
        closed=True, facecolor=_FOOTING, edgecolor=_OUTLINE, lw=1.4, zorder=3))

    # horizontal bars wrapping the corner (front + back face)
    for off in (0.12, T - 0.12):
        ax.plot([C + off, C + off, L1d - 0.25], [L2d - 0.25, C + off, C + off],
                color=_REBAR, lw=1.0, zorder=5)
    # bundled verts at corner — on the same two face lines as the leg curtains
    # below, so the corner reads as part of one system rather than its own grid
    for dx in (0.12, T - 0.12):
        for dy in (0.12, T - 0.12):
            ax.plot(C + dx, C + dy, 'o', ms=3.4, color=_REBAR, zorder=7)
    # Verticals, as a PAIR at each station -- one dot per face, landing on the
    # two horizontal bar lines drawn above (C + 0.12 and C + T - 0.12). A single
    # dot on the centreline read as one curtain; the wall carries two.
    faces = (C + 0.12, C + T - 0.12)
    yv = C + 1.0
    while yv < L2d - 0.3:                      # up the L2 leg
        for fx in faces:
            ax.plot(fx, yv, 'o', ms=3.0, color=_REBAR, zorder=6)
        yv += 0.85
    xv = C + 1.0
    while xv < L1d - 0.3:                      # along the L1 leg
        for fy in faces:
            ax.plot(xv, fy, 'o', ms=3.0, color=_REBAR, zorder=6)
        xv += 0.85

    # pipe openings along L1 (evenly spaced, sized to fit)
    if nP > 0:
        x0, x1 = 1.7, L1d - 0.5
        rp = min(0.45, (x1 - x0) / nP * 0.42)
        for i in range(nP):
            xc = x0 + (x1 - x0) * (i + 0.5) / nP
            ax.add_patch(mpatches.Circle((xc, wc), rp, fill=False, ls=(0, (5, 4)),
                         edgecolor=_OUTLINE, lw=1.3, zorder=6))

    # ---- Bar-tag zones (plan half of the L headwall) ----
    # Local plan coords: L1 runs along +x to L1d, L2 along +y to L2d, and the
    # stem centreline sits at wc on both. The section half registers its own
    # zones from the shared _draw_hw_section, and both axes belong to one
    # figure, so the two sets land in the same image space.
    zone(ax, "wall_leg_1",     L1d * 0.50,                  wc)
    zone(ax, "wall_leg_1_top", L1d * 0.76,                  wc)
    zone(ax, "wall_leg_2",     wc,                          C + (L2d - C) * 0.48)
    zone(ax, "wall_leg_2_top", wc,                          C + (L2d - C) * 0.74)
    zone(ax, "corner_inside",  wc,                          wc)

    # 90 deg inside corner
    ax.plot([W, W + 0.34, W + 0.34], [W + 0.34, W + 0.34, W],
            color=_DIM, lw=1.0, zorder=6)
    ax.annotate("90° inside corner", xy=(W + 0.34, W + 0.34),
                xytext=(W + 0.55, W - 0.35), fontsize=7, color=_LABEL,
                fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.7))
    # earth / heel side (raised, clear of the A mark)
    ax.text(min(L1d * 0.62, W + 3.0), L2d - 0.7, "earth /\nheel (B) side",
            ha="center", va="center", fontsize=7.5, color="#555", style="italic")

    # dimensions (values come from _DIM_VALUES)
    _ext_dim_h(ax, 0, L1d, 0, -1.15, "L1",
               spot=_hs("wall_width_ft", label="L1 (leg 1)",
                        value=_lp_ft("wall_width_ft")))
    # L2 runs from the wing end down to the bundled corner verts (the 4-dot
    # row at y=wc), not all the way to the footing front.
    _ext_dim_v(ax, wc + 0.1, L2d, 0, -1.15, "L2",
               spot=_hs("l2_ft", label="L2 (leg 2)",
                        value=_lp_ft("l2_ft")))
    _ext_dim_v(ax, 0, C, L1d, L1d + 0.7, "C", fontsize=8)
    _ext_dim_v(ax, C, W, L1d, L1d + 0.7, "B", fontsize=8)
    _ext_dim_v(ax, 0, W, L1d, L1d + 1.95, "W")
    _callout(ax, C + T, (C + L2d) / 2.0, "T", "", angle=12, dist=1.5)

    # The composite path sets a proper panel title instead, so skip the inline
    # one there rather than stacking two headings.
    if label:
        ax.text(0.5, 1.0, "PLAN VIEW", transform=ax.transAxes, ha="center",
                va="top", fontsize=8, fontweight="bold", color=_LABEL)
    ax.set_xlim(-2.4, L1d + 3.0)
    ax.set_ylim(-2.0, L2d + 1.2)


def _diag_l_headwall() -> bytes:
    """L headwall 2D view: schematic PLAN (left) + the shared D89 TYPICAL
    SECTION (right).  The section is identical to the straight headwall's, so it
    is drawn by the shared _draw_hw_section helper.  Live values from L1, L2, H,
    pipe_qty, pipe_dia_in and the D89 table (A or B by loading case)."""
    L1 = float(_LIVE_PARAMS.get("wall_width_ft", 8.0))
    L2 = float(_LIVE_PARAMS.get("l2_ft", 5.0)) or 5.0
    H  = float(_LIVE_PARAMS.get("wall_height_ft", 5.0))
    nP = int(_LIVE_PARAMS.get("pipe_qty", 0) or 0)
    case = str(_LIVE_PARAMS.get("loading_case", "D89A"))
    H_in = H * 12.0

    try:
        from vistadetail.engine.rules.headwall_rules import _d89_by_height
        row = _d89_by_height(H_in, case)
    except Exception:
        row = {"T": 10, "W": 64, "C": 16, "B": 48, "F": 12, "H": H_in,
               "c_s": "#4", "c_p": 12, "d_s": "#5", "d_p": 8}

    T_in = row["T"]; W_in = row["W"]; C_in = row["C"]; B_in = row["B"]; F_in = row["F"]
    c_sz = row.get("c_s", "#4")
    H_in = float(row.get("H", H_in)); H = H_in / 12.0
    H1_in = H_in + F_in; H1 = H1_in / 12.0   # overall: bottom of footing to top of wall
    T = T_in / 12.0; W = W_in / 12.0; C = C_in / 12.0; B = B_in / 12.0; F = F_in / 12.0
    cov = 2.0 / 12.0; fcov = 3.0 / 12.0
    n_lw = int(H) + 1

    _saved = dict(_DIM_VALUES)
    _DIM_VALUES["C"] = fmt_inches(C_in)
    _DIM_VALUES["B"] = fmt_inches(B_in)
    _DIM_VALUES["W"] = fmt_inches(W_in)
    _DIM_VALUES.setdefault("T", fmt_inches(T_in))
    _DIM_VALUES["H"]  = fmt_inches(H_in)
    _DIM_VALUES["H1"] = fmt_inches(H1_in)
    _DIM_VALUES.setdefault("L1", fmt_inches(L1 * 12.0))
    _DIM_VALUES.setdefault("L2", fmt_inches(L2 * 12.0))

    # Preferred: the schematic PLAN beside the SAME real D89 typical-section
    # overlay the straight headwall uses. It is the identical wall section, so
    # showing a hand-drawn one here and the traced sheet there made the two
    # templates look like different details.
    _ZONES.clear()
    _HOTSPOTS.clear()
    sect = _d89_section_png(case, row, H_in)
    sect_zones = dict(_ZONES)
    sect_spots = list(_HOTSPOTS)
    if sect is not None:
        _ZONES.clear()
        pfig, pax = _fig(7.2, 6.6)
        _draw_l_plan(pax, L1, L2, nP, label=False)
        pax.set_title('"L" HEADWALL  —  PLAN VIEW', fontsize=11,
                      fontweight="bold", color=_OUTLINE, pad=6)
        plan = _to_png(pfig)
        plan_zones = dict(_ZONES)
        _DIM_VALUES.clear()
        _DIM_VALUES.update(_saved)
        return _hstack_pngs(plan, sect,
                            zones_left=plan_zones, zones_right=sect_zones)

    # Fallback (base image missing): the programmatic section, as before.
    fig, (axp, axs) = plt.subplots(1, 2, figsize=(13.5, 6.6),
                                   gridspec_kw={"width_ratios": [1.32, 1.0]})
    for a in (axp, axs):
        a.set_aspect("equal"); a.axis("off"); a.set_facecolor(_BG)
    fig.patch.set_facecolor(_BG)

    _draw_l_plan(axp, L1, L2, nP)

    s = max(min(4.2 / max(W, 1.0), 3.0 / max(H + F, 1.0)), 0.30)
    tx, ty = 0.0, 0.0
    _draw_hw_section(axs, tx, ty, s, T=T, W=W, C=C, B=B, F=F, H=H, H1=H1,
                     F_in=F_in, T_in=T_in, c_sz=c_sz, cov=cov, fcov=fcov, n_lw=n_lw)
    axs.set_xlim(tx - 1.6, tx + W * s + 1.8)
    axs.set_ylim(ty - F * s - 1.6, ty + H * s + 1.0)

    fig.suptitle('"L" HEADWALL  (D89A)', fontsize=12.5, fontweight="bold",
                 color=_TITLE_CLR, y=0.99)

    _DIM_VALUES.clear()
    _DIM_VALUES.update(_saved)
    return _to_png(fig)


def _diag_footing() -> bytes:
    """Plan view of spread footing -- L x W, with D depth callout."""
    L, W = 6.0, 4.5

    fig, ax = _fig(7.0, 5.5)
    ax.set_xlim(-1.2, L + 1.8)
    ax.set_ylim(-1.2, W + 1.5)

    _rect(ax, 0, 0, L, W, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rebar_grid(ax, 0, 0, L, W, nx=6, ny=5, margin=0.2)

    # Column stub (center)
    col_w = L * 0.13
    cx = (L - col_w) / 2
    cy = (W - col_w) / 2
    _rect(ax, cx, cy, col_w, col_w, fc="#a8a8a8", ec=_OUTLINE, lw=1.5, zorder=3)
    ax.text(L / 2, W / 2, "col.", ha="center", va="center", fontsize=7, color="#555", zorder=4)

    _ext_dim_h(ax, 0, L, 0, -0.7, "L")
    _ext_dim_v(ax, 0, W, L, L + 0.7, "W")
    _callout(ax, L * 0.85, W * 0.15, "D", "depth", angle=30, dist=0.8)

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, "SPREAD FOOTING -- PLAN VIEW")

    return _to_png(fig)


# -- Box-culvert detailing helpers ---------------------------------------------

def _haunch_cell(ax, x, y, w, h, ch, fc="white", ec=_OUTLINE, lw=1.5, zorder=3):
    """Draw a box-culvert cell opening with 45° haunches (chamfered corners).
    ch = chamfer leg length. Returns the 8 octagon points."""
    ch = max(0.0, min(ch, w / 2.0, h / 2.0))
    pts = [
        (x + ch, y),       (x + w - ch, y),
        (x + w, y + ch),   (x + w, y + h - ch),
        (x + w - ch, y + h), (x + ch, y + h),
        (x, y + h - ch),   (x, y + ch),
    ]
    ax.add_patch(mpatches.Polygon(pts, closed=True, facecolor=fc,
                                  edgecolor=ec, linewidth=lw, zorder=zorder))
    return pts


def _mat_rect(ax, x, y, w, h, color=_REBAR, lw=1.0, zorder=5):
    """Closed square rebar loop (outer mat, just inside the outer face)."""
    ax.add_patch(mpatches.Rectangle((x, y), w, h, facecolor="none",
                                    edgecolor=color, linewidth=lw, zorder=zorder))


def _mat_haunch_loop(ax, x, y, w, h, ch, off, color=_REBAR, lw=1.0, zorder=5):
    """Octagon rebar loop offset `off` outward from a haunched cell — the inner
    mat that wraps the cell opening and follows the haunches."""
    x -= off; y -= off; w += 2 * off; h += 2 * off
    c = max(0.0, min(ch + off, w / 2.0, h / 2.0))
    pts = [
        (x + c, y),       (x + w - c, y),
        (x + w, y + c),   (x + w, y + h - c),
        (x + w - c, y + h), (x + c, y + h),
        (x, y + h - c),   (x, y + c), (x + c, y),
    ]
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, zorder=zorder)


def _wall_ticks(ax, x0, y0, x1, y1, n=4, size=0.07, color=_REBAR, lw=0.9, zorder=5):
    """Short transverse rebar ticks along a face (bars running into the page)."""
    if n < 1:
        return
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length  # unit normal
    for i in range(1, n + 1):
        t = i / (n + 1)
        cx, cy = x0 + dx * t, y0 + dy * t
        ax.plot([cx - nx * size, cx + nx * size],
                [cy - ny * size, cy + ny * size],
                color=color, lw=lw, zorder=zorder)


def _draw_box_cell(ax, ox, oy, T_left, T_bot, Sp, Hp, T1p, T2p, T3p):
    """Render one detailed box-culvert cell: concrete walls (hatched), haunched
    opening, hydraulics fill, and inner + outer rebar mats. Origin (ox,oy) is the
    bottom-left of the surrounding concrete block for this cell."""
    cell_x, cell_y = ox + T_left, oy + T_bot
    ch = min(0.9 * min(T1p, T2p, T3p), 0.22 * Sp, 0.22 * Hp)
    clr = max(min(T1p, T2p, T3p) * 0.30, 0.05)

    # haunched opening (white) over the concrete block
    _haunch_cell(ax, cell_x, cell_y, Sp, Hp, ch, fc="white", ec=_OUTLINE, lw=1.5)

    # inner mat — wraps the cell, follows the haunches
    _mat_haunch_loop(ax, cell_x, cell_y, Sp, Hp, ch, clr, lw=1.1)
    # tick bars (distribution steel) in each wall/slab between the two mats
    _wall_ticks(ax, cell_x - clr, cell_y, cell_x - clr, cell_y + Hp, n=4)          # L wall
    _wall_ticks(ax, cell_x + Sp + clr, cell_y, cell_x + Sp + clr, cell_y + Hp, n=4)  # R wall
    _wall_ticks(ax, cell_x, cell_y + Hp + clr, cell_x + Sp, cell_y + Hp + clr, n=5)  # top
    _wall_ticks(ax, cell_x, cell_y - clr, cell_x + Sp, cell_y - clr, n=5)            # bottom
    return ch, clr


def _d80_row(span_ft: float, height_ft: float, cover_ft: int):
    """The D80 table row for a span/height/cover, nearest height within the
    span and cover class when the exact cell is not tabulated."""
    try:
        from vistadetail.engine.rules.box_culvert_rules import _D80
    except Exception:
        return None
    ck = 20 if cover_ft > 10 else 10
    row = _D80.get((int(span_ft), int(height_ft), ck))
    if row is None:
        cands = [k for k in _D80 if k[0] == int(span_ft) and k[2] == ck]
        if cands:
            row = _D80[min(cands, key=lambda k: abs(k[1] - height_ft))]
    return row


def _fmt_dim(total_in) -> str:
    """fmt_inches for a dimension written on a drawing, with the zero inch a
    detailer writes before a bare fraction: 12.5" reads 1'-0 1/2", not
    1'-1/2". (fmt_inches itself drops the 0; it also feeds barlists and
    exports, so it is left alone and only the D80 drawings use this.)"""
    import re
    s = fmt_inches(total_in)
    m = re.fullmatch(r"(\d+)'-(\d+/\d+)\"", s)
    return f"{m.group(1)}'-0 {m.group(2)}\"" if m else s


# The paving-notch D80 base (Singleboxculvertdrawings.png) is the same trace
# as the plain small-span base, pixel for pixel in the slabs and walls, but
# its bottom chain stops after T2: the S/2 dimension line and its right
# extension line were not traced, so the S/2 value floated. These are the
# plain base's own, measured off its ink (axes fractions, y up): the S/2 line
# from the shared T2/S2 extension line to the cut end, and the extension line
# down from the invert soffit. Keyed by file so the plain base, which draws
# them itself, is never drawn over.
_D80_BASE_MISSING_DIMS = {
    "Singleboxculvertdrawings.png": {
        "S2": dict(x0=0.456, x1=0.748, y=0.077, ext_x=0.748, ext_y=(0.235, 0.057)),
    },
}


# Where each D80 base leaves its dimension slots blank, in axes fractions
# (y up). The two 1679 x 1780 bases (plain small-span, small-span with the
# paving notch) are the same trace; the 3508 x 4961 10-14 ft bases are a
# different, mirrored trace (wall on the RIGHT, centre line dashed on the
# left). Slots the base prints itself (the 6" tail) are not repeated. Every
# value comes off the D80 table for the live span/height/cover, so the
# section reads with the job's numbers instead of empty arrows.
_D80_LAYOUTS = {
    "small": {"B": [(0.510, 0.930)], "T1": (0.850, 0.862, 90), "T3": (0.850, 0.270, 90),
              "T2": (0.417, 0.042, 0), "S2": (0.603, 0.084, 0), "caption": (0.02, 0.16)},
    # The plain small-span Complete Typical Section (no-haunch-bar base) also
    # dimensions the INVERT a-bar's B: the upper of its two bottom dimension
    # lines runs from the outer wall-bar line to the invert a-bar's end, the
    # mirror of the roof's B. It was left blank; Dane wrote the B value on
    # both (9-14 markup, HPSCAN_20260914044237792). The paving-notch base
    # shares "small" but has no such slot, so it keeps the layout above.
    "small-plain": {"B": [(0.510, 0.930), (0.498, 0.146)], "T1": (0.850, 0.862, 90),
                    "T3": (0.850, 0.270, 90), "T2": (0.417, 0.042, 0),
                    "S2": (0.603, 0.084, 0), "caption": (0.02, 0.16)},
    # 10-14 ft slots, traced on the Caltrans D80 "SPANS 10' THRU 14'" panel
    # (2026-09-19): top B runs from the roof a-bar's end line to the outside
    # face, bottom B likewise for the invert a-bar; S/4 runs from the centre
    # line to the i-bar layout line at mid-height (the stretch from there to
    # the inside face is the "#4 @ 12 Max" zone, an annotation, not a
    # dimension, so it stays blank); S/2 and T2 chain along the bottom; the
    # two 6" details (roof corner, wall-bar tail below the const. joint) are
    # fixed plan geometry.
    "10-14": {"B": [(0.520, 0.812), (0.510, 0.242)], "T1": (0.170, 0.760, 90),
              "T3": (0.160, 0.303, 90), "T2": (0.620, 0.170, 0), "S2": (0.400, 0.192, 0),
              "S4": (0.298, 0.655, 0), "fixed": [(0.690, 0.748, 0, '6"'), (0.712, 0.334, 90, '6"')],
              "caption": (0.03, 0.96)},
}


def _d80_live_png(filename: str, layout: str, span_ft: float, height_ft: float,
                  cover_ft: int, *, zones=None, legacy_zones: bool = False,
                  title: str = "COMPLETE TYPICAL SECTION (D80)") -> bytes | None:
    """A D80 single-box base with the live T1 / T2 / T3 / B / S/2 values
    written into its blank dimension slots, plus the S / H / cover caption
    (each a clickable input). Returns None when the base is missing or blank
    or the D80 table has no row for the job, so the caller falls back.

    ``zones`` are ink-spec bar anchors for this base (web/ink_anchors.py);
    ``legacy_zones`` registers the typed half-section anchors the paving
    notch view has always carried.
    """
    from pathlib import Path as _Path
    base = _Path(__file__).parent.parent / "static" / "diagrams" / filename
    if not base.exists():
        return None
    row = _d80_row(span_ft, height_ft, cover_ft)
    if row is None:
        return None
    img = _load_base_image(base)
    try:
        if int(img[..., :3].min()) >= 250:            # blank/white placeholder export
            return None
    except Exception:
        pass
    L = _D80_LAYOUTS[layout]

    ih, iw = img.shape[0], img.shape[1]
    fig, ax = plt.subplots(figsize=(8.5, 8.5 * ih / iw))
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    # A title across the top, like every other section base: the PDF sheet
    # crops the first ink block from the top as the title band, and without
    # one it was cropping the B dimension instead.
    ax.set_title(title, fontsize=12, fontweight="bold", color=_LABEL, pad=8)

    def _val(x, y, txt, *, fs, rot=0):
        ax.text(x, y, txt, transform=ax.transAxes, ha="center", va="center",
                rotation=rot, rotation_mode="anchor", fontsize=fs, color=_LABEL,
                fontweight="bold", zorder=6,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.95))

    # B sits above its dimension line; the T's carry their letter with the value.
    for (bx, by) in L["B"]:
        _val(bx, by, f"B = {_fmt_dim(row['B'])}", fs=10)
    for key in ("T1", "T2", "T3"):
        x, y, rot = L[key]
        _val(x, y, f"{key} = {_fmt_dim(row[key])}", fs=9, rot=rot)
    x, y, rot = L["S2"]
    _val(x, y, f"S/2 = {_fmt_dim(span_ft * 6)}", fs=9, rot=rot)
    if "S4" in L:
        x, y, rot = L["S4"]
        _val(x, y, f"S/4 = {_fmt_dim(span_ft * 3)}", fs=9, rot=rot)
    for (x, y, rot, txt) in L.get("fixed", ()):
        _val(x, y, txt, fs=9, rot=rot)
    # Dimension lines the base itself is missing (its value is written above
    # in the same slot): the plain base's own ink, re-drawn where it belongs.
    for d in _D80_BASE_MISSING_DIMS.get(filename, {}).values():
        ax.plot([d["ext_x"], d["ext_x"]], list(d["ext_y"]), color="black",
                lw=0.7, zorder=4, transform=ax.transAxes)
        ax.annotate("", xy=(d["x0"], d["y"]), xytext=(d["x1"], d["y"]),
                    xycoords="axes fraction", textcoords="axes fraction", zorder=4,
                    arrowprops=dict(arrowstyle="<|-|>", color="black", lw=0.7,
                                    mutation_scale=9, shrinkA=0, shrinkB=0))

    if legacy_zones:
        # ---- Bar-tag zones (small-span trace) ----
        # The base is a HALF section: one wall on the left, roof and invert
        # running right to the cut line. Geometry read off the dimension
        # slots -- T2 at x=0.420 fixes the wall, T1 at y=0.862 the roof, T3
        # at y=0.270 the invert.
        zone(ax, "wall_face_out",  0.393, 0.56, frac=True)
        zone(ax, "wall_face_in",   0.447, 0.56, frac=True)
        zone(ax, "wall_perimeter", 0.420, 0.70, frac=True)
        zone(ax, "wall_mid",       0.420, 0.42, frac=True)
        zone(ax, "deck",           0.720, 0.862, frac=True)
        zone(ax, "deck_soffit",    0.720, 0.822, frac=True)
        zone(ax, "floor",          0.720, 0.278, frac=True)
    if zones:
        _register_ink_zones(ax, img, zones)
    # Split into three lines so each is separately clickable. The B/T1/T2/T3
    # values above come off the D80 table and are NOT inputs, so they stay
    # fixed text -- only span, height and cover are things a user can set.
    cx, cy = L["caption"]
    for i, (fld, lbl, txt, val) in enumerate((
            ("span_ft",  "Span",        f"SPAN S = {_fmt_dim(span_ft*12)}",
             _fmt_dim_value("span_ft", span_ft)),
            ("height_ft", "Height",     f"H = {_fmt_dim(height_ft*12)}",
             _fmt_dim_value("height_ft", height_ft)),
            ("max_earth_cover_ft", "Max earth cover",
             f"Cover = {int(cover_ft)}'-0\"", f"{int(cover_ft)}"))):
        _hot(ax, cx, cy - i * 0.042, txt,
             _hs(fld, label=lbl, value=val),
             transform=ax.transAxes, ha="left", va="top", fontsize=9,
             color=_LABEL, fontweight="bold", zorder=6)
    return _to_png(fig)


def _d80_section_png(span_ft: float, height_ft: float, cover_ft: int) -> bytes | None:
    """The paving-notch corner detail (small-span trace) with live values."""
    return _d80_live_png("Singleboxculvertdrawings.png", "small", span_ft, height_ft,
                         cover_ft, legacy_zones=True, title="PAVING NOTCH DETAIL (D80)")


def _diag_box_culvert() -> bytes:
    """D80 single box culvert — full matplotlib cross-section overview."""
    span_ft   = float(_LIVE_PARAMS.get("span_ft",   8.0))
    height_ft = float(_LIVE_PARAMS.get("height_ft", 6.0))
    cover_ft  = int(_LIVE_PARAMS.get("max_earth_cover_ft", 10))

    T1_in, T2_in, T3_in = 9.5, 8.5, 8.5
    try:
        from vistadetail.engine.rules.box_culvert_rules import _D80
        ck = 20 if cover_ft > 10 else 10
        row = _D80.get((int(span_ft), int(height_ft), ck))
        if row:
            T1_in, T2_in, T3_in = row["T1"], row["T2"], row["T3"]
    except Exception:
        pass

    T1, T2, T3 = T1_in/12, T2_in/12, T3_in/12
    S, H = span_ft, height_ft

    max_dim = max(S + 2*T2, H + T1 + T3, 1.0)
    sc = 5.5 / max_dim
    Sp, Hp = S*sc, H*sc
    T1p, T2p, T3p = T1*sc, T2*sc, T3*sc
    total_w, total_h = Sp + 2*T2p, Hp + T1p + T3p

    fig, ax = _fig(8.5, 7.0)
    ox, oy = 1.5, 1.5
    ax.set_xlim(ox - 1.8, ox + total_w + 2.2)
    ax.set_ylim(oy - 1.8, oy + total_h + 1.8)

    # Concrete block (hatched) + detailed haunched cell with rebar mats
    _rect(ax, ox, oy, total_w, total_h, fc=_CONCRETE, ec=_OUTLINE, lw=2.5,
          hatch=_HATCH)
    ch, clr = _draw_box_cell(ax, ox, oy, T2p, T3p, Sp, Hp, T1p, T2p, T3p)
    # Outer mat — closed loop just inside the outer face
    _mat_rect(ax, ox+clr, oy+clr, total_w-2*clr, total_h-2*clr, lw=1.1)

    _dim_h(ax, ox+T2p, ox+T2p+Sp, oy+T3p+Hp*0.5,
           f"S = {_fmt_dim_value('span_ft', span_ft)}", gap=-0.28, fontsize=10, below=True,
           spot=_hs("span_ft", label="Span",
                    value=_fmt_dim_value('span_ft', span_ft)))
    _dim_v(ax, oy+T3p, oy+T3p+Hp, ox+T2p+Sp+T2p+0.32,
           f"H = {_fmt_dim_value('height_ft', height_ft)}", fontsize=10,
           spot=_hs("height_ft", label="Height",
                    value=_fmt_dim_value('height_ft', height_ft)))

    _hot(ax, ox+total_w*0.5, oy+total_h+1.2,
            f"Max Earth Cover = {cover_ft}'-0\"",
            _hs('max_earth_cover_ft', label='Max earth cover', value=str(cover_ft)),
            ha="center", fontsize=9.5, color=_LABEL, fontweight="bold")

    _axes_compass(ax, ox-1.5, oy-1.4)
    _title(ax, "SINGLE BOX CULVERT  (D80)")
    # Anchor shop-drawing tags to the restored full-section geometry.
    zone(ax, 'wall_face_out', ox + clr, oy + T3p + Hp * .5)
    zone(ax, 'wall_face_in', ox + T2p - clr, oy + T3p + Hp * .5)
    zone(ax, 'wall_perimeter', ox + T2p / 2, oy + T3p + Hp * .7)
    zone(ax, 'wall_mid', ox + T2p / 2, oy + T3p + Hp * .3)
    zone(ax, 'deck', ox + T2p + Sp * .65, oy + total_h - clr)
    zone(ax, 'deck_soffit', ox + T2p + Sp * .65, oy + T3p + Hp + clr)
    zone(ax, 'floor', ox + T2p + Sp * .65, oy + clr)
    return _to_png(fig)


def _crop_to_ink(img, margin: float = 0.02):
    """Crop a base drawing to its ink bounding box (+margin) so a drawing that
    sits in a large blank sheet fills the rendered frame."""
    try:
        import numpy as _np
        dark = (img[..., :3].min(axis=2) < 200)
        rows = _np.where(dark.any(axis=1))[0]
        cols = _np.where(dark.any(axis=0))[0]
        if not len(rows) or not len(cols):
            return img
        r0, r1, c0, c1 = rows[0], rows[-1], cols[0], cols[-1]
        mr = int(margin * (r1 - r0)); mc = int(margin * (c1 - c0))
        return img[max(0, r0 - mr):min(img.shape[0], r1 + mr),
                   max(0, c0 - mc):min(img.shape[1], c1 + mc)]
    except Exception:
        return img


# D81 4'-8' typical section anchors, in fractions of the base CROPPED to its
# ink. Shared by the live-dimension overlay and the plain 4-8 ft page, whose
# two base PNGs are pixel-identical traces (checked 2026-11-10).
_D81_ZONES = [
    ("wall_face_out",  ("vline",  0.151, 0.55, 0.008, "from:left")),
    ("wall_face_in",   ("vline",  0.187, 0.55, 0.008, "from:right")),
    # a dot in the lower third: at mid-height its leader ran alongside the
    # outer b-bar's (wall_face_out, y 0.55) and grazed that tag
    ("wall_perimeter", ("dot_in", 0.145, 0.28, 0.165, 0.42, "mid", "from:left")),
    ("wall_center",    ("vline",  0.883, 0.55, 0.008, "from:left")),
    ("deck_f_long",    ("hline",  0.556, 0.821, 0.008, "from:above")),
    ("deck",           ("hline",  0.556, 0.792, 0.008, "from:below")),
    ("deck_i",         ("dot_in", 0.44, 0.788, 0.76, 0.803, -1, "from:below")),
    ("floor",          ("hline",  0.556, 0.214, 0.008, "from:above")),
    # called from inside the barrel: from below, the leader crossed the Bm
    # dimension and the tag landed on the SPAN S line
    ("floor_i",        ("dot_in", 0.40, 0.172, 0.76, 0.196, -1, "from:above")),
]


def _d81_floor_i_on_dot(ax, img, dots, *, frac: bool) -> None:
    """Re-register the invert i-bar anchor so its arrow ends ON the dot.

    The sheet's dot-edge offset (pdf_shopdrawings DOT_EDGE_PT, shared by every
    sheet) is sized for typical section dots; the D81 i-bar dots are about
    half that, so the tip stopped in the air above the dot. Registering the
    same resolved centre with no dot kind ends the arrow at the centre, on
    the dot, without touching the shared constant (2026-11-11)."""
    from web import ink_anchors as _ia
    spec = dict(_D81_ZONES)["floor_i"]
    pt = _ia.resolve(img, dots, spec)
    if pt is not None:
        zone(ax, "floor_i", pt[0], pt[1], frac=frac, approach=_ia.approach_of(spec))


def _d81_section_png(span_ft: float, height_ft: float, cover_ft: int) -> bytes | None:
    """Double box culvert typical section (half-section at the ℄ RCB): overlay
    live B / Bm / SPAN S / T1 / H / T3 onto the real D81 CNSTRUCT drawing, with
    T2 + cover in the corner. Returns None (caller falls back to the programmatic
    cross-section) when the base image is missing/blank or no D81 row matches.

    Positions are image-normalized coords calibrated to
    static/diagrams/Doubleboxculvertdrawing.png after cropping to the ink bounds.
    """
    from pathlib import Path as _Path
    base = _Path(__file__).parent.parent / "static" / "diagrams" / "Doubleboxculvertdrawing.png"
    if not base.exists():
        return None
    try:
        from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE
    except Exception:
        return None
    ck = 20 if cover_ft > 10 else 10
    row = _D81_TABLE.get((int(span_ft), int(height_ft), ck))
    if row is None:                                   # nearest height within span+cover
        cands = [k for k in _D81_TABLE if k[0] == int(span_ft) and k[2] == ck]
        if cands:
            row = _D81_TABLE[min(cands, key=lambda k: abs(k[1] - height_ft))]
    if row is None:
        return None

    img = _load_base_image(base)
    try:
        if int(img[..., :3].min()) >= 250:            # blank/white placeholder export
            return None
    except Exception:
        pass
    img = _crop_to_ink(img)

    # Shade the concrete gray to match the other diagrams. The invert slopes
    # (48:1), so instead of fixed rectangles we fill the light pixels lying
    # BETWEEN the member's own outlines — scanning columns for the horizontal
    # slabs (follows the slope) and a plain band for the walls. Black linework
    # and rebar are left untouched.
    try:
        import numpy as _np
        img = _np.array(img, dtype=_np.uint8, copy=True)
        _ih, _iw = img.shape[0], img.shape[1]
        _C = (212, 212, 212)                                   # == _CONCRETE

        def _band(x0, x1, y0, y1):
            return img[int((1 - y1) * _ih):int((1 - y0) * _ih),
                       int(x0 * _iw):int(x1 * _iw)]

        def _fill_between_cols(x0, x1, y0, y1):
            sub = _band(x0, x1, y0, y1)
            dk = sub[..., :3].min(axis=2) < 150
            for j in range(sub.shape[1]):
                idx = _np.where(dk[:, j])[0]
                if len(idx) < 2:
                    continue
                seg = sub[idx[0]:idx[-1] + 1, j]
                seg[seg.min(axis=1) > 205] = _C

        def _fill_rect(x0, x1, y0, y1):
            sub = _band(x0, x1, y0, y1)
            sub[sub[..., :3].min(axis=2) > 205] = _C

        _fill_between_cols(0.140, 0.888, 0.775, 0.840)         # top slab
        _fill_between_cols(0.140, 0.888, 0.148, 0.242)         # invert slab (sloped)
        # Walls run a touch past the slab faces so the corners close cleanly.
        _fill_rect(0.140, 0.201, 0.215, 0.793)                 # outer wall
        _fill_rect(0.871, 0.890, 0.215, 0.793)                 # center wall (cut at ℄)
    except Exception:
        pass

    ih, iw = img.shape[0], img.shape[1]
    fig, ax = plt.subplots(figsize=(9.2, 9.2 * ih / iw))
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
    # Axes runs wider than the image to leave a right margin for T1/T3.
    ax.set_xlim(-0.02, 1.15); ax.set_ylim(-0.03, 1.03); ax.axis("off")
    ax.set_title("TYPICAL SECTION  —  DOUBLE BOX CULVERT (D81)",
                 fontsize=12, fontweight="bold", color=_LABEL, pad=6)

    # Data coords: the base image sits at extent [0,1], so the calibrated
    # image-normalized positions map straight through.
    def _val(x, y, txt, *, fs=9, rot=0, ha="center", spot=None):
        _d = _hot if spot else (lambda a, *r, **k: a.text(*r, **k))
        _a = (ax, x, y, txt) + ((spot,) if spot else ())
        _d(*_a, ha=ha, va="center", rotation=rot, rotation_mode="anchor",
                fontsize=fs, color=_LABEL, fontweight="bold", zorder=6,
                bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.95))

    B  = fmt_inches(row["B_in"]); Bm = fmt_inches(row["Bm_in"])
    T1 = fmt_inches(row["T1"]);   T2 = fmt_inches(row["T2"]); T3 = fmt_inches(row["T3"])

    # B/Bm sit just clear of their dimension lines (up on top, down on the
    # bottom) so the line reads through; H and SPAN S stay on their lines.
    _val(0.262, 0.902, f"B = {B}")                    # top-slab band, outer wall
    _val(0.810, 0.902, f"Bm = {Bm}")                  # top-slab band, center wall
    _val(0.267, 0.100, f"B = {B}")                    # invert band, outer wall
    _val(0.810, 0.086, f"Bm = {Bm}")                  # invert band, center wall
    _val(0.534, 0.028, f"SPAN  S = {fmt_inches(span_ft*12)}", fs=10,
         spot=_hs("span_ft", label="Span",
                  value=_fmt_dim_value("span_ft", span_ft)))
    _val(0.170, -0.008, f"T2 = {T2}", fs=9)           # outer wall, left segment of the
                                                      # bottom row (|T2|<- SPAN S ->|)
    _val(1.005, 0.801, f"T1 = {T1}", ha="left")       # roof (right of its dim line)
    _val(1.005, 0.188, f"T3 = {T3}", ha="left")       # invert (right of its dim line)
    _val(0.968, 0.500, f"H = {fmt_inches(height_ft*12)}", fs=10, rot=90,
         spot=_hs("height_ft", label="Height",
                  value=_fmt_dim_value("height_ft", height_ft)))

    # ---- Bar-tag zones ----
    # One cell of the pair: outer wall left, CENTER wall at the dashed
    # centreline right. T2 at x=0.170 fixes the outer wall, T1 at y=0.801 the
    # roof, T3 at y=0.188 the invert, and the Bm bands at x=0.810 sit against
    # the center wall.
    # PROPOSAL (2026-09-19, awaiting Waldo's physical check): ink-resolved
    # anchors on the steel the D81 4'-8' panel names, one per family.
    #   roof:   LONG "f" = the top bar line; "a" U-bar = the lower roof line
    #           (hooked at the outer wall); "i"/#4 @ 12 = the lower dot row.
    #   invert: "a" = the upper invert line; "i" = the lower dot row.
    #   walls:  "b" = outer wall outer line, "e" = outer wall inner line,
    #           center wall = its bar line at the cut ("h" on the plan).
    #   wall longitudinals (#4 @ 12 Max) = the outer wall's dot column.
    # The page is mostly margin: at the display size the section's dots are
    # 3-4 px and the dot pass loses them, so find them on a 2x load (same
    # ink bounds, same fractions).
    try:
        _hi = _crop_to_ink(_load_base_image(base, max_px=3300))
        _dots = _find_dots(_hi)
    except Exception:
        _dots = None
    # frac=False: the image fills DATA [0,1] but the axes run -0.02..1.15 (the
    # T1/T3 margin), so axes fractions would land every tip off its bar.
    _register_ink_zones(ax, img, _D81_ZONES, frac=False, dots=_dots)
    _d81_floor_i_on_dot(ax, img, _dots, frac=False)

    # Fixed detailing dimensions off the D81 sheet — plan constants, NOT table
    # values: the two 1'-0" bar extensions (top left), the 6" fillet (bottom
    # left), and the 3" half center-wall at the ℄ (bottom right).
    _val(0.030, 0.793, "1'-0\"", fs=8.5, rot=90)
    _val(0.030, 0.723, "1'-0\"", fs=8.5, rot=90)
    _val(0.073, 0.251, "6\"",    fs=8.5, rot=90)
    _val(0.918, 0.050, "3\"",    fs=8.5)
    ax.text(0.0, 1.0, f"Cover = {int(cover_ft)}'-0\"", transform=ax.transAxes,
            ha="left", va="top", fontsize=9, color=_LABEL, fontweight="bold", zorder=6)
    return _to_png(fig)


def _diag_double_box_culvert() -> bytes:
    """D81 double box culvert — full matplotlib cross-section overview."""
    span_ft   = float(_LIVE_PARAMS.get("span_ft",   8.0))
    height_ft = float(_LIVE_PARAMS.get("height_ft", 6.0))
    cover_ft  = int(_LIVE_PARAMS.get("max_earth_cover_ft", 10))

    T1_in, T2_in, T3_in = 9.5, 8.5, 10.5
    try:
        from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE
        ck = 20 if cover_ft > 10 else 10
        row = _D81_TABLE.get((int(span_ft), int(height_ft), ck))
        if row:
            T1_in, T2_in, T3_in = row["T1"], row["T2"], row["T3"]
    except Exception:
        pass

    T1, T2, T3 = T1_in/12, T2_in/12, T3_in/12
    S, H = span_ft, height_ft

    max_dim = max(2*S + 3*T2, H + T1 + T3, 1.0)
    sc = 7.5 / max_dim
    Sp, Hp = S*sc, H*sc
    T1p, T2p, T3p = T1*sc, T2*sc, T3*sc
    total_w = 2*Sp + 3*T2p
    total_h = Hp + T1p + T3p

    fig, ax = _fig(11.0, 7.0)
    ox, oy = 1.5, 1.5
    ax.set_xlim(ox - 1.8, ox + total_w + 2.8)
    ax.set_ylim(oy - 1.8, oy + total_h + 1.8)

    # Full concrete block (hatched) spanning both barrels + shared center wall
    _rect(ax, ox, oy, total_w, total_h, fc=_CONCRETE, ec=_OUTLINE, lw=2.5,
          hatch=_HATCH)
    # Left + right haunched cells with rebar mats
    ch, clr = _draw_box_cell(ax, ox, oy, T2p, T3p, Sp, Hp, T1p, T2p, T3p)
    _draw_box_cell(ax, ox+Sp+T2p, oy, T2p, T3p, Sp, Hp, T1p, T2p, T3p)
    # Outer mat — closed loop just inside the outer face of the whole block
    _mat_rect(ax, ox+clr, oy+clr, total_w-2*clr, total_h-2*clr, lw=1.1)

    # Centerline tick
    cx_ctr = ox + Sp + 1.5*T2p
    ax.plot([cx_ctr, cx_ctr], [oy+total_h, oy+total_h+0.45], "--", color="#555", lw=0.8)
    ax.text(cx_ctr, oy+total_h+0.55, "¢ RCB", ha="center", fontsize=7, color="#555")

    _dim_h(ax, ox+T2p, ox+T2p+Sp, oy+T3p+Hp*0.5,
           f"S = {_fmt_dim_value('span_ft', span_ft)}", gap=-0.28, fontsize=10, below=True,
           spot=_hs("span_ft", label="Span",
                    value=_fmt_dim_value('span_ft', span_ft)))
    _dim_v(ax, oy+T3p, oy+T3p+Hp, ox+total_w+0.38,
           f"H = {_fmt_dim_value('height_ft', height_ft)}", fontsize=10,
           spot=_hs("height_ft", label="Height",
                    value=_fmt_dim_value('height_ft', height_ft)))

    ax.text(ox+total_w*0.5, oy+total_h+1.2,
            f"Max Earth Cover = {cover_ft}'-0\"",
            ha="center", fontsize=9.5, color=_LABEL, fontweight="bold")

    _axes_compass(ax, ox-1.5, oy-1.4)
    _title(ax, "DOUBLE BOX CULVERT  (D81)")
    return _to_png(fig)


def _diag_retaining_wall() -> bytes:
    """Cross-section of cantilever retaining wall -- H stem, L footing."""
    H, L, D, T = 5.0, 4.5, 0.5, 0.4
    stem_x = 1.0

    fig, ax = _fig(7.0, 6.5)
    ax.set_xlim(-1.5, L + 2.0)
    ax.set_ylim(-1.2, H + D + 1.2)

    # Footing
    _rect(ax, 0, 0, L, D, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    # Stem
    _rect(ax, stem_x, D, T, H, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)

    # Soil fill (behind stem)
    _rect(ax, stem_x + T, D, L - stem_x - T - 0.05, H * 0.7,
          fc=_SOIL, ec=_SOIL, lw=0.6, hatch="....", zorder=1)
    ax.text(stem_x + T + (L - stem_x - T) * 0.5, D + H * 0.35, "soil",
            ha="center", fontsize=7, color=_DIM, style="italic")

    # Rebar (vertical in stem)
    for xi in [stem_x + 0.08, stem_x + T - 0.08]:
        ax.plot([xi, xi], [D + 0.1, D + H - 0.1], color=_REBAR, lw=1.2, zorder=4)
    # Rebar (horizontal in footing)
    for yi in [D * 0.25, D * 0.75]:
        ax.plot([0.1, L - 0.1], [yi, yi], color=_REBAR, lw=1.0, zorder=4)

    _ext_dim_v(ax, D, D + H, L, L + 0.8, "H")
    _ext_dim_h(ax, 0, L, 0, -0.7, "L")

    _axes_compass(ax, -1.2, -1.0)
    _title(ax, "RETAINING WALL -- CROSS SECTION")

    return _to_png(fig)


def _diag_caltrans_retaining_wall() -> bytes:
    """TYPICAL SECTION of a Caltrans Retaining Wall Type 1 (B3-1A/B/C).

    Preferred: overlay live H/T/C/B/W/F values onto the real B3-1A standard-plan
    drawing (same source as the A/B/C wingwall stem). Falls back to a
    programmatic reinforced section only if the base image is missing."""
    p = _LIVE_PARAMS or {}

    def _num(v, d):
        try:
            return float(str(v).replace('"', "").split("'")[0]) if v not in (None, "") else d
        except (ValueError, TypeError):
            return d

    _case_raw = str(p.get("wall_case", "case_1")).strip().lower()
    _case = int(_case_raw.rsplit("_", 1)[-1]) if _case_raw and _case_raw[-1].isdigit() else 1
    _case = _case if _case in (1, 2, 3) else 1
    png = _b3_1_section_png(_case, _num(p.get("design_h_ft"), 10.0))
    if png is not None:
        return png

    def _batter(s):
        try:
            a, b = str(s).split(":")
            return float(a) / float(b)
        except Exception:
            return 0.5 / 12.0

    case_raw = str(p.get("wall_case", "case_1")).strip().lower()
    case = int(case_raw.rsplit("_", 1)[-1]) if case_raw and case_raw[-1].isdigit() else 1
    case = case if case in (1, 2, 3) else 1
    H_ft = _num(p.get("design_h_ft"), 10.0)
    shear_key = str(p.get("shear_key", "no")).strip().lower() in ("yes", "true", "1")

    # Real section dims (ft) from the B3-1 table, or a representative fallback.
    row = None
    try:
        from vistadetail.engine.wingwall_tables import lookup_case_row
        row = lookup_case_row(case, H_ft)
    except Exception:
        row = None
    if row:
        T = row["T"] / 12.0; F = row["F"] / 12.0; C = row["C"] / 12.0
        B = row["B"] / 12.0; W = row["W"] / 12.0
        Tb = T + _batter(row.get("batter")) * H_ft
        h1 = (row.get("h1") or 0) / 12.0
        h2 = (row.get("h2") or 0) / 12.0
        has_b = row.get("b") is not None
        design_h = row["design_h_ft"]
        c_size, d_size = row.get("c", "#6"), row.get("d", "#6")
        batter_txt = str(row.get("batter", ""))
    else:
        T = 0.96; F = 1.4; C = max(0.9, 0.15 * H_ft); Tb = T + 0.5
        W = C + Tb + max(1.2, 0.4 * H_ft); B = W - C
        h1 = h2 = 0.0; has_b = H_ft >= 20; design_h = H_ft
        c_size = d_size = "#6"; batter_txt = "0.5:12"
    H = H_ft
    key_d = {1: (8 if H_ft <= 14 else 12), 2: (12 if H_ft <= 8 else 15),
             3: (8 if H_ft <= 10 else 12 if H_ft <= 26 else 15)}[case] / 12.0

    # Layout: toe face (front) at x=C, heel end at x=W. Vertical: footing 0..F,
    # wall top at F+H. Scale tall walls down so the section stays legible; the
    # batter's horizontal run scales with it so the stem never leans absurdly.
    vscale = 1.0 if H <= 14 else 14.0 / H
    zt = F + H * vscale
    Tb_vis = T + (Tb - T) * vscale
    cov = 0.18

    fig, ax = _fig(7.6, 8.4)
    ax.set_xlim(-2.2, W + 2.8)
    ax.set_ylim(-1.7, zt + 2.1)

    # \u2500\u2500 Concrete: footing + battered stem \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    _rect(ax, 0, 0, W, F, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    stem = [(C, F), (C + Tb_vis, F), (C + T, zt), (C, zt)]
    ax.add_patch(plt.Polygon(stem, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                             lw=2.0, zorder=2))
    if shear_key:
        kx = W * (2.0 / 3.0)
        _rect(ax, kx - 0.18, -key_d, 0.36, key_d, fc=_CONCRETE, ec=_OUTLINE, lw=1.4)

    # \u2500\u2500 Backfill hatch against the battered back face \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    soil_x = C + Tb_vis
    _rect(ax, soil_x + 0.02, F, W - soil_x - 0.04, H * vscale * 0.72,
          fc=_SOIL, ec=_SOIL, lw=0.5, hatch="....", zorder=1)
    ax.text((soil_x + W) / 2, F + H * vscale * 0.34, "backfill", ha="center",
            fontsize=7, color="#555", style="italic", zorder=1)

    # \u2500\u2500 Reinforcing steel (schematic, per the engine) \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    def bar(x0, y0, x1, y1, lw=1.6, dash=False):
        ax.plot([x0, x1], [y0, y1], color=_REBAR, lw=lw, zorder=5,
                ls=(0, (5, 3)) if dash else "-", solid_capstyle="round")

    # c-bar: Type 13 along the battered back face with a 90 deg foot (R=9")
    # into the footing bottom mat toward the toe.
    cbx_top, cbx_bot = C + T - cov, C + Tb_vis - cov
    c_top = zt if not (h2 and vscale == 1.0) else F + h2
    c_top = min(c_top, zt)
    bar(cbx_bot, F + cov, cbx_top, c_top, lw=1.8)          # up the stem
    bar(cbx_bot, F + cov, C + 0.5, F + cov, lw=1.8)        # 90 deg foot -> toe
    _callout(ax, cbx_bot, F + cov, "R", "9\"", angle=-60, dist=0.55)

    # short-c: doubles the low-zone verticals up to h1 (where tabulated)
    if h1:
        h1_vis = F + min(h1, H) * vscale
        sx = cbx_bot - 0.16
        bar(sx, F + cov, C + T - cov - 0.16, h1_vis, lw=1.3)
        bar(sx, F + cov, C + 0.55, F + cov, lw=1.3)

    # b/a splice tier: straight bar lapping the c-bar near h2, running to top.
    if has_b:
        lap_y = F + (min(h2, H) if h2 else H * 0.5) * vscale
        bar(cbx_top + 0.1, lap_y - 0.5, C + T - cov, zt - cov, lw=1.5, dash=True)

    # front-face verticals (toe side), plumb
    bar(C + cov, F + cov, C + cov, zt - cov, lw=1.5)

    # footing: bottom mat (H-band) + top mat D bar over the heel + toe top bar
    bar(cov, cov, W - cov, cov, lw=1.5)                    # bottom transverse
    bar(C, F - cov, W - cov, F - cov, lw=1.6)             # heel TOP mat = D bar
    bar(cov, F - cov, C, F - cov, lw=1.4)                # toe top transverse
    _callout(ax, W - cov, F - cov, "D", f"{d_size} (top mat)",
             angle=35, dist=0.8)
    _callout(ax, cbx_top, F + (c_top - F) * 0.6, "c", f"{c_size} (Type 13)",
             angle=25, dist=1.0)

    # T9 support pins (Cases 2/3): short verticals tying the two footing mats
    if case in (2, 3):
        for xi in (C + Tb_vis + (W - C - Tb_vis) * f for f in (0.35, 0.7)):
            bar(xi, cov, xi, F - cov, lw=1.2)
            bar(xi - 0.08, cov, xi + 0.08, cov, lw=1.0)   # bottom hook
        ax.text(W - cov, cov - 0.34, "T9 pins", ha="right", va="top",
                fontsize=6.5, color="#555", style="italic")

    # \u2500\u2500 Dimensions \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
    nts = "" if vscale == 1.0 else " (NTS)"
    _ext_dim_v(ax, F, zt, -0.6, -1.35, f"H={_ftin(H_ft)}{nts}")       # design height
    ax.annotate("", xy=(C + T, zt + 0.45), xytext=(C, zt + 0.45),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8, mutation_scale=8))
    ax.text(C - 0.15, zt + 0.5, f"T={_ftin(T)}", ha="right", va="bottom",
            fontsize=7.5, color=_LABEL, fontweight="bold")
    _ext_dim_h(ax, 0, C, 0, -0.55, f"C={_ftin(C)}", fontsize=7.5)     # toe
    _ext_dim_h(ax, C, W, 0, -1.15, f"B={_ftin(B)}", fontsize=7.5)     # heel side
    _ext_dim_h(ax, 0, W, F, F + 0.5, f"W={_ftin(W)}", fontsize=8)     # footing width
    _ext_dim_v(ax, 0, F, W, W + 0.55, f"F={_ftin(F)}", fontsize=7.5)  # footing thick
    if shear_key:
        ax.text(W * (2.0 / 3.0) + 0.5, -key_d - 0.05, f"key {_ftin(key_d)}",
                ha="left", va="center", fontsize=6.8, color="#555")

    dh = f", design H {_ftin(design_h)}" if abs(design_h - H_ft) > 0.05 else ""
    _axes_compass(ax, -2.0, zt + 1.2)
    b31 = {1: "B3-1A", 2: "B3-1B", 3: "B3-1C"}[case]
    _title(ax, f"RETAINING WALL TYPE 1 -- TYPICAL SECTION ({b31})")
    ax.text(0.5, 0.925, f"Case {case} - batter {batter_txt}{dh}",
            transform=ax.transAxes, ha="center", va="top", fontsize=8,
            color="#666", style="italic")

    return _to_png(fig)


def _diag_sound_wall() -> bytes:
    """Elevation of sound wall -- H height, L length, with foundation."""
    H, L = 4.0, 8.0
    F_d = 0.6

    fig, ax = _fig(9.0, 6.0)
    ax.set_xlim(-1.5, L + 2.0)
    ax.set_ylim(-1.5, H + F_d + 1.5)

    # Foundation strip
    _rect(ax, -0.3, 0, L + 0.6, F_d, fc=_FOOTING, ec=_OUTLINE, lw=1.5)

    # Wall panels
    n_panels = 4
    panel_gap = 0.08
    pw = (L - (n_panels - 1) * panel_gap) / n_panels
    for i in range(n_panels):
        px = i * (pw + panel_gap)
        _rect(ax, px, F_d, pw, H, fc=_CONCRETE, ec=_OUTLINE, lw=1.5)
        # Vertical rebar
        for xi in [px + 0.12, px + pw - 0.12]:
            ax.plot([xi, xi], [F_d + 0.15, F_d + H - 0.15],
                    color=_REBAR, lw=0.9, zorder=4)

    # Horizontal rebar across panels
    for frac in [0.2, 0.5, 0.8]:
        yi = F_d + H * frac
        ax.plot([0.1, L - 0.1], [yi, yi], color=_REBAR, lw=0.8, zorder=4)

    # Ground line
    ax.plot([-0.5, L + 0.5], [F_d, F_d], color="#555", lw=1.0, ls="-.", zorder=5)
    ax.text(L + 0.6, F_d, "GL", fontsize=7, color="#555", va="center")

    _ext_dim_v(ax, F_d, F_d + H, L, L + 0.9, "H")
    _ext_dim_h(ax, 0, L, F_d + H, F_d + H + 0.7, "L")

    _axes_compass(ax, -1.2, -1.2)
    _title(ax, "SOUND WALL -- ELEVATION")

    return _to_png(fig)


def _cage_vert_count_for_drawing(live: dict) -> int:
    """The V1 count the barlist uses, for the plan dots. A typed count wins;
    a blank count with a spacing uses the engine's spacing rule. With neither,
    generation refuses (422), so this only keeps a preview drawable."""
    vc = live.get("vert_count")
    if vc not in (None, ""):
        return max(2, int(float(vc)))
    sp = live.get("vert_spacing_in")
    if sp not in (None, "") and float(sp) > 0:
        from vistadetail.engine.rules.cage_rules import (
            vert_centerline_diameter_in, vert_count_for_spacing)
        try:
            dc = vert_centerline_diameter_in(float(live.get("hole_diameter_ft", 3.0)),
                                             float(live.get("cover_in", 3.0) or 3.0),
                                             str(live.get("ring_bar_size", "#5")),
                                             str(live.get("vert_bar_size", "#5")))
            return max(2, vert_count_for_spacing(dc, float(sp)))
        except ValueError:
            pass
    return 4   # drawing placeholder only; the barlist never assumes a count


def _diag_circular_cage() -> bytes:
    """Circular Cage — live elevation + plan, in the sheet pages' pen weights
    (2026-11-14 glow-up; owner: "a little glow up to the circular cages" and
    "add in visuals for z and u rack braces").

    Elevation (N.T.S.: depth and diameter are scaled apart so a deep, narrow
    cage still reads): the hole dashed over a concrete tint, the two side
    verticals you see in elevation (Waldo 7-18), every ring where the
    barlist places it (or the spiral as a helix), the rack braces drawn the
    way the engine bends them -- the U-bar as a top run with its legs down
    the verticals, the Z-bar as two flats and a 45 degree crank (C = H x
    sqrt 2) with its tail -- and the optional bottom J-hook. Plan: the hole,
    the cage ring at OD = hole - 2 x cover, the braces crossing it. No
    vertical-bar dots on the plan (their placement is the detailer's call,
    Waldo 7-17). Depth and Hole Dia drag; the clearances, cover, brace leg
    and each ring zone are click-to-edit.
    """
    P_ = _LIVE_PARAMS
    def num(k, d):
        try:
            v = P_.get(k, d)
            return float(d if v in (None, "") else v)
        except (TypeError, ValueError):
            return float(d)
    depth_ft, dia_ft = num("cage_depth_ft", 5.0), num("hole_diameter_ft", 3.0)
    top_c, bot_c = num("top_clear_in", 3.0), num("bot_clear_in", 3.0)
    cover = num("cover_in", 3.0)
    sp_in = num("ring_spacing_in", 16.0)
    n_vert = _cage_vert_count_for_drawing(P_)
    ttype = str(P_.get("transverse_type", "T3 Rings"))
    rsize = str(P_.get("ring_bar_size", "#5"))
    braces = max(0, int(num("brace_count", 2)))
    btype = str(P_.get("brace_type", "U-bar"))
    b_leg = num("brace_leg_in", 12.0)
    b_fac = num("brace_step_factor", 0.25)
    hook = str(P_.get("vert_hook", "None")) == "180 J-hook bottom"
    hook_leg = num("vert_hook_leg_in", 0.0)

    depth_in, dia_in = depth_ft * 12.0, dia_ft * 12.0
    OD_in = max(dia_in - 2.0 * cover, 1.0)
    run_in = max(depth_in - top_c - bot_c, 1.0)

    # -- canvas: elevation height fixed, width from the cage's aspect (clamped) --
    EH = 900.0
    EW = max(260.0, min(640.0, EH * dia_in / max(depth_in, 1.0)))
    sy, sx = EH / max(depth_in, 1.0), EW / max(dia_in, 1.0)
    ex0, ey0 = 300.0, 170.0                        # hole's top-left corner
    PR = 300.0                                     # plan: hole radius
    pcx, pcy = ex0 + EW + 640.0, ey0 + EH / 2.0
    W, Hc = pcx + PR + 300.0, ey0 + EH + 330.0
    fig, ax = _pl_setup(W, Hc, "CIRCULAR CAGE — ELEVATION AND PLAN")
    fig._cn_bend_k = None             # drawn by the app, not a sheet replay
    X = lambda xi: ex0 + xi * sx                  # inches across the hole -> canvas
    Y = lambda yi: ey0 + yi * sy                  # inches down from the top -> canvas

    # -- elevation: hole --------------------------------------------------------
    xl_h, xr_h, yt_h, yb_h = X(0), X(dia_in), Y(0), Y(depth_in)
    _pl_fill(ax, [(xl_h, yt_h), (xr_h, yt_h), (xr_h, yb_h), (xl_h, yb_h)])
    _pl_ln(ax, [(xl_h, yt_h), (xr_h, yt_h), (xr_h, yb_h), (xl_h, yb_h), (xl_h, yt_h)], _PL_MED, ls=_PL_DASH)
    cl, cr = X(cover), X(dia_in - cover)
    ct, cb = Y(top_c), Y(depth_in - bot_c)
    bar = dict(color=_REBAR, solid_capstyle="round", solid_joinstyle="round")
    for vx in (cl, cr):
        ax.plot([vx, vx], [ct, cb], lw=2.6, zorder=5, **bar)
    if hook:                                       # 180 J-hook at the bottom
        r = max(10.0, 2.5 * 0.625 * sx)
        leg = (hook_leg if hook_leg > 0 else 6.0) * sy
        for vx, d in ((cl, 1), (cr, -1)):
            th = [math.pi * k / 16 for k in range(17)]
            ax.plot([vx + d * r - d * r * math.cos(t) for t in th], [cb + r * math.sin(t) for t in th],
                    lw=2.6, zorder=5, **bar)
            ax.plot([vx + 2 * d * r] * 2, [cb, cb - leg], lw=2.6, zorder=5, **bar)

    # -- transverse steel where the barlist places it --------------------------
    sched = str(P_.get("ring_schedule", "") or "").strip()
    ring_ys, zone_of, zones = [], [], [(None, sp_in)]
    try:
        from vistadetail.engine.rules.cage_rules import parse_ring_schedule, ring_positions
        if sched:
            zones = parse_ring_schedule(sched)
        else:
            zl, zs = num("top_zone_len_in", 0.0), num("top_zone_spacing_in", 3.0)
            zones = [(int(zl // zs) + 1, zs), (None, sp_in)] if zl > 0 else [(None, sp_in)]
        for pos_in, _sp, zi in ring_positions(zones, run_in):
            if pos_in <= run_in + 1e-6:
                ring_ys.append(Y(top_c + pos_in)); zone_of.append(zi)
    except Exception:
        ring_ys = []
    if ttype == "Spiral":
        n = max(2, min(40, int(run_in / max(sp_in, 1.0))))
        step = (cb - ct) / n
        for i in range(n):
            y = ct + i * step
            ax.plot([cl, cr], [y, y + step * 0.5], lw=1.7, zorder=4, **bar)
            ax.plot([cr, cl], [y + step * 0.5, y + step], color=_REBAR, lw=1.0, ls=_PL_DASH,
                    alpha=0.55, zorder=3)
    else:
        ys = ring_ys or [ct + (cb - ct) * i / max(int(run_in / max(sp_in, 1.0)), 1)
                         for i in range(int(run_in / max(sp_in, 1.0)) + 1)]
        for y in ys:
            ax.plot([cl, cr], [y, y], lw=1.7, zorder=4, **bar)
    # each ring zone: a bracket off the cage and its count @ spacing, click to edit
    if ttype != "Spiral" and ring_ys:
        xb = xr_h + 34.0
        for zi in sorted(set(zone_of)):
            zy = [y for y, z in zip(ring_ys, zone_of) if z == zi]
            _pl_ln(ax, [(xb, min(zy)), (xb, max(zy))], _PL_THIN, color=_DIM)
            for yy in (min(zy), max(zy)):
                _pl_ln(ax, [(xb - 8, yy), (xb + 8, yy)], _PL_THIN, color=_DIM)
                _pl_ext(ax, [(cr + 6, yy), (xb - 10, yy)])
            _hot(ax, xb + 14, (min(zy) + max(zy)) / 2, f'{len(zy)} @ {zones[zi][1]:g}"',
                 _hs("ring_schedule", mode="zone", label=f"Zone {zi + 1}", zone_index=zi),
                 ha="left", va="center", fontsize=10, color=_LABEL, fontweight="bold",
                 zorder=6, path_effects=_pl_halo())

    # -- rack braces, bent as the engine bends them ----------------------------
    brace_lab = None
    # a brace sits in a gap between two rings (on a ring it reads as a thick ring)
    rys = sorted(ring_ys)
    gaps = [((p_ + q_) / 2, q_ - p_) for p_, q_ in zip(rys, rys[1:]) if q_ - p_ > 40]
    if gaps and ttype != "Spiral":
        g_ = min(gaps, key=lambda g: abs(g[0] - (ct + 0.33 * (cb - ct))))
        y_br = g_[0] - 0.22 * g_[1]
    else:
        y_br = ct + (cb - ct) * 0.30
    if braces:
        inset = 7.0                                    # sit just inside the verticals
        bl, br = cl + inset, cr - inset
        if btype == "Z-bar":
            from vistadetail.engine.rules.cage_rules import z_brace_dims
            zd = z_brace_dims(OD_in - 1.0, b_leg, run_in, b_fac)
            hs_, hx = zd["H"] * sy, min(zd["H"] * sx, (br - bl) * 0.8)
            y1 = y_br
            y2 = min(y1 + hs_, cb - 20)
            xm = (bl + br) / 2
            pts = [(bl, y1), (xm - hx / 2, y1), (xm + hx / 2, y2), (br, y2), (br, min(y2 + zd["K"] * sy, cb))]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], lw=2.2, zorder=6, **bar)
            # the crank: H, and C = H x sqrt 2 (the a^2 + b^2 = c^2 leg)
            xs_ = xm - hx / 2 - 22
            _pl_ext(ax, [(xm + hx / 2 - 6, y2), (xs_ - 10, y2)])
            _junc_fixed(_pl_dim_v, ax, xs_, y1, y2, f"H = {fmt_inches(zd['H'])}", spot=None,
                        side=-1, fs=9.5, outside=(y2 - y1) < 60)
            ax.text(xm + 12, (y1 + y2) / 2 - 8, f"C = H\u221a2\n= {fmt_inches(zd['C'])}", ha="left",
                    va="center", fontsize=9.5, color=_LABEL, zorder=7, linespacing=1.15,
                    path_effects=_pl_halo())
            brace_lab = ((bl + xm - hx / 2) / 2, y1)
        else:
            yb = y_br
            leg = min(b_leg * sy, (cb - yb) * 0.9)
            pts = [(bl, yb + leg), (bl, yb), (br, yb), (br, yb + leg)]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], lw=2.2, zorder=6, **bar)
            xd = xl_h - 40
            _pl_ext(ax, [(bl - 6, yb), (xd - 10, yb)]); _pl_ext(ax, [(bl - 6, yb + leg), (xd - 10, yb + leg)])
            lv = fmt_inches(b_leg)
            _junc_fixed(_pl_dim_v, ax, xd, yb, yb + leg, f"LEG = {lv}",
                        spot=_hs("brace_leg_in", label="Brace leg", value=f"{b_leg:g}"),
                        side=-1, fs=9.5, outside=leg < 60)
            brace_lab = ((bl + br) / 2, yb)
        # steel is named by its bar tag (cage_brace), not a feature label

    # -- elevation dimensions ----------------------------------------------------
    hv = _fmt_dim_value("cage_depth_ft", depth_ft)
    _pl_ext(ax, [(xr_h + 6, yt_h), (xr_h + 210, yt_h)]); _pl_ext(ax, [(xr_h + 6, yb_h), (xr_h + 210, yb_h)])
    _pl_dim_v(ax, xr_h + 200, yt_h, yb_h, f"DEPTH = {fmt_inches(depth_in)}",
              _hs("cage_depth_ft", label="Depth", value=hv), side=1, fs=11.0)
    dv = _fmt_dim_value("hole_diameter_ft", dia_ft)
    _pl_ext(ax, [(xl_h, yb_h + 6), (xl_h, yb_h + 100)]); _pl_ext(ax, [(xr_h, yb_h + 6), (xr_h, yb_h + 100)])
    _pl_dim_h(ax, xl_h, xr_h, yb_h + 90, f"HOLE DIA = {fmt_inches(dia_in)}",
              _hs("hole_diameter_ft", label="Hole Dia", value=dv), fs=11.0)
    xc_ = xl_h - 40
    for (ya, yb_, val, fld, lab) in ((yt_h, ct, top_c, "top_clear_in", "Top clear"),
                                     (cb, yb_h, bot_c, "bot_clear_in", "Bottom clear")):
        _pl_ext(ax, [(xc_ - 10, ya), (cl - 6, ya)]); _pl_ext(ax, [(xc_ - 10, yb_), (cl - 6, yb_)])
        _junc_fixed(_pl_dim_v, ax, xc_, ya, yb_, f'{val:g}" CLR',
                    spot=_hs(fld, label=lab, value=f"{val:g}"), side=-1, fs=9.5, outside=True)
    ax.text((xl_h + xr_h) / 2, yt_h - 95, "ELEVATION (N.T.S.)", ha="center", va="bottom",
            fontsize=11, color=_LABEL, fontweight="bold")
    zone(ax, "cage_vert", cl, ct + 0.62 * (cb - ct), kind="vline", approach="left")

    # -- plan --------------------------------------------------------------------
    rc = PR * OD_in / max(dia_in, 1.0)
    th = [2 * math.pi * k / 120 for k in range(121)]
    ax.add_patch(plt.Circle((pcx, pcy), PR, fc=_PL_FILL, ec="none", zorder=1))
    _pl_ln(ax, [(pcx + PR * math.cos(t), pcy + PR * math.sin(t)) for t in th], _PL_MED, ls=_PL_DASH)
    ax.plot([pcx + rc * math.cos(t) for t in th], [pcy + rc * math.sin(t) for t in th],
            lw=2.4, zorder=5, **bar)
    if braces:
        rb = PR * (OD_in - 1.0) / max(dia_in, 1.0) / 2.0 * 2.0 - 4.0
        for k in range(braces):
            a = math.radians(45.0 + 180.0 * k / braces)
            ax.plot([pcx - rb * math.cos(a), pcx + rb * math.cos(a)],
                    [pcy - rb * math.sin(a), pcy + rb * math.sin(a)], lw=2.0, zorder=5, **bar)
    _pl_ext(ax, [(pcx - rc, pcy - 40), (pcx - rc, pcy - PR - 70)])
    _pl_ext(ax, [(pcx + rc, pcy - 40), (pcx + rc, pcy - PR - 70)])
    _pl_dim_h(ax, pcx - rc, pcx + rc, pcy - PR - 60, f"RING OD = {fmt_inches(OD_in)}", fs=10.5)
    ca = math.radians(-20.0)
    _pl_ext(ax, [(pcx + rc * math.cos(ca), pcy + rc * math.sin(ca)), (pcx + (PR + 90) * math.cos(ca), pcy + (PR + 90) * math.sin(ca))])
    _hot(ax, pcx + (PR + 96) * math.cos(ca), pcy + (PR + 96) * math.sin(ca), f'{cover:g}" COVER',
         _hs("cover_in", label="Cover", value=f"{cover:g}"), ha="left", va="center", fontsize=10,
         color=_LABEL, zorder=6, path_effects=_pl_halo())
    for rr, d in ((PR, "l"), (rc, "r")):
        _pl_tri(ax, (pcx + rr * math.cos(ca), pcy + rr * math.sin(ca)), d)
    ax.text(pcx, pcy + PR + 70, f"PLAN — {n_vert} VERTS", ha="center", va="top", fontsize=11,
            color=_LABEL, fontweight="bold")
    zone(ax, "cage_tie", pcx + rc * math.cos(math.radians(135)), pcy + rc * math.sin(math.radians(135)),
         approach="below-left")
    if braces and brace_lab is not None:
        zone(ax, "cage_brace", brace_lab[0], brace_lab[1], kind="hline", approach="above")

    # -- one line saying what was drawn ----------------------------------------
    trans = "Spiral" if ttype == "Spiral" else ttype.replace(" Rings", " rings")
    if ttype != "Spiral" and ring_ys:
        zz = ", ".join(f'{sum(1 for q in zone_of if q == zi)} @ {zones[zi][1]:g}"' for zi in sorted(set(zone_of)))
        note = f"{trans} {rsize} {zz}"
    else:
        note = f'{trans} {rsize} @ {sp_in:g}" {"pitch" if ttype == "Spiral" else "oc"}'
    if braces:
        note += f'   ·   {braces} {btype} rack brace{"s" if braces != 1 else ""}'
    ax.text(W / 2, Hc - 60, note, ha="center", va="center", fontsize=11, color=_LABEL,
            fontweight="bold")
    return _to_png(fig)


def _diag_rect_cage() -> bytes:
    """Rectangular Cage — live elevation + section (mirrors the circular cage).

    Left: elevation — the formed column outline (solid, not a drilled hole), the
    two face long bars, closed-stirrup bands at spacing (+2 near the top when
    confined), 3" end clearances, and the cage length.
    Right: section — concrete W x D, the closed stirrup inset by cover with a
    hook ear, a bar in each corner (fixed by the tie), and W/D dims.
    """
    W_in   = float(_LIVE_PARAMS.get("section_width_in", 24.0))
    D_in   = float(_LIVE_PARAMS.get("section_depth_in", 24.0))
    len_ft = float(_LIVE_PARAMS.get("cage_length_ft", 10.0))
    cov    = float(_LIVE_PARAMS.get("cover_in", 3.0))
    ear    = float(_LIVE_PARAMS.get("tie_ear_in", 4.0))
    sp_in  = float(_LIVE_PARAMS.get("tie_spacing_in", 12.0))
    n_long = max(4, int(float(_LIVE_PARAMS.get("long_count", 8))))
    lsize  = str(_LIVE_PARAMS.get("long_bar_size", "#6"))
    tsize  = str(_LIVE_PARAMS.get("tie_bar_size", "#4"))
    conf   = bool(float(_LIVE_PARAMS.get("has_confinement_zone", 1)))

    len_in = len_ft * 12
    END_CLR = 3.0                       # 3" clear each end (rule: 6" total)

    # Elevation drawing space: fixed height, width from the section aspect.
    H = 4.6
    Wcol = max(1.1, min(3.0, H * W_in / max(len_in, 1.0)))
    x0 = 0.0
    cover_dx = Wcol * (cov / max(W_in, 1.0))
    ve = H * (END_CLR / max(len_in, 1.0))
    cage_l, cage_r = x0 + cover_dx, x0 + Wcol - cover_dx
    cage_t, cage_b = H - ve, ve

    fig, ax = _fig(8.6, 6.0)
    ax.set_xlim(-1.7, Wcol + 6.7)
    ax.set_ylim(-1.7, H + 1.35)

    # Concrete column (formed — solid outline, vs the drilled hole's dashes)
    ax.add_patch(mpatches.Rectangle((x0, 0), Wcol, H, fill=False, ec=_OUTLINE, lw=1.6, zorder=2))
    # Face long bars
    for vx in (cage_l, cage_r):
        ax.plot([vx, vx], [cage_b, cage_t], color=_REBAR, lw=2.2, zorder=4)
    # Stirrup bands
    n_bands = max(2, min(20, int((len_in - 2 * END_CLR) / max(sp_in, 1.0)) + 1))
    for i in range(n_bands):
        y = cage_b + (cage_t - cage_b) * (i / max(n_bands - 1, 1))
        ax.plot([cage_l, cage_r], [y, y], color=_OUTLINE, lw=1.5, zorder=5)
    # +2 ties bunched near the top when the confinement option is on
    if conf:
        for off in (0.06, 0.12):
            ax.plot([cage_l, cage_r], [cage_t - off, cage_t - off], color=_OUTLINE, lw=1.5, zorder=5)

    # Bar tags (2D coverage, 2026-11-11): longs on the elevation's left face
    # bar, low; stirrups on the SECTION's tie (below), where nothing lies
    # between the tag and the bar. Rack braces are not drawn.
    zone(ax, "cage_vert", cage_l, cage_b + 0.30 * (cage_t - cage_b),
         kind="vline", approach="left")

    # End-clearance ticks + leader (same idiom as the circular cage)
    xt = x0 - 0.30
    for yy, edge in ((cage_t, H), (cage_b, 0.0)):
        for yv in (edge, yy):
            ax.plot([xt - 0.12, xt + 0.12], [yv, yv], color=_DIM, lw=1.1, zorder=4)
        ax.plot([xt, xt], [edge, yy], color=_DIM, lw=0.9, zorder=4)
        ylab = edge + (0.5 if edge == 0.0 else -0.5)
        ax.annotate(f'{END_CLR:g}" clr', xy=(xt, (edge + yy) / 2), xytext=(x0 - 1.05, ylab),
                    ha="center", va="center", fontsize=7.5, color=_LABEL,
                    arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.7),
                    bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.95))

    # Length dim only — the section (right) dimensions W x D, so a width dim
    # here would be redundant and crowd the callout.
    _ext_dim_v(ax, 0, H, x0 + Wcol, x0 + Wcol + 0.62, f"Length\n{_ftin(len_ft)}")
    ax.text(x0 + Wcol / 2, H + 0.42, "ELEVATION", ha="center", va="bottom",
            fontsize=8, color=_LABEL, fontweight="bold")

    # ── Section (right) ──────────────────────────────────────────────────
    cx, cy = Wcol + 4.0, H / 2 + 0.15
    scale = 2.5 / max(W_in, D_in, 1.0)
    sw, sh = W_in * scale, D_in * scale
    lft, bot = cx - sw / 2, cy - sh / 2
    cs = cov * scale
    ax.add_patch(mpatches.Rectangle((lft, bot), sw, sh, fill=False, ec=_OUTLINE, lw=1.6, zorder=2))
    ax.add_patch(mpatches.Rectangle((lft + cs, bot + cs), sw - 2 * cs, sh - 2 * cs,
                                    fill=False, ec=_OUTLINE, lw=2.0, zorder=4))
    # upper part of the tie's left leg, called from above-left: level from
    # the left, the tag sat on the elevation's "Length" text
    zone(ax, "cage_tie", lft + cs, cy + 0.22 * sh, kind="vline", approach="above-left")
    # Hook ear at the top-right inner corner (where the closed tie laps)
    hx, hy = lft + sw - cs, bot + sh - cs
    es = min(0.30, ear * scale + 0.12)
    ax.plot([hx, hx - es], [hy, hy - es], color=_OUTLINE, lw=2.0, zorder=5)
    # A bar in each corner — fixed by the rectangular tie, so unambiguous.
    for bx in (lft + cs, lft + sw - cs):
        for by in (bot + cs, bot + sh - cs):
            ax.plot(bx, by, "o", color=_REBAR, ms=5, zorder=6)
    _dim_h(ax, lft, lft + sw, bot - 0.45, f"W\n{_ftin(W_in / 12)}", fontsize=7.5, below=True)
    _dim_v(ax, bot, bot + sh, lft + sw + 0.5, f"D\n{_ftin(D_in / 12)}", fontsize=7.5)
    ax.text(cx, bot + sh + 0.52, "SECTION", ha="center", va="bottom",
            fontsize=8, color=_LABEL, fontweight="bold")
    ax.text(cx, bot + sh + 0.16, f"{n_long} verts", ha="center", va="bottom", fontsize=7, color="#666")

    # Callout line
    conf_txt = ' + 2 in top 5"' if conf else ""
    note = (f'{tsize} stirrups @ {sp_in:g}" oc{conf_txt}   ·   '
            f'{n_long} verts {lsize}   ·   2 rack braces')
    ax.text((x0 + Wcol + cx) / 2, -1.45, note, ha="center", va="center",
            fontsize=8, color=_LABEL, fontweight="bold")

    _axes_compass(ax, -1.35, -1.0)
    _title(ax, "RECTANGULAR CAGE -- ELEVATION + SECTION")

    return _to_png(fig)


def _diag_cage() -> bytes:
    """Elevation + plan view of drilled shaft cage -- phi diameter, D depth."""
    D_depth = 5.0
    phi = 1.5
    n_rings = 5

    fig, ax = _fig(7.5, 5.5)
    ax.set_xlim(-1.0, D_depth + 3.5)
    ax.set_ylim(-1.2, phi * 1.6 + 1.0)

    cage_top = phi * 1.2
    cage_bot = 0.2

    # Elevation view frame
    ax.plot([0, D_depth], [cage_top, cage_top], color=_OUTLINE, lw=1.5)
    ax.plot([0, D_depth], [cage_bot, cage_bot], color=_OUTLINE, lw=1.5)
    ax.plot([0, 0], [cage_bot, cage_top], color=_OUTLINE, lw=1.5)
    ax.plot([D_depth, D_depth], [cage_bot, cage_top], color=_OUTLINE, lw=1.0, ls="--")

    # Hoops (vertical ticks)
    ring_gap = D_depth / n_rings
    for i in range(n_rings + 1):
        xr = i * ring_gap
        ax.plot([xr, xr], [cage_bot, cage_top], color=_REBAR, lw=1.4, zorder=4)

    # Longitudinal bars
    for yi in [cage_bot + 0.1, cage_top - 0.1]:
        ax.plot([0, D_depth], [yi, yi], color=_REBAR, lw=0.9, ls="--", zorder=4)

    # Plan view circle
    cx, cy = D_depth + 2.0, (cage_top + cage_bot) / 2
    r = (cage_top - cage_bot) / 2
    circ_outer = mpatches.Circle((cx, cy), r, fc=_CONCRETE, ec=_OUTLINE, lw=1.5, zorder=2)
    circ_inner = mpatches.Circle((cx, cy), r * 0.75, fc="white", ec=_OUTLINE, lw=0.8, zorder=3)
    ax.add_patch(circ_outer)
    ax.add_patch(circ_inner)

    # Vert bars as dots on circle
    n_v = 8
    for i in range(n_v):
        ang = 2 * math.pi * i / n_v
        bx = cx + r * 0.88 * math.cos(ang)
        by = cy + r * 0.88 * math.sin(ang)
        ax.plot(bx, by, "o", color=_REBAR, ms=4, zorder=5)

    # Phi dimension
    ax.annotate("", xy=(cx + r, cy), xytext=(cx - r, cy),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9, mutation_scale=8))
    _phi_label = _aug_label("\u03c6")
    ax.text(cx, cy + r + 0.25, _phi_label, ha="center", va="bottom", fontsize=12,
            color=_LABEL, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.92))

    # Depth dimension
    _ext_dim_h(ax, 0, D_depth, cage_bot, cage_bot - 0.6, "D (depth)")

    # Labels
    ax.text(D_depth / 2, (cage_top + cage_bot) / 2, "elevation",
            ha="center", fontsize=7, color="#888", style="italic", va="center")
    ax.text(cx, cy, "plan", ha="center", va="center",
            fontsize=7, color="#888", style="italic")

    _axes_compass(ax, -0.7, -1.0)
    _title(ax, "DRILLED SHAFT CAGE -- ELEVATION + PLAN")

    return _to_png(fig)


def _diag_flat_slab() -> bytes:
    """Flat Slab — plan view with a section cut A-A below it (live values).

    Top: plan rectangle L x W with the bar grid and the A-A cut line.
    Bottom: SECTION A-A — thickness T, bar dots at the clearance height, with
    the clearance and bar/spacing called out from the live inputs.
    """
    L_ft  = float(_LIVE_PARAMS.get("slab_length_ft", 10.167))
    W_ft  = float(_LIVE_PARAMS.get("slab_width_ft", 3.5))
    T_in  = float(_LIVE_PARAMS.get("slab_thickness_in", 8.0))
    c_in  = float(_LIVE_PARAMS.get("cover_in", 3.0))
    sp_in = float(_LIVE_PARAMS.get("spacing_in", 12.0))
    size  = str(_LIVE_PARAMS.get("bar_size", "#5"))

    # Drawing-space plan: fixed 6-wide, height by aspect (clamped so skinny
    # slabs still read).
    L = 6.0
    W = max(1.2, min(4.0, L * (W_ft / max(L_ft, 0.1))))
    # Section strip: same length, height from T at a readable scale.
    ts = max(0.55, min(1.4, T_in / 10.0))
    sec_gap = 1.7          # vertical gap between plan bottom dim and section
    sec_top = -sec_gap
    sec_bot = sec_top - ts

    fig, ax = _fig(7.4, 5.2 + W)
    ax.set_xlim(-1.4, L + 1.9)
    ax.set_ylim(sec_bot - 1.3, W + 1.4)

    # ── Plan view ─────────────────────────────────────────────────────────
    _rect(ax, 0, 0, L, W, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    n_long = max(2, min(7, int(W_ft * 12 / sp_in) if sp_in else 4))
    n_short = max(3, min(12, int(L_ft * 12 / sp_in) if sp_in else 8))
    _rebar_grid(ax, 0, 0, L, W, nx=n_short, ny=n_long, margin=0.18)
    # Bar tag on the plan grid: long bars (S1) are its horizontal lines.
    # The short bars (S2) are tagged on Section A-A below, where the cut
    # shows them end-on; on the plan's left line the tip met the A-A arrow.
    _gdx = (L - 0.36) / max(n_short - 1, 1)
    zone(ax, "mat_long", 0.18 + 0.5 * _gdx, W - 0.18, kind="hline", approach="above")

    _ext_dim_h(ax, 0, L, 0, -0.62, _aug_label("L"))
    _ext_dim_v(ax, 0, W, L, L + 0.7, _aug_label("W"))

    # Section cut line A-A through mid-width
    cy = W / 2
    ax.plot([-0.55, L + 0.55], [cy, cy], color=_OUTLINE, lw=1.0,
            linestyle=(0, (7, 3, 1.5, 3)), zorder=6)
    for xa, ha in ((-0.55, "right"), (L + 0.55, "left")):
        ax.annotate("", xy=(xa, cy - 0.42), xytext=(xa, cy),
                    arrowprops=dict(arrowstyle="-|>", color=_OUTLINE, lw=1.2))
        ax.text(xa + (-0.1 if ha == "right" else 0.1), cy + 0.13, "A",
                ha=ha, va="bottom", fontsize=9, fontweight="bold", color=_OUTLINE)

    ax.text(L / 2, W + 0.55, "PLAN VIEW", ha="center", va="bottom",
            fontsize=8, color=_LABEL, fontweight="bold")

    # ── Section A-A ───────────────────────────────────────────────────────
    _rect(ax, 0, sec_bot, L, ts, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    # Bar dots (short-way bars in section) at the clearance height off the bottom
    bar_y = sec_bot + ts * min(0.85, max(0.18, c_in / max(T_in, 1.0)))
    for i in range(n_short):
        bx = 0.25 + (L - 0.5) * (i / max(n_short - 1, 1))
        ax.plot(bx, bar_y, "o", color=_REBAR, ms=4.2, zorder=5)
    # S2: the rightmost dot, called from the clear corner above-right
    zone(ax, "mat_short", L - 0.25, bar_y, kind="dot", approach="above-right")

    _ext_dim_v(ax, sec_bot, sec_bot + ts, L, L + 0.7, _aug_label("T"))
    # Clearance callout: leader from the first bar down to the bottom face
    ax.annotate("", xy=(0.25, sec_bot), xytext=(0.25, bar_y),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9, mutation_scale=7))
    ax.text(0.42, (sec_bot + bar_y) / 2, f"{c_in:g}\" clr",
            ha="left", va="center", fontsize=7.5, color=_LABEL,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
    ax.text(L / 2, sec_bot - 0.42, f"SECTION A-A   ·   {size} @ {sp_in:g}\" oc each way",
            ha="center", va="top", fontsize=8, color=_LABEL, fontweight="bold")

    _axes_compass(ax, -1.1, -0.85)
    _title(ax, "FLAT SLAB -- PLAN + SECTION A-A")

    return _to_png(fig)


def _diag_rect_plan(title="FLAT SLAB -- PLAN VIEW") -> bytes:
    """Generic plan-view rectangle with L x W labels."""
    L, W = 6.0, 4.0

    fig, ax = _fig(7.0, 5.5)
    ax.set_xlim(-1.2, L + 1.8)
    ax.set_ylim(-1.2, W + 1.5)

    _rect(ax, 0, 0, L, W, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rebar_grid(ax, 0, 0, L, W, nx=6, ny=5, margin=0.2)

    _ext_dim_h(ax, 0, L, 0, -0.7, "L")
    _ext_dim_v(ax, 0, W, L, L + 0.7, "W")

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, title)

    return _to_png(fig)


def _diag_rect_plan_with_T(title="SLAB ON GRADE -- PLAN VIEW") -> bytes:
    """Rectangle plan with L x W + T thickness callout."""
    L, W = 6.0, 4.0

    fig, ax = _fig(7.0, 5.5)
    ax.set_xlim(-1.2, L + 1.8)
    ax.set_ylim(-1.2, W + 1.5)

    _rect(ax, 0, 0, L, W, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rebar_grid(ax, 0, 0, L, W, nx=6, ny=5, margin=0.2)

    _ext_dim_h(ax, 0, L, 0, -0.7, "L")
    _ext_dim_v(ax, 0, W, L, L + 0.7, "W")
    _callout(ax, L * 0.82, W * 0.15, "T", "thickness", angle=30, dist=0.85)
    # Bar tags: the top grid line (bars along L) and the left one (bars
    # across W), each tipped between two crossings of the other direction.
    _gx = 0.2 + 0.5 * (L - 0.4) / 5          # between the first two verticals
    _gy = 0.2 + 2.5 * (W - 0.4) / 4          # between two horizontals
    zone(ax, "mat_long", _gx, W - 0.2, kind="hline", approach="above")
    zone(ax, "mat_short", 0.2, _gy, kind="vline", approach="left")

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, title)

    return _to_png(fig)


def _diag_wall_section(title="SEATWALL -- CROSS SECTION", hw=2.5, ww=1.5) -> bytes:
    """Cross-section of a wall: height H x width W."""
    fig, ax = _fig(5.5, 5.5)
    ax.set_xlim(-1.2, ww + 2.0)
    ax.set_ylim(-1.2, hw + 1.2)

    _rect(ax, 0, 0, ww, hw, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)

    # Rebar (vertical near faces)
    for xi in [0.12, ww - 0.12]:
        ax.plot([xi, xi], [0.15, hw - 0.15], color=_REBAR, lw=1.2, zorder=4)
    # Rebar (horizontal ties)
    for yi in [hw * 0.15, hw * 0.5, hw * 0.85]:
        ax.plot([0.1, ww - 0.1], [yi, yi], color=_REBAR, lw=1.0, zorder=4)

    _ext_dim_v(ax, 0, hw, ww, ww + 0.7, "H")
    _ext_dim_h(ax, 0, ww, 0, -0.7, "W")

    # L callout (into page)
    ax.text(ww / 2, hw + 0.5, "L \u2192 length (into page)",
            ha="center", va="bottom", fontsize=7, color="#666",
            bbox=dict(boxstyle="round", fc="white", ec="#ccc", alpha=0.85))

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, title)

    return _to_png(fig)


def _diag_pipe_encasement() -> bytes:
    """Cross-section of pipe encasement -- W x H with pipe inside."""
    W, H = 3.5, 3.5
    pipe_r = 1.0

    fig, ax = _fig(6.5, 5.5)
    ax.set_xlim(-1.2, W + 2.0)
    ax.set_ylim(-1.2, H + 1.5)

    _rect(ax, 0, 0, W, H, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)

    # Pipe
    cx, cy = W / 2, H / 2
    pipe = mpatches.Circle((cx, cy), pipe_r, fc="white", ec=_OUTLINE, lw=2.0, zorder=3)
    pipe_void = mpatches.Circle((cx, cy), pipe_r * 0.8,
                                 fc=_FOOTING, ec=_OUTLINE, lw=0.8, zorder=4)
    ax.add_patch(pipe)
    ax.add_patch(pipe_void)
    ax.text(cx, cy, "pipe", ha="center", va="center", fontsize=7, color="#555", zorder=5)

    # Rebar hoops
    for r_off in [0.15, 0.30]:
        hoop = mpatches.Circle((cx, cy), pipe_r + r_off, fill=False,
                                ec=_REBAR, lw=1.2, ls="--", zorder=2)
        ax.add_patch(hoop)

    _ext_dim_h(ax, 0, W, 0, -0.7, "W")
    _ext_dim_v(ax, 0, H, W, W + 0.7, "H")
    _callout(ax, W * 0.85, H * 0.85, "L", "length (into page)", angle=45, dist=0.7)

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, "PIPE ENCASEMENT -- CROSS SECTION")

    return _to_png(fig)


def _load_base_image(path, max_px=1600):
    """Load a base drawing as a downscaled RGB array.

    The source PNGs are ~16 MP; matplotlib.imread would expand one to ~0.5 GB of
    float RGBA and OOM a small server. PIL loads as uint8 and we thumbnail it down
    before handing a small array to imshow. Overlays use normalized axes coords,
    so the lower resolution does not move any labels. Falls back to imread where
    Pillow is unavailable (e.g. a local desktop build with plenty of RAM).
    """
    try:
        from PIL import Image
        import numpy as _np
        with Image.open(path) as im:
            im.thumbnail((max_px, max_px))
            return _np.asarray(im.convert("RGB"))
    except Exception:
        import matplotlib.image as _mpimg
        return _mpimg.imread(str(path))


def _diag_junction() -> bytes:
    """D91A/D91B Junction Structure — PLAN VIEW.

    Uses the CNSTRUCT base drawing and overlays live dimension values at the
    Caltrans-standard label positions (D1, D2, LENGTH, B, SKEW, C, plus the
    standard bar callouts / notes). Picture is fixed; only the numbers update.
    """
    from pathlib import Path as _Path
    import matplotlib.image as _mpimg
    base = _Path(__file__).parent.parent / "static" / "diagrams" / "junctionstructurediagramdraw.png"
    if base.exists():
        img = _load_base_image(base)
        ih, iw = img.shape[0], img.shape[1]
        fig, ax = plt.subplots(figsize=(11.0, 11.0 * ih / iw))
        ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
        ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")

        d1 = _fmt_dim_value("d1_in", float(_LIVE_PARAMS.get("d1_in", 36)))
        d2 = _fmt_dim_value("d2_in", float(_LIVE_PARAMS.get("d2_in", 24)))
        length = _fmt_dim_value("length_ft", float(_LIVE_PARAMS.get("length_ft", 5.0)))
        Bv = _LIVE_PARAMS.get("custom_B_in")
        Bval = _fmt_dim_value('custom_B_in', float(Bv)) if Bv else ""
        span = _fmt_dim_value("span_ft", float(_LIVE_PARAMS.get("span_ft", 4.0)))
        hb   = _fmt_dim_value("hb_ft",   float(_LIVE_PARAMS.get("hb_ft", 5.0)))
        try:
            cover = _fmt_dim_value("max_earth_cover_ft",
                                   float(_LIVE_PARAMS.get("max_earth_cover_ft", 10)))
        except (ValueError, TypeError):
            cover = str(_LIVE_PARAMS.get("max_earth_cover_ft", "10"))

        def _lab(x, y, txt, *, rot=0, fs=11, ha="center", va="center",
                 weight="bold", color=_LABEL, box=False, spot=None):
            _d = _hot if spot else (lambda a, *r, **k: a.text(*r, **k))
            _a = (ax, x, y, txt) + ((spot,) if spot else ())
            return _d(*_a, transform=ax.transAxes, ha=ha, va=va, rotation=rot,
                    fontsize=fs, color=color, fontweight=weight, zorder=7,
                    rotation_mode="anchor",
                    bbox=(dict(boxstyle="round,pad=0.15", fc="white", ec="none",
                               alpha=0.9) if box else None))

        # ── Letters only — arrows are in the base image. Each label is the
        #    symbol stacked over its LIVE value, centred on its dimension line.
        _lab(0.525, 0.832, f"D1\n{d1}", fs=12,                  # D1 (top)
             spot=_hs("d1_in", label="Pipe D1", value=d1))
        _lab(0.525, 0.098, f"D2\n{d2}", fs=12,                  # D2 (bottom)
             spot=_hs("d2_in", label="Pipe D2", value=d2))
        _lab(0.840, 0.527, f"L\n{length}", fs=12,              # L (right, centred)
             spot=_hs("length_ft", label="Length", value=length))
        _lab(0.150, 0.762, f"B\n{Bval}" if Bval else "B", fs=12)   # B (skew pipe)
        _lab(0.225, 0.225, "C", fs=12, box=True)               # C (lower-left)
        _lab(0.690, 0.648, "2'-0\" Typ", fs=8, ha="left", weight="normal", box=True)

        # ── Span dimension across the box (stacked above D1) ─────────────────
        ax.annotate("", xy=(0.655, 0.892), xytext=(0.375, 0.892),
                    xycoords="axes fraction", textcoords="axes fraction",
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.2,
                                    mutation_scale=12, shrinkA=0, shrinkB=0), zorder=6)
        for xx in (0.375, 0.655):
            ax.plot([xx, xx], [0.705, 0.892], transform=ax.transAxes,
                    color=_DIM, lw=0.7, zorder=6)
        _ssp = _hs("span_ft", label="Span", value=span)
        _drag_on(_lab(0.515, 0.930, f"Span\n{span}", fs=11, spot=_ssp),
                 (0.375, 0.892), (0.655, 0.892), _ssp, axis="x")

        # ── Hb + Max Earth Cover notes (top-left corner) ─────────────────────
        _lab(0.035, 0.945, f"Hb = {hb}\nMax Cover = {cover}", fs=9,
             ha="left", weight="normal")

        # ---- Bar-tag zones ----
        # Axes fractions, calibrated off this page's own dimension slots: the
        # Span arrow runs x 0.375 to 0.655, so that is the box; the L label at
        # y=0.527 is its vertical centre; D1 sits above the box and D2 below.
        # Roof and invert mats overlay each other in plan, so they are separated
        # by position rather than by depth.
        # D91A Section C-C labels "e" BARS and "b" BARS at the two curtains of
        # ONE wall -- e on the inner face, b on the outer -- not at two
        # different walls, which is what the bar names first suggest.
        #
        # What this plan DRAWS is the roof mat and the manhole ring, and only
        # those get anchors (Waldo's corrected plan, 2026-09-13): the 'a'
        # U-bars are the X-direction mesh lines (they span the SPAN), the
        # outer roof longitudinals the Y-direction lines, the manhole hoops
        # the ring.
        # The invert mat, the wall curtains and the pipe-opening steel are
        # hidden under the roof in plan, so they carry no mark here.
        #
        # Laid out after Waldo's corrected plan (2026-09-13): 401 called out
        # twice, on the mesh line above the manhole and again below it, each
        # from the right; the rings from the upper left; the outer
        # longitudinal from below the box. The dense triple lines hugging the
        # ring and the doubled verticals beside it are his "add 3 each side"
        # / S603 bundles: which engine record they are is open (JME is a-bar
        # length in the engine, "long" on his sheet), so they carry no mark
        # until settled.
        # 401 is a course of parallel 'a' bars, called out from the right.
        # Waldo's arrow does not reach into the mat: it touches the right END
        # of the first A-bar beside his note (top row above the manhole,
        # bottom row below it). The box is the course's region on the sheet;
        # the flags pick that instance and that end (web/ink_anchors.py).
        _register_ink_zones(ax, img, [
            ("deck_outer_bar",   ("hline_in", 0.38, 0.625, 0.645, 0.685,
                                  "pick:outermost_from_right", "end:right", "from:above-right")),
            ("deck_outer_bar_2", ("hline_in", 0.38, 0.430, 0.650, 0.485,
                                  "pick:outermost_from_right", "end:right", "from:below-right")),
            # S405 (JL2, roof outer longitudinals) is called out from UNDER
            # the box on Waldo's plan, the leader running straight up the pipe
            # centreline to the bottom end of the first longitudinal it meets.
            # under_note picks that bar out of the course; the box is the
            # lower mat's longitudinals, centred where his note sits.
            ("deck_outer_long",  ("vline_in", 0.38, 0.395, 0.62, 0.49,
                                  "pick:under_note", "end:bottom", "from:below")),
            ("manhole",          ("ink",   0.482, 0.600, 0.015, "from:above-left")),
        ])
        return _to_png(fig)

    import numpy as np

    # ── Live params ────────────────────────────────────────────────────────
    # ── Live params ────────────────────────────────────────────────────────
    S    = float(_LIVE_PARAMS.get("span_ft",   5.0))
    Lft  = float(_LIVE_PARAMS.get("length_ft", 5.0))
    D1in = float(_LIVE_PARAMS.get("d1_in",    36.0))

    s = min(4.0 / max(S, 1.0), 3.8 / max(Lft, 1.0))
    s = max(s, 0.30)

    BX0, BY0 = 2.8, 2.2
    BW = S   * s
    BH = Lft * s
    BX1, BY1 = BX0 + BW, BY0 + BH

    # Pipe opening — slightly right of center (D91A reference)
    PCX = BX0 + BW * 0.56
    PCY = BY0 + BH * 0.50
    PR  = min(D1in / 24.0 * s, BW * 0.36)
    hsp = 0.10   # hoop ring spacing

    # Barrel arch height
    arch_h = BH * 0.20

    # Lateral leg — connects to lower portion of left face, goes LOWER-LEFT
    LAT_ANGLE = 40.0
    LAT_W   = PR * 2.1
    LAT_LEN = BW * 0.90
    ang_r = math.radians(LAT_ANGLE)
    cos_a, sin_a = math.cos(ang_r), math.sin(ang_r)
    perp_x, perp_y = -sin_a, cos_a
    hw = LAT_W / 2
    LAT_CX = BX0
    LAT_CY = BY0 + BH * 0.42
    far_cx = LAT_CX - LAT_LEN * cos_a
    far_cy = LAT_CY - LAT_LEN * sin_a   # LOWER-LEFT

    fig, ax = _fig(w=11.0, h=12.0)

    # ── Lateral leg ────────────────────────────────────────────────────────
    leg_pts = [
        (LAT_CX + hw*perp_x, LAT_CY + hw*perp_y),
        (far_cx  + hw*perp_x, far_cy  + hw*perp_y),
        (far_cx  - hw*perp_x, far_cy  - hw*perp_y),
        (LAT_CX - hw*perp_x, LAT_CY - hw*perp_y),
    ]
    ax.add_patch(plt.Polygon(leg_pts, closed=True,
                 fc=_CONCRETE, ec=_OUTLINE, lw=1.8, zorder=2))

    # Rebar grid inside leg
    leg_sp = max(0.20, hw * 0.55)
    n_cross = max(3, int(LAT_LEN / leg_sp))
    for i in range(1, n_cross):
        t = i / n_cross
        cx_b = LAT_CX*(1-t) + far_cx*t
        cy_b = LAT_CY*(1-t) + far_cy*t
        ax.plot([cx_b + hw*0.88*perp_x, cx_b - hw*0.88*perp_x],
                [cy_b + hw*0.88*perp_y, cy_b - hw*0.88*perp_y],
                color=_REBAR, lw=0.45, alpha=0.55, zorder=3)
    for f in [0.22, 0.50, 0.78]:
        offset = (f - 0.5) * 2 * hw
        ax.plot([LAT_CX + offset*perp_x, far_cx + offset*perp_x],
                [LAT_CY + offset*perp_y, far_cy + offset*perp_y],
                color=_REBAR, lw=0.45, alpha=0.55, zorder=3)

    # Pipe circle at far end
    ax.add_patch(mpatches.Circle((far_cx, far_cy), hw,
                 fc="white", ec=_OUTLINE, lw=1.4, zorder=3))
    ax.add_patch(mpatches.Circle((far_cx, far_cy), hw * 0.68,
                 fc="none", ec=_DIM, lw=0.6, ls="--", zorder=4))
    ax.plot([LAT_CX, far_cx], [LAT_CY, far_cy],
            color=_DIM, lw=0.7, ls=(0, (6, 3)), zorder=5)

    # ── Main body ──────────────────────────────────────────────────────────
    _rect(ax, BX0, BY0, BW, BH, fc=_CONCRETE, ec=_OUTLINE, lw=2.2, zorder=3)
    msp = max(0.20, BW / 13.0)
    for xi in np.arange(BX0 + msp, BX1, msp):
        ax.plot([xi, xi], [BY0+0.05, BY1-0.05],
                color=_REBAR, lw=0.42, alpha=0.55, zorder=2)
    for yi in np.arange(BY0 + msp, BY1, msp):
        ax.plot([BX0+0.05, BX1-0.05], [yi, yi],
                color=_REBAR, lw=0.42, alpha=0.55, zorder=2)

    # ── Double barrel arches top and bottom ────────────────────────────────
    theta = np.linspace(0, math.pi, 60)
    hw_a = BW * 0.24   # each arch = body half-width / 2
    for cx_off in [-BW*0.25, BW*0.25]:
        cx_a = BX0 + BW/2 + cx_off
        for sign, base_y in [(+1, BY1), (-1, BY0)]:
            ax.plot(cx_a + hw_a * np.cos(theta),
                    base_y + sign * arch_h * np.sin(theta),
                    color=_OUTLINE, lw=1.0, ls="--", zorder=4)
            ax.plot(cx_a + hw_a*0.76 * np.cos(theta),
                    base_y + sign * arch_h*0.60 * np.sin(theta),
                    color=_OUTLINE, lw=1.0, zorder=4)

    # ── Pipe opening: solid circle + 3 concentric hoop rings ──────────────
    ax.add_patch(mpatches.Circle((PCX, PCY), PR,
                 fc="white", ec=_OUTLINE, lw=1.5, zorder=5))
    for k in range(1, 5):
        r = PR + k * hsp
        if r > BW * 0.44: break
        ax.add_patch(mpatches.Circle((PCX, PCY), r, fc="none",
                     ec=_OUTLINE, lw=0.9 if k < 4 else 0.6,
                     ls="-" if k < 4 else "--", zorder=5))

    # ── Centerlines ────────────────────────────────────────────────────────
    dash = (0, (7, 3))
    ax.plot([PCX, PCX], [BY0 - arch_h*0.55, BY1 + arch_h*0.55],
            color=_DIM, lw=0.7, ls=dash, zorder=6)
    ax.plot([BX0-0.22, BX1+0.22], [PCY, PCY],
            color=_DIM, lw=0.7, ls=dash, zorder=6)
    d = 0.09
    ax.plot([PCX-d, PCX+d], [PCY, PCY], color=_DIM, lw=0.9, zorder=7)
    ax.plot([PCX, PCX], [PCY-d, PCY+d], color=_DIM, lw=0.9, zorder=7)

    # ── Annotation helper ─────────────────────────────────────────────────
    def _ann(text, tx, ty, arx, ary, ha="left", fs=6.5):
        ax.annotate(text, xy=(arx, ary), xytext=(tx, ty),
                    fontsize=fs, color=_LABEL, ha=ha, va="center",
                    arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.8),
                    zorder=9)

    # ── Annotations ───────────────────────────────────────────────────────
    ax.text(BX0 - 0.25, BY1 + arch_h*0.32,
            "NOT ALL Reinf\nSHOWN ABOVE LINE",
            ha="right", va="center", fontsize=6.5, color=_LABEL, linespacing=1.35)
    ax.plot([BX0 - 0.25, PCX], [BY0 + BH*0.80, BY0 + BH*0.80],
            color=_DIM, lw=0.6, ls=(0, (4, 3)), zorder=3)

    _ann('ADDITIONAL\n"a" BARS,\nTot 3',
         BX1 + 0.18, BY1 - BH*0.10, PCX + PR*0.72, BY1 - BH*0.06)

    ay_top = BY0 + BH*0.80
    ay_bot = BY1 - BH*0.06
    ax.annotate("", xy=(BX1 + 0.70, ay_top), xytext=(BX1 + 0.70, ay_bot),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.7,
                                mutation_scale=6, shrinkA=0, shrinkB=0))
    ax.text(BX1 + 0.85, (ay_top + ay_bot)/2, "2'-0\"\nTyp",
            ha="left", va="center", fontsize=6.5, color=_LABEL)

    _ann('#6 @ 6,\nTyp', BX1 + 0.22, PCY + PR*0.55,
         PCX + PR + hsp*2, PCY + PR*0.30)
    _ann('#6 O', BX1 + 0.22, PCY - PR*0.40, PCX + PR + hsp, PCY - PR*0.20)
    _ann('ADDITIONAL\n"a" BARS,\nTot 3', BX1 + 0.22, BY0 + BH*0.25,
         PCX + PR*0.72, BY0 + BH*0.28)
    _ann('"a" BARS', BX1 + 0.22, BY0 + BH*0.08,
         BX0 + BW*0.72, BY0 + BH*0.11)

    t_l = 0.52
    mlx = LAT_CX*(1-t_l) + far_cx*t_l
    mly = LAT_CY*(1-t_l) + far_cy*t_l
    _ann('#4, Typ', mlx - hw*perp_x - 0.55, mly - hw*perp_y - 0.20,
         mlx - hw*perp_x*0.5, mly - hw*perp_y*0.5)

    ax.text(far_cx - hw - 0.65, far_cy - 0.12,
            'C\nSEE NOTES 9\nAND 10',
            ha="right", va="center", fontsize=6.5, color=_LABEL, linespacing=1.3)
    ax.annotate("", xy=(far_cx - hw*0.55, far_cy - hw*0.25),
                xytext=(far_cx - hw - 0.32, far_cy - 0.08),
                arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.7))

    ax.text(BX0 - 0.38, BY0 + BH*0.32,
            "REINFORCEMENT SAME\nAS THE OPPOSITE\nWALL AT BOTH SIDES\nOF THE OPENING",
            fontsize=6, color=_DIM, va="center", ha="right", linespacing=1.35)
    ax.annotate("", xy=(BX0, PCY - 0.42), xytext=(BX0 - 0.08, BY0 + BH*0.34),
                arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.7))

    # ── B dimension across leg ─────────────────────────────────────────────
    t_b = 0.22
    bx = LAT_CX*(1-t_b) + far_cx*t_b
    by_b = LAT_CY*(1-t_b) + far_cy*t_b
    ax.annotate("", xy=(bx + hw*perp_x, by_b + hw*perp_y),
                xytext=(bx - hw*perp_x, by_b - hw*perp_y),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8,
                                mutation_scale=7, shrinkA=0, shrinkB=0))
    ax.text(bx + hw*perp_x + 0.08, by_b + hw*perp_y + 0.08, "B",
            ha="left", va="bottom", fontsize=8.5, color=_LABEL, fontweight="bold")

    # SKEW label
    t_sk = 0.62
    skx = LAT_CX*(1-t_sk) + far_cx*t_sk
    sky = LAT_CY*(1-t_sk) + far_cy*t_sk
    leg_ang = math.degrees(math.atan2(far_cy - LAT_CY, far_cx - LAT_CX))
    ax.text(skx - hw*perp_x*0.4 - 0.15, sky - hw*perp_y*0.4 - 0.08,
            "SKEW", ha="right", va="top", fontsize=7.5,
            color=_LABEL, fontweight="bold", rotation=leg_ang)

    # ── Dimensions ────────────────────────────────────────────────────────
    d1_y = BY1 + arch_h*1.68
    d2_y = BY0 - arch_h*1.68
    _ext_dim_h(ax, BX0, BX1, d1_y, d1_y + 0.55, "D₁",
               spot=_hs("d1_in", label="Pipe D1", value=_lp_in("d1_in")))
    _ext_dim_h(ax, BX0, BX1, d2_y, d2_y - 0.55, "D₂",
               spot=_hs("d2_in", label="Pipe D2", value=_lp_in("d2_in")))

    lx = BX1 + 1.30
    ax.annotate("", xy=(lx, BY1), xytext=(lx, BY0),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                mutation_scale=9, shrinkA=0, shrinkB=0))
    ax.plot([BX1, lx], [BY0, BY0], color=_DIM, lw=0.4)
    ax.plot([BX1, lx], [BY1, BY1], color=_DIM, lw=0.4)
    ax.text(lx + 0.14, (BY0+BY1)/2, "LENGTH\nSEE NOTE 8",
            ha="left", va="center", fontsize=7, color=_LABEL,
            fontweight="bold", linespacing=1.3)

    # ── PLAN title underlined ─────────────────────────────────────────────
    mid_x = (BX0 + BX1) / 2
    ty = d2_y - 1.10
    ax.text(mid_x, ty, "PLAN", ha="center", va="top",
            fontsize=11, color=_LABEL, fontweight="bold")
    ax.plot([mid_x - 0.55, mid_x + 0.55], [ty - 0.26, ty - 0.26],
            color=_LABEL, lw=1.2)
    ax.text(mid_x, ty - 0.42, "Not all reinforcement shown for clarity",
            ha="center", va="top", fontsize=6.5, color=_DIM, style="italic")

    # ---- Bar-tag zones ----
    # Plan of the box: the roof and invert mats overlay each other here, so they
    # are separated by position rather than by depth. PCX/PCY is the manhole and
    # main-pipe centre; D1 runs out the top of the box and D2 out the bottom.
    zone(ax, "wall_left",       BX0 + BW * 0.04,  BY0 + BH * 0.55)
    zone(ax, "deck",            BX0 + BW * 0.26,  BY0 + BH * 0.30)
    zone(ax, "floor",           BX0 + BW * 0.26,  BY0 + BH * 0.72)
    zone(ax, "wall_right",      BX1 - BW * 0.04,  BY0 + BH * 0.55)
    zone(ax, "wall_top",        BX0 + BW * 0.68,  BY1 - BH * 0.04)
    zone(ax, "pipe_opening",    PCX + PR * 0.30,  BY1 - BH * 0.16)
    zone(ax, "pipe_opening_2",  PCX + PR * 0.30,  BY0 + BH * 0.16)
    zone(ax, "manhole",         PCX + PR * 0.62,  PCY + PR * 0.62)

    ax.set_xlim(far_cx - 1.5, BX1 + 3.2)
    ax.set_ylim(ty - 0.55, BY1 + arch_h + 2.2)
    _title(ax, "JUNCTION STRUCTURE  —  PLAN VIEW (D91A/D91B)")
    return _to_png(fig)


def _cyl_break(ax, cx, cy, px, py, ux, uy, od, depth, n=80, lw=2.0):
    """Scalloped 'broken-cylinder' end cap. (cx,cy)=cap centre; (px,py)=unit
    across the diameter; (ux,uy)=unit along the axis toward the body. The
    scallops bulge in the -(ux,uy) direction (away from the body)."""
    xs, ys = [], []
    for i in range(n + 1):
        tt = -0.5 + i / n
        bx = cx + tt * od * px
        by = cy + tt * od * py
        h = depth * abs(math.sin(2 * math.pi * (tt + 0.5)))
        xs.append(bx - ux * h)
        ys.append(by - uy * h)
    ax.plot(xs, ys, color=_OUTLINE, lw=lw, zorder=4, solid_capstyle="round")


def _pipe_cyl(ax, cx, cy, ang_deg, length, od, *, lw=2.0, zorder=3):
    """A pipe in plan: broken cap at (cx,cy); axis at ang_deg pointing toward the
    body for `length`. Two side walls + scalloped cap + dash-dot centreline."""
    a = math.radians(ang_deg)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux
    r = od / 2.0
    for sgn in (-1, 1):
        sx, sy = cx + sgn * r * px, cy + sgn * r * py
        ax.plot([sx, sx + ux * length], [sy, sy + uy * length],
                color=_OUTLINE, lw=lw, zorder=zorder)
    _cyl_break(ax, cx, cy, px, py, ux, uy, od, od * 0.16, lw=lw)
    ax.plot([cx - ux * 0.4, cx + ux * length], [cy - uy * 0.4, cy + uy * length],
            color=_DIM, lw=0.7, ls="-.", zorder=zorder - 1)


def _diag_junction_PROG() -> bytes:
    """(inactive) Programmatic junction plan — kept for reference; the active
    diagram uses the static drawing in static/diagrams/.

    Main line barrel (vertical) running through a top-slab junction box, a
    skewed inlet pipe, an optional manhole riser, top-slab rebar mat + diagonal
    corner bars, and centrelines. Driven by Span / Length / D1 / D2 / manhole.
    """
    S   = float(_LIVE_PARAMS.get("span_ft",   5.0))      # inside span (box clear)
    Ln  = float(_LIVE_PARAMS.get("length_ft", 5.0))      # box length
    D1  = float(_LIVE_PARAMS.get("d1_in", 36.0)) / 12.0  # inlet (skew) diameter
    D2  = float(_LIVE_PARAMS.get("d2_in", 24.0)) / 12.0  # outlet (barrel) diameter
    manhole = str(_LIVE_PARAMS.get("has_manhole", "No")).strip().lower() \
        in ("yes", "true", "1", "y")

    t = 0.83                                  # display wall thickness (~10")
    W = S + 2 * t                             # outside box width
    H = Ln + 2 * t                            # outside box length
    bx0, bx1 = -W / 2, W / 2
    by0, by1 = -H / 2, H / 2

    fig, ax = _fig(w=10.0, h=10.0)

    # ── Main line barrel (vertical), shown running through the box ───────────
    Db  = max(D2, S * 0.55)
    ext = 0.34 * H
    for sgn in (-1, 1):
        ax.plot([sgn * Db / 2, sgn * Db / 2], [by0 - ext, by1 + ext],
                color=_OUTLINE, lw=2.0, zorder=2)
    _cyl_break(ax, 0.0, by1 + ext, 1, 0, 0, -1, Db, Db * 0.16)   # top (bulge up)
    _cyl_break(ax, 0.0, by0 - ext, 1, 0, 0,  1, Db, Db * 0.16)   # bottom (bulge down)

    # ── Junction box (top slab footprint) + rebar mat + diagonals ───────────
    _rect(ax, bx0, by0, W, H, fc="none", ec=_OUTLINE, lw=2.2, zorder=4)
    m = 0.35
    _rebar_grid(ax, bx0 + m, by0 + m, W - 2 * m, H - 2 * m,
                nx=max(6, int(W * 1.6)), ny=max(6, int(H * 1.6)), margin=0.0)
    ax.plot([bx0 + m, bx1 - m], [by0 + m, by1 - m], color=_REBAR, lw=0.9, zorder=5)
    ax.plot([bx0 + m, bx1 - m], [by1 - m, by0 + m], color=_REBAR, lw=0.9, zorder=5)

    # ── Skewed inlet pipe entering the upper-left of the box ────────────────
    bodyang = -45.0                                   # axis points down-right (into box)
    a = math.radians(bodyang)
    ux, uy = math.cos(a), math.sin(a)
    conn_x, conn_y = bx0 + W * 0.22, by1 - H * 0.22   # where it meets the box
    inlet_len = 0.5 * W
    cap_x, cap_y = conn_x - ux * inlet_len, conn_y - uy * inlet_len
    _pipe_cyl(ax, cap_x, cap_y, bodyang, inlet_len + 0.5, D1)

    # ── Manhole riser (offset right of centre) ──────────────────────────────
    if manhole:
        mr = min(W, H) * 0.20
        mcx, mcy = W * 0.13, 0.0
        ax.add_patch(mpatches.Circle((mcx, mcy), mr, fc="#cccccc", ec=_OUTLINE,
                                     lw=1.6, zorder=6))
        for k in (1, 2):
            ax.add_patch(mpatches.Circle((mcx, mcy), mr + 0.07 * k, fill=False,
                                         ec=_OUTLINE, lw=1.0, zorder=6))
        ax.plot([mcx - 0.13, mcx + 0.13], [mcy, mcy], color=_OUTLINE, lw=1.0, zorder=7)
        ax.plot([mcx, mcx], [mcy - 0.13, mcy + 0.13], color=_OUTLINE, lw=1.0, zorder=7)
        ax.annotate("MANHOLE", xy=(mcx + mr * 0.7, mcy + mr * 0.7),
                    xytext=(bx1 + 0.6, by1 * 0.45), fontsize=7, color=_LABEL,
                    ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))

    # ── Centrelines ─────────────────────────────────────────────────────────
    ax.plot([0, 0], [by0 - ext - 0.7, by1 + ext + 0.7], color=_DIM, lw=0.7,
            ls="-.", zorder=1)
    ax.plot([bx0 - 0.7, bx1 + 0.7], [0, 0], color=_DIM, lw=0.7, ls="-.", zorder=1)

    # ── Dimensions + labels (live values via the field map) ─────────────────
    _ext_dim_h(ax, bx0, bx1, by1 + ext + 0.5, by1 + ext + 1.1, "Span")
    _ext_dim_v(ax, by0, by1, bx1, bx1 + 1.4, "Length")
    _dim_h(ax, -Db / 2, Db / 2, by0 - ext - 0.5, "D2", gap=0.16, fontsize=8, below=True)
    # D1 across the skewed pipe (perpendicular to its axis, near the cap)
    pxa, pya = -uy, ux
    d1a = (cap_x - pxa * D1 / 2, cap_y - pya * D1 / 2)
    d1b = (cap_x + pxa * D1 / 2, cap_y + pya * D1 / 2)
    ax.annotate("", xy=d1b, xytext=d1a,
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                mutation_scale=8, shrinkA=0, shrinkB=0))
    ax.text(cap_x - ux * 0.5, cap_y - uy * 0.5, _aug_label("D1"), ha="center",
            va="center", fontsize=8, color=_LABEL, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
    ax.text(bx0 - 0.2, by0 - ext - 0.5, _aug_label("HB"), ha="right", va="center",
            fontsize=7.5, color=_LABEL, fontweight="bold")

    ax.set_xlim(bx0 - 3.0, bx1 + 3.2)
    ax.set_ylim(by0 - ext - 2.2, by1 + ext + 3.4)
    _title(ax, "JUNCTION STRUCTURE — PLAN VIEW (D91A/D91B)", y=0.99)
    return _to_png(fig)


def _diag_junction_UNUSED() -> bytes:
    """
    Plan-view diagram of D91A Junction Structure, redrawn in CNSTRUCT style.
    Geometry traced line-by-line from the Caltrans D91A plan sheet.
    """
    import numpy as np
    from matplotlib.patches import Polygon as MplPolygon, Ellipse

    fig, ax = _fig(9.0, 8.0)
    ax.set_xlim(-2.2, 8.5)
    ax.set_ylim(-1.0, 8.2)

    # ── Geometry ──────────────────────────────────────────────────────────────
    BX0, BY0 = 2.2, 0.4          # main body bottom-left
    BW,  BH  = 3.8, 6.2          # body width, height
    BX1, BY1 = BX0 + BW, BY0 + BH

    PR   = 0.80                   # pipe radius
    PCX  = BX0 + BW * 0.50       # pipe centre x (body centre)
    PCY  = BY0 + BH * 0.62       # pipe centre y

    # Lateral leg — 38° pointing upper-left
    LAT_ANGLE = 38.0
    LAT_W     = 1.55              # leg full width (matches pipe diameter)
    LAT_LEN   = 2.05
    LAT_CX    = BX0
    LAT_CY    = PCY
    ang_r     = math.radians(LAT_ANGLE)
    cos_a, sin_a = math.cos(ang_r), math.sin(ang_r)
    perp_x, perp_y = -sin_a, cos_a   # unit vector perpendicular to leg axis
    hw = LAT_W / 2

    far_cx = LAT_CX - LAT_LEN * cos_a
    far_cy = LAT_CY + LAT_LEN * sin_a

    leg_pts = np.array([
        [LAT_CX + hw * perp_x, LAT_CY + hw * perp_y],
        [far_cx  + hw * perp_x, far_cy  + hw * perp_y],
        [far_cx  - hw * perp_x, far_cy  - hw * perp_y],
        [LAT_CX - hw * perp_x, LAT_CY - hw * perp_y],
    ])

    # ── Draw lateral leg ──────────────────────────────────────────────────────
    leg_patch = MplPolygon(leg_pts, closed=True,
                           facecolor=_CONCRETE, edgecolor=_OUTLINE,
                           lw=1.8, zorder=2)
    ax.add_patch(leg_patch)

    # Pipe circular cross-section at far end of lateral leg
    pipe_end = plt.Circle((far_cx, far_cy), PR,
                           facecolor="white", edgecolor=_OUTLINE,
                           lw=1.4, zorder=3)
    ax.add_patch(pipe_end)
    # Inner dashed ring (wall thickness suggestion)
    pipe_end_in = plt.Circle((far_cx, far_cy), PR * 0.72,
                              facecolor="none", edgecolor=_DIM,
                              lw=0.6, ls="--", zorder=4)
    ax.add_patch(pipe_end_in)

    # Dashed centre-line along lateral leg axis
    ax.plot([LAT_CX, far_cx], [LAT_CY, far_cy],
            color=_DIM, lw=0.7, ls=(0, (6, 3)), zorder=5)

    # ── Draw main body on top (covers leg junction) ───────────────────────────
    body_patch = mpatches.Rectangle((BX0, BY0), BW, BH,
                                    facecolor=_CONCRETE, edgecolor=_OUTLINE,
                                    lw=2.0, zorder=3)
    ax.add_patch(body_patch)

    # Pipe hole (cut-out)
    pipe_hole = plt.Circle((PCX, PCY), PR,
                            facecolor="white", edgecolor=_OUTLINE,
                            lw=1.5, zorder=5)
    ax.add_patch(pipe_hole)

    # Pipe hoop ring (D bar — dashed circle outside pipe OD)
    pipe_hoop = plt.Circle((PCX, PCY), PR + 0.10,
                            facecolor="none", edgecolor=_OUTLINE,
                            lw=0.9, ls="--", zorder=5)
    ax.add_patch(pipe_hoop)

    # ── Centre-lines ──────────────────────────────────────────────────────────
    dash_style = (0, (7, 3))
    ax.plot([PCX, PCX], [BY0 - 0.2, BY1 + 0.2],
            color=_DIM, lw=0.7, ls=dash_style, zorder=6)
    ax.plot([BX0 - 0.2, BX1 + 0.2], [PCY, PCY],
            color=_DIM, lw=0.7, ls=dash_style, zorder=6)

    # ── Rebar dots ───────────────────────────────────────────────────────────
    def _dot(x, y):
        ax.plot(x, y, "o", ms=4.5, color=_REBAR, zorder=7)

    # A bars — top and bottom faces
    for ax_x in [BX0 + 0.22, PCX + 0.22]:
        _dot(ax_x, BY1 - 0.16)
        _dot(ax_x, BY0 + 0.16)

    # E bars — corners top and bottom
    for ex in [BX0 + 0.16, BX1 - 0.16]:
        _dot(ex, BY1 - 0.16)
        _dot(ex, BY0 + 0.16)

    # B bars — lateral leg near and far ends
    for frac in [0.18, 0.82]:
        bx = LAT_CX * (1 - frac) + far_cx * frac
        by = LAT_CY * (1 - frac) + far_cy * frac
        _dot(bx + hw * 0.75 * perp_x, by + hw * 0.75 * perp_y)
        _dot(bx - hw * 0.75 * perp_x, by - hw * 0.75 * perp_y)

    # C bars — left and right sides of body
    for cy in [BY0 + BH * 0.27, BY0 + BH * 0.73]:
        _dot(BX0 + 0.16, cy)
        _dot(BX1 - 0.16, cy)

    # D bars — pipe hoop positions
    _dot(PCX - PR - 0.10, PCY)
    _dot(PCX, PCY + PR + 0.10)

    # ── Leader callouts ───────────────────────────────────────────────────────
    _lbl_kw = dict(fontsize=8.5, color=_LABEL, fontweight="bold", zorder=9,
                   bbox=dict(boxstyle="circle,pad=0.28", fc="white",
                             ec=_OUTLINE, lw=1.1))

    def _leader(tx, ty, lx, ly, label):
        ax.annotate("", xy=(lx, ly), xytext=(tx, ty),
                    arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.9), zorder=8)
        ax.text(tx, ty, label, ha="center", va="center", **_lbl_kw)

    # E and A — top face (left-to-right: E, A, A, E)
    _leader(BX0 + 0.16, BY1 + 0.60, BX0 + 0.16, BY1 - 0.16, "E")
    _leader(BX0 + 0.55, BY1 + 0.60, BX0 + 0.22, BY1 - 0.16, "A")
    _leader(PCX + 0.22, BY1 + 0.60, PCX + 0.22, BY1 - 0.16, "A")
    _leader(BX1 - 0.16, BY1 + 0.60, BX1 - 0.16, BY1 - 0.16, "E")

    # E and A — bottom face
    _leader(BX0 + 0.16, BY0 - 0.58, BX0 + 0.16, BY0 + 0.16, "E")
    _leader(BX0 + 0.50, BY0 - 0.58, BX0 + 0.22, BY0 + 0.16, "A")

    # B — lateral leg (near body, and near far end)
    near_top_x = LAT_CX + hw * perp_x
    near_top_y = LAT_CY + hw * perp_y
    _leader(near_top_x - 0.45, near_top_y + 0.55, near_top_x, near_top_y, "B")
    far_bot_x = far_cx - hw * perp_x
    far_bot_y = far_cy - hw * perp_y
    _leader(far_bot_x - 0.60, far_bot_y - 0.25, far_bot_x, far_bot_y, "B")

    # C — sides of body
    _leader(BX0 - 0.85, BY0 + BH * 0.73, BX0 + 0.16, BY0 + BH * 0.73, "C")
    _leader(BX1 + 0.85, BY0 + BH * 0.27, BX1 - 0.16, BY0 + BH * 0.27, "C")

    # D — pipe hoop (two callouts)
    _leader(PCX + PR + 1.0, PCY + 0.70,  PCX, PCY + PR + 0.10, "D")
    _leader(PCX - PR - 1.0, PCY - 0.50,  PCX - PR - 0.10, PCY, "D")

    # ── Note text ─────────────────────────────────────────────────────────────
    note_x = BX0 - 0.35
    note_y = BY0 + BH * 0.28
    ax.text(note_x, note_y,
            "REINFORCEMENT SAME\nAS THE OPPOSITE\nWALL AT BOTH SIDES\nOF THE OPENING",
            fontsize=6.5, color=_DIM, va="center", ha="right", linespacing=1.45)
    ax.annotate("", xy=(BX0, PCY - 0.40), xytext=(note_x + 0.05, note_y + 0.25),
                arrowprops=dict(arrowstyle="-", color=_DIM, lw=0.7), zorder=8)

    # ── Dimensions ────────────────────────────────────────────────────────────
    _ext_dim_h(ax, BX0, BX1, BY0, BY0 - 0.72, "Span")
    _ext_dim_v(ax, BY0, BY1, BX1, BX1 + 0.95, "HB")

    # ── Title & compass ───────────────────────────────────────────────────────
    _title(ax, "JUNCTION STRUCTURE — PLAN VIEW (D91A/D91B)")
    _subtitle(ax, "Caltrans standard plan — reinforcement layout")
    _axes_compass(ax, -2.0, -0.7)

    return _to_png(fig)


def _diag_dual_slab() -> bytes:
    """Plan view of dual slab -- Slab A and Slab B side by side."""
    La, Wa = 5.0, 3.0
    Lb, Wb = 4.0, 2.5
    gap = 0.3

    fig, ax = _fig(8.5, 5.5)
    ax.set_xlim(-1.2, La + gap + Lb + 1.8)
    ax.set_ylim(-1.2, max(Wa, Wb) + 1.5)

    # Slab A
    _rect(ax, 0, 0, La, Wa, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rebar_grid(ax, 0, 0, La, Wa, nx=5, ny=4, margin=0.2)
    ax.text(La / 2, Wa / 2, "Slab A", ha="center", va="center",
            fontsize=9, color=_LABEL, fontweight="bold", zorder=5)

    # Slab B
    bx = La + gap
    _rect(ax, bx, 0, Lb, Wb, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)
    _rebar_grid(ax, bx, 0, Lb, Wb, nx=4, ny=3, margin=0.2)
    ax.text(bx + Lb / 2, Wb / 2, "Slab B", ha="center", va="center",
            fontsize=9, color=_LABEL, fontweight="bold", zorder=5)

    _ext_dim_h(ax, 0, La, 0, -0.7, "A-L")
    _ext_dim_v(ax, 0, Wa, La + 0.15, La + 0.35, "A-W", fontsize=8)
    _ext_dim_h(ax, bx, bx + Lb, max(Wa, Wb), max(Wa, Wb) + 0.6, "B-L")
    _ext_dim_v(ax, 0, Wb, bx + Lb, bx + Lb + 0.7, "B-W")

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, "DUAL SLAB -- PLAN VIEW")

    return _to_png(fig)


def _diag_collar() -> bytes:
    """Plan view of pipe collar -- L x W rectangle around pipe."""
    L, W = 5.0, 4.2
    pipe_r = 1.0

    fig, ax = _fig(7.0, 5.5)
    ax.set_xlim(-1.2, L + 1.8)
    ax.set_ylim(-1.2, W + 1.5)

    _rect(ax, 0, 0, L, W, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)

    # Pipe
    pipe = mpatches.Circle((L / 2, W / 2), pipe_r, fc="white", ec=_OUTLINE, lw=1.5, zorder=3)
    ax.add_patch(pipe)
    ax.text(L / 2, W / 2, "pipe", ha="center", va="center", fontsize=7, color="#555", zorder=4)

    # Rebar mat (avoiding pipe area)
    for xi in [0.5, 1.2, 3.8, 4.5]:
        ax.plot([xi, xi], [0.2, W - 0.2], color=_REBAR, lw=0.9, zorder=4)
    for yi in [0.5, 1.2, 3.0, 3.7]:
        ax.plot([0.2, L - 0.2], [yi, yi], color=_REBAR, lw=0.9, zorder=4)

    _ext_dim_h(ax, 0, L, 0, -0.7, "L")
    _ext_dim_v(ax, 0, W, L, L + 0.7, "W")

    # Bar tags (2D coverage, 2026-11-11). Long bars (C1) run along L, so they
    # are the horizontal lines; short bars (C2) the vertical ones. Each tip
    # sits on a drawn line, clear of the pipe and of the L / W dimensions.
    zone(ax, "mat_long", 0.85, 3.7, kind="hline", approach="above")
    zone(ax, "mat_short", 0.5, 2.1, kind="vline", approach="left")

    _axes_compass(ax, -0.9, -1.0)
    _title(ax, "CONCRETE PIPE COLLAR -- PLAN VIEW")

    return _to_png(fig)


def _diag_rect_collar() -> bytes:
    """Rectangular Concrete Collar (Draft): the full parametric review sheet
    (Section A-A, side elevation, plan, bar details, barlist) drawn from the
    same solve as the barlist. Falls back to template defaults when the call
    carries no live params."""
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    from web.collar_sheet import render_rect_collar_sheet

    t = TEMPLATE_REGISTRY["Rectangular Concrete Collar (Draft)"]
    params = {f.name: f.default for f in t.inputs}
    params.update({k: v for k, v in _LIVE_PARAMS.items() if v not in (None, "")})
    return render_rect_collar_sheet(params, dpi=110)


def _diag_d84_wingwall() -> bytes:
    """D84 Wingwall — Typical Layout matching Caltrans D84 standard.
    ELEVATION: tapered side profile (H at box face, toe at right).
    PLAN: footprint from above (L × B, optional footing dashed).
    """
    LOL = float(_LIVE_PARAMS.get("wall_length_ft", 10.0))
    H   = float(_LIVE_PARAMS.get("wall_height_ft",  6.0))

    # Scale driven by the elevation panel (L wide, H tall)
    s = min(5.5 / max(LOL, 1.0), 2.8 / max(H, 1.0))
    s = max(s, 0.20)

    # Toe height per D84: small, ~1'-0" min (or 0 for clean tip)
    H_toe = max(0.0, min(1.0, H * 0.10))

    fig, ax = _fig(w=11.0, h=8.0)

    # ── ELEVATION ──────────────────────────────────────────────────────────
    ex = 1.0
    ey = 2.2           # y = footing top / wall base (elevated to leave plan room)

    # Wall body trapezoid
    wall_pts = [
        (ex,          ey),
        (ex + LOL*s,  ey),
        (ex + LOL*s,  ey + H_toe*s),
        (ex,          ey + H*s),
    ]
    ax.add_patch(plt.Polygon(wall_pts, closed=True,
                 fc=_CONCRETE, ec=_OUTLINE, lw=2.0, zorder=2))

    # Footing baseline (dashed)
    ax.plot([ex - 0.3, ex + LOL*s + 0.3], [ey, ey],
            color=_DIM, lw=0.8, ls="--", zorder=1)

    # "LENGTH OF WINGWALL 'L'" at top
    _ext_dim_h(ax, ex, ex + LOL*s, ey + H*s, ey + H*s + 0.72, "L")
    ax.text((ex * 2 + LOL*s) / 2, ey + H*s + 0.92,
            "LENGTH OF WINGWALL", ha="center", va="bottom",
            fontsize=7, color=_DIM)

    # H on left, toe height on right
    _ext_dim_v(ax, ey, ey + H*s, ex, ex - 0.60, "H")
    if H_toe > 0.05:
        ax.annotate("", xy=(ex + LOL*s + 0.30, ey + H_toe*s),
                    xytext=(ex + LOL*s + 0.30, ey),
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.8,
                                   mutation_scale=7, shrinkA=0, shrinkB=0))

    # Corner labels
    ax.text(ex + 0.08, ey + H*s + 0.10, "TOE OF\nSLOPE",
            ha="left", va="bottom", fontsize=6.5, color=_LABEL, fontweight="bold")
    ax.text(ex + LOL*s * 0.52, ey + H*s * 0.62 + H_toe*s * 0.38 + 0.08,
            "TOP OF WALL", ha="center", va="bottom",
            fontsize=6.5, color=_DIM, style="italic")
    ax.text((ex * 2 + LOL*s) / 2, ey - 0.10, "TOP OF FOOTING",
            ha="center", va="top", fontsize=6.5, color=_DIM)

    ax.text((ex * 2 + LOL*s) / 2, ey + H*s * 0.42, "ELEVATION",
            ha="center", va="center", fontsize=8, color=_LABEL,
            fontweight="bold", alpha=0.18, zorder=1)

    # ── PLAN ───────────────────────────────────────────────────────────────
    py_top = ey - 1.0          # top edge of plan rectangle
    B_disp = 0.55              # display width for the wall in plan (B shown)
    px = ex

    # Wall rectangle (plan footprint)
    _rect(ax, px, py_top - B_disp, LOL*s, B_disp,
          fc=_CONCRETE, ec=_OUTLINE, lw=2.0)

    # "WALL LOL" label on left
    ax.text(px - 0.15, py_top - B_disp / 2, "WALL LOW",
            ha="right", va="center", fontsize=7, color=_LABEL, fontweight="bold")

    # L dimension at top of plan
    _ext_dim_h(ax, px, px + LOL*s, py_top, py_top + 0.45, "L")

    # B dimension on right
    _ext_dim_v(ax, py_top - B_disp, py_top, px + LOL*s, px + LOL*s + 0.50, "B")

    # Optional footing lines (dashed, wider than the wall)
    ftg_ext = 0.22
    for yf in [py_top - B_disp - ftg_ext, py_top + ftg_ext]:
        ax.plot([px - 0.15, px + LOL*s + 0.15], [yf, yf],
                color=_DIM, lw=0.7, ls="--", zorder=1)
    ax.text(px - 0.15, py_top - B_disp - ftg_ext - 0.08,
            "OPTIONAL FOOTING LINES", ha="left", va="top",
            fontsize=6, color=_DIM, style="italic")

    ax.text((px * 2 + LOL*s) / 2, py_top - B_disp - ftg_ext - 0.42,
            "PLAN — TYPICAL LAYOUT", ha="center", va="top",
            fontsize=8.5, color=_LABEL, fontweight="bold")

    ax.set_xlim(ex - 1.4, ex + LOL*s + 1.4)
    ax.set_ylim(py_top - B_disp - ftg_ext - 0.85, ey + H*s + 1.4)
    _title(ax, "D84 WINGWALL  —  TYPICAL LAYOUT")
    return _to_png(fig)


def _diag_d85_wingwall() -> bytes:
    """
    D85 Wingwall -- elevation view (Type E shown with step at box junction).
    H at box face, stepped profile, n-bars @ 12", o-bars longitudinal, hoops.
    """
    LOL, H, H_step = 7.0, 3.5, 1.5
    step_x = 1.2  # step offset from box face
    ftg_h = 0.45
    box_w = 0.6

    fig, ax = _fig(8.0, 5.5)
    ax.set_xlim(-1.5, LOL + box_w + 2.2)
    ax.set_ylim(-1.5, H + 1.6)

    # Box culvert wall stub
    _rect(ax, -box_w, -ftg_h, box_w, H + ftg_h, fc=_FOOTING, ec=_OUTLINE, lw=1.5, zorder=2)
    ax.text(-box_w / 2, H / 2, "BOX\nWALL", ha="center", va="center",
            fontsize=6, color="#444", zorder=4)

    # Stepped wall profile (Type E): step down from H at x=step_x
    # Lower section: H at box to H_step at step_x, then H_step out to toe
    pts = [
        (0, -ftg_h),
        (LOL, -ftg_h),
        (LOL, 0.4),
        (step_x, H_step),
        (step_x, H),
        (0, H),
    ]
    poly = plt.Polygon(pts, closed=True, fc=_CONCRETE, ec=_OUTLINE, lw=2.0, zorder=2)
    ax.add_patch(poly)

    # Footing
    _rect(ax, -box_w * 0.5, -ftg_h * 2.2, LOL + box_w * 0.5, ftg_h,
          fc=_CONCRETE, ec=_OUTLINE, lw=1.5, zorder=2)
    # Footing rebar B1/B2
    for xi in [0.5, 1.8, 3.2, 5.0, 6.4]:
        ax.plot([xi, xi], [-ftg_h * 2.2 + 0.08, -ftg_h - 0.08],
                color=_REBAR, lw=0.9, zorder=4)
    ax.plot([0.1, LOL - 0.1], [-ftg_h * 1.7, -ftg_h * 1.7],
            color=_REBAR, lw=0.9, zorder=4)

    # n-bars: face bars both faces
    for xi in [0.25, 0.9, 2.0, 3.5, 5.0, 6.5]:
        h_here = H if xi < step_x else H_step + (0.4 - H_step) * (xi - step_x) / (LOL - step_x)
        ax.plot([xi, xi], [-ftg_h + 0.1, h_here - 0.1],
                color=_REBAR, lw=1.0, zorder=4)

    # o-bars: longitudinal both faces (dashed)
    for frac in [0.15, 0.55, 0.85]:
        yi = H * frac
        # Only in tall section (left of step)
        ax.plot([0.1, step_x - 0.05], [yi, yi],
                color=_REBAR, lw=0.9, ls="--", zorder=4)

    # L bars: 2-#5 additional at step (shown as bold dashes at step_x)
    ax.plot([step_x - 0.15, step_x + 0.15], [H_step + 0.2, H_step + 0.2],
            color=_REBAR, lw=2.5, zorder=5)
    ax.plot([step_x - 0.15, step_x + 0.15], [H_step + 0.5, H_step + 0.5],
            color=_REBAR, lw=2.5, zorder=5)

    # Dims
    _ext_dim_h(ax, 0, LOL, -ftg_h * 2.2, -ftg_h * 2.2 - 0.6, "LOW")
    _ext_dim_v(ax, -ftg_h, H, 0, -0.9, "H", fontsize=10)
    _ext_dim_v(ax, -ftg_h, H_step, step_x + 0.1, step_x + 0.85, "H\u2082", fontsize=9)

    _callout(ax, 0.5, H * 0.5, "n1/n2", "#@12\" ea face", angle=145, dist=1.1, fontsize=7)
    _callout(ax, 0.3, H * 0.25, "o1/o2", "Long bars", angle=200, dist=1.0, fontsize=7)
    _callout(ax, step_x, H_step + 0.35, "L1", "2-#5 @ step", angle=45, dist=1.0, fontsize=7)
    _callout(ax, LOL * 0.5, -ftg_h * 1.7, "B1/B2", "Ftg mat", angle=270, dist=0.6, fontsize=7)

    _axes_compass(ax, -1.2, -1.3)
    _title(ax, "D85 WINGWALL (D/E) -- ELEVATION")

    return _to_png(fig)


def _section_bubble(ax, x, y, letter, *, side, size=0.20, fontsize=9):
    """Caltrans section-cut bubble: a circle with the section letter, a short
    stub, and a solid wedge arrow showing the cut/view direction.
      side = 'top' | 'bottom' | 'left' | 'right'  (which way the arrow points)
    """
    ax.add_patch(mpatches.Circle((x, y), size, fc="white", ec=_OUTLINE,
                                 lw=1.4, zorder=8))
    ax.text(x, y, letter, ha="center", va="center", fontsize=fontsize,
            color=_LABEL, fontweight="bold", zorder=9)
    # Stub + filled arrow wedge pointing toward the cut
    d = size * 1.9
    if side in ("top", "bottom"):
        sgn = 1.0 if side == "top" else -1.0
        ax.plot([x, x], [y + sgn * size, y + sgn * (size + d * 0.45)],
                color=_OUTLINE, lw=1.4, zorder=8)
        tip = y + sgn * (size + d)
        base = y + sgn * (size + d * 0.45)
        ax.add_patch(plt.Polygon(
            [(x - size * 0.7, base), (x + size * 0.7, base), (x, tip)],
            closed=True, fc=_OUTLINE, ec=_OUTLINE, zorder=8))
    else:
        sgn = -1.0 if side == "left" else 1.0
        ax.plot([x + sgn * size, x + sgn * (size + d * 0.45)], [y, y],
                color=_OUTLINE, lw=1.4, zorder=8)
        tip = x + sgn * (size + d)
        base = x + sgn * (size + d * 0.45)
        ax.add_patch(plt.Polygon(
            [(base, y - size * 0.7), (base, y + size * 0.7), (tip, y)],
            closed=True, fc=_OUTLINE, ec=_OUTLINE, zorder=8))


def _diag_wingwall_type_d() -> bytes:
    """
    D85 TYPE D STRAIGHT WINGWALL — ELEVATION.

    The wall is a FULL RECTANGLE of constant height with the centered box
    opening; #4 @ 9± both faces both ways fills it and #5 base bars run along
    the bottom. The two diagonals are the channel-bank / fill slope (earth,
    shown with dirt hatching) sloping down against the wall to the box — NOT
    the top edge of the concrete. Section cuts B-B (vertical, through the box)
    and C-C (horizontal, through a wingwall). Box clear span S and clear
    height "H" (5'-0" Max each).
    """
    H_wall = float(_LIVE_PARAMS.get("wall_height_ft", 8.0))   # full height at box
    LOW    = float(_LIVE_PARAMS.get("wall_length_ft", 12.0))  # each wing length

    # Type D applies only to boxes up to 5'-0", so the plan fixes both the box
    # clear span S and clear height "H" at the nominal "5'-0" Max" (the Type-E
    # box span/height inputs do not apply here).
    S  = 5.0
    Hb = min(5.0, H_wall - 0.5)                                # box shorter than wall
    s_lbl  = "5'-0\"\nMax"
    hb_lbl = "5'-0\"\nMax"

    Wtot = 2.0 * LOW + S          # overall elevation width (ft, used as data units)

    fig, ax = _fig(w=12.0, h=12.0 * (H_wall + 4.0) / (Wtot + 3.4))

    # ── Wall envelope (the reinforced elevation) ────────────────────────────
    _rect(ax, 0.0, 0.0, Wtot, H_wall, fc=_CONCRETE, ec=_OUTLINE, lw=2.0, zorder=2)

    # Box opening (centered, sitting on a thin base strip) — double line = walls
    base_strip = min(0.6, H_wall * 0.10)
    bx = (Wtot - S) / 2.0
    by = base_strip
    ax.add_patch(mpatches.Rectangle((bx, by), S, Hb, fc="white", ec=_OUTLINE,
                                    lw=2.0, zorder=5))
    inset = min(S, Hb) * 0.045
    ax.add_patch(mpatches.Rectangle((bx + inset, by + inset), S - 2 * inset,
                                    Hb - 2 * inset, fc="white", ec=_OUTLINE,
                                    lw=1.0, zorder=5))

    # ── #4 @ 9± mat (both ways) — clipped to the wall, hidden behind the box ─
    sp_ft = 9.0 / 12.0
    nx = max(2, int(round(Wtot / sp_ft)))
    ny = max(2, int(round(H_wall / sp_ft)))
    box_l, box_r, box_t = bx, bx + S, by + Hb
    for i in range(nx + 1):
        xi = i * Wtot / nx
        if box_l < xi < box_r:
            # split around the opening
            ax.plot([xi, xi], [0, by],        color=_REBAR, lw=0.6, zorder=3)
            ax.plot([xi, xi], [box_t, H_wall], color=_REBAR, lw=0.6, zorder=3)
        else:
            ax.plot([xi, xi], [0, H_wall], color=_REBAR, lw=0.6, zorder=3)
    for j in range(ny + 1):
        yj = j * H_wall / ny
        if by < yj < box_t:
            ax.plot([0, box_l],     [yj, yj], color=_REBAR, lw=0.6, zorder=3)
            ax.plot([box_r, Wtot],  [yj, yj], color=_REBAR, lw=0.6, zorder=3)
        else:
            ax.plot([0, Wtot], [yj, yj], color=_REBAR, lw=0.6, zorder=3)

    # #5 base bars strip
    ax.plot([0.25, Wtot - 0.25], [by * 0.5, by * 0.5],
            color=_REBAR, lw=2.4, zorder=6)

    # ── Box dimension labels: S (horizontal, upper) and "H" (vertical) ──────
    box_cx = (box_l + box_r) / 2.0
    box_cy = (by + box_t) / 2.0
    # S — horizontal arrow near the top, compact label centred just above it
    yS = by + Hb * 0.80
    ax.annotate("", xy=(box_r - inset * 2, yS), xytext=(box_l + inset * 2, yS),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                mutation_scale=8, shrinkA=0, shrinkB=0), zorder=7)
    ax.text(box_cx, yS + 0.06, "S = 5'-0\" Max", ha="center", va="bottom",
            fontsize=6.5, color=_LABEL, fontweight="bold", zorder=8)
    # "H" — vertical arrow in the lower half, compact label rotated to its left
    ax.annotate("", xy=(box_cx, yS - 0.12), xytext=(box_cx, by + inset * 2),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                mutation_scale=8, shrinkA=0, shrinkB=0), zorder=7)
    ax.text(box_cx - 0.10, (by + yS) / 2.0, "\"H\" = 5'-0\" Max", ha="center",
            va="center", fontsize=6.5, color=_LABEL, fontweight="bold",
            rotation=90, zorder=8)

    cx = Wtot / 2.0

    # ── Callouts ────────────────────────────────────────────────────────────
    ax.annotate("#4 @ 9± BOTH\nFACES BOTH WAYS",
                xy=(box_l * 0.45, H_wall * 0.72),
                # below the title band the shop sheet trims (at H + 1.55 the
                # text was cut off and only its leader showed)
                xytext=(box_l * 0.30, H_wall + 0.45),
                fontsize=8, color=_LABEL, fontweight="bold", ha="left", va="bottom",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.9,
                                connectionstyle="arc3,rad=-0.25"), zorder=9)
    ax.annotate("#5", xy=(Wtot * 0.80, by * 0.5),
                xytext=(Wtot * 0.84, -0.85),
                fontsize=9, color=_LABEL, fontweight="bold", ha="center", va="top",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.9,
                                connectionstyle="arc3,rad=0.2"), zorder=9)

    ax.text(cx, H_wall * 0.45, "ELEVATION", ha="center", va="center",
            fontsize=9, color=_LABEL, fontweight="bold", alpha=0.16, zorder=1)

    # ---- Bar-tag zones ----
    # Elevation of the whole wall with the box opening cut through it.
    # Horizontals and verticals each get their own grid line (2026-11-11;
    # they used to share one point and read as the same bar): a vertical
    # called from above its top end, a horizontal from beyond its left end,
    # both tipped between two crossings.
    zone(ax, "wall_face",   Wtot * 0.20, H_wall * 0.55)
    zone(ax, "grid_vert", 2 * Wtot / nx, (ny - 1.5) * H_wall / ny,
         kind="vline", approach="above")
    zone(ax, "grid_horiz", 0.5 * Wtot / nx, (ny - 2) * H_wall / ny,
         kind="hline", approach="left")
    # "#5 Tot 6" at the base: the drawn #5 line at mid-depth of the base
    # strip (its old point sat on the concrete fill under it).
    zone(ax, "stem_base",   Wtot * 0.30, by * 0.5, kind="hline", approach="below")
    # The top-zone bars (2-#5, #4 Tot 2, parapet hoops) are not drawn on this
    # elevation (they are tagged on Section B-B), and no cutoff wall is drawn
    # either, so stem_top / parapet / cutoff_wall are no longer registered:
    # their tips sat on the concrete fill and on blank paper (2026-11-11).

    ax.set_xlim(-1.7, Wtot + 1.7)
    ax.set_ylim(-1.5, H_wall + 2.3)
    _title(ax, "WINGWALL — TYPE D STRAIGHT (D85)")
    return _to_png(fig)


def _e_step_profile(H: float, LOW: float):
    """Stepped (1.5:1) top profile for a Type E wingwall, full height H at the
    box face dropping to the toe over length LOW.

    Returns (shelves, top, riser, tread) where:
      shelves = [(x0, x1, level), ...]  the horizontal treads (box -> toe)
      top     = [(x, y), ...]           polygon top edge (box -> toe)
    Risers are kept in the plan's 1'-0"-1'-6" band; tread = 1.5 x riser.
    """
    n = max(1, math.ceil(H / 1.5))     # risers <= 1'-6"
    riser = H / n
    tread = 1.5 * riser                 # 1.5:1 slope
    shelves = []
    x, y = 0.0, H
    while y > 1e-6 and x < LOW - 1e-6:
        x1 = min(x + tread, LOW)
        shelves.append((x, x1, y))
        x = x1
        y = y - riser
    if x < LOW - 1e-6:                  # flat toe remainder
        shelves.append((x, LOW, max(0.0, y)))
    top = []
    for (x0, x1, lvl) in shelves:
        top.append((x0, lvl))
        top.append((x1, lvl))
    return shelves, top, riser, tread


def _e_env_h(x: float, shelves) -> float:
    """Wall height at horizontal position x (the tread level containing x)."""
    for (x0, x1, lvl) in shelves:
        if x0 - 1e-9 <= x <= x1 + 1e-9:
            return lvl
    return shelves[-1][2] if shelves else 0.0


def _e_env_x(y: float, shelves) -> float:
    """Right-most x where the wall is at least y tall."""
    xr = 0.0
    for (x0, x1, lvl) in shelves:
        if lvl >= y - 1e-9:
            xr = x1
    return xr


def _e_step_groups(h_in: float, low_in: float, sp_in: float, *, horizontal: bool):
    """Positions (inches) of each step-cut group, in the engine's mark order.

    Mirrors wingwall_rules._e_stepped_rows: bars at i * sp, cut to the 1.5:1
    step envelope, grouped by cut length, longest first -- so group j is the
    engine's mark suffix j (WEk1 = the longest k bars, the bottom band; WEV1 =
    the tallest verticals, at the box face). Uses the engine's own envelope
    functions so the drawing cannot number a step differently from the
    barlist. Returns [] when the engine helpers are unavailable.
    """
    try:
        from vistadetail.engine.rules.wingwall_rules import (
            _BOX_LAP, _E_MIN_BAR, _e_env_h as _eh, _e_env_x as _ex)
    except Exception:
        return []
    groups: dict[float, list[float]] = {}
    n = math.floor((h_in if horizontal else low_in) / sp_in) + 1
    for i in range(n):
        pos = i * sp_in
        raw = _ex(pos, h_in, low_in) if horizontal else _eh(pos, h_in)
        if raw < _E_MIN_BAR:
            continue
        groups.setdefault(math.ceil(raw + _BOX_LAP), []).append(pos)
    return [groups[k] for k in sorted(groups, reverse=True)]


def _e_step_zones(ax, ox: float, H: float, LOW: float, shelves, prefix: str,
                  sp_h: float | None, sp_v: float | None) -> None:
    """One anchor per step-cut group on a Type E panel, each tipped on a bar
    the panel actually drew in that group's step band (horizontals near their
    step-cut end, called from beyond it; verticals near their top, from
    above). Zone names: <prefix>_h<j> / <prefix>_v<j>."""
    cov = 0.18
    h_in, low_in = H * 12.0, LOW * 12.0
    riser = H / max(1, math.ceil(H / 1.5))
    tread = 1.5 * riser
    nh = max(3, int(round(H / 0.9)))
    drawn_h = [j * H / nh for j in range(1, nh)]
    nv = max(3, int(round(LOW / 1.2)))
    drawn_v = [i * LOW / nv for i in range(1, nv)]
    if sp_h:
        for j, ys in enumerate(_e_step_groups(h_in, low_in, sp_h, horizontal=True), 1):
            bands = {math.floor((h_in - y) / (riser * 12.0) + 1e-9) for y in ys}
            ok = [yh for yh in drawn_h
                  if math.floor((H - yh) / riser + 1e-9) in bands
                  and _e_env_x(yh, shelves) > 2 * cov + 0.4]
            ym = sorted(ys)[len(ys) // 2] / 12.0
            if not ok:
                # The schematic's evenly spaced lines miss this group's band:
                # draw the group's own bar where the engine puts it, so the
                # tag lands on the bar it names, not on a neighbouring step's.
                ym = min(max(ym, cov), H - cov)
                xr = _e_env_x(ym, shelves)
                if xr <= 2 * cov + 0.4:
                    continue
                ax.plot([ox + cov, ox + xr - cov], [ym, ym], color=_REBAR, lw=0.9,
                        ls="--" if prefix == "e_in" else "-", zorder=4)
                ok = [ym]
            yh = min(ok, key=lambda v: abs(v - ym))
            # Every horizontal starts at the box face, so it is called from
            # there: a level leader from the left, between the face and the
            # first vertical. From the right, the leaders crossed the
            # verticals' leaders in the void over the slope.
            zone(ax, f"{prefix}_h{j}", ox + cov + 0.30, yh,
                 kind="hline", approach="left")
    if sp_v:
        for j, xs in enumerate(_e_step_groups(h_in, low_in, sp_v, horizontal=False), 1):
            treads = {math.floor(x / (tread * 12.0) + 1e-9) for x in xs}
            ok = [xv for xv in drawn_v
                  if math.floor(xv / tread + 1e-9) in treads
                  and _e_env_h(xv, shelves) > cov + 0.6]
            xm = sorted(xs)[len(xs) // 2] / 12.0
            if not ok:
                # same as above: e.g. the single vertical at the toe end
                xm = min(max(xm, cov), LOW - cov)
                hv = _e_env_h(xm, shelves)
                if hv <= cov + 0.6:
                    continue
                ax.plot([ox + xm, ox + xm], [-0.6, hv - cov], color=_REBAR, lw=0.9,
                        zorder=4)
                ok = [xm]
            xv = min(ok, key=lambda v: abs(v - xm))
            zone(ax, f"{prefix}_v{j}", ox + xv, _e_env_h(xv, shelves) - cov - 0.30,
                 kind="vline", approach="above")


def _e_panel(ax, ox: float, H: float, LOW: float, shelves, top, riser, face: str):
    """Draw one Type E longitudinal section at x-offset ox. face in
    {'outside', 'inside'} selects which reinforcement + callouts to show."""
    cov = 0.18                                  # display cover
    X = lambda v: v + ox

    # ── Stepped concrete profile (founds on RCB slab at y=0) ────────────────
    poly = [(X(0.0), 0.0)] + [(X(px), py) for (px, py) in top] + [(X(LOW), 0.0)]
    ax.add_patch(plt.Polygon(poly, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                             lw=2.0, zorder=2))

    # Footing / cutoff wall block at the box face (bottom-left)
    fw, fh = 1.4, 1.0
    _rect(ax, X(-fw + 0.4), -fh, fw, fh, fc=_FOOTING, ec=_OUTLINE, lw=1.6, zorder=3)
    ax.add_patch(mpatches.Rectangle((X(-fw + 0.6), -fh + 0.18), 0.32, fh - 0.36,
                                    fill=False, ec=_REBAR, lw=1.2, zorder=5))
    for yy in (-fh + 0.22, -0.22):
        ax.plot([X(-fw + 0.5), X(0.9)], [yy, yy], color=_REBAR, lw=1.0, zorder=5)

    # ── 1.5:1 slope diagonal + "L" bars (both faces) ────────────────────────
    x_toe = _e_env_x(0.05, shelves)
    ax.plot([X(0.15), X(x_toe - 0.15)], [H - cov, 0.2],
            color=_REBAR, lw=1.6, zorder=6)
    ax.plot([X(0.30), X(x_toe - 0.05)], [H - cov - 0.22, 0.05],
            color=_REBAR, lw=1.6, zorder=6)

    # ── Vertical bars: #4 @12 (outside) / 'n' bars (inside), step-cut ───────
    nv = max(3, int(round(LOW / 1.2)))
    for i in range(1, nv):
        xv = i * LOW / nv
        hv = _e_env_h(xv, shelves)
        if hv > cov + 0.1:
            ax.plot([X(xv), X(xv)], [-0.6, hv - cov], color=_REBAR,
                    lw=0.9, zorder=4)

    # ── Horizontal step-following bars: 'k' (outside) / 'b'+'e' (inside) ────
    nh = max(3, int(round(H / 0.9)))
    for j in range(1, nh):
        yh = j * H / nh
        xr = _e_env_x(yh, shelves)
        if xr > cov + 0.1:
            ax.plot([X(cov), X(xr - cov)], [yh, yh], color=_REBAR,
                    lw=0.9, ls="--" if face == "inside" else "-", zorder=4)

    # ── #5 along top, Tot 2 (outside face only) ─────────────────────────────
    if face == "outside":
        for off in (cov + 0.06, cov + 0.20):
            tp = [(X(px), py - off) for (px, py) in top]
            xs, ys = zip(*tp)
            ax.plot(xs, ys, color=_REBAR, lw=2.2, zorder=7)

    # ── Section "A-A" markers (view direction) ──────────────────────────────
    _section_bubble(ax, X(LOW * 0.30), H + 0.55, "A", side="bottom", size=0.18)
    _section_bubble(ax, X(LOW * 0.30), -fh - 0.45, "A", side="top", size=0.18)

    # ── Caption ─────────────────────────────────────────────────────────────
    cap_face = "Outside face reinforcement shown" if face == "outside" \
        else "Inside face reinforcement shown"
    ax.text(X(LOW / 2), -fh - 2.05, "LONGITUDINAL SECTION", ha="center",
            va="top", fontsize=8.5, color=_LABEL, fontweight="bold")
    ax.text(X(LOW / 2), -fh - 2.40, cap_face, ha="center", va="top",
            fontsize=7, color="#555", style="italic")


def _diag_wingwall_type_e() -> bytes:
    """
    D85 TYPE E STEPPED WINGWALL (single box culvert) — two longitudinal
    sections (outside-face and inside-face reinforcement), per the standard
    plan. 1.5:1 stepped top, founds on the RCB bottom slab.
    """
    H   = float(_LIVE_PARAMS.get("wall_height_ft", 8.0))
    LOW = float(_LIVE_PARAMS.get("wall_length_ft", 12.0))
    LOW = max(LOW, 2.0)
    shelves, top, riser, tread = _e_step_profile(H, LOW)

    gap = 7.0
    ox_in = LOW + gap                       # inside-face panel offset
    Wfig = (2 * LOW + gap)

    fig, ax = _fig(w=15.0, h=15.0 * (H + 7.0) / (Wfig + 8.0))

    _e_panel(ax, 0.0,   H, LOW, shelves, top, riser, face="outside")
    _e_panel(ax, ox_in, H, LOW, shelves, top, riser, face="inside")

    # ── Outside-panel callouts ──────────────────────────────────────────────
    ax.annotate("#4\n@ 12±", xy=(0.6, H - 0.3), xytext=(-0.3, H + 1.30),
                fontsize=7, color=_LABEL, fontweight="bold", ha="center", va="bottom",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.text(LOW * 0.55, H + 1.30, "\"k\" BARS\nTO CUTOFF WALL",
            ha="center", va="bottom", fontsize=7, color=_LABEL, fontweight="bold")
    # set up and left, clear of the column of per-step 'k' tags below it
    ax.annotate("#5 ALONG TOP\nOF WALL, Tot 2", xy=(0.5, H - 0.15),
                xytext=(-3.75, H + 1.05), fontsize=6.3, color=_LABEL, fontweight="bold",
                ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("#4 @ 12 FOR 4'-8'\nSPANS; EXTEND FROM\nRCB FOR 10'-14'.",
                xy=(LOW * 0.85, _e_env_h(LOW * 0.85, shelves) * 0.5),
                xytext=(LOW + 0.3, H * 0.55), fontsize=6.3, color=_LABEL,
                ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("#4 @ 12 Max", xy=(LOW * 0.30, -0.6),
                xytext=(LOW * 0.40, -1.7), fontsize=6.5, color=_LABEL,
                ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("#4 hoop Typ", xy=(-0.5, -0.6), xytext=(-2.8, -1.7),
                fontsize=6.5, color=_LABEL, ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    _dim_v(ax, H - riser, H, -0.9, "1'-6\"", fontsize=6.5)

    # ── Inside-panel callouts ───────────────────────────────────────────────
    ax.text(ox_in + LOW * 0.30, H + 1.30, "\"b\" BARS and\n\"e\" BARS\n@ 12 Max",
            ha="center", va="bottom", fontsize=6.6, color=_LABEL, fontweight="bold")
    ax.text(ox_in + LOW * 0.92, H + 2.35,
            "IN FIRST TWO STEPS, \"b\" BARS and \"e\" BARS\n"
            "CONTINUED FROM BOX AT SAME SPACING",
            ha="center", va="bottom", fontsize=6.2, color=_LABEL)
    ax.annotate("SLOPE 1½:1 OR AS\nDIRECTED BY ENGINEER.\n"
                "STEPS VARIABLE 1'-0\"\nTO 1'-6\".",
                xy=(ox_in + 0.22 * LOW, H * 0.74),
                xytext=(ox_in - 6.6, H * 0.98), fontsize=6.2, color=_LABEL,
                ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    # Sheet callouts sit at the far side of the gap: the inside face's
    # per-step tags are called from the box face, just left of the panel.
    ax.annotate("\"L\" BARS", xy=(ox_in + LOW * 0.34, H * 0.42),
                xytext=(ox_in - 6.6, H * 0.22), fontsize=7, color=_LABEL,
                fontweight="bold", ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("\"e\" BARS;\nEXTEND #4 @ 12\nFROM RCB",
                xy=(ox_in + LOW * 0.82, _e_env_h(LOW * 0.82, shelves) * 0.6),
                xytext=(ox_in + LOW + 0.3, H * 0.70), fontsize=6.3, color=_LABEL,
                ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("EXTEND #4 @ 12\nFROM RCB INVERT",
                xy=(ox_in + LOW * 0.72, 0.2), xytext=(ox_in + LOW + 0.3, H * 0.34),
                fontsize=6.3, color=_LABEL, ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("\"n\" BARS = RCB \"a\" BARS\n(½ spacing for 10'-14' spans)",
                xy=(ox_in + LOW * 0.55, -0.55),
                xytext=(ox_in + LOW + 0.3, H * 0.04), fontsize=6.3, color=_LABEL,
                ha="left", va="top",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("EXTEND CUTOFF\nBACK 2 STEPS,\nSEE NOTE 1", xy=(ox_in + 0.2, -0.9),
                xytext=(ox_in - 2.0, -2.0), fontsize=6.3, color=_LABEL,
                ha="left", va="top",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.text(ox_in + LOW + 0.3, H + 1.0, "SEE NOTE 3", ha="left", va="center",
            fontsize=6.5, color=_LABEL)
    _dim_v(ax, 0.0, H, ox_in + LOW + 4.0, "H", fontsize=10)
    _dim_v(ax, H - riser, H, ox_in - 0.9, "1'-6\"", fontsize=6.5)

    # ---- Bar-tag zones ----
    # Two stepped panels side by side: the OUTSIDE face at ox=0 and the INSIDE
    # face at ox_in. The k/V bars are outside-face, the e/n bars inside-face,
    # which is exactly how the rules name them. The slope, parapet and cutoff
    # points reuse the spots this renderer already annotates.
    zone(ax, "wall_face_out", LOW * 0.45,             H * 0.50)
    # Per-step anchors (2026-11-11): every step-cut group has its own tip in
    # its own step band, instead of all six marks sharing one point. Spacings
    # are the engine's: k from the Type E table, V and e @12, n/m = the RCB
    # 'a' bars (half spacing for 10'-14' spans).
    sp_k = sp_nm = None
    try:
        from vistadetail.engine.rules.wingwall_rules import lookup_type_e_row
        sp_k = float(lookup_type_e_row(H)["k_spacing_in"])
    except Exception:
        pass
    try:
        from vistadetail.engine.rules.box_culvert_rules import _bc_lookup
        from vistadetail.engine.reasoning_logger import ReasoningLogger as _RL
        _span = int(float(_LIVE_PARAMS.get("box_span_ft", 8)))
        _rcb = _bc_lookup(_span, int(float(_LIVE_PARAMS.get("box_height_ft", 6))),
                          int(float(_LIVE_PARAMS.get("max_earth_cover_ft", 10))),
                          _RL(sheet=None))
        sp_nm = float(_rcb["a_sp"]) if _span <= 8 else float(_rcb["a_sp"]) / 2.0
    except Exception:
        pass
    _e_step_zones(ax, 0.0, H, LOW, shelves, "e_out", sp_k, 12.0)
    _e_step_zones(ax, ox_in, H, LOW, shelves, "e_in", 12.0, sp_nm)
    zone(ax, "cutoff_wall",   ox_in + LOW * 0.72,     0.20, approach="below")
    # 'L' bars: on the inside panel's drawn slope bar, near the toe, called
    # from the clear side above it (the old point was in the concrete).
    _xt = _e_env_x(0.05, shelves)
    _t = 0.80
    zone(ax, "wall_slope", ox_in + 0.15 + _t * (_xt - 0.15 - 0.15),
         (H - 0.18) + _t * (0.2 - (H - 0.18)), approach="below-right")
    # #4 hoops at the cutoff: the hoop rectangle drawn in the outside panel's
    # cutoff block (the renderer's own "#4 hoop Typ" note points at it).
    zone(ax, "cutoff_hoop", -1.4 + 0.6, -0.5, kind="vline", approach="below-left")
    zone(ax, "wall_face_in",  ox_in + LOW * 0.52,     H * 0.60)
    zone(ax, "parapet",       ox_in + LOW * 0.82,     H * 0.30)
    # "#5 along top, Tot 2" is drawn on the OUTSIDE panel only (two lines
    # following the top, cov+0.06 / cov+0.20 below it): tip on the outer one
    # over the first tread. It used to point at air over the inside panel.
    _t0 = shelves[0]
    zone(ax, "stem_top", 0.5 * (_t0[0] + _t0[1]), _t0[2] - 0.18 - 0.06,
         kind="hline", approach="above")

    ax.set_xlim(-3.8, ox_in + LOW + 5.2)
    ax.set_ylim(-4.2, H + 3.6)
    _title(ax, "WINGWALL — TYPE E STEPPED (D85, SINGLE BOX CULVERT)")
    return _to_png(fig)


def _b31_bubbles(ax, x, y, *, r=0.34):
    """Draw  SEE (B3-1A)(B3-1B)(B3-1C)  load-case reference bubbles."""
    ax.text(x - r * 1.4, y, "SEE", ha="right", va="center", fontsize=7,
            color=_LABEL, fontweight="bold")
    for i, tag in enumerate(("B3-1A", "B3-1B", "B3-1C")):
        cxb = x + i * 2.15 * r
        ax.add_patch(mpatches.Circle((cxb, y), r, fc="white", ec=_OUTLINE,
                                     lw=1.2, zorder=8))
        ax.text(cxb, y, tag, ha="center", va="center", fontsize=5.0,
                color=_LABEL, zorder=9)


_D84_FLARE = {"A": 30.0, "B": 0.0, "C": 50.0}   # nominal angle of flare per type


def _rot_rect(x0, y0, ux, uy, length, width):
    """4 corners of a rectangle: centerline (x0,y0)->+length along unit (ux,uy),
    `width` total perpendicular thickness."""
    px, py = -uy, ux
    hw = width / 2.0
    return [
        (x0 + px * hw,               y0 + py * hw),
        (x0 + ux * length + px * hw, y0 + uy * length + py * hw),
        (x0 + ux * length - px * hw, y0 + uy * length - py * hw),
        (x0 - px * hw,               y0 - py * hw),
    ]


def _d84_plan_panel(ax, ox, oy, t, M):
    """PLAN of one straight wingwall flaring off the box (Types A/B/C)."""
    T = 0.7
    Lb = 3.8                                   # box-wall stub length (display)
    flare = _D84_FLARE[t]
    fr = math.radians(flare)
    ux, uy = -math.cos(fr), -math.sin(fr)      # wingwall direction (left & down)

    # Box-culvert wall band to the right of the junction (with a break at end)
    _rect(ax, ox, oy - T / 2, Lb, T, fc=_CONCRETE, ec=_OUTLINE, lw=1.8, zorder=3)
    ax.plot([ox + Lb, ox + Lb], [oy - T / 2, oy + T / 2], color="white", lw=3, zorder=4)
    for k in (-1, 1):                          # break zig-zag
        ax.plot([ox + Lb - 0.18, ox + Lb + 0.18],
                [oy + k * 0.12, oy - k * 0.12], color=_OUTLINE, lw=1.2, zorder=5)

    # Wingwall band (rotated), founded at the junction (ox, oy)
    wpts = _rot_rect(ox, oy, ux, uy, M, T)
    ax.add_patch(plt.Polygon(wpts, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                             lw=1.8, zorder=3))

    # Longitudinal bars: dashed centreline along box, 2'-0" into the wingwall
    ax.plot([ox + Lb - 0.3, ox], [oy, oy], color=_REBAR, lw=0.8, ls="--", zorder=5)
    ax.plot([ox, ox + ux * 2.0], [oy, oy + uy * 2.0], color=_REBAR, lw=0.8,
            ls="--", zorder=5)

    # Junction detail bubble (dashed circle) + DETAIL X/Y label
    det = "DETAIL X" if t == "B" else "DETAIL Y"
    ax.add_patch(mpatches.Circle((ox, oy), 0.95, fill=False, ec=_OUTLINE,
                                 lw=0.9, ls="--", zorder=4))
    ax.annotate(det, xy=(ox - 0.4, oy + 0.7), xytext=(ox - 1.0, oy + 2.4),
                fontsize=7, color=_LABEL, ha="center", va="bottom",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8,
                                connectionstyle="arc3,rad=0.2"))

    midx, midy = ox + ux * M * 0.5, oy + uy * M * 0.5
    if t == "B":
        ax.text(midx, midy + 0.55, "WALL LOL", ha="center", va="bottom",
                fontsize=7, color=_LABEL, fontweight="bold")
        ax.annotate("R=T₃ (OMIT IF ANGLE OF\nFLARE < 30°)", xy=(ox - 0.3, oy - 0.4),
                    xytext=(ox - 3.2, oy - 2.0), fontsize=6.3, color=_LABEL,
                    ha="left", va="top",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    else:
        # "M" dim along the wingwall, offset to the lower-outside
        px, py = -uy, ux
        d = 1.0
        x1, y1 = ox + px * d, oy + py * d
        x2, y2 = ox + ux * M + px * d, oy + uy * M + py * d
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                    mutation_scale=9, shrinkA=0, shrinkB=0))
        ax.text((x1 + x2) / 2, (y1 + y2) / 2, "\"M\"", ha="center", va="center",
                fontsize=8, color=_LABEL, fontweight="bold", rotation=flare,
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none"))
        # Angle of flare arc at the junction
        ax.add_patch(mpatches.Arc((ox, oy), 2.4, 2.4, angle=0,
                                  theta1=180 + flare, theta2=180, lw=0.9,
                                  color=_DIM, zorder=5))
        ax.annotate("ANGLE OF FLARE", xy=(ox - 1.3, oy - 0.45),
                    xytext=(ox + 0.6, oy - 2.2), fontsize=6.8, color=_LABEL,
                    ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
        # "N" horizontal-projection dim (Type C only)
        if t == "C":
            xn0, xn1 = ox + ux * M, ox
            yn = oy + 1.7
            ax.annotate("", xy=(xn1, yn), xytext=(xn0, yn),
                        arrowprops=dict(arrowstyle="<->", color=_DIM, lw=0.9,
                                        mutation_scale=9, shrinkA=0, shrinkB=0))
            for xp in (xn0, xn1):
                ax.plot([xp, xp], [yn, yn - 0.3], color=_DIM, lw=0.4)
            ax.text((xn0 + xn1) / 2, yn + 0.08, "\"N\"", ha="center", va="bottom",
                    fontsize=8, color=_LABEL, fontweight="bold")
        # Toe of slope + Elev "a" at the far end
        tx, ty = ox + ux * M, oy + uy * M
        for i in range(9):
            hx = tx - 0.9 + i * 0.22
            ax.plot([hx, hx + 0.12], [ty - 0.35, ty - 0.85],
                    color=_SOIL, lw=0.7)
        ax.annotate("TOE OF SLOPE", xy=(tx, ty - 0.4), xytext=(tx - 0.4, ty - 1.7),
                    fontsize=6.8, color=_LABEL, ha="center", va="top",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
        ax.annotate("Elev \"a\"", xy=(tx + 0.2, ty + 0.2), xytext=(tx + 1.6, ty + 1.1),
                    fontsize=6.8, color=_LABEL, ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))

    ax.text(midx, (oy + uy * M) - 1.0, f"TYPE {t}", ha="center", va="top",
            fontsize=10, color=_LABEL, fontweight="bold")


def _diag_d84_typed() -> bytes:
    """
    D84 STRAIGHT WINGWALL — selected type only. Types A/B show the END
    ELEVATION; Type C shows the PLAN. Type A/C flare (DETAIL Y); Type B
    straight (DETAIL X, R=T3).
    """
    t = str(_LIVE_PARAMS.get("wingwall_type", "A")).upper()
    if t not in ("A", "B", "C"):
        t = "A"
    H = float(_LIVE_PARAMS.get("wall_height_ft", 8.0))
    L = float(_LIVE_PARAMS.get("wall_length_ft", 12.0))
    M = min(L, 1.5 * H)                     # plan length of the wingwall
    box_w = max(3.0, 0.45 * H)

    # ── Type C: PLAN only ───────────────────────────────────────────────────
    if t == "C":
        fr = math.radians(_D84_FLARE[t])
        plan_deep = math.sin(fr) * M
        plan_tip = math.cos(fr) * M
        fig, ax = _fig(w=9.0, h=9.0)
        _d84_plan_panel(ax, 0.0, 0.0, t, M)
        ax.text(-plan_tip * 0.45, -plan_deep - 2.4, "PLAN", ha="center",
                va="top", fontsize=10, color=_TITLE_CLR, fontweight="bold")
        ax.set_xlim(-plan_tip - 4.0, 6.0)
        ax.set_ylim(-plan_deep - 3.2, 4.5)
        _title(ax, f"WINGWALL — TYPE {t}  (D84 PLAN)")
        return _to_png(fig)

    # ── Types A / B: END ELEVATION only ─────────────────────────────────────
    fig, ax = _fig(w=(12.0 if t == "B" else 11.0), h=8.6)
    _d84_elev_panel(ax, 0.0, t, H, L)

    if t == "B":
        ax.set_xlim(-1.5, box_w + L + 5.0)
        ax.set_ylim(-6.4, H + 4.0)
    else:                                   # Type A (flared, wingwall to the left)
        LA = M * 0.85
        ax.set_xlim(-LA - 4.0, box_w + 3.5)
        ax.set_ylim(-4.8, H + 4.0)
    _title(ax, f"WINGWALL — TYPE {t}  (D84 END ELEVATION)")
    return _to_png(fig)


def _d84_elev_panel(ax, ox, t, H, L):
    """END ELEVATION of one wingwall: flared (A/C) or straight-stepped (B)."""
    _DIM_VALUES.setdefault("L", fmt_inches(L * 12.0))   # show the live value on "L"
    box_w = max(3.0, 0.45 * H)
    ftg_h = min(1.2, 0.16 * H)
    LA = min(L, 1.5 * H) * 0.85
    drop = L / 1.5
    topB = max(H - drop, 0.30 * H)

    # central box end
    _rect(ax, ox, 0.0, box_w, H, fc=_CONCRETE, ec=_OUTLINE, lw=2.0, zorder=3)
    op = box_w * 0.22
    ax.add_patch(mpatches.Rectangle((ox + op, op), box_w - 2 * op, H * 0.5,
                                    fc="white", ec=_OUTLINE, lw=1.5, zorder=4))
    _rect(ax, ox - 0.6, -ftg_h, box_w + 1.2, ftg_h, fc=_FOOTING, ec=_OUTLINE,
          lw=1.6, zorder=3)
    xWH = ox + op * 0.5
    ax.annotate("", xy=(xWH, H), xytext=(xWH, 0.0),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0), zorder=7)
    ax.text(xWH - 0.10, H * 0.5, "WINGWALL \"H\"", ha="center", va="center",
            fontsize=7.0, color=_LABEL, fontweight="bold", rotation=90, zorder=8)

    if t in ("A", "C"):
        topA = 0.5 * H
        A_poly = [(ox - LA, 0.0), (ox, 0.0), (ox, H), (ox - LA, topA)]
        ax.add_patch(plt.Polygon(A_poly, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                                 lw=2.0, zorder=2))
        ax.plot([ox - LA, ox], [topA, H], color=_OUTLINE, lw=1.0, ls="--", zorder=3)
        ax.plot([ox, ox], [0.0, H], color=_REBAR, lw=2.0, zorder=5)   # neoprene
        _rect(ax, ox - 0.9, -ftg_h * 1.9, 1.3, ftg_h * 1.9, fc=_FOOTING,
              ec=_OUTLINE, lw=1.5, zorder=3)
        ax.text(ox - LA * 0.5, topA * 0.55, "BO-1\n1-4", ha="center", va="center",
                fontsize=6.5, color=_LABEL, zorder=6,
                bbox=dict(boxstyle="circle,pad=0.28", fc="white", ec=_OUTLINE, lw=1.2))
        ax.annotate("NEOPRENE\nSTRIP", xy=(ox, H * 0.62),
                    xytext=(ox - LA * 0.85, H * 0.78), fontsize=6.5, color=_LABEL,
                    ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
        ax.annotate("#4 Tot 3", xy=(ox - LA * 0.9, topA * 0.8),
                    xytext=(ox - LA - 1.6, H * 0.5), fontsize=7, color=_LABEL,
                    ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
        ax.annotate("CUTOFF WALL 4'-0\" MAY BE VARIED\nBY ENGINEER TO SUIT FIELD",
                    xy=(ox - 0.3, -ftg_h * 1.7), xytext=(ox - LA - 0.3, -2.4),
                    fontsize=6.3, color=_LABEL, ha="left", va="top",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
        _section_bubble(ax, ox - LA * 0.30, H + 0.55, "A", side="bottom", size=0.20)
    else:  # Type B — sloping top, parapet, stepped footing
        xB = ox + box_w
        B_poly = [(xB, 0.0), (xB + L, 0.0), (xB + L, topB), (xB, H)]
        ax.add_patch(plt.Polygon(B_poly, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                                 lw=2.0, zorder=2))
        _rect(ax, xB - 0.05, H, 0.30, 0.55, fc=_CONCRETE, ec=_OUTLINE, lw=1.5, zorder=4)
        step_x = xB + L * 0.55
        _rect(ax, xB, -ftg_h, step_x - xB, ftg_h, fc=_FOOTING, ec=_OUTLINE, lw=1.5, zorder=2)
        _rect(ax, step_x, -ftg_h - H * 0.45, xB + L - step_x, ftg_h,
              fc=_FOOTING, ec=_OUTLINE, lw=1.5, zorder=2)
        ax.plot([step_x, step_x], [-ftg_h, -ftg_h - H * 0.45], color=_OUTLINE,
                lw=1.5, zorder=2)
        ang = math.degrees(math.atan2(topB - H, L))
        ax.text(xB + L * 0.5, (H + topB) / 2 + 0.4, "SLOPE VARIES 1½:1 OR FLATTER",
                ha="center", va="bottom", fontsize=6.3, color=_LABEL,
                rotation=ang, rotation_mode="anchor")
        _ext_dim_h(ax, xB, xB + L, H + 0.8, H + 2.4, "L")
        ax.annotate("PARAPET", xy=(xB + 0.1, H + 0.5), xytext=(xB - 0.5, H + 1.4),
                    fontsize=6.5, color=_LABEL, ha="center", va="bottom",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
        ax.text(xB + L + 0.15, topB + 0.1, "MATCH FG", ha="left", va="bottom",
                fontsize=6.5, color=_LABEL)
        _dim_v(ax, topB, topB + 0.9, xB + L * 0.92, "HP\n3'-0\"\nMin", fontsize=6.0)
        _dim_v(ax, -ftg_h - H * 0.45, -ftg_h, xB + L + 0.5, "5'-0\"\nMax", fontsize=6.0)
        ax.text(step_x + 0.12, -ftg_h - H * 0.22, "2'-0\"\nMin", ha="left",
                va="center", fontsize=6.0, color=_DIM)
        ax.text(xB + L, -ftg_h - H * 0.45 - 0.35,
                "FOR FOOTING STEP DIMENSIONS &\nREINF, SEE STD PLAN B3-5.",
                ha="right", va="top", fontsize=6.0, color=_LABEL)
        _section_bubble(ax, xB + L * 0.40, H + 0.55, "C", side="bottom", size=0.20)

    ax.text(ox + box_w * 0.5, -2.6, "END ELEVATION", ha="center", va="top",
            fontsize=10, color=_TITLE_CLR, fontweight="bold")
    ax.text(ox + box_w * 0.5, -3.6, "SEE B3-1A / B3-1B / B3-1C", ha="center",
            va="top", fontsize=7, color=_LABEL)


def _diag_d84_end_elevation() -> bytes:
    """
    D84 END ELEVATION — Type A (flared, left) and Type B (sloping-top parapet
    with stepped footing, right) wingwalls flanking the box-culvert end.
    Driven by WINGWALL "H" (wall_height_ft) and length "L" (wall_length_ft).
    """
    H = float(_LIVE_PARAMS.get("wall_height_ft", 8.0))
    L = float(_LIVE_PARAMS.get("wall_length_ft", 12.0))

    box_w = max(3.0, 0.45 * H)        # central box face width (display)
    LA = min(L, 1.5 * H) * 0.85       # Type A flare extent (left)
    drop = L / 1.5                    # Type B 1.5:1 top slope drop
    topB = max(H - drop, 0.30 * H)    # Type B top height at far right
    ftg_h = min(1.2, 0.16 * H)

    fig, ax = _fig(w=14.0, h=14.0 * (H + 12.0) / (LA + box_w + L + 7.0))

    # ── Central box-culvert end ─────────────────────────────────────────────
    _rect(ax, 0.0, 0.0, box_w, H, fc=_CONCRETE, ec=_OUTLINE, lw=2.0, zorder=3)
    op = box_w * 0.22                                  # opening inset
    ax.add_patch(mpatches.Rectangle((op, op), box_w - 2 * op, H * 0.5,
                                    fc="white", ec=_OUTLINE, lw=1.5, zorder=4))
    # box footing
    _rect(ax, -0.6, -ftg_h, box_w + 1.2, ftg_h, fc=_FOOTING, ec=_OUTLINE,
          lw=1.6, zorder=3)
    # WINGWALL "H" — vertical dim just left of the opening, label reads up
    xWH = op * 0.5
    ax.annotate("", xy=(xWH, H), xytext=(xWH, 0.0),
                arrowprops=dict(arrowstyle="<->", color=_DIM, lw=1.0,
                                mutation_scale=10, shrinkA=0, shrinkB=0), zorder=7)
    ax.text(xWH - 0.10, H * 0.5, "WINGWALL \"H\"", ha="center", va="center",
            fontsize=7.5, color=_LABEL, fontweight="bold", rotation=90, zorder=8)
    ax.annotate("#4 Tot 2", xy=(box_w * 0.62, 0.25), xytext=(box_w * 0.5, -1.9),
                fontsize=7, color=_LABEL, ha="center", va="top",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    # box opening height ("1'-0" min top cover band) + section A/B on the opening
    _dim_v(ax, op, op + H * 0.5, box_w - op + 0.18, "1'-0\"", fontsize=6.0)
    _section_bubble(ax, op + 0.30, H * 0.62, "A", side="right", size=0.17)
    _section_bubble(ax, box_w - op - 0.30, H * 0.62, "B", side="right", size=0.17)
    _section_bubble(ax, box_w * 0.5, -ftg_h - 0.55, "B", side="top", size=0.20)

    # ── Type A wingwall (left): flared, sloped top ──────────────────────────
    topA = 0.5 * H
    A_poly = [(-LA, 0.0), (0.0, 0.0), (0.0, H), (-LA, topA)]
    ax.add_patch(plt.Polygon(A_poly, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                             lw=2.0, zorder=2))
    # back-face diagonal (foreshortened) + footing line inside
    ax.plot([-LA, 0.0], [topA, H], color=_OUTLINE, lw=1.0, ls="--", zorder=3)
    # neoprene strip / expansion joint at the box-wall junction
    ax.plot([0.0, 0.0], [0.0, H], color=_REBAR, lw=2.0, zorder=5)
    # cutoff wall under the junction
    _rect(ax, -0.9, -ftg_h * 1.9, 1.3, ftg_h * 1.9, fc=_FOOTING, ec=_OUTLINE,
          lw=1.5, zorder=3)
    ax.text(-LA * 0.5, topA * 0.55, "BO-1\n1-4", ha="center", va="center",
            fontsize=6.5, color=_LABEL, zorder=6,
            bbox=dict(boxstyle="circle,pad=0.28", fc="white", ec=_OUTLINE, lw=1.2))
    ax.annotate("NEOPRENE\nSTRIP", xy=(0.0, H * 0.62), xytext=(-LA * 0.85, H * 0.74),
                fontsize=6.5, color=_LABEL, ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("#4 Tot 3", xy=(-LA * 0.9, topA * 0.8),
                xytext=(-LA - 1.8, H * 0.5), fontsize=7, color=_LABEL,
                ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("WHERE DESIGN \"H\" EXCEEDS 9'-0\" OR\n"
                "LENGTH OF WINGWALL EXCEEDS 1.5 \"H\",\n"
                "PLACE ½\" Exp JOINT FILLER AT\n"
                "JUNCTION OF BOX AND WALL",
                xy=(0.0, H * 0.95), xytext=(-LA - 0.5, H + 2.0),
                fontsize=6.3, color=_LABEL, ha="left", va="bottom",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.annotate("CUTOFF WALL 4'-0\" MAY BE\nVARIED BY ENGINEER TO SUIT\n"
                "CONDITIONS IN THE FIELD",
                xy=(-0.3, -ftg_h * 1.7), xytext=(-LA - 0.3, -2.4),
                fontsize=6.3, color=_LABEL, ha="left", va="top",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    _section_bubble(ax, -LA * 0.30, H + 0.55, "A", side="bottom", size=0.20)
    _section_bubble(ax, -LA * 0.30, -ftg_h * 1.9 - 0.55, "A", side="top", size=0.20)
    ax.text(-LA * 0.5, -3.2, "TYPE A", ha="center", va="top", fontsize=10,
            color=_LABEL, fontweight="bold")
    _b31_bubbles(ax, -LA * 0.5, -4.1)

    # ── Type B wingwall (right): sloping top, parapet, stepped footing ──────
    xB = box_w
    B_poly = [(xB, 0.0), (xB + L, 0.0), (xB + L, topB), (xB, H)]
    ax.add_patch(plt.Polygon(B_poly, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                             lw=2.0, zorder=2))
    # parapet (thin wall rising above the top at the box end)
    _rect(ax, xB - 0.05, H, 0.30, 0.55, fc=_CONCRETE, ec=_OUTLINE, lw=1.5, zorder=4)
    # stepped footing descending to the right (one big step, 5'-0" max)
    step_x = xB + L * 0.55
    _rect(ax, xB, -ftg_h, step_x - xB, ftg_h, fc=_FOOTING, ec=_OUTLINE, lw=1.5, zorder=2)
    _rect(ax, step_x, -ftg_h - H * 0.45, xB + L - step_x, ftg_h,
          fc=_FOOTING, ec=_OUTLINE, lw=1.5, zorder=2)
    ax.plot([step_x, step_x], [-ftg_h, -ftg_h - H * 0.45], color=_OUTLINE,
            lw=1.5, zorder=2)
    # slope label along the diagonal top
    midx, midy = xB + L * 0.5, (H + topB) / 2 + 0.15
    ang = math.degrees(math.atan2(topB - H, L))
    ax.text(midx, midy + 0.25, "SLOPE VARIES 1½:1 OR FLATTER", ha="center",
            va="bottom", fontsize=6.3, color=_LABEL, rotation=ang, rotation_mode="anchor")
    # dims + callouts
    _ext_dim_h(ax, xB, xB + L, H + 0.8, H + 2.9, "L")
    ax.annotate("PARAPET", xy=(xB + 0.1, H + 0.5), xytext=(xB - 0.5, H + 1.5),
                fontsize=6.5, color=_LABEL, ha="center", va="bottom",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    ax.text(xB + L + 0.15, topB + 0.1, "MATCH FG", ha="left", va="bottom",
            fontsize=6.5, color=_LABEL)
    ax.annotate("FG", xy=(xB + L * 0.22, H * 0.98), xytext=(xB - 1.9, H + 0.6),
                fontsize=6.5, color=_LABEL, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.8))
    _dim_v(ax, topB, topB + 0.9, xB + L * 0.92, "HP\n3'-0\"\nMin", fontsize=6.0)
    _dim_v(ax, -ftg_h - H * 0.45, -ftg_h, xB + L + 0.5, "5'-0\"\nMax", fontsize=6.0)
    ax.text(step_x + 0.12, -ftg_h - H * 0.22, "2'-0\"\nMin", ha="left", va="center",
            fontsize=6.0, color=_DIM)
    _dim_h(ax, xB, xB + L * 0.18, -ftg_h - 0.5, "1'-6\"", fontsize=6.0, below=True)
    ax.text(xB + L + 3.4, -ftg_h - H * 0.45 - 0.35,
            "FOR FOOTING STEP DIMENSIONS\nAND REINFORCEMENT, SEE FOOTING\n"
            "STEP ON STANDARD PLAN B3-5.", ha="right", va="top",
            fontsize=6.0, color=_LABEL)
    _section_bubble(ax, xB + L * 0.40, H + 0.55, "C", side="bottom", size=0.20)
    _section_bubble(ax, xB + L * 0.18, H * 0.66, "C", side="right", size=0.18)
    _section_bubble(ax, xB + 0.4, -ftg_h - 0.55, "B", side="top", size=0.18)
    ax.text(xB + L * 0.5, -3.2, "TYPE B", ha="center", va="top", fontsize=10,
            color=_LABEL, fontweight="bold")
    _b31_bubbles(ax, xB + L * 0.5, -4.1)

    ax.text(box_w / 2, -3.2, "END ELEVATION", ha="center", va="top",
            fontsize=11, color=_TITLE_CLR, fontweight="bold")

    ax.set_xlim(-LA - 3.4, xB + L + 3.6)
    ax.set_ylim(-ftg_h - H * 0.45 - 2.4, H + 5.0)
    _title(ax, "WINGWALL — TYPES A & B (D84 END ELEVATION)")
    return _to_png(fig)


def _b3_1_section_png(case: int, H_in: float) -> bytes | None:
    """Retaining Wall Type 1 typical section: overlay live H/T/C/B/W/F values
    onto the real Caltrans standard-plan drawing (covering its placeholder
    letters). Shared by the standalone Caltrans Retaining Wall template and the
    A/B/C wingwall (whose stem IS Retaining Wall Type 1). Returns None if the
    base image is missing so callers can fall back to a programmatic section.

    The base drawing switches on load case: Case 1 uses the plain B3-1A section
    (no footing dowels); Cases 2 & 3 use B3-1B, which carries the T9 support
    pins in the footing. Both drawings share identical wall/footing geometry, so
    the calibrated label positions below are the same for either base."""
    from pathlib import Path as _Path
    from vistadetail.engine import wingwall_tables as wt
    _fname = "caltransstandardplans2025B3-1adiagramdrawing.png" if int(case) == 1 \
        else "caltransstandardplans2025B3-1bdiagramdrawing.png"
    _dir = _Path(__file__).parent.parent / "static" / "diagrams"
    _base = _dir / _fname
    if not _base.exists():
        _base = _dir / "caltransstandardplans2025B3-1adiagramdrawing.png"  # fall back to A
    if not _base.exists():
        return None

    img = _load_base_image(_base)
    # The base export is sometimes a blank/white placeholder while the drawing
    # is being (re)worked. Treat an essentially-blank image as "no base" so
    # callers fall back to their programmatic section instead of showing an
    # empty sheet with floating values.
    try:
        if int(img[..., :3].min()) >= 250:
            return None
    except Exception:
        pass

    design_h = float(wt.select_design_h(H_in))
    row = wt.lookup_case_row(case, H_in)
    vals = {"H": fmt_inches(design_h * 12.0), "T": fmt_inches(row["T"]),
            "C": fmt_inches(row["C"]), "B": fmt_inches(row["B"]),
            "W": fmt_inches(row["W"]), "F": fmt_inches(row["F"])}
    ih, iw = img.shape[0], img.shape[1]
    fig, ax = plt.subplots(figsize=(8.5, 8.5 * ih / iw))
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
    # Axes runs a little wider than the image to leave room for F on the right.
    ax.set_xlim(0, 1.13); ax.set_ylim(0, 1); ax.axis("off")

    def _cover(x, y, key, fs, rot=0, ha="center"):
        # The live value is what matters, so paint it on the drawing's own
        # dimension slot with an opaque white background that hides the base
        # placeholder text underneath (overlap is fine — Waldo 2026-07-08).
        # Data coords (the base image is at extent [0,1]) so the axes can run
        # wider than the image without shifting any calibrated position.
        ax.text(x, y, f"{key} = {vals[key]}", ha=ha, va="center", fontsize=fs,
                color=_LABEL, fontweight="bold", zorder=5, rotation=rot,
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none"))

    # Positions calibrated to the 2025 B3-1A drawing (static/diagrams/
    # caltransstandardplans2025B3-1adiagramdrawing.png). Normalized axes,
    # bottom-left origin. Sized to sit cleanly on each dimension slot.
    _cover(0.150, 0.560, "H", 13)     # tall left height dimension
    _cover(0.345, 0.870, "T", 9)      # stem top thickness (covers the 1'-0")
    _cover(0.300, 0.095, "C", 10)     # toe, lower dimension row
    _cover(0.560, 0.095, "B", 10)     # heel, lower dimension row
    _cover(0.545, 0.040, "W", 12)     # total footing width, bottom row
    # F sits to the RIGHT of its dimension line (line at x≈0.937), centred on it
    # (the dim runs y 0.189-0.257).
    _cover(0.950, 0.223, "F", 11, ha="left")

    # ---- Bar-tag zones ----
    # Same calibrated 0..1 image coords as the labels above. Geometry solved from
    # the dimension slots: the F dim fixes the footing at y 0.189-0.257, and
    # C(=2'-4") centred at 0.300 with B(=5'-0") centred at 0.560 puts the footing
    # at x 0.217-0.737 with the stem face at x 0.382.
    #
    # The LEFT stem face is vertical and carries the FG mark, so it is the
    # exposed face; the battered RIGHT face is the earth face, which is the
    # tension side and where the primary c-bars run.
    #
    # The two faces resolve on the base's own bar lines (2026-11-11). The old
    # face points (0.362 / 0.437) were axes fractions registered as data
    # coords on an axes 1.13x wider than the image, so both sat ~0.05 left:
    # the earth-face c-bar tip snapped to the FRONT bar line. Image fractions
    # are data coords here: front bar line ~0.428, back (c-bar) line ~0.486
    # at 60% height. Each face is called from its own side.
    #
    # Zone 1 / Zone 2 horizontals (EF) resolve on a FRONT-face dot in their
    # own zone (the front dot column sits at x ~0.434; zone 1 is above
    # ~0.62). The footing longitudinals "Tot 4 at stem" resolve on the
    # footing-top dot under the stem's back face (x ~0.523, y ~0.246). Their
    # old points were in blank paper left of the stem, and the zone 2 and
    # footing tags crossed. Same positions on the B3-1A and B3-1B bases.
    _register_ink_zones(ax, img, [
        ("stem_face_air",   ("vline", 0.428, 0.600, 0.006, "from:left")),
        ("stem_face_earth", ("vline", 0.486, 0.600, 0.004, "from:right")),
        ("stem_upper",      ("ink",   0.434, 0.784, 0.008, "from:left")),
        ("stem_lower",      ("ink",   0.434, 0.479, 0.008, "from:left")),
        ("stem_base",       ("ink",   0.523, 0.246, 0.008, "from:above-right")),
        # toe / heel top mats: the bar lines just under the footing top face
        # (toe y ~0.253, heel y ~0.249); the old points missed them
        ("footing_toe",     ("hline", 0.300, 0.253, 0.006, "from:left")),
        ("footing_heel",    ("hline", 0.800, 0.249, 0.006, "from:above")),
    ], frac=False)
    # Unchanged (their tips land via the placer's snap; not re-verified).
    zone(ax, "wall_mid",        0.400, 0.500)     # between the stem curtains
    zone(ax, "floor",           0.470, 0.200)     # footing bottom mat, full width
    return _to_png(fig)


def _diag_wingwall_section() -> bytes:
    """
    Types A/B/C — TYPICAL SECTION of the cantilever (Retaining Wall Type 1)
    stem on its toe/heel footing, the governing detail per D84 Note 1. Fully
    live off the B3-1A/B/C table: design H, batter, T, toe C, heel B, footing
    F, zones, and bar sizes all come from the selected load case + height.
    """
    from vistadetail.engine import wingwall_tables as wt
    case = int(_LIVE_PARAMS.get("load_case", 1) or 1)
    H_in = float(_LIVE_PARAMS.get("wall_height_ft", 8.0))
    design_h = float(wt.select_design_h(H_in))
    row = wt.lookup_case_row(case, H_in)

    # Preferred: overlay live values on the real B3-1A standard-plan drawing.
    png = _b3_1_section_png(case, H_in)
    if png is not None:
        return png

    T = row["T"] / 12.0
    C = row["C"] / 12.0
    B = row["B"] / 12.0
    F = row["F"] / 12.0
    W = row["W"] / 12.0
    H = design_h
    bn, bd = str(row.get("batter", "0.5:12")).split(":")
    ratio = float(bn) / float(bd)
    T_base = T + H * ratio                         # battered back face → thicker base
    cov = 2.0 / 12.0

    a_sz = row.get("a") or "#5"
    c_sz = row.get("c") or a_sz
    d_sz = row.get("d") or "#5"
    z1 = row.get("zone1_S") or ""
    z2 = row.get("zone2_S") or ""

    sx = C                                         # stem front (vertical, exposed) face
    top = F + H
    fig, ax = _fig(w=10.0, h=10.0 * (H + F + 3.4) / (W + 6.5))

    # ── Footing + battered stem + fillet + key ──────────────────────────────
    _rect(ax, 0.0, 0.0, W, F, fc=_CONCRETE, ec=_OUTLINE, lw=2.0, zorder=3)
    stem = [(sx, F), (sx + T_base, F), (sx + T, top), (sx, top)]
    ax.add_patch(plt.Polygon(stem, closed=True, fc=_CONCRETE, ec=_OUTLINE,
                             lw=2.0, zorder=3))
    # optional key below the footing (W/3 from heel; depth per H)
    key_d = (8.0 if H <= 14 else 12.0) / 12.0
    key_w = T_base * 0.7
    key_cx = W - W / 3.0
    _rect(ax, key_cx - key_w / 2, -key_d, key_w, key_d, fc=_CONCRETE,
          ec=_OUTLINE, lw=1.5, zorder=3)

    # ── Retained soil (heel/back side) ──────────────────────────────────────
    soil_x0 = sx + T_base
    ax.add_patch(mpatches.Rectangle((soil_x0, F), W - soil_x0, H,
                                    fc=_SOIL, ec="none", hatch="....",
                                    alpha=0.40, zorder=1))
    ax.annotate("FG", xy=(sx - 0.8, F), xytext=(sx - 1.9, F + 0.7),
                fontsize=7, color=_LABEL, ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))
    ax.plot([sx - 1.4, sx], [F, F], color=_OUTLINE, lw=0.9, zorder=2)

    # ── Reinforcement (headwall-style: in-section bars = lines, longitudinal
    #    bars = dots). The main soil-face bar is the hooked Type 13 bar. ──────
    R9 = 9.0 / 12.0
    bxf = lambda y: (sx + T_base - cov) + ((y - F) / H) * \
        ((sx + T - cov) - (sx + T_base - cov))           # back-face bar x at height y
    xv = sx + T_base - cov
    # Type 13 bar (soil-face main bar): top hook → battered back face → R=9"
    # bend into the footing → run along the footing bottom toward the toe.
    ax.plot([sx + cov + 0.05, sx + T - cov, xv, xv],
            [top - cov, top - cov, F, cov + R9],
            color=_REBAR, lw=1.7, zorder=7, solid_capstyle="round")
    ax.add_patch(mpatches.Arc((xv - R9, cov + R9), 2 * R9, 2 * R9, angle=0,
                              theta1=270, theta2=360, color=_REBAR, lw=1.7, zorder=7))
    ax.plot([cov, xv - R9], [cov, cov], color=_REBAR, lw=1.7, zorder=7,
            solid_capstyle="round")
    # footing top transverse bar
    ax.plot([cov, W - cov], [F - cov, F - cov], color=_REBAR, lw=1.2, zorder=5)
    # "@" bars: column of dots on the exposed front face, at the 2" clear cover
    nseg = max(4, int(H / 1.8))
    for i in range(1, nseg):
        ax.plot(sx + cov, F + i * H / nseg, "o", color=_REBAR, ms=2.8, zorder=8)
    for fx in (W * 0.3, W * 0.55, W * 0.8):
        ax.plot(fx, F - cov, "o", color=_REBAR, ms=2.6, zorder=8)
        ax.plot(fx, cov, "o", color=_REBAR, ms=2.6, zorder=8)
    # ── Lap splice + cut-off, shown as ONE thin partner bar (offset) ────────
    import re as _re
    lap_db = 35 if H <= 18 else 45
    _m = _re.search(r"\d+", c_sz or "#5")
    lap = lap_db * ((int(_m.group()) if _m else 5) / 8.0) / 12.0      # lap length (ft)
    xo = lambda y: bxf(y) - 0.17                                       # partner-bar offset
    cut_h = None
    for hv in (row.get("h2"), row.get("h3")):
        if hv and F + lap < F + float(hv) / 12.0 < top - 0.3:
            cut_h = F + float(hv) / 12.0
            break
    partner_top = cut_h if cut_h else F + lap + 0.7      # short wall: only the joint lap
    ax.plot([xo(F), xo(partner_top)], [F, partner_top], color=_REBAR, lw=1.2, zorder=6)
    _dim_v(ax, F, F + lap, sx + T_base + 0.55, f"LAP {lap_db}db", gap=0.10, fontsize=5.6)
    if cut_h:
        ax.plot([xo(cut_h) - 0.11, xo(cut_h) + 0.11], [cut_h, cut_h],
                color=_REBAR, lw=1.4, zorder=6)                          # cut tick
        ax.annotate("CUT", xy=(xo(cut_h), cut_h),
                    xytext=(xo(cut_h) - 1.5, cut_h + 0.3), fontsize=5.8,
                    color=_LABEL, ha="left", va="bottom",
                    arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))
    # construction-joint dowels into the footing
    for xx in (sx + cov, xv):
        ax.plot([xx, xx], [cov, F + 0.5], color=_REBAR, lw=0.9, ls=(0, (4, 2)), zorder=5)

    # ── Zones (top/bottom half of stem) ─────────────────────────────────────
    mid = F + H / 2.0
    ax.plot([sx - 0.05, sx - 0.05], [F, top], color="none")
    ax.text(sx - 0.95, F + 3 * H / 4, "ZONE 1", rotation=90, ha="center",
            va="center", fontsize=6.5, color=_DIM, fontweight="bold")
    ax.text(sx - 0.95, F + H / 4, "ZONE 2", rotation=90, ha="center",
            va="center", fontsize=6.5, color=_DIM, fontweight="bold")
    ax.plot([sx, sx + (T + T_base) / 2], [mid, mid], color=_DIM, lw=0.5,
            ls="--", zorder=4)

    # ── Dimensions (live) ───────────────────────────────────────────────────
    _ext_dim_v(ax, F, top, -0.2, -1.0, f"DESIGN H\n{fmt_inches(H*12)}", fontsize=7)
    _dim_h(ax, sx, sx + T, top + 0.35, f"T={fmt_inches(T*12)}", gap=0.12, fontsize=6.5)
    _dim_h(ax, 0.0, C, -0.35, f"C={fmt_inches(C*12)}", gap=0.12, fontsize=6.5, below=True)
    _dim_h(ax, C, W, -0.35, f"B={fmt_inches(B*12)}", gap=0.12, fontsize=6.5, below=True)
    _dim_h(ax, 0.0, W, -1.05, f"W={fmt_inches(W*12)}", gap=0.14, fontsize=7, below=True)
    _ext_dim_v(ax, 0.0, F, W + 0.2, W + 0.9, f"F={fmt_inches(F*12)}", fontsize=6.5)

    # ── Detail callouts (no bar marks — show the Type 13 bar + sizes/covers) ─
    ax.annotate("TYPE 13 BAR", xy=(sx + (T - 2 * cov) * 0.5, top - cov),
                xytext=(sx - 2.6, top - 0.9), fontsize=6.8, color=_LABEL,
                fontweight="bold", ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))
    ax.annotate(c_sz, xy=(bxf(mid), mid), xytext=(sx + T_base + 0.6, mid + 0.8),
                fontsize=7.5, color=_LABEL, fontweight="bold", ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))
    ax.annotate("Const Jt", xy=(sx + (T_base) * 0.5, F),
                xytext=(sx - 2.6, F + 1.0), fontsize=6.3, color=_LABEL,
                ha="left", va="center", arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7))
    ax.text(xv + 0.12, cov + R9 + 0.05, "R=9\"", fontsize=6, color=_LABEL)
    ax.text(sx + cov + 0.05, top - 0.9, "2\"\nClr", fontsize=5.6, color=_DIM, ha="left", va="top")
    ax.text(cov + 0.1, cov + 0.18, "3\"\nClr", fontsize=5.6, color=_DIM, ha="left", va="bottom")
    # ── Top-of-wall detail (LOL line, top cover zone, stem-haunch bubble) ───
    lolx = sx + T
    ax.plot([lolx, lolx], [top, top + 1.4], color=_OUTLINE, lw=0.9,
            ls=(0, (6, 3)), zorder=4)
    ax.text(lolx, top + 1.48, "LOL", fontsize=6.5, color=_LABEL, ha="center",
            va="bottom", fontweight="bold")
    _dim_v(ax, top - 1.0, top, sx - 0.5, "1'-0\"", gap=0.10, fontsize=6.0)
    ax.text(sx + cov + 0.05, top - cov, "2\" Clr", fontsize=5.4, color=_DIM,
            ha="left", va="top", rotation=90)
    ax.plot(sx + cov, top - cov, "o", color=_REBAR, ms=4, zorder=8)          # two top bars
    ax.plot(sx + cov + 0.16, top - cov, "o", color=_REBAR, ms=4, zorder=8)
    ax.annotate("SEE STEM HAUNCH DETAIL —\ntop-of-wall details shown\nelsewhere (barrier, etc.)",
                xy=(lolx, top - 0.1), xytext=(lolx + 1.4, top - 2.4),
                fontsize=5.8, color=_LABEL, ha="left", va="top",
                arrowprops=dict(arrowstyle="->", color=_DIM, lw=0.7),
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))
    ax.text(soil_x0 + 0.1, F + 0.25, "BATTERED\nBACK FACE", fontsize=6.0,
            color="#777", ha="left", va="bottom", style="italic")
    ax.text(sx - 0.06, F + 0.4, "VERT\nExt FACE", fontsize=6.0, color="#777",
            ha="right", va="bottom", style="italic")
    ax.text(key_cx, -key_d - 0.18, "OPTIONAL KEY", fontsize=5.6, color=_LABEL,
            ha="center", va="top")

    ax.set_xlim(-3.2, W + 2.2)
    ax.set_ylim(-key_d - 2.6, top + 3.3)
    _title(ax, f"WINGWALL TYPE {str(_LIVE_PARAMS.get('wingwall_type','A')).upper()}"
               f"  —  TYPICAL SECTION (B3-1{chr(64+case)}, Case {case})", y=0.99)
    return _to_png(fig)


def _diag_wingwall() -> bytes:
    """Dispatch the wingwall diagram by the selected wingwall_type (A-E)."""
    t = str(_LIVE_PARAMS.get("wingwall_type", "A")).upper()
    if t == "D":
        return _diag_wingwall_type_d()
    if t == "E":
        return _diag_wingwall_type_e()
    return _diag_wingwall_section()   # A / B / C — cantilever stem typical section


def _diag_g_inlet_plan(title: str, *, ol_ft: float, ow_ft: float, t_ft: float,
                       l_label: str, w_label: str,
                       int_l_label: str | None = None,
                       int_w_label: str | None = None,
                       grate_label: str = "TYPE 24",
                       l_spot=None, w_spot=None, t_spot=None,
                       curb: bool = False, curb_note: str | None = None,
                       bar_note: str | None = None,
                       foot_note: str | None = None,
                       annot: str | None = None) -> bytes:
    """Plan view of a G-type CIP drainage inlet (Caltrans D72B).

    One renderer for the whole G family so the six plates read as one set.
    Everything is expressed in OUTER box terms — ``ol_ft`` x ``ow_ft`` with wall
    thickness ``t_ft`` — because that is what the rule functions in
    ``g_type_inlet_rules`` use for bar lengths (l_bar = L - 6", 3" clear each
    face).  Interior clear is derived, never an independent input.

    G1/G3/G5 pass a fixed 3'-0"x2'-0" interior expanded by 2T; G4/G6 pass the
    live L1 with the fixed 2'-11 3/4" standard width.  ``curb`` draws the curb
    strip along the top long wall, ``annot`` is a note above the box, and
    ``bar_note`` labels the wall bar ring drawn at mid-wall.

    The grate frame seats on the walls, so it is drawn to the interior clear
    faces on all four sides rather than floating inside them.

    Dimensions are chained outside the box (T | interior | T over the overall),
    so no dimension line crosses the grate diagonals.
    """
    IL = max(0.5, ol_ft - 2 * t_ft)      # interior clear, long direction
    IW = max(0.5, ow_ft - 2 * t_ft)      # interior clear, short direction
    T = t_ft

    fig, ax = _fig(7.5, 6.0)
    ax.set_xlim(-1.6, ol_ft + 3.1)
    ax.set_ylim(-2.6, ow_ft + (1.5 if (curb or annot) else 1.0))

    # ---- Geometry ----
    _rect(ax, 0, 0, ol_ft, ow_ft, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)          # outer body
    _rect(ax, T, T, IL, IW, fc="white", ec=_OUTLINE, lw=1.5, zorder=3)        # interior clear

    # Grate frame + X diagonals — bearing on the walls, so drawn wall-to-wall
    ax.add_patch(mpatches.Rectangle((T, T), IL, IW,
                 linewidth=1.3, edgecolor=_OUTLINE, facecolor="none", zorder=4))
    ax.plot([T, T + IL], [T, T + IW], color=_DIM, lw=0.9, zorder=5)
    ax.plot([T, T + IL], [T + IW, T], color=_DIM, lw=0.9, zorder=5)
    ax.text(T + IL / 2, T + IW / 2, f"GRATE\n{grate_label}",
            ha="center", va="center", fontsize=7.5, color="#333", zorder=6,
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.88))

    # Wall bar ring at mid-wall (the "all around" horizontals, in plan)
    if bar_note is not None:
        ax.add_patch(mpatches.Rectangle((T / 2, T / 2), ol_ft - T, ow_ft - T,
                     linewidth=1.0, edgecolor=_REBAR, facecolor="none",
                     linestyle=(0, (5, 3)), zorder=4))
    if bar_note:
        ax.annotate(bar_note, xy=(ol_ft - T / 2, ow_ft * 0.35),
                    xytext=(ol_ft + 0.7, -0.75),
                    fontsize=7.5, color="#333", ha="left", va="center", zorder=7,
                    arrowprops=dict(arrowstyle="-", color=_REBAR, lw=0.8),
                    bbox=dict(boxstyle="round,pad=0.28", fc="white",
                              ec="#bbb", lw=0.6, alpha=0.95))

    # Curb strip along the top long wall
    if curb:
        _rect(ax, 0, ow_ft, ol_ft, 0.32, fc="#d9d2c4", ec=_OUTLINE, lw=1.2, zorder=2)
        ax.text(ol_ft / 2, ow_ft + 0.16,
                f"CURB  ({curb_note})" if curb_note else "CURB",
                ha="center", va="center", fontsize=7, color="#555", zorder=4)

    # ---- Bar-tag zones ----
    # One renderer serves G1/G3/G4/G5/G6, so these eight names cover the whole
    # family at once. ol_ft runs along x, so the LONG walls are top and bottom
    # and the SHORT walls are left and right — which is how the G rules name
    # them ("2ft walls" / "3ft walls", "short walls" / "long walls").
    # The app puts a tag in whichever gutter its anchor is nearer, so these are
    # spread left/right rather than clustered — otherwise one column carries
    # every tag and the other sits empty. Each point is still honestly inside
    # the feature it names; a wall runs the length of the box, so either end of
    # it is the wall.
    zone(ax, "wall_short",     T / 2,                 ow_ft * 0.5)
    zone(ax, "grate_level",    T + IL * 0.42,         T + IW * 0.80)
    zone(ax, "floor",          T + IL * 0.22,         T + IW * 0.26)
    zone(ax, "wall_long",      T + IL * 0.62,         T / 2)
    # Dane's markups name the two horizontal courses by height (top 2'-0" vs
    # below). A PLAN cannot show height, so both land on the long wall here and
    # only the section pulls them apart.
    zone(ax, "wall_upper",     T + IL * 0.50,         T / 2)
    zone(ax, "wall_lower",     T + IL * 0.74,         T / 2)
    zone(ax, "deck",           T + IL * 0.78,         T + IW * 0.26)
    zone(ax, "wall_perimeter", ol_ft - T / 2,         ow_ft * 0.5)
    zone(ax, "corner_outside", ol_ft - T / 2,         T / 2)
    if curb:
        zone(ax, "curb",       ol_ft * 0.62,          ow_ft + 0.16)

    if annot:
        ax.text(ol_ft / 2, ow_ft + (0.52 if curb else 0.22), annot,
                ha="center", va="bottom", fontsize=7, style="italic", color="#555")

    # ---- Dimensions: T | interior | T chained, overall below ----
    # Only the dimensions the template can actually change are clickable: a
    # fixed 3'-0"x2'-0" interior (G1/G3/G5) or the standard 2'-11 3/4" width
    # would otherwise offer an edit the rules ignore.
    _ext_dim_h(ax, 0, T, 0, -0.85, "T", fontsize=8, spot=t_spot)
    _ext_dim_h(ax, T, T + IL, 0, -0.85, int_l_label or _fmt_dim_value("_ft", IL))
    _ext_dim_h(ax, ol_ft - T, ol_ft, 0, -0.85, "T", fontsize=8)
    _ext_dim_h(ax, 0, ol_ft, 0, -1.65, l_label, spot=l_spot)

    # Right side: interior clear width, then overall width
    _ext_dim_v(ax, T, T + IW, ol_ft, ol_ft + 0.5,
               int_w_label or _fmt_dim_value("_ft", IW), fontsize=8)
    _ext_dim_v(ax, 0, ow_ft, ol_ft, ol_ft + 1.55, w_label, spot=w_spot)

    if foot_note:
        ax.text(ol_ft / 2, -2.35, foot_note,
                ha="center", va="center", fontsize=7.5, color="#333",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#bbb", alpha=0.9))

    _axes_compass(ax, -1.3, -2.1)
    _title(ax, title)

    return _to_png(fig)


def _diag_std_g_inlet(title: str, *, curb: bool = False,
                      curb_note: str | None = None,
                      bar_note: str | None = None) -> bytes:
    """G1/G3/G5: fixed 3'-0" x 2'-0" interior per Dane; only wall thickness T
    (live, 6" min) and height H (a note — not visible in plan) vary."""
    from vistadetail.engine.rules.g_type_inlet_rules import std_bar_callout

    t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
    T = t_in / 12.0
    saved_t = _DIM_VALUES.get("T")
    _DIM_VALUES["T"] = _fmt_dim_value("wall_thick_in", t_in)
    if bar_note is None:
        bar_note = std_bar_callout()

    IL, IW = 3.0, 2.0                      # fixed interior clear
    try:
        return _diag_g_inlet_plan(
            title,
            ol_ft=IL + 2 * T, ow_ft=IW + 2 * T, t_ft=T,
            l_label=_fmt_dim_value("_ft", IL + 2 * T),
            w_label=_fmt_dim_value("_ft", IW + 2 * T),
            int_l_label="3'-0\"", int_w_label="2'-0\"",
            t_spot=_hs("wall_thick_in", label="Wall thickness",
                       value=f"{t_in:g}"),
            curb=curb, curb_note=curb_note, bar_note=bar_note,
            foot_note="Fixed 3'-0\"x2'-0\" interior -- only T and H (≤ 6'-6\") vary",
        )
    finally:
        if saved_t is None:
            _DIM_VALUES.pop("T", None)
        else:
            _DIM_VALUES["T"] = saved_t


def _diag_var_g_inlet(title: str, *, bar_note: str, curb: bool = False,
                      curb_note: str | None = None,
                      annot: str | None = None) -> bytes:
    """G4/G6: live L1 along the roadway, fixed 2'-11 3/4" standard box width and
    9" min walls, matching ``g_type_inlet_rules._gt_geometry``."""
    L = max(2.0, float(_LIVE_PARAMS.get("x_dim_ft", 4.0)))
    W = _STD_G_WIDTH_IN / 12.0
    t_in = max(9.0, float(_LIVE_PARAMS.get("wall_thick_in", 9.0)))
    T = t_in / 12.0

    grate_type = str(_LIVE_PARAMS.get("grate_type", "Type 24"))

    saved_t, saved_w = _DIM_VALUES.get("T"), _DIM_VALUES.get("W")
    _DIM_VALUES["T"] = _fmt_dim_value("wall_thick_in", t_in)
    _DIM_VALUES["W"] = fmt_inches(_STD_G_WIDTH_IN)
    try:
        return _diag_g_inlet_plan(
            title,
            ol_ft=L, ow_ft=W, t_ft=T,
            l_label="L1", w_label="W",
            grate_label=grate_type.upper(),
            l_spot=_hs("x_dim_ft", label="L1 (length)",
                       value=_fmt_dim_value("x_dim_ft", L)),
            t_spot=_hs("wall_thick_in", label="Wall thickness",
                       value=f"{t_in:g}"),
            curb=curb, curb_note=curb_note, bar_note=bar_note, annot=annot,
            foot_note="L1 and H vary -- W = 2'-11 3/4\" (std) and T (9\" min) fixed per D72",
        )
    finally:
        for k, v in (("T", saved_t), ("W", saved_w)):
            if v is None:
                _DIM_VALUES.pop(k, None)
            else:
                _DIM_VALUES[k] = v


def _diag_gt_inlet(title: str, *, w_int_ft: float, t_nom_in: float,
                   curb_label: str, mark_zones: bool = True) -> bytes:
    """Plan view of a GT1/GT2 grate-top gutter inlet (Caltrans D72D).

    Fixed interior length 2'-11 3/8" + 3'-5 3/8" (tandem Type 18 grate bays,
    stove-bolted, no middle wall); interior width fixed per type (2'-0" GT1,
    3'-0" GT2).  Only wall thickness T (live) and height H (a note -- not
    visible in plan) vary.  Curb along one long wall per the adjacent curb.
    """
    BAY1 = 35.375 / 12.0     # 2'-11 3/8" grate bay
    BAY2 = 41.375 / 12.0     # 3'-5 3/8" grate bay
    IL = BAY1 + BAY2         # 6'-4 3/4" fixed interior length
    IW = w_int_ft
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", t_nom_in))
    T = max(t_nom_in, t_in) / 12.0
    _DIM_VALUES["T"] = fmt_inches(max(t_nom_in, t_in))

    OL = IL + 2 * T
    OW = IW + 2 * T

    fig, ax = _fig(7.5, 6.0)
    ax.set_xlim(-1.6, OL + 2.4)
    ax.set_ylim(-1.7, OW + 1.4)

    # ---- Geometry ----
    _rect(ax, 0, 0, OL, OW, fc=_CONCRETE, ec=_OUTLINE, lw=2.0)          # outer body
    _rect(ax, T, T, IL, IW, fc="white", ec=_OUTLINE, lw=1.5, zorder=3)  # interior clear

    # Tandem grate bays with X diagonals, split at the stove-bolt splice
    for bx, bl, label in ((T, BAY1, "GRATE\nTYPE 18"),
                          (T + BAY1, BAY2, "GRATE\nTYPE 18")):
        ax.add_patch(mpatches.Rectangle((bx, T), bl, IW,
                     linewidth=1.3, edgecolor=_OUTLINE, facecolor="none", zorder=4))
        ax.plot([bx, bx + bl], [T, T + IW], color=_DIM, lw=0.9, zorder=5)
        ax.plot([bx, bx + bl], [T + IW, T], color=_DIM, lw=0.9, zorder=5)
        ax.text(bx + bl / 2, T + IW / 2, label,
                ha="center", va="center", fontsize=7, color="#333", zorder=6,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.88))
    ax.plot([T + BAY1, T + BAY1], [T, T + IW],
            color=_OUTLINE, lw=1.6, zorder=5)
    ax.text(T + BAY1, T + IW + 0.12, "stove-bolt splice",
            ha="center", va="bottom", fontsize=6.5, color="#555", zorder=4)

    # Curb strip along the top long wall
    # ---- Bar-tag zones ----
    # Same shape as the G-family plan: OL runs along x, so the "length walls"
    # are top and bottom and the "width walls" are left and right. Spread across
    # the drawing so the two tag gutters share the load.
    # NO VISIBLE REINFORCEMENT = NO BAR MARK (2026-09-20): this plan draws
    # shaded walls, the curb band and the grates, never a bar, so a type
    # whose marks were reviewed registers nothing here.
    if mark_zones:
        zone(ax, "wall_short",     T / 2,            OW * 0.5)
        zone(ax, "floor",          T + IL * 0.25,    T + IW * 0.30)
        zone(ax, "wall_long",      T + IL * 0.62,    T / 2)
        zone(ax, "wall_perimeter", OL - T / 2,       OW * 0.5)
        zone(ax, "curb",           OL * 0.62,        OW + 0.16)

    _rect(ax, 0, OW, OL, 0.32, fc="#d9d2c4", ec=_OUTLINE, lw=1.2, zorder=2)
    ax.text(OL / 2, OW + 0.16, f"CURB  ({curb_label})", ha="center", va="center",
            fontsize=7, color="#555", zorder=4)

    # ---- Dimensions ----
    _ext_dim_h(ax, T, T + BAY1, 0, -0.62, "2'-11 3/8\"", fontsize=8)
    _ext_dim_h(ax, T + BAY1, T + IL, 0, -0.62, "3'-5 3/8\"", fontsize=8)
    _ext_dim_h(ax, 0, T, 0, -1.15, "T", fontsize=8)
    _ext_dim_h(ax, OL - T, OL, 0, -1.15, "T", fontsize=8)

    # Right side: interior width
    _ext_dim_v(ax, T, T + IW, OL, OL + 0.5, fmt_inches(IW * 12.0))

    ax.text(OL / 2, -1.55,
            f"Fixed {fmt_inches(IW * 12.0)} x 6'-4 3/4\" interior -- "
            "only T and H (≤ 6'-6\") vary",
            ha="center", va="center", fontsize=7.5, color="#333",
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#bbb", alpha=0.9))

    _axes_compass(ax, -1.3, -1.3)
    _title(ax, title)

    _DIM_VALUES.pop("T", None)
    return _to_png(fig)


def _diag_gt1_inlet() -> bytes:
    return _diag_gt_inlet("GT1 INLET -- PLAN VIEW (D72D)",
                          w_int_ft=2.0, t_nom_in=6.0,
                          curb_label="match adjacent, Type D shown", mark_zones=False)


def _diag_gt2_inlet() -> bytes:
    return _diag_gt_inlet("GT2 INLET -- PLAN VIEW (D72D)",
                          w_int_ft=3.0, t_nom_in=8.0,
                          curb_label="Type E", mark_zones=False)


def _diag_g1_inlet() -> bytes:
    # Keep the reinforcement ring, but omit the configuration-dependent note.
    return _diag_std_g_inlet("G1 INLET -- PLAN VIEW (D72B)", bar_note="")


def _diag_g3_inlet() -> bytes:
    return _diag_std_g_inlet("G3 INLET -- PLAN VIEW (D72B)",
                             curb=True, curb_note="verticals run into curb")


def _diag_g4_inlet() -> bytes:
    return _diag_var_g_inlet(
        "G4 INLET -- PLAN VIEW (D72B)",
        bar_note="",
        curb=True, curb_note="concrete curb type",
    )


def _diag_g5_inlet() -> bytes:
    # Plain curb, no spliced-dowel callout (Waldo, 2026-08-08).
    return _diag_std_g_inlet("G5 INLET -- PLAN VIEW (D72B)", curb=True)


def _diag_g6_inlet() -> bytes:
    return _diag_var_g_inlet(
        "G6 INLET -- PLAN VIEW (D72B)",
        bar_note="",
        annot="SAME SLOPE AS GUTTER -- no depression",
    )


# ==============================================================================
# D72B standard-plan PLAN overlays — extra gallery view for the G-type inlets.
# Base drawings live in static/diagrams/ with EMPTY dimension slots; live values
# are painted into the slots. Coords are normalized to the ink-cropped image.
# ==============================================================================

# Hotspots for the page currently being rendered: rectangles in 0..1 image
# coordinates that the app turns into click targets over the PNG. Filled by
# _collect_hotspots, drained by get_plan_view_live / get_section_views_live.
# Module-level for the same reason _LIVE_PARAMS is: callers hold _DIAGRAM_LOCK.
_HOTSPOTS: list[dict] = []


def _hs(field: str, *, mode: str = "direct", label: str = "",
        zone_index: int | None = None, value: str | None = None) -> dict:
    """Tag a label as editable. ``mode`` says how a typed value maps back to the
    form field: "direct" writes it as-is, "interior" adds 2*T (the clear
    dimension the app already round-trips for the X/Y Interior boxes), "zone"
    replaces one comma-separated zone of a schedule string (``zone_index``
    says which), leaving the other zones alone."""
    spot = {"field": field, "mode": mode, "label": label}
    if zone_index is not None:
        spot["zone_index"] = zone_index
    if value is not None:
        # Explicit prefill. The drawn text is a label ("X", or a dimension with
        # a min-size note after it), which is not what should land in the
        # editor when the user clicks it.
        spot["value"] = value
    return spot


def _collect_hotspots(fig, tagged) -> None:
    """Record each tagged label's drawn box in 0..1 coords of the SAVED png.

    savefig(bbox_inches="tight") crops the canvas and then pads it, so a raw
    canvas fraction would be wrong by several percent; map through the same
    tight box + pad_inches that savefig will use. Verified against the ink in
    the written file to ~0.002.
    """
    try:
        fig.canvas.draw()
        rend = fig.canvas.get_renderer()
        pad = float(plt.rcParams.get("savefig.pad_inches", 0.1))
        dpi = fig.dpi
        tb = fig.get_tightbbox(rend)
        x0, y0 = (tb.x0 - pad) * dpi, (tb.y0 - pad) * dpi
        W, H = (tb.width + 2 * pad) * dpi, (tb.height + 2 * pad) * dpi
        if W <= 0 or H <= 0:
            return
        for art, spot, txt in tagged:
            bb = art.get_window_extent(renderer=rend)
            rec = {
                "value": txt.split("=", 1)[-1].split("\n", 1)[0].strip()
                         if "=" in txt else txt.split("\n", 1)[0].strip(),
                **spot,          # an explicit value in the spec wins
                "x": float(max(0.0, (bb.x0 - x0) / W)),
                "y": float(max(0.0, 1 - (bb.y1 - y0) / H)),
                "w": float((bb.x1 - bb.x0) / W),
                "h": float((bb.y1 - bb.y0) / H),
            }
            # A dimension the drawing really draws for this field can be
            # dragged: the renderer attached the dimension line's two ends
            # (data coords) and the inches it spans, so the app can turn a
            # pointer delta into inches. A view with no such line for the
            # field gets no drag -- the label stays click-to-type only.
            dl = getattr(art, "_cn_dimline", None)
            if dl:
                (ax0, ay0), (ax1, ay1), inches, axis = dl
                tr = art.axes.transData
                px0, py0 = tr.transform((ax0, ay0)); px1, py1 = tr.transform((ax1, ay1))
                rec["drag"] = {
                    "axis": axis, "inches": float(inches),
                    "x0": float((px0 - x0) / W), "y0": float(1 - (py0 - y0) / H),
                    "x1": float((px1 - x0) / W), "y1": float(1 - (py1 - y0) / H),
                }
            _HOTSPOTS.append(rec)
    except Exception:
        pass          # a page without hotspots still renders fine


def _in8(v_in: float) -> str:
    """Inches -> ft-in string at 1/8\" precision, e.g. 35.375 -> 2'-11 3/8\"."""
    return _fmt_dim_value("x_ft", v_in / 12.0)


_PLAN_MAX_PX = 2200      # long edge of the cropped drawing handed to imshow
# Overlay text sizes, one knob per role. These read at a glance in the app's
# diagram pane, which scales the PNG down; the drawn linework is thin, so the
# values have to carry more weight than they would on a printed sheet.
_FS_DIM     = 15.5       # the unique dimension on a run (interior span, H)
_FS_T       = 13.5       # repeated wall slots (T), and secondary values
_FS_CALLOUT = 13.5       # leader callouts (H depth on the plans)
# Reference width for fs_scale="auto": the G-inlet section bases the sizes
# above were tuned against are 1860-1960 px wide after cropping.
_FS_REF_IW    = 1900
_FS_MIN_SCALE = 0.58
_PLAN_PADL = 0.22        # left margin for the H depth callout
_PLAN_PADR = 0.20        # right margin so the vertical stack reads horizontally


def _plan_base_img(fname: str, inset: float = 0.0):
    """Load + ink-crop a D72B plan base; None if missing/blank. ``inset`` cuts
    a border frame drawn on the sheet (fraction of the first crop) and re-crops.

    The drawing occupies only part of its (A4-shaped) sheet, so the crop is taken
    at FULL source resolution and only the crop is downscaled — thumbnailing the
    whole sheet first, as _load_base_image does, threw away most of the drawing's
    pixels and was what made these overlays look soft. PIL crops lazily, so peak
    memory stays near the cropped region rather than the whole sheet.
    """
    from pathlib import Path as _Path
    base = _Path(__file__).parent.parent / "static" / "diagrams" / fname
    try:
        stamp = base.stat()
    except OSError:
        return None
    return _cached_plan_base_img(str(base), inset, stamp.st_mtime_ns, stamp.st_size)


@_lru_cache(maxsize=4)
def _cached_plan_base_img(path: str, inset: float, mtime_ns: int, size: int):
    # Static sheet pixels are reused by the overlay, dot detector, and anchor
    # resolver. Four RGB arrays at <=2200² pixels bound this cache to <56 MiB
    # per worker. File stamps invalidate edited assets; job dimensions are not
    # cached here. Consumers must never paint into this shared source array.
    base = path
    try:
        from PIL import Image
        import numpy as _np
        with Image.open(base) as im:
            im = im.convert("RGB")
            # Ink bbox off a cheap thumbnail, then scale it back to full res.
            probe = im.copy()
            probe.thumbnail((900, 900))
            a = _np.asarray(probe.convert("L"))
            dark = a < 200
            rows = _np.where(dark.any(axis=1))[0]
            cols = _np.where(dark.any(axis=0))[0]
            if not len(rows) or not len(cols):
                return None                      # blank/white placeholder export
            fx, fy = im.width / probe.width, im.height / probe.height
            x0, x1 = cols[0] * fx, (cols[-1] + 1) * fx
            y0, y1 = rows[0] * fy, (rows[-1] + 1) * fy
            mx, my = 0.04 * (x1 - x0), 0.04 * (y1 - y0)
            if inset:                            # drop the sheet's border frame
                x0 += inset * (x1 - x0); x1 -= inset * (x1 - x0)
                y0 += inset * (y1 - y0); y1 -= inset * (y1 - y0)
                mx = my = 0.0
            box = (max(0, int(x0 - mx)), max(0, int(y0 - my)),
                   min(im.width, int(x1 + mx)), min(im.height, int(y1 + my)))
            crop = im.crop(box)
            crop.thumbnail((_PLAN_MAX_PX, _PLAN_MAX_PX))
            img = _np.asarray(crop)
    except Exception:
        return None
    if inset:
        img = _crop_to_ink(img, 0.04)
    img.setflags(write=False)
    return img


def _plan_overlay_png(fname: str, title: str, labels, *, legend=None,
                      callouts=None, inset: float = 0.0, figw: float = 8.0,
                      padl: float = 0.0, padr: float = 0.0,
                      zones=None, fs_scale: float = 1.0,
                      snap_zones: bool = True,
                      crop_below: float | None = None,
                      decorate=None) -> bytes | None:
    """Paint (x, y, text, fontsize, rotation) labels onto a plan base image.

    ``crop_below`` (an image-height fraction) cuts the view there: the
    figure stops just under that line (the same vertical scale as the full
    view, so text and dots keep their size) and the base below it is painted
    out. Bar-tag zones under the cut are dropped, so no leader points at
    steel that is not drawn; the caller places its own labels for the cut
    view. ``decorate(ax)`` draws extra linework (a break line, a dimension
    chain moved up under the cut) over the base, in the same data coords.

    Labels sit BESIDE their dimension lines (Caltrans style), not boxed on top
    of them; every value reads horizontally (rot=0) unless a slot is too tight.
    ``padl`` / ``padr`` widen the axes past the image so a horizontal value can
    sit clear of a dimension line running down the sheet edge.
    ``callouts`` are (tx, ty, text, fs, px, py) leader arrows: text at (tx, ty)
    pointing at (px, py). ``legend`` is a note block under the drawing.

    ``fs_scale`` multiplies every size on the page -- labels, callouts and the
    note block. The _FS_* constants are absolute points, but a base is drawn to
    8 inches whatever its pixel width, so a 900px trace is magnified twice as
    hard as an 1800px one and the same 15.5pt label lands twice as heavy on it.
    Pass "auto" to size the text off the base's own resolution; 1.0 leaves the
    tuned G-inlet pages exactly as they were.
    """
    img = _plan_base_img(fname, inset)
    if img is None:
        return None
    ih, iw = img.shape[0], img.shape[1]
    if fs_scale == "auto":
        # The G-inlet bases the _FS_* constants were tuned on land around
        # _FS_REF_IW px wide. A narrower base is blown up more to fill the same
        # 8 inches, so its labels have to come down by the same ratio to sit in
        # the drawing rather than on top of it. Floored: past a point the value
        # stops being readable, which is worse than being slightly heavy.
        fs_scale = min(1.0, max(_FS_MIN_SCALE, iw / _FS_REF_IW))
    # Extra strip below the sheet: the bottom dimension values hang UNDER their
    # line (cleaner than sitting on it, and it never breaks the linework), and
    # the legend needs room below that again.
    pad = 0.16 if legend else 0.09
    span = 1.0 + padl + padr
    fig_h = figw * (ih / iw + pad)
    y_lo = -pad
    if crop_below is not None:
        # keep the full view's inches-per-unit, just show less of it
        y_lo = crop_below - pad
        fig_h *= (1.0 - y_lo) / (1.0 + pad)
    fig, ax = plt.subplots(figsize=(figw * span, fig_h))
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
    ax.set_xlim(-padl, 1 + padr); ax.set_ylim(y_lo, 1); ax.axis("off")
    ax.set_title(title, fontsize=12, fontweight="bold", color=_LABEL, pad=8)
    if crop_below is not None:
        from matplotlib.patches import Rectangle as _Rect
        ax.add_patch(_Rect((-padl - 0.01, y_lo - 0.01), span + 0.02,
                           crop_below - y_lo + 0.01, facecolor="white",
                           edgecolor="none", zorder=1))
    if decorate is not None:
        decorate(ax)
    # Data coords, not transAxes: the image sits at extent [0,1] so the
    # calibrated positions stay put even with the margins added around it.
    # A label may carry a 6th element: the hotspot spec that makes it clickable
    # in the app. Keep the artist so its drawn box can be measured below.
    # Bar-tag zones, in the same image-normalized coords as the labels. A view
    # that names none of them simply carries no tags.
    #
    # Every anchor is pulled onto the nearest bar the base draws before it is
    # registered, so a hand-measured point that lands beside its bar is
    # corrected rather than shipped. The pull is short by design: it fixes
    # placement, it does not choose a different bar. snap_zones=False is for a
    # view whose anchors deliberately sit off the steel.
    # Spec anchors are already ON their bar; only the legacy typed points
    # get the short dot-snap (a spec that names a line must not be pulled
    # onto the dot beside it).
    from web import ink_anchors as _ia
    legacy = [z for z in (zones or ()) if not _ia.is_spec(z)]
    specs = [z for z in (zones or ()) if _ia.is_spec(z)]
    if snap_zones:
        legacy = _on_bars(fname, legacy, inset=inset)
    zones = list(legacy) + _resolve_zone_specs(fname, specs, inset=inset)
    if crop_below is not None:
        zones = [z for z in zones if z[2] >= crop_below]
    for z in zones:
        zone(ax, z[0], z[1], z[2], kind=(z[3] if len(z) > 3 else None),
             approach=(z[4] if len(z) > 4 else None),
             label_shift=(z[5] if len(z) > 5 else None))

    tagged: list[tuple] = []
    for lab in labels:
        x, y, txt, fs, rot = lab[:5]
        spot = lab[5] if len(lab) > 5 else None
        art = ax.text(x, y, txt, ha="center", va="center",
                      rotation=rot, rotation_mode="anchor", fontsize=fs * fs_scale,
                      color=_LABEL, fontweight="bold", zorder=6,
                      bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none",
                                alpha=0.92))
        if spot:
            tagged.append((art, spot, txt))
    for cal in (callouts or ()):
        tx, ty, txt, fs, px, py = cal[:6]
        spot = cal[6] if len(cal) > 6 else None
        art = ax.annotate(txt, xy=(px, py), xytext=(tx, ty),
                          ha="center", va="center", fontsize=fs * fs_scale,
                          color=_LABEL,
                          fontweight="bold", zorder=7,
                          arrowprops=dict(arrowstyle="->", color=_LABEL, lw=1.2,
                                          shrinkA=3, shrinkB=1),
                          bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#999",
                                    lw=0.9, alpha=0.95))
        if spot:
            tagged.append((art, spot, txt))
    if legend:
        ax.text(1 + padr, -pad * 0.92, "   ".join(legend),
                ha="right", va="bottom", fontsize=11 * fs_scale, color=_LABEL,
                fontweight="bold", zorder=6,
                bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="#999",
                          lw=1.0, alpha=0.95))
    _collect_hotspots(fig, tagged)
    # Higher dpi than the programmatic diagrams: this page is a scan of real
    # linework, so it has detail worth resolving on a retina display.
    return _to_png(fig, dpi=200)


def _plan_std_g(fname: str, type_label: str, *, t_min: float = 6.0,
                slots: dict | None = None) -> bytes | None:
    """Shared G1/G3/G5/G6 overlay: T slots live, fixed 2'-0\" x 2'-11 3/8\"
    interior, H in the corner note. ``slots`` gives the per-base coordinates."""
    s = slots or {}
    t_in = max(t_min, float(_LIVE_PARAMS.get("wall_thick_in", t_min)))
    T = _in8(t_in)
    H = _in8(float(_LIVE_PARAMS.get("y_dim_ft", 6.5)) * 12.0)
    # Every slot carries its own value, horizontal. The right-hand stack is
    # pushed into the added right margin so the horizontal text clears the
    # sheet's own dimension line instead of sitting on top of it.
    RX = 1.0 + _PLAN_PADR * 0.45
    # The 2'-0" and 2'-11 3/8" interiors are fixed on this sheet (only T and H
    # vary for G1/G3/G5/G6), so they get no hotspot — a dead click target is
    # worse than none.
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    labels = [
        # right vertical dim: T / 2'-11 3/8" / T
        (RX, s["rt"], f"T = {T}", _FS_T, 0, hs_t),
        (RX, s["rm"], "2'-11 3/8\"", _FS_DIM, 0),
        (RX, s["rb"], f"T = {T}", _FS_T, 0, hs_t),
        # bottom dim: T / 2'-0" / T
        (s["bl"], s["by"], f"T = {T}", _FS_T, 0, hs_t),
        (s["bm"], s["by"], "2'-0\"", _FS_DIM, 0),
        (s["br"], s["by"], f"T = {T}", _FS_T, 0, hs_t),
    ]
    # H is a depth (grate to flowline) — it has no dimension line in a PLAN, so
    # it is called out with a leader to the box rather than drawn as a plan dim.
    callouts = [(-_PLAN_PADL * 0.55, s.get("hy", 0.55), f"H = {H}\n(depth)", _FS_CALLOUT,
                 s.get("hx", 0.06), s.get("hy", 0.55),
                 _hs("y_dim_ft", label="H (depth)"))]
    # ---- Bar-tag zones ----
    # The slots already declare the box: rt/rm/rb are the top wall, interior and
    # bottom wall in y; bl/bm/br the left wall, interior and right wall in x.
    # The right-hand dim reads 2'-11 3/8" (the ~3'-0" direction, vertical here)
    # and the bottom reads 2'-0", so the top and bottom walls are the "2 ft"
    # walls and the left and right are the "3 ft" ones -- which is exactly how
    # the G rules name them.
    rt, rm, rb = s["rt"], s["rm"], s["rb"]
    bl, bm, br = s["bl"], s["bm"], s["br"]
    zn = [
        ("wall_long",      bl, rm),          # left wall, runs the 3 ft length
        ("floor",          bm, rm),
        ("wall_short",     bm, rt),          # top wall, spans the 2 ft width
        ("deck",           bm, rm + (rt - rm) * 0.34),
        ("grate_level",    bm, rm + (rt - rm) * 0.66),
        ("wall_perimeter", br, rm),
        ("corner_outside", br, rb),
    ]
    return _plan_overlay_png(fname, f"STANDARD PLAN — {type_label}", labels,
                             callouts=callouts, zones=zn,
                             padl=_PLAN_PADL, padr=_PLAN_PADR)


def _plan_g_sheet(gt: str, *, pipe: bool = True, top: bool = False) -> bytes | None:
    """D72B PLAN, TYPE G1 / G3 / G5 / G6, drawn from the Caltrans sheet's own
    linework (web/d72b_plan_g_trace.py; plan-view trial 2026-11-13, replacing
    the label overlays on the traced g*drawing.png bases). Live: T (four
    slots, wall_thick_in) moves each wall's outer face, and everything
    outboard of it, by T - 6"; H is a note. The 2'-0" x 2'-11 3/8" interior
    is the sheet's. No steel is drawn, so nothing is registered (view_policy:
    D72B plans carry no marks). ``pipe=False`` is the "No Pipe" page: the
    same drawing without the outlet stub."""
    from web.d72b_plan_g_trace import PLANS
    TR = PLANS[gt]
    t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
    # a Top (owner 2026-11-25, G5 Inlet Top) reads the top's own height
    h_field = "wall_height_ft" if top else "y_dim_ft"
    H = _in8(float(_LIVE_PARAMS.get(h_field, 2.0 if top else 6.5)) * 12.0)
    T = _in8(t_in)
    XLO, XLI, XRI, XRO = TR["x"]
    YTO, YTI, YBI, YBO = TR["y"]
    S_PT = (XRI - XLI) / 24.0               # sheet points per inch across the 2'-0"
    dT = (t_in - 6.0) * S_PT
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y < YTI - 0.05: y -= dT
        elif y > YBI + 0.05: y += dT
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]
    if TR["pipe"] == "right":
        is_pipe = lambda pts: max(p[0] for p in pts) > XRO + 0.5
    else:
        is_pipe = lambda pts: min(p[1] for p in pts) < YTO - 0.5
    title = f"STANDARD PLAN — TYPE {gt}" + (" (D72B)" if pipe else ", NO PIPE (D72B)")
    x0, x1, y0, y1 = XLO - dT, XRO + dT, YTO - dT, YBO + dT
    top_pad = 22.0 if (pipe and TR["pipe"] == "top") else 14.0
    fig, ax = _pl_setup((x1 - x0 + 70) * K, (y1 - y0 + 32 + top_pad) * K, title)
    ax.set_xlim((x0 - 28) * K, (x1 + 42) * K); ax.set_ylim((y1 + 24) * K, (y0 - top_pad - 8) * K)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    hs_h = _hs(h_field, label="H (top height)" if top else "H (depth)")
    # -- concrete tint, then the sheet's linework ------------------------------------
    _pl_fill(ax, [P(XLO, YTO), P(XRO, YTO), P(XRO, YBO), P(XLO, YBO)])
    _pl_fill(ax, [P(XLI, YTI), P(XRI, YTI), P(XRI, YBI), P(XLI, YBI)], color="white", z=1.5)
    for pts in TR["lines"]:
        if not pipe and is_pipe(pts): continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        outline = max(xs) - min(xs) > 40 or max(ys) - min(ys) > 50
        _pl_ln(ax, PP(pts), _PL_LW if outline else _PL_MED)
    for pts in TR["hidden"]:
        if pipe or not is_pipe(pts):
            _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    ax.text(*P((XLI + XRI) / 2, (YTI + YBI) / 2 + 1.5), TR["grate"], ha="center", va="center",
            fontsize=_PL_FS + 1, color=_LABEL, linespacing=1.3, zorder=6)
    # -- section cut, as the sheet places it (through the box, looking up the page) -----
    cy_u = (YTI + YBI) / 2 * K
    for cx, stem_x in ((x0 - 13.0, x0), (x1 + 13.0, x1)):
        _pl_marker(ax, cx * K, cy_u, TR["letter"], [(cx * K, cy_u), (stem_x * K, cy_u)], "u")
    # -- dimensions, at the sheet's dimension-line positions --------------------------
    FS = 10.0
    for y in (YTO, YTI, YBI, YBO): _pl_ext(ax, [P(x1 + 1.5, y), P(x1 + 36.0, y)])
    xd = (x1 + 34.0) * K
    _pl_dim_v(ax, xd, P(0, YTO)[1], P(0, YTI)[1], f"T = {T}", hs_t, outside=True, side=-1, fs=FS)
    _pl_dim_v(ax, xd, P(0, YTI)[1], P(0, YBI)[1], "2'-11⅜\"", side=-1, fs=FS)
    _pl_dim_v(ax, xd, P(0, YBI)[1], P(0, YBO)[1], f"T = {T}", hs_t, outside=True, side=-1, fs=FS)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [P(x, y1 + 1.5), P(x, y1 + 11.5)])
    yd = P(0, y1 + 9.5)[1]
    _pl_dim_h(ax, P(XLO, 0)[0], P(XLI, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, P(XLI, 0)[0], P(XRI, 0)[0], yd, "2'-0\"", fs=FS)
    _pl_dim_h(ax, P(XRI, 0)[0], P(XRO, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    # -- H is a depth: a note on the box, not a plan dimension --------------------------
    _hot(ax, x0 * K, (y0 - top_pad + 2.0) * K, f"H = {H} (DEPTH)", hs_h, ha="left", va="top",
         fontsize=FS, fontweight="bold", color=_LABEL, zorder=6, path_effects=_pl_halo())
    _pl_leader(ax, ((x0 + 4.0) * K, (y0 - top_pad + 6.5) * K), ((x0 + 4.0) * K, (y0 - 0.2) * K))
    return _to_png(fig)


def _plan_g1() -> bytes | None:
    return _plan_g_sheet("G1")


def _plan_g3() -> bytes | None:
    return _plan_g_sheet("G3")


def _plan_g5() -> bytes | None:
    return _plan_g_sheet("G5")


def _plan_g6() -> bytes | None:
    return _plan_g_sheet("G6")


def _plan_std_g2g4(type_label: str, mid_v: str, mid_b: str,
                   t_in: float, *, hs_v=None, hs_b=None) -> tuple[list, str]:
    """STANDARD TYPE G2 OR G4 base: T slots live; the tall interior (two grate
    bays) and the bottom interior get the supplied strings. ``hs_v``/``hs_b``
    make those two spans editable where a form field backs them."""
    T = _in8(t_in)
    RX = 1.0 + _PLAN_PADR * 0.45
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    # Only the first slot names T. Repeating "T = 9"" at all four corners just
    # says the same thing four times; the other three are dimensions like any
    # other on the sheet and read as the bare value (Waldo, 2026-08-30). They
    # all stay clickable, so any of them still edits T.
    # Positions are the MEASURED midpoints of each dimension segment on the
    # base, found by locating the tick/arrowhead clusters on the two chains and
    # halving between them, rather than the eyeballed values that had the
    # bottom-left label sitting 0.06 to the right of its own segment.
    # Measured through _plan_base_img's own crop, which is the frame the overlay
    # draws into -- measuring the raw sheet instead gives a different scale and
    # was how the bottom-left label ended up 0.03 off its segment.
    #   bottom ticks x = 0.0402 / 0.1302 / 0.6252 / 0.7152
    #   right  ticks y = 0.9548 / 0.8506 / 0.2667 / 0.1672
    labels = [
        (RX, 0.9027, f"T = {T}", _FS_T, 0, hs_t),
        (RX, 0.5586, mid_v, _FS_DIM, 0, hs_v),
        (RX, 0.2169, T, _FS_T, 0, hs_t),
        (0.0852, 0.016, T, _FS_T, 0, hs_t),
        (0.3777, 0.016, mid_b, _FS_DIM, 0, hs_b),
        (0.6702, 0.016, T, _FS_T, 0, hs_t),
    ]
    # ---- Bar-tag zones ----
    # The dim slots fix the box: right-hand ticks at y 0.905 / 0.560 / 0.215 are
    # the top wall, interior and bottom wall; bottom ticks at x 0.115 / 0.390 /
    # 0.670 are the left wall, interior and right wall. The grate bays sit to
    # the right on this base, so the right wall is the grate side.
    #
    # Both vocabularies are registered because this one base serves G2 (which
    # names walls left/top/bottom/grate-side) and G4 (which names them
    # short/long/perimeter). Two names on one point is fine -- the left wall
    # really is the long wall.
    zn = [
        ("wall_left",       0.115, 0.560),
        ("wall_long",       0.115, 0.560),
        ("floor",           0.300, 0.430),
        ("gutter",          0.300, 0.560),
        ("wall_bottom",     0.330, 0.215),
        ("wall_top",        0.470, 0.905),
        ("wall_short",      0.470, 0.905),
        ("grate_level",     0.545, 0.700),
        ("deck",            0.545, 0.470),
        ("wall_grate_side", 0.670, 0.560),
        ("wall_perimeter",  0.670, 0.560),
        ("corner_outside",  0.670, 0.215),
    ]
    return labels, T, zn   # caller supplies the H callout then renders


def _plan_g2() -> bytes | None:
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9))
    x_ext = float(_LIVE_PARAMS.get("x_dim_ft", 5.5)) * 12.0
    y_ext = _LIVE_PARAMS.get("y_dim_ft")
    y_int = (float(y_ext) * 12.0 - 2 * t_in) if y_ext else 36.0
    H = _in8(float(_LIVE_PARAMS.get("wall_height_ft", 4.0)) * 12.0)
    x_int = _in8(max(x_ext - 2 * t_in, 0))
    # X reads across the bottom and Y up the right side, the way a plan view is
    # dimensioned everywhere else in the gallery. These were the other way
    # round, which put the 4'-0" X interior on the vertical chain and left the
    # right-hand chain summing to the X exterior (Waldo, 2026-08-26).
    labels, T, zn = _plan_std_g2g4(
        "TYPE G2", _in8(max(y_int, 0)), x_int, t_in,
        hs_v=_hs("y_dim_ft", mode="interior", label="Y interior"),
        hs_b=_hs("x_dim_ft", mode="interior", label="X interior"))
    return _plan_overlay_png(
        "standardg2org4drawing.png", "STANDARD PLAN — TYPE G2 OR G4", labels,
        callouts=[(-_PLAN_PADL * 0.55, 0.55, f"H = {H}\n(depth)", _FS_CALLOUT,
                   0.052, 0.55, _hs("wall_height_ft", label="H (wall height)"))],
        padl=_PLAN_PADL, padr=_PLAN_PADR, zones=zn,
        legend=[f"X = {_in8(x_ext)} ext / {x_int} int"])


def _plan_g4() -> bytes | None:
    """D72B PLAN, STANDARD TYPE G2 OR G4, drawn from the Caltrans sheet's own
    linework (web/d72b_plan_g24_trace.STD; plan-view trial 2026-11-13,
    replacing the label overlay on standardg2org4drawing.png). Live: T moves
    the wall faces; L1 (x_dim_ft, the box length along the bottom chain)
    opens a band between the opening's dashed edge and the grate bays; H is
    a note. No steel, no zones (view_policy zeroes the D72B plans). The
    sheet's "curb not shown" note and the pipe-penetration note are not
    printed; the bottom slot reads the live length."""
    from web.d72b_plan_g24_trace import STD as TR
    t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 8)))
    L_in = float(_LIVE_PARAMS.get("x_dim_ft", 4.0)) * 12.0
    H = _in8(float(_LIVE_PARAMS.get("y_dim_ft", 5.0)) * 12.0)
    T = _in8(t_in)
    XLO, XLI, XRI, XRO = TR["x"]; YTO, YTI, YBI, YBO = TR["y"]
    S_PT = (XRI - XLI) / 35.375
    dT = (t_in - 6.0) * S_PT
    dL = max(L_in - 35.375, 0.0) * S_PT
    X_BAND = 330.0                            # clear run: dashed opening edge .. grate bay
    K = 10.0
    def P(x, y):
        if x > X_BAND: x += dL
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05 + dL: x += dT
        if y < YTI - 0.05: y -= dT
        elif y > YBI + 0.05: y += dT
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dL + dT, YTO - dT, YBO + dT
    fig, ax = _pl_setup((x1 - x0 + 70) * K, (y1 - y0 + 50) * K, "STANDARD PLAN — TYPE G2 OR G4 (D72B)")
    ax.set_xlim((x0 - 28) * K, (x1 + 42) * K); ax.set_ylim((y1 + 26) * K, (y0 - 24) * K)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    _pl_fill(ax, [P(XLO, YTO), P(XRO, YTO), P(XRO, YBO), P(XLO, YBO)])
    _pl_fill(ax, [P(XLI, YTI), P(XRI, YTI), P(XRI, YBI), P(XLI, YBI)], color="white", z=1.5)
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 60 or max(ys) - min(ys) > 60) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    ax.text(*P(358.5, 121.0), "GRATE\nTYPE 18", ha="center", va="center", fontsize=_PL_FS,
            color=_LABEL, linespacing=1.3, zorder=6)
    ax.text(*P(349.5, 141.0), "GRATE\nTYPE 24", ha="center", va="center", fontsize=_PL_FS,
            color=_LABEL, linespacing=1.3, zorder=6)
    # the sheet's L1 arrows, opening edge to each grate bay
    for yl, xg in ((113.5, 346.1), (138.5, 337.3)):
        _pl_dim_h(ax, P(XLI, 0)[0], P(xg, 0)[0], P(0, yl)[1], "L1", fs=9.0)
    # section cuts H-H and C-C (both look up the page), at the sheet's levels
    for letter, yc in (("H", 108.0), ("C", 140.5)):
        for cx, sx in ((x0 - 13.0, x0), (x1 + 13.0, x1)):
            _pl_marker(ax, cx * K, yc * K, letter, [(cx * K, yc * K), (sx * K, yc * K)], "u")
    FS = 10.0
    for y in (YTO, YTI, YBI, YBO): _pl_ext(ax, [P(x1 + 1.5, y), P(x1 + 36.0, y)])
    xd = (x1 + 34.0) * K
    _pl_dim_v(ax, xd, P(0, YTO)[1], P(0, YTI)[1], f"T = {T}", hs_t, outside=True, side=-1, fs=FS)
    _pl_dim_v(ax, xd, P(0, YTI)[1], P(0, YBI)[1], "2'-11⅜\"", side=-1, fs=FS)
    _pl_dim_v(ax, xd, P(0, YBI)[1], P(0, YBO)[1], f"T = {T}", hs_t, outside=True, side=-1, fs=FS)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(P(x, 0)[0], (y1 + 1.5) * K), (P(x, 0)[0], (y1 + 11.5) * K)])
    yd = (y1 + 9.5) * K
    _pl_dim_h(ax, P(XLO, 0)[0], P(XLI, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, P(XLI, 0)[0], P(XRI, 0)[0], yd, _in8(L_in), _hs("x_dim_ft", label="L1 (box length)"), fs=FS)
    _pl_dim_h(ax, P(XRI, 0)[0], P(XRO, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _hot(ax, x0 * K, (y0 - 14.0) * K, f"H = {H} (DEPTH)", _hs("y_dim_ft", label="H (depth)"), ha="left",
         va="top", fontsize=FS, fontweight="bold", color=_LABEL, zorder=6, path_effects=_pl_halo())
    _pl_leader(ax, ((x0 + 4.0) * K, (y0 - 9.5) * K), ((x0 + 4.0) * K, (y0 - 0.2) * K))
    return _to_png(fig)


# Per-type levels for the vector GT plans, in the pixels of the traced bases
# they replace (gt1..gt4.png, all drawn 1600 px wide with the same x layout):
#   yo   outer face, top and bottom          yi0  inner face of the back wall
#   yg   top edge of the grate frame         yb   inner face of the front wall
#   yn   top of the centre notch in the back wall (None: no notch)
#   full / dash_full   lines the sheet runs the whole width (curb and slab edges)
#   legs  the inner end-wall faces above the grate: (style, y_from, y_to) runs
#   side / mid  the centre support's two flanges and its web above the grate:
#               (y_top, dashed?)
_GT_PLAN = {
    "GT1": dict(yo=(96, 523), yi0=167, yg=235, yb=453, yn=107, full=(), dash_full=(),
                legs=(("-", 172, 235),), side=(188, False), mid=(107, True), grate="GRATE\nTYPE 18"),
    "GT2": dict(yo=(100, 655), yi0=170, yg=378, yb=588, yn=112, full=(237, 378), dash_full=(),
                legs=(("--", 170, 378),), side=(190, True), mid=(112, True), grate=None),
    "GT3": dict(yo=(97, 523), yi0=168, yg=168, yb=453, yn=None, full=(150, 168), dash_full=(115,),
                legs=(), side=(120, False), mid=(120, False), grate=None),
    "GT4": dict(yo=(102, 655), yi0=171, yg=308, yb=588, yn=114, full=(223, 292, 310), dash_full=(),
                legs=(("-", 171, 223), ("-", 245, 308)), side=(192, True), mid=(114, True),
                grate=None),
}


def _plan_gt(gt: str, *, t_nom: float, mark_zones: bool = True) -> bytes | None:
    """GT PLAN (D72D), drawn as vector linework (plan-view trial 2026-11-13;
    before that, label overlays on the traced gt1..gt4.png, whose pixels the
    coordinates here are): tandem grate bays, no middle wall. The box, the
    hidden back-wall face with its centre notch, the curb / slab edges, the
    grate frame with its end angles, bolt holes, centre support and the two
    latch plates.

    Dimensions: T / interior width / T down the left, T / 2'-11 3/8" /
    3'-5 3/8" / T across the bottom. The interior width comes from the
    engine's own fixed-geometry table so the label can never drift from the
    barlist.

    The plan draws no bar, so it registers no zone (NO VISIBLE REINFORCEMENT =
    NO BAR MARK). ``mark_zones`` is the review gate the reviewed types pass as
    False; there is no steel linework here for a True to anchor to."""
    g = _GT_PLAN[gt]
    t_in = max(t_nom, float(_LIVE_PARAMS.get("wall_thick_in", t_nom)))
    T = _in8(t_in)
    H = _in8(float(_LIVE_PARAMS.get("y_dim_ft", 6.5)) * 12.0)
    try:
        from vistadetail.engine.rules.gt_inlet_rules import _GT_CFG
        w_int = _GT_CFG[gt]["w_int"]
    except Exception:
        w_int = 24.0
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    hs_h = _hs("y_dim_ft", label="H (depth)")
    (Y0, Y1), YI, YG, YB = g["yo"], g["yi0"], g["yg"], g["yb"]
    X0, XI, XM, XJ, X1 = 497, 564, 957, 1417, 1484     # outer, inner, bay split, inner, outer
    FS = 10.0
    y_top, y_bot = Y0 - 96, Y1 + 138
    fig, ax = _pl_setup(1250, y_bot - y_top, f"STANDARD PLAN — TYPE {gt} (D72D)")
    ax.set_xlim(345, 1595); ax.set_ylim(y_bot, y_top)
    # -- box, and the grate opening inside it ------------------------------------
    outline = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    _pl_fill(ax, outline)
    _pl_fill(ax, [(531, YG), (1450, YG), (1450, YB), (531, YB)], color="white", z=1.5)
    _pl_ln(ax, outline + [outline[0]])
    # -- curb / slab edges the sheet runs the full width ---------------------------
    for yy in g["full"]:
        _pl_ln(ax, [(X0, yy), (X1, yy)], _PL_MED)
    for yy in g["dash_full"]:
        _pl_ln(ax, [(X0 + 8, yy), (X1, yy)], _PL_HID, ls=_PL_DASH)
    # -- hidden back-wall face, stepping up round the centre notch ------------------
    if g["yn"] is not None:
        _pl_ln(ax, [(XI, YI), (XM, YI)], _PL_HID, ls=_PL_DASH)
        _pl_ln(ax, [(1023, YI), (XJ, YI)], _PL_HID, ls=_PL_DASH)
        _pl_ln(ax, [(XM, YI), (XM, g["yn"]), (1023, g["yn"]), (1023, YI)], _PL_MED)
    for ls, ya, yb_ in g["legs"]:                     # inner end-wall faces above the grate
        for xx in (XI, XJ):
            if ls == "--":
                _pl_ln(ax, [(xx, ya), (xx, yb_)], _PL_HID, ls=_PL_DASH)
            else:
                _pl_ln(ax, [(xx, ya), (xx, yb_)], _PL_MED)
    # -- centre support: two flanges and the web, running out past the front wall ----
    y_foot = Y1 - 11
    (ys, s_dash), (ym, m_dash) = g["side"], g["mid"]
    for xx in (XM, 1023):
        if s_dash:
            _pl_ln(ax, [(xx, ys), (xx, YG)], _PL_HID, ls=_PL_DASH)
            _pl_ln(ax, [(xx, YG), (xx, y_foot)], 1.5)
        else:
            _pl_ln(ax, [(xx, ys), (xx, y_foot)], 1.5)
    if m_dash:
        _pl_ln(ax, [(990, ym), (990, YG)], 2.4, ls=(0, (9, 3.5)))
        _pl_ln(ax, [(990, YG), (990, y_foot)], 2.4, z=3.8)    # over the latch plates
    else:
        _pl_ln(ax, [(990, ym), (990, y_foot)], 2.4, z=3.8)
        _pl_ln(ax, [(XM, ym), (1023, ym)], 1.5)
    _pl_ln(ax, [(XM, y_foot), (1023, y_foot)], 1.5)
    # -- grate frame: end angles, front and curb-side edges, bolt holes --------------
    _pl_ln(ax, [(531, YG), (1450, YG)], 2.4, ls=(0, (13, 3)))
    _pl_ln(ax, [(531, YG), (531, YB), (1450, YB), (1450, YG)], 2.6)
    for xx in (XI, XJ):
        _pl_ln(ax, [(xx, YG), (xx, YB)], 1.5)
    for xx in (548, 972, 1008, 1433):
        for yy in (YG + 44, YB - 43):
            ax.add_patch(plt.Circle((xx, yy), 7.5, fc="white", ec=_OUTLINE, lw=1.5, zorder=4))
    # -- the two latch plates across the centre support --------------------------------
    for xa, xb, dy in ((890, 1090, 69), (850, 1130, 34)):
        yt = YB - dy
        _pl_fill(ax, [(xa, yt), (xb, yt), (xb - 4, yt + 12), (xa + 4, yt + 12)], color="white", z=3.5)
        _pl_ln(ax, [(xa, yt), (xb, yt), (xb - 4, yt + 12), (xa + 4, yt + 12), (xa, yt)], 1.3, z=3.6)
    if g["grate"]:
        ax.text(725, (YG + YB) / 2 - 4, g["grate"], ha="center", va="center", fontsize=FS,
                color=_LABEL, linespacing=1.3, zorder=6)
    # -- dimensions --------------------------------------------------------------------
    for yy in (Y0, YI, YB, Y1):
        _pl_ext(ax, [(X0 - 8, yy), (414, yy)])
    _pl_dim_v(ax, 430, Y0, YI, T, hs_t, outside=True, fs=FS)
    _pl_dim_v(ax, 430, YI, YB, _in8(w_int), fs=FS)
    _pl_dim_v(ax, 430, YB, Y1, T, hs_t, outside=True, fs=FS)
    yd = Y1 + 96
    for xx in (X0, XI, XM, XJ, X1):
        _pl_ext(ax, [(xx, Y1 + 8), (xx, yd + 16)])
    _pl_dim_h(ax, X0, XI, yd, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, XI, XM, yd, "2'-11⅜\"", fs=FS)
    _pl_dim_h(ax, XM, XJ, yd, "3'-5⅜\"", fs=FS)
    _pl_dim_h(ax, XJ, X1, yd, T, hs_t, outside=True, fs=FS)
    # -- H is a depth: a note on the box, not a plan dimension ---------------------------
    _hot(ax, 590, Y0 - 64, f"H = {H} (DEPTH)", hs_h, ha="left", va="top", fontsize=FS,
         fontweight="bold", color=_LABEL, zorder=6, path_effects=_pl_halo())
    _pl_leader(ax, (640, Y0 - 38), (640, Y0 - 1))
    return _to_png(fig)


def _plan_gt1() -> bytes | None:
    return _plan_gt("GT1", t_nom=6.0, mark_zones=False)


def _plan_gt2() -> bytes | None:
    # Same body as GT4 — both are the 3'-0" interior.
    return _plan_gt("GT2", t_nom=8.0, mark_zones=False)


def _plan_gt3() -> bytes | None:
    return _plan_gt("GT3", t_nom=6.0, mark_zones=False)


def _plan_gt4() -> bytes | None:
    return _plan_gt("GT4", t_nom=8.0, mark_zones=False)


def _sect_gt_aa() -> bytes | None:
    """Section A-A (D72D): the grate-seat detail shared by the GT types, the
    tandem bays either side of the W6x20 centre support, from the sheet's own
    linework (web/d72d_gt_sections_trace.GTAA; 2026-11-14, replacing the
    traced sectionaaGT.png). No steel is cut here, so no zones; the sheet
    carries no T or H on this detail, so they stay in the legend."""
    from web.d72d_gt_sections_trace import GTAA as TR
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 6.0))
    H = _in8(float(_LIVE_PARAMS.get("y_dim_ft", 6.5)) * 12.0)
    K = 10.0
    xs = [x for pts in TR["lines"] for x, _ in pts]; ys = [y for pts in TR["lines"] for _, y in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    fig, ax = _pl_setup((x1 - x0 + 30) * K, (y1 - y0 + 44) * K, "SECTION A-A — GT GRATE SEAT (D72D)")
    ax.set_xlim((x0 - 15) * K, (x1 + 15) * K); ax.set_ylim((y1 + 22) * K, (y0 - 22) * K)
    for pts in TR["lines"]:
        px = [p[0] for p in pts]; py = [p[1] for p in pts]
        _pl_ln(ax, [(x * K, y * K) for x, y in pts],
               _PL_LW if (max(px) - min(px) > 30 or max(py) - min(py) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, [(x * K, y * K) for x, y in pts], _PL_HID, ls=_PL_DASH)
    _pl_text(ax, (x0 + 2) * K, (y1 + 14) * K,
             [f"T = {_in8(t_in)}   H = {H}", "W6x20 centre support, tandem bays"], ha="left", fs=10)
    return _to_png(fig)


# ── GT1-GT4 box sections (D72D), PROVISIONAL 2026-11-08 ───────────────────
# D72D prints one reinforcement section per type, each cut ACROSS the curb:
# GT1 B-B, GT2 C-C, GT3 D-D, GT4 E-E. Drawn clean in inches from the sheet
# and the engine's own GT table (interior width, wall T, mat size/spacing),
# so the box, mat and wall steel cannot drift from the barlist. The curb,
# gutter apron, grate and W6x20 are SCHEMATIC (the sheet: "varies depending
# on curb type") and carry no dimension of their own.
#
# The cut crosses the curb, so the walls it cuts are the two LENGTH walls:
# their horizontals are HL (dots), the verticals VB (bar line + 1'-0" foot).
# The short mat BM1 (interior + 2T - 6") lies in the page, BM2 is end-on.
# Curb steel per type, as the sheet draws it and the engine writes it:
#   GT1  U over the curb top (CV, #5, legs A/B/G) + "#4 ADD" longitudinals (CL)
#   GT2  "#4 @ 6" L, 3'-0" down the wall and 1'-7" along the slope (CV)
#        + "#4 Tot 3 ADD" (CL)
#   GT3  "EXTEND WALL Reinf": the curb-side vertical runs H + 9" (CV) + CL dots
#   GT4  short L, 2'-0" tail (CV, Dane) + "#4 Tot 3 ADD" (CL). The sheet prints
#        "#4 @ 6" for this bar; the engine writes Dane's #5 (review doc item 5).
_GT_SECTION: dict[str, dict] = {
    "GT1": dict(cut="B-B", slab=8.0, curb="TYPE D SHOWN", grate=19.0, pipe="side"),
    "GT2": dict(cut="C-C", slab=10.0, curb="TYPE E SHOWN", grate=19.0, pipe="round"),
    "GT3": dict(cut="D-D", slab=8.0, curb="TYPE A SHOWN", grate=19.0, pipe="side"),
    "GT4": dict(cut="E-E", slab=10.0, curb="TYPE A SHOWN", grate=25.0, pipe="round"),
}
# ── Pipe openings as smooth curves (owner, 2026-11-18) ───────────────────────
# "each pipe inlet outlet lets just make it a simple circle ... instead of the
# edges these ones have". The sheets stroke a pipe opening as a polygon: an
# octagon, or solid upper / dashed lower halves of two concentric ones. Each
# such ring is fitted on its own vertices (which lie on the true curve) and
# redrawn as a smooth arc over the same angular run, so it keeps its size,
# place, solid / dashed split and whatever stretch or ride the page applies.
# A circle stays a circle; the one skewed opening (Junction E-E, where the
# lateral meets the wall at an angle) stays the oval the sheet draws, smooth.
# Only concrete linework with a 5+ vertex ring qualifies: steel, fillets,
# bends and callout bubbles (all too small, too coarse or in "bars") are left.

def _fit_ring(pts):
    """(cx, cy, a, b): the axis-aligned circle (a == b) or oval through a
    polygon's vertices, or None when they are not on one."""
    n = len(pts)
    if n < 4:
        return None
    mx = sum(p[0] for p in pts) / n; my = sum(p[1] for p in pts) / n
    u = [p[0] - mx for p in pts]; v = [p[1] - my for p in pts]
    suu = sum(a * a for a in u); svv = sum(b * b for b in v); suv = sum(a * b for a, b in zip(u, v))
    det = suu * svv - suv * suv
    if abs(det) > 1e-9:
        r1 = 0.5 * (sum(a ** 3 for a in u) + sum(a * b * b for a, b in zip(u, v)))
        r2 = 0.5 * (sum(b ** 3 for b in v) + sum(b * a * a for a, b in zip(u, v)))
        cx = (r1 * svv - r2 * suv) / det + mx
        cy = (r2 * suu - r1 * suv) / det + my
        rs = [math.hypot(p[0] - cx, p[1] - cy) for p in pts]
        r = sum(rs) / n
        if r > 0 and max(abs(x - r) for x in rs) < 0.012 * r:
            return (float(cx), float(cy), float(r), float(r))
    if n < 8:
        return None
    # axis-aligned oval: A x^2 + C y^2 + D x + E y = 1 about the vertices'
    # mean (centred, so the solve is well conditioned), least squares
    import numpy as _np
    M = _np.array([[x * x, y * y, x, y] for x, y in zip(u, v)], dtype=float)
    try:
        A, C, D, E = _np.linalg.lstsq(M, _np.ones(n), rcond=None)[0]
    except Exception:
        return None
    if abs(A) < 1e-12 or abs(C) < 1e-12:
        return None
    F = 1 + D * D / (4 * A) + E * E / (4 * C)
    if F / A <= 0 or F / C <= 0:
        return None
    cx, cy = mx - D / (2 * A), my - E / (2 * C)
    a, b = math.sqrt(F / A), math.sqrt(F / C)
    if max(abs(math.hypot((x - cx) / a, (y - cy) / b) - 1) for x, y in pts) > 0.03:
        return None
    return (float(cx), float(cy), float(a), float(b))


def _ring_sweep(pts, ring):
    cx, cy, a, b = ring
    t = [math.atan2((y - cy) / b, (x - cx) / a) for x, y in pts]
    s = 0.0
    for t0, t1 in zip(t, t[1:]):
        s += (t1 - t0 + math.pi) % (2 * math.pi) - math.pi
    return t[0], s


def _on_ring(pts, ring, tol=0.025):
    cx, cy, a, b = ring
    return all(abs(math.hypot((x - cx) / a, (y - cy) / b) - 1) < tol for x, y in pts)


def _pipe_rings(TR, keys=("lines", "hidden", "heavy")):
    """The pipe openings a trace draws: [(cx, cy, a, b), ...], one per ring
    size (an opening drawn as two concentric rings gives two)."""
    rings = []
    for k in keys:
        for p in TR.get(k, ()):
            if len(p) < 5:
                continue
            ring = _fit_ring(p)
            if ring is None:
                continue
            cx, cy, a, b = ring
            if not (5.0 <= min(a, b) and max(a, b) <= 30.0 and 0.6 <= b / a <= 1.67):
                continue
            seg = max(math.hypot(q[0] - p_[0], q[1] - p_[1]) for p_, q in zip(p, p[1:]))
            if seg < 0.25 * min(a, b):
                continue                      # finely sampled: already a smooth curve
            if abs(_ring_sweep(p, ring)[1]) < math.radians(150):
                continue
            if any(abs(cx - r[0]) < 0.8 and abs(cy - r[1]) < 0.8 and abs(a - r[2]) < 0.4
                   and abs(b - r[3]) < 0.4 for r in rings):
                continue
            if abs(a - b) < 0.04 * max(a, b):
                a = b = (a + b) / 2.0
            rings.append((cx, cy, a, b))
    return rings


def _round_pipes(TR, keys=("lines", "hidden", "heavy")):
    """A copy of the trace with every pipe-opening polygon redrawn as a
    smooth arc of its fitted ring (same start, same run, same direction)."""
    rings = _pipe_rings(TR, keys)
    if not rings:
        return TR
    out = dict(TR)
    for k in keys:
        if k not in TR:
            continue
        new = []
        for p in TR[k]:
            ring = next((r for r in rings if len(p) >= 3 and _on_ring(p, r)), None)
            if ring is None:
                new.append(p)
                continue
            cx, cy, a, b = ring
            t0, s = _ring_sweep(p, ring)
            n = max(12, int(math.ceil(abs(s) / math.radians(3.0))))
            new.append([(round(cx + a * math.cos(t0 + s * i / n), 3),
                         round(cy + b * math.sin(t0 + s * i / n), 3)) for i in range(n + 1)])
        out[k] = new
    return out


def _ring_lower_half(ring, n=24):
    """The lower half of a ring, left to right through its bottom (y down):
    the edge a white mask under a solid pipe bottom follows."""
    cx, cy, a, b = ring
    return [(cx - a * math.cos(math.pi * i / n), cy + b * math.sin(math.pi * i / n)) for i in range(n + 1)]


def _round_drawn_bends(fig) -> None:
    """Every sheet replay's bar bends as arcs, rounded where the page drew
    them (Dane, 2026-11-18; owner: "do the rest"). Done on the placed bars,
    not on the trace: a page stretches its sheet piecewise, so a bend whose
    two ends move apart is no longer a symmetric chord and stays as drawn,
    and a drawer that sorts paths by their point count sees the trace as
    traced. Pages that are not sheet replays (``_cn_bend_k`` None or unset)
    are left alone."""
    k = getattr(fig, "_cn_bend_k", None)
    if not k:
        return
    rebar = matplotlib.colors.to_hex(_REBAR)
    for ax in fig.axes:
        lines = [l for l in ax.lines
                 if matplotlib.colors.to_hex(l.get_color()) == rebar
                 and str(l.get_linestyle()) in ("-", "solid") and len(l.get_xydata()) >= 2]
        if not lines:
            continue
        bars = [[(float(x), float(y)) for x, y in l.get_xydata()] for l in lines]
        out = _round_bends({"bars": bars}, max_chord=4.5 * k)
        if out["bars"] is bars:
            continue
        for l, p0, p1 in zip(lines, bars, out["bars"]):
            if len(p1) != len(p0):
                l.set_data([q[0] for q in p1], [q[1] for q in p1])


def _round_bends(TR, key="bars", max_chord=4.5):
    """A copy of the trace with every bar bend drawn as the sheet draws it.

    The sheets draw a bend as a small arc between its two legs. The traces
    hold only that arc's two ends, so a replay drew the chord: a 45-degree
    cut at every corner (Dane, 2026-11-18: "hexagon-shaped bends"). A chord
    is told from real steel by what the sheet does at a bend: it is short
    (``max_chord`` sheet points), shorter than the leg on each side, and
    turns off one leg by the angle it turns onto the next, so one circle
    touches both legs at its two ends. That circle's arc replaces it.

    Both ends stay where they are. The legs are the path's own neighbours,
    or the ends of the other strokes the bend joins (D72B H-H draws leg,
    bend, leg as three strokes). Anything else is left exactly as traced: a
    long sloped leg, a lopsided crank, a square corner, the straight side
    between two bends, a many-sided ring."""
    bars = TR.get(key) or ()
    ends = []                                 # (stroke, its end point, the next point in)
    for k, p in enumerate(bars):
        if len(p) >= 2:
            ends += [(k, p[0], p[1]), (k, p[-1], p[-2])]

    def joined(pt, own):
        return [far for k, end, far in ends
                if k != own and abs(end[0] - pt[0]) <= 0.05 and abs(end[1] - pt[1]) <= 0.05]

    def arc(a, b, far_a, far_b):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        la = math.hypot(a[0] - far_a[0], a[1] - far_a[1])
        lb = math.hypot(far_b[0] - b[0], far_b[1] - b[1])
        if not (0 < L <= max_chord and L < 0.95 * min(la, lb)):
            return None
        ux, uy = (a[0] - far_a[0]) / la, (a[1] - far_a[1]) / la       # along the first leg, into the bend
        vx, vy = (far_b[0] - b[0]) / lb, (far_b[1] - b[1]) / lb       # along the second leg, out of it
        cx, cy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        t1 = math.atan2(ux * cy - uy * cx, ux * cx + uy * cy)         # the turn off the first leg
        t2 = math.atan2(cx * vy - cy * vx, cx * vx + cy * vy)         # the turn onto the second
        if (t1 * t2 <= 0 or abs(t1 - t2) > math.radians(6)
                or not math.radians(20) <= abs(t1) <= math.radians(80)):
            return None
        r = L / (2 * math.sin(abs(t1)))
        s = 1.0 if t1 > 0 else -1.0
        ox, oy = a[0] - s * uy * r, a[1] + s * ux * r                 # centre, on the bend's side of the leg
        a0 = math.atan2(a[1] - oy, a[0] - ox)
        n = max(8, int(math.ceil(abs(2 * t1) / math.radians(7.5))))
        return [(round(ox + r * math.cos(a0 + 2 * t1 * i / n), 3),
                 round(oy + r * math.sin(a0 + 2 * t1 * i / n), 3)) for i in range(1, n)]

    new, found = [], False
    for k, p in enumerate(bars):
        out = list(p[:1])
        for i in range(len(p) - 1):
            a, b = p[i], p[i + 1]
            before = [p[i - 1]] if i > 0 else joined(a, k)
            after = [p[i + 2]] if i + 2 < len(p) else joined(b, k)
            mid = next((m for m in (arc(a, b, x, y) for x in before for y in after) if m), None)
            if mid:
                out += mid
                found = True
            out.append(b)
        new.append(out)
    if not found:
        return TR
    res = dict(TR)
    res[key] = new
    return res


# Per-cut geometry read off the D72D sheet (web/d72d_gt_sections_trace.py),
# PDF points. x = the four wall faces; y = (grate-side wall top, slab top,
# slab bottom); ylt = curb-side wall top; rw = where the outlet opening starts
# in the grate-side wall (GT1/GT3; None = pipe through the floor); band = a
# clean wall run for the H stretch; bars = the two wall bar lines; dots =
# (curb-side column x, first y, grate-side column x, first y, lower pitch);
# mat = (bar y, dot y); h_ext = the H / slab dimension column; out = the
# 6" Max column; curb = (curb_bar anchor, curb_long dot) on the sheet's own
# curb steel.
_GT_SHEET: dict[str, dict] = {
    "GT1": dict(trace="GT1BB", x=(279.54, 287.98, 321.72, 330.15), y=(201.76, 277.24, 288.49),
                ylt=197.07, rw=249.54, band=243.0, bars=(283.87, 325.06),
                dots=(282.79, 203.97, 326.14, 203.97, 11.01), mat=(282.94, 281.86),
                h_ext=365.04, out=(353.6, 251.82, 272.29, '6" MAX'), dim_y=308.64,
                curb=(("hline", 288.6, 201.39, "above"), (284.93, 202.58))),
    "GT2": dict(trace="GT2CC", x=(269.87, 278.30, 328.91, 337.34), y=(382.38, 457.15, 471.20),
                ylt=388.70, rw=None, band=419.0, bars=(274.18, 333.03),
                dots=(273.11, 402.19, 334.10, 385.75, 8.69), mat=(464.25, 463.17),
                h_ext=369.96, out=(354.96, 431.77, 452.93, '6" MAX'), dim_y=491.35,
                curb=(("vline", 272.04, 405.0, "left"), (286.17, 390.94))),
    "GT3": dict(trace="GT3DD", x=(439.64, 448.07, 481.81, 490.24), y=(201.62, 277.10, 288.34),
                ylt=196.90, rw=249.39, band=243.0, bars=(443.95, 485.15),
                dots=(442.83, 208.45, 486.23, 203.83, 11.01), mat=(282.79, 281.71),
                h_ext=525.13, out=(513.69, 250.34, 272.14, '6" MAX'), dim_y=308.49,
                curb=(("vline", 442.3, 203.9, "left"), (439.79, 200.29))),
    "GT4": dict(trace="GT4EE", x=(441.62, 450.06, 500.66, 509.10), y=(384.05, 454.81, 468.87),
                ylt=386.37, rw=None, band=417.0, bars=(445.93, 504.78),
                dots=(444.86, 399.86, 505.86, 392.00, 8.69), mat=(461.91, 460.84),
                h_ext=541.72, out=(524.48, 431.51, 450.59, '6" MAX'), dim_y=489.02,
                curb=(("vline", 443.8, 399.0, "left"), (455.15, 388.74))),
}


def _gt_box_section_png(kind: str, *, t_in: float, h_in: float,
                        zones: bool = True, top: bool = False,
                        h_field: str = "y_dim_ft", interior: str | None = None) -> bytes:
    """GT1 B-B / GT2 C-C / GT3 D-D / GT4 E-E from the D72D sheet's own
    linework (2026-11-14, replacing the engine-drawn provisional sections).
    T moves the wall faces, H opens a band in the wall run (bars stretch
    point by point; the GT1/GT3 outlet stub and the GT2/GT4 pipe ride with
    the floor), end-on wall bars re-spaced at 6" over the top 2'-0" and the
    sheet's lower pitch below. The six tag anchors keep the 2026-11-08
    reading: wall steel on the grate-side wall, the mat on its run and an
    end-on dot, the curb bar and the "ADD" longitudinals on the curb.

    ``top``: a GT Inlet Top -- the same cut stopped at the top of the
    existing box with a break line (D72D draws no separate top), no slab, mat
    or floor tags, no outlet stub or pipe; H from ``h_field`` runs open-ended
    past the break. The drawn wall never goes under the sheet's clean wall
    run below the curb (a shorter top is printed, not drawn)."""
    from web import d72d_gt_sections_trace as _tr
    from vistadetail.engine.rules.gt_inlet_rules import _GT_CFG
    G = _GT_SHEET[kind]; TR = _round_pipes(getattr(_tr, G["trace"])); sc = _GT_SECTION[kind]
    W_in = float(_GT_CFG[kind]["w_int"])
    XLO, XLI, XRI, XRO = G["x"]; Y_TOP, Y_SLAB, Y_BOT = G["y"]; YLT = G["ylt"]
    S_PT = (XRI - XLI) / W_in
    H_SHEET = (Y_SLAB - Y_TOP) / S_PT
    dT = (float(t_in) - 6.0) * S_PT
    h_draw = max(float(h_in), 24.0, (G["band"] - Y_TOP) / S_PT + 1.0) if top else float(h_in)
    dH = (h_draw - H_SHEET) * S_PT
    Y_BAND = G["band"]; rw = None if top else G["rw"]
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y > Y_BAND: y += dH
        return (x * K, y * K)
    def is_stub(pts):
        if rw is None: return False
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs) > XRO - 0.3 and max(xs) > XRO + 0.3 and Y_TOP + 30 < min(ys) and max(ys) < Y_SLAB + 1
    def PP(pts):
        if is_stub(pts):
            return [((x + dT) * K, (y + dH) * K) for x, y in pts]
        return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dT, min(YLT, Y_TOP) - 6.0, Y_BOT + dH
    fig, ax = _pl_setup((x1 - x0 + 96) * K, (y1 - y0 + 60) * K,
                        f"SECTION {sc['cut']} — TYPE {kind}{' TOP' if top else ''} (D72D)")
    ax.set_xlim((x0 - 46) * K, (x1 + 50) * K); ax.set_ylim((y1 + 30) * K, (y0 - 30) * K)
    # concrete
    _pl_fill(ax, [P(XLO, YLT), P(XLI, YLT), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, Y_BOT), P(XLO, Y_BOT)])
    _pl_fill(ax, [P(XRI, Y_SLAB), P(XRO, Y_SLAB), P(XRO, Y_BOT), P(XRI, Y_BOT)])
    if rw is None:
        _pl_fill(ax, [P(XRI, Y_TOP), P(XRO, Y_TOP), P(XRO, Y_SLAB), P(XRI, Y_SLAB)])
        if top and G["rw"] is not None:
            # the faces the outlet opening interrupted on the sheet
            _pl_ln(ax, [P(XRO, G["rw"]), P(XRO, Y_SLAB)], _PL_LW)
            _pl_ln(ax, [P(XRI, G["rw"]), P(XRI, Y_SLAB)], _PL_LW)
    else:
        _pl_fill(ax, [P(XRI, Y_TOP), P(XRO, Y_TOP), P(XRO, rw), P(XRI, rw)])
    def is_stub0(pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs) > XRO - 0.3 and max(xs) > XRO + 0.3 and Y_TOP + 30 < min(ys) and max(ys) < Y_SLAB + 1
    def below_box(pts):
        # outlet stub and opening edges, floor benching, the pipe: the box below
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return (is_stub0(pts)
                or (min(ys) > Y_BAND - 2.0 and min(xs) > XLI - 0.5 and max(xs) < XRI + 0.5)
                or (min(xs) > XRI - 0.5 and G["rw"] is not None and min(ys) > G["rw"] - 3.0))
    def glyph(pts):
        # lettering the word mask missed: short strokes clear of the box
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        small = max(xs) - min(xs) < 12 and max(ys) - min(ys) < 12
        return small and (max(xs) < XLO - 2.0 or min(xs) > XRO + (12.0 if rw else 2.5)
                          or max(ys) < min(YLT, Y_TOP) - 0.5)
    for pts in TR["lines"]:
        if glyph(pts) or (top and below_box(pts)):
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if is_stub(pts):
            _pl_ln(ax, PP(pts), _PL_LW, z=3.5); continue
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 30 or max(ys) - min(ys) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        if not glyph(pts) and not (top and below_box(pts)):
            _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    def dots(pts):
        ax.scatter([q[0] for q in pts], [q[1] for q in pts], s=24, color=_REBAR,
                   edgecolors="white", linewidths=0.5, zorder=6)
    for pts in TR["bars"]:
        if len(pts) >= 7 and max(p[0] for p in pts) - min(p[0] for p in pts) > 15:
            continue                       # the sheet's detail bubble, not steel
        if glyph(pts):
            continue                       # a thick arrowhead / letter stroke off the box
        xs_b = [p[0] for p in pts]
        if top and min(p[1] for p in pts) > Y_SLAB - 3.0:
            continue                       # the mat and its end hooks: the box below
        if top and min(xs_b) > XRI - 0.5 and max(xs_b) - min(xs_b) < 0.5 and G["rw"] is not None:
            # the right wall's vertical stops at the outlet opening on the
            # sheet; a top has no opening, so it runs to the existing box
            pts = [(xs_b[0], min(p[1] for p in pts)), (xs_b[0], Y_SLAB)]
        ax.plot([P(x, y)[0] for x, y in pts], [P(x, y)[1] for x, y in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    xl_d, yl_d, xr_d, yr_d, pitch_low = G["dots"]
    def wall_dots(x_sheet, y_first, y_end):
        # 6" over the top 2'-0", the sheet's lower pitch below, run straight
        # down the DRAWN wall to y_end (the column is re-spaced, so the H
        # stretch never opens a gap between two dots)
        ys, y = [], y_first
        while y < y_end:
            ys.append(y)
            y += 6.0 * S_PT if y < y_first + 24.0 * S_PT - 0.1 else pitch_low
        dots([(P(x_sheet, 0)[0], yy * K) for yy in ys])
        return ys
    left = wall_dots(xl_d, yl_d, Y_SLAB + dH - 1.5)
    right = wall_dots(xr_d, yr_d, (rw if rw is not None else Y_SLAB) + dH - 1.0)
    extra = [(x, y) for x, y in TR["dots"] if abs(x - xl_d) > 0.8 and abs(x - xr_d) > 0.8 and y < G["mat"][1] - 2.0]
    dots([P(x, y) for x, y in extra])
    mat = sorted(x for x, y in TR["dots"] if abs(y - G["mat"][1]) < 0.5)
    if not top:
        dots([P(x, G["mat"][1]) for x in mat])
    # -- anchors (the right wall carries the wall tags, as reviewed) ----------------
    if zones:
        xr = P(xr_d, 0)[0]; rb = P(G["bars"][1], 0)[0]
        zone(ax, "wall_horiz", xr, right[min(3, len(right) - 1)] * K, kind="dot", approach="right")
        k = max(1, len(right) // 2)
        zone(ax, "wall_vert", rb, (right[k - 1] + right[k]) / 2 * K, kind="vline", approach="right")
        if not top:
            c = len(mat) // 2
            zone(ax, "floor_across", *P((mat[c - 1] + mat[c]) / 2, G["mat"][0]), kind="hline", approach="below")
            zone(ax, "floor", *P(mat[min(c + 1, len(mat) - 1)], G["mat"][1]), kind="dot", approach="below")
        (ck, cx, cy, capp), (lx, ly) = G["curb"]
        zone(ax, "curb_bar", *P(cx, cy), kind=ck, approach=capp)
        zone(ax, "curb_long", *P(lx, ly), kind="dot", approach="left")
    # -- dimensions at the sheet's own positions ------------------------------------------
    FS = 11.0
    T = _in8(float(t_in))
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    Xp = lambda x: P(x, 0)[0]; Yv = lambda y: P(0, y)[1]
    if top:
        _section_top_crop(ax, y_cut=Yv(Y_SLAB), x0=Xp(XLO), x1=Xp(XRO),
                          zig_x=(Xp((XLO + XLI) / 2), Xp((XRI + XRO) / 2)), K=K)
    yd = G["dim_y"] + dH
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(Xp(x), (y1 + 1.5) * K), (Xp(x), (yd + 2.0) * K)])
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), yd * K, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), yd * K, interior or _in8(W_in), fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), yd * K, T, hs_t, outside=True, fs=FS)
    xh_s = G["h_ext"]
    for y in ((Y_TOP, Y_SLAB) if top else (Y_TOP, Y_SLAB, Y_BOT)): _pl_ext(ax, [P(XRO + 1.5, y), P(xh_s + 4.0, y)])
    xh = Xp(xh_s)
    h_spot = _hs(h_field, label="H", value=_fmt_dim_value(h_field, float(h_in) / 12.0))
    if top:
        _pl_dim_v_open(ax, xh, Yv(Y_TOP), Yv(Y_SLAB), f"H = {fmt_inches(float(h_in))}", h_spot, fs=FS)
    else:
        _pl_dim_v(ax, xh, Yv(Y_TOP), Yv(Y_SLAB), f"H = {fmt_inches(float(h_in))}", h_spot, side=1, fs=FS)
        _pl_dim_v(ax, xh, Yv(Y_SLAB), Yv(Y_BOT), _in8(sc["slab"]), outside=True, side=1, fs=FS)
        xo, ya, yb2, txt = G["out"]
        _pl_ext(ax, [P(XRO + 1.5, ya), P(xo + 3.0, ya)]); _pl_ext(ax, [P(XRO + 1.5, yb2), P(xo + 3.0, yb2)])
        _pl_dim_v(ax, Xp(xo), Yv(ya), Yv(yb2), txt, side=-1, fs=9.5)
    note = ["TOP OF", "EXISTING BOX"] if top else ["OPTIONAL", "CONST JT"]
    _pl_text(ax, Xp(XLO) - 60, Yv(Y_SLAB) + 30, note, ha="right", fs=10)
    _pl_leader(ax, (Xp(XLO) - 54, Yv(Y_SLAB) + 42), (Xp(XLO) - 40, Yv(Y_SLAB) + 42), (Xp(XLO) - 2, Yv(Y_SLAB) + 3))
    return _to_png(fig)


def _gt_top_section(kind: str):
    """A GT Inlet Top's section: the whole unit's cut stopped at the box."""
    def run() -> bytes | None:
        from vistadetail.engine.rules.gt_inlet_rules import _GT_CFG
        try:
            t_in = max(float(_GT_CFG[kind]["t_nom"]),
                       float(_LIVE_PARAMS.get("wall_thick_in", _GT_CFG[kind]["t_nom"])))
            h_in = float(_LIVE_PARAMS.get("wall_height_ft", 2.0)) * 12.0
        except (TypeError, ValueError):
            return None
        return _gt_box_section_png(kind, t_in=t_in, h_in=h_in, top=True,
                                   h_field="wall_height_ft", interior=_top_interior() or None)
    run.__name__ = f"_sect_{kind.lower()}_top_box"
    return run


def _gt_section(kind: str):
    def run() -> bytes | None:
        from vistadetail.engine.rules.gt_inlet_rules import _GT_CFG
        try:
            t_in = max(float(_GT_CFG[kind]["t_nom"]),
                       float(_LIVE_PARAMS.get("wall_thick_in", _GT_CFG[kind]["t_nom"])))
            h_in = float(_LIVE_PARAMS.get("y_dim_ft", 6.5)) * 12.0
        except (TypeError, ValueError):
            return None
        return _gt_box_section_png(kind, t_in=t_in, h_in=h_in)
    run.__name__ = f"_sect_{kind.lower()}_box"
    return run


# ── GO / GDO (D72E) — Waldo's traces of the sheet's plan and section ──────
# Both plans read the same way as the sheet: the grate-direction interior
# (2'-11 3/8", the same Type 24 bay on both) stacks T / L / T down the right,
# and the width (2'-8" GO, 4'-9" GDO) runs T / W / T along the bottom. The
# interior comes from the engine's own table so the label can never drift
# from the barlist.

def _go_dims(unit: str):
    """(T string, T inches, W interior inches, L interior inches, H string)."""
    try:
        from vistadetail.engine.rules.go_inlet_rules import _GO_CFG, _GO_L_INT
        cfg = _GO_CFG[unit]
        w_int, t_nom, l_int = cfg["w_int"], cfg["t_nom"], _GO_L_INT
    except Exception:
        w_int, t_nom, l_int = (32.0 if unit == "GO" else 57.0), 6.0, 35.375
    t_in = max(t_nom, float(_LIVE_PARAMS.get("wall_thick_in", t_nom)))
    H = _in8(float(_LIVE_PARAMS.get("y_dim_ft", 6.5)) * 12.0)
    return _in8(t_in), t_in, w_int, l_int, H


def _plan_go_sheet(unit: str) -> bytes | None:
    """D72E PLAN, TYPE GO / GDO, drawn from the Caltrans sheet's own linework
    (web/d72e_plan_go_trace.py; plan-view trial 2026-11-13, replacing the
    label overlays on goinlet.png / gdo.png). Live: T moves the wall faces;
    the interior is the engine's fixed W x 2'-11 3/8"; H is a note. The
    sheet's four feature names ride on straight leaders without their
    "Typ" / "when used with curb" tails; no legend. No steel, no zones
    (view_policy: D72E plan, no steel drawn)."""
    from web.d72e_plan_go_trace import PLANS
    TR = PLANS[unit]
    T, t_in, w_int, l_int, H = _go_dims(unit)
    XLO, XLI, XRI, XRO = TR["x"]; YTO, YTI, YBI, YBO = TR["y"]
    S_PT = (XRI - XLI) / w_int
    dT = (t_in - 6.0) * S_PT
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y < YTI - 0.05: y -= dT
        elif y > YBI + 0.05: y += dT
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dT, YTO - dT, YBO + dT
    fig, ax = _pl_setup((x1 - x0 + 110) * K, (y1 - y0 + 58) * K, f"STANDARD PLAN — TYPE {unit} (D72E)")
    ax.set_xlim((x0 - 62) * K, (x1 + 48) * K); ax.set_ylim((y1 + 30) * K, (y0 - 28) * K)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    _pl_fill(ax, [P(XLO, YTO), P(XRO, YTO), P(XRO, YBO), P(XLO, YBO)])
    _pl_fill(ax, [P(XLI, YTI), P(XRI, YTI), P(XRI, YBI), P(XLI, YBI)], color="white", z=1.5)
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 40 or max(ys) - min(ys) > 50) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    ax.text(*P(XLI + 25.7, 152.0), "GRATE\nTYPE 24", ha="center", va="center", fontsize=_PL_FS,
            color=_LABEL, linespacing=1.3, zorder=6)
    # Zone names the GO/GDO rows fall back to ("*") are registered here as the
    # overlay did, so every mapped name exists on some view; view_policy still
    # zeroes the plan (no steel drawn), so none of them ever carries a tag.
    xm, ym = (XLI + XRI) / 2, (YTI + YBI) / 2
    for name, (zx, zy) in (("wall_top", (xm, (YTO + YTI) / 2)), ("wall_bottom", (xm, (YBI + YBO) / 2)),
                           ("wall_right", ((XRI + XRO) / 2, ym)), ("wall_left", ((XLO + XLI) / 2, ym)),
                           ("wall_perimeter", ((XRI + XRO) / 2, (YTO + YTI) / 2)), ("floor", (xm - 12.0, ym + 8.0))):
        zone(ax, name, *P(zx, zy))
    yc = P(0, 151.0)[1]
    for cx, sx in ((x0 - 13.0, x0), (x1 + 13.0, x1)):
        _pl_marker(ax, cx * K, yc, TR["letter"], [(cx * K, yc), (sx * K, yc)], "u")
    # -- the sheet's feature names, on straight leaders to the sheet's own tips --
    for text, (tx, ty), side in TR["notes"]:
        tip = P(tx, ty)
        if side == "left-top":
            at = ((x0 - 8.0) * K, (y0 - 14.0) * K); _pl_text(ax, at[0] - 15, at[1] - 10, [text], ha="right", fs=9.5)
        elif side == "top":
            at = (P(tx, 0)[0] + 60, (y0 - 14.0) * K); _pl_text(ax, at[0] + 10, at[1] - 10, [text], fs=9.5)
        elif side == "left":
            at = ((x0 - 8.0) * K, tip[1] - 60); _pl_text(ax, at[0] - 15, at[1] - 10, [text], ha="right", fs=9.5)
        else:
            at = ((x0 - 8.0) * K, (y1 + 10.0) * K); _pl_text(ax, at[0] - 15, at[1] - 10, [text], ha="right", fs=9.5)
        _pl_leader(ax, at, tip)
    FS = 10.0
    for y in (YTO, YTI, YBI, YBO): _pl_ext(ax, [P(x1 + 1.5, y), P(x1 + 38.0, y)])
    xd = (x1 + 36.0) * K
    _pl_dim_v(ax, xd, P(0, YTO)[1], P(0, YTI)[1], f"T = {T}", hs_t, outside=True, side=-1, fs=FS)
    _pl_dim_v(ax, xd, P(0, YTI)[1], P(0, YBI)[1], _in8(l_int), side=-1, fs=FS)
    _pl_dim_v(ax, xd, P(0, YBI)[1], P(0, YBO)[1], f"T = {T}", hs_t, outside=True, side=-1, fs=FS)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(P(x, 0)[0], (y1 + 16.0) * K), (P(x, 0)[0], (y1 + 26.0) * K)])
    yd = (y1 + 24.0) * K
    _pl_dim_h(ax, P(XLO, 0)[0], P(XLI, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, P(XLI, 0)[0], P(XRI, 0)[0], yd, _in8(w_int), fs=FS)
    _pl_dim_h(ax, P(XRI, 0)[0], P(XRO, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _hot(ax, (x1 + 2.0) * K, (y0 - 20.0) * K, f"H = {H} (DEPTH)", _hs("y_dim_ft", label="H (depth)"),
         ha="right", va="top", fontsize=FS, fontweight="bold", color=_LABEL, zorder=6, path_effects=_pl_halo())
    _pl_leader(ax, ((x1 - 4.0) * K, (y0 - 15.5) * K), ((x1 - 4.0) * K, (y0 - 0.2) * K))
    return _to_png(fig)


def _plan_go() -> bytes | None:
    return _plan_go_sheet("GO")


def _plan_gdo() -> bytes | None:
    return _plan_go_sheet("GDO")


def _sect_go_gdo(fname: str, unit: str, cut: str, *, bx, by: float, hx: float,
                 h_top: float, h_fl: float, h_bot: float, batter, slot_b,
                 var, six=None, zn=()) -> bytes | None:
    """Section through the inlet (D72E A-A on the GO, B-B on the GDO): H grate
    to flowline, the 10" floor under it, T / W / T across the bottom. The
    curb batter and its "a"/"b" width come off Table A by curb type, which is
    not an input, so those two slots are named rather than valued."""
    T, t_in, w_int, l_int, H = _go_dims(unit)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    RX = 1.0 + _PLAN_PADR * 0.10
    labels = [
        ((bx[0] + bx[1]) / 2, by, T, _FS_T, 0, hs_t),
        ((bx[1] + bx[2]) / 2, by, _in8(w_int), _FS_DIM, 0),
        ((bx[2] + bx[3]) / 2, by, T, _FS_T, 0, hs_t),
        (RX, (h_top + h_fl) / 2, f"H = {H}", _FS_DIM, 0,
         _hs("y_dim_ft", label="H (grate to flowline)")),
        (RX, (h_fl + h_bot) / 2, "10\"", _FS_T, 0),
        (batter[0], batter[1], "Batter", _FS_T * 0.85, 0),
        (slot_b[0], slot_b[1], '"a"' if unit == "GDO" else '"b"', _FS_T, 0),
        (var[0], var[1], "Var", _FS_T * 0.85, 0),
    ]
    if six:
        labels.append((six[0], six[1], "6\" Max", _FS_T, 0))
    return _plan_overlay_png(
        fname, f"SECTION {cut} — TYPE {unit} (D72E)", labels, zones=list(zn),
        padl=0.03, padr=_PLAN_PADR, fs_scale="auto",
        legend=[f"walls {T}", "batter and curb opening per Table A"])


# ── D72A OS INLET: SECTION A-A (parametric box section) ─────────────────────
# Drawn from the Caltrans D72A "SECTION A-A" itself (2025 book, sheet page
# 228), not from a traced base and not from the GO/GDO sheet: the cut runs
# across the 3'-0" interior, T walls each side, a 10" minimum slab, the top of
# box 4" above where H starts, the 1/4" checkered-plate cover and frame over
# a 2'-10" opening, the face angle on the curb side, the curb opening (7" max
# below gutter grade) and the outlet through the curb-side wall (6" max), the
# 4:1 / 1:1 benching. Steel drawn as the sheet draws it: one vertical bar
# line per wall with its 1'-0" foot into the slab, the wall horizontals end-on
# as dots (@6 in the top 2'-0", @8 below), the bottom mat as its in-page line
# with the end-on bars as dots. The frame, the cover, the pipe, the benching
# and the dimensions are geometry, not anchors. Parametric in T and H so the
# OL Section D-D box (identical at T=6") can reuse it later; no OL
# registration here.
#
# Height chain as printed on the sheet: slab 10" min; H from top of slab to
# gutter grade; top of box 4" above that; the curb-side wall stops 7" max
# below gutter grade at the curb opening. The engine's cage height
# (H + 4" + 10") is the same chain; this view draws it, it does not decide it
# (see docs/os_inlet_dane_review.md).
_OS_W_INT_IN = 36.0          # 3'-0" interior across the cut
_OS_COVER_OPEN_IN = 34.0     # 2'-10" clear between the frame lips
_OS_RIM_IN = 4.0             # top of box above gutter grade (where H starts)
_OS_SLAB_MIN_IN = 10.0       # "10" Min SLAB THICKNESS"
_OS_CURB_OPEN_IN = 7.0       # "7" Max" curb opening below gutter grade
_OS_OUTLET_IN = 6.0          # "6" Max" outlet drop at the curb-side wall
_OS_CLEAR_IN = 2.0           # wall / top cover to the bar line
_OS_MAT_CLEAR_IN = 3.0       # bottom slab interior clear to the mat
_OS_TOP_ZONE_IN = 24.0       # "#5 U @ 6 ALL AROUND TOP 2'-0" Min"


def _os_box_section_png(*, title: str, t_in: float, h_in: float,
                        top_sp_in: float = 6.0, below_sp_in: float = 8.0,
                        mat_sp_in: float = 6.0, h_field: str = "y_dim_ft",
                        h_ft: float | None = None, zones: bool = True,
                        top: bool = False, interior: str = "3'-0\"") -> bytes:
    """D72A Section A-A, drawn from the Caltrans sheet's own linework
    (web/d72a_section_aa_trace.py, extracted from the 2025 plan PDF on
    2026-11-13 after the owner rejected a restyle of the hand-drawn version).

    The sheet is replayed in its own coordinates (PDF points, y down):
    the concrete, cover frame, face angle, benching, outlet stub, break
    lines and the four reinforcement paths are the sheet's, point for
    point. Two things are live: T moves each wall's outer face (and
    everything outboard of it) by T - 6", and H opens a band in the wall
    run below the top 2'-0" zone by H - the sheet's H. End-on bars are
    re-spaced from the spacings (top_sp / below_sp / mat_sp), and every
    dimension is re-set from the sheet's own dimension-line positions.
    The sheet's notes are not printed except the three the drawing needs
    to read (cover and frame, face angle, optional const jt) and the 4:1 /
    1:1 slopes; bar names come from the tags.

    ``top``: the OS Inlet Top -- the same cut, stopped at the top of the
    existing box with a break line (D72A draws no separate top: the top is
    the upper band of this section). Slab, mat, floor tags and the slab
    dimensions are not drawn; H is the top's own height, open-ended past the
    break. The drawn wall never goes under the plan's 2'-0" band (a shorter
    top is printed, not drawn: the wall art below the band would fold)."""
    from web import d72a_section_aa_trace as TR
    S_PT = 38.0 / 36.0                        # sheet points per inch (3'-0" = 37.95 pt)
    T_SHEET, H_SHEET = 6.0, (313.29 - 264.12) / S_PT
    h_draw = max(float(h_in), 24.0) if top else float(h_in)
    dT = (float(t_in) - T_SHEET) * S_PT       # extra wall, each side
    dH = (h_draw - H_SHEET) * S_PT            # extra height, opened at the band
    Y_BAND = 288.0                            # a clean run on both walls (between dots)
    X_LI, X_RI = 96.28, 134.23                # the sheet's inner faces
    K = 8.0                                   # canvas units per sheet point

    def P(x, y):
        if x < X_LI - 0.05: x -= dT
        elif x > X_RI + 0.05: x += dT
        if y > Y_BAND: y += dH
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]

    x_lo, x_ro = 89.95 - dT, 140.56 + dT
    y_top, y_grade, y_rwall, y_slab, y_bot = 259.9, 264.12, 270.48, 313.29 + dH, 323.84 + dH
    fig, ax = _pl_setup(1100, (y_bot + 24 - 232) * K, title)
    fig._cn_bend_k = K
    ax.set_xlim((x_lo - 30) * K, (x_ro + 50) * K); ax.set_ylim((y_bot + 24) * K, 232 * K)

    # -- concrete tint under the sheet's outline --------------------------------
    _pl_fill(ax, [P(89.95, 259.9), P(96.28, 259.9), P(96.28, 313.29), P(140.56, 313.29),
                  P(140.56, 323.84), P(89.95, 323.84)])
    _pl_fill(ax, [P(134.23, 274.79), P(140.56, 274.79), P(140.56, 290.47), P(134.23, 290.47)])
    _pl_fill(ax, [P(132.12, 264.89), P(140.56, 264.89), P(140.56, 274.79), P(134.23, 274.79),
                  P(134.23, 276.02), P(132.12, 274.79)])
    if top:
        # a top has no outlet: the right wall is solid below the curb
        _pl_fill(ax, [P(134.23, 290.47), P(140.56, 290.47), P(140.56, 313.29), P(134.23, 313.29)])
        _pl_ln(ax, [P(140.56, 274.79), P(140.56, 313.29)], _PL_LW)
        _pl_ln(ax, [P(134.23, 276.02), P(134.23, 313.29)], _PL_LW)
    # -- the sheet's linework -------------------------------------------------------
    for pts in TR.LINES:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if top and ((min(xs) > X_RI - 0.3 and min(ys) > 290.0)
                    or (min(ys) > Y_BAND - 2.0 and min(xs) > X_LI - 0.5 and max(xs) < X_RI + 0.5)):
            continue                          # outlet pipe and stub, floor benching: the box below
        long = max(xs) - min(xs) > 20 or max(ys) - min(ys) > 20
        _pl_ln(ax, PP(pts), _PL_LW if long else _PL_MED)
    # -- reinforcement: the sheet's bar paths, end-on bars re-spaced ----------------
    def bar(pts):
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    for pts in TR.BARS:
        xs = [p[0] for p in pts]
        if top and min(xs) > X_RI - 0.3 and max(xs) - min(xs) < 0.5:
            # the right wall's vertical stops at the outlet opening on the
            # sheet; a top has no opening, so it runs to the existing box
            pts = [(xs[0], min(p[1] for p in pts)), (xs[0], 313.29)]
        bar(PP(pts))
    def dots(pts):
        ax.scatter([q[0] for q in pts], [q[1] for q in pts], s=26, color=_REBAR,
                   edgecolors="white", linewidths=0.5, zorder=6)
    def wall_dots(x, y0, y_end):
        # y runs in FINAL sheet coords (the band already opened), so only x
        # goes through P; the right wall stops where the outlet stub starts
        ys, y = [], y0
        while y < y0 + 24.0 * S_PT - 0.1:
            ys.append(y); y += top_sp_in * S_PT
        while y < y_end:
            ys.append(y); y += below_sp_in * S_PT
        dots([(P(x, 0)[0], yy * K) for yy in ys])
        return ys
    left = wall_dots(92.38, 261.5, 313.29 + dH - 1.5)
    wall_dots(137.73, 275.09, 290.47 + dH - 1.0)
    xm, mat = 93.88, []
    while xm <= 136.1:
        mat.append(xm); xm += mat_sp_in * S_PT
    if not top:
        dots([P(x, 317.81) for x in mat])

    # -- bar-mark anchors (Waldo, 2026-09-20): same five, on the steel ---------------
    if zones:
        xl, xv = P(92.38, 0)[0], P(93.19, 0)[0]
        zone(ax, "wall_upper", xl, left[1] * K, kind="dot", approach="left")
        lower = [y for y in left if y > 261.5 + 24.0 * S_PT - 0.1]   # the first below-top dot sits ON the band line
        if lower:
            i = min(len(lower) - 1, max(0, len(lower) // 2 - 1))
            zone(ax, "wall_lower", xl, lower[i] * K, kind="dot", approach="left")
            y_run = (lower[i + 1] + lower[i + 2]) / 2 if len(lower) > i + 2 else (lower[i] + lower[-1]) / 2
        else:
            # a top that is only the 2'-0" band: no below-top row, the
            # vertical line is called between two band dots
            y_run = (left[-2] + left[-1]) / 2
        zone(ax, "wall_perimeter", xv, y_run * K, kind="vline", approach="left")
        if not top:
            c = len(mat) // 2                 # the run between the two centre dots
            xd, yd = P((mat[c - 1] + mat[c]) / 2, 318.62)
            zone(ax, "floor_across", xd, yd, kind="hline", approach="below")
            xd, yd = P(mat[-1], 317.81); zone(ax, "floor", xd, yd, kind="dot", approach="below")

    if top:
        _section_top_crop(ax, y_cut=P(0, 313.29)[1], x0=P(89.95, 0)[0], x1=P(140.56, 0)[0],
                          zig_x=(P(93.0, 0)[0], P(137.5, 0)[0]), K=K)

    # -- dimensions, at the sheet's own dimension-line positions ---------------------
    FS = 11.0
    T = _in8(float(t_in))
    for x in (96.28, 132.12): _pl_ext(ax, [P(x, 257.0), P(x, 241.5)])
    _pl_dim_h(ax, P(96.28, 0)[0], P(132.12, 0)[0], 243.58 * K, "2'-10\"", fs=FS)
    for x in (89.95, 96.28, 134.23, 140.56): _pl_ext(ax, [P(x, 325.4), P(x, 343.5)])
    yb = P(0, 341.41)[1]
    _pl_dim_h(ax, P(89.95, 0)[0], P(96.28, 0)[0], yb, T, outside=True, fs=FS)
    _pl_dim_h(ax, P(96.28, 0)[0], P(134.23, 0)[0], yb, interior, fs=FS)
    _pl_dim_h(ax, P(134.23, 0)[0], P(140.56, 0)[0], yb, T, outside=True, fs=FS)
    for y, x0 in ((259.9, 140.56), (264.12, 141.6), (270.48, 141.8), (313.29, 135.8),
                  (323.84, 142.1), (309.58, 148.0)):
        if top and y > 300.0:
            continue
        _pl_ext(ax, [P(x0, y), P(178.4, y)])
    xA, xB, xC = P(155.76, 0)[0], P(161.83, 0)[0], P(176.8, 0)[0]
    Yv = lambda y: P(0, y)[1]
    _pl_dim_v(ax, xA, Yv(259.9), Yv(264.12), "4\"", outside=True, side=-1, fs=FS)
    _pl_dim_v(ax, xB, Yv(264.12), Yv(270.48), "7\" MAX", outside=True, side=1, fs=FS)
    spot = (_hs(h_field, label="H", value=_fmt_dim_value(h_field, h_ft)) if h_ft is not None else None)
    if top:
        _pl_dim_v_open(ax, xC, Yv(264.12), Yv(313.29), f"H = {fmt_inches(h_in)}", spot, fs=FS)
    else:
        _pl_dim_v(ax, xA, Yv(309.58), Yv(313.29), "6\" MAX", outside=True, side=-1, fs=FS)
        _pl_dim_v(ax, xB, Yv(313.29), Yv(323.84), "10\" MIN", side=1, fs=FS)
        _pl_dim_v(ax, xC, Yv(264.12), Yv(313.29), f"H = {fmt_inches(h_in)}", spot, side=1, fs=FS)
    # -- slopes and the three notes the section needs ------------------------------------
    for x, y, txt in ((113.0, 292.0, "4:1"), (126.6, 292.2, "1:1"), (124.7, 268.0, "1:1")):
        if top and y > Y_BAND:
            continue                          # the benching slopes are the box's
        ax.text(*P(x, y), txt, fontsize=10, style="italic", color=_LABEL, ha="center",
                va="bottom", zorder=6, path_effects=_pl_halo())
    _pl_text(ax, *P(86.0, 244.0), ["¼\" CHECKERED PL", "COVER AND FRAME"], ha="right", fs=10)
    _pl_leader(ax, P(86.6, 247.2), P(88.4, 247.2), P(96.6, 259.6))
    _pl_text(ax, *P(145.0, 238.0), ["FACE ANGLE"], fs=10)
    _pl_leader(ax, P(144.4, 240.3), P(142.6, 240.3), P(139.9, 262.4))
    if top:
        _pl_text(ax, *P(85.0, 316.5), ["TOP OF", "EXISTING BOX"], ha="right", fs=10)
        _pl_leader(ax, P(85.6, 318.2), P(87.4, 318.2), P(90.6, 313.6))
    else:
        _pl_text(ax, *P(85.0, 316.5), ["OPTIONAL", "CONST JT"], ha="right", fs=10)
        _pl_leader(ax, P(85.6, 318.2), P(87.4, 318.2), P(90.6, 313.6))
    return _to_png(fig)


def _section_top_crop(ax, *, y_cut: float, x0: float, x1: float, zig_x, K: float) -> None:
    """A whole-box section stopped at the top of the existing box (canvas
    coords, y down): everything drawn so far is clipped above ``y_cut`` and a
    long-break line with a Z in each wall marks the cut. Dimensions drawn
    after this call are not clipped, so the T | interior | T chain can sit
    under the break as the G2 Top pages do."""
    xlim, ylim = ax.get_xlim(), ax.get_ylim()
    keep = plt.Rectangle((xlim[0], ylim[1]), xlim[1] - xlim[0], y_cut - ylim[1],
                         transform=ax.transData)
    for art in list(ax.lines) + list(ax.patches) + list(ax.collections):
        art.set_clip_path(keep)
    _section_break_line(ax, y_cut, x0 - 1.5 * K, x1 + 1.5 * K, zigzags=list(zig_x),
                        amp=0.9 * K, half=0.8 * K)


def _pl_dim_v_open(ax, x, y0, y1, text, spot=None, *, fs=9.0) -> None:
    """A vertical dimension that runs on past a break line: one arrow, at
    the top; the label beside the run (the G2 Top C-C convention)."""
    _pl_ln(ax, [(x, y0), (x, y1)], _PL_THIN, color=_DIM)
    _pl_tri(ax, (x, y0), "u")
    tk = dict(rotation=90, ha="left", va="center", fontsize=fs, color=_LABEL,
              zorder=6, path_effects=_pl_halo(), fontweight="bold")
    if spot:
        _hot(ax, x + 6, (y0 + y1) / 2, text, spot, **tk)
    else:
        ax.text(x + 6, (y0 + y1) / 2, text, **tk)


# ---- D72A STANDARD PLANS, TYPE OL and TYPE GOL (drawn, not cut) --------------
# Two separate drawings, one per template, each drawn here as vector linework
# in sheet-pixel units (y down) after the D72A plan views (2025 book, page
# 228). The sheet's plan carries no reinforcement, so neither registers a bar
# zone: the sections carry every callout. Live values: L (clickable, writes
# ext_length_ft) and T (clickable, writes wall_thick_in); every other dimension
# is the sheet's own fixed value or note, printed as the sheet prints it.
# Drafting weights (2026-11-13 plan-view trial): one heavy weight for the
# concrete outline, a medium one for what sits in or on it (cover frame, pipes,
# curb), a light dashed one for hidden edges, and hairlines for everything that
# is annotation rather than object (dimensions, extension lines, leaders).
_PL_LW, _PL_MED, _PL_HID, _PL_THIN, _PL_FS = 2.0, 1.15, 0.9, 0.55, 9.0
_PL_EXT_CLR = "#6b6b6b"          # extension lines recede behind the object
_PL_FILL = "#f3f4f5"             # concrete footprint tint (prints as near-white)
_PL_DASH = (0, (9, 4.5))


def _pl_halo():
    """White keyline behind text, so a label that must sit near linework
    still reads as text rather than merging with it."""
    import matplotlib.patheffects as _pe
    return [_pe.withStroke(linewidth=2.8, foreground="white")]


def _pl_setup(w: float, h: float, title: str):
    fig, ax = plt.subplots(figsize=(11.0, 11.0 * h / w))
    fig._cn_bend_k = 10.0             # sheet replays: 10 canvas units per sheet point
    ax.set_xlim(0, w); ax.set_ylim(h, 0); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title(title, fontsize=12, fontweight="bold", color=_TITLE_CLR, pad=8)
    return fig, ax


def _pl_ln(ax, pts, lw=_PL_LW, ls="-", color=_OUTLINE, z=3):
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=lw, ls=ls,
            solid_capstyle="butt", solid_joinstyle="miter", zorder=z)


def _pl_fill(ax, poly, color=_PL_FILL, z=1):
    ax.add_patch(plt.Polygon(poly, closed=True, fc=color, ec="none", zorder=z))


def _pl_tri(ax, tip, d, a=10.0):
    """Filled dimension arrowhead with its tip at ``tip`` pointing ``d``."""
    x, y = tip
    w = a * 0.24
    pts = {"l": [(x, y), (x + a, y - w), (x + a, y + w)],
           "r": [(x, y), (x - a, y - w), (x - a, y + w)],
           "u": [(x, y), (x - w, y + a), (x + w, y + a)],
           "d": [(x, y), (x - w, y - a), (x + w, y - a)]}[d]
    ax.add_patch(plt.Polygon(pts, closed=True, fc=_DIM, ec=_DIM, lw=0.3, zorder=4))


def _pl_dim_h(ax, x0, x1, y, text, spot=None, *, outside=False, fs=_PL_FS, pad=26.0):
    if outside:                       # narrow slot: arrows from outside, pointing in
        _pl_ln(ax, [(x0 - pad, y), (x0, y)], _PL_THIN, color=_DIM)
        _pl_ln(ax, [(x1, y), (x1 + pad, y)], _PL_THIN, color=_DIM)
        _pl_tri(ax, (x0, y), "r"); _pl_tri(ax, (x1, y), "l")
    else:
        _pl_ln(ax, [(x0, y), (x1, y)], _PL_THIN, color=_DIM)
        _pl_tri(ax, (x0, y), "l"); _pl_tri(ax, (x1, y), "r")
    kw = dict(ha="center", va="bottom", fontsize=fs, color=_LABEL, zorder=6,
              path_effects=_pl_halo())
    if spot:
        art = _hot(ax, (x0 + x1) / 2, y - 5, text, spot, fontweight="bold", **kw)
        inches = _dim_text_inches(spot.get("value"), text) or _spot_inches(spot, text)
        if inches is not None:
            art._cn_dimline = ((x0, y), (x1, y), inches, "x")
    else:
        ax.text((x0 + x1) / 2, y - 5, text, **kw)


def _pl_dim_v(ax, x, y0, y1, text, spot=None, *, outside=False, fs=_PL_FS, pad=24.0, side=-1,
              rotation=90):
    """Vertical dimension. ``rotation=0`` writes the label level, beside the
    line, for a chain of short segments whose upright labels would run into
    each other (Dane, 2026-11-19, Expanded G2 plan)."""
    if outside:
        _pl_ln(ax, [(x, y0 - pad), (x, y0)], _PL_THIN, color=_DIM)
        _pl_ln(ax, [(x, y1), (x, y1 + pad)], _PL_THIN, color=_DIM)
        _pl_tri(ax, (x, y0), "d"); _pl_tri(ax, (x, y1), "u")
    else:
        _pl_ln(ax, [(x, y0), (x, y1)], _PL_THIN, color=_DIM)
        _pl_tri(ax, (x, y0), "u"); _pl_tri(ax, (x, y1), "d")
    kw = dict(rotation=rotation, ha="right" if side < 0 else "left", va="center", fontsize=fs,
              color=_LABEL, zorder=6, path_effects=_pl_halo())
    if spot:
        art = _hot(ax, x + side * 6, (y0 + y1) / 2, text, spot, fontweight="bold", **kw)
        inches = _dim_text_inches(spot.get("value"), text) or _spot_inches(spot, text)
        if inches is not None:
            # y runs DOWN the sheet: y0 is the top end of the line
            art._cn_dimline = ((x, y0), (x, y1), inches, "y")
    else:
        ax.text(x + side * 6, (y0 + y1) / 2, text, **kw)


def _dim_text_inches(spec_value, text: str):
    """Inches a drawn dimension label stands for, or None if it cannot be read
    (VARIES, a note). ``spec_value`` is the hotspot's prefilled value when the
    renderer set one (feet for *_ft fields); ``text`` is the drawn label."""
    import re as _re
    t = text.split("=", 1)[-1].strip() if "=" in text else text.strip()
    t = t.replace("⅛", " 1/8").replace("¼", " 1/4").replace("⅜", " 3/8").replace("½", " 1/2") \
         .replace("⅝", " 5/8").replace("¾", " 3/4").replace("⅞", " 7/8")
    m = _re.match(r"^\s*(?:(\d+)'\s*-?\s*)?(\d+)?(?:\s+(\d+)/(\d+))?\s*\"?\s*$", t)
    if not m or not any(m.groups()):
        return None
    ft, inch, num, den = m.groups()
    v = (float(ft) if ft else 0.0) * 12.0 + (float(inch) if inch else 0.0)
    if num and den:
        v += float(num) / float(den)
    return v if v > 0 else None


def _pl_ext(ax, pts):
    _pl_ln(ax, pts, _PL_THIN, color=_PL_EXT_CLR, z=2)


def _pl_text(ax, x, y, lines, *, ha="left", fs=_PL_FS):
    ax.text(x, y, "\n".join(lines), ha=ha, va="top", fontsize=fs, color=_LABEL,
            linespacing=1.22, zorder=6, path_effects=_pl_halo())


def _pl_leader(ax, *pts):
    """Straight leader through ``pts`` with a slim arrowhead on the last one.
    Straight, not swept: a drafter's leader takes the shortest clear path to
    its feature, and the caller picks a path that crosses as little linework
    as the feature allows (none, unless the feature sits inside a wall)."""
    _pl_ln(ax, list(pts[:-1]) + [pts[-1]], _PL_THIN, color=_DIM, z=5)
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    a, w = 9.0, 2.3
    bx, by = x1 - ux * a, y1 - uy * a
    ax.add_patch(plt.Polygon([(x1, y1), (bx - uy * w, by + ux * w), (bx + uy * w, by - ux * w)],
                             closed=True, fc=_DIM, ec=_DIM, lw=0.3, zorder=5))


def _pl_marker(ax, cx, cy, letter, stem, wedge_dir, wlen=34.0, r=19.0):
    """Section-cut flag: lettered circle, a stem to the cut line, and the slim
    wedge that points the way the section looks. The wedge grows out of the
    circle on its centreline, so every flag on the sheet is the same symbol
    whichever way it faces."""
    ux, uy = {"r": (1, 0), "l": (-1, 0), "u": (0, -1), "d": (0, 1)}[wedge_dir]
    px, py = -uy, ux
    bx, by = cx + ux * (r - 1.5), cy + uy * (r - 1.5)
    ax.add_patch(plt.Polygon([(bx + px * 6.5, by + py * 6.5), (bx - px * 6.5, by - py * 6.5),
                              (bx + ux * (wlen + 1.5), by + uy * (wlen + 1.5))], closed=True,
                             fc=_OUTLINE, ec=_OUTLINE, lw=0.4, zorder=3))
    _pl_ln(ax, stem, 1.5, z=3)
    ax.add_patch(plt.Circle((cx, cy), r, fc=_BG, ec=_OUTLINE, lw=1.5, zorder=4))
    ax.text(cx, cy + 0.5, letter, ha="center", va="center", fontsize=11,
            fontweight="bold", color=_LABEL, zorder=5)


def _pl_zig(ax, p0, p1, n=3, amp=3.5):
    """Zig-zag break line from p0 to p1."""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    pts = [p0]
    for i in range(1, 2 * n):
        t = i / (2 * n)
        o = amp if i % 2 else -amp
        pts.append((x0 + (x1 - x0) * t + nx * o, y0 + (y1 - y0) * t + ny * o))
    pts.append(p1)
    _pl_ln(ax, pts, _PL_MED, z=3)


def _pl_pipe(ax, x0, x1, y_a, y_b, cap_y, up=True):
    """Pipe stub seen in plan: two sides and the elliptical cut end."""
    from matplotlib.patches import Arc
    _pl_ln(ax, [(x0, y_a), (x0, y_b)], _PL_MED); _pl_ln(ax, [(x1, y_a), (x1, y_b)], _PL_MED)
    cx, w = (x0 + x1) / 2, x1 - x0
    ax.add_patch(Arc((cx, cap_y), w, 15, theta1=0 if up else 180, theta2=180 if up else 360,
                     ec=_OUTLINE, lw=_PL_MED, zorder=3))
    ax.add_patch(Arc((cx, cap_y), w, 15, theta1=180 if up else 0, theta2=360 if up else 180,
                     ec=_OUTLINE, lw=0.7, zorder=3, ls="--"))


def _pl_stipple(ax, poly, step=8.0):
    from matplotlib.path import Path as _MPath
    pth = _MPath(poly + [poly[0]])
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
    pts = [(x + (j % 2) * step / 2, y)
           for j, y in enumerate(np.arange(min(ys), max(ys), step * 0.9))
           for x in np.arange(min(xs), max(xs), step)]
    pts = [p for p in pts if pth.contains_point(p)]
    ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=0.7, color="#555555", zorder=3)


def _pl_curb(ax, x0, x1, y_top, y_bot, ticks):
    """The adjacent curb: a band with zig-zag broken ends, its two scoring
    dashes, and the curb-support ticks."""
    _pl_fill(ax, [(x0 + 16, y_top), (x1, y_top), (x1 - 14, y_bot), (x0 + 30, y_bot)],
             color="white", z=2)
    _pl_ln(ax, [(x0 + 16, y_top), (x1, y_top)], _PL_MED)
    _pl_ln(ax, [(x0 + 30, y_bot), (x1 - 14, y_bot)], _PL_MED)
    _pl_zig(ax, (x0 + 16, y_top), (x0 + 30, y_bot))
    _pl_zig(ax, (x1, y_top), (x1 - 14, y_bot))
    for yy in (y_top + (y_bot - y_top) * 0.36, y_top + (y_bot - y_top) * 0.62):
        _pl_ln(ax, [(x0 + 40, yy), (x1 - 20, yy)], 0.75, ls=(0, (7, 3.5)))
    for tx in ticks:
        _pl_ln(ax, [(tx, y_top - 18), (tx, y_bot + 4)], 1.0)
        _pl_ln(ax, [(tx + 4, y_top - 18), (tx + 4, y_bot + 4)], 1.0)


def _ol_gol_live() -> tuple[float, float]:
    ext, t_in, _h, _c = _ol_live()
    return ext, t_in


def _plan_ol() -> bytes | None:
    """D72A PLAN, TYPE OL: the OS box (3'-6" x 3'-0", checkered cover and
    frame) with the channel extension running out beside the curb, outlet pipes
    top and bottom, and the D / H / B / F section cuts.

    Plan-view trial 2026-11-13 (owner request): the sheet's cross-references
    ("SEE NOTE n", "SEE DETAIL x ON Std PLAN D74") are not printed. A part
    keeps its name and leader; the label that was only a reference (SEE NOTE 5
    on the lap line) is gone with its leader. Linework, dimensions and section
    letters are the sheet's, unchanged."""
    ext, t_in = _ol_gol_live()
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    hs_l = _hs("ext_length_ft", label="L (extension length)", value=f"{ext:g}")
    fig, ax = _pl_setup(1200, 640, "STANDARD PLAN — TYPE OL (D72A)")
    X0, XB, XE, XR, XL = 285, 545, 315, 518, 893        # box outer / inner faces
    # -- outline: box + extension --------------------------------------------
    outline = [(X0, 257), (XB, 257), (XB, 313), (922, 313), (922, 482), (X0, 482)]
    _pl_fill(ax, outline)
    _pl_ln(ax, outline + [outline[0]])
    _pl_ln(ax, [(537, 262), (537, 322), (664, 322)], _PL_MED)   # Note 5 lap line
    _pl_zig(ax, (664, 322), (684, 322), n=2, amp=3.5)
    # -- cover frame, checkered plate and handhole ---------------------------
    _pl_fill(ax, [(306, 273), (527, 273), (527, 449), (306, 449)], color="white", z=1.5)
    _pl_ln(ax, [(306, 273), (527, 273), (527, 449), (306, 449), (306, 273)], _PL_MED)
    _pl_ln(ax, [(XE, 282), (XR, 282), (XR, 440), (XE, 440), (XE, 282)], _PL_MED)
    _pl_stipple(ax, [(425, 284), (515, 284), (515, 380)])
    _pl_stipple(ax, [(322, 340), (322, 438), (420, 438)])
    _pl_fill(ax, [(508, 352), (518, 352), (518, 372), (508, 372)], color="white", z=3)
    _pl_ln(ax, [(508, 352), (518, 352), (518, 372), (508, 372), (508, 352)], _PL_MED)
    # -- channel extension: dashed opening in the top slab -------------------
    for seg in ([(XB, 342), (XL, 342)], [(XL, 342), (XL, 452)], [(XB, 342), (XB, 452)]):
        _pl_ln(ax, seg, _PL_HID, ls=_PL_DASH)
    # -- adjacent curb across the bottom -------------------------------------
    _pl_curb(ax, 232, 970, 450, 484, [300, 413, 528, 705, 905])
    # -- outlet pipes, top and bottom ----------------------------------------
    _pl_pipe(ax, 372, 460, 262, 236, 236, up=True)
    _pl_pipe(ax, 372, 460, 484, 506, 506, up=False)
    # -- dimensions ------------------------------------------------------------
    _pl_ext(ax, [(XE, 38), (XE, 273)]); _pl_ext(ax, [(XL, 38), (XL, 313)])
    _pl_dim_h(ax, XE, XL, 52, f"L = {_in8(ext * 12.0)}", hs_l)
    for xg in (X0, XE, XR, XB):
        _pl_ext(ax, [(xg, 96), (xg, 257 if xg in (X0, XB) else 282)])
    _pl_ext(ax, [(922, 96), (922, 313)])
    _pl_dim_h(ax, X0, XE, 112, T, hs_t, outside=True)
    _pl_dim_h(ax, XE, XR, 112, "3'-6\"")
    _pl_dim_h(ax, XR, XB, 112, T, hs_t, outside=True)
    _pl_dim_h(ax, XB, XL, 112, "VARIES")
    _pl_dim_h(ax, XL, 922, 112, "6\"", outside=True)
    _pl_ext(ax, [(XB, 257), (600, 257)]); _pl_ext(ax, [(XB, 313), (600, 313)])
    _pl_dim_v(ax, 588, 257, 313, "11\"", side=-1)
    _pl_ext(ax, [(925, 450), (1012, 450)]); _pl_ext(ax, [(925, 484), (1012, 484)])
    _pl_dim_v(ax, 1000, 450, 484, "4\"", outside=True, pad=16, side=1)
    # -- section cuts ------------------------------------------------------------
    _pl_marker(ax, 418, 188, "D", [(418, 207), (418, 238)], "r")
    _pl_marker(ax, 418, 566, "D", [(418, 547), (418, 510)], "r")
    _pl_marker(ax, 205, 318, "H", [(224, 318), (285, 318)], "d")
    _pl_marker(ax, 352, 308, "H", [(333, 308), (310, 308)], "d")
    _pl_marker(ax, 245, 426, "B", [(264, 426), (285, 426)], "u")
    _pl_marker(ax, 985, 418, "B", [(966, 418), (922, 418)], "u")
    _pl_marker(ax, 690, 262, "F", [(690, 281), (690, 313)], "r")
    _pl_marker(ax, 770, 540, "F", [(770, 521), (770, 490)], "r")
    # -- notes: each one beside its feature, on a straight leader ----------------
    _pl_text(ax, 232, 204, ["¼\" CHECKERED PL", "COVER AND FRAME"], ha="right")
    _pl_leader(ax, (238, 228), (252, 228), (306, 292))
    _pl_text(ax, 500, 393, ["4\" X 1¼\"", "HANDHOLE"], ha="right")
    _pl_leader(ax, (492, 390), (512, 374))
    _pl_text(ax, 948, 300, ["FACE ANGLE", "AND ANCHOR"])
    _pl_leader(ax, (943, 324), (933, 324), (907, 432))
    _pl_text(ax, 558, 366, ["PROTECTION BAR"])
    _pl_leader(ax, (576, 386), (576, 452))
    _pl_text(ax, 742, 386, ["SCORING LINE"])
    _pl_leader(ax, (768, 406), (750, 461))
    _pl_text(ax, 262, 516, ["4\" R ON", "OPENING"], ha="right")
    _pl_leader(ax, (268, 524), (280, 524), (300, 489))
    _pl_text(ax, 522, 526, ["CURB SUPPORT"])
    _pl_leader(ax, (606, 523), (618, 490))
    _pl_text(ax, 806, 576, ["R=4\" ON OPENING"])
    _pl_leader(ax, (898, 573), (906, 490))
    _pl_text(ax, 1018, 518, ["ADJACENT", "TYPE A OR", "TYPE B CURB"])
    _pl_leader(ax, (1013, 526), (1002, 526), (962, 487))
    return _to_png(fig)


def _plan_gol() -> bytes | None:
    """D72A PLAN, TYPE GOL: the Type 24 grate box under the curb, the long
    extension behind it, protection bars, and the C / E / F / G section cuts.
    Cross-references are not printed (see _plan_ol)."""
    ext, t_in = _ol_gol_live()
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    hs_l = _hs("ext_length_ft", label="L (extension length)", value=f"{ext:g}")
    fig, ax = _pl_setup(1090, 700, "STANDARD PLAN — TYPE GOL (D72A)")
    # -- outline and dashed extension opening ----------------------------------
    outline = [(260, 157), (722, 157), (722, 477), (260, 477)]
    _pl_fill(ax, outline)
    _pl_ln(ax, outline + [outline[0]])
    _pl_ln(ax, [(490, 340), (490, 477)], _PL_MED)
    for seg in ([(290, 185), (695, 185)], [(290, 185), (290, 296)], [(695, 185), (695, 296)],
                [(460, 185), (460, 340)]):
        _pl_ln(ax, seg, _PL_HID, ls=_PL_DASH)
    # -- adjacent curb ------------------------------------------------------------
    _pl_curb(ax, 222, 850, 294, 340, [272, 462, 700])
    # -- the grate box under the curb -------------------------------------------
    _pl_fill(ax, [(290, 342), (290, 447), (462, 447), (462, 342)], color="white", z=2)
    _pl_ln(ax, [(290, 342), (290, 447), (462, 447), (462, 342)], 3.0)
    for yy in (352, 364, 376):
        _pl_ln(ax, [(412, yy), (462, yy)], 2.4)
    ax.text(376, 412, "GRATE\nTYPE 24", ha="center", va="center", fontsize=_PL_FS,
            color=_LABEL, linespacing=1.3, zorder=6)
    _pl_pipe(ax, 330, 420, 447, 498, 498, up=False)
    # -- dimensions ----------------------------------------------------------------
    _pl_ext(ax, [(290, 38), (290, 185)]); _pl_ext(ax, [(695, 38), (695, 185)])
    _pl_ext(ax, [(730, 38), (730, 160)])
    _pl_dim_h(ax, 290, 695, 54, f"L = {_in8(ext * 12.0)}", hs_l)
    _pl_dim_h(ax, 695, 730, 54, "6\"", outside=True)
    for xg in (260, 290, 462, 490):
        _pl_ext(ax, [(xg, 482), (xg, 628)])
    _pl_dim_h(ax, 260, 290, 612, T, hs_t, outside=True)
    _pl_dim_h(ax, 290, 462, 612, "2'-11⅜\"")
    _pl_dim_h(ax, 462, 490, 612, T, hs_t, outside=True)
    _pl_ext(ax, [(850, 294), (900, 294)]); _pl_ext(ax, [(850, 322), (900, 322)])
    _pl_dim_v(ax, 886, 294, 322, "4\"", outside=True, pad=16, side=1)
    # -- section cuts ----------------------------------------------------------------
    _pl_marker(ax, 358, 118, "E", [(358, 137), (358, 157)], "r")
    _pl_marker(ax, 595, 118, "F", [(595, 137), (595, 157)], "r")
    _pl_marker(ax, 205, 268, "C", [(224, 268), (262, 268)], "u")
    _pl_marker(ax, 760, 262, "C", [(741, 262), (722, 262)], "u")
    _pl_marker(ax, 205, 420, "G", [(224, 420), (262, 420)], "u")
    _pl_marker(ax, 545, 420, "G", [(526, 420), (490, 420)], "u")
    _pl_marker(ax, 592, 384, "F", [(592, 365), (592, 340)], "r")
    _pl_marker(ax, 355, 548, "E", [(355, 529), (355, 504)], "r")
    # -- notes: each one beside its feature, on a straight leader --------------------
    _pl_text(ax, 232, 88, ["FACE ANGLE", "AND ANCHOR"], ha="right")
    _pl_leader(ax, (238, 111), (250, 111), (272, 284))
    _pl_text(ax, 316, 218, ["SCORING LINE"])
    _pl_leader(ax, (350, 237), (346, 310))
    _pl_text(ax, 502, 208, ["PROTECTION BAR"])
    _pl_leader(ax, (497, 216), (487, 216), (467, 286))
    _pl_text(ax, 630, 404, ["CURB", "SUPPORT"])
    _pl_leader(ax, (655, 401), (655, 342))
    _pl_text(ax, 744, 440, ["R=4\" ON OPENING"])
    _pl_leader(ax, (739, 448), (730, 448), (702, 346))
    _pl_text(ax, 808, 362, ["ADJACENT", "TYPE A OR", "TYPE B CURB"])
    _pl_leader(ax, (803, 370), (796, 370), (790, 342))
    return _to_png(fig)


def _plan_os() -> bytes | None:
    """D72A PLAN, TYPE OS, drawn as vector linework (plan-view trial
    2026-11-13; before that it was label overlays on the traced
    static/diagrams/OSinlet.png, and the coordinates below are that trace's
    own pixels). The box, the three-line cover frame with its handhole notch,
    the adjacent curb down the right side with the 4" R opening returns, the
    hidden inner wall face under the curb and the outlet pipe stub.

    The plan draws no reinforcement, so it registers NO zones: every OS row is
    off here and Section A-A carries the callouts. Live: T (four slots, all
    writing wall_thick_in) and the H depth note (writes y_dim_ft). 3'-0" and
    3'-6" are the sheet's fixed interior."""
    try:
        t_in = float(_LIVE_PARAMS.get("wall_thick_in", 6.0))
        h_ft = float(_LIVE_PARAMS.get("y_dim_ft", 6.5))
    except (TypeError, ValueError):
        t_in, h_ft = 6.0, 6.5
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    hs_h = _hs("y_dim_ft", label="H (depth)")
    # This drawing is as tall as it is wide, so the letter sheet fits it by
    # height and prints it smaller than OL/GOL: the text is set larger to
    # come out the same size on paper.
    FS = 11.5
    fig, ax = _pl_setup(1200, 1190, "STANDARD PLAN — TYPE OS (D72A)")
    ax.set_xlim(450, 1650); ax.set_ylim(1280, 90)
    XO, XI, XJ, XC = 704, 792, 1313, 1400      # outer / inner faces; XC = curb back
    YO, YI, YJ, YB = 201, 287, 888, 974
    # -- box outline ---------------------------------------------------------
    outline = [(XO, YO), (XC, YO), (XC, YB), (XO, YB)]
    _pl_fill(ax, outline)
    # -- adjacent curb down the right side, broken at both ends ---------------
    _pl_fill(ax, [(1292, 185), (XC, 150), (XC, 1090), (1292, 1125)], color="white", z=2)
    _pl_ln(ax, [(1292, 185), (1292, 1125)], _PL_MED)
    _pl_ln(ax, [(1379, 157), (1379, 1097)], _PL_MED)
    _pl_ln(ax, [(XC, 150), (XC, 1090)], _PL_MED)
    _pl_zig(ax, (1292, 185), (XC, 150)); _pl_zig(ax, (1292, 1125), (XC, 1090))
    _pl_ln(ax, outline + [outline[0]])
    # -- cover frame: three lines, mitred corners, handhole notch -------------
    _pl_fill(ax, [(760, 257), (1283, 257), (1283, 918), (760, 918)], color="white", z=1.5)
    for x0, y0, x1, y1 in ((760, 257, 1283, 918), (776, 272, 1268, 903), (792, 287, 1252, 888)):
        _pl_ln(ax, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], _PL_MED)
    for (xa, ya), (xb, yb) in (((760, 257), (792, 287)), ((1283, 257), (1252, 287)),
                               ((1283, 918), (1252, 888)), ((760, 918), (792, 888))):
        _pl_ln(ax, [(xa, ya), (xb, yb)], _PL_MED)
    _pl_ln(ax, [(993, 287), (993, 316), (1051, 316), (1051, 287)], _PL_MED)
    # -- curb opening: the frame edge runs out to a 4" R return, both ends ----
    ang = np.linspace(0.0, math.pi / 2, 16)
    for y_edge, sgn in ((YI, -1), (YJ, 1)):
        cy = y_edge + sgn * 52
        _pl_ln(ax, [(1252, y_edge), (1348, y_edge)]
               + [(1348 + 52 * math.sin(t), cy - sgn * 52 * math.cos(t)) for t in ang], _PL_MED)
        yt = y_edge + sgn * 43            # face-angle anchor ticks beside the return
        _pl_ln(ax, [(1330, yt - 3.5), (1235, yt - 3.5), (1235, yt + 3.5), (1330, yt + 3.5)], 1.0)
        _pl_ln(ax, [(1367, yt - 3.5), (XC, yt - 3.5)], 1.0)
        _pl_ln(ax, [(1367, yt + 3.5), (XC, yt + 3.5)], 1.0)
    # -- hidden inner wall face under the curb ---------------------------------
    _pl_ln(ax, [(XJ, YI + 12), (XJ, YJ - 12)], _PL_HID, ls=_PL_DASH)
    # -- outlet pipe stub ---------------------------------------------------------
    from matplotlib.patches import Arc
    _pl_ln(ax, [(1303, 459), (1458, 459)], _PL_MED); _pl_ln(ax, [(1303, 716), (1458, 716)], _PL_MED)
    ax.add_patch(Arc((1458, 587.5), 16, 257, theta1=-90, theta2=90, ec=_OUTLINE,
                     lw=_PL_MED, zorder=3))
    ax.add_patch(Arc((1458, 587.5), 16, 257, theta1=90, theta2=270, ec=_OUTLINE,
                     lw=0.7, zorder=3, ls="--"))
    # -- dimensions: T | 3'-6" | T up the left, T | 3'-0" | T across the bottom ---
    for yg in (YO, YI, YJ, YB):
        _pl_ext(ax, [(XO - 8, yg), (584, yg)])
    _pl_dim_v(ax, 600, YO, YI, T, hs_t, outside=True, fs=FS)
    _pl_dim_v(ax, 600, YI, YJ, "3'-6\"", fs=FS)
    _pl_dim_v(ax, 600, YJ, YB, T, hs_t, outside=True, fs=FS)
    for xg in (XO, XI):
        _pl_ext(ax, [(xg, YB + 8), (xg, 1216)])
    for xg in (XJ, XC):
        _pl_ext(ax, [(xg, 1136), (xg, 1216)])
    _pl_dim_h(ax, XO, XI, 1200, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, XI, XJ, 1200, "3'-0\"", fs=FS)
    _pl_dim_h(ax, XJ, XC, 1200, T, hs_t, outside=True, fs=FS)
    # -- notes ---------------------------------------------------------------------
    _hot(ax, 716, 128, f"H = {fmt_inches(h_ft * 12)} (DEPTH)", hs_h, ha="left", va="top",
         fontsize=FS, fontweight="bold", color=_LABEL, zorder=6, path_effects=_pl_halo())
    _pl_leader(ax, (760, 158), (760, YO - 1))
    _pl_text(ax, 930, 552, ["¼\" CHECKERED PL", "COVER AND FRAME"], fs=FS)
    _pl_leader(ax, (924, 584), (906, 584), (778, 700))
    _pl_text(ax, 1474, 796, ["ADJACENT", "TYPE A OR", "TYPE B CURB"], fs=FS)
    _pl_leader(ax, (1469, 808), (1452, 808), (XC + 1, 850))
    return _to_png(fig)


# ---- OL Section D-D (D72A) --------------------------------------------------
# Built 2026-09-20 from the D72A D-D ink, NOT cloned from the OS A-A. Shared
# with the OS box: the T | 3'-0" | T cut, the 2'-10" cover opening, the 10"
# slab, the mat over the vertical tails and the drawing conventions. OL-
# specific: the INLET pipe through the left wall, the far-wall extension
# opening (2'-0" wide, hidden channel wall at T), the 1:12 trough falling to
# the OUTLET (6" Max above the slab) and a full-height curb-side wall with
# the face angle / curb support (no 7" curb opening). T is the engine's
# OL rule (max(plan T by L, wall_thick_in)), imported, never re-derived.
# Registered 2026-11-06 with the OS A-A anchor rules (the D-D cut is the OS
# box): box rows only. The extension and pipe rows are not drawn on D-D, so
# they are OFF here. Base still awaits Waldo's visual sign-off.
_OL_OPEN_DROP_IN = 11.0      # extension opening top below the frame (plan: 11")
_OL_EXT_W_IN = 24.0          # 2'-0" extension channel interior
_OL_CHAMFER_IN = 5.0         # the 1:1 turns at the opening's outlet side
_OL_OUTLET_RISE_IN = 6.0     # "6" Max": outlet flow line above the slab
_OL_PIPE_H_IN = 13.0         # drawn stub height, inlet and outlet


def _ol_t_in(ext_len_ft: float, wall_thick_in: float) -> float:
    """The engine's OL wall thickness, same expression as _geometry()."""
    from vistadetail.engine.rules.ol_gol_inlet_rules import _plan_t_in
    return max(_plan_t_in(ext_len_ft), float(wall_thick_in))


def _ol_box_section_dd_png(*, title: str, t_in: float, h_in: float,
                           ext_len_ft: float, top_sp_in: float = 6.0,
                           below_sp_in: float = 6.0, mat_sp_in: float = 5.0,
                           h_ft: float | None = None, zones: bool = True) -> bytes:
    """D72A Section D-D for the OL, in inches. Reinforcement ink only where
    the sheet draws it; anchors sit on that ink (OS A-A rules)."""
    W, T = _OS_W_INT_IN, float(t_in)
    slab = _OS_SLAB_MIN_IN
    y_slab_top = slab
    y_top = slab + h_in                        # H runs slab top -> frame top
    x_lo, x_li = 0.0, T
    x_ri, x_ro = T + W, 2 * T + W

    fig, ax = plt.subplots(figsize=(9.0, 9.0 * (y_top + 44) / (x_ro + 56)))
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_xlim(-22, x_ro + 34); ax.set_ylim(-34, y_top + 10)
    ax.set_title(title, fontsize=12, fontweight="bold", color=_TITLE_CLR, pad=8)
    lw_out, lw_bar = 2.2, 1.9

    # -- concrete outline: both walls full height, slab under ---------------
    outline = [(x_lo, 0), (x_ro, 0), (x_ro, y_top), (x_ri, y_top), (x_ri, y_slab_top),
               (x_li, y_slab_top), (x_li, y_top), (x_lo, y_top), (x_lo, 0)]
    ax.plot(*zip(*outline), color=_OUTLINE, lw=lw_out, solid_joinstyle="miter", zorder=3)
    for xa, xb in ((x_lo - 2, x_li + 2), (x_ri - 2, x_ro + 2)):       # optional const jt
        xs = [xa + k * (xb - xa) / 8 for k in range(9)]
        ys = [y_slab_top + (1.0 if k % 2 else -1.0) * 0.8 for k in range(9)]
        ax.plot(xs, ys, color=_OUTLINE, lw=1.0, zorder=3)

    # -- cover and frame (casting): 2'-10" between the lips ------------------
    lip = (W - _OS_COVER_OPEN_IN) / 2.0
    ax.plot([x_li - 2, x_li + lip], [y_top, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ri - lip, x_ro + 2], [y_top, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_li + lip, x_ri - lip], [y_top - 0.6, y_top - 0.6], color=_OUTLINE, lw=1.4, zorder=3)
    ax.plot([x_li + lip, x_ri - lip], [y_top - 1.4, y_top - 1.4], color=_OUTLINE, lw=0.9, zorder=3)
    for xc in (x_li + lip, x_ri - lip):
        ax.plot([xc, xc], [y_top - 1.4, y_top], color=_OUTLINE, lw=1.2, zorder=3)
    # frame corner chevrons (the sheet's small angles at both inner corners)
    ax.plot([x_li + 0.5, x_li + 2.5, x_li + 4.5], [y_top - 1.5, y_top - 3.5, y_top - 1.5],
            color=_OUTLINE, lw=1.0, zorder=3)
    ax.plot([x_ri - 4.5, x_ri - 2.5, x_ri - 0.5], [y_top - 1.5, y_top - 3.5, y_top - 1.5],
            color=_OUTLINE, lw=1.0, zorder=3)
    # face angle + curb support at the curb side, 1:1 under the frame
    ax.plot([x_ri, x_ri, x_ri + 2.5], [y_top - 1.4, y_top - 5.0, y_top - 7.5],
            color=_OUTLINE, lw=1.4, zorder=3)

    # -- far wall beyond the cut: extension opening + hidden channel wall ---
    x_ch = x_li + T                            # channel side wall inner face (hidden)
    x_op_r = x_ch + _OL_EXT_W_IN               # 2'-0" opening
    y_op_top = y_top - _OL_OPEN_DROP_IN
    ax.plot([x_ch, x_ch], [y_slab_top + 2.0, y_top - 2.0], color=_OUTLINE, lw=1.0,
            ls=(0, (6, 3)), zorder=3)
    c = _OL_CHAMFER_IN
    y_fl_r = y_slab_top + _OL_OUTLET_RISE_IN   # outlet flow line at the right wall
    y_fl_l = y_fl_r + W / 12.0                 # 1:12 Min rise to the inlet side
    y_fl_op = y_fl_r + (x_ri - x_op_r) / 12.0  # floor where the opening's edge lands
    ax.plot([x_ch, x_op_r - c, x_op_r, x_op_r, x_op_r - c],
            [y_op_top, y_op_top, y_op_top - c, y_fl_op + c, y_fl_op],
            color=_OUTLINE, lw=1.2, zorder=3)
    ax.text(x_op_r - c - 1.0, y_op_top - 1.0, "1:1", fontsize=8.5, color=_LABEL, ha="right", va="top", zorder=4)
    ax.text(x_op_r - c - 1.0, y_fl_op + 1.0, "1:1", fontsize=8.5, color=_LABEL, ha="right", va="bottom", zorder=4)

    # -- trough: 1:12 Min from the inlet invert down to the outlet ----------
    ax.plot([x_li, x_ri], [y_fl_l, y_fl_r], color=_OUTLINE, lw=1.4, zorder=3)
    ax.text((x_li + x_ri) / 2, (y_fl_l + y_fl_r) / 2 - 1.2, "1:12 Min", fontsize=9,
            color=_LABEL, style="italic", ha="center", va="top", zorder=4)

    # -- pipes (not steel): INLET through the left wall, OUTLET through the right
    # short stubs outside the walls, broken at the free end, falling toward
    # the outlet as the sheet draws them (the walls read continuous)
    ph = _OL_PIPE_H_IN
    def stub(x_wall, x_free, y_inv_wall, slope):
        y_free = y_inv_wall + slope * (x_free - x_wall)
        ax.plot([x_wall, x_free], [y_inv_wall, y_free], color=_OUTLINE, lw=1.4, zorder=3)
        ax.plot([x_wall, x_free], [y_inv_wall + ph, y_free + ph], color=_OUTLINE, lw=1.4, zorder=3)
        ys = [y_free + k * ph / 10 for k in range(11)]
        ax.plot([x_free + 1.0 * math.sin(k * 1.1) for k in range(11)], ys, color=_OUTLINE, lw=1.2, zorder=3)
    stub(x_lo, x_lo - 14.0, y_fl_l, -0.08)          # inlet: rises away from the box
    ax.text(x_lo - 13.0, y_fl_l + ph + 3.0, "INLET", fontsize=9, color=_LABEL, ha="left", va="bottom")
    stub(x_ro, x_ro + 14.0, y_fl_r, -0.08)          # outlet: falls away from the box
    ax.text(x_ro + 1.0, y_fl_r + ph + 3.0, "OUTLET", fontsize=9, color=_LABEL, ha="left", va="bottom")

    # -- reinforcement (the sheet's ink only) --------------------------------
    y_mat = _OS_MAT_CLEAR_IN
    xb_l = x_lo + _OS_CLEAR_IN + 0.5
    xb_r = x_ro - _OS_CLEAR_IN - 0.5
    # verticals: bar line up BOTH walls (both full height on D-D), 1'-0" foot
    for xb, sgn in ((xb_l, 1), (xb_r, -1)):
        ax.plot([xb + sgn * 12.0, xb, xb], [y_mat, y_mat, y_top - _OS_CLEAR_IN],
                color=_REBAR, lw=lw_bar, zorder=5)
    # bottom mat in the page, ON TOP OF the feet
    y_mat = y_mat + 1.4
    ax.plot([x_lo + 3.0, x_ro - 3.0], [y_mat, y_mat], color=_REBAR, lw=lw_bar, zorder=5)
    # top U-bar corner symbol
    for xc, sgn in ((xb_l, 1), (xb_r, -1)):
        yt = y_top - _OS_CLEAR_IN
        ax.plot([xc, xc + sgn * 1.6, xc + sgn * 3.2], [yt, yt - 1.8, yt], color=_REBAR, lw=1.3, zorder=5)
    # wall horizontals end-on: @top_sp in the top 2'-0", Table C below
    def wall_dots(x):
        ys, y = [], y_top - _OS_CLEAR_IN - 1.5
        while y > y_top - _OS_TOP_ZONE_IN:
            ys.append(y); y -= top_sp_in
        while y > y_slab_top + 1.5:
            ys.append(y); y -= below_sp_in
        ax.scatter([x] * len(ys), ys, s=26, color=_REBAR, zorder=6)
        return ys
    left_dots = wall_dots(xb_l - 1.6); wall_dots(xb_r + 1.6)
    xs, x = [], x_li + 3.0
    while x <= x_ri - 3.0 + 0.1:
        xs.append(x); x += mat_sp_in
    ax.scatter(xs, [y_mat] * len(xs), s=26, color=_REBAR, zorder=6)

    # -- bar-mark anchors: the OS A-A placement (Waldo, 2026-09-20) on the
    # left wall, which is the INLET wall here. Every anchor is a point of the
    # steel just drawn.
    if zones:
        ld = left_dots
        zone(ax, "wall_upper", xb_l - 1.6, ld[1], kind="dot", approach="left")
        lower = [y for y in ld if y < y_top - _OS_TOP_ZONE_IN]
        # Unlike the OS, this wall carries the INLET stub (and its label).
        # The vertical's target is the lowest clean run between two dots
        # that clears the pipe crown + label; 402 then sits on a dot at
        # least one dot above that run (the OS choice when it already is).
        crown = y_fl_l + ph + 8.0
        pairs = [(k, (a + b) / 2) for k, (a, b) in enumerate(zip(lower, lower[1:])) if (a + b) / 2 > crown]
        k_run, y_run = pairs[-1] if pairs else (len(lower) - 2, (lower[-2] + lower[-1]) / 2)
        i_low = min(len(lower) - 1, max(0, len(lower) // 2 - 1), max(0, k_run - 1))
        zone(ax, "wall_lower", xb_l - 1.6, lower[i_low], kind="dot", approach="left")
        zone(ax, "wall_perimeter", xb_l, y_run, kind="vline", approach="left")
        zone(ax, "floor_across", (xs[1] + xs[2]) / 2, y_mat, kind="hline", approach="below")
        zone(ax, "floor", xs[-1], y_mat, kind="dot", approach="below")

    # -- dimensions -----------------------------------------------------------
    def dim_h(xa, xb, y, txt, fs=_FS_T, above=False):
        ax.annotate("", (xa, y), (xb, y), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
        ax.text((xa + xb) / 2, y + (2.2 if above else -2.2), txt, ha="center",
                va="bottom" if above else "top", fontsize=fs, color=_LABEL, fontweight="bold")
    def dim_v(x, ya, yb, txt, fs=_FS_T):
        ax.annotate("", (x, ya), (x, yb), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
        ax.text(x + 1.8, (ya + yb) / 2, txt, ha="left", va="center", fontsize=fs, color=_LABEL, fontweight="bold")
    yd = -24.0
    for xa, xb, txt in ((x_lo, x_li, f"T = {_in8(T)}"), (x_li, x_ri, "3'-0\""), (x_ri, x_ro, f"T = {_in8(T)}")):
        dim_h(xa, xb, yd, txt)
    for xg in (x_lo, x_li, x_ri, x_ro):
        ax.plot([xg, xg], [-1.5, yd - 1.5], color=_DIM, lw=0.6)
    dim_h(x_li + lip, x_ri - lip, y_top + 6.0, "2'-10\"")
    for xg in (x_li + lip, x_ri - lip):
        ax.plot([xg, xg], [y_top + 0.5, y_top + 7.5], color=_DIM, lw=0.6)
    # the opening: T (by L) to the hidden channel wall, then 2'-0"
    y_dop = (y_op_top + y_fl_op) / 2 + 4.0
    dim_h(x_li, x_ch, y_dop, f"{_in8(T)}", fs=9, above=True)
    dim_h(x_ch, x_op_r, y_dop, "2'-0\"", fs=10, above=True)
    ax.text(x_ch + 1.0, y_op_top + 1.5, f"T = {_in8(T)} (L = {ext_len_ft:g}')", fontsize=8,
            color=_LABEL, ha="left", va="bottom", zorder=4)
    xd = x_ro + 28.0
    for yg in (y_top, y_slab_top, 0.0):
        ax.plot([x_ro + 1.5, xd + 4.0], [yg, yg], color=_DIM, lw=0.6)
    if h_ft is not None:
        _hot(ax, xd + 1.8, (y_slab_top + y_top) / 2, f"H = {fmt_inches(h_in)}",
             _hs("y_dim_ft", label="H", value=_fmt_dim_value("y_dim_ft", h_ft)),
             ha="left", va="center", fontsize=_FS_DIM, color=_LABEL, fontweight="bold")
        ax.annotate("", (xd, y_slab_top), (xd, y_top), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
    else:
        dim_v(xd, y_slab_top, y_top, f"H = {fmt_inches(h_in)}", fs=_FS_DIM)
    dim_v(xd, 0.0, y_slab_top, "10\" Min", fs=11)
    x6 = x_ro + 20.0
    ax.plot([x_ro + 15.0, x6 + 2.0], [y_fl_r - 0.08 * 14.0, y_fl_r], color=_DIM, lw=0.6)
    ax.annotate("", (x6, y_slab_top), (x6, y_fl_r), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
    ax.text(x6 + 1.5, y_fl_r + 2.0, "6\" Max", fontsize=9, color=_LABEL, ha="left", va="bottom")
    return _to_png(fig)


def _sect_ol_dd() -> bytes | None:
    """OL Section D-D (D72A), from the sheet's own linework
    (web/d72a_ol_sections_trace.DD; 2026-11-13, replacing the hand-drawn
    _ol_box_section_dd_png page). Live: T moves the wall faces, H opens a band
    in the wall run below the top 2'-0" zone, end-on bars re-spaced from the
    rule spacings; dimensions at the sheet's own positions. The sheet prints
    no H on D-D; it is added at the right as on A-A (clickable). Anchors: the
    same five as the OS A-A reading (501 / 402 on the left-wall dots, 400 on
    the bar line, S500 on the mat run, S501 on a mat dot)."""
    from web.d72a_ol_sections_trace import DD as TR
    try:
        ext = float(_LIVE_PARAMS.get("ext_length_ft", 7.0))
        t_in = _ol_t_in(ext, _LIVE_PARAMS.get("wall_thick_in", 6.0))
        h_ft = float(_LIVE_PARAMS.get("y_dim_ft", 6.5))
    except (TypeError, ValueError):
        ext, t_in, h_ft = 7.0, 6.0, 6.5
    h_in = h_ft * 12.0
    XLO, XLI, XRI, XRO = 247.42, 253.74, 291.70, 298.02
    Y_TOP, Y_GRADE, Y_SLAB, Y_BOT = 429.27, 433.49, 482.67, 493.21
    S_PT = (XRI - XLI) / 36.0
    H_SHEET = (Y_SLAB - Y_GRADE) / S_PT
    dT = (t_in - 6.0) * S_PT
    dH = (h_in - H_SHEET) * S_PT
    Y_BAND = 472.5
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y > Y_BAND: y += dH
        return (x * K, y * K)
    def PP(pts):
        # a path that straddles the band is stretched only if it is vertical
        # (wall faces, bar lines); anything else there is the inlet / outlet
        # stub or the benching, which sits at the floor and moves with it
        ys = [p[1] for p in pts]; xs = [p[0] for p in pts]
        # the inlet / outlet stubs (every path reaching outside the wall faces
        # below the frame) and the wall faces they meet ride with the floor as
        # one rigid group: the stubs sit at the floor on the sheet (y >= 452)
        stub = (min(xs) < XLI - 0.3 or max(xs) > XRI + 0.3) and min(ys) > 452.0 and max(ys) < 484.0
        if stub:                                   # rides with the floor, whole
            return [((x - dT if x < XLI - 0.05 else x + dT if x > XRI + 0.05 else x) * K,
                     (y + dH) * K) for x, y in pts]
        return [P(x, y) for x, y in pts]           # everything else: point by point
    x0, x1, y0, y1 = XLO - dT, XRO + dT, Y_TOP, Y_BOT + dH
    fig, ax = _pl_setup((x1 - x0 + 108) * K, (y1 - y0 + 66) * K, "SECTION D-D — TYPE OL (D72A)")
    ax.set_xlim((x0 - 52) * K, (x1 + 56) * K); ax.set_ylim((y1 + 30) * K, (y0 - 36) * K)
    _pl_fill(ax, [P(XLO, Y_TOP), P(XLI, Y_TOP), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, 445.4),
                  P(XRO, 445.4), P(XRO, Y_BOT), P(XLO, Y_BOT)])
    # The pipe stubs: the sheet draws each as a few strokes that only read
    # as a box together with its wavy break end. They are drawn here as ONE
    # closed outline each from the sheet's own corners, riding with the
    # floor, and the trace's stub strokes are skipped. Inlet through the
    # left wall (x 240.8 .. 253.74, y 454.8 .. 474.6), outlet through the
    # right (x 291.7 .. 304.6, y 461.9 .. 481.6); both ends drawn open where
    # the sheet breaks them.
    # The pipe stubs are drawn exactly as the sheet draws them (short
    # break-ended strokes that sit BEHIND the continuous wall face), riding
    # with the floor. Nothing is closed or added: the sheet's own strokes
    # read as a pipe because the wall face runs across their mouth.
    def is_stub(pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return (min(xs) < XLO - 0.3 or max(xs) > XRO + 0.3) and 452.0 < min(ys) and max(ys) < 484.0 \
            and not (min(xs) <= XLO + 0.3 and max(xs) >= XRO - 0.3)
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if is_stub(pts):
            # the sheet's pen is as heavy on the pipe as on the walls; its
            # wavy-end strokes stop a point short of the straight edges and
            # read as one outline only at that weight
            _pl_ln(ax, PP(pts), _PL_LW, z=3.5)
            continue
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 30 or max(ys) - min(ys) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    def bar(pts):
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    def dots(pts):
        ax.scatter([q[0] for q in pts], [q[1] for q in pts], s=24, color=_REBAR,
                   edgecolors="white", linewidths=0.5, zorder=6)
    for pts in TR["bars"]:
        bar([P(x, y) for x, y in pts])      # point by point: foot + vertical in one path
    # end-on bars: left wall re-spaced (top 2'-0" @6, then @6 to the slab),
    # the curb-side wall and the mat as the sheet places them
    ys, y = [], 430.87
    while y < 430.87 + 24.0 * S_PT - 0.1:
        ys.append(y); y += 6.0 * S_PT
    while y < Y_SLAB + dH - 1.5:
        ys.append(y); y += 6.0 * S_PT
    # the wall is cut by the inlet pipe (sheet y 454.8 .. 474.6, riding with
    # the floor): no horizontal bar runs through the opening, so no dot there
    in_pipe = lambda yy: 454.76 + dH - 1.0 < yy < 474.57 + dH + 1.0
    ys = [yy for yy in ys if not in_pipe(yy)]
    xl = P(249.85, 0)[0]
    dots([(xl, yy * K) for yy in ys])
    dots([P(x, y) for x, y in TR["dots"] if x > 251.5])
    mat = sorted(x for x, y in TR["dots"] if y > 486.0)
    xs_bar = P(250.65, 0)[0] + 0.0     # the sheet's left vertical bar path (x 250.65)
    zone(ax, "wall_upper", xl, ys[1] * K, kind="dot", approach="left")
    lower = [yy for yy in ys if yy > 430.87 + 24.0 * S_PT]
    i = min(len(lower) - 1, max(0, len(lower) // 2 - 1))
    zone(ax, "wall_lower", xl, lower[i] * K, kind="dot", approach="left")
    # the vertical's run: the sheet draws the left bar line only above the
    # inlet crown (x 250.65, to y 455.4) and again as the foot stub below it
    # (x 251.73, y 474.4 .. 488.3, the mat level). The stub is the one run
    # that is drawn at every H and sits below every wall dot, so the 400
    # tag lands there (the 2026-11-06 reading: wall marks stack 501 / 402 /
    # 400 top-down on the left wall).
    zone(ax, "wall_perimeter", P(251.73, 0)[0], (481.0 + dH) * K, kind="vline", approach="left")
    c = len(mat) // 2
    zone(ax, "floor_across", *P((mat[c - 1] + mat[c]) / 2, 488.0), kind="hline", approach="below")
    zone(ax, "floor", *P(mat[-1], 487.19), kind="dot", approach="below")
    # -- dimensions, at the sheet's own positions ------------------------------------
    FS = 11.0
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    for x in (XLI, 289.58): _pl_ext(ax, [P(x, 426.4), P(x, 405.5)])
    _pl_dim_h(ax, P(XLI, 0)[0], P(289.58, 0)[0], 408.23 * K, "2'-10\"", fs=FS)
    _pl_dim_h(ax, P(266.39, 0)[0], P(XRI, 0)[0], 449.98 * K, "2'-0\"", fs=FS)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(P(x, 0)[0], (y1 + 1.5) * K), (P(x, 0)[0], (y1 + 20.0) * K)])
    yd = (y1 + 17.5) * K
    _pl_dim_h(ax, P(XLO, 0)[0], P(XLI, 0)[0], yd, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, P(XLI, 0)[0], P(XRI, 0)[0], yd, "3'-0\"", fs=FS)
    _pl_dim_h(ax, P(XRI, 0)[0], P(XRO, 0)[0], yd, T, hs_t, outside=True, fs=FS)
    xd = P(326.71, 0)[0]
    Yv = lambda y: P(0, y)[1]
    for y, xa in ((Y_SLAB, 299.6), (Y_BOT, 299.6), (478.95, 294.8), (Y_TOP, XRO + 1.5), (Y_GRADE, XRO + 1.5)):
        _pl_ext(ax, [P(xa, y), P(342.0, y)])
    _pl_dim_v(ax, xd, Yv(459.1), Yv(478.95), "6\" MAX", outside=True, side=1, fs=FS)
    _pl_dim_v(ax, xd, Yv(Y_SLAB), Yv(Y_BOT), "10\" MIN", side=1, fs=FS)
    xh = P(340.0, 0)[0]
    _pl_dim_v(ax, xh, Yv(Y_GRADE), Yv(Y_SLAB), f"H = {fmt_inches(h_in)}",
              _hs("y_dim_ft", label="H", value=_fmt_dim_value("y_dim_ft", h_ft)), side=1, fs=FS)
    _pl_dim_v(ax, xh, Yv(Y_TOP), Yv(Y_GRADE), "4\"", outside=True, side=-1, fs=FS)
    # -- slopes and the names the section needs -----------------------------------------
    for x, y, txt in ((283.0, 441.0, "1:1"), (278.5, 467.0, "1:1"), (276.0, 476.2, "1:12 MIN")):
        ax.text(*P(x, y), txt, fontsize=9.5, style="italic", color=_LABEL, ha="center", va="bottom",
                zorder=6, path_effects=_pl_halo())
    for x, y, txt, ha in ((228.0, 464.0, "INLET", "right"), (314.0, 471.5, "OUTLET", "left")):   # ride with the floor
        ax.text(P(x, 0)[0], (y + dH) * K, txt, fontsize=9.5, color=_LABEL, ha=ha, va="center",
                zorder=6, path_effects=_pl_halo())
    _pl_text(ax, *P(XLI - 16.0, 409.0), ["¼\" CHECKERED PL", "COVER AND FRAME"], ha="right", fs=10)
    _pl_leader(ax, P(XLI - 15.4, 412.2), P(XLI - 13.0, 412.2), P(XLI + 1.0, 429.0))
    _pl_text(ax, *P(XRO + 8.0, 409.0), ["CURB SUPPORT"], fs=10)
    _pl_leader(ax, P(XRO + 7.4, 411.0), P(XRO + 5.5, 411.0), P(296.0, 433.5))
    _pl_text(ax, *P(XLO - 7.0, Y_SLAB + 4.0), ["OPTIONAL", "CONST JT"], ha="right", fs=10)
    _pl_leader(ax, P(XLO - 6.4, Y_SLAB + 5.5), P(XLO - 4.5, Y_SLAB + 5.5), P(XLO - 1.0, Y_SLAB + 0.3))
    return _to_png(fig)


# ---- GOL Section G-G (D72A) -------------------------------------------------
# PROVISIONAL (2026-11-08), drawn from D72A page 228, Section G-G: the cut
# ALONG the curb through the Type 24 grate. Shared with the OL D-D drawing
# (same sheet, same conventions): the T | interior | T cut, the 10" Min slab,
# the vertical bar line with its 1'-0" foot, the mat over the feet, the U-bar
# corner symbol and the end-on wall horizontals. GOL-specific per the sheet:
# the 2'-11 3/8" interior (the engine's _GOL_BOX_L_INT, Type 24 grate
# direction), the grate seated on both walls, the 4:1 / 4:1 benching (D72F
# General Note 8, not dimensioned on the sheet, drawn schematic), no pipe and
# NO H dimension (G-G prints none). Which rows the cut shows comes from the
# engine's own geometry: "length" is this 2'-11 3/8" direction, so the in-page
# mat is BM2 (spans length), BM1 is end-on, and the walls cut here are the
# width walls (HWT/HWB dots). Not modelled, so not drawn as steel: the Note 2
# protection bar and the D74 curb support. Open items: GOL questions G1-G7
# in docs/ol_gol_inlet_dane_review.md.
_GOL_GRATE_THK_IN = 3.0      # drawn grate depth (illustrative, not dimensioned)
_GOL_BENCH_RISE_IN = 4.5     # drawn benching rise at the walls (schematic)


def _gol_section_gg_png(*, title: str, t_in: float, h_in: float,
                        top_sp_in: float = 6.0, below_sp_in: float = 6.0,
                        mat_sp_in: float = 5.0, zones: bool = True) -> bytes:
    """D72A Section G-G for the GOL, in inches. Reinforcement ink only where
    the sheet draws it; anchors sit on that ink (the OL D-D rules)."""
    from vistadetail.engine.rules.ol_gol_inlet_rules import _GOL_BOX_L_INT
    W, T = float(_GOL_BOX_L_INT), float(t_in)
    slab = _OS_SLAB_MIN_IN
    y_slab_top = slab
    y_top = slab + h_in                        # wall top = seat of the grate
    x_lo, x_li = 0.0, T
    x_ri, x_ro = T + W, 2 * T + W

    fig, ax = plt.subplots(figsize=(9.0, 9.0 * (y_top + 44) / (x_ro + 56)))
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_xlim(-22, x_ro + 34); ax.set_ylim(-34, y_top + 14)
    ax.set_title(title, fontsize=12, fontweight="bold", color=_TITLE_CLR, pad=8)
    lw_out, lw_bar = 2.2, 1.9

    # -- concrete outline: both walls full height, slab under ---------------
    outline = [(x_lo, 0), (x_ro, 0), (x_ro, y_top), (x_ri, y_top), (x_ri, y_slab_top),
               (x_li, y_slab_top), (x_li, y_top), (x_lo, y_top), (x_lo, 0)]
    ax.plot(*zip(*outline), color=_OUTLINE, lw=lw_out, solid_joinstyle="miter", zorder=3)
    for xa, xb in ((x_lo - 2, x_li + 2), (x_ri - 2, x_ro + 2)):       # optional const jt
        xs_ = [xa + k * (xb - xa) / 8 for k in range(9)]
        ys_ = [y_slab_top + (1.0 if k % 2 else -1.0) * 0.8 for k in range(9)]
        ax.plot(xs_, ys_, color=_OUTLINE, lw=1.0, zorder=3)

    # -- Type 24 grate seated on both walls (not steel, not in the barlist) --
    g = _GOL_GRATE_THK_IN
    ax.plot([x_li - 1.5, x_ri + 1.5, x_ri + 1.5, x_li - 1.5, x_li - 1.5],
            [y_top + g, y_top + g, y_top, y_top, y_top + g], color=_OUTLINE, lw=1.4, zorder=3)
    for xc in (x_li - 1.5, x_ri + 1.5):                     # face angles at the seats
        ax.plot([xc, xc], [y_top, y_top - 3.0], color=_OUTLINE, lw=1.2, zorder=3)
    ax.text((x_li + x_ri) / 2, y_top + g + 1.5, "TYPE 24 GRATE (TOP OF GRATE)", fontsize=8.5,
            color=_LABEL, ha="center", va="bottom", zorder=4)

    # -- 4:1 / 4:1 benching (schematic, D72F General Note 8) -----------------
    xm = (x_li + x_ri) / 2
    yb = y_slab_top + _GOL_BENCH_RISE_IN
    ax.plot([x_li, xm, x_ri], [yb, y_slab_top + 0.6, yb],
            color=_OUTLINE, lw=1.3, zorder=3)
    ax.text((x_li + xm) / 2, (yb + y_slab_top) / 2 + 1.6, "4:1", fontsize=8.5, color=_LABEL,
            ha="center", va="bottom", zorder=4)
    ax.text((xm + x_ri) / 2, (yb + y_slab_top) / 2 + 1.6, "4:1", fontsize=8.5, color=_LABEL,
            ha="center", va="bottom", zorder=4)

    # -- reinforcement (the sheet's ink only) --------------------------------
    y_mat = _OS_MAT_CLEAR_IN
    xb_l = x_lo + _OS_CLEAR_IN + 0.5
    xb_r = x_ro - _OS_CLEAR_IN - 0.5
    for xb, sgn in ((xb_l, 1), (xb_r, -1)):            # verticals with 1'-0" foot
        ax.plot([xb + sgn * 12.0, xb, xb], [y_mat, y_mat, y_top - _OS_CLEAR_IN],
                color=_REBAR, lw=lw_bar, zorder=5)
    y_mat = y_mat + 1.4                                 # mat ON TOP OF the feet
    ax.plot([x_lo + 3.0, x_ro - 3.0], [y_mat, y_mat], color=_REBAR, lw=lw_bar, zorder=5)
    for xc, sgn in ((xb_l, 1), (xb_r, -1)):            # top U-bar corner symbol
        yt = y_top - _OS_CLEAR_IN
        ax.plot([xc, xc + sgn * 1.6, xc + sgn * 3.2], [yt, yt - 1.8, yt], color=_REBAR, lw=1.3, zorder=5)

    def wall_dots(x):
        ys, y = [], y_top - _OS_CLEAR_IN - 1.5
        while y > y_top - _OS_TOP_ZONE_IN:
            ys.append(y); y -= top_sp_in
        while y > y_slab_top + 1.5:
            ys.append(y); y -= below_sp_in
        ax.scatter([x] * len(ys), ys, s=26, color=_REBAR, zorder=6)
        return ys
    left_dots = wall_dots(xb_l - 1.6); wall_dots(xb_r + 1.6)
    xs, x = [], x_li + 3.0
    while x <= x_ri - 3.0 + 0.1:
        xs.append(x); x += mat_sp_in
    ax.scatter(xs, [y_mat] * len(xs), s=26, color=_REBAR, zorder=6)

    # -- bar-mark anchors: every one a point of the steel just drawn ---------
    if zones:
        ld = left_dots
        upper = [y for y in ld if y > y_top - _OS_TOP_ZONE_IN]
        lower = [y for y in ld if y <= y_top - _OS_TOP_ZONE_IN]
        zone(ax, "wall_upper", xb_l - 1.6, upper[min(1, len(upper) - 1)], kind="dot", approach="left")
        zone(ax, "wall_lower", xb_l - 1.6, lower[len(lower) // 2], kind="dot", approach="left")
        # the vertical: on the bar line between two lower dots, above the lower tag
        k = max(0, len(lower) // 2 - 2)
        zone(ax, "wall_perimeter", xb_l, (lower[k] + lower[k + 1]) / 2, kind="vline", approach="left")
        zone(ax, "floor_across", (xs[1] + xs[2]) / 2, y_mat, kind="hline", approach="below")
        zone(ax, "floor", xs[-1], y_mat, kind="dot", approach="below")

    # -- dimensions (the sheet's: T | 2'-11 3/8" | T and the 10" Min slab) --
    def dim_h(xa, xb, y, txt, fs=_FS_T):
        ax.annotate("", (xa, y), (xb, y), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
        ax.text((xa + xb) / 2, y - 2.2, txt, ha="center", va="top", fontsize=fs,
                color=_LABEL, fontweight="bold")
    yd = -24.0
    for xa, xb, txt in ((x_lo, x_li, f"T = {_in8(T)}"), (x_li, x_ri, _in8(W)), (x_ri, x_ro, f"T = {_in8(T)}")):
        dim_h(xa, xb, yd, txt)
    for xg in (x_lo, x_li, x_ri, x_ro):
        ax.plot([xg, xg], [-1.5, yd - 1.5], color=_DIM, lw=0.6)
    xd = x_ro + 12.0
    for yg in (y_slab_top, 0.0):
        ax.plot([x_ro + 1.5, xd + 4.0], [yg, yg], color=_DIM, lw=0.6)
    ax.annotate("", (xd, 0.0), (xd, y_slab_top), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
    ax.text(xd + 1.8, y_slab_top / 2, "10\" Min", ha="left", va="center", fontsize=11,
            color=_LABEL, fontweight="bold")
    ax.text(x_ro + 2.0, y_top + 1.0, "PROVISIONAL\n(no H on D72A G-G)", fontsize=8,
            color=_LABEL, style="italic", ha="left", va="bottom", zorder=4)
    return _to_png(fig)


def _sect_gol_gg() -> bytes | None:
    """GOL Section G-G (D72A), from the sheet's own linework
    (web/d72a_ol_sections_trace.GG; 2026-11-13, replacing the hand-drawn
    _gol_section_gg_png page, which stays for its inch-frame anchor test).
    Live: T moves the wall faces, H opens a band in the wall run (the sheet
    prints no H on G-G; none is added -- the box height is on C-C's sheet
    E-E, still unregistered); end-on bars re-spaced from the rule spacings.
    Anchors: the 2026-11-08 reading -- wall_upper / wall_lower on the
    left-wall dots, wall_perimeter on the left bar line, floor_across on the
    mat run, floor on a mat dot."""
    from web.d72a_ol_sections_trace import GG as TR
    try:
        ext = float(_LIVE_PARAMS.get("ext_length_ft", 7.0))
        t_in = _ol_t_in(ext, _LIVE_PARAMS.get("wall_thick_in", 6.0))
        h_ft = float(_LIVE_PARAMS.get("y_dim_ft", 6.5))
    except (TypeError, ValueError):
        t_in, h_ft = 6.0, 6.5
    h_in = h_ft * 12.0
    XLO, XLI, XRI, XRO = 652.29, 658.62, 695.92, 702.24
    Y_FRAME, Y_SLAB, Y_BOT = 242.84, 287.65, 298.19
    S_PT = (XRI - XLI) / 35.375
    # the sheet draws the box at its own height; H is measured frame top to
    # slab top like the OS A-A (4" rim included in the sheet's 44.8 pt)
    H_SHEET = (Y_SLAB - Y_FRAME) / S_PT - 4.0
    dT = (t_in - 6.0) * S_PT
    dH = (h_in - H_SHEET) * S_PT
    Y_BAND = 276.5
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y > Y_BAND: y += dH
        return (x * K, y * K)
    def PP(pts):
        ys = [p[1] for p in pts]; xs = [p[0] for p in pts]
        if min(ys) < Y_BAND < max(ys) and max(xs) - min(xs) > 0.6:
            return [((x - dT if x < XLI - 0.05 else x + dT if x > XRI + 0.05 else x) * K,
                     (y + dH) * K) for x, y in pts]
        return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dT, Y_FRAME, Y_BOT + dH
    fig, ax = _pl_setup((x1 - x0 + 96) * K, (y1 - y0 + 58) * K, "SECTION G-G — TYPE GOL (D72A)")
    ax.set_xlim((x0 - 48) * K, (x1 + 48) * K); ax.set_ylim((y1 + 30) * K, (y0 - 28) * K)
    _pl_fill(ax, [P(XLO, 247.05), P(XLI, 247.05), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, 247.05),
                  P(XRO, 247.05), P(XRO, Y_BOT), P(XLO, Y_BOT)])
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 30 or max(ys) - min(ys) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    def dots(pts):
        ax.scatter([q[0] for q in pts], [q[1] for q in pts], s=24, color=_REBAR,
                   edgecolors="white", linewidths=0.5, zorder=6)
    for pts in TR["bars"]:
        # bars stretch point by point (the U-bar is foot + vertical in one path)
        ax.plot([P(x, y)[0] for x, y in pts], [P(x, y)[1] for x, y in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    def wall_dots(x_sheet, y0):
        # FINAL frame (sheet y with the H band already opened): the wall's bar
        # line straddles the band and is drawn moved by dH below it, so the
        # dots run on the same final y as that line
        ys, y = [], y0
        while y < y0 + 24.0 * S_PT - 0.1:
            ys.append(y); y += 6.0 * S_PT
        while y < Y_SLAB + dH - 1.5:
            ys.append(y); y += 6.0 * S_PT
        dots([(P(x_sheet, 0)[0], yy * K) for yy in ys])
        return ys
    left = wall_dots(654.72, 248.65); wall_dots(699.81, 248.65)
    mat = sorted(x for x, y in TR["dots"] if y > 290.0)
    dots([P(x, 292.17) for x in mat])
    xl = P(654.72, 0)[0]
    zone(ax, "wall_upper", xl, left[1] * K, kind="dot", approach="left")
    lower = [yy for yy in left if yy > 248.65 + 24.0 * S_PT]
    i = min(len(lower) - 1, max(0, len(lower) // 2 - 1))
    zone(ax, "wall_lower", xl, lower[i] * K, kind="dot", approach="left")
    # the vertical's run: the bar line's drawn extent is 248.47 .. 293.0 on
    # the sheet, i.e. 248.47 .. 293.0 + dH once the band is opened; pick a
    # run between two dots that lies inside that extent
    y_run = (lower[i + 1] + lower[i + 2]) / 2 if len(lower) > i + 2 else (lower[i] + lower[-1]) / 2
    zone(ax, "wall_perimeter", P(655.53, 0)[0], y_run * K, kind="vline", approach="left")
    c = len(mat) // 2
    zone(ax, "floor_across", *P((mat[c - 1] + mat[c]) / 2, 292.98), kind="hline", approach="below")
    zone(ax, "floor", *P(mat[-1], 292.17), kind="dot", approach="below")
    FS = 11.0
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    Xp = lambda x: P(x, 0)[0]
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(Xp(x), (y1 + 1.5) * K), (Xp(x), (y1 + 21.0) * K)])
    yd = (y1 + 19.0) * K
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), yd, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), yd, "2'-11⅜\"", fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), yd, T, hs_t, outside=True, fs=FS)
    Yv = lambda y: P(0, y)[1]
    # the sheet's own extension lines: 10" MIN at x 703.8..714.1, 5" MAX at x 715.5
    for y in (Y_SLAB, Y_BOT): _pl_ext(ax, [(Xp(XRO) + 15, Yv(y)), (Xp(714.1) + 25, Yv(y))])
    _pl_dim_v(ax, Xp(712.52), Yv(Y_SLAB), Yv(Y_BOT), "10\" MIN", outside=True, side=1, fs=FS)
    _pl_dim_v(ax, Xp(715.47), Y_FRAME * K, Yv(257.7), "5\" MAX", outside=True, side=1, fs=FS)
    _pl_ext(ax, [(Xp(724.31), Y_FRAME * K), (Xp(715.47) + 12, Y_FRAME * K)])
    _pl_ext(ax, [(Xp(XRO) + 15, Yv(257.7)), (Xp(715.47) + 12, Yv(257.7))])
    for x, y, txt in ((667.0, 278.0, "4:1"), (687.0, 278.0, "4:1")):
        ax.text(*P(x, y), txt, fontsize=9.5, style="italic", color=_LABEL, ha="center", va="bottom",
                zorder=6, path_effects=_pl_halo())
    _pl_text(ax, Xp(XLO) - 60, Yv(Y_SLAB) + 40, ["OPTIONAL", "CONST JT"], ha="right", fs=10)
    _pl_leader(ax, (Xp(XLO) - 54, Yv(Y_SLAB) + 52), (Xp(XLO) - 40, Yv(Y_SLAB) + 52), (Xp(XLO) - 2, Yv(Y_SLAB) + 3))
    _pl_text(ax, Xp(XLO) - 60, Y_FRAME * K - 70, ["TOP OF GRATE"], ha="right", fs=10)
    _pl_leader(ax, (Xp(XLO) - 54, Y_FRAME * K - 58), (Xp(XLO) - 40, Y_FRAME * K - 58), (Xp(XLI) + 40, Y_FRAME * K + 1))
    _pl_text(ax, Xp(XRO) + 60, Y_FRAME * K - 110, ["ADJACENT CURB"], fs=10)
    _pl_leader(ax, (Xp(XRO) + 54, Y_FRAME * K - 98), (Xp(XRO) + 40, Y_FRAME * K - 98), (Xp(710.0), Y_FRAME * K - 1))
    return _to_png(fig)


# ---- GOL Section C-C (D72A), PROVISIONAL 2026-11-08 ------------------------
# The cut through the box and the sloped channel extension, parallel to G-G
# (so the same 2'-11 3/8" box interior and the same WIDTH wall on the left).
# Like the OL Z-bar page it replaces nothing: the Type 16 floor Z-bar is drawn
# to the engine's own legs (zbar_dims) and the extension concrete is placed
# around it, so the page cannot disagree with the barlist. The sheet's L is
# NOT dimensioned: the run rule "L + 3" - 3'-3"" does not fit D72A's L (open
# question 1, docs/ol_gol_inlet_dane_review.md); L rides in the legend.
#
# Ink drawn is the sheet's C-C ink only: box mat (line + end-on dots), the
# left wall vertical with its 1'-0" foot and the wall dots, the right box
# wall vertical under the floor, the Z-bar line with the channel U-bars
# end-on beneath it, the top-slab dots and the end-wall bars.
# Tagged: the box rows exactly as on G-G (same cut direction), EZ on the
# sloped bar line, EU on the floor dots. NOT tagged: the top-slab dots and
# the end wall -- the sheet calls them "#5 @ 5 EACH WAY", the engine reads
# #4 @ 10 as the top slab (S400/S401) and the end-wall mat is a DRAFT row
# (S503/S504). Same question as OL B-B; Dane's call.
_GOL_CC_TOP_SLAB_IN = 6.0     # drawn top-slab depth; the sheet prints "Var"


def _gol_section_cc_png(*, title: str, t_in: float, h_in: float, ext_len_ft: float,
                        c_in: float = 20.0, top_sp_in: float = 5.0,
                        below_sp_in: float = 6.0, mat_sp_in: float = 5.0,
                        zones: bool = True) -> bytes | None:
    from vistadetail.engine.rules.ol_gol_inlet_rules import (
        _GOL_BOX_L_INT, _ZB_E_IN, zbar_dims)
    z = zbar_dims(ext_len_ft * 12.0, h_in, c_in)
    run, rise = z["run"], z["rise"]
    if run <= 0 or rise <= 0:
        return None                       # the engine emits no Z-bar either
    W, T = float(_GOL_BOX_L_INT), float(t_in)
    slab = _OS_SLAB_MIN_IN
    y_slab_top, y_top = slab, slab + h_in
    x_lo, x_li, x_ri, x_ro = 0.0, T, T + W, 2 * T + W
    cov = _OL_BAR_COVER_IN
    # the bar: E down the box wall, D up the floor, C up the end wall
    x_e = x_ro - cov
    y_lo = (slab - 6.0) + _ZB_LOW_DED_IN
    x_c, y_hi = x_e + run, y_lo + rise
    slope = rise / run
    x_ew_i = x_c - cov
    x_ew_o = x_ew_i + _OL_END_WALL_IN
    y_ts = y_top - _GOL_CC_TOP_SLAB_IN

    def floor_top(x):
        return y_lo + cov + slope * (x - x_e)

    def floor_bot(x):
        return floor_top(x) - _OL_FLOOR_SLAB_IN

    fig_w = x_ew_o + 44
    fig, ax = plt.subplots(figsize=(11.0, 11.0 * (y_top + 50) / fig_w))
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_xlim(-16, x_ew_o + 28); ax.set_ylim(-34, y_top + 12)
    ax.set_title(title, fontsize=12, fontweight="bold", color=_TITLE_CLR, pad=8)
    lw_out, lw_bar = 2.2, 1.9

    # -- concrete: box + extension, one outline ------------------------------
    outer = [(x_lo, 0), (x_ro, 0), (x_ro, floor_bot(x_ro)), (x_ew_o, floor_bot(x_ew_o)),
             (x_ew_o, y_top), (x_lo, y_top), (x_lo, 0)]
    ax.plot(*zip(*outer), color=_OUTLINE, lw=lw_out, solid_joinstyle="miter", zorder=3)
    inner = [(x_li, y_ts), (x_li, y_slab_top), (x_ri, y_slab_top), (x_ri, floor_top(x_ri)),
             (x_ew_i, floor_top(x_ew_i)), (x_ew_i, y_ts), (x_li, y_ts)]
    ax.plot(*zip(*inner), color=_OUTLINE, lw=lw_out, solid_joinstyle="miter", zorder=3)
    for xa, xb in ((x_lo - 2, x_li + 2), (x_ri - 2, x_ro + 2)):        # optional const jt
        xs_ = [xa + k * (xb - xa) / 8 for k in range(9)]
        ax.plot(xs_, [y_slab_top + (0.8 if k % 2 else -0.8) for k in range(9)],
                color=_OUTLINE, lw=1.0, zorder=3)
    # top of grate (Section G-G) as the sheet's dashed reference line
    y_tg = y_top - 2.0
    ax.plot([x_li, x_li + 0.55 * W], [y_tg - 10.0, y_tg - 10.0], color=_DIM, lw=0.9,
            ls=(0, (6, 4)), zorder=3)
    ax.text(x_li + 1.0, y_tg - 8.6, "TOP OF GRATE, SEE SECTION G-G", fontsize=7.5,
            color=_LABEL, ha="left", va="bottom", zorder=4)
    # the sheet's "2'-0" Min" from top of grate down to the floor at the box
    xg2 = x_ri - 3.0
    ax.annotate("", (xg2, floor_top(x_ri)), (xg2, y_tg - 10.0),
                arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
    ax.text(xg2 - 1.2, (floor_top(x_ri) + y_tg - 10.0) / 2, "2'-0\" Min", rotation=90,
            ha="right", va="center", fontsize=8.5, color=_LABEL, fontweight="bold")
    # 4:1 / 4:1 benching in the box (schematic, General Note 8)
    xm = (x_li + x_ri) / 2
    yb = y_slab_top + _GOL_BENCH_RISE_IN
    ax.plot([x_li, xm, x_ri], [yb, y_slab_top + 0.6, yb], color=_OUTLINE, lw=1.3, zorder=3)

    # -- box steel (the sheet's C-C ink) -------------------------------------
    y_mat = _OS_MAT_CLEAR_IN
    xb_l = x_lo + _OS_CLEAR_IN + 0.5
    xb_r = x_ro - _OS_CLEAR_IN - 0.5 - 1.6        # inside the Z-bar's E leg
    ax.plot([xb_l + 12.0, xb_l, xb_l], [y_mat, y_mat, y_top - _OS_CLEAR_IN],
            color=_REBAR, lw=lw_bar, zorder=5)
    ax.plot([xb_r - 12.0, xb_r, xb_r], [y_mat, y_mat, floor_bot(x_ro) - 1.0],
            color=_REBAR, lw=lw_bar, zorder=5)
    y_mat += 1.4                                  # mat on top of the feet
    ax.plot([x_lo + 3.0, x_ro - 3.0], [y_mat, y_mat], color=_REBAR, lw=lw_bar, zorder=5)
    yt = y_top - _OS_CLEAR_IN                     # top U corner symbol
    ax.plot([xb_l, xb_l + 1.6, xb_l + 3.2], [yt, yt - 1.8, yt], color=_REBAR, lw=1.3, zorder=5)
    ys, y = [], y_top - _OS_CLEAR_IN - 1.5
    while y > y_top - _OS_TOP_ZONE_IN:
        ys.append(y); y -= top_sp_in
    while y > y_slab_top + 1.5:
        ys.append(y); y -= below_sp_in
    left_dots = ys
    ax.scatter([xb_l - 1.6] * len(ys), ys, s=26, color=_REBAR, zorder=6)
    xs, x = [], x_li + 3.0
    while x <= x_ri - 3.0 + 0.1:
        xs.append(x); x += mat_sp_in
    ax.scatter(xs, [y_mat] * len(xs), s=26, color=_REBAR, zorder=6)

    # -- extension steel -----------------------------------------------------
    pts = [(x_e, y_lo - _ZB_E_IN), (x_e, y_lo), (x_c, y_hi), (x_c, y_hi + c_in)]
    ax.plot(*zip(*pts), color=_REBAR, lw=2.6, solid_joinstyle="miter", zorder=6)
    n = max(2, int(math.hypot(run, rise) // 5.0))
    fdots = [(x_e + k / n * run, y_lo + k / n * rise - 2.4) for k in range(1, n)]
    ax.scatter(*zip(*fdots), s=22, color=_REBAR, zorder=6)
    tdots, x = [], x_li + 2.5                    # top slab, untagged
    while x <= x_ew_i - 1.0:
        tdots.append(x); x += 5.0
    ax.scatter(tdots, [y_top - _OS_CLEAR_IN] * len(tdots), s=18, color=_REBAR, zorder=6)
    xw = x_ew_o - cov                            # end wall, untagged
    ax.plot([xw, xw], [floor_bot(xw) + 2.0, y_top - _OS_CLEAR_IN], color=_REBAR, lw=1.4, zorder=5)
    ew, y = [], y_top - _OS_CLEAR_IN - 4.0
    while y > floor_top(x_ew_i) + 1.0:
        ew.append(y); y -= 5.0
    ax.scatter([xw - 1.4] * len(ew), ew, s=18, color=_REBAR, zorder=6)
    ax.text(x_ew_o + 2.0, y_top - 3.0, "#5 @ 5 EACH WAY\n(sheet; not tagged —\nsee Dane question)",
            fontsize=7.5, color=_LABEL, ha="left", va="top", style="italic", zorder=4)

    # -- anchors -------------------------------------------------------------
    if zones:
        upper = [y for y in left_dots if y > y_top - _OS_TOP_ZONE_IN]
        lower = [y for y in left_dots if y <= y_top - _OS_TOP_ZONE_IN]
        zone(ax, "wall_upper", xb_l - 1.6, upper[min(1, len(upper) - 1)], kind="dot", approach="left")
        zone(ax, "wall_lower", xb_l - 1.6, lower[len(lower) // 2], kind="dot", approach="left")
        k = max(0, len(lower) // 2 - 2)
        zone(ax, "wall_perimeter", xb_l, (lower[k] + lower[k + 1]) / 2, kind="vline", approach="left")
        zone(ax, "floor_across", (xs[1] + xs[2]) / 2, y_mat, kind="hline", approach="below")
        zone(ax, "floor", xs[len(xs) // 2], y_mat, kind="dot", approach="below")
        f = 0.62
        zone(ax, "ext_floor_slope", x_e + f * run, y_lo + f * rise, kind="hline",
             approach="above", segment=(x_e, y_lo, x_c, y_hi))
        fx, fy = fdots[max(0, len(fdots) // 4)]
        zone(ax, "ext_floor_dots", fx, fy, kind="dot", approach="below")

    # -- dimensions ----------------------------------------------------------
    def dim_h(xa, xb, y, txt, fs=_FS_T):
        ax.annotate("", (xa, y), (xb, y), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
        ax.text((xa + xb) / 2, y - 2.2, txt, ha="center", va="top", fontsize=fs,
                color=_LABEL, fontweight="bold")
    yd = -12.0
    for xa, xb, txt in ((x_lo, x_li, f"T = {_in8(T)}"), (x_li, x_ri, _in8(W)),
                        (x_ri, x_ro, f"T = {_in8(T)}")):
        dim_h(xa, xb, yd, txt)
    for xg in (x_lo, x_li, x_ri, x_ro):
        ax.plot([xg, xg], [-1.5, yd - 1.5], color=_DIM, lw=0.6)
    yz = -26.0
    dim_h(x_e, x_c, yz, f"Z-bar run = L + 3\" - 3'-3\" = {fmt_inches(run)}", fs=9)
    for xg in (x_e, x_c):
        ax.plot([xg, xg], [yz - 1.5, (y_lo - _ZB_E_IN - 1.0) if xg == x_e else floor_bot(xg) - 1.0],
                color=_DIM, lw=0.6, ls=(0, (3, 3)))
    xk = x_ew_o + 9.0
    ax.annotate("", (xk, y_lo), (xk, y_hi), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
    ax.text(xk + 1.8, (y_lo + y_hi) / 2, f"K = H + 6\" - 2'-3\" - 20\"\n= {fmt_inches(rise)}",
            ha="left", va="center", fontsize=8.5, color=_LABEL, fontweight="bold")
    for yg, xa in ((y_lo, x_e), (y_hi, x_c)):
        ax.plot([xa, xk + 1.5], [yg, yg], color=_DIM, lw=0.5, ls=(0, (3, 3)))
    ax.text(x_ro + 2.5, y_lo - _ZB_E_IN / 2 - 1.0, f"E = {fmt_inches(_ZB_E_IN)}\n(15\" Min, Note 5)",
            ha="left", va="center", fontsize=8, color=_LABEL, zorder=7)
    ax.text(x_c - 2.0, y_hi + c_in / 2, f"C = {fmt_inches(c_in)}", ha="right", va="center",
            fontsize=8.5, color=_LABEL, zorder=7)
    xd = -8.0
    ax.annotate("", (xd, 0.0), (xd, y_slab_top), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
    ax.text(xd - 1.5, y_slab_top / 2, "10\" Min", ha="right", va="center", fontsize=9,
            color=_LABEL, fontweight="bold")
    ax.text(x_li + 1.0, y_top + 2.0,
            f"PROVISIONAL — L = {_in8(ext_len_ft * 12.0)} (plan); Z-bar per engine, DRAFT",
            fontsize=8, color=_LABEL, style="italic", ha="left", va="bottom", zorder=4)
    return _to_png(fig)


_ZB_LOW_DED_IN = 20.0      # the Z-bar's low bend sits 20" over the rise reference


def _sect_gol_cc(*, top: bool = False) -> bytes | None:
    """GOL Section C-C (D72A) from the sheet's own linework (2026-11-14,
    owner: "Redraw both"; replacing the engine-drawn PROVISIONAL page):
    the box across the 2'-11 3/8" interior with the sloped channel. Live:
    T moves the box walls, H stretches the box (the channel floor's low end
    rides down with it, its high end stays at the end wall -- the engine's
    K = H + 6" - 2'-3" - 20" grows the same way), L stretches the channel.
    The Type 16 Z-bar is the sheet's own bar with the engine's E and C legs,
    and K / the Z-bar run print the engine's values (zbar_dims), so the
    page and the barlist cannot disagree. Anchors keep the 2026-11-08
    reading: 501 / 402 on the left-wall dots, 400 on its bar line, the mat
    run and a mat dot, EZ on the Z-bar slope, EU on a channel dot.

    ``top``: the GOL Inlet Top -- the same cut stopped at the top of the
    existing box with a break line (D72A draws no separate top). The box is
    the sheet's and the cut moves up to the top's height (stretched only when
    the top is taller than the sheet's box); the channel keeps the sheet's
    L and depth, its floor running on into the break. No slab, mat, Z-bar,
    channel steel or their dimensions: the top's list is the box walls only."""
    from web.d72a_gol_cc_trace import GOLCC as TR
    from vistadetail.engine.rules.ol_gol_inlet_rules import zbar_dims, _ZB_E_IN
    if top:
        try:
            t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
            h_ft = float(_LIVE_PARAMS.get("wall_height_ft", 2.0))
        except (TypeError, ValueError):
            t_in, h_ft = 6.0, 2.0
        ext, c_in = 7.0, 20.0             # the sheet's channel, not an input of the top
        z = {"run": 1.0, "rise": 1.0, "d": 1.0}
    else:
        ext, t_in, h_ft, c_in = _ol_live()
        z = zbar_dims(ext * 12.0, h_ft * 12.0, c_in)
        if z["run"] <= 0 or z["rise"] <= 0:
            return None                   # the engine emits no Z-bar either
    XLO, XLI, XRI, XRO, XEI, XEO = 475.25, 481.58, 518.87, 525.20, 576.47, 582.79
    Y_TOP, Y_SLAB, Y_BOT, BAND = 256.84, 315.35, 325.90, 293.0
    LOW, HIGH = (522.59, 298.02), (579.92, 284.44)        # the Z-bar's two bends
    S = (XRI - XLI) / 35.375
    dT = t_in * S - (XLI - XLO)
    if top:
        h_draw = max(h_ft * 12.0, 24.0)
        dH = max(h_draw * S - (Y_SLAB - Y_TOP), 0.0)      # never shrink: the cut moves instead
        Y_CUT = Y_TOP + h_draw * S if dH <= 0.0 else Y_SLAB
    else:
        dH = max(h_ft * 12.0 * S - (Y_SLAB - Y_TOP), -10.0)
    kL = max(0.2, (ext * 12.0 * S - dT - (XRO - XLI)) / (XEI - XRO))
    K = 10.0

    def P(x, y):
        if x > XRO + 0.05:
            x = XRO + (x - XRO) * kL
        if x < XLI - 0.05:
            x -= dT
        elif x > XRI + 0.05:
            x += dT
        if y > BAND:
            y += dH
        return (x * K, y * K)

    def dotmap(x, y):
        # channel U-bars along the slope: the drop shrinks to nothing at the end wall
        if LOW[0] - 0.5 < x < HIGH[0] + 0.5 and y > 283.0 and abs(x - 522.77) > 0.3:
            f = min(1.0, max(0.0, (x - LOW[0]) / (HIGH[0] - LOW[0])))
            return (P(x, 0.0)[0], (y + dH * (1.0 - f)) * K)
        return P(x, y)

    def PP(p):
        q = [P(*a) for a in p]
        if len(p) == 6 and abs(p[0][0] - 521.97) < 0.1:       # the Z-bar: engine E and C legs
            q[0] = (q[0][0], q[1][1] + _ZB_E_IN * S * K)
            q[-1] = (q[-1][0], q[-2][1] - c_in * S * K)
        return q
    if top:
        return _sect_gol_cc_top(TR, P, PP, t_in, h_ft, Y_CUT, dH, S, K,
                                (XLO, XLI, XRI, XRO, XEI, XEO), (Y_TOP, Y_SLAB, BAND))
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    lv = _fmt_dim_value("ext_length_ft", ext)
    hv = _fmt_dim_value("y_dim_ft", h_ft)
    xl_, xh_ = P(*LOW)[0] / K, P(*HIGH)[0] / K           # bends, mapped (for the engine dims)
    ylo, yhi = P(*LOW)[1] / K, P(*HIGH)[1] / K
    inv = lambda X: X                                      # dims below take mapped x where noted
    dims = (
        ("h", XLI, XEI, 239.6, f"L = {fmt_inches(ext * 12.0)}", _hs("ext_length_ft", label="L", value=lv),
         _g2_e(((XLI, 238.0), (XLI, 262.0)), ((XEI, 238.0), (XEI, 262.0))), dict(fs=10.5, drag=True)),
        ("h", XEI, XEO, 239.6, '6"', None, _g2_e(((XEO, 238.0), (XEO, 256.0))), dict(outside=True, fs=9.5)),
        ("v", Y_TOP, 282.20, 593.6, "2'-0\"", None,
         _g2_e(((584.0, Y_TOP), (595.2, Y_TOP)), ((578.0, 282.2), (595.2, 282.2))), dict(side=1, fs=9.5)),
        ("v", 270.4, 295.85, 514.4, "2'-0\" MIN", None,
         _g2_e(((506.0, 295.85), (518.5, 295.85)),), dict(side=-1, fs=9.0)),
        ("v", 302.3, Y_SLAB, 537.1, '15" MIN', None,
         _g2_e(((523.5, 302.3), (538.7, 302.3)), ((526.0, Y_SLAB), (538.7, Y_SLAB))), dict(side=1, fs=9.0)),
        ("v", Y_TOP, Y_SLAB, 463.0, f"H = {fmt_inches(h_ft * 12.0)}", _hs("y_dim_ft", label="H", value=hv),
         _g2_e(((461.4, Y_TOP), (474.0, Y_TOP)), ((461.4, Y_SLAB), (474.0, Y_SLAB))), dict(side=-1, fs=10.5, drag=True)),
        ("v", Y_SLAB, Y_BOT, 463.0, '10" MIN', None, _g2_e(((461.4, Y_BOT), (474.0, Y_BOT))),
         dict(side=-1, outside=True, fs=9.0)),
        ("h", XLO, XLI, 346.0, f"T = {T}", hs_t,
         _g2_e(((XLO, 327.5), (XLO, 347.6)), ((XLI, 316.9), (XLI, 347.6))), dict(outside=True, fs=10.0)),
        ("h", XLI, XRI, 346.0, "2'-11 3/8\"", None, (), dict(fs=10.0)),
        ("h", XRI, XRO, 346.0, T, hs_t,
         _g2_e(((XRI, 316.9), (XRI, 347.6)), ((XRO, 327.5), (XRO, 347.6))), dict(outside=True, fs=10.0)),
    )
    names = ((["TOP OF GRATE"], (530.0, 266.0), (529.0, 268.6), (521.0, 270.4)),
             (["OPTIONAL", "CONST JT"], (530.0, 318.2), (529.5, 319.4), (523.5, 316.0)))
    zones = (("wall_upper", "dot", (477.68, 264.56), "left", None),
             ("wall_lower", "dot", (477.68, 299.95), "left", None),
             ("wall_perimeter", "vline", (478.49, 305.0), "left", None),
             ("floor_across", "hline", (497.0, 320.68), "below", None),
             ("floor", "dot", (509.77, 319.87), "below", None))
    png_extra = []

    def extra(ax):
        # the top-of-grate line, the 4:1 invert, and the engine's K and run on the Z-bar's bends
        _pl_ln(ax, [P(483.0, 270.4), P(531.0, 270.4)], _PL_HID, ls=_PL_DASH)
        for x_, y_ in ((490.5, 301.0), (509.5, 301.0)):
            ax.text(*P(x_, y_), "4:1", ha="center", va="bottom", fontsize=9, color=_LABEL,
                    zorder=6, path_effects=_pl_halo())
        xk = P(XEO, 0)[0] + 16.0 * K
        for yy in (yhi, ylo):
            _pl_ext(ax, [(xh_ * K if yy == yhi else xl_ * K, yy * K), (xk + 1.6 * K, yy * K)])
        _junc_fixed(_pl_dim_v, ax, xk, yhi * K, ylo * K,
                    f"K = H + 6\" - 2'-3\" - 20\" = {fmt_inches(z['rise'])}", spot=None, side=1, fs=9.5)
        yr = P(0, 336.0)[1]
        for xx in (xl_, xh_):
            _pl_ext(ax, [(xx * K, (ylo if xx == xl_ else yhi) * K + 1.0 * K), (xx * K, yr + 1.6 * K)])
        _junc_fixed(_pl_dim_h, ax, xl_ * K, xh_ * K, yr,
                    f"H = L + 3\" - 3'-3\" = {fmt_inches(z['run'])}", spot=None, fs=9.5)
        # D, the sloped leg, by the barlist's rule: D = sqrt(H^2 + K^2), whole inch up
        (ax_, ay_), (bx_, by_) = (xl_ * K, ylo * K), (xh_ * K, yhi * K)
        dx_, dy_ = bx_ - ax_, by_ - ay_
        Ln = math.hypot(dx_, dy_) or 1.0
        nx_, ny_ = -dy_ / Ln, dx_ / Ln                        # the outside of the slope
        off = 11.0 * K
        p0 = (ax_ + nx_ * off, ay_ + ny_ * off); p1 = (bx_ + nx_ * off, by_ + ny_ * off)
        for (qx, qy), (rx, ry) in (((ax_, ay_), p0), ((bx_, by_), p1)):
            _pl_ext(ax, [(qx + nx_ * 3.0 * K, qy + ny_ * 3.0 * K), (rx + nx_ * 1.6 * K, ry + ny_ * 1.6 * K)])
        ax.annotate("", xy=p0, xytext=p1, zorder=4,
                    arrowprops=dict(arrowstyle="<|-|>", color=_DIM, lw=_PL_THIN,
                                    mutation_scale=9, shrinkA=0, shrinkB=0))
        ang = math.degrees(math.atan2(-dy_, dx_))
        mx, my = (p0[0] + p1[0]) / 2 + nx_ * 1.8 * K, (p0[1] + p1[1]) / 2 + ny_ * 1.8 * K
        ax.text(mx, my, f"D = \u221a(H\u00b2 + K\u00b2) = {fmt_inches(math.ceil(z['d']))}",
                rotation=ang, rotation_mode="anchor", ha="center", va="top", fontsize=9.5,
                color=_LABEL, fontweight="bold", zorder=6, path_effects=_pl_halo())
        cx, cy = P(580.54, 0)[0], (yhi - c_in * S / 2.0) * K
        _hot(ax, cx - 1.6 * K, cy, f"C = {fmt_inches(c_in)}",
             _hs("zbar_c_in", label="Z-bar C", value=str(int(c_in))),
             ha="right", va="center", fontsize=9.5, color=_LABEL, zorder=7, path_effects=_pl_halo())
        f = 0.30
        zone(ax, "ext_floor_slope", (xl_ + f * (xh_ - xl_)) * K, (ylo + f * (yhi - ylo)) * K,
             kind="hline", approach="above", segment=(xl_ * K, ylo * K, xh_ * K, yhi * K))
        mid = (548.9, 292.73)
        zone(ax, "ext_floor_dots", *dotmap(*mid), kind="dot", approach="below")
    return _g2_sheet_png("GOLCC", "SECTION C-C — TYPE GOL (D72A)", P, TR=TR, dotmap=dotmap, PP=PP,
                         dims=dims, names=names, zones=zones, cols=((477.68, 9.78),),
                         pad=(30, 70, 30, 34), post=extra)


def _sect_gol_cc_top(TR, P, PP, t_in, h_ft, Y_CUT, dH, S, K, xs, ys) -> bytes:
    """The GOL Inlet Top's C-C page (see _sect_gol_cc, ``top``). Everything
    the whole unit's page carries below the cut is dropped before the replay:
    the Z-bar, the mat bar and its hooks, the channel steel (none of it is in
    a top's list); the dots below the band are re-run from the band's last
    dot down to the cut so the below-top tag has a bar to land on."""
    XLO, XLI, XRI, XRO, XEI, XEO = xs
    Y_TOP, Y_SLAB, BAND = ys
    X_DOT, PITCH = 477.68, 9.78                            # the left wall's dot column
    y_band = Y_TOP + 24.0 * S                              # the plan's 2'-0" band
    bars = [p for p in TR["bars"]
            if not (len(p) == 6 and abs(p[0][0] - 521.97) < 0.1)      # the Z-bar
            and min(q[1] for q in p) < Y_SLAB - 10.0]                  # the mat and its hooks
    dots = [(x, y) for x, y in TR["dots"] if x < XRO + 0.5 and y < y_band + 0.5]
    lines = [p for p in TR["lines"]
             if not (min(q[1] for q in p) > BAND and min(q[0] for q in p) > XLI - 0.5
                     and max(q[0] for q in p) < XRI + 0.5)]            # the floor benching
    cut_c = P(XLO, Y_CUT)[1]
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    hv = _fmt_dim_value("wall_height_ft", h_ft)
    yd = Y_CUT + 20.0
    dims = (
        ("v", Y_TOP, 282.20, 593.6, "2'-0\"", None,
         _g2_e(((584.0, Y_TOP), (595.2, Y_TOP)), ((578.0, 282.2), (595.2, 282.2))), dict(side=1, fs=9.5)),
        ("v", Y_TOP, Y_CUT, 463.0, f"H = {fmt_inches(h_ft * 12.0)}", _hs("wall_height_ft", label="H", value=hv),
         _g2_e(((461.4, Y_TOP), (474.0, Y_TOP))), dict(side=-1, fs=10.5, open_end=True)),
        ("h", XLO, XLI, yd, f"T = {T}", hs_t,
         _g2_e(((XLO, Y_CUT + 1.5), (XLO, yd + 1.6)), ((XLI, Y_CUT + 1.5), (XLI, yd + 1.6))), dict(outside=True, fs=10.0)),
        ("h", XLI, XRI, yd, _top_interior(field="int_length_ft") or "2'-11 3/8\"", None, (), dict(fs=10.0)),
        ("h", XRI, XRO, yd, T, hs_t,
         _g2_e(((XRI, Y_CUT + 1.5), (XRI, yd + 1.6)), ((XRO, Y_CUT + 1.5), (XRO, yd + 1.6))), dict(outside=True, fs=10.0)),
    )
    names = ((["TOP OF GRATE"], (530.0, 266.0), (529.0, 268.6), (521.0, 270.4)),
             (["TOP OF", "EXISTING BOX"], (XLO - 30.0, Y_CUT + 4.0), (XLO - 10.5, Y_CUT + 6.0), (XLO - 0.3, Y_CUT + 0.4)))

    def extra(ax):
        _pl_ln(ax, [P(483.0, 270.4), P(531.0, 270.4)], _PL_HID, ls=_PL_DASH)
        # the below-band dots, re-run from the band to the cut
        x_c = P(X_DOT, 0.0)[0]
        band_last = max(y for x, y in dots if abs(x - X_DOT) < 0.8)
        run, y = [], band_last + PITCH
        while P(X_DOT, y)[1] < cut_c - 2.0 * K:
            run.append(y); y += PITCH
        for yy in run:
            ax.add_patch(plt.Circle((x_c, P(X_DOT, yy)[1]), 0.62 * K, fc=_REBAR, ec="none", zorder=6))
        low = run[len(run) // 2] if run else band_last     # on the band-line dot when only the band fits
        zone(ax, "wall_lower", x_c, P(X_DOT, low)[1], kind="dot", approach="left")
        col = sorted(y for x, y in dots if abs(x - X_DOT) < 0.8) + run
        y_run = (col[-2] + col[-1]) / 2.0
        zone(ax, "wall_perimeter", P(478.49, 0.0)[0], P(478.49, y_run)[1], kind="vline", approach="left")
    zones = (("wall_upper", "dot", (X_DOT, 264.56), "left", None),)
    TR2 = dict(TR, bars=bars, dots=dots, lines=lines)
    return _g2_sheet_png("GOLCC", "SECTION C-C — TYPE GOL TOP (D72A)", P, TR=TR2, PP=PP,
                         dims=dims, names=names, zones=zones, cols=(),
                         extent=(P(XLO, 0.0)[0] / K, P(XEO, 0.0)[0] / K,
                                 Y_TOP, (P(XLO, Y_CUT)[1] / K) + 24.0),
                         pad=(30, 70, 30, 34), post=extra,
                         cut=(Y_CUT, XLO, XRO, ((XLO + XLI) / 2, (XRI + XRO) / 2)))


def _sect_gol_ff() -> bytes | None:
    """D72A prints ONE Section F-F, cut from both the OL and the GOL plan: the
    traced OL page serves the GOL extension unchanged (same 2'-0" channel,
    same T-by-L rule)."""
    return _sect_ol_ff(title="SECTION F-F — TYPE GOL (D72A)")


# ---- OL Section B-B (D72A): the extension floor Z-bar ------------------------
# The longitudinal cut through the box and the sloped extension. Drawn for one
# bar: the Type 16 floor Z-bar (EZ), which lives here and NOT on D-D. Every
# position of the bar comes from the engine (ol_gol_inlet_rules.zbar_dims), so
# the drawing cannot disagree with the barlist; the concrete is placed around
# it. Vertical frame: the rise rule "H + 6" - 2'-3" - 20"" fixes the low bend
# 20" above a reference 6" under the box slab top (so the top of the structure
# is slab top + H, as on D-D) and the high bend 2'-3" below the top.
# L itself is NOT dimensioned: the run rule "L + 3" - 3'-3"" does not fit
# D72A's L (box outer face to extension end) -- open question 1 in
# docs/ol_gol_inlet_dane_review.md -- so the page dimensions the bar's own
# run and rise instead of drawing an L that contradicts it.
_OL_FLOOR_SLAB_IN = 7.0      # sloped extension floor, "7"" on B-B
_OL_END_WALL_IN = 6.0        # "6"" end wall
_OL_BAR_COVER_IN = 2.0


def _ol_section_bb_png(*, title: str, t_in: float, h_in: float, ext_len_ft: float,
                       c_in: float = 20.0, h_ft: float | None = None,
                       zones: bool = True) -> bytes | None:
    """D72A Section B-B for the OL, in inches: box outline + the sloped
    extension, with the Type 16 floor Z-bar drawn to its engine dimensions."""
    from vistadetail.engine.rules.ol_gol_inlet_rules import zbar_dims, _ZB_E_IN
    z = zbar_dims(ext_len_ft * 12.0, h_in, c_in)
    run, rise = z["run"], z["rise"]
    if run <= 0 or rise <= 0:
        return None                       # the engine emits no Z-bar either
    W, T = 42.0, float(t_in)              # OL box interior 3'-6" (Section B-B)
    slab = _OS_SLAB_MIN_IN
    y_ref = slab - 6.0                    # rise reference: 6" under the slab top
    y_slab_top = slab
    y_top = y_slab_top + h_in
    x_lo, x_li, x_ri, x_ro = 0.0, T, T + W, 2 * T + W

    # the bar: E down the box wall, D up the floor, C up the end wall
    x_e = x_ro - _OL_BAR_COVER_IN
    y_lo = y_ref + 20.0
    x_c, y_hi = x_e + run, y_lo + rise
    pts = [(x_e, y_lo - _ZB_E_IN), (x_e, y_lo), (x_c, y_hi), (x_c, y_hi + c_in)]
    # concrete placed around the bar
    x_ew_i = x_c - _OL_BAR_COVER_IN       # end wall inner face
    x_ew_o = x_ew_i + _OL_END_WALL_IN
    slope = rise / run
    def floor_top(x):                     # floor surface: bar + cover, on the slope
        return y_lo + _OL_BAR_COVER_IN + slope * (x - x_e)
    def floor_bot(x):
        return floor_top(x) - _OL_FLOOR_SLAB_IN
    top_slab = 6.0

    fig_w = x_ew_o + 40
    fig, ax = plt.subplots(figsize=(11.0, 11.0 * (y_top + 46) / fig_w))
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_xlim(-14, x_ew_o + 26); ax.set_ylim(-30, y_top + 12)
    ax.set_title(title, fontsize=12, fontweight="bold", color=_TITLE_CLR, pad=8)
    lw_out = 2.2

    # -- box (outline only; its steel is on Section D-D) -------------------
    ax.plot([x_lo, x_ro], [0, 0], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_lo, x_lo], [0, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_li, x_li], [y_slab_top, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_li, x_ri], [y_slab_top, y_slab_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ri, x_ri], [y_slab_top, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ro, x_ro], [0, floor_bot(x_ro)], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_lo, x_li], [y_top, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.text((x_li + x_ri) / 2, (y_slab_top + y_top) / 2, "BOX\n(steel: Section D-D)",
            ha="center", va="center", fontsize=9, color=_LABEL, style="italic", zorder=4)
    # -- extension: top slab, sloped floor, end wall ------------------------
    ax.plot([x_ri, x_ew_o], [y_top, y_top], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ro, x_ew_i], [y_top - top_slab, y_top - top_slab], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ro, x_ro], [floor_top(x_ro), y_top - top_slab], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ro, x_ew_i], [floor_top(x_ro), floor_top(x_ew_i)], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ro, x_ew_o], [floor_bot(x_ro), floor_bot(x_ew_o)], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ew_i, x_ew_i], [floor_top(x_ew_i), y_top - top_slab], color=_OUTLINE, lw=lw_out, zorder=3)
    ax.plot([x_ew_o, x_ew_o], [floor_bot(x_ew_o), y_top], color=_OUTLINE, lw=lw_out, zorder=3)

    # -- the Type 16 Z-bar ----------------------------------------------------
    ax.plot(*zip(*pts), color=_REBAR, lw=2.6, solid_joinstyle="miter", zorder=6)
    # transverse floor bars end-on, @5" along the slope (drawn, not tagged here)
    n = max(2, int(math.hypot(run, rise) // 5.0))
    for k in range(1, n):
        f = k / n
        ax.scatter([x_e + f * run], [y_lo + f * rise - 2.4], s=9, color=_REBAR, zorder=6)
    if zones:
        f = 0.30                          # clear of the D label (at 0.72)
        zone(ax, "ext_floor_slope", x_e + f * run, y_lo + f * rise, kind="hline",
             approach="above", segment=(x_e, y_lo, x_c, y_hi))

    # -- dimensions: the bar's own, with their rules ---------------------------
    def dim(p0, p1, txt, off, side):
        ax.annotate("", p0, p1, arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
        ax.text((p0[0] + p1[0]) / 2 + off[0], (p0[1] + p1[1]) / 2 + off[1], txt,
                ha=side, va="center", fontsize=9, color=_LABEL, fontweight="bold")
    yd = -14.0
    dim((x_e, yd), (x_c, yd), f"H = L + 3\" - 3'-3\" = {fmt_inches(run)}", (0, -3.5), "center")
    for xg in (x_e, x_c):
        ax.plot([xg, xg], [yd - 1.5, y_lo - _ZB_E_IN - 1.0 if xg == x_e else floor_bot(xg) - 1.0],
                color=_DIM, lw=0.6)
    xk = x_ew_o + 8.0
    dim((xk, y_lo), (xk, y_hi), f"K = H + 6\" - 2'-3\" - 20\"\n= {fmt_inches(rise)}", (1.8, 0), "left")
    for yg in (y_lo, y_hi):
        ax.plot([x_c if yg == y_hi else x_e, xk + 1.5], [yg, yg], color=_DIM, lw=0.5, ls=(0, (3, 3)))
    ax.text(x_ro + 2.5, y_lo - _ZB_E_IN / 2 - 2.0, f"E = {fmt_inches(_ZB_E_IN)}\n(Note 5 lap)",
            ha="left", va="center", fontsize=8.5, color=_LABEL, zorder=7)
    ax.text(x_c - 2.0, y_hi + c_in / 2, f"C = {fmt_inches(c_in)}", ha="right", va="center",
            fontsize=8.5, color=_LABEL, zorder=7)
    d_txt = f"D = \u221a(H\u00b2 + K\u00b2) = {fmt_inches(math.ceil(z['d']))}"
    ang = math.atan(slope)
    nx, ny = -math.sin(ang), math.cos(ang)          # unit normal, above the bar
    ax.text(x_e + 0.72 * run + 4.5 * nx, y_lo + 0.72 * rise + 4.5 * ny, d_txt,
            ha="center", va="bottom", fontsize=9, color=_LABEL, fontweight="bold",
            rotation=math.degrees(ang), rotation_mode="anchor", zorder=7)
    if h_ft is not None:
        ax.annotate("", (-8.0, y_slab_top), (-8.0, y_top), arrowprops=dict(arrowstyle="<->", lw=0.9, color=_DIM))
        ax.text(-9.5, (y_slab_top + y_top) / 2, f"H = {fmt_inches(h_in)}", ha="right",
                va="center", fontsize=_FS_DIM, color=_LABEL, fontweight="bold")
    return _to_png(fig)


def _ol_live() -> tuple[float, float, float, float]:
    """(L ft, T in, H ft, Z-bar C in) for the OL pages, engine-consistent."""
    try:
        ext = float(_LIVE_PARAMS.get("ext_length_ft", 7.0))
        t_in = _ol_t_in(ext, _LIVE_PARAMS.get("wall_thick_in", 6.0))
        h_ft = float(_LIVE_PARAMS.get("y_dim_ft", 6.5))
        c_in = float(_LIVE_PARAMS.get("zbar_c_in", 20.0))
    except (TypeError, ValueError):
        ext, t_in, h_ft, c_in = 7.0, 6.0, 6.5, 20.0
    return ext, t_in, h_ft, c_in


def _sect_ol_bb_zbar() -> bytes | None:
    """The programmatic Z-bar page (kept for reference; no longer registered
    since the traced B-B took the slot on 2026-11-08)."""
    ext, t_in, h_ft, c_in = _ol_live()
    return _ol_section_bb_png(title="SECTION B-B (D72A)", t_in=t_in, h_in=h_ft * 12.0,
                              ext_len_ft=ext, c_in=c_in, h_ft=h_ft)


# ---- OL Section B-B (D72A), TRACED: sectionb-bd72a.png -----------------------
# Waldo's trace of the D72A Section B-B (2026-11-08): the box cut along its
# 3'-6" interior plus the sloped channel extension, construction-joint
# zig-zags and all. Only what the engine owns is a live value: L, T and the
# 3'-6" box interior. Everything else the sheet prints as a fixed note
# (VARIES, 6", 2'-0", 7", 10% Min, 15" Min, 10" Min slab) is printed as the
# sheet prints it, so the page cannot claim a geometry the engine does not
# hold (the run/L question is open item 1 in docs/ol_gol_inlet_dane_review.md).
#
# Steel tagged here, and only where the reading is unambiguous:
#   box  -- B-B runs along the 3'-6" interior, so the 4'-0" mat (S501) lies in
#           the page and the 3'-6" mat (S500) is end-on; the walls it cuts are
#           the WIDTH walls, so their horizontals (500 top 2', 401 below) are
#           the left-wall dots and 400 is the left-wall bar line.
#   ext  -- the Type 16 floor Z-bar (504) is the sloped floor bar line (E leg
#           down the box wall = the "15" Min" lap, C up the end wall); the
#           channel U-bars (502, @5 along L) are the floor dots, end-on.
# The extension top slab and end wall are NOT tagged: the sheet calls the
# top-slab dots "#5 @ 5" and puts "#4 @ 10 EACH WAY" on the end wall, while
# the engine reads #4 @ 10 as the top slab (S400/S401). That is Dane's call.
# Coordinates are fractions of the ink-cropped base, y up.
def _sect_ol_bb() -> bytes | None:
    """OL Section B-B (D72A), from the sheet's own linework
    (web/d72a_ol_sections_trace.BB; 2026-11-13, replacing the label overlay
    on the traced sectionb-bd72a.png). Live: T moves the three wall faces,
    L scales the extension about the box's inner wall; H keeps the sheet's
    proportions, as the traced page did. Anchors: the 2026-11-08 reading --
    500 / 401 on the left-wall dots, 400 on its bar line, S501 on the mat
    run, S500 on a mat dot, 504 on the sloped Z-bar line, 502 on a sloped
    floor dot."""
    from web.d72a_ol_sections_trace import BB as _BB
    TR = _round_pipes(_BB)                    # the outlet pipe as a true circle
    ext, t_in, _h_ft, _c = _ol_live()
    T = _in8(t_in)
    XLO, XLI, XRI, XRO, XEE, XEO = 247.42, 253.74, 298.02, 304.35, 386.59, 392.91
    Y_TOP, Y_SLAB, Y_BOT = 261.21, 316.50, 327.05
    S_PT = (XRI - XLI) / 42.0
    dT = (t_in - 6.0) * S_PT
    kL = (ext * 12.0 * S_PT) / (XEE - XRO)
    K = 10.0
    def P(x, y):
        if x > XRO + 0.05:
            x = XRO + (x - XRO) * kL
        if x < XLI - 0.05: x -= dT
        elif XRI + 0.05 < x < XRO + 0.05 + 1e-6: pass
        if x > XRI + 0.05: x += dT
        if x > XRO + (XEE - XRO) * kL + 0.05: x += dT
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, P(XEO, 0)[0] / K, Y_TOP, Y_BOT
    fig, ax = _pl_setup((x1 - x0 + 96) * K, (y1 - y0 + 78) * K, "SECTION B-B — TYPE OL (D72A)")
    ax.set_xlim((x0 - 52) * K, (x1 + 44) * K); ax.set_ylim((y1 + 34) * K, (y0 - 44) * K)
    _pl_fill(ax, [P(XLO, Y_TOP), P(XLI, Y_TOP), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, 262.79),
                  P(XRO, 262.79), P(XRO, 301.09), P(XEO, 292.23), P(XEO, Y_TOP), P(XEE, Y_TOP),
                  P(XEE, 286.51), P(XRO, 295.37), P(XRO, Y_BOT), P(XLO, Y_BOT)])
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 30 or max(ys) - min(ys) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    # the sheet draws each pipe stub as a few strokes that read as a box
    # only with its wavy break ends; close each outline on the sheet's own
    # corners so it reads as one piece (inlet 239.6..253.74 x 454.8..474.6,
    # outlet 291.7..306.0 x 461.9..481.6; the open end keeps the break)
    for (xa, ya), (xb, yb), (xc, yc) in (((XLI, 455.56), (240.8, 454.76), (241.17, 473.69)),
                                          ((XLI, 474.57), (241.17, 473.69), (240.8, 454.76)),
                                          ((XRI, 461.89), (304.27, 462.63), (304.63, 481.56)),
                                          ((XRI, 480.76), (304.63, 481.56), (304.27, 462.63))):
        _pl_ln(ax, PP([(xa, ya), (xb, yb)]), _PL_MED)
    def bar(pts):
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    for pts in TR["bars"]:
        bar(PP(pts))
    dpts = [P(x, y) for x, y in TR["dots"]]
    ax.scatter([q[0] for q in dpts], [q[1] for q in dpts], s=24, color=_REBAR,
               edgecolors="white", linewidths=0.5, zorder=6)
    left = sorted(y for x, y in TR["dots"] if abs(x - 249.85) < 0.5)
    mat = sorted(x for x, y in TR["dots"] if abs(y - 321.02) < 0.5)
    slope = sorted((x, y) for x, y in TR["dots"] if 305 < x < 386 and 288 < y < 298)
    zone(ax, "wall_upper", *P(249.85, left[1]), kind="dot", approach="left")
    zone(ax, "wall_lower", *P(249.85, left[5]), kind="dot", approach="left")
    zone(ax, "wall_perimeter", *P(250.66, (left[6] + left[7]) / 2), kind="vline", approach="left")
    c = len(mat) // 2
    zone(ax, "floor_across", *P((mat[c - 1] + mat[c]) / 2, 321.83), kind="hline", approach="below")
    zone(ax, "floor", *P(mat[-2], 321.02), kind="dot", approach="below")
    sx, sy = slope[len(slope) // 2]
    nx, ny = slope[len(slope) // 2 + 1]
    zone(ax, "ext_floor_slope", *P((sx + nx) / 2, 298.88 - (298.88 - 289.97) * ((sx + nx) / 2 - 300.77) / (389.94 - 300.77)),
         kind="hline", approach="below")
    zone(ax, "ext_floor_dots", *P(nx, ny), kind="dot", approach="below")
    # -- dimensions ------------------------------------------------------------------------
    FS = 11.0
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    Xp = lambda x: P(x, 0)[0]
    for x in (XLI, XEE): _pl_ext(ax, [(Xp(x), 259.6 * K), (Xp(x), 234.5 * K)])
    _pl_dim_h(ax, Xp(XLI), Xp(XEE), 237.72 * K, f"L = {_in8(ext * 12.0)}",
              _hs("ext_length_ft", label="L (extension length)", value=f"{ext:g}"), fs=FS)
    for x in (XRI, XRO, XEO): _pl_ext(ax, [(Xp(x), 259.6 * K), (Xp(x), 245.0 * K)])
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), 248.04 * K, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XRO), Xp(XEE), 248.04 * K, "VARIES", fs=FS)
    _pl_dim_h(ax, Xp(XEE), Xp(XEO), 248.04 * K, T, hs_t, outside=True, fs=FS)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(Xp(x), (Y_BOT + 1.5) * K), (Xp(x), 349.5 * K)])
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), 346.9 * K, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), 346.9 * K, "3'-6\"", fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), 346.9 * K, T, hs_t, outside=True, fs=FS)
    Yv = lambda y: y * K
    for y in (Y_TOP, 286.51): _pl_ext(ax, [(Xp(XEO) + 15, Yv(y)), (Xp(XEO) + 170, Yv(y))])
    _pl_dim_v(ax, Xp(XEO) + 155, Yv(Y_TOP), Yv(286.51), "2'-0\"", side=1, fs=FS)
    for y in (306.3, 318.7): _pl_ext(ax, [(Xp(XRO) + 12, Yv(y)), (Xp(314.14) + 20, Yv(y))])
    _pl_dim_v(ax, Xp(314.14), Yv(306.3), Yv(318.7), "7\"", outside=True, side=1, fs=FS)
    for y in (Y_SLAB, Y_BOT): _pl_ext(ax, [(Xp(XLO) - 15, Yv(y)), (Xp(XLO) - 160, Yv(y))])
    _pl_dim_v(ax, Xp(XLO) - 150, Yv(Y_SLAB), Yv(Y_BOT), "10\" MIN", outside=True, side=-1, fs=FS)
    _pl_text(ax, Xp(XRO) + 130, Yv(303.5), ["15\" MIN"], fs=10)
    _pl_leader(ax, (Xp(XRO) + 124, Yv(305.8)), (Xp(XRO) + 110, Yv(305.8)), (Xp(XRO) + 3, Yv(301.3)))
    ax.text(*P(345.0, 284.5), "10% MIN", fontsize=9.5, style="italic", color=_LABEL, ha="center",
            va="bottom", rotation=4.5, zorder=6, path_effects=_pl_halo())
    for x, y, txt in ((265.0, 307.0, "4:1"), (289.0, 307.0, "4:1")):
        ax.text(*P(x, y), txt, fontsize=9.5, style="italic", color=_LABEL, ha="center", va="bottom",
                zorder=6, path_effects=_pl_halo())
    ax.text(*P(275.9, 305.0), "INLET", fontsize=9.5, color=_LABEL, ha="center", va="center", zorder=6,
            path_effects=_pl_halo())
    _pl_text(ax, Xp(XLI) - 160, Yv(240.0), ["¼\" CHECKERED PL", "COVER AND FRAME"], ha="right", fs=10)
    _pl_leader(ax, (Xp(XLI) - 154, Yv(243.4)), (Xp(XLI) - 130, Yv(243.4)), (Xp(XLI) + 20, Yv(260.8)))
    _pl_text(ax, Xp(XRO) + 115, Yv(321.0), ["OPTIONAL", "CONST JT"], fs=10)
    _pl_leader(ax, (Xp(XRO) + 109, Yv(322.5)), (Xp(XRO) + 90, Yv(322.5)), (Xp(XRO) + 2, Yv(316.8)))
    return _to_png(fig)


def _sect_ol_ff(title: str = "SECTION F-F — TYPE OL (D72A)") -> bytes | None:
    """OL Section F-F (D72A), from the sheet's own linework
    (web/d72a_ol_sections_trace.FF; 2026-11-13, replacing the label overlay
    on the traced sectionf-fd73A.png). Live: T moves the two wall faces; the
    2'-0" interior is the engine's. Anchors as 2026-11-08: S502 on the wall
    dots, 504 end-on on the floor dots, 502 on the U-bar's bottom run."""
    from web.d72a_ol_sections_trace import FF as TR
    ext, t_in, _h_ft, _c = _ol_live()
    T = _in8(t_in)
    XLO, XLI, XRI, XRO = 397.68, 404.0, 429.31, 435.63
    S_PT = (XRI - XLI) / 24.0
    dT = (t_in - 6.0) * S_PT
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dT, 348.19, 384.56
    fig, ax = _pl_setup((x1 - x0 + 110) * K, (y1 - y0 + 60) * K, title)
    ax.set_xlim((x0 - 58) * K, (x1 + 52) * K); ax.set_ylim((y1 + 34) * K, (y0 - 26) * K)
    _pl_fill(ax, [P(XLO, 348.19), P(XLI, 348.19), P(XLI, 378.24), P(XRI, 378.24), P(XRI, 359.26),
                  P(XRO, 359.26), P(XRO, 384.56), P(XLO, 384.56)])
    _pl_fill(ax, [P(XLI, 354.52), P(XRI, 353.03), P(XRI, 378.24), P(XLI, 378.24)], color="white", z=1.5)
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 20 or max(ys) - min(ys) > 20) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    for pts in TR["bars"]:
        ax.plot([q[0] for q in PP(pts)], [q[1] for q in PP(pts)], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    dpts = [P(x, y) for x, y in TR["dots"]]
    ax.scatter([q[0] for q in dpts], [q[1] for q in dpts], s=24, color=_REBAR,
               edgecolors="white", linewidths=0.5, zorder=6)
    zone(ax, "ext_wall_dots", *P(401.46, 370.52), kind="dot", approach="left")
    zone(ax, "ext_u_bar", *P(409.1, 381.59), kind="hline", approach="below")
    zone(ax, "ext_floor_dots", *P(421.72, 380.67), kind="dot", approach="below")
    FS = 11.0
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    Xp = lambda x: P(x, 0)[0]
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(Xp(x), 386.1 * K), (Xp(x), 399.5 * K)])
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), 396.93 * K, T, hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), 396.93 * K, "2'-0\"", fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), 396.93 * K, T, hs_t, outside=True, fs=FS)
    for y in (348.19, 354.52): _pl_ext(ax, [(Xp(XLO) - 15, y * K), (Xp(XLO) - 120, y * K)])
    _pl_dim_v(ax, Xp(XLO) - 110, 348.19 * K, 354.52 * K, "6\"", outside=True, side=-1, fs=FS)
    for y in (348.19, 352.41, 358.73): _pl_ext(ax, [(Xp(XRO) + 15, y * K), (Xp(XRO) + 150, y * K)])
    _pl_dim_v(ax, Xp(XRO) + 140, 348.19 * K, 352.41 * K, "4\"", outside=True, side=1, fs=FS)
    _pl_dim_v(ax, Xp(XRO) + 140, 352.41 * K, 358.73 * K, "VAR", outside=True, side=1, fs=FS)
    _pl_text(ax, Xp(XLO) - 28, 338.0 * K, ["OPTIONAL", "CONST JT"], ha="right", fs=10)
    _pl_leader(ax, (Xp(XLO) - 22, 341.5 * K), (Xp(XLO) - 14, 341.5 * K), (Xp(XLO) + 5, 354.9 * K))
    return _to_png(fig)



def _sect_os_aa() -> bytes | None:
    """D72A Section A-A for the OS inlet at the live T and H."""
    try:
        t_in = float(_LIVE_PARAMS.get("wall_thick_in", 6.0))
        h_ft = float(_LIVE_PARAMS.get("y_dim_ft", 6.5))
    except (TypeError, ValueError):
        t_in, h_ft = 6.0, 6.5
    return _os_box_section_png(title="SECTION A-A — TYPE OS (D72A)", t_in=t_in,
                               h_in=h_ft * 12.0, h_ft=h_ft)


def _sect_go_aa() -> bytes | None:
    """GO Section A-A (D72E) from the sheet's own linework (2026-11-14; the
    label overlay on gogdosectiona-a.png is retired). Anchors keep the
    2026-09-20 reading: 501 / 402 on the curb-side wall dots, 400 on the far
    wall's bar line, S600 on the mat run, S601 on an end-on mat dot."""
    return _sect_g_sheet("GO")


def _sect_gdo_bb() -> bytes | None:
    """GDO Section B-B (D72E) from the sheet's own linework (2026-11-14; the
    label overlay on sectionb-bgogdo.png is retired). Same reading as GO
    A-A (frozen 2026-09-19)."""
    return _sect_g_sheet("GDO")


def _yexp_source() -> tuple[str, float, str]:
    """(field, value ft, hotspot label) for the expanded Y on the shared
    expanded-G2 pages. The G2 Expanded Inlet Top has no Y Expanded input (the
    engine uses Y for it), so its wrapper points these pages at y_dim_ft."""
    field = _LIVE_PARAMS.get("_yexp_field") or "y_expanded_ft"
    label = "Y interior" if field == "y_dim_ft" else "Y expanded interior"
    try:
        val = float(_LIVE_PARAMS.get(field) or 8.0)
    except (TypeError, ValueError):
        val = 8.0
    return field, val, label


def _plan_g2_expanded() -> bytes | None:
    """D72B PLAN, EXPANDED TYPE G2 OR G4, drawn from the Caltrans sheet's own
    linework (web/d72b_plan_g24_trace.EXP; plan-view trial 2026-11-13,
    replacing the label overlay on expandedg2org4drawing.png). Live: T moves
    the wall faces; the X interior opens a band between the opening's dashed
    edge and the grate; each L2 strip opens a band of its own; H is a note.
    No steel, no zones. The sheet's pipe-penetration notes are not printed;
    the slots read the live values."""
    from web.d72b_plan_g24_trace import EXP as TR
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9))
    T = _in8(t_in)
    x_int = max(float(_LIVE_PARAMS.get("x_dim_ft", 5.667)) * 12.0 - 2 * t_in, 0.0)
    _yf, _yv, _yl = _yexp_source()
    yexp_int = max(_yv * 12.0 - 2 * t_in, 0.0)
    L2 = max((yexp_int - 35.375) / 2.0, 0.0)
    H = _in8(float(_LIVE_PARAMS.get("wall_height_ft", 5.0)) * 12.0)
    XLO, XLI, XRI, XRO = TR["x"]; YTO, YL2T, YGT, YGB, YL2B, YBO = TR["y"]
    S_PT = (XRI - XLI) / 35.375
    L2_SHEET = (YGT - YL2T) / S_PT
    dT = (t_in - 6.0) * S_PT
    dX = max(x_int - 35.375, 0.0) * S_PT
    dY = (L2 - L2_SHEET) * S_PT               # per L2 strip (may be negative)
    X_BAND, Y_BAND_T, Y_BAND_B = 100.0, 378.0, 448.0
    K = 10.0
    def P(x, y):
        if x > X_BAND: x += dX
        if y > Y_BAND_T: y += dY
        if y > Y_BAND_B + dY: y += dY
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05 + dX: x += dT
        if y < YL2T - 0.05: y -= dT
        elif y > YL2B + 0.05 + 2 * dY: y += dT
        return (x * K, y * K)
    def PP(pts): return [P(x, y) for x, y in pts]
    x0, x1 = XLO - dT, XRO + dX + dT
    R_LBL = 28.0      # room right of the dimension chain for its level labels
    y0, y1 = YTO - dT, YBO + 2 * dY + dT
    fig, ax = _pl_setup((x1 - x0 + 92 + R_LBL) * K, (y1 - y0 + 52) * K, "STANDARD PLAN — EXPANDED TYPE G2 OR G4 (D72B)")
    ax.set_xlim((x0 - 50) * K, (x1 + 42 + R_LBL) * K); ax.set_ylim((y1 + 26) * K, (y0 - 26) * K)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    _pl_fill(ax, [P(XLO, YTO), P(XRO, YTO), P(XRO, YBO), P(XLO, YBO)])
    _pl_fill(ax, [P(XLI, YL2T), P(XRI, YL2T), P(XRI, YL2B), P(XLI, YL2B)], color="white", z=1.5)
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 60 or max(ys) - min(ys) > 60) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    ax.text(*P(125.5, 425.0), "GRATE\nTYPE 24", ha="center", va="center", fontsize=_PL_FS,
            color=_LABEL, linespacing=1.3, zorder=6)
    _pl_dim_h(ax, P(XLI, 0)[0], P(108.3, 0)[0], P(0, 430.5)[1], "L1", fs=9.0)
    # section cuts: F / H / C look up the page at the sheet's levels; G is the
    # vertical cut through the pipe, looking right
    for letter, yc in (("F", 381.0), ("H", 409.0), ("C", 432.0)):
        for cx, sx in ((x0 - 13.0, x0), (x1 + 13.0, x1)):
            _pl_marker(ax, cx * K, P(0, yc)[1], letter, [(cx * K, P(0, yc)[1]), (sx * K, P(0, yc)[1])], "u")
    gx = P(140.0, 0)[0]
    _pl_marker(ax, gx, (y0 - 17.0) * K, "G", [(gx, (y0 - 17.0) * K + 19), (gx, (y0 - 5.0) * K)], "r")
    _pl_marker(ax, gx, (y1 + 5.2) * K, "G", [(gx, (y1 + 5.2) * K - 19), (gx, (y1 + 0.5) * K)], "r")
    FS = 10.0
    # x1 already carries the T and X growth, so these are placed directly:
    # through P() they were pushed out a second time, past the chain.
    Yv = lambda y: P(0, y)[1]
    for y in (YTO, YL2T, YGT, YGB, YL2B, YBO):
        _pl_ext(ax, [((x1 + 1.5) * K, Yv(y)), ((x1 + 36.0) * K, Yv(y))])
    xd = (x1 + 34.0) * K
    # Five short segments in one chain: upright labels ran into each other
    # (Dane, 2026-11-19), so this chain is written level, one label per gap,
    # outside the line where nothing else is drawn (the F / H / C section
    # marks sit between the wall and the line).
    _pl_dim_v(ax, xd, Yv(YTO), Yv(YL2T), f"T = {T}", hs_t, outside=True, side=1, fs=FS, rotation=0)
    _pl_dim_v(ax, xd, Yv(YL2T), Yv(YGT), f"L2 = {_in8(L2)}", outside=True, side=1, fs=FS, rotation=0)
    _pl_dim_v(ax, xd, Yv(YGT), Yv(YGB), "2'-11⅜\"", side=1, fs=FS, rotation=0)
    _pl_dim_v(ax, xd, Yv(YGB), Yv(YL2B), f"L2 = {_in8(L2)}", outside=True, side=1, fs=FS, rotation=0)
    _pl_dim_v(ax, xd, Yv(YL2B), Yv(YBO), f"T = {T}", hs_t, outside=True, side=1, fs=FS, rotation=0)
    # the sheet's tall left dimension: the expanded interior Y, live
    for y in (YL2T, YL2B): _pl_ext(ax, [P(XLI - 1.5, y), ((x0 - 38.0) * K, P(0, y)[1])])
    _pl_dim_v(ax, (x0 - 34.0) * K, Yv(YL2T), Yv(YL2B), _in8(yexp_int),
              _hs(_yf, mode="interior", label=_yl), side=-1, fs=FS)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(P(x, 0)[0], (y1 + 1.5) * K), (P(x, 0)[0], (y1 + 11.5) * K)])
    yd = (y1 + 9.5) * K
    _pl_dim_h(ax, P(XLO, 0)[0], P(XLI, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, P(XLI, 0)[0], P(XRI, 0)[0], yd, _in8(x_int),
              _hs("x_dim_ft", mode="interior", label="X interior"), fs=FS)
    _pl_dim_h(ax, P(XRI, 0)[0], P(XRO, 0)[0], yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _hot(ax, x0 * K, (y0 - 16.0) * K, f"H = {H} (DEPTH)", _hs("wall_height_ft", label="H (wall height)"),
         ha="left", va="top", fontsize=FS, fontweight="bold", color=_LABEL, zorder=6,
         path_effects=_pl_halo())
    _pl_leader(ax, ((x0 + 4.0) * K, (y0 - 11.5) * K), ((x0 + 4.0) * K, (y0 - 0.2) * K))
    return _to_png(fig)


def _plan_l_headwall() -> bytes | None:
    """L headwall extra view: the same real D89A/D89B TYPICAL SECTION overlay the
    straight headwall uses. The section is identical for both headwall shapes
    (only the plan differs), so the L template gets the standard-plan section as
    a second page next to its own plan+section drawing."""
    H = float(_LIVE_PARAMS.get("wall_height_ft", 5.0))
    case = str(_LIVE_PARAMS.get("loading_case", "D89A") or "D89A").upper()
    H_in = H * 12.0
    try:
        from vistadetail.engine.rules.headwall_rules import _d89_by_height
        row = _d89_by_height(H_in, case)
    except Exception:
        return None
    return _d89_section_png(case, row, float(row.get("H", H_in)))


# ── D72B SECTION overlays ─────────────────────────────────────────────────────
# The section is where H actually lives on the standard plan (the PLAN views
# carry no H at all — verified against D72B). Each base has one right-hand
# dimension column with three tick levels (top of wall / floor line / bottom of
# slab) and a bottom arrow line under the drawing.

def _section_break_line(ax, y: float, x0: float, x1: float, *, zigzags=(),
                        amp: float = 0.016, half: float = 0.010) -> None:
    """A long-break line across a cut section (data coords): straight, with
    one Z at each x in ``zigzags`` -- the drafting sign that the part below
    is not drawn, not that the concrete stops there."""
    xs, ys = [x0], [y]
    for c in sorted(zigzags):
        xs += [c - half, c - half / 3, c + half / 3, c + half]
        ys += [y, y + amp, y - amp, y]
    xs.append(x1); ys.append(y)
    ax.plot(xs, ys, color="black", lw=1.3, solid_joinstyle="miter", zorder=3)


def _dim_chain(ax, y: float, xs, *, ext_top: float, ext_over: float = 0.012) -> None:
    """A run of chained dimension lines at height ``y`` between the
    consecutive ``xs``, with extension lines from ``ext_top`` down past it."""
    for x in xs:
        ax.plot([x, x], [ext_top, y - ext_over], color="black", lw=1.0, zorder=3)
    for a, b in zip(xs, xs[1:]):
        ax.annotate("", xy=(a, y), xytext=(b, y), zorder=3,
                    arrowprops=dict(arrowstyle="<|-|>", color="black", lw=1.0,
                                    mutation_scale=9, shrinkA=0, shrinkB=0))


def _section_overlay(fname: str, title: str, *, hy, fy, by, bx,
                     interior: str, floor: str, hs_int=None,
                     extra_zones=None, anchors=None, height_field=None,
                     height_letter="H", height_text=None,
                     height_prefill=None, crop_below=None,
                     zone_overrides=None) -> bytes | None:
    """G-inlet section: live H on the right column, live T + fixed interior on
    the bottom row. ``hy``/``fy`` are (top, bottom) tick pairs for the H and
    floor segments; ``by`` the bottom arrow line; ``bx`` its three tick pairs."""
    t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
    T = _in8(t_in)
    # G1/G3/G5/G6 name the depth y_dim_ft; G2/G4 use wall_height_ft and leave
    # y_dim_ft optional (None = the D72B standard interior), so fall through.
    h_ft = _LIVE_PARAMS.get("y_dim_ft")
    h_field = "y_dim_ft"
    if h_ft is None:
        h_ft = _LIVE_PARAMS.get("wall_height_ft", 6.5)
        h_field = "wall_height_ft"
    if height_field is not None:
        h_field = height_field
        h_ft = _LIVE_PARAMS.get(h_field, 6.5)
    mid = lambda p: (p[0] + p[1]) / 2.0
    RX = 1.0 + _PLAN_PADR * 0.45
    lo = by - 0.045                       # values hang under the arrow line
    # H is the extent this line measures, but the base is a TRACED standard-plan
    # section, not a drawing scaled to the job: the line spans the same traced
    # height whether H is 4'-0" or 20'-0". Printing a number on it invites
    # someone to scale off a drawing that will not survive it, which is what
    # Dane objected to (2026-09-02). Caltrans writes the bare letter on its own
    # sections for the same reason -- the sheet is a template.
    #
    # The letter and the line stay, so the reader still knows which extent is H,
    # and the slot stays clickable so it still edits the height.
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    labels = [
        (RX, mid(hy), height_text or height_letter, _FS_DIM, 0,
            _hs(h_field, label=height_letter,
                value=(height_prefill if height_prefill is not None
                       else _fmt_dim_value(h_field, float(h_ft))))),
        (RX, mid(fy), floor, _FS_T, 0),
        (mid(bx[0]), lo, f"T = {T}", _FS_T, 0, hs_t),
        (mid(bx[1]), lo, interior, _FS_DIM, 0, hs_int),
        (mid(bx[2]), lo, T, _FS_T, 0, hs_t),      # named once, as on the plans
    ]
    decorate = None
    if crop_below is not None:
        # Cut view (the G2 Inlet Top's C-C): the floor and its 8" Max go, H
        # names the part still drawn (its line runs on into the break), and
        # the T | interior | T chain moves up to sit just under the break.
        dim_y = crop_below - 0.030
        lo = dim_y - 0.030
        top_h = hy[0]
        labels = [
            (RX, (top_h + crop_below) / 2, labels[0][2], _FS_DIM, 0, labels[0][5]),
            (mid(bx[0]), lo, f"T = {T}", _FS_T, 0, hs_t),
            (mid(bx[1]), lo, interior, _FS_DIM, 0, hs_int),
            (mid(bx[2]), lo, T, _FS_T, 0, hs_t),
        ]

        def decorate(ax):
            # one Z mid-interior (the textbook long break): a Z inside a wall
            # would sit on its bar lines; the line runs on through Total H
            _section_break_line(ax, crop_below, bx[0][0] - 0.025, 1.0 + _PLAN_PADR * 0.05,
                                zigzags=(mid(bx[1]),))
            _dim_chain(ax, dim_y, [bx[0][0], bx[0][1], bx[1][1], bx[2][1]],
                       ext_top=crop_below - 0.012)
    # ---- Bar-tag zones ----
    # hy is the wall band, fy the floor band, and bx the three x segments
    # (left wall | interior | right wall), so the geometry is already declared
    # by the caller and the same points serve every section on the sheet.
    #
    # Only the names a CUT can honestly show are registered. A section through
    # one axis cannot say which of "short"/"long"/"grate side" the two visible
    # walls are, so those bars carry no tag here rather than a guessed one.
    zn = [
        ("wall_left",      mid(bx[0]),  mid(hy)),
        ("wall_right",     mid(bx[2]),  mid(hy)),
        # Dane's G3 markup (2026-08-30) leaders the top-2'-0" horizontal into
        # the RIGHT wall and the below-2'-0" one into the LEFT, with the
        # verticals on the right below the top course. The curb is the left
        # wall on these sheets, which is where its two bars read.
        ("wall_upper",     mid(bx[2]),  hy[0] - (hy[0] - hy[1]) * 0.16),
        ("wall_lower",     mid(bx[0]),  hy[0] - (hy[0] - hy[1]) * 0.62),
        ("wall_perimeter", mid(bx[2]),  hy[0] - (hy[0] - hy[1]) * 0.44),
        ("curb",           mid(bx[0]),  hy[0] - (hy[0] - hy[1]) * 0.10),
        ("gutter",         mid(bx[1]),  mid(hy)),
        ("grate_level",    mid(bx[1]),  hy[0] - (hy[0] - hy[1]) * 0.08),
        ("floor",          mid(bx[1]),  mid(fy)),
        ("corner_outside", bx[2][1],    fy[1]),
    ]
    # Anything this particular base draws that the shared geometry cannot
    # place -- a pipe ring, a deck mat -- comes from the caller, which knows
    # its own sheet. Same (name, x, y) form, same base-image fractions.
    zn += list(extra_zones or ())
    # ``anchors`` pins named zones onto the steel this base actually draws:
    # {name: (x, y)} read off its own dot centres (_bar_dots). The shared
    # geometry above puts a zone in the right wall; this puts it on the bar.
    # A section's horizontals are its dots and its verticals are the lines
    # through them, so an anchor for a vertical family sits ON the line
    # between two dots, where the snap leaves it alone.
    if anchors:
        zn = [(z[0], *anchors[z[0]]) if (len(z) == 3 and z[0] in anchors) else z
              for z in zn]
    # ``zone_overrides`` swaps a named zone for another spec/point, by name,
    # for one variation of a shared base (e.g. the G2 Tops' C-C, whose lower
    # half is whited out): {name: (spec-or-x, ...)} as in extra_zones.
    if zone_overrides:
        zn = [(z[0], *zone_overrides[z[0]]) if z[0] in zone_overrides else z
              for z in zn]
    return _plan_overlay_png(fname, title, labels,
                             padl=0.04, padr=_PLAN_PADR, zones=zn,
                             crop_below=crop_below, decorate=decorate)


def _sect_g1(*, top: bool = False, h_field: str = "y_dim_ft",
             interior: str | None = None) -> bytes | None:
    """G1 Section A-A (D72B), from the sheet's own linework
    (web/d72b_g_sections_trace.G1AA; 2026-11-14, replacing the label overlay
    on the traced g1A-Adrawing.png). Live: T moves the wall faces, H opens a
    band in the wall run below the top 2'-0" zone (bars stretch point by
    point; the outlet stub rides with the floor); end-on bars re-spaced from
    the rule spacings. Anchors keep Waldo's 2026-09-19 reading: 401 on the
    second left-wall dot from the top, 301 on the dot just above 302's
    landing, 302 on the left bar line, S400 on the mat run, S401 on the
    mat's right-end dot.

    ``top``: the G1 Inlet Top -- the same cut stopped at the top of the
    existing box with a break line (D72B draws no separate top), no slab, mat
    or floor tags, no outlet; H from ``h_field`` runs open-ended past the
    break. The drawn wall never goes under the plan's 2'-0" band."""
    from web.d72b_g_sections_trace import G1AA as TR
    t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
    try:
        h_ft = float(_LIVE_PARAMS.get(h_field) or 6.5)
    except (TypeError, ValueError):
        h_ft = 6.5
    h_in = h_ft * 12.0
    h_draw = max(h_in, 24.0) if top else h_in
    XLO, XLI, XRI, XRO = 87.22, 95.65, 129.39, 137.82
    Y_TOP, Y_SLAB, Y_BOT, Y_RW = 202.15, 274.84, 286.08, 247.53
    S_PT = (XRI - XLI) / 24.0
    H_SHEET = (Y_SLAB - Y_TOP) / S_PT          # the sheet's 6'-6" Max box
    dT = (t_in - 6.0) * S_PT
    dH = (h_draw - H_SHEET) * S_PT
    Y_BAND = 238.5                             # clean wall run, above the outlet
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y > Y_BAND: y += dH
        return (x * K, y * K)
    def PP(pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        stub = min(xs) > XRO - 0.3 and max(xs) > XRO + 0.3 and min(ys) > 240.0 and max(ys) < 276.0
        if stub:                               # the outlet stub rides with the floor
            return [((x + dT) * K, (y + dH) * K) for x, y in pts]
        return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dT, Y_TOP, Y_BOT + dH
    fig, ax = _pl_setup((x1 - x0 + 96) * K, (y1 - y0 + 60) * K,
                        "SECTION A-A — TYPE G1 TOP (D72B)" if top else "SECTION A-A — TYPE G1 (D72B)")
    ax.set_xlim((x0 - 46) * K, (x1 + 50) * K); ax.set_ylim((y1 + 30) * K, (y0 - 30) * K)
    # concrete: left wall + slab, and the curb-side wall only ABOVE the
    # outlet opening (its stub leaves at the floor; the sheet draws no wall
    # face through it)
    _pl_fill(ax, [P(XLO, Y_TOP), P(XLI, Y_TOP), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, Y_BOT), P(XLO, Y_BOT)])
    _pl_fill(ax, [P(XRI, Y_SLAB), P(XRO, Y_SLAB), P(XRO, Y_BOT), P(XRI, Y_BOT)])
    _pl_fill(ax, [P(XRI, Y_RW), P(XRO, Y_RW), (P(XRO, 0)[0], (248.12 + dH) * K), (P(XRI, 0)[0], (247.14 + dH) * K)])
    if top:
        # a top has no outlet: the curb-side wall is solid to the existing box
        _pl_fill(ax, [P(XRI, Y_RW), P(XRO, Y_RW), P(XRO, Y_SLAB), P(XRI, Y_SLAB)])
        _pl_ln(ax, [P(XRO, Y_RW), P(XRO, Y_SLAB)], _PL_LW)
        _pl_ln(ax, [P(XRI, Y_RW), P(XRI, Y_SLAB)], _PL_LW)
    def is_stub(pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs) > XRO - 0.3 and max(xs) > XRO + 0.3 and min(ys) > 240.0 and max(ys) < 276.0
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if top and (is_stub(pts)
                    or (min(ys) > Y_BAND - 2.0 and min(xs) > XLI - 0.5 and max(xs) < XRI + 0.5)
                    or (min(xs) > XRI - 0.5 and min(ys) > Y_RW - 4.0 and max(ys) < Y_SLAB + 0.5)):
            continue                           # outlet stub and opening, floor benching: the box below
        if is_stub(pts):
            _pl_ln(ax, PP(pts), _PL_LW, z=3.5); continue
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 30 or max(ys) - min(ys) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    def dots(pts):
        ax.scatter([q[0] for q in pts], [q[1] for q in pts], s=24, color=_REBAR,
                   edgecolors="white", linewidths=0.5, zorder=6)
    for pts in TR["bars"]:
        xs_b = [p[0] for p in pts]
        if top and min(p[1] for p in pts) > Y_SLAB - 3.0:
            continue                           # the mat and its end hooks: the box below
        if top and min(xs_b) > XRI - 0.5 and max(xs_b) - min(xs_b) < 0.5 and max(p[1] for p in pts) < Y_RW + 0.5:
            # the curb-side vertical stops at the outlet opening on the
            # sheet; a top has no opening, so it runs to the existing box
            pts = [(xs_b[0], min(p[1] for p in pts)), (xs_b[0], Y_SLAB)]
        ax.plot([P(x, y)[0] for x, y in pts], [P(x, y)[1] for x, y in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    def wall_dots(x_sheet, y0, y_end, sp_top, sp_below):
        ys, y = [], y0
        while y < y0 + 24.0 * S_PT - 0.1:
            ys.append(y); y += sp_top * S_PT
        while y < y_end:
            ys.append(y); y += sp_below * S_PT
        dots([(P(x_sheet, 0)[0], yy * K) for yy in ys])
        return ys
    left = wall_dots(90.46, 206.81, Y_SLAB + dH - 1.5, 6.0, 6.0)
    wall_dots(133.81, 206.81, (Y_SLAB if top else Y_RW) + dH - 1.0, 6.0, 6.0)
    mat = sorted(x for x, y in TR["dots"] if y > 278.0)
    if not top:
        dots([P(x, 279.46) for x in mat])
    xl = P(90.46, 0)[0]
    zone(ax, "wall_upper", xl, left[1] * K, kind="dot", approach="left")
    lower = [yy for yy in left if yy > 206.81 + 24.0 * S_PT - (0.1 if top else 0.0)]
    if lower:
        # 302 lands on the bar line between two dots low on the wall; 301 is the
        # dot immediately above that landing (Waldo 2026-09-19)
        j = max(1, len(lower) - 2)
        y_run = (lower[j - 1] + lower[j]) / 2 if len(lower) > 1 else (left[-2] + left[-1]) / 2
        zone(ax, "wall_lower", xl, lower[j - 1] * K, kind="dot", approach="left")
    else:
        # a top that is only the 2'-0" band: the whole unit's rule still puts
        # one below-top course at the band line, so its tag sits on the band's
        # last dot (the OS reading); the vertical line between two band dots
        zone(ax, "wall_lower", xl, left[-1] * K, kind="dot", approach="left")
        y_run = (left[-2] + left[-1]) / 2
    zone(ax, "wall_perimeter", P(91.53, 0)[0], y_run * K, kind="vline", approach="left")
    if not top:
        c = len(mat) // 2
        zone(ax, "floor_across", *P((mat[c - 1] + mat[c]) / 2, 280.54), kind="hline", approach="below")
        zone(ax, "floor", *P(mat[-1], 279.46), kind="dot", approach="below", label_shift=32.0)
    # -- dimensions at the sheet's own positions ----------------------------------------
    FS = 11.0
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    Xp = lambda x: P(x, 0)[0]; Yv = lambda y: P(0, y)[1]
    if top:
        _section_top_crop(ax, y_cut=Yv(Y_SLAB), x0=Xp(XLO), x1=Xp(XRO),
                          zig_x=(Xp((XLO + XLI) / 2), Xp((XRI + XRO) / 2)), K=K)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(Xp(x), (y1 + 1.5) * K), (Xp(x), (y1 + 20.0) * K)])
    yd = (y1 + 17.5) * K
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), yd, interior or "2'-0\"", fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), yd, T, hs_t, outside=True, fs=FS)
    for y, xa in ((Y_TOP, 139.4), (Y_SLAB, 131.0), (Y_BOT, 139.4)):
        if top and y == Y_BOT:
            continue
        _pl_ext(ax, [P(xa, y), P(172.0, y)])
    xh = Xp(167.99)
    h_spot = _hs(h_field, label="H", value=_fmt_dim_value(h_field, h_ft))
    if top:
        _pl_dim_v_open(ax, xh, Yv(Y_TOP), Yv(Y_SLAB), f"H = {fmt_inches(h_in)}", h_spot, fs=FS)
    else:
        _pl_dim_v(ax, xh, Yv(Y_TOP), Yv(Y_SLAB), f"H = {fmt_inches(h_in)}", h_spot, side=1, fs=FS)
        _pl_dim_v(ax, xh, Yv(Y_SLAB), Yv(Y_BOT), "8\"", outside=True, side=1, fs=FS)
        _pl_ext(ax, [P(132.9, 269.88), P(162.5, 269.88)]); _pl_ext(ax, [P(133.0, 248.2), P(162.5, 248.2)])
        _pl_dim_v(ax, Xp(160.24), Yv(248.2), Yv(269.88), "6\" MAX", side=-1, fs=9.5)
        for x, y, txt in ((112.0, 251.0, "4:1"), (121.5, 248.5, "1:1")):
            ax.text(*P(x, y), txt, fontsize=9.5, style="italic", color=_LABEL, ha="center", va="bottom",
                    zorder=6, path_effects=_pl_halo())
    note = ["TOP OF", "EXISTING BOX"] if top else ["OPTIONAL", "CONST JT"]
    _pl_text(ax, Xp(XLO) - 60, Yv(Y_SLAB) + 30, note, ha="right", fs=10)
    _pl_leader(ax, (Xp(XLO) - 54, Yv(Y_SLAB) + 42), (Xp(XLO) - 40, Yv(Y_SLAB) + 42), (Xp(XLO) - 2, Yv(Y_SLAB) + 3))
    return _to_png(fig)


# Per-cut geometry for the single-box D72B sections drawn from the sheet
# (web/d72b_g_sections_trace.py). x = (outer L, inner L, inner R, outer R),
# y = (frame top, slab top, slab bottom); rw = the curb-side wall top where an
# outlet stub leaves (None: no stub); band = a clean wall run for the H
# stretch; bars = (left bar line x, right bar line x); dots = (left column x,
# first dot y, right column x, first dot y); mat = (bar y, dot y); tags = the
# anchor reading for this cut (which column / line each named zone sits on).
_G_SECT = {
    "G3": dict(trace="G3BB", title="SECTION B-B — TYPE G3 (D72B)",
               x=(228.88, 237.31, 271.05, 279.49), y=(233.57, 306.95, 318.20), rw=279.65, ylt=246.4,
               stub_x=279.49, band=272.0, bars=(233.19, 274.40),
               dots=(232.12, 238.31, 275.47, 233.69), mat=(312.65, 311.57),
               h_ext=(309.65, (233.57, 306.95, 318.20)), out=(299.31, 278.0, 302.1, '6" MAX'),
               tags=dict(wall_upper=("R", 1), wall_lower=("L", -1), wall_perimeter=("Rline", "low"),
                         wall_left=("Lline", "mid"), curb=("Ldot0",), floor=("matR",), floor_across=("matrun",))),
    "G5": dict(trace="G5DD", title="SECTION D-D — TYPE G5 (D72B)",
               x=(523.92, 532.35, 566.09, 574.53), y=(231.00, 304.99, 316.24), rw=277.33, ylt=232.4,
               stub_x=574.53, band=270.0, bars=(528.23, 569.44),
               dots=(527.16, 245.30, 570.51, 231.73), mat=(310.69, 309.61),
               h_ext=(604.69, (231.00, 304.99, 316.24)), out=(595.36, 288.9, 300.0, '6" MAX'),
               tags=dict(wall_upper=("R", 1), wall_lower=("L", -1), wall_perimeter=("Rline", "low"),
                         curb=("curbdot", 536.81, 236.04), curb_splice=("typed", 533.9, 241.6),
                         floor=("matR",), floor_across=("matrun",))),
    # D72E GO / GDO (web/d72e_go_sections_trace.py): the same cut, wider
    # interiors; w_in is the interior the sheet is scaled on, pitch_low the
    # sheet's wall-dot pitch below the top 2'-0". Anchors per the frozen
    # 2026-09-19/20 reading: wall_upper / wall_lower on the curb-side (left)
    # wall dots, wall_far on the far wall's bar line, the mats on the floor
    # run and an end-on dot short of the far wall's corner dot.
    "GO": dict(trace="GOAA", module="d72e_go_sections_trace", title="SECTION A-A — TYPE GO (D72E)",
               x=(98.77, 107.20, 152.18, 160.62), y=(300.17, 371.48, 385.54), rw=344.18, ylt=292.96,
               stub_x=160.62, band=333.0, bars=(103.15, 155.53), w_in=32.0, pitch_low=12.51,
               dots=(102.07, 302.08, 156.60, 301.58), mat=(378.58, 377.50),
               h_ext=(190.46, (300.17, 371.48, 385.54)), out=(180.83, 342.78, 366.53, '6" MAX'),
               slab_txt='10"',
               # the mat run is read near the curb-side wall so the two mat tags
               # (run / end-on dot) stay apart on a 2'-8" floor
               tags=dict(wall_upper=("L", 1), wall_lower=("L", -1), wall_far=("Rline", "mid"),
                         floor=("matR2",), floor_across=("matrunL",))),
    "GDO": dict(trace="GDOBB", module="d72e_go_sections_trace", title="SECTION B-B — TYPE GDO (D72E)",
                x=(273.40, 281.83, 361.96, 370.39), y=(299.66, 371.48, 385.54), rw=344.18, ylt=292.45,
                stub_x=370.39, band=331.0, bars=(277.78, 365.31), w_in=57.0, pitch_low=8.43,
                dots=(276.70, 301.58, 366.38, 301.58), mat=(378.58, 377.50),
                h_ext=(400.23, (299.66, 371.48, 385.54)), out=(389.52, 345.44, 366.53, '6" MAX'),
                slab_txt='10"',
                tags=dict(wall_upper=("L", 1), wall_lower=("L", -1), wall_far=("Rline", "mid"),
                          floor=("matR2",), floor_across=("matrun",))),
    "G6": dict(trace="G6EE", title="SECTION E-E — TYPE G6 (D72B)",
               x=(676.85, 685.29, 719.03, 727.46), y=(264.05, 337.90, 349.14), rw=None, ylt=261.8,
               stub_x=None, band=300.0, bars=(681.17, 722.37),
               dots=(680.09, 271.10, 723.44, 267.06), mat=(343.59, 342.51),
               h_ext=(748.01, (264.05, 337.90, 349.14)), out=(739.3, 322.8, 333.9, '6"'),
               tags=dict(wall_upper=("L", 1), wall_lower=("L", -1), wall_right=("Rline", "mid"),
                         floor=("matR",), floor_across=("matrun",))),
}


def _sect_g_sheet(gt: str, *, top: bool = False, h_field: str = "y_dim_ft",
                  interior: str | None = None) -> bytes | None:
    """G3 B-B / G5 D-D / G6 E-E (D72B), from the sheet's own linework
    (2026-11-14, replacing the label overlays on the traced g3B-B / g5sectiond-d
    / g6sectione-e PNGs). Same mechanics as _sect_g1: T moves the wall
    faces, H opens a band in the wall run, the outlet stub (G3, G5) rides with
    the floor, end-on bars re-spaced from the rule spacings. The anchors keep
    each cut's approved reading (see _G_SECT[..]["tags"]).

    ``top``: an Inlet Top on this cut (GO / GDO Inlet Top): stopped at the
    top of the existing box with a break line, no slab, mat or floor tags;
    H is read from ``h_field`` (the top's own height) and runs open-ended
    past the break. The drawn wall never goes under the plan's 2'-0" band."""
    import importlib
    G = _G_SECT[gt]
    TR = _round_pipes(getattr(importlib.import_module("web." + G.get("module", "d72b_g_sections_trace")), G["trace"]))
    W_IN = float(G.get("w_in", 24.0))
    t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
    try:
        h_ft = float(_LIVE_PARAMS.get(h_field) or 6.5)
    except (TypeError, ValueError):
        h_ft = 6.5
    h_in = h_ft * 12.0
    h_draw = max(h_in, 24.0) if top else h_in
    XLO, XLI, XRI, XRO = G["x"]; Y_TOP, Y_SLAB, Y_BOT = G["y"]
    S_PT = (XRI - XLI) / W_IN
    H_SHEET = (Y_SLAB - Y_TOP) / S_PT
    dT = (t_in - 6.0) * S_PT
    dH = (h_draw - H_SHEET) * S_PT
    Y_BAND = G["band"]
    PITCH_LOW = float(G.get("pitch_low", 6.0 * S_PT))
    K = 10.0
    def P(x, y):
        if x < XLI - 0.05: x -= dT
        elif x > XRI + 0.05: x += dT
        if y > Y_BAND: y += dH
        return (x * K, y * K)
    def is_stub(pts):
        if G["stub_x"] is None: return False
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs) > G["stub_x"] - 0.3 and max(xs) > G["stub_x"] + 0.3 and Y_TOP + 30 < min(ys) and max(ys) < Y_SLAB + 1
    def PP(pts):
        if is_stub(pts):
            return [((x + dT) * K, (y + dH) * K) for x, y in pts]
        return [P(x, y) for x, y in pts]
    x0, x1, y0, y1 = XLO - dT, XRO + dT, Y_TOP - (14.0 if gt == "G6" else 0.0), Y_BOT + dH
    fig, ax = _pl_setup((x1 - x0 + 96) * K, (y1 - y0 + 60) * K, G["title"])
    ax.set_xlim((x0 - 46) * K, (x1 + 50) * K); ax.set_ylim((y1 + 30) * K, (y0 - 30) * K)
    # concrete: both walls to the slab, the curb-side wall only above the outlet opening
    rw = None if top else G["rw"]; YLT = G["ylt"]        # a top has no outlet
    if rw is None:
        _pl_fill(ax, [P(XLO, YLT), P(XLI, YLT), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, Y_TOP),
                      P(XRO, Y_TOP), P(XRO, Y_BOT), P(XLO, Y_BOT)])
        if top and G["rw"] is not None:
            # the faces the outlet opening interrupted on the sheet
            _pl_ln(ax, [P(XRO, G["rw"]), P(XRO, Y_SLAB)], _PL_LW)
            _pl_ln(ax, [P(XRI, G["rw"]), P(XRI, Y_SLAB)], _PL_LW)
    else:
        _pl_fill(ax, [P(XLO, YLT), P(XLI, YLT), P(XLI, Y_SLAB), P(XRI, Y_SLAB), P(XRI, Y_BOT), P(XLO, Y_BOT)])
        _pl_fill(ax, [P(XRI, Y_SLAB), P(XRO, Y_SLAB), P(XRO, Y_BOT), P(XRI, Y_BOT)])
        _pl_fill(ax, [P(XRI, Y_TOP), P(XRO, Y_TOP), P(XRO, rw), P(XRI, rw)])
    def glyph(pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return max(xs) < XLO - 2.0 and max(xs) - min(xs) < 12 and max(ys) - min(ys) < 12
    for pts in TR["lines"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if glyph(pts):
            continue                       # lettering the word mask missed
        if top and (is_stub(pts)
                    or (min(ys) > Y_BAND - 2.0 and min(xs) > XLI - 0.5 and max(xs) < XRI + 0.5)
                    or (min(xs) > XRI - 0.5 and G["rw"] is not None and min(ys) > G["rw"] - 4.0)):
            continue                       # outlet pipe and stub, floor benching: the box below
        if is_stub(pts):
            _pl_ln(ax, PP(pts), _PL_LW, z=3.5); continue
        _pl_ln(ax, PP(pts), _PL_LW if (max(xs) - min(xs) > 30 or max(ys) - min(ys) > 30) else _PL_MED)
    for pts in TR["hidden"]:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        if top and min(ys) > Y_BAND - 2.0 and min(xs) > XLI - 0.5 and max(xs) < XRI + 0.5:
            continue                       # the pipe's hidden arc in the floor: the box below
        _pl_ln(ax, PP(pts), _PL_HID, ls=_PL_DASH)
    def dots(pts):
        ax.scatter([q[0] for q in pts], [q[1] for q in pts], s=24, color=_REBAR,
                   edgecolors="white", linewidths=0.5, zorder=6)
    for pts in TR["bars"]:
        if len(pts) >= 7 and max(p[0] for p in pts) - min(p[0] for p in pts) > 15:
            continue                       # the sheet's detail bubble, not steel
        xs_b = [p[0] for p in pts]
        if top and min(xs_b) > XRI - 0.5 and max(xs_b) - min(xs_b) < 0.5:
            # the right wall's vertical stops at the outlet opening on the
            # sheet; a top has no opening, so it runs to the existing box
            pts = [(xs_b[0], min(p[1] for p in pts)), (xs_b[0], Y_SLAB)]
        ax.plot([P(x, y)[0] for x, y in pts], [P(x, y)[1] for x, y in pts], color=_REBAR, lw=1.9,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    def wall_dots(x_sheet, y_first, y_end):
        # 6" over the top 2'-0", the cut's lower pitch below, run straight
        # down the DRAWN wall to y_end (the column is re-spaced, so the H
        # stretch never opens a gap between two dots)
        ys, y = [], y_first
        while y < y_end:
            ys.append(y)
            y += 6.0 * S_PT if y < y_first + 24.0 * S_PT - 0.1 else PITCH_LOW
        dots([(P(x_sheet, 0)[0], yy * K) for yy in ys])
        return ys
    xl_d, yl_d, xr_d, yr_d = G["dots"]
    left = wall_dots(xl_d, yl_d, Y_SLAB + dH - 1.5)
    right = wall_dots(xr_d, yr_d, (rw if rw is not None else Y_SLAB) + dH - 1.0)
    # the curb-top dots the sheet draws beside the fillet / dowel (G5, G6) stay as drawn
    extra = [(x, y) for x, y in TR["dots"] if abs(x - xl_d) > 1.0 and abs(x - xr_d) > 1.0 and y < G["mat"][1] - 2.0]
    dots([P(x, y) for x, y in extra])
    mat = sorted(x for x, y in TR["dots"] if abs(y - G["mat"][1]) < 0.5)
    if not top:
        dots([P(x, G["mat"][1]) for x in mat])
    # -- anchors ----------------------------------------------------------------------
    xl, xr = P(xl_d, 0)[0], P(xr_d, 0)[0]
    lb, rb = P(G["bars"][0], 0)[0], P(G["bars"][1], 0)[0]
    lower_l = [yy for yy in left if yy > yl_d + 24.0 * S_PT + 0.5]
    lower_r = [yy for yy in right if yy > yr_d + 24.0 * S_PT + 0.5]
    def col(side): return (xl, left) if side == "L" else (xr, right)
    for name, spec in G["tags"].items():
        kind = spec[0]
        if top and kind.startswith("mat"):
            continue                       # no slab on a top
        if kind in ("L", "R"):
            x, ys = col(kind); i = spec[1]
            zone(ax, name, x, ys[i] * K, kind="dot", approach="left" if kind == "L" else "right")
        elif kind in ("Lline", "Rline"):
            side = kind[0]
            # the bar line between two end-on dots below the top band; at a
            # short H the lower run may hold one dot or none, then use the
            # whole column (the line is continuous either way)
            ys = lower_l if side == "L" else lower_r
            if len(ys) < 2:
                ys = left if side == "L" else right
            if spec[1] == "low":
                j = max(1, len(ys) - 2)
            else:
                j = max(1, len(ys) // 2)
            y_run = (ys[j - 1] + ys[j]) / 2 if len(ys) > 1 else ys[0] + 1.5 * S_PT
            zone(ax, name, lb if side == "L" else rb, y_run * K, kind="vline",
                 approach="left" if side == "L" else "right")
        elif kind == "Ldot0":
            zone(ax, name, xl, left[0] * K, kind="dot", approach="left")
        elif kind == "curbdot":
            zone(ax, name, *P(spec[1], spec[2]), kind="dot", approach="above")
        elif kind == "typed":
            zone(ax, name, *P(spec[1], spec[2]))
        elif kind == "matR":
            zone(ax, name, *P(mat[-1], G["mat"][1]), kind="dot", approach="below", label_shift=24.0)
        elif kind == "matR2":
            zone(ax, name, *P(mat[-2], G["mat"][1]), kind="dot", approach="below", label_shift=24.0)
        elif kind == "matrun":
            c = len(mat) // 2
            zone(ax, name, *P((mat[c - 1] + mat[c]) / 2, G["mat"][0]), kind="hline", approach="below")
        elif kind == "matrunL":
            zone(ax, name, *P((mat[1] + mat[2]) / 2, G["mat"][0]), kind="hline", approach="below")
    # -- dimensions at the sheet's own positions ------------------------------------------
    FS = 11.0
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    Xp = lambda x: P(x, 0)[0]; Yv = lambda y: P(0, y)[1]
    if top:
        _section_top_crop(ax, y_cut=Yv(Y_SLAB), x0=Xp(XLO), x1=Xp(XRO),
                          zig_x=(Xp((XLO + XLI) / 2), Xp((XRI + XRO) / 2)), K=K)
    for x in (XLO, XLI, XRI, XRO): _pl_ext(ax, [(Xp(x), (y1 + 1.5) * K), (Xp(x), (y1 + 20.0) * K)])
    yd = (y1 + 17.5) * K
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), yd, f"T = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), yd, interior or _in8(W_IN), fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), yd, T, hs_t, outside=True, fs=FS)
    xh_s, (yt, ys_, yb) = G["h_ext"]
    for y in ((yt, ys_) if top else (yt, ys_, yb)): _pl_ext(ax, [P(XRO + 1.5, y), P(xh_s + 4.0, y)])
    xh = Xp(xh_s)
    h_spot = _hs(h_field, label="H", value=_fmt_dim_value(h_field, h_ft))
    if top:
        _pl_dim_v_open(ax, xh, Yv(yt), Yv(ys_), f"H = {fmt_inches(h_in)}", h_spot, fs=FS)
    else:
        _pl_dim_v(ax, xh, Yv(yt), Yv(ys_), f"H = {fmt_inches(h_in)}", h_spot, side=1, fs=FS)
        _pl_dim_v(ax, xh, Yv(ys_), Yv(yb), G.get("slab_txt", '8"'), outside=True, side=1, fs=FS)
    if G["out"] and not top:
        xo, ya, yb2, txt = G["out"]
        _pl_ext(ax, [P(XRO + 1.5, ya), P(xo + 3.0, ya)]); _pl_ext(ax, [P(XRO + 1.5, yb2), P(xo + 3.0, yb2)])
        _pl_dim_v(ax, Xp(xo), Yv(ya), Yv(yb2), txt, side=-1, fs=9.5)
    note = ["TOP OF", "EXISTING BOX"] if top else ["OPTIONAL", "CONST JT"]
    _pl_text(ax, Xp(XLO) - 60, Yv(Y_SLAB) + 30, note, ha="right", fs=10)
    _pl_leader(ax, (Xp(XLO) - 54, Yv(Y_SLAB) + 42), (Xp(XLO) - 40, Yv(Y_SLAB) + 42), (Xp(XLO) - 2, Yv(Y_SLAB) + 3))
    return _to_png(fig)


def _sect_g3() -> bytes | None:
    return _sect_g_sheet("G3")


def _sect_g2(*, height_field="wall_height_ft", height_letter="H",
             height_text=None, height_prefill=None,
             crop_below=None, zone_overrides=None) -> bytes | None:
    """Section C-C: the pipe-penetration section shared by G2 and G4. Interior
    is the live X interior (2'-11 3/8" Min, or pipe OD + 3")."""
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9))
    x_ext = float(_LIVE_PARAMS.get("x_dim_ft", 5.5)) * 12.0
    bx = ((0.040, 0.123), (0.123, 0.679), (0.679, 0.763))
    lw = (bx[0][0] + bx[0][1]) / 2      # left wall bar line
    rw = (bx[2][0] + bx[2][1]) / 2      # right wall bar line
    return _section_overlay(
        "g2sectionC-Cdrawing.png", "SECTION C-C — TYPE G2 OR G4 (D72B)",
        height_field=height_field, height_letter=height_letter,
        height_text=height_text, height_prefill=height_prefill,
        hy=(0.910, 0.333), fy=(0.333, 0.217), by=0.053, bx=bx,
        interior=_in8(max(x_ext - 2 * t_in, 0)), floor="8\" Max",
        hs_int=_hs("x_dim_ft", mode="interior", label="X interior"),
        # This base draws two things the shared geometry has no name for: the
        # deck mat tucked under the grate at the top left, and the pipe ring
        # mid-interior. Both are unambiguous on a C-C cut.
        # Placement on this cut follows Dane's marked-up C-C (2026-08-26).
        #
        # "gutter" overrides the shared mid-interior point, which on this cut
        # is empty air: the A bars are the mat row under the B bars (his
        # "A-Bars @5oc MK504" against "B-Bars MK400").
        #
        # Both verticals ARE on this section, one per wall, and his sketch
        # names them by their tops: MK502 on the left wall "bend over 10" tail
        # after 1st pour" is the deck-support vert (wall_bottom), MK503 on the
        # right wall "no tail at top" is the grate-side one (wall_grate_side).
        # That is the wall question the shared geometry refused to guess.
        #
        # The outside right angle reads off the left wall on his sheet, not
        # down at the slab corner where the shared point puts it.
        #
        # Waldo's C-C markup (2026-09-12) agrees on every wall and pins the
        # spot: 400 and 504 on the two deck rows, 506 where the hoop closes
        # at the grate, 505 on the outer bars at the top of the left wall,
        # 502 on the left vertical low, 600 and 500 on the right wall's
        # fourth and lowest dots, 503 on the right vertical below them. The
        # cut runs across the 4'-0" X interior, so the 4'-0" mat bars lie in
        # the page as the floor line and the 5'-0" ones cross it as dots.
        #
        # Waldo's corrected C-C (Diagramcorrection, 2026-09-13) moves the
        # audit from "near the right wall" to "on the right bar", so every
        # anchor below is an ink SPEC (web/ink_anchors.py) resolved on the
        # base's own pixels, not a typed coordinate:
        #   400  B bars      the top deck row, a mid dot
        #   504  A bars      the lower deck row, a mid dot
        #   506  hoop        the hoop's right leg, the vertical stroke that
        #                    closes it at the grate
        #   505  RA1         the OUTER left bar line (x~0.060), up where its
        #                    dots are; the V1 line is the next one in
        #   502  V1          the inner left bar line (x~0.087), low
        #   600  H1          right wall dot column, second from the top
        #   500  H3          right wall dot column, the lowest one drawn
        #   503  V2          the right bar line (x~0.718), mid height
        #   BM1  Y mat 4'-0" a mid dot of the floor row (they cross the cut)
        #   BM2  X mat 5'-0" the floor line itself, between two dots (the
        #                    in-page width of C-C is X)
        # The pipe ring is the OPENING, not a bar, so no pipe zone is
        # registered on this cut (bar_zones routes PB1/PB2 to None here).
        # Detailer hints (Waldo, 2026-09-19, approved C-C composition B):
        # 400 and 506 are called from ABOVE with plumb leaders; the rest
        # keep the placer's outward choice.
        extra_zones=[("deck",            ("dot_in", 0.10, 0.870, 0.36, 0.910, 0, "from:above")),
                     ("gutter",          ("dot_in", 0.10, 0.815, 0.36, 0.855, 0)),
                     ("grate_level",     ("vline",  0.317, 0.858, 0.012, "from:above")),
                     ("wall_bottom",     ("vline",  0.087, 0.430, 0.012)),
                     ("wall_grate_side", ("vline",  0.718, 0.550, 0.012)),
                     ("corner_outside",  ("vline",  0.060, 0.790, 0.012)),
                     ("wall_upper",      ("dot_in", 0.70, 0.780, 0.75, 0.920, 1)),
                     ("wall_lower",      ("dot_in", 0.70, 0.300, 0.75, 0.560, -1)),
                     ("floor",           ("dot_in", 0.12, 0.270, 0.70, 0.310, 0)),
                     ("floor_across",    ("hline",  0.640, 0.276, 0.010))],
        crop_below=crop_below, zone_overrides=zone_overrides)


def _sect_g5() -> bytes | None:
    return _sect_g_sheet("G5")


def _sect_g6() -> bytes | None:
    return _sect_g_sheet("G6")


def _sect_g2_expanded() -> bytes | None:
    """Section F-F: the expanded G2/G4 corner. Unlike the body sections this one
    carries no H and no T slot — every dimension on it (10", 12", 2") is a plan
    constant. Its value is the corner REINFORCEMENT: hoop type B with the upper
    and lower "A" bars, which appears nowhere else in the app. Labelled with the
    sheet's own fixed values plus a bar note."""
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9))
    labels = [
        (0.244, 0.952, "10\"", _FS_T, 0),          # left A-bar offset
        (0.662, 0.971, "10\"", _FS_T, 0),          # right A-bar offset
        (1.0 + _PLAN_PADR * 0.42, 0.742, "12\"", _FS_DIM, 0),   # slab depth
        (0.055, 0.474, "2\"", _FS_T, 0),           # cover at the wall face
    ]
    # Expanded corner: A-bar offsets at x 0.244 and 0.662 bracket the deck, the
    # 12" slab band sits at y~0.742, and the wall-face cover fixes x~0.055.
    #
    # Bar-tag anchors are ink SPECS (web/ink_anchors.py) resolved on this
    # base's own pixels, the same way as the approved C-C / H-H, so every
    # arrowhead lands on its bar rather than in the concrete beside it.
    # Targets read against D72B's own F-F callouts (2026-09-27):
    #   deck            "B" bars: top-row dot, called from above (clear of
    #                   the left 10" dimension's extension line)
    #   gutter          lower "A" bars: lower-row dot, called from below
    #   grate_level     hoop type B: the top line of the long loop, from
    #                   above, between a B-bar line and a top dot
    #   wall_right      top-2' horizontals: right wall, upper dot
    #   wall_lower      below-2' horizontals: right wall, lowest dot
    #   wall_upper      X horizontals, top 2': left wall, upper dot
    #   wall_left_lower X horizontals below 2': left wall, lowest dot
    #   wall_bottom     inside verticals: the right inner L (10" foot),
    #                   reached from the opening side
    #   corner_outside  outside right angle: the right OUTER bar (D72B's
    #                   "#5 right-angle @ 6", short deck leg), from outside
    # wall_grate_side (straight grate verticals) is left as it was: F-F draws
    # no straight vertical, so its target is an open question for review.
    zn = [("deck",            ("dot_in", 0.36, 0.80, 0.40, 0.83, 0, "from:above")),
          ("grate_level",     ("hline",  0.5048, 0.7761, 0.008, "from:above")),
          ("expanded_strip",  0.47, 0.745),
          ("gutter",          ("dot_in", 0.29, 0.65, 0.33, 0.69, 0, "from:below")),
          # Both walls are drawn on F-F, so the two wall families get one each.
          ("wall_left",       0.212, 0.549),
          ("wall_upper",      ("dot_in", 0.15, 0.49, 0.17, 0.52, 0, "from:left")),
          ("wall_left_lower", ("dot_in", 0.15, 0.17, 0.17, 0.20, 0, "from:left")),
          ("wall_right",      ("dot_in", 0.73, 0.49, 0.76, 0.52, 0, "from:right")),
          ("wall_top",        0.212, 0.500),
          ("wall_grate_side", 0.212, 0.424),
          ("wall_bottom",     ("vline",  0.7266, 0.4251, 0.010, "from:left")),
          ("wall_lower",      ("dot_in", 0.73, 0.17, 0.76, 0.20, 0, "from:right")),
          ("corner_outside",  ("vline",  0.7605, 0.2535, 0.008, "from:right"))]
    return _plan_overlay_png(
        "g2expandedsecf-f.png",
        "SECTION F-F — EXPANDED TYPE G2 OR G4 (D72B)", labels,
        padl=0.10, padr=_PLAN_PADR, zones=zn,
        legend=[f"T = {_in8(t_in)}"])


def _sect_g_gg() -> bytes | None:
    """Section G-G: the EXPANDED G2/G4 corner taken along the L2 extension.

    F-F cuts the same corner across the short way; G-G runs the length of the
    expanded strip, which is why L2 is the dimension on it. T and L2 are live;
    the 1'-0" slab depth and the 2"/1 1/2" covers are plan constants.
    """
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9))
    # Same L2 the F-F page and the engine use: what is left of the expanded
    # interior once the standard 2'-11 3/8" grate bay is taken out, per side.
    _yf, _yv, _yl = _yexp_source()
    yexp_int = _yv * 12.0 - 2 * t_in
    L2 = max((yexp_int - 35.375) / 2.0, 0)
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    labels = [
        # bottom chain, ticks at x 0.126 / 0.248 / 0.775
        (0.187, 0.012, f"T = {T}", _FS_T, 0, hs_t),
        (0.512, 0.012, f"L2 = {_in8(L2)}", _FS_DIM, 0,
         _hs(_yf, mode="interior", label=_yl)),
        # right column: the 12" slab depth, dim line y 0.894-0.725
        (1.0 + _PLAN_PADR * 0.42, 0.810, "1'-0\"", _FS_T, 0),
    ]
    # ---- Bar-tag zones ----
    # Anchors are this base's own dots: the top mat at y 0.847, the lower "A"
    # bars at 0.766, the hoop corner at (0.739, 0.799), and the wall's single
    # dot column at x 0.174 running down from the deck.
    # Anchors per Waldo's G-G markup (2026-09-12): B bars on the top deck row,
    # A bars on the lower, the NOTCHED hoop at the corner, above-2' at the
    # top wall dot and below-2' at the bottom one, the verticals on the
    # inner bar (x 0.194) and the outside right angle -- bent over 2'-1" in
    # the field -- on the outer bar (x 0.153), both mid-wall. This cut runs
    # along L2, so the deck steel here is the E-strip pair (A2/B2) and the
    # right angle is RA2; the bar table routes those families here and
    # keeps the L1 ones (A1/B1/RA1, the regular hoop) off this page.
    zn = [
        ("deck",            0.418, 0.847),  # B2, top row
        ("gutter",          0.418, 0.766),  # A2, lower row
        ("grate_level",     0.739, 0.799),  # HP2 notched hoop, at the corner
        ("wall_upper",      0.174, 0.649),  # above 2', top wall dot
        ("wall_bottom",     0.194, 0.462),  # V1, inner vertical
        ("corner_outside",  0.153, 0.462),  # RA2, outer vertical
        ("wall_grate_side", 0.194, 0.337),  # V2, inner vertical, lower
        ("wall_lower",      0.174, 0.150),  # below 2', bottom wall dot
    ]
    return _plan_overlay_png(
        "sectiong-g.png",
        "SECTION G-G — EXPANDED TYPE G2 OR G4 (D72B)", labels,
        padl=0.04, padr=_PLAN_PADR, zones=zn, fs_scale="auto",
        legend=["3\" fillet, 1\" chamfer"])


# ── G2 / G4 SECTIONS C-C, H-H, G-G, F-F from the D72B sheet (2026-11-14) ─────
# web/d72b_g2_sections_trace.py, replayed like the G3 / G5 / G6 cuts (owner,
# 2026-11-14: "lets try on g2"). C-C is live: T moves the wall faces, H opens
# a band in the wall run (dragged on its dimension), the wall dot columns are
# re-filled at the sheet's lower pitch so the stretch never leaves a gap.
# H-H, G-G and F-F are the corner details, fixed geometry; T and L2 print
# their values (click to edit). Every zone keeps the reading of the approved
# overlays (Waldo's C-C / H-H / G-G markups, 2026-09-12/13; D72B F-F
# callouts, 2026-09-27). The G2 Tops run the same pages (owner, 2026-11-14:
# "and g2 expanded and their tops too"); the G2 Inlet Top C-C keeps its
# upper-half crop. The traced-overlay drawers (_sect_g2, _sect_hh, _sect_g_gg,
# _sect_g2_expanded) stay below, unregistered.

def _g2_trace(key: str) -> dict:
    from web import d72b_g2_sections_trace as _tr
    return _round_bends(_round_pipes(getattr(_tr, key)))


def _g2_sheet_png(key: str, title: str, P, *, fill=(), dims=(), names=(), zones=(),
                  extent=None, cols=(), pad=(34, 40, 22, 26), PP=None, cut=None,
                  TR=None, dotmap=None, post=None) -> bytes:
    """Replay one G2 sheet view through the map ``P`` (sheet pt -> canvas).
    ``dims``: ("h"|"v", a, b, at, text, spot, ext, kw) in sheet points, ``ext``
    as ((x0, y0), (x1, y1)) pairs; ``names``: (lines, text xy, leader pts...);
    ``zones``: (name, kind, sheet xy, approach, label_shift); ``cols``: wall
    dot columns (x, pitch) re-filled after the map opens a gap in them. ``PP``
    maps a whole path when a part must move as one (the C-C pipe). ``cut``
    = (sheet y, x0, x1, zigzag xs): nothing below y is drawn, a long-break
    line closes the section there (the G2 Inlet Top C-C)."""
    TR = TR if TR is not None else _g2_trace(key)
    K = 10.0
    if PP is None:
        PP = lambda p: [P(*q) for q in p]
    pts = [q for k in ("lines", "bars", "hidden") for p in TR[k] for q in p]
    if extent is None:
        mp = [P(*q) for q in pts]
        extent = (min(a for a, _ in mp) / K, max(a for a, _ in mp) / K,
                  min(b for _, b in mp) / K, max(b for _, b in mp) / K)
    x0, x1, y0, y1 = extent
    fig, ax = _pl_setup((x1 - x0 + pad[0] + pad[1]) * K, (y1 - y0 + pad[2] + pad[3]) * K, title)
    ax.set_xlim((x0 - pad[0]) * K, (x1 + pad[1]) * K)
    ax.set_ylim((y1 + pad[3]) * K, (y0 - pad[2]) * K)
    for poly in fill:
        _pl_fill(ax, [P(*q) for q in poly])
    for p in TR["lines"]:
        xs = [q[0] for q in p]; ys = [q[1] for q in p]
        long_ = max(xs) - min(xs) > 20 or max(ys) - min(ys) > 20
        _pl_ln(ax, PP(p), _PL_LW if long_ else _PL_MED)
    for p in TR["hidden"]:
        _pl_ln(ax, PP(p), _PL_HID, ls=_PL_DASH)
    for p in TR["bars"]:
        q = PP(p)
        ax.plot([a for a, _ in q], [b for _, b in q], color=_REBAR, lw=1.8,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    dots = [(dotmap or P)(x, y) for x, y in TR["dots"]]
    tagged = [P(*xy) for _n, kind, xy, *_ in zones if kind == "dot"]
    for cx, pitch in cols:              # re-fill a stretched wall column
        col = sorted(d for (sx, _), d in zip(TR["dots"], dots) if abs(sx - cx) < 0.8)
        gap = pitch * K
        for (ax_, ay), (_bx, by) in zip(col, col[1:]):
            n = int((by - ay) / gap + 0.35)
            dots += [(ax_, ay + (by - ay) * i / n) for i in range(1, n)]
        # a shrunk wall pushes the lower dots onto the upper ones: keep one,
        # and when a tag points at one of the pair, keep that one (a short,
        # wide box hid the below-2'-0" bar its tag points at, 2026-11-18)
        keep, last, last_tag = [], None, False
        for d in sorted((d for d in dots if abs(d[0] - P(cx, 0.0)[0]) < 0.8 * K), key=lambda d: d[1]):
            tag = any(abs(d[0] - tx) < 0.8 * K and abs(d[1] - ty) < 0.3 * K for tx, ty in tagged)
            if last is None or d[1] - last >= 3.0 * K or (tag and last_tag):
                keep.append(d)
            elif tag:
                keep[-1] = d                # the tagged bar stays, its neighbour goes
            else:
                continue
            last, last_tag = d[1], tag
        dots = [d for d in dots if abs(d[0] - P(cx, 0.0)[0]) >= 0.8 * K] + keep
    if cut is not None:                 # no half dot at the break
        dots = [d for d in dots if d[1] < P(cut[1], cut[0])[1] - 2.0 * K]
    for x, y in dots:
        ax.add_patch(plt.Circle((x, y), 0.62 * K, fc=_REBAR, ec="none", zorder=6))
    if cut is not None:
        yc, cx0, cx1, zz = cut
        top_ = (y0 - pad[2]) * K
        keep = plt.Rectangle(((x0 - pad[0]) * K, top_), (x1 - x0 + pad[0] + pad[1]) * K,
                             P(cx0, yc)[1] - top_, transform=ax.transData)
        for art in list(ax.lines) + list(ax.patches) + list(ax.collections):
            art.set_clip_path(keep)
        _section_break_line(ax, P(cx0, yc)[1], P(cx0, yc)[0] - 1.5 * K, P(cx1, yc)[0] + 1.5 * K,
                            zigzags=[P(z, yc)[0] for z in zz], amp=0.9 * K, half=0.8 * K)
    for kind, a, b, at, txt, spot, ext, kw in dims:
        for e in ext:
            _pl_ext(ax, [P(*e[0]), P(*e[1])])
        fn = _junc_fixed if not kw.pop("drag", False) else (lambda f, *z, spot=None, **k: f(*z, spot, **k))
        if kw.pop("open_end", False):
            # a dimension that runs on past a break: one arrow, at the top
            xa, ya = P(at, a); _xb, yb = P(at, b)
            _pl_ln(ax, [(xa, ya), (xa, yb)], _PL_THIN, color=_DIM)
            _pl_tri(ax, (xa, ya), "u")
            tk = dict(rotation=90, ha="left", va="center", fontsize=kw.get("fs", _PL_FS), color=_LABEL,
                      zorder=6, path_effects=_pl_halo(), fontweight="bold")
            if spot:
                _hot(ax, xa + 6, (ya + yb) / 2, txt, spot, **tk)
            else:
                ax.text(xa + 6, (ya + yb) / 2, txt, **tk)
            continue
        if kind == "h":
            fn(_pl_dim_h, ax, P(a, at)[0], P(b, at)[0], P(a, at)[1], txt, spot=spot, **kw)
        else:
            fn(_pl_dim_v, ax, P(at, a)[0], P(at, a)[1], P(at, b)[1], txt, spot=spot, **kw)
    for lines_, txy, *lead in names:
        _pl_text(ax, *P(*txy), lines_, ha="left", fs=9.5)
        if lead:
            _pl_leader(ax, *[P(*q) for q in lead])
    if post is not None:
        post(ax)
    for name, kind, xy, frm, shift in zones:
        zone(ax, name, *P(*xy), kind=kind, approach=frm, label_shift=shift)
    return _to_png(fig)


def _g2_e(*pairs):
    return tuple(pairs)


# The G2 Inlet Top C-C is the UPPER inlet only (Waldo 2026-11-07/08: crop it,
# with a proper section break): the cut runs just above the pipe opening and
# below the lowest wall dots kept; the T | interior | T chain sits under it.
_G2_TOP_CC_CUT = 289.6


def _sect_g2_cc_sheet(*, height_field: str = "wall_height_ft", top: bool = False,
                      crop: bool = False) -> bytes | None:
    """Section C-C (D72B), G2 / G4 / Expanded G2: the box across the X
    interior with the pipe, from the sheet. T and H live (H drags).

    ``top``: a G2 Top, whose height slot is Total H from the engine's
    g2exptop_box_height() (printed "Total H" + value only when entered,
    Waldo 2026-09-26). ``crop``: the G2 Inlet Top's upper half only."""
    XLO, XLI, XRI, XRO = 370.43, 378.86, 435.29, 443.73
    Y_TOP, Y_SLAB, Y_BOT, BAND = 257.47, 326.47, 340.53, 293.0
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9) or 9)
    x_ext = float(_LIVE_PARAMS.get("x_dim_ft", 5.5) or 5.5) * 12.0
    if top:
        from vistadetail.engine.rules.inlet_wall_rules import g2exptop_box_height
        h_ft, entered = g2exptop_box_height(_LIVE_PARAMS.get("total_height_ft"),
                                            float(_LIVE_PARAMS.get("wall_height_ft") or 0.0))
        height_field = "total_height_ft"
        top_val = _fmt_dim_value("total_height_ft", h_ft)
        if not h_ft or h_ft <= 0:          # nothing typed yet: draw a usual box
            h_ft = 6.0
        h_text = f"Total H\n{top_val}" if entered else "Total H"
        h_spot = _hs("total_height_ft", label="Total H", value=top_val if entered else "")
    else:
        try:
            h_ft = float(_LIVE_PARAMS.get(height_field) or 6.5)
        except (TypeError, ValueError):
            h_ft = 6.5
        h_text = f"H = {fmt_inches(h_ft * 12.0)}"
        h_spot = _hs(height_field, label="H", value=_fmt_dim_value(height_field, h_ft))
    w_in = max(x_ext - 2 * t_in, 35.375)
    S = (XRI - XLI) / w_in                       # sheet pt per inch at the job's interior
    dT = t_in * S - (XLI - XLO)
    # a short box shrinks no further than keeps the slab under the stretch band
    dH = 0.0 if crop else max(h_ft * 12.0 * S - (Y_SLAB - Y_TOP), BAND + 8.0 - Y_SLAB)
    K = 10.0

    def P(x, y):
        if x < XLI - 0.05:
            x -= dT
        elif x > XRI + 0.05:
            x += dT
        if y > BAND:
            y += dH
        return (x * K, y * K)
    T = _in8(t_in)
    hs_t = _hs("wall_thick_in", label="T (wall thickness)")
    YC = _G2_TOP_CC_CUT + 10.0 if crop else 360.29          # the T | interior | T chain
    Y_EXT = _G2_TOP_CC_CUT + 1.5 if crop else 342.1
    chain = (
        ("h", XLO, XLI, YC, f"T = {T}", hs_t,
         _g2_e(((XLO, Y_EXT), (XLO, YC + 1.6)), ((XLI, Y_EXT if crop else 328.05), (XLI, YC + 1.6))),
         dict(outside=True, fs=10.5)),
        ("h", XLI, XRI, YC, _in8(w_in) if x_ext - 2 * t_in >= 35.375 else "2'-11 3/8\" MIN",
         _hs("x_dim_ft", mode="interior", label="X interior"),
         (), dict(fs=10.5)),
        ("h", XRI, XRO, YC, T, hs_t,
         _g2_e(((XRO, Y_EXT), (XRO, YC + 1.6)), ((XRI, Y_EXT if crop else 328.05), (XRI, YC + 1.6))),
         dict(outside=True, fs=10.5)),
    )
    if crop:
        # Total H runs on past the break: one arrow, at the top
        dims = (("v", Y_TOP, _G2_TOP_CC_CUT + 6.0, 470.0, h_text, h_spot,
                 _g2_e(((404.2, Y_TOP), (471.6, Y_TOP))), dict(side=1, fs=11.0, open_end=True)),) + chain
        zones_drop = {"floor", "floor_across"}
    else:
        dims = (
        ("v", Y_TOP, Y_SLAB, 484.0, h_text, h_spot,
         _g2_e(((404.2, Y_TOP), (485.6, Y_TOP)), ((436.9, Y_SLAB), (485.6, Y_SLAB))),
         dict(side=1, fs=11.0, drag=True)),
        ("v", Y_SLAB, Y_BOT, 484.0, '10"', None, _g2_e(((445.3, Y_BOT), (485.6, Y_BOT))),
         dict(side=1, outside=True, fs=10.0)),
        ("v", 322.25, Y_SLAB, 470.0, '8" Max', None, _g2_e(((408.65, 322.25), (471.6, 322.25))),
         dict(side=1, outside=True, fs=9.5)),
        ) + chain
        zones_drop = set()
    names = () if crop else ((["OPTIONAL", "CONST JT"], (334.0, 345.0), (352.0, 346.5), (370.8, 327.3)),)
    fill = ([(370.43, 258.03), (400.97, 258.03), (400.97, 259.43), (401.6, 265.37), (401.6, 269.17),
             (400.27, 270.5), (382.03, 270.5), (378.86, 273.67), (378.86, 326.47), (435.29, 326.47),
             (435.29, 261.82), (435.92, 255.75), (442.95, 255.01), (443.73, 255.7), (443.73, 340.53),
             (370.43, 340.53)],)
    zones = (("deck", "dot", (385.97, 260.56), "above", None),
             ("gutter", "dot", (391.8, 268.57), None, None),
             ("grate_level", "vline", (398.38, 264.6), "above", None),
             ("corner_outside", "vline", (372.54, 281.0), None, None),
             ("wall_bottom", "vline", (375.59, 311.0), None, None),
             ("wall_upper", "dot", (440.49, 263.59), None, None),
             ("wall_grate_side", "vline", (439.41, 296.0), "right", None),
             ("wall_lower", "dot", (440.49, 317.64), None, None),
             ("floor", "dot", (410.68, 332.5), "left", None),
             ("floor_across", "hline", (421.0, 333.57), None, None))
    # the pipe opening rides down whole with the floor (it straddles the
    # band); on a box shorter than the sheet's it shrinks about its invert so
    # it stays clear of the deck (the sheet draws no pipe size)
    PIPE_TOP, PIPE_INV, PIPE_X = 289.93, 323.6, 407.08
    f = min(1.0, max(0.25, (PIPE_INV + dH - 273.5) / (PIPE_INV - PIPE_TOP)))

    if crop:
        # the marks whose standard targets fall under the cut move to the
        # same bars higher up (as the frozen crop did): 500 to the lowest
        # visible right-wall dot, the two verticals to their own lines
        moved = {"wall_lower": (440.49, 284.19), "wall_bottom": (375.59, 283.0),
                 "wall_grate_side": (439.41, 281.6)}
        zones = tuple((n, k, moved.get(n, xy), a, ls) for n, k, xy, a, ls in zones
                      if n not in zones_drop)

    def PP(p):
        if all(389.0 <= x <= 425.5 for x, _ in p) and min(y for _, y in p) > 289.0:
            return [((PIPE_X + (x - PIPE_X) * f) * K, (PIPE_INV + (y - PIPE_INV) * f + dH) * K)
                    for x, y in p]
        return [P(*q) for q in p]
    return _g2_sheet_png("G2CC", "SECTION C-C — TYPE G2 OR G4 (D72B)", P, fill=fill, dims=dims,
                         names=names, zones=zones, cols=((373.8, 16.31), (440.49, 16.32)),
                         pad=(36, 56, 6 if crop else 16, 14 if crop else 30), PP=PP,
                         extent=(XLO - dT, XRO + dT, 251.3, _G2_TOP_CC_CUT + 12.0) if crop else None,
                         cut=(_G2_TOP_CC_CUT, XLO, XRO, (374.6, 439.6)) if crop else None)


def _g2_fixed(x, y):
    return (x * 10.0, y * 10.0)


def _sect_hh_sheet() -> bytes | None:
    """Section H-H (D72B): the standard G2 / G4 corner along L1, as drawn.
    T prints the job's value (click to edit); L1 stays a letter (the engine
    has no L1 for the standard inlet)."""
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9) or 9)
    dims = (
        ("v", 418.41, 443.71, 471.25, '12"', None,
         _g2_e(((435.2, 418.41), (472.8, 418.41)), ((436.2, 443.71), (472.8, 443.71))), dict(side=1, fs=10.0)),
        ("h", 383.65, 404.73, 412.74, '10"', None,
         _g2_e(((383.65, 411.2), (383.65, 428.4)), ((404.73, 411.2), (404.73, 426.3))), dict(fs=10.0)),
        ("v", 418.41, 421.48, 369.51, '2"', None,
         _g2_e(((367.9, 418.41), (372.3, 418.41)), ((367.9, 421.48), (390.7, 421.48))), dict(side=-1, outside=True, fs=9.5)),
        ("h", 373.90, 378.11, 444.53, '2"', None, (), dict(outside=True, fs=9.5)),
        ("h", 373.90, 390.78, 508.14, f"T = {_in8(t_in)}", _hs("wall_thick_in", label="T (wall thickness)"),
         _g2_e(((373.9, 499.2), (373.9, 509.7)), ((390.78, 499.2), (390.78, 509.7))), dict(fs=10.5)),
        ("h", 390.78, 434.60, 508.14, "L1", None, _g2_e(((434.6, 473.8), (434.6, 509.7))), dict(fs=10.5)),
    )
    names = ((["3\" FILLET"], (402.0, 456.0), (401.5, 455.0), (394.5, 447.2)),
             (["1\" CHAMFER"], (440.0, 450.0), (439.5, 449.0), (433.8, 442.6)))
    fill = ([(373.9, 418.41), (433.66, 418.41), (434.6, 427.31), (434.6, 441.6), (432.49, 443.71),
             (397.11, 443.71), (390.78, 450.04), (390.78, 497.6), (373.9, 497.6)],)
    zones = (("deck", "dot", (416.58, 423.47), None, None),
             ("gutter", "dot", (416.57, 439.49), None, None),
             ("grate_level", "vline", (430.38, 432.0), None, None),
             ("wall_upper", "dot", (381.05, 457.44), None, None),
             ("wall_bottom", "vline", (383.65, 468.0), None, None),
             ("corner_outside", "vline", (378.11, 466.0), None, None),
             ("wall_lower", "dot", (381.05, 493.33), None, None))
    return _g2_sheet_png("G2HH", "SECTION H-H — TYPE G2 OR G4 (D72B)", _g2_fixed, fill=fill, dims=dims,
                         names=names, zones=zones, pad=(14, 46, 10, 14))


def _sect_g_gg_sheet() -> bytes | None:
    """Section G-G (D72B): the expanded G2 / G4 corner along L2. T and L2
    print the job's values (click to edit); covers and the 1'-0" slab are
    the sheet's."""
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9) or 9)
    _yf, _yv, _yl = _yexp_source()
    L2 = max((_yv * 12.0 - 2 * t_in - 35.375) / 2.0, 0)
    dims = (
        ("v", 380.92, 406.22, 337.40, "1'-0\"", None,
         _g2_e(((318.0, 380.92), (339.0, 380.92)), ((316.8, 406.22), (339.0, 406.22))), dict(side=1, fs=10.0)),
        ("v", 380.92, 385.14, 223.56, '2"', None,
         _g2_e(((222.0, 380.92), (226.6, 380.92)), ((222.0, 385.14), (233.6, 385.14))), dict(side=-1, outside=True, fs=9.5)),
        ("h", 228.17, 232.39, 412.92, '2"', None, (), dict(outside=True, fs=9.5)),
        ("h", 312.03, 315.20, 417.99, '1 1/2"', None,
         _g2_e(((312.03, 402.4), (312.03, 419.6)), ((315.2, 409.7), (315.2, 419.6))), dict(outside=True, fs=9.5)),
        ("v", 402.00, 406.22, 329.03, '2"', None, _g2_e(((312.5, 402.0), (330.6, 402.0))),
         dict(side=-1, outside=True, fs=9.5)),
        ("h", 228.17, 245.06, 503.21, f"T = {_in8(t_in)}", _hs("wall_thick_in", label="T (wall thickness)"),
         _g2_e(((228.17, 494.3), (228.17, 504.8)), ((245.06, 494.3), (245.06, 504.8))), dict(fs=10.5)),
        ("h", 245.06, 315.20, 503.21, f"L2 = {_in8(L2)}", _hs(_yf, mode="interior", label=_yl),
         _g2_e(((315.2, 419.6), (315.2, 504.8))), dict(fs=10.5)),
    )
    names = ((["3\" FILLET"], (256.0, 422.0), (255.5, 421.0), (248.5, 409.6)),
             (["1\" CHAMFER"], (318.0, 398.0), (317.5, 397.5), (314.3, 405.1)))
    fill = ([(228.17, 380.92), (308.87, 380.92), (308.87, 389.82), (315.2, 389.82), (315.2, 404.12), (313.1, 406.22),
             (251.39, 406.22), (245.06, 412.55), (245.06, 492.67), (228.17, 492.67)],)
    zones = (("deck", "dot", (267.66, 388.23), None, None),
             ("gutter", "dot", (278.27, 399.9), None, None),
             ("grate_level", "vline", (312.03, 397.4), None, None),
             ("wall_upper", "dot", (235.32, 416.76), None, None),
             ("wall_bottom", "vline", (237.93, 443.0), None, None),
             ("corner_outside", "vline", (232.39, 443.0), None, None),
             ("wall_grate_side", "vline", (237.93, 462.0), None, None),
             ("wall_lower", "dot", (235.32, 488.55), None, None))
    return _g2_sheet_png("G2GG", "SECTION G-G — EXPANDED TYPE G2 OR G4 (D72B)", _g2_fixed, fill=fill,
                         dims=dims, names=names, zones=zones, pad=(14, 30, 12, 14))


def _sect_g2_expanded_sheet() -> bytes | None:
    """Section F-F (D72B): the expanded G2 / G4 corner across, as drawn; the
    10" A-bar offsets, the 12" slab and the 2" cover are the sheet's."""
    dims = (
        ("v", 452.21, 469.07, 596.23, '12"', None,
         _g2_e(((580.6, 452.21), (597.8, 452.21)), ((569.3, 469.07), (597.8, 469.07))), dict(side=1, fs=10.0)),
        ("h", 513.28, 527.34, 447.24, '10"', None,
         _g2_e(((513.28, 445.7), (513.28, 459.6)), ((527.34, 445.7), (527.34, 458.2))), dict(fs=10.0)),
        ("h", 558.44, 572.50, 445.84, '10"', None,
         _g2_e(((558.44, 444.3), (558.44, 458.2)), ((572.5, 444.3), (572.5, 459.6))), dict(fs=10.0)),
        ("h", 506.78, 509.59, 480.52, '2"', None, (), dict(outside=True, fs=9.5)),
    )
    fill = ([(506.78, 452.21), (579.0, 452.21), (579.0, 509.07), (567.76, 509.07), (567.76, 469.07),
             (518.03, 469.07), (518.03, 509.07), (506.78, 509.07)],)
    zones = (("deck", "dot", (543.01, 455.58), "above", None),
             ("grate_level", "hline", (550.1, 458.33), "above", None),
             ("expanded_strip", "hline", (536.0, 464.91), None, None),
             ("gutter", "dot", (527.47, 466.26), "below", None),
             ("wall_left", "vline", (513.29, 486.0), None, None),
             ("wall_upper", "dot", (511.56, 478.23), "left", None),
             ("wall_left_lower", "dot", (511.56, 502.16), "left", None),
             ("wall_right", "dot", (574.23, 478.23), "right", None),
             ("wall_top", "vline", (509.59, 470.0), None, None),
             ("wall_grate_side", "vline", (513.29, 496.0), None, None),
             ("wall_bottom", "vline", (572.49, 485.0), "left", None),
             ("wall_lower", "dot", (574.23, 502.16), "right", None),
             ("corner_outside", "vline", (576.19, 492.0), "right", None))
    return _g2_sheet_png("G2FF", "SECTION F-F — EXPANDED TYPE G2 OR G4 (D72B)", _g2_fixed, fill=fill,
                         dims=dims, zones=zones, pad=(14, 34, 14, 12))


# ── The no-pipe plans ────────────────────────────────────────────────────────
# D72B draws every G plan with a pipe stub, but the engine models no pipe for
# G1/G3/G5 -- there is no pipe input on the template and no pipe bar in the
# barlist -- so the no-pipe trace is the one that matches what gets fabricated.
# It rides alongside the with-pipe page rather than replacing it: the pipe
# version is the sheet as printed, and a detailer wants both in front of them.

def _plan_g1_nopipe() -> bytes | None:
    return _plan_g_sheet("G1", pipe=False)


def _plan_g3_nopipe() -> bytes | None:
    return _plan_g_sheet("G3", pipe=False)


def _plan_g5_nopipe() -> bytes | None:
    return _plan_g_sheet("G5", pipe=False)


def _plan_g6_nopipe() -> bytes | None:
    """D72B draws the G6 plan with its stub leaving the top wall; the engine
    models no pipe for the G6 either (2026-11-20, the last G plan without
    this page)."""
    return _plan_g_sheet("G6", pipe=False)


def _sect_hh() -> bytes | None:
    """Section H-H: the STANDARD G2/G4 corner (the expanded one is F-F). T is
    live on the bottom row; L1 stays a letter, as it does on the plan, because
    the engine has no L1 for the standard inlet. Everything else on this base
    (10", 12", 2") is a plan constant."""
    t_in = float(_LIVE_PARAMS.get("wall_thick_in", 9))
    T = _in8(t_in)
    labels = [
        (0.294, 0.947, "10\"", _FS_T, 0),                        # A-bar offset
        (0.030, 0.856, "2\"", _FS_T, 0),                         # top cover
        (1.0 + _PLAN_PADR * 0.42, 0.754, "12\"", _FS_DIM, 0),    # slab depth
        (0.030, 0.634, "2\"", _FS_T, 0),                         # cover at wall
        (0.164, 0.010, f"T = {T}", _FS_T, 0),
        (0.420, 0.010, "L1", _FS_DIM, 0),
    ]
    # Corner where the deck meets the wall: the 12" slab band sits at y~0.754,
    # the A-bar course at y~0.947, and T fixes the wall at x~0.164.
    # Anchors per Waldo's H-H markup (2026-09-12), on this base's own steel:
    # the two deck rows (y 0.823 / 0.677), the hoop closing at the grate end,
    # the wall's three dots (x 0.180, y 0.514 / 0.351 / 0.188), and its two
    # vertical bars -- outer at x 0.157 (the right angle, bent over L1) and
    # inner at 0.204 (the verticals). Above-2' at the top dot, below-2' at
    # the bottom one; the bar tables route every horizontal to one of those
    # two on this view, so wall_left / wall_top are not registered here.
    # Ink specs (web/ink_anchors.py), per Waldo's corrected H-H (2026-09-13):
    # 600 on the top wall dot, 502 on the inner vertical bar line mid-wall
    # ("top 10 in bend over after 1st pour"), 505 on the outer bar line, 400
    # and 504 on the two deck rows, 506 on the hoop's right leg, 500 on the
    # lowest wall dot drawn. H-H shows ONE vertical line and ONE dot column,
    # so it cannot separate V1 from V2 or an X horizontal from a Y one;
    # bar_zones routes the second of each pair to None on this page.
    zn = [("deck",            ("dot_in", 0.26, 0.82, 0.62, 0.86, -1)),
          ("gutter",          ("dot_in", 0.26, 0.67, 0.62, 0.71, -1)),
          ("grate_level",     ("vline",  0.593, 0.760, 0.012)),
          ("wall_upper",      ("dot_in", 0.16, 0.45, 0.20, 0.60, 0)),
          ("wall_bottom",     ("vline",  0.204, 0.540, 0.010)),
          ("corner_outside",  ("vline",  0.157, 0.600, 0.010)),
          ("wall_lower",      ("dot_in", 0.16, 0.15, 0.20, 0.25, -1))]
    return _plan_overlay_png(
        "sectionh-h.png", "SECTION H-H — TYPE G2 OR G4 (D72B)", labels,
        padl=0.10, padr=_PLAN_PADR, zones=zn,
        legend=["3\" fillet, 1\" chamfer"])


# ── Snapping a tag anchor onto the steel ──────────────────────────────────────
# A zone is a leader tip, and a leader that lands NEAR a bar is a leader that
# lands on concrete. These bases draw every bar in section as a filled dot, so
# the dots are the ground truth for where the steel is and a hand-placed anchor
# never has to be more than roughly right: it gets pulled onto the nearest dot.
#
# Detection is two binary erosions of the ink mask. Linework is 1-3 px wide and
# disappears; a filled dot is 4-11 px across and survives as a small core. What
# also survives is the solid arrowhead on a dimension line, so cores are kept
# only when they are ROUND -- a dot core measures square and nearly solid
# (fill >= 0.72, aspect 1.0), an arrowhead core is a triangle, elongated along
# the arrow and barely half full. Measured on the D91A bases the two groups do
# not overlap: dots run fill 0.83-1.00 at aspect 0.75-1.00, arrowheads
# fill 0.50-0.62 at aspect 0.45-2.00.

# How many erosions it takes depends on the trace's line weight, not on its
# pixel size: the junction bases draw 2 px lines and 10 px dots and are clean
# after two rounds, while the G-inlet bases draw the concrete outline 15 px
# heavy, which after two rounds is still one blob joining every dot on the
# wall. So the count is chosen per base, as the round count that yields the
# most round cores -- too few rounds and the dots are still tied together by
# line stubs, too many and the small ones are gone.
_DOT_ERODE_ROUNDS = range(2, 13)
_DOT_MIN_CORE_PX  = 6      # below this a core is noise, or a 1 px line crossing
_DOT_MIN_FILL     = 0.68   # core area / bounding box -- round and solid
_DOT_ASPECT       = (0.65, 1.55)


def _erode(m):
    """One 4-neighbour binary erosion, vectorised."""
    e = m.copy()
    e[1:, :] &= m[:-1, :]
    e[:-1, :] &= m[1:, :]
    e[:, 1:] &= m[:, :-1]
    e[:, :-1] &= m[:, 1:]
    return e


@_lru_cache(maxsize=32)
def _bar_dots(fname: str, inset: float = 0.0) -> tuple:
    """Centres of the rebar dots drawn on a base, in its own 0..1 coords.

    Cached per base: the pass costs one decode plus a few thousand pixels of
    labelling, and the answer only changes when the drawing is re-exported.
    """
    img = _plan_base_img(fname, inset)
    if img is None:
        return ()
    return _find_dots(img)


def _find_dots(img) -> tuple:
    """The dot pass itself, on any base array (the plan/section bases go
    through _bar_dots; the D89 and D80 sheets load their base differently and
    call this directly)."""
    import numpy as _np
    m = _np.asarray(_np.asarray(img).mean(axis=2) < 128)
    ih, iw = m.shape

    def _round_cores(mask):
        ys, xs = _np.nonzero(mask)
        seen = set(zip(ys.tolist(), xs.tolist()))
        out = []
        while seen:
            stack = [seen.pop()]
            pts = [stack[0]]
            while stack:                  # 8-connected flood fill
                y, x = stack.pop()
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        p = (y + dy, x + dx)
                        if p in seen:
                            seen.discard(p)
                            stack.append(p)
                            pts.append(p)
            if len(pts) < _DOT_MIN_CORE_PX:
                continue
            yy = [p[0] for p in pts]
            xx = [p[1] for p in pts]
            w = max(xx) - min(xx) + 1
            h = max(yy) - min(yy) + 1
            if not (_DOT_ASPECT[0] <= w / h <= _DOT_ASPECT[1]):
                continue                  # arrowhead: elongated along the line
            if len(pts) / float(w * h) < _DOT_MIN_FILL:
                continue                  # arrowhead: a triangle in its box
            out.append((sum(xx) / len(pts) / iw, 1 - sum(yy) / len(pts) / ih))
        return out

    best: list = []
    rounds_done = 0
    for k in _DOT_ERODE_ROUNDS:
        while rounds_done < k:
            m = _erode(m)
            rounds_done += 1
        if not m.any():
            break
        found = _round_cores(m)
        # >= so a tie goes to the deeper erosion: same dots, fewer stubs.
        if len(found) >= len(best):
            best = found
    return tuple(best)


def _register_ink_zones(ax, img, specs, *, frac: bool = True, dots=None) -> None:
    """Resolve (name, spec) anchors on a base ARRAY and register the ones
    that land on ink. For sheets that load their base outside
    _plan_base_img (the D89 and D80 pages), whose image fills the axes.
    ``dots`` overrides the dot pass (a base whose dots are too small at the
    display size passes centres found on a higher-resolution load)."""
    from web import ink_anchors as _ia
    if dots is None:
        dots = _find_dots(img)
    for name, spec in specs:
        pt = _ia.resolve(img, dots, spec)
        if pt is not None:
            zone(ax, name, pt[0], pt[1], frac=frac, kind=_ia.kind_of(spec),
                 approach=_ia.approach_of(spec),
                 segment=_ia.resolve_segment(img, spec),
                 label_shift=_ia.label_shift_of(spec))


def _resolve_zone_specs(fname: str, zones, inset: float = 0.0) -> list:
    """Turn (name, spec) anchors into (name, x, y) on the base's ink.

    Which bar of a repeated row to name: the one at the END of the row
    nearest the tag column, never a mid-row bar -- a leader that reaches a
    mid dot runs along the row it is naming and reads as pointing at all of
    them (Waldo, 2026-09-14). A row's line target takes the opposite end.

    Legacy (name, x, y) entries pass through untouched. A spec that resolves to
    nothing is DROPPED: the bar it names is not drawn on this base, so the view
    registers no zone for it and the bar simply carries no tag here. That is
    the rule -- no steel under the arrowhead, no arrowhead.
    """
    from web import ink_anchors as _ia
    out = []
    img = dots = None
    for z in zones:
        if not _ia.is_spec(z):
            out.append(tuple(z))
            continue
        if img is None:
            img = _plan_base_img(fname, inset)
            dots = _bar_dots(fname, inset)
        if img is None:
            continue
        pt = _ia.resolve(img, dots, z[1])
        if pt is not None:
            out.append((z[0], pt[0], pt[1], _ia.kind_of(z[1]), _ia.approach_of(z[1]),
                        _ia.label_shift_of(z[1])))
    return out


def _on_bars(fname: str, zones, radius: float = 0.015, inset: float = 0.0):
    """Pull each zone anchor onto the nearest drawn bar within ``radius``.

    A zone with no dot in range is left exactly where the view put it -- some
    of them name a feature rather than a bar (the manhole opening, a pipe
    penetration), and a cut can show a wall whose verticals it does not dot.
    """
    dots = _bar_dots(fname, inset)
    if not dots:
        return list(zones)
    snapped = []
    for name, zx, zy in zones:
        best, best_d2 = None, radius * radius
        for dx, dy in dots:
            d2 = (dx - zx) ** 2 + (dy - zy) ** 2
            if d2 < best_d2:
                best, best_d2 = (dx, dy), d2
        snapped.append((name, best[0], best[1]) if best else (name, zx, zy))
    return snapped


# ── D91A JUNCTION STRUCTURE section overlays ──────────────────────────────────
# Bases traced off D91A (2026-09-05). Their dimension slots export BLANK -- t,
# ts, bs, Hb, SPAN, B, the collar offsets -- which is what the overlay fills,
# live, exactly as the G-inlet sections do.
#
# Text the trace DOES carry is left alone, because all of it is a plan constant
# rather than a job value: the D1/D2 letters, "28" Min", "6" Min", "10" Min",
# the lateral's 6", and the "8" Typ" -- which D91B Note 14 fixes as the minimum
# thickness around a PIPE CONNECTION, not as the wall thickness t. Overwriting
# it with the table's t would misquote the sheet.


class _NullLog:
    """The engine's lookup logs as it goes; a diagram render must not."""
    def step(self, *a, **k): pass
    ok = warn = step
    def result(self, *a, **k): pass


def _junc_row() -> dict:
    """The live D91B row (or the custom-mode overrides) behind this render.

    Read through the engine's own lookup so a section can never print a t, ts,
    bs or B that the barlist disagrees with.
    """
    p = _LIVE_PARAMS
    def _f(key, dflt):
        try:
            return float(p.get(key) or dflt)
        except (TypeError, ValueError):
            return float(dflt)
    if str(p.get("use_custom_params", "no")).strip().lower() == "yes":
        return {"ts": _f("custom_ts_in", 8), "t": _f("custom_t_in", 8),
                "bs": _f("custom_bs_in", 8), "B": _f("custom_B_in", 31),
                "_custom": True}
    try:
        from vistadetail.engine.rules.junction_structure_rules import _junc_lookup
        row = dict(_junc_lookup(_f("hb_ft", 5.5), _f("span_ft", 5.0),
                                p.get("max_earth_cover_ft", 10), _NullLog()))
    except Exception:
        row = {"ts": 8.0, "t": 8.0, "bs": 8.0, "B": 31.0}
    row["_custom"] = False
    return row


def _junc_hs(row: dict, field: str, label: str, value: str):
    """A structural value is only editable in custom mode -- in standard mode it
    comes off the D91B table, and a click that writes a hidden custom field
    would look like it worked and change nothing."""
    return _hs(field, label=label, value=value) if row.get("_custom") else None


def _junc_side_pipe_in() -> float | None:
    v = _LIVE_PARAMS.get("side_pipe_dia_in")
    if v in (None, "", "None"):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ── D91A JUNCTION sections, from the sheet's own linework (2026-11-14) ────────
# web/d91a_junction_sections_trace.py replaces the traced section PNGs. Every
# view replays the sheet's concrete, steel and end-on bars point for point;
# the tag anchors keep the approved readings (Waldo's corrected sheets
# 2026-09-13/18/19, roof composition A) on the same bars of the sheet.
#
# C-C is the one cut whose dimensions all measure the box, so it is live: t
# moves the outer faces (the outer curtain rides with them), SPAN opens a band
# at the centreline, Hb a band under the lateral, ts / bs move the outer slab
# faces, and the end-on bars are re-spaced along every stretched run. The
# other cuts are the sheet's fixed geometry: their live values (D1, D2, the
# lateral D, B) print on the sheet's own dimension lines and stay
# click-to-edit, never drag -- dragging a line that does not move would lie.

_JK = 10.0          # canvas units per sheet point


def _junc_trace(key: str) -> dict:
    from web import d91a_junction_sections_trace as _tr
    return _round_pipes(getattr(_tr, key))


def _junc_pipe_ring(key: str):
    """The fitted ring of the pipe opening a junction cut draws (raw trace)."""
    from web import d91a_junction_sections_trace as _tr
    rings = _pipe_rings(getattr(_tr, key))
    return rings[0] if rings else None


def _junc_canvas(TR, P, title, pad=(46, 58, 30, 40)):
    pts = [P(x, y) for k in ("lines", "bars") for p in TR[k] for x, y in p]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    fig, ax = _pl_setup((x1 - x0) + (pad[0] + pad[1]) * _JK,
                        (y1 - y0) + (pad[2] + pad[3]) * _JK, title)
    ax.set_xlim(x0 - pad[0] * _JK, x1 + pad[1] * _JK)
    ax.set_ylim(y1 + pad[3] * _JK, y0 - pad[2] * _JK)
    return fig, ax


def _junc_draw(ax, TR, P, *, tints=(), whites=(), dots=None):
    """Concrete tint, the sheet's outline, hidden lines, steel and end-on bars.
    ``dots`` (canvas point, sheet radius) overrides the trace's own when a
    view re-spaces them; radius >= 0.7 pt is a #6 ring, drawn heavier."""
    for poly in tints:
        _pl_fill(ax, [P(x, y) for x, y in poly])
    for poly in whites:
        _pl_fill(ax, [P(x, y) for x, y in poly], color="white", z=1.5)
    for p in TR["lines"]:
        xs = [q[0] for q in p]; ys = [q[1] for q in p]
        big = max(max(xs) - min(xs), max(ys) - min(ys)) > 25
        _pl_ln(ax, [P(x, y) for x, y in p], _PL_LW if big else _PL_MED)
    for p in TR["hidden"]:
        _pl_ln(ax, [P(x, y) for x, y in p], _PL_HID, ls=_PL_DASH)
    for p in TR.get("breaks", ()):
        _pl_ln(ax, [P(x, y) for x, y in p], _PL_HID)
    for p in TR["bars"]:
        q = [P(x, y) for x, y in p]
        ax.plot([a for a, _ in q], [b for _, b in q], color=_REBAR, lw=1.7,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    ds = dots if dots is not None else [(P(x, y), r) for x, y, r in TR["dots"]]
    for ring in (False, True):
        sel = [c for c, r in ds if (r >= 0.7) == ring]
        if sel:
            ax.scatter([c[0] for c in sel], [c[1] for c in sel], s=44 if ring else 20,
                       color=_REBAR, edgecolors="white", linewidths=0.5, zorder=6)


def _junc_fixed(dim_fn, ax, *a, spot=None, **kw):
    """A dimension on fixed sheet geometry. Until 2026-11-15 its value was
    click-only; the owner wants every value draggable ("not just a - +, be
    able to drag to increase"), so the drag spec is kept: dragging along the
    line scrubs the value at the line's own scale (the app floors that scale
    so a short line is not over-sensitive) and the page redraws with the new
    number, the geometry staying the sheet's."""
    dim_fn(ax, *a, spot, **kw)


def _junc_values_line(ax, x, y, parts):
    _pl_text(ax, x, y, ["   ".join(parts)], fs=10)


# Both A-A pages are the same sheet cut; the collar page (only when a custom
# section is thinner than Note 14's 8") draws the optional thickened collar
# solid instead of hidden and names it.
_JUNC_AA_TINT = [
    [(315.11, 98.18), (346.6, 98.18), (346.6, 100.43), (352.17, 100.43), (352.17, 109.43),
     (320.73, 109.43), (320.73, 102.68), (315.11, 102.68)],
    [(392.7, 100.43), (398.33, 100.43), (398.33, 98.18), (414.41, 98.18), (414.41, 110.32),
     (407.66, 110.32), (407.66, 109.43), (392.7, 109.43)],
    [(320.73, 182.3), (407.66, 177.8), (407.66, 180.93), (414.41, 183.4), (414.41, 188.26),
     (315.11, 193.4), (315.11, 189.05), (320.73, 189.05)],
]
_JUNC_AA_COLLAR = [(315.11, 193.4), (315.11, 197.52), (332.2, 196.6), (336.5, 192.3)]


def _sect_junc_aa(collar: bool = False) -> bytes | None:
    """Section A-A (D91A), along the main line through both pipe walls, from
    the sheet's own linework. D1 / D2 print on the sheet's dimension lines
    (click to edit); t / ts / bs have no dimension line on this cut, so they
    read as values under it.

    Anchors, on the sheet's bars (Waldo 2026-09-13 / 09-18, roof composition A
    2026-09-19): each slab course is a row of 'a' bar dots with the
    longitudinal drawn through them. Roof: outer-course U-bar dot level from
    the right of each slab, the outer longitudinal from the quadrant beside
    it, the inner course plumb from below (left slab) / level from the right
    (right slab), the seat ring plumb from below. Invert: inner course from
    above, outer course from below. D2 ring top-left, D1 ring at the invert's
    right end."""
    TR = _junc_trace("AA")
    row = _junc_row()
    d1v = float(_LIVE_PARAMS.get("d1_in", 36)); d2v = float(_LIVE_PARAMS.get("d2_in", 48))
    d1, d2 = _in8(d1v), _in8(d2v)
    P = lambda x, y: (x * _JK, y * _JK)
    title = ("SECTION A-A — OPTIONAL THICKENED COLLAR (D91A)" if collar
             else "SECTION A-A — JUNCTION STRUCTURE (D91A)")
    fig, ax = _junc_canvas(TR, P, title, pad=(40, 52, 30, 60))
    tints = list(_JUNC_AA_TINT)
    if collar:
        tints.append(_JUNC_AA_COLLAR)
    if collar:
        TRd = dict(TR, hidden=[h for h in TR["hidden"]
                               if not (min(q[1] for q in h) > 189.0 and max(q[0] for q in h) < 340)])
        _junc_draw(ax, TRd, P, tints=tints)
        _pl_ln(ax, [P(*q) for q in _JUNC_AA_COLLAR], _PL_MED)
    else:
        _junc_draw(ax, TR, P, tints=tints)
    # -- dimensions at the sheet's own positions ----------------------------
    _junc_fixed(_pl_dim_v, ax, 283.07 * _JK, 109.43 * _JK, 182.3 * _JK, f"D2 = {d2}",
                spot=_hs("d2_in", label="D2 (outlet pipe)", value=d2), fs=11.0, side=-1)
    for y in (115.95, 177.8):
        _pl_ext(ax, [P(415.9, y), P(430.4, y)])
    _junc_fixed(_pl_dim_v, ax, 427.39 * _JK, 115.95 * _JK, 177.8 * _JK, f"D1 = {d1}",
                spot=_hs("d1_in", label="D1 (inlet pipe)", value=d1), fs=11.0, side=1)
    _pl_dim_h(ax, 315.11 * _JK, 320.73 * _JK, 120.35 * _JK, '8" TYP', outside=True, fs=9.5)
    _pl_dim_h(ax, 372.46 * _JK, 407.66 * _JK, 142.42 * _JK, '28" MIN', fs=9.5)
    _pl_ext(ax, [P(293.8, 197.52), P(314.0, 197.52)])
    _pl_dim_v(ax, 298.22 * _JK, 189.05 * _JK, 197.52 * _JK, '6" MIN', outside=True, fs=9.0, side=-1)
    _pl_text(ax, *P(331.0, 164.5), ["FL"], fs=9.5)
    _pl_text(ax, *P(398.5, 165.5), ["FL"], fs=9.5)
    _pl_text(ax, *P(372.5, 88.0), ["MANHOLE SEAT"], ha="center", fs=9.5)
    _pl_leader(ax, P(366.0, 92.0), P(352.6, 99.9))
    _pl_leader(ax, P(379.0, 92.0), P(392.3, 99.9))
    if collar:
        _pl_text(ax, *P(318.0, 201.5), ["OPTIONAL THICKENED COLLAR"], fs=9.5)
    vals = [f"t = {_in8(row['t'])}", f"ts = {_in8(row['ts'])}", f"bs = {_in8(row['bs'])}"]
    if collar:
        d_max = max(d1v, d2v)
        vals.append(f"collar width ≥ D/2 = {_in8(d_max / 2.0)}")
    _junc_values_line(ax, *P(262.0, 226.0 if collar else 222.0), vals)
    # -- anchors ----------------------------------------------------------------
    for name, x, y, kind, frm in (
        ("deck_outer_bar",    341.03, 101.19, "dot",   "right"),
        ("deck_outer_long",   332.28, 101.83, "hline", "below-right"),
        ("deck_inner_bar",    323.53, 107.25, "dot",   "below"),
        ("deck_inner_long_2", 345.91, 106.61, "hline", "below"),
        ("deck_outer_bar_2",  410.56, 101.08, "dot",   "right"),
        ("deck_outer_long_2", 407.60, 101.83, "hline", "above-right"),
        ("deck_inner_bar_2",  406.03, 107.36, "dot",   "right"),
        ("deck_inner_long",   397.90, 106.62, "hline", "below"),
        ("floor_inner_bar",   363.93, 182.22, "dot",   "above"),
        ("floor_inner_long",  333.60, 184.49, "hline", "above-left"),
        ("floor_outer_bar",   364.00, 188.72, "dot",   "below"),
        ("floor_outer_long",  333.60, 189.59, "hline", "below-left"),
        ("pipe_opening",      409.33, 184.92, "dot",   "below-right"),
        ("pipe_opening_2",    318.42, 100.52, "dot",   "above-left"),
        ("manhole",           396.28, 103.14, "dot",   "below"),
    ):
        zone(ax, name, *P(x, y), kind=kind, approach=frm)
    return _to_png(fig)


# D91B Note 14: "Minimum thickness around pipe connections shall be 8". Wall
# and slab thicknesses may be increased beyond the minimums shown in the design
# tables OR a thickened collar may be added to the local pipe connection area
# to achieve the minimum connection thickness."
#
# So the collar is one of the two ways to reach 8" at a connection, and it is
# only NEEDED when the section does not already have it. Every D91B row is 8"
# or thicker, so on a standard job this page stays out of the gallery and only
# a custom mode thinner than 8" brings it up.
_NOTE_14_MIN_IN = 8.0
# Mirrors _MH_OD_IN in junction_structure_rules: 36" manhole + 3" each side.
_JUNC_MH_OD_IN = 42.0


def _sect_junc_aa_collar() -> bytes | None:
    row = _junc_row()
    if min(row["t"], row["ts"], row["bs"]) >= _NOTE_14_MIN_IN:
        return None
    return _sect_junc_aa(collar=True)


def _junc_respace(pts, pitch):
    """Even end-on bars between the first and last of a stretched run, at
    about the sheet's own pitch (never fewer than the sheet drew)."""
    if len(pts) < 2:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    L = math.hypot(x1 - x0, y1 - y0)
    n = max(len(pts) - 1, int(round(L / pitch)))
    return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]


# C-C sheet geometry (points): outer / inner wall faces, the slab faces, the
# centreline the SPAN band opens at, the run under the lateral the Hb band
# opens at, and the mid-thickness lines the outer curtain is told apart by.
_CC_X = (330.93, 339.93, 409.68, 418.68)
_CC_Y = (266.65, 275.65, 350.94, 359.97)
_CC_XC, _CC_YB = 374.81, 340.0
_CC_S = (409.68 - 339.93) / 48.0      # the sheet's 4'-0" span


def _sect_junc_cc() -> bytes | None:
    """Section C-C (D91A), the transverse cut through the box and the lateral,
    from the sheet's own linework. Live: t, SPAN, Hb, ts, bs (see the block
    comment above); B is the lap, printed on the sheet's two B lines.

    Anchors keep Waldo's corrected C-C (2026-09-13): the in-page 'a' bars are
    the slab LINES, the longitudinals their end-on DOTS; on the right wall the
    inner curtain is 'e', the outer 'b' (each its bar line), the wall
    longitudinals a low dot of the inner column; the lateral's bars a dot of
    its upper row."""
    TR = _junc_trace("CC")
    row = _junc_row()
    try:
        span_ft = float(_LIVE_PARAMS.get("span_ft", 5.0) or 5.0)
        hb_ft = float(_LIVE_PARAMS.get("hb_ft", 5.5) or 5.5)
    except (TypeError, ValueError):
        span_ft, hb_ft = 5.0, 5.5
    XLO, XLI, XRI, XRO = _CC_X; YTO, YTI, YBI, YBO = _CC_Y
    S = _CC_S
    dT = (row["t"] - (XLI - XLO) / S) * S
    dTS = (row["ts"] - (YTI - YTO) / S) * S
    dBS = (row["bs"] - (YBO - YBI) / S) * S
    dSP = (span_ft * 12.0 - 48.0) * S
    dH = (hb_ft * 12.0 - (YBI - YTI) / S) * S
    XLM, XRM = (XLO + XLI) / 2, (XRI + XRO) / 2
    YTM, YBM = (YTO + YTI) / 2, (YBI + YBO) / 2

    def P(x, y):
        X = x - (dT if x < XLM else 0.0) + (dSP if x > _CC_XC else 0.0) + (dT if x > XRM else 0.0)
        Y = y - (dTS if y < YTM else 0.0) + (dH if y > _CC_YB else 0.0) + (dBS if y > YBM else 0.0)
        return (X * _JK, Y * _JK)

    span = _fmt_dim_value("span_ft", span_ft)
    hb = _fmt_dim_value("hb_ft", hb_ft)
    T, TS, BS, B = (_in8(row["t"]), _in8(row["ts"]), _in8(row["bs"]), _in8(row["B"]))
    fig, ax = _junc_canvas(TR, P, "SECTION C-C — JUNCTION STRUCTURE (D91A)", pad=(30, 70, 36, 50))
    # -- end-on bars: the slab rows and the wall columns re-spaced -------------
    def grp(sel):
        return sorted([(x, y, r) for x, y, r in TR["dots"] if sel(x, y)],
                      key=lambda d: (d[0], d[1]))
    rows = {
        "top_out": (grp(lambda x, y: abs(y - 269.85) < 0.6), 11.4),
        "top_in":  (grp(lambda x, y: abs(y - 272.35) < 0.4 and x > 335), 8.7),
        "bot_in":  (grp(lambda x, y: abs(y - 353.9) < 0.4 and x > 337), 11.4),
        "bot_out": (grp(lambda x, y: abs(y - 356.83) < 0.4), 11.4),
        "col_in":  (sorted(grp(lambda x, y: abs(x - 412.91) < 0.2 and 280 < y < 345), key=lambda d: d[1]), 11.4),
        "col_out": (sorted(grp(lambda x, y: abs(x - 416.1) < 0.2 and 280 < y < 345), key=lambda d: d[1]), 11.4),
        "low_l":   (sorted(grp(lambda x, y: abs(x - 333.33) < 0.2 and 335 < y < 350), key=lambda d: d[1]), 8.7),
        "low_r":   (sorted(grp(lambda x, y: abs(x - 338.17) < 0.2 and 335 < y < 350), key=lambda d: d[1]), 8.7),
    }
    used = {(x, y) for g, _ in rows.values() for x, y, _r in g}
    placed = {}
    dots = []
    for key, (g, pitch) in rows.items():
        pts = _junc_respace([P(x, y) for x, y, _r in g], pitch * _JK)
        placed[key] = pts
        dots += [(p, g[0][2]) for p in pts]
    dots += [(P(x, y), r) for x, y, r in TR["dots"] if (x, y) not in used]
    tints = [[(XLO, YTO), (XRO, YTO), (XRO, YBO), (XLO, YBO)]]
    whites = [[(XLI, YTI), (XRI, YTI), (XRI, YBI), (XLI, YBI)],
              [(XLO - 0.4, 302.6), (XLI, 303.2), (XLI, 327.9), (XLO - 0.4, 327.1)]]
    _junc_draw(ax, TR, P, tints=tints, whites=whites, dots=dots)
    # -- dimensions at the sheet's own positions ------------------------------
    Xp = lambda x: P(x, 300.0)[0]; Yp = lambda y: P(375.0, y)[1]
    hs_t = _junc_hs(row, "custom_t_in", "t (wall thickness)", T)
    hs_ts = _junc_hs(row, "custom_ts_in", "ts (top slab)", TS)
    hs_bs = _junc_hs(row, "custom_bs_in", "bs (bottom slab)", BS)
    hs_B = _junc_hs(row, "custom_B_in", "B (slab lap)", B)
    FS = 11.0
    # the t | SPAN | t chain sits a little lower than the sheet's (386.97) so
    # the invert note called from below fits between the box and the chain
    yd = Yp(396.0)
    for x in (XLO, XLI, XRI, XRO):
        _pl_ext(ax, [(Xp(x), Yp(YBO) + 15), (Xp(x), yd + 22)])
    _pl_dim_h(ax, Xp(XLO), Xp(XLI), yd, f"t = {T}", hs_t, outside=True, fs=FS)
    _pl_dim_h(ax, Xp(XLI), Xp(XRI), yd, f"SPAN = {span}", _hs("span_ft", label="Span", value=span), fs=FS)
    _pl_dim_h(ax, Xp(XRI), Xp(XRO), yd, T, hs_t, outside=True, fs=FS)
    xr = Xp(461.63)
    for y in (YTO, YTI, YBI, YBO):
        _pl_ext(ax, [(Xp(XRO) + 15, Yp(y)), (xr + 8, Yp(y))])
    _pl_dim_v(ax, xr, Yp(YTO), Yp(YTI), f"ts = {TS}", hs_ts, outside=True, side=1, fs=FS)
    _pl_dim_v(ax, xr, Yp(YTI), Yp(YBI), f"Hb = {hb}",
              _hs("hb_ft", label="Hb (inside height)", value=hb), side=1, fs=FS)
    _pl_dim_v(ax, xr, Yp(YBI), Yp(YBO), f"bs = {BS}", hs_bs, outside=True, side=1, fs=FS)
    for yb, ye in ((255.7, (252.3, 264.9)), (372.6, (362.4, 376.3))):
        for x in (394.91, 417.11):
            _pl_ext(ax, [(Xp(x), Yp(ye[0])), (Xp(x), Yp(ye[1]))])
        _junc_fixed(_pl_dim_h, ax, Xp(394.91), Xp(417.11), Yp(yb), f"B = {B}", spot=hs_B, fs=10.0)
    for y in (303.15, 328.06):
        _pl_ext(ax, [(Xp(342.6), Yp(y)), (Xp(361.6), Yp(y))])
    for ya, yb_ in ((275.65, 303.15), (328.06, 350.94)):
        _pl_dim_v(ax, Xp(358.82), Yp(ya), Yp(yb_), '10" MIN', side=1, fs=9.0)
    _pl_text(ax, *P(351.8, 315.0), ["FL"], fs=9.5)
    _pl_text(ax, Xp(XLO), yd + 46, ["SPAN 4'-0\" MIN   Hb 5'-6\" MIN"], fs=9.5)
    # -- anchors ----------------------------------------------------------------
    mid = lambda a, b: ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    to, ti, bi, bo = placed["top_out"], placed["top_in"], placed["bot_in"], placed["bot_out"]
    ci, co = placed["col_in"], placed["col_out"]
    k = max(1, len(ci) // 2)
    zone(ax, "deck_outer_bar", mid(to[1], to[2])[0], Yp(268.95), kind="hline", approach="above")
    # the outer-course longitudinal: the last dot clear of the B lap
    # dimension, so the note called from above does not land on B
    xb = Xp(394.91) - 14.0 * _JK
    zone(ax, "deck_outer_long", *max((p for p in to if p[0] < xb), key=lambda p: p[0]),
         kind="dot", approach="above")
    zone(ax, "deck_inner_bar", mid(ti[-3], ti[-2])[0], Yp(273.32), kind="hline", approach="below")
    zone(ax, "deck_inner_long", *ti[0], kind="dot", approach="below")
    zone(ax, "floor_inner_bar", mid(bi[0], bi[1])[0], Yp(353.22), kind="hline", approach="above")
    zone(ax, "floor_inner_long", *bi[-1], kind="dot", approach="above")
    c = len(bo) // 2
    zone(ax, "floor_outer_bar", mid(bo[c - 2], bo[c - 1])[0], Yp(357.68), kind="hline", approach="below")
    zone(ax, "wall_face_in", Xp(411.93), mid(ci[k - 1], ci[k])[1], kind="vline")
    zone(ax, "wall_face_out", Xp(417.11), mid(co[min(k, len(co) - 2)], co[min(k, len(co) - 2) + 1])[1], kind="vline")
    zone(ax, "wall_top", *ci[-2], kind="dot")
    zone(ax, "pipe_opening_lateral", *P(316.8, 299.89), kind="dot")
    return _to_png(fig)


def _sect_junc_cc_optional() -> bytes | None:
    """Section C-C (OPTIONAL), the thickened lateral connection, from the
    sheet's own linework. Two gates, both from the sheet: it details a
    LATERAL, so no side pipe means no page, and it is good to a 10'-0" fill
    only. The stirrup cages it draws are not modelled by the engine
    (docs/junction_dane_review.md item 2), so nothing tags them; the invert
    courses and the lateral's own bars tag as on C-C."""
    if _junc_side_pipe_in() is None:
        return None
    try:
        cover = float(_LIVE_PARAMS.get("max_earth_cover_ft", 10) or 10)
    except (TypeError, ValueError):
        cover = 10.0
    if cover > 10.0:
        return None
    TR = _junc_trace("CCO")
    row = _junc_row()
    B = _in8(row["B"])
    P = lambda x, y: (x * _JK, y * _JK)
    fig, ax = _junc_canvas(TR, P, "SECTION C-C (OPTIONAL) — JUNCTION STRUCTURE (D91A)", pad=(36, 34, 30, 40))
    tints = [[(355.5, 419.1), (422.9, 419.1), (422.9, 430.4), (366.7, 430.4), (366.7, 444.5),
              (314.1, 440.8), (314.9, 429.6), (355.5, 432.4)],
             [(312.2, 467.8), (356.3, 470.8), (422.9, 470.8), (422.9, 486.6), (355.5, 486.6),
              (355.5, 482.1), (311.4, 479.0)]]
    _junc_draw(ax, TR, P, tints=tints)
    # B, the lap, on the sheet's slanted line; value reads beside it
    _pl_ln(ax, [P(340.27, 442.67), P(338.39, 469.59)], _PL_THIN, color=_DIM)
    _pl_tri(ax, P(340.27, 442.67), "u"); _pl_tri(ax, P(338.39, 469.59), "d")
    kw = dict(ha="right", va="center", fontsize=10.0, color=_LABEL, zorder=6,
              path_effects=_pl_halo())
    hs_B = _junc_hs(row, "custom_B_in", "B (slab lap)", B)
    if hs_B:
        _hot(ax, *P(336.6, 456.0), f"B = {B}", hs_B, fontweight="bold", **kw)
    else:
        ax.text(*P(336.6, 456.0), f"B = {B}", fontweight="bold", **kw)
    _pl_ext(ax, [P(369.1, 444.43), P(381.6, 444.43)])
    _pl_dim_v(ax, 379.24 * _JK, 430.35 * _JK, 444.43 * _JK, '10" MIN', side=1, fs=9.0)
    _pl_text(ax, *P(313.0, 492.0), ["MAXIMUM FILL HEIGHT 10'-0\""], fs=9.5)
    for name, x, y, kind, frm in (
        ("floor_inner_bar",      390.50, 473.10, "hline", "above"),
        ("floor_inner_long",     413.96, 473.92, "dot",   "above"),
        ("floor_outer_bar",      399.95, 484.30, "hline", "below"),
        ("pipe_opening_lateral", 333.00, 439.64, "dot",   None),
    ):
        zone(ax, name, *P(x, y), kind=kind, approach=frm)
    return _to_png(fig)


def _sect_junc_bb() -> bytes | None:
    """Section B-B (D91A), the collar poured around the lateral pipe, from the
    sheet's own linework. Only drawn when a lateral exists. The pipe OD is the
    live value (click to edit); 9 1/2" and 10" are the sheet's collar
    constants. No bar anchors: which lateral family each collar bar is cannot
    be read off the sheet without a correction sheet."""
    d = _junc_side_pipe_in()
    if d is None:
        return None
    TR = _junc_trace("BB")
    D = _in8(d)
    hs_d = _hs("side_pipe_dia_in", label="Lateral pipe diameter", value=D)
    P = lambda x, y: (x * _JK, y * _JK)
    fig, ax = _junc_canvas(TR, P, "SECTION B-B — LATERAL PIPE COLLAR (D91A)", pad=(24, 46, 40, 34))
    ring = _junc_pipe_ring("BB")
    pipe = ([(620.3, 297.9), (660.9, 297.9)] + list(reversed(_ring_lower_half(ring))) if ring else
            [(620.3, 297.9), (660.9, 297.9), (660.9, 318.1), (655.0, 332.4), (640.6, 338.4),
             (626.3, 332.5), (620.4, 318.1)])
    _junc_draw(ax, TR, P, tints=[[(603.2, 281.0), (677.7, 281.0), (677.7, 355.2), (603.2, 355.2)]],
               whites=[pipe])
    for x, y1 in ((603.12, 276.5), (620.16, 296.0), (660.68, 296.0), (677.59, 277.8)):
        _pl_ext(ax, [P(x, 262.0), P(x, y1)])
    yt = 264.32 * _JK
    _pl_dim_h(ax, 603.12 * _JK, 620.16 * _JK, yt, '9 1/2"', fs=10.0)
    _junc_fixed(_pl_dim_h, ax, 620.16 * _JK, 660.68 * _JK, yt, f"PIPE OD (D = {D})", spot=hs_d, fs=10.0)
    _pl_dim_h(ax, 660.68 * _JK, 677.59 * _JK, yt, '9 1/2"', fs=10.0)
    for y in (281.07, 297.82, 338.26, 355.27):
        _pl_ext(ax, [P(679.9, y), P(700.5, y)])
    xr = 698.4 * _JK
    _pl_dim_v(ax, xr, 281.07 * _JK, 297.82 * _JK, '10"', side=1, fs=10.0)
    _junc_fixed(_pl_dim_v, ax, xr, 297.82 * _JK, 338.26 * _JK, f"PIPE OD (D = {D})", spot=hs_d, side=1, fs=10.0)
    _pl_dim_v(ax, xr, 338.26 * _JK, 355.27 * _JK, '10"', side=1, fs=10.0)
    c = _LIVE_PARAMS.get("lateral_offset_c_in")
    _junc_values_line(ax, *P(603.2, 361.0),
                      [f"C = {_in8(float(c))}" if c not in (None, "", "None")
                       else "C not specified: lateral runs into the wall"])
    return _to_png(fig)


def _sect_junc_dd() -> bytes | None:
    """Section D-D (D91A), the manhole seat, roof down to the invert, from the
    sheet's own linework. Only drawn when the structure has a manhole. The
    sheet's 8" is the wall at the seat. Course split as A-A / C-C; the
    vertical bar at the seat is drawn but carries no mark (its identity is
    an open question: manhole seat bar vs the D1/D2 opening bar 403)."""
    if not str(_LIVE_PARAMS.get("has_manhole", "yes")).strip().lower() == "yes":
        return None
    TR = _junc_trace("DD")
    row = _junc_row()
    P = lambda x, y: (x * _JK, y * _JK)
    fig, ax = _junc_canvas(TR, P, "SECTION D-D — MANHOLE SEAT (D91A)", pad=(30, 36, 30, 40))
    tints = [[(495.1, 388.0), (538.9, 388.0), (538.9, 415.0), (579.6, 415.0), (579.6, 421.8),
              (528.8, 421.8), (528.8, 401.5), (503.5, 401.5), (503.5, 391.4), (495.1, 391.4)],
             [(484.2, 484.7), (528.8, 484.7), (528.8, 464.5), (579.6, 464.5), (579.6, 471.2),
              (538.9, 471.2), (538.9, 498.2), (484.2, 498.2)]]
    _junc_draw(ax, TR, P, tints=tints)
    for y in (438.04, 448.21):        # the wall's break, as the sheet draws it
        _pl_ln(ax, [P(522.9, y), P(552.3, y)], _PL_THIN)
        _pl_ln(ax, [P(558.4, y), P(579.5, y)], _PL_THIN)
    _pl_dim_h(ax, 528.82 * _JK, 538.94 * _JK, 411.96 * _JK, '8"', outside=True, fs=10.0)
    _junc_values_line(ax, *P(484.0, 503.0), [f"ts = {_in8(row['ts'])}", f"bs = {_in8(row['bs'])}"])
    for name, x, y, kind, frm in (
        ("deck_outer_bar",   519.54, 393.20, "hline", "above"),
        ("deck_outer_long",  533.69, 392.11, "dot",   "above"),
        ("deck_inner_bar",   517.03, 397.30, "hline", "below"),
        ("deck_inner_long",  531.19, 398.51, "dot",   "below"),
        ("floor_inner_bar",  507.59, 488.90, "hline", "above"),
        ("floor_inner_long", 493.44, 487.83, "dot",   "above"),
        ("floor_outer_bar",  517.03, 494.00, "hline", "below"),
    ):
        zone(ax, name, *P(x, y), kind=kind, approach=frm)
    return _to_png(fig)


def _sect_junc_ee() -> bytes | None:
    """Section E-E (D91A), the wall in elevation at the lateral opening, from
    the sheet's own linework: the hoop around the opening, the stirrups above
    and below it, the additional bars each side. Needs a lateral. An
    elevation cannot separate the two curtains, so 'e' / 'b' keep tagging on
    C-C; only the hoop, a stirrup and an additional bar are registered."""
    d = _junc_side_pipe_in()
    if d is None:
        return None
    TR = _junc_trace("EE")
    row = _junc_row()
    D = _in8(d)
    P = lambda x, y: (x * _JK, y * _JK)
    fig, ax = _junc_canvas(TR, P, "SECTION E-E — LATERAL OPENING (D91A)", pad=(24, 30, 30, 40))
    ring = _junc_pipe_ring("EE")
    opening = ([(519.4, 140.3), (553.2, 140.3)] + list(reversed(_ring_lower_half(ring))) if ring else
               [(519.4, 140.3), (553.2, 140.3), (553.2, 153.8), (548.5, 163.1), (537.1, 167.2),
                (525.3, 164.0), (519.5, 155.2), (519.4, 153.8)])
    _junc_draw(ax, TR, P, tints=[[(500.3, 105.2), (599.6, 105.2), (599.6, 195.2), (500.3, 200.4)]],
               whites=[opening])
    kw = dict(ha="center", va="center", fontsize=11.0, color=_LABEL, zorder=7,
              path_effects=_pl_halo(), fontweight="bold")
    _hot(ax, *P(536.3, 150.0), f"D = {D}",
         _hs("side_pipe_dia_in", label="Lateral pipe diameter", value=D), **kw)
    _pl_dim_h(ax, 505.93 * _JK, 519.43 * _JK, 154.59 * _JK, '9" MIN', fs=9.0)
    _pl_text(ax, *P(553.5, 171.0), ["FL"], fs=9.5)
    _junc_values_line(ax, *P(500.3, 205.0), [f"t = {_in8(row['t'])}"])
    ring = next(p for p in TR["bars"] if len(p) > 30)
    top = min(ring, key=lambda q: q[1] + 0.02 * abs(q[0] - 530.0))
    zone(ax, "pipe_opening_lateral", *P(*top), kind="hline")
    zone(ax, "lateral_stirrup", *P(529.5, 122.0), kind="vline")
    zone(ax, "lateral_add_bar", *P(517.9, 154.0), kind="vline")
    return _to_png(fig)


def _static_section_png(filename: str, zones=None) -> bytes | None:
    """Render a tracked standard-plan PNG as a gallery section page.

    ``zones`` are (name, ink spec) bar anchors resolved on this base's own
    pixels (web/ink_anchors.py); a spec the base cannot satisfy registers
    nothing."""
    from pathlib import Path as _Path

    base = _Path(__file__).parent.parent / "static" / "diagrams" / filename
    if not base.exists():
        return None
    img = _load_base_image(base)
    ih, iw = img.shape[:2]
    fig, ax = plt.subplots(figsize=(8.5, 8.5 * ih / iw))
    ax.imshow(img, extent=[0, 1, 0, 1], aspect="auto", zorder=0)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    if zones:
        _register_ink_zones(ax, img, zones)
    return _to_png(fig)


# D80 COMPLETE TYPICAL SECTION, the small-span (no haunch bar) base, per
# Waldo's corrected sheet (2026-09-13). Each family gets the bar it is drawn
# as: the hooked 'a' bars are the slab LINES (roof top line, invert upper
# line, both ending in the 180-degree hook at the left), the i-bars are the
# slab DOTS, the wall 'b' (outer) and 'e' (inner) bars are the two wall
# LINES, and the wall longitudinals are a dot of the outer column. The
# spreaders are not drawn, so they carry no mark. The 10-14 ft bases are a
# different trace and stay unanchored until they are audited.
# Approaches per Dane's 2026-09-13 markup: the roof i-bar (lower roof row)
# and the e-bar (inner wall line) are called out from INSIDE the box, so no
# leader crosses the a-bar line or the b-bar line to reach them; the a-bars
# from outside the slab, the b-bar and the wall longitudinal from outside
# the wall, the invert i-bar from below.
_D80_SMALL_SPAN_ZONES = [
    ("deck_outer_bar",   ("hline",  0.720, 0.866, 0.010, "from:above")),
    ("deck_outer_long",  ("dot_in", 0.44, 0.855, 0.75, 0.88, -1, "from:below")),
    ("floor_inner_bar",  ("hline",  0.720, 0.283, 0.010, "from:above")),
    ("floor_outer_long", ("dot_in", 0.44, 0.245, 0.75, 0.27, -1, "from:below")),
    ("wall_face_out",    ("vline",  0.400, 0.550, 0.008, "from:left")),
    ("wall_face_in",     ("vline",  0.433, 0.550, 0.008, "from:right")),
    ("wall_perimeter",   ("dot_in", 0.39, 0.35, 0.415, 0.75, "mid", "from:left")),
]


# ── D80 / D81 TYPICAL SECTIONS from the sheet's own linework (2026-11-14) ─────
# web/d80_d81_box_sections_trace.py. Each sheet prints two half sections
# (spans 4'-8' and 10'-14'); the drawer picks the one the span belongs to and
# replays it point for point. Live: S opens a band in the slab run (the
# centreline / centre wall rides with it), H a band in the wall run; end-on
# bars are re-spaced along every stretched run. The sheet draws the wall and
# slab thicknesses schematically (not to the span's scale), so they stay as
# drawn and T1 / T2 / T3, B and Bm print from the D80 / D81 tables on the
# sheet's own dimension lines. The paving notch (D80 Note 5), dashed on the
# sheet, is drawn solid only when the job has one.

_BOX_VIEWS = {
    "S48":   dict(wall="L", XO=286.71, XI=299.83, XC=348.00, YT=356.35, YS=369.47,
                  YI=((299.83, 459.44), (348.00, 459.44)), XB=330.0, YB=438.0, SPT=1.0,
                  half=True),
    "S1014": dict(wall="R", XO=490.00, XI=477.63, XC=410.15, YT=338.95, YS=349.63,
                  YI=((410.15, 470.52), (477.63, 470.52)), XB=440.0, YB=412.0,
                  SPT=67.48 / 72.0, half=True),
    "D48":   dict(wall="L", XO=92.28, XI=100.72, XCW=190.69, XC=193.50, YT=394.03,
                  YS=402.00, YI=((100.72, 490.10), (190.69, 491.97)), XB=146.0, YB=446.0,
                  SPT=89.97 / 96.0, half=False),
    "D1014": dict(wall="R", XO=452.70, XI=442.58, XCW=316.62, XC=313.62, YT=388.44,
                  YS=398.19, YI=((316.62, 506.15), (442.58, 503.53)), XB=380.0, YB=452.0,
                  SPT=125.96 / 144.0, half=False),
}

_BOX_TINT = {
    "S48":   ([(286.71, 356.35), (348.0, 356.35), (348.0, 369.47), (301.24, 369.47), (299.83, 370.88),
               (299.83, 459.44), (348.0, 459.44), (348.0, 472.29), (286.71, 472.29)], None),
    "S1014": ([(490.0, 338.95), (410.15, 338.95), (410.15, 349.63), (476.78, 349.63), (477.63, 350.48),
               (477.63, 470.52), (410.15, 470.52), (410.15, 482.89), (490.0, 482.89)], None),
    "D48":   ([(92.28, 394.03), (193.5, 394.03), (193.5, 501.89), (92.28, 499.72)],
              [(100.72, 402.7), (101.42, 402.0), (189.98, 402.0), (190.69, 402.7), (190.69, 491.97),
               (100.72, 490.1)]),
    "D1014": ([(313.62, 388.44), (452.7, 388.44), (452.7, 513.44), (313.62, 516.34)],
              [(316.62, 398.75), (317.18, 398.19), (442.02, 398.19), (442.58, 398.75),
               (442.58, 503.53), (316.62, 506.15)]),
}
_BOX_NOTCH_TINT = {
    "S48":   [(275.46, 378.85), (286.71, 378.85), (286.71, 412.59), (275.46, 401.34)],
    "S1014": [(490.0, 352.45), (496.75, 352.45), (496.75, 365.94), (490.0, 372.69)],
}


def _box_trace(key: str) -> dict:
    from web import d80_d81_box_sections_trace as _tr
    return getattr(_tr, key)


def _box_drag_as(spot_field_inches: float):
    """Re-scale the last drawn dimension's drag spec: an S/2 line edits the
    whole span, so one line-length of drag is a full span, not S/2."""
    if _PENDING_TAGS:
        art = _PENDING_TAGS[-1][0]
        dl = getattr(art, "_cn_dimline", None)
        if dl:
            art._cn_dimline = (dl[0], dl[1], spot_field_inches, dl[3])


def _box_half_png(key: str, *, span_ft: float, height_ft: float, vals: dict, live: bool,
                  title: str, notch: bool = False, zones=(), cover_ft=None,
                  extra_dims=(), notes=()) -> bytes:
    """One D80 / D81 half section replayed from the sheet. ``vals`` carries the
    table values (T1, T2, T3, B, Bm); ``live`` stretches S and H and writes the
    job's numbers (False: the sheet's letters at the sheet's size). ``zones``
    is a list of (name, kind, (x, y) sheet point or 'dot:<group>:<index>',
    approach)."""
    TR = _box_trace(key)
    G = _BOX_VIEWS[key]
    S = G["SPT"]
    (xa, ya), (xb_, yb_) = G["YI"]
    yi_at = lambda x: ya + (yb_ - ya) * (x - xa) / (xb_ - xa)
    span_in, h_in = span_ft * 12.0, height_ft * 12.0
    if live:
        if G["half"]:
            dS = span_in / 2.0 * S - abs(G["XC"] - G["XI"])
        else:
            dS = span_in * S - abs(G["XCW"] - G["XI"])
        dH = h_in * S - (yi_at(G["XI"]) - G["YS"])
    else:
        dS = dH = 0.0
    K = 10.0
    XB, YB = G["XB"], G["YB"]

    def P(x, y):
        return ((x + (dS if x > XB else 0.0)) * K, (y + (dH if y > YB else 0.0)) * K)

    use_notch = notch and bool(TR["notch_lines"])
    lines = TR["lines"] + (TR["notch_lines"] if use_notch else [])
    bars = TR["bars"] + (TR["notch_bars"] if use_notch else [])
    pts = [P(x, y) for p in lines + bars for x, y in p]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    padl = 70 if (G["wall"] == "R" and not G["half"]) else 46
    padr = 30 if (G["wall"] == "R" and not G["half"]) else 64
    fig, ax = _pl_setup((x1 - x0) + (padl + padr) * K, (y1 - y0) + 80 * K, title)
    ax.set_xlim(x0 - padl * K, x1 + padr * K); ax.set_ylim(y1 + 46 * K, y0 - 34 * K)
    outer, inner = _BOX_TINT[key]
    _pl_fill(ax, [P(*q) for q in outer])
    if inner:
        _pl_fill(ax, [P(*q) for q in inner], color="white", z=1.5)
    if use_notch and key in _BOX_NOTCH_TINT:
        _pl_fill(ax, [P(*q) for q in _BOX_NOTCH_TINT[key]])
    for p in lines:
        px = [q[0] for q in p]; py = [q[1] for q in p]
        big = max(max(px) - min(px), max(py) - min(py)) > 25
        _pl_ln(ax, [P(*q) for q in p], _PL_LW if big else _PL_MED)
    for p in TR["hidden"]:
        _pl_ln(ax, [P(*q) for q in p], _PL_HID, ls=_PL_DASH)
    for p in bars:
        q = [P(*a) for a in p]
        ax.plot([a for a, _ in q], [b for _, b in q], color=_REBAR, lw=1.7,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    # -- end-on bars: slab rows and wall columns re-spaced across the bands ----
    xl, xr = sorted((G["XI"], G.get("XCW", G["XC"])))
    wall_x = sorted((G["XO"], G["XI"]))
    cw = (sorted((G["XCW"], G["XC"])) if "XCW" in G else None)
    slope = (yb_ - ya) / (xb_ - xa)
    # rows of a slab cluster on y (less the invert's 48:1 slope), columns of a
    # wall on x; a new row / column starts at a gap over 1.4 pt
    raw: dict = {}
    loose = []
    for x, y in TR["dots"] + (TR["notch_dots"] if use_notch else []):
        if xl + 0.6 < x < xr - 0.6:
            row = "roof" if y < (G["YS"] + yi_at(x)) / 2 else "inv"
            r = y - (slope * (x - xa) if row == "inv" else 0.0)
            raw.setdefault(("r", row), []).append((r, x, y))
        elif wall_x[0] - 0.2 <= x <= wall_x[1] + 0.2 and G["YS"] + 1.5 < y < yi_at(x) - 1.5:
            raw.setdefault(("c", "wall"), []).append((x, x, y))
        elif cw and cw[0] - 0.3 <= x <= cw[1] + 0.3 and G["YS"] + 1.5 < y < yi_at(x) - 1.5:
            raw.setdefault(("c", "centre"), []).append((x, x, y))
        else:
            loose.append((x, y))
    groups: dict = {}
    for (kind_, name_), items in raw.items():
        items.sort()
        n, prev = 0, None
        for r, x, y in items:
            if prev is not None and r - prev > 1.4:
                n += 1
            prev = r
            groups.setdefault((kind_, name_, n), []).append((x, y))
    placed = {}
    dots = [P(x, y) for x, y in loose]
    for gk, g in groups.items():
        g.sort(key=lambda q: q[0] if gk[0] == "r" else q[1])
        if len(g) >= 2 and live:
            gaps = sorted(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(g, g[1:]))
            pitch = gaps[len(gaps) // 2] * K
            pts_ = _junc_respace([P(*q) for q in g], pitch)
        else:
            pts_ = [P(*q) for q in g]
        placed[gk] = pts_
        dots += pts_
    ax.scatter([d[0] for d in dots], [d[1] for d in dots], s=20, color=_REBAR,
               edgecolors="white", linewidths=0.5, zorder=6)
    # -- dimensions -------------------------------------------------------------
    for txt_, (nx, ny), fs_ in notes:
        ax.text(*P(nx, ny), txt_, ha="center", va="center", fontsize=fs_, color=_LABEL,
                zorder=6, path_effects=_pl_halo())
    for d in list(_BOX_DIMS[key](G, vals, span_ft, height_ft, live)) + list(extra_dims):
        kind = d[0]
        if kind == "h":
            _, xa_, xb2, yy, txt, spot, kw, ext = d
            for x_, (e0, e1) in ext:
                _pl_ext(ax, [P(x_, e0), P(x_, e1)])
            _pl_dim_h(ax, P(xa_, yy)[0], P(xb2, yy)[0], P(xa_, yy)[1], txt, spot, **kw)
        elif kind == "v":
            _, xx, ya_, yb2, txt, spot, kw, ext = d
            for y_, (e0, e1) in ext:
                _pl_ext(ax, [P(e0, y_), P(e1, y_)])
            _pl_dim_v(ax, P(xx, ya_)[0], P(xx, ya_)[1], P(xx, yb2)[1], txt, spot, **kw)
        if live and spot and spot.get("field") == "span_ft" and G["half"]:
            _box_drag_as(span_in)
    if cover_ft is not None and live:
        _hot(ax, x0 - padl * K + 20, y1 + 30 * K, f"Max Earth Cover = {int(cover_ft)}'-0\"",
             _hs("max_earth_cover_ft", label="Max earth cover", value=str(int(cover_ft))),
             ha="left", va="top", fontsize=10, color=_LABEL, fontweight="bold", zorder=6)
    # -- anchors ------------------------------------------------------------------
    def find(spec):
        if isinstance(spec, tuple) and len(spec) == 5:     # (x0, y0, x1, y1, t) on a bar
            ax_, ay_ = P(spec[0], spec[1]); bx_, by_ = P(spec[2], spec[3]); t = spec[4]
            return (ax_ + (bx_ - ax_) * t, ay_ + (by_ - ay_) * t)
        if isinstance(spec, tuple):
            return P(*spec)
        _, grp, idx = spec.split(":")
        kind_, name_, sel = grp.split("/")
        cand = [v for k, v in placed.items() if k[0] == kind_ and k[1] == name_]
        cand.sort(key=lambda g: g[0][1] if kind_ == "r" else g[0][0])
        g = cand[int(sel)]
        return g[int(idx)]
    for name, kind, spec, frm, *extra in zones:
        x, y = find(spec)
        zone(ax, name, x, y, kind=kind, approach=frm,
             label_shift=(extra[0] if extra else None))
    return _to_png(fig)


def _bd(kind, a, b, c, txt, spot=None, ext=(), **kw):
    return (kind, a, b, c, txt, spot, kw, ext)


def _box_dims_s48(G, v, span_ft, height_ft, live):
    L = lambda k: (f"{k} = {_fmt_dim(v[k])}" if live else k)
    sp = _fmt_dim_value("span_ft", span_ft); hv = _fmt_dim_value("height_ft", height_ft)
    hs_s = _hs("span_ft", label="Span", value=sp) if live else None
    hs_h = _hs("height_ft", label="Height", value=hv) if live else None
    return [
        _bd("h", 290.46, 323.22, 351.15, L("B"), ext=((290.46, (349.6, 359.6)), (323.22, (349.6, 357.7))), fs=10.0),
        _bd("v", 360.24, 356.35, 369.47, L("T1"), ext=((356.35, (350.4, 361.8)), (369.47, (350.4, 361.8))), outside=True, side=1, fs=10.0),
        _bd("v", 360.24, 459.44, 472.29, L("T3"), ext=((459.44, (350.4, 361.8)), (472.29, (350.4, 361.8))), outside=True, side=1, fs=10.0),
        _bd("v", 340.0, 369.47, 459.44, f"H = {_fmt_dim(height_ft * 12)}" if live else "H", hs_h, side=-1, fs=10.5),
        _bd("h", 290.46, 323.42, 491.42, L("B"), ext=((290.46, (469.3, 493.0)), (323.42, (471.2, 493.0))), fs=10.0),
        _bd("h", 286.71, 299.82, 500.04, L("T2"), ext=((286.71, (474.7, 501.6)), (299.82, (492.4, 501.6))), outside=True, fs=10.0),
        _bd("h", 299.82, 348.0, 500.04, f"S/2 = {_fmt_dim(span_ft * 6)}" if live else "S/2", hs_s,
            ext=((348.0, (474.7, 501.6)),), fs=10.5),
        _bd("h", 299.83, 322.28, 382.16, f"S/4 = {_fmt_dim(span_ft * 3)}" if live else "S/4",
            ext=((322.28, (367.4, 383.7)),), fs=9.0),
        _bd("v", 276.45, 448.2, 459.44, '6"', ext=((448.2, (274.9, 284.4)), (459.44, (274.9, 284.4))), outside=True, side=-1, fs=9.5),
    ]


def _box_dims_s1014(G, v, span_ft, height_ft, live):
    L = lambda k: (f"{k} = {_fmt_dim(v[k])}" if live else k)
    sp = _fmt_dim_value("span_ft", span_ft); hv = _fmt_dim_value("height_ft", height_ft)
    hs_s = _hs("span_ft", label="Span", value=sp) if live else None
    hs_h = _hs("height_ft", label="Height", value=hv) if live else None
    return [
        _bd("h", 448.39, 487.75, 329.03, L("B"), ext=((448.39, (327.5, 338.1)), (487.75, (327.5, 339.1))), fs=10.0),
        _bd("v", 400.22, 338.95, 349.63, L("T1"), ext=((338.95, (398.6, 407.6)), (349.63, (398.6, 407.6))), outside=True, side=-1, fs=10.0),
        _bd("v", 398.99, 470.52, 482.89, L("T3"), ext=((470.52, (397.4, 408.6)), (482.89, (397.4, 408.6))), outside=True, side=-1, fs=10.0),
        _bd("v", 420.0, 349.63, 470.52, f"H = {_fmt_dim(height_ft * 12)}" if live else "H", hs_h, side=1, fs=10.5),
        _bd("h", 443.59, 487.75, 493.87, L("B"), ext=((443.59, (484.4, 495.4)), (487.75, (483.3, 495.4))), fs=10.0),
        _bd("h", 410.15, 477.66, 504.75, f"S/2 = {_fmt_dim(span_ft * 6)}" if live else "S/2", hs_s,
            ext=((410.15, (487.3, 506.3)), (477.66, (495.8, 506.3))), fs=10.5),
        _bd("h", 477.66, 490.0, 504.75, L("T2"), ext=((490.0, (487.3, 506.3)),), outside=True, fs=10.0),
        _bd("h", 443.89, 477.63, 382.16, f"S/4 = {_fmt_dim(span_ft * 3)}" if live else "S/4",
            ext=((443.89, (348.3, 383.7)),), fs=9.0),
        _bd("v", 501.5, 463.77, 470.52, '6"', ext=((463.77, (492.4, 503.9)), (470.52, (492.4, 503.9))), outside=True, side=1, fs=9.5),
    ]


def _box_dims_d48(G, v, span_ft, height_ft, live):
    L = lambda k: (f"{k} = {_fmt_dim(v[k])}" if live else k)
    sp = _fmt_dim_value("span_ft", span_ft); hv = _fmt_dim_value("height_ft", height_ft)
    hs_s = _hs("span_ft", label="Span", value=sp) if live else None
    hs_h = _hs("height_ft", label="Height", value=hv) if live else None
    ex_r = lambda y: (y, (195.9, 205.8))
    return [
        _bd("h", 94.16, 123.64, 387.29, L("B"), ext=((94.16, (385.7, 395.0)), (123.64, (385.7, 394.0))), fs=10.0),
        _bd("h", 171.95, 193.5, 387.29, L("Bm"), ext=((171.95, (385.7, 394.0)), (193.5, (385.7, 391.7))), fs=10.0),
        _bd("v", 204.22, 394.03, 402.0, L("T1"), ext=(ex_r(394.03), ex_r(402.0)), outside=True, side=1, fs=10.0),
        _bd("v", 204.22, 402.0, 491.97, f"H = {_fmt_dim(height_ft * 12)}" if live else "H", hs_h,
            ext=(ex_r(491.97),), side=1, fs=10.5),
        _bd("v", 204.22, 491.97, 501.89, L("T3"), ext=(ex_r(501.89),), outside=True, side=1, fs=10.0),
        _bd("h", 94.16, 125.02, 506.5, L("B"), ext=((94.16, (497.2, 508.1)), (125.02, (499.2, 508.1))), fs=10.0),
        _bd("h", 171.95, 193.5, 508.73, L("Bm"), ext=((171.95, (500.2, 510.3)),), fs=10.0),
        _bd("h", 92.28, 100.72, 522.1, L("T2"), ext=((92.28, (502.1, 523.7)), (100.72, (507.5, 523.7))), outside=True, fs=10.0),
        _bd("h", 100.72, 190.69, 522.1, f"SPAN S = {_fmt_dim(span_ft * 12)}" if live else "SPAN, S", hs_s,
            ext=((190.69, (510.0, 523.7)),), fs=10.5),
        _bd("h", 190.69, 193.5, 522.1, '3"', ext=((193.5, (514.0, 523.7)),), outside=True, fs=9.5),
        _bd("h", 100.72, 123.21, 427.64, "S/4", ext=((123.21, (401.6, 429.2)),), fs=9.0),
        _bd("h", 168.19, 190.69, 427.64, "S/4", ext=((168.19, (401.6, 429.2)),), fs=9.0),
        _bd("v", 83.0, 484.47, 490.1, '6"', ext=((484.47, (82.3, 89.9)), (490.1, (82.3, 89.9))), outside=True, side=-1, fs=9.5),
    ]


def _box_dims_d1014(G, v, span_ft, height_ft, live):
    L = lambda k: (f"{k} = {_fmt_dim(v[k])}" if live else k)
    sp = _fmt_dim_value("span_ft", span_ft); hv = _fmt_dim_value("height_ft", height_ft)
    hs_s = _hs("span_ft", label="Span", value=sp) if live else None
    hs_h = _hs("height_ft", label="Height", value=hv) if live else None
    ex_l = lambda y: (y, (300.6, 311.3))
    return [
        _bd("h", 423.97, 451.2, 380.53, L("B"), ext=((423.97, (379.0, 388.3)), (451.2, (379.0, 389.5))), fs=10.0),
        _bd("h", 313.62, 341.44, 382.58, L("Bm"), ext=((341.44, (381.0, 387.5)),), fs=10.0),
        _bd("v", 302.14, 388.44, 398.19, L("T1"), ext=(ex_l(388.44), ex_l(398.19)), outside=True, side=-1, fs=10.0),
        _bd("v", 302.14, 398.19, 506.15, f"H = {_fmt_dim(height_ft * 12)}" if live else "H", hs_h,
            ext=(ex_l(506.15),), side=-1, fs=10.5),
        _bd("v", 302.14, 506.15, 516.34, L("T3"), ext=(ex_l(516.34),), outside=True, side=-1, fs=10.0),
        _bd("h", 423.97, 451.2, 520.53, L("B"), ext=((423.97, (514.9, 522.1)), (451.2, (513.3, 522.1))), fs=10.0),
        _bd("h", 313.62, 341.4, 523.23, L("Bm"), ext=((341.4, (516.3, 524.8)),), fs=10.0),
        # the sheet runs this chain inside the barrel (y 461.07); with the
        # job's numbers written on it the text covered the wall bars, so it
        # hangs under the box instead
        _bd("h", 316.62, 442.58, 533.0, f"SPAN S = {_fmt_dim(span_ft * 12)}" if live else "SPAN, S", hs_s,
            ext=((316.62, (507.5, 534.6)), (442.58, (505.0, 534.6))), fs=10.5),
        _bd("h", 442.58, 452.7, 533.0, L("T2"), ext=((452.7, (515.0, 534.6)),), outside=True, fs=10.0),
        _bd("h", 313.62, 316.62, 533.0, '3"', ext=((313.62, (518.0, 534.6)),), outside=True, fs=9.5),
        _bd("h", 316.62, 348.11, 421.59, "S/4", ext=((348.11, (398.1, 423.2)),), fs=9.0),
        _bd("h", 411.09, 442.58, 421.59, "S/4", ext=((411.09, (398.7, 423.2)),), fs=9.0),
        _bd("v", 466.0, 499.03, 503.53, '6"', ext=((499.03, (455.9, 467.5)), (503.53, (455.9, 467.5))), outside=True, side=1, fs=9.5),
    ]


_BOX_DIMS = {"S48": _box_dims_s48, "S1014": _box_dims_s1014,
             "D48": _box_dims_d48, "D1014": _box_dims_d1014}

# Anchors per view: (zone, kind, sheet point or "dot:<r|c>/<group>/<n>:<i>",
# approach). D80 4'-8' keeps Waldo's corrected reading (2026-09-13): the
# hooked 'a' bars are the slab LINES, the i-bars the slab DOTS, the wall 'b'
# (outer) and 'e' (inner) curtains the two wall LINES, the wall longitudinal
# a dot of the outer column; approaches per Dane's 2026-09-13 markup. The
# 10'-14' single box stays unanchored until it is audited (as before).
_BOX_ZONES = {
    "S48": [
        ("deck_outer_bar",   "hline", (289.88, 360.86, 348.0, 360.86, 0.62), "above"),
        ("deck_outer_long",  "dot",   "dot:r/roof/0:-1", "below"),
        ("floor_inner_bar",  "hline", (293.4, 463.19, 348.09, 463.19, 0.50), "above"),
        ("floor_outer_long", "dot",   "dot:r/inv/1:-1", "below"),
        ("wall_face_out",    "vline", (290.46, 361.98, 290.46, 466.98, 0.52), "left"),
        ("wall_face_in",     "vline", (296.08, 360.58, 296.08, 469.92, 0.52), "right"),
        ("wall_perimeter",   "dot",   "dot:c/wall/0:-2", "left"),
    ],
    # D81: the nine of the corrected 4'-8' sheet (2026-11-10/11): the long
    # 'f' bar the roof's top line, the 'a' bars its lower line, the roof
    # i-bars a dot of the lower row clear of Bm, the invert 'a' its upper
    # line, the invert i-bars a dot of its lower row called from the barrel
    # with the arrow ON the dot (no dot-edge stop: they are half-size); the
    # wall b / e curtains, the longitudinal low on the outer column, the
    # centre wall its bar line.
    "D48": [
        ("wall_face_out",  "vline", (94.16, 397.34, 94.16, 495.57, 0.4), "left"),
        ("wall_face_in",   "vline", (98.84, 395.09, 98.84, 497.61, 0.4), "right"),
        ("wall_perimeter", "dot",   "dot:c/wall/0:-2", "left"),
        ("wall_center",    "vline", (192.56, 395.22, 192.56, 499.59, 0.5), "left"),
        ("deck_f_long",    "hline", (94.37, 395.44, 193.5, 395.44, 0.46), "above"),
        ("deck",           "hline", (95.39, 400.13, 193.51, 400.13, 0.46), "below"),
        ("deck_i",         "dot",   "dot:r/roof/1:-5", "below"),
        ("floor",          "hline", (96.14, 491.84, 193.5, 493.92, 0.46), "above"),
        ("floor_i",        None,    "dot:r/inv/1:-3", "above"),
    ],
    "D1014": [
        ("wall_face_out",  "vline", (451.2, 391.82, 451.2, 510.12, 0.4), "right"),
        ("wall_face_in",   "vline", (444.08, 390.18, 444.08, 511.88, 0.4), "left"),
        ("wall_perimeter", "dot",   "dot:c/wall/1:-2", "right"),
        ("wall_center",    "vline", (315.12, 390.18, 315.12, 513.18, 0.5), "right"),
        ("deck_f_long",    "hline", (313.62, 389.57, 451.2, 389.57, 0.5), "above"),
        ("deck",           "hline", (313.62, 396.69, 450.65, 396.69, 0.5), "below"),
        ("deck_i",         "dot",   "dot:r/roof/1:4", "below"),
        ("floor",          "hline", (313.62, 507.72, 450.63, 504.86, 0.5), "above"),
        ("floor_i",        None,    "dot:r/inv/1:3", "above"),
    ],
}


def _box_d80_vals(span_ft, height_ft, cover_ft):
    row = _d80_row(span_ft, height_ft, cover_ft)
    if row is None:
        return None
    return {k: float(row[k]) for k in ("T1", "T2", "T3", "B")}


def _box_d81_vals(span_ft, height_ft, cover_ft):
    try:
        from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE
    except Exception:
        return None
    ck = 20 if cover_ft > 10 else 10
    row = _D81_TABLE.get((int(span_ft), int(height_ft), ck))
    if row is None:
        cands = [k for k in _D81_TABLE if k[0] == int(span_ft) and k[2] == ck]
        if cands:
            row = _D81_TABLE[min(cands, key=lambda k: abs(k[1] - height_ft))]
    if row is None:
        return None
    return {"T1": float(row["T1"]), "T2": float(row["T2"]), "T3": float(row["T3"]),
            "B": float(row["B_in"]), "Bm": float(row["Bm_in"])}


def _box_params():
    def _num(key, default):
        try:
            return float(_LIVE_PARAMS.get(key, default))
        except (TypeError, ValueError):
            return default
    return _num("span_ft", 8.0), _num("height_ft", 6.0), int(_num("max_earth_cover_ft", 10))


def _sect_box_culvert_typical() -> bytes | None:
    """D80 Typical Section from the sheet's own linework: the 4'-8' half
    section below a 10 ft span, the 10'-14' one from 10 ft. The paving notch
    is drawn solid when the job has one (the sheet dashes it as optional)."""
    span_ft, height_ft, cover_ft = _box_params()
    vals = _box_d80_vals(span_ft, height_ft, cover_ft)
    notch = str(_LIVE_PARAMS.get("paving_notch", "No")).strip().lower() in {"yes", "true", "1"}
    key = "S1014" if span_ft >= 10 else "S48"
    live = vals is not None
    return _box_half_png(key, span_ft=span_ft, height_ft=height_ft, vals=vals or {},
                         live=live, title="COMPLETE TYPICAL SECTION (D80)", notch=notch,
                         zones=_BOX_ZONES.get(key, ()), cover_ft=cover_ft)


def _sect_double_box_overlay() -> bytes | None:
    """D81 Typical Section with the job's numbers, from the sheet's own
    linework: the 4'-8' half section to an 8 ft span, the 10'-14' one above."""
    span_ft, height_ft, cover_ft = _box_params()
    vals = _box_d81_vals(span_ft, height_ft, cover_ft)
    key = "D1014" if span_ft > 8 else "D48"
    return _box_half_png(key, span_ft=span_ft, height_ft=height_ft, vals=vals or {},
                         live=vals is not None,
                         title="TYPICAL SECTION — DOUBLE BOX CULVERT (D81)",
                         zones=_BOX_ZONES[key], cover_ft=cover_ft)


def _sect_double_box_4_to_8() -> bytes | None:
    """D81's own 4'-8' typical section as the sheet prints it (letters, sheet
    size), for spans through 8 ft; same anchors as the live page."""
    span_ft, height_ft, cover_ft = _box_params()
    if span_ft > 8:
        return None
    return _box_half_png("D48", span_ft=span_ft, height_ft=height_ft, vals={}, live=False,
                         title="COMPLETE TYPICAL SECTION, SPANS 4'-8' (D81)",
                         zones=_BOX_ZONES["D48"])


# The PAVING NOTCH DETAIL page (D80): the 4'-8' half section with the notch
# drawn solid, at the job's S and H (the old page also used the small-span
# trace at every span), plus the notch's own sheet dimensions -- 1'-0" from
# the roof top to the notch, 1'-0" of notch, its 6" and the 1:1 below. The
# seven anchors keep the old page's names (bar_zones "*" routing) on the
# sheet's bars: the roof a-bar line, a lower roof dot (f), the invert a-bar
# line, the wall curtains, a wall dot (h) and an inner-column dot (spreaders).
_BOX_NOTCH_ZONES = [
    ("deck",           "hline", (289.88, 360.86, 348.0, 360.86, 0.62), "above"),
    ("deck_soffit",    "dot",   "dot:r/roof/1:-1", "below"),   # clear of S/4
    ("floor",          "hline", (293.4, 463.19, 348.09, 463.19, 0.50), "above"),
    ("wall_face_out",  "vline", (290.46, 361.98, 290.46, 466.98, 0.62), "left"),
    ("wall_face_in",   "vline", (296.08, 360.58, 296.08, 469.92, 0.52), "right"),
    ("wall_perimeter", "dot",   "dot:c/wall/0:-2", "left"),
    ("wall_mid",       "dot",   "dot:c/wall/1:-1", "right"),
]


def _sect_box_culvert_notch() -> bytes | None:
    """D80 PAVING NOTCH DETAIL from the sheet's own linework (2026-11-14,
    replacing the traced Singleboxculvertdrawings overlay). Only for a job
    with a paving notch."""
    if str(_LIVE_PARAMS.get("paving_notch", "No")).strip().lower() not in {"yes", "true", "1"}:
        return None
    span_ft, height_ft, cover_ft = _box_params()
    vals = _box_d80_vals(span_ft, height_ft, cover_ft)
    extra = [
        _bd("v", 241.22, 356.35, 378.85, "1'-0\"",
            ext=((356.35, (239.65, 284.35)), (378.85, (239.65, 273.1))), side=-1, fs=10.0),
        _bd("v", 241.22, 378.85, 401.34, "1'-0\"",
            ext=((401.34, (239.65, 273.1)),), side=-1, fs=10.0),
        _bd("h", 275.46, 286.71, 372.76, '6"',
            ext=((275.46, (371.2, 378.6)), (286.71, (371.2, 376.5))), outside=True, fs=10.0),
    ]
    return _box_half_png("S48", span_ft=span_ft, height_ft=height_ft, vals=vals or {},
                         live=vals is not None, title="PAVING NOTCH DETAIL (D80)", notch=True,
                         zones=_BOX_NOTCH_ZONES, cover_ft=cover_ft, extra_dims=extra,
                         notes=(("1:1", (278.6, 409.6), 9.5),))


def _sect_box_culvert_overlay() -> bytes | None:
    # This older base depicts the paving notch; never show it for a plain box.
    if str(_LIVE_PARAMS.get('paving_notch', 'No')).strip().lower() not in {'yes', 'true', '1'}:
        return None
    return _d80_section_png(float(_LIVE_PARAMS.get('span_ft', 8)),
                            float(_LIVE_PARAMS.get('height_ft', 6)),
                            int(_LIVE_PARAMS.get('max_earth_cover_ft', 10)))


# Clear-span dimension for the D80 invert bases that do not draw one (the V
# base does). Pixel coordinates on the 1800 x 1200 bases, measured off the
# ink: x of the LEFT and RIGHT inside wall faces, and y of the roof's
# underside, where the inside faces begin. Drawn like the V base's own S
# dimension: extension lines on the inside faces, the dimension line 29 px
# under the label, arrowheads on the extension lines.
_D80_INVERT_SPAN = {
    "flat":        (621, 1142, 238),
    "trapezoidal": (618, 1190, 227),
    "sloped":      (632, 1216, 276),
}
_D80_INVERT_SPAN_LABEL_Y = 90          # where the S label always sat
_D80_INVERT_SPAN_LINE_DY = 29          # V base: dimension line under its label


def _box_invert_span_dim(ax, profile, text, hotspot):
    """S between the inside wall faces. Positions are on the 1800 x 1200
    base and go in as axes fractions, like every other invert label: the
    base is thumbnailed before imshow, so its pixel (data) coordinates are
    not the measured ones."""
    xl, xr, y_under = _D80_INVERT_SPAN[profile]
    y_lab = _D80_INVERT_SPAN_LABEL_Y
    y_dim = y_lab + _D80_INVERT_SPAN_LINE_DY

    def fx(x):
        return x / 1800

    def fy(y):
        return 1 - y / 1200

    ink = dict(color="black", lw=0.6, zorder=4, transform=ax.transAxes)
    for x in (xl, xr):                                   # extension lines
        ax.plot([fx(x), fx(x)], [fy(y_dim - 17), fy(y_under)], **ink)
    ax.annotate("", xy=(fx(xl), fy(y_dim)), xytext=(fx(xr), fy(y_dim)),
                xycoords="axes fraction", textcoords="axes fraction", zorder=4,
                arrowprops=dict(arrowstyle="<|-|>", color="black", lw=0.6,
                                mutation_scale=7, shrinkA=0, shrinkB=0))
    _hot(ax, fx((xl + xr) / 2), fy(y_lab), text, hotspot, transform=ax.transAxes,
         ha="center", va="center", fontsize=9, color=_LABEL,
         bbox=dict(facecolor="white", edgecolor="none", pad=2))


# Roof (T1) and wall (T2) thickness on the Invert Profile sheet (Waldo,
# 2026-11-07: "on the big invert profile add T1, T2 and span"). Pixel
# positions on the 1800 x 1200 bases, measured off the ink:
#   hx      x of the base's own H / T3 dimension line (T1 continues it up)
#   roof    (top, underside) y of the roof slab
#   wall    (outer, inner) x of the LEFT wall's faces
#   bottom  y of the box's underside under that wall
# Same placement as the D80 Complete Typical Section: T1 in the vertical
# chain with H and T3, T2 under the wall with its value below the line.
_D80_INVERT_THICKNESS = {
    "flat":        dict(hx=452, roof=(163, 239), wall=(545, 621), bottom=838),
    "v":           dict(hx=566, roof=(227, 302), wall=(648, 722), bottom=906),
    "trapezoidal": dict(hx=434, roof=(145, 229), wall=(534, 618), bottom=911),
    "sloped":      dict(hx=451, roof=(192, 279), wall=(547, 632), bottom=948),
}


def _box_invert_thickness_dims(ax, profile, t1_in, t2_in):
    """T1 up the left chain, T2 under the left wall (axes fractions)."""
    g = _D80_INVERT_THICKNESS[profile]

    def fx(x):
        return x / 1800

    def fy(y):
        return 1 - y / 1200

    ink = dict(color="black", lw=0.6, zorder=4, transform=ax.transAxes)
    arrow = dict(arrowstyle="<|-|>", color="black", lw=0.6, mutation_scale=7,
                 shrinkA=0, shrinkB=0)
    lab = dict(transform=ax.transAxes, ha="center", va="center", fontsize=9,
               color=_LABEL, zorder=6, bbox=dict(facecolor="white", edgecolor="none", pad=2))
    # T1: extension line off the roof top, dimension on the H line
    hx, (top, under) = g["hx"], g["roof"]
    ax.plot([fx(hx - 15), fx(g["wall"][0] - 8)], [fy(top), fy(top)], **ink)
    ax.annotate("", xy=(fx(hx), fy(top)), xytext=(fx(hx), fy(under)),
                xycoords="axes fraction", textcoords="axes fraction", zorder=4,
                arrowprops=arrow)
    # Horizontal (Dane 2026-11-10: T1, H and T3 read sideways). T1's extent
    # is short and close to the wall, so its text sits just LEFT of its
    # dimension line rather than across it (centred, it ran into the wall).
    ax.text(fx(hx - 8), fy((top + under) / 2), f"T1 = {_fmt_dim(t1_in)}",
            **dict(lab, ha="right"))
    # T2: under the left wall, outer face to inner face, value below
    (xo, xi), bot = g["wall"], g["bottom"]
    y_dim = bot + 60
    for x in (xo, xi):
        ax.plot([fx(x), fx(x)], [fy(bot + 8), fy(y_dim + 17)], **ink)
    ax.annotate("", xy=(fx(xo), fy(y_dim)), xytext=(fx(xi), fy(y_dim)),
                xycoords="axes fraction", textcoords="axes fraction", zorder=4,
                arrowprops=arrow)
    ax.text(fx((xo + xi) / 2), fy(y_dim + 34), f"T2 = {_fmt_dim(t2_in)}", **lab)


def _annotate_box_invert(ax, profile):
    """Live labels calibrated to the original 1800 x 1200 invert drawings."""
    from vistadetail.engine.rules.box_culvert_rules import _bc_lookup
    from vistadetail.engine.reasoning_logger import ReasoningLogger

    span = float(_LIVE_PARAMS.get('span_ft', 8))
    height = float(_LIVE_PARAMS.get('height_ft', 6))
    cover = int(_LIVE_PARAMS.get('max_earth_cover_ft', 10))
    row = _bc_lookup(int(span), height, cover, ReasoningLogger(sheet=None))

    def label(x, y, text, field=None, rotation=0):
        kw = dict(transform=ax.transAxes, ha='center', va='center',
                  fontsize=9, color=_LABEL, rotation=rotation,
                  bbox=dict(facecolor='white', edgecolor='none', pad=2))
        if field:
            _hot(ax, x / 1800, 1 - y / 1200, text,
                 _hs(field, value=_fmt_dim_value(field, span if field == 'span_ft' else height)), **kw)
        else:
            ax.text(x / 1800, 1 - y / 1200, text, **kw)

    positions = {'flat': (410, 500, 410, 800),
                 'v': (525, 550, 450, 865),
                 'trapezoidal': (390, 520, 305, 870),
                 'sloped': (410, 565, 409, 905)}
    hx, hy, tx, ty = positions[profile]
    label(hx, hy, f'H = {_fmt_dim(height * 12)}', 'height_ft')     # horizontal (Dane 2026-11-10)
    if tx is not None:
        label(tx, ty, f'T3 = {_fmt_dim(row["T3"])}')               # horizontal (Dane 2026-11-10)
    if profile == 'v':
        # the V base draws its own S dimension line and extension lines
        label(960, 105, f'S = {_fmt_dim(span * 12)}', 'span_ft')
    else:
        _box_invert_span_dim(ax, profile, f'S = {_fmt_dim(span * 12)}',
                             _hs('span_ft', value=_fmt_dim_value('span_ft', span)))
    if profile == 'v':
        label(785, 655, f'S/4 Min\n{_fmt_dim(span * 3)}', 'span_ft')
        label(960, 420, 'SLOPE 6:1')
    elif profile == 'trapezoidal':
        label(667, 645, f'S/6 Min\n{_fmt_dim(span * 2)}', 'span_ft')
        label(905, 650, f'S/3\n{_fmt_dim(span * 4)}', 'span_ft')
        label(900, 430, 'SLOPE 4:1')
    elif profile == 'sloped':
        label(920, 660, 'SLOPE 48:1')


# ── D80 INVERT PROFILE from the sheet's ALTERNATIVE INVERTS (2026-11-14) ──────
# The D80 sheet draws the four inverts (flat, V, trapezoidal, sloped) as one
# box sketch with a different floor: barrel faces 45 pt apart, walls / slabs
# 6.56 pt, 0.7 pt soffit fillets, construction joints dashed under the
# soffit and 5.6 pt above the invert in the right wall, the invert bar with
# its hook drawn on the V and the trapezoid. The page rebuilds that sketch at
# the job's S and H (the floor's depth follows S, so the 6:1 / 4:1 / 48:1
# slopes stay true); the slab and wall thicknesses stay the sheet's
# schematic size and T1 / T2 / T3 print from the D80 table. Every value
# reads horizontally (Dane, 2026-11-10).

_INV_S_PT = 45.0 / 96.0       # the sketch's barrel is S = 8'-0"
_INV_T_PT = 6.56              # its wall / slab thickness, as drawn
_INV_FILLET = 0.7
_INV_JT = 5.62                # right-wall construction joint above the invert


def _inv_geometry(profile: str, span_ft: float, height_ft: float) -> dict:
    """Sheet-unit geometry of one invert sketch at the job's S and H:
    inside faces XL / XR, outer faces, top / soffit, the floor polyline
    (left face -> right face), the invert elevation (its low point) and the
    box bottom under it (sloped on the sloped invert)."""
    S = span_ft * 12.0 * _INV_S_PT
    H = height_ft * 12.0 * _INV_S_PT
    T = _INV_T_PT
    XL, XR = 0.0, S
    YT, YS = 0.0, T
    YE = YS + H                                   # invert elevation (low point)
    if profile == "v":
        d = (S / 2.0) / 6.0
        floor = [(XL, YE - d), (S / 2.0, YE), (XR, YE - d)]
        bottom = [(XL - T, YE + T), (XR + T, YE + T)]
        low = (S / 2.0, YE)
    elif profile == "trapezoidal":
        d = (S / 3.0) / 4.0
        floor = [(XL, YE - d), (S / 3.0, YE), (2 * S / 3.0, YE), (XR, YE - d)]
        bottom = [(XL - T, YE + T), (XR + T, YE + T)]
        low = (S / 3.0, YE)
    elif profile == "sloped":
        d = S / 48.0
        floor = [(XL, YE - d), (XR, YE)]
        bottom = [(XL - T, YE - d + T * 0.95), (XR + T, YE + T)]
        low = (XR, YE)
    else:
        floor = [(XL, YE), (XR, YE)]
        bottom = [(XL - T, YE + T), (XR + T, YE + T)]
        low = (S / 2.0, YE)
    return dict(S=S, H=H, T=T, XL=XL, XR=XR, XOL=XL - T, XOR=XR + T, YT=YT, YS=YS,
                YE=YE, floor=floor, bottom=bottom, low=low)


def _sect_box_culvert_invert() -> bytes | None:
    """D80 Invert Profile: the sheet's FLAT INVERT sketch (ALTERNATIVE
    INVERTS) at the job's S and H, with S, H, T1, T2 and T3."""
    from vistadetail.engine.rules.box_culvert_rules import _bc_lookup
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    # Owner, 2026-11-14: only the FLAT invert is live; the V / trapezoidal /
    # sloped sketches are not offered and the invert_profile input is gone
    # (_inv_geometry still knows the other three).
    profile = "flat"
    try:
        span = float(_LIVE_PARAMS.get("span_ft", 8))
        height = float(_LIVE_PARAMS.get("height_ft", 6))
        cover = int(float(_LIVE_PARAMS.get("max_earth_cover_ft", 10)))
    except (TypeError, ValueError):
        span, height, cover = 8.0, 6.0, 10
    row = _bc_lookup(int(span), height, cover, ReasoningLogger(sheet=None))
    g = _inv_geometry(profile, span, height)
    K = 10.0
    P = lambda x, y: (x * K, y * K)
    T, XL, XR, XOL, XOR, YT, YS, YE = (g[k] for k in ("T", "XL", "XR", "XOL", "XOR", "YT", "YS", "YE"))
    (bx0, by0), (bx1, by1) = g["bottom"]
    w = XOR - XOL; h = max(by0, by1) - YT
    fig, ax = _pl_setup((w + 80) * K, (h + 60) * K, f"{profile.upper()} INVERT — D80")
    ax.set_xlim((XOL - 52) * K, (XOR + 28) * K); ax.set_ylim((max(by0, by1) + 30) * K, (YT - 30) * K)
    fl = g["floor"]
    # concrete: the box, less the barrel above the floor
    _pl_fill(ax, [P(XOL, YT), P(XOR, YT), P(bx1, by1), P(bx0, by0)])
    barrel = [P(XL, YS + _INV_FILLET), P(XL + _INV_FILLET, YS), P(XR - _INV_FILLET, YS),
              P(XR, YS + _INV_FILLET)] + [P(*q) for q in reversed(fl)]
    _pl_fill(ax, barrel, color="white", z=1.5)
    # outline, as the sheet draws it
    _pl_ln(ax, [P(XOL, YT), P(XOR, YT)])
    _pl_ln(ax, [P(XOL, YT), P(bx0, by0)])
    _pl_ln(ax, [P(XOR, YT), P(bx1, by1)])
    _pl_ln(ax, [P(bx0, by0), P(bx1, by1)])
    _pl_ln(ax, [P(XL, YS + _INV_FILLET), P(XL + _INV_FILLET, YS), P(XR - _INV_FILLET, YS),
                P(XR, YS + _INV_FILLET)])
    _pl_ln(ax, [P(XL, YS + _INV_FILLET), P(*fl[0])])
    _pl_ln(ax, [P(XR, YS + _INV_FILLET), P(*fl[-1])])
    _pl_ln(ax, [P(*q) for q in fl])
    # construction joints: dashed under the soffit, in the right wall above the invert
    for xa, xb in ((XOL, XL), (XR, XOR)):
        _pl_ln(ax, [P(xa, YS + _INV_FILLET), P(xb, YS + _INV_FILLET)], _PL_MED, ls=_PL_DASH)
    _pl_ln(ax, [P(XR, fl[-1][1] - _INV_JT), P(XOR, fl[-1][1] - _INV_JT)], _PL_MED)
    if profile != "flat":
        _pl_ln(ax, [P(XOL, fl[0][1]), P(XL, fl[0][1])], _PL_MED)
    # the invert bar the sheet draws on the V and the trapezoid (hook at the
    # left wall, two bars lapping at the low point)
    if profile in ("v", "trapezoidal"):
        yb = YE + 1.69
        xm = g["low"][0]
        hook = [P(XL + 0.76, yb + 3.0), P(XL - 3.2, yb + 3.0), P(XL - 4.7, yb + 1.45), P(XL - 3.1, yb),
                P(xm - 1.4, yb)]
        for pts in (hook, [P(xm + 1.7, yb), P(XOR - 1.9, yb)]):
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=_REBAR, lw=1.7,
                    solid_capstyle="round", solid_joinstyle="round", zorder=5)
    ax.add_patch(plt.Circle(P(*g["low"]), 0.55 * K, fc="white", ec=_OUTLINE, lw=0.8, zorder=6))
    # -- dimensions (values horizontal) ------------------------------------------------
    FS = 10.5
    lab = dict(ha="right", va="center", fontsize=FS, color=_LABEL, zorder=6, path_effects=_pl_halo())
    xd = XOL - 8.0
    yb_low = by1 if profile == "sloped" else by0
    for y in (YT, YS):
        _pl_ext(ax, [P(xd - 1.6, y), P(XOL - 1.6, y)])
    # the invert elevation and the bottom under it, carried from the low point
    _pl_ext(ax, [P(xd - 1.6, YE), P((XOL if profile == "flat" else g["low"][0]) - 1.2, YE)])
    _pl_ext(ax, [P(xd - 1.6, yb_low), P((XOR - 2.0) if profile == "sloped" else (XOL - 1.6), yb_low)])
    ax.plot([P(xd, YT)[0]] * 2, [P(0, YT)[1], P(0, yb_low)[1]], color=_DIM, lw=_PL_THIN, zorder=2)
    for y, d_ in ((YT, "d"), (YS, "u"), (YS, "d"), (YE, "u"), (YE, "d"), (yb_low, "u")):
        _pl_tri(ax, P(xd, y), d_)
    ax.text(*P(xd - 1.5, (YT + YS) / 2), f"T1 = {_fmt_dim(row['T1'])}", **lab)
    hv = _fmt_dim_value("height_ft", height)
    art = _hot(ax, *P(xd - 1.5, (YS + YE) / 2), f"H = {_fmt_dim(height * 12)}",
               _hs("height_ft", label="Height", value=hv), fontweight="bold", **lab)
    art._cn_dimline = (P(xd, YS), P(xd, YE), height * 12.0, "y")
    ax.text(*P(xd - 1.5, (YE + yb_low) / 2), f"T3 = {_fmt_dim(row['T3'])}", **lab)
    # S across the top, between the inside faces
    ys_ = YT - 8.4
    for x in (XL, XR):
        _pl_ext(ax, [P(x, YS - 1.4), P(x, ys_ - 1.6)])
    sv = _fmt_dim_value("span_ft", span)
    _pl_dim_h(ax, XL * K, XR * K, ys_ * K, f"S = {_fmt_dim(span * 12)}",
              _hs("span_ft", label="Span", value=sv), fs=FS)
    # T2 under the left wall, value below its line
    yt2 = max(by0, by1) + 9.0
    for x in (XOL, XL):
        _pl_ext(ax, [P(x, by0 + 1.6), P(x, yt2 + 1.6)])
    _pl_dim_h(ax, XOL * K, XL * K, yt2 * K, "", outside=True)
    ax.text(*P((XOL + XL) / 2, yt2 + 4.6), f"T2 = {_fmt_dim(row['T2'])}",
            ha="center", va="center", fontsize=FS, color=_LABEL, zorder=6, path_effects=_pl_halo())
    # the profile's own slope and offsets, as the sheet writes them
    note = dict(ha="center", va="center", fontsize=9.5, color=_LABEL, zorder=6, path_effects=_pl_halo())
    if profile == "v":
        _pl_dim_h(ax, XL * K, (XL + g["S"] / 4.0) * K, (YE - 9.0) * K, "", fs=9)
        _hot(ax, *P(XL + g["S"] / 8.0, YE - 13.5), f"S/4 MIN {_fmt_dim(span * 3)}",
             _hs("span_ft", label="Span", value=sv), **note)
        ax.text(*P(XR - g["S"] / 4.0, YE - g["S"] / 12.0 - 10.0), "SLOPE 6:1", **note)
    elif profile == "trapezoidal":
        _pl_dim_h(ax, (g["S"] / 3.0) * K, (2 * g["S"] / 3.0) * K, (YE - 10.0) * K, "", fs=9)
        _hot(ax, *P(g["S"] / 2.0, YE - 14.0), f"S/3 {_fmt_dim(span * 4)}",
             _hs("span_ft", label="Span", value=sv), **note)
        _hot(ax, *P(g["S"] / 6.0, YE - 9.5), f"S/6 MIN\n{_fmt_dim(span * 2)}",
             _hs("span_ft", label="Span", value=sv), **note)
        ax.text(*P(5 * g["S"] / 6.0, YE - g["S"] / 12.0 - 10.0), "SLOPE 4:1", **note)
    elif profile == "sloped":
        ax.text(*P(g["S"] * 0.55, YE - 8.0), "SLOPE 48:1", **note)
    lx, ly = g["low"]
    if profile == "sloped":
        _pl_text(ax, *P(lx - 12.0, ly - 7.0), ["INVERT ELEV"], ha="right", fs=9)
        _pl_leader(ax, P(lx - 11.6, ly - 5.4), P(lx - 0.5, ly - 0.45))
    else:
        _pl_text(ax, *P(lx + 6.0, ly - 9.0), ["INVERT ELEV"], fs=9)
        _pl_leader(ax, P(lx + 5.6, ly - 7.4), P(lx + 0.45, ly - 0.5))
    return _to_png(fig)


def _sect_box_culvert_alternative_inverts() -> bytes | None:
    """One D80 reference sheet showing every available invert profile."""
    from pathlib import Path as _Path

    variants = (
        ("Flat", "flatinvertsingleboxculvert.png"),
        ("V", "Vinvertsingleboxculvert.png"),
        ("Trapezoidal", "trapezoidalinvertsingleboxculvert.png"),
        ("Sloped", "slopedinvertsingleboxculvert.png"),
    )
    base_dir = _Path(__file__).parent.parent / "static" / "diagrams"
    if any(not (base_dir / filename).exists() for _label, filename in variants):
        return None

    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    for ax, (label, filename) in zip(axes.flat, variants):
        ax.imshow(_load_base_image(base_dir / filename), aspect="auto")
        ax.set_title(f"{label.upper()} INVERT", fontsize=10,
                     color=_LABEL, fontweight="bold", pad=5)
        ax.axis("off")
        _annotate_box_invert(ax, label.lower())
    fig.suptitle("SINGLE BOX CULVERT (D80) — ALTERNATIVE INVERTS",
                 fontsize=13, color=_LABEL, fontweight="bold", y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.95), pad=0.4)
    return _to_png(fig)


# ── WINGWALL pages from the D84 / D85 / B3-1A sheets' own linework (2026-11-14) ──
# web/d84_d85_wingwall_trace.py replaces the traced wingwall PNGs (owner,
# 2026-11-14: "fully redraw them"). Each page replays one sheet view point for
# point: the heavy concrete outline, the lighter linework, hidden lines, the
# steel and its end-on bars. The sheet's dimensions are re-set on its own
# dimension lines; the job's H and L print where the sheet writes "H" / "L"
# (click to edit, no drag: these views are not drawn to the job's size).
# Feature names ride on straight leaders; bar notes do not (the tags name
# the bars, on the pages that carry them).

# Sheet symbols that are not the structure: section-cut flags and the BO-1
# bubble on the END ELEVATION (with the bubble's leader and a slope hatch),
# the "#4 [] @ 12" shape icon beside Section B-B. Boxes in sheet points.
_WW_DROP = {
    "ENDEL": ((233.0, 253.0, 168.0, 186.0), (266.0, 288.0, 169.0, 186.0),
              (320.0, 343.0, 147.0, 164.0), (165.0, 182.0, 142.0, 158.0),
              (184.0, 211.5, 146.0, 147.2), (336.0, 338.0, 168.0, 174.0)),
    "BB84": ((485.5, 487.0, 321.0, 331.5),),
    # B3-1A: the dashed "details elsewhere" circle at the top of wall, the
    # live-load surcharge line, the symbols table's bundle icon
    "B31A": ((109.0, 133.0, 90.0, 114.0), (125.0, 173.0, 90.5, 91.5),
             (191.0, 221.0, 180.0, 185.0)),
}
# the END ELEVATION's #4 Tot 2 at the footing is steel, drawn heavy on the sheet
_WW_TO_BARS = {"ENDEL": ((292.0, 310.5, 229.0, 230.2),)}


def _ww_trace(key: str) -> dict:
    from web import d84_d85_wingwall_trace as _tr
    return _ww_clean(key, getattr(_tr, key))


def _ww_clean(key: str, TR: dict) -> dict:
    """Drop what the sheet draws that is not the structure: the boxed
    symbols above, and every arrowhead / ground-hatch tick, which the sheet
    strokes as a cluster of tiny lines (two or more strokes under 3.5 pt
    touching each other). A lone short stroke is a real corner and stays."""
    def inside(p, boxes):
        return any(all(b[0] <= x <= b[1] and b[2] <= y <= b[3] for x, y in p) for b in boxes)

    drop, to_bars = _WW_DROP.get(key, ()), _WW_TO_BARS.get(key, ())
    out = {k: [p for p in TR[k] if not inside(p, drop)] for k in ("heavy", "lines", "hidden", "bars")}
    out["bars"] += [p for k in ("heavy", "lines") for p in out[k] if inside(p, to_bars)]
    for k in ("heavy", "lines"):
        out[k] = [p for p in out[k] if not inside(p, to_bars)]
    # tiny-stroke clusters
    small = []
    for k in ("heavy", "lines", "hidden"):
        for i, p in enumerate(out[k]):
            xs = [q[0] for q in p]; ys = [q[1] for q in p]
            if math.hypot(max(xs) - min(xs), max(ys) - min(ys)) < 3.5:
                small.append((k, i, (min(xs) - 0.4, max(xs) + 0.4, min(ys) - 0.4, max(ys) + 0.4)))
    parent = list(range(len(small)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for a in range(len(small)):
        for b in range(a + 1, len(small)):
            A, B = small[a][2], small[b][2]
            if A[0] <= B[1] and B[0] <= A[1] and A[2] <= B[3] and B[2] <= A[3]:
                parent[find(a)] = find(b)
    sizes = {}
    for a in range(len(small)):
        sizes[find(a)] = sizes.get(find(a), 0) + 1
    gone = {(small[a][0], small[a][1]) for a in range(len(small)) if sizes[find(a)] >= 2}
    for k in ("heavy", "lines", "hidden"):
        out[k] = [p for i, p in enumerate(out[k]) if (k, i) not in gone]
    out["dots"] = [d for d in TR["dots"] if not inside([(d[0], d[1])], drop)]
    return out


def _ww_sheet_png(key: str, title: str, *, dims=(), names=(), texts=(), zones=(),
                  pad=(30, 30, 26, 30)) -> bytes:
    """Replay one wingwall sheet view. ``dims``: ("h"|"v", a, b, at, text,
    spot, ext, kw) in sheet points; ``names``: (lines, text xy, leader start,
    leader tip, ha); ``texts``: (lines, xy, ha, fs); ``zones``: (name, kind,
    xy, approach, label_shift)."""
    TR = _ww_trace(key)
    K = 10.0
    P = lambda x, y: (x * K, y * K)
    pts = [q for k in ("lines", "heavy", "bars", "hidden") for p in TR[k] for q in p]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    fig, ax = _pl_setup((x1 - x0 + pad[0] + pad[1]) * K, (y1 - y0 + pad[2] + pad[3]) * K, title)
    ax.set_xlim((x0 - pad[0]) * K, (x1 + pad[1]) * K)
    ax.set_ylim((y1 + pad[3]) * K, (y0 - pad[2]) * K)
    for p in TR["heavy"]:
        _pl_ln(ax, [P(*q) for q in p], _PL_LW)
    for p in TR["lines"]:
        _pl_ln(ax, [P(*q) for q in p], _PL_MED)
    for p in TR["hidden"]:
        _pl_ln(ax, [P(*q) for q in p], _PL_HID, ls=_PL_DASH)
    for p in TR["bars"]:
        q = [P(*a) for a in p]
        ax.plot([a for a, _ in q], [b for _, b in q], color=_REBAR, lw=1.6,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    for x, y, r in TR["dots"]:      # end-on bars at the sheet's own size
        ax.add_patch(plt.Circle(P(x, y), max(r, 0.6) * K, fc=_REBAR, ec="none", zorder=6))
    for kind, a, b, at, txt, spot, ext, kw in dims:
        for e in ext:
            _pl_ext(ax, [P(*e[0]), P(*e[1])])
        if kind == "h":
            _junc_fixed(_pl_dim_h, ax, a * K, b * K, at * K, txt, spot=spot, **kw)
        else:
            _junc_fixed(_pl_dim_v, ax, at * K, a * K, b * K, txt, spot=spot, **kw)
    for lines_, txy, lstart, tip, ha in names:
        _pl_text(ax, *P(*txy), lines_, ha=ha, fs=9.5)
        if tip:
            _pl_leader(ax, P(*lstart), P(*tip))
    for lines_, txy, ha, fs in texts:
        _pl_text(ax, *P(*txy), lines_, ha=ha, fs=fs)
    for name, kind, xy, frm, shift in zones:
        zone(ax, name, *P(*xy), kind=kind, approach=frm, label_shift=shift)
    return _to_png(fig)


def _ww_e(*pairs):
    """Extension lines as ((x0, y0), (x1, y1)) pairs."""
    return tuple(pairs)


def _ww_h_ft() -> float | None:
    try:
        return float(_LIVE_PARAMS.get("wall_height_ft", 8.0))
    except (TypeError, ValueError):
        return None


def _ww_l_ft() -> float | None:
    try:
        return float(_LIVE_PARAMS.get("wall_length_ft", 12.0))
    except (TypeError, ValueError):
        return None


def _ww_type() -> str:
    return str(_LIVE_PARAMS.get("wingwall_type", "A")).upper()


def _ww_endel_png(kind: str) -> bytes:
    h = _ww_h_ft(); L = _ww_l_ft()
    hv = _fmt_dim_value("wall_height_ft", h) if h else "H"
    lv = _fmt_dim_value("wall_length_ft", L) if L else "L"
    dims = (
        ("v", 146.7, 223.9, 262.4, f"WINGWALL H = {_fmt_dim(h * 12)}" if h else 'WINGWALL "H"',
         _hs("wall_height_ft", label="Wall height", value=hv) if h else None,
         _ww_e(((275.5, 146.7), (260.8, 146.7)), ((285.5, 223.9), (260.8, 223.9))), dict(side=-1, fs=10.0)),
        ("h", 301.2, 392.6, 122.0, f"L = {_fmt_dim(L * 12)}" if L else '"L"',
         _hs("wall_length_ft", label="Wall length", value=lv) if L else None,
         _ww_e(((301.2, 120.5), (301.2, 136.9)), ((392.6, 120.5), (392.6, 136.9))), dict(fs=10.0)),
        ("h", 375.0, 392.6, 132.6, "3'-0\" MIN", None, _ww_e(((375.0, 131.1), (375.0, 144.3))), dict(fs=8.5)),
        ("v", 143.8, 146.7, 314.0, '6"', None,
         _ww_e(((306.1, 146.7), (315.6, 146.7)), ((306.1, 143.8), (315.6, 143.8))), dict(outside=True, side=1, fs=8.5)),
        ("v", 181.2, 194.2, 328.5, "2'-0\" MIN", None, (), dict(side=1, fs=8.5)),
        ("v", 204.6, 210.4, 279.4, "1'-0\"", None, (), dict(outside=True, side=-1, fs=8.5)),
        ("v", 201.5, 230.7, 382.9, "5'-0\" MAX", None,
         _ww_e(((375.5, 201.5), (384.4, 201.5)), ((336.7, 230.7), (384.4, 230.7))), dict(side=1, fs=8.5)),
        ("h", 301.2, 310.0, 238.8, "1'-6\"", None,
         _ww_e(((301.2, 233.1), (301.2, 240.4)), ((310.0, 232.0), (310.0, 240.4))), dict(outside=True, fs=8.5)),
    )
    names = ((["PARAPET"], (288.0, 110.0), (293.0, 116.5), (297.5, 138.3), "left"),
             (["FG"], (264.0, 121.5), (267.0, 127.5), (288.0, 145.0), "left"))
    texts = ((["TYPE A"], (190.0, 244.0), "center", 10.5), (["TYPE B"], (350.0, 244.0), "center", 10.5))
    return _ww_sheet_png("ENDEL", f"END ELEVATION — TYPE {kind} (D84)", dims=dims, names=names,
                         texts=texts, pad=(10, 14, 30, 22))


def _sect_d84_type_a() -> bytes | None:
    return _ww_endel_png("A") if _ww_type() == "A" else None


def _sect_d84_type_b() -> bytes | None:
    return _ww_endel_png("B") if _ww_type() == "B" else None


def _sect_d84_abc_reference() -> bytes | None:
    """D84 TYPICAL LAYOUT (elevation over plan), for the straight A/B/C types;
    D/E use their own live D85 detail."""
    if _ww_type() not in {"A", "B", "C"}:
        return None
    h = _ww_h_ft(); L = _ww_l_ft()
    lv = _fmt_dim_value("wall_length_ft", L) if L else "L"
    dims = (
        ("h", 642.2, 717.8, 165.4, f"LENGTH OF WINGWALL L = {_fmt_dim(L * 12)}" if L else 'LENGTH OF WINGWALL "L"',
         _hs("wall_length_ft", label="Wall length", value=lv) if L else None,
         _ww_e(((642.2, 163.8), (642.2, 191.1)), ((717.8, 163.8), (717.8, 172.2))), dict(fs=9.5)),
        ("v", 178.3, 193.5, 633.2, "1'-0\" MIN", None, _ww_e(((631.7, 193.5), (639.9, 193.5))), dict(side=-1, fs=8.5)),
        ("v", 196.8, 210.9, 633.2, f"H + 6\" MAX = {_fmt_dim(h * 12 + 6)}" if h else 'H + 6" MAX', None,
         _ww_e(((631.7, 196.8), (639.9, 196.8)), ((631.7, 210.9), (639.9, 210.9))), dict(side=-1, fs=8.5)),
    )
    names = ((["TOE OF", "SLOPE"], (644.4, 168.0), (647.0, 175.5), (643.4, 192.8), "left"),
             (["TOP OF", "WALL"], (670.9, 168.0), (674.0, 175.5), (676.0, 186.0), "left"),
             (["TOP OF", "FOOTING"], (721.0, 203.0), (720.6, 207.5), (717.9, 210.9), "left"),
             (["WALL LOL"], (606.0, 255.5), (626.0, 258.0), (641.6, 264.1), "left"),
             (["OPTIONAL", "FOOTING LINES"], (612.0, 232.0), (636.0, 239.0), (646.0, 249.0), "left"))
    texts = ((["ELEVATION"], (674.0, 225.0), "center", 10.5), (["PLAN"], (680.0, 278.5), "center", 10.5),
             (["F"], (649.1, 216.5), "center", 9.0), (["F"], (675.8, 217.3), "center", 9.0),
             (["F"], (700.8, 217.7), "center", 9.0),
             (["B"], (647.2, 253.4), "center", 9.0), (["B"], (680.7, 252.6), "center", 9.0),
             (["B"], (723.7, 251.9), "center", 9.0), (["C"], (647.2, 273.5), "center", 9.0),
             (["C"], (680.7, 264.4), "center", 9.0), (["C"], (723.7, 264.9), "center", 9.0))
    return _ww_sheet_png("LAYOUT", "TYPICAL LAYOUT — TYPES A, B AND C (D84)", dims=dims, names=names,
                         texts=texts, pad=(40, 26, 16, 14))


def _d84_cut_live() -> bool:
    return _ww_type() in {"A", "B", "C"}


def _sect_d84_aa() -> bytes | None:
    if not _d84_cut_live():
        return None
    dims = (
        ("h", 473.1, 491.0, 88.5, "1'-0\"", None,
         _ww_e(((473.1, 86.9), (473.1, 94.8)), ((491.0, 86.9), (491.0, 94.1))), dict(fs=9.0)),
        ("h", 473.1, 491.1, 132.1, "1'-0\"", None,
         _ww_e(((473.1, 130.5), (473.1, 141.0)), ((491.1, 130.5), (491.1, 141.0))), dict(fs=9.0)),
        ("v", 143.4, 161.4, 516.9, "1'-0\" MIN", None,
         _ww_e(((493.4, 143.4), (518.4, 143.4)), ((506.9, 161.4), (518.4, 161.4))), dict(side=1, fs=8.5)),
        ("v", 161.4, 197.4, 516.9, "3'-0\" MAX", None, _ww_e(((506.9, 197.4), (518.4, 197.4))), dict(side=1, fs=8.5)),
        ("h", 473.1, 504.5, 220.7, "1'-9\"", None,
         _ww_e(((473.1, 213.0), (473.1, 222.3)), ((504.5, 213.0), (504.5, 222.3))), dict(fs=9.0)),
    )
    names = ((["CONCRETE BARRIER", "(OPTIONAL, TYPE B CASE 1)"], (506.0, 100.0), (505.5, 103.2), (497.0, 106.0), "left"),
             (["FG"], (537.0, 149.0), (537.2, 152.0), (531.0, 161.0), "left"),
             (["WALL LOL"], (452.0, 80.0), (469.0, 82.5), (473.1, 92.0), "left"))
    return _ww_sheet_png("AA84", "SECTION A-A (D84)", dims=dims, names=names, pad=(22, 8, 16, 16))


def _sect_d84_bb() -> bytes | None:
    if not _d84_cut_live():
        return None
    dims = (("h", 509.5, 525.7, 343.4, "1'-0\"", None,
             _ww_e(((509.5, 335.3), (509.5, 344.9)), ((525.7, 335.3), (525.7, 344.9))), dict(fs=9.5)),)
    names = ((["RCB"], (488.0, 268.0), (493.0, 271.0), (500.0, 276.0), "left"),
             (["CUTOFF WALL"], (528.0, 338.0), None, None, "left"))
    return _ww_sheet_png("BB84", "SECTION B-B (D84)", dims=dims, names=names, pad=(10, 24, 12, 14))


def _sect_d84_cc() -> bytes | None:
    if not _d84_cut_live():
        return None
    dims = (
        ("h", 446.2, 464.1, 380.7, "1'-0\"", None,
         _ww_e(((446.2, 379.1), (446.2, 387.0)), ((464.1, 379.1), (464.1, 386.3))), dict(fs=9.0)),
        ("v", 435.6, 453.6, 490.0, "1'-0\" MIN", None,
         _ww_e(((466.5, 435.6), (491.6, 435.6)), ((477.5, 453.6), (491.6, 453.6))), dict(side=1, fs=8.5)),
    )
    names = ((["CONCRETE BARRIER", "(OPTIONAL)"], (476.0, 396.5), (475.5, 399.5), (468.0, 402.0), "left"),
             (["FG"], (506.0, 446.0), (506.0, 449.0), (499.0, 453.5), "left"),
             (["INSIDE FACE", "OF WINGWALL"], (475.0, 480.0), (474.5, 483.0), (467.0, 482.0), "left"))
    return _ww_sheet_png("CC84", "SECTION C-C (CASE 1) (D84)", dims=dims, names=names, pad=(10, 40, 14, 12))


def _ww_b31a_png() -> bytes:
    dims = (
        ("h", 118.1, 125.4, 87.9, "T", None, (), dict(outside=True, fs=9.5)),
        ("v", 105.4, 314.5, 74.4, "DESIGN H", None,
         _ww_e(((86.9, 105.4), (72.8, 105.4)), ((89.0, 314.5), (72.8, 314.5))), dict(side=-1, fs=9.5)),
        ("v", 98.6, 209.0, 89.0, "ZONE 1", None,
         _ww_e(((116.5, 98.6), (87.4, 98.6)), ((118.7, 209.0), (87.4, 209.0))), dict(side=-1, fs=9.5)),
        ("v", 209.0, 314.5, 89.0, "ZONE 2", None, (), dict(side=-1, fs=9.5)),
        ("h", 73.1, 118.1, 375.9, "C", None, (), dict(fs=9.5)),
        ("h", 118.2, 209.2, 375.9, "B", None, (), dict(fs=9.5)),
        ("h", 73.1, 209.2, 383.3, "W", None,
         _ww_e(((73.1, 352.9), (73.1, 384.9)), ((209.2, 361.4), (209.2, 385.6)), ((118.1, 369.4), (118.1, 378.1))), dict(fs=9.5)),
    )
    names = ((["LOL"], (102.0, 84.0), (110.0, 88.0), (118.1, 98.0), "left"),
             (["FG"], (54.0, 293.0), None, None, "left"),
             (["FG"], (188.0, 100.0), None, None, "left"),
             (["VERTICAL", "EXT FACE"], (93.0, 132.0), (110.0, 136.0), (118.0, 140.0), "left"),
             (["BATTERED", "BACK FACE"], (146.0, 154.0), (145.5, 157.0), (131.0, 160.0), "left"),
             (["R=9\""], (120.0, 324.5), None, None, "left"))
    return _ww_sheet_png("B31A", "STEM ZONES — TYPICAL SECTION (B3-1A)", dims=dims, names=names,
                         pad=(30, 14, 18, 46))


def _sect_b31a_reference() -> bytes | None:
    if str(_LIVE_PARAMS.get('wall_case', 'case_1')).lower() != 'case_1':
        return None
    return _ww_b31a_png()


def _sect_wingwall_b31a_reference() -> bytes | None:
    if (_ww_type() not in {'A', 'B', 'C'}
            or str(_LIVE_PARAMS.get('load_case', '1')) != '1'):
        return None
    return _ww_b31a_png()


# -- D85 Type D straight wingwall: Sections B-B and C-C ------------------------
# Replayed from D85 (2026-11-14), replacing the provisional vector redraws.
# The anchors keep the 2026-11-10 reading on the sheet's own bars: the
# parapet hoop on its top run, the 2-#5 additional bars over the #4 Tot 2 in
# the hoop's left column, the #5 Tot 6 a dot in the base (called plumb from
# below, clear of the dimension); on C-C a wingwall vertical end-on and a
# horizontal run, both in the wing clear of the box's extended bars.
def _d85_type_d() -> bool:
    return _ww_type() == "D"


def _sect_d85_bb() -> bytes | None:
    if not _d85_type_d():
        return None
    dims = (
        ("h", 661.73, 682.42, 228.0, "2'-0\"", None,
         _ww_e(((661.73, 223.5), (661.73, 229.6)), ((682.42, 223.5), (682.42, 229.6))), dict(fs=9.5)),
        ("v", 205.66, 212.73, 652.0, "T3", None,
         _ww_e(((650.5, 205.66), (666.5, 205.66)), ((650.5, 212.73), (661.0, 212.73))), dict(outside=True, side=-1, fs=9.0)),
        ("v", 212.73, 222.53, 652.0, '10" MIN', None, _ww_e(((650.5, 222.53), (661.0, 222.53))), dict(side=-1, fs=8.5)),
        ("v", 219.70, 222.53, 658.0, '3" CLR', None, _ww_e(((656.5, 219.70), (664.0, 219.70))), dict(outside=True, side=-1, fs=8.0)),
    )
    names = ((["RCB"], (700.0, 196.0), None, None, "left"),)
    zones = (("parapet", "hline", (671.6, 161.03), None, None),
             ("stem_top_upper", "dot", (669.28, 161.84), None, None),
             ("stem_top_lower", "dot", (669.28, 163.44), None, None),
             ("stem_base", "dot", (673.99, 218.82), "below", -22.0))
    return _ww_sheet_png("BB85", "SECTION B-B — TYPE D (D85)", dims=dims, names=names, zones=zones,
                         pad=(18, 12, 10, 16))


def _sect_d85_cc() -> bytes | None:
    if not _d85_type_d():
        return None
    h = _ww_h_ft()
    dims = (
        ("h", 642.2, 671.8, 297.1, "3'-6\" MIN", None,
         _ww_e(((642.2, 286.5), (642.2, 298.7)), ((671.8, 286.5), (671.8, 298.7))), dict(fs=9.0)),
        ("h", 700.8, 749.5, 263.9, f'1.5 "H" MAX = {_fmt_dim(h * 18)}' if h else '1.5 "H" MAX', None,
         _ww_e(((700.8, 262.3), (700.8, 274.0)), ((749.5, 261.2), (749.5, 274.0))), dict(fs=9.0)),
        ("h", 664.1, 667.5, 269.4, '3"', None, _ww_e(((664.1, 267.4), (664.1, 276.8))), dict(outside=True, fs=8.5)),
    )
    names = ((["R=6\""], (706.0, 294.0), (707.0, 296.5), (699.0, 284.6), "left"),
             (["BOX WALL"], (674.0, 247.5), None, None, "center"))
    zones = (("wall_vert_endon", "dot", (627.76, 283.41), None, None),
             ("wall_horiz_line", "hline", (631.0, 281.39), None, None))
    return _ww_sheet_png("CC85", "SECTION C-C — TYPE D (D85)", dims=dims, names=names, zones=zones,
                         pad=(8, 8, 14, 16))


def _plan_junc_cuts() -> bytes | None:
    """The PLAN with the section bubbles on it -- where each cut is taken.

    Carries no dimension of its own (the live plan is the 2D detail page); it
    is the key that makes the other pages readable as a set, which is exactly
    what a shop drawing needs in front of five sections.
    """
    return _plan_overlay_png(
        "plancutsjunctionstructure.png",
        "PLAN — SECTION CUTS (D91A)", [],
        padl=0.04, padr=0.04, fs_scale="auto",
        legend=["A-A along the main line", "B-B lateral collar",
                "C-C transverse", "D-D manhole seat", "E-E lateral opening"])


# One or more standard-plan SECTION pages per template, in gallery order.
_SECTION_VIEW_FN: dict[str, list] = {
    # The interactive 2D detail is a parameterized half-section. These restore
    # the full D80 section and the selected invert reference to the gallery.
    "Box Culvert": [("Complete Typical Section (D80)", _sect_box_culvert_typical),
                    ("Paving Notch Detail — Live Dimensions (D80)", _sect_box_culvert_notch),
                    ("Invert Profile (D80)", _sect_box_culvert_invert)],
    # The 2x2 "Alternative Inverts (D80)" sheet is parked, not deleted (Waldo,
    # 2026-11-07: the Invert Profile page already shows the job's own invert,
    # with S, T1, T2, H and T3). _sect_box_culvert_alternative_inverts stays
    # intact; putting it back is appending this entry to the list above:
    #   ("Alternative Inverts (D80)", _sect_box_culvert_alternative_inverts),
    "Retaining Wall Type 1": [("Stem Zones Reference (B3-1A)", _sect_b31a_reference)],
    "Double Box Culvert": [("Typical Section — Live Dimensions (D81)", _sect_double_box_overlay),
                           ("Complete Typical Section, 4–8 ft (D81)",
                            _sect_double_box_4_to_8)],
    # D84 sheets apply to the straight A/B/C types only. D/E retain their
    # dedicated live D85 diagram and isometric views.
    "Box Culvert Wingwall": [
        ("Stem Zones Reference (B3-1A)", _sect_wingwall_b31a_reference),
        ("D84 Wingwall Layout (Types A/B/C)", _sect_d84_abc_reference),
        ("Type A Elevation (D84)", _sect_d84_type_a),
        ("Type B Elevation (D84)", _sect_d84_type_b),
        ("Section A-A (D84)", _sect_d84_aa),
        ("Section B-B (D84)", _sect_d84_bb),
        ("Section C-C (D84)", _sect_d84_cc),
        # D85 Type D cuts (the live 2D detail is its Elevation); D only.
        ("Section B-B (D85)", _sect_d85_bb),
        ("Section C-C (D85)", _sect_d85_cc),
    ],
    # The no-pipe plan rides as a second page: D72B prints the stub, the
    # engine models none, and both are worth having in front of you.
    "G1 Inlet":          [("Standard Plan, No Pipe (D72B)", _plan_g1_nopipe),
                          ("Section A-A (D72B)", _sect_g1)],
    "G3 Inlet":          [("Standard Plan, No Pipe (D72B)", _plan_g3_nopipe),
                          ("Section B-B (D72B)", _sect_g3)],
    "G2 Inlet":          [("Section C-C (D72B)", _sect_g2_cc_sheet),
                          ("Section H-H (D72B)", _sect_hh_sheet)],
    "G4 Inlet":          [("Section C-C (D72B)", lambda: _sect_g2_cc_sheet(height_field="y_dim_ft")),
                          ("Section H-H (D72B)", _sect_hh_sheet)],
    "G5 Inlet":          [("Standard Plan, No Pipe (D72B)", _plan_g5_nopipe),
                          ("Section D-D (D72B)", _sect_g5)],
    "G6 Inlet":          [("Standard Plan, No Pipe (D72B)", _plan_g6_nopipe),
                          ("Section E-E (D72B)", _sect_g6)],
    "G2 Expanded Inlet": [("Section C-C (D72B)", _sect_g2_cc_sheet),
                            ("Section H-H (D72B)", _sect_hh_sheet),
                            ("Section G-G (D72B)", _sect_g_gg_sheet),
                            ("Section F-F (D72B)", _sect_g2_expanded_sheet)],
    # The grate-seat detail is shared across the GT types (one base, no
    # per-type geometry on it) — see the note in _sect_gt_aa.
    "GO Inlet":          [("Section A-A (D72E)", _sect_go_aa)],
    "OS Inlet":          [("Section A-A (D72A)", _sect_os_aa)],
    "OL Inlet":          [("Section D-D (D72A)", _sect_ol_dd),
                          ("Section B-B (D72A)", _sect_ol_bb),
                          ("Section F-F (D72A)", _sect_ol_ff)],
    # PROVISIONAL (2026-11-08): C-C (Z-bar per engine, DRAFT), F-F (the
    # shared extension cut) and G-G, in sheet order. E-E waits on the box-size
    # question (D72A says 4'-6" interior, the engine 3'-0").
    "GOL Inlet":         [("Section C-C (D72A)", _sect_gol_cc),
                          ("Section F-F (D72A)", _sect_gol_ff),
                          ("Section G-G (D72A)", _sect_gol_gg)],
    "GDO Inlet":         [("Section B-B (D72E)", _sect_gdo_bb)],
    "GT1 Inlet":         [("Section A-A (D72D)", _sect_gt_aa),
                          ("Section B-B (D72D)", _gt_section("GT1"))],
    "GT2 Inlet":         [("Section A-A (D72D)", _sect_gt_aa),
                          ("Section C-C (D72D)", _gt_section("GT2"))],
    "GT3 Inlet":         [("Section A-A (D72D)", _sect_gt_aa),
                          ("Section D-D (D72D)", _gt_section("GT3"))],
    "GT4 Inlet":         [("Section A-A (D72D)", _sect_gt_aa),
                          ("Section E-E (D72D)", _gt_section("GT4"))],
    # D91A prints these in sheet order, and the gallery follows it. Three of
    # the five are conditional and return None when the job does not have
    # them: the lateral collar (no side pipe), and the optional C-C (fill
    # over 10'-0"). The optional thickened collar rides alongside plain A-A
    # because Note 14 makes it the Contractor's choice, not the job's.
    # Sheet order, with the cut key first: five sections are only readable as
    # a set if you can see where each one is taken.
    "Junction Structure": [("Plan — Section Cuts (D91A)", _plan_junc_cuts),
                           ("Section A-A (D91A)", _sect_junc_aa),
                           ("Section A-A Collar (D91A)", _sect_junc_aa_collar),
                           ("Section B-B (D91A)", _sect_junc_bb),
                           ("Section C-C (D91A)", _sect_junc_cc),
                           ("Section C-C Optional (D91A)", _sect_junc_cc_optional),
                           ("Section D-D (D91A)", _sect_junc_dd),
                           ("Section E-E (D91A)", _sect_junc_ee)],
}


def _exp_top_page(fn, **kw):
    """Run a G2 Expanded Inlet page for the Top: Y stands in for Y Expanded."""
    def run():
        global _LIVE_PARAMS
        saved = _LIVE_PARAMS
        _LIVE_PARAMS = dict(saved, _yexp_field="y_dim_ft")
        try:
            return fn(**kw)
        finally:
            _LIVE_PARAMS = saved
    return run


def _sect_g2_top_cc(*, crop: bool = True) -> bytes | None:
    """C-C on a Top (G2 Inlet Top and G2 Expanded Inlet Top): the traced
    section is the whole box, so its height slot is always Total H, from the
    engine's g2exptop_box_height() -- on the Expanded Top the same H_box that
    picks the D72G Table C row; on both, the value the Top Slab Plan shows.

    The value is printed here (Waldo 2026-09-26), an exception to the
    letter-only rule for traced sections, because Total H drives the wall
    steel. Blank Total Height prints the label alone (no value) and the
    click-to-edit prefill stays blank, so nothing reads as user-entered."""
    from vistadetail.engine.rules.inlet_wall_rules import g2exptop_box_height
    h_box, entered = g2exptop_box_height(
        _LIVE_PARAMS.get("total_height_ft"),
        float(_LIVE_PARAMS.get("wall_height_ft") or 0.0))
    val = _fmt_dim_value("total_height_ft", h_box)
    return _sect_g2(height_field="total_height_ft", height_letter="Total H",
                    height_text=f"Total H\n{val}" if entered else "Total H",
                    height_prefill=val if entered else "",
                    # crop=False is the G2 Expanded Inlet Top: its C-C keeps the
                    # full section (owner, 2026-11-08: "G2 Inlet Top ONLY")
                    crop_below=_G2_TOP_CC_CROP if crop else None,
                    zone_overrides=_G2_TOP_CC_ZONES if crop else None)


# The G2 Inlet Top is the UPPER inlet: its C-C shows the top slab, grate and
# upper walls only (Waldo, 2026-11-07: "literally just put white on the
# bottom half"; 2026-11-08: crop it, with a proper section break). The cut
# sits just above the pipe opening (its outer ring tops out at y 0.641) and
# below the lowest wall dots kept (right 0.686, left 0.697). The floor and
# its 8" Max go with the lower half; Total H stays as a broken dimension and
# the T / interior / T chain is redrawn just under the break line.
_G2_TOP_CC_CROP = 0.665
# Three marks whose standard-C-C targets sit in the whited half, moved to the
# same bars higher up: 500 (horizontals below the top 2') to the lowest
# visible right-wall dot; 502 (inside verticals) and S500 (grate-side
# verticals) to their own lines above the white.
_G2_TOP_CC_ZONES = {
    # the #5 dot at y 0.686: the first small dot under the big #6 top-2'
    # dots (0.771, 0.728); the spec finder does not pick the small dots up,
    # so it is pinned on the ink at that dot's measured centre
    "wall_lower":      (("ink", 0.7246, 0.6855, 0.01),),
    "wall_bottom":     (("vline", 0.087, 0.740, 0.012),),
    "wall_grate_side": (("vline", 0.718, 0.750, 0.012),),
}


# The Top is the same box (Waldo 2026-09-25), so it shares the Expanded
# sections. Dane, 2026-11-10: H-H on both Tops, G-G on the Expanded Top only.
# F-F was dropped then ("no shop drawing") and put back 2026-11-30 (owner):
# the export prints every cut the standard plan marks (C, H, G, F).
_SECTION_VIEW_FN["G2 Expanded Inlet Top"] = [
    ("Section C-C (D72B)", _exp_top_page(_sect_g2_cc_sheet, top=True)),
    ("Section H-H (D72B)", _exp_top_page(_sect_hh_sheet)),
    ("Section G-G (D72B)", _exp_top_page(_sect_g_gg_sheet)),
    ("Section F-F (D72B)", _exp_top_page(_sect_g2_expanded_sheet)),
]

# G2 Inlet Top is the same box as G2 Inlet (Waldo 2026-09-28), so it gets the
# same two sections: C-C (height slot = Total H, as on the Expanded Top) and
# H-H. The plain Top has no Y Expanded, so no _exp_top_page wrapper.
# Dane, 2026-11-10: no G-G here (Expanded Top only) and no F-F page.
_SECTION_VIEW_FN["G2 Inlet Top"] = [
    ("Section C-C (D72B)", lambda: _sect_g2_cc_sheet(top=True, crop=True)),
    ("Section H-H (D72B)", _sect_hh_sheet),
]


def _top_interior(field: str = "int_width_ft") -> str:
    """The DRAFT tops' entered interior across the cut (int_width_ft unless
    the cut runs across the length, as the GOL C-C does)."""
    try:
        return _in8(float(_LIVE_PARAMS.get(field)) * 12.0)
    except (TypeError, ValueError):
        return ""


def _sect_os_top_aa() -> bytes | None:
    """OS Inlet Top: D72A Section A-A stopped at the top of the existing box."""
    try:
        t_in = float(_LIVE_PARAMS.get("wall_thick_in", 6.0))
        h_ft = float(_LIVE_PARAMS.get("wall_height_ft", 2.0))
    except (TypeError, ValueError):
        t_in, h_ft = 6.0, 2.0
    return _os_box_section_png(title="SECTION A-A — TYPE OS TOP (D72A)", t_in=t_in,
                               h_in=h_ft * 12.0, h_ft=h_ft, h_field="wall_height_ft",
                               top=True, interior=_top_interior() or "3'-0\"")


# The DRAFT tops (GDO / GO / OS Inlet Top, 2026-11-20): D72A / D72E draw no
# separate top -- the top is the upper band of the whole unit's section --
# so each top page is that section stopped at the top of the existing box.
# Same page, same tags (the band and below-top dots, the far-wall vertical
# line); no slab, no mat, no floor tags.
_SECTION_VIEW_FN["OS Inlet Top"] = [("Section A-A (D72A)", _sect_os_top_aa)]
_SECTION_VIEW_FN["GO Inlet Top"] = [
    ("Section A-A (D72E)", lambda: _sect_g_sheet("GO", top=True, h_field="wall_height_ft",
                                                 interior=_top_interior() or None))]
_SECTION_VIEW_FN["GDO Inlet Top"] = [
    ("Section B-B (D72E)", lambda: _sect_g_sheet("GDO", top=True, h_field="wall_height_ft",
                                                 interior=_top_interior() or None))]


def _sect_ol_top_dd() -> bytes | None:
    """OL Inlet Top: D72A Section D-D is the OS box, so the OS A-A drawer
    stopped at the top of the existing box, titled for the OL."""
    try:
        t_in = max(6.0, float(_LIVE_PARAMS.get("wall_thick_in", 6.0)))
        h_ft = float(_LIVE_PARAMS.get("wall_height_ft", 2.0))
    except (TypeError, ValueError):
        t_in, h_ft = 6.0, 2.0
    return _os_box_section_png(title="SECTION D-D — TYPE OL TOP (D72A)", t_in=t_in,
                               h_in=h_ft * 12.0, h_ft=h_ft, h_field="wall_height_ft",
                               top=True, interior=_top_interior() or "3'-0\"")


# The second batch of DRAFT tops (2026-11-20): G1/G3/G5/G6 (D72B), GT1-GT4
# (D72D), OL and GOL (D72A). Same rule: the sheets draw no separate top, so
# each top page is the whole unit's own section stopped at the top of the
# existing box. G6's E-E, like the whole unit's, is the sheet's 2'-0" cut;
# the entered width prints in the chain.
_SECTION_VIEW_FN["G1 Inlet Top"] = [
    ("Section A-A (D72B)", lambda: _sect_g1(top=True, h_field="wall_height_ft",
                                            interior=_top_interior() or None))]
for _g, _cut in (("G3", "B-B"), ("G5", "D-D"), ("G6", "E-E")):
    _SECTION_VIEW_FN[f"{_g} Inlet Top"] = [
        (f"Section {_cut} (D72B)",
         (lambda g=_g: _sect_g_sheet(g, top=True, h_field="wall_height_ft",
                                     interior=_top_interior() or None)))]
for _g in ("GT1", "GT2", "GT3", "GT4"):
    _SECTION_VIEW_FN[f"{_g} Inlet Top"] = [
        (f"Section {_GT_SECTION[_g]['cut']} (D72D)", _gt_top_section(_g))]
_SECTION_VIEW_FN["OL Inlet Top"] = [("Section D-D (D72A)", _sect_ol_top_dd)]
_SECTION_VIEW_FN["GOL Inlet Top"] = [("Section C-C (D72A)", lambda: _sect_gol_cc(top=True))]


def get_section_views_live(template_name: str,
                           params_dict: dict | None) -> list[tuple[str, bytes]]:
    """Standard-plan SECTION gallery pages (H lives here, not on the plan).
    Empty list for templates with no section base. Callers hold _DIAGRAM_LOCK."""
    global _LIVE_PARAMS
    entries = _SECTION_VIEW_FN.get(diagram_key(template_name, params_dict)) or []
    if not entries:
        return []
    saved = dict(_LIVE_PARAMS)
    _LIVE_PARAMS = dict(params_dict or {})
    out: list[tuple[str, bytes, list, dict]] = []
    try:
        for label, fn in entries:
            _HOTSPOTS.clear()
            _ZONES.clear()
            try:
                png = fn()
            except Exception:
                png = None          # one bad section never drops the others
            if png:
                out.append((label, png, list(_HOTSPOTS), dict(_ZONES)))
    finally:
        _HOTSPOTS.clear()
        _ZONES.clear()
        _LIVE_PARAMS = saved
    return out


_PLAN_VIEW_FN: dict[str, callable] = {
    "G1 Inlet":          _plan_g1,
    "G3 Inlet":          _plan_g3,
    "G5 Inlet":          _plan_g5,
    # owner 2026-11-25: the G5 Top shows the whole unit's D72B plan too
    "G5 Inlet Top":      lambda: _plan_g_sheet("G5", top=True),
    "G6 Inlet":          _plan_g6,
    # The G2 Standard Plan page (the traced D72B plan with the two grate
    # stubs) is parked, not deleted: it draws no reinforcement and reads as
    # a second, emptier plan next to the live 2D one. _plan_g2 and its zone
    # set stay intact; putting it back is this one line (Waldo, 2026-09-14).
    # "G2 Inlet":          _plan_g2,
    "G4 Inlet":          _plan_g4,
    "G2 Expanded Inlet": _plan_g2_expanded,
    "G2 Expanded Inlet Top": _exp_top_page(_plan_g2_expanded),
    "GO Inlet":          _plan_go,
    "OS Inlet":          _plan_os,
    "OL Inlet":          _plan_ol,
    "GOL Inlet":         _plan_gol,
    "GDO Inlet":         _plan_gdo,
    "GT1 Inlet":         _plan_gt1,
    "GT2 Inlet":         _plan_gt2,
    "GT3 Inlet":         _plan_gt3,
    "GT4 Inlet":         _plan_gt4,
    # The D89 TYPICAL SECTION is the same drawing for both headwall shapes --
    # only the plan differs -- so the straight one gets the page it was already
    # entitled to. It reads wall_height_ft and loading_case, which both
    # templates carry.
    "L Headwall":        _plan_l_headwall,
    "Straight Headwall": _plan_l_headwall,
}

# Gallery label for the extra standard-plan view, by template.
PLAN_VIEW_LABEL = "Standard Plan (D72B)"
_PLAN_VIEW_LABEL: dict[str, str] = {
    "L Headwall":        "Typical Section (D89)",
    "Straight Headwall": "Typical Section (D89)",
    "GO Inlet":   "Standard Plan (D72E)",
    "GDO Inlet":  "Standard Plan (D72E)",
    "OS Inlet":   "Standard Plan (D72A)",
    "OL Inlet":   "Standard Plan (D72A)",
    "GOL Inlet":  "Standard Plan (D72A)",
    "GT1 Inlet":  "Standard Plan (D72D)",
    "GT2 Inlet":  "Standard Plan (D72D)",
    "GT3 Inlet":  "Standard Plan (D72D)",
    "GT4 Inlet":  "Standard Plan (D72D)",
}


def get_plan_view_label(template_name: str, params_dict: dict | None = None) -> str:
    """Gallery page name for this template's extra standard-plan view."""
    return _PLAN_VIEW_LABEL.get(diagram_key(template_name, params_dict),
                                PLAN_VIEW_LABEL)


def get_gallery_2d_label(template_name: str, params_dict: dict | None = None) -> str:
    """Gallery page name for the live 2D diagram (view 1)."""
    return GALLERY_2D_LABEL.get(diagram_key(template_name, params_dict), "2D Detail")


def get_plan_view_live(template_name: str, params_dict: dict | None) -> bytes | None:
    """Extra standard-plan gallery view: the real Caltrans drawing with live
    dimension values painted into its (blank) dimension slots.
    Returns None for templates without a plan base. Same threading caveats as
    get_diagram_live (callers hold _DIAGRAM_LOCK)."""
    global _LIVE_PARAMS
    fn = _PLAN_VIEW_FN.get(diagram_key(template_name, params_dict))
    if not fn:
        return None
    saved = dict(_LIVE_PARAMS)
    _LIVE_PARAMS = dict(params_dict or {})
    _HOTSPOTS.clear()
    _ZONES.clear()
    try:
        return fn()
    except Exception:
        _HOTSPOTS.clear()
        return None   # extra view failure is always non-fatal
    finally:
        _LIVE_PARAMS = saved


def take_hotspots() -> list[dict]:
    """Hotspots recorded by the most recent plan render. Call immediately after
    get_plan_view_live, while still holding _DIAGRAM_LOCK."""
    return list(_HOTSPOTS)


# ==============================================================================
# Registry
# ==============================================================================

_DIAGRAM_FN: dict[str, callable] = {
    "G1 Inlet":                _diag_g1_inlet,
    "G2 Inlet":                _diag_g2_inlet,
    "G3 Inlet":                _diag_g3_inlet,
    "G4 Inlet":                _diag_g4_inlet,
    "G5 Inlet":                _diag_g5_inlet,
    "G6 Inlet":                _diag_g6_inlet,
    "GT1 Inlet":               _diag_gt1_inlet,
    "GT2 Inlet":               _diag_gt2_inlet,
    "G2 Expanded Inlet":       _diag_expanded_inlet,
    "G2 Inlet Top":            _diag_inlet_top,
    "G2 Expanded Inlet Top":   _diag_expanded_inlet_top,
    "Straight Headwall":       _diag_headwall,
    "L Headwall":              _diag_l_headwall,
    "Box Culvert":             _diag_box_culvert,
    "Double Box Culvert":      _diag_double_box_culvert,
    "Retaining Wall Type 1":   _diag_caltrans_retaining_wall,
    "Flat Slab":               _diag_flat_slab,
    "Circular Cage":           _diag_circular_cage,
    "Rectangular Cage":        _diag_rect_cage,
    "Concrete Pipe Collar":    _diag_collar,
    "Rectangular Concrete Collar (Draft)": _diag_rect_collar,
    "Slab on Grade":           lambda: _diag_rect_plan_with_T("SLAB ON GRADE -- PLAN VIEW"),
    "Pipe Encasement":         _diag_pipe_encasement,
    "Junction Structure":      _diag_junction,
    "Box Culvert Wingwall":    _diag_wingwall,
}


def get_diagram(template_name: str) -> bytes | None:
    """Return PNG bytes for the given template, or None if not found."""
    global _DIM_VALUES, _LIVE_PARAMS
    fn = _DIAGRAM_FN.get(template_name)
    if not fn:
        return None
    # Snapshot/restore so any table-derived values a diagram injects into
    # _DIM_VALUES never leak into the next diagram's labels.
    saved_d, saved_p = dict(_DIM_VALUES), dict(_LIVE_PARAMS)
    _ZONES.clear()
    try:
        return fn()
    finally:
        _DIM_VALUES, _LIVE_PARAMS = saved_d, saved_p


# -- Field-to-label mappings for live annotation -------------------------------
# Maps template_name → {field_name: exact label string used in diagram helpers}
_FIELD_LABELS: dict[str, dict[str, str]] = {
    "G1 Inlet":              {"x_dim_ft": "X", "wall_thick_in": "T",
                              "_inside_x_ft": "Inside X"},
    "G2 Inlet":              {"x_dim_ft": "X", "wall_thick_in": "T", "_y_ext_ft": "Y"},
    "G3 Inlet":              {"x_dim_ft": "L1"},
    "G4 Inlet":              {"x_dim_ft": "L1"},
    "G5 Inlet":              {"x_dim_ft": "L1"},
    "G6 Inlet":              {"x_dim_ft": "L1"},
    "GT1 Inlet":             {"wall_thick_in": "T"},
    "GT2 Inlet":             {"wall_thick_in": "T"},
    "G2 Expanded Inlet":     {"x_dim_ft": "X", "y_dim_ft": "Y",
                              "y_expanded_ft": "Y_exp", "wall_thick_in": "T",
                              "_inside_x_ft": "Inside X", "_inside_y_ft": "Inside Y"},
    "G2 Inlet Top":          {"x_dim_ft": "X", "y_dim_ft": "Y",
                              "wall_thick_in": "T", "wall_height_ft": "H"},
    "G2 Expanded Inlet Top": {"x_dim_ft": "X", "y_dim_ft": "Y",
                              "wall_thick_in": "T", "wall_height_ft": "H",
                              "total_height_ft": "Total H"},
    "Straight Headwall":     {"wall_width_ft": "L", "wall_height_ft": "H", "h1_ft": "H1"},
    "Box Culvert":           {"span_ft": "S", "height_ft": "H",
                              "barrel_length_ft": "L",
                              "notch_ends": "notch_ends",
                              "notch_depth_in": "notch_depth_in"},
    "Retaining Wall Type 1": {"design_h_ft": "H\n(design)"},
    "Flat Slab":             {"slab_length_ft": "L", "slab_width_ft": "W",
                              "slab_thickness_in": "T"},
    "Circular Cage":         {"hole_diameter_ft": "Hole Dia",
                              "cage_depth_ft": "Depth"},
    "Concrete Pipe Collar":  {"collar_length_ft": "L", "collar_width_ft": "W"},
    "Slab on Grade":         {"slab_length_ft": "L", "slab_width_ft": "W",
                              "slab_thickness_in": "T"},
    "Pipe Encasement":       {"encasement_width_in": "W",
                              "encasement_height_in": "H",
                              "encasement_length_ft": "L"},
    "Junction Structure":    {"span_ft": "Span", "length_ft": "Length", "hb_ft": "HB",
                              "d1_in": "D1", "d2_in": "D2"},
    "Box Culvert Wingwall":  {"wall_length_ft": "LOL", "wall_height_ft": "H"},
}


# ── Merged "G Inlet" family routing ──────────────────────────────────────────
# G1/G3/G4/G5/G6 are one template now ("G Inlet" with an `inlet_type` input),
# but every registry in this module is still keyed by the per-type drawing —
# which is the point: each type keeps its own diagram. Resolve the registry key
# from the picked type. Renderers themselves are untouched.
_G_INLET_DIAGRAM_KEY: dict[str, str] = {
    "G1": "G1 Inlet",
    "G3": "G3 Inlet",
    "G4": "G4 Inlet",
    "G5": "G5 Inlet",
    "G6": "G6 Inlet",
}


def diagram_key(template_name: str, params_dict: dict | None = None) -> str:
    """The per-type drawing key for a template + its inputs."""
    if template_name != "G Inlet":
        return template_name
    picked = str((params_dict or {}).get("inlet_type") or "G1").strip().upper()
    return _G_INLET_DIAGRAM_KEY.get(picked, "G1 Inlet")


def get_diagram_live(template_name: str, params_dict: dict | None) -> bytes | None:
    """
    Return PNG bytes with dimension labels annotated with actual input values.

    Uses the module-level _DIM_VALUES context so all _dim_h / _dim_v / _callout
    calls inside the diagram function automatically pick up the values.
    Thread safety: none — api/main.py serializes callers via _DIAGRAM_LOCK.
    """
    global _DIM_VALUES, _LIVE_PARAMS
    # This view records hotspots too (cage ring zones, G-inlet dimensions), so
    # it owns the same clear the plan view does. take_hotspots() only copies;
    # without this the list carries over from whatever rendered last.
    _HOTSPOTS.clear()
    _PENDING_TAGS.clear()
    if not params_dict:
        return get_diagram(template_name)

    template_name = diagram_key(template_name, params_dict)
    field_map = _FIELD_LABELS.get(template_name, {})
    dim_vals: dict[str, str] = {}
    for field_name, label in field_map.items():
        val = params_dict.get(field_name)
        if val is not None:
            try:
                dim_vals[label] = _fmt_dim_value(field_name, float(val))
            except (ValueError, TypeError):
                pass


    _DIM_VALUES  = dim_vals
    _LIVE_PARAMS = dict(params_dict)
    _ZONES.clear()
    try:
        fn = _DIAGRAM_FN.get(template_name)
        return fn() if fn else None
    except Exception:
        return None   # diagram failure is always non-fatal
    finally:
        _DIM_VALUES  = {}
        _LIVE_PARAMS = {}


# Friendly label for the live 2D diagram (view 1 of the gallery) per template;
# the desktop app pairs this with the live isometric view from iso_dispatch.
GALLERY_2D_LABEL: dict[str, str] = {
    "Box Culvert Wingwall": "Typical Section",
    "Box Culvert":        "Typical Section",
    "Double Box Culvert": "Typical Section",
    "Junction Structure": "Plan & Section",
    "L Headwall":         "Plan & Section",
    "Straight Headwall":  "Elevation & Section",
    "G2 Inlet":              "Plan & Section",
    "Flat Slab":             "Plan & Section",
    "Circular Cage":         "Elevation & Plan",
    "Rectangular Cage":      "Elevation & Section",
    "G2 Inlet Top":          "Top Slab Plan",
    "G2 Expanded Inlet":     "Plan & Section",
    "G2 Expanded Inlet Top": "Top Slab Plan",
}
