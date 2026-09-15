"""Table-driven D80/D81 cross-section geometry for experimental drafting."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class BoxSection:
    barrels: int
    span_in: float
    clear_height_in: float
    roof_in: float
    wall_in: float
    invert_in: float
    regions: tuple[tuple[str, tuple[float, float, float, float]], ...]

    @property
    def width_in(self): return self.barrels * self.span_in + (self.barrels + 1) * self.wall_in

    @property
    def height_in(self): return self.invert_in + self.clear_height_in + self.roof_in


def build(kind: str, raw: dict) -> BoxSection:
    """Read D80/D81 table values without mutating production rules."""
    if kind not in {"Box Culvert", "Double Box Culvert"}:
        raise ValueError(f"Unsupported culvert family: {kind}")
    barrels = 1 if kind == "Box Culvert" else 2
    if barrels == 1:
        from vistadetail.engine.rules.box_culvert_rules import _D80 as table
    else:
        from vistadetail.engine.rules.double_box_culvert_rules import _D81_TABLE as table
    span, height, cover = (float(raw[k]) for k in
                           ("span_ft", "height_ft", "max_earth_cover_ft"))
    if any(v != int(v) for v in (span, height, cover)):
        raise ValueError("Geometry review requires an exact table row; fractional inputs must not be truncated")
    key = (int(span), int(height), int(cover))
    row = table[key]
    s, h, t1, t2, t3 = key[0] * 12.0, key[1] * 12.0, row["T1"], row["T2"], row["T3"]
    width = barrels * s + (barrels + 1) * t2
    regions = [("invert", (0, 0, width, t3)), ("roof", (0, t3+h, width, t1))]
    for i in range(barrels + 1):
        regions.append((f"wall-{i}", (i * (s + t2), t3, t2, h)))
    return BoxSection(barrels, s, h, t1, t2, t3, tuple(regions))
