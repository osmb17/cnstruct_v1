# Isometric views on hold (2026-11-07)

Decision (Waldo, 2026-11-07): Classic's drawing effort goes to complete,
accurate 2D sections first. Isometric views are taken out of the gallery,
which means out of the app's view navigation AND the PDF shop sheets, until
each is reviewed against its standard plan.

Nothing is deleted. The renderers (`web/iso_dispatch.py`, `web/*_iso.py`,
`web/iso_common.py`) and their data are untouched, and
`iso_dispatch.get_iso_live(template, params)` still renders each one.

| Template | Renderer | Reason held |
|---|---|---|
| L Headwall | `l_headwall_iso` | not reviewed against D89A/D89B |
| Straight Headwall | `l_headwall_iso` (L2 = 0) | not reviewed against D89A/D89B |
| Box Culvert | `_box` (1 cell) | not reviewed against D80 |
| Double Box Culvert | `_box` (2 cells) | not reviewed against D81 |
| Junction Structure | `_junction` | not reviewed against D91A/D91B |
| G2 Inlet | `_g2_inlet` | not reviewed against D72B |
| G2 Inlet Top | `_g2_inlet` | not reviewed against D72B |
| G2 Expanded Inlet | `_g2_inlet` | not reviewed against D72B/D72C |
| G2 Expanded Inlet Top | `_g2_exp_top` | not reviewed against D72B/D72C |
| Box Culvert Wingwall | `_wingwall` | not reviewed against D84/D85 |
| Retaining Wall Type 1 | `_ret_wall` | not reviewed against B3-1A/B/C |

To restore one, delete its line from `ISO_ON_HOLD` in
`web/diagram_gallery.py`. It reappears in the app and the PDF exactly as
before. Isometrics never carried bar marks (`view_policy`: an iso is an
orientation view), so restoring one changes no tag behaviour.
