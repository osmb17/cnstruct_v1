"""
Tests for the cut plan: the bundle-aware optimizer and the API layer on top.

The shear stacks several 60' stock bars and cuts them in ONE stroke, so every
bar in a bundle gets an identical pattern and the unit of work is a LOAD, not a
bar. Bars per bundle is size-dependent (BUNDLE_CAPACITY).

The load-bearing property is the optimality claim: `is_minimal` is shown to the
shop as "fewest possible", so the lower bound must never exceed a genuinely
achievable plan.
"""
from __future__ import annotations

import itertools

import pytest

from vistadetail.engine.cut_optimizer import (
    BUNDLE_CAPACITY,
    CutRequest,
    _lower_bound_bars,
    _lp_lower_bound,
    _solve_dual_lp,
    optimize_bundles,
)
from vistadetail.engine.schema import BarRow

U = 8  # internal resolution: eighths of an inch


# ---------------------------------------------------------------------------
# Correctness invariants
# ---------------------------------------------------------------------------

class TestBundleInvariants:
    def test_every_piece_is_produced_exactly_once(self):
        reqs = [
            CutRequest("#5", 165.0, 12),
            CutRequest("#5", 85.5, 26),
            CutRequest("#4", 48.0, 40),
        ]
        plan = optimize_bundles(reqs)
        made: dict[tuple[str, float], int] = {}
        for size, bars in plan.by_size.items():
            for b in bars:
                for c in b.cuts:
                    made[(size, c)] = made.get((size, c), 0) + 1
        assert made == {("#5", 165.0): 12, ("#5", 85.5): 26, ("#4", 48.0): 40}

    def test_no_bar_exceeds_stock(self):
        reqs = [CutRequest("#6", 53.0, 37), CutRequest("#6", 91.5, 22)]
        plan = optimize_bundles(reqs, stock_len_ft=60.0, kerf_in=0.0)
        for b in plan.by_size["#6"]:
            assert sum(b.cuts) <= 720.0 + 1e-9
            assert b.waste_in >= -1e-9

    def test_duplicate_lengths_across_tags_merge(self):
        plan = optimize_bundles([CutRequest("#4", 36.0, 10), CutRequest("#4", 36.0, 10)])
        assert sum(len(b.cuts) for b in plan.by_size["#4"]) == 20

    def test_piece_longer_than_stock_is_rejected(self):
        with pytest.raises(ValueError, match="splice"):
            optimize_bundles([CutRequest("#5", 800.0, 1)], stock_len_ft=60.0)

    def test_empty_and_degenerate_requests_drop_out(self):
        assert optimize_bundles([]).by_size == {}
        assert optimize_bundles([CutRequest("#5", 0.0, 5)]).by_size == {}
        assert optimize_bundles([CutRequest("#5", 24.0, 0)]).by_size == {}

    def test_deterministic(self):
        reqs = [CutRequest("#6", 53.0, 37), CutRequest("#6", 91.5, 22), CutRequest("#6", 17.0, 61)]
        sigs = {
            tuple(sorted(b.pattern_key() for b in optimize_bundles(reqs).by_size["#6"]))
            for _ in range(4)
        }
        assert len(sigs) == 1


class TestKerf:
    def test_n_pieces_are_charged_n_minus_1_kerfs(self):
        """3 x 240" fits a 720" bar with no kerf, and does not with a 1/8" saw."""
        reqs = [CutRequest("#5", 240.0, 3)]
        shear = optimize_bundles(reqs, kerf_in=0.0)
        assert len(shear.by_size["#5"]) == 1
        assert shear.by_size["#5"][0].waste_in == pytest.approx(0.0)

        saw = optimize_bundles(reqs, kerf_in=0.125)   # 720 + 2 kerfs > 720
        assert len(saw.by_size["#5"]) == 2
        assert sum(len(b.cuts) for b in saw.by_size["#5"]) == 3

    def test_single_piece_is_charged_no_kerf(self):
        plan = optimize_bundles([CutRequest("#5", 720.0, 2)], kerf_in=0.125)
        assert len(plan.by_size["#5"]) == 2
        assert all(b.waste_in == pytest.approx(0.0) for b in plan.by_size["#5"])


# ---------------------------------------------------------------------------
# Bundling — the reporting model
# ---------------------------------------------------------------------------

class TestBundles:
    def test_loads_split_at_capacity(self):
        """940 x 3'-0" of #3 packs 20 per bar = 47 bars; cap 30 => 30 + 17."""
        plan = optimize_bundles([CutRequest("#3", 36.0, 940)])
        assert len(plan.by_size["#3"]) == 47
        assert len(plan.patterns("#3")) == 1
        assert [l.bars for l in plan.bundle_loads("#3")] == [30, 17]

    @pytest.mark.parametrize("size", list(BUNDLE_CAPACITY))
    def test_no_load_exceeds_capacity_for_any_size(self, size):
        plan = optimize_bundles([CutRequest(size, 36.0, 400)])
        cap = BUNDLE_CAPACITY[size]
        loads = plan.bundle_loads(size)
        assert loads
        assert all(1 <= l.bars <= cap for l in loads)
        assert sum(l.bars for l in loads) == len(plan.by_size[size])

    def test_unknown_size_falls_back_without_dividing_by_zero(self):
        plan = optimize_bundles([CutRequest("#14", 36.0, 5)])
        loads = plan.bundle_loads("#14")
        assert sum(l.bars for l in loads) == len(plan.by_size["#14"])

    def test_to_rows_does_not_truncate_long_patterns(self):
        """A pattern with 40 cuts must survive; the old exporter sliced at 5."""
        plan = optimize_bundles([CutRequest("#3", 17.0, 42)])
        rows = plan.to_rows()
        assert rows[0][0] == "Size"
        assert all(len(r) == len(rows[0]) for r in rows)
        pieces_col = rows[0].index("Pieces")
        assert sum(r[pieces_col] for r in rows[1:]) == 42


# ---------------------------------------------------------------------------
# The optimality claim
# ---------------------------------------------------------------------------

def _exact_min_bars(lengths, demands, stock):
    """Brute-force minimum stock bars, by BFS over remaining-demand states."""
    n = len(lengths)
    ranges = [range(min(demands[i], int(stock // lengths[i])) + 1) for i in range(n)]
    pats = [
        c for c in itertools.product(*ranges)
        if any(c) and sum(c[i] * lengths[i] for i in range(n)) <= stock
    ]
    frontier, seen, depth = [tuple(demands)], {tuple(demands)}, 0
    while frontier and depth < 30:
        depth += 1
        nxt = []
        for state in frontier:
            for p in pats:
                new = tuple(max(0, state[i] - p[i]) for i in range(n))
                if new == state or new in seen:
                    continue
                if not any(new):
                    return depth
                seen.add(new)
                nxt.append(new)
        frontier = nxt
    return None


class TestLowerBound:
    """A bound is a floor. It may be unreachable, but it must NEVER exceed a
    plan that is actually achievable — that would make "fewest possible" a lie."""

    CASES = [
        ([72.0], [12], 240.0),
        ([60.0, 40.0], [4, 5], 120.0),
        ([55.0, 45.0, 25.0], [3, 3, 4], 120.0),
        ([70.0, 65.0], [3, 3], 120.0),          # both over half: one per bar
        ([36.0], [20], 720.0),                  # divides exactly
        ([180.5, 96.0], [6, 7], 720.0),
    ]

    @pytest.mark.parametrize("lengths,demands,stock", CASES)
    def test_bound_never_exceeds_the_true_optimum(self, lengths, demands, stock):
        reqs = [CutRequest("#5", l, d) for l, d in zip(lengths, demands)]
        plan = optimize_bundles(reqs, stock_len_ft=stock / 12.0, kerf_in=0.0)
        opt = _exact_min_bars(lengths, demands, stock)
        assert opt is not None
        assert plan.lower_bound["#5"] <= opt
        assert len(plan.by_size["#5"]) == opt      # and the solver reaches it

    def test_is_minimal_only_when_the_floor_is_reached(self):
        plan = optimize_bundles([CutRequest("#3", 36.0, 940)])
        assert plan.lower_bound["#3"] == 47
        assert plan.is_material_optimal("#3")

    def test_cardinality_bound_beats_the_material_bound(self):
        """108 x 180.5" fit 3 to a 720" bar, so 36 bars is forced even though
        the material only accounts for 30.9 bars."""
        pieces = [int(round(180.5 * U))] * 108 + [int(round(36.0 * U))] * 77
        assert _lower_bound_bars(pieces, 720 * U) == 36

    def test_lp_bound_matches_a_hand_derived_optimum(self):
        """For [180.5, 96] every maximal pattern has b = 7 - 2a, so the LP
        optimum is 190/7 = 27.14 and the integer optimum is 28."""
        lens_u = [int(round(180.5 * U)), int(round(96.0 * U))]
        assert _lp_lower_bound(lens_u, [60, 70], 720 * U) == 28
        y = _solve_dual_lp([[3, 1], [2, 3], [1, 5], [0, 7]], [60, 70], 2)
        assert y[0] == pytest.approx(2 / 7, abs=1e-6)
        assert y[1] == pytest.approx(1 / 7, abs=1e-6)


# ---------------------------------------------------------------------------
# API layer
# ---------------------------------------------------------------------------

pytest.importorskip("fastapi", reason="API deps not installed")

from api.main import CutPlanRequest, cut_plan as _cut_plan_route, export_cutplan as _export_cutplan_route  # noqa: E402
from functools import partial

# Direct route calls explicitly supply the local authenticated identity.
cut_plan = partial(_cut_plan_route, user=None)
export_cutplan = partial(_export_cutplan_route, user=None)
from api.serializers import bar_row_to_dict, cut_plan_to_dict  # noqa: E402


def _req(bars: list[BarRow], **kw) -> CutPlanRequest:
    from api import classic_evidence
    source = classic_evidence.snapshot(None, "Straight Headwall", {}, bars)
    return CutPlanRequest(
        template="Straight Headwall",
        source_run_id=source["id"], source_input_revision=source["source_input_revision"],
        bars=[{**bar_row_to_dict(b), "source_row_id": rid} for rid, b in zip(source["rows"], bars)],
        **kw,
    )


class TestCutPlanRoute:
    @pytest.fixture(autouse=True)
    def isolated_bank(self, monkeypatch, tmp_path):
        from api import history, db
        monkeypatch.setattr(history, "_DB_PATH", tmp_path / "history.db")
        monkeypatch.setattr(db, "HAS_DB", False)

    def test_returns_a_plan_for_client_supplied_rows(self):
        out = cut_plan(_req([
            BarRow(mark="A", size="#3", qty=940, length_in=36.0),
        ]))
        assert out["stock_len_ft"] == 60.0
        assert out["total_bars"] == 47
        assert out["total_loads"] == 2
        size = out["sizes"][0]
        assert size["size"] == "#3"
        assert size["bundle_capacity"] == 30
        assert size["known_capacity"] is True
        assert size["is_minimal"] is True
        assert [l["bars"] for l in size["loads"]] == [30, 17]
        # 20 strokes on a 30-bar stack yields 600 pieces, not 20.
        assert size["loads"][0]["cut_items"] == [
            {"length_in": 36.0, "length": "3'-0\"", "cuts": 20, "pieces": 600}
        ]

    def test_pieces_round_trip_to_the_requested_quantity(self):
        out = cut_plan(_req([
            BarRow(mark="A", size="#5", qty=26, length_in=85.5),
            BarRow(mark="B", size="#5", qty=12, length_in=165.0),
        ]))
        size = out["sizes"][0]
        assert size["pieces"] == 38
        assert sum(l["pieces"] for l in size["loads"]) == 38

    def test_zero_qty_and_zero_length_rows_are_not_cuttable(self):
        with pytest.raises(Exception) as exc:
            cut_plan(_req([BarRow(mark="A", size="#5", qty=0, length_in=0.0)]))
        assert getattr(exc.value, "status_code", None) == 422

    def test_over_length_piece_is_a_client_error_not_a_500(self):
        with pytest.raises(Exception) as exc:
            cut_plan(_req([BarRow(mark="A", size="#5", qty=1, length_in=800.0)]))
        assert getattr(exc.value, "status_code", None) == 400
        assert "splice" in str(exc.value.detail)

    def test_bad_stock_and_kerf_are_rejected(self):
        rows = [BarRow(mark="A", size="#5", qty=2, length_in=48.0)]
        for kw in ({"stock_len_ft": 0.0}, {"kerf_in": -1.0}):
            with pytest.raises(Exception) as exc:
                cut_plan(_req(rows, **kw))
            assert getattr(exc.value, "status_code", None) == 422

    def test_csv_export_is_a_download_with_every_load(self):
        res = export_cutplan(_req([BarRow(mark="A", size="#3", qty=940, length_in=36.0)]))
        body = res.body.decode()
        assert "cutplan.csv" in res.headers["content-disposition"]
        lines = [l for l in body.splitlines() if l.strip()]
        assert lines[0].startswith("Size,Load,Bars")
        assert len(lines) == 3          # header + 2 loads


from api.main import (  # noqa: E402
    CutTagIn,
    CutTagsRequest,
    cut_plan_tags,
    export_cutplan_tags,
)


def _tags(*rows, **kw) -> CutTagsRequest:
    return CutTagsRequest(tags=[CutTagIn(**r) for r in rows], **kw)


class TestTagCutPlan:
    """The standalone Cut Plan mode: numbers typed straight off the tags."""

    def test_lengths_parse_as_feet_inches_not_decimal_feet(self):
        """'5-6' is 5'-6" = 66", not 5.6 feet. 10 per 720" bar, not 12."""
        out = cut_plan_tags(_tags({"size": "#5", "length": "5-6", "qty": 10}))
        load = out["sizes"][0]["loads"][0]
        assert load["cut_items"] == [
            {"length_in": 66.0, "length": "5'-6\"", "cuts": 10, "pieces": 10}
        ]
        assert out["total_bars"] == 1

    def test_fractional_inches_survive(self):
        out = cut_plan_tags(_tags({"size": "#5", "length": "5'-11 3/8\"", "qty": 4}))
        assert out["sizes"][0]["loads"][0]["cut_items"][0]["length"] == "5'-11 3/8\""

    def test_several_sizes_are_planned_independently(self):
        out = cut_plan_tags(_tags(
            {"size": "#5", "length": "5-6", "qty": 40},
            {"size": "#3", "length": "3-0", "qty": 940},
        ))
        by_size = {s["size"]: s for s in out["sizes"]}
        assert by_size["#3"]["bars"] == 47
        assert [l["bars"] for l in by_size["#3"]["loads"]] == [30, 17]
        assert by_size["#5"]["bundle_capacity"] == 20

    def test_duplicate_tags_of_the_same_length_merge(self):
        out = cut_plan_tags(_tags(
            {"mark": "A", "size": "#4", "length": "3-0", "qty": 10},
            {"mark": "B", "size": "#4", "length": "3-0", "qty": 10},
        ))
        assert out["sizes"][0]["pieces"] == 20

    @pytest.mark.parametrize("row,fragment", [
        ({"size": "", "length": "5-6", "qty": 2}, "missing bar size"),
        ({"size": "#5", "length": "zzz", "qty": 2}, "unparseable length"),
        ({"size": "#5", "length": "5-6", "qty": 0}, "quantity must be"),
    ])
    def test_bad_rows_reject_the_request_rather_than_being_dropped(self, row, fragment):
        with pytest.raises(Exception) as exc:
            cut_plan_tags(_tags(row))
        assert getattr(exc.value, "status_code", None) == 422
        assert fragment in str(exc.value.detail)

    def test_every_bad_row_is_named_not_just_the_first(self):
        with pytest.raises(Exception) as exc:
            cut_plan_tags(_tags(
                {"mark": "T1", "size": "", "length": "5-6", "qty": 2},
                {"mark": "T2", "size": "#5", "length": "", "qty": 2},
            ))
        detail = str(exc.value.detail)
        assert "T1" in detail and "T2" in detail

    def test_empty_tag_list_is_rejected(self):
        with pytest.raises(Exception) as exc:
            cut_plan_tags(_tags())
        assert getattr(exc.value, "status_code", None) == 422

    def test_over_length_piece_is_400_with_a_usable_message(self):
        with pytest.raises(Exception) as exc:
            cut_plan_tags(_tags({"size": "#5", "length": "70-0", "qty": 1}))
        assert getattr(exc.value, "status_code", None) == 400
        assert "splice" in str(exc.value.detail)

    def test_stock_length_is_honoured(self):
        out = cut_plan_tags(_tags({"size": "#5", "length": "10-0", "qty": 4}, stock_len_ft=20.0))
        assert out["stock_len_ft"] == 20.0
        assert out["total_bars"] == 2      # 2 x 10' per 20' bar

    def test_kerf_is_honoured(self):
        rows = {"size": "#5", "length": "20-0", "qty": 3}
        assert cut_plan_tags(_tags(rows))["total_bars"] == 1
        assert cut_plan_tags(_tags(rows, kerf_in=0.125))["total_bars"] == 2

    def test_csv_export_of_typed_tags(self):
        res = export_cutplan_tags(_tags({"size": "#3", "length": "3-0", "qty": 940}))
        assert res.headers["content-disposition"] == 'attachment; filename="cut_plan.csv"'
        lines = [l for l in res.body.decode().splitlines() if l.strip()]
        assert lines[0].startswith("Size,Load,Bars")
        assert len(lines) == 3


class TestCutPlanSerializer:
    def test_empty_plan_serializes_without_crashing(self):
        out = cut_plan_to_dict(optimize_bundles([]))
        assert out["sizes"] == []
        assert out["total_bars"] == 0
        assert out["total_loads"] == 0

    def test_drop_and_weight_are_reported(self):
        plan = optimize_bundles([CutRequest("#5", 165.0, 12)])
        out = cut_plan_to_dict(plan, stock_len_ft=60.0, kerf_in=0.0)
        assert out["total_weight_lb"] > 0
        assert out["scrap_weight_lb"] >= 0
        assert out["sizes"][0]["drop"].endswith('"')


class TestRemnantThreshold:
    """Leftover over 1'-0" goes back on the rack as stock. Only shorter than
    that is genuinely thrown away (Dane, 2026-08-01). The distinction changes
    the headline number, not the cut."""

    def test_long_leftover_is_a_remnant_not_waste(self):
        # 120 x 4'-6" of #5: the leftovers are 1'-6" and 46'-6", both usable.
        plan = optimize_bundles([CutRequest("#5", 54.0, 120)])
        assert plan.total_waste_in()["#5"] == pytest.approx(0.0)
        assert plan.total_remnant_in()["#5"] > 0
        assert plan.scrap_weight_lb() == 0.0
        assert plan.remnant_weight_lb() > 0
        assert plan.waste_pct()["#5"] == 0.0

    def test_short_leftover_is_waste(self):
        # 719" from a 720" bar leaves 1" — under the threshold, so scrap.
        plan = optimize_bundles([CutRequest("#5", 719.0, 1)])
        assert plan.total_waste_in()["#5"] == pytest.approx(1.0)
        assert plan.total_remnant_in()["#5"] == pytest.approx(0.0)
        assert plan.scrap_weight_lb() > 0
        assert plan.remnant_weight_lb() == 0.0

    def test_exactly_one_foot_is_waste_not_a_remnant(self):
        """The rule is "one foot and under", so 12" itself is scrap."""
        plan = optimize_bundles([CutRequest("#5", 708.0, 1)])   # 720 - 12
        assert plan.total_waste_in()["#5"] == pytest.approx(12.0)
        assert plan.total_remnant_in()["#5"] == pytest.approx(0.0)

    def test_just_over_a_foot_returns_to_the_rack(self):
        plan = optimize_bundles([CutRequest("#5", 707.0, 1)])   # 13" left
        assert plan.total_waste_in()["#5"] == pytest.approx(0.0)
        assert plan.total_remnant_in()["#5"] == pytest.approx(13.0)

    def test_leftover_splits_into_waste_plus_remnant(self):
        plan = optimize_bundles([
            CutRequest("#5", 719.0, 1),    # 1" waste
            CutRequest("#5", 700.0, 1),    # 20" remnant
        ])
        total = sum(b.waste_in for b in plan.by_size["#5"])
        assert plan.total_leftover_in()["#5"] == pytest.approx(total)
        assert (plan.total_waste_in()["#5"] + plan.total_remnant_in()["#5"]
                == pytest.approx(total))

    def test_threshold_is_configurable(self):
        """A shop that keeps nothing under 5' gets a different split."""
        plan = optimize_bundles([CutRequest("#5", 683.0, 1)], remnant_min_in=60.0)
        assert plan.total_waste_in()["#5"] == pytest.approx(37.0)
        assert plan.total_remnant_in()["#5"] == pytest.approx(0.0)

    def test_api_reports_both_numbers(self):
        out = cut_plan_tags(_tags({"size": "#5", "length": "4-6", "qty": 120}))
        assert out["remnant_min_in"] == 12.0
        assert out["scrap_weight_lb"] == 0.0
        assert out["remnant_weight_lb"] > 0
        size = out["sizes"][0]
        assert size["waste_in"] == pytest.approx(0.0)
        assert size["remnant_in"] > 0
        assert all(l["is_remnant"] for l in size["loads"])

    def test_csv_marks_returnable_leftovers(self):
        res = export_cutplan_tags(_tags({"size": "#5", "length": "4-6", "qty": 120}))
        lines = [l for l in res.body.decode().splitlines() if l.strip()]
        assert "Returnable" in lines[0]
        assert all(",yes," in l for l in lines[1:])


class TestScrapObjective:
    """Among plans tied on bar count, prefer the one that bins less steel.

    Total leftover is fixed once bar count is (stock x bars - demand), so this
    never trades material — it moves leftover out of the (0, 12"] window where
    it is thrown away, into a zero remainder or a returnable remnant.
    """

    # remnant_min_in=0 makes every leftover a "remnant", so the scrap term is
    # always 0 and the solver falls back to its old scrap-blind tie-break.
    CASES = [
        [CutRequest("#5", 54.0, 120), CutRequest("#5", 103.0, 40)],
        [CutRequest("#4", 127.5, 61), CutRequest("#4", 66.0, 44)],
        [CutRequest("#6", 53.0, 37), CutRequest("#6", 91.5, 22), CutRequest("#6", 17.0, 61)],
        [CutRequest("#3", 44.0, 90), CutRequest("#3", 71.5, 33), CutRequest("#3", 23.0, 18)],
    ]

    @staticmethod
    def _scrap(plan, size):
        return sum(b.waste_in for b in plan.by_size[size]
                   if b.waste_in <= plan.remnant_min_in)

    @pytest.mark.parametrize("reqs", CASES)
    def test_bar_count_never_regresses(self, reqs):
        """Bars are the primary objective. A foot of scrap saved is never worth
        a whole extra 60' bar, so this must hold on every instance."""
        aware = optimize_bundles(reqs)
        blind = optimize_bundles(reqs, remnant_min_in=0.0)
        for size in aware.by_size:
            assert len(aware.by_size[size]) == len(blind.by_size[size])

    @pytest.mark.parametrize("reqs", CASES)
    def test_scrap_is_never_worse(self, reqs):
        aware = optimize_bundles(reqs)
        blind = optimize_bundles(reqs, remnant_min_in=0.0)
        for size in aware.by_size:
            a = self._scrap(aware, size)
            b = sum(x.waste_in for x in blind.by_size[size]
                    if x.waste_in <= aware.remnant_min_in)
            assert a <= b + 1e-9

    @pytest.mark.parametrize("reqs", CASES)
    def test_demand_still_exactly_met(self, reqs):
        """The tie-break must not quietly change what gets produced."""
        plan = optimize_bundles(reqs)
        made: dict[tuple[str, float], int] = {}
        for size, bars in plan.by_size.items():
            for b in bars:
                for c in b.cuts:
                    made[(size, c)] = made.get((size, c), 0) + 1
        want: dict[tuple[str, float], int] = {}
        for r in reqs:
            want[(r.size, r.length_in)] = want.get((r.size, r.length_in), 0) + r.qty
        assert made == want

    def test_total_leftover_is_unchanged_only_its_split_moves(self):
        """Proves the tie-break is a redistribution, not a material saving."""
        reqs = self.CASES[0]
        aware = optimize_bundles(reqs)
        blind = optimize_bundles(reqs, remnant_min_in=0.0)
        for size in aware.by_size:
            assert (aware.total_leftover_in()[size]
                    == pytest.approx(blind.total_leftover_in()[size]))

    def test_still_deterministic(self):
        reqs = self.CASES[2]
        sigs = {
            tuple(sorted(b.pattern_key() for b in optimize_bundles(reqs).by_size["#6"]))
            for _ in range(4)
        }
        assert len(sigs) == 1
