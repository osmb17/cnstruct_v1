"""web/exporters.py — barlist exporters (XML, Excel).

CSV lives in the engine (barlist_to_rows); PDF lives in web/pdf_gen.py.
These two are kept here. No UI imports — safe from the FastAPI server.
"""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import date

from web.job_meta import clean_unit, export_job_info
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


def _barlist_element(bars, template_name: str, job_info: dict | None = None):
    """The <barlist> element of one structure (make_xml's whole document)."""
    from xml.etree.ElementTree import Element, SubElement

    root = Element("barlist")
    root.set("template", template_name)
    root.set("date", str(date.today()))
    job_info = export_job_info(job_info) if job_info else job_info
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
        if b.length_withheld:            # never a numeric 0 an importer could read as a length
            bar_el.set("length_withheld", "true")
            if b.review_flag:
                bar_el.set("review_flag", b.review_flag)
        else:
            bar_el.set("length_in", f"{b.length_in:.2f}")
        bar_el.set("length", b.length_ft_in)
        bar_el.set("shape", b.shape)
        if b.bend_type:
            bar_el.set("bend_type", b.bend_type)
        # Bend-chart dimensions (match the on-screen barlist: A B C D G J K O)
        for attr, val in (
            ("leg_a_in", b.leg_a_in), ("leg_b_in", b.leg_b_in), ("leg_c_in", b.leg_c_in),
            ("leg_d_in", b.leg_d_in), ("leg_g_in", b.leg_g_in), ("leg_j_in", b.leg_j_in),
            ("leg_h_in", b.leg_h_in), ("leg_k_in", b.leg_k_in), ("leg_o_in", b.leg_o_in),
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
    return root


def make_xml(bars, template_name: str, job_info: dict | None = None) -> str:
    """Generate a simple XML barlist export."""
    from xml.dom.minidom import parseString
    from xml.etree.ElementTree import tostring

    root = _barlist_element(bars, template_name, job_info)
    return parseString(tostring(root, encoding="unicode")).toprettyxml(indent="  ")


def make_units_xml(units, job: dict | None = None) -> str:
    """Several units of one job in ONE XML file.

    `units` is a list of (bars, template_name, job_info); each becomes the same
    <barlist> element make_xml writes for that unit alone, in the order given.
    Nothing is merged or renumbered across units: every unit keeps its own
    rows, marks and takeoff. `job` (Project, Job #, Customer, ...) is written
    once on the wrapper."""
    from xml.dom.minidom import parseString
    from xml.etree.ElementTree import Element, tostring

    root = Element("job_barlists")
    root.set("date", str(date.today()))
    root.set("units", str(len(units)))
    for k, v in (job or {}).items():
        if v:
            root.set(k.lower().replace(" ", "_").replace("#", "num"), clean_unit(v))
    for bars, template_name, job_info in units:
        root.append(_barlist_element(bars, template_name, job_info))
    return parseString(tostring(root, encoding="unicode")).toprettyxml(indent="  ")


# ── aSa ReleaseExchange export ───────────────────────────────────────────────
# Matches the production schema at http://www.rebarsoftware.com/xml as observed
# in a real aSa release file (SM3274 "rel 1 2.xml", Vista Steel / LLW, 2022):
#   <ReleaseExchange><Release>{header}<LineItems><Item>...</Item></LineItems>
# Conventions verified against that golden file:
#   * TotLength/CutLength: feet-inches text, quarter-inch resolution written as
#     comma-quarters ("3-7,2" = 3'-7 1/2"), single-digit feet padded with a
#     leading space (" 4-0"); Dimension <Length> values are NOT padded.
#   * Weight (int lb) = lb/ft x TotLength(ft) x qty  (golden items 2/4/5/11).
#   * LineType is the CRSI light/heavy BENDING split, not a bar-size split:
#     straight bars -> Straight; stirrup/tie bends (aSa BendIDs S*/T*, plus any
#     #3 bent bar) -> Light; all other bent bars -> Heavy.  (The golden file has
#     #4 bars as both Light [S3, T9] and Heavy [02], ruling out size-based.)
#   * BVBS is a constant stub "BF2D@Hj<JobID>@r<RelID>@i1-" on every Mark (the
#     golden file uses i1 on all 16 items of both releases; it is a truncated
#     BVBS header, not a per-item index), so we emit the same constant pattern.
#   * BCD (bend pin diameter) uses unicode fraction glyphs ("0-2½").  Golden
#     values look like aSa shop defaults we can't reproduce exactly; we emit
#     the ACI/CRSI standard pin diameter (4db stirrup #3-#5, else 6db, 8db for
#     #9-#11) as a documented approximation.
#   * MarkID is a numeric shop mark: size digit x 100 + a running number
#     starting at 11 (golden: 411, 412, 413, 514); identical bent geometry
#     reuses the same MarkID.

_ASA_NS = "http://www.rebarsoftware.com/xml"
_ASA_GRADE = "A706/60"

# (DimID, BarRow attr) in aSa bend-chart order
_ASA_LEGS = [("A", "leg_a_in"), ("B", "leg_b_in"), ("C", "leg_c_in"),
             ("D", "leg_d_in"), ("E", "leg_e_in"), ("F", "leg_f_in"),
             ("G", "leg_g_in"), ("H", "leg_h_in"), ("J", "leg_j_in"), ("K", "leg_k_in"),
             ("O", "leg_o_in")]


def asa_ft_in(inches: float, pad: bool = False) -> str:
    """aSa feet-inches text: 216 → "18-0"; 43.5 → "3-7,2" (comma = quarters).

    pad=True prepends a space when feet is a single digit (" 4-0"), matching
    the golden file's TotLength/CutLength column alignment.
    """
    q = int(round(inches * 4))          # total quarter-inches
    ft, rem = divmod(q, 48)
    whole, quarters = divmod(rem, 4)
    s = f"{ft}-{whole}" + (f",{quarters}" if quarters else "")
    if pad and ft < 10:
        s = " " + s
    return s


def _asa_glyph_in(inches: float) -> str:
    """0-x fraction-glyph format used by <BCD>: 2.5 → "0-2½"."""
    ft = int(inches // 12)
    rem = inches - ft * 12
    whole = int(rem)
    frac = {1: "¼", 2: "½", 3: "¾"}.get(int(round((rem - whole) * 4)) % 4, "")
    return f"{ft}-{whole}{frac}"


def _asa_bend_id(bar) -> str:
    """aSa BendID: explicit bend_type (zero-padded when numeric, "2" → "02"),
    else the shape-chart default (e.g. shape "S6"/"T9" pass through)."""
    from web.shapes import bend_num
    bid = bend_num(bar).strip()
    return bid.zfill(2) if bid.isdigit() else bid


def _asa_line_type(bar, bend_id: str, has_mark: bool) -> str:
    """Straight / Light / Heavy per CRSI bending categories (see header)."""
    if not has_mark:
        return "Straight"
    if bar.size == "#3":
        return "Light"
    if bend_id[:1].upper() in ("S", "T"):
        return "Light"
    if (bar.shape or "").strip().upper() in ("S", "S6", "T9", "T14", "RNG", "RECT"):
        return "Light"
    return "Heavy"


class ReleaseWithheldError(ValueError):
    """A row's cut length is withheld (BarRow.length_withheld); nothing is released."""


def make_release_xml(rows, params, template_name: str,
                     job_info: dict | None = None) -> str:
    """Emit an aSa "ReleaseExchange" XML release for fabrication-shop import."""
    from xml.dom.minidom import parseString
    from xml.etree.ElementTree import Element, SubElement, tostring

    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT, min_bend_diameter

    ji = export_job_info(job_info)
    job_id = str(ji.get("Job #") or ji.get("JobID") or "CNSTRUCT").replace(" ", "")
    rel_id = str(ji.get("Release") or "1").zfill(5)
    the_date = str(ji.get("Date") or date.today().isoformat())
    detailer = str(ji.get("Detailer") or "").upper()
    bvbs = f"BF2D@Hj{job_id}@r{rel_id}@i1-"

    root = Element("ReleaseExchange")
    root.set("xsi:schemaLocation",
             f"{_ASA_NS} {_ASA_NS}/ReleaseExchange.xsd")
    root.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
    root.set("xmlns", _ASA_NS)
    release = SubElement(root, "Release")

    def txt(parent, tag, value=""):
        el = SubElement(parent, tag)
        if value != "":
            el.text = str(value)
        return el

    txt(release, "JobID", job_id)
    txt(release, "RelID", rel_id)
    desc = str(ji.get("Project") or template_name).upper()
    txt(release, "Description", desc)
    txt(release, "Description2", desc)
    txt(release, "System", "Imperial")
    barwgt_el = txt(release, "BarWgt", "0")       # patched after items are built
    totwgt_el = txt(release, "TotalWgt", "0")
    txt(release, "BidItem", str(ji.get("Bid Item") or ji.get("BidItem") or ""))
    # aSa has no unit field; the unit IS the structure on a release.
    txt(release, "Structure", str(ji.get("Structure") or ji.get("Unit") or ""))
    txt(release, "DateWanted", the_date)
    txt(release, "DetailerID", detailer)
    txt(release, "DateDetailed", f"{the_date}T00:00:00")
    txt(release, "Status", "Listed")
    txt(release, "ReCutCode")
    txt(release, "DateOrdered", the_date)
    txt(release, "TimeOrdered", "00:00:00")
    line_items = SubElement(release, "LineItems")

    total_wgt = 0
    from vistadetail.engine.schema import is_draft_row
    drafts = [b for b in rows if is_draft_row(b)]
    if drafts:
        raise ReleaseWithheldError(
            "Release blocked: DRAFT rows need engineering review before they go to the shop: "
            + "; ".join(f"mark {b.mark} ({b.qty} × {b.size})" for b in drafts)
            + ". Correct them in Review & Correct (strike and add the confirmed bar), then release.")
    held = [b for b in rows if b.length_withheld]
    if held:
        raise ReleaseWithheldError(
            "Release blocked, review required: cut length withheld for "
            + "; ".join(f"mark {b.mark} ({b.qty} × {b.size})" for b in held)
            + ". Resolve the flagged dimensions before releasing to the shop.")
    mark_ids: dict[tuple, int] = {}     # identical bent geometry shares a MarkID
    for num, b in enumerate(rows, start=1):
        size_num = int(b.size.lstrip("#"))
        legs = [(dim, float(getattr(b, attr)))
                for dim, attr in _ASA_LEGS if getattr(b, attr, None)]
        bend_id = _asa_bend_id(b)
        has_mark = bool(legs) and bool(bend_id)
        line_type = _asa_line_type(b, bend_id, has_mark)

        cut_in = float(b.length_in)                       # our stock length
        tot_in = sum(v for _, v in legs) if legs else cut_in
        weight = int(round(BAR_WEIGHT_LB_FT.get(b.size, 0.0)
                           * (tot_in / 12.0) * b.qty))
        total_wgt += weight

        item = SubElement(line_items, "Item")
        txt(item, "ItemNum", num)
        txt(item, "Quantity", b.qty)
        txt(item, "LineType", line_type)
        part = SubElement(item, "Part")
        txt(part, "PartID", f"{size_num}+")
        txt(part, "Size", b.size)
        txt(part, "Grade", _ASA_GRADE)
        txt(part, "Coating")
        txt(part, "Shape", "D")
        txt(item, "TotLength", asa_ft_in(tot_in, pad=True))
        txt(item, "CutLength", asa_ft_in(cut_in, pad=True))

        if has_mark:
            key = (b.size, bend_id, tuple(legs))
            if key not in mark_ids:
                mark_ids[key] = size_num * 100 + 10 + len(mark_ids) + 1
            mark = SubElement(item, "Mark")
            txt(mark, "MarkID", mark_ids[key])
            txt(mark, "BendID", bend_id)
            dims = SubElement(mark, "Dimensions")
            for dim_id, val in legs:
                d = SubElement(dims, "Dimension")
                txt(d, "DimID", dim_id)
                txt(d, "Length", asa_ft_in(val))
            txt(mark, "BCD", _asa_glyph_in(
                min_bend_diameter(b.size, is_stirrup=(line_type == "Light"))))
            txt(mark, "BVBS", bvbs)

        # LineRemark is the placing note the shop reads off the ticket
        # ("#5@8 BOTT TRANSV" in the VT1946 golden) — that is our notes
        # column, not our mark, which is blank or a bare number on most rows.
        remark = b.notes or b.mark
        if remark:
            txt(item, "LineRemark", remark)
        txt(item, "Weight", weight)

    barwgt_el.text = str(total_wgt)
    totwgt_el.text = str(total_wgt)

    pretty = parseString(tostring(root, encoding="unicode")).toprettyxml(indent="\t")
    body = pretty.split("\n", 1)[1]     # drop minidom's own declaration
    return '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n' + body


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

    ji = export_job_info(job_info)
    INK   = "141414"
    MUTE  = "6E6E73"
    HAIR  = "E6E6E8"

    hair = Side(style="thin", color=HAIR)
    ink_rule = Side(style="medium", color=INK)

    # ── Title + job block ────────────────────────────────────────────────────
    ws.cell(row=1, column=1, value="REINFORCING STEEL BAR LIST").font = \
        Font(bold=True, size=8, color=MUTE)
    ws.cell(row=2, column=1, value=template_name).font = Font(bold=True, size=16)

    meta = [("Project", ji.get("Project", "")), ("Unit", ji.get("Unit", "")),
            ("Job #", ji.get("Job #", "")),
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
                 ("D", "leg_d_in"), ("G", "leg_g_in"), ("H", "leg_h_in"),
                 ("J", "leg_j_in"), ("K", "leg_k_in"), ("O", "leg_o_in")]
    legs = [(k, a) for k, a in _ALL_LEGS
            if any(getattr(b, a, None) for b in bars)]
    # E and F sit between D and G, and only when a notched hoop is listed.
    from web.shapes import ef_legs
    _d = max([i + 1 for i, (k, _) in enumerate(legs) if k in ("A", "B", "C", "D")] or [0])
    legs = legs[:_d] + [(k, a) for k, a in ef_legs(bars)
                        if any(getattr(b, a, None) for b in bars)] + legs[_d:]
    has_bnd = any(bend_num(b) for b in bars)   # same as the app: rule's type, else the shape's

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
