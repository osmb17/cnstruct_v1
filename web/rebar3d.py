"""
rebar3d.py -- Core 3D geometry engine for CAD deliverables (DXF / IFC).

Turns an engine barlist (list[BarRow]) plus template inputs into placed 3D
geometry:

  * every bar -> a 3D centerline polyline (from bend type + leg dims)
  * every centerline -> a swept solid tube mesh at the real bar diameter
  * the concrete -> a closed quad-face solid (envelope)

Serializers consume this module:
  web/dxf_export.py  -> AutoCAD-native .dxf   (MESH tubes + centerlines)
  web/ifc_export.py  -> IFC4 .ifc             (IfcReinforcingBar / IfcSweptDiskSolid)

Layouts are per-template (LAYOUT_REGISTRY): the bar SHAPES come free from the
engine data; the layout function contributes the placement knowledge (where each
mark sits, how qty is arrayed). Placement mirrors web/*_iso.py where one exists.

Axes (match the iso renderers):
    x -> span / width      y -> length into structure     z -> vertical
    all units INCHES; origin at the outer bottom-front-left corner.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# bar size -> nominal diameter (in)
SIZE_DIA = {"#3": 0.375, "#4": 0.500, "#5": 0.625, "#6": 0.750,
            "#7": 0.875, "#8": 1.000, "#9": 1.128, "#10": 1.270, "#11": 1.410}

Pt = tuple[float, float, float]
Poly = list[Pt]
Face = list[Pt]

# AutoCAD ACI palette cycle for bar groups (also mapped to RGB for IFC/preview)
ACI_RGB = {1: (0.82, 0.07, 0.07), 3: (0.10, 0.63, 0.10), 4: (0.00, 0.65, 0.65),
           5: (0.13, 0.31, 0.80), 6: (0.75, 0.00, 0.75), 30: (0.90, 0.53, 0.00),
           8: (0.53, 0.53, 0.53), 2: (0.80, 0.75, 0.00), 92: (0.35, 0.45, 0.60),
           210: (0.45, 0.20, 0.75), 40: (0.72, 0.60, 0.20), 141: (0.30, 0.65, 0.45)}
_PALETTE = list(ACI_RGB.keys())


@dataclass
class BarGroup:
    """One placed group: a mark's centerlines + display style."""
    label: str                 # short stable slug, e.g. "A-inv", "HP-D2"
    mark: str                  # engine mark ("600", "" ...)
    size: str                  # "#4".."#11"
    color: int                 # AutoCAD ACI color index
    qty: int                   # engine qty (placement must match)
    polylines: list[Poly] = field(default_factory=list)

    @property
    def dia(self) -> float:
        return SIZE_DIA.get(self.size, 0.5)

    @property
    def layer(self) -> str:
        return f"REBAR-{self.label.upper()}"

    @property
    def rgb(self) -> tuple[float, float, float]:
        return ACI_RGB.get(self.color, (0.2, 0.2, 0.2))


@dataclass
class Geometry3D:
    """Everything a serializer needs for one structure."""
    template: str
    title: str
    groups: list[BarGroup]
    concrete_faces: list[Face]          # closed solid, quad/ngon faces
    concrete_edges: list[tuple[Pt, Pt]]  # wireframe (drawing aid)
    dims: dict                           # W/L/Htot + template dims (bounds checks)


# ---------------------------------------------------------------------------
# Vector + tube meshing helpers
# ---------------------------------------------------------------------------
def _sub(a: Pt, b: Pt) -> Pt:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a: Pt, b: Pt) -> Pt:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a: Pt, s: float) -> Pt:
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a: Pt, b: Pt) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Pt, b: Pt) -> Pt:
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(a: Pt) -> Pt:
    m = math.sqrt(_dot(a, a))
    return (a[0] / m, a[1] / m, a[2] / m) if m > 1e-12 else (0.0, 0.0, 1.0)


def tube_mesh(path: Poly, radius: float, sides: int = 8
              ) -> tuple[list[Pt], list[tuple[int, ...]]]:
    """
    Sweep a circle of `radius` along `path` (bar centerline) -> (vertices, faces).

    Uses parallel-transport frames so the tube doesn't twist; at interior
    vertices the ring sits in the miter (bisector) plane. A path whose first
    and last points coincide is treated as a CLOSED loop (hoops); open paths
    get flat end-cap faces. Faces are quads (+ two ngon caps when open).
    """
    closed = (len(path) > 3 and
              math.dist(path[0], path[-1]) < 1e-9)
    pts = path[:-1] if closed else list(path)
    n = len(pts)
    if n < 2:
        return [], []

    # segment directions + per-vertex tangents (miter at interior vertices)
    if closed:
        dirs = [_norm(_sub(pts[(i + 1) % n], pts[i])) for i in range(n)]
        tangents = []
        for i in range(n):
            t = _add(dirs[i - 1], dirs[i])
            tangents.append(_norm(t) if _dot(t, t) > 1e-12 else dirs[i])
    else:
        dirs = [_norm(_sub(pts[i + 1], pts[i])) for i in range(n - 1)]
        tangents = [dirs[0]]
        for i in range(1, n - 1):
            t = _add(dirs[i - 1], dirs[i])
            tangents.append(_norm(t) if _dot(t, t) > 1e-12 else dirs[i])
        tangents.append(dirs[-1])

    # initial frame normal: anything perpendicular to the first tangent
    t0 = tangents[0]
    ref = (0.0, 0.0, 1.0) if abs(t0[2]) < 0.9 else (1.0, 0.0, 0.0)
    nrm = _norm(_cross(ref, t0))

    verts: list[Pt] = []
    ring_of: list[int] = []          # start index of each ring
    ang = [2 * math.pi * k / sides for k in range(sides)]
    for i in range(n):
        t = tangents[i]
        # parallel transport: strip the tangent component, renormalize
        nrm = _norm(_sub(nrm, _mul(t, _dot(nrm, t))))
        bin_ = _norm(_cross(t, nrm))
        ring_of.append(len(verts))
        for a in ang:
            off = _add(_mul(nrm, radius * math.cos(a)),
                       _mul(bin_, radius * math.sin(a)))
            verts.append(_add(pts[i], off))

    faces: list[tuple[int, ...]] = []
    seg_count = n if closed else n - 1
    for i in range(seg_count):
        r0, r1 = ring_of[i], ring_of[(i + 1) % n]
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((r0 + k, r0 + k2, r1 + k2, r1 + k))
    if not closed:
        faces.append(tuple(range(ring_of[0] + sides - 1, ring_of[0] - 1, -1)))
        faces.append(tuple(range(ring_of[-1], ring_of[-1] + sides)))
    return verts, faces


# ---------------------------------------------------------------------------
# Concrete solids (closed quad-face shells)
# ---------------------------------------------------------------------------
def _quad(a: Pt, b: Pt, c: Pt, d: Pt) -> Face:
    return [a, b, c, d]


def box_faces(x0, y0, z0, x1, y1, z1) -> list[Face]:
    """6 outward-ordered faces of an axis-aligned box."""
    return [
        _quad((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)),  # bottom
        _quad((x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (x1, y0, z1)),  # top
        _quad((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)),  # left
        _quad((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)),  # right
        _quad((x0, y0, z0), (x0, y0, z1), (x1, y0, z1), (x1, y0, z0)),  # front
        _quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)),  # back
    ]


def box_tunnel_faces(W, L, Htot, xl, xr, zb, zt) -> list[Face]:
    """
    Closed solid: outer box W x L x Htot with a rectangular tunnel
    (x in [xl,xr], z in [zb,zt]) running the full y length.
    All faces are rectangles: 4 outer + 4 tunnel walls + 2x4 frame rings.
    """
    faces = [
        _quad((0, 0, 0), (W, 0, 0), (W, L, 0), (0, L, 0)),              # bottom
        _quad((0, 0, Htot), (0, L, Htot), (W, L, Htot), (W, 0, Htot)),  # top
        _quad((0, 0, 0), (0, L, 0), (0, L, Htot), (0, 0, Htot)),        # left
        _quad((W, 0, 0), (W, 0, Htot), (W, L, Htot), (W, L, 0)),        # right
        # tunnel interior (normals point INTO the tunnel = out of the solid)
        _quad((xl, 0, zb), (xr, 0, zb), (xr, L, zb), (xl, L, zb)),      # floor
        _quad((xl, 0, zt), (xl, L, zt), (xr, L, zt), (xr, 0, zt)),      # ceiling
        _quad((xl, 0, zb), (xl, L, zb), (xl, L, zt), (xl, 0, zt)),      # t-left
        _quad((xr, 0, zb), (xr, 0, zt), (xr, L, zt), (xr, L, zb)),      # t-right
    ]
    for y, flip in ((0.0, False), (L, True)):
        ring = [
            _quad((0, y, 0), (W, y, 0), (W, y, zb), (0, y, zb)),          # below
            _quad((0, y, zt), (W, y, zt), (W, y, Htot), (0, y, Htot)),    # above
            _quad((0, y, zb), (xl, y, zb), (xl, y, zt), (0, y, zt)),      # left of
            _quad((xr, y, zb), (W, y, zb), (W, y, zt), (xr, y, zt)),      # right of
        ]
        if flip:
            ring = [list(reversed(f)) for f in ring]
        faces += ring
    return faces


def faces_to_edges(faces: list[Face]) -> list[tuple[Pt, Pt]]:
    """Unique edges of a face set (wireframe layer)."""
    seen, edges = set(), []
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            key = (min(a, b), max(a, b))
            if key not in seen:
                seen.add(key)
                edges.append((a, b))
    return edges


def _line(a: float, b: float, n: int) -> list[float]:
    if n <= 1:
        return [(a + b) / 2.0]
    step = (b - a) / (n - 1)
    return [a + i * step for i in range(n)]


def _circle(center: Pt, r: float, axis: str, segs: int = 24) -> Poly:
    """Closed circular path (first == last point) around `center`.
    axis = plane normal direction: 'x' (circle in y-z), 'y' (x-z), 'z' (x-y)."""
    cx, cy, cz = center
    pts: Poly = []
    for k in range(segs + 1):
        a = 2 * math.pi * k / segs
        c, s = r * math.cos(a), r * math.sin(a)
        if axis == "x":
            pts.append((cx, cy + c, cz + s))
        elif axis == "y":
            pts.append((cx + c, cy, cz + s))
        else:
            pts.append((cx + c, cy + s, cz))
    return pts


# ---------------------------------------------------------------------------
# Template layout: BOX CULVERT (D80)
# ---------------------------------------------------------------------------
def _box_culvert_geometry(bars, params_raw) -> Geometry3D:
    from vistadetail.engine.reasoning_logger import ReasoningLogger
    from vistadetail.engine.rules.box_culvert_rules import _bc_lookup

    span = int(float(params_raw["span_ft"]))
    height = float(params_raw["height_ft"])
    length = float(params_raw.get("barrel_length_ft", 20.0))
    cover = int(float(params_raw.get("max_earth_cover_ft", 10)))
    trow = _bc_lookup(span, int(height), cover, ReasoningLogger(sheet=None))

    S, H, L = span * 12.0, height * 12.0, length * 12.0
    T1, T2, T3 = trow["T1"], trow["T2"], trow["T3"]
    W, Htot = S + 2 * T2, H + T1 + T3
    clr = 2.0
    xin_l, xin_r = T2, T2 + S
    zin_b, zin_t = T3, T3 + H

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)

    groups: list[BarGroup] = []

    for r in by_rule.get("rule_bc_a_bars", []):
        roof = "roof" in (r.notes or "").lower()
        z = (zin_t + clr) if roof else (zin_b - clr)
        hook_z = -(r.leg_a_in or 8.0) if roof else (r.leg_a_in or 8.0)
        g = BarGroup("A-roof" if roof else "A-inv", r.mark, r.size, 1, r.qty)
        for y in _line(3, L - 3, r.qty):
            g.polylines.append([(3.0, y, z), (3.0 + r.leg_b_in, y, z),
                                (3.0 + r.leg_b_in, y, z + hook_z)])
        groups.append(g)

    for r in by_rule.get("rule_bc_b_bars", []):
        g = BarGroup("B-wall", r.mark, r.size, 3, r.qty)
        z0, z1 = clr + 1.0, clr + 1.0 + r.leg_b_in
        per_wall = max(1, r.qty // 2)
        for (bx, sgn) in ((clr, +1.0), (W - clr, -1.0)):
            leg = r.leg_a_in * sgn
            for y in _line(3, L - 3, per_wall):
                g.polylines.append([(bx + leg, y, z1), (bx, y, z1),
                                    (bx, y, z0), (bx + leg, y, z0)])
        groups.append(g)

    for r in by_rule.get("rule_bc_e_bars", []):
        g = BarGroup("E-wall", r.mark, r.size, 4, r.qty)
        per_wall = max(1, r.qty // 2)
        for bx in (xin_l - 1.5, xin_r + 1.5):
            for y in _line(3, L - 3, per_wall):
                g.polylines.append([(bx, y, 3.0), (bx, y, 3.0 + r.length_in)])
        groups.append(g)

    for r in by_rule.get("rule_bc_f_bars", []):
        g = BarGroup("F-roof", r.mark, r.size, 5, r.qty)
        z = Htot - clr
        for y in _line(3, L - 3, r.qty):
            g.polylines.append([(3.0, y, z), (3.0 + r.length_in, y, z)])
        groups.append(g)

    for r in by_rule.get("rule_bc_i_bars", []):
        g = BarGroup("I-invert", r.mark, r.size, 6, r.qty)
        for x in _line(xin_l + 3, xin_r - 3, r.qty):
            g.polylines.append([(x, 3.0, clr), (x, 3.0 + r.length_in, clr)])
        groups.append(g)

    for r in by_rule.get("rule_bc_roof_long_bars", []):
        g = BarGroup("RL-roof", r.mark, r.size, 30, r.qty)
        z = Htot - clr - 2.0
        for x in _line(xin_l + 3, xin_r - 3, r.qty):
            g.polylines.append([(x, 3.0, z), (x, 3.0 + r.length_in, z)])
        groups.append(g)

    for r in by_rule.get("rule_bc_h_bars", []):
        g = BarGroup("H-long", r.mark, r.size, 8, r.qty)
        per_face = max(1, r.qty // 4)
        for fx in (1.5, xin_l - 1.5, xin_r + 1.5, W - 1.5):
            for z in _line(zin_b, zin_t, per_face):
                g.polylines.append([(fx, 3.0, z), (fx, 3.0 + r.length_in, z)])
        groups.append(g)

    # WS1 wall spreaders: small U across the wall thickness, tying the two mats
    for r in by_rule.get("rule_bc_well_spreaders", []):
        g = BarGroup("WS-spreader", r.mark, r.size, 2, r.qty)
        gut, tail = r.leg_b_in, r.leg_a_in
        zc = zin_b + H / 2.0
        per_wall = max(1, r.qty // 2)
        walls = [(T2 / 2 - gut / 2, +1.0), (W - T2 / 2 + gut / 2, -1.0)]
        counts = [per_wall, r.qty - per_wall]
        for (x0, sgn), cnt in zip(walls, counts):
            for y in _line(6, L - 6, cnt):
                g.polylines.append([
                    (x0, y - tail, zc), (x0, y, zc),
                    (x0 + sgn * gut, y, zc), (x0 + sgn * gut, y - tail, zc)])
        groups.append(g)

    faces = box_tunnel_faces(W, L, Htot, xin_l, xin_r, zin_b, zin_t)
    return Geometry3D(
        template="Box Culvert",
        title=f"BOX CULVERT (D80)  {span}'x{height:g}'  L={length:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": L, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Template layout: JUNCTION STRUCTURE (D91A/B)
# ---------------------------------------------------------------------------
def _junction_geometry(bars, params_raw) -> Geometry3D:
    from vistadetail.engine.rules.junction_structure_rules import _D91B, _KNOWN_HB

    span = float(params_raw["span_ft"])
    length = float(params_raw.get("length_ft", span))
    hb = float(params_raw["hb_ft"])
    cover = int(float(params_raw.get("max_earth_cover_ft", 10)))
    d1 = float(params_raw.get("d1_in", 36))
    d2 = float(params_raw.get("d2_in", 48))

    ck = 20 if cover > 10 else 10
    key = (round(hb * 2) / 2, int(round(span)), ck)
    row = _D91B.get(key)
    if not row:
        nhb = min(_KNOWN_HB, key=lambda h: abs(h - hb))
        spans = sorted({k[1] for k in _D91B if k[0] == nhb and k[2] == ck})
        nsp = min(spans, key=lambda s: abs(s - span)) if spans else int(round(span))
        row = _D91B.get((nhb, nsp, ck), dict(ts=8, t=8, bs=8))
    t, ts, bs = float(row["t"]), float(row["ts"]), float(row["bs"])

    S, L, HB = span * 12.0, length * 12.0, hb * 12.0
    W, Dy, Htot = S + 2 * t, L + 2 * t, bs + HB + ts
    zc = bs + HB * 0.47                     # pipe centerline (matches the iso)
    r1, r2 = d1 / 2.0, d2 / 2.0

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)

    groups: list[BarGroup] = []

    def split2(q: int) -> tuple[int, int]:
        return q // 2, q - q // 2

    # a-bars: bottom/top slab mats, straight + U variants, both plan directions
    for r in by_rule.get("rule_junc_a_bars", []):
        top = "top" in (r.notes or "").lower() or "roof" in (r.notes or "").lower()
        is_u = r.shape == "U"
        z = (Htot - 3.0) if top else 3.0
        leg_z = -(r.leg_a_in or 12.0) if top else (r.leg_a_in or 12.0)
        run = r.leg_b_in if is_u else r.length_in
        label = f"A-{'top' if top else 'bot'}-{'U' if is_u else 'str'}"
        color = 1 if not is_u else 30
        g = BarGroup(label, r.mark, r.size, color, r.qty)
        nx, ny = split2(r.qty)
        x0 = (W - run) / 2.0
        off = 1.2 if is_u else 0.0          # keep the two mats visually apart
        for y in _line(t + 2, Dy - t - 2, nx):        # bars running x
            p = [(x0, y, z + off), (x0 + run, y, z + off)]
            if is_u:
                p = [(x0, y, z + off + leg_z)] + p + [(x0 + run, y, z + off + leg_z)]
            g.polylines.append(p)
        for x in _line(t + 2, W - t - 2, ny):         # bars running y
            p = [(x, x0, z - 0.7 + off), (x, x0 + run, z - 0.7 + off)]
            if is_u:
                p = [(x, x0, z - 0.7 + off + leg_z)] + p + \
                    [(x, x0 + run, z - 0.7 + off + leg_z)]
            g.polylines.append(p)
        groups.append(g)

    # e-bars: verticals at the interior wall faces, 4 walls
    for r in by_rule.get("rule_junc_e_bars", []):
        g = BarGroup("E-wall", r.mark, r.size, 4, r.qty)
        per = max(1, r.qty // 4)
        z0, z1 = 3.0, 3.0 + r.length_in
        ins = t - 2.5
        walls = [("y", ins), ("y", Dy - ins), ("x", ins), ("x", W - ins)]
        for axis, c in walls:
            for u in _line(t + 4, (W if axis == "y" else Dy) - t - 4, per):
                if axis == "y":
                    g.polylines.append([(u, c, z0), (u, c, z1)])
                else:
                    g.polylines.append([(c, u, z0), (c, u, z1)])
        groups.append(g)

    # b-bars: U verticals at the exterior faces, legs lapping into the slabs
    for r in by_rule.get("rule_junc_b_bars", []):
        g = BarGroup("B-wall-U", r.mark, r.size, 3, r.qty)
        per = max(1, r.qty // 4)
        leg = r.leg_a_in
        z0, z1 = 3.0, 3.0 + r.leg_b_in
        walls = [("y", 2.5, +1), ("y", Dy - 2.5, -1), ("x", 2.5, +1), ("x", W - 2.5, -1)]
        for axis, c, sgn in walls:
            for u in _line(t + 4, (W if axis == "y" else Dy) - t - 4, per):
                if axis == "y":
                    g.polylines.append([(u, c + sgn * leg, z1), (u, c, z1),
                                        (u, c, z0), (u, c + sgn * leg, z0)])
                else:
                    g.polylines.append([(c + sgn * leg, u, z1), (c, u, z1),
                                        (c, u, z0), (c + sgn * leg, u, z0)])
        groups.append(g)

    # slab longitudinal mats
    for r in by_rule.get("rule_junc_slab_longs", []):
        note = (r.notes or "").lower()
        run = r.length_in
        u0 = t + 3.0
        if "bottom" in note:
            g = BarGroup("SL-bot", r.mark, r.size, 6, r.qty)
            n1, n2 = split2(r.qty)
            for y in _line(u0, Dy - t - 3, n1):
                g.polylines.append([(u0, y, 2.2), (u0 + run, y, 2.2)])
            for x in _line(u0, W - t - 3, n2):
                g.polylines.append([(x, u0, bs - 2.2), (x, u0 + run, bs - 2.2)])
        elif "inner" in note:
            g = BarGroup("SL-roof-in", r.mark, r.size, 92, r.qty)
            for y in _line(u0, Dy - t - 3, r.qty):
                g.polylines.append([(u0, y, bs + HB + 2.2), (u0 + run, y, bs + HB + 2.2)])
        else:
            g = BarGroup("SL-roof-out", r.mark, r.size, 210, r.qty)
            for x in _line(u0, W - t - 3, r.qty):
                g.polylines.append([(x, u0, Htot - 2.2), (x, u0 + run, Htot - 2.2)])
        groups.append(g)

    # wall horizontal longitudinals: 4 walls x 2 faces x rows
    for r in by_rule.get("rule_junc_wall_horiz", []):
        g = BarGroup("WH-wall", r.mark, r.size, 8, r.qty)
        per_wall = max(1, r.qty // 4)
        rows = max(1, per_wall // 2)
        run = r.length_in
        u0 = t + 3.0
        walls = [("y", (2.5, t - 2.5)), ("y", (Dy - t + 2.5, Dy - 2.5)),
                 ("x", (2.5, t - 2.5)), ("x", (W - t + 2.5, W - 2.5))]
        for axis, cs in walls:
            for c in cs:
                for z in _line(bs + 6, bs + HB - 6, rows):
                    if axis == "y":
                        g.polylines.append([(u0, c, z), (u0 + run, c, z)])
                    else:
                        g.polylines.append([(c, u0, z), (c, u0 + run, z)])
        groups.append(g)

    # hoops at pipe openings + manhole; extra roof bars at the manhole
    hoop_rows = [r for r in by_rule.get("rule_junc_hoops", [])
                 if r.shape == "Rng" and "manhole" not in (r.notes or "").lower()]
    hoop_rows.sort(key=lambda r: r.length_in)           # smaller ring -> D1
    for idx, r in enumerate(hoop_rows):
        rad = r.length_in / (2 * math.pi)
        if idx == 0:      # D1 inlet, LEFT wall (circle in the y-z plane)
            g = BarGroup("HP-D1", r.mark, r.size, 2, r.qty)
            for x in _line(2.5, t - 2.5, r.qty):
                g.polylines.append(_circle((x, Dy / 2.0, zc), rad, "x"))
        else:             # D2 outlet, FRONT wall (circle in the x-z plane)
            g = BarGroup("HP-D2", r.mark, r.size, 40, r.qty)
            for y in _line(2.5, t - 2.5, r.qty):
                g.polylines.append(_circle((W / 2.0, y, zc), rad, "y"))
        groups.append(g)
    for r in by_rule.get("rule_junc_hoops", []):
        note = (r.notes or "").lower()
        if r.shape == "Rng" and "manhole" in note:
            rad = r.length_in / (2 * math.pi)
            g = BarGroup("HP-MH", r.mark, r.size, 141, r.qty)
            for z in _line(bs + HB + 2.5, Htot - 2.5, r.qty):
                g.polylines.append(_circle((W / 2.0, Dy / 2.0, z), rad, "z"))
            groups.append(g)
        elif r.shape != "Rng":                           # extra #4 at manhole
            g = BarGroup("MH-extra", r.mark, r.size, 6, r.qty)
            n1, n2 = split2(r.qty)
            z = bs + HB + ts / 2.0
            x0 = (W - r.length_in) / 2.0
            for y in _line(Dy / 2 - 16, Dy / 2 + 16, n1):
                g.polylines.append([(x0, y, z), (x0 + r.length_in, y, z)])
            for x in _line(W / 2 - 16, W / 2 + 16, n2):
                g.polylines.append([(x, x0, z + 0.9), (x, x0 + r.length_in, z + 0.9)])
            groups.append(g)

    # extra a-bars above + below each pipe opening (in that opening's wall)
    pipe_rows = by_rule.get("rule_junc_main_pipe_bars", [])
    for r in pipe_rows:
        d1_bar = "d1" in (r.notes or "").lower()
        rad = r1 if d1_bar else r2
        g = BarGroup("PB-D1" if d1_bar else "PB-D2", r.mark, r.size,
                     30 if d1_bar else 2, r.qty)
        n_above, n_below = split2(r.qty)
        u0 = (Dy - r.length_in) / 2.0 if d1_bar else (W - r.length_in) / 2.0
        for n_bars, z0, dz in ((n_above, zc + rad + 3.0, 2.6),
                               (n_below, zc - rad - 3.0, -2.6)):
            for i in range(n_bars):
                c = 2.5 if i % 2 == 0 else t - 2.5    # alternate EF faces
                z = z0 + dz * (i // 2)                # stack rows away from pipe
                if d1_bar:
                    g.polylines.append([(c, u0, z), (c, u0 + r.length_in, z)])
                else:
                    g.polylines.append([(u0, c, z), (u0 + r.length_in, c, z)])
        groups.append(g)

    faces = box_faces(0, 0, 0, W, Dy, Htot)
    return Geometry3D(
        template="Junction Structure",
        title=f"JUNCTION STRUCTURE (D91)  {span:g}'x{length:g}'  HB={hb:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": Dy, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Registry + entry point
# ---------------------------------------------------------------------------
LAYOUT_REGISTRY = {
    "Box Culvert": _box_culvert_geometry,
    "Junction Structure": _junction_geometry,
}


class Unsupported3DTemplate(KeyError):
    """Raised when a template has no 3D layout yet."""


def build_geometry(template_name: str, bars, params_raw: dict) -> Geometry3D:
    """Barlist + raw inputs -> placed Geometry3D. Raises Unsupported3DTemplate."""
    fn = LAYOUT_REGISTRY.get(template_name)
    if fn is None:
        raise Unsupported3DTemplate(template_name)
    return fn(bars, params_raw)


# ---------------------------------------------------------------------------
# Verification helpers (no CAD needed)
# ---------------------------------------------------------------------------
def check_geometry(geo: Geometry3D, bars) -> list[str]:
    """Sanity checks: per-group placement count == engine qty; all vertices
    inside the outer envelope. Returns a list of problems (empty = pass)."""
    problems = []
    for g in geo.groups:
        if len(g.polylines) != g.qty:
            problems.append(
                f"{g.label}: placed {len(g.polylines)} != engine qty {g.qty}")
    placed = sum(len(g.polylines) for g in geo.groups)
    total = sum(r.qty for r in bars)
    if placed != total:
        problems.append(f"placed {placed} bars != engine total {total}")
    W, L, H = geo.dims["W"], geo.dims["L"], geo.dims["H"]
    tol = 0.01
    out = 0
    for g in geo.groups:
        for pl in g.polylines:
            for (x, y, z) in pl:
                if not (-tol <= x <= W + tol and -tol <= y <= L + tol
                        and -tol <= z <= H + tol):
                    out += 1
    if out:
        problems.append(f"{out} bar vertices outside the concrete envelope")
    return problems


def preview_png(geo: Geometry3D, path: str, solid: bool = False,
                max_solid_bars: int = 160) -> str:
    """Render the geometry to PNG. solid=True draws real tube meshes
    (slower; capped at max_solid_bars closest to the viewer)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection

    fig = plt.figure(figsize=(13, 8.5))
    ax = fig.add_subplot(111, projection="3d")
    ax.add_collection3d(Line3DCollection(
        [[a, b] for a, b in geo.concrete_edges], colors="#999", linewidths=0.9))

    budget = max_solid_bars
    for g in geo.groups:
        col = g.rgb
        if solid and budget > 0:
            take = g.polylines[:max(1, budget // max(1, len(geo.groups)))]
            budget -= len(take)
            quads = []
            for pl in take:
                verts, faces = tube_mesh(pl, g.dia / 2.0, sides=8)
                quads += [[verts[i] for i in f] for f in faces]
            ax.add_collection3d(Poly3DCollection(
                quads, facecolors=[col], edgecolors="none", alpha=0.95))
            rest = g.polylines[len(take):]
            if rest:
                ax.add_collection3d(Line3DCollection(
                    rest, colors=[col], linewidths=0.8 + g.dia))
        else:
            ax.add_collection3d(Line3DCollection(
                g.polylines, colors=[col], linewidths=0.8 + g.dia))

    W, L, H = geo.dims["W"], geo.dims["L"], geo.dims["H"]
    ax.set_xlim(0, W); ax.set_ylim(0, L); ax.set_zlim(0, H)
    ax.set_box_aspect((W, L, H))
    ax.view_init(elev=22, azim=-58)
    ax.set_title(geo.title)
    handles = [plt.Line2D([0], [0], color=g.rgb, lw=2,
                          label=f"{g.label}  {g.size}  x{len(g.polylines)}")
               for g in geo.groups]
    ax.legend(handles=handles, loc="upper left", fontsize=7.5, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
