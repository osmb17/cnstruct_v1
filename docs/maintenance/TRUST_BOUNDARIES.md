# Backend trust-boundary maintenance — 2026-09-14

Focused follow-up to the completed [roadmap](../ROADMAP.md). This is not a new
repo-wide audit. No engineering formula, drawing placement, SVG geometry,
correction bank or companion source was modified. No commit/deploy was made.

## Reproducible backend environment

The old `.venv` runs Python 3.9.6 and lacked `psycopg2-binary`, `ezdxf` and
`pypdf`. The first two were already declared in production requirements;
`pypdf` was only an optional test import. There was no complete test manifest
or dependency group. Production Docker uses Python 3.12; the companion uses
Python 3.11. The old environment was not overwritten while Claude was working.

Added `requirements-test.txt` (full server requirements + pytest/httpx/pypdf)
and `requirements-test.lock` (resolved constraints, including transitives).
The locally validated environment is `/tmp/cnstruct-backend-venv`, Python 3.11.
`pip check` and an offline constrained resolution check pass. Network package
installation required sandbox approval; no packages were removed from old envs.

From the repository root, reproduce in a dedicated environment:

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt -c requirements-test.lock
.venv/bin/python -m pip check
.venv/bin/python -c 'import psycopg2, ezdxf, pypdf, httpx'
.venv/bin/python -m pytest vistadetail/tests experiments/draft/tests -q -ra
```

Use a different virtualenv path if `.venv` is in concurrent use. The lock is a
tested Python 3.11/macOS resolution, not proof every platform works. The new
reusable GitHub workflow checks Python 3.11 and production Python 3.12 on Linux,
including dependency preflight, and is required before the Fly deploy job.
Hosted CI was not run or deployed here. Production dependency ranges were not
changed; the constraints apply to regression installation, not Docker runtime.

Before software fixes, the complete environment passed **1,601 tests, 36 skips,
0 failures, 4 warnings** (1,637 collected). This includes concurrent drawing
tests added since the earlier audit. All six old missing-dependency failures
and the three DXF/PDF import skips disappeared. Remaining skips are 7 recorded
gold discrepancies and 29 inapplicable template sweep parameters, not missing
packages. Warnings are FastAPI startup and Starlette TestClient deprecations.
Final results are recorded below.

## Final validation

| Scope | Collected | Passed | Failed/errors | Skipped | Warnings |
|---|---:|---:|---:|---:|---:|
| Classic/API + SVG + explicit parity suite | 1708 | 1672 | 0 | 36 | 4 |
| Companion PRO + its vendored engine | 1350 | 1340 | 0 | 10 | 6 |
| Combined backend scopes (includes duplicated engine coverage) | 3058 | 3012 | 0 | 46 | 10 |

Classic command: `python -m pytest vistadetail/tests experiments/draft/tests tools/tests -q -ra`.
Companion command: `.venv/bin/python -m pytest tests vistadetail/tests -q -ra`.
The 10 companion skips deliberately exclude non-vendored app/3D tests. Its
warnings include SWIG deprecations and a pandas future warning. No remaining
missing-environment failure or true software test failure occurred. Live hosted
DB/auth/model/fabrication paths and hosted CI were not exercised. Frontend tests
were not rerun because no frontend code was changed by this pass; the old 300
passes are not added to these backend totals.

Added **71 test cases**: 43 engine-boundary, 14 explicit-export/API and 14 parity.
The final suite is 71 cases larger than the dependency-complete baseline. The
parity tests were rerun after adding concurrent-file-change detection: 14 passed.
Existing gold/sweep skips were not weakened or removed. Whitespace diff checks,
changed-document link checks, YAML workflow structure and locked dependency
resolution were also checked. Runtime formulas remain unchanged by this pass.

Temporary raw logs/XML are under `/tmp/cnstruct-*`; exact parity evidence is
retained in this repository. SHA-256 checks of pre-existing companion modified
and untracked files found no changes. Existing drawing files were not written by
this pass; `web/diagram_gen.py` changed concurrently, as did new straight-mark
work in the shared calculator and its tests.

## Gold override: complete path and minimal fix

Normal path:

```text
API _build_params (defaults/unit conversion)
→ template.parse_and_validate (required fields, casts, bounds, string choices)
→ registered rules (including family-specific validate rules)
→ BarRow dataclasses → drop nonpositive-count rows → merge
→ structure multiplier → marks/references → bend-column/stock review flags
→ optional learned adjustments / AI notes → API serialization or export writers
```

This is not comprehensive engineering certification: `BarRow` is a dataclass
without automatic scalar/shape validation; bend checks only flag populated
columns incompatible with known types, not missing required geometry; stock
checks flag rather than block. Numeric template validation is not a universal
finite-value check. Optional learned adjustments still occur after gates.

Previous gold path:

```text
template name → slug CSV → permissive parser → BarRow → early return → writers
```

It skipped even template parsing, all rules, merge/count/mark processing and
bend/stock checks. Bad qty/length could become zero, fractional qty was truncated,
blank marks dropped whole rows, trailing length junk could parse, and an unreadable
file silently fell back to calculated output. Empty files returned empty lists.
Existing review text could hide the only visible GOLD OVERRIDE indication.

Focused regressions reproduced these before implementation: the initial engine
boundary run had **33 failed / 4 passed**. A bend-gate fixture was subsequently
corrected from A (permitted for type 11) to G (forbidden by the existing chart);
no chart or engineering rule was changed to satisfy it.

Implemented contract:

- Parse/validate template inputs before considering a manual CSV.
- Missing file still means normal rules. An existing malformed/unreadable/empty
  override raises `ValueError` (API generation/export responds 422); it cannot
  silently substitute another schedule or emit the good subset of a bad file.
- Require the existing supported bar-size vocabulary (#3–#11), finite positive
  whole quantities, finite positive lengths, and finite nonnegative supplied
  legs. Numeric inches and legacy feet/inches formats consume the entire value.
  Invalid control characters in marks/shape/type identifiers are rejected.
- Preserve blank straight marks, custom/legacy shape/type strings, manual marks,
  count and row order; do not run inference, merge, re-number or scale a manual
  schedule. Unknown geometry remains unverified, not silently repaired.
- Apply existing bend-column and stock-length review gates to loaded rows.
  These remain review signals, not new engineering rules or release approval.
- Preserve all eleven leg fields, exact numeric inches, `rule_mark`, notes,
  references and review text on save/load. Retain original source rule in review
  text. Every load adds filename and SHA-256 of the exact CSV bytes to the review
  flag and reasoning log, with an explicit unverified input/revision notice.
  Invalid saves are validated before touching an existing schedule.

The fingerprint identifies content, **not an authenticated reviewer**. CSV
exports retain this review provenance (regression tested); writers such as
fabrication XML do not necessarily carry every review field. A sidecar/release
record is still needed. The loader accepts legacy geometry rather than pretending
to know every required bend dimension. It does not establish positive fit,
shape/type consistency, approved size extensions, or a fabrication release.

Association is still template-wide: the slug is not a job/input/version key and
can collide for names that slugify identically. Existing CSVs have no unambiguous
per-unit vs whole-job quantity scope. Rebinding them to a changed geometry/count
or inventing a reviewer would be unsafe. **ENGINEERING AMBIGUITY / contract
decision:** per-unit vs total-job override semantics must be explicit before
scaling or migration. No guessed scaling was implemented.

## Explicit rows and PRO: source → transformation → validation → export

Classes: **A** schedule transcription; **B** verified engineering input;
**C** deterministic calculation; **D** model-generated calculation;
**E** legacy compatibility; **F** unsafe/unclear bypass. A model reading a
printed schedule can legitimately be A; the model performing reinforcement
arithmetic is D. Confidence or `fixed_qty` alone cannot establish B or C.

| Path and source | Transformation / validation | Output / classification / remaining gate |
|---|---|---|
| PRO PDF schedule → `schedule_table_extractor.py`, `bar_takeoff.py` | Normalize source rows, reconcile/dedup with schedule recovery/evidence; populate `BarRecord`, review/conflict fields | A when values are actually stated. Preserve it. Export requires row-level source and review binding, not a blanket ban on extraction. |
| PRO callouts → `prompts_bar_takeoff*.py` | Prompts request standee grid counts, multiplication, cut lengths and MIN/VERIFY estimates; `bar_takeoff`/`rebar_calculator` accept or recalculate values | D mixed with A/C. `fixed_qty` is used for both printed and inferred counts; downstream writers cannot infer authority from it. |
| PRO typed extraction → `param_extract`, `param_solver_bridge`, dispatcher | Normalize dimensions/units, retain conflicts; solve or refuse supported schemas. Vault v2 preserves evidence. Human confirmation is not universally required before solve | Potential B → C, but successful normalization/model confidence does not prove B. Gate at approved normalized-input revision before detailing. |
| PRO `parametric_plans` registry | Direct solvers `caltrans_headwall`, `caltrans_d89b_headwall`, `caltrans_g2_inlet`, `caltrans_cage`, plus `vista_engine_adapter` | C, but not necessarily the current Classic engine. Missing modules are caught; dispatcher retains Vision callouts when no result/solver exception. F if retained rows are treated as solved. |
| PRO `vista_engine_adapter._bar_row_to_callout` | Converts engine qty/size/marks; maps cut length into `dim_b`, carries A/C/G, shape mapping falls back to straight; omits D/E/F/J/K/O/R and actual B leg | C → lossy compatibility E/F. Sets confidence 1.0; this is solver output, not human confirmation. Separate adapter round-trip contract needed. |
| PRO `rebar_calculator.py` → `export.export_bar_takeoff` | Size/qty and evidence normalization, quantity/cut-length post-processing, `BarRecord` → CSV with source/QC columns | A/C/D coexist. `barlist.csv`, review dashboards, HTML outputs are estimation artifacts, not release certification. |
| PRO UI `CnstructPro.rowToShopBar` → `downloadBarsExport` | Rounds qty, chooses CutLengthFinal/CutLength, carries only A/B/C/G; maps Location to notes and one detail ref; source evidence/reviewer/version omitted | A/C/D → `POST /api/export_bars/{format}` → CSV/PDF/XML/XLSX. F: server cannot authenticate origin or approval. “GOLD” is only a UI title suffix. |
| Classic explicit-row API `_bars_from_payload` | Required qty, nonempty size, parsed length; now finite length/legs and malformed-dimension rejection | Valid transcription remains A; client claims alone remain F. No deterministic engine or release envelope required. Unknown size/shape/bend completeness is not fully checked here. |
| Classic `_export_rows` supplied `GenerateRequest.bars` | `bar_row_from_dict` casts raw inches/qty, trusts client `source_rule`, `review_flag`; `_build_params` is not full template validation | E/F → `/api/export/csv`, `/pdf`, `/xml`, `/xml-asa`, `/xlsx`, and engine cut-plan route using these rows. Separate unchecked edited-row path; not fixed by `_bars_from_payload`. |
| PRO `PATCH /api/v1/jobs/{job_id}/rows/{row_idx}` | Arbitrary field/new_value compatibility override, not the newer review field whitelist | E/F: raw override can alter derived fields. XLSX/PDF apply overrides without re-running engineering validation. Preserve corrections; unify validation instead of deleting. |
| PRO `POST .../rows/{row_idx}/review` | Whitelists source fields, rejects direct derived-field edits, deterministic `derived_recalc`, stores review/correction events | A/B/C depending on evidence; stronger path, but bank writes can fail separately and review must bind to export revision. |
| PRO `POST .../accept` | Clears NeedsReview via override; default permits bulk acceptance | E/F: not equivalent to source-backed approval. Must not authorize fabrication by flag absence. |
| PRO `GET .../export/xlsx`, `/export/pdf`, `/download/{name}` | Load stored CSV and apply overrides for formatted exports; raw artifact downloads serve saved files | A/C/D/E output with no durable release check. Raw downloads can differ from corrected formatted exports. Gate all release-bearing routes, not only Classic bridge. |
| PRO CLI `run`, local `webapp`, scripts and `stitch` | Pipeline exports and merges saved output outside app API | E plus A/C/D content. Keep research/estimating artifacts distinguishable from release artifacts; an HTTP-only gate is insufficient. |
| Tag OCR / `/api/cut-plan/read-tag` | Tesseract/model transcribes tag mark/size/qty/length; tag inputs feed deterministic cutting optimizer | A → C optimization, not structural detailing. `/api/cut-plan/tags` and `/api/export/cutplan-tags` need verified tag inputs if used as release artifacts. |

The 3D DXF/IFC/GLB export path calls `_generate_bars` and checks placed geometry;
it does not accept the same edited-row shortcut. No diagram code was changed.

Small explicit-export fix: regressions first demonstrated **10 failures / 1
pass**, including NaN/infinity, zero-denominator fractions, malformed legs and
partial-list acceptance. Now invalid supplied dimensions produce a marked
400 response before writers; optional blank legs remain absent, explicit zero
legs remain zero, and a valid transcribed schedule exports without an engine
call. No new shape inference or PRO rewrite was made. The shared feet/inches
parser still has permissive legacy forms; this is not a complete strict parser
or finite-value fix for every route.

Future release gate: require an immutable artifact/input revision and explicit
origin (transcribed schedule / deterministic run / human correction / model
estimate), source evidence, authenticated reviewer, rule/schema/engine version,
input/output hashes and scope/count. Corrections invalidate approval; raw
model estimates cannot masquerade as deterministic runs. Bind approval to actual
values, not a client-supplied `approved` flag. Preserve original predictions and
correction history; bank reconciliation remains NEXT.

## Engine parity map (no merge or re-vendoring)

RebarGenerator `vistadetail/engine` is called by Classic API/tests and experiments.
VistaProgram `vistadetail/engine` is imported by its adapter/tests; other PRO
families use direct solvers rather than this copy. Latest committed engine
history found: Classic `0f7c276` (2026-09-13), companion `1035d79` (2026-07-11).
Dates indicate chronology, not correctness. Companion vendored engine had no
local modifications; its surrounding pipeline has extensive pre-existing work.

Initial file comparison: 17 identical Python files, 39 divergent, 17 Classic-only,
14 PRO-only. The gold-loader fix makes one previously identical file divergent.
The full per-file lists and hashes, per-template inputs/defaults/rule sequences,
schemas and results are in [the machine-readable evidence](engine-parity-2026-09-14.json).

Classic registry: 28 entries. PRO copy: 31 entries. Classic has consolidated G
selection, GO/GDO/GT/OS/OL/GOL and rectangular cage families absent from the
companion registry. Companion retains equipment/seatwall/header/sound-wall,
spread-footing, switchboard, dual-slab/fuel families and the old custom retaining
wall. Do not map the latter to Caltrans RW Type 1. Known rename aliases and G
variant seeds are mapped explicitly in the harness; no name guessing is used.

Both BarRow schemas have eleven leg slots; Classic adds `rule_mark`. Schema,
unit parsing, bend charts, count scaling and numerous family rules differ.
The PRO adapter narrows this schema again to A/B/C/G callouts. Classic's centralized
structure multiplier is missing from older families in the companion; inlet
families there can multiply only part of their rows.

`tools/engine_parity.py` launches isolated subprocesses for each checkout,
disables AI/store/manual CSVs, sends the identical input dictionary, and records
validated/defaulted inputs and ignored keys. It checks engine hashes before and
after, refusing a snapshot if concurrent engine edits occurred. Inputs are
synthetic defaults/count probes, **not independently verified gold examples**.
Non-destructive tests include comparator sensitivity to marks/qty/size/shape/
length/E/F/R, rejected-input distinction, live import isolation and the known
two-box discrepancy. These characterization tests do not endorse either result.

Reproduce (both checkouts required; not part of single-checkout hosted CI):

```sh
python tools/engine_parity.py --pro ../VistaProgram --pro-python ../VistaProgram/.venv/bin/python
python -m pytest tools/tests/test_engine_parity.py -q
```

Measured 37 probes: **29 ENGINE PARITY DISAGREEMENT**, **8 input-contract
disagreements**. Eight successful cases match geometry/counts when marks are
excluded; mark-only differences still matter to fabrication identity. None is
silently normalized away. Selected results (full inputs and rows in JSON):

| Structure / input | Classic | PRO copy | Governing evidence |
|---|---|---|---|
| Box Culvert: span 8 ft, height 6 ft, length 20 ft, earth cover 10 ft, count 2 | 776 bars | 388 bars; ignores `num_structures` | D80 family; no matching independent gold adjudicated here |
| Junction: span 5 ft, length 6 ft, Hb 5.5 ft, defaults in JSON | 241 bars / 20 rows | 205 / 16 | D91 family; row-level gold review needed |
| G2 Expanded: X/Y 5.667 ft, expanded Y 8 ft, H 5 ft, T 9 in, no pipes, count 1 | 274 / 16 | 239 / 13 | D72 family; existing gold not automatically a winner for this synthetic probe |
| Circular/Drilled Shaft Cage: 3 ft hole, 5 ft depth, four #5 verts, 16 in ring spacing and remaining defaults | 10 / 3 | 8 / 2 | Cage conventions remain engineering ambiguity |
| G3/G4/G5/G6: current G defaults T=6 in, count 1/2 | Accepted | Rejects minimum T=9 in | Different input contracts, not proof either minimum is correct |

These are **ENGINEERING AMBIGUITY** wherever rule/schema conventions disagree.
No gold/reference winner was asserted. Across the 23 original common-name
probes, this pass did not change non-mark row values; concurrent straight-mark
work is attributed separately below. Parity of full PRO output after its adapter
and post-calculator is not established by engine-only probes.

## Missing rules and row merge

Missing registered rule previously logged a warning and continued with a partial
schedule. Now the normal engine path preflights all rule names and raises a
`RuntimeError` naming the template/missing rules before any rule runs. This is
a configuration failure (500 through the normal API), not a mislabeled bad user
input. All current Classic registered templates resolve their rules. Manual CSVs
intentionally replace rules; template validation and CSV checks still apply.
PRO's separate no-match/module-import/solver fallback behavior is documented
above and unchanged. No generic missing-rule fallback is invented.

Merge equivalence previously included marks, size, rounded length, shape/type
and A/B/C/D/G/J/K/O. It omitted E/F/R and discarded the second row's notes,
reference, source, rule identity or review warning. Regressions demonstrate both
losses. The key now includes all eleven legs and these provenance/review fields.
Identical rows still sum quantities; distinct evidence stays as separate rows.
Existing 0.001-inch rounding tolerance was preserved, not treated as a new
engineering rule. No cross-family geometric grouping or mark placement changed
by this fix. The scalar/geometry values in the common baseline probes are stable.

## Concurrent work and file ownership

At start, audit docs and Claude's diagram/SVG/mark files were already modified.
They were recorded before editing. During this pass Claude also changed
`calculator._apply_numeric_marks`, `test_engine.py`, and more drawing files.
The straight-bar S-prefix numbering hunk is **Claude's concurrent work**, not a
trust-boundary change. It was preserved when editing other calculator functions.
Tests report the combined working tree, not an isolated deployment commit.

Files owned by this pass:

- Added `requirements-test.txt`, `requirements-test.lock`,
  `.github/workflows/backend-tests.yml`; updated Fly workflow with test dependency.
- Updated `vistadetail/engine/gold_overrides.py`; in `calculator.py`, only
  `generate_barlist` validation/dispatch and `_merge_identical` changes.
- Updated only explicit numeric payload conversion in `api/main.py`.
- Added `vistadetail/tests/test_engine_trust_boundaries.py`,
  `vistadetail/tests/test_explicit_export_boundaries.py`,
  `tools/engine_parity.py`, `tools/tests/test_engine_parity.py`.
- Added this focused report and parity JSON; updated setup/current-status links
  in README, Architecture and Repo Health without redoing the canonical roadmap.

No approval is pending for the implemented fixes. Decisions still needed before
future implementation: override job/input/version binding and count scope;
release approval semantics for legacy/custom schedules; adjudication of engine
disagreements; migration/re-vendoring. No such migration or engineering change
is authorized by this report.

Recommended next single maintenance task: close the **Classic edited-row export
boundary** (`_export_rows` / `bar_row_from_dict`) with a reviewed, versioned
override envelope that validates scalar data and binds corrections to their
source run/input revision. This prevents an alternate export route bypassing
the validation added here while preserving the correction flywheel.
