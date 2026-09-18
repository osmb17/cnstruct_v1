// Presentation model for the EXPERIMENTAL cut station.
//
// Everything here is a re-reading of the CutPlan the backend already computed
// (api/serializers.cut_plan_to_dict) plus the tags that were sent to get it.
// Nothing is optimised, re-sequenced, rounded or re-summed in a way that could
// disagree with production: every length, count and drop is copied from the
// plan, and the only arithmetic is addition of those copied numbers for the
// summary strip. The tests in model.test.ts hold this to the plan's own totals.
//
// One thing the engine does not carry is the MARK. CutRequest is
// (size, length, qty) and the plan reports lengths per stroke, so a segment's
// mark is a lookup back into the tags by (size, length_in). Where several tags
// share a size and a length that lookup is ambiguous, and the label says so
// rather than guessing (see markLabel).

import type { CutTag } from '../../api'
import type { Bar, CutLoad, CutPlan, CutPlanSize } from '../../types'

export interface StationTag extends CutTag {
  // Full schedule row when the tags came from a generated barlist; lets the
  // detail panel show bend, shape and notes without inventing anything.
  bar?: Bar
}

/** Tags keyed by size, then by cut length in inches (rounded like the API). */
export type MarkIndex = Map<string, Map<number, StationTag[]>>

// The API rounds a tag's length to 2 decimals of an inch
// (api/main.py _cut_requests_from_tags). Match that so the join lands.
const keyIn = (inches: number) => Math.round(inches * 100) / 100

// The forms a tag length may take: 5'-5 1/2", 5-5 1/2, 5.4583, 65.5 in the
// bar record. Mirrors the shapes the backend accepts, for the JOIN only —
// the backend remains the authority on what the tag meant.
export function tagLengthIn(t: StationTag): number | null {
  if (t.bar && Number.isFinite(t.bar.length_in)) return keyIn(t.bar.length_in)
  const s = String(t.length).trim().replace(/[″"]/g, '"').replace(/[′']/g, "'")
  if (!s) return null
  // feet [- ]inches [fraction]
  const m = /^(\d+)(?:'\s*-?|\s*-|\s+)\s*(?:(\d+)(?:\s+(\d+)\/(\d+))?|(\d+)\/(\d+))?"?\s*$/.exec(s)
  if (m) {
    const ft = Number(m[1])
    let inch = m[2] ? Number(m[2]) : 0
    if (m[3] && m[4]) inch += Number(m[3]) / Number(m[4])
    if (m[5] && m[6]) inch += Number(m[5]) / Number(m[6])
    return keyIn(ft * 12 + inch)
  }
  const dec = Number(s.replace(/'$/, ''))
  if (Number.isFinite(dec)) return keyIn(dec * 12)
  return null
}

export function buildMarkIndex(tags: StationTag[]): MarkIndex {
  const idx: MarkIndex = new Map()
  for (const t of tags) {
    const len = tagLengthIn(t)
    if (len == null) continue
    const size = String(t.size).trim()
    if (!idx.has(size)) idx.set(size, new Map())
    const bySize = idx.get(size)!
    if (!bySize.has(len)) bySize.set(len, [])
    bySize.get(len)!.push(t)
  }
  return idx
}

export function marksFor(idx: MarkIndex, size: string, lengthIn: number): StationTag[] {
  return idx.get(size)?.get(keyIn(lengthIn)) ?? []
}

/** "504", "504 / 400" when ambiguous, "" when no tag named the piece. */
export function markLabel(tags: StationTag[]): string {
  const marks = Array.from(new Set(tags.map((t) => t.mark.trim()).filter(Boolean)))
  return marks.join(' / ')
}

// ── Stock bars as the station draws them ──────────────────────────────────

export interface Segment {
  kind: 'cut' | 'waste' | 'remnant'
  lengthIn: number
  length: string
  // Pieces of this length in a row on ONE bar (the engine's per-bar strokes).
  count: number
  // Total inches this block spans on one bar: lengthIn x count.
  spanIn: number
  marks: StationTag[]
  label: string
}

export interface StationRun {
  key: string
  size: string
  seq: number
  indexInSize: number
  bars: number
  load: CutLoad
  segments: Segment[]
  usedIn: number
  dropIn: number
  isRemnant: boolean
  fullBundle: boolean
}

export interface StationSize {
  size: CutPlanSize
  runs: StationRun[]
  usedIn: number
  stockIn: number
}

export interface Station {
  plan: CutPlan
  stockIn: number
  sizes: StationSize[]
  runs: StationRun[]
  // Job totals, in inches, summed from the plan's own per-load numbers.
  totals: {
    bars: number
    stockIn: number
    usedIn: number
    wasteIn: number
    remnantIn: number
    pieces: number
    strokes: number
    runs: number
    utilization: number   // used / stock, 0..1
  }
}

export function buildStation(plan: CutPlan, tags: StationTag[]): Station {
  const idx = buildMarkIndex(tags)
  const stockIn = plan.stock_len_ft * 12
  const sizes: StationSize[] = []
  const all: StationRun[] = []

  for (const s of plan.sizes) {
    const runs: StationRun[] = s.loads.map((load, i) => {
      const segments: Segment[] = load.cut_items.map((c) => {
        const marks = marksFor(idx, s.size, c.length_in)
        return {
          kind: 'cut',
          lengthIn: c.length_in,
          length: c.length,
          count: c.cuts,
          spanIn: c.length_in * c.cuts,
          marks,
          label: markLabel(marks),
        }
      })
      const usedIn = segments.reduce((n, seg) => n + seg.spanIn, 0)
      if (load.drop_in > 0) {
        segments.push({
          kind: load.is_remnant ? 'remnant' : 'waste',
          lengthIn: load.drop_in,
          length: load.drop,
          count: 1,
          spanIn: load.drop_in,
          marks: [],
          label: '',
        })
      }
      return {
        key: `${s.size}#${load.seq}`,
        size: s.size,
        seq: load.seq,
        indexInSize: i,
        bars: load.bars,
        load,
        segments,
        usedIn,
        dropIn: load.drop_in,
        isRemnant: load.is_remnant,
        fullBundle: load.bars === s.bundle_capacity,
      }
    })
    all.push(...runs)
    sizes.push({
      size: s,
      runs,
      usedIn: runs.reduce((n, r) => n + r.usedIn * r.bars, 0),
      stockIn: s.bars * stockIn,
    })
  }

  const bars = plan.total_bars
  const usedIn = sizes.reduce((n, s) => n + s.usedIn, 0)
  const wasteIn = plan.sizes.reduce((n, s) => n + s.waste_in, 0)
  const remnantIn = plan.sizes.reduce((n, s) => n + s.remnant_in, 0)
  const totalStock = bars * stockIn
  return {
    plan,
    stockIn,
    sizes,
    runs: all,
    totals: {
      bars,
      stockIn: totalStock,
      usedIn,
      wasteIn,
      remnantIn,
      pieces: plan.sizes.reduce((n, s) => n + s.pieces, 0),
      strokes: all.reduce((n, r) => n + r.load.strokes, 0),
      runs: plan.total_loads,
      utilization: totalStock > 0 ? usedIn / totalStock : 0,
    },
  }
}

/** Feet-inches for the summary strip. Same convention as the engine's
 *  fmt_inches: whole feet, then inches to the nearest 1/8. */
export function fmtFtIn(inches: number): string {
  const total = Math.round(inches * 8) / 8
  const ft = Math.floor(total / 12)
  const rem = total - ft * 12
  const whole = Math.floor(rem)
  const frac = rem - whole
  const eighths = Math.round(frac * 8)
  let inch = `${whole}`
  if (eighths > 0) {
    const g = gcd(eighths, 8)
    inch = `${whole > 0 ? whole + ' ' : ''}${eighths / g}/${8 / g}`
  }
  return `${ft}'-${inch}"`
}

function gcd(a: number, b: number): number { return b === 0 ? a : gcd(b, a % b) }

/** Bars → tags the way the Cut Plan mode would receive them if the detailer
 *  typed the schedule in: one tag per schedule row, lengths as printed. */
export function tagsFromBars(bars: Bar[]): StationTag[] {
  return bars
    .filter((b) => b.qty > 0 && b.length_in > 0)
    .map((b) => ({ mark: b.mark, size: b.size, length: b.length, qty: b.qty, bar: b }))
}

// ── Parity ─────────────────────────────────────────────────────────────────
// The station must show exactly what the plan says. These checks compare the
// drawn model back to the plan's own numbers: every run's blocks add up to the
// stock length minus its drop, every run yields the plan's piece count, and
// the size and job totals are the plan's. Any failure is a presentation bug,
// never something to "fix" in the data.

export interface ParityReport { ok: boolean; lines: string[] }

export function checkParity(st: Station): ParityReport {
  const lines: string[] = []
  let ok = true
  const eq = (a: number, b: number, tol = 0.02) => Math.abs(a - b) <= tol
  for (const run of st.runs) {
    const span = run.segments.reduce((n, s) => n + s.spanIn, 0)
    if (!eq(span, st.stockIn)) {
      ok = false
      lines.push(`${run.key}: blocks span ${span.toFixed(2)}" of ${st.stockIn}" stock`)
    }
    const perBar = run.segments.filter((s) => s.kind === 'cut').reduce((n, s) => n + s.count, 0)
    if (perBar !== run.load.pieces_per_bar || perBar * run.bars !== run.load.pieces) {
      ok = false
      lines.push(`${run.key}: ${perBar} cuts x ${run.bars} bars != ${run.load.pieces} pieces`)
    }
    const drop = run.segments.find((s) => s.kind !== 'cut')
    if (!eq(drop?.lengthIn ?? 0, run.load.drop_in)) {
      ok = false
      lines.push(`${run.key}: drop ${drop?.lengthIn ?? 0} != ${run.load.drop_in}`)
    }
  }
  for (const sz of st.sizes) {
    const bars = sz.runs.reduce((n, r) => n + r.bars, 0)
    const pieces = sz.runs.reduce((n, r) => n + r.load.pieces, 0)
    if (bars !== sz.size.bars) { ok = false; lines.push(`${sz.size.size}: ${bars} bars drawn, plan says ${sz.size.bars}`) }
    if (pieces !== sz.size.pieces) { ok = false; lines.push(`${sz.size.size}: ${pieces} pieces drawn, plan says ${sz.size.pieces}`) }
    const drop = sz.runs.reduce((n, r) => n + r.dropIn * r.bars, 0)
    if (!eq(drop, sz.size.drop_in, 0.05)) { ok = false; lines.push(`${sz.size.size}: drop ${drop.toFixed(2)} != ${sz.size.drop_in}`) }
    if (!eq(sz.usedIn + drop, sz.stockIn, 0.05)) { ok = false; lines.push(`${sz.size.size}: used + drop != stock`) }
  }
  if (st.totals.bars !== st.plan.total_bars) { ok = false; lines.push(`total bars ${st.totals.bars} != ${st.plan.total_bars}`) }
  if (st.totals.runs !== st.runs.length) { ok = false; lines.push(`runs ${st.runs.length} != ${st.plan.total_loads}`) }
  if (ok) {
    lines.push(
      `${st.runs.length} runs, ${st.totals.bars} stock bars, ${st.totals.pieces} pieces: `
      + 'every block, drop, run and size total matches the plan.',
    )
  }
  return { ok, lines }
}
