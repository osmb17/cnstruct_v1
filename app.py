"""
CNSTRUCT 1.0 — Rebar Detail Generator
Streamlit web app  ·  streamlit run app.py
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re
import zipfile
from datetime import date

import pandas as pd
import streamlit as st

from web import assistant as asst
from web import defaults as dflt
from web.caltrans_tables import caltrans_lookup

def _api_key_available() -> bool:
    """Check for API key in Streamlit secrets (cloud) or env var (local)."""
    try:
        if st.secrets.get("ANTHROPIC_API_KEY"):
            return True
    except Exception:
        pass
    return bool(os.environ.get("ANTHROPIC_API_KEY"))
from web import diagram_gen
from web import history as hist
from vistadetail.engine.schema import fmt_ft
from vistadetail.engine.calculator import barlist_to_rows, barlist_total_weight_lb, generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_NAMES, TEMPLATE_REGISTRY

# ── Init ──────────────────────────────────────────────────────────────────────

@st.cache_resource
def _init():
    hist.init_db()

_init()

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="CNSTRUCT 1.0",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
/* ── Hide Streamlit chrome ────────────────────────────────────── *
 * Removes all default Streamlit UI elements so the app looks like
 * a standalone tool, not a Streamlit demo:
 *   - collapsedControl: the sidebar toggle arrow
 *   - stHeader: the top bar with Share, Star, GitHub, and deploy menu
 *   - MainMenu: the hamburger (three-dot) menu in the top-right
 *   - stDecoration: the thin colored line across the top of the page
 * Also set toolbarMode = "minimal" in .streamlit/config.toml.       */
[data-testid="collapsedControl"] { display: none; }
header[data-testid="stHeader"] { display: none !important; }
#MainMenu { visibility: hidden; }
[data-testid="stDecoration"] { display: none !important; }

.block-container {
    padding-top: 1.5rem !important;
    padding-bottom: 2rem !important;
    max-width: 1380px !important;
}

/* Page background */
.stApp { background-color: #f5f6fa !important; }

/* ── Typography ─────────────────────────────────────────────── */
h1, h2, h3, .stMarkdown h2 {
    font-weight: 700 !important;
    letter-spacing: -0.3px !important;
    color: #1a1d23 !important;
}

/* ── Header card ─────────────────────────────────────────────── */
div[data-testid="stVerticalBlock"] > div:first-child {
    /* handled by columns below */
}

/* ── Metric cards ────────────────────────────────────────────── */
[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid #e8eaed;
    border-radius: 10px;
    padding: 1rem 1.25rem !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}
[data-testid="stMetricLabel"] {
    font-size: 0.75rem !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.5px !important;
    color: #6c737a !important;
}
[data-testid="stMetricValue"] {
    font-size: 1.6rem !important;
    font-weight: 700 !important;
    color: #1c3461 !important;
}

/* ── Buttons ─────────────────────────────────────────────────── */
div[data-testid="column"] > div > div > div > button,
div[data-testid="column"] > div > div > div > div > button {
    border-radius: 7px !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    height: 2.3rem !important;
    border: 1.5px solid #e0e3e8 !important;
    background: #ffffff !important;
    color: #2d3748 !important;
    transition: all 0.15s ease !important;
    box-shadow: 0 1px 2px rgba(0,0,0,0.05) !important;
}
div[data-testid="column"] > div > div > div > button:hover {
    border-color: #1c3461 !important;
    color: #1c3461 !important;
    box-shadow: 0 2px 6px rgba(28,52,97,0.12) !important;
}
/* Primary generate button */
div[data-testid="column"] > div > div > div > button[kind="primary"],
button[data-testid="baseButton-primary"] {
    background: #1c3461 !important;
    color: #ffffff !important;
    border-color: #1c3461 !important;
    box-shadow: 0 2px 6px rgba(28,52,97,0.25) !important;
}
button[data-testid="baseButton-primary"]:hover {
    background: #16295a !important;
    box-shadow: 0 3px 10px rgba(28,52,97,0.35) !important;
}

/* ── Download buttons ────────────────────────────────────────── */
a[data-testid="stDownloadButton"] button,
div[data-testid="stDownloadButton"] button {
    border-radius: 7px !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    height: 2.3rem !important;
    border: 1.5px solid #e0e3e8 !important;
    background: #ffffff !important;
    color: #2d3748 !important;
    box-shadow: 0 1px 2px rgba(0,0,0,0.05) !important;
}

/* ── DataFrames ──────────────────────────────────────────────── */
[data-testid="stDataFrame"] {
    border-radius: 10px !important;
    border: 1px solid #e8eaed !important;
    overflow: hidden !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.06) !important;
}

/* ── Tabs ────────────────────────────────────────────────────── */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
    background: transparent !important;
    border-bottom: 2px solid #e8eaed !important;
    gap: 0.25rem !important;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
    border-radius: 7px 7px 0 0 !important;
    font-weight: 600 !important;
    font-size: 0.83rem !important;
    color: #6c737a !important;
    padding: 0.5rem 1rem !important;
    border-bottom: 2px solid transparent !important;
    background: transparent !important;
}
[data-testid="stTabs"] [aria-selected="true"] {
    color: #1c3461 !important;
    border-bottom: 2px solid #1c3461 !important;
    background: transparent !important;
}

/* ── Template group selector (top-level radio = tab bar) ─────── */
[data-testid="stRadio"]:has(> div > label:first-child) > div {
    gap: 0 !important;
}
/* Group radio — bold pill buttons */
div[data-testid="stRadio"]:first-of-type > div[role="radiogroup"] {
    gap: 4px !important;
    flex-wrap: wrap !important;
}
div[data-testid="stRadio"]:first-of-type label {
    background: #f0f2f6 !important;
    border-radius: 20px !important;
    padding: 4px 14px !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    color: #4a5568 !important;
    border: 1px solid #e2e8f0 !important;
    cursor: pointer !important;
}
div[data-testid="stRadio"]:first-of-type label:has(input:checked) {
    background: #1c3461 !important;
    color: #ffffff !important;
    border-color: #1c3461 !important;
}
div[data-testid="stRadio"]:first-of-type label:has(input:checked) p,
div[data-testid="stRadio"]:first-of-type label:has(input:checked) span,
div[data-testid="stRadio"]:first-of-type label:has(input:checked) div {
    color: #ffffff !important;
}
div[data-testid="stRadio"]:first-of-type input[type="radio"] {
    display: none !important;
}
/* Sub-template radio — lighter smaller pills */
div[data-testid="stRadio"]:nth-of-type(2) > div[role="radiogroup"] {
    gap: 4px !important;
    flex-wrap: wrap !important;
    margin-top: 2px !important;
}
div[data-testid="stRadio"]:nth-of-type(2) label {
    background: #ffffff !important;
    border-radius: 14px !important;
    padding: 2px 11px !important;
    font-weight: 500 !important;
    font-size: 0.78rem !important;
    color: #4a5568 !important;
    border: 1px solid #d1d5db !important;
    cursor: pointer !important;
}
div[data-testid="stRadio"]:nth-of-type(2) label:has(input:checked) {
    background: #e8edf7 !important;
    color: #1c3461 !important;
    border-color: #1c3461 !important;
    font-weight: 700 !important;
}
div[data-testid="stRadio"]:nth-of-type(2) label:has(input:checked) p,
div[data-testid="stRadio"]:nth-of-type(2) label:has(input:checked) span,
div[data-testid="stRadio"]:nth-of-type(2) label:has(input:checked) div {
    color: #1c3461 !important;
}
div[data-testid="stRadio"]:nth-of-type(2) input[type="radio"] {
    display: none !important;
}

/* ── Expanders ───────────────────────────────────────────────── */
[data-testid="stExpander"] {
    border: 1px solid #e8eaed !important;
    border-radius: 10px !important;
    background: #ffffff !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04) !important;
}
[data-testid="stExpander"] summary {
    font-weight: 600 !important;
    color: #2d3748 !important;
    font-size: 0.86rem !important;
}

/* ── Input fields ────────────────────────────────────────────── */
[data-testid="stNumberInput"] > div,
[data-testid="stTextInput"] > div > div,
[data-testid="stSelectbox"] > div > div {
    border-radius: 7px !important;
    background: #ffffff !important;
    border: 1px solid #dce0e8 !important;
}
.stNumberInput input, .stTextInput input {
    background: #ffffff !important;
    color: #1a1d23 !important;
}

/* ── Image panel ─────────────────────────────────────────────── */
[data-testid="stImage"] {
    border-radius: 10px !important;
    overflow: hidden !important;
    border: 1px solid #e8eaed !important;
    box-shadow: 0 1px 4px rgba(0,0,0,0.07) !important;
}

/* ── Info / warning / success boxes ─────────────────────────── */
[data-testid="stAlert"] {
    border-radius: 8px !important;
    border-left-width: 4px !important;
}

/* ── Divider ─────────────────────────────────────────────────── */
hr {
    border-color: #e8eaed !important;
    margin: 0.75rem 0 !important;
}

/* ── Chat — user bubble (right-aligned) ──────────────────────── */
.cnstruct-user-msg {
    display: flex;
    justify-content: flex-end;
    margin: 8px 0 8px 56px;
}
.cnstruct-user-bubble {
    background: #1c3461;
    color: #ffffff;
    border-radius: 20px 20px 4px 20px;
    padding: 10px 16px;
    font-size: 0.88rem;
    line-height: 1.6;
    white-space: pre-wrap;
    word-break: break-word;
}

/* ── Chat — AI message (st.chat_message) ─────────────────────── */
[data-testid="stChatMessage"] {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 4px 0 !important;
    margin: 4px 0 !important;
}
/* Navy avatar circle */
[data-testid="stChatMessageAvatarContainer"] {
    background: #1c3461 !important;
    border-radius: 50% !important;
}
[data-testid="stChatMessageAvatarContainer"] svg {
    color: #ffffff !important;
    fill: #ffffff !important;
}

/* ── Chat — input bar ────────────────────────────────────────── */
[data-testid="stChatInput"] > div {
    border-radius: 28px !important;
    border: 2px solid #e4e8f0 !important;
    background: #ffffff !important;
    box-shadow: 0 2px 10px rgba(0,0,0,0.06) !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
}
[data-testid="stChatInput"] > div:focus-within {
    border-color: #1c3461 !important;
    box-shadow: 0 2px 14px rgba(28,52,97,0.14) !important;
}
[data-testid="stChatInput"] textarea {
    background: transparent !important;
    font-size: 0.91rem !important;
    padding: 13px 20px !important;
    color: #1a1d23 !important;
    border: none !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: #aab0bb !important;
}
[data-testid="stChatInputSubmitButton"] button {
    background: #1c3461 !important;
    border-radius: 50% !important;
    width: 34px !important;
    height: 34px !important;
    margin: 7px 8px 7px 0 !important;
    border: none !important;
    box-shadow: none !important;
}
[data-testid="stChatInputSubmitButton"] button:hover {
    background: #16295a !important;
}
[data-testid="stChatInputSubmitButton"] svg {
    fill: #ffffff !important;
    color: #ffffff !important;
}

/* ── Section labels ──────────────────────────────────────────── */
label[data-testid="stWidgetLabel"] {
    font-weight: 600 !important;
    font-size: 0.83rem !important;
    color: #374151 !important;
}

/* ── Input group section header ──────────────────────────────── */
.inp-section {
    font-size: 0.68rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.8px !important;
    text-transform: uppercase !important;
    color: #8a93a2 !important;
    margin: 0.75rem 0 0.1rem 0 !important;
    padding-bottom: 0.25rem !important;
    border-bottom: 1px solid #e8eaed !important;
    display: block !important;
}

/* ── Disabled / computed read-only fields ─────────────────────── */
input[disabled], textarea[disabled] {
    background: #f2f4f7 !important;
    color: #8a93a2 !important;
    -webkit-text-fill-color: #8a93a2 !important;
    border-color: #e2e6ec !important;
    cursor: default !important;
}
[data-testid="stTextInput"] div:has(input[disabled]) {
    background: #f2f4f7 !important;
    border-color: #e2e6ec !important;
}
/* Dim the label for disabled fields */
[data-testid="stTextInput"]:has(input[disabled]) label {
    color: #9aa0ab !important;
    font-weight: 500 !important;
}
</style>
""", unsafe_allow_html=True)


# ── Input widget helpers ──────────────────────────────────────────────────────

def _is_bool_float(f) -> bool:
    return f.dtype == float and f.min == 0.0 and f.max == 1.0

def _float_step_fmt(f):
    vals = [v for v in [f.min, f.max, f.default] if v is not None]
    all_whole = all(v == int(v) for v in vals)
    rng = (f.max - f.min) if f.min is not None and f.max is not None else 100.0
    if all_whole and rng > 3:
        return 1.0, "%.0f"
    return (0.25, "%.2f") if rng <= 10 else (0.5, "%.1f")

# ── Ft-inches parsing / formatting ───────────────────────────────────────────

def _parse_ft_in(s: str) -> float | None:
    """Parse a feet-inches string to decimal feet.

    Accepted formats:  5'-6"  5'6  5-6  5' 6"  5.5  5'-11 3/8"  0
    Returns None if the string cannot be parsed.
    """
    if s is None:
        return None
    s = str(s).strip().rstrip('"\'').strip()
    if not s:
        return None
    # Plain number (decimal feet)
    try:
        return float(s)
    except ValueError:
        pass
    # Separator between feet and inches: ' and/or - with optional spaces
    _SEP = r"(?:['\u2032]\s*-?\s*|-\s*)"
    # Feet-inches with fractional inches:  5'-11 3/8  or  2'-11 3/8
    m = re.match(r"(\d+)\s*" + _SEP + r"(\d+)\s+(\d+)/(\d+)", s)
    if m:
        return int(m.group(1)) + (int(m.group(2)) + int(m.group(3)) / int(m.group(4))) / 12.0
    # Feet-inches:  5'-6  or  5'6  or  5-6
    m = re.match(r"(\d+)\s*" + _SEP + r"(\d+(?:\.\d+)?)\s*$", s)
    if m:
        return int(m.group(1)) + float(m.group(2)) / 12.0
    # Just feet with optional tick:  5'  or  5
    m = re.match(r"(\d+(?:\.\d+)?)\s*['\u2032]?\s*$", s)
    if m:
        return float(m.group(1))
    return None



def _parse_ft_params(template, params_raw: dict) -> list[str]:
    """Parse ft-in text values in *params_raw* **in-place** to decimal floats.

    Returns a list of validation error strings (empty on success).
    """
    errors: list[str] = []
    for f in template.inputs:
        raw = params_raw.get(f.name)
        if f.dtype == float and f.name.endswith("_ft") and isinstance(raw, str):
            parsed = _parse_ft_in(raw)
            if parsed is not None:
                params_raw[f.name] = parsed
            else:
                label = getattr(f, "label", f.name.replace("_", " ").title())
                errors.append(f"Cannot parse dimension '{raw}' for {label}")
    return errors


def _widget(f, key_prefix="", container=None):
    """Render one input widget. Returns (name, value)."""
    target = container or st
    label = f.label or f.name
    key   = f"{key_prefix}__{f.name}"
    hint  = f.hint or None

    if _is_bool_float(f):
        v = target.checkbox(label, value=bool(f.default), key=key, help=hint)
        return f.name, 1.0 if v else 0.0

    if f.choices and f.dtype == str:
        # Only string-typed fields keep a selectbox (bar size, grate type, plan type …).
        # Numeric fields with choices (span_ft, cover_ft, pipe dia …) fall through to
        # number_input so detailers can enter any custom dimension.
        choices = list(f.choices)
        idx = choices.index(f.default) if f.default in choices else 0
        return f.name, target.selectbox(label, choices, index=idx, key=key, help=hint)

    if f.dtype == int:
        lo = int(f.min) if f.min is not None else 0
        hi = int(f.max) if f.max is not None else 9999
        dv = int(f.default) if f.default is not None else lo
        return f.name, target.number_input(label, min_value=lo, max_value=hi,
                                           value=dv, step=1, key=key, help=hint)

    if f.dtype == float:
        # Feet-dimension fields → text input with ft-in format
        if f.name.endswith("_ft"):
            dv = float(f.default) if f.default is not None else 0.0
            dv_str = fmt_ft(dv)
            # Seed session state ONLY on first render — never overwrite user input
            if key not in st.session_state:
                st.session_state[key] = dv_str
            return f.name, target.text_input(label, key=key,
                                             help=hint,
                                             placeholder="e.g. 5'-6\"")
        lo  = float(f.min) if f.min is not None else 0.0
        hi  = float(f.max) if f.max is not None else 9999.0
        dv  = float(f.default) if f.default is not None else lo
        step, fmt = _float_step_fmt(f)
        return f.name, target.number_input(label, min_value=lo, max_value=hi,
                                           value=dv, step=step, format=fmt,
                                           key=key, help=hint)

    dv = str(f.default) if f.default is not None else ""
    return f.name, target.text_input(label, value=dv, key=key, help=hint)


def _section_label(text: str) -> None:
    """Render a small all-caps section divider label in the input panel."""
    st.markdown(f'<span class="inp-section">{text}</span>', unsafe_allow_html=True)


def _readonly_field(label: str, value: str, help: str = "", key: str = "") -> None:
    """Editable field pre-filled with a computed default. User can override."""
    _key = key or f"_ro_{label.replace(' ', '_').replace('/', '_')}"
    if _key not in st.session_state:
        st.session_state[_key] = value
    st.text_input(label, key=_key, help=help)


# ── Export helpers ────────────────────────────────────────────────────────────

def _make_csv(bars) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(barlist_to_rows(bars))
    return buf.getvalue()

def _make_xml(bars, template_name, job_info=None) -> str:
    """Generate a simple XML barlist export."""
    from xml.etree.ElementTree import Element, SubElement, tostring
    from xml.dom.minidom import parseString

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
        if b.leg_a_in:
            bar_el.set("leg_a_in", f"{b.leg_a_in:.2f}")
        if b.leg_b_in:
            bar_el.set("leg_b_in", f"{b.leg_b_in:.2f}")
        if b.leg_c_in:
            bar_el.set("leg_c_in", f"{b.leg_c_in:.2f}")
        if b.notes:
            bar_el.set("notes", b.notes)
    return parseString(tostring(root, encoding="unicode")).toprettyxml(indent="  ")


def _make_xlsx(bars, template_name, job_info=None) -> bytes:
    """
    Generate a formatted Excel (.xlsx) barlist.

    Columns: Mark | Size | Qty | Length | Shape | Bend # | A | B | C | D | G | Notes
    Row 1:   job header block (Project, Job #, Detailer, Date)
    Row 3+:  barlist data with Vista Steel–blue header row.
    """
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Barlist"

    ji = job_info or {}
    BLUE  = "1C3461"
    WHITE = "FFFFFF"
    LGRAY = "F2F4F7"

    # ── Header block (rows 1–2) ──────────────────────────────────────────────
    header_font = Font(bold=True, color=WHITE, size=11)
    header_fill = PatternFill("solid", fgColor=BLUE)
    hdr_fields = [
        ("Template", template_name),
        ("Project",  ji.get("Project", "")),
        ("Job #",    ji.get("Job #", "")),
        ("Detailer", ji.get("Detailer", "")),
        ("Date",     str(ji.get("Date", ""))),
    ]
    for col, (label, value) in enumerate(hdr_fields, start=1):
        lc = ws.cell(row=1, column=col, value=label)
        lc.font = header_font
        lc.fill = header_fill
        lc.alignment = Alignment(horizontal="center")
        vc = ws.cell(row=2, column=col, value=value)
        vc.alignment = Alignment(horizontal="center")
        vc.font = Font(size=10)

    # ── Column headers (row 4) ───────────────────────────────────────────────
    COLS = ["Mark", "Size", "Qty", "Length", "Shape", "Bend #",
            "A", "B", "C", "D", "E", "F", "G", "O", "R", "Notes"]
    COL_WIDTHS = [8, 7, 6, 10, 8, 8, 7, 7, 7, 7, 7, 7, 7, 7, 7, 35]

    col_font  = Font(bold=True, color=WHITE, size=10)
    col_fill  = PatternFill("solid", fgColor=BLUE)
    thin      = Side(style="thin", color="CCCCCC")
    cell_border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for ci, (col_name, col_w) in enumerate(zip(COLS, COL_WIDTHS), start=1):
        c = ws.cell(row=4, column=ci, value=col_name)
        c.font  = col_font
        c.fill  = col_fill
        c.alignment = Alignment(horizontal="center")
        c.border = cell_border
        ws.column_dimensions[get_column_letter(ci)].width = col_w

    # ── Bar rows (starting row 5) ────────────────────────────────────────────
    def _opt_in(v):
        if v is None:
            return ""
        return f'{v:.3f}"'.rstrip("0").rstrip(".")  # e.g. 12" or 12.5"

    for ri, b in enumerate(bars, start=5):
        fill = PatternFill("solid", fgColor=LGRAY) if ri % 2 == 0 else None
        row_data = [
            b.mark,
            b.size,
            b.qty,
            b.length_ft_in,
            b.shape or "",
            _bend_num(b),
            _opt_in(b.leg_a_in),
            _opt_in(b.leg_b_in),
            _opt_in(b.leg_c_in),
            _opt_in(b.leg_d_in),
            _opt_in(b.leg_e_in),
            _opt_in(b.leg_f_in),
            _opt_in(b.leg_g_in),
            _opt_in(b.leg_o_in),
            _opt_in(b.leg_r_in),
            b.notes or "",
        ]
        for ci, val in enumerate(row_data, start=1):
            c = ws.cell(row=ri, column=ci, value=val)
            c.font   = Font(size=10)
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


def _make_pdf(bars, template_name, job_info=None,
              params_raw=None, template=None) -> bytes:
    """Delegate to web.pdf_gen.make_pdf (standalone, no Streamlit dep)."""
    from web.pdf_gen import make_pdf
    return make_pdf(bars, template_name, job_info, params_raw, template)


# ── Bar shape rendering — see web/shapes.py ─────────────────────────────────
from web.shapes import bar_shape_uri as _bar_shape_svg_impl, bend_num as _bend_num_impl


def _bend_num(bar) -> str:
    return _bend_num_impl(bar)


def _bar_shape_svg(shape: str) -> str:
    return _bar_shape_svg_impl(shape)


# ── Smart field predictions ───────────────────────────────────────────────────
# Maps template → [(trigger_field, target_field, fn(trigger_val) → suggested_val)]
# When the trigger field changes, the target is auto-suggested.
# Rules are grounded in Caltrans standard sizing conventions.
def _ft_predict(v, fn=lambda x: x):
    """Parse ft-in string, apply *fn*, re-format to ft-in."""
    parsed = _parse_ft_in(str(v)) if isinstance(v, str) else v
    if parsed is None:
        return v
    return fmt_ft(fn(float(parsed)))


_FIELD_PREDICTIONS: dict[str, list] = {
    # G2 Inlet: no predictions — Y is fixed, Interior X derived in custom block
    # G2 Expanded Inlet: no auto X→Y (user complained about crosstalk)
    "Box Culvert": [
        ("clear_span_ft", "clear_rise_ft", lambda v: _ft_predict(v)),
    ],
    "Junction Structure": [
        ("inside_length_ft", "inside_width_ft",  lambda v: _ft_predict(v)),
        ("inside_length_ft", "inside_depth_ft",  lambda v: _ft_predict(v, lambda x: x + 1.0)),
    ],
}

def _cut_optimize(bars, stock_len_in):
    by_size = defaultdict(list)
    for b in bars:
        by_size[b.size].extend([b.length_in] * b.qty)
    results = []
    for size in sorted(by_size.keys(), key=lambda s: int(s.lstrip("#"))):
        all_l = by_size[size]
        oversized = [l for l in all_l if l > stock_len_in]
        lengths = sorted([l for l in all_l if l <= stock_len_in], reverse=True)
        sticks_c: list[list[float]] = []
        sticks_r: list[float] = []
        for length in lengths:
            placed = False
            for i, rem in enumerate(sticks_r):
                if rem >= length:
                    sticks_c[i].append(length)
                    sticks_r[i] -= length
                    placed = True
                    break
            if not placed:
                sticks_c.append([length])
                sticks_r.append(stock_len_in - length)
        manifest = [{"Size": size, "Stick #": i+1,
                     "Cuts": " | ".join(_fmt_in(l) for l in sorted(c, reverse=True)),
                     "_cuts_raw": sorted(c, reverse=True),
                     "# Pcs": len(c), "Waste": _fmt_in(r), "Waste (in)": round(r, 2)}
                    for i, (c, r) in enumerate(zip(sticks_c, sticks_r))]
        n = len(sticks_c)
        tot_ord = n * stock_len_in
        used = sum(lengths)
        waste = sum(sticks_r)
        results.append({
            "Size": size, "Sticks": n, "Stock (ft)": stock_len_in/12,
            "Ordered (ft)": round(tot_ord/12,1), "Used (ft)": round(used/12,1),
            "Waste (ft)": round(waste/12,1), "Waste %": round(waste/tot_ord*100,1) if tot_ord else 0,
            "_oversized": len(oversized), "_manifest": manifest,
        })
    return results

def _manifest_csv(results) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Size","Stick #","Cuts","# Pcs","Waste","Waste (in)"])
    for r in results:
        for row in r["_manifest"]:
            w.writerow([row["Size"],row["Stick #"],row["Cuts"],row["# Pcs"],row["Waste"],row["Waste (in)"]])
        w.writerow([])
    return buf.getvalue()


def _draw_cuts_chart(results, stock_len_in):
    """Horizontal bar chart showing each stick's cut layout. Returns a matplotlib Figure."""
    import matplotlib.pyplot as plt

    _PALETTE = ["#1c3461","#2e6fce","#4ca3dd","#7ec8e3","#a8d8ea","#f4a261","#e76f51","#9b59b6"]
    _WASTE_CLR = "#e8eaed"
    _WASTE_EDGE = "#c8cdd4"

    total_rows = sum(len(r["_manifest"]) for r in results)
    fig_h = max(2.5, min(total_rows * 0.38 + len(results) * 0.5, 14))
    fig, ax = plt.subplots(figsize=(9, fig_h), facecolor="#f5f6fa")
    ax.set_facecolor("#f5f6fa")

    y = 0
    yticks, ytick_labels = [], []

    for r in results:
        for stick in r["_manifest"]:
            cuts = stick["_cuts_raw"]
            waste_in = stick["Waste (in)"]
            x = 0.0
            for j, cut in enumerate(cuts):
                frac = cut / stock_len_in
                ax.barh(y, frac, left=x / stock_len_in,
                        color=_PALETTE[j % len(_PALETTE)], height=0.65,
                        edgecolor="white", linewidth=0.4)
                if frac > 0.06:
                    ax.text(x / stock_len_in + frac / 2, y,
                            f"{cut/12:.1f}'", va="center", ha="center",
                            fontsize=6.5, color="white", fontweight="bold")
                x += cut
            if waste_in > 0:
                wfrac = waste_in / stock_len_in
                ax.barh(y, wfrac, left=x / stock_len_in,
                        color=_WASTE_CLR, height=0.65,
                        edgecolor=_WASTE_EDGE, linewidth=0.4)
                if wfrac > 0.06:
                    ax.text(x / stock_len_in + wfrac / 2, y,
                            f"W {waste_in/12:.1f}'", va="center", ha="center",
                            fontsize=5.5, color="#888")
            yticks.append(y)
            ytick_labels.append(f"{r['Size']} #{stick['Stick #']}")
            y += 1

    ax.set_xlim(0, 1)
    ax.set_yticks(yticks)
    ax.set_yticklabels(ytick_labels, fontsize=7, color="#374151")
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.set_xlabel("Fraction of stock length", fontsize=8, color="#6c737a")
    ax.tick_params(axis="x", colors="#6c737a", labelsize=7)
    ax.tick_params(axis="y", length=0)
    for spine in ax.spines.values():
        spine.set_color("#e8eaed")
    ax.set_title("Stick Cut Layout", fontsize=9, fontweight="bold", color="#1a1d23", pad=8)
    plt.tight_layout(pad=1.2)
    return fig


# ── Template usage stats (from history) ──────────────────────────────────────

@st.cache_data(ttl=30)
def _template_stats(template_name: str) -> str:
    runs = hist.list_runs(200)
    tmpl_runs = [r for r in runs if r["template_name"] == template_name]
    n = len(tmpl_runs)
    if n == 0:
        return "No runs yet"
    return f"{n} run{'s' if n != 1 else ''}  ·  history tracked"




# ═════════════════════════════════════════════════════════════════════════════
# TEMPLATE ORDER — preferred display order for the dropdown
# ═════════════════════════════════════════════════════════════════════════════

_PREFERRED_ORDER = [
    "G2 Inlet", "G2 Inlet Top", "G2 Expanded Inlet", "G2 Expanded Inlet Top",
    "G1 Inlet", "G3 Inlet", "G4 Inlet", "G5 Inlet", "G6 Inlet",
    "Straight Headwall", "L Headwall",
    "Box Culvert", "Double Box Culvert", "Junction Structure",
    "Wingwall",
]
# Only show templates that are actually registered — names in _PREFERRED_ORDER
# that haven't been deployed yet are silently skipped rather than crashing.
_ORDERED_TEMPLATES = [t for t in _PREFERRED_ORDER if t in TEMPLATE_REGISTRY] + [
    t for t in TEMPLATE_NAMES if t not in _PREFERRED_ORDER
]


# ═════════════════════════════════════════════════════════════════════════════
# HEADER
# ═════════════════════════════════════════════════════════════════════════════

st.markdown(
    "<div style='display:flex;align-items:center;gap:10px;margin-bottom:6px'>"
    "<span style='background:#1c3461;color:#fff;border-radius:7px;padding:5px 11px;"
    "font-weight:800;font-size:1rem;letter-spacing:0.5px'>CNSTRUCT</span>"
    "<span style='font-size:1.35rem;font-weight:700;color:#1a1d23'>Rebar Detail Generator</span>"
    "<span style='font-size:0.75rem;color:#8a909a;margin-left:4px'>Vista Steel · v1.0</span>"
    "</div>",
    unsafe_allow_html=True,
)

# ── Structure type selector ───────────────────────────────────────────────────
template_name = st.selectbox(
    "Structure Type", _ORDERED_TEMPLATES,
    key="template_select", label_visibility="collapsed",
)

# Job info row (compact)
j1, j2, j3, j4 = st.columns(4)
detailer   = j1.text_input("Detailer", key="detailer", placeholder="Initials")
job_name   = j2.text_input("Project",  key="job_name", placeholder="Project name")
job_number = j3.text_input("Job #",    key="job_number", placeholder="2024-001")
run_date   = j4.date_input("Date",     value=date.today(), key="run_date")

# Template change → clear results
if template_name != st.session_state.get("_last_template"):
    st.session_state._last_template = template_name
    for _k in ("bars", "log_lines", "warnings", "error", "_pdf_bytes"):
        st.session_state.pop(_k, None)

template = TEMPLATE_REGISTRY.get(template_name)
if template is None:
    st.error(f"Template '{template_name}' is not available in this deployment. Please select another structure type.")
    st.stop()

st.markdown("---")

# ═════════════════════════════════════════════════════════════════════════════
# STATE  — bars captured AFTER generate block so new results are available
# ═════════════════════════════════════════════════════════════════════════════

generate_btn = st.session_state.pop("_gen_bottom", False)

if generate_btn:
    st.session_state.pop("error", None)

if generate_btn:
    # Build params_raw from current widget values.
    # Key format must match exactly what _widget() produces:
    #   primary_{template.name}__{field}  and  adv_{template.name}__{field}
    params_raw: dict = {}
    for f in template.inputs:
        key     = f"primary_{template.name}__{f.name}"
        adv_key = f"adv_{template.name}__{f.name}"
        if key in st.session_state:
            params_raw[f.name] = st.session_state[key]
        elif adv_key in st.session_state:
            params_raw[f.name] = st.session_state[adv_key]
        else:
            params_raw[f.name] = f.default

    # ── Carry synthetic h1_ft (headwall) into params_raw ─────────────────
    _h1_ss_key = f"primary_{template.name}__h1_ft"
    if _h1_ss_key in st.session_state and st.session_state[_h1_ss_key]:
        _h1_parsed = _parse_ft_in(str(st.session_state[_h1_ss_key]))
        if _h1_parsed is not None:
            params_raw["h1_ft"] = _h1_parsed

    # ── Parse ft-in text values to floats ────────────────────────────────
    _ft_errors = _parse_ft_params(template, params_raw)

    # ── Pre-flight input validation ───────────────────────────────────────
    # Fields where 0 is a valid sentinel (auto-calculate), not an error
    _ZERO_OK = {"footing_width_ft", "cover_ft"}

    _validation_errors: list[str] = list(_ft_errors)
    for f in template.inputs:
        val = params_raw.get(f.name)
        if val is None:
            continue
        if f.dtype in (int, float):
            try:
                num = float(val) if val != "" else 0.0
            except (TypeError, ValueError):
                continue   # already captured by _ft_errors
            if f.name.endswith("_ft") and num <= 0 and f.name not in _ZERO_OK:
                _label = f.label if hasattr(f, "label") else f.name.replace("_", " ").title()
                _validation_errors.append(f"{_label} must be greater than zero (got {val})")
            if f.name == "num_structures" and num < 1:
                _validation_errors.append(f"Number of structures must be at least 1 (got {val})")

    if _validation_errors:
        st.session_state.error = "**Input problems:**\n" + "\n".join(
            f"- {e}" for e in _validation_errors)
        st.session_state.bars       = None
        st.session_state._pdf_bytes = None
    else:
        # ── Run engine ────────────────────────────────────────────────────
        log = ReasoningLogger(None)
        with st.spinner("Running engine..."):
            try:
                b = generate_barlist(template, params_raw, log, call_ai=False)
                st.session_state.bars        = b
                st.session_state.log_lines   = log.get_lines()
                st.session_state.warnings    = [ln for ln in log.get_lines() if ln[1].strip()=="WARN"]
                st.session_state.error       = None
                st.session_state.explanation = None   # clear old explanation
                st.session_state._gen_params_hash = hashlib.md5(
                    json.dumps(params_raw, sort_keys=True, default=str).encode()
                ).hexdigest()[:12]
                _template_stats.clear()
                # Pre-compute PDF so download_button always serves a stable blob
                # (avoids the first-click-wrong-file issue caused by render-time recompute)
                try:
                    _pdf_ji = {"Project": job_name, "Job #": job_number,
                               "Detailer": detailer, "Date": str(run_date)}
                    st.session_state._pdf_bytes = _make_pdf(
                        b, template_name, _pdf_ji,
                        params_raw=params_raw, template=template)
                except BaseException:
                    # BaseException (not just Exception) ensures StopIteration
                    # and other non-Exception subclasses don't crash the app
                    # on Python 3.12+ where exception handling semantics differ.
                    st.session_state._pdf_bytes = None
            except Exception as exc:
                st.session_state.error     = str(exc)
                st.session_state.bars      = None
                st.session_state._pdf_bytes = None

        # ── Save to history (isolated — never kills a successful barlist) ──
        if st.session_state.get("bars"):
            try:
                hist.save_run(template_name, job_name, job_number, detailer,
                              params_raw, st.session_state.bars,
                              barlist_total_weight_lb(st.session_state.bars), 0.0)
            except Exception:
                pass   # DB failure is non-fatal

    # AI explanation disabled (paused to save API usage — re-enable when needed)
    # if st.session_state.get("bars") and _api_key_available():
    #     with st.spinner("AI is explaining the barlist…"):
    #         ...

# Capture state AFTER generate block so newly-generated bars are visible
# in the same render pass (avoids the mid-script st.rerun() that was clearing
# text-input widget states via Streamlit's widget GC).
bars      = st.session_state.get("bars")
log_lines = st.session_state.get("log_lines", [])
warnings  = st.session_state.get("warnings", [])

st.markdown("---")

# ═════════════════════════════════════════════════════════════════════════════
# MAIN CONTENT — diagram | inputs (side by side), results full-width below
# ═════════════════════════════════════════════════════════════════════════════

diag_col, inp_col = st.columns([1.3, 1], gap="large")

# ── INPUTS (rendered first so params_raw is populated before diagram) ─────────
with inp_col:
    _tname = template.name   # use template.name consistently for all session-state keys
    params_raw: dict = {}

    # ======================================================================
    # G2 Inlet — custom inputs with bidirectional X and Y display
    # ======================================================================
    if template_name == "G2 Inlet":
        _Y_INT_IN = 35.375   # fixed interior Y (2'-11 3/8")

        # --- Read current T from session state (set by prior render) -------
        _t_wk = f"primary_{_tname}__wall_thick_in"
        _cur_t = int(st.session_state.get(_t_wk, 9))

        # --- Bidirectional X prediction ------------------------------------
        _ext_wk   = f"primary_{_tname}__x_dim_ft"
        _int_wk   = f"_g2_x_interior_{_tname}"
        _prev_e_k = f"_prev_g2_ext_{_tname}"
        _prev_i_k = f"_prev_g2_int_{_tname}"
        _prev_t_k = f"_prev_g2_t_{_tname}"
        _src_k    = f"_g2_x_source_{_tname}"

        _cur_ext = st.session_state.get(_ext_wk)
        _cur_int = st.session_state.get(_int_wk)
        _prev_e  = st.session_state.get(_prev_e_k)
        _prev_i  = st.session_state.get(_prev_i_k)
        _prev_t  = st.session_state.get(_prev_t_k)

        _ext_chg = (_cur_ext is not None and _cur_ext != _prev_e)
        _int_chg = (_cur_int is not None and _cur_int != _prev_i)
        _t_chg   = (_prev_t is not None and _cur_t != _prev_t)

        if _int_chg and not _ext_chg:
            st.session_state[_src_k] = "int"
        elif _ext_chg and not _int_chg:
            st.session_state[_src_k] = "ext"

        _src = st.session_state.get(_src_k, "ext")

        # Derive the non-primary field
        if _src == "ext" and _cur_ext is not None and (_ext_chg or _t_chg):
            _xef = _parse_ft_in(str(_cur_ext))
            if _xef is not None:
                st.session_state[_int_wk] = fmt_ft(max(0, _xef - 2 * _cur_t / 12.0))
        elif _src == "int" and _cur_int is not None and (_int_chg or _t_chg):
            _xif = _parse_ft_in(str(_cur_int))
            if _xif is not None:
                st.session_state[_ext_wk] = fmt_ft(_xif + 2 * _cur_t / 12.0)

        st.session_state[_prev_t_k] = _cur_t

        # --- Render widgets ------------------------------------------------
        _x_field = next(f for f in template.inputs if f.name == "x_dim_ft")
        _t_field = next(f for f in template.inputs if f.name == "wall_thick_in")
        _x_def   = float(_x_field.default) if _x_field.default is not None else 5.5
        _int_def = max(0, _x_def - 2 * 9 / 12.0)
        if _ext_wk not in st.session_state:
            st.session_state[_ext_wk] = fmt_ft(_x_def)
        if _int_wk not in st.session_state:
            st.session_state[_int_wk] = fmt_ft(_int_def)

        _section_label("Dimensions")
        c1, c2 = st.columns(2)
        with c1:
            _ev = st.text_input("X Exterior", key=_ext_wk,
                                help="Exterior face-to-face width",
                                placeholder="e.g. 5'-6\"")
            params_raw["x_dim_ft"] = _ev
        with c2:
            _readonly_field("X Interior", st.session_state.get(_int_wk, ""),
                            key=_int_wk)

        # Store for next-run change detection
        st.session_state[_prev_e_k] = st.session_state.get(_ext_wk)
        st.session_state[_prev_i_k] = st.session_state.get(_int_wk)

        # Wall thickness
        _section_label("Wall")
        _, _tv = _widget(_t_field, key_prefix=f"primary_{_tname}", container=st)
        params_raw["wall_thick_in"] = _tv

        # Y bidirectional sync (default: Y_int=3'-0" per D73A, Y_ext=Y_int+2T)
        _yext_wk   = f"_g2_ye_{_tname}"
        _yint_wk   = f"_g2_yi_{_tname}"
        _prev_ye_k = f"_prev_g2_ye_{_tname}"
        _prev_yi_k = f"_prev_g2_yi_{_tname}"

        _cur_ye = st.session_state.get(_yext_wk)
        _cur_yi = st.session_state.get(_yint_wk)
        _prev_ye = st.session_state.get(_prev_ye_k)
        _prev_yi = st.session_state.get(_prev_yi_k)
        _ye_chg = (_cur_ye is not None and _cur_ye != _prev_ye)
        _yi_chg = (_cur_yi is not None and _cur_yi != _prev_yi)

        if _ye_chg and not _yi_chg:
            _yef = _parse_ft_in(str(_cur_ye))
            if _yef is not None:
                st.session_state[_yint_wk] = fmt_ft(max(0, _yef - 2 * _cur_t / 12.0))
        elif _yi_chg and not _ye_chg:
            _yif = _parse_ft_in(str(_cur_yi))
            if _yif is not None:
                st.session_state[_yext_wk] = fmt_ft(_yif + 2 * _cur_t / 12.0)
        elif _t_chg and not _ye_chg and not _yi_chg:
            _yif = _parse_ft_in(str(st.session_state.get(_yint_wk, "")))
            if _yif is not None:
                st.session_state[_yext_wk] = fmt_ft(_yif + 2 * _cur_t / 12.0)

        _y_int_def = fmt_ft(_Y_INT_IN / 12.0)
        _y_ext_def = fmt_ft((_Y_INT_IN + 2 * _cur_t) / 12.0)
        if _yext_wk not in st.session_state:
            st.session_state[_yext_wk] = _y_ext_def
        if _yint_wk not in st.session_state:
            st.session_state[_yint_wk] = _y_int_def

        _cur_ye_ft = _parse_ft_in(str(st.session_state.get(_yext_wk, _y_ext_def)))
        params_raw["_y_ext_ft"] = _cur_ye_ft if _cur_ye_ft else (_Y_INT_IN + 2 * _cur_t) / 12.0

        st.session_state[_prev_ye_k] = st.session_state.get(_yext_wk)
        st.session_state[_prev_yi_k] = st.session_state.get(_yint_wk)

        _section_label("Y Dimensions")
        c3, c4 = st.columns(2)
        with c3:
            st.text_input("Y Exterior", key=_yext_wk,
                          help=f"Exterior face-to-face depth (D73A default: {_y_ext_def})",
                          placeholder='e.g. 4\'-6"')
        with c4:
            _readonly_field("Y Interior", st.session_state.get(_yint_wk, _y_int_def),
                            help='Y Exterior \u2212 2\u00d7T   (D73A default: 3\'-0")',
                            key=_yint_wk)

        # Remaining template fields (wall_height, grate_type, num_structures)
        _section_label("Options")
        for f in template.inputs:
            if f.name in ("x_dim_ft", "wall_thick_in"):
                continue
            name, val = _widget(f, key_prefix=f"primary_{_tname}", container=st)
            params_raw[name] = val


    # ======================================================================
    # G2 Inlet Top — same 2-column layout as G2 Inlet, Height row added
    # ======================================================================
    elif template_name == "G2 Inlet Top":
        _x_field = next(f for f in template.inputs if f.name == "x_dim_ft")
        _t_field = next(f for f in template.inputs if f.name == "wall_thick_in")
        _y_field = next(f for f in template.inputs if f.name == "y_dim_ft")
        _h_field = next(f for f in template.inputs if f.name == "wall_height_ft")

        _t_wk  = f"primary_{_tname}__wall_thick_in"
        _cur_t = int(st.session_state.get(_t_wk, 9))

        # ── X row
        _ext_wk = f"primary_{_tname}__x_dim_ft"
        _int_wk = f"_g2top_xi_{_tname}"
        _x_def  = float(_x_field.default) if _x_field.default is not None else 5.667

        _cur_xe = st.session_state.get(_ext_wk)
        _xef    = _parse_ft_in(str(_cur_xe)) if _cur_xe is not None else _x_def
        if _xef is None:
            _xef = _x_def
        _xi_computed = fmt_ft(max(0, _xef - 2 * _cur_t / 12.0))
        if _ext_wk not in st.session_state:
            st.session_state[_ext_wk] = fmt_ft(_x_def)

        _section_label("Dimensions")
        c1, c2 = st.columns(2)
        with c1:
            _ev = st.text_input("X Exterior", key=_ext_wk,
                                help="Exterior face-to-face width",
                                placeholder='e\'s 5\'-8\"')
            params_raw["x_dim_ft"] = _ev
        with c2:
            _readonly_field("X Interior", _xi_computed,
                            help="Interior clear width = Exterior \u2212 2\u00d7T",
                            key=f"_ro_xi_{_tname}")

        # ── Wall thickness
        _section_label("Wall")
        _, _tv = _widget(_t_field, key_prefix=f"primary_{_tname}", container=st)
        params_raw["wall_thick_in"] = _tv

        # ── Y row (exterior = user input, interior = computed)
        _ye_wk  = f"primary_{_tname}__y_dim_ft"
        _yi_wk  = f"_g2top_yi_{_tname}"
        _y_def  = float(_y_field.default) if _y_field.default is not None else 5.0

        _cur_ye = st.session_state.get(_ye_wk)
        _yef    = _parse_ft_in(str(_cur_ye)) if _cur_ye is not None else _y_def
        if _yef is None:
            _yef = _y_def
        _yi_computed = fmt_ft(max(0, _yef - 2 * _cur_t / 12.0))
        if _ye_wk not in st.session_state:
            st.session_state[_ye_wk] = fmt_ft(_y_def)

        _section_label("Y Dimensions")
        c3, c4 = st.columns(2)
        with c3:
            _yv = st.text_input("Y Exterior", key=_ye_wk,
                                help="Exterior depth (same as inlet below)",
                                placeholder='e.g. 5\'-0\"')
            params_raw["y_dim_ft"] = _yv
        with c4:
            _readonly_field("Y Interior", _yi_computed,
                            help=f"Y Exterior \u2212 2\u00d7{_cur_t}\" \u2014 updates with wall thickness",
                            key=f"_ro_yi_{_tname}")

        # ── Height
        _section_label("Height")
        _hname, _hval = _widget(_h_field, key_prefix=f"primary_{_tname}", container=st)
        params_raw[_hname] = _hval

        # ── Options (grate_type, num_structures)
        _section_label("Options")
        for f in template.inputs:
            if f.name in ("x_dim_ft", "wall_thick_in", "y_dim_ft", "wall_height_ft"):
                continue
            name, val = _widget(f, key_prefix=f"primary_{_tname}", container=st)
            params_raw[name] = val


    # ======================================================================
    # G2 Expanded Inlet Top — same layout as G2 Expanded Inlet + Height row
    # Y is fixed (5'-0" main / 8'-0" expanded) — no Y user input
    # ======================================================================
    elif template_name == "G2 Expanded Inlet Top":
        _x_field    = next(f for f in template.inputs if f.name == "x_dim_ft")
        _t_field    = next(f for f in template.inputs if f.name == "wall_thick_in")
        _h_field    = next(f for f in template.inputs if f.name == "wall_height_ft")
        _y_field    = next(f for f in template.inputs if f.name == "y_dim_ft")
        _yexp_field = next(f for f in template.inputs if f.name == "y_expanded_ft")

        _t_wk  = f"primary_{_tname}__wall_thick_in"
        _cur_t = int(st.session_state.get(_t_wk, 9))

        # ── X row
        _ext_wk = f"primary_{_tname}__x_dim_ft"
        _int_wk = f"_g2exptop_xi_{_tname}"
        _x_def  = float(_x_field.default) if _x_field.default is not None else 5.667
        _cur_xe = st.session_state.get(_ext_wk)
        _xef    = _parse_ft_in(str(_cur_xe)) if _cur_xe is not None else _x_def
        if _xef is None:
            _xef = _x_def
        _xi_computed = fmt_ft(max(0, _xef - 2 * _cur_t / 12.0))
        if _ext_wk not in st.session_state:
            st.session_state[_ext_wk] = fmt_ft(_x_def)

        _section_label("Dimensions")
        c1, c2 = st.columns(2)
        with c1:
            _ev = st.text_input("X Exterior", key=_ext_wk,
                                help="Exterior face-to-face width",
                                placeholder='e.g. 5\'-8\"')
            params_raw["x_dim_ft"] = _ev
        with c2:
            _readonly_field("X Interior", _xi_computed,
                            help="Interior clear width = Exterior \u2212 2\u00d7T",
                            key=f"_ro_exptop_xi_{_tname}")

        # ── Wall thickness
        _section_label("Wall")
        _, _tv = _widget(_t_field, key_prefix=f"primary_{_tname}", container=st)
        params_raw["wall_thick_in"] = _tv

        # ── Y Main row
        _yext_wk = f"primary_{_tname}__y_dim_ft"
        _yint_wk = f"_g2exptop_yi_{_tname}"
        _y_def   = float(_y_field.default) if _y_field.default is not None else 5.667
        _cur_yem = st.session_state.get(_yext_wk)
        _yemf    = _parse_ft_in(str(_cur_yem)) if _cur_yem is not None else _y_def
        if _yemf is None:
            _yemf = _y_def
        _yi_computed = fmt_ft(max(0, _yemf - 2 * _cur_t / 12.0))
        if _yext_wk not in st.session_state:
            st.session_state[_yext_wk] = fmt_ft(_y_def)

        # ── Y Expanded row
        _yexpext_wk = f"primary_{_tname}__y_expanded_ft"
        _yexpint_wk = f"_g2exptop_yexpi_{_tname}"
        _yexp_def   = float(_yexp_field.default) if _yexp_field.default is not None else 8.0
        _cur_yexp   = st.session_state.get(_yexpext_wk)
        _yexpf      = _parse_ft_in(str(_cur_yexp)) if _cur_yexp is not None else _yexp_def
        if _yexpf is None:
            _yexpf = _yexp_def
        _yexpi_computed = fmt_ft(max(0, _yexpf - 2 * _cur_t / 12.0))
        if _yexpext_wk not in st.session_state:
            st.session_state[_yexpext_wk] = fmt_ft(_yexp_def)

        _section_label("Y Dimensions")
        c3, c4 = st.columns(2)
        with c3:
            _yv = st.text_input("Y Main Exterior", key=_yext_wk,
                                help="Main box exterior depth (face-to-face)",
                                placeholder='e.g. 5\'-8\"')
            params_raw["y_dim_ft"] = _yv
        with c4:
            _readonly_field("Y Main Interior", _yi_computed,
                            help="Interior clear depth = Y Main \u2212 2\u00d7T",
                            key=f"_ro_exptop_yi_{_tname}")
        c5, c6 = st.columns(2)
        with c5:
            _yexpv = st.text_input("Y Expanded Exterior", key=_yexpext_wk,
                                   help="Expanded section exterior depth (default 8\'-0\" per D73A)",
                                   placeholder='e.g. 8\'-0\"')
            params_raw["y_expanded_ft"] = _yexpv
        with c6:
            _readonly_field("Y Expanded Interior", _yexpi_computed,
                            help="Interior clear depth = Y Expanded \u2212 2\u00d7T",
                            key=f"_ro_exptop_yexpi_{_tname}")

        # ── Height
        _section_label("Height")
        _hname, _hval = _widget(_h_field, key_prefix=f"primary_{_tname}", container=st)
        params_raw[_hname] = _hval

        # ── Options (grate_type, num_structures)
        _section_label("Options")
        for f in template.inputs:
            if f.name in ("x_dim_ft", "wall_thick_in", "wall_height_ft",
                          "y_dim_ft", "y_expanded_ft"):
                continue
            name, val = _widget(f, key_prefix=f"primary_{_tname}", container=st)
            params_raw[name] = val


    # ======================================================================
    # G2 Expanded Inlet — custom inputs with computed interior dimensions
    # ======================================================================
    # Straight Headwall — show H1 computed field + pipe inputs
    # ======================================================================
    elif template_name == "Straight Headwall":
        _hw_w_field = next(f for f in template.inputs if f.name == "wall_width_ft")
        _hw_h_field = next(f for f in template.inputs if f.name == "wall_height_ft")
        _hw_pq_field = next(f for f in template.inputs if f.name == "pipe_qty")
        _hw_pd_field = next(f for f in template.inputs if f.name == "pipe_dia_in")

        # Wall Width
        name, val = _widget(_hw_w_field, key_prefix=f"primary_{_tname}", container=st)
        params_raw[name] = val

        # Wall Height H + computed H1 side by side
        _hw_h_key = f"primary_{_tname}__wall_height_ft"
        c1, c2 = st.columns(2)
        with c1:
            name, val = _widget(_hw_h_field, key_prefix=f"primary_{_tname}", container=st)
            params_raw[name] = val
        with c2:
            # H1 — editable, minimum = H + 1'-0" per Caltrans D89A
            _h1_key = f"primary_{_tname}__h1_ft"
            # Compute floor from the current H widget value
            _h_raw_ss = st.session_state.get(_hw_h_key)
            try:
                _h_ft = _parse_ft_in(str(_h_raw_ss)) if _h_raw_ss else float(_hw_h_field.default or 5.0)
                if _h_ft is None:
                    _h_ft = float(_hw_h_field.default or 5.0)
            except Exception:
                _h_ft = float(_hw_h_field.default or 5.0)
            _h1_floor     = _h_ft + 1.0
            _h1_floor_str = fmt_ft(_h1_floor)

            # Always ensure H1 ≥ floor: seed on first visit, bump up if H increased
            _cur_h1 = st.session_state.get(_h1_key)
            if _cur_h1 is None:
                # First render: initialise to the minimum floor
                st.session_state[_h1_key] = _h1_floor_str
            else:
                try:
                    _cur_h1_ft = _parse_ft_in(str(_cur_h1))
                    if _cur_h1_ft is None or _cur_h1_ft < _h1_floor - 0.001:
                        st.session_state[_h1_key] = _h1_floor_str
                except Exception:
                    st.session_state[_h1_key] = _h1_floor_str

            _h1_raw = st.text_input(
                "H1 (min = H + 1'-0\")",
                key=_h1_key,
                help=(
                    "Physical wall height used for bar lengths. "
                    "Caltrans D89A minimum is H + 1'-0\". "
                    "Contractor may specify more."
                ),
                placeholder=_h1_floor_str,
            )
            try:
                _h1_ft_val = _parse_ft_in(str(_h1_raw)) if _h1_raw else _h1_floor
            except Exception:
                _h1_ft_val = _h1_floor
            if _h1_ft_val is None or _h1_ft_val < _h1_floor - 0.001:
                st.caption(f"Minimum H1 = {_h1_floor_str} — clamped.")
                _h1_ft_val = _h1_floor
            params_raw["h1_ft"] = _h1_ft_val

        # Pipe info
        st.markdown("**Pipe**")
        c3, c4 = st.columns(2)
        with c3:
            name, val = _widget(_hw_pq_field, key_prefix=f"primary_{_tname}", container=c3)
            params_raw[name] = val
        with c4:
            name, val = _widget(_hw_pd_field, key_prefix=f"primary_{_tname}", container=c4)
            params_raw[name] = val

        # Loading Case (bottom of panel) + height-limit notice
        _hw_lc_field = next((f for f in template.inputs if f.name == "loading_case"), None)
        if _hw_lc_field is not None:
            name, val = _widget(_hw_lc_field, key_prefix=f"primary_{_tname}", container=st)
            params_raw[name] = val

            # Show the applicable Caltrans standard plan max height for selected case
            _hw_h_in = _h_ft * 12 if "_h_ft" in dir() else 60.0
            if val == "D89B":
                _hw_max_str = "6'-5\" (D89B)"
                _hw_max_in  = 77
            else:
                _hw_max_str = "6'-11\" (D89A)"
                _hw_max_in  = 83
            if _hw_h_in > _hw_max_in:
                st.warning(
                    f"⚠ H = {fmt_ft(_h_ft)} exceeds the standard Caltrans plan max "
                    f"of {_hw_max_str}. "
                    "Walls taller than this limit require a retaining wall detail "
                    "(B3-1A / B3-1B / B3-1C)."
                )
            else:
                st.caption(f"Standard plan max for this loading case: {_hw_max_str}")

    # ======================================================================
    # Junction Structure — hide custom structural params behind toggle
    # ======================================================================
    elif template_name == "Junction Structure":
        _junc_fields = {f.name: f for f in template.inputs}

        # ── Standard fields ────────────────────────────────────────────────
        _junc_last_grp: str | None = ""
        for _fname in ("d1_in", "d2_in", "span_ft", "length_ft", "hb_ft",
                       "max_earth_cover_ft", "has_manhole", "side_pipe_dia_in",
                       "num_structures"):
            if _fname in _junc_fields:
                _f = _junc_fields[_fname]
                _grp = getattr(_f, "group", None)
                if _grp and _grp != _junc_last_grp:
                    _section_label(_grp)
                    _junc_last_grp = _grp
                _n, _v = _widget(_f, key_prefix=f"primary_{_tname}", container=st)
                params_raw[_n] = _v

        # ── Custom mode toggle ─────────────────────────────────────────────
        _section_label("Custom Structural Parameters")
        _n, _v = _widget(_junc_fields["use_custom_params"],
                         key_prefix=f"primary_{_tname}", container=st)
        params_raw[_n] = _v

        # ── Custom fields — only shown when toggle is yes ──────────────────
        _use_custom = str(_v).lower() == "yes"
        if _use_custom:
            for _fname in ("custom_ts_in", "custom_t_in", "custom_bs_in",
                           "custom_a_s", "custom_a_sp",
                           "custom_e_s", "custom_e_sp",
                           "custom_b_s", "custom_b_sp",
                           "custom_B_in",
                           "standee_qty", "standee_s",
                           "spreader_qty", "spreader_s"):
                if _fname in _junc_fields:
                    _n, _v = _widget(_junc_fields[_fname],
                                     key_prefix=f"primary_{_tname}", container=st)
                    params_raw[_n] = _v
        # When custom mode is off, parse_and_validate uses InputField defaults.

    # ======================================================================
    # All other templates — standard primary / advanced layout
    # ======================================================================
    else:
        # Smart suggestions: pre-seed derived fields when trigger changes
        for _trig, _tgt, _fn in _FIELD_PREDICTIONS.get(template_name, []):
            _trig_key = f"primary_{_tname}__{_trig}"
            _prev_key = f"_prev_{_trig}__{_tname}"
            _trig_val = st.session_state.get(_trig_key)
            if _trig_val is not None:
                if st.session_state.get(_prev_key) != _trig_val:
                    st.session_state[_prev_key] = _trig_val
                    st.session_state[f"primary_{_tname}__{_tgt}"] = _fn(_trig_val)

        primary_fields = dflt.get_primary_inputs(template)
        _last_group: str | None = ""   # sentinel — distinct from None and any real group name
        for f in primary_fields:
            _grp = getattr(f, "group", None)
            if _grp and _grp != _last_group:
                _section_label(_grp)
            _last_group = _grp
            name, val = _widget(f, key_prefix=f"primary_{_tname}", container=st)
            params_raw[name] = val

        # Caltrans auto-fill (silently pre-fills advanced fields)
        _ct_result = caltrans_lookup(template_name, params_raw)
        _ct_src    = _ct_result.pop("_source", "")
        if _ct_result:
            _phash_key = f"_phash__{_tname}"
            _phash = hashlib.md5(
                json.dumps(params_raw, sort_keys=True, default=str).encode()
            ).hexdigest()[:8]
            if st.session_state.get(_phash_key) != _phash:
                st.session_state[_phash_key] = _phash
                for _cf, _cv in _ct_result.items():
                    st.session_state[f"primary_{_tname}__{_cf}"] = _cv

        secondary = dflt.get_secondary_inputs(template)
        if secondary:
            with st.expander("Advanced", expanded=False):
                for f in secondary:
                    name, val = _widget(f, key_prefix=f"adv_{template.name}", container=st)
                    params_raw[name] = val

    # ── Parse ft-in text values to decimal floats ────────────────────────
    _parse_ft_params(template, params_raw)

    # ── Inject computed inside-dimensions for live diagram annotation ─────
    # Any template that has x_dim_ft + wall_thick_in gets _inside_x_ft.
    # Any template that has y_dim_ft + wall_thick_in gets _inside_y_ft.
    # G2 Inlet: Y is derived (35.375" fixed interior + 2T) → _y_ext_ft.
    # These synthetic _ft keys are picked up by _FIELD_LABELS in diagram_gen.
    try:
        _di_t = float(params_raw.get("wall_thick_in", 0) or 0)
        _di_x = params_raw.get("x_dim_ft")
        _di_y = params_raw.get("y_dim_ft")
        if _di_t and _di_x is not None:
            params_raw["_inside_x_ft"] = max(0.0, float(_di_x) - 2 * _di_t / 12.0)
        if _di_t and _di_y is not None:
            params_raw["_inside_y_ft"] = max(0.0, float(_di_y) - 2 * _di_t / 12.0)
        # G2 Inlet: _y_ext_ft is already set from session state in the input
        # section above; do NOT overwrite it here or the diagram won't track
        # user edits to Y Exterior.
    except (TypeError, ValueError):
        pass

    # Store params
    st.session_state._last_params = params_raw
    _cur_phash = hashlib.md5(json.dumps(params_raw, sort_keys=True, default=str).encode()).hexdigest()[:12]
    st.session_state._cur_params_hash = _cur_phash

    # Generate button (below inputs)
    st.markdown("")
    if st.button("Generate", type="primary", use_container_width=True, key="btn_gen_bottom"):
        st.session_state["_gen_bottom"] = True
        st.rerun()

# ── DIAGRAM (rendered after inputs so params_raw values are available) ────────
with diag_col:
    diag = diagram_gen.get_diagram_live(template_name, params_raw)
    if diag:
        st.image(diag, use_container_width=True)
    # 3D isometric view (schematic) — shown when the template has one
    try:
        from web import iso_dispatch
        _iso = iso_dispatch.get_iso_live(template_name, params_raw)
        if _iso:
            st.image(_iso, use_container_width=True)
            st.caption("3D isometric view (schematic — not to exact scale)")
    except Exception:
        pass
    if template.description:
        st.caption(template.description)

# ── RESULTS -- full width below diagram + inputs ───────────────────────────────
if st.session_state.get("error"):
    _err = st.session_state.error
    if _err.startswith("**Input problems:**"):
        st.warning(_err)
    else:
        st.error(
            f"**Generation failed:** {_err}\n\n"
            "_Check that all dimensions are positive and the template inputs make sense, "
            "then click Generate again._"
        )

if bars is not None:
    st.markdown("---")
    weight_lb = barlist_total_weight_lb(bars)

    # Metrics row
    m1, m2, m3 = st.columns(3)
    m1.metric("Marks",      len({b.mark for b in bars}))
    m2.metric("Total Bars", f"{sum(b.qty for b in bars):,}")
    m3.metric("Weight",     f"{weight_lb:,.1f} lb")

    # Warnings inline (if any)
    if warnings:
        for _ts, _tag, msg, detail, _src in warnings:
            st.warning(f"{msg}\n\n_{detail}_" if detail else msg)

    # Barlist table
    df = pd.DataFrame([{
        "Mark":   b.mark,  "Size":   b.size,   "Qty":    b.qty,
        "Length": b.length_ft_in,
        "Type":   _bar_shape_svg(b.shape),
        "Bend #": _bend_num(b),
        "A":  b.leg_a_ft_in, "B":  b.leg_b_ft_in, "C":  b.leg_c_ft_in,
        "D":  b.leg_d_ft_in, "E":  b.leg_e_ft_in, "F":  b.leg_f_ft_in,
        "G":  b.leg_g_ft_in, "O":  b.leg_o_ft_in, "R":  b.leg_r_ft_in,
        "Notes":  b.notes, "Ref":    b.ref,    "Review": b.review_flag,
    } for b in bars])

    def _hl(row):
        return ["background-color:#fff3cd"]*len(row) if row["Review"] else [""]*len(row)

    st.dataframe(
        df.style.apply(_hl, axis=1),
        use_container_width=True,
        hide_index=True,
        height=360,
        column_config={
            "Type": st.column_config.ImageColumn(
                "Type", width="small",
                help="Rebar bend shape sketch",
            ),
        },
    )

    # ── Export buttons (below barlist) ───────────────────────────────────────
    ex1, ex2, ex3, ex4, _pad = st.columns([1, 1, 1, 1, 2])
    ji = {"Project": job_name, "Job #": job_number,
          "Detailer": detailer, "Date": str(run_date)}
    ex1.download_button(
        "Export CSV",
        data=_make_csv(bars),
        file_name=f"{template_name.replace(' ','_')}_barlist.csv",
        mime="text/csv", use_container_width=True, key="btn_csv",
    )
    ex2.download_button(
        "Export XML",
        data=_make_xml(bars, template_name, ji),
        file_name=f"{template_name.replace(' ','_')}_barlist.xml",
        mime="application/xml", use_container_width=True, key="btn_xml",
    )
    ex3.download_button(
        "Export Excel",
        data=_make_xlsx(bars, template_name, ji),
        file_name=f"{template_name.replace(' ','_')}_barlist.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True, key="btn_xlsx",
    )
    _pdf_bytes = st.session_state.get("_pdf_bytes")
    if _pdf_bytes:
        ex4.download_button(
            "Export PDF",
            data=_pdf_bytes,
            file_name=f"{template_name.replace(' ','_')}_barlist.pdf",
            mime="application/pdf", use_container_width=True, key="btn_pdf",
        )
    else:
        ex4.button("Export PDF", disabled=True, use_container_width=True, key="btn_pdf_na")

    # ── Add to Project ───────────────────────────────────────────────────────
    st.markdown("")
    _add_col, _ = st.columns([1, 3])
    if _add_col.button("➕ Add to Project", use_container_width=True, key="btn_add_project",
                        type="secondary"):
        if "project_items" not in st.session_state:
            st.session_state.project_items = []
        _counter = len(st.session_state.project_items) + 1
        _label_parts = [template_name]
        if job_name:
            _label_parts.append(job_name)
        if job_number:
            _label_parts.append(f"({job_number})")
        _label = " — ".join(_label_parts[:2])
        if len(_label_parts) > 2:
            _label += f" {_label_parts[2]}"
        _proj_ji = {"Project": job_name, "Job #": job_number,
                    "Detailer": detailer, "Date": str(run_date)}
        _proj_params = st.session_state.get("_last_params", {})
        try:
            _proj_pdf = _make_pdf(bars, template_name, _proj_ji,
                                  params_raw=_proj_params, template=template)
        except Exception:
            _proj_pdf = st.session_state.get("_pdf_bytes")
        st.session_state.project_items.append({
            "label":         _label,
            "template_name": template_name,
            "bars":          bars,
            "template":      template,
            "pdf_bytes":     _proj_pdf,
            "params_raw":    _proj_params,
            "job_info":      _proj_ji,
            "weight_lb":     barlist_total_weight_lb(bars),
            "total_bars":    sum(b.qty for b in bars),
            "marks":         len({b.mark for b in bars}),
        })
        st.toast(f"Added to project: {_label}", icon="✅")
        st.rerun()

# ═════════════════════════════════════════════════════════════════════════════
# PROJECT PANEL — all saved structures for this session
# ═════════════════════════════════════════════════════════════════════════════

_proj_items = st.session_state.get("project_items", [])
if _proj_items:
    st.markdown("---")
    st.markdown(
        "<div style='display:flex;align-items:center;gap:10px;margin-bottom:0.5rem'>"
        "<div style='background:#1c3461;color:#fff;border-radius:8px;padding:5px 12px;"
        "font-size:0.75rem;font-weight:800;letter-spacing:1.2px'>📁</div>"
        f"<span style='font-size:1.05rem;font-weight:700;color:#1a1d23'>"
        f"Project ({len(_proj_items)} structure{'s' if len(_proj_items) != 1 else ''})</span>"
        "</div>",
        unsafe_allow_html=True,
    )

    # Action row: ZIP download + Clear
    _pact1, _pact2, _pact3 = st.columns([2, 1, 1])
    _total_proj_lb  = sum(it["weight_lb"] for it in _proj_items)
    _total_proj_qty = sum(it["total_bars"] for it in _proj_items)
    _pact1.markdown(
        f"<span style='color:#6c737a;font-size:0.85rem'>"
        f"{_total_proj_qty:,} total bars · {_total_proj_lb:,.1f} lb total</span>",
        unsafe_allow_html=True,
    )

    # Build ZIP in memory — regenerate each PDF fresh so it matches current make_pdf
    _zip_buf = io.BytesIO()
    with zipfile.ZipFile(_zip_buf, "w", zipfile.ZIP_DEFLATED) as _zf:
        for _pi, _pitem in enumerate(_proj_items):
            _zip_label = st.session_state.get(f"proj_name_{_pi}", _pitem["label"])
            _zip_label_safe = _zip_label.replace(" ", "_").replace("/", "_")
            _pfn = f"{_pi+1:02d}_{_zip_label_safe}.pdf"
            # Always regenerate from stored bars so PDF matches current app output
            try:
                _zip_pdf = _make_pdf(
                    _pitem["bars"],
                    _pitem["template_name"],
                    _pitem.get("job_info", {"Date": str(date.today())}),
                    params_raw=_pitem.get("params_raw", {}),
                    template=_pitem.get("template"),
                )
            except Exception:
                _zip_pdf = _pitem.get("pdf_bytes") or b""
            if _zip_pdf:
                _zf.writestr(_pfn, _zip_pdf)
    _zip_buf.seek(0)

    _pact2.download_button(
        "⬇ Download ZIP",
        data=_zip_buf.getvalue(),
        file_name="CNSTRUCT_Project.zip",
        mime="application/zip",
        use_container_width=True,
        key="btn_proj_zip",
    )
    if _pact3.button("Clear Project", use_container_width=True, key="btn_proj_clear",
                      type="secondary"):
        st.session_state.project_items = []
        st.rerun()

    # Per-structure rows
    for _pi, _pitem in enumerate(_proj_items):
        # Sync editable name back into session state
        _name_key = f"proj_name_{_pi}"
        if _name_key not in st.session_state:
            st.session_state[_name_key] = _pitem["label"]
        # Update stored label if user edited it
        if st.session_state[_name_key] != _pitem["label"]:
            st.session_state.project_items[_pi]["label"] = st.session_state[_name_key]

        _row_a, _row_b, _row_c, _row_d = st.columns([3, 1, 1, 1])
        _row_a.text_input(
            f"Structure {_pi+1}",
            key=_name_key,
            help="Edit structure name — used in PDF filename and ZIP",
            label_visibility="collapsed",
        )
        _row_a.markdown(
            f"<span style='color:#6c737a;font-size:0.81rem;padding-left:2px'>"
            f"{_pitem['marks']} marks · {_pitem['total_bars']:,} bars"
            f" · {_pitem['weight_lb']:,.1f} lb</span>",
            unsafe_allow_html=True,
        )
        _current_label = st.session_state.get(_name_key, _pitem["label"])
        _pdf_fn = f"{_current_label.replace(' ', '_').replace('/', '_')}_barlist.pdf"
        if _pitem.get("pdf_bytes"):
            _row_b.download_button(
                "PDF",
                data=_pitem["pdf_bytes"],
                file_name=_pdf_fn,
                mime="application/pdf",
                use_container_width=True,
                key=f"proj_pdf_{_pi}",
            )
        else:
            _row_b.button("PDF", disabled=True, use_container_width=True, key=f"proj_pdf_na_{_pi}")
        if _row_c.button("Load", use_container_width=True, key=f"proj_load_{_pi}",
                          help="Restore this structure's inputs and barlist"):
            st.session_state.bars        = _pitem["bars"]
            st.session_state._pdf_bytes  = _pitem.get("pdf_bytes")
            st.session_state._last_params = _pitem["params_raw"]
            st.session_state._last_template = _pitem["template_name"]
            st.toast(f"Loaded: {_pitem['label']}", icon="📋")
            st.rerun()
        if _row_d.button("✕ Remove", use_container_width=True, key=f"proj_rm_{_pi}"):
            st.session_state.project_items.pop(_pi)
            st.rerun()

    # ── Bar mark conflict checker ─────────────────────────────────────────────
    if len(_proj_items) >= 2:
        from collections import defaultdict as _cdd
        _mark_structs: dict = _cdd(list)
        for _ci, _citem in enumerate(_proj_items):
            for _cb in _citem.get("bars", []):
                _mark_structs[_cb.mark].append(f"{_ci + 1}. {_citem['label']}")
        _conflicts = {mk: lbs for mk, lbs in _mark_structs.items() if len(lbs) > 1}
        if _conflicts:
            st.markdown(
                "<div style='margin-top:1.0rem;margin-bottom:0.3rem;"
                "font-size:0.78rem;font-weight:800;letter-spacing:1.1px;"
                "color:#c0392b;text-transform:uppercase'>⚠ Bar Mark Conflicts</div>",
                unsafe_allow_html=True,
            )
            _conflict_lines = []
            for _mk in sorted(_conflicts):
                _structs_str = " & ".join(_conflicts[_mk])
                _conflict_lines.append(
                    f"**{_mk}** appears in {_structs_str}"
                )
            st.warning(
                "These bar marks are shared by multiple structures — rename before combining into a single submittal:\n\n"
                + "\n\n".join(_conflict_lines)
            )
        else:
            st.success("✓ No bar mark conflicts across structures.", icon=None)

    # ── Compare two structures (diff) ────────────────────────────────────────
    if len(_proj_items) >= 2:
        st.markdown(
            "<div style='margin-top:1.1rem;margin-bottom:0.3rem;"
            "font-size:0.78rem;font-weight:800;letter-spacing:1.1px;"
            "color:#1c3461;text-transform:uppercase'>Compare Structures</div>",
            unsafe_allow_html=True,
        )
        _diff_options = [f"{i+1}. {it['label']}" for i, it in enumerate(_proj_items)]
        _dc1, _dc2, _dc3 = st.columns([2, 2, 1])
        _diff_a = _dc1.selectbox("Structure A", _diff_options,
                                  index=0, key="diff_sel_a", label_visibility="collapsed")
        _diff_b = _dc2.selectbox("Structure B", _diff_options,
                                  index=1, key="diff_sel_b", label_visibility="collapsed")

        if _dc3.button("Compare", key="btn_run_diff", use_container_width=True):
            _ia = _diff_options.index(_diff_a)
            _ib = _diff_options.index(_diff_b)
            if _ia == _ib:
                st.warning("Select two different structures to compare.")
            else:
                _ba_dict = {b.mark: b for b in _proj_items[_ia]["bars"]}
                _bb_dict = {b.mark: b for b in _proj_items[_ib]["bars"]}
                _all_marks = sorted(set(_ba_dict) | set(_bb_dict))
                _diff_rows = []
                for _mk in _all_marks:
                    _ba = _ba_dict.get(_mk)
                    _bb = _bb_dict.get(_mk)
                    if _ba and not _bb:
                        _diff_rows.append({
                            "Mark": _mk, "Status": "Removed",
                            "A — Size": _ba.size, "A — Qty": _ba.qty,
                            "A — Length": _ba.length_ft_in,
                            "B — Size": "—", "B — Qty": "—", "B — Length": "—",
                        })
                    elif _bb and not _ba:
                        _diff_rows.append({
                            "Mark": _mk, "Status": "Added",
                            "A — Size": "—", "A — Qty": "—", "A — Length": "—",
                            "B — Size": _bb.size, "B — Qty": _bb.qty,
                            "B — Length": _bb.length_ft_in,
                        })
                    else:
                        _changed = (
                            _ba.size != _bb.size
                            or _ba.qty != _bb.qty
                            or abs(_ba.length_in - _bb.length_in) > 0.1
                        )
                        _diff_rows.append({
                            "Mark": _mk,
                            "Status": "Modified" if _changed else "Unchanged",
                            "A — Size": _ba.size, "A — Qty": _ba.qty,
                            "A — Length": _ba.length_ft_in,
                            "B — Size": _bb.size, "B — Qty": _bb.qty,
                            "B — Length": _bb.length_ft_in,
                        })
                st.session_state["_diff_result"] = {
                    "rows": _diff_rows,
                    "label_a": _diff_a,
                    "label_b": _diff_b,
                }

        # Display last diff result
        _diff_res = st.session_state.get("_diff_result")
        if _diff_res:
            import pandas as _pd_diff

            _STATUS_COLOR = {
                "Added":     "#d4edda",   # green
                "Removed":   "#f8d7da",   # red
                "Modified":  "#fff3cd",   # yellow
                "Unchanged": "#ffffff",   # white
            }

            _df_diff = _pd_diff.DataFrame(_diff_res["rows"]).set_index("Mark")

            def _color_row(row):
                bg = _STATUS_COLOR.get(row["Status"], "#fff")
                return [f"background-color:{bg}"] * len(row)

            _styled = _df_diff.style.apply(_color_row, axis=1)

            st.caption(
                f"**{_diff_res['label_a']}**  vs  **{_diff_res['label_b']}**  —  "
                f"{sum(1 for r in _diff_res['rows'] if r['Status']=='Added')} added · "
                f"{sum(1 for r in _diff_res['rows'] if r['Status']=='Removed')} removed · "
                f"{sum(1 for r in _diff_res['rows'] if r['Status']=='Modified')} modified"
            )
            st.dataframe(_styled, use_container_width=True,
                         height=min(38 * len(_diff_res["rows"]) + 40, 420))

    # ── Aggregate material takeoff across all project structures ──────────────
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT as _PROJ_WLBFT
    from collections import defaultdict as _pdd
    _agg_qty: dict = _pdd(int)
    _agg_lf:  dict = _pdd(float)
    _agg_wt:  dict = _pdd(float)
    for _pit in _proj_items:
        for _pb in _pit.get("bars", []):
            _agg_qty[_pb.size] += _pb.qty
            _agg_lf[_pb.size]  += (_pb.length_in / 12.0) * _pb.qty
            _agg_wt[_pb.size]  += _PROJ_WLBFT.get(_pb.size, 0.0) * (_pb.length_in / 12.0) * _pb.qty

    if _agg_qty:
        st.markdown(
            "<div style='margin-top:1.2rem;margin-bottom:0.4rem;"
            "font-size:0.78rem;font-weight:800;letter-spacing:1.1px;"
            "color:#1c3461;text-transform:uppercase'>Material Takeoff — All Structures</div>",
            unsafe_allow_html=True,
        )
        _agg_sizes  = sorted(_agg_qty.keys(), key=lambda s: int(s.lstrip("#")))
        _agg_rows   = []
        for _sz in _agg_sizes:
            _agg_rows.append({
                "Size":        _sz,
                "Qty (bars)":  f"{_agg_qty[_sz]:,}",
                "Lin. Ft":     f"{_agg_lf[_sz]:,.1f}",
                "Weight (lb)": f"{_agg_wt[_sz]:,.1f}",
                "Tons":        f"{_agg_wt[_sz] / 2000:,.4f}",
            })
        _tot_lb = sum(_agg_wt.values())
        _agg_rows.append({
            "Size":        "TOTAL",
            "Qty (bars)":  f"{sum(_agg_qty.values()):,}",
            "Lin. Ft":     f"{sum(_agg_lf.values()):,.1f}",
            "Weight (lb)": f"{_tot_lb:,.1f}",
            "Tons":        f"{_tot_lb / 2000:,.4f}",
        })
        import pandas as _pd
        _agg_df = _pd.DataFrame(_agg_rows).set_index("Size")
        st.dataframe(
            _agg_df,
            use_container_width=True,
            height=min(36 * (len(_agg_rows) + 1) + 38, 400),
        )

# ═════════════════════════════════════════════════════════════════════════════
# AI EXPLANATION — shown inline after generate
# ═════════════════════════════════════════════════════════════════════════════

if st.session_state.get("explanation"):
    st.markdown("---")
    st.markdown(
        "<div style='display:flex;align-items:center;gap:10px;margin-bottom:0.75rem'>"
        "<div style='background:#1c3461;color:#fff;border-radius:8px;padding:4px 10px;"
        "font-size:0.72rem;font-weight:800;letter-spacing:1.2px'>AI</div>"
        "<span style='font-size:1.0rem;font-weight:700;color:#1a1d23'>Barlist Explanation</span>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(st.session_state.explanation)

# ═════════════════════════════════════════════════════════════════════════════
# COMPUTATION LOG (collapsed)
# ═════════════════════════════════════════════════════════════════════════════

if bars is not None or log_lines:
    non_blank = [(ts, tag, msg, det, src) for ts, tag, msg, det, src in log_lines if msg.strip()]
    if non_blank:
        with st.expander("Computation Log", expanded=False):
            log_df = pd.DataFrame(non_blank, columns=["Time","Tag","Message","Detail","Source"])
            st.dataframe(log_df, use_container_width=True, hide_index=True, height=300)

# ═════════════════════════════════════════════════════════════════════════════
# AI ASSISTANT — full-width chat section
# ═════════════════════════════════════════════════════════════════════════════

st.markdown("---")

# Section header
st.markdown(
    "<div style='display:flex;align-items:center;gap:10px;margin-bottom:1rem'>"
    "<div style='background:#1c3461;color:#fff;border-radius:8px;padding:5px 12px;"
    "font-size:0.75rem;font-weight:800;letter-spacing:1.2px'>AI</div>"
    "<span style='font-size:1.05rem;font-weight:700;color:#1a1d23'>"
    "Rebar Detailing Assistant</span>"
    "<span style='font-size:0.8rem;color:#9aa5b4;margin-left:6px'>"
    "Ask about this barlist, ACI 318-19, or Caltrans standards</span>"
    "</div>",
    unsafe_allow_html=True,
)

_api_key_set = _api_key_available()

if not _api_key_set:
    st.info(
        "Set `ANTHROPIC_API_KEY` in your environment to enable the AI assistant.\n\n"
        "```bash\nexport ANTHROPIC_API_KEY=sk-ant-...\n```"
    )
else:
    # Reset chat when template changes
    if st.session_state.get("_chat_template") != template_name:
        st.session_state.chat_messages = []
        st.session_state._chat_template = template_name

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    # Build context-aware system prompt
    _explanation_ctx = st.session_state.get("explanation", "")
    _chat_system = asst.build_system_prompt(
        template_name=template_name,
        params_raw=st.session_state.get("_last_params"),
        bars=st.session_state.get("bars"),
        cost=None,
        warnings=st.session_state.get("warnings", []),
    )
    if _explanation_ctx:
        _chat_system += (
            f"\n\n## Prior AI Explanation\n"
            f"You already generated this explanation for this barlist:\n{_explanation_ctx}"
        )

    # ── Empty state — welcome card with suggestion chips ──────────────────────
    _suggestions = [
        f"What does each bar mark mean for a {template_name}?",
        "Walk me through the quantity formula for one of these bars",
        "What ACI 318-19 sections apply here?",
        "What should I double-check before submitting this barlist?",
        "How does cover affect the bar count in this design?",
        "Explain the difference between primary and T&S steel here",
    ]

    if not st.session_state.chat_messages:
        st.markdown(
            "<div style='text-align:center;padding:2rem 1rem 1rem'>"
            "<div style='display:inline-flex;align-items:center;justify-content:center;"
            "width:48px;height:48px;background:#1c3461;border-radius:50%;margin-bottom:0.75rem'>"
            "<svg width='22' height='22' viewBox='0 0 24 24' fill='none' stroke='white' "
            "stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
            "<path d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'/>"
            "</svg></div>"
            "<div style='font-weight:700;font-size:1rem;color:#1a1d23;margin-bottom:0.25rem'>"
            "Ask me anything about this design</div>"
            "<div style='font-size:0.83rem;color:#9aa5b4;margin-bottom:1.5rem'>"
            "Generate a barlist first for the most relevant answers</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        sug_cols = st.columns(3)
        for i, sug in enumerate(_suggestions):
            if sug_cols[i % 3].button(sug, key=f"sug_{i}", use_container_width=True):
                st.session_state.chat_messages.append({"role": "user", "content": sug})
                st.rerun()
        st.markdown(
            "<div style='margin-top:1rem;border-top:1px solid #f0f2f5'></div>",
            unsafe_allow_html=True,
        )

    # ── Conversation history ──────────────────────────────────────────────────
    for msg in st.session_state.chat_messages:
        if msg["role"] == "user":
            _safe = html.escape(msg["content"])
            st.markdown(
                f'<div class="cnstruct-user-msg">'
                f'<div class="cnstruct-user-bubble">{_safe}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            with st.chat_message("assistant"):
                st.markdown(msg["content"])

    # ── Live input + streaming ────────────────────────────────────────────────
    if user_input := st.chat_input(
        f"Message the assistant…",
        key="chat_input",
    ):
        st.session_state.chat_messages.append({"role": "user", "content": user_input})
        _safe = html.escape(user_input)
        st.markdown(
            f'<div class="cnstruct-user-msg">'
            f'<div class="cnstruct-user-bubble">{_safe}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        with st.chat_message("assistant"):
            placeholder = st.empty()
            full_response = ""
            try:
                for chunk in asst.chat_stream(
                    st.session_state.chat_messages, system=_chat_system
                ):
                    full_response += chunk
                    placeholder.markdown(full_response + "▌")
                placeholder.markdown(full_response)
                st.session_state.chat_messages.append(
                    {"role": "assistant", "content": full_response}
                )
            except Exception as exc:
                err = f"Assistant error: {exc}"
                placeholder.error(err)
                st.session_state.chat_messages.append(
                    {"role": "assistant", "content": err}
                )

    # Clear link — only when there's a conversation
    if st.session_state.chat_messages:
        st.markdown(
            "<div style='text-align:right;margin-top:0.5rem'>",
            unsafe_allow_html=True,
        )
        if st.button("Clear conversation", key="chat_clear"):
            st.session_state.chat_messages = []
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
