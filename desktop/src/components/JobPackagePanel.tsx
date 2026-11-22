import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  listJobInstances, previewJobPackage, exportJobPdf, setStructureMeta, duplicateStructure,
  JobPackageBlocked,
} from '../api'
import type { JobInstance, JobPackagePreview, JobPackageProblem, StructureMeta } from '../api'
import './JobPackagePanel.css'

// Whole-job PDF: pick which saved structures of one job (Project + Job #) go in
// and in what order, label them, preview the job-wide marks, then export one
// PDF. Only current approvals are eligible; the server renumbers on copies, so
// nothing here changes a saved or approved structure except its labels.

interface Props {
  project: string
  jobNumber: string
  detailer: string
  /** Structures ticked in History: only these start included. */
  initialIds?: number[]
  onOpen: (runId: number) => void
  onChanged?: () => void
  onClose: () => void
}

type Meta = Record<number, StructureMeta>

const sameIds = (a: number[], b: number[]) => a.length === b.length && a.every((x, i) => x === b[i])

// Customer and ship-to are remembered per job in this browser, so the second
// export of a job does not ask for them again. A convenience only: the panel
// works the same when storage is unavailable.
const customerKey = (project: string, jobNumber: string) => `cnstruct.jobCustomer:${project}|${jobNumber}`
function recallCustomer(project: string, jobNumber: string): { customer: string; shipTo: string } {
  try {
    const v = JSON.parse(localStorage.getItem(customerKey(project, jobNumber)) ?? 'null')
    return { customer: typeof v?.customer === 'string' ? v.customer : '', shipTo: typeof v?.shipTo === 'string' ? v.shipTo : '' }
  } catch { return { customer: '', shipTo: '' } }
}

export default function JobPackagePanel({ project, jobNumber, detailer, initialIds, onOpen, onChanged, onClose }: Props) {
  // Read once: the ticks from History seed the first load, never a reload.
  const initial = useRef(initialIds)
  const [who, setWho] = useState(() => recallCustomer(project, jobNumber))
  function editWho(patch: Partial<typeof who>) {
    const next = { ...who, ...patch }
    setWho(next)
    try { localStorage.setItem(customerKey(project, jobNumber), JSON.stringify(next)) } catch { /* not kept */ }
  }
  const [instances, setInstances] = useState<JobInstance[] | null>(null)
  const [order, setOrder] = useState<number[]>([])
  const [included, setIncluded] = useState<Set<number>>(new Set())
  const [meta, setMeta] = useState<Meta>({})
  const [preview, setPreview] = useState<{ ids: number[]; data: JobPackagePreview } | null>(null)
  const [problems, setProblems] = useState<JobPackageProblem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'load' | 'preview' | 'export' | 'dup' | null>('load')
  const [exported, setExported] = useState<string | null>(null)

  const load = useCallback(async (keepSelection: boolean) => {
    setBusy('load')
    try {
      const list = await listJobInstances(project, jobNumber)
      setInstances(list)
      setMeta(Object.fromEntries(list.map(i => [i.run_id, {
        structure_label: i.structure_label, bid_item: i.bid_item, sub_code: i.sub_code,
      }])))
      setOrder(prev => {
        const ids = list.map(i => i.run_id)
        if (!keepSelection) return ids
        return [...prev.filter(id => ids.includes(id)), ...ids.filter(id => !prev.includes(id))]
      })
      setIncluded(prev => {
        const eligible = list.filter(i => i.eligible).map(i => i.run_id)
        if (!keepSelection) return new Set(initial.current ? eligible.filter(id => initial.current!.includes(id)) : eligible)
        return new Set(eligible.filter(id => prev.has(id)))
      })
      setError(null)
    } catch (e) {
      setError(`Could not load the job: ${(e as Error).message}`)
    } finally {
      setBusy(null)
    }
  }, [project, jobNumber])

  useEffect(() => { void load(false) }, [load])

  const byId = useMemo(() => new Map((instances ?? []).map(i => [i.run_id, i])), [instances])
  const selected = order.filter(id => included.has(id))
  const previewCurrent = !!preview && sameIds(preview.ids, selected)

  function invalidate() { setPreview(null); setProblems([]); setExported(null) }

  function toggle(id: number) {
    setIncluded(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id); else next.add(id)
      return next
    })
    invalidate()
  }

  function move(id: number, delta: -1 | 1) {
    setOrder(prev => {
      const i = prev.indexOf(id), j = i + delta
      if (i < 0 || j < 0 || j >= prev.length) return prev
      const next = [...prev]; [next[i], next[j]] = [next[j], next[i]]
      return next
    })
    invalidate()
  }

  function editMeta(id: number, field: keyof StructureMeta, value: string) {
    setMeta(prev => ({ ...prev, [id]: { ...prev[id], [field]: value } }))
  }

  async function saveMeta(id: number) {
    const inst = byId.get(id)
    const m = meta[id]
    if (!inst || !m) return
    if (m.structure_label === inst.structure_label && m.bid_item === inst.bid_item && m.sub_code === inst.sub_code) return
    try {
      await setStructureMeta(id, m)
      setInstances(prev => prev?.map(i => (i.run_id === id ? { ...i, ...m } : i)) ?? prev)
      invalidate()
      onChanged?.()
    } catch (e) {
      setError(`Could not save the label: ${(e as Error).message}`)
    }
  }

  async function addInstance(id: number) {
    setBusy('dup')
    try {
      await duplicateStructure(id)
      onChanged?.()
      invalidate()
      await load(true)
    } catch (e) {
      setError(`Could not add another instance: ${(e as Error).message}`)
      setBusy(null)
    }
  }

  const req = () => ({ project, jobNumber, runIds: selected, detailer, customer: who.customer, shipTo: who.shipTo })

  function blocked(e: unknown, what: string) {
    if (e instanceof JobPackageBlocked) { setProblems(e.problems); setError(null) }
    else setError(`${what}: ${(e as Error).message}`)
  }

  async function onPreview() {
    setBusy('preview'); setProblems([]); setError(null); setExported(null)
    try {
      setPreview({ ids: selected, data: await previewJobPackage(req()) })
    } catch (e) {
      setPreview(null); blocked(e, 'Preview failed')
    } finally {
      setBusy(null)
    }
  }

  async function onExport() {
    setBusy('export'); setError(null)
    try {
      setExported(await exportJobPdf(req()))
    } catch (e) {
      blocked(e, 'Export failed')
    } finally {
      setBusy(null)
    }
  }

  const instanceName = (i: JobInstance) => meta[i.run_id]?.structure_label || i.template
  const dupCount = (tpl: string) => (instances ?? []).filter(i => i.template === tpl).length

  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="history-modal job-package" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Job PDF">
        <div className="history-head">
          <h2>Job PDF · {[project, jobNumber && `Job #${jobNumber}`].filter(Boolean).join(' · ')}</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <p className="dim jp-intro">
          Choose the approved structures to include and their order. Bar marks are renumbered across the
          whole job for this PDF only; saved and approved structures are not changed.
        </p>

        {/* Printed on the cover as typed. Optional: a blank line prints nothing. */}
        <div className="jp-who">
          <label>Customer
            <input className="jp-meta" value={who.customer} onChange={(e) => editWho({ customer: e.target.value })}
              placeholder="Contractor or company" />
          </label>
          <label>Ship to
            <input className="jp-meta" value={who.shipTo} onChange={(e) => editWho({ shipTo: e.target.value })}
              placeholder="Jobsite or delivery address" />
          </label>
        </div>

        {error && <p className="jp-error" role="alert">{error}</p>}

        {instances === null ? (
          <p className="empty-hint">{busy === 'load' ? 'Loading…' : 'No structures.'}</p>
        ) : instances.length === 0 ? (
          <p className="empty-hint">No saved structures in this job.</p>
        ) : (
          <table className="history-table jp-table">
            <thead>
              <tr>
                <th>Include</th><th>Order</th><th>Structure</th><th>Label</th><th>Bid item</th>
                <th>Sub code</th><th>Status</th><th></th>
              </tr>
            </thead>
            <tbody>
              {order.map((id, idx) => {
                const i = byId.get(id)
                if (!i) return null
                const m = meta[id] ?? { structure_label: '', bid_item: '', sub_code: '' }
                const pos = selected.indexOf(id)
                return (
                  <tr key={id} className={i.eligible ? '' : 'jp-ineligible'} data-testid={`jp-row-${id}`}>
                    <td>
                      <input type="checkbox" aria-label={`Include ${instanceName(i)}`}
                        checked={included.has(id)} disabled={!i.eligible} onChange={() => toggle(id)} />
                    </td>
                    <td className="jp-order">
                      <span className="num">{pos >= 0 ? pos + 1 : '—'}</span>
                      <button aria-label={`Move ${instanceName(i)} up`} disabled={idx === 0} onClick={() => move(id, -1)}>↑</button>
                      <button aria-label={`Move ${instanceName(i)} down`} disabled={idx === order.length - 1} onClick={() => move(id, 1)}>↓</button>
                    </td>
                    <td>
                      {i.template}
                      {dupCount(i.template) > 1 && <span className="dim jp-iid" title={i.structure_instance_id}> · instance {i.run_id}</span>}
                    </td>
                    {(['structure_label', 'bid_item', 'sub_code'] as const).map(f => (
                      <td key={f}>
                        <input className="jp-meta" value={m[f]} maxLength={f === 'structure_label' ? 120 : 60}
                          aria-label={`${f.replace('_', ' ')} for ${i.template} ${i.run_id}`}
                          onChange={(e) => editMeta(id, f, e.target.value)} onBlur={() => void saveMeta(id)} />
                      </td>
                    ))}
                    <td className={i.eligible ? 'jp-ok' : 'jp-bad'}>
                      {i.eligible ? `Approved · ${i.row_count} rows` : i.reason}
                    </td>
                    <td className="history-actions">
                      <button className="btn-open" onClick={() => onOpen(id)}>Open</button>
                      <button className="btn-open" disabled={busy === 'dup'} onClick={() => void addInstance(id)}
                        title="Add another structure of this type to the job (copies the inputs; needs its own approval)">
                        Add instance
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}

        {problems.length > 0 && (
          <div className="jp-problems" role="alert">
            <strong>Cannot export this package:</strong>
            <ul>{problems.map((p, k) => <li key={k}>{p.reason}</li>)}</ul>
          </div>
        )}

        {previewCurrent && preview && (
          <div className="jp-preview" data-testid="jp-preview">
            <h3>Marks in this PDF</h3>
            {preview.data.structures.map((s, k) => {
              const rows = preview.data.mark_map.filter(m => m.structure_instance_id === s.structure_instance_id)
              return (
                <details key={s.structure_instance_id} open={preview.data.structures.length <= 2}>
                  <summary>
                    {k + 1}. {s.structure_label || s.template} — {s.row_count} rows, {s.weight_lb.toLocaleString()} lb
                    {s.marks.length > 0 && <span className="dim"> · {s.marks[0]}…{s.marks[s.marks.length - 1]}</span>}
                  </summary>
                  <table className="jp-marks">
                    <thead><tr><th>Approved mark</th><th>PDF mark</th></tr></thead>
                    <tbody>
                      {rows.map(r => (
                        <tr key={r.row_index}>
                          <td className="mono">{r.original_mark || '—'}</td>
                          <td className="mono">{r.exported_mark}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              )
            })}
            <table className="jp-marks jp-takeoff">
              <thead><tr><th>Size</th><th>Bars</th><th>Weight</th></tr></thead>
              <tbody>
                {preview.data.takeoff.map(t => (
                  <tr key={t.size}><td>{t.size}</td><td className="num">{t.bars}</td>
                    <td className="mono">{t.weight_lb.toLocaleString()} lb</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="jp-actions">
          <span className="dim">{selected.length} of {instances?.length ?? 0} selected</span>
          <button className="btn-open" disabled={selected.length === 0 || busy !== null} onClick={() => void onPreview()}>
            {busy === 'preview' ? 'Checking…' : 'Preview marks'}
          </button>
          <button className="btn-open jp-export" disabled={!previewCurrent || busy !== null} onClick={() => void onExport()}
            title={previewCurrent ? '' : 'Preview the marks first'}>
            {busy === 'export' ? 'Exporting…' : 'Export job PDF'}
          </button>
        </div>
        {exported && <p className="jp-done">Downloaded {exported}</p>}
      </div>
    </div>
  )
}
