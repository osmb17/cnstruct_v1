"""Export the straight, L and U rows that every Caltrans Structures template
produces at its default inputs, for the Barlist Inputter's parity test.

    MPLBACKEND=Agg python tools/export_engine_bar_rows.py desktop/src/freestyle/__fixtures__/engineBarRows.json

Defaults are synthetic probes (no job or customer data). `matches` records
whether the engine's own length equals "sum of legs less the shop bend
deduction"; rows where it is False use the plain sum of the legs.
"""
import sys, json, collections, io, contextlib
sys.path.insert(0, ".")
from vistadetail.engine import calculator
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.hooks import bend_reduce
from vistadetail.engine.bend_types import u_bar_legs, l_bar_legs
calculator.load_gold_override = lambda *a, **k: None
rows, stats, errs = [], collections.Counter(), []
SIZES = ("#3", "#4", "#5", "#6", "#7", "#8", "#9", "#10", "#11")
for name, tpl in sorted(TEMPLATE_REGISTRY.items()):
    raw = {f.name: f.default for f in tpl.inputs if f.default is not None}
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            bars = calculator.generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
    except Exception as e:
        stats["template_error"] += 1; errs.append(f"{name}: {type(e).__name__}: {str(e)[:80]}"); continue
    for b in bars:
        if b.size not in SIZES or not b.length_in: continue
        if b.shape == "Str":
            kind, legs, ded = "straight", [b.length_in], 0
        elif b.shape == "U":
            a, bb, g = u_bar_legs(b)
            if None in (a, bb, g): stats["U_missing_leg"] += 1; continue
            kind, legs, ded = "U", [a, bb, g], bend_reduce("shape_2", b.size)
        elif b.shape == "L":
            a, bb = l_bar_legs(b)
            if None in (a, bb): stats["L_missing_leg"] += 1; continue
            kind, legs, ded = "L", [a, bb], bend_reduce("shape_1", b.size)
        else:
            stats["other_shape"] += 1; continue
        ok = abs(sum(legs) - ded - b.length_in) < 1e-6
        on16 = all(abs(v * 16 - round(v * 16)) < 1e-6 for v in legs + [b.length_in])
        stats[f"{kind}:{'match' if ok else 'DIFF'}"] += 1
        if not on16: stats[f"{kind}:not_on_sixteenth"] += 1
        rows.append({"template": name, "mark": b.mark, "size": b.size, "qty": b.qty, "kind": kind,
                     "legs_in": legs, "length_in": b.length_in, "matches": ok, "on16": on16})
print(len(TEMPLATE_REGISTRY), "templates;", len(rows), "rows"); [print(" ", k, v) for k, v in sorted(stats.items())]
[print("  ERR", e) for e in errs[:4]]
for r in [r for r in rows if not r["matches"]][:8]: print("  DIFF", r["template"], r["mark"], r["kind"], r["size"], r["legs_in"], "->", r["length_in"])
json.dump([r for r in rows if r["on16"]], open(sys.argv[1], "w"), indent=0, sort_keys=True)
