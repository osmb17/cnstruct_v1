"""Eligibility at the shared lookup and the actual Junction export join."""
import pytest

from web import bar_zones, pdf_shopdrawings
from experiments.draft.markaudit.audit import CASES, run_case, tag_join

TEMPLATE = "Junction Structure"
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
def test_prohibited_joins_are_rejected_by_both_paths(view, rule, mark):
    assert (rule, mark) in bar_zones.BAR_ZONES[TEMPLATE]
    assert bar_zones.zone_for(TEMPLATE, rule, mark, view) == (None, "")
    assert bar_zones.zones_for(TEMPLATE, rule, mark, view) == []
    assert f"{rule}|{mark}" not in bar_zones.zone_map_all(TEMPLATE, view)


def test_valid_single_and_repeated_plan_placements_survive():
    view = "Plan & Section"
    single = bar_zones.zone_map(TEMPLATE, view)
    multi = bar_zones.zone_map_all(TEMPLATE, view)
    assert len(multi["rule_junc_slab_longs|JL2"]) == 1
    repeated = multi["rule_junc_a_bars|JA1U"]
    assert [p[0] for p in repeated] == ["deck_outer_bar", "deck_outer_bar_2"]
    assert single == {key: pairs[0] for key, pairs in multi.items()}


@pytest.mark.parametrize("view", [v for v, _, _ in PROHIBITED] + [None, "unknown", "Plan & Section"])
def test_browser_first_pair_contract_matches_multi_map(view):
    # DiagramBarTags gates eligible bars with the first-pair map, then expands
    # barZonesAll. Neither JSON contract nor the eligibility key set may drift.
    single = bar_zones.zone_map(TEMPLATE, view)
    multi = bar_zones.zone_map_all(TEMPLATE, view)
    assert single == {key: pairs[0] for key, pairs in multi.items()}


def test_actual_lateral_fixture_audit_and_export_reject_eight_joins(monkeypatch):
    raw = dict(next(raw for name, raw in CASES[TEMPLATE] if name == "lateral"))
    _, _, bars, gallery = run_case(TEMPLATE, raw)
    by_view = {v["name"]: v for v in gallery}
    # Confirm the fixture still contains all eight offending bars and target
    # zones, so an empty/changed fixture cannot make the regression pass.
    for view, rule, mark in PROHIBITED:
        assert any(b.source_rule == rule and b.rule_mark == mark for b in bars)
        entry = bar_zones.BAR_ZONES[TEMPLATE][rule, mark]
        if isinstance(entry, dict):
            entry = entry.get(view, entry.get("*"))
        pairs = entry if isinstance(entry, list) else [entry]
        assert any(pair[0] in by_view[view]["zones"] for pair in pairs)

    def mapping(view):
        # Same view/default fallback used by pdf_gen's export callback.
        return bar_zones.zone_map_all(TEMPLATE, view) or bar_zones.zone_map_all(TEMPLATE)

    # Capture actual build_pages joins without altering or writing a PDF.
    monkeypatch.setattr(pdf_shopdrawings, "TaggedDiagram",
                        lambda png, zones, tagged, w, h, name, subtitle, **_kw: (name, tagged))
    pages = pdf_shopdrawings.build_pages(gallery, bars, mapping, TEMPLATE, 700, 500)
    plan = dict(pages)["Plan & Section"]
    assert [zone for zone, bar, _ in plan if bar.rule_mark == "JA1U"] == [
        "deck_outer_bar", "deck_outer_bar_2"]
    forbidden = {(view, rule, mark) for view, rule, mark in PROHIBITED}
    assert not [(view, b.rule_mark) for view, tagged in pages for _, b, _ in tagged
                if (view, b.source_rule, b.rule_mark) in forbidden]
    assert not [(v["name"], b.rule_mark) for v in gallery for _, b, _ in tag_join(TEMPLATE, v, bars)
                if (v["name"], b.source_rule, b.rule_mark) in forbidden]
    assert any(tagged for _, tagged in pages), "Eligible export tags must remain"
