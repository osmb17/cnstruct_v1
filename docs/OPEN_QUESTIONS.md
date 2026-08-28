# Open Questions — Master List

**Compiled 2026-07-24, last extended 2026-08-12.** This is the single place to
see everything CNSTRUCT is still unsure about, written in plain language rather
than code shorthand. It pulls together the questions scattered across the
individual review trackers (`g_inlet_dane_review.md`, `gt_inlet_dane_review.md`,
`go_inlet_dane_review.md`, `os_inlet_dane_review.md`,
`ol_gol_inlet_dane_review.md`, `retaining_wall_dane_review.md`,
`l_headwall_dane_review.md`, `review_flags_open_items.md`) so nothing gets lost
between files.

Most of these are for Dane Rios. A few are internal decisions we can settle
ourselves. Each entry says what the app does today, why we're unsure, and what
would resolve it.

---

## The short version

Almost every open question comes down to the same underlying problem: **we
built a rule from a single worked example.** When Dane sends one barlist, we
can reproduce that barlist exactly, but we're guessing about how the numbers
move when the structure gets taller, wider, or thicker. Our formula and a
different formula can produce identical results at the one size we've seen and
then diverge everywhere else.

That means the single most valuable thing we can ask for is not an answer to
any one question below. It's **a second worked example at a different size**
for the templates we've calibrated to one data point. One extra barlist would
resolve five or ten of these at once, far more efficiently than answering them
individually.

If we could only ask for four things:

1. **Confirm the OS height chain.** ~~The 7'-6" box height.~~ Largely answered
   by the sheet itself on 2026-08-15: D72A Section A-A dimensions the top of
   box 4" above where H starts and a 10" minimum slab below it, which makes
   the cage H + 14" and the verticals H + 9" (7'-3" on his sheet) using only
   printed dimensions and the confirmed 3"/2" covers. That reproduces both of
   his numbers with **no free parameters**, where the 7'-6" fit had two. What
   is left is a yes/no on the reading, not a request to recall a job
   dimension. See `os_inlet_dane_review.md`. Still worth asking first, because
   OL and GOL inherit it, and because the engine has not been switched over
   yet (the fixed 7'-6" is only correct at H=6'-6").
2. A G1, G3, or G5 inlet barlist at a **different height** (say 4 or 5 feet
   instead of the 6'-6" we have). This would confirm or correct nearly every
   scaling rule in the G-inlet family.
3. One **catch basin** barlist of any size. That entire template is currently a
   draft with no verified example behind it at all.
4. The remaining **retaining wall c-bar dimensions** at 8 and 10 feet, and for
   load cases 2 and 3, which are the last gaps in an otherwise plan-verified
   part of the system.

**One thing that is working:** Table C on D72G turned out to predict Dane's
hand barlists exactly, three for three (OS, GO, GDO wall steel all match the
table row for row). That makes it a reliable shortcut for any new unit before
a barlist arrives, and it is why the OL and GOL wall steel is the part of
those templates we are least worried about.

It has since gone four for four. Table C also settled the long-open 8'-0" #6
gate on the G2 verticals (2026-08-28): the table's two bands each prescribe
their own T, so a T=11"/12" box is in the heavy band whatever its height —
which is exactly why Dane's expanded gold prints #6 at 6'-6" and 7'-0" while
stating an 8-foot rule. See `g_inlet_dane_review.md`.

---

## 1. The GT grate-top inlets (GT1, GT2, GT3, GT4)

We now have three of Dane's barlists for this family and they reproduce
exactly. Two loose ends came out of the GT3 list specifically.

**Why the GT3 bottom mat has more bars than expected.** Dane's GT3 list calls
for 22 short bars and 12 long bars in the bottom mat. GT3 has the same interior
dimensions and the same bar lengths as GT1, so by the counting rule that works
for GT1, we'd expect 18 and 7. Something about GT3 adds bars that the plain
interior doesn't account for. Our best guess from the section drawing is that
the mat runs out under the slab toes, about six inches past each wall face. For
now we've simply pinned the extra bars so the output matches Dane, but that
means we can't trust the count if someone builds a GT3 at a non-standard wall
thickness. **What would settle it:** a sentence from Dane on what the mat count
is actually measured across.

**Why GT3 has 39 verticals instead of 40.** GT1 and GT2 both land on a count of
"perimeter divided by six-inch spacing, plus two." GT3 comes out one bar lower.
It may be that one vertical is displaced by the taller curb-side bars, or it may
just be how the bar ran that day. Pinned for now. Low stakes, but worth
confirming.

**GT4, and the rest of the queue, moved on 2026-07-29.** A GT4 barlist never
arrived, so its body is plan-derived, though Dane did give the curb vert
directly. GO, GDO, OS, OL and GOL have all since been built. See the
2026-07-29 section near the end of this file for where each one stands and
what is still open on it.

---

## 2. The G-series inlets (G1, G3, G5)

This family was rebuilt in July to match three hand barlists Dane sent, and it
matches them perfectly. The catch is that all three were drawn at the same
size: 6'-6" tall with 6" walls. Every rule about how counts change with height
or wall thickness is therefore an educated guess.

**A second height would answer most of what follows.** The specific questions:

- **How horizontal courses are counted below the top two feet.** We use a
  formula that yields 11 courses at full height. We don't know whether the same
  formula holds for a shorter inlet or whether the count is handled differently
  at the bottom.
- **How the vertical count grows with wall thickness.** Our rule adds two bars
  beyond what the spacing alone gives, which we read as closing the corners.
  We'd like confirmation that the extra pair is real and that the count grows
  the way we predict as walls get thicker.
- **Whether the curb quantities move at all.** On G3 and G5, the curb-side bars
  are currently fixed quantities. If a taller inlet gets more of them, we're
  wrong.
- **Whether the curb-side bars really run 15 inches longer** than the standard
  verticals, and how much of that is the bevel or cut allowance.
- **The bend type number for the G5 curb splice dowel.** Dane drew a circled
  bend-type symbol on the sketch and it didn't survive the scan. We modeled the
  shape correctly from the leg dimensions but left the type number blank.
- **Whether the heavier top and bottom steel is intended.** Dane's sheets call
  for heavier bars at the top two feet and in the bottom mat than the standard
  plan's table requires, which puts G1 roughly 16 percent above the table
  minimum. It matches his sheet exactly, so we've kept it. We just want to rule
  out a transcription slip.

**G2, G4, and G6 barlists are still needed.** G2 and G4 remain on the older
variable-length model. G6 has not been folded in with G1 because the standard
plan's table suggests it carries a partial curb and therefore a different cage.

---

## 3. The G2 expanded inlet top

This one was rebuilt in July from Dane's marked-up redraft, and it reproduces
his worked example exactly. Same caveat as the G-series though: **that example
is one size**, and about nine separate counting constants were calibrated
against it. Several of them contain small fixed adjustments (a plus-one here, a
plus-two there) that could easily be artifacts of that particular geometry
rather than real rules.

The specific things to verify at the next size Dane details:

- Whether the A bars and B bars really pair one-for-one, or whether B follows
  its own spacing and just happened to match at this size.
- Whether the right-angle bar counts keep their "plus two" adjustment.
- Whether the vertical counts hold.
- The leg-by-leg breakdown of the T14 notched hoop. The total length is
  confirmed and correct; we'd just like the individual leg dimensions checked
  against Vista's own bend chart so the detail drawing is exact.

None of these are wrong today. They're simply unverified beyond one data point.

---

## 4. The L headwall

This template was built against a real project submittal (SM3273), which
creates an unusual problem: **the reference barlist is not trustworthy as a
quantity source.** The detailer is reported to have padded quantities for
billing, and it passed review anyway. So we deliberately anchor to the Caltrans
standard plan instead, and treat each line of his list on its own merits. His
numbers aren't uniformly inflated either, which makes it trickier: some lines
are actually leaner than ours.

Open items:

- **How the pipe-opening reinforcement scales for large or multiple pipes.**
  The standard plan's note says to add half the interrupted reinforcement on
  each side of the opening. Our reading gives about 18 bars on the three-barrel
  example; the detailer billed 32. We're confident his number is padded and
  we're not matching it, but we'd like Dane to confirm the literal reading is
  right, especially for pipes 54 inches and larger.
- **How horizontal bars behave across a group of barrels.** On the multi-barrel
  example, the bars span the entire barrel group rather than each opening
  individually. That length rule is real geometry and we understand it. The
  quantity is the open part.
- **The true shape of the diagonal bars at openings.** We model them as a simple
  90-degree bent bar. The submittal shows a more complex bend with four legs. If
  Dane wants the exact shape, we have the dimensions to build it.
- **The wall horizontal course count.** This still falls back to a lookup table
  with nearest-neighbor matching, because we don't have a confirmed horizontal
  spacing for the relevant standard plan sheet. We deliberately did not adopt
  the detailer's number here.
- **The footing longitudinal bars.** We currently emit one bent bar and derive
  the count from wall height, which is a stand-in. It should really be driven by
  footing width. The submittal uses two straight bars instead of one bent one,
  which is a detailing convention question for Dane.
- **The saddle bar over multiple barrels** is not generated at all. We have the
  dimensions from one skewed example but no rule for how the geometry follows
  from pipe count, spacing, and skew.

---

## 5. Retaining walls and wingwalls

This is the most thoroughly verified part of the system. All three standard
plan tables were checked cell by cell against the plan PDFs, and 20 incorrect
stored values were found and fixed. Leslie Wargo's dimensioned drawings
resolved the biggest open question (how the sloped-leg dimension is measured)
in July.

What's still open, roughly in order of how much it matters:

- **The c-bar at 8 and 10 feet.** Leslie's set included those heights as
  pictures without dimensions. We project the values from the corrected formula
  and believe they're right, but they're unconfirmed.
- **Where the c-bar stops on tall walls.** At 12 feet the plan's bar is about 11
  inches shorter than a full-height bar would be, which means the plan clearly
  starts shortening and splicing it somewhere around there. We currently run it
  full height. We need to know at what height it first stops short, and the
  dimensions of the splice bar above it.
- **The same c-bar dimensions for load cases 2 and 3.** Only case 1 is
  plan-verified today, though the formula fix applies across all three.
- **What supports to emit for case 1.** Dane mentioned case 1 uses stirrups
  rather than the support pins used in the other cases, but the plan sheet shows
  neither. We need the size and layout he wants.
- **Whether the support pins are #5 at every height.** We previously assumed a
  lighter bar for shorter walls and have since standardized on #5.
- **Whether bundled bars should be doubled in the barlist.** The plan calls for
  bundling certain bars at certain heights. Right now we emit one line with a
  note rather than doubling the quantity. This is a presentation decision as
  much as a technical one, and it's the kind of thing that quietly doubles a
  steel order if we get it backwards.
- **How far the c-bar foot extends on taller walls.** The plan gives different
  extension rules by height band. We use a single fabrication dimension
  everywhere.
- **Whether the splice laps sit below the tier heights** the way we've modeled
  them.
- **The footing mat layout and the longitudinal bar count**, both modeled from
  the 2025 section callouts but not confirmed against how Dane actually details
  them.
- **The expansion joint spacing** that drives the e-bar placement. We assume 30
  feet on center. It may belong to the project's joint layout rather than a
  standard default.
- **Whether the stem haunch changes any bar geometry**, or is concrete-only as
  far as the barlist is concerned.
- **Whether the shear key needs steel** beyond what we emit.

On the wingwall side specifically, the open items are the top hoop depth at the
parapet (we assume 12 inches), the step-cut geometry on stepped walls, the
diagonal bar length, and the cutoff bar dimensions.

---

## 6. Catch basin — the whole template is a draft

This is the biggest single gap. **We have no verified example for this
structure at all.** Every bar the template emits is flagged, and the quantity
rules are defensible guesses rather than confirmed conventions.

We also deliberately do not generate four groups of bars that appeared on
Dane's reference list but nowhere on the drawings: standees, wall spreaders,
drain supports, and opening trim. These are shop conventions, and we took the
position that a missing bar an estimator adds beats an invented bar they don't
notice. The barlist says so explicitly rather than quietly guessing.

**One worked catch basin barlist at any size would move this from draft to
usable.**

---

## 7. Cages, collars, encasements, and slabs

These are the templates built from field practice rather than a standard plan,
so they carry the most assumptions per bar. They're also lower stakes, since
they're simpler structures.

**Circular cage.** Three open items: how many finishing turns the spiral gets at
each end (we use one and a half), the exact hook dimensions on the tie bars (we
use a standard seismic hook), and how the shipping brace is sized across
different shaft diameters (we generalized from three-foot-hole jobs). A drawn
bend chart would settle the first two.

**Rectangular cage.** Same shipping brace question, generalized from a single
example.

**Collar.** The bar spacing is a field-standard assumption, not a plan value.

**Slabs, encasements, and foundations.** These run on field-practice constants
throughout and have never been reviewed. They're simple enough that the risk is
low, but nothing here is confirmed.

---

## 8. Box culverts and junction structures

Smaller, well-contained questions on otherwise confirmed templates:

- **Box culvert wall bar spacing.** Our value comes from the 20-foot case. We
  don't know whether it changes at other barrel lengths.
- **Box culvert end wall bars.** The leg dimension and count need checking
  against the standard plan's end elevation detail.
- **Double box culvert invert bars.** We mirror the count from the roof. The
  plan may use a different count in the invert.
- **Two stored table values** in the double box culvert data are marked for
  confirmation.
- **Junction structure corner bars at large openings.** For openings five feet
  and larger we add four right-angle bars per corner at a computed leg length.
  Both the count and the leg length need confirming against the plan detail.
- **Unused 4th junction gold config (2026-07-25).** `DS4 Junction Structure.pdf`
  in `~/VistaSteel/BoxJobs/SB3129 Caltrans Drop Inlets/` is a fully dimensioned
  D91 job: 10'x10' outside, height 9.4', D1=D2=72" pipes, Hb=7.73', with the
  governing D91B rows marked (span 10' -> a bars #6@4.5, ts/bs 10.5"; Hb 8.5'
  -> c bars #6@5, 9" sidewall). It exercises the LARGE-span end of the tables,
  past all three existing golds. Worth encoding as a test — not yet done.

---

## Questions that aren't for Dane

A few open items are ours to decide, not his:

- **Whether to split the support pin marks** into separate lines for the toe and
  heel, the way the wingwall template does. Currently they share one line in the
  retaining wall template. Purely a presentation choice; worth settling when
  Dane reviews that output anyway.
- **Whether to warn when a stepped wingwall's length doesn't match its slope.**
  Today the bars correctly clamp to the stepped envelope, which is the right
  behavior. We've chosen not to surface a warning, consistent with keeping the
  output clean.
- **Reconciling the two footing models.** The wingwall keeps Dane's verified
  formulas while the standalone retaining wall uses a plan-literal model. These
  should converge once Dane answers the footing mat question.
- **The assistant's streaming behavior**, noted in the code as worth revisiting.

---

## 2026-07-25 gold sweep: what the full VistaProgram barlist test surfaced

On 7-25 we ran every gold barlist in VistaProgram (about 89 sheets across six
structure families) through the matching template and compared row by row. The
full per-family reports live in the session scratchpad; the fixes that came out
of it are already committed (headwall D1 spacing on the non-standard H=90 row,
the G2 expanded A/B span, real inputs on Pipe Encasement and Slab on Grade, the
double-mat toggle, and the cage brace-leg / tight-top-zone inputs). What
follows are the judgment calls the sweep could not settle on its own.

### Straight headwall: which era of accessory-bar conventions wins?

The three calibration golds (March 2026) disagree with the conventions adopted
after Dane's May and July feedback. The structural steel reproduces exactly;
every open item below is accessory bars.

- **Standees on pipe headwalls.** The current dobie rule suppresses the standee
  when its computed height comes out under 5" (which happens at F=12").  Both
  pipe golds ship standees anyway: 8 and 10 of them, with B=F=1'-0" rather than
  the code's 18" pipe constant. Should the suppression rule stand, or should
  pipe headwalls always carry standees at B=F=F_ftg?
- **Wall horizontal / top-of-wall end cover.** The engine trims L−4 (2" each
  end), which matches the no-pipe gold; the schoolhouse gold trims L−6. The two
  golds contradict each other. Which end cover is standard?
- **C-bar legs.** Current code: B=T+3, C fixed 1'-3" (Dane, May 2026). All
  three golds: symmetric T+4 legs (and CLAUDE.md still describes the old T+2 /
  T+4). Stock lengths agree within 2"; the leg breakdown doesn't.
- **Wall spreader dimensions.** Current: A=G=6", body=T−5. The golds carry the
  retired formulas (legs=D/6, body about T−2). Which is the shop standard?
- **No-pipe spreader/standee counts.** We space them @18"oc (6 each on an 8-ft
  wall). The no-pipe gold's detailer used one every 4 ft (4 spreaders, 8
  standees) and drew the standees in #5, not #4.
- Cosmetic: the D89A H=71 row carries c_p=12 while its own gold runs 12 c-bars
  over 8 ft, which is 9" spacing. Notes-only today, worth one glance.

### Slabs: one counting convention, or two?

- **floor() versus floor()+1.** The engine counts mat bars as
  floor(perp/spacing); the 12-sheet flatslab training set confirms that. But
  every real-job pad in the sweep (AT&T pads, SB3153, seamair, the SOG jobs)
  ships floor()+1 per direction, and the corpus even contradicts itself at the
  same numbers (102/12 gives 8 in one gold and 9 in another). Is the field rule
  "round up and add the end bar," and if so, should it be the default or an
  input?
- **Slab-on-grade field defaults.** The real jobs all used 3" cover (now the
  default) and 16-18" spacing (default kept at 12" for now). Confirm what Dane
  quotes as the default SOG mat.
- **Turned-end mat bars on thick pads.** Every thick pad in the corpus hooks or
  turns the mat ends (the AT&T pad's 10" legs, SB3153's turned ends, GMZ's 4"
  hooks). The slab templates emit straight bars only. Worth an input, or a
  Tank/Equipment Pad template (see below)?

### Cages: three constants Dane can settle in one email

- **Spiral finishing turns.** ~~1.5 or 2 each end?~~ **SETTLED 2026-08-15
  (Waldo): 2 each end**, following the note on all 13 school barlists; the
  fesler drawing's 1 1/2 is superseded. Applied to `cage_rules.py`
  (`_SPIRAL_END_TURNS`) and the template default. The spiral LENGTH formula
  (J x pi x OD) is still pending the drawn chart.
- **T13 hook length.** We use 6db (3" on #4); the GMZ sheet says "4in hooks
  folded." Also: does a hooked ring still carry the full 36" lap? GMZ shows
  none.
- **Pier clearances.** ~~Splitting the vert clearance 2" top / 3" bottom
  reproduces every one of Dane's cage vert lengths exactly.~~ **Answered "yes"
  by Waldo 2026-08-15, but NOT applied, because it contradicts the golds.**
  `TestCageVerticals::test_vert_length_gold` pins verts to hole depth − 6"
  (3+3) at 5, 6 and 8 ft against the barlistexpected PDFs; a 2+3 split gives
  depth − 5" and fails all three. Two different conventions are in play here,
  most likely drilled-shaft cages (depth − 6") versus pier cages (depth − 5"),
  and only the default is in question since the inputs already accept either.
  **Needs a follow-up:** which cage family does the 2+3 belong to? Default
  left at 3+3; the hint now documents both.
- **Rectangular tie leg mapping.** The closed stirrup now carries a selectable
  bend type, T1 (diagonal clipped corner) or T2 (small hook tab at the top
  corner), defaulting to T1 per Waldo 2026-07-26. What remains open is the
  per-leg chart mapping: the Caltrans chart puts the four sides in B/C/D/E with
  G as the inner top and A as the tail, whereas we carry the two leg dimensions
  in A and B, the slots the gold barlist was verified against. We did not remap
  them blind because the total stock length is right either way and only the
  column placement is in question. Needs Dane's bend chart.

**Settled 2026-07-26 (no longer open):** the transverse ring choice is correct
as built. Type 3 is the plain lapped ring with no hooks, dimensioned K and O;
type 13 is the hooked form; spiral is the third option. All three are already
selectable with type 3 as the default. The rack brace stays a plain U-bar
(bend type 2). Top and bottom vert clearances, side cover, and the rectangular
cage cover are all inputs.

### G2 expanded, full-height: the 31-sheet sweep

The sweep (T=11 and 12, H from 6' to 20', single-box geometry) exactly
confirmed the gut and T14 notch formulas and the bottom mat, and it exposed
these, tracked here rather than changed blind because the template's wall
schedule is Excel-calibrated for 9" walls:

- **Wall schedule at thick walls.** The whole sweep runs #6 @4.5 verticals and
  #6 @4 full-height horizontals; the engine hardcodes the 9"-wall #5 @5
  schedule (with the below-2-ft zone at #5 @5). The horizontal gap grows with
  height (gold minus engine is +4 bars per direction at H=6 and +20 at H=20).
  Is the schedule keyed to wall thickness, to height, or to the specific job?
- **Three bar families the engine never produces:** the L2-direction outside
  right angles (18 per structure), and both pipe-opening families (4 U-bars +
  8 diagonals for two 24" pipes). The expanded-top template has an RA-L2 rule
  but with a different vertical-leg formula (E+6 versus the sweep's
  ceil(1.5E)).
- **Fencepost conventions.** Gold counts hoops and right angles on the
  exterior-minus-6 dimension; the engine counts on the full exterior and lands
  +1 to +2 high on every sheet. Same class of question as the slab floor()+1.
- **Notch strips.** The sweep's centered grate has a notch strip on both sides
  (gold A/B notch counts are exactly double ours), and its B bars run @12oc,
  not @6oc. For the true D72B expanded geometry (grate at one end) our single
  strip may be right; confirm both cases.
- **Vertical leg constants.** Gold legs are H+15 and H+5; ours are H+16 and
  H+4 (1" off on every sheet, both directions).

### Collar and encasement: the shapes are wrong, not the totals

- **The collar needs a redesign, not a tweak.** Real collars in the corpus are
  3-D blocks: U-bars over the pipe top and bottom, band bars around the barrel,
  and bent longitudinals. The template emits two families of straight bars; on
  the Piru gold that misses 44 of 56 pieces (roughly 79% of the steel), and
  collar.example.pdf (which the rule file's own docstring cites) is not
  reproducible at all. Needs Dane's standard collar detail before rebuilding.
- **Encasement cross-sections are open shapes.** Both encasement golds build
  each station from a straight top bar plus two L-bars (or U pairs), never the
  template's single closed 4-bend hoop, and they buy longitudinals as 20-ft
  stock with 2-ft laps rather than 60-ft bars. Weight lands close; the cut list
  is wrong on every row. What is the standard encasement section decomposition?
- Small: gold hoop count 315 versus our floor() 312 on Route 118 (the same
  end-bar convention question again).

### Catch basin draft: two things before it leaves draft

- **Penetration added bars.** The Yara drawings carry the standard Detail-2
  rule (added bars each way each side = interrupted/2, hooked ends) and the job
  has 8 wall penetrations; the draft has no penetration inputs at all. This is
  the likeliest cause of the 26-39% quantity gap against Dane's sheet on every
  plan group.
- **The four shop groups** (standees, wall spreaders, drain supports, opening
  trim) are deliberately stubbed pending Dane's conventions; his Yara sheet
  ships 120 such bars. Same "shop extras" library that keeps coming up: the
  seamair support pins (mk517, same concept as the retaining wall's T9), the
  SB3153 standees/bury bars/top supports, and every wall template's spreaders.

### Templates the corpus wants and we don't have

- **Concrete header / mow curb.** Both Portola golds are 2 continuous #3 lines
  bought from 20-ft stock plus 6" pins @24oc, and the pin counts land exactly
  on the run lengths. Small template, fully specified by the two golds.
- **Light CIP collector box.** The North Hollywood job (2,070 LF) is a
  rectangular conduit at @12oc duty; Pipe Encasement rejects the length and
  runs about 3.3x under, Box Culvert carries highway-duty rates. Neither fits.
- **Tank / equipment pad.** SB3153-class: double mat with turned ends,
  thickness over 24", anchor-bolt bar groups, side horizontals, standees.
- **Grade-beam mode for the rectangular cage** (seatwall): tie spacing cap
  raised to 24", corner L-bars, lapped stock-length runs, braces optional.

### Gold hygiene (fix the data, not the engine)

- **SB3153's gold.csv is wrong** and should be regenerated from the on-sheet
  Vista cut list: its "34 x mk814" copies the plan label "34 MK 814 AT SIDE"
  while the sheet's own weight math proves 6 bars, and its "8 x mk615"
  contradicts the sheet's 96.
- **The vista 10-ft headwall gold's longitudinal lengths exceed the wall
  itself** (LI 10'-6" and LW/TW 11'-0" on a 10'-0" wall) while every count in
  the same list pins L=120". Reads as detailer padding or carry-over, the same
  pattern already on record for SM3273. Do not tune lengths toward it.
- **G2 sweep anomalies:** h.14.6 mixes T=12 lengths into a T=11 sheet; h.9 and
  h.9.6 split the verticals 43/12 instead of 39/16 (total conserved); h.8.1's
  horizontal count is 2 under its own formula.
- **The Yara CSV stays unscoreable** until Dane corrects it (its README says
  the same).

---

## 2026-07-29: the drainage-inlet family (GT4, GO, GDO, OS, OL, GOL)

Six templates landed over the last week from Dane's barlists and the D72A /
D72D / D72E sheets. Four reproduce his numbers exactly; two are plan-derived
with no barlist behind them at all. The questions below are grouped by how
much they would hurt if the answer is not what we assumed.

### The one that matters most: the OS box height

Dane flagged it himself: "these are funky because the height doesnt correlate
on one side. We should have a question for what is the distance from top of
footing to top of box."

He was right, and the reason is now built into the engine. On his OS sheet the
stated height is 6'-6", but the verticals are 7'-3" and the below-top
horizontals number 18, and **neither of those is reachable from 6'-6"**. Both
come out cleanly if the box measures **7'-6" from top of footing to top of
box** — the vertical is that minus 3" of clear, and the below-top run is
measured down from the top of the box. The extra foot is the gutter
depression the section shows.

So the box height is now a real input, and the height called out on the plan
drives nothing. A test proves the separation: change the stated height alone
and not one bar moves.

**What we need confirmed:** ~~the 7'-6" itself.~~ **Largely resolved
2026-08-15 by the sheet** (see `os_inlet_dane_review.md`). Section A-A puts
the top of box 4" above where H starts and a 10" minimum slab below it, so
the cage is H + 14" and the verticals are H + 9". That reproduces the 7'-3"
vertical and the 18 below-top bars with no invented numbers, and unlike the
7'-6" it tracks H instead of being right at exactly one height. What remains
is a yes/no on the reading, plus whether the below-top run is measured over
that same full cage height and whether the 4" follows the adjacent curb.

### Numbers on his sheets that disagree with his own sheets

These are the cases where following one of Dane's barlists exactly would
contradict another one. We had to pick, and we flagged what we picked.

- **The GDO below-top count.** His GDO sheet prints **14** for both below-top
  rows, which is exactly the GO count, while the same row and his email both
  say the spacing is 6" on center. Over that run, 6" spacing gives **20**, not
  14, and 9" spacing (the GO value) gives 14. Since GDO otherwise reads as the
  GO sheet with the lengths edited, the likely story is that the quantity was
  not updated when the spacing changed. We emit 20 and flag the row. Which is
  right?

- **The bottom-mat counting basis.** The OS sheet needs one counting rule to
  reproduce, and the GO and GDO sheets need a different one. Same detailer,
  same job, same week. Both reproduce their own sheet and neither reproduces
  the other's. One of them is probably habit rather than intent, and it
  decides what happens at any size we have not seen. Which is the house rule?

- **Below-top spacing is a different value on every unit** — 9" on the GO, 6"
  on the GDO, 8" on the OS. Table C backs all three, so this may be entirely
  by design, but it is worth confirming there is no driver we are missing
  (box height? width? load?).

### The GT4 curb vert

Dane gave the shape directly: a 1'-1" leg sitting in the curb and a 2'-0" tail
standing vertically. Waldo then corrected the A dimension: it should be wall
thickness plus 10" or 11", not a large number. It is built at **T + 11"**.

Two things still open. First, **10" or 11"** — both were offered, we run 11.
Second, and more puzzling, **Dane's 1'-1" does not equal T + 10 or T + 11 at
any wall thickness the GT4 runs** (at 8" walls those give 1'-6" and 1'-7").
His figure and the wall-thickness rule disagree, so either the 1'-1" was
measured on a different thickness or one of the two supersedes the other.

### The two templates with no barlist at all

**OL and GOL are plan-derived.** Every row is read off the D72A sheet plus
Table C; nothing is confirmed against a hand barlist. The GT4 precedent is not
encouraging here — it was built the same way, and the first detail Dane looked
at was wrong. Every row carries a review flag and a test fails if any row
loses it.

The weakest part is the **extension**. The plan marks its depth "Var" with a
2'-0" minimum and a 10% minimum slope, which means the channel is really a
sloping trough whose bars change length along its run. We did not invent a
slope model. The depth is an input, held constant. That is almost certainly
not how it gets detailed, and it is the first thing to fix when a barlist
arrives.

Also unconfirmed on these two:

- The **GOL box footprint**. We read it as 3'-0" by 2'-11 3/8", the second
  figure being the Type 24 grate bay the rest of the G family uses. It is
  consistent with the section dimensions but not stated outright.
- **Which wall thickness governs.** The sheet annotates it by extension length
  (6" at 7 feet, 9" above), while Table C sets it by height. Where the two
  disagree the app warns rather than silently picking.
- **The extension bar counts and the 15" lap** into the box come straight from
  the plan's spacings and Note 5, but no barlist confirms the resulting
  quantities.

**A barlist for either unit, at any length, would settle most of this.**

### Smaller items

- **Neither the GO/GDO nor the OS barlist includes any curb or dike steel**,
  though every one of those sections shows an adjacent curb or dike. Confirm
  nothing is expected there.
- **Above 8 feet.** Dane confirmed the GO and GDO can go taller but specified
  the schedule only at 8 feet and below. The templates allow it and warn. What
  changes on a taller inlet?
- **The vertical extension of 5"** on the GO and GDO comes from a single
  height, the same way every other extension in this family does.

### Cages, from the same stretch of work

- **The Z-bar rack brace needs a worked example.** It is built as an optional
  brace shape alongside the gold-verified U-bar, which remains the default.
  The 45-degree relationship is implemented, but the step is a fraction of a
  height and neither the fraction (0.25 or 0.33) nor which height it refers to
  was pinned down. On the rectangular cage the current guess produces a
  degenerate bar — the diagonal comes out longer than the brace itself — which
  suggests the brace runs along the cage length rather than across its width,
  making it a different bar orientation entirely rather than just different
  numbers. It warns instead of emitting nonsense. One brace with real
  dimensions would settle it.
- **The closed tie's leg mapping.** The tie now carries a T1 or T2 bend type,
  defaulting to T1. What is still open is which chart column each dimension
  belongs in: the standard puts the four sides in B/C/D/E with G as the inner
  top and A as the tail, whereas we carry the two leg dimensions in A and B,
  the slots the gold barlist was verified against. The total length is right
  either way; only the column placement is in question.
- **Settled, no longer open:** spiral finishing turns are 1.5 at each end
  (Waldo, "just do 1.5 to be exact"), the ring types and the plain U-bar brace
  are correct as built, and the ring inside diameter is the outside diameter
  less twice the bar diameter, where the bar diameter is the bar number over
  eight.

---

## 2026-07-29b: what the Caltrans sheets themselves answered

Before asking Dane anything, we checked the open questions against the plan
book. Sheet **D72G (CIP Drainage Inlet Tables)** and **D78A (Gutter
Depressions)** between them closed several items and refuted one of our own
conclusions.

### Closed — no need to ask Dane

- **Curb steel on the O-family.** Table D on D72G lists the curb type included
  in the tabulated quantities, and OS, OL, GOL, GO and GDO all show a dash.
  The plan quantities include **no curb steel** for any of them. That settles
  the recurring worry that Dane's barlists were missing curb bars: they are
  not, the units genuinely carry none. Now guarded by a test so nobody
  "fixes" it later.
- **What changes above 8 feet.** Table C's second band answers it directly:
  the wall goes to 11" thick and the spacings tighten. Those values were
  already stored; we just did not realise they were the answer.
- **Which types cap at 6'-6".** D72G Note 2 plus the "SEE NOTE 2" entries mark
  G1, G3, G5, G6, GT1 and GT3 as capped, matching what the templates enforce.
- **The OL and GOL discrete lengths.** Tables A and B list OL7, OL10, OL14,
  OL21, GOL7 and GOL10 as separate types with their own quantities, which
  independently confirms the discrete-length design.
- **GT4's curb type.** Table D gives GT3 and GT4 the same curb (A2-8),
  supporting GT4 borrowing GT3's curb treatment.

### Refuted — a correction to our own reasoning

**The OS box height is not explained by the gutter depression.** The earlier
write-up said the extra foot between H and the box height was the variable
gutter depression. D78A Note 1 puts the depression at 1¼" on shoulder and
1½" to 3" in city street gutter. Inches, not a foot.

So the 7'-6" default still reproduces Dane's sheet exactly, but it now has
**no plan justification at all** — it is pure curve-fit, and at least two
other models fit the same single sheet. This makes confirming it more urgent,
not less. Details in `os_inlet_dane_review.md`.

### New capability — an independent check on bar counts

**Table B on D72G tabulates total reinforcement weight per structure**, as a
base pounds at 3'-0" plus an amount per additional foot. That is the first
check we have ever had on inlet bar counts that does not come from either
Dane's barlists or our own formulas. It is now stored in
`web/caltrans_tables.py` with a test that fails if any inlet drifts grossly
off it.

The sheet calls its own numbers approximate and excludes pipe openings, floor
alternatives and curb type, so small differences are meaningless. Where we
land at H=6'-6" (ours ÷ table):

| Type | Ratio | Reading |
|---|---|---|
| GO | 1.04 | on the money |
| OS | 1.09 | fine |
| GDO | 0.88 | fine |
| GOL | 0.88 | fine (plan-derived, so reassuring) |
| G1 | 1.15 | matches the already-known "G1 sits ~16% over Table B" |
| OL | 1.16 | fine (plan-derived) |
| **GT1** | **1.25** | **heavy** |
| **GT3** | **1.21** | **heavy** |
| **GT2** | **0.79** | **light** |
| **GT4** | **0.82** | **light** |

The GT family is the only one that misbehaves, and it splits cleanly by wall
thickness: the 6" units run heavy, the 8" units run light. Two of those
templates reproduce Dane's barlists exactly, so this is not a transcription
error — it means either his detailing is heavier than the plan allows for, or
one of our pinned curb quantities is wrong.

This lines up with an existing suspicion. **GT1's 50 curb verticals** have
always been unexplainable — no perimeter or spacing formula produces 50, and
the note in `gt_inlet_dane_review.md` asks whether it double-counts faces.
GT1 running 25% heavy is exactly what an over-counted curb would look like.
Conversely GT2's pinned 16 curb bars may be too few.

**Worth asking Dane:** are the GT1 curb verticals really 50, and the GT2 curb
bars really 16? The plan's own weight table disagrees with both, in opposite
directions.

### 2026-07-31 follow-up: the G-inlet sheets (D72B, D72C, D72F)

A second mining pass over the G-family sheets closed more items:

- **The heavier top and bottom steel on the G1/G3/G5 is the plan's own
  detailing, not Dane's.** The D72B sections print "#4 @ 6 all around, top
  2'-0" min" and "#4 @ 9" for the bottom mat directly on the drawings; the
  table's lighter #3@6 covers only the wall band between them. The old
  "G1 sits 16% over Table B, confirm it's not a transcription slip" question
  is closed — it was never an upgrade.
- **The G3 curb height is officially variable.** The sheets say the curb
  face matches the adjacent curb type and varies with the local depression.
  Our H + 15" curb-side vertical is therefore a fit to one adjacent curb
  (Type A), and the eventual fix is a curb-type input, not a better
  constant. Still needs Dane for the specific dimensions per curb type.
- **A head start on G4 and G6, for when their barlists arrive.** D72C states
  G4 is G2 plus a curb and sloped grate (and takes either grate type where
  G2 takes only Type 24), so the G4 rebuild should reuse the G2 model. D72B
  draws the complete G6 cage in Section E-E, and its Table 1 sets T = 12"
  whenever an expanded-type leg exceeds 2'-10".
- **Cover and pipe-opening conventions confirmed** by the general notes
  sheet: 3" clear at the bottom slab interior, 2" at the top slab exterior,
  bars centered in the wall; pipe openings get half the interrupted mains
  each side plus 4 diagonals at 42" and larger — the same convention family
  the L-headwall and G2 pipe rules already use.

**And one for the OS:** the same notes sheet defines H as stopping at the
*undepressed gutter grade at the curb face*. The box continues above that,
through the adjacent curb to the cover. An 8" curb plus the 4" rim the
sections show lands the top of box exactly 12" above H — the first candidate
for the OS box-height foot that has a plan story behind it, and it predicts
the delta should track the adjacent curb type.

> **Superseded 2026-08-15.** Reading D72A Section A-A's actual dimension
> chain off the vector PDF beats this. The 4" sits directly above where H
> starts and the sheet's own "10" Min SLAB THICKNESS" sits below where H
> ends, so the cage is H + 4" + 10" = H + 14" with no curb term at all. The
> curb-height theory needed the curb to supply 8" that the slab in fact
> supplies. Both land near a foot at H=6'-6", which is why the earlier
> reading looked plausible. Details in `os_inlet_dane_review.md`.

---

## 2026-08-12: bend-type dimension letters

The barlist rows now expand to a large bend diagram with each leg's dimension
letter drawn beside it. Building that meant checking, leg by leg, what every
shape's letters actually mean against the SCS "Typical Bar Bends" chart
(`VistaProgram/data/standards/scan_20260131.pdf`), which is the same chart
`vistadetail/engine/bend_types.py` was built from. Doing that comparison
across all 28 templates surfaced the following.

**Already fixed, no answer needed.** The four G2 templates put the second leg
of every U bar in the C column. Bend type 2 defines A, B and G, and has no C at
all; every other template in the system already used G. Corrected at 20 places,
and the value now lands in the G column of the CSV, XML and aSa shop exports.
Anything a customer exported before 2026-08-12 has that dimension under C, so a
G2 barlist sent earlier will not line up column-for-column with a fresh one.

**Two things we thought were problems and are not.** Worth recording so nobody
re-opens them. The headwall CB bar prints B, C and D, which is correct for type
11 (D is the long bottom run on the chart, and A there is only a small hook).
The G5 curb splice dowels are still emitted as before; only the plan-view label
changed, so removing the "spliced dowels" caption from the drawing did not
touch the barlist.

**And one answered on the spot.** We had asked whether our "S6" hoop was really
the chart's S6, since the chart's S6 is an open-top stirrup and ours is a closed
rectangular hoop with a lap leg. Waldo confirmed on 2026-08-16 that S6 is
correct as we use it: the bar fills exactly A, B, C, D and G, which is what
`bend_types.py` defines S6 as, and `s6.png` draws that bar. Question withdrawn,
no change made.

**The two questions still open for Dane** (the hoop lap sitting in K, and which
letter set governs a type 13 drawing) are written up in `QUESTIONS_FOR_DANE.md`
under "Bend chart and dimension letters". They live there rather than here so
there is one outward ask to send him, not two versions to keep in step.

### Not for Dane: three shapes still without a proper drawing

This shrank a long way once the expanded row started using artwork we already
had. A row now draws, in order of preference: the bar-bend chart figure for its
bend type (`static/shapes/Type<N>.png`, which carries its own letters), then our
own geometry where the letters have been reconciled leg by leg, then the shape's
uploaded artwork (`s6.png`, `t14.png`, `Cbar.png`, already driving the Type
column).

Sweeping every template, only three combinations still fall through to bare
unlettered geometry:

| Shape | Bend | Why it falls through |
|---|---|---|
| `Rect` | T1 | letter type, so no `Type<N>.png`, and no uploaded art |
| `Rng` | T3 | same. The `Rng`/10 ring is fine, it picks up `Type10.png` |
| `S` | 27 | no `Type27.png`; `_PNG_ALIAS` points "S" at a `Standees.png` that is not in the repo |

The cheapest fix for each is to drop a file into `static/shapes/`: `Type27.png`
for the standee, or shape-named art for `Rect` and the T3 ring. Both are picked
up on the next deploy with no code change. Redrawing geometry and adding the
name to `LETTERED_SHAPES` in `web/shapes.py` is still an option, but it is now
the more expensive path.

---

## A note on how these are handled

By deliberate convention, none of the above appears as a runtime warning in the
app. Estimators see clean output. The uncertainty lives in these documents, and
in the yellow review flags on individual rows where a specific bar rests on a
specific assumption. When Dane confirms something, we replace the guess with
the verified rule and the flag comes off.

The tradeoff is that this file has to stay current, because it's the only place
the full picture exists.
