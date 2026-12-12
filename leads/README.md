# Vista Bids (`leads/`)

Discovery of public construction opportunities that may need reinforcing steel,
for Vista Steel's estimator. It runs as its own scheduled job, never inside the
API process, so a broken portal can never affect detailing. The API
(`api/bids.py`) only reads what this package writes, and the dashboard lives in
`desktop/src/bids/`.

```
config.toml / config.py   agencies, territory, radius, keywords (no secrets)
adapters/                 one adapter per PLATFORM: fetch -> parse -> normalize
schema.py                 the shared Bid record, identity and change detection
store.py                  upsert by (agency, bid_number) + change events
geo.py                    ZIP lookup, distance, where a lead is
links.py                  links back to the original agency posting
rebar_score.py            deterministic rebar relevance (no LLM)
priority.py               "does this deserve Dane's attention now?"
dashboard.py              read model for the Bid Leads tab
alerts.py / worker.py     scraper health + the scheduled entry point
data/                     vendored reference data (see data/README.md)
```

## The three rules this package is built on

**Nothing is invented.** No coordinate, deadline, quantity or URL is
manufactured to fill a gap. A lead whose location no source published has no
location and no distance; a lead with no usable link says it has none. Every
derived value carries the evidence it came from, and the UI prints it.

**Over-include, never over-reject.** Missing a culvert job costs Vista a bid;
carrying an irrelevant listing costs the estimator ten seconds. Ambiguous
scopes land in the `unknown` tier and stay visible. Only plainly
non-construction work (janitorial, IT, office supplies, insurance) is
`excluded`, and even then structural evidence or a published rebar quantity
overrides the exclusion.

**Deterministic before expensive.** Relevance is regex and published
quantities — no model call, no API key, no per-listing cost. An LLM pass would
sit *after* this as a tie-breaker on `unknown`, not instead of it.

## Original posting links (`links.py`)

Each lead exposes `links.official` (what to click), `links.sources` (one entry
per source that reported a URL, deduplicated) and `links.documents`. Only
absolute `http(s)` URLs survive; relative paths, `javascript:` and blanks are
dropped rather than rendered as a dead anchor. `kind` says what the link leads
to, so a Caltrans look-ahead row is labelled "source list (no per-project
page)" instead of implying a project page that does not exist. When nothing
usable exists, `official` is `null` and `official_missing_reason` explains why.

Storage keeps whatever the source published, verbatim; usability is decided in
the read model. That way a portal fixing its own broken link needs no backfill.

## ZIP and radius search (`geo.py`)

`GET /api/bids/opportunities?zip=93101&radius_miles=60` filters by great-circle
distance from that ZIP's centroid. ZIPs resolve against a vendored California
dataset (`data/ca_zip_centroids.csv`, GeoNames via the `zipcodes` package,
CC BY 4.0); an unknown ZIP is a 422, never a silent fallback.

A lead's location comes from the strongest evidence available:

| basis | meaning | shown as |
|---|---|---|
| `listing_place` | a California city named in the listing itself | the project's locality |
| `agency_place` | the agency's own city (config `agency_place`) | "(agency location)" — not the job site |
| *none* | nothing usable published | "Location not published", no distance |

Three guards keep a lead out of the wrong town: a name used as a street
("Hollister Avenue in Goleta"), as a county ("Santa Barbara County") or as part
of a longer proper noun ("Alamo Pintado Bridge") is not treated as a locality.
A county is never converted to a point — Santa Barbara County alone spans over
100 miles, so a centroid would imply precision the source never gave.

**A radius never hides a lead by pretending it is far away.** Leads with no
location are kept unless the caller passes `include_unknown_location=false`,
and the count is shown in the UI either way.

### Known limitations

- Distances are to a city or ZIP centroid, so treat them as "roughly how far",
  not drive time. Within a large city the error is a few miles.
- A Title-Case heading whose city name is followed by another capitalised word
  ("Goleta Beach Park Culvert") is left unlocated by the compound-name guard.
  That is the intended direction of error: unknown beats wrong.
- Caltrans leads carry a county, not a place, so most are unlocated and are
  filtered by county instead. Postmile-to-coordinate conversion would need the
  Caltrans linear-reference dataset, which is not vendored here.
- The dataset is California only. A ZIP outside the state returns 422.

## Tests

`leads/tests` runs in CI with the backend suite. `test_store_pg.py` additionally
exercises real Postgres and is skipped unless `LEADS_TEST_DATABASE_URL` points
at a throwaway database (it drops and recreates the bid tables):

```
python -m pytest leads/tests -q
LEADS_TEST_DATABASE_URL=postgresql://... python -m pytest leads/tests/test_store_pg.py -q
```

Adapter parsing is tested offline against real captured responses under
`leads/tests/fixtures/`; no test reaches the network.
