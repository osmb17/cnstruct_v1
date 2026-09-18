"""Regression guards for evidence-limited Junction bar routing."""
import pytest
from web import bar_zones


@pytest.mark.parametrize('view', ['Section D-D (D91A)', 'Section B-B (D91A)',
                                 'Section E-E (D91A)', 'unknown', None])
def test_unproven_opening_bars_cannot_reuse_a_ring_anchor(view):
    table = bar_zones.zone_map('Junction Structure', view)
    forbidden = {'JME', 'JD1B', 'JD2B', 'JD1R', 'JD2R', 'JD1V', 'JD2V', 'JPH', 'JX1', 'JS1'}
    assert not {k.split('|')[-1] for k in table} & forbidden
    if view == 'Section D-D (D91A)':
        assert 'rule_junc_hoops|JMH' not in table


def test_corrected_plan_keeps_only_visible_roof_and_ring_families():
    table = bar_zones.zone_map('Junction Structure', 'Plan & Section')
    assert {k.split('|')[-1] for k in table} == {'JA1U', 'JL2', 'JMH'}
