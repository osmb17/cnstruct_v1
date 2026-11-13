"""Bake the marketing GLBs for the website's 3D & AR section.

Writes website/public/models/*.glb through the same pipeline as the app's
/api/export/glb route: engine run -> build_geometry -> check_geometry gate ->
make_glb_bytes. Refuses to write a file that fails the geometry check, so the
site can never show a cage the app wouldn't ship.

Run from the repo root after a change that affects these templates' bars or
3D placement:  python3 scripts/bake_website_glbs.py
Keep SHOWCASE_MODELS in website/src/lib/site.ts in sync (labels, bar counts).
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web.glb_export import make_glb_bytes
from web.rebar3d import build_geometry, check_geometry

OUT = ROOT / "website" / "public" / "models"

# filename -> (template, inputs); None = template defaults.
# vistadetail/tests/test_website_showcase_sync.py re-runs these and fails if
# the committed models, captions or homepage demo data no longer match.
BAKES = {
    "box-culvert.glb": ("Box Culvert", {
        "span_ft": "8", "height_ft": "6", "barrel_length_ft": "20",
        "max_earth_cover_ft": "10"}),
    "g2-inlet.glb": ("G2 Inlet", None),
    "headwall.glb": ("Straight Headwall", None),
}


def engine_bars(tpl_name, raw):
    """Run the engine for one showcase structure -> (bars, resolved inputs)."""
    tpl = TEMPLATE_REGISTRY[tpl_name]
    if raw is None:
        raw = {f.name: str(f.default) if f.default is not None else ""
               for f in tpl.inputs}
    bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
    return bars, raw


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for fname, (tpl_name, raw) in BAKES.items():
        bars, raw = engine_bars(tpl_name, raw)
        geo = build_geometry(tpl_name, bars, raw)
        problems = check_geometry(geo, bars)
        if problems:
            raise SystemExit(f"{tpl_name}: geometry check failed: {problems}")
        data = make_glb_bytes(geo)
        (OUT / fname).write_bytes(data)
        print(f"{fname}: {len(data)/1024:.0f} KB, {len(bars)} marks, "
              f"{sum(b.qty for b in bars)} bars")


if __name__ == "__main__":
    main()
