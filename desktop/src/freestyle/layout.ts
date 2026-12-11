// Bar Entry: the printed barlist as pages of primitives.
//
// The sheet follows the barlists Vista Steel already sends out: the company
// and delivery details at the top, then for each bar the quantity and size,
// the dimensioned bar, and the placement note, in tight rows. Cut length and
// weight are added at the right, weight last. A row is never split across
// pages; later pages carry a slim header so they hold more rows.
import {
  type BarlistDoc, type EvaluatedBar, STATUS_LABEL, type Totals, UNIT_STATE_LABEL, evaluateBar, formatShop, formatWeight,
  roundWeight, shapeLabel, suggestMarks, totals, unitState,
} from './barModel'
import { type Prim, drawBar, printable, textWidth, wrapText } from './barDrawing'

export const PAGE = { w: 612, h: 792, margin: 42 }           // US Letter, points
const L = PAGE.margin, R = PAGE.w - PAGE.margin
// Columns: quantity + size | bar | placement | cut | weight
const COL = { qty: L + 4, draw: 104, drawW: 200, desc: 314, descW: 122, cut: 486, weight: R - 4 }
const ROW = { straight: 40, bent: 64, ring: 84 }
const HEAD_H = 24
const UNIT_H = 30
const FIRST_TOP = 148                                         // body start under the full header
const NEXT_TOP = 84                                           // body start under the slim header
const BOTTOM = PAGE.h - 46
const RULE = 0.35                                             // hairline between rows

export interface RowBox { id: string; page: number; y: number; h: number }
export interface Layout {
  pages: Prim[][]
  rows: RowBox[]
  rowPage: Record<string, number>
  evals: EvaluatedBar[]
  marks: Record<string, string>
  totals: Totals
  approved: boolean                 // every bar on the list is approved
}

type TextOpts = Partial<Extract<Prim, { t: 'text' }>>
const txt = (out: Prim[], x: number, y: number, text: string, size: number, o: TextOpts = {}) =>
  out.push({ t: 'text', x, y, text: printable(text), size, anchor: 'start', ...o })

function columnHeads(out: Prim[], y: number): void {
  out.push({ t: 'rect', x: L, y, w: R - L, h: 15, shade: 0.94 })
  const h = (x: number, s: string, o: TextOpts = {}) => txt(out, x, y + 10.8, s, 8, { gray: true, ...o })
  h(COL.qty, 'QTY   SIZE'); h(COL.draw + COL.drawW / 2, 'BAR', { anchor: 'middle' }); h(COL.desc, 'PLACEMENT')
  h(COL.cut, 'CUT', { anchor: 'end' }); h(COL.weight, 'WEIGHT', { anchor: 'end' })
}

/** Shown until every bar is approved (Dane's approve step, owner 2026-12-03:
 *  keep it, make it clearer). A solid stamp plus how far along the list is. */
export const DRAFT_TEXT = 'Not approved for fabrication'

function draftStamp(out: Prim[], done: number, all: number): void {
  const y = 77, h = 15, w = textWidth('DRAFT', 9.5, true) + 14
  out.push({ t: 'rect', x: L, y, w, h, shade: 0 })
  txt(out, L + w / 2, y + 10.8, 'DRAFT', 9.5, { bold: true, white: true, anchor: 'middle' })
  txt(out, L + w + 8, y + 10.8, DRAFT_TEXT, 9.5, { bold: true })
  const count = `${done} of ${all} ${all === 1 ? 'bar' : 'bars'} approved`
  txt(out, L + w + 8 + textWidth(DRAFT_TEXT, 9.5, true) + 10, y + 10.8, count, 9, { gray: true })
}

function fullHeader(doc: BarlistDoc, approved: boolean, done: number, all: number): Prim[] {
  const j = doc.job
  const out: Prim[] = []
  txt(out, L, 56, 'VISTA STEEL', 22, { bold: true })
  txt(out, L + 1, 70, 'BARLIST', 9.5, { gray: true })
  if (!approved) draftStamp(out, done, all)
  // delivery block, top right (as on the hand barlists)
  const bx = 372
  const pairs: [string, string[]][] = [['Date', [j.date || '-']], ['Deliver to', wrapText(j.ship_to || '-', 10, R - bx - 52, 3)],
    ['For', wrapText(j.customer || '-', 10, R - bx - 52, 2)]]
  if (j.detailer.trim()) pairs.push(['Detailer', [j.detailer]])
  if (j.reference.trim()) pairs.push(['Ref', [j.reference]])
  let y = 46
  for (const [k, lines] of pairs) {
    txt(out, bx, y, k, 8.5, { gray: true })
    lines.forEach((ln, i) => txt(out, bx + 52, y + i * 11.5, ln, 10))
    y += 12.5 + (lines.length - 1) * 11.5
  }
  out.push({ t: 'line', x1: L, y1: 100, x2: R, y2: 100, w: 1.4 })
  // A long job name is cut to its room with "..." instead of printing over
  // the Job # (owner 2026-11-25). Bold runs ~6% wider than wrapText measures.
  const jobNo = j.job_number ? `Job # ${j.job_number}` : ''
  const nameRoom = (R - L - (jobNo ? textWidth(jobNo, 11) + 18 : 0)) / 1.06
  txt(out, L, 119, wrapText(j.job_name || 'Untitled job', 14, nameRoom, 1)[0] ?? '', 14, { bold: true })
  txt(out, R, 119, jobNo, 11, { anchor: 'end' })
  columnHeads(out, FIRST_TOP - 21)
  return out
}

function slimHeader(doc: BarlistDoc): Prim[] {
  const out: Prim[] = []
  txt(out, L, 46, 'VISTA STEEL', 12, { bold: true })
  const head = [doc.job.job_name, doc.job.job_number && `Job # ${doc.job.job_number}`].filter(Boolean).join('   ')
  const room = R - L - 92 - textWidth('continued', 9) - 14
  txt(out, L + 92, 46, textWidth(head, 10) <= room ? head : (wrapText(head, 10, room, 1)[0] ?? ''), 10)
  txt(out, R, 46, 'continued', 9, { anchor: 'end', gray: true })
  out.push({ t: 'line', x1: L, y1: 54, x2: R, y2: 54, w: 1 })
  columnHeads(out, NEXT_TOP - 21)
  return out
}

function row(e: EvaluatedBar, mark: string, y: number, h: number): Prim[] {
  const out: Prim[] = []
  const mid = y + h / 2
  // Quantity and size lead the row, as large as the references print them.
  const qty = `${e.qty ?? '?'}`
  const tall = h >= ROW.bent
  const base = mid + (tall ? 1 : -1)
  txt(out, COL.qty, base, qty, 16, { bold: true })
  txt(out, COL.qty + Math.max(30, textWidth(qty, 16, true) + 8), base, e.size !== null ? `#${e.size}` : '#?', 16, { bold: true })
  // Shape, bend type, mark and (when not Grade 60) the grade, in one readable line.
  const sub = [shapeLabel(e.spec, e.bendType), mark && `mk ${mark}`,
    e.grade !== null && e.grade !== 60 && `Gr ${e.grade}`].filter(Boolean).join('  ')
  txt(out, COL.qty, base + 13, sub, 8.5)
  out.push(...drawBar(e, { x: COL.draw, y: y + 2, w: COL.drawW, h: h - 4 }, 12))
  const lines = wrapText(e.bar.description, 10.5, COL.descW, tall ? 4 : 2)
  const top = mid + 3.5 - ((lines.length - 1) * 12) / 2
  lines.forEach((ln, i) => txt(out, COL.desc, top + i * 12, ln, 10.5))
  // Cut, then weight last. Only a verified weight is printed as a plain number.
  if (e.cut16 !== null && !e.cutPending) txt(out, COL.cut, mid + 3.5, formatShop(e.cut16), 11, { anchor: 'end', bold: e.weightFinal || undefined, gray: !e.weightFinal })
  if (e.cut16 !== null && e.cutPending && e.cutPlain16 !== null) {
    // The shop has not said which rule applies: print both lengths, neither as the answer.
    txt(out, COL.cut, mid - 5, formatShop(e.cut16), 10.5, { anchor: 'end' })
    txt(out, COL.cut, mid + 7, `or ${formatShop(e.cutPlain16)}`, 10.5, { anchor: 'end' })
    txt(out, COL.cut, mid + 18, 'confirm cut', 8, { anchor: 'end', gray: true })
  }
  if (e.weight !== null && e.weightFinal) {
    txt(out, COL.weight, mid + 3.5, `${formatWeight(e.weight)} lb`, 11, { anchor: 'end' })
  } else {
    txt(out, COL.weight, mid + (e.weight !== null ? -2 : 3.5), STATUS_LABEL[e.status].toUpperCase(), 8, { anchor: 'end' })
    if (e.weight !== null) txt(out, COL.weight, mid + 10, `est. ${formatWeight(e.weight)} lb`, 9, { anchor: 'end', gray: true })
  }
  out.push({ t: 'line', x1: L, y1: y + h, x2: R, y2: y + h, w: RULE, gray: true })
  return out
}

const rowHeight = (e: EvaluatedBar) => (e.spec.id === 'ring' || e.spec.standards ? ROW.ring : e.spec.id === 'straight' ? ROW.straight : ROW.bent)

export function layoutDocument(doc: BarlistDoc, opts: { summary?: boolean; unitPages?: boolean; onlyUnit?: string | null } = {}): Layout {
  // onlyUnit prints one fabrication unit by itself: its bars, its totals, its approval state.
  const evals = doc.bars.map((b) => evaluateBar(b)).filter((e) => e.status !== 'draft')
    .filter((e) => opts.onlyUnit == null || (e.bar.unit ?? '').trim() === opts.onlyUnit)
  const marks = suggestMarks(evals)
  const tot = totals(evals, doc.structures)
  const approved = evals.length > 0 && evals.every((e) => e.status === 'approved')
  const known = (id: string | null) => (doc.structures.some((s) => s.id === id) ? id : null)
  const verified = (bars: EvaluatedBar[]) => bars.reduce((a, e) => (e.weight !== null && e.weightFinal ? roundWeight(a + e.weight) : a), 0)
  const byStructure = (bars: EvaluatedBar[]) => [...doc.structures.map((s) => ({ name: s.name, id: s.id as string | null })),
    { name: doc.structures.length ? 'Ungrouped' : '', id: null }]
    .map((g) => ({ ...g, bars: bars.filter((e) => known(e.bar.structureId) === g.id) })).filter((g) => g.bars.length)
  // Units, in the order they first appear. A job with no unit labels prints as one list.
  const unitOf = (e: EvaluatedBar) => (e.bar.unit ?? '').trim()
  const unitNames = [...new Set(evals.map(unitOf))]
  const hasUnits = unitNames.some(Boolean)
  const units = unitNames.map((name) => ({ name, bars: evals.filter((e) => unitOf(e) === name) }))

  const bodies: Prim[][] = [[]]
  const rows: RowBox[] = []
  let y = FIRST_TOP
  const top = () => (bodies.length === 1 ? FIRST_TOP : NEXT_TOP)
  const need = (h: number) => {
    if (y + h > BOTTOM) { bodies.push([]); y = NEXT_TOP }
  }
  const page = () => bodies[bodies.length - 1]
  const groupsHeight = (gs: ReturnType<typeof byStructure>) =>
    gs.reduce((a, g) => a + (g.name ? HEAD_H : 0) + g.bars.reduce((x, e) => x + rowHeight(e), 0) + 6, 0)
  units.forEach((u, ui) => {
    const groups = byStructure(u.bars)
    if (hasUnits) {
      const info = doc.unitInfo?.[u.name] ?? {}
      const about = [info.type, info.dims].map((v) => (v ?? '').trim()).filter(Boolean).join('   ')
      const bandH = about ? UNIT_H + 13 : UNIT_H
      const whole = bandH + groupsHeight(groups)
      // One unit per page when asked. In compact mode units share pages, but a
      // unit that fits on a page is never split across two, and its band and
      // closing rule keep its boundary plain.
      if (opts.unitPages && ui > 0 && y > top()) { bodies.push([]); y = NEXT_TOP }
      else if (!opts.unitPages && y + whole > BOTTOM && whole <= BOTTOM - NEXT_TOP && y > top()) { bodies.push([]); y = NEXT_TOP }
      need(bandH + (groups[0].name ? HEAD_H : 0) + rowHeight(groups[0].bars[0]))
      const state = unitState(u.bars)
      page().push({ t: 'rect', x: L, y: y + 2, w: R - L, h: bandH - 8, shade: 0.12 })
      page().push({ t: 'text', x: L + 8, y: y + 17.5, text: printable(u.name ? `UNIT  ${u.name}` : 'NO UNIT LABEL'), size: 12.5, anchor: 'start', bold: true, white: true })
      if (about) page().push({ t: 'text', x: L + 8, y: y + 30.5, text: printable(about), size: 9.5, anchor: 'start', white: true })
      const stamp = state === 'approved' && info.approvedAt ? `APPROVED ${info.approvedAt.slice(0, 10)}${info.approvedBy ? ` by ${info.approvedBy}` : ''}`
        : UNIT_STATE_LABEL[state === 'ready' ? 'draft' : state].toUpperCase()
      page().push({ t: 'text', x: COL.weight - 4, y: y + 17, size: 9.5, anchor: 'end', white: true,
        text: printable(`${stamp}   ${u.bars.length} bar${u.bars.length === 1 ? '' : 's'}   ${formatWeight(verified(u.bars))} lb verified`) })
      y += bandH
    }
    for (const g of groups) {
      need((g.name ? HEAD_H : 0) + rowHeight(g.bars[0]))     // a heading never sits alone at a page foot
      if (g.name) {
        txt(page(), L, y + 16, g.name, 12, { bold: true })
        txt(page(), COL.weight, y + 16, `${formatWeight(verified(g.bars))} lb`, 9.5, { anchor: 'end', gray: true })
        page().push({ t: 'line', x1: L, y1: y + HEAD_H - 2, x2: R, y2: y + HEAD_H - 2, w: 0.9 })
        y += HEAD_H
      }
      for (const e of g.bars) {
        const h = rowHeight(e)
        need(h)
        page().push(...row(e, e.bar.mark.trim() || marks[e.bar.id] || '', y, h))
        rows.push({ id: e.bar.id, page: bodies.length - 1, y, h })
        y += h
      }
      y += 6
    }
    if (hasUnits && !opts.unitPages) {
      page().push({ t: 'line', x1: L, y1: y, x2: R, y2: y, w: 1.4 })
      y += 12
    }
  })

  // Total: verified weight only; anything else is named, never added in.
  const notes = [tot.estimated > 0 && `${formatWeight(tot.estimated)} lb estimated (needs review) not included`,
    tot.pending > 0 && `${tot.pending} bar${tot.pending === 1 ? '' : 's'} without a weight yet`].filter(Boolean) as string[]
  need(42 + notes.length * 11)
  y += 6
  page().push({ t: 'line', x1: COL.desc, y1: y, x2: R, y2: y, w: 1.4 })
  txt(page(), COL.desc, y + 19, 'Total weight', 12, { bold: true })
  txt(page(), COL.weight, y + 19, `${formatWeight(tot.final)} lb`, 14, { anchor: 'end', bold: true })
  page().push({ t: 'line', x1: COL.desc, y1: y + 27, x2: R, y2: y + 27, w: 0.6 })
  notes.forEach((n, i) => txt(page(), COL.weight, y + 39 + i * 11, n, 8.5, { anchor: 'end', gray: true }))

  if (opts.summary) {
    bodies.push([])
    y = NEXT_TOP - 20
    const block = (title: string, data: Record<string, number>) => {
      txt(page(), L, y + 14, title, 11.5, { bold: true })
      page().push({ t: 'line', x1: L, y1: y + 20, x2: 330, y2: y + 20, w: 0.9 })
      y += 24
      for (const [k, v] of Object.entries(data)) {
        txt(page(), L + 4, y + 11, k, 10)
        txt(page(), 326, y + 11, `${formatWeight(v)} lb`, 10, { anchor: 'end' })
        page().push({ t: 'line', x1: L, y1: y + 16, x2: 330, y2: y + 16, w: RULE, gray: true })
        y += 16
      }
      y += 12
    }
    block('Weight by bar size', tot.bySize)
    block('Weight by structure', tot.byStructure)
    block('Weight by grade', tot.byGrade)
    block('Straight and bent', { Straight: tot.straight, Bent: tot.bent })
    block('Total (verified bars only)', { 'All bars': tot.final })
  }

  const first = fullHeader(doc, approved, evals.filter((e) => e.status === 'approved').length, evals.length)
  const slim = slimHeader(doc)
  const pages = bodies.map((body, i) => {
    const head = i === 0 ? first : (opts.summary && i === bodies.length - 1 ? slim.filter((p) => p.t !== 'rect' && !(p.t === 'text' && p.size === 8 && p.gray)) : slim)
    const foot: Prim[] = []
    txt(foot, L, PAGE.h - 26, [doc.job.job_number, doc.job.job_name].filter(Boolean).join('  '), 9, { gray: true })
    txt(foot, R, PAGE.h - 26, `Page ${i + 1} of ${bodies.length}`, 9, { anchor: 'end', gray: true })
    // every page says DRAFT, not just the first (pages get separated in the shop)
    if (!approved) txt(foot, R - textWidth(`Page ${i + 1} of ${bodies.length}`, 9) - 12, PAGE.h - 26, 'DRAFT', 9, { anchor: 'end', bold: true })
    return [...head, ...body, ...foot]
  })
  return { pages, rows, rowPage: Object.fromEntries(rows.map((r) => [r.id, r.page])), evals, marks, totals: tot, approved }
}
