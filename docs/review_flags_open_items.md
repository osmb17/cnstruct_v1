# Review Flags — Open Items for Dane

Every yellow row in a CNSTRUCT barlist carries a `review_flag`: the quantity or
length is our best value, but it rests on an assumption or a formula Dane has not
signed off on yet. This file is the single place those questions live, written so
they can be dropped into an email to Dane as-is.

For each item: **where it shows up**, **what CNSTRUCT does today**, and **the
question**. Standard-plan references are in parentheses.

Last compiled: 2026-07-18. Source of truth is the `review_flag=` text in the rule
files under `vistadetail/engine/rules/`; update both together.

> **Naming convention (Waldo, 2026-07-31):** customer-facing output — the
> Notes and Review columns on the barlist — must NOT carry Dane's name. Flag
> and note text in the rules says "pending review" / "pending confirmation" /
> "the reference sheet" instead. His name stays in these docs, the code
> comments, and the reasoning-log details, which is where the provenance
> belongs. A generation-time sweep in the session of 2026-07-31 verified all
> 32 templates emit no "Dane" in notes, review_flag, or ref fields.

---

## How to read this

- Flag text is what the estimator sees on the yellow row.
- "Assumption" = the rule made a defensible engineering guess to produce a number.
- Answering a question lets us replace the guess with a verified rule and drop the
  yellow highlight for that bar.

---

## 1. Circular Cage (drilled-shaft-style cage)

**Spiral turns / length**
- Today: spiral pitch drives the turns; we add 1.5 finishing turns at each end.
- Question: On a circular cage, how many finishing (flat) turns do you detail at
  each end of the spiral, and how do you compute total spiral bar length — is
  1.5 turns each end correct, or do you use a fixed lap/anchorage length instead?

**T13 hoop hook dimensions**
- Today: T13 hoops use a 6·db seismic hook; exact leg dims are assumed.
- Question: For the T13 tie/hoop, can you send the drawn bend chart (hook leg
  lengths and included angle)? We are using a 6·db seismic hook and want to match
  your dimensions exactly.

**Rack brace (shipping/handling brace)**
- Today: brace top = OD − 1", brace legs = 12", generalized from the 3-ft-hole
  gold barlists.
- Question: How do you size the rack/shipping brace across shaft diameters? We
  generalized top = (hole OD − 1") and 12" legs from the 3-ft-hole jobs — does
  that hold for larger diameters, or does the brace geometry change?

---

## 2. Rectangular Cage

**Rack brace**
- Today: brace top = W + 3", legs = tie-leg length, generalized from a single
  gold barlist.
- Question: Same brace question for the rectangular cage — we have only one gold
  example (top = width + 3", legs = tie-leg length). Does that scale to other
  cage sizes?

---

## 3. Catch Basin  *(entire template is DRAFT — convention unconfirmed)*

Every catch-basin bar is flagged; we have no verified gold barlist yet.
- A1: quantity rule, and the A3 hook return.
- A2: quantity and leg length, plus the A3 hook return.
- A4: count rule and leg length.
- A5: row count, and the A3 corner return.
- Question: Can you send one worked catch-basin barlist (any size) so we can lock
  the A1–A5 bar conventions? Specifically: how A1/A2 quantities are set, the A3
  hook/corner returns, the A4 count rule, and how A5 rows are counted.

---

## 4. G2 Expanded Inlet  *(calibrated to your 7-9-26 redraft — verify next size up)*

**A / B bars**
- Today: single-row model, B-bar quantity paired to A per your 7-9-26 redraft.
- Question: The A/B bar model and the "B pairs A" quantity match your 7-9-26
  redraft at that size. Does the same rule hold one grate size larger?

**Expanded-top right-angle (RA) bars**
- Today: RA count uses fenceposts + 2, calibrated to the 7-9-26 redraft.
- Question: Same question for the expanded-top right-angle bars — does the
  "fencepost + 2" count carry to the next size?

**Expanded-top vertical bars**
- Today: vertical quantity uses fenceposts, calibrated to the 7-9-26 redraft.
- Question: And the expanded-top vertical count — verify at the next size.

**T14 notched hoop leg breakdown**
- Today: total length is confirmed; the A–G leg split is left to shop drawings.
- Question: For the T14 notched hoop, can you confirm the A–G leg breakdown
  against the Vista T14 bend chart? Total length matches; we just want the per-leg
  dims for the detail.

---

## 5. G1 / G3 / G5 Inlets (D72B)  *(rebuilt to your 7-16-26 barlists — verify at a second size)*

Every quantity and length matches your G1/G3/G5 sheets **exactly at H=6'-6",
T=6"** — the one config you sent. These questions are all about how the counts
scale to other heights and wall thicknesses, since each rule rests on that
single data point.

**A second height would settle most of these at once**
- Today: all count rules are calibrated to the one config you sent.
- Question: Could you send one G1/G3/G5 barlist at a different height (say 4' or
  5')? It would confirm or correct every scaling rule below in one shot.

**Below-top horizontal course count**
- Today: `floor((H − 24")/6") + 2` per wall → 11 courses at H = 6'-6".
- Question: Does the "+2" hold at shorter heights, or is it a straight floor?

**Perimeter vertical count**
- Today: `round(perimeter/6") + 2` → 26 verticals at T = 6".
- Question: Confirm the "+2" (corner closure) and that it grows with wall
  thickness (27 at T = 8", 29 at T = 10").

**G3 non-curb vertical count**
- Today: all-around count − 4 → 22 at nominal.
- Question: Confirm the "−4" on the curb side.

**Curb quantities (G3 & G5)**
- Today: G3 curb-side verticals = 10 and G5 splice dowels = 10 (`floor(L/6")+3`);
  #4 horizontal in curb = 4 fixed.
- Question: Do these scale with H or T, or are they always these counts?

**Curb-side vertical length (G3)**
- Today: H + 15" → 7'-9" at H = 6'-6" (curb adds ~1'-0" plus bevel).
- Question: Confirm the added height and the bevel/cut allowance.

**G5 splice-dowel bend type**
- Today: 4-leg offset dowel — shape "S", A = 2'-6", B = 0'-6", C = 0'-1½",
  D = 0'-6" — with the bend-type number left blank (your circled symbol didn't
  scan legibly).
- Question: What is the Caltrans bend-type number for that curb splice dowel?

**#4 top/bottom upgrade — RESOLVED 2026-07-31 by the D72B sections.**
- Sections A-A, D-D and E-E on D72B print "#4 @ 6 ALL AROUND TOP 2'-0" Min"
  and "#4 @ 9" for the bottom mat directly on the drawing. The heavier
  top-2ft and bottom-mat steel is the PLAN'S detailing, not a Dane upgrade —
  Table C's #3@6 covers only the wall band between them. No question left;
  the ~16% over Table B is by design (Table B's own Note 3 calls its numbers
  approximate). Dropped from the ask-Dane list.

**G2 / G4 / G6 barlists**
- Today: G2/G4 stay on the legacy variable-length model; G6 is *not* folded into
  G1 (Table D shows it carries a partial "½E" curb, so its cage likely differs).
- Question: Barlists for G2, G4, and G6 when you have them.

---

## 6. Box Culvert (single)

**WS1 wall bar spacing**
- Today: ~7" OC, taken from the L = 20' case.
- Question: WS1 comes out to about 7" OC at L = 20'. Is the spacing the same at
  other barrel lengths, or does it change with span/length?

**Cast-in-place end elevation bars**
- Today: leg dimension and bar count flagged.
- Question: Can you confirm the end-wall bar leg dimension and count against the
  D82 CAST-IN-PLACE END ELEVATION?

---

## 7. Double Box Culvert

**DI2 invert distribution bars**
- Today: invert i-bar count mirrors the roof (DI1).
- Question: We mirror the invert distribution-bar count from the roof. Does D81
  use the same count in the invert, or a different one?

---

## 8. Junction Structure

**Right-angle bars at large openings (D ≥ 5'-0")**
- Today: leg_b = max(D/4, 12"), 4 bars per corner.
- Question: For openings 5'-0" and larger, we add right-angle corner bars with
  leg_b = max(D/4, 12") and 4 per opening. Can you confirm the leg length and the
  4-per-corner count against the D91 large-opening detail?

---

## 9. Box Culvert Wingwall (Types A–E, D84/D85)

**K dimension (battered / sloped leg)**
- Today: B/K plan-verified for Case 1 at 4'/6'/12'; 8'/10', H ≥ 12' cutoff, and
  Cases 2/3 are pending.
- Question: We have the B/K dimension verified for Case 1 at 4', 6', and 12'
  wall heights. Can you confirm B/K for 8' and 10', for the H ≥ 12' cutoff case,
  and for Load Cases 2 and 3?

**Splice tiers**
- Today: splice tier length and lap position pending.
- Question: Can you confirm the splice tier lengths and where the laps fall
  (which bars lap at which height)?

**T9 support pins**
- Today: size assumed #5.
- Question: Are the T9 support pins #5? We assumed so.

**Top hoop depth (parapet)**
- Today: assumed 12" depth, parapet per D82 Note 3.
- Question: Is the top hoop depth 12" at the parapet, per D82 Note 3?

**Step-cut length (stepped footing)**
- Today: risers ≤ 18", 1.5:1 slope.
- Question: For the stepped footing, we cut steps at risers ≤ 18" on a 1.5:1
  slope. Does that match your step layout?

**L-bar diagonal length**
- Today: derived from slope geometry.
- Question: The L-bar diagonal length is computed from the slope geometry — can
  you verify against a detailed job?

**Cutoff 2-#4 bars**
- Today: leg dims and run length assumed.
- Question: Can you confirm the leg dimensions and run length of the 2-#4 cutoff
  bars?

**Cutoff wall bars**
- Today: flagged against D85 / footing step.
- Question: Can you verify the cutoff-wall bars against D85 and the footing step?

---

## 10. Retaining Wall Type 1 (B3-1A/B/C, 2025)

**Stem splice tiers**
- Today: splice tier length and lap position pending.
- Question: Same splice question as the wingwall — confirm tier lengths and lap
  positions for the RW Type 1 stem.

**Stem front-face verticals**
- Today: spec/anchorage per the 2025 section; B/C band unconfirmed for Cases 2/3.
- Question: Can you confirm the front-face vertical spec and anchorage per the
  2025 section? The B/C height band is unconfirmed for the non-Case-1 loads.

**Footing mat band**
- Today: modeled per the 2025 section callouts.
- Question: We model the toe/heel footing mat from the 2025 section callouts —
  can you verify the band layout?

**Footing longitudinal bars**
- Today: count based on @S spacing.
- Question: Can you confirm the footing longitudinal bar count basis (@S)?

**T9 support pins**
- Today: size assumed #5.
- Question: Are the RW Type 1 T9 support pins #5?

**Shear key (optional)**
- Today: key depth per the 2025 section band.
- Question: When a shear key is used, is the depth per the 2025 section band, or
  is it project-geotech-driven?

**Expansion-joint e-bars**
- Today: joint spacing assumed 30' OC.
- Question: We assume expansion joints at 30' OC (B0-3) to place the e-bars. Is
  30' the right default, or should it come from the project joint layout?

---

## Automatic flags (not template questions)

These two are generated by the engine, not by a specific rule assumption:

- **`bend-dim mismatch: …`** — the bend-dimension gate found a leg value in a
  column that is invalid for that bar's bend type (`calculator.py`). This is an
  internal data-quality flag; if you see it, a leg dimension was written to the
  wrong slot. It is a bug to fix in the rule, not a question for Dane.
- **`GOLD OVERRIDE`** — the row was replaced by a hand-verified gold value
  (`gold_overrides.py`). Informational; no action needed.
