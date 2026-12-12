# Vendored reference data (Vista Bids)

## `ca_zip_centroids.csv`

California ZIP codes with a centroid coordinate, city and county. 2,655 rows,
columns `zip,lat,lon,city,county`. Used by `leads/geo.py` for ZIP→point lookup
and for matching a place named in a listing; nothing else in the repo reads it.

**Provenance.** Extracted 2026-11-03 from the `zipcodes` PyPI distribution
(v3.0.1, MIT), which assembles its dataset from:

- **GeoNames** `download.geonames.org/export/zip/US.zip` — the GPS
  coordinates, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
  (© GeoNames, attribution required and given here).
- **unitedstateszipcodes.org** — city, county, ZIP type.
- **USPS ZIP Locale Detail** (public domain) — the active-delivery ZIP list.

Only `state == "CA"` rows that carry coordinates were kept, plus a bounding-box
sanity check (lat 32.0–42.1, lon −125.0–−114.0, which is California). Latitude
and longitude are rounded to 4 decimal places (~10 m) — far finer than the
accuracy of a ZIP centroid itself. No coordinate in this file was computed,
estimated or hand-entered here.

**What a row means.** The point is the centroid of the ZIP area, not a street
address and not a job site. Distances derived from it are approximate by
construction, which is why `leads/geo.py` labels every resolved location with
its basis and precision instead of presenting a distance as exact.

**Refreshing.** `pip download --no-deps zipcodes`, then re-run the extraction
(see the commit that added this file) and diff. The upstream dataset is rebuilt
monthly; ZIP centroids move rarely and by metres, so there is no need to track
it closely. Re-check before relying on a brand-new ZIP code.
