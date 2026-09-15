# CNStruct Classic: Visual System Proposal

> Historical design/report snapshot. Status and recommendations below describe
> that work at its recorded date, not current deployment or authorization.
> Current direction and priorities: [Mission](MISSION.md), [Roadmap](ROADMAP.md).

Status: PROPOSAL, not implemented. 2026-09-12.
Scope: presentation only. The Classic workflow (setup, detailing, edit) and all
product logic are approved and untouched.

Everything here is grounded in `desktop/src/App.css`, `desktop/src/index.css`,
`desktop/src/App.tsx` and the components under `desktop/src/components/`.
Line numbers are from the tree at commit `0e321d3`.

---

## A. Current-state diagnosis

The interface is functionally strong and visually undecided. It borrows from
three vocabularies at once (a SaaS component library, a developer tool, and a
half-started "engineering formal" pass) and the seams show. Specifics:

### A1. Monospace is doing the job of a whole type system

`--mono` appears in 28 rules. It is used for the mode switch
(`.mode-switch-btn`, line 60), every section label (`.control-label`, 1187),
every field label (`.field label`, 1274), every input value
(`.field-input`, 1203), the Advanced expander (1295), the Generate button
(`.btn-generate`, 1384), the standard-table button (1308), the header chips
(`.ws-chip`, 4552) and the callouts. When labels, buttons, values, navigation
and annotations all share one voice, nothing has hierarchy. This is the single
largest reason the app reads as a developer tool: a monospace label above a
monospace box with a monospace button under it is what a terminal form looks
like.

The only two places the current mono is earning its keep are the schedule
values (tabular alignment of `4'-0"` under `5'-10"`) and the bar marks.

### A2. The palette is Tailwind

`App.css` carries 83 distinct hard-coded hex colours. The most frequent after
white are `#dc2626`, `#92400e`, `#f59e0b`, `#b45309`, `#2563eb`, `#16a34a`,
`#166534`, `#7c3aed`, `#111827`: these are Tailwind's red-600, amber-800,
amber-500, amber-700, blue-600, green-600, green-800, violet-600, gray-900,
verbatim. Alerts (1789), review tints (`#fff7ed`), the standard-table picker
(`#fde68a`, `#fef3c7`), status pills and PRO/CUT chrome all draw from it.
That palette is what makes an app look like every other React app; it is the
fingerprint the brief is asking to remove.

Meanwhile the token file (`index.css`) defines eight tokens and calls the
near-black `--accent`. There is no interaction colour at all: focus rings are
`rgba(26,26,26,0.15)` (line 1252), the hovered callout uses an untokenised teal
`rgba(28,95,122,0.14)` (3428), and selection tint is `#eef2ff` (Tailwind
indigo-50).

Three tokens are referenced but never defined anywhere: `--text` (9 uses),
`--fg` (2), `--surface-2` (3). Rules like `.expand-btn:hover { color: var(--text) }`
(1509) and `.bend-detail-svg { color: var(--text) }` silently resolve to
`inherit`. This is not a visual bug you can see; it is a sign the stylesheet
grew without a system.

### A3. Corners and shadows argue with each other

18 distinct `border-radius` values (8px x41, 6px x28, 7px x18, 10px x15,
0 x14, 999px x13 ...). Somebody already pushed the inputs, topbar and Generate
button to `border-radius: 0` (an engineering move), but the export menu items
are 7px, the alerts 8px, the standard-table picker 12px, the old
`.table-wrap` 10px, pills 999px. 38 `box-shadow` rules. The result is that
the square inputs look like an exception rather than the rule.

### A4. Callouts are cards

`.bar-tag` (3410) is a white box with a 1px border sitting on the drawing.
The last polish pass compacted it, but it is still a rectangle with a
background, a border and a mark line in letter-spaced uppercase mono. Real
callouts are lettering on a leader. The card treatment is why twelve of them
read as a widget cluster instead of a detail.

### A5. The schedule wears a black header

`table.barlist th` (1475) is white-on-near-black. On a light page that is the
heaviest element on screen, heavier than the drawing, and it is the one thing
on a shop schedule that is never black. The zebra striping
(`tr:nth-child(even)`, 1464), the rounded card wrapper, and the centred text in
numeric columns are all data-table defaults, not schedule conventions.

### A6. Everything is the same white

`--panel: #ffffff` is the inputs pane, the results pane, the drawing background
(matplotlib `_BG = "white"`), the table and the callouts. With no tonal
difference between chrome, work surface and paper, the eye has nothing to
organise by. The drawing does not read as a sheet on a desk; it reads as an
image in a div.

### A7. The setup panel is a stack of web inputs

`.field` is label-above-42px-box in a two-column grid (`.form-grid`, 1266).
Project and Job # sit in the same grid style directly under the structure
picker (`.job-row`, 1257), so job metadata and wall thickness are visually
peers. Saved Jobs is a list of buttons at the bottom of the same column. The
structure picker is a 2px-bordered `<select>` at 1.05rem, the loudest control
on the page.

### A8. Technical debt that makes a redesign risky

- `App.css` is 4,800 lines, one file, Classic + PRO + CUT + order page + AR
  page + admin panels, with 19 `@media` blocks at 10 different widths
  (1100, 900, 860, 820, 720, 700, 640, 559, 520, and pointer:coarse).
- Shared classes: `table.barlist`, `.table-wrap` and `.btn-export` are used by
  `CnstructPro.tsx` and `ReviewTable.tsx`; `.field-input`, `.form-grid`,
  `.control-label`, `.btn-generate` and `.diagram-img` are used by
  `OrderPage.tsx` (the public contractor order form). Restyling those
  selectors restyles PRO and the order page too.
- The callout placer (`DiagramBarTags.tsx`) measures `offsetHeight` and
  `offsetWidth` of each tag to lay out the bands. Any font or padding change
  on `.bar-tag` changes placement.
- Hotspot and callout positions are percentages of `.diagram-canvas`, which
  shrink-wraps the `<img>`. Anything that changes the image's rendered box
  (padding on the img, object-fit, a frame inside the canvas) breaks both.
- Tests assert on class names: `.ws-bar`, `.ws-chip`, `.bar-tag-mark`,
  `.bar-tag-detail`, `row-selected`, `is-on`, `is-selected`, `.ws-drawing`,
  `.ws-barlist`, `inputs-folded`, and on `getByLabelText` through
  `label[htmlFor]`.

---

## B. Design principles

1. **Lettering, not labels.** Text on the drawing and in the schedule is
   drafting lettering: it sits on the sheet, it does not live in a box. Chrome
   text is application text and stays out of the sheet's voice.

2. **Two voices only.** One application face for everything you click, read
   and navigate. One technical face for everything that is a mark, a
   dimension, a size, a quantity or a length. A third voice is a mistake.

3. **Rules over boxes.** Hierarchy comes from line weight and spacing, the way
   a sheet does it: object lines, dimension lines, hairlines. A border is a
   decision, not a default. Nothing in Classic has a radius over 2px.

4. **Ink on paper.** Near-black on a warm sheet with technical greys. Colour
   means something or it is not there. There are exactly three chromatic
   tokens and each has a job.

5. **Density is organised, not reduced.** A schedule row is 28px because a
   detailer reads sixteen columns at once, not because we are hiding
   something. Whitespace separates groups; it does not pad components.

6. **The sheet is the surface.** The drawing is the thing you are working on.
   Chrome recedes; the sheet advances. Panels do not float over it.

7. **Same room, different mode.** Setup, editing and detailing are the same
   workspace rearranging itself. Nothing navigates, nothing fades in over a
   scrim, nothing becomes a wizard.

8. **Would it pass on a plan set?** If an element would look at home in a
   writing app, ask what a title block, a section bubble or a bar schedule
   would do instead.

---

## C. Typography system

### C1. Roles

| Role | Face | Where |
|---|---|---|
| Application | neutral grotesque | topbar, mode switch, buttons, field labels, group headings, notes column, hints, alerts, menus, Ray, dialogs |
| Technical | tabular mono | bar marks, sizes, quantities, cut lengths, A/B/C/D/G, dimension VALUES inside inputs, chip values in the header, bend numbers |
| Lettering | condensed grotesque, tabular | callout text on the drawing, view titles ("PLAN VIEW"), section identifiers, the sheet index |

The third row is the one that matters most and is easy to get wrong. A
monospace callout on a drawing looks like code annotating a picture. Drawing
lettering is single-stroke, slightly condensed, and reads as part of the
drawing. A condensed cut of the application family gets that without adding a
new visual voice.

### C2. Candidate faces (no dependency added in this task)

Recommendation: **IBM Plex** as one family in three cuts.

- Plex Sans for application text
- Plex Mono for technical values (true tabular figures, clear 0/O and 1/l)
- Plex Sans Condensed for drawing lettering

One design system, one licence (OFL), self-hostable under `desktop/public/`
so it lives inside the existing CSP and never touches a CDN. Plex was designed
for a technical company and reads as engineering rather than as a startup.

Alternatives, if Plex is rejected on taste:

- Application: Source Sans 3, Public Sans. Not Inter: it is the default face
  of every AI product and would undo the point of the exercise.
- Technical: Source Code Pro, or Plex Mono alone.
- Lettering: Barlow Semi Condensed, Roboto Condensed.

Interim (Phase 1, before any font ships): keep the system stack for
application text, keep `ui-monospace` for technical values, and add the
tabular-nums and tracking rules now. The roles are the system; the file is a
later swap.

### C3. Scale

Base 13px for application text (this is desktop engineering software, not a
blog). Steps: 11 / 12 / 13 / 15 / 18. Technical values sit one step under the
surrounding application text so a value never shouts at its label.

| Token | Size | Weight | Use |
|---|---|---|---|
| `--t-caption` | 11px | 500, +0.04em, uppercase | group headings in the property panel, schedule column heads |
| `--t-ui` | 13px | 400 | labels, buttons, notes, menus |
| `--t-ui-strong` | 13px | 600 | button text, selected items |
| `--t-title` | 15px | 600 | structure name in the title block |
| `--t-value` | 12.5px mono, tabular | schedule cells, input values |
| `--t-mark` | 12.5px mono, 700 | bar marks |
| `--t-letter` | 11px condensed, tabular | callouts |
| `--t-letter-strong` | 12px condensed, 700 | the mark on a callout |

### C4. What stops using monospace

- `.mode-switch-btn` (Classic / PRO / Cut). Application text, sentence case.
- `.control-label`, `.form-group-label`. Application caption.
- `.field label`. Application text, not uppercase.
- `.btn-generate`, `.btn-stdtable`, `.ws-edit`. Application text. "Generate
  detail", not "GENERATE BARLIST" letter-spaced 1.6px.
- `.template-select`. Application title weight.
- `.advanced-section > summary`.
- `.ws-structure` and `.ws-chip` LABELS. The values in the chips stay
  technical.
- Input boxes for text fields (Project, Job #, notes). Only fields whose
  schema says `is_feet_inches` or carries a `(in)`/`(ft)` unit render their
  value in technical type. That rule is already computable from the same
  `InputField` data `workspace.ts` reads.

---

## D. Colour system

Semantic tokens, all in `index.css`, replacing the 83 hexes over the phases.

| Token | Value | Role |
|---|---|---|
| `--ink` | `#1a1a1a` | primary text, object lines, primary button fill |
| `--ink-2` | `#4a4a4a` | secondary text, dimension values in the schedule |
| `--ink-3` | `#7a7a7a` | tertiary: captions, hints, disabled |
| `--sheet` | `#f6f4ef` | the drawing surface. Warm, low chroma. See H2. |
| `--paper` | `#fbfaf7` | panels that hold engineering content (property panel, schedule) |
| `--chrome` | `#efeeea` | application chrome behind panels |
| `--rule` | `#1a1a1a` | object line (heavy rule) |
| `--rule-2` | `#c9c6bf` | dimension line, panel separators |
| `--rule-3` | `#e5e2db` | hairline: row rules, hidden lines |
| `--accent` | `#245e8f` | interaction: selection, focus, active nav, hovered callout |
| `--redline` | `#b3261e` | review and correction. Literally what a detailer calls a markup. |
| `--warn` | `#8a5a00` | engine warnings, review flags on rows |

The warm greys are the point: `#f6f4ef` next to `#1a1a1a` reads as paper and
ink; `#f4f4f4` next to `#1a1a1a` reads as a website.

### Where accent appears

- The selected schedule row's left rule and the pinned callout's leader.
- The hovered callout and its leader.
- Focus on an input (a 2px underline, not a glow).
- The active mode in the switch, as a 2px underline, not a filled pill.
- The divider grip on hover.

### Where accent does not appear

- Buttons. Primary is ink. There is no blue button in Classic.
- Headings, chips, the title block.
- The drawing itself. The engine draws in `_OUTLINE #1a1a1a` and
  `_REBAR #333`; nothing in the chrome competes with it.
- Links inside notes or hints.

### Redline

`--redline` is for Review & correct only: the button's outline at rest, its
fill when review mode is active, the edited-cell marks in `ReviewTable`, the
`*` on an edited mark. It is not used for errors; an engine error is a warning
in `--warn` with an ink message, not a red banner.

---

## E. Border and line-weight system

Borrowing the sheet's own hierarchy. Three weights, one colour family.

| Weight | Token | Drawing analogue | UI use |
|---|---|---|---|
| 1px `--rule` | object line | outline of the structure | topbar bottom edge, the rule under the title block, the rule under a property-group heading, the rule under the schedule header, selected-row left rule (2px) |
| 1px `--rule-2` | dimension / leader | dimension lines | panel edges (property panel right edge, divider), input underline at rest, callout leaders at rest |
| 1px `--rule-3` | hidden / hatch | hidden lines | schedule row rules, chip separators, hairlines between fields |

Rules:

- **Panels** have one edge, on the side facing the sheet, in `--rule-2`. No
  four-sided borders. No shadows.
- **Inputs** are underlined, not boxed. Rest: `--rule-2` underline. Hover:
  `--ink` underline. Focus: 2px `--accent` underline. The value is the visible
  thing, the field is implied by the rule beneath it, as on a form printed on
  a sheet. Selects show a small ink chevron at the right; numeric fields show
  no spinner.
- **Buttons** are 1px `--ink` outline (secondary) or `--ink` fill (primary),
  radius 0. Review is 1px `--redline` outline. Quiet buttons are text with an
  underline on hover.
- **Tables** have a heavy rule under the header, hairlines between rows, no
  outer border, no rounded wrapper, no zebra.
- **The drawing viewport** is a region of `--sheet`, edge to edge inside its
  pane, with no frame. The sheet colour is the boundary.
- **Popovers** (export menu, hotspot editor) are the one place a shadow is
  allowed: `0 4px 12px rgba(26,26,26,0.14)`, 1px `--rule-2` border, radius 2px.
  They float; everything else is laid on the desk.
- **Radius**: 0 everywhere, 2px on popovers, 50% on the view dots. Nothing
  else.

---

## F. Spacing and density

Base 4. Scale: 2 / 4 / 8 / 12 / 16 / 24 / 32.

| Layer | Vertical rhythm | Horizontal |
|---|---|---|
| Application chrome (topbar, title block) | 44px topbar, 40px title block | 16px pane gutter |
| Panel padding | 16px top, 12px sides | |
| Engineering group (Geometry, Configuration) | 24px above heading, 8px heading to first row | |
| Property row (label + value) | 30px tall, 0 gap, hairline between | label 96px column, value fills |
| Schedule header | 30px | 6px cell padding |
| Schedule row | 28px | 6px cell padding, 4px on numeric columns |
| Expanded bend row | 12px inset | |
| Callout | 11px lettering, 1.2 line height, 2px from leader | |
| Between drawing and schedule | 10px divider | |

The property row is the unit that most changes the feel: 30px rows with a
hairline instead of 42px boxes with 16px grid gaps takes the G2 panel from
roughly 620px tall to roughly 380px, without a smaller font, because the box
and the gap were the waste, not the type.

---

## G. Setup panel redesign

### G1. Concept

The panel is a **structure configuration sheet**, not a form. It has a header
identifying the structure and its standard plan, then property groups, each a
ruled block of label/value rows, then one action.

```
G2 INLET                                    ▾
Caltrans D72B                              (structure picker, collapsed)
────────────────────────────────────────────  ← object line

GEOMETRY
────────────────────────────────────────────  ← object line under heading
X exterior            5'-6"
Y exterior            4'-5 3/8"      (derived, editable)
Wall thickness            9"
X interior            4'-0"          (derived)
Y interior            2'-11 3/8"     (derived)
Wall height           4'-0"

CONFIGURATION
────────────────────────────────────────────
Grate                 Type 24           ▾
Structures            1

Advanced                                    ›

            ┌──────────────────────────────┐
            │       Generate detail        │   ← ink fill, app text
            └──────────────────────────────┘
```

Labels in application text, left column, `--ink-2`. Values in technical type,
right-aligned to a shared column so the dimensions stack. Derived values
(`kind: 'derived'` in `templateLayouts.ts`) show in `--ink-3` with the same
underline so it is clear they are editable but computed. Each row is
underlined by a `--rule-3` hairline; the underline of the focused row becomes
2px `--accent`.

Units are shown as part of the value (`9"`), never as a separate suffix
badge. The value formatting is exactly what `displayValue()` in
`lib/workspace.ts` already does for the header chips, so the panel and the
header agree by construction.

### G2. Generic structure (works for all 32 templates)

The renderer stays `DynamicForm`. What changes is what it emits per group and
per field:

- `TemplateLayout` groups become ruled blocks: heading in `--t-caption`,
  object line under it, rows beneath. Templates without a layout fall back to
  `InputField.group`, which is the existing behaviour.
- Every field renders as one row: `<label>` left, control right. Same DOM as
  now (`label[htmlFor]` and `#f_<name>` ids are load-bearing for tests and
  accessibility), different CSS.
- Value type is chosen from the schema: `is_feet_inches`, or a label unit
  `(in)`/`(ft)`, or `dtype` int/float, renders in technical type
  right-aligned; `str` without a unit renders in application text
  left-aligned; choices render as an underlined select with an ink chevron;
  bool renders as a row whose value is a small ink square toggle, not a
  browser checkbox.
- The two-column `.form-grid` goes away. Two dimensions side by side looked
  like a web form; a stacked list with aligned values looks like a schedule.
  Where a template has a natural pair (X / Y), the pair is two adjacent rows
  under one sub-heading, which the existing `Interior (clear)` group already
  does.
- `Advanced` is a quiet disclosure row at the end of the last group, not a
  ruled heading of its own.
- The structure picker is not a giant select. It is the panel's header:
  the current name in `--t-title`, the standard plan reference under it in
  `--t-caption` (from `TemplateIndexEntry.plans`, which the app already
  fetches for search), and a chevron. Clicking opens the existing grouped
  list as a popover with the find-by-sheet search box at its top. Nothing
  about the selection logic changes; `setSelected` is the same call.

### G3. Project and Job #

They leave the geometry panel. They are work-order metadata and belong in the
title block (Section K), where they are editable inline: clicking `JOB` or the
project name turns the text into an underlined field in place. The `job`
state and `setJob` are unchanged. In setup state, before a barlist exists, the
title block is still rendered (with the structure name and empty job fields),
so the fields exist from the start and the user is never hunting for them.

### G4. Saved jobs

The `side-jobs` list moves out of the panel into a "Recent" popover behind a
quiet button in the topbar. The panel is for the structure being configured;
six unrelated jobs under the Generate button competed with it.

### G5. Focus, hover, error

- Hover: underline `--rule-2` to `--ink`.
- Focus: underline 2px `--accent`; label stays `--ink-2`.
- Invalid (engine rejects on generate): the row's underline goes `--warn`
  and the message renders as a one-line note under the row in `--warn`,
  application text. No red box.
- Read-only derived: value `--ink-3`, underline unchanged, cursor text.

---

## H. Drawing workspace redesign

### H1. The sheet

The drawing pane's background becomes `--sheet` (`#f6f4ef`), edge to edge,
no frame, no radius, no shadow. The application chrome around it is
`--chrome`, so the sheet is the lighter, warmer region and reads as the work
surface. The property panel and the schedule are `--paper`, a half-step
between, so the three regions separate tonally without any borders.

### H2. Making the drawing sit on the sheet

The engine saves every drawing with an opaque white background
(`web/diagram_gen.py` line 328: `savefig(... facecolor=_BG)`, `_BG = "white"`),
and the standard-plan bases in `static/diagrams/` are RGB with no alpha. On a
warm sheet that would show as a white rectangle with a drawing in it.

The fix is CSS, and the codebase already uses it: `.bend-figure` (line 1620)
sets `mix-blend-mode: multiply` with the comment "drops the white background
into the panel so the figure reads as drawn on it rather than pasted over
it". Apply the same to `.diagram-img`. White becomes the sheet; ink stays ink;
the concrete grey `#d4d4d4` multiplies to a slightly warm grey, which is
right. No engine change, no PNG change, no transparency work.

Evaluated and recommended. The one caveat: `multiply` on an `<img>` with
absolutely positioned overlay children (`DiagramHotspots`, `DiagramBarTags`)
is fine because they are siblings of the img inside `.diagram-canvas`, not
children of it. Verified in the current tree.

### H3. Drawing title

The matplotlib title ("G2 INLET, PLAN VIEW") is inside the image and stays.
The app-side caption under the drawing (`.diagram-caption`) becomes the
**sheet index**: bottom-left of the sheet, `--t-letter`, the current view
name, then the dots as sheet tabs. No centred uppercase muted caption; it
sits where a sheet number sits.

```
                                                    ⤢
   [ drawing, multiplied onto the sheet ]

 ‹                                                     ›

 PLAN & SECTION   ● ○ ○ ○ ○
```

The chevrons keep their destination names on hover (that is good and stays).
They lose their 108px hit area and become 40px lettering-weight chevrons
inside the sheet margin.

### H4. Whitespace

The sheet keeps a fixed margin (the tag gutter, already computed) and the
drawing is centred in what remains. The margin is sheet, not chrome, so
callouts hanging in it look like they are on the paper.

### H5. Selection

Nothing on the sheet is selected by the sheet itself in this phase. Selection
lives in the callouts (Section I) and the schedule (Section J). The future
tool rail and object model are deliberately not designed here; the sheet
region, the margin and the lettering face are the affordances they will
attach to.

### H6. The expand (`⤢`) and fullscreen

Stays. Fullscreen becomes a full-window sheet: `--sheet` background, the
same lettering, callouts with their notes in flow (already the case).

---

## I. Bar callout redesign

Placement, identity (`source_rule|rule_mark`), band layout, hover/pin state and
the note block are all unchanged. This is the rendering of one tag.

### I1. Default

No background, no border. Lettering on the sheet, leader in `--rule-2` with a
solid head on the bar. Mark heavy, call light.

```
  600                                 ●───────────────┐
  12-#6                                                │
──────────────►                                    (bar)
```

Left band (text right-aligned against the leader's tail):

```
            600 ──────────────►
          12-#6
```

Right band:

```
◄────────────── 600
                12-#6
```

`12-#6` is the shop call: quantity, dash, size. Length is not on the default
tag; it is in the schedule row the tag points to, and the note block carries
it when expanded. This is what a placement drawing prints.

### I2. Hover

The leader goes `--accent` and 1.5px; the mark goes `--accent`; the note
block appears under the call in `--t-letter`, still no box, with a
`--sheet` knockout behind the text only where it would cross a drawing line
(a 2px text-shadow in the sheet colour does this without a rectangle). Every
other callout drops to 40% opacity.

```
            600 ──────────────►      (accent)
          12-#6
   wall horiz (Y)
   top 2'-0" zone
```

### I3. Pinned

Same as hover, plus a small filled square at the leader's tail (the way a
section bubble is filled when it is the one being read), and it holds after
the pointer leaves. The schedule row it belongs to carries the same accent
rule. "PINNED" as a word goes away; the filled tail and the persistent
accent are the state.

```
          ■ 600 ──────────────►
          12-#6
   wall horiz (Y)
   top 2'-0" zone
```

### I4. Crowded drawings

The placer's spill to top and bottom bands is unchanged. Without the box each
tag is 24px tall instead of 28 to 32, which is 15 to 25 percent more tags per
band before spill. On the phone sheet (which pans) the lettering drops one
step; nothing else changes.

### I5. Knockout rule

A callout gets a knockout (the `--sheet`-coloured text-shadow) only where the
placer has put it inside the image bounds. In the gutters, which is where
they almost always land, there is nothing to knock out and the text is bare.

---

## J. Fabrication schedule redesign

The barlist is a schedule. A/B/C/D/G stay in the row. Nothing moves behind the
expander.

### J1. Header

Not black. `--paper` background, `--t-caption` text in `--ink-2`, a 1px
`--rule` (object line) under it. Sticky, as now. Column heads are aligned the
way their column is aligned (numeric heads right-aligned over right-aligned
numbers).

```
    MARK   SIZE  QTY  LENGTH   TYPE    BEND       A       B       C       D       G   NOTES
────────────────────────────────────────────────────────────────────────────────────────────
```

### J2. Rows

28px. Hairline `--rule-3` between rows. No zebra. Mark in `--t-mark` (mono
bold, ink). Size, qty, length, bend number and A to G in `--t-value`, tabular,
right-aligned; A to G in `--ink-2` so the cut length reads first. Notes in
application text, `--ink-2`, left-aligned, allowed to wrap to two lines.
The row expander chevron stays in its 1% column.

```
 ›  600    #6   12   6'-0"   [⊔]     2   1'-0"   4'-0"                   1'-0"   Y Horz Top 2ft @4oc, 1ft hook EE
 ›  601    #6   12   7'-0"   [⊔]     2   1'-0"   5'-0"                   1'-0"   X Horz Top 2ft @4oc, 1ft hook EE
```

### J3. Shape thumbnail

The `.shape-img` loses its border, radius and white fill and gets
`mix-blend-mode: multiply`, so it is a small drawing on the paper, not a
framed icon. 60px wide at 28px row height.

### J4. Selected and hover

Hover: row background `--rule-3` at 50%. Selected: 2px `--accent` rule on
the row's left edge, background `--accent` at 6%. The review-flagged row
tint (`#fff7ed`) becomes `--warn` at 6%. Edited rows (`*` on the mark) use
`--redline` for the asterisk only.

### J5. Expanded bend row

Stays exactly as `BendDiagram` renders it. Its container loses the
`#f6f7f9` fill and gets `--paper` with a 12px inset and a hairline above and
below, so it reads as a detail inset on the schedule rather than a drawer.
The letter labels (`.bend-outline-label`) switch from ui-monospace to the
technical face for consistency; the geometry is untouched.

### J6. Scrolling

Sticky header and the pane's own horizontal scroll are unchanged. The
min-width floor on the table stays; the notes floor stays.

### J7. The review table

`ReviewTable` shares `table.barlist`. It inherits all of the above and its
own edited-cell treatment moves to `--redline`. This is the one place the
schedule's redline colour is load-bearing.

---

## K. Structure and job header

What the folded panel leaves behind. Modelled on a title block, built only
from data the app already holds.

Available now: template name (`selected`), standard plan
(`TemplateIndexEntry.plans` from the index the search box already fetches),
project and job number (`job.project`, `job.jobNo`), the summary chips
(`summarizeInputs`), the number of structures (a chip), mark and bar counts
(`result.mark_count`, `result.total_bars`, currently hidden by request),
detailer name (`profile.detailer_name`). Not available: revision, sheet
number, date of issue, checker. None of those are shown.

```
G2 INLET                                   Caltrans D72B
PROJECT  Hwy 99 at Elk Grove    JOB  24-183    1 STRUCTURE
─────────────────────────────────────────────────────────────────  object line
X 5'-6"  ·  Wall height 4'-0"  ·  9" Wall  ·  Type 24
                                     [ Edit geometry ]   [ Review ]   [ Export ▾ ]
```

At desktop width this is two 20px lines plus the chip line, inside a 40px
title block plus a 28px strip; on narrow widths the chip line scrolls and the
buttons drop to short labels, exactly as they do today.

- Structure name in `--t-title`, application face. The plan reference in
  `--t-caption`, right-aligned on the same line.
- PROJECT and JOB are caption labels followed by application-text values,
  editable in place (Section G3). When empty they read `PROJECT  ______`, an
  underlined empty field, so it is obvious they are there to fill.
- The chip line is the current `summarizeInputs` output. Labels in
  application caption, values in technical type. Separators are `·` in
  `--rule-2`.
- Actions right-aligned: quiet, secondary, primary-ish (Section L).

The hierarchy answers the four questions in order: what (name + plan), whose
(project + job), how configured (chips), what next (actions).

---

## L. Buttons and controls

| Kind | Treatment | Examples |
|---|---|---|
| Primary | `--ink` fill, `--paper` text, `--t-ui-strong`, 8px 16px, radius 0 | Generate detail, Export |
| Secondary | 1px `--ink` outline, `--ink` text, same padding | Edit geometry, Hide geometry, Close |
| Review | 1px `--redline` outline, `--redline` text; active: `--redline` fill, paper text | Review & correct / Exit review |
| Quiet | text only, `--ink-2`, underline on hover, no padding box | Recent, View all, Advanced, Ask Ray (row), menu items |
| Segmented | text tabs, active is `--ink` with a 2px `--accent` underline, no pill fill | Classic / PRO / Cut |
| Select | underlined value with an ink chevron, popover list on open | structure picker, grate type |
| Toggle | 12px ink square, filled when on | bool fields |

Sentence case throughout. No letter-spaced uppercase on buttons. No
all-caps monospace `GENERATE BARLIST`.

Disabled: `--ink-3` text, `--rule-2` outline, no fill.

---

## M. Setup, editing and detailing

One token set, one title block, three arrangements. The workspace changes
what occupies its columns; nothing changes colour to announce the mode.

**Setup.** Left: configuration sheet on `--paper`, right edge `--rule-2`.
Right: the sheet, with the drawing multiplied onto it, sheet index at the
bottom. Title block above both, with empty job fields. No schedule pane. The
Generate button is the only primary control on screen.

**Detailing.** The configuration sheet folds (`inputs-folded`, unchanged
mechanism). The title block gains the chip line and the action group. Left:
sheet. Divider. Right: schedule on `--paper`. Callouts on, schedule rows
ruled. Primary control is now Export; Generate is gone because the panel is.

**Editing.** Edit geometry unfolds the configuration sheet back into the left
column; the sheet and schedule stay. Three columns, same tokens. The
Generate button reappears in the panel as the primary control; Export stays
in the title block. Changing a value re-renders the drawing live on the
sheet (existing debounced fetch) with nothing else moving.

The transition is a column appearing or folding. No opacity fade across the
whole workspace, no slide-in panel, no modal. If motion is wanted, a 120ms
width transition on the grid column is enough and it respects
`prefers-reduced-motion` (a rule already present at line 2145).

---

## N. Responsive behaviour

Keep the current breakpoints' intent; consolidate the file to three.

| Width | Layout | Notes |
|---|---|---|
| 1600 | title block one line; sheet 55 / schedule 45; all 16 columns and notes visible | full labels |
| 1512 | same; notes column reaches the pane edge, ~90px horizontal scroll for Ask Ray | full labels |
| 1280 | same two panes; schedule scrolls ~190px to reach notes; divider drag is the remedy | full labels; chip line may truncate one chip |
| 1024 | stacked (`≤1100`): sheet full width with top and bottom tag bands, schedule below, page scrolls | full labels; header may wrap to two lines |
| ≤700 | one-row title block with short labels; sheet pans sideways inside its pane; tags on | current behaviour, retained |

Consolidation target: `1100` (stack), `860` (form controls to 16px, single
column property rows already single), `700` (phone). The 559, 520, 640, 720,
820 and 900 blocks each exist for one component and can be folded into those
three. `pointer: coarse` stays for the Ask Ray button.

---

## O. Existing component mapping

| Component | Verdict | Why |
|---|---|---|
| `App.tsx` workspace state (`inputsOpen`, `split`, `tagPinned`, `tagHover`) | KEEP | approved logic |
| `lib/workspace.ts` | KEEP, extend | `displayValue` becomes the value formatter for the property panel too |
| `.topbar` + `ModeSwitch` | RESTYLE | drop mono, drop pill fill, underline tab; same DOM |
| `.ws-bar` (title block) | RESTRUCTURE | becomes two lines (identity + job) plus chip line; gains inline job fields; same state |
| `<aside className="panel inputs">` | RESTRUCTURE | structure picker becomes the panel header; job row and saved jobs leave; groups become ruled blocks |
| `DynamicForm` | RESTYLE | same DOM per field, new CSS; value-type rule from schema; grid becomes rows |
| Structure `<select>` | REPLACE (presentation) | popover list with the existing search box at top; `setSelected` unchanged |
| `.job-row` | REPLACE | inline fields in the title block |
| `.side-jobs` | RESTRUCTURE | Recent popover in the topbar; `onOpenRun` unchanged |
| `.diagram-wrap / stage / canvas / img` | RESTYLE | sheet background, `multiply` on the img, caption becomes sheet index; canvas box untouched |
| `.diagram-flag`, `.diagram-dots` | RESTYLE | lettering weight, smaller hit area, dots as sheet tabs |
| `DiagramHotspots` | KEEP | positions are canvas percentages; untouched |
| `DiagramBarTags` placer | KEEP | measures the new tag box, which is smaller; no logic change |
| `.bar-tag` rendering | RESTYLE | no box; mark + call; leader accent on state; note block stays out of flow |
| `.ws-gutter` | RESTYLE | `--rule-2` line, `--accent` grip on hover |
| `BarlistTable` | RESTYLE | header, rules, alignment, thumbnail; DOM and columns unchanged |
| `BendDiagram` / `BendOutline` | KEEP | letter face only |
| `ReviewTable` | RESTYLE | inherits schedule treatment; redline for edits |
| `.export-menu` | RESTYLE | 2px radius popover, application text |
| `.alert` | RESTYLE | `--warn` text on paper with a left rule; no tinted rounded box |
| `RayPanel` | KEEP | out of scope; inherits tokens |
| `StandardTablePicker` | RESTYLE (later) | out of scope for phases 1 to 6; inherits tokens |
| PRO, CUT, OrderPage | KEEP | must not change; see Q |

Nothing is replaced at the logic level. The two "REPLACE" rows are
presentation swaps over unchanged handlers.

---

## P. Implementation phases

Ordered by risk and by what each unlocks. Every phase ships green and
independently.

**Phase 1: tokens and type roles.**
Define the full token set in `index.css` (including the three currently
undefined ones, `--text`, `--fg`, `--surface-2`, mapped to the new names so
nothing that references them changes). Add the type-role tokens and the
tabular-nums rules. Replace the Tailwind hexes inside Classic-only selectors
with tokens. Visually almost nothing moves; this is the foundation and a
safe first commit. No fonts installed.

**Phase 2: chrome and title block.**
Topbar, mode switch, `.ws-bar` restructure with inline job fields, Recent
popover, alerts, export popover, button system. The property panel and
schedule are untouched so the two states can be compared against each other.

**Phase 3: configuration sheet.**
Scope every selector under `.layout .inputs` so `OrderPage.tsx` (which shares
`.field-input`, `.form-grid`, `.control-label`, `.btn-generate`) is
unaffected. Property rows, ruled groups, structure picker popover, value-type
rule, Advanced disclosure.

**Phase 4: sheet and callouts.**
`--sheet` on the drawing pane, `multiply` on `.diagram-img`, sheet index,
chevrons, then the `.bar-tag` restyle. Re-run the placer checks (uniform tag
heights, no spill on G2 at 1512, one spill on Junction on phone).

**Phase 5: schedule.**
Scope under `.ws-barlist` so `CnstructPro.tsx`'s `BarlistTable` keeps its
current look until PRO is redesigned on its own terms. Header, rules,
alignment, thumbnail, selected/hover, bend inset. `ReviewTable` picks it up
through the same scope.

**Phase 6: fonts, responsive consolidation, polish.**
Self-host the chosen family under `desktop/public/fonts/`, wire the three
roles, then re-verify the placer (font metrics change tag boxes). Fold the
ten breakpoints into three. Fullscreen sheet. Accessibility pass on contrast
(`--ink-3` on `--sheet` must clear 4.5:1; `#7a7a7a` on `#f6f4ef` is 4.6:1).

Fonts are last on purpose: they are the highest-visibility change and the
one most likely to disturb the placer, and everything before them is
independent of which family is chosen.

---

## Q. Regression risks

1. **Callout placement.** `DiagramBarTags` lays out bands from measured
   `offsetHeight`/`offsetWidth`. Removing the box, changing padding, or
   changing font changes every tag's box. Mitigation: the existing jsdom
   tests stub geometry, so they will not catch this; re-measure in the
   browser at 1512, 1024 and 375 after Phases 4 and 6 (uniform heights,
   band counts, no header overlap). The `OUT_PAD` constants may need
   retuning for the smaller box.

2. **Hotspots and callouts are canvas percentages.** Any padding, border or
   `object-fit` on `.diagram-img`, or a frame element inside
   `.diagram-canvas`, shifts every anchor. The sheet colour and `multiply` do
   not touch the box. Keep it that way.

3. **Shared selectors.** `table.barlist`, `.table-wrap`, `.btn-export`
   (PRO, ReviewTable); `.field-input`, `.form-grid`, `.control-label`,
   `.btn-generate`, `.diagram-img` (OrderPage). Every Classic restyle must be
   scoped under `.layout` / `.ws-barlist` / `.inputs` or it leaks. Verify
   PRO and `/order/<token>` visually after Phases 3 and 5.

4. **Sticky header.** Works because `.ws-barlist .table-wrap` is
   `overflow: visible` inside the scrolling pane. A wrapper with its own
   overflow breaks it.

5. **Phone pan.** `.is-split .ws-drawing` gets `overflow-x: auto` at ≤700
   and must be declared after the stacked-layout block that sets
   `overflow: visible` at equal specificity. Breakpoint consolidation must
   preserve that order.

6. **Test selectors.** Tests key on `.ws-bar`, `.ws-chip`, `.ws-drawing`,
   `.ws-barlist`, `.bar-tag`, `.bar-tag-mark`, `.bar-tag-qty`,
   `.bar-tag-detail`, `.bar-tag-note`, `is-on`, `is-selected`,
   `row-selected`, `inputs-folded`, `.diagram-view-name`, `.diagram-dot`,
   `label[htmlFor]` and `#f_<name>`. Keep the class names; change what they
   look like.

7. **Undefined tokens.** Nine rules currently read `var(--text)`. Defining
   it in Phase 1 will change those rules from `inherit` to a real colour.
   Set `--text: var(--ink)` so the visible result is the same.

8. **Focus visibility.** Replacing the 3px glow with a 2px underline must
   still pass keyboard focus checks on selects and the toggle.

9. **Multiply and dark backgrounds.** `multiply` makes white transparent. If
   any future sheet is dark, the drawing disappears. The sheet is light by
   design; note it.

10. **Export PDF.** Untouched by any of this (server-side), but the
    fullscreen and sheet index should not be mistaken for the PDF's own
    title block. They are screen chrome only.

---

## R. What not to change

- `DynamicForm` schema-driven rendering, `templateLayouts.ts`, derived
  fields and their write-back.
- `generateBarlist`, `fetchDiagram`, the debounce, the gallery order.
- `DiagramBarTags` placement, identity keys, band spill, `showAll`.
- `DiagramHotspots` and the hotspot editor.
- `BarlistTable` columns, `colSpan`, the expander, `BendDiagram`,
  `BendOutline`.
- Row ↔ tag hover and pin semantics, `onSelect` toggle, scroll-into-view.
- `inputsOpen` fold, `showResult`, the "never fold under a review edit" rule.
- The divider: clamp, keyboard, double-click reset, session persistence.
- Export menu contents, CAD targets, Review & correct, gold export, Ray.
- Responsive thresholds' intent (1100 stack, 700 phone, pan sheet).
- PRO, CUT, OrderPage, ARPage, admin panels.

---

## S. Mock layouts (G2 Inlet, actual data)

### S1. Setup

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ CNSTRUCT  Rebar Detail Generator      Classic  PRO  Cut                  Recent  (O)   │  chrome
│                                       ‾‾‾‾‾‾‾                                          │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ G2 INLET                                                              Caltrans D72B    │  title
│ PROJECT  ______________________    JOB  ________                                       │  block
├──────────────────────────┬─────────────────────────────────────────────────────────────┤
│ G2 INLET              ▾  │                                                             │
│ Caltrans D72B            │                                                             │
│ ──────────────────────── │                     G2 INLET  —  PLAN VIEW                  │
│                          │                            X                                │
│ GEOMETRY                 │                          5'-6"                              │
│ ──────────────────────── │                 ┌──────────────────┐                        │
│ X exterior        5'-6"  │                 │ ┌──────┬───────┐ │                        │
│ Y exterior    4'-5 3/8"  │            Y    │ │      │ ||||| │ │   Inside Y             │
│ Wall thickness       9"  │          4'-6"  │ │  L1  │ ||||| │ │   Dimension            │
│ X interior        4'-0"  │                 │ │      │ ||||| │ │                        │
│ Y interior   2'-11 3/8"  │                 │ └──────┴───────┘ │                        │
│ Wall height       4'-0"  │                 └──────────────────┘                        │
│                          │                    Inside X Dimension                       │
│ CONFIGURATION            │                                                             │
│ ──────────────────────── │                                                             │
│ Grate           Type 24▾ │                                                             │
│ Structures            1  │                                                             │
│                          │                                                             │
│ Advanced               › │  ‹                                                       ›  │
│                          │                                                             │
│ ┌──────────────────────┐ │                                                             │
│ │   Generate detail    │ │  PLAN & SECTION  ● ○ ○ ○ ○                                  │
│ └──────────────────────┘ │                                                             │
└──────────────────────────┴─────────────────────────────────────────────────────────────┘
   paper                      sheet (warm), drawing multiplied onto it
```

### S2. Detailing

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ CNSTRUCT  Rebar Detail Generator      Classic  PRO  Cut                  Recent  (O)   │
│                                       ‾‾‾‾‾‾‾                                          │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ G2 INLET                                                              Caltrans D72B    │
│ PROJECT  Hwy 99 at Elk Grove    JOB  24-183    1 STRUCTURE                             │
│ ───────────────────────────────────────────────────────────────────────────────────────│
│ X 5'-6" · Wall height 4'-0" · 9" Wall · Type 24     [ Edit geometry ] [ Review ] [Export ▾]
├─────────────────────────────────────────────┬──────────────────────────────────────────┤
│                                             │  MARK  SIZE QTY LENGTH TYPE BEND  A  B  C  D  G  NOTES
│      506 ─────►    G2 INLET — PLAN VIEW     │ ─────────────────────────────────────────│
│    10-#5           ┌──────────────┐ ◄── 601 │ ›       #5  12  4'-0"  ─          Y Bottom Mat @5oc
│      400 ─────►    │ ┌────┬─────┐ │   12-#6 │ ›       #5  10  5'-0"  ─          X Bottom Mat @5oc
│     5-#4           │ │    │|||||│ │ ◄── 501 │ ▌ 600   #6  12  6'-0"  ⊔  2  1'-0" 4'-0"     1'-0"  Y Horz Top 2ft
│      504 ─────►    │ │ L1 │|||||│ │   14-#5 │ ›  601   #6  12  7'-0"  ⊔  2  1'-0" 5'-0"     1'-0"  X Horz Top 2ft
│     6-#5           │ │    │|||||│ │ ◄── 503 │ ›  500   #5  14  6'-0"  ⊔  2  1'-0" 4'-0"     1'-0"  Y Horz Below
│    ■ 600 ─────►    │ └────┴─────┘ │   20-#5 │ ›  501   #5  14  7'-0"  ⊔  2  1'-0" 5'-0"     1'-0"  X Horz Below
│    12-#6           └──────────────┘ ◄── 505 │ ›  502   #5  26  6'-3"  ⌐  8  1'-0" 5'-3"            H(+15") wall leg
│  wall horiz (Y)                       10-#5 │ ›  503   #5  20  5'-5"  ⌐  8  1'-0" 4'-5"            H(+5") wall leg
│  top 2'-0" zone                             │ ›  504   #5   6  5'-5½" ⊔  2  0'-8" 4'-1½"    0'-8"  A Bars @5oc
│      500 ─────►                             │ ›  400   #4   5  5'-5½" ⊔  2  0'-8" 4'-1½"    0'-8"  B Bars @6oc
│    14-#5                                    │ ›  505   #5  10  5'-10" ⌐  8  2'-4" 3'-6"            Outside Right Angle
│      BM1 ─────►                             │ ›  506   #5  10  5'-7½" ○  S6 0'-5½" 2'-4" 0'-6½" 2'-4" 0'-5½" Hoops @5oc
│    12-#5                                    │                                          │
│      BM2 ─────►   ‹                      ›  │                                          │
│    10-#5                                    │                                          │
│      502 ─────►   PLAN & SECTION ● ○ ○ ○ ○  │                                          │
│    26-#5                                    │                                          │
└─────────────────────────────────────────────┴──────────────────────────────────────────┘
   sheet                                    ▲ divider    paper
                                            (mark 600 pinned: filled tail, accent leader,
                                             accent rule on its row)
```

### S3. Edit geometry

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ CNSTRUCT  Rebar Detail Generator      Classic  PRO  Cut                  Recent  (O)   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ G2 INLET                                                              Caltrans D72B    │
│ PROJECT  Hwy 99 at Elk Grove    JOB  24-183    1 STRUCTURE                             │
│ ───────────────────────────────────────────────────────────────────────────────────────│
│ X 6'-6" · Wall height 4'-0" · 9" Wall · Type 24     [ Hide geometry ] [ Review ] [Export ▾]
├────────────────────┬───────────────────────────────────┬───────────────────────────────┤
│ G2 INLET        ▾  │                                   │ MARK SIZE QTY LENGTH TYPE BEND A ...
│ Caltrans D72B      │        G2 INLET — PLAN VIEW       │ ──────────────────────────────│
│ ────────────────── │             X                     │ ›      #5  15  4'-0"  ─       │
│ GEOMETRY           │           6'-6"                   │ ›      #5  10  6'-0"  ─       │
│ ────────────────── │   ┌────────────────────┐          │ › 600  #6  12  6'-0"  ⊔  2    │
│ X exterior  6'-6"  │   │ ┌──────┬─────────┐ │          │ › 601  #6  12  8'-0"  ⊔  2    │
│             ‾‾‾‾‾  │   │ │      │ |||||||| │ │          │ › 500  #5  14  6'-0"  ⊔  2    │
│ Y exterior 4'-6"   │   │ │      │ |||||||| │ │          │ › 501  #5  14  8'-0"  ⊔  2    │
│ Wall thickn.   9"  │   │ └──────┴─────────┘ │          │ › 502  #5  30  6'-3"  ⌐  8    │
│ X interior  5'-0"  │   └────────────────────┘          │ › 503  #5  20  5'-5"  ⌐  8    │
│ Y interior  3'-0"  │                                   │ › 504  #5   8  5'-5½" ⊔  2    │
│ Wall height 4'-0"  │                                   │ › 400  #4   7  5'-5½" ⊔  2    │
│                    │                                   │ › 505  #5  10  7'-2"  ⌐  8    │
│ CONFIGURATION      │                                   │ › 506  #5  10  7'-7½" ○  S6   │
│ ────────────────── │                                   │                               │
│ Grate     Type 24▾ │  ‹                             ›  │                               │
│ Structures      1  │                                   │                               │
│                    │  PLAN & SECTION  ● ○ ○ ○ ○        │                               │
│ ┌────────────────┐ │                                   │                               │
│ │Generate detail │ │                                   │                               │
│ └────────────────┘ │                                   │                               │
└────────────────────┴───────────────────────────────────┴───────────────────────────────┘
   X exterior is focused (accent underline); the drawing has already re-rendered
   at 6'-6" from the debounced fetch. Generate folds the panel and updates the
   schedule. Callouts are suppressed while the panel is open only if the sheet
   drops under 420px; otherwise they stay.
```

---

## T. Final recommendation

When this is done, Classic should feel like a detailer's desk: a warm sheet
with the structure drawn on it in ink, callouts lettered in the margin the
way a placement drawing letters them, a fabrication schedule ruled like a
schedule and readable sixteen columns at once, and a title block that says
what you are detailing, for whom, and what you can do with it. The
application chrome around that desk should be quiet, sans-serif, sentence
case and almost colourless, so that the only things in colour are the one
row you selected, the one callout you are reading, and the redline you are
about to make. Nothing should have a radius, a glow or a card edge; the
hierarchy should come from three line weights and a warm/paper/chrome tonal
step, the same way a plan set does it. It should look like software a good
detailer would have specified and a good product designer would have built,
and nothing about it should be droppable into a writing app without looking
lost there.
