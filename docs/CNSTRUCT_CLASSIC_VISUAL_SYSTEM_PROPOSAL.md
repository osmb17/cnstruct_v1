# CNStruct Classic Visual System Proposal

> Historical design/report snapshot. Status and recommendations below describe
> that work at its recorded date, not current deployment or authorization.
> Current direction and priorities: [Mission](MISSION.md), [Roadmap](ROADMAP.md).

**Status:** Proposal only — no redesign is authorized by this document.  
**Scope:** CNStruct Classic presentation and UX architecture. Product logic is preserved.  
**Repository snapshot reviewed:** `1f9650b`, plus the pre-existing uncommitted Classic visual-system slice present on 2026-09-13.

## Decision summary

Classic should be redesigned as one continuous detailing desk with three visually distinct materials: quiet application chrome, a ruled property/schedule surface, and a warm drawing sheet. It should use one neutral application face and one drafting-oriented technical face; hierarchy should come from alignment, spacing, and three line weights rather than cards, shadows, pills, or blanket monospace. Setup remains configuration plus drawing. Detailing remains drawing plus fabrication schedule. Edit remains configuration plus drawing plus schedule. The SVG object-model work and any drawing tool rail remain explicitly out of scope.

There is already an **uncommitted partial implementation** in the worktree: 646 changed lines in `desktop/src/App.css`, `desktop/src/App.tsx`, `desktop/src/components/DynamicForm.tsx`, and `desktop/src/index.css`. It introduces `--cn-*` tokens, schema-derived field presentation, warm surfaces, and setup-panel restyling. This proposal does not assume that slice is approved, does not extend it, and does not modify it.

---

## A. Current-state diagnosis

### A1. The committed visual language is generic and internally inconsistent

The committed CSS is a 5,295-line shared stylesheet covering Classic, PRO, CUT, review, order, AR, and administrative UI. It contains 80+ distinct hard-coded hex values, 17 radius patterns, and 46 shadow declarations. The most repeated chromatic values are recognizable utility-palette reds, ambers, blues, greens, and violets. This creates the visual fingerprint of a general React dashboard rather than a fabrication product.

Classic combines several incompatible treatments:

- square input and primary controls;
- rounded menus, alerts, tables, pills, and ancillary panels;
- a near-black barlist header;
- zebra-striped rows;
- white panels, white drawings, and white callout cards;
- muted-gray and colored states chosen locally rather than semantically.

The result is not merely “too modern.” It lacks a governing material model. A user cannot tell whether a region is application chrome, a drawing sheet, a configuration form, or a fabrication document without reading it.

### A2. Monospace substitutes for hierarchy

The legacy rules use `--mono` across navigation, section headings, labels, controls, input values, summary chips, schedules, and callouts. The technical voice therefore loses meaning: “Classic,” “Wall thickness,” `9"`, “Generate,” and bar mark `600` can all sound alike.

Monospace currently earns its place only where fixed character widths materially help—principally mark codes and dense numeric values. It should stop being the default shorthand for “engineering.”

### A3. The setup panel is structurally a generic web form

`DynamicForm` renders schema fields correctly and preserves accessible label/control associations, but the legacy presentation is a two-column grid of label-above 42px boxes. The structure `<select>` is visually louder than the structure identity. Project and Job # share the same form rhythm as dimensions. Saved Jobs follows the generation controls in the same column. The user sees a stack of controls, not a structure property set.

The current worktree slice improves this with data-kind attributes and ruled rows, but it is still an unapproved implementation and keeps project/job metadata in the panel. The architecture decision should be approved before that treatment is considered final.

### A4. The drawing is an image component, not yet a work surface

The rendered diagram lives in `.diagram-canvas`, which deliberately shrink-wraps the image so hotspot and callout percentages map to its exact box. The surrounding `.diagram-wrap`, arrows, caption, dots, and expand control read as an image carousel. White PNG output on white panels removes any sheet/chrome distinction.

This is also a fragile boundary: adding padding, an inner frame, `object-fit`, or a border to the image box can misregister both `DiagramHotspots` and `DiagramBarTags`.

### A5. Bar callouts are UI cards

`DiagramBarTags` has strong placement logic: it joins bars to zones by `source_rule|rule_mark`, measures every tag, assigns top/right/bottom/left bands, draws leaders, supports hover/pin, and keeps detail text out of layout flow. The problem is presentation. `.bar-tag` is a white bordered rectangle, and the rest state prints mark plus quantity, size, and length in a compact card. A set of these looks like overlay widgets rather than reinforcement notation.

Changing typography or padding is not harmless: the placer reads `offsetWidth` and `offsetHeight`. A visual redesign must preserve the measurement loop and validate real browser geometry.

### A6. The barlist reads as a React data table

`BarlistTable` already contains the correct fabrication information and interaction model: Mark, Size, Qty, Length, Type thumbnail, Bend #, A/B/C/D/G, optional J/K/O, Notes, row selection, hover linkage, and expandable `BendDiagram`. The legacy black header, zebra striping, centered numeric data, framed shape thumbnail, rounded wrapper, and broad row fills make it look like a dashboard grid.

The information density is not the problem. The schedule lacks schedule typography, rules, alignment, and mark hierarchy.

### A7. The structure summary is metadata in chip clothing

The detailing header in `App.tsx` renders `.ws-structure`, schema-driven `.ws-chip` values, and action buttons. `summarizeInputs()` is a good generic formatter and should remain. Visually, however, the compact chips and button group resemble SaaS metadata. Project, job number, and standard-plan references are available elsewhere but are not integrated into a coherent work-order/title-block hierarchy.

### A8. Responsive rules have accumulated rather than formed a system

`App.css` contains 19 media blocks across 1100, 900, 860, 820, 720, 700, 640, 559, and 520px, plus hover/coarse-pointer cases. The underlying intentions are sound:

- 1100px: stack drawing and barlist;
- 860px: accommodate touch-safe form controls;
- 700px: shorten header labels and horizontally pan a usable drawing plus callout gutters.

The implementation risk is cascade order. For example, the phone drawing overflow rule must follow the stacked-pane overflow rule at equal specificity.

### A9. Shared-selector risk is material

The following names cross product boundaries:

| Selector/component | Other consumers | Risk |
|---|---|---|
| `.field-input`, `.form-grid`, `.control-label`, `.btn-generate`, `.diagram-img` | `OrderPage`, panels, parts of PRO | A “Classic” restyle can alter customer ordering or PRO retry UI. |
| `table.barlist`, `.table-wrap`, `.btn-export` | `ReviewTable`, PRO surfaces | Schedule styling can leak into extraction/review flows. |
| `.topbar`, `ModeSwitch` | All three modes | A global chrome change affects PRO and CUT even if content is scoped. |
| `BarlistTable` | Classic and PRO | DOM changes must account for both contexts. |

Classic changes should therefore be rooted under a dedicated Classic scope (ideally a stable `.classic`/`.layout` ancestor) rather than made through global utility names.

### A10. The in-progress slice is useful evidence, not an approved destination

The dirty worktree already adds warm tokens, application/technical roles, ruled property rows, unit suffixes, schema-derived `data-kind` values, and `mix-blend-mode: multiply` on Classic diagrams. Those changes confirm that the current architecture can support much of this proposal without engine changes. They also reveal open design questions:

- the proposed role called “technical” currently maps to `ui-monospace`, which may preserve the developer-tool feeling;
- project/job remain in the setup panel;
- structure selection remains a native `<select>` styled as a title;
- the token slice is in global `:root`, while only some consuming rules are Classic-scoped;
- visual changes have begun before the complete system and regression plan were approved.

No conclusion in this document depends on accepting those changes as-is.

### A11. Repository evidence map

Line references below are for the reviewed working tree and will move if the uncommitted slice changes.

| Concern | Current source |
|---|---|
| Classic mode root and setup panel | `desktop/src/App.tsx:860–979` |
| Detailing identity/actions header | `desktop/src/App.tsx:981–1081` |
| Drawing/canvas/hotspots/tags/gallery | `desktop/src/App.tsx:1089–1226` |
| Draggable drawing/schedule split | `desktop/src/App.tsx:1093–1102`, `1228–1248` |
| Classic and review schedule mounting | `desktop/src/App.tsx:1250–1279` |
| Schema/layout-driven field renderer | `desktop/src/components/DynamicForm.tsx:15–286` |
| G2 grouping and derived interior fields | `desktop/src/templateLayouts.ts:69–116` |
| Schema-driven summary formatting | `desktop/src/lib/workspace.ts:65–240` |
| Fabrication columns and expansion | `desktop/src/components/BarlistTable.tsx:77–219` |
| Tag identity, measurement, and placement | `desktop/src/components/DiagramBarTags.tsx:55–285` |
| Legacy form/table/drawing rules | `desktop/src/App.css:1162–1774` |
| Legacy callout rules | `desktop/src/App.css:3397–3469` |
| Current workspace/split responsive rules | `desktop/src/App.css:4502–4785` |
| Uncommitted Classic setup visual slice | `desktop/src/App.css:4814–5295`, `desktop/src/index.css:15–53` |
| Shared public-order selectors | `desktop/src/OrderPage.tsx:238–426` |
| Shared Review table selectors | `desktop/src/components/ReviewTable.tsx:269–358` |

---

## B. Design principles

1. **The sheet is the work surface.** Drawing content is primary; application chrome supports it and recedes.
2. **Two typographic voices, with semantic ownership.** Application language uses the application face. Fabrication values and drawing notation use the technical face. Technical does not mean “monospace everywhere.”
3. **Rules before rectangles.** Use alignment, whitespace, and line weight before adding a container border or fill.
4. **Color is state, not decoration.** Neutral ink and paper carry the product; chroma identifies interaction, review, and warning states.
5. **Density is organized, not removed.** Keep fabrication information visible and make it scan faster through alignment and hierarchy.
6. **One workspace, three arrangements.** Setup, detailing, and edit are spatial modes of the same desk, not pages, wizard steps, or modal tasks.
7. **Drafting references must be functional.** Leaders, rules, schedules, and title-block hierarchy are useful analogues. Fake texture and decorative “industrial” motifs are not.
8. **Protect geometry-bearing DOM.** Visual changes must not disturb image bounds, percentage anchors, row/tag identity, divider behavior, or schema field semantics.

The review test for any proposed element is: **if it could be dropped into an AI writing product without looking out of place, it must justify itself or be redesigned.**

---

## C. Typography system

### C1. Exactly two systems

| System | Recommended direction | Uses |
|---|---|---|
| **Application** | Neutral humanist/grotesque sans; regular and semibold | navigation, buttons, field labels, descriptions, project/job values, notes, menus, alerts, Ray, dialogs |
| **Technical** | Drafting-oriented condensed sans with tabular figures; medium and bold | bar marks, quantities, sizes, cut lengths, A/B/C/D/G, dimension values, bend numbers, drawing callouts, view/section identifiers |

Recommendation for a later font decision: **IBM Plex Sans** for application and **IBM Plex Sans Condensed** for technical. This keeps one family lineage while avoiding the “source-code overlay” effect of a mono face. Enable `font-variant-numeric: tabular-nums` for technical numerics. Practical alternatives are Source Sans 3 + Roboto Condensed, or Public Sans + Barlow Semi Condensed. All are web-practical and self-hostable, but no font should be added until implementation is authorized.

For an initial implementation without dependencies, use the current system sans stack for application and a platform condensed-sans fallback for technical where available; keep `ui-monospace` only as a temporary fallback for mark codes if testing proves condensed tabular figures insufficient.

### C2. Type scale

| Token/role | Size | Weight | Treatment |
|---|---:|---:|---|
| App caption/group | 11px | 600 | 0.05em tracking; uppercase only for short group names |
| App body/control | 13px | 400–600 | sentence case |
| Structure title | 16px | 650–700 | no forced uppercase beyond the actual template name |
| Technical value | 12.5–13px | 500 | tabular figures; right aligned in numeric contexts |
| Technical mark | 13px | 700 | mark is the first visual stop |
| Drawing call | 11–12px | 600 | condensed, compact leading, sheet-colored knockout only when needed |

### C3. What stops using monospace

- Classic / PRO / Cut navigation;
- section and form labels;
- buttons and dropdown menus;
- project/job metadata;
- descriptive notes and warnings;
- helper text and “Advanced” disclosures;
- structure names and normal application titles.

Technical styling is reserved for values that a detailer would expect to see on a drawing or fabrication schedule. A choice such as “Type 24” may use technical type when displayed as a configuration value; its field label “Grate” remains application type.

---

## D. Color system

The values below are a proposed starting palette, subject to contrast verification on real displays. The important commitment is semantic ownership.

| Semantic role | Candidate | Use |
|---|---:|---|
| Ink primary | `#1A1A1A` | structure identity, primary text, strong rules, primary button |
| Ink secondary | `#4A4A4A` | labels, notes, secondary values |
| Ink muted | `#70706C` | captions, inactive controls, derived/read-only values |
| Application chrome | `#ECEBE7` | topbar and neutral surrounding frame |
| Panel paper | `#FBFAF7` | property panel and fabrication schedule |
| Drawing sheet | `#F5F2EA` | drawing work surface |
| Rule strong | `#343432` | schedule header rule, title-block closure |
| Rule medium | `#C8C5BD` | pane separators, input baselines, leaders |
| Rule hairline | `#E3E0D8` | schedule rows and property rows |
| Interaction accent | `#245E8F` | focus, active navigation, hover/pinned linkage, divider hover |
| Review/redline | `#B3261E` | Review & correct and actual corrected/edited evidence |
| Warning | `#8A5A00` | engine warnings and rows needing attention |

Accent should appear on keyboard focus, the active mode underline, a hovered or pinned callout/row pair, and the split grip while engaged. It should not color headings, all buttons, chips, drawing geometry, normal links, or decorative separators.

Redline is not a general “important” color. It belongs to review/correction state. Warning belongs to engine uncertainty or attention. Errors can use a redline left rule plus plain ink copy without becoming a large red banner.

The warm drawing sheet is recommended. It creates separation from chrome and reduces long-session glare without fake texture. It must remain low-chroma and close enough to white that existing diagram grays retain their intended hierarchy.

---

## E. Border and line-weight system

Use three visual weights, borrowing the logic—not the literal styling—of a drawing set.

| Weight | Analogue | UI use |
|---|---|---|
| Strong: 1px dark / 2px for selection | object/cut line | title-block closure, schedule header, selected-row edge |
| Medium: 1px neutral | dimension/leader line | pane boundaries, input baseline, callout leaders, control outlines |
| Hairline: 1px light | secondary construction line | property rows, schedule rows, quiet separators |

Rules:

- Panels get the one boundary needed to explain adjacency, not four-sided boxes.
- Inputs use a baseline or row rule; focus strengthens it to 2px accent without a glow.
- Primary buttons are ink-filled and square/2px radius. Secondary buttons are 1px outlined. Quiet actions are text controls.
- Tables have no outer card, no zebra, and no rounded wrapper.
- The drawing viewport has no card border or shadow; the tonal sheet boundary defines it.
- Popovers and dialogs may use a 1px medium border, 2px radius, and one restrained shadow because they genuinely float.
- Pills are reserved for categorical/status tokens that truly behave as tokens; they are not the default button or metadata shape.

---

## F. Spacing and density system

Use a 4px base: **2 / 4 / 8 / 12 / 16 / 24 / 32**.

| Context | Target rhythm |
|---|---|
| Topbar | 44px tall; 16–20px side gutters |
| Identity/title block | 48–64px depending on one- or two-line wrap |
| Panel padding | 16px desktop, 12px compact |
| Between engineering groups | 20–24px |
| Group heading to first property | 6–8px |
| Property row | 32px minimum; 38px for touch/narrow layouts |
| Schedule header | 30px |
| Schedule row | 28–30px; Notes may create a two-line exception |
| Expanded bend detail | 12px inset with top/bottom hairlines |
| Drawing annotation | 2–4px internal text rhythm; 8px between tag bands |

Whitespace belongs between groups and modes, not inside every control. Long-session comfort comes from stable alignment, predictable row height, lower glare, and restrained contrast—not consumer-app padding.

---

## G. Setup-panel redesign

### G1. Information architecture

The panel becomes a **Structure Configuration** panel with four layers:

1. **Structure identity and search** — current template name, standard-plan references, and access to the existing find-by-sheet behavior.
2. **Engineering property groups** — driven by `TEMPLATE_LAYOUTS` where present and `InputField.group` fallback where not.
3. **Advanced/standard-table affordances** — quiet, contextual controls attached to the relevant property area.
4. **Generate detail** — the single primary action at the panel foot.

Project and Job # should move conceptually into the persistent identity header described in Section K. They are work-order metadata, not geometry. In setup they remain editable in that header; in detailing they remain visible. This is a presentation relocation over the same `job.project` and `job.jobNo` state, not a workflow change.

Saved Jobs should not remain beneath engineering properties. Place access to history as a quiet **Recent jobs** action in application chrome or the identity header. Opening a saved job continues to call the current handler.

### G2. Generic field row

```text
GEOMETRY
────────────────────────────────
X exterior             5'-6"
Y exterior         4'-5 3/8"
Wall thickness             9"

INTERIOR — CLEAR
────────────────────────────────
X interior             4'-0"
Y interior        2'-11 3/8"

CONFIGURATION
────────────────────────────────
Wall height            4'-0"
Grate                Type 24  ▾
Structures                 1
```

- Application label in the left column; technical value in the right column.
- Numeric/dimensional values right aligned; prose choices may be left aligned if testing shows faster scanning.
- Units are part of the value, not suffix badges. Feet-inch fields retain their own marks. Plain inch/foot schemas may display a typographic suffix without changing the underlying value.
- Derived editable values use muted ink and a dotted baseline until focused; read-only values are not styled as disabled form boxes.
- Dropdowns use the same baseline plus a small chevron.
- Numeric steppers are hidden visually on desktop because they are poor tools for engineering increments; arrow-key behavior may remain. Do not invent custom increment logic.
- Boolean fields use a compact native control restyled for the system; preserve its input semantics and label association.
- Validation appears as a warning baseline and one concise message directly below the row. No rounded error card.

### G3. Structure selection

Do not replace the working selection logic. Presentation options should be prototyped before implementation:

- **Preferred:** structure name behaves as a heading-trigger opening the existing searchable grouped list in a popover.
- **Safe first phase:** retain the native `<select>` and visually integrate it into the panel header.

The safe phase has lower accessibility and regression risk. The popover is only justified if the current native list becomes unwieldy across the full template catalog.

### G4. Schema contract

`DynamicForm` remains generic. Presentation derives from existing schema facts: `dtype`, `choices`, `choice_labels`, `is_feet_inches`, `advanced`, `group`, min/max, and layout overrides. It must not branch on “G2 Inlet.” `TEMPLATE_LAYOUTS` currently supplies custom layouts for only a subset of families; all other templates must continue through the declaration-order/group fallback.

The DOM contract should retain `label[htmlFor]`, `#f_<field>`, native inputs/selects, and the same `onChange` values. Visual semantics may be exposed through neutral attributes such as `data-kind="dim|num|choice|bool|text"` only if implementation is later approved.

---

## H. Drawing-workspace redesign

### H1. Material treatment

- Drawing pane: warm sheet (`--drawing-sheet`) edge to edge.
- Surrounding chrome: slightly darker neutral.
- Configuration and schedule: near-white panel paper.
- No drawing card, inner frame, rounded boundary, or shadow.
- Keep the drawing centered within a deliberate annotation gutter, not padded inside `.diagram-canvas`.

Existing server drawings are opaque white PNGs. A Classic-scoped `mix-blend-mode: multiply` is a plausible Phase 4 treatment—the repository already uses this technique for bend figures, and the dirty slice prototypes it. It should be accepted only after a gallery-wide visual check of concrete fills, standard-reference imagery, and browser/fullscreen output. If any image color shifts materially, retain white imagery and bring the sheet tone closer to white rather than changing engine output in this phase.

### H2. View identity and navigation

The engine-rendered drawing title remains untouched. The app caption becomes a restrained sheet index at the bottom edge:

```text
‹ PREVIOUS VIEW          PLAN & SECTION   1 / 5          NEXT VIEW ›
```

At wider sizes, destination names remain visible because the gallery mixes plan, cut, and isometric views. Dots may remain as a secondary direct-jump aid, but they should not be the only position indicator. Chevrons should occupy clear sheet margin space and never overlap callout bands.

The expand control remains a quiet control at the sheet edge. Fullscreen remains a larger version of the same sheet, not a dark media-viewer overlay.

### H3. Selection behavior

This phase does not create drawing-object selection. Only the existing tag/row relationship receives selection styling. Hover or focus emphasizes one tag and row. Pinning persists that pair. Non-selected tags fade enough to reduce noise but remain legible as reinforcement information.

No tool rail, layer switcher, zoom suite, SVG inspector, or fake future control is included. Reserve an unoccupied chrome edge for Phase 2 of the SVG program, but do not draw it now.

---

## I. Bar-callout redesign

Use only information already available: `mark`, `qty`, `size`, `length`, and placement note. Preserve zone identity, anchor positions, edge-band assignment, leader geometry, click/pin behavior, and measured placement.

### Default

No rectangle. No persistent white fill. Mark is primary; quantity-size is the placement call. Length remains in the schedule to avoid overloading crowded drawings.

```text
        600  ───────────────►
      12-#6
```

For a right-side band:

```text
◄──────────────  600
                 12-#6
```

### Hover/focus

Leader and mark use the interaction accent; the existing placement note appears below. Other tags fade to approximately 40–50% opacity. Text receives a tight sheet-colored knockout only where drawing lines cross it—never a card-sized background.

```text
        600  ━━━━━━━━━━━━━━━►   ← accent
      12-#6
      wall horiz (Y)
      top 2'-0" zone
```

### Pinned/selected

Persistent accent plus a small tail marker communicates pinning without the word “PINNED.” The corresponding schedule row gets the same accent edge.

```text
      ■ 600  ━━━━━━━━━━━━━━━►
      12-#6
      wall horiz (Y)
      top 2'-0" zone
```

### Crowding rules

- Keep the current top/right/bottom/left band and spill strategy.
- Keep detail notes out of measured flow so hover does not reshuffle tags.
- Allow compact text knockout, never a full annotation card.
- Retain all taggable marks by default as current Classic does.
- On narrow screens preserve the current horizontally pannable sheet-plus-gutters model; do not collapse tags into a legend.
- Re-measure after any font change. Unit tests with stubbed geometry are insufficient; browser screenshots at representative templates and widths are required.

---

## J. Fabrication-barlist redesign

Treat `BarlistTable` as a fabrication schedule, not as a minimalist table. **A/B/C/D/G remain visible in the main row.** J/K/O continue appearing when the existing data requires them.

### J1. Header and rules

Use panel paper, application-caption headings, and one dark rule below the sticky header. Remove the black header. Do not zebra stripe. Use hairline row rules and no outer rounded wrapper.

```text
  MARK  SIZE  QTY  LENGTH  TYPE  BEND     A      B      C      D      G  NOTES
──────────────────────────────────────────────────────────────────────────────
```

### J2. Cell hierarchy

- Mark: technical bold, first visual stop.
- Size, Qty, Length, Bend #, A/B/C/D/G and optional J/K/O: technical type with tabular figures; numerics right aligned.
- Length is stronger than leg dimensions; leg values use secondary ink.
- Shape thumbnail: no border/radius/white icon card; render like a small bend sketch on the schedule.
- Notes: application type, left aligned, normal case, one or two lines as needed.
- Expander: quiet chevron with a real button target; unchanged behavior.

Example:

```text
› 600   #6   12   6'-0"   ⊔      2   1'-0"  4'-0"                 1'-0"  Y horiz., top 2 ft
› 601   #6   12   7'-0"   ⊔      2   1'-0"  5'-0"                 1'-0"  X horiz., top 2 ft
```

### J3. States

- Hover: a very light neutral or accent wash, not a border around every cell.
- Selected/pinned: 2px accent rule on the row’s leading edge plus 6–8% accent wash.
- Review attention: warning rule/wash, visually distinct from selection.
- Corrected/edited: redline indicator only where evidence changed; do not tint the whole schedule red.
- Expanded `BendDiagram`: a ruled detail inset on the same paper, not a rounded drawer.

### J4. Scrolling

Keep the current schedule min-width, sticky header, pane-local vertical scroll, and horizontal access to every fabrication column. Do not hide A/B/C/D/G behind row expansion or responsive column removal. The draggable split remains the user’s primary width control on desktop.

Classic schedule styling must be scoped under `.ws-barlist` (or a future Classic root) so the shared `BarlistTable` in PRO is not silently redesigned.

---

## K. Structure/job header redesign

The header should behave like a compact work-order/title block using only available data: selected template, `TemplateIndexEntry.plans`, `job.project`, `job.jobNo`, schema-derived summary values, and current actions. Do not invent revision, checker, sheet number, status, or dates.

Actual current G2 example (empty project/job shown honestly):

```text
G2 INLET                                      CALTRANS D72B / D72C
PROJECT  ____________________    JOB  __________    1 STRUCTURE
──────────────────────────────────────────────────────────────────
X 5'-6"  ·  Y 4'-5 3/8"  ·  9" WALL  ·  HEIGHT 4'-0"  ·  TYPE 24
                         [ Edit geometry ] [ Review & correct ] [ Export ▾ ]
```

Hierarchy:

1. structure and governing plan reference;
2. project/job and structure count;
3. compact configuration summary from the existing schema formatter;
4. actions.

Project and Job values are editable in setup and edit states through the same state fields. Whether inline editing is implemented immediately or rendered as compact fields in the header is an implementation choice; they must not be converted into a modal.

When space tightens, the configuration line scrolls or truncates at explicit boundaries. Never turn each value into a rounded chip. At 1024px the action group may occupy a second title-block row.

---

## L. Buttons and controls

| Role | Treatment | Examples |
|---|---|---|
| Primary | ink fill, paper text, 0–2px radius | Generate detail; Export after generation |
| Secondary | 1px ink outline, transparent fill | Edit geometry; Hide geometry; Close |
| Review | redline outline; redline fill only while active | Review & correct / Exit review |
| Quiet | text control, underline or rule on hover/focus | Recent jobs; Advanced; view navigation |
| Mode tab | text on chrome; active 2px accent underline | Classic / PRO / Cut |

Use sentence case. Avoid letter-spaced all-caps on action labels. Disabled controls use muted ink and medium rules; they do not merely drop opacity below legibility. Focus is always visible and uses the interaction accent. Dropdowns remain native where possible; popovers are reserved for selection sets whose search/grouping materially improves use.

Warnings and review actions are different semantics and should never share a generic destructive red button. There is no destructive action in the core Classic setup/detailing path described here.

---

## M. Setup, editing, and detailing states

### Setup

- Persistent application topbar and structure/job header.
- Left: Structure Configuration panel.
- Right: large warm drawing sheet.
- No schedule pane and no fake placeholder tools.
- Generate detail is the only primary action.

### Detailing

- Configuration panel folds using the current `inputsOpen` logic and remains mounted.
- Structure/job header shows identity, configuration summary, Edit geometry, Review, and Export.
- Drawing sheet and fabrication schedule fill the work area with the current persisted draggable split.
- Tag/row interaction remains the principal cross-pane linkage.

### Edit geometry

- Configuration panel reopens in place; drawing and schedule remain present.
- Same materials and typography; no modal, wizard, or page transition.
- Existing debounced drawing updates continue.
- Generate detail remains the commit/recalculate action already provided by the product.

The mode change should feel like desk regions folding and reallocating space. A 120–160ms column-size transition is optional; avoid whole-page fades and honor `prefers-reduced-motion`.

---

## N. Responsive behavior

These widths are design checkpoints, not a request to introduce four new media queries.

| Width | Proposed behavior |
|---:|---|
| **1600** | Full title block on one visual band; drawing/schedule split defaults near current 55/45; schedule exposes all columns with little or no horizontal travel. Setup panel approximately 300–340px. |
| **1512** | Same two-pane desktop mode. Preserve full action labels. Schedule may require modest horizontal scroll to Notes/Ask Ray; user-adjustable split remains available. |
| **1280** | Same two-pane logic, denser gutters, title block may use two lines, schedule scrolls horizontally. Never drop A/B/C/D/G. Edit mode may reduce the drawing share but keeps all three regions. |
| **1024** | Preserve the existing ≤1100 stacked intent: drawing above schedule, each full width. Setup is configuration beside drawing if usable; edit may place configuration above the drawing/schedule stack. Title/actions may wrap to a second ruled line. |

At phone sizes, retain the current short action labels and horizontally pannable drawing plus tag gutters. A phone is a review/emergency access surface, not a reason to redesign the fabrication schedule into cards.

Eventual CSS cleanup should consolidate around three intent boundaries—approximately 1100 (stack), 860 (touch/narrow controls), and 700 (phone/panning)—while preserving coarse-pointer behavior. Consolidation is a late phase because cascade ordering currently protects working overflow and sticky behavior.

---

## O. Existing component mapping

| Existing area | Decision | Rationale |
|---|---|---|
| `App.tsx` state and setup/detailing logic | **KEEP** | Approved workflow; `isDetailing`, `inputsOpen`, hover/pin, review, export, and split behavior are sound. |
| `lib/workspace.ts` formatters | **KEEP** | Generic schema-driven summary logic is the right basis for the header. |
| Topbar and `ModeSwitch` | **RESTYLE** | Same modes and handlers; replace pill/developer typography with quiet tabs. |
| `.ws-bar` structure/job header | **RESTRUCTURE** | Needs identity, plan, job, configuration, and actions in explicit hierarchy. |
| Classic `<aside class="panel inputs">` | **RESTRUCTURE** | Becomes the Structure Configuration panel; metadata/history leave the property flow. |
| `DynamicForm` behavior | **KEEP** | Schema parsing, values, accessibility, grouping, and derived write-back remain. |
| `DynamicForm` presentation | **RESTYLE** | Ruled property rows and semantic type roles; no template-specific branches. |
| Structure selector presentation | **RESTYLE first** | Keep native control initially; consider searchable popover only after prototype/testing. |
| Project/job fields | **RESTRUCTURE** | Same state, presented in persistent title block rather than geometry. |
| Saved jobs | **RESTRUCTURE** | Same history/open handlers behind a quiet Recent jobs affordance. |
| `.diagram-wrap` / stage / canvas / image | **RESTYLE** | Create sheet/chrome hierarchy without changing `.diagram-canvas` geometry. |
| `DiagramHotspots` | **KEEP** | Position and editing logic are out of scope and geometry-sensitive. |
| `DiagramBarTags` placement | **KEEP** | Existing join, band placement, measurement, leader, and interaction logic are valuable. |
| Bar-tag visual rendering | **RESTYLE** | Replace cards with drafting callouts; preserve DOM hooks until tests are migrated. |
| Carousel/view navigation | **RESTYLE** | Same gallery and handlers; present as sheet navigation. |
| Split divider and persistence | **KEEP** | Approved, accessible, and useful for dense schedules. Only visual grip changes. |
| `BarlistTable` behavior and columns | **KEEP** | A/B/C/D/G, optional dimensions, row/tag linkage, and expansion remain. |
| Barlist presentation | **RESTYLE** | Fabrication schedule rules, alignment, hierarchy, and states. |
| `BendDiagram` / `BendOutline` | **KEEP** | Geometry remains; typography/background can inherit schedule system. |
| `ReviewTable` | **RESTYLE carefully** | It should share schedule language but retain all editing/evidence semantics. |
| Export menu | **RESTYLE** | Legitimate popover; same options and handlers. |
| Alerts | **RESTYLE** | Ruled notes rather than rounded tinted cards. |
| Ray | **KEEP** | Behavior and placement are preserved; application tokens may be inherited later. |
| Standard-table picker | **KEEP now** | Not central to Phase 1; audit separately before restyling. |
| PRO, CUT, OrderPage | **KEEP** | Explicitly out of scope; protect them through selector scoping. |

No working logic component needs replacement for the visual redesign. The only possible future replacement is the native structure selector’s presentation, and that should be justified by usability testing rather than aesthetics.

---

## P. Proposed implementation phases

No phase is authorized yet. The safe sequence, based on current coupling, is:

1. **Scope and visual-contract tests.** Establish a Classic root/scoping convention; capture screenshots at 1600/1512/1280/1024 and representative G2, Junction Structure, headwall, and long-schedule cases. Record tag/canvas bounds and PRO/CUT/Order baselines.
2. **Tokens and type roles.** Add/approve semantic roles, remove undefined-token traps, and assign application versus technical roles without adding fonts or changing layout metrics.
3. **Application chrome and title block.** Restyle topbar/mode tabs and restructure the persistent structure/job header. Keep all handlers and available-data constraints.
4. **Structure Configuration panel.** Restyle `DynamicForm` as generic property rows; relocate job/history presentation; verify every schema fallback and derived field.
5. **Drawing sheet and navigation.** Introduce material tones, validate multiply treatment, and restyle caption/arrows/expand control while keeping canvas bounds exact.
6. **Drafting callouts.** Change tag rendering only; browser-measure and tune band spacing at all target widths before any font files are introduced.
7. **Fabrication schedule.** Scope Classic schedule styling, retain every column, restyle bend expansion and review states, validate sticky/horizontal scrolling.
8. **Font decision and loading.** Only after metric-sensitive components are stable, self-host the approved families and rerun tag placement, truncation, and row-height checks.
9. **Responsive consolidation and accessibility polish.** Reduce redundant media queries carefully; verify keyboard focus, contrast, touch targets, reduced motion, fullscreen, and cross-product isolation.

Because an uncommitted slice already overlaps Phases 2, 4, and 5, the first authorized implementation step should be a review of that diff against this proposal—not additional styling layered on top.

---

## Q. Regression risks

| Risk | Why it can break | Required safeguard |
|---|---|---|
| Callout placement | Tag widths/heights are measured and drive band placement. | Real-browser geometry and screenshot tests after tag and font phases. |
| Hotspot/tag registration | Coordinates are percentages of the shrink-wrapped image canvas. | Never add padding/frame/object-fit changes inside `.diagram-canvas`; assert image and overlay bounds. |
| Row/tag identity | Index and `source_rule|rule_mark` connect panes. | Preserve keys, callbacks, pin toggle, and scroll-into-view behavior. |
| Bend expansion | Whole-row click and chevron behavior differ when other callers supply `onRowClick`. | Test Classic and PRO separately; preserve event propagation. |
| Shared CSS leakage | Generic selectors are used by PRO, Review, Order, and panels. | Classic root scoping plus before/after screenshots outside Classic. |
| Sticky header | Depends on current overflow ownership. | Keep overflow on the pane, not a newly boxed table wrapper. |
| Horizontal schedule access | Dense table relies on min-width and pane scrolling. | Verify far-right Notes and optional columns at each width. |
| Divider behavior | Grid columns are written inline; keyboard and persistence have bounds. | Preserve separator ARIA, pointer capture, arrow steps, reset, and storage key. |
| Edit-state DOM | Folded form stays mounted to retain partial input and disclosure state. | Hide/fold; do not conditionally unmount or duplicate inputs. |
| Review drafts | `ReviewTable` intentionally stays mounted while hidden. | Do not replace visibility behavior with conditional rendering. |
| Unit presentation | Schema values may be raw numbers, choices, or feet-inch strings. | Presentation suffixes must never change values sent to the engine. |
| Derived inputs | Some computed fields write back to a real source field on blur. | Preserve focus buffers and `toField` mapping. |
| Multiply blending | Can shift light fills and fails on dark backgrounds. | Gallery-wide visual acceptance; keep sheet light; provide a non-blend fallback. |
| Font metrics | Condensed faces can change tag bands, headers, and table widths. | Load fonts late and repeat geometry/accessibility testing. |
| Breakpoint consolidation | Equal-specificity rule order currently protects phone panning. | Consolidate only with visual and overflow regression coverage. |
| Test selectors | Tests rely on classes such as `.ws-bar`, `.ws-chip`, `.bar-tag-*`, `.row-selected`, `is-on`, and `inputs-folded`. | Preserve hooks during restyle or migrate tests in the same reviewed phase. |

---

## R. What must not change

- DynamicForm and schema-driven input logic;
- template values, parsing, validation, and derived-field write-back;
- generation, debounced drawings, drawing gallery order, and generated assets;
- drawing hotspot and tag-placement logic;
- all relevant marks shown on the drawing;
- row ↔ tag hover, selection, pinning, and scroll linkage;
- barlist columns, including A/B/C/D/G in the main table;
- optional J/K/O behavior where data exists;
- BendDiagram and bend expansion behavior;
- Edit dimensions/open-panel behavior;
- Export formats and actions;
- Review & correct and saved correction behavior;
- Ray;
- draggable drawing/barlist split and persisted preference;
- responsive access to the full drawing and fabrication data;
- PRO, CUT, OrderPage, SVG generation, drawings, engine, and deployment;
- no wizard, no separate pages, no dimension modal;
- no drawing tool rail, layers, viewport suite, SVG editor, or object inspector in this phase.

---

## S. Mock layouts

These are spatial and hierarchical mockups, not literal component specifications.

### S1. Setup — G2 Inlet

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ CNSTRUCT   Rebar Detail Generator       Classic   PRO   Cut              Recent jobs    User │
│                                           ━━━━━━━                                            │
├──────────────────────────────────────────────────────────────────────────────────────────────┤
│ G2 INLET                                                    CALTRANS D72B / D72C             │
│ PROJECT  __________________________    JOB  ______________                                  │
├──────────────────────────────┬───────────────────────────────────────────────────────────────┤
│ STRUCTURE CONFIGURATION      │                                                               │
│ G2 Inlet                  ▾  │                    G2 INLET — PLAN VIEW                       │
│ Caltrans D72B / D72C         │                                                               │
│ ──────────────────────────── │                            X                                  │
│                              │                          5'-6"                                │
│ GEOMETRY                     │                  ┌──────────────────┐                          │
│ ──────────────────────────── │          Y       │ ┌──────┬───────┐ │                          │
│ X exterior            5'-6" │     4'-5 3/8"   │ │      │ ||||| │ │                          │
│ Y exterior        4'-5 3/8" │                  │ │  L1  │ ||||| │ │                          │
│ Wall thickness            9" │                  │ │      │ ||||| │ │                          │
│                              │                  │ └──────┴───────┘ │                          │
│ INTERIOR — CLEAR             │                  └──────────────────┘                          │
│ ──────────────────────────── │                                                               │
│ X interior            4'-0" │                                                               │
│ Y interior       2'-11 3/8" │                                                               │
│                              │                                                               │
│ CONFIGURATION                │                                                               │
│ ──────────────────────────── │                                                               │
│ Wall height           4'-0" │                                                               │
│ Grate               Type 24▾ │                                                               │
│ Structures                1  │                                                               │
│ Advanced                  ›  │                                                               │
│                              │  ‹ PREVIOUS       PLAN & SECTION  1 / 5       NEXT VIEW ›     │
│ [      Generate detail     ] │                                                               │
└──────────────────────────────┴───────────────────────────────────────────────────────────────┘
   panel paper                    warm drawing sheet; no card boundary
```

### S2. Detailing — G2 Inlet

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ CNSTRUCT   Rebar Detail Generator       Classic   PRO   Cut              Recent jobs    User │
├──────────────────────────────────────────────────────────────────────────────────────────────┤
│ G2 INLET                                                    CALTRANS D72B / D72C             │
│ PROJECT  ____________________   JOB  __________   1 STRUCTURE                                │
│ ──────────────────────────────────────────────────────────────────────────────────────────── │
│ X 5'-6" · Y 4'-5 3/8" · 9" WALL · HEIGHT 4'-0" · TYPE 24     [Edit geometry] [Review] [Export▾]
├──────────────────────────────────────────────┬───────────────────────────────────────────────┤
│                                              │ MARK SIZE QTY LENGTH TYPE BEND   A   B   C D G NOTES
│      506 ───────►  G2 INLET — PLAN VIEW     │ ───────────────────────────────────────────── │
│     10-#5          ┌──────────────────┐       │ › 506 #5  10  5'-7½" ○   S6 ...               │
│      400 ───────►  │ ┌──────┬───────┐ │       │ › 400 #4   5  5'-5½" ⊔   2 0'-8" 4'-1½" ...   │
│      5-#4          │ │      │ ||||| │ │ ◄──── │ › 501 #5  14  7'-0"  ⊔   2 1'-0" 5'-0" ...    │
│    ■ 600 ━━━━━━━►  │ │  L1  │ ||||| │ │ 601   │ ▌ 600 #6  12  6'-0"  ⊔   2 1'-0" 4'-0"   1'-0" Y horiz., top 2 ft
│     12-#6          │ │      │ ||||| │ │ 12-#6 │ › 601 #6  12  7'-0"  ⊔   2 1'-0" 5'-0"   1'-0" X horiz., top 2 ft
│     wall horiz (Y) │ └──────┴───────┘ │       │ › 500 #5  14  6'-0"  ⊔   2 1'-0" 4'-0"   1'-0" Y horiz., below
│     top 2'-0" zone └──────────────────┘       │ › 502 #5  26  6'-3"  ⌐   8 1'-0" 5'-3"         H wall leg
│                                              │                                               │
│ ‹ PREVIOUS      PLAN & SECTION 1 / 5  NEXT ›│                                               │
└──────────────────────────────────────────────┴───────────────────────────────────────────────┘
   warm drawing sheet                         draggable divider   fabrication schedule paper
```

### S3. Edit dimensions — G2 Inlet

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ G2 INLET · CALTRANS D72B / D72C     PROJECT ______  JOB ______  1 STRUCTURE                  │
│ X 6'-6" · Y 4'-5 3/8" · 9" WALL · HEIGHT 4'-0" · TYPE 24   [Hide geometry] [Review] [Export▾]
├───────────────────────┬────────────────────────────────┬─────────────────────────────────────┤
│ STRUCTURE CONFIG.     │                                │ MARK SIZE QTY LENGTH TYPE BEND A B C D G
│ G2 Inlet           ▾ │      G2 INLET — PLAN VIEW     │ ────────────────────────────────────
│ ───────────────────── │               X                │ › 506 #5  10  6'-7½" ...             │
│ GEOMETRY              │             6'-6"              │ › 400 #4   7  6'-5½" ...             │
│ ───────────────────── │      ┌───────────────────┐     │ ▌ 600 #6  12  6'-0"  2 1'-0" 4'-0" ...
│ X exterior     6'-6" │      │ ┌──────┬────────┐ │     │ › 601 #6  12  8'-0"  2 1'-0" 6'-0" ...
│                ━━━━━  │      │ │      │ |||||| │ │     │ › 500 #5  14  6'-0"  2 1'-0" 4'-0" ...
│ Y exterior 4'-5 3/8" │      │ │  L1  │ |||||| │ │     │ › 502 #5  30  6'-3"  8 1'-0" 5'-3" ...
│ Wall thick.        9" │      │ └──────┴────────┘ │     │                                     │
│ X interior     5'-0" │      └───────────────────┘     │                                     │
│ Y interior 2'-11 3/8"│                                │                                     │
│ CONFIGURATION         │                                │                                     │
│ Wall height    4'-0" │                                │                                     │
│ Grate        Type 24▾ │                                │                                     │
│ Structures         1  │                                │                                     │
│ [ Generate detail ]  │ PLAN & SECTION  1 / 5          │                                     │
└───────────────────────┴────────────────────────────────┴─────────────────────────────────────┘
```

The focused X exterior row uses the accent baseline. The existing drawing refresh may update while values change; generation remains the approved action that recalculates/folds the workspace. If three columns become unusably narrow near 1024px, preserve all three regions by stacking configuration above the existing drawing/schedule arrangement rather than hiding data.

---

## T. Final recommendation

CNStruct Classic should feel like a detailer’s working desk translated into a precise desktop application: a warm sheet carrying the structure and drafting callouts, a ruled fabrication schedule dense enough for real production work, and a compact work-order header that makes the structure, job, configuration, and available actions immediately legible. Application chrome should be neutral, sans-serif, sentence case, and quiet; technical values should have a distinct drafting voice without turning the whole product into a code editor. Color should appear only when the user is focusing, linking a mark to a row, reviewing a correction, or resolving a warning. The completed redesign should feel modern because it is fast, stable, clear, and disciplined—not because it resembles a modern SaaS template.

**Stop condition:** Review and approve/revise this direction before any production frontend work, font addition, drawing change, package installation, deployment, or SVG-interaction design proceeds.
