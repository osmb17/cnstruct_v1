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

- **G2, G4, G6** barlists — Dane sent only G1/G3/G5. G2/G4 are the expanded /
  variable-length (tandem-grate) types on D72B and remain on their existing
  model; G6 (same-slope gutter) likewise. Update when Dane provides them.
