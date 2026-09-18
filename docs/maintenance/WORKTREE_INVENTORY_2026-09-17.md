# CNStruct worktree inventory and drafting evidence

Inventory date: 2026-09-17. Fetched origin from the integration worktree. Current origin/main is `e6bfc0561e8f874fa128350f26040fdd90b74060`; no newer commits. No application edits, tests, merges, commits, pushes, resets, stashes or deletions performed during this inventory.

## Worktrees at inventory start

Paths below are under `/Users/osmb/VistaSteel/`. Ahead/behind counts are commit reachability counts against origin/main, not uncommitted-file counts.

| Worktree | Branch | HEAD | State | Ahead/behind | Unique work | Action |
|---|---|---|---|---|---|---|
| RebarGenerator | main | db707951a9c69b68128b7ccdfdf4048c7d005fb9 | Dirty: 17 modified, 7 untracked; index empty | 0/4 | Drawing/anchor/PDF/drafting evidence and unknown asset | Preserve intact; isolate before making primary clean |
| RebarGenerator-review | worktree/classic-review | d0bd528d891e0fff2a42f834b250dfc241e428cb | Clean | 0/7 | None | SAFE TO REMOVE AFTER FINAL CONSOLIDATION |
| RebarGenerator-integration-review | integration/classic-review | e6bfc0561e8f874fa128350f26040fdd90b74060 | Clean before this report | 0/0 | None before this report | SAFE TO REMOVE AFTER FINAL CONSOLIDATION, after retaining this new report elsewhere/in Git |
| RebarGenerator-mobile | worktree/mobile | 2a5a60f7b9242fc9af8e9f5c1e56a741c82509f0 | Clean | 0/8 | None | No data-loss obstacle to later removal; no pending implementation to merge |
| RebarGenerator-cutplan | worktree/cut-plan | 2a5a60f7b9242fc9af8e9f5c1e56a741c82509f0 | Clean | 0/8 | None | No data-loss obstacle to later removal; experiment is elsewhere in main history |

There are no unpushed commits unique to any listed worktree. Review and integration histories are reachable from origin/main. The pushed feature branch remains at d0bd528. MAIN's local branch is behind; its dirty files must not be treated as the current production tree or copied wholesale onto it.

## A. Already shipped / redundant

- `fb96acf`: phone shell is already in main and in all worktree baselines.
- `83c1093`: compact Cut Plan design experiment is already committed on main, but DEV-only (not the production Cut experience).
- `19fe2f8`: screen-space tag placer and regression tests, including G2 Section C-C MK 505, already shipped.
- `439f018`: Classic current-row handoff into Cut Plan already shipped.
- `db70795`: unified Classic/PRO/Cut navigation already shipped.
- `d0bd528`, `dda9dd3`, `13269dc`, `e6bfc05`: Review, integration and type-safety repair all reachable from main.

No remaining dirty MAIN file is byte-identical to its origin/main counterpart. None of that dirty bundle can be discarded merely because the earlier tag-placement commit shipped. The duplicate key in markaudit/page.py is locally redundant, but is not permission to remove it.

## B. Mobile inventory

The Mobile worktree has zero modified/untracked files, zero unique commits and no ignored non-cache evidence. There is no outstanding Mobile implementation to merge or test for conflicts. Advancing a clean baseline to current main would be a fast-forward; not performed.

Existing implementation in fb96acf: <=700px Classic phone presentation, Jobs bottom sheet/search, full-width drawing with view tabs/swipe, card schedule, selected-mark sheet, contextual Ray bottom bar/drawer. Files:

- desktop/src/App.tsx
- desktop/src/components/RayPanel.tsx
- desktop/src/components/mobile/MobileBarlist.tsx
- desktop/src/components/mobile/MobileJobsSheet.tsx
- desktop/src/components/mobile/MobileMarkSheet.tsx
- desktop/src/lib/useIsPhone.ts
- desktop/src/mobile.css

That commit added no dedicated test or screenshot files. No unique phone test/screenshot evidence was found in the Mobile worktree. App.tsx is shared with the later navigation/Review release; mobile.css is a separate stylesheet. This is an inventory, not new iPhone visual acceptance. Future Mobile work must start from current main, not overwrite App.tsx with the old baseline.

## C. Cut Plan inventory

The Cut Plan worktree is an untouched baseline, not the home of unique experimental code. The smaller Cut Station exists on main in 83c1093:

- desktop/src/experiments/cut-plan/CutPlanExperimentPage.tsx
- desktop/src/experiments/cut-plan/CutStation.tsx
- desktop/src/experiments/cut-plan/cutStation.css
- desktop/src/experiments/cut-plan/fixtures/g2_inlet_60ft.json
- desktop/src/experiments/cut-plan/model.test.ts
- desktop/src/experiments/cut-plan/model.ts
- desktop/src/main.tsx (DEV-only lazy route)
- docs/cut_plan_mark_identity.md

It compares production and compact layouts on one plan: strip at stock-length scale, per-size runs, mark detail, distinct used/rack/waste. Eleven model tests cover presentation parity and mark mapping; real G2 fixture exists. No unique screenshots were found in the Cut Plan worktree. The route is `/experiments/cut-plan`, guarded by `import.meta.env.DEV`; it does not replace the production Cut tab. Human visual approval for promotion remains outstanding. The separate 439f018 handoff is production behavior. No merge of the empty Cut Plan branch is needed.

## D/E/F. Every outstanding MAIN file

All paths in the following table are relative to the original RebarGenerator worktree. D = drawing/tag/anchor, E = documentation/evidence, F = unknown/mixed or inconsistent. There are no B/C uncommitted source changes here.

| File | Class | Hunk purpose / disposition |
|---|---|---|
| `api/main.py` | D | Expose bar_zones_all alongside the backward-compatible first-placement map. |
| `desktop/src/App.tsx` | D | Two prop-wiring hunks forward repeated placements to drawing tags; not Mobile work despite one phone context. |
| `desktop/src/api.ts` | D | DiagramView type gains bar_zones_all. |
| `desktop/src/components/DiagramBarTags.tsx` | D | Render each placement pair for a source bar, skipping missing zones. |
| `desktop/src/components/tagText.ts` | D | Abbreviations/truncation changes; schedule spacing takes precedence over routing-note spacing. |
| `docs/maintenance/BASELINE_REPAIR_REPORT.md` | E | Historical local-commit receipt and remaining-state record; commit itself is already shipped (A), receipt text is not. |
| `experiments/draft/REVIEW_FINDINGS.md` | E | Approved G5 drawn offset; installation and stock-length discrepancy remain unresolved. |
| `experiments/draft/markaudit/approval.py` | D/E | Junction Batch 2 queue, omitted/ambiguous family accounting, handwritten-callout mapping, old/new/app/debug comparisons and correction-image path. |
| `experiments/draft/markaudit/audit.py` | D/E | Revised lateral fixture, repeated-placement joins and highlighted selected bar segments. |
| `experiments/draft/markaudit/page.py` | E/F | Adds a duplicate Junction A-A key already present in the dictionary; redundant local hunk, preserve until deliberate cleanup approval. |
| `experiments/draft/render_g35.py` | D | Generate G5 local crank SVG for typical G5 case. |
| `vistadetail/tests/test_mark_anchors.py` | D | Extend forbidden Junction lateral/collar family assertions. |
| `web/bar_zones.py` | D/F | Junction repeated placements, labels, lateral-family routing and single-placement whitelist; multi-placement path does not apply that whitelist. Needs reconciliation before shipping. |
| `web/diagram_gen.py` | D | Segment metadata/debug coordinates, revised Junction family/section anchors and approach hints, unresolved seat/lateral omissions, D80 approach hints. |
| `web/ink_anchors.py` | D | Horizontal/vertical family stroke detection; choose representative bar and endpoint; quadrant approach hints and segment evidence. |
| `web/pdf_gen.py` | D | PDF export uses the multi-placement map. |
| `web/pdf_shopdrawings.py` | D | Short-note/spacing changes, title-band detection/cropping and zone remapping, quadrant/end-on directions, ranking weights, repeated-tag PDF joins. Actual behavior changes, not merely documentation. |
| `docs/junction_correction_audit_2026-09-13.md` | E | Handwritten correction transcription, historical/engine mark mapping, unresolved Note 12 JME/S603 length/direction hypothesis; proposed engine change is NOT implemented. |
| `experiments/draft/SVG_DRAFTING_QUEUE.md` | E | Paused G5 checkpoint: approved 2-inch offset, preserved 6-inch diagonal, curb installation unfinished. |
| `experiments/draft/draft/g5_splice.py` | D | Local crank-only SVG builder; retains engine stock length and discloses stored 1.5-inch versus drawn 2-inch offset. |
| `experiments/draft/markaudit/junction.py` | D/E/F | Junction approval/PDF/API parity generator; still uses single-placement joins and assumes original image-coordinate parity, while other local changes add repeated placements and cropped PDF frames. Not certified against current dirty bundle. |
| `experiments/draft/tests/test_g5_splice.py` | D | One test for approved offset, diagonal preservation, unchanged engine row and SVG evidence. |
| `static/diagrams/OSinlet.png` | F (drawing asset) | Untracked OS inlet drawing inspected visually; provenance/approval and intended use cannot be established from the current diff. Preserve. |
| `vistadetail/tests/test_junction_approval.py` | D | Six parametrized/routing cases for evidence-limited Junction marks; covers zone_map, not the new zone_map_all path. |

Tracked diff total: 17 files, 877 insertions, 140 deletions. Seven untracked files are additional. No staged changes. The seven untracked paths are the junction audit, SVG queue, G5 builder/test, Junction audit generator/test, and OSinlet.png listed above.

Useful unfinished work is present, but it is not an approved integration batch. In particular, `zone_map_all()` delegates directly to `zones_for()` while the evidence whitelist is in `zone_for()`. Switching PDF/API consumers to the new map can bypass the intended withholding of unproven Junction tags. `suggest_tag_layout()` also has a later horizontal end-on branch behind an earlier general horizontal branch. These are inspection findings only; no fix or runtime certification attempted. Do not import this bundle wholesale.

## Ignored evidence and local data

Read-only ignored-file inventory found 498 files under original MAIN's `experiments/draft/out/`, including G2 images/SVGs, G5 crank SVG, Junction before/after/debug approval pages, correction references and PDFs. Preserve these before any future worktree cleanup: Git commits alone do not preserve ignored evidence. Original MAIN also holds local environment files, generated diagram assets and website build caches. Environment contents were not read or printed; caches are not feature work. Mobile/Cut Plan/integration have no ignored non-cache evidence found; Review has only a screenshot-directory .DS_Store in that category. No files were deleted.

## New production drafting failure — evidence only

Source: user's production visual inspection reported in this task, against checkpoint e6bfc05. No fresh image attachment was supplied for this observation; do not treat prior screenshots or test success as acceptance of the reported view.

**G2 Inlet — Plan & Section — MK 505**

Observed: label/callout can be oversized relative to drawing; leader can cross/interfere with text or geometry; arrow/leader can ambiguously indicate neighboring reinforcement. A computationally valid collision/score result can still be unacceptable drafting.

Human acceptance requires:

CORRECT MARK → CORRECT PHYSICAL BAR → CORRECT SEMANTIC ANCHOR → UNAMBIGUOUS LEADER → CLEAN ARROW/DOT LANDING → READABLE LABEL → NO INTERFERENCE WITH NEIGHBORING REINFORCEMENT OR TEXT.

Related local work: shared PDF title cropping, approach directions/ranking, label shortening and family-anchor selection may be relevant. Most anchor changes target Junction, not G2. The committed tagPlacement tests include **G2 Section C-C** MK 505; that is different from this **Plan & Section** observation. No verified uncommitted MK 505-specific fix was identified. Do not change formulas, anchors or placement based on this inventory. Keep parity disagreements (29 output, 8 input-contract, 37 probes) as evidence only.

## Recommended consolidation order — not executed

1. Retain this inventory/MK 505 evidence and verify the e6bfc05 checkpoint. No production feature is missing from the clean auxiliary worktrees.
2. Preserve dirty MAIN before cleanup: deliberate archive/checkpoint of tracked hunks, all seven untracked files, ignored correction/approval evidence and needed local configuration. Keep original files in place until preservation is verified. No bulk production commit.
3. After authorization, remove obsolete Review and integration worktrees only after this report is retained. Mobile/Cut Plan worktrees also have no unique work and can be removed if no active owner needs them. Keep branches initially; removal is not required to begin evidence preservation.
4. Inspect the already-shipped phone shell on actual target devices. If additional Mobile work is wanted, create a fresh branch from current main; there is nothing local to merge now.
5. Inspect the existing DEV-only Cut Station experiment and obtain human keep/promote/discard approval. No new production redesign is authorized by this inventory.
6. Isolate dirty MAIN into deliberate drawing/Junction, G5 and documentation/evidence checkpoints, with unknown asset provenance resolved. Review the multi-placement/whitelist and PDF-frame issues before integration. Do not conflate engineering hypotheses in notes with approved changes.
7. Once all wanted local content is safely preserved and dirty MAIN disposition is explicitly approved, bring the primary worktree to origin/main and make it clean. Never achieve this by blindly cleaning/resetting/stashing it.
8. Start the future bounded G2 MK 505 drafting-quality task on a dedicated current-main branch/worktree, using the human acceptance chain above. That task has not started.

Only this report was created in the integration worktree. It is new untracked documentation; retain it before removing that worktree. All pre-existing application/evidence files and Git indexes were left unchanged. No test suite was run because this was read-only inventory, not validation of the dirty bundle.

CNSTRUCT WORKTREE INVENTORY COMPLETE — NO WORK DELETED
