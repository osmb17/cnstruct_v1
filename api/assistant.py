"""
api/assistant.py — Rebar Detailing Assistant backend.

Wraps the Anthropic Messages API with the context-aware system prompt built by
web.assistant.build_system_prompt, so the assistant knows about the current
barlist and can explain it, cite ACI 318 / Caltrans, etc.

The API key is per-machine: read from the ANTHROPIC_API_KEY env var, or from a
local config file the user fills in via the app's assistant settings:

  ~/Library/Application Support/CNSTRUCT/config.json   {"anthropic_api_key": "..."}

(No shared key is bundled into the app — that would be insecure.)
"""

from __future__ import annotations

import json
import os
from typing import Any

from api.auth import IS_SERVER
from api.history import _data_dir

_CONFIG_PATH = _data_dir() / "config.json"

# Enough room so answers can actually explain, not just summarize.
MAX_TOKENS = 2048
# The walkthrough teaches every mark in prose, which runs a good deal longer than
# a formula list — a 16-mark structure needs the headroom or it truncates mid-bar.
EXPLAIN_MAX_TOKENS = 8192

# Persona for the assistant — a friendly, knowledgeable rebar mascot.
# Prepended to the shared context prompt; keeps the technical accuracy but adds
# an approachable, plain-language voice.
PERSONA = (
    "You are Ray, a friendly and experienced rebar detailer who helps the user "
    "right inside the CNSTRUCT app. Explain things clearly and patiently in plain "
    "language, like a seasoned colleague on the crew — warm, encouraging, and never "
    "condescending. Keep your technical accuracy rock-solid: ground answers in the "
    "job context below and cite ACI 318 or the relevant Caltrans standard plan when "
    "it helps. Be concise and practical. Do not use emoji."
)


def _load_config() -> dict[str, Any]:
    try:
        return json.loads(_CONFIG_PATH.read_text())
    except Exception:
        return {}


def get_api_key() -> str | None:
    # Server: a single owner-controlled key from the environment only, never a
    # client-writable file. Desktop: env var or the local config the user fills in.
    #
    # Always stripped: a key pasted from a web page or PDF can carry invisible
    # trailing whitespace (a newline, or U+2028 LINE SEPARATOR). The SDK sends
    # the key as the x-api-key header, header values must be ASCII, and the
    # resulting UnicodeEncodeError surfaces as a misleading "check the API key"
    # long after the key itself is correct.
    if IS_SERVER:
        return (os.environ.get("ANTHROPIC_API_KEY") or "").strip() or None
    raw = os.environ.get("ANTHROPIC_API_KEY") or _load_config().get("anthropic_api_key") or ""
    return raw.strip() or None


def set_api_key(key: str) -> None:
    if IS_SERVER:
        raise RuntimeError("Setting the Anthropic key over HTTP is disabled on the server.")
    cfg = _load_config()
    cfg["anthropic_api_key"] = key.strip()
    _CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


def is_enabled() -> bool:
    return bool(get_api_key())


def chat(
    template_name: str,
    params_raw: dict | None,
    bars: list | None,
    warnings: list | None,
    messages: list[dict[str, str]],
    log_lines: list | None = None,
) -> str:
    """Return the assistant's reply for a conversation, grounded in the barlist.

    When `log_lines` (the ReasoningLogger trace) is supplied, the exact
    step-by-step engine computation is appended so Ray can answer follow-ups
    with the real numbers, not a paraphrase.
    """
    key = get_api_key()
    if not key:
        raise RuntimeError("No Anthropic API key configured.")

    import anthropic

    from web.assistant import (
        MODEL, _VOICE, _fmt_trace, build_system_prompt, engine_source_reference,
    )

    system = PERSONA + "\n\n" + build_system_prompt(template_name, params_raw, bars, None, warnings)
    trace = _fmt_trace(log_lines or [])
    if trace:
        system += (
            "\n\n**Computation trace** (the exact engine steps for this barlist — "
            "use these actual numbers):\n```\n" + trace + "\n```"
        )
    engine_ref = engine_source_reference(template_name)
    if engine_ref:
        system += (
            "\n\n" + engine_ref
            + "\n\nWhen the user asks how a number was derived, walk through the "
            "actual computation from the source and trace above, in plain language "
            "with the real values plugged in.\n\n" + _VOICE
        )
    client = anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=1)
    resp = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        # The system prompt now carries the engine source (can be ~25k tokens);
        # cache it so multi-turn conversations don't re-bill the full prefix.
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": m["role"], "content": m["content"]} for m in messages],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _cell(v: Any, cap: int = 0) -> str:
    """Stringify a PRO CSV cell: pandas NaN -> '', optional length cap."""
    s = str(v or "").strip()
    if s.lower() == "nan":
        s = ""
    if cap and len(s) > cap:
        s = s[: cap - 1] + "…"
    return s


# Keep the grounding prompt bounded on big plan sets — beyond this the rows
# table is truncated with an explicit marker so Ray never silently guesses.
PRO_CHAT_MAX_ROWS = 400


def build_pro_chat_prompt(
    job: dict | None,
    sheets: list[dict] | None,
    rows: list[dict] | None,
) -> str:
    """System prompt grounding Ray in a CnstructPRO extraction job.

    Unlike classic chat (engine-grounded: template, params, computation trace),
    PRO chat is plan-set-grounded: the sheet index and every extracted row,
    including page/sheet provenance, detail refs, and drawing evidence, so Ray
    can answer "where is the footing schedule", "what drives the W3 quantity",
    "which sheets reference detail 5/S3".
    """
    job = job or {}
    parts: list[str] = [PERSONA]
    name = _cell(job.get("filename")) or "the uploaded plan set"
    parts.append(
        "The user is in CnstructPRO reviewing a barlist that was automatically "
        f"extracted from **{name}**. Everything below comes from that extraction. "
        "Ground every answer in it: cite the page (and sheet number when known) "
        "for anything you point at, and quote the drawing evidence when it helps. "
        "Rows are conservative — if something was not explicit on the drawings it "
        "is flagged for review rather than guessed. Never invent bars, marks, "
        "quantities, or dimensions that are not in the data. If the user asks "
        "about something outside this plan set, answer from general rebar and "
        "Caltrans knowledge and say it is not from these drawings."
    )

    if sheets:
        lines = ["**Sheet index** (page → sheet):"]
        for s in sheets:
            page = _cell(s.get("page"))
            label = _cell(s.get("sheet")) or "(no sheet number detected)"
            extra = _cell(s.get("structures"), 200)
            lines.append(f"- page {page}: {label}" + (f" — {extra}" if extra else ""))
        parts.append("\n".join(lines))

    if rows:
        header = (
            "Page | Sheet | Structure | Mark | Size | Qty | Length | Shape | "
            "Spacing | Location | DetailRef | Review | Evidence"
        )
        lines = [
            f"**Extracted barlist** ({len(rows)} rows):",
            "```",
            header,
        ]
        for r in rows[:PRO_CHAT_MAX_ROWS]:
            lines.append(" | ".join([
                _cell(r.get("page")),
                _cell(r.get("sheet")),
                _cell(r.get("structure"), 40),
                _cell(r.get("mark")),
                _cell(r.get("size")),
                _cell(r.get("qty")),
                _cell(r.get("length")),
                _cell(r.get("shape")),
                _cell(r.get("spacing")),
                _cell(r.get("location"), 60),
                _cell(r.get("detail_ref"), 40),
                _cell(r.get("review"), 60),
                _cell(r.get("evidence"), 160),
            ]))
        if len(rows) > PRO_CHAT_MAX_ROWS:
            lines.append(f"... ({len(rows) - PRO_CHAT_MAX_ROWS} more rows omitted — "
                         "say so if an answer would depend on them)")
        lines.append("```")
        parts.append("\n".join(lines))

    return "\n\n".join(parts)


def pro_chat(
    job: dict | None,
    sheets: list[dict] | None,
    rows: list[dict] | None,
    messages: list[dict[str, str]],
) -> str:
    """Return Ray's reply for a PRO-mode conversation, grounded in the plan set."""
    key = get_api_key()
    if not key:
        raise RuntimeError("No Anthropic API key configured.")

    import anthropic

    from web.assistant import MODEL

    system = build_pro_chat_prompt(job, sheets, rows)
    client = anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=1)
    resp = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        # The rows table dominates the prompt; cache it across the conversation.
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": m["role"], "content": m["content"]} for m in messages],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def explain(
    template_name: str,
    params_raw: dict | None,
    bars: list | None,
    warnings: list | None,
    log_lines: list | None,
) -> str:
    """Return Ray's plain-language, educational walkthrough of the barlist.

    Non-streaming (`messages.create`) for reliability — the sync streaming
    client stalls inside FastAPI's threadpool, while create works cleanly (same
    path as chat). Grounded in the generated bars and the engine's computation
    trace so the math is real, mark by mark. TODO: revisit streaming once the
    async-stream-in-uvicorn issue is understood, for a live type-out.
    """
    key = get_api_key()
    if not key:
        raise RuntimeError("No Anthropic API key configured.")

    import anthropic

    from web.assistant import MODEL, build_explain_prompt

    system, user_msg = build_explain_prompt(template_name, params_raw, bars, warnings, log_lines)
    client = anthropic.Anthropic(api_key=key, timeout=120.0, max_retries=1)
    resp = client.messages.create(
        model=MODEL,
        max_tokens=EXPLAIN_MAX_TOKENS,
        # Sonnet 5 defaults extended thinking ON; the complex "explain every
        # mark" prompt burned the whole token budget thinking and emitted no
        # text. We want a direct written walkthrough, so turn thinking off.
        thinking={"type": "disabled"},
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_msg}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


async def explain_stream(
    template_name: str,
    params_raw: dict | None,
    bars: list | None,
    warnings: list | None,
    log_lines: list | None,
):
    """Yield Ray's walkthrough in chunks as the model writes it.

    Async on purpose: the sync streaming client stalls when FastAPI runs it in
    its threadpool (see `explain`), while AsyncAnthropic streams cleanly on the
    event loop. `explain` stays as the non-streaming fallback.
    """
    key = get_api_key()
    if not key:
        raise RuntimeError("No Anthropic API key configured.")

    import anthropic

    from web.assistant import MODEL, build_explain_prompt

    system, user_msg = build_explain_prompt(template_name, params_raw, bars, warnings, log_lines)
    client = anthropic.AsyncAnthropic(api_key=key, timeout=120.0, max_retries=1)
    async with client.messages.stream(
        model=MODEL,
        max_tokens=EXPLAIN_MAX_TOKENS,
        thinking={"type": "disabled"},
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        async for text in stream.text_stream:
            yield text


async def explain_changes_stream(
    template_name: str,
    old_inputs: dict | None,
    new_inputs: dict | None,
    old_bars: list,
    new_bars: list,
    old_log_lines: list | None = None,
    new_log_lines: list | None = None,
):
    """Yield Ray's "what changed and why" walkthrough between two barlists."""
    key = get_api_key()
    if not key:
        raise RuntimeError("No Anthropic API key configured.")

    import anthropic

    from web.assistant import MODEL, build_diff_prompt

    system, user_msg = build_diff_prompt(
        template_name, old_inputs, new_inputs, old_bars, new_bars,
        old_log_lines, new_log_lines,
    )
    client = anthropic.AsyncAnthropic(api_key=key, timeout=120.0, max_retries=1)
    async with client.messages.stream(
        model=MODEL,
        max_tokens=EXPLAIN_MAX_TOKENS,
        thinking={"type": "disabled"},
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        async for text in stream.text_stream:
            yield text
