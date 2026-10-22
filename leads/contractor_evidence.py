"""Record a verified, public contractor role on a lead (manual entry).

    python -m leads.contractor_evidence add --lead caltrans:05-1K680 \
        --company "GRANITE CONSTRUCTION COMPANY" --role plan_holder \
        --evidence-url "https://cdotprod.service-now.com/cc?id=cc_advertisement_details&ad_id=05-1K6804&active=true" \
        --observed 2026-10-12 --note "Listed under Plan Holders (date downloaded)"
    python -m leads.contractor_evidence list --lead caltrans:05-1K680

Plan-holder lists live on JavaScript-rendered Caltrans pages that are not
collected automatically, so a person who saw the public listing records it
here. Company name, role, evidence URL and date only: no contact names,
emails or phone numbers. Existing-customer / watchlist flags come from
config.toml [contractors]. Needs DATABASE_URL.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

from leads import config as cfg
from leads.contractors import ROLES, classify


def _lead_id(cur, key: str) -> int:
    agency, _, number = key.partition(":")
    from leads.schema import normalize_bid_number
    cur.execute("SELECT id FROM bid_leads WHERE agency = %s AND bid_number = %s",
                (agency, normalize_bid_number(number)))
    row = cur.fetchone()
    if row is None:
        raise SystemExit(f"no lead {key!r}; run the leads worker first")
    return row[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="leads.contractor_evidence")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--lead", required=True, help="agency:bid_number, e.g. caltrans:05-1K680")
    a.add_argument("--company", required=True)
    a.add_argument("--role", required=True, choices=ROLES)
    a.add_argument("--evidence-url", required=True)
    a.add_argument("--observed", type=date.fromisoformat, help="date shown on the public listing")
    a.add_argument("--note", default="")
    lst = sub.add_parser("list")
    lst.add_argument("--lead", required=True)
    args = ap.parse_args(argv)

    from leads import store
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        raise SystemExit("DATABASE_URL is not set")
    conn = store.connect(dsn)
    try:
        with conn.cursor() as cur:
            lead_id = _lead_id(cur, args.lead)
            if args.cmd == "list":
                cur.execute("SELECT c.name, lc.role, lc.observed_at, lc.evidence_url FROM bid_lead_contractors lc "
                            "JOIN bid_contractors c ON c.id = lc.contractor_id WHERE lc.lead_id = %s", (lead_id,))
                for row in cur.fetchall():
                    print("\t".join(str(x) for x in row))
                return 0
        conf = cfg.get()
        flags = classify(args.company, conf.vista_customers, conf.contractor_watchlist)
        cid = store.upsert_contractor(conn, args.company, **flags)
        store.link_contractor(conn, lead_id, cid, args.role, args.evidence_url, args.note,
                              args.observed, source_key="manual")
        conn.commit()
        print(f"recorded {args.company} as {args.role} on {args.lead}"
              + (" (existing customer)" if flags["is_customer"] else ""))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
