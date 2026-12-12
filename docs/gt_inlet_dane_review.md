# GT1 / GT2 / GT3 Grate-Top Inlets — Dane Review Tracker

Source of truth: Dane Rios's hand barlists, Job 1679817 (For: Greg Flores,
dated 7-17-26): **gt1** emailed 2026-07-19, **gt2** emailed 2026-07-20,
**gt3** emailed 2026-07-22.
Standard sheets: Caltrans 2025 D72D (plans/sections, PDF page 231) and D73D
(PDF page 238). Dane: "these units only have variables on wall thickness and
curbs. But usually stays pretty similar to this layout." GT3 (2026-07-22):
"Can only go up to 6ft 6in tall for H. Wall thickness standard is 6in."

All three barlists reproduce exactly at nominal (H=6'-6"; GT1/GT3 T=6",
GT2 T=8") — locked by `TestGTInletDaneBarlists`.

## Model on record

- Fixed interior length 2'-11 3/8" + 3'-5 3/8" = 6'-4 3/4" (tandem Type 18
  grate bays, stove-bolted, no middle wall). Interior width 2'-0" (GT1) /
  3'-0" (GT2).
- Bar lengths = interior + 2T − 6" (3" clear each end), rounded up to the
  inch. Confirmed by BOTH lists (this is the T=8 data point that
  distinguishes `int + 2T − 6` from the `int + T` form used in the G1/G3/G5
  model — see open item 4).
- Vertical qty = round(perimeter/6") + 2 over the bar-length ring
  (40 GT1 / 46 GT2 — same formula as the G1/G3/G5 `_n_vert`).
- Horizontal courses = floor(H/6") + 2 per wall pair (30 each direction).
- Bottom mat: spans-width qty = ceil(L_int/sp) + 2 (18 / 22);
  spans-length qty = floor(w_len/sp) + 1 (7 / 12).

### GT3 (2026-07-22 list, H=6'-6", T=6")

Same fixed interior and length model as GT1 (2'-6" / 6'-11" bars). Deltas:

- Verticals 6'-9" (ext = H + 3", between GT1's +2 and GT2's +5), qty 39 =
  round(perim/6) **+ 1** where GT1/GT2 are + 2 (`vert_qty_add`).
- Curb verts are NOT short splice bars: they are full-height **extended wall
  verticals** (the section's "EXTEND WALL Reinf" callout) — 14 #5 L-bars,
  leg = H + 9" = 7'-3", 1'-0" foot, qty = floor(l_len/6") + 1 (a clean
  spacing formula, unlike GT1/GT2's pinned curb counts). Dane mk 501.
- Curb longitudinal: 3 **#5** (GT1: 4 #4, GT2: 3 #4).
- Bottom mat counts 22 / 12 @5oc do NOT follow the GT1 count basis (which
  gives 18 / 7). Pinned via `mat_qty_add=(4, 5)` — see open item 7.

## Open items for Dane

1. **Curb quantities pinned** (ASSUMPTION): GT1 50 curb verts + 4 long.;
   GT2 16 curb verts + 3 long. Single data point each; no scaling rule.
   GT1's 50 doesn't fall out of any perimeter/spacing formula we tried
   (perimeter @6oc gives ~40) — is it both faces, or curb both sides?
   GT1 shows "match adjacent curb (Type D shown)", GT2 Type E. Do we need a
   curb-type input, and how do qty/legs change per curb type?
2. **GT2 vertical length**: Dane lists 6'-11" (H+5") where GT1 is 6'-8"
   (H+2"). Pinned as per-type extensions (2" / 5"). Is the extra 3" the
   deeper GT2 bottom slab (10" vs 8"), i.e. leg = H + slab − 6"? That form
   gives 6'-8" / 6'-10" (1" short on GT2).
3. **Bottom mat count basis**: 18 @5oc (GT1) vs 22 @4oc (GT2) both match
   ceil(L_int/sp)+2, but the two directions use different rounding bases.
   Confirm the intended count rule before trusting non-nominal T.
4. **G1/G3/G5 length form** — **RESOLVED 2026-07-26, code changed.**
   GT2's T=8 list said interior + 2T − 6, not interior + T; the two coincide
   at T=6, which was the only G1/G3/G5 data point, so this was held open.
   Dane's G1 example sheets (Box "G2 details") settle it: six sub-examples at
   **T=8"** print 2'-10" / 3'-10" = interior + 2T − 6, where interior + T
   would give 2'-8" / 3'-8". The six T=6" sub-examples print 2'-6" / 3'-6",
   where both forms agree — a clean control. `_std_geometry` in
   `g_type_inlet_rules.py` now uses interior + 2T − 6, matching the GT family.
   No locked test moved (all of Dane's 7-16 barlists are T=6"); locked going
   forward by `TestG1GoldExamples`.
5. **GT4**: built 2026-07-26 as a PLAN-DERIVED template (no Dane barlist
   yet), from the D73D sheet + the SB3129 (Caltrans 05-0N7AU4) job markups
   in `~/VistaSteel/BoxJobs/SB3129 Caltrans Drop Inlets/`. Model: GT2 body
   (3'-0" interior, T=8" nominal, #6@4 mat, tandem **Type 24** grates) +
   GT3-style curb (extended wall verticals, variable gutter depression,
   "MATCH ADJACENT CURB Type A") + the sheet's "#4 Tot 3 ADD" as the curb
   longitudinals. ASSUMPTIONS pending his gt4 list: `vert_ext=5` (carried
   from GT2) and all counts. Locked by `test_gt4_barlist` with
   model-computed (not gold) values — replace with his numbers when the
   list arrives.

   **CURB VERT UPDATED 2026-07-26 (Dane + Waldo).** The plan-derived
   extended-wall-vertical curb (H + 9", scaling with height) was WRONG.
   Dane: "put a 1ft 1in length on the bar sitting in the curb and 2ft tail
   standing vertically." Waldo then corrected dimension A: it must not be a
   big number, it is **wall thickness + 10" or 11"**. Now built as a short
   L-bar with **A = T + 11"** (the leg sitting in the curb) and
   **B = 2'-0"** (the vertical tail), quantity still on the @6oc curb-wall
   spacing. A tracks wall thickness and is independent of H, pinned by
   `test_gt4_curb_vert_a_tracks_wall_thickness`.

   **RESOLVED 2026-08-08 (Waldo):** re-confirmed the T-driven form after a
   second look at the D73D curb detail ("7" Min @ FACE OF CURB", curb width
   "VARIES DEPENDING ON CURB TYPE", "#5 [] @6 ALL AROUND TOP 2'-0" Min").
   A is NOT driven off the 7" face-of-curb dimension or the curb-type width:
   it is wall thickness + 10" or 11", and the constant is **pinned at 11"**
   (A = 1'-7" at T=8"). B stays 2'-0", matching the sheet's TOP 2'-0" Min.

   **STILL OPEN on this bar:** (a) 10" vs 11" is decided as 11" per the above,
   but it is still a Waldo call, not a Dane barlist — revisit when his GT4
   list arrives. (b) Dane's "1'-1"" for the curb leg does not equal T + 10 or
   T + 11 at any thickness we run (at T=8 those give 18"/19"), so his figure
   and the wall-thickness rule disagree — confirm which governs, and whether
   the 1'-1" was measured on a different wall thickness.

   **NEW 2026-08-15 — a candidate reconciliation, from D72E Table A.** The
   GO/GDO sheet dimensions the curb off the wall in exactly this form, with
   the constant set BY CURB TYPE:

   | CURB TYPE | NORMAL CURB HEIGHT | CURB BATTER | DIM "a" | DIM "b" |
   |---|---|---|---|---|
   | A1-6 | 6" | 1½" | T+7½" | T+6½" |
   | A1-8 | 8" | 2" | T+7" | T+6" |
   | B1-6 | 6" | 4" | T+5" | T+4" |
   | TYPE A DIKE | 6" | 3" | T+6" | T+5" |

   Sheet note: "Height of curb opening will vary with the type of curb and the
   depth of the local depression."

   **At T=8", T + 5" = 1'-1" — Dane's exact figure.** So (b) may not be a
   contradiction at all: the form is right and the constant is wrong (5, not
   11), and it is curb-type driven rather than fixed. Two caveats before
   acting: Table A is on D72E (GO/GDO), not the GT sheet, and Table D on D72G
   assigns GT3/GT4 an **A2-8**, which is not a row in this table. Engine
   unchanged at T + 11" pending Dane. This also reframes open item 1: the
   curb-type input question now spans the whole inlet family.
   Note: D73D/D73G are the PRECAST family and allow **H ≤ 6'-9"**; the CIP
   D72D family the templates model caps at 6'-6". The engine keeps the CIP
   6'-6" cap for all GT types.
6. **H scaling**: GT1/GT2 curb bars assumed H-independent (curb rides at the
   top); GT3 curb verts DO scale with H (full-height extended verticals,
   H + 9"). Horizontal/vertical scaling with H uses the same shapes as
   G1/G3/G5; single H data point (6'-6").
7. **GT3 bottom mat counts** (ASSUMPTION): Dane's 22 x 2'-6" + 12 x 6'-11"
   @5oc exceed the GT1 count basis (18 / 7) even though the bar lengths and
   interior match GT1 exactly. Possibly the mat extends under the
   depression-apron slab toes (Section D-D shows 6" beyond each wall face:
   0-6 | T | 2'-0" | T | 0-6). Pinned as +4 / +5 deltas on the GT1 basis;
   ask Dane for the count rule before trusting non-nominal T.
8. **GT3 vertical qty 39** (ASSUMPTION): one less than the GT1/GT2 formula
   (+2 → 40). Possibly one vertical displaced by the curb-side extended
   bars. Pinned as `vert_qty_add=1`.

## GT1-GT4 Inlet Top (DRAFT, 2026-11-20)

Draft templates for a GT top by itself on an existing box (same builder as
the GDO/GO/OS tops): the whole unit's #5 @6 horizontals over the top's
height, verticals withheld until a lap into the existing box is entered,
every row DRAFT.  Two things the whole-unit rules do not answer:

9. **Curb steel on a top.** The curb sits in the top band, so the top
   carries the curb rows exactly as the whole unit emits them: GT1 50 x CV
   (3'-0" | 0'-6" | 0'-6" U) + 4 x CL, GT2 16 x CV (L) + 3 x CL, GT4
   CV (T + 11" | 2'-0" L) + 3 x CL.  Is that right for a top built on an
   existing box, and does the curb vert's splice to the wall vertical still
   hold when the wall vertical is a straight bar lapped into the old box?
10. **GT3 curb vertical withheld.** GT3's CV is the extended wall vertical
    (H + 9" leg, 1'-0" foot into the slab).  A top has no slab, so its lap
    into the existing box is the same unknown as the wall verticals' and
    the row is left off with a warning.  What length and shape should the
    GT3 top's curb-side verticals have?
