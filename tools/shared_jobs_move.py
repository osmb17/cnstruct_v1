"""Move staff jobs filed per person onto the shared staff owner (one job, one record).

Owner decision 2026-12-09. Once CNSTRUCT_SHARED_JOB_STAFF_IDS is set, staff
read and write jobs under api.db.STAFF_OWNER. Jobs they saved BEFORE that are
still filed under each person's own id and would not show. This script moves
them, and only them:

    runs, reviews     clerk_user_id  person -> STAFF_OWNER
    classic_evidence  owner          person -> STAFF_OWNER
    job_rosters       clerk_user_id  person -> STAFF_OWNER, one roster per job

Run it on the server (it reads DATABASE_URL there; the address is never printed):

    python tools/shared_jobs_move.py            # dry run: report only, writes nothing
    python tools/shared_jobs_move.py --apply    # move, in ONE transaction

It refuses to move anything (exit 2) while a conflict is open:
  * two people hold a roster for the same Project + Job #, or one already
    sits under STAFF_OWNER: a person compares them and keeps one;
  * two reviews would share one session key under STAFF_OWNER.
Rosters are never merged by this script. Saved structures of the same job
from two people both move: each keeps its own id, inputs and approval, and the
job board then lists both (that is the point: one job, everyone's work).

Output holds counts, ids and Project / Job # only, never inputs or rows.
Exit 0 = nothing to do or moved; 1 = error; 2 = conflicts, nothing moved.
Back up first: tools/classic_db_backup.py backup.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from typing import Any, Iterable

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def plan(staff: Iterable[str], staff_owner: str, rosters: list[tuple[str, str, str]],
         review_keys: list[tuple[str, str]], counts: dict[str, dict[str, int]]) -> dict[str, Any]:
    """What a move would do, from what is stored. Pure: no database.

    rosters      (owner, project, job_number) for staff + staff_owner rows
    review_keys  (owner, session_key) for staff + staff_owner rows, key <> ''
    counts       {table: {owner: rows}} for the staff ids
    """
    staff = set(staff)
    by_job: dict[tuple[str, str], list[str]] = defaultdict(list)
    for owner, project, job in rosters:
        if owner in staff or owner == staff_owner:
            by_job[(project, job)].append(owner)
    roster_conflicts = [{"project": p, "job_number": j, "owners": sorted(o)}
                        for (p, j), o in sorted(by_job.items()) if len(o) > 1]
    by_key: dict[str, list[str]] = defaultdict(list)
    for owner, key in review_keys:
        if owner in staff or owner == staff_owner:
            by_key[key].append(owner)
    review_conflicts = [{"session_key": k, "owners": sorted(o)} for k, o in sorted(by_key.items()) if len(o) > 1]
    moves = {t: {o: n for o, n in per.items() if o in staff and n} for t, per in counts.items()}
    return {"moves": moves, "roster_conflicts": roster_conflicts, "review_conflicts": review_conflicts,
            "blocked": bool(roster_conflicts or review_conflicts),
            "nothing_to_do": not any(moves.values())}


_TABLES = (("runs", "clerk_user_id"), ("reviews", "clerk_user_id"),
           ("job_rosters", "clerk_user_id"), ("classic_evidence", "owner"))


def _read(cur, staff: list[str], staff_owner: str):
    owners = staff + [staff_owner]
    cur.execute("SELECT clerk_user_id, project, job_number FROM job_rosters WHERE clerk_user_id = ANY(%s)",
                (owners,))
    rosters = cur.fetchall()
    cur.execute("SELECT clerk_user_id, session_key FROM reviews WHERE clerk_user_id = ANY(%s) "
                "AND session_key <> ''", (owners,))
    review_keys = cur.fetchall()
    counts: dict[str, dict[str, int]] = {}
    for table, col in _TABLES:
        cur.execute(f"SELECT {col}, count(*) FROM {table} WHERE {col} = ANY(%s) GROUP BY {col}", (staff,))
        counts[table] = {o: int(n) for o, n in cur.fetchall()}
    return rosters, review_keys, counts


def _report(p: dict[str, Any], staff: list[str]) -> None:
    label = {s: f"staff {i + 1}" for i, s in enumerate(staff)}   # ids are not printed
    for table, per in p["moves"].items():
        for owner, n in per.items():
            print(f"move  {table:<17} {label.get(owner, owner):<8} {n} row(s)")
    for c in p["roster_conflicts"]:
        who = ", ".join(label.get(o, o) for o in c["owners"])
        print(f"CONFLICT roster  {c['project']!r} / {c['job_number']!r}: held by {who}")
    for c in p["review_conflicts"]:
        print(f"CONFLICT review  session {c['session_key']}: held by {len(c['owners'])} owners")
    if p["nothing_to_do"]:
        print("nothing to move")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="move (default: dry run, writes nothing)")
    args = ap.parse_args(argv)
    from api import db
    staff = sorted(db.shared_staff_ids())
    if not staff:
        print("CNSTRUCT_SHARED_JOB_STAFF_IDS is not set: no staff to move.")
        return 1
    if not db.HAS_DB:
        print("DATABASE_URL is not set: run this on the server.")
        return 1
    with db._conn() as c, c.cursor() as cur:
        p = plan(staff, db.STAFF_OWNER, *_read(cur, staff, db.STAFF_OWNER))
        _report(p, staff)
        if p["blocked"]:
            print("Nothing moved: resolve the conflicts above first.")
            return 2
        if not args.apply or p["nothing_to_do"]:
            print("dry run: nothing written" if not args.apply else "")
            return 0
        for table, col in _TABLES:
            cur.execute(f"UPDATE {table} SET {col} = %s WHERE {col} = ANY(%s)", (db.STAFF_OWNER, staff))
        print("moved (one transaction)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
