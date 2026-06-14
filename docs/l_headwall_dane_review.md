# L Headwall (D89A/D89B) — Items Pending Dane Review

Built against the SM3273 headwall submittal (Caltrans 05-1H6104). The recipe,
counts, and lengths match the gold barlist; the items below are the open
questions / best-effort assumptions. **These are intentionally NOT shown as
runtime warnings or review flags in the app** — they live here so the output
stays clean. When Dane confirms any of them, make the noted change.

Files:
- Rules: `vistadetail/engine/rules/l_headwall_rules.py`
- D89 tables: `vistadetail/engine/rules/headwall_rules.py` (`_D89A_ROWS`, `_D89B_ROWS`, `_D89A_COUNT_TABLE`)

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
- **Where:** `rule_lhw_addl_verts`, `_addl_per_side()`.

## 3. ADDL HORIZ BNDL T&B count
- **Current:** `qty = 8 per pipe`, length = `D + 5'-0"` (2'-6" dev each side).
  Length verified exact: 18"→6'-6", 36"→8'-0", 48"→9'-0", 54"→9'-6".
- **Open:** the qty (8/pipe) is from gold DS18; confirm it holds / scales for larger pipe.
- **Where:** `rule_lhw_addl_horiz`.

## 4. DIAGS — quantity, length, and shape
- **Current:** `qty = 8 per pipe`; length ≈ `D×√2 + 22"` (18"→4'-0", 36"→6'-0" ✓);
  modeled as a **simple 90° L-bar**.
- **Open:** the gold diagonal (e.g. mk433) is a **fuller bent bar** (B/C/K/H legs),
  not a plain L. If Dane wants the exact shape, rebuild `DG` with the mk433-style
  geometry from the bend schedule (page 9 of SM3273).
- **Where:** `rule_lhw_diags`.

## 5. EF-HORIZ course count → drives CORNERS (CN1) qty
- **Current:** `CN1` (wall horiz corner bars) qty = EF-HORIZ course count from
  `_D89A_COUNT_TABLE` (`wall_horz`), which is **nearest-neighbor** (only 5 confirmed
  entries). For DS31 (48") this gives 22 vs the gold's 14.
- **Corner lengths are exact** (CN1 2'-3" legs = 4'-6"; CN2 3'-0" legs = 6'-0").
- **Fix when confirmed:** add the real (D, H) entry to `_D89A_COUNT_TABLE`.
- **Where:** `rule_lhw_corners` + `_D89A_COUNT_TABLE`.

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

## Status (as of this writing)
- Phases 1–3 complete; 460 engine tests passing.
- Base recipe, pipe-opening package, and corner bars all match the gold on
  structure, sizes (per plan), counts (except items above), and lengths.
