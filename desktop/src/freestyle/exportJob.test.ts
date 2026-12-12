// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type Bar, type BarlistDoc, blankBar, emptyDoc } from './barModel'
import { layoutDocument } from './layout'
import { buildCsv, buildPdf } from './exporters'
import type { Job } from './freestyleApi'

const api = vi.hoisted(() => ({ getJob: vi.fn(), addRevision: vi.fn() }))
vi.mock('./freestyleApi', async (importOriginal) => ({ ...(await importOriginal<typeof import('./freestyleApi')>()), ...api }))
const saved = vi.hoisted(() => ({ files: [] as { name: string; data: Uint8Array | string; type: string }[] }))
vi.mock('./exporters', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./exporters')>()),
  download: (name: string, data: Uint8Array | string, type: string) => { saved.files.push({ name, data, type }) },
}))
import { PRINT_DEFAULTS, exportSavedJob, fileName } from './exportJob'

const bar = (p: Partial<Bar>): Bar => ({ ...blankBar(), ...p })
function sample(bars = true): BarlistDoc {
  const d = emptyDoc('2026-11-18')
  d.job = { ...d.job, customer: 'Synthetic Builders', job_name: 'Test Yard Wall', job_number: 'T-100', ship_to: '1 Example Way' }
  d.bars = bars ? [bar({ code: '3-60', qty: '10', dims: { L: '5-0' }, unit: 'A' }), bar({ code: '4-60', qty: '4', dims: { L: '6-0' }, unit: 'B' })] : [blankBar()]
  return d
}
const job = (doc: BarlistDoc): Job => ({
  id: 'fs_1', title: doc.job.job_name, customer: doc.job.customer, job_number: doc.job.job_number, status: 'draft',
  version: 7, updated_at: '', updated_by: '', created_at: '', revisions: [], doc,
})

beforeEach(() => { saved.files.length = 0 })
afterEach(() => vi.clearAllMocks())

describe('exporting a saved barlist without opening it', () => {
  it('the PDF is the builder\'s own file (same layout options, same name) and the export is recorded', async () => {
    const doc = sample()
    api.getJob.mockResolvedValue(job(doc))
    api.addRevision.mockResolvedValue(job(doc))
    expect(await exportSavedJob('fs_1', 'pdf')).toEqual({ ok: true })
    const layout = layoutDocument(doc, { summary: false, unitPages: true, onlyUnit: null })     // the builder's opening state
    expect(PRINT_DEFAULTS).toEqual({ summary: false, unitPages: true, onlyUnit: null })
    expect(saved.files).toHaveLength(1)
    expect(saved.files[0].name).toBe('T-100 Test Yard Wall.pdf')
    expect(saved.files[0].type).toBe('application/pdf')
    expect(saved.files[0].data).toEqual(buildPdf(layout, fileName(doc)))
    expect(api.addRevision).toHaveBeenCalledWith('fs_1', 'exported', 7)
  })

  it('CSV is the builder\'s CSV and records no revision', async () => {
    const doc = sample()
    api.getJob.mockResolvedValue(job(doc))
    expect(await exportSavedJob('fs_1', 'csv')).toEqual({ ok: true })
    expect(saved.files[0].name).toBe('T-100 Test Yard Wall.csv')
    expect(saved.files[0].data).toBe(buildCsv(doc, layoutDocument(doc, PRINT_DEFAULTS)))
    expect(api.addRevision).not.toHaveBeenCalled()
  })

  it('a barlist with no bars exports nothing and says why', async () => {
    api.getJob.mockResolvedValue(job(sample(false)))
    expect(await exportSavedJob('fs_1', 'pdf')).toEqual({ ok: false, note: 'has no bars to export' })
    expect(saved.files).toEqual([])
    expect(api.addRevision).not.toHaveBeenCalled()
  })

  it('the file still goes out when the export record cannot be kept, with a note', async () => {
    api.getJob.mockResolvedValue(job(sample()))
    api.addRevision.mockRejectedValue(new Error('This job was changed elsewhere. Reload it before saving.'))
    const r = await exportSavedJob('fs_1', 'pdf')
    expect(r.ok).toBe(true)
    expect(r.note).toMatch(/was exported, but the export was not recorded/)
    expect(saved.files).toHaveLength(1)
  })
})
