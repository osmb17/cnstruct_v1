"""web/exporters.py — Streamlit-free barlist exporters (XML, Excel).

Extracted so both the Streamlit app and the desktop API sidecar can produce the
same files. CSV lives in the engine (barlist_to_rows); PDF lives in
web/pdf_gen.py. These two are kept here.

No Streamlit import — safe to use from the FastAPI sidecar and to bundle with
PyInstaller.
"""

from __future__ import annotations

import io
from datetime import date

from web.shapes import bend_num


def make_xml(bars, template_name: str, job_info: dict | None = None) -> str:
    """Generate a simple XML barlist export."""
    from xml.dom.minidom import parseString
    from xml.etree.ElementTree import Element, SubElement, tostring

    root = Element("barlist")
    root.set("template", template_name)
    root.set("date", str(date.today()))
    if job_info:
        meta = SubElement(root, "job")
        for k, v in job_info.items():
            if v:
                meta.set(k.lower().replace(" ", "_").replace("#", "num"), str(v))
    for b in bars:
        bar_el = SubElement(root, "bar")
        bar_el.set("mark", b.mark)
        bar_el.set("size", b.size)
        bar_el.set("qty", str(b.qty))
        bar_el.set("length_in", f"{b.length_in:.2f}")
        bar_el.set("length", b.length_ft_in)
        bar_el.set("shape", b.shape)
        if b.bend_type:
            bar_el.set("bend_type", b.bend_type)
        # Bend-chart dimensions (match the on-screen barlist: A B C D G J K O)
        for attr, val in (
            ("leg_a_in", b.leg_a_in), ("leg_b_in", b.leg_b_in), ("leg_c_in", b.leg_c_in),
            ("leg_d_in", b.leg_d_in), ("leg_g_in", b.leg_g_in), ("leg_j_in", b.leg_j_in),
            ("leg_k_in", b.leg_k_in), ("leg_o_in", b.leg_o_in),
        ):
            if val:
                bar_el.set(attr, f"{val:.2f}")
        if b.notes:
            bar_el.set("notes", b.notes)
    return parseString(tostring(root, encoding="unicode")).toprettyxml(indent="  ")


def make_xlsx(bars, template_name: str, job_info: dict | None = None) -> bytes:
    """Generate a formatted Excel (.xlsx) barlist.

    Columns: Mark | Size | Qty | Length | Shape | Bend # | A..R | Notes
    Row 1-2: job header block (Project, Job #, Detailer, Date)
    Row 4:   column headers; Row 5+: barlist data.
    """
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Barlist"

    ji = job_info or {}
    BLUE = "1C3461"
    WHITE = "FFFFFF"
    LGRAY = "F2F4F7"

    header_font = Font(bold=True, color=WHITE, size=11)
    header_fill = PatternFill("solid", fgColor=BLUE)
    hdr_fields = [
        ("Template", template_name),
        ("Project", ji.get("Project", "")),
        ("Job #", ji.get("Job #", "")),
        ("Detailer", ji.get("Detailer", "")),
        ("Date", str(ji.get("Date", ""))),
    ]
    for col, (label, value) in enumerate(hdr_fields, start=1):
        lc = ws.cell(row=1, column=col, value=label)
        lc.font = header_font
        lc.fill = header_fill
        lc.alignment = Alignment(horizontal="center")
        vc = ws.cell(row=2, column=col, value=value)
        vc.alignment = Alignment(horizontal="center")
        vc.font = Font(size=10)

    COLS = ["Mark", "Size", "Qty", "Length", "Shape", "Bend #",
            "A", "B", "C", "D", "G", "J", "K", "O", "Notes"]
    COL_WIDTHS = [8, 7, 6, 10, 8, 8, 7, 7, 7, 7, 7, 7, 7, 7, 35]

    col_font = Font(bold=True, color=WHITE, size=10)
    col_fill = PatternFill("solid", fgColor=BLUE)
    thin = Side(style="thin", color="CCCCCC")
    cell_border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for ci, (col_name, col_w) in enumerate(zip(COLS, COL_WIDTHS), start=1):
        c = ws.cell(row=4, column=ci, value=col_name)
        c.font = col_font
        c.fill = col_fill
        c.alignment = Alignment(horizontal="center")
        c.border = cell_border
        ws.column_dimensions[get_column_letter(ci)].width = col_w

    def _opt_in(v):
        if v is None:
            return ""
        return f'{v:.3f}"'.rstrip("0").rstrip(".")

    for ri, b in enumerate(bars, start=5):
        fill = PatternFill("solid", fgColor=LGRAY) if ri % 2 == 0 else None
        row_data = [
            b.mark, b.size, b.qty, b.length_ft_in, b.shape or "", bend_num(b),
            _opt_in(b.leg_a_in), _opt_in(b.leg_b_in), _opt_in(b.leg_c_in),
            _opt_in(b.leg_d_in), _opt_in(b.leg_g_in), _opt_in(b.leg_j_in),
            _opt_in(b.leg_k_in), _opt_in(b.leg_o_in),
            b.notes or "",
        ]
        for ci, val in enumerate(row_data, start=1):
            c = ws.cell(row=ri, column=ci, value=val)
            c.font = Font(size=10)
            c.border = cell_border
            c.alignment = Alignment(horizontal="center" if ci < 12 else "left",
                                    wrap_text=(ci == 12))
            if fill:
                c.fill = fill

    ws.row_dimensions[4].height = 16
    ws.freeze_panes = "A5"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
