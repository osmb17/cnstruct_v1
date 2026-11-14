// Clickable dimensions on a standard-plan / section diagram.
//
// The diagram itself is a server-rendered PNG, so the backend also sends the
// rectangle of every label that has a form field behind it (see
// web/diagram_gen.py _collect_hotspots). We lay transparent buttons over the
// image in percentage coordinates, so they track it however the CSS scales it.
//
// Editing writes straight into the same `values` state the sidebar form uses —
// that is what makes the input box update in step with the drawing.

import { useEffect, useRef, useState } from 'react'
import type { DiagramHotspot } from '../api'
import type { FormState, FormValue } from '../types'
import { fmtInches, parseFtInFeet } from '../lib/fmt'

interface Props {
  hotspots: DiagramHotspot[]
  values: FormState
  onCommit: (field: string, value: FormValue) => void
  // Per-field limits from the template schema: a drag clamps to min/max and,
  // where the field is a choice list (OL's L = 7/10/14/21), snaps to the
  // nearest choice. Missing entries just mean no clamp.
  limits?: Record<string, { min: number | null; max: number | null; choices: string[] | null }>
}

/** What a drag of `deltaPx` along the dimension line (whose drawn length is
 *  `spanPx`) means for the field, in the field's own unit, snapped to 1/8"
 *  (or to the nearest choice) and clamped to the schema limits. Returns null
 *  when the hotspot has no drag spec or the current value cannot be read. */
export function dragToFieldValue(
  spot: DiagramHotspot, deltaPx: number, spanPx: number, values: FormState,
  limits?: Props['limits'],
): FormValue | null {
  if (!spot.drag || spanPx <= 0) return null
  const inchesPerPx = spot.drag.inches / spanPx
  const dIn = deltaPx * inchesPerPx
  const isIn = spot.field.endsWith('_in')
  const cur = isIn ? parseFloat(String(values[spot.field] ?? ''))
    : (parseFtInFeet(String(values[spot.field] ?? '')) ?? NaN) * 12
  if (!Number.isFinite(cur)) return null
  let nextIn = spot.mode === 'interior' ? cur + dIn : cur + dIn
  nextIn = Math.round(nextIn * 8) / 8                         // 1/8" steps
  const lim = limits?.[spot.field]
  if (lim?.choices && lim.choices.length) {
    // choice fields are in the field's own unit (ft for *_ft)
    const unit = isIn ? 1 : 12
    const want = nextIn / unit
    const best = lim.choices.map(Number).filter(Number.isFinite)
      .reduce((a, b) => Math.abs(b - want) < Math.abs(a - want) ? b : a)
    return String(best)
  }
  const unit = isIn ? 1 : 12
  let v = nextIn / unit
  if (lim?.min != null) v = Math.max(lim.min, v)
  if (lim?.max != null) v = Math.min(lim.max, v)
  return isIn ? String(Math.round(v * 8) / 8) : fmtInches(v * 12)
}

const wallThickIn = (v: FormState): number => {
  const t = parseFloat(String(v.wall_thick_in ?? ''))
  return Number.isFinite(t) ? t : 0
}

/** Typed text -> the value to store, in whatever unit the field expects.
 *  Field names carry their unit (the engine's own `_in` / `_ft` convention),
 *  so "9" on a T slot stays inches while 4'-0" on an X slot stays feet-inch. */
/** Rewrite one zone of a ring schedule, leaving every other zone alone.
 *
 *  The drawing labels a zone by the count it RESOLVED to, so the balance zone
 *  reads "7@12" even though the schedule says "bal@12". Retyping that as a
 *  fixed 7 would quietly freeze a zone that is meant to stretch, so "bal" is
 *  kept unless the count actually changed. */
export function rewriteScheduleZone(
  schedule: string, index: number, typed: string, shownValue: string,
): string | null {
  const parts = schedule.split(',')
  if (index < 0 || index >= parts.length) return null

  const t = typed.trim()
  if (!t) return null
  const m = /^(?:(\d+)\s*@\s*)?([\d.]+)$/.exec(t.replace(/"/g, ''))
  if (!m) return null
  const [, countRaw, spacingRaw] = m
  const spacing = parseFloat(spacingRaw)
  if (!Number.isFinite(spacing) || spacing <= 0) return null

  const wasBalance = /\b(bal|balance|rest|remainder)\b/i.test(parts[index])
                     || !/@/.test(parts[index].trim())
  const shownCount = /^(\d+)/.exec(shownValue)?.[1]
  const countUnchanged = countRaw == null || countRaw === shownCount

  parts[index] = wasBalance && countUnchanged
    ? ` bal@${spacing}`
    : ` ${countRaw ?? shownCount ?? '1'}@${spacing}`
  return parts.join(',').trim()
}

export function hotspotToFieldValue(
  spot: DiagramHotspot, typed: string, values: FormState,
): FormValue | null {
  const t = typed.trim()
  if (!t) return null

  if (spot.mode === 'zone') {
    return rewriteScheduleZone(
      String(values[spot.field] ?? ''), spot.zone_index ?? -1, t, spot.value)
  }

  if (spot.field.endsWith('_in')) {
    // Unqualified values and inch marks are inches, including mixed fractions.
    // Only explicit feet notation should pass through the feet parser.
    const inchText = t.replace(/["″]$/, '').trim()
    const mixed = /^(?:(\d+)\s+)?(\d+)\/(\d+)$/.exec(inchText)
    const asFeet = /['′-]/.test(t) ? parseFtInFeet(t) : null
    const inches = /^[\d.]+$/.test(inchText) ? Number(inchText)
      : mixed ? Number(mixed[1] ?? 0) + Number(mixed[2]) / Number(mixed[3])
      : asFeet != null ? asFeet * 12 : NaN
    return Number.isFinite(inches) ? String(inches) : null
  }

  const feet = parseFtInFeet(t)
  if (feet == null) return null
  const inches = feet * 12
  // An interior (clear) dimension drives the exterior input, the same
  // round-trip the X/Y Interior boxes in the sidebar already do.
  return fmtInches(spot.mode === 'interior' ? inches + 2 * wallThickIn(values) : inches)
}

export default function DiagramHotspots({ hotspots, values, onCommit, limits }: Props) {
  const [active, setActive] = useState<number | null>(null)
  const [draft, setDraft] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  // A drag in progress: which hotspot, where it started, and the live value
  // shown while the pointer moves. Commit happens on release; the drawing
  // then redraws through the same debounced path a typed edit uses.
  const [drag, setDrag] = useState<{ i: number; startX: number; startY: number; preview: string } | null>(null)
  const canvasRef = useRef<HTMLDivElement | null>(null)

  function spanPx(spot: DiagramHotspot, el: HTMLElement): number {
    // the dimension line's drawn length, in the pointer's pixels
    const r = el.getBoundingClientRect()
    const d = spot.drag!
    return d.axis === 'x' ? Math.abs(d.x1 - d.x0) * r.width : Math.abs(d.y1 - d.y0) * r.height
  }

  function dragDelta(spot: DiagramHotspot, ev: { clientX: number; clientY: number }, start: { startX: number; startY: number }): number {
    const d = spot.drag!
    const raw = d.axis === 'x' ? ev.clientX - start.startX : ev.clientY - start.startY
    // sign: moving the pointer toward the line's far end grows the value
    const dir = d.axis === 'x' ? Math.sign(d.x1 - d.x0) : Math.sign(d.y1 - d.y0)
    return raw * (dir || 1)
  }

  function onPointerDown(i: number, ev: React.PointerEvent<HTMLButtonElement>) {
    const spot = hotspots[i]
    if (!spot.drag) return
    canvasRef.current = ev.currentTarget.parentElement as HTMLDivElement
    ev.currentTarget.setPointerCapture(ev.pointerId)
    setDrag({ i, startX: ev.clientX, startY: ev.clientY, preview: spot.value })
  }

  function onPointerMove(ev: React.PointerEvent<HTMLButtonElement>) {
    if (!drag || !canvasRef.current) return
    const spot = hotspots[drag.i]
    const next = dragToFieldValue(spot, dragDelta(spot, ev, drag), spanPx(spot, canvasRef.current), values, limits)
    if (next != null) setDrag({ ...drag, preview: String(next) })
  }

  function onPointerUp(ev: React.PointerEvent<HTMLButtonElement>) {
    if (!drag || !canvasRef.current) return
    const spot = hotspots[drag.i]
    const moved = Math.abs(ev.clientX - drag.startX) + Math.abs(ev.clientY - drag.startY)
    const next = dragToFieldValue(spot, dragDelta(spot, ev, drag), spanPx(spot, canvasRef.current), values, limits)
    setDrag(null)
    if (moved < 3) { open(drag.i); return }            // a click, not a drag: type it
    if (next != null && String(next) !== String(values[spot.field] ?? '')) onCommit(spot.field, next)
  }

  // Close the editor if the page changes underneath it.
  useEffect(() => { setActive(null) }, [hotspots])
  useEffect(() => { if (active != null) inputRef.current?.select() }, [active])

  function open(i: number) {
    setDraft(hotspots[i].value)
    setActive(i)
  }

  function commit() {
    if (active == null) return
    const spot = hotspots[active]
    const next = hotspotToFieldValue(spot, draft, values)
    if (next != null) onCommit(spot.field, next)
    setActive(null)
  }

  return (
    <>
      {hotspots.map((h, i) => (
        <button
          key={`${h.field}-${i}`}
          type="button"
          className={'diagram-hotspot' + (active === i ? ' is-open' : '')}
          style={{
            left: `${h.x * 100}%`,
            top: `${h.y * 100}%`,
            width: `${h.w * 100}%`,
            height: `${h.h * 100}%`,
          }}
          title={h.drag ? `Drag or click to edit ${h.label}` : `Click to edit ${h.label}`}
          aria-label={`Edit ${h.label}, currently ${h.value}`}
          data-draggable={h.drag ? (h.drag.axis === 'x' ? 'x' : 'y') : undefined}
          onClick={h.drag ? undefined : () => open(i)}
          onPointerDown={h.drag ? (e) => onPointerDown(i, e) : undefined}
          onPointerMove={h.drag ? onPointerMove : undefined}
          onPointerUp={h.drag ? onPointerUp : undefined}
          onPointerCancel={h.drag ? () => setDrag(null) : undefined}
        />
      ))}

      {drag != null && (
        <div
          className="diagram-hotspot-drag"
          style={{
            left: `${(hotspots[drag.i].x + hotspots[drag.i].w / 2) * 100}%`,
            top: `${hotspots[drag.i].y * 100}%`,
          }}
        >
          {hotspots[drag.i].label}: {drag.preview}
        </div>
      )}

      {active != null && (
        <div
          className="diagram-hotspot-editor"
          style={{
            left: `${(hotspots[active].x + hotspots[active].w / 2) * 100}%`,
            top: `${(hotspots[active].y + hotspots[active].h) * 100}%`,
          }}
        >
          <label>{hotspots[active].label}</label>
          <input
            ref={inputRef}
            value={draft}
            autoFocus
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') { e.preventDefault(); commit() }
              if (e.key === 'Escape') { e.preventDefault(); setActive(null) }
            }}
            onBlur={commit}
          />
        </div>
      )}
    </>
  )
}
