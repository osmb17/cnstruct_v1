"""web/exporters.py — barlist exporters (XML, Excel).

CSV lives in the engine (barlist_to_rows); PDF lives in web/pdf_gen.py.
These two are kept here. No UI imports — safe from the FastAPI server.
"""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import date

from web.shapes import bend_num


def _ft_in(v) -> str:
    """81 → 6'-9\" (¼-inch resolution); None/0 → ''."""
    if not v:
        return ""
    ft = int(v // 12)
    ins = v - ft * 12
    whole = int(ins)
    frac = ins - whole
    F = {0.25: "¼", 0.5: "½", 0.75: "¾"}.get(round(frac * 4) / 4, "")
    if not F:
        whole = round(ins)
        if whole >= 12:
            ft += 1
            whole = 0
    return f"{ft}'-{whole}{F}\""


def _takeoff(bars):
    """Per-size (bars, lin ft, weight lb) plus totals."""
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT

    qty, lf, wt = defaultdict(int), defaultdict(float), defaultdict(float)
    for b in bars:
        qty[b.size] += b.qty
        lf[b.size] += (b.length_in / 12.0) * b.qty
        wt[b.size] += BAR_WEIGHT_LB_FT.get(b.size, 0.0) * (b.length_in / 12.0) * b.qty
    sizes = sorted(qty.keys(), key=lambda s: int(s.lstrip("#")))
    return sizes, qty, lf, wt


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

    # Material takeoff (per size + totals) so downstream tools don't recompute
    sizes, qty, lf, wt = _takeoff(bars)
    tk = SubElement(root, "takeoff")
    for s in sizes:
        row = SubElement(tk, "size")
        row.set("size", s)
        row.set("bars", str(qty[s]))
        row.set("lin_ft", f"{lf[s]:.1f}")
        row.set("weight_lb", f"{wt[s]:.1f}")
    tk.set("total_bars", str(sum(qty.values())))
    tk.set("total_lin_ft", f"{sum(lf.values()):.1f}")
    tk.set("total_weight_lb", f"{sum(wt.values()):.1f}")
    return parseString(tostring(root, encoding="unicode")).toprettyxml(indent="  ")


def make_xlsx(bars, template_name: str, job_info: dict | None = None) -> bytes:
    """Generate a formatted Excel (.xlsx) barlist.

    Layout mirrors the PDF: title + job block, barlist table (only the leg
    columns actually used), then a MATERIAL TAKEOFF block. Near-black on
    white with hairline borders — no heavy fills.
    """
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Barlist"

    ji = job_info or {}
    INK   = "141414"
    MUTE  = "6E6E73"
    HAIR  = "E6E6E8"

    hair = Side(style="thin", color=HAIR)
    ink_rule = Side(style="medium", color=INK)

    # ── Title + job block ────────────────────────────────────────────────────
    ws.cell(row=1, column=1, value="REINFORCING STEEL BAR LIST").font = \
        Font(bold=True, size=8, color=MUTE)
    ws.cell(row=2, column=1, value=template_name).font = Font(bold=True, size=16)

    meta = [("Project", ji.get("Project", "")), ("Job #", ji.get("Job #", "")),
            ("Detailer", ji.get("Detailer", "")),
            ("Date", str(ji.get("Date", "") or date.today()))]
    if ji.get("Edited by"):
        meta.append(("Edited by", ji["Edited by"]))
    mc = 4
    for i, (label, value) in enumerate(meta):
        lc = ws.cell(row=1 + (i // 2), column=mc + 2 * (i % 2), value=label)
        lc.font = Font(size=9, color=MUTE)
        vc = ws.cell(row=1 + (i // 2), column=mc + 2 * (i % 2) + 1, value=value or "")
        vc.font = Font(size=9, bold=True)

    # ── Barlist table — only leg columns actually used ───────────────────────
    _ALL_LEGS = [("A", "leg_a_in"), ("B", "leg_b_in"), ("C", "leg_c_in"),
                 ("D", "leg_d_in"), ("G", "leg_g_in"), ("J", "leg_j_in"),
                 ("K", "leg_k_in"), ("O", "leg_o_in")]
    legs = [(k, a) for k, a in _ALL_LEGS
            if any(getattr(b, a, None) for b in bars)]
    has_bnd = any(b.bend_type for b in bars)

    cols = (["Mark", "Size", "Qty", "Length", "Shape"]
            + (["Bend #"] if has_bnd else [])
            + [k for k, _ in legs] + ["Notes"])
    widths = ([8, 6, 6, 10, 8] + ([7] if has_bnd else [])
              + [8] * len(legs) + [46])

    HDR_ROW = 4
    for ci, (name, w) in enumerate(zip(cols, widths), start=1):
        c = ws.cell(row=HDR_ROW, column=ci, value=name.upper())
        c.font = Font(bold=True, size=8, color=MUTE)
        c.alignment = Alignment(horizontal="center" if 1 < ci < len(cols) else "left")
        c.border = Border(bottom=ink_rule)
        ws.column_dimensions[get_column_letter(ci)].width = w

    notes_ci = len(cols)
    for ri, b in enumerate(bars, start=HDR_ROW + 1):
        row = ([b.mark or "", b.size, b.qty, b.length_ft_in, b.shape or ""]
               + ([bend_num(b)] if has_bnd else [])
               + [_ft_in(getattr(b, a, None)) for _, a in legs]
               + [b.notes or ""])
        for ci, val in enumerate(row, start=1):
            c = ws.cell(row=ri, column=ci, value=val)
            c.font = Font(size=10, bold=(ci == 1))
            c.border = Border(bottom=hair)
            c.alignment = Alignment(
                horizontal="left" if ci in (1, notes_ci) else "center",
                wrap_text=(ci == notes_ci), vertical="center")
    last_bar_row = HDR_ROW + len(bars)
    for ci in range(1, len(cols) + 1):
        ws.cell(row=last_bar_row, column=ci).border = Border(bottom=ink_rule)

    # ── Material takeoff ─────────────────────────────────────────────────────
    sizes, qty, lf, wt = _takeoff(bars)
    tr = last_bar_row + 2
    ws.cell(row=tr, column=1, value="MATERIAL TAKEOFF").font = \
        Font(bold=True, size=8, color=MUTE)
    tk_cols = ["SIZE", "BARS", "LIN FT", "WEIGHT LB", "TONS"]
    for ci, name in enumerate(tk_cols, start=1):
        c = ws.cell(row=tr + 1, column=ci, value=name)
        c.font = Font(bold=True, size=8, color=MUTE)
        c.alignment = Alignment(horizontal="left" if ci == 1 else "right")
        c.border = Border(bottom=ink_rule)
    r = tr + 2
    for s in sizes:
        for ci, val, fmt in ((1, s, None), (2, qty[s], "0"),
                             (3, lf[s], "0.0"), (4, wt[s], "0.0"),
                             (5, wt[s] / 2000.0, "0.000")):
            c = ws.cell(row=r, column=ci, value=val)
            c.font = Font(size=10)
            c.border = Border(bottom=hair)
            c.alignment = Alignment(horizontal="left" if ci == 1 else "right")
            if fmt:
                c.number_format = fmt
        r += 1
    total_wt = sum(wt.values())
    for ci, val, fmt in ((1, "TOTAL", None), (2, sum(qty.values()), "0"),
                         (3, sum(lf.values()), "0.0"), (4, total_wt, "0.0"),
                         (5, total_wt / 2000.0, "0.000")):
        c = ws.cell(row=r, column=ci, value=val)
        c.font = Font(size=10, bold=True)
        c.border = Border(top=ink_rule)
        c.alignment = Alignment(horizontal="left" if ci == 1 else "right")
        if fmt:
            c.number_format = fmt

    ws.freeze_panes = f"A{HDR_ROW + 1}"
    ws.sheet_view.showGridLines = False

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
