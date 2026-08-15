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
export function hotspotToFieldValue(
  spot: DiagramHotspot, typed: string, values: FormState,
): FormValue | null {
  const t = typed.trim()
  if (!t) return null

  if (spot.field.endsWith('_in')) {
    // Accept a bare number or an inch mark: 9, 9", 0'-9"
    const asFeet = parseFtInFeet(t)
    const inches = /^[\d.]+$/.test(t) ? parseFloat(t)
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
