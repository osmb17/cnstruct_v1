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
    from reportlab.graphics.shapes import Drawing, Line, Rect, Circle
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
    # Mirror the SVG shapes from _bar_shape_svg() in app.py exactly.
    # SVG canvas: W=92, H=54.  ReportLab canvas: SW×SH (y-up, origin bottom-left).
    import math as _math
    from pathlib import Path as _Path

    _SHAPES_DIR = _Path(__file__).parent.parent / "static" / "shapes"

    def _sketch(bar):
        SW, SH = 1.50 * inch, 0.52 * inch
        shape = (bar.shape or "Str").strip()

        # ── S6 / T14: use hand-drawn PNGs from static/shapes/ ────────────────
        if shape in ("S6", "T14"):
            png_file = _SHAPES_DIR / ("s6.png" if shape == "S6" else "t14.png")
            if png_file.exists():
                return RLImage(str(png_file), width=SW, height=SH)

        # ── All other shapes: ReportLab Drawing mirroring app SVG ────────────
        SVG_W, SVG_H = 92.0, 54.0
        lw = 2.0
        m  = 9.0

        # Coordinate transforms: SVG → ReportLab (flip Y)
        def tx(x):  return x * (SW / SVG_W)
        def ty(y):  return SH - y * (SH / SVG_H)

        def _ln(d, x1, y1, x2, y2):
            d.add(Line(tx(x1), ty(y1), tx(x2), ty(y2),
                       strokeWidth=lw, strokeColor=_BLACK,
                       strokeLineCap=1, strokeLineJoin=1))

        def _arc_polyline(d, cx, cy, r, a0_deg, a1_deg, n=10):
            """Approximate SVG arc as polyline (handles coord flip)."""
            pts = []
            for i in range(n + 1):
                a = _math.radians(a0_deg + i * (a1_deg - a0_deg) / n)
                pts.append((tx(cx + r * _math.cos(a)),
                            ty(cy + r * _math.sin(a))))
            from reportlab.graphics.shapes import PolyLine as _PL
            d.add(_PL([c for p in pts for c in p],
                      strokeWidth=lw, strokeColor=_BLACK,
                      strokeLineCap=1, strokeLineJoin=1))

        d = Drawing(SW, SH)

        if shape == "Str":
            y = SVG_H * 0.44
            _ln(d, m, y, SVG_W - m, y)

        elif shape in ("L", "Hook"):
            yt = SVG_H * 0.35
            _ln(d, m, yt, SVG_W - m, yt)
            _ln(d, m, yt, m, SVG_H - m)

        elif shape == "U":
            xl, xr = m + 6, SVG_W - m - 6
            yt, yb = m + 4, SVG_H - m
            _ln(d, xl, yt, xr, yt)
            _ln(d, xl, yt, xl, yb)
            _ln(d, xr, yt, xr, yb)

        elif shape == "C":
            R  = 16.0
            xl = m + 3
            xr = SVG_W - m - 4
            yt = m + 2
            yb = SVG_H - m - 3
            _ln(d, xl, yt, xr - R, yt)
            _arc_polyline(d, xr - R, yt + R, R, 270, 360)
            _ln(d, xr, yt + R, xr, yb)

        elif shape == "S":
            xl  = m + 19;  xr  = SVG_W - m - 19
            yt  = m + 5;   yk  = yt + 19
            lx  = xl + 12; rx  = xr + 12
            yb  = yk + 12
            _ln(d, xl, yt, xr, yt)
            _ln(d, xr, yt, xr, yk)
            _ln(d, xr, yk, rx, yb)
            _ln(d, xl, yt, xl, yk)
            _ln(d, xl, yk, lx, yb)

        elif shape == "Hoop":
            xl    = m + 6
            xr    = SVG_W * 0.60
            yt    = m + 5
            yb    = SVG_H - m - 5
            x_ext = xr + 16
            gap   = 7
            _ln(d, xl, yt, x_ext, yt)
            _ln(d, xl, yt, xl, yb)
            _ln(d, xl, yb, xr, yb)
            _ln(d, xr, yb, xr, yt + gap)
            _ln(d, x_ext, yt, x_ext, yt + 12)

        elif shape == "Rect":
            xl, xr = m + 4, SVG_W - m - 4
            yt, yb = m + 6, SVG_H - m - 6
            _ln(d, xl, yt, xr, yt)
            _ln(d, xr, yt, xr, yb)
            _ln(d, xr, yb, xl, yb)
            _ln(d, xl, yb, xl, yt)

        elif shape == "Rng":
            cx = SVG_W / 2;  cy = SVG_H / 2
            r  = min(SVG_W, SVG_H) / 2 - m
            d.add(Circle(tx(cx), ty(cy), r * (SW / SVG_W),
                         strokeWidth=lw, strokeColor=_BLACK, fillColor=_WHITE))

        else:  # fallback straight
            y = SVG_H * 0.44
            _ln(d, m, y, SVG_W - m, y)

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
    hdr_c  = _ps("hdr_c",  bold=True, size=7.0, color=_WHITE, align=1)   # col header centred
    cell_c = _ps("cell_c", size=7.5,  align=1, leading=10)                # centred data
    cell_b = _ps("cell_b", bold=True, size=7.5, align=1, leading=10)      # bold centred (mark/qty/size)
    cell_l = _ps("cell_l", size=7.0,  leading=9)                          # left-aligned notes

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
    # 16 columns (10.0" total):
    #  Mark  Qty  Size  Shape  Length Bend#  A     B     C     D     E     F     G     O     R     Notes
    #  0.42  0.33 0.38  1.50   0.58  0.44  0.38  0.38  0.38  0.38  0.38  0.38  0.38  0.38  0.38  2.93
    ROW_H = 0.52 * inch
    HDR_H = 0.33 * inch
    col_w = [
        0.42*inch, 0.33*inch, 0.38*inch, 1.50*inch, 0.58*inch, 0.44*inch,
        0.38*inch, 0.38*inch, 0.38*inch, 0.38*inch, 0.38*inch, 0.38*inch,
        0.38*inch, 0.38*inch, 0.38*inch, 2.93*inch,
    ]

    bar_hdr = [
        Paragraph("MARK",   hdr_c),
        Paragraph("QTY",    hdr_c),
        Paragraph("SIZE",   hdr_c),
        Paragraph("SHAPE",  hdr_c),
        Paragraph("LENGTH", hdr_c),
        Paragraph("BND#",   hdr_c),
        Paragraph("A",      hdr_c),
        Paragraph("B",      hdr_c),
        Paragraph("C",      hdr_c),
        Paragraph("D",      hdr_c),
        Paragraph("E",      hdr_c),
        Paragraph("F",      hdr_c),
        Paragraph("G",      hdr_c),
        Paragraph("O",      hdr_c),
        Paragraph("R",      hdr_c),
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
            Paragraph(_fdim(bar.leg_e_in),              cell_c),
            Paragraph(_fdim(bar.leg_f_in),              cell_c),
            Paragraph(_fdim(bar.leg_g_in),              cell_c),
            Paragraph(_fdim(bar.leg_o_in),              cell_c),
            Paragraph(_fdim(bar.leg_r_in),              cell_c),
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
        ("LINEAFTER",     (2,  0), (2,  -1), 0.8, rc.HexColor("#555555")),  # after Size
        ("LINEAFTER",     (4,  0), (4,  -1), 0.8, rc.HexColor("#555555")),  # after Length
        ("LINEAFTER",     (5,  0), (5,  -1), 0.8, rc.HexColor("#555555")),  # after BND#
        ("LINEAFTER",     (14, 0), (14, -1), 1.2, _BLACK),                  # after R → Notes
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
