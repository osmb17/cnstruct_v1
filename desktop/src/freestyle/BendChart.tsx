// Bar Entry: the bend chart pop-up (Dane 2026-12-01: "a button that says bend
// chart, then a bend chart will pop up with the numbers associated with each
// bend"). Every bend type as a tile: its number large, its picture (the same
// drawing the bar's live view and the barlist use) and its short name. Clicking
// a tile picks that type for the bar being entered.
import { useEffect, useMemo, useRef, useState } from 'react'
import { type ShapeId, SHAPES, SHAPE_ORDER, blankBar, evaluateBar } from './barModel'
import { type Prim, drawBar } from './barDrawing'
import { Prims } from './PrimSvg'

export interface ChartEntry { shape: ShapeId; number: string; name: string; search: string }

/** The chart's tiles in order: the L and U (each prints 2 or 17 by its legs),
 *  then every other Standards bend type. The circular hoop preview is not a
 *  chart type and is left out (it stays in the Form's list as R). */
export function chartEntries(): ChartEntry[] {
  const out: ChartEntry[] = [
    { shape: 'L', number: 'L', name: 'L bar, prints 2 or 17 by its legs', search: 'l 2 17' },
    { shape: 'U', number: '2 / 17', name: 'U bar, prints 2 or 17 by its legs', search: 'u 2 17' },
  ]
  for (const id of SHAPE_ORDER) {
    const s = SHAPES[id]
    if (!s.standards || !s.bendType) continue
    out.push({ shape: id, number: s.bendType, name: s.name, search: `${s.bendType} ${s.name}`.toLowerCase() })
  }
  return out
}

// Sample legs for the L and U pictures; the numbers are swapped for their letters.
const SAMPLE: Record<string, Record<string, string>> = { L: { A: '1-0', B: '3-0' }, U: { A: '1-0', B: '2-6', G: '1-0' } }

function picture(shape: ShapeId): Prim[] {
  const dims = SAMPLE[shape] ?? {}
  const e = evaluateBar({ ...blankBar(), id: `chart-${shape}`, operation: 'bend', shape, dims })
  const prims = drawBar(e, { x: 6, y: 6, w: 148, h: 78 }, 11, { hints: true })
  if (!SAMPLE[shape]) return prims
  // The L / U drawing prints each leg's value (B first, then A, then G); the chart prints the letters.
  const order = shape === 'U' ? ['B', 'A', 'G'] : ['B', 'A']
  let used = 0
  return prims.map((p) => (p.t === 'text' ? { ...p, text: order[used++] ?? p.text, gray: true, bold: undefined } : p))
}

export default function BendChart({ current, onPick, onClose }: {
  current: ShapeId | null
  onPick: (shape: ShapeId) => void
  onClose: () => void
}) {
  const entries = useMemo(() => chartEntries(), [])
  const pictures = useMemo(() => Object.fromEntries(entries.map((c) => [c.shape, picture(c.shape)])), [entries])
  const [q, setQ] = useState('')
  const find = useRef<HTMLInputElement>(null)
  useEffect(() => { find.current?.focus() }, [])
  const t = q.trim().toLowerCase().replace(/^type\s*/, '')
  // A typed number matches its own tile first ("1" is type 1, not 10-19).
  const shown = !t ? entries : [
    ...entries.filter((c) => c.number.toLowerCase().split(' / ').includes(t)),
    ...entries.filter((c) => !c.number.toLowerCase().split(' / ').includes(t) && c.search.toLowerCase().includes(t)),
  ]

  return (
    <div className="fs-chart-back" onMouseDown={(ev) => { if (ev.target === ev.currentTarget) onClose() }}>
      <div className="fs-chart" role="dialog" aria-modal="true" aria-label="Bend chart"
        onKeyDown={(ev) => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); onClose() } }}>
        <div className="fs-chart-head">
          <h3>Bend chart</h3>
          <input ref={find} value={q} aria-label="Find a bend type" placeholder="Type a number (13, T1, S6...) or a name"
            onChange={(ev) => setQ(ev.target.value)}
            onKeyDown={(ev) => { if (ev.key === 'Enter') { ev.preventDefault(); if (shown[0]) onPick(shown[0].shape) } }} />
          <span className="fs-muted">{shown.length} of {entries.length}</span>
          <button type="button" className="fs-btn" onClick={onClose}>Close</button>
        </div>
        <div className="fs-chart-grid" role="list">
          {shown.map((c) => (
            <button key={c.shape} type="button" role="listitem" className={`fs-chart-tile${c.shape === current ? ' fs-on' : ''}`}
              aria-label={`Type ${c.number}: ${c.name}`} data-testid={`fs-chart-${c.number}`} onClick={() => onPick(c.shape)}>
              <b>{c.number}</b>
              <svg viewBox="0 0 160 90" aria-hidden="true"><Prims prims={pictures[c.shape]} /></svg>
              <span>{c.name}</span>
            </button>
          ))}
          {!shown.length && <p className="fs-muted">No bend type matches "{q}".</p>}
        </div>
      </div>
    </div>
  )
}
