"""
Units of a job (Caltrans Structures).

A job is the caller's saved structures that share Project + Job #. Each saved
structure already carries a Unit, its own approval and its own PDF. This
module adds the one thing the job itself was missing: a ROSTER.

The roster is typed from the contractor's documents and holds
  - the units, by the exact label the documents use, including units whose
    structure variation or dimensions are not known yet (nothing is generated
    or assumed for those: they are listed as unresolved);
  - sections of manual bars (bars the customer asked for that no verified
    generator produces). They are recorded here with what is and is not
    stated, marked "to be entered in Bar Entry". This module never approves
    them; once a person sends a section to Bar Entry, only the link to that
    Bar Entry job is kept here (`bar_entry_job`);
  - where the request came from (a Front Desk order id, the email subject and
    the attachment fingerprints). Front Desk keeps the email, the files and
    the extraction evidence; this is only the pointer back to it.

`board()` joins the roster with the saved structures into one view per unit.
A unit's barlist is only ever its own approved rows; the optional job summary
adds approved units up and never replaces a unit's barlist. Nothing here
approves anything.
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import Any

from web.job_meta import clean_unit

VERSION = 1
MAX_UNITS = 200
MAX_SECTIONS = 20
MAX_BARS = 200
MAX_OPEN_ITEMS = 20
MAX_SOURCE_ORDERS = 20

BARLIST_INPUTTER = "barlist_inputter"
ROUTE_LABEL = {BARLIST_INPUTTER: "Manual bars, to be entered in Bar Entry"}

_BAR_SIZES = tuple(f"#{n}" for n in (3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 18))
_BAR_ENTRY_ID = re.compile(r"^fs_[0-9a-f]{16}$")      # api/freestyle.py job ids


class RosterError(ValueError):
    """The roster a client sent cannot be stored as written."""


def unit_key(text: Any) -> str:
    """The label two unit texts are compared by: one printable line, trimmed.
    Case and inner spacing are kept: "DI 4" and "DI-4" are different units
    until a person says otherwise."""
    return clean_unit(text).strip()


def _text(value: Any, limit: int, what: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise RosterError(f"{what} must be text")
    value = clean_unit(value).strip()
    if len(value) > limit:
        raise RosterError(f"{what} is longer than {limit} characters")
    return value


def _open_items(value: Any, what: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_OPEN_ITEMS:
        raise RosterError(f"{what} must be a list of at most {MAX_OPEN_ITEMS} lines")
    return [t for t in (_text(v, 240, what) for v in value) if t]


def _bar(raw: Any, where: str) -> dict[str, Any]:
    """One manual bar as the documents state it. Unknown stays None: no
    default grade, no assumed shape, no rounded length."""
    if not isinstance(raw, dict):
        raise RosterError(f"{where} must be an object")
    qty = raw.get("qty")
    if isinstance(qty, bool) or not isinstance(qty, int) or not 1 <= qty <= 100000:
        raise RosterError(f"{where}: quantity must be a whole number from 1 to 100000")
    size = raw.get("size")
    if size not in _BAR_SIZES:
        raise RosterError(f"{where}: bar size must be one of {', '.join(_BAR_SIZES)}")
    length = raw.get("length_in")
    if isinstance(length, bool) or not isinstance(length, (int, float)) or not 0 < length <= 60 * 12:
        raise RosterError(f"{where}: length must be in inches, over 0 and at most 60 ft")
    grade = raw.get("grade")
    if grade is not None:
        grade = _text(grade, 12, f"{where} grade") or None
    return {
        "qty": qty, "size": size, "length_in": float(length),
        "shape": _text(raw.get("shape"), 12, f"{where} shape") or None,
        "grade": grade,
        "mark": _text(raw.get("mark"), 24, f"{where} mark"),
        "as_written": _text(raw.get("as_written"), 240, f"{where} source wording"),
    }


def clean_roster(raw: Any) -> dict[str, Any]:
    """Validate a roster from a client and return the stored form. Raises
    RosterError with a sentence a person can act on."""
    if not isinstance(raw, dict):
        raise RosterError("the roster must be an object")

    units_in = raw.get("units") or []
    if not isinstance(units_in, list) or len(units_in) > MAX_UNITS:
        raise RosterError(f"units must be a list of at most {MAX_UNITS}")
    units, seen = [], set()
    for n, u in enumerate(units_in, 1):
        if not isinstance(u, dict):
            raise RosterError(f"unit {n} must be an object")
        label = _text(u.get("label"), 60, f"unit {n} label")
        if not label:
            raise RosterError(f"unit {n} has no label: use the label the contractor's documents use")
        if label in seen:
            raise RosterError(f'unit "{label}" is listed twice')
        seen.add(label)
        units.append({
            "label": label,
            # The structure as the documents name it ("G2 top"), and the
            # template a person matched it to ("" = not recognized yet).
            "structure": _text(u.get("structure"), 120, f'unit "{label}" structure'),
            "template": _text(u.get("template"), 120, f'unit "{label}" template'),
            "source_note": _text(u.get("source_note"), 240, f'unit "{label}" source note'),
            "open_items": _open_items(u.get("open_items"), f'unit "{label}" open items'),
        })

    sections_in = raw.get("sections") or []
    if not isinstance(sections_in, list) or len(sections_in) > MAX_SECTIONS:
        raise RosterError(f"sections must be a list of at most {MAX_SECTIONS}")
    sections, seen_sections = [], set()
    for n, s in enumerate(sections_in, 1):
        if not isinstance(s, dict):
            raise RosterError(f"section {n} must be an object")
        label = _text(s.get("label"), 120, f"section {n} label")
        if not label:
            raise RosterError(f"section {n} has no label")
        if label in seen_sections:
            raise RosterError(f'section "{label}" is listed twice')
        seen_sections.add(label)
        unit = _text(s.get("unit"), 60, f'section "{label}" unit')
        if unit and unit not in seen:
            raise RosterError(f'section "{label}" names unit "{unit}", which is not in this job')
        bars_in = s.get("bars") or []
        if not isinstance(bars_in, list) or not 1 <= len(bars_in) <= MAX_BARS:
            raise RosterError(f'section "{label}" needs 1 to {MAX_BARS} bars')
        route = s.get("route") or BARLIST_INPUTTER
        if route not in ROUTE_LABEL:
            raise RosterError(f'section "{label}": unknown route {route!r}')
        # The Bar Entry job these bars were sent to, once they were. Only the
        # link is kept here: the bars, their review and approval live there.
        link = s.get("bar_entry_job") or ""
        if not isinstance(link, str) or (link and not _BAR_ENTRY_ID.match(link)):
            raise RosterError(f'section "{label}": not a Bar Entry job id')
        sections.append({
            "label": label, "route": route, "unit": unit, "bar_entry_job": link,
            "bars": [_bar(b, f'section "{label}" bar {k}') for k, b in enumerate(bars_in, 1)],
            "open_items": _open_items(s.get("open_items"), f'section "{label}" open items'),
        })

    src = raw.get("source") or {}
    if not isinstance(src, dict):
        raise RosterError("source must be an object")
    atts_in = src.get("attachments") or []
    if not isinstance(atts_in, list) or len(atts_in) > 50:
        raise RosterError("source attachments must be a list of at most 50")
    attachments = []
    for a in atts_in:
        if not isinstance(a, dict):
            raise RosterError("each source attachment must be an object")
        attachments.append({"filename": _text(a.get("filename"), 200, "attachment file name"),
                            "sha256": _text(a.get("sha256"), 64, "attachment fingerprint"),
                            # The drawing revision as a person typed it ("Rev B").
                            # Text only: which revision supersedes which is later work.
                            "rev_label": _text(a.get("rev_label"), 40, "attachment revision")})
    # Every Front Desk request that belongs to this job, oldest first. A second
    # email about the same job is added here; it never makes a second job.
    orders_in = src.get("orders") or []
    if not isinstance(orders_in, list) or len(orders_in) > MAX_SOURCE_ORDERS:
        raise RosterError(f"source orders must be a list of at most {MAX_SOURCE_ORDERS}")
    orders, seen_orders = [], set()
    for o in orders_in:
        if not isinstance(o, dict):
            raise RosterError("each source order must be an object")
        oid = _text(o.get("frontdesk_order_id"), 80, "Front Desk order id")
        if not oid:
            raise RosterError("a source order has no Front Desk order id")
        if oid in seen_orders:
            continue                       # the same request linked twice is one request
        seen_orders.add(oid)
        orders.append({"frontdesk_order_id": oid,
                       "subject": _text(o.get("subject"), 240, "source subject"),
                       "received": _text(o.get("received"), 40, "source date")})
    source = {
        "frontdesk_order_id": _text(src.get("frontdesk_order_id"), 80, "Front Desk order id"),
        "subject": _text(src.get("subject"), 240, "source subject"),
        "received": _text(src.get("received"), 40, "source date"),
        "attachments": attachments,
        "note": _text(src.get("note"), 400, "source note"),
        # The customer as the request names it, and the key jobs are matched by
        # (job_key). Shown and prefilled; a person can always change them.
        "customer": _text(src.get("customer"), 120, "customer"),
        "customer_key": _text(src.get("customer_key"), 120, "customer key"),
        "orders": orders,
    }
    return {"version": VERSION, "units": units, "sections": sections, "source": source}


def rename_unit(roster: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    """The roster with unit `old` relabelled `new`, the manual-bar sections
    that named it following along. A unit that is only on saved structures
    (not declared) leaves the roster as it is. Raises RosterError when `new`
    is empty or already a unit of this job: two units are never merged by a
    rename."""
    old, new = unit_key(old), unit_key(new)
    if not new:
        raise RosterError("the new unit label is empty")
    labels = [u["label"] for u in roster.get("units") or []]
    if new != old and new in labels:
        raise RosterError(f'unit "{new}" is already in this job')
    return clean_roster({
        **roster,
        "units": [{**u, "label": new} if u["label"] == old else u for u in roster.get("units") or []],
        "sections": [{**s, "unit": new} if s["unit"] == old else s for s in roster.get("sections") or []],
    })


def empty_roster() -> dict[str, Any]:
    return clean_roster({})


def declares_units(roster: dict[str, Any] | None) -> bool:
    return bool(roster and roster.get("units"))


# ── Storage ───────────────────────────────────────────────────────────────────
# One row per (owner, Project, Job #), in the same store as the saved
# structures: Neon on the server (api/db.py TABLES), SQLite locally
# (api/history.py _TABLES). The roster is replaced whole; `revision` refuses a
# save made from a stale copy, so two open tabs cannot silently drop a unit.

class StaleRoster(RuntimeError):
    """The stored roster changed since the client loaded it."""


def load(owner: str | None, project: str, job_number: str) -> tuple[dict[str, Any], int]:
    """(roster, revision). A job with no roster reads as an empty one at revision 0."""
    from api import db
    owner = db.scope_owner(owner)
    if db.HAS_DB:
        with db._conn() as c, c.cursor() as cur:
            cur.execute("SELECT roster, revision FROM job_rosters WHERE clerk_user_id = %s "
                        "AND project = %s AND job_number = %s", (owner or "", project, job_number))
            row = cur.fetchone()
        if row is None:
            return empty_roster(), 0
        doc = row[0] if isinstance(row[0], dict) else json.loads(row[0])
        return clean_roster(doc), int(row[1])
    from api import history
    with history._connect() as conn:
        row = conn.execute("SELECT roster_json, revision FROM job_rosters "
                           "WHERE project = ? AND job_number = ?", (project, job_number)).fetchone()
    if row is None:
        return empty_roster(), 0
    return clean_roster(json.loads(row[0])), int(row[1])


def save(owner: str | None, project: str, job_number: str, roster: dict[str, Any],
         revision: int) -> int:
    """Store `roster` if the stored copy is still at `revision`; returns the
    new revision. Raises StaleRoster otherwise (nothing written)."""
    doc = json.dumps(clean_roster(roster), sort_keys=True)
    from api import db
    owner = db.scope_owner(owner)
    if db.HAS_DB:
        with db._conn() as c, c.cursor() as cur:
            cur.execute("SELECT revision FROM job_rosters WHERE clerk_user_id = %s AND project = %s "
                        "AND job_number = %s FOR UPDATE", (owner or "", project, job_number))
            row = cur.fetchone()
            if (int(row[0]) if row else 0) != int(revision):
                raise StaleRoster()
            if row is None:
                cur.execute("INSERT INTO job_rosters (clerk_user_id, project, job_number, roster, revision) "
                            "VALUES (%s, %s, %s, %s, 1)", (owner or "", project, job_number, doc))
            else:
                cur.execute("UPDATE job_rosters SET roster = %s, revision = revision + 1, updated_at = now() "
                            "WHERE clerk_user_id = %s AND project = %s AND job_number = %s",
                            (doc, owner or "", project, job_number))
        return int(revision) + 1
    from api import history
    with history._connect() as conn:
        row = conn.execute("SELECT revision FROM job_rosters WHERE project = ? AND job_number = ?",
                           (project, job_number)).fetchone()
        if (int(row[0]) if row else 0) != int(revision):
            raise StaleRoster()
        if row is None:
            conn.execute("INSERT INTO job_rosters (project, job_number, roster_json, revision) "
                         "VALUES (?, ?, ?, 1)", (project, job_number, doc))
        else:
            conn.execute("UPDATE job_rosters SET roster_json = ?, revision = revision + 1 "
                         "WHERE project = ? AND job_number = ?", (doc, project, job_number))
    return int(revision) + 1


def rename_unit_rows(owner: str | None, project: str, job_number: str, old: str, new: str) -> int:
    """Relabel the saved structures of unit `old` in this job; returns how
    many. Only the Unit text moves: inputs, rows and approvals are untouched
    (Unit is not part of an approval)."""
    old = unit_key(old)
    from api import db
    owner = db.scope_owner(owner)
    if db.HAS_DB:
        with db._conn() as c, c.cursor() as cur:
            cur.execute("SELECT id, COALESCE(unit, '') FROM runs WHERE clerk_user_id = %s "
                        "AND COALESCE(project, '') = %s AND COALESCE(job_number, '') = %s",
                        (owner, project, job_number))
            ids = [int(i) for i, u in cur.fetchall() if unit_key(u) == old]
            for i in ids:
                cur.execute("UPDATE runs SET unit = %s WHERE id = %s AND clerk_user_id = %s", (new, i, owner))
        return len(ids)
    from api import history
    with history._connect() as conn:
        rows = conn.execute("SELECT id, COALESCE(unit, '') FROM runs WHERE COALESCE(project, '') = ? "
                            "AND COALESCE(job_number, '') = ?", (project, job_number)).fetchall()
        ids = [int(i) for i, u in rows if unit_key(u) == old]
        for i in ids:
            conn.execute("UPDATE runs SET unit = ? WHERE id = ?", (new, i))
    return len(ids)


# ── Which saved row a unit's save lands on ────────────────────────────────────

def pick_unit_row(candidates, run_id, unit: str):
    """Where a save carrying Unit `unit` lands in a job that declares units.

    `candidates` are (id, structure_instance_id, unit) rows of this job with
    the same template, newest first. Returns ("update", row id) or
    ("insert", origin instance id or None).

    The rule is the point of the whole feature: a save only ever updates a row
    of ITS OWN unit. The row the workspace was opened from (`run_id`) is used
    when it belongs to this unit; a workspace that was opened from another
    unit and then relabelled does not carry that unit's row along, it finds or
    starts the row of the unit now typed. The legacy (template, Project,
    Job #) upsert is not consulted here, so finishing one DI top and typing
    the next unit's label cannot overwrite the first. A save with a blank Unit
    is held to the same rule (it only meets rows with a blank Unit), so a
    forgotten label cannot blank or overwrite a labelled unit either.
    """
    from api.db import AmbiguousStructure
    key = unit_key(unit)
    mine = [(int(i), inst) for i, inst, u in candidates if unit_key(u) == key]
    if run_id is not None and int(run_id) in [i for i, _ in mine]:
        return "update", int(run_id)
    if len(mine) == 1:
        return "update", mine[0][0]
    if len(mine) > 1:
        raise AmbiguousStructure(
            f'Unit "{key}" has {len(mine)} saved structures of this type; open the one you are '
            "editing from the job so the save cannot land on the wrong one")
    return "insert", (candidates[0][1] if candidates else None)


# ── The board ─────────────────────────────────────────────────────────────────

def _weight(size: str, length_in: float, qty: int) -> float:
    from vistadetail.engine.hooks import BAR_WEIGHT_LB_FT
    return BAR_WEIGHT_LB_FT.get(size, 0.0) * (length_in / 12.0) * qty


def _takeoff(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per-size bars, linear feet and weight of barlist rows (dicts), by the
    same sum the PDF takeoff uses."""
    from web.pdf_gen import takeoff_by_size
    bars = [SimpleNamespace(size=str(r.get("size") or ""), qty=int(r.get("qty") or 0),
                            length_in=float(r.get("length_in") or 0.0))
            for r in rows if str(r.get("size") or "").startswith("#")]
    return [{"size": t["size"], "bars": int(t["bars"]), "lin_ft": round(t["lin_ft"], 2),
             "weight_lb": round(t["weight_lb"], 1)} for t in takeoff_by_size(bars)]


def _add_takeoff(total: dict[str, dict[str, float]], part: list[dict[str, Any]]) -> None:
    for t in part:
        acc = total.setdefault(t["size"], {"bars": 0, "lin_ft": 0.0, "weight_lb": 0.0})
        acc["bars"] += t["bars"]; acc["lin_ft"] += t["lin_ft"]; acc["weight_lb"] += t["weight_lb"]


def _takeoff_rows(total: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    return [{"size": s, "bars": int(v["bars"]), "lin_ft": round(v["lin_ft"], 2),
             "weight_lb": round(v["weight_lb"], 1)}
            for s, v in sorted(total.items(), key=lambda kv: int(kv[0].lstrip("#")))]


def bar_open_items(bar: dict[str, Any]) -> list[str]:
    """What a manual bar leaves unstated, read from its own blanks. Nothing is
    filled in for the detailer."""
    out = []
    if not bar.get("grade"):
        out.append("grade not stated")
    if not bar.get("shape"):
        out.append("shape not stated")
    if not bar.get("mark"):
        out.append("no bar mark assigned")
    return out


_DIM_SKIP = ("spacing", "cover", "clear", "hook", "lap", "zone", "leg", "return", "foot", "ear",
             "offset", "below", "above", "min_", "custom")
_DIM_KINDS = (
    ("thickness", ("thick",)),
    ("height", ("height", "design_h", "hb_ft", "cage_depth")),
    ("size", ("x_dim", "y_dim", "y_expanded", "width", "length", "span", "diameter", "l2_ft",
              "section_depth", "pipe_dia", "pipe_od", "d1_in", "d2_in")),
)


def _dim_text(name: str, value: Any) -> str | None:
    from vistadetail.engine.schema import fmt_inches
    from vistadetail.engine.units import parse_ft_in
    # The form saves a feet field the way it was typed (5'-6"); the same
    # parser the generator uses reads it here. Unreadable text shows nothing.
    if isinstance(value, str) and name.endswith("_ft"):
        value = parse_ft_in(value)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v <= 0:
        return None
    if name.endswith("_ft"):
        return fmt_inches(v * 12.0)
    if name.endswith("_in"):
        return f'{v:g}"' if v < 24 else fmt_inches(v)     # a thickness reads 9", a pipe 4'-0"
    return None


def _dim_label(field) -> str:
    """The short name of an input: "X -- Exterior Width (ft)" reads "X"."""
    label = re.split(r"\s+(?:--|—)\s+", str(getattr(field, "label", "") or field.name))[0]
    for unit in ("(ft)", "(in)"):
        label = label.replace(unit, "")
    return label.strip() or field.name


def structure_dims(template_name: str, inputs: dict[str, Any] | None) -> dict[str, list[dict[str, str]]]:
    """A saved structure's size, height and wall thickness: each is the list
    of that structure's own input fields of that kind, with the field's own
    short label and the value it was generated with. Nothing is computed
    here; a structure with no such input gets an empty list."""
    from vistadetail.engine.templates import TEMPLATE_REGISTRY
    out: dict[str, list[dict[str, str]]] = {"size": [], "height": [], "thickness": []}
    template = TEMPLATE_REGISTRY.get(template_name)
    if template is None:
        return out
    inputs = inputs or {}
    for field in template.inputs:
        name = field.name
        if any(k in name for k in _DIM_SKIP):
            continue
        # The field's own label decides first: several inlets carry their
        # height in a field NAMED y_dim_ft and labelled "H".
        label = _dim_label(field)
        if re.search(r"height|^H\b", label):
            kind = "height"
        elif re.search(r"thick|^T\b", label, re.I):
            kind = "thickness"
        else:
            kind = next((k for k, keys in _DIM_KINDS if any(key in name for key in keys)), None)
        if kind is None:
            continue
        # An input the save did not carry was generated at the template's own
        # default, so that is the value this structure was built with.
        value = inputs[name] if inputs.get(name) not in (None, "") else getattr(field, "default", None)
        text = _dim_text(name, value)
        if text:
            out[kind].append({"field": name, "label": label, "text": text})
    return out


def _structure(run: dict[str, Any]) -> dict[str, Any]:
    from api import job_package
    ok, reason = job_package.eligibility(run)
    approved = run.get("approved") or {}
    rows = (approved.get("rows") or []) if ok else []
    takeoff = _takeoff(rows)
    return {
        "run_id": int(run["id"]),
        "structure_instance_id": run.get("structure_instance_id"),
        "template": run["template"],
        "structure_label": run.get("structure_label") or "",
        # Who last saved it ("" before the column existed, and locally).
        "saved_by": run.get("saved_by") or "",
        "dims": structure_dims(run["template"], run.get("inputs")),
        "status": "approved" if ok else ("stale" if run.get("approved") else "draft"),
        "reason": reason,
        "approved_at": approved.get("approved_at"), "approved_by": approved.get("approved_by"),
        "row_count": len(rows) if ok else None,
        "takeoff": takeoff,
        "weight_lb": round(sum(t["weight_lb"] for t in takeoff), 1) if ok else None,
        # What the last Generate saved: shown for drafts, never added to totals.
        "saved_bars": int(run.get("total_bars") or 0),
        "saved_weight_lb": round(float(run.get("total_weight_lb") or 0.0), 1),
    }


def _unit_state(structures: list[dict[str, Any]]) -> str:
    if not structures:
        return "unresolved"
    return "approved" if all(s["status"] == "approved" for s in structures) else "needs_review"


def board(roster: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    """One view of a job by unit.

    `runs` are the job's saved structures as /api/history/{id} loads them
    (canonical template, "approved" state, job_info with Unit). Declared units
    come first, in roster order; a unit label found only on a saved structure
    follows; structures saved with no Unit come last under "".
    """
    by_unit: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        by_unit.setdefault(unit_key((run.get("job_info") or {}).get("Unit")), []).append(run)

    units = []
    declared = [u["label"] for u in roster.get("units") or []]
    for u in roster.get("units") or []:
        structures = [_structure(r) for r in by_unit.get(u["label"], [])]
        open_items = list(u["open_items"])
        if not structures:
            open_items.insert(0, "No structure generated yet: nothing is assumed for this unit")
        units.append({**u, "declared": True, "structures": structures,
                      "state": _unit_state(structures), "open_items": open_items})
    for label in sorted(k for k in by_unit if k and k not in declared):
        structures = [_structure(r) for r in by_unit[label]]
        units.append({"label": label, "structure": "", "template": "", "source_note": "",
                      "declared": False, "structures": structures, "state": _unit_state(structures),
                      "open_items": ["Not in the job's unit list: check the label against the documents"]})
    no_unit = [_structure(r) for r in by_unit.get("", [])]

    sections = []
    manual_total: dict[str, dict[str, float]] = {}
    for s in roster.get("sections") or []:
        bars = []
        for b in s["bars"]:
            bars.append({**b, "weight_lb": round(_weight(b["size"], b["length_in"], b["qty"]), 1),
                         "open_items": bar_open_items(b)})
        takeoff = _takeoff(s["bars"])
        _add_takeoff(manual_total, takeoff)
        open_items = list(s["open_items"])
        if not s["unit"]:
            open_items.append("Not assigned to a unit")
        sections.append({**s, "bars": bars, "route_label": ROUTE_LABEL[s["route"]],
                         "state": "needs_review", "takeoff": takeoff,
                         "weight_lb": round(sum(t["weight_lb"] for t in takeoff), 1),
                         "open_items": open_items})

    approved_total: dict[str, dict[str, float]] = {}
    per_unit = []
    for u in units:
        mine: dict[str, dict[str, float]] = {}
        for st in u["structures"]:
            if st["status"] == "approved":
                _add_takeoff(mine, st["takeoff"])
        rows = _takeoff_rows(mine)
        if u["state"] == "approved":
            _add_takeoff(approved_total, rows)
        per_unit.append({"label": u["label"], "state": u["state"],
                         "bars": sum(t["bars"] for t in rows) if u["state"] == "approved" else None,
                         "weight_lb": round(sum(t["weight_lb"] for t in rows), 1)
                         if u["state"] == "approved" else None})
    approved_rows = _takeoff_rows(approved_total)
    manual_rows = _takeoff_rows(manual_total)
    states = [u["state"] for u in units]
    summary = {
        "units": len(units),
        "approved": states.count("approved"),
        "needs_review": states.count("needs_review"),
        "unresolved": states.count("unresolved"),
        "complete": bool(units) and all(s == "approved" for s in states),
        "per_unit": per_unit,
        # Approved units only. A unit that is not approved adds nothing here.
        "approved_takeoff": approved_rows,
        "approved_bars": sum(t["bars"] for t in approved_rows),
        "approved_weight_lb": round(sum(t["weight_lb"] for t in approved_rows), 1),
        # Manual bars are counted on their own line: nominal weight of what the
        # documents state, not approved and not part of any unit's barlist.
        "manual_takeoff": manual_rows,
        "manual_bars": sum(t["bars"] for t in manual_rows),
        "manual_weight_lb": round(sum(t["weight_lb"] for t in manual_rows), 1),
        "note": "Summary only. Fabrication uses each unit's own approved barlist.",
    }
    return {"units": units, "no_unit": no_unit, "sections": sections,
            "source": roster.get("source") or {}, "summary": summary}
