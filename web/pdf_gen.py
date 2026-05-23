"""
web/pdf_gen.py — Vista Steel barlist PDF renderer
Standalone module; no Streamlit dependency.
"""
from __future__ import annotations

import io
from datetime import date


def make_pdf(bars, template_name: str, job_info: dict | None = None,
             params_raw: dict | None = None, template=None) -> bytes:
    """
    Render a Vista Steel-style rebar barlist PDF (landscape letter, B&W).

    Parameters
    ----------
    bars          : list[BarRow]
    template_name : str
    job_info      : dict  — Project, Job #, Detailer, Date
    params_raw    : dict  — raw input values (shown in Dimensions Used block)
    template      : BaseTemplate — provides human-readable field labels
    """
    from reportlab.lib import colors as rc
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        Image as RLImage, KeepTogether, Paragraph,
        SimpleDocTemplate, Spacer, Table, TableStyle,
    )
    from reportlab.graphics.shapes import Drawing, Line, Rect, Circle, String as GStr
    from collections import defaultdict as _dd
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT as _WLBFT
    from vistadetail.engine.calculator import barlist_total_weight_lb
    from web import diagram_gen

    # ── Palette ──────────────────────────────────────────────────────────────
    _BLACK  = rc.black
    _WHITE  = rc.white
    _STRIPE = rc.HexColor("#f4f4f4")
    _MID    = rc.HexColor("#cccccc")
    _DARK   = rc.HexColor("#333333")
    _WARN   = rc.HexColor("#fff3cd")
    _ACCENT = rc.HexColor("#1a1d23")   # near-black for header bg

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _cdim(v):
        """Compact ft-in label for sketches: 81 → '6-9'."""
        if not v:
            return ""
        ft = int(v // 12)
        ins = round(v % 12)
        if ins >= 12:
            ft += 1; ins = 0
        return f"{ft}-{ins}"

    def _fdim(v):
        """Full ft-in label for table cells: 81 → "6'-9\""""
        if not v:
            return ""
        ft = int(v // 12)
        ins = round(v % 12)
        if ins >= 12:
            ft += 1; ins = 0
        return f"{ft}'-{ins}\""

    # ── Bar shape sketch ──────────────────────────────────────────────────────
    def _sketch(bar):
        SW, SH = 1.55 * inch, 0.55 * inch
        d  = Drawing(SW, SH)
        lw = 2.0
        m  = 7.0
        fs = 5.5

        a  = _cdim(bar.leg_a_in)  if bar.leg_a_in  else None
        b  = _cdim(bar.leg_b_in)  if bar.leg_b_in  else None
        c  = _cdim(bar.leg_c_in)  if bar.leg_c_in  else None
        dd = _cdim(bar.leg_d_in)  if bar.leg_d_in  else None
        g  = _cdim(bar.leg_g_in)  if bar.leg_g_in  else None
        shape = (bar.shape or "Str").strip()

        def _lbl(x, y, txt, anchor="middle"):
            d.add(GStr(x, y, txt, fontSize=fs, textAnchor=anchor, fillColor=_BLACK))

        if shape == "Str":
            y = SH * 0.60
            d.add(Line(m, y, SW - m, y, strokeWidth=lw, strokeColor=_BLACK))
            if a: _lbl(SW / 2, 2, a)

        elif shape in ("L", "Hook"):
            hy = SH - m - fs - 2;  x1 = m;  x2 = SW - m;  yd = 2
            d.add(Line(x1, hy, x2, hy, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(x1, hy, x1, yd, strokeWidth=lw, strokeColor=_BLACK))
            if b: _lbl((x1+x2)/2, hy+2, b)
            if a: _lbl(x1+4, (hy+yd)/2, a, "start")

        elif shape == "U":
            xl = m+10;  xr = SW-m-10;  yt = SH-4;  yb = fs+4
            d.add(Line(xl, yt, xr, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl, yt, xl, yb, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr, yt, xr, yb, strokeWidth=lw, strokeColor=_BLACK))
            if a: _lbl(xl-3, (yt+yb)/2, a, "end")
            if b: _lbl((xl+xr)/2, 2, b)

        elif shape == "Hoop":
            xl = m+6;  xr = SW*0.60;  yt = SH-5;  yb = fs+3;  xe = SW-m-8
            d.add(Line(xl, yb, xr, yb, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl, yb, xl, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr, yb, xr, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl, yt, xe, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xe, yt, xe, yt-12, strokeWidth=lw, strokeColor=_BLACK))
            if b: _lbl(xl-2, (yt+yb)/2, b, "end")
            if c: _lbl((xl+xr)/2, 1, c)

        elif shape == "Rect":
            lx=m+4; rx=SW-m-4; by=fs+4; ty=SH-4
            d.add(Rect(lx, by, rx-lx, ty-by,
                       strokeWidth=lw, strokeColor=_BLACK, fillColor=_WHITE))
            if a: _lbl((lx+rx)/2, 2, a)
            if b: _lbl(rx+3, (by+ty)/2, b, "start")

        elif shape == "Rng":
            cx=SW/2; cy=SH/2+fs/2; r=min(SW,SH)/2-m
            d.add(Circle(cx, cy, r,
                         strokeWidth=lw, strokeColor=_BLACK, fillColor=_WHITE))
            if a: _lbl(cx, cy-fs/2, a)

        elif shape == "C":
            xl=m+4; xr=SW-m-10; yt=SH-4; yb=fs+2; R=7.0
            d.add(Line(xl, yt, xr-R, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr-R, yt, xr, yt-R, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr, yt-R, xr, yb, strokeWidth=lw, strokeColor=_BLACK))
            if b: _lbl((xl+xr)/2, yt+2, b)
            if a: _lbl(xr+2, (yt+yb)/2, a, "start")
            if g: _lbl(xr-R-1, yt-R-1, f"R={g}", "end")

        elif shape == "S":
            xl_s=m+12; xr_s=SW-m-12; ytop=SH-5
            yk=ytop-13; yb=yk-9; lx=xl_s-9; rx=xr_s+9
            d.add(Line(xl_s, ytop, xr_s, ytop, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr_s, ytop, xr_s, yk,   strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr_s, yk,   rx,   yb,   strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl_s, ytop, xl_s, yk,   strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl_s, yk,   lx,   yb,   strokeWidth=lw, strokeColor=_BLACK))
            if b: _lbl((xl_s+xr_s)/2, ytop+2, b)
            if a: _lbl(xl_s-2, (ytop+yk)/2, a, "end")
            if dd: _lbl(xr_s+2, (yk+yb)/2, dd, "start")

        elif shape in ("S6", "T14"):
            # Inlet hoops — same sketch as Hoop
            xl=m+6; xr=SW*0.55; yt=SH-5; yb=fs+3; xe=SW-m-8
            d.add(Line(xl, yb, xr, yb, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl, yb, xl, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xr, yb, xr, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xl, yt, xe, yt, strokeWidth=lw, strokeColor=_BLACK))
            d.add(Line(xe, yt, xe, yt-12, strokeWidth=lw, strokeColor=_BLACK))
            if b: _lbl(xl-2, (yt+yb)/2, b, "end")
            if c: _lbl((xl+xr)/2, 1, c)

        else:  # fallback straight
            y = SH * 0.60
            d.add(Line(m, y, SW-m, y, strokeWidth=lw, strokeColor=_BLACK))
            if a: _lbl(SW/2, 2, a)

        return d

    # ── Paragraph styles ─────────────────────────────────────────────────────
    _S = getSampleStyleSheet()

    def _ps(name, font="Helvetica", size=8, color=_BLACK, align=0, bold=False, leading=10):
        fn = "Helvetica-Bold" if bold else font
        return ParagraphStyle(name, parent=_S["Normal"],
                              fontName=fn, fontSize=size,
                              textColor=color, alignment=align, leading=leading)

    # Header block styles
    co_info_s  = _ps("co_info",  size=7,   leading=10)
    title_s    = _ps("title",    size=11,  color=_WHITE, align=1, bold=True, leading=14)
    sub_s      = _ps("sub",      size=8,   color=rc.HexColor("#bbbbbb"), align=1, bold=True)
    fld_lbl_s  = _ps("fld_lbl", size=6.5, color=rc.HexColor("#555555"), bold=True, leading=8)
    fld_val_s  = _ps("fld_val", size=8.5, leading=11)

    # Dim-used block styles
    b8  = _ps("b8",  bold=True, size=8)
    n8  = _ps("n8",  size=8,    leading=11)
    b8w = _ps("b8w", bold=True, size=8, color=_WHITE)

    # Barlist cell styles
    hdr_c  = _ps("hdr_c",  bold=True, size=7.5, color=_WHITE, align=1)   # col header centred
    cell_c = _ps("cell_c", size=8,    align=1, leading=10)                # centred data
    cell_b = _ps("cell_b", bold=True, size=8, align=1, leading=10)        # bold centred (mark/qty/size)
    cell_l = _ps("cell_l", size=7.5,  leading=10)                         # left-aligned notes

    # ── Document ─────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(letter),
        leftMargin=0.5*inch, rightMargin=0.5*inch,
        topMargin=0.5*inch,  bottomMargin=0.5*inch,
    )
    elems = []

    # ── Page header ──────────────────────────────────────────────────────────
    ji      = job_info or {}
    project = ji.get("Project") or ""
    job_num = ji.get("Job #")   or ""
    dtlr    = ji.get("Detailer") or ""
    today   = str(ji.get("Date") or date.today())

    # Col 1 – company info
    logo_box = Table(
        [[Paragraph("COMPANY<br/>LOGO",
                    _ps("logo", size=8, color=_MID, align=1, bold=True))]],
        colWidths=[1.1*inch], rowHeights=[0.55*inch],
    )
    logo_box.setStyle(TableStyle([
        ("BOX",        (0,0),(-1,-1), 1.0, _MID),
        ("VALIGN",     (0,0),(-1,-1), "MIDDLE"),
        ("ALIGN",      (0,0),(-1,-1), "CENTRE"),
        ("BACKGROUND", (0,0),(-1,-1), rc.HexColor("#f8f8f8")),
    ]))
    co_info_p = Paragraph(
        "<b>[Company Name]</b><br/>[Street Address]<br/>[City, State ZIP]<br/>"
        "Ph: [Phone]  |  [Email]", co_info_s,
    )
    col1 = Table([[logo_box, co_info_p]], colWidths=[1.15*inch, 1.85*inch])
    col1.setStyle(TableStyle([
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(-1,-1), 0),
        ("RIGHTPADDING",  (0,0),(-1,-1), 4),
        ("TOPPADDING",    (0,0),(-1,-1), 0),
        ("BOTTOMPADDING", (0,0),(-1,-1), 0),
    ]))

    # Col 2 – title block
    title_tbl = Table(
        [[Paragraph("REINFORCING STEEL BAR LIST", title_s)],
         [Paragraph(template_name.upper(), sub_s)]],
        colWidths=[4.5*inch], rowHeights=[0.38*inch, 0.22*inch],
    )
    title_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,-1), _ACCENT),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(-1,-1), 6),
        ("RIGHTPADDING",  (0,0),(-1,-1), 6),
        ("TOPPADDING",    (0,0),(0,0),   6),
        ("BOTTOMPADDING", (0,0),(0,0),   2),
        ("TOPPADDING",    (0,1),(0,1),   0),
        ("BOTTOMPADDING", (0,1),(0,1),   6),
    ]))

    # Col 3 – job fields
    def _field(lbl, val):
        return [Paragraph(lbl, fld_lbl_s), Paragraph(val or "—", fld_val_s)]

    info_tbl = Table(
        [_field("PROJECT",  project),
         _field("JOB #",    job_num),
         _field("DETAILER", dtlr),
         _field("DATE",     today),
         _field("SHEET",    "__ of __")],
        colWidths=[0.65*inch, 2.9*inch],
    )
    info_tbl.setStyle(TableStyle([
        ("GRID",          (0,0),(-1,-1), 0.4, _MID),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,0),(-1,-1), 2),
        ("BOTTOMPADDING", (0,0),(-1,-1), 2),
        ("LEFTPADDING",   (0,0),(-1,-1), 4),
        ("RIGHTPADDING",  (0,0),(-1,-1), 4),
        ("BACKGROUND",    (0,0),(0,-1),  rc.HexColor("#f0f0f0")),
    ]))

    hdr = Table(
        [[col1, title_tbl, info_tbl]],
        colWidths=[3.0*inch, 4.5*inch, 3.55*inch],
        rowHeights=[0.72*inch],
    )
    hdr.setStyle(TableStyle([
        ("BOX",           (0,0),(-1,-1), 1.2, _BLACK),
        ("LINEBEFORE",    (1,0),(1,-1),  0.8, _BLACK),
        ("LINEBEFORE",    (2,0),(2,-1),  0.8, _BLACK),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(0,-1),  6),
        ("RIGHTPADDING",  (0,0),(0,-1),  4),
        ("LEFTPADDING",   (1,0),(2,-1),  0),
        ("RIGHTPADDING",  (1,0),(1,-1),  0),
        ("TOPPADDING",    (0,0),(-1,-1), 4),
        ("BOTTOMPADDING", (0,0),(-1,-1), 4),
    ]))
    elems.append(hdr)
    elems.append(Spacer(1, 0.1*inch))

    # ── Dimensions Used + diagram ─────────────────────────────────────────────
    if params_raw and template:
        entries = []
        for f in template.inputs:
            val = params_raw.get(f.name)
            if val is None:
                continue
            lbl = f.label or f.name.replace("_", " ").title()
            fv  = f"{val:g}" if isinstance(val, float) else str(val)
            entries.append((lbl, fv))

        if entries:
            half  = (len(entries) + 1) // 2
            col_a = entries[:half]
            col_b = entries[half:]
            while len(col_b) < len(col_a):
                col_b.append(("", ""))

            dim_rows = [[Paragraph("DIMENSIONS USED", b8w), "", "", ""]]
            for (la, va), (lb, vb) in zip(col_a, col_b):
                dim_rows.append([
                    Paragraph(la, b8), Paragraph(va, n8),
                    Paragraph(lb, b8), Paragraph(vb, n8),
                ])
            n_data = len(dim_rows) - 1

            _diag_png = diagram_gen.get_diagram_live(template_name, params_raw or {})
            dim_cw = [1.6*inch, 0.9*inch, 1.6*inch, 0.9*inch] if _diag_png \
                     else [3.0*inch, 2.0*inch, 3.0*inch, 2.0*inch]
            dim_tbl = Table(dim_rows, colWidths=dim_cw)

            sc = [
                ("SPAN",          (0,0),(-1,0)),
                ("BACKGROUND",    (0,0),(-1,0), _ACCENT),
                ("TEXTCOLOR",     (0,0),(-1,0), _WHITE),
                ("TOPPADDING",    (0,0),(-1,0), 4),
                ("BOTTOMPADDING", (0,0),(-1,0), 4),
                ("LEFTPADDING",   (0,0),(-1,0), 8),
                ("GRID",          (0,1),(-1,-1), 0.4, _MID),
                ("TOPPADDING",    (0,1),(-1,-1), 2),
                ("BOTTOMPADDING", (0,1),(-1,-1), 2),
                ("LEFTPADDING",   (0,1),(-1,-1), 6),
                ("FONTSIZE",      (0,0),(-1,-1), 8),
                ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
            ]
            for i in range(1, n_data+1):
                if i % 2 == 0:
                    sc.append(("BACKGROUND", (0,i),(-1,i), _STRIPE))
            dim_tbl.setStyle(TableStyle(sc))

            if _diag_png:
                rl_img = RLImage(io.BytesIO(_diag_png), width=4.8*inch, height=3.2*inch)
                side = Table([[dim_tbl, rl_img]], colWidths=[5.0*inch, 5.0*inch])
                side.setStyle(TableStyle([
                    ("VALIGN",        (0,0),(-1,-1), "TOP"),
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                    ("TOPPADDING",    (0,0),(-1,-1), 0),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 0),
                ]))
                elems.append(side)
            else:
                elems.append(dim_tbl)

            elems.append(Spacer(1, 0.1*inch))

    # ── Barlist table ─────────────────────────────────────────────────────────
    # Columns (10.0" total):
    #  Mark  Qty  Size  Shape  Length  Bend#  A     B     C     D     G     Notes
    #  0.45  0.35 0.35  1.55   0.65   0.35  0.40  0.40  0.40  0.40  0.40  4.30
    ROW_H = 0.55 * inch
    HDR_H = 0.28 * inch
    col_w = [
        0.45*inch, 0.35*inch, 0.35*inch, 1.55*inch, 0.65*inch,
        0.35*inch, 0.40*inch, 0.40*inch, 0.40*inch, 0.40*inch, 0.40*inch, 4.30*inch,
    ]

    bar_hdr = [
        Paragraph("MARK",   hdr_c),
        Paragraph("QTY",    hdr_c),
        Paragraph("SIZE",   hdr_c),
        Paragraph("SHAPE",  hdr_c),
        Paragraph("LENGTH", hdr_c),
        Paragraph("BEND#",  hdr_c),
        Paragraph("A",      hdr_c),
        Paragraph("B",      hdr_c),
        Paragraph("C",      hdr_c),
        Paragraph("D",      hdr_c),
        Paragraph("G",      hdr_c),
        Paragraph("NOTES",  hdr_c),
    ]
    bar_rows    = [bar_hdr]
    row_heights = [HDR_H]

    for bar in bars:
        bar_rows.append([
            Paragraph(bar.mark or "",                   cell_b),
            Paragraph(str(bar.qty),                     cell_b),
            Paragraph(bar.size,                         cell_b),
            _sketch(bar),
            Paragraph(bar.length_ft_in,                 cell_c),
            Paragraph(bar.bend_type or "",              cell_c),
            Paragraph(_fdim(bar.leg_a_in),              cell_c),
            Paragraph(_fdim(bar.leg_b_in),              cell_c),
            Paragraph(_fdim(bar.leg_c_in),              cell_c),
            Paragraph(_fdim(bar.leg_d_in),              cell_c),
            Paragraph(_fdim(bar.leg_g_in),              cell_c),
            Paragraph(bar.notes or "",                  cell_l),
        ])
        row_heights.append(ROW_H)

    bar_tbl = Table(bar_rows, colWidths=col_w,
                    rowHeights=row_heights, repeatRows=1)
    bs = [
        # Header
        ("BACKGROUND",    (0,0), (-1, 0), _ACCENT),
        ("TEXTCOLOR",     (0,0), (-1, 0), _WHITE),
        ("TOPPADDING",    (0,0), (-1, 0), 5),
        ("BOTTOMPADDING", (0,0), (-1, 0), 5),
        # Data rows
        ("FONTSIZE",      (0,0), (-1,-1), 8),
        ("GRID",          (0,0), (-1,-1), 0.35, _MID),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,1), (-1,-1), 3),
        ("BOTTOMPADDING", (0,1), (-1,-1), 3),
        ("LEFTPADDING",   (0,0), (-1,-1), 3),
        ("RIGHTPADDING",  (0,0), (-1,-1), 3),
        # Accent vertical dividers
        ("LINEAFTER",     (2, 0), (2, -1), 0.8, rc.HexColor("#555555")),  # after Size
        ("LINEAFTER",     (4, 0), (4, -1), 0.8, rc.HexColor("#555555")),  # after Length
        ("LINEAFTER",     (5, 0), (5, -1), 0.8, rc.HexColor("#555555")),  # after Bend#
        ("LINEAFTER",    (10, 0),(10, -1), 1.2, _BLACK),                  # after G → notes
        # Outer box
        ("BOX",           (0,0), (-1,-1), 1.0, _BLACK),
    ]
    for i in range(1, len(bars)+1):
        if bars[i-1].review_flag:
            bs.append(("BACKGROUND", (0,i), (-1,i), _WARN))
        elif i % 2 == 0:
            bs.append(("BACKGROUND", (0,i), (-1,i), _STRIPE))
    bar_tbl.setStyle(TableStyle(bs))
    elems.append(bar_tbl)
    elems.append(Spacer(1, 0.12*inch))

    # ── Material Takeoff ─────────────────────────────────────────────────────
    weight_lb = barlist_total_weight_lb(bars)
    sz_qty: dict = _dd(int)
    sz_lf:  dict = _dd(float)
    sz_wt:  dict = _dd(float)
    for _b in bars:
        sz_qty[_b.size] += _b.qty
        sz_lf[_b.size]  += (_b.length_in / 12.0) * _b.qty
        sz_wt[_b.size]  += _WLBFT.get(_b.size, 0.0) * (_b.length_in / 12.0) * _b.qty
    sorted_sz  = sorted(sz_wt.keys(), key=lambda s: int(s.lstrip("#")))
    total_qty  = sum(sz_qty.values())
    total_lf   = sum(sz_lf.values())

    wt_rows = [
        [Paragraph("MATERIAL TAKEOFF", b8w), "", "", "", ""],
        [Paragraph("<b>Size</b>",        b8w),
         Paragraph("<b>Qty (bars)</b>",  b8w),
         Paragraph("<b>Lin. Ft</b>",     b8w),
         Paragraph("<b>Weight (lb)</b>", b8w),
         Paragraph("<b>Tons</b>",        b8w)],
    ]
    for _s in sorted_sz:
        wt_rows.append([
            Paragraph(_s,                          n8),
            Paragraph(f"{sz_qty[_s]:,}",           n8),
            Paragraph(f"{sz_lf[_s]:,.1f}",         n8),
            Paragraph(f"{sz_wt[_s]:,.1f}",         n8),
            Paragraph(f"{sz_wt[_s]/2000:,.4f}",    n8),
        ])
    wt_rows.append([
        Paragraph("<b>TOTAL</b>",                   b8),
        Paragraph(f"<b>{total_qty:,}</b>",          b8),
        Paragraph(f"<b>{total_lf:,.1f}</b>",        b8),
        Paragraph(f"<b>{weight_lb:,.1f}</b>",       b8),
        Paragraph(f"<b>{weight_lb/2000:,.4f}</b>",  b8),
    ])

    n_data = len(wt_rows) - 2
    wt_tbl = Table(wt_rows, colWidths=[0.75*inch, 1.0*inch, 1.0*inch, 1.2*inch, 0.9*inch])
    ws = [
        ("SPAN",          (0, 0),(-1, 0)),
        ("BACKGROUND",    (0, 0),(-1, 0), _DARK),
        ("TEXTCOLOR",     (0, 0),(-1, 0), _WHITE),
        ("TOPPADDING",    (0, 0),(-1, 0), 4),
        ("BOTTOMPADDING", (0, 0),(-1, 0), 4),
        ("LEFTPADDING",   (0, 0),(-1, 0), 8),
        ("BACKGROUND",    (0, 1),(-1, 1), _ACCENT),
        ("TEXTCOLOR",     (0, 1),(-1, 1), _WHITE),
        ("FONTSIZE",      (0, 0),(-1,-1), 8),
        ("GRID",          (0, 1),(-1,-1), 0.4, _MID),
        ("VALIGN",        (0, 0),(-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0, 1),(-1,-1), 2),
        ("BOTTOMPADDING", (0, 1),(-1,-1), 2),
        ("LEFTPADDING",   (0, 1),(-1,-1), 4),
        ("RIGHTPADDING",  (0, 0),(-1,-1), 4),
        ("BOX",           (0,-1),(-1,-1), 1.0, _BLACK),
        ("ALIGN",         (1, 2),(-1,-1), "RIGHT"),
    ]
    for i in range(2, 2+n_data):
        if i % 2 == 0:
            ws.append(("BACKGROUND", (0,i),(-1,i), _STRIPE))
    wt_tbl.setStyle(TableStyle(ws))
    elems.append(KeepTogether(wt_tbl))

    doc.build(elems)
    return buf.getvalue()
