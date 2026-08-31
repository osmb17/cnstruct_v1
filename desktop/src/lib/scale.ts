// Drawing scale as a first-class engineering concept (Track B4).
//
// A page's scale can arrive four ways, and where it came from matters as much
// as the number: an estimator must never mistake a guess for a confirmed
// measurement basis.
//
//   manual_calibration   two clicks on a known dimension (B1)   confirmed
//   manual_scale_entry   the user states "1/4\" = 1'-0\""        confirmed
//   pdf_metadata         read from the document                 suggested
//   ai_detected          read off the sheet by a model          suggested
//
// AI detection is NOT implemented here; the model, the storage and the trust
// rules are built so it can be added without touching anything else.
//
// THE UNIT CHAIN — the part that is easy to get wrong:
//   an architectural scale is defined against PAPER inches ("1/4 inch on the
//   sheet is one foot in the world"), but our canonical page space is the
//   rendered PNG's PIXELS. Converting between them needs the page's real
//   pixels-per-paper-inch, which is NOT a constant: the renderer raises DPI
//   for small pages and may replace a low-DPI page with an upscaled image.
//   So px-per-paper-inch is measured per page (pixel size ÷ paper size) and
//   supplied by the caller — never assumed.

import type { Calibration } from './planCoords'

export type ScaleSource =
  | 'manual_calibration'
  | 'manual_scale_entry'
  | 'pdf_metadata'
  | 'ai_detected'

/** confirmed = a human established it; suggested = something proposed it. */
export type ScaleStatus = 'confirmed' | 'suggested'

export interface PageScale {
  page: number
  /** Real-world inches per unit of canonical PAGE space. The measuring basis. */
  inchesPerPagePx: number
  /**
   * Real inches per PAPER inch — the drawing ratio itself (48 for 1/4"=1'-0").
   * Null when the scale came from calibration on a page whose paper size we
   * could not read, in which case only inchesPerPagePx is meaningful.
   */
  scaleFactor: number | null
  /** Human label, e.g. `1/4" = 1'-0"` or `1" = 20'`. Empty for raw calibration. */
  label: string
  source: ScaleSource
  status: ScaleStatus
  /** 0..1 for machine-proposed scales; null for human ones. */
  confidence: number | null
  /** Calibration provenance, kept so a scale can be explained/redone. */
  refPagePx?: number
  refInches?: number
  createdAt?: string
  updatedAt?: string
}

export const CONFIRMED_SOURCES: ScaleSource[] = ['manual_calibration', 'manual_scale_entry']

export function statusForSource(source: ScaleSource): ScaleStatus {
  return CONFIRMED_SOURCES.includes(source) ? 'confirmed' : 'suggested'
}

export function sourceLabel(source: ScaleSource): string {
  switch (source) {
    case 'manual_calibration': return 'Manual (two-point)'
    case 'manual_scale_entry': return 'Manual (stated scale)'
    case 'pdf_metadata': return 'PDF metadata'
    case 'ai_detected': return 'AI detected'
  }
}

/**
 * May `next` overwrite `current`?
 *
 * The rule that protects the estimator: a machine-proposed scale never
 * silently replaces one a human confirmed. Human entries always win, and a
 * machine may freely refine another machine's guess.
 */
export function canReplace(current: PageScale | null | undefined, next: ScaleSource): boolean {
  if (!current) return true
  if (statusForSource(next) === 'confirmed') return true
  return current.status !== 'confirmed'
}

// ── scale vocabulary ────────────────────────────────────────────────────────

export interface ScalePreset { label: string; factor: number }

/** Architectural: fractions of an inch to the foot. factor = real in / paper in. */
export const ARCHITECTURAL_SCALES: ScalePreset[] = [
  { label: `1/16" = 1'-0"`, factor: 12 / (1 / 16) },   // 192
  { label: `3/32" = 1'-0"`, factor: 12 / (3 / 32) },   // 128
  { label: `1/8" = 1'-0"`, factor: 12 / (1 / 8) },     // 96
  { label: `3/16" = 1'-0"`, factor: 12 / (3 / 16) },   // 64
  { label: `1/4" = 1'-0"`, factor: 12 / (1 / 4) },     // 48
  { label: `3/8" = 1'-0"`, factor: 12 / (3 / 8) },     // 32
  { label: `1/2" = 1'-0"`, factor: 12 / (1 / 2) },     // 24
  { label: `3/4" = 1'-0"`, factor: 12 / (3 / 4) },     // 16
  { label: `1" = 1'-0"`, factor: 12 },                 // 12
  { label: `1 1/2" = 1'-0"`, factor: 12 / 1.5 },       // 8
  { label: `3" = 1'-0"`, factor: 4 },
]

/**
 * Civil / engineering: whole feet to the inch. The corpus is Caltrans and
 * site work (headwalls, culverts, encasements, site plans), so these are not
 * optional — a storm-drain plan is routinely 1"=20'.
 */
export const ENGINEERING_SCALES: ScalePreset[] = [
  { label: `1" = 10'`, factor: 120 },
  { label: `1" = 20'`, factor: 240 },
  { label: `1" = 30'`, factor: 360 },
  { label: `1" = 40'`, factor: 480 },
  { label: `1" = 50'`, factor: 600 },
  { label: `1" = 60'`, factor: 720 },
  { label: `1" = 100'`, factor: 1200 },
]

export const ALL_SCALES: ScalePreset[] = [...ARCHITECTURAL_SCALES, ...ENGINEERING_SCALES]

const FRACTION_RE = String.raw`(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)|(\d+(?:\.\d+)?)`

function parseInchAmount(raw: string): number | null {
  const m = raw.trim().match(new RegExp(`^(?:${FRACTION_RE})$`))
  if (!m) return null
  if (m[2] && m[3]) {
    const den = Number(m[3])
    if (!den) return null
    return (m[1] ? Number(m[1]) : 0) + Number(m[2]) / den
  }
  return m[4] !== undefined ? Number(m[4]) : null
}

/**
 * Parse a stated drawing scale into a factor (real inches per paper inch).
 * Returns null for anything unparseable or non-positive — a bad scale must be
 * rejected, never guessed, because it silently mis-scales an entire sheet.
 *
 * Accepts: 1/4" = 1'-0"   1/4"=1'   3/8 in = 1 ft   1" = 20'   1:48   1=48
 */
export function parseScale(input: string | null | undefined): number | null {
  if (!input) return null
  const s = String(input)
    .replace(/[′’ʹ]/g, "'").replace(/[″”ʺ]/g, '"')
    .replace(/\bin\b/gi, '"').replace(/\bft\b/gi, "'")
    .replace(/\s+/g, ' ')
    .trim()
  if (!s) return null

  // Pure ratio: 1:48 or 1=48
  const ratio = s.match(/^1\s*[:=]\s*(\d+(?:\.\d+)?)$/)
  if (ratio) {
    const f = Number(ratio[1])
    return f > 0 ? f : null
  }

  const sides = s.split('=')
  if (sides.length !== 2) return null

  const paperRaw = sides[0].replace(/"/g, '').trim()
  const paperInches = parseInchAmount(paperRaw)
  if (paperInches == null || paperInches <= 0) return null

  // Right side: feet (with optional inches) or a bare inch amount.
  const real = sides[1].trim()
  let realInches: number | null = null

  const ftIn = real.match(/^(\d+(?:\.\d+)?)\s*'(?:\s*-?\s*(\d+(?:\.\d+)?)\s*"?)?$/)
  if (ftIn) {
    realInches = Number(ftIn[1]) * 12 + (ftIn[2] ? Number(ftIn[2]) : 0)
  } else {
    const inOnly = real.match(/^(\d+(?:\.\d+)?)\s*"?$/)
    if (inOnly) realInches = Number(inOnly[1])
  }
  if (realInches == null || realInches <= 0) return null

  const factor = realInches / paperInches
  return Number.isFinite(factor) && factor > 0 ? factor : null
}

/** Nearest known preset label for a factor, else a 1:N ratio string. */
export function formatScaleFactor(factor: number): string {
  const hit = ALL_SCALES.find((s) => Math.abs(s.factor - factor) < 1e-6)
  return hit ? hit.label : `1:${Number(factor.toFixed(4))}`
}

// ── the unit chain ──────────────────────────────────────────────────────────

/**
 * Pixels per PAPER inch for a rendered page. Measured, never assumed: the
 * renderer's effective DPI varies per page.
 */
export function pxPerPaperInch(pixelWidth: number, paperWidthPoints: number): number | null {
  if (!(pixelWidth > 0) || !(paperWidthPoints > 0)) return null
  return pixelWidth / (paperWidthPoints / 72)
}

/** A stated scale becomes a measuring basis only once we know the page's DPI. */
export function inchesPerPagePxFromScale(factor: number, pxPerInch: number | null): number | null {
  if (!(factor > 0) || !pxPerInch || !(pxPerInch > 0)) return null
  return factor / pxPerInch
}

/** Inverse: what stated scale does a two-point calibration imply? */
export function scaleFactorFromCalibration(
  inchesPerPagePx: number, pxPerInch: number | null,
): number | null {
  if (!(inchesPerPagePx > 0) || !pxPerInch || !(pxPerInch > 0)) return null
  return inchesPerPagePx * pxPerInch
}

/** The measuring basis the rest of the workspace consumes. */
export function toCalibration(scale: PageScale | null | undefined): Calibration | null {
  if (!scale || !(scale.inchesPerPagePx > 0)) return null
  return {
    inchesPerPagePx: scale.inchesPerPagePx,
    refPagePx: scale.refPagePx ?? 1,
    refInches: scale.refInches ?? scale.inchesPerPagePx,
  }
}

/** Build a PageScale from a stated scale (returns null if it cannot apply). */
export function pageScaleFromEntry(
  page: number, input: string, pxPerInch: number | null, source: ScaleSource = 'manual_scale_entry',
): PageScale | null {
  const factor = parseScale(input)
  if (factor == null) return null
  const ipp = inchesPerPagePxFromScale(factor, pxPerInch)
  if (ipp == null) return null
  return {
    page,
    inchesPerPagePx: ipp,
    scaleFactor: factor,
    label: formatScaleFactor(factor),
    source,
    status: statusForSource(source),
    confidence: null,
  }
}

/** Build a PageScale from a completed two-point calibration. */
export function pageScaleFromCalibration(
  page: number, cal: Calibration, pxPerInch: number | null,
): PageScale {
  const factor = scaleFactorFromCalibration(cal.inchesPerPagePx, pxPerInch)
  return {
    page,
    inchesPerPagePx: cal.inchesPerPagePx,
    scaleFactor: factor,
    label: factor != null ? formatScaleFactor(factor) : '',
    source: 'manual_calibration',
    status: 'confirmed',
    confidence: null,
    refPagePx: cal.refPagePx,
    refInches: cal.refInches,
  }
}
