# G2 Expanded Inlet Top — Dane 7-9-26 Redraft Calibration

Built from Dane's 2026-07-09 email (job 1679817, "Ds 13 A ex-g2 top"): the
generated barlist for the expanded G2 top was wrong in several dimensions and
quantities. His scanned markup + hand redraft were reproduced exactly — the
engine now matches all 10 rows at his worked example:

**X = Y = Y_exp = 5'-8", T = 10", H = 4'-0", grate Type 24, 1 structure**
(gut = 2'-5", notch E = 0'-11"). Pinned end-to-end by
`TestG2ExpTopDaneRedraftGold` in `vistadetail/tests/test_engine.py`.

All corrections are gated behind `is_exp_top` (set in
`rule_g2exptop_geometry`), so the box-culvert/G2-box templates keep their
Excel-matched gold behavior.

Files:
- Rules: `vistadetail/engine/rules/inlet_wall_rules.py`
  (`rule_g2_horizontals`, `rule_g2exptop_verticals`, `rule_g2exp_ab_bars`,
  `rule_g2exp_hoops`, `rule_g2exptop_right_angle`)
- Template: `vistadetail/engine/templates/g2_expanded_inlet_top.py`

---

## CALIBRATED CONSTANTS — verify at the next size Dane details

Every formula below reproduces the redraft, but the fencepost constants were
calibrated to this ONE example. A second worked size (different X, Y_exp, or
H) would confirm or correct them. The affected rows carry `review_flagged`
in the rules.

1. **Inside verticals (V1)** — qty = (CEIL(X_ext/5) + CEIL(Y_exp_ext/5)) x 2.
   Gives 56 (4 x 14). No +1 fencepost per run; confirm on a size where
   CEIL changes.
2. **Grate verticals (V2)** — qty = CEIL(Y_ext/5) + 1 = 15. The +1 is
   calibrated; could be CEIL((Y+something)/5) instead.
3. **A bars** — qty = CEIL(gut/5) + CEIL(notch E/5) = 6 + 3 = 9. Both terms
   have no +1; span = X_ext − 4.5" with 8" tails.
4. **B bars pair A** — qty_B = qty_A (9), #4, same span/tails. Confirm B
   always pairs A one-for-one rather than following its own 6" oc spacing.
5. **Right-angle L1 (deck/gut)** — qty = CEIL((Y_exp_ext + 7)/6) + 2 = 15;
   vert leg = CEIL(gut x 1.5) = 3'-8". Both the +7/+2 and the 1.5 factor are
   calibrated.
6. **Right-angle L2 (notch)** — qty = (CEIL((X_ext + 7)/6) + 2) x 2 = 30;
   legs E and E + 6".
7. **Regular hoops (HP1)** — qty = CEIL(Y_exp_ext/5) + 1 = 15 for the exp
   top (box variant has no +1).
8. **Notched hoops (HP2)** — qty = (CEIL(X_ext/5) + 1) x 2 = 30.
9. **Below-grate horizontals** — levels = CEIL((H x 12 − 24)/5) + 1, x 2
   walls per direction (24 total merged). Box variant keeps the Excel
   CEIL((H x 12 − 14)/5) x 2.

## 2026-08-15: D72C Table 2 contradicts the redraft on the B bars

From the crop set Waldo sent (`~/VistaSteel/crops of caltrans/
caltransstandardplans2025g2.pdf`, page 3 = D72C). Read off the vector PDF.

**TABLE 2 - TOP SLAB REINFORCEMENT**

| | W/ CURB | W/O CURB |
|---|---|---|
| "A" BARS | #4 @ 5 (2 BARS Min) | #5 @ 5 (3 BARS Min) |
| "B" BARS | #4 @ 10 (2 BARS Min) | **#4 @ 12 (2 BARS Min)** |
| HOOPS ("A" & "B") | #4 @ 5 | #5 @ 5 |

Hook leg on the A/B bars is 16 bar diameters; the sheet also says to rotate the
A and B bars so the hooked ends keep 2" clear.

- **Confirms** our A-bar spacing (@5), our hoop spacing (@5), the B-bar size
  (#4), and both minimums (3 A / 2 B) — the W/O CURB column is the G2 column,
  and it matches Dane's A&B training sheet exactly.
- **Refutes item 4 above** (`qty_B = qty_A`). The plan runs B at @12, half the
  A spacing's density. The 31-sheet gold sweep independently said the same
  ("B bars run @12oc, not @6oc"). Only the 7-9-26 redraft pairs them.
  Two sources against one; see `QUESTIONS_FOR_DANE.md`. **Not changed in the
  engine** — the redraft is a Dane source and this is his call.
- **Head start on G4**: the W/ CURB column is G4's top slab steel, and D72C
  Note 3 says G4 is G2 plus a curb and sloped grate.

## RESOLVED BY THE REDRAFT (no longer open)

- V1 inside verts are L-bars with a 10" foot and H + 6" vertical (previously
  a short 2'-6" + 12" L tied to vert_height).
- V2 grate verts are STRAIGHT at H + 6" (previously L with a 12" tail).
- A/B bars are single rows spanning X_ext − 4.5" (previously split into
  gut-zone + notch-zone rows at a shorter span).
- T14 notched-hoop dims 0-9 / 0-11 and the notch E formula were already
  correct (E = Y_exp/2 − 18" − 5", C = E − 2").

Convention: these are tracked here, NOT as runtime warnings in the app.

---

# Ds 8 J correction (Dane, 2026-09-25) — supersedes parts of the redraft

Source: Dane's "Ds 8 J — ex.G2 inlet with 24in grate" shop drawing + his
marked-up barlist. X = 5'-8", Y = 6'-1", T = 10", H = 1'-10", Type 24.
Pinned by `TestG2ExpTopDs8JGold` in `vistadetail/tests/test_engine.py`.

**Y Expanded removed from the Top** (Waldo): not an input any more; the
geometry uses Y. Dane's sheet was marked up on a run left at the old 8'-0"
default, which is why his A1/B1 (11), RA1 (20) and regular-hoop (21) counts
don't match the box. At Y = 6'-1" the engine gives **9 / 16 / 16**.
**Open: confirm those three counts with Dane.**

**Total Height** (bottom of box to top of grade), optional input. It picks
the wall-reinforcement row of Caltrans **D72G Table C** (G2) and is
dimensioned on the drawings (plan note, C-C height slot, iso with the
existing box ghosted). Blank = H is used, with a reasoning-log warning.

| Box height | Table C (G2) | Engine |
|---|---|---|
| <= 8'-0" | T=9", horiz #5 @ 5, vert #5 @ 5 | verts = 7-9-26 redraft (Ds 13 A): #5 @ 5; inside leg H + 1'-0" (2026-11-20), grate verts H + 6" |
| 8'-0" < H <= 20'-0" | T=11", horiz #6 @ 4, vert #6 @ 4.5 | verts = Ds 8 J: #6 @ 4.5, H + 1'-0"; horizontals unchanged (#6 @ 4 top 2 ft, #5 @ 5 below) |

Only the vertical row follows Table C. A 5'-8" sq / T 9" / H 5'-11" top with
a box over 8'-0" was verified correct on 2026-09-25 with #5 @ 5 horizontals
below the top 2 ft (pinned by `TestG2ExpTopVerified5x8`), so the Table C
#6 @ 4 horizontal row is not applied to the Top.

This reconciles the two Dane jobs: Ds 13 A's #5 @ 5 verts and Ds 8 J's
#6 @ 4.5 are the two Table C rows. Ds 8 J's box height is not on his sheet;
the gold test assumes 10'-0". T below the table's value logs a warning
(Ds 8 J has T = 10" in the 11" row). **Open: confirm Ds 8 J's box height,
and that the H + 6" / H + 1'-0" body goes with the row.**

Rule changes (all behind `is_exp_top`):

| Row | Was (7-9-26) | Now (Ds 8 J) | Status |
|---|---|---|---|
| V1 inside verts (box > 8') | #5 @5, 10" + H+6 | #6 @4.5, 10" + H+12 | calibrated, flagged |
| V2 grate verts (box > 8') | #5 @5 Str H+6, CEIL(Y/5)+1 | #6 @4.5 Str H+12, CEIL(X/4.5) | calibrated, flagged |
| V1 qty (box > 8') | (CEIL(X/5)+CEIL(Yexp/5))x2 | perimeter @4.5 minus V2 | Ds 8 J: 66 = 50 + 16 |
| RA1 vert | CEIL(gut x 1.5) | H - 2" | matches plain Top rule |
| RA2 legs | E, E + 6" | T, H - 2" | T calibrated, flagged |
| T14 notch | C = E - 2", E exact | C = T, E floored to inch | calibrated, flagged |
| A2/B2 (new) | none | #5 CEIL(gut/5), #4 CEIL(gut/6), Y - 4.5" + 8" tails | flagged |

Ds 8 J vertical length: Dane's barlist says 2'-10" (H + 1'-0"); his shop
drawing callout says 505 = 10in x 2ft-8in. Waldo picked H + 1'-0" for both.

Ds 13 A (7-9-26), box <= 8', still reproduces the redraft for the
horizontals, A1/B1 9 & 9, RA quantities and hoops, and for the size, count
and foot of the verticals.

**Inside vertical leg, 2026-11-20.** Dane's email on a short top (H = 1'-6",
box <= 8'): "the inside verts are wrong for the expanded g2, it should be a
2ft 6in tail if height is 1ft 6in". The sheet he was correcting printed
0'-10" foot + 2'-0" (H + 6"). The owner chose **H + 1'-0"** for the inside
leg in the <= 8' row, the same body the > 8' row already uses (Ds 8 J 2'-10"
at H = 1'-10", and the 2026-09-25 verified 5'-8" top). **This departs from
Ds 13 A, which drew 4'-6" at H = 4'-0" (H + 6").** The three H + 1'-0" sheets
and that one H + 6" sheet do not agree on one rule, so the row keeps a review
flag naming the date. Open with Dane: whether "tail" meant the vertical leg
(read here) or the foot, whether 2'-6" is a minimum, and whether the grate
verts (straight, still H + 6") should follow.

Views: the Top now carries the same pages as G2 Expanded Inlet (Standard
Plan, C-C, H-H, G-G, F-F) with bar zones routed the same way; see
`web/bar_zones.py` and `web/view_policy.py`.

---

# G2 Inlet Top (plain) — Vista shop correction 2026-08-16

Waldo's field notes: the plain G2 Inlet Top verticals were coming out wrong.
Applied in `rule_g2top_verticals` / `rule_g2top_right_angle`:

1. **Grate-side verticals (was mk 503)** — now STRAIGHT at H + 1'-0"
   (was an L with a 12" slab tail and B = H − T − 4").
2. **Inside verticals (mk 502)** — tail is always 0'-10" (was 12"), body now
   H + 1'-0" (was H − 4"). Body length is Waldo's call 8-16: match the grate
   side, the same way Dane's 7-9-26 expanded-top redraft ran both bodies equal.
3. **Outside right angle (mk 505)** — down-leg = H − 2" (was gut × 1.5, which
   stopped well short of the cage). Waldo said "whatever makes sense with the
   hoops"; H − 2" runs the outside face the full extension with 2" clear at the
   bottom. **Row is review-flagged** — confirm the intended lap with Dane, and
   whether he wants H − 2" or a hoop-referenced dimension.

Worked example X=5'-8", Y=5'-0", T=9", H=7'-0", Type 24, 1 structure:
inside verts 28 @ 0'-10" + 8'-0" (stock 8'-8 1/2"), grate verts 22 straight
8'-0", right angle 12 @ 2'-6" + 6'-10". Pinned by
`TestG2InletTopVerticalsAndRA` in `vistadetail/tests/test_engine.py`.

**Open:** the expanded top (`rule_g2exptop_verticals`) still runs both bodies at
H + 6" per Dane's redraft, not H + 1'-0". If this correction applies there too,
that redraft calibration needs revisiting — NOT changed.
