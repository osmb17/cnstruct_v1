import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { WorkspaceVisible } from '../lib/workspaceVisibility'
import { createPortal } from 'react-dom'
import type { ChatMessage } from '../api'
import type { FormState } from '../types'
import {
  ApiError,
  assistantChat, assistantExplain, assistantExplainStream,
  assistantChangesStream, assistantSetKey, assistantStatus,
} from '../api'
import MascotIcon from './MascotIcon'

// A question seeded from outside the panel (the barlist table's "Ask Ray"
// buttons). The nonce makes repeat clicks on the same bar fire again.
export interface RaySeed {
  question: string
  nonce: number
}

interface Props {
  template: string
  inputs: FormState
  // Bumped by the parent on every successful generate, so Ray drops a stale
  // explanation and starts fresh for the new barlist.
  resultNonce: number
  hasResult: boolean
  mascot?: string | null
  // Inputs behind the PREVIOUS generated barlist, when there was one. Enables
  // "Explain what changed" — the most instructive thing Ray can show.
  prevInputs?: FormState | null
  seed?: RaySeed | null
  // Phone: the corner dock button covers schedule rows, so the phone shell
  // renders its own entry points and asks the panel not to draw the dock.
  // Desktop never passes this; nothing changes there.
  hideDock?: boolean
  // Bumped by an external entry point (the phone's bottom bar) to open the
  // drawer. Undefined on desktop, where the dock button is the only opener.
  openSignal?: number
  // What the user is looking at, so the drawer can say what Ray is being
  // asked about: the structure, the drawing view, the selected mark.
  context?: RayContext | null
}

export interface RayContext {
  structure: string
  view?: string | null
  mark?: string | null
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

export function Markdown({ text }: { text: string }) {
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

export default function RayPanel({
  template, inputs, resultNonce, hasResult, mascot, prevInputs, seed,
  hideDock = false, openSignal, context,
}: Props) {
  const visible = useContext(WorkspaceVisible)
  const [enabled, setEnabled] = useState<boolean | null>(null)
  // Ray lives in a right-side drawer: the barlist stays readable while he
  // talks about it, and a closed drawer costs nothing but the dock button.
  const [open, setOpen] = useState(false)
  // Set when Ray finishes writing while the drawer is shut, so the dock button
  // can say "there's something here" instead of silently swallowing the reply.
  const [unread, setUnread] = useState(false)
  const [keyInput, setKeyInput] = useState('')
  const [explanation, setExplanation] = useState('')
  const [explaining, setExplaining] = useState(false)
  // Which walkthrough is on screen, so the header names it correctly.
  const [kind, setKind] = useState<'barlist' | 'changes'>('barlist')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [thinking, setThinking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const threadRef = useRef<HTMLDivElement>(null)
  const sectionRef = useRef<HTMLElement>(null)
  const fabRef = useRef<HTMLButtonElement>(null)
  // Mirrors `messages` so the seeded-question effect appends to the current
  // thread rather than a stale copy captured at effect-definition time.
  const messagesRef = useRef<ChatMessage[]>([])
  const thinkingRef = useRef(false)
  // Latest context without re-creating `send` on every selection change.
  const contextRef = useRef<RayContext | null | undefined>(context)
  useEffect(() => { contextRef.current = context }, [context])
  // An external opener (the phone's bottom bar) bumps openSignal; adopt it
  // during render so the drawer opens on that same pass.
  const [seenOpenSignal, setSeenOpenSignal] = useState(openSignal)
  if (openSignal !== seenOpenSignal) {
    setSeenOpenSignal(openSignal)
    if (openSignal !== undefined && openSignal > 0) setOpen(true)
  }

  // Know whether a key is configured (server env or local config).
  useEffect(() => { assistantStatus().then(setEnabled) }, [])

  // New barlist → clear the old walkthrough and conversation. Also re-check
  // the assistant status if the mount-time check said "disabled": at first
  // mount the auth token can still be settling (hosted app), and a failed
  // check must not lock the panel into the add-a-key setup screen forever.
  useEffect(() => {
    setExplanation('')
    setKind('barlist')
    setMessages([])
    messagesRef.current = []
    setError(null)
    if (enabled !== true) assistantStatus().then(setEnabled)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultNonce])

  // Keep the newest follow-up in view.
  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight })
  }, [messages, thinking])

  // Esc closes the drawer, the way every other overlay on the web does.
  useEffect(() => {
    if (!open || !visible) return
    const onEsc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onEsc)
    return () => window.removeEventListener('keydown', onEsc)
  }, [open, visible])

  // Opening clears the unread mark and moves focus into the drawer; closing
  // hands focus back to the dock button so the keyboard never lands nowhere.
  useEffect(() => {
    if (!visible) return
    if (open) {
      setUnread(false)
      sectionRef.current?.focus()
    } else {
      fabRef.current?.focus()
    }
  }, [open, visible])

  // Ray wrote something while shut → badge the dock button.
  useEffect(() => {
    if (!open && (explanation || messages.length > 0)) setUnread(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [explanation, messages.length])

  const send = useCallback(async (text: string) => {
    const question = text.trim()
    if (!question || thinkingRef.current) return
    const next: ChatMessage[] = [...messagesRef.current, { role: 'user', content: question }]
    messagesRef.current = next
    setMessages(next)
    thinkingRef.current = true
    setThinking(true)
    setError(null)
    try {
      // Context handoff: the thread on screen keeps the words the user typed;
      // the copy sent to Ray carries where they are looking (structure, view,
      // selected mark) ahead of the newest question, so "where does this bar
      // go?" has a bar. Only when the shell supplied a context.
      const ctx = contextRef.current
      const outgoing = ctx?.mark
        ? next.map((m, i) => (i === next.length - 1
            ? { ...m, content: `[Looking at ${ctx.structure}${ctx.view ? `, ${ctx.view}` : ''}, mark ${ctx.mark}] ${m.content}` }
            : m))
        : next
      const reply = await assistantChat(template, inputs, outgoing)
      const withReply: ChatMessage[] = [...next, { role: 'assistant', content: reply }]
      messagesRef.current = withReply
      setMessages(withReply)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      thinkingRef.current = false
      setThinking(false)
    }
  }, [template, inputs])

  // A bar's "Ask Ray" button was clicked in the barlist table.
  useEffect(() => {
    if (!seed?.question) return
    setOpen(true)
    void send(seed.question)
    // Fire once per click, not on every unrelated re-render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed?.nonce])

  // Stream a walkthrough into the explanation pane. `run` does the streaming;
  // `fallback` (when given) is used if the API build has no streaming route.
  async function runExplain(
    which: 'barlist' | 'changes',
    run: (onText: (chunk: string) => void) => Promise<void>,
    fallback?: () => Promise<string>,
  ) {
    if (explaining) return
    setExplaining(true)
    setExplanation('')
    setKind(which)
    setError(null)
    try {
      let streamed = false
      try {
        await run((chunk) => {
          streamed = true
          setExplanation((prev) => prev + chunk)
        })
      } catch (e) {
        // Only fall back for a route the server doesn't have, and only if
        // nothing was written yet — otherwise we'd duplicate the text.
        const missingRoute = e instanceof ApiError && e.status === 404
        if (!missingRoute || streamed || !fallback) throw e
        setExplanation(await fallback())
      }
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setExplaining(false)
    }
  }

  const explainBarlist = () => runExplain(
    'barlist',
    (onText) => assistantExplainStream(template, inputs, onText),
    () => assistantExplain(template, inputs),
  )

  const explainChanges = () => {
    if (!prevInputs) return
    return runExplain(
      'changes',
      (onText) => assistantChangesStream(template, inputs, prevInputs, onText),
    )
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

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      const text = draft
      setDraft('')
      void send(text)
    }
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

  const showButtons = hasResult && !explanation && !explaining

  // No key configured. On the hosted app the user can't set one (server-managed);
  // on the desktop/local build, offer the key field.
  const body = enabled === false ? (
    <div className="ray-setup">
      <p>Connect an Anthropic API key to turn Ray on. It stays on this machine.</p>
      <div className="ray-setup-row">
        <input type="password" placeholder="sk-ant-..." value={keyInput}
          onChange={(e) => setKeyInput(e.target.value)} />
        <button onClick={saveKey}>Enable Ray</button>
      </div>
      {error && <div className="ray-error">{error}</div>}
    </div>
  ) : (
    <>
      {!hasResult && (
        <p className="ray-idle">Generate a barlist and I'll walk you through every bar,
        what it does and where the numbers come from.</p>
      )}

      {/* A mark is selected (phone shell): the questions a detailer asks
          about one bar, ready to tap. Each goes through send(), so the
          selected-mark context rides along with it. */}
      {hasResult && context?.mark && !thinking && (
        <div className="ray-mark-asks">
          <span className="ray-mark-asks-label">About MK {context.mark}</span>
          {[
            'Where does this bar go?',
            'Why is this length what it is?',
            'What does this bend mean?',
            'Show me the dimensions used for this bar.',
          ].map((q) => (
            <button key={q} type="button" className="ray-mark-ask" onClick={() => void send(q)}>
              {q}
            </button>
          ))}
        </div>
      )}

      {showButtons && (
        <div className="ray-actions">
          <button className="ray-explain-btn" onClick={explainBarlist} disabled={enabled === null}>
            <MascotIcon size={20} src={mascot} />
            Explain this barlist
          </button>
          {prevInputs && (
            <button className="ray-explain-btn ray-changes-btn" onClick={explainChanges}
              disabled={enabled === null}
              title="Compare this barlist with the one before your last edit">
              Explain what changed
            </button>
          )}
        </div>
      )}

      {explaining && !explanation && (
        <div className="ray-thinking-state">
          <span className="ray-caret" aria-hidden />
          {kind === 'changes'
            ? 'Ray is comparing the two barlists…'
            : 'Ray is reading the barlist and writing it up…'}
        </div>
      )}

      {explanation && (
        <div className="ray-explanation">
          <Markdown text={explanation} />
          {explaining && <span className="ray-caret" aria-hidden />}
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
    </>
  )

  // Portalled to <body> so no ancestor's transform/overflow can trap the fixed
  // positioning, and so the drawer overlays the barlist instead of shifting it.
  return createPortal(
    <div hidden={!visible} style={{ display: visible ? 'contents' : 'none' }}>
      {!hideDock && <button
        ref={fabRef}
        className={`ray-dock${open ? ' is-open' : ''}`}
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={open ? 'Close Ray' : 'Ask Ray about this barlist'}
        title={open ? 'Close Ray' : 'Ask Ray about this barlist'}
      >
        <MascotIcon size={26} src={mascot} />
        <span className="ray-dock-label">Ray</span>
        {unread && !open && <span className="ray-dock-dot" aria-hidden />}
      </button>}

      {/* Scrim only matters on narrow screens, where the drawer covers the
          table; on desktop the table stays visible and clickable beside it. */}
      <div className={`ray-scrim${open ? ' is-open' : ''}`} onClick={() => setOpen(false)} aria-hidden />

      <section
        className={`ray ray-drawer${open ? ' is-open' : ''}`}
        ref={sectionRef}
        role="dialog"
        aria-label="Ray"
        tabIndex={-1}
        inert={!open}
      >
        <div className="ray-drawer-head">
          {head}
          <button className="ray-close" onClick={() => setOpen(false)} aria-label="Close">×</button>
        </div>

        {context && (
          <div className="ray-context" aria-label="What Ray is looking at">
            <span className="ray-context-item">{context.structure}</span>
            {context.view && <span className="ray-context-item">{context.view}</span>}
            {context.mark && <span className="ray-context-item is-mark">MK {context.mark}</span>}
          </div>
        )}

        <div className="ray-drawer-body">{body}</div>

        {enabled !== false && (explanation || messages.length > 0 || context?.mark) && !explaining && (
          <div className="ray-ask">
            <textarea rows={1} placeholder="Ask Ray a follow-up…" value={draft}
              onChange={(e) => setDraft(e.target.value)} onKeyDown={onKeyDown} />
            <button onClick={() => { const t = draft; setDraft(''); void send(t) }}
              disabled={thinking || !draft.trim()}>Ask</button>
          </div>
        )}
      </section>
    </div>,
    document.body,
  )
}
