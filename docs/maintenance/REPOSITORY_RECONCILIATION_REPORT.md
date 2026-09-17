# Repository reconciliation report — 2026-09-17

## 1. Starting HEAD

`b3ffb99178f998560d45d1df550e56e6663967a9`. Frozen before repository edits in `/tmp/cnstruct-recovery-20260917/`: full tracked/nonignored untracked file copies in `tree/`, SHA-256 manifest, status, branch, HEAD, log, unstaged/staged diffs and reflog. Earlier evidence inspected: `/tmp/cnstruct-review-ui-start/`, `/tmp/cnstruct-review-ui-interrupted/`, and the three maintenance contract/completion/interruption reports. No snapshot was applied.

## 2. Current branch

`main`; local status reports aligned with its existing `origin/main` tracking ref. No fetch or remote-state assertion. No commit, push, deployment or index mutation by this task.

## 3. Relevant Git timeline

- `7c59ee9`: New CNSTRUCT classic visual layout. Contains Slice #1, #1.5 and #2 reports, implementation and screenshots together.
- `405e55f`: shop drawing mark accuracy; `9c2c78e`: previous maintenance/docs checkpoint; `2641e6f`: app shop tags; `617c109`: approved drawing batch. These are not commits of the subsequent edited-row trust implementation.
- September 15 completed edited-row report explicitly records an uncommitted implementation.
- September 16 local reflog: `d1c8b1f` 19:34:52 favicon; `98c3f07` 19:35:53 mode tabs/readability; `93ab9f9` 19:36:11 gutter notes; `b3ffb99` 19:38:21 website favicon.
- September 17 11:31:51 reflog: `reset: moving to HEAD`, remaining at `b3ffb99`.
- Available `git log --all` has no entries for `api/classic_evidence.py`, mobile components or `useIsPhone.ts`. Completed B and new mobile work have no containing commit in the available refs.
- Existing stashes are dated September 2. One explicitly describes incomplete junction rebar3d recovery. They were inspected, never applied or dropped.

## 4. Cause and limits of reconstruction

The previous interruption report establishes observed disappearance/reappearance, but its claim that HEAD moved to b3ffb99 during that task is not established by its starting snapshot: it did not record a starting HEAD. The reflog dates b3ffb99 to the previous evening and records a same-HEAD reset during the interruption day. This is evidence of a concurrent worktree/index operation, not proof of a new commit replacing B. Reflog does not identify reset flags or the responsible session.

Current `web/rebar3d.py` is unmerged with `Updated upstream` / `Stashed changes` markers. This supports an unresolved stash-style restoration, but does not prove which stash was applied, when, or by whom. Stage blobs are preserved in the recovery directory:

- base: `05264b562712397ccb15fa52eaca1af52b46c0b5`
- stage 2: `70b7ea8347f4cb6fb76b1f3e24d2ddf305d68223`
- stage 3: `d4ce3c5bfc37197710d016e01995d74dba9ef4aa`

The tree is still changing concurrently: after the freeze, `App.tsx`, `MobileBarlist.tsx` and `mobile.css` changed, and `docs/junction_correction_audit_2026-09-13.md` appeared. This task made none of those changes. A live final state cannot be certified from the initial snapshot.

## 5. File/hunk ownership map

Classification identifies provenance, not engineering approval. Where attribution is not established it remains UNRESOLVED. Start/current patches are saved alongside the freeze; they include concurrent changes and are not safe patches to apply wholesale.

| Files | Set and hunk attribution |
|---|---|
| `api/classic_evidence.py`, `api/db.py`, `api/history.py`, `api/serializers.py` | B; byte-identical to pre-UI copies at comparison |
| `api/main.py` | B source-bound generation/export/evidence routes; D `origin` parameter/call and `classic_review` endpoint; prior drawing hunks are C |
| `desktop/src/api.ts` | B bound export transport; D review interfaces and two review/confirmation clients; prior diagram metadata is C |
| `desktop/src/types.ts`, `desktop/src/App.workspace.test.tsx` | B changes; byte-identical to pre-UI copies |
| `desktop/src/components/ReviewTable.evidence.test.tsx`, `desktop/src/lib/classicEvidence.ts`, `desktop/src/lib/classicEvidence.test.ts` | B; byte-identical to pre-UI copies |
| `desktop/src/components/ReviewTable.tsx` | B dimension transport, quantity validation transport, identity preservation, reviewed export callback; D comparison/validation/confirmation state and controls detailed below |
| `desktop/src/App.tsx` | B invalidation/bound exports/reviewed CSV; C phone shell/imports/navigation/sheets/swipes/Ray integration and existing diagram work; D engineBars/draft state, nonce lifecycle, review callbacks and status legend. Later concurrent edits are UNRESOLVED pending a stable comparison |
| `desktop/src/components/RayPanel.tsx` | C phone hideDock/openSignal/context props and rendering |
| `desktop/src/components/mobile/MobileBarlist.tsx`, `MobileJobsSheet.tsx`, `MobileMarkSheet.tsx` | C phone presentation; subsequent MobileBarlist edits not individually attributed |
| `desktop/src/lib/useIsPhone.ts`, `desktop/src/mobile.css` | C phone detection/styles; subsequent CSS edits not individually attributed |
| `desktop/src/components/DiagramBarTags.tsx`, `desktop/src/components/tagText.ts` | C pre-existing drawing/tag changes; byte-identical to pre-UI copies |
| `vistadetail/tests/test_classic_evidence.py`, `test_cut_plan.py`, `test_explicit_export_boundaries.py` | B evidence tests, bound fixtures and bank isolation; byte-identical to pre-UI copies |
| `vistadetail/tests/test_mark_anchors.py`, `test_junction_approval.py` | C drawing tests; byte-identical to pre-UI copies |
| `docs/ARCHITECTURE.md` | B trust-boundary documentation linkage |
| `docs/maintenance/CLASSIC_EDITED_ROW_CONTRACT.md`, `CLASSIC_EDITED_ROW_REPORT.md` | B; byte-identical to pre-UI copies |
| `docs/maintenance/CLASSIC_REVIEW_UI_INTERRUPTED.md` | D historical interruption evidence; retain as evidence |
| `experiments/draft/REVIEW_FINDINGS.md`, `SVG_DRAFTING_QUEUE.md`, `draft/g5_splice.py`, `markaudit/approval.py`, `markaudit/audit.py`, `markaudit/junction.py`, `markaudit/page.py`, `render_g35.py`, `tests/test_g5_splice.py` | C separate drafting/mark-audit work, outside interrupted UI's six-file scope; no claim these unvalidated engineering changes are approved |
| `web/bar_zones.py`, `web/diagram_gen.py`, `web/ink_anchors.py`, `web/pdf_gen.py`, `web/pdf_shopdrawings.py` | C separate drawing work; preserved, not adjudicated |
| `web/rebar3d.py` | UNRESOLVED competing drawing hunks/index stages; no winner selected |
| `docs/junction_correction_audit_2026-09-13.md` | UNRESOLVED new concurrent document; absent from freeze, untouched |

All A implementation is already committed; A is not a claim that every current shared-file hunk belongs to the visual redesign.

## 6. SET A: completed visual work

Both Slice #1 and #2 are contained in `7c59ee9`, rather than separate slice commits. Their reports and screenshots remain available. `98c3f07` subsequently changes App.css for tabs/readability. Current App.css equals the pre-UI snapshot; no interrupted redline CSS remains. No visual rollback attempted.

## 7. SET B: completed trust work

B is uncommitted, not a missing historical commit. Core module, schema declarations, serializer, types, tests and contract documents survive byte-for-byte. Shared API and frontend files retain B plus interrupted D and concurrent C. No duplicate module or duplicate B endpoint was found; repeated-looking review functions are D extensions, not a second evidence bank. Ordinary export is currently conflicted by D's incompatible call signature. The evidence module's removed D additions must not be mistaken for missing B.

## 8. SET C: mobile/concurrent work

Mobile components/hook/styles are untracked; App and RayPanel integrate them. C and B coexist in App: phone branches use the same result state while B retains run/revision-bound export and input invalidation. No wholesale old App restoration is safe, especially while live edits continue. Drawing/tag/audit work is preserved without modifying geometry, numbering, formulas or tests.

## 9. SET D: remaining interrupted UI hunks

| Hunk group | Classification | Future disposition, not performed |
|---|---|---|
| `_export_rows(origin=...)` and passing `origin` to `resolve` | CONFLICTS WITH CURRENT CONTRACT | Mechanically attributable D; remove with the interrupted endpoint for a stable pre-UI baseline, not by extending B now |
| `classic_review` endpoint | DEPENDENT ON MISSING TRUST CODE | Requires missing D resolver extension; quarantine/remove as D during stable reconciliation |
| API review types/client and confirmation client | SAFE BUT UNVALIDATED in isolation | Preserve evidence; re-evaluate when UI work is separately authorized |
| ReviewTable originalBars lookup, checked/busy/error/alive state, async validation/confirmation handlers and imports/props | DEPENDENT ON MISSING TRUST CODE | No working review service; do not expose as completed functionality |
| ReviewTable draft invalidation/currentBars, comparison section, confirmation buttons, add/delete guard, disabled inputs/buttons, draft wording and Done/export changes | SAFE BUT UNVALIDATED locally; dependent controls remain unusable end-to-end | Preserve evidence; remove only as attributed D in a stable tree, then reassess in future UI task |
| App engineBars/revisionNotice/hasReviewDraft, changed resultNonce lifecycle, showResult additions, callbacks, comparison/status legend | CONFLICTS WITH CURRENT CONTRACT | Calls review/confirmation functions without importing them; source lifecycle also needs stable C/B hunk analysis |
| D App.css redline block | OBSOLETE in live diff (already absent) | No removal required |
| D evidence-module origin extension and confirmation engine-version guard | OBSOLETE in live diff (already absent) | Do not restore as B; module matches pre-UI implementation |
| Any changes arriving after freeze in shared App | UNRESOLVED | Stable snapshot and owner coordination required |

These groups cover the surviving pre-UI-to-current changes in the six documented D files. Patches preserve exact lines; none were applied. The historical interruption report remains evidence, including its explicitly corrected timeline limitation above.

## 10. Unresolved hunks / stop condition

Four conflict regions in rebar3d involve junction run-fitting and rx/ry placement/comment/loop structure. Their ownership and intended merged result are not established. Resolving them would touch explicitly excluded drawing/geometry code. App is concurrently changing as well. The user's shared-hunk stop condition is met: recovery stops at reporting rather than guessing or modifying a moving shared tree.

## 11. Trust-contract matrix

PRESENT below means code is present, not a current passing integration result. Every guarantee routed through `_export_rows` is operationally CONFLICTED because its unsupported keyword is caught as TypeError and returned as 422 before resolution executes.

| Guarantee | Current status | Exact implementation/evidence |
|---|---|---|
| Immutable engine snapshot | PRESENT | `api/classic_evidence.py:snapshot`, `append`, `read`; `api/main.py:generate` |
| Validated corrections | CONFLICTED | `api/serializers.py:bar_row_from_dict`, `classic_evidence.resolve` exist; `_export_rows` signature mismatch blocks transport |
| Run identity binding | CONFLICTED | `resolve` owner-scoped source read; `GenerateRequest` and frontend export fields exist |
| Input revision binding | CONFLICTED | `resolve` compares source revision and digest(template, inputs) |
| Source row identity binding | CONFLICTED | `snapshot` run/ordinal/row digest; `resolve` source row lookup |
| Stale identity rejection | CONFLICTED | `resolve` revision/template/engine_version comparisons exist behind broken call |
| Missing identity rejection | CONFLICTED | `resolve` missing source and row-string/set checks |
| Foreign identity rejection | CONFLICTED | `read` owner filter; `resolve` complete row-set equality |
| Duplicate identity rejection | CONFLICTED | `resolve` set length check |
| Reorder preservation | CONFLICTED | `resolve` iterates submitted IDs and uses source dictionary; source row_order retained |
| Original/corrected persisted | CONFLICTED | `resolve` correction event original_row/corrected_row; transport prevents capture |
| Changed fields persisted | CONFLICTED | `resolve` sorted value delta; `read` verifies delta |
| Timestamp/provenance persisted | CONFLICTED | `event` UTC timestamp; `resolve` actor/editor/origin; `append` preserves first insert |
| Repeat export idempotency | CONFLICTED | correction digest and `append` ON CONFLICT DO NOTHING; exports currently blocked |
| Classic correction bank connected | PARTIAL | `db.py`/`history.py` additive table declarations and module connection exist; correction export path broken |
| Existing PRO reviews/bank preserved | PRESENT at inspected code/data boundary | Separate store; PRO bank hash still matches historical value below; no migration/writes by recovery |
| Reviewed candidate API | PRESENT | `api/main.py:classic_candidates`, `classic_evidence.candidates(reviewed)` |
| Explicit confirmation | PRESENT | `api/main.py:classic_confirm`, `classic_evidence.confirm`; exact source/correction binding; no completed frontend confirmation integration |
| No automatic gold promotion | PRESENT | `resolve`, `confirm`, `candidates` explicitly gold=False; no gold writer added |
| Added/deleted rows reject export | CONFLICTED | `resolve` full-set check present; D UI structural guard exists, but current export fails earlier for all requests |
| Frontend input invalidation | PARTIAL | App uses `sameClassicInputs` and clears result/review; D nonce/original-row state and live C edits unvalidated |
| Successful export artifact evidence | CONFLICTED | `_record_classic_export` invoked by CSV/PDF/XML/aSa/XLSX/cut-plan writers, unreachable via broken resolver call |

No missing B module is established. Missing D resolver support is not permission to implement the interrupted feature. Confirmation engine-version checking absent here was D, not part of the original B function. Source keys/rule marks are retained by ExportBarRow for drawing lookup.

## 12. Frontend/backend contract

B source-run/input-revision/row IDs and reviewed CSV transport remain present. D's `/api/classic/review` is present but cannot call the current resolver. App references `reviewClassicRows` and `confirmClassicCorrection` without imports. D style definitions are absent. This is an inconsistent partial reapplication, not a usable review flow. No evidence of a replacement correction-ID algorithm was found; server remains the ID authority. That does not make the integration operational.

## 13. Mechanically restored

None. The stable-snapshot and shared-hunk stop conditions prevent safe live restoration. Core B files already match their pre-UI copies.

## 14. Interrupted changes removed

None by this recovery. Clear D provenance is recorded for a later stable surgical removal; no product decision or UI continuation performed.

## 15. Concurrent changes preserved

All application, mobile, drawing, tag, engineering and evidence files left untouched. No engine vendoring or parity normalization. Historical 29 output disagreements / 8 input-contract disagreements / 37 probes remain evidence only; no winner selected and no fresh parity pass claimed.

PRO bank read-only SHA-256 matches the prior report: `aac0c34bb983834be26d5928af8c3daa1ac9ecd1d77ce93654272ca75f51680f`. No Classic/PRO bank writes or migrations performed. Existing Classic database contents were not re-counted; no stronger claim about other sessions' database activity is made.

## 16. Exact files modified by this recovery

Only `docs/maintenance/REPOSITORY_RECONCILIATION_REPORT.md` (new). Recovery evidence written under `/tmp/cnstruct-recovery-20260917/`. No code, test, index, bank or settings modifications.

## 17. Git status after recovery

Observed status is reproduced below. It is a timestamped observation, not a lock against the ongoing concurrent editor.

```text
 M api/db.py
 M api/history.py
 M api/main.py
 M api/serializers.py
 M desktop/src/App.tsx
 M desktop/src/App.workspace.test.tsx
 M desktop/src/api.ts
 M desktop/src/components/DiagramBarTags.tsx
 M desktop/src/components/RayPanel.tsx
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
UU web/rebar3d.py
?? api/classic_evidence.py
?? desktop/src/components/ReviewTable.evidence.test.tsx
?? desktop/src/components/mobile/
?? desktop/src/lib/classicEvidence.test.ts
?? desktop/src/lib/classicEvidence.ts
?? desktop/src/lib/useIsPhone.ts
?? desktop/src/mobile.css
?? docs/junction_correction_audit_2026-09-13.md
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

## 18. Test results

No recovered coherent baseline exists, so the requested regression gate has not been reached. Focused trust, Classic/SVG/parity, PRO and frontend suites were NOT RUN by this recovery after the stop condition. Historical 168; 1741 passed/36 skipped; 1340 passed/10 skipped; 304 frontend are references only, not current results. The interrupted 25 passed/2 failed is also historical.

Read-only Python compile of rebar3d text failed: SyntaxError at line 471 (conflict marker). `git diff --check` exited 2, reporting 12 leftover marker lines across four conflict regions (471/479/487, 516/518/524, 580/582/586, 593/595/599). No formulas or assertions changed to force old counts.

## 19. Typecheck/build

Not run against this incoherent, concurrently changing tree. Static inspection proves the two unimported review API function references in App; the prior interrupted typecheck failure is not claimed as a new run. Production build is not certified. No screenshots required or taken for this recovery; no visual implementation performed.

## 20. Safe continuation decision

The repository is not ready for review-UI development. The smallest immediate prerequisite is a stable worktree handoff: pause concurrent shared-file editing and have the drawing owner resolve the existing `web/rebar3d.py` index conflict. Then remove the proven D API/frontend hunks while preserving B/C, resolve any new shared hunks, and run the requested regression/typecheck/build gates. No new feature or engineering decision is needed to explain the current export failure. This report does not authorize or perform those stopped mutations.

NOT READY TO RESUME REVIEW UI
