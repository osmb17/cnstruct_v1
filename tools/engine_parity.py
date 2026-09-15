"""Read-only, offline comparison of two checkouts in separate Python processes.

No engine is imported into the parent. No file in either checkout is written.
Gold overrides and AI notes are disabled in the child so comparisons concern
rules for identical input dictionaries, not machine-local manual schedules.
Defaults are synthetic probes, NOT independently verified engineering examples.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


CHILD = r'''
import contextlib, dataclasses, io, json, sys
sys.path.insert(0, sys.argv[1])
from vistadetail.engine import calculator
from vistadetail.engine.templates import TEMPLATE_REGISTRY
import vistadetail.engine.templates as templates
from vistadetail.engine.schema import BarRow
from vistadetail.engine.reasoning_logger import ReasoningLogger
calculator.load_gold_override = lambda *args: None
request = json.load(sys.stdin)
if request['mode'] == 'inventory':
    result = {
        'engine_path': calculator.__file__,
        'schema_fields': [f.name for f in dataclasses.fields(BarRow)],
        'aliases': getattr(templates, 'TEMPLATE_ALIASES', {}),
        'alias_seeds': getattr(templates, 'TEMPLATE_ALIAS_SEEDS', {}),
        'templates': {n: {
            'version': t.version, 'rules': t.rules, 'defaults': t.input_defaults(),
            'inputs': [{ 'name': f.name, 'dtype': f.dtype.__name__,
                        'min': f.min, 'max': f.max, 'choices': f.choices,
                        'default': f.default} for f in t.inputs],
        } for n,t in TEMPLATE_REGISTRY.items()},
    }
else:
    result = []
    for case in request['cases']:
        try:
            template = TEMPLATE_REGISTRY[case.get('engine_template', case['template'])]
            with contextlib.redirect_stdout(io.StringIO()):
                rows = calculator.generate_barlist(
                    template, case['inputs'],
                    ReasoningLogger(None), call_ai=False)
            result.append({'rows': [dataclasses.asdict(r) for r in rows],
                           'validated_inputs': template.parse_and_validate(case['inputs']).to_dict(),
                           'ignored_inputs': sorted(set(case['inputs']) - {f.name for f in template.inputs})})
        except Exception as exc:
            result.append({'error': type(exc).__name__ + ': ' + str(exc)})
print(json.dumps(result, allow_nan=False))
'''


def invoke(root, python, request):
    run = subprocess.run([str(python), "-I", "-c", CHILD, str(Path(root).resolve())],
                         input=json.dumps(request), text=True, capture_output=True,
                         check=True, timeout=120, cwd=root)
    return json.loads(run.stdout)


def normalized_rows(rows):
    """Fabrication fields only; identity/provenance remains in raw evidence."""
    fields = ["mark", "size", "qty", "length_in", "shape", "bend_type"]
    fields += [f"leg_{letter}_in" for letter in "abcdefgjkor"]
    return [{key: round(r[key], 6) if isinstance(r.get(key), float) else r.get(key)
             for key in fields} for r in rows]


def classify(left, right):
    if "error" in left or "error" in right:
        return "INPUT_OR_RUNTIME_DISAGREEMENT" if left != right else "BOTH_REJECTED"
    return ("MATCH" if normalized_rows(left["rows"]) == normalized_rows(right["rows"])
            else "ENGINE PARITY DISAGREEMENT")


def file_map(left, right):
    def hashes(root):
        base = Path(root) / "vistadetail/engine"
        return {str(p.relative_to(base)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(base.rglob("*.py"))}
    a, b = hashes(left), hashes(right)
    return {"identical": sorted(k for k in a.keys() & b.keys() if a[k] == b[k]),
            "divergent": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "classic_only": sorted(a.keys() - b.keys()),
            "pro_only": sorted(b.keys() - a.keys()),
            "classic_sha256": a, "pro_sha256": b}


def compare(classic, pro, classic_python, pro_python):
    initial_files = file_map(classic, pro)
    a = invoke(classic, classic_python, {"mode": "inventory"})
    b = invoke(pro, pro_python, {"mode": "inventory"})
    cases = []
    pairs = [(name, name) for name in sorted(a["templates"].keys() & b["templates"].keys())]
    pairs += [(current, old) for old, current in sorted(a["aliases"].items())
              if old in b["templates"] and current in a["templates"] and old != current]
    for name, pro_name in pairs:
        defaults = a["templates"][name]["defaults"]
        defaults = {**defaults, **a["alias_seeds"].get(pro_name, {})}
        case_id = name if name == pro_name else f"{name}~{pro_name}"
        cases.append({"id": case_id + ":classic-defaults", "template": name,
                      "pro_template": pro_name, "inputs": defaults})
        if "num_structures" in defaults:
            cases.append({"id": case_id + ":two-structures", "template": name,
                          "pro_template": pro_name,
                          "inputs": {**defaults, "num_structures": 2}})
    left = invoke(classic, classic_python, {"mode": "run", "cases": cases})
    right = invoke(pro, pro_python, {"mode": "run", "cases": [
        {**case, "engine_template": case["pro_template"]} for case in cases]})
    comparisons = [{**case, "classification": classify(x, y),
                    "classic": x, "pro": y,
                    "geometry_and_qty_equal_ignoring_marks": (
                        [{k: v for k, v in r.items() if k != "mark"} for r in normalized_rows(x["rows"])] ==
                        [{k: v for k, v in r.items() if k != "mark"} for r in normalized_rows(y["rows"])])
                        if "rows" in x and "rows" in y else None,
                    "reference": "Synthetic input probe; no independent gold adjudication"}
                   for case, x, y in zip(cases, left, right)]
    if initial_files != file_map(classic, pro):
        raise RuntimeError("Engine files changed during parity probe; rerun on a stable snapshot")
    return {"contract": 1, "scope": "Same raw inputs, no AI/store/gold overrides; no winner implied",
            "classic": a, "pro": b, "files": initial_files,
            "cases": comparisons}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--classic", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--pro", type=Path, required=True)
    p.add_argument("--classic-python", type=Path, default=Path(sys.executable))
    p.add_argument("--pro-python", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(compare(args.classic, args.pro, args.classic_python,
                             args.pro_python), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
