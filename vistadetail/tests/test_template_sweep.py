"""Invariant sweep across every registered template.

Dane's job#731216 email (2026-08-11) surfaced two bugs, and the sweep this
file automates surfaced four more. All six shared a shape: they only appear at
the edges of the input ranges, where nothing was being exercised. Gold-barlist
tests pin the nominal sizes Dane has actually sent us; this file walks each
template to its declared limits and asserts the things that must hold at ANY
size a user can dial in.

These are physical-possibility checks, not accuracy checks. They cannot tell
you a count is wrong (that needs a barlist from Dane). They can tell you the
engine emitted something no shop can fabricate: an empty row, a bar longer
than mill stock, a hoop with a negative diameter.

A template rejecting an edge value is not a failure here. ValueError from
parse_and_validate is the input bounds doing their job, and the sweep skips
that case.
"""

from __future__ import annotations

import contextlib
import io
import math

import pytest

from vistadetail.engine.calculator import generate_barlist, _MAX_STOCK_IN
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.templates import TEMPLATE_REGISTRY

_LEG_ATTRS = ("leg_a_in", "leg_b_in", "leg_c_in", "leg_d_in", "leg_e_in",
              "leg_f_in", "leg_g_in", "leg_j_in", "leg_k_in", "leg_o_in",
              "leg_r_in")


def _cases(template) -> list[tuple[str, dict]]:
    """Defaults, plus each numeric field pushed to its declared min and max."""
    cases: list[tuple[str, dict]] = [("defaults", {})]
    for f in template.inputs:
        if f.dtype not in (int, float):
            continue
        for edge in ("min", "max"):
            v = getattr(f, edge, None)
            if v is not None:
                cases.append((f"{f.name}={edge}({v})", {f.name: v}))
    return cases


def _run(template, overrides: dict):
    """Generate a barlist, or None when the inputs are legitimately rejected."""
    raw = template.input_defaults()
    raw.update(overrides)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return generate_barlist(template, raw, ReasoningLogger(sheet=None),
                                    call_ai=False)
    except ValueError:
        return None          # input bounds rejecting an edge value is correct


@pytest.mark.parametrize("name", sorted(TEMPLATE_REGISTRY))
class TestTemplateInvariants:
    """Every template, at defaults and at each numeric field's limits."""

    def test_no_empty_rows(self, name):
        """A row with no bars on it must never reach the barlist.

        G2 Expanded Inlet Top emitted one at H=2'-0" (a below-2ft course on a
        wall with nothing below 2ft) until the calculator started dropping
        them.
        """
        template = TEMPLATE_REGISTRY[name]
        for label, overrides in _cases(template):
            bars = _run(template, overrides)
            if bars is None:
                continue
            empty = [(b.mark, b.source_rule) for b in bars if b.qty <= 0]
            assert not empty, f"{name} [{label}] emitted empty row(s): {empty}"

    def test_no_negative_geometry(self, name):
        """No bar may carry a negative leg or a non-finite length.

        Circular Cage built a ring with leg B = -1" when the hole was smaller
        than twice the cover.
        """
        template = TEMPLATE_REGISTRY[name]
        for label, overrides in _cases(template):
            bars = _run(template, overrides)
            if bars is None:
                continue
            for b in bars:
                bad = {a: getattr(b, a) for a in _LEG_ATTRS
                       if getattr(b, a) is not None and getattr(b, a) < 0}
                assert not bad, f"{name} [{label}] mark {b.mark}: negative legs {bad}"
                assert b.length_in is None or math.isfinite(b.length_in), (
                    f"{name} [{label}] mark {b.mark}: length is {b.length_in}")

    def test_over_stock_bars_are_flagged(self, name):
        """A bar longer than 60'-0" cannot be made in one piece.

        Long structures legitimately want long bars (Box Culvert at a 200ft
        barrel), so the rule is not "never exceed stock" but "never exceed it
        silently" — the row has to carry the review flag that says it needs a
        lap splice.
        """
        template = TEMPLATE_REGISTRY[name]
        for label, overrides in _cases(template):
            bars = _run(template, overrides)
            if bars is None:
                continue
            for b in bars:
                if b.length_in is None or b.length_in <= _MAX_STOCK_IN:
                    continue
                assert "mill stock" in (b.review_flag or ""), (
                    f"{name} [{label}] mark {b.mark}: "
                    f"{b.length_in / 12:.1f}ft bar carries no stock-length flag")

    def test_structure_count_scales_every_row(self, name):
        """num_structures multiplies every quantity exactly.

        The bug Dane hit: rules multiplied on their own, so some rows came out
        at one unit and others lost bars to a ceil() applied after the
        multiply. Scaling is exact or it is broken.
        """
        template = TEMPLATE_REGISTRY[name]
        if not any(f.name == "num_structures" for f in template.inputs):
            pytest.skip(f"{name} has no num_structures input")
        one = _run(template, {"num_structures": 1})
        three = _run(template, {"num_structures": 3})
        assert one is not None and three is not None
        assert len(one) == len(three), f"{name}: row count changed with n"
        for a, b in zip(one, three):
            assert b.qty == a.qty * 3, (
                f"{name} mark {a.mark}: {a.qty} x 3 != {b.qty}")


# ── outside right-angle verticals must fit inside the wall ──────────────────
#
# The G2 outside right-angle bar runs a top leg along the deck and a vertical
# leg down the outside face.  The vertical leg used to be a flat 1.5 x L1, so
# on a short wall the engine happily emitted a leg taller than the wall it sits
# against.  Nothing else caught it: the bar is under mill stock, has positive
# legs and a real quantity, so every other sweep check passed it.  Waldo gave
# the rule on 2026-08-22 (D72B Section H-H) and it is now capped at H - 2".
#
# Only the L-shaped standard-G2 row carries its vertical leg as an explicit
# dimension.  The expanded box ships the same bar straight for field bending,
# so its cap is pinned by the unit tests in test_engine.py instead.

_RA_VERT_RULES = {"rule_g2_right_angle"}


@pytest.mark.parametrize("name", sorted(TEMPLATE_REGISTRY))
def test_right_angle_vertical_fits_in_wall(name):
    """A vertical leg may never be taller than the wall it runs down."""
    template = TEMPLATE_REGISTRY[name]
    if not any(f.name == "wall_height_ft" for f in template.inputs):
        pytest.skip(f"{name} has no wall_height_ft input")

    for label, overrides in _cases(template):
        bars = _run(template, overrides)
        if bars is None:
            continue
        raw = template.input_defaults()
        raw.update(overrides)
        h_in = float(raw["wall_height_ft"]) * 12.0
        for b in bars:
            if b.source_rule not in _RA_VERT_RULES or b.leg_b_in is None:
                continue
            assert b.leg_b_in <= h_in + 1e-6, (
                f"{name} [{label}] mark {b.mark}: vertical leg "
                f"{b.leg_b_in:.1f}\" exceeds wall height {h_in:.1f}\"")
