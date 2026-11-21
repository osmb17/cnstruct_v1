// Keyboard entry: a Pinnacle-style screen for typing bars without the mouse.
//
// One row per bar, four rows to a screen. Enter or Tab moves to the next field
// that applies to the row's bar type; leaving the fourth row clears the screen
// and shows four fresh rows, the way the shop's terminal does. Every row is an
// ordinary bar in the document: the same barModel rules check it, and the form
// above shows the selected one in full. Approval stays in the form.
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  type Bar, type EvaluatedBar, type ShapeId, SHAPES, STATUS_LABEL, evaluateBar, formatShop, formatWeight,
} from './barModel'

export const ROWS_PER_SCREEN = 4

/** What the TY column accepts: blank or S = straight, 1 or L = L bar, 2 or U = U bar. */
export function parseType(text: string): { operation: Bar['operation']; shape: ShapeId } | null {
  const t = text.trim().toUpperCase()
  if (t === '' || t === 'S') return { operation: 'shear', shape: 'straight' }
  if (t === '1' || t === 'L') return { operation: 'bend', shape: 'L' }
  if (t === '2' || t === 'U') return { operation: 'bend', shape: 'U' }
  return null
}
export function typeText(b: Bar): string {
  if (b.operation === 'shear') return ''
  return b.shape === 'L' ? '1' : b.shape === 'U' ? '2' : b.shape === 'ring' ? 'R' : ''
}

type Col = 'qty' | 'code' | 'type' | 'd0' | 'd1' | 'd2' | 'unit' | 'desc'
const COLS: Col[] = ['qty', 'code', 'type', 'd0', 'd1', 'd2', 'unit', 'desc']
const HEAD: Record<Col, string> = { qty: 'QTY', code: 'CODE', type: 'TY', d0: 'A/LEN', d1: 'B', d2: 'G', unit: 'UNIT', desc: 'DESCRIPTION' }

const specOf = (b: Bar | null) => SHAPES[!b || b.operation === 'shear' ? 'straight' : b.shape === 'straight' ? 'U' : b.shape]
/** A dimension column applies only when the row's bar type has that leg. */
function applies(col: Col, b: Bar | null, typed: string): boolean {
  if (col !== 'd1' && col !== 'd2') return true
  const parsed = parseType(typed)
  const spec = parsed ? SHAPES[parsed.shape] : specOf(b)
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
  const cells = useRef<Record<string, HTMLInputElement | null>>({})
  const want = useRef<{ row: number; col: Col } | null>(null)

  const screens = Math.max(1, Math.floor(bars.length / ROWS_PER_SCREEN) + 1)
  const first = screen * ROWS_PER_SCREEN
  const slots = Array.from({ length: ROWS_PER_SCREEN }, (_, i) => first + i)

  useEffect(() => {
    const w = want.current
    if (!w) return
    want.current = null
    const el = cells.current[`${w.row}:${w.col}`]
    el?.focus(); el?.select()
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
    // Carry the typed lengths across by column when the type changes.
    const from = specOf(b), to = SHAPES[parsed.shape]
    const dims: Record<string, string> = {}
    to.dims.forEach((d, i) => { const k = from.dims[i]?.key; if (k && b?.dims[k]) dims[d.key] = b.dims[k] })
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
    if (s === screen) { const el = cells.current[`${row}:${col}`]; el?.focus(); el?.select(); want.current = null }
    const b = barAt(row)
    if (b) onSelect(b.id)
  }

  function onKey(ev: React.KeyboardEvent, row: number, col: Col) {
    if (ev.key === 'Enter' || (ev.key === 'Tab' && !ev.shiftKey)) { ev.preventDefault(); go(row, col, 1) }
    else if (ev.key === 'Tab' && ev.shiftKey) { ev.preventDefault(); go(row, col, -1) }
    else if (ev.key === 'ArrowDown' && row < bars.length) { ev.preventDefault(); moveTo(row + 1, col) }
    else if (ev.key === 'ArrowUp' && row > 0) { ev.preventDefault(); moveTo(row - 1, col) }
    else if (ev.key === 'PageDown' && screen < screens - 1) { ev.preventDefault(); moveTo(Math.min(bars.length, (screen + 1) * ROWS_PER_SCREEN), 'qty') }
    else if (ev.key === 'PageUp' && screen > 0) { ev.preventDefault(); moveTo((screen - 1) * ROWS_PER_SCREEN, 'qty') }
    else if (ev.key === 'Escape') { (ev.target as HTMLInputElement).blur() }
  }

  const total = evals.reduce((a, e) => (e.weight !== null && e.weightFinal ? a + e.weight : a), 0)

  return (
    <section className="fs-grid" aria-label="Keyboard entry">
      <div className="fs-grid-top">
        <span>BAR ENTRY · KEYBOARD</span>
        <span data-testid="fs-grid-screen">SCREEN {screen + 1} OF {screens}</span>
      </div>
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
                return (
                  <input key={col} className={`fs-gc-${col}${bad(col) ? ' fs-bad' : ''}`} disabled={!open || !use}
                    ref={(el) => { cells.current[`${row}:${col}`] = el }}
                    aria-label={`Row ${row + 1} ${HEAD[col].toLowerCase()}`} autoComplete="off" spellCheck={false}
                    value={use ? value[col] : ''} placeholder={use && row === bars.length && col === 'code' ? (bars[bars.length - 1]?.code ?? '') : ''}
                    onFocus={() => { if (b) onSelect(b.id) }}
                    onKeyDown={(ev) => onKey(ev, row, col)}
                    onChange={(ev) => {
                      const v = ev.target.value
                      if (col === 'type') setType(row, v)
                      else if (col === 'qty') write(row, { qty: v })
                      else if (col === 'code') write(row, { code: v })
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
        <span>ENTER/TAB NEXT · SHIFT+TAB BACK · ↑↓ ROW · PGUP/PGDN SCREEN · TY: S=STR 1=L 2=U</span>
      </div>
    </section>
  )
}
