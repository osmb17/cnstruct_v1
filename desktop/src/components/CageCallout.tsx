// One box for the whole cage, typed the way the pier note or Dane writes it:
//
//   24" dia, 5' emb, (6) #5 vert bars, #3 rings @12 oc, (3) #3 rings @3 oc top
//
// Enter (or leaving the box) sends it to the engine's reader and fills the
// fields it understood. The fields stay visible and editable underneath, and
// the receipt line says exactly what was read, so nothing happens silently.

import { useState } from 'react'
import { parseCageCallout } from '../api'
import type { FormValue } from '../types'

interface Props {
  onFill: (fills: Record<string, FormValue>) => void
}

export default function CageCallout({ onFill }: Props) {
  const [text, setText] = useState('')
  const [receipt, setReceipt] = useState<string>('')
  const [leftover, setLeftover] = useState<string>('')
  const [busy, setBusy] = useState(false)
  const [lastSent, setLastSent] = useState('')

  async function apply() {
    const t = text.trim()
    if (!t || t === lastSent || busy) return
    setBusy(true)
    try {
      const r = await parseCageCallout(t)
      setLastSent(t)
      const fills: Record<string, FormValue> = {}
      for (const [k, v] of Object.entries(r.fields)) fills[k] = String(v)
      if (Object.keys(fills).length) onFill(fills)
      setReceipt(r.understood.length ? r.understood.join('  ·  ') : 'nothing recognised')
      setLeftover(r.unparsed)
    } catch (e) {
      setReceipt(e instanceof Error ? e.message : 'could not read that')
      setLeftover('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="field cage-callout">
      <label htmlFor="cage-callout"
        title="Type the pier note the way it reads. Diameter, depth, verticals, ring size and schedule are picked out and filled in below.">
        Cage Callout
      </label>
      <input
        id="cage-callout"
        type="text"
        value={text}
        placeholder={'24" dia, 5\' emb, (6) #5 vert bars, #3 rings @12 oc, (3) #3 rings @3 oc top'}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); void apply() } }}
        onBlur={() => { void apply() }}
        disabled={busy}
      />
      {receipt && (
        <div className="cage-callout-receipt" aria-live="polite">
          <span className="cage-callout-understood">Understood: {receipt}</span>
          {leftover && <span className="cage-callout-leftover">  Not read: “{leftover}”</span>}
        </div>
      )}
    </div>
  )
}
