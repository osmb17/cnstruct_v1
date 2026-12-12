// Bar Entry: the Ship-to field, with Google address suggestions when a key is set
// (addressLookup.ts). Typing stays free text: a suggestion only fills the field
// when it is picked (click, or arrow keys and Enter), and the field never waits on
// Google. With no lookup, or after Google fails once, it is a plain text field.
import { useEffect, useId, useRef, useState } from 'react'
import { type AddressLookup, type AddressSuggestion, addressLookupFromEnv } from './addressLookup'

const FROM_ENV = addressLookupFromEnv()
const MIN_CHARS = 3            // fewer letters than this match too much to be worth a lookup
const WAIT_MS = 250            // a lookup after a pause in typing, not on every key

export default function AddressField({ label, value, onChange, className = '', lookup = FROM_ENV }: {
  label: string
  value: string
  onChange: (value: string) => void
  className?: string
  lookup?: AddressLookup | null
}) {
  const id = useId()
  const [items, setItems] = useState<AddressSuggestion[]>([])
  const [active, setActive] = useState(-1)
  const [typed, setTyped] = useState<string | null>(null)     // the last text typed; null after a pick
  const [off, setOff] = useState(false)                        // Google failed: plain field from here on
  const asked = useRef(0)                                      // drops answers to an older lookup
  const current = useRef(value)
  useEffect(() => { current.current = value }, [value])

  const on = !!lookup && !off
  const query = typed?.trim() ?? ''
  useEffect(() => {
    if (!lookup || off || query.length < MIN_CHARS) return
    const n = ++asked.current
    const t = setTimeout(() => {
      lookup.suggest(query).then(
        (found) => { if (n === asked.current) { setItems(found); setActive(-1) } },
        (err) => { if (n === asked.current) { setItems([]); setOff(true); console.warn('Address lookup is off for this session:', err) } },
      )
    }, WAIT_MS)
    return () => clearTimeout(t)
  }, [lookup, off, query])

  const open = on && query.length >= MIN_CHARS && items.length > 0
  function pick(s: AddressSuggestion) {
    if (!lookup) return
    asked.current++                                             // an answer still on its way is no longer wanted
    setItems([]); setTyped(null); setActive(-1)
    onChange(s.text)                                            // at once; then Google's full address (with the ZIP)
    lookup.resolve(s.id).then(
      (full) => { if (current.current === s.text) onChange(full) },   // unless the detailer has typed since
      (err) => console.warn('Address lookup could not read the full address:', err),
    )
  }
  function onKeyDown(ev: React.KeyboardEvent<HTMLInputElement>) {
    if (!open) return
    if (ev.key === 'ArrowDown') { ev.preventDefault(); setActive((a) => (a + 1) % items.length) }
    else if (ev.key === 'ArrowUp') { ev.preventDefault(); setActive((a) => (a <= 0 ? items.length - 1 : a - 1)) }
    else if (ev.key === 'Enter' && active >= 0) { ev.preventDefault(); pick(items[active]) }
    else if (ev.key === 'Escape') { ev.preventDefault(); setItems([]) }
  }

  return (
    <div className={`${className} fs-addr`}>
      <span id={`${id}-label`}>{label}</span>
      <input value={value} aria-labelledby={`${id}-label`}
        {...(on ? {
          role: 'combobox', autoComplete: 'off', 'aria-autocomplete': 'list' as const, 'aria-expanded': open,
          'aria-controls': `${id}-list`, 'aria-activedescendant': open && active >= 0 ? `${id}-opt-${active}` : undefined,
        } : {})}
        onChange={(ev) => { onChange(ev.target.value); setTyped(ev.target.value) }}
        onKeyDown={onKeyDown}
        onBlur={() => setItems([])} />
      {open && (
        <div className="fs-addr-pop">
          <ul id={`${id}-list`} role="listbox" aria-label="Address suggestions">
            {items.map((s, i) => (
              <li key={s.id} id={`${id}-opt-${i}`} role="option" aria-selected={i === active}
                onMouseDown={(ev) => { ev.preventDefault(); pick(s) }}
                onMouseEnter={() => setActive(i)}>{s.text}</li>
            ))}
          </ul>
          {/* Google requires its attribution when its suggestions show without a map. */}
          <p className="fs-addr-credit">Google Maps</p>
        </div>
      )}
    </div>
  )
}
