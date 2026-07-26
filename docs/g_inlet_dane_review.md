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
6. **G5 splice-dowel bend type**: Dane's sketch shows a circled bend-type
   symbol that did not scan legibly; modeled as a 4-leg offset (shape "S",
   A2'-6 B0'-6 C0'-1½ D0'-6) with the bend-type number left blank. Confirm
   the Caltrans bend-type number.

## Not yet received

- **G4, G6** barlists — G6 (same-slope gutter) remains on its existing model.
  Update when Dane provides them.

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
