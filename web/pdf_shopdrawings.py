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

Placement mirrors desktop/src/components/DiagramBarTags.tsx: tags stack in a
column down each side, on the side their anchor is nearest, pushed apart to clear
each other and pulled back inside the sheet.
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
    """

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

    def _layout(self):
        styles = _para_styles()
        head_h = 20.0                    # the sheet title sits above the drawing
        body_h = self.height - head_h

        # Which side a tag hangs on comes from where its anchor sits inside the
        # drawing's own zone SPREAD, not the raw 0..1 of the image: diagram
        # frames carry uneven margins, so measuring against the image pushes
        # nearly every tag to one side. Taken over ALL this view's zones so a
        # bar does not change sides when another bar's tag is dropped.
        xs = [z["x"] for z in self.zones.values()] or [0.0, 1.0]
        lo, span = min(xs), (max(xs) - min(xs)) or 1.0

        items = []
        for name, bar, note in self.tagged:
            z = self.zones.get(name)
            if not z:
                continue
            edge = "L" if (z["x"] - lo) / span < 0.5 else "R"
            items.append({"z": z, "bar": bar, "note": note, "edge": edge})

        n_side = max(sum(1 for it in items if it["edge"] == e) for e in ("L", "R")) \
            if items else 0
        with_note = n_side <= NOTE_BUDGET
        for it in items:
            it["para"] = Paragraph(_tag_markup(it["bar"], it["note"], with_note),
                                   styles[it["edge"]])
            _w, it["h"] = it["para"].wrap(TAG_W, body_h)

        left_w  = TAG_W + PAD if any(it["edge"] == "L" for it in items) else 0.0
        right_w = TAG_W + PAD if any(it["edge"] == "R" for it in items) else 0.0

        # Fit the drawing into what the tag columns leave, keeping its aspect.
        avail = max(1.0, self.width - left_w - right_w)
        size = _png_size(self.png)
        ratio = (size[0] / size[1]) if size and size[1] else avail / max(1.0, body_h)
        img_w = min(avail, body_h * ratio)
        img_h = img_w / ratio
        self._img = (left_w + (avail - img_w) / 2, (body_h - img_h) / 2, img_w, img_h)

        img_x, img_y, img_w, img_h = self._img
        for it in items:
            it["ax"] = img_x + it["z"]["x"] * img_w
            it["ay"] = img_y + (1 - it["z"]["y"]) * img_h

        # Tags stack alongside the DRAWING, not down the whole sheet: a wide plan
        # sits in a band across the middle, and spreading its tags corner to
        # corner would leave every leader crossing empty paper. The band only
        # grows past the drawing when the column genuinely needs the room.
        for e in ("L", "R"):
            band = sorted((it for it in items if it["edge"] == e),
                          key=lambda it: -it["ay"])          # top of sheet first
            if not band:
                continue
            heights = [it["h"] for it in band]
            need = sum(heights) + GAP * (len(band) - 1)
            extent = min(body_h, max(img_h, need))
            top0 = min(max(0.0, (body_h - img_h) / 2 - (extent - img_h) / 2),
                       body_h - extent)
            wants = [body_h - it["ay"] - top0 for it in band]   # top-down, in band
            for it, top in zip(band, _stack(band, extent, heights, wants)):
                it["y"] = body_h - top0 - top - it["h"]         # back to bottom-up
                it["x"] = 0.0 if e == "L" else self.width - TAG_W
        self._placed = items

    # -- ink --------------------------------------------------------------
    def _arrow(self, c, x0, y0, x1, y1, size=4.6):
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
        head_h = 20.0
        body_h = self.height - head_h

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

        c.saveState()
        c.setStrokeColor(_LEAD)
        c.setLineWidth(0.55)
        for it in self._placed:
            # Leave from the edge of the tag that faces the drawing.
            fx = it["x"] + TAG_W if it["edge"] == "L" else it["x"]
            fy = it["y"] + it["h"] / 2
            c.line(fx, fy, it["ax"], it["ay"])
            self._arrow(c, fx, fy, it["ax"], it["ay"])
        c.restoreState()

        for it in self._placed:
            it["para"].drawOn(c, it["x"], it["y"])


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
