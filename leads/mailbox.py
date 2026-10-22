"""Mailbox access for email-based bid sources.

GmailMailbox reads messages through the Gmail API with the read-only scope
(https://www.googleapis.com/auth/gmail.readonly). It never sends, labels or
deletes mail. Credentials come only from the environment:

    LEADS_GMAIL_CLIENT_ID       OAuth client (Desktop app) for the bid mailbox
    LEADS_GMAIL_CLIENT_SECRET
    LEADS_GMAIL_REFRESH_TOKEN   refresh token granted for gmail.readonly
    LEADS_EMAIL_RAW_DIR         optional: save each new message as <sha256>.eml
                                here (use a gitignored path such as
                                leads_discovery/email) to collect real samples

Message bodies are parsed in memory and never written to the database.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr
from pathlib import Path
from typing import Any, Callable, Optional

TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
ENV_KEYS = ("LEADS_GMAIL_CLIENT_ID", "LEADS_GMAIL_CLIENT_SECRET", "LEADS_GMAIL_REFRESH_TOKEN")


class MailboxError(RuntimeError):
    """Mailbox not configured or unreachable. Messages never include secrets."""


@dataclass
class MailMessage:
    message_id: str                 # RFC 5322 Message-ID (dedupe key)
    provider_id: str
    received_at: Optional[datetime]
    sender: str                     # address only
    subject: str
    text: str                       # plain text (HTML converted), in memory only
    raw_sha256: str
    headers: dict[str, str] = field(default_factory=dict)  # From/To/Date/Subject/Message-ID only
    links: list[str] = field(default_factory=list)          # http(s) href targets, in memory only

    @classmethod
    def from_bytes(cls, raw: bytes, provider_id: str = "",
                   received_at: Optional[datetime] = None) -> "MailMessage":
        msg: EmailMessage = BytesParser(policy=policy.default).parsebytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        mid = (msg.get("Message-ID") or "").strip().strip("<>")
        return cls(
            message_id=mid or f"sha256:{sha}",
            provider_id=provider_id,
            received_at=received_at,
            sender=parseaddr(msg.get("From") or "")[1].lower(),
            subject=str(msg.get("Subject") or "").strip(),
            text=_text(msg),
            raw_sha256=sha,
            links=_links(msg),
            headers={k: str(msg.get(k)) for k in ("From", "To", "Date", "Subject", "Message-ID")
                     if msg.get(k) is not None},
        )

    def meta(self) -> dict[str, Any]:
        """What the ledger keeps: metadata and a hash, never the body."""
        return {"message_id": self.message_id, "provider_id": self.provider_id,
                "received_at": self.received_at, "sender": self.sender,
                "subject": self.subject, "raw_sha256": self.raw_sha256}


def _text(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = part.get_content()
    if part.get_content_subtype() == "html":
        from leads.adapters.planetbids import html_text
        return html_text(content)
    return content


def _links(msg: EmailMessage) -> list[str]:
    part = msg.get_body(preferencelist=("html",))
    if part is None:
        return []
    from html.parser import HTMLParser

    found: dict[str, None] = {}

    class _Hrefs(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                href = dict(attrs).get("href") or ""
                if href.startswith(("https://", "http://")):
                    found.setdefault(href, None)

    p = _Hrefs(convert_charrefs=True)
    p.feed(part.get_content())
    p.close()
    return list(found)


Opener = Callable[[urllib.request.Request], Any]


class GmailMailbox:
    def __init__(self, env: Optional[dict[str, str]] = None, opener: Optional[Opener] = None,
                 timeout_s: float = 30.0):
        env = os.environ if env is None else env
        missing = [k for k in ENV_KEYS if not (env.get(k) or "").strip()]
        if missing:
            raise MailboxError(f"Gmail mailbox not configured: set {', '.join(missing)}")
        self._creds = {k: env[k].strip() for k in ENV_KEYS}
        self._raw_dir = Path(env["LEADS_EMAIL_RAW_DIR"]) if env.get("LEADS_EMAIL_RAW_DIR") else None
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=timeout_s))
        self._token: Optional[str] = None

    def _call(self, req: urllib.request.Request) -> dict:
        try:
            with self._open(req) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Only status + endpoint: error bodies can echo request details.
            raise MailboxError(f"Gmail API HTTP {exc.code} on {req.full_url.split('?')[0]}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise MailboxError(f"Gmail API unreachable: {type(exc).__name__}") from None
        except ValueError:
            raise MailboxError(f"Gmail API returned non-JSON from {req.full_url.split('?')[0]}") from None

    def _access_token(self) -> str:
        if self._token is None:
            data = urllib.parse.urlencode({
                "client_id": self._creds["LEADS_GMAIL_CLIENT_ID"],
                "client_secret": self._creds["LEADS_GMAIL_CLIENT_SECRET"],
                "refresh_token": self._creds["LEADS_GMAIL_REFRESH_TOKEN"],
                "grant_type": "refresh_token"}).encode()
            body = self._call(urllib.request.Request(TOKEN_URL, data=data, method="POST"))
            token = body.get("access_token")
            if not token:
                raise MailboxError("Gmail token refresh returned no access token")
            self._token = token
        return self._token

    def _get(self, path: str, params: dict[str, Any]) -> dict:
        url = f"{GMAIL_API}/{path}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self._access_token()}"})
        return self._call(req)

    def fetch(self, query: str, max_messages: int = 200) -> list[MailMessage]:
        """Messages matching a Gmail search query, oldest first."""
        ids: list[str] = []
        page: Optional[str] = None
        while len(ids) < max_messages:
            params: dict[str, Any] = {"q": query, "maxResults": min(100, max_messages - len(ids))}
            if page:
                params["pageToken"] = page
            body = self._get("messages", params)
            ids += [m["id"] for m in body.get("messages", []) if isinstance(m, dict) and m.get("id")]
            page = body.get("nextPageToken")
            if not page:
                break
        out: list[MailMessage] = []
        for mid in ids:
            body = self._get(f"messages/{urllib.parse.quote(mid)}", {"format": "raw"})
            try:
                raw = base64.urlsafe_b64decode(body["raw"] + "=" * (-len(body["raw"]) % 4))
            except (KeyError, ValueError, TypeError):
                raise MailboxError(f"Gmail message {mid} had no raw content") from None
            received = None
            if str(body.get("internalDate", "")).isdigit():
                received = datetime.fromtimestamp(int(body["internalDate"]) / 1000, timezone.utc)
            msg = MailMessage.from_bytes(raw, provider_id=mid, received_at=received)
            if self._raw_dir is not None:
                self._raw_dir.mkdir(parents=True, exist_ok=True)
                (self._raw_dir / f"{msg.raw_sha256}.eml").write_bytes(raw)
            out.append(msg)
        out.sort(key=lambda m: m.received_at or datetime.min.replace(tzinfo=timezone.utc))
        return out
