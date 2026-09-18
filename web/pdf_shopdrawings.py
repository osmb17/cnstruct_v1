"""
web/pdf_shopdrawings.py — the marked-up drawing sheets in the barlist PDF.

A barlist on its own tells a shop what to bend; it does not tell a crew where the
steel goes. That is what a detailer's shop drawing does, and it is why the export
carries EVERY view the app draws — the plan, each standard-plan section, the cut
key, the isometric — not just the first one. Each drawing gets its own landscape
sheet with the bars called out on it.

The callouts are the same join the app makes on screen: a diagram registers named
points as it draws (web/diagram_gen.zone()), web/bar_zones.py says which bar sits
in which zone, and a leader runs from the tag to that point. A bar with no zone,
or whose zone this particular cut never registered, simply carries no tag — that
is normal, and partial coverage still ships a usable sheet.

Placement: each tag sits beside its bar on a short leader (see TaggedDiagram),
the way a print is marked by hand. The on-screen tags
(desktop/src/components/DiagramBarTags.tsx) still use side columns.
"""
from __future__ import annotations

import io
import struct
from xml.sax.saxutils import escape as _esc

from reportlab.lib import colors as rc
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Flowable, Paragraph

_INK   = rc.HexColor("#141414")
_MUTE  = rc.HexColor("#6e6e73")
_FAINT = rc.HexColor("#86868b")
_LEAD  = rc.HexColor("#3a3a3c")     # leader lines — darker than a hairline rule

TAG_W    = 1.45 * inch              # side column the tags are set in
PAD      = 0.16 * inch              # clear air between a column and the drawing
GAP      = 5.0                      # minimum air between two stacked tags
# Past this many tags on one side the placement note is dropped: the mark and
# the qty x size x length are what a leader has to carry, the note is a bonus.
NOTE_BUDGET = 11


def _para_styles():
    base = ParagraphStyle("shoptag", fontName="Helvetica", fontSize=7,
                          leading=8.6, textColor=_INK)
    return {
        "L": ParagraphStyle("shoptagL", parent=base, alignment=2),
        "R": ParagraphStyle("shoptagR", parent=base, alignment=0),
    }


def bar_tag_key(bar) -> str:
    """The stable name for a bar in the zone tables: mark shifts, this does not."""
    return f"{getattr(bar, 'source_rule', '') or ''}|{getattr(bar, 'rule_mark', '') or ''}"


def _tag_markup(bar, note: str, with_note: bool) -> str:
    mark = (bar.mark or getattr(bar, "rule_mark", "") or "").strip()
    head = f"MARK {_esc(mark)}" if mark else "MARK"
    line = f"{bar.qty} × {_esc(bar.size)} × {_esc(bar.length_ft_in)}"
    out = (f"<font size='6.4' color='#6e6e73'>{head}</font><br/>"
           f"<b>{line}</b>")
    if with_note and note:
        out += f"<br/><font size='6' color='#86868b'>{_esc(note)}</font>"
    return out


_NOTE_STOPS = (" over ", " in the ", " at the ", " on the ", " below the ",
               " above the ", " between ", " carrying ", " along ", " across ")


_SP_RE = r"@\s*([\d.]+)\s*\"?\s*(?:oc|o\.c\.)"


def spacing_of(*texts: str) -> str:
    """The "@5oc" in the first text that carries one, else ""."""
    import re
    for t in texts:
        m = re.search(_SP_RE, t or "", re.I)
        if m:
            return f"@{m.group(1).rstrip('0').rstrip('.')}oc"
    return ""


def short_note(note: str, bar_notes: str = "") -> str:
    """A placement note -> the family and its spacing, hand-mark style.

        "A bars over the gutter"  (bar note "A Bars @5oc") -> "A-bars @5oc"
        "wall horiz, top 2'-0\" zone @4\" oc"           -> "wall horiz @4oc"
        "grate-side verts @5\" oc, H+5\" leg, wraps..."  -> "grate-side verts @5oc"

    The spacing comes from the placement note, or failing that from the
    bar's own Notes column, so every tag that has a spacing shows it.
    """
    import re
    if not note:
        return ""
    sp = spacing_of(note, bar_notes)
    head = re.split(r"[,(]", note)[0]
    head = head.split("@")[0]
    low = head.lower()
    for stop in _NOTE_STOPS:
        k = low.find(stop)
        if k > 0:
            head = head[:k]
            low = low[:k]
    head = re.sub(r"\b([ABab]) bars\b", lambda mm: mm.group(1) + "-bars", head).strip()
    for long, short in (("longitudinals", "long"), ("longitudinal", "long"),
                        ("verticals", "verts"), ("horizontals", "horiz"),
                        ("transverse", "transv"), ("HP1 hoops", "hoop"),
                        ("HP2 hoops", "notched hoop")):
        head = head.replace(long, short)
    head = head[:22].rstrip()
    return (head + " " + sp).strip() if sp else head


def _ink_extent(png: bytes) -> tuple[float, float]:
    """(left, width) of the drawn ink as 0..1 of the PNG width. Falls back to
    the whole image when PIL is unavailable or the sheet is blank."""
    try:
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(io.BytesIO(png)).convert("L"))
        cols = np.nonzero((a < 200).any(axis=0))[0]
        if len(cols):
            w = a.shape[1]
            lo, hi = cols[0] / w, (cols[-1] + 1) / w
            return lo, (hi - lo) or 1.0
    except Exception:
        pass
    return 0.0, 1.0


def _png_size(png: bytes) -> tuple[int, int] | None:
    if png[:8] == b"\x89PNG\r\n\x1a\n":
        return (struct.unpack(">I", png[16:20])[0],
                struct.unpack(">I", png[20:24])[0])
    return None


def _stack(band, extent, heights, wants):
    """Place a column of tags along one edge, top-down.

    Push each tag past the one above it, pull the run back inside the sheet from
    the bottom, and if it still will not fit, spread the whole column evenly so
    nothing walks off the page. Same three moves as the on-screen placer.
    """
    pos: list[float] = []
    floor = 0.0
    for k in range(len(band)):
        v = max(floor, wants[k] - heights[k] / 2)
        pos.append(v)
        floor = v + heights[k] + GAP
    ceil = extent
    for k in range(len(band) - 1, -1, -1):
        if pos[k] + heights[k] > ceil:
            pos[k] = ceil - heights[k]
        ceil = pos[k] - GAP
    total = sum(heights) + GAP * (len(band) - 1)
    if len(band) > 1 and total > extent:
        step = (extent - heights[-1]) / (len(band) - 1)
        pos = [k * step for k in range(len(band))]
    return pos


class TaggedDiagram(Flowable):
    """One drawing, sized to its sheet, with a leader tag on every bar it shows.

    Coordinates come in as 0..1 of the PNG with y measured from the top (that is
    what zone() records); reportlab draws from the bottom-left, so every anchor
    is flipped once, here, and nowhere else.

    Tags sit BESIDE the bar they name, the way a detailer marks a print by
    hand: a compact boxed label a short leader away from the anchor, placed
    outward from the drawing where there is clear paper, never on top of
    another label and off the linework where it can be (Waldo, 2026-09-14:
    "closer tags without overlapping and overreaching"). The old side columns
    put every label at the sheet edge and the leaders crossed the section.
    """

    # Drafting scale, in points. The app's on-screen tags keep the same scale
    # in screen px (desktop/src/components/tagPlacement.ts: MIN_VISIBLE_LEADER
    # _LENGTH, MIN_ARROWHEAD_SIZE, MIN_TAG_TARGET_CLEARANCE); the values differ
    # because the units do, the ratios to the tag font do not. These are the
    # values approved sheets were printed with: do not tune them here.
    MIN_VISIBLE_LEADER_LENGTH = 30.0    # shortest reach tried, below
    MIN_ARROWHEAD_SIZE = 4.2            # solid head on the bar
    MIN_TAG_TARGET_CLEARANCE = 30.0     # the label box starts a full reach away
    # Leader lengths tried, nearest first; and the directions, outward first.
    _REACH = (MIN_VISIBLE_LEADER_LENGTH, 44.0, 60.0, 80.0, 105.0, 135.0, 170.0, 210.0)
    _MARGIN = 0.55 * inch          # paper kept around the drawing for labels
    _FS = 6.4
    _LEAD = 7.6

    def __init__(self, png: bytes, zones: dict, tagged: list[tuple],
                 width: float, height: float, title: str, subtitle: str = ""):
        Flowable.__init__(self)
        self.png = png
        self.zones = zones or {}
        self.tagged = tagged            # [(zone_name, bar, note), ...]
        self.width = width
        self.height = height
        self.title = title
        self.subtitle = subtitle
        self._placed: list = []

    # -- geometry ---------------------------------------------------------
    def wrap(self, avail_w, avail_h):
        self._layout()
        return self.width, self.height

    def _label_lines(self, bar, note):
        """Two lines, the way the print is marked by hand: "MK 504" and
        "A-bars @5oc". Qty, size and length live on the barlist, not here."""
        from reportlab.pdfbase.pdfmetrics import stringWidth
        mark = (bar.mark or getattr(bar, "rule_mark", "") or "").strip()
        lines = [(f"MK {mark}" if mark else "MK", "Helvetica-Bold", self._FS + 0.6)]
        short = short_note(note, getattr(bar, "notes", "") or "")
        if short:
            lines.append((short, "Helvetica", self._FS))
        w = max(stringWidth(t, f, fs) for t, f, fs in lines) + 6.0
        h = self._LEAD * len(lines) + 3.0
        return lines, w, h

    def _ink_grid(self, img_box):
        """Occupancy of the drawing's ink on a coarse sheet-space grid, so a
        label can be scored for how much linework it would cover."""
        try:
            import numpy as np
            from PIL import Image
            im = Image.open(io.BytesIO(self.png)).convert("L")
            gx, gy = 96, 96
            im = im.resize((gx, gy))
            a = np.asarray(im) < 200
            return a, gx, gy
        except Exception:
            return None, 0, 0

    def _ink_under(self, grid, img_box, x0, y0, w, h):
        a, gx, gy = grid
        if a is None:
            return 0.0
        ix, iy, iw, ih = img_box
        # box -> image fractions (y flipped: grid row 0 is the top of the png)
        fx0 = (x0 - ix) / iw; fx1 = (x0 + w - ix) / iw
        fy0 = 1 - (y0 + h - iy) / ih; fy1 = 1 - (y0 - iy) / ih
        c0, c1 = max(0, int(fx0 * gx)), min(gx, int(fx1 * gx) + 1)
        r0, r1 = max(0, int(fy0 * gy)), min(gy, int(fy1 * gy) + 1)
        if c1 <= c0 or r1 <= r0:
            return 0.0
        return float(a[r0:r1, c0:c1].mean())

    def _ink_along(self, grid, img_box, x0, y0, x1, y1, skip=7.0):
        """Fraction of the leader run (label edge -> tip, minus the last
        ``skip`` pt at the bar) that lies on ink."""
        import math
        a, gx, gy = grid
        if a is None:
            return 0.0
        L = math.hypot(x1 - x0, y1 - y0)
        if L <= skip:
            return 0.0
        ix, iy, iw, ih = img_box
        n = max(2, int(L / 3.0))
        hit = tot = 0
        for k in range(n):
            t = k / (n - 1) * (1 - skip / L)
            px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            c = int((px - ix) / iw * gx)
            r = int((1 - (py - iy) / ih) * gy)
            if 0 <= c < gx and 0 <= r < gy:
                tot += 1
                hit += 1 if a[r, c] else 0
        return hit / tot if tot else 0.0

    def _layout(self):
        head_h = 20.0
        body_h = self.height - head_h
        M = self._MARGIN

        # Fit the drawing inside a margin band that the labels may spill into.
        size = _png_size(self.png)
        ratio = (size[0] / size[1]) if size and size[1] else 1.0
        avail_w, avail_h = self.width - 2 * M, body_h - 2 * M
        img_w = min(avail_w, avail_h * ratio)
        img_h = img_w / ratio
        img_x, img_y = (self.width - img_w) / 2, (body_h - img_h) / 2
        self._img = (img_x, img_y, img_w, img_h)
        # "Outward" is measured from the middle of the anchors, not of the
        # ink: dimension lines off to one side pulled the ink centre until a
        # wall bar read as inside the section and its tag went in there.
        zxs = [z["x"] for z in self.zones.values()] or [0.5]
        zys = [z["y"] for z in self.zones.values()] or [0.5]
        cx_ink = img_x + (min(zxs) + max(zxs)) / 2 * img_w
        cy_ink = img_y + (1 - (min(zys) + max(zys)) / 2) * img_h
        grid = self._ink_grid(self._img)

        items = []
        for name, bar, note in self.tagged:
            z = self.zones.get(name)
            if not z:
                continue
            ax = img_x + z["x"] * img_w
            ay = img_y + (1 - z["y"]) * img_h
            lines, w, h = self._label_lines(bar, note)
            items.append({"ax": ax, "ay": ay, "lines": lines, "w": w, "h": h,
                          "bar": bar, "note": note, "kind": z.get("kind"),
                          "from": z.get("from")})
        # Top of the sheet first, so stacked rows read in order.
        items.sort(key=lambda it: -it["ay"])

        placed_boxes: list[tuple] = []

        def overlaps(x0, y0, w, h):
            for (bx, by, bw, bh) in placed_boxes:
                if x0 < bx + bw + 2 and bx < x0 + w + 2 and y0 < by + bh + 2 and by < y0 + h + 2:
                    return True
            return False

        import math
        for it in items:
            ax, ay, w, h = it["ax"], it["ay"], it["w"], it["h"]
            out = 1.0 if ax >= cx_ink else -1.0           # away from the drawing
            up = 1.0 if ay >= cy_ink else -1.0
            kind = it.get("kind")
            # An explicit approach on the anchor wins: the renderer knows which
            # side of a wall a face bar is on (web/ink_anchors.py "from:...").
            frm = it.get("from")
            if frm == "right":
                out = 1.0
            elif frm == "left":
                out = -1.0
            elif frm == "above":
                up = 1.0
            elif frm == "below":
                up = -1.0
            if kind == "hline":
                # a bar running across the page: come at it from below or
                # above, or on a clear diagonal from outside, never along it
                # (a collinear leader reads as the bar)
                dirs = [(0.0, up), (0.4 * out, up), (-0.4 * out, up), (out, 0.8 * up),
                        (out, 0.5 * up), (0.0, -up), (0.4 * out, -up), (-0.4 * out, -up),
                        (out, -0.8 * up), (out, -0.5 * up)]
            elif kind == "vline":
                dirs = [(out, 0.0), (out, 0.4), (out, -0.4), (-out, 0.0),
                        (-out, 0.4), (-out, -0.4), (0.8 * out, up)]
            else:
                dirs = [(out, 0.0), (out, 0.6), (out, -0.6), (out, 1.0), (out, -1.0),
                        (0.0, 1.0), (0.0, -1.0), (out, 1.6), (out, -1.6),
                        (-out, 0.6), (-out, -0.6), (-out, 1.0), (-out, -1.0), (-out, 0.0)]
            best = None
            for reach in self._REACH:
                for dx, dy in dirs:
                    n = math.hypot(dx, dy) or 1.0
                    ux, uy = dx / n, dy / n
                    px, py = ax + ux * reach, ay + uy * reach
                    # label box centred on the leader end, then pushed so the
                    # leader meets its near edge
                    x0 = px - w / 2 + ux * (w / 2)
                    y0 = py - h / 2 + uy * (h / 2)
                    x0 = min(max(0.0, x0), self.width - w)
                    y0 = min(max(0.0, y0), body_h - h)
                    if overlaps(x0, y0, w, h):
                        continue
                    ink = self._ink_under(grid, self._img, x0, y0, w, h)
                    # A leader that crosses other steel on its way in reads
                    # as pointing at that steel: sample the run from the
                    # label edge to just short of the tip.
                    fx = min(max(ax, x0), x0 + w)
                    fy = min(max(ay, y0), y0 + h)
                    ink += 0.25 * self._ink_along(grid, self._img, fx, fy, ax, ay)
                    # Clear paper beats a short leader: covering linework
                    # costs far more than another inch of reach.
                    # Outward means away from the drawing: sideways for a
                    # dot or a vertical bar, vertically for a horizontal bar
                    # (or straight up/down for a dot). Inside the section is
                    # always the worst place for a tag, so it costs more
                    # than the longest leader.
                    if kind == "hline":
                        preferred = dy * up > 0 or (dx * out > 0 and abs(dy) >= 0.45)
                    else:
                        preferred = dx * out > 0 or (abs(dx) < 1e-6 and dy * up > 0)
                    score = reach + ink * 1500.0 + (0.0 if preferred else 300.0)
                    if best is None or score < best[0]:
                        best = (score, x0, y0, ink)
                if best is not None and best[3] < 0.01:
                    break                       # clear paper found; stop reaching
            if best is None:                    # every spot taken: park it
                best = (0.0, min(max(0.0, ax - w / 2), self.width - w),
                        min(max(0.0, ay - h - 40), body_h - h), 1.0)
            _s, x0, y0, _ink = best
            it["x"], it["y"] = x0, y0
            placed_boxes.append((x0, y0, w, h))
        self._placed = items

    # -- ink --------------------------------------------------------------
    def _arrow(self, c, x0, y0, x1, y1, size=MIN_ARROWHEAD_SIZE):
        """Solid head on the bar: what makes it obvious WHICH steel is meant."""
        import math
        ang = math.atan2(y1 - y0, x1 - x0)
        spread = math.radians(20)
        c.setFillColor(_LEAD)
        p = c.beginPath()
        p.moveTo(x1, y1)
        p.lineTo(x1 - size * math.cos(ang - spread), y1 - size * math.sin(ang - spread))
        p.lineTo(x1 - size * math.cos(ang + spread), y1 - size * math.sin(ang + spread))
        p.close()
        c.drawPath(p, stroke=0, fill=1)

    def draw(self):
        c = self.canv
        c.saveState()
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(_INK)
        c.drawString(0, self.height - 11, self.title.upper())
        if self.subtitle:
            c.setFont("Helvetica", 7.5)
            c.setFillColor(_FAINT)
            c.drawRightString(self.width, self.height - 11, self.subtitle)
        c.setStrokeColor(rc.HexColor("#e6e6e8"))
        c.setLineWidth(0.5)
        c.line(0, self.height - 16, self.width, self.height - 16)
        c.restoreState()

        img_x, img_y, img_w, img_h = self._img
        from reportlab.lib.utils import ImageReader
        c.drawImage(ImageReader(io.BytesIO(self.png)), img_x, img_y, img_w, img_h,
                    mask="auto")

        for it in self._placed:
            x0, y0, w, h = it["x"], it["y"], it["w"], it["h"]
            ax, ay = it["ax"], it["ay"]
            # leader leaves the label from the point of its edge nearest the bar
            fx = min(max(ax, x0), x0 + w)
            fy = min(max(ay, y0), y0 + h)
            c.saveState()
            c.setStrokeColor(_LEAD)
            c.setLineWidth(0.55)
            c.line(fx, fy, ax, ay)
            self._arrow(c, fx, fy, ax, ay)
            c.restoreState()
            # the label: white box so it stays readable over linework
            c.saveState()
            c.setFillColor(rc.white)
            c.setStrokeColor(rc.HexColor("#c8c8cc"))
            c.setLineWidth(0.3)
            c.roundRect(x0, y0, w, h, 1.5, stroke=1, fill=1)
            c.setFillColor(_INK)
            ty = y0 + h - self._LEAD + 1.0
            for text, font, fs in it["lines"]:
                c.setFont(font, fs)
                c.setFillColor(_INK if font.endswith("Bold") else _MUTE)
                c.drawString(x0 + 3.0, ty, text)
                ty -= self._LEAD
            c.restoreState()


# Nominal label size for the on-screen suggestion, as fractions of the PNG
# width: the app's tag is about this big relative to the drawing at desktop
# width, and the suggestion only has to keep neighbours from stacking.
_APP_TAG_W = 0.13
_APP_TAG_H = 0.045


# Grid the on-screen suggestion scores ink on: fine enough to see a 1 px bar
# line on a 1400 px sheet, which the 96-cell grid could not.
_SUG_GRID = 220


def suggest_tag_layout(png: bytes, zones: dict) -> dict[str, dict]:
    """For every zone on a view, the direction and reach its on-screen tag
    should take: {name: {"ux", "uy", "reach"}}, in PNG fractions with y DOWN
    (the frame zone() records in). Same rules as TaggedDiagram: outward
    from the drawing, perpendicular to a line target, clear of ink and of
    the other tags, nearest first. The app applies it to its own canvas, so
    the screen and the sheet agree on where a tag hangs without the client
    re-deciding which bar it belongs to."""
    import math
    try:
        import numpy as np
        from PIL import Image
        im = Image.open(io.BytesIO(png)).convert("L")
        W, H = im.size
        g = np.asarray(im.resize((_SUG_GRID, _SUG_GRID))) < 200
    except Exception:
        return {}
    if not zones or W == 0:
        return {}
    aspect = W / H
    xs = [z["x"] for z in zones.values()]
    ys = [z["y"] for z in zones.values()]
    cx = (min(xs) + max(xs)) / 2
    cy = (min(ys) + max(ys)) / 2

    def along(x0, y0, x1, y1, skip=0.012):
        import math as _m
        L = _m.hypot(x1 - x0, y1 - y0)
        if L <= skip:
            return 0.0
        n = max(2, int(L / 0.003))
        hit = tot = 0
        for k in range(n):
            t = k / (n - 1) * (1 - skip / L)
            c = int((x0 + (x1 - x0) * t) * _SUG_GRID)
            r = int((y0 + (y1 - y0) * t) * _SUG_GRID)
            if 0 <= c < _SUG_GRID and 0 <= r < _SUG_GRID:
                tot += 1
                hit += 1 if g[r, c] else 0
        return hit / tot if tot else 0.0

    def ink(x0, y0, w, h):
        c0, c1 = max(0, int(x0 * _SUG_GRID)), min(_SUG_GRID, int((x0 + w) * _SUG_GRID) + 1)
        r0, r1 = max(0, int(y0 * _SUG_GRID)), min(_SUG_GRID, int((y0 + h) * _SUG_GRID) + 1)
        if c1 <= c0 or r1 <= r0:
            return 0.0
        return float(g[r0:r1, c0:c1].mean())

    placed: list[tuple] = []
    out: dict[str, dict] = {}
    tw, th = _APP_TAG_W, _APP_TAG_H * aspect      # height in x-fraction units -> y fraction
    for name, z in sorted(zones.items(), key=lambda kv: kv[1]["y"]):
        ax, ay = z["x"], z["y"]
        outx = 1.0 if ax >= cx else -1.0
        outy = 1.0 if ay >= cy else -1.0            # y down: +1 is below
        kind = z.get("kind")
        frm = z.get("from")
        if frm == "right":
            outx = 1.0
        elif frm == "left":
            outx = -1.0
        elif frm == "above":
            outy = -1.0                              # y down
        elif frm == "below":
            outy = 1.0
        if kind == "hline":
            dirs = [(0.0, outy), (0.4 * outx, outy), (-0.4 * outx, outy), (outx, 0.8 * outy),
                    (outx, 0.5 * outy), (0.0, -outy), (0.4 * outx, -outy), (-0.4 * outx, -outy),
                    (outx, -0.8 * outy), (outx, -0.5 * outy)]
        elif kind == "vline":
            dirs = [(outx, 0.0), (outx, 0.4), (outx, -0.4), (-outx, 0.0),
                    (-outx, 0.4), (-outx, -0.4), (0.8 * outx, outy)]
        else:
            dirs = [(outx, 0.0), (outx, 0.6), (outx, -0.6), (outx, 1.0), (outx, -1.0),
                    (0.0, 1.0), (0.0, -1.0), (outx, 1.6), (outx, -1.6),
                    (-outx, 0.6), (-outx, -0.6), (-outx, 1.0), (-outx, -1.0), (-outx, 0.0)]
        best = None
        for reach in (0.035, 0.05, 0.07, 0.095, 0.125, 0.16, 0.2, 0.25):
            for dx, dy in dirs:
                n = math.hypot(dx, dy) or 1.0
                ux, uy = dx / n, dy / n
                px, py = ax + ux * reach, ay + uy * reach * aspect
                x0 = px - tw / 2 + ux * tw / 2
                y0 = py - th / 2 + uy * th / 2
                if any(x0 < bx + bw and bx < x0 + tw and y0 < by + bh and by < y0 + th
                       for bx, by, bw, bh in placed):
                    continue
                if kind == "hline":
                    preferred = dy * outy > 0 or (dx * outx > 0 and abs(dy) >= 0.45)
                else:
                    preferred = dx * outx > 0 or (abs(dx) < 1e-6 and dy * outy > 0)
                fx = min(max(ax, x0), x0 + tw)
                fy = min(max(ay, y0), y0 + th)
                cover = ink(x0, y0, tw, th) + 0.25 * along(fx, fy, ax, ay)
                score = reach * 1000 + cover * 1500.0 + (0.0 if preferred else 300.0)
                if best is None or score < best[0]:
                    best = (score, ux, uy, reach, x0, y0)
            if best is not None and best[0] - best[3] * 1000 < 15.0:
                break                       # clear paper found
        if best is None:
            best = (0.0, outx, 0.0, 0.05, ax, ay)
        _s, ux, uy, reach, x0, y0 = best
        placed.append((x0, y0, tw, th))
        out[name] = {"ux": round(ux, 4), "uy": round(uy, 4), "reach": reach}
    return out


def build_pages(gallery, bars, zone_map_for, template_name: str,
                frame_w: float, frame_h: float, subtitle: str = ""):
    """A landscape sheet per gallery view, each one marked up with its bars.

    ``zone_map_for(view_name)`` returns that view's "source_rule|rule_mark" ->
    (zone, note) table. Views the template has no drawing for never reach here.
    """
    pages = []
    for view in gallery:
        zones = view.get("zones") or {}
        table = zone_map_for(view["name"]) or {}
        tagged = []
        for bar in bars:
            entry = table.get(bar_tag_key(bar))
            if entry and entry[0] in zones:
                tagged.append((entry[0], bar, entry[1]))
        pages.append(TaggedDiagram(view["png"], zones, tagged,
                                   frame_w, frame_h, view["name"], subtitle))
    return pages
