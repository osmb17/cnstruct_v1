// Feet-inches text for a length a person typed (manual bars), to the 1/16.
// lib/fmt.ts fmtInches mirrors the engine and rounds to eighths, which would
// quietly change a manual bar entered on a sixteenth, so it is not used here.
export function feetInches(inches: number): string {
  const total = Math.round(inches * 16) / 16
  const ft = Math.floor(total / 12)
  const rest = total - ft * 12
  const whole = Math.floor(rest)
  const frac = Math.round((rest - whole) * 16)
  const fracText = frac ? ` ${frac % 2 ? `${frac}/16` : frac % 4 ? `${frac / 2}/8` : frac % 8 ? `${frac / 4}/4` : '1/2'}` : ''
  return `${ft}'-${whole}${fracText}"`
}
