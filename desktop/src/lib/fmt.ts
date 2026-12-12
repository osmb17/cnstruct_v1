// Feet-inches parsing/formatting for derived display fields.
// Mirrors vistadetail/engine/units.parse_ft_in and schema.fmt_inches.

// Parse a feet-inches string to decimal FEET. Faithfully mirrors the engine's
// vistadetail/engine/units.parse_ft_in so a derived field never disagrees with
// the barlist the backend generates from the same raw string. The key rule: a
// bare dash is a feet/inches separator, so "5-8" is 5'-8" (5.667 ft) — NOT 13
// inches. Getting this wrong made the derived interior fields read 0'-0" when a
// detailer typed the "5-8" shorthand.
// Accepts: "5.5", "5'-6\"", "5'6", "5-8", "5'-11 3/8", "5-11 3/8", "5'", "5".
export function parseFtInFeet(s: string | number | null | undefined): number | null {
  if (s == null) return null
  if (typeof s === 'number') return Number.isNaN(s) ? null : s
  // Inches only (18", 18in, 11 3/8"), BEFORE the trailing marks are stripped:
  // the engine checks these first, and stripping first read 18" as 18 FEET.
  {
    const raw = String(s).trim().toLowerCase()
    let mi = raw.match(/^(\d+(?:\.\d+)?)\s*(?:"|″|in\.?|inch|inches)$/)
    if (mi) return parseFloat(mi[1]) / 12
    mi = raw.match(/^(\d+)\s+(\d+)\/(\d+)\s*(?:"|″|in\.?|inch|inches)$/)
    if (mi && Number(mi[3]) !== 0) return (parseInt(mi[1], 10) + Number(mi[2]) / Number(mi[3])) / 12
  }
  // Trim, then strip trailing inch/foot marks (engine does rstrip('"\'')).
  const str = String(s).trim().replace(/['"′″]+$/, '').trim()
  if (str === '') return null

  // Plain number => already decimal feet (engine passes these straight through).
  if (/^-?\d*\.?\d+$/.test(str)) return parseFloat(str)

  // Separator between feet and inches, matching the engine's _SEP: a foot-tick
  // (straight or unicode prime) optionally followed by a dash, OR a bare dash.
  const SEP = "(?:['′]\\s*-?\\s*|-\\s*)"

  // Feet-inches with a fractional inch:  5'-11 3/8   5-11 3/8
  let m = str.match(new RegExp(`^(\\d+)\\s*${SEP}(\\d+)\\s+(\\d+)/(\\d+)`))
  if (m) return parseInt(m[1], 10) + (parseInt(m[2], 10) + Number(m[3]) / Number(m[4])) / 12

  // Feet-inches, whole or decimal inches:  5'-6   5'6   5-8
  m = str.match(new RegExp(`^(\\d+)\\s*${SEP}(\\d+(?:\\.\\d+)?)\\s*$`))
  if (m) return parseInt(m[1], 10) + parseFloat(m[2]) / 12

  // Just feet, optional tick:  5'   5.5'
  m = str.match(/^(\d+(?:\.\d+)?)\s*['′]?\s*$/)
  if (m) return parseFloat(m[1])

  return null
}

// Format a standard-table axis value for display AND for filling an input.
//   "str"  -> as-is (e.g. "D89A")
//   "ftin" -> value is inches -> ft-in (e.g. 47 -> 3'-11")
//   "ft"   -> value is feet; whole -> "6'", fractional -> ft-in (5.5 -> 5'-6")
export function formatAxisValue(value: number | string, fmt: string): string {
  if (typeof value === 'string') return value
  if (fmt === 'ftin') return fmtInches(value)
  if (fmt === 'ft') return Number.isInteger(value) ? `${value}'` : fmtInches(value * 12)
  return String(value)
}

// Value used to FILL an input field (not for display). Choice-select fields
// store plain option strings like "10"/"7", so a whole-feet axis must fill the
// bare number — "10'" would match no <option> and blank the select. A text
// feet-inches field accepts the bare number too (parseFtInFeet("10") -> 10), so
// this is safe for both. Fractional feet still need the ft-in string.
export function fillAxisValue(value: number | string, fmt: string): string {
  if (typeof value === 'string') return value
  if (fmt === 'ftin') return fmtInches(value)
  if (fmt === 'ft') return Number.isInteger(value) ? String(value) : fmtInches(value * 12)
  return String(value)
}

const EIGHTHS = ['', '1/8', '1/4', '3/8', '1/2', '5/8', '3/4', '7/8']

// Format inches as feet-inches to the nearest 1/8" (e.g. 53.375 -> 4'-5 3/8").
export function fmtInches(inch: number | null | undefined): string {
  if (inch == null || Number.isNaN(inch)) return ''
  const sign = inch < 0 ? '-' : ''
  const total = Math.round(Math.abs(inch) * 8)
  const whole = Math.floor(total / 8)
  const frac = total % 8
  const ft = Math.floor(whole / 12)
  const remIn = whole % 12
  let out = `${ft}'-${remIn}`
  if (frac) out += ` ${EIGHTHS[frac]}`
  return `${sign}${out}"`
}
