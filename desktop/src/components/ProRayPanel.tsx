import { useEffect, useMemo, useRef, useState } from 'react'
import type { ChatMessage, ProChatRow, ProChatSheet } from '../api'
import { assistantProChat, assistantStatus } from '../api'
import type { ProJob, ProRow } from '../proApi'
import { Markdown } from './RayPanel'
import MascotIcon from './MascotIcon'

// Plan-set Ray for CnstructPRO: answers questions about the uploaded drawings
// ("where is the footing schedule", "which sheets reference detail 5/S3",
// "what drives the W3 quantity") grounded in the extraction — sheet index +
// rows — rather than the classic engine's template/trace context. Classic
// RayPanel is untouched; this is deliberately a separate, smaller panel.

interface Props {
  job: ProJob
  rows: ProRow[]
  // page -> sheet number map derived by CnstructPro from the rows.
  sheetByPage: Map<number, string>
  mascot?: string | null
}

function cell(v: unknown): string {
  const s = String(v ?? '').trim()
  return s.toLowerCase() === 'nan' ? '' : s
}

const STARTERS = [
  'What structures are in this plan set?',
  'Which bars are flagged for review, and why?',
  'Which sheet has the most steel on it?',
]

export default function ProRayPanel({ job, rows, sheetByPage, mascot }: Props) {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [thinking, setThinking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const threadRef = useRef<HTMLDivElement>(null)
  const messagesRef = useRef<ChatMessage[]>([])
  const thinkingRef = useRef(false)

  useEffect(() => { assistantStatus().then(setEnabled) }, [])

  // New job -> new conversation. The grounding context changes wholesale, so a
  // thread about the previous plan set would mislead.
  useEffect(() => {
    setMessages([])
    messagesRef.current = []
    setError(null)
  }, [job.job_id])

  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight })
  }, [messages, thinking])

  const context = useMemo(() => {
    const sheets: ProChatSheet[] = []
    const structuresByPage = new Map<number, Set<string>>()
    for (const r of rows) {
      const p = Number(r.PageNumber)
      if (!Number.isFinite(p) || p <= 0) continue
      const s = cell(r.StructureLabel)
      if (s) {
        if (!structuresByPage.has(p)) structuresByPage.set(p, new Set())
        structuresByPage.get(p)!.add(s)
      }
    }
    const pages = Array.from(
      new Set([...sheetByPage.keys(), ...structuresByPage.keys()]),
    ).sort((a, b) => a - b)
    for (const p of pages) {
      sheets.push({
        page: p,
        sheet: sheetByPage.get(p) ?? '',
        structures: Array.from(structuresByPage.get(p) ?? []).join(', '),
      })
    }
    const chatRows: ProChatRow[] = rows.map((r) => ({
      page: cell(r.PageNumber),
      sheet: sheetByPage.get(Number(r.PageNumber)) ?? '',
      structure: cell(r.StructureLabel),
      mark: cell(r.BarMark),
      size: cell(r.BarSize),
      qty: cell(r.Quantity),
      length: cell(r.CutLengthFinal) || cell(r.CutLength),
      shape: cell(r.BarShape),
      spacing: cell(r.Spacing),
      location: cell(r.Location),
      detail_ref: cell(r.GoverningDetailRef),
      review: cell(r.NeedsReviewReason),
      evidence: cell(r.EvidenceText),
    }))
    return { sheets, rows: chatRows }
  }, [rows, sheetByPage])

  async function send(text: string) {
    const question = text.trim()
    if (!question || thinkingRef.current) return
    const next: ChatMessage[] = [...messagesRef.current, { role: 'user', content: question }]
    messagesRef.current = next
    setMessages(next)
    thinkingRef.current = true
    setThinking(true)
    setError(null)
    try {
      const reply = await assistantProChat(
        { filename: job.filename, job_id: job.job_id },
        context.sheets, context.rows, next,
      )
      const withReply: ChatMessage[] = [...next, { role: 'assistant', content: reply }]
      messagesRef.current = withReply
      setMessages(withReply)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      thinkingRef.current = false
      setThinking(false)
    }
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      const text = draft
      setDraft('')
      void send(text)
    }
  }

  // No key configured: PRO users are on the hosted app where the key is
  // server-managed, so just stay out of the way rather than offer key entry.
  if (enabled !== true) return null

  return (
    <section className="ray pro-ray">
      <div className="ray-head">
        <MascotIcon size={30} src={mascot} />
        <div className="ray-titles">
          <span className="ray-name">Ray</span>
          <span className="ray-sub">answers questions about this plan set</span>
        </div>
      </div>

      {messages.length === 0 && !thinking && (
        <div className="pro-ray-starters">
          {STARTERS.map((q) => (
            <button key={q} className="pro-ray-starter" onClick={() => void send(q)}>
              {q}
            </button>
          ))}
        </div>
      )}

      {(messages.length > 0 || thinking) && (
        <div className="ray-thread" ref={threadRef}>
          {messages.map((m, i) => (
            <div key={i} className={`ray-msg ray-${m.role}`}>
              {m.role === 'assistant' ? <Markdown text={m.content} /> : m.content}
            </div>
          ))}
          {thinking && <div className="ray-msg ray-assistant ray-thinking">Thinking…</div>}
        </div>
      )}

      {error && <div className="ray-error">{error}</div>}

      <div className="ray-ask">
        <textarea
          rows={1}
          placeholder="Ask about the drawings — sheets, schedules, any bar…"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <button onClick={() => { const t = draft; setDraft(''); void send(t) }}
          disabled={thinking || !draft.trim()}>Ask</button>
      </div>
    </section>
  )
}
