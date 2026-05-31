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
  // If set, the group is only shown when this returns true (e.g. custom-params
  // fields that appear after a toggle).
  visibleWhen?: (values: FormState) => boolean
}
export type TemplateLayout = LayoutGroup[]

const G2_Y_INTERIOR_IN = 35.375 // fixed 2'-11 3/8" per Caltrans D73A

const wallThickIn = (v: FormState): number => {
  const t = parseFloat(String(v.wall_thick_in ?? ''))
  return Number.isNaN(t) ? 9 : t
}

// Read-only "interior = exterior − 2×T" derived field for a given *_ft input.
const interiorOf = (extField: string, label: string, hint: string): DerivedField => ({
  kind: 'derived',
  label,
  hint,
  compute: (v) => {
    const ext = parseFtInFeet(v[extField] as string)
    if (ext == null) return ''
    return fmtInches(Math.max(0, ext * 12 - 2 * wallThickIn(v)))
  },
})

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

  'G2 Inlet Top': [
    {
      name: 'Dimensions',
      items: ['x_dim_ft', interiorOf('x_dim_ft', 'X Interior', 'Interior clear width = X Exterior − 2×T')],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Y Dimensions',
      items: ['y_dim_ft', interiorOf('y_dim_ft', 'Y Interior', 'Interior clear depth = Y Exterior − 2×T')],
    },
    { name: 'Height', items: ['wall_height_ft'] },
    { name: 'Options', items: ['grate_type', 'num_structures'] },
  ],

  'G2 Expanded Inlet': [
    {
      name: 'Dimensions',
      items: ['x_dim_ft', interiorOf('x_dim_ft', 'X Interior', 'Interior clear width = X Exterior − 2×T')],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Y Dimensions',
      items: [
        'y_dim_ft', interiorOf('y_dim_ft', 'Y Main Interior', 'Main box interior = Y Main − 2×T'),
        'y_expanded_ft', interiorOf('y_expanded_ft', 'Y Expanded Interior', 'Expanded interior = Y Expanded − 2×T'),
      ],
    },
    { name: 'Options', items: ['wall_height_ft', 'grate_type', 'num_structures'] },
  ],

  'G2 Expanded Inlet Top': [
    {
      name: 'Dimensions',
      items: ['x_dim_ft', interiorOf('x_dim_ft', 'X Interior', 'Interior clear width = X Exterior − 2×T')],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Y Dimensions',
      items: [
        'y_dim_ft', interiorOf('y_dim_ft', 'Y Main Interior', 'Main box interior = Y Main − 2×T'),
        'y_expanded_ft', interiorOf('y_expanded_ft', 'Y Expanded Interior', 'Expanded interior = Y Expanded − 2×T'),
      ],
    },
    { name: 'Height', items: ['wall_height_ft'] },
    { name: 'Options', items: ['grate_type', 'num_structures'] },
  ],

  'Straight Headwall': [
    { name: 'Geometry', items: ['wall_width_ft'] },
    {
      name: 'Height',
      items: [
        'wall_height_ft',
        {
          kind: 'derived',
          label: 'H1 (min = H + 1\'-0")',
          hint: 'Physical wall height used for bar lengths — Caltrans D89A min = H + 1\'-0"',
          compute: (v) => {
            const h = parseFtInFeet(v.wall_height_ft as string)
            return h == null ? '' : fmtInches(h * 12 + 12)
          },
        },
      ],
    },
    { name: 'Pipe', items: ['pipe_qty', 'pipe_dia_in'] },
    { name: 'Design', items: ['loading_case'] },
  ],

  'Junction Structure': [
    { name: 'Pipe Geometry', items: ['d1_in', 'd2_in'] },
    { name: 'Box Geometry', items: ['span_ft', 'length_ft', 'hb_ft'] },
    { name: 'Loading', items: ['max_earth_cover_ft'] },
    { name: 'Openings', items: ['has_manhole', 'side_pipe_dia_in'] },
    { name: 'Quantity', items: ['num_structures'] },
    { name: 'Custom Structural Parameters', items: ['use_custom_params'] },
    {
      name: '',
      visibleWhen: (v) => String(v.use_custom_params).toLowerCase() === 'yes',
      items: [
        'custom_ts_in', 'custom_t_in', 'custom_bs_in',
        'custom_a_s', 'custom_a_sp', 'custom_e_s', 'custom_e_sp',
        'custom_b_s', 'custom_b_sp', 'custom_B_in',
        'standee_qty', 'standee_s', 'spreader_qty', 'spreader_s',
      ],
    },
  ],
}
