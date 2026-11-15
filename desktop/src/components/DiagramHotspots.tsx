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
import { dragToFieldValue, hotspotToFieldValue, scrubToFieldValue, stepFieldValue, type HotspotLimits } from './hotspotValues'

interface Props {
  hotspots: DiagramHotspot[]
  values: FormState
  onCommit: (field: string, value: FormValue) => void
  // Per-field limits from the template schema: a drag clamps to min/max and,
  // where the field is a choice list (OL's L = 7/10/14/21), snaps to the
  // nearest choice. Missing entries just mean no clamp.
  limits?: HotspotLimits
}

// A drag along a dimension line maps inches at the line's own scale, but a
// line shorter than this counts as this long (2026-11-15).
const MIN_DRAG_SPAN_PX = 140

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
    // the dimension line's drawn length, in the pointer's pixels, floored so
    // a short line (a 9" T on a small pane) is not over-sensitive: at most
    // the whole value per MIN_DRAG_SPAN_PX of drag
    const r = el.getBoundingClientRect()
    const d = spot.drag!
    const len = d.axis === 'x' ? Math.abs(d.x1 - d.x0) * r.width : Math.abs(d.y1 - d.y0) * r.height
    return Math.max(len, MIN_DRAG_SPAN_PX)
  }

  function dragDelta(spot: DiagramHotspot, ev: { clientX: number; clientY: number }, start: { startX: number; startY: number }): number {
    const d = spot.drag!
    const raw = d.axis === 'x' ? ev.clientX - start.startX : ev.clientY - start.startY
    // sign: moving the pointer toward the line's far end grows the value
    const dir = d.axis === 'x' ? Math.sign(d.x1 - d.x0) : Math.sign(d.y1 - d.y0)
    return raw * (dir || 1)
  }

  // Every value drags (owner, 2026-11-15: "be able to drag to increase"):
  // along its drawn dimension line when the drawing has one, else sideways
  // as a scrubber. A press that does not move is still a click: type it.
  function nextValue(spot: DiagramHotspot, ev: { clientX: number; clientY: number },
                     start: { startX: number; startY: number }): FormValue | null {
    if (spot.drag && canvasRef.current) {
      return dragToFieldValue(spot, dragDelta(spot, ev, start), spanPx(spot, canvasRef.current), values, limits)
    }
    return scrubToFieldValue(spot, ev.clientX - start.startX, values, limits)
  }

  function onPointerDown(i: number, ev: React.PointerEvent<HTMLButtonElement>) {
    const spot = hotspots[i]
    if (spot.mode === 'zone') return
    canvasRef.current = ev.currentTarget.parentElement as HTMLDivElement
    ev.currentTarget.setPointerCapture(ev.pointerId)
    setDrag({ i, startX: ev.clientX, startY: ev.clientY, preview: spot.value })
  }

  function onPointerMove(ev: React.PointerEvent<HTMLButtonElement>) {
    if (!drag) return
    const next = nextValue(hotspots[drag.i], ev, drag)
    if (next != null) setDrag({ ...drag, preview: String(next) })
  }

  function onPointerUp(ev: React.PointerEvent<HTMLButtonElement>) {
    if (!drag) return
    const spot = hotspots[drag.i]
    const moved = Math.abs(ev.clientX - drag.startX) + Math.abs(ev.clientY - drag.startY)
    const next = nextValue(spot, ev, drag)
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
          title={h.mode === 'zone' ? `Click to edit ${h.label}` : `Drag or click to edit ${h.label}`}
          aria-label={`Edit ${h.label}, currently ${h.value}`}
          data-draggable={h.mode === 'zone' ? undefined : (h.drag?.axis === 'y' ? 'y' : 'x')}
          onClick={h.mode === 'zone' ? () => open(i) : undefined}
          onPointerDown={h.mode === 'zone' ? undefined : (e) => onPointerDown(i, e)}
          onPointerMove={h.mode === 'zone' ? undefined : onPointerMove}
          onPointerUp={h.mode === 'zone' ? undefined : onPointerUp}
          onPointerCancel={h.mode === 'zone' ? undefined : () => setDrag(null)}
        />
      )).flatMap((btn, i) => {
        const h = hotspots[i]
        if (h.mode === 'zone') return [btn]
        // Step buttons: shown beside the label while it is hovered or
        // focused (always on touch screens); one click = one increment.
        const tall = h.h > h.w * 1.4
        const choice = !!limits?.[h.field]?.choices?.length
        const bigTxt = h.field.endsWith('_in') ? '3"' : `1'-0"`
        const step = (dir: 1 | -1, ev: React.MouseEvent) => {
          const next = stepFieldValue(h, dir, values, limits, ev.shiftKey)
          if (next != null) onCommit(h.field, next)
        }
        return [btn, (
          <span
            key={`${h.field}-${i}-steps`}
            className={'diagram-hotspot-steps' + (tall ? ' is-tall' : '')}
            style={{ left: `${(h.x + h.w) * 100}%`, top: `${h.y * 100}%`, height: `${h.h * 100}%` }}
          >
            {(tall ? [1, -1] as const : [-1, 1] as const).map(dir => (
              <button
                key={dir}
                type="button"
                className="diagram-hotspot-step"
                title={choice ? `${dir > 0 ? 'Next' : 'Previous'} ${h.label}`
                  : `${dir > 0 ? 'Add' : 'Take off'} 1" (Shift: ${bigTxt})`}
                aria-label={`${dir > 0 ? 'Increase' : 'Decrease'} ${h.label}`}
                disabled={stepFieldValue(h, dir, values, limits) == null}
                onClick={(e) => step(dir, e)}
              >{dir > 0 ? '+' : '−'}</button>
            ))}
          </span>
        )]
      })}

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
