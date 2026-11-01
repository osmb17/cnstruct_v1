// Human review of autonomous barlist rows (Track B7).
//
// Confirm and Correct are different signals and stay different all the way
// down: a confirmation records that a person looked and accepted, and is never
// stored as a correction whose old value equals its new one.
//
// Field ownership is the other rule this module encodes. Only what the DRAWING
// says is human-editable; anything the deterministic calculator derives from
// those inputs stays owned by the engine, so a reviewer can never hand-edit a
// cut length into disagreeing with the bar it was computed from.

export type ReviewStatus = 'unreviewed' | 'confirmed' | 'corrected' | 'revised'

/**
 * A. Source interpretation — what the drawing says. Human-editable.
 * The label is what the reviewer sees; the key is the barlist column.
 */
export const REVIEWABLE_FIELDS: { key: string; label: string }[] = [
  { key: 'BarMark', label: 'Mark' },
  { key: 'BarSize', label: 'Size' },
  { key: 'Quantity', label: 'Qty' },
  { key: 'Spacing', label: 'Spacing' },
  { key: 'Location', label: 'Location' },
  { key: 'Description', label: 'Description' },
]

/**
 * B. Derived by src/rebar_calculator.py from the fields above. Shown for
 * context, never editable here. The backend rejects them too — this list only
 * keeps the UI from offering something that would be refused.
 */
export const DERIVED_FIELDS: { key: string; label: string }[] = [
  { key: 'BarShape', label: 'Shape' },
  { key: 'BendChartType', label: 'Type' },
  { key: 'DimA', label: 'A' },
  { key: 'DimB', label: 'B' },
  { key: 'DimC', label: 'C' },
  { key: 'DimG', label: 'G' },
  { key: 'CutLengthFinal', label: 'Cut length' },
]

/**
 * C. A customer revision ("Carlos wants the verticals at 48in") changes what the
 * job builds, not how the drawing was read, so it may also set the bar length.
 * The backend keeps the drawing value, recomputes a straight bar's cut length,
 * blanks a bent bar's and sends it to engineering review, and never lets a
 * revision teach the extractor. Cut lengths are still never typed in by hand.
 */
export const REVISABLE_FIELDS: { key: string; label: string }[] = [
  ...REVIEWABLE_FIELDS.slice(0, 3),
  { key: 'Length', label: 'Length' },
  ...REVIEWABLE_FIELDS.slice(3),
]

export function isEditableField(key: string): boolean {
  return REVIEWABLE_FIELDS.some((f) => f.key === key)
}

export function isRevisableField(key: string): boolean {
  return REVISABLE_FIELDS.some((f) => f.key === key)
}

export function isDerivedField(key: string): boolean {
  return DERIVED_FIELDS.some((f) => f.key === key)
}

/** Pandas writes empty cells as "nan"; treat those as blank. */
export function cellText(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

export function reviewStatusOf(row: Record<string, unknown>): ReviewStatus {
  const s = String(row?._review_status ?? '').trim()
  return s === 'confirmed' || s === 'corrected' || s === 'revised' ? s : 'unreviewed'
}

/**
 * Only the fields the reviewer actually changed, compared against what they
 * were shown. An unchanged field is not a correction, and submitting one would
 * pollute the bank with a no-op event.
 */
export function changedFields(
  original: Record<string, unknown>,
  draft: Record<string, string>,
  allowed: (key: string) => boolean = isEditableField,
): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(draft)) {
    if (!allowed(key)) continue
    if (value !== cellText(original[key])) out[key] = value
  }
  return out
}

export interface ReviewProgress {
  total: number
  reviewed: number
  confirmed: number
  corrected: number
  revised: number
  unreviewed: number
}

/** Progress over the rows in hand. AI rows never count as reviewed. */
export function reviewProgress(rows: Record<string, unknown>[]): ReviewProgress {
  let confirmed = 0
  let corrected = 0
  let revised = 0
  for (const r of rows ?? []) {
    const s = reviewStatusOf(r)
    if (s === 'confirmed') confirmed += 1
    else if (s === 'corrected') corrected += 1
    else if (s === 'revised') revised += 1
  }
  const total = (rows ?? []).length
  const reviewed = confirmed + corrected + revised
  return { total, reviewed, confirmed, corrected, revised, unreviewed: total - reviewed }
}

export type ReviewFilter = 'all' | 'unreviewed' | 'confirmed' | 'corrected' | 'revised'

export function matchesReviewFilter(
  row: Record<string, unknown>, filter: ReviewFilter,
): boolean {
  return filter === 'all' || reviewStatusOf(row) === filter
}

/**
 * The next row still needing review, searching forward from `afterIdx` and
 * wrapping once. Returns null when everything is reviewed — the caller should
 * say so rather than silently doing nothing.
 */
export function nextUnreviewed(
  rows: Record<string, unknown>[],
  afterIdx: number | null,
): Record<string, unknown> | null {
  const list = rows ?? []
  if (!list.length) return null
  const start = afterIdx == null
    ? 0
    : list.findIndex((r) => Number(r._row_idx) === afterIdx) + 1
  for (let i = 0; i < list.length; i += 1) {
    const row = list[(start + i) % list.length]
    if (reviewStatusOf(row) === 'unreviewed') return row
  }
  return null
}

/** Step to the neighbouring row in the list the reviewer is looking at. */
export function stepRow(
  rows: Record<string, unknown>[], currentIdx: number | null, delta: 1 | -1,
): Record<string, unknown> | null {
  const list = rows ?? []
  if (!list.length) return null
  const at = list.findIndex((r) => Number(r._row_idx) === currentIdx)
  if (at < 0) return list[0]
  const next = at + delta
  return next >= 0 && next < list.length ? list[next] : null
}

/**
 * What a saved revision did, in the estimator's words. The cut-length outcome
 * is the part that matters on the shop floor: a straight bar now cuts at the
 * revised length; a bent bar has NO cut length until engineering re-details it.
 */
export function revisionNotice(
  changed: Record<string, { old_value: string; new_value: string }>,
  recalculated: Record<string, string>,
): string {
  const parts = Object.entries(changed ?? {}).map(
    ([f, v]) => `${f} ${v.old_value || '—'} → ${v.new_value}`)
  let msg = `Revised ${parts.join(', ')} (drawing value kept on the export).`
  if ('CutLengthFinal' in (recalculated ?? {})) {
    const cut = recalculated.CutLengthFinal
    msg += cut
      ? ` Cut length is now ${cut}.`
      : ' Bent bar: cut length withheld until engineering details the revised bar.'
  }
  return msg
}
