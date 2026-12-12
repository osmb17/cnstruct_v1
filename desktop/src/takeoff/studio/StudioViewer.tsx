// PDF Studio (Open PDF Studio, hosted on its own address) as Takeoff's drawing
// viewer, in a sandboxed frame. This page owns the bridge (bridge.ts): it
// answers the app's open / save / versions / list requests through the job's
// marked-copy routes, so the app itself never calls cnstruct's API.
//
// - Before any save the app opens the job's original PDF; after that, the
//   newest marked copy.
// - A save stores a new version of a marked copy. The original never changes,
//   and the AI reads only the original: nothing from the AI is drawn here.
// - The parent asks about unsaved markups and the sheet on screen through a
//   ref (StudioHandle). Every exit that would drop the drawing goes through
//   leaveGuard, which asks this view first.
import { useEffect, useImperativeHandle, useRef, useState } from 'react'
import type { Ref } from 'react'
import { StudioBridge, refFor, toBridgeVersion } from './bridge'
import { saveText } from './studioText'
import type { BridgeApi } from './bridge'
import { MARKUP_BUNDLE_URL, MARKUP_OPS_VERSION, OPS_SOURCE_URL, bundleOrigin, frameSrc, markupBundleUsable } from './config'
import { setLeaveCheck } from './leaveGuard'
import { fetchMarkedPdf, fetchSourcePdf, getMarkedCopies, saveMarkedVersion } from './studioApi'
import type { MarkedSave } from './studioApi'

/** Exactly this: the app keeps its own storage (its settings) and nothing more. Never `credentialless`. */
const SANDBOX = 'allow-scripts allow-same-origin allow-downloads allow-modals'
export const UNSAVED_PROMPT = 'You have unsaved markups. Continue without saving them?'
export const NO_ANSWER_PROMPT = 'PDF Studio did not answer, so it could not check for unsaved markups. Continue anyway?'
/** How long an exit waits for the app to list its tabs before asking the user. */
const LEAVE_CHECK_MS = 5_000
/** How often an open drawing is asked for unsaved tabs, for the reload / tab-close warning. */
const DIRTY_POLL_MS = 10_000
const OPS_REPO = OPS_SOURCE_URL.split('/tree/')[0]
const VERSION = /^[0-9A-Za-z][0-9A-Za-z._-]*$/

export type UnsavedState = 'clean' | 'unsaved' | 'unknown'
export interface StudioStatus { text: string; tone: 'info' | 'error' }
export interface StudioHandle {
  /** Whether PDF Studio holds unsaved markups ('unknown' when it does not answer). */
  unsaved(): Promise<UnsavedState>
  /** The sheet PDF Studio is showing (1-based), or null when it does not say. */
  currentPage(): Promise<number | null>
}

/** The OPS version: the configured one, else the bundle path's /ops/<version>/; null when neither reads. */
function opsVersion(bundleUrl: string): string | null {
  if (VERSION.test(MARKUP_OPS_VERSION)) return MARKUP_OPS_VERSION
  const fromPath = /\/ops\/([^/]+)\//.exec(new URL(bundleUrl).pathname)?.[1]
  return fromPath && VERSION.test(fromPath) ? fromPath : null
}

interface Tab { modified?: unknown; active?: unknown; currentPage?: unknown }
async function tabs(bridge: StudioBridge, naam: string): Promise<Tab[] | null> {
  const answer = await bridge.ask('app.run', { naam, argumenten: {} }, LEAVE_CHECK_MS)
  const list = (answer as { tabs?: unknown } | null)?.tabs
  return Array.isArray(list) ? list as Tab[] : null
}

async function unsavedTabs(bridge: StudioBridge): Promise<UnsavedState> {
  try {
    const list = await tabs(bridge, 'pdf_list_tabs')
    if (!list) return 'unknown'
    return list.some((t) => t?.modified === true) ? 'unsaved' : 'clean'
  } catch {
    return 'unknown'
  }
}

/** The licence line: what runs in the frame, its source, its notices and our changes to it. */
function Credit({ bundleUrl }: { bundleUrl: string }) {
  const version = opsVersion(bundleUrl)
  const link = (href: string, text: string) => <a href={href} target="_blank" rel="noopener noreferrer">{text}</a>
  return (
    <footer className="sf-credit">
      <span>PDF Studio is Open PDF Studio {version ? `${version} ` : ''}(LGPL-3.0-or-later)</span>
      {link(version ? `${OPS_REPO}/tree/v${version}` : OPS_REPO, 'Source')}
      {link(`${bundleUrl}THIRD-PARTY-NOTICES.txt`, 'Notices')}
      {link(`${bundleUrl}MODIFICATIONS.txt`, 'Modifications')}
    </footer>
  )
}

export default function StudioViewer({ jobId, filename, onStatus, onSaved, ref }: {
  jobId: string
  filename: string | null
  /** What PDF Studio last said (opened, saved, refused); the job frame shows it. */
  onStatus?: (status: StudioStatus | null) => void
  onSaved?: (save: MarkedSave) => void
  ref?: Ref<StudioHandle>
}) {
  const bundleUrl = MARKUP_BUNDLE_URL
  const usable = markupBundleUsable(bundleUrl)
  const name = filename || 'drawing.pdf'
  const frameRef = useRef<HTMLIFrameElement>(null)
  // The live bridge, and whether the app has opened a drawing (before that nothing can be unsaved).
  const bridgeRef = useRef<StudioBridge | null>(null)
  const openedRef = useRef(false)
  const checkingRef = useRef(false)
  // The last answer about unsaved tabs, for the reload / tab-close warning.
  const dirtyRef = useRef<UnsavedState>('unknown')
  // The copy to open: the one with the newest save, or copy 1 (the original) before any save.
  const [first, setFirst] = useState<{ copy: number; version: number | null } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const statusRef = useRef(onStatus)
  const savedRef = useRef(onSaved)
  useEffect(() => { statusRef.current = onStatus; savedRef.current = onSaved })

  useEffect(() => {
    if (!usable) return
    let live = true
    statusRef.current?.({ text: 'Opening the drawing…', tone: 'info' })
    getMarkedCopies(jobId).then((m) => {
      if (!live) return
      if (!m) { setFailed('PDF Studio is not available for this job.'); return }
      setFirst({ copy: m.latest?.copy ?? 1, version: m.latest?.version ?? null })
    }).catch((e: unknown) => {
      if (live) setFailed(`The drawing could not be opened: ${e instanceof Error ? e.message : String(e)}`)
    })
    return () => { live = false; statusRef.current?.(null) }
  }, [usable, jobId, attempt])

  // The bridge and its message listener live exactly as long as the frame.
  const copy = first?.copy ?? null
  const openedVersion = first?.version ?? null
  useEffect(() => {
    if (!usable || copy === null) return
    let live = true
    let viewAsked = false
    const say = (text: string, tone: StudioStatus['tone'] = 'info') => { if (live) statusRef.current?.({ text, tone }) }
    const api: BridgeApi = {
      summary: async (t) => {
        const m = await getMarkedCopies(t.jobId)
        if (!m) throw new Error('PDF Studio is not available for this job.')
        return m
      },
      // Fresh bytes on every call: the bridge transfers the buffer to the frame, which detaches it.
      bytes: (t, version) => (version === null ? fetchSourcePdf(t.jobId) : fetchMarkedPdf(t.jobId, t.copy, version)),
      // The refusal reaches the app too (it tells the user in its own window).
      save: (t, base, bytes) => saveMarkedVersion(t.jobId, t.copy, base, bytes).catch((e: unknown) => {
        say(e instanceof Error ? e.message : String(e), 'error')
        throw e
      }),
    }
    const bridge: StudioBridge = new StudioBridge({
      frame: () => frameRef.current?.contentWindow ?? null,
      bundleOrigin: bundleOrigin(bundleUrl),
      api,
      events: {
        opened() {
          openedRef.current = true
          say(openedVersion === null ? 'Original drawing. Saves go to a marked copy.'
            : `Marked copy, version ${toBridgeVersion(openedVersion)}`)
          if (viewAsked) return
          // Once: the continuous view is the sharp one on dense sheets.
          viewAsked = true
          bridge.ask('app.run', { naam: 'pdf_set_view_mode', argumenten: { mode: 'continuous' } }).catch((e: unknown) => {
            if (live) console.warn('PDF Studio did not switch to continuous view', e)
          })
        },
        notice(text, tone) { say(text, tone === 'fout' ? 'error' : 'info') },
        saved(result) {
          if (!live) return
          say(saveText(result, new Date()))
          savedRef.current?.(result)
        },
      },
      first: { jobId, copy },
      name,
    })
    bridgeRef.current = bridge
    const onMessage = (e: MessageEvent) => {
      // Rejects only when a page handler throws after the app had its answer.
      bridge.handleMessage(e).catch((err: unknown) => {
        console.error('PDF Studio: a page handler failed after the app had its answer', err)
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
      if (!openedRef.current || polling || checkingRef.current) return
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
      dirtyRef.current = 'unknown'
    }
  }, [usable, bundleUrl, jobId, copy, openedVersion, name])

  async function unsaved(): Promise<UnsavedState> {
    const bridge = bridgeRef.current
    if (!bridge || !openedRef.current) return 'clean'
    checkingRef.current = true
    try {
      const state = await unsavedTabs(bridge)
      if (bridgeRef.current === bridge) dirtyRef.current = state
      return bridgeRef.current === bridge ? state : 'clean'      // already gone: nothing left to lose
    } finally {
      checkingRef.current = false
    }
  }

  async function currentPage(): Promise<number | null> {
    const bridge = bridgeRef.current
    if (!bridge || !openedRef.current) return null
    try {
      const list = await tabs(bridge, 'pdf_stand')
      const tab = list?.find((t) => t?.active === true) ?? list?.[0]
      const page = tab?.currentPage
      return typeof page === 'number' && Number.isInteger(page) && page >= 1 ? page : null
    } catch {
      return null
    }
  }

  const handle = useRef<StudioHandle>({ unsaved, currentPage })
  useEffect(() => { handle.current = { unsaved, currentPage } })
  useImperativeHandle(ref, () => ({
    unsaved: () => handle.current.unsaved(),
    currentPage: () => handle.current.currentPage(),
  }), [])

  // Every exit that would drop this drawing asks here first (leaveGuard).
  useEffect(() => setLeaveCheck(async () => {
    if (checkingRef.current) return false
    const state = await handle.current.unsaved()
    return state === 'clean' || window.confirm(state === 'unsaved' ? UNSAVED_PROMPT : NO_ANSWER_PROMPT)
  }), [])

  if (!usable) return <p className="sf-message">PDF Studio is not set up on this site.</p>
  if (failed) {
    return (
      <p className="sf-message" role="alert">
        {failed}{' '}
        <button type="button" className="sf-btn small" onClick={() => { setFailed(null); setFirst(null); setAttempt((n) => n + 1) }}>
          <span className="sf-label">Try again</span>
        </button>
      </p>
    )
  }
  if (copy === null) return <p className="sf-message" role="status">Opening the drawing…</p>
  return (
    <div className="sf-studio">
      <iframe ref={frameRef} className="sf-studio-frame" title={`PDF Studio: ${name}`}
        src={frameSrc(bundleUrl, window.location.origin, refFor({ jobId, copy }))} sandbox={SANDBOX} />
      <Credit bundleUrl={bundleUrl} />
    </div>
  )
}
