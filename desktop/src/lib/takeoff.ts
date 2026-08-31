// Takeoff calculations for the CNSTRUCT plan workspace.
//
// EVERY value here derives from canonical PAGE-space geometry and the page's
// calibration — never from screen pixels — so results are identical at any
// zoom, pan, viewport size or device pixel ratio.
//
// Precision rule: all internal maths stays in full-precision inches (and
// square inches). Rounding happens ONLY in the format* functions, so a value
// that is displayed, re-read and displayed again never drifts.

import type { Calibration, PagePoint } from './planCoords'
import { formatFeetInches, pageDistance } from './planCoords'

export const SQ_IN_PER_SQ_FT = 144

// ── page-space geometry (no units yet) ──────────────────────────────────────

/** Total length of a polyline in PAGE units. 0 for fewer than two points. */
export function polylineLengthPagePx(points: PagePoint[]): number {
  if (!Array.isArray(points) || points.length < 2) return 0
  let total = 0
  for (let i = 1; i < points.length; i++) total += pageDistance(points[i - 1], points[i])
  return total
}

/**
 * Area of a closed polygon in PAGE units², by the shoelace formula. The ring
 * is closed implicitly (last point back to first), and the result is absolute
 * so winding direction never produces a negative area. Degenerate rings
 * (< 3 points) are 0.
 */
export function polygonAreaPagePx(points: PagePoint[]): number {
  if (!Array.isArray(points) || points.length < 3) return 0
  let twice = 0
  for (let i = 0; i < points.length; i++) {
    const a = points[i]
    const b = points[(i + 1) % points.length]
    twice += a.x * b.y - b.x * a.y
  }
  return Math.abs(twice) / 2
}

/** Perimeter of a closed ring in PAGE units (polyline length + closing leg). */
export function polygonPerimeterPagePx(points: PagePoint[]): number {
  if (!Array.isArray(points) || points.length < 3) return 0
  return polylineLengthPagePx(points) + pageDistance(points[points.length - 1], points[0])
}

// ── page units -> real world ────────────────────────────────────────────────

/** Real-world inches for a PAGE-space length, or null when uncalibrated. */
export function lengthInches(pagePx: number, cal: Calibration | null | undefined): number | null {
  if (!cal || !Number.isFinite(pagePx)) return null
  return pagePx * cal.inchesPerPagePx
}

/**
 * Real-world SQUARE INCHES for a PAGE-space area, or null when uncalibrated.
 *
 * The conversion is SQUARED: calibration gives inches per page unit, so area
 * scales by that factor twice. Getting this wrong is the classic takeoff bug —
 * a 1/4"=1' sheet would be off by a factor of 48.
 */
export function areaSquareInches(pagePxArea: number, cal: Calibration | null | undefined): number | null {
  if (!cal || !Number.isFinite(pagePxArea)) return null
  return pagePxArea * cal.inchesPerPagePx * cal.inchesPerPagePx
}

export function squareInchesToSquareFeet(sqIn: number): number {
  return sqIn / SQ_IN_PER_SQ_FT
}

/** Real-world square feet for a PAGE-space area, or null when uncalibrated. */
export function areaSquareFeet(pagePxArea: number, cal: Calibration | null | undefined): number | null {
  const sqIn = areaSquareInches(pagePxArea, cal)
  return sqIn == null ? null : squareInchesToSquareFeet(sqIn)
}

// ── display ─────────────────────────────────────────────────────────────────

/** Length in construction format, e.g. 62 -> `5'-2"`. Null stays em dash. */
export function formatLength(inches: number | null): string {
  return inches == null ? '—' : formatFeetInches(inches)
}

/**
 * Square feet for an estimator: two decimals under 100 sf, whole numbers
 * above, thousands separated. Rounding happens here and nowhere else.
 */
export function formatArea(sqFt: number | null): string {
  if (sqFt == null || !Number.isFinite(sqFt)) return '—'
  const rounded = sqFt < 100 ? Number(sqFt.toFixed(2)) : Math.round(sqFt)
  return `${rounded.toLocaleString('en-US', {
    minimumFractionDigits: 0,
    maximumFractionDigits: sqFt < 100 ? 2 : 0,
  })} sf`
}

export function formatCount(n: number): string {
  return `${n}`
}

// ── takeoff value (one place that knows every type) ─────────────────────────

export type TakeoffKind = 'measurement' | 'polyline' | 'area' | 'rect_area' | 'count_group'

export interface TakeoffValue {
  /** Full-precision magnitude in the canonical unit, or null when unknown. */
  value: number | null
  /** 'in' for lengths, 'sqft' for areas, 'count' for tallies. */
  unit: 'in' | 'sqft' | 'count'
  /** Ready-to-show string; '—' when the page has no scale. */
  display: string
  /** True when a real-world number is impossible without calibrating first. */
  needsCalibration: boolean
}

/**
 * The single source of truth for what a takeoff object is worth RIGHT NOW.
 *
 * Values are always recomputed from geometry + the page's CURRENT calibration
 * rather than trusted from a stored snapshot: recalibrating a sheet must
 * correct every object on it, and — critically — an uncalibrated page must
 * never show a real-world number that a previous calibration produced.
 * Counts are exempt: a tally needs no scale.
 */
export function takeoffValue(
  kind: TakeoffKind,
  geometry: { points?: PagePoint[]; a?: PagePoint; b?: PagePoint; x?: number; y?: number; w?: number; h?: number },
  cal: Calibration | null | undefined,
): TakeoffValue {
  if (kind === 'count_group') {
    const n = geometry.points?.length ?? 0
    return { value: n, unit: 'count', display: formatCount(n), needsCalibration: false }
  }

  if (kind === 'measurement') {
    const pagePx = geometry.a && geometry.b ? pageDistance(geometry.a, geometry.b) : 0
    const inches = lengthInches(pagePx, cal)
    return { value: inches, unit: 'in', display: formatLength(inches), needsCalibration: inches == null }
  }

  if (kind === 'polyline') {
    const inches = lengthInches(polylineLengthPagePx(geometry.points ?? []), cal)
    return { value: inches, unit: 'in', display: formatLength(inches), needsCalibration: inches == null }
  }

  if (kind === 'area') {
    const sqFt = areaSquareFeet(polygonAreaPagePx(geometry.points ?? []), cal)
    return { value: sqFt, unit: 'sqft', display: formatArea(sqFt), needsCalibration: sqFt == null }
  }

  // rect_area — a rectangle is just a four-point ring, kept as x/y/w/h so it
  // reuses the B2 rectangle geometry and rendering unchanged.
  const w = geometry.w ?? 0, h = geometry.h ?? 0
  const sqFt = areaSquareFeet(Math.abs(w * h), cal)
  return { value: sqFt, unit: 'sqft', display: formatArea(sqFt), needsCalibration: sqFt == null }
}

/** Side lengths of a rectangle takeoff, for the "12'-0" x 8'-6"" readout. */
export function rectSides(
  geometry: { w?: number; h?: number }, cal: Calibration | null | undefined,
): { w: string; h: string } | null {
  const wi = lengthInches(Math.abs(geometry.w ?? 0), cal)
  const hi = lengthInches(Math.abs(geometry.h ?? 0), cal)
  if (wi == null || hi == null) return null
  return { w: formatFeetInches(wi), h: formatFeetInches(hi) }
}
