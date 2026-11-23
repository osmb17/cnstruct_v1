// Markup: Open PDF Studio (OPS), hosted on its own address, in a sandboxed
// frame over the Front Desk workspace. This page owns the bridge (bridge.ts):
// it answers the app's open / save / versions / list requests through the
// marked-copy routes, so the app itself never calls cnstruct's API. A save
// stores a new version of a marked copy; the contractor's original attachment
// is never changed. Close (or Esc in this header) asks the app for unsaved
// markups first. The header also has Send to Takeoff (original by default, or
// the marked copy's latest version), its copies read again after each save.
import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react'
import { fetchMarkedBytes, getMarkedCopies, listProTakeoffs, saveMarkedVersion } from '../frontdeskApi'
import type { MarkedCopies, MarkedSave, ProLink } from '../frontdeskApi'
import { ProTakeoffAction } from '../ProTakeoff'
import { MarkupBridge, refFor, toBridgeVersion } from './bridge'
import type { BridgeApi } from './bridge'
import { MARKUP_BUNDLE_URL, MARKUP_OPS_VERSION, OPS_SOURCE_URL, bundleOrigin, frameSrc, markupBundleUsable } from './config'
import { setLeaveCheck } from './leaveGuard'

/** Exactly this: the app keeps its own storage (Dane's settings) and nothing more. Never `credentialless`. */
const SANDBOX = 'allow-scripts allow-same-origin allow-downloads allow-modals'
const UNSAVED = 'You have unsaved markups. Close anyway?'
const NO_ANSWER = 'Markup did not answer, so it could not check for unsaved markups. Close anyway?'
/** How long Close waits for the app to list its tabs before asking the user. */
const CLOSE_CHECK_MS = 5_000
/** How often an open document is asked for unsaved tabs, for the reload / tab-close warning. */
const DIRTY_POLL_MS = 10_000
const OPS_REPO = OPS_SOURCE_URL.split('/tree/')[0]
const VERSION = /^[0-9A-Za-z][0-9A-Za-z._-]*$/

/** The OPS version: the configured one, else the bundle path's /ops/<version>/; null when neither reads. */
function opsVersion(bundleUrl: string): string | null {
  if (VERSION.test(MARKUP_OPS_VERSION)) return MARKUP_OPS_VERSION
  const fromPath = /\/ops\/([^/]+)\//.exec(new URL(bundleUrl).pathname)?.[1]
  return fromPath && VERSION.test(fromPath) ? fromPath : null
}

const two = (n: number) => String(n).padStart(2, '0')

/** The header's "last save": when, and where it went. Versions are numbered
 *  as the app's own version list shows them: the original is 1, so stored
 *  version k is version k+1 (R29). */
function saveText(r: MarkedSave, at: Date): string {
  const time = `${two(at.getHours())}:${two(at.getMinutes())}`
  const v = toBridgeVersion(r.version)
  if (r.conflict) return `Saved ${time} as a separate copy (someone else saved first): ${r.label}, version ${v}`
  return r.copy === 1 ? `Saved ${time} · marked copy, version ${v}` : `Saved ${time} · ${r.label}, version ${v}`
}

/** While Markup covers the workspace, everything under it is inert (no Tab, no
 *  click): each covered element beside the view's ancestors up to the workspace. */
function inertUnder(view: HTMLElement): () => void {
  const workspace = view.closest('.fd-workspace')
  const made: Element[] = []
  if (!workspace) return () => {}
  for (let el: Element = view; el !== workspace && el.parentElement; el = el.parentElement) {
    for (const sib of Array.from(el.parentElement.children)) {
      if (sib === el || sib.hasAttribute('inert')) continue
      sib.setAttribute('inert', '')
      made.push(sib)
    }
  }
  return () => { for (const el of made) el.removeAttribute('inert') }
}

/** Whether the app has unsaved changes in any tab ('unknown' when it does not answer in time or refuses). */
async function unsavedTabs(bridge: MarkupBridge): Promise<'clean' | 'unsaved' | 'unknown'> {
  try {
    const answer = await bridge.ask('app.run', { naam: 'pdf_list_tabs', argumenten: {} }, CLOSE_CHECK_MS)
    const tabs = (answer as { tabs?: unknown } | null)?.tabs
    if (!Array.isArray(tabs)) return 'unknown'
    return tabs.some((t) => (t as { modified?: unknown } | null)?.modified === true) ? 'unsaved' : 'clean'
  } catch {
    return 'unknown'
  }
}

/** The licence line: what runs in the frame, its source, its notices and our changes to it. */
function Credit({ bundleUrl }: { bundleUrl: string }) {
  const version = opsVersion(bundleUrl)
  const line = `Markup is Open PDF Studio ${version ? `${version} ` : ''}(LGPL-3.0-or-later)`
  const link = (href: string, text: string) => <a href={href} target="_blank" rel="noopener noreferrer">{text}</a>
  return (
    <footer className="fd-markup-credit">
      <span>{line}</span>
      {link(version ? `${OPS_REPO}/tree/v${version}` : OPS_REPO, 'Source')}
      {link(`${bundleUrl}THIRD-PARTY-NOTICES.txt`, 'Notices')}
      {link(`${bundleUrl}MODIFICATIONS.txt`, 'Modifications')}
    </footer>
  )
}

export default function MarkupView({ orderId, index, filename, onClose }: {
  orderId: string; index: number; filename: string | null; onClose: () => void
}) {
  const bundleUrl = MARKUP_BUNDLE_URL
  const usable = markupBundleUsable(bundleUrl)
  const name = filename ?? `attachment ${index}`
  const viewRef = useRef<HTMLElement>(null)
  const frameRef = useRef<HTMLIFrameElement>(null)
  // The live bridge, and whether the app has opened a document (before that nothing can be unsaved).
  const bridgeRef = useRef<MarkupBridge | null>(null)
  const openedRef = useRef(false)
  const closingRef = useRef(false)
  // The last answer about unsaved tabs, for the reload / tab-close warning.
  const dirtyRef = useRef<'clean' | 'unsaved' | 'unknown'>('unknown')
  const [closing, setClosing] = useState(false)
  const [lastSave, setLastSave] = useState<string | null>(null)
  const [notice, setNotice] = useState<{ text: string; tone: string } | null>(null)
  // Send to Takeoff in the header: links re-read after each send, copies after each save.
  const [links, setLinks] = useState<ProLink[] | null>(null)
  const [linksError, setLinksError] = useState<string | null>(null)
  const [linkTick, setLinkTick] = useState(0)
  const [marked, setMarked] = useState<MarkedCopies | null>(null)
  const [savedTick, setSavedTick] = useState(0)

  useEffect(() => { viewRef.current?.focus() }, [])
  useLayoutEffect(() => (viewRef.current ? inertUnder(viewRef.current) : undefined), [])

  useEffect(() => {
    let live = true
    listProTakeoffs(orderId)
      .then((l) => { if (live) { setLinks(l); setLinksError(null) } })
      .catch((e: unknown) => { if (live) setLinksError(e instanceof Error ? e.message : String(e)) })
    return () => { live = false }
  }, [orderId, linkTick])

  // A failed read keeps the copies read before (versions are never removed; the original stays the default).
  useEffect(() => {
    let live = true
    getMarkedCopies(orderId, index)
      .then((m) => { if (live) setMarked(m) })
      .catch((e: unknown) => {
        if (live) console.warn('Markup: could not read the marked copies, so Send to Takeoff offers the original only.', e)
      })
    return () => { live = false }
  }, [orderId, index, savedTick])

  // The bridge and its message listener live exactly as long as the frame.
  useEffect(() => {
    if (!usable) return
    let live = true
    let viewAsked = false
    const api: BridgeApi = {
      summary: (t) => getMarkedCopies(t.orderId, t.index),
      // Fresh bytes on every call, never cached: the bridge transfers the buffer to the frame, which detaches it.
      bytes: (t, version) => (version === null
        ? fetchMarkedBytes(t.orderId, t.index)
        : fetchMarkedBytes(t.orderId, t.index, t.copy, version)),
      // A refused save replaces the last "Saved …" line: that save is no longer the latest word.
      save: (t, base, bytes) => saveMarkedVersion(t.orderId, t.index, t.copy, base, bytes).catch((e: unknown) => {
        if (live) {
          setLastSave(null)
          setNotice({ text: `Not saved: ${e instanceof Error ? e.message : String(e)}`, tone: 'fout' })
        }
        throw e
      }),
    }
    const bridge: MarkupBridge = new MarkupBridge({
      frame: () => frameRef.current?.contentWindow ?? null,
      bundleOrigin: bundleOrigin(bundleUrl),
      api,
      events: {
        opened() {
          openedRef.current = true
          if (!live) return
          setNotice(null)
          if (viewAsked) return
          // Once: the continuous view is the sharp one on dense sheets.
          viewAsked = true
          bridge.ask('app.run', { naam: 'pdf_set_view_mode', argumenten: { mode: 'continuous' } }).catch((e: unknown) => {
            if (live) console.warn('Markup: the app did not switch to continuous view', e)
          })
        },
        notice(text, tone) { if (live) setNotice({ text, tone }) },
        saved(result) {
          if (!live) return
          setLastSave(saveText(result, new Date()))
          setSavedTick((n) => n + 1)
        },
      },
      first: { orderId, index, copy: 1 },
    })
    bridgeRef.current = bridge
    const onMessage = (e: MessageEvent) => {
      // Rejects only when a page handler throws after the app had its answer.
      bridge.handleMessage(e).catch((err: unknown) => {
        console.error('Markup: a page handler failed after the app had its answer', err)
      })
    }
    window.addEventListener('message', onMessage)
    // Reload, tab close or typing an address: the browser's own warning while markups may be unsaved.
    const onUnload = (e: BeforeUnloadEvent) => {
      if (!openedRef.current || dirtyRef.current === 'clean') return
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', onUnload)
    let polling = false
    const poll = setInterval(() => {
      if (!openedRef.current || polling || closingRef.current) return
      polling = true
      void unsavedTabs(bridge).then((state) => { polling = false; if (live) dirtyRef.current = state })
    }, DIRTY_POLL_MS)
    return () => {
      live = false
      clearInterval(poll)
      window.removeEventListener('beforeunload', onUnload)
      window.removeEventListener('message', onMessage)
      bridgeRef.current = null
      openedRef.current = false
    }
  }, [usable, bundleUrl, orderId, index])

  /** Whether the view may go: nothing open, every tab saved, or the user says so. Close, Esc
   *  and every way out of Front Desk (the leave guard) ask through here. */
  async function mayLeave(): Promise<boolean> {
    const bridge = bridgeRef.current
    if (!bridge || !openedRef.current) return true
    closingRef.current = true
    setClosing(true)
    let state: 'clean' | 'unsaved' | 'unknown'
    try {
      state = await unsavedTabs(bridge)
    } finally {
      closingRef.current = false
      setClosing(false)
    }
    if (bridgeRef.current !== bridge) return true      // already gone
    dirtyRef.current = state
    return state === 'clean' || window.confirm(state === 'unsaved' ? UNSAVED : NO_ANSWER)
  }

  async function close() {
    if (closingRef.current) return
    if (!bridgeRef.current || !openedRef.current) {
      onClose()                                       // nothing open: close at once
      return
    }
    if (await mayLeave()) onClose()
  }

  // Leaving Front Desk (tool tabs, logo, jobs tray, Back/Forward, another attachment) asks here first.
  const mayLeaveRef = useRef(mayLeave)
  useEffect(() => { mayLeaveRef.current = mayLeave })
  useEffect(() => setLeaveCheck(() => (closingRef.current ? Promise.resolve(false) : mayLeaveRef.current())), [])

  /** Close and Esc both come here; nothing they do may end as an unhandled rejection. */
  function requestClose() {
    close().catch((e: unknown) => { console.error('Markup: Close failed', e) })
  }

  // Esc reaches this page only while focus is outside the frame (the app keeps its own keys).
  const onEscape = useEffectEvent(() => { requestClose() })
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onEscape() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <section ref={viewRef} className="fd-markup" role="dialog" aria-label="Markup" tabIndex={-1}>
      <header className="fd-markup-head">
        <span className="fd-markup-title">Markup</span>
        <span className="fd-markup-name" title={name}>{name}</span>
        <span className="fd-markup-order">Order {orderId}</span>
        <span className="fd-markup-kept" title="Saves go to a marked copy. The contractor's original attachment never changes.">
          Original kept
        </span>
        {lastSave && <span className="fd-markup-saved" role="status">{lastSave}</span>}
        {notice && (
          <span className={`fd-markup-notice fd-markup-${notice.tone}`} role={notice.tone === 'fout' ? 'alert' : 'status'}>
            {notice.text}
          </span>
        )}
        {links ? (
          // Markup only opens PDFs (its entry points check), so this row is one.
          <ProTakeoffAction orderId={orderId} att={{ index, filename, content_type: 'application/pdf' }} links={links}
            marked={marked} onChanged={() => setLinkTick((n) => n + 1)} />
        ) : linksError && (
          <span className="fd-markup-notice fd-markup-fout" title={linksError}>Takeoff status could not be read</span>
        )}
        <button type="button" className="fd-close" aria-label="Close Markup" disabled={closing} onClick={requestClose}>
          {closing ? 'Checking…' : 'Close'}
        </button>
      </header>
      {usable ? (
        <>
          <iframe ref={frameRef} className="fd-markup-frame" title={`Open PDF Studio: ${name}`}
            src={frameSrc(bundleUrl, window.location.origin, refFor({ orderId, index, copy: 1 }))} sandbox={SANDBOX} />
          <Credit bundleUrl={bundleUrl} />
        </>
      ) : (
        <p className="fd-empty">Markup is not set up on this site.</p>
      )}
    </section>
  )
}
