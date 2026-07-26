# Open Questions — Master List

**Compiled 2026-07-24.** This is the single place to see everything CNSTRUCT is
still unsure about, written in plain language rather than code shorthand. It
pulls together the questions scattered across the individual review trackers
(`g_inlet_dane_review.md`, `gt_inlet_dane_review.md`,
`retaining_wall_dane_review.md`, `l_headwall_dane_review.md`,
`review_flags_open_items.md`) so nothing gets lost between files.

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

If we could only ask for three things:

1. A G1, G3, or G5 inlet barlist at a **different height** (say 4 or 5 feet
   instead of the 6'-6" we have). This would confirm or correct nearly every
   scaling rule in the G-inlet family.
2. One **catch basin** barlist of any size. That entire template is currently a
   draft with no verified example behind it at all.
3. The remaining **retaining wall c-bar dimensions** at 8 and 10 feet, and for
   load cases 2 and 3, which are the last gaps in an otherwise plan-verified
   part of the system.

---

## 1. The GT grate-top inlets (GT1, GT2, GT3)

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

**GT4 is still outstanding.** Dane has sent GT1, GT2, and GT3. GT4 was expected
alongside them and hasn't arrived. After GT4, the queue is GO, GDO, OS, OL, and
GOL.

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

## A note on how these are handled

By deliberate convention, none of the above appears as a runtime warning in the
app. Estimators see clean output. The uncertainty lives in these documents, and
in the yellow review flags on individual rows where a specific bar rests on a
specific assumption. When Dane confirms something, we replace the guess with
the verified rule and the flag comes off.

The tradeoff is that this file has to stay current, because it's the only place
the full picture exists.
