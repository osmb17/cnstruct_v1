// Geometry for the on-screen bar tags: where a label sits relative to the bar
// it names and how its leader runs. Pure functions, canvas pixels, y down.
//
// The semantic decision (WHICH bar a mark points at) is the server's: the
// anchor arrives from web/ink_anchors.py and nothing here moves it. This
// module only decides where the label hangs, under one drafting scale so the
// call reads the same at every panel width:
//
//   - the arrow TIP is the anchor, always;
//   - the leader is a visible shaft, never shorter than MIN_VISIBLE_LEADER_LENGTH;
//   - the label box keeps MIN_TAG_TARGET_CLEARANCE of air from its own anchor,
//     so it can never sit on the steel it calls or on its own leader;
//   - the leader leaves the label from the point on its edge nearest the bar;
//   - labels never overlap each other, prefer clear paper, and prefer a flat
//     or diagonal approach into whitespace over a steep one.
//
// The printed sheet (web/pdf_shopdrawings.TaggedDiagram) applies the same
// scale in points; its constants are listed beside these so the two stay in
// step without one importing the other.

/** Tag font size the scale is derived from (App.css .bar-tag-mark, detailing). */
export const TAG_FONT_PX = 11
/** Shortest leader shaft that still reads as a leader (about 2 lines of text). */
export const MIN_VISIBLE_LEADER_LENGTH = 24
/** Clear air between the label box and the anchor it points at. */
export const MIN_TAG_TARGET_CLEARANCE = 10
/** Arrowhead length along the leader, in screen px, at every zoom. */
export const MIN_ARROWHEAD_SIZE = 7
/** Leader stroke width. */
export const LEADER_STROKE_PX = 1.3
/** Gap kept between neighbouring labels. */
export const TAG_GAP = 4

/** How far a label may sit outside the drawing's own box (the canvas is the
 *  image). Narrow panels get less, so nothing is clipped by the viewport. */
export const OUT_PAD = 40
export const OUT_PAD_NARROW = 12
export const NARROW_CANVAS = 420

export interface Rect { x: number; y: number; w: number; h: number }
export interface Pt { x: number; y: number }

export interface Candidate {
  /** label box */
  box: Rect
  /** leader start on the box edge */
  from: Pt
  /** unit direction anchor -> label */
  ux: number
  uy: number
  reach: number
}

export interface PlaceInput {
  /** anchor (arrow tip), canvas px */
  ax: number
  ay: number
  /** label size */
  w: number
  h: number
  /** canvas size */
  cw: number
  ch: number
  /** server-suggested direction (unit, y down); optional */
  hint?: { ux: number; uy: number } | null
  /** the hint is a detailer's approach (a "from:" on the zone), not the
   *  placer's own outward guess: hold to it, slant only when the straight
   *  spot is taken */
  strict?: boolean
  /** canvas y the drawing's title band ends at: no label above it (the
   *  strip is the section's name, not clear paper, and the space above the
   *  canvas is off the sheet) */
  titleBottom?: number
  /** boxes already placed (other labels) */
  placed: Rect[]
  /** leaders already placed (other labels), as [from, tip] */
  leaders: [Pt, Pt][]
  /** every anchor on the view (other bars' targets a label must not cover) */
  anchors: Pt[]
  /** fraction of ink under a rect, 0..1; optional (no image sampled yet) */
  ink?: (r: Rect) => number
  /** number of ink runs (lines) a segment crosses; optional */
  inkAlong?: (a: Pt, b: Pt) => number
  /** true when a rect lies wholly outside the drawing's ink extents; optional */
  exterior?: (r: Rect) => boolean
}

const rectsOverlap = (a: Rect, b: Rect, gap = 0) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap

export const rectContains = (r: Rect, p: Pt, pad = 0) =>
  p.x >= r.x - pad && p.x <= r.x + r.w + pad && p.y >= r.y - pad && p.y <= r.y + r.h + pad

const cross = (o: Pt, a: Pt, b: Pt) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)

/** Proper segment intersection (touching at an endpoint does not count). */
export function segmentsCross(a: Pt, b: Pt, c: Pt, d: Pt): boolean {
  const d1 = cross(c, d, a), d2 = cross(c, d, b), d3 = cross(a, b, c), d4 = cross(a, b, d)
  return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))
}

/** Does the segment pass through the rect's interior (not just touch its edge)? */
export function segmentCrossesRect(a: Pt, b: Pt, r: Rect): boolean {
  const inside = (p: Pt) => p.x > r.x && p.x < r.x + r.w && p.y > r.y && p.y < r.y + r.h
  if (inside(a) || inside(b)) return true
  const c = [
    { x: r.x, y: r.y }, { x: r.x + r.w, y: r.y },
    { x: r.x + r.w, y: r.y + r.h }, { x: r.x, y: r.y + r.h },
  ]
  for (let i = 0; i < 4; i++) if (segmentsCross(a, b, c[i], c[(i + 1) % 4])) return true
  return false
}

/** Where the ray from `p` along (ux,uy) meets the box: the leader's start.
 *  The box is placed so that the ray hits it, so a hit always exists; the
 *  nearest-edge clamp is the fallback for a box the ray somehow misses. */
export function rayBoxEntry(p: Pt, ux: number, uy: number, r: Rect): Pt {
  let best: Pt | null = null, bestT = Infinity
  const edges: [Pt, Pt][] = [
    [{ x: r.x, y: r.y }, { x: r.x + r.w, y: r.y }],
    [{ x: r.x + r.w, y: r.y }, { x: r.x + r.w, y: r.y + r.h }],
    [{ x: r.x + r.w, y: r.y + r.h }, { x: r.x, y: r.y + r.h }],
    [{ x: r.x, y: r.y + r.h }, { x: r.x, y: r.y }],
  ]
  for (const [a, b] of edges) {
    const ex = b.x - a.x, ey = b.y - a.y
    const den = ux * ey - uy * ex
    if (Math.abs(den) < 1e-9) continue
    const t = ((a.x - p.x) * ey - (a.y - p.y) * ex) / den
    const s = ((a.x - p.x) * uy - (a.y - p.y) * ux) / den
    if (t >= 0 && s >= -1e-9 && s <= 1 + 1e-9 && t < bestT) {
      bestT = t
      best = { x: p.x + ux * t, y: p.y + uy * t }
    }
  }
  return best ?? {
    x: Math.min(Math.max(p.x, r.x), r.x + r.w),
    y: Math.min(Math.max(p.y, r.y), r.y + r.h),
  }
}

/** Label box for a leader end `P = anchor + u * reach`: centred on P, then
 *  shifted so P lies on the edge (or corner) facing the anchor. `slide`
 *  (-0.5..0.5) moves the box along that edge, so a wide label can hang past
 *  a target its leader meets near one end, the way a hand note does when
 *  the margin is tight. */
export function boxFor(ax: number, ay: number, ux: number, uy: number, reach: number,
                       w: number, h: number, slide = 0): Rect {
  const px = ax + ux * reach, py = ay + uy * reach
  const r = { x: px - w / 2 + ux * (w / 2), y: py - h / 2 + uy * (h / 2), w, h }
  // slide along the axis the leader is least aligned with
  if (Math.abs(ux) >= Math.abs(uy)) r.y += slide * h
  else r.x += slide * w
  return r
}

/** Point on the box boundary nearest `p`: where the leader leaves the label. */
export function nearestOnBox(p: Pt, r: Rect): Pt {
  return {
    x: Math.min(Math.max(p.x, r.x), r.x + r.w),
    y: Math.min(Math.max(p.y, r.y), r.y + r.h),
  }
}

/** Where a leader leaves its label: just off the bold MK mark. `lines` are
 *  the label's measured text lines relative to its top-left, mark first,
 *  then the spacing line. The tail stops `gap` px from the mark's letters
 *  (close, not on them), on the mark's side facing the target. A target
 *  below the mark is reached from the mark's left or right end; when that
 *  shaft would run through the spacing line, it first runs level past the
 *  spacing line's end (`elbowX`), like a hand note's shoulder. No measured
 *  mark -> the label box edge, as before. */
export function tailOnMark(p: Pt, box: Rect, lines: Rect[] | undefined, gap = 2):
  Pt & { elbowX?: number } {
  const m = lines?.[0]
  if (!m || !(m.w > 0 && m.h > 0)) return nearestOnBox(p, box)
  const mark = { x: box.x + m.x - gap, y: box.y + m.y - gap, w: m.w + 2 * gap, h: m.h + 2 * gap }
  if (p.y <= mark.y + mark.h) return nearestOnBox(p, mark)        // level with or above the mark
  const f = lines?.[1]
  const fam = f && f.w > 0 && f.h > 0 ? { x: box.x + f.x, y: box.y + f.y, w: f.w, h: f.h } : null
  const left = p.x < mark.x + mark.w / 2
  const from = { x: left ? mark.x : mark.x + mark.w, y: mark.y + mark.h / 2 }
  if (!fam || !segmentCrossesRect(from, p, fam)) return from
  const elbowX = left ? Math.min(from.x, fam.x - gap) : Math.max(from.x, fam.x + fam.w + gap)
  if (!segmentCrossesRect({ x: elbowX, y: from.y }, p, fam)) return { ...from, elbowX }
  return nearestOnBox(p, mark)                                     // no clean way round: nearest mark edge
}

// Sixteen compass directions; the hint is inserted first and the rest are
// ordered by how far they swing from it.
const RING: [number, number][] = []
for (let k = 0; k < 16; k++) {
  const a = (k / 16) * Math.PI * 2
  RING.push([Math.cos(a), Math.sin(a)])
}

/** Screen-space reaches tried, shortest first. */
export const REACHES = [0, 8, 16, 26, 38, 52, 70, 92, 118]
  .map((r) => r + MIN_VISIBLE_LEADER_LENGTH + MIN_ARROWHEAD_SIZE)
/** Slides along the near edge tried, centred first. */
const SLIDES = [0, -0.3, 0.3, -0.5, 0.5]

/** Weights. Covering linework costs more than another inch of reach, but a
 *  leader that wanders across the section costs too. */
const W_REACH = 1.5         // per px of reach
const LONG_REACH = 56       // beyond this a leader starts to wander: quadratic cost
const W_LONG = 0.4
const W_INK_BOX = 6000      // a hairline under the label outweighs a much longer leader
const W_EXTERIOR = -120     // clear paper outside the drawing, on the hinted side
// Known limitation (2026-09-17): G2 Section C-C MK 502. Target, leader and
// tip are right; the label grazes the pipe ring because a 130 px label does
// not fit the 88 px gutter and every in-reach interior spot is on the ring.
// A breathing zone around the box (ink within a few px of the edge) was tried
// at several weights: it moved approved H-H labels into the section for no
// visual gain and did not free 502. Not used. If 502 needs another pass, the
// route is a view-specific detailer hint, selective abbreviation/wrapping or
// gutter/layout geometry, not more rules in this placer.
const W_INK_LEADER = 80     // per line the leader crosses on its way in
const W_SWING = 80          // per radian off the server's direction (outward, clear side)
// A detailer hint is the approach (Waldo, 2026-09-19: G2 C-C 400/506,
// Junction A-A roof): a 20-degree slant costs about a reach step, a quarter
// turn costs more than covering ink, so a hinted note goes straight unless
// that spot is occupied, and then takes the nearest slant on its side.
const W_SWING_STRICT = 900
const W_STEEP = 30          // near-vertical leader without a vertical hint
const W_CROSSING = 60
const W_SLIDE = 12          // per unit of slide (a centred leader reads best)
const W_HARD = 1000

export interface Scored extends Candidate {
  score: number
  hard: number   // count of hard-rule violations (0 = clean)
}

// Check through a typed parameter: nested-loop assignments to best are not
// reliably narrowed at the outer loop's stopping condition by TypeScript.
function canStopReaching(candidate: Scored | null): boolean {
  return candidate !== null && candidate.hard === 0
    && candidate.score - candidate.reach * W_REACH < 20
}

/** Pick where one label sits. Returns the best clean candidate, or, when
 *  every spot violates something, the least bad one (so a crowded view
 *  still tags every bar), with `hard` > 0 so callers can tell. */
export function placeTag(inp: PlaceInput): Scored {
  const { ax, ay, w, h, cw, ch, placed, leaders, anchors } = inp
  const outPad = cw < NARROW_CANVAS ? OUT_PAD_NARROW : OUT_PAD
  const hint = inp.hint && (inp.hint.ux || inp.hint.uy)
    ? (() => { const n = Math.hypot(inp.hint!.ux, inp.hint!.uy); return [inp.hint!.ux / n, inp.hint!.uy / n] as [number, number] })()
    : null
  const dirs: [number, number][] = hint ? [hint, ...RING] : RING.slice()
  const ang = (d: [number, number]) => hint
    ? Math.acos(Math.max(-1, Math.min(1, d[0] * hint[0] + d[1] * hint[1])))
    : 0
  dirs.sort((a, b) => ang(a) - ang(b))
  const tip = { x: ax, y: ay }

  let best: Scored | null = null
  for (const reach of REACHES) {
    for (const [ux, uy] of dirs) {
      for (const slide of SLIDES) {
        const box = boxFor(ax, ay, ux, uy, reach, w, h, slide)
        if (box.x < -outPad || box.y < -outPad || box.x + w > cw + outPad || box.y + h > ch + outPad) continue
        const from = nearestOnBox(tip, box)
        const len = Math.hypot(from.x - ax, from.y - ay)
        // hard rules
        let hard = 0
        if (rectContains(box, tip, MIN_TAG_TARGET_CLEARANCE)) hard += 4       // covers its own target
        if (len < MIN_VISIBLE_LEADER_LENGTH) hard += 4
        if (inp.titleBottom !== undefined && box.y < inp.titleBottom) hard += 4  // into the title
        for (const p of anchors) if (rectContains(box, p, MIN_TAG_TARGET_CLEARANCE / 2)) hard += 3
        for (const o of placed) if (rectsOverlap(box, o, TAG_GAP)) hard += 2
        let crossings = 0
        for (const o of placed) if (segmentCrossesRect(from, tip, o)) crossings += 1
        for (const [f, t] of leaders) if (segmentsCross(from, tip, f, t)) crossings += 1
        for (const [f, t] of leaders) if (segmentCrossesRect(f, t, box)) crossings += 1
        // soft score, on the leader as it will actually run
        const lx = (from.x - ax) / (len || 1), ly = (from.y - ay) / (len || 1)
        const inkBox = inp.ink ? inp.ink(box) : 0
        // exterior whitespace on the side the server pointed to beats the
        // same paper inside the section
        const onHint = hint ? (lx * hint[0] + ly * hint[1]) > 0.5 : false
        const exterior = onHint && inp.exterior ? inp.exterior(box) : false
        const inkLead = inp.inkAlong ? inp.inkAlong(from, tip) : 0
        const swing = ang([lx, ly])
        const steep = Math.abs(ly) > 0.92 && !(hint && Math.abs(hint[1]) > 0.92) && !inp.strict ? 1 : 0
        const wSwing = inp.strict && hint ? W_SWING_STRICT : W_SWING
        const over = Math.max(0, len - LONG_REACH)
        const score = reach * W_REACH + over * over * W_LONG
          + inkBox * W_INK_BOX + inkLead * W_INK_LEADER
          + (exterior ? W_EXTERIOR : 0)
          + swing * wSwing + steep * W_STEEP
          + crossings * W_CROSSING
          + Math.abs(slide) * 2 * W_SLIDE
          + hard * W_HARD
        if (!best || score < best.score) best = { box, from, ux: lx, uy: ly, reach, score, hard }
      }
    }
    // nearest clean paper wins; do not keep reaching once we have it
    if (canStopReaching(best)) break
  }
  if (!best) {
    // canvas smaller than the label: park it beside the anchor, still clear
    const box = boxFor(ax, ay, 1, 0, REACHES[0], w, h)
    best = { box, from: nearestOnBox(tip, box), ux: 1, uy: 0, reach: REACHES[0], score: 1e9, hard: 1 }
  }
  return best
}
