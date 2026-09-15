# Diagram Bar Tags — declaration spec

> This document retains the original design proposal beneath its built-status
> summary. Future-tense implementation steps are historical; inspect current
> code and [Repo Health](REPO_HEALTH.md) before scheduling work.

Status: BUILT for the whole G family (G2, G1/G3/G4/G5/G6, G2 Expanded, both Top
views, GT1, GT2), Straight Headwall, L Headwall and Retaining Wall Type 1
(2026-08-21), plus Box Culvert, Double Box Culvert, Junction Structure and Box Culvert
Wingwall. 217 rows across 14 template keys -- every template that has a
taggable diagram is now converted. The mechanism below is in place end to
end; every other template is waiting on its own zone() calls and BAR_ZONES rows.

Landed: `rule_mark` on BarRow, `zone()` / `take_zones()` in diagram_gen, zones on
the /api/diagram payload, `web/bar_zones.py`, and `DiagramBarTags` in the app
(hover to raise, click to pin, expand for all).

---

## What this is for

Every gallery view in the app draws the structure. None of them names a single bar.
The barlist says `500 · 14 ~ #5 × 6'-0"` and the drawing beside it never points at
anything, so nothing connects row 4 of the table to a place in the concrete.

A **tag** closes that: a label in the margin carrying one bar's qty/size/length,
with a leader to the spot that bar occupies. Tags are annotation only. No bar is
drawn, no existing linework changes.

Interaction, settled on the mockup:

| gesture | result |
|---|---|
| hover a barlist row | that tag appears while you point at it |
| select a row | the tag stays up (`selectedIndex`, so one at a time) |
| expand the diagram | fullscreen, every tag on |

---

## Why a declaration format instead of hand-placed points

The obvious approach is a table of x/y per bar per view. Measured against the
current registries, that is **413 hand-placed coordinates**: 191 distinct bars
across 28 templates, spread over 40 taggable views.

Worse, there is no shared coordinate system to place them in. The shipping
diagrams use three unrelated frames:

- `_diag_g2_inlet` — hand-built data coords, `OX=6.0, OY=5.0`
- `_diag_retaining_wall` — different hand-built data coords, `H=5.0, L=4.5`
- `_d89_section_png`, `_diag_caltrans_retaining_wall`, all 12 plan overlays and
  all 11 section views — an image base with labels in axes fraction 0..1

So an anchor is per *view*, not per bar, and 413 literal coordinates would go
stale silently every time a diagram is edited, with nothing to catch it.

The fix is to let each drawing emit its own zones as it draws them. The code that
draws the left wall already has the coordinates in hand. Declaring a **name**
there costs one line, and any bar assigned to that name gets tagged in every view
that registers it.

That drops the work from 413 coordinates to ~191 name assignments plus one
`zone()` call per feature per view, written at the moment the feature is drawn.

---

## Blocker: the bar mark is not a stable key

`_apply_numeric_marks` ([calculator.py:447](../vistadetail/engine/calculator.py))
runs after generation and **overwrites** each rule's own mark with a sequential
number, keyed on bar size and list order:

```
First #5 bent bar  → "500"      Straight bars → ""  (mark cleared)
Second #5 bent bar → "501"
```

Two consequences for this spec:

1. **`mark` cannot key a zone.** Change one bar's size, add a bar, or reorder the
   rules, and every mark below it shifts. Zones keyed on mark would silently
   re-point the whole drawing at the wrong steel, and the drawing would still
   look correct.
2. **The rule's own name is destroyed.** `V1`, `HP1`, `BM1` are the stable,
   meaningful shop names, and they do not survive to the view layer. This is also
   why both bottom-mat rows currently tag as an anonymous dash: straight bars have
   their mark cleared, so the two mat directions are indistinguishable downstream.

### Required change (additive, small)

Preserve the rule's mark before overwriting it:

```python
# schema.py — BarRow
rule_mark: str = ""      # the rule's own name (V1, HP1, BM1); survives renumbering

# calculator.py — _apply_numeric_marks, before each overwrite
bar.rule_mark = bar.rule_mark or bar.mark
```

Do **not** add it to `to_row()`. That would change the CSV/Excel column count and
break `TestBarRowToRow::test_to_row_length` (see Common Pitfalls in CLAUDE.md).
`rule_mark` is view metadata, not barlist output.

Zone keys are then `(source_rule, rule_mark)`, both stable and both readable.
Keying on `source_rule` matches how Ray already diffs bars.

---

## The three pieces

### 1. Zones, emitted by the drawing

A helper alongside `_hs()`, in `diagram_gen.py`:

```python
_ZONES: list[dict] = []

def zone(ax, name, x, y, *, frac=False):
    """Register a named point on the drawing being built.

    name  — a zone name from the vocabulary below
    x, y  — data coords, or axes fraction when frac=True (image-base views)
    """
    _ZONES.append({"name": name, "x": x, "y": y, "frac": frac,
                   "ax": ax})
```

`frac` is what lets one mechanism serve both frame types: hand-built diagrams pass
data coords, image overlays pass the same 0..1 fractions they already use for
their dimension labels.

Called from inside the renderer, at the point the feature is drawn:

```python
_rect(ax, 0, 0, OX, OY, ...)                     # outer walls
zone(ax, "wall_left",  T * 0.5, OY * 0.52)
zone(ax, "wall_top",   OX * 0.85, OY - T * 0.5)
zone(ax, "gutter",     T + 0.8, T + 1.54)
zone(ax, "floor",      T + 0.7, T + 0.6)
```

### 2. Harvesting

`take_zones()`, mirroring `take_hotspots()`, drained per view while the caller
holds `_DIAGRAM_LOCK`. It converts each point to 0..1 of the **saved** PNG using
the same tight-bbox + pad math `_collect_hotspots` already does, so zones and
hotspots share one coordinate convention:

```python
pt = ax.transData.transform((x, y)) if not frac else ax.transAxes.transform((x, y))
out = {"x": (pt[0] - x0) / W, "y": 1 - (pt[1] - y0) / H}
```

That normalization is already written and verified to ~0.002; reuse it rather
than re-deriving.

Returns `{zone_name: {"x": float, "y": float}}`. A view that registers no zones
returns `{}` and simply carries no tags, which is the correct fallback for every
template not yet converted.

### 3. Bar to zone, declared

New `web/bar_zones.py`, deliberately parallel to `web/defaults.py`. `PRIMARY_INPUTS`
is already the precedent: view metadata about engine output, living in `web/`,
keyed by template name, with the engine unaware of it.

```python
BAR_ZONES: dict[str, dict[tuple[str, str], str]] = {
    "G2 Inlet": {
        ("rule_g2_horizontals", "H3"):  "wall_left",
        ("rule_g2_horizontals", "H4"):  "wall_top",
        ("rule_g2_verticals",   "V1"):  "wall_bottom",
        ("rule_g2_verticals",   "V2"):  "wall_grate_side",
        ("rule_g2_ab_bars",     "A1"):  "gutter",
        ("rule_g2_ab_bars",     "B1"):  "gutter",
        ("rule_g2_hoops",       "HP1"): "grate_level",
        ("rule_g2_right_angle", "RA1"): "corner_outside",
        ("rule_g2_bottom_mat",  "BM1"): "floor",
        ("rule_g2_bottom_mat",  "BM2"): "floor",
    },
}
```

A bar with no entry gets no tag. That is a normal state, not an error: partial
coverage should ship.

---

## Zone vocabulary

Names must be shared across templates, or the cross-view reuse that justifies the
whole design does not happen. Start small and add deliberately.

| name | means |
|---|---|
| `wall_left`, `wall_right`, `wall_top`, `wall_bottom` | one wall, in plan |
| `wall_near`, `wall_far` | one wall, in section or elevation |
| `wall_grate_side` | the grate-side wall on an inlet |
| `floor` | bottom slab / footing mat |
| `deck` | top slab |
| `gutter` | the open (non-grate) interior of an inlet |
| `grate_level` | at the grate seat |
| `corner_outside`, `corner_inside` | a corner detail |
| `stem_face_earth`, `stem_face_air` | retaining wall stem, by face |
| `footing_toe`, `footing_heel` | retaining wall footing, by side |
| `haunch` | box culvert haunch |
| `pipe_opening` | around a penetration |

The wall/floor/deck names carry across inlets, box culverts and junction
structures unchanged. The stem and footing names are the ones B3-1A/B/C forces,
and the D89 headwall section reuses them.

---

## Where the plan sheets come in

The sheets settle **which zone**, never the coordinate. That distinction is what
keeps the work bounded.

Ambiguities worth resolving off the sheets before declaring, all currently
guesses:

- **G2 verticals.** `rule_g2_verticals` derives V1 from `X_bar×2 − 2·grate_ded +
  Y_bar + 6` and V2 from `Y_bar + 2·grate_ded + 4`. Neither maps cleanly onto
  "three walls" vs "one wall", and V2's count of 20 is roughly double what a
  single grate-side wall holds at 5" oc. The zone assignment above is a guess.
- **Retaining wall `c` bar.** Type 13 bend, C = 1'-3" foot at R = 9". Which face
  the foot turns toward decides `footing_toe` vs `footing_heel`.
- **Headwall CB bar.** `leg_c = 15"` fixed, R = 9" in the notes. B3-1 and D89
  draw this differently; the section view needs one answer.

Everything needed is already on disk. The full 638-page 2025 book is at
`VistaProgram/data/standards/caltrans/2025/`, and `tools/lookup_plan.py` renders
any sheet by code. Page-verified: D89A=270, D89B=271, D91A=273, D91B=274,
D80=254, D81=255, D84=259, D85=260, D72B=229, B3-1A=402, B3-1B=403, B3-1C=404.

---

## Build order

1. ~~`rule_mark` on BarRow + preserve it in `_apply_numeric_marks`.~~ DONE.
2. ~~`zone()` + `take_zones()` in `diagram_gen.py`, plus serializer and API
   wiring.~~ DONE. Harvesting lives in `_to_png`, which every view funnels
   through, so a renderer gets it just by calling `zone()`.
3. ~~Convert **G2 Inlet** as the worked example.~~ DONE: 8 zones on the plan
   view, 12 BAR_ZONES rows, tags live in the app.
4. ~~**G1/G3/G4/G5/G6.**~~ DONE: all five draw through `_diag_g_inlet_plan`, so
   one zone set covers the family; 43 BAR_ZONES rows under the single "G Inlet"
   key. Every bar of every type resolves to a zone its own view registers,
   guarded by `vistadetail/tests/test_bar_zones.py`.
5. ~~**Straight Headwall, Retaining Wall Type 1.**~~ DONE. RW is the real B3-1A
   section (9 of 10 bars tagged, `CW10` declared untagged). Straight Headwall is
   a COMPOSITE: `_diag_headwall` hstacks a live elevation with the D89 section
   overlay, so `_hstack_pngs` now remaps each half's zones into the pasted image.
   Section zones live in `_d89_section_png` and in the shared `_draw_hw_section`,
   so **L Headwall** needs only its own `BAR_ZONES` rows.
6. ~~**L Headwall.**~~ DONE, and it was the cheap one the shared section
   promised: the figure is two subplots of ONE figure (schematic plan + the
   shared typical section), so both halves land in the same image space with no
   remapping, and only the plan half needed new zones. All 13 bars tagged.
7. ~~**The rest of the G family.**~~ DONE: G2 Expanded (14 bars), G2 Inlet Top
   and G2 Expanded Inlet Top (10 each), GT1 and GT2 (7 each). Every bar of every
   one is tagged. The Top views reuse the G2 zone names on purpose, so a bar
   keeps its zone when the gallery pages between them.
8. ~~**Box Culvert, Double Box, Junction Structure.**~~ DONE. All three are
   image-base views. The box culverts are half-sections (D80: one wall, roof and
   invert running to the cut line; D81: one cell of the pair with the CENTER
   wall at the dashed centreline, which is what separates DB1 from DB2). The
   junction is a PLAN, so its roof and invert mats overlay each other and are
   separated by position rather than depth. 9 / 9 / 16 bars, all tagged.
9. ~~**Box Culvert Wingwall.**~~ DONE, and it was two jobs in one. Types A/B/C
   ARE Retaining Wall Type 1 by load case (D84 Note 1), so they render the
   B3-1A section and inherited its zones with no renderer work at all -- only
   `wall_mid` had to be added there, for the spreaders. Types D and E have their
   own elevations and needed zones of their own. 11 / 11 / 11 / 7 / 29 bars, all
   tagged.
10. Remaining:
     (D80/D81, D91A/B, D84/D85). Junction is 12 anchors across 2 views and is the
     densest drawing in the app.

Renderer-side `zone()` calls go in as each diagram is next touched, rather than
as a sweep.

---

## Notes from the conversions

- **Zone points are spread left/right on purpose.** The app puts a tag in
  whichever gutter its anchor is nearer, and it measures that against the middle
  of the *zones*, not the middle of the PNG: diagram frames carry uneven margins
  (the G-family plan reserves 3.1 units right against 1.6 left), so a fixed 0.5
  split sent 9 of 9 tags to one column. Clustering all the zone points in one
  half of the drawing does the same thing, hence the deliberate spread in
  `_diag_g_inlet_plan`.
- **`mark="Blank"`** in `rule_g4_top_slab` / `rule_g6_top_slab` was a leftover
  placeholder: the log line above it calls the bar A1 and its sibling is B1.
  Invisible until now because straight bars have `mark` cleared; `rule_mark`
  surfaced it on the tag. Corrected to `A1`, which changes no barlist output.

### V1 / V2 on the G2, resolved

Logged earlier as an assumption. The split is not "three walls vs one", which is
why V2's count looked twice too big for a single wall. The two runs partition the
bar line exactly:

```
V1 run = 2*X_bar - 2*grate_ded + Y_bar = 120"
V2 run =   Y_bar + 2*grate_ded         =  96"
sum    = 216" = 2*(X_bar + Y_bar)          the full bar line, no gap, no overlap
```

The grate is `grate_ded` long and spans the full interior width, so it touches
three walls: one short wall plus `grate_ded` of each long wall. That is V2's run,
and it takes the H+5" leg with no top bend. V1 is everything the deck covers and
takes H+15" so the top 10" can be field-bent to carry the deck.

D72B itself does not zone the verticals -- it calls for uniform wall
reinforcement from Table C -- so the split is Dane's fabrication distinction,
confirmed by the run arithmetic rather than by anything drawn on the sheet.

### G family, where the zones sit

Only two shapes across all seven keys, which is why the family went in quickly:

- **Box in plan** (G2, G1-G6, both Tops, GT1/GT2). Outer rect at 0,0, walls `T`,
  interior at `(T, T)`. Wall names follow the rules' own language: whichever
  direction a bar runs names the wall it lies in.
- **Box with an expanded end** (G2 Expanded and its Top). The grate sits at the
  LEFT with an expanded strip above and below, so `wall_grate_side` is the left
  wall and `expanded_strip` carries the notched T14 hoops, the L2-direction
  right-angle bars, and the "2 strips" A/B bars.

`GT3` and `GT4` are not here: they have no 2D renderer, only a plan overlay and a
section, neither of which registers zones yet. `GO`, `GDO`, `GOL`, `OS` and `OL`
have no drawing at all.

### Junction: check which path a diagram actually renders

`_diag_junction` has an image-base branch that returns early and a programmatic
plan below it. The rendered output looks hand-drawn -- matplotlib pipe cylinders,
a rebar grid -- so it reads as programmatic, but it is the traced base image with
live values painted on, and the early return is what fires. Zones placed in the
programmatic body registered nothing. Same trap as the straight headwall: render
the view and check where the zones land before trusting the source layout.

### D85 corrects the type E hoops

The Type E End Elevation leaders `#4 HOOPS @ 12 Max` into the CUTOFF WALL at
the base, immediately beside the `2-#4 @ 12 Max`. PARAPET is the band at the
top of that same view. So `WEO` is not a parapet hoop and now points at
`cutoff_wall`; type D's `WDO` stays on `parapet`, because its Section B-B is a
cut through the parapet and the sheet's own note has the RCB longitudinals
"HOOKED INTO PARAPET AND FOOTING".

D85 confirms the rest of the wingwall without change: `#5 ALONG TOP OF WALL,
Tot 2` (WET), `"L" BARS` along the 1.5:1 slope (WEL), `"b" BARS and "e" BARS`
and `"n" BARS` on the inside-face section (WEe/WEn), `"k" BARS` on the
outside-face section (WEk), and Section B-B's `2-#5 ADDITIONAL BARS`, `#4 Tot 2`
and `#5 Tot 6` for type D's WDA / WD2 / WDB.

### Checked against the sheets (2026-08-21)

Waldo sent D89 (headwall), D91A (junction) and the box culvert sheet to verify
the placements that were inferred rather than read. Result: one correction.

**Junction, corrected.** D91A Section C-C labels `"e" BARS` and `"b" BARS` at the
two curtains of ONE wall -- e on the inner face, b on the outer -- not at two
different walls. The rule names ("wall interior 'e' bars", "wall interior 'b'
bars") read as if they could be either. `JE1` and `JB1` now use
`wall_face_in` / `wall_face_out`.

**Headwall, confirmed, no change.** The D89 typical section puts C (toe) left and
B (heel) right with the earth on the heel side, which is how `_draw_hw_section`
already hatches it, so `stem_face_air` = left and `stem_face_earth` = right hold.
`#5, Tot 3 ALONG TOP OF WALL` confirms `TW` -> `stem_top`, and the `"d" BARS` /
`#4 @ 12` leaders both land in the footing, confirming `D1` and `TF`.

**Box culvert, partly checked.** The sheet page sent is the welded-wire-fabric
alternative, where the wall carries `"c"` wire on both faces plus `"e"`. It
confirms the wall has two curtains, which is what `wall_face_in` /
`wall_face_out` assume, but our engine's a/b/e/i naming follows the REBAR
alternative on a different page. `B1` vs `E1` by face is still unconfirmed.

Still standing: the headwall `CB` c-bar is drawn as a U wrapping the whole wall
in `_draw_hw_section`, so pinning it to one face is a simplification either way.

### A column can be taller than the drawing

Wingwall type E emits 29 bars and puts 17 of them in one gutter. Stacked at
their natural heights that column is taller than the drawing, so the pull-up
pass drove the top few to a negative y and four tags rendered off-screen.
When the stack cannot fit, `DiagramBarTags` now spreads the column evenly
between 0 and the bottom instead: the tags crowd, but every one stays visible,
which is the more useful failure. Nothing before type E was dense enough to
reach this.

### Tags on the plan overlays and sections

The first pass only tagged view 1 of each gallery -- page to the standard plan
or a section and every tag vanished, 15 of 47 views. `_plan_overlay_png` now
takes a `zones=` list in the same image-normalized coords as its labels, and the
two shared helpers already declare the geometry, so one edit each covered a
whole family:

- `_section_overlay` takes `hy` (wall band), `fy` (floor band) and `bx` (left
  wall | interior | right wall), which is every anchor a section needs. One zone
  set there lit up Section A-A, C-C and the rest.
- `_plan_std_g`'s `slots` dict does the same for G1/G3/G5/G6, and
  `_plan_std_g2g4` for G2/G4.

Coverage is now 21/47 views. The G2 plan overlay -- the real Caltrans sheet --
tags all 12 of its bars.

Two deliberate limits:

- **A section registers only the names a cut can honestly show.** It cannot say
  which of "short" / "long" / "grate side" the two visible walls are, so those
  bars carry no tag there rather than a guessed one. That is why the sections
  read 3/7 to 8/12 rather than full.
- **GT Section A-A gets no zones at all.** Its base carries no dimension slots,
  so there is nothing to calibrate against, and guessed coordinates on an
  uncalibrated drawing are worse than no tags.

Still unzoned: the G2 Expanded and GT plan overlays, and all 11 isometrics.

## Open questions

- **Touch.** Hover does not exist there, and row tap is already claimed by the
  bend-detail expander (classic) and the evidence panel (PRO). Either the tag
  follows selection on touch too, or the drawing gets its own tap target, which
  makes the diagram an input surface rather than an output.
- **Multi-pin.** `selectedIndex` is a single index, so one tag pins at a time.
  Several at once means changing it to a set.
- **Crowding.** Tags stack in the margin and collide when a zone is dense; the
  mockup resolves this with a push-down pass then a pull-up pass. Narrow
  viewports have no room for a tag column at all and fall back to anchor dots
  plus a caption. Fullscreen is the escape hatch and should stay one click away.
- **Three figure shapes turned up, and they behave differently.** A single
  axes (G2, G-family) is the simple case. Two subplots of one figure (L
  Headwall) also needs nothing special, because `_collect_zones` filters on
  `ax.figure is fig` and both axes share it. Only a true composite — two
  separately rendered PNGs pasted together (Straight Headwall) — needs the
  remap in `_hstack_pngs`. Check which shape a diagram is before assuming.
- **Tags sit inside the image box**, not in an outboard gutter as the mockup
  had them, because `.diagram-canvas` shrink-wraps the PNG and the hotspot
  percentages are measured against it. They land on the drawing's own white
  margin in practice, but a wide zone near the edge can put a tag over linework.
  Moving the tag layer up to `.diagram-stage` would fix it without disturbing
  hotspots.
- **G2's plan view is the only converted view.** The other four G2 gallery pages
  (standard plan, two sections, isometric) return `zones: {}` and carry no tags,
  which is the intended fallback rather than a bug.
- **The eight templates with no diagram** (GO, GDO, OS, OL, GOL, GT3, GT4, Catch
  Basin) cannot carry tags until they have a drawing.
