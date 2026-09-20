import { useEffect, useRef, useState, type WheelEvent } from 'react'
import { scanTags, toUploadDataUrl } from '../lib/tagOcr'
import { fetchCutPlanFromTags, downloadCutPlanTags, readTagWithAI, type CutTag } from '../api'
import { RereadOwnership } from '../lib/rereadOwnership'
import type { CutPlan } from '../types'
import CutPlanPanel from './CutPlanPanel'
import { describeCutImport, type CutImport } from '../lib/cutHandoff'

// Standalone Cut Plan mode: type what is written on the fabrication tags —
// size, cut length, quantity — and get the most material-efficient way to cut
// them from 60' stock, sequenced bundle by bundle for the shear.

const SIZES = ['#3', '#4', '#5', '#6', '#7', '#8', '#9', '#10', '#11']

// Shop standard: mill-length 60' bar, cut on a shear. A shear parts the bar
// without removing material, so there is no kerf to account for. Anything else
// is an Advanced override.
const DEFAULT_STOCK_FT = 60
const DEFAULT_KERF_IN = 0

// `photo` is kept as the File, not a data URL: the vision fallback is opt-in
// per row, so there is no reason to hold 20 encoded images in memory for tags
// that were already read for free.
type Row = CutTag & { id: number; photo?: File }

let nextId = 1
const blankRow = (): Row => ({ id: nextId++, mark: '', size: '#5', length: '', qty: '' })

// A number input under the cursor eats the page scroll and silently changes
// value. Dropping focus makes the wheel scroll the page instead — a shop must
// never have kerf or stock length change because someone scrolled past it.
const noWheel = (e: WheelEvent<HTMLInputElement>) => e.currentTarget.blur()

interface Props {
  // A barlist sent over from Classic ("Send to Cut Plan"). It fills the tag
  // table the same way typing would; it never builds the plan. Taken once:
  // after that the rows are this component's, and the parent is told so it
  // can drop the payload rather than keep offering it.
  seed?: CutImport | null
  onSeedConsumed?: (seed: CutImport) => void
}

// A row the operator has actually started: typed length or qty. Size alone
// is a dropdown default and does not count.
const isFilled = (r: Row) => r.length.trim() !== '' || String(r.qty).trim() !== ''

const rowsFromImport = (imp: CutImport): Row[] =>
  imp.tags.map((t) => ({ id: nextId++, mark: t.mark, size: t.size || '#5', length: t.length, qty: t.qty }))

export default function CutPlanner({ seed = null, onSeedConsumed }: Props = {}) {
  const [rows, setRows] = useState<Row[]>(() => [blankRow(), blankRow(), blankRow()])
  const [stockLenFt, setStockLenFt] = useState(String(DEFAULT_STOCK_FT))
  const [kerfIn, setKerfIn] = useState(String(DEFAULT_KERF_IN))
  const [advOpen, setAdvOpen] = useState(false)
  const [aiRow, setAiRow] = useState<number | null>(null)
  const [plan, setPlan] = useState<CutPlan | null>(null)
  const [scanning, setScanning] = useState('')
  const [scanNote, setScanNote] = useState('')
  const photoRef = useRef<HTMLInputElement>(null)
  const buildRevision = useRef(0)
  const rereads = useRef(new RereadOwnership())
  useEffect(() => () => { rereads.current.reset() }, [])
  const scanRevision = useRef(0)
  useEffect(() => () => { scanRevision.current += 1 }, [])

  function invalidateScan() {
    scanRevision.current += 1
    setScanning('')
    setScanNote('')
  }
  const [loading, setLoading] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Classic import: the note under the table, and a send that arrived while
  // the table already held typed tags and is waiting on the operator's say-so.
  const [importNote, setImportNote] = useState('')
  const [pendingReplace, setPendingReplace] = useState<CutImport | null>(null)
  // The last seed this table took (or parked for confirmation). Adopted during
  // render so the rows are there on the first paint after the mode switch,
  // and compared by identity so a payload is only ever taken once: later
  // edits to the imported rows are never overwritten by the same seed.
  const [seenSeed, setSeenSeed] = useState<CutImport | null>(null)

  function applyImport(imp: CutImport) {
    invalidateScan()
    rereads.current.reset()
    setAiRow(null)
    setRows(rowsFromImport(imp))
    setImportNote(describeCutImport(imp))
    setScanNote('')
    invalidate()
  }

  if (seed && seed !== seenSeed) {
    setSeenSeed(seed)
    if (rows.some(isFilled)) setPendingReplace(seed)
    else applyImport(seed)
  }
  // Tell the parent once the seed has been taken so it releases the payload.
  useEffect(() => { if (seenSeed) onSeedConsumed?.(seenSeed) }, [seenSeed, onSeedConsumed])

  // Any row the user has started filling in. A blank row is not an error, it
  // is just the next empty line waiting to be typed into.
  // Size cannot signal intent — it is a dropdown with a default, so it is set
  // on every untouched row. Only length or qty means "I typed a tag here".
  const filled = rows.filter(isFilled)

  // Any edit invalidates the plan AND the last error: an error about the old
  // input must not sit under new input the user has since fixed.
  function invalidate() {
    // Pending responses belong to the inputs that started them.
    buildRevision.current += 1
    setLoading(false)
    setPlan(null)
    setError(null)
  }

  function patch(id: number, key: keyof CutTag, value: string) {
    rereads.current.edit(id, key)
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, [key]: value } : r)))
    invalidate()
  }

  function addRow() {
    setRows((rs) => [...rs, blankRow()])
    invalidate()
  }

  function removeRow(id: number) {
    rereads.current.remove(id)
    if (aiRow === id) setAiRow(null)
    setRows((rs) => (rs.length > 1 ? rs.filter((r) => r.id !== id) : [blankRow()]))
    invalidate()
  }

  function clearAll() {
    invalidateScan()
    rereads.current.reset()
    setAiRow(null)
    setRows([blankRow(), blankRow(), blankRow()])
    invalidate()
    setImportNote('')
  }

  const opts = () => ({
    stockLenFt: Number(stockLenFt),
    kerfIn: Number(kerfIn),
  })

  function validateSetup() {
    const { stockLenFt: stock, kerfIn: kerf } = opts()
    if (!stockLenFt.trim() || !Number.isFinite(stock) || stock <= 0) {
      setError('Enter a stock length greater than 0 feet in Advanced.')
      return false
    }
    if (!kerfIn.trim() || !Number.isFinite(kerf) || kerf < 0) {
      setError('Enter a kerf of 0 inches or greater in Advanced.')
      return false
    }
    return true
  }

  // The shop standard: a 60' bar cut on a shear, which removes no material.
  const { stockLenFt: stockNow, kerfIn: kerfNow } = opts()
  const isDefaultSetup = stockLenFt.trim() !== '' && kerfIn.trim() !== ''
    && stockNow === DEFAULT_STOCK_FT && kerfNow === DEFAULT_KERF_IN
  const settingsLabel = isDefaultSetup
    ? "60′ stock · shear, no waste per cut"
    : `${stockLenFt.trim() || "—"}′ stock · ${kerfIn.trim() || "—"}" per cut`

  function resetSetup() {
    setStockLenFt(String(DEFAULT_STOCK_FT))
    setKerfIn(String(DEFAULT_KERF_IN))
    invalidate()
  }

  // Photograph the tags instead of typing them. Tesseract runs in this browser,
  // so the photos never leave the device: no API cost, no upload, and a shop
  // with poor signal still works. Every read lands in the table below for the
  // operator to check — it fills the form, it does not commit to anything.
  async function onPhotos(files: FileList | null) {
    const list = Array.from(files ?? [])
    if (!list.length) return
    // Keep the File objects, but release the picker immediately so a cleared
    // or replaced session can select the same photo without waiting for OCR.
    if (photoRef.current) photoRef.current.value = ''
    const revision = ++scanRevision.current
    const current = () => revision === scanRevision.current
    setScanning('Starting…')
    setScanNote('')
    setError(null)
    try {
      const scans = await scanTags(list, (done, total, note) => {
        if (current()) setScanning(note)
        void done; void total
      })
      if (!current()) return
      const rows: Row[] = scans.map((s, i) => ({
        id: nextId++,
        mark: s.mark,
        size: s.size || '#5',
        length: s.length,
        qty: s.qty,
        // Keep the source photo so an incomplete read can be escalated to the
        // vision reader without asking the operator to photograph it again.
        photo: list[i],
      }))
      // Drop the untouched blank rows so a scan does not leave gaps above it.
      setRows((rs) => {
        if (!current()) return rs
        const kept = rs.filter((r) => r.length.trim() !== '' || String(r.qty).trim() !== '')
        return [...kept, ...rows]
      })
      invalidate()
      const weak = scans.filter((s) => !s.size || !s.length || !s.qty).length
      const unanchored = scans.filter((s) => !s.anchored).length
      setScanNote(
        `Read ${scans.length} photo${scans.length === 1 ? '' : 's'}.` +
        (weak ? ` ${weak} came back incomplete — fill the blanks in.` : '') +
        (unanchored ? ` ${unanchored} did not match the tag layout.` : '') +
        ' Check every row against the tag before building the plan.',
      )
    } catch (e) {
      if (current()) setError(`Could not read those photos: ${(e as Error).message}`)
    } finally {
      if (current()) {
        setScanning('')
        if (photoRef.current) photoRef.current.value = ''
      }
    }
  }

  // Escalate ONE row to the vision reader. This is the only path in the app
  // that spends the owner's Anthropic credits, so it is per-row and manual —
  // never automatic, never the whole batch.
  async function readWithAI(row: Row) {
    if (!row.photo) return
    const ownership = rereads.current.begin(row.id)
    setAiRow(row.id)
    setError(null)
    try {
      const dataUrl = await toUploadDataUrl(row.photo)
      if (!ownership.current()) return
      const read = await readTagWithAI(dataUrl)
      if (!ownership.current()) return
      setRows((rs) =>
        rs.map((r) =>
          r.id === row.id && ownership.current()
            ? {
                ...r,
                // Only overwrite what the reader actually returned: a blank
                // field means it could not read it, and must not wipe a value
                // the operator already typed or Tesseract already got.
                mark: ownership.canWrite('mark') ? read.mark || r.mark : r.mark,
                size: ownership.canWrite('size') ? read.size || r.size : r.size,
                length: ownership.canWrite('length') ? read.length || r.length : r.length,
                qty: ownership.canWrite('qty') ? read.qty || r.qty : r.qty,
              }
            : r,
        ),
      )
      invalidate()
      const gaps = (['size', 'length', 'qty'] as const).filter(
        (f) => !read[f] || read.uncertain.includes(f),
      )
      setScanNote(
        gaps.length
          ? `Read that tag, but ${gaps.join(' and ')} still needs checking${read.note ? ` (${read.note})` : ''}.`
          : `Read that tag${read.note ? ` (${read.note})` : ''}. Check it against the tag before building the plan.`,
      )
    } catch (e) {
      if (ownership.current()) setError(`Could not read that tag: ${(e as Error).message}`)
    } finally {
      if (ownership.current()) setAiRow(null)
    }
  }

  async function optimise() {
    if (!filled.length) {
      setError('Add at least one tag.')
      return
    }
    if (!validateSetup()) return
    const revision = ++buildRevision.current
    setLoading(true)
    setError(null)
    try {
      const result = await fetchCutPlanFromTags(filled, opts())
      if (revision !== buildRevision.current) return
      setPlan(result)
    } catch (e) {
      if (revision !== buildRevision.current) return
      setError((e as Error).message)
      setPlan(null)
    } finally {
      if (revision === buildRevision.current) setLoading(false)
    }
  }

  async function onExport() {
    if (!validateSetup()) return
    setExporting(true)
    setError(null)
    try {
      await downloadCutPlanTags(filled, opts())
    } catch (e) {
      setError(`Export failed: ${(e as Error).message}`)
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="cuts-view">
      <div className="cuts-intro">
        <h2 className="cuts-h">Cut Plan</h2>
        <p className="cuts-p">
          Enter what is printed on each fabrication tag. Lengths take feet-inches
          or decimal feet. Every size is optimised on its own, then sequenced into
          shear loads.
        </p>
      </div>

      {pendingReplace && (
        <div className="cuts-scannote cuts-import-confirm" role="alertdialog"
             aria-label="Replace the tags already entered?">
          Cut Plan already contains {filled.length} tag{filled.length === 1 ? '' : 's'}.
          {' '}Replace {filled.length === 1 ? 'it' : 'them'} with {pendingReplace.tags.length} tag
          {pendingReplace.tags.length === 1 ? '' : 's'} from {pendingReplace.template}?
          <span className="cuts-rowbtns">
            <button className="cuts-clear" onClick={() => setPendingReplace(null)}>Cancel</button>
            <button className="cuts-add"
              onClick={() => { applyImport(pendingReplace); setPendingReplace(null) }}>
              Replace tags
            </button>
          </span>
        </div>
      )}

      <div className="cuts-grid">
        <div className="cuts-col-tags">
          <table className="cuts-table">
            <thead>
              <tr>
                <th className="cuts-mark">Tag / Mark</th>
                <th className="cuts-size-col">Size</th>
                <th>Cut length</th>
                <th className="cuts-qty">Qty</th>
                <th aria-label="Remove" />
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.id}>
                  <td>
                    <input
                      className="cuts-in"
                      aria-label={`Tag or mark, row ${i + 1}`}
                      value={r.mark}
                      placeholder="optional"
                      onChange={(e) => patch(r.id, 'mark', e.target.value)}
                    />
                  </td>
                  <td>
                    <select
                      className="cuts-in cuts-size"
                      aria-label={`Bar size, row ${i + 1}`}
                      value={r.size}
                      onChange={(e) => patch(r.id, 'size', e.target.value)}
                    >
                      {SIZES.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </td>
                  <td>
                    <input
                      className="cuts-in"
                      aria-label={`Cut length, row ${i + 1}`}
                      value={r.length}
                      placeholder="e.g. 5-6"
                      onChange={(e) => patch(r.id, 'length', e.target.value)}
                    />
                  </td>
                  <td>
                    <input
                      className="cuts-in cuts-num"
                      aria-label={`Quantity, row ${i + 1}`}
                      type="number"
                      min={1}
                      onWheel={noWheel}
                      value={r.qty}
                      placeholder="0"
                      onChange={(e) => patch(r.id, 'qty', e.target.value)}
                    />
                  </td>
                  <td className="cuts-actions">
                    {/* Offered only on a row that came from a photo AND came
                        back incomplete — a tag already read for free has
                        nothing to gain from a paid re-read. */}
                    {r.photo && (!r.length.trim() || !String(r.qty).trim()) && (
                      <button
                        className="cuts-ai"
                        onClick={() => readWithAI(r)}
                        disabled={aiRow !== null}
                        aria-label={`Read row ${i + 1} with AI`}
                        title="Read this tag with AI (handles handwriting)"
                      >
                        {aiRow === r.id ? '…' : 'AI'}
                      </button>
                    )}
                    <button
                      className="cuts-x"
                      onClick={() => removeRow(r.id)}
                      aria-label={`Remove row ${i + 1}`}
                      title="Remove this tag"
                    >
                      ×
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="cuts-rowbtns">
            <button className="cuts-add" onClick={addRow}>+ Add tag</button>
            <button
              className="cuts-add"
              onClick={() => photoRef.current?.click()}
              disabled={!!scanning}
              title="Photograph tags and read them on this device"
            >
              {scanning ? 'Reading…' : 'Scan photos'}
            </button>
            <button className="cuts-clear" onClick={clearAll}>Clear</button>
            <input
              ref={photoRef}
              type="file"
              accept="image/*"
              multiple
              className="cuts-file"
              onChange={(e) => onPhotos(e.target.files)}
            />
          </div>
          {scanning && <p className="cuts-scanning">{scanning}</p>}
          {scanNote && <p className="cuts-scannote">{scanNote}</p>}
          {importNote && <p className="cuts-scannote cuts-importnote">{importNote}</p>}
        </div>

        <div className="cuts-col-opts">
          <button className="cuts-go" onClick={optimise} disabled={loading}>
            {loading ? 'Optimising…' : 'Build cut plan'}
          </button>
          <p className="cuts-count">
            {filled.length} tag{filled.length === 1 ? '' : 's'}
          </p>

          {/* The shop cuts 60' stock on a shear, so the defaults are always
              right and these two fields stay out of the way. The readout is
              NOT hidden with them: settings that silently change the plan are
              how a shop cuts to the wrong sheet. */}
          <div className="cuts-adv">
            <button
              className="cuts-adv-toggle"
              onClick={() => setAdvOpen((o) => !o)}
              aria-expanded={advOpen}
            >
              Advanced
              <span className={`cuts-adv-chev${advOpen ? ' is-open' : ''}`} aria-hidden>▾</span>
            </button>
            <p className="cuts-adv-now">{settingsLabel}</p>

            {advOpen && (
              <div className="cuts-adv-body">
                <label className="cuts-field">
                  <span>Stock length (ft)</span>
                  <input
                    className="cuts-in"
                    type="number"
                    min={1}
                    onWheel={noWheel}
                    value={stockLenFt}
                    onChange={(e) => { setStockLenFt(e.target.value); invalidate() }}
                  />
                </label>
                <label className="cuts-field">
                  <span>Kerf (in)</span>
                  <input
                    className="cuts-in"
                    type="number"
                    min={0}
                    step={0.125}
                    onWheel={noWheel}
                    value={kerfIn}
                    onChange={(e) => { setKerfIn(e.target.value); invalidate() }}
                  />
                  <em className="cuts-hint">
                    A shear removes no material — leave at 0. A bandsaw is 1/8".
                  </em>
                </label>
                {!isDefaultSetup && (
                  <button className="cuts-reset" onClick={resetSetup}>Back to 60′ shear</button>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {error && <div className="cuts-error">{error}</div>}

      {plan && (
        <CutPlanPanel
          plan={plan}
          onClose={() => setPlan(null)}
          onExport={onExport}
          exporting={exporting}
        />
      )}
    </div>
  )
}
