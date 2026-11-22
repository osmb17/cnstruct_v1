# OL / GOL Long Inlets — Dane Review Tracker

> **Historical initial status (superseded for OL by the July 31 update below):
> PLAN-DERIVED, no Dane barlist at initial implementation.** Everything below
> was read off the D72A sheet and Table C (D72G). Every emitted row is
> review-flagged. The GT4 precedent is instructive: it was built the same way
> and the first thing Dane looked at (the curb vert) was wrong. Treat these
> counts as a starting point for his review, not as verified output.

Standard sheet: **D72A** "CIP DRAINAGE INLETS - TYPES OS, OL AND GOL" (2025
book, PDF page 228). Precast twins on D73A. Built 2026-07-29.

## What these units are

Both are the **OS box with a long channel extension** running off one side.
The extension length L is a **discrete** plan choice, not a free dimension:

| | Extension lengths | Box interior | Top |
|---|---|---|---|
| **OL** | 7', 10', 14', 21' | 3'-0" × 3'-6" | checkered-plate cover and frame |
| **GOL** | 7', 10' | 3'-0" × 2'-11 3/8" | Type 24 grate |

Section D-D (OL) is dimensionally identical to Section A-A (OS), which is why
the OL box reproduces the OS box exactly at T=6". A test pins that.

**Wall thickness follows L**, annotated directly on the sections:
`T = 6" at L=7'`, `T = 9" above`. This is load-bearing — T sets every bar
length through `interior + 2T − 6`.

## Why the wall steel is trustworthy

Wall reinforcement comes from **Table C (D72G)**, already stored in
`web/caltrans_tables.py`. That table's rows predict Dane's three hand
barlists *exactly*:

| Type | Table C (H ≤ 8') | Dane's sheet |
|---|---|---|
| OS | horiz #4@8, vert #4@6 | #4@8, #4@6 ✓ |
| GO | horiz #4@9, vert #4@6 | #4@9, #4@6 ✓ |
| GDO | horiz #4@6, vert #4@6 | #4@6, #4@6 ✓ |

Three for three, so the OL (#4@6 / #4@6) and GOL (#5@6 / #5@8) rows are the
best evidence available short of a barlist. The rows are duplicated into
`ol_gol_inlet_rules.py` because the engine must not import from `web/`.

## UPDATE 2026-07-31 — OL is now barlist-verified

A reference OL hand barlist arrived (D72A; **L=7'-0", H=6'-0", T=6", 2'-6"
outlet pipe**). It reproduced ten of its fourteen marks exactly and corrected
four things the plan-derived model had wrong. **GOL is untouched by this and
remains plan-derived.**

### Confirmed by the barlist

- **Box geometry was right.** The 3'-0" x 3'-6" interior with
  `interior + 2T - 6` gives 3'-6" and 4'-0" at T=6", matching his first two
  rows. Reading Section D-D as the OS box was correct.
- **Note 5's 15" lap is real, and it stacks with a 2'-0" splice.** His mk502
  is 10'-3", and 7'-0" + 2'-0" + 15" = 10'-3" exactly. That length form was
  previously a guess.
- **Table C's OL row holds** — his wall horizontals are #4 @6oc as tabulated.
- **Pipe opening bars and hoops** exist and are pipe-driven: 2 #6 opening
  bars spanning the wall, 2 #4 hoops at pipe + 6" OD with a 1'-0" lap. A
  `pipe_dia_in` input now drives both; 0 emits neither.

### Corrected

| | was | now |
|---|---|---|
| Bottom mat | #5 @6oc, count from interior | **#5 @5oc**, count = floor(perpendicular bar / 5) + 1 |
| Vertical leg | box height − 3" | **H + 11"** |
| Below-top horiz | box-height basis | **H basis** |
| Top 2ft band | 2 bars per course | **1 bar per course** (the U-bar wraps) |

### THE STRUCTURAL FINDING: OL follows H, OS follows a box height

This is the important one. The OL barlist is unambiguous — its below-top
count of 18 is `floor((72-24)/6)+1 = 9 courses x 2`, which only H produces;
a box-height basis gives 24. So **the OS box-height model does NOT generalise
to OL**, and the propagation of it into this template was wrong. OL is now
H-driven and a test asserts that changing the box height alone moves nothing.

But the OS sheet genuinely does need its taller basis: at H=6'-6" with its
@8oc spacing, H gives 14 where his sheet prints 18. The two units on the same
sheet really do measure differently.

**Question for Dane:** why does the OS need a top-of-footing-to-top-of-box
dimension when the OL does not? One of the two is probably being measured
differently than we assume, and this is now the cleanest way to ask about the
7'-6" that was never printed anywhere.

**GOL still carries the box-height model** and is flagged accordingly — it is
more likely to follow OL, its immediate sibling, but nothing confirms that.

### Still open on the OL

1. **Vertical quantity.** He prints 25; the full perimeter ring gives 32 and
   three walls gives 24. Neither is 25, so the count is probably interrupted
   by the extension opening in a way we cannot infer. Per Waldo 2026-07-31 we
   **emit 32 and flag it** rather than guess the interruption.
2. **Four marks are NOT generated:** the bottom-right-corner verticals
   (mk504), the chamfer floor bars (mk505 — a type 19 bend at 10 degrees,
   which is the sloping trough this doc has always called the weakest part),
   and the two right-side section mats (mk506/507). Their count basis is
   unresolved. The template emits nothing and warns loudly, the same call the
   catch-basin draft makes: a missing bar an estimator adds beats an invented
   one.
3. **The type 19 leg mapping.** He gave K, H, O, D, B; our bend chart for
   type 19 has B, C, D, K, O — no H, and a C he did not use. Is his H our C,
   or is the chart entry wrong?
4. **The spliced-horizontal count** reproduces his 7 via `floor(w_len/6)`,
   but that basis is a fit to one number, not a understood rule.

## Open items for Dane

1. **Barlists for OL and GOL** — the whole template rests on plan reading.
   One list per type, at any L, would convert this from inference to verified
   the way the OS list did.

2. **The extension bar model is the weakest part.** The plan gives spacings
   (#5@5 channel walls, #4@10 each way in the top slab, #5@5 longitudinals)
   and Note 5's 15" minimum lap into the box, but not counts. We emit:
   channel U-bars at @5oc along L, a top-slab mat at @10oc each way, and
   longitudinals running L + 15". Confirm the shape and the count basis.

3. **Extension depth is an input, not derived.** The sections mark it "Var"
   with a 2'-0" minimum and a 10% minimum slope, so the channel is a sloping
   trough and its bars should really vary along L. We do not model the slope;
   we take one depth (default 2'-0") and hold it constant. If the varying
   depth matters for the barlist, this needs rework.

4. **T from L vs T from Table C.** The sheet annotates T by extension length
   (6"/9"); Table C sets T by height (6" at H≤8', 11" above). The engine
   floors at the plan value and warns when the two disagree. Which governs?

5. **Box height** carries the same quirk as the OS: the cage follows top of
   footing to top of box, not H, defaulting to 7'-6". That default is
   inherited from the OS inference and is *doubly* unverified here.

6. **GOL box footprint.** 3'-0" × 2'-11 3/8" is inferred: 2'-11 3/8" is the
   Type 24 grate direction the G/GO family uses, and Section E-E's 4'-6"
   overall equals 3'-0" + 2×9" at T=9. Self-consistent, but not stated.

7. **Duplicate rows at T=9.** When T=9 the GOL box comes out square-ish in
   bar terms (both directions 4'-0"), so the barlist shows four identical #5
   U-bar lines instead of two merged ones. The row merge keys on mark, which
   keeps them apart. Cosmetic, and it affects the whole GO/GT family, but a
   detailer would likely combine them.

## Diagrams — 2026-11-06

**OL Section D-D (D72A) is registered.** The parametric base built on
2026-09-20 from the D72A D-D ink now ships with five bar marks, using the OS
A-A anchor rules (D-D is the OS box cut across the 3'-0" width): 501 / 402
(length-wall horizontals) on the left-wall dots, 400 on the wall bar line,
S500 (3'-6" mat) on the in-page floor line, S501 (4'-0" mat) on an end-on
dot. One OL-specific change: the left wall carries the INLET stub, so 400's
target is the lowest run that clears the pipe crown and 402 stays a dot
above it. Width-wall rows (500 / 401), every extension row (502, S400,
S401, S502, 503) and the pipe-opening rows are explicitly OFF: D-D draws
the extension opening and pipes as outline only, no steel. The base itself
still needs Waldo's visual sign-off (it was parked for that); the draft PR
is the review vehicle. Tests: `TestOLSectionDD`,
`test_ol_dd_anchors_sit_on_drawn_steel_clear_of_the_inlet`.

**GOL has no diagram, deliberately.** There is no traced GOL image in
`static/diagrams/` and no parametric GOL section. `TestGOLNoInventedSection`
keeps it that way until a base is drawn from the sheet and reviewed. Open
questions that block drawing one:

1. Which D72A section is the GOL box cut (Section E-E?), and is its steel
   drawn the same as OS A-A / OL D-D (one vertical line per wall with a
   1'-0" foot, horizontals end-on, mat in the page)?
2. The GOL box footprint 3'-0" x 2'-11 3/8" is inferred (item 6 above).
   A section drawn at that width would put the inference on a customer
   drawing; confirm it first.
3. GOL wall steel is #5 verticals @8 / #5 horizontals @6 per Table C.
   Confirm against a GOL barlist before a drawing shows those spacings.
4. Does the GOL extension get its own section (channel U-bars, top slab
   mat, longitudinals)? None of the extension rows has a drawn view on
   either OL or GOL yet.

## UPDATE 2026-11-08: GOL drawings against D72A (page 228, 2025 Standard Plans)

GOL views on D72A: Plan TYPE GOL; Sections C-C (the counterpart of OL B-B,
with the Z-bar), E-E (across the curb, the counterpart of OL D-D), F-F
(extension, shared with OL) and G-G (along the curb, through the Type 24
grate).

**Drawn (provisional): Section G-G only.** Interior 2'-11 3/8" between T walls,
grate on both walls, 4:1/4:1 benching (D72F General Note 8; drawn
schematically, not dimensioned), 10" Min slab, no H (the sheet prints none).
Rows tagged come from the engine's own geometry: "length" is the 2'-11 3/8"
grate direction (`_GOL_BOX_L_INT`), so BM2 lies in the page, BM1 is end-on, and
the cut walls are the width walls (HWT/HWB). VB is on both walls. The
length-wall, extension and pipe rows are OFF on G-G.

**Not drawn yet, on purpose:**
- **E-E:** D72A dimensions the box **4'-6" interior** across the curb (the
  dimension lines run between the inner faces). The engine models 3'-0"
  (`_BOX_W_INT`), so drawing E-E would print a box the barlist doesn't
  build. Item 6 above read 4'-6" as overall; the sheet says interior.
- **C-C:** carries the Type 16 Z-bar, still open (questions 1-5 above).

**Open for Dane (GOL):**
- G1. Box size: 4'-6" interior across the curb x 2'-11 3/8" along it? This
  changes the mat lengths, hoop lengths and counts.
- G2. Top 2'-0" hoops: C-C and G-G print `#5 [ @ 5`, E-E prints `@ 6`. The
  engine uses @6.
- G3. Mat: C-C and G-G give #5 @5, E-E gives @6.
- G4. The `#5 @ 5 EACH WAY` callout on GOL C-C points at the end wall. The
  engine emits #4 @10 top-slab bars (ETL/ETT) shared with OL.
- G5. Extension row EHS has no GOL view to sit on.
- G6. L runs from the box's INNER face to the extension end; the 6" end
  wall is outside L. (`diagram_gen` comments say "outer face".)
- G7. Not modelled: the Note 2 ¾" plain protection bar and the D74 curb support.
## UPDATE 2026-11-07 — extension floor Z-bar (bend Type 16)

Source: the engineering notes "For GOL and OL, Section B-B and Section C-C,
we have a type 16 bend z-bar" (two handwritten pages plus two sticky notes),
checked against D72A Sections B-B (OL) and C-C (GOL).

**Which bar it is.** On both sections, the bar is the `#5 @ 5` longitudinal in
the sloped (10% min) extension floor:
- it drops into the box wall for Note 5's 15" minimum lap (**E**),
- runs up the slope (**D**),
- and turns up the far end wall (**C**).

The engine didn't generate this bar before. It now emits it as mark `EZ` on
both OL and GOL.

**Rules implemented as written:**

| Leg | Rule | OL default (L=7', H=6'-6") |
|---|---|---|
| E | 15" always (= Note 5) | 1'-3" |
| C | 20" usually, or 2'-0" (Waldo 2026-11-07). Input `zbar_c_in`, default 20" | 1'-8" |
| run (chart **H**) | L + 3" − 3'-3" ("from bottom") | 4'-0" |
| rise (chart **K**) | H + 6" (top) − 2'-3" − 20" | 3'-1" |
| D | √(run² + rise²), rounded up to the inch | 5'-1" (60.6") |
| stock | E + D + C − 2 bends (#5) | 7'-9" |

**A note on the letters.** The notes write both the run and the inlet height
as "H"; the code keeps them separate. With C and E vertical, the Type 16
chart's H (offset across the legs) is the horizontal run and K (offset along
the legs) is the vertical rise, so the notes' letters agree with the chart.

**Answered by Waldo 2026-11-07**
- **"Usually 20"" was the tail, not the run.** E stays 15"; C is 20" usually, or 2'-0". This replaces the earlier 1'-6"/2'-0" choice, so question 1 below no longer has a 20" run to reconcile.
- **Count:** keep floor(extension bar span / 5) + 1.
- **Slope:** Waldo isn't sure. D72A marks the floor "10% **Min**", which is a minimum, so the steeper floor the rise rule gives (37" in 48" at L = 7', H = 6'-6") still complies. The rules stay as written and are flagged for Dane.
- **The "L + 3" + 3" + 2' tail" bar:** this formula leaves out the right-angle legs drawn on the same sketch, so it isn't the bar's full length. It is still not emitted (see question 3).

**Open — for Dane**
1. **Which L the run uses.** D72A dimensions L from the box's outer face to
   the end of the extension. At L = 7' the rule gives a 4'-0" run, but the Z
   sketch says the run is "usually 20"". Is the L in "L + 3" − 3'-3"" the plan
   L (7/10/14/21'), or another length?
2. **Count.** We use floor(extension bar span / 5) + 1, the convention his
   reference barlist confirmed for the box bottom mat. Confirm for the floor.
3. **The 2'-0" right angle.** The notes mention "a 2' right angle on the Z
   bar", and separately a bar of `L + 3" + 3" + 2' tail`. Which bar family
   carries each? **Neither is emitted** until that's clear. The C = 2'-0"
   choice already covers a 2'-0" end leg on the Z-bar itself.
4. **H in the aSa file.** BarRow has no H column, so the run is printed in
   the notes. C, D, E and K are exported. Does Pinnacle need H for a Type 16?
5. **Bend deduction.** Both bends use the standard 90° deduction (2 × #5),
   although the real bends are shallower than 90°. Confirm the shop convention.
6. **Low inlets.** When H + 6" − 2'-3" − 20" ≤ 0 (H ≤ 3'-5"), there is no rise
   and the bar isn't emitted; the reasoning log says why.

## UPDATE 2026-11-08 — owner answers (for the Dane meeting)

Decisions from the owner on the open OL items above, and what the engine now
does about each.  Nothing here is Dane-confirmed; the point is to put real
rows on the barlist, flagged, so he can correct them.

| # | Open item | Decision | Engine |
|---|---|---|---|
| 1 | Vertical qty (his 25 vs our 32) | Emit 32, flag it | Unchanged qty 32; the flag now says it is deliberate and that his count decides |
| 2 | Four marks not generated (mk504-507) | Do the best we can, flagged | **Emitted as DRAFT rows**, see below |
| 3 | Type 19 leg letters (his H vs chart C) | The chart is right | No code change; we keep B, C, D, K, O |
| 4 | Spliced-horizontal count | Flag it | EHS carries its own flag: the count is a fit to one number |
| 5 | Barlists for OL and GOL | Later | Still the real fix; every DRAFT row is replaced by his numbers |
| 6 | Extension bar model | Yes, keep it | U-bars @5, top slab @10 each way, longitudinals L + 15" unchanged (flags stay until his barlist) |

**GOL box footprint.** The D72A TYPE GOL plan (page 228) dimensions
`T | 2'-11 3/8" | T` along the curb, which confirms the 2'-11 3/8" interior in
that direction.  It does not show the other direction; Section E-E's 4'-6"
(question G1) is still open.

### The four DRAFT marks (rule `*_pipe_bars`, emitted last)
Dane's 7-31 barlist is not in this repo, so these are inferred from geometry
the engine already holds and the D72A callouts.  Each carries a review flag
starting `DRAFT`.  They are emitted from the last rule so no existing mark
number moves (bar marks are numbered in emission order within a size).

| Row | His mark | Basis (all inferred) |
|---|---|---|
| `VBC` | 504, bottom-right-corner verticals | 2 extra verticals at the extension-opening corners, same L-bar as the ring verticals |
| `EFC` | 505, chamfer floor bars | Type 19 at 10 deg: K = 6" each end, B = D = ceil(K / cos 10) = 7", C = O - 2K, O = extension span, @5 along L; no bend deduction (shallow bends) |
| `EEH` / `EEV` | 506 / 507, right-side section mats | Extension end-wall mat, #5 @5 each way (the GOL C-C callout reads `#5 @ 5 EACH WAY`): horizontals span the width, verticals the depth |

**Questions these draft rows put to Dane:** how many corner verticals and at
which corners; the real Type 19 legs and count; which wall the section mats
sit on and their spacing; and whether a shallow Type 19 bend takes a
deduction.  No drawn view tags any of them yet.

### OL / GOL Inlet Top (DRAFT, 2026-11-20)

Draft templates for an OL or GOL top by itself on an existing box (the
shared inlet-top builder): the BOX walls' own rows over the top's height
(#5 @6 top 2'-0", Table C below; verticals per Table C, withheld until a
lap into the existing box is entered), every row DRAFT.  Open:

| # | Question | Why it matters |
|---|---|---|
| T1 | The extension's steel is NOT in a top's list | The top page (OL D-D = the OS box; GOL C-C) draws the channel as the sheet does, but no channel U-bars, longitudinals, top slab or Z-bar are emitted: nothing says how a top's extension is reinforced |
| T2 | OL top at exactly 2'-0" prints one below-top course (2 bars/direction) | The whole unit's `floor(run / sp) + 1` form at zero run; kept as the whole unit's row, flagged |

## UPDATE 2026-11-22 — Type 16 H and K follow the chart

Owner decision ("follow the chart", pointing at the SCS Typical Bar Bends
Type 16): the Z-bar's **H is the vertical rise** (H + 6" - 2'-3" - 20") and
**K is the horizontal run** (L + 3" - 3'-3"). Until now the engine wrote the
run to H and the rise to K. The values, D and the cut length are unchanged;
only which column carries which moved, in the barlist, the notes, the CSV
(K), aSa (H and K) and the Section B-B / C-C dimension labels ("Z-bar H",
"Z-bar K", so they cannot be read as the inlet height H). The Type 16 bend
sketch (static/shapes/Type16.svg) is drawn like the chart without its hook foot.
