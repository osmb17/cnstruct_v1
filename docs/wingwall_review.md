# Wingwall (D84 / D85) — Review Notes

Unified template covers Types A–E (`vistadetail/engine/templates/wingwall.py`,
`vistadetail/engine/rules/wingwall_rules.py`). Audited clean across 453
input configurations (no bad lengths/quantities/legs/sizes, no exceptions;
A/B/C identical per load case, sizes monotonic with load, lengths monotonic
with height, Type E steps descend, single/multiple split correct).

The items below are known modeling choices — recorded here (not surfaced as
runtime warnings) so they're on the record like the headwall items.

---

## 1. Type E — LOW vs the 1½:1 slope run (geometry coupling)
- A stepped (Type E) wingwall's length is tied to its height by the slope:
  the wall steps down at 1½:1, so it reaches the toe after ≈ 1.5 × H.
- If `wall_length_ft` (LOW) is entered **longer** than the slope needs
  (e.g. H=6', LOW=16'), the step-cut bars correctly **clamp to the stepped
  envelope** rather than running the full LOW. The bottom k-bar then isn't
  `LOW + box lap`.
- **This is correct behavior**, not a bug: a 16'-long wall at H=6' on a 1½:1
  slope is geometrically inconsistent. For realistic input (LOW ≈ 1.5 × H,
  e.g. H=8'/LOW=12') the bars run the full length and match exactly.
- Where: `_e_env_x` / `_e_steps` in `wingwall_rules.py`.
- Possible future polish: warn (or derive LOW) when LOW ≫ 1.5 × H. Deferred —
  per user preference, not surfaced as a runtime warning.

## 2. Type E step model
- Discrete steps: fewest risers keeping each ≤ 18" (so risers land in the
  plan's 1'-0"–1'-6" range), tread = 1.5 × riser. Bars within a step share a
  cut length. The plan allows the engineer to vary risers, so exact step counts
  on a given job may differ.

## 3. Type D top-zone hoop depth
- Top-zone hoops (`WDO`, around the 2-#5 + #4 Tot 2) assume a 12" depth; the
  parapet detail lives on Standard Plan D82 (D85 Note 3). Verify against D82 if
  a project needs the exact parapet hoop.

## 4. Caltrans Retaining Wall reuse (Types A/B/C)
- A/B/C stems are Retaining Wall Type 1 per B3-1A/B/C, driven by the load case.
  These pull from the verified `wingwall_tables.py` B3-1 data — the same source
  as the standalone Caltrans Retaining Wall template.

## 5. D85 re-read, 2026-08-30 (sheet supplied by Waldo)

Checked the Type E bar-tag placements against the sheet directly. All confirmed:

- **Hoops are at the CUTOFF WALL, not the parapet.** Half Section A-A prints
  `#4 HOOPS @ 12 Max` at the bottom, beside `2-#4 @ 12 Max` and the
  `CUTOFF WALL 4'-0" MAX` callout; `PARAPET` is labelled at the *top* of the
  same section. `WEO -> cutoff_wall` and `WCL -> cutoff_wall` are right.
- `WET` — `#5 ALONG TOP OF WALL, Tot 2` reads verbatim off the sheet.
- `WEL` — the "L" bars are the concentrated run along the `SLOPE 1½:1`.
- `WCK` — `"k" BARS ⌐┘ TO CUTOFF WALL`, with the 3'-0" leg dimensioned.

### OPEN — do the cutoff-wall "k" bars follow the Type E table?

The sheet has one "k" bar family. It runs up the outside face and bends into
the cutoff wall (the ⌐┘ on the callout is that bend), and the *Table of
Reinforcement for Type "E" Wingwalls* gives its size and spacing by H:

| "H" | 3' | 4' | 5' | 6' | 7' | 8' | 10' | 12' | 14' |
|---|---|---|---|---|---|---|---|---|---|
| "k" bar | #4 | #4 | #5 | #5 | #5 | #5 | #5 | #5 | #5 |
| "k" spacing | @12 | @12 | @12 | @10 | @9 | @8 | @7 | @5 | @4 |
| "L" bar | #5 | #5 | #6 | #6 | #7 | #7 | #7 | #7 | #7 |
| "L" no. each wall | 2 | 2 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |

That table is already in `wingwall_tables.py` (`D85_TYPE_E`) and correct. The
engine splits the family into two rows and only one of them uses it:

- `WEk` (`rule_ww_type_e`) — outside-face, step-cut — **uses the table**.
- `WCK` (`rule_ww_de_common`) — the cutoff-wall leg — **hardcodes `#4` and a
  12" spacing at every height**, so at H=8' it emits `#4 @12` where the table
  says `#5 @8`, and at H=14' `#4 @12` against `#5 @4`.

Left alone rather than guessed at, because the fix depends on an answer only
Dane can give: are `WEk` and `WCK` one bar counted once, or two? If one, `WCK`
is double-counting and should go. If two, it should take the table's size and
spacing like its sibling. `WCK` already carries a review flag.

*Ask Dane:* on a Type E wingwall, is the "k" bar to the cutoff wall the same
bar as the outside-face "k" bar bent over, or a separate one? And either way,
does it follow the table's size/spacing by H?

## 6. B3-1A/B/C tables re-verified, 2026-08-30

All three retaining-wall case tables checked against the supplied sheets by
pulling each PDF's text layer and matching every design-H column as an ordered
(T, F, B, C, W) tuple. **17/17 columns exact on all three cases.** The earlier
cell-by-cell verification holds; nothing to correct.

(Case 1 and 2 print their columns bottom-up in the text layer and Case 3
top-down, and Case 1 spaces its dimensions as `6' - 9"` where the others use
`6'-9"` — worth knowing before anyone re-runs this check and reads the
formatting difference as a data error.)

---

## Status
- Types A–E generate; full suite passing.
- One open accuracy item: the cutoff-wall "k" bars (section 5). Everything
  else above is a modeling choice or future polish.
