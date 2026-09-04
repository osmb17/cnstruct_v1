// Plan-set sheet navigation.
//
// A real bid set is 78-200+ sheets. The identity of a sheet is whatever the
// document actually tells us, in this order:
//
//   1. SheetNumber + structures found on it   ("S-101 · Foundation")
//   2. SheetNumber                            ("S-101")
//   3. Page number                            ("Page 47")
//
// Nothing here invents a sheet number or a title. Before Generate Barlist the
// pipeline knows only how many pages were rendered, so every sheet is "Page N"
// and navigation still works — rendering and AI understanding are separate
// concerns, and a freshly uploaded set must be browsable immediately.

/** One page's identity as read from the PDF text layer at render time. */
export interface SheetIdentity {
  page: number
  sheet_number: string | null
  sheet_title: string | null
}

export interface SheetEntry {
  page: number
  /**
   * Real sheet number. Read from the PDF text layer at render time, or from
   * the extraction once a barlist exists. Never invented.
   */
  sheetNumber: string | null
  /** Real title from the sheet's own title block, when one was defensible. */
  sheetTitle: string | null
  /**
   * Structures the extraction found on this sheet. Secondary context, NOT a
   * sheet title — we have no title column, and captioning a sheet with a
   * structure name would be a guess.
   */
  structures: string[]
  /** Located AI evidence regions on this sheet (B6). */
  evidenceCount: number
  /** Rows on this sheet still flagged for review (B7). */
  reviewCount: number
}

/** What the list shows as the sheet's name. Never fabricated. */
export function sheetLabel(entry: SheetEntry): string {
  return entry.sheetNumber || `Page ${entry.page}`
}

/**
 * Secondary line: the sheet's own title when the title block gave one,
 * otherwise the structures the extraction found. '' when neither exists.
 */
export function sheetSubtitle(entry: SheetEntry): string {
  return entry.sheetTitle || entry.structures.join(' · ')
}

/**
 * "S-101 · Page 47 of 78" — where the reader is in the set. The page number
 * stays visible even when a sheet number exists, because every other panel
 * refers to pages.
 */
export function sheetContext(entry: SheetEntry | null, total: number): string {
  if (!entry) return total ? `Page — of ${total}` : ''
  const where = `Page ${entry.page} of ${total}`
  return entry.sheetNumber ? `${entry.sheetNumber} · ${where}` : where
}

function cell(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

/**
 * Build the sheet list.
 *
 * `pages` is the authoritative page list (from the rendered PDF), so the set is
 * complete and navigable with no rows at all. Row-derived detail is layered on
 * top when a barlist exists.
 */
export function buildSheetList(
  pages: number[],
  rows: Record<string, unknown>[] | null | undefined,
  evidenceByPage: Record<number, number> = {},
  identities: SheetIdentity[] = [],
): SheetEntry[] {
  const idByPage = new Map<number, SheetIdentity>()
  for (const i of identities) {
    if (Number.isFinite(i?.page)) idByPage.set(Number(i.page), i)
  }
  const numberByPage = new Map<number, string>()
  const structuresByPage = new Map<number, Set<string>>()
  const reviewByPage = new Map<number, number>()

  for (const r of rows ?? []) {
    const p = Number(r.PageNumber)
    if (!Number.isFinite(p) || p < 1) continue
    const num = cell(r.SheetNumber)
    if (num && !numberByPage.has(p)) numberByPage.set(p, num)
    const label = cell(r.StructureLabel)
    if (label) {
      if (!structuresByPage.has(p)) structuresByPage.set(p, new Set())
      structuresByPage.get(p)!.add(label)
    }
    if (String(r.NeedsReview ?? '').trim().toLowerCase() === 'true') {
      reviewByPage.set(p, (reviewByPage.get(p) ?? 0) + 1)
    }
  }

  return pages.map((page) => ({
    page,
    // Extraction wins when it produced one (it read the same drawing with far
    // more context); the text-layer read is the pre-extraction fallback.
    sheetNumber: numberByPage.get(page) ?? idByPage.get(page)?.sheet_number ?? null,
    sheetTitle: idByPage.get(page)?.sheet_title ?? null,
    structures: [...(structuresByPage.get(page) ?? [])].slice(0, 3),
    evidenceCount: evidenceByPage[page] ?? 0,
    reviewCount: reviewByPage.get(page) ?? 0,
  }))
}

/**
 * Filter by sheet number, structure name, or page number.
 *
 * A bare number matches the page number exactly rather than as a substring, so
 * "47" finds page 47 instead of every page containing a 4 or a 7 — but it also
 * still matches a sheet number like "S-047".
 */
export function filterSheets(sheets: SheetEntry[], query: string): SheetEntry[] {
  const q = query.trim().toLowerCase()
  if (!q) return sheets
  const asNumber = /^\d+$/.test(q) ? Number(q) : null
  return sheets.filter((s) => {
    if ((s.sheetNumber ?? '').toLowerCase().includes(q)) return true
    if ((s.sheetTitle ?? '').toLowerCase().includes(q)) return true
    if (s.structures.some((t) => t.toLowerCase().includes(q))) return true
    if (asNumber !== null) {
      // A bare number means THAT page. Falling through to a substring match on
      // "page 7" would also return 17, 27, 37... and bury the sheet asked for.
      return s.page === asNumber
    }
    // "page 47" typed out in full.
    return `page ${s.page}`.includes(q)
  })
}

/** Step to the neighbouring sheet, stopping at the ends. */
export function stepSheet(
  pages: number[], current: number, delta: 1 | -1,
): number | null {
  const at = pages.indexOf(current)
  if (at < 0) return pages[0] ?? null
  const next = at + delta
  return next >= 0 && next < pages.length ? pages[next] : null
}
