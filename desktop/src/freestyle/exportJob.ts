// Bar Entry exports, shared by the builder and the History page so a barlist
// exported from either place is the same file. Every number still comes from
// barModel.ts through layout.ts.
import type { BarlistDoc } from './barModel'
import { withJobFields } from './barModel'
import { type Layout, layoutDocument } from './layout'
import { buildCsv, buildPdf, download } from './exporters'
import { addRevision, getJob } from './freestyleApi'

/** The builder's print options as it opens: unit pages on, no summary page. */
export const PRINT_DEFAULTS = { summary: false, unitPages: true, onlyUnit: null } as const

export const fileName = (doc: BarlistDoc) =>
  ([doc.job.job_number, doc.job.job_name].filter(Boolean).join(' ').replace(/[^A-Za-z0-9 ._-]+/g, '').trim() || 'barlist')

export function downloadPdf(doc: BarlistDoc, layout: Layout): void {
  download(`${fileName(doc)}.pdf`, buildPdf(layout, fileName(doc)), 'application/pdf')
}
export function downloadCsv(doc: BarlistDoc, layout: Layout): void {
  download(`${fileName(doc)}.csv`, buildCsv(doc, layout), 'text/csv')
}

/** Export a saved barlist without opening it. A PDF export is recorded as an
 *  'exported' revision, as the builder does. Returns why nothing was exported,
 *  or a warning when the file went out but the record could not be kept. */
export async function exportSavedJob(id: string, format: 'pdf' | 'csv'): Promise<{ ok: boolean; note?: string }> {
  const job = await getJob(id)
  const doc = withJobFields(job.doc)
  const layout = layoutDocument(doc, PRINT_DEFAULTS)
  if (!layout.evals.length) return { ok: false, note: 'has no bars to export' }
  if (format === 'csv') { downloadCsv(doc, layout); return { ok: true } }
  downloadPdf(doc, layout)
  try { await addRevision(id, 'exported', job.version) } catch (e) {
    return { ok: true, note: `was exported, but the export was not recorded (${e instanceof Error ? e.message : String(e)})` }
  }
  return { ok: true }
}
