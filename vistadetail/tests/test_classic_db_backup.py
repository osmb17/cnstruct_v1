"""The Classic database backup: the parts that decide whether a saved copy is
trusted. The server steps (dump, restore drill) need Postgres and are proven by
running the tool; these tests pin the file format and the checks on it."""
import base64
import datetime as dt
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "classic_db_backup", Path(__file__).resolve().parents[2] / "tools" / "classic_db_backup.py")
bk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bk)


def _dump(rows):
    lines = sorted(bk.row_line(r) for r in rows)
    return {"format": bk.FORMAT, "tables": {"runs": {
        "columns": ["id", "saved_at", "payload", "blob"], "types": ["text", "timestamp with time zone", "jsonb", "bytea"],
        "rows": [json.loads(ln) for ln in lines], "count": len(lines), "sha256": bk.table_digest(lines)}}}


ROWS = [
    ["r1", dt.datetime(2026, 11, 19, 12, 0, tzinfo=dt.timezone.utc), {"bars": [{"qty": 2, "len": 51.0}]}, b"\x00\xffPDF"],
    ["r2", None, ["a", {"b": None}], None],
    ["r3", dt.datetime(2026, 1, 2, 3, 4, 5, 678900, tzinfo=dt.timezone.utc), "a jsonb string", memoryview(b"x")],
]


def test_values_keep_their_type_through_the_file():
    line = json.loads(bk.row_line(ROWS[0]))
    assert line[0] == "r1"
    assert line[1] == {"__t": "ts", "v": "2026-11-19T12:00:00+00:00"}
    assert line[2] == {"__t": "json", "v": {"bars": [{"qty": 2, "len": 51.0}]}}
    assert base64.b64decode(line[3]["v"]) == b"\x00\xffPDF"
    assert json.loads(bk.row_line(ROWS[1])) == ["r2", None, {"__t": "json", "v": ["a", {"b": None}]}, None]
    assert json.loads(bk.row_line([float("inf")]))[0]["__t"] == "float"      # never an invalid JSON number


def test_a_sound_dump_verifies_and_its_summary_holds_no_row_content():
    d = _dump(ROWS)
    assert bk.verify_dump(d) == []
    s = bk.summary(d)
    assert s == {"runs": {"rows": 3, "sha256": d["tables"]["runs"]["sha256"][:16]}}
    assert "bars" not in json.dumps(s)


@pytest.mark.parametrize("damage", ["edit a value", "drop a row", "add a row", "wrong format"])
def test_any_damage_to_a_saved_dump_is_reported(damage):
    d = _dump(ROWS)
    t = d["tables"]["runs"]
    if damage == "edit a value":
        t["rows"][0][0] = "r1-changed"
    elif damage == "drop a row":
        t["rows"].pop()
    elif damage == "add a row":
        t["rows"].append(["r9", None, None, None])
    else:
        d["format"] = 99
    assert bk.verify_dump(d)


def test_the_digest_does_not_depend_on_row_or_key_order():
    a = _dump(ROWS)
    b = _dump([ROWS[2], ROWS[0], ["r2", None, ["a", {"b": None}], None]])
    assert a["tables"]["runs"]["sha256"] == b["tables"]["runs"]["sha256"]
    one = bk.row_line([{"y": 1, "x": 2}])
    two = bk.row_line([{"x": 2, "y": 1}])
    assert one == two


def test_the_dump_packs_and_unpacks_for_the_trip_to_the_server():
    d = _dump(ROWS)
    assert bk._unpack(bk._pack(d)) == d


def test_only_the_expected_commands_exist():
    with pytest.raises(SystemExit):
        bk.main(["delete"])                                  # nothing here can delete a backup
