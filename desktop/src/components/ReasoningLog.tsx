import { useState } from 'react'
import type { LogLine } from '../types'

interface Props {
  log: LogLine[]
}

const TAG_CLASS: Record<string, string> = {
  WARN: 'log-warn',
  'AI ✦': 'log-ai',
  DONE: 'log-done',
  '✓ OK': 'log-ok',
}

export default function ReasoningLog({ log }: Props) {
  const [open, setOpen] = useState(false)
  const meaningful = log.filter((l) => l.message.trim() || l.tag.trim())
  if (meaningful.length === 0) return null

  return (
    <div className="reasoning">
      <button className="reasoning-toggle" onClick={() => setOpen((o) => !o)}>
        {open ? '▾' : '▸'} Reasoning log ({meaningful.length} steps)
      </button>
      {open && (
        <div className="reasoning-body">
          {meaningful.map((l, i) => (
            <div key={i} className={`log-line ${TAG_CLASS[l.tag.trim()] ?? ''}`}>
              <span className="log-tag">{l.tag.trim()}</span>
              <span className="log-msg">{l.message}</span>
              {l.detail && <span className="log-detail">{l.detail}</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
