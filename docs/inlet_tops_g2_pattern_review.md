# Inlet tops on the G2 Inlet Top pattern: open items for Dane (2026-11-22)

Owner, 2026-11-22: build every inlet top "using the similar logic G2 uses".
Every row on these tops is DRAFT (review flag starting `DRAFT -`), which blocks
approval, the aSa release and fabrication export until Dane confirms.
Code: `vistadetail/engine/rules/inlet_top_draft_rules.py`.

**Update 2026-11-26 (owner):** G1, G3, G5 and G6 tops are approved, not drafts.
Their rows carry no DRAFT flag (`APPROVED_TOPS`). The other tops stay DRAFT.

## What the G2 Inlet Top is, and what carried over

| G2 Inlet Top element | Rule | On the other tops |
|---|---|---|
| Horizontals, 1'-0" legs EE, top 2'-0" band + below band | `rule_g2_horizontals` | Already this form in every whole unit; each body keeps its own sizes and spacings |
| Inside verticals: 0'-10" foot + H + 1'-0" | `rule_g2top_verticals` V1 | Not used: the foot bends into the deck slab, and these bodies have no deck |
| Grate-side verticals: straight, H + 1'-0" | `rule_g2top_verticals` V2 | **Used for every wall**, at the body's own size, spacing and count |
| A/B bars, outside right angles, S6 hoops | `rule_g2_ab_bars`, `rule_g2top_right_angle`, `rule_g2_hoops` | Not used: they span the deck between the wall and the grate (gut = X_int + T - grate - 5"). Every plan here closes the opening with the grate or cover frame |

## Per top

| Top | Plan sheet | Wall schedule (whole unit) | Verticals now | Deck |
|---|---|---|---|---|
| G1, G3, G5 | D72B | #4 @6 top 2'-0", #3 @6 below | #3 @6, straight H + 1'-0" | none, grate over the interior |
| G6 | D72B | #4 @12 one tier (legacy model) | #4 @12, straight H + 1'-0" | none, grate over the interior |
| GT1, GT2, GT3, GT4 | D72D | #5 @6 one tier, plus the curb rows | #5 @6, straight H + 1'-0" | none, tandem grates |
| GO, GDO | D72E | #5 @6 top 2'-0", #4 below (GO @9, GDO @6) | #4 @6, straight H + 1'-0" | none, grate + curb opening |
| OS | D72A | #5 @6 top 2'-0", #4 @8 below | #4 @6, straight H + 1'-0" | none, checkered plate cover |
| OL, GOL | D72A | box walls, Table C | OL #4 @6, GOL #5 @8, straight H + 1'-0" | none on the box; extension top slab left out (T1) |

## Questions for Dane

1. **Lap.** Verticals are H + 1'-0" on every top: the G2 top's 1'-0" into the existing box. Is 1'-0" right for each, including the #3 verticals on G1/G3/G5? The lap is an input (default 12"), so a job can change it.
2. **No foot.** With no deck slab, the verticals are straight. Should any of them carry the G2 top's 0'-10" foot?
3. **No deck steel.** Do any of these tops get A/B bars, right angles or hoops? The plan sheets show the grate or cover frame closing the opening, so none are listed.
4. **GT3 curb vertical.** The whole unit's bar is the wall vertical extended H + 9" with a 1'-0" foot into the bottom slab. On a top it is straight, H + 9" + the lap. Right?
5. **GT1/GT2/GT4 curb rows** ride along as the whole unit emits them. Does a top on an existing box carry the curb steel?
6. **Short tops** (under 2'-0"): the top band is clamped to one course per full 6" of wall, with no below-band tier (as on the G2). Not confirmed for these units.
7. **OL/GOL:** the extension's top slab is not part of a top (open since 2026-11-20, `docs/ol_gol_inlet_dane_review.md` T1).
8. **G6:** default interior is the legacy whole-unit G6 (2'-11 3/4" x 4'-0"), not the D72B box.

Not built here: the "Mod" tops from the multi-unit job (no barlist), and a G4 top (needs a Dane barlist).
