// Keyboard entry: a Pinnacle-style screen for typing bars without the mouse.
//
// One row per bar, four rows to a screen. Enter or Tab moves to the next field
// that applies to the row's bar type; leaving the fourth row clears the screen
// and shows four fresh rows, the way the shop's terminal does. Every row is an
// ordinary bar in the document: the same barModel rules check it, and the form
// above shows the selected one in full. Approving comes later, on Preview barlist.
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  type Bar, type EvaluatedBar, type ShapeId, SHAPES, SHAPE_ORDER, STATUS_LABEL, barCodeOptions, bendCode, evaluateBar, formatShop, formatWeight,
  resolveBendType, specFor,
} from './barModel'
import BendChart from './BendChart'

export const ROWS_PER_SCREEN = 4

/** What the TYPE column accepts, typed (Dane 2026-12-01: "enter the bend type number"):
 *  blank or S = straight, L = L bar, U (or 2 or 17) = U bar, R = hoop preview, or any
 *  Standards chart code (13, T1, S6, SPI ...; its legs go in the form: the grid has A, B,
 *  G only). The L and U print type 2 or 17 by their legs (owner 2026-11-28). */
export function parseType(text: string): { operation: Bar['operation']; shape: ShapeId } | null {
  if (SHAPES[text.trim()]?.standards) return { operation: 'bend', shape: text.trim() }   // a shape id, as saved
  const t = text.trim().toUpperCase()
  if (t === '' || t === 'S') return { operation: 'shear', shape: 'straight' }
  const shape = resolveBendType(t)
  return shape ? { operation: 'bend', shape } : null
}
export function typeText(b: Bar): string {
  if (b.operation === 'shear') return ''
  return bendCode(b.shape)
}

type Col = 'qty' | 'code' | 'type' | 'd0' | 'd1' | 'd2' | 'unit' | 'desc'
const COLS: Col[] = ['qty', 'code', 'type', 'd0', 'd1', 'd2', 'unit', 'desc']
const HEAD: Record<Col, string> = { qty: 'QTY', code: 'BAR', type: 'TYPE', d0: 'A / LENGTH', d1: 'B', d2: 'G', unit: 'UNIT', desc: 'DESCRIPTION' }

/** Suggestions under the TYPE cell, named, so nobody has to know the codes by heart. */
export const TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: 'S', label: 'Straight' },
  { value: 'L', label: 'L bar (type 2 or 17)' },
  { value: 'U', label: 'U bar (type 2 or 17)' },
  // Every other bend type on the Standards chart (owner 2026-11-28). Cut by hand, legs in the form.
  ...SHAPE_ORDER.filter((id) => SHAPES[id].standards)
    .map((id) => ({ value: SHAPES[id].bendType as string, label: `${SHAPES[id].name} (legs in the form)` })),
]
const CODE_OPTIONS = barCodeOptions()
/** Screen-reader / test names for the cells (stable, short). */
const ARIA: Record<Col, string> = { qty: 'qty', code: 'bar code', type: 'bar type', d0: 'a/len', d1: 'b', d2: 'g', unit: 'unit', desc: 'description' }
type Cell = HTMLInputElement | HTMLSelectElement
const pick = (el: Cell | null | undefined) => { el?.focus(); if (el instanceof HTMLInputElement) el.select() }

const specOf = (b: Bar | null) => specFor(b)
/** A dimension column applies only when the row's bar type has that leg. A Standards
 *  type's legs are not A / B / G in general, so they are entered in the form. */
function applies(col: Col, b: Bar | null, typed: string): boolean {
  if (col !== 'd0' && col !== 'd1' && col !== 'd2') return true
  const parsed = parseType(typed)
  const spec = parsed ? SHAPES[parsed.shape] : specOf(b)
  if (spec.standards) return false
  if (col === 'd0') return true
  return spec.dims.length > (col === 'd1' ? 1 : 2)
}

export default function QuickGrid({ bars, selected, onSelect, onPatch, onCreate }: {
  bars: Bar[]
  selected: string | null
  onSelect: (id: string) => void
  onPatch: (id: string, patch: Partial<Bar>) => void
  /** Add a bar at the end with this id and first change; it inherits code, unit and structure from the last bar. */
  onCreate: (id: string, patch: Partial<Bar>) => void
}) {
  const evals = useMemo(() => bars.map((b) => evaluateBar(b)), [bars])
  // Open on the screen that holds the first blank row, like picking up where you stopped.
  const [screen, setScreen] = useState(() => Math.floor(bars.length / ROWS_PER_SCREEN))
  const [flash, setFlash] = useState(0)
  // The TY column keeps what was typed until it reads as a type, so a wrong key shows red instead of vanishing.
  const [typeDraft, setTypeDraft] = useState<Record<string, string>>({})
  const pendingIds = useRef<Record<number, string>>({})
  const cells = useRef<Record<string, Cell | null>>({})
  const want = useRef<{ row: number; col: Col } | null>(null)
  // The row the bend chart sets: the last row worked in (the next blank row to start with).
  const lastRow = useRef<number | null>(null)
  const [chartRow, setChartRow] = useState<number | null>(null)
  const openChart = (row?: number) => setChartRow(Math.min(row ?? lastRow.current ?? bars.length, bars.length))

  const screens = Math.max(1, Math.floor(bars.length / ROWS_PER_SCREEN) + 1)
  const first = screen * ROWS_PER_SCREEN
  const slots = Array.from({ length: ROWS_PER_SCREEN }, (_, i) => first + i)

  useEffect(() => {
    const w = want.current
    if (!w) return
    want.current = null
    pick(cells.current[`${w.row}:${w.col}`])
  })

  const barAt = (row: number): Bar | null => bars[row] ?? null
  const idFor = (row: number) => barAt(row)?.id ?? (pendingIds.current[row] ??= `bar-${Date.now().toString(36)}-${row}`)

  function write(row: number, patch: Partial<Bar>) {
    const b = barAt(row)
    if (b) { onPatch(b.id, patch); return }
    // Only the next free row can start a bar: the list has no gaps.
    if (row !== bars.length) return
    const id = idFor(row)
    delete pendingIds.current[row]
    onCreate(id, patch)
    onSelect(id)
  }

  function setType(row: number, text: string) {
    const b = barAt(row)
    const key = b?.id ?? `slot-${row}`
    setTypeDraft((d) => ({ ...d, [key]: text }))
    const parsed = parseType(text)
    if (!parsed) return
    // Carry the typed lengths across by column when the type changes; into a
    // Standards type, by letter (its legs are lettered from the chart, not A / B / G).
    const from = specOf(b), to = SHAPES[parsed.shape]
    const dims: Record<string, string> = {}
    if (to.standards) to.dims.forEach((d) => { if (b?.dims[d.key]) dims[d.key] = b.dims[d.key] })
    else to.dims.forEach((d, i) => { const k = from.dims[i]?.key; if (k && b?.dims[k]) dims[d.key] = b.dims[k] })
    write(row, { ...parsed, dims })
  }

  function go(row: number, col: Col, dir: 1 | -1) {
    let r = row, c = COLS.indexOf(col)
    for (;;) {
      c += dir
      if (c >= COLS.length) { c = 0; r += 1 }
      if (c < 0) { c = COLS.length - 1; r -= 1 }
      if (r < 0) return
      if (r > bars.length) return                 // never past the next blank row
      const b = barAt(r)
      const typed = typeDraft[b?.id ?? `slot-${r}`] ?? (b ? typeText(b) : '')
      if (applies(COLS[c], b, typed)) break
    }
    moveTo(r, COLS[c])
  }
  function moveTo(row: number, col: Col) {
    const s = Math.floor(row / ROWS_PER_SCREEN)
    if (s !== screen) { setScreen(s); setFlash((f) => f + 1) }
    want.current = { row, col }
    if (s === screen) { pick(cells.current[`${row}:${col}`]); want.current = null }
    const b = barAt(row)
    if (b) onSelect(b.id)
  }

  function onKey(ev: React.KeyboardEvent, row: number, col: Col) {
    // In a pick-list the arrows choose an option, so they do not move rows.
    const list = ev.target instanceof HTMLSelectElement
    if (ev.key === 'Enter' || (ev.key === 'Tab' && !ev.shiftKey)) { ev.preventDefault(); go(row, col, 1) }
    else if (ev.key === 'Tab' && ev.shiftKey) { ev.preventDefault(); go(row, col, -1) }
    else if (!list && ev.key === 'ArrowDown' && row < bars.length) { ev.preventDefault(); moveTo(row + 1, col) }
    else if (!list && ev.key === 'ArrowUp' && row > 0) { ev.preventDefault(); moveTo(row - 1, col) }
    else if (ev.key === 'PageDown' && screen < screens - 1) { ev.preventDefault(); moveTo(Math.min(bars.length, (screen + 1) * ROWS_PER_SCREEN), 'qty') }
    else if (ev.key === 'PageUp' && screen > 0) { ev.preventDefault(); moveTo((screen - 1) * ROWS_PER_SCREEN, 'qty') }
    else if (ev.key === 'Escape') { (ev.target as HTMLInputElement).blur() }
  }

  const total = evals.reduce((a, e) => (e.weight !== null && e.weightFinal ? a + e.weight : a), 0)

  return (
    <section className="fs-grid" aria-label="Keyboard entry">
      <div className="fs-grid-top">
        <span>BAR ENTRY · KEYBOARD</span>
        <button type="button" className="fs-btn fs-grid-chart" onClick={() => openChart()}>Bend chart (F2)</button>
        <span data-testid="fs-grid-screen">SCREEN {screen + 1} OF {screens}</span>
      </div>
      <datalist id="fs-grid-types">{TYPE_OPTIONS.map((o) => <option key={o.value} value={o.value} label={o.label} />)}</datalist>
      {chartRow !== null && (
        <BendChart current={barAt(chartRow) && barAt(chartRow)!.operation === 'bend' ? barAt(chartRow)!.shape : null}
          onClose={() => { const r = chartRow; setChartRow(null); moveTo(r, 'type') }}
          onPick={(shape) => { const r = chartRow; setChartRow(null); setType(r, bendCode(shape)); moveTo(r, 'type') }} />
      )}
      <div className="fs-grid-head" aria-hidden="true">
        <span className="fs-gc-n">#</span>
        {COLS.map((c) => <span key={c} className={`fs-gc-${c}`}>{HEAD[c]}</span>)}
        <span className="fs-gc-cut">CUT</span><span className="fs-gc-lb">LB</span><span className="fs-gc-st">ST</span>
      </div>
      <div key={flash} className={`fs-grid-rows${flash ? ' fs-grid-new' : ''}`}>
        {slots.map((row) => {
          const b = barAt(row)
          const e: EvaluatedBar | null = b ? evals[row] : null
          const open = row <= bars.length
          const spec = specOf(b)
          const typed = typeDraft[b?.id ?? `slot-${row}`] ?? (b ? typeText(b) : '')
          const dimVal = (i: number) => (b ? b.dims[spec.dims[i]?.key] ?? '' : '')
          const value: Record<Col, string> = {
            qty: b?.qty ?? '', code: b?.code ?? '', type: typed, d0: dimVal(0), d1: dimVal(1), d2: dimVal(2),
            unit: b?.unit ?? '', desc: b?.description ?? '',
          }
          const bad = (col: Col) => {
            if (!e) return false
            if (col === 'type') return parseType(typed) === null
            const field = col === 'qty' ? 'qty' : col === 'code' ? 'code' : col.startsWith('d') ? `dim.${spec.dims[Number(col[1])]?.key}` : ''
            return !!field && !!value[col] && e.issues.some((i) => i.field === field && i.severity === 'error')
          }
          return (
            <div key={`slot-${row - first}`} className={`fs-grid-row${b && b.id === selected ? ' fs-on' : ''}${open ? '' : ' fs-closed'}`}
              data-testid={`fs-grid-row-${row - first}`}>
              <span className="fs-gc-n">{row + 1}</span>
              {COLS.map((col) => {
                const use = applies(col, b, typed)
                const common = {
                  disabled: !open || !use,
                  ref: (el: Cell | null) => { cells.current[`${row}:${col}`] = el },
                  'aria-label': `Row ${row + 1} ${ARIA[col]}`,
                  onFocus: () => { lastRow.current = row; if (b) onSelect(b.id) },
                  onKeyDown: (ev: React.KeyboardEvent) => onKey(ev, row, col),
                }
                if (col === 'code') {
                  // Every bar code, by name. A code typed before the list existed stays selectable.
                  const v = value.code
                  const known = !v || CODE_OPTIONS.some((o) => o.value === v)
                  return (
                    <select key={col} className={`fs-gc-${col}${bad(col) ? ' fs-bad' : ''}`} {...common}
                      value={use ? v : ''} onChange={(ev) => write(row, { code: ev.target.value })}>
                      <option value="">{row === bars.length && bars[bars.length - 1]?.code ? `Same as above (${bars[bars.length - 1].code})` : 'Pick a bar...'}</option>
                      {!known && <option value={v}>{v} (as typed)</option>}
                      {CODE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  )
                }
                if (col === 'type') {
                  // Typed: a chart number, L, U or S. F2 opens the bend chart for this row.
                  return (
                    <input key={col} className={`fs-gc-${col}${bad(col) ? ' fs-bad' : ''}`} {...common}
                      list="fs-grid-types" autoComplete="off" spellCheck={false} placeholder={open ? 'S' : ''}
                      title={parseType(typed) ? (parseType(typed)!.shape === 'straight' ? 'Straight' : SHAPES[parseType(typed)!.shape].name) : 'Not a bend type: open the Bend chart (F2)'}
                      value={use ? typed : ''} onChange={(ev) => setType(row, ev.target.value)}
                      onKeyDown={(ev) => { if (ev.key === 'F2') { ev.preventDefault(); openChart(row) } else onKey(ev, row, col) }} />
                  )
                }
                return (
                  <input key={col} className={`fs-gc-${col}${bad(col) ? ' fs-bad' : ''}`} disabled={!open || !use}
                    ref={(el) => { cells.current[`${row}:${col}`] = el }}
                    aria-label={`Row ${row + 1} ${ARIA[col]}`} autoComplete="off" spellCheck={false}
                    value={use ? value[col] : ''}
                    onFocus={() => { lastRow.current = row; if (b) onSelect(b.id) }}
                    onKeyDown={(ev) => onKey(ev, row, col)}
                    onChange={(ev) => {
                      const v = ev.target.value
                      if (col === 'qty') write(row, { qty: v })
                      else if (col === 'unit') write(row, { unit: v })
                      else if (col === 'desc') write(row, { description: v })
                      else {
                        const key = spec.dims[Number(col[1])]?.key
                        if (key) write(row, { dims: { ...(b?.dims ?? {}), [key]: v } })
                      }
                    }} />
                )
              })}
              <span className="fs-gc-cut">{e?.cut16 != null ? formatShop(e.cut16) : ''}{e?.cutPending ? '?' : ''}</span>
              <span className="fs-gc-lb">{e?.weight != null ? formatWeight(e.weight) : ''}</span>
              <span className={`fs-gc-st fs-gst-${e?.status ?? 'none'}`} title={e ? STATUS_LABEL[e.status] : ''}>
                {e ? ({ draft: '', incomplete: 'INC', needs_review: 'REV', validated: 'OK', approved: 'APP' } as const)[e.status] : ''}
              </span>
            </div>
          )
        })}
      </div>
      <div className="fs-grid-foot">
        <span>{bars.length} BARS · {formatWeight(total)} LB VERIFIED</span>
        <span>ENTER/TAB NEXT · SHIFT+TAB BACK · ↑↓ ROW · PGUP/PGDN SCREEN · TYPE: A BEND NUMBER (13, T1), L, U OR S · F2 BEND CHART · LENGTHS: 5.6 = 5'-6"</span>
      </div>
    </section>
  )
}
