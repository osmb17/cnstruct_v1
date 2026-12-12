"""Rebar relevance: what must be kept, what must be excluded, what stays unknown.

The asymmetry is deliberate. Missing a culvert job costs Vista a bid; carrying
a janitorial contract into Dane's list costs him ten seconds. So anything with
structural evidence is kept even when the wording also looks like services,
and only plainly non-construction scopes are excluded.
"""
import pytest

from leads.rebar_score import rank

NO_FACTS: dict = {}


def tier(title: str, description: str = "") -> str:
    return rank(title, description, NO_FACTS).tier


def reasons(title: str, description: str = "") -> str:
    return " | ".join(rank(title, description, NO_FACTS).reasons)


# -- must be kept: structural concrete / highway / public works -------------------

@pytest.mark.parametrize("title", [
    "Bridge replacement over Santa Clara River",
    "Box culvert extension at Route 166",
    "Retaining wall construction, Gibraltar Road",
    "Abutment and wingwall repair",
    "Seismic retrofit of the Cold Spring Arch Bridge",
    "Scour mitigation and bridge rail upgrade",
    "Construct sound wall along Route 101",
    "Drainage structure replacement",
    "Headwall and culvert rehabilitation",
    "Pump station structural concrete",
    "Wastewater treatment plant improvements",
    "Reservoir construction",
    "Foundation and footing repair at the maintenance yard",
    "Overcrossing widening at Milpas Street",
])
def test_structural_scopes_are_at_least_likely(title):
    assert tier(title) in ("likely", "confirmed"), reasons(title)


@pytest.mark.parametrize("title", [
    "Concrete repair at the civic center",
    "Cast-in-place concrete improvements",
    "Shotcrete slope stabilization",
    "Storm drain and catch basin replacement",
    "Manhole and vault rehabilitation",
    "Curb ramp construction, citywide",
    "Roadway widening on Hollister Avenue",
])
def test_concrete_work_is_never_excluded_or_low(title):
    """Flatwork may carry no rebar, so these need not be 'likely' — but they
    must stay in the list for a human to judge."""
    assert tier(title) in ("likely", "unknown"), reasons(title)


def test_a_structural_keyword_keeps_a_soft_scope_in_the_list():
    """"Landscape planting at the interchange" names a structure, so it is kept
    for a human to judge. Over-inclusion is the cheap direction of error."""
    assert tier("Landscape planting at the interchange") == "likely"


def test_a_structural_job_that_also_mentions_striping_is_still_structural():
    assert tier("Bridge deck rehabilitation, striping and signage") == "likely"


def test_a_structural_job_worded_as_services_is_still_structural():
    assert tier("Professional services for bridge abutment repair") == "likely"


def test_published_rebar_quantity_outranks_everything():
    facts = {"caltrans-lookahead": {"quantities": {"bar_reinforcing_steel": {"value": 207640}}}}
    r = rank("Landscape planting and irrigation", "", facts)
    assert r.tier == "confirmed" and r.rebar_lb == 207640


# -- must be excluded: not construction at all ------------------------------------

@pytest.mark.parametrize("title", [
    "Janitorial services for City Hall",
    "Custodial services, library branches",
    "Information technology services and support",
    "IT consulting services",
    "Enterprise software licensing renewal",
    "Website redesign",
    "Office supplies and stationery",
    "Printer toner supply",
    "Financial audit services",
    "Insurance broker services",
    "Legal services for the city attorney",
    "Temporary personnel staffing services",
    "Uniforms and laundry service",
    "Printing and mailing services",
    "Catering and vending services",
    "Diesel fuel supply",
    "Employee medical plan",
    "Marketing services for the transit district",
    "Appraisal services",
    "Security guard services",
    "Homelessness Strategic Plan Update",
    "Fleet purchase of three vehicles",
])
def test_non_construction_is_excluded(title):
    assert tier(title) == "excluded", reasons(title)


def test_exclusion_says_why_in_plain_words():
    assert "not construction work: janitorial" in reasons("Janitorial services for City Hall")


def test_an_excluded_lead_still_carries_a_reason_and_no_points():
    r = rank("Office supplies and stationery", "", NO_FACTS)
    assert r.points == 0 and r.reasons


# -- non-structural construction: low, but not excluded ---------------------------

@pytest.mark.parametrize("title", [
    "Citywide landscape planting and irrigation",
    "Citywide slurry seal program",
    "Street striping and pavement markings",
    "Tree trimming services",
    "Re-roof of the police storage building",
    "Interior painting, community center",
    "Chain link fencing replacement",
    "Solar photovoltaic array installation",
])
def test_non_structural_construction_is_low_not_excluded(title):
    assert tier(title) == "low", reasons(title)


# -- ambiguous: kept as unknown ---------------------------------------------------

@pytest.mark.parametrize("title", [
    "Construct maintenance station.",
    "Miscellaneous public works improvements",
    "Capital improvement project, phase 2",
    "Emergency repair contract",
    "On-call construction services",
])
def test_ambiguous_listings_stay_unknown_so_nobody_loses_them(title):
    assert tier(title) == "unknown", reasons(title)


def test_unknown_scores_above_low_so_it_sorts_higher():
    assert (rank("Capital improvement project", "", NO_FACTS).points
            > rank("Citywide slurry seal program", "", NO_FACTS).points)


def test_no_llm_is_involved():
    """Classification is pure text + published quantities: no network, no model
    call, no API key. Guards the cost rule in the module docstring."""
    import leads.rebar_score as mod
    src = (mod.__file__ or "")
    text = open(src).read()
    assert "anthropic" not in text.lower() and "requests" not in text.lower()


# -- exclusion precedence (regressions from the 2026-11-03 fixture review) --------
#
# The excluded tier is the only one the dashboard hides by default, so a lead
# reaching it wrongly is the most expensive error in this module. Each case
# below was produced by an adversarial sweep over realistic agency wording and
# was wrongly excluded before the precedence was split three ways:
# structural scope > named work (WEAK) / physical construction > wording.

@pytest.mark.parametrize("title,reason", [
    ("Uniform sections of concrete channel lining", "'uniform' as an adjective, not uniforms"),
    ("Food bank warehouse concrete floor slab", "'food' names the client, not the scope"),
    ("Vehicle wash bay concrete slab and trench drain", "'vehicle' names the building's use"),
    ("Catering kitchen grease interceptor vault replacement", "a vault is concrete work"),
    ("Street sweeping and curb ramp construction", "a curb ramp is concrete work"),
    ("Uniform concrete sidewalk replacement", "the scope says concrete"),
    ("Towing services and concrete apron repair", "the scope says concrete"),
])
def test_named_work_is_never_excluded_by_wording(title, reason):
    assert tier(title) != "excluded", f"{reason}: {reasons(title)}"


def test_the_override_is_explained_not_silent():
    """An estimator must be able to see why a janitorial-sounding lead was kept."""
    why = reasons("Towing services and concrete apron repair")
    assert "reads like fleet/street services" in why and "names concrete work" in why


def test_a_facility_noun_does_not_rescue_a_services_contract():
    """'district office' says where, not what: this is still janitorial."""
    assert tier("Janitorial services for the district office") == "excluded"


def test_maintenance_station_construction_stays_visible():
    """The same facility noun in a real construction contract (a live Caltrans
    advertisement, 05-1K680) must not fall to low or excluded."""
    assert tier("Construct maintenance station.") == "unknown"


def test_the_phrase_as_well_as_is_not_a_water_well():
    """'\\bwell\\b' used to match the commonest filler phrase in English, which
    handed every services contract a false work signal."""
    assert tier("Janitorial services as well as window cleaning") == "excluded"
    assert tier("Water well casing replacement") in ("likely", "unknown")


@pytest.mark.parametrize("title", [
    "Bridge painting and janitorial services contract",
    "Insurance claim repairs to the Calle Real arch culvert",
    "Water treatment plant software upgrade and clarifier structure rehabilitation",
    "Appraisal services for right of way, bridge widening project",
    "Feasibility study for a new box culvert",
])
def test_structural_scope_always_beats_non_construction_wording(title):
    assert tier(title) == "likely", reasons(title)
