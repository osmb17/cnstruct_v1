// Per-template form layouts that match the Streamlit UI: grouped sections plus
// read-only "derived" fields (computed from the real inputs for the detailer's
// reference — they don't change the barlist; the engine derives them itself).

import type { FormState, FormValue } from './types'
import { fmtInches, parseFtInFeet } from './lib/fmt'

export interface DerivedField {
  kind: 'derived'
  label: string
  hint?: string
  // The value shown in the box (computed from the real inputs).
  compute: (values: FormState) => string
  // If set, the field is EDITABLE: the typed value is mapped back to a real
  // input via toField (e.g. interior -> exterior), so the edit drives the
  // barlist. Left undefined → read-only display.
  field?: string
  toField?: (typed: string, values: FormState) => FormValue
}

// A real input field, optionally with a label that overrides the template's
// and a short muted sub-label (aside) shown after it.
export interface FieldRef {
  field: string
  label?: string
  aside?: string
}

// A layout item is a field name, a field-with-label-override, or a derived field.
export type LayoutItem = string | FieldRef | DerivedField

// Shorthand for a relabeled real field.
const fld = (field: string, label: string, aside?: string): FieldRef =>
  aside ? { field, label, aside } : { field, label }

export interface LayoutGroup {
  name: string
  items: LayoutItem[]
  // If set, the group is only shown when this returns true (e.g. custom-params
  // fields that appear after a toggle).
  visibleWhen?: (values: FormState) => boolean
}
export type TemplateLayout = LayoutGroup[]

const G2_Y_INTERIOR_IN = 36 // match the engine’s standard G2 interior; plan minimum is 35.375"

const wallThickIn = (v: FormState): number => {
  const t = parseFloat(String(v.wall_thick_in ?? ''))
  return Number.isNaN(t) ? 9 : t
}

// Read-only "interior = exterior − 2×T" derived field for a given *_ft input.
const interiorOf = (extField: string, label: string, hint: string): DerivedField => ({
  kind: 'derived',
  label,
  hint,
  field: extField,
  compute: (v) => {
    const ext = parseFtInFeet(v[extField] as string)
    if (ext == null) return ''
    return fmtInches(Math.max(0, ext * 12 - 2 * wallThickIn(v)))
  },
  // Editing the interior writes back the exterior: ext = interior + 2×T.
  // Written as feet-inches so the exterior field keeps the plan look.
  toField: (typed, v) => {
    const interiorFt = parseFtInFeet(typed)
    if (interiorFt == null) return v[extField] ?? ''
    return fmtInches(interiorFt * 12 + 2 * wallThickIn(v))
  },
})

export const TEMPLATE_LAYOUTS: Record<string, TemplateLayout> = {
  'G2 Inlet': [
    {
      name: 'Dimensions',
      items: [
        fld('x_dim_ft', 'X Exterior'),
        {
          kind: 'derived',
          label: 'Y Exterior',
          hint: 'Exterior Y. Blank = D72B standard (3\'-0" interior + 2×T); type to override.',
          field: 'y_dim_ft',
          compute: (v) => {
            const y = parseFtInFeet(v.y_dim_ft as string)
            return y != null ? fmtInches(y * 12) : fmtInches(G2_Y_INTERIOR_IN + 2 * wallThickIn(v))
          },
          toField: (typed) => {
            const y = parseFtInFeet(typed)
            return y == null ? '' : fmtInches(y * 12)
          },
        },
      ],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Interior (clear)',
      items: [
        interiorOf('x_dim_ft', 'X Interior', 'Interior clear width = X Exterior − 2×T'),
        {
          kind: 'derived',
          label: 'Y Interior',
          hint: 'Interior Y = Y Exterior − 2×T. Blank = D72B standard 3\'-0".',
          field: 'y_dim_ft',
          compute: (v) => {
            const y = parseFtInFeet(v.y_dim_ft as string)
            return y != null
              ? fmtInches(Math.max(0, y * 12 - 2 * wallThickIn(v)))
              : fmtInches(G2_Y_INTERIOR_IN)
          },
          // Editing interior writes back exterior: Y = interior + 2×T.
          toField: (typed, v) => {
            const yi = parseFtInFeet(typed)
            return yi == null ? '' : fmtInches(yi * 12 + 2 * wallThickIn(v))
          },
        },
      ],
    },
    { name: 'Options', items: ['wall_height_ft', 'grate_type', 'num_structures'] },
  ],

  'G2 Inlet Top': [
    {
      name: 'Dimensions',
      items: [fld('x_dim_ft', 'X Exterior'), fld('y_dim_ft', 'Y Exterior')],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    // Total Height (2026-09-28) is drawings-only here: the plan's height key
    // and Section C-C show it; the G2 Inlet Top barlist runs off H alone.
    { name: 'Height', items: ['wall_height_ft',
      fld('total_height_ft', 'Total Height', 'Bottom of box to top of grade')] },
    { name: 'Options', items: ['grate_type', 'num_structures'] },
  ],

  // Dane 2026-07-09 (CL-15): X ext, Y ext, T, X int, Y int, H — exteriors
  // first, then wall thickness, then the interiors together, then height; not
  // exterior/interior interleaved. A layout renders ONLY the fields it lists,
  // so every template input is placed somewhere below.
  'G2 Expanded Inlet': [
    {
      name: 'Dimensions',
      items: [
        fld('x_dim_ft', 'X Exterior'),
        fld('y_dim_ft', 'Y Exterior', 'main box'),
        fld('y_expanded_ft', 'Y Expanded Exterior'),
      ],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Interior (clear)',
      items: [
        interiorOf('x_dim_ft', 'X Interior', 'Interior clear width = X Exterior − 2×T'),
        interiorOf('y_dim_ft', 'Y Interior', 'Main box interior = Y Exterior − 2×T'),
        interiorOf('y_expanded_ft', 'Y Expanded Interior', 'Expanded interior = Y Expanded Exterior − 2×T'),
      ],
    },
    { name: 'Height', items: ['wall_height_ft'] },
    { name: 'Pipe openings', items: ['num_pipes', 'pipe_wall'] },
    { name: 'Options', items: ['grate_type', 'num_structures'] },
  ],

  // Same Dane 07-09 order as the full unit; the Top has no Y Expanded input.
  'G2 Expanded Inlet Top': [
    {
      name: 'Dimensions',
      items: [
        fld('x_dim_ft', 'X Exterior'),
        fld('y_dim_ft', 'Y Exterior'),
      ],
    },
    { name: 'Wall', items: ['wall_thick_in'] },
    {
      name: 'Interior (clear)',
      items: [
        interiorOf('x_dim_ft', 'X Interior', 'Interior clear width = X Exterior − 2×T'),
        interiorOf('y_dim_ft', 'Y Interior', 'Interior clear depth = Y Exterior − 2×T'),
      ],
    },
    // Y Expanded dropped from the Top form 2026-09-25 (engine uses Y for it).
    // Total Height binds straight to total_height_ft: it picks the D72G Table C
    // wall-steel row (V1/V2). Blank stays blank; the engine then uses H.
    { name: 'Height', items: ['wall_height_ft',
      fld('total_height_ft', 'Total Height', 'Bottom of box to top of grade')] },
    { name: 'Options', items: ['grate_type', 'num_structures'] },
  ],

  'Straight Headwall': [
    { name: 'Standard Plan (D89A / D89B)', items: ['loading_case'] },
    { name: 'Geometry', items: ['wall_width_ft'] },
    {
      name: 'Height',
      items: [
        'wall_height_ft',
        {
          kind: 'derived',
          label: 'H1 (= H + 1\'-0")',
          hint: 'Physical wall height (H + 1\'-0"). Editing it sets design height H = H1 − 1\'-0".',
          field: 'wall_height_ft',
          compute: (v) => {
            const h = parseFtInFeet(v.wall_height_ft as string)
            return h == null ? '' : fmtInches(h * 12 + 12)
          },
          // H1 = H + 1'-0"  ⟹  H = H1 − 1'-0"
          toField: (typed, _v) => {
            const h1 = parseFtInFeet(typed)
            return h1 == null ? (_v.wall_height_ft ?? '') : fmtInches((h1 - 1) * 12)
          },
        },
      ],
    },
    { name: 'Pipe', items: ['pipe_qty', 'pipe_dia_in'] },
    { name: 'Quantity', items: ['num_structures'] },
  ],

  'Junction Structure': [
    { name: 'Pipe Geometry', items: ['d1_in', 'd2_in'] },
    { name: 'Box Geometry', items: ['span_ft', 'length_ft', 'hb_ft'] },
    { name: 'Loading', items: ['max_earth_cover_ft'] },
    { name: 'Openings', items: ['has_manhole', 'side_pipe_dia_in', 'lateral_offset_c_in'] },
    { name: 'Quantity', items: ['num_structures'] },
    // Custom Structural Parameters intentionally omitted from the form — the
    // standard-table picker covers customization. The engine still supports
    // custom mode (use_custom_params defaults to "no"); it's just not exposed.
  ],

  'Box Culvert Wingwall': [
    {
      name: 'Wingwall Type',
      items: ['wingwall_type'],
    },
    {
      name: 'Stem Load Case',
      items: [fld('load_case', 'Stem Load Case (B3-1A/B/C)')],
      // Load case drives the A/B/C straight-wingwall stem steel (B3-1A/B/C);
      // it is an axis independent of the A/B/C flare letter. D/E ignore it.
      visibleWhen: (v) => ['A', 'B', 'C'].includes(String(v.wingwall_type)),
    },
    { name: 'Geometry', items: ['wall_height_ft', 'wall_length_ft'] },
    {
      name: 'Adjacent Box (Type E)',
      items: ['box_config', 'box_span_ft', 'box_height_ft', 'max_earth_cover_ft'],
      // Only relevant when the wingwall sits against a box culvert (Type E);
      // the n/m and e bars are pulled from the adjacent RCB's schedule.
      visibleWhen: (v) => String(v.wingwall_type) === 'E',
    },
    { name: 'Quantity', items: ['num_structures'] },
  ],

  // The G family is one entry (engine template "G Inlet"): same questions for
  // every type, and the diagram switches to the picked one. G1/G3/G5 have a
  // fixed 3'-0"x2'-0" interior, so only T and H vary; G4/G6 still run the
  // legacy variable-length model and additionally need L1 + grate type.
  'G Inlet': [
    { name: 'Inlet Type', items: ['inlet_type'] },
    { name: 'Dimensions', items: ['y_dim_ft', 'wall_thick_in'] },
    {
      name: 'Box Geometry (G4 / G6)',
      items: ['x_dim_ft', 'grate_type'],
      visibleWhen: (v) => ['G4', 'G6'].includes(String(v.inlet_type)),
    },
    { name: 'Quantity', items: ['num_structures'] },
  ],
}
