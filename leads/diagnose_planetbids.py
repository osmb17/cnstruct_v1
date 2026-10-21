"""TEMPORARY opt-in diagnostics for the PlanetBids search page (not used by
the scheduled run). Loads the public search page in clean browser contexts
and records what happens, so we can tell an init failure, a browser or
user-agent problem, a network block or a matching bug apart from evidence.

    python -m leads.diagnose_planetbids --source sb-county [--headed]

Variants (each a fresh, cookie-less context, run one after another):
  production   headless, custom user agent from config.toml (what fetch() does)
  default-ua   headless, Playwright's own Chromium user agent
  headed       visible Chromium window, default UA (only with --headed)

Writes leads_discovery/diagnostics/<UTC stamp>/ (gitignored): summary.json,
SUMMARY.txt and one screenshot per variant. Never saved: cookies, storage,
request/response headers, request bodies, response bodies, or query values
other than the listing/bid parameters below. Console text is truncated and
scrubbed of token-like strings, emails and phone numbers.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from leads import config as cfg
from leads.adapters.planetbids import API_HOST, endpoint, search_url

# What the real portal page requested on 2026-10-20 (captured in a desktop
# browser; see research/leads_discovery/2026-10-20_sbcounty_43874). The
# listing is "bids"; the others are page set-up calls that precede it.
EXPECTED_ENDPOINTS = ("oauth/refresh", "agencies/{portal}", "bid-types", "departments",
                      "categories", "bids")
SAFE_QUERY_KEYS = {"cid", "page", "per_page", "bid_id", "stage_id", "agency_id", "feature"}
WAIT_S = 30.0

_TOKENISH = re.compile(r"(bearer\s+\S+|eyJ[\w-]{10,}\.[\w-]+\.[\w-]+|[A-Za-z0-9+/_-]{32,}={0,2})", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"\b\d{3}[-. )]+\d{3}[-. ]\d{4}\b")


def safe_url(url: str) -> str:
    """scheme://host/path plus only whitelisted query parameters."""
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k in SAFE_QUERY_KEYS]
    return f"{p.scheme}://{p.netloc}{p.path}" + (f"?{urlencode(q)}" if q else "")


def scrub(text: Any, limit: int = 300) -> str:
    s = str(text or "")
    s = _TOKENISH.sub("[redacted]", s)
    s = _EMAIL.sub("[email]", s)
    s = _PHONE.sub("[phone]", s)
    return s[:limit]


def api_name(url: str, portal_id: str) -> str:
    """'agencies/43874' -> 'agencies/{portal}', 'bid-details/1' -> 'bid-details'."""
    p = urlsplit(url)
    if p.netloc != API_HOST or not p.path.startswith("/papi/"):
        return ""
    path = p.path[len("/papi/"):].strip("/")
    if path == f"agencies/{portal_id}":
        return "agencies/{portal}"
    kind = endpoint(url)[0]
    return kind or path


def hint(runs: dict[str, dict]) -> list[str]:
    """Automatic first reading of the evidence. Hints, not conclusions."""
    out: list[str] = []
    for name, r in runs.items():
        doc = r.get("document_status")
        api_req = [x for x in r["xhr_fetch"] if x["api"]]
        api_ok = [x for x in api_req if isinstance(x["status"], int)]
        api_failed = [f for f in r["failed_requests"] if f["api"]]
        listing = [x for x in api_req if x["api"] == "bids"]
        if r.get("error"):
            out.append(f"{name}: run error: {r['error']}")
        if doc != 200:
            out.append(f"{name}: page initialization failure: document status {doc}")
        if api_failed:
            reasons = sorted({f["failure"] for f in api_failed})
            out.append(f"{name}: API requests failed at network level {reasons} "
                       "-> network restriction / blocking (proxy, firewall, DNS, TLS, CORS)")
        refused = sorted({x["status"] for x in api_ok if x["status"] >= 400})
        if refused:
            out.append(f"{name}: API answered with HTTP {refused} -> server-side refusal")
        if not api_req and not api_failed:
            js = r["page_errors"] + [c for c in r["console"] if c["type"] == "error"]
            out.append(f"{name}: the page made no API requests"
                       + (f"; {len(js)} JS error(s) -> page initialization failure" if js else
                          " and logged no JS errors -> app did not start (compare variants)"))
        if any(x["status"] == 200 for x in listing):
            rows = r.get("bid_rows")
            out.append(f"{name}: listing request returned 200 ({rows} rows visible)")
    ok = {n for n, r in runs.items()
          if any(x["api"] == "bids" and x["status"] == 200 for x in r["xhr_fetch"])}
    if "production" in runs and "production" not in ok and "default-ua" in ok:
        out.append("COMPARISON: works with the default user agent, fails with ours "
                   "-> custom user agent")
    if ok and "production" not in ok and ok <= {"headed"}:
        out.append("COMPARISON: only the headed browser works -> headless detection / "
                   "browser compatibility")
    if "production" in ok:
        out.append("COMPARISON: production settings load the listing here -> look at "
                   "fetch() timing/matching, not access")
    if not ok:
        out.append("COMPARISON: no variant loaded the listing")
    return out


def run_variant(pw, name: str, url: str, portal_id: str, user_agent: str | None,
                headless: bool, out: Path) -> dict:
    r: dict[str, Any] = {"variant": name, "headless": headless,
                         "custom_user_agent": user_agent is not None,
                         "console": [], "page_errors": [], "failed_requests": [],
                         "xhr_fetch": [], "http_errors": []}
    pending: dict[Any, dict] = {}
    browser = pw.chromium.launch(headless=headless)
    try:
        ctx = browser.new_context(user_agent=user_agent) if user_agent else browser.new_context()
        page = ctx.new_page()
        page.on("console", lambda m: r["console"].append(
            {"type": m.type, "text": scrub(m.text)}) if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: r["page_errors"].append(scrub(e)))

        def on_request(req):
            if req.resource_type in ("fetch", "xhr"):
                item = {"method": req.method, "url": safe_url(req.url),
                        "api": api_name(req.url, portal_id), "status": None,
                        "t_ms": round((time.monotonic() - t0) * 1000)}
                pending[req] = item
                r["xhr_fetch"].append(item)

        def on_response(resp):
            item = pending.get(resp.request)
            if item is not None:
                item["status"] = resp.status
                item["content_type"] = (resp.headers.get("content-type") or "")[:60]
            elif resp.status >= 400:
                r["http_errors"].append({"url": safe_url(resp.url), "status": resp.status,
                                         "type": resp.request.resource_type})

        def on_failed(req):
            r["failed_requests"].append({
                "url": safe_url(req.url), "type": req.resource_type,
                "api": api_name(req.url, portal_id), "failure": scrub(req.failure, 120)})
            if req in pending:
                pending[req]["status"] = f"failed: {scrub(req.failure, 120)}"

        page.on("request", on_request)
        page.on("response", on_response)
        page.on("requestfailed", on_failed)
        t0 = time.monotonic()
        resp = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        r["document_status"] = resp.status if resp else None
        r["final_url"] = safe_url(page.url)
        deadline = time.monotonic() + WAIT_S
        while time.monotonic() < deadline:
            if any(x["api"] == "bids" and x["status"] is not None for x in r["xhr_fetch"]):
                page.wait_for_timeout(2000)   # let rows render
                break
            page.wait_for_timeout(250)
        r["waited_s"] = round(time.monotonic() - t0, 1)
        r["title"] = scrub(page.title(), 120)
        r["browser"] = {k: scrub(v, 200) for k, v in page.evaluate("""() => ({
            userAgent: navigator.userAgent, webdriver: String(navigator.webdriver),
            emberApp: String(!!document.querySelector('.ember-application')),
            bodyChars: String(document.body ? document.body.innerText.length : 0)})""").items()}
        r["bid_rows"] = page.evaluate("() => document.querySelectorAll('tbody tr').length")
        r["text_sample"] = scrub(page.evaluate(
            "() => document.body ? document.body.innerText.slice(0, 600) : ''"), 600)
        shot = out / f"{name}.png"
        page.screenshot(path=str(shot))
        r["screenshot"] = shot.name
    except Exception as exc:
        r["error"] = scrub(f"{type(exc).__name__}: {exc}", 300)
    finally:
        browser.close()
    seen = {x["api"] for x in r["xhr_fetch"] if x["api"]}
    r["expected_endpoints_seen"] = {e: e in seen for e in EXPECTED_ENDPOINTS}
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="leads.diagnose_planetbids")
    ap.add_argument("--source", required=True)
    ap.add_argument("--headed", action="store_true", help="also try a visible browser window")
    ap.add_argument("--out", type=Path, default=Path("leads_discovery/diagnostics"))
    args = ap.parse_args(argv)

    conf = cfg.get()
    source = next((s for s in conf.sources if s.key == args.source), None)
    if source is None or source.platform != "planetbids":
        raise SystemExit(f"unknown PlanetBids source {args.source!r}")
    out = args.out / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    url = search_url(source)

    from importlib.metadata import version
    from playwright.sync_api import sync_playwright
    variants = [("production", conf.user_agent, True), ("default-ua", None, True)]
    if args.headed:
        variants.append(("headed", None, False))
    runs: dict[str, dict] = {}
    with sync_playwright() as pw:
        for i, (name, ua, headless) in enumerate(variants):
            if i:
                time.sleep(conf.request_delay_s)
            print(f"[{name}] loading {url} ...", flush=True)
            runs[name] = run_variant(pw, name, url, str(source.portal_id), ua, headless, out)

    report = {"source": source.key, "url": url,
              "captured_at": datetime.now(timezone.utc).isoformat(),
              "playwright": version("playwright"),
              "python": sys.version.split()[0],
              "hints": hint(runs), "runs": runs}
    (out / "summary.json").write_text(json.dumps(report, indent=2))
    lines = [f"PlanetBids diagnostics {report['captured_at']}  {url}", ""]
    lines += ["Hints (automatic, verify against runs below):"] + [f"  - {h}" for h in report["hints"]]
    for name, r in runs.items():
        lines += ["", f"== {name}  document={r.get('document_status')}  title={r.get('title')!r}  "
                      f"rows={r.get('bid_rows')}  waited={r.get('waited_s')}s",
                  f"   expected endpoints: {r['expected_endpoints_seen']}",
                  f"   xhr/fetch ({len(r['xhr_fetch'])}):"]
        lines += [f"     {x['t_ms']:>6}ms {x['status']!s:>6} {x['method']} {x['url']}"
                  for x in r["xhr_fetch"][:60]]
        lines += [f"   failed requests ({len(r['failed_requests'])}):"]
        lines += [f"     {f['type']} {f['url']} -> {f['failure']}" for f in r["failed_requests"][:40]]
        lines += [f"   http errors: {r['http_errors'][:20]}",
                  f"   page errors: {r['page_errors'][:10]}",
                  f"   console errors: {[c['text'] for c in r['console'] if c['type'] == 'error'][:10]}",
                  f"   browser: {r.get('browser')}",
                  f"   run error: {r.get('error')}"]
    (out / "SUMMARY.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved to {out}/ (summary.json, SUMMARY.txt, screenshots)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
