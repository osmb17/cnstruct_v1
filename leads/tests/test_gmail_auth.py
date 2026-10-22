"""leads.gmail_auth with mocked Google endpoints. All values are fakes."""
import base64
import hashlib
import io
import json
import os
import stat
import urllib.error
import urllib.parse
import urllib.request
from types import SimpleNamespace

import pytest

from leads import gmail_auth as ga

SECRETS = ("csecret-XYZ", "AUTHCODE-123", "AT-access-1", "RT-refresh-1")
CLIENT = {"installed": {"client_id": "cid.apps.googleusercontent.com", "client_secret": "csecret-XYZ",
                        "redirect_uris": ["http://localhost"]}}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeGoogle:
    """Token + Gmail endpoints. Records requests for assertions."""
    def __init__(self, scope=ga.SCOPE, refresh_token="RT-refresh-1", email="vistabids@gmail.com"):
        self.scope, self.refresh_token, self.email, self.requests = scope, refresh_token, email, []

    def __call__(self, req):
        self.requests.append(req)
        url = req.full_url
        if url == ga.TOKEN_URL:
            form = dict(urllib.parse.parse_qsl(req.data.decode()))
            body = {"access_token": "AT-access-1", "expires_in": 3599, "scope": self.scope,
                    "token_type": "Bearer"}
            if form["grant_type"] == "authorization_code" and self.refresh_token:
                body["refresh_token"] = self.refresh_token
            return _Resp(json.dumps(body).encode())
        if url == ga.REVOKE_URL:
            return _Resp(b"{}")
        assert req.headers["Authorization"] == "Bearer AT-access-1"
        if url == ga.PROFILE_URL:
            return _Resp(json.dumps({"emailAddress": self.email, "messagesTotal": 12,
                                     "threadsTotal": 9}).encode())
        if url == ga.LABELS_URL:
            return _Resp(json.dumps({"labels": [{"name": "INBOX"}, {"name": "bid-leads"}]}).encode())
        raise AssertionError(url)


def _no_secrets(*texts):
    blob = "\n".join(texts)
    for s in SECRETS:
        assert s not in blob, s


@pytest.fixture
def client_file(tmp_path):
    p = tmp_path / "client_secret_test.json"
    p.write_text(json.dumps(CLIENT))
    return p


def _browser_that_consents(code="AUTHCODE-123", tamper_state=False, error=None):
    """Stands in for the user's browser: follows the consent URL straight to the
    loopback redirect, as Google would after the user clicks Allow."""
    seen = {}

    def open_browser(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        seen.update(q)
        state = "forged" if tamper_state else q["state"]
        params = {"state": state, **({"error": error} if error else {"code": code})}
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            direct.open(f"{q['redirect_uri']}?{urllib.parse.urlencode(params)}", timeout=10).read()
        except urllib.error.HTTPError:
            pass
    return open_browser, seen


def _args(tmp_path, client_file, **kw):
    return SimpleNamespace(client_secrets=client_file, expect_email="vistabids@gmail.com",
                           timeout=10, store=tmp_path / "cfg" / "gmail_oauth.json", **kw)


# -- pieces ------------------------------------------------------------------------

def test_pkce_s256():
    v, c = ga.pkce_pair()
    assert 43 <= len(v) <= 128
    assert c == base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip("=")


def test_auth_url_requests_only_gmail_readonly_with_pkce_and_loopback():
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(
        ga.auth_url("cid", "http://127.0.0.1:5000/", "CH", "ST", "vistabids@gmail.com")).query))
    assert q["scope"] == "https://www.googleapis.com/auth/gmail.readonly"
    assert (q["code_challenge"], q["code_challenge_method"], q["state"]) == ("CH", "S256", "ST")
    assert q["redirect_uri"] == "http://127.0.0.1:5000/" and q["response_type"] == "code"
    assert q["access_type"] == "offline" and "client_secret" not in q


def test_client_file_must_be_desktop_type(tmp_path):
    web = tmp_path / "web.json"
    web.write_text(json.dumps({"web": CLIENT["installed"]}))
    with pytest.raises(ga.AuthError, match="Desktop app"):
        ga.load_client(web)


@pytest.mark.parametrize("path,raises", [
    ("/?state=forged&code=x", "state mismatch"),
    ("/?state=S&error=access_denied", "not granted: access_denied"),
    ("/?state=S", "no authorization code"),
])
def test_callback_rejects_forged_denied_or_empty(path, raises):
    with pytest.raises(ga.AuthError, match=raises):
        ga.parse_callback(path, "S")


def test_callback_ignores_unrelated_requests():
    assert ga.parse_callback("/favicon.ico", "S") is None
    assert ga.parse_callback("/", "S") is None
    assert ga.parse_callback("/?state=S&code=C", "S") == "C"


def test_exchange_sends_verifier_and_requires_readonly():
    g = FakeGoogle()
    tok = ga.exchange_code(g, CLIENT["installed"], "AUTHCODE-123", "VERIFIER", "http://127.0.0.1:1/")
    form = dict(urllib.parse.parse_qsl(g.requests[0].data.decode()))
    assert form["code_verifier"] == "VERIFIER" and form["grant_type"] == "authorization_code"
    assert tok["refresh_token"] == "RT-refresh-1"
    wide = FakeGoogle(scope=f"{ga.SCOPE} https://www.googleapis.com/auth/gmail.modify")
    with pytest.raises(ga.AuthError, match="not exactly gmail.readonly"):
        ga.exchange_code(wide, CLIENT["installed"], "c", "v", "r")
    with pytest.raises(ga.AuthError, match="no refresh token"):
        ga.exchange_code(FakeGoogle(refresh_token=None), CLIENT["installed"], "c", "v", "r")


def test_token_errors_show_code_not_secrets():
    def opener(req):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad", {}, io.BytesIO(
            b'{"error":"invalid_grant","error_description":"Token has been expired or revoked."}'))
    with pytest.raises(ga.AuthError) as exc:
        ga.refresh(opener, {"client_id": "cid", "client_secret": "csecret-XYZ",
                            "refresh_token": "RT-refresh-1"})
    assert "invalid_grant" in str(exc.value)
    _no_secrets(str(exc.value))


# -- storage --------------------------------------------------------------------

def test_saved_file_is_private(tmp_path):
    p = tmp_path / "d" / "gmail_oauth.json"
    ga.save_credentials(p, {"client_id": "a", "client_secret": "b", "refresh_token": "c"},
                        git_guard=lambda _: False)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert stat.S_IMODE(p.parent.stat().st_mode) == 0o700


def test_refuses_to_write_into_unignored_git_tree(tmp_path):
    with pytest.raises(ga.AuthError, match="Git working tree"):
        ga.save_credentials(tmp_path / "gmail_oauth.json", {}, git_guard=lambda _: True)


def test_gitignore_covers_credential_files():
    import subprocess
    for name in ("client_secret_123.apps.googleusercontent.com.json", "gmail_oauth.json"):
        r = subprocess.run(["git", "check-ignore", "-q", name], capture_output=True)
        assert r.returncode == 0, name


def test_load_refuses_group_readable_file(tmp_path):
    p = tmp_path / "gmail_oauth.json"
    p.write_text(json.dumps({"client_id": "a", "client_secret": "b", "refresh_token": "c"}))
    os.chmod(p, 0o644)
    with pytest.raises(ga.AuthError, match="chmod 600"):
        ga.load_credentials(p)


def test_child_env_maps_to_mailbox_variables():
    from leads.mailbox import ENV_KEYS
    env = ga.child_env({"client_id": "a", "client_secret": "b", "refresh_token": "c"}, base={})
    assert set(env) == set(ENV_KEYS)
    assert (env["LEADS_GMAIL_CLIENT_ID"], env["LEADS_GMAIL_CLIENT_SECRET"],
            env["LEADS_GMAIL_REFRESH_TOKEN"]) == ("a", "b", "c")


# -- full commands ----------------------------------------------------------------

def test_authorize_end_to_end_via_loopback(tmp_path, client_file, capsys, monkeypatch):
    monkeypatch.setattr(ga, "_inside_unignored_git_tree", lambda p: False)
    g = FakeGoogle()
    browser, seen = _browser_that_consents()
    assert ga.cmd_authorize(_args(tmp_path, client_file), opener=g, open_browser=browser) == 0
    saved = json.loads((tmp_path / "cfg" / "gmail_oauth.json").read_text())
    assert saved["refresh_token"] == "RT-refresh-1" and saved["email"] == "vistabids@gmail.com"
    assert seen["redirect_uri"].startswith("http://127.0.0.1:") and seen["login_hint"] == "vistabids@gmail.com"
    out = capsys.readouterr()
    _no_secrets(out.out, out.err)


def test_authorize_wrong_account_saves_nothing(tmp_path, client_file, capsys, monkeypatch):
    monkeypatch.setattr(ga, "_inside_unignored_git_tree", lambda p: False)
    browser, _ = _browser_that_consents()
    with pytest.raises(ga.AuthError, match="expected 'vistabids@gmail.com'"):
        ga.cmd_authorize(_args(tmp_path, client_file), opener=FakeGoogle(email="someone@example.com"),
                         open_browser=browser)
    assert not (tmp_path / "cfg" / "gmail_oauth.json").exists()


@pytest.mark.parametrize("kw,match", [({"tamper_state": True}, "state mismatch"),
                                      ({"error": "access_denied"}, "access_denied")])
def test_authorize_forged_or_denied_redirect_fails(tmp_path, client_file, kw, match):
    browser, _ = _browser_that_consents(**kw)
    with pytest.raises(ga.AuthError, match=match):
        ga.cmd_authorize(_args(tmp_path, client_file), opener=FakeGoogle(), open_browser=browser)


def test_check_and_revoke_print_no_secrets(tmp_path, capsys):
    store = tmp_path / "gmail_oauth.json"
    ga.save_credentials(store, {"client_id": "cid", "client_secret": "csecret-XYZ",
                                "refresh_token": "RT-refresh-1", "email": "vistabids@gmail.com"},
                        git_guard=lambda _: False)
    g = FakeGoogle()
    args = SimpleNamespace(store=store)
    assert ga.cmd_check(args, opener=g) == 0
    assert ga.cmd_revoke(args, opener=g) == 0
    out = capsys.readouterr()
    assert "vistabids@gmail.com" in out.out and "present" in out.out
    _no_secrets(out.out, out.err)
    methods = [(r.get_method(), r.full_url) for r in g.requests]
    assert all(m == "GET" for m, u in methods if "gmail.googleapis.com" in u)   # read-only calls


def test_exec_passes_env_to_child_only(tmp_path, monkeypatch, capsys):
    store = tmp_path / "gmail_oauth.json"
    ga.save_credentials(store, {"client_id": "cid", "client_secret": "csecret-XYZ",
                                "refresh_token": "RT-refresh-1"}, git_guard=lambda _: False)
    calls = {}
    monkeypatch.setattr(ga.subprocess, "call", lambda cmd, env: calls.update(cmd=cmd, env=env) or 0)
    assert ga.main(["--store", str(store), "exec", "--", "python", "-c", "pass"]) == 0
    assert calls["cmd"] == ["python", "-c", "pass"]
    assert calls["env"]["LEADS_GMAIL_REFRESH_TOKEN"] == "RT-refresh-1"
    assert "LEADS_GMAIL_REFRESH_TOKEN" not in os.environ
    out = capsys.readouterr()
    _no_secrets(out.out, out.err)
