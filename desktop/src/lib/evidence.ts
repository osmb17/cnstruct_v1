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

export interface EvidenceLink {
  id: string
  page: number
  /** What this evidence points at. 'bar_record' = one barlist row. */
  entity_type: 'bar_record' | 'structure' | 'detail'
  /** Stable id of that entity — the barlist row index for bar_record. */
  entity_id: string
  /** Null when the extraction gave no coordinates. NEVER fabricated. */
  bbox_normalized: NormalizedBBox | null
  evidence_text: string
  source: EvidenceSource
  /** Free-form provenance (detail ref, confidence, region id...). */
  metadata?: Record<string, unknown>
}

/** Overlay layers the user can show/hide independently. */
export interface LayerVisibility {
  aiEvidence: boolean
  userMarkup: boolean
  measurements: boolean
}

export const DEFAULT_LAYERS: LayerVisibility = {
  aiEvidence: true,
  userMarkup: true,
  measurements: true,
}

/** Markup types that belong to the measurements/takeoff layer. */
const MEASUREMENT_TYPES = new Set([
  'measurement', 'polyline', 'area', 'rect_area', 'count_group',
])

export function layerForMarkupType(type: string): keyof LayerVisibility {
  if (type === 'ai_evidence') return 'aiEvidence'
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
    const raw = parseRowBBox(r.BBox)
    out.push({
      id: `ev_row_${idx}`,
      page,
      entity_type: 'bar_record',
      entity_id: String(idx),
      bbox_normalized: raw ? normalizeBBox(raw, pageSizes[page]) : null,
      evidence_text: cell(r.EvidenceText),
      source: 'ai',
      metadata: {
        bar_mark: cell(r.BarMark),
        detail_ref: cell(r.GoverningDetailRef),
        plan_ref: cell(r.PlanViewRef),
        // Recorded so the UI can explain WHY there is no highlight.
        has_coordinates: raw != null,
      },
    })
  }
  return out
}

/** Links that can actually be drawn (have real coordinates). */
export function drawableLinks(links: EvidenceLink[]): EvidenceLink[] {
  return links.filter((l) => l.bbox_normalized != null)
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
