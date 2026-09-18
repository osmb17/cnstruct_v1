# Cut Plan: preserve source bar identity (future production requirement)

Recorded 2026-09-17 during the safe/experimental Cut Plan redesign
(`desktop/src/experiments/cut-plan/`). Not implemented; not part of the
visual-design pass.

## The gap

The cut engine plans by `(size, length_in, qty)`:

- `vistadetail/engine/cut_optimizer.CutRequest` has no mark or bar id.
- `api/main._cut_requests_from_tags` drops `tag.mark` after using it in error
  messages.
- `api/serializers.cut_plan_to_dict` reports each load's `cut_items` as
  `(length_in, cuts, pieces)`; a stock bar never says which mark a piece is.

The experiment therefore labels a segment by looking the `(size, length_in)`
back up in the tags it sent, and only prints a mark when that lookup is
unambiguous (`504`); two tags sharing a size and a length print both
(`504 / 400`). Acceptable for the experiment, not for production.

## Requirement

The flow should carry identity end to end, without guessing afterwards:

    bar record -> mark -> cut-plan request -> optimizer piece
               -> stock-bar placement -> UI segment / cut sheet row

Concretely, when this is scheduled:

1. `CutRequest` carries a stable request id (and mark / source_row_id when the
   tags came from a schedule).
2. `StockBar.cuts` records which request each piece satisfies, not just its
   length; pattern identity (`pattern_key`) stays length-based so the
   optimisation itself is unchanged.
3. `cut_plan_to_dict` emits, per cut item, the request ids / marks it serves,
   and `to_rows()` (the CSV cut sheet) prints the mark.
4. The production Cut UI and the experiment read the mark from the plan, and
   the client-side `(size, length)` join in `experiments/cut-plan/model.ts`
   is deleted.

Optimisation results must be byte-for-byte identical before and after: this
is identity plumbing, not a planning change, and the parity check in the
experiment (`checkParity`) plus `vistadetail/tests` cut-plan tests are the
gate.
