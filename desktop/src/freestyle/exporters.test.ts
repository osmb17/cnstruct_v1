import { describe, expect, it } from 'vitest'
import { type Bar, type BarlistDoc, blankBar, emptyDoc, evaluateBar, standardsShapeId } from './barModel'
import { PAGE, layoutDocument } from './layout'
import { buildCsv, buildPdf } from './exporters'
import { type Prim, drawBar } from './barDrawing'

const bar = (p: Partial<Bar>): Bar => ({ ...blankBar(), ...p })
function sample(n = 0): BarlistDoc {
  const d = emptyDoc('2026-11-18')
  d.job = { ...d.job, customer: 'Synthetic Builders', job_name: 'Test Yard Wall', job_number: 'T-100', ship_to: '1 Example Way, Testville CA' }
  d.structures = [{ id: 's1', name: 'Footings' }, { id: 's2', name: 'Walls' }]
  d.bars = [
    bar({ code: '3-60', qty: '10', dims: { L: '5-0' }, structureId: 's1', description: 'Verts' }),
    bar({ code: '4-60', qty: '2', operation: 'bend', shape: 'U', dims: { A: '1-0', B: '2-5', G: '1-0' }, structureId: 's2', description: 'Rack brace (every 4ft)' }),
    bar({ code: '5-60', qty: '8', operation: 'bend', shape: 'ring', dims: { OD: '2-6', LAP: '3-0' }, manualCut: '10-10', description: '=SUM(A1)' }),
    bar({ code: '4-60', qty: '', dims: { L: '6-0' } }),
    blankBar(),
    ...Array.from({ length: n }, (_, i) => bar({ code: '4-60', qty: String(i + 1), dims: { L: '6-0' }, structureId: 's2' })),
  ]
  return d
}
const texts = (prims: Prim[]) => prims.filter((p): p is Extract<Prim, { t: 'text' }> => p.t === 'text').map((p) => p.text)
const latin1 = (b: Uint8Array) => Array.from(b, (c) => String.fromCharCode(c)).join('')

describe('page layout', () => {
  it('prints job header, structure headings, quantity + size, dimensions, description and weight', () => {
    const l = layoutDocument(sample())
    const t = texts(l.pages[0])
    for (const s of ['VISTA STEEL', 'Synthetic Builders', 'Test Yard Wall', 'Job # T-100', 'Footings', 'Walls', '10', '#3', '5-0', 'Verts',
      '2', '#4', '1-0', '2-5', '18.80 lb', 'est. 5.68 lb', '4-3', 'or 4-5', 'confirm cut', 'Total weight', 'Page 1 of 1', 'QTY   SIZE', 'WEIGHT']) expect(t).toContain(s)
    expect(t).toContain('Ungrouped')                     // bars with no structure get their own heading
  })
  it('leaves untouched draft bars off the sheet and never prints an unverified weight as final', () => {
    const l = layoutDocument(sample())
    expect(l.evals).toHaveLength(4)
    const t = texts(l.pages[0])
    expect(t).toContain('NEEDS REVIEW')
    expect(t).toContain('INCOMPLETE')
    expect(t.some((s) => s.startsWith('est. '))).toBe(true)
    expect(t).toContain('DRAFT')
    expect(t).toContain('Not approved for fabrication')
    expect(t.some((s) => /^\d+ of \d+ bars? approved$/.test(s))).toBe(true)
    expect(t.some((s) => /estimated \(needs review\) not included/.test(s))).toBe(true)
  })
  it('a missing dimension is drawn dashed and labelled "?"', () => {
    const d = sample(); d.bars = [bar({ code: '4-60', qty: '2', operation: 'bend', shape: 'U', dims: { A: '1-0', B: '2-5' } })]
    const prims = layoutDocument(d).pages[0]
    expect(texts(prims)).toContain('?')
    expect(prims.some((p) => p.t === 'poly' && p.dash)).toBe(true)
  })
  it('paginates without splitting a row, repeating the header and numbering pages', () => {
    const l = layoutDocument(sample(30))
    expect(l.pages.length).toBeGreaterThan(2)
    l.pages.forEach((prims, i) => {
      const t = texts(prims)
      expect(t).toContain('VISTA STEEL')
      expect(t).toContain(`Page ${i + 1} of ${l.pages.length}`)
    })
    // every page but possibly the last (totals only) carries rows
    expect(new Set(Object.values(l.rowPage)).size).toBeGreaterThanOrEqual(l.pages.length - 1)
  })
  it('adds the weight summary page on request', () => {
    const l = layoutDocument(sample(), { summary: true })
    expect(texts(l.pages[l.pages.length - 1])).toEqual(expect.arrayContaining(['Weight by bar size', 'Weight by structure', '#3']))
  })
  it('an unconfirmed bent bar keeps the sheet a draft and stays out of the total, even if flagged approved', () => {
    const d = sample(); d.bars = d.bars.slice(0, 2).map((b) => ({ ...b, approved: true }))
    const l = layoutDocument(d)
    expect(l.approved).toBe(false)
    const t = texts(l.pages[0])
    expect(t).toContain('DRAFT')
    expect(t).toContain('Not approved for fabrication')
    expect(t).toContain('NEEDS REVIEW')
    expect(l.totals.final).toBe(18.8)                        // the straight bar only
    expect(l.totals.estimated).toBe(5.68)
  })
  it('is approved only when every listed bar is approved', () => {
    const d = sample(); d.bars = d.bars.slice(0, 1).map((b) => ({ ...b, approved: true }))
    const l = layoutDocument(d)
    expect(l.approved).toBe(true)
    expect(l.pages.flatMap(texts).some((s) => /DRAFT|Not approved/.test(s))).toBe(false)
  })
})

describe('PDF', () => {
  it('is a vector PDF holding exactly the text the preview shows, page for page', () => {
    const l = layoutDocument(sample(30))
    const pdf = latin1(buildPdf(l, 'T-100 Test Yard Wall'))
    expect(pdf.startsWith('%PDF-1.4')).toBe(true)
    expect(pdf.trimEnd().endsWith('%%EOF')).toBe(true)
    expect(pdf.match(/\/Type \/Page /g)).toHaveLength(l.pages.length)
    expect(pdf).not.toMatch(/\/Subtype \/Image/)              // no screenshots
    const streams = [...pdf.matchAll(/>>\nstream\n([\s\S]*?)\nendstream/g)].map((m) => m[1])
    l.pages.forEach((prims, i) => {
      for (const t of texts(prims)) expect(streams[i]).toContain(`(${t.replace(/([\\()])/g, '\\$1')}) Tj`)
      expect(streams[i].match(/ l S/g)?.length).toBe(prims.filter((p) => p.t === 'line' || p.t === 'poly').length)
      expect(streams[i].match(/ re f/g)?.length).toBe(prims.filter((p) => p.t === 'rect').length)
    })
    // the cross-reference table points at real objects
    const xref = Number(/startxref\n(\d+)/.exec(pdf)![1])
    expect(pdf.slice(xref, xref + 4)).toBe('xref')
    const first = Number(/\n(\d{10}) 00000 n /.exec(pdf.slice(xref))![1])
    expect(pdf.slice(first, first + 7)).toBe('1 0 obj')
  })
  it('centres and right-aligns text from font metrics', () => {
    const pdf = latin1(buildPdf(layoutDocument(sample()), 't'))
    const m = /([\d.]+) ([\d.]+) Td \(18\.80 lb\) Tj/.exec(pdf)!
    expect(Number(m[1])).toBeGreaterThan(500)                  // ends at the right margin
    expect(Number(m[1])).toBeLessThan(PAGE.w - PAGE.margin)
  })
})

describe('CSV', () => {
  it('carries structured values and calculation status, and defuses formulas', () => {
    const d = sample()
    const rows = buildCsv(d, layoutDocument(d)).trim().split('\r\n').map((r) => r.split(','))
    expect(rows).toHaveLength(5)
    const col = (name: string) => rows[0].indexOf(name)
    expect(rows[1][col('bar_code')]).toBe('3-60')
    expect(rows[1][col('cut_length_in')]).toBe('60')
    expect(rows[1][col('weight_lb')]).toBe('18.8')
    expect(rows[1][col('status')]).toBe('Validated')
    expect(rows[2][col('bend_deduction_in')]).toBe('2')
    // 1'-0" legs: type 17, so each leg sits under the chart's letter (B, C, D; no A or G).
    expect(rows[2][col('bend_type')]).toBe('17')
    expect(['A', 'B', 'C', 'D', 'G'].map((k) => rows[2][col(`dim_${k}_in`)])).toEqual(['', '12', '29', '12', ''])
    expect(rows[2][col('cut_length_in')]).toBe('51')
    expect(rows[2][col('cut_plain_sum_in')]).toBe('53')
    expect(rows[2][col('cut_rule')]).toBe('NOT CONFIRMED: deduction or plain sum')
    expect(rows[2][col('status')]).toBe('Needs review')
    expect(rows[1][col('cut_rule')]).toBe('confirmed')
    expect(rows[1][col('bar_code_convention')]).toBe('confirmed')                       // 3-60
    expect(rows[2][col('bar_code_convention')]).toMatch(/catalog pending/)              // 4-60
    expect(rows[0][0]).toBe('unit')
    expect(rows[3][col('cut_source')]).toBe('manual')
    expect(rows[3][col('weight_is_final')]).toBe('no (estimate)')
    expect(rows[3][col('description')]).toBe("'=SUM(A1)")
    expect(rows[4][col('status')]).toBe('Incomplete')
  })
})

describe('Standards bend types on the sheet and in the CSV', () => {
  const t13 = bar({ code: '4-60', qty: '6', operation: 'bend', shape: standardsShapeId('13'), dims: { B: '4-1 1/2', C: '1-3', K: '0-9' }, manualCut: '6-2' })
  const spi = bar({ code: '4-60', qty: '1', operation: 'bend', shape: standardsShapeId('SPI'), dims: { A: '9-1', B: '1-6', C: '0-3', D: '2', E: '2', J: '38' }, manualCut: '55-0' })

  it('draws a Standards type as its chart symbol, with only the values entered', () => {
    const p = drawBar(evaluateBar(t13), { x: 0, y: 0, w: 200, h: 80 }, 12)
    expect(p.some((x) => x.t === 'poly')).toBe(true)                       // the bar is drawn, not written out
    expect(texts(p).sort()).toEqual(['0-9', '1-3', '4-1 1/2'])               // B, C, K; letters left blank print nothing
    const hints = texts(drawBar(evaluateBar(t13), { x: 0, y: 0, w: 200, h: 80 }, 12, { hints: true }))
    expect(hints).toEqual(expect.arrayContaining(['D', 'O', 'R']))           // the editor shows what is still to enter
    expect(texts(drawBar(evaluateBar(spi), { x: 0, y: 0, w: 200, h: 80 }, 12))).toContain('40 turns'.replace('40', '38'))
  })

  it('prints the bend on the sheet as the chart names it', () => {
    const d = sample()
    d.bars = [t13, spi]
    const all = texts(layoutDocument(d).pages.flat())
    expect(all.some((t) => t.startsWith('Type 13'))).toBe(true)
    expect(all.some((t) => t.startsWith('SPI'))).toBe(true)
  })

  it('keeps every lettered leg in the CSV, and spiral turns as counts', () => {
    const d = sample()
    d.bars = [t13, spi]
    const rows = buildCsv(d, layoutDocument(d)).trim().split('\r\n').map((r) => r.split(','))
    const col = (name: string) => rows[0].indexOf(name)
    expect(rows[1][col('bend_type')]).toBe('13')
    expect([rows[1][col('dim_B_in')], rows[1][col('dim_C_in')], rows[1][col('dim_K_in')]]).toEqual(['49.5', '15', '9'])
    expect(rows[1][col('cut_source')]).toBe('manual')
    expect(rows[1][col('status')]).toBe('Needs review')
    expect(rows[2][col('turns')]).toBe('D=2 E=2 J=38')
    expect(rows[2][col('dim_D_in')]).toBe('')                            // a turn count is never written as inches
  })
})

