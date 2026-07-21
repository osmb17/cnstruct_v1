# GT1 / GT2 Grate-Top Inlets — Dane Review Tracker

Source of truth: Dane Rios's hand barlists, Job 1679817 (For: Greg Flores,
dated 7-17-26): **gt1** emailed 2026-07-19, **gt2** emailed 2026-07-20.
Standard sheets: Caltrans 2025 D72D (plans/sections, PDF page 231) and D73D
(PDF page 238). Dane: "these units only have variables on wall thickness and
curbs. But usually stays pretty similar to this layout."

Both barlists reproduce exactly at nominal (H=6'-6"; GT1 T=6", GT2 T=8") —
locked by `TestGTInletDaneBarlists`.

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
4. **G1/G3/G5 length form**: GT2's T=8 list confirms lengths of
   interior + 2T − 6, not interior + T. The two coincide at T=6 (the only
   G1/G3/G5 data point), so the standard G-inlet model may under-length bars
   at T>6. Do NOT change g_type_inlet_rules without Dane confirming.
5. **GT3 / GT4**: barlists still pending (Dane 2026-07-20: "in the morning";
   Illustrator issues delayed them). Add templates when they arrive.
6. **H scaling**: curb bars assumed H-independent (curb rides at the top).
   Horizontal/vertical scaling with H uses the same shapes as G1/G3/G5;
   single H data point (6'-6").
