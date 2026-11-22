# CNSTRUCT maintenance and product queue

Canonical queue, 2026-09-14. This replaces the priority ordering in `TASKS.md`.
Detailed review documents retain evidence, not competing implementation queues.
Follow [Mission](MISSION.md) and [Repo Health](REPO_HEALTH.md).

## NOW

- Establish a reproducible full backend test environment; resolve missing
  psycopg2/ezdxf/pypdf coverage and add validation before deployment.
- Review the gold override bypass, missing-rule behavior, bend-row merge key,
  and unverified explicit-row exports. Add focused regressions before changing
  contracts; keep engineering formulas unchanged without verified evidence.
- Validate Classic bar marks, dimensions and shop-drawing correspondence across
  structure families. Obtain second-size gold examples for inlet scaling.
- Keep SVG experimental; resolve the headwall and inlet placement questions in
  [shop drawing review](shop_drawing_questions_for_dane.md) and preserve the
  existing envelope-only status of incomplete structures.
- Reconcile rule/plan/gold disagreements with the reviewer, including retaining
  walls and L-headwalls. Record the governing source and rule version.
- Triage frontend lint incrementally; keep repo docs and local setup accurate.

## NEXT

- Establish a versioned, evidence-backed PRO input contract with explicit missing
  values, units, provenance, confirmation state and invalidation after edits.
- Define a server-enforced trust/release gate; distinguish schedule transcription
  from newly calculated detailing output.
- Improve recognition/extraction for supported structures and difficult
  multi-view dimensions; preserve coordinate frame and source conflicts.
- Reconcile the companion engine copy through versioned parity tests before any
  re-vendoring. Do not blindly copy over its local changes or older families.
- Complete correction-bank delivery/reconciliation and curated evaluation links;
  retain original vs corrected values, reviewer, source, rule version and output.
- Promote SVG components only after geometry, mark, scale, visual and PDF tests
  plus engineering review. Migrate one validated view at a time with fallback.
- Reassess the old standard-plans-page request: table picking/search exists;
  decide whether a separate browsing page solves an unmet need.

- Homepage tool collection: present Caltrans Structures, PRO, CUT, Front Desk
  and Barlist Inputter as one CNSTRUCT set of tools, each with a short
  description. Show a tool only to people allowed to use it and only once it
  is released (Front Desk is staff-only; Barlist Inputter waits for its
  pilot). Names come from `desktop/src/lib/toolNames.ts`. Requested 2026-11-18.

## LATER

- Greenbook and additional standards; common engineer-designed structures.
- Broader plan-set understanding after supported-structure accuracy is proven.
- Field verification before fabrication release; fabrication/install outcomes
  linked to the same structure and revision record.
- WSDOT, ODOT and TxDOT expansion requests retained from the old task list;
  prioritization depends on real demand and reference data.
- Reassess sound walls, seatwalls and other unregistered families with verified
  examples. Do not restore retired templates just to widen the picker.

## RESEARCH

- Model/provider comparisons, specialized training and rule-learning studies.
- Vision experiments, plan-graph reasoning and difficult unusual families.
- Advanced field scanning and measurement validation beyond current AR display.
- External-product inspiration in `rudus_feature_adoption.md` and old strategy
  documents: evidence and ideas, not autonomous-detailing commitments.

## Maintenance sequence

First make the test environment complete. Then reproduce one software boundary
defect with a focused regression, implement its reviewed contract, and verify
the affected exports. Engineering ambiguity resolution is a separate evidence
task. No medium/high-risk deletion is authorized by this queue.
