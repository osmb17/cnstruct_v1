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
  placeTag, nearestOnBox, tailOnMark, rectContains, MIN_ARROWHEAD_SIZE, LEADER_STROKE_PX,
  MIN_VISIBLE_LEADER_LENGTH, MIN_TAG_TARGET_CLEARANCE, REACHES, NARROW_CANVAS, type Rect, type Pt,
} from './tagPlacement'

// Mobile overrides (Dane, 2026-09-20, on an iPhone): only the congested G2
// calls are nudged to a clear approach. The physical anchor is untouched;
// this is presentation only, keyed by view + mark. All other calls retain the
// approved desktop placement and the server's existing direction.
const MOBILE_APPROACH: Record<string, Record<string, string>> = {
  'Section C-C (D72B)': { '505': 'left', '506': 'above-right', '400': 'above', '502': 'left' },
  'Section H-H (D72B)': { '502': 'right', '505': 'left', '600': 'left' },
}
import { resolveLanding } from './leaderLanding'

/** The G2 Inlet outside right-angle bar: the line target the C-C MK505
 *  landing below was drawn for. */
function isG2CornerRightAngle(bar: Bar): boolean {
  return bar.source_rule === 'rule_g2_right_angle'
}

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
  /** the view's name, for the mobile overrides; optional */
  viewName?: string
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
  labelElbowX?: number // H-H phone: horizontal connection beside the MK text
  tailMeasured?: boolean // tail already set from the measured MK text
  tailElbowX?: number    // level shoulder from the MK mark before the leader turns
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

/** The label's text lines (MK name, spacing) as boxes relative to its
 *  top-left, in layout px. Empty when the browser gives no text geometry. */
function measureTextLines(el: HTMLElement): Rect[] {
  const out: Rect[] = []
  try {
    const base = el.getBoundingClientRect()
    const sx = el.offsetWidth ? base.width / el.offsetWidth : 1
    const sy = el.offsetHeight ? base.height / el.offsetHeight : 1
    if (!(sx > 0 && sy > 0)) return out
    for (const span of el.querySelectorAll('.bar-tag-mark, .bar-tag-family')) {
      const range = document.createRange()
      range.selectNodeContents(span)
      const r = typeof range.getBoundingClientRect === 'function' ? range.getBoundingClientRect() : null
      if (!r || !(r.width > 0) || !(r.height > 0)) continue
      out.push({ x: (r.left - base.left) / sx, y: (r.top - base.top) / sy, w: r.width / sx, h: r.height / sy })
    }
  } catch { /* no text geometry: tails stay on the label box */ }
  return out
}

export default function DiagramBarTags({
  bars, barZones, zones, tagLayout, barZonesAll, hoveredIndex, selectedIndex, showAll, onSelect, viewName,
}: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const tagRefs = useRef<Map<number, HTMLDivElement>>(new Map())
  const sizes = useRef<Map<number, { w: number; h: number }>>(new Map())
  // Each label's text lines, relative to its top-left, so a leader tail can
  // meet the letters instead of the transparent, padded label box.
  const textLines = useRef<Map<number, Rect[]>>(new Map())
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
      const lines = measureTextLines(el)
      const prev = textLines.current.get(i)
      const key = (rs: Rect[] | undefined) => (rs ?? []).map((r) => [r.x, r.y, r.w, r.h]
        .map((v) => Math.round(v * 2) / 2).join(',')).join(';')
      if (key(lines) !== key(prev)) {
        textLines.current.set(i, lines)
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
      const next = { w: el.clientWidth, h: el.clientHeight,
                     ar: img && img.naturalWidth ? img.naturalHeight / img.naturalWidth : 0 }
      setBox((cur) => (cur.w === next.w && cur.h === next.h && cur.ar === next.ar) ? cur : next)
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el, { box: 'border-box' })
    const img = el.querySelector('img')
    img?.addEventListener('load', measure)
    return () => { ro.disconnect(); img?.removeEventListener('load', measure) }
  }, [])

  // The mobile pass changes only selected approaches. The image/canvas stays
  // at its normal size so the steel and its normalized anchors do not move.
  const narrow = canvas.w > 0 && canvas.w < NARROW_CANVAS
  const box = { w: canvas.w, h: canvas.h, ix: 0, iy: 0, iw: canvas.w, ih: canvas.h }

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

  // Without a server suggestion, fall back to "outward, level": away from the
  // middle of the registered zones, which is where the drawing sits.
  const xs = Object.values(zones).map((z) => z.x)
  const cx = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0.5

  const items: Placed[] = []
  if (box.w > 0) {
    const order = taggableBars(bars, barZones, zones).filter(visible)
    // Top of the drawing first, so rows of tags read in order and a crowded
    // corner resolves the same way every time. "Top" is where the LABEL
    // will sit, not the anchor: a note hinted above its bar goes before the
    // level note on the row under it, so the level one slides down to make
    // room instead of the upper one being pushed into the title (Junction
    // A-A roof, composition A, 2026-09-19).
    const AX = (z: DiagramZone) => z.x * box.w
    const AY = (z: DiagramZone) => z.y * box.h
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
    const inkFn = ink ? (r: Rect) => inkUnder(ink, r, box.w, box.h) : undefined
    const inkAlong = ink ? (a: Pt, b: Pt) => inkAlongSeg(ink, a, b, box.w, box.h) : undefined
    const exterior = ink ? (r: Rect) => isExterior(ink, r, box.w, box.h) : undefined
    const titleBottom = ink ? titleBand(ink) * box.h : 0
    const mobile = narrow && viewName ? MOBILE_APPROACH[viewName] : undefined
    for (const { i, name, note } of slots) {
      {
        const z = zones[name]
        const lay = tagLayout?.[name]
        // A detailer's approach on the zone ("from:right", "from:below")
        // is the hint itself and is held to; otherwise the server's outward
        // guess, or level away from the drawing's middle.
        const said = hintFromApproach(mobile?.[bars[i].mark] ?? z.from)
        const hint = said ?? (lay ? { ux: lay.ux, uy: lay.uy } : { ux: z.x >= cx ? 1 : -1, uy: 0 })
        const strict = said !== null
        const size = sizes.current.get(i) ?? { w: 96, h: 26 }
        const ax = AX(z), ay = AY(z)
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
            const gx = Math.floor(x / box.w * ink.cols), gy = Math.floor(y / box.h * ink.rows)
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
  }

  // MK505 is a line target: land on clean bar ink between adjacent dots at
  // every viewport size without moving the label chosen by the placer.
  // This is the G2 Inlet outside right-angle bar (corner line). Mark numbers
  // differ per template -- G2 Inlet Top's MK505 is the hoop, and 0.055h below
  // the hoop anchor is blank paper -- so key on the bar's rule, not its mark.
  if (viewName === 'Section C-C (D72B)') {
    for (const it of items) {
      if (isG2CornerRightAngle(it.bar) && it.bar.mark === '505') {
        it.tx = it.ax
        it.ty = it.ay + box.h * 0.055
      }
    }
  }

  // Manual C-C phone corrections, after placement so other calls stay put.
  // Line targets stay on their own bar's x; 505 lands between adjacent dots.
  if (narrow && viewName === 'Section C-C (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g2_')) continue
      if ((it.bar.mark === '505' && isG2CornerRightAngle(it.bar)) || it.bar.mark === '502') {
        it.tx = it.ax
        if (it.bar.mark === '502') it.ty = it.ay
        it.x = it.tx + 32
        it.y = it.bar.mark === '505' ? it.ay + box.h * 0.019 + 24 : it.ty + 24
        it.fx = it.x
        it.fy = it.y
      } else if (it.bar.mark === '503') {
        const from = nearestOnBox({ x: it.tx, y: it.ty }, it)
        it.fx = from.x
        it.fy = from.y
      }
    }
  }

  // Manual H-H phone positions. Only 505's landing slides along its own
  // line, into the gap above the wall-horizontal dot; dot tips stay fixed.
  if (narrow && viewName === 'Section H-H (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g2_')) continue
      switch (it.bar.mark) {
        case '400':
          it.x = box.w * 0.62; it.y = box.h * 0.10
          break
        case '506':
          it.x = box.w * 0.62; it.y = box.h * 0.23
          break
        case '504':
          it.x = box.w * 0.62; it.y = box.h * 0.36
          break
        case '505':
          it.tx = it.ax; it.ty = it.ay + box.h * 0.025
          it.x = box.w * 0.36; it.y = box.h * 0.48
          break
        case '502':
          it.x = box.w * 0.36; it.y = box.h * 0.61
          break
        case '600':
          it.tx = it.ax; it.ty = it.ay
          it.x = box.w * 0.50; it.y = box.h * 0.74
          break
        case '500':
          it.x = box.w * 0.36; it.y = box.h * 0.88
          break
        default:
          continue
      }
      // Measure the actual MK text, not the wider subtitle/label box.
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        it.fx = it.x + text.left - rect.left - 1
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.labelElbowX = it.x - 8
      }
    }
  }

  // G4 C-C phone composition: exterior label territories only. The approved
  // slab, wall, hoop and bottom-mat landings remain untouched.
  if (narrow && viewName === 'Section C-C (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g4_')) continue
      switch (it.bar.mark) {
        case 'S501':
          it.x = box.w * 0.01; it.y = box.h * 0.08
          break
        case '503':
          it.x = box.w * 0.61; it.y = box.h * 0.08
          break
        case '400':
          it.x = box.w * 0.34; it.y = box.h * 0.25
          break
        case 'S500':
          it.x = box.w * 0.61; it.y = box.h * 0.39
          break
        case '501':
          it.x = box.w * 0.61; it.y = box.h * 0.57
          break
        case 'S400':
          it.x = box.w * 0.01; it.y = box.h * 0.74
          break
        case 'S401':
          it.x = box.w * 0.61; it.y = box.h * 0.74
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G4 H-H phone composition: separate the three left callouts and retain
  // independent upper/lower right territories. Landings are unchanged.
  if (narrow && viewName === 'Section H-H (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g4_')) continue
      switch (it.bar.mark) {
        case 'S501':
          it.x = box.w * 0.01; it.y = box.h * 0.10
          break
        case 'S500':
          it.x = box.w * 0.01; it.y = box.h * 0.31
          break
        case '500':
          it.x = box.w * 0.01; it.y = box.h * 0.52
          break
        case '400':
          it.x = box.w * 0.61; it.y = box.h * 0.15
          break
        case '502':
          it.x = box.w * 0.61; it.y = box.h * 0.59
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G2 Expanded G-G phone cleanup: preserve the approved upper composition
  // and spread only the four crowded lower callouts into the side whitespace.
  if (narrow && viewName === 'Section G-G (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g2exp_')) continue
      switch (it.bar.mark) {
        case '601':
          it.x = box.w * 0.68; it.y = box.h * 0.36
          break
        case 'S503':
          it.x = box.w * 0.03; it.y = box.h * 0.78
          break
        case '504':
          it.x = box.w * 0.03; it.y = box.h * 0.62
          break
        case '502':
          it.x = box.w * 0.68; it.y = box.h * 0.55
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G2 Expanded F-F phone composition. These are label-only moves; every
  // rendered landing remains the section renderer's established target.
  if (narrow && viewName === 'Section F-F (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g2exp_')) continue
      switch (it.bar.mark) {
        case '501':
          it.x = box.w * 0.02; it.y = box.h * 0.06
          break
        case '600':
          it.x = box.w * 0.62; it.y = box.h * 0.33
          break
        case '504':
          it.x = box.w * 0.62; it.y = box.h * 0.69
          break
        case '401':
          it.x = box.w * 0.62; it.y = box.h * 0.15
          break
        case '507':
          it.x = box.w * 0.02; it.y = box.h * 0.78
          break
        case '502':
          it.x = box.w * 0.62; it.y = box.h * 0.51
          break
        case '601':
          it.x = box.w * 0.02; it.y = box.h * 0.24
          break
        case '503':
          it.x = box.w * 0.02; it.y = box.h * 0.42
          break
        case 'S503':
          it.x = box.w * 0.62; it.y = box.h * 0.87
          break
        case '505':
          it.x = box.w * 0.02; it.y = box.h * 0.60
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G1 A-A phone composition: keep the five existing landings, and leave
  // the bottom dimension band clear. No plan-view callouts are added here.
  if (narrow && viewName === 'Section A-A (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      switch (it.bar.mark) {
        case '401':
          it.x = box.w * 0.03; it.y = box.h * 0.20
          break
        case '301':
          it.x = box.w * 0.03; it.y = box.h * 0.45
          break
        case '302':
          it.x = box.w * 0.70; it.y = box.h * 0.56
          break
        case 'S400':
          it.x = box.w * 0.03; it.y = box.h * 0.72
          break
        case 'S401':
          it.x = box.w * 0.70; it.y = box.h * 0.72
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G3 B-B phone composition: fixed exterior territories around the section.
  // The established dot/line landings remain untouched.
  if (narrow && viewName === 'Section B-B (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g3_')) continue
      switch (it.bar.mark) {
        case 'S402':
          it.x = box.w * 0.02; it.y = box.h * 0.12
          break
        case '401':
          it.x = box.w * 0.68; it.y = box.h * 0.18
          break
        case '303':
          it.x = box.w * 0.02; it.y = box.h * 0.30
          break
        case '302':
          it.x = box.w * 0.68; it.y = box.h * 0.36
          break
        case '301':
          it.x = box.w * 0.02; it.y = box.h * 0.49
          break
        case '400':
          it.x = box.w * 0.68; it.y = box.h * 0.54
          break
        case '300':
          it.x = box.w * 0.68; it.y = box.h * 0.67
          break
        case 'S400':
          it.x = box.w * 0.02; it.y = box.h * 0.75
          break
        case 'S401':
          it.x = box.w * 0.68; it.y = box.h * 0.82
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G5 D-D phone composition: labels only, split into exterior territories.
  // The established dot/line/dowel landings remain untouched.
  if (narrow && viewName === 'Section D-D (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g5_')) continue
      switch (it.bar.mark) {
        case 'S402':
          it.x = box.w * 0.01; it.y = box.h * 0.10
          break
        case '401':
          it.x = box.w * 0.61; it.y = box.h * 0.18
          break
        case '303':
          it.x = box.w * 0.01; it.y = box.h * 0.32
          break
        case '302':
          it.x = box.w * 0.61; it.y = box.h * 0.43
          break
        case '301':
          it.x = box.w * 0.01; it.y = box.h * 0.55
          break
        case 'S400':
          it.x = box.w * 0.01; it.y = box.h * 0.72
          break
        case 'S401':
          it.x = box.w * 0.61; it.y = box.h * 0.72
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // G6 E-E phone composition: four exterior label territories only.
  // The approved wall and bottom-mat landings remain untouched.
  if (narrow && viewName === 'Section E-E (D72B)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_g6_')) continue
      switch (it.bar.mark) {
        case '401':
          it.x = box.w * 0.01; it.y = box.h * 0.30
          break
        case '403':
          it.x = box.w * 0.61; it.y = box.h * 0.36
          break
        case 'S400':
          it.x = box.w * 0.01; it.y = box.h * 0.72
          break
        case 'S401':
          it.x = box.w * 0.61; it.y = box.h * 0.72
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // OS A-A phone composition: three left-wall labels and two independent
  // bottom-mat territories. Approved D72A landings remain untouched.
  if (narrow && viewName === 'Section A-A (D72A)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_os_')) continue
      switch (it.bar.mark) {
        case '501':
          it.x = box.w * 0.01; it.y = box.h * 0.24
          break
        case '400':
          it.x = box.w * 0.01; it.y = box.h * 0.39
          break
        case '402':
          it.x = box.w * 0.01; it.y = box.h * 0.56
          break
        case 'S500':
          it.x = box.w * 0.01; it.y = box.h * 0.75
          break
        case 'S501':
          it.x = box.w * 0.58; it.y = box.h * 0.75
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // GO A-A phone cleanup: keep 400 exactly on the existing placer and move
  // only the two wall labels and two bottom-mat labels into exterior lanes.
  if (narrow && viewName === 'Section A-A (D72E)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_go_')) continue
      switch (it.bar.mark) {
        case '501':
          it.x = box.w * 0.01; it.y = box.h * 0.25
          break
        case '402':
          it.x = box.w * 0.01; it.y = box.h * 0.51
          break
        case 'S600':
          it.x = box.w * 0.01; it.y = box.h * 0.72
          break
        case 'S601':
          it.x = box.w * 0.61; it.y = box.h * 0.72
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // GDO B-B phone cleanup: keep 400 on the existing placer and separate the
  // two wall labels plus the line/dot bottom-mat callouts. Landings stay fixed.
  if (narrow && viewName === 'Section B-B (D72E)'
      && window.matchMedia('(max-width: 559px)').matches) {
    for (const it of items) {
      if (!it.bar.source_rule?.startsWith('rule_gdo_')) continue
      switch (it.bar.mark) {
        case '501':
          it.x = box.w * 0.01; it.y = box.h * 0.16
          break
        case '402':
          it.x = box.w * 0.01; it.y = box.h * 0.47
          break
        case 'S600':
          it.x = box.w * 0.20; it.y = box.h * 0.69
          break
        case 'S601':
          it.x = box.w * 0.61; it.y = box.h * 0.69
          break
        default:
          continue
      }
      const label = tagRefs.current.get(it.i)
      const mark = label?.querySelector('.bar-tag-mark')
      if (label && mark) {
        const range = document.createRange()
        range.selectNodeContents(mark)
        const text = range.getBoundingClientRect()
        const rect = label.getBoundingClientRect()
        const fromRight = it.x < it.tx
        it.fx = it.x + (fromRight ? text.right - rect.left + 1 : text.left - rect.left - 1)
        it.fy = it.y + text.top - rect.top + text.height / 2
        it.tailMeasured = true
      }
    }
  }

  // Every remaining tail starts just off the label's bold MK mark, not on
  // the padded, transparent label box, so the leader reads as belonging to
  // that mark. Tails set by a measured composition
  // above (elbow or measured MK edge) are already on the text. Unmeasured
  // (first pass, or no layout as in jsdom) keeps the box edge.
  for (const it of items) {
    if (it.labelElbowX !== undefined || it.tailMeasured) continue
    const lines = textLines.current.get(it.i)
    if (!lines?.length) continue
    const f = tailOnMark({ x: it.tx, y: it.ty }, { x: it.x, y: it.y, w: it.w, h: it.h }, lines)
    it.fx = f.x
    it.fy = f.y
    it.tailElbowX = f.elbowX
  }

  // With every tag up, "which one is this row?" has to be answered by contrast,
  // not by presence: dim the rest while one is hovered or selected.
  const focused = hoveredIndex !== null || selectedIndex !== null

  return (
    <div className={'bar-tags' + (showAll && focused ? ' is-focused' : '')} ref={wrapRef}>
      <svg className="bar-tag-leaders" viewBox={`0 0 ${box.w} ${box.h}`}
           width={box.w} height={box.h} aria-hidden="true"
           style={items.some(it => it.labelElbowX !== undefined) ? { zIndex: 1, pointerEvents: 'none' } : undefined}>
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
          if (it.labelElbowX !== undefined) {
            const cls = hoveredIndex === it.i ? 'is-on'
              : selectedIndex === it.i ? 'is-selected' : undefined
            return (
              <g key={`${it.i}-${it.ax}-${it.ay}`}>
                <line x1={it.fx} y1={it.fy} x2={it.labelElbowX} y2={it.fy}
                      strokeWidth={LEADER_STROKE_PX} className={cls} />
                <line x1={it.labelElbowX} y1={it.fy} x2={it.tx} y2={it.ty}
                      strokeWidth={LEADER_STROKE_PX} markerEnd="url(#bar-tag-head)" className={cls} />
              </g>
            )
          }
          if (it.tailElbowX !== undefined) {
            const cls = hoveredIndex === it.i ? 'is-on'
              : selectedIndex === it.i ? 'is-selected' : undefined
            return (
              <g key={`${it.i}-${it.ax}-${it.ay}`}>
                <line x1={it.fx} y1={it.fy} x2={it.tailElbowX} y2={it.fy}
                      strokeWidth={LEADER_STROKE_PX} className={cls} />
                <line x1={it.tailElbowX} y1={it.fy} x2={it.tx} y2={it.ty}
                      strokeWidth={LEADER_STROKE_PX} markerEnd="url(#bar-tag-head)" className={cls} />
              </g>
            )
          }
          return (
            <line key={`${it.i}-${it.ax}-${it.ay}`} x1={it.fx} y1={it.fy} x2={it.tx} y2={it.ty}
                  strokeWidth={LEADER_STROKE_PX}
                  markerEnd="url(#bar-tag-head)"
                  className={hoveredIndex === it.i ? 'is-on'
                    : selectedIndex === it.i ? 'is-selected' : undefined} />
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
