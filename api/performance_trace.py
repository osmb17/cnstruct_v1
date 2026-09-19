"""Opt-in Classic latency diagnostics; no inputs, tokens or images are logged.

Enable CNSTRUCT_PERF_TRACE=1 before process launch. Durations are inclusive;
child spans must not be added to parent spans. ASGI arrival is NOT Fly arrival.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import json
import logging
import os
import time
import uuid

ENABLED = os.getenv("CNSTRUCT_PERF_TRACE") == "1"
_STARTED = time.perf_counter()
_BOOT = uuid.uuid4().hex[:12]
_STATE = ContextVar("cnstruct_perf", default=None)
_IMPORTS = []


def emit(event, **fields):
    logging.getLogger("uvicorn.error").info("cnstruct_perf %s", json.dumps({
        "event": event, "unix_ms": time.time() * 1000, "pid": os.getpid(),
        "boot": _BOOT, "machine": os.getenv("FLY_MACHINE_ID"), **fields,
    }, separators=(",", ":")))


@contextmanager
def stage(name):
    if not ENABLED:
        yield
        return
    state = _STATE.get()
    start, cpu = time.perf_counter(), time.thread_time()
    try:
        yield
    finally:
        span = {"name": name, "ms": (time.perf_counter() - start) * 1000,
                "thread_cpu_ms": (time.thread_time() - cpu) * 1000}
        if state is not None:
            span["start_ms"] = (start - state["start"]) * 1000
            state["spans"].append(span)
        elif name in {"matplotlib_import", "drawing_imports"}:
            _IMPORTS.append(span)


def measured(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with stage(name):
                return fn(*args, **kwargs)
        return wrapped
    return decorate


def flag(name, value):
    state = _STATE.get()
    if state is not None:
        state["flags"][name] = value


def install_render_tracing(gallery, drawings):
    if not ENABLED:
        return
    for module, names in (
        (gallery, ("render_gallery", "_render_iso")),
        (drawings, ("_plan_base_img", "_find_dots", "_to_png",
                    "get_diagram_live", "get_plan_view_live", "get_section_views_live")),
    ):
        for name in names:
            setattr(module, name, measured(name)(getattr(module, name)))


def import_complete():
    if ENABLED:
        emit("python_app_import_complete", elapsed_ms=(time.perf_counter() - _STARTED) * 1000,
             spans=_IMPORTS)


class TimingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if ENABLED and scope["type"] == "lifespan":
            emit("app_startup_enter")

            async def startup_send(message):
                if message["type"].startswith("lifespan.startup."):
                    emit(message["type"], since_import_ms=(time.perf_counter() - _STARTED) * 1000)
                await send(message)

            return await self.app(scope, receive, startup_send)
        if not ENABLED or scope["type"] != "http" or scope["path"] != "/api/diagram":
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        trace = uuid.uuid4().hex
        state = {"start": start, "spans": [], "flags": {}}
        token = _STATE.set(state)
        headers = dict(scope.get("headers", []))
        # Fly's ID is correlation only; no assumptions about its clock encoding.
        fly_id = headers.get(b"fly-request-id", b"").decode("ascii", "replace")[:128]
        emit("asgi_arrival", trace=trace, fly_request_id=fly_id)
        size = 0
        response_start_ms = None
        status = None

        async def timed_send(message):
            nonlocal size, response_start_ms, status
            if message["type"] == "http.response.start":
                response_start_ms = (time.perf_counter() - start) * 1000
                status = message["status"]
                timing = f"app;dur={response_start_ms:.2f}"
                for span in state["spans"]:
                    if span["name"] in {"diagram_route", "render_gallery", "get_diagram_live",
                                        "get_plan_view_live", "get_section_views_live", "_render_iso"}:
                        timing += f", {span['name'].lstrip('_')};dur={span['ms']:.2f}"
                message = {**message, "headers": [*message.get("headers", []),
                    (b"server-timing", timing.encode()), (b"x-cnstruct-trace", trace.encode())]}
            elif message["type"] == "http.response.body":
                size += len(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, receive, timed_send)
        finally:
            emit("asgi_complete", trace=trace, status=status,
                 elapsed_ms=(time.perf_counter() - start) * 1000,
                 response_start_ms=response_start_ms, wire_body_bytes=size,
                 spans=state["spans"], **state["flags"])
            _STATE.reset(token)
