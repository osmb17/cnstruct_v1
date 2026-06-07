// Feet-inches parsing/formatting for derived display fields.
// Mirrors vistadetail/engine/units.parse_ft_in and schema.fmt_inches.

// Parse a feet-inches string to decimal FEET (matches the engine's *_ft fields).
// Accepts: "5.5", "5'-6\"", "5'-11 3/8", "6\"", "3/8", "" (-> null).
export function parseFtInFeet(s: string | number | null | undefined): number | null {
  if (s == null) return null
  const str = String(s).trim()
  if (str === '') return null

  // Plain decimal number => already feet.
  if (/^-?\d*\.?\d+$/.test(str)) return parseFloat(str)

  let feet = 0
  let inches = 0
  const ftMatch = str.match(/(-?\d+(?:\.\d+)?)\s*'/)
  if (ftMatch) feet = parseFloat(ftMatch[1])

  // Remove the feet portion, then parse the remaining inches (+ fraction).
  let rest = str.replace(/-?\d+(?:\.\d+)?\s*'/, '')
  rest = rest.replace(/"/g, '').replace(/-/g, ' ').trim()
  if (rest) {
    for (const part of rest.split(/\s+/)) {
      if (part.includes('/')) {
        const [n, d] = part.split('/').map(Number)
        if (d) inches += n / d
      } else if (part) {
        const v = parseFloat(part)
        if (!Number.isNaN(v)) inches += v
      }
    }
  }
  return feet + inches / 12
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
