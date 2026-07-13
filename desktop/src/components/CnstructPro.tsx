import { useEffect, useMemo, useRef, useState } from 'react'
import {
  proHealthOk, uploadProJob, pollProJob, getProArtifacts, getProRows,
  proArtifactUrl, proPageImageUrl, proXlsxUrl, overrideProRow, acceptProRows,
} from '../proApi'
import type { ProJob, ProArtifact, ProRow } from '../proApi'

const MODELS = [
  { value: 'claude-sonnet-4-5-20250929', label: 'Claude 4.5' },
  { value: 'claude-sonnet-4-6', label: 'Claude 4.6' },
]

// Compact columns for the review list (the drawing pane carries the visual
// context; full per-row detail lives in the evidence panel on selection).
const COMPACT_COLS: { key: string; label: string; mono?: boolean; dim?: boolean }[] = [
  { key: 'BarMark', label: 'Mark', mono: true },
  { key: 'BarSize', label: 'Size', mono: true },
  { key: 'Quantity', label: 'Qty', mono: true, dim: true },
  { key: 'BendChartType', label: 'Type', mono: true },
  { key: 'CutLengthFinal', label: 'Length', mono: true },
]

// Fields an estimator can correct in place. Each save PATCHes an override —
// the underlying barlist.csv is never rewritten, so the original extraction
// stays auditable and the correction is a recorded (predicted, corrected) pair.
const EDIT_FIELDS: { key: string; label: string }[] = [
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
]

// Best-effort parse of the LLM-returned row bbox (image pixels: x, y, w, h).
// Often absent — the column exists but the model doesn't always return a box,
// so the overlay is a bonus, not the primary evidence.
function parseBBox(raw: unknown): { x: number; y: number; w: number; h: number } | null {
  if (raw == null) return null
  const s = String(raw).trim()
  if (!s || s.toLowerCase() === 'nan') return null
  const nums = s.match(/-?\d+(?:\.\d+)?/g)
  if (!nums || nums.length < 4) return null
  const [x, y, w, h] = nums.slice(0, 4).map(Number)
  if (![x, y, w, h].every(Number.isFinite) || w <= 0 || h <= 0) return null
  return { x, y, w, h }
}

const TRUTHY = new Set(['true', '1', 'yes'])
function isTruthyFlag(v: unknown): boolean {
  return TRUTHY.has(String(v ?? '').trim().toLowerCase())
}

function flaggedReason(r: ProRow): string {
  return isTruthyFlag(r.NeedsReview) ? String(r.NeedsReviewReason ?? 'flagged') : ''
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
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null)
  const [pageNum, setPageNum] = useState<number>(1)
  const [imgNat, setImgNat] = useState<{ w: number; h: number } | null>(null)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [feedGold, setFeedGold] = useState(true)
  const [saving, setSaving] = useState(false)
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

  const docPages = useMemo(() => {
    const seen = new Set<number>()
    for (const r of rows ?? []) {
      const p = Number(r.PageNumber)
      if (Number.isFinite(p) && p > 0) seen.add(p)
    }
    return Array.from(seen).sort((a, b) => a - b)
  }, [rows])
  const activePage = docPages.includes(pageNum) ? pageNum : (docPages[0] ?? 1)

  const selectedRow = useMemo(
    () => (rows && selectedIdx != null ? rows.find((r) => Number(r._row_idx) === selectedIdx) ?? null : null),
    [rows, selectedIdx],
  )
  const selBox = selectedRow ? parseBBox(selectedRow.BBox) : null

  function selectRow(r: ProRow) {
    setSelectedIdx(Number(r._row_idx))
    setEditing(false)
    const p = Number(r.PageNumber)
    if (Number.isFinite(p) && p > 0) setPageNum(p)
  }

  function startEdit() {
    if (!selectedRow) return
    const d: Record<string, string> = {}
    for (const f of EDIT_FIELDS) d[f.key] = String(selectedRow[f.key] ?? '')
    setDraft(d)
    setEditing(true)
  }

  async function refreshRows(jobId: string) {
    const data = await getProRows(jobId)
    setRows(data.rows)
  }

  async function saveEdit() {
    if (!job || !selectedRow || selectedIdx == null) return
    const changed = EDIT_FIELDS.filter(
      (f) => (draft[f.key] ?? '') !== String(selectedRow[f.key] ?? ''),
    )
    if (changed.length === 0) { setEditing(false); return }
    setSaving(true)
    setError(null)
    try {
      for (const f of changed) {
        await overrideProRow(job.job_id, selectedIdx, f.key, draft[f.key] ?? '', feedGold)
      }
      await refreshRows(job.job_id)
      setEditing(false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function acceptFlagged() {
    if (!job) return
    setSaving(true)
    setError(null)
    try {
      await acceptProRows(job.job_id, true)
      await refreshRows(job.job_id)
      if (filter === 'review') setFilter('all')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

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
    setSelectedIdx(null)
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
    setSelectedIdx(null)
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
        setSelectedIdx(null)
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
                  {reviewCount > 0 && (
                    <button className="btn-source" onClick={acceptFlagged} disabled={saving}>
                      Accept flagged ({reviewCount})
                    </button>
                  )}
                  <div className="pro-downloads">
                    <a href={proXlsxUrl(job.job_id)} target="_blank" rel="noreferrer">barlist.xlsx</a>
                    {downloads.map((a) => (
                      <a key={a.name} href={proArtifactUrl(a.download_url)} target="_blank" rel="noreferrer">
                        {a.name}
                      </a>
                    ))}
                  </div>
                </div>
              )}

              {rows.length === 0 ? (
                <div className="empty-hint">No bars extracted for this job.</div>
              ) : (
                <div className="pro-review">
                  <div className="pro-doc">
                    {docPages.length > 1 && (
                      <div className="pro-doc-tabs">
                        {docPages.map((p) => (
                          <button
                            key={p}
                            className={`pro-filter-btn${p === activePage ? ' is-active' : ''}`}
                            onClick={() => setPageNum(p)}
                          >
                            Page {p}
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="pro-doc-canvas">
                      <img
                        src={proPageImageUrl(job.job_id, activePage)}
                        alt={`Sheet page ${activePage}`}
                        onLoad={(e) => setImgNat({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
                      />
                      {selBox && imgNat && Number(selectedRow?.PageNumber) === activePage && (
                        <div
                          className="pro-bbox"
                          style={{
                            left: `${(selBox.x / imgNat.w) * 100}%`,
                            top: `${(selBox.y / imgNat.h) * 100}%`,
                            width: `${(selBox.w / imgNat.w) * 100}%`,
                            height: `${(selBox.h / imgNat.h) * 100}%`,
                          }}
                        />
                      )}
                    </div>
                  </div>

                  <div className="pro-list">
                    <table className="barlist pro-compact">
                      <thead>
                        <tr>
                          {COMPACT_COLS.map((c) => <th key={c.key}>{c.label}</th>)}
                          <th aria-label="Review flag"></th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredRows.map((r) => {
                          const idx = Number(r._row_idx)
                          const flagged = isTruthyFlag(r.NeedsReview)
                          const isSel = idx === selectedIdx
                          return (
                            <tr
                              key={idx}
                              className={`pro-row${flagged ? ' row-review' : ''}${isSel ? ' is-selected' : ''}`}
                              onClick={() => selectRow(r)}
                            >
                              {COMPACT_COLS.map((c) => (
                                <td key={c.key} className={`${c.mono ? 'mono' : ''}${c.dim ? ' dim' : ''}`}>
                                  {String(r[c.key] ?? '')}
                                  {c.key === 'BarMark' && r._overridden === true && (
                                    <span className="pro-edited-mark" title="Edited — original extraction preserved underneath">*</span>
                                  )}
                                </td>
                              ))}
                              <td className="pro-flag-cell">{flagged ? '⚠' : ''}</td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>

                    {selectedRow ? (
                      <div className="pro-evidence">
                        <div className="pro-evidence-head">
                          <span>
                            Mark {String(selectedRow.BarMark ?? '—')} · {String(selectedRow.BarSize ?? '')} · {String(selectedRow.Quantity ?? '')}×
                            {selectedRow._overridden === true && <span className="pro-edited-chip">edited</span>}
                          </span>
                          {!editing ? (
                            <button className="btn-source" onClick={startEdit}>Edit</button>
                          ) : (
                            <span className="pro-edit-actions">
                              <button className="btn-source" onClick={saveEdit} disabled={saving}>
                                {saving ? 'Saving…' : 'Save'}
                              </button>
                              <button className="btn-source" onClick={() => setEditing(false)} disabled={saving}>
                                Cancel
                              </button>
                            </span>
                          )}
                        </div>

                        {editing ? (
                          <>
                            <div className="pro-edit-grid">
                              {EDIT_FIELDS.map((f) => (
                                <div key={f.key}>
                                  <label htmlFor={`pro-edit-${f.key}`}>{f.label}</label>
                                  <input
                                    id={`pro-edit-${f.key}`}
                                    type="text"
                                    value={draft[f.key] ?? ''}
                                    onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
                                  />
                                </div>
                              ))}
                            </div>
                            <label className="pro-feed-gold">
                              <input
                                type="checkbox"
                                checked={feedGold}
                                onChange={(e) => setFeedGold(e.target.checked)}
                              />
                              Use this correction to improve future extractions
                            </label>
                          </>
                        ) : (
                          <dl className="pro-evidence-dl">
                            <dt>Location</dt>
                            <dd>{String(selectedRow.Location || '—')}</dd>
                            <dt>Dims</dt>
                            <dd className="mono">
                              A {String(selectedRow.DimA || '—')} · B {String(selectedRow.DimB || '—')} · C {String(selectedRow.DimC || '—')} · G {String(selectedRow.DimG || '—')} · L {String(selectedRow.CutLengthFinal || '—')}
                            </dd>
                            <dt>Detail</dt>
                            <dd>{String(selectedRow.GoverningDetailRef || '—')} · {String(selectedRow.PlanViewRef || '—')}</dd>
                            <dt>Evidence</dt>
                            <dd>{String(selectedRow.EvidenceText || '—')}</dd>
                          </dl>
                        )}

                        {flaggedReason(selectedRow) && (
                          <div className="pro-evidence-flag">⚠ {flaggedReason(selectedRow)}</div>
                        )}
                        {!editing && !selBox && (
                          <div className="pro-evidence-note">
                            No pixel region captured for this bar — evidence shown from the extraction, not a box on the sheet.
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="pro-evidence pro-evidence-empty">
                        Select a bar to see its drawing evidence.
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </>
      )}
    </main>
  )
}
