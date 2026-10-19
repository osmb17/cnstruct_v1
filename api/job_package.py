"""
Whole-job export package (Classic).

A job is the caller's saved structures that share Project + Job #. The
detailer picks which structure instances go in and in what order; each one
contributes exactly its CURRENT approved rows (Review & Correct -> Done), run
again through the same immutable-source checks an ordinary export uses
(classic_evidence.resolve). Anything stale, unapproved, foreign or not in the
job blocks the package with a reason; nothing is regenerated or guessed.

The package then renumbers every included bar once, job-wide
(vistadetail.engine.job_marks), on copies: approved and saved records are
never written. The audit record ("job_export") keeps the structure instance
ids, the approvals used, the original -> exported mark map and the exported
file's fingerprint.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from vistadetail.engine.job_marks import JobMarkError, assign_job_marks


class PackageBlocked(ValueError):
    """The package cannot be exported; `problems` says why, per structure."""

    def __init__(self, problems: list[dict[str, Any]]):
        self.problems = problems
        super().__init__("; ".join(p["reason"] for p in problems))


@dataclass
class PackageStructure:
    run_id: int
    structure_instance_id: str
    template: Any                       # engine template object
    template_name: str
    label: str
    bid_item: str
    sub_code: str
    approved_id: str
    source_run_id: str
    source_input_revision: str
    inputs: dict[str, Any]
    params_raw: dict[str, Any]
    bars: list[Any]                     # job-renumbered copies of the approved rows
    original_marks: list[str] = field(default_factory=list)

    @property
    def display_label(self) -> str:
        return self.label or self.template_name


@dataclass
class JobPackage:
    project: str
    job_number: str
    structures: list[PackageStructure]
    mark_map: list[dict[str, Any]]


# Approval statuses (classic_evidence.approved_state) and what they mean here.
_STATUS_REASON = {
    None: "not approved: open it, Review & Correct, then Done",
    "superseded": "approval is out of date: the structure was regenerated after it was approved",
    "inputs_changed": "approval is out of date: the saved inputs changed after approval",
    "engine_changed": "approval is out of date: the engine changed since; regenerate and re-approve",
    "missing": "approval record is unavailable; re-approve the structure",
}


def eligibility(run: dict[str, Any]) -> tuple[bool, str]:
    """(eligible, reason) for one loaded saved structure (see load_structure)."""
    approved = run.get("approved")
    status = approved.get("status") if approved else None
    if status == "current":
        return True, "approved"
    return False, _STATUS_REASON.get(status, f"approval status {status!r}")


def _same_job(run: dict[str, Any], project: str, job_number: str) -> bool:
    ji = run.get("job_info") or {}
    return (ji.get("Project") or "") == project and (ji.get("Job #") or "") == job_number


def build_package(owner: str | None, project: str, job_number: str, run_ids: list[int], *,
                  load_structure: Callable[[int], dict[str, Any] | None],
                  resolve_template: Callable[[str], Any],
                  build_params: Callable[[Any, dict[str, Any]], dict[str, Any]]) -> JobPackage:
    """
    Assemble the package for `run_ids` (in export order).

    `load_structure(run_id)` returns the caller's saved structure as
    /api/history/{id} does (canonical template, inputs, "approved" state,
    instance id and labels), or None when it is not the caller's.
    """
    from api import classic_evidence as evidence

    problems: list[dict[str, Any]] = []
    if not run_ids:
        raise PackageBlocked([{"run_id": None, "reason": "select at least one structure"}])
    if len(set(run_ids)) != len(run_ids):
        raise PackageBlocked([{"run_id": None, "reason": "a structure is selected twice"}])

    loaded: list[dict[str, Any]] = []
    for rid in run_ids:
        run = load_structure(rid)
        if run is None:
            problems.append({"run_id": rid, "reason": "saved structure not found"})
            continue
        if not _same_job(run, project, job_number):
            problems.append({"run_id": rid, "reason": "saved structure belongs to a different job"})
            continue
        ok, reason = eligibility(run)
        if not ok:
            problems.append({"run_id": rid, "structure_instance_id": run.get("structure_instance_id"),
                             "reason": f"{run.get('structure_label') or run['template']}: {reason}"})
            continue
        loaded.append(run)
    if problems:
        raise PackageBlocked(problems)

    resolved = []
    for run in loaded:
        approved = run["approved"]
        template = resolve_template(run["template"])
        try:
            bars, record = evidence.resolve(
                owner, template.name, run["inputs"], approved["source_run_id"],
                approved["source_input_revision"], approved["rows"],
                context={"Project": project, "Job #": job_number})
        except (ValueError, TypeError, OverflowError) as exc:
            problems.append({"run_id": run["id"], "structure_instance_id": run["structure_instance_id"],
                             "reason": f"{run.get('structure_label') or run['template']}: {exc}"})
            continue
        params = record.get("source_params")
        if params is None:
            params = build_params(template, run["inputs"])
        resolved.append((run, template, bars, params))
    if problems:
        raise PackageBlocked(problems)

    try:
        renumbered, mapping = assign_job_marks(
            [(run["structure_instance_id"], bars) for run, _t, bars, _p in resolved])
    except JobMarkError as exc:
        raise PackageBlocked([{"run_id": None, "reason": f"bar marks: {exc}"}]) from exc

    structures = []
    for (run, template, bars, params), new_bars in zip(resolved, renumbered):
        approved = run["approved"]
        structures.append(PackageStructure(
            run_id=int(run["id"]), structure_instance_id=run["structure_instance_id"],
            template=template, template_name=template.name,
            label=run.get("structure_label") or "", bid_item=run.get("bid_item") or "",
            sub_code=run.get("sub_code") or "", approved_id=approved["approved_id"],
            source_run_id=approved["source_run_id"],
            source_input_revision=approved["source_input_revision"],
            inputs=run["inputs"], params_raw=params, bars=new_bars,
            original_marks=[str(b.mark or "") for b in bars]))
    return JobPackage(project=project, job_number=job_number, structures=structures,
                      mark_map=[asdict(m) for m in mapping])


def summary(package: JobPackage) -> dict[str, Any]:
    """JSON-safe description of a package (preview and audit)."""
    from web.pdf_gen import takeoff_by_size
    structures = []
    for s in package.structures:
        marks = [b.mark for b in s.bars]
        structures.append({
            "run_id": s.run_id, "structure_instance_id": s.structure_instance_id,
            "template": s.template_name, "structure_label": s.label, "bid_item": s.bid_item,
            "sub_code": s.sub_code, "approved_id": s.approved_id, "source_run_id": s.source_run_id,
            "source_input_revision": s.source_input_revision, "row_count": len(s.bars),
            "marks": marks, "weight_lb": round(sum(r["weight_lb"] for r in takeoff_by_size(s.bars)), 1),
        })
    return {"project": package.project, "job_number": package.job_number,
            "structures": structures, "mark_map": package.mark_map,
            "takeoff": takeoff_by_size([b for s in package.structures for b in s.bars])}


def audit_record(package: JobPackage, artifact_sha256: str, media_type: str) -> dict[str, Any]:
    """The append-only "job_export" evidence record for one exported file."""
    from api import classic_evidence as evidence
    body = summary(package)
    body.pop("takeoff", None)
    record_id = evidence.digest(["job_export", body, artifact_sha256])
    return evidence.event("job_export", id=record_id, job={"Project": package.project,
                                                           "Job #": package.job_number},
                          structures=body["structures"], mark_map=body["mark_map"],
                          artifact_sha256=artifact_sha256, media_type=media_type)
