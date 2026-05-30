import type { FormState, FormValue, InputField } from '../types'

interface Props {
  fields: InputField[]
  values: FormState
  onChange: (name: string, value: FormValue) => void
}

// Render the right control for each field type. Values are kept as strings
// (or booleans for checkboxes); the API + engine handle casting/validation.
function Field({ field, value, onChange }: {
  field: InputField
  value: FormValue
  onChange: (v: FormValue) => void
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
  } else if (field.choices && field.dtype === 'str') {
    control = (
      <select {...common} value={String(value)} onChange={(e) => onChange(e.target.value)}>
        {field.choices.map((c) => (
          <option key={c} value={c}>{c}</option>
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
      <label htmlFor={id} title={field.hint || undefined}>{field.label}</label>
      {control}
    </div>
  )
}

export default function DynamicForm({ fields, values, onChange }: Props) {
  // Preserve declaration order while grouping by the `group` attribute.
  const groups: { name: string; fields: InputField[] }[] = []
  for (const f of fields) {
    const g = f.group || ''
    let bucket = groups.find((x) => x.name === g)
    if (!bucket) {
      bucket = { name: g, fields: [] }
      groups.push(bucket)
    }
    bucket.fields.push(f)
  }

  return (
    <div className="dynamic-form">
      {groups.map((g) => (
        <div key={g.name || '_'} className="form-group">
          {g.name && <div className="form-group-label">{g.name}</div>}
          <div className="form-grid">
            {g.fields.map((f) => (
              <Field
                key={f.name}
                field={f}
                value={values[f.name] ?? ''}
                onChange={(v) => onChange(f.name, v)}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
