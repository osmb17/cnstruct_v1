"""
dxf_export.py -- Geometry3D -> DXF, two compatibility flavors, inches.

The customer downloads the .dxf and opens it in their CAD: the 3D rebar cage
renders as REAL SOLID TUBES at each bar's nominal diameter, with the concrete
envelope as a solid + wireframe for context.

Flavors (UI maps the user's target CAD to one of these):
  "modern"  R2018 (AC1032) + MESH entities + concrete transparency.
            Best fidelity in AutoCAD 2018+, BricsCAD, Autodesk Viewer.
  "legacy"  R2000 (AC1015) + classic POLYFACE meshes (the 1990s POLYLINE-based
            mesh every DXF reader supports). For DesignCAD 3D Max (Dane Rios,
            2026-07-09 -- his CAD rejects modern DXF), TurboCAD, SketchUp,
            older AutoCAD, and unknown viewers. POLYFACE faces carry at most
            4 vertices, so n-gon tube end-caps are fan-split into triangles.

Per bar group (mark) the file carries coordinated layers:
    REBAR-<GROUP>       swept solid tube meshes
    REBAR-<GROUP>-CL    3D centerlines           (what detailers snap to)
    CONCRETE-SOLID / CONCRETE-EDGES               envelope mesh + wireframe

Geometry comes from web/rebar3d.py (build_geometry); this module only serializes.
"""

from __future__ import annotations

from web.rebar3d import Geometry3D, dedup_path, tube_mesh

CONCRETE_COLOR = 250        # light gray
CONCRETE_TRANSPARENCY = 0.75
DXF_FLAVORS = ("modern", "legacy")


def _fan(face: tuple[int, ...]) -> list[tuple[int, ...]]:
    """POLYFACE faces hold max 4 vertices: pass tris/quads, fan n-gons."""
    if len(face) <= 4:
        return [face]
    return [(face[0], face[i], face[i + 1]) for i in range(1, len(face) - 1)]


def _add_polyface(msp, verts, faces, layer: str, color: int) -> None:
    pf = msp.add_polyface(dxfattribs={"layer": layer, "color": color})
    pf.append_faces([[verts[i] for i in f] for face in faces for f in _fan(face)])


def _add_mesh(msp, verts, faces, layer: str, color: int, transparency=None):
    m = msp.add_mesh(dxfattribs={"layer": layer, "color": color})
    if transparency is not None:
        m.transparency = transparency
    with m.edit_data() as md:
        md.vertices = verts
        md.faces = faces
    return m


def make_dxf_bytes(geo: Geometry3D, flavor: str = "modern") -> bytes:
    """Serialize placed geometry to DXF. flavor: "modern" | "legacy"."""
    import io

    import ezdxf

    if flavor not in DXF_FLAVORS:
        raise ValueError(f"unknown DXF flavor {flavor!r}; use one of {DXF_FLAVORS}")
    legacy = flavor == "legacy"

    doc = ezdxf.new("R2000" if legacy else "R2018")
    doc.header["$INSUNITS"] = 1                  # inches
    msp = doc.modelspace()

    # -- concrete: solid + crisp wireframe ------------------------------------
    doc.layers.add("CONCRETE-SOLID", color=CONCRETE_COLOR)
    doc.layers.add("CONCRETE-EDGES", color=8)
    verts: list = []
    faces: list = []
    index: dict = {}
    for f in geo.concrete_faces:
        fi = []
        for p in f:
            if p not in index:
                index[p] = len(verts)
                verts.append(p)
            fi.append(index[p])
        faces.append(tuple(fi))
    if legacy:
        _add_polyface(msp, verts, faces, "CONCRETE-SOLID", CONCRETE_COLOR)
    else:
        _add_mesh(msp, verts, faces, "CONCRETE-SOLID", CONCRETE_COLOR,
                  transparency=CONCRETE_TRANSPARENCY)
    for a, b in geo.concrete_edges:
        msp.add_line(a, b, dxfattribs={"layer": "CONCRETE-EDGES"})

    # -- rebar: solid tubes + centerlines per group ---------------------------
    for g in geo.groups:
        if g.layer not in doc.layers:               # two groups may share a mark
            doc.layers.add(g.layer, color=g.color)
        cl_layer = f"{g.layer}-CL"
        if cl_layer not in doc.layers:
            doc.layers.add(cl_layer, color=g.color)
        r = g.dia / 2.0
        for pl in g.polylines:
            tverts, tfaces = tube_mesh(pl, r, sides=8)
            if tverts:
                if legacy:
                    _add_polyface(msp, tverts, tfaces, g.layer, g.color)
                else:
                    _add_mesh(msp, tverts, tfaces, g.layer, g.color)
            clean = dedup_path(pl)
            if len(clean) >= 2:
                msp.add_polyline3d(clean, dxfattribs={"layer": cl_layer,
                                                      "color": g.color})

    text = io.StringIO()
    doc.write(text)
    return text.getvalue().encode("utf-8")


def write_dxf(geo: Geometry3D, path: str, flavor: str = "modern") -> str:
    with open(path, "wb") as f:
        f.write(make_dxf_bytes(geo, flavor))
    return path
