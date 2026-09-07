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
// In the Classic workspace every taggable bar is labelled from the start
// (showAll), so the drawing reads as a finished detail. Hover and selection then
// pick one out of that set: the chosen tag lifts and the rest dim, rather than
// tags appearing and disappearing under the pointer. Callers that pass showAll
// false keep the older one-at-a-time behaviour.
//
// Two levels of tag, so a dozen can sit on one drawing without burying it:
//   at rest              mark + "12 x #6 x 6'-0"", what a sheet prints on a leader
//   hovered or pinned    the same, plus the placement note ("wall horiz (Y), top
//                        2'-0" zone") in a block hanging BELOW the tag
// That block is deliberately out of flow: the placer measures each tag's
// offsetHeight to stack its band, so if expanding one grew its box the whole
// column would shuffle under the pointer.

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
}

interface Placed {
  i: number
  bar: Bar
  note: string
  ax: number          // anchor, px within the canvas
  ay: number
  edge: 'T' | 'R' | 'B' | 'L'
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

const GAP = 8
// How far outside the drawing the tag bands sit. On a phone the drawing has a
// few hundred pixels to live in, and 28px of clear air each side is width it
// cannot spare — the tags still read fine tucked closer in.
const OUT_PAD = 28
const OUT_PAD_NARROW = 10
const NARROW_CANVAS = 420

export default function DiagramBarTags({
  bars, barZones, zones, hoveredIndex, selectedIndex, showAll, onSelect,
}: Props) {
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

  // Which side a tag hangs on comes from where its anchor sits inside the
  // drawing's own zone SPREAD, not the raw 0..1 of the PNG: diagram frames
  // carry uneven margins, so measuring against the image would push nearly
  // every tag to one side. Taken over ALL the view's zones, not just the
  // visible ones, so a bar does not jump sides as tags come and go.
  const zs = Object.values(zones)
  const span = (vals: number[]) => {
    const lo = Math.min(...vals), hi = Math.max(...vals)
    return { lo, size: hi - lo || 1 }
  }
  const sx = zs.length ? span(zs.map((z) => z.x)) : { lo: 0, size: 1 }

  const outPad = box.w < NARROW_CANVAS ? OUT_PAD_NARROW : OUT_PAD

  const items: Placed[] = []
  if (box.w > 0) {
    for (const i of taggableBars(bars, barZones, zones)) {
      if (!visible(i)) continue
      const [name, note] = barZones[zoneKey(bars[i])]
      const z = zones[name]
      const nx = (z.x - sx.lo) / sx.size
      // Everything starts on the side its anchor is nearest. A tag is wide
      // and short, so a side column has room for a dozen while the top band
      // fits about three across -- sending every high anchor to the top (the
      // deck bars, the hoop, the upper wall course) crowded that band into
      // overlapping rows while both sides sat empty. T and B now only catch
      // what genuinely will not fit, decided below against real heights.
      const edge: Placed['edge'] = nx < 0.5 ? 'L' : 'R'
      items.push({
        i, bar: bars[i], note, edge,
        ax: z.x * box.w, ay: z.y * box.h,
        x: 0, y: 0,
        h: heights.current.get(i) ?? 30,
        w: tagRefs.current.get(i)?.offsetWidth ?? 0,
      })
    }
  }

  // Lay each band out along its own axis: side bands stack down, top and
  // bottom bands run across. Push past the neighbour, then pull the run back
  // inside; if it still does not fit, spread evenly so nothing leaves the
  // viewport (wingwall type E puts 17 tags on one side and hits this).
  const layout = (band: Placed[], extent: number,
                  sizeOf: (it: Placed) => number,
                  want: (it: Placed) => number,
                  put: (it: Placed, v: number) => void) => {
    if (!band.length) return false
    const pos: number[] = []
    let floor = 0
    for (const it of band) {
      const v = Math.max(floor, want(it) - sizeOf(it) / 2)
      pos.push(v)
      floor = v + sizeOf(it) + GAP
    }
    let ceil = extent
    for (let k = band.length - 1; k >= 0; k--) {
      if (pos[k] + sizeOf(band[k]) > ceil) pos[k] = ceil - sizeOf(band[k])
      ceil = pos[k] - GAP
    }
    const total = band.reduce((sum, it) => sum + sizeOf(it), 0)
      + GAP * (band.length - 1)
    if (band.length > 1 && total > extent) {
      const step = (extent - sizeOf(band[band.length - 1])) / (band.length - 1)
      band.forEach((_, k) => { pos[k] = k * step })
    }
    band.forEach((it, k) => put(it, pos[k]))
    return total > extent
  }

  // Spill only what does not fit. Walking in from both ends sends the
  // highest anchors to the top band and the lowest to the bottom, which is
  // also where their leaders read most naturally.
  const stackHeight = (band: Placed[]) =>
    band.reduce((sum, it) => sum + it.h, 0) + GAP * Math.max(0, band.length - 1)

  for (const e of ['L', 'R'] as const) {
    const band = items.filter((it) => it.edge === e).sort((a, b) => a.ay - b.ay)
    let head = 0
    let tail = band.length - 1
    while (head < tail && stackHeight(band.slice(head, tail + 1)) > box.h) {
      if (head <= band.length - 1 - tail) band[head++].edge = 'T'
      else band[tail--].edge = 'B'
    }
  }

  for (const e of ['L', 'R'] as const) {
    const band = items.filter((it) => it.edge === e).sort((a, b) => a.ay - b.ay)
    layout(band, box.h, (it) => it.h, (it) => it.ay, (it, v) => { it.y = v })
    band.forEach((it) => {
      it.x = e === 'L' ? -(it.w + outPad) : box.w + outPad
    })
  }
  for (const e of ['T', 'B'] as const) {
    const band = items.filter((it) => it.edge === e).sort((a, b) => a.ax - b.ax)
    // A side band that overflows can spread down the drawing's whole height,
    // but a top or bottom band only has the view's width. Rather than let the
    // even spread push tags into each other, stagger alternates into a second
    // row -- the way a sheet does when a run of marks won't fit on one line.
    const crowded = layout(band, box.w, (it) => it.w, (it) => it.ax,
                           (it, v) => { it.x = v })
    const rowH = Math.max(0, ...band.map((it) => it.h)) + GAP
    band.forEach((it, k) => {
      const tier = crowded && k % 2 === 1 ? 1 : 0
      it.y = e === 'T'
        ? -(it.h + outPad + tier * rowH)
        : box.h + outPad + tier * rowH
    })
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
          // Leave from the edge of the tag that faces the drawing.
          const fx = it.edge === 'L' ? it.x + it.w
                   : it.edge === 'R' ? it.x
                   : it.x + it.w / 2
          const fy = it.edge === 'T' ? it.y + it.h
                   : it.edge === 'B' ? it.y
                   : it.y + it.h / 2
          return (
            <line key={it.i} x1={fx} y1={fy} x2={it.ax} y2={it.ay}
                  markerEnd="url(#bar-tag-head)"
                  className={hoveredIndex === it.i ? 'is-on' : undefined} />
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
          className={'bar-tag bar-tag-' + it.edge
            + (hoveredIndex === it.i ? ' is-on' : '')
            + (selectedIndex === it.i ? ' is-selected' : '')}
          style={{ left: it.x, top: it.y }}
          onClick={() => onSelect?.(selectedIndex === it.i ? null : it.i)}
        >
          <span className="bar-tag-mark">
            {it.bar.mark ? `Mark ${it.bar.mark}` : (it.bar.rule_mark || '\u2014')}
          </span>
          <span className="bar-tag-qty">
            {it.bar.qty} {'\u00d7'} {it.bar.size} {'\u00d7'} {it.bar.length}
          </span>
          {/* Out of flow — see the note at the top of the file. */}
          <span className="bar-tag-detail">
            <span className="bar-tag-note">{it.note}</span>
          </span>
        </div>
      ))}
    </div>
  )
}
