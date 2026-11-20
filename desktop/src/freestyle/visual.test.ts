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
})
