# CNSTRUCT repo health

> This is the completed consolidation snapshot. The subsequent
> [backend trust-boundary maintenance](maintenance/TRUST_BOUNDARIES.md) reproduces
> and addresses the dependency failures, gold scalar/input bypass, missing-rule
> dispatch, merge omissions and explicit numeric export defects. Original audit
> findings/results below remain historical evidence; use that report for current
> validation and remaining release-gate limitations.

Audit date: 2026-09-14. Source snapshot: RebarGenerator `50f4fc7` plus existing
local changes. This is a source/test audit, not a hosted-production inspection,
engineering certification, or live-model accuracy benchmark.

## Scope and preservation

RebarGenerator is the primary CNSTRUCT repository. The sibling VistaProgram is
the separate PRO backend, inspected read-only because the UI calls it directly.
No source files, datasets, renderer assets or historical documents were deleted.
No engineering calculation, commit, deployment or external message was made.

Before modifications, these user changes already existed and were preserved:

- Modified under `experiments/draft/`: `draft/box_culvert.py`,
  `draft/g35_curb.py`, `draft/g46_inlet.py`, `draft/render_g1.py`,
  `draft/render_g46.py`, `render_g35.py`, `render_g46.py`, `render_index.py`,
  `tests/test_g35_curb.py`, `tests/test_g46_inlet.py`.
- Untracked: `experiments/draft/REVIEW_FINDINGS.md`,
  `draft/review_sheet.py`, `render_boxes.py`.
- VistaProgram already had modified pipeline, extraction, solver bridge,
  validation, evaluation and tests, plus untracked coordinate/schedule recovery,
  vault, vision and repair evidence. All companion changes were left untouched.

## What works and what is reachable

See [Architecture](ARCHITECTURE.md) for the module/call-path map. Classic has
28 registered templates and substantial rule, alias, bar-mark, export and
rendering regression coverage. React tests and its production build pass.
The normal API generator uses deterministic rules with AI notes disabled.
The shared Matplotlib gallery serves the UI and PDF; SVG is isolated.

PRO upload/extraction/review UI, direct-row shop exports, corrections, feedback
triage and retrieval infrastructure exist. These do not establish universal
engineering verification or a fabrication-release checkpoint. Registered draft
templates and passing software tests must not be presented as reviewed designs.

## Reliability findings

No CRITICAL incident was demonstrated. HIGH below means a concrete integrity
risk in reachable or conditionally reachable code, not proof it occurred in a
customer job. Engineering questions are listed separately; behavior is preserved.

| ID / severity | Evidence and consequence | Follow-up |
|---|---|---|
| H1 HIGH | `calculator.generate_barlist` checks `load_gold_override` before validation. A template-slug CSV replaces output independent of geometry/count and bypasses rule, bend and stock checks. `gold_overrides._row_to_barrow` drops blank marks and defaults malformed values to zero. No tracked override CSV was found; deployed/local override state was not inspected. | Define validated, revision/input-bound overrides; test invalid input, straight blank-mark rows, malformed CSV and count changes before changing behavior. |
| H2 HIGH | `api/main.py:export_bars` accepts explicit rows, validates basic size/qty/length, then exports without an engine run or durable confirmation/provenance requirement. PRO UI review does not enforce a server-side trust gate. | Separate transcribed schedules from calculated detailing and require the appropriate reviewed contract at export/release. |
| H3 HIGH | `calculator.py` logs and continues when a rule name is missing. A registry mistake can produce a partial barlist. | Add a registry-completeness regression and define fail-closed behavior; no missing active rule was demonstrated today. |
| H4 HIGH | `_merge_identical` compares A/B/C/D/G/J/K/O but omits E/F/R, which exist on `BarRow` and are checked by `_validate_bend_dims`. Distinct geometry can collide if other fields match. | Reproduce with distinct E/F/R rows and assess notes/provenance merging; no live affected job established. |
| H5 HIGH | Companion `src/prompts_bar_takeoff.py` asks for standee-grid counts, structure multiplication and cut-length formulas; MIN/VERIFY values may become estimation inputs. `bar_takeoff.py` invokes parametric solvers but also retains extraction rows. | Move derived arithmetic behind verified normalized inputs; retain MIN/VERIFY semantics and unresolved provenance. |
| M1 MEDIUM | Companion runtime imports `VistaProgram/vistadetail/engine/calculator.py`, not this engine. Adapter imports include families absent here. This creates divergent rule/version risk. | Version/parity audit; do not overwrite the companion copy during its active work. |
| M2 MEDIUM | `web/diagram_gallery.py:_render_iso` returns None on any exception; PDF code has broad fallbacks. Missing views can look like successful incomplete output. | Distinguish unsupported views from failures and test observable diagnostics. |
| M3 MEDIUM | Optional `_apply_learned_adjustments` changes qty/length after gates, keyed by positional mark. No caller supplying `store` was found here. | Strategically dormant; redesign as reviewed evidence, with post-adjustment checks, before enabling. |
| M4 MEDIUM | `api/main.py:_build_params` and template defaults fill omitted inputs; many families intentionally contain inferred conventions. | Track supplied/defaulted/verified state. Do not replace constants based on suspicion. |
| M5 MEDIUM | PRO corrections are written through store and correction-bank paths; `cnstruct_api.py` catches bank failures and logs a warning. | Test partial-write recovery and idempotent reconciliation so saved edits do not disappear from the dataset. |
| M6 MEDIUM | Classic baseline has missing psycopg2/ezdxf dependencies and skipped PDF assertions; Fly workflow deploys without a test step. | Reproducible full validation environment and CI before deployment. |
| M7 MEDIUM — RECT_CAGE_BRACE_DEFAULT_2 | `templates/rectangular_cage.py` defaults `brace_count` to 2 ("gold shows 2"); `rule_rect_cage_braces` already flags it "generalized from one gold". The gold is a standalone 2'-6" pier cage (cage.pretraining.square.w.ears). A footing-supported pedestal (AGHS pig barn, two estimator sheets) and a trench cage (ACI Jet Center) carry no braces; standalone drilled-pier cages (Pacific Tide Kunst, circular-cage golds) do. Unsupported as universal behavior. | Decide separately: default 0, unresolved/review, or structure subtype controls it. Not changed (2026-09-26). |
| L1 LOW | `tools/lookup_plan.py:BOOK_PATH` and experimental `render.py:PLAN_PDF` hardcode a user-specific standards path. Lookup fails explicitly if absent; rendering needs local references. | Configurable reference path with preserved defaults; not a production calculation fix. |
| L2 LOW | Frontend build warns about chunks above 500 kB. Lint reports 30 errors / 4 warnings, including hook-state, typing and const issues. | Incremental cleanup with interaction regressions; no blanket autofix. |
| C1 CLEANUP / STYLE | Requirements comments still describe Streamlit and desktop sidecars; stale counts/queues/retirement instructions confuse onboarding. | Comments and canonical docs corrected in this pass. |
| C2 CLEANUP / LAYOUT | `desktop/src/App.css` `.diagram-full` still reserves `--tag-gutter: 210px` each side of the fullscreen drawing for tags that used to hang outside it; the mark-anchor placer now puts every tag beside its bar and clamps it to 40px past the canvas. At 1024px the fullscreen drawing is capped at ~524px for no reason. | Size the fullscreen gutter to the placer's reach, as the pane gutter was in 98c3f07; verify MK 504 / 400 / 506 at 1024 and 1512. Not done in that commit by request. |
| C3 CLEANUP / LAYOUT | The `<=1100px` stacked layout in `desktop/src/App.css` still pads the drawing pane 76px top and bottom for top/bottom tag bands the placer no longer produces. | Drop or shrink the padding once C2 confirms no view still spills tags above or below the drawing. Not done in 98c3f07 by request. |

Mutable diagram zone/hotspot globals are real, but `diagram_gallery` wraps the
shared path in an `RLock`; a production race was not proven. API diagram cache
has locking and a memory limit. Local `out/`, Python caches and build artifacts
are ignored. No evidence justified deleting reference PNGs or local outputs.
Cache correctness across model/prompt/schema/engine changes needs a separate
versioning review; no stale-cache incident was reproduced.

## Test health

Baseline commands were run in the existing per-repository virtual environments;
RebarGenerator uses Python 3.9, VistaProgram Python 3.11. Dependencies were not
installed or tests weakened to hide failures.

| Suite / command | Collected | Passed | Failed | Skipped | Warnings |
|---|---:|---:|---:|---:|---:|
| RebarGenerator `.venv/bin/python -m pytest vistadetail/tests experiments/draft/tests -q --disable-warnings` | 1588 | 1543 | 6 | 39 | 230 |
| Of those: Classic/API | 1438 | 1393 | 6 | 39 | Included above |
| Of those: SVG | 150 | 150 | 0 | 0 | Included above |
| VistaProgram `.venv/bin/python -m pytest tests -q --disable-warnings` | 830 | 830 | 0 | 0 | 6 |
| React `npm test -- --reporter=dot` | 300 (12 files) | 300 | 0 | 0 | None reported |

The six Classic failures are five `test_db_sql_params.py` cases importing
`psycopg2.extras.Json` and `TestRebar3D.test_dxf_unknown_flavor_raises`, which
imports unavailable `ezdxf` before rejecting its invalid flavor. These are
environment/dependency failures, not observed engineering regression failures.
The dependencies are already declared in the backend requirement files.

The 39 skips comprise 7 source-gold discrepancy cases, 2 missing-ezdxf cases,
1 missing-pypdf case, and 29 sweep cases whose templates lack the parameter
being varied. The 7 gold skips preserve disagreements; they are not validation
successes. Warning inspection reproduced Matplotlib/pyparsing and FastAPI
`on_event` deprecations; the companion also reports SWIG type deprecations.
The full baseline warning set was counted, not individually adjudicated.

Additional collection found 520 vendored-engine cases in VistaProgram beyond
the 830 PRO cases. Results are recorded in the validation addendum below.
The initial uniquely collected total across both repositories and React is
3,238 cases (including the vendored engine's duplicate coverage).

React `npm run build` passes with large-chunk warnings. `npm run lint` fails
with 30 errors and 4 warnings. No live model calls, hosted auth/billing/database
integration, fabrication round trip, physical AR/field measurement, or marketing
site build was validated. No repeated flake study was performed.

## Coverage gaps

- Existing engine tests cover family rules, quantities, bends, hooks, cut
  lengths, aliases, structure multipliers and gold fixtures. Sweeps do not prove
  the engineering premise; skipped parameter shapes leave uneven family coverage.
- Bend-column tests do not establish all bend geometries, hook orientation,
  cover containment or distinct E/F/R merge safety.
- Bar-zone and PDF tests exist; they do not certify every leader endpoint,
  drawing-to-barlist completeness, print scale or every extreme dimension.
- SVG G3/G5/G4/G6 and boxes have much less reinforcement coverage than headwall
  and G1/G2. Envelope tests must not count as completed steel placement.
- API feedback and PRO correction/review tests exist; cross-service durable
  provenance, partial-write recovery and final release checks need stronger tests.
- Coordinate and schedule recovery tests exist in the companion's active work;
  passing local tests do not establish real-plan accuracy across crops/rotations.
- Add reviewed gold examples at a second size and boundary values per family,
  including maximum spacing, count rounding, laps, cover and unusual bends.

## Classic / PRO and dataset status

Classic is the deterministic core, with the H1/M3 exceptions above. PRO has
recognition, extraction, normalization and deterministic adapters, but also
model-calculated/direct rows. Human review is an available workflow rather than
a universally enforced pre-calculation/fabrication checkpoint.

Active assets to preserve: `api/feedback.py`, review routes/store/UI,
`vistadetail/tests/data/g2_gold/`, companion `src/correction_capture.py`,
`retrieval_memory.py`, `cnstruct_store.py`, `data/gold/`, `data/vision/`,
`vlm_eval.py`, regression/archetype evaluation and gold-label tools. Companion
triage distinguishes gold teaching examples from bugs/dismissals and separates
human edits from derived recalculation. Do not call this unwired wholesale.

Incomplete strategic work: engine-version/run lineage, reliable correction-bank
reconciliation, consistent evidence-backed normalized inputs, and field,
fabrication and installation outcome linkage. The optional old `CorrectionStore`
hook is not the same implementation as active review capture.

## SVG / renderer status

| Family | Current experimental implementation | Limits |
|---|---|---|
| Straight headwall | Typical section, elevation, A-A and reinforcement-modification adapters/renderers; anchor, scale and geometry tests | Pending mark/placement/fit questions; visually frozen is not engineering complete |
| G1 | Adapter and render module, 21 test functions before parameterization | Geometry/steel review still needed outside covered examples |
| G2 body / expanded and tops | `g2_inlet.py`, `g2_top.py`, render commands and tests | Source/engine spacing and fit disagreements remain |
| G3/G5 | `g35_curb.py`, review sheets; existing user changes withdraw unsupported steel placement | Envelope review, curb profile and G5 offset unresolved |
| G4/G6 | `g46_inlet.py` and renderer; existing user changes correct dimensional contract | Envelope review, no asserted deck/top thickness or completed reinforcement |
| D80/D81 single/double boxes | Table-driven concrete-region geometry; local `render_boxes.py` | Geometry-only, steel and haunch details pending |
| Other families | No corresponding complete prototype found in this suite | Not implemented here |

Reusable primitives are `draft/svg.py` Canvas/View, engineering-scale snapping,
paper-space dimensions/leaders/arrows/dots, named anchors and `style.py`.
Review-sheet support is part of pre-existing untracked work. Comparison commands
produce SVG/debug SVG, current Matplotlib and reference images plus HTML under
ignored `out/`; `render_index.py` collects the review gallery. Existing visual
reports also retain before/after screenshots under `docs/screenshots/`.

Geometry is duplicated across engine derivations, `web/diagram_gen.py`,
`web/rebar3d.py` and experiment adapters. Some adapters import private rule/table
helpers. Paper positions, authored leader sides, sample dimensions and reference
paths are hardcoded; some are deliberate annotation choices, not errors.

Promotion requires confirmed concrete/steel geometry; explicit unsupported
cases; every drawn bar tied to a bar record or conspicuous unresolved status;
containment/segment/anchor checks; extreme-size and deterministic SVG tests;
reference and print/PDF visual review; shared gallery integration and fallback
tests. Do not promote or delete Matplotlib today.

## Engineering ambiguities

All entries below are **ENGINEERING AMBIGUITY — ENGINEERING RULE REQUIRES
REVIEW**. No formula or placement was changed. Source statements are evidence
recorded by repository reviewers, not independently re-certified plan readings.

| Question | Evidence in disagreement | Resolution needed |
|---|---|---|
| D89A diagonals / PO | `shop_drawing_questions_for_dane.md` records plan diagonals drawn experimentally without an engine bar row; engine emits PO, while its placement in `rebar3d.py` is inferred | Governing detail, mark, length, bend and placement confirmation |
| Headwall CB/VW / narrow footing | Same tracker records 13-inch CB leg fit, hook orientation and narrow-footing containment concerns against rendered geometry | Dimensioned reference and reviewed gold; do not shorten bars to fit a drawing |
| G2 counts and geometry | Drawing tracker records below-top spacing/count mismatch, legs outrunning walls and accepted inputs below plan minimum; engine/tests preserve present formulas | Establish scope/cover conventions and bounds with gold examples |
| G3/G5/G4/G6 | Local `REVIEW_FINDINGS.md` records unsupported curb/deck placements; G5 schedule C=1.5 inches vs detail offset 2 inches | Reference profile and segment/offset interpretation before steel rendering |
| GDO / OS / OL-GOL | GO review records printed 14 vs spacing-derived 20; OS box height differs from H. OL-GOL document's opening says neither has gold, but its July 31 update says OL is verified and follows H | Preserve per-family evidence; distinguish resolved OL observations from remaining GOL assumptions |
| Inlet scaling / gold skips | Single-size calibration supports multiple formulas; seven skipped gold cases record header, count split, length or quantity discrepancies | Second-size examples and adjudicated source corrections with originals retained |
| L-headwall | Tracker warns SM3273 is not uniformly over-quantified; plan and gold disagree on accessories/counts/shapes | Review individual rows rather than choosing all code or all gold |
| Boxes / wingwalls / retaining walls | Shop/review trackers retain hook, cutoff/haunch and Type E/table questions despite older broad “confirmed/settled” claims | Plan-specific evidence and reviewer decision per question |
| Circular cages / field-practice templates | `circular_cage_solver_notes.md`, `OPEN_QUESTIONS.md` distinguish established behavior from balance-ring, brace, Z-bar and other constants | Real examples and confirmed count/cover conventions |

## Documentation inventory and disposition

All 38 tracked Markdown files plus the pre-existing untracked drafting review
were inventoried. Generated/dependency Markdown under node_modules, virtualenvs,
builds and caches is excluded. Classifications below describe the audit baseline;
the final column records cleanup or next action. Detailed evidence stays in place.

| File | Baseline classification | Disposition |
|---|---|---|
| `README.md` | CURRENT BUT NEEDS UPDATE | Update mission, boundaries, counts and onboarding links |
| `CLAUDE.md` | CURRENT BUT NEEDS UPDATE | Link canonical docs; correct counts and misleading review/OL claims; preserve engineering context |
| `TASKS.md` | STALE / MISLEADING | Preserve old requests in ROADMAP; replace with canonical queue pointer |
| `desktop/README.md` | CURRENT BUT NEEDS UPDATE | Remove obsolete IS_TAURI instruction; explain separate PRO service |
| `docs/README.md` | CURRENT BUT NEEDS UPDATE | Canonical index; correct blanket no-review-flags statement |
| `docs/OPEN_QUESTIONS.md` | CURRENT / CANONICAL | Keep engineering uncertainty master; use alongside newer shop tracker |
| `docs/QUESTIONS_FOR_DANE.md` | CURRENT / CANONICAL | Keep reviewer-facing wording, distinct purpose |
| `docs/shop_drawing_questions_for_dane.md` | CURRENT / CANONICAL | Keep drawing-specific evidence; do not collapse into older question list |
| `docs/circular_cage_solver_notes.md` | CURRENT / CANONICAL | Preserve worked evidence and hypotheses |
| `docs/g_inlet_dane_review.md` | CURRENT / CANONICAL | Preserve family differences and gold anomalies |
| `docs/g2_exp_top_dane_review.md` | CURRENT / CANONICAL | Preserve calibrated constants and second-size questions |
| `docs/gt_inlet_dane_review.md` | CURRENT BUT NEEDS UPDATE | Reconcile chronological updates per family; retain evidence |
| `docs/go_inlet_dane_review.md` | CURRENT / CANONICAL | Keep source disagreement |
| `docs/os_inlet_dane_review.md` | STALE / MISLEADING | Correct “OL/GOL not built”; preserve OS evidence |
| `docs/ol_gol_inlet_dane_review.md` | STALE / MISLEADING | Label opening as historical; July 31 OL update overrides blanket no-gold claim |
| `docs/junction_dane_review.md` | CURRENT / CANONICAL | Keep open detail/table questions |
| `docs/l_headwall_dane_review.md` | CURRENT / CANONICAL | Keep plan vs gold caveats |
| `docs/retaining_wall_dane_review.md` | CURRENT BUT NEEDS UPDATE | Preserve dated decisions; avoid blanket verification claims |
| `docs/wingwall_review.md` | CURRENT BUT NEEDS UPDATE | Keep later open cutoff questions; index must not call whole doc settled |
| `docs/review_flags_open_items.md` | CURRENT BUT NEEDS UPDATE | Preserve flags; distinguish its compiled date from current rule text |
| `docs/diagram_bar_tags.md` | CURRENT BUT NEEDS UPDATE | Built-status header coexists with old future-tense proposal; label design history |
| `docs/diagram_coverage.md` | CURRENT BUT NEEDS UPDATE | Dated coverage snapshot, recheck against registry before implementation |
| `docs/order_form_feedback_2026-08-02.md` | HISTORICAL / LEGACY | Preserve shipped/open observations; current priorities in ROADMAP |
| `docs/plan_3d_viewer_ar.md` | CURRENT BUT NEEDS UPDATE | Separate implemented local visualization from pending physical-device validation |
| `docs/rudus_feature_adoption.md` | HISTORICAL / LEGACY | Label extraction-first inspiration historical; retain ideas under RESEARCH |
| `docs/classic_visual_system.md` | DUPLICATE | Earlier overlapping proposal, label historical; retain unique diagnosis |
| `docs/CNSTRUCT_CLASSIC_VISUAL_SYSTEM_PROPOSAL.md` | HISTORICAL / LEGACY | Dated proposal, not current implementation authority |
| `docs/CLASSIC_VISUAL_SLICE_1_REPORT.md` | HISTORICAL / LEGACY | Preserve screenshots/check results; local/deployed status is historical |
| `docs/CLASSIC_VISUAL_SLICE_1_5_REPORT.md` | HISTORICAL / LEGACY | Same; READY_TO_COMMIT is not current workflow instruction |
| `docs/CLASSIC_VISUAL_SLICE_2_REPORT.md` | HISTORICAL / LEGACY | Preserve observed placement issues and UI scope |
| `experiments/draft/README.md` | EXPERIMENTAL | Update one-headwall claim to actual suite and partial statuses |
| `experiments/draft/REVIEW_FINDINGS.md` | EXPERIMENTAL | Pre-existing untracked evidence, untouched |
| `vistadetail/tests/data/g2_gold/README.md` | CURRENT / CANONICAL | Keep original-source anomaly provenance |
| `static/mascot/README.md` | CURRENT / CANONICAL | Asset authoring instructions; keep |
| `static/shapes/desktop/README.md` | CURRENT BUT NEEDS UPDATE | Correct “installed app” to web frontend |
| `website/README.md` | CURRENT BUT NEEDS UPDATE | Web-app CTA vs download-gating language needs marketing-specific review |
| `website/DEPLOY.md` | HISTORICAL / LEGACY | Old launch/download instructions; retained with website source untouched |
| `website/AGENTS.md` | CURRENT / CANONICAL | Scoped agent guidance; preserve |
| `website/CLAUDE.md` | CURRENT / CANONICAL | Includes AGENTS.md; preserve |

Notable contradictions: README 23 vs CLAUDE 32 vs registry 28 templates; README
519 vs CLAUDE 873 tests vs current collection; frontend IS_TAURI removal request
vs already-retired flag; no-runtime-flags prose vs actual `review_flag` gates;
OL/GOL unbuilt/no-gold claims vs registered modules and later OL evidence;
old task “wire PRO” vs existing frontend/service bridge; proposal “not built”
and slice “local only” statements are dated evidence, not deployment truth.

Companion documentation was reviewed as a boundary source, not rewritten:

| Companion file | Classification / action |
|---|---|
| `README.md` | STALE / MISLEADING: generic Vision → barlist overview and old example model; update in companion pass |
| `CLAUDE.md` | CURRENT BUT NEEDS UPDATE: preserve local workflow, reconcile with owner mission |
| `VISION.md` | HISTORICAL / LEGACY: one-step diagnosis, old milestone/model assumptions and autonomous-demo framing |
| `docs/ARCHITECTURE_TAKEOFF.md` | CURRENT BUT NEEDS UPDATE: useful schemas/layers, dated timelines and research claims are not current commitments |
| `docs/OUTPUT_CONTRACT.md` | CURRENT BUT NEEDS UPDATE: historical output schema needs comparison with active repair work |
| `docs/PLAN_SCALE_ARCHITECTURE.md` | EXPERIMENTAL: retain plan/scale design evidence |
| `docs/BBOX_PROVENANCE.md` | CURRENT BUT NEEDS UPDATE: reconcile with coordinate-contract repair |
| `docs/DANE_QUESTIONS.md`, `docs/DANE_SESSION_SHEET.md` | CURRENT / CANONICAL: preserve engineering questions |
| `tools/goldlabel/README.md` | CURRENT / CANONICAL: preserve dataset tooling instructions |
| `VAULT_HANDOFF.md` | EXPERIMENTAL: pre-existing untracked work; preserve |
| `docs/REPAIR_3_COORDINATE_CONTRACT.md`, `REPAIR_4_REPORT.md`, `REPAIR_5_REPORT.md` | EXPERIMENTAL: in-progress repair evidence; preserve |
| `docs/VISION_BASELINE_SCOPE_CAPTURE.md`, `VLM_EVALUATION_CONTRACT.md` | EXPERIMENTAL: strategic evaluation contracts, preserve |

## Deletion / archive queue

No substantial code meets the required “no callers, no tests, no documented
role, clear replacement” proof for PROBABLY DEAD. No deletion is authorized by
this document. These are investigation/archive candidates, not removal orders.

| File / module | Status | Why it looks dead / contrary evidence | Replaced by | Risk | Tests affected | Recommendation |
|---|---|---|---|---|---|---|
| `templates/dual_slab.py`, `fuel_foundation.py` and corresponding rules | LEGACY BUT STILL REACHABLE | Deregistered picker, but rules registered and direct engine tests remain | No equivalent structure replacement | HIGH | `test_engine.py` direct template cases | keep for now |
| `templates/g1_inlet.py`, `g3_inlet.py`, `g4_inlet.py`, `g5_inlet.py`, `g6_inlet.py` | LEGACY / UNKNOWN — MANUAL REVIEW REQUIRED | Not picker entries; intentionally retained reference implementations; aliases remain live | `g_inlet.py` plus alias seeds | MEDIUM | family/alias and possible companion imports | manual review |
| `web/diagram_gen.py:_diag_dual_slab`, `web/rebar3d.py:_dual_slab_geometry` | UNKNOWN — MANUAL REVIEW REQUIRED | Retired family helpers remain in large modules; absence from picker alone insufficient proof | None | MEDIUM | renderer/direct-call checks required | manual review |
| Calculator optional store/learned adjustment helpers | STRATEGICALLY DORMANT | No supplying caller here; correction roadmap role remains | Active API reviews serve a different purpose | HIGH | new trust/adjustment regressions needed | keep for now |
| `gold_overrides.py` | LEGACY BUT STILL REACHABLE | Old CLI prose but unconditional calculator import/call | No replacement | HIGH | override/export coverage needed | keep; fix contract separately |
| `experiments/draft/` | ACTIVE EXPERIMENTAL | Isolated intentionally, 150 passing cases | Candidate future renderer | HIGH | all SVG tests | keep for now |
| Matplotlib / reference PNGs / shape art | ACTIVE PRODUCTION | Live API/PDF call paths; PNG extension does not imply junk | SVG not ready | HIGH | diagram, PDF, bar-zone, 3D tests | keep for now |
| Correction/gold/evaluation/retrieval assets in either repo | ACTIVE or STRATEGICALLY DORMANT | Tested capture and roadmap value | None | HIGH | feedback, gold, regression, evaluation | keep for now |
| `docs/classic_visual_system.md` | DUPLICATE / HISTORICAL | Older overlapping proposal, retains unique observations | Later proposal and slice reports | MEDIUM information risk | No runtime tests; links/screenshots | archive only after content/link comparison |
| `docs/CLASSIC_VISUAL_SLICE_*_REPORT.md` | HISTORICAL / LEGACY | Old local status statements, valuable validation evidence | Current source and this snapshot | MEDIUM information risk | documentation links | keep labeled; optional later archive |
| `website/DEPLOY.md` | POSSIBLE DELETE OR ARCHIVE | Old desktop download launch flow | Current web deployment configuration | MEDIUM | website docs/config review | manual review |
| `out/`, caches, local build directories | UNKNOWN — MANUAL REVIEW REQUIRED | Ignored generated material may contain unique review/job artifacts | Rebuild only if inputs known | MEDIUM data risk | reproducibility checks | keep for now; no junk deletion proven necessary |

## Validation addendum and final file manifest

The companion vendored-engine run completed: **520 collected, 510 passed,
10 skipped, 0 failed**, no pytest warnings reported. Its root `conftest.py`
intentionally skips app-only tests because `web/` is not vendored. Across the
measured suites: **3,238 collected, 3,183 passed, 6 failed, 49 skipped**. This
includes two engine copies and is not a count of distinct engineering cases.

A diagnostic rerun of Classic SQL tests plus SVG reproduced the same five
missing-psycopg2 failures: 157 passed, 5 failed, 16 warnings. It was used to
inspect warnings, not counted again in the unique collection above.

After documentation cleanup, `git diff --check` passed; all relative Markdown
links in changed/new docs resolved; dependency specifications were compared
against HEAD and are unchanged (comments only). SHA-256 comparisons confirmed
all 13 pre-existing modified/untracked drafting files were unchanged. No runtime
source changed, so the full suites were not repeated after the documentation
edits. The six baseline failures and lint debt remain; there is no claimed
passing-after software fix.

Files created by this pass:

- `docs/MISSION.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/REPO_HEALTH.md`.

Existing files modified by this pass:

- `README.md`, `CLAUDE.md`, `TASKS.md`, `desktop/README.md`, `docs/README.md`.
- `docs/CLASSIC_VISUAL_SLICE_1_REPORT.md`, `docs/CLASSIC_VISUAL_SLICE_1_5_REPORT.md`,
  `docs/CLASSIC_VISUAL_SLICE_2_REPORT.md`,
  `docs/CNSTRUCT_CLASSIC_VISUAL_SYSTEM_PROPOSAL.md`, `docs/classic_visual_system.md`.
- `docs/diagram_bar_tags.md`, `docs/os_inlet_dane_review.md`,
  `docs/ol_gol_inlet_dane_review.md`, `docs/rudus_feature_adoption.md`.
- `experiments/draft/README.md`, `static/shapes/desktop/README.md`.
- `api/requirements.txt`, `api/requirements-server.txt` (comments only).

The separate ten modified and three untracked drafting source/review files in
Git status are user work listed at the top, not changes made by this audit.
VistaProgram source/docs were not edited. No medium/high-risk candidate was
removed; archive decisions remain for explicit approval if pursued later.

## Changes made and next step

Created Mission, Architecture, Roadmap and this audit. Updated README, docs index,
agent context, task pointer, drafting/frontend/shape documentation, clearly stale
OL/OS statements and historical proposal labels. Updated dependency-file comments
only. No runtime bug was fixed; the reliability findings remain queued.

Recommended next maintenance step: establish the complete backend validation
environment, then reproduce and resolve the override/export trust contracts with
focused tests. Keep engineering evidence review separate from software cleanup.
