"""Discovery report: Caltrans sources -> territory filter -> reconcile -> rank.

    python -m leads.discovery --live                       # fetch both Caltrans sources (Mac)
    python -m leads.discovery --lookahead-csv F --ccop-html G   # from saved captures

Read-only: writes nothing to the database, only a JSON report under
leads_discovery/discovery/ (gitignored) and a table on stdout. Reconciliation
uses the same identity and source priority as the store, so what this shows
is what the scheduled worker would keep.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path

from leads import config as cfg
from leads.adapters.base import RawResponse
from leads.adapters.caltrans import (CCOP_URL, LOOKAHEAD_CSV, CaltransCcopAdapter,
                                     CaltransLookaheadAdapter)
from leads.rebar_score import rank
from leads.store import SOURCE_PRIORITY


def reconcile(bids) -> list[dict]:
    """One entry per (agency, bid_number); shared fields from the
    highest-priority platform, facts kept per source."""
    leads: dict[tuple, dict] = {}
    for b in bids:
        platform = b.raw.get("platform", "")
        e = leads.setdefault(b.key, {"key": b.key, "sources": {}, "primary": None})
        e["sources"][platform] = {"source_url": b.source_url, "detail_url": b.detail_url,
                                  "facts": b.raw.get("facts", {}), "title": b.title, "status": b.status}
        if e["primary"] is None or SOURCE_PRIORITY.get(platform, 0) >= SOURCE_PRIORITY.get(e["primary"].raw["platform"], 0):
            e["primary"] = b
    out = []
    for e in leads.values():
        p = e["primary"]
        facts = {k: v["facts"] for k, v in e["sources"].items()}
        r = rank(p.title, p.description or next((s["title"] for s in e["sources"].values()), ""), facts)
        county = next((", ".join(f.get("counties", [])) for f in facts.values() if f.get("counties")), "")
        out.append({
            "project_id": f"{p.agency}:{p.bid_number}", "title": p.title, "county": county,
            "cross_county": any(f.get("cross_county") for f in facts.values()),
            "status": p.status, "detail_url": p.detail_url,
            "source_urls": sorted({s["source_url"] for s in e["sources"].values()}),
            "sources": sorted(e["sources"]),
            "bid_open_date": next((f["bid_open_date"] for f in facts.values() if f.get("bid_open_date")), None),
            "expected_advertise_date": next((f["expected_advertise_date"] for f in facts.values()
                                             if f.get("expected_advertise_date")), None),
            "contract_number": next((f["contract_number"] for f in facts.values() if f.get("contract_number")), None),
            "route": next((f["route"] for f in facts.values() if f.get("route")), None),
            "rebar_lb_published": r.rebar_lb, "structural_concrete_cy_published": r.structural_concrete_cy,
            "ranking": asdict(r), "facts": facts,
        })
    tier_order = {"confirmed": 0, "likely": 1, "unknown": 2, "low": 3, "excluded": 4}
    out.sort(key=lambda x: (tier_order[x["ranking"]["tier"]], -x["ranking"]["points"]))
    return out


def collect(conf, live: bool, lookahead_csv: Path | None, ccop_html: Path | None):
    bids = []
    now = datetime.now(timezone.utc)
    for adapter_cls, key, path, url, ctype in (
            (CaltransLookaheadAdapter, "caltrans-lookahead", lookahead_csv, LOOKAHEAD_CSV, "text/csv"),
            (CaltransCcopAdapter, "caltrans-ccop", ccop_html, CCOP_URL, "text/html")):
        source = next(s for s in conf.sources if s.key == key)
        adapter = adapter_cls(conf)
        if live:
            bids += adapter.collect(source)
        elif path:
            resp = RawResponse(url, 200, now, ctype, Path(path).read_text())
            bids += [adapter.normalize(source, rec, resp) for rec in adapter.parse(source, resp)]
    return bids


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="leads.discovery")
    ap.add_argument("--live", action="store_true", help="fetch the Caltrans sources now")
    ap.add_argument("--lookahead-csv", type=Path)
    ap.add_argument("--ccop-html", type=Path)
    ap.add_argument("--out", type=Path, default=Path("leads_discovery/discovery"))
    args = ap.parse_args(argv)
    if not (args.live or args.lookahead_csv or args.ccop_html):
        ap.error("give --live or saved captures")
    conf = cfg.get()
    leads = reconcile(collect(conf, args.live, args.lookahead_csv, args.ccop_html))
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"discovery-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(),
                                "territory": conf.territory_counties, "leads": leads}, indent=1, default=str))
    for x in leads:
        when = (f"bids {x['bid_open_date']}" if x["bid_open_date"] else
                f"adv~{x['expected_advertise_date']}" if x["expected_advertise_date"] else "-")
        rebar = f"{x['rebar_lb_published']:,} lb" if x["rebar_lb_published"] else "-"
        print(f"{x['ranking']['tier']:9} {x['ranking']['points']:3}  {x['project_id']:18} {x['county'][:16]:16} "
              f"{when:17} rebar {rebar:>11}  {x['title'][:60]}")
    counts = {t: sum(1 for x in leads if x["ranking"]["tier"] == t) for t in ("confirmed", "likely", "unknown", "low", "excluded")}
    print(f"\n{len(leads)} leads in territory {counts}  ->  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
