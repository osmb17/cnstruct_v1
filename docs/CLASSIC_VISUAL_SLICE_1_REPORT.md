# CNStruct Classic — Visual Implementation Slice #1 Report

> Historical design/report snapshot. Status and recommendations below describe
> that work at its recorded date, not current deployment or authorization.
> Current direction and priorities: [Mission](MISSION.md), [Roadmap](ROADMAP.md).

**Scope:** Classic setup-state visual system only  
**Status:** Implemented locally; not deployed  
**Reviewed against:** user approval “VISUAL IMPLEMENTATION SLICE #1 only”

## 1. Files changed

Production/frontend slice:

- `desktop/src/index.css` — small Classic semantic-token and type-role layer.
- `desktop/src/App.css` — Classic setup, drawing-surface, and Classic-mode chrome styling.
- `desktop/src/App.tsx` — plan references in the selector header, copy changes, and a mode class used to keep the chrome pass Classic-only.
- `desktop/src/components/DynamicForm.tsx` — schema-derived visual value kinds, unit presentation, and label/aside presentation. Input values and engine behavior are unchanged.
- `desktop/src/App.workspace.test.tsx` — four presentation-coupled accessible-name assertions updated from “Generate Barlist” to the approved “Generate detail” copy.

Evidence/documentation:

- `docs/screenshots/classic-slice-1/g2-before-1512.png`
- `docs/screenshots/classic-slice-1/g2-after-1512.png`
- `docs/screenshots/classic-slice-1/g2-before-1280.png`
- `docs/screenshots/classic-slice-1/g2-after-1280.png`
- `docs/screenshots/classic-slice-1/g2-after-1600.png`
- `docs/screenshots/classic-slice-1/g2-after-1024.png`
- `docs/screenshots/classic-slice-1/junction-after-1512.png`

The broader proposal document is separate from this implementation slice.

## 2. Token system introduced

The slice introduces these roles, with no external font or package:

| Token | Value | Purpose |
|---|---|---|
| `--cn-ink` | `#1a1a1a` | primary text, rules, primary action |
| `--cn-ink-secondary` | `#4a4a4a` | labels and secondary information |
| `--cn-ink-muted` | `#7a7a7a` | captions, hints, derived values |
| `--cn-rule` | `#c9c6bf` | panel edges and control baselines |
| `--cn-rule-light` | `#e5e2db` | hairlines and row separation |
| `--cn-app-bg` | `#efeeea` | application chrome |
| `--cn-panel` | `#fbfaf7` | configuration panel |
| `--cn-sheet` | `#f6f4ef` | drawing work surface |
| `--cn-accent` | `#245e8f` | focus and active navigation |
| `--cn-selection` | `rgba(36, 94, 143, 0.08)` | future/compatible selection wash |
| `--cn-redline` | `#b3261e` | review/error rule semantics |
| `--cn-warning` | `#8a5a00` | engineering warnings |
| `--cn-font-app` | existing `--sans` | application role |
| `--cn-font-tech` | existing `--mono` | temporary technical role |

Legacy aliases `--text`, `--fg`, and `--surface-2` are defined to their prior effective/fallback values. This removes undefined-variable behavior without beginning a global migration.

## 3. Typography-role changes

Application type now owns setup navigation, structure names, section names, labels, metadata, controls, helper text, and the Generate action. Technical type is applied only to dimension and numeric values identified from schema facts. No external font was installed, and drawing-engine lettering was not changed.

## 4. Selectors removed from unnecessary monospace treatment

Within the Classic setup/chrome scope, later scoped rules move these selectors to the application role:

- `.mode-switch-btn`
- `.control-label`
- `.form-group-label`
- `.advanced-section > summary`
- `.tpl-search-input`
- `.tpl-search-menu`
- `.template-select`
- `.tpl-plans`
- `.job-row input`
- `.field label`
- general `.field-input` values that are not dimensions/numbers
- `.btn-generate`
- `.btn-stdtable`
- `.side-job`
- `.side-jobs-all`
- `.diagram-caption` / `.diagram-view-name` / `.diagram-flag-name`
- `.diagram-hint`, `.placeholder`, and `.alert`

`.field-input--tech` and `.field-unit` deliberately retain the temporary technical/mono stack.

## 5. Setup-panel structure

The existing panel and schema flow remain. Presentation changes it from a two-column card-like form to a compact property sheet:

- quiet Structure caption and find-by-sheet control;
- current template as the dominant panel heading;
- real Caltrans plan references directly below it;
- demoted Project/Job metadata line;
- ruled engineering groups;
- 32px label/value rows;
- aligned values and explicit units;
- one strong ink Generate detail action;
- quieter saved-job list.

No G2 field is hard-coded into `DynamicForm`.

## 6. Input treatments by field type

| Field type | Treatment |
|---|---|
| Feet-inch dimension | technical stack, right aligned, tabular figures, baseline focus |
| Numeric | technical stack, right aligned; schema unit shown as an adjacent typographic mark |
| Choice/select | application type unless numeric; baseline with restrained chevron |
| Text | application type, normal alignment |
| Boolean | compact native checkbox with ink accent; semantics preserved |
| Derived read-only | muted technical value with dotted baseline |
| Derived editable | same derived treatment; becomes strong/solid on focus; write-back behavior preserved |

Browser number steppers are visually suppressed, but the native numeric input and keyboard behavior remain.

## 7. Project/Job treatment

Project and Job # remain in their original component location and retain the same `job` state and persistence. They are presented as a single quiet metadata line below the structure identity, using application type and light baselines. No title-block relocation was made.

## 8. Structure/template-selector treatment

Search behavior, native selector behavior, grouped options, and template values are unchanged. The native select is styled as an engineering detail heading rather than a boxed SaaS input. `TemplateIndexEntry.plans` supplies the reference line; templates with no reference render none. G2 correctly shows the available repository data: `Caltrans D72B, D72C`.

## 9. Drawing-sheet treatment

Classic setup uses three restrained tones: application chrome, panel paper, and warm drawing sheet. The drawing has no added card, radius, border, texture, or shadow. Carousel, image box, aspect behavior, fullscreen, and assets are unchanged. Padding was added outside the geometry-bearing `.diagram-canvas`, so percentage hotspot/tag coordinates remain tied to the same image bounds.

## 10. Multiply blending decision

`mix-blend-mode: multiply` is retained, scoped to `.layout .diagram-img`. Browser checks showed:

- G2 black linework remains solid;
- G2 concrete gray remains distinct from the warm sheet;
- dimension lines and fine labels remain legible;
- Junction Structure’s denser reinforcement, dashed lines, gray circular fill, and black outlines retain their hierarchy;
- no engine or image asset change is required.

Known limitation: multiply assumes a light sheet. Re-evaluate if CNStruct ever introduces a dark drawing surface or color-coded source imagery.

## 11. Application-chrome changes

In Classic only, the topbar uses quiet neutral chrome, reduced title weight, and a tab-like mode switch with an accent underline. A `mode-classic` root class scopes these overrides; PRO and CUT return to the existing chrome treatment when selected. No navigation was added or removed.

## 12. Before/after — 1512px

- [Before at 1512px](screenshots/classic-slice-1/g2-before-1512.png)
- [After at 1512px](screenshots/classic-slice-1/g2-after-1512.png)

The after state replaces the terminal-like mono form, large boxes, and segmented mode control with a compact ruled property panel, a clear structure/plan hierarchy, and a warm sheet. The drawing gains materially more visual authority without increasing its UI chrome.

## 13. Before/after — 1280px

- [Before at 1280px](screenshots/classic-slice-1/g2-before-1280.png)
- [After at 1280px](screenshots/classic-slice-1/g2-after-1280.png)

The same hierarchy holds at 1280px; values, unit marks, selector chevrons, and drawing navigation remain unclipped.

## 14. Other-template verification

- [Junction Structure after at 1512px](screenshots/classic-slice-1/junction-after-1512.png)
- Junction Structure: 12 visible fields; pipe, box, loading, openings, and quantity groups fit; standard-table entry remains available; no overflow.
- Flat Slab: 7 visible fields; no field or pane overflow.
- Retaining Wall Type 1: 4 visible fields; no field or pane overflow.
- Box Culvert Wingwall: 5 fields in its default conditional state; no field or pane overflow. This covers the unusual conditional-schema case.

Measured at 1512px, each tested setup panel had `clientWidth === scrollWidth` and zero fields whose `scrollWidth` exceeded `clientWidth`.

## 15. Responsive findings

| Width | Finding |
|---:|---|
| 1600 | Full configuration hierarchy and large drawing; no clipping or unexpected wrap. |
| 1512 | Intended desktop composition; panel remains compact and drawing dominant. |
| 1280 | Values and controls remain aligned; drawing maintains useful scale. |
| 1024 | Setup remains two-column and readable; no engineering values clip. The dev-only preview’s many admin buttons wrap internally, but production uses the Clerk user menu rather than those preview controls. |

No text was reduced below the existing narrow-layout comfort rule. No callout suppression or responsive behavior change was introduced.

## 16. Frontend tests

`npm test -- --reporter=basic`: **PASS** — 12 files, 299 tests.

The four changed assertions follow the intentionally changed accessible button name “Generate detail.” No selector/class assertion was weakened.

## 17. Typecheck/build

`npm run build`: **PASS**. TypeScript project build and Vite production build complete. The existing large-chunk advisory remains.

## 18. Lint before/after

- Initial slice state: 33 errors, 4 warnings. Three new errors came from exporting presentation helpers from `DynamicForm.tsx`.
- Corrected slice: 30 errors, 4 warnings.
- Net versus repository baseline: **no new lint findings**. The remaining findings are pre-existing React hook/refresh and TypeScript lint debt outside this visual slice. `App.tsx` itself retains four pre-existing `set-state-in-effect` findings; none are on changed slice lines.

## 19. Known limitations

- No final external/application font has been selected or installed; the technical role temporarily remains mono as authorized.
- The topbar’s dev layout preview is noisier than production because it renders Profile, Orders, Correction log, Weekly review, and Bug list as separate buttons.
- Saved Jobs remains in the panel because moving it was not part of this authorization.
- Project/Job remains in place by instruction.
- The native template select is visually improved but remains browser-native.
- Multiply blending should be retested if source drawings gain color or the sheet becomes dark.
- This slice intentionally does not prove the future callout, barlist, bend-diagram, or detailing-header visual systems.
- The repository-wide lint command still fails on established debt despite adding no new findings.

## 20. Recommendation

The direction is strong enough to continue to a separately authorized detailing-workspace slice. The before/after comparison materially changes the setup screen from a generic, mono-heavy web form into a restrained engineering property sheet with a credible drawing surface. Before continuing, review the screenshots for three taste decisions: the warmth of `--cn-sheet`, the strength of the group-heading rules, and whether the temporary mono technical values are acceptable until font adoption. Do not begin barlist or callout work without that explicit approval.

## Scope confirmation

This slice does **not** redesign `BarlistTable`, `BendDiagram`, `DiagramBarTags`, tag structure or interactions, divider logic, detailing split, `ReviewTable`, PRO, CUT, Ray, exports, drawing assets, SVG code, or engine code. It adds no toolbar, viewport control, layer control, object inspector, workflow mode, dependency, deployment, or product feature.
