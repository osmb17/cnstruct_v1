"""Bake the homepage demo data from the real CNSTRUCT Classic engine.

Runs the same code paths the app uses (api.main generate + PDF export) for a
few structures at their default inputs and writes:

  website/src/lib/demoData.json       barlists, inputs, reasoning lines
  website/public/demo/<id>-<n>.png    shop-drawing sheets from the PDF export

Nothing here is hand-typed: every number on the homepage demo comes from this
run. Re-run after an engine change so the site never drifts from the product.

    cd <repo root>
    python website/scripts/bake_demo.py        # needs the API venv + pdftoppm
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT_JSON = ROOT / "website" / "src" / "lib" / "demoData.json"
OUT_IMG = ROOT / "website" / "public" / "demo"

# Classic structures shown in the hero demo: (id, template, plan sheet, inputs).
CLASSIC = [
    ("g2-inlet", "G2 Inlet", "D72B", {}),
    ("headwall", "Straight Headwall", "D89A", {}),
    ("box-culvert", "Box Culvert", "D80", {}),
]

# The PRO concept walks an ILLUSTRATIVE drawing (drawn for the site, not a
# real job). Its barlist is still real: these are the values the mock drawing
# calls out, run through the Classic Circular Cage template.
PRO_INPUTS = {
    "cage_depth_ft": 10.0,
    "hole_diameter_ft": 3.0,
    "vert_bar_size": "#6",
    "vert_count": 8,
    "cover_in": 3,
    "transverse_type": "T3 Rings",
    "ring_bar_size": "#4",
    "ring_spacing_in": 12,
}


PUBLIC_FLAG = "The engine marked this bar for reviewer confirmation."


def _ft_in(feet: float) -> str:
    total = round(float(feet) * 12 * 16) / 16
    ft, inch = divmod(total, 12)
    whole = int(inch)
    frac = inch - whole
    txt = f"{whole}"
    if frac:
        n = round(frac * 16)
        d = 16
        while n % 2 == 0:
            n, d = n // 2, d // 2
        txt += f" {n}/{d}"
    return f"{int(ft)}'-{txt}\""


def _inputs(template, params, m, only=None):
    from web import defaults
    secondary = {f.name for f in defaults.get_secondary_inputs(template)}
    out = []
    for f in template.inputs:
        v = params.get(f.name)
        if v in (None, "") or f.name == "description":
            continue
        if only is not None and f.name not in only:
            continue
        if only is None and f.name in secondary:
            continue
        label = f.label
        if f.name.endswith("_ft"):
            try:
                v = _ft_in(float(v))
                label = re.sub(r"\s*\(ft\)", "", label)
            except (TypeError, ValueError):
                pass
        elif isinstance(v, float) and v.is_integer():
            v = int(v)
        m_in = re.search(r"\s*\(in\)$", label)
        if m_in and not isinstance(v, str):
            v, label = f'{v}"', label[: m_in.start()]
        out.append({"name": f.name, "label": label.replace(" -- ", " · "),
                    "value": str(v)})
    return out


def _sections(lines):
    secs, cur = [], []
    for _, tag, msg, _, _ in lines:
        tag, msg = tag.strip(), msg.strip()
        if tag == "────":
            if cur:
                secs.append(cur)
            cur = []
        elif msg and tag in ("CALC", "OUT", "✓ OK", "WARN"):
            cur.append((tag, msg))
    if cur:
        secs.append(cur)
    return secs


def _why(rule_mark, all_marks, secs):
    """The engine's own reasoning lines for one bar."""
    pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(rule_mark)}(?![A-Za-z0-9])")
    others = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(o)}(?![A-Za-z0-9])")
              for o in all_marks if o != rule_mark]
    for sec in secs:
        if "relabelled" in " ".join(msg for _, msg in sec):
            continue
        if not any(pat.search(msg) for _, msg in sec):
            continue
        keep = [msg for tag, msg in sec
                if pat.search(msg) or not any(o.search(msg) for o in others)]
        return [k.lstrip("→ ").strip() for k in keep]
    return []


_SHAPE_FILES: dict[str, str] = {}


def _shape_file(uri: str | None) -> str:
    """Bar-shape art comes back as a data URI; store each distinct one once."""
    if not uri or not uri.startswith("data:"):
        return ""
    if uri not in _SHAPE_FILES:
        import base64
        import urllib.parse
        head, body = uri.split(",", 1)
        ext = "svg" if "svg" in head else "png"
        raw = (base64.b64decode(body) if ";base64" in head
               else urllib.parse.unquote(body).encode())
        fn = f"shape-{len(_SHAPE_FILES) + 1}.{ext}"
        (OUT_IMG / fn).write_bytes(raw)
        _SHAPE_FILES[uri] = f"/demo/{fn}"
    return _SHAPE_FILES[uri]


def _site(text: str) -> str:
    """Site copy rule: no em dashes. Punctuation only, wording is untouched."""
    return re.sub(r"\s*—\s*", ": ", text or "")


def _rows(bars, lines, bar_row_to_dict):
    secs = _sections(lines)
    marks = [b.rule_mark for b in bars]
    rows = []
    for b in bars:
        d = bar_row_to_dict(b)
        rows.append({
            "mark": d["mark"],
            "ruleMark": d["rule_mark"],
            "size": d["size"],
            "qty": d["qty"],
            "length": d["length"],
            "shape": d["shape"],
            "bend": str(d["bend_num"] or ""),
            "shapeSrc": _shape_file(d["shape_uri"]),
            "legs": {k.upper(): v["fmt"] for k, v in d["legs"].items() if v["in"]},
            "notes": _site(d["notes"]),
            "ref": _site(d["ref"]),
            # The engine's flag text is an internal engineering note, so the
            # public site only says THAT the row is flagged, never why.
            "flag": PUBLIC_FLAG if d["review_flag"] else "",
            "why": [_site(w) for w in _why(b.rule_mark, marks, secs)],
        })
    return rows


def _sheets(pdf_bytes: bytes, demo_id: str, names: list[str]):
    """Rasterise the landscape drawing sheets of the exported PDF."""
    from PIL import Image, ImageChops
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "x.pdf"
        pdf.write_bytes(pdf_bytes)
        subprocess.run(["pdftoppm", "-r", "130", "-gray", "-png", str(pdf),
                        str(Path(tmp) / "pg")], check=True)
        pages = [Image.open(p) for p in sorted(Path(tmp).glob("pg-*.png"))]
        drawings = [p for p in pages if p.width > p.height]
        for i, (img, name) in enumerate(zip(drawings, names)):
            bbox = ImageChops.invert(img.convert("L")).getbbox()
            pad = 28
            box = (max(bbox[0] - pad, 0), max(bbox[1] - pad, 0),
                   min(bbox[2] + pad, img.width), min(bbox[3] + pad, img.height))
            img = img.crop(box).convert("L").quantize(16)
            fn = f"{demo_id}-{i + 1}.png"
            img.save(OUT_IMG / fn, optimize=True)
            out.append({"name": name, "src": f"/demo/{fn}",
                        "w": img.width, "h": img.height})
    return out


def main() -> None:
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):   # engine log is chatty
        from api import main as m
        from api.serializers import bar_row_to_dict
        from web import diagram_gallery

        classic = []
        for demo_id, name, plan, inputs in CLASSIC:
            t = m._resolve_template(name)
            bars, params, log = m._generate_bars(t, inputs)
            gallery = diagram_gallery.render_gallery(
                t.name, diagram_gallery.add_diagram_annotations(dict(params)))
            pdf = m.export_pdf(m.GenerateRequest(template=name, inputs=inputs),
                               user=None).body
            classic.append({
                "id": demo_id,
                "template": t.name,
                "plan": plan,
                "templateVersion": str(getattr(t, "version", "")),
                "inputs": _inputs(t, params, m),
                "rows": _rows(bars, log.get_lines(), bar_row_to_dict),
                "totalBars": sum(b.qty for b in bars),
                "totalWeightLb": round(m.barlist_total_weight_lb(bars)),
                "sheets": _sheets(pdf, demo_id, [v["name"] for v in gallery]),
            })

        t = m._resolve_template("Circular Cage")
        bars, params, log = m._generate_bars(t, PRO_INPUTS)
        lines = log.get_lines()
        pro = {
            "template": t.name,
            "templateVersion": str(getattr(t, "version", "")),
            "inputs": _inputs(t, params, m, only=set(PRO_INPUTS)),
            "rows": _rows(bars, lines, bar_row_to_dict),
            "checks": [_site(msg.strip()) for _, tag, msg, _, _ in lines
                       if tag.strip() == "✓ OK"],
            "totalBars": sum(b.qty for b in bars),
            "totalWeightLb": round(m.barlist_total_weight_lb(bars)),
        }

    # Last commit that touched the engine/API/renderers, not the website.
    commit = subprocess.run(["git", "log", "-1", "--format=%h", "--",
                             "vistadetail", "api", "web"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    data = {
        "meta": {"engineCommit": commit,
                 "generated": dt.date.today().isoformat()},
        "classic": classic,
        "pro": pro,
    }
    OUT_JSON.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT_JSON.relative_to(ROOT)} "
          f"({OUT_JSON.stat().st_size // 1024} KB) at {commit}")
    for c in classic:
        print(f"  {c['template']}: {len(c['rows'])} rows, {c['totalBars']} bars, "
              f"{c['totalWeightLb']} lb, {len(c['sheets'])} sheets")
    print(f"  PRO concept ({pro['template']}): {len(pro['rows'])} rows, "
          f"{pro['totalBars']} bars")


if __name__ == "__main__":
    main()
