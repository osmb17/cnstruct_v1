// Graphic landing vs semantic anchor (leaderLanding.ts), on synthetic strokes
// shaped like the G2 Section C-C cases that were approved visually on
// 2026-09-18: MK 503 (503-A) and MK 505 (505-B).
import { describe, expect, it } from 'vitest'
import { resolveLanding, MAX_LANDING_SHIFT, type InkProbe } from './leaderLanding'
import type { Rect } from './tagPlacement'

/** A vertical bar line of half-width `lw` at x=lx from y0..y1, with section
 *  dots of radius `r` centred on it at the given ys. */
function vbar(lx: number, y0: number, y1: number, dots: number[], lw = 1.2, r = 3.2): InkProbe {
  return {
    ink: (x, y) => {
      if (y >= y0 && y <= y1 && Math.abs(x - lx) <= lw) return true
      return dots.some((dy) => Math.hypot(x - lx, y - dy) <= r)
    },
  }
}
/** The same for a horizontal bar. */
function hbar(ly: number, x0: number, x1: number, dots: number[], lw = 1.2, r = 3.2): InkProbe {
  return {
    ink: (x, y) => {
      if (x >= x0 && x <= x1 && Math.abs(y - ly) <= lw) return true
      return dots.some((dx) => Math.hypot(x - dx, y - ly) <= r)
    },
  }
}
const nearDot = (a: number, dots: number[], r = 3.2) => dots.some((d) => Math.abs(a - d) <= r)

describe('MK 503, grate-side verts (vline with crossing-bar dots)', () => {
  // bar at x=356, dots at 241/269/306; the anchor's nominal y=265 sits on the
  // 269 dot's edge; label already placed at (387,251) 126x27
  const dots = [241, 269, 306]
  const probe = vbar(356, 150, 420, dots)
  const box: Rect = { x: 387, y: 251, w: 126, h: 27 }
  const L = resolveLanding({ x: 356, y: 265 }, 'vline', probe, box)

  it('stays on the same stroke (same bar), moved off the dot', () => {
    expect(L.moved).toBe(true)
    expect(L.x).toBe(356)
    expect(probe.ink(L.x, L.y)).toBe(true)
  })
  it('lands on clean steel, clear of every dot, in the run nearest the anchor', () => {
    expect(nearDot(L.y, dots, 3.2 + 4)).toBe(false)
    expect(L.y).toBeGreaterThan(241)
    expect(L.y).toBeLessThan(269)
  })
  it('keeps the label where it was: the landing is level with it (503-A)', () => {
    expect(L.y).toBeGreaterThanOrEqual(box.y)
    expect(L.y).toBeLessThanOrEqual(box.y + box.h)
    expect(Math.abs(L.y - 255)).toBeLessThanOrEqual(3)
  })
})

describe('MK 505, outside right angle (L leg with dots, MK 504 beside it)', () => {
  // leg at x=53 from 90 to 214, dots at 118/140/163/186/209; anchor y=137 on
  // the 140 dot; label at (90,165) 130x27; MK 504's target at (87,123)
  const dots = [118, 140, 163, 186, 209]
  const probe = vbar(53, 90, 214, dots)
  const box: Rect = { x: 90, y: 165, w: 130, h: 27 }
  const L = resolveLanding({ x: 53, y: 137 }, 'vline', probe, box)

  it('stays on the leg, never on MK 504\'s bar or beyond the leg end', () => {
    expect(L.moved).toBe(true)
    expect(L.x).toBe(53)
    expect(L.y).toBeGreaterThan(90)
    expect(L.y).toBeLessThan(214)
    expect(Math.hypot(L.x - 87, L.y - 123)).toBeGreaterThan(30)
  })
  it('lands between two dots with a level leader from the unchanged label (505-B)', () => {
    expect(nearDot(L.y, dots, 3.2 + 4)).toBe(false)
    expect(L.y).toBeGreaterThanOrEqual(box.y)
    expect(L.y).toBeLessThanOrEqual(box.y + box.h)
    expect(Math.abs(L.y - 175)).toBeLessThanOrEqual(3)
  })
  it('never shifts further than the cap', () => {
    expect(Math.abs(L.y - 137)).toBeLessThanOrEqual(MAX_LANDING_SHIFT)
  })
})

describe('what the landing must leave alone', () => {
  it('dot targets are never moved', () => {
    const probe = vbar(100, 0, 300, [150])
    const L = resolveLanding({ x: 100, y: 150 }, 'dot', probe, { x: 130, y: 140, w: 80, h: 26 })
    expect(L).toMatchObject({ x: 100, y: 150, moved: false })
  })
  it('a line anchor already on clean steel is unchanged', () => {
    const probe = vbar(100, 0, 300, [150, 250])
    const L = resolveLanding({ x: 100, y: 200 }, 'vline', probe, { x: 130, y: 190, w: 80, h: 26 })
    expect(L).toMatchObject({ x: 100, y: 200, moved: false })
  })
  it('a line with no dots on it is unchanged', () => {
    const probe = vbar(100, 0, 300, [])
    const L = resolveLanding({ x: 100, y: 200 }, 'vline', probe, null)
    expect(L.moved).toBe(false)
  })
  it('no sampled drawing: unchanged', () => {
    expect(resolveLanding({ x: 100, y: 200 }, 'vline', null, null).moved).toBe(false)
  })
  it('unknown kinds are unchanged', () => {
    const probe = vbar(100, 0, 300, [200])
    expect(resolveLanding({ x: 100, y: 200 }, 'ink', probe, null).moved).toBe(false)
  })
  it('a stroke that is all congestion gives no landing (anchor kept)', () => {
    const probe = vbar(100, 190, 210, [195, 205])
    expect(resolveLanding({ x: 100, y: 200 }, 'vline', probe, null).moved).toBe(false)
  })
})

describe('horizontal bars (hline) mirror the rule', () => {
  it('MK S501-like: off the dot, plumb leader kept, same bar', () => {
    // bottom mat bar at y=411 from x 90..360 with dots every 30 px; anchor
    // on the dot at 320; label below at (182,446)
    const dots = [110, 140, 170, 200, 230, 260, 290, 320, 350]
    const probe = hbar(411, 90, 360, dots)
    const L = resolveLanding({ x: 320, y: 411 }, 'hline', probe, { x: 182, y: 446, w: 103, h: 27 })
    expect(L.moved).toBe(true)
    expect(L.y).toBe(411)
    expect(nearDot(L.x, dots, 3.2 + 4)).toBe(false)
    expect(L.x).toBeGreaterThanOrEqual(90)
    expect(L.x).toBeLessThanOrEqual(360)
    expect(Math.abs(L.x - 320)).toBeLessThanOrEqual(MAX_LANDING_SHIFT)
  })
})
