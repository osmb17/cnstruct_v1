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
from vistadetail.engine.templates.rectangular_cage import TEMPLATE as RECT_CAGE
from vistadetail.engine.templates.catch_basin import TEMPLATE as CATCH_BASIN
from vistadetail.engine.templates.collar import TEMPLATE as COLLAR
from vistadetail.engine.templates.rect_collar import TEMPLATE as RECT_COLLAR
from vistadetail.engine.templates.slab_on_grade import TEMPLATE as SLAB_ON_GRADE
from vistadetail.engine.templates.pipe_encasement import TEMPLATE as PIPE_ENCASEMENT
from vistadetail.engine.templates.g2_expanded_inlet import TEMPLATE as G2_EXPANDED_INLET
from vistadetail.engine.templates.g2_inlet_top import TEMPLATE as G2_INLET_TOP
from vistadetail.engine.templates.g2_expanded_inlet_top import TEMPLATE as G2_EXPANDED_INLET_TOP
from vistadetail.engine.templates.junction_structure import TEMPLATE as JUNCTION_STRUCTURE
from vistadetail.engine.templates.caltrans_ret_wall import TEMPLATE as CALTRANS_RET_WALL
from vistadetail.engine.templates.wingwall import TEMPLATE as WINGWALL
# G1/G3/G4/G5/G6 are one picker entry now (g_inlet.py, `inlet_type`); the
# five per-type modules are kept for reference but no longer registered.
from vistadetail.engine.templates.g_inlet import TEMPLATE as G_INLET
from vistadetail.engine.templates.gt1_inlet import TEMPLATE as GT1_INLET
from vistadetail.engine.templates.gt2_inlet import TEMPLATE as GT2_INLET
from vistadetail.engine.templates.gt3_inlet import TEMPLATE as GT3_INLET
from vistadetail.engine.templates.go_inlet import TEMPLATE as GO_INLET
from vistadetail.engine.templates.gdo_inlet import TEMPLATE as GDO_INLET
from vistadetail.engine.templates.gdo_inlet_top import TEMPLATE as GDO_INLET_TOP
from vistadetail.engine.templates.go_inlet_top import TEMPLATE as GO_INLET_TOP
from vistadetail.engine.templates.os_inlet_top import TEMPLATE as OS_INLET_TOP
from vistadetail.engine.templates.g1_inlet_top import TEMPLATE as G1_INLET_TOP
from vistadetail.engine.templates.g3_inlet_top import TEMPLATE as G3_INLET_TOP
from vistadetail.engine.templates.g5_inlet_top import TEMPLATE as G5_INLET_TOP
from vistadetail.engine.templates.g6_inlet_top import TEMPLATE as G6_INLET_TOP
from vistadetail.engine.templates.gt1_inlet_top import TEMPLATE as GT1_INLET_TOP
from vistadetail.engine.templates.gt2_inlet_top import TEMPLATE as GT2_INLET_TOP
from vistadetail.engine.templates.gt3_inlet_top import TEMPLATE as GT3_INLET_TOP
from vistadetail.engine.templates.gt4_inlet_top import TEMPLATE as GT4_INLET_TOP
from vistadetail.engine.templates.ol_inlet_top import TEMPLATE as OL_INLET_TOP
from vistadetail.engine.templates.gol_inlet_top import TEMPLATE as GOL_INLET_TOP
from vistadetail.engine.templates.os_inlet import TEMPLATE as OS_INLET
from vistadetail.engine.templates.ol_inlet import TEMPLATE as OL_INLET
from vistadetail.engine.templates.gol_inlet import TEMPLATE as GOL_INLET
from vistadetail.engine.templates.gt4_inlet import TEMPLATE as GT4_INLET

TEMPLATE_REGISTRY: dict = {
    # ── G-Type CIP Inlets (D72B/D72C) ──────────────────────────────────────────────
    INLET_9IN_WALL.name:         INLET_9IN_WALL,
    G2_EXPANDED_INLET.name:      G2_EXPANDED_INLET,
    G2_INLET_TOP.name:           G2_INLET_TOP,
    G2_EXPANDED_INLET_TOP.name:  G2_EXPANDED_INLET_TOP,
    G_INLET.name:                G_INLET,
    # ── GT Grate-Top Gutter Inlets (D72D/D73D) ────────────────────────────────
    GT1_INLET.name:              GT1_INLET,
    GT2_INLET.name:              GT2_INLET,
    GT3_INLET.name:              GT3_INLET,
    GO_INLET.name:               GO_INLET,
    GDO_INLET.name:              GDO_INLET,
    # DRAFT — tops by themselves; no barlist yet (every row review-flagged)
    GDO_INLET_TOP.name:          GDO_INLET_TOP,
    GO_INLET_TOP.name:           GO_INLET_TOP,
    OS_INLET_TOP.name:           OS_INLET_TOP,
    G1_INLET_TOP.name:           G1_INLET_TOP,
    G3_INLET_TOP.name:           G3_INLET_TOP,
    G5_INLET_TOP.name:           G5_INLET_TOP,
    G6_INLET_TOP.name:           G6_INLET_TOP,
    GT1_INLET_TOP.name:          GT1_INLET_TOP,
    GT2_INLET_TOP.name:          GT2_INLET_TOP,
    GT3_INLET_TOP.name:          GT3_INLET_TOP,
    GT4_INLET_TOP.name:          GT4_INLET_TOP,
    OL_INLET_TOP.name:           OL_INLET_TOP,
    GOL_INLET_TOP.name:          GOL_INLET_TOP,
    OS_INLET.name:               OS_INLET,
    OL_INLET.name:               OL_INLET,
    GOL_INLET.name:              GOL_INLET,
    GT4_INLET.name:              GT4_INLET,
    # ── Headwalls ─────────────────────────────────────────────────────────────
    HEADWALL.name:               HEADWALL,
    L_HEADWALL.name:             L_HEADWALL,
    # ── Junction & Pipe ───────────────────────────────────────────────────────
    JUNCTION_STRUCTURE.name:     JUNCTION_STRUCTURE,
    COLLAR.name:                 COLLAR,
    RECT_COLLAR.name:            RECT_COLLAR,
    PIPE_ENCASEMENT.name:        PIPE_ENCASEMENT,
    # ── Culverts & Walls ──────────────────────────────────────────────────────
    BOX_CULVERT.name:            BOX_CULVERT,
    DOUBLE_BOX_CULVERT.name:     DOUBLE_BOX_CULVERT,
    CALTRANS_RET_WALL.name:      CALTRANS_RET_WALL,   # "Retaining Wall Type 1" (B3-1A/B/C)
    # ── Box Culvert Wingwalls (D84/D85, Types A-E) ────────────────────────
    WINGWALL.name:               WINGWALL,
    # ── Slabs & Pads ──────────────────────────────────────────────────────────
    FLAT_SLAB.name:              FLAT_SLAB,
    SLAB_ON_GRADE.name:          SLAB_ON_GRADE,
    # Retired from the picker 2026-07-18 (Waldo): Dual Slab, Fuel Foundation.
    # Template files kept on disk; deregistered here + in PLAN_INDEX / defaults /
    # diagram maps. No alias (distinct structures) — old saved runs fail cleanly.
    # ── Misc Concrete ─────────────────────────────────────────────────────────
    CAGE.name:                   CAGE,
    RECT_CAGE.name:              RECT_CAGE,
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
    # The G family merged into one entry; each old name also seeds its
    # `inlet_type` (TEMPLATE_ALIAS_SEEDS) so saved jobs reopen as the right type.
    "G1 Inlet":                "G Inlet",
    "G3 Inlet":                "G Inlet",
    "G4 Inlet":                "G Inlet",
    "G5 Inlet":                "G Inlet",
    "G6 Inlet":                "G Inlet",
    "Wingwall":                "Box Culvert Wingwall",
    "Drilled Shaft Cage":      "Circular Cage",
}

# Inputs an aliased name implies. When several old templates merged into one
# (the G family), the old NAME is what said which variant it was, so reopening
# a saved run has to put that back or it would silently generate the default
# type. Applied at request/history boundaries via alias_seed_inputs().
TEMPLATE_ALIAS_SEEDS = {
    "G1 Inlet": {"inlet_type": "G1"},
    "G3 Inlet": {"inlet_type": "G3"},
    "G4 Inlet": {"inlet_type": "G4"},
    "G5 Inlet": {"inlet_type": "G5"},
    "G6 Inlet": {"inlet_type": "G6"},
}


def alias_seed_inputs(name: str, inputs=None) -> dict:
    """Return `inputs` with any variant fields the retired NAME implied.

    Only fills what the caller did not already supply, so a current request
    (which sends the field itself) is never overridden.
    """
    seeds = TEMPLATE_ALIAS_SEEDS.get(name)
    if not seeds:
        return inputs if inputs is not None else {}
    merged = dict(inputs or {})
    for key, val in seeds.items():
        merged.setdefault(key, val)
    return merged


# Search index: Caltrans standard-plan sheets + the unit names detailers use,
# per template (Dane 2026-07-14: "input the page number in Caltrans and unit
# name or number, then the structure will pop up"). Sheets come from the
# template docstrings; terms are the words a detailer would actually type.
# Keys MUST be current registry names (guarded by a unit test).
PLAN_INDEX: dict[str, dict[str, list[str]]] = {
    "G2 Inlet":               {"plans": ["D72B", "D72C"], "terms": ["G2", "grate inlet", "storm drain"]},
    "G2 Inlet Top":           {"plans": ["D72B", "D72C"], "terms": ["G2 top", "inlet top"]},
    "G2 Expanded Inlet":      {"plans": ["D72B", "D72C"], "terms": ["G2E", "expanded inlet"]},
    "G2 Expanded Inlet Top":  {"plans": ["D72B", "D72C"], "terms": ["G2E top", "expanded top", "ex-g2"]},
    "G Inlet":                {"plans": ["D72B", "D72C"],
                               "terms": ["G1", "G3", "G4", "G5", "G6",
                                         "grate inlet", "curb inlet"]},
    "GT1 Inlet":              {"plans": ["D72D", "D73D"],
                               "terms": ["GT1", "grate top", "gutter inlet"]},
    "GT2 Inlet":              {"plans": ["D72D", "D73D"],
                               "terms": ["GT2", "grate top", "gutter inlet"]},
    "GO Inlet":               {"plans": ["D72E", "D73E"],
                               "terms": ["GO", "grate opening", "gutter inlet",
                                         "Type 24 grate"]},
    "OL Inlet":               {"plans": ["D72A", "D73A"],
                               "terms": ["OL", "long inlet", "inlet extension",
                                         "cover and frame"]},
    "GOL Inlet":              {"plans": ["D72A", "D73A"],
                               "terms": ["GOL", "grated long inlet",
                                         "inlet extension", "Type 24 grate"]},
    "OS Inlet":               {"plans": ["D72A", "D73A"],
                               "terms": ["OS", "opening inlet", "cover and frame"]},
    "GDO Inlet":              {"plans": ["D72E", "D73E"],
                               "terms": ["GDO", "grate double opening",
                                         "gutter inlet", "Type 24 grate"]},
    "GO Inlet Top":           {"plans": ["D72E"],
                               "terms": ["GO top", "inlet top", "grate opening"]},
    "OS Inlet Top":           {"plans": ["D72A"],
                               "terms": ["OS top", "inlet top", "opening inlet"]},
    "GDO Inlet Top":          {"plans": ["D72E"],
                               "terms": ["GDO top", "inlet top",
                                         "grate double opening"]},
    "G1 Inlet Top":            {"plans": ["D72B"],
                               "terms": ["G1 top", "inlet top"]},
    "G3 Inlet Top":            {"plans": ["D72B"],
                               "terms": ["G3 top", "inlet top"]},
    "G5 Inlet Top":            {"plans": ["D72B"],
                               "terms": ["G5 top", "inlet top"]},
    "G6 Inlet Top":            {"plans": ["D72B"],
                               "terms": ["G6 top", "inlet top"]},
    "GT1 Inlet Top":           {"plans": ["D72D"],
                               "terms": ["GT1 top", "inlet top", "grate top"]},
    "GT2 Inlet Top":           {"plans": ["D72D"],
                               "terms": ["GT2 top", "inlet top", "grate top"]},
    "GT3 Inlet Top":           {"plans": ["D72D"],
                               "terms": ["GT3 top", "inlet top", "grate top"]},
    "GT4 Inlet Top":           {"plans": ["D72D"],
                               "terms": ["GT4 top", "inlet top", "grate top"]},
    "OL Inlet Top":            {"plans": ["D72A"],
                               "terms": ["OL top", "inlet top"]},
    "GOL Inlet Top":           {"plans": ["D72A"],
                               "terms": ["GOL top", "inlet top"]},
    "GT3 Inlet":              {"plans": ["D72D", "D73D"],
                               "terms": ["GT3", "grate top", "gutter inlet",
                                         "gutter depression"]},
    "GT4 Inlet":              {"plans": ["D72D", "D73D"],
                               "terms": ["GT4", "grate top", "gutter inlet",
                                         "gutter depression"]},
    "Straight Headwall":      {"plans": ["D89A", "D89B"], "terms": ["headwall", "HW", "endwall"]},
    "L Headwall":             {"plans": ["D89A", "D89B"], "terms": ["L headwall", "LHW"]},
    # D80 is the single box, D81 the double; they do not cross-reference each
    # other, so each template cites only its own. D82 carries the general,
    # design and construction notes shared by both.
    "Box Culvert":            {"plans": ["D80", "D82"], "terms": ["RCB", "culvert", "single box"]},
    "Double Box Culvert":     {"plans": ["D81", "D82"], "terms": ["RCB", "double box", "twin box"]},
    "Junction Structure":     {"plans": ["D91A", "D91B"], "terms": ["junction", "JS", "manhole box"]},
    "Box Culvert Wingwall":   {"plans": ["D84", "D85"], "terms": ["wingwall", "WW", "flared wall"]},
    "Concrete Pipe Collar":   {"plans": [], "terms": ["collar", "pipe collar"]},
    "Rectangular Concrete Collar (Draft)": {"plans": [], "terms": ["rectangular collar", "collar block", "concrete collar"]},
    "Pipe Encasement":        {"plans": [], "terms": ["encasement", "concrete cap", "pipe cap"]},
    "Retaining Wall Type 1":  {"plans": ["B3-1A", "B3-1B", "B3-1C"],
                               "terms": ["retaining wall", "RW", "type 1", "cantilever wall"]},
    "Flat Slab":              {"plans": [], "terms": ["slab", "top slab", "lid"]},
    "Slab on Grade":          {"plans": [], "terms": ["SOG", "grade slab", "paving slab"]},
    "Circular Cage":          {"plans": [], "terms": ["cage", "drilled shaft", "caisson", "CIDH", "pier", "round cage", "circular cage"]},
    "Rectangular Cage":       {"plans": [], "terms": ["cage", "column cage", "rect cage", "ties", "pilaster", "grade beam"]},
    "Catch Basin (Draft)":    {"plans": [], "terms": ["catch basin", "CB", "vault"]},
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
