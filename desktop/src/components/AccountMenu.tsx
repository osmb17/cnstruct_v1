import { useEffect, useRef, useState } from 'react'

export interface AccountMenuItem {
  label: string
  onSelect: () => void
}

interface Props {
  items: AccountMenuItem[]
}

// The profile circle for the dev layout preview, where Clerk's UserButton
// cannot mount (no ClerkProvider). It carries the same items Clerk's avatar
// menu carries in production, so the preview header looks like the real one.
export default function AccountMenu({ items }: Props) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  const rows = () => Array.from(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])

  function toggle() {
    const next = !open
    setOpen(next)
    if (next) requestAnimationFrame(() => rows()[0]?.focus())
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Escape') { e.preventDefault(); setOpen(false); button.current?.focus(); return }
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    e.preventDefault()
    const list = rows()
    if (!list.length) return
    const i = list.indexOf(document.activeElement as HTMLButtonElement)
    list[e.key === 'ArrowDown' ? (i + 1) % list.length : (i - 1 + list.length) % list.length].focus()
  }

  return (
    <div className="recent-jobs account-menu" ref={root} onKeyDown={onKeyDown}>
      <button ref={button} type="button" className="account-circle" onClick={toggle}
        aria-haspopup="menu" aria-expanded={open} aria-label="Account menu" title="Account">
        <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor"
          strokeWidth="1.4" strokeLinecap="round" aria-hidden="true">
          <circle cx="8" cy="6" r="2.6" />
          <path d="M3.2 13.4c.9-2 2.7-3 4.8-3s3.9 1 4.8 3" />
        </svg>
      </button>
      {open && (
        <div className="recent-jobs-menu account-menu-list" role="menu" aria-label="Account">
          {items.map(item => (
            <button key={item.label} type="button" role="menuitem" className="account-menu-item"
              onClick={() => { setOpen(false); item.onSelect() }}>
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
