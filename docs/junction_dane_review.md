# Junction Structure (D91A/D91B) — Open Items Tracker

Standard sheets: **D91A** (details) and **D91B** (notes + CIP JUNCTION
STRUCTURE TABLE), both 2025 book, plans approval **September 19, 2025**.
Related: **D93A** pipe riser connections.

Engine: `vistadetail/engine/rules/junction_structure_rules.py`,
`vistadetail/engine/templates/junction_structure.py`.

Convention (per CLAUDE.md): open accuracy questions live here, NOT as runtime
warnings or review flags in the app.

---

## Settled 2026-09-02

- **Length minimum is a warning, not a block.** D91A Note 8 sets 6'-0"
  minimum. Shorter lengths still generate bars and log a warning. Form min
  dropped to 3'-0", default moved to 6'-0".
- **The "non-square plan" warning is removed.** D91B tabulates by Span, and
  Note 7 defines Span as the larger inside width between side walls — so
  Length differing from Span is the ordinary case, not an exception. The old
  warning fired on standard geometry (a 5'-span box is *required* to be 6'
  long) and was pure noise.
- **Non-square 3D/CAD placement is fixed.** `_junction_geometry` in
  `web/rebar3d.py` was drawing every bar of a group at the group's single row
  length in both plan directions; the engine emits mats and wall horizontals
  as one row at the *longer* bar (see `rule_junc_wall_horiz` docstring). Each
  run is now fitted to the plan dimension it actually runs along. No-op when
  Span == Length. Remaining out-of-envelope cases are pipe-larger-than-box
  configurations that `evaluate_triggers` already rejects.

---

## Oswaldo's rules — 2026-09-02, pending detail

Given verbally with the D91A/D91B sheets. Shop drawings are Oswaldo's job;
these are the engine-side rules extracted from that conversation.

### 1. Right angles at the pipe openings — BUILT 2026-09-11, two readings to confirm

Waldo's 2026-09-10 note added a second trigger to the rule below: when D1 or
D2 is a foot smaller than the **span** (not just Hb), add 3 verticals each
side of the opening, 6 straight bars at Hb height, tying into the right
angles. Both halves now live in `rule_junc_right_angle_bars`:

    Hb - D   >= 12"  ->  JD1R/JD2R  #4 @9oc, 2'-0" x 2'-0", top AND bottom
    Span - D >= 12"  ->  JD1V/JD2V  6 x #4 straight at Hb, 3 each side

"A foot smaller" is read as inclusive (exactly 12" fires). The old JD1R/JD2R
rule that fired on D >= 5'-0" with four corner L-bars is retired, as
recommended below.

Every row is review-flagged for two readings taken off the note:
- **@9 count basis** — taken across the opening OD (pipe + 6"), the same
  basis JX1 and JD1B/JD2B use. A 36" pipe gives 5 per course, 10 per opening.
  *Or should it run the full wall?*
- **Vertical size and length** — the note gives the count (3 each side) but
  not a bar size or a lap. #4 (matching the right angles they tie into) and a
  plain Hb length are assumed.

Original note and analysis, kept for the record:

> "Junction structures are going to have an additional right angle in the top
> and bottom of pipe openings when the D1 or D2 pipe is smaller than the
> height by a 1ft. We will make a right angle #4 @9oc (2ft x 2ft). Reference
> detail D-D on D91A."

```
for D in (D1, D2):
    if (Hb_in - D) >= 12":
        right angle #4, legs 2'-0" x 2'-0", @ 9" oc
        at top of opening AND bottom of opening
```

Supporting plan evidence: Section E-E calls out `#4 STIRRUPS @ 6 (TOP AND
BOTTOM OF OPENING)` — the same placement. Section D-D shows a `#4 ⌐ @ 9`
right angle at the manhole seat. The lower PLAN carries a `2'-0" Typ`
dimension on the additional bars around the opening.

**Open before coding:**
- What does @9" oc run across — the opening OD (`floor(D/9)+1` per location,
  matching the Note 12 style already used by `JX1`/`JD1B`), or the full wall?
- Is "the height" Hb (clear floor-to-soffit), or the wall remaining above the
  pipe crown measured from FL?

**Conflict to resolve:** `rule_junc_right_angle_bars` (JD1R/JD2R) currently
fires on the *opposite* trigger — D >= 5'-0" — with `qty=4` corners and
`leg_b = max(D/4, 12")`, all marked ASSUMPTION and review-flagged, and listed
in OPEN_QUESTIONS as unsourced. Nothing on D91A/D91B supports it; E-E shows
large openings getting `#6 ○ @ 4` hoops plus additional "b"/"e" bundles, not
four corner L-bars. **Recommendation: Oswaldo's rule replaces it.** Confirm
before retiring JD1R/JD2R.

### 2. Lateral pipe stirrups and the Section B-B collar — NOT MODELLED AT ALL

> "Stirrups for junction structure need the OD of lateral pipe, length of C
> dimension, if lateral pipe is going into junction structure at specific
> height measurement from top of deck to flow line."

`lateral_offset_c_in` is collected by the template, plumbed through
`web/defaults.py` and `desktop/src/templateLayouts.ts`, and **consumed by zero
rules**. The only side-pipe output today is `JX1` (Note 12 straight bars).

Missing from the engine entirely:

| D91A callout | Where | Status |
|---|---|---|
| `#4 STIRRUPS @ 6`, top and bottom of opening | Section E-E, C-C | **MODELLED 2026-09-05** as JS1, review-flagged |
| `#4 STIRRUPS @ 4` + `#6 @ 4 Tot 5` + `#4 Tot 2` | Section C-C (OPTIONAL) | not modelled |
| `#6 ○ @ 4` hoops around the opening | Section E-E | not modelled |
| Additional "b" and "e" bar bundles at the opening | Section E-E | not modelled (Note 12 is applied to slab "a" bars only) |
| `#5 ⌐ @ 5` top/bottom, `#5 @ 5` verts, `#4 @ 5 extend into structure` | Section B-B collar | not modelled |

Collar envelope from B-B: `PIPE OD + 9½"` each side, `+10"` above and below.
**Note 14** gives the sizing rule: minimum thickness around pipe connections
is 8"; if a thickened collar is used, minimum width is half the pipe diameter,
centred on the pipe.

**Missing input:** the vertical placement — "top of deck to flow line" is not
a field. Needs to become a real input (e.g. `lateral_fl_below_deck_in`) before
any height-dependent lateral rule can be written. **Note 5**: the lateral may
be placed in either side wall. **Note 4**: max skew for lateral pipe B is 45°.

**Open before coding:**
- Is the `@4` C-C OPTIONAL section a user choice, or driven by the sheet's
  10.0' maximum fill height? Still unanswered, so it emits nothing.

### 2a. JS1 lateral stirrups — BUILT 2026-09-05, answers still wanted

`rule_junc_lateral_stirrups` emits the Section C-C stirrups whenever a side
pipe is selected: two courses of #4 @6" oc, one above the opening and one
below. Every row is review-flagged, because two things were read off the
sections rather than confirmed:

- **Count basis.** Taken as the full collar width — opening OD (pipe + 6")
  plus 9½" each side, per Section B-B — not the bare opening. A 24" lateral
  gives 18 stirrups, a 36" gives 22. *Does the @6 course run the collar width
  or just the opening?*
- **Leg geometry.** Closed rectangle: wall thickness less 1½" cover each face,
  by the 10" zone above/below the opening that B-B and C-C both dimension.
  *Right shape and right legs?*

Not built, deliberately: the Section C-C OPTIONAL detail (`#4 STIRRUPS @ 4`,
`#6 @ 4 Tot 5`, `#4 Tot 2`, maximum fill height 10.0'), and the Section B-B
collar bars (`#5 ⌐ @ 5` top/bottom, `#5 @ 5` verts, `#4 @ 5` extending into
the structure). The collar needs `lateral_fl_below_deck_in` to place it, which
now exists as an input but is still consumed by no rule.

### 3. "b" bars are wall verticals — CONFIRMED, no change needed

Holds in both templates. Junction: `JB1` wall interior vertical, `JE1` wall
exterior vertical. Box culvert (audited 2026-09-03): `B1` in
`rule_bc_b_bars` is the wall U-bar, `gut = T1 + H + T3 - 6` vertical with the
D80 "B" legs turning into both slabs — structurally the same bar as `JB1`.
Nothing to rename.

### 4. "b" bar tail — U bar, or straight for field bending? UNDECIDED

Oswaldo's question, still open:

> "Do you want to leave the b bar verticals with the tail in the roof unbent
> for carpenters or keep them u bars — bars unbent will be bent over after
> first pour, drawing customized."

Recommendation on record: **keep the U as default, add a per-job toggle.**
Sections C-C and E-E draw the U and Dane's May-2026 gold confirms it. Stock
length and weight are identical either way (a straight bar of the developed
length vs `body + 2B - bend deduction`), so `barlist.csv` totals do not move —
this is a fabrication and shop-drawing choice, and it belongs on the order
form rather than baked in. Mechanically: same mark, `shape="Str"`, bend
deduction dropped, note "top leg field-bent after first pour".

---

## D91B table — verified against the plan, one error found and fixed

**Resolved 2026-09-03.** The four cells previously listed here as suspect were
checked against the machine-extracted text of the printed sheet
(`data/standards/caltrans/2025/caltransstandardplans2025.pdf`, **book page
274** — D91A is page 273). Three of the four "discrepancies" were misreads of
a downsampled screen render; the encoded values were right. One was real:

| Cell | Was encoded | Sheet prints | Outcome |
|---|---|---|---|
| Hb 8', Span 8', cover 20' | a `#5@6`, e `#4@6`, b `#4@6` | a `#5@5`, e `#4@5`, b `#4@5` | **FIXED** |
| Hb 10', Span 10', cover 20' | b `#5@6`, B 4'-1" | same | code was right |
| Hb 10', Span 10', cover 10' | b `#4@5` | same | code was right |
| Hb 6', Span 6', cover 10' | b `#4@5` | same | code was right |

The 8'/8'/20' column had been carrying the 10'-cover column's @6 spacings for
all three bar types. No gold barlist and no test covered that column — the
code comment citing a gold for `e_sp=6` belongs to the 5'-6"/5'/10' row, which
the sheet does print at @6. The @6 error under-counted a, e and b bars by
roughly a sixth in that column. Corrected in `_D91B` and in the
`web/caltrans_tables.TABLE_D91B` mirror (`TestD91BParity` keeps the two
aligned).

**Now pinned.** `TestD91BMatchesPrintedPlan` transcribes all 18 columns —
ts/t/bs, the a/e/b bar sizes and spacings, and dimension B — from the plan text
and asserts every cell. The table cannot drift again without a test failure.

**Lesson for the next table:** transcribe from `pdftotext -layout` on the book,
not from a rendered image. Three of four image reads here were wrong.

## Sheet notes the engine does not yet honour

- **Note 3 — 2" clearance.** Every length formula in the rules file uses
  `- 6"` (3" per face). If Note 3 governs they are each 2" short. Dane's gold
  barlists confirmed the `- 6"`, so field practice may differ from the plan.
  Flagged, not changed.
- **Note 6 — D1/D2 maximum 12'.** The template offers pipe sizes to 180"
  (15'). Should clamp at 144".
- **Note 7 — side walls flush with the pipe inside when D >= 3.5'.** Not
  modelled. For D >= 42" the span is not a free input — the pipe sets it.
  Wants a validation trigger.
- **Note 2 — ts varies to give a level manhole seat; Hb is the *largest*
  inside height.** The engine treats ts as a flat table value.
- **HB 5'-6" minimum** is still hint-only. Same warn-or-block decision as
  length (settled above) is open here.

---

## Section gallery — added 2026-09-05

The D91A sections are now live pages in the diagram gallery, traced bases with
the sheet's blank dimension slots filled from the live inputs
(`web/diagram_gen.py`, `_sect_junc_*`; bases in `static/diagrams/`):

| Page | Live values | Shown when |
|---|---|---|
| Section A-A | D1, D2; t / ts / bs in the note block | always |
| Section A-A Collar | same, plus Note 14's `collar width >= D/2` | `min(t, ts, bs) < 8"` |
| Section B-B | lateral D on both PIPE OD slots, C in the note block | a side pipe is specified |
| Section C-C | t / SPAN / t, ts / Hb / bs, B at both slabs | always |
| Section C-C Optional | B | a side pipe **and** max earth cover <= 10' |

The two optional pages are gated on being *needed*, not merely allowed, so a
plain job shows two pages rather than five. Note 14 makes the thickened collar
one of the two ways to reach the 8" minimum at a pipe connection, so it only
comes up when the section does not already have it -- every D91B row is 8" or
thicker, which puts that page behind custom mode. The optional C-C details a
lateral connection, so with no side pipe there is nothing for it to detail.

Two things deliberately left as the sheet prints them, because they are plan
constants and not job values: the **8" Typ** on A-A (Note 14's minimum
thickness around a pipe connection, not the table's t) and the **9 1/2" / 10"**
collar offsets on B-B.

Label sizes come off the base's own resolution (`fs_scale="auto"`). Every base
is drawn to 8 inches whatever its pixel width, so an 800px trace is magnified
twice as hard as a 1600px one and a fixed 15.5pt label lands twice as heavy on
it. Sizes now scale against the G-inlet bases the constants were tuned on.

Structural values (t, ts, bs, B) are click-to-edit only in custom mode — in
standard mode they come off the D91B table, and a click that wrote a hidden
custom field would look like it worked and change nothing.

Bar tags land on the steel, not near it. Every anchor is the centre of a bar
the base actually draws, detected from the drawing itself (`_bar_dots`): two
binary erosions drop the linework and leave each filled bar dot as a small
core, and cores are kept only when they are round, which is what separates a
bar from the solid arrowhead on a dimension line (dots measure fill 0.83-1.00
at aspect ~1.0, arrowheads 0.50-0.62 at aspect 0.45-2.00; the two groups do
not overlap on these bases). `_on_bars` re-snaps each anchor at render time,
so a re-exported base corrects itself instead of drifting.

That detection also settled which bar belongs on which cut:

- **A-A** carries the roof and invert mats, the bars above the two pipe
  openings, and the manhole seat. It does **not** carry the wall curtains:
  this cut draws the D1/D2 walls in section without dotting their verticals,
  so 'e', 'b' and the wall longitudinals tag on C-C, the only page that draws
  both curtains as dot columns (inner face x 0.656, outer x 0.672).
- **C-C optional** carries the invert mat and the lateral, but not the roof
  mat: its top slab is drawn as concrete with the stirrup cage over it and no
  bar dots at all.

`pipe_opening_lateral` is a new zone name so the D1/D2 hoop tags stay off the
lateral pages. **The stirrup cages these sections are drawn for are still
untagged** — nothing in the engine emits them, which is item 2 above.

---

## Carried over from OPEN_QUESTIONS

- **Unused 4th junction gold (2026-07-25).** `DS4 Junction Structure.pdf` in
  `~/VistaSteel/BoxJobs/SB3129 Caltrans Drop Inlets/` — a fully dimensioned
  D91 job: 10'x10' outside, height 9.4', D1=D2=72", Hb=7.73', governing D91B
  rows marked (span 10' -> a bars #6@4.5, ts/bs 10.5"; Hb 8.5' -> c bars #6@5,
  9" sidewall). Exercises the large-span end of the tables, past all three
  existing golds. Worth encoding as a test — not yet done.
