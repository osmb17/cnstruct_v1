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
export type EvidenceStatus = 'confirmed' | 'approximate' | 'missing'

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
  /**
   * How well the PIPELINE located this row — never a human decision.
   * confirmed = an exact recorded box; approximate = text/page known or the box
   * is ambiguous (point to the page, draw no exact highlight); missing = no
   * drawing-read evidence.
   */
  evidence_status: EvidenceStatus
  /** 'server' = the backend's row_evidence classification (PR #4);
   *  'client' = derived here from BBox/EvidenceText on an older backend. */
  evidence_status_source: 'server' | 'client'
  evidence_reason: string
  /** Boxes recorded on this page that the pipeline did NOT trust as exact.
   *  Shown dashed as "possible", never as the row's evidence. */
  candidates: EvidenceRegion[]
  /** Other sheets that also carry a recorded location for this row. */
  other_pages: number[]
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
  /** Server classification (VistaProgram src/row_evidence.py), when present. */
  _evidence?: unknown
}

interface ServerLocation { page: number; bbox: number[]; exact: boolean; source: string; text: string }
interface ServerEvidence { status: EvidenceStatus; reason: string; page: number | null; text: string; locations: ServerLocation[] }

const STATUSES = new Set<EvidenceStatus>(['confirmed', 'approximate', 'missing'])

/** Validate the server's `_evidence`; anything malformed is treated as absent. */
export function parseServerEvidence(raw: unknown): ServerEvidence | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  if (!STATUSES.has(r.status as EvidenceStatus) || !Array.isArray(r.locations)) return null
  const locations: ServerLocation[] = []
  for (const l of r.locations) {
    if (!l || typeof l !== 'object') continue
    const o = l as Record<string, unknown>
    const page = Number(o.page)
    if (!Number.isInteger(page) || page < 1 || !Array.isArray(o.bbox)) continue
    if (!parseRowBBox((o.bbox as unknown[]).join(','))) continue
    locations.push({ page, bbox: (o.bbox as unknown[]).map(Number), exact: o.exact === true,
      source: String(o.source ?? ''), text: String(o.text ?? '') })
  }
  const page = Number(r.page)
  return { status: r.status as EvidenceStatus, reason: String(r.reason ?? ''),
    page: Number.isInteger(page) && page >= 1 ? page : null, text: String(r.text ?? ''), locations }
}

function regionsFromLocations(
  locs: ServerLocation[], size: Size | null | undefined,
): EvidenceRegion[] {
  const out: EvidenceRegion[] = []
  locs.forEach((l, i) => {
    const box = parseRowBBox(l.bbox.join(','))
    const norm = box ? normalizeBBox(box, size) : null
    if (!norm) return
    out.push({ bbox_normalized: norm, source_kind: l.source || 'unknown', text: l.text, primary: i === 0 })
  })
  return out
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
    const server = parseServerEvidence(r._evidence)
    let raw = parseRowBBox(r.BBox)
    let primary: NormalizedBBox | null
    let regions: EvidenceRegion[]
    let candidates: EvidenceRegion[] = []
    let otherPages: number[] = []
    let status: EvidenceStatus
    let reason: string
    const extra: EvidenceLink[] = []
    if (server) {
      // The backend already applied ambiguity / page-mismatch / placeholder
      // rules. Only its exact locations are drawn as this row's evidence.
      const here = server.locations.filter((l) => l.page === page)
      regions = regionsFromLocations(here.filter((l) => l.exact), size)
      candidates = regionsFromLocations(here.filter((l) => !l.exact), size)
        .map((c) => ({ ...c, primary: false }))
      primary = regions[0]?.bbox_normalized ?? null
      raw = here.some((l) => l.exact) ? raw : null
      status = server.status
      reason = server.reason
      otherPages = [...new Set(server.locations.filter((l) => l.page !== page).map((l) => l.page))]
        .sort((a, b) => a - b)
      for (const p of otherPages) {
        const there = server.locations.filter((l) => l.page === p)
        const exact = regionsFromLocations(there.filter((l) => l.exact), pageSizes[p])
        const cand = regionsFromLocations(there.filter((l) => !l.exact), pageSizes[p])
          .map((c) => ({ ...c, primary: false }))
        extra.push({
          id: `ev_row_${idx}_p${p}`, page: p, entity_type: 'bar_record', entity_id: String(idx),
          bbox_normalized: exact[0]?.bbox_normalized ?? null, regions: exact, candidates: cand,
          evidence_text: there[0]?.text ?? '', source: 'ai',
          review_state: isTruthy(r.NeedsReview) ? 'needs_review' : 'unreviewed',
          evidence_status: server.status, evidence_status_source: 'server', evidence_reason: server.reason,
          other_pages: [page, ...otherPages.filter((q) => q !== p)].sort((a, b) => a - b),
          metadata: { secondary_sheet: true },
        })
      }
    } else {
      primary = raw ? normalizeBBox(raw, size) : null
      regions = collectRegions(r, primary, size)
      // Older backend: the client cannot see ambiguity flags, so a box is
      // labelled as recorded, never upgraded beyond what the row states.
      const hasBox = raw != null || regions.length > 0
      status = hasBox ? 'confirmed' : cell(r.EvidenceText) ? 'approximate' : 'missing'
      reason = hasBox ? 'drawing box recorded for this row'
        : status === 'approximate' ? 'drawing text known; no box was recorded (page only)'
          : 'no drawing evidence recorded for this row'
    }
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
      evidence_status: status,
      evidence_status_source: server ? 'server' : 'client',
      evidence_reason: reason,
      candidates,
      other_pages: otherPages,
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
    out.push(...extra)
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
  // One row may have links on several sheets: count rows, not links.
  return {
    total: new Set(links.map((l) => l.entity_id)).size,
    withBox: new Set(drawableLinks(links).map((l) => l.entity_id)).size,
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
