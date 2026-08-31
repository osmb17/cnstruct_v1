// Drawing <-> barlist evidence links (Track B5).
//
// This module CONSUMES provenance the extraction already produced. It never
// invents a coordinate: a row without a real bbox gets page navigation and its
// evidence text, and no highlight at all. A fabricated box on an engineering
// drawing is worse than no box, because it looks like proof.
//
// What the pipeline actually preserves (audited across 28 cached jobs, 140
// barlist rows):
//   PageNumber      140/140 (100%)  -> row->page navigation always works
//   EvidenceText    140/140 (100%)  -> "why does this row exist" always works
//   BBox  x,y,w,h    83/140  (59%)  -> row-level highlight when present
//   GoverningDetailRef / PlanViewRef -> textual refs, no coordinates
//
// audit.json also carries bbox_xywh + region_id for ~77% of its records, but
// those are STRUCTURE-inventory evidence ("Concrete Slab", "Detail"), not per
// bar, and there is no key that joins them to a bar row. Using them as bar
// evidence would be a guess, so this module does not.
//
// Coordinates are stored NORMALISED (0..1 of page size) rather than as render
// pixels: the renderer's effective DPI varies per page and a page can be
// re-rendered at a different size, which would silently move raw-pixel boxes.

import type { PagePoint, Size } from './planCoords'

export type EvidenceSource = 'ai' | 'user' | 'system'

/** Normalised [x, y, w, h], each 0..1 relative to the page. */
export type NormalizedBBox = [number, number, number, number]

/**
 * Review state of an AI row. Only 'unreviewed' is ever produced today —
 * the others exist so B7 can add confirmation and correction without
 * reshaping the overlay model. Nothing may mark an AI row 'confirmed'
 * until a person actually confirms it.
 */
export type ReviewState = 'unreviewed' | 'confirmed' | 'corrected' | 'needs_review'

/** One recorded region. A bar read from two places on the sheet has two. */
export interface EvidenceRegion {
  bbox_normalized: NormalizedBBox
  /** Which extraction source recorded it (primary_extraction, legend_row...). */
  source_kind: string
  text: string
  /** The region the row's own BBox column names; the others are corroborating. */
  primary: boolean
}

export interface EvidenceLink {
  id: string
  page: number
  /** What this evidence points at. 'bar_record' = one barlist row. */
  entity_type: 'bar_record' | 'structure' | 'detail'
  /** Stable id of that entity — the barlist row index for bar_record. */
  entity_id: string
  /** Primary region, or null when the extraction gave none. NEVER fabricated. */
  bbox_normalized: NormalizedBBox | null
  /**
   * Every recorded region for this row, primary first. Empty when the
   * extraction located nothing — an empty list means "not recorded", never
   * "somewhere on this page".
   */
  regions: EvidenceRegion[]
  evidence_text: string
  source: EvidenceSource
  review_state: ReviewState
  /** Free-form provenance (detail ref, confidence, region id...). */
  metadata?: Record<string, unknown>
}

/**
 * A structure/detail region from the extraction's own audit record.
 *
 * Deliberately a SEPARATE type from EvidenceLink. These describe a structure
 * ("Concrete Slab", "Detail"), not a bar, and there is no key joining them to
 * a barlist row — so they can be shown as context but must never be used as,
 * or rendered like, the evidence for an individual bar.
 */
export interface StructureRegion {
  id: string
  page: number
  bbox_normalized: NormalizedBBox
  element_type: string
  element_label: string
  evidence_text: string
}

/** Overlay layers the user can show/hide independently. */
export interface LayerVisibility {
  aiEvidence: boolean
  /** Structure/detail regions — off by default; context, not evidence. */
  structures: boolean
  userMarkup: boolean
  measurements: boolean
}

export const DEFAULT_LAYERS: LayerVisibility = {
  aiEvidence: true,
  // Off by default: structure boxes are large and would bury the bar evidence
  // that the estimator actually came to check.
  structures: false,
  userMarkup: true,
  measurements: true,
}

/** Markup types that belong to the measurements/takeoff layer. */
const MEASUREMENT_TYPES = new Set([
  'measurement', 'polyline', 'area', 'rect_area', 'count_group',
])

export function layerForMarkupType(type: string): keyof LayerVisibility {
  if (type === 'ai_evidence') return 'aiEvidence'
  if (type === 'structure_region') return 'structures'
  return MEASUREMENT_TYPES.has(type) ? 'measurements' : 'userMarkup'
}

export function isLayerVisible(type: string, layers: LayerVisibility): boolean {
  return layers[layerForMarkupType(type)]
}

// ── parsing existing provenance ─────────────────────────────────────────────

/**
 * Parse the barlist's `BBox` column: "x,y,w,h" in the pixels of THAT page's
 * render. Returns null for absent/"nan"/malformed/degenerate values — the
 * pipeline writes an empty cell far more often than a bad one, and either way
 * the answer is "no coordinates", not a guess.
 */
export function parseRowBBox(raw: unknown): { x: number; y: number; w: number; h: number } | null {
  if (raw == null) return null
  const s = String(raw).trim()
  if (!s || s.toLowerCase() === 'nan') return null
  const nums = s.match(/-?\d+(?:\.\d+)?/g)
  if (!nums || nums.length < 4) return null
  const [x, y, w, h] = nums.slice(0, 4).map(Number)
  if (![x, y, w, h].every(Number.isFinite) || w <= 0 || h <= 0) return null
  return { x, y, w, h }
}

/** Render pixels -> normalised. Null when the page size is unknown. */
export function normalizeBBox(
  box: { x: number; y: number; w: number; h: number }, page: Size | null | undefined,
): NormalizedBBox | null {
  if (!page || !(page.w > 0) || !(page.h > 0)) return null
  return [box.x / page.w, box.y / page.h, box.w / page.w, box.h / page.h]
}

/** Normalised -> page space for the CURRENT render size. */
export function denormalizeBBox(
  n: NormalizedBBox | null | undefined, page: Size | null | undefined,
): { x: number; y: number; w: number; h: number } | null {
  if (!n || !page || !(page.w > 0) || !(page.h > 0)) return null
  const [x, y, w, h] = n
  if (![x, y, w, h].every(Number.isFinite) || w <= 0 || h <= 0) return null
  return { x: x * page.w, y: y * page.h, w: w * page.w, h: h * page.h }
}

/** Centre of a normalised box in page space — where the viewer should look. */
export function evidenceCenter(
  link: EvidenceLink, page: Size | null | undefined,
): PagePoint | null {
  const b = denormalizeBBox(link.bbox_normalized, page)
  return b ? { x: b.x + b.w / 2, y: b.y + b.h / 2 } : null
}

// ── building links from barlist rows ────────────────────────────────────────

/** The subset of a barlist row this module reads. */
export interface RowLike {
  _row_idx?: number | string
  PageNumber?: unknown
  BBox?: unknown
  EvidenceText?: unknown
  GoverningDetailRef?: unknown
  PlanViewRef?: unknown
  BarMark?: unknown
  BarSize?: unknown
  Quantity?: unknown
  StructureRef?: unknown
  NeedsReview?: unknown
  /** JSON array of per-source entries, each possibly carrying its own bbox. */
  SourceEvidenceJson?: unknown
}

function cell(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

/**
 * Derive evidence links from barlist rows.
 *
 * One link per row that names a page. `bbox_normalized` is filled only from a
 * real BBox on that row; rows without one still get a link (so the UI can
 * navigate and explain) with a null box, which callers must render as
 * "no highlight available" rather than a shape.
 *
 * `pageSizes` maps page number -> render size, needed to normalise. A page
 * whose size is not yet known yields a null box rather than a wrong one.
 */
const TRUTHY = new Set(['true', '1', 'yes'])
function isTruthy(v: unknown): boolean {
  return TRUTHY.has(String(v ?? '').trim().toLowerCase())
}

/**
 * Every region recorded for one row: the primary BBox first, then any extra
 * bboxes carried on SourceEvidenceJson entries.
 *
 * Malformed JSON, a missing column and entries without a box are all the same
 * answer — fewer regions — never a fabricated one. Duplicates are collapsed so
 * a bar corroborated twice at the same spot draws one box, not two.
 */
export function collectRegions(
  row: RowLike, primary: NormalizedBBox | null, page: Size | null | undefined,
): EvidenceRegion[] {
  const out: EvidenceRegion[] = []
  const seen = new Set<string>()
  const key = (b: NormalizedBBox) => b.map((n) => n.toFixed(5)).join(',')

  if (primary) {
    out.push({
      bbox_normalized: primary,
      source_kind: cell(row.GoverningDetailRef) ? 'primary_extraction' : 'primary_extraction',
      text: cell(row.EvidenceText),
      primary: true,
    })
    seen.add(key(primary))
  }

  let entries: unknown = null
  const rawJson = String(row.SourceEvidenceJson ?? '').trim()
  if (rawJson && rawJson.toLowerCase() !== 'nan') {
    try {
      entries = JSON.parse(rawJson)
    } catch {
      entries = null      // malformed provenance is simply absent provenance
    }
  }
  if (!Array.isArray(entries)) return out

  for (const entry of entries) {
    if (!entry || typeof entry !== 'object') continue
    const e = entry as Record<string, unknown>
    const box = parseRowBBox(Array.isArray(e.bbox_xywh) ? e.bbox_xywh.join(',') : e.bbox_xywh)
    if (!box) continue
    const norm = normalizeBBox(box, page)
    if (!norm || seen.has(key(norm))) continue
    seen.add(key(norm))
    out.push({
      bbox_normalized: norm,
      source_kind: String(e.source_kind ?? 'unknown'),
      text: String(e.text ?? ''),
      primary: false,
    })
  }
  return out
}

export function evidenceLinksFromRows(
  rows: RowLike[],
  pageSizes: Record<number, Size | null | undefined> = {},
): EvidenceLink[] {
  const out: EvidenceLink[] = []
  for (const r of rows ?? []) {
    const page = Number(r.PageNumber)
    if (!Number.isFinite(page) || page < 1) continue
    const idx = r._row_idx
    if (idx == null) continue
    const size = pageSizes[page]
    const raw = parseRowBBox(r.BBox)
    const primary = raw ? normalizeBBox(raw, size) : null
    const regions = collectRegions(r, primary, size)
    out.push({
      id: `ev_row_${idx}`,
      page,
      entity_type: 'bar_record',
      entity_id: String(idx),
      bbox_normalized: primary,
      regions,
      evidence_text: cell(r.EvidenceText),
      source: 'ai',
      // Everything the pipeline produces is unreviewed until a person says
      // otherwise. B7 will set the other states; nothing here may.
      review_state: isTruthy(r.NeedsReview) ? 'needs_review' : 'unreviewed',
      metadata: {
        bar_mark: cell(r.BarMark),
        bar_size: cell(r.BarSize),
        quantity: cell(r.Quantity),
        structure_ref: cell(r.StructureRef),
        detail_ref: cell(r.GoverningDetailRef),
        plan_ref: cell(r.PlanViewRef),
        // Recorded so the UI can explain WHY there is no highlight.
        has_coordinates: raw != null,
        region_count: regions.length,
      },
    })
  }
  return out
}

/** Links that can actually be drawn (have real coordinates). */
export function drawableLinks(links: EvidenceLink[]): EvidenceLink[] {
  return links.filter((l) => l.regions.length > 0)
}

export function linksForPage(links: EvidenceLink[], page: number): EvidenceLink[] {
  return links.filter((l) => l.page === page)
}

export function linkForEntity(links: EvidenceLink[], entityId: string): EvidenceLink | null {
  return links.find((l) => l.entity_id === entityId) ?? null
}

/** Coverage summary, for telling the user what is linkable and what is not. */
export function evidenceCoverage(links: EvidenceLink[]): {
  total: number; withBox: number; pages: number[];
} {
  return {
    total: links.length,
    withBox: drawableLinks(links).length,
    pages: [...new Set(links.map((l) => l.page))].sort((a, b) => a - b),
  }
}

// ── structure / detail regions ──────────────────────────────────────────────

/**
 * Structure regions from the job's audit record.
 *
 * These are the extraction's own structure-inventory evidence: each record
 * names a page, a bbox, and what it thought the element was. They are shown as
 * optional context on their own layer.
 *
 * They are NOT bar evidence and are never joined to a barlist row — no key
 * exists to do so, and pretending otherwise would put a confident-looking box
 * near a bar it was never recorded for.
 */
export function structureRegionsFromAudit(
  audit: unknown,
  pageSizes: Record<number, Size | null | undefined> = {},
): StructureRegion[] {
  const records = (audit as { records?: unknown } | null)?.records
  if (!Array.isArray(records)) return []
  const out: StructureRegion[] = []
  records.forEach((rec, i) => {
    if (!rec || typeof rec !== 'object') return
    const r = rec as Record<string, unknown>
    const page = Number(r.page_number ?? r.page)
    if (!Number.isFinite(page) || page < 1) return
    const box = parseRowBBox(Array.isArray(r.bbox_xywh) ? r.bbox_xywh.join(',') : r.bbox_xywh)
    if (!box) return
    const norm = normalizeBBox(box, pageSizes[page])
    if (!norm) return
    out.push({
      id: String(r.region_id ?? `struct_${i}`),
      page,
      bbox_normalized: norm,
      element_type: String(r.element_type ?? 'unknown'),
      element_label: String(r.element_label ?? ''),
      evidence_text: String(r.evidence_text ?? ''),
    })
  })
  return out
}

export function structureRegionsForPage(
  regions: StructureRegion[], page: number,
): StructureRegion[] {
  return regions.filter((r) => r.page === page)
}
