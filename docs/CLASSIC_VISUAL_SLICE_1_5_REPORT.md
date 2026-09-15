# CNStruct Classic — Visual Polish Slice #1.5 Report

> Historical design/report snapshot. Status and recommendations below describe
> that work at its recorded date, not current deployment or authorization.
> Current direction and priorities: [Mission](MISSION.md), [Roadmap](ROADMAP.md).

**Scope:** First-open/setup panel presentation only  
**Status:** Implemented locally; not committed, pushed, or deployed  
**Recommendation:** `READY_TO_COMMIT`

## 1. Files changed

Slice #1.5 production changes are limited to:

- `desktop/src/App.tsx` — structure/search presentation order and a Project / Job section caption.
- `desktop/src/components/DynamicForm.tsx` — schema-driven Geometry/Configuration presentation and extraction of schema-authored engineering symbols.
- `desktop/src/App.css` — setup-only hierarchy and engineering-symbol styling.
- `desktop/src/App.workspace.test.tsx` — setup hierarchy and symbol assertions.

Evidence is in `docs/screenshots/classic-slice-1-5/`. This report is the only other Slice #1.5 file.

## 2. Exact setup-panel changes

- Structure identity now precedes the search affordance: structure name, available Caltrans references, then find-by-sheet search.
- The structure selector remains the same native controlled select, visually rendered as the uppercase structure title.
- Project / Job gains a quiet metadata caption without moving either field.
- Existing fine-grained template groups are presented as two stable property schedules: Geometry and Configuration.
- Geometry and configuration rows retain the approved 32px density, 28px controls, baselines, and focus treatment.
- Generate detail remains the strong ink action and is unchanged functionally.

## 3. Field treatment by type

The Slice #1 field treatments remain intact: feet-inch and numeric values use right-aligned technical type; selects retain compact underlined controls and a chevron; booleans remain native working checkboxes; editable and read-only derived dimensions retain solid/dotted rule semantics. Slice #1.5 changes grouping and label hierarchy only. Native parsing, step, min/max, selection, focus, and change handlers are untouched.

## 4. Geometry-symbol logic

Symbols are extracted only when the displayed schema/layout label begins with an explicit all-capital technical token followed by text or a dash. Examples verified in the repository are X, Y, D1, D2, C, H, H1, and LOW. The symbol receives technical type in a fixed 24px label column; the description remains application sans. No symbol is derived from a field name, so labels such as Wall Thickness and Wall Height do not acquire invented T/H symbols.

The Geometry/Configuration split is also template-agnostic. Feet-inch fields are Geometry. Schema labels/groups containing dimension concepts such as width, depth, thickness, height, span, diameter, offset, cover, or geometry are Geometry. Choices, booleans, text, quantities, load cases, and remaining options are Configuration. Existing field order is preserved within each resulting section.

## 5. Typography

- Application sans: structure identity, search, section captions, Project / Job, descriptions, select values, and Generate detail.
- Technical/mono: dimensional/numeric values, units, and explicit engineering symbols.
- No font or dependency was added.

## 6. Project / Job

Project and Job # remain directly below the structure/search block and retain the same React state and handlers. The new small `PROJECT / JOB` caption and light baselines establish them as metadata rather than geometry.

## 7. Configuration

Choice, boolean, quantity, load-case, and other non-geometric controls now appear under one restrained Configuration rule. G2 therefore reads Grate Type and Number of Structures separately from its dimensional schedule without any G2-specific rendering code.

## 8. Before/after evidence

- [G2 before — 1512](screenshots/classic-slice-1-5/g2-before-1512.png)
- [G2 after — 1512](screenshots/classic-slice-1-5/g2-after-1512.png)
- [G2 before — 1280](screenshots/classic-slice-1-5/g2-before-1280.png)
- [G2 after — 1280](screenshots/classic-slice-1-5/g2-after-1280.png)
- [Junction before — 1512](screenshots/classic-slice-1-5/junction-before-1512.png)
- [Junction after — 1512](screenshots/classic-slice-1-5/junction-after-1512.png)
- [Setup-panel close crop](screenshots/classic-slice-1-5/g2-after-panel-crop.png)

Baseline and final measurements are recorded in `before-metrics.json` and `after-metrics.json`. The panel remains 380px wide. G2 rows remain 32px, inputs remain 28px, application labels remain 12.8px system sans, and technical values remain 13.76px mono. Four fragmented G2 headings become two organized schedules without making the panel larger or airier.

## 9. Responsive findings

At 1600, 1512, 1280, and 1024px there is no page-level overflow, panel overflow, field overflow, or clipped input in any tested template. The selector remains 347px within the 380px panel. Drawing-preview widths are 1220, 1132, 900, and 644px respectively. Project and Job remain present and readable at every width.

Full measurements: [responsive-template-metrics.json](screenshots/classic-slice-1-5/responsive-template-metrics.json).

## 10. Template coverage

Verified at all four requested widths:

- G2 Inlet — 8 fields; X/Y symbols; Geometry and Configuration.
- Junction Structure — 10 fields; D1/D2/C symbols; Geometry and Configuration.
- Flat Slab — 7 fields; no invented symbols.
- Retaining Wall Type 1 — 4 fields; no invented symbols.
- Box Culvert Wingwall — 5 default-state fields; schema-authored H/LOW symbols and conditional layout preserved.
- Catch Basin (Draft) — unusual 14-field generic schema; no overflow or clipping.

Junction’s existing standard-table picker still auto-opens on template selection. It was closed for the matched setup screenshot; its behavior was not changed.

## 11. Verification

- Frontend tests: **passed**, 12 files / 300 tests.
- Typecheck: **passed** (`tsc -b`).
- Production build: **passed**. Existing large-chunk advisory remains.
- `git diff --check`: **passed**.
- Lint: established baseline remains **30 errors / 4 warnings**. No unrelated lint debt was cleaned and no test was weakened.

## 12. Slice #2 confirmation

The generated detailing header, drawing work surface, DiagramBarTags, fabrication schedule, BendDiagram, A/B/C/D/G columns, split layout, row/tag interactions, pinned selection, Review, Export, and Ray were not modified by Slice #1.5. The existing detailing tests continue to pass.

## 13. PRO/CUT confirmation

No PRO or CUT component, stylesheet section, behavior, or API was changed. Existing Classic-only mode scoping remains in place.

## 14. Remaining limitations

- Section assignment intentionally relies on current schema labels, value types, and layout group names. A future schema using an unfamiliar geometric term may fall into Configuration until that schema vocabulary is recognized.
- Symbols are intentionally conservative. T/H are not shown on G2 because its current labels do not explicitly establish them.
- The native structure selector and number controls remain browser-native by design.
- The development preview topbar contains more administrative controls than the production Clerk presentation.

## 15. Recommendation

`READY_TO_COMMIT`. The setup panel now reads as one compact engineering property sheet: clear structure identity, demoted job metadata, a disciplined geometry schedule, and a separate configuration schedule. It preserves the accepted density and every existing workflow interaction while avoiding template-specific presentation code.

## Scope stop

No commit, push, deployment, engine change, drawing/SVG change, semantic-anchor change, or Slice #2 styling change was made. Stop after product review of Slice #1.5.
