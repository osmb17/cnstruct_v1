"""
Whole-job barlist PDF: one document for several structures of one job.

    cover sheet   job block, structure index (label, template, bid item, sub
                  code, marks, bars, weight, with a total), combined material
                  takeoff by size, weight by size per structure, and weight by
                  bid item when any structure has one
    per structure the EXISTING single-structure pages (web/pdf_gen.make_pdf in
                  story mode): header, dimensions, diagram, barlist, takeoff,
                  then its landscape shop-drawing sheets

The rows handed in are already job-renumbered (api/job_package.py), so the
barlists and the shop-sheet tags (which print bar.mark, keyed on
source_rule|rule_mark) carry the same job marks. Footer on every sheet:
"CNSTRUCT · Job <#> · <structure> · Sheet N of M".

No engineering is computed here: weights come from pdf_gen.takeoff_by_size,
the same function the single-structure takeoff uses.
"""

from __future__ import annotations

import io
from datetime import date
from typing import Any


def instance_titles(structures) -> list[str]:
    """What the package calls each structure, in package order.

    A label is used as typed. Unlabelled instances of a template that occurs
    more than once unlabelled are numbered in package order, "G2 Inlet (1 of 2)",
    so the cover index, the section headers and the shop sheets never print two
    structures under one name. A lone unlabelled instance keeps the template name.
    """
    from collections import Counter
    repeats = Counter(s.template_name for s in structures if not s.label)
    seen: Counter = Counter()
    titles = []
    for s in structures:
        if s.label:
            titles.append(s.label)
        elif repeats[s.template_name] > 1:
            seen[s.template_name] += 1
            titles.append(f"{s.template_name} ({seen[s.template_name]} of {repeats[s.template_name]})")
        else:
            titles.append(s.template_name)
    return titles


def make_job_pdf(package, job_info: dict | None = None, business: dict | None = None) -> bytes:
    from reportlab.lib import colors as rc
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, NextPageTemplate,
                                    PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                    TableStyle)
    from xml.sax.saxutils import escape as _esc

    from web.pdf_gen import make_pdf, takeoff_by_size

    _INK = rc.HexColor("#141414")
    _MUTE = rc.HexColor("#6e6e73")
    _FAINT = rc.HexColor("#86868b")
    _HAIR = rc.HexColor("#e6e6e8")
    _RULE = rc.HexColor("#141414")

    ji = {k: v for k, v in (job_info or {}).items() if v}
    project = package.project or ji.get("Project", "")
    job_no = package.job_number or ji.get("Job #", "")
    today = str(ji.get("Date") or date.today())
    biz = business or {}

    PAGE_W = 7.4 * inch
    SHOP_W = landscape(letter)[0] - 1.1 * inch
    SHOP_H = landscape(letter)[1] - 1.1 * inch

    _S = getSampleStyleSheet()

    def _ps(name, size=8, color=_INK, align=0, bold=False, leading=None):
        return ParagraphStyle(name, parent=_S["Normal"],
                              fontName="Helvetica-Bold" if bold else "Helvetica",
                              fontSize=size, textColor=color, alignment=align,
                              leading=leading if leading is not None else size + 2.5)

    over_s = _ps("jover", 7, _FAINT, bold=True)
    title_s = _ps("jtitle", 17, bold=True, leading=20)
    meta_s = _ps("jmeta", 7, _MUTE, align=2, leading=10.5)
    sect_s = _ps("jsect", 7, _MUTE, bold=True)
    hdr_l = _ps("jhdr_l", 6.8, _MUTE, bold=True)
    hdr_c = _ps("jhdr_c", 6.8, _MUTE, bold=True, align=1)
    cell_l = _ps("jcell_l", 7.5, leading=9.5)
    num_r = _ps("jnum_r", 8, align=2, leading=10)
    num_rb = _ps("jnum_rb", 8, align=2, bold=True, leading=10)
    note_s = _ps("jnote", 7, _MUTE, leading=9.5)

    # ── Sheet numbering: "Sheet N of M" needs M, so pages are held until save.
    class _NumberedCanvas(Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._held: list[dict] = []

        def showPage(self):
            self._held.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._held)
            for n, state in enumerate(self._held, 1):
                self.__dict__.update(state)
                left, usable = getattr(self, "_cn_footer", ("CNSTRUCT", PAGE_W))
                self.saveState()
                y = 0.38 * inch
                self.setStrokeColor(_HAIR)
                self.setLineWidth(0.5)
                self.line(0.55 * inch, y + 9, 0.55 * inch + usable, y + 9)
                self.setFont("Helvetica", 6.5)
                self.setFillColor(_FAINT)
                self.drawString(0.55 * inch, y, left)
                self.drawRightString(0.55 * inch + usable, y, f"Sheet {n} of {total}")
                self.restoreState()
                Canvas.showPage(self)
            Canvas.save(self)

    class _Section(Flowable):
        """Zero-size marker: the sheets that follow belong to this structure."""

        def __init__(self, label: str):
            super().__init__()
            self.label = label

        def wrap(self, *_a):
            return 0, 0

        def draw(self):
            self.canv._cn_section = self.label

    def _footer_text(canvas) -> str:
        section = getattr(canvas, "_cn_section", "Job cover")
        parts = ["CNSTRUCT", f"Job {job_no}" if job_no else project or "Job", section, today]
        return "  ·  ".join(p for p in parts if p)

    def _on_body(canvas, doc_):
        canvas.setPageSize(letter)

    def _on_shop(canvas, doc_):
        canvas.setPageSize(landscape(letter))

    def _end_body(canvas, doc_):
        canvas._cn_footer = (_footer_text(canvas), PAGE_W)

    def _end_shop(canvas, doc_):
        canvas._cn_footer = (_footer_text(canvas), SHOP_W)

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=letter, leftMargin=0.55 * inch, rightMargin=0.55 * inch,
                          topMargin=0.5 * inch, bottomMargin=0.6 * inch,
                          title=f"Job {job_no} barlist package")
    doc.addPageTemplates([
        PageTemplate(id="body", onPage=_on_body, onPageEnd=_end_body, pagesize=letter,
                     frames=[Frame(0.55 * inch, 0.6 * inch, PAGE_W, letter[1] - 1.1 * inch, id="body",
                                   leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)]),
        PageTemplate(id="shop", onPage=_on_shop, onPageEnd=_end_shop, pagesize=landscape(letter),
                     frames=[Frame(0.55 * inch, 0.6 * inch, SHOP_W, SHOP_H, id="shop",
                                   leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)]),
    ])

    elems: list[Any] = [_Section("Job cover")]
    titles = instance_titles(package.structures)
    per_take = [takeoff_by_size(s.bars) for s in package.structures]

    # ── Cover: title + job block ───────────────────────────────────────────
    meta = []
    if (biz.get("business_name") or "").strip():
        meta.append(f"<b><font color='#141414' size='8.5'>{_esc(biz['business_name'].strip())}</font></b>")
    for lbl, val in (("Customer", ji.get("Customer", "")), ("Project", project), ("Job #", job_no),
                     ("Ship to", ji.get("Ship to", "")), ("Detailer", ji.get("Detailer", "")),
                     ("Date", today)):
        if val:
            meta.append(f"{lbl}  <font color='#141414'><b>{_esc(str(val))}</b></font>")
    head = Table([[[Paragraph("REINFORCING STEEL BAR LIST", over_s), Spacer(1, 2),
                    Paragraph("Job barlist package", title_s)],
                   Paragraph("<br/>".join(meta) or "&nbsp;", meta_s)]],
                 colWidths=[4.6 * inch, 2.8 * inch])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                              ("LINEBELOW", (0, 0), (-1, -1), 1.1, _RULE)]))
    elems += [head, Spacer(1, 0.16 * inch)]

    # ── Structure index ────────────────────────────────────────────────────
    def _mark_range(marks: list[str]) -> str:
        # One range per series (bent / straight, per size), in issue order:
        # first-to-last across series would read as a run that isn't there.
        from vistadetail.engine.job_marks import decode_mark
        series: dict[tuple, list[tuple[int, str]]] = {}
        for m in marks:
            slots = decode_mark(m)
            if len(slots) != 1:               # not a job mark: list it as is
                series.setdefault(("?", m), []).append((0, m))
                continue
            straight, size, n = slots[0]
            series.setdefault((straight, size), []).append((n, m))
        parts = []
        for items in series.values():
            items.sort()
            lo, hi = items[0][1], items[-1][1]
            parts.append(lo if lo == hi else f"{lo}–{hi}")
        return ", ".join(parts)

    rows = [[Paragraph(h, hdr_l if i < 5 else hdr_c) for i, h in enumerate(
        ["#", "STRUCTURE", "TEMPLATE", "BID ITEM", "SUB CODE", "MARKS", "BARS", "WEIGHT LB"])]]
    for i, (s, title, t) in enumerate(zip(package.structures, titles, per_take), 1):
        rows.append([Paragraph(str(i), cell_l), Paragraph(_esc(title), cell_l),
                     Paragraph(_esc(s.template_name), cell_l), Paragraph(_esc(s.bid_item), cell_l),
                     Paragraph(_esc(s.sub_code), cell_l),
                     Paragraph(_esc(_mark_range([b.mark for b in s.bars])), cell_l),
                     Paragraph(f"{sum(r['bars'] for r in t):,}", num_r),
                     Paragraph(f"{sum(r['weight_lb'] for r in t):,.1f}", num_r)])
    if len(package.structures) > 1:
        rows.append([Paragraph("", cell_l), Paragraph("<b>TOTAL</b>", cell_l)] + [Paragraph("", cell_l)] * 4 + [
            Paragraph(f"<b>{sum(r['bars'] for t in per_take for r in t):,}</b>", num_rb),
            Paragraph(f"<b>{sum(r['weight_lb'] for t in per_take for r in t):,.1f}</b>", num_rb)])
    idx = Table(rows, colWidths=[0.3 * inch, 1.65 * inch, 1.45 * inch, 0.75 * inch, 0.75 * inch,
                                 1.1 * inch, 0.55 * inch, 0.85 * inch], hAlign="LEFT", repeatRows=1)
    idx.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("LINEBELOW", (0, 0), (-1, 0), 0.9, _RULE),
                             ("LINEBELOW", (0, 1), (-1, -1), 0.5, _HAIR),
                             *([("LINEABOVE", (0, -1), (-1, -1), 0.9, _RULE)]
                               if len(package.structures) > 1 else []),
                             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                             ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    elems += [Paragraph("STRUCTURE INDEX", sect_s), Spacer(1, 4), idx, Spacer(1, 0.18 * inch)]

    # ── Combined takeoff by size (same math as each structure's own takeoff) ─
    all_bars = [b for s in package.structures for b in s.bars]
    take = takeoff_by_size(all_bars)
    wt = [[Paragraph("SIZE", hdr_l), Paragraph("BARS", hdr_c), Paragraph("LIN FT", hdr_c),
           Paragraph("WEIGHT LB", hdr_c), Paragraph("TONS", hdr_c)]]
    for r in take:
        wt.append([Paragraph(r["size"], cell_l), Paragraph(f"{r['bars']:,}", num_r),
                   Paragraph(f"{r['lin_ft']:,.1f}", num_r), Paragraph(f"{r['weight_lb']:,.1f}", num_r),
                   Paragraph(f"{r['weight_lb'] / 2000:,.3f}", num_r)])
    tot_w = sum(r["weight_lb"] for r in take)
    wt.append([Paragraph("<b>TOTAL</b>", cell_l), Paragraph(f"<b>{sum(r['bars'] for r in take):,}</b>", num_rb),
               Paragraph(f"<b>{sum(r['lin_ft'] for r in take):,.1f}</b>", num_rb),
               Paragraph(f"<b>{tot_w:,.1f}</b>", num_rb), Paragraph(f"<b>{tot_w / 2000:,.3f}</b>", num_rb)])
    wt_tbl = Table(wt, colWidths=[0.65 * inch, 0.65 * inch, 0.85 * inch, 0.95 * inch, 0.75 * inch],
                   hAlign="LEFT")
    wt_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("LINEBELOW", (0, 0), (-1, 0), 0.9, _RULE),
                                ("LINEBELOW", (0, 1), (-1, -2), 0.5, _HAIR),
                                ("LINEABOVE", (0, -1), (-1, -1), 0.9, _RULE),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    elems += [Paragraph("COMBINED MATERIAL TAKEOFF", sect_s), Spacer(1, 4), wt_tbl, Spacer(1, 0.18 * inch)]

    # ── Weight by size per structure: how the combined tonnage splits ───────
    # Cells are each structure's own takeoff (per_take); the column totals are
    # the combined takeoff above, so the two tables can never disagree.
    sizes = [r["size"] for r in take]
    by_size = [{r["size"]: r["weight_lb"] for r in t} for t in per_take]
    size_w = max(0.48, min(0.8, (PAGE_W / inch - 0.3 - 1.9 - 0.85) / max(1, len(sizes))))
    mx = [[Paragraph("#", hdr_l), Paragraph("STRUCTURE", hdr_l)]
          + [Paragraph(z, hdr_c) for z in sizes] + [Paragraph("TOTAL LB", hdr_c)]]
    for i, (title, w) in enumerate(zip(titles, by_size), 1):
        mx.append([Paragraph(str(i), cell_l), Paragraph(_esc(title), cell_l)]
                  + [Paragraph(f"{w[z]:,.1f}" if z in w else "–", num_r) for z in sizes]
                  + [Paragraph(f"{sum(w.values()):,.1f}", num_rb)])
    mx.append([Paragraph("", cell_l), Paragraph("<b>TOTAL</b>", cell_l)]
              + [Paragraph(f"<b>{r['weight_lb']:,.1f}</b>", num_rb) for r in take]
              + [Paragraph(f"<b>{tot_w:,.1f}</b>", num_rb)])
    mx_tbl = Table(mx, colWidths=[0.3 * inch, 1.9 * inch] + [size_w * inch] * len(sizes) + [0.85 * inch],
                   hAlign="LEFT", repeatRows=1)
    mx_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("LINEBELOW", (0, 0), (-1, 0), 0.9, _RULE),
                                ("LINEBELOW", (0, 1), (-1, -2), 0.5, _HAIR),
                                ("LINEABOVE", (0, -1), (-1, -1), 0.9, _RULE),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    elems += [Paragraph("WEIGHT BY SIZE, PER STRUCTURE (LB)", sect_s), Spacer(1, 4), mx_tbl,
              Spacer(1, 0.18 * inch)]

    # ── Weight by bid item: pay-item rollup, only when bid items are in use ──
    if any((s.bid_item or "").strip() for s in package.structures):
        groups: dict[str, list[int]] = {}
        for i, s in enumerate(package.structures):
            groups.setdefault((s.bid_item or "").strip(), []).append(i)
        bt = [[Paragraph("BID ITEM", hdr_l), Paragraph("STRUCTURES", hdr_l), Paragraph("BARS", hdr_c),
               Paragraph("WEIGHT LB", hdr_c), Paragraph("TONS", hdr_c)]]
        for item, members in sorted(groups.items(), key=lambda kv: (kv[0] == "", kv[0])):
            bars = sum(r["bars"] for i in members for r in per_take[i])
            lb = sum(r["weight_lb"] for i in members for r in per_take[i])
            bt.append([Paragraph(_esc(item) if item else "No bid item", cell_l),
                       Paragraph(", ".join(str(i + 1) for i in members), cell_l),
                       Paragraph(f"{bars:,}", num_r), Paragraph(f"{lb:,.1f}", num_r),
                       Paragraph(f"{lb / 2000:,.3f}", num_r)])
        bt_tbl = Table(bt, colWidths=[1.2 * inch, 1.4 * inch, 0.65 * inch, 0.95 * inch, 0.75 * inch],
                       hAlign="LEFT")
        bt_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                    ("LINEBELOW", (0, 0), (-1, 0), 0.9, _RULE),
                                    ("LINEBELOW", (0, 1), (-1, -1), 0.5, _HAIR),
                                    ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
        elems += [Paragraph("WEIGHT BY BID ITEM", sect_s), Spacer(1, 4), bt_tbl, Spacer(1, 0.14 * inch)]

    elems += [
              Paragraph("Bar marks are numbered once across the whole job, in the order above. "
                        "Each structure's barlist and shop sheets follow and use the same marks.", note_s)]

    # ── Each structure: the existing single-structure pages ─────────────────
    struct_job = {k: v for k, v in ji.items() if k in ("Detailer", "Edited by")}
    struct_job.update({"Project": project, "Job #": job_no, "Date": today})
    for i, (s, title) in enumerate(zip(package.structures, titles), 1):
        extra = [("Structure", title), ("Bid item", s.bid_item), ("Sub code", s.sub_code)]
        # Shop sheets: the instance label bold, then what tells two instances of
        # one template apart on the shop floor (template, bid item / sub code, job).
        codes = " / ".join(x for x in (s.bid_item and f"Bid {s.bid_item}", s.sub_code and f"Sub {s.sub_code}") if x)
        shop_sub = "  ·  ".join(x for x in (s.template_name if s.label else "", codes, job_no and f"Job {job_no}") if x)
        story = make_pdf(s.bars, s.template_name, struct_job, s.params_raw, s.template,
                         business=business, as_story=True, extra_meta=[(k, v) for k, v in extra if v],
                         shop_label=f"{i}. {title}", shop_subtitle=shop_sub)
        elems += [NextPageTemplate("body"), PageBreak(), _Section(f"{i}. {title}")]
        elems += story

    doc.build(elems, canvasmaker=_NumberedCanvas)
    return buf.getvalue()
