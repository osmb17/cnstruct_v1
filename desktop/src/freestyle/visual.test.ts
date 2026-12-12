// Visual regression for the barlist sheet. The preview (SVG) and the export
// (PDF) are both painted from the page primitives, so pinning the primitives
// pins both. An intended design change updates the snapshot with `vitest -u`;
// an unintended one fails here.
//
// FREESTYLE_SAMPLES_DIR=<dir> also writes each sample as a PDF, for looking at.
import { mkdirSync, writeFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { layoutDocument, PAGE } from './layout'
import { buildPdf } from './exporters'
import { sampleDoc } from './samples'

const round = (v: unknown): unknown =>
  typeof v === 'number' ? Math.round(v * 100) / 100 : Array.isArray(v) ? v.map(round)
    : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, round(x)])) : v
const out = process.env.FREESTYLE_SAMPLES_DIR

describe.each(['sparse', 'headwall', 'dense', 'question', 'units'] as const)('%s barlist', (kind) => {
  const layout = layoutDocument(sampleDoc(kind), { summary: kind === 'dense', unitPages: kind === 'units' })

  it('draws the same sheet as before', () => {
    expect(round(layout.pages)).toMatchSnapshot()
  })

  it('keeps every mark on the page and every row whole', () => {
    layout.pages.forEach((prims) => {
      for (const p of prims) {
        const ys = p.t === 'line' ? [p.y1, p.y2] : p.t === 'poly' ? p.pts.map((q) => q[1]) : p.t === 'circle' ? [p.cy - p.r, p.cy + p.r]
          : p.t === 'rect' ? [p.y, p.y + p.h] : [p.y]
        const xs = p.t === 'line' ? [p.x1, p.x2] : p.t === 'poly' ? p.pts.map((q) => q[0]) : p.t === 'circle' ? [p.cx - p.r, p.cx + p.r]
          : p.t === 'rect' ? [p.x, p.x + p.w] : [p.x]
        for (const y of ys) { expect(y).toBeGreaterThan(24); expect(y).toBeLessThan(PAGE.h - 18) }
        for (const x of xs) { expect(x).toBeGreaterThanOrEqual(PAGE.margin - 0.5); expect(x).toBeLessThanOrEqual(PAGE.w - PAGE.margin + 0.5) }
      }
    })
    const seen = new Map<number, number>()
    for (const r of layout.rows) {                           // rows stack downwards without overlap, inside the body
      expect(r.y).toBeGreaterThanOrEqual(seen.get(r.page) ?? 0)
      expect(r.y + r.h).toBeLessThanOrEqual(PAGE.h - 46)
      seen.set(r.page, r.y + r.h)
    }
    expect(layout.rows).toHaveLength(layout.evals.length)    // no bar dropped
  })

  it('a bar drawing never runs into its neighbours', () => {
    for (const r of layout.rows) {
      const prims = layout.pages[r.page].filter((p) => p.t === 'poly' || p.t === 'circle')
      for (const p of prims) {
        const ys = p.t === 'poly' ? p.pts.map((q) => q[1]) : p.t === 'circle' ? [p.cy - p.r, p.cy + p.r] : []
        if (ys.length && Math.min(...ys) >= r.y && Math.min(...ys) < r.y + r.h) expect(Math.max(...ys)).toBeLessThanOrEqual(r.y + r.h)
      }
    }
  })

  it('exports the same pages as a PDF', () => {
    const pdf = buildPdf(layout, kind)
    const text = Array.from(pdf, (c) => String.fromCharCode(c)).join('')
    expect(text.match(/\/Type \/Page /g)).toHaveLength(layout.pages.length)
    if (out) { mkdirSync(out, { recursive: true }); writeFileSync(`${out}/freestyle_${kind}.pdf`, pdf) }
  })
})

it('a dense list spans several pages and later pages hold more rows', () => {
  const l = layoutDocument(sampleDoc('dense'))
  expect(l.pages.length).toBeGreaterThanOrEqual(3)
  const perPage = l.pages.map((_, i) => l.rows.filter((r) => r.page === i).length)
  expect(perPage[1]).toBeGreaterThanOrEqual(perPage[0])
})

describe('fabrication units', () => {
  const doc = sampleDoc('units')
  const texts = (prims: ReturnType<typeof layoutDocument>['pages'][number]) => prims.filter((p) => p.t === 'text').map((p) => (p as { text: string }).text)

  it('each unit is its own list on its own page, under its own label', () => {
    const l = layoutDocument(doc, { unitPages: true })
    expect(l.pages).toHaveLength(4)
    ;['UNIT  DI-1', 'UNIT  DI-2', 'UNIT  DI-4A', 'UNIT  Loose bars'].forEach((label, i) => {
      expect(texts(l.pages[i])).toContain(label)
      for (const other of ['UNIT  DI-1', 'UNIT  DI-2', 'UNIT  DI-4A', 'UNIT  Loose bars'].filter((x) => x !== label)) {
        expect(texts(l.pages[i])).not.toContain(other)
      }
    })
    for (const r of l.rows) expect(r.page).toBe(['DI-1', 'DI-2', 'DI-4A', 'Loose bars'].indexOf(doc.bars.find((b) => b.id === r.id)!.unit as string))
  })

  it('without page breaks the units still print as separate labelled bands, in order', () => {
    const l = layoutDocument(doc)
    const order = l.pages.flatMap(texts).filter((t) => t.startsWith('UNIT  '))
    expect(order).toEqual(['UNIT  DI-1', 'UNIT  DI-2', 'UNIT  DI-4A', 'UNIT  Loose bars'])
  })

  it('a job with no unit labels prints exactly as before: no unit band', () => {
    expect(layoutDocument(sampleDoc('sparse')).pages.flatMap(texts).some((t) => t.startsWith('UNIT'))).toBe(false)
  })

  it('the unit travels in the CSV', async () => {
    const { buildCsv } = await import('./exporters')
    const lines = buildCsv(doc, layoutDocument(doc)).trim().split('\r\n')
    expect(lines[0].startsWith('unit,mark,qty')).toBe(true)
    expect(lines[1].startsWith('DI-1,')).toBe(true)
    expect(lines[lines.length - 1].startsWith('Loose bars,')).toBe(true)
  })

  it('a unit header carries the source label and only the type and dimensions that were entered', () => {
    const l = layoutDocument(doc, { unitPages: true })
    expect(texts(l.pages[0])).toEqual(expect.arrayContaining(['UNIT  DI-1', "Drop inlet top, Type A   5'-6\" x 3'-9\" opening"]))
    const p3 = texts(l.pages[2])
    expect(p3).toContain('UNIT  DI-4A')
    expect(p3.some((t) => /Drop inlet|opening/.test(t))).toBe(false)          // nothing invented for a unit with no details
  })

  it('compact mode shares pages but never splits a unit that fits on one, and closes each unit with a rule', () => {
    const compact = layoutDocument(doc)
    const pages = layoutDocument(doc, { unitPages: true })
    expect(compact.pages.length).toBeLessThan(pages.pages.length)
    const pageOf = (label: string) => new Set(compact.rows.filter((r) => doc.bars.find((b) => b.id === r.id)!.unit === label).map((r) => r.page))
    for (const label of ['DI-1', 'DI-2', 'DI-4A', 'Loose bars']) expect(pageOf(label).size).toBe(1)
    // a heavy rule under every unit, and every unit keeps its own band
    const closers = compact.pages.flat().filter((p) => p.t === 'line' && p.w === 1.4 && p.x1 === 42 && p.x2 === 570).length
    expect(closers).toBeGreaterThanOrEqual(4)
    expect(compact.pages.flatMap(texts).filter((t) => t.startsWith('UNIT  '))).toHaveLength(4)
    if (out) { mkdirSync(out, { recursive: true }); writeFileSync(`${out}/freestyle_units_compact.pdf`, buildPdf(compact, 'units compact')) }
  })

  it("each unit's state comes from its own bars: approving one unit does not approve another", async () => {
    const { unitState, evaluateBar } = await import('./barModel')
    const d = sampleDoc('units')
    const loose = (b: (typeof d.bars)[number]) => b.unit === 'Loose bars'
    d.bars = d.bars.map((b) => (loose(b) ? { ...b, approved: true } : b))
    d.unitInfo = { ...d.unitInfo, 'Loose bars': { approvedBy: 'tester', approvedAt: '2026-11-19T10:00:00Z' } }
    const state = (label: string) => unitState(d.bars.filter((b) => b.unit === label).map((b) => evaluateBar(b)))
    expect(state('Loose bars')).toBe('approved')
    expect(state('DI-1')).toBe('needs_review')                               // its bent bars are still unconfirmed
    const l = layoutDocument(d, { unitPages: true })
    expect(texts(l.pages[3]).some((t) => t.startsWith('APPROVED 2026-11-19 by tester'))).toBe(true)
    expect(texts(l.pages[0]).some((t) => t.startsWith('NEEDS REVIEW   4 bars'))).toBe(true)
    expect(l.approved).toBe(false)                                           // the job is not approved because one unit is
    // editing the approved unit's bar withdraws only that unit's approval
    d.bars = d.bars.map((b) => (loose(b) ? { ...b, approved: false } : b))
    expect(state('Loose bars')).toBe('ready')
  })

  it("a unit's approved fabrication sheet is recovered unchanged from its snapshot after another unit changes", () => {
    // DI-1 holds only straight bars here, so it can be approved; this is the job as saved at that moment.
    const snapshot = sampleDoc('units')
    snapshot.bars = snapshot.bars.filter((b) => b.unit !== 'DI-1' || b.operation === 'shear')
      .map((b) => (b.unit === 'DI-1' ? { ...b, approved: true, approvedBy: 'tester', approvedAt: '2026-11-19T10:00:00Z' } : b))
    snapshot.unitInfo = { ...snapshot.unitInfo, 'DI-1': { ...snapshot.unitInfo?.['DI-1'], approvedBy: 'tester', approvedAt: '2026-11-19T10:00:00Z' } }
    const frozen = JSON.parse(JSON.stringify(snapshot)) as typeof snapshot        // what the server keeps
    const approvedSheet = layoutDocument(frozen, { onlyUnit: 'DI-1' })
    expect(approvedSheet.approved).toBe(true)
    expect(texts(approvedSheet.pages[0]).some((t) => t.startsWith('APPROVED 2026-11-19 by tester'))).toBe(true)
    expect(approvedSheet.pages.flatMap(texts).some((s) => /DRAFT|Not approved/.test(s))).toBe(false)
    expect(approvedSheet.pages.flatMap(texts).some((t) => /DI-2|DI-4A|Loose bars/.test(t))).toBe(false)   // one unit, nothing else
    const pdfBefore = buildPdf(approvedSheet, 'DI-1')

    // the working copy moves on: another unit is edited, a third is deleted, a bar is added elsewhere
    const working = JSON.parse(JSON.stringify(snapshot)) as typeof snapshot
    working.bars = working.bars.filter((b) => b.unit !== 'DI-4A').map((b) => (b.unit === 'DI-2' ? { ...b, qty: '99', dims: { ...b.dims, L: '9-9' } } : b))
    expect(layoutDocument(working, { onlyUnit: 'DI-1' }).pages).toEqual(approvedSheet.pages)      // untouched unit prints the same
    // even if DI-1 itself is later edited and loses its approval, the snapshot still gives the approved sheet
    working.bars = working.bars.map((b) => (b.unit === 'DI-1' ? { ...b, qty: '1', approved: false } : b))
    expect(layoutDocument(working, { onlyUnit: 'DI-1' }).approved).toBe(false)
    expect(Array.from(buildPdf(layoutDocument(frozen, { onlyUnit: 'DI-1' }), 'DI-1'))).toEqual(Array.from(pdfBefore))
  })
})

