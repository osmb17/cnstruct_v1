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
               " above the ", " of the ", " the lateral", " between ", " carrying ",
               " along ", " across ")
_ABBREV = (("longitudinals", "long"), ("longitudinal", "long"),
           ("verticals", "verts"), ("horizontals", "horiz"),
           ("transverse", "transv"), ("HP1 hoops", "hoop"),
           ("HP2 hoops", "notched hoop"),
           ("additional bars each side", "add'l bars each side"),
           ("stirrups above and below", "stirrups above/below"))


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

    The spacing comes from the bar's own Notes column first (the live
    schedule value), then from the placement note, so a fixed spacing typed
    into a routing note can never contradict the barlist.
    """
    import re
    if not note:
        return ""
    sp = spacing_of(bar_notes, note)
    head = re.split(r"[,(]", note)[0]
    head = head.split("@")[0]
    for long, short in _ABBREV:
        head = head.replace(long, short)
    low = head.lower()
    for stop in _NOTE_STOPS:
        k = low.find(stop)
        if k > 0:
            head = head[:k]
            low = low[:k]
    head = re.sub(r"\b([ABab]) bars\b", lambda mm: mm.group(1) + "-bars", head).strip()
    head = head[:22].rstrip()
    return (head + " " + sp).strip() if sp else head


def title_band(png: bytes) -> float:
    """Fraction of the PNG height taken by the section title across its top:
    the first block of ink rows from the top, plus a little air. Tags stay
    out of it. Falls back to a small fixed strip if nothing can be read."""
    try:
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(io.BytesIO(png)).convert("L"))
        rows = (a < 160).mean(axis=1) > 0.002
        H = a.shape[0]
        top = 0
        while top < H and not rows[top]:
            top += 1
        end = top
        gap = 0
        while end < H and gap < int(H * 0.012):
            gap = gap + 1 if not rows[end] else 0
            end += 1
        frac = (end + int(H * 0.008)) / H
        return min(0.12, max(0.03, frac)) if top < H * 0.15 else 0.03
    except Exception:
        return 0.06


# -- leader tails ----------------------------------------------------------
# Dane, 2026-09-18 / 09-20 (CL-23): a leader runs from the "MK nnn" text, the
# way a hand note does, not from the label box. The app does this already
# (desktop tagPlacement.tailOnMark, 2026-10-19); these are the same rules in
# sheet points, where y runs UP. Rects are (x, y, w, h) with y the bottom.

# Longest level shoulder a leader may take before it gives up and leaves from
# the box edge instead: past this it reads as a second leader, not a shoulder.
SHOULDER_MAX_PT = 30.0

# The frozen control views (docs/drafting_decision_bank.md): their approved
# box-edge leaders stay until Waldo signs off the MK-text version visually
# (2026-11-07; open points there: Junction A-A upper S403 runs down the label
# border, G2 H-H 400 doubles back). (template, view name).
FROZEN_TAIL_VIEWS = frozenset({
    ("G2 Inlet", "Section C-C (D72B)"),
    ("G2 Inlet", "Section H-H (D72B)"),
    ("Junction Structure", "Section A-A (D91A)"),
})


def _near_on_rect(px: float, py: float, r) -> tuple[float, float]:
    x, y, w, h = r
    return min(max(px, x), x + w), min(max(py, y), y + h)


def _segments_cross(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0) and 0 not in (o1, o2, o3, o4)


def _segment_crosses_rect(a, b, r) -> bool:
    x, y, w, h = r
    inside = lambda p: x < p[0] < x + w and y < p[1] < y + h  # noqa: E731
    if inside(a) or inside(b):
        return True
    cs = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    return any(_segments_cross(a, b, cs[i], cs[(i + 1) % 4]) for i in range(4))


def tail_on_mark(tip, box, mark, family=None, gap: float = 1.5):
    """Where a leader leaves its label: just off the bold MK text.

    ``tip`` is where the arrow lands; ``box`` the label box; ``mark`` the MK
    text's rect and ``family`` the spacing line's ("A-bars @5oc"), both in
    sheet points. Returns ``(x, y, elbow_x)``:

    * a bar level with or above the mark: the nearest point of the mark
      (grown by ``gap``), so the leader leaves the MK text's facing side;
    * a bar below it: the mark's left or right end, at mid-height. When that
      shaft would cut the spacing line, it first runs level past the line's
      end (``elbow_x``), like a hand note's shoulder; failing that, the
      nearest point of the mark;
    * no measured mark: the box edge, as before.
    """
    px, py = tip
    if not mark or not (mark[2] > 0 and mark[3] > 0):
        return (*_near_on_rect(px, py, box), None)
    m = (mark[0] - gap, mark[1] - gap, mark[2] + 2 * gap, mark[3] + 2 * gap)
    if py >= m[1]:                                   # level with or above the mark
        return (*_near_on_rect(px, py, m), None)
    left = px < m[0] + m[2] / 2
    frm = (m[0] if left else m[0] + m[2], m[1] + m[3] / 2)
    fam = family if family and family[2] > 0 and family[3] > 0 else None
    if fam is None or not _segment_crosses_rect(frm, (px, py), fam):
        return (frm[0], frm[1], None)
    elbow = min(frm[0], fam[0] - gap) if left else max(frm[0], fam[0] + fam[2] + gap)
    if not _segment_crosses_rect((elbow, frm[1]), (px, py), fam):
        return (frm[0], frm[1], elbow)
    # A bar nearly straight below: run the shoulder out just far enough that
    # the shaft clears the spacing line's lower corner. (The app places its
    # labels with the tail in mind; the sheet's labels were placed for a
    # box-edge leader, so this case is common here.)
    cx = fam[0] - gap if left else fam[0] + fam[2] + gap
    cy = fam[1] - gap
    if py < cy:
        elbow = px + (cx - px) * (frm[1] - py) / (cy - py)
        elbow = min(elbow, cx) if left else max(elbow, cx)
        if (abs(elbow - frm[0]) <= SHOULDER_MAX_PT
                and not _segment_crosses_rect((elbow, frm[1]), (px, py), fam)):
            return (frm[0], frm[1], elbow)
    return (*_near_on_rect(px, py, box), None)      # no clean way round: box edge, as before


def _swing(dx: float, dy: float, ux: float, uy: float) -> float:
    """How squarely a candidate direction sits on a hinted axis: 1.0 dead
    on it, 0.0 perpendicular or behind it. Sharply peaked (cos^8): the
    straight approach is what the hint asked for, a 17-degree slant keeps
    about 70% of the credit, a 30-degree one 30%, so a slant is only taken
    when the straight spot is occupied, and the nearest slant first."""
    import math
    n = math.hypot(dx, dy) or 1.0
    m = math.hypot(ux, uy) or 1.0
    return max(0.0, (dx * ux + dy * uy) / (n * m)) ** 8


def _hint_axes(frm: str | None) -> tuple[float, float]:
    """An approach hint -> (x sign, y sign) with y UP; 0 where unspecified.
    "above-left" -> (-1, +1), "right" -> (+1, 0), None -> (0, 0)."""
    if not frm:
        return 0.0, 0.0
    hx = hy = 0.0
    for part in frm.split("-"):
        if part == "left":
            hx = -1.0
        elif part == "right":
            hx = 1.0
        elif part == "above":
            hy = 1.0
        elif part == "below":
            hy = -1.0
    return hx, hy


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
    # because the units do, the ratios to the tag font do not. Arrow weight
    # per Dane's review (2026-09-18) and Waldo's pick (2026-09-19, option B):
    # a 9 pt head on a 1.0 pt shaft, fonts unchanged. The G2 Section C-C
    # sheet printed with these is the approved visual reference
    # (docs/drafting_decision_bank.md).
    MIN_VISIBLE_LEADER_LENGTH = 30.0    # shortest reach tried, below
    MIN_ARROWHEAD_SIZE = 9.0            # solid head on the bar
    LEADER_STROKE_PT = 1.0              # shaft
    MIN_TAG_TARGET_CLEARANCE = 30.0     # the label box starts a full reach away
    # Where the leader visibly lands, as distinct from which bar it names:
    #   - a family SHOWN AS A LINE lands on a clean run of that line, between
    #     the crossing dots, nearest the anchor and level/plumb with the label
    #     when the run allows it (the label may shift by up to LANDING_ALIGN
    #     along the bar to keep the leader square);
    #   - a bar SHOWN END-ON AS A DOT lands on that dot, the tip stopping at
    #     the dot's edge so the head does not swallow it.
    # Never "nearest ink": the two are different drafting statements.
    DOT_EDGE_PT = 2.6                   # section dot radius on the sheet
    LANDING_SHIFT_MAX_PT = 18.0         # never leave the anchor's neighbourhood
    LANDING_ALIGN_PT = 6.0              # label nudge allowed to square the leader
    CLEAN_RUN_MIN_PT = 4.0
    # Leader lengths tried, nearest first; and the directions, outward first.
    _REACH = (MIN_VISIBLE_LEADER_LENGTH, 44.0, 60.0, 80.0, 105.0, 135.0, 170.0, 210.0)
    _MARGIN = 0.55 * inch          # paper kept around the drawing for labels
    _FS = 6.4
    _LEAD = 7.6

    def __init__(self, png: bytes, zones: dict, tagged: list[tuple],
                 width: float, height: float, title: str, subtitle: str = "",
                 label: str = "", template: str = ""):
        Flowable.__init__(self)
        self.template = template
        self.png = png
        self.zones = zones or {}
        self.tagged = tagged            # [(zone_name, bar, note), ...]
        self.width = width
        self.height = height
        self.title = title
        self.subtitle = subtitle
        # Whole-job packages: the structure instance this sheet belongs to,
        # set bold ahead of the subtitle. Empty (the default) draws nothing.
        self.label = label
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

    # Helvetica cap height and descender, as fractions of the font size.
    _CAP = 0.718
    _DESC = 0.21

    def _text_rects(self, it):
        """The MK text and the spacing line of a placed label, in sheet points,
        exactly where draw() writes them."""
        from reportlab.pdfbase.pdfmetrics import stringWidth
        x0, y0, h = it["x"], it["y"], it["h"]
        ty = y0 + h - self._LEAD + 1.0
        rects = []
        for k, (text, font, fs) in enumerate(it["lines"]):
            w = stringWidth(text, font, fs)
            if k == 0:                       # "MK 601": capitals and digits only
                rects.append((x0 + 3.0, ty, w, self._CAP * fs))
            else:
                rects.append((x0 + 3.0, ty - self._DESC * fs, w, (self._CAP + self._DESC) * fs))
            ty -= self._LEAD
        return rects

    def _tail(self, it, tip):
        """(x, y, elbow_x) where this label's leader leaves it (see tail_on_mark).

        A detailer's plumb call-out ("from:above" / "from:below", frozen per
        view in bar_zones, e.g. G2 C-C 400/506) or label nudge was set to
        square the box-edge leader, so those keep it: the hint is the
        approved drawing, not a default. Side and quadrant hints only say
        where the label sits, so their leaders follow the MK-text rule."""
        if ((self.template, self.title) in FROZEN_TAIL_VIEWS
                or it.get("from") in ("above", "below") or it.get("label")):
            return (*_near_on_rect(tip[0], tip[1], (it["x"], it["y"], it["w"], it["h"])), None)
        rects = self._text_rects(it)
        return tail_on_mark(tip, (it["x"], it["y"], it["w"], it["h"]),
                            rects[0] if rects else None,
                            rects[1] if len(rects) > 1 else None)

    def _ink_grid(self, img_box):
        """Occupancy of the drawing's ink on a coarse sheet-space grid, so a
        label can be scored for how much linework it would cover."""
        try:
            import numpy as np
            from PIL import Image
            im = Image.open(io.BytesIO(self._sheet_png())).convert("L")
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

    def _sheet_png(self) -> bytes:
        """The drawing without its in-image title band. The sheet header
        already names the view, and on bases where the roof sits right under
        the title (junction A-A) that strip is the only room the outer-course
        tags have. Zones are remapped in _layout to the cropped frame."""
        if getattr(self, "_cropped", None) is not None:
            return self._cropped
        tb = title_band(self.png)
        self._tband = tb
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(self.png))
            W, H = im.size
            top = int(H * tb)
            out = io.BytesIO()
            im.crop((0, top, W, H)).save(out, format="PNG")
            self._cropped = out.getvalue()
        except Exception:
            self._tband = 0.0
            self._cropped = self.png
        return self._cropped

    def _layout(self):
        head_h = 20.0
        body_h = self.height - head_h
        M = self._MARGIN

        png = self._sheet_png()
        tb = self._tband
        # Zones were recorded against the full PNG; the sheet draws it
        # without the title strip, so their y moves up with the crop.
        if not getattr(self, "_zones_remapped", False):
            self.zones = {n: {**z, "y": (z["y"] - tb) / (1 - tb)}
                          for n, z in self.zones.items()}
            self._zones_remapped = True

        # Fit the drawing inside a margin band that the labels may spill into.
        size = _png_size(png)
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
        tband = 0.0                       # the title strip is cropped off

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
                          "from": z.get("from"), "label": z.get("label")})
        # Top of the sheet first, so stacked rows read in order.
        items.sort(key=lambda it: -it["ay"])

        placed_boxes: list[tuple] = []
        placed_leaders: list[tuple] = []          # (fx, fy, ax, ay)

        def overlaps(x0, y0, w, h):
            for (bx, by, bw, bh) in placed_boxes:
                if x0 < bx + bw + 2 and bx < x0 + w + 2 and y0 < by + bh + 2 and by < y0 + h + 2:
                    return True
            return False

        def seg_hits_box(x1, y1, x2, y2, bx, by, bw, bh):
            # Liang-Barsky clip of the segment against the box
            t0, t1 = 0.0, 1.0
            dx, dy = x2 - x1, y2 - y1
            for pp, q in ((-dx, x1 - bx), (dx, bx + bw - x1), (-dy, y1 - by), (dy, by + bh - y1)):
                if pp == 0:
                    if q < 0:
                        return False
                    continue
                t = q / pp
                if pp < 0:
                    t0 = max(t0, t)
                else:
                    t1 = min(t1, t)
                if t0 > t1:
                    return False
            return True

        def crossings(x0, y0, w, h, fx, fy, tx, ty):
            # a leader through another note, or another leader through this
            # note, reads as the wrong callout
            n = sum(1 for b in placed_boxes if seg_hits_box(fx, fy, tx, ty, *b))
            n += sum(1 for (lx, ly, mx, my) in placed_leaders
                     if seg_hits_box(lx, ly, mx, my, x0, y0, w, h))
            return n

        import math
        for it in items:
            ax, ay, w, h = it["ax"], it["ay"], it["w"], it["h"]
            out = 1.0 if ax >= cx_ink else -1.0           # away from the drawing
            up = 1.0 if ay >= cy_ink else -1.0
            kind = it.get("kind")
            # An explicit approach on the anchor wins: the renderer knows which
            # side of a wall a face bar is on (web/ink_anchors.py "from:...").
            frm = it.get("from")
            hx, hy = _hint_axes(frm)
            if hx:
                out = hx
            if hy:
                up = hy
            if hx and hy:
                # a quadrant hint: the detailer said where the tag sits, so
                # only that corner is tried (diagonal first, then flatter)
                dirs = [(out, up), (out, 0.6 * up), (0.6 * out, up), (out, 0.35 * up),
                        (0.35 * out, up)]
            elif kind == "hline":
                # a bar running across the page: come at it from below or
                # above, or on a clear diagonal from outside, never along it
                # (a collinear leader reads as the bar)
                dirs = [(0.0, up), (0.4 * out, up), (-0.4 * out, up), (out, 0.8 * up),
                        (-out, 0.8 * up), (out, 0.5 * up), (-out, 0.5 * up),
                        (0.0, -up), (0.4 * out, -up), (-0.4 * out, -up),
                        (out, -0.8 * up), (out, -0.5 * up)]
            elif kind in ("vline", "dot") and hy and not hx:
                # An END-ON hint on a vertical bar ("from:below" on a
                # longitudinal anchored at its bottom end): the note sits
                # past the end and the leader runs straight along the bar,
                # the way a course is called out from under the slab. The
                # plain vertical-bar rule below only hangs a note off the
                # side, which sends the leader across the whole mat. The
                # same hint on a dot ("from:above" on G2 C-C MK 400) puts
                # the note over the dot with a plumb leader.
                dirs = [(0.0, up), (0.3 * out, up), (-0.3 * out, up),
                        (0.6 * out, up), (-0.6 * out, up), (out, 0.0), (-out, 0.0)]
            elif kind == "hline" and hx and not hy:
                # The mirror: a horizontal bar called out from beyond its end.
                dirs = [(out, 0.0), (out, 0.3 * up), (out, -0.3 * up),
                        (out, 0.6 * up), (out, -0.6 * up), (0.0, up), (0.0, -up)]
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
                    # Never into the drawing's title band: the section title
                    # sits across the top of every base, and a tag there
                    # reads as part of the title.
                    if tband and y0 + h > img_y + img_h * (1 - tband):
                        continue
                    ink = self._ink_under(grid, self._img, x0, y0, w, h)
                    # A leader that crosses other steel on its way in reads
                    # as pointing at that steel: sample the run from the
                    # label edge to just short of the tip.
                    fx = min(max(ax, x0), x0 + w)
                    fy = min(max(ay, y0), y0 + h)
                    ink += 0.25 * self._ink_along(grid, self._img, fx, fy, ax, ay)
                    ink += 0.5 * crossings(x0, y0, w, h, fx, fy, ax, ay)
                    # Clear paper beats a short leader: covering linework
                    # costs far more than another inch of reach.
                    # Outward means away from the drawing: sideways for a
                    # dot or a vertical bar, vertically for a horizontal bar
                    # (or straight up/down for a dot). Inside the section is
                    # always the worst place for a tag, so it costs more
                    # than the longest leader.
                    if hx and hy:
                        preferred = True                 # quadrant dirs only
                    elif (hx and not hy) or (hy and not hx):
                        # A single-axis hint IS the approach (Waldo,
                        # 2026-09-19: G2 C-C 400/506, Junction A-A roof):
                        # plumb onto the bar, or level onto it. When that
                        # spot is taken the nearest slant on the hinted
                        # side is next, by how far it swings off the hint.
                        preferred = _swing(dx, dy, hx, hy)
                    elif kind == "hline":
                        # a hinted side is strict; otherwise a clear outward
                        # diagonal is as good as straight above/below
                        preferred = dy * up > 0 or (frm is None and dx * out > 0
                                                    and abs(dy) >= 0.45)
                    else:
                        preferred = dx * out > 0 or (abs(dx) < 1e-6 and dy * up > 0)
                    score = reach + ink * 900.0 + 600.0 * (1.0 - float(preferred))
                    if best is None or score < best[0]:
                        best = (score, x0, y0, ink, float(preferred))
                if best is not None and best[3] < 0.01 and best[4] >= 0.5:
                    break       # clear paper on the wanted side found; stop reaching
            if best is None:                    # every spot taken: park it
                best = (0.0, min(max(0.0, ax - w / 2), self.width - w),
                        min(max(0.0, ay - h - 40), body_h - h), 1.0, 0.0)
            _s, x0, y0, _ink, _pref = best
            # A detailer's "label:<pt>" nudge slides the box along the edge
            # the leader leaves from, clamped so the leader stays plumb (or
            # level): the tip does not move (G3 B-B S401, 2026-09-19).
            nudge = it.get("label")
            if nudge:
                fx = min(max(ax, x0), x0 + w)
                fy = min(max(ay, y0), y0 + h)
                if abs(fx - ax) < 1e-6 and (fy == y0 or fy == y0 + h):       # plumb leader
                    x0 = min(max(x0 + nudge, ax - w + 4.0), ax - 4.0)
                elif abs(fy - ay) < 1e-6 and (fx == x0 or fx == x0 + w):     # level leader
                    y0 = min(max(y0 + nudge, ay - h + 4.0), ay - 4.0)
            it["x"], it["y"] = x0, y0
            placed_boxes.append((x0, y0, w, h))
            placed_leaders.append((min(max(ax, x0), x0 + w), min(max(ay, y0), y0 + h), ax, ay))
        self._placed = items
        self._land(items)

    # -- landing -----------------------------------------------------------
    def _land(self, items):
        """Give every placed item a ``tip``: the anchor for a dot, moved to
        the dot's edge along the leader; for a line, the nearest clean run of
        the stroke through the anchor (no dot across it), level or plumb
        with the label when the run has such a point."""
        import math
        try:
            import numpy as np
            from PIL import Image
            im = Image.open(io.BytesIO(self._sheet_png())).convert("L")
            A = np.asarray(im) < 160
            H, W = A.shape
        except Exception:
            A = None
        img_x, img_y, img_w, img_h = self._img

        def to_px(x, y):
            return int((x - img_x) / img_w * W), int((1 - (y - img_y) / img_h) * H)

        def to_pt(px, py):
            return img_x + px / W * img_w, img_y + (1 - py / H) * img_h

        def width_at(cx, cy, vertical):
            if vertical:
                xs = [x for x in range(cx - 10, cx + 11) if 0 <= x < W and 0 <= cy < H and A[cy, x]]
            else:
                xs = [y for y in range(cy - 10, cy + 11) if 0 <= y < H and 0 <= cx < W and A[y, cx]]
            return (len(xs), (min(xs) + max(xs)) // 2) if xs else (0, None)

        for it in items:
            ax, ay, kind = it["ax"], it["ay"], it.get("kind")
            x0, y0, w, h = it["x"], it["y"], it["w"], it["h"]
            fx = min(max(ax, x0), x0 + w)
            fy = min(max(ay, y0), y0 + h)
            if kind == "dot":
                # the arrow stops on the dot's edge, along the leader as drawn
                tx, ty, ex = self._tail(it, (ax, ay))
                fx, fy = (ex, ty) if ex is not None else (tx, ty)
                L = math.hypot(ax - fx, ay - fy) or 1.0
                d = min(self.DOT_EDGE_PT, L / 2)
                it["tip"] = (ax - (ax - fx) / L * d, ay - (ay - fy) / L * d)
                continue
            if kind not in ("vline", "hline") or A is None:
                it["tip"] = (ax, ay)
                continue
            vertical = kind == "vline"
            px, py = to_px(ax, ay)
            ppp = W / img_w                       # px per pt
            reach = int(self.LANDING_SHIFT_MAX_PT * ppp)
            prof = {}
            for d in range(-reach - 14, reach + 15):
                cx, cy = (px, py + d) if vertical else (px + d, py)
                prof[d] = width_at(cx, cy, vertical)[0]
            widths = sorted(v for v in prof.values() if v > 0)
            if not widths:
                it["tip"] = (ax, ay)
                continue
            base = widths[len(widths) // 2]
            win = int(self.CLEAN_RUN_MIN_PT * ppp)
            clean = [d for d in range(-reach, reach + 1)
                     if 0 < prof.get(d, 0) <= base + 1
                     and all(0 < prof.get(d + k, 0) <= base + 1 for k in range(-win, win + 1))]
            if not clean:
                it["tip"] = (ax, ay)
                continue
            # the label's mid line, in the same along-axis (px, y down)
            mid_pt = (y0 + h / 2) if vertical else (x0 + w / 2)
            mid_px = to_px(ax, mid_pt)[1] if vertical else to_px(mid_pt, ay)[0]
            along0 = py if vertical else px
            want = mid_px - along0                  # offset that squares the leader
            near = min(clean, key=lambda v: abs(v - want))
            if abs(near - want) <= self.LANDING_ALIGN_PT * ppp:
                d = near                            # square, with a nudge at most
            else:
                d = min(clean, key=abs)             # else stay by the anchor
            cx, cy = (px, py + d) if vertical else (px + d, py)
            _wd, centre = width_at(cx, cy, vertical)
            tip = to_pt(centre, cy) if vertical else to_pt(cx, centre)
            it["tip"] = tip
            # square the leader with a small label nudge if the run allowed
            # a level/plumb landing only approximately
            if vertical:
                shift = tip[1] - (y0 + h / 2)
                if 0 < abs(shift) <= self.LANDING_ALIGN_PT and it["ay"] != tip[1]:
                    it["y"] = y0 + shift
            else:
                shift = tip[0] - (x0 + w / 2)
                if 0 < abs(shift) <= self.LANDING_ALIGN_PT and it["ax"] != tip[0]:
                    it["x"] = x0 + shift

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
        if self.label:
            sub_w = c.stringWidth(self.subtitle, "Helvetica", 7.5) if self.subtitle else 0
            gap = 10 if self.subtitle else 0
            c.setFont("Helvetica-Bold", 9)
            c.setFillColor(_INK)
            c.drawRightString(self.width - sub_w - gap, self.height - 11, self.label)
        c.setStrokeColor(rc.HexColor("#e6e6e8"))
        c.setLineWidth(0.5)
        c.line(0, self.height - 16, self.width, self.height - 16)
        c.restoreState()

        img_x, img_y, img_w, img_h = self._img
        from reportlab.lib.utils import ImageReader
        c.drawImage(ImageReader(io.BytesIO(self._sheet_png())), img_x, img_y, img_w, img_h,
                    mask="auto")

        for it in self._placed:
            x0, y0, w, h = it["x"], it["y"], it["w"], it["h"]
            ax, ay = it.get("tip", (it["ax"], it["ay"]))
            # leader leaves from the MK text (Dane, CL-23), with a level
            # shoulder first when the straight shaft would cut the spacing line
            fx, fy, elbow = self._tail(it, (ax, ay))
            on_edge = elbow is None and (fx, fy) == _near_on_rect(ax, ay, (x0, y0, w, h))

            def box():
                # the label: white box so it stays readable over linework
                c.saveState()
                c.setFillColor(rc.white)
                c.setStrokeColor(rc.HexColor("#c8c8cc"))
                c.setLineWidth(0.3)
                c.roundRect(x0, y0, w, h, 1.5, stroke=1, fill=1)
                c.restoreState()

            def leader():
                sx = fx
                c.saveState()
                c.setStrokeColor(_LEAD)
                c.setLineWidth(self.LEADER_STROKE_PT)
                if elbow is not None:
                    c.line(fx, fy, elbow, fy)
                    sx = elbow
                c.line(sx, fy, ax, ay)
                self._arrow(c, sx, fy, ax, ay)
                c.restoreState()

            # A box-edge leader is drawn under its box, exactly as before; a
            # leader from the MK text starts inside the box, so the box goes
            # first and the leader stays visible from the text.
            for step in ((leader, box) if on_edge else (box, leader)):
                step()
            c.saveState()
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
    tband = title_band(png)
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
        hx, hy = _hint_axes(frm)
        if hx:
            outx = hx
        if hy:
            outy = -hy                                # y down in this frame
        if hx and hy:
            dirs = [(outx, outy), (outx, 0.6 * outy), (0.6 * outx, outy), (outx, 0.35 * outy),
                    (0.35 * outx, outy)]
        elif kind == "hline":
            dirs = [(0.0, outy), (0.4 * outx, outy), (-0.4 * outx, outy), (outx, 0.8 * outy),
                    (-outx, 0.8 * outy), (outx, 0.5 * outy), (-outx, 0.5 * outy),
                    (0.0, -outy), (0.4 * outx, -outy), (-0.4 * outx, -outy),
                    (outx, -0.8 * outy), (outx, -0.5 * outy)]
        elif kind in ("vline", "dot") and hy and not hx:
            # An END-ON hint on a vertical bar ("from:below" on a longitudinal
            # whose anchor is its bottom end): the note sits past the end of
            # the bar and the leader runs straight along it, the way a
            # detailer calls out a course from under the slab. Without this
            # the vertical-bar rule below only ever hangs the note off the
            # side, and the leader crosses the whole mat to get there. The
            # same hint on a dot puts the note over it with a plumb leader.
            dirs = [(0.0, outy), (0.3 * outx, outy), (-0.3 * outx, outy),
                    (0.6 * outx, outy), (-0.6 * outx, outy), (outx, 0.0), (-outx, 0.0)]
        elif kind == "hline" and hx and not hy:
            # The mirror: a horizontal bar called out from beyond its end.
            dirs = [(outx, 0.0), (outx, 0.3 * outy), (outx, -0.3 * outy),
                    (outx, 0.6 * outy), (outx, -0.6 * outy), (0.0, outy), (0.0, -outy)]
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
                if y0 < tband:                       # the title band, y down
                    continue
                if hx and hy:
                    preferred = True
                elif (hx and not hy) or (hy and not hx):   # single-axis hint
                    preferred = _swing(dx, dy, hx, -hy)     # y down here
                elif kind == "hline":
                    preferred = dy * outy > 0 or (frm is None and dx * outx > 0
                                                  and abs(dy) >= 0.45)
                else:
                    preferred = dx * outx > 0 or (abs(dx) < 1e-6 and dy * outy > 0)
                fx = min(max(ax, x0), x0 + tw)
                fy = min(max(ay, y0), y0 + th)
                cover = ink(x0, y0, tw, th) + 0.25 * along(fx, fy, ax, ay)
                score = reach * 1000 + cover * 900.0 + 600.0 * (1.0 - float(preferred))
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


def export_note(note: str) -> str:
    """A leader note as it prints on an exported sheet: no "(DRAFT)" tag."""
    from vistadetail.engine.schema import export_text
    return export_text(note)


def build_pages(gallery, bars, zone_map_for, template_name: str,
                frame_w: float, frame_h: float, subtitle: str = "", label: str = ""):
    """A landscape sheet per gallery view, each one marked up with its bars.

    ``zone_map_for(view_name)`` returns that view's "source_rule|rule_mark" ->
    (zone, note) table. Views the template has no drawing for never reach here.
    """
    pages = []
    for view in gallery:
        # view_policy ZERO: the sheet still ships, with no tags at all.
        if not view.get("supports_bar_marks", True):
            zones, table = {}, {}
        else:
            zones = view.get("zones") or {}
            table = zone_map_for(view["name"]) or {}
        tagged = []
        for bar in bars:
            entry = table.get(bar_tag_key(bar))
            if not entry:
                continue
            # a plain [zone, note] pair, or a list of them (a repeated mark)
            pairs = entry if isinstance(entry[0], (list, tuple)) else [entry]
            for zname, note in pairs:
                if zname in zones:
                    tagged.append((zname, bar, export_note(note)))
        pages.append(TaggedDiagram(view["png"], zones, tagged,
                                   frame_w, frame_h, view["name"], subtitle,
                                   template=template_name,
                                   **({"label": label} if label else {})))
    return pages
