# Baseline repair report — 2026-09-17

## A. Starting HEAD/status

Started on main at `b3ffb99178f998560d45d1df550e56e6663967a9`. Unlike the preceding recovery, seven mobile files were already staged and `web/rebar3d.py` had a normal index entry, though its working copy still contained four conflict blocks. Trust, drawing and interrupted UI changes remained unstaged/untracked. Full starting files/hashes/status/diffs/log/reflog are preserved in `/tmp/cnstruct-baseline-repair-20260917/`; older recovery and interruption evidence was inspected, not applied wholesale.

## B. Stability checks — freeze was violated

Initial inspection: all captured file hashes, HEAD and cached diff unchanged. Before first modification: all hashes unchanged. Before trust/UI repairs: all hashes matched the expected manifest including our rebar3d repair.

At the pre-full-regression checkpoint, working files still matched our expected hashes, but the cached diff unexpectedly became empty. HEAD had moved externally to `fb96acf78355da110195193a03f2d0d0c94a8421`, commit “Classic phone shell: jobs sheet, full-width drawing, card barlist, mark sheet, contextual Ray”, timestamp September 17 12:15:52 local. This task ran no commit, stage, reset or index-modifying command. The external commit consumed the already-staged mobile work. Its author metadata does not establish which process performed it.

Stopped immediately on detecting the index change. No full regression/build started. Read-only evidence collection and this required report followed. Final pre-report hash check again found no unexpected working-file changes. This proves working-file preservation at those checkpoints, but does NOT prove the requested HEAD/index freeze. Initial and stop cached diffs and HEAD are retained under /tmp.

## C. rebar3d conflict cause

Old recovery index blobs: base `05264b562712397ccb15fa52eaca1af52b46c0b5`, upstream `70b7ea8347f4cb6fb76b1f3e24d2ddf305d68223`, stashed `d4ce3c5bfc37197710d016e01995d74dba9ef4aa`. The live index no longer contained unmerged stages at task start; conflict text survived in the working file.

Git history locates committed run-fitting changes in `e00ad12`. The other side is older uncommitted junction run-fitting work preserved in stash/recovery evidence; its exact author/session is not established. Both sides concern drawing code, neither trust/export nor mobile. Both fit cross-direction mat/longitudinal runs using the same expressions. Upstream additionally contains non-conflicting MH-extra and pipe-band fitting absent from the stashed version; these must remain.

## D. Exact rebar3d resolution

Resolved four regions only, not a whole-file ours/theirs selection:

1. Retained upstream explanatory comment; discarded alternative wording and markers.
2. Retained stashed explanatory mat comment and separate run_x/run_y assignments. Expressions are identical to upstream tuple assignment.
3. Retained already-hoisted rx/ry calculations and one append per loop. Removed redundant recalculation of the same pure fit_x/fit_y values with unchanged inputs.
4. Retained already-hoisted inner-roof rx and equivalent one-line polyline append; removed redundant per-iteration calculation and markers.

Non-conflicting code is unchanged, including upstream MH-extra and pipe-band fitting. No engineering value, coordinate expression, bar count, anchor, SVG or fabrication calculation changed. Python syntax/import checks passed; focused drawing suite passed before subsequent repairs. No index staging was required or performed.

## E. Drawing/mobile preservation and shared-file hunk map

| Shared file | MOBILE/DRAWING retained | TRUST BOUNDARY retained | BASELINE REPAIR |
|---|---|---|---|
| web/rebar3d.py | All non-conflicting drawing code, including direction fitting and pipe-band/MH fitting | None | Four equivalent conflict-region resolutions described above |
| api/main.py | Existing diagram/bar_zones_all behavior | Generate snapshots, bound exports, confirmation/candidate/evidence routes, successful writer receipts | Remove D-only review endpoint and caller-origin extension |
| desktop/src/api.ts | Diagram metadata/transport | Source-run/revision export transport | Remove D-only review interfaces and two review clients |
| desktop/src/components/ReviewTable.tsx | Existing review grid | Identity preservation, dimension edit_fields, quantity transport, reviewed CSV callback | Remove unfinished validation/comparison/confirmation controls and state; restore completed pre-UI lifecycle |
| desktop/src/App.tsx | Phone imports/state, markSheet, selected view scrolling, swipe handlers, mobile cards/sheets/nav, Ray context, diagram tags/zones, responsive branches | Input invalidation, run-bound exports, reviewed CSV, generation/legacy review handlers | Remove D state/callbacks/legend/status props; restore pre-UI resultNonce effect |

Mobile-only files, RayPanel, tag components, drawing exporters, engine and SVG files other than rebar3d match the captured hashes. Shared App changes were exact D text replacements; the whole old App was never restored. The three API/ReviewTable patches were inspected and contained only documented D hunks; applying them retained B and earlier drawing code. Per-file before/after repair patches are in the evidence directory. No CSS was changed. No approved appearance or responsive design was redesigned; unfinished D visuals were removed as requested.

## F. Origin contract root cause

1. Origin represents the server-side action that captured an evidence event; it is provenance, not a user-selected trust state.
2. Completed B creates `classic_validated_export` inside `api/classic_evidence.py:resolve`; confirmation independently creates `explicit_confirmation` in `confirm`.
3. It is stored under correction/confirmation `provenance`, serialized by `append`, and returned through evidence/candidate reads. It does not replace run/input/row binding or establish gold.
4. The completed resolver signature was NOT lost: it matches the pre-UI snapshot exactly. The interrupted D patch added an optional origin argument for a new pre-export review endpoint, then its resolver changes were removed while caller changes survived.
5. Persisted provenance is required. A caller-supplied origin argument is NOT part of completed B's contract. Both original snapshot and contract's “validated export intent” semantics establish this.

Call path: Classic writer/cut-plan → `_export_rows` → `classic_evidence.resolve`. D had changed this shared path to send an unsupported keyword, yielding a caught TypeError/422 even for valid ordinary exports.

## G. Exact origin repair

Restored `_export_rows`'s original narrow signature and resolver call, and removed D's `/api/classic/review` endpoint. Did not add **kwargs or expand the resolver. The resolver still records `classic_validated_export` with actor and claimed editor. Existing confirmation provenance is unchanged. No trust information was discarded: only D's unsupported alternative capture action was removed. Added an API regression that exports twice, attempts client origin forgery, verifies the server-owned origin/editor/actor and gold=False, and verifies the original event/provenance survives the repeat unchanged.

## H. Interrupted missing references

App referenced `reviewClassicRows` and `confirmClassicCorrection` without imports. Both references belong only to unfinished D. `ClassicReviewRow`/`ClassicReviewResult` and ReviewTable validation/confirmation props supported the same incomplete flow. They are not missing completed B dependencies.

## I. Restored versus removed

Removed D clients/types, review endpoint, App review callbacks/state/legend, ReviewTable asynchronous review state, comparison/confirmation controls and dependent guards. Restored B resultNonce effect and original reviewed CSV/Done transport. No missing import was added to activate D. Completed confirmation/candidate backend endpoints remain. Evidence module and App.css already matched pre-UI versions and were not modified.

## J. Trust verification matrix

Focused tests: 169 passed. These results validate the repaired source files tested, not a full stable-repository gate.

| Guarantee | Finding and implementation |
|---|---|
| Immutable snapshot | PRESENT — bank.snapshot/read/append; generate |
| Run/input/row binding | PRESENT — bank.resolve source lookup, revision digest and complete row-set checks |
| Stale/missing/foreign/duplicate rejection | PRESENT — resolve revision/engine/owner/ID guards; focused tests |
| Reorder preservation | PRESENT — submitted ID lookup and source row_order tests |
| Original/corrected/changed fields | PRESENT — correction event values and delta tests |
| Provenance/timestamps | PRESENT — event/resolve/append; new real-export provenance regression |
| Repeated exports idempotent | PRESENT — deterministic IDs and ON CONFLICT; repeated export regression |
| Classic capture connected | PRESENT — successful real writer tests and evidence receipt tests |
| PRO bank preserved | SHA-256 remains aac0c34bb983834be26d5928af8c3daa1ac9ecd1d77ce93654272ca75f51680f; no PRO writes/migration |
| Explicit confirmation/candidates | PRESENT — classic_confirm/classic_candidates and version-specific tests |
| Confirmation distinct from gold | PRESENT — confirm/candidates gold=False; no promotion path added |
| Added/deleted rows reject | PRESENT — full row-set equality; existing focused rejection cases |

Classic tests isolate their history store; real local data was not migrated or deliberately written. Full PRO compatibility suite was not reached. Parity evidence stays 29 output disagreements / 8 input-contract disagreements / 37 probes; no formula changes or winner selection.

## K. Exact files changed by this task

- web/rebar3d.py
- api/main.py
- desktop/src/App.tsx
- desktop/src/api.ts
- desktop/src/components/ReviewTable.tsx
- vistadetail/tests/test_classic_evidence.py
- docs/maintenance/BASELINE_REPAIR_REPORT.md (this report)

All repair changes remain unstaged. The external mobile commit was not made by this task.

## L. Tests added/changed

Added only `test_export_records_server_owned_origin_and_preserves_first_provenance` in test_classic_evidence.py. No existing expectations, formulas or geometry tests changed. Focused trust count increased from 168 to 169 for this one case.

## M. Staged validation results

- Drawing gate before other repairs: `TestRebar3D`, test_mark_anchors.py, test_junction_approval.py — **70 passed**.
- Python compile checks: main.py, classic_evidence.py, rebar3d.py — passed.
- Python import checks for the same modules — passed; matplotlib cache warnings only.
- `npx tsc -b` emitted no diagnostics (empty log). It preceded frontend tests in the same shell; its independent exit status was not captured, so this report does not claim an independently recorded typecheck exit code.
- Focused trust/export/store/cut-plan suite — **169 passed**, four existing deprecation warnings.
- Focused App.workspace/ReviewTable.evidence/classicEvidence frontend suite — **29 passed** across three files.
- Launched test processes had already completed when the freeze violation was found; all session completions collected, nothing left running.

## N. Full regression results

NOT RUN: full Classic/SVG/parity, PRO and frontend suites. Stopped at pre-full-regression stability checkpoint. Historical 1741/36 skipped, 1340/10 skipped and 304 frontend are not current results. No attempt to force counts.

## O. Typecheck/build/diff-check

TypeScript emitted no diagnostics, with exit-capture limitation above. Production build not run after stop. Read-only `git diff --check` at stop passed; no conflict markers remain. No build/deployment claim.

## P. Remaining unresolved conflicts

No remaining textual Git conflict or known origin/import mismatch in repaired files. The single smallest blocker is the violated repository freeze: external HEAD/index mutation during this task. Re-establish an exclusive handoff at the observed HEAD before running the outstanding full validation gates. Do not continue the Review UI on these focused results alone.

## Q. Current status

Observed after stopping; no claim against later external changes:

```text
 M api/db.py
 M api/history.py
 M api/main.py
 M api/serializers.py
 M desktop/src/App.tsx
 M desktop/src/App.workspace.test.tsx
 M desktop/src/api.ts
 M desktop/src/components/DiagramBarTags.tsx
 M desktop/src/components/ReviewTable.tsx
 M desktop/src/components/tagText.ts
 M desktop/src/types.ts
 M docs/ARCHITECTURE.md
 M experiments/draft/REVIEW_FINDINGS.md
 M experiments/draft/markaudit/approval.py
 M experiments/draft/markaudit/audit.py
 M experiments/draft/markaudit/page.py
 M experiments/draft/render_g35.py
 M vistadetail/tests/test_cut_plan.py
 M vistadetail/tests/test_explicit_export_boundaries.py
 M vistadetail/tests/test_mark_anchors.py
 M web/bar_zones.py
 M web/diagram_gen.py
 M web/ink_anchors.py
 M web/pdf_gen.py
 M web/pdf_shopdrawings.py
 M web/rebar3d.py
?? api/classic_evidence.py
?? desktop/src/components/ReviewTable.evidence.test.tsx
?? desktop/src/lib/classicEvidence.test.ts
?? desktop/src/lib/classicEvidence.ts
?? docs/junction_correction_audit_2026-09-13.md
?? docs/maintenance/BASELINE_REPAIR_REPORT.md
?? docs/maintenance/CLASSIC_EDITED_ROW_CONTRACT.md
?? docs/maintenance/CLASSIC_EDITED_ROW_REPORT.md
?? docs/maintenance/CLASSIC_REVIEW_UI_INTERRUPTED.md
?? docs/maintenance/REPOSITORY_RECONCILIATION_REPORT.md
?? experiments/draft/SVG_DRAFTING_QUEUE.md
?? experiments/draft/draft/g5_splice.py
?? experiments/draft/markaudit/junction.py
?? experiments/draft/tests/test_g5_splice.py
?? vistadetail/tests/test_classic_evidence.py
?? vistadetail/tests/test_junction_approval.py
```

## Exclusive handoff validation — subsequent session

This section supersedes the preceding session's stop decision; prior sections remain a historical record.

Starting HEAD: `fb96acf78355da110195193a03f2d0d0c94a8421`, branch main, empty index. Initial status/diffs, hashes for all tracked/nonignored untracked files, mobile commit diff and test logs are preserved under `/tmp/cnstruct-exclusive-20260917/`.

### fb96acf overlap and repair revalidation

`fb96acf` changes exactly App.tsx, RayPanel.tsx, MobileBarlist.tsx, MobileJobsSheet.tsx, MobileMarkSheet.tsx, useIsPhone.ts and mobile.css: 1055 additions/14 deletions. Only App.tsx overlaps a repair file: **MECHANICAL**, no semantic conflict. The other six files have **NONE** overlap. It adds phone presentation/navigation, selected-mark sheets and Ray context, not trust identity or export logic. Every nonblank line added to App by that commit remains present; the other six files match HEAD byte-for-byte. All six repaired source files match the prior repair's recorded hashes. No repair was rewritten in this handoff.

The Python conflict markers are absent and rebar3d imports successfully. The completed resolver still records server-owned classic_validated_export provenance; it receives no D-only origin keyword. Incomplete review endpoint, clients, callbacks, comparison state and visuals are absent. Bound export and reviewed CSV transport agree on run/input/row identity. Existing confirmation/candidate APIs remain; focused tests confirm the trust matrix in section J. Mobile/drawing hunks are preserved. Engine files were not changed. Archived parity JSON matches HEAD byte-for-byte: 29 output disagreements, 8 input-contract disagreements, 37 probes; evidence only, no winner selected. PRO bank SHA-256 still matches section J.

### Exact validation results

| Gate | Result |
|---|---|
| Python syntax and imports (main, classic_evidence, rebar3d) | Passed |
| Drawing: TestRebar3D + mark anchors + junction approval | 70 passed |
| Trust/export/store/cut-plan focused suite | 169 passed |
| Focused frontend, three files | 29 passed |
| Independent `npx tsc -b` | Exit 0, no diagnostics |
| Classic/API + SVG + parity: vistadetail/tests experiments/draft/tests tools/tests | 1742 passed, 36 skipped, four existing warnings |
| Companion PRO full suite | 1340 passed, 10 skipped, six warnings |
| Frontend full suite | 304 passed across 14 files |
| `npm run build` | Exit 0; existing large-chunk warning |
| `git diff --check` | Passed |

The full Classic count is one above the historical 1741 because the repair added the server-origin/idempotency regression. Focused trust is correspondingly 169 rather than 168. No existing tests or formulas were changed in this handoff. These gates ran on the complete current worktree, including preserved uncommitted drawing work; they are not a claim that unrelated drawings are included in the recovery commit.

### Final pre-staging stability and commit scope

HEAD, index and all captured file hashes were stable after initial inspection, before full regression and after all tests. Only this report is edited by this handoff before staging. Initial/hash evidence and the final stability result are retained under /tmp.

The recovery includes completed B's evidence module, schema/serializer, frontend transport and supporting tests because those dependencies were never committed; committing only callers would not produce a usable trust baseline. They were matched to the completed contract and prior snapshot and validated above. In shared api/main.py, App.tsx and api.ts, four independent bar_zones_all/barZonesAll drawing hunks are excluded from the index and retained in the worktree. All other unrelated drawing/tag/experiment files remain outside the proposed commit. No new feature or Review UI implementation is included.

Exact proposed staged files:

```text
api/classic_evidence.py
api/db.py
api/history.py
api/main.py
api/serializers.py
desktop/src/App.tsx
desktop/src/App.workspace.test.tsx
desktop/src/api.ts
desktop/src/components/ReviewTable.tsx
desktop/src/components/ReviewTable.evidence.test.tsx
desktop/src/lib/classicEvidence.ts
desktop/src/lib/classicEvidence.test.ts
desktop/src/types.ts
vistadetail/tests/test_classic_evidence.py
vistadetail/tests/test_cut_plan.py
vistadetail/tests/test_explicit_export_boundaries.py
web/rebar3d.py
docs/ARCHITECTURE.md
docs/maintenance/CLASSIC_EDITED_ROW_CONTRACT.md
docs/maintenance/CLASSIC_EDITED_ROW_REPORT.md
docs/maintenance/CLASSIC_REVIEW_UI_INTERRUPTED.md
docs/maintenance/REPOSITORY_RECONCILIATION_REPORT.md
docs/maintenance/BASELINE_REPAIR_REPORT.md
```

Commit receipt and remaining status will be recorded after the authorized local commit. No push or deployment is authorized or performed.

### Local commit receipt

Created exactly one local commit on main: `2a5a60f7b9242fc9af8e9f5c1e56a741c82509f0` — `fix: restore stable Classic trust baseline`. Its parent is the recorded starting HEAD fb96acf. The staged file list above is the exact committed list. No push, deployment, Review UI work or feature work occurred. Post-commit source hashes still match the initial freeze and the index is empty.

This receipt is a documentation-only unstaged update made after the commit so the report can contain its actual hash without creating a second commit or rewriting history. All other remaining changes are preserved unrelated drawing/tag/audit work, including the four excluded shared-file hunks.

Remaining uncommitted files:

```text
 M api/main.py
 M desktop/src/App.tsx
 M desktop/src/api.ts
 M desktop/src/components/DiagramBarTags.tsx
 M desktop/src/components/tagText.ts
 M docs/maintenance/BASELINE_REPAIR_REPORT.md
 M experiments/draft/REVIEW_FINDINGS.md
 M experiments/draft/markaudit/approval.py
 M experiments/draft/markaudit/audit.py
 M experiments/draft/markaudit/page.py
 M experiments/draft/render_g35.py
 M vistadetail/tests/test_mark_anchors.py
 M web/bar_zones.py
 M web/diagram_gen.py
 M web/ink_anchors.py
 M web/pdf_gen.py
 M web/pdf_shopdrawings.py
?? desktop/src/components/tagPlacement.ts
?? docs/junction_correction_audit_2026-09-13.md
?? experiments/draft/SVG_DRAFTING_QUEUE.md
?? experiments/draft/draft/g5_splice.py
?? experiments/draft/markaudit/junction.py
?? experiments/draft/tests/test_g5_splice.py
?? vistadetail/tests/test_junction_approval.py
```

BASELINE COMMITTED LOCALLY — SAFE TO REVIEW FOR PUSH
