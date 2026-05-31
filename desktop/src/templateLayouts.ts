// Per-template form layouts that match the Streamlit UI: grouped sections plus
// read-only "derived" fields (computed from the real inputs for the detailer's
// reference — they don't change the barlist; the engine derives them itself).

import type { FormState } from './types'
import { fmtInches, parseFtInFeet } from './lib/fmt'

export interface DerivedField {
  kind: 'derived'
  label: string
  hint?: string
  compute: (values: FormState) => string
}

// A layout item is either a real input field name or a derived display field.
export type LayoutItem = string | DerivedField
export interface LayoutGroup {
  name: string
  items: LayoutItem[]
}
export type TemplateLayout = LayoutGroup[]

const G2_Y_INTERIOR_IN = 35.375 // fixed 2'-11 3/8" per Caltrans D73A

const wallThickIn = (v: FormState): number => {
  const t = parseFloat(String(v.wall_thick_in ?? ''))
  return Number.isNaN(t) ? 9 : t
}

export const TEMPLATE_LAYOUTS: Record<string, TemplateLayout> = {
  'G2 Inlet': [
    {
      name: 'Dimensions',
      items: [
        'x_dim_ft',
        {
          kind: 'derived',
          label: 'X Interior',
          hint: 'Interior clear width = X Exterior − 2×T',
          compute: (v) => {
            const xFt = parseFtInFeet(v.x_dim_ft as string)
            if (xFt == null) return ''
            return fmtInches(Math.max(0, xFt * 12 - 2 * wallThickIn(v)))
          },
        },
      ],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Y Dimensions',
      items: [
        {
          kind: 'derived',
          label: 'Y Exterior',
          hint: 'Y Interior + 2×T (Y interior fixed at 3\'-0" per D73A)',
          compute: (v) => fmtInches(G2_Y_INTERIOR_IN + 2 * wallThickIn(v)),
        },
        {
          kind: 'derived',
          label: 'Y Interior',
          hint: 'Fixed 2\'-11 3/8" (3\'-0" nominal) per Caltrans D73A',
          compute: () => fmtInches(G2_Y_INTERIOR_IN),
        },
      ],
    },
    { name: 'Options', items: ['wall_height_ft', 'grate_type', 'num_structures'] },
  ],
}
