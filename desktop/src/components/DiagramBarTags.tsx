// Bar tags on a diagram: a label beside the bar it names, on a short leader
// whose tip lands on that exact bar, the way a detailer marks a print by hand:
//
//     MK 504
//     A-bars @5oc  ↘
//
// The drawing is a server-rendered PNG. The backend sends, per view, a named
// anchor for each zone it drew ON THE STEEL (web/diagram_gen.py zone(), resolved
// through web/ink_anchors.py), a bar -> zone table (web/bar_zones.py) and, for
// each zone, the direction and reach its tag should take (web/pdf_shopdrawings
// .suggest_tag_layout: outward, perpendicular to a line target, clear of ink
// and of the other tags). We join those against the barlist the app already
// holds. The screen therefore uses the SAME mark, family, spacing, target and
// placement rules as the printed shop sheet; nothing here decides which bar a
// mark belongs to.
//
// A view whose reinforcement is not drawn ships with no zones, so it gets no
// tags (isometrics, concrete-only plans, the headwall elevation).
//
// Placement is deterministic: anchor + direction * reach, scaled to the canvas,
// then one short push along the same direction if the label would sit on a
// label already placed, then clamped to the canvas. No layout engine.
//
// At rest a tag shows the mark and the family/spacing line. Hover or pin adds
// the fabrication line (qty x size x length) and the full placement note in a
// block hanging below, out of flow, so expanding one does not move the rest.

import { useLayoutEffect, useRef, useState } from 'react'
import type { Bar } from '../types'
import type { DiagramZone, TagLayout } from '../api'
import { shortNote } from './tagText'

export interface Props {
  bars: Bar[]
  /** "source_rule|rule_mark" -> [zone name, note] */
  barZones: Record<string, [string, string]>
  /** zone name -> point, in 0..1 of the rendered PNG */
  zones: Record<string, DiagramZone>
  /** zone name -> suggested direction/reach (server); optional */
  tagLayout?: Record<string, TagLayout>
  hoveredIndex: number | null
  selectedIndex: number | null
  showAll: boolean
  onSelect?: (i: number | null) => void
}

interface Placed {
  i: number
  bar: Bar
  note: string
  short: string
  ax: number          // anchor, px within the canvas
  ay: number
  x: number           // tag left, px
  y: number           // tag top, px
  h: number
  w: number
}

export const zoneKey = (b: Bar) => `${b.source_rule}|${b.rule_mark ?? ''}`

/** Bars that have both a zone assignment and that zone present in this view. */
export function taggableBars(
  bars: Bar[],
  barZones: Props['barZones'],
  zones: Props['zones'],
): number[] {
  return bars.reduce<number[]>((out, b, i) => {
    const entry = barZones[zoneKey(b)]
    if (entry && zones[entry[0]]) out.push(i)
    return out
  }, [])
}

// How far a tag may sit outside the drawing's own box (the canvas is the
// image). Narrow panels get less, so nothing is clipped by the viewport.
const OUT_PAD = 40
const OUT_PAD_NARROW = 12
const NARROW_CANVAS = 420
const PUSH_STEPS = 3

const overlaps = (a: Placed, b: Placed) =>
  a.x < b.x + b.w + 4 && b.x < a.x + a.w + 4 && a.y < b.y + b.h + 4 && b.y < a.y + a.h + 4

export default function DiagramBarTags({
  bars, barZones, zones, tagLayout, hoveredIndex, selectedIndex, showAll, onSelect,
}: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const tagRefs = useRef<Map<number, HTMLDivElement>>(new Map())
  const sizes = useRef<Map<number, { w: number; h: number }>>(new Map())
  const [box, setBox] = useState({ w: 0, h: 0 })
  const [, remeasure] = useState(0)

  // A tag's size is only knowable once it is in the DOM; place with a default
  // on the first pass, measure, and re-run when anything actually changed.
  useLayoutEffect(() => {
    let changed = false
    for (const [i, el] of tagRefs.current) {
      const w = el.offsetWidth, h = el.offsetHeight
      const had = sizes.current.get(i)
      if (w && h && (!had || had.w !== w || had.h !== h)) {
        sizes.current.set(i, { w, h })
        changed = true
      }
    }
    if (changed) remeasure((n) => n + 1)
  })

  // The canvas shrink-wraps the image, so its size is only known after layout
  // and changes whenever the panel resizes. Everything below is in its px.
  useLayoutEffect(() => {
    const el = wrapRef.current?.parentElement
    if (!el) return
    const measure = () => setBox({ w: el.clientWidth, h: el.clientHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const visible = (i: number) =>
    showAll || selectedIndex === i || hoveredIndex === i

  const outPad = box.w < NARROW_CANVAS ? OUT_PAD_NARROW : OUT_PAD
  // Without a server suggestion, fall back to "outward, level": away from the
  // middle of the registered zones, which is where the drawing sits.
  const xs = Object.values(zones).map((z) => z.x)
  const cx = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0.5

  const items: Placed[] = []
  if (box.w > 0) {
    const order = taggableBars(bars, barZones, zones).filter(visible)
    // Top of the drawing first, so rows of tags read in order and the push
    // for a collision always goes the same way.
    order.sort((a, b) => {
      const za = zones[barZones[zoneKey(bars[a])][0]]
      const zb = zones[barZones[zoneKey(bars[b])][0]]
      return za.y - zb.y || za.x - zb.x
    })
    for (const i of order) {
      const [name, note] = barZones[zoneKey(bars[i])]
      const z = zones[name]
      const lay = tagLayout?.[name]
      const ux = lay ? lay.ux : (z.x >= cx ? 1 : -1)
      const uy = lay ? lay.uy : 0
      const reach = (lay ? lay.reach : 0.05) * box.w
      const size = sizes.current.get(i) ?? { w: 96, h: 30 }
      const ax = z.x * box.w, ay = z.y * box.h
      const it: Placed = {
        i, bar: bars[i], note, short: shortNote(note, bars[i].notes),
        ax, ay, x: 0, y: 0, w: size.w, h: size.h,
      }
      for (let step = 0; step <= PUSH_STEPS; step++) {
        const r = reach + step * (size.h + 6)
        const px = ax + ux * r, py = ay + uy * r
        // box centred on the leader end, then shifted so the leader meets
        // its near edge
        it.x = px - size.w / 2 + ux * (size.w / 2)
        it.y = py - size.h / 2 + uy * (size.h / 2)
        if (!items.some((o) => overlaps(o, it))) break
      }
      // Never off the viewport: clamp inside the canvas plus its clear air.
      it.x = Math.min(Math.max(-outPad, it.x), box.w + outPad - size.w)
      it.y = Math.min(Math.max(-outPad, it.y), box.h + outPad - size.h)
      items.push(it)
    }
  }

  // With every tag up, "which one is this row?" has to be answered by contrast,
  // not by presence: dim the rest while one is hovered or selected.
  const focused = hoveredIndex !== null || selectedIndex !== null

  return (
    <div className={'bar-tags' + (showAll && focused ? ' is-focused' : '')} ref={wrapRef}>
      <svg className="bar-tag-leaders" viewBox={`0 0 ${box.w} ${box.h}`}
           width={box.w} height={box.h} aria-hidden="true">
        <defs>
          {/* Shop drawings land the leader with a solid head on the bar, which
              is what makes it obvious WHICH bar is meant. */}
          <marker id="bar-tag-head" viewBox="0 0 10 10" refX="9" refY="5"
                  markerWidth="5" markerHeight="5" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" />
          </marker>
        </defs>
        {items.map((it) => {
          // Leave from the point of the tag's edge nearest the bar, so the
          // leader is as short as the reach and never crosses its own label.
          const fx = Math.min(Math.max(it.ax, it.x), it.x + it.w)
          const fy = Math.min(Math.max(it.ay, it.y), it.y + it.h)
          return (
            <line key={it.i} x1={fx} y1={fy} x2={it.ax} y2={it.ay}
                  markerEnd="url(#bar-tag-head)"
                  className={hoveredIndex === it.i ? 'is-on'
                    : selectedIndex === it.i ? 'is-selected' : undefined} />
          )
        })}
      </svg>
      {items.map((it) => (
        <div
          key={it.i}
          ref={(el) => {
            if (el) tagRefs.current.set(it.i, el)
            else tagRefs.current.delete(it.i)
          }}
          className={'bar-tag'
            + (hoveredIndex === it.i ? ' is-on' : '')
            + (selectedIndex === it.i ? ' is-selected' : '')}
          style={{ left: it.x, top: it.y }}
          onClick={() => onSelect?.(selectedIndex === it.i ? null : it.i)}
        >
          <span className="bar-tag-mark">
            MK {it.bar.mark || it.bar.rule_mark || '—'}
          </span>
          {it.short && <span className="bar-tag-family">{it.short}</span>}
          {/* Out of flow — see the note at the top of the file. */}
          <span className="bar-tag-detail">
            <span className="bar-tag-qty">
              {it.bar.qty} x {it.bar.size} x {it.bar.length}
            </span>
            <span className="bar-tag-note">{it.note}</span>
          </span>
        </div>
      ))}
    </div>
  )
}
