// Value helpers for the clickable / draggable / steppable dimensions on a
// diagram (DiagramHotspots). Kept apart from the component so React fast
// refresh sees a components-only module there, and so the unit tests import
// plain functions.

import type { DiagramHotspot } from '../api'
import type { FormState, FormValue } from '../types'
import { fmtInches, parseFtInFeet } from '../lib/fmt'

/** Per-field limits from the template schema: min / max clamp, and a choice
 *  list (OL's L = 7/10/14/21) snaps to the nearest choice. */
export type HotspotLimits = Record<string, { min: number | null; max: number | null; choices: string[] | null }>

/** What a drag of `deltaPx` along the dimension line (whose drawn length is
 *  `spanPx`) means for the field, in the field's own unit, snapped to whole inches
 *  (or to the nearest choice) and clamped to the schema limits. Returns null
 *  when the hotspot has no drag spec or the current value cannot be read. */
export function dragToFieldValue(
  spot: DiagramHotspot, deltaPx: number, spanPx: number, values: FormState,
  limits?: HotspotLimits,
): FormValue | null {
  if (!spot.drag || spanPx <= 0) return null
  const inchesPerPx = spot.drag.inches / spanPx
  const dIn = deltaPx * inchesPerPx
  const cur = currentInches(spot.field, values)
  if (!Number.isFinite(cur)) return null
  // a drag lands on whole inches (2026-11-15); typing keeps any fraction
  return settleInches(spot.field, Math.round(cur + dIn), limits)
}

/** The field's current value in inches (feet-inch text for *_ft fields,
 *  plain inches for *_in), or NaN when it is blank or unreadable. */
function currentInches(field: string, values: FormState): number {
  return field.endsWith('_in') ? parseFloat(String(values[field] ?? ''))
    : (parseFtInFeet(String(values[field] ?? '')) ?? NaN) * 12
}

/** A candidate value in inches -> what the field stores: 1/8" steps (or the
 *  nearest choice), clamped to the schema range, in the field's own unit.
 *  Shared by a drag and a step button, so both land on the same values. */
function settleInches(field: string, nextIn: number, limits?: HotspotLimits): FormValue {
  const isIn = field.endsWith('_in')
  const unit = isIn ? 1 : 12
  nextIn = Math.round(nextIn * 8) / 8                         // 1/8" steps
  const lim = limits?.[field]
  if (lim?.choices && lim.choices.length) {
    // choice fields are in the field's own unit (ft for *_ft)
    const want = nextIn / unit
    const best = lim.choices.map(Number).filter(Number.isFinite)
      .reduce((a, b) => Math.abs(b - want) < Math.abs(a - want) ? b : a)
    return String(best)
  }
  let v = nextIn / unit
  if (lim?.min != null) v = Math.max(lim.min, v)
  if (lim?.max != null) v = Math.min(lim.max, v)
  return isIn ? String(Math.round(v * 8) / 8) : fmtInches(v * 12)
}

/** Pixels of sideways drag per inch on a value with no drawn line to drag
 *  along (a DEPTH note, a cover callout): 1" every 8 px. A choice field
 *  (Max Earth Cover 10 / 20, Z-bar C 20 / 24) moves one choice per
 *  SCRUB_PX_PER_CHOICE. */
export const SCRUB_PX_PER_INCH = 8
export const SCRUB_PX_PER_CHOICE = 40

/** A sideways drag of `deltaPx` on a value with no drawn line: the same snap
 *  and clamp as a line drag, at a fixed rate. Null for a schedule zone or a
 *  blank / unreadable value (there is nothing to drag from). */
export function scrubToFieldValue(
  spot: DiagramHotspot, deltaPx: number, values: FormState,
  limits?: HotspotLimits,
): FormValue | null {
  if (spot.mode === 'zone') return null
  const cur = currentInches(spot.field, values)
  if (!Number.isFinite(cur)) return null
  const isIn = spot.field.endsWith('_in')
  const lim = limits?.[spot.field]
  if (lim?.choices && lim.choices.length) {
    const unit = isIn ? 1 : 12
    const opts = lim.choices.map(Number).filter(Number.isFinite).sort((a, b) => a - b)
    const now = cur / unit
    let i = opts.reduce((best, c, k) => Math.abs(c - now) < Math.abs(opts[best] - now) ? k : best, 0)
    i = Math.min(opts.length - 1, Math.max(0, i + Math.round(deltaPx / SCRUB_PX_PER_CHOICE)))
    return String(opts[i])
  }
  return settleInches(spot.field, Math.round(cur + deltaPx / SCRUB_PX_PER_INCH), limits)
}

/** One click of a dimension's step button: 1" (``big``: 1'-0" on a feet
 *  field, 3" on an inch field), or the next choice up / down on a choice
 *  field (OL's L = 7/10/14/21), clamped to the schema range. An interior
 *  slot steps the exterior field by the same amount (interior + 2T moves
 *  one for one). Null when there is nothing to step: a schedule zone, a
 *  blank value, or already at the end of the range. */
export function stepFieldValue(
  spot: DiagramHotspot, dir: 1 | -1, values: FormState,
  limits?: HotspotLimits, big = false,
): FormValue | null {
  if (spot.mode === 'zone') return null
  const cur = currentInches(spot.field, values)
  if (!Number.isFinite(cur)) return null
  const isIn = spot.field.endsWith('_in')
  const lim = limits?.[spot.field]
  if (lim?.choices && lim.choices.length) {
    const unit = isIn ? 1 : 12
    const now = cur / unit
    const opts = lim.choices.map(Number).filter(Number.isFinite).sort((a, b) => a - b)
    const next = dir > 0 ? opts.find(c => c > now + 1e-9) : [...opts].reverse().find(c => c < now - 1e-9)
    return next == null ? null : String(next)
  }
  const step = big ? (isIn ? 3 : 12) : 1
  const next = settleInches(spot.field, cur + dir * step, limits)
  return Math.abs(currentInches(spot.field, { [spot.field]: next }) - cur) < 1e-6 ? null : next
}

const wallThickIn = (v: FormState): number => {
  const t = parseFloat(String(v.wall_thick_in ?? ''))
  return Number.isFinite(t) ? t : 0
}

/** Typed text -> the value to store, in whatever unit the field expects.
 *  Field names carry their unit (the engine's own `_in` / `_ft` convention),
 *  so "9" on a T slot stays inches while 4'-0" on an X slot stays feet-inch. */
/** Rewrite one zone of a ring schedule, leaving every other zone alone.
 *
 *  The drawing labels a zone by the count it RESOLVED to, so the balance zone
 *  reads "7@12" even though the schedule says "bal@12". Retyping that as a
 *  fixed 7 would quietly freeze a zone that is meant to stretch, so "bal" is
 *  kept unless the count actually changed. */
export function rewriteScheduleZone(
  schedule: string, index: number, typed: string, shownValue: string,
): string | null {
  const parts = schedule.split(',')
  if (index < 0 || index >= parts.length) return null

  const t = typed.trim()
  if (!t) return null
  const m = /^(?:(\d+)\s*@\s*)?([\d.]+)$/.exec(t.replace(/"/g, ''))
  if (!m) return null
  const [, countRaw, spacingRaw] = m
  const spacing = parseFloat(spacingRaw)
  if (!Number.isFinite(spacing) || spacing <= 0) return null

  const wasBalance = /\b(bal|balance|rest|remainder)\b/i.test(parts[index])
                     || !/@/.test(parts[index].trim())
  const shownCount = /^(\d+)/.exec(shownValue)?.[1]
  const countUnchanged = countRaw == null || countRaw === shownCount

  parts[index] = wasBalance && countUnchanged
    ? ` bal@${spacing}`
    : ` ${countRaw ?? shownCount ?? '1'}@${spacing}`
  return parts.join(',').trim()
}

export function hotspotToFieldValue(
  spot: DiagramHotspot, typed: string, values: FormState,
): FormValue | null {
  const t = typed.trim()
  if (!t) return null

  if (spot.mode === 'zone') {
    return rewriteScheduleZone(
      String(values[spot.field] ?? ''), spot.zone_index ?? -1, t, spot.value)
  }

  if (spot.field.endsWith('_in')) {
    // Unqualified values and inch marks are inches, including mixed fractions.
    // Only explicit feet notation should pass through the feet parser.
    const inchText = t.replace(/["″]$/, '').trim()
    const mixed = /^(?:(\d+)\s+)?(\d+)\/(\d+)$/.exec(inchText)
    const asFeet = /['′-]/.test(t) ? parseFtInFeet(t) : null
    const inches = /^[\d.]+$/.test(inchText) ? Number(inchText)
      : mixed ? Number(mixed[1] ?? 0) + Number(mixed[2]) / Number(mixed[3])
      : asFeet != null ? asFeet * 12 : NaN
    return Number.isFinite(inches) ? String(inches) : null
  }

  const feet = parseFtInFeet(t)
  if (feet == null) return null
  const inches = feet * 12
  // An interior (clear) dimension drives the exterior input, the same
  // round-trip the X/Y Interior boxes in the sidebar already do.
  return fmtInches(spot.mode === 'interior' ? inches + 2 * wallThickIn(values) : inches)
}

