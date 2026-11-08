// One box for the whole cage, typed the way a customer, a pier note or Dane
// writes it:
//
//   2 foot wide cage, 5 feet tall, 4 #5 verticals, #3 rings with 3 rings in
//   the top 6 inches and thereafter rings at 6 inches on center
//
// "Apply to Inputs" sends it to the engine's reader and fills ONLY the fields
// it verified. Everything else in the form is left as it is, and every field
// stays editable underneath. The receipt says what was filled, what needs a
// decision (with the readings offered as buttons), what the callout did not
// say, and what was not read, so nothing happens silently.
//
// Until every decision is made the box reports the open items through
// onPendingChange, and the app holds Generate: a barlist is never presented
// as definitive while a cage size, an "extra rings" reading or a required
// value the customer did not give is still unconfirmed. An item is settled by
// its button, or by the detailer editing the field(s) it is about by hand.

import { useEffect, useMemo, useState } from 'react'
import { parseCageCallout } from '../api'
import type { CageCalloutResult } from '../api'
import type { FormValue } from '../types'

interface Props {
  onFill: (fills: Record<string, FormValue>) => void
  /** Current form values: sent so a cage size can be offered as an exact hole
   *  size (cover / clearances), and shown beside anything the callout omits. */
  values?: Record<string, FormValue>
  /** Field name -> form label, so the receipt names fields the way the form does. */
  labels?: Record<string, string>
  /** Template defaults by field. A form value that differs from its default
   *  (typed, or loaded from a saved job) is the detailer's; Apply never
   *  overwrites it with a different callout value -- it keeps the typed value
   *  and asks which one governs. */
  defaults?: Record<string, FormValue>
  /** Fields the detailer edited by hand in this form. An edited field is
   *  protected the same way even when its value equals the default. */
  edited?: Record<string, boolean>
  /** How the form shows a filled value (feet-inch fields read 2 as 2'-0"),
   *  so a typed value is compared with the callout's in the same form. */
  formatFills?: (fills: Record<string, FormValue>) => Record<string, FormValue>
  /** Open callout items (short labels) and the form fields they are about;
   *  both empty when nothing is waiting. Pass a stable function. */
  onPendingChange?: (pending: string[], fields: string[]) => void
}

const CURRENT_KEYS = ['cover_in', 'top_clear_in', 'bot_clear_in'] as const

const CONFIRM_TITLES: Record<string, string> = {
  cage_dims: 'Cage or hole size',
  extra_rings: 'Extra rings',
  ring_schedule: 'Ring schedule',
}

function toFills(fields: Record<string, string | number>): Record<string, FormValue> {
  const fills: Record<string, FormValue> = {}
  for (const [k, v] of Object.entries(fields)) fills[k] = String(v)
  return fills
}

const shown = (v: FormValue | undefined) => (v === undefined || v === null || v === '' ? '' : String(v))

/** Same value as the form shows it: numerically for numbers ("6" == "6.0"). */
function sameValue(a: string, b: string): boolean {
  const x = Number(a), y = Number(b)
  if (a.trim() !== '' && b.trim() !== '' && Number.isFinite(x) && Number.isFinite(y)) return x === y
  return a.trim() === b.trim()
}

/** A typed form value the callout disagrees with: kept, not overwritten. */
interface Kept { typed: string; callout: string }

interface Item { key: string; title: string; fields: string[] }

export default function CageCallout({ onFill, values = {}, labels = {}, defaults = {}, edited = {},
                                      formatFills = (f) => f, onPendingChange }: Props) {
  const [text, setText] = useState('')
  const [result, setResult] = useState<CageCalloutResult | null>(null)
  const [error, setError] = useState('')
  const [resolved, setResolved] = useState<Record<string, string>>({})
  const [kept, setKept] = useState<Record<string, Kept>>({})
  // Form values at the moment of Apply, for the fields the callout did NOT
  // fill: a later change to one of them is a decision made by hand.
  const [snapshot, setSnapshot] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)

  const label = (name: string) => labels[name] ?? name

  async function apply() {
    const t = text.trim()
    if (!t || busy) return
    setBusy(true)
    setError('')
    try {
      const current: Record<string, number> = {}
      for (const k of CURRENT_KEYS) {
        const n = Number(values[k])
        if (shown(values[k]) !== '' && Number.isFinite(n)) current[k] = n
      }
      const r = await parseCageCallout(t, current)
      const snap: Record<string, string> = {}
      for (const k of CURRENT_KEYS) snap[k] = shown(values[k])
      for (const c of r.needs_confirmation ?? []) for (const f of c.fields) snap[f] = shown(values[f])
      for (const m of r.missing ?? []) snap[m.field] = shown(values[m.field])
      const fills = toFills(r.fields)
      // A value the detailer entered -- edited by hand (even to the default),
      // or different from the template default (typed or from a saved job) --
      // is never replaced by a different callout value: it is kept and offered
      // as a choice, so a hand-entered quantity cannot disappear on Apply.
      const keep: Record<string, Kept> = {}
      const asShown = formatFills(fills)
      for (const [k, v] of Object.entries(fills)) {
        const cur = shown(values[k])
        const typed = cur !== '' && (!!edited[k] || !(k in defaults && sameValue(cur, shown(defaults[k]))))
        const callout = shown(asShown[k] ?? v)
        if (typed && !sameValue(cur, callout) && !sameValue(cur, String(v))) {
          keep[k] = { typed: cur, callout }
          snap[k] = cur
          delete fills[k]
        }
      }
      if (Object.keys(fills).length) onFill(fills)
      setKept(keep)
      setSnapshot(snap)
      setResult(r)
      setResolved({})
    } catch (e) {
      setResult(null)
      setError(e instanceof Error ? e.message : 'could not read that')
    } finally {
      setBusy(false)
    }
  }

  function settle(key: string, how: string, fields?: Record<string, string | number>) {
    if (fields) onFill(toFills(fields))
    setResolved((r) => ({ ...r, [key]: how }))
  }

  const filled = result ? Object.entries(result.fields).filter(([k]) => !(k in kept)) : []
  const confirm = useMemo(() => result?.needs_confirmation ?? [], [result])
  const missing = useMemo(() => result?.missing ?? [], [result])
  const notes = result?.notes ?? []

  const items: Item[] = useMemo(() => [
    ...confirm.map((c) => ({ key: `confirm:${c.id}`, title: CONFIRM_TITLES[c.id] ?? 'Callout item', fields: c.fields })),
    ...missing.map((m) => ({ key: `missing:${m.field}`, title: labels[m.field] ?? m.label, fields: [m.field] })),
    ...Object.keys(kept).map((f) => ({ key: `kept:${f}`, title: `${labels[f] ?? f} (typed vs callout)`, fields: [f] })),
  ], [confirm, missing, kept, labels])

  const editedByHand = (it: Item) =>
    it.fields.length > 0 && it.fields.every((f) => shown(values[f]) !== snapshot[f])
  const status = (it: Item): string | null =>
    resolved[it.key] ?? (editedByHand(it) ? 'Set by hand in the form' : null)
  const open = items.filter((it) => status(it) === null)
  const pending = open.map((it) => it.title)
  const pendingKey = JSON.stringify([pending, open.flatMap((it) => it.fields)])

  useEffect(() => {
    const [titles, fields] = JSON.parse(pendingKey) as [string[], string[]]
    onPendingChange?.(titles, fields)
  }, [pendingKey, onPendingChange])
  useEffect(() => () => onPendingChange?.([], []), [onPendingChange])

  // The "cage size" reading was computed from the cover/clearances at Apply.
  const clearancesChanged = CURRENT_KEYS.some((k) => k in snapshot && shown(values[k]) !== snapshot[k])

  return (
    <div className="form-group form-group--cage-description cage-callout">
      <div className="form-group-label">Cage Description</div>
      <div className="field">
        <label htmlFor="cage-callout"
          title="Describe the cage the way the customer or the plan note does. Apply to Inputs fills the fields below; review and edit them before generating.">
          Cage Callout
        </label>
        <textarea
          id="cage-callout"
          rows={3}
          value={text}
          placeholder={'2 foot wide hole, 5 feet deep, 4 #5 verticals, #3 rings with 3 rings in the top 6 inches, then rings at 6 inches on center'}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void apply() }
          }}
          disabled={busy}
        />
      </div>
      <div className="cage-callout-actions">
        <button type="button" className="btn-callout-apply" onClick={() => { void apply() }}
          disabled={busy || !text.trim()}>
          {busy ? 'Reading…' : 'Apply to Inputs'}
        </button>
        <span className="cage-callout-hint">Fills only what it reads. Review the inputs before generating.</span>
      </div>

      {error && <div className="cage-callout-receipt cage-callout-error" role="alert">{error}</div>}

      {result && (
        <div className="cage-callout-receipt" aria-live="polite">
          {filled.length > 0 ? (
            <div className="cage-callout-understood">
              <span className="cage-callout-tag">Filled from callout</span>
              {filled.map(([k, v]) => (
                <span key={k} className="cage-callout-item">{label(k)}: <b>{String(v)}</b></span>
              ))}
            </div>
          ) : (
            <div className="cage-callout-understood">Nothing filled — no inputs recognised.</div>
          )}

          {result.understood.length > 0 && (
            <div className="cage-callout-read">Read: {result.understood.join('  ·  ')}</div>
          )}

          {pending.length > 0 && (
            <div className="cage-callout-pending" role="status">
              {pending.length} item{pending.length === 1 ? '' : 's'} to confirm before generating: {pending.join(', ')}
            </div>
          )}

          {confirm.map((c) => {
            const key = `confirm:${c.id}`
            const done = status(items.find((it) => it.key === key)!)
            return (
              <div key={c.id} className={'cage-callout-confirm' + (done ? ' is-done' : '')} data-testid={`confirm-${c.id}`}>
                <span className="cage-callout-tag cage-callout-tag--confirm">
                  {done ? '✓ ' : 'Confirm · '}{CONFIRM_TITLES[c.id] ?? 'Callout item'}
                </span>
                <span>{c.message}</span>
                {done ? (
                  <div className="cage-callout-resolved">✓ {done}</div>
                ) : c.options.length > 0 && (
                  <div className="cage-callout-options">
                    {c.options.map((o, i) => {
                      const stale = c.id === 'cage_dims' && i === 1 && clearancesChanged
                      return (
                        <button key={o.label} type="button" className="btn-callout-option"
                          disabled={stale}
                          title={stale ? 'Cover or clearances changed since Apply. Click Apply to Inputs again to refresh this reading.' : undefined}
                          onClick={() => settle(key, `Applied: ${o.label}`, o.fields)}>
                          {o.label}{stale ? ' (clearances changed — Apply again)' : ''}
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>
            )
          })}

          {missing.map((m) => {
            const key = `missing:${m.field}`
            const done = status(items.find((it) => it.key === key)!)
            const formValue = shown(values[m.field])
            return (
              <div key={m.field} className={'cage-callout-confirm cage-callout-missing' + (done ? ' is-done' : '')}
                data-testid={`missing-${m.field}`}>
                <span className="cage-callout-tag cage-callout-tag--missing">
                  {done ? '✓ ' : 'Not in callout · '}{label(m.field)}
                </span>
                <span>
                  {m.message}
                  {formValue && !done && <> The form shows <b>{formValue}</b> — that is the form’s value, not the customer’s.</>}
                </span>
                {done ? (
                  <div className="cage-callout-resolved">✓ {done}</div>
                ) : formValue && (
                  <div className="cage-callout-options">
                    <button type="button" className="btn-callout-option"
                      onClick={() => settle(key, `Confirmed ${formValue}`)}>
                      Confirm {formValue} for {label(m.field)}
                    </button>
                  </div>
                )}
              </div>
            )
          })}

          {Object.entries(kept).map(([f, k]) => {
            const key = `kept:${f}`
            const done = status(items.find((it) => it.key === key)!)
            return (
              <div key={f} className={'cage-callout-confirm cage-callout-kept' + (done ? ' is-done' : '')}
                data-testid={`kept-${f}`}>
                <span className="cage-callout-tag cage-callout-tag--confirm">
                  {done ? '✓ ' : 'Typed value kept · '}{label(f)}
                </span>
                <span>The callout says <b>{k.callout}</b>; the form keeps your typed <b>{k.typed}</b>. Which governs?</span>
                {done ? (
                  <div className="cage-callout-resolved">✓ {done}</div>
                ) : (
                  <div className="cage-callout-options">
                    <button type="button" className="btn-callout-option"
                      onClick={() => settle(key, `Kept typed ${k.typed}`)}>
                      Keep {k.typed} (typed)
                    </button>
                    <button type="button" className="btn-callout-option"
                      onClick={() => settle(key, `Applied callout ${k.callout}`, { [f]: k.callout })}>
                      Use {k.callout} (callout)
                    </button>
                  </div>
                )}
              </div>
            )
          })}

          {notes.length > 0 && (
            <div className="cage-callout-notes">Read as: {notes.join('; ')}</div>
          )}

          {result.unparsed && (
            <div className="cage-callout-leftover">Not read: “{result.unparsed}”</div>
          )}
        </div>
      )}
    </div>
  )
}
