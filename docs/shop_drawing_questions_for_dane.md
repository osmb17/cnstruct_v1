# Questions for Dane

These are engineering/detailing questions discovered while standardizing CNSTRUCT
shop drawings.

They are intentionally parked here rather than guessed in code. Nothing in this
list has been resolved by inference from a neighbouring drawing, a similar
template, current engine behaviour, or visual convention. Where a drawing had to
show *something*, it shows the most defensible reading and says so in its own
diagnostics; the barlist was not changed to match.

> **Note on the older list.** `docs/QUESTIONS_FOR_DANE.md` is a separate, active
> document written in shop language and organised around *"which barlist would
> settle the most at once"*. It is not superseded by this file. This one is the
> running register of questions raised by the shop-drawing standardisation work,
> organised by structure. When a question here overlaps one there, the older
> file's phrasing is the one to send.

---

## D89A — Straight Headwall

Raised during the D89A drawing standardisation (typical section, front
elevation, Section A-A, reinforcement modification). All four views are now
visually frozen; these five are the reasons the set is not *engineering*
complete.

### 1. Diagonal bars — missing bar mark

**Affected bar/rule:** none exists. Nothing in `headwall_rules.py` emits it.

**Current CNSTRUCT behaviour:** Standard Plan D89A's REINFORCEMENT MODIFICATION
detail calls for `4-#4 ◇ BARS Ea FACE` around every pipe opening — four bars
forming a diamond tangent to the pipe hoop, adjacent bars meeting at 90°, so
**8 bars per pipe**. The engine's pipe barlist (TF, D1, LI, PH, PO, VW, CB, LW,
TW, WS, ST) contains no such bar. The experimental drawing shows them from the
plan and flags that they have no barlist row.

**Question:**
What bar mark should the 4-#4 diagonal bars use, and what are their cut length
and bend type?

**Why this matters:**
The drawing currently shows reinforcement that cannot be tied to a produced
barlist row. A shop working from the drawing would fabricate bars that the
barlist does not order.

**Relevant view/reference:** D89A sheet (2025 book page 270), REINFORCEMENT
MODIFICATION panel. Drawn in `experiments/draft/out/headwall_reinf_mod.svg`.

**Status:** Pending Dane

---

### 2. PO — pipe opening bars, no confirmed placement

**Affected bar/rule:** `rule_hw_pipe_opening` → mark **PO**

**Current CNSTRUCT behaviour:** the engine emits PO whenever `pipe_qty ≥ 1`:
size from `_PIPE_OPEN_SIZE`, **qty = L in whole feet**, **length = W − 4"** (the
same span as TF and D1, i.e. a footing-width transverse bar). D89A labels no
such bar in any of its four panels. `web/rebar3d.py` places them in the footing
top mat near the pipes, which is a guess by that module, not a plan reading. No
experimental view draws them.

**Question:**
Where exactly should PO be placed in the D89A structure, and which view should
show it? Is the length really the footing width (W − 4"), or should a
pipe-opening bar be a *wall* bar whose length relates to the opening?

**Why this matters:**
CNSTRUCT should not invent a drawing placement for an engine-produced bar. Right
now PO is ordered and cut but appears on no drawing, so nobody is told where to
put it.

**Relevant view/reference:** `rule_hw_pipe_opening` in
`vistadetail/engine/rules/headwall_rules.py`; `_headwall_geometry` in
`web/rebar3d.py`.

**Status:** Pending Dane

---

### 3. CB — the 13" B leg does not fit the wall

**Affected bar/rule:** `rule_hw_c_bars` → mark **CB**, Caltrans bend type 11

**Current CNSTRUCT behaviour:** the rule sets `B = T + 3`. For the common
T = 10" wall that is a **13" leg in a 10" wall**, so the leg cannot lie inside
the concrete. The traced D89A typical section shows no top leg on the C-bar at
all. The experimental drawing therefore omits it and records the omission; the
scheduled length is untouched.

The other two CB dimensions do reconcile cleanly, which is what makes this one
stand out:
- `D` (body) = `ceil((H+9)/2)*2` = exactly top-of-wall-minus-cover down to
  top-of-footing
- `C` = 15" (1'-3") runs into the footing off the R=9" bend

**Question:**
Is CB's B leg definitely 13" (T + 3) for a T = 10" D89A wall? If so, where does
it go — over the top of the wall and down the far face, a hook, or something
else? If not, what is the correct dimension?

**Why this matters:**
We want the fabrication dimension confirmed before treating it as frozen. A leg
that is numerically right but has nowhere to sit is either a drawing gap or a
rule error, and we should not choose which.

**Relevant view/reference:** `rule_hw_c_bars`; D89A TYPICAL SECTION;
`static/diagrams/TypicalSectiond89a.png`.

**Status:** Pending Dane

---

### 4. VW hook orientation

**Affected bar/rule:** `rule_hw_vert_wall` → mark **VW**

**Current CNSTRUCT behaviour:** length is `H + F + 7`, and the "+7" has been
read three different ways in this codebase:
- `web/rebar3d.py` hooks it at the **top**, turning toward the heel
- the first two experimental drawing passes hooked it at the **bottom**
- the current drawing has it **straight**, because once the wall is drawn at its
  true H1 height the arithmetic closes exactly:
  `H + F + 7 = (F + H1) − 3" bottom cover − 2" top cover`, to the inch

The D89A typical section shows the stem verticals running plain to the top of
wall, with no hook drawn at either end.

**Question:**
Is VW a straight bar, or does the "+7" represent a hook? If it is a hook, which
end, and which way does it turn relative to the exposed and earth faces?

**Why this matters:**
The bar geometry can be numerically correct while still being fabricated in the
wrong shape. A straight 6'-7" bar and a 6'-0" bar with a 7" hook have the same
schedule length and are not interchangeable in the field.

**Relevant view/reference:** `rule_hw_vert_wall`; D89A TYPICAL SECTION and
SECTION A-A.

**Status:** Pending Dane

---

### 5. Narrow D89B — two bars do not fit the footing

**Affected bars/rules:** `rule_hw_c_bars` (CB) and `rule_hw_standees` (ST)

**Current CNSTRUCT behaviour:** on the narrow D89B rows the scheduled geometry
exceeds the concrete. At L = 5'-0", H = 2'-9", D89B (W = 27" footing):

| Bar | Scheduled | Available at 2" cover | Overrun |
|---|---|---|---|
| CB, C leg | 1'-3" from the body | reaches the toe end | **3.25"** past the concrete |
| ST, 2B + D | 41" wide | 23" | **18"** wider than the footing |

The experimental drawing clips both to the pour and reports the shortfall. The
barlist is unchanged, so the shop still cuts the scheduled length.

**Question:**
For the narrow D89B cases, what is the intended treatment when the standard
detail no longer fits? Should the bar
- clip / change geometry,
- follow a different detailing rule,
- change spacing or count,
- or follow another standard sheet?

**Why this matters:**
This is an engineering rule question, not a drawing-layout problem. Today the
program orders a bar longer than the concrete it goes into, and the drawing
quietly shortens it. One of those two is wrong and we should not pick.

**Relevant view/reference:** `_D89B_ROWS` in `headwall_rules.py`;
`experiments/draft/out/headwall_section_small.svg`.

**Status:** Pending Dane

---

## G Inlets

Raised during the G-inlet audit and the first representative drawing pass
(G2 Inlet, plan + Section C-C). Presentation problems found in the same pass
were fixed in drawing code and are not listed here.

### G2 Inlet — H3/H4 "below top 2'-0"" horizontals: count does not match the stated spacing

**Affected bar/rule:** `rule_g2_horizontals` → marks **H3** (Y) and **H4** (X)

**Current CNSTRUCT behaviour:** the count is an Excel match,
`ceil((H − 14) / 5) × 2`. The bar note says `@5oc`. At H = 4'-0" that gives
**7 bars per wall over the 24" below-zone**, which is roughly 3 1/2" oc, not
5" oc. At H = 8'-0" it gives 17 per wall over 72", about 4 1/2" oc. The rule
states the count only; nothing states where the rows sit. The drawing spreads
them evenly and says so.

**Question:**
What is the actual layout of the horizontals below the top 2'-0" zone? Is it a
true 5" oc from a fixed datum (and if so, from where — the slab, the top zone,
or the 14" the formula names), or is the Excel count the truth and the spacing
note approximate?

**Why this matters:**
A shop places these off the drawing. Right now the barlist count and the
spacing note on the same bar cannot both be right, and the drawing has to
choose one to show.

**Relevant view/reference:** D72B SECTION C-C ("WALL Reinf, SEE TABLE C");
`experiments/draft/out/g2/g2_section_cc_default.svg`.

**Status:** Pending Dane

---

### G2 Inlet — V1/V2 vertical legs outrun the wall

**Affected bar/rule:** `rule_g2_verticals` → **V1** (leg b = H + 15", "top 10"
field-bent over to carry the deck") and **V2** (leg b = H + 5", "no top bend")

**Current CNSTRUCT behaviour:** with the 12" tail on the bottom mat, V1's leg
reaches about 11" above the top-of-wall cover line and V2's about 1 1/4" above
it, at every H. The V1 excess is explained by the field bend over the deck;
the V2 excess is the "+5" for development" the geometry rule adds, and nothing
says where those 5" go. The drawing stops both at the cover line and reports
the overrun; the barlist is unchanged.

**Question:**
For V2, is the +5" meant to be embedment below the top of slab (bar starts
lower), a projection above the wall into the grate frame, or something else?
For V1, is the field-bent 10" horizontal in the deck, and at what level?

**Why this matters:**
Same shape length, different placements. The drawing cannot show the bend
without knowing which concrete it lies in, and the deck is not modelled.

**Relevant view/reference:** D72B SECTION C-C and H-H; `rule_g2_verticals`.

**Status:** Pending Dane. _G2 Top note (2026-09-12): the Top's verticals are
also H + 1'-0" and also outrun the extension, by exactly 14" = (H+12) − (H−2)
in every case. The deck is now modelled there (12", from D72B H-H) and the
overrun is still 14" if H includes the deck, 2" if it does not. Same
question; the Top did not resolve it._

---

### G2 Inlet — inputs below the D72B minimum are accepted

**Affected rule:** `rule_g2_geometry`; template input `x_dim_ft` (min 2.5 ft)

**Current CNSTRUCT behaviour:** D72B sets the X interior at **2'-11 3/8" Min**
(or pipe penetration + 3"). With T = 9" that is an exterior minimum of about
4'-5 3/8". The template accepts X down to 2'-6" exterior. At X = 3'-0" the
interior is 18", the Type 24 grate (24") does not fit (L1 = −6"), and the
engine still produces a full barlist and prices the full grate deduction. At
H = 2'-0" the A/B, right-angle and hoop rules emit nothing.

**Question:**
Should the G2 template refuse X below the plan minimum, or is there a
legitimate sub-minimum G2 (e.g. a non-standard job) that the barlist should
support? And is a barlist with no A/B, RA or hoop bars a real shallow-box
configuration or a rule falling silent?

**Why this matters:**
The program can currently order steel for a box the standard plan says cannot
be built, without a warning.

**Relevant view/reference:** D72B PLAN STANDARD TYPE G2 OR G4;
`experiments/draft/out/g2/g2_plan_small.svg`.

**Status:** Pending Dane

---

### G2 Inlet — HP1 hoop and A/B bar positions

**Affected bars/rules:** `rule_g2_hoops` → **HP1** (S6, legs b × d);
`rule_g2_ab_bars` → **A1**, **B1**

**Current CNSTRUCT behaviour:** the engine gives sizes, counts and legs but no
plan positions. The old traced views tag HP1 "at grate level" and A/B "over the
gutter" without geometry. The new plan draws HP1 centred under the grate and
A/B across the L1 zone at their spacing; both are marked *assumed*.

**Question:**
Where do the HP1 hoops sit in plan relative to the grate frame, and at what
level? Do the A and B bars span the full Y exterior less cover (the scheduled
`y_ext − 4 1/2"`) with their 8" tails turning down into the X walls, and is
their extent along X the whole L1 zone?

**Why this matters:**
These are the bars the plan view exists to place, and every one of them is
currently positioned by the drawing rather than by a rule.

**Status:** Pending Dane. _Evidence found during G2 Top (2026-09-12), still
pending confirmation: D72B SECTION H-H draws HOOP TYPE A as a rectangle IN THE
DECK section, spanning the gut with short legs the deck depth, and the
engine's HP1 legs are b = d = gut_dim exactly. So HP1 lives in the deck over
L1, not under the grate as the base-G2 plan assumed. Base G2 was not changed
(frozen); the Top draws it in the deck. H-H also shows the A bars in TWO
layers (upper and lower) and the B bars at the top; the engine has one A
mark._

---

### G2 Inlet — things the engine does not carry (for confirmation, not decision)

Recorded so they are not mistaken for oversights:

- **Bottom slab thickness.** D72B draws 10". The engine has no value; the
  drawing uses 10".
- **Deck (top slab over L1) thickness.** Not in the engine; not drawn.
- **Curb / gutter detail and grate frame.** Not in the engine; D72B defers to
  the adjacent curb type. Not drawn.
- **Pipe diameter.** `num_pipes` and `pipe_wall` exist, the diameter does not,
  so no opening can be drawn to size.

**Status:** Pending Dane

---

### G2 Inlet Top — what H measures, and where the extra 1'-0" of vertical goes

**Affected bars/rules:** `rule_g2top_verticals` → **V1** (L, 10" foot, body
H + 12) and **V2** (straight, H + 12); template input `wall_height_ft`

**Current CNSTRUCT behaviour:** the input hint says H is "height from top of
existing box to top of grade", i.e. it includes the 12" deck. Both vertical
bodies are H + 1'-0" (Waldo's 8-16 correction, matching Dane's 7-9-26
expanded-top redraft). Against a wall H tall with 2" top cover that is a
**14" overrun in every case** (default, large and small all give exactly 14").
If H instead excluded the deck, the overrun would be 2". The drawing stops the
bars at the top cover and does not draw V1's 10" foot, because nothing says
which concrete the foot is in.

**Question:**
Does the extension's H include the deck or not? And is the extra 1'-0" on
both verticals an embedment/dowel into the existing box below the joint, or
does it project into the deck? Where does V1's 10" foot sit — in the existing
box, or turned into the deck?

**Why this matters:**
Same bar length, three different placements. The drawing cannot show the
riser-to-box connection at all until this is answered, and that connection is
the whole point of the extension.

**Relevant view/reference:** `experiments/draft/out/g2top/g2top_section_hh_default.svg`;
`docs/g2_exp_top_dane_review.md`.

**Status:** Pending Dane

---

### G2 Inlet Top — RA1 vertical leg: engine H − 2 vs D72B 1.5 L1

**Affected bar/rule:** `rule_g2top_right_angle` → **RA1**

**Current CNSTRUCT behaviour:** vertical leg = H − 2" (Waldo, 2026-08-16,
"whatever makes sense with the hoops"; the row is already review-flagged).
D72B SECTION H-H labels the outside right angle `#5 ⌐ 1.5L₁ / L₁ @ 6`, i.e. a
vertical leg of 1.5 × L1. For the default that is 82" vs 39"; for the large
case 118" vs 63". The deck leg (gut_dim) agrees with D72B's L1 within the 5"
frame seat. Drawn to the engine.

**Question:**
Should the Top's RA1 vertical leg be H − 2" (full extension height, lapping
the wall cage), 1.5 L1 per D72B, or a hoop-referenced dimension? The review
doc already asks this; the plan reading sharpens it.

**Why this matters:**
Roughly double the steel on this mark either way, and the lap it provides is
the deck's tie to the wall.

**Status:** Pending Dane

---

### G2 Inlet Top — at H = 1'-6" the X walls get no horizontals

**Affected rule:** `rule_g2_horizontals` via the Top's `h_adj = H + 4`

**Current CNSTRUCT behaviour:** at X = 4'-6", Y = 4'-6", H = 1'-6" the
barlist carries **H1 only** (Y-direction, qty 20) and no H2, H3 or H4. The two
X-direction walls have no horizontal bars in the schedule. At H = 7'-0" all
four marks appear. Not touched.

**Question:**
Is a short extension meant to have horizontals in the Y walls only, or is the
rule dropping the X-direction bars when the below-zone collapses?

**Why this matters:**
A shop building a short riser off this barlist would leave two walls without
horizontal steel.

**Status:** Pending Dane

---

### G2 Inlet Top — things the engine does not carry (for confirmation)

- **Deck thickness.** D72B H-H draws 12"; the engine has no value. Drawn at 12".
- **Frame seat.** The 5" in `gut_dim` is read as the deck edge the grate frame
  bears on, so the deck concrete is drawn to gut + 5". Not stated anywhere.
- **The existing box.** Same X/Y footprint is stated; nothing else. A 12" stub
  is drawn below the joint, clearly as existing, with no steel in it.
- **Perimeter bars** (D72B General Note 15) and the second A layer: on the
  sheet, not in the barlist.

**Status:** Pending Dane

---

### G Inlet (G1) — VB vertical: H + 3 from a foot 3" below the flowline ends flush with the top of wall

**Affected bar/rule:** `rule_g1_wall_bars` → mark **VB** (#3 L, leg a = H + 3", foot b = 1'-0")

**Current CNSTRUCT behaviour:** leg a = H + 3 (6'-9" at H = 6'-6", from
Dane's 7-16 barlist). H is grate to flowline. D72F Note 3 puts the slab steel
3" clear of the interior face, so if the foot sits on that plane the vertical
reaches H + 3 − 3 = H: the top of wall exactly, with no top cover. The same
+3" applies to every height (a 2'-0" box gives 2'-3"). Not touched; the
drawing stops the bar at a 2" cover line and reports the 2 3/16" it does not
draw.

**Question:**
Where does the foot of VB sit in the 8" slab (on the mat, under the mat, on
the slab bottom cover), and where does the bar stop at the top: at the
underside of the grate frame, 2" clear of the top of wall, or somewhere else?
Is the +3" a cover allowance, a frame-seat allowance, or a rounding of Dane's
sheet?

**Why this matters:**
The barlist length is Dane's and is not in question; the drawing cannot show
the bar's top and bottom honestly until the datum is known. It also decides
whether a shorter or taller box changes the +3".

**Relevant view/reference:** D72B SECTION A-A;
`experiments/draft/out/g1/g1_section_aa_default.svg`.

**Status:** Pending Dane

---

### G Inlet (G1) — below-top horizontals: 11 courses per wall do not fit at 6" oc; 2 courses appear where there is no wall

**Affected bar/rule:** `rule_g1_wall_bars` → marks **HL**, **HW** (#3 U, `floor((H − 24) / 6) + 2` courses per wall)

**Current CNSTRUCT behaviour:** at H = 6'-6" the top 2'-0" carries 4 courses
of #4 at 6" oc (TL/TW, 2" top cover), leaving 48 3/4" of wall down to the 3"
slab cover. The formula gives 11 courses of #3 in that zone, which is 4.9"
oc, not the 6" Table C names; a true 6" oc fits 9. At H = 2'-0" the top zone
is the whole wall and the formula still emits 2 courses per wall (4 HL + 4
HW) that have nowhere to go. This is the same count-versus-spacing question
already open on base G2 (H3/H4), now seen on the fixed-interior model. The
review tracker `docs/g_inlet_dane_review.md` item 1 asks the same thing
without the drawing evidence.

**Question:**
Is the #3 zone laid out at a true 6" oc continuing down from the last #4
course (9 courses at H = 6'-6"), or is the 7-16 count (11) the truth with a
tighter spacing? And for a box at or under 2'-0" tall, are the below-zone
bars simply not there?

**Why this matters:**
The drawing spreads 11 evenly and says so; a shop reading 6" oc off the note
would place 9 and be short two bars against the barlist. Short boxes carry 8
bars the drawing cannot place.

**Relevant view/reference:** D72B SECTION A-A ("WALL Reinf, SEE TABLE C");
`experiments/draft/out/g1/g1_section_aa_default.svg` and `_small.svg`.

**Status:** Pending Dane

---

### G Inlet (G1) — U-bar corner legs sit 3" from the face, not on the wall centreline, once T exceeds 6"

**Affected bar/rule:** `rule_g1_wall_bars` → marks **TL, TW, HL, HW** (mid = interior + 2T − 6, legs 1'-0")

**Current CNSTRUCT behaviour:** the mid leg is exterior − 6 (3" clear each
end), which puts the 1'-0" corner return legs 3" in from the exterior face.
At T = 6" that is the wall centreline and everything closes. At T = 8" or 10"
the legs run 1" or 2" outside the centreline where the verticals and the
other family's bars are, and the two families no longer nest at the corner.
Bar lengths come from Dane's T = 8" example pairs and are not in question.

**Question:**
At T > 6", do the horizontals stay 3" off the exterior face (with the
verticals moved out to meet them), or are they centred in the wall with the
mid leg then being interior + T? Which face governs the 3"?

**Why this matters:**
The plan view has to draw the ring somewhere; at T = 10" the two readings are
2" apart, and the vertical count (round(ring / 6) + 2) changes with the ring
it is measured on.

**Relevant view/reference:** D72F Note 3 (bars centred, horizontals on the
exterior face); `experiments/draft/out/g1/g1_plan_large.svg`.

**Status:** Pending Dane

---

### G Inlet (G1) — things the engine does not carry (for confirmation)

- **Slab thickness.** D72B A-A draws 8"; the engine has no value. Drawn at 8".
- **Mat layering.** Which of BM1 / BM2 is the upper course is unstated; BM2 is
  drawn under BM1, both 3" clear of the flowline. BM2's four bars across the
  2'-0" width are 9 1/3" oc on the drawing, not 9".
- **The interior.** Engine 3'-0" x 2'-0" (Dane); D72B prints 2'-11 3/8" on
  the long side. Drawn at the engine's 3'-0".
- **The pipe.** D72B A-A shows a stub with 1:1 / 4:1 fill and a 6" Max
  invert; G1 has no pipe input, so none is drawn and no opening steel exists.
- **HW.** The below-top horizontals in the 2'-0" walls have no view: A-A cuts
  the long walls and the plan sees only the top course. Same class of gap as
  G2's H2/H4.

**Status:** Pending Dane
