// Freestyle Barlist Builder: drawings as data.
//
// A bar drawing, and a whole barlist page, is a flat list of primitives in
// points. The on-screen preview paints them as SVG and the PDF writer paints
// the same list as PDF operators, so the export is the preview by
// construction: there is no second renderer to drift.
import { type EvaluatedBar, formatShop } from './barModel'

export type Anchor = 'start' | 'middle' | 'end'
export type Prim =
  | { t: 'line'; x1: number; y1: number; x2: number; y2: number; w: number; dash?: boolean; gray?: boolean }
  | { t: 'circle'; cx: number; cy: number; r: number; w: number; dash?: boolean }
  | { t: 'text'; x: number; y: number; text: string; size: number; anchor: Anchor; bold?: boolean; gray?: boolean }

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

export function textWidth(text: string, size: number, bold = false): number {
  let w = 0
  for (const ch of printable(text)) w += HELV[ch.charCodeAt(0) - 32] ?? 556
  return (w / 1000) * size * (bold ? 1.06 : 1)       // Helvetica-Bold runs about 6% wider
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
const STROKE = 1.2
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))

/** The bar as a dimensioned schematic inside `box`. Proportions follow the
 *  entered dimensions within limits (a 40 ft bar must not overflow, a 6 in leg
 *  must stay visible); the numbers printed are always the entered values. A
 *  missing dimension is drawn dashed and labelled "?": never guessed. */
export function drawBar(e: EvaluatedBar, box: Box, size = 10): Prim[] {
  const out: Prim[] = []
  const label = (key: string) => (e.dims16[key] != null ? formatShop(e.dims16[key] as number) : '?')
  const dash = (key: string) => e.dims16[key] == null
  const text = (x: number, y: number, s: string, anchor: Anchor, gray = false) =>
    out.push({ t: 'text', x, y, text: s, size, anchor, gray })
  const line = (x1: number, y1: number, x2: number, y2: number, d: boolean) =>
    out.push({ t: 'line', x1, y1, x2, y2, w: STROKE, dash: d || undefined })
  const cx = box.x + box.w / 2
  const cy = box.y + box.h / 2
  const FULL = 20 * 12 * 16                                  // a 20 ft bar spans the box

  if (e.spec.id === 'straight') {
    const len = clamp(((e.dims16.L ?? FULL / 2) / FULL) * box.w, box.w * 0.35, box.w * 0.9)
    const y = cy + size * 0.5
    line(cx - len / 2, y, cx + len / 2, y, dash('L'))
    text(cx, y - 4, label('L'), 'middle')
    return out
  }

  if (e.spec.id === 'U' || e.spec.id === 'L') {
    const body = e.dims16.B ?? FULL / 6
    const sideW = textWidth('00-00 0/0', size)             // room kept for a leg label
    const bodyLen = clamp((body / FULL) * box.w * 2.2, box.w * 0.22, box.w - 2 * sideW - 8)
    const legOf = (key: string) => clamp(((e.dims16[key] ?? body / 2) / body) * bodyLen, box.h * 0.22, box.h * 0.5)
    const top = cy - box.h * 0.12
    const x1 = cx - bodyLen / 2, x2 = cx + bodyLen / 2
    line(x1, top, x2, top, dash('B'))
    text(cx, top - 4, label('B'), 'middle')
    const a = legOf('A')
    line(x1, top, x1, top + a, dash('A'))
    text(x1 - 4, top + a / 2 + size * 0.35, label('A'), 'end')
    if (e.spec.id === 'U') {
      const g = legOf('G')
      line(x2, top, x2, top + g, dash('G'))
      text(x2 + 4, top + g / 2 + size * 0.35, label('G'), 'start')
    }
    return out
  }

  // Circular hoop: a preview only (no verified developed length).
  const r = Math.min(box.h * 0.34, box.w * 0.18)
  out.push({ t: 'circle', cx, cy: cy + size * 0.4, r, w: STROKE, dash: dash('OD') || undefined })
  text(cx, cy + size * 0.4 - r - 4, `${label('OD')} OD`, 'middle')
  text(cx + r + 6, cy + size * 0.75, `${label('LAP')} Lap`, 'start')
  text(cx, cy + size * 0.4 + r + size + 1, 'preview: not verified', 'middle', true)
  return out
}
