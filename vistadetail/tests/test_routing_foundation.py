"""Routing contract independent of pending anchor, PDF and UI changes."""
from copy import deepcopy

import pytest

from experiments.draft.markaudit.audit import run_case
from web import bar_zones

TEMPLATE = "Junction Structure"
# Exact lateral inputs used to demonstrate the eight prohibited joins.
LATERAL = dict(d1_in=24, d2_in=30, span_ft=8, length_ft=10, hb_ft=8,
               max_earth_cover_ft=10, has_manhole="no", side_pipe_dia_in="18",
               lateral_offset_c_in=7)
PROHIBITED = [
    ("Section C-C (D91A)", "rule_junc_add_bars", "JX1"),
    ("Section C-C Optional (D91A)", "rule_junc_a_bars", "JA2S"),
    ("Section C-C Optional (D91A)", "rule_junc_a_bars", "JA2U"),
    ("Section C-C Optional (D91A)", "rule_junc_slab_longs", "JD1"),
    ("Section C-C Optional (D91A)", "rule_junc_add_bars", "JX1"),
    ("Section E-E (D91A)", "rule_junc_hoops", "JPH"),
    ("Section E-E (D91A)", "rule_junc_add_bars", "JX1"),
    ("Section E-E (D91A)", "rule_junc_lateral_stirrups", "JS1"),
]


@pytest.mark.parametrize("view,rule,mark", PROHIBITED)
def test_prohibited_lookup_and_json_routes(view, rule, mark):
    assert (rule, mark) in bar_zones.BAR_ZONES[TEMPLATE]
    assert bar_zones.zone_for(TEMPLATE, rule, mark, view) == (None, "")
    assert bar_zones.zones_for(TEMPLATE, rule, mark, view) == []
    assert f"{rule}|{mark}" not in bar_zones.zone_map_all(TEMPLATE, view)


def test_existing_ja1u_repeated_contract_without_promoting_anchor_changes(monkeypatch):
    # Exact repeated mapping from the preserved drawing work. A routing fixture,
    # not approval of new production anchor coordinates or view associations.
    pairs = [("deck_outer_bar", 'roof \'a\' bars @6" oc, U-bar'),
             ("deck_outer_bar_2", 'roof \'a\' bars @6" oc, U-bar')]
    table = deepcopy(bar_zones.BAR_ZONES[TEMPLATE])
    table["rule_junc_a_bars", "JA1U"] = {"*": pairs}
    monkeypatch.setitem(bar_zones.BAR_ZONES, TEMPLATE, table)
    assert bar_zones.zones_for(TEMPLATE, "rule_junc_a_bars", "JA1U", "Plan & Section") == pairs
    single = bar_zones.zone_map(TEMPLATE, "Plan & Section")
    multi = bar_zones.zone_map_all(TEMPLATE, "Plan & Section")
    assert multi["rule_junc_a_bars|JA1U"] == [list(p) for p in pairs]
    assert single == {key: values[0] for key, values in multi.items()}
    assert len(multi["rule_junc_slab_longs|JL2"]) == 1
    # Wildcard repeated mappings must not bypass unsupported-view eligibility.
    assert bar_zones.zone_map_all(TEMPLATE, "Section E-E (D91A)") == {}
    assert bar_zones.zone_map_all(TEMPLATE) == {}


def test_exact_lateral_fixture_has_no_prohibited_multi_joins():
    _, _, bars, gallery = run_case(TEMPLATE, LATERAL)
    before = deepcopy(bars)
    identities = {(b.source_rule, b.rule_mark) for b in bars}
    assert all((rule, mark) in identities for _, rule, mark in PROHIBITED)
    views = {v["name"] for v in gallery}
    assert all(view in views for view, _, _ in PROHIBITED)
    joins = []
    for view in gallery:
        # Export's view/default fallback, without depending on pending PDF
        # support for list-valued mappings or its crop/layout implementation.
        table = (bar_zones.zone_map_all(TEMPLATE, view["name"])
                 or bar_zones.zone_map_all(TEMPLATE))
        for bar in bars:
            for zone, _ in table.get(f"{bar.source_rule}|{bar.rule_mark}", []):
                if zone in view["zones"]:
                    joins.append((view["name"], bar.source_rule, bar.rule_mark))
    assert joins, "The fixture must retain eligible placements"
    assert not set(joins).intersection(PROHIBITED)
    assert bars == before
