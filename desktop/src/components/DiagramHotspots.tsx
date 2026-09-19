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

export default function DiagramHotspots({ hotspots, values, onCommit }: Props) {
  const [active, setActive] = useState<number | null>(null)
  const [draft, setDraft] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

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
          title={`Click to edit ${h.label}`}
          aria-label={`Edit ${h.label}, currently ${h.value}`}
          onClick={() => open(i)}
        />
      ))}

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
