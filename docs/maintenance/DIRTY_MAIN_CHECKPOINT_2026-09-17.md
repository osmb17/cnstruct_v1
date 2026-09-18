# Dirty MAIN preservation checkpoint — 2026-09-17

Starting branch: `main`; HEAD: `db707951a9c69b68128b7ccdfdf4048c7d005fb9`.
Fetched `origin/main`: `4926ef3a1959cbcfe1a36ed23747e856d3283bd5`.
The index was empty. All 1,073 recorded file hashes matched
`/tmp/cnstruct-retirement-before.json`. The consolidation inventory was read
directly with `git show origin/main:docs/maintenance/WORKTREE_INVENTORY_2026-09-17.md`.
No integration, push, engineering correction or MK 503/MK 505 fix is part of this task.

## Original dirty-file and hunk classification

Classes: A drawing/callouts; B semantic anchors/Junction; C G5 geometry;
D approval tooling; E documentation/evidence; F uncertain asset; G mixed/unknown.
Every original dirty hunk is covered below. Mixed files remain intact, not split.
“Blocked” means BLOCKED FROM CHECKPOINT in this task, including dependent work
whose independent correctness has not been established.

| Original state / path | Hunk concerns and classes | Disposition |
|---|---|---|
| M `api/main.py` | A/B: expose per-view multi-placement map | Blocked |
| M `desktop/src/App.tsx` | A/B: both diagram call sites forward multi-placement map | Blocked |
| M `desktop/src/api.ts` | A/B: response type for multi-placement map | Blocked |
| M `desktop/src/components/DiagramBarTags.tsx` | A/B: repeat placement for each zone/note pair | Blocked |
| M `desktop/src/components/tagText.ts` | A: abbreviations, truncation and spacing-note precedence | Preserve with dependent drawing group |
| M `docs/maintenance/BASELINE_REPAIR_REPORT.md` | E: historical local-commit receipt and then-current status | Documentation checkpoint |
| M `experiments/draft/REVIEW_FINDINGS.md` | C/E: accepted G5 offset, retained diagonal, unresolved installation/stock length | G5 checkpoint |
| M `experiments/draft/markaudit/approval.py` | D/E: Batch 2 Junction pages, locked prior references, omission/ambiguity notes, hand-callout table, before/after/debug evidence, image links/coordinates | Blocked with Junction approval group |
| M `experiments/draft/markaudit/audit.py` | B/D: changed lateral fixture; multi-placement joins; selected-segment debug highlight | Blocked |
| M `experiments/draft/markaudit/page.py` | D/G: additional Junction A-A correction-image entry duplicates a dictionary key | Preserve, review unresolved |
| M `experiments/draft/render_g35.py` | C: five-line typical-G5 crank renderer hook | G5 checkpoint |
| M `vistadetail/tests/test_mark_anchors.py` | B/D: forbidden lateral/collar mark guards, single-map path | Blocked with implementation |
| M `web/bar_zones.py` | A/B/G: repeated roof/invert associations, ring wording, lateral associations, single-path evidence whitelist but unfiltered multi-path | Blocked |
| M `web/diagram_gen.py` | B/D: selected-segment metadata/coordinate conversion; A/B: Junction plan and A-A family targets, C-C/D-D and D80 approach hints, lateral E-E anchors, D-D title correction; G: unapproved view associations | Blocked |
| M `web/ink_anchors.py` | B: family-region stroke extraction, instance selection, endpoint inset, flag handling and quadrants; D: resolved segment metadata | Preserve with dependent Junction group |
| M `web/pdf_gen.py` | A/B: switch export routing to multi-placement maps | Blocked |
| M `web/pdf_shopdrawings.py` | A: note abbreviations, title crop and coordinate remapping, approach/end-on/quadrant layout, scoring changes; A/B: repeated mark joins | Blocked; horizontal end-on branch also needs review for reachability |
| ?? `docs/junction_correction_audit_2026-09-13.md` | E: correction-sheet transcription, identity evidence, unresolved engineering hypothesis | Evidence-only documentation checkpoint |
| ?? `experiments/draft/SVG_DRAFTING_QUEUE.md` | C/E: paused G5 status and historical test count | G5 checkpoint |
| ?? `experiments/draft/draft/g5_splice.py` | C: isolated crank build/render, approved 2-inch drawn offset, engine values retained | G5 checkpoint |
| ?? `experiments/draft/markaudit/junction.py` | B/D/G: Junction approval/parity generator still based on single map and uncropped coordinates | Blocked; does not certify new multi-map PDF path |
| ?? `experiments/draft/tests/test_g5_splice.py` | C: offset/diagonal, row immutability, valid SVG and pending-installation label | G5 checkpoint |
| ?? `static/diagrams/OSinlet.png` | F: untracked inlet-plan image; no established source, author approval or production reference | Preserve untracked |
| ?? `vistadetail/tests/test_junction_approval.py` | B/D: six single-map whitelist cases | Blocked with implementation; does not test bypass |

This is exactly 17 modified tracked files and seven untracked files at start.
The new report itself is class E.

## Whitelist architecture and demonstrated impact

Single path: `zone_map` -> `zone_for` -> Junction/view whitelist -> `zones_for`
-> first placement. It protects the association between a barlist row and steel
actually evidenced on that view, including suppression of unproven opening bars.
Allowed sets: plan JA1U/JL2/JMH; A-A slab families plus JD1H/JD2H/JMH;
C-C slab families plus JE1/JB1/JC1; D-D slab families only. Other Junction
views and the template-level default have no approved set. Slab families are
JA1S/JA1U/JA2S/JA2U/JD1/JL1/JL2.

Multi path: `zone_map_all` -> `zones_for` -> raw view or wildcard mappings.
It never calls `zone_for`, so it bypasses the whitelist. `pdf_gen._zone_map_for`
and `markaudit.audit.tag_join` now use this path. PDF `build_pages` checks only
whether the target zone exists; it does not restore semantic eligibility.

Read-only rendering and joins using the audit's current Junction fixtures found:

| Fixture/view | Present multi-map joins disallowed by single map |
|---|---|
| lateral / C-C | JX1 -> pipe_opening_lateral |
| lateral / C-C Optional | JA2S -> floor_inner_bar; JA2U -> floor_outer_bar; JD1 -> floor_inner_long; JX1 -> pipe_opening_lateral |
| lateral / E-E | JPH -> pipe_opening_lateral; JX1 -> lateral_add_bar; JS1 -> lateral_stirrup |

These eight joins have both actual bars and actual zones and can become PDF
callouts despite the policy withholding them. The sheet fixture produced no
such joins. This proves a policy/association breach, not an engineering verdict
on which bar should ultimately be drawn. Other raw mappings expose JE1, JB1,
JC1, JD1H/JD2H, JMH, JD1B/JD2B, JD1R/JD2R/JD1V/JD2V and roof families on
views where the single path excludes them; rendering still requires a matching
bar and zone. JME has no demonstrated exposed mapping. The whitelist is
Junction-specific; this bypass finding does not establish a bypass for G2.

Browser: API supplies both maps; `DiagramBarTags` first calls `taggableBars`
with the single map, then expands the multi-map pairs only for eligible bars.
Thus raw multi-map exposure is not equivalent to all those browser tags being
rendered. The API omits an empty per-view single map, but its Junction default
single map is also empty. Browser and PDF eligibility are inconsistent.

Existing `test_junction_approval.py` and `test_mark_anchors.py` use `zone_map`;
they cannot prove the multi-map export is filtered. The approval generator
also does not certify repeated placements after PDF crop/remapping. Repeat
placement itself does not require a bypass; the dirty implementation currently
depends on the unfiltered helper. No repair was made.

## MK 503 and MK 505

G2 PLAN & SECTION remains future regression evidence: MK 503 arrowhead/dot
merging and MK 505 ambiguous leader routing. Shared `pdf_shopdrawings.py`
crop, scoring, approach and label changes can alter their presentation;
`tagText.ts`, API layout hints and repeated-placement consumers can also affect
labels/layout. No dirty G2-specific anchor or `tagPlacement.ts` hunk fixes them.
Existing `desktop/src/components/tagPlacement.test.ts` covers G2 C-C cases
including 502/503/505/600, collision and minimum-leader constraints;
`test_mark_anchors.py` covers G2 C-C/H-H physical ink association. Neither
establishes visual acceptance of the reported PLAN & SECTION cases.

## Preserved artifacts

All 498 ignored files under `experiments/draft/out` remain excluded from commits:
339 markaudit files (approval/reference/correction/debug images, reports and
related outputs); G1 22; G2 28; G2-before 15; G2-top 19; G3/G4/G6 nine each;
G5 ten; single/double box three each; 32 top-level comparison, reference,
headwall and gallery outputs. These are historical visual evidence, not fresh
certification. No renderer entry point that rewrites those outputs was run.
OSinlet.png remains untracked with unknown provenance; inspection identifies
an inlet plan but does not establish authorization to ship it.

## Local checkpoints and validation

`929a3ac` — `feat: checkpoint approved G5 crank review geometry`:
the five C/C-E files identified above, entire original dirty hunks/files only.
No engine formula, stored offset, stock length or installation geometry changed.

Validation with `/tmp/cnstruct-backend-venv/bin/python`, bytecode disabled,
pytest cache provider disabled:

- Current checkout: `experiments/draft/tests tools/tests/test_engine_parity.py`
  — 165 passed.
- Independent temporary archive of starting HEAD plus only the five G5 files:
  `experiments/draft/tests` — 151 passed.
- Initial isolated run including parity: 162 passed, three setup errors because
  the temporary archive lacked the sibling PRO checkout. The current-checkout
  parity run passed; no engine or expectation was changed to mask errors.

Documentation checkpoint: historical baseline receipt, original Junction audit,
and this report. Review is textual plus historical commit verification, not a
code-test claim. The original Junction audit is preserved evidence and includes
unverified engineering interpretations/proposed JME/JML changes. Committing it
does not approve those interpretations or authorize formula changes. The
baseline receipt describes its historical state, not today's remaining files.

Before each commit, only explicit paths were staged and the complete cached
diff and stat reviewed. No ignored artifact or uncertain asset is included.

## Integration gate

Drawing/semantic/approval groups remain dirty and BLOCKED FROM CHECKPOINT.
Do not merge into them. Next authorize a narrowly scoped common eligibility
repair plus regression tests exercising multi-map PDF/audit and browser paths;
then review the remaining associations, crop/layout and approval-tooling
coherence. Establish OSinlet provenance separately. Only after safe checkpoints
and a reviewed preservation plan should origin/main integration be chosen.
No pull, merge, rebase or push occurred in this task.
