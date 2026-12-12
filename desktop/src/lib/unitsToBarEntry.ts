// A job's manual-bar section (unit list) handed to Bar Entry as a new job.
//
// The unit list records bars as the documents state them; Bar Entry is where a
// person reviews, completes and approves them. So this only translates, and
// leaves every unknown visible instead of filling it in:
//   - grade not stated  -> the bar code is the size alone ("4"), which Bar
//     Entry shows as incomplete until a grade is typed (never a default 60);
//   - shape not stated  -> entered straight (Bar Entry has no "unknown"
//     shape) and the description says the shape was not stated;
//   - lengths are whole sixteenths of an inch in Bar Entry; a length that is
//     not on a sixteenth, a size Bar Entry is not set up for, or a bent shape
//     is not sent: it is reported back so it can be entered by hand.
// Every bar is marked as proposed by the unit list and none is approved.

import {
  BAR_WEIGHT_LB_FT, SIXTEENTHS_PER_INCH, emptyDoc, formatShop, newId,
  type Bar, type BarlistDoc,
} from '../freestyle/barModel'
import type { RosterSection } from '../api'

export const PROPOSED_BY = 'Units list'

export interface HandoffJob {
  project: string; jobNumber: string; customer: string; shipTo: string; detailer: string
}

export interface Handoff {
  doc: BarlistDoc
  /** Bars not sent, each with the reason, by their position in the section (1-based). */
  refused: string[]
}

const STRAIGHT = /^(str|straight)$/i

/** The grade number when the documents state one ("60", "Gr 60", "Grade 60"). */
function gradeNumber(text: string | null): number | null {
  const m = /^\D*(\d{2,3})\D*$/.exec((text ?? '').trim())
  return m ? Number(m[1]) : null
}

export function sectionToBarEntry(section: RosterSection, job: HandoffJob, today: string): Handoff {
  const doc = emptyDoc(today)
  const structure = { id: newId('st'), name: section.label }
  doc.structures = [structure]
  doc.job = {
    ...doc.job,
    customer: job.customer, job_name: job.project, job_number: job.jobNumber, ship_to: job.shipTo,
    reference: `Unit list section: ${section.label}`, detailer: job.detailer,
    notes: 'Proposed from the unit list. Nothing here is approved until it is reviewed in Bar Entry.',
  }
  const refused: string[] = []
  section.bars.forEach((b, k) => {
    const n = k + 1
    const size = Number(b.size.replace('#', ''))
    if (!(size in BAR_WEIGHT_LB_FT)) { refused.push(`Bar ${n}: ${b.size} is not set up in Bar Entry`); return }
    if (b.shape && !STRAIGHT.test(b.shape)) {
      refused.push(`Bar ${n}: shape "${b.shape}" is not sent; enter it in Bar Entry by hand`); return
    }
    const len16 = b.length_in * SIXTEENTHS_PER_INCH
    if (!Number.isInteger(len16)) { refused.push(`Bar ${n}: the length is not on a 1/16 inch`); return }
    const grade = gradeNumber(b.grade)
    const notes = [
      b.as_written && `As written: ${b.as_written}`,
      grade === null && 'Grade not stated in the documents',
      !b.shape && 'Shape not stated in the documents',
    ].filter(Boolean).join('. ')
    const bar: Bar = {
      id: newId('bar'), code: grade === null ? String(size) : `${size}-${grade}`, operation: 'shear',
      qty: String(b.qty), shape: 'straight', dims: { L: formatShop(len16) }, manualCut: '',
      structureId: structure.id, unit: section.unit, description: notes, mark: b.mark,
      approved: false, proposedBy: PROPOSED_BY,
    }
    doc.bars.push(bar)
  })
  return { doc, refused }
}
