"""
A small deterministic SVG emitter plus the handful of drafting objects this
drawing needs. No dependencies.

Coordinates
    WORLD   inches, x right, z up, origin at the bottom-left of the structure
    PAPER   millimetres, x right, y DOWN (SVG's own sense)

The flip happens once, in View.p(), and nowhere else.

The sheet is a FIXED size. The structure is fitted to a snapped engineering
scale and centred in the drawing region, so a 5'-0" wall and a 24'-0" wall come
back on the same sheet with the same margins, the same tag columns and the same
title block. Only the scale label changes.

Determinism: every number goes through _n(), which formats to 3 decimals and
strips trailing zeros, so the same scene always emits the same bytes.
"""
from __future__ import annotations

import math
from xml.sax.saxutils import escape

from . import style as S


def _n(v: float) -> str:
    """Fixed 3-decimal formatting, trailing zeros stripped. -0 never appears."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0", "-") else s


class View:
    """World (inches, y up) -> paper (mm, y down), centred in a fixed region."""

    def __init__(self, x0_in, z0_in, x1_in, z1_in):
        self.x0, self.z0, self.x1, self.z1 = x0_in, z0_in, x1_in, z1_in
        w_in, h_in = x1_in - x0_in, z1_in - z0_in
        self.k, self.scale_label = S.pick_scale(w_in, h_in, S.REGION_W, S.REGION_H)
        self.draw_w = w_in * self.k
        self.draw_h = h_in * self.k
        # Centred in the region. Not stretched: the scale is the truth, and the
        # leftover space is margin.
        self.ox = S.REGION_X + (S.REGION_W - self.draw_w) / 2.0
        self.oy = S.REGION_Y + (S.REGION_H - self.draw_h) / 2.0
        self.width = S.SHEET_W
        self.height = S.SHEET_H

    def p(self, x_in: float, z_in: float) -> tuple[float, float]:
        """One world point to paper mm. The only place y is flipped."""
        return (self.ox + (x_in - self.x0) * self.k,
                self.oy + (self.z1 - z_in) * self.k)

    def d(self, inches: float) -> float:
        """A world LENGTH to paper mm (scales)."""
        return inches * self.k

    @property
    def left(self) -> float:
        return self.ox

    @property
    def right(self) -> float:
        return self.ox + self.draw_w

    @property
    def top(self) -> float:
        return self.oy

    @property
    def bottom(self) -> float:
        return self.oy + self.draw_h


class Canvas:
    """Collects SVG elements in layer order and serialises them."""

    LAYERS = ("sheet", "hatch", "concrete", "rebar", "dim", "leader", "text",
              "debug")

    def __init__(self, view: View):
        self.v = view
        self._layers = {name: [] for name in self.LAYERS}

    def add(self, layer: str, markup: str) -> None:
        self._layers[layer].append(markup)

    # ── raw primitives (paper mm) ──────────────────────────────────────────
    def path(self, layer, d, cls, *, eid=None, title=None):
        ident = f' id="{escape(eid)}"' if eid else ""
        tag = f'<path{ident} class="{cls}" d="{d}"'
        if title:
            self.add(layer, f'{tag}><title>{escape(title)}</title></path>')
        else:
            self.add(layer, f"{tag}/>")

    def polyline(self, layer, pts, cls, *, eid=None, title=None, close=False):
        d = "M " + " L ".join(f"{_n(x)} {_n(y)}" for x, y in pts) + \
            (" Z" if close else "")
        self.path(layer, d, cls, eid=eid, title=title)

    def rect(self, layer, x, y, w, h, cls, *, eid=None):
        ident = f' id="{escape(eid)}"' if eid else ""
        self.add(layer, f'<rect{ident} class="{cls}" x="{_n(x)}" y="{_n(y)}" '
                        f'width="{_n(w)}" height="{_n(h)}"/>')

    def circle(self, layer, cx, cy, r, cls, *, eid=None, title=None):
        ident = f' id="{escape(eid)}"' if eid else ""
        tag = f'<circle{ident} class="{cls}" cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}"'
        if title:
            self.add(layer, f'{tag}><title>{escape(title)}</title></circle>')
        else:
            self.add(layer, f"{tag}/>")

    def text(self, layer, x, y, s, cls, *, anchor="middle", rot=None, eid=None):
        ident = f' id="{escape(eid)}"' if eid else ""
        tr = f' transform="rotate({_n(rot)} {_n(x)} {_n(y)})"' if rot else ""
        self.add(layer,
                 f'<text{ident} class="{cls}" x="{_n(x)}" y="{_n(y)}" '
                 f'text-anchor="{anchor}"{tr}>{escape(s)}</text>')

    # ── drafting objects ──────────────────────────────────────────────────
    def arrowhead(self, layer, tip, frm, *, cls="arrow"):
        """Filled triangle whose point is at `tip`, aligned along tip<-frm."""
        ang = math.atan2(tip[1] - frm[1], tip[0] - frm[0])
        bx = tip[0] - S.ARROW_LEN * math.cos(ang)
        by = tip[1] - S.ARROW_LEN * math.sin(ang)
        px, py = -math.sin(ang) * S.ARROW_HALF, math.cos(ang) * S.ARROW_HALF
        self.polyline(layer, [tip, (bx + px, by + py), (bx - px, by - py)],
                      cls, close=True)

    def bar_dot(self, cx, cy, *, eid=None, title=None):
        """A bar seen end-on, at its TRUE position.

        The radius is a paper-space drafting size (a true-diameter dot is
        invisible at any real scale), but the centre is never nudged. The white
        halo makes the dot occlude the bar behind it, which is what keeps a
        horizontal tied 1/2" inboard of a vertical readable without moving
        either of them.
        """
        self.circle("rebar", cx, cy, S.DOT_R, "bardot", eid=eid, title=title)

    def _ext(self, a, b):
        self.polyline("dim", [a, b], "dim")

    def dim_h(self, view, x_a_in, x_b_in, z_ref_in, y_mm, label, *, eid=None,
              z_ref_b_in=None):
        """Horizontal dimension at paper height y_mm.

        Extension lines rise back to the real geometry: z_ref_in for the left
        end, z_ref_b_in for the right when the ends leave different faces.
        """
        ax, ay = view.p(x_a_in, z_ref_in)
        bx, by = view.p(x_b_in, z_ref_in if z_ref_b_in is None else z_ref_b_in)
        for px, near in ((ax, ay), (bx, by)):
            sgn = 1.0 if y_mm > near else -1.0
            self._ext((px, near + sgn * S.EXT_GAP),
                      (px, y_mm + sgn * S.EXT_OVER))
        self.polyline("dim", [(ax, y_mm), (bx, y_mm)], "dim", eid=eid)
        self.arrowhead("dim", (ax, y_mm), (bx, y_mm))
        self.arrowhead("dim", (bx, y_mm), (ax, y_mm))
        self.text("text", (ax + bx) / 2, y_mm - S.DIM_TEXT_GAP, label, "dimtext")

    def dim_v(self, view, z_a_in, z_b_in, x_ref_in, x_mm, label, *, side="left",
              eid=None, x_ref_b_in=None, tight_text="above", label_frac=0.5):
        """Vertical dimension on paper column x_mm.

        A span shorter than TIGHT_ARROW gets its arrows OUTSIDE, pointing in,
        and its text set beside rather than along the line. That is how a sheet
        dimensions a 3" cover without the arrowheads eating the dimension.
        """
        ax, ay = view.p(x_ref_in, z_a_in)
        bx, by = view.p(x_ref_in if x_ref_b_in is None else x_ref_b_in, z_b_in)
        for rx, py in ((ax, ay), (bx, by)):
            sgn = 1.0 if x_mm > rx else -1.0
            self._ext((rx + sgn * S.EXT_GAP, py), (x_mm + sgn * S.EXT_OVER, py))

        tight = abs(ay - by) < S.TIGHT_ARROW
        if tight:
            lo, hi = min(ay, by), max(ay, by)
            self.polyline("dim", [(x_mm, lo - S.ARROW_LEN * 1.6),
                                  (x_mm, hi + S.ARROW_LEN * 1.6)], "dim", eid=eid)
            self.arrowhead("dim", (x_mm, lo), (x_mm, lo - S.ARROW_LEN))
            self.arrowhead("dim", (x_mm, hi), (x_mm, hi + S.ARROW_LEN))
            # Text goes past the outside arrow, horizontal and centred on the
            # line. Setting it beside a tight dimension pushes it into whatever
            # lane is outboard, which here is the F dimension; putting it BELOW
            # keeps it out of the lane the footing leaders sweep through.
            ty = (lo - S.ARROW_LEN * 1.6 - 1.2) if tight_text == "above" \
                else (hi + S.ARROW_LEN * 1.6 + 2.6)
            self.text("text", x_mm, ty, label, "dimtext")
            return

        self.polyline("dim", [(x_mm, ay), (x_mm, by)], "dim", eid=eid)
        self.arrowhead("dim", (x_mm, ay), (x_mm, by))
        self.arrowhead("dim", (x_mm, by), (x_mm, ay))
        tx = x_mm - S.DIM_TEXT_GAP if side == "left" else x_mm + S.DIM_TEXT_GAP
        # label_frac slides the text ALONG its own dimension line. Two stacked
        # lanes whose spans nearly coincide otherwise put their labels at the
        # same height, 8 mm apart, and the pair reads as one block.
        ty = ay + (by - ay) * label_frac
        self.text("text", tx, ty, label, "dimtext", rot=-90)

    def leader(self, anchor_mm, tag_x_mm, tag_y_mm, label, *, side="left",
               eid=None):
        """Bar mark: text on a short horizontal shoulder, then an angled run,
        then an arrowhead exactly on the anchor."""
        ax, ay = anchor_mm
        knee_x = tag_x_mm + (S.LEADER_STUB if side == "left" else -S.LEADER_STUB)
        self.polyline("leader", [(tag_x_mm, tag_y_mm), (knee_x, tag_y_mm),
                                 (ax, ay)], "leader", eid=eid)
        self.arrowhead("leader", (ax, ay), (knee_x, tag_y_mm))
        self.text("text", tag_x_mm, tag_y_mm - 1.0, label, "marktext",
                  anchor="end" if side == "left" else "start")

    def ground(self, view, x_from_in, z_in, x_to_mm):
        """Ground line with a restrained band of hatching under it.

        Backfill is indicated, not filled in: a line for the surface and about
        4 mm of ticks beneath it, which is the drafting convention and is what
        stops the old free-floating hatch from reading as noise.
        """
        gx, gy = view.p(x_from_in, z_in)
        self.polyline("hatch", [(gx, gy), (x_to_mm, gy)], "ground")
        x = gx + S.HATCH_PITCH * 0.5
        while x < x_to_mm:
            self.polyline("hatch", [(x, gy), (x - S.HATCH_BAND * 0.62,
                                              gy + S.HATCH_BAND)], "hatch")
            x += S.HATCH_PITCH

    def sheet_frame(self, title: str, subtitle: str, right: str):
        """Border and title block. Fixed on every sheet."""
        v = self.v
        b = S.BORDER
        self.rect("sheet", b, b, v.width - 2 * b, v.height - 2 * b, "border")
        ty = v.height - b - S.TITLE_H
        self.polyline("sheet", [(b, ty), (v.width - b, ty)], "border")
        x1 = v.width - b - 74.0
        self.polyline("sheet", [(x1, ty), (x1, v.height - b)], "border")
        self.text("text", b + 6.0, ty + 7.0, title, "title", anchor="start")
        self.text("text", b + 6.0, ty + 12.4, subtitle, "sub", anchor="start")
        self.text("text", x1 + 5.0, ty + 7.0, right, "sub", anchor="start")
        self.text("text", x1 + 5.0, ty + 12.4,
                  "CNSTRUCT  ·  experimental SVG renderer", "note",
                  anchor="start")

    # ── output ────────────────────────────────────────────────────────────
    def _css(self) -> str:
        return f"""
    text {{ font-family: {S.FONT}; fill: {S.INK}; }}
    .conc     {{ fill: none; stroke: {S.INK}; stroke-width: {S.W_CONCRETE};
                 stroke-linejoin: miter; }}
    .conc2    {{ fill: none; stroke: {S.INK}; stroke-width: {S.W_CONCRETE_2}; }}
    .constr   {{ fill: none; stroke: #6a6a6a; stroke-width: {S.W_CONSTR};
                 stroke-dasharray: 4 1.6 0.6 1.6; }}
    .hidden   {{ fill: none; stroke: {S.INK}; stroke-width: {S.W_CONCRETE_2};
                 stroke-dasharray: 3 1.8; }}
    .bundle   {{ fill: none; stroke: {S.REBAR}; stroke-width: {S.W_REBAR}; }}
    .rebaradd {{ fill: none; stroke: {S.REBAR}; stroke-width: {S.W_REBAR_ADD};
                 stroke-linecap: round; }}
    .aamark   {{ fill: #ffffff; stroke: {S.INK}; stroke-width: {S.W_CONCRETE_2}; }}
    .aaflag   {{ fill: {S.INK}; stroke: none; }}
    .aastem   {{ fill: none; stroke: {S.INK}; stroke-width: {S.W_CONCRETE_2}; }}
    .aatext   {{ font-size: {S.T_MARK}px; font-weight: 700; }}
    .rebar    {{ fill: none; stroke: {S.REBAR}; stroke-width: {S.W_REBAR};
                 stroke-linecap: round; stroke-linejoin: round; }}
    .bardot   {{ fill: {S.REBAR}; stroke: #ffffff; stroke-width: {S.DOT_HALO};
                 paint-order: stroke fill; }}
    .dim      {{ fill: none; stroke: {S.DIM_INK}; stroke-width: {S.W_DIM}; }}
    .leader   {{ fill: none; stroke: {S.DIM_INK}; stroke-width: {S.W_LEADER};
                 stroke-linejoin: round; }}
    .arrow    {{ fill: {S.DIM_INK}; stroke: none; }}
    .hatch    {{ fill: none; stroke: {S.HATCH}; stroke-width: {S.W_HATCH}; }}
    .ground   {{ fill: none; stroke: {S.HATCH}; stroke-width: {S.W_CONCRETE_2}; }}
    .border   {{ fill: none; stroke: {S.RULE}; stroke-width: {S.W_BORDER}; }}
    .dimtext  {{ font-size: {S.T_DIM}px; }}
    .marktext {{ font-size: {S.T_MARK}px; font-weight: 600; }}
    .note     {{ font-size: {S.T_NOTE}px; fill: #444; }}
    .title    {{ font-size: {S.T_TITLE}px; font-weight: 700;
                 letter-spacing: 0.5px; }}
    .sub      {{ font-size: {S.T_SUB}px; fill: #444; }}
    .dbg      {{ fill: none; stroke: {S.DEBUG}; stroke-width: 0.18; }}
    .dbgtext  {{ font-size: 1.7px; fill: {S.DEBUG}; font-weight: 600; }}
"""

    def to_svg(self) -> str:
        v = self.v
        out = [
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{_n(v.width)}mm" height="{_n(v.height)}mm" '
            f'viewBox="0 0 {_n(v.width)} {_n(v.height)}">',
            f"<style>{self._css()}</style>",
            f'<rect x="0" y="0" width="{_n(v.width)}" height="{_n(v.height)}" '
            f'fill="#ffffff"/>',
        ]
        for name in self.LAYERS:
            items = self._layers[name]
            if not items:
                continue
            out.append(f'<g id="layer-{name}">')
            out.extend(items)
            out.append("</g>")
        out.append("</svg>")
        return "\n".join(out) + "\n"
