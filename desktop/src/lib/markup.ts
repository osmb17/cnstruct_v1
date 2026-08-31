// Markup model for the CNSTRUCT plan workspace.
//
// Geometry is ALWAYS canonical PAGE SPACE (see lib/planCoords) — the rendered
// sheet's own pixel grid. Never screen pixels: that is what keeps markup
// aligned through zoom, pan, fit, viewport resize and DPR changes, and what
// lets the same records be read back on any device.
//
// The shape is deliberately generic. `source` and `type` are open unions so
// the AI overlays planned for later (ai_evidence, structure_region,
// bar_callout, discrepancy, correction) reuse this record and this table with
// no migration and no second rendering path.

import type { PagePoint } from './planCoords'

export type MarkupSource = 'user' | 'ai' | 'system'

export type MarkupType =
  | 'rectangle'
  | 'point'
  | 'note'
  | 'measurement'
  | 'freehand'
  // Takeoff objects (Track B3). Same record, same table, same page space —
  // their calculated value is derived from geometry + the page calibration,
  // never stored as the source of truth (see lib/takeoff).
  | 'polyline'
  | 'area'
  | 'rect_area'
  | 'count_group'
  // Reserved for Track B6+, not produced by any user tool:
  | 'ai_evidence'
  | 'structure_region'
  | 'bar_callout'
  | 'discrepancy'
  | 'correction'

export interface RectGeometry { x: number; y: number; w: number; h: number }
export interface PointGeometry { x: number; y: number }
export interface SegmentGeometry { a: PagePoint; b: PagePoint }
export interface PathGeometry { points: PagePoint[] }

export type MarkupGeometry =
  | RectGeometry | PointGeometry | SegmentGeometry | PathGeometry
  | Record<string, unknown>

export interface Markup {
  id: string
  page: number
  type: MarkupType
  geometry: MarkupGeometry
  source: MarkupSource
  metadata: Record<string, unknown>
  created_at?: string
  updated_at?: string
}

/** Tools that draw. `select` edits existing markup; `pan` navigates. */
export type MarkupTool = 'rectangle' | 'point' | 'note' | 'freehand'

export function newMarkupId(): string {
  const c = globalThis.crypto
  if (c && 'randomUUID' in c) return c.randomUUID()
  return `mk_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`
}

// ── geometry helpers (pure; all page space) ─────────────────────────────────

/** Rect from two dragged corners, normalised so w/h are always positive. */
export function rectFromCorners(a: PagePoint, b: PagePoint): RectGeometry {
  return {
    x: Math.min(a.x, b.x),
    y: Math.min(a.y, b.y),
    w: Math.abs(b.x - a.x),
    h: Math.abs(b.y - a.y),
  }
}

export function isRect(g: MarkupGeometry): g is RectGeometry {
  const r = g as RectGeometry
  return typeof r?.x === 'number' && typeof r?.y === 'number'
    && typeof r?.w === 'number' && typeof r?.h === 'number'
}

export function isPoint(g: MarkupGeometry): g is PointGeometry {
  const p = g as PointGeometry & RectGeometry
  return typeof p?.x === 'number' && typeof p?.y === 'number' && p.w === undefined
}

export function isSegment(g: MarkupGeometry): g is SegmentGeometry {
  const s = g as SegmentGeometry
  return !!s?.a && !!s?.b && typeof s.a.x === 'number' && typeof s.b.x === 'number'
}

export function isPath(g: MarkupGeometry): g is PathGeometry {
  const p = g as PathGeometry
  return Array.isArray(p?.points) && p.points.every((q) => typeof q?.x === 'number')
}

/**
 * Axis-aligned page-space bounds for any markup, used for hit-testing and for
 * drawing the selection frame. Returns null for geometry we cannot interpret —
 * a markup written by a newer client must never crash an older viewer.
 */
export function markupBounds(g: MarkupGeometry): RectGeometry | null {
  if (isRect(g)) return g
  if (isSegment(g)) return rectFromCorners(g.a, g.b)
  if (isPath(g)) {
    if (!g.points.length) return null
    const xs = g.points.map((p) => p.x), ys = g.points.map((p) => p.y)
    return {
      x: Math.min(...xs), y: Math.min(...ys),
      w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys),
    }
  }
  if (isPoint(g)) return { x: g.x, y: g.y, w: 0, h: 0 }
  return null
}

/**
 * Hit test in PAGE space. `slop` is the click tolerance already converted to
 * page units by the caller (screen pixels / scale), so the target stays the
 * same apparent size at any zoom.
 */
export function hitTest(m: Markup, p: PagePoint, slop: number): boolean {
  const b = markupBounds(m.geometry)
  if (!b) return false
  return p.x >= b.x - slop && p.x <= b.x + b.w + slop
      && p.y >= b.y - slop && p.y <= b.y + b.h + slop
}

/** Topmost markup under the point (last drawn wins), or null. */
export function pickMarkup(markups: Markup[], p: PagePoint, slop: number): Markup | null {
  for (let i = markups.length - 1; i >= 0; i--) {
    if (hitTest(markups[i], p, slop)) return markups[i]
  }
  return null
}

/** Drop records we cannot render, so one bad row never blanks the page. */
export function sanitizeMarkups(raw: unknown): Markup[] {
  if (!Array.isArray(raw)) return []
  const out: Markup[] = []
  for (const r of raw as Markup[]) {
    if (!r || typeof r.id !== 'string' || typeof r.page !== 'number') continue
    if (!r.geometry || typeof r.geometry !== 'object') continue
    if (markupBounds(r.geometry) === null) continue
    out.push({
      ...r,
      source: (r.source ?? 'user') as MarkupSource,
      metadata: (r.metadata && typeof r.metadata === 'object') ? r.metadata : {},
    })
  }
  return out
}
