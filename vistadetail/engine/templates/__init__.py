"""
TEMPLATE_REGISTRY — maps display names to template instances.

Add new templates here.
"""

from vistadetail.engine.templates.inlet_9in_wall import TEMPLATE as INLET_9IN_WALL
from vistadetail.engine.templates.headwall import TEMPLATE as HEADWALL
from vistadetail.engine.templates.l_headwall import TEMPLATE as L_HEADWALL
from vistadetail.engine.templates.box_culvert import TEMPLATE as BOX_CULVERT
from vistadetail.engine.templates.double_box_culvert import TEMPLATE as DOUBLE_BOX_CULVERT
from vistadetail.engine.templates.flat_slab import TEMPLATE as FLAT_SLAB
from vistadetail.engine.templates.cage import TEMPLATE as CAGE
from vistadetail.engine.templates.catch_basin import TEMPLATE as CATCH_BASIN
from vistadetail.engine.templates.collar import TEMPLATE as COLLAR
from vistadetail.engine.templates.slab_on_grade import TEMPLATE as SLAB_ON_GRADE
from vistadetail.engine.templates.pipe_encasement import TEMPLATE as PIPE_ENCASEMENT
from vistadetail.engine.templates.fuel_foundation import TEMPLATE as FUEL_FOUNDATION
from vistadetail.engine.templates.dual_slab import TEMPLATE as DUAL_SLAB
from vistadetail.engine.templates.g2_expanded_inlet import TEMPLATE as G2_EXPANDED_INLET
from vistadetail.engine.templates.g2_inlet_top import TEMPLATE as G2_INLET_TOP
from vistadetail.engine.templates.g2_expanded_inlet_top import TEMPLATE as G2_EXPANDED_INLET_TOP
from vistadetail.engine.templates.junction_structure import TEMPLATE as JUNCTION_STRUCTURE
from vistadetail.engine.templates.caltrans_ret_wall import TEMPLATE as CALTRANS_RET_WALL
from vistadetail.engine.templates.wingwall import TEMPLATE as WINGWALL
from vistadetail.engine.templates.g1_inlet import TEMPLATE as G1_INLET
from vistadetail.engine.templates.g3_inlet import TEMPLATE as G3_INLET
from vistadetail.engine.templates.g4_inlet import TEMPLATE as G4_INLET
from vistadetail.engine.templates.g5_inlet import TEMPLATE as G5_INLET
from vistadetail.engine.templates.g6_inlet import TEMPLATE as G6_INLET

TEMPLATE_REGISTRY: dict = {
    # ── G-Type CIP Inlets (D72B) ──────────────────────────────────────────────
    INLET_9IN_WALL.name:         INLET_9IN_WALL,
    G2_EXPANDED_INLET.name:      G2_EXPANDED_INLET,
    G2_INLET_TOP.name:           G2_INLET_TOP,
    G2_EXPANDED_INLET_TOP.name:  G2_EXPANDED_INLET_TOP,
    G1_INLET.name:               G1_INLET,
    G3_INLET.name:               G3_INLET,
    G4_INLET.name:               G4_INLET,
    G5_INLET.name:               G5_INLET,
    G6_INLET.name:               G6_INLET,
    # ── Headwalls ─────────────────────────────────────────────────────────────
    HEADWALL.name:               HEADWALL,
    L_HEADWALL.name:             L_HEADWALL,
    # ── Junction & Pipe ───────────────────────────────────────────────────────
    JUNCTION_STRUCTURE.name:     JUNCTION_STRUCTURE,
    COLLAR.name:                 COLLAR,
    PIPE_ENCASEMENT.name:        PIPE_ENCASEMENT,
    # ── Culverts & Walls ──────────────────────────────────────────────────────
    BOX_CULVERT.name:            BOX_CULVERT,
    DOUBLE_BOX_CULVERT.name:     DOUBLE_BOX_CULVERT,
    CALTRANS_RET_WALL.name:      CALTRANS_RET_WALL,   # "Retaining Wall Type 1" (B3-1A/B/C)
    # ── Box Culvert Wingwalls (D84/D85, Types A-E) ────────────────────────
    WINGWALL.name:               WINGWALL,
    # ── Slabs & Pads ──────────────────────────────────────────────────────────
    FLAT_SLAB.name:              FLAT_SLAB,
    DUAL_SLAB.name:              DUAL_SLAB,
    SLAB_ON_GRADE.name:          SLAB_ON_GRADE,
    FUEL_FOUNDATION.name:        FUEL_FOUNDATION,
    # ── Misc Concrete ─────────────────────────────────────────────────────────
    CAGE.name:                   CAGE,
    # DRAFT — conventions pending Dane (rows review-flagged)
    CATCH_BASIN.name:            CATCH_BASIN,
}

TEMPLATE_NAMES: list[str] = list(TEMPLATE_REGISTRY.keys())

# Retired display names → current name. Keeps saved-history runs resolvable
# after a rename so old jobs still open. Not listed in the picker.
# NOTE: the legacy custom "Retaining Wall" is intentionally NOT aliased to
# "Retaining Wall Type 1" — they are different structures with different
# inputs, so an old custom-wall run should fail cleanly rather than silently
# generate against the wrong schedule.
TEMPLATE_ALIASES: dict = {
    "Caltrans Retaining Wall": "Retaining Wall Type 1",
    "Wingwall":                "Box Culvert Wingwall",
}


def resolve_template(name: str):
    """Look up a template by its current name or a retired alias.

    Returns the template instance, or None if the name is unknown. Use this at
    request/history boundaries instead of ``TEMPLATE_REGISTRY.get`` so renamed
    templates keep resolving for previously saved runs.
    """
    tpl = TEMPLATE_REGISTRY.get(name)
    if tpl is None:
        aliased = TEMPLATE_ALIASES.get(name)
        if aliased is not None:
            tpl = TEMPLATE_REGISTRY.get(aliased)
    return tpl
