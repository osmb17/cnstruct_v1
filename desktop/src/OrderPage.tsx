import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ApiError, fetchOrderForm, fetchOrderFormDiagram, DiagramSuperseded, fetchStandardTable,
  fetchTemplateSchema, submitOrder,
} from './api'
import type {
  DiagramView, OrderContact, OrderFileIn, OrderGuidance, StandardTable,
} from './api'
import type { FormState, FormValue, TemplateSchema } from './types'
import DynamicForm from './components/DynamicForm'
import StandardTablePicker from './components/StandardTablePicker'
import { TEMPLATE_LAYOUTS } from './templateLayouts'
import { seedFormValues } from './lib/formSeed'
import './App.css'

// Public contractor order form (/order/<token>) — no sign-in. The form renders
// straight from the template's input schema (the same DynamicForm the app
// uses), so the questionnaire can never drift from the engine. Submissions are
// engine-validated server-side and land in the link owner's Orders inbox.

const EMPTY_CONTACT: OrderContact = { name: '', company: '', email: '', phone: '' }

// Mirror the server caps (api/orders.py) so a too-big attachment bounces
// before it uploads, with the same limits in the message.
const MAX_FILES = 3
const MAX_FILE_MB = 10

function fmtSize(bytes: number): string {
  return bytes >= 1024 * 1024
    ? `${(bytes / (1024 * 1024)).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

export default function OrderPage({ token }: { token: string }) {
  const [businessName, setBusinessName] = useState('')
  const [templates, setTemplates] = useState<string[]>([])
  const [guidance, setGuidance] = useState<Record<string, OrderGuidance>>({})
  const [invalid, setInvalid] = useState(false)
  const [booting, setBooting] = useState(true)

  const [selected, setSelected] = useState('')
  const [schema, setSchema] = useState<TemplateSchema | null>(null)
  const [values, setValues] = useState<FormState>({})
  // Live structure diagram gallery (same views as the generator), plus the
  // Caltrans standard-plan picker for templates that have one.
  const [views, setViews] = useState<DiagramView[]>([])
  const [viewIdx, setViewIdx] = useState(0)
  const [stdTable, setStdTable] = useState<StandardTable | null>(null)
  const [showTable, setShowTable] = useState(false)
  const [contact, setContact] = useState<OrderContact>(EMPTY_CONTACT)
  const [project, setProject] = useState('')
  const [neededBy, setNeededBy] = useState('')
  const [caltransYear, setCaltransYear] = useState('')
  const [notes, setNotes] = useState('')
  const [attached, setAttached] = useState<{ name: string; size: number; data: string }[]>([])
  const [fileError, setFileError] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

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
        setGuidance(info.guidance ?? {})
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

  // Caltrans standard-plan picker: same behavior as the generator — when a
  // template has a table, it auto-opens (the table IS the primary way to fill
  // those templates); closing it doesn't re-pop, the button reopens it.
  useEffect(() => {
    setStdTable(null)
    setShowTable(false)
    if (!selected) return
    fetchStandardTable(selected)
      .then((tbl) => {
        setStdTable(tbl)
        if (tbl) setShowTable(true)
      })
      .catch(() => setStdTable(null))
  }, [selected])

  // Live diagram: re-render shortly after any input changes (debounced), so
  // the contractor sees the structure as they type dimensions.
  useEffect(() => {
    if (!selected || !schema || invalid) return
    const handle = setTimeout(() => {
      fetchOrderFormDiagram(token, selected, values)
        .then((v) => { setViews(v); setViewIdx((i) => Math.min(i, Math.max(0, v.length - 1))) })
        .catch((err) => {
          if (err instanceof DiagramSuperseded) return
          setViews([]); setViewIdx(0)
        })
    }, 400)
    return () => clearTimeout(handle)
  }, [token, selected, schema, values, invalid])

  function onFieldChange(name: string, value: FormValue) {
    setValues((v) => ({ ...v, [name]: value }))
  }

  function onPickStandard(fills: Record<string, string>) {
    setValues((v) => ({ ...v, ...fills }))
    setShowTable(false)
  }

  const canSend =
    !sending && !!schema && contact.name.trim() !== '' &&
    (contact.email.trim() !== '' || contact.phone.trim() !== '')

  // Validate + read PDFs picked in the file dialog. Rejects are reported and
  // skipped; accepted files show as removable chips until submit.
  async function onPickFiles(list: FileList | null) {
    if (!list) return
    setFileError(null)
    const problems: string[] = []
    const next = [...attached]
    for (const file of Array.from(list)) {
      if (next.length >= MAX_FILES) {
        problems.push(`At most ${MAX_FILES} PDFs per order.`)
        break
      }
      const isPdf = file.type === 'application/pdf' || /\.pdf$/i.test(file.name)
      if (!isPdf) {
        problems.push(`${file.name}: only PDFs can be attached.`)
        continue
      }
      if (file.size > MAX_FILE_MB * 1024 * 1024) {
        problems.push(`${file.name}: too large (max ${MAX_FILE_MB} MB).`)
        continue
      }
      if (next.some((f) => f.name === file.name && f.size === file.size)) continue
      try {
        next.push({ name: file.name, size: file.size, data: await readAsDataUrl(file) })
      } catch {
        problems.push(`${file.name}: could not read the file.`)
      }
    }
    setAttached(next)
    if (problems.length) setFileError(problems.join(' '))
    if (fileInput.current) fileInput.current.value = ''
  }

  async function onSubmit() {
    if (!canSend) return
    setSending(true)
    setError(null)
    try {
      const files: OrderFileIn[] = attached.map((f) => ({ name: f.name, data: f.data }))
      await submitOrder(token, selected, values, contact, project, notes,
        neededBy, caltransYear, files)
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
            setNeededBy('')
            setCaltransYear('')
            setAttached([])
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

        {stdTable && (
          <button className="btn-stdtable" onClick={() => setShowTable(true)}>
            ▦ Select from {stdTable.title.split('—')[0].trim()} table
          </button>
        )}

        {views.length > 0 && (() => {
          const idx = Math.min(viewIdx, views.length - 1)
          const view = views[idx]
          const multi = views.length > 1
          const go = (d: number) => setViewIdx((idx + d + views.length) % views.length)
          return (
            <div className="diagram-wrap order-diagram">
              <div className="diagram-stage">
                <img className="diagram-img" src={view.image} alt={`${selected} ${view.name}`} />
              </div>
              {/* Same caption-row pager as the generator, so the two read alike. */}
              <div className="diagram-caption">
                {multi && (
                  <button className="diagram-flag diagram-flag-prev" onClick={() => go(-1)}
                    aria-label="Previous view" title="Previous view">‹</button>
                )}
                <span className="diagram-view-name">{view.name}</span>
                {multi && (
                  <span className="diagram-dots">
                    {views.map((v, i) => (
                      <button key={v.name} className={'diagram-dot' + (i === idx ? ' is-active' : '')}
                        onClick={() => setViewIdx(i)} aria-label={v.name} title={v.name} />
                    ))}
                  </span>
                )}
                {multi && (
                  <button className="diagram-flag diagram-flag-next" onClick={() => go(1)}
                    aria-label="Next view" title="Next view">›</button>
                )}
              </div>
            </div>
          )
        })()}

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
          <div className="field">
            <label>Needed by</label>
            <input className="field-input" type="date" value={neededBy}
              onChange={(e) => setNeededBy(e.target.value)} />
          </div>
          <div className="field">
            <label>Caltrans Standard Plans year</label>
            <input className="field-input" type="text" inputMode="numeric"
              placeholder="e.g. 2025 (from your plan set)" maxLength={4}
              value={caltransYear}
              onChange={(e) => setCaltransYear(e.target.value.replace(/\D/g, ''))} />
          </div>
        </div>
        <div className="field order-notes">
          <label>Notes for the detailer</label>
          <textarea className="field-input" rows={3} value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Anything unusual: schedule, delivery, plan sheet references…" />
        </div>

        {(() => {
          const g = guidance[selected]
          if (!g || (!g.questions?.length && !g.tips?.length)) return null
          return (
            <div className="order-guidance">
              {(g.questions?.length ?? 0) > 0 && (
                <>
                  <div className="order-guidance-title">
                    Please answer these in your notes above:
                  </div>
                  <ul>
                    {g.questions!.map((q) => <li key={q}>{q}</li>)}
                  </ul>
                </>
              )}
              {(g.tips?.length ?? 0) > 0 && (
                <>
                  <div className="order-guidance-title">Good to know:</div>
                  <ul>
                    {g.tips!.map((t) => <li key={t}>{t}</li>)}
                  </ul>
                </>
              )}
            </div>
          )
        })()}

        <label className="control-label">Plan sheets (optional)</label>
        <p className="order-muted order-fineprint">
          Attach the relevant plan or detail sheets as PDFs (up to {MAX_FILES} files,
          {' '}{MAX_FILE_MB} MB each).
        </p>
        <input ref={fileInput} type="file" accept="application/pdf,.pdf" multiple
          style={{ display: 'none' }} onChange={(e) => onPickFiles(e.target.files)} />
        <div className="order-files">
          {attached.map((f) => (
            <span key={`${f.name}-${f.size}`} className="order-file-chip">
              <span className="order-file-name" title={f.name}>{f.name}</span>
              <span className="order-file-size">{fmtSize(f.size)}</span>
              <button className="order-file-remove" aria-label={`Remove ${f.name}`}
                onClick={() => setAttached(attached.filter((x) => x !== f))}>×</button>
            </span>
          ))}
          {attached.length < MAX_FILES && (
            <button className="order-file-add" onClick={() => fileInput.current?.click()}>
              + Attach PDF
            </button>
          )}
        </div>
        {fileError && <div className="alert warn">{fileError}</div>}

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

      {showTable && stdTable && (
        <StandardTablePicker table={stdTable} onPick={onPickStandard}
          onClose={() => setShowTable(false)} />
      )}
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
