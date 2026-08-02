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


class TestOrderLink:
    def test_get_link_is_stable_until_rotated(self, store):
        token = orders.get_link(None)
        assert token and orders.get_link(None) == token
        assert orders.resolve_link(token) == (True, None)

        fresh = orders.rotate_link(None)
        assert fresh != token
        assert orders.resolve_link(token) == (False, None)   # old link is dead
        assert orders.resolve_link(fresh) == (True, None)

    def test_unknown_and_absurd_tokens_do_not_resolve(self, store):
        orders.get_link(None)  # a link exists, but these aren't it
        assert orders.resolve_link("nope") == (False, None)
        assert orders.resolve_link("") == (False, None)
        assert orders.resolve_link("x" * 65) == (False, None)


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
        assert orders.set_status(None, oid, "done") is True
        with pytest.raises(HTTPException) as exc:
            orders.set_status(None, oid, "shipped")
        assert exc.value.status_code == 422
        assert orders.set_status(None, 999, "done") is False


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
