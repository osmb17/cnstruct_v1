# Junction Structure: correction sheet audit (Waldo, 2026-09-13)

Source: `~/VistaSteel/Diagramcorrection/HPSCAN_20260914040650556_2026-09-14_040739200.pdf`
(the sheet dated 2026-09-13; plan on top, generated barlist with handwritten
corrections underneath). The plan half is also filed as
`experiments/draft/out/markaudit/corrections/junction_plan.png`.

Two evidence layers on one sheet, read together:

- DIAGRAM: which reinforcement is drawn, where a mark points, what the family
  is called, how the leader runs.
- BARLIST: corrected marks, quantities, descriptions, additions.

One sheet is evidence, not a rule. Only display and transcription items (A/B)
are applied from it; anything that would change a deterministic quantity or
length (C/D/E) is recorded here for review.

## Barlist corrections

Generated rows are as printed on the 2026-09-13 sheet (a-bars @5" oc). "Current
engine" is the 2026-09-17 engine at the audit case (span 7', L 6', manhole).

| Original engine bar (on sheet) | Handwritten correction | Current engine bar | Correction type | Diagram evidence | Confidence | Action |
|---|---|---|---|---|---|---|
| (blank mark) #4 x17 7'-10" str, bottom invert 'a' | mark `S405` | `S400` JA2S, same row | MARK | none | high | ALREADY FIXED: straight bars now carry S-series marks. His numbers were assigned top-down on that sheet and differ from the engine's; identity is the row, not the number |
| (blank) #4 x17 7'-10" str, top roof 'a' (straight) | mark `S409`; qty 17 -> 22; "Add 6 extra bars for manhole" | `S401` JA1S x17, plus `S407` JME x12 7'-10" "extra bars at manhole per Note 12" | ADDED BAR / QUANTITY | plan: "MK 401 A-bars @5oc, add 3 each side of manhole" written at BOTH 401 callouts | medium | NEEDS REVIEW. The engine already carries the manhole extras as their own row (JME, 12 = 3 per side x 4 sides, all at a-bar length, matching Dane's gold). Waldo folds 6 of them into the 401 rows (+5 written, "add 6" said) and calls the other side's extras a longitudinal family (see S603). Same steel, different bookkeeping, and a possible length difference for the left/right ones. Do not renumber or re-split without Dane |
| `401` #4 x17 9'-8" U, top roof 'a' (U-bar) | qty 17 -> 22 | `401` JA1U x17 | QUANTITY | as above | medium | NEEDS REVIEW (same item as the row above) |
| (blank) #4 x37 7'-10" str, wall interior 'e' bars | mark `S407`; "interior" struck, "verts" | `S402` JE1, note still "Wall interior 'e' bars" | DESCRIPTION | C-C shows these as the wall curtains, vertical | high | APPLY (display string in `junction_structure_rules.py`; not touched in the 2026-09-17 plan pass, which was plan-only) |
| `402` #4 x37 13'-8" U, wall interior 'b' bars | "interior" struck, "verts" | `402` JB1, note still "Wall interior 'b' bars" | DESCRIPTION | as above | high | APPLY (same) |
| (blank) #4 x16 5'-6" str, bottom invert long EF | mark `S406` | `S403` JD1 | MARK | none | high | ALREADY FIXED |
| (blank) #4 x11 5'-6" str, top roof inner long @9" | mark `S410` | `S404` JL1 | MARK | none | high | ALREADY FIXED |
| (blank) #4 x7 5'-6" str, top roof outer long @12" | mark `S411` | `S405` JL2 | MARK | plan: "MK S411 outer long @12oc" called out from under the box | high | ALREADY FIXED. This is the plan's S405 |
| (whole list) | margin: "invert -> walls -> roof; organize barlist to be all items from bottom to top" | order is invert-a, roof-a, walls, invert-long, roof-long, wall-long, rings, extras | DESCRIPTION (order) | none | high | NEEDS REVIEW: S-series marks are assigned positionally, so reordering renumbers every straight bar. Decide once, then apply |
| (no row) | plan only: "MK S603 extra roof long @6oc", two arrows to the vertical lines right of the manhole; "add 3 each side of manhole" at the 401s | `S407` JME #4 x12 7'-10" str, "Extra bars at manhole per Note 12" (left/right/front/back, all at a-bar length) | BAR-FAMILY / ENGINEERING AMBIGUITY | see below | low | NEEDS REVIEW, not marked on the plan |

## S603: why it is still not marked

Semantic identity is not the problem. Waldo's "extra roof long beside the
manhole" and the engine's JME "extra bars at the manhole per Note 12" are the
same concept, and the engine's own docstring places JME on all four sides of
the opening, so the drawn verticals right of the ring are its left/right
members. The description even agrees on spacing (JME is placed at a-bar
spacing; his "@6oc" is that sheet's a-bar spacing input).

The contradiction is geometry:

- Engine: 12 bars, ALL at a-bar length (outer span minus 6" = 7'-10"), i.e.
  all running in the span direction. Confirmed against Dane's gold barlist.
- Waldo's plan: 6 span-direction extras ("add 3 each side", folded into the
  401 count) PLUS a separate longitudinal family "S603 extra roof long" drawn
  as verticals beside the ring, which in a 6'-0" structure cannot be 7'-10"
  bars.

A tag on those verticals has to carry the engine's mark for the record it
names. That record (S407) says 7'-10" straight, span direction; the drawn
object runs the other way. Marking it would put a leader on a bar the barlist
row does not describe, which is the one thing the anchor policy forbids. So
S603 stays off the plan until Dane says whether the left/right Note 12 extras
are longitudinal-length bars (a rule change: split JME into two rows) or
whether Waldo's sheet is a one-job reading.

Cross-check that would settle it: Dane's gold rows for a manhole junction. If
the gold has one 12-bar row at a-length, the engine is right and the plan
should mark the front/back extras only. If it has two rows, the engine is
missing a family.

## S405: identity and target

- Handwritten plan: "MK S411 outer long @12oc", note under the box, leader
  straight up the pipe centreline to the bottom end of the first longitudinal
  it meets, left of the centreline. Red-dot screenshot (2026-09-17) marks the
  same spot.
- Handwritten barlist: row "Top roof outer long @12" oc" marked `S411`.
- Current engine: `S405` JL2, #4 x7, 5'-6", "Top roof outer long @12" oc".
  Same row; the number moved when the engine took over S-numbering.
- Final graphical target: `("vline_in", 0.38, 0.395, 0.62, 0.49,
  "pick:under_note", "end:bottom", "from:below")` on the plan base: the lower
  roof mat's longitudinals as the family, the one under the note picked, tip at
  its bottom end. Resolves to (0.498, 0.423) on the base, the bar just left of
  the pipe centreline.

## Addendum 2026-09-17: S411 and S603 identity check

### S411 is the engine's S405 (numbering convention, same bar)

`calculator._apply_numeric_marks` (convention adopted 2026-09-14, after this
sheet) numbers straight bars `"S" + size*100 + n` with a counter per size in
barlist order, so the SIXTH #4 straight in the list is S405. Waldo's sheet was
printed before that convention with blank straight-bar marks, and he numbered
them by hand from S405 upward in his own order. Both land on the same row:

| Hand | Engine | Fabrication bar |
|---|---|---|
| S405 | S400 | #4 x17 7'-10" bottom invert 'a' (straight) |
| S409 | S401 | #4 x17 7'-10" top roof 'a' (straight) |
| S407 | S402 | #4 x37 7'-10" wall 'e' verts |
| S406 | S403 | #4 x16 5'-6" bottom invert long EF @12" |
| S410 | S404 | #4 x11 5'-6" top roof inner long @9" |
| **S411** | **S405** | **#4 x7 5'-6" top roof outer long @12"** |

The plan carries the engine's mark because that is the mark on the barlist the
customer receives; "MK S411" would name a row that list does not have. The
callout's placement (note under the box, leader straight up to the bottom end
of the first longitudinal left of the pipe centreline) follows the hand arrow.

### S603: engine defect suspected, mark withheld

Hypothesis tested: the engine groups two reinforcement directions into one
JME record. Evidence, all from this repo and this sheet:

- Geometry: a-bars run in the span (X) direction. An "extra a-bar" placed to
  the LEFT or RIGHT of the opening at the opening's own Y would pass through
  the opening. The only extras that can sit left/right are longitudinals
  (running in Y). The engine's JME counts "left/right/front/back" and gives
  all four sides the a-bar length, which is not physically possible for the
  left/right pair.
- Hand plan: "add 3 each side of manhole" written at BOTH 401 callouts
  (the front/back a-bar extras), and a separate "S603 extra roof long @6oc"
  with arrows to the verticals right of the ring (the left/right extras, as
  longitudinals).
- Hand barlist: "Add 6 extra bars for manhole" on the roof 'a' row, 17 -> 22
  on both 401 rows. Six span-direction extras, matching the front/back half
  of JME. No row was added for the long extras.
- Rule comment: "Confirmed: Dane gold (a_sp=5"): floor(36/5/2)x4=3x4=12 #4 @
  7'-10"". The gold PDF is not in the repo; the count of 12 is consistent
  with 3+3 a-direction plus 3+3 long-direction, so the comment confirms the
  COUNT and says nothing that distinguishes one length from two.
- S-series convention: "S603" literally means the fourth #6 straight bar;
  the Note 12 extras are #4 (a-bar size). His number is historical.

Classification: C (grouping) with a length consequence; D only for the six
left/right bars. Not F: the sheet, the geometry and the rule's own wording
agree; only the rule's single length disagrees.

Proposed engine-record correction (NOT applied; needs Dane on the gold row):

    JME  (as now)   #4 x qty=floor(MH_clear/a_sp/2) x 2   len = outer_S - 6   "extra 'a' bars at manhole, Note 12"
    JML  (new)      #4 x qty=floor(MH_clear/a_sp/2) x 2   len = outer_L - 6   "extra roof long at manhole, Note 12"

Total count unchanged (12 at the gold's inputs); six bars shorten from 7'-10"
to 5'-6". Question for Dane: does the gold list one 12-bar row at 7'-10", or
two rows? Until then the plan does not mark the verticals beside the ring,
because the only record that could own that tag says 7'-10".

## Applied 2026-11-06 (branch `classic/junction-bottom-to-top`)

Two of the rows above are now applied. Nothing else on the sheet has moved.

- **Order, bottom to top.** This was marked "NEEDS REVIEW, decide once" above. `JunctionStructureTemplate.order_rows` now lists the families in this order:
  - invert: 'a' straight, 'a' U, long. EF
  - walls: 'e' verts, 'b' verts, horizontals
  - roof: 'a' straight, 'a' U, inner long., outer long.

  The source is his margin note plus his hand numbers S405–S411. Marks follow the order because they are positional:
  - The straight-bar numbers now run S400–S406, in the same sequence as his S405–S411.
  - The bent #4 roof 'a' U and wall 'b' U swap from 401/402 to 402/401.
  - Rows the sheet does not place (hoops, Note 12 extras, opening bars, laterals, standees, spreaders) keep their rule order after the roof.
- **"interior" → "verts"** on the 'e' and 'b' wall rows (APPLY above).

Still open (questions for Dane):
- Whether his S405 start means one counter shared by bent and straight bars. The engine keeps separate counters from S400, as his G2/GO/GDO markups use.
- Where the accessory rows belong in the bottom-to-top list.
- Whether "Wall longitudinals" should read "wall horiz" (his section's wording; the barlist row was not on the marked sheet).
- The roof 'a' 17→22 / JME and S603 items above. Unchanged.

No quantity, length, bend, leg or weight changed: `vistadetail/tests/test_junction_bottom_to_top.py` checks this across five cases.
## Resolved 2026-11-07: S603 / JME split (Waldo answered for Dane's 9-14 markup)
Waldo confirmed that the manhole extras are separate rows and that every manhole gets them. The proposed split above is now in the engine:

- **JME:** the extra roof a-bars FRONT and BACK. There are floor(36 / a_sp / 2) = 3 per side, × 2 = 6, at a-bar length outer_S − 6" (7'-10" at the 9-14 case). This is his "add 3 each side of manhole" at both 401 callouts ("add 6 extra bars").
- **JML (new):** the extra roof LONGITUDINALS LEFT and RIGHT, his "S603 extra roof long @6oc". There are floor(36 / 6 / 2) = 3 per side, × 2 = 6, at the roof-longitudinal length: L − 6" (5'-6" at the 9-14 case), or outer_L − 24" in custom mode.
- **Total:** at the gold inputs it is still 12 bars. The six left/right bars shorten from 7'-10" to 5'-6".
- **Plan view:** JML is untagged on the plan for now (`bar_zones` → None). The verticals beside the ring can take its mark once the plan anchor is added.
- **Still open:** the manhole rings 601/602. The engine emits one manhole ring row (JMH, #6 × 2, 42" OD); his markup's second ring mark has no rule yet.
