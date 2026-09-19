# Classic saved-job diagram trace — 2026-09-19

Baseline: `8626793`. This is a local measured trace, **not a reproduction of the
reported ~30 seconds on Fly**. Do not equate these numbers to production latency.

## Method

Actual Classic App in Chrome headless, Vite development preview (React StrictMode),
one local FastAPI worker, macOS / Python 3.9, localhost networking. Separate Chrome
profile and temporary SQLite job store; no production account/job data. Same saved
fixtures before/after, navigation from the initial G2 screen, same 350 ms debounce.
After that screen settled, cleared server response and dot caches; also cleared
the new pixel cache for the after run. Module imports and font cache were warm.
Timed actual saved-job button click to `.diagram-img` load (not GPU paint). Browser
Resource Timing captures the HTTP waterfall; `perf_counter` wrappers capture the
backend stages. Each browser result below is one paired run, not a p95 estimate.

Fixtures:
- G3: `G Inlet`, type G3, H=5.25 ft, T=9.5 in; four views.
- Junction: span=6 ft, length=6 ft, HB=5.25 ft; six views.

[Machine-readable measurements](classic-load-2026-09-19.json) contain the timing
breakdown. Nested backend spans overlap and must not be added together.

| Milliseconds | G3 before | G3 after | Junction before | Junction after |
|---|---:|---:|---:|---:|
| Job click → image load | 4198.8 | 3665.8 | 2216.0 | 2160.0 |
| Before diagram request (restore/schema/debounce) | 395.7 | 383.6 | 388.3 | 380.3 |
| Diagram HTTP request | 3746.4 | 3242.2 | 1783.4 | 1733.1 |
| Gallery render, within request | 3515.3 | 3064.9 | 1625.7 | 1562.5 |
| Static base decoding/cropping, within render | 1020.1 | 528.8 | 233.7 | 91.9 |
| Dot analysis, within render | 1595.6 | 1626.7 | 180.0 | 186.8 |
| Tag layout, after gallery | 208.8 | 157.6 | 114.0 | 124.3 |
| Response end → image load | 56.7 | 40.0 | 44.3 | 46.6 |

Engine math was 0.47/0.55 ms before, 0.57/0.87 ms after. The full generate route
was 77–137 ms including existing evidence/serialization work, completed in
parallel before the diagram request. No calculation or evidence code changed.

## Findings

- One `/api/generate` and one `/api/diagram` per saved-job open in both fixtures.
  Engine generation on restore is real but did not block the diagram path.
  Four tiny assistant-status requests occurred under development StrictMode;
  they were not duplicate gallery renders. No stale-response retry occurred.
- Gallery views render sequentially under the existing Matplotlib lock. The
  first G3 view was ready after 139 ms, but the gallery response waited for all
  views (3515 ms). The frontend awaits that response and JSON before displaying.
- G3 decoded/cropped three unchanged source sheets twice each, for 1020 ms.
  The overlay and its existing mark-analysis routines independently loaded the
  same image. After caching, each second access costs about 0.07 ms. There is no
  change to dot analysis, snapping, mark coordinates, or drawing pixels.
- Both frontend and API already cache complete galleries. Fresh-process direct
  API cache hits measured about 0.06 ms; cold render cost is not every reopen.
  Caches are per worker/tab. Different inputs or worker routing can miss them.
- Actual compressed gallery bodies: G3 466,115 bytes / 659,664 JSON bytes;
  Junction 1,185,804 / 1,606,433. Local response-body completion adds only a few
  milliseconds; WAN transfer was not measured. Legacy `image`/`iso` duplicate
  images already in `views`; that contract is unchanged.
- Backend import with existing Matplotlib cache: 0.53 s. A separate subprocess
  with a fresh MPLCONFIGDIR took **13.80 s**, emitting macOS Fontconfig warnings
  about unwritable font-cache directories under the sandbox. This establishes
  a local cold-start sensitivity, **not** a Fly cold-start measurement. Fly is
  configured not to auto-stop machines. No startup/deploy change was inferred
  from this platform-specific observation.

## Isolated fix and preservation

Cache up to four decoded/cropped RGB source arrays per worker, keyed by absolute
path, inset, source mtime and size. At the existing 2200-pixel maximum, arrays
consume at most 55.4 MiB per worker. Arrays are read-only; editing an asset changes
its key. Missing assets are not permanently cached. No schema, response contract,
calculation, drawing geometry, mark algorithm, PRO or review code changed.

Cold G3 browser improvement: 533 ms / 12.7%. Junction: 56 ms / 2.5% (small enough
that individual-run noise matters). Independent direct-route runs: G3 3.533 →
3.077 s; Junction 1.680 → 1.559 s. Entire canonical JSON payloads were identical:
all PNG bytes, hotspots, zones, tag layouts, order and legacy fields.

SHA-256 payload comparisons (before == after):
- G3: `d7c8a5a2d6dd39cf0e920cd9c521fb873c3832e46109367bdd9820d1d7c6cafd`
- Junction: `a3f2bfb9db6ec896fc295bbecff476a6eae4c9161dd22019b43852d2112dbddd`

## Focused validation and repeatable backend benchmark

43 focused tests passed, 1 skipped (`pypdf` missing): base cache, G/G2 dimension
regressions and existing shop-drawing tests. Cache tests cover reuse, identical
pixels, immutability, asset replacement, crop options, missing files and eviction.

Run from the repo root, in a fresh process:

```sh
MPLCONFIGDIR=/tmp/cnstruct-mpl .venv/bin/python tools/benchmark_diagram_load.py
MPLCONFIGDIR=/tmp/cnstruct-mpl .venv/bin/python tools/benchmark_diagram_load.py --template 'Junction Structure' --inputs '{"span_ft":"6","length_ft":"6","hb_ft":"5.25"}'
```

This microbenchmark measures import, route, serialization, cache hit and nested
render stages; it does not substitute for the browser trace or measure WAN/auth/DB.

## Next measurement

The remaining local G3 cost is first-use dot analysis (~1.63 s) and serial gallery
rendering. Do not change approved mark algorithms on this evidence alone.
A hosted trace with the real slow job is still needed to separate Fly CPU/lock
queueing, worker cold starts, auth/database, and WAN transfer. Progressive first-view
delivery is a separate API/client design task, not part of this isolated fix.
