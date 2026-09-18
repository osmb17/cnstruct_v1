import type { CutTag } from '../api'
import type { Bar } from '../types'

// Classic → Cut Plan handoff. Classic is only another way to fill in the tags
// a shop worker would otherwise type: the rows land in CutPlanner's existing
// tag table, the worker inspects and edits them, and the existing Build cut
// plan action sends them down the one optimiser path. Nothing here talks to
// the API and nothing is persisted; the payload lives in App state until
// CutPlanner has taken it, exactly once.

export interface CutImport {
  tags: CutTag[]
  template: string
  project: string
  jobNo: string
  // True when the rows had been changed in Review & correct: the worker is
  // getting what the detailer was looking at, not the engine's originals.
  edited: boolean
  // Distinguishes two sends of the same structure, so a second Send after
  // the first was consumed is seen as new.
  nonce: number
}

// The four fields the existing CutTag schema carries, straight off the row.
// Skips what the server's own cut-plan path skips (api/main._cut_plan_for):
// zero-quantity and zero-length rows are not cuts.
export function barsToCutTags(bars: Bar[]): CutTag[] {
  return bars
    .filter((b) => b.qty > 0 && b.length_in > 0)
    .map((b) => ({ mark: b.mark, size: b.size, length: b.length, qty: b.qty }))
}

export function makeCutImport(
  bars: Bar[],
  ctx: { template: string; project: string; jobNo: string; edited: boolean },
): CutImport {
  return { tags: barsToCutTags(bars), ...ctx, nonce: Date.now() }
}

/** "12 tags imported from G2 Inlet · Job 7788" */
export function describeCutImport(imp: CutImport): string {
  const n = imp.tags.length
  const bits = [`${n} tag${n === 1 ? '' : 's'} imported from ${imp.template}`]
  if (imp.jobNo) bits.push(`Job ${imp.jobNo}`)
  else if (imp.project) bits.push(imp.project)
  if (imp.edited) bits.push('includes review corrections')
  return bits.join(' · ')
}
