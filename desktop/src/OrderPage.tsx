import { useEffect, useMemo, useState } from 'react'
import {
  ApiError, fetchOrderForm, fetchTemplateSchema, submitOrder,
} from './api'
import type { OrderContact } from './api'
import type { FormState, FormValue, TemplateSchema } from './types'
import DynamicForm from './components/DynamicForm'
import { TEMPLATE_LAYOUTS } from './templateLayouts'
import { seedFormValues } from './lib/formSeed'
import './App.css'

// Public contractor order form (/order/<token>) — no sign-in. The form renders
// straight from the template's input schema (the same DynamicForm the app
// uses), so the questionnaire can never drift from the engine. Submissions are
// engine-validated server-side and land in the link owner's Orders inbox.

const EMPTY_CONTACT: OrderContact = { name: '', company: '', email: '', phone: '' }

export default function OrderPage({ token }: { token: string }) {
  const [businessName, setBusinessName] = useState('')
  const [templates, setTemplates] = useState<string[]>([])
  const [invalid, setInvalid] = useState(false)
  const [booting, setBooting] = useState(true)

  const [selected, setSelected] = useState('')
  const [schema, setSchema] = useState<TemplateSchema | null>(null)
  const [values, setValues] = useState<FormState>({})
  const [contact, setContact] = useState<OrderContact>(EMPTY_CONTACT)
  const [project, setProject] = useState('')
  const [notes, setNotes] = useState('')

  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [sent, setSent] = useState(false)

  // ?template=G2%20Inlet preselects a structure so the owner can send a link
  // straight to one questionnaire.
  const preselect = useMemo(
    () => new URLSearchParams(window.location.search).get('template') ?? '',
    [],
  )

  useEffect(() => {
    fetchOrderForm(token)
      .then((info) => {
        setBusinessName(info.business_name)
        setTemplates(info.templates)
        if (info.templates.length) {
          setSelected(
            info.templates.includes(preselect) ? preselect : info.templates[0],
          )
        }
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 404) setInvalid(true)
        else setError(`Cannot reach the order service: ${(e as Error).message}`)
      })
      .finally(() => setBooting(false))
  }, [token, preselect])

  useEffect(() => {
    if (!selected) return
    setSchema(null)
    setError(null)
    fetchTemplateSchema(selected)
      .then((s) => {
        setSchema(s)
        setValues(seedFormValues(s.inputs))
      })
      .catch((e) => setError((e as Error).message))
  }, [selected])

  function onFieldChange(name: string, value: FormValue) {
    setValues((v) => ({ ...v, [name]: value }))
  }

  const canSend =
    !sending && !!schema && contact.name.trim() !== '' &&
    (contact.email.trim() !== '' || contact.phone.trim() !== '')

  async function onSubmit() {
    if (!canSend) return
    setSending(true)
    setError(null)
    try {
      await submitOrder(token, selected, values, contact, project, notes)
      setSent(true)
      window.scrollTo(0, 0)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSending(false)
    }
  }

  const title = businessName || 'Rebar detailing'

  if (booting) {
    return (
      <div className="order-page">
        <div className="order-card"><p className="order-muted">Loading…</p></div>
      </div>
    )
  }

  if (invalid) {
    return (
      <div className="order-page">
        <div className="order-card">
          <OrderHeader businessName={businessName} />
          <h1 className="order-title">This order link is not valid</h1>
          <p className="order-muted">
            It may have been replaced with a new one. Please ask your contact
            for their current order link.
          </p>
        </div>
      </div>
    )
  }

  if (sent) {
    return (
      <div className="order-page">
        <div className="order-card">
          <OrderHeader businessName={businessName} />
          <h1 className="order-title">Order sent</h1>
          <p className="order-muted">
            Your {selected} order went to {title}. They have your contact
            details and will follow up{contact.email ? ` at ${contact.email}` : ''}.
          </p>
          <button className="btn-generate" onClick={() => {
            setSent(false)
            setNotes('')
            if (schema) setValues(seedFormValues(schema.inputs))
          }}>
            Send another order
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="order-page">
      <div className="order-card">
        <OrderHeader businessName={businessName} />
        <h1 className="order-title">Rebar order form</h1>
        <p className="order-muted">
          Pick the structure, enter the dimensions from your plans, and send it
          in. {title} receives it as a ready-to-run order.
        </p>

        {error && <div className="alert error">{error}</div>}

        <label className="control-label">Structure</label>
        <select
          className="template-select"
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
        >
          {templates.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>

        {schema && (
          <DynamicForm
            fields={schema.inputs}
            values={values}
            onChange={onFieldChange}
            layout={selected ? TEMPLATE_LAYOUTS[selected] : undefined}
          />
        )}

        <label className="control-label">Project</label>
        <div className="form-grid">
          <div className="field">
            <label>Project name</label>
            <input className="field-input" value={project}
              onChange={(e) => setProject(e.target.value)} placeholder="e.g. SR-99 offramp" />
          </div>
        </div>
        <div className="field order-notes">
          <label>Notes for the detailer</label>
          <textarea className="field-input" rows={3} value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Anything unusual: schedule, delivery, plan sheet references…" />
        </div>

        <label className="control-label">Your contact details</label>
        <div className="form-grid">
          <div className="field">
            <label>Name *</label>
            <input className="field-input" value={contact.name}
              onChange={(e) => setContact({ ...contact, name: e.target.value })} />
          </div>
          <div className="field">
            <label>Company</label>
            <input className="field-input" value={contact.company}
              onChange={(e) => setContact({ ...contact, company: e.target.value })} />
          </div>
          <div className="field">
            <label>Email *</label>
            <input className="field-input" type="email" value={contact.email}
              onChange={(e) => setContact({ ...contact, email: e.target.value })} />
          </div>
          <div className="field">
            <label>Phone</label>
            <input className="field-input" type="tel" value={contact.phone}
              onChange={(e) => setContact({ ...contact, phone: e.target.value })} />
          </div>
        </div>
        <p className="order-muted order-fineprint">* name plus an email or phone number</p>

        <button className="btn-generate" onClick={onSubmit} disabled={!canSend}>
          {sending ? 'Sending…' : 'Send order'}
        </button>
      </div>
    </div>
  )
}

function OrderHeader({ businessName }: { businessName: string }) {
  return (
    <div className="order-brand">
      <span className="logo">CNSTRUCT</span>
      {businessName && <span className="order-brand-for">{businessName}</span>}
    </div>
  )
}
