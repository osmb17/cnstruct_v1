// Bar tags on a diagram: a label carrying one bar's qty/size/length, with a
// leader to the spot in the concrete that bar occupies.
//
// The drawing is a server-rendered PNG, so the backend also sends a named point
// for each zone it drew (web/diagram_gen.py zone()) plus a bar -> zone table
// (web/bar_zones.py). We join those against the barlist the app already holds,
// which is why labelling a drawing costs no second engine run.
//
// Tags are annotation only. Nothing is drawn over the steel itself: the leader
// tip lands on the zone and that is the whole indication.
//
// Default state is empty. One tag appears while a barlist row is hovered, the
// selected row's tag stays up, and fullscreen turns them all on.

import { useLayoutEffect, useRef, useState } from 'react'
import type { Bar } from '../types'
import type { DiagramZone } from '../api'

export interface Props {
  bars: Bar[]
  /** "source_rule|rule_mark" -> [zone name, note] */
  barZones: Record<string, [string, string]>
  /** zone name -> point, in 0..1 of the rendered PNG */
  zones: Record<string, DiagramZone>
  hoveredIndex: number | null
  selectedIndex: number | null
  showAll: boolean
  onSelect?: (i: number | null) => void
  /** 'full' puts the tags in real gutters OUTSIDE the drawing. Inline they have
   *  to overlay the image's own white margin, because .diagram-canvas
   *  shrink-wraps the PNG and the hotspot percentages are measured against it. */
  variant?: 'inline' | 'full'
}

interface Placed {
  i: number
  bar: Bar
  note: string
  ax: number          // anchor, px within the canvas
  ay: number
  side: 'L' | 'R'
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

const GAP = 8
// How far outside the drawing the fullscreen gutters sit.
const OUT_PAD = 28

export default function DiagramBarTags({
  bars, barZones, zones, hoveredIndex, selectedIndex, showAll, onSelect,
  variant = 'inline',
}: Props) {
  const outside = variant === 'full'
  const wrapRef = useRef<HTMLDivElement>(null)
  const tagRefs = useRef<Map<number, HTMLDivElement>>(new Map())
  const heights = useRef<Map<number, number>>(new Map())
  const [box, setBox] = useState({ w: 0, h: 0 })
  const [, remeasure] = useState(0)

  // Tag height varies with how far the note wraps, and is only knowable after
  // the tags are in the DOM. Placement runs with a default on the first pass,
  // so measure afterwards and re-run when anything actually moved -- otherwise
  // a two-line note overlaps the tag below it.
  useLayoutEffect(() => {
    let changed = false
    for (const [i, el] of tagRefs.current) {
      const h = el.offsetHeight
      if (h && heights.current.get(i) !== h) {
        heights.current.set(i, h)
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

  // Which gutter a tag goes in is decided against the middle of the DRAWING,
  // not the middle of the PNG. Diagram frames carry uneven margins (the G-family
  // plan reserves 3.1 units right and 1.6 left), so a fixed 0.5 split sends
  // almost every tag to one side. Taken over all of the view's zones, not just
  // the visible ones, so a bar does not change sides as tags come and go.
  const xs = Object.values(zones).map((z) => z.x)
  const mid = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0.5

  const items: Placed[] = []
  if (box.w > 0) {
    for (const i of taggableBars(bars, barZones, zones)) {
      if (!visible(i)) continue
      const [name, note] = barZones[zoneKey(bars[i])]
      const z = zones[name]
      const ax = z.x * box.w
      const ay = z.y * box.h
      items.push({
        i, bar: bars[i], note, ax, ay,
        side: z.x < mid ? 'L' : 'R',
        y: ay, h: heights.current.get(i) ?? 44,
        w: tagRefs.current.get(i)?.offsetWidth ?? 0,
      })
    }
  }

  // Stack per side: push down past the tag above, then pull the column back up
  // if it runs off the bottom. A single clamped pass stacks the last two on top
  // of each other instead, which shows up as soon as a side has more than a few.
  for (const side of ['L', 'R'] as const) {
    const col = items.filter((it) => it.side === side).sort((a, b) => a.ay - b.ay)
    let floor = 0
    for (const it of col) {
      it.y = Math.max(floor, it.ay - it.h / 2)
      floor = it.y + it.h + GAP
    }
    let ceil = box.h
    for (let k = col.length - 1; k >= 0; k--) {
      if (col[k].y + col[k].h > ceil) col[k].y = ceil - col[k].h
      ceil = col[k].y - GAP
    }
    // If the column is taller than the drawing it cannot both stay clear of
    // itself and stay on screen -- the pull-up pass pushes the top ones to a
    // negative y and they get clipped. Wingwall type E puts 17 tags in one
    // gutter and hits this. Spread them evenly instead: they crowd, but every
    // tag stays visible, which is the more useful failure.
    const stack = col.reduce((sum, it) => sum + it.h, 0) + GAP * (col.length - 1)
    if (col.length > 1 && stack > box.h) {
      const step = (box.h - col[col.length - 1].h) / (col.length - 1)
      col.forEach((it, k) => { it.y = k * step })
    }
  }

  return (
    <div className="bar-tags" ref={wrapRef}>
      <svg className="bar-tag-leaders" viewBox={`0 0 ${box.w} ${box.h}`}
           width={box.w} height={box.h} aria-hidden="true">
        {items.map((it) => (
          <g key={it.i} className={hoveredIndex === it.i ? 'is-on' : undefined}>
            <line x1={it.side === 'L' ? (outside ? -OUT_PAD : 4)
                                       : box.w + (outside ? OUT_PAD : -4)}
                  y1={it.y + it.h / 2}
                  x2={it.ax} y2={it.ay} />
            <circle cx={it.ax} cy={it.ay} r={2.4} />
          </g>
        ))}
      </svg>
      {items.map((it) => (
        <div
          key={it.i}
          ref={(el) => {
            if (el) tagRefs.current.set(it.i, el)
            else tagRefs.current.delete(it.i)
          }}
          className={'bar-tag bar-tag-' + it.side
            + (hoveredIndex === it.i ? ' is-on' : '')
            + (selectedIndex === it.i ? ' is-selected' : '')}
          style={{
            top: it.y,
            [it.side === 'L' ? 'left' : 'right']: outside ? -(it.w + OUT_PAD) : 0,
          }}
          onClick={() => onSelect?.(selectedIndex === it.i ? null : it.i)}
        >
          <span className="bar-tag-mark">{it.bar.mark || it.bar.rule_mark || '—'}</span>
          <span className="bar-tag-qty">
            {it.bar.qty} ~ {it.bar.size} × {it.bar.length}
          </span>
          <span className="bar-tag-note">{it.note}</span>
        </div>
      ))}
    </div>
  )
}
