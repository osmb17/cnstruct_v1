// Bar Entry: a drawing for every bend type on the Standards chart.
//
// Traced from the SCS "Typical Bar Bends" chart (VistaProgram data/standards/
// typicalbarbends.pdf) and, for types 1-21, from Standards' own redraws of it
// (static/shapes/Type<N>.png). Each symbol is the chart's picture of the type:
// the bar as strokes, thin dimension lines (O, H, K) where the chart draws them,
// and a spot for every letter, where that leg's value prints. Fixed proportions:
// a chart picture, not this bar to scale (L and U keep their own scaled drawing).
//
// Units: the symbol's own grid, x right, y DOWN. Angles in degrees, 0 = right,
// 90 = down (clockwise on screen). drawBar() fits the whole grid into its box.
import type { Anchor } from './barDrawing'

export type P = [number, number]
export interface BendSymbol {
  w: number
  h: number
  /** The bar: each entry one continuous stroke. */
  bar: P[][]
  /** Thin dimension lines and their end ticks, as the chart draws them. */
  dims?: P[][]
  /** Where each letter's value prints (letter -> x, y, anchor). Every chart letter has one. */
  at: Record<string, [number, number, Anchor?]>
}

/** An arc from a0 to a1 (either direction), as points. */
export function arc(cx: number, cy: number, r: number, a0: number, a1: number, n = 10): P[] {
  return Array.from({ length: n + 1 }, (_, i) => {
    const a = ((a0 + ((a1 - a0) * i) / n) * Math.PI) / 180
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)] as P
  })
}
const pts = (...xy: number[]): P[] => Array.from({ length: xy.length / 2 }, (_, i) => [xy[2 * i], xy[2 * i + 1]] as P)
/** An ellipse (a coil turn seen from the side), as points. */
const ellipse = (cx: number, cy: number, rx: number, ry: number, n = 24): P[] =>
  Array.from({ length: n + 1 }, (_, i) => [cx + rx * Math.cos((2 * Math.PI * i) / n), cy + ry * Math.sin((2 * Math.PI * i) / n)] as P)
/** A horizontal dimension with end ticks. */
const dimH = (x0: number, x1: number, y: number): P[][] => [[[x0, y], [x1, y]], [[x0, y - 2.5], [x0, y + 2.5]], [[x1, y - 2.5], [x1, y + 2.5]]]
/** A vertical dimension with end ticks. */
const dimV = (x: number, y0: number, y1: number): P[][] => [[[x, y0], [x, y1]], [[x - 2.5, y0], [x + 2.5, y0]], [[x - 2.5, y1], [x + 2.5, y1]]]

// A closed rectangular hoop's outline with rounded corners (r), clockwise from the top-left.
function hoop(x0: number, y0: number, x1: number, y1: number, r = 2.5): P[] {
  return [
    ...arc(x0 + r, y0 + r, r, 180, 270, 4), ...arc(x1 - r, y0 + r, r, 270, 360, 4),
    ...arc(x1 - r, y1 - r, r, 0, 90, 4), ...arc(x0 + r, y1 - r, r, 90, 180, 4), [x0, y0 + r],
  ]
}
/** An open U (legs up) from the top of the left leg to the top of the right leg, rounded bottom corners. */
function openU(x0: number, x1: number, yTop: number, yBot: number, r = 3): P[] {
  return [[x0, yTop], ...arc(x0 + r, yBot - r, r, 180, 90, 4), ...arc(x1 - r, yBot - r, r, 90, 0, 4), [x1, yTop]]
}

export const BEND_SYMBOLS: Record<string, BendSymbol> = {
  // ── Custom details: the G-inlet curb splice dowel (offset / crank) ──────────
  '0': {
    w: 70, h: 64,
    bar: [pts(24, 58, 24, 18, 30, 12, 40, 12, 46, 18, 58, 30)],
    at: { A: [20, 38, 'end'], B: [35, 8], C: [27, 12, 'end'], D: [55, 22, 'start'] },
  },
  '0B': {
    w: 70, h: 64,
    bar: [[[24, 58], [24, 22], ...arc(32, 22, 8, 180, 270, 6), [40, 14], [46, 20], [58, 32]]],
    at: { A: [20, 40, 'end'], B: [36, 9], C: [26, 13, 'end'], D: [55, 24, 'start'] },
  },

  // ── Types 1-14 ──────────────────────────────────────────────────────────────
  // 1: straight bar, a 180 hook at each end turned up.
  '1': {
    w: 100, h: 44,
    bar: [[[20, 20], ...arc(14, 25, 5, 270, 90), [86, 30], ...arc(86, 25, 5, 90, -90), [80, 20]]],
    at: { A: [14, 13], G: [86, 13], B: [50, 40], J: [24, 26, 'start'] },
  },
  // 3: stepped stirrup, hooks both ends; O overall, H the step.
  '3': {
    w: 100, h: 50,
    bar: [[[18, 34], ...arc(12, 29, 5, 90, 270), [32, 24], [40, 36], [60, 36], [68, 24], [88, 24], ...arc(88, 29, 5, -90, 90), [82, 34]]],
    dims: [...dimH(7, 93, 12), ...dimV(97, 24, 36)],
    at: { O: [50, 8], B: [22, 20], C: [33, 33, 'end'], D: [50, 45], E: [61, 28, 'end'], F: [78, 20], G: [88, 44], H: [99, 30, 'start'], J: [20, 30, 'start'], A: [8, 42] },
  },
  // 4: the same step without end hooks (ends turned down).
  '4': {
    w: 100, h: 50,
    bar: [pts(10, 34, 12, 24, 32, 24, 40, 36, 60, 36, 68, 24, 88, 24, 90, 34)],
    dims: [...dimH(10, 90, 12), ...dimV(76, 24, 36)],
    at: { O: [50, 8], A: [8, 42], B: [22, 20], C: [33, 33, 'end'], D: [50, 45], E: [66, 33, 'end'], F: [79, 20], G: [92, 42], H: [79, 32, 'start'] },
  },
  // 5: hook left, one step down, short leg up right.
  '5': {
    w: 100, h: 50,
    bar: [[[18, 34], ...arc(12, 29, 5, 90, 270), [36, 24], [44, 34], [88, 34], [88, 24]]],
    dims: [...dimH(7, 93, 12), ...dimV(40, 24, 34)],
    at: { O: [50, 8], A: [8, 42], B: [24, 20], H: [37, 30, 'end'], C: [47, 28, 'start'], D: [66, 42], J: [74, 29], G: [92, 24, 'start'] },
  },
  // 6: like 5 with a short leg down at the left.
  '6': {
    w: 100, h: 50,
    bar: [pts(12, 34, 12, 24, 36, 24, 44, 34, 88, 34, 88, 26)],
    dims: [...dimH(12, 88, 12), ...dimV(40, 24, 34)],
    at: { O: [50, 8], A: [8, 42], B: [24, 20], H: [37, 30, 'end'], C: [47, 28, 'start'], D: [66, 42], G: [92, 28, 'start'] },
  },
  // 7: hooked ends turned up both ends, a step each side; K the hook reach.
  '7': {
    w: 100, h: 52,
    bar: [[...arc(14, 26, 5, 0, -180), [9, 30], [16, 36], [84, 36], [91, 30], ...arc(86, 26, 5, 0, -180)]],
    dims: [...dimH(7, 93, 10), ...dimH(9, 18, 46), ...dimH(82, 91, 46)],
    at: { O: [50, 7], A: [5, 34, 'end'], C: [24, 31], H: [36, 31], D: [50, 43], E: [74, 31], J: [86, 18], G: [95, 30, 'start'], K: [13, 51] },
  },
  // 8: straight bar, ends turned up-left and down-right.
  '8': {
    w: 100, h: 40,
    bar: [pts(12, 12, 12, 22, 88, 22, 88, 30)],
    at: { A: [8, 16, 'end'], B: [50, 18], G: [92, 28, 'start'] },
  },
  // 9: curved (arc) bar; B the arc, O the chord, R the radius, H the rise.
  '9': {
    w: 100, h: 50,
    bar: [arc(50, 92, 72, 232, 308, 16)],
    dims: [...dimH(8, 92, 40), [[50, 40], [60, 28]], ...dimV(93, 20, 34)],
    at: { B: [50, 15], O: [40, 46], R: [64, 34, 'start'], H: [96, 28, 'start'] },
  },
  // 10: D-shape half-circle hoop with short straight legs.
  '10': {
    w: 100, h: 66,
    bar: [[[22, 54], [22, 44], ...arc(50, 44, 28, 180, 360, 18), [78, 54]]],
    dims: [...dimH(22, 78, 62), [[50, 44], [64, 30]]],
    at: { B: [50, 11], R: [62, 40, 'start'], A: [18, 50, 'end'], C: [82, 50, 'start'], O: [50, 59] },
  },
  // 11: tall leg with a hook at the top, radiused corner, long bottom run.
  '11': {
    w: 100, h: 60,
    bar: [[[22, 18], ...arc(17, 18, 5, 0, -180), [12, 40], ...arc(22, 40, 10, 180, 90), [90, 50]]],
    dims: [...dimH(12, 90, 8), ...dimH(30, 90, 57)],
    at: { O: [56, 5], A: [26, 14, 'start'], J: [25, 22, 'start'], B: [8, 32, 'end'], R: [26, 38, 'start'], C: [10, 50, 'end'], D: [60, 54] },
  },
  // 12: hooked leg up the left, flat top, inclined leg down, tail right.
  '12': {
    w: 100, h: 58,
    bar: [[[24, 34], ...arc(19, 34, 5, 0, 180), [14, 16], [18, 12], [42, 12], [66, 44], [88, 44]]],
    dims: [...dimV(74, 12, 44), ...dimH(42, 66, 52)],
    at: { B: [10, 24, 'end'], J: [27, 30, 'start'], A: [23, 42], C: [30, 8], D: [58, 26, 'start'], H: [78, 28, 'start'], K: [54, 57], E: [92, 44, 'start'] },
  },
  // 13: battered stem leg (K the batter), radiused corner, foot along the bottom.
  '13': {
    w: 100, h: 62,
    bar: [[[30, 6], [16, 38], ...arc(26, 42, 10, 200, 90, 8), [84, 52]]],
    dims: [...dimH(16, 30, 4), ...dimH(16, 84, 58)],
    at: { K: [23, 2], B: [18, 22, 'end'], R: [26, 38, 'start'], C: [12, 48, 'end'], D: [56, 48], O: [50, 57] },
  },
  // 14: trapezoid (wide flat U with angled sides), short legs up at the top corners.
  '14': {
    w: 100, h: 50,
    bar: [pts(12, 14, 14, 22, 26, 38, 74, 38, 86, 22, 88, 14)],
    dims: [...dimH(12, 88, 8), ...dimV(6, 22, 38), ...dimV(94, 22, 38)],
    at: { O: [50, 5], A: [10, 14, 'end'], B: [24, 27, 'start'], C: [50, 46], D: [76, 27, 'end'], E: [90, 14, 'start'], H: [3, 31, 'end'] },
  },

  // ── Types 16-33 ─────────────────────────────────────────────────────────────
  // 16: stepped angled bar: foot A, leg B, top C, inclined D, tail E.
  '16': {
    w: 100, h: 56,
    bar: [pts(22, 40, 12, 40, 12, 12, 42, 12, 66, 44, 90, 44)],
    dims: [...dimV(74, 12, 44), ...dimH(42, 66, 52)],
    at: { A: [18, 48], B: [8, 26, 'end'], C: [28, 8], D: [57, 26, 'start'], H: [78, 28, 'start'], K: [54, 51], E: [92, 40, 'start'] },
  },
  // 17: square U: B, C, D (Dane: every right-angle bar; an L leaves D blank).
  '17': {
    w: 100, h: 44,
    bar: [openU(16, 84, 8, 36)],
    at: { B: [12, 22, 'end'], C: [50, 42], D: [88, 22, 'start'] },
  },
  // 18: hook at the left, long body, leg down at the right.
  '18': {
    w: 100, h: 40,
    bar: [[[20, 12], ...arc(14, 17, 5, 270, 90), [86, 22], [88, 32]]],
    at: { A: [10, 10], J: [24, 16, 'start'], B: [50, 18], C: [90, 30, 'start'] },
  },
  // 19: double-stepped diagonal: angled ends, flat middle; K each step's run.
  '19': {
    w: 100, h: 54,
    bar: [pts(10, 14, 28, 26, 70, 26, 90, 40)],
    dims: [...dimH(10, 90, 6), ...dimH(10, 28, 48), ...dimH(70, 90, 48)],
    at: { O: [50, 3], B: [14, 26], C: [50, 22], D: [86, 28], K: [19, 53] },
  },
  // 20: Z / offset: leg up at the left, long body, leg down at the right.
  '20': {
    w: 100, h: 40,
    bar: [pts(12, 8, 12, 18, 88, 18, 88, 30)],
    at: { B: [8, 12, 'end'], C: [50, 14], D: [92, 28, 'start'] },
  },
  // 21: leg up the left with a hook at its top, long body.
  '21': {
    w: 100, h: 44,
    bar: [[...arc(17, 12, 5, 0, -180), [12, 34], [88, 34]]],
    at: { A: [24, 8, 'start'], B: [8, 22, 'end'], J: [16, 22, 'start'], C: [50, 30] },
  },
  // 22: S-curve, a hook at each end; K the second rise (H2).
  '22': {
    w: 100, h: 52,
    bar: [[[17, 32], ...arc(12, 27, 5, 90, 270), [34, 22], [42, 34], [60, 34], [68, 22], [88, 22], ...arc(88, 27, 5, -90, 90), [82, 32]]],
    dims: [...dimV(38, 22, 34), ...dimV(97, 22, 34)],
    at: { A: [5, 40, 'end'], B: [24, 18], J: [17, 27, 'start'], H: [35, 30, 'end'], C: [44, 27, 'start'], D: [51, 41], E: [61, 27, 'end'], K: [99, 28, 'start'], F: [78, 18], G: [88, 42] },
  },
  // 23: S-curve: short leg up left, upper run, curve down, lower run, curve up, leg down right.
  '23': {
    w: 100, h: 54,
    bar: [pts(10, 26, 10, 16, 30, 16, 40, 30, 54, 30, 70, 14, 88, 14, 88, 26)],
    dims: [...dimV(34, 16, 30), ...dimV(78, 14, 30), ...dimH(10, 88, 44)],
    at: { A: [6, 22, 'end'], B: [20, 12], H: [31, 25, 'end'], C: [43, 23, 'start'], D: [47, 38], E: [60, 18, 'end'], K: [81, 24, 'start'], F: [79, 10], G: [92, 22, 'start'], O: [49, 51] },
  },
  // 24: rounded loop each end, long body.
  '24': {
    w: 100, h: 40,
    bar: [[[20, 12], ...arc(14, 17, 5, 270, 90), [86, 22], ...arc(86, 27, 5, -90, 90), [80, 32]]],
    at: { A: [10, 10], J: [24, 16, 'start'], B: [50, 18], G: [94, 28, 'start'] },
  },
  // 25: 3-D trapezoid / pyramid bar (isometric): two legs up to a top, a foot.
  '25': {
    w: 80, h: 70,
    bar: [pts(28, 58, 34, 10, 52, 10, 58, 58), pts(28, 58, 14, 66)],
    dims: [pts(22, 14, 22, 54), pts(66, 14, 66, 54), pts(34, 6, 52, 6)],
    at: { C: [18, 34, 'end'], D: [43, 4], E: [70, 34, 'start'], B: [42, 36], F: [16, 62, 'end'] },
  },
  // 26: standee, isometric: foot, leg up, top, leg down, foot out.
  '26': {
    w: 100, h: 64,
    bar: [pts(16, 56, 30, 44, 30, 10, 62, 14, 62, 50, 76, 38)],
    at: { B: [16, 48, 'end'], C: [26, 28, 'end'], D: [46, 8], E: [66, 32, 'start'], F: [80, 40, 'start'] },
  },
  // 27: S-bar standee, isometric: foot in, leg up, top, leg down, foot out the other way.
  '27': {
    w: 100, h: 64,
    bar: [pts(16, 52, 30, 40, 30, 8, 62, 14, 62, 46, 48, 58)],
    at: { B: [16, 44, 'end'], C: [26, 24, 'end'], D: [46, 7], E: [66, 30, 'start'], F: [52, 62, 'start'] },
  },
  // 29: stepped offset: short leg up left, upper run, step down (H, K), lower run, leg up right.
  '29': {
    w: 100, h: 56,
    bar: [pts(12, 16, 12, 24, 36, 24, 46, 34, 88, 34, 88, 26)],
    dims: [...dimH(12, 88, 10), ...dimV(30, 24, 34), ...dimH(36, 46, 46)],
    at: { O: [50, 6], A: [8, 20, 'end'], B: [24, 20], H: [27, 30, 'end'], C: [50, 28, 'start'], D: [68, 30], K: [41, 53], G: [92, 28, 'start'] },
  },
  // 30: double-angled offset: incline down, flat, incline down.
  '30': {
    w: 100, h: 52,
    bar: [pts(12, 12, 30, 28, 60, 28, 90, 42)],
    dims: [...dimH(12, 90, 6), ...dimV(42, 12, 28), ...dimH(60, 90, 48)],
    at: { O: [50, 3], B: [17, 24, 'end'], H: [45, 20, 'start'], C: [44, 36], D: [78, 32, 'end'], K: [75, 46] },
  },
  // 31: W-shape: legs down each end into inclines, long flat bottom.
  '31': {
    w: 100, h: 46,
    bar: [pts(12, 8, 12, 18, 26, 34, 74, 34, 88, 18, 88, 8)],
    dims: [...dimV(6, 18, 34), ...dimV(94, 18, 34)],
    at: { B: [16, 10, 'start'], H: [3, 26, 'end'], C: [22, 22, 'start'], D: [50, 42], E: [78, 22, 'end'], F: [84, 10, 'end'], K: [97, 26, 'start'] },
  },
  // 32: U-channel with inclined legs; K the lean of each leg.
  '32': {
    w: 100, h: 46,
    bar: [pts(18, 8, 14, 34, 86, 34, 82, 8)],
    dims: [...dimH(14, 18, 4), ...dimH(82, 86, 4)],
    at: { K: [16, 1], B: [20, 20, 'start'], C: [50, 42], D: [80, 20, 'end'] },
  },
  // 33: stepped offset with an upward step at the left; legs down both ends.
  '33': {
    w: 100, h: 56,
    bar: [pts(10, 30, 10, 20, 26, 20, 40, 28, 88, 28, 88, 38)],
    dims: [...dimH(10, 88, 8), ...dimV(20, 20, 28), ...dimH(26, 40, 44)],
    at: { O: [50, 5], A: [6, 26, 'end'], H: [17, 25, 'end'], B: [18, 16], C: [34, 18, 'start'], D: [64, 24], K: [33, 51], G: [92, 36, 'start'] },
  },

  // ── S1-S12: stirrups (shop designations) ───────────────────────────────────
  // S1: open U, a 135 hook at each top turned outward-down; H the hook drop.
  S1: {
    w: 80, h: 56,
    bar: [[[14, 16], [20, 10], ...openU(20, 60, 10, 46), [66, 16]]],
    dims: [...dimV(8, 10, 16)],
    at: { H: [5, 13, 'end'], A: [15, 6], B: [16, 32, 'end'], C: [40, 53], D: [64, 32, 'start'], G: [66, 8, 'start'] },
  },
  // S2: left hook turned in, right hook turned out.
  S2: {
    w: 80, h: 56,
    bar: [[[26, 16], [20, 10], ...openU(20, 60, 10, 46), [66, 16]]],
    dims: [...dimV(8, 10, 16)],
    at: { H: [5, 13, 'end'], A: [28, 8, 'start'], B: [16, 32, 'end'], C: [40, 53], D: [64, 32, 'start'], G: [66, 8, 'start'] },
  },
  // S3: both hooks turned in (a closed stirrup).
  S3: {
    w: 80, h: 56,
    bar: [[[27, 17], [20, 10], ...openU(20, 60, 10, 46), [53, 17]]],
    dims: [...dimV(8, 10, 17)],
    at: { H: [5, 14, 'end'], A: [30, 9, 'start'], B: [16, 32, 'end'], C: [40, 53], D: [64, 32, 'start'], G: [50, 9, 'end'] },
  },
  // S4: top legs turned outward 90.
  S4: {
    w: 80, h: 56,
    bar: [[[10, 10], ...openU(20, 60, 10, 46), [70, 10]]],
    at: { A: [12, 6], B: [16, 30, 'end'], C: [40, 53], D: [64, 30, 'start'], G: [68, 6] },
  },
  // S5: top legs turned inward 90 (a bracket).
  S5: {
    w: 80, h: 56,
    bar: [[[30, 10], ...openU(20, 60, 10, 46), [50, 10]]],
    at: { A: [27, 6], B: [16, 30, 'end'], C: [40, 53], D: [64, 30, 'start'], G: [53, 6] },
  },
  // S6: closed hoop, both top legs turned in to meet near the middle.
  S6: {
    w: 80, h: 56,
    bar: [[[36, 8], [24, 8], ...openU(24, 56, 8, 46).slice(1, -1), [56, 8], [44, 8]]],
    at: { A: [30, 4], G: [50, 4], B: [20, 28, 'end'], C: [40, 53], D: [60, 28, 'start'] },
  },
  // S7: loop at the left top (outward), small hook at the right top; J its width.
  S7: {
    w: 80, h: 56,
    bar: [[[12, 18], ...arc(16, 14, 4, 180, 360, 6), ...openU(20, 56, 14, 46).slice(1, -1), [56, 14], ...arc(60, 14, 4, 180, 360, 6), [64, 20]]],
    dims: [...dimH(56, 64, 26)],
    at: { A: [12, 8, 'end'], B: [16, 30, 'end'], C: [38, 53], D: [52, 32, 'end'], J: [68, 26, 'start'], G: [66, 8, 'start'] },
  },
  // S8: a full loop each top end, turned in; J the right loop's width.
  S8: {
    w: 80, h: 56,
    bar: [[[28, 20], ...arc(24, 14, 4, 0, -180, 6), ...openU(20, 60, 14, 46).slice(1, -1), ...arc(56, 14, 4, 0, -180, 6), [52, 20]]],
    dims: [...dimH(52, 60, 26)],
    at: { A: [26, 7], B: [16, 30, 'end'], C: [40, 53], D: [64, 32, 'start'], J: [56, 30], G: [64, 7, 'start'] },
  },
  // S9: rounded loops at both top ends, no J.
  S9: {
    w: 80, h: 56,
    bar: [[[28, 22], ...arc(24, 16, 4, 0, -180, 6), ...openU(20, 60, 16, 46).slice(1, -1), ...arc(56, 16, 4, 0, -180, 6), [52, 22]]],
    at: { A: [22, 8], G: [58, 8], B: [16, 32, 'end'], C: [40, 53], D: [64, 32, 'start'] },
  },
  // S10: narrow deep U (legs straight up); O the inside width, H the depth.
  S10: {
    w: 70, h: 60,
    bar: [[[28, 10], [28, 40], ...arc(35, 40, 7, 180, 0, 10), [42, 10]]],
    dims: [...dimH(28, 42, 5), ...dimV(16, 10, 47)],
    at: { A: [24, 10, 'end'], O: [35, 2], G: [46, 10, 'start'], H: [12, 30, 'end'] },
  },
  // S11: narrow deep U with flat legs turned outward at the top.
  S11: {
    w: 80, h: 60,
    bar: [[[14, 12], [33, 12], [33, 40], ...arc(40, 40, 7, 180, 0, 10), [47, 12], [66, 12]]],
    dims: [...dimH(33, 47, 6), ...dimV(10, 12, 47)],
    at: { A: [20, 8], O: [40, 3], G: [60, 8], H: [7, 30, 'end'] },
  },
  // S12: two connected boxes: one long bottom, each top run turned down inside.
  S12: {
    w: 100, h: 52,
    bar: [[[36, 22], [36, 10], [14, 10], [14, 42], [86, 42], [86, 10], [64, 10], [64, 22]]],
    at: { B: [25, 6], A: [32, 18, 'end'], F: [75, 6], G: [68, 18, 'start'], C: [10, 26, 'end'], D: [50, 49], E: [90, 26, 'start'] },
  },

  // ── T1-T15: hoops and special bars (shop designations) ─────────────────────
  // T1: closed hoop, a 135 hook inside the top-right corner.
  T1: {
    w: 80, h: 56,
    bar: [pts(58, 18, 64, 12, 64, 46, 18, 46, 18, 10, 62, 10, 54, 18)],
    at: { B: [41, 6], C: [14, 28, 'end'], D: [41, 53], E: [68, 28, 'start'], G: [42, 20], A: [52, 28] },
  },
  // T2: closed hoop with a short hook tab at the top-right, outside.
  T2: {
    w: 80, h: 56,
    bar: [pts(60, 14, 60, 46, 16, 46, 16, 10, 66, 10, 66, 18)],
    at: { B: [36, 6], G: [62, 6], A: [70, 16, 'start'], C: [12, 28, 'end'], D: [38, 53], E: [56, 30, 'end'] },
  },
  // T3: ring with a lap at the top; O the diameter, K the lap.
  T3: {
    w: 80, h: 60,
    bar: [arc(42, 34, 18, -90, 270, 28), arc(42, 34, 13, 200, 330, 10)],
    dims: [...dimV(14, 16, 52), ...dimH(42, 60, 8)],
    at: { O: [10, 34, 'end'], K: [51, 4], G: [36, 36], A: [50, 36] },
  },
  // T4: diamond hoop (135 max bend); K the width, H the height.
  T4: {
    w: 80, h: 62,
    bar: [pts(26, 26, 14, 32, 40, 10, 66, 32, 40, 54, 14, 32, 26, 38)],
    dims: [...dimH(14, 66, 4), ...dimV(72, 10, 54)],
    at: { K: [40, 1], B: [22, 16, 'end'], C: [58, 16, 'start'], G: [31, 25], A: [31, 41], E: [22, 50, 'end'], D: [58, 50, 'start'], H: [76, 32, 'start'] },
  },
  // T5: 180 hook at the left, long body, short leg up at the right.
  T5: {
    w: 100, h: 40,
    bar: [[[18, 14], ...arc(14, 18, 4, 270, 90, 8), [88, 22], [88, 12]]],
    at: { A: [8, 12, 'end'], J: [22, 18, 'start'], B: [50, 18], G: [92, 14, 'start'] },
  },
  // T6: closed hoop, two top tabs; H the inside drop.
  T6: {
    w: 80, h: 56,
    bar: [[...hoop(18, 10, 62, 46), [18, 10], [30, 20]]],
    dims: [...dimV(40, 10, 20)],
    at: { A: [24, 6], E: [50, 6], B: [14, 28, 'end'], G: [26, 26], H: [44, 16, 'start'], C: [40, 53], D: [66, 28, 'start'] },
  },
  // T7: hoop with a diagonal side and a tab; K the top offset.
  T7: {
    w: 80, h: 56,
    bar: [pts(18, 10, 18, 46, 62, 46, 46, 10, 18, 10, 26, 18)],
    dims: [...dimH(46, 62, 5)],
    at: { G: [14, 12, 'end'], E: [32, 6], K: [54, 2], A: [32, 26], B: [14, 30, 'end'], C: [40, 53], D: [58, 26, 'start'] },
  },
  // T8: like T7 with an inside drop H.
  T8: {
    w: 80, h: 56,
    bar: [pts(18, 10, 18, 46, 62, 46, 46, 10, 18, 10, 26, 18)],
    dims: [...dimH(46, 62, 5), ...dimV(34, 10, 20)],
    at: { A: [22, 6], E: [40, 6], K: [54, 2], G: [26, 24], H: [37, 16, 'start'], B: [14, 30, 'end'], C: [38, 53], D: [58, 26, 'start'] },
  },
  // T9: angled leg at one end, long body, leg at the other end.
  T9: {
    w: 100, h: 40,
    bar: [pts(12, 12, 22, 26, 88, 26, 88, 14)],
    at: { A: [14, 22, 'end'], B: [55, 22], G: [92, 18, 'start'] },
  },
  // T10: triangular hoop with two small hooks at the apex.
  T10: {
    w: 80, h: 56,
    bar: [[[34, 10], [40, 6], [16, 46], [64, 46], [40, 6], [46, 10]]],
    at: { G: [30, 6, 'end'], A: [50, 6, 'start'], B: [24, 26, 'end'], D: [56, 26, 'start'], C: [40, 53] },
  },
  // T11: shallow valley: angled legs both ends, flat body.
  T11: {
    w: 100, h: 36,
    bar: [pts(10, 12, 20, 24, 80, 24, 90, 12)],
    at: { A: [8, 10, 'end'], B: [50, 20], G: [92, 10, 'start'] },
  },
  // T12: angled leg at the left, long body, rounded loop at the right; J its width.
  T12: {
    w: 100, h: 40,
    bar: [[[10, 14], [20, 26], [86, 26], ...arc(86, 21, 5, 90, -90), [78, 16]]],
    dims: [...dimV(74, 16, 26)],
    at: { A: [8, 12, 'end'], B: [48, 22], J: [70, 21, 'end'], G: [92, 14, 'start'] },
  },
  // T13: ring with a lap at the top; C the diameter, K the lap.
  T13: {
    w: 80, h: 60,
    bar: [arc(42, 34, 18, -90, 270, 28), arc(42, 34, 13, 200, 330, 10)],
    dims: [...dimV(14, 16, 52), ...dimH(42, 60, 8)],
    at: { C: [10, 34, 'end'], K: [51, 4], G: [36, 36], A: [50, 36] },
  },
  // T14: notched (stepped) hoop: two boxes, the step tucked inside.
  T14: {
    w: 90, h: 60,
    bar: [pts(44, 30, 44, 8, 76, 8, 76, 52, 14, 52, 14, 22, 50, 22, 50, 30)],
    at: { C: [60, 4], B: [47, 15, 'start'], G: [26, 18], D: [80, 30, 'start'], F: [10, 37, 'end'], E: [45, 58], A: [52, 36, 'start'] },
  },
  // T15: hairpin (long oval loop); O the length, H the width at the bend.
  T15: {
    w: 100, h: 44,
    bar: [[[20, 16], ...arc(20, 23, 7, 270, 90, 10), [80, 30], ...arc(80, 23, 7, 90, -90, 10), [20, 16]]],
    dims: [...dimH(13, 87, 6), ...dimV(78, 16, 30)],
    at: { O: [50, 3], A: [10, 24, 'end'], G: [24, 23, 'start'], H: [74, 23, 'end'] },
  },

  // ── Spirals: A the height, B the outside diameter, C the pitch; D, E, J turns ─
  SPI: {
    w: 80, h: 64,
    bar: Array.from({ length: 7 }, (_, k) => ellipse(38, 14 + k * 6, 18, 3.2)),
    dims: [...dimV(66, 8, 50), ...dimH(20, 56, 58), ...dimV(12, 12, 18)],
    at: { A: [70, 30, 'start'], B: [38, 63], C: [8, 15, 'end'], D: [38, 4], E: [12, 50, 'end'], J: [70, 58, 'start'] },
  },
  SP1: {
    w: 80, h: 64,
    bar: Array.from({ length: 7 }, (_, k) => ellipse(38, 14 + k * 6, 18, 3.2)),
    dims: [...dimV(66, 8, 50), ...dimH(20, 56, 58), ...dimV(12, 12, 18)],
    at: { A: [70, 30, 'start'], B: [38, 63], C: [8, 15, 'end'], D: [38, 4], E: [12, 50, 'end'], J: [70, 58, 'start'] },
  },
}
