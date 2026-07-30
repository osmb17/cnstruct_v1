# OL / GOL Long Inlets — Dane Review Tracker

> **PLAN-DERIVED. No Dane barlist exists for either unit.** Everything below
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
