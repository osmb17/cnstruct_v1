"""
dxf_export.py -- Geometry3D -> AutoCAD-ready DXF (R2018, inches).

The customer downloads the .dxf and opens it in AutoCAD (or any CAD tool):
the 3D rebar cage renders as REAL SOLID TUBES at each bar's nominal diameter,
with the concrete envelope as a translucent solid + wireframe for context.

Per bar group (mark) the file carries THREE coordinated layers:
    REBAR-<GROUP>       swept solid tube meshes  (MESH entities)
    REBAR-<GROUP>-CL    3D centerlines           (POLYLINE, what detailers snap to)
    CONCRETE-SOLID / CONCRETE-EDGES               envelope mesh + wireframe

Geometry comes from web/rebar3d.py (build_geometry); this module only serializes.
"""

from __future__ import annotations

from web.rebar3d import Geometry3D, tube_mesh

CONCRETE_COLOR = 250        # light gray
CONCRETE_TRANSPARENCY = 0.75


def make_dxf_bytes(geo: Geometry3D) -> bytes:
    """Serialize placed geometry to a DXF R2018 byte string."""
    import io

    import ezdxf

    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 1                  # inches
    msp = doc.modelspace()

    # -- concrete: translucent solid mesh + crisp wireframe ------------------
    doc.layers.add("CONCRETE-SOLID", color=CONCRETE_COLOR)
    doc.layers.add("CONCRETE-EDGES", color=8)
    mesh = msp.add_mesh(dxfattribs={"layer": "CONCRETE-SOLID",
                                    "color": CONCRETE_COLOR})
    mesh.transparency = CONCRETE_TRANSPARENCY
    with mesh.edit_data() as md:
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
        md.vertices = verts
        md.faces = faces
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
            verts, faces = tube_mesh(pl, r, sides=8)
            if verts:
                m = msp.add_mesh(dxfattribs={"layer": g.layer, "color": g.color})
                with m.edit_data() as md:
                    md.vertices = verts
                    md.faces = faces
            msp.add_polyline3d(pl, dxfattribs={"layer": cl_layer,
                                               "color": g.color})

    text = io.StringIO()
    doc.write(text)
    return text.getvalue().encode("utf-8")


def write_dxf(geo: Geometry3D, path: str) -> str:
    with open(path, "wb") as f:
        f.write(make_dxf_bytes(geo))
    return path
