"""
CNSTRUCT API.

A thin FastAPI layer over the existing rebar engine.  It imports the engine
(it does NOT modify it), so the engine test suite stays authoritative.  This is
the backend for app.cnstruct.io (deployed on Fly.io); the same process runs
auth-free on localhost for development.

Run locally:
    uvicorn api.main:app --reload --port 8000
    open http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from api import performance_trace as _perf

import base64
import csv
import hashlib
import io
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time
from collections import OrderedDict, deque
from typing import Any, Optional

# Use a non-interactive matplotlib backend before web.diagram_gen imports pyplot,
# so diagram rendering works in this headless server process.
with _perf.stage("matplotlib_import"):
    import matplotlib
    matplotlib.use("Agg")

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, PrivateAttr

from vistadetail.engine.calculator import (
    barlist_to_rows,
    barlist_total_weight_lb,
    generate_barlist,
)
from vistadetail.engine.reasoning_logger import ReasoningLogger
from vistadetail.engine.bend_types import TYPE17_FORM_UNKNOWN
from vistadetail.engine.templates import (
    TEMPLATE_NAMES,
    TEMPLATE_REGISTRY,
    alias_seed_inputs,
    resolve_template as _resolve_registry_name,
)
from vistadetail.engine.units import parse_ft_in
with _perf.stage("drawing_imports"):
    from web import bar_zones, diagram_gallery, diagram_gen

from api.serializers import (
    bar_row_to_dict,
    input_field_to_dict,
    log_lines_to_list,
)
from api.auth import IS_SERVER, effective_plan, gate, is_admin, require_admin, require_user

# Error tracking (opt-in): active only when SENTRY_DSN is set, so local dev
# stays untouched. Init at import time, before serving.
_SENTRY_DSN = os.environ.get("SENTRY_DSN", "").strip()
if _SENTRY_DSN:
    try:
        import sentry_sdk
        sentry_sdk.init(dsn=_SENTRY_DSN, traces_sample_rate=0.0, send_default_pii=False)
    except Exception as _exc:  # never let telemetry wiring take the API down
        logging.getLogger("cnstruct").warning("Sentry init failed: %s", _exc)

# Preferred template display order. Unknown/extra templates are
# appended in registry order so nothing silently disappears.
_PREFERRED_ORDER = [
    "G2 Inlet", "G2 Inlet Top", "G2 Expanded Inlet", "G2 Expanded Inlet Top",
    "G Inlet",
    "Straight Headwall", "L Headwall",
    "Box Culvert", "Double Box Culvert", "Junction Structure",
    "Box Culvert Wingwall",
]


def ordered_template_names() -> list[str]:
    ordered = [t for t in _PREFERRED_ORDER if t in TEMPLATE_REGISTRY]
    ordered += [t for t in TEMPLATE_NAMES if t not in _PREFERRED_ORDER]
    return ordered


app = FastAPI(
    title="CNSTRUCT API",
    version="1.0.0",
    description="Rebar barlist engine: shared backend for desktop and web.",
    # App-level policy: authenticate every route, then require an active Pro plan
    # on the real-work paths. gate handles public-path and local-mode exemptions.
    dependencies=[Depends(gate)],
    # On the hosted server, don't publish interactive docs / the OpenAPI schema —
    # they enumerate the admin + billing routes to anonymous callers. Kept on
    # locally so dev still has Swagger.
    **({"docs_url": None, "redoc_url": None, "openapi_url": None} if IS_SERVER else {}),
)

# Vista Bids (internal opportunity dashboard): own router, admin-only on the server.
from api.bids import router as _bids_router  # noqa: E402
app.include_router(_bids_router)

# Bar Entry (saved jobs + revisions): own router, Vista staff only.
from api.freestyle import router as _freestyle_router  # noqa: E402
app.include_router(_freestyle_router)

# CORS policy.
#
# Server deploys set CNSTRUCT_CORS_ORIGINS (comma-separated exact origins,
# e.g. "https://app.cnstruct.io") and get exactly that list. Without it (local
# dev) only localhost/127.0.0.1 origins are allowed: the API binds to loopback,
# but loopback is still reachable from any web page open in the user's browser,
# and a wildcard origin would let any site the user visits drive this API
# (read job history, spend Anthropic credits, etc.). A public site like
# https://evil.example does not match and is blocked.
import os as _os

_explicit_origins = [
    o.strip() for o in _os.environ.get("CNSTRUCT_CORS_ORIGINS", "").split(",") if o.strip()
]


# Fail closed on tenant isolation: without DATABASE_URL the API falls back to
# the single-user local SQLite store, whose queries are not scoped by user.
# A server must never serve several Clerk users from that store.
def _require_scoped_store_on_server(is_server: bool, has_db: bool) -> None:
    if is_server and not has_db:
        raise RuntimeError("DATABASE_URL is required in server mode (the local SQLite store "
                           "is single-user and not scoped per account)")


from api import db as _db_for_startup  # noqa: E402
_require_scoped_store_on_server(IS_SERVER, _db_for_startup.HAS_DB)


# Baseline security headers on the hosted server. setdefault() so CORS headers
# added by the middleware above are never clobbered. Local dev is left alone.
if IS_SERVER:
    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        return resp


# ── Rate limiting (hosted server only) ────────────────────────────────────────
# A lightweight per-IP fixed-window limiter to protect the single Fly machine
# and cap runaway cost on the AI/compute routes. In-memory per worker (2 workers
# => effective 2x); fine at this scale, no Redis. Not a substitute for auth.
_RL_LOCK = threading.Lock()
_RL_HITS: dict[str, deque] = {}
# Heavier limit on compute/AI/export paths; a looser default everywhere else.
_RL_HEAVY_PREFIXES = ("/api/generate", "/api/export", "/api/assistant",
                      "/api/cut-plan",
                      # Public (token-gated) and engine-validating — keep it on
                      # the tight budget so the open endpoint can't be hammered.
                      "/api/order-form",
                      # Minting an AR share runs the engine + GLB build.
                      "/api/share")
_RL_HEAVY = (40, 60)     # 40 requests / 60s per IP on heavy routes
# Diagrams redraw live as the user types (both the app gallery and the public
# order form), so a working session legitimately fires dozens per minute.
# Their own bucket keeps that from starving form loads / generates / shares
# on the shared heavy budget (field failure: Waldo, 2026-08-03).
_RL_MEDIUM = (150, 60)
_RL_DEFAULT = (240, 60)  # 240 requests / 60s per IP otherwise


def _rl_bucket(path: str) -> tuple[str, int, int]:
    """(bucket id, limit, window) for a path. Diagram traffic is bursty by
    design and must not share a bucket with anything a user is blocked on."""
    if path.startswith("/api/diagram") or (
            path.startswith("/api/order-form") and path.endswith("/diagram")):
        return ("med",) + _RL_MEDIUM
    if any(path.startswith(p) for p in _RL_HEAVY_PREFIXES):
        return ("heavy",) + _RL_HEAVY
    return ("std",) + _RL_DEFAULT


def _rl_allow(key: str, limit: int, window: int) -> tuple[bool, int]:
    """Fixed-window check. Returns (allowed, retry_after_seconds)."""
    now = time.time()
    cutoff = now - window
    with _RL_LOCK:
        dq = _RL_HITS.get(key)
        if dq is None:
            dq = _RL_HITS[key] = deque()
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            return False, int(dq[0] + window - now) + 1
        dq.append(now)
        # Opportunistic cleanup so one-off IPs don't accumulate forever.
        if len(_RL_HITS) > 4096:
            for k in [k for k, d in _RL_HITS.items() if not d or d[-1] < cutoff]:
                del _RL_HITS[k]
        return True, 0


if IS_SERVER:
    @app.middleware("http")
    async def _rate_limit(request: Request, call_next):
        if request.method != "OPTIONS":
            bucket, limit, window = _rl_bucket(request.url.path)
            # Fly forwards the real client IP here; request.client is the proxy.
            ip = request.headers.get("fly-client-ip") or (
                request.client.host if request.client else "?"
            )
            allow, retry = _rl_allow(f"{bucket}|{ip}", limit, window)
            if not allow:
                return JSONResponse(
                    {"detail": "Rate limit exceeded. Please slow down."},
                    status_code=429,
                    headers={"Retry-After": str(retry)},
                )
        return await call_next(request)


# Unhandled exceptions must become a RESPONSE here, inside CORS, so the 500
# still gets Access-Control-Allow-Origin on its way out. Starlette's own
# ServerErrorMiddleware sits OUTSIDE every middleware registered here, so a
# crash it handles ships CORS-less and the browser replaces the real message
# with an opaque network error — Safari just says "Load failed". That is what
# hid a broken orders INSERT for two days (field failure, 2026-08-07): the
# server knew exactly what was wrong and the browser threw the message away.
@app.middleware("http")
async def _cors_safe_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        # Keep the traceback going to the logs (and Sentry, when configured);
        # only the client-facing body is generic.
        logging.getLogger("cnstruct").exception(
            "Unhandled error on %s %s", request.method, request.url.path)
        if _SENTRY_DSN:
            try:
                import sentry_sdk
                sentry_sdk.capture_exception()
            except Exception:
                pass
        return JSONResponse(
            {"detail": "Something went wrong on our end. Please try again, "
                       "and let us know if it keeps happening."},
            status_code=500,
        )


# Compress responses. The diagram gallery is base64 PNG inside JSON — base64
# expands the bytes 4/3 and gzip claws most of that back, so this is a real
# cut in transfer time on the biggest payload the app sends. Registered BEFORE
# CORS so it stays INNER to it (CORS must remain outermost, see below).
# compresslevel 1, not the default 9. Measured on a 751KB G2 Inlet gallery:
# level 1 -> 546KB, level 9 -> 534KB. The PNG bytes are already deflated, so the
# higher levels buy 2% for ~60% more CPU, and CPU is the scarce resource on a
# 1-vCPU box (a cached response still pays this on every hit).
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=1)

app.add_middleware(_perf.TimingMiddleware)

# CORS is registered LAST so it is the OUTERMOST middleware: responses created
# by inner middleware (the 429 above, and the 500 handler) must still pass
# through it. Registered earlier, a cross-origin error ships without
# Access-Control-Allow-Origin and the browser hides it behind an opaque
# network error — Safari shows a bare "Load failed" instead of the real
# message (field failures, 2026-08-03 and 2026-08-07).
if _explicit_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_explicit_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "X-CNSTRUCT-Evidence-ID", "Server-Timing", "X-CNStruct-Trace"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "X-CNSTRUCT-Evidence-ID", "Server-Timing", "X-CNStruct-Trace"],
    )


# ── Request models ───────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    template: str
    inputs: dict[str, Any] = {}
    call_ai: bool = False
    # Optional job header (Project, Job #, Detailer) — used by PDF export.
    job_info: dict[str, str] = {}
    # Optional explicit rows: the on-screen (possibly user-edited) barlist in
    # the bar_row_to_dict JSON shape. Requires a matching immutable source
    # run/revision and row IDs; validated corrections overlay that source.
    bars: Optional[list[dict[str, Any]]] = None
    # Who edited the rows — stamped on the export as "Edited by".
    edited_by: str = ""
    source_run_id: Optional[str] = None
    source_input_revision: Optional[str] = None
    _evidence: Optional[dict[str, Any]] = PrivateAttr(default=None)
    _evidence_owner: Optional[str] = PrivateAttr(default=None)


class ClassicConfirmationRequest(BaseModel):
    source_run_id: str
    source_row_id: str
    correction_id: Optional[str] = None


@app.post("/api/classic/confirmations")
def classic_confirm(req: ClassicConfirmationRequest, user: Optional[str] = Depends(require_user)):
    from api import classic_evidence
    try:
        return classic_evidence.confirm(user, req.source_run_id, req.source_row_id, req.correction_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/classic/candidates")
def classic_candidates(reviewed: Optional[bool] = None, user: Optional[str] = Depends(require_user)):
    """Downloadable evidence for review, never an installed gold fixture."""
    from api import classic_evidence
    return {"schema_version": 1, "gold": False, "candidates": classic_evidence.candidates(user, reviewed)}


@app.get("/api/classic/evidence/{evidence_id}")
def classic_evidence_get(evidence_id: str, user: Optional[str] = Depends(require_user)):
    from api import classic_evidence
    records = classic_evidence.read(user, evidence_id)
    if not records:
        raise HTTPException(status_code=404, detail="Evidence not found")
    return records[0]


class CageCalloutRequest(BaseModel):
    text: str
    # The form's cover / top / bottom clearance, so a stated CAGE size can be
    # offered back as an exact hole size. Optional; template defaults if absent.
    current: Optional[dict[str, Any]] = None


class SaveRunRequest(BaseModel):
    template: str
    inputs: dict[str, Any] = {}
    job_info: dict[str, str] = {}
    mark_count: int = 0
    total_bars: int = 0
    total_weight_lb: float = 0.0
    # The engine run behind this save (Generate's source_run_id). A saved
    # structure's approval is current only while it belongs to this run.
    source_run_id: Optional[str] = None
    # The saved row this workspace was opened from / last saved to. Consulted
    # only when the job holds several instances of the template (409 otherwise
    # ambiguous); single-instance jobs keep the (template, project, job #) upsert.
    run_id: Optional[int] = None
    # "Save as a new instance": add a new instance of this job's structure
    # (copied from this saved row) holding these inputs, in one atomic write.
    new_instance_from: Optional[int] = None


class ApproveRunRequest(GenerateRequest):
    """Review & Correct -> Done: the complete on-screen rows the detailer
    approved, bound to the engine run they were reviewed against."""
    review_id: Optional[int] = None
    mark_count: int = 0
    total_bars: int = 0
    total_weight_lb: float = 0.0
    run_id: Optional[int] = None


class StructureMetaRequest(BaseModel):
    """Optional job-package labels for one saved structure instance."""
    structure_label: str = Field(default="", max_length=120)
    bid_item: str = Field(default="", max_length=60)
    sub_code: str = Field(default="", max_length=60)


class ReviewRowIn(BaseModel):
    """One corrected bar in a review: the (predicted, corrected) pair + why."""
    mark: str = ""
    status: str = "edited"                       # edited | added | deleted
    note: str = ""
    original: Optional[dict[str, Any]] = None    # None for added rows
    corrected: Optional[dict[str, Any]] = None   # None for deleted rows
    # Engine row identity (classic_evidence source row) — "" for added rows.
    source_row_id: str = ""


class SaveReviewRequest(BaseModel):
    id: Optional[int] = None      # re-save from the same session updates in place
    # One logical correction session per engine run: Save, Export reviewed CSV
    # and Done all upsert the same review row by this key (idempotent), so the
    # correction reaches Weekly Review exactly once. "" = legacy behaviour.
    session_key: str = ""
    source_run_id: str = ""       # the immutable engine run the edits are against
    source: str = "classic"       # classic (engine run) | pro (extraction job)
    template: str = ""            # template name (classic) or source PDF (pro)
    job_info: dict[str, str] = {}
    inputs: dict[str, Any] = {}   # classic form inputs, so the run is reproducible
    pro_job_id: str = ""
    overall_note: str = ""
    row_count: int = 0            # barlist size at review time
    rows: list[ReviewRowIn] = []


class FeedbackItemKey(BaseModel):
    """Identity of one correction in the flywheel: review row, classic job id."""
    job_id: str
    row_idx: int
    field: str = ""   # informational — classic triage is per row, not per field


class FeedbackTriageRequest(BaseModel):
    items: list[FeedbackItemKey] = []
    status: str = "pending"       # pending | gold | bug | dismissed


class BugStatusRequest(BaseModel):
    items: list[FeedbackItemKey] = []
    status: str = "open"          # open | resolved
    resolution: str = ""


class OrderFileIn(BaseModel):
    """One attached plan sheet: base64 data URI (or bare base64), PDF only."""
    name: str = ""
    data: str = ""


class OrderSubmitRequest(BaseModel):
    """A contractor's submission from the public order form."""
    template: str
    inputs: dict[str, Any] = {}
    contact: dict[str, str] = {}   # name, company, email, phone
    project: str = ""
    notes: str = ""
    needed_by: str = ""            # YYYY-MM-DD or ""
    caltrans_year: str = ""        # plan-set year, "" = not sure
    files: list[OrderFileIn] = []


class OrderStatusRequest(BaseModel):
    status: str = "new"            # new | opened | quoted | done


class OrderLinkCreateRequest(BaseModel):
    label: str = ""                # e.g. the GC or project this link goes to


class AssistantKeyRequest(BaseModel):
    key: str


class AssistantChatRequest(BaseModel):
    template: str
    inputs: dict[str, Any] = {}
    messages: list[dict[str, str]] = []


class AssistantProChatRequest(BaseModel):
    """PRO-mode Ray: grounded in an extraction job the client already holds.

    The PRO backend is a separate service (often on the user's machine), so the
    client sends the context up rather than this API fetching it: job metadata,
    the per-page sheet index, and the extracted rows in compact form.
    """
    job: dict[str, Any] = {}
    sheets: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    messages: list[dict[str, str]] = []


class AssistantExplainRequest(BaseModel):
    template: str
    inputs: dict[str, Any] = {}


class AssistantChangesRequest(BaseModel):
    """"What changed and why" between the previously generated inputs and now."""
    template: str
    inputs: dict[str, Any] = {}
    prev_inputs: dict[str, Any] = {}


class GrantRequest(BaseModel):
    user_id: str
    plan: str = "pro"


# ── Routes ─────────────────────────────────────────────────────────────────

@app.on_event("startup")
def _init_db_on_startup() -> None:
    """Create DB tables on boot when a database is configured (server only)."""
    from api import db
    if db.HAS_DB:
        try:
            db.init_db()
        except Exception as exc:  # don't take the API down on a migration hiccup
            import logging
            logging.getLogger("cnstruct").warning("DB init failed: %s", exc)
    try:                                 # daily Bid Search refresh; never blocks boot
        from api import bid_collector
        bid_collector.start()
    except Exception as exc:
        import logging
        logging.getLogger("cnstruct").warning("bid collector not started: %s", exc)


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Cheap liveness check (used by Fly). Does not touch the database."""
    return {"status": "ok", "templates": len(TEMPLATE_REGISTRY)}


@app.get("/api/ready")
def ready() -> dict[str, Any]:
    """Deep readiness check: verifies the database when one is configured.

    Kept separate from /api/health so a transient Neon cold-start doesn't cause
    Fly to restart the machine; external uptime monitors can watch this one.
    """
    from api import db
    if db.HAS_DB and not db.ping():
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ready"}


@app.get("/api/me")
def me(request: Request, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """The signed-in user's id and effective plan (unmetered owner locally)."""
    if user is None:
        return {"user_id": None, "email": None, "plan": "pro", "is_admin": True}
    email = getattr(request.state, "clerk_email", None)
    role_admin = getattr(request.state, "clerk_admin", False)
    return {
        "user_id": user,
        "email": email,
        "plan": effective_plan(user, email, role_admin),
        "is_admin": is_admin(user, email, role_admin),
    }


class ProfileRequest(BaseModel):
    """Business profile fields; all optional (see api/profile.FIELDS)."""
    profile: dict[str, Any] = {}


@app.get("/api/profile")
def get_profile(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """The signed-in user's saved business profile (empty strings if unset)."""
    from api import profile as profile_store
    return {"profile": profile_store.get_profile(user)}


@app.put("/api/profile")
def put_profile(req: ProfileRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Save the business profile (name, logo, address, ...) for this user."""
    from api import profile as profile_store
    return {"profile": profile_store.set_profile(user, req.profile)}


def _export_rows(template, req: "GenerateRequest", user=None):
    """Resolve client rows only against immutable, caller-owned engine evidence."""
    from api import classic_evidence as evidence
    params = _build_params(template, req.inputs)
    run_id, revision = req.source_run_id, req.source_input_revision
    try:
        if not run_id and req.bars is None:
            bars, params, _log = _generate_bars(template, req.inputs, req.call_ai)
            source = evidence.snapshot(user, template.name, req.inputs, bars, params=params,
                                       template_version=getattr(template, "version", None))
            run_id, revision = source["id"], source["source_input_revision"]
        bars, record = evidence.resolve(user, template.name, req.inputs, run_id, revision, req.bars,
                                        editor=req.edited_by, context=req.job_info)
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record["job_context"] = req.job_info
    req._evidence, req._evidence_owner = record, user
    return bars, record["source_params"] if record["source_params"] is not None else params


def _record_classic_export(req, response):
    """Record final rows and artifact hash only after its writer succeeded."""
    from api import classic_evidence as evidence
    if req._evidence:
        record = {**req._evidence, "kind": "export", "media_type": response.media_type,
                  "artifact_sha256": hashlib.sha256(response.body).hexdigest()}
        record["id"] = evidence.digest([record["id"], record["artifact_sha256"], req.job_info])
        evidence.append(req._evidence_owner, [record])
        response.headers["X-CNSTRUCT-Evidence-ID"] = record["id"]
    return response


def _stamp_edited(job_info: dict, req: "GenerateRequest") -> dict:
    """Add the "Edited by" line when the client sent edited rows."""
    if req.bars and req.edited_by.strip():
        job_info = dict(job_info)
        job_info["Edited by"] = req.edited_by.strip()
    return job_info


def _export_context(req: "GenerateRequest", user: Optional[str]) -> tuple[dict, dict]:
    """(business, job_info) for an export: load the user's profile and default
    the detailer to the profile name when the request left it blank."""
    from api import profile as profile_store
    business = profile_store.get_profile(user)
    job_info = {k: v for k, v in (req.job_info or {}).items() if v}
    if not job_info.get("Detailer") and business.get("detailer_name"):
        job_info["Detailer"] = business["detailer_name"]
    return business, job_info


@app.get("/api/templates")
def list_templates() -> dict[str, Any]:
    """Return template display names in preferred UI order."""
    return {"templates": ordered_template_names()}


# NOTE: declared before /api/templates/{name} so "index" isn't eaten as a name.
@app.get("/api/templates/index")
def template_index() -> dict[str, Any]:
    """Search index: Caltrans plan sheets + detailer terms per template.

    Powers the find-by-sheet box (Dane 7-14: type the Caltrans page number or
    the unit name and the structure pops up).
    """
    from vistadetail.engine.templates import PLAN_INDEX
    entries = [
        {
            "name": name,
            "plans": PLAN_INDEX.get(name, {}).get("plans", []),
            "terms": PLAN_INDEX.get(name, {}).get("terms", []),
        }
        for name in ordered_template_names()
    ]
    return {"entries": entries}


@app.get("/api/templates/{name}")
def get_template(name: str) -> dict[str, Any]:
    """Return one template's input schema so a frontend can render its form."""
    template = _resolve_registry_name(name)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {name!r}")

    # Mark "advanced" (secondary) fields — everything not in PRIMARY_INPUTS —
    # so the UI can tuck them into an Advanced expander.
    try:
        from web import defaults as _defaults
        secondary = {f.name for f in _defaults.get_secondary_inputs(template)}
        display_groups = _defaults.DISPLAY_GROUPS.get(template.name, {})
    except Exception:
        secondary = set()
        display_groups = {}

    inputs = []
    for f in template.inputs:
        d = input_field_to_dict(f)
        d["advanced"] = f.name in secondary
        if f.name in display_groups:            # form grouping only
            d["group"] = display_groups[f.name]
        inputs.append(d)

    return {
        "name": template.name,
        "version": getattr(template, "version", ""),
        "inputs": inputs,
    }


def _build_params(template, inputs: dict[str, Any]) -> dict[str, Any]:
    """Build params_raw from request inputs.

    Takes provided inputs, parses feet-inches strings for *_ft float fields, and
    falls back to each field's default when missing. Raises HTTPException(422)
    on an unparseable dimension.
    """
    params_raw: dict[str, Any] = {}
    for f in template.inputs:
        if f.name in inputs:
            val = inputs[f.name]
            if isinstance(val, str) and val.strip() == "":
                # Blank input → fall back to the default (None for optional fields),
                # unless the field says a cleared value means "not given".
                params_raw[f.name] = None if getattr(f, "blank_is_none", False) else f.default
                continue
            if f.dtype == float and f.name.endswith("_ft") and isinstance(val, str):
                parsed = parse_ft_in(val)
                if parsed is None:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Cannot parse dimension {val!r} for field {f.name!r}",
                    )
                val = parsed
            params_raw[f.name] = val
        else:
            params_raw[f.name] = f.default
    return params_raw


def _add_diagram_annotations(params_raw: dict[str, Any]) -> dict[str, Any]:
    """Synthetic _ft keys the live diagram uses for dimension labels.

    Lives in web/diagram_gallery.py so the PDF export annotates identically;
    kept here as the name the routes already call.
    """
    return diagram_gallery.add_diagram_annotations(params_raw)


def _resolve_template(name: str, req: Any = None):
    # resolve_template also honors retired display names (TEMPLATE_ALIASES) so
    # saved-history runs keep opening after a template rename.
    template = _resolve_registry_name(name)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {name!r}")
    # When templates MERGED (the G family -> one "G Inlet" with an inlet_type),
    # the retired name is what carried the variant. Seed it back onto the
    # request, or a stale client sending "G3 Inlet" would silently generate a
    # G1 barlist. Only fills what the caller didn't send.
    if req is not None and name != template.name:
        req.inputs = alias_seed_inputs(name, getattr(req, "inputs", None))
    return template


def _generate_bars(template, inputs: dict[str, Any], call_ai: bool = False):
    """Build params and run the engine. Returns (bars, params_raw, log)."""
    params_raw = _build_params(template, inputs)
    log = ReasoningLogger(None)
    try:
        bars = generate_barlist(template, params_raw, log, call_ai=call_ai)
    except ValueError as exc:
        # Input validation / out-of-bounds — a client error, not a server bug.
        raise HTTPException(status_code=422, detail=str(exc))
    return bars, params_raw, log


def _filename_part(text: str) -> str:
    """One filename segment: letters, digits, '.', '-' and '_' only.

    Job # and Unit are typed by the user and land inside a quoted
    Content-Disposition header, so anything else (quotes, slashes, CR/LF)
    becomes '_' rather than reaching the header or a path.
    """
    out = "".join(c if (c.isalnum() and c.isascii()) or c in ".-_" else "_"
                  for c in str(text or "").strip())
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("._")


def _safe_filename(template_name: str, ext: str, job_info: dict | None = None,
                   suffix: str = "barlist") -> str:
    """<Job#>_<Unit>_<Template>[_<suffix>].<ext>, or the old
    <Template>_<suffix>.<ext> when neither Job # nor Unit is given.

    An empty Job # or Unit is simply left out, so "Unit 3" with no job number
    gives Unit_3_G2_Inlet.pdf. The default "barlist" suffix only appears on
    the old form; other suffixes (cutplan, asa_release) always appear.
    """
    ji = job_info or {}
    lead = [p for p in (_filename_part(ji.get("Job #", "")),
                        _filename_part(ji.get("Unit", ""))) if p]
    name = _filename_part(template_name) or "barlist"
    if not lead:
        return f"{name}_{suffix}.{ext}"
    tail = [] if suffix == "barlist" else [suffix]
    return "_".join(lead + [name] + tail) + f".{ext}"


@app.post("/api/cage/callout")
def cage_callout(req: CageCalloutRequest) -> dict[str, Any]:
    """Read a circular-cage callout written the way a pier note or Dane writes
    it, and hand back the form fields it fills.

    The engine owns the reader (vistadetail/engine/rules/cage_lingo.py); the
    app applies the fields it returns and shows the "understood" line, so
    what the box did is visible in the form rather than hidden behind it.
    Pure text in, no engine run, so it sits on the light rate bucket.
    """
    from vistadetail.engine.rules.cage_lingo import parse_cage_lingo
    text = (req.text or "").strip()
    if len(text) > 2000:
        raise HTTPException(status_code=413, detail="callout too long")
    current = {k: v for k, v in (req.current or {}).items()
               if k in ("cover_in", "top_clear_in", "bot_clear_in")}
    return parse_cage_lingo(text, current=current)


@app.post("/api/generate")
def generate(req: GenerateRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Run the engine for one template invocation and return the barlist."""
    template = _resolve_template(req.template, req)
    bars, _params_raw, log = _generate_bars(template, req.inputs, req.call_ai)
    from api import classic_evidence as evidence
    source = evidence.snapshot(user, template.name, req.inputs, bars, params=_params_raw,
                               template_version=getattr(template, "version", None))
    lines = log.get_lines()
    return {
        "source_run_id": source["id"],
        "source_input_revision": source["source_input_revision"],
        "engine_version": source["engine_version"],
        "source_inputs": req.inputs,
        "template": template.name,
        "bars": [{**bar_row_to_dict(b), "source_row_id": rid,
                  "trust_state": "ENGINE_GENERATED"}
                 for rid, b in zip(source["rows"], bars)],
        "total_weight_lb": barlist_total_weight_lb(bars),
        "mark_count": len({b.mark for b in bars}),
        "total_bars": sum(b.qty for b in bars),
        "warnings": [m for (_, tag, m, _, _) in lines if tag.strip() == "WARN"],
        "log": log_lines_to_list(lines),
    }


_BEND_SHAPES_CACHE: tuple[dict[str, Any], str] | None = None


def _bend_shapes_payload() -> tuple[dict[str, Any], str]:
    """The bend reference payload and its ETag. Built once per process."""
    global _BEND_SHAPES_CACHE
    if _BEND_SHAPES_CACHE is None:
        from web import shapes as _shapes
        from vistadetail.engine.bend_types import BEND_TYPE_DESC, BEND_TYPE_DIMS

        payload = _shapes.bend_shape_geometry()
        payload["bend_types"] = {
            num: {"desc": BEND_TYPE_DESC.get(num, ""), "dims": dims}
            for num, dims in BEND_TYPE_DIMS.items()
        }
        body = json.dumps(payload, sort_keys=True, default=str)
        etag = '"' + hashlib.sha256(body.encode()).hexdigest()[:16] + '"'
        _BEND_SHAPES_CACHE = (payload, etag)
    return _BEND_SHAPES_CACHE


@app.get("/api/pro/job-token/{job_id}")
def pro_job_token(job_id: str, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Retired: this API no longer signs PRO job URLs.

    It used to sign ANY job id for ANY signed-in user (it has no view of who
    owns a PRO job). Signed read links are now minted by the PRO backend itself
    (GET /api/v1/jobs/{id}/link-token), only for the job's owner or an admin,
    and only for GET/HEAD of sheet images, downloads and exports.

    Kept as a route so older web builds get a clean "not enabled" answer and
    fall back, instead of a 404.
    """
    return {"enabled": False, "job_id": job_id, "retired": True}


@app.get("/api/bend-shapes")
def bend_shapes(request: Request, response: Response) -> Any:
    """Leg geometry + dimension letters for every bar shape, plus what each
    bend type is and which dimensions it defines.

    Static reference data, fetched once so expanding a barlist row can draw the
    lettered bend detail and name its bend type client-side with no round trip.

    Validated with an ETag rather than a plain max-age: the payload changes
    whenever a shape is redrawn or a bend type is corrected, and a stale copy
    would mislabel a bar's legs. must-revalidate keeps repeat loads cheap (a
    304 is a couple hundred bytes) while a deploy takes effect immediately.
    """
    payload, etag = _bend_shapes_payload()
    response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
    response.headers["ETag"] = etag
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=dict(response.headers))
    return payload


@app.get("/api/bend-figure/{bend_type}")
def bend_figure(bend_type: str, request: Request, v: str = "") -> Response:
    """The bar-bend chart figure for one bend type, as a PNG.

    Fetched lazily when a row is expanded rather than bundled into
    /api/bend-shapes: there are 20 of these and they total roughly 800KB, so
    inlining them would put the whole set on every session to show one.

    Cached by content, not by time. A redrawn figure keeps its filename, so a
    plain max-age would leave browsers showing the old artwork until it expired.
    The app appends ?v=<content hash> (served in /api/bend-shapes, which is
    itself ETag-validated), so a redraw changes the URL and is picked up at
    once, while an unchanged figure can be cached indefinitely. Without ?v we
    fall back to revalidating, since we cannot tell a stale URL from a fresh one.
    """
    from web import shapes as _shapes

    png = _shapes.bend_figure_bytes(bend_type)
    if png is None:
        raise HTTPException(status_code=404, detail=f"No figure for bend type {bend_type}")
    etag = '"' + hashlib.sha256(png).hexdigest()[:16] + '"'
    cache = ("public, max-age=31536000, immutable" if v
             else "public, max-age=0, must-revalidate")
    headers = {"Cache-Control": cache, "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=png, media_type="image/png", headers=headers)


def _render_iso(template_name: str, params_raw: dict[str, Any]) -> bytes | None:
    """3D isometric PNG for the template + inputs, or None (no iso / render fail)."""
    return diagram_gallery._render_iso(template_name, params_raw)


# ── Diagram response cache ────────────────────────────────────────────────────
# A full gallery is 2-5 matplotlib renders (up to ~450KB of PNG). On the single
# shared vCPU that is seconds, and the same (template, params) is asked for over
# and over: every user lands on the same defaults, flipping templates and back
# re-asks, and an input the diagram does not use still re-fires the request.
# Cache the finished response body, keyed on the params the renderers actually
# see. In-memory per worker; bounded by BOTH entry count and total bytes so two
# workers cannot eat the 1GB machine.
_DIAG_CACHE: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
_DIAG_CACHE_LOCK = threading.Lock()
_DIAG_CACHE_MAX_ENTRIES = 48
_DIAG_CACHE_MAX_BYTES = 24 * 1024 * 1024   # per worker
_DIAG_CACHE_BYTES = 0
_DIAG_SIZES: dict[str, int] = {}           # key -> its charge against the byte cap


def _diag_cache_key(template_name: str, params_raw: dict[str, Any]) -> str:
    """Stable key over the rendered inputs. default=str so any stray non-JSON
    value (Decimal, date) keys deterministically instead of raising."""
    return template_name + "\x00" + json.dumps(params_raw, sort_keys=True, default=str)


def _diag_cache_get(key: str) -> dict[str, Any] | None:
    with _DIAG_CACHE_LOCK:
        hit = _DIAG_CACHE.get(key)
        if hit is not None:
            _DIAG_CACHE.move_to_end(key)
        return hit


def _diag_cache_put(key: str, payload: dict[str, Any], size: int) -> None:
    global _DIAG_CACHE_BYTES
    if size > _DIAG_CACHE_MAX_BYTES:
        return                      # a single monster entry never evicts the rest
    with _DIAG_CACHE_LOCK:
        if key in _DIAG_CACHE:
            return
        _DIAG_CACHE[key] = payload
        _DIAG_CACHE_BYTES += size
        _DIAG_SIZES[key] = size
        while _DIAG_CACHE and (len(_DIAG_CACHE) > _DIAG_CACHE_MAX_ENTRIES
                               or _DIAG_CACHE_BYTES > _DIAG_CACHE_MAX_BYTES):
            old_key, _ = _DIAG_CACHE.popitem(last=False)
            _DIAG_CACHE_BYTES -= _DIAG_SIZES.pop(old_key, 0)


@app.post("/api/diagram")
def diagram(req: GenerateRequest) -> dict[str, Any]:
    with _perf.stage("diagram_route"):
        return _diagram_payload(req)


def _diagram_payload(req: GenerateRequest) -> dict[str, Any]:
    """Render the structure plan diagram (+ 3D isometric) for a template + inputs.

    Returns base64 PNG data URIs: ``image`` is the 2D plan diagram, ``iso`` is the
    3D isometric view (either may be null if the template has no such renderer).
    Reuses web/diagram_gen.py and web/iso_dispatch.py.
    """
    template = _resolve_template(req.template, req)
    params_raw = _add_diagram_annotations(_build_params(template, req.inputs))

    cache_key = _diag_cache_key(template.name, params_raw)
    cached = _diag_cache_get(cache_key)
    if cached is not None:
        _perf.flag("response_cache_hit", True)
        return cached

    _perf.flag("response_cache_hit", False)
    gallery = diagram_gallery.render_gallery(template.name, params_raw)

    def _uri(b: bytes | None) -> str | None:
        return ("data:image/png;base64," + base64.b64encode(b).decode()) if b else None

    # Ordered gallery the desktop app pages through: live 2D detail, the
    # standard-plan overlay, each section, then the isometric. image/iso are
    # kept for back-compat.
    views = [{"name": v["name"], "image": _uri(v["png"]),
              "hotspots": v["hotspots"], "zones": v["zones"],
              # view_policy verdict: False means ZERO marks, and the client
              # must not fall back to the template-wide bar_zones map.
              "supports_bar_marks": v.get("supports_bar_marks", True),
              "steel_evidence": v.get("steel_evidence", "UNREVIEWED")}
             for v in gallery]
    # A bar can sit somewhere different depending on the cut, so each view
    # carries its own map where the table says so. The top-level one below
    # stays as the fallback (and for older clients).
    for v, g in zip(views, gallery):
        if v.get("zones") and v.get("supports_bar_marks", True):
            per_view = bar_zones.zone_map(template.name, v["name"])
            if per_view:
                v["bar_zones"] = per_view
            # Every placement a bar takes on this view (a mark may repeat
            # where its steel is drawn twice); bar_zones above stays the
            # first-pair map for older clients.
            v["bar_zones_all"] = bar_zones.zone_map_all(template.name, v["name"])
            # Where each tag should hang, decided with the same rules as the
            # PDF sheets (web/pdf_shopdrawings.suggest_tag_layout), so the
            # screen and the print agree on placement as well as on target.
            try:
                from web.pdf_shopdrawings import suggest_tag_layout
                v["tag_layout"] = suggest_tag_layout(g["png"], v["zones"])
            except Exception:
                v["tag_layout"] = {}

    def _of_kind(kind):
        return next((v["png"] for v in gallery if v["kind"] == kind), None)

    payload = {
        "template": template.name,
        "image": _uri(_of_kind("detail")),
        "iso": _uri(_of_kind("iso")),
        "views": views,
        # bar -> zone for this template, keyed "source_rule|rule_mark". The
        # client joins it against the barlist it already holds, so labelling a
        # drawing never costs a second engine run.
        "bar_zones": bar_zones.zone_map(template.name),
    }
    raw_bytes = sum(len(v["png"]) for v in gallery)
    if raw_bytes:
        # ~4/3 for base64, and the payload holds image/iso twice for back-compat.
        _diag_cache_put(cache_key, payload, int(raw_bytes * 2.7))
    return payload


class CutPlanRequest(GenerateRequest):
    """A barlist plus the shop's stock and saw parameters."""
    # Dane's shop buys 60' stock only. Overridable so the rack can change.
    stock_len_ft: float = 60.0
    # A shear removes no material, so zero by default. A bandsaw would be 0.125.
    kerf_in: float = 0.0


def _cut_plan_for(req: "CutPlanRequest", user=None):
    """Barlist -> CutPlan. Shared by the JSON route and the CSV export."""
    from vistadetail.engine.cut_optimizer import CutRequest, optimize_bundles

    template = _resolve_template(req.template, req)
    bars, _params_raw = _export_rows(template, req, user)

    reqs = [
        CutRequest(b.size, b.length_in, b.qty)
        for b in bars
        if b.qty > 0 and b.length_in > 0
    ]
    if not reqs:
        raise HTTPException(
            status_code=422,
            detail="This barlist has no cuttable bars (every row is zero qty or zero length).",
        )
    if req.stock_len_ft <= 0:
        raise HTTPException(status_code=422, detail="Stock length must be greater than zero.")
    if req.kerf_in < 0:
        raise HTTPException(status_code=422, detail="Kerf cannot be negative.")

    try:
        plan = optimize_bundles(
            reqs, stock_len_ft=req.stock_len_ft, kerf_in=req.kerf_in
        )
    except ValueError as exc:
        # A piece longer than the stock bar is a detailing decision (it needs a
        # splice), not a server fault — surface it so the UI can say so.
        raise HTTPException(status_code=400, detail=str(exc))
    return template, plan, reqs


@app.post("/api/cut-plan")
def cut_plan(req: CutPlanRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Optimise the barlist into a bundle-by-bundle cutting plan."""
    from api.serializers import cut_plan_to_dict

    template, plan, reqs = _cut_plan_for(req, user)
    out = cut_plan_to_dict(
        plan, requests=reqs, stock_len_ft=req.stock_len_ft, kerf_in=req.kerf_in
    )
    out["template"] = template.name
    out["source_evidence"] = req._evidence
    return out


# ── Tag-driven cut plan (standalone Cut Plan mode) ────────────────────────────
# No template and no barlist: the shop types (or later, photographs) the numbers
# off fabrication tags and gets a cutting plan straight from them.

class CutTagIn(BaseModel):
    size: str = ""            # "#3" … "#11"
    length: str = ""          # feet-inches ("5-6", 5'-6") or decimal feet
    qty: int = 0
    mark: str = ""            # optional, for tracing a row back to its tag


class CutTagsRequest(BaseModel):
    tags: list[CutTagIn] = []
    stock_len_ft: float = 60.0
    kerf_in: float = 0.0


def _cut_requests_from_tags(items: list[CutTagIn]):
    """Build CutRequests from typed tags; collect per-row reasons for rejects.

    Same contract as _bars_from_payload: a row that cannot make a valid cut
    rejects the whole request rather than being dropped, because a cut plan
    missing a tag reads as complete when it is not — and the shop would cut
    to it.
    """
    from vistadetail.engine.cut_optimizer import CutRequest

    reqs: list[CutRequest] = []
    problems: list[str] = []
    for i, t in enumerate(items):
        label = t.mark.strip() or f"row {i + 1}"
        length_ft = parse_ft_in(t.length)
        if not t.size.strip():
            problems.append(f"{label}: missing bar size")
        elif t.qty < 1:
            problems.append(f"{label}: quantity must be >= 1 (got {t.qty})")
        elif length_ft is None or length_ft <= 0:
            problems.append(f"{label}: missing or unparseable length '{t.length}'")
        else:
            reqs.append(CutRequest(
                t.size.strip(),
                round(length_ft * 12.0, 2),
                t.qty,
            ))
    return reqs, problems


def _plan_from_tags(req: "CutTagsRequest"):
    from vistadetail.engine.cut_optimizer import optimize_bundles

    reqs, problems = _cut_requests_from_tags(req.tags)
    if problems:
        raise HTTPException(status_code=422, detail="; ".join(problems))
    if not reqs:
        raise HTTPException(status_code=422, detail="Add at least one tag.")
    if req.stock_len_ft <= 0:
        raise HTTPException(status_code=422, detail="Stock length must be greater than zero.")
    if req.kerf_in < 0:
        raise HTTPException(status_code=422, detail="Kerf cannot be negative.")
    try:
        plan = optimize_bundles(reqs, stock_len_ft=req.stock_len_ft, kerf_in=req.kerf_in)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return plan, reqs


class ReadTagRequest(BaseModel):
    """One photographed tag, inline as a data URI."""
    image: str = ""


@app.post("/api/cut-plan/read-tag")
def read_tag_photo(req: ReadTagRequest) -> dict[str, Any]:
    """Read one tag photo with the vision model.

    The paid fallback behind the free in-browser OCR: the shop presses this on
    the one tag Tesseract could not read, so the spend tracks the photos that
    actually need it. Deliberately ONE image per call — batching would bill for
    tags that were already read for free, and one bad photo would spoil the rest.

    Protected by the app-wide sign-in check (every /api route but the public
    ones needs a signed-in user) and the heavy rate limit on the /api/cut-plan
    prefix. There is no separate Pro gate on this route.
    """
    from api.tag_vision import TagVisionError, read_tag

    if not req.image.strip():
        raise HTTPException(status_code=422, detail="No image supplied.")
    try:
        return read_tag(req.image)
    except TagVisionError as exc:
        # Every one of these is a client-actionable condition (bad image, wrong
        # type, too large, reader declined) rather than a server fault.
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/cut-plan/tags")
def cut_plan_tags(req: CutTagsRequest) -> dict[str, Any]:
    """Optimise hand-entered fabrication tags into a bundle-by-bundle plan."""
    from api.serializers import cut_plan_to_dict

    plan, reqs = _plan_from_tags(req)
    return cut_plan_to_dict(
        plan, requests=reqs, stock_len_ft=req.stock_len_ft, kerf_in=req.kerf_in
    )


@app.post("/api/export/cutplan-tags")
def export_cutplan_tags(req: CutTagsRequest) -> Response:
    """The tag-driven cutting plan as a CSV cut sheet."""
    plan, _reqs = _plan_from_tags(req)

    buf = io.StringIO()
    csv.writer(buf).writerows(plan.to_rows())
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="cut_plan.csv"'},
    )


@app.post("/api/export/cutplan")
def export_cutplan(req: CutPlanRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """The same cutting plan as a CSV cut sheet for the shop floor."""
    _template, plan, _reqs = _cut_plan_for(req, user)

    buf = io.StringIO()
    csv.writer(buf).writerows(plan.to_rows())
    filename = _safe_filename(_template.name, "csv", req.job_info, suffix="cutplan")
    return _record_classic_export(req, Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    ))


@app.post("/api/export/csv")
def export_csv(req: GenerateRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """Generate the barlist and return it as a CSV download.

    Column format comes from the engine's barlist_to_rows.
    """
    template = _resolve_template(req.template, req)
    bars, _params_raw = _export_rows(template, req, user)

    buf = io.StringIO()
    csv.writer(buf).writerows(barlist_to_rows(bars))
    filename = _safe_filename(template.name, "csv", req.job_info)
    return _record_classic_export(req, Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    ))


@app.post("/api/export/pdf")
def export_pdf(req: GenerateRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """Generate the barlist and return a Vista Steel-style PDF download.

    Reuses web/pdf_gen.make_pdf. The title block is branded from the caller's
    saved business profile.
    """
    template = _resolve_template(req.template, req)
    bars, params_raw = _export_rows(template, req, user)

    from web.pdf_gen import make_pdf

    business, job_info = _export_context(req, user)
    job_info = _stamp_edited(job_info, req)
    pdf_bytes = make_pdf(bars, template.name, job_info or None, params_raw, template,
                         business=business)

    filename = _safe_filename(template.name, "pdf", job_info)
    return _record_classic_export(req, Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    ))


@app.post("/api/export/xml")
def export_xml(req: GenerateRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """Generate the barlist and return it as an XML download."""
    template = _resolve_template(req.template, req)
    bars, _params_raw = _export_rows(template, req, user)

    from web.exporters import make_xml

    job_info = _stamp_edited({k: v for k, v in (req.job_info or {}).items() if v}, req)
    xml = make_xml(bars, template.name, job_info or None)

    filename = _safe_filename(template.name, "xml", job_info)
    return _record_classic_export(req, Response(
        content=xml,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    ))


@app.post("/api/export/xml-asa")
def export_xml_asa(req: GenerateRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """Generate the barlist as an aSa ReleaseExchange XML (fab-shop import)."""
    template = _resolve_template(req.template, req)
    bars, params_raw = _export_rows(template, req, user)

    from web.exporters import make_release_xml

    job_info = _stamp_edited({k: v for k, v in (req.job_info or {}).items() if v}, req)
    from web.exporters import ReleaseWithheldError
    try:
        xml = make_release_xml(bars, params_raw, template.name, job_info or None)
    except ReleaseWithheldError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    filename = _safe_filename(template.name, "xml", job_info, suffix="asa_release")
    return _record_classic_export(req, Response(
        content=xml,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    ))


@app.post("/api/export/xlsx")
def export_xlsx(req: GenerateRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """Generate the barlist and return a formatted Excel (.xlsx) download."""
    template = _resolve_template(req.template, req)
    bars, _params_raw = _export_rows(template, req, user)

    from web.exporters import make_xlsx

    job_info = _stamp_edited({k: v for k, v in (req.job_info or {}).items() if v}, req)
    xlsx_bytes = make_xlsx(bars, template.name, job_info or None)

    filename = _safe_filename(template.name, "xlsx", job_info)
    return _record_classic_export(req, Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    ))


# ── Bars-based exports (CnstructPRO bridge) ───────────────────────────────────
# The exports above re-run the engine from (template, inputs). These accept an
# explicit bar list instead — e.g. a reviewed CnstructPRO extraction — and feed
# the exact same writers, so shop-output formatting stays single-sourced here.

class ExportBarIn(BaseModel):
    mark: str = ""
    size: str = ""
    qty: int = 0
    length: str = ""          # feet-inches ("8-9", 5'-6") or decimal feet
    shape: str = ""
    bend_type: str = ""
    leg_a: str = ""
    leg_b: str = ""
    leg_c: str = ""
    leg_d: str = ""
    leg_g: str = ""
    leg_j: str = ""
    leg_k: str = ""
    leg_h: str = ""
    leg_o: str = ""
    notes: str = ""
    ref: str = ""
    review_flag: str = ""


class ExportBarsRequest(BaseModel):
    bars: list[ExportBarIn]
    title: str = "CnstructPRO"
    job_info: dict[str, str] = {}


def _bars_from_payload(items: list[ExportBarIn]):
    """Build BarRows from client bars; collect per-row reasons for rejects.

    Conservative on purpose: a row that can't make a valid shop line (no
    size, qty < 1, unparseable length) rejects the request rather than being
    silently dropped — a short shop list reads as complete when it isn't.
    """
    import math
    from vistadetail.engine.schema import BarRow

    bars: list[BarRow] = []
    problems: list[str] = []
    for i, b in enumerate(items):
        label = b.mark.strip() or f"row {i + 1}"
        try:
            length_ft = parse_ft_in(b.length)
        except (ValueError, ZeroDivisionError, OverflowError):
            length_ft = None
        if not b.size.strip():
            problems.append(f"{label}: missing bar size")
        elif b.qty < 1:
            problems.append(f"{label}: quantity must be >= 1 (got {b.qty})")
        elif (length_ft is None or not math.isfinite(length_ft)
              or not math.isfinite(length_ft * 12.0) or length_ft <= 0):
            problems.append(f"{label}: missing or unparseable length '{b.length}'")
        else:
            # Empty optional legs stay empty. A supplied but invalid dimension
            # must reject the request, not silently become None in a shop row.
            legs = {}
            invalid = False
            for letter in "abcdghjko":
                raw = getattr(b, f"leg_{letter}").strip()
                value = None
                if raw:
                    try:
                        ft = parse_ft_in(raw)
                        if (ft is None or not math.isfinite(ft)
                                or not math.isfinite(ft * 12.0) or ft < 0):
                            raise ValueError("invalid dimension")
                        value = round(ft * 12.0, 2)
                    except (ValueError, ZeroDivisionError, OverflowError):
                        problems.append(f"{label}: invalid leg {letter.upper()} '{raw}'")
                        invalid = True
                legs[f"leg_{letter}_in"] = value
            if invalid:
                continue
            bars.append(BarRow(
                mark=b.mark.strip(),
                size=b.size.strip(),
                qty=b.qty,
                length_in=round(length_ft * 12.0, 2),
                shape=b.shape.strip() or "Str",
                bend_type=b.bend_type.strip(),
                **legs,
                notes=b.notes,
                ref=b.ref,
                review_flag=b.review_flag,
                source_rule="imported_bars",
            ))
    return bars, problems


@app.post("/api/export_bars/{format}")
def export_bars(format: str, req: ExportBarsRequest) -> Response:
    """Export an explicit bar list (no engine run) as csv, pdf, xml, or xlsx."""
    if format not in {"csv", "pdf", "xml", "xml-asa", "xlsx"}:
        raise HTTPException(status_code=400, detail=f"Unsupported format '{format}'")
    if not req.bars:
        raise HTTPException(status_code=400, detail="No bars to export")
    bars, problems = _bars_from_payload(req.bars)
    if problems:
        raise HTTPException(
            status_code=400,
            detail="Not exportable — fix these rows first: " + "; ".join(problems[:12]),
        )

    name = req.title.strip() or "CnstructPRO"
    job_info = {k: v for k, v in (req.job_info or {}).items() if v}
    filename = _safe_filename(name, format, job_info)

    if format == "csv":
        buf = io.StringIO()
        csv.writer(buf).writerows(barlist_to_rows(bars))
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    if format == "pdf":
        from web.pdf_gen import make_pdf
        return Response(
            content=make_pdf(bars, name, job_info or None),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    if format == "xml":
        from web.exporters import make_xml
        return Response(
            content=make_xml(bars, name, job_info or None),
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    if format == "xml-asa":
        from web.exporters import make_release_xml
        filename = _safe_filename(name, "xml", job_info, suffix="asa_release")
        from web.exporters import ReleaseWithheldError
        try:
            asa = make_release_xml(bars, None, name, job_info or None)
        except ReleaseWithheldError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return Response(
            content=asa,
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    from web.exporters import make_xlsx
    return Response(
        content=make_xlsx(bars, name, job_info or None),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _build_3d_geometry(req: GenerateRequest):
    """Shared front half of the CAD exports: engine run + 3D placement.

    Correctness gate: the 3D placement is per-template and can lag the engine
    for some input combinations (an unhandled bar family, or bars pushed past
    the concrete at extreme dimensions). Rather than hand back a file that opens
    but is silently wrong (missing bars / bars outside the concrete), we run the
    same invariant check the test suite uses and refuse cleanly when it fails.
    The barlist and every other export are unaffected.
    """
    template = _resolve_template(req.template, req)
    bars, params_raw, _log = _generate_bars(template, req.inputs, req.call_ai)

    from web.rebar3d import (
        Unsupported3DTemplate, build_geometry, check_geometry,
    )

    try:
        geo = build_geometry(template.name, bars, params_raw)
    except Unsupported3DTemplate:
        raise HTTPException(
            status_code=400,
            detail=f"3D CAD export is not available for {template.name} yet.",
        )
    except Exception as exc:                       # placement bug on odd inputs
        logging.getLogger("cnstruct").exception(
            "3D geometry build failed for %s", template.name)
        raise HTTPException(
            status_code=422,
            detail=(
                "3D CAD export could not be generated for this configuration "
                "yet. Your barlist and the CSV/PDF/XML/Excel exports are "
                f"unaffected. ({type(exc).__name__})"
            ),
        )

    problems = check_geometry(geo, bars)
    if problems:
        logging.getLogger("cnstruct").warning(
            "3D geometry check failed for %s (%s): %s",
            template.name, req.inputs, "; ".join(problems))
        raise HTTPException(
            status_code=422,
            detail=(
                "3D CAD export isn't ready for this specific configuration yet, "
                "so we're not sending a model we can't fully verify. Your "
                "barlist and the CSV/PDF/XML/Excel exports are unaffected — and "
                "the default configuration for this structure does export. "
                "Try the standard sizes, or let us know this combo is needed."
            ),
        )
    return template, geo


@app.post("/api/export/dxf")
def export_dxf(req: GenerateRequest, flavor: str = "modern") -> Response:
    """Generate the barlist and return a 3D CAD model as DXF.

    Solid rebar tubes at nominal diameters + concrete envelope, one layer per
    bar mark. ?flavor=modern (default) is R2018+MESH for AutoCAD 2018+;
    ?flavor=legacy is R2000+POLYFACE for DesignCAD/TurboCAD/older viewers.
    """
    from web.dxf_export import DXF_FLAVORS, make_dxf_bytes

    if flavor not in DXF_FLAVORS:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown DXF flavor {flavor!r}; expected one of {DXF_FLAVORS}.",
        )
    template, geo = _build_3d_geometry(req)

    filename = _safe_filename(template.name, "dxf", req.job_info)
    return Response(
        content=make_dxf_bytes(geo, flavor),
        media_type="image/vnd.dxf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/export/ifc")
def export_ifc(req: GenerateRequest) -> Response:
    """Generate the barlist and return a 3D BIM model as IFC4 (Revit/Tekla).

    Each bar is a proper IfcReinforcingBar (swept-disk solid along its bent
    centerline); the concrete envelope is a faceted B-rep proxy.
    """
    template, geo = _build_3d_geometry(req)

    from web.ifc_export import make_ifc_bytes

    filename = _safe_filename(template.name, "ifc", req.job_info)
    return Response(
        content=make_ifc_bytes(geo),
        media_type="application/x-step",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/export/glb")
def export_glb(req: GenerateRequest) -> Response:
    """Generate the barlist and return a binary glTF model (meters, Y-up).

    Feeds the in-app <model-viewer> 3D preview and Android Scene Viewer AR;
    same verified placement as the DXF/IFC exports.
    """
    template, geo = _build_3d_geometry(req)

    from web.glb_export import make_glb_bytes

    filename = _safe_filename(template.name, "glb", req.job_info)
    return Response(
        content=make_glb_bytes(geo),
        media_type="model/gltf-binary",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── AR share links ───────────────────────────────────────────────────────────
# The on-site AR flow (docs/plan_3d_viewer_ar.md phase 3): the desktop viewer
# mints a share, the phone scans a QR to /ar/{token}, and that page (plus
# Android Scene Viewer / iOS Quick Look, which can only fetch plain GET URLs)
# pulls the model from /api/model/{token}.glb. The unguessable token is the
# whole gate, like the contractor order links.
#
# The token maps to a RECIPE (template + inputs) persisted in Neon, not to
# bytes: the GLB is rebuilt on demand and cached on local disk. The first
# version cached only bytes in /tmp with a 1-hour TTL, and every deploy
# replaced the machine — so every deploy killed every outstanding QR code
# ("link is expired ... a lot", Waldo 2026-08-04). Recipes survive deploys
# and any number of machines; the disk file is just a warm cache. Without a
# DATABASE_URL (local dev) the file cache alone still works.

_MODEL_CACHE_DIR = os.path.join(tempfile.gettempdir(), "cnstruct_models")
_MODEL_CACHE_TTL_S = 3600                     # disk freshness, per machine
_MODEL_SHARE_TTL_S = 7 * 24 * 3600           # how long a link stays alive
_MODEL_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def _model_cache_prune() -> None:
    try:
        now = time.time()
        for name in os.listdir(_MODEL_CACHE_DIR):
            p = os.path.join(_MODEL_CACHE_DIR, name)
            if now - os.path.getmtime(p) > _MODEL_CACHE_TTL_S:
                os.unlink(p)
    except OSError:
        pass                                   # cache dir missing / race: fine


def _model_cache_write(token: str, data: bytes) -> None:
    os.makedirs(_MODEL_CACHE_DIR, exist_ok=True)
    _model_cache_prune()
    with open(os.path.join(_MODEL_CACHE_DIR, f"{token}.glb"), "wb") as f:
        f.write(data)


@app.post("/api/share/model")
def share_model(req: GenerateRequest) -> dict[str, Any]:
    """Build the GLB and mint an unguessable share token for it.

    Returns the token + relative GET path; the client composes the absolute
    /ar/ page URL from its own origin (dev and prod differ).
    """
    template, geo = _build_3d_geometry(req)

    from api import db
    from web.glb_export import make_glb_bytes

    token = secrets.token_urlsafe(16)
    _model_cache_write(token, make_glb_bytes(geo))
    persisted = False
    try:
        db.save_model_share(token, template.name, req.inputs,
                            _MODEL_SHARE_TTL_S)
        persisted = db.HAS_DB
    except Exception:
        logging.getLogger("cnstruct").exception("model share persist failed")
    return {
        "token": token,
        "glb_path": f"/api/model/{token}.glb",
        "template": template.name,
        # Honest lifetime: recipe-backed links live for days; a cache-only
        # link (no DB, or persist failed) dies with the disk cache.
        "expires_in": _MODEL_SHARE_TTL_S if persisted else _MODEL_CACHE_TTL_S,
    }


def _shared_model_bytes(token: str, rebuild: bool) -> bytes:
    """Cache hit -> bytes. Miss -> rebuild from the persisted recipe (when
    `rebuild`; HEAD skips the engine run and trusts a live recipe). 404 when
    the token is unknown everywhere or past the share TTL."""
    if not _MODEL_TOKEN_RE.fullmatch(token):
        raise HTTPException(status_code=404, detail="Unknown model link.")
    path = os.path.join(_MODEL_CACHE_DIR, f"{token}.glb")
    try:
        if time.time() - os.path.getmtime(path) <= _MODEL_CACHE_TTL_S:
            with open(path, "rb") as f:
                return f.read()
    except OSError:
        pass                                    # cold cache — try the recipe

    from api import db

    try:
        share = db.get_model_share(token, _MODEL_SHARE_TTL_S)
    except Exception:
        logging.getLogger("cnstruct").exception("model share lookup failed")
        share = None
    if share is None:
        raise HTTPException(
            status_code=404,
            detail="This link has expired. Open the job in the app and make "
                   "a fresh one — links live for 7 days.",
        )
    if not rebuild:
        return b""
    template_name, inputs = share

    from web.glb_export import make_glb_bytes

    _, geo = _build_3d_geometry(
        GenerateRequest(template=template_name, inputs=inputs))
    data = make_glb_bytes(geo)
    _model_cache_write(token, data)
    return data


@app.get("/api/model/{token}.glb")
def get_shared_model(token: str) -> Response:
    """Serve a shared model. Public by design: the token is the capability,
    and AR viewers (Scene Viewer, Quick Look) can't send auth headers."""
    return Response(
        content=_shared_model_bytes(token, rebuild=True),
        media_type="model/gltf-binary",
        headers={"Cache-Control": f"private, max-age={_MODEL_CACHE_TTL_S}"},
    )


@app.head("/api/model/{token}.glb")
def head_shared_model(token: str) -> Response:
    """Liveness probe for the AR page (FastAPI doesn't auto-HEAD GET routes).
    Validates cache-or-recipe without running the engine."""
    _shared_model_bytes(token, rebuild=False)
    return Response(media_type="model/gltf-binary")


# ── Job history ──────────────────────────────────────────────────────────────

def _job_declares_units(user: Optional[str], job_info: Optional[dict]) -> bool:
    """True when this save's job (Project + Job #) has a unit roster with units
    in it, which switches the save to the unit-scoped rule (api/job_units.py).
    Jobs without a roster keep the (template, Project, Job #) upsert exactly."""
    from api import job_units
    ji = job_info or {}
    project, job_no = ji.get("Project", "") or "", ji.get("Job #", "") or ""
    if not project.strip() and not job_no.strip():
        return False
    roster, _rev = job_units.load(user, project, job_no)
    return job_units.declares_units(roster)


@app.post("/api/history")
def history_save(req: SaveRunRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Save a generated barlist to history (scoped per user on the server).

    Saves under the CANONICAL template name, and the upsert also matches rows
    stored under retired aliases (e.g. "Wingwall") so reopening a legacy-named
    job updates it in place — renaming it — instead of leaving a duplicate.
    """
    from vistadetail.engine.templates import TEMPLATE_ALIASES
    tpl = _resolve_registry_name(req.template)
    canonical = tpl.name if tpl is not None else req.template
    match_names = [canonical] + [old for old, new in TEMPLATE_ALIASES.items() if new == canonical]

    from api import db
    by_unit = _job_declares_units(user, req.job_info)
    try:
        if db.HAS_DB:
            run_id = db.save_run(user, canonical, req.inputs, req.job_info,
                                 req.mark_count, req.total_bars, req.total_weight_lb,
                                 match_templates=match_names, source_run_id=req.source_run_id,
                                 run_id=req.run_id, new_instance_from=req.new_instance_from,
                                 by_unit=by_unit)
        else:
            from api import history
            run_id = history.save_run(canonical, req.inputs, req.job_info,
                                      req.mark_count, req.total_bars, req.total_weight_lb,
                                      match_templates=match_names, source_run_id=req.source_run_id,
                                      run_id=req.run_id, new_instance_from=req.new_instance_from,
                                      by_unit=by_unit)
    except db.AmbiguousStructure as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": run_id}


def _approval_blockers(bars) -> str:
    """Why these server-validated rows cannot be approved ("" = they can).

    Owner decision 2026-11-06: a bend type 17 row whose shape names neither
    form (L or U) blocks approval. Its legs cannot be read without the form,
    so it must not be released on a flag alone. Every other review flag stays
    advisory, and export is never blocked (the flag rides on the export).
    The rows are never changed here.
    """
    from vistadetail.engine.schema import is_draft_row
    drafts = sorted({(b.mark or "").strip() or "(no mark)" for b in bars if is_draft_row(b)})
    if drafts:
        return (f"Approval blocked: DRAFT row(s) {', '.join(drafts)} need engineering review "
                "(unverified geometry or quantity). In Review & Correct, strike each DRAFT row "
                "and add the confirmed bar, then approve again.")
    marks = sorted({(b.mark or "").strip() or "(no mark)" for b in bars
                    if TYPE17_FORM_UNKNOWN in (b.review_flag or "")})
    if not marks:
        return ""
    return (f"Approval blocked: bend type 17 row(s) {', '.join(marks)} have a shape that is "
            "neither L nor U, so the bend form is unknown. Set the shape to L or U (or change "
            "the bend type), then approve again.")


@app.post("/api/history/approve")
def history_approve(req: ApproveRunRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Persist the detailer-approved barlist for a saved structure (Phase 1A).

    The rows pass the same immutable-source checks an export does (stale
    inputs / engine version / source-owned fields -> 422), then land in a new
    append-only "approved" evidence record. The engine's source record and the
    Review & Correct session are left untouched. The saved structure (same
    upsert key as autosave) is pointed at this engine run and approval.
    """
    from vistadetail.engine.templates import TEMPLATE_ALIASES
    from api import classic_evidence as evidence, db
    if req.bars is None or not req.source_run_id:
        raise HTTPException(status_code=422, detail="Approval needs the reviewed rows and their engine run")
    template = _resolve_template(req.template, req)
    bars, _params = _export_rows(template, req, user)       # validation only, raises 422
    blocked = _approval_blockers(bars)
    if blocked:
        raise HTTPException(status_code=422, detail=blocked)
    match_names = [template.name] + [old for old, new in TEMPLATE_ALIASES.items() if new == template.name]
    from api import history
    by_unit = _job_declares_units(user, req.job_info)
    try:
        # Resolve which saved instance this is before recording the approval,
        # so an ambiguous save leaves no orphan approval behind.
        if db.HAS_DB:
            run_id = db.save_run(user, template.name, req.inputs, req.job_info, req.mark_count,
                                 req.total_bars, req.total_weight_lb, match_templates=match_names,
                                 source_run_id=req.source_run_id, run_id=req.run_id, by_unit=by_unit)
        else:
            run_id = history.save_run(template.name, req.inputs, req.job_info, req.mark_count,
                                      req.total_bars, req.total_weight_lb, match_templates=match_names,
                                      source_run_id=req.source_run_id, run_id=req.run_id, by_unit=by_unit)
    except db.AmbiguousStructure as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    approved = evidence.approve(user, req._evidence, req.bars,
                                review_id=req.review_id, approved_by=req.edited_by.strip())
    if db.HAS_DB:
        db.set_approved(user, run_id, approved["id"])
    else:
        history.set_approved(run_id, approved["id"])
    return {"id": run_id, "approved_id": approved["id"]}


@app.get("/api/history")
def history_list(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """List the caller's saved runs, newest first."""
    from api import db
    if db.HAS_DB:
        return {"runs": db.list_runs(user)}
    from api import history
    return {"runs": history.list_runs()}


@app.patch("/api/history/{run_id}/meta")
def history_set_meta(run_id: int, req: StructureMetaRequest,
                     user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Set a saved structure's label, bid item and sub code (display data only)."""
    from api import db
    vals = (req.structure_label.strip(), req.bid_item.strip(), req.sub_code.strip())
    if db.HAS_DB:
        ok = db.set_structure_meta(user, run_id, *vals)
    else:
        from api import history
        ok = history.set_structure_meta(run_id, *vals)
    if not ok:
        raise HTTPException(status_code=404, detail=f"No run with id {run_id}")
    return {"id": run_id, "structure_label": vals[0], "bid_item": vals[1], "sub_code": vals[2]}


class AssignJobRequest(BaseModel):
    """Name unnamed saved structures so they can be exported together as a job."""
    run_ids: list[int] = Field(default_factory=list, max_length=200)
    project: str = Field(default="", max_length=120)
    job_number: str = Field(default="", max_length=60)


@app.post("/api/history/assign-job")
def history_assign_job(req: AssignJobRequest,
                       user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Set Project and Job # on saved structures that have neither. A structure
    that already belongs to a job is refused, never moved; nothing changes
    unless every listed structure can be named."""
    from api import db
    from web.job_meta import clean_unit
    project, job_number = clean_unit(req.project), clean_unit(req.job_number)
    if not project and not job_number:
        raise HTTPException(status_code=422, detail="Type a Project or Job #")
    if not req.run_ids or len(set(req.run_ids)) != len(req.run_ids):
        raise HTTPException(status_code=422, detail="List each saved structure once")
    for run_id in req.run_ids:
        run = _load_structure(user, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"No run with id {run_id}")
        ji = run.get("job_info") or {}
        if (ji.get("Project") or "") or (ji.get("Job #") or ""):
            raise HTTPException(status_code=409, detail=(
                f"{run.get('template', 'This structure')} already belongs to a job; "
                "only unnamed structures can be named here"))
    for run_id in req.run_ids:
        if db.HAS_DB:
            db.assign_job(user, run_id, project, job_number)
        else:
            from api import history
            history.assign_job(run_id, project, job_number)
    return {"project": project, "job_number": job_number, "run_ids": req.run_ids}


@app.post("/api/history/{run_id}/duplicate")
def history_duplicate(run_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Add another instance of a saved structure to its job (e.g. a second G2
    Inlet). The copy has its own instance id and no approval."""
    from api import db
    if db.HAS_DB:
        new_id = db.duplicate_run(user, run_id)
    else:
        from api import history
        new_id = history.duplicate_run(run_id)
    if new_id is None:
        raise HTTPException(status_code=404, detail=f"No run with id {run_id}")
    return {"id": new_id}


def _load_structure(user: Optional[str], run_id: int) -> Optional[dict[str, Any]]:
    """One of the caller's saved structures as it reopens: canonical template,
    alias-seeded inputs and the approval state (rows only while current)."""
    from api import db
    if db.HAS_DB:
        run = db.load_run(user, run_id)
    else:
        from api import history
        run = history.load_run(run_id)
    if run is None:
        return None
    # Saved runs can carry a retired template name (e.g. "Wingwall"). Return the
    # canonical name so the frontend's template picker and layout lookups match;
    # unknown names pass through untouched and fail cleanly on generate.
    saved_name = run.get("template", "")
    tpl = _resolve_registry_name(saved_name)
    if tpl is not None:
        # A merged family (G1..G6 -> "G Inlet") carried its variant in the NAME,
        # so put that back as an input or the job reopens as the default type.
        if saved_name != tpl.name:
            run["inputs"] = alias_seed_inputs(saved_name, run.get("inputs"))
        run["template"] = tpl.name
    # The detailer's approved barlist, when one exists: rows only while it is
    # still current for this structure's engine run, inputs and engine.
    from api import classic_evidence as evidence
    run["approved"] = evidence.approved_state(user, run.pop("approved_id", None),
                                              run.get("inputs"), run.get("source_run_id"))
    return run


@app.get("/api/history/{run_id}")
def history_get(run_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Load one of the caller's saved runs so it can be reopened."""
    run = _load_structure(user, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"No run with id {run_id}")
    return run


# ── Whole-job package (Classic) ───────────────────────────────────────────────

class JobPackageRequest(BaseModel):
    """A job (Project + Job #) and the saved structure instances to export, in order."""
    project: str = ""
    job_number: str = ""
    run_ids: list[int] = []
    detailer: str = ""
    # Who the package is for. Typed at export, printed on the cover, never
    # generated or looked up.
    customer: str = ""
    ship_to: str = ""


def _job_runs(user: Optional[str], project: str, job_number: str) -> list[dict[str, Any]]:
    from api import db
    if db.HAS_DB:
        runs = db.list_runs(user, limit=5000)
    else:
        from api import history
        runs = history.list_runs(limit=5000)
    return [r for r in runs if (r.get("project") or "") == project and (r.get("job_number") or "") == job_number]


def _build_job_package(req: JobPackageRequest, user: Optional[str]):
    from api import job_package
    if not req.project.strip() and not req.job_number.strip():
        raise HTTPException(status_code=422, detail="A job package needs a Project or Job #")
    try:
        return job_package.build_package(
            user, req.project, req.job_number, req.run_ids,
            load_structure=lambda rid: _load_structure(user, rid),
            resolve_template=lambda name: _resolve_template(name),
            build_params=_build_params)
    except job_package.PackageBlocked as exc:
        raise HTTPException(status_code=422, detail={"message": "Job package blocked",
                                                     "problems": exc.problems}) from exc


@app.get("/api/jobs/package")
def job_package_list(project: str = "", job_number: str = "",
                     user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """The caller's saved structure instances in one job, with export eligibility."""
    from api import job_package
    out = []
    for r in _job_runs(user, project, job_number):
        run = _load_structure(user, int(r["id"]))
        if run is None:
            continue
        ok, reason = job_package.eligibility(run)
        approved = run.get("approved") or {}
        out.append({
            "run_id": run["id"], "structure_instance_id": run.get("structure_instance_id"),
            "template": run["template"], "inputs": run.get("inputs") or {},
            "unit": (run.get("job_info") or {}).get("Unit") or "",
            "structure_label": run.get("structure_label") or "", "bid_item": run.get("bid_item") or "",
            "sub_code": run.get("sub_code") or "", "duplicated_from": run.get("duplicated_from"),
            "created_at": run.get("created_at"), "eligible": ok, "reason": reason,
            "approved_at": approved.get("approved_at"), "approved_by": approved.get("approved_by"),
            "row_count": len(approved.get("rows") or []) if ok else None,
            # Any approval record (current or out of date) locks the structure
            # against deletion; history_delete enforces it server-side.
            "delete_protected": bool(run.get("approved")),
        })
    return {"project": project, "job_number": job_number, "structures": out}


@app.post("/api/jobs/package/preview")
def job_package_preview(req: JobPackageRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """The marks the package would issue (original -> exported), before export."""
    from api import job_package
    return job_package.summary(_build_job_package(req, user))


@app.post("/api/export/job-pdf")
def export_job_pdf(req: JobPackageRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """One PDF for the selected structures of a job: cover, structure index,
    combined takeoff, then each structure's existing barlist and shop sheets,
    with job-wide bar marks. Writes a "job_export" audit record."""
    from api import classic_evidence as evidence, job_package
    from api import profile as profile_store
    from web.job_meta import clean_unit
    from web.pdf_job import make_job_pdf

    package = _build_job_package(req, user)
    business = profile_store.get_profile(user)
    job_info = {"Project": req.project, "Job #": req.job_number,
                "Detailer": req.detailer.strip() or business.get("detailer_name") or "",
                "Customer": clean_unit(req.customer), "Ship to": clean_unit(req.ship_to)}
    pdf_bytes = make_job_pdf(package, job_info, business=business)
    record = job_package.audit_record(package, hashlib.sha256(pdf_bytes).hexdigest(), "application/pdf")
    evidence.append(user, [record])
    stem = "_".join(x for x in (req.job_number, req.project) if x) or "job"
    stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in stem.replace(" ", "_"))
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{stem}_job_barlist.pdf"',
                             "X-CNSTRUCT-Evidence-ID": record["id"]})


# ── Units of a job ────────────────────────────────────────────────────────────

class JobRosterRequest(BaseModel):
    """Replace a job's unit roster (units, manual-bar sections, source)."""
    project: str = ""
    job_number: str = ""
    roster: dict[str, Any] = {}
    revision: int = 0


class UnitPdfRequest(BaseModel):
    """One saved structure of a job, exported as its unit's own PDF."""
    project: str = ""
    job_number: str = ""
    run_id: int
    detailer: str = ""


def _job_unit_board(user: Optional[str], project: str, job_number: str) -> dict[str, Any]:
    from api import job_units
    roster, revision = job_units.load(user, project, job_number)
    runs = [run for run in (_load_structure(user, int(r["id"]))
                            for r in _job_runs(user, project, job_number)) if run is not None]
    runs.sort(key=lambda r: int(r["id"]))
    return {"project": project, "job_number": job_number, "revision": revision,
            "roster": roster, **job_units.board(roster, runs)}


@app.get("/api/jobs/units")
def job_units_get(project: str = "", job_number: str = "",
                  user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """A job by unit: each unit's structures and approval state, the manual-bar
    sections, the source pointer and the optional summary."""
    return _job_unit_board(user, project, job_number)


@app.put("/api/jobs/units")
def job_units_put(req: JobRosterRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Store the roster. Touches no saved structure and no approval."""
    from api import job_units
    if not req.project.strip() and not req.job_number.strip():
        raise HTTPException(status_code=422, detail="A unit list needs a Project or Job #")
    try:
        job_units.save(user, req.project, req.job_number, req.roster, req.revision)
    except job_units.RosterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except job_units.StaleRoster as exc:
        raise HTTPException(status_code=409, detail="This job's unit list was changed somewhere else. "
                            "Reload it, then make the change again.") from exc
    return _job_unit_board(user, req.project, req.job_number)


@app.post("/api/export/unit-pdf")
def export_unit_pdf(req: UnitPdfRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """One unit's own fabrication PDF: exactly the rows approved for that saved
    structure, with its own bar marks (nothing is renumbered or merged with
    another unit). Refused unless the approval is current. Writes a
    "unit_export" audit record."""
    from api import classic_evidence as evidence, job_package
    from api import profile as profile_store
    from web.pdf_gen import make_pdf

    run = _load_structure(user, req.run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"No run with id {req.run_id}")
    ji = run.get("job_info") or {}
    if (ji.get("Project") or "") != req.project or (ji.get("Job #") or "") != req.job_number:
        raise HTTPException(status_code=422, detail="That structure belongs to a different job")
    ok, reason = job_package.eligibility(run)
    if not ok:
        raise HTTPException(status_code=422, detail=f"No PDF for this unit yet: {reason}")
    approved = run["approved"]
    template = _resolve_template(run["template"])
    try:
        bars, record = evidence.resolve(
            user, template.name, run["inputs"], approved["source_run_id"],
            approved["source_input_revision"], approved["rows"],
            context={"Project": req.project, "Job #": req.job_number})
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=f"No PDF for this unit: {exc}") from exc
    params = record.get("source_params")
    if params is None:
        params = _build_params(template, run["inputs"])
    business = profile_store.get_profile(user)
    job_info = {"Project": req.project, "Unit": ji.get("Unit") or "", "Job #": req.job_number,
                "Detailer": req.detailer.strip() or business.get("detailer_name") or ""}
    job_info = {k: v for k, v in job_info.items() if v}
    pdf_bytes = make_pdf(bars, template.name, job_info or None, params, template, business=business)
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    body = {"run_id": int(run["id"]), "structure_instance_id": run.get("structure_instance_id"),
            "unit": ji.get("Unit") or "", "template": template.name,
            "approved_id": approved["approved_id"], "source_run_id": approved["source_run_id"],
            "row_count": len(bars)}
    record_id = evidence.digest(["unit_export", body, sha])
    evidence.append(user, [evidence.event(
        "unit_export", id=record_id, job={"Project": req.project, "Job #": req.job_number},
        artifact_sha256=sha, media_type="application/pdf", **body)])
    filename = _safe_filename(template.name, "pdf", job_info)
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "X-CNSTRUCT-Evidence-ID": record_id})


class UnitRenameRequest(BaseModel):
    """Relabel one unit of a job (the label only)."""
    project: str = ""
    job_number: str = ""
    unit: str = ""
    new_label: str = Field(default="", max_length=60)
    revision: int = 0


@app.post("/api/jobs/units/rename")
def job_units_rename(req: UnitRenameRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Change a unit's label on the job's unit list and on that unit's saved
    structures. Inputs, rows and approvals are untouched. Refused when the new
    label is already a unit of this job: a rename never merges two units."""
    from api import job_units
    board = _job_unit_board(user, req.project, req.job_number)
    old, new = job_units.unit_key(req.unit), job_units.unit_key(req.new_label)
    labels = [u["label"] for u in board["units"]]
    if not old or old not in labels:
        raise HTTPException(status_code=404, detail=f'No unit "{old}" in this job')
    if not new:
        raise HTTPException(status_code=422, detail="The new unit label is empty")
    if new == old:
        return board
    if new in labels:
        raise HTTPException(status_code=422, detail=f'Unit "{new}" is already in this job. '
                            "Two units are not merged by renaming one.")
    try:
        roster = job_units.rename_unit(board["roster"], old, new)
        if roster != board["roster"] or req.revision != board["revision"]:
            job_units.save(user, req.project, req.job_number, roster, req.revision)
    except job_units.RosterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except job_units.StaleRoster as exc:
        raise HTTPException(status_code=409, detail="This job's unit list was changed somewhere else. "
                            "Reload it, then make the change again.") from exc
    job_units.rename_unit_rows(user, req.project, req.job_number, old, new)
    return _job_unit_board(user, req.project, req.job_number)


class UnitsXmlRequest(BaseModel):
    """Several saved structures of one job, exported together as one XML."""
    project: str = ""
    job_number: str = ""
    run_ids: list[int] = Field(default_factory=list, max_length=200)
    detailer: str = ""


@app.post("/api/export/units-xml")
def export_units_xml(req: UnitsXmlRequest, user: Optional[str] = Depends(require_user)) -> Response:
    """ONE XML holding the selected units of a job. Each unit is its own
    <barlist>: exactly its approved rows with its own bar marks, in the order
    selected; nothing is merged or renumbered across units. Refused, naming
    every problem, unless each selected structure's approval is current.
    Writes a "units_export" audit record."""
    from api import classic_evidence as evidence, job_package
    from api import profile as profile_store
    from web.exporters import make_units_xml

    if not req.run_ids:
        raise HTTPException(status_code=422, detail="Pick at least one unit to export")
    if len(set(req.run_ids)) != len(req.run_ids):
        raise HTTPException(status_code=422, detail="A structure is selected twice")
    detailer = req.detailer.strip() or profile_store.get_profile(user).get("detailer_name") or ""
    units, bodies, problems = [], [], []
    for run_id in req.run_ids:
        run = _load_structure(user, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"No run with id {run_id}")
        ji = run.get("job_info") or {}
        if (ji.get("Project") or "") != req.project or (ji.get("Job #") or "") != req.job_number:
            raise HTTPException(status_code=422, detail="A selected structure belongs to a different job")
        name = " ".join(x for x in (ji.get("Unit") or "", run["template"]) if x)
        ok, reason = job_package.eligibility(run)
        if not ok:
            problems.append(f"{name}: {reason}")
            continue
        approved = run["approved"]
        template = _resolve_template(run["template"])
        try:
            bars, _record = evidence.resolve(
                user, template.name, run["inputs"], approved["source_run_id"],
                approved["source_input_revision"], approved["rows"],
                context={"Project": req.project, "Job #": req.job_number})
        except (ValueError, TypeError, OverflowError) as exc:
            problems.append(f"{name}: {exc}")
            continue
        info = {"Project": req.project, "Unit": ji.get("Unit") or "", "Job #": req.job_number,
                "Detailer": detailer}
        units.append((bars, template.name, {k: v for k, v in info.items() if v}))
        bodies.append({"run_id": int(run["id"]), "structure_instance_id": run.get("structure_instance_id"),
                       "unit": ji.get("Unit") or "", "template": template.name,
                       "approved_id": approved["approved_id"], "source_run_id": approved["source_run_id"],
                       "row_count": len(bars)})
    if problems:
        raise HTTPException(status_code=422, detail="No XML: not every selected unit is approved. "
                            + "; ".join(problems))
    job = {"Project": req.project, "Job #": req.job_number, "Detailer": detailer}
    xml = make_units_xml(units, job)
    sha = hashlib.sha256(xml.encode("utf-8")).hexdigest()
    record_id = evidence.digest(["units_export", bodies, sha])
    evidence.append(user, [evidence.event(
        "units_export", id=record_id, job={"Project": req.project, "Job #": req.job_number},
        artifact_sha256=sha, media_type="application/xml", units=bodies)])
    stem = "_".join(x for x in (_filename_part(req.job_number), _filename_part(req.project)) if x) or "job"
    return Response(content=xml, media_type="application/xml",
                    headers={"Content-Disposition": f'attachment; filename="{stem}_{len(units)}_units.xml"',
                             "X-CNSTRUCT-Evidence-ID": record_id})


APPROVED_DELETE_REFUSED = ("This structure has an approved barlist (or one waiting for re-approval), "
                           "so it can't be deleted. Approved structures are kept for every user.")


@app.delete("/api/history/{run_id}")
def history_delete(run_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Delete one of the caller's saved runs.

    A run that carries a detailer approval -- current, out of date and waiting
    for re-approval, or whose approval record is missing -- is refused (409)
    for every caller, admins included: there is no administrative removal
    workflow yet. Drafts delete as before. Every delete path (Saved Jobs, the
    job workspace, direct API calls) ends here.
    """
    from api import db
    from api import history
    run = db.load_run(user, run_id) if db.HAS_DB else history.load_run(run_id)
    if run is not None and run.get("approved_id"):
        raise HTTPException(status_code=409, detail=APPROVED_DELETE_REFUSED)
    # The check above gives the friendly early answer; the DELETE itself also
    # refuses approved rows, so an approval landing in between is never lost.
    if db.HAS_DB:
        deleted = db.delete_run(user, run_id)
    else:
        deleted = history.delete_run(run_id)
    if deleted is False:
        # The guarded DELETE removed nothing. If the caller can still see the
        # row, it is still there because it carries an approval, even when this
        # re-read is as stale as the first one: refuse (409), never report "ok"
        # for a row that was not deleted. A row the caller cannot see (another
        # user's, or missing) keeps the old 200 no-op.
        after = db.load_run(user, run_id) if db.HAS_DB else history.load_run(run_id)
        if after is not None:
            raise HTTPException(status_code=409, detail=APPROVED_DELETE_REFUSED)
    return {"ok": True}


# ── Contractor orders (public order link → in-app inbox) ─────────────────────
# The owner shares app.cnstruct.io/order/<token>; a contractor fills out the
# structure questionnaire there (rendered from the template schema, so it never
# drifts from the engine) and the submission lands in the owner's Orders inbox.
# The /api/order-form routes are public but token-gated (api/auth.py) and on
# the heavy rate-limit budget; the /api/orders inbox routes are session-authed.

@app.get("/api/order-form/{token}")
def order_form_info(token: str) -> dict[str, Any]:
    """What the public form needs to render: who it is for + the template list."""
    from api import orders
    valid, owner, _label = orders.resolve_link(token)
    if not valid:
        raise HTTPException(status_code=404, detail="This order link is not valid.")
    from api import profile as profile_store
    business = profile_store.get_profile(owner)
    return {
        "business_name": business.get("business_name") or "",
        "templates": ordered_template_names(),
        # Per-template contractor guidance: questions to answer in the notes
        # plus tips that explain the inputs (api/orders.CONTRACTOR_QUESTIONS).
        "guidance": orders.CONTRACTOR_QUESTIONS,
    }


@app.post("/api/order-form/{token}/diagram")
def order_form_diagram(token: str, req: GenerateRequest) -> dict[str, Any]:
    """Live structure diagrams for the public order form (token-gated).

    Same gallery the generator shows (/api/diagram is Pro-gated, so the public
    form gets its own token-checked path on the heavy rate-limit bucket) — the
    contractor sees the structure change as they type dimensions.
    """
    from api import orders
    valid, _owner, _label = orders.resolve_link(token)
    if not valid:
        raise HTTPException(status_code=404, detail="This order link is not valid.")
    return diagram(req)


@app.post("/api/order-form/{token}")
def order_form_submit(token: str, req: OrderSubmitRequest) -> dict[str, Any]:
    """Accept a contractor's order after validating it end to end.

    The inputs are run through the actual engine before anything is stored, so
    an out-of-range dimension bounces back to the contractor at fill time (as a
    422 with the engine's message) instead of arriving as a broken order. The
    run's summary (weight/bars/marks) is stored on the order so the inbox can
    quote straight off the row.
    """
    from api import orders
    valid, owner, label = orders.resolve_link(token)
    if not valid:
        raise HTTPException(status_code=404, detail="This order link is not valid.")
    template = _resolve_template(req.template, req)
    order = orders.normalize_order(template, req.inputs, req.contact,
                                   req.project, req.notes, req.needed_by,
                                   req.caltrans_year)
    files = orders.normalize_files(req.files)  # PDF magic + size/count caps
    bars, _params, _log = _generate_bars(template, order["inputs"])  # 422s w/ engine message
    order["link_label"] = label
    order["total_weight_lb"] = barlist_total_weight_lb(bars)
    order["total_bars"] = sum(b.qty for b in bars)
    order["mark_count"] = len({b.mark for b in bars})
    order_id = orders.save(owner, order)
    orders.save_files(owner, order_id, files)
    return {"ok": True, "id": order_id}


# NOTE: declared before /api/orders/{order_id} so "links" isn't eaten as an id.
@app.get("/api/orders/links")
def order_links_list(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """The caller's named order links (the default one is created on first use)."""
    from api import orders
    return {"links": orders.list_links(user)}


@app.post("/api/orders/links")
def order_links_create(
    req: OrderLinkCreateRequest, user: Optional[str] = Depends(require_user)
) -> dict[str, Any]:
    """Add a named link (one per GC/project) and return the updated list."""
    from api import orders
    return {"links": orders.create_link(user, req.label)}


@app.delete("/api/orders/links/{link_id}")
def order_links_delete(
    link_id: int, user: Optional[str] = Depends(require_user)
) -> dict[str, Any]:
    """Kill one link. Its past orders stay; the URL stops working."""
    from api import orders
    if not orders.delete_link(user, link_id):
        raise HTTPException(status_code=404, detail=f"No link with id {link_id}")
    return {"ok": True}


# Back-compat shims for app bundles that predate named links: both operate on
# the default (unlabeled) link.
@app.get("/api/orders/link")
def order_link(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    from api import orders
    links = orders.list_links(user)
    default = next((l for l in links if not l["label"]), links[0])
    return {"token": default["token"]}


@app.post("/api/orders/link/rotate")
def order_link_rotate(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    from api import orders
    links = orders.list_links(user)
    default = next((l for l in links if not l["label"]), links[0])
    orders.delete_link(user, default["id"])
    fresh = orders.create_link(user, default["label"])
    newest = fresh[-1]
    return {"token": newest["token"]}


@app.get("/api/orders")
def orders_list(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """The caller's order inbox, newest first, plus the unread count."""
    from api import orders
    items = orders.list_orders(user)
    return {"orders": items, "new": sum(1 for o in items if o["status"] == "new")}


@app.get("/api/orders/{order_id}")
def orders_get(order_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """One order with its full inputs, so it can be loaded into the generator."""
    from api import orders
    order = orders.load_order(user, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"No order with id {order_id}")
    # Orders can outlive a template rename — return the canonical name.
    saved_name = order.get("template", "")
    tpl = _resolve_registry_name(saved_name)
    if tpl is not None:
        if saved_name != tpl.name:
            order["inputs"] = alias_seed_inputs(saved_name, order.get("inputs"))
        order["template"] = tpl.name
    order["files"] = orders.list_files(user, order_id)
    return order


@app.get("/api/orders/{order_id}/files/{file_id}")
def orders_get_file(
    order_id: int, file_id: int, user: Optional[str] = Depends(require_user)
) -> Response:
    """Download one attached PDF (scoped to the caller's own orders)."""
    from api import orders
    # order_id is in the path for a readable URL; ownership is checked on the
    # file row itself, then pinned to the order so ids can't be mixed across
    # orders in a shared/bookmarked link.
    hit = orders.load_file(user, file_id)
    if hit is None or all(f["id"] != file_id for f in orders.list_files(user, order_id)):
        raise HTTPException(status_code=404, detail="No such attachment")
    filename, content_type, data = hit
    return Response(
        content=data,
        media_type=content_type or "application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/orders/{order_id}/status")
def orders_set_status(
    order_id: int, req: OrderStatusRequest, user: Optional[str] = Depends(require_user)
) -> dict[str, Any]:
    """Move an order through new → opened → done."""
    from api import orders
    if not orders.set_status(user, order_id, req.status):
        raise HTTPException(status_code=404, detail=f"No order with id {order_id}")
    return {"ok": True}


@app.delete("/api/orders/{order_id}")
def orders_delete(order_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Delete one of the caller's orders."""
    from api import orders
    orders.delete_order(user, order_id)
    return {"ok": True}


# ── Correction reviews (the flywheel store) ──────────────────────────────────
# Dane reviews a barlist (classic engine run or PRO extraction), corrects rows,
# and explains why. Each review is stored as (original, corrected, note) pairs:
# for classic that is the queue for fixing engine rules (tracked in docs/, per
# convention), for PRO it grades extraction quality. The corrected list itself
# is exported as the gold CSV through /api/export_bars/csv.

_REVIEW_SOURCES = {"classic", "pro"}
_REVIEW_STATUSES = {"edited", "added", "deleted"}
_REVIEW_MAX_ROWS = 500


def _review_to_store(req: SaveReviewRequest) -> dict[str, Any]:
    """Validate a review payload and flatten it for the store layer."""
    if req.source not in _REVIEW_SOURCES:
        raise HTTPException(status_code=422, detail=f"Unknown review source {req.source!r}")
    if len(req.rows) > _REVIEW_MAX_ROWS:
        raise HTTPException(
            status_code=422,
            detail=f"Too many correction rows ({len(req.rows)}; max {_REVIEW_MAX_ROWS})",
        )
    bad = sorted({r.status for r in req.rows} - _REVIEW_STATUSES)
    if bad:
        raise HTTPException(status_code=422, detail=f"Unknown correction status {bad[0]!r}")
    return {
        "source": req.source,
        "template": req.template.strip(),
        "job_info": {k: v for k, v in (req.job_info or {}).items() if v},
        "inputs": req.inputs or {},
        "pro_job_id": req.pro_job_id.strip(),
        "overall_note": req.overall_note.strip(),
        "row_count": max(0, int(req.row_count)),
        "rows": [r.model_dump() for r in req.rows],
        "session_key": req.session_key.strip()[:200],
        "source_run_id": req.source_run_id.strip()[:200],
    }


@app.post("/api/reviews")
def review_save(req: SaveReviewRequest, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Save a correction review (insert, or update in place when id is given)."""
    review = _review_to_store(req)
    from api import db
    if db.HAS_DB:
        review_id = db.save_review(user, review, review_id=req.id)
    else:
        from api import history
        review_id = history.save_review(review, review_id=req.id)
    return {"id": review_id}


@app.get("/api/reviews")
def review_list(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """List the caller's correction reviews, most recently updated first."""
    from api import db
    if db.HAS_DB:
        return {"reviews": db.list_reviews(user)}
    from api import history
    return {"reviews": history.list_reviews()}


@app.get("/api/reviews/{review_id}")
def review_get(review_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Load one review with its full correction rows."""
    from api import db
    if db.HAS_DB:
        review = db.load_review(user, review_id)
    else:
        from api import history
        review = history.load_review(review_id)
    if review is None:
        raise HTTPException(status_code=404, detail=f"No review with id {review_id}")
    return review


@app.delete("/api/reviews/{review_id}")
def review_delete(review_id: int, user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Delete one of the caller's correction reviews."""
    from api import db
    if db.HAS_DB:
        db.delete_review(user, review_id)
    else:
        from api import history
        history.delete_review(review_id)
    return {"ok": True}


# ── Feedback flywheel over the review store ──────────────────────────────────
# The Weekly Feedback Review / Bug List panels triage corrections from BOTH
# sources: CnstructPRO extraction edits (served by the separate PRO backend)
# and these — the classic "Review & correct" edits, flattened from the reviews
# store into the same shapes so the frontend merges them without translation.
# Triage state lives inside each review row's JSON (api/feedback.py), so no
# schema migration was needed.


def _reviews_full(user: Optional[str]) -> list[dict[str, Any]]:
    from api import db
    if db.HAS_DB:
        return db.list_reviews_full(user)
    from api import history
    return history.list_reviews_full()


def _load_review_any(user: Optional[str], review_id: int) -> Optional[dict[str, Any]]:
    from api import db
    if db.HAS_DB:
        return db.load_review(user, review_id)
    from api import history
    return history.load_review(review_id)


def _write_rows(user: Optional[str], review_id: int, rows: list[dict[str, Any]]) -> bool:
    from api import db
    if db.HAS_DB:
        return db.update_review_rows(user, review_id, rows)
    from api import history
    return history.update_review_rows(review_id, rows)


@app.get("/api/feedback/corrections")
def feedback_corrections(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Every classic correction as a triageable item, grouped by review."""
    from api import feedback
    corrections, job_feedback = feedback.flatten_reviews(_reviews_full(user))
    return {"corrections": corrections, "job_feedback": job_feedback}


def _apply_per_review(
    user: Optional[str],
    items: list[FeedbackItemKey],
    apply: Any,
) -> int:
    """Group triage items by review, apply row-wise, write each review once."""
    from api import feedback
    by_review: dict[int, list[FeedbackItemKey]] = {}
    for item in items:
        rid = feedback.parse_classic_job_id(item.job_id)
        if rid is None:
            raise HTTPException(status_code=422, detail=f"Not a classic job id: {item.job_id!r}")
        by_review.setdefault(rid, []).append(item)
    updated = 0
    for rid, batch in by_review.items():
        review = _load_review_any(user, rid)
        if review is None:
            continue
        rows = review.get("rows") or []
        changed = sum(1 for item in batch if apply(rows, item.row_idx))
        if changed and _write_rows(user, rid, rows):
            updated += changed
    return updated


@app.post("/api/feedback/corrections/triage")
def feedback_triage(
    req: FeedbackTriageRequest, user: Optional[str] = Depends(require_user)
) -> dict[str, Any]:
    """Set triage status (pending/gold/bug/dismissed) on classic corrections."""
    from api import feedback
    if req.status not in feedback.TRIAGE_STATUSES:
        raise HTTPException(status_code=422, detail=f"Unknown triage status {req.status!r}")
    updated = _apply_per_review(
        user, req.items, lambda rows, idx: feedback.apply_triage(rows, idx, req.status)
    )
    return {"updated": updated}


@app.get("/api/bugs")
def bugs_list(
    status: Optional[str] = None, user: Optional[str] = Depends(require_user)
) -> dict[str, Any]:
    """Classic corrections triaged 'bug' — engine issues to fix, open → resolved."""
    from api import feedback
    all_bugs = feedback.flatten_bugs(_reviews_full(user))
    bugs = [b for b in all_bugs if status is None or b["status"] == status]
    open_count = sum(1 for b in all_bugs if b["status"] == "open")
    return {"total": len(bugs), "open": open_count, "bugs": bugs}


@app.post("/api/bugs/status")
def bugs_status(
    req: BugStatusRequest, user: Optional[str] = Depends(require_user)
) -> dict[str, Any]:
    """Resolve or reopen classic bugs (with an optional fix note)."""
    from api import feedback
    if req.status not in feedback.BUG_STATUSES:
        raise HTTPException(status_code=422, detail=f"Unknown bug status {req.status!r}")
    updated = _apply_per_review(
        user, req.items,
        lambda rows, idx: feedback.apply_bug_status(rows, idx, req.status, req.resolution),
    )
    return {"updated": updated}


# ── Rebar Detailing Assistant ────────────────────────────────────────────────

@app.get("/api/standard-table/{name}")
def standard_table(name: str) -> dict[str, Any]:
    """Return the Caltrans standard-plan picker table for a template, or
    {table: null} if it has none."""
    from api import standard_tables
    return {"table": standard_tables.get_standard_table(name)}


@app.get("/api/mascot")
def mascot() -> dict[str, Any]:
    """Return a user-supplied mascot image from static/mascot/ as a data URI, or
    {image: null} so the frontend falls back to the built-in drawing. Any image
    file works (prefers one named 'ray.*', else the first image found) — so a
    dropped-in file is picked up regardless of its name."""
    import base64 as _b64
    from pathlib import Path as _Path
    mdir = _Path(__file__).parent.parent / "static" / "mascot"
    types = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg",
             ".jpeg": "image/jpeg", ".webp": "image/webp"}
    if not mdir.is_dir():
        return {"image": None}
    images = sorted(p for p in mdir.iterdir()
                    if p.is_file() and p.suffix.lower() in types)
    if not images:
        return {"image": None}
    # Prefer a file named ray.* if present, otherwise the first image.
    chosen = next((p for p in images if p.stem.lower() == "ray"), images[0])
    mime = types[chosen.suffix.lower()]
    uri = f"data:{mime};base64," + _b64.b64encode(chosen.read_bytes()).decode()
    return {"image": uri}


@app.get("/api/assistant/status")
def assistant_status() -> dict[str, Any]:
    """Whether an Anthropic API key is configured (assistant enabled)."""
    from api import assistant
    return {"enabled": assistant.is_enabled()}


@app.post("/api/assistant/key")
def assistant_set_key(req: AssistantKeyRequest) -> dict[str, Any]:
    """Save the user's Anthropic API key locally (desktop only).

    Disabled on the server: the key there is a single owner-controlled Fly
    secret, never settable over HTTP.
    """
    if IS_SERVER:
        raise HTTPException(status_code=404, detail="Not found")
    from api import assistant
    if not req.key.strip():
        raise HTTPException(status_code=422, detail="Empty API key")
    assistant.set_api_key(req.key)
    return {"enabled": True}


@app.post("/api/assistant/chat")
def assistant_chat(req: AssistantChatRequest) -> dict[str, Any]:
    """Answer a question about the current barlist (or rebar/Caltrans in general)."""
    from api import assistant
    if not assistant.is_enabled():
        raise HTTPException(status_code=400, detail="Assistant not enabled — add an API key.")

    template = _resolve_registry_name(req.template)  # honors retired display names
    bars, params_raw, warnings = None, None, None
    if template is not None:
        # Regenerate for context (deterministic) so the assistant sees the barlist.
        try:
            bars, params_raw, log = _generate_bars(template, req.inputs)
            lines = log.get_lines()
            warnings = [m for (_, tag, m, _, _) in lines if tag.strip() == "WARN"]
        except HTTPException:
            bars, params_raw, warnings = None, None, None

    template_name = template.name if template is not None else req.template
    log_lines = lines if template is not None and bars is not None else None
    try:
        reply = assistant.chat(template_name, params_raw, bars, warnings, req.messages, log_lines)
    except Exception as exc:
        logging.getLogger("cnstruct").warning("Assistant call failed: %s", exc)
        raise HTTPException(status_code=502, detail="Assistant temporarily unavailable")
    return {"reply": reply}


@app.post("/api/assistant/pro/chat")
def assistant_pro_chat(req: AssistantProChatRequest) -> dict[str, Any]:
    """Answer a question about a CnstructPRO plan set (sheet index + extracted rows)."""
    from api import assistant
    if not assistant.is_enabled():
        raise HTTPException(status_code=400, detail="Assistant not enabled — add an API key.")
    try:
        reply = assistant.pro_chat(req.job, req.sheets, req.rows, req.messages)
    except Exception as exc:
        logging.getLogger("cnstruct").warning("Assistant PRO chat failed: %s", exc)
        raise HTTPException(status_code=502, detail="Assistant temporarily unavailable")
    return {"reply": reply}


@app.post("/api/assistant/explain")
def assistant_explain(req: AssistantExplainRequest) -> dict[str, Any]:
    """Return Ray's plain-language walkthrough of the current barlist.

    On-demand (the user clicks "Explain this barlist"), so there is no LLM call
    per generate. Regenerates deterministically to feed Ray the exact bars and
    computation trace, then returns the educational explanation.
    """
    from api import assistant
    if not assistant.is_enabled():
        raise HTTPException(status_code=400, detail="Assistant not enabled — add an API key.")

    template = _resolve_registry_name(req.template)  # honors retired display names
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {req.template}")

    # Regenerate for context (deterministic) — errors surface as real HTTP codes.
    bars, params_raw, log = _generate_bars(template, req.inputs)
    lines = log.get_lines()
    warnings = [m for (_, tag, m, _, _) in lines if tag.strip() == "WARN"]

    try:
        explanation = assistant.explain(template.name, params_raw, bars, warnings, lines)
    except Exception as exc:
        logging.getLogger("cnstruct").warning("Assistant explain failed: %s", exc)
        raise HTTPException(status_code=502,
                            detail="Ray couldn't reach the model. Check the API key and try again.")
    return {"explanation": explanation}


def _sse(payload: dict[str, Any]) -> str:
    import json as _json
    return f"data: {_json.dumps(payload)}\n\n"


async def _stream_assistant(chunks, what: str) -> StreamingResponse:
    """Wrap an async text-chunk generator as an SSE response.

    Errors are delivered as a data event rather than an HTTP status: by the time
    the model fails the response has usually already started, so the status line
    is long gone and the client needs the message in-band.
    """
    async def events():
        try:
            async for text in chunks:
                if text:
                    yield _sse({"text": text})
        except Exception as exc:  # noqa: BLE001 — surface to the client, keep serving
            logging.getLogger("cnstruct").warning("Assistant %s stream failed: %s", what, exc)
            yield _sse({"error": "Ray couldn't reach the model. Check the API key and try again."})
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # Fly's proxy buffers by default; without this the whole "stream"
            # lands at once and the type-out effect is lost.
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/assistant/explain/stream")
async def assistant_explain_stream(req: AssistantExplainRequest) -> StreamingResponse:
    """Stream Ray's walkthrough token by token (SSE).

    Same content as /api/assistant/explain, delivered as it is written so the
    user reads along instead of watching a spinner. Clients fall back to the
    non-streaming route when this one is unavailable.
    """
    from starlette.concurrency import run_in_threadpool

    from api import assistant
    if not assistant.is_enabled():
        raise HTTPException(status_code=400, detail="Assistant not enabled — add an API key.")

    template = _resolve_registry_name(req.template)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {req.template}")

    # Generation is sync CPU work — keep it off the event loop.
    bars, params_raw, log = await run_in_threadpool(_generate_bars, template, req.inputs)
    lines = log.get_lines()
    warnings = [m for (_, tag, m, _, _) in lines if tag.strip() == "WARN"]

    return await _stream_assistant(
        assistant.explain_stream(template.name, params_raw, bars, warnings, lines),
        "explain",
    )


@app.post("/api/assistant/changes/stream")
async def assistant_changes_stream(req: AssistantChangesRequest) -> StreamingResponse:
    """Stream Ray's "what changed and why" between two sets of inputs (SSE).

    Both barlists are regenerated deterministically so the answer is grounded in
    two real computation traces; the causal explanation is the difference
    between them.
    """
    from starlette.concurrency import run_in_threadpool

    from api import assistant
    if not assistant.is_enabled():
        raise HTTPException(status_code=400, detail="Assistant not enabled — add an API key.")

    template = _resolve_registry_name(req.template)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {req.template}")

    new_bars, new_params, new_log = await run_in_threadpool(_generate_bars, template, req.inputs)
    old_bars, old_params, old_log = await run_in_threadpool(_generate_bars, template, req.prev_inputs)

    return await _stream_assistant(
        assistant.explain_changes_stream(
            template.name, old_params, new_params, old_bars, new_bars,
            old_log.get_lines(), new_log.get_lines(),
        ),
        "changes",
    )


@app.post("/api/assistant/changes/diff")
async def assistant_changes_diff(req: AssistantChangesRequest) -> dict[str, Any]:
    """The structured barlist diff alone — no LLM call, no API key needed.

    The UI uses this to decide whether a re-generate is worth explaining (and to
    show the changed marks) before spending a model call.
    """
    from starlette.concurrency import run_in_threadpool

    from web.assistant import barlist_diff, input_diff

    template = _resolve_registry_name(req.template)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {req.template}")

    new_bars, _, _ = await run_in_threadpool(_generate_bars, template, req.inputs)
    old_bars, _, _ = await run_in_threadpool(_generate_bars, template, req.prev_inputs)
    diff = barlist_diff(old_bars, new_bars)
    return {"diff": diff, "inputs_changed": input_diff(req.prev_inputs, req.inputs)}


# ── Admin: grant/revoke access (you + your boss, no Stripe needed) ─────────────

@app.post("/api/admin/grant")
def admin_grant(req: GrantRequest, admin: Optional[str] = Depends(require_admin)) -> dict[str, Any]:
    """Admin-only: grant or change a user's plan (comp yourself / your boss)."""
    from api import db
    if not db.HAS_DB:
        raise HTTPException(status_code=400, detail="No database configured")
    db.set_plan(req.user_id, req.plan)
    return {"user_id": req.user_id, "plan": req.plan}


@app.post("/api/admin/revoke")
def admin_revoke(req: GrantRequest, admin: Optional[str] = Depends(require_admin)) -> dict[str, Any]:
    """Admin-only: revoke a user's plan (set to free)."""
    from api import db
    if not db.HAS_DB:
        raise HTTPException(status_code=400, detail="No database configured")
    db.set_plan(req.user_id, "free", status="canceled")
    return {"user_id": req.user_id, "plan": "free"}


# ── Stripe billing (self-serve subscriptions) ─────────────────────────────────

@app.post("/api/billing/checkout")
def billing_checkout(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Start a Stripe Checkout subscription for the signed-in user."""
    from api import billing
    if not billing.ENABLED:
        raise HTTPException(status_code=503, detail="Billing is not configured yet")
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return {"url": billing.create_checkout_session(user)}


@app.post("/api/billing/portal")
def billing_portal(user: Optional[str] = Depends(require_user)) -> dict[str, Any]:
    """Open the Stripe billing portal so the user can manage or cancel."""
    from api import billing
    if not billing.ENABLED:
        raise HTTPException(status_code=503, detail="Billing is not configured yet")
    url = billing.create_portal_session(user)
    if not url:
        raise HTTPException(status_code=404, detail="No subscription to manage")
    return {"url": url}


@app.post("/api/stripe/webhook")
async def stripe_webhook(request: Request) -> dict[str, Any]:
    """Stripe webhook (public, signature-verified): syncs the subscriptions table."""
    from api import billing
    if not billing.ENABLED:
        raise HTTPException(status_code=503, detail="Billing is not configured")
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    try:
        etype = billing.handle_event(payload, sig)
    except Exception as exc:
        logging.getLogger("cnstruct").warning("Stripe webhook rejected: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid webhook signature or payload")
    return {"received": True, "type": etype}


# Observability only: wrappers preserve renderer arguments/results and cache state.
_perf.install_render_tracing(diagram_gallery, diagram_gen)
_perf.import_complete()
