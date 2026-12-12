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

from vistadetail.engine.bend_types import l_bar_legs, u_bar_legs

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


def dedup_path(path: Poly, eps: float = 1e-6) -> Poly:
    """Drop consecutive duplicate points (a zero-length segment breaks any sweep).
    Preserves a closed loop's final == first point."""
    if len(path) < 2:
        return list(path)
    out = [path[0]]
    for p in path[1:]:
        if math.dist(p, out[-1]) > eps:
            out.append(p)
    return out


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
    pts = dedup_path(path[:-1]) if closed else dedup_path(path)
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
    """Closed solid: outer box with ONE rectangular tunnel through it."""
    return box_tunnels_faces(W, L, Htot, [(xl, xr)], zb, zt)


def box_tunnels_faces(W, L, Htot, spans_x: list[tuple[float, float]],
                      zb, zt) -> list[Face]:
    """
    Closed solid: outer box W x L x Htot with one or more rectangular tunnels
    (each x in [xl,xr], shared z in [zb,zt]) running the full y length.
    All faces stay rectangles: 4 outer + 4 per tunnel + front/back frames.
    """
    spans = sorted(spans_x)
    faces = [
        _quad((0, 0, 0), (W, 0, 0), (W, L, 0), (0, L, 0)),              # bottom
        _quad((0, 0, Htot), (0, L, Htot), (W, L, Htot), (W, 0, Htot)),  # top
        _quad((0, 0, 0), (0, L, 0), (0, L, Htot), (0, 0, Htot)),        # left
        _quad((W, 0, 0), (W, 0, Htot), (W, L, Htot), (W, L, 0)),        # right
    ]
    for xl, xr in spans:
        faces += [
            _quad((xl, 0, zb), (xr, 0, zb), (xr, L, zb), (xl, L, zb)),      # floor
            _quad((xl, 0, zt), (xl, L, zt), (xr, L, zt), (xr, 0, zt)),      # ceiling
            _quad((xl, 0, zb), (xl, L, zb), (xl, L, zt), (xl, 0, zt)),      # t-left
            _quad((xr, 0, zb), (xr, 0, zt), (xr, L, zt), (xr, L, zb)),      # t-right
        ]
    # vertical strips between/beside the tunnels on the front + back faces
    strips = [(0.0, spans[0][0])]
    for (xl_a, xr_a), (xl_b, _xr_b) in zip(spans, spans[1:]):
        strips.append((xr_a, xl_b))
    strips.append((spans[-1][1], W))
    for y, flip in ((0.0, False), (L, True)):
        ring = [
            _quad((0, y, 0), (W, y, 0), (W, y, zb), (0, y, zb)),          # below
            _quad((0, y, zt), (W, y, zt), (W, y, Htot), (0, y, Htot)),    # above
        ]
        ring += [_quad((a, y, zb), (b, y, zb), (b, y, zt), (a, y, zt))
                 for a, b in strips if b - a > 0.01]
        if flip:
            ring = [list(reversed(f)) for f in ring]
        faces += ring
    return faces


def prism_faces(profile_xz: list[tuple[float, float]], y0: float,
                y1: float) -> list[Face]:
    """Closed solid: an (x,z) polygon profile extruded along y from y0 to y1."""
    near = [(x, y0, z) for x, z in profile_xz]
    far = [(x, y1, z) for x, z in profile_xz]
    faces: list[Face] = [list(reversed(near)), list(far)]
    n = len(profile_xz)
    for i in range(n):
        j = (i + 1) % n
        faces.append([near[i], near[j], far[j], far[i]])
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
    if n <= 0:
        return []
    if n == 1:
        return [(a + b) / 2.0]
    step = (b - a) / (n - 1)
    return [a + i * step for i in range(n)]


def _distribute(total: int, n: int) -> list[int]:
    """Split `total` into `n` bucket counts that sum EXACTLY to total (spread
    the remainder over the first buckets). Prevents integer-division rounding
    from silently dropping bars when a qty doesn't divide evenly."""
    if n <= 0:
        return []
    base, rem = divmod(total, n)
    return [base + (1 if i < rem else 0) for i in range(n)]


def _rect_loop_z(x0: float, y0: float, x1: float, y1: float, z: float) -> Poly:
    """Closed rectangular hoop in the horizontal plane at height z, seam at the
    MIDDLE of the bottom edge so the closure is a straight (continuous) joint --
    a swept-disk solid can't close a loop whose seam sits on a 90 degree corner."""
    mx = (x0 + x1) / 2.0
    return [(mx, y0, z), (x1, y0, z), (x1, y1, z),
            (x0, y1, z), (x0, y0, z), (mx, y0, z)]


def _rect_loop_x(x0: float, z0: float, x1: float, z1: float, y: float) -> Poly:
    """Closed rectangular hoop in the vertical x-z plane at depth y (seam at the
    middle of the bottom edge, same rationale as _rect_loop_z)."""
    mx = (x0 + x1) / 2.0
    return [(mx, y, z0), (x1, y, z0), (x1, y, z1),
            (x0, y, z1), (x0, y, z0), (mx, y, z0)]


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

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)

    # Recover true thicknesses from the bars so the concrete can't be sized
    # smaller than the steel (the D80 table's nearest-height fallback can give
    # different T's than the engine used). a-bar leg_b = S+2T2-6 (=> W-6);
    # e-bar length = T1+H+T3-6 (=> Htot-6). Slab split evenly (~0.5" off).
    _a = next((r for r in by_rule.get("rule_bc_a_bars", []) if r.leg_b_in), None)
    _e = next((r for r in by_rule.get("rule_bc_e_bars", []) if r.length_in), None)
    if _a:
        T2 = max(4.0, (_a.leg_b_in + 6.0 - S) / 2.0)
    if _e:
        T3 = T1 = max(4.0, (_e.length_in + 6.0 - H) / 2.0)
    W, Htot = S + 2 * T2, H + T1 + T3
    clr = 2.0
    xin_l, xin_r = T2, T2 + S
    zin_b, zin_t = T3, T3 + H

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
        tail, body, _ = u_bar_legs(r)
        z0, z1 = clr + 1.0, clr + 1.0 + body
        per_wall = max(1, r.qty // 2)
        for (bx, sgn) in ((clr, +1.0), (W - clr, -1.0)):
            leg = tail * sgn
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

    # WS1 wall spreaders: small U across a wall thickness, tying the two mats.
    # Span the actual wall faces so a spreader body wider than the recovered
    # wall (thin-wall/small-span boxes) can't poke outside the concrete.
    for r in by_rule.get("rule_bc_well_spreaders", []):
        g = BarGroup("WS-spreader", r.mark, r.size, 2, r.qty)
        tail = min(u_bar_legs(r)[0] or 6.0, 5.0)
        zc = zin_b + H / 2.0
        walls = [(clr, T2 - clr), (W - T2 + clr, W - clr)]      # per wall faces
        for (xa, xb), cnt in zip(walls, _distribute(r.qty, 2)):
            for y in _line(tail + 3, L - 3, cnt):
                g.polylines.append([
                    (xa, y - tail, zc), (xa, y, zc),
                    (xb, y, zc), (xb, y - tail, zc)])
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
    # Mats and wall horizontals reach us as ONE row at the longer bar — see
    # rule_junc_wall_horiz: "along the LENGTH on the span-facing walls, and
    # along the SPAN on the length-facing walls. Listed as one row using the
    # longer bar".  Drawing every bar of such a group at that one length sends
    # the cross-direction bars out through the far wall as soon as
    # Span != Length, so each run is fitted to the plan dimension it actually
    # runs along.  Both helpers are no-ops on a square box.
    def fit_x(start: float, run: float) -> float:
        return min(run, W - start - 3.0)

    def fit_y(start: float, run: float) -> float:
        return min(run, Dy - start - 3.0)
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
        u_tail, u_body, _ = u_bar_legs(r)
        leg_z = -(u_tail or 12.0) if top else (u_tail or 12.0)
        run = u_body if is_u else r.length_in
        label = f"A-{'top' if top else 'bot'}-{'U' if is_u else 'str'}"
        color = 1 if not is_u else 30
        g = BarGroup(label, r.mark, r.size, color, r.qty)
        nx, ny = split2(r.qty)
        # The engine emits one 'a' row at the span-direction body; the mat runs
        # both ways, so the cross-direction half is fitted to the length before
        # centring it.  No-op on a square box.
        run_x = min(run, W - 6.0)
        run_y = min(run, Dy - 6.0)
        x0, y0 = (W - run_x) / 2.0, (Dy - run_y) / 2.0
        off = 1.2 if is_u else 0.0          # keep the two mats visually apart
        for y in _line(t + 2, Dy - t - 2, nx):        # bars running x
            p = [(x0, y, z + off), (x0 + run_x, y, z + off)]
            if is_u:
                p = [(x0, y, z + off + leg_z)] + p + [(x0 + run_x, y, z + off + leg_z)]
            g.polylines.append(p)
        for x in _line(t + 2, W - t - 2, ny):         # bars running y
            p = [(x, y0, z - 0.7 + off), (x, y0 + run_y, z - 0.7 + off)]
            if is_u:
                p = [(x, y0, z - 0.7 + off + leg_z)] + p + \
                    [(x, y0 + run_y, z - 0.7 + off + leg_z)]
            g.polylines.append(p)
        groups.append(g)

    # e-bars: verticals at the interior wall faces, 4 walls
    for r in by_rule.get("rule_junc_e_bars", []):
        g = BarGroup("E-wall", r.mark, r.size, 4, r.qty)
        z0, z1 = 3.0, 3.0 + r.length_in
        ins = t - 2.5
        walls = [("y", ins), ("y", Dy - ins), ("x", ins), ("x", W - ins)]
        for (axis, c), cnt in zip(walls, _distribute(r.qty, 4)):
            for u in _line(t + 4, (W if axis == "y" else Dy) - t - 4, cnt):
                if axis == "y":
                    g.polylines.append([(u, c, z0), (u, c, z1)])
                else:
                    g.polylines.append([(c, u, z0), (c, u, z1)])
        groups.append(g)

    # b-bars: U verticals at the exterior faces, legs lapping into the slabs
    for r in by_rule.get("rule_junc_b_bars", []):
        g = BarGroup("B-wall-U", r.mark, r.size, 3, r.qty)
        leg, body, _ = u_bar_legs(r)
        z0, z1 = 3.0, 3.0 + body
        walls = [("y", 2.5, +1), ("y", Dy - 2.5, -1), ("x", 2.5, +1), ("x", W - 2.5, -1)]
        for (axis, c, sgn), cnt in zip(walls, _distribute(r.qty, 4)):
            for u in _line(t + 4, (W if axis == "y" else Dy) - t - 4, cnt):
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
            rx, ry = fit_x(u0, run), fit_y(u0, run)
            for y in _line(u0, Dy - t - 3, n1):
                g.polylines.append([(u0, y, 2.2), (u0 + rx, y, 2.2)])
            for x in _line(u0, W - t - 3, n2):
                g.polylines.append([(x, u0, bs - 2.2), (x, u0 + ry, bs - 2.2)])
        elif "inner" in note:
            g = BarGroup("SL-roof-in", r.mark, r.size, 92, r.qty)
            rx = fit_x(u0, run)
            for y in _line(u0, Dy - t - 3, r.qty):
                g.polylines.append([(u0, y, bs + HB + 2.2), (u0 + rx, y, bs + HB + 2.2)])
        else:
            g = BarGroup("SL-roof-out", r.mark, r.size, 210, r.qty)
            ry = fit_y(u0, run)
            for x in _line(u0, W - t - 3, r.qty):
                g.polylines.append([(x, u0, Htot - 2.2), (x, u0 + ry, Htot - 2.2)])
        groups.append(g)

    # wall horizontal longitudinals: 4 walls x 2 faces = 8 slots, z-stacked
    for r in by_rule.get("rule_junc_wall_horiz", []):
        g = BarGroup("WH-wall", r.mark, r.size, 8, r.qty)
        run = r.length_in
        u0 = t + 3.0
        walls = [("y", (2.5, t - 2.5)), ("y", (Dy - t + 2.5, Dy - 2.5)),
                 ("x", (2.5, t - 2.5)), ("x", (W - t + 2.5, W - 2.5))]
        slots = [(axis, c) for axis, cs in walls for c in cs]      # 8
        for (axis, c), cnt in zip(slots, _distribute(r.qty, 8)):
            for z in _line(bs + 6, bs + HB - 6, cnt):
                if axis == "y":
                    g.polylines.append([(u0, c, z), (u0 + fit_x(u0, run), c, z)])
                else:
                    g.polylines.append([(c, u0, z), (c, u0 + fit_y(u0, run), z)])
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
            run_x = min(r.length_in, W - 6.0)
            run_y = min(r.length_in, Dy - 6.0)
            x0, y0 = (W - run_x) / 2.0, (Dy - run_y) / 2.0
            for y in _line(Dy / 2 - 16, Dy / 2 + 16, n1):
                g.polylines.append([(x0, y, z), (x0 + run_x, y, z)])
            for x in _line(W / 2 - 16, W / 2 + 16, n2):
                g.polylines.append([(x, y0, z + 0.9), (x, y0 + run_y, z + 0.9)])
            groups.append(g)

    # extra a-bars above + below each pipe opening (in that opening's wall)
    pipe_rows = by_rule.get("rule_junc_main_pipe_bars", [])
    for r in pipe_rows:
        d1_bar = "d1" in (r.notes or "").lower()
        rad = r1 if d1_bar else r2
        g = BarGroup("PB-D1" if d1_bar else "PB-D2", r.mark, r.size,
                     30 if d1_bar else 2, r.qty)
        n_above, n_below = split2(r.qty)
        plan_dim = Dy if d1_bar else W
        run = min(r.length_in, plan_dim - 6.0)
        u0 = (plan_dim - run) / 2.0
        for n_bars, z0, dz in ((n_above, zc + rad + 3.0, 2.6),
                               (n_below, zc - rad - 3.0, -2.6)):
            for i in range(n_bars):
                c = 2.5 if i % 2 == 0 else t - 2.5    # alternate EF faces
                # stack rows away from the pipe, clamped inside the concrete
                # (a pipe larger than the box would otherwise push bars out)
                z = min(max(z0 + dz * (i // 2), 3.0), Htot - 3.0)
                if d1_bar:
                    g.polylines.append([(c, u0, z), (c, u0 + run, z)])
                else:
                    g.polylines.append([(u0, c, z), (u0 + run, c, z)])
        groups.append(g)

    # catch-all: any junction rule not explicitly placed above (e.g. a newly
    # added bar family) -> straight bars along the bottom slab so counts stay
    # exact and nothing escapes the concrete. Representative; gate + Dane verify.
    _JUNC_HANDLED = {
        "rule_junc_a_bars", "rule_junc_e_bars", "rule_junc_b_bars",
        "rule_junc_slab_longs", "rule_junc_wall_horiz", "rule_junc_hoops",
        "rule_junc_main_pipe_bars",
    }
    for k, rows in by_rule.items():
        if k in _JUNC_HANDLED:
            continue
        for j, r in enumerate(rows):
            g = BarGroup(f"X-{r.mark or k.replace('rule_junc_', '')}",
                         r.mark, r.size, 8, r.qty)
            run = min(r.length_in, W - 6)
            x0 = (W - run) / 2.0
            z = 3.0 + 0.8 * j
            for y in _line(t + 3, Dy - t - 3, r.qty):
                g.polylines.append([(x0, y, z), (x0 + run, y, z)])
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
# Template layout: STRAIGHT HEADWALL (D89A/B)
# ---------------------------------------------------------------------------
def _headwall_geometry(bars, params_raw) -> Geometry3D:
    from vistadetail.engine.rules.headwall_rules import _d89_by_height
    from vistadetail.engine.units import parse_ft_in

    def _len_in(raw_key, fallback):
        v = str(params_raw.get(raw_key, "") or "").strip()
        if not v:
            return fallback
        try:
            return float(v)
        except ValueError:
            ft = parse_ft_in(v)
            return ft * 12.0 if ft is not None else fallback

    L = float(params_raw["wall_width_ft"]) * 12.0
    H = float(params_raw["wall_height_ft"]) * 12.0
    case = params_raw.get("loading_case", "D89A")
    n_pipes = int(float(params_raw.get("pipe_qty", 0) or 0))
    dia = float(str(params_raw.get("pipe_dia_in", '24"')).replace('"', "") or 24)
    row = _d89_by_height(H, case)
    T, C = float(row["T"]), float(row["C"])
    W = _len_in("ftg_w", float(row["W"]))
    F = _len_in("ftg_thk", float(row["F"]))
    Htot = F + H
    wx0, wx1 = C, C + T                  # wall footprint across the footing
    # keep the pipe (and its D+6 hoop ring) fully inside the wall vertically
    pipe_r = dia / 2.0 + 3.0
    pipe_zc = min(max(F + dia / 2.0 + 2.0, F + pipe_r + 2), Htot - pipe_r - 2)
    # space the pipes so their hoop rings stay within the wall ends [0, L]
    pm = pipe_r + 2.0
    pipe_ys = _line(min(pm, L / 2), max(L - pm, L / 2), n_pipes) if n_pipes else []

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    groups: list[BarGroup] = []

    for r in by_rule.get("rule_hw_trans_footing", []):    # TF, bottom mat, run x
        g = BarGroup("TF-ftg", r.mark, r.size, 1, r.qty)
        for y in _line(3, L - 3, r.qty):
            g.polylines.append([(2.0, y, 2.5), (2.0 + r.length_in, y, 2.5)])
        groups.append(g)

    for r in by_rule.get("rule_hw_d_bars", []):           # D1, top mat, run x
        g = BarGroup("D1-ftg", r.mark, r.size, 6, r.qty)
        for y in _line(4, L - 4, r.qty):
            g.polylines.append([(2.0, y, F - 2.5), (2.0 + r.length_in, y, F - 2.5)])
        groups.append(g)

    for r in by_rule.get("rule_hw_long_invert", []):      # LI, run y, both mats
        g = BarGroup("LI-ftg", r.mark, r.size, 5, r.qty)
        n1 = r.qty // 2
        for x in _line(3, W - 3, n1):
            g.polylines.append([(x, 3.0, 3.5), (x, 3.0 + r.length_in, 3.5)])
        for x in _line(3, W - 3, r.qty - n1):
            g.polylines.append([(x, 3.0, F - 3.5), (x, 3.0 + r.length_in, F - 3.5)])
        groups.append(g)

    for r in by_rule.get("rule_hw_vert_wall", []):        # VW, hook at top
        g = BarGroup("VW-wall", r.mark, r.size, 4, r.qty)
        bx = wx0 + 2.5
        for y in _line(3, L - 3, r.qty):
            g.polylines.append([(bx, y, 2.5), (bx, y, Htot - 2.5),
                                (bx + min(7.0, T - 5.0), y, Htot - 2.5)])
        groups.append(g)

    for r in by_rule.get("rule_hw_c_bars", []):           # CB type-11 hairpin
        g = BarGroup("CB-wall", r.mark, r.size, 3, r.qty)
        bx = wx1 - 2.5                                    # body at back face
        body = min(r.leg_d_in or H, Htot - 6.0)
        zb = max(2.5, Htot - 3.0 - body)
        for y in _line(4, L - 4, r.qty):
            g.polylines.append([
                (bx - r.leg_b_in, y, zb + body), (bx, y, zb + body),
                (bx, y, zb), (bx - r.leg_c_in, y, zb)])
        groups.append(g)

    for r in by_rule.get("rule_hw_long_wall", []):        # LW, both wall faces
        g = BarGroup("LW-wall", r.mark, r.size, 30, r.qty)
        n1 = r.qty // 2
        for fx, cnt in ((wx0 + 2.0, n1), (wx1 - 2.0, r.qty - n1)):
            for z in _line(F + 5, Htot - 6, max(1, cnt)):
                g.polylines.append([(fx, 2.0, z), (fx, 2.0 + r.length_in, z)])
        groups.append(g)

    for r in by_rule.get("rule_hw_top_wall", []):         # TW, 3 across wall top
        g = BarGroup("TW-wall", r.mark, r.size, 2, r.qty)
        for x in _line(wx0 + 2.5, wx1 - 2.5, r.qty):
            g.polylines.append([(x, 2.0, Htot - 2.5), (x, 2.0 + r.length_in, Htot - 2.5)])
        groups.append(g)

    for r in by_rule.get("rule_hw_spreaders", []):        # WS across wall mats
        g = BarGroup("WS-wall", r.mark, r.size, 2, r.qty)
        zc = F + H * 0.55
        ta, body, tg = u_bar_legs(r)
        for y in _line(6, L - 6, r.qty):
            g.polylines.append([
                (wx0 + 2.5, y, zc - ta), (wx0 + 2.5, y, zc),
                (wx0 + 2.5 + body, y, zc),
                (wx0 + 2.5 + body, y, zc - tg)])
        groups.append(g)

    for r in by_rule.get("rule_hw_standees", []):         # ST type-27 in footing
        g = BarGroup("ST-ftg", r.mark, r.size, 40, r.qty)
        rise = max(1.0, r.leg_c_in)
        x0 = W * 0.5 - (2 * r.leg_b_in + r.leg_d_in) / 2.0
        for y in _line(9, L - 9, r.qty):
            x = x0
            p = [(x, y, 3.0), (x + r.leg_b_in, y, 3.0),
                 (x + r.leg_b_in, y, 3.0 + rise),
                 (x + r.leg_b_in + r.leg_d_in, y, 3.0 + rise),
                 (x + r.leg_b_in + r.leg_d_in, y, 3.0),
                 (x + 2 * r.leg_b_in + r.leg_d_in, y, 3.0)]
            g.polylines.append(p)
        groups.append(g)

    for r in by_rule.get("rule_hw_pipe_hoops", []):       # PH mk600, 2 per pipe
        g = BarGroup("PH-pipe", r.mark, r.size, 92, r.qty)
        rad = (dia + 6.0) / 2.0
        per_pipe = max(1, r.qty // max(1, n_pipes))
        for yc in pipe_ys:
            for bx in _line(wx0 + 2.5, wx1 - 2.5, per_pipe):
                g.polylines.append(_circle((bx, yc, pipe_zc),
                                           min(rad, (Htot - pipe_zc) - 3), "x"))
        groups.append(g)

    for r in by_rule.get("rule_hw_pipe_opening", []):     # PO, run x near pipes
        g = BarGroup("PO-pipe", r.mark, r.size, 210, r.qty)
        for i, y in enumerate(_line(6, L - 6, r.qty)):
            z = F - 4.5 - (i % 2)
            g.polylines.append([(2.0, y, z), (2.0 + r.length_in, y, z)])
        groups.append(g)

    faces = box_faces(0, 0, 0, W, L, F) + \
        box_faces(wx0, 0, F, wx1, L, Htot)
    return Geometry3D(
        template="Straight Headwall",
        title=(f"STRAIGHT HEADWALL ({case})  L={L/12:g}'  H={H/12:g}'"
               + (f"  {n_pipes}x{dia:g}\" pipe" if n_pipes else "")),
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": L, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Template layout: DOUBLE BOX CULVERT (D81)
# ---------------------------------------------------------------------------
def _double_box_geometry(bars, params_raw) -> Geometry3D:
    from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE

    span = int(float(params_raw["span_ft"]))
    height = float(params_raw["height_ft"])
    length = float(params_raw.get("barrel_length_ft", 20.0))
    cover = int(float(params_raw.get("max_earth_cover_ft", 10)))
    ck = 20 if cover > 10 else 10
    row = _D81_TABLE.get((span, int(height), ck))
    S, H, L = span * 12.0, height * 12.0, length * 12.0
    if row:
        T1, T2, T3 = row["T1"], row["T2"], row["T3"]
    else:
        T1, T2, T3 = 9.5, 8.5, 8.5

    # Recover the true wall/slab thicknesses from the bars themselves — a table
    # lookup here can diverge from the thicknesses the engine actually used at
    # non-tabulated (span, height) combos, which would size the concrete smaller
    # than the bars and push them outside. a-bar leg_b = 2S+3T2-6 (=> W-6);
    # e-bar length = T1+H+T3-6 (=> Htot-6). Split the slab evenly (~0.5" off the
    # real invert/roof split, well within cover).
    a_rows = [r for r in bars if r.source_rule == "rule_dbc_a_bars" and r.leg_b_in]
    e_rows = [r for r in bars if r.source_rule == "rule_dbc_e_bars" and r.length_in]
    if a_rows:
        T2 = max(4.0, (a_rows[0].leg_b_in + 6.0 - 2 * S) / 3.0)
    if e_rows:
        Htot = e_rows[0].length_in + 6.0
        T3 = T1 = max(4.0, (Htot - H) / 2.0)
    W = 2 * S + 3 * T2
    Htot = H + T1 + T3
    clr = 2.0
    cells = [(T2, T2 + S), (2 * T2 + S, 2 * T2 + 2 * S)]
    cw0, cw1 = T2 + S, 2 * T2 + S               # center wall
    zin_b, zin_t = T3, T3 + H

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    groups: list[BarGroup] = []

    for r in by_rule.get("rule_dbc_a_bars", []):          # DA1/DA2 full-unit
        roof = "roof" in (r.notes or "").lower()
        z = (zin_t + clr) if roof else (zin_b - clr)
        hook = -(r.leg_a_in or 7.0) if roof else (r.leg_a_in or 7.0)
        g = BarGroup("DA-roof" if roof else "DA-inv", r.mark, r.size, 1, r.qty)
        for y in _line(3, L - 3, r.qty):
            g.polylines.append([
                (3.0, y, z + hook), (3.0, y, z),
                (3.0 + r.leg_b_in, y, z), (3.0 + r.leg_b_in, y, z + hook)])
        groups.append(g)

    for r in by_rule.get("rule_dbc_b_bars", []):          # DB1 outer / DB2 center
        center = "center" in (r.notes or "").lower()
        g = BarGroup("DB-center" if center else "DB-outer", r.mark, r.size,
                     30 if center else 3, r.qty)
        tail, body, _ = u_bar_legs(r)
        z0, z1 = clr + 1.0, clr + 1.0 + body
        per = max(1, r.qty // 2)
        walls = ([(cw0 + clr, +1.0), (cw1 - clr, -1.0)] if center
                 else [(clr, +1.0), (W - clr, -1.0)])
        for (bx, sgn) in walls:
            leg = tail * sgn
            for y in _line(3, L - 3, per):
                g.polylines.append([(bx + leg, y, z1), (bx, y, z1),
                                    (bx, y, z0), (bx + leg, y, z0)])
        groups.append(g)

    for r in by_rule.get("rule_dbc_e_bars", []):          # DE1, 6 faces
        g = BarGroup("DE-wall", r.mark, r.size, 4, r.qty)
        per = max(1, r.qty // 6)
        faces_x = [T2 - 1.5, cw0 + 1.5, cw1 - 1.5, W - T2 + 1.5, 1.8, W - 1.8]
        for fx in faces_x:
            for y in _line(3, L - 3, per):
                g.polylines.append([(fx, y, 3.0), (fx, y, 3.0 + r.length_in)])
        groups.append(g)

    for r in by_rule.get("rule_dbc_f_bars", []):          # DF1, 4 groups
        g = BarGroup("DF-slab", r.mark, r.size, 5, r.qty)
        per = max(1, r.qty // 4)
        for k, (xl, _xr) in enumerate(cells):
            x0 = 3.0 if k == 0 else cw0 + 3.0
            for z in (2.5, Htot - 2.5):
                for y in _line(3, L - 3, per):
                    g.polylines.append([(x0, y, z), (x0 + r.length_in, y, z)])
        groups.append(g)

    for r in by_rule.get("rule_dbc_h_bars", []):          # DH1, 6 faces
        g = BarGroup("DH-long", r.mark, r.size, 8, r.qty)
        per = max(1, r.qty // 6)
        faces_x = [1.5, T2 - 1.5, cw0 + 1.5, cw1 - 1.5, W - T2 + 1.5, W - 1.5]
        for fx in faces_x:
            for z in _line(zin_b, zin_t, per):
                g.polylines.append([(fx, 3.0, z), (fx, 3.0 + r.length_in, z)])
        groups.append(g)

    for r in by_rule.get("rule_dbc_i_bars", []):          # DI1 roof / DI2 invert
        roof = "roof" in (r.notes or "").lower()
        g = BarGroup("DI-roof" if roof else "DI-inv", r.mark, r.size,
                     30 if roof else 6, r.qty)
        z = (Htot - clr - 2.0) if roof else (clr + 1.0)
        per = max(1, r.qty // 2)
        for (xl, xr) in cells:
            for x in _line(xl + 3, xr - 3, per):
                g.polylines.append([(x, 3.0, z), (x, 3.0 + r.length_in, z)])
        groups.append(g)

    faces = box_tunnels_faces(W, L, Htot, cells, zin_b, zin_t)
    return Geometry3D(
        template="Double Box Culvert",
        title=f"DOUBLE BOX CULVERT (D81)  2 @ {span}'x{height:g}'  L={length:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": L, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Template layout: WINGWALL A/B/C (D84/D85, stem = RW Type 1 B3-1)
# ---------------------------------------------------------------------------
def _wingwall_de_geometry(bars, params_raw) -> Geometry3D:
    """Representative layout for Wingwall Types D & E (D85) — NOT the battered
    B3-1 stem of A/B/C. Type D is a plain rectangular wall; Type E is a
    step-cut sloped wall. Both are straight bars + hoops on a wall, so we place
    every mark on a wall envelope by orientation (from its notes), sizing the
    envelope to contain the longest bar. Representative, gate + Dane verify.
    """
    wtype = str(params_raw.get("wingwall_type", "D"))
    H = float(params_raw["wall_height_ft"]) * 12.0
    L = float(params_raw["wall_length_ft"]) * 12.0
    Tw = 18.0                                        # nominal wall thickness
    F = 18.0                                         # nominal footing depth
    max_len = max((r.length_in for r in bars), default=H)
    Htot = max(H + F, max_len + 6.0)
    clr = 2.5
    xf0, xf1 = clr, Tw - clr                         # two wall faces

    groups: list[BarGroup] = []

    def centered(length, lo, hi):
        length = min(length, hi - lo)
        s = (lo + hi - length) / 2.0
        return max(lo, s), min(hi, s + length)

    for i, r in enumerate(bars):
        note = (r.notes or "").lower()
        color = _PALETTE[i % len(_PALETTE)]
        label = (r.mark or f"E{i}") if r.mark else \
            ("hoop" if r.shape == "Rect" else
             "vert" if "vert" in note else
             "horz" if "horiz" in note or "horz" in note else f"bar{i}")
        g = BarGroup(f"WW{wtype}-{label}", r.mark, r.size, color, r.qty)

        if r.shape == "Rect":                        # vertical stirrup ring (x-z)
            a = min(r.leg_a_in or 9.0, Htot - 6.0)   # tall dim
            b = min(r.leg_b_in or Tw, Tw - 1.0)      # thickness dim
            z0, z1 = centered(a, clr, Htot - clr)
            for y in _line(6, L - 6, r.qty):
                g.polylines.append(_rect_loop_x(clr, z0, clr + b, z1, y))
            groups.append(g)
            continue

        if r.shape == "L":                           # base L: up-leg + foot
            up, foot = l_bar_legs(r)
            va = min(up or 36.0, Htot - clr - 3.0)
            fb = min(foot or 12.0, L / 2.0)
            for y in _line(6, L - 6, r.qty):
                g.polylines.append([(xf1, y, clr + va), (xf1, y, clr),
                                    (xf1 - fb, y, clr)])
            groups.append(g)
            continue

        vertical = "vert" in note or "slope" in note or "'l' bars" in note \
            or "n' bars" in note or " l " in note
        both = "both face" in note
        top = "top of wall" in note or "top zone" in note
        base = "base of wall" in note or "'k'" in note or "cutoff" in note

        if vertical:                                 # run up z, arrayed along y
            faces = (xf0, xf1) if both else (xf1,)
            per = max(1, r.qty // len(faces))
            z0, z1 = centered(r.length_in, clr + (0 if base else 3), Htot - clr)
            leftover = r.qty
            for fi, fx in enumerate(faces):
                cnt = per if fi < len(faces) - 1 else leftover
                leftover -= cnt
                for y in _line(4, L - 4, cnt):
                    g.polylines.append([(fx, y, z0), (fx, y, z1)])
        else:                                        # horizontal: run along y
            faces = (xf0, xf1) if both else (xf0,)
            per = max(1, r.qty // len(faces))
            y0, y1 = centered(r.length_in, 3, L - 3)
            z = (Htot - clr - 1.5 if top else clr + 1.5 if base
                 else None)
            leftover = r.qty
            for fi, fx in enumerate(faces):
                cnt = per if fi < len(faces) - 1 else leftover
                leftover -= cnt
                zs = ([z] * cnt if z is not None
                      else _line(F + 4, Htot - 4, cnt))
                for zz in zs:
                    g.polylines.append([(fx, y0, zz), (fx, y1, zz)])
        groups.append(g)

    faces = box_faces(0, 0, 0, Tw, L, F) + box_faces(0, 0, F, Tw, L, Htot)
    return Geometry3D(
        template="Box Culvert Wingwall",
        title=f"WINGWALL TYPE {wtype} (D85)  H={H/12:g}'  L={L/12:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": Tw, "L": L, "H": Htot},
    )


def _wingwall_geometry(bars, params_raw) -> Geometry3D:
    # Types D & E are a different structure (plain / step-cut wall, not the
    # battered B3-1 stem) — route them to their own representative layout.
    if str(params_raw.get("wingwall_type", "A")).upper() in ("D", "E"):
        return _wingwall_de_geometry(bars, params_raw)

    from vistadetail.engine.rules.wingwall_rules import _batter_ratio, _case_for
    from vistadetail.engine.wingwall_tables import lookup_case_row

    H = float(params_raw["wall_height_ft"]) * 12.0
    L = float(params_raw["wall_length_ft"]) * 12.0

    class _P:                                   # duck-typed shim for _case_for
        pass
    p = _P()
    for k, v in params_raw.items():
        setattr(p, k, v)
    p.wall_height_ft = H / 12.0
    try:
        case = _case_for(p)
    except Exception:
        case = int(float(params_raw.get("load_case", 1) or 1))
    row = lookup_case_row(case, H / 12.0)
    W = float(row["W"])
    C_toe = float(row["C"])
    B_heel = float(row["B"])
    F = float(row["F"])
    T_top = float(row["T"])
    slope = _batter_ratio(row["batter"])
    T_base = T_top + slope * H
    wx0 = C_toe                                  # stem front face (vertical)
    Htot = F + H

    def back_x(z):
        """Battered back face x at height z above the footing top."""
        return wx0 + T_base - slope * max(0.0, z - F)

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    groups: list[BarGroup] = []

    for r in by_rule.get("rule_ww_abc_footing_transverse", []):
        note = (r.notes or "").lower()
        if "toe" in note:
            label, color, z, x0 = "WF-toe", 6, F - 2.5, 2.5
        elif "bottom" in note:
            label, color, z, x0 = "WF-heel-bot", 5, 2.5, W - 2.5 - r.length_in
        else:
            label, color, z, x0 = "D-heel-top", 1, F - 2.5, W - 2.5 - r.length_in
        g = BarGroup(label, r.mark, r.size, color, r.qty)
        for y in _line(3, L - 3, r.qty):
            g.polylines.append([(x0, y, z), (x0 + r.length_in, y, z)])
        groups.append(g)

    for r in by_rule.get("rule_ww_abc_verticals", []):
        if r.bend_type == "13":                  # back-face battered c-bar
            g = BarGroup("WV-c-back", r.mark, r.size, 3, r.qty)
            leg_b = r.leg_b_in or H
            foot = r.leg_c_in or 15.0
            zb = 3.0
            rise = min(leg_b, Htot - 6.0)
            x_b = back_x(F) - 2.5                # back face at footing top, less cover
            x_t = back_x(zb + rise) - 2.5        # follows the batter to the top
            for y in _line(4, L - 4, r.qty):
                g.polylines.append([
                    (x_b - foot, y, zb), (x_b, y, zb), (x_t, y, zb + rise)])
            groups.append(g)
        else:                                    # front-face straight verticals
            g = BarGroup("WV-front", r.mark, r.size, 4, r.qty)
            bx = wx0 + 2.5
            for y in _line(3, L - 3, r.qty):
                g.polylines.append([(bx, y, 2.5),
                                    (bx, y, min(2.5 + r.length_in, Htot - 2.5))])
            groups.append(g)

    for r in by_rule.get("rule_ww_abc_footing_long", []):
        g = BarGroup("WL-ftg", r.mark, r.size, 30, r.qty)
        n1 = r.qty // 2
        for x in _line(3, W - 3, n1):
            g.polylines.append([(x, 3.0, 3.5), (x, 3.0 + r.length_in, 3.5)])
        for x in _line(3, W - 3, r.qty - n1):
            g.polylines.append([(x, 3.0, F - 3.5), (x, 3.0 + r.length_in, F - 3.5)])
        groups.append(g)

    for r in by_rule.get("rule_ww_abc_distribution", []):
        g = BarGroup("WD-stem", r.mark, r.size, 8, r.qty)
        n1 = r.qty // 2
        for z, cnt, front in ((0, n1, True), (1, r.qty - n1, False)):
            for zz in _line(F + 6, Htot - 6, max(1, cnt)):
                fx = (wx0 + 2.0) if front else (back_x(zz) - 2.0)
                g.polylines.append([(fx, 3.0, zz), (fx, 3.0 + r.length_in, zz)])
        groups.append(g)

    for r in by_rule.get("rule_ww_abc_standees", []):     # type 27 in footing
        g = BarGroup("WS-standee", r.mark, r.size, 40, r.qty)
        rise = max(1.0, r.leg_c_in)
        span_x = 2 * r.leg_b_in + r.leg_d_in
        x0 = min(W - span_x - 3, wx0 + T_base + 6)
        for y in _line(9, L - 9, r.qty):
            g.polylines.append([
                (x0, y, 3.0), (x0 + r.leg_b_in, y, 3.0),
                (x0 + r.leg_b_in, y, 3.0 + rise),
                (x0 + r.leg_b_in + r.leg_d_in, y, 3.0 + rise),
                (x0 + r.leg_b_in + r.leg_d_in, y, 3.0),
                (x0 + span_x, y, 3.0)])
        groups.append(g)

    spreaders = by_rule.get("rule_ww_abc_spreaders", [])
    for i, r in enumerate(sorted(spreaders, key=lambda b: -(b.leg_b_in or 0))):
        g = BarGroup(f"WSp-{r.mark or i}", r.mark, r.size, [2, 92, 210][i % 3], r.qty)
        ta, gap, tg = u_bar_legs(r)
        zc = None                                # solve: back_x(z)-wx0-5 == gap
        if slope > 1e-9:
            zc = F + (T_base - 5.0 - gap) / slope
        if zc is None or not (F + 4 <= zc <= Htot - 4):
            zc = F + H * (0.25 + 0.25 * (i % 3))
        for y in _line(6, L - 6, r.qty):
            g.polylines.append([
                (wx0 + 2.5, y, zc - ta), (wx0 + 2.5, y, zc),
                (wx0 + 2.5 + gap, y, zc),
                (wx0 + 2.5 + gap, y, zc - tg)])
        groups.append(g)

    for r in by_rule.get("rule_ww_abc_support_stirrups", []):   # T9 pins
        heel = "heel" in (r.notes or "").lower()
        g = BarGroup("WSS-heel" if heel else "WSS-toe", r.mark, r.size, 141, r.qty)
        x = (W - B_heel / 2.0) if heel else (C_toe / 2.0)
        for y in _line(6, L - 6, r.qty):
            g.polylines.append([(x - (r.leg_a_in or 5.0), y, 3.0), (x, y, 3.0),
                                (x, y, 3.0 + (r.leg_b_in or F - 6)),
                                (x + (r.leg_g_in or 5.0), y, 3.0 + (r.leg_b_in or F - 6))])
        groups.append(g)

    profile = [(wx0, F), (wx0 + T_base, F), (wx0 + T_top, Htot), (wx0, Htot)]
    faces = box_faces(0, 0, 0, W, L, F) + prism_faces(profile, 0, L)
    return Geometry3D(
        template="Box Culvert Wingwall",
        title=(f"WINGWALL TYPE {params_raw.get('wingwall_type', 'A')} "
               f"(D84/B3-1 case {case})  H={H/12:g}'  L={L/12:g}'"),
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": L, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Template layout: G2 INLET + G2 EXPANDED INLET (D72B/D72C)
# Hollow catch basin: box X x Y (Y fixed 3'-0" interior unless overridden;
# expanded = deeper body). Richer cage than the plain G-types: U horizontals in
# top/below height zones, L verticals, top-slab AB U-bars, outside right-angle
# corner bars, and S6/T14 closed hoops.
# ---------------------------------------------------------------------------
def _g2_inlet_geometry(bars, params_raw, template="G2 Inlet",
                       has_floor=True) -> Geometry3D:
    X = float(params_raw["x_dim_ft"]) * 12.0
    T = max(9.0, float(params_raw.get("wall_thick_in", 9) or 9))
    H = float(params_raw["wall_height_ft"]) * 12.0
    if params_raw.get("y_dim_ft"):
        Y = float(params_raw["y_dim_ft"]) * 12.0
    else:
        Y = 36.0 + 2 * T                            # fixed 3'-0" interior (D72B)
    yexp = params_raw.get("y_expanded_ft")
    if yexp and float(yexp) > 0:
        Y = max(Y, float(yexp) * 12.0)              # expanded body depth
    clr = 2.0
    xin0, xin1, yin0, yin1 = T, X - T, T, Y - T

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)

    def bucket(suffix):
        return [r for k, rows in by_rule.items() if k.endswith(suffix) for r in rows]

    groups: list[BarGroup] = []

    # bottom mat (2 directions)
    for r in bucket("_bottom_mat"):
        y_dir = (r.notes or "").lower().startswith("y")
        g = BarGroup("BM-Y" if y_dir else "BM-X", r.mark, r.size,
                     6 if y_dir else 30, r.qty)
        z = 2.5 if y_dir else 3.4
        if y_dir:                                    # spans Y, array along X
            for x in _line(3, X - 3, r.qty):
                g.polylines.append([(x, 3.0, z), (x, 3.0 + r.length_in, z)])
        else:                                        # spans X, array along Y
            for y in _line(3, Y - 3, r.qty):
                g.polylines.append([(3.0, y, z), (3.0 + r.length_in, y, z)])
        groups.append(g)

    # horizontal U wall bars, top vs below height zone, X vs Y direction
    for r in bucket("_horizontals"):
        note = (r.notes or "").lower()
        top = "top" in note
        x_dir = note.startswith("x") or "x horz" in note
        g = BarGroup(f"H-{'X' if x_dir else 'Y'}-{'top' if top else 'bel'}",
                     r.mark, r.size, 1 if top else 92, r.qty)
        # height zones as fractions of H, clamped so short inlets don't push
        # the "below" course below the floor (H can be as little as 24")
        if top:
            zlo, zhi = max(clr + 3, H * 0.55), H - 4
        else:
            zlo, zhi = clr + 3, max(clr + 4, H * 0.5)
        zlo, zhi = min(zlo, zhi), max(zlo, zhi)
        leg = u_bar_legs(r)[0] or 12.0
        # distribute the qty across the 2 wall faces exactly (no rounding drop,
        # and no phantom course when qty is 0 on a very short inlet)
        faces = ((yin0 - clr, +1.0), (yin1 + clr, -1.0)) if x_dir else \
                ((xin0 - clr, +1.0), (xin1 + clr, -1.0))
        for (c, sgn), cnt in zip(faces, _distribute(r.qty, 2)):
            for z in _line(zlo, zhi, cnt):
                if x_dir:                            # side walls, span X
                    g.polylines.append([
                        (3.0, c + sgn * leg, z), (3.0, c, z),
                        (X - 3.0, c, z), (X - 3.0, c + sgn * leg, z)])
                else:                                # end walls, span Y
                    g.polylines.append([
                        (c + sgn * leg, 3.0, z), (c, 3.0, z),
                        (c, Y - 3.0, z), (c + sgn * leg, Y - 3.0, z)])
        groups.append(g)

    # vertical L bars around the wall perimeter (grate-side = a 2nd inner row)
    for r in bucket("_verticals"):
        grate = "grate" in (r.notes or "").lower()
        g = BarGroup("V-grate" if grate else "V-wall", r.mark, r.size,
                     4 if grate else 3, r.qty)
        long_leg, short_leg = l_bar_legs(r)
        body = min(long_leg or H, H - 4.0)
        tail = short_leg or 12
        off = clr + (3.0 if grate else 0.0)
        faces = [("y", yin0 - off, +1), ("y", yin1 + off, -1),
                 ("x", xin0 - off, +1), ("x", xin1 + off, -1)]
        per = max(1, r.qty // 4)
        placed = 0
        for axis, c, sgn in faces:
            take = per if placed + per <= r.qty else r.qty - placed
            span = (X if axis == "y" else Y)
            for u in _line(4, span - 4, take):
                base = (u, c) if axis == "y" else (c, u)
                z1 = 3.0 + body
                # slab tail turns INWARD: end wall (axis x) in x, side wall in y
                tip = (base[0] + sgn * tail, base[1]) if axis == "x" \
                    else (base[0], base[1] + sgn * tail)
                g.polylines.append([(base[0], base[1], 3.0),
                                    (base[0], base[1], z1),
                                    (tip[0], tip[1], z1)])
            placed += take
        while placed < r.qty:                        # remainder on wall 1
            u = 4 + (placed * 5) % max(1, int(X - 8))
            g.polylines.append([(u, yin0 - off, 3.0), (u, yin0 - off, 3.0 + body),
                                (u, yin0 - off + tail, 3.0 + body)])
            placed += 1
        groups.append(g)

    # top-slab AB U-bars (grate frame steel); "notched" = expanded end
    for r in bucket("_ab_bars"):
        notch = "notch" in (r.notes or "").lower()
        g = BarGroup("AB-notch" if notch else "AB-slab", r.mark, r.size,
                     5 if notch else 210, r.qty)
        z = H - 2.5
        u_tail, u_body, _ = u_bar_legs(r)
        tail = min(u_tail or 8.0, H - 4.0)
        y0 = 3.0
        db = min(u_body or (Y - 6), Y - y0 - 3.0)     # clamp span to depth
        for x in _line(3, X - 3, r.qty):
            g.polylines.append([(x, y0, z - tail), (x, y0, z),
                                (x, y0 + db, z),
                                (x, y0 + db, z - tail)])
        groups.append(g)

    # outside right-angle corner bars, stacked up the vertical outside corners
    for r in bucket("_right_angle"):
        g = BarGroup("RA-corner", r.mark, r.size, 40, r.qty)
        # clamp the legs to the wall they run along so a long return leg (which
        # scales with wall length on wide inlets) can't overrun the far face
        la = min(r.leg_a_in or 28.0, X - 3.0)
        lb = min(r.leg_b_in or 42.0, Y - 3.0)
        corners = [((0.0, 0.0), (+1, +1)), ((X, 0.0), (-1, +1)),
                   ((0.0, Y), (+1, -1)), ((X, Y), (-1, -1))]
        per = max(1, r.qty // 4)
        placed = 0
        for (cx, cy), (sx, sy) in corners:
            take = per if placed + per <= r.qty else r.qty - placed
            for z in _line(clr + 6, H - 6, take):
                g.polylines.append([(cx + sx * la, cy + 1.5 * sy, z),
                                    (cx + sx * 1.5, cy + 1.5 * sy, z),
                                    (cx + sx * 1.5, cy + sy * lb, z)])
            placed += take
        while placed < r.qty:
            z = clr + 6 + (placed * 5) % max(1, int(H - 12))
            g.polylines.append([(la, 1.5, z), (1.5, 1.5, z), (1.5, lb, z)])
            placed += 1
        groups.append(g)

    # S6 / T14 closed hoops near grate level (approx as a rectangle loop)
    for r in bucket("_hoops"):
        notch = "notch" in (r.notes or "").lower() or r.shape == "T14"
        g = BarGroup("HP-notch" if notch else "HP-hoop", r.mark, r.size,
                     210 if notch else 92, r.qty)
        if r.shape == "T14":
            # T14 chart letters: E = full bottom (depth), C = top span (width)
            depth = min(r.leg_e_in or (Y - 8), Y - 6)
            wide = min(r.leg_c_in or 28.0, X - 6)
        else:
            depth = min(r.leg_d_in or r.leg_b_in or (Y - 8), Y - 6)
            wide = min(r.leg_b_in or 28.0, X - 6)
        y0 = (Y - depth) / 2.0
        z = H - 5.0
        for x in _line(3, max(4, X - 3 - wide), r.qty):
            g.polylines.append(_rect_loop_z(x, y0, x + wide, y0 + depth, z))
        groups.append(g)

    # Top (lid) sections have no floor slab; regular inlets do.
    ft = T if has_floor else 0.0
    faces = box_faces(0, 0, ft, X, T, H) \
        + box_faces(0, Y - T, ft, X, Y, H) \
        + box_faces(0, T, ft, T, Y - T, H) \
        + box_faces(X - T, T, ft, X, Y - T, H)
    if has_floor:
        faces = box_faces(0, 0, 0, X, Y, ft) + faces
    return Geometry3D(
        template=template,
        title=f"{template.upper()}  {X/12:g}'x{Y/12:g}' plan  H={H/12:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": X, "L": Y, "H": H},
    )


# ---------------------------------------------------------------------------
# Template layout: RETAINING WALL TYPE 1 (B3-1A/B/C)
#
# Standalone cantilever wall: battered stem on a spread footing, optional
# shear key under the footing. Axes: x across the footing (toe at x=0, heel
# at x=W), y along the wall, z up. The stem front face is vertical at x=C;
# the back face batters at `slope` from T_base at the footing to T_top.
#
# The c / short-c / b splice tiers ride the BATTERED back face, so they are
# placed as sloped lines following it (their real placement) rather than
# plumb verticals. Table row (W/C/B/F/T/batter/h1/h2/h3) comes from the same
# cell-verified B3-1 tables the engine uses — no parallel constants.
# ---------------------------------------------------------------------------
def _ret_wall_geometry(bars, params_raw) -> Geometry3D:
    from vistadetail.engine.rules.wingwall_rules import _batter_ratio
    from vistadetail.engine.wingwall_tables import lookup_case_row

    h_ft = float(params_raw["design_h_ft"])
    H = h_ft * 12.0
    L = float(params_raw["wall_length_ft"]) * 12.0
    case = int(str(params_raw.get("wall_case", "case_1")).split("_")[-1] or 1)
    row = lookup_case_row(case, h_ft)
    W, C, B, F = (float(row[k]) for k in ("W", "C", "B", "F"))
    T_top = float(row["T"])
    slope = _batter_ratio(row["batter"])
    T_base = T_top + slope * H
    has_key = str(params_raw.get("shear_key", "no")).lower().startswith("y")
    key_d, key_w = (15.0, 12.0) if has_key else (0.0, 0.0)
    zf = key_d + F                                  # top of footing
    Htot = zf + H

    def back(z):
        """Concrete back face x at height z (battered above the footing)."""
        return C + T_base - slope * max(0.0, z - zf)

    def note(r):
        return (r.notes or "").lower()

    groups: list[BarGroup] = []
    placed: set[int] = set()

    def along_back(r, label, color, z0, z1):
        """Sloped bars riding the battered back face, arrayed along the wall."""
        g = BarGroup(label, r.mark, r.size, color, r.qty)
        z1 = min(max(z1, z0 + 6.0), Htot - 2.0)
        for y in _line(3.0, L - 3.0, r.qty):
            g.polylines.append([(back(z0) - 2.5, y, z0),
                                (back(z1) - 2.5, y, z1)])
        groups.append(g)
        placed.add(id(r))

    # -- stem verticals: the splice tiers + front-face bars ------------------
    h1 = row.get("h1")
    h2 = row.get("h2")
    lap = 24.0
    for r in bars:
        if r.source_rule != "rule_ct_rw_stem_vert":
            continue
        n = note(r)
        if "front-face" in n:
            g = BarGroup("FF-vert", r.mark, r.size, 3, r.qty)
            x = C + 2.5
            z1 = min(3.0 + r.length_in - 7.0, Htot - 2.0)
            for y in _line(3.0, L - 3.0, r.qty):
                g.polylines.append([(x, y, 3.0), (x, y, z1)])
            groups.append(g)
            placed.add(id(r))
        elif "short-c" in n:
            along_back(r, "SC-vert", 30, zf, zf + float(h1 or H * 0.75))
        elif "c-bars" in n:
            along_back(r, "C-vert", 1, zf, zf + min(float(h2 or H), H))
        elif "b splice" in n:
            zb = zf + max(0.0, min(float(h2 or 0.0), H) - lap)
            along_back(r, "B-splice", 5, zb, zb + r.length_in)
        elif "a splice" in n or " a bar" in n:
            zb = zf + max(0.0, min(float(row.get("h3") or 0.0), H) - lap)
            along_back(r, "A-splice", 6, zb, zb + r.length_in)

    # -- everything else keys on rule + note ---------------------------------
    for r in bars:
        if id(r) in placed:
            continue
        n = note(r)
        rule = r.source_rule or ""
        if rule == "rule_ct_rw_stem_horiz":
            top_zone = "zone 1" in n
            g = BarGroup("HZ1" if top_zone else "HZ2", r.mark, r.size,
                         4 if top_zone else 92, r.qty)
            zlo, zhi = (zf + H / 2.0, Htot - 3.0) if top_zone \
                else (zf + 3.0, zf + H / 2.0)
            span = min(r.length_in, L - 6.0)
            y0 = (L - span) / 2.0
            for z, face in zip(_line(zlo, zhi, r.qty),
                               [0, 1] * (r.qty // 2 + 1)):
                x = C + 3.5 if face == 0 else back(z) - 3.5
                g.polylines.append([(x, y0, z), (x, y0 + span, z)])
            groups.append(g)
        elif rule == "rule_ct_rw_dowels":
            zb = max(3.0, key_d + 3.0)
            along_back(r, "DWL", 2, zb, zb + min(r.length_in, H))
        elif rule == "rule_ct_rw_e_bars":
            g = BarGroup("E-bar", r.mark, r.size, 210, r.qty)
            x = C + 2.2
            hook = min(r.leg_g_in or 9.0, T_top - 3.0)
            for y in _line(4.0, L - 4.0, r.qty):
                z1 = min(zf - 3.0 + (r.leg_a_in or H), Htot - 2.5)
                g.polylines.append([(x, y, zf - 3.0), (x, y, z1),
                                    (x + hook, y, z1)])
            groups.append(g)
        elif rule == "rule_ct_rw_shear_key":
            g = BarGroup("KEY", r.mark, r.size, 40, r.qty)
            x0 = W / 3.0
            for y in _line(3.0, L - 3.0, r.qty):
                g.polylines.append([(x0 + 2.0, y, key_d + F / 2.0),
                                    (x0 + 2.0, y, 2.0),
                                    (x0 + key_w - 2.0, y, 2.0),
                                    (x0 + key_w - 2.0, y, key_d + F / 2.0)])
            groups.append(g)
        elif rule == "rule_ct_rw_toe_heel":
            if "bottom mat" in n:
                g = BarGroup("FTG-bot", r.mark, r.size, 30, r.qty)
                span = min(r.length_in, W - 6.0)
                for y in _line(3.0, L - 3.0, r.qty):
                    g.polylines.append([(3.0, y, key_d + 3.0),
                                        (3.0 + span, y, key_d + 3.0)])
            elif "toe top" in n:
                g = BarGroup("TOE-top", r.mark, r.size, 141, r.qty)
                span = min(r.length_in, W - 6.0)
                for y in _line(3.0, L - 3.0, r.qty):
                    g.polylines.append([(3.0, y, zf - 3.0),
                                        (3.0 + span, y, zf - 3.0)])
            elif "d-bar" in n or "heel top" in n:
                g = BarGroup("HEEL-d", r.mark, r.size, 6, r.qty)
                span = min(r.length_in, W - 6.0)
                x1 = W - 3.0
                for y in _line(3.0, L - 3.0, r.qty):
                    g.polylines.append([(x1 - span, y, zf - 3.8),
                                        (x1, y, zf - 3.8)])
            elif "tot 4 at stem" in n:
                g = BarGroup("FTG-stem-long", r.mark, r.size, 5, r.qty)
                span = min(r.length_in, L - 6.0)
                y0 = (L - span) / 2.0
                for x in _line(C + 2.0, min(C + T_base, W) - 2.0, r.qty):
                    g.polylines.append([(x, y0, zf - 4.5),
                                        (x, y0 + span, zf - 4.5)])
            else:                                   # longitudinals, both mats
                g = BarGroup("FTG-long", r.mark, r.size, 8, r.qty)
                span = min(r.length_in, L - 6.0)
                y0 = (L - span) / 2.0
                for x, m in zip(_line(4.0, W - 4.0, r.qty),
                                [0, 1] * (r.qty // 2 + 1)):
                    z = key_d + 3.9 if m == 0 else zf - 4.4
                    g.polylines.append([(x, y0, z), (x, y0 + span, z)])
            groups.append(g)
            placed.add(id(r))
        else:                                       # catch-all: never drop
            g = BarGroup("MISC", r.mark, r.size, 8, r.qty)
            span = min(r.length_in, L - 6.0)
            for z in _line(zf + 4.0, Htot - 4.0, r.qty):
                g.polylines.append([(C + 4.0, 3.0, z),
                                    (C + 4.0, 3.0 + span, z)])
            groups.append(g)
        placed.add(id(r))

    faces = box_faces(0, 0, key_d, W, L, zf)        # footing
    faces += prism_faces([(C, zf), (C, Htot),
                          (C + T_top, Htot), (C + T_base, zf)], 0.0, L)
    if has_key:
        faces += box_faces(W / 3.0, 0, 0, W / 3.0 + key_w, L, key_d)
    return Geometry3D(
        template="Retaining Wall Type 1",
        title=f"RETAINING WALL TYPE 1  case {case}  H={h_ft:g}'  L={L/12:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": L, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Template layout: BOX INLETS -- OS (D72A), GO/GDO (D72E), GT1-GT4 (D72D)
#
# One helper for the whole family. They are all a rectangular box on a floor
# slab and share a bar vocabulary, so only the dimensions differ:
#
#   *_bottom_mat   straight, both directions, lying in the floor slab
#   *_verticals    L-bars all around the walls, 1'-0" foot in the slab
#   *_horizontals  U-bars in both wall pairs, 1'-0" corner returns
#                  (OS/GO/GDO split them into a top-2'-0" band and the
#                   courses below it; the GT units run one spacing)
#   *_curb         GT only: curb verticals + longitudinals in the curb that
#                  sits along one long side, above the box
#
# GT1-3 / GO / GDO / OS reproduce Dane's barlists exactly at nominal, so the
# quantities are trustworthy; the PLACEMENT here is representative, not
# detailing-exact (bars sit on cover lines, not on his exact chair layout),
# and the modeled curb height is nominal. Same standing caveat as the rest of
# LAYOUT_REGISTRY -- pending a Dane pass.
# ---------------------------------------------------------------------------
_CURB_H = 8.0        # modeled curb height above the box top (nominal)


def _boxy_inlet_geometry(bars, params_raw, template) -> Geometry3D:
    """Place a rectangular box inlet (see the family note above).

    Plan dimensions come FROM THE BARS, not a parallel constants table: every
    rule in this family cuts wall steel at `interior + 2T - 6"` (3" clear each
    end), so the outside face is exactly bar + 6". Deriving it keeps the
    concrete from disagreeing with the steel when a rule changes -- the same
    lesson the box culvert envelope taught (2026-07-09).
    """
    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule or "", []).append(r)

    def bucket(*suffixes):
        return [r for k, rows in by_rule.items()
                if k.endswith(suffixes) for r in rows]

    def note(r):
        return (r.notes or "").lower()

    mat = bucket("_bottom_mat")
    wall = bucket("_verticals", "_horizontals", "_wall_bars")
    curb_rows = bucket("_curb")
    # OL/GOL emit the whole box from one rule (*_box_bars) and the channel
    # extension from another (*_ext_bars); split the box rows by shape+note.
    boxr = bucket("_box_bars")
    ext_rows = bucket("_ext_bars")
    mat = mat + [r for r in boxr if r.shape == "Str" and "bottom mat" in note(r)]
    wall = wall + [r for r in boxr if r.shape in ("L", "U")]
    verts = [r for r in wall if r.shape == "L"]
    horz = [r for r in wall if r.shape == "U"]

    # -- dimensions ---------------------------------------------------------
    def first(rows, key, attr):
        return next((getattr(r, attr) for r in rows if key in note(r)), None)

    w_len = first(mat, "spans width", "length_in") \
        or first(horz, "width wall", "leg_b_in")
    l_len = first(mat, "spans length", "length_in") \
        or first(horz, "length wall", "leg_b_in")
    if not w_len or not l_len:
        raise ValueError(
            f"{template}: cannot derive plan dimensions from the barlist")

    X, Y = float(w_len) + 6.0, float(l_len) + 6.0
    T = float(params_raw.get("wall_thick_in") or 6.0)
    T = max(4.0, min(T, min(X, Y) / 3.0))
    # The OS cage does not equal the called-out H: D72A Section A-A puts the
    # top of box 4" above H over a 10" minimum slab, so it runs H + 14".
    # `box_height_ft` is an optional override (thicker slab); OL/GOL still
    # carry it as a real input.  See os_inlet_rules for the chain.
    bh = params_raw.get("box_height_ft")
    if bh:
        H = float(bh) * 12.0
    else:
        H = float(params_raw["y_dim_ft"]) * 12.0
        if template == "OS Inlet":
            H += 14.0
    H = max(H, 24.0)
    curb_h = _CURB_H if curb_rows else 0.0

    clr = 2.0
    fx = max(T / 2.0, T - clr)          # bar line inside a wall
    zsl = min(3.0, T * 0.5)             # bars lying in the floor slab
    ztop = H + curb_h - 2.0
    placed: set[int] = set()
    groups: list[BarGroup] = []

    # -- bottom mat ---------------------------------------------------------
    for r in mat:
        y_dir = "spans length" in note(r)          # bar runs along y
        g = BarGroup("BM-Y" if y_dir else "BM-X", r.mark, r.size,
                     6 if y_dir else 30, r.qty)
        z = zsl + (0.9 if y_dir else 0.0)
        span = min(r.length_in, (Y if y_dir else X) - 6.0)
        if y_dir:
            for x in _line(3.0, X - 3.0, r.qty):
                g.polylines.append([(x, 3.0, z), (x, 3.0 + span, z)])
        else:
            for y in _line(3.0, Y - 3.0, r.qty):
                g.polylines.append([(3.0, y, z), (3.0 + span, y, z)])
        groups.append(g)
        placed.add(id(r))

    # -- vertical L-bars, split evenly over the four walls -------------------
    for r in verts:
        g = BarGroup("V-wall", r.mark, r.size, 3, r.qty)
        long_leg, short_leg = l_bar_legs(r)
        body = min(long_leg or H, H - 2.0 - zsl)
        foot = min(short_leg or 12.0, min(X, Y) / 2.0 - fx)
        # (wall normal axis, offset on that axis, direction the foot turns)
        faces = [("y", fx, +1.0), ("y", Y - fx, -1.0),
                 ("x", fx, +1.0), ("x", X - fx, -1.0)]
        for (axis, c, sgn), cnt in zip(faces, _distribute(r.qty, 4)):
            span = X if axis == "y" else Y
            for u in _line(4.0, span - 4.0, cnt):
                base = (u, c) if axis == "y" else (c, u)
                tip = (u, c + sgn * foot) if axis == "y" \
                    else (c + sgn * foot, u)
                g.polylines.append([(tip[0], tip[1], zsl),
                                    (base[0], base[1], zsl),
                                    (base[0], base[1], zsl + body)])
        groups.append(g)
        placed.add(id(r))

    # -- horizontal U-bars, both wall pairs, top / below bands --------------
    for r in horz:
        n = note(r)
        x_dir = "width wall" in n                  # bar spans the width
        top = "top" in n and "below" not in n
        below = "below" in n
        g = BarGroup(f"H-{'W' if x_dir else 'L'}"
                     f"{'-top' if top else '-bel' if below else ''}",
                     r.mark, r.size,
                     (1 if top else 92) if x_dir else (5 if top else 4), r.qty)
        leg = min(u_bar_legs(r)[0] or 12.0, 18.0)
        if top:
            zlo, zhi = max(zsl + 4.0, H - 21.0), H - 4.0
        elif below:
            zlo, zhi = zsl + 4.0, max(zsl + 5.0, H - 24.0)
        else:
            zlo, zhi = zsl + 4.0, H - 4.0
        zlo, zhi = min(zlo, zhi), max(zlo, zhi)
        faces = ((fx, +1.0), (Y - fx, -1.0)) if x_dir \
            else ((fx, +1.0), (X - fx, -1.0))
        for (c, sgn), cnt in zip(faces, _distribute(r.qty, 2)):
            for z in _line(zlo, zhi, cnt):
                if x_dir:                          # runs along x, returns in y
                    g.polylines.append([
                        (3.0, c + sgn * leg, z), (3.0, c, z),
                        (X - 3.0, c, z), (X - 3.0, c + sgn * leg, z)])
                else:                              # runs along y, returns in x
                    g.polylines.append([
                        (c + sgn * leg, 3.0, z), (c, 3.0, z),
                        (c, Y - 3.0, z), (c + sgn * leg, Y - 3.0, z)])
        groups.append(g)
        placed.add(id(r))

    # -- curb along the x=0 side (the gutter face) --------------------------
    xc = T / 2.0
    for r in curb_rows:
        longitudinal = r.shape == "Str"
        g = BarGroup("CURB-long" if longitudinal else "CURB-vert",
                     r.mark, r.size, 210 if longitudinal else 2, r.qty)
        if longitudinal:
            span = min(r.length_in, Y - 6.0)
            for z in _line(H + 2.0, max(H + 2.0, ztop), r.qty):
                g.polylines.append([(xc, 3.0, z), (xc, 3.0 + span, z)])
        else:
            long_leg, short_leg = l_bar_legs(r)
            body = min(long_leg or 24.0, ztop - zsl)
            kick = min(short_leg or 6.0, T)
            for y in _line(4.0, Y - 4.0, r.qty):
                g.polylines.append([(xc, y, ztop - body), (xc, y, ztop),
                                    (xc + kick, y, ztop)])
        groups.append(g)
        placed.add(id(r))

    # -- OL/GOL channel extension off the +y end of the box ------------------
    # A covered rectangular conduit at the TOP of the structure: floor slab,
    # two walls, top slab flush with the box top. Its bars lap 15" back into
    # the box (Note 5), so their y starts inside Y.
    Lext = float(params_raw.get("ext_length_ft") or 0.0) * 12.0 \
        if ext_rows else 0.0
    if ext_rows:
        depth = float(params_raw.get("ext_depth_in") or 24.0)
        # channel interior width from the U-bar floor leg (bar + cover rule)
        wi = next((u_bar_legs(r)[1] for r in ext_rows
                   if r.shape == "U" and u_bar_legs(r)[1]), 30.0)
        wc = min(wi + 2.0 * T, X)                   # outer width, centered
        xc0, xc1 = (X - wc) / 2.0, (X + wc) / 2.0
        zfl = H - depth - T                         # top of channel floor slab
        yl0 = Y - 15.0                              # Note 5 lap start
        for r in ext_rows:
            n = note(r)
            if r.shape == "U":                       # channel cross-section
                g = BarGroup("EXT-U", r.mark, r.size, 30, r.qty)
                leg = min(u_bar_legs(r)[0] or depth, H - 4.0 - (zfl + T + 2.0))
                zf = zfl + T + 2.0
                for y in _line(Y + 3.0, Y + Lext - 3.0, r.qty):
                    g.polylines.append([
                        (xc0 + fx, y, zf + leg), (xc0 + fx, y, zf),
                        (xc1 - fx, y, zf), (xc1 - fx, y, zf + leg)])
            elif r.shape == "L":                     # wall horiz w/ box foot
                g = BarGroup("EXT-horz", r.mark, r.size, 40, r.qty)
                long_leg, short_leg = l_bar_legs(r)
                run = min(long_leg or Lext, Y + Lext - 3.0 - yl0)
                foot = min(short_leg or 12.0, X / 2.0)
                for (xw, sgn), cnt in zip(((xc0 + fx, +1.0), (xc1 - fx, -1.0)),
                                          _distribute(r.qty, 2)):
                    for z in _line(zfl + T + 3.0, H - 3.0, cnt):
                        g.polylines.append([
                            (xw + sgn * foot, yl0, z), (xw, yl0, z),
                            (xw, yl0 + run, z)])
            elif "spans extension width" in n:       # top slab, across
                g = BarGroup("EXT-slab-w", r.mark, r.size, 2, r.qty)
                span = min(r.length_in, wc - 4.0)
                x0 = (X - span) / 2.0
                for y in _line(Y + 3.0, Y + Lext - 3.0, r.qty):
                    g.polylines.append([(x0, y, H - 2.0),
                                        (x0 + span, y, H - 2.0)])
            elif "top slab" in n:                    # top slab, running bars
                g = BarGroup("EXT-slab-l", r.mark, r.size, 6, r.qty)
                run = min(r.length_in, Y + Lext - 3.0 - yl0)
                for x in _line(xc0 + 3.0, xc1 - 3.0, r.qty):
                    g.polylines.append([(x, yl0, H - 3.0),
                                        (x, yl0 + run, H - 3.0)])
            else:                                    # wall longitudinals
                g = BarGroup("EXT-long", r.mark, r.size, 92, r.qty)
                run = min(r.length_in, Y + Lext - 3.0 - yl0)
                for (xw, cnt) in zip((xc0 + fx, xc1 - fx),
                                     _distribute(r.qty, 2)):
                    for z in _line(zfl + T + 4.0, H - 5.0, cnt):
                        g.polylines.append([(xw, yl0, z), (xw, yl0 + run, z)])
            groups.append(g)
            placed.add(id(r))

    # -- catch-all: never silently drop a row the buckets above didn't claim
    for r in bars:
        if id(r) in placed:
            continue
        g = BarGroup("MISC", r.mark, r.size, 8, r.qty)
        span = min(r.length_in, Y - 6.0)
        for z in _line(zsl + 6.0, max(zsl + 6.0, H - 6.0), r.qty):
            g.polylines.append([(fx, 3.0, z), (fx, 3.0 + span, z)])
        groups.append(g)

    faces = (box_faces(0, 0, 0, X, Y, T)                    # floor slab
             + box_faces(0, 0, T, X, T, H)                  # wall y-
             + box_faces(0, Y - T, T, X, Y, H)              # wall y+
             + box_faces(0, T, T, T, Y - T, H)              # wall x-
             + box_faces(X - T, T, T, X, Y - T, H))         # wall x+
    if curb_h:
        faces += box_faces(0, 0, H, T, Y, H + curb_h)
    if Lext:
        depth = float(params_raw.get("ext_depth_in") or 24.0)
        wi = next((u_bar_legs(r)[1] for r in ext_rows
                   if r.shape == "U" and u_bar_legs(r)[1]), 30.0)
        wc = min(wi + 2.0 * T, X)
        xc0, xc1 = (X - wc) / 2.0, (X + wc) / 2.0
        zfl = H - depth - T
        faces += (box_faces(xc0, Y, zfl, xc1, Y + Lext, zfl + T)   # floor
                  + box_faces(xc0, Y, zfl + T, xc0 + T, Y + Lext, H - 6.0)
                  + box_faces(xc1 - T, Y, zfl + T, xc1, Y + Lext, H - 6.0)
                  + box_faces(xc0, Y, H - 6.0, xc1, Y + Lext, H))  # lid
    return Geometry3D(
        template=template,
        title=f"{template.upper()}  {X/12:g}'x{(Y+Lext)/12:g}' plan  H={H/12:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": X, "L": Y + Lext, "H": H + curb_h},
    )


# ---------------------------------------------------------------------------
# Template layout: L HEADWALL (D89A/B, L-shaped in plan)
# Main wall along +y (length L1) + a perpendicular return wall along +x
# (length L2) sharing a corner, on an L-shaped footing. Degenerates to the
# straight headwall when l2_ft = 0.
# ---------------------------------------------------------------------------
def _l_headwall_geometry(bars, params_raw) -> Geometry3D:
    from vistadetail.engine.rules.headwall_rules import _d89_by_height

    L1 = float(params_raw["wall_width_ft"]) * 12.0
    L2 = float(params_raw.get("l2_ft", 0) or 0) * 12.0
    H = float(params_raw["wall_height_ft"]) * 12.0
    case = params_raw.get("loading_case", "D89A")
    row = _d89_by_height(H, case)
    T, C = float(row["T"]), float(row["C"])
    W, F = float(row["W"]), float(row["F"])
    Htot = F + H
    xc = C + T / 2.0                      # main-wall centerline (x)
    yc = C + T / 2.0                      # return-wall centerline (y)
    ret = L2 > 6.0
    clr = 2.0

    by_rule: dict[str, list] = {}
    for r in bars:
        by_rule.setdefault(r.source_rule, []).append(r)
    groups: list[BarGroup] = []

    def split(qty):                       # main / return share by wall length
        if not ret:
            return qty, 0
        m = max(1, round(qty * L1 / (L1 + L2)))
        return m, qty - m

    # footing transverse mats (across the main footing width, run x)
    for r in by_rule.get("rule_lhw_tf_bars", []):
        g = BarGroup("TF-ftg", r.mark, r.size, 1, r.qty)
        for y in _line(3, L1 - 3, r.qty):
            g.polylines.append([(2.0, y, 2.5), (2.0 + r.length_in, y, 2.5)])
        groups.append(g)
    for r in by_rule.get("rule_lhw_d_bars", []):
        g = BarGroup("D-ftg", r.mark, r.size, 6, r.qty)
        for y in _line(4, L1 - 4, r.qty):
            g.polylines.append([(2.0, y, F - 2.5), (2.0 + r.length_in, y, F - 2.5)])
        groups.append(g)

    # footing longitudinal: L-bar (turns the corner) or straight when l2=0
    for r in by_rule.get("rule_lhw_long_invert", []):
        g = BarGroup("LI-ftg", r.mark, r.size, 5, r.qty)
        from vistadetail.engine.bend_types import l_legs_as_written
        # the rule's main and return legs, whatever the bend-type labelling
        a = l_legs_as_written(r)[0] if r.shape == "L" else r.length_in   # main-leg (y)
        b = l_legs_as_written(r)[1] if r.shape == "L" else 0.0            # return-leg (x)
        n1 = r.qty // 2
        for zi, cnt in ((3.5, n1), (F - 3.5, r.qty - n1)):
            for fx in _line(3, W - 3, max(1, cnt)):
                if b:
                    g.polylines.append([(min(fx + b, W - 2), yc, zi),
                                        (fx, yc, zi), (fx, min(yc + a, L1 - 2), zi)])
                else:
                    g.polylines.append([(fx, 3.0, zi), (fx, 3.0 + a, zi)])
        groups.append(g)

    # front-face verticals (both walls)
    for r in by_rule.get("rule_lhw_vw_bars", []):
        g = BarGroup("VW-front", r.mark, r.size, 4, r.qty)
        z1 = min(2.5 + r.length_in, Htot - 2.5)
        nm, nr = split(r.qty)
        for y in _line(3, L1 - 3, nm):
            g.polylines.append([(C + 1.5, y, 2.5), (C + 1.5, y, z1),
                                (C + 1.5 + min(6.0, T - 4), y, z1)])
        for x in _line(3, L2 - 3, nr) if nr else []:
            g.polylines.append([(x, C + 1.5, 2.5), (x, C + 1.5, z1),
                                (x, C + 1.5 + min(6.0, T - 4), z1)])
        groups.append(g)

    # back-face C-bar hairpins (type 11, both walls)
    for r in by_rule.get("rule_lhw_cb_bars", []):
        g = BarGroup("CB-back", r.mark, r.size, 3, r.qty)
        body = min(r.leg_d_in or H, Htot - 6.0)
        zb = max(2.5, Htot - 3.0 - body)
        bx = C + T - 2.0
        nm, nr = split(r.qty)
        for y in _line(4, L1 - 4, nm):
            g.polylines.append([(bx - r.leg_b_in, y, zb + body), (bx, y, zb + body),
                                (bx, y, zb), (bx - r.leg_c_in, y, zb)])
        by = C + T - 2.0
        for x in _line(4, L2 - 4, nr) if nr else []:
            g.polylines.append([(x, by - r.leg_b_in, zb + body), (x, by, zb + body),
                                (x, by, zb), (x, by - r.leg_c_in, zb)])
        groups.append(g)

    # wall horizontals + top-of-wall bars: split into L1-face / L2-face runs
    for src, label_base, color, ztop in (
            ("rule_lhw_lw_bars", "LW", 30, None),
            ("rule_lhw_tw_bars", "TW", 2, Htot - 2.5)):
        for r in by_rule.get(src, []):
            l2face = "l2" in (r.notes or "").lower()
            g = BarGroup(f"{label_base}-{'L2' if l2face else 'L1'}",
                         r.mark, r.size, color, r.qty)
            zlist = [ztop] * r.qty if ztop is not None \
                else _line(F + 5, Htot - 6, r.qty)
            run = r.length_in
            for z in zlist:
                if l2face:                  # return wall, bars run in x
                    g.polylines.append([(3.0, yc, z), (3.0 + run, yc, z)])
                else:                       # main wall, bars run in y
                    g.polylines.append([(xc, 3.0, z), (xc, 3.0 + run, z)])
            groups.append(g)

    # spreaders (both walls) and standees (footing)
    for r in by_rule.get("rule_lhw_ws_bars", []):
        g = BarGroup("WS-wall", r.mark, r.size, 92, r.qty)
        zw = F + H * 0.55
        nm, nr = split(r.qty)
        ta, body, tg = u_bar_legs(r)
        for y in _line(6, L1 - 6, nm):
            g.polylines.append([(C + 1.5, y, zw - ta), (C + 1.5, y, zw),
                                (C + 1.5 + body, y, zw),
                                (C + 1.5 + body, y, zw - tg)])
        for x in _line(6, L2 - 6, nr) if nr else []:
            g.polylines.append([(x, C + 1.5, zw - ta), (x, C + 1.5, zw),
                                (x, C + 1.5 + body, zw),
                                (x, C + 1.5 + body, zw - tg)])
        groups.append(g)
    for r in by_rule.get("rule_lhw_st_bars", []):
        g = BarGroup("ST-ftg", r.mark, r.size, 40, r.qty)
        rise = max(1.0, r.leg_c_in)
        x0 = W * 0.5 - (2 * r.leg_b_in + r.leg_d_in) / 2.0
        for y in _line(9, L1 - 9, r.qty):
            g.polylines.append([
                (x0, y, 3.0), (x0 + r.leg_b_in, y, 3.0),
                (x0 + r.leg_b_in, y, 3.0 + rise),
                (x0 + r.leg_b_in + r.leg_d_in, y, 3.0 + rise),
                (x0 + r.leg_b_in + r.leg_d_in, y, 3.0),
                (x0 + 2 * r.leg_b_in + r.leg_d_in, y, 3.0)])
        groups.append(g)

    # corner bars (L-shaped) wrapping the inside corner, stacked in z
    for r in by_rule.get("rule_lhw_corners", []):
        tow = "top-of-wall" in (r.notes or "").lower() or "tow" in (r.notes or "").lower()
        g = BarGroup("COR-tow" if tow else "COR-horiz", r.mark, r.size,
                     210 if tow else 141, r.qty)
        la, lb = l_bar_legs(r)
        la, lb = la or 27.0, lb or 27.0
        zs = [Htot - 2.5] * r.qty if tow else _line(F + 5, Htot - 6, r.qty)
        for z in zs:
            g.polylines.append([(xc, min(3.0 + la, L1 - 2), z), (xc, yc, z),
                                (min(xc + lb, L2 - 2), yc, z)])
        groups.append(g)

    # catch-all: pipe-case bars (hoops, opening, addl verts/horiz, diags) and any
    # rule not placed above -> straight bars in the main footing slab so counts
    # stay exact and nothing escapes. Representative; gate + Dane verify.
    _LHW_HANDLED = {
        "rule_lhw_tf_bars", "rule_lhw_d_bars", "rule_lhw_long_invert",
        "rule_lhw_vw_bars", "rule_lhw_cb_bars", "rule_lhw_lw_bars",
        "rule_lhw_tw_bars", "rule_lhw_ws_bars", "rule_lhw_st_bars",
        "rule_lhw_corners",
    }
    for k, rows in by_rule.items():
        if k in _LHW_HANDLED:
            continue
        for j, r in enumerate(rows):
            g = BarGroup(f"X-{r.mark or k.split('_')[-1]}", r.mark, r.size, 8, r.qty)
            run = min(r.length_in, W - 6)
            x0 = (W - run) / 2.0
            z = 3.0 + 0.8 * (j % 4)
            for y in _line(3, L1 - 3, r.qty):
                g.polylines.append([(x0, y, z), (x0 + run, y, z)])
            groups.append(g)

    faces = box_faces(0, 0, 0, W, L1, F) + box_faces(C, 0, F, C + T, L1, Htot)
    if ret:
        faces += box_faces(0, 0, 0, L2, W, F) + box_faces(0, C, F, L2, C + T, Htot)
    return Geometry3D(
        template="L Headwall",
        title=(f"L HEADWALL ({case})  L1={L1/12:g}'"
               + (f" L2={L2/12:g}'" if ret else "") + f"  H={H/12:g}'"),
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": max(W, L2), "L": L1, "H": Htot},
    )


# ---------------------------------------------------------------------------
# Template layout: FLAT SLABS / PADS / FOOTINGS (shared mat helper)
# A rectangular slab X(length) x Y(width) x T(thick): straight bar mats (long
# bars span X at bottom/top cover, short bars span Y), plus optional vertical
# dowel grids. Bar roles come from source_rule/notes/mark, per the standard-
# plan-cited rules (flat_slab, slab_on_grade, equipment/switchboard pad, fuel
# foundation, spread footing).
# ---------------------------------------------------------------------------
# per template: (length_field_ft, width_field_ft, thick_field_in|None, cover_in)
_SLAB_DIMS = {
    "Flat Slab":       ("slab_length_ft", "slab_width_ft", None, 3.0),
    "Slab on Grade":   ("slab_length_ft", "slab_width_ft", "slab_thickness_in", 1.5),
}


def _bent_legs(r):
    """Engine bend dims for a hooked mat bar: (main B, [start leg A, end leg G]).
    None when the bar is not bent or its legs are unresolved (main only)."""
    shape = r.shape or ""
    if shape == "U":
        first, main, last = u_bar_legs(r)
    elif shape == "L":
        if str(r.bend_type or "").strip() == "17":
            main, first = l_bar_legs(r)     # type 17: C the main run, B the turned leg
        else:
            first, main = r.leg_a_in, r.leg_b_in
        last = None
    else:
        return None
    if not main or not first:
        return None
    if "edge" in (r.source_rule or "").lower():
        return None     # edge returns turn horizontally round a corner; drawn as runs only (see run/B below)
    legs = [first] + ([last] if last else [])
    return main, legs


def _hook_drop(bars, T, cover):
    """How far below the slab the engine's turned-down legs reach (0 if none).
    The legs hang into a thickened edge / turned-down footing the box does not draw."""
    drop = 0.0
    for r in bars:
        bl = _bent_legs(r)
        if bl is None or "bottom mat" in (r.notes or "").lower():
            continue
        db = SIZE_DIA.get(r.size, 0.5)
        drop = max(drop, max(bl[1]) - (T - cover - db / 2.0))
    return max(0.0, drop)


def _place_mat_bars(groups, bars, X, Y, T, cover, ci=0, z0=0.0):
    """Place slab mat + dowel bars into `groups` on an X*Y*T slab whose bottom is
    at z0. Returns the max z reached (dowels project above the slab).
    ci = starting color index."""
    max_z = z0 + T
    for r in bars:
        rule = (r.source_rule or "").lower()
        note = (r.notes or "").lower()
        mark = (r.mark or "").upper()
        color = _PALETTE[(ci + len(groups)) % len(_PALETTE)]
        db = r.dia if hasattr(r, "dia") else SIZE_DIA.get(r.size, 0.5)

        if "dowel" in rule or mark in ("D1", "DW1"):        # vertical grid
            g = BarGroup("dowels", r.mark, r.size, 141, r.qty)
            cols = max(1, round(math.sqrt(max(1, r.qty) * X / max(1.0, Y))))
            rows = math.ceil(r.qty / cols)
            xs = _line(cover + 3, X - cover - 3, cols)
            ys = _line(cover + 3, Y - cover - 3, rows)
            placed = 0
            for yy in ys:
                for xx in xs:
                    if placed >= r.qty:
                        break
                    z1 = z0 + cover + r.length_in
                    g.polylines.append([(xx, yy, z0 + cover), (xx, yy, z1)])
                    max_z = max(max_z, z1)
                    placed += 1
            groups.append(g)
            continue

        top = "top" in rule or "top" in note
        z = z0 + ((T - cover - db / 2) if top else (cover + db / 2))
        # long bars span X (length); short/transverse span Y (width)
        short = "short" in rule or "transverse" in rule or mark in (
            "S2", "G2", "P2", "F2", "F4", "A2", "B2", "BT1", "H3")
        lbl = ("top-" if top else "bot-") + ("short" if short else "long")
        g = BarGroup(lbl, r.mark, r.size, color, r.qty)
        # A bent mat bar (U/L) carries its CUT length in length_in; the in-plane run
        # is the engine's main segment B and its legs are the engine's A / G. The
        # renderer does no bend arithmetic of its own.
        bent = _bent_legs(r)
        run = r.length_in
        if (r.shape or "") in ("U", "L") and getattr(r, "leg_b_in", None):
            run = r.leg_b_in
        z_top = z0 + T - cover - db / 2
        z_bot = z0 + cover + db / 2
        span = X if short else Y
        for i, c in enumerate(_line(cover + 2, span - cover - 2, r.qty)):
            if bent is None:
                pts = [(0.0, z), (run, z)]                  # (along-bar, z); unresolved legs: main only
            else:
                # T&B rows: first half = top mat (legs down), second half = bottom
                # mat (legs up). A single / top mat turns down; a bottom mat turns up.
                is_bottom = "bottom mat" in note or ("t&b" in note and i >= r.qty / 2)
                zz, sgn = (z_bot, 1.0) if is_bottom else (z_top, -1.0)
                legs = bent[1]
                pts = [(0.0, zz + sgn * legs[0]), (0.0, zz), (run, zz)]
                if len(legs) == 2:
                    pts.append((run, zz + sgn * legs[1]))
            if short:                                       # run Y, array along X
                g.polylines.append([(c, cover + u, h) for (u, h) in pts])
            else:                                           # run X, array along Y
                g.polylines.append([(cover + u, c, h) for (u, h) in pts])
        groups.append(g)
    return max_z


def _slab_pad_geometry(bars, params_raw, template) -> Geometry3D:
    lf, wf, tf, cover = _SLAB_DIMS[template]
    X = float(params_raw[lf]) * 12.0
    Y = float(params_raw[wf]) * 12.0
    T = float(params_raw[tf]) if tf and params_raw.get(tf) else 12.0
    groups: list[BarGroup] = []
    z0 = _hook_drop(bars, T, cover)          # 0 unless engine hook legs hang below the slab
    max_z = _place_mat_bars(groups, bars, X, Y, T, cover, z0=z0)
    faces = box_faces(0, 0, z0, X, Y, z0 + T)
    title = f"{template.upper()}  {X/12:g}'x{Y/12:g}'  {T:g}\" thick"
    if z0:
        title += f"  (hooked legs turn down {z0:.1f}\" below slab)"
    return Geometry3D(
        template=template,
        title=title,
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": X, "L": Y, "H": max(z0 + T, max_z)},   # dowels project above slab
    )


def _dual_slab_geometry(bars, params_raw) -> Geometry3D:
    """Two independent slabs (A, B) side by side along X, separated by a gap."""
    aL = float(params_raw["slab_a_length_ft"]) * 12.0
    aW = float(params_raw["slab_a_width_ft"]) * 12.0
    bL = float(params_raw["slab_b_length_ft"]) * 12.0
    bW = float(params_raw["slab_b_width_ft"]) * 12.0
    T, cover, gap = 12.0, 3.0, 18.0
    groups: list[BarGroup] = []
    a_bars = [r for r in bars if "_a_" in (r.source_rule or "").lower()]
    b_bars = [r for r in bars if "_b_" in (r.source_rule or "").lower()]
    _place_mat_bars(groups, a_bars, aL, aW, T, cover)
    # place slab B, then shift its polylines to sit beyond slab A (+ gap) in x
    bgroups: list[BarGroup] = []
    _place_mat_bars(bgroups, b_bars, bL, bW, T, cover, ci=6)
    dx = aL + gap
    for g in bgroups:
        g.polylines = [[(x + dx, y, z) for (x, y, z) in pl] for pl in g.polylines]
        g.label = "B-" + g.label
        groups.append(g)
    faces = box_faces(0, 0, 0, aL, aW, T) + box_faces(dx, 0, 0, dx + bL, bW, T)
    W = dx + bL
    return Geometry3D(
        template="Dual Slab",
        title=f"DUAL SLAB  A {aL/12:g}'x{aW/12:g}'  +  B {bL/12:g}'x{bW/12:g}'",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": W, "L": max(aW, bW), "H": T},
    )


def _header_geometry(bars, params_raw) -> Geometry3D:
    """Concrete header/beam: length X, cross-section width(Y) x height(Z).
    Top/bottom longitudinal bars run the length; transverse bars span width."""
    X = float(params_raw["header_length_ft"]) * 12.0
    Yw = float(params_raw["header_width_in"])
    Zh = float(params_raw["header_height_in"])
    cover = 1.5
    groups: list[BarGroup] = []
    for r in bars:
        rule = (r.source_rule or "").lower()
        db = SIZE_DIA.get(r.size, 0.5)
        if "transverse" in rule:                    # span width, array along length
            g = BarGroup("H-trans", r.mark, r.size, 40, r.qty)
            z = Zh / 2.0
            for x in _line(cover + 2, X - cover - 2, r.qty):
                g.polylines.append([(x, cover, z), (x, Yw - cover, z)])
        else:                                        # top/bottom long, run length
            top = "top" in rule
            z = (Zh - cover - db / 2) if top else (cover + db / 2)
            g = BarGroup("H-top" if top else "H-bot", r.mark, r.size,
                         1 if top else 5, r.qty)
            for y in _line(cover + 1, Yw - cover - 1, r.qty):
                g.polylines.append([(cover, y, z), (X - cover, y, z)])
        groups.append(g)
    faces = box_faces(0, 0, 0, X, Yw, Zh)
    return Geometry3D(
        template="Concrete Header",
        title=f"CONCRETE HEADER  L={X/12:g}'  {Yw:g}\"x{Zh:g}\" section",
        groups=groups, concrete_faces=faces,
        concrete_edges=faces_to_edges(faces),
        dims={"W": X, "L": Yw, "H": Zh},
    )


# ---------------------------------------------------------------------------
# Registry + entry point
# ---------------------------------------------------------------------------
def _slab_layout_for(name):
    return lambda b, r: _slab_pad_geometry(b, r, name)


def _boxy_layout_for(name):
    return lambda b, r: _boxy_inlet_geometry(b, r, name)


# OS / GO / GDO / GT1-4 / OL / GOL all go through _boxy_inlet_geometry.
_BOXY_INLETS = ("OS Inlet", "GO Inlet", "GDO Inlet",
                "GT1 Inlet", "GT2 Inlet", "GT3 Inlet", "GT4 Inlet",
                "OL Inlet", "GOL Inlet")

LAYOUT_REGISTRY = {
    "Box Culvert": _box_culvert_geometry,
    "Junction Structure": _junction_geometry,
    "Straight Headwall": _headwall_geometry,
    "L Headwall": _l_headwall_geometry,
    "Double Box Culvert": _double_box_geometry,
    "Box Culvert Wingwall": _wingwall_geometry,
    "G2 Inlet": lambda b, r: _g2_inlet_geometry(b, r, "G2 Inlet"),
    "G2 Expanded Inlet": lambda b, r: _g2_inlet_geometry(b, r, "G2 Expanded Inlet"),
    "G2 Inlet Top": lambda b, r: _g2_inlet_geometry(b, r, "G2 Inlet Top", has_floor=False),
    "G2 Expanded Inlet Top": lambda b, r: _g2_inlet_geometry(
        b, r, "G2 Expanded Inlet Top", has_floor=False),
    "Flat Slab": _slab_layout_for("Flat Slab"),
    "Slab on Grade": _slab_layout_for("Slab on Grade"),
    "Retaining Wall Type 1": _ret_wall_geometry,
    **{name: _boxy_layout_for(name) for name in _BOXY_INLETS},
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
