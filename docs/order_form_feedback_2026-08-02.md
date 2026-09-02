# Order form + template feedback — Waldo, 2026-08-02

Source: Waldo's field notes ("Rebar order form corrections") plus two D85
crops (wingwall END ELEVATION Type A/B, DETAIL Y). Items marked DONE shipped
with the order-form guidance batch; OPEN items need engine/template work or
an answer before building.

## Shipped in this batch (DONE)

- **Inputs like the generator**: the public order form now has the Caltrans
  standard-table picker (auto-opens for templates that have one, same as the
  generator) on top of the per-template layouts it already used.
- **Caltrans plan year**: asked on the form (4-digit year, optional), stored
  on the order, shown in the inbox under the structure name.
- **Diagram pops up**: live diagram gallery on the order form (all generator
  views, debounced on input changes) via a token-gated
  `/api/order-form/<token>/diagram` route — `/api/diagram` itself stays
  Pro-gated.
- **Questions under "Notes for the detailer"**: per-template contractor
  questions + tips (api/orders.CONTRACTOR_QUESTIONS, key-pinned by test)
  rendered under the notes box. Content per Waldo's notes for: G2/G2-expanded
  tops, G1–G6, GT1–GT4, headwalls (H1 explainer), box culvert, double box,
  junction, wingwall, retaining wall (case 1/2/3), circular + rectangular
  cages.
- **Hint fixes in the engine templates** (generator and order form both):
  - Straight Headwall H: explains H1 = H + 1'-0" minimum per D89 (ends).
  - Box Culvert span/height: INTERIOR (clear), not out-to-out.
  - Double Box: interior per barrel; center wall is not part of the span.
  - Junction: length 6'-0" minimum and HB 5'-6" minimum called out in hints.

## Open items (engine/template work, or needs an answer)

1. ~~**G1–G6 as ONE picker entry**~~ DONE 2026-08-03. One "G Inlet" template
   with an `inlet_type` selector: same questions and inputs for every type,
   and each type keeps its own diagram (Waldo: "they have their own diagram
   but same questions and inputs"). Every type still runs its own original
   rule sequence, pinned bar-for-bar by test. Retired names ("G3 Inlet") alias
   to the merged template and seed their type back, so saved jobs and orders
   reopen as the right type. STILL OPEN underneath: G4/G6 remain the legacy
   variable-L model, so they alone also ask for L1 + grate type (shown only
   when G4/G6 is picked). When Dane's G4/G6 barlists land and they move to the
   fixed-interior model, those two fields disappear and the family is fully
   uniform.
2. **G1 Top – G6 Top**: new template(s), one entry, same inputs for all.
   Questions per Waldo: drilled-and-bonded verticals, typical 6" embedment.
   No Dane barlist yet — plan-derived like GT4 was, or wait for a sheet?
3. **Top templates: real inputs for embedment/clearance** (G2 Top, G2
   Expanded Top, future G tops, GT1–GT4): drilling depth into the existing
   box, overall box height vs top height, clearance on outside verts vs top
   only. Currently asked as notes questions; promote to engine inputs once
   the rules consume them.
4. **Box culvert notch**: notch-on-side-of-box as a real input (the D80
   paving-notch rule `rule_bc_haunch_bars` is already stubbed waiting for a
   `paving_notch` input).
5. **Junction pipe detail in the drawing**: show the pipe intersecting in
   the diagram — at what height, sitting on the base of floor, skew.
   Diagrams are Waldo's; the engine would need pipe-height/skew inputs first.
6. **Junction mins as hard limits?** SETTLED for length (2026-09-02): warn,
   don't block. Length below D91A Note 8's 6'-0" minimum now logs a warning
   and still generates bars; the length default moved to 6'-0" and the form
   min dropped to 3'-0". The non-square 3D CAD gap that had been holding the
   default at 5'-0" is fixed — `_junction_geometry` now fits each bar run to
   the plan dimension it actually runs along, so span ≠ length places clean.
   (The only remaining out-of-envelope cases are pipe-larger-than-box
   configurations, which `evaluate_triggers` already rejects.)
   HB 5'-6" is still a hint only — same decision still open there.
   Also removed: the "non-square plan" warning. D91B tabulates by Span and
   Note 7 defines Span as the larger inside width, so Length ≠ Span is the
   ordinary case, not an exception worth warning about.
7. **Wingwall auto-populate**: when "connecting to a box culvert = yes",
   populate parapet + cutoff wall (cutoff 4'-0", parapet varies per D84
   unless noted). Needs the box-culvert-connection input + rule wiring.
8. **Wingwall X vs Y detail**: ask X or Y; detail Y needs the angle of
   flare (D85 DETAIL Y crop on file). Currently a notes question; promote to
   inputs when the rules consume them.
9. **Cage spacing zones** (circular + rectangular): multiple ring-spacing
   zones (top / middle / remainder) instead of uniform-only, plus ring lap
   length as an input. Real rules work.
10. **"Interactive drawings" for all**: live diagrams shipped; anything
    beyond that (clickable dimensions on the drawing) is renderer work —
    Waldo's.
