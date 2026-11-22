"""
web/pdf_gen.py — CNSTRUCT barlist PDF renderer
Standalone module; no Streamlit dependency.

Layout follows the Vista Steel gold barlists (VistaProgram/data/gold/
barlistexpected): portrait letter, one page for typical jobs, diagram up
top, a light hairline table, and a compact material takeoff.  No heavy
fills or boxes — thin rules and whitespace do the structure.
"""
from __future__ import annotations

import io
from datetime import date

from web.job_meta import clean_unit


def _takeoff_maps(bars):
    """Per-size bar count, linear feet and weight: the PDF material takeoff.

    weight = lb/ft x cut length (ft) x qty, summed in barlist order.
    """
    from collections import defaultdict
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
    sz_qty: dict = defaultdict(int)
    sz_lf: dict = defaultdict(float)
    sz_wt: dict = defaultdict(float)
    for b in bars:
        sz_qty[b.size] += b.qty
        sz_lf[b.size] += (b.length_in / 12.0) * b.qty
        sz_wt[b.size] += BAR_WEIGHT_LB_FT.get(b.size, 0.0) * (b.length_in / 12.0) * b.qty
    return sz_qty, sz_lf, sz_wt


# Input groups that only take effect while a yes/no mode switch is "yes".
# Junction "Custom Structural Parameters" (use_custom_params): with the switch
# at "no" the D91B table drives every bar and these fields keep their form
# defaults, so printing them names bar sizes, standee and spreader counts that
# produced nothing on the sheet. Dane struck exactly these off the 2026-09-14
# junction printout.
_MODE_GATED_GROUPS: dict[str, str] = {
    "Custom Structural Parameters": "use_custom_params",
}


def _inactive_mode_fields(template, params_raw: dict) -> set[str]:
    """Names of inputs whose mode switch is off, the switch included."""
    off: set[str] = set()
    for group, switch in _MODE_GATED_GROUPS.items():
        if str(params_raw.get(switch) or "no").strip().lower() == "yes":
            continue
        off |= {f.name for f in template.inputs if f.group == group}
    return off


# Dane, 2026-11-20 (owner: "the input blocks should be coming off every
# structure's barlist"): the sheet goes straight from the title and drawing to
# the bar table. The inputs and computed geometry are no longer printed beside
# the page-1 drawing, for any structure; the app, the drawings and the saved
# job still carry them. page_one_inputs stays: it decides which inputs count.
PRINT_INPUTS_BLOCK = False


def page_one_inputs(template, params_raw: dict,
                    skip: set[str] | None = None) -> list[tuple[str, str, str]]:
    """(name, label, value) for every input the PDF lists beside the diagram.

    Blank values, names in *skip*, and fields of a mode the user left off are
    left out; everything else keeps template order.
    """
    skip = set(skip or ()) | _inactive_mode_fields(template, params_raw)
    entries = []
    for f in template.inputs:
        if f.name in skip:
            continue
        val = params_raw.get(f.name)
        if val is None or (isinstance(val, str) and not val.strip()):
            continue
        lbl = f.label or f.name.replace("_", " ").title()
        fv = f"{val:g}" if isinstance(val, float) else str(val)
        entries.append((f.name, lbl, fv))
    return entries


# Page-1 detail height floor (inches) per template. The cap below shrinks the
# drawing as the barlist grows, and the side list can only ever raise it. The
# Junction plan printed at 3.0" only because its side list carried the 18
# inactive custom-mode fields; with those gone it would fall to 2.1" and its
# Span/D1/D2/L/Hb labels -- the geometry Dane reads off this drawing -- with it.
# The floor keeps the production scale; no other template moves.
_DETAIL_MIN_H_IN: dict[str, float] = {
    "Junction Structure": 3.0,
}


def detail_max_height_in(template_name: str, n_rows: int, side_rows: int) -> float:
    """Height cap (inches) for the page-1 detail drawing.

    n_rows    -- barlist rows; longer barlists get a shorter drawing so more of
                 the list fits beside it on sheet 1.
    side_rows -- rows the side column stacks (pairs when it runs two columns);
                 the drawing may grow to the height that column takes anyway,
                 each row being ~0.30" (label + value), up to 4.0".
    """
    tier = 3.9 if n_rows <= 6 else 3.0 if n_rows <= 9 else 2.1
    side_h = min(4.0, side_rows * 0.30)
    return max(tier, side_h, _DETAIL_MIN_H_IN.get(template_name, 0.0))


def takeoff_by_size(bars) -> list[dict]:
    """The material takeoff as rows, smallest size first (same math as make_pdf)."""
    sz_qty, sz_lf, sz_wt = _takeoff_maps(bars)
    return [{"size": s, "bars": sz_qty[s], "lin_ft": sz_lf[s], "weight_lb": sz_wt[s]}
            for s in sorted(sz_wt.keys(), key=lambda s: int(s.lstrip("#")))]


def _section_chart(template_name: str, template, params_raw: dict) -> list[tuple[str, str]]:
    """Table-driven section values printed on page 1 (Dane 06-08: the box
    culvert's roof / wall / invert thickness and B).  The values come from the
    same D80/D81 lookups the bar rules use, never a second copy of the table.
    Any failure leaves the chart out rather than failing the PDF."""
    try:
        from vistadetail.engine.schema import fmt_inches as _fi
        if template_name == "Box Culvert":
            from vistadetail.engine.rules.box_culvert_rules import d80_section_summary as fn
        elif template_name == "Double Box Culvert":
            from vistadetail.engine.rules.double_box_culvert_rules import d81_section_summary as fn
        else:
            return []
        p = template.parse_and_validate(params_raw)
        return [(label, _fi(v)) for label, v in fn(p)]
    except Exception:
        return []


def _trim_to_ink(png: bytes, pad_frac: float = 0.03) -> bytes:
    """The PNG cropped to its drawn content plus a small margin; the original
    when it cannot be read or is blank."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(png)).convert("RGB")
        gray = im.convert("L").point(lambda v: 255 if v < 245 else 0)
        box = gray.getbbox()
        if not box:
            return png
        w, h = im.size
        px, py = int(w * pad_frac), int(h * pad_frac)
        box = (max(0, box[0] - px), max(0, box[1] - py), min(w, box[2] + px), min(h, box[3] + py))
        out = io.BytesIO()
        im.crop(box).save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return png


def make_pdf(bars, template_name: str, job_info: dict | None = None,
             params_raw: dict | None = None, template=None,
             business: dict | None = None, *, as_story: bool = False,
             extra_meta: list[tuple[str, str]] | None = None,
             shop_label: str = "", shop_subtitle: str | None = None):
    """
    Render a CNSTRUCT rebar barlist PDF (portrait letter, B&W).

    Parameters
    ----------
    bars          : list[BarRow]
    template_name : str
    job_info      : dict  — Project, Unit, Job #, Detailer, Date
    params_raw    : dict  — raw input values (shown in the Dimensions strip)
    template      : BaseTemplate — provides human-readable field labels
    business      : dict  — the user's saved profile (business_name, logo,
                    address, city_state_zip, phone, email, website, license_no).
    as_story      : return this structure's flowables instead of a finished
                    document (the whole-job package, web/pdf_job.py, lays several
                    out in one document with its own page templates).
    extra_meta    : more (label, value) lines for the header's job block
                    (structure label, bid item, sub code in a job package).
    """
    from reportlab.lib import colors as rc
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        BaseDocTemplate, Frame, Image as RLImage, KeepTogether, NextPageTemplate,
        PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle,
    )
    from xml.sax.saxutils import escape as _esc
    from vistadetail.engine.calculator import barlist_total_weight_lb
    from web import bar_zones, diagram_gallery, diagram_gen

    # ── Palette — near-black ink, quiet grays, hairlines ─────────────────────
    _INK    = rc.HexColor("#141414")    # primary text
    _MUTE   = rc.HexColor("#6e6e73")    # secondary text / column headings
    _FAINT  = rc.HexColor("#86868b")    # overlines, footer
    _HAIR   = rc.HexColor("#e6e6e8")    # hairline rules
    _RULE   = rc.HexColor("#141414")    # strong rules (title, table head)
    _WARN   = rc.HexColor("#fff8e6")    # review-flag row tint (functional)

    # ── Helpers ──────────────────────────────────────────────────────────────
    def _fdim(v):
        """Ft-in label for leg cells: 81 → 6'-9\" (¼-inch resolution)."""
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

    _S = getSampleStyleSheet()

    def _ps(name, size=8, color=_INK, align=0, bold=False, leading=None):
        return ParagraphStyle(
            name, parent=_S["Normal"],
            fontName="Helvetica-Bold" if bold else "Helvetica",
            fontSize=size, textColor=color, alignment=align,
            leading=leading if leading is not None else size + 2.5)

    over_s   = _ps("over",  size=7,   color=_FAINT, bold=True)      # overline
    title_s  = _ps("title", size=17,  bold=True, leading=20)
    desc_s   = _ps("desc",  size=9,   color=_MUTE, leading=12)
    meta_l_s = _ps("meta_l", size=7,  color=_MUTE, align=2, leading=10.5)
    sect_s   = _ps("sect",  size=7,   color=_MUTE, bold=True)       # section label
    dims_s   = _ps("dims",  size=8,   leading=12)
    hdr_c    = _ps("hdr_c", size=6.8, color=_MUTE, bold=True, align=1)
    hdr_l    = _ps("hdr_l", size=6.8, color=_MUTE, bold=True)
    cell_c   = _ps("cell_c", size=8,  align=1, leading=10)
    cell_b   = _ps("cell_b", size=8,  align=1, bold=True, leading=10)
    cell_l   = _ps("cell_l", size=7.5, leading=9.5)
    num_r    = _ps("num_r",  size=8,  align=2, leading=10)
    num_rb   = _ps("num_rb", size=8,  align=2, bold=True, leading=10)

    # ── Bar shape sketch (same art the app barlist uses) ─────────────────────
    def _sketch(bar, box_w, box_h):
        from api.serializers import bar_shape_svg_uri  # lazy: avoids import cycle
        uri = bar_shape_svg_uri(bar.shape or "Str", bar.notes or "",
                                getattr(bar, "source_rule", "") or "",
                                getattr(bar, "bend_type", "") or "")
        if uri.startswith("data:image/png;base64,"):
            import base64 as _b64
            from reportlab.lib.utils import ImageReader as _IR
            try:
                raw = _b64.b64decode(uri.split("base64,", 1)[1])
                iw, ih = _IR(io.BytesIO(raw)).getSize()
                scale = min(box_w / iw, box_h / ih) if (iw and ih) else 1.0
                return RLImage(io.BytesIO(raw), width=iw * scale, height=ih * scale)
            except Exception:
                pass
        return Paragraph(bar.shape or "", cell_c)

    # ── Document ─────────────────────────────────────────────────────────────
    # Portrait letter = 8.5" × 11".  Margins 0.55" → 7.4" usable width.
    PAGE_W = 7.4 * inch
    ji      = job_info or {}
    project = (ji.get("Project") or "").strip()
    unit    = clean_unit(ji.get("Unit"))     # one printable line (web.job_meta)
    job_num = (ji.get("Job #") or "").strip()
    dtlr    = (ji.get("Detailer") or "").strip()
    edited  = (ji.get("Edited by") or "").strip()
    today   = str(ji.get("Date") or date.today())

    # The barlist is portrait; the shop drawings that follow it are landscape,
    # because a section is wide and a detailer reads it at the size it prints.
    # setPageSize on the page's own onPage callback is what makes one document
    # carry both.
    SHOP_W = landscape(letter)[0] - 1.1 * inch      # 9.9"
    SHOP_H = landscape(letter)[1] - 1.1 * inch      # 7.4"

    def _footer(canvas, doc_, usable_w=PAGE_W):
        canvas.saveState()
        y = 0.38 * inch
        canvas.setStrokeColor(_HAIR)
        canvas.setLineWidth(0.5)
        canvas.line(0.55 * inch, y + 9, 0.55 * inch + usable_w, y + 9)
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(_FAINT)
        canvas.drawString(0.55 * inch, y, f"CNSTRUCT  ·  {template_name}  ·  {today}")
        canvas.drawRightString(0.55 * inch + usable_w, y, f"Sheet {doc_.page}")
        canvas.restoreState()

    def _on_body(canvas, doc_):
        canvas.setPageSize(letter)
        _footer(canvas, doc_, PAGE_W)

    def _on_shop(canvas, doc_):
        canvas.setPageSize(landscape(letter))
        _footer(canvas, doc_, SHOP_W)

    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf, pagesize=letter,
        leftMargin=0.55*inch, rightMargin=0.55*inch,
        topMargin=0.5*inch,  bottomMargin=0.6*inch,
    )
    doc.addPageTemplates([
        PageTemplate(id="body", onPage=_on_body, pagesize=letter,
                     frames=[Frame(0.55*inch, 0.6*inch, PAGE_W,
                                   letter[1] - 1.1*inch, id="body",
                                   leftPadding=0, rightPadding=0,
                                   topPadding=0, bottomPadding=0)]),
        PageTemplate(id="shop", onPage=_on_shop, pagesize=landscape(letter),
                     frames=[Frame(0.55*inch, 0.6*inch, SHOP_W, SHOP_H, id="shop",
                                   leftPadding=0, rightPadding=0,
                                   topPadding=0, bottomPadding=0)]),
    ])
    elems = []

    # ── Header — title left, job meta right, one strong rule below ──────────
    biz = business or {}
    _name = (biz.get("business_name") or "").strip()
    meta_lines = []
    if _name:
        meta_lines.append(f"<b><font color='#141414' size='8.5'>{_esc(_name)}</font></b>")
    for lbl, val in (("Project", project), ("Unit", unit), ("Job #", job_num),
                     ("Detailer", dtlr), ("Edited by", edited), ("Date", today),
                     *(extra_meta or ())):
        if val:
            meta_lines.append(f"{lbl}  <font color='#141414'><b>{_esc(val)}</b></font>")
    contact = "  ·  ".join(x for x in [(biz.get("phone") or "").strip(),
                                       (biz.get("email") or "").strip()] if x)
    if contact:
        meta_lines.append(_esc(contact))
    meta_p = Paragraph("<br/>".join(meta_lines) or "&nbsp;", meta_l_s)

    title_cell = [
        Paragraph("REINFORCING STEEL BAR LIST", over_s),
        Spacer(1, 2),
        Paragraph(_esc(template_name), title_s),
    ]
    # Per-item description (Circular Cage and any template that adds the
    # field): a job with several piers comes back labelled instead of as a
    # stack of identical-looking sheets.  Job #/Project in the meta block are
    # per-run; this names THIS item.
    _desc = str((params_raw or {}).get("description") or "").strip()
    if _desc:
        title_cell += [Spacer(1, 3), Paragraph(_esc(_desc), desc_s)]

    hdr_cells = [[title_cell, meta_p]]
    hdr_w = [4.6*inch, 2.8*inch]

    # Logo (optional): small, far right
    _logo_uri = (biz.get("logo") or "").strip()
    if _logo_uri.startswith("data:"):
        try:
            import base64
            _raw = base64.b64decode(_logo_uri.split(",", 1)[1])
            from reportlab.lib.utils import ImageReader as _IR
            _iw, _ih = _IR(io.BytesIO(_raw)).getSize()
            _sc = min(0.85 * inch / _iw, 0.55 * inch / _ih)
            hdr_cells = [[title_cell, meta_p,
                          RLImage(io.BytesIO(_raw), width=_iw*_sc, height=_ih*_sc)]]
            hdr_w = [4.3*inch, 2.15*inch, 0.95*inch]
        except Exception:
            pass

    hdr = Table(hdr_cells, colWidths=hdr_w)
    hdr.setStyle(TableStyle([
        ("VALIGN",        (0,0),(-1,-1), "TOP"),
        ("ALIGN",         (-1,0),(-1,0), "RIGHT"),
        ("LEFTPADDING",   (0,0),(-1,-1), 0),
        ("RIGHTPADDING",  (0,0),(-1,-1), 0),
        ("TOPPADDING",    (0,0),(-1,-1), 0),
        ("BOTTOMPADDING", (0,0),(-1,-1), 6),
        ("LINEBELOW",     (0,0),(-1,-1), 1.1, _RULE),
    ]))
    elems.append(hdr)
    elems.append(Spacer(1, 0.12*inch))

    # ── Dimensions strip — inline label/value pairs, hairline below ─────────
    def _pairs_paragraph(pairs):
        # Labels wrap normally; the value stays glued to the label's last word
        # so a line never breaks between a label and its value.
        chunks = [f"<font color='#6e6e73'>{_esc(l)}</font>"
                  f"&nbsp;&nbsp;<b>{_esc(v).replace(' ', '&nbsp;')}</b>"
                  for l, v in pairs]
        return Paragraph("&nbsp;&nbsp;·&nbsp;&nbsp;".join(chunks), dims_s)

    # Every drawing this structure has, in sheet order: the page-1 detail is the
    # first of them, and the marked-up shop sheets at the back are the whole set.
    _params_diag = diagram_gallery.add_diagram_annotations(params_raw or {})
    # the export set: an old 2D detail a sheet page now covers is left out,
    # and page 1 shows the first drawing the export keeps (2026-11-15)
    _gallery = diagram_gallery.export_views(
        template_name, diagram_gallery.render_gallery(template_name, _params_diag))
    _headline = diagram_gallery.export_headline(_gallery)

    if params_raw and template:
        # Fields the header already says, or that a filled-in ring schedule
        # supersedes -- printing "Ring Spacing 16" next to a schedule of
        # "3@3, bal@12" would name a number that produced no bar on the sheet.
        _skip = {"description"} if _desc else set()
        if str(params_raw.get("ring_schedule") or "").strip():
            _skip |= {"ring_spacing_in", "top_zone_len_in", "top_zone_spacing_in"}

        entries = page_one_inputs(template, params_raw, _skip)

        computed = []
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
            _GEOM_LABELS = [
                ("x_ext_in",    "X ext"),
                ("x_inside_in", "X int"),
                ("y_ext_in",    "Y ext"),
                ("y_inside_in", "Y int"),
                ("h_adj",       "H adj"),
                ("y_bar",       "Y bar"),
                ("x_bar",       "X bar"),
                ("gut_dim",     "Gut"),
                ("l1_in",       "L1"),
                ("ab_bar_len",  "A/B bar"),
                ("x_exp_ext_in",    "X exp ext"),
                ("y_exp_ext_in",    "Y exp ext"),
                ("x_exp_inside_in", "X exp int"),
            ]
            for attr, label in _GEOM_LABELS:
                v = getattr(_p, attr, None)
                if v is not None:
                    computed.append((label, _fi(v)))
        except Exception:
            pass
        _chart = _section_chart(template_name, template, params_raw)
        if PRINT_INPUTS_BLOCK:
            computed += _chart

        # ── Diagram + side column ────────────────────────────────────────────
        # The live diagram already labels its own fields (X, T, ...), so the
        # PDF only lists what the drawing does NOT show: the remaining inputs
        # and the computed geometry, stacked quietly to the left.
        _diag_png = _headline["png"] if _headline else None
        if _diag_png and _headline.get("kind") != "detail":
            # a sheet page carries wide margins for its tags; page 1 has no
            # tags, so it gets the drawing trimmed to its ink
            _diag_png = _trim_to_ink(_diag_png)
        if _diag_png:
            # the fields the page-1 drawing labels itself: the 2D detail's
            # label table, or the clickable values of the sheet page shown
            if _headline.get("kind") == "detail":
                shown = set(getattr(diagram_gen, "_FIELD_LABELS", {})
                            .get(diagram_gen.diagram_key(template_name, _params_diag),
                                 {}).keys())
            else:
                shown = {h.get("field") for h in (_headline.get("hotspots") or [])}
            _would_list = ([(l, v) for f, l, v in entries if f not in shown]
                           + computed + ([] if PRINT_INPUTS_BLOCK else _chart))
            side = _would_list if PRINT_INPUTS_BLOCK else []
            # The drawing keeps the size it had beside the column, so taking
            # the column off never rescales a sheet Dane has already checked.
            _size_rows = ((len(_would_list) + 1) // 2 if len(_would_list) > 7
                          else len(_would_list))

            def _side_cell(l, v):
                return Paragraph(
                    f"<font color='#6e6e73' size='6.8'>{_esc(l).upper()}</font>"
                    f"<br/><b>{_esc(v)}</b>", dims_s)

            two_col = len(side) > 7
            if not side:
                side_inner = None
            elif two_col:
                half = (len(side) + 1) // 2
                pairs = list(zip(side[:half],
                                 side[half:] + [None] * (half - len(side[half:]))))
                side_rows = [[_side_cell(*a), _side_cell(*b) if b else ""]
                             for a, b in pairs]
                side_inner = Table(side_rows, colWidths=[1.25*inch, 1.25*inch])
            else:
                side_inner = Table([[_side_cell(l, v)] for l, v in side],
                                   colWidths=[1.55*inch])
            if side_inner is not None:
                side_inner.setStyle(TableStyle([
                    ("VALIGN",        (0,0),(-1,-1), "TOP"),
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 4),
                    ("TOPPADDING",    (0,0),(-1,-1), 3),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 3),
                ]))
            side_flow = [side_inner] if side_inner is not None else []

            import struct as _struct
            _png_w = _png_h = None
            if _diag_png[:8] == b'\x89PNG\r\n\x1a\n':
                _png_w = _struct.unpack('>I', _diag_png[16:20])[0]
                _png_h = _struct.unpack('>I', _diag_png[20:24])[0]
            n = len(bars)
            SIDE_W = (2.6 if two_col else 1.7) * inch if side_flow else 0.0
            MAX_H = detail_max_height_in(template_name, n, _size_rows) * inch
            MAX_W = PAGE_W - SIDE_W
            if _png_w and _png_h:
                ratio = _png_w / _png_h
                DIAG_W = min(MAX_W, MAX_H * ratio)
                DIAG_H = DIAG_W / ratio
            else:
                DIAG_W, DIAG_H = MAX_W, MAX_H
            rl_img = RLImage(io.BytesIO(_diag_png), width=DIAG_W, height=DIAG_H)

            if side_flow:
                pad = max(0.0, (PAGE_W - SIDE_W - DIAG_W) / 2)
                wrap = Table([[side_flow, rl_img]],
                             colWidths=[SIDE_W, PAGE_W - SIDE_W])
                wrap.setStyle(TableStyle([
                    ("VALIGN",        (0,0),(0,0),   "MIDDLE"),
                    ("VALIGN",        (1,0),(1,0),   "MIDDLE"),
                    ("ALIGN",         (1,0),(1,0),   "CENTRE"),
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                    ("LEFTPADDING",   (1,0),(1,0),   pad),
                    ("TOPPADDING",    (0,0),(-1,-1), 2),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 2),
                ]))
            else:
                wrap = Table([[rl_img]], colWidths=[PAGE_W])
                wrap.setStyle(TableStyle([
                    ("ALIGN",         (0,0),(-1,-1), "CENTRE"),
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                    ("TOPPADDING",    (0,0),(-1,-1), 0),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 0),
                ]))
            elems.append(wrap)
            elems.append(Spacer(1, 0.12*inch))
        else:
            # No diagram for this template — fall back to the inline strips.
            strip_rows = []
            if entries and PRINT_INPUTS_BLOCK:
                strip_rows.append([Paragraph("DIMENSIONS", sect_s),
                                   _pairs_paragraph([(l, v) for _, l, v in entries])])
            if computed and PRINT_INPUTS_BLOCK:
                strip_rows.append([Paragraph("COMPUTED", sect_s),
                                   _pairs_paragraph(computed)])
            if strip_rows:
                strip = Table(strip_rows, colWidths=[0.95*inch, PAGE_W - 0.95*inch])
                strip.setStyle(TableStyle([
                    ("VALIGN",        (0,0),(-1,-1), "TOP"),
                    ("LEFTPADDING",   (0,0),(-1,-1), 0),
                    ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                    ("TOPPADDING",    (0,0),(-1,-1), 3),
                    ("BOTTOMPADDING", (0,0),(-1,-1), 3),
                    ("LINEBELOW",     (0,-1),(-1,-1), 0.5, _HAIR),
                ]))
                elems.append(strip)
                elems.append(Spacer(1, 0.10*inch))

    # ── Barlist — hairline table, only the leg columns actually used ────────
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
    # The bend type the app shows: the rule's own, else the shape's chart
    # default (Dane 2026-11-21: "It's also not showing what bend type").
    from web.shapes import bend_num
    has_bnd = any(bend_num(b) for b in bars)

    W_MARK, W_SIZE, W_QTY, W_LEN = 0.50*inch, 0.42*inch, 0.38*inch, 0.62*inch
    W_BND = 0.36*inch if has_bnd else 0.0
    leg_w = 0.52*inch if len(legs) <= 5 else 0.45*inch
    W_SHAPE = 1.00*inch if len(legs) <= 5 else 0.88*inch
    W_NOTES = PAGE_W - (W_MARK + W_SIZE + W_QTY + W_LEN + W_SHAPE + W_BND
                        + leg_w * len(legs))

    header = ([Paragraph("MARK", hdr_l), Paragraph("SIZE", hdr_c),
               Paragraph("QTY", hdr_c),  Paragraph("LENGTH", hdr_c),
               Paragraph("SHAPE", hdr_c)]
              + ([Paragraph("BND", hdr_c)] if has_bnd else [])
              + [Paragraph(k, hdr_c) for k, _ in legs]
              + [Paragraph("NOTES", hdr_l)])
    col_w = ([W_MARK, W_SIZE, W_QTY, W_LEN, W_SHAPE]
             + ([W_BND] if has_bnd else [])
             + [leg_w] * len(legs) + [W_NOTES])

    rows = [header]
    for bar in bars:
        rows.append(
            [Paragraph(f"<b>{_esc(bar.mark or '')}</b>", cell_l),
             Paragraph(bar.size, cell_c),
             Paragraph(str(bar.qty), cell_c),
             Paragraph(bar.length_ft_in, cell_c),
             _sketch(bar, W_SHAPE - 8, 0.30*inch)]
            + ([Paragraph(_esc(bend_num(bar)), cell_c)] if has_bnd else [])
            + [Paragraph(_fdim(getattr(bar, a, None)), cell_c) for _, a in legs]
            + [Paragraph(_esc(bar.notes or ""), cell_l)])

    tbl = Table(rows, colWidths=col_w, repeatRows=1)
    ts = [
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LINEBELOW",     (0,0),(-1,0),  0.9, _RULE),           # under header
        ("LINEBELOW",     (0,1),(-1,-2), 0.5, _HAIR),           # row hairlines
        ("LINEBELOW",     (0,-1),(-1,-1), 0.9, _RULE),          # closing rule
        ("TOPPADDING",    (0,0),(-1,0),  2),
        ("BOTTOMPADDING", (0,0),(-1,0),  4),
        ("TOPPADDING",    (0,1),(-1,-1), 3),
        ("BOTTOMPADDING", (0,1),(-1,-1), 3),
        ("LEFTPADDING",   (0,0),(-1,-1), 2),
        ("RIGHTPADDING",  (0,0),(-1,-1), 2),
        ("LEFTPADDING",   (-1,0),(-1,-1), 6),                   # notes breathe
    ]
    for i, bar in enumerate(bars, start=1):
        if bar.review_flag:
            ts.append(("BACKGROUND", (0,i),(-1,i), _WARN))
    tbl.setStyle(TableStyle(ts))
    from vistadetail.engine.schema import is_draft_row
    _drafts = [bar.mark for bar in bars if is_draft_row(bar)]
    if _drafts:
        # DRAFT / NEEDS ENGINEERING REVIEW rows: never fabrication-ready
        _ban = Table([[Paragraph(
            "<b>CONTAINS DRAFT ROWS - NOT FOR FABRICATION.</b> Marks "
            + _esc(", ".join(dict.fromkeys(_drafts)))
            + " (tinted, flagged DRAFT) carry unverified engineering and need review "
            "before release.", ParagraphStyle("draftban", fontSize=8.5, leading=10.5,
                                               textColor=rc.HexColor("#8a1c1c")))]],
            colWidths=[sum(tbl._colWidths) if getattr(tbl, "_colWidths", None) else None])
        _ban.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), rc.HexColor("#fde8e8")),
                                  ("BOX", (0, 0), (-1, -1), 0.8, rc.HexColor("#8a1c1c")),
                                  ("LEFTPADDING", (0, 0), (-1, -1), 5),
                                  ("TOPPADDING", (0, 0), (-1, -1), 3),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        elems.append(_ban)
        elems.append(Spacer(1, 0.06*inch))
    elems.append(tbl)
    elems.append(Spacer(1, 0.16*inch))

    # ── Material takeoff — small, left-aligned, hairlines only ──────────────
    weight_lb = barlist_total_weight_lb(bars)
    sz_qty, sz_lf, sz_wt = _takeoff_maps(bars)
    sorted_sz = sorted(sz_wt.keys(), key=lambda s: int(s.lstrip("#")))

    wt_rows = [[Paragraph("SIZE", hdr_l), Paragraph("BARS", hdr_c),
                Paragraph("LIN FT", hdr_c), Paragraph("WEIGHT LB", hdr_c),
                Paragraph("TONS", hdr_c)]]
    for _s2 in sorted_sz:
        wt_rows.append([Paragraph(_s2, cell_l),
                        Paragraph(f"{sz_qty[_s2]:,}", num_r),
                        Paragraph(f"{sz_lf[_s2]:,.1f}", num_r),
                        Paragraph(f"{sz_wt[_s2]:,.1f}", num_r),
                        Paragraph(f"{sz_wt[_s2]/2000:,.3f}", num_r)])
    wt_rows.append([Paragraph("<b>TOTAL</b>", cell_l),
                    Paragraph(f"<b>{sum(sz_qty.values()):,}</b>", num_rb),
                    Paragraph(f"<b>{sum(sz_lf.values()):,.1f}</b>", num_rb),
                    Paragraph(f"<b>{weight_lb:,.1f}</b>", num_rb),
                    Paragraph(f"<b>{weight_lb/2000:,.3f}</b>", num_rb)])

    wt_tbl = Table(wt_rows, colWidths=[0.65*inch, 0.65*inch,
                                       0.85*inch, 0.95*inch, 0.75*inch],
                   hAlign="LEFT")
    wt_tbl.setStyle(TableStyle([
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LINEBELOW",     (0,0),(-1,0),  0.9, _RULE),
        ("LINEBELOW",     (0,1),(-1,-2), 0.5, _HAIR),
        ("LINEABOVE",     (0,-1),(-1,-1), 0.9, _RULE),
        ("TOPPADDING",    (0,0),(-1,-1), 3),
        ("BOTTOMPADDING", (0,0),(-1,-1), 3),
        ("LEFTPADDING",   (0,0),(-1,-1), 2),
        ("RIGHTPADDING",  (0,0),(-1,-1), 2),
    ]))
    _held = [b for b in bars if getattr(b, "length_withheld", False)]
    _takeoff = [Paragraph("MATERIAL TAKEOFF", sect_s), Spacer(1, 4), wt_tbl]
    if _held:   # withheld cut lengths contribute nothing above: say so, never imply complete
        _takeoff += [Spacer(1, 3), Paragraph(
            f"<b>Incomplete:</b> excludes {sum(b.qty for b in _held)} bar(s) in "
            f"{len(_held)} row(s) whose cut length is WITHHELD pending review "
            f"(marks {', '.join(b.mark for b in _held)}).", cell_l)]
    elems.append(KeepTogether(_takeoff))

    # ── Shop drawings — every view, one landscape sheet each ────────────────
    # A barlist says what to bend; these say where it goes. Detailers and
    # contractors work off the marked-up sections, so all of them ship, not
    # just the one the title page shows.
    if _gallery:
        from web.pdf_shopdrawings import build_pages as _shop_pages

        # A view the policy marks ZERO never falls back to the template-wide
        # map (build_pages also skips it outright).
        _no_marks = {v["name"] for v in _gallery
                     if not v.get("supports_bar_marks", True)}

        def _zone_map_for(view_name):
            if view_name in _no_marks:
                return {}
            return (bar_zones.zone_map_all(template_name, view_name)
                    or bar_zones.zone_map_all(template_name))

        sub = "  ·  ".join(x for x in (template_name, project, unit, job_num) if x)
        if shop_subtitle is not None:
            sub = shop_subtitle
        sheets = _shop_pages(_gallery, bars, _zone_map_for, template_name,
                             SHOP_W, SHOP_H, sub, shop_label)
        elems.append(NextPageTemplate("shop"))
        elems.append(PageBreak())
        for i, sheet in enumerate(sheets):
            if i:
                elems.append(PageBreak())
            elems.append(sheet)

    if as_story:
        return elems
    doc.build(elems)
    return buf.getvalue()
