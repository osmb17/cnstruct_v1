# Drafting decision bank

Human-approved drafting decisions for the live Classic shop-drawing callouts
(tags, leaders, landings). Not training data: this is the specification the
general placer is held to. One entry per reviewed case. A rule candidate is
only promoted to code once it fixes the problem case AND leaves every listed
control view visually equivalent.

Workflow (Waldo, 2026-09-18): CURRENT -> identify the drafting problem -> 2-3
rendered proposals -> Waldo picks or rejects -> only then generalize. Good
drawings are frozen as controls, not "improved".

## Controls (frozen, visually equivalent required)

| View | Status | Marks |
|---|---|---|
| G2 Section H-H (D72B) | GOLD, frozen 2026-09-18 | 400, 506, 504, 502, 505, 600, 500 |
| G2 Section C-C (D72B), printed sheet | GOLD, frozen 2026-09-19 (composition B, 9 pt head / 1.0 pt shaft; encoded in `web/pdf_shopdrawings.py`, guarded by `TestG2SectionCC`) | 400, 506, 504, 505, 503, 500, S500, S501, 600, 502 |
| Junction Section A-A (D91A), roof + invert | APPROVED, frozen 2026-09-19 as commit a9c6a8f (roof composition A, invert as rendered; guarded by `TestJunctionSectionAARoof`). No further S404 cleanup. | 401, S405, S401, S404, 602, 601, S400, S403, 400, 600 |

## Decisions

### 2026-09-18 · G2 Section C-C · MK 503

- Problem class: leader lands on a crossing-bar dot (arrow/dot blob)
- Semantic target: grate-side vertical bar (`wall_grate_side`, vline)
- Approved: **503-A** (land on the clean run of the same bar just above the
  dot; label unchanged; level leader)
- Rejected: 503-B (clean run below, label moved 22 px), 503-C (keep the dot,
  smaller head, tip at dot edge)
- Reason: leader lands directly on a clean portion of the intended vertical
  bar; label stays stable; reads as the vertical reinforcement, not a dot
- Rule candidate: SEMANTIC ANCHOR != GRAPHIC LANDING. For a line target,
  land on the nearest clean run of the same stroke; prefer a run level with
  the label; never move the label for it; dots and clean-line anchors untouched
- Controls checked: H-H (10 px antialias diff, no callout moved)
- Implemented: `desktop/src/components/leaderLanding.ts` (V1)

### 2026-09-18 · G2 Section C-C · MK 505

- Problem class: dot landing in a crowded corner + long diagonal approach
- Semantic target: outside right-angle bar, vertical leg (`corner_outside`, vline)
- Approved: **505-B** (land mid-leg between dots, level leader, label as is)
- Rejected: 505-A (low on the leg near the hook, label moved down), 505-C
  (label as is, slight slope)
- Reason: clean horizontal leader; landing between dots; clearly the vertical
  leg; label stays; avoids the MK 504 area; matches the section's language
- Rule candidate: same as 503 (one rule produces both)
- Controls checked: H-H unchanged
- Implemented: same V1

### 2026-09-18 · G2 Section C-C · MK S501 (side effect, pending review)

- The same V1 rule moved S501's landing off a bottom-mat dot onto the clean
  run of the X bottom mat bar with a plumb leader. Not separately proposed;
  shown to Waldo with the 503/505 result for acceptance.

### 2026-09-18 · Junction Section A-A · slab families (SEMANTIC, class A)

- Problem class: wrong physical target. The A-A slab courses had the 'a' bars
  anchored on the in-plane LINE and the slab longitudinals on the DOTS.
- Evidence that the dots are the 'a' bars and the line is the longitudinal:
  (1) A-A is cut along the main line, i.e. along the LENGTH (the renderer's
  own docstring says so, and the plan puts Span across and L up the page);
  (2) `rule_junc_a_bars` runs the 'a' bars ACROSS THE SPAN, counted along the
  length, so they cross the cut and are drawn cut = dots; the longitudinals
  run along the length, in the page, so a whole course projects to one line;
  (3) counts at the audit case: 'a' bars 14 per course (dots counted on the
  base: 10-16 with detection noise), longitudinals JL2 5 / JL1 8 / JD1 16 EF,
  which cannot be a row of 14 dots but do project to a single line.
- Applied: A-A zone specs swapped (`*_bar` -> dot_in, `*_long` -> row_line),
  plus the two missing roof instances so both sides of the manhole carry all
  four families. Sections C-C and D-D are cut ACROSS the span, where the same
  reasoning makes their current mapping correct; they were not touched.
- Controls checked: C-C, D-D, Plan unchanged (zone kinds identical); G2 H-H
  untouched; 92 python anchor/shop/eligibility/approval tests pass.
- Flagged, NOT applied: the S-series numbers on Waldo's markup (S411/S410/
  S409/S406/S405) are his own hand numbering; the engine prints S405/S404/
  S401/S403/S400 for the same fabrication rows. Identity is confirmed 1:1;
  the numbers differ by the S-numbering convention adopted 2026-09-14.
  Renumbering the drawing alone would disagree with the customer barlist.
- Flagged, NOT applied: "@5oc" on his markup vs "@6oc" rendered. The spacing
  text is input-driven (a_sp); his sheet was a 5" job, the audit case is a 6"
  job. Not a defect.

### 2026-09-19 · G2 Section C-C (printed sheet) · Dane arrow review

- Input: Dane's markup 2026-09-18 (`~/VistaSteel/Diagramcorrection/
  dane_new_arrows_2026-09-18.pdf`): keep fonts and sizes; arrows bigger and
  "more strategically spaced"; mark/description placement.
- Arrow scale: Waldo picked **B = 9 pt head, 1.0 pt shaft** (A 7/0.8, C 12/1.3
  rejected: C swallows the dots). In production for every sheet.
- Composition: **B** (400 plumb from above onto its dot, 506 plumb onto the
  hoop end, 503 on a clean run of the vertical between dots with the label
  nudged 4 pt to stay level, 505 level onto the mid-leg, S501 on the bar 6 pt
  off the dot, S500 level). S500/S501 "as A" = identical landing.
- New rule (Waldo, from 503 vs 500): a family SHOWN AS A LINE lands on clean
  line ink; a bar SHOWN END-ON AS A DOT lands on the correct dot (tip stops
  at the dot edge, 2.6 pt, so a 9 pt head does not cover it). Never normalize
  both to "nearest ink".
- Residual: MK 504's dot sits 3 pt from the hoop corner; no clean member of
  the family is reachable; left for a detailer hint.
- Controls: G2 H-H untouched (not rendered with the new scale).
- S500 check (2026-09-19): BM1 = Y-mat bars running in Y, spaced across X;
  C-C is cut across X, so BM1 is drawn end-on as the dots; zone `floor` is
  kind=dot. Genuine DOT target, left as shown. BM2 (X mat, "lying in the cut")
  is the line = S501.
- S500 placement (Waldo, 2026-09-19): the left-side label was NOT approved.
  Target type and label side are independent. Requested composition:
  S500 = label BELOW the slab, plumb leader UP, tip on the correct BM1 dot
  (dot semantics kept); S501 = label BELOW, plumb UP, tip on the BM2 bar
  (line semantics kept); the two labels sit under the 4'-0" region with
  clear horizontal separation, as on Dane's hand markup.
- S500/S501 routing (Waldo, 2026-09-19, FINAL): the "first dot / avoid the
  tail" reroute was tried and REVERTED. Frozen as in the reference sheet:
  S500 = label LEFT, level leader, tip at the edge of its anchor dot (the
  placer's BM1 dot); S501 = label BELOW right, plumb leader up, tip on a
  clean run of the BM2 line. No further passes on these two unless an
  estimator review flags them.
- Status: ENCODED 2026-09-19 (arrow 9 pt / 1.0 pt; all ten C-C placements
  frozen as rendered). How it is expressed, so nothing is per-mark:
  the arrow constants and the landing step (`TaggedDiagram._land`: dot
  tips stop 2.6 pt short of the dot centre; line tips move to the nearest
  clean run within 18 pt, squared with the label by a nudge of up to 6 pt)
  are global; 400 and 506 carry a `from:above` detailer hint on the C-C
  spec (`_sect_g2` extra_zones), and an end-on hint is strictly plumb, a
  slant only when the plumb spot is taken. MK 400 sits at the 30 pt reach
  (the reference had it 12 pt higher); everything else is as approved.
  Guard: `vistadetail/tests/test_shop_drawings.py::TestG2SectionCC`.

### 2026-09-19 · Junction Section A-A · roof composition (drafting only)

- Semantic targets unchanged (frozen 2026-09-18). Waldo picked
  **COMPOSITION A** over B: the whole roof re-laid with plumb/level leaders.
- Encoded as approach hints on the A-A spec (`_sect_junc_aa`):
  401 (U-bar dots) `from:right`, level, on the LAST regular dot before the
  seat ring (a leader from the right to a mid-row dot would run along the
  row: the 2026-09-14 row-end rule); S405 left `from:below-right`, right
  `from:above-right` (the outer long's end sits on a dot, so a level
  leader would cross it); S401 left, S404 both, 602 `from:below`, plumb;
  S401 right `from:right`, level.
- Placer rules promoted for it (both surfaces):
  - a single-axis hint is the approach: straight first, then the nearest
    slant on that side (PDF: `_swing`, cos^8; app: `strict` hints at
    W_SWING_STRICT, the hint vector taken from the zone's `from`, not the
    server's resolved pick);
  - the reach search does not stop at the first clear spot unless it is on
    the wanted side;
  - notes are placed in LABEL order (anchor + hint offset), per placement
    slot, so a note hinted above its row goes before the level note under
    it (S405-right / 401-right);
  - the app keeps labels out of the title band (`titleBand`, mirrors the
    PDF's `title_band`) and no longer counts paper above the title as
    "exterior";
  - the PDF placer penalises a leader through another note (and another
    leader through the new note), as the app already did.
- Residual, same as the approved A image: S404's plumb leaders pass the
  edge of the S401 (left) and 602 (right) note boxes. Recorded, not fixed.
- Controls: G2 C-C PDF placements identical (TestG2SectionCC); G2 H-H app
  unchanged; app C-C unchanged (its V1 state, with the 502 limitation).
- Flagged, NOT applied: the S-series numbering and @6oc questions above.
- Guard: `TestJunctionSectionAARoof`.

### 2026-09-19 · Single Box Culvert D80 · Dane's corrected barlist + section (APPROVED)

- Evidence: Dane's hand-corrected 5' x 2' (cover 10', flat, no notch)
  barlist and marked Complete Typical Section, 2026-09-13.
- Barlist: S401 renamed "Wall horizontal bars #4 @12" oc" (his strike);
  S403 invert i-bars = 20 ("3 extra each side + 14"); S404 roof i-bars =
  22 ("8 + 14 = 22"). 500/501/502/S400/S402/400 unchanged.
- Rule encoded (`_i_mat_qty`): #4 @ 12" mats top and bottom across
  S + 2*T2, per layer floor(width/12)+1; invert adds the D80 "3-#4 Typ"
  corner bundle (6), roof adds the D80 table 'i' count. The per-layer
  formula is DANE-DERIVED FROM THE ONE VERIFIED 5x2 CASE (7 + 7 = 14); it
  is not independently proven at other D80 sizes (8x6 now prints 26/31
  where the May gold note was unreadable). Re-verify on the next Dane D80.
- Drawing: every mark on the steel his arrows name; S400 and S404 called
  out from inside the box, 502/S401 from outside, 500/501 from the slab
  face, S403 from below. Frozen as the D80 physical reference.

### 2026-09-19 · Double Box Culvert D81 · PENDING DANE (not approved)

- Working physical model accepted by Waldo (b/e exterior wall, h center
  wall, LONG and SHORT f separate, wall #4 @12 separate from h, roof table
  i distinct from #4 @12, invert #4 @12 rows only, 501 -> roof lower a-bar
  line, 500 -> invert upper a-bar line, e -> exterior inner line, h ->
  center wall line, longitudinals as dots).
- NOT frozen, awaiting Dane: LONG f one bar or lapped per barrel; a-bars
  one bar or lapped; h-bar shape/length; #4 Tot 3 on 10'-14'; whether the
  roof #4 longitudinals share one fabrication mark. The rules committed as
  WIP (S401 @12 on 6 faces, S402/S403 counts) are review-flagged
  proposals and must not be treated as approved output.

### 2026-11-07 · All PDF shop sheets · leaders leave from the MK text (CL-23) · controls exempt, rest PENDING WALDO

- Dane (9-18 arrow sheet `reviews/dane-diagram-corrections/dane_new_arrows_2026-09-18.pdf`,
  9-20 twice): a leader runs from the "MK nnn" text, like a hand note. The
  app does this since 0dcad4e (2026-10-19, `tagPlacement.tailOnMark`); the
  PDF still left from the label box edge.
- Rule (`web/pdf_shopdrawings.py` `tail_on_mark`, same cases as the app):
  bar level with or above the mark -> leave from the MK text's facing side;
  bar below -> from the MK text's left/right end, with a level shoulder past
  the spacing line when the straight shaft would cut it. PDF-only addition:
  when the bar is nearly straight below, the shoulder runs just far enough
  to clear the spacing line's corner (<= 30 pt); otherwise the old box-edge
  leader is kept. Label placement, landings and arrowheads are unchanged.
- Kept on the box edge: detailer plumb call-outs (`from:above` /
  `from:below`, e.g. G2 C-C 400/506) and label nudges, since those were set
  to square the box-edge leader.
- CONTROL VIEWS UNCHANGED (Waldo, 2026-11-07): G2 C-C, G2 H-H and Junction
  A-A keep their approved box-edge leaders (`FROZEN_TAIL_VIEWS`); their
  sheets render pixel-identical to origin/main. The MK-text version of
  those three is shown for a later visual pick, not applied. Open points
  from that review: Junction A-A upper S403 runs down its label border;
  G2 H-H 400 doubles back past the label. Passing the crossing/ink checks
  is not approval. Before/after renders:
  `reviews/classic_dev_2026-11-07/CL23_pdf_leaders_from_mk/` (frozen views
  in `frozen_views/`).
- Guards: `TestTailOnMarkRule`, `TestLeadersLeaveFromTheMark`,
  `test_detailer_hinted_leaders_keep_the_box_edge`.

## Rejected rule candidates (evidence)

- Global leader endpoint standoff (2026-09-18): fixed the blobs but made heads
  float, moved H-H MK 400 and did not solve 505. Rejected.
- Tag-to-ink breathing zone / perpendicular-approach preference (2026-09-17/18):
  moved approved H-H labels into the section. Rejected.

## Known limitations recorded

- G2 C-C MK 502: label width vs gutter; every in-reach spot is on the pipe
  ring. Route: view-specific detailer hint, abbreviation/wrapping or gutter
  geometry (see tagPlacement.ts).
