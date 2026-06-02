import { useEffect, useMemo, useState } from 'react'
import { fetchTemplatesReady, fetchTemplateSchema, generateBarlist, fetchDiagram, downloadExport } from './api'
import type { ExportFormat } from './api'
import type { FormState, FormValue, GenerateResult, TemplateSchema } from './types'
import DynamicForm from './components/DynamicForm'
import { TEMPLATE_LAYOUTS } from './templateLayouts'
import BarlistTable from './components/BarlistTable'
import ReasoningLog from './components/ReasoningLog'
import './App.css'

export default function App() {
  const [templates, setTemplates] = useState<string[]>([])
  const [selected, setSelected] = useState<string>('')
  const [schema, setSchema] = useState<TemplateSchema | null>(null)
  const [values, setValues] = useState<FormState>({})
  const [result, setResult] = useState<GenerateResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [diagram, setDiagram] = useState<string | null>(null)
  const [exporting, setExporting] = useState<ExportFormat | null>(null)
  const [booting, setBooting] = useState(true)

  // Job info (cosmetic header fields, not sent to the engine yet)
  const [job, setJob] = useState({ detailer: '', project: '', jobNo: '' })

  // Load template list once (retries while the sidecar boots).
  useEffect(() => {
    fetchTemplatesReady()
      .then((t) => {
        setTemplates(t)
        if (t.length) setSelected(t[0])
      })
      .catch((e) => setError(`Cannot reach the calculation engine: ${e.message}`))
      .finally(() => setBooting(false))
  }, [])

  // Load schema + seed defaults whenever the template changes.
  useEffect(() => {
    if (!selected) return
    setResult(null)
    setError(null)
    fetchTemplateSchema(selected)
      .then((s) => {
        setSchema(s)
        const seeded: FormState = {}
        for (const f of s.inputs) {
          const isBool = f.dtype === 'bool' || (f.dtype === 'float' && f.min === 0 && f.max === 1)
          seeded[f.name] = isBool ? Boolean(f.default) : ((f.default ?? '') as FormValue)
        }
        setValues(seeded)
      })
      .catch((e) => setError(e.message))
  }, [selected])

  // Live structure diagram: re-render shortly after the template or any input
  // changes (debounced so we don't hit the API on every keystroke).
  useEffect(() => {
    if (!selected || !schema) return
    const handle = setTimeout(() => {
      fetchDiagram(selected, values)
        .then(setDiagram)
        .catch(() => setDiagram(null))
    }, 350)
    return () => clearTimeout(handle)
  }, [selected, schema, values])

  function onFieldChange(name: string, value: FormValue) {
    setValues((v) => ({ ...v, [name]: value }))
  }

  async function onGenerate() {
    if (!selected) return
    setLoading(true)
    setError(null)
    try {
      const res = await generateBarlist(selected, values)
      setResult(res)
    } catch (e) {
      setError((e as Error).message)
      setResult(null)
    } finally {
      setLoading(false)
    }
  }

  async function onExport(format: ExportFormat) {
    if (!selected) return
    setExporting(format)
    setError(null)
    try {
      const jobInfo: Record<string, string> = {
        Project: job.project,
        'Job #': job.jobNo,
        Detailer: job.detailer,
      }
      await downloadExport(format, selected, values, jobInfo)
    } catch (e) {
      setError(`Export failed: ${(e as Error).message}`)
    } finally {
      setExporting(null)
    }
  }

  const summary = useMemo(() => {
    if (!result) return null
    return [
      { label: 'Mark Types', value: result.mark_count },
      { label: 'Total Bars', value: result.total_bars },
      { label: 'Weight', value: `${result.total_weight_lb.toLocaleString()} lb` },
    ]
  }, [result])

  return (
    <div className="app">
      <header className="topbar">
        <span className="logo">CNSTRUCT</span>
        <span className="title">Rebar Detail Generator</span>
        <span className="badge">Vista Steel · desktop preview</span>
      </header>

      <div className="layout">
        {/* ── Left: inputs ─────────────────────────────────────── */}
        <aside className="panel inputs">
          <label className="control-label">Structure Type</label>
          <select
            className="template-select"
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            {templates.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>

          <div className="job-row">
            <input placeholder="Detailer" value={job.detailer}
              onChange={(e) => setJob({ ...job, detailer: e.target.value })} />
            <input placeholder="Project" value={job.project}
              onChange={(e) => setJob({ ...job, project: e.target.value })} />
            <input placeholder="Job #" value={job.jobNo}
              onChange={(e) => setJob({ ...job, jobNo: e.target.value })} />
          </div>

          {schema && (
            <DynamicForm fields={schema.inputs} values={values} onChange={onFieldChange}
              layout={selected ? TEMPLATE_LAYOUTS[selected] : undefined} />
          )}

          <button className="btn-generate" onClick={onGenerate} disabled={loading || !schema}>
            {loading ? 'Generating…' : 'Generate Barlist'}
          </button>
        </aside>

        {/* ── Right: results ───────────────────────────────────── */}
        <main className="panel results">
          {booting && !error && (
            <div className="placeholder">
              <div className="placeholder-icon">▦</div>
              <p>Starting the calculation engine…</p>
              <p className="diagram-hint">First launch can take up to a minute.</p>
            </div>
          )}

          {error && <div className="alert error">{error}</div>}

          {diagram && (
            <div className="diagram-wrap">
              <img className="diagram-img" src={diagram} alt={`${selected} diagram`} />
            </div>
          )}

          {result && summary && (
            <>
              <div className="summary-cards">
                {summary.map((s) => (
                  <div key={s.label} className="card">
                    <div className="card-label">{s.label}</div>
                    <div className="card-value">{s.value}</div>
                  </div>
                ))}
              </div>

              <div className="export-bar">
                <button
                  className="btn-export"
                  onClick={() => onExport('csv')}
                  disabled={exporting !== null}
                >
                  {exporting === 'csv' ? 'Exporting…' : 'Export CSV'}
                </button>
                <button
                  className="btn-export"
                  onClick={() => onExport('xlsx')}
                  disabled={exporting !== null}
                >
                  {exporting === 'xlsx' ? 'Exporting…' : 'Export Excel'}
                </button>
                <button
                  className="btn-export"
                  onClick={() => onExport('xml')}
                  disabled={exporting !== null}
                >
                  {exporting === 'xml' ? 'Exporting…' : 'Export XML'}
                </button>
                <button
                  className="btn-export"
                  onClick={() => onExport('pdf')}
                  disabled={exporting !== null}
                >
                  {exporting === 'pdf' ? 'Exporting…' : 'Export PDF'}
                </button>
              </div>

              {result.warnings.length > 0 && (
                <div className="alert warn">
                  {result.warnings.map((w, i) => <div key={i}>⚠ {w}</div>)}
                </div>
              )}

              <BarlistTable bars={result.bars} />
              <ReasoningLog log={result.log} />
            </>
          )}

          {!result && !error && !diagram && !booting && (
            <div className="placeholder">
              <div className="placeholder-icon">▦</div>
              <p>Pick a structure, enter dimensions, and generate a barlist.</p>
            </div>
          )}

          {!result && !error && diagram && (
            <p className="diagram-hint">Adjust dimensions above, then generate the barlist.</p>
          )}
        </main>
      </div>
    </div>
  )
}
