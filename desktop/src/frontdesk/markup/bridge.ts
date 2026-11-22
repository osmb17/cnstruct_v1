// The page's side of Open PDF Studio's workspace bridge (postMessage; the
// app's side is js/core/host-brug.js in OPS 2026.48.2). The Markup view
// frames the app and answers what it asks: open, save, versions, list,
// "opened" and notices. Pure logic: the frame's window, the marked-copy API
// and the page's callbacks all come from outside.
//
//   app -> page  { werkplek: 1, id, soort, ...fields }
//   page -> app  { werkplek: 1, antwoord: id, ok: true, waarde }
//                { werkplek: 1, antwoord: id, ok: false, fout, code? }
//   page -> app  { ...fields, werkplek: 1, id, soort }   (ask, e.g. app.run)
//
// Only messages from the frame's window, from the bundle origin, with
// werkplek 1 count; every message goes to the bundle origin, never '*'.
// File refs are opaque ("fd:<order>:<index>:<copy>") and only refs this
// bridge handed out are answered. Numbering: bridge version 1 is the
// contractor's original; bridge version k+1 is the copy's stored version k.
//
// Per ref the bridge tracks what the next save builds on: the stored version
// it last opened for editing or saved. Opening an older version (`versie`)
// is read-only and blocks the ref's saves until the current version is
// opened again (code versie_alleen_lezen). When the server keeps a save as a
// conflict copy, the reply names the new copy's ref and this ref's later
// saves go to that copy: the app keeps saving under the ref it opened (its
// writeBinaryFile ignores the reply) and tells the user "Later saves go to
// that copy". Saves are never reserved (vergrendeld: false).
import type { MarkedCopies, MarkedSave } from '../frontdeskApi'

/** One copy of one attachment; copy 1 is the main copy. */
export interface DocTarget { orderId: string; index: number; copy: number }

export interface BridgeApi {
  summary(t: DocTarget): Promise<MarkedCopies>
  /** The bytes of a stored version, or of the original for `null`. The
   *  bridge transfers the buffer to the frame, so it must not be shared. */
  bytes(t: DocTarget, storageVersion: number | null): Promise<ArrayBuffer>
  /** Store `bytes` on top of `baseVersion` (0 = the original: the copy's first save). */
  save(t: DocTarget, baseVersion: number, bytes: ArrayBuffer): Promise<MarkedSave>
}

/** Called after the app has its reply. */
export interface BridgeEvents {
  opened(ref: string): void
  /** `tone` is the app's word: 'info', 'succes', 'waarschuwing' or 'fout' (anything else arrives as 'fout'). */
  notice(text: string, tone: string): void
  saved(result: MarkedSave & { ref: string }): void
}

const WERKPLEK = 1
/** The app gives up on a request after 120 s; asks wait as long by default. */
const ASK_TIMEOUT_MS = 120_000
const TONES = ['info', 'succes', 'waarschuwing', 'fout']

export function toBridgeVersion(storageVersion: number | null): number {
  if (storageVersion === null) return 1
  if (!Number.isInteger(storageVersion) || storageVersion < 0) throw new RangeError(`Not a stored version: ${storageVersion}`)
  return storageVersion + 1
}

export function fromBridgeVersion(v: number): number | null {
  if (!Number.isInteger(v) || v < 1) throw new RangeError(`Not a bridge version: ${v}`)
  return v === 1 ? null : v - 1
}

export function refFor(t: DocTarget): string {
  return `fd:${t.orderId}:${t.index}:${t.copy}`
}

/** A refusal for the app, with the protocol's `code` when there is one. */
class Refusal extends Error {
  readonly code: string | undefined
  constructor(message: string, code?: string) {
    super(message)
    this.name = 'Refusal'
    this.code = code
  }
}

interface RefState {
  /** The copy this ref names. */
  target: DocTarget
  /** Where its saves go: the named copy, or the conflict copy a save moved them to. */
  saveCopy: number
  /** The stored version the next save builds on (0 = the original); null until opened for editing. */
  base: number | null
  /** An older version was opened read-only after the current one. */
  readOnly: boolean
}

interface Known { ref: string; s: RefState }
interface Answer { waarde: unknown; transfer?: Transferable[]; after?: () => void }
interface Pending { resolve(value: unknown): void; reject(err: Error): void; timer: ReturnType<typeof setTimeout> }
type Msg = Record<string, unknown>

const isMsg = (v: unknown): v is Msg => typeof v === 'object' && v !== null
const isArrayBuffer = (v: unknown): v is ArrayBuffer => Object.prototype.toString.call(v) === '[object ArrayBuffer]'
const unknownFile = () => new Refusal('This page did not hand out that file.')
const invalidVersion = () => new Refusal('That version of the file does not exist.', 'versie_ongeldig')

/** Exactly an http(s) origin: no path, credentials, '*' or 'null'. */
function isOrigin(o: string): boolean {
  try {
    const u = new URL(o)
    return (u.protocol === 'https:' || u.protocol === 'http:') && u.origin === o
  } catch {
    return false
  }
}

function refusal(id: number, err: unknown): Msg {
  const fout = err instanceof Error && err.message ? err.message : 'The request could not be handled.'
  const code = err instanceof Refusal ? err.code : undefined
  return { werkplek: WERKPLEK, antwoord: id, ok: false, fout, ...(code ? { code } : {}) }
}

/** The main copy's name before its first save: the server labels copy 1 the same way. */
const mainName = (summary: MarkedCopies, index: number) => summary.original.filename || `attachment ${index}`

const withBytes = (waarde: Msg, bytes: ArrayBuffer): Answer => ({ waarde: { ...waarde, bytes }, transfer: [bytes] })

export class MarkupBridge {
  readonly firstRef: string
  private readonly frame: () => Window | null
  private readonly origin: string
  private readonly api: BridgeApi
  private readonly events: BridgeEvents
  private readonly first: DocTarget
  private readonly refs = new Map<string, RefState>()
  private readonly asks = new Map<number, Pending>()
  private nextAsk = 1

  constructor(opts: { frame: () => Window | null; bundleOrigin: string; api: BridgeApi; events: BridgeEvents; first: DocTarget }) {
    if (!isOrigin(opts.bundleOrigin)) throw new Error(`Not a bundle origin: ${JSON.stringify(opts.bundleOrigin)}`)
    this.frame = opts.frame
    this.origin = opts.bundleOrigin
    this.api = opts.api
    this.events = opts.events
    this.first = { ...opts.first }
    this.firstRef = this.mint(this.first)
  }

  /** Answer one message from the window. Anything not from the frame, not
   *  from the bundle origin or without werkplek 1 is ignored. Resolves once the
   *  reply is posted; rejects only if a page event handler throws, and the app
   *  has its reply by then. */
  async handleMessage(e: MessageEvent): Promise<void> {
    const win = this.frame()
    if (!win || e.source !== win || e.origin !== this.origin) return
    const d: unknown = e.data
    if (!isMsg(d) || d.werkplek !== WERKPLEK) return
    if (typeof d.antwoord === 'number') {
      this.settle(d.antwoord, d)
      return
    }
    if (typeof d.id !== 'number' || typeof d.soort !== 'string') return
    const id = d.id
    let answer: Answer
    try {
      answer = await this.answer(d.soort, d)
    } catch (err) {
      this.post(win, refusal(id, err))
      return
    }
    try {
      this.post(win, { werkplek: WERKPLEK, antwoord: id, ok: true, waarde: answer.waarde }, answer.transfer)
    } catch (err) {
      // A reply the browser cannot send (e.g. bytes it cannot transfer): say so instead.
      this.post(win, refusal(id, err))
      return
    }
    answer.after?.()
  }

  /** Ask the app something (e.g. 'app.run' with { naam, argumenten }); resolves with its `waarde`. */
  ask(soort: string, fields: Record<string, unknown> = {}, timeoutMs = ASK_TIMEOUT_MS): Promise<unknown> {
    const win = this.frame()
    if (!win) return Promise.reject(new Error('The Markup frame is not open.'))
    const id = this.nextAsk++
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (this.asks.delete(id)) reject(new Error(`The app did not answer "${soort}" in time.`))
      }, timeoutMs)
      this.asks.set(id, { resolve, reject, timer })
      try {
        this.post(win, { ...fields, werkplek: WERKPLEK, id, soort })
      } catch (err) {
        clearTimeout(timer)
        this.asks.delete(id)
        reject(err)
      }
    })
  }

  private post(win: Window, msg: Msg, transfer: Transferable[] = []): void {
    win.postMessage(msg, this.origin, transfer)
  }

  private settle(id: number, d: Msg): void {
    const pending = this.asks.get(id)
    if (!pending) return
    this.asks.delete(id)
    clearTimeout(pending.timer)
    if (d.ok === true) pending.resolve(d.waarde)
    else {
      pending.reject(new Refusal(typeof d.fout === 'string' && d.fout ? d.fout : 'The app refused the request.',
        typeof d.code === 'string' && d.code ? d.code : undefined))
    }
  }

  private async answer(soort: string, d: Msg): Promise<Answer> {
    switch (soort) {
      // No optional kinds: without "opslaan_als", Save As stays a local download.
      case 'hallo': return { waarde: true }
      case 'open': {
        const k = this.known(d.bestand)
        if (d.versie === undefined || d.versie === null) return this.openCurrent(k)
        const versie = d.versie
        if (typeof versie !== 'number' || !Number.isInteger(versie) || versie < 1) throw invalidVersion()
        return this.openVersion(k, versie)
      }
      case 'opslaan': return this.save(this.known(d.bestand), d.bytes)
      case 'versies': return { waarde: await this.versions(this.known(d.bestand)) }
      case 'lijst': return { waarde: await this.list() }
      case 'geopend': {
        const { ref } = this.known(d.bestand)
        return { waarde: true, after: () => this.events.opened(ref) }
      }
      case 'melding': {
        const text = String(d.tekst ?? '')
        const tone = typeof d.toon === 'string' && TONES.includes(d.toon) ? d.toon : 'fout'
        return { waarde: true, after: () => this.events.notice(text, tone) }
      }
      default: throw new Refusal(`Unknown request: ${soort}`, 'onbekende_soort')
    }
  }

  private known(bestand: unknown): Known {
    if (typeof bestand === 'string') {
      const s = this.refs.get(bestand)
      if (s) return { ref: bestand, s }
    }
    throw unknownFile()
  }

  /** Hand out a ref; a new one starts with `base` (null = not opened for editing yet). */
  private mint(target: DocTarget, base: number | null = null): string {
    const ref = refFor(target)
    if (!this.refs.has(ref)) this.refs.set(ref, { target: { ...target }, saveCopy: target.copy, base, readOnly: false })
    return ref
  }

  private async copyOf(target: DocTarget) {
    const summary = await this.api.summary(target)
    const copy = summary.copies.find((c) => c.copy === target.copy)
    return {
      copy,
      naam: copy?.label ?? mainName(summary, target.index),
      stored: copy ? copy.versions.map((v) => v.version) : [],
    }
  }

  /** The copy's latest version, or the original before its first save; editable. */
  private async openCurrent({ ref, s }: Known): Promise<Answer> {
    const { naam, stored } = await this.copyOf(s.target)
    const latest = stored.length ? Math.max(...stored) : null
    const bytes = await this.api.bytes(s.target, latest)
    s.saveCopy = s.target.copy
    s.base = latest ?? 0
    s.readOnly = false
    return withBytes({ bestand: ref, naam, versie: toBridgeVersion(latest), alleen_lezen: false }, bytes)
  }

  /** One version from the version list, read-only. */
  private async openVersion({ ref, s }: Known, versie: number): Promise<Answer> {
    const { naam, stored } = await this.copyOf(s.target)
    const v = fromBridgeVersion(versie)
    if (v !== null && !stored.includes(v)) throw invalidVersion()
    const bytes = await this.api.bytes(s.target, v)
    s.readOnly = true
    return withBytes({ bestand: ref, naam, versie, alleen_lezen: true }, bytes)
  }

  private async save({ s }: Known, bytes: unknown): Promise<Answer> {
    if (s.readOnly) {
      throw new Refusal('An older version of this file is open read-only. Open the current version to save.',
        'versie_alleen_lezen')
    }
    if (s.base === null) throw new Refusal('Open this file before saving it.')
    if (!isArrayBuffer(bytes)) throw new Refusal('No file was received.')
    const result = await this.api.save({ ...s.target, copy: s.saveCopy }, s.base, bytes)
    s.saveCopy = result.copy
    s.base = result.version
    // A conflict copy gets its own ref, whose saves build on the version just stored.
    const ref = this.mint({ ...s.target, copy: result.copy }, result.version)
    return {
      waarde: { bestand: ref, naam: result.label, versie: toBridgeVersion(result.version), conflict: result.conflict,
        melding: null, vergrendeld: false },
      after: () => this.events.saved({ ...result, ref }),
    }
  }

  /** The original as version 1, then the copy's saves. */
  private async versions({ s }: Known) {
    const { copy } = await this.copyOf(s.target)
    return [
      { version: 1, modified: null, author: 'Original' },
      ...(copy?.versions ?? []).map((v) => ({ version: toBridgeVersion(v.version), modified: v.saved_at, author: v.saved_by_label })),
    ]
  }

  /** This attachment's copies (the main copy is the original until its first save). */
  private async list() {
    const summary = await this.api.summary(this.first)
    if (!summary.copies.length) {
      return [{ id: this.mint({ ...this.first, copy: 1 }), name: mainName(summary, this.first.index), modified: null }]
    }
    return summary.copies.map((c) => ({
      id: this.mint({ ...this.first, copy: c.copy }),
      name: c.label,
      modified: c.versions.at(-1)?.saved_at ?? c.created_at,
    }))
  }
}
