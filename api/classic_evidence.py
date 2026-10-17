"""Append-only Classic source/correction evidence in the existing application DB.

Legacy saved jobs, review JSON and PRO's JSONL bank are deliberately unchanged.
An evidence ID identifies immutable content, not a mutable saved-job record.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from uuid import uuid4

from api import db, history
from vistadetail.engine.schema import BarRow

log = logging.getLogger(__name__)


@dataclass
class ExportBarRow(BarRow):
    # Keep source_rule/rule_mark for the approved drawing lookup. Provenance
    # is independent of those source-location keys, not encoded by changing them.
    trust_state: str = "ENGINE_GENERATED"
    correction_id: str | None = None
    source_run_id: str | None = None
    source_input_revision: str | None = None
    source_row_id: str | None = None


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


@contextmanager
def connection():
    if db.HAS_DB:
        with db._conn() as conn:
            yield conn, "%s"
    else:
        conn = history._connect()
        try:
            with conn:
                yield conn, "?"
        finally:
            conn.close()


def append(owner, records):
    # Validate the entire batch before writing; one transaction, unique IDs.
    values = [(r["id"], owner or "local", r["kind"], encode(r)) for r in records]
    with connection() as (conn, p):
        cur = conn.cursor()
        try:
            cur.executemany(
                f"INSERT INTO classic_evidence (id,owner,kind,payload) VALUES ({','.join([p]*4)}) "
                "ON CONFLICT (id) DO NOTHING", values)
        finally:
            cur.close()


def read(owner, record_id=None, kind=None):
    with connection() as (conn, p):
        cur = conn.cursor()
        try:
            sql = f"SELECT id,kind,payload FROM classic_evidence WHERE owner={p}"
            args = [owner or "local"]
            if record_id is not None:
                sql += f" AND id={p}"
                args.append(record_id)
            if kind is not None:
                sql += f" AND kind={p}"
                args.append(kind)
            cur.execute(sql + " ORDER BY id", args)
            raw = cur.fetchall()
        finally:
            cur.close()
    out = []
    for rid, event_kind, payload in raw:
        try:
            event = json.loads(payload)
            if (not isinstance(event, dict) or event.get("schema_version") != 1
                    or event.get("id") != rid or event.get("kind") != event_kind):
                raise ValueError("invalid evidence envelope")
            encode(event)  # Reject nonfinite JSON too.
            if event_kind == "source":
                if not isinstance(event["rows"], dict) or not isinstance(event["inputs"], dict):
                    raise ValueError("invalid source")
                for key in ("source_input_revision", "template", "engine_version"):
                    if not isinstance(event[key], str):
                        raise ValueError("invalid source metadata")
                if set(event["row_order"]) != set(event["rows"]):
                    raise ValueError("invalid source order")
                if event["source_input_revision"] != digest({"template": event["template"], "inputs": event["inputs"]}):
                    raise ValueError("invalid input fingerprint")
                for i, rid in enumerate(event["row_order"]):
                    row = event["rows"][rid]
                    BarRow(**row)
                    if rid != digest([event["id"], i, row]):
                        raise ValueError("source row fingerprint mismatch")
            elif event_kind in {"correction", "confirmation"}:
                BarRow(**event["original_row"])
                BarRow(**event["corrected_row"])
                if not isinstance(event["changed_fields"], list):
                    raise ValueError("invalid delta")
                if event["changed_fields"] != sorted(k for k in event["original_row"] if event["original_row"][k] != event["corrected_row"][k]):
                    raise ValueError("invalid changed fields")
                if event_kind == "correction" and not event["changed_fields"]:
                    raise ValueError("empty correction")
                if rid != digest([event_kind, event["source_run_id"], event["source_row_id"], event["corrected_row"]]):
                    raise ValueError("correction/confirmation fingerprint mismatch")
                for field in ("source_run_id", "source_input_revision", "source_row_id"):
                    if not isinstance(event[field], str):
                        raise ValueError("invalid binding")
            out.append(event)
        except (ValueError, TypeError, KeyError):
            log.warning("Skipping malformed Classic evidence record %s", rid)
    return out


def event(kind, **fields):
    return dict(schema_version=1, kind=kind,
                timestamp=datetime.now(timezone.utc).isoformat(), **fields)


def engine_version():
    # Hash actual engine/rule/gold files, including local changes, not HEAD alone.
    root = Path(__file__).resolve().parents[1]
    files = sorted((root / "vistadetail" / "engine").rglob("*.py"))
    files += sorted((root / "vistadetail" / "overrides").glob("*.csv"))
    return digest({str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in files})


def snapshot(owner, template, inputs, bars, *, params=None, template_version=None):
    run_id = str(uuid4())
    revision = digest({"template": template, "inputs": inputs})
    rows = {digest([run_id, i, asdict(b)]): asdict(b) for i, b in enumerate(bars)}
    source = event("source", id=run_id, source_run_id=run_id,
                   source_input_revision=revision, template=template, inputs=inputs,
                   engine_version=engine_version(), template_version=template_version, params=params,
                   rows=rows, row_order=list(rows),
                   trust_state="ENGINE_GENERATED")
    append(owner, [source])
    return source


def resolve(owner, template, inputs, run_id, revision, submitted, *, editor=None, context=None):
    from api.serializers import bar_row_from_dict
    from vistadetail.engine.calculator import _validate_bend_dims, _validate_stock_length
    from vistadetail.engine.reasoning_logger import ReasoningLogger

    sources = read(owner, run_id, "source") if run_id else []
    if not sources:
        raise ValueError("Source run missing or unavailable; regenerate and review the barlist")
    source = sources[0]
    if revision != source["source_input_revision"] or revision != digest({"template": template, "inputs": inputs}):
        raise ValueError("Stale correction: source input revision does not match; regenerate and review")
    if source["template"] != template:
        raise ValueError("Source template mismatch")
    if source["engine_version"] != engine_version():
        raise ValueError("Source engine version changed; regenerate and review")
    # Export whatever the user submits. Rows are matched to the engine run by
    # source_row_id; rows that don't match (added, duplicated, or from another
    # run) are exported as user-added rows with a review flag, and deleted
    # source rows are simply left out and listed in the evidence.
    if submitted is None:
        submitted = [{"source_row_id": rid} for rid in source["row_order"]]
        unchanged = True
    else:
        unchanged = False
    from vistadetail.engine.bend_types import BEND_TYPE_DIMS

    confirmations = {r["id"] for r in read(owner, kind="confirmation")}
    bars, states, pending, seen = [], [], [], set()
    for index, client in enumerate(submitted):
        rid = client.get("source_row_id") if isinstance(client, dict) else None
        matched = isinstance(rid, str) and rid in source["rows"] and rid not in seen
        bend_warning = ""
        if matched:
            seen.add(rid)
            original = source["rows"][rid]
            if unchanged:
                corrected = dict(original)
            else:
                # Client labels cannot rewrite immutable provenance or clear flags.
                for key in ("source_rule", "rule_mark", "review_flag"):
                    if client.get(key, "") != original[key]:
                        raise ValueError(f"{key} is source-owned and cannot be overridden")
                corrected = asdict(bar_row_from_dict(client))
                # Equal numeric values retain the source representation (63 vs
                # 63.0 must not split confirmation/idempotency identities).
                corrected = {k: original[k] if v == original[k] else v for k, v in corrected.items()}
            changed = sorted(k for k in original if original[k] != corrected[k])
            geometry_changed = any(k in {"shape", "bend_type"} or k.startswith("leg_") for k in changed)
            bend_type_changed = "bend_type" in changed
        else:
            original, rid = None, None
            corrected = asdict(bar_row_from_dict(client))
            changed = sorted(corrected)
            geometry_changed = bend_type_changed = True
            bend_warning = "row added by user, not from the engine run: review required"
        # Never block the export on bend type; flag the row for review instead.
        if bend_type_changed and corrected["bend_type"] and corrected["bend_type"] not in BEND_TYPE_DIMS:
            bend_warning = " | ".join(filter(None, [bend_warning,
                f"unrecognized bend type {corrected['bend_type']!r}: review required"]))
        elif geometry_changed and corrected["shape"] != "Str" and corrected["bend_type"] not in BEND_TYPE_DIMS:
            bend_warning = " | ".join(filter(None, [bend_warning,
                "edited bend geometry has no recognized bend type: review required"]))
        correction_id = digest(["correction", source["id"], rid, corrected]) if changed and matched else None
        if correction_id:
            pending.append(event("correction", id=correction_id,
                source_run_id=source["id"], source_input_revision=revision,
                source_row_id=rid, template=template, inputs=source["inputs"],
                engine_version=source["engine_version"], original_row=original,
                corrected_row=corrected, changed_fields=changed,
                provenance={"actor_id": owner, "claimed_editor": editor or None, "origin": "classic_validated_export"},
                job_context=context or None, template_version=source.get("template_version"),
                review_state="UNREVIEWED", trust_state="HUMAN_EDITED", gold=False))
        b = ExportBarRow(**corrected, correction_id=correction_id,
                         source_run_id=run_id, source_input_revision=revision, source_row_id=rid)
        # Run the same conservative engine gates, retain all original flags.
        logger = ReasoningLogger(None)
        _validate_bend_dims([b], logger)
        _validate_stock_length([b], logger)
        if bend_warning:
            b.review_flag = f"{b.review_flag} | {bend_warning}" if b.review_flag else bend_warning
        # Gates add warnings, never engineering changes. Avoid duplicate flags.
        b.review_flag = " | ".join(dict.fromkeys(b.review_flag.split(" | "))) if b.review_flag else ""
        confirmed = matched and digest(["confirmation", source["id"], rid, corrected]) in confirmations
        b.trust_state = "HUMAN_CONFIRMED" if confirmed else "HUMAN_EDITED" if changed else "ENGINE_GENERATED"
        states.append({"source_row_id": rid if matched else f"added:{index}", "correction_id": correction_id,
                       "trust_state": b.trust_state,
                       "value_origin": "HUMAN_ADDED" if not matched else "HUMAN_EDITED" if changed else "ENGINE_GENERATED",
                       "final_row": asdict(b)})
        bars.append(b)
    append(owner, pending)
    evidence = event("validated_export", id=digest(["export", run_id, states]),
                     source_run_id=run_id, source_input_revision=revision,
                     rows=states, removed_source_row_ids=[r for r in source["row_order"] if r not in seen],
                     job_context=None, source_params=source.get("params"))
    return bars, evidence


def confirm(owner, run_id, row_id, correction_id=None):
    sources = read(owner, run_id, "source")
    if not sources or row_id not in sources[0]["rows"]:
        raise ValueError("Unknown source run/row")
    source = sources[0]
    original = source["rows"][row_id]
    corrected, changed = original, []
    if correction_id:
        corrections = read(owner, correction_id, "correction")
        if not corrections or corrections[0]["source_run_id"] != run_id or corrections[0]["source_row_id"] != row_id:
            raise ValueError("Correction does not belong to this source row")
        corrected = corrections[0]["corrected_row"]
        changed = corrections[0]["changed_fields"]
    record = event("confirmation", id=digest(["confirmation", run_id, row_id, corrected]),
        source_run_id=run_id, source_input_revision=source["source_input_revision"],
        source_row_id=row_id, correction_id=correction_id, original_row=original,
        corrected_row=corrected, changed_fields=changed, engine_version=source["engine_version"],
        trust_state="HUMAN_CONFIRMED", review_state="HUMAN_CONFIRMED", gold=False,
        provenance={"actor_id": owner, "origin": "explicit_confirmation"})
    append(owner, [record])
    return record


def candidates(owner, reviewed=None):
    confirmations = {r.get("correction_id") for r in read(owner, kind="confirmation")}
    result = []
    for correction in read(owner, kind="correction"):
        is_reviewed = correction["id"] in confirmations
        if reviewed is None or reviewed == is_reviewed:
            result.append({**correction, "reviewed": is_reviewed,
                           "review_state": "HUMAN_CONFIRMED" if is_reviewed else "UNREVIEWED",
                           "candidate_state": "REGRESSION_CANDIDATE" if is_reviewed else "AWAITING_REVIEW",
                           "gold": False})
    return result


# ── Detailer-approved barlist (Phase 1A) ─────────────────────────────────────
# Engine result -> detailer-reviewed result -> export. The engine's `source`
# record is never touched; Done writes a separate, append-only `approved`
# record holding the complete rows the detailer approved (exactly as shown on
# screen) plus each row's origin against that engine run. A saved structure
# (runs row) points at its latest approval; reopening restores it only while
# it still belongs to the structure's current engine run, inputs and engine.

def approve(owner, record, rows, *, review_id=None, approved_by=""):
    """Persist one approval. `record` is resolve()'s validated_export evidence
    for `rows` (so an approval passes exactly the checks an export does)."""
    sources = read(owner, record["source_run_id"], "source")
    source = sources[0] if sources else {}
    row_states = [{k: s.get(k) for k in ("source_row_id", "correction_id", "trust_state", "value_origin")}
                  for s in record["rows"]]
    approved = event("approved", id=digest(["approved", record["source_run_id"], rows]),
                     source_run_id=record["source_run_id"],
                     source_input_revision=record["source_input_revision"],
                     template=source.get("template"), engine_version=source.get("engine_version"),
                     rows=rows, row_states=row_states,
                     removed_source_row_ids=record.get("removed_source_row_ids") or [],
                     review_id=review_id, approved_by=approved_by or None,
                     job_context=record.get("job_context") or None,
                     trust_state="HUMAN_APPROVED")
    append(owner, [approved])
    return approved


def approved_state(owner, approved_id, inputs, current_source_run_id):
    """The saved structure's approval and whether it is still current.

    status: "current"         restore these rows
            "superseded"      the structure was regenerated after approval
            "inputs_changed"  saved inputs no longer match the approved run
            "engine_changed"  the engine changed since; export would refuse it
            "missing"         the approval or its engine run is unavailable
    Rows are returned only when current: anything else is never presented as
    the structure's barlist.
    """
    if not approved_id:
        return None
    found = read(owner, approved_id, "approved")
    if not found:
        return {"status": "missing", "approved_id": approved_id}
    a = found[0]
    meta = {"approved_id": a["id"], "approved_at": a.get("timestamp"),
            "approved_by": a.get("approved_by"), "review_id": a.get("review_id"),
            "source_run_id": a["source_run_id"],
            "source_input_revision": a["source_input_revision"]}
    if current_source_run_id and a["source_run_id"] != current_source_run_id:
        return {**meta, "status": "superseded"}
    if a["source_input_revision"] != digest({"template": a.get("template"), "inputs": inputs or {}}):
        return {**meta, "status": "inputs_changed"}
    if not read(owner, a["source_run_id"], "source"):
        return {**meta, "status": "missing"}
    if a.get("engine_version") != engine_version():
        return {**meta, "status": "engine_changed"}
    return {**meta, "status": "current", "rows": a["rows"], "row_states": a.get("row_states", []),
            "removed_source_row_ids": a.get("removed_source_row_ids", [])}
