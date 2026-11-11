import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import type { ReviewDraftState } from '../lib/drafts'
import type { Bar } from '../types'
import type { ReviewRowIn } from '../api'

// Review & Correct. A correction is the difference between Vista's generated
// row (kept untouched in `original` / `sourceBar`) and the detailer's accepted
// row. Save changes, Export reviewed CSV and Done all persist the SAME review
// session (App keys it by the engine run), so a correction always reaches
// Weekly Review — as a detailer correction awaiting review, never as gold.

type FieldKey =
  | 'mark' | 'size' | 'qty' | 'length' | 'shape' | 'bend'
  | 'a' | 'b' | 'c' | 'd' | 'g' | 'h' | 'j' | 'k' | 'o' | 'notes'

const FIELD_KEYS: FieldKey[] = [
  'mark', 'size', 'qty', 'length', 'shape', 'bend',
  'a', 'b', 'c', 'd', 'g', 'h', 'j', 'k', 'o', 'notes',
]
const LEG_KEYS = ['a', 'b', 'c', 'd', 'g'] as const
const OPT_KEYS = ['h', 'j', 'k', 'o'] as const

interface DraftRow {
  key: number
  status: 'kept' | 'deleted' | 'added'
  note: string
  noteOpen: boolean
  fields: Record<FieldKey, string>
  original: Record<FieldKey, string> | null
  // The engine's original Bar, kept so Done can rebuild an edited Bar without
  // losing the fields the review grid doesn't show (shape_uri, source_rule, …).
  // null for rows added by hand in review.
  sourceBar: Bar | null
  ref: string
  reviewFlag: string
}

function barToFields(b: Bar): Record<FieldKey, string> {
  return {
    mark: b.mark,
    size: b.size,
    qty: String(b.qty),
    length: b.length,
    shape: b.shape,
    bend: b.bend_type || b.bend_num || '',
    a: b.legs.a?.fmt || '',
    b: b.legs.b?.fmt || '',
    c: b.legs.c?.fmt || '',
    d: b.legs.d?.fmt || '',
    g: b.legs.g?.fmt || '',
    j: b.legs.j?.fmt || '',
    k: b.legs.k?.fmt || '',
    h: b.legs.h?.fmt || '',
    o: b.legs.o?.fmt || '',
    notes: b.notes,
  }
}

function emptyFields(): Record<FieldKey, string> {
  const f = {} as Record<FieldKey, string>
  for (const k of FIELD_KEYS) f[k] = ''
  f.shape = 'Str'
  f.qty = '1'
  return f
}

function isEdited(r: DraftRow): boolean {
  return r.original !== null && FIELD_KEYS.some((k) => r.fields[k] !== r.original![k])
}

// All leg columns the review grid can edit, in Bar.legs order.
const EDIT_LEG_KEYS = ['a', 'b', 'c', 'd', 'g', 'h', 'j', 'k', 'o'] as const

// Rebuild a Bar from an edited draft row, so pressing Done shows the
// corrections in the barlist. Starts from the original Bar (when there is one)
// to keep the fields the grid doesn't expose, then overlays the edited cells.
function draftToBar(r: DraftRow): Bar {
  const base = r.sourceBar
  const legs = { ...(base?.legs ?? {}) } as Bar['legs']
  const editFields = { ...(base?.edit_fields ?? {}) }
  if (r.fields.length.trim() !== base?.length) editFields.length = r.fields.length.trim()
  for (const k of EDIT_LEG_KEYS) {
    const fmt = r.fields[k].trim()
    const prev = base?.legs[k]
    // Keep raw source inches; send changed text for strict server parsing.
    // A leg the source bar never carried (e.g. H on a bar saved before H
    // existed) reads as blank, so an untouched blank cell is not an edit.
    if (fmt !== (prev?.fmt ?? '')) editFields[k] = fmt
    legs[k] = { fmt, in: prev?.in ?? null }
  }
  const shape = r.fields.shape.trim()
  const bend = r.fields.bend.trim()
  // A changed shape makes the cached shape thumbnail wrong — drop it so the
  // table falls back to rendering the edited shape text.
  const shapeUri = base && shape === base.shape ? base.shape_uri : ''
  return {
    ...base,
    edit_fields: editFields,
    trust_state: isEdited(r) ? 'HUMAN_EDITED' : base?.trust_state,
    mark: r.fields.mark.trim(),
    size: r.fields.size.trim(),
    qty: Number(r.fields.qty),
    length_in: base?.length_in ?? 0,
    length: r.fields.length.trim(),
    shape,
    bend_type: base && r.fields.bend === barToFields(base).bend ? base.bend_type : bend,
    shape_uri: shapeUri,
    bend_num: bend,
    legs,
    notes: r.fields.notes,
    ref: r.ref,
    review_flag: r.reviewFlag,
    source_rule: base?.source_rule ?? '',
  }
}

// Detailer-facing field names for the change summary.
const FIELD_LABEL: Record<FieldKey, string> = {
  mark: 'Mark', size: 'Size', qty: 'Quantity', length: 'Length', shape: 'Shape', bend: 'Bend #',
  a: 'A', b: 'B', c: 'C', d: 'D', g: 'G', h: 'H', j: 'J', k: 'K', o: 'O', notes: 'Notes',
}

// One line of "what changed": a field edit, an added or deleted bar, or a note.
interface ReviewChange {
  id: string
  mark: string
  kind: 'field' | 'added' | 'deleted' | 'note'
  label: string
  vista: string
  detailer: string
}

function rowMark(r: DraftRow): string {
  return (r.original?.mark || r.fields.mark || '').trim() || 'new bar'
}

function barSummary(f: Record<FieldKey, string>): string {
  return [f.size, f.qty && `qty ${f.qty}`, f.length, f.shape].filter(Boolean).join(' · ')
}

function reviewChanges(rows: DraftRow[]): ReviewChange[] {
  const out: ReviewChange[] = []
  for (const r of rows) {
    const mark = rowMark(r)
    if (r.status === 'added') {
      out.push({ id: `${r.key}:added`, mark, kind: 'added', label: '', vista: '', detailer: barSummary(r.fields) })
    } else if (r.status === 'deleted') {
      out.push({ id: `${r.key}:deleted`, mark, kind: 'deleted', label: '', vista: barSummary(r.original ?? r.fields), detailer: '' })
    } else if (r.original) {
      for (const k of FIELD_KEYS) {
        if (r.fields[k] !== r.original[k]) {
          out.push({ id: `${r.key}:${k}`, mark, kind: 'field', label: FIELD_LABEL[k], vista: r.original[k], detailer: r.fields[k] })
        }
      }
    }
    if (r.status !== 'deleted' && r.note.trim()) {
      out.push({ id: `${r.key}:note`, mark, kind: 'note', label: 'Note', vista: '', detailer: r.note.trim() })
    }
  }
  return out
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

interface Props {
  bars: Bar[]
  onDraftChange?: () => void
  selectedRowId?: string
  onSelectSource?: (id: string) => void
  saving: boolean
  exporting: boolean
  // Persist this correction session (idempotent upsert, see App). Resolves
  // true once the changes are stored for Weekly Review.
  onSave: (rows: ReviewRowIn[], overallNote: string) => Promise<boolean>
  onExportReviewed: (bars: Bar[]) => Promise<void> | void
  // Leave review mode. Non-null bars are the corrected list to write back into
  // the barlist; null means nothing was changed, so just close.
  onDone: (bars: Bar[] | null) => void
  // Draft recovery (Phase 1E): start from a stored review draft instead of the
  // engine rows, and report the review state whenever it changes.
  initialDraft?: ReviewDraftState | null
  onDraftState?: (state: ReviewDraftState) => void
}

function restoredRows(d: ReviewDraftState | null | undefined): DraftRow[] | null {
  if (!d || !Array.isArray(d.rows)) return null
  const ok = d.rows.every((r) => {
    const x = r as DraftRow
    return x && typeof x.key === 'number' && typeof x.fields === 'object' && x.fields !== null
      && (x.status === 'kept' || x.status === 'deleted' || x.status === 'added')
  })
  return ok ? (d.rows as DraftRow[]).map((r) => ({ ...r, noteOpen: false })) : null
}

export default function ReviewTable({
  bars, saving, exporting, onSave, onExportReviewed, onDone,
  onDraftChange, selectedRowId, onSelectSource, initialDraft, onDraftState,
}: Props) {
  const [seed] = useState(() => {
    const r = restoredRows(initialDraft)
    return r && initialDraft ? { rows: r, draft: initialDraft } : null
  })
  const [rows, setRows] = useState<DraftRow[]>(() => seed?.rows ??
    bars.map((b, i) => ({
      key: i,
      status: 'kept' as const,
      note: '',
      noteOpen: false,
      fields: barToFields(b),
      original: barToFields(b),
      sourceBar: b,
      ref: b.ref,
      reviewFlag: b.review_flag,
    })),
  )
  const [nextKey, setNextKey] = useState(() => seed ? Math.max(seed.draft.nextKey, ...seed.rows.map(r => r.key + 1)) : bars.length)
  const [overallNote, setOverallNote] = useState(() => seed?.draft.overallNote ?? '')
  const [showChanges, setShowChanges] = useState(false)
  const [saveFailed, setSaveFailed] = useState(false)
  // What the store holds for this session. Nothing is stored until there is
  // something to store, so "no edits" never creates a correction.
  const emptyFingerprint = useMemo(() => JSON.stringify({ rows: [], note: '' }), [])
  const [savedFingerprint, setSavedFingerprint] = useState(() => seed?.draft.savedFingerprint ?? emptyFingerprint)
  const inFlight = useRef<Promise<boolean> | null>(null)

  const optKeys = useMemo(
    () => OPT_KEYS.filter((k) => rows.some((r) => r.fields[k] || r.original?.[k])),
    [rows],
  )

  const changes = useMemo(() => reviewChanges(rows), [rows])
  const changeCount = changes.length + (overallNote.trim() ? 1 : 0)
  const barChanged = rows.some((r) => r.status !== 'kept' || isEdited(r))

  // Only touched rows enter the review. Unchanged rows imply nothing.
  function buildReviewRows(): ReviewRowIn[] {
    const out: ReviewRowIn[] = []
    for (const r of rows) {
      const note = r.note.trim()
      const source_row_id = r.sourceBar?.source_row_id ?? ''
      if (r.status === 'deleted') {
        out.push({ mark: r.original?.mark ?? '', status: 'deleted', note,
                   original: r.original, corrected: null, source_row_id })
      } else if (r.status === 'added') {
        out.push({ mark: r.fields.mark, status: 'added', note,
                   original: null, corrected: { ...r.fields }, source_row_id: '' })
      } else if (isEdited(r) || note) {
        out.push({ mark: r.fields.mark, status: 'edited', note,
                   original: r.original, corrected: { ...r.fields }, source_row_id })
      }
    }
    return out
  }
  const reviewRows = buildReviewRows()
  const fingerprint = JSON.stringify({ rows: reviewRows, note: overallNote.trim() })
  const dirty = fingerprint !== savedFingerprint

  const reportDraft = useRef(onDraftState)
  useEffect(() => { reportDraft.current = onDraftState })
  useEffect(() => {
    reportDraft.current?.({ rows, nextKey, overallNote, savedFingerprint, fingerprint, changeCount })
  }, [rows, nextKey, overallNote, savedFingerprint, fingerprint, changeCount])

  const status = saving ? 'Saving…'
    : saveFailed && dirty ? 'Changes couldn’t be saved. Try again.'
    : dirty && changeCount ? `${plural(changeCount, 'unsaved change')}`
    : dirty ? 'Changes undone. Save to update'
    : changeCount ? '✓ Changes saved'
    : 'No changes'
  const statusTone = dirty ? 'is-unsaved' : changeCount ? 'is-saved' : ''

  // Persist the session if it differs from what is stored. Every completion
  // action goes through here, so an export or Done can never drop an edit,
  // and nothing unchanged is ever written twice.
  async function persist(): Promise<boolean> {
    if (inFlight.current) await inFlight.current
    const snapshot = JSON.stringify({ rows: buildReviewRows(), note: overallNote.trim() })
    if (snapshot === savedFingerprint) return true
    const run = (async () => {
      const ok = await onSave(buildReviewRows(), overallNote.trim())
      if (ok) { setSavedFingerprint(snapshot); setSaveFailed(false) } else setSaveFailed(true)
      return ok
    })()
    inFlight.current = run
    try { return await run } finally { inFlight.current = null }
  }

  function currentBars() {
    return rows.filter((r) => r.status !== 'deleted').map(draftToBar)
  }

  function touched() {
    setSaveFailed(false)
    onDraftChange?.()
  }

  function patchRow(key: number, patch: Partial<DraftRow>) {
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))
  }

  function setField(key: number, field: FieldKey, value: string) {
    touched()
    setRows((rs) => rs.map((r) =>
      r.key === key ? { ...r, fields: { ...r.fields, [field]: value } } : r,
    ))
  }

  function toggleDelete(r: DraftRow) {
    touched()
    if (r.status === 'added') {
      // An added row never existed — striking it just removes it.
      setRows((rs) => rs.filter((x) => x.key !== r.key))
    } else {
      patchRow(r.key, { status: r.status === 'deleted' ? 'kept' : 'deleted' })
    }
  }

  function addRow() {
    touched()
    setRows((rs) => [...rs, {
      key: nextKey,
      status: 'added',
      note: '',
      noteOpen: false,
      fields: emptyFields(),
      original: null,
      sourceBar: null,
      ref: '',
      reviewFlag: '',
    }])
    setNextKey((k) => k + 1)
  }

  async function exportReviewed() {
    if (!(await persist())) return
    await onExportReviewed(currentBars())
  }

  async function done() {
    // Unsaved edits are stored first; if that fails, stay here with them.
    if (!(await persist())) return
    onDone(barChanged ? currentBars() : null)
  }

  const colCount = 6 + LEG_KEYS.length + optKeys.length + 2

  function cellInput(r: DraftRow, field: FieldKey, cls = '') {
    const changed = r.original !== null && r.fields[field] !== r.original[field]
    if (r.status === 'deleted') {
      return <span className="rt-dead mono">{r.fields[field]}</span>
    }
    const vista = r.original?.[field] || '(blank)'
    const input = (
      <input
        className={`rt-in ${cls}${changed ? ' is-changed' : ''}`}
        type="text"
        value={r.fields[field]}
        onChange={(e) => setField(r.key, field, e.target.value)}
        title={changed ? `Vista: ${vista} → Changed: ${r.fields[field] || '(blank)'}` : undefined}
        aria-label={`${field} for ${r.fields.mark || 'new bar'}`}
      />
    )
    if (!changed) return input
    return (
      <span className="rt-changed">
        {input}
        <span className="rt-was" aria-label={`Vista value ${vista}`}>Vista {vista}</span>
      </span>
    )
  }

  // Group the change lines by bar for the "Review changes" list.
  const grouped = useMemo(() => {
    const m = new Map<string, ReviewChange[]>()
    for (const c of changes) {
      const list = m.get(c.mark)
      if (list) list.push(c)
      else m.set(c.mark, [c])
    }
    return [...m.entries()]
  }, [changes])

  return (
    <div className="review-wrap">
      <div className="table-wrap">
        <table className="barlist review-table">
          <thead>
            <tr>
              <th>Mark</th>
              <th>Size</th>
              <th>Qty</th>
              <th>Length</th>
              <th>Shape</th>
              <th>Bend #</th>
              {LEG_KEYS.map((k) => <th key={k}>{k.toUpperCase()}</th>)}
              {optKeys.map((k) => <th key={k}>{k.toUpperCase()}</th>)}
              <th className="col-notes">Notes</th>
              <th aria-label="Row actions"></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <Fragment key={r.key}>
                <tr className={
                  `rt-row${r.status === 'deleted' ? ' rt-row-deleted' : ''}` +
                  `${r.status === 'added' ? ' rt-row-added' : ''}${r.sourceBar?.source_row_id && r.sourceBar.source_row_id === selectedRowId ? ' review-source-selected' : ''}`
                } onFocus={() => r.sourceBar?.source_row_id && onSelectSource?.(r.sourceBar.source_row_id)}>
                  <td>{cellInput(r, 'mark', 'rt-in-sm mono')}</td>
                  <td>{cellInput(r, 'size', 'rt-in-xs')}</td>
                  <td>{cellInput(r, 'qty', 'rt-in-xs')}</td>
                  <td>{cellInput(r, 'length', 'rt-in-sm mono')}</td>
                  <td>{cellInput(r, 'shape', 'rt-in-xs')}</td>
                  <td>{cellInput(r, 'bend', 'rt-in-xs')}</td>
                  {LEG_KEYS.map((k) => <td key={k}>{cellInput(r, k, 'rt-in-sm mono')}</td>)}
                  {optKeys.map((k) => <td key={k}>{cellInput(r, k, 'rt-in-sm mono')}</td>)}
                  <td className="col-notes">{cellInput(r, 'notes', 'rt-in-notes')}</td>
                  <td className="rt-actions">
                    <button
                      className={`rt-btn${r.note.trim() ? ' has-note' : ''}`}
                      onClick={() => patchRow(r.key, { noteOpen: !r.noteOpen })}
                      title={r.note.trim() ? `Note: ${r.note}` : 'Add a note about this bar'}
                      aria-label={`Note for ${r.fields.mark || 'new bar'}`}
                    >✎</button>
                    <button
                      className="rt-btn"
                      onClick={() => toggleDelete(r)}
                      title={r.status === 'deleted' ? 'Restore this bar' : 'Delete this bar'}
                      aria-label={`${r.status === 'deleted' ? 'Restore' : 'Delete'} ${r.fields.mark || 'new bar'}`}
                    >{r.status === 'deleted' ? '↺' : '✕'}</button>
                  </td>
                </tr>
                {r.noteOpen && r.status !== 'deleted' && (
                  <tr className="rt-note-row">
                    <td colSpan={colCount}>
                      <input
                        className="rt-note-in"
                        type="text"
                        value={r.note}
                        placeholder={`Why did ${r.fields.mark || 'this bar'} need changing? (optional)`}
                        onChange={(e) => { touched(); patchRow(r.key, { note: e.target.value }) }}
                        autoFocus
                      />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      <section className="rc-panel" aria-label="Review & Correct">
        <div className="rc-head">
          <h3 className="rc-title">Review &amp; Correct</h3>
          <span className={`rc-status ${statusTone}`} role="status">{status}</span>
        </div>
        <p className="rc-lede">Review the generated barlist. Make any changes needed before export.</p>
        <div className="rc-actions">
          <div className="rc-actions-edit">
            <button className="btn-export" onClick={addRow}>+ Add bar</button>
            <button className="btn-export" onClick={() => setShowChanges((v) => !v)}
              aria-expanded={showChanges} disabled={!changeCount && !showChanges}>
              {showChanges ? 'Hide changes' : 'Review changes'}
            </button>
            <button className="btn-export" onClick={() => void persist()} disabled={saving || !dirty}>
              Save changes
            </button>
          </div>
          <div className="rc-actions-finish">
            <button className="btn-export" onClick={() => void exportReviewed()} disabled={exporting || saving}>
              {exporting ? 'Exporting…' : 'Export reviewed CSV'}
            </button>
            <button className="btn-export-main" onClick={() => void done()} disabled={saving}>Done</button>
          </div>
        </div>

        {showChanges && (
          <div className="rc-changes" aria-label="Changes">
            {grouped.length === 0 && <p className="rc-empty">No changes. The barlist matches Vista.</p>}
            {grouped.map(([mark, list]) => (
              <div key={mark} className="rc-group">
                <div className="rc-group-mark">{
                  list[0].kind === 'added' ? `Added bar ${mark}`
                  : list[0].kind === 'deleted' ? `Removed bar ${mark}`
                  : `Mark ${mark}`}</div>
                {list.map((c) => (
                  <div key={c.id} className={`rc-line rc-${c.kind}`}>
                    <span className="rc-label">{c.label}</span>
                    {c.kind === 'field' ? (
                      <span className="rc-diff mono">
                        <span className="rc-vista" title="Vista's value">{c.vista || '(blank)'}</span>
                        <span className="rc-arrow" aria-hidden="true"> → </span>
                        <span className="rc-new" title="Your value">{c.detailer || '(blank)'}</span>
                      </span>
                    ) : c.kind === 'note' ? (
                      <span className="rc-note">“{c.detailer}”</span>
                    ) : (
                      <span className="rc-diff mono">{c.kind === 'added' ? c.detailer : c.vista}</span>
                    )}
                  </div>
                ))}
              </div>
            ))}
            <input
              className="review-overall-note"
              type="text"
              value={overallNote}
              placeholder="Note about these changes (optional)"
              aria-label="Note about these changes"
              onChange={(e) => { touched(); setOverallNote(e.target.value) }}
            />
          </div>
        )}
      </section>
    </div>
  )
}
