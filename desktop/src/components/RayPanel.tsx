import { useEffect, useRef, useState } from 'react'
import type { ChatMessage } from '../api'
import type { FormState } from '../types'
import {
  assistantChat, assistantExplain, assistantSetKey, assistantStatus,
} from '../api'
import MascotIcon from './MascotIcon'

interface Props {
  template: string
  inputs: FormState
  // Bumped by the parent on every successful generate, so Ray drops a stale
  // explanation and starts fresh for the new barlist.
  resultNonce: number
  hasResult: boolean
  mascot?: string | null
}

// ── Tiny markdown renderer ────────────────────────────────────────────────
// Ray writes **bold**, `code`, ## headings and - bullets. Render just those,
// tolerant of partial markers mid-stream (never throws on unbalanced **/`).
function inline(text: string, keyBase: string) {
  const nodes: React.ReactNode[] = []
  const re = /(\*\*([^*]+)\*\*|`([^`]+)`)/g
  let last = 0
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) nodes.push(text.slice(last, m.index))
    if (m[2] !== undefined) nodes.push(<strong key={`${keyBase}-b${i}`}>{m[2]}</strong>)
    else if (m[3] !== undefined) nodes.push(<code key={`${keyBase}-c${i}`}>{m[3]}</code>)
    last = m.index + m[0].length
    i++
  }
  if (last < text.length) nodes.push(text.slice(last))
  return nodes
}

function Markdown({ text }: { text: string }) {
  const lines = text.split('\n')
  const out: React.ReactNode[] = []
  let bullets: string[] = []
  const flush = () => {
    if (bullets.length) {
      out.push(
        <ul key={`ul${out.length}`} className="ray-ul">
          {bullets.map((b, i) => <li key={i}>{inline(b, `li${out.length}-${i}`)}</li>)}
        </ul>,
      )
      bullets = []
    }
  }
  lines.forEach((raw, idx) => {
    const line = raw.trimEnd()
    if (!line.trim()) { flush(); return }
    const h = /^(#{1,3})\s+(.*)$/.exec(line)
    const bullet = /^[-*]\s+(.*)$/.exec(line)
    if (bullet) { bullets.push(bullet[1]); return }
    flush()
    if (h) out.push(<h4 key={idx} className="ray-h">{inline(h[2], `h${idx}`)}</h4>)
    else out.push(<p key={idx} className="ray-p">{inline(line, `p${idx}`)}</p>)
  })
  flush()
  return <>{out}</>
}

export default function RayPanel({ template, inputs, resultNonce, hasResult, mascot }: Props) {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [keyInput, setKeyInput] = useState('')
  const [explanation, setExplanation] = useState('')
  const [explaining, setExplaining] = useState(false)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [thinking, setThinking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const threadRef = useRef<HTMLDivElement>(null)

  // Know whether a key is configured (server env or local config).
  useEffect(() => { assistantStatus().then(setEnabled) }, [])

  // New barlist → clear the old walkthrough and conversation. Also re-check
  // the assistant status if the mount-time check said "disabled": at first
  // mount the auth token can still be settling (hosted app), and a failed
  // check must not lock the panel into the add-a-key setup screen forever.
  useEffect(() => {
    setExplanation('')
    setMessages([])
    setError(null)
    if (enabled !== true) assistantStatus().then(setEnabled)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultNonce])

  // Keep the newest follow-up in view.
  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight })
  }, [messages, thinking])

  async function explain() {
    if (explaining) return
    setExplaining(true)
    setExplanation('')
    setError(null)
    try {
      setExplanation(await assistantExplain(template, inputs))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setExplaining(false)
    }
  }

  async function saveKey() {
    const k = keyInput.trim()
    if (!k) return
    try {
      await assistantSetKey(k)
      setEnabled(true)
      setKeyInput('')
      setError(null)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function send() {
    const text = draft.trim()
    if (!text || thinking) return
    const next = [...messages, { role: 'user' as const, content: text }]
    setMessages(next)
    setDraft('')
    setThinking(true)
    setError(null)
    try {
      const reply = await assistantChat(template, inputs, next)
      setMessages([...next, { role: 'assistant', content: reply }])
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setThinking(false)
    }
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  const head = (
    <div className="ray-head">
      <MascotIcon size={30} src={mascot} />
      <div className="ray-titles">
        <span className="ray-name">Ray</span>
        <span className="ray-sub">explains what the engine did, in plain language</span>
      </div>
    </div>
  )

  // No key configured. On the hosted app the user can't set one (server-managed);
  // on the desktop/local build, offer the key field.
  if (enabled === false) {
    return (
      <section className="ray">
        {head}
        <div className="ray-setup">
          <p>Connect an Anthropic API key to turn Ray on. It stays on this machine.</p>
          <div className="ray-setup-row">
            <input type="password" placeholder="sk-ant-..." value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)} />
            <button onClick={saveKey}>Enable Ray</button>
          </div>
          {error && <div className="ray-error">{error}</div>}
        </div>
      </section>
    )
  }

  return (
    <section className="ray">
      {head}

      {!hasResult && (
        <p className="ray-idle">Generate a barlist and I'll walk you through every bar,
        what it does and where the numbers come from.</p>
      )}

      {hasResult && !explanation && !explaining && (
        <button className="ray-explain-btn" onClick={explain} disabled={enabled === null}>
          <MascotIcon size={20} src={mascot} />
          Explain this barlist
        </button>
      )}

      {explaining && !explanation && (
        <div className="ray-thinking-state">
          <span className="ray-caret" aria-hidden />
          Ray is reading the barlist and writing it up… this takes a few seconds.
        </div>
      )}

      {explanation && (
        <div className="ray-explanation"><Markdown text={explanation} /></div>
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

      {(explanation || messages.length > 0) && !explaining && (
        <div className="ray-ask">
          <textarea rows={1} placeholder="Ask Ray a follow-up…" value={draft}
            onChange={(e) => setDraft(e.target.value)} onKeyDown={onKeyDown} />
          <button onClick={send} disabled={thinking || !draft.trim()}>Ask</button>
        </div>
      )}
    </section>
  )
}
