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
    _BLACK   = rc.black
    _WHITE   = rc.white
    _STRIPE  = rc.HexColor("#f5f6f8")   # subtle blue-grey tint on alternating rows
    _MID     = rc.HexColor("#cccccc")
    _LITE    = rc.HexColor("#e8e9eb")   # light rule lines
    _DARK    = rc.HexColor("#333333")
    _WARN    = rc.HexColor("#fff3cd")
    _ACCENT  = rc.HexColor("#1a1d23")   # near-black header
    _ACCENT2 = rc.HexColor("#2c3340")   # slightly lighter for sub-headers
    _RULE    = rc.HexColor("#4a5568")   # medium rule for accent dividers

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
        """Full ft-in label for table cells: 81 → \"6'-9\""""
        if not v:
            return ""
        ft = int(v // 12)
        ins = round(v % 12)
        if ins >= 12:
            ft += 1; ins = 0
        return f"{ft}'-{ins}\""

    # ── Bar shape sketch ──────────────────────────────────────────────────────
    import math as _math
    from pathlib import Path as _Path

    _SHAPES_DIR = _Path(__file__).parent.parent / "static" / "shapes"

    def _sketch(bar):
        SW, SH = 1.52 * inch, 0.58 * inch
        shape = (bar.shape or "Str").strip()

        # ── S6 / T14: use hand-drawn PNGs from static/shapes/ ────────────────
        if shape in ("S6", "T14"):
            png_file = _SHAPES_DIR / ("s6.png" if shape == "S6" else "t14.png")
            if png_file.exists():
                return RLImage(str(png_file), width=SW, height=SH)

        # ── All other shapes: ReportLab Drawing mirroring app SVG ────────────
        SVG_W, SVG_H = 92.0, 54.0
        lw = 2.2
        m  = 9.0

        def tx(x):  return x * (SW / SVG_W)
        def ty(y):  return SH - y * (SH / SVG_H)

        def _ln(d, x1, y1, x2, y2):
            d.add(Line(tx(x1), ty(y1), tx(x2), ty(y2),
                       strokeWidth=lw, strokeColor=_BLACK,
                       strokeLineCap=1, strokeLineJoin=1))

        def _arc_polyline(d, cx, cy, r, a0_deg, a1_deg, n=10):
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

        else:
            y = SVG_H * 0.44
            _ln(d, m, y, SVG_W - m, y)

        return d

    # ── Paragraph styles ─────────────────────────────────────────────────────
    _S = getSampleStyleSheet()

    def _ps(name, font="Helvetica", size=8, color=_BLACK, align=0,
            bold=False, leading=None, space_before=0, space_after=0):
        fn = "Helvetica-Bold" if bold else font
        ld = leading if leading is not None else max(size + 2, 10)
        return ParagraphStyle(name, parent=_S["Normal"],
                              fontName=fn, fontSize=size,
                              textColor=color, alignment=align,
                              leading=ld, spaceBefore=space_before,
                              spaceAfter=space_after)

    # Header block styles
    co_info_s  = _ps("co_info",  size=8,   leading=12)
    title_s    = _ps("title",    size=13,  color=_WHITE, align=1, bold=True, leading=17)
    sub_s      = _ps("sub",      size=9,   color=rc.HexColor("#aab4c2"), align=1, bold=True)
    fld_lbl_s  = _ps("fld_lbl", size=7,   color=rc.HexColor("#777777"), bold=True, leading=9)
    fld_val_s  = _ps("fld_val", size=9,   leading=13)

    # Dim-used block styles
    b8  = _ps("b8",  bold=True, size=8.5, leading=11)
    n8  = _ps("n8",  size=8.5,  leading=11)
    b8w = _ps("b8w", bold=True, size=8.5, color=_WHITE, leading=11)

    # Barlist cell styles
    hdr_c  = _ps("hdr_c",  bold=True, size=7.5, color=_WHITE, align=1, leading=9)
    cell_c = _ps("cell_c", size=8,    align=1, leading=11)
    cell_b = _ps("cell_b", bold=True, size=8,   align=1, leading=11)
    cell_l = _ps("cell_l", size=8,    leading=11)

    # ── Document ─────────────────────────────────────────────────────────────
    # Landscape letter = 11.0" × 8.5".  Margins 0.5" each side → 10.0" usable.
    PAGE_W = 10.0 * inch
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(letter),
        leftMargin=0.5*inch, rightMargin=0.5*inch,
        topMargin=0.5*inch,  bottomMargin=0.5*inch,
    )
    elems = []

    # ── Page header (10.0" wide × 1.05" tall) ────────────────────────────────
    # Layout: [Logo+Company 2.80"] | [Title 4.10"] | [Job fields 3.10"]
    ji      = job_info or {}
    project = ji.get("Project") or ""
    job_num = ji.get("Job #")   or ""
    dtlr    = ji.get("Detailer") or ""
    today   = str(ji.get("Date") or date.today())

    # ── Col 1: logo box (1.0") + company info (1.55") side by side ────────────
    logo_box = Table(
        [[Paragraph("COMPANY<br/>LOGO",
                    _ps("logo", size=8, color=_MID, align=1, bold=True))]],
        colWidths=[1.0*inch],
    )
    logo_box.setStyle(TableStyle([
        ("BOX",        (0,0),(-1,-1), 0.8, _MID),
        ("VALIGN",     (0,0),(-1,-1), "MIDDLE"),
        ("ALIGN",      (0,0),(-1,-1), "CENTRE"),
        ("BACKGROUND", (0,0),(-1,-1), rc.HexColor("#f4f5f6")),
        ("TOPPADDING",    (0,0),(-1,-1), 14),
        ("BOTTOMPADDING", (0,0),(-1,-1), 14),
    ]))

    co_info_p = Paragraph(
        "<b>[Company Name]</b><br/>[Street Address]<br/>[City, State ZIP]<br/>"
        "Ph: [Phone]  |  [Email]", co_info_s,
    )
    col1 = Table([[logo_box, co_info_p]], colWidths=[1.05*inch, 1.55*inch])
    col1.setStyle(TableStyle([
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(-1,-1), 0),
        ("RIGHTPADDING",  (1,0),(1,0),   6),
        ("TOPPADDING",    (0,0),(-1,-1), 8),
        ("BOTTOMPADDING", (0,0),(-1,-1), 8),
    ]))

    # ── Col 2: dark title block (auto-height, vertically centred) ────────────
    title_tbl = Table(
        [[Paragraph("REINFORCING STEEL BAR LIST", title_s)],
         [Paragraph(template_name.upper(), sub_s)]],
        colWidths=[4.30*inch],
    )
    title_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0,0),(-1,-1), _ACCENT),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("ALIGN",         (0,0),(-1,-1), "CENTRE"),
        ("LEFTPADDING",   (0,0),(-1,-1), 8),
        ("RIGHTPADDING",  (0,0),(-1,-1), 8),
        ("TOPPADDING",    (0,0),(0,0),   14),
        ("BOTTOMPADDING", (0,0),(0,0),   4),
        ("TOPPADDING",    (0,1),(0,1),   4),
        ("BOTTOMPADDING", (0,1),(0,1),   14),
    ]))

    # ── Col 3: job info table (label | value) ────────────────────────────────
    def _field(lbl, val):
        return [Paragraph(lbl, fld_lbl_s), Paragraph(val or "—", fld_val_s)]

    info_tbl = Table(
        [_field("PROJECT",  project),
         _field("JOB #",    job_num),
         _field("DETAILER", dtlr),
         _field("DATE",     today),
         _field("SHEET",    "__ of __")],
        colWidths=[0.70*inch, 2.60*inch],
    )
    info_tbl.setStyle(TableStyle([
        ("GRID",          (0,0),(-1,-1), 0.4, _LITE),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,0),(-1,-1), 5),
        ("BOTTOMPADDING", (0,0),(-1,-1), 5),
        ("LEFTPADDING",   (0,0),(-1,-1), 7),
        ("RIGHTPADDING",  (0,0),(-1,-1), 6),
        ("BACKGROUND",    (0,0),(0,-1),  rc.HexColor("#f0f2f4")),
    ]))

    # 2.60 + 4.30 + 3.10 = 10.00"   (no fixed rowHeights → header auto-sizes)
    hdr = Table(
        [[col1, title_tbl, info_tbl]],
        colWidths=[2.60*inch, 4.30*inch, 3.10*inch],
    )
    hdr.setStyle(TableStyle([
        ("BOX",           (0,0),(-1,-1), 1.2, _BLACK),
        ("LINEBEFORE",    (1,0),(1,0),   0.8, _DARK),
        ("LINEBEFORE",    (2,0),(2,0),   0.8, _DARK),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(0,0),   6),
        ("RIGHTPADDING",  (0,0),(0,0),   0),
        ("LEFTPADDING",   (1,0),(2,0),   0),
        ("RIGHTPADDING",  (1,0),(1,0),   0),
        ("TOPPADDING",    (0,0),(0,0),   0),
        ("BOTTOMPADDING", (0,0),(0,0),   0),
        ("TOPPADDING",    (2,0),(2,0),   0),
        ("BOTTOMPADDING", (2,0),(2,0),   0),
    ]))
    elems.append(hdr)
    elems.append(Spacer(1, 0.18*inch))

    # ── Dimensions Used (full width) + diagram (centered below) ──────────────
    # Layout: dims table spans full 10" in a 2-column style (label|val|label|val).
    # Diagram rendered centered below the dims block.
    if params_raw and template:
        # ── User inputs ──────────────────────────────────────────────────────
        entries = []
        for f in template.inputs:
            val = params_raw.get(f.name)
            if val is None:
                continue
            lbl = f.label or f.name.replace("_", " ").title()
            fv  = f"{val:g}" if isinstance(val, float) else str(val)
            entries.append((lbl, fv))

        # ── Computed geometry (run the first / geometry rule) ─────────────
        computed_entries = []
        try:
            from vistadetail.engine.rules import RULE_REGISTRY
            from vistadetail.engine.reasoning_logger import ReasoningLogger as _RL
            from vistadetail.engine.schema import fmt_inches as _fi
            _p  = template.parse_and_validate(params_raw)
            _lg = _RL(sheet=None)
            if template.rules:
                _gfn = RULE_REGISTRY.get(template.rules[0])
                if _gfn:
                    _gfn(_p, _lg)
            # Attrs that represent real geometry used in bar calculations
            _GEOM_LABELS = [
                ("x_ext_in",    "X — Exterior"),
                ("x_inside_in", "X — Interior"),
                ("y_ext_in",    "Y — Exterior"),
                ("y_inside_in", "Y — Interior"),
                ("h_adj",       "H Adjusted"),
                ("y_bar",       "Y Bar Length"),
                ("x_bar",       "X Bar Length"),
                ("gut_dim",     "Gut Dimension"),
                ("l1_in",       "L1 (Grate Opening)"),
                ("ab_bar_len",  "A/B Bar Length"),
                # G2 expanded extra
                ("x_exp_ext_in",   "X Expanded — Ext"),
                ("y_exp_ext_in",   "Y Expanded — Ext"),
                ("x_exp_inside_in","X Expanded — Int"),
            ]
            for attr, label in _GEOM_LABELS:
                v = getattr(_p, attr, None)
                if v is not None:
                    computed_entries.append((label, _fi(v)))
        except Exception:
            pass

        if entries:
            def _dim_section(row_list, style_list, entries_list, start_row, sub_hdr=None, sub_hdr_color=None):
                """Append rows + style commands for a section into row_list/style_list."""
                if sub_hdr:
                    row_list.append([Paragraph(sub_hdr, b8w), "", "", ""])
                    i = len(row_list) - 1
                    style_list += [
                        ("SPAN",          (0,i),(-1,i)),
                        ("BACKGROUND",    (0,i),(-1,i), sub_hdr_color or _ACCENT2),
                        ("TEXTCOLOR",     (0,i),(-1,i), _WHITE),
                        ("TOPPADDING",    (0,i),(-1,i), 5),
                        ("BOTTOMPADDING", (0,i),(-1,i), 5),
                        ("LEFTPADDING",   (0,i),(-1,i), 10),
                    ]
                half   = (len(entries_list) + 1) // 2
                col_a  = entries_list[:half]
                col_b  = entries_list[half:]
                while len(col_b) < len(col_a):
                    col_b.append(("", ""))
                for (la, va), (lb, vb) in zip(col_a, col_b):
                    row_list.append([
                        Paragraph(la, b8), Paragraph(va, n8),
                        Paragraph(lb, b8), Paragraph(vb, n8),
                    ])

            dim_rows = [[Paragraph("DIMENSIONS USED", b8w), "", "", ""]]
            sc = [
                ("SPAN",          (0,0),(-1,0)),
                ("BACKGROUND",    (0,0),(-1,0), _ACCENT),
                ("TEXTCOLOR",     (0,0),(-1,0), _WHITE),
                ("TOPPADDING",    (0,0),(-1,0), 7),
                ("BOTTOMPADDING", (0,0),(-1,0), 7),
                ("LEFTPADDING",   (0,0),(-1,0), 10),
                ("FONTSIZE",      (0,0),(-1,0), 9),
                ("BOX",           (0,0),(-1,-1), 0.8, _DARK),
                ("GRID",          (0,1),(-1,-1), 0.4, _LITE),
                ("TOPPADDING",    (0,1),(-1,-1), 5),
                ("BOTTOMPADDING", (0,1),(-1,-1), 5),
                ("LEFTPADDING",   (0,1),(-1,-1), 10),
                ("RIGHTPADDING",  (0,1),(-1,-1), 8),
                ("FONTSIZE",      (0,1),(-1,-1), 8.5),
                ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
                ("LINEAFTER",     (1,1),(1,-1),  0.8, _MID),
            ]

            # Inputs section (no sub-header — sits directly below main header)
            _dim_section(dim_rows, sc, entries, 1)
            # Computed geometry section
            if computed_entries:
                _dim_section(dim_rows, sc, computed_entries, len(dim_rows),
                             sub_hdr="COMPUTED GEOMETRY", sub_hdr_color=_ACCENT2)

            # Alternating stripes on data rows (skip header and sub-header rows)
            sub_hdr_rows = {i for i,(r,*_) in enumerate(dim_rows)
                            if isinstance(r, Paragraph)
                            and r.text in ("DIMENSIONS USED", "COMPUTED GEOMETRY")}
            data_idx = [i for i in range(1, len(dim_rows)) if i not in sub_hdr_rows]
            for n, i in enumerate(data_idx):
                if n % 2 == 1:
                    sc.append(("BACKGROUND", (0,i),(-1,i), _STRIPE))

            dim_row_h = [0.30*inch] * len(dim_rows)
            dim_tbl = Table(dim_rows,
                            colWidths=[2.80*inch, 2.20*inch, 2.80*inch, 2.20*inch],
                            rowHeights=dim_row_h)
            dim_tbl.setStyle(TableStyle(sc))
            elems.append(dim_tbl)

            # Diagram: centered, large
            _diag_png = diagram_gen.get_diagram_live(template_name, params_raw or {})
            if _diag_png:
                elems.append(Spacer(1, 0.14*inch))
                # Read actual PNG pixel dimensions and scale proportionally.
                # Caps: max 6.5" wide, max 5.2" tall — whichever axis hits first.
                import struct as _struct
                _raw = _diag_png
                _png_w = _png_h = None
                if _raw[:8] == b'\x89PNG\r\n\x1a\n':
                    _png_w = _struct.unpack('>I', _raw[16:20])[0]
                    _png_h = _struct.unpack('>I', _raw[20:24])[0]
                MAX_W = 6.5 * inch
                MAX_H = 5.2 * inch
                if _png_w and _png_h:
                    ratio = _png_w / _png_h
                    DIAG_W = min(MAX_W, MAX_H * ratio)
                    DIAG_H = DIAG_W / ratio
                else:
                    DIAG_W, DIAG_H = MAX_W, MAX_H
                rl_img = RLImage(io.BytesIO(_diag_png), width=DIAG_W, height=DIAG_H)
                # Center by wrapping in a full-width table with padding on each side
                pad = (PAGE_W - DIAG_W) / 2
                diag_wrap = Table([[rl_img]],
                                  colWidths=[DIAG_W])
                diag_wrap.setStyle(TableStyle([
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                    ("TOPPADDING",    (0,0),(-1,-1), 0),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 0),
                    ("ALIGN",         (0,0),(-1,-1), "CENTRE"),
                ]))
                outer = Table([[diag_wrap]],
                              colWidths=[PAGE_W])
                outer.setStyle(TableStyle([
                    ("ALIGN",         (0,0),(-1,-1), "CENTRE"),
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                    ("TOPPADDING",    (0,0),(-1,-1), 0),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 0),
                ]))
                elems.append(outer)

            elems.append(Spacer(1, 0.20*inch))

    # ── Barlist table ─────────────────────────────────────────────────────────
    # 15 columns fitting 11.0" usable width (0.55" margins each side). Dimension
    # columns match the on-screen barlist: A B C D G J K O.
    #  Mark  Qty  Size  Shape  Length Bend#  A    B    C    D    G    J    K    O    Notes
    ROW_H = 0.65 * inch   # generous row height — shapes breathe, data is scannable
    HDR_H = 0.36 * inch

    # Column order matches the on-screen barlist exactly:
    #  Mark  Size  Qty  Length  Shape  Bend#  A  B  C  D  G  J  K  O  Notes
    col_w = [
        0.44*inch,   # Mark
        0.40*inch,   # Size
        0.36*inch,   # Qty
        0.60*inch,   # Length
        1.52*inch,   # Shape
        0.46*inch,   # BND#
        0.40*inch,   # A
        0.40*inch,   # B
        0.40*inch,   # C
        0.40*inch,   # D
        0.40*inch,   # G
        0.40*inch,   # J
        0.40*inch,   # K
        0.40*inch,   # O
        3.22*inch,   # Notes
    ]
    # Total: 0.44+0.40+0.36+0.60+1.52+0.46 + 0.40×8 + 3.22 = 10.20 → fits 11.0"

    bar_hdr = [
        Paragraph("MARK",   hdr_c),
        Paragraph("SIZE",   hdr_c),
        Paragraph("QTY",    hdr_c),
        Paragraph("LENGTH", hdr_c),
        Paragraph("SHAPE",  hdr_c),
        Paragraph("BND#",   hdr_c),
        Paragraph("A",      hdr_c),
        Paragraph("B",      hdr_c),
        Paragraph("C",      hdr_c),
        Paragraph("D",      hdr_c),
        Paragraph("G",      hdr_c),
        Paragraph("J",      hdr_c),
        Paragraph("K",      hdr_c),
        Paragraph("O",      hdr_c),
        Paragraph("NOTES",  hdr_c),
    ]
    bar_rows    = [bar_hdr]
    row_heights = [HDR_H]

    for bar in bars:
        bar_rows.append([
            Paragraph(bar.mark or "",                   cell_b),
            Paragraph(bar.size,                         cell_b),
            Paragraph(str(bar.qty),                     cell_b),
            Paragraph(bar.length_ft_in,                 cell_c),
            _sketch(bar),
            Paragraph(bar.bend_type or "",              cell_c),
            Paragraph(_fdim(bar.leg_a_in),              cell_c),
            Paragraph(_fdim(bar.leg_b_in),              cell_c),
            Paragraph(_fdim(bar.leg_c_in),              cell_c),
            Paragraph(_fdim(bar.leg_d_in),              cell_c),
            Paragraph(_fdim(bar.leg_g_in),              cell_c),
            Paragraph(_fdim(bar.leg_j_in),              cell_c),
            Paragraph(_fdim(bar.leg_k_in),              cell_c),
            Paragraph(_fdim(bar.leg_o_in),              cell_c),
            Paragraph(bar.notes or "",                  cell_l),
        ])
        row_heights.append(ROW_H)

    bar_tbl = Table(bar_rows, colWidths=col_w,
                    rowHeights=row_heights, repeatRows=1)
    bs = [
        # Header
        ("BACKGROUND",    (0,0), (-1, 0), _ACCENT),
        ("TEXTCOLOR",     (0,0), (-1, 0), _WHITE),
        ("TOPPADDING",    (0,0), (-1, 0), 6),
        ("BOTTOMPADDING", (0,0), (-1, 0), 6),
        ("LEFTPADDING",   (0,0), (-1, 0), 3),
        ("RIGHTPADDING",  (0,0), (-1, 0), 3),
        # Data rows
        ("FONTSIZE",      (0,0), (-1,-1), 8),
        ("GRID",          (0,0), (-1,-1), 0.35, _LITE),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,1), (-1,-1), 5),
        ("BOTTOMPADDING", (0,1), (-1,-1), 5),
        ("LEFTPADDING",   (0,0), (-1,-1), 4),
        ("RIGHTPADDING",  (0,0), (-1,-1), 4),
        # Notes column (index 14): extra left padding, left-aligned
        ("LEFTPADDING",   (14,1),(14,-1), 8),
        # Accent vertical dividers — group: identity | shape+length | dims | notes
        ("LINEAFTER",     (2,  0), (2,  -1), 1.0, _RULE),   # after Qty (identity group)
        ("LINEAFTER",     (4,  0), (4,  -1), 0.7, _RULE),   # after Shape
        ("LINEAFTER",     (5,  0), (5,  -1), 1.0, _RULE),   # after BND#
        ("LINEAFTER",     (13, 0), (13, -1), 1.2, _DARK),   # after O → Notes
        # Outer box
        ("BOX",           (0,0), (-1,-1), 1.2, _BLACK),
        # Bottom rule on header
        ("LINEBELOW",     (0,0), (-1, 0), 1.2, _DARK),
    ]
    for i in range(1, len(bars)+1):
        if bars[i-1].review_flag:
            bs.append(("BACKGROUND", (0,i), (-1,i), _WARN))
        elif i % 2 == 0:
            bs.append(("BACKGROUND", (0,i), (-1,i), _STRIPE))
    bar_tbl.setStyle(TableStyle(bs))
    elems.append(bar_tbl)
    elems.append(Spacer(1, 0.20*inch))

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

    # Sub-header and data styles for takeoff
    b8w2 = _ps("b8w2", bold=True, size=8.5, color=_WHITE, leading=11)
    n8b  = _ps("n8b",  size=8.5, leading=11)

    wt_rows = [
        [Paragraph("MATERIAL TAKEOFF", b8w2), "", "", "", ""],
        [Paragraph("<b>Size</b>",        b8w2),
         Paragraph("<b>Qty (bars)</b>",  b8w2),
         Paragraph("<b>Lin. Ft</b>",     b8w2),
         Paragraph("<b>Weight (lb)</b>", b8w2),
         Paragraph("<b>Tons</b>",        b8w2)],
    ]
    for _s in sorted_sz:
        wt_rows.append([
            Paragraph(_s,                          n8b),
            Paragraph(f"{sz_qty[_s]:,}",           n8b),
            Paragraph(f"{sz_lf[_s]:,.1f}",         n8b),
            Paragraph(f"{sz_wt[_s]:,.1f}",         n8b),
            Paragraph(f"{sz_wt[_s]/2000:,.4f}",    n8b),
        ])
    wt_rows.append([
        Paragraph("<b>TOTAL</b>",                   b8),
        Paragraph(f"<b>{total_qty:,}</b>",          b8),
        Paragraph(f"<b>{total_lf:,.1f}</b>",        b8),
        Paragraph(f"<b>{weight_lb:,.1f}</b>",       b8),
        Paragraph(f"<b>{weight_lb/2000:,.4f}</b>",  b8),
    ])

    n_data = len(wt_rows) - 2
    mt_row_h = [0.28*inch] * (len(wt_rows) - 1) + [0.30*inch]
    wt_tbl = Table(wt_rows,
                   colWidths=[0.80*inch, 1.05*inch, 1.05*inch, 1.25*inch, 0.95*inch],
                   rowHeights=mt_row_h)
    ws = [
        ("SPAN",          (0, 0),(-1, 0)),
        ("BACKGROUND",    (0, 0),(-1, 0), _ACCENT),
        ("TEXTCOLOR",     (0, 0),(-1, 0), _WHITE),
        ("TOPPADDING",    (0, 0),(-1, 0), 5),
        ("BOTTOMPADDING", (0, 0),(-1, 0), 5),
        ("LEFTPADDING",   (0, 0),(-1, 0), 10),
        ("BACKGROUND",    (0, 1),(-1, 1), _ACCENT2),
        ("TEXTCOLOR",     (0, 1),(-1, 1), _WHITE),
        ("FONTSIZE",      (0, 0),(-1,-1), 8.5),
        ("GRID",          (0, 1),(-1,-1), 0.4, _LITE),
        ("VALIGN",        (0, 0),(-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0, 1),(-1,-1), 4),
        ("BOTTOMPADDING", (0, 1),(-1,-1), 4),
        ("LEFTPADDING",   (0, 1),(-1,-1), 6),
        ("RIGHTPADDING",  (0, 0),(-1,-1), 6),
        ("BOX",           (0, 0),(-1,-1), 1.0, _DARK),
        ("LINEBELOW",     (0,-1),(-1,-1), 1.2, _BLACK),
        ("ALIGN",         (1, 2),(-1,-1), "RIGHT"),
        # Total row emphasis
        ("BACKGROUND",    (0,-1),(-1,-1), rc.HexColor("#f0f2f4")),
        ("LINEABOVE",     (0,-1),(-1,-1), 1.0, _DARK),
    ]
    for i in range(2, 2+n_data):
        if i % 2 == 0:
            ws.append(("BACKGROUND", (0,i),(-1,i), _STRIPE))
    wt_tbl.setStyle(TableStyle(ws))
    elems.append(KeepTogether(wt_tbl))

    doc.build(elems)
    return buf.getvalue()
