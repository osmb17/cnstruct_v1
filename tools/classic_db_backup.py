"""Independent backup of the Classic (Caltrans Structures) database, with a restore drill.

The Classic database is Neon Postgres, reached only from the Fly app. Until
this script existed its only protection was whatever history Neon keeps. This
makes a copy that does not depend on Neon, checks it, and proves it restores.

    python tools/classic_db_backup.py backup --dest ~/VistaSteel/_private_backups/classic

What one run does:
  1. dump     on the server: every table in schema `public`, row by row, with
              each table's row count and SHA-256 digest (read in one snapshot);
  2. save     the dump on this machine (gzip, owner-only file);
  3. verify   re-read the saved file and recompute every count and digest;
  4. drill    send the saved file back to the server and restore it into a
              throwaway schema inside ONE transaction that is rolled back, then
              compare every table's count and digest with the dump. Nothing is
              left behind and no existing table is touched.

It needs `flyctl` signed in. The database address never leaves the server and
is never printed. Output and `backup_log.jsonl` hold table names, counts and
digests only, never row contents. Nothing here deletes a backup.

Restoring for real (documented, deliberately not automated): deploy the app so
it creates its tables (api/db.py init_db), then load the rows with
`python tools/classic_db_backup.py server-load < dump` on the server.

Exit 0 = saved, verified and drilled; 1 = a step failed (the report says which).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

APP = "cnstruct-api"
FORMAT = 1


# ── values: one lossless JSON form, used for the file and for the digests ─────
def encode(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date)):
        return {"__t": "ts", "v": value.isoformat()}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__t": "b64", "v": base64.b64encode(bytes(value)).decode()}
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        return {"__t": "float", "v": repr(value)}
    if isinstance(value, (dict, list)):
        return {"__t": "json", "v": value}          # a jsonb value, kept as it is
    return value                                      # None, bool, int, float, str


def row_line(row: List[Any]) -> str:
    return json.dumps([encode(v) for v in row], sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def table_digest(lines: List[str]) -> str:
    h = hashlib.sha256()
    for line in lines:
        h.update(line.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def verify_dump(dump: Dict[str, Any]) -> List[str]:
    """Problems found in a dump (an empty list = every table matches its manifest)."""
    problems = []
    if dump.get("format") != FORMAT:
        return ["unknown dump format %r" % dump.get("format")]
    for name, t in sorted(dump.get("tables", {}).items()):
        lines = [json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False) for r in t["rows"]]
        if len(lines) != t["count"]:
            problems.append("%s: %d rows in the file, manifest says %d" % (name, len(lines), t["count"]))
        elif table_digest(lines) != t["sha256"]:
            problems.append("%s: digest does not match the manifest" % name)
    return problems


def summary(dump: Dict[str, Any]) -> Dict[str, Any]:
    return {name: {"rows": t["count"], "sha256": t["sha256"][:16]} for name, t in sorted(dump["tables"].items())}


# ── server side (runs inside the Fly machine; DATABASE_URL stays there) ───────
def _connect():
    import psycopg2
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("DATABASE_URL is not set on this machine")
    return psycopg2.connect(url)


def _tables(cur) -> Dict[str, Dict[str, Any]]:
    cur.execute("SELECT table_name, column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'public' ORDER BY table_name, ordinal_position")
    out: Dict[str, Dict[str, Any]] = {}
    for table, col, typ in cur.fetchall():
        out.setdefault(table, {"columns": [], "types": []})
        out[table]["columns"].append(col)
        out[table]["types"].append(typ)
    cur.execute("SELECT c.relname, pg_get_constraintdef(k.oid), k.contype FROM pg_constraint k "
                "JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' ORDER BY 1, 2")
    for table, definition, kind in cur.fetchall():
        if table in out:
            out[table].setdefault("constraints", []).append({"kind": kind, "def": definition})
    cur.execute("SELECT tablename, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1, 2")
    for table, definition in cur.fetchall():
        if table in out:
            out[table].setdefault("indexes", []).append(definition)
    return out


def _read_rows(cur, schema: str, table: str, columns: List[str]) -> List[str]:
    cols = ", ".join('"%s"' % c for c in columns)
    cur.execute('SELECT %s FROM "%s"."%s"' % (cols, schema, table))
    lines = [row_line(list(r)) for r in cur.fetchall()]
    lines.sort()                                     # a stable order that needs no primary key
    return lines


def server_dump() -> Dict[str, Any]:
    conn = _connect()
    conn.set_session(readonly=True, isolation_level="REPEATABLE READ")   # one consistent snapshot
    cur = conn.cursor()
    tables = _tables(cur)
    for name, t in tables.items():
        lines = _read_rows(cur, "public", name, t["columns"])
        t["rows"] = [json.loads(ln) for ln in lines]
        t["count"] = len(lines)
        t["sha256"] = table_digest(lines)
    cur.execute("SELECT sequencename, last_value FROM pg_sequences WHERE schemaname = 'public' ORDER BY 1")
    sequences = {n: v for n, v in cur.fetchall()}
    cur.execute("SHOW server_version")
    version = cur.fetchone()[0]
    conn.rollback()
    conn.close()
    return {"format": FORMAT, "taken_at": dt.datetime.now(dt.timezone.utc).isoformat(), "server_version": version,
            "tables": tables, "sequences": sequences}


_PG_TYPE = {"bigint": "bigint", "boolean": "boolean", "bytea": "bytea", "double precision": "double precision",
            "integer": "integer", "jsonb": "jsonb", "text": "text", "timestamp with time zone": "timestamptz",
            "numeric": "numeric", "date": "date", "json": "json", "real": "real", "smallint": "smallint",
            "timestamp without time zone": "timestamp", "uuid": "uuid", "character varying": "text"}


def _decode(value: Any, typ: str) -> Any:
    from psycopg2.extras import Json
    if isinstance(value, dict) and "__t" in value:
        kind, v = value["__t"], value["v"]
        if kind == "ts":
            return dt.datetime.fromisoformat(v) if "T" in v or " " in v else dt.date.fromisoformat(v)
        if kind == "b64":
            return base64.b64decode(v)
        if kind == "float":
            return float(v)
        return Json(v)
    if typ in ("jsonb", "json") and value is not None:
        return Json(value)                           # a jsonb scalar (string, number, bool)
    return value


def _load(cur, schema: str, dump: Dict[str, Any], keys: bool) -> None:
    for name, t in sorted(dump["tables"].items()):
        unknown = [typ for typ in t["types"] if typ not in _PG_TYPE]
        if unknown:
            raise SystemExit("%s: column type %s is not handled by this script" % (name, unknown[0]))
        if keys is not None:
            cols = ", ".join('"%s" %s' % (c, _PG_TYPE[typ]) for c, typ in zip(t["columns"], t["types"]))
            extra = ["%s" % k["def"] for k in t.get("constraints", []) if k["kind"] in ("p", "u")] if keys else []
            cur.execute('CREATE TABLE "%s"."%s" (%s)' % (schema, name, ", ".join([cols] + extra)))
        marks = ", ".join(["%s"] * len(t["columns"]))
        cols = ", ".join('"%s"' % c for c in t["columns"])
        sql = 'INSERT INTO "%s"."%s" (%s) VALUES (%s)' % (schema, name, cols, marks)
        for row in t["rows"]:
            cur.execute(sql, [_decode(v, typ) for v, typ in zip(row, t["types"])])


def server_drill(dump: Dict[str, Any]) -> Dict[str, Any]:
    """Restore into a throwaway schema in one transaction, compare, roll back."""
    conn = _connect()
    cur = conn.cursor()
    schema = "restore_drill_%s" % dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    mismatch: List[str] = []
    try:
        cur.execute('CREATE SCHEMA "%s"' % schema)
        _load(cur, schema, dump, keys=True)          # primary keys and unique constraints must hold
        for name, t in sorted(dump["tables"].items()):
            lines = _read_rows(cur, schema, name, t["columns"])
            if len(lines) != t["count"] or table_digest(lines) != t["sha256"]:
                mismatch.append(name)
    finally:
        conn.rollback()                              # the schema and every row in it are undone
    cur.execute("SELECT count(*) FROM information_schema.schemata WHERE schema_name = %s", (schema,))
    left_behind = cur.fetchone()[0]
    conn.rollback()
    conn.close()
    return {"tables_restored": len(dump["tables"]), "rows_restored": sum(t["count"] for t in dump["tables"].values()),
            "mismatch": mismatch, "left_behind": left_behind}


def server_load(dump: Dict[str, Any]) -> Dict[str, Any]:
    """Real restore: load rows into EXISTING, EMPTY tables (the app creates them at boot)."""
    conn = _connect()
    cur = conn.cursor()
    for name in sorted(dump["tables"]):
        cur.execute('SELECT count(*) FROM public."%s"' % name)
        if cur.fetchone()[0]:
            conn.rollback()
            raise SystemExit("%s is not empty: refusing to load over existing data" % name)
    _load(cur, "public", dump, keys=None)            # None: tables already exist
    for seq, value in dump.get("sequences", {}).items():
        if value is not None:
            cur.execute("SELECT setval(%s, %s)", ("public." + seq, value))
    conn.commit()
    conn.close()
    return {"tables_loaded": len(dump["tables"])}


def _pack(obj: Any) -> str:
    return base64.b64encode(gzip.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"))).decode()


def _unpack(text: str) -> Any:
    return json.loads(gzip.decompress(base64.b64decode(text)).decode("utf-8"))


# ── this machine ──────────────────────────────────────────────────────────────
MARK = "CLASSIC-BACKUP-PAYLOAD:"


def _on_server(role: str, stdin: Optional[bytes] = None) -> Any:
    script = base64.b64encode(Path(__file__).read_bytes()).decode()
    remote = ("sh -c 'echo %s | base64 -d > /tmp/classic_db_backup.py && cd /app && "
              "python3 /tmp/classic_db_backup.py %s; s=$?; rm -f /tmp/classic_db_backup.py; exit $s'" % (script, role))
    res = subprocess.run(["flyctl", "ssh", "console", "-a", APP, "-C", remote], input=stdin,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
    out = res.stdout.decode("utf-8", "replace")
    if MARK not in out:
        tail = (out + res.stderr.decode("utf-8", "replace")).strip().splitlines()[-3:]
        raise RuntimeError("server step %r failed: %s" % (role, " | ".join(tail)))
    return _unpack(out.split(MARK, 1)[1].strip().split()[0])


def backup(dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    report: Dict[str, Any] = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "status": "failed"}
    try:
        report["step"] = "dump"
        dump = _on_server("server-dump")
        report["step"] = "save"
        name = "classic_%s.json.gz" % dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
        path = dest / name
        data = gzip.compress(json.dumps(dump, ensure_ascii=False).encode("utf-8"))
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        report.update(backup=name, bytes=len(data), server_version=dump["server_version"], tables=summary(dump),
                      rows=sum(t["count"] for t in dump["tables"].values()))
        report["step"] = "verify"
        saved = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
        report["verify_problems"] = verify_dump(saved)
        if report["verify_problems"]:
            raise RuntimeError("the saved file does not match its manifest")
        report["step"] = "drill"
        report["drill"] = _on_server("server-drill", stdin=_pack(saved).encode())
        if report["drill"]["mismatch"] or report["drill"]["left_behind"]:
            raise RuntimeError("the restore drill did not match")
        report["status"] = "ok"
        del report["step"]
    except Exception as exc:                                    # the report names the failed step
        report["error"] = "%s: %s" % (type(exc).__name__, str(exc)[:300])
    fd = os.open(str(dest / "backup_log.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as log:
        log.write(json.dumps(report, sort_keys=True) + "\n")
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "ok" else 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Back up the Classic database and prove it restores.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="dump, save, verify and drill (run on this machine)")
    b.add_argument("--dest", type=Path, required=True)
    v = sub.add_parser("verify", help="re-check a saved backup file")
    v.add_argument("file", type=Path)
    for role in ("server-dump", "server-drill", "server-load"):
        sub.add_parser(role, help="internal: runs on the server")
    args = ap.parse_args(argv)
    if args.cmd == "backup":
        return backup(args.dest.expanduser())
    if args.cmd == "verify":
        problems = verify_dump(json.loads(gzip.decompress(args.file.expanduser().read_bytes()).decode("utf-8")))
        print(json.dumps({"file": args.file.name, "problems": problems}))
        return 1 if problems else 0
    if args.cmd == "server-dump":
        print(MARK + _pack(server_dump()))
        return 0
    dump = _unpack(sys.stdin.read().strip())
    print(MARK + _pack(server_drill(dump) if args.cmd == "server-drill" else server_load(dump)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
