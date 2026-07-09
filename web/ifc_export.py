"""
ifc_export.py -- Geometry3D -> IFC4 (.ifc) for the Revit / Tekla / BIM world.

Dependency-free writer: emits an ISO-10303-21 (SPF) file directly, so the API
image needs no ifcopenshell. Every placed bar becomes a proper
IfcReinforcingBar whose body is an IfcSweptDiskSolid (circular profile swept
along the bar's 3D centerline) -- the standard IFC representation for rebar,
which Revit, Tekla, BIMcollab, Solibri etc. all understand. The concrete
envelope is an IfcBuildingElementProxy with a faceted B-rep shell.

Units: the file declares a conversion-based "inch" length unit (0.0254 m), so
all coordinates stay in the engine's native inches.

Geometry comes from web/rebar3d.py (build_geometry); this module only serializes.
"""

from __future__ import annotations

import uuid

from web.rebar3d import Geometry3D, dedup_path

_IFC_B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def _guid() -> str:
    """Compress a random UUID into the 22-char IFC GlobalId encoding."""
    n = uuid.uuid4().int
    chars = []
    for i in range(22):
        n, rem = divmod(n, 64)
        chars.append(_IFC_B64[rem])
    return "".join(reversed(chars))


def _f(v: float) -> str:
    """IFC real literal: must contain a decimal point."""
    s = f"{v:.6g}"
    if "." not in s and "e" not in s and "E" not in s:
        s += "."
    return s


def _s(text: str) -> str:
    """IFC string literal: apostrophes double, non-ASCII dropped."""
    clean = text.encode("ascii", "replace").decode("ascii")
    return "'" + clean.replace("'", "''") + "'"


class _Spf:
    """Tiny STEP physical file builder: line() returns the new entity ref."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def line(self, body: str) -> str:
        ref = f"#{len(self.lines) + 1}"
        self.lines.append(f"{ref}={body};")
        return ref

    def pt(self, p) -> str:
        return self.line(
            f"IFCCARTESIANPOINT(({_f(p[0])},{_f(p[1])},{_f(p[2])}))")


def make_ifc_bytes(geo: Geometry3D, project_name: str = "CNSTRUCT") -> bytes:
    s = _Spf()

    # ── units: inch as a conversion-based length unit ────────────────────────
    si_len = s.line("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
    dimexp = s.line("IFCDIMENSIONALEXPONENTS(1,0,0,0,0,0,0)")
    conv = s.line(f"IFCMEASUREWITHUNIT(IFCLENGTHMEASURE(0.0254),{si_len})")
    inch = s.line(
        f"IFCCONVERSIONBASEDUNIT({dimexp},.LENGTHUNIT.,'inch',{conv})")
    area = s.line("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)")
    vol = s.line("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)")
    units = s.line(f"IFCUNITASSIGNMENT(({inch},{area},{vol}))")

    # ── geometric context + project + site ──────────────────────────────────
    origin = s.pt((0.0, 0.0, 0.0))
    wcs = s.line(f"IFCAXIS2PLACEMENT3D({origin},$,$)")
    ctx = s.line(
        f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,{wcs},$)")
    proj = s.line(
        f"IFCPROJECT('{_guid()}',$,{_s(project_name)},"
        f"{_s(geo.title)},$,$,$,({ctx}),{units})")
    placement = s.line(f"IFCLOCALPLACEMENT($,{wcs})")
    site = s.line(
        f"IFCSITE('{_guid()}',$,'Site',$,$,{placement},$,$,"
        f".ELEMENT.,$,$,$,$,$)")
    s.line(
        f"IFCRELAGGREGATES('{_guid()}',$,$,$,{proj},({site}))")

    elements: list[str] = []

    # ── concrete envelope: faceted B-rep proxy ───────────────────────────────
    face_refs = []
    for f in geo.concrete_faces:
        loop = s.line(
            "IFCPOLYLOOP((" + ",".join(s.pt(p) for p in f) + "))")
        bound = s.line(f"IFCFACEOUTERBOUND({loop},.T.)")
        face_refs.append(s.line(f"IFCFACE(({bound}))"))
    shell = s.line("IFCCLOSEDSHELL((" + ",".join(face_refs) + "))")
    brep = s.line(f"IFCFACETEDBREP({shell})")
    grey = s.line("IFCCOLOURRGB($,0.78,0.78,0.78)")
    shading = s.line(f"IFCSURFACESTYLESHADING({grey},0.6)")
    style = s.line(f"IFCSURFACESTYLE('Concrete',.BOTH.,({shading}))")
    s.line(f"IFCSTYLEDITEM({brep},({style}),$)")
    rep = s.line(
        f"IFCSHAPEREPRESENTATION({ctx},'Body','Brep',({brep}))")
    shape = s.line(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")
    proxy = s.line(
        f"IFCBUILDINGELEMENTPROXY('{_guid()}',$,'Concrete envelope',"
        f"{_s(geo.template)},$,{placement},{shape},$,$)")
    elements.append(proxy)

    # ── rebar: one IfcReinforcingBar per placed bar (SweptDiskSolid) ─────────
    for g in geo.groups:
        r, g_, b = g.rgb
        rgb = s.line(f"IFCCOLOURRGB($,{_f(r)},{_f(g_)},{_f(b)})")
        shading = s.line(f"IFCSURFACESTYLESHADING({rgb},0.)")
        style = s.line(f"IFCSURFACESTYLE({_s(g.label)},.BOTH.,({shading}))")
        radius = g.dia / 2.0
        for i, pl in enumerate(g.polylines, start=1):
            clean = dedup_path(pl)
            if len(clean) < 2:
                continue
            directrix = s.line(
                "IFCPOLYLINE((" + ",".join(s.pt(p) for p in clean) + "))")
            solid = s.line(
                f"IFCSWEPTDISKSOLID({directrix},{_f(radius)},$,$,$)")
            s.line(f"IFCSTYLEDITEM({solid},({style}),$)")
            rep = s.line(
                f"IFCSHAPEREPRESENTATION({ctx},'Body',"
                f"'AdvancedSweptSolid',({solid}))")
            shape = s.line(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")
            mark = g.mark or g.label
            bar = s.line(
                f"IFCREINFORCINGBAR('{_guid()}',$,{_s(f'{mark}-{i}')},"
                f"{_s(f'{g.label} {g.size}')},$,{placement},{shape},"
                f"{_s(mark)},$,{_f(g.dia)},$,$,.MAIN.,$)")
            elements.append(bar)

    s.line(
        f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{_guid()}',$,$,$,"
        f"({','.join(elements)}),{site})")

    header = (
        "ISO-10303-21;\n"
        "HEADER;\n"
        "FILE_DESCRIPTION(('ViewDefinition [DesignTransferView]'),'2;1');\n"
        f"FILE_NAME({_s(geo.template + '.ifc')},'',('CNSTRUCT'),('CNSTRUCT'),"
        "'CNSTRUCT rebar engine','CNSTRUCT','');\n"
        "FILE_SCHEMA(('IFC4'));\n"
        "ENDSEC;\n"
        "DATA;\n"
    )
    footer = "ENDSEC;\nEND-ISO-10303-21;\n"
    return (header + "\n".join(s.lines) + "\n" + footer).encode("utf-8")


def write_ifc(geo: Geometry3D, path: str, project_name: str = "CNSTRUCT") -> str:
    with open(path, "wb") as f:
        f.write(make_ifc_bytes(geo, project_name))
    return path
