# Diagram Coverage — what each template shows vs what its sheet has

What the gallery draws today, measured against the views the governing
Caltrans sheet actually carries. The point is to say what still needs
DRAWING (Waldo's job — see the note in CLAUDE.md) as against what is drawn
and merely unwired.

Generated 2026-09-06 by walking `_SECTION_VIEW_FN` / `_PLAN_VIEW_FN` /
`GALLERY_2D_LABEL` / `iso_dispatch` against the sheet text pulled with
`tools/lookup_plan.py --text <plan>`.

---

## Complete

| Template | Sheet | Pages |
|---|---|---|
| Junction Structure | D91A/D91B | Plan cut key, A-A, A-A collar, B-B, C-C, C-C optional, D-D, E-E, plus the live plan and the iso. Every view on the sheet is in. |

## Drawn already, just not wired

| Page | Base | State |
|---|---|---|
| G2/G4 Section F-F | `g2expandedsecf-f.png` | still deregistered on purpose. `_sect_g2_expanded` and its zones are intact, so putting it back is one line |

Wired 2026-09-06: **Section G-G** (`sectiong-g.png`) now serves G2 Expanded --
it is the cut along the L2 extension, so it is the page that carries L2 -- and
the **no-pipe plans** ride as a second gallery page on G1/G3/G5. D72B prints
every G plan with a pipe stub, but the G Inlet template has no pipe input and
the barlist has no pipe bar, so the no-pipe trace is the one that matches what
gets fabricated; the printed version stays alongside it.

## Needs drawing, ranked by what it unblocks

### 1. GO / GDO — D72E (3 drawings)
**These templates have no diagram at all**, not even a programmatic one. Both
match Dane's 2026-07-26 barlists, so the numbers are trusted and the drawing
is the only thing missing. The sheet carries PLAN, SECTION A-A, SECTION B-B.

### 2. OS / OL / GOL — D72A (3-4 drawings)
Same story: **no diagram at all** for three templates. The sheet runs SECTION
A-A through H-H plus DETAIL A, but the cage is carried by two or three of
them; the plan and the sections through the box would cover it.

### 3. Box Culvert Wingwall — D84/D85 (6 drawings)
The biggest gap on a template that ships. Five wingwall types under one key,
and the gallery has one typical section for all of them. The sheet carries
TYPICAL LAYOUT, PLAN, ELEVATION, SECTION A-A, SECTION B-B, SECTION C-C
(CASE 1), DETAIL X and DETAIL Y.

### 4. Headwall — D89A/D89B (2-3 drawings)
The sheet has PLAN VIEW, ELEVATION, SECTION A-A and the TYPICAL SECTION.
Only the typical section is traced (and it now serves both headwall shapes).
Missing:
- **SECTION A-A** — the cut through the wall at a pipe.
- **ELEVATION** — where the CB/VW spacing and the pipe openings read, which
  is the page a shop drawing for a headwall is really built around.
- **PLAN VIEW** with the pipe openings, if the L-shape is worth showing
  traced rather than programmatic.

### 5. GT1-GT4 — D72D (6 drawings)
Only SECTION A-A (the shared grate seat) is traced. The sheet also has
SECTION B-B through E-E, DETAIL A and DETAIL B.

### 6. Retaining Wall Type 1 — B3-1A/B/C (1 drawing)
The typical section is traced; the **ELEVATION** is not. That is where the
splice tiers and the a/b/c bar zones read, so it is one drawing with a lot of
shop value on it.

## Code gaps, not drawing gaps

- **Box Culvert, Double Box Culvert, Straight Headwall, Retaining Wall** still
  render their traced bases through the older `_load_base_image` path rather
  than `_plan_overlay_png`. That path has no hotspots and no bar-tag snapping,
  so those pages cannot be clicked to edit a dimension and their tags do not
  land on the steel. Porting them is calibration work per view, not new art.
- **Catch Basin (Draft)** has no diagram of any kind.
- Slabs, collar, encasement and the cages are programmatic only, which is
  right — they have no governing standard sheet.
