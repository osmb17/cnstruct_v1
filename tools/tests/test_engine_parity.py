"""Run explicitly with both checkouts available; never imports their engines here."""
import json
from pathlib import Path
import sys

import pytest

from tools.engine_parity import classify, compare, normalized_rows


@pytest.mark.parametrize("field,value", [
    ("qty", 3), ("length_in", 99), ("mark", "new"), ("size", "#6"),
    ("shape", "L"), ("bend_type", "11"),
    ("leg_e_in", 6), ("leg_f_in", 7), ("leg_r_in", 8),
])
def test_parity_comparator_cannot_hide_fabrication_differences(field, value):
    row = dict(mark="M", size="#5", qty=2, length_in=48, shape="Str", bend_type="")
    assert classify({"rows": [row]}, {"rows": [{**row, field: value}]}) == "ENGINE PARITY DISAGREEMENT"


def test_provenance_difference_is_not_mislabeled_as_geometry_difference():
    row = dict(mark="M", size="#5", qty=2, length_in=48)
    assert normalized_rows([row]) == normalized_rows([{**row, "source_rule": "another"}])


def test_rejected_input_is_distinct_from_empty_success():
    assert classify({"rows": []}, {"error": "ValueError: missing input"}) == "INPUT_OR_RUNTIME_DISAGREEMENT"


@pytest.fixture(scope="module")
def live_report():
    classic = Path(__file__).resolve().parents[2]
    pro = classic.parent / "VistaProgram"
    assert (pro / "vistadetail/engine/calculator.py").is_file(), "This explicit parity suite needs the companion checkout"
    # Both are pure-engine runs in fresh processes with the same interpreter;
    # environment/provider differences cannot explain the result.
    return compare(classic, pro, Path(sys.executable), Path(sys.executable))


def test_live_comparison_records_full_inputs_and_results(live_report):
    assert live_report["classic"]["engine_path"] != live_report["pro"]["engine_path"]
    assert len(live_report["cases"]) >= 23
    for case in live_report["cases"]:
        assert case["inputs"]
        assert case["classification"] == classify(case["classic"], case["pro"])
        assert "reference" in case


def test_two_structure_box_disagreement_is_visible(live_report):
    case = next(c for c in live_report["cases"] if c["id"] == "Box Culvert:two-structures")
    assert case["inputs"]["num_structures"] == 2
    # Characterization of the migration hazard, NOT endorsement of either output.
    assert case["classification"] == "ENGINE PARITY DISAGREEMENT"
    assert sum(r["qty"] for r in case["classic"]["rows"]) == 776
    assert sum(r["qty"] for r in case["pro"]["rows"]) == 388
    assert "num_structures" in case["pro"]["ignored_inputs"]


def test_report_is_json_serializable_without_nonfinite_values(live_report):
    json.dumps(live_report, allow_nan=False)
