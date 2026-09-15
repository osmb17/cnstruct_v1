# CNStruct Classic — Visual Redesign Slice #2 Report

> Historical design/report snapshot. Status and recommendations below describe
> that work at its recorded date, not current deployment or authorization.
> Current direction and priorities: [Mission](MISSION.md), [Roadmap](ROADMAP.md).

**Scope:** Generated Classic detailing workspace presentation only  
**Status:** Implemented locally; not deployed  
**Stopped before:** any later visual slice, anchor correction, engine/SVG change, or feature work

## 1. Files changed for Slice #2

- `desktop/src/App.css` — Classic-only detailing header, drawing surface, drafting callout, and fabrication-schedule rules.
- `desktop/src/components/DiagramBarTags.tsx` — presentation copy only: bare mark, `qty-size` call, and selected-leader state class. Placement, identity, anchors, leader coordinates, and collision logic are unchanged.
- `desktop/src/components/BarlistTable.tsx` — semantic column classes for technical alignment/type styling. Data, columns, expansion, and interactions are unchanged.
- `desktop/src/App.workspace.test.tsx` — updates the drafting-call presentation assertion and adds a Classic/PRO/CUT mode-scope test. Existing interaction assertions remain intact.
- `docs/CLASSIC_VISUAL_SLICE_2_REPORT.md` and `docs/screenshots/classic-slice-2/` — completion evidence.

Slice #1 files and behavior remain in place. Other concurrently modified/untracked repository files were not changed for this slice.

## 2. Detailing-header changes

The existing `.ws-bar` now reads as an engineering detail header:

- structure name is the primary application-type identifier;
- schema-derived configuration values form a second technical line;
- values are separated by thin rules rather than dots/pills;
- actions remain grouped at the right edge;
- Edit dimensions is a quiet outlined control;
- Export is the ink-filled workflow action;
- Review & correct uses the existing redline semantic role;
- square/2px control corners replace medium SaaS radii;
- no revision, date, sheet, or other unavailable metadata was invented.

No header state or action handler changed.

## 3. Drawing-surface changes

The detailing drawing pane now explicitly continues Slice #1’s warm `--cn-sheet` surface. The drawing wrapper has no card border, radius, shadow, or texture. Existing Classic multiply blending remains. Image size, aspect behavior, gallery navigation, fullscreen, semantic zones, and drawing files are unchanged.

The divider retains its existing width, pointer/keyboard behavior, persistence, and grid calculations; only its colors inherit the Classic rule/panel tokens.

## 4. Callout changes

Before:

```text
┌─────────────────────┐
│      MARK 600       │
│ 12 × #6 × 6'-0"     │
└─────────────────────┘
```

After:

```text
        600
      12-#6
──────────────►
```

Specific changes:

- removed visible background card, border, radius, and hover glow;
- removed the redundant word “Mark”;
- default secondary line is now the placement call `qty-size`;
- cut length remains available in the fabrication schedule instead of crowding every drawing call;
- mark uses the strong technical role; quantity/size uses the secondary technical role;
- leaders use secondary ink at rest and the existing interaction accent when hovered or pinned;
- hover/pin note remains the engine-provided placement note and remains out of layout flow;
- pinned state uses persistent accent plus a restrained square marker and matching selected schedule row;
- non-active calls continue fading under the existing focused-state mechanism;
- all taggable marks remain visible.

No `source_rule|rule_mark` identity, bar-zone lookup, anchor, placement coordinate, band assignment, leader endpoint calculation, spill/collision algorithm, hover handler, or pin handler changed.

## 5. Tag dimensions before/after

Measured in real Chrome on G2 detailing at 1512px:

| State | Count | Width | Height | Box collisions |
|---|---:|---:|---:|---:|
| Before | 12 | 130px | 31.63px | 0 observed |
| After | 12 | 130px | 27.08px | 0 |

Junction Structure retained all 20 taggable calls. After styling, automated bounds checks found zero tag-box collisions at 1600, 1512, 1280, and 1024. The smaller height gives the existing band placer more room without changing its algorithm.

## 6. Fabrication-barlist changes

Only the normal Classic `BarlistTable` is targeted; selectors explicitly exclude `.review-table`.

- black header replaced by warm schedule paper, secondary ink labels, and one strong baseline;
- zebra striping removed;
- hairline row rules establish schedule rhythm;
- mark is bold technical type and becomes the first row-level visual stop;
- Size, Qty, Length, Bend #, and leg dimensions use the technical role and tabular figures;
- fabrication numerics are right aligned;
- A/B/C/D/G remain secondary-ink technical values, readable in the row;
- shape thumbnails lose their icon-card border, white fill, and radius and blend onto the schedule paper;
- Notes remain application type and retain their width/wrapping behavior;
- selected row uses a 2px accent leading rule plus the restrained existing selection token;
- hover uses a near-neutral 3% ink surface shift rather than blue fill;
- review-flag rows use the warning semantic role;
- expanded bend content and `BendDiagram` geometry are unchanged; only its containing schedule row inherits paper/rules.

At 1512, G2’s schedule measures 768.98px in the default 675px barlist pane. Horizontal access remains available by design.

## 7. A/B/C/D/G confirmation

A, B, C, D, and G remain in the main table DOM and visible schedule for every tested template. No column moved behind expansion, and the existing optional J/K/O behavior remains data-driven. The frontend assertion that preserves every fabrication column still passes.

## 8. Typography changes

- UI/application stack: header identity, actions, notes, schedule headings, hover notes.
- technical/temporary mono stack: configuration values, marks, sizes, quantities, cut lengths, bend numbers, A/B/C/D/G and optional leg dimensions.
- no new font package or font asset was installed;
- drawing-engine typography was not touched.

## 9. Token/color use

Slice #2 reuses Slice #1 tokens only:

- surfaces: `--cn-panel`, `--cn-sheet`;
- ink/rules: `--cn-ink`, `--cn-ink-secondary`, `--cn-rule`, `--cn-rule-light`;
- interaction: `--cn-accent`, `--cn-selection`;
- semantics: `--cn-redline`, `--cn-warning`;
- type: `--cn-font-app`, `--cn-font-tech`.

No gradient, glow, decorative color, new palette, or new token family was added.

## 10. Interaction verification

Automated frontend tests plus real-browser state checks confirm:

- row hover activates exactly one corresponding tag;
- row click pins exactly one tag and one row;
- the pinned tag remains active after pointer exit;
- callout click selection and table scroll behavior remain covered by the existing test;
- notes appear through the existing hover/pin classes;
- bend expansion opens one `bend-detail-row` while the drawing remains present;
- carousel navigation remains covered;
- Edit dimensions retains and regenerates the same form;
- Review & correct opens through the existing control;
- Export still invokes the existing flow;
- Ray remains present in every generated responsive check;
- divider keyboard movement, clamping, restoration, and persistence remain covered by existing tests.

Evidence metrics: `hoverState.activeTags = 1`, `pinnedState.selectedTags = 1`, `pinnedState.selectedRows = 1`, and `bendState.expanded = 1`.

## 11. Responsive findings

Five templates were generated and measured at 1600, 1512, 1280, and 1024:

| Template | Tag count | Collision result | Schedule result |
|---|---:|---|---|
| G2 Inlet | 12 | 0 at all widths | 769px intrinsic; scrolls at desktop split; A–G present |
| Junction Structure | 20 | 0 at all widths | 820.4px intrinsic; scrolls; A–G present |
| Flat Slab | 0 taggable anchors in current data | n/a | 730px floor; A–G present |
| Retaining Wall Type 1 | 10 | 0 at all widths | 730px floor; A–G present |
| Box Culvert Wingwall | 11 | 0 at all widths | 882.9px intrinsic; scrolls; A–G present |

At 1600/1512/1280, sticky schedule headers remain `position: sticky`. At 1024 the existing stacked breakpoint deliberately uses a static header because the page becomes one scrolling document. No header overflow was measured. No expected tag disappeared. The drawing and barlist retain their pane widths and horizontal access; no callout-suppression behavior was introduced.

Responsive measurement files are stored under `docs/screenshots/classic-slice-2/responsive-*.json`.

## 12. PRO/CUT isolation proof

All Slice #2 visual selectors begin with:

```css
.app.mode-classic .layout.is-detailing ...
```

The normal fabrication table is additionally restricted with `table.barlist:not(.review-table)`. PRO and CUT do not render inside the Classic `.layout.is-detailing` root, so no Slice #2 rule matches them. A focused frontend test switches Classic → PRO → Cut and confirms the root class changes from `mode-classic` to `mode-pro` and `mode-cuts`, removing the Classic selector precondition. This directly guards the leakage discovered during Slice #1.

## 13. Tests, typecheck, build, and lint

- Baseline before Slice #2: 299 tests passed; build passed; lint reported 30 errors and 4 warnings.
- Final frontend suite: **300 tests passed** across 12 files.
- Typecheck/production build: **passed** (`tsc -b && vite build`). Existing large-chunk advisories remain.
- Changed presentation test was strengthened to assert the bare mark, `12-#6`, and absence of cut length in the drawing call.
- Repository lint: remains **30 errors and 4 warnings**, all pre-existing. The touched `DiagramBarTags.tsx` continues to carry its existing hook/ref lint debt; no Slice #2 line adds a new lint category or count.
- `git diff --check`: passed.

## 14. Suspicious engineering placements observed but not changed

The G2 plan still shows several left-side leaders converging tightly near the lower-left/interior-wall region, and some leader paths cross other leaders before reaching their existing anchor points. Junction Structure also contains dense crossing leaders around its central reinforcement. These may be correct consequences of the current semantic anchors or may belong to the separate anchor-accuracy audit.

Per instruction, Slice #2 did not move, reinterpret, or “correct” any leader, anchor, zone, endpoint, or placement identity.

## 15. Screenshots

Matching baseline/after:

- [G2 before — 1512](screenshots/classic-slice-2/g2-before-1512-normal.png)
- [G2 after — 1512](screenshots/classic-slice-2/g2-after-1512-normal.png)
- [G2 before — 1280](screenshots/classic-slice-2/g2-before-1280-normal.png)
- [G2 after — 1280](screenshots/classic-slice-2/g2-after-1280-normal.png)
- [Junction before — 1512](screenshots/classic-slice-2/junction-before-1512-normal.png)
- [Junction after — 1512](screenshots/classic-slice-2/junction-after-1512-normal.png)

G2 interaction states:

- [Normal](screenshots/classic-slice-2/g2-after-1512-normal.png)
- [Hover](screenshots/classic-slice-2/g2-after-1512-hover.png)
- [Pinned](screenshots/classic-slice-2/g2-after-1512-pinned.png)
- [Expanded bend](screenshots/classic-slice-2/g2-after-1512-expanded-bend.png)

Supporting metrics:

- [After metrics](screenshots/classic-slice-2/after-metrics.json)
- responsive `responsive-*.json` files in the same directory.

## 16. Limitations

- The temporary technical role remains the system mono stack until a later explicitly authorized font slice.
- Flat Slab currently supplies no taggable semantic anchors, so callout styling cannot be visually judged on that template.
- The baseline capture initially selected the mounted-but-hidden Review table when querying generic `.barlist`; its width was therefore zero. The visible pre-slice schedule retained the existing 730px CSS floor. The post-slice query explicitly excludes `.review-table` and records the visible G2 table at 768.98px.
- Real visual comparison was performed in Chrome. Other rendering engines were not screenshot-tested.
- At 1024 the established stacked workspace makes the schedule header static; Slice #2 preserves that behavior rather than introducing a new nested scroll region.
- ReviewTable presentation is deliberately not redesigned and may look different when Review mode is active.

## 17. Recommendation

**Ready for product review.** The detailing workspace now shares Slice #1’s engineering identity: the drawing reads as a work surface, calls read as drafting annotations rather than cards, and the barlist reads as a dense fabrication schedule without losing any fabrication information. The responsive and interaction evidence shows no new tag-box collision, clipping, missing columns, or workflow break. Review the callout syntax (`600` / `12-#6`), schedule header lightness, and restrained selected-row wash in the screenshots before authorizing any later slice.

## Stop confirmation

No deployment was performed. No later slice was started. No engineering calculation, deterministic engine, drawing/SVG geometry, `barZones`, semantic anchor, tag placement algorithm, row/tag identity, Review logic, Export logic, Ray logic, divider behavior, PRO, or CUT implementation was changed.
