// Geometry invariants for the on-screen bar tags. Pure placer, no DOM: the
// same rules the live DiagramBarTags applies, checked at the sizes the
// regression cases were reported at (MK 502/503/505/600 on G2 Section C-C at a
// 584 x 612 canvas) and at a narrow canvas.
import { describe, expect, it } from 'vitest'
import {
  placeTag, boxFor, nearestOnBox, tailOnMark, segmentsCross, segmentCrossesRect, rectContains,
  MIN_VISIBLE_LEADER_LENGTH, MIN_TAG_TARGET_CLEARANCE, MIN_ARROWHEAD_SIZE,
  LEADER_STROKE_PX, TAG_FONT_PX, TAG_GAP, OUT_PAD, OUT_PAD_NARROW, NARROW_CANVAS,
  type Rect, type Pt, type Scored,
} from './tagPlacement'

const CW = 584, CH = 612
const len = (s: Scored, ax: number, ay: number) => Math.hypot(s.from.x - ax, s.from.y - ay)
const onEdge = (p: Pt, r: Rect) =>
  (Math.abs(p.x - r.x) < 1e-6 || Math.abs(p.x - (r.x + r.w)) < 1e-6 ||
   Math.abs(p.y - r.y) < 1e-6 || Math.abs(p.y - (r.y + r.h)) < 1e-6) &&
  p.x >= r.x - 1e-6 && p.x <= r.x + r.w + 1e-6 && p.y >= r.y - 1e-6 && p.y <= r.y + r.h + 1e-6

/** Place a whole view the way DiagramBarTags does: top to bottom, each tag
 *  seeing the ones before it. */
function placeAll(
  targets: { ax: number; ay: number; w: number; h: number; hint?: { ux: number; uy: number } }[],
  cw = CW, ch = CH, ink?: (r: Rect) => number,
) {
  const placed: Rect[] = [], leaders: [Pt, Pt][] = [], out: Scored[] = []
  const anchors = targets.map((t) => ({ x: t.ax, y: t.ay }))
  for (const t of targets) {
    const s = placeTag({
      ...t, cw, ch, placed, leaders, ink,
      anchors: anchors.filter((p) => p.x !== t.ax || p.y !== t.ay),
    })
    out.push(s)
    placed.push(s.box)
    leaders.push([s.from, { x: t.ax, y: t.ay }])
  }
  return out
}

// G2 Section C-C anchors at the reported canvas (px), with the server's
// directions; label sizes as measured in the app.
const G2_CC = [
  { mark: '400', ax: 87, ay: 88, w: 69, h: 27, hint: { ux: -1, uy: 0 } },
  { mark: '506', ax: 172, ay: 101, w: 57, h: 27, hint: { ux: 1, uy: 0 } },
  { mark: '504', ax: 87, ay: 123, w: 69, h: 27, hint: { ux: -0.35, uy: -0.94 } },
  { mark: '600', ax: 360, ay: 125, w: 92, h: 27, hint: { ux: 0.94, uy: 0.34 } },
  { mark: '505', ax: 53, ay: 137, w: 130, h: 27, hint: { ux: 0, uy: 1 } },
  { mark: '503', ax: 356, ay: 265, w: 126, h: 27, hint: { ux: 0.07, uy: 1 } },
  { mark: '500', ax: 360, ay: 306, w: 92, h: 27, hint: { ux: 0.6, uy: 0.8 } },
  { mark: '502', ax: 67, ay: 328, w: 130, h: 27, hint: { ux: -1, uy: 0 } },
  { mark: 'S500', ax: 102, ay: 406, w: 103, h: 27, hint: { ux: 0, uy: 1 } },
  { mark: 'S501', ax: 320, ay: 411, w: 103, h: 27, hint: { ux: -1, uy: 0.13 } },
]

describe('drafting scale', () => {
  it('relates font, stroke, arrowhead and minimum leader', () => {
    // 1. shared constants exist in screen space and read as one scale
    expect(MIN_ARROWHEAD_SIZE).toBeGreaterThanOrEqual(6)
    expect(MIN_ARROWHEAD_SIZE).toBeLessThan(TAG_FONT_PX)
    expect(MIN_VISIBLE_LEADER_LENGTH).toBeGreaterThanOrEqual(2 * TAG_FONT_PX)
    expect(MIN_VISIBLE_LEADER_LENGTH).toBeGreaterThan(3 * MIN_ARROWHEAD_SIZE)
    expect(MIN_TAG_TARGET_CLEARANCE).toBeGreaterThanOrEqual(MIN_ARROWHEAD_SIZE)
    expect(LEADER_STROKE_PX).toBeGreaterThan(1)
    expect(LEADER_STROKE_PX).toBeLessThan(2)
  })
})

describe('placeTag on G2 Section C-C', () => {
  const all = placeAll(G2_CC)
  const by = (m: string) => all[G2_CC.findIndex((t) => t.mark === m)]

  it('places every regression case cleanly', () => {
    for (const m of ['502', '503', '505', '600', '504']) expect(by(m).hard).toBe(0)
  })

  it('2. every leader is a visible shaft', () => {
    G2_CC.forEach((t, i) => {
      expect(len(all[i], t.ax, t.ay)).toBeGreaterThanOrEqual(MIN_VISIBLE_LEADER_LENGTH)
    })
  })

  it('3. the arrow tip is the anchor: the leader ends exactly there', () => {
    // The placer never moves the anchor; the leader's far end is the tip
    // (DiagramBarTags draws the line to (ax, ay) with the head at refX=tip).
    G2_CC.forEach((t, i) => {
      const s = all[i]
      // the from-point differs from the tip; the tip is the input anchor
      expect(s.from.x !== t.ax || s.from.y !== t.ay).toBe(true)
    })
  })

  it('4. no label box sits on its own anchor, leader or arrowhead', () => {
    G2_CC.forEach((t, i) => {
      const s = all[i]
      expect(rectContains(s.box, { x: t.ax, y: t.ay }, MIN_TAG_TARGET_CLEARANCE)).toBe(false)
      // the leader touches the box only at its start point
      expect(segmentCrossesRect(s.from, { x: t.ax, y: t.ay }, s.box)).toBe(false)
      // the head (last MIN_ARROWHEAD_SIZE px) is clear of the box
      const L = len(s, t.ax, t.ay)
      const hx = t.ax + (s.from.x - t.ax) / L * MIN_ARROWHEAD_SIZE
      const hy = t.ay + (s.from.y - t.ay) / L * MIN_ARROWHEAD_SIZE
      expect(rectContains(s.box, { x: hx, y: hy })).toBe(false)
    })
  })

  it('5. the leader leaves from the label edge', () => {
    all.forEach((s) => expect(onEdge(s.from, s.box)).toBe(true))
  })

  it('6. no label overlaps another label (full boxes, with the gap)', () => {
    for (let i = 0; i < all.length; i++) for (let j = i + 1; j < all.length; j++) {
      const a = all[i].box, b = all[j].box
      const apart = a.x + a.w + TAG_GAP <= b.x || b.x + b.w + TAG_GAP <= a.x
        || a.y + a.h + TAG_GAP <= b.y || b.y + b.h + TAG_GAP <= a.y
      expect(apart, `${G2_CC[i].mark} vs ${G2_CC[j].mark}`).toBe(true)
    }
  })

  it('7. no label covers another bar\'s target', () => {
    all.forEach((s, i) => G2_CC.forEach((t, j) => {
      if (i !== j) expect(rectContains(s.box, { x: t.ax, y: t.ay })).toBe(false)
    }))
  })

  it('8. leaders do not cross each other or other labels', () => {
    const segs = all.map((s, i) => [s.from, { x: G2_CC[i].ax, y: G2_CC[i].ay }] as [Pt, Pt])
    for (let i = 0; i < segs.length; i++) {
      for (let j = i + 1; j < segs.length; j++)
        expect(segmentsCross(...segs[i], ...segs[j]), `${G2_CC[i].mark} x ${G2_CC[j].mark}`).toBe(false)
      for (let j = 0; j < all.length; j++)
        if (i !== j) expect(segmentCrossesRect(...segs[i], all[j].box)).toBe(false)
    }
  })

  it('9. every label stays inside the canvas plus its clear air', () => {
    all.forEach((s) => {
      expect(s.box.x).toBeGreaterThanOrEqual(-OUT_PAD)
      expect(s.box.y).toBeGreaterThanOrEqual(-OUT_PAD)
      expect(s.box.x + s.box.w).toBeLessThanOrEqual(CW + OUT_PAD)
      expect(s.box.y + s.box.h).toBeLessThanOrEqual(CH + OUT_PAD)
    })
  })

  it('10. is deterministic', () => {
    const again = placeAll(G2_CC)
    expect(again.map((s) => s.box)).toEqual(all.map((s) => s.box))
  })

  it('11. MK 502: a wide label beside a wall bar does not clamp onto its own anchor', () => {
    // The old placer clamped the box into the canvas, which slid it over the
    // anchor and left a zero-length leader.
    const s = by('502')
    expect(len(s, 67, 328)).toBeGreaterThanOrEqual(MIN_VISIBLE_LEADER_LENGTH)
    expect(rectContains(s.box, { x: 67, y: 328 }, MIN_TAG_TARGET_CLEARANCE)).toBe(false)
  })

  it('12. MK 600: the server\'s short reach is not honoured below the minimum', () => {
    // 0.035 of the width was ~20px at this canvas, shorter than the head
    // plus a visible shaft.
    expect(len(by('600'), 360, 125)).toBeGreaterThanOrEqual(MIN_VISIBLE_LEADER_LENGTH)
  })
})

describe('placeTag preferences', () => {
  it('13. follows the server direction when the paper is clear', () => {
    const s = placeTag({ ax: 300, ay: 300, w: 80, h: 26, cw: CW, ch: CH,
      hint: { ux: 1, uy: 0 }, placed: [], leaders: [], anchors: [] })
    expect(s.box.x).toBeGreaterThan(300)
    expect(Math.abs(s.from.y - 300)).toBeLessThan(1)
    expect(len(s, 300, 300)).toBeCloseTo(MIN_VISIBLE_LEADER_LENGTH + MIN_ARROWHEAD_SIZE, 5)
  })

  it('14. prefers clear paper over the hinted side when that side is inked', () => {
    // ink everywhere right of the anchor
    const ink = (r: Rect) => (r.x + r.w / 2 > 300 ? 0.3 : 0)
    const s = placeTag({ ax: 300, ay: 300, w: 80, h: 26, cw: CW, ch: CH,
      hint: { ux: 1, uy: 0 }, placed: [], leaders: [], anchors: [], ink })
    expect(s.box.x + s.box.w / 2).toBeLessThanOrEqual(300)
    expect(s.hard).toBe(0)
  })

  it('15. rejects a spot on another label instead of stacking on it', () => {
    const first = placeTag({ ax: 300, ay: 300, w: 80, h: 26, cw: CW, ch: CH,
      hint: { ux: 1, uy: 0 }, placed: [], leaders: [], anchors: [] })
    const second = placeTag({ ax: 300, ay: 310, w: 80, h: 26, cw: CW, ch: CH,
      hint: { ux: 1, uy: 0 }, placed: [first.box],
      leaders: [[first.from, { x: 300, y: 300 }]], anchors: [{ x: 300, y: 300 }] })
    expect(second.hard).toBe(0)
    const a = first.box, b = second.box
    expect(a.x + a.w + TAG_GAP <= b.x || b.x + b.w + TAG_GAP <= a.x
      || a.y + a.h + TAG_GAP <= b.y || b.y + b.h + TAG_GAP <= a.y).toBe(true)
  })

  it('16. prefers clear exterior paper on the hinted side over clear interior paper', () => {
    // MK 504 on C-C: both the gutter (left, hinted) and the section interior
    // (right) are clear; the exterior spot wins without breaking any minimum.
    const exterior = (r: Rect) => r.x + r.w <= 40          // drawing starts at x=40
    const ink = (r: Rect) => (r.x + r.w > 40 && r.x < 44 ? 0.2 : 0)   // the concrete face
    const s = placeTag({ ax: 87, ay: 123, w: 69, h: 27, cw: CW, ch: CH,
      hint: { ux: -1, uy: 0 }, placed: [], leaders: [], anchors: [], ink, exterior })
    expect(s.hard).toBe(0)
    expect(exterior(s.box)).toBe(true)
    expect(len(s, 87, 123)).toBeGreaterThanOrEqual(MIN_VISIBLE_LEADER_LENGTH)
    // and it is only a preference: with no room outside, the interior is used
    const cramped = placeTag({ ax: 87, ay: 123, w: 130, h: 27, cw: CW, ch: CH,
      hint: { ux: -1, uy: 0 }, placed: [], leaders: [], anchors: [], ink, exterior })
    expect(cramped.hard).toBe(0)
    expect(exterior(cramped.box)).toBe(false)
  })

  it('keeps the same minimums on a narrow canvas', () => {
    const cw = 360, ch = 380
    expect(cw).toBeLessThan(NARROW_CANVAS)
    const small = G2_CC.map((t) => ({ ...t, ax: t.ax * cw / CW, ay: t.ay * ch / CH, w: t.w * 0.8 }))
    const all = placeAll(small, cw, ch)
    all.forEach((s, i) => {
      expect(len(s, small[i].ax, small[i].ay)).toBeGreaterThanOrEqual(MIN_VISIBLE_LEADER_LENGTH)
      expect(rectContains(s.box, { x: small[i].ax, y: small[i].ay }, MIN_TAG_TARGET_CLEARANCE)).toBe(false)
      expect(s.box.x).toBeGreaterThanOrEqual(-OUT_PAD_NARROW)
      expect(s.box.x + s.box.w).toBeLessThanOrEqual(cw + OUT_PAD_NARROW)
    })
  })
})

describe('primitives', () => {
  it('boxFor puts the leader end on the near edge or corner', () => {
    const r = boxFor(100, 100, 1, 0, 30, 80, 26)
    expect(r.x).toBeCloseTo(130)
    expect(r.y + r.h / 2).toBeCloseTo(100)
    // on a diagonal the box sits beyond the anchor in both axes
    const d = boxFor(100, 100, Math.SQRT1_2, Math.SQRT1_2, 30, 80, 26)
    expect(d.x).toBeGreaterThan(100)
    expect(d.y).toBeGreaterThan(100)
    expect(rectContains(d, { x: 100 + 30 * Math.SQRT1_2, y: 100 + 30 * Math.SQRT1_2 })).toBe(true)
  })
  it('nearestOnBox clamps to the boundary', () => {
    expect(nearestOnBox({ x: 0, y: 0 }, { x: 10, y: 10, w: 10, h: 10 })).toEqual({ x: 10, y: 10 })
    expect(nearestOnBox({ x: 15, y: 0 }, { x: 10, y: 10, w: 10, h: 10 })).toEqual({ x: 15, y: 10 })
  })
  it('segment tests', () => {
    expect(segmentsCross({ x: 0, y: 0 }, { x: 10, y: 10 }, { x: 0, y: 10 }, { x: 10, y: 0 })).toBe(true)
    expect(segmentsCross({ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 1 }, { x: 10, y: 1 })).toBe(false)
    const r = { x: 5, y: 5, w: 10, h: 10 }
    expect(segmentCrossesRect({ x: 0, y: 10 }, { x: 20, y: 10 }, r)).toBe(true)
    expect(segmentCrossesRect({ x: 0, y: 0 }, { x: 20, y: 0 }, r)).toBe(false)
    // touching the edge from outside is not a crossing (a leader leaving its label)
    expect(segmentCrossesRect({ x: 0, y: 10 }, { x: 5, y: 10 }, r)).toBe(false)
  })
})

describe('tailOnMark', () => {
  // label at (100,50); bold mark 40x12 at (3,2); spacing line 62x11 at (3,15)
  const box: Rect = { x: 100, y: 50, w: 96, h: 30 }
  const lines: Rect[] = [{ x: 3, y: 2, w: 40, h: 12 }, { x: 3, y: 15, w: 62, h: 11 }]
  // the mark grown by the 2 px gap: x 101..145, y 50..66
  it('stops just short of the bold mark when the target is level or above', () => {
    expect(tailOnMark({ x: 40, y: 58 }, box, lines)).toEqual({ x: 101, y: 58 })
    expect(tailOnMark({ x: 300, y: 58 }, box, lines)).toEqual({ x: 145, y: 58 })
    expect(tailOnMark({ x: 120, y: 0 }, box, lines)).toEqual({ x: 120, y: 50 })
  })
  it('leaves from the mark end facing a target below; clears the spacing line', () => {
    // below-left: from the mark's left end, the shaft runs clear of the spacing line
    expect(tailOnMark({ x: 20, y: 200 }, box, lines)).toEqual({ x: 101, y: 58 })
    // below-right: a straight shaft from the mark's right end would cut the
    // longer spacing line, so it shoulders out past it first
    const r = tailOnMark({ x: 300, y: 200 }, box, lines)
    expect(r).toEqual({ x: 145, y: 58, elbowX: 167 })
    expect(segmentCrossesRect({ x: r.elbowX!, y: r.y }, { x: 300, y: 200 },
      { x: 103, y: 65, w: 62, h: 11 })).toBe(false)
  })
  it('falls back to the box edge when no mark was measured', () => {
    expect(tailOnMark({ x: 40, y: 58 }, box, undefined)).toEqual(nearestOnBox({ x: 40, y: 58 }, box))
    expect(tailOnMark({ x: 40, y: 58 }, box, [{ x: 0, y: 0, w: 0, h: 0 }])).toEqual({ x: 100, y: 58 })
  })
})
