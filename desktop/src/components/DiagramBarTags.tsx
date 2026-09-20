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
// Placement is deterministic and in SCREEN pixels (tagPlacement.ts): the
// server's direction is the first choice, then the nearest clear spot under
// one drafting scale (a visible leader shaft, clear air around the anchor,
// no label on another label or on another bar's target, ink avoided). The
// arrow tip is always the anchor; nothing here decides which bar a mark
// belongs to. No layout engine.
//
// A tag shows the mark and the family/spacing line, nothing else: the
// fabrication line (qty x size x length) and the full placement note stay in
// the schedule row it highlights, and in the tag's tooltip on hover.

import { useLayoutEffect, useRef, useState } from 'react'
import type { Bar } from '../types'
import type { DiagramZone, TagLayout } from '../api'
import { shortNote } from './tagText'
import {
  placeTag, laneFor, layoutLane, layoutSideLane, nearestOnBox, rectContains,
  MIN_ARROWHEAD_SIZE, LEADER_STROKE_PX, MIN_VISIBLE_LEADER_LENGTH, MIN_TAG_TARGET_CLEARANCE,
  REACHES, NARROW_CANVAS, TAG_GAP, type Rect, type Pt, type Lanes, type LaneItem, type LaneSide,
} from './tagPlacement'
import { resolveLanding } from './leaderLanding'

export interface Props {
  bars: Bar[]
  /** "source_rule|rule_mark" -> [zone name, note] */
  barZones: Record<string, [string, string]>
  /** zone name -> point, in 0..1 of the rendered PNG */
  zones: Record<string, DiagramZone>
  /** zone name -> suggested direction/reach (server); optional */
  tagLayout?: Record<string, TagLayout>
  /** every [zone, note] a bar takes on this view (a repeated mark); optional */
  barZonesAll?: Record<string, [string, string][]>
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
  fx: number          // leader start, on the tag's edge
  fy: number
  tx: number          // leader landing: the anchor, or a clean run of its stroke
  ty: number
  ex?: number         // dogleg elbow (lane layout): label -> elbow -> landing
  ey?: number
}

export const zoneKey = (b: Bar) => `${b.source_rule}|${b.rule_mark ?? ''}`

/** "above-left" -> unit direction the label sits in, y down; null when the
 *  zone carries no approach. Mirrors web/pdf_shopdrawings._hint_axes. */
export function hintFromApproach(frm: string | undefined): { ux: number; uy: number } | null {
  if (!frm) return null
  let ux = 0, uy = 0
  for (const part of frm.split('-')) {
    if (part === 'left') ux = -1
    else if (part === 'right') ux = 1
    else if (part === 'above') uy = -1
    else if (part === 'below') uy = 1
  }
  if (!ux && !uy) return null
  const n = Math.hypot(ux, uy)
  return { ux: ux / n, uy: uy / n }
}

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

// Ink grid sampled from the rendered PNG so a label prefers clear paper on
// the screen it is actually drawn on (the server's suggestion was scored on
// its own nominal label size). One pass per image.
const INK_GRID = 400
export interface InkGrid {
  cols: number; rows: number; bits: Uint8Array
  /** ink extents in grid cells (the drawing's footprint) */
  x0: number; y0: number; x1: number; y1: number
}

export function sampleInk(img: HTMLImageElement): InkGrid | null {
  try {
    const cols = INK_GRID
    const rows = Math.max(1, Math.round(INK_GRID * (img.naturalHeight / (img.naturalWidth || 1))))
    const cv = document.createElement('canvas')
    cv.width = cols; cv.height = rows
    const ctx = cv.getContext('2d')
    if (!ctx) return null
    ctx.drawImage(img, 0, 0, cols, rows)
    const d = ctx.getImageData(0, 0, cols, rows).data
    const bits = new Uint8Array(cols * rows)
    let x0 = cols, y0 = rows, x1 = 0, y1 = 0
    for (let i = 0; i < cols * rows; i++) {
      const lum = (d[i * 4] + d[i * 4 + 1] + d[i * 4 + 2]) / 3
      if (d[i * 4 + 3] > 40 && lum < 200) {
        bits[i] = 1
        const x = i % cols, y = (i - x) / cols
        if (x < x0) x0 = x
        if (x > x1) x1 = x
        if (y < y0) y0 = y
        if (y > y1) y1 = y
      }
    }
    return { cols, rows, bits, x0, y0, x1, y1 }
  } catch {
    return null
  }
}

/** Where the drawing's title band ends, as a fraction of the height: the
 *  first block of ink rows from the top plus a little air (the section's
 *  name runs across the top of every base). Mirrors
 *  web/pdf_shopdrawings.title_band. 0 when nothing reads as a title. */
export function titleBand(g: InkGrid): number {
  const rowInk = (y: number) => {
    let n = 0
    for (let x = 0; x < g.cols; x++) n += g.bits[y * g.cols + x]
    return n / g.cols > 0.002
  }
  let top = 0
  while (top < g.rows && !rowInk(top)) top++
  if (top >= g.rows * 0.15) return 0
  let end = top, gap = 0
  const tol = Math.max(1, Math.round(g.rows * 0.012))
  while (end < g.rows && gap < tol) {
    gap = rowInk(end) ? 0 : gap + 1
    end++
  }
  // `end` ran `gap` empty rows past the last title ink; those are air
  return Math.min(0.12, (end - gap + Math.round(g.rows * 0.008)) / g.rows)
}

/** Is a rect wholly outside the drawing's ink footprint? */
export function isExterior(g: InkGrid, r: Rect, cw: number, ch: number): boolean {
  const c0 = r.x / cw * g.cols, c1 = (r.x + r.w) / cw * g.cols
  const r0 = r.y / ch * g.rows, r1 = (r.y + r.h) / ch * g.rows
  return c1 < g.x0 || c0 > g.x1 || r1 < g.y0 || r0 > g.y1
}

/** Ink fraction under a rect, canvas px -> grid. */
export function inkUnder(g: InkGrid, r: Rect, cw: number, ch: number): number {
  const c0 = Math.max(0, Math.floor(r.x / cw * g.cols)), c1 = Math.min(g.cols, Math.ceil((r.x + r.w) / cw * g.cols))
  const r0 = Math.max(0, Math.floor(r.y / ch * g.rows)), r1 = Math.min(g.rows, Math.ceil((r.y + r.h) / ch * g.rows))
  if (c1 <= c0 || r1 <= r0) return 0
  let hit = 0
  for (let y = r0; y < r1; y++) for (let x = c0; x < c1; x++) hit += g.bits[y * g.cols + x]
  return hit / ((c1 - c0) * (r1 - r0))
}

/** How many ink runs (lines) a segment crosses, skipping the last few px
 *  before the tip (that is the bar the leader is meant to land on). A leader
 *  that crosses other steel reads as pointing at that steel. */
export function inkAlongSeg(g: InkGrid, a: Pt, b: Pt, cw: number, ch: number, skip = 6): number {
  const L = Math.hypot(b.x - a.x, b.y - a.y)
  if (L <= skip) return 0
  const n = Math.max(2, Math.round(L / 1.5))
  let runs = 0, inInk = false
  for (let k = 0; k < n; k++) {
    const t = (k / (n - 1)) * (1 - skip / L)
    const x = Math.floor((a.x + (b.x - a.x) * t) / cw * g.cols)
    const y = Math.floor((a.y + (b.y - a.y) * t) / ch * g.rows)
    const on = x >= 0 && x < g.cols && y >= 0 && y < g.rows && g.bits[y * g.cols + x] === 1
    if (on && !inInk) runs++
    inInk = on
  }
  return runs
}

export default function DiagramBarTags({
  bars, barZones, zones, tagLayout, barZonesAll, hoveredIndex, selectedIndex, showAll, onSelect,
}: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const tagRefs = useRef<Map<number, HTMLDivElement>>(new Map())
  const sizes = useRef<Map<number, { w: number; h: number }>>(new Map())
  // canvas size and the image's aspect; the image rect is derived below
  const [canvas, setBox] = useState({ w: 0, h: 0, ar: 0 })
  const [, remeasure] = useState(0)
  const [ink, setInk] = useState<InkGrid | null>(null)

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
    const measure = () => {
      const img = el.querySelector('img') as HTMLImageElement | null
      const next = {
        w: el.clientWidth, h: el.clientHeight,
        ar: img && img.naturalWidth ? img.naturalHeight / img.naturalWidth : 0,
      }
      // same numbers: no state change (a fresh object every notification
      // would re-render, re-measure and notify again, without end)
      setBox((cur) => (cur.w === next.w && cur.h === next.h && cur.ar === next.ar) ? cur : next)
    }
    measure()
    // border-box: the lanes (below) are padding on the canvas
    const ro = new ResizeObserver(measure)
    ro.observe(el, { box: 'border-box' })
    const img = el.querySelector('img')
    if (img) {
      ro.observe(img, { box: 'border-box' })
      img.addEventListener('load', measure)
    }
    return () => { ro.disconnect(); img?.removeEventListener('load', measure) }
  }, [])

  // The drawing's ink, for the whitespace preference. Re-sampled when the
  // sibling <img> changes source (a new view).
  useLayoutEffect(() => {
    const img = wrapRef.current?.parentElement?.querySelector('img') as HTMLImageElement | null
    if (!img) { setInk(null); return }
    let alive = true
    const go = () => { if (alive) setInk(sampleInk(img)) }
    if (img.complete && img.naturalWidth) go()
    else img.addEventListener('load', go, { once: true })
    return () => { alive = false; img.removeEventListener('load', go) }
  }, [zones])

  const visible = (i: number) =>
    showAll || selectedIndex === i || hoveredIndex === i

  // Narrow presentation (a phone): labels reflow into lanes around the
  // drawing instead of shrinking onto it. Fixed lane geometry, so nothing
  // measured feeds back into the layout that produced it: two rows of
  // two-line notes above and below, and a side lane the CSS wraps side
  // notes into. The canvas grows by the lanes (CSS vars on the parent) and
  // the image rect follows from the canvas width and the image's aspect.
  const narrow = canvas.w > 0 && canvas.w < NARROW_CANVAS
  const ROW_H = 30 + TAG_GAP
  const LANE_ROWS = 3
  const laneTB = narrow ? LANE_ROWS * ROW_H + TAG_GAP : 0
  const sideW = narrow ? Math.max(0, Math.min(80, Math.floor((canvas.w - 190) / 2))) : 0
  const iw = Math.max(0, canvas.w - 2 * sideW)
  const box = { w: canvas.w, h: canvas.h, ix: sideW, iy: laneTB, iw, ih: iw * canvas.ar }
  useLayoutEffect(() => {
    const el = wrapRef.current?.parentElement
    if (!el) return
    el.classList.toggle('has-tag-lanes', narrow)
    const set = (k: string, v: string) => { if (el.style.getPropertyValue(k) !== v) el.style.setProperty(k, v) }
    set('--tag-lane-top', `${laneTB}px`)
    set('--tag-lane-bottom', `${laneTB}px`)
    set('--tag-lane-side', `${sideW}px`)
  }, [narrow, laneTB, sideW])
  useLayoutEffect(() => () => {
    const el = wrapRef.current?.parentElement
    if (!el) return
    el.classList.remove('has-tag-lanes')
    for (const k of ['--tag-lane-top', '--tag-lane-bottom', '--tag-lane-side']) el.style.removeProperty(k)
  }, [])

  // Without a server suggestion, fall back to "outward, level": away from the
  // middle of the registered zones, which is where the drawing sits.
  const xs = Object.values(zones).map((z) => z.x)
  const cx = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0.5

  const items: Placed[] = []
  const laneOf = new Map<number, LaneSide>()
  if (box.w > 0) {
    const order = taggableBars(bars, barZones, zones).filter(visible)
    // Top of the drawing first, so rows of tags read in order and a crowded
    // corner resolves the same way every time. "Top" is where the LABEL
    // will sit, not the anchor: a note hinted above its bar goes before the
    // level note on the row under it, so the level one slides down to make
    // room instead of the upper one being pushed into the title (Junction
    // A-A roof, composition A, 2026-09-19).
    // anchors are fractions of the IMAGE; the canvas may carry lanes around it
    const AX = (z: DiagramZone) => box.ix + z.x * box.iw
    const AY = (z: DiagramZone) => box.iy + z.y * box.ih
    const labelY = (z: DiagramZone) => {
      const h = hintFromApproach(z.from)
      return AY(z) + (h ? h.uy * REACHES[0] : 0)
    }
    // Every placement (a repeated mark is placed once per zone it takes),
    // in label order, not grouped by bar.
    const slots: { i: number; name: string; note: string }[] = []
    for (const i of order) {
      const pairs = barZonesAll?.[zoneKey(bars[i])] ?? [barZones[zoneKey(bars[i])]]
      for (const [name, note] of pairs) if (zones[name]) slots.push({ i, name, note })
    }
    slots.sort((a, b) => {
      const za = zones[a.name], zb = zones[b.name]
      return labelY(za) - labelY(zb) || za.x - zb.x
    })
    const anchors: Pt[] = Object.values(zones).map((z) => ({ x: AX(z), y: AY(z) }))
    const placedBoxes: Rect[] = []
    const leaders: [Pt, Pt][] = []
    // ink helpers work in image px: translate canvas rects/points to the image
    const toImgR = (r: Rect): Rect => ({ x: r.x - box.ix, y: r.y - box.iy, w: r.w, h: r.h })
    const toImgP = (p: Pt): Pt => ({ x: p.x - box.ix, y: p.y - box.iy })
    const inkFn = ink ? (r: Rect) => inkUnder(ink, toImgR(r), box.iw, box.ih) : undefined
    const inkAlong = ink ? (a: Pt, b: Pt) => inkAlongSeg(ink, toImgP(a), toImgP(b), box.iw, box.ih) : undefined
    const exterior = ink ? (r: Rect) => isExterior(ink, toImgR(r), box.iw, box.ih) : undefined
    const titleBottom = box.iy + (ink ? titleBand(ink) * box.ih : 0)
    // Lanes (a phone). The lanes judge "outer third" against the STEEL: the
    // box spanned by every anchor on the view (the sheet's margins and
    // dimension chains would otherwise pull a wall into the middle).
    const lanes: Lanes | null = narrow ? {
      top: { edge: box.iy, rows: LANE_ROWS, rowH: ROW_H },
      bottom: { edge: box.iy + box.ih, rows: LANE_ROWS, rowH: ROW_H },
    } : null
    const axs = anchors.map((p) => p.x), ays = anchors.map((p) => p.y)
    const steelRect: Rect = axs.length
      ? { x: Math.min(...axs), y: Math.min(...ays),
          w: Math.max(1, Math.max(...axs) - Math.min(...axs)), h: Math.max(1, Math.max(...ays) - Math.min(...ays)) }
      : { x: box.ix, y: box.iy, w: box.iw, h: box.ih }
    const laneItems: Record<LaneSide, LaneItem[]> = { top: [], bottom: [], left: [], right: [] }
    const pending: { i: number; name: string; note: string; ax: number; ay: number
                     size: { w: number; h: number }; kind?: string }[] = []
    for (const { i, name, note } of slots) {
      {
        const z = zones[name]
        const lay = tagLayout?.[name]
        // A detailer's approach on the zone ("from:right", "from:below")
        // is the hint itself and is held to; otherwise the server's outward
        // guess, or level away from the drawing's middle.
        const said = hintFromApproach(z.from)
        const hint = said ?? (lay ? { ux: lay.ux, uy: lay.uy } : { ux: z.x >= cx ? 1 : -1, uy: 0 })
        const strict = said !== null
        const size = sizes.current.get(i) ?? { w: 96, h: 26 }
        const ax = AX(z), ay = AY(z)
        if (lanes) {
          // a phone: the label goes to a lane (laid out below, all at once);
          // its lane is the detailer's approach or where its steel sits,
          // never the server's outward guess
          // the detailer's approach first, then the server's outward
          // direction for the zone (perpendicular to the steel, clear of
          // ink), then where the steel sits
          const which = laneFor(said, ax, ay, steelRect, lay ? { ux: lay.ux, uy: lay.uy } : null)
          laneItems[which].push({ key: `${i}|${name}`, ax, ay, w: size.w, h: size.h })
          pending.push({ i, name, note, ax, ay, size, kind: z.kind })
          laneOf.set(i, which)
          continue
        }
        const pick = placeTag({
          ax, ay, w: size.w, h: size.h, cw: box.w, ch: box.h, hint, strict, titleBottom,
          placed: placedBoxes, leaders,
          anchors: anchors.filter((p) => p.x !== ax || p.y !== ay),
          ink: inkFn, inkAlong, exterior,
        })
        // The label is placed by the semantic anchor; the leader may then
        // land on a clean run of the same stroke (leaderLanding.ts) so the
        // head does not merge with a crossing bar's dot. The label itself
        // never moves for that.
        let from = pick.from, tip: Pt = { x: ax, y: ay }
        const landing = resolveLanding(tip, z.kind, ink ? {
          ink: (x, y) => {
            const gx = Math.floor((x - box.ix) / box.iw * ink.cols), gy = Math.floor((y - box.iy) / box.ih * ink.rows)
            return gx >= 0 && gx < ink.cols && gy >= 0 && gy < ink.rows && ink.bits[gy * ink.cols + gx] === 1
          },
        } : null, pick.box)
        if (landing.moved) {
          const f = nearestOnBox(landing, pick.box)
          const shaft = Math.hypot(f.x - landing.x, f.y - landing.y)
          if (shaft >= MIN_VISIBLE_LEADER_LENGTH
              && !rectContains(pick.box, landing, MIN_TAG_TARGET_CLEARANCE)) {
            from = f
            tip = { x: landing.x, y: landing.y }
          }
        }
        items.push({
          i, bar: bars[i], note, short: shortNote(note, bars[i].notes),
          ax, ay, x: pick.box.x, y: pick.box.y, w: size.w, h: size.h,
          fx: from.x, fy: from.y, tx: tip.x, ty: tip.y,
        })
        placedBoxes.push(pick.box)
        leaders.push([from, tip])
      }
    }
    if (lanes) {
      const placedLane = [
        ...layoutLane(laneItems.top, lanes.top, 'top', box.w),
        ...layoutLane(laneItems.bottom, lanes.bottom, 'bottom', box.w),
        ...layoutSideLane(laneItems.left, 'left', 0, box.ix - TAG_GAP, box.h),
        ...layoutSideLane(laneItems.right, 'right', box.ix + box.iw + TAG_GAP, box.w, box.h),
      ]
      for (const p of placedLane) {
        const s = pending.find((q) => `${q.i}|${q.name}` === p.key)!
        // the tip may still move to a clean run of the same stroke
        let tip: Pt = p.tip
        const inkAt = ink ? (x: number, y: number) => {
          const gx = Math.floor((x - box.ix) / box.iw * ink.cols), gy = Math.floor((y - box.iy) / box.ih * ink.rows)
          return gx >= 0 && gx < ink.cols && gy >= 0 && gy < ink.rows && ink.bits[gy * ink.cols + gx] === 1
        } : null
        const landing = resolveLanding(tip, s.kind, inkAt ? { ink: inkAt } : null, p.box)
        if (landing.moved) tip = { x: landing.x, y: landing.y }
        const side = laneOf.get(s.i) === 'left' || laneOf.get(s.i) === 'right'
        if (side && s.kind === 'vline' && inkAt) {
          // a side note on a vertical bar lands LEVEL with itself where the
          // same bar runs on (within a hand's reach of the anchor), so three
          // notes on neighbouring bars do not converge on one spot
          let want = Math.min(Math.max(p.from.y, s.ay - 40), s.ay + 40)
          // never slide past a neighbouring note's bar: the leaders would cross
          for (const o of laneItems[laneOf.get(s.i)!]) {
            if (o.key === p.key) continue
            if (o.ay > s.ay && o.ay - 12 < want) want = Math.max(s.ay, o.ay - 12)
            if (o.ay < s.ay && o.ay + 12 > want) want = Math.min(s.ay, o.ay + 12)
          }
          const step = want > s.ay ? 1 : -1
          const onBar = (y: number) => inkAt(s.ax, y) || inkAt(s.ax - 1, y) || inkAt(s.ax + 1, y)
          let y = want
          while ((y - s.ay) * step > 0 && !onBar(y)) y -= step * 2
          tip = { x: s.ax, y }
        }
        // a plumb leader straight over its bar, or a side note, needs no elbow
        const straight = Math.abs(p.from.x - tip.x) < 1 || (p.elbow.x === p.from.x && p.elbow.y === p.from.y)
        items.push({
          i: s.i, bar: bars[s.i], note: s.note, short: shortNote(s.note, bars[s.i].notes),
          ax: s.ax, ay: s.ay, x: p.box.x, y: p.box.y, w: s.size.w, h: s.size.h,
          fx: p.from.x, fy: p.from.y, tx: tip.x, ty: tip.y,
          ex: straight ? undefined : p.elbow.x, ey: straight ? undefined : p.elbow.y,
        })
      }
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
              is what makes it obvious WHICH bar is meant. userSpaceOnUse so
              the head keeps its screen size whatever the stroke or zoom;
              refX at the tip so the tip is exactly on the anchor. */}
          <marker id="bar-tag-head" viewBox="0 0 10 10" refX="10" refY="5"
                  markerUnits="userSpaceOnUse"
                  markerWidth={MIN_ARROWHEAD_SIZE * 1.15} markerHeight={MIN_ARROWHEAD_SIZE * 0.8}
                  orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" />
          </marker>
        </defs>
        {items.map((it) => {
          // Shaft from the label edge to the landing (the anchor, or a clean
          // run of the same bar); the marker draws the head with its tip there.
          const cls = hoveredIndex === it.i ? 'is-on' : selectedIndex === it.i ? 'is-selected' : undefined
          if (it.ex !== undefined && it.ey !== undefined) {
            return (
              <polyline key={`${it.i}-${it.ax}-${it.ay}`}
                        points={`${it.fx},${it.fy} ${it.ex},${it.ey} ${it.tx},${it.ty}`}
                        fill="none" strokeWidth={LEADER_STROKE_PX}
                        markerEnd="url(#bar-tag-head)" className={cls} />
            )
          }
          return (
            <line key={`${it.i}-${it.ax}-${it.ay}`} x1={it.fx} y1={it.fy} x2={it.tx} y2={it.ty}
                  strokeWidth={LEADER_STROKE_PX}
                  markerEnd="url(#bar-tag-head)"
                  className={cls} />
          )
        })}
      </svg>
      {items.map((it) => (
        <div
          key={`${it.i}-${it.ax}-${it.ay}`}
          ref={(el) => {
            if (el) tagRefs.current.set(it.i, el)
            else tagRefs.current.delete(it.i)
          }}
          className={'bar-tag'
            + (laneOf.get(it.i) ? ` in-lane-${laneOf.get(it.i)}` : '')
            + (hoveredIndex === it.i ? ' is-on' : '')
            + (selectedIndex === it.i ? ' is-selected' : '')}
          style={{ left: it.x, top: it.y }}
          title={`${it.bar.qty} x ${it.bar.size} x ${it.bar.length}\n${it.note}`}
          onClick={() => onSelect?.(selectedIndex === it.i ? null : it.i)}
        >
          <span className="bar-tag-mark">
            MK {it.bar.mark || it.bar.rule_mark || '—'}
          </span>
          {it.short && <span className="bar-tag-family">{it.short}</span>}
        </div>
      ))}
    </div>
  )
}
