import { useEffect, useMemo, useRef, useState } from 'react'
import {
  proHealthOk, uploadProJob, pollProJob, getProArtifacts, getProRows,
  proArtifactUrl,
} from '../proApi'
import type { ProJob, ProArtifact, ProRow } from '../proApi'

const MODELS = [
  { value: 'claude-sonnet-4-5-20250929', label: 'Claude 4.5' },
  { value: 'claude-sonnet-4-6', label: 'Claude 4.6' },
]

// Curated column subset from the full BAR_COLUMNS shape (src/export.py) —
// mirrors what BarlistTable shows for the manual-input engine, adapted to
// the extraction pipeline's row shape. Draft/unconfirmed rows still render;
// NeedsReview is what estimators actually need to see first.
const DISPLAY_COLS: { key: string; label: string }[] = [
  { key: 'BarMark', label: 'Mark' },
  { key: 'BarSize', label: 'Size' },
  { key: 'Quantity', label: 'Qty' },
  { key: 'BendChartType', label: 'Type' },
  { key: 'DimA', label: 'A' },
  { key: 'DimB', label: 'B' },
  { key: 'DimC', label: 'C' },
  { key: 'DimG', label: 'G' },
  { key: 'CutLengthFinal', label: 'Length' },
  { key: 'Location', label: 'Location' },
  { key: 'StructureLabel', label: 'Structure' },
]

const TRUTHY = new Set(['true', '1', 'yes'])
function isTruthyFlag(v: unknown): boolean {
  return TRUTHY.has(String(v ?? '').trim().toLowerCase())
}

function statusClass(status: string): string {
  const s = status.toLowerCase()
  if (['queued', 'processing'].includes(s)) return 'status-processing'
  if (s === 'completed') return 'status-completed'
  if (s === 'failed') return 'status-failed'
  return ''
}

function modelLabel(v?: string | null): string {
  return MODELS.find((m) => m.value === v)?.label ?? (v || '—')
}

// Filter token: 'all' | 'review' | 's:<StructureLabel>'.
type RowFilter = string

export default function CnstructPro() {
  const [backendOk, setBackendOk] = useState<boolean | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const [model, setModel] = useState(MODELS[0].value)
  const [ocr, setOcr] = useState(false)
  const [pages, setPages] = useState('')

  const [job, setJob] = useState<ProJob | null>(null)
  const [artifacts, setArtifacts] = useState<ProArtifact[]>([])
  const [rows, setRows] = useState<ProRow[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<RowFilter>('all')
  const pollAbort = useRef<AbortController | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const reviewCount = useMemo(
    () => (rows ? rows.filter((r) => isTruthyFlag(r.NeedsReview)).length : 0),
    [rows],
  )

  const structures = useMemo(() => {
    const seen = new Set<string>()
    for (const r of rows ?? []) {
      const s = String(r.StructureLabel ?? '').trim()
      if (s) seen.add(s)
    }
    return Array.from(seen)
  }, [rows])

  const filteredRows = useMemo(() => {
    if (!rows) return []
    if (filter === 'review') return rows.filter((r) => isTruthyFlag(r.NeedsReview))
    if (filter.startsWith('s:')) {
      const label = filter.slice(2)
      return rows.filter((r) => String(r.StructureLabel ?? '').trim() === label)
    }
    return rows
  }, [rows, filter])

  const downloads = useMemo(() => artifacts.filter((a) => a.exists), [artifacts])

  useEffect(() => {
    let cancelled = false
    proHealthOk().then((ok) => { if (!cancelled) setBackendOk(ok) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => () => pollAbort.current?.abort(), [])

  function pickFile(f: File | null) {
    setFile(f)
    setJob(null)
    setArtifacts([])
    setRows(null)
    setError(null)
    setFilter('all')
  }

  // "New upload" — clear the workspace back to the empty/upload state.
  function reset() {
    pollAbort.current?.abort()
    setFile(null)
    setJob(null)
    setArtifacts([])
    setRows(null)
    setError(null)
    setFilter('all')
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  async function onExtract() {
    if (!file) return
    pollAbort.current?.abort()
    const ctrl = new AbortController()
    pollAbort.current = ctrl

    setBusy(true)
    setError(null)
    setRows(null)
    setArtifacts([])
    try {
      const created = await uploadProJob(file, { model, ocr, pages })
      setJob(created)
      const final = await pollProJob(created.job_id, setJob, { signal: ctrl.signal })
      const art = await getProArtifacts(final.job_id)
      setArtifacts(art)
      if (final.status === 'completed') {
        const data = await getProRows(final.job_id)
        setFilter('all')
        setRows(data.rows)
      } else if (final.status === 'failed') {
        setError(final.error || final.message || 'Extraction failed.')
      }
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  // Two states: an upload-focused empty state (no job yet), then a results
  // workspace once a job exists — the uploader collapses to a compact source
  // bar and the barlist becomes the hero.
  const inWorkspace = job !== null

  return (
    <main className="panel pro-view">
      {backendOk === false && (
        <div className="alert error">
          Can't reach the Cnstruct extraction API. Start it from VistaProgram:{' '}
          <code>python3 -m src.cli api</code> (defaults to 127.0.0.1:8081).
        </div>
      )}

      {!inWorkspace && (
        <>
          <div className="pro-hero">
            <h2>CnstructPRO — upload &amp; extract</h2>
            <p>Upload a bid-set PDF. Vision extraction + the deterministic engine draft a barlist automatically — review before use.</p>
          </div>

          <div className="pro-panel">
            <div
              className={`pro-dropzone${dragOver ? ' is-dragover' : ''}${file ? ' has-file' : ''}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragOver(false)
                const f = e.dataTransfer.files?.[0]
                if (f) pickFile(f)
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="application/pdf"
                onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
              />
              {file ? (
                <span className="pro-file-name">{file.name}</span>
              ) : (
                <span>Drop a bid PDF here, or click to choose one</span>
              )}
            </div>

            <div className="pro-options">
              <div>
                <label htmlFor="pro-model">Model</label>
                <select id="pro-model" value={model} onChange={(e) => setModel(e.target.value)}>
                  {MODELS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="pro-pages">Pages (optional)</label>
                <input id="pro-pages" type="text" placeholder="e.g. 1-5,8" value={pages}
                  onChange={(e) => setPages(e.target.value)} />
              </div>
              <div className="pro-checkbox">
                <label htmlFor="pro-ocr" style={{ marginBottom: 0, textTransform: 'none' }}>
                  <input id="pro-ocr" type="checkbox" checked={ocr}
                    onChange={(e) => setOcr(e.target.checked)} /> Force OCR
                </label>
              </div>
            </div>

            <button className="btn-generate" onClick={onExtract} disabled={!file || busy}>
              {busy ? 'Working…' : 'Extract Barlist'}
            </button>
          </div>

          {backendOk !== false && (
            <div className="placeholder">
              <div className="placeholder-icon">▦</div>
              <p>Upload a bid PDF to generate a draft barlist automatically.</p>
            </div>
          )}
        </>
      )}

      {inWorkspace && job && (
        <>
          <div className="pro-source-bar">
            <div className="pro-source-meta">
              <div className="pro-source-name">{job.filename || file?.name || 'bid PDF'}</div>
              <div className="pro-source-sub mono">
                {modelLabel(job.model)} · {job.job_id}
              </div>
            </div>
            <span className={`pro-pill ${statusClass(job.status)}`}>{job.status}</span>
            <button className="btn-source" onClick={reset} disabled={busy}>New upload</button>
          </div>

          {(job.status === 'queued' || job.status === 'processing') && (
            <div className="pro-panel pro-working">
              <span className="pro-pill status-processing">working…</span>
              <span style={{ fontSize: '0.85rem', color: 'var(--muted)' }}>
                {job.message || 'Rendering pages and extracting rebar — this can take a minute.'}
              </span>
            </div>
          )}

          {error && <div className="alert error">{error}</div>}

          {rows && (
            <>
              <div className="pro-tiles">
                <div className="pro-tile">
                  <div className="pro-tile-label">Bars</div>
                  <div className="pro-tile-value">{rows.length}</div>
                </div>
                <div className={`pro-tile${reviewCount > 0 ? ' is-warn' : ''}`}>
                  <div className="pro-tile-label">Needs review</div>
                  <div className="pro-tile-value">{reviewCount}</div>
                </div>
                <div className="pro-tile">
                  <div className="pro-tile-label">Structures</div>
                  <div className="pro-tile-value">{structures.length}</div>
                </div>
              </div>

              {rows.length > 0 && (
                <div className="pro-toolbar">
                  <div className="pro-filter-group" role="tablist" aria-label="Filter rows">
                    <button
                      className={`pro-filter-btn${filter === 'all' ? ' is-active' : ''}`}
                      onClick={() => setFilter('all')}
                    >
                      All {rows.length}
                    </button>
                    {reviewCount > 0 && (
                      <button
                        className={`pro-filter-btn${filter === 'review' ? ' is-active' : ''}`}
                        onClick={() => setFilter('review')}
                      >
                        Review {reviewCount}
                      </button>
                    )}
                    {structures.map((s) => (
                      <button
                        key={s}
                        className={`pro-filter-btn${filter === `s:${s}` ? ' is-active' : ''}`}
                        onClick={() => setFilter(`s:${s}`)}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                  {downloads.length > 0 && (
                    <div className="pro-downloads">
                      {downloads.map((a) => (
                        <a key={a.name} href={proArtifactUrl(a.download_url)} target="_blank" rel="noreferrer">
                          {a.name}
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {rows.length === 0 ? (
                <div className="empty-hint">No bars extracted for this job.</div>
              ) : (
                <div className="table-wrap">
                  <table className="barlist">
                    <thead>
                      <tr>
                        {DISPLAY_COLS.map((c) => <th key={c.key}>{c.label}</th>)}
                        <th>Review</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredRows.map((r, i) => (
                        <tr key={i} className={isTruthyFlag(r.NeedsReview) ? 'row-review' : ''}>
                          {DISPLAY_COLS.map((c) => (
                            <td key={c.key} className={['DimA', 'DimB', 'DimC', 'DimG', 'Quantity'].includes(c.key) ? 'mono dim' : ''}>
                              {String(r[c.key] ?? '')}
                            </td>
                          ))}
                          <td className="col-notes">{isTruthyFlag(r.NeedsReview) ? String(r.NeedsReviewReason ?? 'flagged') : ''}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </>
      )}
    </main>
  )
}
