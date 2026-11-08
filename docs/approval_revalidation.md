# Approvals across an engine release (CL-53, 2026-11-06)

`api/classic_evidence.engine_version()` fingerprints every file under
`vistadetail/engine/` plus `vistadetail/overrides/*.csv`. Before this change any
engine edit (for example PR #18, which only reorders the Junction barlist) made
every approval in every template `engine_changed` and blocked its export.

## Rule

When the fingerprint of an approval's engine run differs from the running
engine, `classic_evidence.revalidate()` re-runs **that structure** on the
current engine: the same template, the stored inputs, `_build_params`, then
`generate_barlist(call_ai=False)`. The approval stays `current` only if all of
these are identical to the stored engine run:

- the template version,
- the parsed parameters,
- every row, in order, every field: mark, size, qty, length, shape, bend type,
  all legs, notes, ref, review flag, source rule and rule mark (and the row
  field set itself, so a new `BarRow` field also counts as a change).

Each structure is checked on its own inputs. Nothing is inferred from other
structures or from sample cases. The approval and source records are never
modified. The check is recorded as an append-only `revalidation` event (outcome
`unchanged`, `changed` or `not_checkable`, plus the first difference). Nothing
reads those events to decide anything: every decision is a fresh re-run.
Revalidated reopens return `approved.revalidated`, and exports carry
`revalidation_id` in their `validated_export` evidence.

## When re-approval is still required

`engine_changed` (reopen) / "Source engine version changed" (export) whenever:

1. any row differs in any field, or rows are added, removed or reordered;
2. the template version changed;
3. the stored inputs now parse to different parameters;
4. the engine run cannot be re-made: the template is no longer registered
   under its name, the run has no stored parameters, or the re-run raises;
5. the approval's engine fingerprint differs from its own engine run's;
6. the check could not be recorded;
7. the switch `CLASSIC_APPROVAL_REVALIDATION=off` is set (the strict
   fingerprint-only rule, exactly as before).

What an approval does **not** bind, before or after this change: code that
presents approved rows (CSV/PDF/aSa writers, `fmt_inches`/`to_row`, drawings,
job-wide marks, cut plans). Those run on the approved rows with the current
code at every export and are covered by their own tests. `web/` changes never
invalidated approvals, and re-approving would show the detailer the same rows.

Not changed: the frontend's restored-draft check (`App.tsx` `validateRestored`)
still treats any fingerprint change as invalid for unapproved local drafts.

## Rollback

No record format changes and no migration. Code without this check ignores
`revalidation` events and applies the strict rule again, so rolling back
re-blocks carried-forward approvals and nothing else. Setting the switch to
`off` has the same effect without a deploy. Reverting an engine PR while
keeping this check works in both directions (only the structures whose rows
differ need re-approval).

Measured on a local merge with PR #18: 27 approved structures (every template's
defaults that can be approved, plus Dane's 9-14 junction). 25 stayed current
and exported. The 2 Junction approvals required re-approval. With the switch
off, all 27 required it.

Tests: `vistadetail/tests/test_classic_revalidation.py`.
