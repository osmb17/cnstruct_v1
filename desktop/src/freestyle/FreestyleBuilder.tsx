// Bar Entry (Vista staff): type bars, watch the barlist form.
//
// Left: the job, the bar being entered (with its live drawing) and the table
// of bars. Right: the finished barlist, page for page as it will print. Both
// read barModel.ts and layout.ts, so there is one source for every number and
// every line. Nothing here contacts a customer or sends anything to Pinnacle.
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  type Bar, type BarlistDoc, type EvaluatedBar, type JobInfo, JOB_REQUIRED, SHAPES, STATUS_LABEL,
  UNIT_STATE_LABEL, bendCode, bendTag, blankBar, barCodeOptions, barCodeSuggestions, canApprove, codeConfirmed, emptyDoc, isUntouched, unitState, evaluateBar, formatFeetInches, formatShop, formatWeight,
  jobReady, markConflicts, newId, printedDimsText, resolveBendType, shapeLabel,
  withJobFields,
} from './barModel'
import { drawBar } from './barDrawing'
import { PAGE, layoutDocument } from './layout'
import { downloadCsv, downloadPdf } from './exportJob'
import { PageSvg, Prims } from './PrimSvg'
import {
  type Job, type JobSummary, addRevision, createJob, deleteJob, getJob, getRevision, listJobs, saveJob,
} from './freestyleApi'
import QuickGrid from './QuickGrid'
import BendChart from './BendChart'
import AddressField from './AddressField'
import './freestyle.css'

const CODE_OPTIONS = barCodeOptions()
const JOB_LABEL: Record<keyof JobInfo, string> = {
  customer: 'Customer', job_name: 'Job name', job_number: 'Job number', ship_to: 'Ship-to address',
  reference: 'Customer / billing reference', date: 'Date', detailer: 'Detailer', notes: 'Notes',
}
// The local calendar date: toISOString is UTC, which is already tomorrow on a California evening.
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }
// Saved jobs record the account id; show a person's name, never a raw id.
const editedBy = (who: string) => (/^user_[A-Za-z0-9]+$/.test(who.trim()) ? '' : who.trim())
const errText = (e: unknown) => (e instanceof Error ? e.message : String(e))

type Meta = Pick<Job, 'id' | 'version' | 'status' | 'updated_at' | 'updated_by' | 'revisions'>
const metaOf = (j: Job): Meta => ({
  id: j.id, version: j.version, status: j.status, updated_at: j.updated_at, updated_by: j.updated_by, revisions: j.revisions,
})

// ── the bar being entered ────────────────────────────────────────────────────
function BarEntry({ e, doc, onChange, onCommit, focusKey, index, count, onStep }: {
  e: EvaluatedBar; doc: BarlistDoc; onChange: (patch: Partial<Bar>) => void; onCommit: () => void; focusKey: number
  index: number; count: number; onStep: (by: number) => void
}) {
  const bar = e.bar
  const codeRef = useRef<HTMLSelectElement>(null)
  useEffect(() => { codeRef.current?.focus() }, [bar.id, focusKey])
  const issue = (field: string) => e.issues.find((i) => i.field === field)
  const show = (field: string, touched: boolean) => {
    const i = issue(field)
    return i && (touched || i.severity === 'review') ? <span className={`fs-msg fs-${i.severity}`}>{i.message}</span> : null
  }
  const structureName = doc.structures.find((s) => s.id === bar.structureId)?.name ?? ''
  const structRef = useRef<HTMLInputElement>(null)
  const typedStructure = () => (structRef.current?.value ?? structureName).trim()
  const bendRef = useRef<HTMLInputElement>(null)
  const [bendDraft, setBendDraft] = useState<string | null>(null)
  const [chart, setChart] = useState(false)
  useEffect(() => { setBendDraft(null) }, [bar.id])
  const drawing = useMemo(() => drawBar(e, { x: 24, y: 16, w: 512, h: 196 }, 21, { hints: true }), [e])
  const weightText = e.weight === null ? 'pending'
    : `${formatWeight(e.weight)} lb${e.weightFinal ? '' : ' (estimate, needs review)'}`

  return (
    <form className="fs-entry" aria-label="Bar entry" onSubmit={(ev) => {
      ev.preventDefault()
      // Enter can arrive while the structure box still has focus: keep what was typed.
      if (typedStructure() !== structureName) onChange({ structureId: `name:${typedStructure()}` })
      onCommit()
    }}>
      <div className="fs-stage">
        <div className="fs-stage-top">
          <span className="fs-stage-id">
            {e.size !== null ? `#${e.size}` : 'Bar'}{e.grade !== null ? ` Gr ${e.grade}` : ''} · {e.bendType ? `${bendTag(e.bendType)} · ` : ''}{e.spec.name}
          </span>
          <span className="fs-stage-nav">
            <button type="button" aria-label="Previous bar" disabled={index <= 0} onClick={() => onStep(-1)}>‹</button>
            <span>Bar {index + 1} of {count}</span>
            <button type="button" aria-label="Next bar" disabled={index >= count - 1} onClick={() => onStep(1)}>›</button>
          </span>
          <span className={`fs-status fs-st-${e.status}`} data-testid="fs-entry-status">{STATUS_LABEL[e.status]}</span>
        </div>
        <svg className="fs-live" viewBox="0 0 560 230" role="img" aria-label="Live bar drawing">
          <Prims prims={drawing} />
        </svg>
        <div className="fs-stage-foot">
          <span><i>Cut</i> <b>{e.cut16 !== null ? formatFeetInches(e.cut16) : '-'}</b>
            {e.spec.bends !== null && e.deduction16 ? <em>less {e.deduction16 / 16}" bend deduction</em> : null}
            {e.cutPending && e.cutPlain16 !== null ? (
              <em className="fs-pending" data-testid="fs-cut-pending">or {formatFeetInches(e.cutPlain16)} as the plain sum: not confirmed</em>
            ) : null}
            {e.cutSource === 'manual' ? <em>entered by hand</em> : null}</span>
          <span className="fs-stage-weight"><i>Weight</i> <b data-testid="fs-weight">{weightText}</b>
            {e.unitWeight !== null && e.weightEach !== null && <em>{e.unitWeight} lb/ft · {formatWeight(e.weightEach)} lb each</em>}</span>
        </div>
      </div>
      <div className="fs-fields">
        <label className="fs-f fs-w1">
          <span>Bar code</span>
          {/* Every code by name (owner 2026-11-25); a code typed earlier stays selectable. */}
          <select ref={codeRef} value={bar.code} aria-invalid={!!issue('code') && !!bar.code}
            onChange={(ev) => onChange({ code: ev.target.value })}>
            <option value="">Pick a bar...</option>
            {bar.code && !CODE_OPTIONS.some((o) => o.value === bar.code) && <option value={bar.code}>{bar.code} (as typed)</option>}
            {CODE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
          {show('code', !!bar.code)}
        </label>
        <label className="fs-f fs-w1">
          <span>Operation</span>
          <select value={bar.operation} onChange={(ev) => {
            const operation = ev.target.value as Bar['operation']
            onChange({ operation, shape: operation === 'shear' ? 'straight' : bar.shape === 'straight' ? 'U' : bar.shape })
          }}>
            <option value="shear">Shear (straight)</option>
            <option value="bend">Bend</option>
          </select>
        </label>
        <label className="fs-f fs-w1">
          <span>Quantity</span>
          <input value={bar.qty} inputMode="numeric" placeholder="0" aria-invalid={!!issue('qty') && !!bar.qty}
            onChange={(ev) => onChange({ qty: ev.target.value })} />
          {show('qty', !!bar.qty)}
        </label>
        {bar.operation === 'bend' && (
          <div className="fs-f fs-w2 fs-bendfield">
            <label htmlFor={`fs-bend-${bar.id}`}>Bend type</label>
            {/* Type the bend number (Dane 2026-12-01) or pick it from the chart. Every
                Standards type is here; only L and U have a cut Bar Entry calculates. */}
            <span className="fs-bendrow">
              <input id={`fs-bend-${bar.id}`} ref={bendRef} value={bendDraft ?? bendCode(e.spec.id)} autoComplete="off" spellCheck={false}
                placeholder="13, T1, L, U" aria-invalid={bendDraft !== null && !resolveBendType(bendDraft)}
                onChange={(ev) => {
                  const v = ev.target.value
                  setBendDraft(v)
                  const id = resolveBendType(v)
                  if (id && id !== e.spec.id) onChange({ shape: id })
                }}
                onBlur={() => setBendDraft(null)}
                onKeyDown={(ev) => { if (ev.key === 'F2') { ev.preventDefault(); setChart(true) } }} />
              <button type="button" className="fs-btn" onClick={() => setChart(true)}>Bend chart</button>
            </span>
            {bendDraft !== null && bendDraft.trim() && !resolveBendType(bendDraft)
              ? <span className="fs-msg fs-error">"{bendDraft.trim()}" is not a bend type. Type a chart number (13, T1, S6) or open the Bend chart.</span>
              : <span className="fs-msg" data-testid="fs-bend-name">{SHAPES[e.spec.id] ? e.spec.name : `${bar.shape} (not in Bar Entry)`}</span>}
            {issue('shape')?.severity === 'error' && <span className="fs-msg fs-error">{issue('shape')?.message}</span>}
          </div>
        )}
        {e.spec.dims.map((d) => (
          <label key={d.key} className="fs-f fs-w1">
            <span>{bar.operation === 'shear' ? 'Shear length' : d.label}</span>
            <input value={bar.dims[d.key] ?? ''} placeholder={d.hint} autoComplete="off"
              aria-invalid={!!issue(`dim.${d.key}`) && !!bar.dims[d.key]}
              onChange={(ev) => onChange({ dims: { ...bar.dims, [d.key]: ev.target.value } })} />
            {show(`dim.${d.key}`, !!bar.dims[d.key])}
          </label>
        ))}
        {e.spec.bends === null && (
          <label className="fs-f fs-w1">
            <span>Cut length (by hand)</span>
            <input value={bar.manualCut} placeholder="8-0" onChange={(ev) => onChange({ manualCut: ev.target.value })} />
            {show('cut', !!bar.manualCut)}
          </label>
        )}
        <label className="fs-f fs-w1">
          <span>Unit</span>
          <input value={bar.unit ?? ''} list="fs-units" placeholder="DI-3" autoComplete="off"
            onChange={(ev) => onChange({ unit: ev.target.value })} />
        </label>
        <label className="fs-f fs-w2">
          <span>Structure</span>
          <input key={`${bar.id}:${structureName}`} ref={structRef} defaultValue={structureName} list="fs-structs"
            placeholder="Footings, Walls ... (optional)"
            onBlur={() => { if (typedStructure() !== structureName) onChange({ structureId: `name:${typedStructure()}` }) }} />
        </label>
        <label className="fs-f fs-w3">
          <span>Description / placement</span>
          <input value={bar.description} placeholder="Verts, @12oc long. wall ..."
            onChange={(ev) => onChange({ description: ev.target.value })} />
        </label>
        <label className="fs-f fs-w1">
          <span>Mark (optional)</span>
          <input value={bar.mark} onChange={(ev) => onChange({ mark: ev.target.value })} />
        </label>
      </div>
      {(() => {
        // One line says what state the bar is in; the reasons open on request,
        // so they never push the entry fields around.
        const reviews = e.issues.filter((i) => i.severity === 'review')
        const codeNote = e.size !== null && !codeConfirmed(bar.code)
        const cutError = e.issues.find((i) => i.field === 'cut' && i.severity === 'error')
        return (
          <>
            {cutError && <span className="fs-msg fs-error">{cutError.message}</span>}
            <details className="fs-why" data-testid="fs-why">
              <summary>
                {reviews.length > 0
                  ? <><b className="fs-why-flag">Needs review</b> {e.cutPending ? 'Cut length not confirmed: two possible lengths shown above.' : 'Not approvable yet.'} <u>Why</u></>
                  : <>How this bar is calculated{codeNote ? ' · code catalog pending' : ''} <u>Details</u></>}
              </summary>
              {reviews.map((i) => <p key={i.field + i.message} className="fs-msg fs-review">{i.message}</p>)}
              {codeNote && (
                <p className="fs-msg" data-testid="fs-code-note">Code {bar.code.trim()} is read as #{e.size} Grade {e.grade}. Only 3-60 is confirmed so far; the rest of the shop's code catalog is pending.</p>
              )}
              {e.printed.some((p) => p.letter !== p.key) && (
                <p className="fs-msg" data-testid="fs-prints-as">Prints as {bendTag(e.bendType)}: {printedDimsText(e, ', ')}.</p>
              )}
              <p className="fs-msg">{e.spec.note}</p>
            </details>
          </>
        )
      })()}
      <div className="fs-entry-actions">
        {/* Approving for fabrication is done once the list is finished, on Preview barlist
            (Dane 2026-12-01: no fabrication button while entering). */}
        <span className="fs-approve fs-muted">{e.status === 'approved' ? 'Approved' : 'Approve on Preview barlist when the list is done.'}</span>
        <button type="submit" className="fs-primary" disabled={e.status === 'incomplete' || e.status === 'draft'}>
          Add next bar (Enter)
        </button>
      </div>
      <p className="fs-keys"><kbd>5.6</kbd> = 5'-6" (feet.inches; 5-6, 5'-6" and 6" work too) <kbd>F2</kbd> bend chart <kbd>Enter</kbd> next bar <kbd>Ctrl/⌘ D</kbd> duplicate <kbd>Alt ↑ ↓</kbd> previous / next bar (or ↑ ↓ in the table, Enter to edit) <kbd>Ctrl/⌘ Z</kbd> undo</p>
      {chart && (
        <BendChart current={e.spec.id} onClose={() => { setChart(false); bendRef.current?.focus() }}
          onPick={(id) => { onChange({ shape: id }); setBendDraft(null); setChart(false); bendRef.current?.focus() }} />
      )}
      <datalist id="fs-codes">{barCodeSuggestions().map((c) => <option key={c} value={c} />)}</datalist>
      <datalist id="fs-units">{[...new Set(doc.bars.map((b) => (b.unit ?? '').trim()).filter(Boolean))].map((u) => <option key={u} value={u} />)}</datalist>
      <datalist id="fs-structs">{doc.structures.map((s) => <option key={s.id} value={s.name} />)}</datalist>
    </form>
  )
}

// ── workspace ────────────────────────────────────────────────────────────────
export default function FreestyleBuilder({ onClose, userName, openJobId, embedded = false }: {
  onClose: () => void; userName?: string
  /** Shown as a tool tab under the CNSTRUCT bar: the bar's tabs do the
   *  navigating, so the overlay's own logo and Close step aside. */
  embedded?: boolean
  /** Open this saved job straight away (e.g. one the unit list just created). */
  openJobId?: string | null
}) {
  const [jobs, setJobs] = useState<JobSummary[] | null>(null)
  const [ed, setEd] = useState<{ doc: BarlistDoc; undo: BarlistDoc[]; redo: BarlistDoc[] } | null>(null)
  const doc = ed?.doc ?? null
  const [meta, setMeta] = useState<Meta | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [focusKey, setFocusKey] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [saveState, setSaveState] = useState<'saved' | 'dirty' | 'saving' | 'error'>('saved')
  const [editJob, setEditJob] = useState(false)
  const [zoom, setZoom] = useState(0)                       // 0 = fit the panel; 1 = print size
  const [summary, setSummary] = useState(false)
  const [unitPages, setUnitPages] = useState(true)
  const [onlyUnit, setOnlyUnit] = useState<string | null>(null)   // print one unit by itself
  const unitSnapshots = useRef<string[]>([])                       // units approved since the last save
  // One screen at a time (owner 2026-11-25: "take out the right view"):
  // enter bars full width, switch to the print preview when you want it.
  const [pane, setPane] = useState<'edit' | 'preview'>('edit')
  // Keyboard (the Pinnacle-style screen) or the full form for one bar. Remembered per browser.
  const [mode, setModeState] = useState<'keyboard' | 'form'>(() => {
    try { return localStorage.getItem('cnstruct.barEntry.mode') === 'form' ? 'form' : 'keyboard' } catch { return 'keyboard' }
  })
  const setMode = (m: 'keyboard' | 'form') => { setModeState(m); try { localStorage.setItem('cnstruct.barEntry.mode', m) } catch { /* not kept */ } }
  const [viewing, setViewing] = useState<{ rev: number; doc: BarlistDoc } | null>(null)
  const metaRef = useRef<Meta | null>(null)
  useEffect(() => { metaRef.current = meta }, [meta])
  const saving = useRef(false)

  const refresh = useCallback(() => { listJobs().then(setJobs).catch((e) => setError(errText(e))) }, [])
  useEffect(() => { refresh() }, [refresh])

  /** Every edit goes through here: one undo step, and the job is marked unsaved. */
  const setDoc = useCallback((next: BarlistDoc | ((d: BarlistDoc) => BarlistDoc)) => {
    setEd((cur) => {
      if (!cur) return cur
      const value = typeof next === 'function' ? next(cur.doc) : next
      return value === cur.doc ? cur : { doc: value, undo: [...cur.undo.slice(-99), cur.doc], redo: [] }
    })
    setSaveState('dirty')
  }, [])

  // Autosave: a short pause after the last edit, once the job has its four required fields.
  useEffect(() => {
    if (!doc || saveState !== 'dirty' || !jobReady(doc.job) || viewing) return
    const t = setTimeout(async () => {
      if (saving.current) return
      saving.current = true
      setSaveState('saving')
      try {
        const m = metaRef.current
        let saved = m ? await saveJob(m.id, doc, m.version) : await createJob(doc)
        // A unit approved in this edit gets its own immutable snapshot of the job as
        // approved, so its fabrication sheet can be recovered whatever changes later.
        for (const unit of unitSnapshots.current.splice(0)) saved = await addRevision(saved.id, 'unit_approved', saved.version, unit)
        setMeta(metaOf(saved))
        setSaveState((s) => (s === 'saving' ? 'saved' : s))
        setError(null)
      } catch (e) {
        setSaveState('error'); setError(errText(e))
      } finally { saving.current = false }
    }, 900)
    return () => clearTimeout(t)
  }, [doc, saveState, viewing])

  const shown = viewing?.doc ?? doc
  const layout = useMemo(() => (shown ? layoutDocument(shown, { summary, unitPages, onlyUnit }) : null), [shown, summary, unitPages, onlyUnit])
  const evals = useMemo(() => (doc ? doc.bars.map((b) => evaluateBar(b)) : []), [doc])
  const shownUnits = useMemo(() => [...new Set((shown?.bars ?? []).map((b) => (b.unit ?? '').trim()).filter(Boolean))], [shown])
  const conflicts = useMemo(() => markConflicts(evals), [evals])
  const current = evals.find((e) => e.bar.id === selected) ?? null
  // The table lists bars the way the sheet prints them: by structure, in the
  // structures' order, then anything ungrouped.
  const groups = useMemo(() => {
    if (!doc) return []
    const known = new Set(doc.structures.map((s) => s.id))
    const key = (e: EvaluatedBar) => (e.bar.structureId && known.has(e.bar.structureId) ? e.bar.structureId : null)
    const unitOf = (e: EvaluatedBar) => (e.bar.unit ?? '').trim()
    const unitNames = [...new Set(evals.map(unitOf))]
    const hasUnits = unitNames.some(Boolean)
    return unitNames.flatMap((unit) => {
      const inUnit = evals.filter((e) => unitOf(e) === unit)
      return [...doc.structures.map((s) => ({ id: s.id as string | null, name: s.name })), { id: null, name: doc.structures.length ? 'Ungrouped' : '' }]
        .map((g) => ({ ...g, bars: inUnit.filter((e) => key(e) === g.id) })).filter((g) => g.bars.length)
        .map((g, i) => ({ ...g, key: `${unit}|${g.id ?? ''}`, unit: hasUnits && i === 0 ? unit : null, unitEvals: inUnit }))
    })
  }, [doc, evals])
  const ordered = useMemo(() => groups.flatMap((g) => g.bars), [groups])

  function open(job: Job) {
    const doc = withJobFields(job.doc)
    setEd({ doc, undo: [], redo: [] }); setMeta(metaOf(job)); setSaveState('saved'); setViewing(null)
    setSelected(doc.bars[doc.bars.length - 1]?.id ?? null); setEditJob(false)
  }
  // Asked to open one job (from the unit list): load it once, as a click on its row would.
  const opened = useRef<string | null>(null)
  useEffect(() => {
    if (!openJobId || opened.current === openJobId) return
    opened.current = openJobId
    getJob(openJobId).then(open).catch((e) => setError(errText(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openJobId])
  function startNew() {
    const d = emptyDoc(today())
    d.job.detailer = userName ?? ''
    setEd({ doc: d, undo: [], redo: [] }); setMeta(null); setSaveState('saved'); setSelected(null); setViewing(null); setEditJob(true)
  }

  const patchBar = (id: string, patch: Partial<Bar>) => setDoc((d) => {
    let structures = d.structures
    const p = { ...patch }
    // The structure field carries a typed name: reuse the structure or create it.
    if (typeof p.structureId === 'string' && p.structureId.startsWith('name:')) {
      const name = p.structureId.slice(5)
      const found = structures.find((s) => s.name.toLowerCase() === name.toLowerCase())
      if (!name) p.structureId = null
      else if (found) p.structureId = found.id
      else { const s = { id: newId('st'), name }; structures = [...structures, s]; p.structureId = s.id }
    }
    return {
      ...d, structures,
      bars: d.bars.map((b) => {
        if (b.id !== id) return b
        const next = { ...b, ...p }
        // Any change to what gets fabricated withdraws an approval: it must be given again.
        const changed = (['code', 'operation', 'qty', 'shape', 'manualCut'] as const).some((k) => k in patch && patch[k] !== b[k])
          || ('dims' in patch)
        if (changed && !('approved' in patch)) next.approved = false
        if ('approved' in patch) {
          next.approvedBy = patch.approved ? (userName ?? 'staff') : undefined
          next.approvedAt = patch.approved ? new Date().toISOString() : undefined
        }
        return next
      }),
    }
  })
  /** Add after bar `afterId` (or at the end). The new bar keeps the previous
   *  bar's code and structure, read from the latest document. */
  const addBar = (afterId?: string, copy = false) => {
    const id = newId('bar')
    setDoc((d) => {
      const found = afterId ? d.bars.findIndex((b) => b.id === afterId) : -1
      const i = found >= 0 ? found : d.bars.length - 1
      const prev = d.bars[i]
      const bar: Bar = copy && prev
        ? { ...prev, id, approved: false, approvedBy: undefined, approvedAt: undefined, mark: '' }
        : { ...blankBar(prev), id }
      const bars = [...d.bars]
      bars.splice(i + 1, 0, bar)
      return { ...d, bars }
    })
    setSelected(id); setFocusKey((k) => k + 1)
  }
  const removeBar = (id: string) => { setDoc((d) => ({ ...d, bars: d.bars.filter((b) => b.id !== id) })); if (selected === id) setSelected(null) }
  const moveBar = (id: string, by: number) => setDoc((d) => {
    const i = d.bars.findIndex((b) => b.id === id)
    if (i < 0) return d
    let j = i + by
    while (j >= 0 && j < d.bars.length && (d.bars[j].structureId !== d.bars[i].structureId || (d.bars[j].unit ?? '') !== (d.bars[i].unit ?? ''))) j += by
    if (j < 0 || j >= d.bars.length) return d
    const bars = [...d.bars]; [bars[i], bars[j]] = [bars[j], bars[i]]
    return { ...d, bars }
  })
  const setUnitInfo = (unit: string, patch: { type?: string; dims?: string }) =>
    setDoc((d) => ({ ...d, unitInfo: { ...d.unitInfo, [unit]: { ...d.unitInfo?.[unit], ...patch } } }))
  /** Approve one unit: its own bars only, and only when every one of them can be. */
  const approveUnit = (unit: string) => { unitSnapshots.current.push(unit); applyUnitApproval(unit) }
  const applyUnitApproval = (unit: string) => setDoc((d) => {
    const mine = d.bars.filter((b) => (b.unit ?? '').trim() === unit)
    if (!mine.length || !mine.map((b) => evaluateBar(b)).filter((e) => e.status !== 'draft').every(canApprove)) return d
    const at = new Date().toISOString(), by = userName ?? 'staff'
    return {
      ...d,
      bars: d.bars.map((b) => ((b.unit ?? '').trim() === unit && !isUntouched(b) ? { ...b, approved: true, approvedBy: by, approvedAt: at } : b)),
      unitInfo: { ...d.unitInfo, [unit]: { ...d.unitInfo?.[unit], approvedBy: by, approvedAt: at } },
    }
  })
  const moveStructure = (id: string, by: number) => setDoc((d) => {
    const i = d.structures.findIndex((s) => s.id === id), j = i + by
    if (i < 0 || j < 0 || j >= d.structures.length) return d
    const structures = [...d.structures]; [structures[i], structures[j]] = [structures[j], structures[i]]
    return { ...d, structures }
  })
  const step = (dir: 'undo' | 'redo') => {
    setEd((cur) => {
      if (!cur) return cur
      const from = dir === 'undo' ? cur.undo : cur.redo
      if (!from.length) return cur
      const doc = from[from.length - 1], rest = from.slice(0, -1)
      return dir === 'undo' ? { doc, undo: rest, redo: [...cur.redo, cur.doc] } : { doc, undo: [...cur.undo, cur.doc], redo: rest }
    })
    setSaveState('dirty')
  }

  const stepBar = (by: number) => {
    const i = ordered.findIndex((e) => e.bar.id === selected)
    const next = ordered[i + by]
    if (next) setSelected(next.bar.id)
  }
  // Keep the selected bar in view on the page, without moving the editor.
  useEffect(() => {
    if (selected) document.querySelector(`[data-fs-row="${selected}"]`)?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  }, [selected])

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (!(ev.metaKey || ev.ctrlKey || ev.altKey)) return
      const k = ev.key.toLowerCase()
      if (k === 'z') { ev.preventDefault(); step(ev.shiftKey ? 'redo' : 'undo') }
      else if (ev.altKey && (k === 'arrowup' || k === 'arrowdown')) { ev.preventDefault(); stepBar(k === 'arrowup' ? -1 : 1) }
      else if (k === 'd' && current) { ev.preventDefault(); addBar(current.bar.id, true) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  async function approveList() {
    if (!meta || !doc) return
    try { setMeta(metaOf(await addRevision(meta.id, 'approved', meta.version))); refresh() } catch (e) { setError(errText(e)) }
  }
  async function exportPdf() {
    if (!shown || !layout) return
    downloadPdf(shown, layout)
    // Keep a record of exactly what was exported (not for an old revision being viewed).
    if (meta && !viewing && saveState === 'saved') {
      try { setMeta(metaOf(await addRevision(meta.id, 'exported', meta.version))) } catch (e) { setError(errText(e)) }
    }
  }

  // ── job list ───────────────────────────────────────────────────────────────
  if (!doc) {
    return (
      <div className={'fs-workspace' + (embedded ? ' is-embedded' : '')} role={embedded ? 'region' : 'dialog'} aria-label="Bar Entry">
        <header className="fs-head">
          {!embedded && <button type="button" className="fs-logo" onClick={onClose} aria-label="CNSTRUCT: back to Classic">CNSTRUCT</button>}
          <h2>Bar Entry</h2>
          <span className="fs-head-note">Freestyle barlists · Vista staff</span>
          {!embedded && <button type="button" className="fs-btn" onClick={onClose}>Close</button>}
        </header>
        <div className="fs-jobs">
          <button type="button" className="fs-primary" onClick={startNew}>New barlist</button>
          {error && <p className="fs-error" role="alert">{error}</p>}
          {!jobs && !error && <p className="fs-muted">Loading saved barlists...</p>}
          {jobs && jobs.length === 0 && <p className="fs-muted">No saved barlists yet.</p>}
          <ul className="fs-joblist">
            {(jobs ?? []).map((j) => (
              <li key={j.id}>
                <button type="button" className="fs-job" onClick={() => { getJob(j.id).then(open).catch((e) => setError(errText(e))) }}>
                  <b>{j.title || 'Untitled barlist'}</b>
                  <span>{[j.customer, j.job_number && `#${j.job_number}`].filter(Boolean).join(' · ')}</span>
                  <span className="fs-muted">{j.bars} bar{j.bars === 1 ? '' : 's'} · {j.status} · edited {j.updated_at.slice(0, 10)} by {j.updated_by}</span>
                </button>
                <button type="button" className="fs-link" onClick={() => {
                  getJob(j.id).then((full) => createJob({ ...full.doc, job: { ...full.doc.job, job_name: `${full.doc.job.job_name} (copy)` },
                    bars: full.doc.bars.map((b) => ({ ...b, approved: false, approvedBy: undefined, approvedAt: undefined })) }))
                    .then(refresh).catch((e) => setError(errText(e)))
                }}>Duplicate</button>
                <button type="button" className="fs-link fs-danger" onClick={() => {
                  if (window.confirm(`Delete "${j.title || 'Untitled barlist'}" and its revisions? This cannot be undone.`)) {
                    deleteJob(j.id).then(refresh).catch((e) => setError(errText(e)))
                  }
                }}>Delete</button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    )
  }

  // ── editor ─────────────────────────────────────────────────────────────────
  const ready = jobReady(doc.job)
  const listed = evals.filter((e) => e.status !== 'draft')
  const allApproved = listed.length > 0 && listed.every((e) => e.status === 'approved')
  const readOnly = !!viewing
  // Approving happens on the preview, once the list is finished: per unit (each
  // unit keeps its own snapshot), and the bars that have no unit label together.
  const finalUnits = [...new Set(listed.map((e) => (e.bar.unit ?? '').trim()).filter(Boolean))]
    .map((unit) => ({ unit, state: unitState(evals.filter((e) => (e.bar.unit ?? '').trim() === unit)) }))
  const loose = listed.filter((e) => !(e.bar.unit ?? '').trim())
  const looseReady = loose.length > 0 && loose.every(canApprove) && loose.some((e) => e.status !== 'approved')
  const approveLoose = () => setDoc((d) => {
    const mine = d.bars.filter((b) => !(b.unit ?? '').trim() && !isUntouched(b))
    if (!mine.length || !mine.map((b) => evaluateBar(b)).every(canApprove)) return d
    const at = new Date().toISOString(), by = userName ?? 'staff'
    const ids = new Set(mine.map((b) => b.id))
    return { ...d, bars: d.bars.map((b) => (ids.has(b.id) && !b.approved ? { ...b, approved: true, approvedBy: by, approvedAt: at } : b)) }
  })
  return (
    <div className={`fs-workspace fs-pane-${pane}${embedded ? ' is-embedded' : ''}`} role={embedded ? 'region' : 'dialog'} aria-label="Bar Entry">
      <header className="fs-head">
        {!embedded && <button type="button" className="fs-logo" onClick={onClose} aria-label="CNSTRUCT: back to Classic">CNSTRUCT</button>}
        <button type="button" className="fs-link" onClick={() => { setEd(null); refresh() }}>All barlists</button>
        <h2>{doc.job.job_name || 'New barlist'}</h2>
        <span className={`fs-status fs-st-${meta?.status ?? 'draft'}`}>{meta?.status ?? 'not saved'}</span>
        <span className="fs-head-note" data-testid="fs-save">
          {!ready ? 'Fill in the job to start saving' : saveState === 'saved' ? `Saved${meta && editedBy(meta.updated_by) ? ` · edited by ${editedBy(meta.updated_by)}` : ''}`
            : saveState === 'saving' ? 'Saving...' : saveState === 'error' ? 'Not saved' : 'Unsaved changes'}
        </span>
        {/* Entry has the whole screen; the barlist preview and approving come once the
            list is finished (Dane 2026-12-01). */}
        {pane === 'edit'
          ? <button type="button" className="fs-primary" onClick={() => setPane('preview')}>Preview barlist</button>
          : <button type="button" className="fs-primary" onClick={() => setPane('edit')}>Back to entry</button>}
        <button type="button" className="fs-btn" onClick={() => step('undo')} disabled={!ed?.undo.length}>Undo</button>
        <button type="button" className="fs-btn" onClick={() => step('redo')} disabled={!ed?.redo.length}>Redo</button>
        <button type="button" className="fs-btn" disabled={!layout?.evals.length}
          onClick={() => downloadCsv(shown as BarlistDoc, layout!)}>CSV</button>
        <button type="button" className="fs-primary" disabled={!layout?.evals.length} onClick={() => void exportPdf()}>Export PDF</button>
      </header>
      {error && <p className="fs-error fs-bar" role="alert">{error}</p>}
      {viewing && (
        <p className="fs-bar fs-viewing">Viewing revision {viewing.rev} as it was saved. It cannot be edited.{' '}
          <button type="button" className="fs-link" onClick={() => { setViewing(null); setOnlyUnit(null) }}>Back to the working copy</button></p>
      )}
      <div className="fs-body">
        <section className="fs-editor" aria-label="Editor">
          {(!ready || editJob) ? (
            <fieldset className="fs-card fs-jobform" disabled={readOnly}>
              <legend>Job</legend>
              {(Object.keys(JOB_LABEL) as (keyof JobInfo)[]).map((k) => k === 'ship_to' ? (
                // Google address suggestions when a key is set (owner 2026-11-28); plain text without one.
                <AddressField key={k} className="fs-f fs-w3" label={`${JOB_LABEL[k]}${JOB_REQUIRED.includes(k) ? ' *' : ''}`}
                  value={doc.job[k]} onChange={(v) => setDoc((d) => ({ ...d, job: { ...d.job, [k]: v } }))} />
              ) : (
                <label key={k} className={`fs-f ${k === 'notes' ? 'fs-w3' : 'fs-w2'}`}>
                  <span>{JOB_LABEL[k]}{JOB_REQUIRED.includes(k) ? ' *' : ''}</span>
                  <input value={doc.job[k]} type={k === 'date' ? 'date' : 'text'}
                    onChange={(ev) => setDoc((d) => ({ ...d, job: { ...d.job, [k]: ev.target.value } }))} />
                </label>
              ))}
              {ready
                ? <button type="button" className="fs-btn" onClick={() => setEditJob(false)}>Done</button>
                : <p className="fs-muted">Customer, job name, job number and ship-to open the bar entry.</p>}
            </fieldset>
          ) : (
            <p className="fs-card fs-jobline">
              <b>{doc.job.customer}</b> · {doc.job.job_name} · #{doc.job.job_number} · {doc.job.ship_to}{' '}
              <button type="button" className="fs-link" onClick={() => setEditJob(true)}>Edit job</button>
            </p>
          )}

          {ready && !readOnly && (
            <>
              <div className="fs-modes" role="tablist" aria-label="How to enter bars">
                <button type="button" role="tab" aria-selected={mode === 'keyboard'} onClick={() => setMode('keyboard')}>Keyboard</button>
                <button type="button" role="tab" aria-selected={mode === 'form'} onClick={() => setMode('form')}>Form</button>
                <span className="fs-muted">{mode === 'keyboard' ? 'Type bars row by row. Open Form to see one bar in full.' : 'One bar in full, with its drawing.'}</span>
              </div>
              {mode === 'keyboard' ? (
                <QuickGrid bars={doc.bars} selected={selected} onSelect={setSelected}
                  onPatch={patchBar}
                  onCreate={(id, patch) => {
                    setDoc((d) => ({ ...d, bars: [...d.bars, { ...blankBar(d.bars[d.bars.length - 1]), ...patch, id }] }))
                  }} />
              ) : current
                ? <BarEntry e={current} doc={doc} focusKey={focusKey} onChange={(p) => patchBar(current.bar.id, p)}
                    onCommit={() => addBar(current.bar.id)} index={ordered.findIndex((x) => x.bar.id === current.bar.id)}
                    count={ordered.length} onStep={stepBar} />
                : <p className="fs-card fs-muted">Select a bar below, or add one.</p>}
              <div className="fs-tablebar">
                <button type="button" className="fs-primary" onClick={() => addBar()}>+ Add bar</button>
                <span className="fs-muted">{listed.length} bar{listed.length === 1 ? '' : 's'} · verified weight {formatWeight(layout?.totals.final ?? 0)} lb</span>
              </div>
              <div className="fs-tablewrap">
                <table className="fs-table" tabIndex={0} aria-label="Bars" onKeyDown={(ev) => {
                  if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); stepBar(ev.key === 'ArrowDown' ? 1 : -1) }
                  else if (ev.key === 'Enter') { ev.preventDefault(); setFocusKey((k) => k + 1) }
                }}>
                  <thead><tr><th>Mark</th><th>Qty</th><th>Code</th><th>Shape</th><th>Dimensions</th><th>Cut</th>
                    <th>Structure</th><th>Description</th><th>Weight</th><th>Status</th><th /></tr></thead>
                  <tbody>
                    {evals.length === 0 && <tr><td colSpan={11} className="fs-muted">No bars yet. Add the first one.</td></tr>}
                    {groups.map((g) => (
                      <Fragment key={g.key}>
                        {g.unit && (
                          <tr className="fs-unit">
                            <td colSpan={11}>
                              <b>Unit {g.unit || '(no label)'}</b>
                              <input aria-label={`Structure type for unit ${g.unit}`} placeholder="Structure type / variation (from the documents)"
                                value={doc.unitInfo?.[g.unit]?.type ?? ''} onChange={(ev) => setUnitInfo(g.unit as string, { type: ev.target.value })} />
                              <input aria-label={`Identifying dimensions for unit ${g.unit}`} placeholder="Identifying dimensions"
                                value={doc.unitInfo?.[g.unit]?.dims ?? ''} onChange={(ev) => setUnitInfo(g.unit as string, { dims: ev.target.value })} />
                              <span className={`fs-status fs-st-${unitState(g.unitEvals)}`} data-testid={`fs-unit-state-${g.unit}`}>{UNIT_STATE_LABEL[unitState(g.unitEvals)]}</span>
                            </td>
                          </tr>
                        )}
                        {g.name && (
                          <tr className="fs-group">
                            <td colSpan={11}>
                              <b>{g.name}</b>
                              <span>{g.bars.length} bar{g.bars.length === 1 ? '' : 's'} · verified {formatWeight(
                                g.bars.reduce((a, e) => (e.weight !== null && e.weightFinal ? a + e.weight : a), 0))} lb</span>
                            </td>
                          </tr>
                        )}
                        {g.bars.map((e) => (
                      <tr key={e.bar.id} className={e.bar.id === selected ? 'fs-on' : ''} onClick={() => setSelected(e.bar.id)}>
                        <td title={conflicts[e.bar.id]} className={conflicts[e.bar.id] ? 'fs-conflict' : ''}>
                          {e.bar.mark.trim() || layout?.marks[e.bar.id] || ''}</td>
                        <td>{e.bar.qty}</td><td>{e.bar.code}</td>
                        <td>{shapeLabel(e.spec, e.bendType)}</td>
                        <td>{printedDimsText(e)}</td>
                        <td>{e.cut16 !== null ? formatShop(e.cut16) : ''}</td>
                        <td>{doc.structures.find((s) => s.id === e.bar.structureId)?.name ?? ''}</td>
                        <td className="fs-desc">{e.bar.description}</td>
                        <td>{e.weight !== null ? `${formatWeight(e.weight)}${e.weightFinal ? '' : ' est.'}` : ''}</td>
                        <td><span className={`fs-status fs-st-${e.status}`}>{STATUS_LABEL[e.status]}</span></td>
                        <td className="fs-rowact" onClick={(ev) => ev.stopPropagation()}>
                          <button type="button" aria-label={`Move bar ${e.bar.code} up`} onClick={() => moveBar(e.bar.id, -1)}>↑</button>
                          <button type="button" aria-label={`Move bar ${e.bar.code} down`} onClick={() => moveBar(e.bar.id, 1)}>↓</button>
                          <button type="button" aria-label={`Duplicate bar ${e.bar.code}`} onClick={() => addBar(e.bar.id, true)}>Dup</button>
                          <button type="button" aria-label={`Delete bar ${e.bar.code}`} onClick={() => removeBar(e.bar.id)}>Del</button>
                        </td>
                      </tr>
                        ))}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
              {Object.keys(conflicts).length > 0 && <p className="fs-msg fs-review">{Object.values(conflicts)[0]}</p>}
              {doc.structures.length > 0 && (
                <div className="fs-card fs-structs">
                  <h4>Structures (print order)</h4>
                  {doc.structures.map((s) => (
                    <div key={s.id}>
                      <input aria-label={`Structure name ${s.name}`} value={s.name}
                        onChange={(ev) => setDoc((d) => ({ ...d, structures: d.structures.map((x) => (x.id === s.id ? { ...x, name: ev.target.value } : x)) }))} />
                      <button type="button" aria-label={`Move ${s.name} up`} onClick={() => moveStructure(s.id, -1)}>↑</button>
                      <button type="button" aria-label={`Move ${s.name} down`} onClick={() => moveStructure(s.id, 1)}>↓</button>
                      <button type="button" aria-label={`Remove structure ${s.name}`} onClick={() => setDoc((d) => ({
                        ...d, structures: d.structures.filter((x) => x.id !== s.id),
                        bars: d.bars.map((b) => (b.structureId === s.id ? { ...b, structureId: null } : b)),
                      }))}>Remove</button>
                    </div>
                  ))}
                  <p className="fs-muted">Removing a structure keeps its bars; they move to Ungrouped.</p>
                </div>
              )}
              {meta && meta.revisions.length > 0 && (
                <div className="fs-card fs-structs">
                  <h4>Revisions</h4>
                  {meta.revisions.map((r) => (
                    <div key={r.rev}>
                      <span>Rev {r.rev} · {r.kind === 'unit_approved' ? `unit ${r.note} approved` : r.kind} · {r.created_at.slice(0, 16).replace('T', ' ')} · {r.created_by}</span>
                      <button type="button" className="fs-link" onClick={() => {
                        getRevision(meta.id, r.rev).then((v) => { setViewing({ rev: v.rev, doc: withJobFields(v.doc) }); setOnlyUnit(v.kind === 'unit_approved' && v.note ? v.note : null) }).catch((e) => setError(errText(e)))
                      }}>View</button>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
        <section className="fs-preview" aria-label="Barlist preview">
          {pane === 'preview' && !readOnly && listed.length > 0 && (
            <div className="fs-finalize" aria-label="Approve for fabrication">
              <b>Approve for fabrication</b>
              {finalUnits.map((u) => (
                <span key={u.unit} className="fs-finalize-unit">
                  Unit {u.unit}{' '}
                  <span className={`fs-status fs-st-${u.state}`} data-testid={`fs-final-unit-state-${u.unit}`}>{UNIT_STATE_LABEL[u.state]}</span>{' '}
                  <button type="button" className="fs-btn" disabled={u.state !== 'ready'}
                    title={u.state === 'ready' ? '' : 'Every bar in this unit must be complete and verified first.'}
                    onClick={() => approveUnit(u.unit)}>
                    {u.state === 'approved' ? `Unit ${u.unit} approved` : `Approve unit ${u.unit}`}
                  </button>
                </span>
              ))}
              {loose.length > 0 && (
                <button type="button" className="fs-btn" disabled={!looseReady}
                  title={looseReady ? '' : 'Every bar must be complete and verified first.'} onClick={approveLoose}>
                  {loose.every((e) => e.status === 'approved') ? (finalUnits.length ? 'Bars with no unit approved' : 'All bars approved')
                    : finalUnits.length ? 'Approve bars with no unit' : 'Approve all bars'}
                </button>
              )}
              <button type="button" className="fs-primary" disabled={!allApproved || !meta || saveState !== 'saved' || meta.status === 'approved'}
                title={allApproved ? '' : 'Every bar must be approved first.'} onClick={() => void approveList()}>
                {meta?.status === 'approved' ? 'Barlist approved' : 'Approve barlist'}
              </button>
            </div>
          )}
          <div className="fs-previewbar">
            <label>Zoom <select value={zoom} onChange={(ev) => setZoom(Number(ev.target.value))}>
              <option value={0}>Fit width</option>
              {[0.75, 1, 1.25, 1.5].map((z) => <option key={z} value={z}>{Math.round(z * 100)}%{z === 1 ? ' (print size)' : ''}</option>)}
            </select></label>
            <label><input type="checkbox" checked={summary} onChange={(ev) => setSummary(ev.target.checked)} /> Weight summary page</label>
            {shownUnits.length > 0 && (
              <label>Print{' '}
                <select aria-label="Units to print" value={onlyUnit ?? ''} onChange={(ev) => setOnlyUnit(ev.target.value || null)}>
                  <option value="">All units</option>
                  {shownUnits.map((u) => <option key={u} value={u}>Unit {u} only</option>)}
                </select></label>
            )}
            <label>Units{' '}
              <select aria-label="Unit printing" value={unitPages ? 'pages' : 'compact'} onChange={(ev) => setUnitPages(ev.target.value === 'pages')}>
                <option value="pages">One unit per page</option>
                <option value="compact">Compact (units share pages)</option>
              </select></label>
            <span className="fs-muted">{layout?.pages.length ?? 0} page{layout?.pages.length === 1 ? '' : 's'}</span>
          </div>
          <div className="fs-pages">
            {layout?.pages.map((prims, i) => (
              <div key={i} className="fs-pagewrap" style={zoom ? { width: `${816 * zoom}px` } : undefined}>
                <PageSvg prims={prims} width={PAGE.w} height={PAGE.h} label={`Barlist page ${i + 1}`}
                  rows={layout.rows.filter((r) => r.page === i)} selected={viewing ? null : selected}
                  onSelect={viewing ? undefined : setSelected} />
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
