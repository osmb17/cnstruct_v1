# GO / GDO Grate-Opening Inlets — Dane Review Tracker

Source of truth: Dane Rios's hand barlists, Job 1679817 (For: Greg Flores,
dated 7-17-26), both emailed **2026-07-26**. Dane: "both units are able to go
above 8ft if needed. For 8ft and below for vert height, GO has Horiz #4 @9oc
and Verts #4 @6oc. GDO horiz #4 @6oc and verts #4 @6oc."

Standard sheet: **D72E** "CIP DRAINAGE INLETS - TYPES GO AND GDO" (2025 book,
PDF page 232). The precast twins are on D73E. These templates model the CIP
family, the same call the G1/G3/G5 and GT rebuilds made.

Both barlists reproduce exactly at nominal (H=6'-6", T=6") except one GDO row
— see the open item below. Locked by `TestGOInletDaneBarlists`.

## Model on record

- **Fixed interior**, both units share a 2'-11 3/8" grate direction (Type 24
  grate): GO is 2'-8" wide, GDO is 4'-9" wide. Only H and T vary.
- **Bar lengths = interior + 2T − 6"** (3" clear each end), rounded up to the
  inch — the same form the GT family confirmed. At T=6" this gives GO
  3'-2"/3'-6" and GDO 5'-3"/3'-6", matching both sheets.
- **Bottom mat** #6 @4oc: spans-width qty = ceil(L_int/sp) + 2 (11 on both);
  spans-length qty = floor(w_len/sp) + 1 (10 GO / 16 GDO). Same rule as GT.
- **Verticals** #4 @6oc all around, L-bar, leg = H + 5", 1'-0" foot,
  qty = round(perimeter/6") + 2 (29 GO / 37 GDO). Same rule as GT1/GT2.
- **Horizontals, two tiers** (the G1/G3/G5 pattern rather than GT's single
  tier): #5 @6oc through the top 2'-0" (8 per direction on both), then #4
  below — @9oc on GO, @6oc on GDO. Corner legs 1'-0" throughout.

Marks follow Dane's: verticals 400, top horizontals 501/502, below-top
horizontals 401/402.

## Open items for Dane

1. **GDO below-top horizontal quantity — the one line that does not
   reproduce.** His GDO sheet prints **14** for both mk 401 and mk 402, which
   is exactly GO's count, while the same row states **@6oc** (and his email
   repeats @6oc for GDO). Over the 54" below-top run, @9oc gives 7 courses
   × 2 walls = 14 (GO, correct) but @6oc gives 10 × 2 = **20**.

   GDO otherwise looks like GO's sheet with the lengths edited (3'-2" → 5'-3"),
   so the most likely explanation is that the quantity was not updated when the
   spacing changed. Per Waldo 2026-07-26 the engine **follows the formula and
   emits 20**, with the row review-flagged so the difference is visible on the
   barlist. Confirm: is GDO @6oc (→ 20) or @9oc (→ 14)?

2. **Behaviour above 8'-0".** Dane confirmed both units can exceed 8 ft, but
   only specified the schedule at 8 ft and below. The templates allow H up to
   14 ft and emit a warning above 8 ft that the spacing is unconfirmed. Ask
   what changes on a taller inlet — presumably the below-top spacing tightens,
   and possibly the vertical size.

3. **Vertical extension H + 5"** (6'-11" at H=6'-6") is taken from a single
   height, exactly as with the GT family. Confirm it holds at other heights,
   and whether it tracks the 10" bottom slab shown in the sections.

4. **Curb / dike steel is not modelled.** Both sections show an adjacent curb
   (GO) or dike (GDO) with "match adjacent curb" callouts, and the GDO plan
   shows a wider dike wing. Neither barlist lists curb bars, so the templates
   emit none. Confirm nothing is expected there, or send a list with the curb
   included.

5. **Top-band count basis.** The top 2'-0" band gives exactly 4 courses per
   wall at @6oc (8 per direction), which matches both sheets. That is a clean
   `zone / spacing` with no fencepost; the below-top tier uses
   `floor(run/sp) + 1`. The two tiers therefore count differently — confirm
   that is intended before trusting a non-nominal height.
