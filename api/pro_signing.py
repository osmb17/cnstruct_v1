"""Short-lived signed URLs for the PRO backend's browser-fetched resources.

Why this exists
---------------
Three PRO resources are loaded by the browser itself rather than by fetch():
the sheet page image (``<img src>``), the xlsx export and the artifact
downloads (``<a href>``). Neither tag can carry an Authorization header, which
is why the shared PRO key was smuggled in as ``?api_key=`` — and why it had to
be bundled into the client, where anyone viewing source could read it.

A signature replaces it. The main API is already Clerk-authenticated, so it can
mint a token for a signed-in user and hand back a URL that points straight at
the PRO backend. The browser loads sheet images directly from there; the bytes
never pass through this API.

What a token covers
-------------------
One job, for a few minutes. The signature is over the JOB ID, not the whole
URL, so a single token works for every page, artifact and export of the job the
user is looking at (one round trip per job, not per page) while still being
useless against any other job. Expiry bounds the damage if a URL leaks through
a referrer header, a screenshot or a shared link.

Both services must compute this identically, so keep the payload format frozen:

    payload = f"{job_id}\\n{exp}"
    sig     = hex(HMAC_SHA256(secret, payload))

The mirror of this file lives in the PRO backend (VistaProgram
src/cnstruct_api.py). Change one, change both.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time

# Shared with the PRO backend. Absent, signing is off and the caller should fall
# back to the old key-in-URL path rather than mint tokens nobody can verify.
SIGNING_SECRET = os.environ.get("CNSTRUCT_PRO_SIGNING_SECRET", "").strip()

# Long enough to open a job, page through its sheets and click an export;
# short enough that a leaked URL is worthless by the time it travels.
DEFAULT_TTL_SECONDS = 15 * 60


def signing_enabled() -> bool:
    return bool(SIGNING_SECRET)


def sign_job(job_id: str, ttl: int = DEFAULT_TTL_SECONDS,
             secret: str | None = None, now: float | None = None) -> tuple[int, str]:
    """Return (exp, hex signature) authorising *job_id* until exp."""
    key = (secret if secret is not None else SIGNING_SECRET).encode()
    exp = int((now if now is not None else time.time()) + ttl)
    payload = f"{job_id}\n{exp}".encode()
    return exp, hmac.new(key, payload, hashlib.sha256).hexdigest()


def verify_job(job_id: str, exp: str | int, sig: str,
               secret: str | None = None, now: float | None = None) -> bool:
    """True when *sig* authorises *job_id* and has not expired.

    Compared in constant time, and the expiry is checked only after the
    signature verifies so a caller cannot probe validity by timing.
    """
    key = (secret if secret is not None else SIGNING_SECRET)
    if not key or not sig:
        return False
    try:
        exp_i = int(exp)
    except (TypeError, ValueError):
        return False
    payload = f"{job_id}\n{exp_i}".encode()
    expected = hmac.new(key.encode(), payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return False
    return (now if now is not None else time.time()) < exp_i
