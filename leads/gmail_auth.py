"""One-time Gmail OAuth authorization for the bid mailbox (gmail.readonly only).

Implements Google's OAuth 2.0 flow for installed (Desktop) apps with a
loopback redirect (http://127.0.0.1:<random port>/), PKCE (S256) and a
random `state`, as documented at
https://developers.google.com/identity/protocols/oauth2/native-app

    python -m leads.gmail_auth authorize --client-secrets ~/Downloads/client_secret_....json \
        --expect-email vistabids@gmail.com
    python -m leads.gmail_auth check
    python -m leads.gmail_auth exec -- python -m leads.worker run --dry-run --source planetbids-email
    python -m leads.gmail_auth revoke

Credentials are written to ~/.config/vista-bid-leads/gmail_oauth.json (mode
0600, directory 0700), outside every Git working tree. `exec` passes them to
one child process as the LEADS_GMAIL_* variables leads/mailbox.py reads; they
are never printed. Nothing here prints or logs the client secret, the
authorization code, access tokens or refresh tokens.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import json
import os
import secrets
import stat
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
PROFILE_URL = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
LABELS_URL = "https://gmail.googleapis.com/gmail/v1/users/me/labels"
DEFAULT_STORE = Path("~/.config/vista-bid-leads/gmail_oauth.json").expanduser()
ENV_MAP = {"LEADS_GMAIL_CLIENT_ID": "client_id", "LEADS_GMAIL_CLIENT_SECRET": "client_secret",
           "LEADS_GMAIL_REFRESH_TOKEN": "refresh_token"}

Opener = Callable[[urllib.request.Request], Any]


class AuthError(RuntimeError):
    """Messages carry error codes and field names only, never secret values."""


def _default_open(req):
    return urllib.request.urlopen(req, timeout=30)


def _json_call(opener: Opener, req: urllib.request.Request) -> dict:
    try:
        with opener(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        code = ""
        try:
            code = json.loads(exc.read().decode("utf-8")).get("error", "")
        except Exception:
            pass
        if isinstance(code, dict):          # Gmail API style {"error": {"status": ...}}
            code = code.get("status", "")
        raise AuthError(f"HTTP {exc.code} from {req.full_url.split('?')[0]}"
                        + (f" ({code})" if isinstance(code, str) and code else "")) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AuthError(f"cannot reach {req.full_url.split('?')[0]}: {type(exc).__name__}") from None


# -- client secrets -------------------------------------------------------------

def load_client(path: Path) -> dict[str, str]:
    """Read the Desktop-app client JSON downloaded from Google Cloud."""
    try:
        data = json.loads(Path(path).expanduser().read_text())
    except (OSError, ValueError) as exc:
        raise AuthError(f"cannot read client secrets file: {type(exc).__name__}") from None
    if "installed" not in data:
        kind = next(iter(data), "unknown")
        raise AuthError(f"client type is {kind!r}; create an OAuth client of type 'Desktop app'")
    c = data["installed"]
    missing = [k for k in ("client_id", "client_secret") if not c.get(k)]
    if missing:
        raise AuthError(f"client secrets file is missing {missing}")
    return {"client_id": c["client_id"], "client_secret": c["client_secret"]}


# -- PKCE / URL / callback --------------------------------------------------------

def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]           # 43-128 chars, unreserved set
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def auth_url(client_id: str, redirect_uri: str, challenge: str, state: str,
             login_hint: str = "") -> str:
    params = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code",
              "scope": SCOPE, "code_challenge": challenge, "code_challenge_method": "S256",
              "state": state, "access_type": "offline", "prompt": "consent"}
    if login_hint:
        params["login_hint"] = login_hint
    return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"


def parse_callback(path: str, expected_state: str) -> Optional[str]:
    """The authorization code from the redirect, None for unrelated requests
    (e.g. /favicon.ico). Raises on a denied or forged response."""
    url = urllib.parse.urlsplit(path)
    if url.path != "/":
        return None
    q = dict(urllib.parse.parse_qsl(url.query))
    if not q:
        return None
    if not secrets.compare_digest(q.get("state", ""), expected_state):
        raise AuthError("state mismatch: ignoring a response that this run did not request")
    if "error" in q:
        raise AuthError(f"authorization not granted: {q['error']}")
    if not q.get("code"):
        raise AuthError("redirect carried no authorization code")
    return q["code"]


def wait_for_code(expected_state: str, open_browser: Callable[[str], Any],
                  make_url: Callable[[str], str], timeout_s: float = 300.0) -> tuple[str, str]:
    """Serve one loopback redirect on 127.0.0.1 (random free port). Returns
    (code, redirect_uri). The code is never printed."""
    result: dict[str, Any] = {}
    done = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            try:
                code = parse_callback(self.path, expected_state)
            except AuthError as exc:
                result["error"] = exc
                self._reply(400, "Authorization failed. You can close this tab and check the terminal.")
                done.set()
                return
            if code is None:
                self._reply(404, "Not found")
                return
            result["code"] = code
            self._reply(200, "Authorization received. You can close this tab and return to the terminal.")
            done.set()

        def _reply(self, status, text):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # keep the code out of stderr access logs
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}/"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = make_url(redirect_uri)
        print("Opening Google's consent page in your browser. If it does not open, paste this URL:")
        print(url)          # contains client_id, PKCE challenge and state only (no secrets)
        open_browser(url)
        if not done.wait(timeout_s):
            raise AuthError(f"no authorization response within {int(timeout_s)}s")
    finally:
        server.shutdown()
        server.server_close()
    if "error" in result:
        raise result["error"]
    return result["code"], redirect_uri


# -- token endpoint -----------------------------------------------------------------

def _post_form(opener: Opener, url: str, fields: dict[str, str]) -> dict:
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    return _json_call(opener, req)


def _require_readonly(token: dict) -> None:
    granted = set((token.get("scope") or "").split())
    if granted != {SCOPE}:
        extra = sorted(granted - {SCOPE})
        raise AuthError("token scope is not exactly gmail.readonly"
                        + (f" (also granted: {extra})" if extra else " (readonly not granted)"))


def exchange_code(opener: Opener, client: dict, code: str, verifier: str, redirect_uri: str) -> dict:
    token = _post_form(opener, TOKEN_URL, {
        "code": code, "client_id": client["client_id"], "client_secret": client["client_secret"],
        "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": verifier})
    _require_readonly(token)
    if not token.get("refresh_token"):
        raise AuthError("Google returned no refresh token; remove the app's access at "
                        "https://myaccount.google.com/permissions and authorize again")
    return token


def refresh(opener: Opener, creds: dict) -> dict:
    token = _post_form(opener, TOKEN_URL, {
        "client_id": creds["client_id"], "client_secret": creds["client_secret"],
        "refresh_token": creds["refresh_token"], "grant_type": "refresh_token"})
    if not token.get("access_token"):
        raise AuthError("token refresh returned no access token")
    _require_readonly(token)
    return token


def _gmail_get(opener: Opener, url: str, access_token: str) -> dict:
    return _json_call(opener, urllib.request.Request(
        url, headers={"Authorization": f"Bearer {access_token}"}))


# -- local storage ------------------------------------------------------------------

def _inside_unignored_git_tree(path: Path) -> bool:
    try:
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    if top.returncode != 0:
        return False
    ignored = subprocess.run(["git", "-C", str(path.parent), "check-ignore", "-q", str(path)],
                             capture_output=True, timeout=10)
    return ignored.returncode != 0


def save_credentials(path: Path, creds: dict, git_guard: Callable[[Path], bool] = _inside_unignored_git_tree) -> None:
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    if git_guard(path):
        raise AuthError(f"refusing to write credentials inside a Git working tree where {path.name} "
                        "is not ignored; use the default location")
    os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(creds, fh, indent=2)
    os.chmod(path, 0o600)


def load_credentials(path: Path) -> dict:
    path = Path(path).expanduser()
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        raise AuthError(f"no saved credentials at {path}; run `authorize` first") from None
    if mode & 0o077:
        raise AuthError(f"{path} is readable by other users (mode {oct(mode)}); run: chmod 600 {path}")
    creds = json.loads(path.read_text())
    missing = [k for k in ENV_MAP.values() if not creds.get(k)]
    if missing:
        raise AuthError(f"saved credentials are missing {missing}; run `authorize` again")
    return creds


def child_env(creds: dict, base: Optional[dict] = None) -> dict:
    env = dict(os.environ if base is None else base)
    env.update({var: creds[key] for var, key in ENV_MAP.items()})
    return env


# -- commands -----------------------------------------------------------------------

def cmd_authorize(args, opener: Opener = _default_open, open_browser=webbrowser.open) -> int:
    client = load_client(args.client_secrets)
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(24)
    code, redirect_uri = wait_for_code(
        state, open_browser, lambda r: auth_url(client["client_id"], r, challenge, state, args.expect_email),
        timeout_s=args.timeout)
    token = exchange_code(opener, client, code, verifier, redirect_uri)
    email = _gmail_get(opener, PROFILE_URL, token["access_token"]).get("emailAddress", "")
    if args.expect_email and email.lower() != args.expect_email.lower():
        raise AuthError(f"authorized account is {email!r}, expected {args.expect_email!r}; nothing saved")
    save_credentials(args.store, {
        "client_id": client["client_id"], "client_secret": client["client_secret"],
        "refresh_token": token["refresh_token"], "scope": SCOPE, "email": email,
        "authorized_at": datetime.now(timezone.utc).isoformat()})
    print(f"Authorized {email} for read-only Gmail access. Credentials saved to {args.store} (mode 600).")
    print("Note: while the Google Cloud app is in Testing, this authorization expires after about 7 days.")
    return 0


def cmd_check(args, opener: Opener = _default_open) -> int:
    creds = load_credentials(args.store)
    token = refresh(opener, creds)
    prof = _gmail_get(opener, PROFILE_URL, token["access_token"])
    labels = _gmail_get(opener, LABELS_URL, token["access_token"]).get("labels", [])
    names = {lab.get("name") for lab in labels if isinstance(lab, dict)}
    print(f"OK: {prof.get('emailAddress')} reachable; granted scope is exactly gmail.readonly.")
    print(f"Mailbox totals: {prof.get('messagesTotal')} messages, {prof.get('threadsTotal')} threads.")
    print(f"Label 'bid-leads': {'present' if 'bid-leads' in names else 'NOT FOUND (create it and a filter)'}")
    print("No messages were read, changed or marked.")
    return 0


def cmd_exec(args) -> int:
    if not args.command:
        raise AuthError("give a command after --, e.g. exec -- python -m leads.worker run --dry-run ...")
    creds = load_credentials(args.store)
    return subprocess.call(args.command, env=child_env(creds))


def cmd_revoke(args, opener: Opener = _default_open) -> int:
    creds = load_credentials(args.store)
    _post_form(opener, REVOKE_URL, {"token": creds["refresh_token"]})
    print(f"Revoked the saved authorization for {creds.get('email') or 'the bid mailbox'}. "
          f"Delete {args.store} if you no longer need it.")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="leads.gmail_auth")
    ap.add_argument("--store", type=Path, default=DEFAULT_STORE,
                    help=f"credentials file (default {DEFAULT_STORE})")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("authorize", help="one-time browser consent (gmail.readonly)")
    a.add_argument("--client-secrets", type=Path, required=True,
                   help="Desktop-app client JSON downloaded from Google Cloud")
    a.add_argument("--expect-email", default="", help="refuse to save if another account is chosen")
    a.add_argument("--timeout", type=float, default=300.0)
    sub.add_parser("check", help="read-only access test: profile and labels only")
    e = sub.add_parser("exec", help="run a command with LEADS_GMAIL_* set (values never printed)")
    e.add_argument("command", nargs=argparse.REMAINDER)
    sub.add_parser("revoke", help="revoke the saved authorization at Google")
    args = ap.parse_args(argv)
    if args.cmd == "exec" and args.command[:1] == ["--"]:
        args.command = args.command[1:]
    try:
        return {"authorize": cmd_authorize, "check": cmd_check, "exec": cmd_exec,
                "revoke": cmd_revoke}[args.cmd](args)
    except AuthError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
