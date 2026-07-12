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

## RESOLVED BY THE REDRAFT (no longer open)

- V1 inside verts are L-bars with a 10" foot and H + 6" vertical (previously
  a short 2'-6" + 12" L tied to vert_height).
- V2 grate verts are STRAIGHT at H + 6" (previously L with a 12" tail).
- A/B bars are single rows spanning X_ext − 4.5" (previously split into
  gut-zone + notch-zone rows at a shorter span).
- T14 notched-hoop dims 0-9 / 0-11 and the notch E formula were already
  correct (E = Y_exp/2 − 18" − 5", C = E − 2").

Convention: these are tracked here, NOT as runtime warnings in the app.
