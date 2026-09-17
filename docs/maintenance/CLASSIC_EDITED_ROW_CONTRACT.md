# Classic edited-row evidence contract

Implemented locally 2026-09-15. No commit, push or deployment in this task.

## Focused audit: before

`App.tsx` calls `/api/generate`, which builds template parameters and calls the
deterministic calculator. `bar_row_to_dict` returned the rows, without a run ID,
input fingerprint or source row ID. The saved-job store upserts an input/summary
record by template/project/job number; that mutable ID is not a calculation revision.

`ReviewTable` holds a source Bar and editable display fields during a review.
Its grid allows mark, size, quantity, cut length, shape, bend type, A/B/C/D/G,
optional J/K/O, and notes edits, plus additions/deletions. There is no separate
Classic spacing column; spacing can appear in notes. E/F/R exist in the API but
are not grid columns. Reference and review flags are displayed/preserved rather
than ordinary grid edits. A saved review can hold original/corrected display
values, but does not establish an authoritative engine source.

On Done, the edited array replaced `result.bars`; the only engine-original copy
could disappear when the review component remounted. Quantity was rounded in
the client. Changed length text retained the old `length_in`; changed leg text
lost its numeric value. The main export sent those rows to `_export_rows`, which
rebuilt `BarRow` directly with coercions and client-supplied `source_rule` and
`review_flag`, bypassing source binding and engine bend/stock gates. Empty lists
fell back to generation. Input edits did not invalidate the existing result.
Recalculation usually replaced it, but there was no server run/revision check.
Positions/marks were insufficient identity; no correction capture ran on export.

There was also a separate Classic review button called “Export gold CSV” that
downloaded through the explicit PRO/import writer. It did not install gold, but
the label and separate path conflated a human edit with a curated expectation.

## Existing bank inspected

Classic's SQLite/Postgres `reviews` stores mutable review-session JSON;
`feedback.py` flattens those drafts for triage. Resaving carries curation by mark
and status. It is not an immutable correction-version system. Saved runs hold
inputs and totals, not complete engine predictions.

The companion PRO `src/correction_capture.py` uses append-only schema-v1 JSONL:
`prediction`, `correction`, and `confirmation`. Training-pair export joins a
correction to the latest prediction for a job/row key, not an exact Classic run.
The pipeline writes predictions automatically; Classic's export did not call
its correction or confirmation methods. Read-only local inspection found **56
prediction events, zero corrections, zero confirmations**, and no malformed
lines. The local Classic database contained one legacy review. These counts
describe this checkout's local data, not hosted production telemetry.

Neither bank was rewritten or migrated. The PRO bank's SHA-256 before/after is
`aac0c34bb983834be26d5928af8c3daa1ac9ecd1d77ce93654272ca75f51680f`.

## After: immutable source, validated overlay, export evidence

1. Generate persists a complete immutable source snapshot in the existing
   application database, then returns run/revision/version and per-row IDs.
2. The review grid preserves source identity and sends changed dimension text
   explicitly. Quantity is no longer rounded. Server validation is authoritative.
3. Classic CSV/PDF/XML/aSa/XLSX and the template-based cut-plan path resolve the
   submitted full row set against the caller-owned source, validate corrections,
   preserve original evidence and run the existing bend/stock gates.
4. Validated, nonempty deltas append correction events in a single transaction.
   Repeating an unchanged correction does not create another event.
5. After a file writer succeeds, an export record preserves ordered final rows,
   row trust states, job context, media type and the artifact SHA-256. The response
   includes `X-CNSTRUCT-Evidence-ID`; its record is available through the API.
   Cut-plan JSON carries `source_evidence` for its validated input schedule.

The additive `classic_evidence` table has the same `id/owner/kind/payload` schema
in the existing SQLite and Postgres migration manifests. This is a versioned
evidence extension, not a replacement for saved jobs or the review notebook.
Only INSERT/read operations are exposed. A unique primary key plus
`ON CONFLICT DO NOTHING` provides atomic idempotency; timestamp and first-capture
provenance survive repeats. Existing jobs, reviews and PRO JSONL entries remain
readable through their existing code. No historical original values are guessed.

## Trust states

| State | Meaning |
|---|---|
| `ENGINE_GENERATED` | Exact source values, with no explicit confirmation. Source-rule provenance remains available, including any existing curated CSV override origin. |
| `HUMAN_EDITED` | A structurally validated difference from the immutable source. Initially `UNREVIEWED`; not engineering approval. |
| `HUMAN_CONFIRMED` | A separate explicit confirmation of this exact source/corrected row version. Value origin still distinguishes an edited row from an unchanged source row. Review flags are not cleared. |
| `VERIFIED_GOLD` | A separate curated expectation. This API never grants it. Existing gold-file loading is not an automatic promotion path for new corrections. |

`source_rule` and `rule_mark` remain source-location keys because drawing/tag
lookup depends on them. They are **not** the trust state. API-layer
`ExportBarRow` carries run/row/correction IDs and trust state without changing
the engine's schema or its drawing lookup keys. Client trust labels cannot
grant confirmation, clear source review flags, or rewrite source keys.

## Binding and invalidation

- Run ID: fresh UUID for every generation, including identical-input reruns.
- Input revision: SHA-256 of canonical JSON containing resolved template name
  and exact submitted inputs. Input types and values matter; object key order
  does not. Snapshot also retains the parsed/defaulted source parameters and
  template version. Export uses those saved parameters.
- Engine version: SHA-256 manifest of actual engine Python files (including
  rules/templates) and override CSVs. Local uncommitted code is included; this
  is not a claim that a Git SHA alone reproduces configuration. A changed
  engine manifest requires regeneration/review.
- Row ID: SHA-256 of run ID, original occurrence ordinal and the complete
  original row. The ordinal distinguishes identical occurrences **inside that
  immutable run**; no matching occurs across runs. Source order is stored
  separately so canonical JSON sorting cannot reorder an untouched export.
- Foreign, absent, duplicate, added or removed row IDs reject the entire request
  with 422. Reordering is supported by identity. No partial corrections are
  captured when any submitted row fails validation.
- Changed request inputs/revision or a missing/other-user source fails closed.
  The UI discards its result/review edits on input change and clears them at
  recalculation. It never attaches A's edits to B's returned rows.

A historical run A can still be deliberately exported as A with its original
inputs and IDs while its engine version is valid. Creating B does not globally
revoke A for other tabs or jobs. Supplying A's IDs as B is rejected. This avoids
inventing a global “current job” lock in a multi-tab/concurrent application.

## Structural validation and correction semantics

`bar_row_from_dict` reuses the hardened gold-input parser for size, positive
integral quantity, finite positive length and optional finite nonnegative legs.
That parser's temporary gold label is discarded; parsing does not grant gold.
The boundary additionally checks required text, known shape representations,
control/surrogate characters, named leg keys and supported edit fields. Quantity
must fit JavaScript's exact integer range; combined length/quantity overflow is
rejected. Changed bent geometry requires a recognized bend type. Existing
bend-column and 60-foot stock checks retain/append review flags, as in the
engine; those checks flag rather than repair or certify engineering.

Raw `length_in` and leg `in` values are inches. `edit_fields.length` and named leg
edit fields carry review-grid dimension text: feet-inches, inches with a quote,
or a bare decimal-foot value. `5-3`, `5'-3"`, `63"` and `5.25` in a review text
field all mean 63 inches. Unsupported/malformed text rejects; blank optional
leg text clears that leg, while blank length rejects. Formatted display fields
alone are not the numeric API contract. Numeric equality does not create fake
deltas or split identities on `63` versus `63.0`.

Correction records contain schema version, stable ID, UTC timestamp, source
run/input/row IDs, template/inputs/version, complete original and corrected rows,
sorted changed fields, provenance (authenticated actor or explicit null, optional
self-reported editor), job context, `UNREVIEWED` state and `gold: false`.
Identity hashes source run + row + normalized corrected values; changing a
correction creates a new version, and reverting to a previously captured version
reuses its identity. An unchanged row produces neither correction nor confirmation.

Capture means **validated export intent**, so a correction can exist if the
subsequent writer fails. An `export` record is written only after the writer
succeeds; it proves the bytes were prepared, not that a browser saved or a shop
fabricated them. Final gate flags and trust metadata are preserved in that record.
Storage failure prevents the export response from being delivered successfully.
Malformed evidence records are skipped with a warning; a corrupt/missing source
rejects only dependent exports. Fingerprints and envelope checks detect damaged
source/delta records. This is application-level immutable evidence, not a
tamper-proof audit service against a database administrator.

## Confirmation and regression candidates

Authenticated callers can use:

```text
GET  /api/classic/candidates?reviewed=false
POST /api/classic/confirmations
     {"source_run_id":"…", "source_row_id":"…", "correction_id":"…"}
GET  /api/classic/candidates?reviewed=true
GET  /api/classic/evidence/{evidence_id}
```

Omit `correction_id` to explicitly confirm the unchanged source row. Confirmation
of one correction version never transfers to a different edit. Confirmation is
idempotent, separate evidence, and is not a requirement that another person
performed an engineering review.

The candidates endpoint is the simple deterministic listing/export utility:
its JSON includes original/expected values, provenance, input context and the
current review state. Save a reviewed response as a proposed fixture for human
assessment. A confirmed correction becomes `REGRESSION_CANDIDATE`; unreviewed
ones remain `AWAITING_REVIEW`. Both explicitly retain `gold: false`. A human must
assess the engineering expectation and deliberately author/install any gold or
regression test through the existing curated process. No training or gold writes
are performed. The Classic review CSV button now uses the bound Classic writer
and is no longer labelled gold.

## Limits and next infrastructure task

- Add/delete-row reconciliation is not implemented. Those operations can still
  be saved as legacy review drafts, but source-bound export rejects them.
- Legacy review Save remains a notebook/triage operation, not new validated
  evidence. New corrections are captured on validated export, not every keystroke
  or Done. The existing feedback dashboard and PRO JSONL consumer are not yet
  adapters for these versioned events; candidates are available through the API.
- No confirmation UI, peer-review policy, automatic regression installation,
  model training, global run revocation, bank retention/archive policy or hosted
  Postgres integration deployment is included. Existing stores' DB permissions
  and availability remain operational dependencies.
- CAD/IFC/GLB rebuild from engineering inputs and do not consume Classic edits.
  The explicit import/PRO export API and standalone fabrication-tag cut plan
  retain their own contracts. They are not represented as this source-bound path.
- Existing CSV columns omit E/F/R; the evidence preserves those dimensions, but
  this work does not redesign writers or certify every format's representational
  completeness. Customer PDFs do not gain internal trust labels.
- Drawing code, mark numbering, SVG experiments, formulas and the archived
  **29 output / 8 input-contract disagreements across 37 probes** are unchanged.

Next highest-value infrastructure task: a small explicit review/confirmation
view over these immutable correction versions, with source/expected comparison
and candidate download. It should establish reviewer workflow before connecting
legacy feedback or PRO events. That task has **not** been started.

## Validation

Focused tests cover A–P, real writer success/failure, owner isolation, shape/bend
gates, review-text units, version-specific confirmation and original source order.
Frontend tests exercise real review-grid transport and input-change invalidation.
Existing cut-plan tests now provide immutable source fixtures instead of assuming
the closed unbound-row bypass. Explicit export tests isolate the local history DB.
Final counts and concurrency checks are in the accompanying implementation report.
