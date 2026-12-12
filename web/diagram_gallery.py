"""
web/diagram_gallery.py — one gallery render, shared by the app and the export.

The drawings a job needs are not one picture: a junction structure is a plan,
five sections, a cut key and an isometric, and a detailer marks up every one of
them. Both the live gallery (/api/diagram) and the PDF export walk the same
ordered set, so the order and the labels are decided here rather than in each
caller.

get_diagram_live() and friends mutate module-level globals in web/diagram_gen
(the pending zone/hotspot queues), so every render in the process funnels
through _GALLERY_LOCK. It is re-entrant: a caller that already holds it can
still ask for a gallery.
"""
from __future__ import annotations

import threading
from typing import Any

# Re-entrant so a caller already inside a render (or a nested export) does not
# deadlock itself.
_GALLERY_LOCK = threading.RLock()


def add_diagram_annotations(params_raw: dict[str, Any]) -> dict[str, Any]:
    """Add the synthetic _ft keys the live diagram uses for dimension labels.

    Any template with x_dim_ft / y_dim_ft + wall_thick_in gets computed interior
    dimensions, and G2 Inlet gets its derived Y exterior (fixed 36" interior
    + 2T). Diagram-only — never fed to the engine.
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
        # G2 Inlet: Y interior defaults to 36", matching inlet_wall_rules; Y ext = int + 2T.
        # When the user overrides Y, that value IS the exterior — carry it through
        # so the diagram's Y label keeps showing a number instead of going blank.
        if t_in and "_y_ext_ft" not in p and x_ft is not None:
            p["_y_ext_ft"] = (float(y_ft) if y_ft is not None
                              else (36.0 + 2 * t_in) / 12.0)
    except (TypeError, ValueError):
        pass
    return p


def render_gallery(template_name: str,
                   params_raw: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Every drawing this template has, in sheet order.

    Returns ``[{"kind", "name", "png", "hotspots", "zones"}, ...]``: the 2D detail,
    the standard-plan overlay, each standard-plan section, then the isometric.
    Views a template does not have are simply absent, and a renderer that raises
    never drops the ones around it.

    Zones and hotspots have to be drained immediately after their own render,
    before the next one clears them — that sequencing is the reason this lives
    in one place.
    """
    from web import diagram_gen

    params_raw = dict(params_raw or {})
    views: list[dict[str, Any]] = []
    with _GALLERY_LOCK:
        png = diagram_gen.get_diagram_live(template_name, params_raw)
        if png:
            views.append({
                "kind": "detail",
                "name": diagram_gen.get_gallery_2d_label(template_name, params_raw),
                "png": png,
                "hotspots": diagram_gen.take_hotspots(),
                "zones": diagram_gen.take_zones(),
            })
        plan_png = diagram_gen.get_plan_view_live(template_name, params_raw)
        if plan_png:
            views.append({
                "kind": "plan",
                "name": diagram_gen.get_plan_view_label(template_name, params_raw),
                "png": plan_png,
                "hotspots": diagram_gen.take_hotspots(),
                "zones": diagram_gen.take_zones(),
            })
        for sect_name, sect_png, sect_spots, sect_zones in \
                diagram_gen.get_section_views_live(template_name, params_raw):
            views.append({"kind": "section", "name": sect_name, "png": sect_png,
                          "hotspots": list(sect_spots), "zones": dict(sect_zones)})
        iso_png = _render_iso(template_name, params_raw)
        if iso_png:
            # The iso registers its zones through the same mechanism (projected
            # from the 3D frame), so they come off the same queue.
            views.append({"kind": "iso", "name": "Isometric View", "png": iso_png,
                          "hotspots": [], "zones": diagram_gen.take_zones()})
    # Bar-mark visibility policy (web/view_policy.py), applied here because this
    # is the one path both the app (/api/diagram) and the PDF shop sheets use.
    # A view that does not draw its reinforcement ships with NO zones and
    # supports_bar_marks=False, so no zone map -- per-view or template-wide
    # fallback -- can hang a mark on it. The renderer may still have
    # registered points; they are dropped here.
    from web import view_policy
    for v in views:
        pol = view_policy.resolve(template_name, v["name"], v["kind"], params_raw)
        v["supports_bar_marks"] = pol.supports_bar_marks
        v["steel_evidence"] = pol.steel_evidence
        if not pol.supports_bar_marks:
            v["zones"] = {}
    return views


# Isometric views ON HOLD (Waldo, 2026-11-07): Classic's effort goes to
# complete, accurate 2D sections first, and no isometric has been reviewed
# against its standard plan or approved for the shop package. They are kept
# out of the gallery -- so out of the app's view navigation AND the PDF shop
# sheets -- without touching their code: web/iso_dispatch.get_iso_live and the
# per-template *_iso.py renderers still work, and restoring one is deleting
# its line here. Inventory and restore notes: docs/isometrics_on_hold.md.
ISO_ON_HOLD: dict[str, str] = {
    "L Headwall":            "not reviewed against D89A/D89B",
    "Straight Headwall":     "not reviewed against D89A/D89B",
    "Box Culvert":           "not reviewed against D80",
    "Double Box Culvert":    "not reviewed against D81",
    "Junction Structure":    "not reviewed against D91A/D91B",
    "G2 Inlet":              "not reviewed against D72B",
    "G2 Inlet Top":          "not reviewed against D72B",
    "G2 Expanded Inlet":     "not reviewed against D72B/D72C",
    "G2 Expanded Inlet Top": "not reviewed against D72B/D72C",
    "Box Culvert Wingwall":  "not reviewed against D84/D85",
    "Retaining Wall Type 1": "not reviewed against B3-1A/B/C",
}


# Exports carry the sheet replays (owner, 2026-11-15: "wire up all new
# diagrams to be able to be exported instead of the old ones"). Each entry is
# an app-drawn 2D detail that a sheet page in the same gallery now covers in
# full, and that carries no bar tag: the PDF drops it when that sheet page is
# present. The app's own viewer keeps every view.
EXPORT_SUPERSEDED: dict[str, tuple[str, str]] = {
    "Box Culvert": ("Typical Section", "Complete Typical Section (D80)"),
    "Double Box Culvert": ("Typical Section", "Typical Section — Live Dimensions (D81)"),
    "G Inlet": ("2D Detail", "Standard Plan (D72B)"),
    "GT1 Inlet": ("2D Detail", "Standard Plan (D72D)"),
    "GT2 Inlet": ("2D Detail", "Standard Plan (D72D)"),
}


def export_views(template_name: str, gallery: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The gallery as the exports print it: every view, less an old 2D detail
    whose sheet replacement is in the same gallery."""
    old, new = EXPORT_SUPERSEDED.get(template_name, (None, None))
    if old and any(v.get("name") == new for v in gallery):
        return [v for v in gallery if v.get("name") != old]
    return list(gallery)


def export_headline(gallery: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The drawing a barlist's first page shows: the 2D detail when the
    export keeps one, else the standard plan, else the first section, so a
    structure drawn only by its sheets (GT3, GO, OS, OL ...) still gets one."""
    for kind in ("detail", "plan", "section"):
        view = next((v for v in gallery if v.get("kind") == kind and v.get("png")), None)
        if view is not None:
            return view
    return None


def _render_iso(template_name: str, params_raw: dict[str, Any]) -> bytes | None:
    """3D isometric PNG for the template + inputs, or None (no iso / render
    fail / the template's isometric is ON HOLD, see ISO_ON_HOLD)."""
    if template_name in ISO_ON_HOLD:
        return None
    try:
        from web import iso_dispatch
        return iso_dispatch.get_iso_live(template_name, params_raw)
    except Exception:
        return None
