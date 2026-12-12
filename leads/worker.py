"""Entry point for the scheduled Bid Leads job.

    python -m leads.worker run [--dry-run] [--include-unverified] [--source KEY]
    python -m leads.worker discover --source KEY [--out DIR]

Each source runs in its own transaction: a failure is logged, rolled back and
alerted, and the remaining sources still run. The process exits non-zero when
any alert fires, so the scheduled job shows red and GitHub emails the owner.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from leads import alerts
from leads import config as cfg
from leads.adapters import ADAPTERS

log = logging.getLogger("cnstruct.leads")


def _select(conf: cfg.Config, include_unverified: bool, only: str | None,
            keys: set[str] | None = None) -> list[cfg.Source]:
    sources = conf.enabled_sources(include_unverified or bool(only))
    if keys is not None:                       # the caller already chose what can run here
        sources = [s for s in sources if s.key in keys]
    if only:
        sources = [s for s in sources if s.key == only]
        if not sources:
            raise SystemExit(f"unknown source {only!r}")
    return sources


def run(dry_run: bool, include_unverified: bool, only: str | None = None,
        keys: set[str] | None = None) -> int:
    conf = cfg.get()
    conn = None
    if not dry_run:
        from leads import store
        dsn = os.environ.get("DATABASE_URL", "").strip()
        if not dsn:
            log.error("DATABASE_URL is not set")
            return 2
        store.ensure_schema()
        conn = store.connect(dsn)

    fired: list[alerts.Alert] = []
    sources = _select(conf, include_unverified, only, keys)
    if not sources:
        log.warning("no enabled sources (all unverified?)")
    for i, source in enumerate(sources):
        if i:
            time.sleep(conf.request_delay_s)
        adapter = ADAPTERS[source.platform](conf)
        if hasattr(adapter, "bind_ledger") and conn is not None:
            from leads import store
            adapter.bind_ledger(store.MessageLedger(conn))
        result = alerts.SourceRun(source.key)
        counts: dict[str, int] = {}
        try:
            bids = adapter.collect(source)
            result.count = len(bids)
            result.warnings = list(getattr(adapter, "warnings", []))
            for bid in bids:
                if conn is None:
                    print(f"{bid.agency}\t{bid.bid_number}\t{bid.due_at or bid.due_text}\t{bid.title}")
                    continue
                from leads import store
                plan = store.save(conn, bid, source.key)
                counts[plan.action] = counts.get(plan.action, 0) + 1
            if conn is not None:
                conn.commit()
            log.info("%s: %d listings %s", source.key, result.count, counts)
        except Exception as exc:
            result.error = f"{type(exc).__name__}: {exc}"
            log.exception("%s: scrape failed", source.key)
            if conn is not None:
                conn.rollback()

        previous = None
        if conn is not None:
            from leads import store
            previous = store.last_good_count(conn, source.key) if adapter.count_alerts else None
            store.record_run(conn, source.key, result.count, result.error, counts)
        fired += alerts.check(result, previous, conf.max_drop_fraction)

    if conn is not None:
        conn.close()
    _report(fired)
    return 1 if fired else 0


def _report(fired: list[alerts.Alert]) -> None:
    lines = [f"- **{a.source_key}** {a.kind}: {a.message}" for a in fired]
    for line in lines:
        log.error("ALERT %s", line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write("## Bid Leads alerts\n\n" + ("\n".join(lines) or "None") + "\n")


def discover(source_key: str, out: Path) -> int:
    """Save every JSON response the source's public search page loads, as-is,
    for building/verifying the adapter mapping. Writes nothing to the DB."""
    conf = cfg.get()
    (source,) = _select(conf, True, source_key)
    adapter = ADAPTERS[source.platform](conf)
    out.mkdir(parents=True, exist_ok=True)
    responses = adapter.fetch(source)
    for i, r in enumerate(responses):
        p = out / f"{source.key}-{i:03d}.json"
        p.write_text(json.dumps({
            "url": r.url, "status": r.status, "fetched_at": r.fetched_at.isoformat(),
            "content_type": r.content_type, "body": r.body,
        }, indent=2))
    log.info("%s: saved %d responses to %s", source.key, len(responses), out)
    return 0 if responses else 1


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(prog="leads.worker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--dry-run", action="store_true", help="print bids, write nothing")
    r.add_argument("--include-unverified", action="store_true")
    r.add_argument("--source", help="run one source key only")
    d = sub.add_parser("discover")
    d.add_argument("--source", required=True)
    d.add_argument("--out", type=Path, default=Path("leads_discovery"))
    args = ap.parse_args(argv)

    if args.cmd == "run":
        return run(args.dry_run, args.include_unverified, args.source)
    return discover(args.source, args.out)


if __name__ == "__main__":
    sys.exit(main())
