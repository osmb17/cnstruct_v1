import { useEffect, useMemo, useState } from 'react'
import {
  downloadCutPlanTags, fetchCutPlanFromTags, fetchTemplateSchema, fetchTemplatesReady, generateBarlist,
} from '../../api'
import type { CutPlan } from '../../types'
import { seedFormValues } from '../../lib/formSeed'
import CutPlanPanel from '../../components/CutPlanPanel'
import CutStation from './CutStation'
import { buildStation, checkParity, tagsFromBars, type StationTag } from './model'
// Production panel styles live in App.css; loaded here only so the untouched
// production component renders as it does in the app.
import '../../App.css'
import './cutStation.css'

// EXPERIMENT: production Cut Plan vs the cut station, side by side, on ONE
// plan object. The data path is the app's own: a structure's schedule at its
// default inputs becomes the tags a detailer would type into Cut Plan mode,
// /api/cut-plan/tags optimises them exactly as production does, and both
// panes render the same response. Nothing here is a second engine.
//
// Reached only at /experiments/cut-plan on the dev server (see main.tsx).

type View = 'side' | 'prod' | 'exp'
const DEFAULT_TEMPLATE = 'G2 Inlet'

export default function CutPlanExperimentPage() {
  const [templates, setTemplates] = useState<string[]>([])
  const [template, setTemplate] = useState(DEFAULT_TEMPLATE)
  const [stockFt, setStockFt] = useState('60')
  const [view, setView] = useState<View>('side')
  const [tags, setTags] = useState<StationTag[]>([])
  const [plan, setPlan] = useState<CutPlan | null>(null)
  const [status, setStatus] = useState('Loading structures…')
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    fetchTemplatesReady()
      .then((t) => { setTemplates(t); if (!t.includes(DEFAULT_TEMPLATE) && t.length) setTemplate(t[0]) })
      .catch((e) => setError(`Cannot reach the API: ${(e as Error).message}`))
  }, [])

  // Structure → schedule → tags → plan. Re-runs when the source changes.
  useEffect(() => {
    if (!template || !templates.length) return
    let cancelled = false
    ;(async () => {
      try {
        const schema = await fetchTemplateSchema(template)
        if (cancelled) return
        setPlan(null)
        setError(null)
        setStatus(`Generating ${template} at its default inputs…`)
        const res = await generateBarlist(template, seedFormValues(schema.inputs))
        const t = tagsFromBars(res.bars)
        if (cancelled) return
        setTags(t)
        setStatus(`Optimising ${t.length} tags into ${stockFt}′ stock…`)
        const p = await fetchCutPlanFromTags(t, { stockLenFt: parseFloat(stockFt) || 60, kerfIn: 0 })
        if (cancelled) return
        setPlan(p)
        setStatus('')
      } catch (e) {
        if (!cancelled) setError((e as Error).message)
      }
    })()
    return () => { cancelled = true }
  }, [template, templates, stockFt])

  const parity = useMemo(() => (plan ? checkParity(buildStation(plan, tags)) : null), [plan, tags])

  async function onExport() {
    setExporting(true)
    try { await downloadCutPlanTags(tags, { stockLenFt: parseFloat(stockFt) || 60, kerfIn: 0 }) }
    catch (e) { setError(`Export failed: ${(e as Error).message}`) }
    finally { setExporting(false) }
  }

  return (
    <div className="cutx-page">
      <div className="cutx-page-bar">
        <span className="logo">CNSTRUCT</span>
        <span className="cutx-page-tag">Cut plan experiment</span>
        <label>
          Structure
          <select value={template} onChange={(e) => setTemplate(e.target.value)}>
            {templates.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label>
          Stock ft
          <input value={stockFt} onChange={(e) => setStockFt(e.target.value)} inputMode="numeric" />
        </label>
        <span style={{ color: 'var(--cn-ink-muted)' }}>
          {tags.length ? `${tags.length} tags from the ${template} schedule` : ''}
        </span>
        <div className="cutx-views" role="tablist" aria-label="View">
          {([['prod', 'Production'], ['side', 'Side by side'], ['exp', 'Experiment']] as [View, string][]).map(([v, l]) => (
            <button key={v} type="button" role="tab" aria-selected={view === v}
                    className={view === v ? 'is-active' : ''} onClick={() => setView(v)}>{l}</button>
          ))}
        </div>
      </div>

      {error && <div className="cutx-page-error">{error}</div>}
      {!plan && !error && <div className="cutx-page-status">{status}</div>}

      {plan && (
        <>
          <div className={'cutx-compare' + (view === 'side' ? ' is-side' : '')}>
            {view !== 'exp' && (
              <div>
                <p className="cutx-pane-label">Production Cut Plan (unchanged component)</p>
                <div className="cutx-prod cuts-view">
                  <CutPlanPanel plan={plan} onClose={() => {}} onExport={onExport} exporting={exporting} />
                </div>
              </div>
            )}
            {view !== 'prod' && (
              <div>
                <p className="cutx-pane-label">Experimental cut station</p>
                <CutStation plan={plan} tags={tags} jobLabel={template} onExport={onExport} exporting={exporting} />
              </div>
            )}
          </div>
          {parity && (
            <div className={'cutx-parity' + (parity.ok ? '' : ' is-bad')}>
              Parity {parity.ok ? 'OK' : 'FAILED'}: {parity.lines.join(' · ')}
            </div>
          )}
        </>
      )}
    </div>
  )
}
