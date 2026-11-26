import { useEffect, useRef, useState } from 'react'
import type { FormState, FormValue, InputField } from '../types'
import type { DerivedField, TemplateLayout } from '../templateLayouts'

interface Props {
  fields: InputField[]
  values: FormState
  onChange: (name: string, value: FormValue) => void
  layout?: TemplateLayout
  /** Fields waiting for the detailer's confirmation (e.g. a Cage Callout
   *  question): marked so a form value is never mistaken for a confirmed one. */
  flagged?: ReadonlySet<string>
}

// Computed field (e.g. X Interior, H1). Read-only when it has no backing input;
// editable when `field`/`toField` are set — then the typed value is mapped back
// to a real input on blur, so the edit drives the barlist.
function DerivedFieldView({ field, values, onChange }: {
  field: DerivedField
  values: FormState
  onChange: (name: string, value: FormValue) => void
}) {
  if (!field.field || !field.toField) {
    return (
      <div className="field" data-kind="dim" data-derived="readonly">
        <label title={field.hint || undefined}><EngineeringLabel label={field.label} /></label>
        <input className="field-input field-input--tech field-readonly" type="text" readOnly
          value={field.compute(values)} tabIndex={-1} />
      </div>
    )
  }
  return <EditableDerivedField field={field} values={values} onChange={onChange} />
}

// Editable derived field: free-typing buffer committed on blur. Stays in sync
// with the computed value when other inputs change (and the user isn't editing).
function EditableDerivedField({ field, values, onChange }: {
  field: DerivedField
  values: FormState
  onChange: (name: string, value: FormValue) => void
}) {
  const auto = field.compute(values)
  const [buf, setBuf] = useState(auto)
  const focused = useRef(false)
  // Only a value the user TYPED is written back. Tabbing through used to
  // commit the box's old number on blur: a wall typo (36") left X Interior
  // holding 4'-0", and leaving it rebuilt X Exterior as 4'-0" + 2 x 36" =
  // 10'-0" (live, 2026-11-25).
  const typed = useRef(false)
  useEffect(() => {
    if (!focused.current) setBuf(auto)
  }, [auto])
  return (
    <div className="field" data-kind="dim" data-derived="editable">
      <label title={field.hint || undefined}><EngineeringLabel label={field.label} /></label>
      <input
        className="field-input field-input--tech"
        type="text"
        placeholder={`e.g. 5'-6"`}
        value={buf}
        onFocus={() => { focused.current = true; typed.current = false; setBuf(auto) }}
        onChange={(e) => { typed.current = true; setBuf(e.target.value) }}
        onBlur={(e) => {
          focused.current = false
          if (!typed.current) { setBuf(auto); return }
          typed.current = false
          onChange(field.field!, field.toField!(e.target.value, values))
        }}
      />
    </div>
  )
}

// What kind of value a field holds, read off its schema. Presentation only:
// the configuration panel sets dimensions and numbers in the technical face,
// right-aligned, and prose in the application face. Nothing about parsing or
// validation reads this.
export type ValueKind = 'dim' | 'num' | 'choice' | 'bool' | 'text'

function valueKind(field: InputField): ValueKind {
  if (field.dtype === 'bool' || (field.dtype === 'float' && field.min === 0 && field.max === 1)) return 'bool'
  if (field.choices && (field.dtype === 'str' || field.dtype === 'int')) return 'choice'
  if (field.is_feet_inches) return 'dim'
  if (field.dtype === 'int' || field.dtype === 'float') return 'num'
  return 'text'
}

type PropertySection = 'geometry' | 'configuration'

// Presentation-only sectioning. Dimensions are engineering geometry; choices,
// switches, text, quantities and load/configuration groups are configuration.
// The decision reads schema facts and layout group names, never template names.
function propertySection(field: InputField, group = ''): PropertySection {
  const kind = valueKind(field)
  if (kind === 'dim') return 'geometry'
  if (/width|depth|thick|height|length|span|diameter|\bdia\b|offset|cover|dimension/i.test(field.label)) {
    return 'geometry'
  }
  if (/geometry|dimension|wall|height|interior|pipe/i.test(group)
      && !/type|case|loading|quantity|option|configuration/i.test(group)) return 'geometry'
  return 'configuration'
}

// Pull out only an engineering symbol the schema/layout already wrote at the
// start of a label. We do not derive or invent T/H/etc. from field names.
function engineeringLabel(label: string): { symbol: string | null; description: string } {
  const match = label.match(/^([A-Z][A-Z0-9]{0,2})(?:\s*(?:—|–|--)\s*|\s+)(.+)$/)
  if (!match) return { symbol: null, description: label }
  return { symbol: match[1], description: match[2].trim() }
}

function EngineeringLabel({ label }: { label: string }) {
  const engineering = engineeringLabel(label)
  if (!engineering.symbol) return label
  return (
    <>
      <span className="field-symbol">{engineering.symbol}</span>
      <span className="field-description">{engineering.description}</span>
    </>
  )
}

// The unit a label declares in its trailing bracket: "Wall Thickness (in)".
// Shown as a suffix beside a bare number so `9` reads as 9", and dropped from
// the visible label so it is not said twice. Feet-inches values carry their
// own marks and get no suffix. Presentation only.
function unitSuffix(field: InputField): '"' | "'" | null {
  const m = field.label.match(/[([]\s*(in|ft)\s*[)\]]\s*$/i)
  if (!m) return null
  return m[1].toLowerCase() === 'in' ? '"' : "'"
}

const stripUnit = (label: string) => label.replace(/\s*[([]\s*(in|ft)\s*[)\]]\s*$/i, '')

// A label's name and its aside, read the way workspace.ts reads them:
//   "Slab Length (ft) — long side"      name "Slab Length", aside "long side"
//   "Mats (single / double T&B)"        name "Mats", aside "single / double T&B"
//   "D1 — Inlet Diameter (in)"          name as written: a short symbol before
//                                       the dash is part of the name, not prose
// The aside renders small and muted after the name so a row stays one line.
function splitLabel(label: string, dropUnit: boolean): { name: string; aside: string | null } {
  let text = label.trim()
  let aside: string | null = null
  const dash = text.match(/^(.*?)\s*(?:—|--|–)\s*(.+)$/)
  if (dash) {
    const prefix = dash[1].trim()
    const isSymbol = prefix.length <= 3 && prefix === prefix.toUpperCase()
    if (!isSymbol) { text = prefix; aside = dash[2].trim() }
  }
  if (dropUnit) text = stripUnit(text)
  // A trailing bracket that is not a unit is a note, not a name.
  const note = text.match(/^(.*?)\s*\(([^)]*)\)\s*$/)
  if (note && !/^\s*(in|ft)\s*$/i.test(note[2])) { text = note[1].trim(); aside = aside ?? note[2].trim() }
  return { name: text, aside }
}

// Render the right control for each field type. Values are kept as strings
// (or booleans for checkboxes); the API + engine handle casting/validation.
function Field({ field, value, onChange, label, aside: asideOverride, flagged = false }: {
  field: InputField
  value: FormValue
  onChange: (v: FormValue) => void
  label?: string
  aside?: string
  flagged?: boolean
}) {
  const id = `f_${field.name}`
  const kind = valueKind(field)
  // A number or a numeric choice whose label names a unit shows that unit
  // beside the value. The accessible name keeps the full label so nothing
  // that reads the form by label text sees a difference.
  const unit = kind === 'num' || kind === 'choice' ? unitSuffix(field) : null
  // A feet-inches value already reads 4'-0"; its label saying "(ft)" too is
  // the schema talking. The suffix case strips for the same reason. A layout
  // override (`label`) is shown exactly as the layout wrote it.
  const { name: shownName, aside } = label
    ? { name: label, aside: asideOverride ?? null }
    : splitLabel(field.label, !!unit || kind === 'dim')
  const shown = shownName
  const common = {
    id,
    className: kind === 'dim' || kind === 'num' ? 'field-input field-input--tech' : 'field-input',
    // The accessible name keeps the schema's full label so nothing that reads
    // the form by label text sees a difference.
    'aria-label': shown !== field.label ? field.label : undefined,
  }

  const isBool = kind === 'bool'

  let control
  if (isBool) {
    control = (
      <input
        {...common}
        type="checkbox"
        className="field-checkbox"
        checked={value === true || value === 'true' || value === '1'}
        onChange={(e) => onChange(e.target.checked)}
      />
    )
  } else if (field.choices && (field.dtype === 'str' || field.dtype === 'int')) {
    control = (
      <select {...common} value={String(value)} onChange={(e) => onChange(e.target.value)}>
        {field.choices.map((c) => (
          <option key={c} value={c}>{field.choice_labels?.[c] ?? c}</option>
        ))}
      </select>
    )
  } else if (field.is_feet_inches) {
    control = (
      <input
        {...common}
        type="text"
        placeholder={`e.g. 5'-6"`}
        value={String(value)}
        onChange={(e) => onChange(e.target.value)}
      />
    )
  } else if (field.dtype === 'int' || field.dtype === 'float') {
    control = (
      <input
        {...common}
        type="number"
        step={field.dtype === 'int' ? 1 : 'any'}
        min={field.min ?? undefined}
        max={field.max ?? undefined}
        value={String(value)}
        onChange={(e) => onChange(e.target.value)}
      />
    )
  } else {
    control = (
      <input {...common} type="text" value={String(value)} onChange={(e) => onChange(e.target.value)} />
    )
  }

  return (
    <div className={`field ${isBool ? 'field-inline' : ''}${flagged ? ' needs-confirm' : ''}`} data-kind={kind}>
      <label htmlFor={id} title={field.hint || undefined}>
        <EngineeringLabel label={shown} />
        {aside && <small className="field-aside">{aside}</small>}
        {flagged && <small className="field-flag">to confirm</small>}
      </label>
      {unit ? (
        <span className="field-value">
          {control}
          {/* The mark stays as a hint while the value is empty, in rule grey. */}
          <span className={'field-unit' + (String(value ?? '').trim() === '' ? ' is-empty' : '')}
                aria-hidden="true">{unit}</span>
        </span>
      ) : control}
    </div>
  )
}

export default function DynamicForm({ fields, values, onChange, layout, flagged }: Props) {
  const byName = new Map(fields.map((f) => [f.name, f]))

  const renderSections = (items: { field: InputField; label?: string; aside?: string; derived?: DerivedField; group: string; key: string }[]) => {
    // A field the schema groups as "Additional Configuration" gets its own
    // section after Configuration (presentation only; the API sets the group).
    const isAdditional = (item: (typeof items)[number]) =>
      !item.derived && /^additional configuration$/i.test(item.group)
    const geometry = items.filter((item) => !isAdditional(item)
      && (item.derived || propertySection(item.field, item.group) === 'geometry'))
    const configuration = items.filter((item) => !isAdditional(item) && !item.derived
      && propertySection(item.field, item.group) === 'configuration')
    const additional = items.filter(isAdditional)
    const renderItem = (item: (typeof items)[number]) => item.derived
      ? <DerivedFieldView key={item.key} field={item.derived} values={values} onChange={onChange} />
      : <Field key={item.key} field={item.field} label={item.label} aside={item.aside}
          flagged={flagged?.has(item.field.name) ?? false}
          value={values[item.field.name] ?? ''} onChange={(v) => onChange(item.field.name, v)} />
    return ([
      ['Geometry', geometry],
      ['Configuration', configuration],
      ['Additional Configuration', additional],
    ] as const).filter(([, sectionItems]) => sectionItems.length > 0).map(([name, sectionItems]) => (
      <div key={name} className={`form-group form-group--${name.toLowerCase().replace(/\s+/g, '-')}`}>
        <div className="form-group-label">{name}</div>
        <div className="form-grid">{sectionItems.map(renderItem)}</div>
      </div>
    ))
  }

  // Layout-driven rendering (per-template grouping + derived fields).
  if (layout) {
    const items = layout.filter((g) => !g.visibleWhen || g.visibleWhen(values)).flatMap((g) =>
      g.items.flatMap((item, i) => {
        if (typeof item === 'string') {
          const field = byName.get(item)
          return field ? [{ field, group: g.name, key: item }] : []
        }
        if ('kind' in item) {
          // A derived field edits/reads a real input; without that input in
          // the schema it would show a blank box that drives nothing.
          if (item.field && !byName.has(item.field)) return []
          // A derived field is dimensional by definition in the current layout
          // contract; the placeholder field is used only for section typing.
          return [{ field: fields[0], derived: item, group: g.name, key: `d-${g.name}-${i}` }]
        }
        const field = byName.get(item.field)
        return field ? [{ field, label: item.label, aside: item.aside, group: g.name, key: item.field }] : []
      }),
    )
    // A layout never hides an input: any schema field it does not place (a new
    // engine input the layout predates) still renders, after the laid-out ones.
    const placed = new Set(layout.flatMap((g) => g.items.flatMap((item) =>
      typeof item === 'string' ? [item] : 'kind' in item ? [] : [item.field])))
    for (const field of fields) {
      if (!placed.has(field.name)) items.push({ field, group: 'More', key: field.name })
    }
    return (
      <div className="dynamic-form">{renderSections(items)}</div>
    )
  }

  // Default: preserve declaration order while grouping by the `group` attribute.
  // Primary fields render inline; advanced (secondary) fields go in an expander.
  const primary = fields.filter((f) => !f.advanced)
  const advanced = fields.filter((f) => f.advanced)

  const renderGroups = (fs: InputField[]) => {
    const groups: { name: string; fields: InputField[] }[] = []
    for (const f of fs) {
      const g = f.group || ''
      let bucket = groups.find((x) => x.name === g)
      if (!bucket) {
        bucket = { name: g, fields: [] }
        groups.push(bucket)
      }
      bucket.fields.push(f)
    }
    return renderSections(groups.flatMap((g) => g.fields.map((field) => ({
      field, group: g.name, key: field.name,
    }))))
  }

  return (
    <div className="dynamic-form">
      {renderGroups(primary)}
      {advanced.length > 0 && (
        <details className="advanced-section">
          <summary>Advanced</summary>
          {renderGroups(advanced)}
        </details>
      )}
    </div>
  )
}
