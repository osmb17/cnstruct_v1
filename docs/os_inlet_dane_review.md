# OS Opening Inlet — Dane Review Tracker

Source of truth: Dane Rios's hand barlist emailed **2026-07-27** (Job 1679817,
For: Greg Flores, dated 7-17-26). Dane: "these are funky because the height
doesnt correlate on one side. We should have a question for what is the
distance from top of footing to top of box."

Standard sheet: **D72A** "CIP DRAINAGE INLETS - TYPES OS, OL AND GOL" (2025
book, PDF page 228). Precast twins on D73A. **OL and GOL are not built.**

> **The sheet is titled "GDO" in error.** It was copied from the GDO sheet;
> the plan view reads TYPE OS and Dane's email says OS. The real GDO is a
> different structure on a different sheet (D72E, 4'-9" interior). The two
> templates are kept distinct and a test (`test_os_is_not_gdo`) pins their
> bottom-mat spans apart so the mix-up cannot recur.

The barlist reproduces **exactly, every row**, at H=6'-6", box height 7'-6",
T=6". Locked by `TestOSInletDaneBarlist`.

## The height quirk — what "doesn't correlate"

The stated **H does not drive the cage.** On Dane's sheet H = 6'-6", yet the
verticals are 7'-3" and the below-top horizontals count 18. Neither is
reachable from H:

| | from H = 6'-6" | from box height 7'-6" | Dane |
|---|---|---|---|
| Vertical leg | 78 + 5 = 6'-11" | 90 − 3 clear = **7'-3"** | 7'-3" |
| Below-top qty | floor(54/8)+1 = 7 → 14 | floor(66/8)+1 = 9 → **18** | 18 |

Both fall out of a box measured **top of footing to top of box = 7'-6"**,
a foot taller than H.

> **Correction 2026-07-29.** That extra foot was originally attributed to the
> variable gutter depression. **That explanation is wrong.** Standard Plan
> D78A (Gutter Depressions) Note 1 puts the depression at **1¼" on shoulder
> and 1½" to 3" in city street gutter** — inches, not a foot. So the 7'-6"
> reproduces Dane's numbers but currently has **no plan justification behind
> it at all**. It is pure curve-fit. Treat it as weaker evidence than the
> original write-up implied.
>
> Other fits exist. A box height of 7'-4" (H plus the 10" minimum floor slab,
> i.e. measuring from the underside of the slab) also yields 18 below-top
> bars, and would give the 7'-3" vertical if the top clear were 1" rather
> than 3". That form at least has a physical story. Alternatively the
> verticals may simply be H + 9" with the below-top count following a
> different rule entirely — `floor(H / spacing)` with no fencepost also gives
> 9 courses, though it disagrees with the GO/GDO counting basis.
>
> Three different models reproduce the one sheet we have. Only Dane, or a
> second OS at another height, can separate them.

> **Candidate explanation 2026-07-31, from D72F General Note 1.** The notes
> sheet defines H for the whole CIP inlet family: *"H is measured from top of
> bottom slab to the normal gutter grade line **undepressed at the curb
> face**."* So H stops at street grade by definition — but the OS box keeps
> going, up through the adjacent curb to the cover. The section's top region
> carries a 4" dimension, and the adjacent curb is Type A or B (8" face on an
> A2-8, the same curb Table D assigns the GT3/GT4). An 8" curb plus the 4"
> rim puts the top of box exactly 12" above H: 6'-6" + 8" + 4" = **7'-6"**.
>
> This is the first fit with a plan story behind it, and it predicts
> something testable: the box-height delta should TRACK THE ADJACENT CURB
> (a 6" curb would give 7'-4"), which is also exactly the shape of Dane's
> own question. Still unconfirmed — but when asking him, phrase it as "is
> the top of box at top of curb + rim?" rather than "is 7'-6" right?"

So `box_height_ft` is a **real input**, defaulting to 7'-6". H stays a
separate input because it is what the plan calls out, but no bar depends on
it. `test_box_height_drives_cage_not_h` proves it: varying H alone changes
nothing, varying the box height moves the verticals and the below-top count.

## Model on record

- Fixed interior **3'-0" (width) × 3'-6" (length)**, Type A or B adjacent curb.
- Bar lengths = interior + 2T − 6" (3" clear each end) — the same form the GT
  and GO/GDO families confirmed. At T=6": 3'-6" and 4'-0", matching his sheet.
- Bottom mat #5 @6oc, each direction counted from the **perpendicular
  interior**: floor(interior/spacing) + 1 → 8 and 7.
- Verticals #4 @6oc all around, L-bar, 1'-0" foot, leg = box height − 3" clear,
  qty = round(perimeter/6") + 2 = 32.
- Horizontals in two tiers: #5 @6oc through the top 2'-0" (8 per direction),
  #4 @8oc below (18 per direction), 1'-0" corner legs throughout.

Marks follow Dane's: verticals 400, top horizontals 501/502, below-top 401/402.

## Open items for Dane

1. **Confirm the 7'-6" box height.** It is *inferred*, not stated — it is the
   value that makes both the 7'-3" vertical and the 18-bar count come out. If
   the real dimension on that job was different, the derivation is wrong even
   though the output matches. This is the single most important thing to
   confirm on this template. Also: is 3" the right clear at the top of the
   vertical, and is the below-top run really measured from the top of the box?

2. **Bottom-mat count basis disagrees with GO/GDO.** OS needs
   `floor(interior/spacing) + 1` (8 and 7). The GO/GDO sheets on the same job
   need `ceil(L_int/spacing) + 2` (11). Same detailer, same week, two
   different bases. One is probably habit rather than intent, and it matters
   at any size we have not seen. Which is the house rule?

3. **Below-top spacing @8oc** is a third value in this family (GO @9oc,
   GDO @6oc, OS @8oc). Is it per-unit by design, or does it follow from
   something else (box height, width, load)?

4. **No curb steel.** The plan shows an adjacent Type A or Type B curb and a
   4" × 1¼" handhole; the barlist lists neither. Confirm nothing is expected.

5. **OL and GOL** share sheet D72A and are not built. Barlists welcome.
