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
