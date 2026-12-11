import { useCallback, useEffect, useState } from 'react'
import { ApiError, exportUnitPdf, exportUnitsXml, getJobUnits, renameJobUnit, saveJobRoster } from '../api'
import type { BoardUnit, JobRoster, JobUnitBoard, ManualBar, UnitDim, UnitState, UnitStructure } from '../api'
import { feetInches } from '../lib/feetInches'
import { recallCustomer, seedCustomer } from '../lib/jobCustomer'
import { sectionToBarEntry } from '../lib/unitsToBarEntry'
import { createJob, deleteJob, getJob } from '../freestyle/freestyleApi'
import type { Job as BarEntryJob } from '../freestyle/freestyleApi'
import './JobUnitsPanel.css'

// A job by unit. The units are listed by the labels the contractor's
// documents use; each one keeps its own structure, approval and PDF, and
// nothing here approves anything. Bars no verified generator makes sit in
// their own section, marked for Bar Entry, with what the documents
// leave unstated shown as flags. The summary is optional reading: fabrication
// uses each unit's own approved barlist.

interface Props {
  project: string
  jobNumber: string
  detailer: string
  refreshKey?: unknown
  onOpen: (runId: number) => void
  /** Put this unit's label in the workspace so the next structure is saved to it. */
  onStartUnit: (label: string) => void
  onClose: () => void
  /** Open Bar Entry on one of its jobs. Absent = this user cannot use Bar Entry. */
  onOpenBarEntry?: (jobId: string) => void
}

const STATE_LABEL: Record<UnitState, string> = {
  approved: 'Approved', needs_review: 'Needs review', unresolved: 'Unresolved',
}
const STRUCT_LABEL: Record<UnitStructure['status'], string> = {
  approved: 'Approved', stale: 'Re-approve', draft: 'Draft',
}
const SIZES = ['#3', '#4', '#5', '#6', '#7', '#8', '#9', '#10', '#11']

// A structure's own inputs of one kind, as entered ("X 4'-8\" · Y 4'-8\"").
// One value needs no field label; several keep theirs so they can be told apart.
const dimText = (dims: UnitDim[] | undefined) => (!dims || dims.length === 0 ? '—'
  : dims.length === 1 ? dims[0].text : dims.map(d => `${d.label} ${d.text}`).join(' · '))

/** What a linked Bar Entry job says about these bars, read from Bar Entry itself. */
function barEntryState(job: BarEntryJob | 'missing' | undefined): string {
  if (job === undefined) return 'Sent to Bar Entry'
  if (job === 'missing') return 'Sent to Bar Entry, but that job was deleted there'
  const mine = job.doc.bars
  const approved = mine.filter(b => b.approved).length
  return approved === mine.length && mine.length > 0
    ? `Approved in Bar Entry (${approved} of ${mine.length})`
    : `In Bar Entry for review: ${approved} of ${mine.length} approved`
}

const lb = (n: number) => `${n.toLocaleString(undefined, { maximumFractionDigits: 1 })} lb`

export default function JobUnitsPanel({ project, jobNumber, detailer, refreshKey, onOpen, onStartUnit, onClose, onOpenBarEntry }: Props) {
  const [board, setBoard] = useState<JobUnitBoard | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const [unitDraft, setUnitDraft] = useState({ label: '', structure: '' })
  const [barDraft, setBarDraft] = useState({ label: '', qty: '', size: '#4', feet: '', inches: '', grade: '', unit: '' })
  const [source, setSource] = useState<{ order: string; subject: string } | null>(null)
  const [renaming, setRenaming] = useState<{ unit: string; label: string } | null>(null)
  // Bar Entry jobs the manual sections were sent to, as Bar Entry has them now.
  const [sent, setSent] = useState<Record<string, BarEntryJob | 'missing'>>({})
  // Structures ticked for the one-XML export, in the order they were ticked.
  const [picked, setPicked] = useState<number[]>([])

  // keepMessage: a reload forced by a refused save must not erase why.
  const load = useCallback(async (keepMessage = false) => {
    try {
      const b = await getJobUnits(project, jobNumber)
      // A job opened from Front Desk knows its customer: fill the job's
      // remembered customer once, never over a name a person typed.
      seedCustomer(project, jobNumber, b.roster.source.customer ?? '')
      setBoard(b)
      if (!keepMessage) setError(null)
    } catch (e) {
      setError(`Could not load the units: ${(e as Error).message}`)
    }
  }, [project, jobNumber])

  useEffect(() => { void load() }, [load, refreshKey])

  // Read each linked Bar Entry job, so the section says what happened there.
  const links = (board?.sections ?? []).map(s => s.bar_entry_job ?? '').filter(Boolean).join(',')
  useEffect(() => {
    if (!onOpenBarEntry || !links) return
    let live = true
    for (const id of links.split(',')) {
      getJob(id).then(j => { if (live) setSent(m => ({ ...m, [id]: j })) })
        .catch(e => { if (live && e instanceof ApiError && e.status === 404) setSent(m => ({ ...m, [id]: 'missing' })) })
    }
    return () => { live = false }
  }, [links, onOpenBarEntry])

  async function store(next: JobRoster, clear?: () => void): Promise<boolean> {
    if (!board) return false
    setBusy(true); setDone(null)
    try {
      setBoard(await saveJobRoster(project, jobNumber, next, board.revision))
      setError(null); clear?.()
      return true
    } catch (e) {
      const stale = e instanceof ApiError && e.status === 409
      setError(stale ? (e as Error).message : `Could not save: ${(e as Error).message}`)
      if (stale) void load(true)
      return false
    } finally {
      setBusy(false)
    }
  }

  /** Make a Bar Entry job of one section's bars, then keep the link here. The
   *  bars go as proposals: nothing is approved, and what the documents do not
   *  state stays unstated there too. */
  async function sendToBarEntry(label: string) {
    if (!board || !onOpenBarEntry) return
    const section = board.roster.sections.find(s => s.label === label)
    if (!section || section.bar_entry_job) return
    const { customer, shipTo } = recallCustomer(project, jobNumber)
    const { doc, refused } = sectionToBarEntry(section, { project, jobNumber, customer, shipTo, detailer },
      new Date().toISOString().slice(0, 10))
    if (doc.bars.length === 0) { setError(`Nothing could be sent. ${refused.join('. ')}.`); return }
    setBusy(true); setDone(null)
    let job: BarEntryJob
    try {
      job = await createJob(doc)
    } catch (e) {
      setBusy(false); setError(`Bar Entry did not take the bars: ${(e as Error).message}`); return
    }
    const linked = await store({ ...board.roster, sections: board.roster.sections.map(s =>
      (s.label === label ? { ...s, bar_entry_job: job.id } : s)) })
    if (!linked) {
      // The unit list could not keep the link: take the new job back out so
      // the same bars are never in Bar Entry twice without a way back here.
      await deleteJob(job.id).catch(() => {})
      return
    }
    setSent(m => ({ ...m, [job.id]: job }))
    setDone(`Sent ${doc.bars.length} bar${doc.bars.length === 1 ? '' : 's'} to Bar Entry for review.`
      + (refused.length ? ` Not sent: ${refused.join('; ')}.` : ''))
  }

  function addUnit() {
    if (!board) return
    const label = unitDraft.label.trim()
    if (!label) return
    void store({ ...board.roster, units: [...board.roster.units, {
      label, structure: unitDraft.structure.trim(), template: '', source_note: '', open_items: [],
    }] }, () => setUnitDraft({ label: '', structure: '' }))
  }

  function removeUnit(u: BoardUnit) {
    if (!board || u.structures.length > 0) return
    if (!window.confirm(`Take "${u.label}" off this job's unit list?`)) return
    void store({
      ...board.roster,
      units: board.roster.units.filter(x => x.label !== u.label),
      sections: board.roster.sections.map(s => (s.unit === u.label ? { ...s, unit: '' } : s)),
    })
  }

  function addBars() {
    if (!board) return
    const qty = Number(barDraft.qty), feet = Number(barDraft.feet || 0), inches = Number(barDraft.inches || 0)
    const label = barDraft.label.trim()
    if (!label || !Number.isInteger(qty) || qty < 1 || !(feet * 12 + inches > 0)) {
      setError('Manual bars need a section label, a whole quantity and a length.'); return
    }
    const bar: ManualBar = {
      qty, size: barDraft.size, length_in: feet * 12 + inches, shape: null,
      grade: barDraft.grade.trim() || null, mark: '', as_written: '',
    }
    const existing = board.roster.sections.find(s => s.label === label)
    const sections = existing
      ? board.roster.sections.map(s => (s === existing ? { ...s, bars: [...s.bars, bar] } : s))
      : [...board.roster.sections, { label, route: 'barlist_inputter' as const, unit: barDraft.unit, bars: [bar], open_items: [] }]
    void store({ ...board.roster, sections },
      () => setBarDraft({ label: '', qty: '', size: '#4', feet: '', inches: '', grade: '', unit: '' }))
  }

  function removeSection(label: string) {
    if (!board) return
    if (!window.confirm(`Remove the section "${label}" from this job?`)) return
    void store({ ...board.roster, sections: board.roster.sections.filter(s => s.label !== label) })
  }

  function saveSource() {
    if (!board || !source) return
    void store({ ...board.roster, source: {
      ...board.roster.source, frontdesk_order_id: source.order.trim(), subject: source.subject.trim(),
    } }, () => setSource(null))
  }

  async function rename() {
    if (!board || !renaming) return
    const label = renaming.label.trim()
    if (!label || label === renaming.unit) { setRenaming(null); return }
    setBusy(true); setDone(null)
    try {
      setBoard(await renameJobUnit(project, jobNumber, renaming.unit, label, board.revision))
      setError(null); setRenaming(null)
    } catch (e) {
      const stale = e instanceof ApiError && e.status === 409
      setError(stale ? (e as Error).message : `Could not rename: ${(e as Error).message}`)
      if (stale) void load(true)
    } finally {
      setBusy(false)
    }
  }

  async function unitsXml() {
    setBusy(true); setDone(null)
    try {
      setDone(`Downloaded ${await exportUnitsXml(project, jobNumber, picked, detailer)}`); setError(null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function unitPdf(s: UnitStructure) {
    setBusy(true); setDone(null)
    try {
      setDone(`Downloaded ${await exportUnitPdf(project, jobNumber, s.run_id, detailer)}`); setError(null)
    } catch (e) {
      setError(`No PDF: ${(e as Error).message}`)
    } finally {
      setBusy(false)
    }
  }

  const src = board?.source
  const sum = board?.summary

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal job-units" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Job units">
        <div className="history-head">
          <h2>Units · {[project, jobNumber && `Job #${jobNumber}`].filter(Boolean).join(' · ')}</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="dim ju-intro">
          One barlist, one approval and one PDF per unit. Use the unit labels exactly as the contractor&apos;s
          documents write them. Nothing is approved automatically.
        </p>

        {error && <p className="ju-error" role="alert">{error}</p>}
        {board === null && !error && <p className="empty-hint">Loading…</p>}

        {board && sum && (
          <>
            <p className="ju-counts" data-testid="ju-counts">
              <strong>{sum.units}</strong> unit{sum.units === 1 ? '' : 's'}
              <span className="ju-state ju-approved">{sum.approved} approved</span>
              <span className="ju-state ju-needs_review">{sum.needs_review} need review</span>
              <span className="ju-state ju-unresolved">{sum.unresolved} unresolved</span>
            </p>

            <section className="ju-source" aria-label="Source">
              <h3>Source</h3>
              {source === null ? (
                <p>
                  {src?.frontdesk_order_id
                    ? <>Front Desk order <strong>{src.frontdesk_order_id}</strong> holds the original email, attachments and reading.</>
                    : <span className="ju-flag">Not linked to a Front Desk order. The original email and attachments are kept there, not here.</span>}
                  {src?.customer && <span> · Customer <strong>{src.customer}</strong></span>}
                  {src?.subject && <span className="dim"> · {src.subject}</span>}
                  {(src?.orders?.length ?? 0) > 1 && (
                    <span className="dim"> · {src!.orders!.length} requests: {src!.orders!.map(o => o.frontdesk_order_id).join(', ')}</span>
                  )}
                  {(src?.attachments.length ?? 0) > 0 && (
                    <span className="dim"> · {src!.attachments.map(a => a.filename).filter(Boolean).join(', ')}</span>
                  )}
                  <button type="button" className="ju-link" onClick={() => setSource({
                    order: src?.frontdesk_order_id ?? '', subject: src?.subject ?? '' })}>Edit</button>
                </p>
              ) : (
                <div className="ju-form">
                  <input aria-label="Front Desk order id" placeholder="Front Desk order id" value={source.order}
                    maxLength={80} onChange={(e) => setSource({ ...source, order: e.target.value })} />
                  <input aria-label="Email subject" placeholder="Email subject" value={source.subject}
                    maxLength={240} onChange={(e) => setSource({ ...source, subject: e.target.value })} />
                  <button type="button" disabled={busy} onClick={saveSource}>Save</button>
                  <button type="button" onClick={() => setSource(null)}>Cancel</button>
                </div>
              )}
            </section>

            <section aria-label="Units">
              <h3>Units</h3>
              {board.units.length === 0 && (
                <p className="empty-hint">No units yet. Add each unit by the label on the contractor&apos;s documents.</p>
              )}
              <ul className="ju-units">
                {board.units.map(u => (
                  <li key={u.label} className={`ju-unit ju-unit-${u.state}`} data-testid={`ju-unit-${u.label}`}>
                    <div className="ju-unit-head">
                      {renaming?.unit === u.label ? (
                        <span className="ju-form ju-rename">
                          <input aria-label={`New label for ${u.label}`} value={renaming.label} maxLength={60} autoFocus
                            onChange={(e) => setRenaming({ unit: u.label, label: e.target.value })}
                            onKeyDown={(e) => { if (e.key === 'Enter') void rename(); if (e.key === 'Escape') setRenaming(null) }} />
                          <button type="button" disabled={busy} onClick={() => void rename()}>Save label</button>
                          <button type="button" onClick={() => setRenaming(null)}>Cancel</button>
                        </span>
                      ) : (
                        <>
                          <span className="ju-label">{u.label}</span>
                          <button type="button" className="ju-link" aria-label={`Edit label of ${u.label}`}
                            title="Changes the label only: the structure and its approval stay as they are"
                            onClick={() => setRenaming({ unit: u.label, label: u.label })}>Edit label</button>
                        </>
                      )}
                      {u.structure && <span className="dim">{u.structure}</span>}
                      <span className={`ju-state ju-${u.state}`}>{STATE_LABEL[u.state]}</span>
                    </div>
                    {u.structures.map(s => (
                      <div className="ju-structure" key={s.run_id} data-testid={`ju-structure-${s.run_id}`}>
                        <input type="checkbox" checked={picked.includes(s.run_id)} disabled={s.status !== 'approved'}
                          aria-label={`Include ${u.label} ${s.template} in the XML`}
                          title={s.status === 'approved' ? 'Include in the one-XML export' : `Not exportable yet: ${s.reason}`}
                          onChange={(e) => setPicked(p => (e.target.checked
                            ? [...p, s.run_id] : p.filter(id => id !== s.run_id)))} />
                        <span className="ju-tpl">{s.structure_label || s.template}</span>
                        <span className="ju-dims" data-testid={`ju-dims-${s.run_id}`}>
                          <span><em>Size</em> {dimText(s.dims?.size)}</span>
                          <span><em>Height</em> {dimText(s.dims?.height)}</span>
                          <span><em>Wall</em> {dimText(s.dims?.thickness)}</span>
                        </span>
                        <span className={`ju-state ju-${s.status === 'approved' ? 'approved' : 'needs_review'}`}
                          title={s.reason}>{STRUCT_LABEL[s.status]}</span>
                        <span className="dim ju-numbers">
                          {s.status === 'approved'
                            ? `${s.row_count} rows · ${lb(s.weight_lb ?? 0)}`
                            : `last generated: ${s.saved_bars} bars · ${lb(s.saved_weight_lb)} (not approved)`}
                        </span>
                        <span className="ju-actions">
                          <button type="button" onClick={() => onOpen(s.run_id)}
                            aria-label={`Open ${u.label} ${s.template}`}>Open</button>
                          <button type="button" disabled={busy || s.status !== 'approved'}
                            onClick={() => void unitPdf(s)} aria-label={`PDF for ${u.label} ${s.template}`}
                            title={s.status === 'approved' ? "This unit's own PDF" : `No PDF yet: ${s.reason}`}>
                            Unit PDF
                          </button>
                        </span>
                      </div>
                    ))}
                    {u.open_items.length > 0 && (
                      <ul className="ju-flags" aria-label={`Open items for ${u.label}`}>
                        {u.open_items.map((t, k) => <li key={k}>{t}</li>)}
                      </ul>
                    )}
                    <div className="ju-unit-foot">
                      <button type="button" onClick={() => onStartUnit(u.label)}
                        aria-label={`Add a structure to ${u.label}`}
                        title="Puts this unit's label in the workspace; choose the structure and enter its verified dimensions there">
                        {u.structures.length ? '+ Structure' : 'Start this unit'}
                      </button>
                      {u.declared && u.structures.length === 0 && (
                        <button type="button" className="ju-remove" disabled={busy} onClick={() => removeUnit(u)}
                          aria-label={`Remove ${u.label} from the list`}>Remove</button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
              <div className="ju-export" data-testid="ju-export">
                <span className="dim">
                  {picked.length === 0 ? 'Tick approved units to export them together.'
                    : `${picked.length} selected. One XML, each unit with its own rows and marks.`}
                </span>
                <button type="button" disabled={busy || picked.length === 0} onClick={() => void unitsXml()}>
                  Export selected as one XML
                </button>
              </div>
              {board.no_unit.length > 0 && (
                <p className="ju-flag" data-testid="ju-no-unit">
                  {board.no_unit.length} saved structure{board.no_unit.length === 1 ? '' : 's'} in this job
                  {board.no_unit.length === 1 ? ' has' : ' have'} no unit:{' '}
                  {board.no_unit.map(s => (
                    <button key={s.run_id} type="button" className="ju-link" onClick={() => onOpen(s.run_id)}>
                      {s.structure_label || s.template} #{s.run_id}
                    </button>
                  ))}
                </p>
              )}
              <div className="ju-form">
                <input aria-label="Unit label" placeholder="Unit label, as on the documents" value={unitDraft.label}
                  maxLength={60} onChange={(e) => setUnitDraft({ ...unitDraft, label: e.target.value })}
                  onKeyDown={(e) => { if (e.key === 'Enter') addUnit() }} />
                <input aria-label="Structure as written" placeholder="Structure, as written (optional)"
                  value={unitDraft.structure} maxLength={120}
                  onChange={(e) => setUnitDraft({ ...unitDraft, structure: e.target.value })}
                  onKeyDown={(e) => { if (e.key === 'Enter') addUnit() }} />
                <button type="button" disabled={busy || !unitDraft.label.trim()} onClick={addUnit}>Add unit</button>
              </div>
            </section>

            <section aria-label="Manual bars">
              <h3>Manual bars</h3>
              {board.sections.map(s => (
                <div className="ju-section" key={s.label} data-testid={`ju-section-${s.label}`}>
                  <div className="ju-unit-head">
                    <span className="ju-label">{s.label}</span>
                    <span className="dim">{s.unit ? `Unit ${s.unit}` : 'No unit'}</span>
                    <span className="ju-state ju-needs_review">Needs review</span>
                  </div>
                  <p className="ju-route">{s.route_label}{s.unit ? ` · unit ${s.unit}` : ''}</p>
                  <table className="ju-bars">
                    <thead><tr><th>Qty</th><th>Size</th><th>Length</th><th>Shape</th><th>Grade</th><th>Weight</th><th>Not stated</th></tr></thead>
                    <tbody>
                      {s.bars.map((b, k) => (
                        <tr key={k}>
                          <td className="num">{b.qty}</td><td>{b.size}</td><td>{feetInches(b.length_in)}</td>
                          <td>{b.shape ?? '—'}</td><td>{b.grade ?? '—'}</td>
                          <td>{lb(b.weight_lb)}</td>
                          <td className="ju-flag">{b.open_items.join('; ') || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {s.open_items.length > 0 && (
                    <ul className="ju-flags" aria-label={`Open items for ${s.label}`}>
                      {s.open_items.map((t, k) => <li key={k}>{t}</li>)}
                    </ul>
                  )}
                  <div className="ju-unit-foot">
                    <span className="dim">Nominal weight {lb(s.weight_lb)}, not approved</span>
                    {s.bar_entry_job ? (
                      <>
                        <span className="ju-route" data-testid={`ju-bar-entry-${s.label}`}>
                          {barEntryState(sent[s.bar_entry_job])}
                        </span>
                        {onOpenBarEntry && sent[s.bar_entry_job] !== 'missing' && (
                          <button type="button" onClick={() => onOpenBarEntry(s.bar_entry_job!)}
                            aria-label={`Open ${s.label} in Bar Entry`}>Open in Bar Entry</button>
                        )}
                      </>
                    ) : onOpenBarEntry ? (
                      <button type="button" disabled={busy} onClick={() => void sendToBarEntry(s.label)}
                        aria-label={`Send ${s.label} to Bar Entry`}
                        title="Makes a Bar Entry job of these bars for review. Nothing is approved.">
                        Send to Bar Entry
                      </button>
                    ) : (
                      <span className="dim">Bar Entry is for Vista staff</span>
                    )}
                    {!s.bar_entry_job && (
                      <button type="button" className="ju-remove" disabled={busy} onClick={() => removeSection(s.label)}
                        aria-label={`Remove section ${s.label}`}>Remove</button>
                    )}
                  </div>
                </div>
              ))}
              <div className="ju-form">
                <input aria-label="Section label" placeholder="Section label" value={barDraft.label} maxLength={120}
                  onChange={(e) => setBarDraft({ ...barDraft, label: e.target.value })} />
                <input aria-label="Quantity" placeholder="Qty" className="ju-short" inputMode="numeric" value={barDraft.qty}
                  onChange={(e) => setBarDraft({ ...barDraft, qty: e.target.value })} />
                <select aria-label="Bar size" value={barDraft.size}
                  onChange={(e) => setBarDraft({ ...barDraft, size: e.target.value })}>
                  {SIZES.map(z => <option key={z}>{z}</option>)}
                </select>
                <input aria-label="Length feet" placeholder="ft" className="ju-short" inputMode="decimal" value={barDraft.feet}
                  onChange={(e) => setBarDraft({ ...barDraft, feet: e.target.value })} />
                <input aria-label="Length inches" placeholder="in" className="ju-short" inputMode="decimal" value={barDraft.inches}
                  onChange={(e) => setBarDraft({ ...barDraft, inches: e.target.value })} />
                <input aria-label="Grade" placeholder="Grade, if stated" className="ju-mid" value={barDraft.grade} maxLength={12}
                  onChange={(e) => setBarDraft({ ...barDraft, grade: e.target.value })} />
                <select aria-label="Unit for these bars" value={barDraft.unit}
                  onChange={(e) => setBarDraft({ ...barDraft, unit: e.target.value })}>
                  <option value="">No unit</option>
                  {board.roster.units.map(u => <option key={u.label}>{u.label}</option>)}
                </select>
                <button type="button" disabled={busy} onClick={addBars}>Add bars</button>
              </div>
            </section>

            <details className="ju-summary" data-testid="ju-summary">
              <summary>Job summary (optional)</summary>
              <p className="ju-route">{sum.note}</p>
              <table className="ju-bars">
                <thead><tr><th>Unit</th><th>State</th><th>Bars</th><th>Weight</th></tr></thead>
                <tbody>
                  {sum.per_unit.map(p => (
                    <tr key={p.label}>
                      <td>{p.label}</td><td>{STATE_LABEL[p.state]}</td>
                      <td className="num">{p.bars ?? '—'}</td><td>{p.weight_lb == null ? 'not approved' : lb(p.weight_lb)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <table className="ju-bars">
                <thead><tr><th>Approved units, by size</th><th>Bars</th><th>Lin ft</th><th>Weight</th></tr></thead>
                <tbody>
                  {sum.approved_takeoff.map(t => (
                    <tr key={t.size}><td>{t.size}</td><td className="num">{t.bars}</td>
                      <td>{t.lin_ft.toLocaleString()}</td><td>{lb(t.weight_lb)}</td></tr>
                  ))}
                  <tr className="ju-total">
                    <td>Approved units ({sum.approved} of {sum.units})</td><td className="num">{sum.approved_bars}</td>
                    <td></td><td>{lb(sum.approved_weight_lb)}</td>
                  </tr>
                  {sum.manual_bars > 0 && (
                    <tr>
                      <td>Manual bars (not approved, not in any unit&apos;s barlist)</td>
                      <td className="num">{sum.manual_bars}</td><td></td><td>{lb(sum.manual_weight_lb)}</td>
                    </tr>
                  )}
                </tbody>
              </table>
              {!sum.complete && (
                <p className="ju-flag">Not a complete job total: {sum.units - sum.approved} of {sum.units} units are not approved.</p>
              )}
            </details>
          </>
        )}
        {done && <p className="ju-done">{done}</p>}
      </div>
    </div>
  )
}
