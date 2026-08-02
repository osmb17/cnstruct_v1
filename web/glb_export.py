"""
glb_export.py -- Geometry3D -> GLB (binary glTF 2.0) for the in-app 3D
viewer (<model-viewer>) and Android Scene Viewer AR.

Dependency-free like ifc_export.py: a GLB is a 12-byte header + a JSON
chunk + a BIN chunk, all hand-assembled here.

  * every bar centerline -> tube_mesh() at the real bar diameter; one glTF
    primitive per bar group (mark), smooth normals so tubes shade round
  * concrete envelope -> translucent gray shell, flat-shaded (verts are
    duplicated per face so box corners stay crisp)
  * glTF units are meters with +Y up; the engine works in inches, Z up.
    Baked into every vertex: (x, y, z)_in -> (x, z, -y) * 0.0254, which
    also means AR placement comes out at true 1:1 scale for free.

Materials are doubleSided: winding isn't guaranteed by the mesh builders
(DXF/IFC don't care), and the see-through concrete needs backfaces anyway.
"""
from __future__ import annotations

import json
import math
import struct

from web.rebar3d import Geometry3D, tube_mesh

_IN2M = 0.0254

_ARRAY_BUFFER = 34962          # bufferView.target for vertex attributes
_ELEMENT_ARRAY_BUFFER = 34963  # bufferView.target for indices


def _yup_m(p) -> tuple[float, float, float]:
    """Engine inches/Z-up -> glTF meters/Y-up (rotate -90deg about X)."""
    return (p[0] * _IN2M, p[2] * _IN2M, -p[1] * _IN2M)


def _fan(face: tuple[int, ...] | list) -> list[tuple[int, int, int]]:
    """Triangulate a quad/ngon face by fanning from its first vertex."""
    return [(face[0], face[k], face[k + 1]) for k in range(1, len(face) - 1)]


def _smooth_normals(verts, tris):
    """Area-weighted vertex normals (accumulated face cross products)."""
    acc = [[0.0, 0.0, 0.0] for _ in verts]
    for a, b, c in tris:
        va, vb, vc = verts[a], verts[b], verts[c]
        u = (vb[0] - va[0], vb[1] - va[1], vb[2] - va[2])
        v = (vc[0] - va[0], vc[1] - va[1], vc[2] - va[2])
        n = (u[1] * v[2] - u[2] * v[1],
             u[2] * v[0] - u[0] * v[2],
             u[0] * v[1] - u[1] * v[0])
        for i in (a, b, c):
            acc[i][0] += n[0]; acc[i][1] += n[1]; acc[i][2] += n[2]
    out = []
    for n in acc:
        m = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
        out.append((n[0] / m, n[1] / m, n[2] / m) if m > 1e-12
                   else (0.0, 1.0, 0.0))
    return out


class _Bin:
    """Accumulates the BIN chunk; every view starts 4-byte aligned."""

    def __init__(self) -> None:
        self.blob = bytearray()
        self.views: list[dict] = []

    def add_view(self, data: bytes, target: int) -> int:
        while len(self.blob) % 4:
            self.blob.append(0)
        self.views.append({"buffer": 0, "byteOffset": len(self.blob),
                           "byteLength": len(data), "target": target})
        self.blob.extend(data)
        return len(self.views) - 1


def _mesh_primitive(verts, tris, normals, material: int,
                    bin_: _Bin, accessors: list[dict]) -> dict:
    """Pack one triangle mesh into the buffer -> glTF primitive dict."""
    pos = struct.pack(f"<{len(verts) * 3}f",
                      *[c for v in verts for c in v])
    nrm = struct.pack(f"<{len(normals) * 3}f",
                      *[c for n in normals for c in n])
    idx = struct.pack(f"<{len(tris) * 3}I",
                      *[i for t in tris for i in t])

    lo = [min(v[k] for v in verts) for k in range(3)]
    hi = [max(v[k] for v in verts) for k in range(3)]

    prim_attrs = {}
    accessors.append({"bufferView": bin_.add_view(pos, _ARRAY_BUFFER),
                      "componentType": 5126, "count": len(verts),
                      "type": "VEC3", "min": lo, "max": hi})
    prim_attrs["POSITION"] = len(accessors) - 1
    accessors.append({"bufferView": bin_.add_view(nrm, _ARRAY_BUFFER),
                      "componentType": 5126, "count": len(normals),
                      "type": "VEC3"})
    prim_attrs["NORMAL"] = len(accessors) - 1
    accessors.append({"bufferView": bin_.add_view(idx, _ELEMENT_ARRAY_BUFFER),
                      "componentType": 5125, "count": len(tris) * 3,
                      "type": "SCALAR"})
    return {"attributes": prim_attrs, "indices": len(accessors) - 1,
            "material": material, "mode": 4}


def make_glb_bytes(geo: Geometry3D) -> bytes:
    """Serialize placed geometry to binary glTF 2.0."""
    bin_ = _Bin()
    accessors: list[dict] = []
    materials: list[dict] = []
    primitives: list[dict] = []

    # -- rebar: one primitive per group, all of the group's tubes merged ----
    for g in geo.groups:
        verts: list[tuple[float, float, float]] = []
        tris: list[tuple[int, int, int]] = []
        for path in g.polylines:
            tv, tf = tube_mesh(path, g.dia / 2.0, sides=8)
            base = len(verts)
            verts.extend(_yup_m(p) for p in tv)
            for face in tf:
                tris.extend((a + base, b + base, c + base)
                            for a, b, c in _fan(face))
        if not tris:
            continue
        r, gg, b = g.rgb
        materials.append({
            "name": g.layer,
            "pbrMetallicRoughness": {"baseColorFactor": [r, gg, b, 1.0],
                                     "metallicFactor": 0.55,
                                     "roughnessFactor": 0.45},
            "doubleSided": True,
            "extras": {"mark": g.mark, "size": g.size, "qty": g.qty},
        })
        primitives.append(_mesh_primitive(
            verts, tris, _smooth_normals(verts, tris),
            len(materials) - 1, bin_, accessors))

    # -- concrete: flat-shaded translucent shell, verts per face ------------
    cverts: list[tuple[float, float, float]] = []
    cnorms: list[tuple[float, float, float]] = []
    ctris: list[tuple[int, int, int]] = []
    for face in geo.concrete_faces:
        pts = [_yup_m(p) for p in face]
        if len(pts) < 3:
            continue
        u = tuple(pts[1][k] - pts[0][k] for k in range(3))
        v = tuple(pts[2][k] - pts[0][k] for k in range(3))
        n = (u[1] * v[2] - u[2] * v[1],
             u[2] * v[0] - u[0] * v[2],
             u[0] * v[1] - u[1] * v[0])
        m = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
        n = (n[0] / m, n[1] / m, n[2] / m) if m > 1e-12 else (0.0, 1.0, 0.0)
        base = len(cverts)
        cverts.extend(pts)
        cnorms.extend([n] * len(pts))
        ctris.extend(_fan(tuple(range(base, base + len(pts)))))
    if ctris:
        materials.append({
            "name": "CONCRETE",
            "pbrMetallicRoughness": {"baseColorFactor": [0.62, 0.62, 0.60, 0.30],
                                     "metallicFactor": 0.0,
                                     "roughnessFactor": 0.9},
            "alphaMode": "BLEND",
            "doubleSided": True,
        })
        primitives.append(_mesh_primitive(cverts, ctris, cnorms,
                                          len(materials) - 1, bin_, accessors))

    gltf = {
        "asset": {"version": "2.0", "generator": "CNSTRUCT"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": geo.title or geo.template}],
        "meshes": [{"name": geo.template, "primitives": primitives}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": bin_.views,
        "buffers": [{"byteLength": len(bin_.blob)}],
    }

    # -- GLB container: header + JSON chunk (space-padded) + BIN chunk ------
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    bb = bytes(bin_.blob)
    bb += b"\0" * (-len(bb) % 4)
    total = 12 + 8 + len(js) + 8 + len(bb)
    return b"".join([
        struct.pack("<III", 0x46546C67, 2, total),          # 'glTF', v2
        struct.pack("<II", len(js), 0x4E4F534A), js,        # 'JSON'
        struct.pack("<II", len(bb), 0x004E4942), bb,        # 'BIN\0'
    ])


def write_glb(geo: Geometry3D, path: str) -> str:
    with open(path, "wb") as f:
        f.write(make_glb_bytes(geo))
    return path
