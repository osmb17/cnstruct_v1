# Classic edited-row implementation report — 2026-09-15

Implemented and tested locally. **No commit, staging, push or deployment.**
HEAD remains `617c109`. The [contract](CLASSIC_EDITED_ROW_CONTRACT.md) contains
the detailed audit, API examples, invariants and limitations.

## 1. Architecture before

Classic's review grid replaced the on-screen bar array. `_export_rows` accepted
unbound JSON through `bar_row_from_dict`, including source labels and flags.
No authoritative original or input revision was required; bend/stock gates and
correction capture were bypassed. Changed dimension display text could disagree
with the exported raw numbers. The separate review “gold CSV” button used the
generic explicit-bar exporter.

## 2. Architecture after

Generate → immutable source snapshot → source-preserving review draft → bound
structural validation → original/corrected correction evidence → existing gates
and writer → final-row/byte-hash export evidence. Both Classic export buttons
now use this path. The existing SQLite/Postgres stores gain one additive evidence
table; saved-job and legacy review semantics remain separate.

## 3. Trust contract

`ENGINE_GENERATED` means unchanged source values, not implicit human approval.
`HUMAN_EDITED` records an unreviewed structural correction. `HUMAN_CONFIRMED`
requires a separate explicit event for the exact row version and retains its
value origin. A reviewed regression candidate still has `gold: false`.
`VERIFIED_GOLD` can only result from a separate curated process; no such promotion
or training occurs here. Source rule/mark keys remain intact for drawing lookup.

## 4. Source binding

Each generation has a fresh UUID and canonical input SHA-256. The snapshot
retains exact original rows, original order, parsed source parameters, template
version and an engine/override-file manifest hash. Row IDs hash the run, original
occurrence and complete source row; they are not cross-run mark/index matching.
All reads and writes are owner-scoped on hosted routes.

## 5. Invalidation

Changed inputs, a different run's row IDs, changed engine files or unavailable
source evidence reject export with 422 and require regeneration/review. The UI
clears results/edits on input change and recalculation. Missing, added, duplicated
or deleted row identities reject the full set. Reordered schedules remain bound
by source ID. A historical run is still exportable explicitly as itself; there
is no global multi-tab revocation policy.

## 6. Correction events

Schema-v1 events retain source run/input/row identities, UTC timestamp,
template/context/version, complete original/corrected rows, changed fields,
authenticated actor or null, optional claimed editor, review state and `gold:
false`. A content-derived correction ID plus a database unique key makes
repeated format exports idempotent. Invalid batches create no partial corrections.
Existing records are not rewritten. Malformed source/delta records are detected
and skipped; dependent exports fail closed without poisoning unrelated runs.

## 7. Correction bank

Classic validated export intent now appends actual correction events. File
export evidence is recorded only after the writer succeeds. A failed writer may
leave a valid correction, but cannot claim a successful artifact.

The existing local PRO JSONL bank still has 56 predictions and no correction or
confirmation events; its SHA-256 is unchanged. The local Classic database's
legacy entries are also preserved. Legacy review Save remains a draft/triage
operation; new evidence is not yet adapted into the old feedback dashboard or
PRO's latest-prediction pairing mechanism. No destructive migration occurred.

## 8. Regression candidates

`GET /api/classic/candidates?reviewed=false` lists pending corrections.
`POST /api/classic/confirmations` confirms a specified source/correction version.
`GET /api/classic/candidates?reviewed=true` exports reviewed candidate JSON with
original/expected rows, inputs and provenance for human assessment. Nothing is
installed into gold CSVs or a regression suite automatically.

## 9. Tests added

62 new backend cases cover A–P, source order, owner isolation, real export
writers, writer failure, shape/bend/number/control validation, quantity precision,
unit transport, missing/corrupt sources and engine-version invalidation.
Four new frontend tests cover input equality, review-grid dimension/quantity
transport, unchanged rows and the actual A-edit → input-change → B-export flow.
Existing cut-plan tests now bind their fixtures to source evidence; explicit
export tests isolate the local bank.

## 10. Final test results

| Check | Result |
|---|---|
| Focused evidence/export/store/cut-plan tests | **168 passed**, zero failures |
| Classic/API + SVG + parity (`vistadetail/tests experiments/draft/tests tools/tests`) | **1741 passed, 36 skipped**, zero failures |
| Companion PRO + vendored engine (`.venv/bin/python -m pytest -q -ra`) | **1340 passed, 10 skipped**, zero failures |
| Full frontend (`npm test`) | **304 passed**, zero failures |
| Production frontend build (`npm run build`) | Passed, including TypeScript checks |
| Diff whitespace check | Passed |

Classic tests used `/tmp/cnstruct-backend-venv/bin/python`, the complete Python
3.11 maintenance environment. The 1741 total includes 62 new task cases and
seven additional tests already present in the concurrent drawing work compared
with the accepted 1672 baseline. No formulas were changed to obtain counts.
There are no unresolved task-caused or concurrent test failures. Existing
deprecation warnings remain; the frontend build reports its large-chunk warning.
Hosted Postgres was not deployed or integration-tested against a live server.

Local logs:

```text
/tmp/cnstruct-edited-row-focused-tests.log
/tmp/cnstruct-edited-row-final-classic-tests.log
/tmp/cnstruct-edited-row-pro-full-tests.log
/tmp/cnstruct-edited-row-frontend-tests.log
/tmp/cnstruct-edited-row-frontend-build.log
```

## 11. Files changed by this task

```text
api/classic_evidence.py                              new
api/db.py
api/history.py
api/main.py                                         shared; drawing hunk preserved
api/serializers.py
desktop/src/App.tsx                                 shared; drawing hunks preserved
desktop/src/App.workspace.test.tsx
desktop/src/api.ts                                  shared; drawing type preserved
desktop/src/components/ReviewTable.tsx
desktop/src/components/ReviewTable.evidence.test.tsx new
desktop/src/lib/classicEvidence.ts                   new
desktop/src/lib/classicEvidence.test.ts              new
desktop/src/types.ts
vistadetail/tests/test_classic_evidence.py            new
vistadetail/tests/test_cut_plan.py
vistadetail/tests/test_explicit_export_boundaries.py
docs/ARCHITECTURE.md
docs/maintenance/CLASSIC_EDITED_ROW_CONTRACT.md        new
docs/maintenance/CLASSIC_EDITED_ROW_REPORT.md          new
```

All these changes remain unstaged/uncommitted for inspection.

## 12. Drawing safety and concurrent changes

No drawing geometry, mark numbering, leaders, tags, SVG or approval-gallery code
was intentionally modified. All exclusive concurrent files match their starting
SHA-256 hashes. The existing `bar_zones_all` additions in shared `api/main.py`,
`App.tsx` and `api.ts` remain present. Rule/mark keys survive review edits and
export; no “human edit” label replaces the keys used by drawing lookup.

Concurrent modified/untracked files intentionally left intact:

```text
desktop/src/components/DiagramBarTags.tsx
desktop/src/components/tagText.ts
experiments/draft/REVIEW_FINDINGS.md
experiments/draft/markaudit/approval.py
experiments/draft/markaudit/audit.py
experiments/draft/markaudit/page.py
experiments/draft/render_g35.py
experiments/draft/SVG_DRAFTING_QUEUE.md              untracked
experiments/draft/draft/g5_splice.py                untracked
experiments/draft/markaudit/junction.py             untracked
experiments/draft/tests/test_g5_splice.py           untracked
vistadetail/tests/test_mark_anchors.py
vistadetail/tests/test_junction_approval.py         untracked
web/bar_zones.py
web/diagram_gen.py
web/ink_anchors.py
web/pdf_gen.py
web/pdf_shopdrawings.py
```

## 13. Engineering safety

`vistadetail/engine` has no diff, including `calculator.py`. No quantities,
cut-length formulas, family engineering rules or engine vendoring were changed.
The archived parity JSON matches HEAD exactly: **29 output disagreements,
8 input-contract disagreements, 37 probes**. Neither engine was selected as
correct; disagreements remain evidence for a future task.

## 14. Remaining risks and limitations

Added/deleted rows require a future explicit reconciliation contract. Review
drafts and explanatory notes remain in the legacy notebook until a validated
export is captured. Confirmation/candidate APIs do not yet have a dedicated UI
or independent engineering-review policy. CAD/IFC/GLB remain input-driven; this
work does not certify edited drawings or redesign export formats. Legacy CSV
omissions of E/F/R are unchanged, although the evidence retains those values.
Storage is append-only through this application API, not administrator-tamper-proof.
Retention, broader feedback/PRO adapters and live hosted-DB validation remain future
work. See the contract for detailed semantics.

## 15. Next highest-value infrastructure task

Build a small explicit review/confirmation view over immutable correction
versions, including original/expected comparison and candidate download. Establish
that review workflow before adapting legacy feedback or PRO into it.

That next task was not started. No commit, push or deployment was performed.
