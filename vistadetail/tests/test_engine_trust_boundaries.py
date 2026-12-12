"""Software invariants only: no new engineering formulas or drawing conventions."""
from dataclasses import replace
import csv

import pytest

from vistadetail.engine import calculator, gold_overrides as gold
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.schema import BarRow, InputField
from vistadetail.engine.templates.base import BaseTemplate


@pytest.fixture
def isolated_gold(tmp_path, monkeypatch):
    monkeypatch.setattr(gold, "_OVERRIDES_DIR", tmp_path)
    return tmp_path


def template(rules=()):
    return BaseTemplate(name="Boundary Fixture", inputs=[
        InputField("height_in", float, min=1, default=12),
    ], rules=list(rules))


def bar(**kw):
    return replace(BarRow(mark="M1", size="#5", qty=2, length_in=48), **kw)


def write_csv(**changes):
    row = {"Mark": "M1", "Size": "#5", "Qty": "2", "Length": "48",
           "Shape": "Str", "Bend #": "", "Leg A": ""}
    row.update(changes)
    path = gold.override_path(template().name)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    return path


def generate(t=None, **inputs):
    return calculator.generate_barlist(t or template(), inputs,
                                      ReasoningLogger(None), call_ai=False)


def test_override_cannot_bypass_template_validation(isolated_gold):
    write_csv()
    with pytest.raises(ValueError, match="smallest allowed"):
        generate(height_in=-1)


@pytest.mark.parametrize("changes", [
    {"Size": "#99"}, {"Size": ""},
    {"Qty": "nonsense"}, {"Qty": "1.5"}, {"Qty": "0"}, {"Qty": "-2"},
    {"Qty": "nan"}, {"Length": "garbage"}, {"Length": "0"},
    {"Length": "-3"}, {"Length": "nan"}, {"Length": "inf"},
    {"Length": "4'-0junk"}, {"Length": "4'-0 1/0\""},
    {"Leg A": "bad"}, {"Leg A": "-1"}, {"Leg A": "inf"},
])
def test_malformed_override_rejects_whole_file(isolated_gold, changes):
    write_csv(**changes)
    with pytest.raises(ValueError):
        generate()


def test_corrupt_override_does_not_fall_back_to_computed_output(isolated_gold):
    gold.override_path(template().name).write_bytes(b"\xff\xfe\xff")
    with pytest.raises(ValueError):
        generate()


def test_header_only_override_is_not_a_successful_empty_barlist(isolated_gold):
    gold.override_path(template().name).write_text("Mark,Size,Qty,Length\n")
    with pytest.raises(ValueError):
        generate()


def test_gold_roundtrip_preserves_unmarked_straight_rows(isolated_gold):
    gold.save_gold_override(template().name, [bar(mark="", shape="Str")])
    result = generate()
    assert len(result) == 1
    assert result[0].mark == ""
    assert result[0].qty == 2


def test_gold_roundtrip_preserves_all_legs_and_rule_identity(isolated_gold):
    original = bar(shape="custom", leg_e_in=7, leg_f_in=8, leg_r_in=9,
                   rule_mark="original-mark", notes="reviewer note", ref="S1/D2")
    gold.save_gold_override(template().name, [original])
    result = generate()[0]
    for field in ("leg_e_in", "leg_f_in", "leg_r_in", "rule_mark", "notes", "ref"):
        assert getattr(result, field) == getattr(original, field)


def test_override_runs_existing_bend_and_stock_review_checks(isolated_gold):
    gold.save_gold_override(template().name, [
        bar(shape="C", bend_type="11", leg_g_in=20, length_in=800,
            review_flag="human note"),
    ])
    result = generate()[0]
    assert "human note" in result.review_flag
    assert "GOLD OVERRIDE" in result.review_flag
    assert "bend-dim mismatch" in result.review_flag
    assert "mill stock" in result.review_flag
    assert result.mark == "M1"  # Never renumber a manual schedule.
    assert result.length_in == 800  # Never invent a splice or alter geometry.


def test_override_origin_cannot_be_hidden_by_review_text(isolated_gold):
    write_csv(**{"Review Flag": "checked", "Ref": "S1/D2"})
    result = generate()[0]
    assert "GOLD OVERRIDE" in result.review_flag
    assert "sha256:" in result.review_flag
    assert result.ref == "S1/D2"
    assert result.source_rule == "gold_override"


def test_legacy_custom_shape_remains_available_but_is_not_certified(isolated_gold):
    write_csv(**{"Shape": "shop-special", "Bend #": "CUSTOM-1"})
    result = generate()[0]
    assert result.shape == "shop-special"
    assert result.bend_type == "CUSTOM-1"
    assert "GOLD OVERRIDE" in result.review_flag


def test_missing_rule_fails_before_any_partial_rule_execution(isolated_gold, monkeypatch):
    called = []
    monkeypatch.setitem(calculator.RULE_REGISTRY, "boundary_valid",
                        lambda p, log: called.append(True) or [bar()])
    with pytest.raises(RuntimeError, match="boundary_missing"):
        generate(template(["boundary_valid", "boundary_missing"]))
    assert called == []


def test_all_registered_templates_have_all_their_rules():
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    assert not [(t.name, r) for t in TEMPLATE_REGISTRY.values()
                for r in t.rules if r not in calculator.RULE_REGISTRY]


@pytest.mark.parametrize("field", ["leg_e_in", "leg_f_in", "leg_r_in"])
def test_merge_retains_distinct_fabrication_geometry(field):
    first, second = bar(**{field: 5}), bar(**{field: 7})
    result = calculator._merge_identical([first, second])
    assert len(result) == 2
    assert [getattr(row, field) for row in result] == [5, 7]


@pytest.mark.parametrize("field", ["notes", "ref", "review_flag", "source_rule", "rule_mark"])
def test_merge_does_not_discard_different_lineage_or_review(field):
    result = calculator._merge_identical([bar(), bar(**{field: "other evidence"})])
    assert len(result) == 2
    assert getattr(result[1], field) == "other evidence"


def test_identical_geometry_and_evidence_still_merge():
    result = calculator._merge_identical([bar(leg_e_in=5), bar(leg_e_in=5, qty=3)])
    assert len(result) == 1
    assert result[0].qty == 5


def test_absent_override_still_computes(isolated_gold, monkeypatch):
    monkeypatch.setitem(calculator.RULE_REGISTRY, "boundary_valid", lambda p, log: [bar()])
    assert generate(template(["boundary_valid"]))[0].qty == 2


@pytest.mark.parametrize("field", ["Mark", "Shape", "Bend #"])
def test_override_rejects_control_characters_in_identity(isolated_gold, field):
    write_csv(**{field: "bad\x00identity"})
    with pytest.raises(ValueError, match="control characters"):
        generate()


def test_invalid_save_preserves_existing_manual_schedule(isolated_gold):
    path = write_csv()
    before = path.read_bytes()
    with pytest.raises(ValueError):
        gold.save_gold_override(template().name, [bar(qty=0)])
    assert path.read_bytes() == before


def test_fractional_inches_roundtrip_without_display_rounding(isolated_gold):
    gold.save_gold_override(template().name, [bar(length_in=48.125, leg_a_in=0.125)])
    result = generate()[0]
    assert result.length_in == 48.125
    assert result.leg_a_in == 0.125


def test_bad_row_after_valid_row_does_not_return_partial_schedule(isolated_gold):
    path = write_csv()
    with path.open("a") as f:
        f.write('BAD,#5,oops,48,Str,,\n')
    with pytest.raises(ValueError, match="line 3"):
        generate()
