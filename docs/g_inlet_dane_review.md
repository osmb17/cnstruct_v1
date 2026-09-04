# G1 / G3 / G5 Inlet — Dane Review Tracker

Standard Plan: **D72B / D72C** (2025), the CIP family. Tables on D72G, general
notes on D72F. Source: Dane Rios hand barlists emailed 2026-07-16
(`Xerox Scan_07162026162350.pdf`, pages G1 / G3 / G5).

## Sheet identification (settled 2026-07-21)

These templates cited D73B/D73C (precast) through 2026-07-21 while their own
docstrings said "CIP", and the G2 templates cited D73A, which carries no G-type
inlet at all (it is OS / OL / GOL). Re-checked against the 2025 book with
`./tools/lookup_plan.py`; the G-type inlets appear in two parallel families:

- **D72B / D72C = CIP** Drainage Inlets, Types G1 through G6 (tables D72G)
- **D73B / D73C = PRECAST** Drainage Inlets, Types G1 through G6 (tables D73G)

Dane's barlists are the **CIP** family. Four independent discriminators, all
agreeing, none contradicting:

| Evidence | Dane's 7-16 barlist | D72B (CIP) | D73B (precast) |
|---|---|---|---|
| Max height H | "Height can not exceed 6'-6"" | **6'-6" Max** | 6'-9" Max |
| Bottom mat | "#4 @9oc Bottom Mat" | **"#4 @ 9"** on the sheet | not shown (Table F) |
| Top 2'-0" horizontals | "#4 @6oc horizontal Top 2ft" | **"#4 @ 6 / TOP 2'-0" Min / ALL AROUND"** | not shown (Table C) |
| Segment joints | none (one continuous cage) | **none** | "KEYED JOINT" x5 |

The 2'-11⅜" interior on Dane's sketch is **not** a discriminator: it appears in
both D72B and D73B. Dane's note that wall thickness "can vary up to 10" if
inspector approves" is also a field/CIP notion, not a precast one.

Nothing here changes a calculation; the sheet numbers were the only thing wrong.

## Model (settled per Dane)

- **Interior is FIXED 3'-0" (long) × 2'-0" (short).** "X and Y do not change."
- Only variables: **H** (height, grate to flowline, ≤ 6'-6") and **T** (wall
  thickness, 6" standard, up to 10" if the inspector approves).
- No top-slab rebar (steel grate frame) and no separate perimeter hoop — the
  #4 top-2ft horizontal bars serve that role.
- G1 = no curb. G3 = curb on one 3'-0" wall, verticals run up into the curb
  (taller + beveled). G5 = "identical to G3" but keeps regular verticals all
  around and adds separate offset (crank) dowels that splice to the verticals
  and turn into the curb.

## Reproduced exactly at nominal (H=6'-6", T=6")

Ring centerline dims: long = 3'-0"+T = 3'-6"; short = 2'-0"+T = 2'-6".

| Bar | G1 | G3 | G5 |
|---|---|---|---|
| Bottom mat #4 @9" (span 2ft / span 3ft) | 5 / 4 | 5 / 4 | 5 / 4 |
| Top-2ft #4 U-bar, 2ft / 3ft walls @6" | 8 / 8 | 8 / 8 | 8 / 8 |
| Below-top #3 U-bar, 2ft / 3ft walls @6" | 22 / 22 | 22 / 22 | 22 / 22 |
| Verticals #3 L-bar (6'-9"+1'-0" foot) @6" | 26 all around | 22 non-curb | 26 all around |
| Curb-side verticals #3 (7'-9"+1'-0") @6" | — | 10 | — |
| #4 horizontal in curb (3'-6") | — | 4 | 4 |
| Curb splice dowel #3 (A2'-6 B0'-6 C0'-1½ D0'-6) @6" | — | — | 10 |

Locked by `TestGInletDaneBarlists` in `vistadetail/tests/test_engine.py`.

## Open items / assumptions to confirm with Dane

These generalizations come from a **single data point each** (all three
barlists are at H=6'-6", T=6"). They reproduce Dane's numbers exactly at
nominal; scaling to other H / T is assumed, not confirmed:

1. **Below-top horizontal course count** = `floor((H−24")/6") + 2` per wall
   (→ 11 courses at H=6'-6"). Confirm the count for shorter inlets.
2. **Perimeter vertical count** = `round(perimeter_CL / 6") + 2` (→ 26 at
   T=6"). Confirm the +2 (corner closure) and behavior as T grows.
3. **Curb quantities** (G3 curb-side verticals = 10; G5 splice dowels = 10;
   curb horizontal = 4) are pinned via `floor(L_CL/6") + 3` and a fixed 4.
   Confirm whether these scale with H/T at all.
4. **G3 non-curb vertical count** = all-around − 4 (→ 22). Confirm the −4.
5. **Curb-side vertical length** = H + 15" (curb adds ~1'-0"). Confirm the
   added height and the bevel/cut allowance.
   *Sheet check 2026-07-31:* the plans say the added height is NOT a
   constant — D72B's G3 section reads "MATCH ADJACENT CURB TYPE, TYPE A
   SHOWN" and D72A Note 6 says curb-opening height "will vary with the type
   of curb and the depth of the local depression". So H + 15" is a
   Type-A-at-nominal fit; a different adjacent curb changes it. The eventual
   fix is a curb-type input, not a better constant.
6. **G5 splice-dowel bend type**: Dane's sketch shows a circled bend-type
   symbol that did not scan legibly; modeled as a 4-leg offset (shape "S",
   A2'-6 B0'-6 C0'-1½ D0'-6) with the bend-type number left blank. Confirm
   the Caltrans bend-type number. (Not on the D-sheets — bend-type numbers
   are chart conventions, so this stays a Dane question.)

## Resolved from the sheets (2026-07-31, D72B/D72C/D72F pass)

- **Heavier top/bottom steel is the plan's own detailing.** D72B Sections
  A-A / D-D / E-E print "#4 @ 6 ALL AROUND TOP 2'-0" Min" and "#4 @ 9"
  bottom mat right on the sections. Table C's #3@6 is only the wall band
  between. The old "G1 ~16% over Table B" worry is closed — Table B's Note 3
  calls its quantities approximate and design-only.
- **Cover values confirmed** (D72F Note 3): bars centered in the wall,
  horizontal bars on the exterior face, bottom slab 3" clear interior face,
  top slab 2" clear exterior face. Matches the 3"-clear bar-length model.
- **Pipe-opening convention corroborated** (D72F Note 5): additional
  reinforcement each side = half the interrupted mains, plus 4 diagonal bars
  (1 per side) for pipes >= 42", bars sized to the larger main. Same
  convention family the L-headwall and G2 pipe rules use.

## Not yet received

- **G4, G6** barlists — G6 (same-slope gutter) remains on its existing model.
  Update when Dane provides them.
  *Sheet notes for when they arrive:* D72C Note 3 says G4 = G2 "except for
  the addition of a curb and sloped grate", and Note 2 gives G4 either Type
  18 or Type 24 grates (G2 is Type 24 only) — so the G4 rebuild should be
  the G2 model plus curb, not a fresh derivation. D72B Section E-E draws the
  full G6 cage (Type E curb face, 1:1 fillet, Detail B "#4 ADD" bars
  matching the bottom of the grate frame), and D72B Table 1 sets T = 12"
  whenever L1 or L2 exceeds 2'-10" on the expanded types.

### G4 / G6 wall and mat spacing is @12" — almost certainly wrong (2026-08-23)

Raised by Waldo: the G-family plan diagrams all called out `@ 12" ALL AROUND`,
"usually @6 or even @9".

Two separate problems sat behind that one caption, and only the first is fixed:

1. **G1/G3/G5 — stale drawing, barlist was right.** The captions were written
   in April 2026, when all six types ran the variable-L model. The July rebuild
   (`e0eed3d`) moved G1/G3/G5 to Dane's 7-16 barlists — walls @6" oc, bottom
   mat @9" oc, #4 in the top 2'-0" and #3 below — but nobody revised the
   drawings, so they kept describing the old model. G5's even said #5, which
   the rebuilt G5 never used. Fixed: the caption is now generated from the
   same constants the rules run on, so the two cannot drift apart again.
   No quantity changed.

2. **G4/G6 — the @12" is in the engine, and it is unsourced.** Here the
   drawing matches the barlist, so the caption was not the bug. The literals
   live in `rule_g4_wall_bars` / `rule_g6_wall_bars` (walls, #5 and #4
   respectively) and `_gt_bottom_mat` (mat, #4), and no plan sheet or Dane
   barlist is cited for any of them. They are inconsistent with the rest of
   the family, which is @6" throughout with a @9" mat, and with these same
   templates' own top slab and hoops, which are already @5".

   **NOT changed** — it would move real quantities on an unverified model, and
   the G4/G6 rebuild is already waiting on Dane's barlists (above). Doubling
   the wall spacing roughly halves the wall steel, so if @12" is wrong these
   inlets are being under-quantified now.

   *Ask Dane:* on a G4 and a G6, what is the wall horizontal/vertical spacing,
   and the bottom mat spacing? If they follow G1/G3/G5 at @6" walls and @9"
   mat, this is a three-line change.

### Expanded G2: A/B reg span settled, #6 height gate contradicts gold (2026-08-23)

Three corrections came in through the review inbox (Neon `reviews` 12–18).

**Settled — the A/B regular span is the EXPANDED Y.** Review 12, marks 502/400
(A1 and B1 reg), `B: 5'-3½" → 7'-7½"` on a box with Y=5'-8" and Y_exp=8'-0".
The span rule itself is unchanged and still `exterior − 4½"` (2¼" end cover each
side, confirmed by the 31-sheet sweep); what was wrong was feeding it the main
box `y_ext` instead of `y_exp_ext`. 96 − 4½ = 91½" = 7'-7½", exactly Dane's
number. This closes the open question the `rule_g2exp_ab_bars` docstring had
been carrying: every gold sheet has `y_dim_ft == y_expanded_ft`, so the corpus
could never discriminate between the two readings. Applied.

**Already fixed — the qty 34 → 12.** Reviews 16/18, marks 602/603, notes reading
"Y Horz @4oc **full height**". That is the pre-two-zone model, replaced by
`d11367a` earlier the same day. Nothing to do. (Review 17 reverses it, 20 → 34;
reviews 14/15 are mark renumbers with no field change.)

**RESOLVED (2026-08-28) — the 8'-0" #6 gate is a D72G Table C band.** Review 13,
marks 600/601, size `#6 → #5` at H=5'-0", note "Height needs to be 8 foot or
taller for them to be #6 **D72G**".

D72G has now been pulled (2025 book, PDF page 234). It is CIP DRAINAGE INLET
TABLES, and **Table C - WALL REINFORCEMENT** is the source of the rule. Full
transcription:

| TYPE | H≤8 (T=6",UON) HORIZ | H≤8 VERTICAL | 8<H≤20 (T=11",UON) HORIZ | 8<H≤20 VERTICAL |
|---|---|---|---|---|
| OS | #4 @ 8 | #4 @ 6 | #5 @ 6 | #6 @ 4.5 |
| OL | #4 @ 6 | #4 @ 6 | #5 @ 6 | #6 @ 4.5 |
| GOL | #5 @ 6 | #5 @ 8 | #6 @ 5 | #6 @ 4.5 |
| G1 (H≤6'-6") | #3 @ 6 | #3 @ 6 | – | – |
| **G2** | **T=9" #5 @ 5** | **#5 @ 5** | **T=11" #6 @ 4** | **#6 @ 4.5** |
| G3 (H≤6'-6") | #3 @ 6 | #3 @ 6 | – | – |
| **G4** | **T=9" #5 @ 5** | **#5 @ 5** | **T=11" #6 @ 4** | **#6 @ 4.5** |
| G5 (H≤6'-6") | #3 @ 6 | #3 @ 6 | – | – |
| G6 (H≤6'-6") | #3 @ 6 | #3 @ 6 | – | – |
| GT1 (H≤6'-6") | #5 @ 6 | #5 @ 6 | – | – |
| GT2 | T=8" #5 @ 6 | #5 @ 6 | #6 @ 4 | #6 @ 4.5 |
| GT3 (H≤6'-6") | #5 @ 6 | #5 @ 6 | – | – |
| GT4 | T=8" #5 @ 6 | #5 @ 6 | #6 @ 4 | #6 @ 4.5 |
| GO | #4 @ 9 | #4 @ 6 | #4 @ 6 | #6 @ 4.5 |
| GDO | #4 @ 6 | #4 @ 6 | #5 @ 4 | #6 @ 4.5 |

**Why the gold looked like a contradiction.** The band is written as a height
band, but each cell also PRESCRIBES its own T — the G2 light cell prints
`T=9"`, the heavy cell `T=11"`. A box built thicker than the light band's T has
left that band whatever its height. Every sheet in the expanded gold corpus is
T=11" or T=12", i.e. the heavy band, which is why they print #6 at 6'-6" and
7'-0". At the standard thicknesses height and thickness move together, which is
why the height alone looked like the whole rule.

**Applied.** `_wall_band_size(h_in, t_in)` in `inlet_wall_rules.py`: heavy (#6)
when `H >= 8'-0" OR T >= 11"`, light (#5) otherwise. It now drives the
verticals on BOTH the expanded G2 and the standard G2 (the standard one was
emitting #5 at every height, so it was wrong for the whole heavy band). The
full gold corpus passes with the plain expectation `V1 = V2 = #6` — no
workaround and no documented exception, which is the confirmation.

**NOT applied to the top-2ft horizontals.** Table C gives one wall schedule per
band with no top-2ft course at all, so that heavier top course is Dane's
practice layered on the table, not a reading of it. The evidence it does not
follow the band: the standard G2 golds are LIGHT band (T=9", H=4'-0") and still
print those as #6. They stay #6 unconditionally.

### Full sweep against Table C (2026-09-03)

Every inlet type in Table C checked against the engine's wall steel, size AND
spacing, at the light band. **13 of 15 match exactly.**

The house pattern is consistent everywhere it matches: the below-top course is
the table value, and the top 2'-0" course is upsized one bar above it. That
shows up as `HWB/HLB` against `HWT/HLT` on the O-family and as `HW/HL` against
`TW/TL` on G1/G3/G5, and it is the same thing the G2 does. The table has no
top-2'-0" course of its own, so the upsize is practice layered on it, not a
contradiction of it.

**CORRECTION to an earlier note in this file.** It previously said G1/G3/G5/G6
"emit #5 throughout" against the table's #3. That was wrong. G1/G3/G5 emit
**#3 @ 6** for the verticals and the below-top horizontals -- exactly the table
-- with #4 on the top-2'-0" course. No question to ask; they already agree.

### Table C sharpens the open G4/G6 spacing question

The two mismatches are G4 and G6, which is the same issue already written up
under "G4 / G6 wall and mat spacing is @12" above. Table C adds one thing that
section did not have: it does not just say @12" is out of family, it gives the
values.

| | engine | Table C |
|---|---|---|
| G4 | #5 @ **12** | #5 @ **5** |
| G6 | **#4** @ **12** | **#3** @ **6** |

So the guess in that section -- "if they follow G1/G3/G5 at @6" walls" -- is
right for G6 and too coarse for G4, which the table puts at @5" like the G2 it
is derived from. G6 also drops a bar size.

Still not changed, for the reasons already given there. But the question to
Dane can now be asked with numbers rather than as an open-ended one.

**Also confirmed, nothing to do:** Table C caps G1/G3/G5/G6/GT1/GT3 at H<=6'-6"
and gives them no heavy band, which is already how they are fixed.

## G2 standard — Dane's Box "G2 details" material (2026-07-25)

Source: `~/VistaSteel/BoxJobs/G2 details/` (retrieved from the Vista Steel
Box account): training-formula PDFs plus gold barlists `ds400.ex1–ex10`
(T=9", grate 24, X varies, H varies) and the `g2.inlet.grate18..t9.h.*`
H-sweep (interior 3'-0"×3'-0", grate 18, two 24" OD pipes).

### Applied to the engine (2026-07-25, template v5.1)

1. **Vertical lengths corrected**: V1 (deck support) = `H + 15"` wall leg +
   12" slab tail, top 10" field-bent after 1st pour; V2 (grate side) =
   `H + 5"` + 12" tail. Sum-of-legs, no deduction. Every gold sheet agrees;
   the old `H − 4` / `H − T − 4` model contradicted all of them.
2. **Right-angle ("outside vert") count** is grate-driven: `2×(grate/6) + 2`
   → 10 for Type 24 (ds400.ex1 ✓), 8 @6oc for Type 18 (grate-18 sheets ✓).
   Replaces the old `floor(Y_ext/6)+1`.
3. **A/B minimums**: ≥3 A bars, ≥2 B bars (Dane's A&B training sheet).
4. **Pipe-opening bars added** (`rule_g2_pipe_bars`, new `num_pipes` /
   `pipe_wall` inputs): per pipe, 2 #6 top/bottom bars spanning the pipe
   wall (span = wall ext − 6", legs 1'-2") and 4 #6 diagonals
   (2'-4" + 1'-10" 45° + 2'-4"). Matches grate-18 and expanded gold sheets.

Locked by `TestG2InletGoldEx1/Ex2/Grate18` in `test_engine.py`.

### Open questions for Dane (G2 standard)

1. **V1/V2 quantities.** Lengths are settled; counts are not. The Excel
   formulas give 30/20 at ds400.ex1 (gold: 29/20 — within Dane's own ±2
   sheet-to-sheet noise) but 23/18 at the grate-18 3'×3' sheet where gold
   shows **20/20**. Quantity formulas kept as-is pending his rule; the new
   tests deliberately pin lengths only.
2. **Below-2ft horizontal count.** Gold shows 22/wall-pair at H=6'-0"
   (both ds400.ex1 and grate-18 h6.0); engine gives 24. Dane's other
   H values fit `(ceil((H−24)/5)+2)×2`, which also gives 24 at H=6'-0" —
   his two H=6'-0" sheets disagree with every candidate formula.
3. **Pipe diagonal dims for non-24" pipes.** 2'-4"/1'-10"/2'-4" confirmed
   only for 24" OD.
4. **Hoop training PDF −4 vs −5.** The L1.hoops text says `X + T − grate −
   4`; its own worked example and every gold barlist use −5. Assumed typo.
5. **B-bar size.** ds400.ex1 and grate-18 show #4; two sheets in the ds400
   series print #5. Engine stays #4 (his earlier direct confirmation).

## 2026-07-25: full G2-expanded sweep test (31 sheets, T=11/12)

The whole `data/gold/g2_inlet` sweep was run against "G2 Expanded Inlet".
Confirmed exactly: gut = X_int + T − 29, T14 notch E = Y_exp/2 − 18 − 5 with
C = E − 2 (every fixed leg too), the bottom mat, and (after the 7-25 fix) the
A/B exterior−4.5 spans. Open items moved to the master list, section
"2026-07-25 gold sweep" in `OPEN_QUESTIONS.md`: the thick-wall #6@4.5 / #6@4
wall schedule, the missing RA-L2 and pipe-opening families, ext−6 fencepost
counting, dual notch strips with B @12oc, and the ±1" vertical leg constants.

## 2026-07-26: G2 Expanded rebuilt to the 31 gold sheets (template v6.0)

All of the 7-25 sweep items above are now **closed** — the corpus answered
every one of them. The 31 `Ex.g2.inlet.exp` sheets (interior 3'-0" × 4'-6",
grate Type 24, two 24" OD pipes; T = 11" for H = 8'-1"…20'-0", T = 12" for
H = 6'-0"…8'-5") are reproduced **row for row, sheet for sheet**, except for
three internal contradictions in Dane's own sheets (listed below, not fitted).

Notation: `XE` = X exterior, `YE` = expanded Y exterior, `xb` = XE − 6,
`yb` = YE − 6, `L1` = X_int + T − grate − 5 (the gut), `E` = YE/2 − 18 − 5
(the notch), `H` = wall height in inches.

### The model, as built

| Family | Size / spacing | Quantity | Dimensions |
|---|---|---|---|
| Bottom mat BM1 / BM2 | #5 @5" | `CEIL(xb/5)` / `CEIL(yb/5)` | spans `yb` / `xb` |
| Hoops L1 (S6) | #5 @5" | `CEIL(yb/5)` | B = D = `L1` |
| Hoops L2 (T14 notch) | #5 @5" | `2 × CEIL(xb/5)` | E = `E`, C = E−2 |
| Outside verts L1 | #5 @6" | `CEIL(yb/6)` | straight `CEIL(2.5×L1)`, field-bent leaving L1 up |
| Outside verts L2 | #5 @6" | `2 × CEIL(xb/6)` | straight `CEIL(2.5×E)`, field-bent leaving E up |
| Verticals V1 / V2 | #6 @4.5" | total `CEIL(2(xb+yb)/4.5)`; V2 = `CEIL(yb/4.5)`; V1 = total − V2 | V1 leg `H+15"`, V2 leg `H+5"`, both + 1'-0" slab tail |
| Horizontals | #6 @4" | `2 × (FLOOR(H/4) + 2)` per direction | spans `yb` / `xb`, 1'-0" legs EE |
| A1 / B1 (over L1) | #5 / #4 | `MAX(3, CEIL(L1/5))` / `MAX(2, ROUND(L1/6))` | span Y_ext − 4½" + 8" U-tails |
| A2 / B2 (notch) | #5 / #4 | `2 × MAX(3, CEIL(E/5))` / `2 × MAX(2, ROUND(E/6))` | span X_ext − 4½" + 8" U-tails |
| Pipe opening | #6 | 2 + 4 per pipe | span `yb` + 1'-2" legs; 2'-4" + 1'-10"(45°) + 2'-4" |

What changed from the old (Excel-derived) model:

1. **Wall schedule is #6 @4.5" verts / #6 @4" horizontals, full height.** The
   old model used #5 @5" verts and the standard-G2 two-zone horizontals
   (#6 top 2 ft, #5 below). The expanded template now has its own
   `rule_g2exp_horizontals`; `rule_g2_horizontals` is untouched and still
   serves G2 Inlet, G2 Inlet Top and G2 Expanded Inlet Top.
2. **Vertical lengths** are `H+15` / `H+5` wall legs + 1'-0" slab tail
   (same convention Dane confirmed for the standard G2), not `h_adj`-based.
3. **Everything keys off the EXPANDED Y** (`yb = Y_exp − 6"`), not the
   main-box Y. The old bottom mat and hoop counts used the main-box `y_bar`
   and the raw exterior, giving e.g. 16 L1 hoops where gold shows 14.
4. **Two notch strips, not one.** The grate is centred in the expanded Y —
   which is exactly what `E = YE/2 − 18 − 5` already assumed — so the L2
   hoops, the L2 outside verts and the A2/B2 bars are all doubled
   (gold 22 notched hoops vs the old 24 from a single strip).
5. **Outside verts exist in BOTH directions.** The old template borrowed the
   standard-G2 grate-driven rule, which only produced the L1 family. They are
   also delivered *straight* (one printed length = `CEIL(2.5 × leg)`) and
   field-bent, not pre-bent L's.
6. **B-bar counts are ROUND(dim/6), not CEIL.** Printed "@12oc". CEIL fits
   every T=11 sheet but breaks on all six T=12 sheets; ROUND fits all 31.
7. **Pipe-opening bars wired in** (`rule_g2exp_pipe_bars`, mirroring the
   standard-G2 rule but spanning the expanded `yb`), with `num_pipes` /
   `pipe_wall` inputs. Default is 0 to match the standard G2; every gold
   sheet uses 2 in the Y direction.
8. `num_structures` now multiplies **every** family in this template
   (previously verticals and A/B bars ignored it).

Locked by `TestG2ExpandedGoldCorpus` (all 31 sheets × 6 assertions) and
`TestG2ExpandedEndToEnd` in `vistadetail/tests/test_engine.py`.

### The three anomalous sheets (Dane's own contradictions — NOT fitted)

1. **`t11.h.8.1` (H = 8'-1")** prints **50** horizontals per direction; every
   other sheet follows `2 × (FLOOR(H/4) + 2)`, which gives 52 here. The next
   sheet up (H = 8'-6") prints 54 = the formula. Treated as a slip.
2. **`t11.h.9` (H = 9'-0") and `t11.h.9.6` (H = 9'-6")** print the vertical
   split as **43 / 12** instead of 39 / 16. The **total (55) is identical** —
   it is a redistribution between the two families, not a different count.
   Both neighbours (8'-6" and 10'-0") print 39 / 16.
3. **`t11.h.14.6`** prints the **T = 12 dimension values under a T = 11
   header**: every length row (horizontals 6'-0"/4'-6", A/B 6'-1½"/4'-7½",
   pipe bars 6'-0") is the T=12 figure, while the two bottom-mat rows still
   print the T=11 values (5'-10"/4'-4"). Quantities are all T=11-correct.

The gold-corpus test skips exactly these assertions, with the reason printed.
**Ask Dane** whether any of the three is intentional; if the 9'-0"/9'-6"
redistribution is real there is a rule we have not found (nothing else in the
corpus changes at those heights).

### Still open on the expanded G2

1. **Main-box Y vs expanded Y.** Every sheet in the corpus is a single box
   (`y_dim_ft == y_expanded_ft`), so the corpus cannot say which Y governs
   when they differ. As built: the mat, hoops, verticals, horizontals,
   right angles and pipe bars use the **expanded** Y; the A1/B1 span still
   uses the **main-box** Y (`y_ext − 4½"`). Need a two-Y sheet from Dane to
   settle it — or confirmation that the expanded G2 is always one box, in
   which case `y_dim_ft` should be dropped from the template.
2. **Grate Type 18 / other interiors.** The whole corpus is Type 24 with a
   3'-0" × 4'-6" interior. The grate deduction only enters through `L1` and
   the fixed 18" half-width in `E`; a Type 18 expanded sheet would confirm
   that `E` uses grate/2 rather than a constant 18".
3. **`CEIL(2.5 × leg)` on the outside verts** is exact on all 31 sheets, but
   2.5 is a stock-length rule of thumb (deck leg + 1.5 × leg). Worth one
   sentence from Dane on where the 1.5 comes from.
4. **3D / DXF placement has no pipe-opening bars** for either G2 template
   (`web/rebar3d.py` buckets mat / horizontals / verticals / A-B / right
   angle / hoops only), so a run with `num_pipes > 0` places fewer bars than
   the barlist carries. Barlist output is unaffected. Owner: Waldo.

## 2026-07-26: standard G2 + G1 gold corpus encoded

Fixture: `vistadetail/tests/data/g2_gold/standard_g2_g1_sheets.json` (21
sheets — ds400 ex2–ex10, the 8-sheet grate-18 H sweep, and 4 G1 example
sheets carrying 3 sub-examples each). Locked by `TestG2StandardGoldDs400`,
`TestG2StandardGoldGrate18` and `TestG1GoldExamples`.

### Settled

- **G1 bar length = interior + 2T − 6** (see the GT review doc, item 4). The
  T=8" sub-examples are the discriminator; the engine had `interior + T` and
  under-lengthed every G1/G3/G5 bar by 2" at T=8". Fixed in
  `g_type_inlet_rules._std_geometry`.
- **Every dimension on all 8 grate-18 sheets reproduces exactly**, including
  the pipe-opening families added on 7-25 (4 #6 top/bottom + 8 #6 diagonals)
  and the H+15 / H+5 vertical legs.
- **ds400 dimensions reproduce on all 9 sheets** except the three internal
  contradictions listed below.
- **G1 vertical length = H + 3" with a 1'-0" foot** on all 12 sub-examples.

### Sheet-level contradictions (skipped with a reason, never fitted)

- `ds400.ex3` — bent L1 prints 10'-0" where 2.5 × L1 (which fits the other 8)
  gives 10'-10".
- `ds400.ex5` — one top-2ft horizontal prints 4'-6" where its matching @5oc
  row prints 4'-0".
- `ds400.ex6` — header says H=7'-0" but every H-driven row on the sheet is a
  6'-0" value (verticals 7'-3"/6'-5", horizontals 24). Reads as an ex1 copy
  with X edited and the height left behind.
- `ds400.ex7` — A and B counts each +1 above the rule fitting the series.
- `ds400.ex2` vs the already-locked `ex1` — identical mat geometry (X=60",
  T=9"), but ex1 prints 15 mat bars and ex2 prints 14.

### Counts left unpinned (two Dane sources disagree)

1. **V1 / V2 vertical counts.** Lengths are exact everywhere; counts are not.
   The grate-18 sweep prints a flat 20/20 on all 8 sheets regardless of H
   (engine: 23/18), while the ds400 series varies. A perimeter-driven,
   H-independent count matches the grate-18 shape — worth confirming.
2. **Below-2ft horizontal count.** ds400 matches the engine on 8 of 9 sheets,
   but the grate-18 sweep is a consistent −4 (one course fewer per wall) on
   all 8. The two families disagree with each other, not just with us.
3. **G1 bottom mat.** The example sheets print **#3 @6oc** (8 / 6 bars); the
   7-16 barlist that the template is built on says **#4 @9oc** (5 / 4). Size,
   spacing and count all differ. Engine keeps the 7-16 barlist.
4. **G1 below-top horizontal count.** Example sheets fit
   `floor((H−24)/6) + 1` per wall; the 7-16 barlist needs `+ 2` at H=6'-6".
5. **G1 vertical count.** Example sheets print a flat 28 at every H and both
   T values; the 7-16 barlist says 26 at H=6'-6", T=6". Engine gives 27.

Items 3–5 are the same question in three places: **are the example sheets or
the 7-16 hand barlists the house standard for G1?** One answer settles all
three.
