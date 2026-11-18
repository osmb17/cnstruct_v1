// Freestyle Barlist Builder: the printed barlist as pages of primitives.
//
// Layout follows the barlists Vista Steel already sends out: quantity and size
// on the left, the dimensioned bar in the middle, placement notes on the
// right, weight last. A row is never split across pages.
import {
  type BarlistDoc, type EvaluatedBar, STATUS_LABEL, type Totals, evaluateBar, formatShop, formatWeight,
  suggestMarks, totals,
} from './barModel'
import { type Prim, drawBar, printable, textWidth, wrapText } from './barDrawing'

export const PAGE = { w: 612, h: 792, margin: 48 }           // US Letter, points
const COL = { qty: PAGE.margin, draw: 150, drawW: 200, desc: 362, descW: 128, weight: PAGE.w - PAGE.margin }
const ROW_H = 62
const RING_H = 84
const HEAD_H = 26
const BODY_TOP = 150
const BODY_BOTTOM = PAGE.h - 54

export interface Layout {
  pages: Prim[][]
  rowPage: Record<string, number>
  evals: EvaluatedBar[]
  marks: Record<string, string>
  totals: Totals
  approved: boolean                 // every bar on the list is approved
}

function header(doc: BarlistDoc, approved: boolean): Prim[] {
  const j = doc.job
  const out: Prim[] = []
  const t = (x: number, y: number, text: string, size: number, o: Partial<Extract<Prim, { t: 'text' }>> = {}) =>
    out.push({ t: 'text', x, y, text: printable(text), size, anchor: 'start', ...o })
  t(PAGE.margin, 58, 'VISTA STEEL', 16, { bold: true })
  t(PAGE.margin, 72, 'Barlist', 10, { gray: true })
  if (!approved) t(PAGE.w - PAGE.margin, 58, 'DRAFT: not approved for fabrication', 9, { anchor: 'end', gray: true })
  const rows: [string, string][] = [['Customer', j.customer], ['Job', j.job_name], ['Job #', j.job_number]]
  rows.forEach(([k, v], i) => {
    t(PAGE.margin, 94 + i * 13, k, 8.5, { gray: true })
    t(PAGE.margin + 50, 94 + i * 13, v || '-', 10)
  })
  const right: [string, string][] = [['Ship to', j.ship_to], ['Date', j.date], ['Detailer', j.detailer]]
  if (j.reference.trim()) right.push(['Ref', j.reference])
  let y = 94
  for (const [k, v] of right) {
    const lines = k === 'Ship to' ? wrapText(v || '-', 10, 190, 2) : [printable(v || '-')]
    t(330, y, k, 8.5, { gray: true })
    lines.forEach((ln, i) => t(380, y + i * 12, ln, 10))
    y += 13 + (lines.length - 1) * 12
  }
  out.push({ t: 'line', x1: PAGE.margin, y1: 138, x2: PAGE.w - PAGE.margin, y2: 138, w: 0.8 })
  return out
}

function row(e: EvaluatedBar, mark: string, y: number, h: number): Prim[] {
  const out: Prim[] = []
  const mid = y + h / 2
  const t = (x: number, yy: number, text: string, size: number, o: Partial<Extract<Prim, { t: 'text' }>> = {}) =>
    out.push({ t: 'text', x, y: yy, text: printable(text), size, anchor: 'start', ...o })
  t(COL.qty, mid + 4, `${e.qty ?? '?'} ${e.size !== null ? `#${e.size}` : '#?'}`, 12)
  const sub = [mark && `mk ${mark}`, e.grade !== null && e.grade !== 60 && `Gr ${e.grade}`,
    e.spec.bendType && `T${e.spec.bendType}`].filter(Boolean).join('  ')
  if (sub) t(COL.qty, mid + 16, sub, 7.5, { gray: true })
  out.push(...drawBar(e, { x: COL.draw, y, w: COL.drawW, h }, 10))
  const lines = wrapText(e.bar.description, 9.5, COL.descW, 4)
  const top = mid + 3 - ((lines.length - 1) * 11.5) / 2
  lines.forEach((ln, i) => t(COL.desc, top + i * 11.5, ln, 9.5))
  // Weight is last, and only a verified weight is printed as a plain number.
  if (e.weight !== null && e.weightFinal) {
    t(COL.weight, mid + 3, `${formatWeight(e.weight)} lb`, 9.5, { anchor: 'end' })
    if (e.cut16 !== null) t(COL.weight, mid + 14, `cut ${formatShop(e.cut16)}`, 7.5, { anchor: 'end', gray: true })
  } else {
    t(COL.weight, mid + 3, STATUS_LABEL[e.status].toUpperCase(), 7.5, { anchor: 'end', gray: true })
    if (e.weight !== null) t(COL.weight, mid + 14, `est. ${formatWeight(e.weight)} lb`, 7.5, { anchor: 'end', gray: true })
  }
  return out
}

export function layoutDocument(doc: BarlistDoc, opts: { summary?: boolean } = {}): Layout {
  const evals = doc.bars.map(evaluateBar).filter((e) => e.status !== 'draft')
  const marks = suggestMarks(evals)
  const tot = totals(evals, doc.structures)
  const approved = evals.length > 0 && evals.every((e) => e.status === 'approved')
  const groups = [...doc.structures.map((s) => ({ name: s.name, id: s.id as string | null })),
    { name: doc.structures.length ? 'Ungrouped' : '', id: null }]
    .map((g) => ({ ...g, bars: evals.filter((e) => (doc.structures.some((s) => s.id === e.bar.structureId) ? e.bar.structureId : null) === g.id) }))
    .filter((g) => g.bars.length)

  const bodies: Prim[][] = [[]]
  const rowPage: Record<string, number> = {}
  let y = BODY_TOP
  const need = (h: number) => {
    if (y + h > BODY_BOTTOM) { bodies.push([]); y = BODY_TOP }
  }
  const page = () => bodies[bodies.length - 1]
  for (const g of groups) {
    const firstH = g.bars[0].spec.id === 'ring' ? RING_H : ROW_H
    need((g.name ? HEAD_H : 0) + firstH)                    // a heading never sits alone at a page foot
    if (g.name) {
      page().push({ t: 'text', x: PAGE.margin, y: y + 14, text: printable(g.name), size: 11.5, anchor: 'start', bold: true })
      page().push({ t: 'line', x1: PAGE.margin, y1: y + 19, x2: PAGE.margin + Math.max(60, textWidth(g.name, 11.5, true)),
        y2: y + 19, w: 0.6 })
      y += HEAD_H
    }
    for (const e of g.bars) {
      const h = e.spec.id === 'ring' ? RING_H : ROW_H
      need(h)
      page().push(...row(e, e.bar.mark.trim() || marks[e.bar.id] || '', y, h))
      rowPage[e.bar.id] = bodies.length - 1
      y += h
    }
    y += 8
  }

  // Totals: verified weight only; anything else is named, never added in.
  const notes = [tot.estimated > 0 && `${formatWeight(tot.estimated)} lb estimated (needs review) not included`,
    tot.pending > 0 && `${tot.pending} bar${tot.pending === 1 ? '' : 's'} without a weight yet`].filter(Boolean) as string[]
  need(30 + notes.length * 11)
  page().push({ t: 'line', x1: 330, y1: y + 4, x2: PAGE.w - PAGE.margin, y2: y + 4, w: 0.8 })
  page().push({ t: 'text', x: 330, y: y + 20, text: 'Total weight', size: 10.5, anchor: 'start', bold: true })
  page().push({ t: 'text', x: COL.weight, y: y + 20, text: `${formatWeight(tot.final)} lb`, size: 10.5, anchor: 'end' })
  notes.forEach((n, i) => page().push({ t: 'text', x: COL.weight, y: y + 32 + i * 11, text: n, size: 7.5, anchor: 'end', gray: true }))

  if (opts.summary) {
    bodies.push([])
    y = BODY_TOP
    const block = (title: string, data: Record<string, number>) => {
      page().push({ t: 'text', x: PAGE.margin, y: y + 14, text: title, size: 11.5, anchor: 'start', bold: true })
      y += 24
      for (const [k, v] of Object.entries(data)) {
        page().push({ t: 'text', x: PAGE.margin + 8, y: y + 10, text: printable(k), size: 10, anchor: 'start' })
        page().push({ t: 'text', x: 330, y: y + 10, text: `${formatWeight(v)} lb`, size: 10, anchor: 'end' })
        y += 15
      }
      y += 10
    }
    block('Weight by bar size', tot.bySize)
    block('Weight by structure', tot.byStructure)
    block('Weight by grade', tot.byGrade)
    block('Straight and bent', { Straight: tot.straight, Bent: tot.bent })
    block('Total (verified bars only)', { 'All bars': tot.final })
  }

  const head = header(doc, approved)
  const pages = bodies.map((body, i) => [
    ...head, ...body,
    { t: 'text', x: PAGE.w - PAGE.margin, y: PAGE.h - 30, text: `Page ${i + 1} of ${bodies.length}`, size: 8.5, anchor: 'end', gray: true } as Prim,
    { t: 'text', x: PAGE.margin, y: PAGE.h - 30, text: printable([doc.job.job_number, doc.job.job_name].filter(Boolean).join('  ')),
      size: 8.5, anchor: 'start', gray: true } as Prim,
  ])
  return { pages, rowPage, evals, marks, totals: tot, approved }
}
