# Classic correction-review UI — interrupted 2026-09-17

**Status: incomplete; stopped under the user's concurrency stop condition.**
No commit, push, deployment, schema migration, gold promotion, or model call was
performed by this task. Do not interpret the earlier edited-row report's green
test counts as validation of the current worktree or this UI slice.

## Blocking evidence

At task start the worktree contained the completed, uncommitted source-bound
export implementation and concurrent drawing changes. Starting status, the full
diff, file hashes, and source copies were recorded under:

`/tmp/cnstruct-review-ui-start/`

While implementation was in progress, HEAD changed to `b3ffb99` (following
`d1c8b1f`, `98c3f07`, and `93ab9f9`). Tracked API, types and review files were
replaced: `/api/classic/confirmations` and the source-bound export code disappeared,
and ReviewTable again contained the old `Export gold CSV` path. New mobile files
appeared. Subsequent observations showed the earlier uncommitted work being
partly reapplied, including some of this task's in-progress hunks. The tool output
establishes changing files; it does not establish which external command or
session performed the changes.

This made the running frontend and backend disagree about the contract and
prevented reliable isolation. Implementation stopped rather than recreating or
overwriting the other session's work.

## A–J. Architecture and intended bounded change

A. Existing ReviewTable is the Classic editor. The completed source-bound export
   resolver and append-only evidence store were inspected directly, alongside
   the contract/report and PRO's review request pattern.
B. Drafted an extension of that same surface: engine/detailer comparison,
   validation, then per-correction explicit confirmation. It is **not completed**.
C. Intended fields remain the existing mark, size, quantity, length, shape, bend
   type, A/B/C/D/G, optional J/K/O and notes. No engineering fields were invented.
D. Drafted restrained redline/gray schedule states using existing review-status
   props; no BendDiagram or tag-placement implementation was edited.
E. A small pre-export review endpoint was drafted around the existing resolver,
   followed by the existing explicit confirmation endpoint. No frontend-derived
   correction IDs or alternate store were introduced.
F. Drafted original-row retention and a visible input-invalidation notice. These
   changes are not validated against the now-changing worktree.
G. Drafted an explicit add/delete reconciliation warning and disabled confirmation
   and export for that state; no new row identities or heuristic matching.
H. Intended candidate behavior uses existing confirmation/candidate semantics.
I. No gold-writing or training path was added; confirmation remains distinct.
J. No migration or deliberate writes to the actual Classic/PRO banks were run.
   No current bank-preservation claim relies on tests that were not completed.

## K–M. Tests and visual evidence

- No new tests were completed before the stop.
- The interrupted frontend run reported **25 passed, 2 failed**. The failures
  were the existing edited-row evidence tests expecting `Export reviewed CSV`
  while the concurrently replaced component rendered `Export gold CSV`.
- Typecheck reported missing source-run/trust types, missing client functions and
  incompatible review props during the inconsistent intermediate state.
- A baseline lint run was captured, but no valid before/after comparison was
  completed. Logs: `/tmp/cnstruct-review-ui-lint-before.json` and
  `/tmp/cnstruct-review-ui-focused-front.log`.
- Backend, Classic/SVG/parity, PRO, final frontend/build and final lint gates
  were **not completed for this task**. No green regression claim is made.
- No screenshots were captured. Browser preparation was limited to checking
  available local browser tooling.

## N–O. Exact task scope and concurrency handling

Implementation edits were attempted in exactly these six files:

```text
api/main.py
api/classic_evidence.py
desktop/src/api.ts
desktop/src/components/ReviewTable.tsx
desktop/src/App.tsx
desktop/src/App.css
```

This report is the seventh task-authored file. Other modified/untracked files
belong to the starting worktree or concurrent work and were not intentionally
edited by this task. In particular, no engine, drawing, SVG, PRO, database
schema, or existing bank file was intentionally changed.

Before cleanup, surviving partial files and patches were saved to:

`/tmp/cnstruct-review-ui-interrupted/`

Only the verified task-owned App/App.css patch and the small evidence-module
patch were reverse-applied, using patch checks; no reset, stash, clean, checkout,
history rewrite, or blanket restore was used. Other files then changed again,
so cleanup stopped. Some draft review/API hunks may remain reapplied by the
concurrent operation. They are not a coherent completed implementation.

`at-stop/`, `stop-manifest.json`, `status-at-stop.txt`, and per-file start/stop
patches preserve the last observed state. Those start/stop patches include
concurrent changes and must **not** be applied wholesale as task-only patches.
The starting snapshot retains the earlier completed trust-boundary files for
comparison; it was not restored over the live worktree.

## P–Q. Limits and next action

The correction-review UI remains incomplete and unvalidated. The prior
source-bound implementation must first be reconciled with the concurrent Git
and mobile work in a stable worktree. After that, resume this same bounded UI
slice and run the full requested regression and screenshot gates. This is a
prerequisite recovery step, not a recommendation to start another product task.

No implementation or test activity continues in the background from this task.
