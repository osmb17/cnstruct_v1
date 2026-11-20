import type { FormState, FormValue, InputField } from '../types'
import { fmtInches } from './fmt'

// Boolean-style float (min 0, max 1) or true bool renders as a checkbox.
export function isBoolField(f: InputField): boolean {
  return f.dtype === 'bool' || (f.dtype === 'float' && f.min === 0 && f.max === 1)
}

// Values filled in from elsewhere (the Cage Callout reader returns plain
// numbers): a feet-inches field shows them the way the form seeds it, so a
// filled 2 reads 2'-0" and not a bare "2". Other values pass through.
export function formatFills(fields: InputField[], fills: FormState): FormState {
  const byName = new Map(fields.map((f) => [f.name, f]))
  const out: FormState = {}
  for (const [k, v] of Object.entries(fills)) {
    const f = byName.get(k)
    const n = typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN
    out[k] = f?.is_feet_inches && !f.choices && Number.isFinite(n) ? fmtInches(n * 12) : v
  }
  return out
}

// Seed a form with each field's default. Dimension defaults read like a plan,
// not a spreadsheet: 5.667 -> 5'-8" (typing decimals still works; the API
// parses both). Shared by the app's generator form and the public order form.
export function seedFormValues(fields: InputField[]): FormState {
  const seeded: FormState = {}
  for (const f of fields) {
    if (isBoolField(f)) {
      seeded[f.name] = Boolean(f.default)
    } else if (f.is_feet_inches && !f.choices && typeof f.default === 'number') {
      seeded[f.name] = fmtInches(f.default * 12)
    } else {
      seeded[f.name] = (f.default ?? '') as FormValue
    }
  }
  return seeded
}
