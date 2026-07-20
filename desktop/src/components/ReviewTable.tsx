import { Fragment, useMemo, useState } from 'react'
import type { Bar } from '../types'
import type { ReviewRowIn, ShopBarIn } from '../api'

// Review & correct mode for a generated barlist: every cell Dane would mark up
// on paper becomes editable, rows can be added or struck, and each correction
// can carry a short "why". Saving posts the (original, corrected, note) pairs
// to the correction log; Export gold CSV downloads the corrected list through
// the same writer as the shop CSV, so building gold and recording corrections
// are the same act.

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
  for (const k of EDIT_LEG_KEYS) {
    const fmt = r.fields[k].trim()
    const prev = base?.legs[k]
    // Keep the engine's inch value only while the text is untouched; any edit
    // invalidates it (we don't re-parse feet-inches here — the grid and table
    // read fmt, and the main Export re-runs the engine from the inputs).
    legs[k] = { fmt, in: prev && prev.fmt === fmt ? prev.in : null }
  }
  const shape = r.fields.shape.trim()
  const bend = r.fields.bend.trim()
  // A changed shape makes the cached shape thumbnail wrong — drop it so the
  // table falls back to rendering the edited shape text.
  const shapeUri = base && shape === base.shape ? base.shape_uri : ''
  return {
    mark: r.fields.mark.trim(),
    size: r.fields.size.trim(),
    qty: Math.round(Number(r.fields.qty) || 0),
    length_in: base?.length_in ?? 0,
    length: r.fields.length.trim(),
    shape,
    bend_type: bend,
    shape_uri: shapeUri,
    bend_num: bend,
    legs,
    notes: r.fields.notes,
    ref: r.ref,
    review_flag: r.reviewFlag,
    source_rule: base?.source_rule ?? '',
  }
}

function draftToShopBar(r: DraftRow): ShopBarIn {
  return {
    mark: r.fields.mark.trim(),
    size: r.fields.size.trim(),
    qty: Math.round(Number(r.fields.qty) || 0),
    length: r.fields.length.trim(),
    shape: r.fields.shape.trim(),
    bend_type: r.fields.bend.trim(),
    leg_a: r.fields.a,
    leg_b: r.fields.b,
    leg_c: r.fields.c,
    leg_d: r.fields.d,
    leg_g: r.fields.g,
    leg_j: r.fields.j,
    leg_k: r.fields.k,
    leg_o: r.fields.o,
    notes: r.fields.notes,
    ref: r.ref,
    review_flag: r.reviewFlag,
  }
}

interface Props {
  bars: Bar[]
  saving: boolean
  exporting: boolean
  savedId: number | null
  onSave: (rows: ReviewRowIn[], overallNote: string) => void
  onExportGold: (bars: ShopBarIn[]) => void
  // Leave review mode. Non-null bars are the corrected list to write back into
  // the barlist; null means nothing was changed, so just close.
  onDone: (bars: Bar[] | null) => void
}

export default function ReviewTable({
  bars, saving, exporting, savedId, onSave, onExportGold, onDone,
}: Props) {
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

  function patchRow(key: number, patch: Partial<DraftRow>) {
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))
  }

  function setField(key: number, field: FieldKey, value: string) {
    setRows((rs) => rs.map((r) =>
      r.key === key ? { ...r, fields: { ...r.fields, [field]: value } } : r,
    ))
  }

  function toggleDelete(r: DraftRow) {
    if (r.status === 'added') {
      // An added row never existed — striking it just removes it.
      setRows((rs) => rs.filter((x) => x.key !== r.key))
    } else {
      patchRow(r.key, { status: r.status === 'deleted' ? 'kept' : 'deleted' })
    }
  }

  function addRow() {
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

  // Only rows Dane actually touched go into the review; unchanged rows are
  // implied correct by the review existing at all.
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

  function exportGold() {
    onExportGold(rows.filter((r) => r.status !== 'deleted').map(draftToShopBar))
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
            : 'no corrections yet — edit any cell, or save as verified-correct'}
        </span>
        {savedId !== null && <span className="review-saved">saved ✓</span>}
      </div>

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
                  `${r.status === 'added' ? ' rt-row-added' : ''}`
                }>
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
                      title={r.note.trim() ? `Note: ${r.note}` : 'Add a note — why was this wrong?'}
                    >✎</button>
                    <button
                      className="rt-btn"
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

      <div className="review-footer">
        <button className="btn-export rt-add" onClick={addRow}>+ Add bar</button>
        <input
          className="review-overall-note"
          type="text"
          value={overallNote}
          placeholder="Overall note (optional) — e.g. checked against Dane's barlist of 7-14"
          onChange={(e) => setOverallNote(e.target.value)}
        />
        <button
          className="btn-export-main"
          onClick={() => onSave(buildReviewRows(), overallNote.trim())}
          disabled={saving}
        >
          {saving ? 'Saving…' : savedId !== null ? 'Update review' : 'Save review'}
        </button>
        <button className="btn-export" onClick={exportGold} disabled={exporting}>
          {exporting ? 'Exporting…' : 'Export gold CSV'}
        </button>
        <button
          className="btn-export"
          onClick={() => {
            // Only rewrite the barlist when a bar actually changed; a pure
            // exit (no edits) closes without disturbing the result or Ray.
            const changed = stats.edited > 0 || stats.added > 0 || stats.deleted > 0
            onDone(changed
              ? rows.filter((r) => r.status !== 'deleted').map(draftToBar)
              : null)
          }}
        >Done</button>
      </div>
    </div>
  )
}
