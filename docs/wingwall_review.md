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

---

## Status
- Types A–E generate; 460 engine tests passing.
- No open accuracy issues; items above are modeling choices / future polish.
