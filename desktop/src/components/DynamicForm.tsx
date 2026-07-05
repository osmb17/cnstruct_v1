import { useEffect, useRef, useState } from 'react'
import type { FormState, FormValue, InputField } from '../types'
import type { DerivedField, TemplateLayout } from '../templateLayouts'

interface Props {
  fields: InputField[]
  values: FormState
  onChange: (name: string, value: FormValue) => void
  layout?: TemplateLayout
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
      <div className="field">
        <label title={field.hint || undefined}>{field.label}</label>
        <input className="field-input field-readonly" type="text" readOnly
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
  useEffect(() => {
    if (!focused.current) setBuf(auto)
  }, [auto])
  return (
    <div className="field">
      <label title={field.hint || undefined}>{field.label}</label>
      <input
        className="field-input"
        type="text"
        placeholder={`e.g. 5'-6"`}
        value={buf}
        onFocus={() => { focused.current = true }}
        onChange={(e) => setBuf(e.target.value)}
        onBlur={(e) => {
          focused.current = false
          onChange(field.field!, field.toField!(e.target.value, values))
        }}
      />
    </div>
  )
}

// Render the right control for each field type. Values are kept as strings
// (or booleans for checkboxes); the API + engine handle casting/validation.
function Field({ field, value, onChange, label }: {
  field: InputField
  value: FormValue
  onChange: (v: FormValue) => void
  label?: string
}) {
  const id = `f_${field.name}`
  const common = { id, className: 'field-input' }

  // Boolean-style float (min 0, max 1) or true bool → checkbox
  const isBool = field.dtype === 'bool' ||
    (field.dtype === 'float' && field.min === 0 && field.max === 1)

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
    <div className={`field ${isBool ? 'field-inline' : ''}`}>
      <label htmlFor={id} title={field.hint || undefined}>{label ?? field.label}</label>
      {control}
    </div>
  )
}

export default function DynamicForm({ fields, values, onChange, layout }: Props) {
  const byName = new Map(fields.map((f) => [f.name, f]))

  // Layout-driven rendering (per-template grouping + derived fields).
  if (layout) {
    return (
      <div className="dynamic-form">
        {layout.filter((g) => !g.visibleWhen || g.visibleWhen(values)).map((g) => (
          <div key={g.name || '_'} className="form-group">
            {g.name && <div className="form-group-label">{g.name}</div>}
            <div className="form-grid">
              {g.items.map((item, i) => {
                if (typeof item === 'string') {
                  const f = byName.get(item)
                  if (!f) return null
                  return (
                    <Field key={item} field={f} value={values[item] ?? ''}
                      onChange={(v) => onChange(item, v)} />
                  )
                }
                if ('kind' in item) {
                  return <DerivedFieldView key={`d${i}`} field={item} values={values} onChange={onChange} />
                }
                // FieldRef: real field with a label override
                const f = byName.get(item.field)
                if (!f) return null
                return (
                  <Field key={item.field} field={f} label={item.label}
                    value={values[item.field] ?? ''} onChange={(v) => onChange(item.field, v)} />
                )
              })}
            </div>
          </div>
        ))}
      </div>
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
    return groups.map((g) => (
      <div key={g.name || '_'} className="form-group">
        {g.name && <div className="form-group-label">{g.name}</div>}
        <div className="form-grid">
          {g.fields.map((f) => (
            <Field key={f.name} field={f} value={values[f.name] ?? ''}
              onChange={(v) => onChange(f.name, v)} />
          ))}
        </div>
      </div>
    ))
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
