# L Headwall (D89A/D89B) — Items Pending Dane Review

Built against the SM3273 headwall submittal (Caltrans 05-1H6104). The recipe and
lengths track the gold; the items below are the open questions / best-effort
assumptions. **These are intentionally NOT shown as runtime warnings or review
flags in the app** — they live here so the output stays clean. When Dane
confirms any of them, make the noted change.

> **SM3273 is NOT a clean quantity reference.** The detailer (Atlas/LLW) is
> reported to have over-quantified for billing, and it passed review. Anchor
> quantities to the Caltrans D89A/D89B standard plan, NOT to his barlist. His
> numbers aren't uniformly high (DS31 EF-HORIZ is *lower* than ours; he omits
> mat standees), so treat each line on its merits. The pipe-opening package
> (Note 4 addl verts/horiz, diags) is the prime padding zone — compute it to a
> literal Note-4 reading, do not calibrate to his 32/32 or 8×27'.

Files:
- Rules: `vistadetail/engine/rules/l_headwall_rules.py`
- D89 tables: `vistadetail/engine/rules/headwall_rules.py` (`_D89A_ROWS`, `_D89B_ROWS`, `_D89A_COUNT_TABLE`)

---

## RESOLVED (2026-06, from SM3273 DS31 review)

- **Pipe-case wall vert counts → plan spacing.** `rule_lhw_vw_bars` and
  `rule_lhw_cb_bars` no longer pull pipe-case qty from `_D89A_COUNT_TABLE`
  (D89A-only, doesn't scale with L → under-counted DS31's 31' D89B wall ~2-4x).
  Both now use plan spacing (FF @12", BF @ c_spc) in every case; the opening
  interruption is carried by the separate Note-4 addl verts. FF 21→41 (gold 40),
  BF 26→57 (gold 55). Confirmed by tests `TestLHeadwallPipeCaseSpacing`.
- **Width cap 30'→40'** on `wall_width_ft`/`l2_ft` (DS31 is a 31' wall).
- **TOW corner bar (CN2) #4→#5** — it turns the 3#5 AT TOW steel, so it matches.

---

## 1. BF vertical ("c") bar size — we follow the plan, not the detailer
- **Current:** size comes from the D89B table (e.g. `#5@12` at the relevant H).
- **Gold:** the SM3273 detailer used `#4@12` on several structures (e.g. DS9 36").
- **Decision (user):** follow the standard plan. Do **not** downsize to `#4`.
- **If Dane says** the project intent is the lighter bar → that's a project-specific
  override, not a standard-plan change. Leave `_D89B_ROWS` alone.

## 2. Pipe-opening package counts (Note 4) — large pipe
- **Rule:** D89 Note 4 — "additional reinforcement = half the interrupted main
  reinforcement, each side of the opening," bundled two-to-a-bar.
- **Current:** `ADDL VERTS BNDL BF/FF` = `max(2, ceil(ceil(D/12)/2))` per side × 2 sides × n pipes.
  Matches gold for 18"–48" (2 bundled each side).
- **Open:** the 54" gold shows `(2 X 12)` (i.e. bars @12" over the bundle zone, more
  than 2/side). Confirm the count scaling for D ≥ 54".
- **DS31 (3×48"):** gold shows 32 BF / 32 FF addl verts. A literal Note-4 reading
  is ~18 (⌈48/9⌉≈6 interrupted → 3/side × 2 × 3 barrels). His 32 is ~1.8× that —
  **likely padding; do NOT scale to it.** Keep the current 2/side (it matches the
  honest single-pipe gold sections). If anything, move toward the literal Note-4
  number, not his.
- **Where:** `rule_lhw_addl_verts`, `_addl_per_side()`.

## 3. ADDL HORIZ BNDL T&B count
- **Current:** `qty = 8 per pipe`, length = `D + 5'-0"` (2'-6" dev each side).
  Length verified exact: 18"→6'-6", 36"→8'-0", 48"→9'-0", 54"→9'-6".
- **Open:** the qty (8/pipe) is from gold DS18; confirm it holds / scales for larger pipe.
- **DS31 (3×48"):** gold is 8 bars @ **27'-0"** — the bar spans the whole barrel
  group, not one opening (×8/pipe=24 would be wrong here). The grouped-barrel
  length rule is real geometry; the *count* (8 total, not 24) looks lean, not
  padded. Multi-barrel length/qty deferred to Dane.
- **Where:** `rule_lhw_addl_horiz`.

## 4. DIAGS — quantity, length, and shape
- **Current:** `qty = 8 per pipe`; length ≈ `D×√2 + 22"` (18"→4'-0", 36"→6'-0" ✓);
  modeled as a **simple 90° L-bar**.
- **Open:** the gold diagonal (e.g. mk433) is a **fuller bent bar** (B/C/K/H legs),
  not a plain L. If Dane wants the exact shape, rebuild `DG` with the mk433-style
  geometry from the bend schedule (page 9 of SM3273).
- **Where:** `rule_lhw_diags`.

## 5. EF-HORIZ (LW) course count → drives CORNERS (CN1) qty  [NOT YET fixed]
- **Current:** `LW` (EF-HORIZ) and `CN1` (one corner bar per EF-HORIZ course)
  still take qty from `_D89A_COUNT_TABLE` (`wall_horz`), nearest-neighbor. For
  DS31 (48", D89B) this gives 22.
- **Deliberately left on the table** (unlike VW/CB): the table's *confirmed*
  no-pipe entries are right, and we do NOT have a confirmed wall-horizontal
  spacing for D89B. DS31's gold is 14, but that's the detailer's (leaner) number
  — do not bake it in. The plan-based form is `2 × (courses up H at the wall-
  horiz spacing)`; needs the D89B horiz spacing to implement cleanly.
- **Corner lengths are exact** (CN1 2'-3" legs = 4'-6"; CN2 3'-0" legs = 6'-0").
- **Where:** `rule_lhw_lw_bars`, `rule_lhw_corners`, `_D89A_COUNT_TABLE`.

## 5b. FTG LONGL (LI) — shape and qty basis  [NOT YET fixed]
- **Current:** one bent L-bar, legs L1-3 / L2-3; qty = `(H+12)//6+1` (pipe) or
  count table (no-pipe). The H-based qty is a proxy — footing longitudinal count
  should be footing-width driven.
- **Gold (DS31):** two *straight* bars (one per leg, length = leg + ~6" lap),
  qty 11/leg. Both shape and qty basis differ from ours.
- **Deferred:** the qty needs the plan's footing-longitudinal spacing (not
  DS31's number); the shape (2 straight vs 1 bent L) is a convention call for
  Dane. Touching it also rewrites ~8 locked LI tests.
- **2026-07-25, second data point:** SM3274 (Rancho Sisquoc Bridge, same LLW
  detailer) also runs its wingwall FTG LONGL as *straight* bars, one length per
  leg — consistent with DS31. Straight footing longitudinals look like LLW's
  standing convention, strengthening the "2 straight" answer, but it stays a
  convention call for Dane. Source: `~/VistaSteel/BoxJobs/SM3274 Rancho
  Sisquoc Bridge/` (XML release + SM3274-1.pdf).
- **Where:** `rule_lhw_long_invert`.

## 6. Multi-barrel saddle bar (mk 6B56) — not auto-generated
- **Current:** for 3+ barrels, the `6B56` saddle bar draping over the pipe row is
  **not generated** (geometry depends on pipe count/spacing/skew; only one skewed
  example exists — DS31). No warning is emitted.
- **If Dane provides** the saddle geometry rule → add a `rule_lhw_saddle` using the
  mk 6B56 dims from the bend schedule (H 3'-8½", O 12'-11", J 3'-8½", C 5'-11",
  B 5'-3", D 5'-3", R 3'-4¾", K 0'-11¾").

## 7. L-plan orientation
- **Current:** no warning. The detailer's own note on DS31 was "PLEASE CONFIRM
  ORIENTATION" — handedness of the L is project-specific.
- **If needed:** expose an orientation input rather than a warning.

---

## Status (as of 2026-06)
- Phases 1–3 complete; **466 engine tests passing** (added `TestLHeadwallPipeCaseSpacing`).
- Pipe-case wall vert counts now plan-spacing-driven (RESOLVED above); width cap
  and #5 TOW corner fixed.
- Still open / by design: EF-HORIZ + CN1 count-table fallback (#5), FTG-LONGL
  shape & qty basis (#5b), pipe-opening package scaling for multi-barrel/large
  pipe (#2/#3 — anchor to Note 4, not the padded gold), diag shapes (#4), 6B56
  saddle for skew/multi-barrel (#6), orientation (#7).
- Reminder: SM3273 quantities are suspect (see caveat box at top) — anchor to the
  D89 standard plan.
