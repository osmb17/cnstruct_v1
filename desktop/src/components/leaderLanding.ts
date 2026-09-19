// Where a leader visibly lands on a bar, as distinct from WHICH bar it names.
//
// The semantic anchor (web/ink_anchors.py) says which physical reinforcement
// a mark belongs to: a point on that bar's stroke. On a section a bar drawn
// as a line carries crossing bars drawn as dots, and the anchor's nominal
// position can fall on one of those dots. A leader landing there reads as
// pointing at the dot (a different bar) and the head merges into it. A
// detailer lands the leader on a clean run of the SAME line instead.
//
// This module does only that: given the anchor and the sampled drawing, it
// walks the anchor's own stroke, marks where dots or crossings sit on it,
// and returns the nearest clean landing on that same stroke, preferring one
// that gives the label a simple (level or plumb) leader. It never leaves the
// stroke, never moves a dot target, and returns the anchor unchanged when
// the anchor already sits on clean steel, so views whose anchors are clean
// are untouched.

import type { Pt, Rect } from './tagPlacement'
import { nearestOnBox } from './tagPlacement'

export interface InkProbe {
  /** is there ink at this canvas point? */
  ink: (x: number, y: number) => boolean
}

/** Half-width scanned across the stroke for dots and crossings, px. */
const PROFILE_HALF = 8
/** Ink wider than the line by this much across it is a dot or a crossing. */
const CONGESTION_EXTRA = 3
/** Air kept between a landing and the edge of a congested zone, px: room
 *  for half the arrowhead plus visible paper, so the head never touches the
 *  dot it is avoiding. */
const CONGESTION_MARGIN = 5
/** A clean run shorter than this cannot take an arrowhead cleanly. */
const MIN_CLEAN_RUN = 6
/** Landings keep this far from a run's ends (and from the stroke's ends). */
const RUN_INSET = 3
/** The landing never moves further than this along the stroke. */
export const MAX_LANDING_SHIFT = 60
/** How far the stroke is traced either side of the anchor. */
const TRACE_LIMIT = 160
/** Antialiased line: this many consecutive empty px still count as the stroke. */
const GAP_TOLERANCE = 2
/** Score weights: distance from the anchor to the run (px) vs leader angle
 *  off level/plumb (deg). A level leader is worth ~2 px of shift per degree.
 *  Within a run the point is free: level with the label if the run allows
 *  it, else the middle of the run, so the head sits in the middle of the
 *  clean steel rather than hugging the congestion it is avoiding. */
const W_SHIFT = 1
const W_ANGLE = 2

export interface Landing {
  x: number
  y: number
  /** true when the landing differs from the anchor */
  moved: boolean
  /** clean runs found along the stroke, in the along-axis coordinate */
  runs: [number, number][]
}

/** Trace the stroke through `along0` (the anchor's along-axis position) on a
 *  vertical (axis 'y') or horizontal (axis 'x') line at `across` px. Returns
 *  the extent [a0, a1] and the ink width profile per px. */
function traceStroke(probe: InkProbe, axis: 'x' | 'y', across: number, along0: number) {
  const at = (along: number, dx: number) =>
    axis === 'y' ? probe.ink(across + dx, along) : probe.ink(along, across + dx)
  const onLine = (along: number) => {
    for (let d = -2; d <= 2; d++) if (at(along, d)) return true
    return false
  }
  let a0 = along0, a1 = along0
  for (let step = 1, misses = 0; step <= TRACE_LIMIT; step++) {
    if (onLine(along0 - step)) { a0 = along0 - step; misses = 0 } else if (++misses > GAP_TOLERANCE) break
  }
  for (let step = 1, misses = 0; step <= TRACE_LIMIT; step++) {
    if (onLine(along0 + step)) { a1 = along0 + step; misses = 0 } else if (++misses > GAP_TOLERANCE) break
  }
  const width = new Map<number, number>()
  for (let a = Math.round(a0); a <= Math.round(a1); a++) {
    let w = 0
    for (let d = -PROFILE_HALF; d <= PROFILE_HALF; d++) if (at(a, d)) w++
    width.set(a, w)
  }
  return { a0: Math.round(a0), a1: Math.round(a1), width }
}

const median = (xs: number[]) => {
  const s = [...xs].sort((p, q) => p - q)
  return s.length ? s[Math.floor(s.length / 2)] : 0
}

/** Clean runs along the stroke: the intervals where the ink across it is no
 *  wider than the line itself, shrunk by the congestion margin. */
export function cleanRuns(width: Map<number, number>, a0: number, a1: number): [number, number][] {
  const base = median([...width.values()].filter((w) => w > 0))
  const congested = (a: number) => (width.get(a) ?? 0) > base + CONGESTION_EXTRA
  const runs: [number, number][] = []
  let start: number | null = null
  for (let a = a0; a <= a1 + 1; a++) {
    const bad = a > a1 || congested(a)
    if (!bad && start === null) start = a
    if (bad && start !== null) {
      // shrink away from the congestion on both sides (but not from the
      // stroke's own ends, which are steel too)
      const lo = start === a0 ? a0 + RUN_INSET : start + CONGESTION_MARGIN
      const hi = a - 1 === a1 ? a1 - RUN_INSET : a - 1 - CONGESTION_MARGIN
      if (hi - lo >= MIN_CLEAN_RUN) runs.push([lo, hi])
      start = null
    }
  }
  return runs
}

/**
 * The graphic landing for a line target. `kind` is the server's zone kind;
 * dot and unknown kinds are returned untouched. `box` is the label already
 * placed for this mark: the landing prefers a run that gives it a level
 * (or plumb) leader, so the label never has to move to suit the landing.
 */
export function resolveLanding(
  anchor: Pt, kind: string | undefined, probe: InkProbe | null, box: Rect | null,
): Landing {
  const none: Landing = { x: anchor.x, y: anchor.y, moved: false, runs: [] }
  if (!probe || (kind !== 'vline' && kind !== 'hline')) return none
  const axis: 'x' | 'y' = kind === 'vline' ? 'y' : 'x'
  const across = axis === 'y' ? anchor.x : anchor.y
  const along0 = axis === 'y' ? anchor.y : anchor.x
  const { a0, a1, width } = traceStroke(probe, axis, across, along0)
  if (a1 - a0 < MIN_CLEAN_RUN) return none
  const runs = cleanRuns(width, a0, a1)
  const inRun = (a: number) => runs.some(([lo, hi]) => a >= lo && a <= hi)
  if (inRun(Math.round(along0))) return { ...none, runs }     // already on clean steel
  if (!runs.length) return { ...none, runs }

  const toPt = (a: number): Pt => (axis === 'y' ? { x: anchor.x, y: a } : { x: a, y: anchor.y })
  let best: { a: number; score: number } | null = null
  for (const [lo, hi] of runs) {
    // how far the anchor is from this run at all
    const shift = Math.max(0, lo - along0, along0 - hi)
    if (shift > MAX_LANDING_SHIFT) continue
    // the middle of the run first (ties go to it), then the point that
    // makes the leader level/plumb with the label if the run has one
    const cands = [(lo + hi) / 2]
    if (box) {
      const mid = axis === 'y' ? box.y + box.h / 2 : box.x + box.w / 2
      cands.push(Math.min(Math.max(mid, lo), hi))
    }
    for (const a of cands) {
      let angle = 0
      if (box) {
        const p = toPt(a)
        const f = nearestOnBox(p, box)
        const dx = Math.abs(f.x - p.x), dy = Math.abs(f.y - p.y)
        // degrees off the simple approach for this axis: level for a
        // vertical bar, plumb for a horizontal one
        angle = axis === 'y'
          ? Math.atan2(dy, dx) * 180 / Math.PI
          : Math.atan2(dx, dy) * 180 / Math.PI
      }
      const score = shift * W_SHIFT + angle * W_ANGLE
      if (!best || score < best.score) best = { a, score }
    }
  }
  if (!best) return { ...none, runs }
  const p = toPt(best.a)
  return { x: p.x, y: p.y, moved: true, runs }
}
