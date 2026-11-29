// Bar Entry: drawings as data.
//
// A bar drawing, and a whole barlist page, is a flat list of primitives in
// points. The on-screen preview paints them as SVG and the PDF writer paints
// the same list as PDF operators, so the export is the preview by
// construction: there is no second renderer to drift.
import { type EvaluatedBar, bendTag, formatShop } from './barModel'
import { type BendSymbol, BEND_SYMBOLS } from './bendSymbols'

export type Anchor = 'start' | 'middle' | 'end'
export type Prim =
  | { t: 'line'; x1: number; y1: number; x2: number; y2: number; w: number; dash?: boolean; gray?: boolean }
  /** One continuous stroke with round joins: a bar. */
  | { t: 'poly'; pts: [number, number][]; w: number; dash?: boolean }
  | { t: 'circle'; cx: number; cy: number; r: number; w: number; dash?: boolean }
  /** A flat tint behind text (column heads). `shade` is 0 (black) to 1 (white). */
  | { t: 'rect'; x: number; y: number; w: number; h: number; shade: number }
  | { t: 'text'; x: number; y: number; text: string; size: number; anchor: Anchor; bold?: boolean; gray?: boolean; white?: boolean }

// Helvetica advance widths (1/1000 em) for ASCII 32..126, from the Adobe core
// font metrics. Used to wrap text and to place middle/end-anchored text in the
// PDF exactly where the SVG preview puts it.
const HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556,
  556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667,
  556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556,
  500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500,
  500, 334, 260, 334, 584]

/** Printable ASCII only: anything else would be drawn differently by the two renderers. */
export function printable(s: string): string {
  return s.replace(/[‘’′]/g, "'").replace(/[“”″]/g, '"').replace(/[–—]/g, '-')
    .replace(/½/g, '1/2').replace(/¼/g, '1/4').replace(/¾/g, '3/4').replace(/°/g, ' deg')
    .replace(/[^\x20-\x7e]/g, '?')
}

// Helvetica-Bold widths for the characters bold text is right-aligned with
// (weights and totals). Other bold text is left-aligned, where width is unused.
const HELV_BOLD: Record<string, number> = { ' ': 278, '.': 278, ',': 278, '-': 333, '/': 278, '?': 611, l: 278, b: 611, '0': 556, '1': 556, '2': 556,
  '3': 556, '4': 556, '5': 556, '6': 556, '7': 556, '8': 556, '9': 556 }

export function textWidth(text: string, size: number, bold = false): number {
  let w = 0
  for (const ch of printable(text)) {
    const reg = HELV[ch.charCodeAt(0) - 32] ?? 556
    w += bold ? (HELV_BOLD[ch] ?? reg * 1.06) : reg
  }
  return (w / 1000) * size
}

export function wrapText(text: string, size: number, maxWidth: number, maxLines: number): string[] {
  const lines: string[] = []
  let cur = ''
  for (const word of printable(text).split(/\s+/).filter(Boolean)) {
    const next = cur ? `${cur} ${word}` : word
    if (textWidth(next, size) <= maxWidth || !cur) cur = next
    else { lines.push(cur); cur = word }
  }
  if (cur) lines.push(cur)
  if (lines.length > maxLines) {
    const kept = lines.slice(0, maxLines)
    kept[maxLines - 1] = `${kept[maxLines - 1].replace(/.{0,3}$/, '')}...`
    return kept
  }
  return lines
}

export interface Box { x: number; y: number; w: number; h: number }
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))

/** The bar as a dimensioned schematic inside `box`, drawn like the hand
 *  barlists: the bar as one heavy stroke, each dimension beside the segment it
 *  measures. Legs and body share ONE scale, so a U bar keeps its true
 *  proportions; only a segment too small to see is held at a minimum length
 *  (and one too long for the box is held at the box). The numbers are always
 *  the entered values. A missing dimension is dashed and labelled "?". */
export function drawBar(e: EvaluatedBar, box: Box, size = 10, opts: { hints?: boolean } = {}): Prim[] {
  const out: Prim[] = []
  const stroke = Math.max(1.4, size * 0.16)
  const label = (key: string) => (e.dims16[key] != null ? formatShop(e.dims16[key] as number) : '?')
  const missing = (...keys: string[]) => keys.some((k) => e.dims16[k] == null)
  const text = (x: number, y: number, s: string, anchor: Anchor, gray = false, sz = size) =>
    out.push({ t: 'text', x, y, text: s, size: sz, anchor, gray, bold: !gray || undefined })   // dimensions print bold
  const cx = box.x + box.w / 2
  const cy = box.y + box.h / 2
  const FULL = 20 * 12 * 16                                  // a 20 ft straight bar spans the box
  const gap = size * 0.45

  if (e.spec.id === 'straight') {
    const len = clamp(((e.dims16.L ?? FULL / 2) / FULL) * box.w, box.w * 0.3, box.w * 0.92)
    const y = cy + size * 0.55
    out.push({ t: 'poly', pts: [[cx - len / 2, y], [cx + len / 2, y]], w: stroke, dash: missing('L') || undefined })
    text(cx, y - gap - 1, label('L'), 'middle')
    return out
  }

  if (e.spec.id === 'U' || e.spec.id === 'L') {
    const isU = e.spec.id === 'U'
    const body = e.dims16.B ?? 48 * 16
    const a = e.dims16.A ?? body / 3
    const g = isU ? (e.dims16.G ?? a) : 0
    const side = textWidth('00-00 0/0', size) + gap         // room for a leg label
    const availW = box.w - side * (isU ? 2 : 1) - 4
    const availH = box.h - size * 1.6 - 6                   // the body label sits above
    const s = Math.min(availW / body, availH / Math.max(a, g))
    const bodyLen = clamp(body * s, size * 2.6, availW)
    const leg = (v: number) => clamp(v * s, size * 1.1, availH)
    const la = leg(a), lg = isU ? leg(g) : 0
    const top = cy - Math.max(la, lg) / 2 + size * 0.7
    const x1 = cx - bodyLen / 2 + (isU ? 0 : side / 2), x2 = x1 + bodyLen
    const pts: [number, number][] = [[x1, top + la], [x1, top], [x2, top]]
    if (isU) pts.push([x2, top + lg])
    out.push({ t: 'poly', pts, w: stroke, dash: missing('A', 'B', ...(isU ? ['G'] : [])) || undefined })
    text((x1 + x2) / 2, top - gap - 1, label('B'), 'middle')
    text(x1 - gap, top + la / 2 + size * 0.35, label('A'), 'end')
    if (isU) text(x2 + gap, top + lg / 2 + size * 0.35, label('G'), 'start')
    return out
  }

  const sym = e.spec.standards && e.spec.bendType ? BEND_SYMBOLS[e.spec.bendType] : undefined
  if (sym) return drawSymbol(e, sym, box, size, opts.hints === true)

  if (e.spec.id !== 'ring') {
    // A bend type with no symbol (an unknown one): written out the way shop lists
    // write a complex bend ("SPI A=9-1 B=1-6 C=0-3"), never a guessed picture.
    // Only the dimensions that were entered are printed.
    const lineH = size * 1.3
    const entered = e.spec.dims.flatMap((d) => {
      const v = d.count ? e.counts[d.key] : e.dims16[d.key]
      return v == null ? [] : [`${d.key} ${d.count ? `${v} turns` : formatShop(v)}`]
    })
    const head = bendTag(e.spec.bendType) || e.spec.name
    const room = Math.max(1, Math.floor((box.h - lineH) / lineH))
    // Wrap whole items ("D 2 turns" never splits); a list longer than the box ends in "...".
    const lines: string[] = []
    let cur = ''
    for (const item of entered) {
      const next = cur ? `${cur}, ${item}` : item
      if (!cur || textWidth(next, size, true) <= box.w * 0.94) cur = next
      else { lines.push(`${cur},`); cur = item }
    }
    if (cur) lines.push(cur)
    if (lines.length > room) lines.splice(room - 1, lines.length, `${lines[room - 1].replace(/,$/, '')} ...`)
    const top = cy - ((lines.length + (lines.length ? 0 : 1)) * lineH) / 2 + size * 0.35
    text(cx, top, head.charAt(0).toUpperCase() + head.slice(1), 'middle')
    lines.forEach((ln, i) => text(cx, top + (i + 1) * lineH, ln, 'middle'))
    if (!lines.length) text(cx, top + lineH, 'dimensions not entered', 'middle', true, size * 0.85)
    return out
  }

  // Circular hoop: a preview only (no verified developed length).
  const r = Math.min((box.h - size * 3.4) / 2, box.w * 0.2)
  const ry = cy + size * 0.1
  out.push({ t: 'circle', cx, cy: ry, r, w: stroke, dash: missing('OD') || undefined })
  text(cx, ry - r - gap, `${label('OD')} OD`, 'middle', true)
  text(cx + r + gap + 2, ry + size * 0.35, `${label('LAP')} Lap`, 'start', true, size * 0.9)
  text(cx, ry + r + size * 0.95, 'preview: not verified', 'middle', true, size * 0.8)
  return out
}

/** A Standards bend type drawn as its chart symbol, fitted to `box` (the chart's
 *  proportions, not this bar's). Each entered value prints at its letter's spot;
 *  with `hints` (the editor), a letter not entered yet shows in gray. */
function drawSymbol(e: EvaluatedBar, sym: BendSymbol, box: Box, size: number, hints: boolean): Prim[] {
  const out: Prim[] = []
  const s = Math.min(box.w / sym.w, box.h / sym.h)
  const ox = box.x + (box.w - sym.w * s) / 2
  const oy = box.y + (box.h - sym.h * s) / 2
  const at = (x: number, y: number): [number, number] => [ox + x * s, oy + y * s]
  const stroke = Math.max(1.2, size * 0.13)
  for (const line of sym.bar) out.push({ t: 'poly', pts: line.map(([x, y]) => at(x, y)), w: stroke })
  for (const d of sym.dims ?? []) {
    for (let i = 1; i < d.length; i++) {
      const [x1, y1] = at(...d[i - 1]), [x2, y2] = at(...d[i])
      out.push({ t: 'line', x1, y1, x2, y2, w: 0.5, gray: true })
    }
  }
  const fs = size * 0.78
  for (const d of e.spec.dims) {
    const spot = sym.at[d.key]
    if (!spot) continue
    const [x, y] = at(spot[0], spot[1])
    const v = d.count ? e.counts[d.key] : e.dims16[d.key]
    const label = v == null ? (hints ? d.key : '') : d.count ? `${v} turns` : formatShop(v)
    if (label) out.push({ t: 'text', x, y: y + fs * 0.35, text: label, size: fs, anchor: spot[2] ?? 'middle', bold: v != null || undefined, gray: v == null || undefined })
  }
  return out
}
