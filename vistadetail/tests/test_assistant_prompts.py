"""
Tests for the Ray assistant prompt builders (web/assistant.py).

The educational promise: Ray must be able to explain how every number in a
barlist was derived, for EVERY registered template. These tests pin the
grounding that makes that possible — the engine-source reference and the
explain prompt assembly — without making any API calls.
"""

from __future__ import annotations

import contextlib
import io

from vistadetail.engine.calculator import generate_barlist
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY
from web.assistant import (
    barlist_diff,
    build_diff_prompt,
    build_explain_prompt,
    engine_source_reference,
    input_diff,
)


def _generate(template_name: str, **overrides):
    """(inputs, bars, log_lines) for a template at its defaults plus overrides."""
    t = TEMPLATE_REGISTRY[template_name]
    raw = {f.name: f.default for f in t.inputs}
    raw.update(overrides)
    log = ReasoningLogger(sheet=None)
    with contextlib.redirect_stdout(io.StringIO()):
        bars = generate_barlist(t, raw, log)
    return raw, bars, log.get_lines()


class TestEngineSourceReference:
    def test_every_registered_template_has_source(self):
        # If this fails for a new template, its rules aren't resolvable from
        # the registries and Ray can't explain its derivations.
        for name in TEMPLATE_REGISTRY:
            ref = engine_source_reference(name)
            assert ref, f"no engine source reference for template {name!r}"
            assert "```python" in ref

    def test_includes_shared_modules(self):
        ref = engine_source_reference("Straight Headwall")
        assert "hooks.py" in ref          # bend deductions / bar weights
        assert "bend_types.py" in ref     # Dane's A/B/C/D/G leg chart
        assert "headwall_rules.py" in ref

    def test_whole_module_captures_shared_helpers(self):
        # G1's registered rules are thin wrappers; the real math lives in
        # shared helpers in g_type_inlet_rules.py. Whole-module extraction
        # must bring those along.
        ref = engine_source_reference("G1 Inlet")
        assert "_gt_geometry" in ref

    def test_unknown_template_returns_empty(self):
        assert engine_source_reference("No Such Template") == ""


class TestExplainPrompt:
    def test_explain_prompt_carries_source_and_trace(self):
        raw, bars, lines = _generate("Straight Headwall")
        system, user = build_explain_prompt("Straight Headwall", raw, bars, [], lines)
        assert "Engine source code" in system
        assert "headwall_rules.py" in system
        assert "Computation trace" in user
        # The trace must contain real executed math, not just labels.
        assert "VW" in user and "60" in user


class TestBarlistDiff:
    def test_identical_runs_show_no_change(self):
        _, bars_a, _ = _generate("Straight Headwall")
        _, bars_b, _ = _generate("Straight Headwall")
        diff = barlist_diff(bars_a, bars_b)
        assert diff["changed"] == [] and diff["added"] == [] and diff["removed"] == []
        assert diff["unchanged"] == len(bars_a)

    def test_height_change_is_attributed_to_the_right_bars(self):
        _, base, _ = _generate("Straight Headwall")
        _, taller, _ = _generate("Straight Headwall", wall_height_ft="6")
        diff = barlist_diff(base, taller)
        by_rule = {c["source_rule"]: c for c in diff["changed"]}
        # The vertical wall bar is H + F + 7". Raising the wall 12" grows it 14",
        # because the footing F thickens 12" -> 14" at the taller wall as well.
        # That second-order cascade is precisely what Ray exists to explain, so
        # pin it: 79" -> 93".
        vw = by_rule["rule_hw_vert_wall"]
        assert vw["fields"]["length_in"] == {"old": 79.0, "new": 93.0}
        # Bars that don't depend on height must not be reported as changed.
        assert "rule_hw_trans_footing" not in by_rule

    def test_size_switch_stays_one_bar(self):
        # Crossing the D89A height threshold moves the C-bar from #4 to #5. That
        # has to read as one bar changing size, not a removal plus an addition —
        # keying the diff on the (renumbered) mark would get this wrong.
        _, base, _ = _generate("Straight Headwall")
        _, taller, _ = _generate("Straight Headwall", wall_height_ft="6")
        diff = barlist_diff(base, taller)
        cb = next(c for c in diff["changed"] if c["source_rule"] == "rule_hw_c_bars")
        assert cb["fields"]["size"] == {"old": "#4", "new": "#5"}
        assert not any(r["source_rule"] == "rule_hw_c_bars" for r in diff["removed"])
        assert not any(a["source_rule"] == "rule_hw_c_bars" for a in diff["added"])

    def test_input_diff_reports_only_changed_fields(self):
        old = {"wall_height_ft": "5", "wall_width_ft": "8"}
        new = {"wall_height_ft": "6", "wall_width_ft": "8"}
        assert input_diff(old, new) == [
            {"field": "wall_height_ft", "old": "5", "new": "6"},
        ]

    def test_diff_prompt_carries_both_traces(self):
        old_raw, old_bars, old_lines = _generate("G2 Inlet")
        new_raw, new_bars, new_lines = _generate("G2 Inlet", wall_height_ft="8")
        system, user = build_diff_prompt(
            "G2 Inlet", old_raw, new_raw, old_bars, new_bars, old_lines, new_lines,
        )
        assert "Engine source code" in system
        assert "Previous computation trace" in user
        assert "New computation trace" in user
        assert "Bars that moved" in user
