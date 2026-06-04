import { useState } from 'react'
import type { StandardTable, TableAxis, TableColumn, TableCBand } from '../api'
import type { FormState } from '../types'
import { formatAxisValue, fillAxisValue, parseFtInFeet } from '../lib/fmt'

interface Props {
  table: StandardTable
  values: FormState
  onPick: (fills: Record<string, string>) => void
  onClose: () => void
}

export default function StandardTablePicker({ table, values, onPick, onClose }: Props) {
  return (
    <div className="history-overlay" onClick={onClose}>
      <div className="table-pick" onClick={(e) => e.stopPropagation()}>
        <div className="history-head">
          <h2>{table.title}</h2>
          <button className="history-close" onClick={onClose} aria-label="Close">×</button>
        </div>
        {table.kind === 'ref'
          ? <RefBody table={table} values={values} onPick={onPick} />
          : <GridBody table={table} onPick={onPick} />}
      </div>
    </div>
  )
}

// ── Dimension-grid picker (D80 / D81 / D89 / D91) ────────────────────────────

type AxisVal = number | string
const axval = (c: TableColumn, key: string) => c[key] as AxisVal

// Group columns for axis level i: consecutive columns sharing the same
// axes[0..i] value tuple → one header cell with that colspan.
function levelGroups(cols: TableColumn[], axes: TableAxis[], i: number) {
  const out: { prefix: string; value: AxisVal; count: number; start: number }[] = []
  cols.forEach((c, idx) => {
    const prefix = axes.slice(0, i + 1).map((a) => String(axval(c, a.key))).join('|')
    const last = out[out.length - 1]
    if (last && last.prefix === prefix) last.count++
    else out.push({ prefix, value: axval(c, axes[i].key), count: 1, start: idx })
  })
  return out
}

function GridBody({ table, onPick }: { table: StandardTable; onPick: Props['onPick'] }) {
  const axes = table.axes!
  const cols = table.columns!
  const rows = table.rows!
  const [sel, setSel] = useState<Record<string, AxisVal | null>>(
    Object.fromEntries(axes.map((a) => [a.key, null])),
  )

  const ready = axes.every((a) => sel[a.key] != null)
  const matchCol = ready
    ? cols.find((c) => axes.every((a) => axval(c, a.key) === sel[a.key]))
    : undefined

  function commit() {
    if (!ready) return
    const fills: Record<string, string> = {}
    for (const a of axes) fills[a.field] = fillAxisValue(sel[a.key]!, a.fmt)
    onPick(fills)
  }

  return (
    <>
      <p className="table-pick-note">
        {table.note} Each row is independent — pick any value per row, even combinations not in
        the standard table.
      </p>

      <div className="table-pick-scroll">
        <table className="pick-table">
          <tbody>
            {axes.map((a, i) => (
              <tr key={a.key}>
                <th className="pick-axis">{a.label}</th>
                {levelGroups(cols, axes, i).map((g) => (
                  <th key={`${a.key}-${g.start}`} colSpan={g.count}
                    className={`pick-cell ${sel[a.key] === g.value ? 'sel' : ''}`}
                    onClick={() => setSel((s) => ({ ...s, [a.key]: g.value }))}>
                    {formatAxisValue(g.value, a.fmt)}
                  </th>
                ))}
              </tr>
            ))}
            {rows.map((r) => (
              <tr key={r.key}>
                <th className="pick-rowlabel">{r.label}</th>
                {cols.map((c, i) => (
                  <td key={i} className={`pick-val ${matchCol && c === matchCol ? 'match' : ''}`}>
                    {c.values[r.key] ?? ''}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="table-pick-foot">
        <div className="table-pick-sel">
          {axes.map((a) => (
            <span key={a.key}>
              {a.label}: <b>{sel[a.key] != null ? formatAxisValue(sel[a.key]!, a.fmt) : '—'}</b>
              {a !== axes[axes.length - 1] ? ' · ' : ''}
            </span>
          ))}
          {ready && !matchCol && <span className="table-pick-custom"> (custom — no exact standard row)</span>}
        </div>
        <button className="btn-usedims" disabled={!ready} onClick={commit}>
          Use these dimensions
        </button>
      </div>
    </>
  )
}

// ── Reference picker (Caltrans Table C — inlet wall reinforcement) ────────────

type Band = 'low' | 'high'

function RefBody({ table, values, onPick }: { table: StandardTable; values: FormState; onPick: Props['onPick'] }) {
  const types = table.types!
  const subCols = table.subCols!
  const labels = table.bandLabels!

  // Band implied by the wall height the user has typed (for highlighting).
  const h = parseFtInFeet(values[table.heightField!] as string | number | undefined)
  const cutoff = table.cutoffFt ?? 8
  const stdBand: Band | null = h == null ? null : h > cutoff ? 'high' : 'low'

  // Default selection: this template's type + the height-implied band (falling
  // back to whichever band exists for that type).
  const stdRow = types.find((t) => t.type === table.highlightType)
  const initBand: Band = stdRow
    ? (stdBand && stdRow[stdBand] ? stdBand : stdRow.high ? 'high' : 'low')
    : 'low'
  const [sel, setSel] = useState<{ type: string; band: Band } | null>(
    stdRow ? { type: stdRow.type, band: initBand } : null,
  )

  const selBand: TableCBand | null = sel
    ? types.find((t) => t.type === sel.type)?.[sel.band] ?? null
    : null

  function commit() {
    if (!selBand) return
    onPick({ [table.fillField!]: String(selBand.T) })
  }

  const cell = (t: typeof types[number], band: Band) => {
    const b = t[band]
    const isSel = sel?.type === t.type && sel.band === band
    const isStd = t.type === table.highlightType && band === stdBand
    if (!b) {
      return subCols.map((sc) => (
        <td key={sc.key} className="pick-val ref-empty">—</td>
      ))
    }
    const cls = `pick-val ref-band${isSel ? ' sel' : ''}${isStd ? ' std' : ''}`
    return subCols.map((sc) => (
      <td key={sc.key} className={cls} onClick={() => setSel({ type: t.type, band })}>
        {sc.key === 'T' ? `${b.T}"` : (b as unknown as Record<string, string>)[sc.key]}
      </td>
    ))
  }

  return (
    <>
      <p className="table-pick-note">{table.note}</p>

      <div className="table-pick-scroll">
        <table className="pick-table ref-table">
          <thead>
            <tr>
              <th className="pick-axis" rowSpan={2}>Inlet Type</th>
              <th className="pick-cell ref-bandhead" colSpan={subCols.length}>{labels.low}</th>
              <th className="pick-cell ref-bandhead" colSpan={subCols.length}>{labels.high}</th>
            </tr>
            <tr>
              {(['low', 'high'] as Band[]).map((band) =>
                subCols.map((sc) => (
                  <th key={`${band}-${sc.key}`} className="pick-subhead">{sc.label}</th>
                )),
              )}
            </tr>
          </thead>
          <tbody>
            {types.map((t) => (
              <tr key={t.type} className={t.type === table.highlightType ? 'ref-thisrow' : ''}>
                <th className="pick-rowlabel">
                  {t.type}{t.type === table.highlightType ? ' ◂' : ''}
                </th>
                {cell(t, 'low')}
                {cell(t, 'high')}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="table-pick-foot">
        <div className="table-pick-sel">
          {sel && selBand ? (
            <span>
              <b>{sel.type}</b> · {sel.band === 'low' ? labels.low : labels.high} · Wall thickness{' '}
              <b>{selBand.T}"</b>
              {sel.type !== table.highlightType && (
                <span className="table-pick-custom"> (custom — not this template's standard type)</span>
              )}
            </span>
          ) : (
            <span>Select a band to fill the wall thickness.</span>
          )}
        </div>
        <button className="btn-usedims" disabled={!selBand} onClick={commit}>
          Use this thickness
        </button>
      </div>
    </>
  )
}
