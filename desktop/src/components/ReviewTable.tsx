import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import type { Bar } from '../types'
import type { ClassicCheck, ClassicCorrection, ReviewRowIn } from '../api'

// Human review drafts are not gold. Validated CSV export records source-bound corrections.

type FieldKey =
  | 'mark' | 'size' | 'qty' | 'length' | 'shape' | 'bend'
  | 'a' | 'b' | 'c' | 'd' | 'g' | 'j' | 'k' | 'o' | 'notes'

const FIELD_KEYS: FieldKey[] = [
  'mark', 'size', 'qty', 'length', 'shape', 'bend',
  'a', 'b', 'c', 'd', 'g', 'j', 'k', 'o', 'notes',
]
const LEG_KEYS = ['a', 'b', 'c', 'd', 'g'] as const
const OPT_KEYS = ['j', 'k', 'o'] as const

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
const EDIT_LEG_KEYS = ['a', 'b', 'c', 'd', 'g', 'j', 'k', 'o'] as const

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
    if (fmt !== prev?.fmt) editFields[k] = fmt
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

interface Props {
  bars: Bar[]
  onCheck?: (bars: Bar[], signal: AbortSignal) => Promise<ClassicCheck>
  onConfirm?: (correction: ClassicCorrection, signal: AbortSignal) => Promise<ClassicCorrection>
  onDraftChange?: () => void
  selectedRowId?: string
  onSelectSource?: (id: string) => void
  saving: boolean
  exporting: boolean
  savedId: number | null
  onSave: (rows: ReviewRowIn[], overallNote: string) => void
  onExportReviewed: (bars: Bar[]) => void
  // Leave review mode. Non-null bars are the corrected list to write back into
  // the barlist; null means nothing was changed, so just close.
  onDone: (bars: Bar[] | null) => void
}

export default function ReviewTable({
  bars, saving, exporting, savedId, onSave, onExportReviewed, onDone,
  onCheck, onConfirm, onDraftChange, selectedRowId, onSelectSource,
}: Props) {
  const [checked, setChecked] = useState<ClassicCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [checkError, setCheckError] = useState('')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => { request.current?.abort() }, [])
  const [rows, setRows] = useState<DraftRow[]>(() =>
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
  const [nextKey, setNextKey] = useState(bars.length)
  const [overallNote, setOverallNote] = useState('')

  const optKeys = useMemo(
    () => OPT_KEYS.filter((k) => rows.some((r) => r.fields[k] || r.original?.[k])),
    [rows],
  )

  const stats = useMemo(() => ({
    edited: rows.filter((r) => r.status === 'kept' && isEdited(r)).length,
    added: rows.filter((r) => r.status === 'added').length,
    deleted: rows.filter((r) => r.status === 'deleted').length,
  }), [rows])
  const hasCorrections = stats.edited + stats.added + stats.deleted > 0
    || rows.some((r) => r.note.trim() !== '') || overallNote.trim() !== ''

  const structuralEdit = stats.added > 0 || stats.deleted > 0
  function currentBars() {
    return rows.filter(r => r.status !== 'deleted').map(r => {
      const bar = draftToBar(r)
      const state = checked?.rows.find(item => item.source_row_id === bar.source_row_id)
      return state ? { ...bar, trust_state: state.trust_state } : bar
    })
  }
  function invalidateCheck() {
    request.current?.abort()
    setChecked(null)
    setCheckError('')
    onDraftChange?.()
  }
  async function checkOrConfirm(correction?: ClassicCorrection) {
    if (!onCheck || structuralEdit || busy) return
    const controller = new AbortController()
    request.current?.abort()
    request.current = controller
    setBusy(true)
    setCheckError('')
    try {
      // Recheck through the existing export boundary before confirmation:
      // stale engine/input/run versions must still pass its authoritative gates.
      let latest = await onCheck(currentBars(), controller.signal)
      if (controller.signal.aborted) return
      setChecked(latest)
      if (correction && onConfirm) {
        const matching = latest.corrections.find(c => c.id === correction.id
          && c.source_row_id === correction.source_row_id && c.source_run_id === correction.source_run_id
          && c.source_input_revision === correction.source_input_revision)
        if (!matching) throw new Error('This correction changed. Review the checked values before confirming.')
        const confirmed = await onConfirm(matching, controller.signal)
        if (controller.signal.aborted) return
        latest = { ...latest, corrections: latest.corrections.map(c => c.id === confirmed.id ? confirmed : c),
          rows: latest.rows.map(r => r.correction_id === confirmed.id ? { ...r, trust_state: 'HUMAN_CONFIRMED' } : r) }
        setChecked(latest)
      }
    } catch (error) {
      if (!controller.signal.aborted) { setChecked(null); setCheckError((error as Error).message) }
    } finally { if (!controller.signal.aborted) setBusy(false) }
  }

  function downloadCandidates() {
    const candidates = checked?.corrections.filter(c => c.reviewed) ?? []
    if (!candidates.length) return
    const url = URL.createObjectURL(new Blob([JSON.stringify({ schema_version: 1, gold: false, candidates }, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'classic-reviewed-candidates.json'
    link.click()
    URL.revokeObjectURL(url)
  }

  function patchRow(key: number, patch: Partial<DraftRow>) {
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))
  }

  function setField(key: number, field: FieldKey, value: string) {
    invalidateCheck()
    setRows((rs) => rs.map((r) =>
      r.key === key ? { ...r, fields: { ...r.fields, [field]: value } } : r,
    ))
  }

  function toggleDelete(r: DraftRow) {
    invalidateCheck()
    if (r.status === 'added') {
      // An added row never existed — striking it just removes it.
      setRows((rs) => rs.filter((x) => x.key !== r.key))
    } else {
      patchRow(r.key, { status: r.status === 'deleted' ? 'kept' : 'deleted' })
    }
  }

  function addRow() {
    invalidateCheck()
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

  // Only touched rows enter the legacy review draft. Unchanged rows do not
  // imply confirmation. Validated correction evidence is captured at export.
  function buildReviewRows(): ReviewRowIn[] {
    const out: ReviewRowIn[] = []
    for (const r of rows) {
      const note = r.note.trim()
      if (r.status === 'deleted') {
        out.push({ mark: r.original?.mark ?? '', status: 'deleted', note,
                   original: r.original, corrected: null })
      } else if (r.status === 'added') {
        out.push({ mark: r.fields.mark, status: 'added', note,
                   original: null, corrected: { ...r.fields } })
      } else if (isEdited(r) || note) {
        out.push({ mark: r.fields.mark, status: 'edited', note,
                   original: r.original, corrected: { ...r.fields } })
      }
    }
    return out
  }

  function exportReviewed() {
    onExportReviewed(currentBars())
  }

  const colCount = 6 + LEG_KEYS.length + optKeys.length + 2

  function cellInput(r: DraftRow, field: FieldKey, cls = '') {
    const changed = r.original !== null && r.fields[field] !== r.original[field]
    if (r.status === 'deleted') {
      return <span className="rt-dead mono">{r.fields[field]}</span>
    }
    return (
      <input
        className={`rt-in ${cls}${changed ? ' is-changed' : ''}`}
        type="text"
        disabled={busy}
        value={r.fields[field]}
        onChange={(e) => setField(r.key, field, e.target.value)}
        title={changed ? `Was ${r.original![field] || '(blank)'}` : undefined}
        aria-label={`${field} for ${r.fields.mark || 'new bar'}`}
      />
    )
  }

  return (
    <div className="review-wrap">
      <div className="review-head">
        <span className="review-title">Review &amp; correct</span>
        <span className="review-stats">
          {hasCorrections
            ? [
                stats.edited ? `${stats.edited} corrected` : '',
                stats.added ? `${stats.added} added` : '',
                stats.deleted ? `${stats.deleted} deleted` : '',
              ].filter(Boolean).join(' · ') || 'notes only'
            : 'No draft changes. Opening review does not confirm output.'}
        </span>
        {savedId !== null && <span className="review-saved">draft saved</span>}
      </div>

      {structuralEdit && <p className="classic-review-message" role="alert">Added or deleted rows require reconciliation. Restore the source row set before checking, confirming or exporting. You can still save this draft.</p>}
      {checkError && <p className="classic-review-message" role="alert">{checkError}</p>}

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
                  `${r.status === 'added' ? ' rt-row-added' : ''}${r.sourceBar?.source_row_id === selectedRowId ? ' review-source-selected' : ''}`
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
                      title={r.note.trim() ? `Note: ${r.note}` : 'Add a note: why was this wrong?'}
                    >✎</button>
                    <button
                      className="rt-btn"
                      disabled={busy}
                      onClick={() => toggleDelete(r)}
                      title={r.status === 'deleted' ? 'Restore this bar' : 'Strike this bar from the list'}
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
                        placeholder={`Why is ${r.fields.mark || 'this bar'} wrong? e.g. "outside face leg is T+4 per D89A" (optional)`}
                        onChange={(e) => patchRow(r.key, { note: e.target.value })}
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

      {onCheck && <section className="classic-correction-review" aria-label="Correction review">
        <div className="classic-review-heading">
          <h3>Detailer corrections</h3>
          <button className="btn-export-main" disabled={busy || structuralEdit} onClick={() => void checkOrConfirm()}>
            {busy ? 'Checking…' : 'Check corrections'}
          </button>
        </div>
        <p>Check the current schedule before signing off. Checking prepares an export; it does not confirm corrections.</p>
        {!checked && <p>Draft values above. Check corrections to compare against the recorded engine output.</p>}
        {checked && checked.corrections.length === 0 && <p role="status">No corrections to confirm. Values match the engine output.</p>}
        {checked?.corrections.map(c => <article key={c.id} className={`classic-correction${c.reviewed ? ' is-confirmed' : ''}`}
          aria-label={`Correction for mark ${c.corrected_row.mark}`}>
          <div className="classic-correction-heading">
            <button className="classic-source-link" onClick={() => onSelectSource?.(c.source_row_id)}>
              Mark {c.corrected_row.mark} · {c.corrected_row.size} · Qty {c.corrected_row.qty}
            </button>
            <span>{c.reviewed ? 'Confirmed correction' : 'Requires review'}</span>
          </div>
          <table className="classic-comparison">
            <caption>Changed fields · recorded values</caption>
            <thead><tr><th>Field</th><th>Engine value</th><th>Detailer value</th></tr></thead>
            <tbody>{c.changed_fields.map(field => <tr key={field}>
              <th>{field === 'length_in' ? 'Length (in)' : field.startsWith('leg_') ? `${field.slice(4, -3).toUpperCase()} (in)`
                : ({ qty: 'Quantity', mark: 'Mark', size: 'Size', bend_type: 'Bend #', shape: 'Shape', notes: 'Notes' } as Record<string, string>)[field] ?? field}</th>
              <td>{String(c.original_row[field] ?? '—')}</td><td>{String(c.corrected_row[field] ?? '—')}</td>
            </tr>)}</tbody>
          </table>
          {checked.rows.find(r => r.correction_id === c.id)?.final_row?.review_flag &&
            <p className="classic-review-message">{checked.rows.find(r => r.correction_id === c.id)?.final_row?.review_flag}</p>}
          <button className="btn-export" disabled={busy || c.reviewed || structuralEdit || !onConfirm}
            onClick={() => void checkOrConfirm(c)}>{c.reviewed ? 'Correction confirmed' : 'Confirm correction'}</button>
        </article>)}
        {!!checked?.corrections.some(c => c.reviewed) && <button className="btn-export" onClick={downloadCandidates}>Download reviewed candidates</button>}
        <p className="classic-review-footnote">Use Export reviewed CSV for this draft, or Done to return to the schedule. Confirmation records your review of this exact correction. A reviewed candidate is not verified gold; curation is separate.</p>
      </section>}

      <div className="review-footer">
        <button className="btn-export rt-add" onClick={addRow} disabled={busy}>+ Add bar</button>
        <input
          className="review-overall-note"
          type="text"
          value={overallNote}
          placeholder="Overall note (optional), e.g. checked against Dane's barlist of 7-14"
          onChange={(e) => setOverallNote(e.target.value)}
        />
        <button
          className="btn-export-main"
          onClick={() => onSave(buildReviewRows(), overallNote.trim())}
          disabled={saving || busy}
        >
          {saving ? 'Saving…' : savedId !== null ? 'Update review' : 'Save review'}
        </button>
        <button className="btn-export" onClick={exportReviewed} disabled={exporting || busy || structuralEdit}>
          {exporting ? 'Exporting…' : 'Export reviewed CSV'}
        </button>
        <button
          className="btn-export"
          disabled={busy}
          onClick={() => {
            // Only rewrite the barlist when a bar actually changed; a pure
            // exit (no edits) closes without disturbing the result or Ray.
            const changed = stats.edited > 0 || stats.added > 0 || stats.deleted > 0
            onDone(changed || checked
              ? currentBars()
              : null)
          }}
        >Done</button>
      </div>
    </div>
  )
}
