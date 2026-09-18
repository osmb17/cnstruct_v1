# Classic correction review and confirmation UI

Date: 2026-09-17. Worktree: `/Users/osmb/VistaSteel/RebarGenerator-review`.
Branch: `worktree/classic-review`; baseline and final HEAD: `2a5a60f7b9242fc9af8e9f5c1e56a741c82509f0`.
Initial working tree was clean. Changes remain unstaged and uncommitted. No push, merge or deployment.

## A. Existing architecture

Extended the existing `ReviewTable` inside Classic's fabrication workspace. It already owns editable draft rows, legacy review saving and reviewed CSV export. `App` owns generation, input invalidation, drawing selection and the normal schedule. Reused these surfaces; no additional editor, navigation, database or identity system.

## B. Existing trust APIs

Used `POST /api/export/csv`, its `X-CNSTRUCT-Evidence-ID` receipt header, `GET /api/classic/evidence/{id}`, `GET /api/classic/candidates`, `POST /api/classic/confirmations`, and `GET /api/classic/candidates?reviewed=true`. No backend production changes or new endpoints.

The existing contract captures validated corrections through export. Consequently **Check corrections prepares a real CSV export**, consumes its bytes without downloading them, then reads its durable receipt and candidates. UI copy states this side effect. It does not record confirmation. Existing backend provenance remains `classic_validated_export`.

## C. UI implemented

The existing review editor now includes a compact detailer-corrections section with Check corrections, source-linked correction entries, engine/detailer changed-value comparisons, explicit Confirm correction and reviewed-candidate download. Existing Save review, Done and Export reviewed CSV remain. Header Export is disabled during review to prevent exporting the older normal schedule instead of the visible draft; Done restores normal export choices. Existing validation flags are displayed.

## D. Editable fields

Retained existing mark, size, quantity, length, shape, bend number, A/B/C/D/G, optional J/K/O, and notes editing. The server remains the authority on which combinations are supported. No new spacing fields or engineering rules. Comparison dimensions explicitly use inches; the existing grid retains its formatted dimensions.

## E. Source identity

Bound receipts/candidates to source run, input revision, source row and correction IDs. Reject missing/foreign/mismatched receipt identities and duplicate/incomplete receipt row sets. Drawing selection resolves a source ID into the current result's selection index; that index is not correction identity. New source results remount review; ordinary reviewed-result updates do not invent new runs.

## F. Engine versus detailer

Comparison uses server candidate `original_row` and `corrected_row`, not an independent frontend snapshot or mark-based match. Draft editing is distinguished from checked correction evidence.

## G. Changed fields

Render only the backend's `changed_fields`, with original and corrected values beside each other. Unchanged values remain in the surrounding schedule. No client canonical-difference algorithm.

## H. Visual states

Normal engine rows, corrected rows needing review and confirmed corrections use existing schedule review-state support with restrained redline/gray styling scoped to Classic. The editable grid retains its existing field-edit indication. No drawing, tag, carousel, split preference or BendDiagram implementation changed.

## I. Confirmation semantics

Only the deliberate Confirm correction action invokes confirmation. Immediately before confirming, revalidate the current draft through the export boundary and require the exact correction/run/revision/row identity. Verify the returned confirmation and reread the reviewed candidate before showing confirmed. Editing, selecting, opening Review, checking or exporting never implies confirmation. Subsequent edits clear the displayed checked/confirmed projection; failures clear trusted UI state and show an error. Requests are aborted when review unmounts.

## J. Candidates

Download reviewed candidates serializes only server-returned reviewed versions from the current checked schedule. It does not create another candidate store or curate anything.

## K. Confirmation is not gold

UI says a reviewed candidate is not verified gold and curation is separate. API checks require `gold: false`; frontend and real API tests assert this distinction. No promotion/training action exists.

## L. Input revision invalidation

Changing geometry/configuration retains the existing result invalidation and now displays an explanatory notice when corrections/draft edits existed. Generation B does not inherit A's corrections. Tests cover the App transition and rejection of A's correction identity against B. Unmount aborts pending UI work; the server remains the final identity guard.

## M. Reordering

Receipt row IDs and correction IDs drive association, not position or displayed mark. Frontend and API workflow tests reorder multiple corrected rows and verify original/corrected values and confirmation remain attached to their source identities.

## N. Added/deleted rows

Retained the safe limitation: checking, confirming and reviewed export are blocked for a changed source-row set, with a reconciliation explanation. Legacy draft saving remains available. The existing backend full-set validation remains unchanged. No IDs or heuristic matches are invented.

## O. Repeated actions

Real endpoint composition tests repeat export and confirmation: two corrected rows remain two correction events; repeated confirmation returns the same confirmation ID and leaves one confirmation. UI disables the already-confirmed action. New edits require another check and confirmation of the resulting exact version.

## P. Bank preservation

No migrations, destructive operations, historical rewrites or normalization. Tests use temporary databases. Browser proof used `/tmp/cnstruct-review-confirmation/visual-history.db` with remote database access disabled. Production bank preservation is based on isolation and unchanged persistence implementation, not a claimed before/after hash of every bank. The inspected PRO bank hash remained `aac0c34bb983834be26d5928af8c3daa1ac9ecd1d77ce93654272ca75f51680f`.

## Q. PRO safety

No PRO source or semantics changed. Classic CSS is scoped; no shared BarlistTable/BendDiagram implementation edits. PRO regression: 1340 passed, 10 skipped. All baseline tracked file hashes outside the five listed frontend modifications remained unchanged, including backend, engine, drawing and parity evidence. The 29 output disagreements, 8 input-contract disagreements and 37 probes remain evidence only; neither engine was chosen as correct.

## R. Tests added

- `desktop/src/api.classicReview.test.ts`: 8 tests covering endpoint composition, authoritative identity/receipt validation, confirmation and foreign receipt rejection.
- `desktop/src/components/ReviewTable.confirmation.test.tsx`: 11 tests covering untouched rows, one/multiple fields, multiple/reordered rows, deliberate confirmation, later edits, stale/different correction versions, structural edits, aborts and failure states.
- `desktop/src/App.workspace.test.tsx`: added stale-notice assertion to existing input-change workflow.
- `vistadetail/tests/test_classic_review_workflow.py`: 2 tests composing real generation/export/evidence/candidate/confirmation endpoints, unchanged rows, reorder, repeated actions, gold false and new-run rejection. Existing trust tests were not rewritten.

## S. Exact results

| Gate | Result |
| --- | --- |
| Focused trust/export, including new API composition tests | 171 passed |
| Focused frontend (five files) | 48 passed |
| Full frontend | 323 passed |
| Classic + SVG + parity | 1737 passed, 36 skipped |
| Drawing (`TestRebar3D`, mark anchors) | 64 passed |
| PRO | 1340 passed, 10 skipped |
| TypeScript typecheck | Passed |
| Production frontend build | Passed |
| `git diff --check` | Passed |

Zero test failures. Focused tests overlap full suites and should not be summed. Main commands: `python -m pytest vistadetail/tests experiments/draft/tests tools/tests -q -ra`, `npx vitest run`, `npx tsc -b`, `npm run build`; PRO ran in its existing environment. Logs are under `/tmp/cnstruct-review-confirmation/` (local, not committed).

Count reconciliation: this clean committed worktree had 1735 Classic/SVG/parity tests before these two additions, not the historical dirty-MAIN 1742. Seven uncommitted drawing tests from that earlier reference are absent: six junction approval tests and one G5 splice test. Drawing therefore has 64 rather than 70. They were not migrated here. Frontend increased 304 → 323 through 19 new tests; focused backend increased 169 → 171. No formula or test manipulation was used to recover historical counts. Build retains its existing large-chunk warning; Python suites emit existing warnings.

## T. Visual proof

Captured actual Chrome against the local frontend and real isolated backend, not mocked screenshot data. G2 is primary; Flat Slab is the non-G2 check. Multi-field proof uses supported length/quantity changes. BendDiagram proof shows corrected mark 600 selected and its existing diagram expanded.

- [01-normal-detailing.png](../screenshots/classic-review-confirmation/01-normal-detailing.png)
- [02-corrected-row.png](../screenshots/classic-review-confirmation/02-corrected-row.png)
- [03-engine-detailer-review.png](../screenshots/classic-review-confirmation/03-engine-detailer-review.png)
- [04-changed-fields.png](../screenshots/classic-review-confirmation/04-changed-fields.png)
- [05-confirmed-correction.png](../screenshots/classic-review-confirmation/05-confirmed-correction.png)
- [06-multiple-corrections.png](../screenshots/classic-review-confirmation/06-multiple-corrections.png)
- [07-stale-invalidated.png](../screenshots/classic-review-confirmation/07-stale-invalidated.png)
- [08-bend-diagram.png](../screenshots/classic-review-confirmation/08-bend-diagram.png)
- [09-flat-slab-review.png](../screenshots/classic-review-confirmation/09-flat-slab-review.png)
- [10-unsupported-bend-edit-rejected.png](../screenshots/classic-review-confirmation/10-unsupported-bend-edit-rejected.png)
- [responsive-metrics.json](../screenshots/classic-review-confirmation/responsive-metrics.json)
- [review-1024-schedule.png](../screenshots/classic-review-confirmation/review-1024-schedule.png)
- [review-1024.png](../screenshots/classic-review-confirmation/review-1024.png)
- [review-1280.png](../screenshots/classic-review-confirmation/review-1280.png)
- [review-1512.png](../screenshots/classic-review-confirmation/review-1512.png)
- [review-1600.png](../screenshots/classic-review-confirmation/review-1600.png)

Widths 1600/1512/1280/1024 were inspected. Page width equaled viewport width at each. Drawing widths: 874.5, 826.09375, 698.5 and 1024 respectively; 1024 uses the existing stacked layout. Its separate schedule screenshot shows review below the drawing. A/B/C/D/G remain present, header cells remain sticky, Export and Ray remain present. Review footer reserves clearance for Ray. Metrics document actual DOM measurements, not a mobile redesign or exhaustive interaction certification.

## U. Exact files changed

Modified tracked files:

- `desktop/src/App.css`
- `desktop/src/App.tsx`
- `desktop/src/App.workspace.test.tsx`
- `desktop/src/api.ts`
- `desktop/src/components/ReviewTable.tsx`

New source/test/documentation files:

- `desktop/src/api.classicReview.test.ts`
- `desktop/src/components/ReviewTable.confirmation.test.tsx`
- `vistadetail/tests/test_classic_review_workflow.py`
- `docs/maintenance/CLASSIC_REVIEW_CONFIRMATION_UI_REPORT.md`

New evidence files are individually listed in T (15 PNGs and one metrics JSON). No other source files changed. Locked dependencies installed only in this worktree; no dependency manifest/lock changes.

## V. Limitations

- Checking prepares durable export evidence even if no file is downloaded; this is the existing capture contract, clearly stated in the UI.
- This surface reviews the current source run. It is not a historical correction browser or reconciliation tool.
- Some G2 rows display an inferred bend number while their stored bend type is empty. Editing a leg can therefore hit the existing recognized-bend validation gate. The rejection is preserved and pictured; no bend identity or engineering values were guessed to bypass it.
- Added/deleted rows still require future explicit reconciliation.
- Confirmation records human review of exact data, not engineering certification. Unchanged drawing rendering does not recalculate geometry from edited fabrication values.
- Candidate download is evidence for later intentional curation, never automatic gold.

## W. Next smallest slice

Human review of this isolated diff and screenshot proof first. If authorized afterward, a bounded read-only way to reopen persisted correction/confirmation evidence for a historical run would be the next slice. Do not start historical reconciliation, bend-contract changes or gold promotion as part of this task.

Final Git state and tracked diff statistics follow. `git diff --stat` excludes the untracked tests, report and screenshots listed above.

```text
 M desktop/src/App.css
 M desktop/src/App.tsx
 M desktop/src/App.workspace.test.tsx
 M desktop/src/api.ts
 M desktop/src/components/ReviewTable.tsx
?? desktop/src/api.classicReview.test.ts
?? desktop/src/components/ReviewTable.confirmation.test.tsx
?? docs/maintenance/CLASSIC_REVIEW_CONFIRMATION_UI_REPORT.md
?? docs/screenshots/classic-review-confirmation/
?? vistadetail/tests/test_classic_review_workflow.py
```

```text
 desktop/src/App.css                    |  32 ++++++++
 desktop/src/App.tsx                    |  34 +++++++--
 desktop/src/App.workspace.test.tsx     |   1 +
 desktop/src/api.ts                     |  88 ++++++++++++++++++++++
 desktop/src/components/ReviewTable.tsx | 134 ++++++++++++++++++++++++++++++---
 5 files changed, 272 insertions(+), 17 deletions(-)
```

Index empty. No commit, push, merge or deployment.

CLASSIC REVIEW UI READY FOR HUMAN REVIEW
