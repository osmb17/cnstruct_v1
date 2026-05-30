"""
CNSTRUCT API sidecar.

A thin FastAPI layer over the existing rebar engine.  It imports the engine
(it does NOT modify it), so the 462-test suite stays authoritative.  This is
the shared backend for the future desktop app (runs as a local sidecar) and
any web frontend (runs on the server).

Run locally:
    uvicorn api.main:app --reload --port 8000
    open http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import base64
import threading
from typing import Any

# Use a non-interactive matplotlib backend before web.diagram_gen imports pyplot,
# so diagram rendering works in this headless sidecar process.
import matplotlib
matplotlib.use("Agg")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from vistadetail.engine.calculator import barlist_total_weight_lb, generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_NAMES, TEMPLATE_REGISTRY
from vistadetail.engine.units import parse_ft_in
from web import diagram_gen

from api.serializers import (
    bar_row_to_dict,
    input_field_to_dict,
    log_lines_to_list,
)

# get_diagram_live() mutates module-level globals in web/diagram_gen, so it is
# not thread-safe. Serialize diagram rendering with a lock (cheap — this is a
# single-user local sidecar).
_DIAGRAM_LOCK = threading.Lock()

# Preferred display order (mirrors app.py). Unknown/extra templates are
# appended in registry order so nothing silently disappears.
_PREFERRED_ORDER = [
    "G2 Inlet", "G2 Inlet Top", "G2 Expanded Inlet", "G2 Expanded Inlet Top",
    "G1 Inlet", "G3 Inlet", "G4 Inlet", "G5 Inlet", "G6 Inlet",
    "Straight Headwall", "L Headwall",
    "Box Culvert", "Double Box Culvert", "Junction Structure",
    "Wing Wall", "D84 Wingwall", "D85 Wingwall",
]


def ordered_template_names() -> list[str]:
    ordered = [t for t in _PREFERRED_ORDER if t in TEMPLATE_REGISTRY]
    ordered += [t for t in TEMPLATE_NAMES if t not in _PREFERRED_ORDER]
    return ordered


app = FastAPI(
    title="CNSTRUCT API",
    version="1.0.0",
    description="Rebar barlist engine — shared backend for desktop and web.",
)

# Permissive CORS for local development. Tighten allow_origins before any
# public web deploy (e.g. ["https://app.yourdomain.com"]).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request models ───────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    template: str
    inputs: dict[str, Any] = {}
    call_ai: bool = False


# ── Routes ─────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "templates": len(TEMPLATE_REGISTRY)}


@app.get("/api/templates")
def list_templates() -> dict[str, Any]:
    """Return template display names in preferred UI order."""
    return {"templates": ordered_template_names()}


@app.get("/api/templates/{name}")
def get_template(name: str) -> dict[str, Any]:
    """Return one template's input schema so a frontend can render its form."""
    template = TEMPLATE_REGISTRY.get(name)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {name!r}")
    return {
        "name": template.name,
        "version": getattr(template, "version", ""),
        "inputs": [input_field_to_dict(f) for f in template.inputs],
    }


def _build_params(template, inputs: dict[str, Any]) -> dict[str, Any]:
    """Build params_raw from request inputs.

    Takes provided inputs, parses feet-inches strings for *_ft float fields, and
    falls back to each field's default when missing. Raises HTTPException(422)
    on an unparseable dimension.
    """
    params_raw: dict[str, Any] = {}
    for f in template.inputs:
        if f.name in inputs:
            val = inputs[f.name]
            if f.dtype == float and f.name.endswith("_ft") and isinstance(val, str):
                parsed = parse_ft_in(val)
                if parsed is None:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Cannot parse dimension {val!r} for field {f.name!r}",
                    )
                val = parsed
            params_raw[f.name] = val
        else:
            params_raw[f.name] = f.default
    return params_raw


def _add_diagram_annotations(params_raw: dict[str, Any]) -> dict[str, Any]:
    """Add the synthetic _ft keys the live diagram uses for dimension labels.

    Mirrors app.py: any template with x_dim_ft / y_dim_ft + wall_thick_in gets
    computed interior dimensions, and G2 Inlet gets its derived Y exterior
    (fixed 35.375" interior + 2T). Diagram-only — never fed to the engine.
    """
    p = dict(params_raw)
    try:
        t_in = float(p.get("wall_thick_in", 0) or 0)
        x_ft = p.get("x_dim_ft")
        y_ft = p.get("y_dim_ft")
        if t_in and x_ft is not None:
            p["_inside_x_ft"] = max(0.0, float(x_ft) - 2 * t_in / 12.0)
        if t_in and y_ft is not None:
            p["_inside_y_ft"] = max(0.0, float(y_ft) - 2 * t_in / 12.0)
        # G2 Inlet: Y interior is fixed at 35.375" per D73A; Y ext = int + 2T.
        if t_in and "_y_ext_ft" not in p and y_ft is None and x_ft is not None:
            p["_y_ext_ft"] = (35.375 + 2 * t_in) / 12.0
    except (TypeError, ValueError):
        pass
    return p


@app.post("/api/generate")
def generate(req: GenerateRequest) -> dict[str, Any]:
    """Run the engine for one template invocation and return the barlist."""
    template = TEMPLATE_REGISTRY.get(req.template)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {req.template!r}")

    params_raw = _build_params(template, req.inputs)

    log = ReasoningLogger(None)
    try:
        bars = generate_barlist(template, params_raw, log, call_ai=req.call_ai)
    except ValueError as exc:
        # Input validation / out-of-bounds — a client error, not a server bug.
        raise HTTPException(status_code=422, detail=str(exc))

    lines = log.get_lines()
    return {
        "template": template.name,
        "bars": [bar_row_to_dict(b) for b in bars],
        "total_weight_lb": barlist_total_weight_lb(bars),
        "mark_count": len({b.mark for b in bars}),
        "total_bars": sum(b.qty for b in bars),
        "warnings": [m for (_, tag, m, _, _) in lines if tag.strip() == "WARN"],
        "log": log_lines_to_list(lines),
    }


@app.post("/api/diagram")
def diagram(req: GenerateRequest) -> dict[str, Any]:
    """Render the structure plan diagram for a template + inputs.

    Returns a base64 PNG data URI (or image: null if the template has no
    diagram). Reuses web/diagram_gen.py — the same renderer Streamlit uses.
    """
    template = TEMPLATE_REGISTRY.get(req.template)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {req.template!r}")

    params_raw = _add_diagram_annotations(_build_params(template, req.inputs))

    with _DIAGRAM_LOCK:
        png = diagram_gen.get_diagram_live(template.name, params_raw)

    if not png:
        return {"template": template.name, "image": None}
    uri = "data:image/png;base64," + base64.b64encode(png).decode()
    return {"template": template.name, "image": uri}
