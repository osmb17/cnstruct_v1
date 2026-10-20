"""Bid Leads: daily public-bid scraper for concrete/rebar work.

Runs as its own scheduled job (.github/workflows/bid-leads.yml), never inside
the API process, so a broken portal can never affect detailing. It writes the
shared bid_leads tables in the Cnstruct Postgres database (schema lives in
api/db.py TABLES, like every other server table); the API only reads them.

Phases: 1 = PlanetBids scrape (this package), 2 = relevance scoring,
3 = digest email + Bid Leads tab, 4 = more sources.
"""
