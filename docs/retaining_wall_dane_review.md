# Retaining Wall Type 1 (B3-1A/B/C) — Items Pending Dane Review

Built from Dane's 2026-06-28 email + the actual 2025 Standard Plan PDFs
(B3-1A/B/C, 7-1-25 sheets, supplied by Waldo). All three tables were verified
cell-by-cell against the PDFs (deterministic text extraction + independent
vision re-read); 20 stored cells were corrected (4 in A, 16 in B including a
one-column shift of the whole B h2 row). **Open items below are review-flagged
in the rules or tracked here — NOT surfaced as runtime warnings** (same
convention as the L-headwall doc).

Files:
- Rules: `vistadetail/engine/rules/wingwall_rules.py` (A/B/C stem = RW Type 1),
  `vistadetail/engine/rules/caltrans_ret_wall_rules.py`
- Tables: `vistadetail/engine/wingwall_tables.py` (B3_1A/B/C + verification log)
- Bend dims: `vistadetail/engine/bend_types.py` (Type 13 = B/C/K/O/R)

---

## RESOLVED / UPDATED by Leslie's B3-1A drawings (2026-07-07, via DesignCAD)

Leslie Wargo sent dimensioned Type 13 c-bar details for B3-1A (Case 1) at
H = 4', 6', 12' (8'/10' iso-only, no dims). Applied 2026-07-11
(`wingwall_rules.py`), verified in `test_wv2_cbar_b3_1a_plan_gold`:

- **Type 13 K** (was open item 1) — RESOLVED: K is measured over the STEM RISE
  only, NOT the full sloped leg (the footing embed is plumb). Plan K = 2"@4',
  3"@6', 6¼"@12'; our old "batter x full leg" ran ~1" high. Now `round(batter x
  rise)`: 2"/3"/6" (12' within ¼").
- **Type 13 B** (Dane's actual question to Leslie) — sloped leg B = rise +
  (F − 4.5"), was −3". Now exact at H=4' (4'-11½") and H=6' (6'-11½").
- **C** stays 1'-3" (matches the plan at every height — unchanged).

### STILL OPEN on the c-bar (get from Dane, ~tomorrow)

- **B at H=8' and H=10'** — iso-only in Leslie's set. We project 8'-11½" /
  10'-11½" from the corrected formula; confirm against the plan.
- **H>=12' cutoff** — the plan's 12' c-bar is B=12'-3¾", ~11" SHORTER than our
  full-height value (13'-1½"). The plan clearly shortens/splices the c-bar at
  that height; our B3-1A table has no h1/h2 until higher, so we run it full
  height. Need: at what H does the c-bar first stop below top-of-wall, and the
  splice-bar dims above it.
- **Cases 2/3 (B3-1B/C)** — the B/K formula fix is shared across cases but only
  Case 1 is plan-verified. Get the same c-bar dims for B3-1B/C.

## QUESTIONS FOR DANE (send list)

1. ~~**Type 13 K dimension**~~ — RESOLVED above (stem-rise, not full leg).
2. **T9 support pins** — confirm #5 at ALL heights (we previously assumed #4
   up to 24'), rows at 12" across the footing starting adjacent to the stem,
   spaced 2 x "S" along the wall, B = F - 6", A = G = 5".
3. **Case 1 supports** — you said Case 1 takes stirrups instead of T9 pins.
   The B3-1A sheet shows none. What size/dims/layout do you want emitted?
4. **B3-1B H=20' oddity** — the sheet tabulates h2 = 20'-3" on a 20'-0" wall.
   We cap the c bar at top of wall and keep a lap-length b bar (34" of #6).
   Or should the b tier be dropped entirely at this height?
5. **c-bar foot on taller walls** — you gave C = 1'-3" at R=9". B3-1B also
   says: extend foot to end of toe for H=4'-8' (Note 6), stop 1'-0" past the
   front face for H=10'-18', 3'-0" for H>=20'. Do taller walls get a longer
   foot, or is 1'-3" the fabrication dim everywhere?
6. **Splice laps** — b/a tiers use 35/45 dia of the spliced bar (Case 1
   switches at 18'/20', Cases 2/3 at 14'/16' per the sheets). Confirm the lap
   sits below h2/h3 (bar runs lap + body above the lap point).
7. **Bundles** — bundle c bars (A: 34'-36', B: 26'-36', C: 32'-36' per the
   elevations) and bundle d bars (Note 4: A 22'-36', B >=26', C 36'): should
   the barlist DOUBLE those quantities, or keep one line with a "(2) bundle"
   note? (Currently: note only, no doubling.)
8. **Footing mats** (RW template, per the 2025 sections) — bottom mat full
   width sized by H band @ 12" (A: #5<=24'/#6 26'-30'/#7>=32'; B: #5<=10'/
   #6 12'-20'/#7>=22'; C: #5<=22'/#6>=24') with 18" toe hook; toe top = same
   band, C - 3 + 18; heel top = your D bar, d @ S, B - 3 + 18. Match your
   detailing?
9. **Footing longitudinal** — #4/#5 @ "S" in both mats (sizes per the per-case
   callouts) + #5 Tot 4 at the stem; count = (W - 6")/S + 1 per mat. Confirm
   the count basis.
10. **e-bars** — 2025 Note 5 wants them at ALL heights (hooked into the
    footing and trimmed for H<=16'). We assume expansion joints at 30' oc for
    the zone count; confirm the joint spacing source (B0-3) and the trim rule.
11. **Front-face verticals** — Case 1: #5 @ 12" for H<=18', match Zone 2 s
    bars for H>=20'. The B/C sheets just say "MATCH ZONE 2 s BARS": does that
    hold at all heights for Cases 2/3? Anchorage: we carry H + F + 7" like the
    wingwall front bars.
12. **Load case vs wingwall letter** — confirm the A/B/C flare letter and the
    design load case (1/2/3) are independent (the app now asks for the case
    directly; a Type B wall no longer auto-selects Case 2).
13. **Shear key** — depths banded per case (8" / 1'-0" / 1'-3" per the 2025
    sections, key at W/3). Any key steel besides the d-size U-bars @ S?
14. **Stem haunch (2025 B3-1A)** — does the haunch (or the Notes 6/7
    no-haunch alternatives) change any bar geometry for Case 1, or is it
    concrete-only for barlist purposes?

---

## RESOLVED (2026-07-03, this rework)

- **Type 13 c-bar dims** (Dane): C = 1'-3" foot at R = 9"; K = batter offset,
  not a fixed 1'-0". K = round(batter x sloped leg) gives 5" at H=8' (Dane's
  number). Gold length O = H + F + 7 unchanged.
- **Short-c tier** (Dane): WV2S/CW1S from table h1 (Case 2/3 from H=10',
  Case 1 from H=16').
- **Splice tiers** (Dane): b bars lap c at h2 and run to h3/top; a bars lap at
  h3 and run to top. Laps per case: Case 1 = 35db <=18' / 45db >=20';
  Cases 2/3 = 35db <=14' / 45db >=16' (2025 sheets differ per case).
- **T9 support pins** (Dane): Cases 2/3 footing supports are #5 Type T9,
  A = G = 5", B = F - 6", rows per table x @2S along wall. Replaced the old
  U-stirrup modeling in both templates.
- **D mark** (Dane): heel top-mat transverse (size d @ S) now carries mark "D"
  in both templates; Note 4 bundle ranges noted (A: H>=22', B: H>=26', C: 36').
- **h2 > H clamp**: B3-1B H=20' tabulates h2 above the wall; c bar clamps to
  top of wall, b splice floors at its lap.
- **Footing mats 2025 model** (RW template only; wingwall keeps Dane's gold
  WF formulas): bottom mat H-band @12" full width + toe hook (CW4); toe top
  H-band @12", C-3+18 (CW4T); heel top D = d @ S, B-3+18; longitudinal
  #4/#5 @ "S" both mats (CW6L) + #5 Tot 4 (CW6).
- **e-bars at all heights** (2025 Note 5): straight 18'-0" for H>=18';
  hooked into the footing and trimmed for H<=16'; zones = joints (assumed
  30' oc) + begin/end wall, 10 bars @10" per 8'-0" zone.
- **Key depths per case bands** (2025 sections): A 8"/12", B 12"/15",
  C 8"/12"/15"; key at W/3.
- **Front-face verticals** (CW1F): Case 1 #5@12 (H<=18') else match Zone 2
  s bars; Cases 2/3 match Zone 2 (flagged, band unconfirmed).

## Notes on open modeling choices

- **Caltrans CW6S mark granularity**: toe + heel pins share one line; the
  wingwall keeps WSS1/WSS2 separate. Split when Dane reviews caltrans output.
- **CW7 dowel lap** is now case-aware (Cases 2/3 lengthen at H=16'/18' vs the
  old 18' threshold) — consistent extension of the per-case lap rule.
- **Stem haunch** not modeled (question 14); log note only.
- Wingwall A/B/C footing keeps Dane's gold-verified WF1/WF2/WF3 formulas; the
  plan-literal 2025 mat model lives in the caltrans RW template. Reconcile
  after Dane answers question 8.

---

## Status (2026-07-03)
- 494 engine tests passing (473 pre-rework baseline + 21 added).
- Full numeric sweep: 3 cases x 17 heights x both templates (shear key on) —
  no exceptions, no zero/negative/absurd lengths, all Type 13 / T9 legs
  populated.
- UI: L13 and T9 shapes render via web/shapes.py (no frontend work needed).
