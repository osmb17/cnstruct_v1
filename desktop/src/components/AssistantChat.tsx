import { useEffect, useRef, useState } from 'react'
import type { ChatMessage } from '../api'
import type { FormState } from '../types'
import { assistantChat, assistantSetKey, assistantStatus } from '../api'
import MascotIcon from './MascotIcon'

interface Props {
  template: string
  inputs: FormState
  mascot?: string | null
}

export default function AssistantChat({ template, inputs, mascot }: Props) {
  const [open, setOpen] = useState(false)
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [keyInput, setKeyInput] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [thinking, setThinking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const bodyRef = useRef<HTMLDivElement>(null)

  // Check whether a key is configured when the panel first opens.
  useEffect(() => {
    if (open && enabled === null) assistantStatus().then(setEnabled)
  }, [open, enabled])

  // Auto-scroll to the newest message.
  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight })
  }, [messages, thinking])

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
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  if (!open) {
    return (
      <button className="assistant-fab" onClick={() => setOpen(true)} title="Ask Ray, the rebar detailing assistant">
        <MascotIcon size={26} src={mascot} />
        <span>Ask Ray</span>
      </button>
    )
  }

  return (
    <div className="assistant-panel">
      <div className="assistant-head">
        <MascotIcon size={26} src={mascot} />
        <span className="assistant-title">Ray<small>Rebar Detailing Assistant</small></span>
        <button className="assistant-close" onClick={() => setOpen(false)} aria-label="Close">×</button>
      </div>

      {enabled === false ? (
        <div className="assistant-setup">
          <p>Add your Anthropic API key to enable the assistant. It's stored only on this Mac.</p>
          <input
            type="password"
            placeholder="sk-ant-..."
            value={keyInput}
            onChange={(e) => setKeyInput(e.target.value)}
          />
          <button onClick={saveKey}>Save key</button>
          {error && <div className="assistant-error">{error}</div>}
          <p className="assistant-hint">Get a key at console.anthropic.com.</p>
        </div>
      ) : (
        <>
          <div className="assistant-body" ref={bodyRef}>
            {messages.length === 0 && (
              <div className="assistant-empty">
                <div className="assistant-greet"><MascotIcon size={44} src={mascot} /></div>
                <p><strong>Hey, I'm Ray.</strong> Ask me about this barlist, a bar mark,
                ACI 318, or Caltrans standards.</p>
                <p className="assistant-eg">e.g. "Why are the CB bars #5?" · "Explain the hook lengths."</p>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`assistant-msg ${m.role}`}>{m.content}</div>
            ))}
            {thinking && <div className="assistant-msg assistant thinking">Thinking…</div>}
            {error && <div className="assistant-error">{error}</div>}
          </div>
          <div className="assistant-input">
            <textarea
              rows={2}
              placeholder="Ask a question…"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
            />
            <button onClick={send} disabled={thinking || !draft.trim()}>Send</button>
          </div>
        </>
      )}
    </div>
  )
}
