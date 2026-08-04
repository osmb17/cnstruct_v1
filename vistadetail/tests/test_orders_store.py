"""
Tests for the contractor order intake (api/orders.py + api/history.py).

The public order link lets a contractor submit a template's filled-out
questionnaire into the owner's in-app inbox. The normalizer must reject
contactless or oversized submissions and drop unknown input keys; the link
token must be stable until rotated (and the old token dead after); and the
SQLite store must round-trip an order without touching the user's real
history.db (the tests point _DB_PATH at a temp file).
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="API deps not installed")

from api import orders  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from vistadetail.engine.templates import TEMPLATE_REGISTRY  # noqa: E402

TEMPLATE = TEMPLATE_REGISTRY["Straight Headwall"]


def _contact(**overrides) -> dict:
    base = {"name": "Sam Rios", "company": "Rios Concrete", "email": "sam@rios.example", "phone": ""}
    base.update(overrides)
    return base


class TestNormalizeOrder:
    def test_keeps_known_inputs_and_canonical_template(self):
        field = TEMPLATE.inputs[0].name
        order = orders.normalize_order(
            TEMPLATE, {field: "5'-6\"", "not_a_field": "x"}, _contact(),
            project="Route 66 widening", notes="need it Friday",
        )
        assert order["template"] == TEMPLATE.name
        assert order["inputs"] == {field: "5'-6\""}
        assert order["contact_name"] == "Sam Rios"
        assert order["project"] == "Route 66 widening"

    def test_requires_a_name(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {}, _contact(name=""), "", "")
        assert exc.value.status_code == 422

    def test_requires_email_or_phone(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {}, _contact(email="", phone=""), "", "")
        assert exc.value.status_code == 422
        # Phone alone is enough.
        order = orders.normalize_order(
            TEMPLATE, {}, _contact(email="", phone="555-0100"), "", "")
        assert order["phone"] == "555-0100"

    def test_rejects_oversized_notes(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {}, _contact(), "", "x" * 4001)
        assert exc.value.status_code == 422

    def test_rejects_oversized_input_value(self):
        field = TEMPLATE.inputs[0].name
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {field: "9" * 201}, _contact(), "", "")
        assert exc.value.status_code == 422

    def test_rejects_non_scalar_input_value(self):
        field = TEMPLATE.inputs[0].name
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {field: ["5", "6"]}, _contact(), "", "")
        assert exc.value.status_code == 422


@pytest.fixture()
def store(tmp_path, monkeypatch):
    from api import history
    monkeypatch.setattr(history, "_DB_PATH", tmp_path / "test_history.db")
    return history


class TestOrderLinks:
    def test_default_link_created_once_and_resolves(self, store):
        links = orders.list_links(None)
        assert len(links) == 1 and links[0]["label"] == ""
        assert orders.list_links(None) == links          # stable across calls
        assert orders.resolve_link(links[0]["token"]) == (True, None, "")

    def test_named_links_resolve_with_their_label(self, store):
        orders.list_links(None)                           # seed the default
        links = orders.create_link(None, "Rios Concrete")
        assert [l["label"] for l in links] == ["", "Rios Concrete"]
        named = links[1]
        assert orders.resolve_link(named["token"]) == (True, None, "Rios Concrete")

    def test_deleting_a_link_kills_only_that_url(self, store):
        default = orders.list_links(None)[0]
        named = orders.create_link(None, "Acme GC")[-1]
        assert orders.delete_link(None, named["id"]) is True
        assert orders.resolve_link(named["token"]) == (False, None, "")
        assert orders.resolve_link(default["token"]) == (True, None, "")
        assert orders.delete_link(None, 999) is False

    def test_rejects_overlong_label(self, store):
        with pytest.raises(HTTPException) as exc:
            orders.create_link(None, "x" * 61)
        assert exc.value.status_code == 422

    def test_unknown_and_absurd_tokens_do_not_resolve(self, store):
        orders.list_links(None)  # a link exists, but these aren't it
        assert orders.resolve_link("nope") == (False, None, "")
        assert orders.resolve_link("") == (False, None, "")
        assert orders.resolve_link("x" * 65) == (False, None, "")


class TestSqliteOrderStore:
    def _sample(self) -> dict:
        return orders.normalize_order(
            TEMPLATE, {TEMPLATE.inputs[0].name: "5'-6\""}, _contact(),
            project="SR-99 offramp", notes="call before delivery",
        )

    def test_roundtrip_submit_list_load_delete(self, store):
        oid = orders.save(None, self._sample())

        entries = orders.list_orders(None)
        assert len(entries) == 1
        assert entries[0]["id"] == oid
        assert entries[0]["status"] == "new"
        assert entries[0]["template"] == TEMPLATE.name
        assert entries[0]["contact_name"] == "Sam Rios"

        loaded = orders.load_order(None, oid)
        assert loaded is not None
        assert loaded["inputs"] == {TEMPLATE.inputs[0].name: "5'-6\""}
        assert loaded["notes"] == "call before delivery"

        orders.delete_order(None, oid)
        assert orders.load_order(None, oid) is None
        assert orders.list_orders(None) == []

    def test_status_moves_and_rejects_unknown(self, store):
        oid = orders.save(None, self._sample())
        assert orders.set_status(None, oid, "opened") is True
        assert orders.load_order(None, oid)["status"] == "opened"
        assert orders.set_status(None, oid, "quoted") is True
        assert orders.set_status(None, oid, "done") is True
        with pytest.raises(HTTPException) as exc:
            orders.set_status(None, oid, "shipped")
        assert exc.value.status_code == 422
        assert orders.set_status(None, 999, "done") is False

    def test_summary_and_needed_by_round_trip(self, store):
        order = orders.normalize_order(
            TEMPLATE, {}, _contact(), "SR-99", "", needed_by="2026-08-15")
        order["link_label"] = "Rios Concrete"
        order["total_weight_lb"] = 1234.5
        order["total_bars"] = 293
        order["mark_count"] = 11
        oid = orders.save(None, order)

        entry = orders.list_orders(None)[0]
        assert entry["needed_by"] == "2026-08-15"
        assert entry["link_label"] == "Rios Concrete"
        assert entry["total_weight_lb"] == 1234.5
        assert entry["total_bars"] == 293
        assert orders.load_order(None, oid)["mark_count"] == 11


class TestSchemaMigrationDdl:
    """The boot migrator ALTERs manifest columns into existing tables.

    An added column must never carry PRIMARY KEY (Postgres forbids a second
    one, and a single failing ALTER rolls back the whole init transaction —
    the order_links PK move hit exactly this in production)."""

    def test_added_column_ddl_never_carries_primary_key(self):
        from api import db
        for table, cols in db.TABLES.items():
            for name, ddl in cols.items():
                assert "PRIMARY KEY" not in db.added_column_ddl(ddl), (
                    f"{table}.{name} would ALTER in a second primary key")

    def test_added_column_ddl_keeps_the_rest(self):
        from api import db
        assert db.added_column_ddl("BIGSERIAL PRIMARY KEY") == "BIGSERIAL"
        assert db.added_column_ddl("TEXT NOT NULL DEFAULT ''") == "TEXT NOT NULL DEFAULT ''"


class TestNeededByValidation:
    def test_accepts_date_and_blank(self):
        assert orders.normalize_order(
            TEMPLATE, {}, _contact(), "", "", needed_by="2026-08-15")["needed_by"] == "2026-08-15"
        assert orders.normalize_order(
            TEMPLATE, {}, _contact(), "", "")["needed_by"] == ""

    def test_rejects_non_dates(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {}, _contact(), "", "", needed_by="next week")
        assert exc.value.status_code == 422


class TestCaltransYear:
    def test_accepts_year_and_blank(self):
        order = orders.normalize_order(
            TEMPLATE, {}, _contact(), "", "", caltrans_year="2025")
        assert order["caltrans_year"] == "2025"
        assert orders.normalize_order(
            TEMPLATE, {}, _contact(), "", "")["caltrans_year"] == ""

    def test_rejects_non_years(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_order(TEMPLATE, {}, _contact(), "", "", caltrans_year="new")
        assert exc.value.status_code == 422

    def test_round_trips_through_the_store(self, store):
        oid = orders.save(None, orders.normalize_order(
            TEMPLATE, {}, _contact(), "", "", caltrans_year="2023"))
        assert orders.list_orders(None)[0]["caltrans_year"] == "2023"
        assert orders.load_order(None, oid)["caltrans_year"] == "2023"


class TestContractorQuestions:
    def test_every_key_is_a_registered_canonical_template(self):
        """A template rename must not silently orphan its contractor guidance."""
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        for name in orders.CONTRACTOR_QUESTIONS:
            assert name in TEMPLATE_REGISTRY, f"guidance keyed to unknown template {name!r}"

    def test_entries_are_non_empty_string_lists(self):
        for name, block in orders.CONTRACTOR_QUESTIONS.items():
            assert set(block) <= {"questions", "tips"}, name
            assert block.get("questions") or block.get("tips"), f"{name} has no content"
            for text in block.get("questions", []) + block.get("tips", []):
                assert isinstance(text, str) and text.strip(), name


import base64  # noqa: E402


def _pdf_payload(name: str = "plan.pdf", body: bytes = b"%PDF-1.4 fake sheet") -> dict:
    return {"name": name, "data": "data:application/pdf;base64," + base64.b64encode(body).decode()}


class TestNormalizeFiles:
    def test_accepts_pdf_and_sanitizes_name(self):
        files = orders.normalize_files([_pdf_payload("../../D72B sheet")])
        assert len(files) == 1
        assert files[0]["filename"] == "D72B sheet.pdf"   # basename, .pdf appended
        assert files[0]["content_type"] == "application/pdf"
        assert files[0]["data"].startswith(b"%PDF-")

    def test_empty_list_is_fine(self):
        assert orders.normalize_files([]) == []
        assert orders.normalize_files(None) == []

    def test_rejects_non_pdf_magic(self):
        payload = _pdf_payload("sheet.pdf", body=b"MZ not a pdf at all")
        with pytest.raises(HTTPException) as exc:
            orders.normalize_files([payload])
        assert exc.value.status_code == 422
        assert "not a PDF" in exc.value.detail

    def test_rejects_too_many_files(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_files([_pdf_payload() for _ in range(orders.MAX_FILES + 1)])
        assert exc.value.status_code == 422

    def test_rejects_oversized_file(self, monkeypatch):
        monkeypatch.setattr(orders, "MAX_FILE_BYTES", 64)
        with pytest.raises(HTTPException) as exc:
            orders.normalize_files([_pdf_payload(body=b"%PDF-" + b"x" * 100)])
        assert exc.value.status_code == 422
        assert "too large" in exc.value.detail

    def test_rejects_garbage_base64(self):
        with pytest.raises(HTTPException) as exc:
            orders.normalize_files([{"name": "x.pdf", "data": "data:application/pdf;base64,@@@"}])
        assert exc.value.status_code == 422


class TestOrderFilesStore:
    def _order_with_files(self) -> int:
        oid = orders.save(None, orders.normalize_order(
            TEMPLATE, {}, _contact(), "SR-99", ""))
        orders.save_files(None, oid, orders.normalize_files(
            [_pdf_payload("sheet1.pdf"), _pdf_payload("sheet2.pdf", b"%PDF-1.7 two")]))
        return oid

    def test_roundtrip_and_list_metadata(self, store):
        oid = self._order_with_files()

        listed = orders.list_files(None, oid)
        assert [f["filename"] for f in listed] == ["sheet1.pdf", "sheet2.pdf"]
        assert all(f["size_bytes"] > 0 for f in listed)

        # The inbox list carries the same metadata (never the bytes).
        entry = orders.list_orders(None)[0]
        assert [f["filename"] for f in entry["files"]] == ["sheet1.pdf", "sheet2.pdf"]

        filename, ctype, data = orders.load_file(None, listed[1]["id"])
        assert filename == "sheet2.pdf"
        assert ctype == "application/pdf"
        assert data == b"%PDF-1.7 two"

    def test_delete_order_removes_files(self, store):
        oid = self._order_with_files()
        fid = orders.list_files(None, oid)[0]["id"]
        orders.delete_order(None, oid)
        assert orders.list_files(None, oid) == []
        assert orders.load_file(None, fid) is None


class TestGInletMerge:
    """G1/G3/G4/G5/G6 are one picker entry ("G Inlet") with an inlet_type.

    Each type must still produce exactly the barlist its own template did, the
    retired names must keep resolving (with the type seeded back from the
    name), and every type must have its own drawing.
    """

    _CASES = {
        "G1": {"y_dim_ft": 6.5, "wall_thick_in": 6.0, "num_structures": 1},
        "G3": {"y_dim_ft": 6.5, "wall_thick_in": 6.0, "num_structures": 1},
        "G5": {"y_dim_ft": 5.0, "wall_thick_in": 8.0, "num_structures": 2},
        "G4": {"x_dim_ft": 4.0, "y_dim_ft": 4.0, "wall_thick_in": 9.0,
               "grate_type": "Type 24", "num_structures": 1},
        "G6": {"x_dim_ft": 6.0, "y_dim_ft": 5.0, "wall_thick_in": 9.0,
               "grate_type": "Type 18", "num_structures": 1},
    }

    @staticmethod
    def _rows(tpl, params):
        from vistadetail.engine.calculator import generate_barlist
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        raw = {f.name: params.get(f.name, f.default) for f in tpl.inputs}
        bars = generate_barlist(tpl, raw, ReasoningLogger(sheet=None), call_ai=False)
        return [(b.mark, b.size, b.qty, round(b.length_in, 2), b.shape, b.source_rule)
                for b in bars]

    @pytest.mark.parametrize("inlet_type", ["G1", "G3", "G4", "G5", "G6"])
    def test_merged_output_matches_the_retired_template(self, inlet_type):
        """The merge is a repackaging: not one bar may move."""
        import importlib
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        legacy = importlib.import_module(
            f"vistadetail.engine.templates.{inlet_type.lower()}_inlet").TEMPLATE
        params = self._CASES[inlet_type]
        assert self._rows(TEMPLATE_REGISTRY["G Inlet"],
                          dict(params, inlet_type=inlet_type)) == \
            self._rows(legacy, params)

    @pytest.mark.parametrize("inlet_type", ["G1", "G3", "G4", "G5", "G6"])
    def test_retired_name_resolves_and_seeds_its_type(self, inlet_type):
        """A saved "G3 Inlet" job must reopen as G3, not as the default G1."""
        from vistadetail.engine.templates import alias_seed_inputs, resolve_template
        name = f"{inlet_type} Inlet"
        assert resolve_template(name).name == "G Inlet"
        assert alias_seed_inputs(name, {})["inlet_type"] == inlet_type
        # An explicit input always wins over the name's implied type.
        assert alias_seed_inputs(name, {"inlet_type": "G5"})["inlet_type"] == "G5"

    def test_each_type_keeps_its_own_drawing(self):
        """Own diagram per type is the whole point of the type selector."""
        import matplotlib
        matplotlib.use("Agg")
        from web import diagram_gen
        seen = {}
        for inlet_type, params in self._CASES.items():
            png = diagram_gen.get_diagram_live(
                "G Inlet", dict(params, inlet_type=inlet_type))
            assert png, f"{inlet_type} has no 2D diagram"
            seen[inlet_type] = png
        assert len({bytes(p) for p in seen.values()}) == len(seen), \
            "two G types rendered the same drawing"

    def test_unknown_type_is_rejected_at_validation(self):
        """An unknown type must fail loudly (a 422 at the API), not silently
        generate some other type's barlist."""
        from vistadetail.engine.templates import TEMPLATE_REGISTRY
        with pytest.raises(ValueError, match="inlet_type"):
            self._rows(TEMPLATE_REGISTRY["G Inlet"],
                       dict(self._CASES["G1"], inlet_type="G9"))

    def test_dispatcher_itself_degrades_to_g1(self):
        """Defense in depth for callers that bypass field validation."""
        from vistadetail.engine.reasoning_logger import ReasoningLogger
        from vistadetail.engine.rules.g_type_inlet_rules import rule_g_inlet
        from vistadetail.engine.schema import Params
        log = ReasoningLogger(sheet=None)
        p = Params({"inlet_type": "G9", "y_dim_ft": 6.5, "wall_thick_in": 6.0,
                    "num_structures": 1})
        assert rule_g_inlet(p, log), "fallback should still produce bars"
