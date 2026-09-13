"""
Render the experimental headwall section and the two things to compare it with.

    python3 -m experiments.draft.render            (from the repo root)

Writes ONLY into experiments/draft/out/. Nothing in static/, web/ or api/ is
read for writing, and no production renderer is modified: the two comparison
images are produced by CALLING the existing functions and saving their bytes
here.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

OUT = Path(__file__).resolve().parent / "out"

DEFAULTS = {
    "wall_width_ft": 8.0,
    "wall_height_ft": 5.0,
    "pipe_qty": 0,
    "pipe_dia_in": '24"',
    "loading_case": "D89A",
    "num_structures": 1,
}


def engine_bars(raw: dict):
    from vistadetail.engine.calculator import generate_barlist
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.templates import TEMPLATE_REGISTRY

    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        log = ReasoningLogger(sheet=None)
        bars = generate_barlist(TEMPLATE_REGISTRY["Straight Headwall"], raw,
                                log, call_ai=False)
    return bars


def matplotlib_section(raw: dict) -> bytes | None:
    """The CURRENT programmatic section, via web/diagram_gen._draw_hw_section.

    Called exactly as _diag_headwall's fallback path calls it, on its own axes
    so the comparison is section-to-section.
    """
    import matplotlib.pyplot as plt
    from web import diagram_gen as dg
    from vistadetail.engine.rules.headwall_rules import _d89_by_height

    H_in = float(raw["wall_height_ft"]) * 12.0
    row = _d89_by_height(H_in, raw.get("loading_case", "D89A"))
    T, W, C = row["T"] / 12, row["W"] / 12, row["C"] / 12
    B, F = row["B"] / 12, row["F"] / 12
    H = H_in / 12.0

    dg._DIM_VALUES = {"C": f'{row["C"]}"', "B": f'{row["B"]}"', "W": f'{row["W"]}"',
                      "H": f'{H_in:.0f}"', "H1": f'{H_in + 12:.0f}"'}
    dg._LIVE_PARAMS = dict(raw)
    dg._ZONES.clear()
    fig, ax = dg._fig(w=7.0, h=7.5)
    dg._draw_hw_section(ax, 0.0, 0.0, 1.0, T=T, W=W, C=C, B=B, F=F, H=H,
                        H1=H + F, F_in=row["F"], T_in=row["T"], c_sz=row["c_s"],
                        cov=2 / 12, fcov=3 / 12, n_lw=int(H) + 1)
    ax.set_xlim(-1.5, W + 1.4)
    ax.set_ylim(-F - 1.3, H + 0.9)
    png = dg._to_png(fig)
    dg._DIM_VALUES, dg._LIVE_PARAMS = {}, {}
    plt.close("all")
    return png


def matplotlib_elevation(raw: dict) -> bytes | None:
    """The CURRENT programmatic elevation, via _hw_front_elevation_png.

    This is the live one: _diag_headwall pairs it with the traced section, so it
    is what a user sees today on the left half of the headwall diagram.
    """
    import matplotlib.pyplot as plt
    from web import diagram_gen as dg
    from vistadetail.engine.rules.headwall_rules import _d89_by_height

    H_in = float(raw["wall_height_ft"]) * 12.0
    case = str(raw.get("loading_case", "D89A")).upper()
    row = _d89_by_height(H_in, case)
    dg._LIVE_PARAMS = dict(raw)
    dg._DIM_VALUES = {}
    dg._ZONES.clear()
    dg._HOTSPOTS.clear()
    try:
        return dg._hw_front_elevation_png(
            float(raw["wall_width_ft"]), H_in / 12.0, row["F"] / 12.0,
            int(raw.get("pipe_qty", 0) or 0),
            str(raw.get("pipe_dia_in", '24"')), case)
    except Exception:
        return None
    finally:
        dg._LIVE_PARAMS, dg._DIM_VALUES = {}, {}
        plt.close("all")


def manual_reference(raw: dict) -> bytes | None:
    """The traced Caltrans D89A section overlay, exactly as production builds it."""
    from web import diagram_gen as dg
    from vistadetail.engine.rules.headwall_rules import _d89_by_height

    H_in = float(raw["wall_height_ft"]) * 12.0
    case = str(raw.get("loading_case", "D89A")).upper()
    row = _d89_by_height(H_in, case)
    dg._LIVE_PARAMS = dict(raw)
    dg._ZONES.clear()
    try:
        return dg._d89_section_png(case, row, H_in)
    finally:
        dg._LIVE_PARAMS = {}


PLAN_PDF = Path("/Users/osmb/VistaSteel/VistaProgram/data/standards/caltrans/"
                "2025/caltransstandardplans2025.pdf")
D89A_PAGE = 270          # 1-based; verified in tools/caltrans2025_plan_index.json


def _plan_crop(box) -> bytes | None:
    """One region of Standard Plan D89A, rasterised. Read-only."""
    if not PLAN_PDF.exists():
        return None
    try:
        import io

        import fitz
        from PIL import Image

        with fitz.open(PLAN_PDF) as doc:
            pix = doc[D89A_PAGE - 1].get_pixmap(dpi=300)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        w, h = img.size
        crop = img.crop((int(box[0] * w), int(box[1] * h),
                         int(box[2] * w), int(box[3] * h)))
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def plan_reinf_mod_reference() -> bytes | None:
    """The REINFORCEMENT MODIFICATION panel, cropped off the plan sheet."""
    return _plan_crop((0.700, 0.245, 0.960, 0.455))


def plan_section_aa_reference() -> bytes | None:
    """SECTION A-A cropped off the plan sheet: the drafting authority here."""
    return _plan_crop((0.495, 0.42, 0.665, 0.72))


def plan_elevation_reference() -> bytes | None:
    """The ELEVATION panel cropped straight off Standard Plan D89A.

    The drafting authority for this view. Read-only: the book is opened, one
    page rasterised, one region cropped, and the result written into out/. The
    PDF is never modified and nothing is cached back into the repo.
    """
    if not PLAN_PDF.exists():
        return None
    try:
        import io

        import fitz
        from PIL import Image

        with fitz.open(PLAN_PDF) as doc:
            pix = doc[D89A_PAGE - 1].get_pixmap(dpi=220)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        w, h = img.size
        crop = img.crop((int(0.035 * w), int(0.095 * h),
                         int(0.215 * w), int(0.245 * h)))
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def build_compare_html(raw: dict, scale_label: str, svg: str, svg_no_st: str,
                       svg_elev: str, mpl_png: bytes | None,
                       ref_png: bytes | None, mpl_elev: bytes | None = None,
                       notes: list[str] | None = None,
                       ref_elev_png: bytes | None = None,
                       svg_aa: str = "", ref_aa_png: bytes | None = None,
                       svg_rm: str = "",
                       ref_rm_png: bytes | None = None) -> str:
    """One self-contained page: every image inlined, nothing fetched.

    Inlined rather than linked so the page survives being opened from a
    preview pane, copied elsewhere, or mailed to Dane as a single file.
    """
    import base64

    def png(b):
        if not b:
            return '<div class="missing">not available</div>'
        return ('<img alt="" src="data:image/png;base64,'
                + base64.b64encode(b).decode() + '">')

    desc = (f'L = {raw["wall_width_ft"]}&prime;   &middot;   '
            f'H = {raw["wall_height_ft"]}&prime;   &middot;   '
            f'{raw["loading_case"]}   &middot;   pipes: {raw["pipe_qty"]}')
    def card(t, s, body):
        return (f'<figure><figcaption><b>{t}</b><span>{s}</span></figcaption>'
                f'<div class="frame">{body}</div></figure>')

    # The two new sheets are landscape A4 and the two references are portrait
    # crops, so they do not share a grid well. Give each sheet a full-width row
    # and let the rasters pair off underneath.
    rm_sheet = card("A. NEW SVG &mdash; REINFORCEMENT MODIFICATION",
                    "fixed A4 sheet &middot; vector &middot; the pipe face",
                    svg_rm)
    rm_refs = (card("B. CURRENT REINFORCEMENT MODIFICATION",
                    "there is none",
                    '<div class="missing">Production has no Straight Headwall '
                    "reinforcement modification detail, and no bar mark for the "
                    "4-#4 diagonals it calls for.</div>")
               + card("C. REAL D89A REFERENCE &mdash; REINFORCEMENT MODIFICATION",
                      "Standard Plan D89A, 2025, sheet page 270",
                      png(ref_rm_png)))
    aa_sheet = card("D. NEW SVG &mdash; SECTION A-A",
                    "fixed A4 sheet &middot; vector &middot; the pipe cut", svg_aa)
    aa_refs = (card("E. CURRENT A-A",
                    "there is none: no headwall entry exists in "
                    "diagram_gen._SECTION_VIEW_FN",
                    '<div class="missing">Production has no Straight Headwall '
                    "Section A-A. The only headwall section it draws is the "
                    "typical section.</div>")
               + card("F. REAL D89A REFERENCE &mdash; SECTION A-A",
                      "Standard Plan D89A, 2025, sheet page 270",
                      png(ref_aa_png)))
    elev_sheet = card("G. NEW SVG &mdash; FRONT ELEVATION",
                      "fixed A4 sheet &middot; vector &middot; same drafting system",
                      svg_elev)
    elev_refs = (card("H. CURRENT MATPLOTLIB ELEVATION",
                      "web/diagram_gen._hw_front_elevation_png &middot; raster",
                      png(mpl_elev))
                 + card("I. PLAN REFERENCE &mdash; D89A ELEVATION",
                        "Standard Plan D89A carries NO reinforcement in this view",
                        png(ref_elev_png)))
    sheets = (card("J. SECTION &mdash; WITHOUT ST (preferred view)",
                   f"frozen &middot; vector &middot; {scale_label}", svg_no_st)
              + card("K. SECTION &mdash; WITH ST",
                     "ST kept in the engine; shown here for reference", svg))
    refs = (card("L. CURRENT MATPLOTLIB SECTION",
                 "web/diagram_gen._draw_hw_section &middot; 200 dpi raster",
                 png(mpl_png))
            + card("M. MANUAL SECTION REFERENCE",
                   "traced D89A base + label overlay &middot; raster",
                   png(ref_png)))
    note_html = ""
    if notes:
        items = "".join(f"<li>{n}</li>" for n in notes)
        note_html = ('<div class="open"><b>Engineering conventions this drawing '
                     f"assumed, still unresolved</b><ul>{items}</ul></div>")
    return f"""<!doctype html>
<meta charset="utf-8">
<title>Headwall section: old vs new</title>
<style>
  body {{ margin:0; padding:24px; background:#f6f6f7; color:#111;
         font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }}
  h1 {{ font-size:17px; margin:0 0 2px; }}
  h2 {{ font-size:13px; margin:26px 0 10px; letter-spacing:.5px;
        text-transform:uppercase; color:#555; }}
  .meta {{ color:#666; font-size:13px; margin-bottom:18px; }}
  .row {{ display:grid; grid-template-columns:repeat(2,1fr); gap:18px;
          align-items:start; }}
  .stack {{ display:grid; grid-template-columns:1fr; gap:18px;
            margin-bottom:18px; }}
  figure {{ margin:0; background:#fff; border:1px solid #dcdce0; border-radius:8px;
            overflow:hidden; }}
  figcaption {{ padding:10px 12px; border-bottom:1px solid #ececed; font-size:12px;
                letter-spacing:.4px; }}
  figcaption span {{ display:block; color:#888; font-weight:400; letter-spacing:0;
                     margin-top:2px; }}
  .frame {{ padding:12px; display:flex; justify-content:center; background:#fff; }}
  img, svg {{ max-width:100%; height:auto; }}
  .missing {{ color:#b00; font-size:12px; padding:40px 0; }}
  .note {{ margin-top:20px; color:#666; font-size:12.5px; max-width:76ch; }}
  .open {{ margin-top:18px; background:#fff; border:1px solid #dcdce0;
           border-radius:8px; padding:12px 16px; font-size:12.5px;
           color:#444; max-width:110ch; }}
  .open ul {{ margin:8px 0 0; padding-left:18px; }}
  .open li {{ margin-bottom:5px; }}
  @media (max-width:1100px) {{ .row {{ grid-template-columns:1fr; }} }}
</style>
<h1>Straight Headwall &mdash; elevation and section</h1>
<div class="meta">{desc}</div>
<h2>Reinforcement modification &mdash; new</h2>
<div class="stack">{rm_sheet}</div>
<div class="row">{rm_refs}</div>
<h2>Section A-A</h2>
<div class="stack">{aa_sheet}</div>
<div class="row">{aa_refs}</div>
<h2>Front elevation</h2>
<div class="stack">{elev_sheet}</div>
<div class="row">{elev_refs}</div>
<h2>Typical section &mdash; frozen</h2>
<div class="stack">{sheets}</div>
<div class="row">{refs}</div>
<p class="note">The two new sheets share one drafting system: same fixed A4
sheet, same snapped-scale rule, same style module, same dimension and leader
primitives, same crossing resolver. The elevation is built FROM the section
object, so F, H1 and the design line cannot drift apart. Open the
<code>_debug.svg</code> files to see the anchor every leader is bound to.</p>
{note_html}
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--L", type=float, default=DEFAULTS["wall_width_ft"])
    ap.add_argument("--H", type=float, default=DEFAULTS["wall_height_ft"])
    ap.add_argument("--case", default=DEFAULTS["loading_case"])
    ap.add_argument("--tag", default="", help="suffix for the output filenames")
    args = ap.parse_args()

    raw = dict(DEFAULTS, wall_width_ft=args.L, wall_height_ft=args.H,
               loading_case=args.case)
    OUT.mkdir(parents=True, exist_ok=True)
    sfx = f"_{args.tag}" if args.tag else ""

    from experiments.draft.draft import (headwall_elevation, headwall_reinf_mod,
                                         headwall_section, headwall_section_aa,
                                         render_elevation, render_reinf_mod,
                                         render_section, render_section_aa)

    bars = engine_bars(raw)
    sec = headwall_section.build(bars, raw)

    svg = render_section.render(sec, debug=False, show_st=True)
    (OUT / f"headwall_section{sfx}.svg").write_text(svg)
    (OUT / f"headwall_section_debug{sfx}.svg").write_text(
        render_section.render(sec, debug=True, show_st=True))
    # ST is the one bar that makes the footing crowded. Both versions ship so
    # the presentation can be judged side by side; neither is removed.
    svg_no_st = render_section.render(sec, debug=False, show_st=False)
    (OUT / f"headwall_section_no_st{sfx}.svg").write_text(svg_no_st)

    # The elevation is built FROM the section, not beside it: it takes the
    # Section object and reads F, zt, h1 and design_z off it, so the two views
    # cannot drift apart on the geometry they share.
    # Section A-A needs a pipe. The default headwall has none, so the A-A
    # sheet is rendered from a pipe variant of the SAME inputs and the pipe
    # barlist that goes with it, never from the no-pipe one.
    raw_pipe = dict(raw, pipe_qty=max(1, int(raw.get("pipe_qty", 0) or 0)))
    bars_pipe = engine_bars(raw_pipe)
    sec_pipe = headwall_section.build(bars_pipe, raw_pipe)
    aa = headwall_section_aa.build(bars_pipe, raw_pipe, sec_pipe)
    svg_aa = render_section_aa.render(aa)
    (OUT / f"headwall_section_aa{sfx}.svg").write_text(svg_aa)
    (OUT / f"headwall_section_aa_debug{sfx}.svg").write_text(
        render_section_aa.render(aa, debug=True))

    # The modification detail is the pipe face, so it rides on the pipe variant
    # of the elevation, not the no-pipe default one.
    elev_pipe = headwall_elevation.build(bars_pipe, raw_pipe, sec_pipe)
    rmod = headwall_reinf_mod.build(bars_pipe, raw_pipe, elev_pipe)
    svg_rm = render_reinf_mod.render(rmod)
    (OUT / f"headwall_reinf_mod{sfx}.svg").write_text(svg_rm)
    (OUT / f"headwall_reinf_mod_debug{sfx}.svg").write_text(
        render_reinf_mod.render(rmod, debug=True))

    elev = headwall_elevation.build(bars, raw, sec)
    svg_elev = render_elevation.render(elev)
    (OUT / f"headwall_elevation{sfx}.svg").write_text(svg_elev)
    (OUT / f"headwall_elevation_debug{sfx}.svg").write_text(
        render_elevation.render(elev, debug=True))

    scale_label = "unknown"
    for line in svg.splitlines():
        if "SCALE" in line:
            scale_label = line.split("SCALE")[-1].split("<")[0].strip()
            break

    if not sfx:
        png = matplotlib_section(raw)
        if png:
            (OUT / "matplotlib_section.png").write_bytes(png)
        ref = manual_reference(raw)
        if ref:
            (OUT / "manual_reference.png").write_bytes(ref)
        mpl_elev = matplotlib_elevation(raw)
        if mpl_elev:
            (OUT / "matplotlib_elevation.png").write_bytes(mpl_elev)
        ref_elev = plan_elevation_reference()
        if ref_elev:
            (OUT / "plan_elevation_d89a.png").write_bytes(ref_elev)
        ref_aa = plan_section_aa_reference()
        if ref_aa:
            (OUT / "plan_section_aa_d89a.png").write_bytes(ref_aa)
        notes = list(dict.fromkeys(list(elev.open_conventions())
                                   + list(aa.open_conventions())
                                   + list(rmod.open_conventions())))
        (OUT / "compare.html").write_text(
            build_compare_html(raw, scale_label, svg, svg_no_st, svg_elev,
                               png, ref, mpl_elev, notes, ref_elev,
                               svg_aa, ref_aa, svg_rm,
                               plan_reinf_mod_reference()))

    print("\nunresolved engineering conventions (drawing assumed, engine untouched):")
    for line in dict.fromkeys(list(elev.open_conventions())
                          + list(aa.open_conventions())):
        print(f"  · {line}")

    print(f"wrote {OUT}")
    for f in sorted(OUT.iterdir()):
        print(f"  {f.name:34} {f.stat().st_size:>8,} B")


if __name__ == "__main__":
    main()
