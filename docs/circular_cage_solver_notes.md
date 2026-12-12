# Circular cage: solver notes from the Vehicular Gate test

Engineering note, 2026-09-12. Written after solving two drawings by hand
(a fence-post footing, Detail 2 "Vehicular Gate", and the MS-26108 gate-post
pier sheet) to see whether the way CNSTRUCT reasons from a description to a
barlist is the way an estimator reasons. Nothing in the engine was changed
on the strength of this exercise. This file exists so the next pass on cages
starts here instead of repeating it.

Related: `docs/review_flags_open_items.md` section 1 (the three older cage
constants), `docs/OPEN_QUESTIONS.md` section 7, memory note "cage constants".

---

## A. What we learned

- The reasoning sequence the estimator uses is the same one the engine
  should use, and it is linear: description, structure geometry, cage
  geometry, reinforcement objects, zones, counts, fabrication dimensions,
  barlist. Section G writes it out.
- Every number on the barlist has a provenance class (Section D's four
  classes), and the class matters more than the number. The same solver
  produced a no-assumption barlist from the pier sheet and a four-assumption
  barlist from the gate detail. The geometry did not change; the flag count
  did. That is the behaviour we want.
- The two drawings share ONE solver. Both are the same set of inputs; the
  gate detail is simply silent on more of them. The only thing that would
  fork the template is plan shape (round vs square footing), and the gate
  detail does not show a plan view at all.
- "Spaces vs rings" is a real off-by-one trap, and the answer depends on a
  rounding convention we have NOT established (Section D).
- Dane's handwriting on the pier sheet is the best brace evidence on file:
  a U-bar, 1'-0" legs, gut 1'-5" on a 1'-6" OD cage. That matches the
  engine's OD − 1" rule. Two things on that note are still unread (Section E).

## B. What already works

Checked against the engine as it stands (`vistadetail/engine/rules/cage_rules.py`,
`cage_lingo.py`, `templates/cage.py`):

- Vertical run = hole depth − top clearance − bottom clearance. Gold-verified
  at 3" + 3".
- Ring OD = hole diameter − 2 × cover. Gold-verified at 3".
- Ring length = π × OD + lap. The gold #5 barlists lap 3'-0"; the blank-input
  default is 2'-0" flat (Waldo, 2026-11-07). Type 36 in Ring Lap to reproduce
  the gold.
- Ring schedule as zones, typed tersely (`3@3, bal@12`) or in shop lingo
  (`(3) #3 rings @ 3" O.C. top, #3 rings @ 12" O.C.`). Zones read top-down;
  a counted zone tagged "top" moves ahead of the balance. A balance-then-count
  with no "top" is refused rather than guessed.
- Placement: first ring at the top of the run; each later zone starts one of
  its own spacings below the previous zone's last ring, so a boundary ring is
  never counted twice. The elevation diagram and the barlist read the same
  placement function, so they cannot disagree.
- The whole-cage callout box: diameter, depth, verticals (count + size),
  ring size, schedule, braces, spiral, cover, from one line of text, with a
  receipt saying what was read and what was not.
- Rack brace U-bar: top = OD − 1", legs 12" (matches Dane's hand note).
- Spiral finishing turns: 2 each end (settled 2026-08-15).

## C. Rules that are established

| Rule | Basis |
|---|---|
| Vertical run = depth − 3" top − 3" bottom | gold (5ft/3ft/16oc barlist) |
| Ring OD = diameter − 2 × 3" | gold, ACI 20.6.1.3.1 cast against earth |
| Ring length = π × OD + lap: 3'-0" on the #5 gold, 2'-0" default | gold lap / Waldo default 2026-11-07 |
| Tight top zone: count and spacing as stated, first ring at top of run | pier sheet, Dane's lingo |
| Later zone starts one spacing below the previous zone's last ring | placement model, gold-consistent |
| Rack brace U: gut = OD − 1", 1'-0" legs | Dane's hand note on the pier sheet; gold |
| Spiral: 2 finishing turns each end | Waldo 2026-08-15, school barlists |
| "2 extra rings top and bottom" = 2 at each end | same phrase as the spiral turns |

## D. Rules that are still hypotheses

**D1. Balance-zone ring count when the run does not divide evenly.**
This is the important one. Three data points, three candidate rules:

| Rule | Gate: 57" left @12 | Dane's gold: 54" run @16 uniform | Pier sheet: 60" left @12 |
|---|---|---|---|
| floor (engine today) | 4 | 3 + 1 = 4 (matches gold) | 5 |
| ceil ("round up") | 5 | 4 + 1 = 5 (contradicts gold) | 5 |
| nearest | 5 | 3 + 1 = 4 (matches gold) | 5 |

The gate detail appears to draw 5 rings below the tight zone with the last at
the bottom; the gold left a 6" gap at the bottom of a 16" spacing and did not
close it. "Nearest" is the only rule consistent with all three, but three
points is not a convention, and none of floor / ceil / nearest /
redistribution / max-spacing / end-ring has been shown to be what Dane does.
**Engine stays on floor until more gold cages are compared.** Decision
2026-09-12: do not change.

**D2. Vertical count when the drawing is silent.** Engine default is the
`vert_count` input; the gate detail gives none. 4 is the ACI minimum for a
tied member and the gold's count on a 3' hole. Hypothesis, not a rule.

**D3. Vertical shape.** Straight bars (pier sheet, gold) vs two crossed
hairpins giving four legs (a real small-pier fabrication choice). Nothing on
the gate detail decides it. Default straight.

**D4. Ring lap.** The 3'-0" lap is gold on #5 only. Decided 2026-11-07
(Waldo): the default is 2'-0" flat for every bar size; a typed Ring Lap wins,
and a default over half the ring (OD under about 1'-3") is review-flagged.
Open for Dane: confirm 2'-0" against his #3/#4 tie barlists (he quoted 12" on
the UCSB pole base). Also unresolved: plain lap (T3)
vs hooked ties (T13) when the callout just says "rebar @ o.c.".

**D5. Rack brace quantity.** Expected 2 (domain knowledge, Waldo). The engine
defaults to 2. Not verified against a range of cage lengths.

**D6. Z-bars.** Waldo, 2026-09-12: Z-bars are a SEPARATE object from rack
braces, and Dane's "if extremely long" on the pier sheet refers to Z-bars
coming into a long cage, NOT to rack braces only appearing on long cages.
The engine currently models the Z-bar as an alternative *type* of brace
(`brace_type: U-bar | Z-bar`, one row or the other), not as a fourth object
alongside the U rack brace. That is a modelling mismatch to correct later,
not now.

## E. Questions for Dane

Shop language, ready to lift into `QUESTIONS_FOR_DANE.md` with the next batch:

1. On a cage where the rings don't come out even, say a 5'-3" cage with three
   rings at 3" on top and the rest at 12", do you add a ring at the very
   bottom when the leftover is more than half a spacing, or do you stop at
   the last full 12"? (This decides D1. A couple of cage barlists at odd
   lengths would settle it.)
2. On your pier sheet you wrote "2 #4" under the rack brace. Is that two #4
   rack braces, or something else?
3. "If extremely long" on the same sheet: when do Z-bars come into a cage,
   and how many?
4. How many rack braces on a short cage (under 6') vs a long one?
5. What lap do you use on #3 and #4 rings? We have 3'-0" verified on #5.
6. When a drawing gives no vertical count, what do you put on a 2' pier?
7. Do you ever detail a small pier's verticals as two crossed hairpins
   instead of straight bars?

## F. Explicitly NOT changed (decisions of 2026-09-12)

- The balance-zone count stays `floor`. No round / ceil / redistribution /
  max-spacing / end-ring rule until more gold is compared.
- No new rack-brace quantity rule. Default stays 2.
- Z-bars stay modelled as a brace type for now; the split into a separate
  object waits.
- No Vision work: no prompt changes, no extraction-pipeline changes, no new
  Vision behaviour. The intended intermediate record is written down in
  Section G only so it is not lost.
- No PRO changes.
- No refactor of working cage code.

## G. Intended reasoning flow

```
USER / DRAWING DESCRIPTION
  ↓  (lingo reader, or the drawing)
STRUCTURE GEOMETRY      diameter, overall depth, anything above grade
  ↓
CAGE GEOMETRY           top / bottom / side cover  →  vertical run, ring OD
  ↓
REINFORCEMENT OBJECTS   four, kept separate:
                          verticals      (main longitudinal)
                          rings          (transverse; may have several zones)
                          rack braces    (shop/handling U-bars)
                          Z-bars         (when the cage is long; separate)
  ↓
REINFORCEMENT ZONES     ring_zones = [
                          {count: 3,    spacing: 3in,  location: top},
                          {count: null, spacing: 12in, location: balance},
                        ]
  ↓
QUANTITY / PLACEMENT    place rings on the run; count per zone (D1 pending)
  ↓
FABRICATION DIMENSIONS  vertical length, ring length + lap, brace legs
  ↓
BARLIST                 one row per object, every value carrying its class
```

Inputs the solver takes, all already present as template fields except the
Z-bar object: concrete diameter, overall depth / embedment, top cover,
bottom cover, side cover, cage OD (derived), vertical bar size, vertical bar
quantity, ring bar size, special ring zones, balance ring spacing, rack
braces, Z-bars when applicable.

### Evidence classes (keep using these)

- **EXPLICIT** stated by the drawing or the user
- **DERIVED** calculated from explicit inputs
- **DOMAIN RULE** shop / rebar knowledge we intentionally apply
- **ASSUMPTION** needed to finish the barlist, not yet established

### For later: the record a drawing reader would hand the solver

Not implemented. Written down so the shape is not lost. Every value is a
quotation or a count of things drawn; no arithmetic, no defaults.

```
plan_shape:         round | square | not_shown
overall_depth:      {value, spans}
above_grade:        {value, spans} | none
width_or_diameter:  {value, labelled_as}
covers:             {top, bottom, side}          # only what is dimensioned
ring_callouts:      [{text, leader_to}]
rings_drawn:        {tight, standard, last_at_bottom}
vertical_callout:   text | none
verticals_drawn:    {visible_in_section, full_height, joined_at_bottom}
ring_end_style:     lapped | hooked | not_clear
scale:              text
```

`rings_drawn` is the one that turns D1 from a guess into a check: if the
solver's count matches what is drawn, nobody has to ask.

---

## The worked example, for reference

Vehicular Gate, Detail 2, 3/8" = 1'-0".

| Value | Source | Class |
|---|---|---|
| Overall depth 5'-9" | dimensioned | EXPLICIT |
| Width 2'-0" | dimensioned | EXPLICIT |
| Bottom cover 3" | dimensioned | EXPLICIT |
| Top cover 3" | not dimensioned | ASSUMPTION |
| Side cover 3" | not dimensioned | DOMAIN RULE |
| Vertical run 5'-3" | 69 − 3 − 3 | DERIVED |
| Ring OD 1'-6" | 24 − 6 | DERIVED |
| Rings: 3 @ 3" top | `(3) #4 REBAR @ 3" O.C.` | EXPLICIT |
| Rings: balance @ 12" | `#4 REBAR @ 12" O.C.` | EXPLICIT |
| Balance count 5 (or 4) | D1 | HYPOTHESIS |
| Verticals: 4 × #4 × 5'-3" | count and size not on the sheet | ASSUMPTION |
| Rack brace: #4 U, 1'-0" / 1'-5" / 1'-0", qty 2 | OD − 1", Dane's note; qty domain | DOMAIN RULE / D5 |
| Plan shape round | no plan view | ASSUMPTION |

The pier sheet (MS-26108) resolves every ASSUMPTION row above explicitly:
`24" Diameter Concrete Pier`, `(6) #5 Vertical Bars Equally Spaced`,
`#3 Rings @ 12" O.C.`, `(3) #3 Rings @ 3" O.C. Top`, `5' Emb.`, 3" cover
dimensioned top, bottom and side. Same solver, no assumptions, and its ring
run divides evenly so D1 does not arise there.
