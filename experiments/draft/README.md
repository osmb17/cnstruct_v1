# experiments/draft — SVG diagram prototype

An isolated SVG drafting suite, initially one Straight Headwall section and now
covering headwall section/elevation/A-A/reinforcement modification, G1, G2 body
and tops, plus partial G3/G5, G4/G6 and single/double-box reviews.

**Partial means partial:** G3/G5 and G4/G6 are envelope reviews pending confirmed
steel placement; box sheets are concrete-region geometry only, with reinforcement
and haunch details pending. The existing local [review findings](REVIEW_FINDINGS.md)
record withdrawn unsupported placements. See [Repo Health](../../docs/REPO_HEALTH.md)
for engineering ambiguities and promotion requirements.

**Nothing here is wired into production.** `web/`, `api/` and `vistadetail/`
do not import this package. The original headwall comparison images are produced by *calling*
the existing renderers and saving their bytes into `out/`; no production file,
PNG or Affinity source is written, and `render_gallery`, `_DIAGRAM_FN`, the
diagram cache and the PDF export are untouched.

## Suite entry points

Run modules from the repository root: `experiments.draft.render` (headwall),
`render_g1`, `render_g2`, `render_g2_top`, `render_g35`, `render_g46`,
`render_boxes`, and `render_index` under the same package. The box renderer and
review-sheet helper were pre-existing untracked work at the audit snapshot;
include them when sharing that experiment. Generated files stay under ignored
`out/`. Reference comparisons may require the local Caltrans PDF.

The 2026-09-14 working-tree suite collected and passed 150 tests. Passing tests
validate their assertions, not unresolved reinforcement conventions.

## Original headwall run

```bash
python3 -m experiments.draft.render
```

Writes into `out/` (gitignored):

| file | what |
|---|---|
| `headwall_section.svg` | the new drawing |
| `headwall_section_debug.svg` | same, plus anchors, bar ids and geometry points |
| `matplotlib_section.png` | today's programmatic section (`_draw_hw_section`) |
| `manual_reference.png` | the traced D89A section overlay (`_d89_section_png`) |
| `compare.html` | the three side by side |

Different structures, to see the scaling rule hold:

```bash
python3 -m experiments.draft.render --L 24 --H 6.9 --tag big
python3 -m experiments.draft.render --L 5 --H 2.8 --case D89B --tag small
```

Tests:

```bash
python3 -m pytest experiments/draft/tests -q
```

## The one rule that matters

**Engineering geometry scales. Annotation graphics do not.**

Model space (scales with the structure): concrete outline, bar centrelines,
bar positions, spacing, the R=9" bend.

Paper space (fixed millimetres, never scales): text, arrowheads, bar-dot
radius, dimension offsets, extension-line gaps, leader stubs, line weights.

The view fits the structure, then **snaps to a real engineering scale**
(3/4" = 1'-0", 1/2" = 1'-0", …) and prints it. Snapping is most of what makes
two different structures read as the same drawing set.

## Files

```
draft/style.py             every weight, size and offset, in one place
draft/svg.py               deterministic SVG emitter + View transform +
                           dimension / leader / bar-dot / arrowhead
draft/headwall_section.py  engine bars + D89 row -> placed section geometry
draft/render_section.py    section -> SVG; where the marks hang
render.py                  CLI, and the two comparison renders
```

## Bar marks

A mark is bound to a **named anchor on a bar object**, never to a coordinate:

```python
("CB", "body_mid", "right")   # CB's own body, 74% up, whatever H is
```

Which side a mark hangs on is authored (a detailer's judgement). Its height
down the column is derived from its own anchor and then pushed apart to a
minimum pitch, which is what keeps two leaders on one side from crossing: they
stay in the same order as the bars they point at.

`test_an_anchor_sits_on_the_steel_it_names` is the test that keeps this honest.
