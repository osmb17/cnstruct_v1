"""
Tag reading by vision model — the paid fallback behind the free browser OCR.

Tesseract (desktop/src/lib/tagOcr.ts) reads machine-printed tags on the
operator's own device for nothing. It cannot read handwriting, and it gives up
on badly lit or skewed photos. This module is what those photos fall back to.

It is deliberately per-photo and opt-in: the shop presses "Read with AI" on the
one tag that came back blank, not on the whole batch. Every call spends the
owner's Anthropic credits, so the cost has to stay proportional to the photos
that actually need it.

Like the Tesseract path, the result is a DRAFT — it lands in the editable tag
table for the operator to check before anything is cut.
"""

from __future__ import annotations

import base64
import binascii
from typing import Any

from api.assistant import get_api_key

# Reading four short fields off a form is not a reasoning task, but leaving
# thinking on avoids the documented disabled-thinking failure modes; low effort
# keeps the spend proportional to the job.
MODEL = "claude-opus-5"
EFFORT = "low"
MAX_TOKENS = 1024

# A tag photo is small once downscaled. This is a backstop against a client that
# skips the downscale, sized well above a legible 1600px JPEG.
MAX_IMAGE_BYTES = 5 * 1024 * 1024

_MEDIA_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}

# The Caltrans-style fabrication tag this reads. Giving the model the actual
# layout is what stops it grabbing GRADE (60) as a quantity — the same trap the
# Tesseract path has to defend against with column anchoring.
SYSTEM = """You read rebar fabrication tags from photographs for a steel shop.

The tag is a pre-printed form. Its labels are laid out in two rows of four:

    JOB#      | LOT#  | BID ITEM | GRADE
    QUANTITY  | SIZE  | LENGTH   | MARK

Each value is written or printed in the box BELOW its label. Values may be
machine-printed (dot matrix) or filled in by hand.

Return only these four fields:

- size:   the bar size from the SIZE box, formatted "#5". Valid sizes are #3
          through #11 only. A tag may write it as "5", "#5", or "No. 5".
- length: the cut length from the LENGTH box, formatted feet-inches as "12-4"
          (12 feet 4 inches). Tags write this as "12-4", "12'-4\"", or "1-05".
          Keep fractional inches if present: "5-11 3/8".
- qty:    the number from the QUANTITY box, digits only.
- mark:   the MARK box, usually one to four letters or digits (e.g. "TF").

CRITICAL — do not confuse the rows. GRADE is almost always 60 or 40, LOT# and
BID ITEM are small integers, and all three sit in the row ABOVE the fields you
want. A number is only a quantity if it is in the box under the QUANTITY label.
Reading GRADE as a quantity would make the shop cut 60 bars instead of 144.

When a box is empty, cut off, illegible, or you are guessing, return an empty
string for that field and name it in "uncertain". A blank field costs the
operator one keystroke; a confident wrong number gets steel cut wrong. Never
invent a plausible value to fill a field.

Use "note" only when something about the photo needs saying in a few words
(for example "bottom of tag cut off" or "handwriting very faint"). Otherwise
return an empty string."""

# additionalProperties:false and a full `required` list are what make the schema
# strict — the model cannot return a shape the caller has to defend against.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "size": {"type": "string", "description": 'Bar size "#3"-"#11", or "" if not legible'},
        "length": {"type": "string", "description": 'Feet-inches e.g. "12-4", or "" if not legible'},
        "qty": {"type": "string", "description": 'Quantity, digits only, or "" if not legible'},
        "mark": {"type": "string", "description": 'Mark/tag label, or "" if absent'},
        "uncertain": {
            "type": "array",
            "description": "Fields that were guessed or unreadable",
            "items": {"type": "string", "enum": ["size", "length", "qty", "mark"]},
        },
        "note": {"type": "string", "description": "Short remark about the photo, or empty"},
    },
    "required": ["size", "length", "qty", "mark", "uncertain", "note"],
    "additionalProperties": False,
}


class TagVisionError(RuntimeError):
    """Anything that stops a read: no key, bad image, model declined."""


def split_data_uri(uri: str) -> tuple[str, str]:
    """('image/jpeg', '<base64>') from a data URI. Raises on anything else.

    Only data URIs are accepted — never a remote URL. A caller-supplied URL
    would let this endpoint fetch arbitrary hosts on the server's behalf.
    """
    if not isinstance(uri, str) or not uri.startswith("data:"):
        raise TagVisionError("Expected an inline image, not a URL.")
    try:
        header, payload = uri.split(",", 1)
        media_type = header[5:].split(";", 1)[0].strip().lower()
    except ValueError:
        raise TagVisionError("That image is not a valid data URI.")

    if media_type not in _MEDIA_TYPES:
        raise TagVisionError(
            f"Unsupported image type {media_type or '(none)'}. "
            "Use PNG, JPEG, WebP, or GIF."
        )
    # Validate the payload here so a corrupt upload fails locally instead of
    # spending a model call to find out.
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise TagVisionError("That image could not be decoded.")
    if not raw:
        raise TagVisionError("That image is empty.")
    if len(raw) > MAX_IMAGE_BYTES:
        raise TagVisionError(
            f"That image is {len(raw) // 1024}KB; the limit is "
            f"{MAX_IMAGE_BYTES // 1024}KB. Reduce it before uploading."
        )
    return media_type, payload


def read_tag(image_data_uri: str) -> dict[str, Any]:
    """Read one tag photo. Returns the four fields plus what it was unsure of.

    One photo per call on purpose: the shop pays for the tags Tesseract could
    not read, not for the batch, and one unreadable photo cannot spoil the rest.
    """
    key = get_api_key()
    if not key:
        raise TagVisionError("AI tag reading is not configured on this server.")

    media_type, payload = split_data_uri(image_data_uri)

    import anthropic

    client = anthropic.Anthropic(api_key=key, timeout=90.0, max_retries=1)
    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM,
            output_config={
                "effort": EFFORT,
                "format": {"type": "json_schema", "schema": SCHEMA},
            },
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": payload,
                        },
                    },
                    {"type": "text", "text": "Read this rebar tag."},
                ],
            }],
        )
    except anthropic.APIStatusError as exc:
        raise TagVisionError(f"The reader is unavailable right now ({exc.status_code}).")
    except anthropic.APIConnectionError:
        raise TagVisionError("Could not reach the reader. Check the connection.")

    # Check stop_reason BEFORE touching content: a declined request returns 200
    # with an empty content list, so indexing it blind would raise IndexError.
    if resp.stop_reason == "refusal":
        raise TagVisionError("The reader declined to process that image.")
    if resp.stop_reason == "max_tokens":
        raise TagVisionError("The reader ran out of room before finishing.")

    text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
    if not text.strip():
        raise TagVisionError("The reader returned nothing for that image.")

    import json

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # output_config.format guarantees valid JSON, so this means something
        # changed underneath us rather than a normal bad read.
        raise TagVisionError("The reader returned a malformed result.")

    return normalise(data, resp)


def normalise(data: dict[str, Any], resp: Any = None) -> dict[str, Any]:
    """Coerce the model's fields into the exact shape the tag table expects."""
    def s(key: str) -> str:
        v = data.get(key)
        return v.strip() if isinstance(v, str) else ""

    size = s("size")
    if size and not size.startswith("#"):
        size = f"#{size.lstrip('#')}"
    # The schema constrains the shape, not the semantics — a size outside
    # #3-#11 is not a real bar and must not reach the optimizer.
    if size and size[1:] not in {str(n) for n in range(3, 12)}:
        size = ""

    qty = "".join(ch for ch in s("qty") if ch.isdigit())

    uncertain = data.get("uncertain")
    uncertain = [u for u in uncertain if isinstance(u, str)] if isinstance(uncertain, list) else []

    out: dict[str, Any] = {
        "size": size,
        "length": s("length"),
        "qty": qty,
        "mark": s("mark")[:12],
        "uncertain": uncertain,
        "note": s("note")[:200],
    }
    if resp is not None and getattr(resp, "usage", None):
        # Surfaced so the owner can see what their key is being spent on —
        # every one of these calls is billed to them, not the end user.
        out["usage"] = {
            "input_tokens": getattr(resp.usage, "input_tokens", 0),
            "output_tokens": getattr(resp.usage, "output_tokens", 0),
        }
    return out
