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

## UPDATE 2026-11-20 — GDO / GO / OS Inlet Top (DRAFT, no barlist)

Dane asked for a GDO top by itself, with an interior that can be changed.
Three new picker entries now exist as drafts: **GDO Inlet Top**, **GO Inlet
Top** and **OS Inlet Top**. The whole units are untouched (a test pins their
nominal rows).

**What a top emits.** The whole unit's wall steel over the top's own height,
no bottom mat: top 2'-0" horizontals #5 @6oc, below-top #4 (GDO @6oc, GO
@9oc, OS @8oc), U-bars with 1'-0" corner legs, bar length = interior + 2T − 6".
The rows come out of the whole unit's own rule; at the plan interior and
H ≥ 2'-0" they are the whole-unit rows bar for bar (test).

**Inputs.** Interior width and length (defaults = the plan interior), T,
height (top of existing box to top of grade), vertical lap, number of tops.

**Every row is flagged DRAFT**, so it cannot be approved or released to aSa.
No drawing is registered for any of the three.

**Open for Dane — this is what turns a draft into a real template:**

1. **Which bars make up a top?** Only wall horizontals and verticals are
   emitted. The G2 top also has A/B bars, right angles and hoops; nothing on
   D72E / D72A or his barlists shows those for these units, so none are
   emitted.
2. **Verticals.** Shape (straight, or an L like the G2 top's inside
   verticals?), how far they lap into the existing box, and top cover. The lap
   is an input with no default; blank = no vertical row, and the log says so.
   Count stays the whole unit's round(perimeter / 6) + 2.
3. **Tops under 2'-0".** The 2'-0" band is clamped to the wall: one course per
   full 6", no below-top tier (the G2 shallow-box rule, not confirmed here).
   Is that right, and does a short top still get #5?
4. **Changed interiors.** Lengths follow the entered interior. Does the count
   or bar size change when the interior or grate changes (double grate, T
   other than 6")?
5. **Height.** Is "top of existing box to top of grade" the dimension he
   orders a top by?
6. **OS cage basis.** The OS whole unit measures its cage over H + 4" rim +
   10" slab. The OS top has no slab, so it runs over the top's height alone.

A barlist for one top of each type, at any size, answers most of these.

**Not built, and why:** GT1-GT4 and G3/G5 tops (the curb steel is pinned to
whole-unit counts and its place on a top is unknown), G1 top (same wall
pattern, held until the picker's G-inlet tree is settled), OL/GOL tops (one
rule mixes mat, verticals and horizontals; the GOL box size and cage basis
are still open in docs/ol_gol_inlet_dane_review.md), and the "modified" G2
top (thinner wall and a grate arrangement the G2 top does not model).
