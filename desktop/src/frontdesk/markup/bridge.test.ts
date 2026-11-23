import { describe, expect, it, vi } from 'vitest'
import type { MarkedCopies, MarkedCopy, MarkedSave } from '../frontdeskApi'
import { MarkupBridge, fromBridgeVersion, refFor, toBridgeVersion } from './bridge'
import type { DocTarget } from './bridge'

const ORIGIN = 'https://bundle.test'
const T = (copy = 1): DocTarget => ({ orderId: 'o', index: 0, copy })
const REF = 'fd:o:0:1'
const pdf = (s: string): ArrayBuffer => new TextEncoder().encode(`%PDF-1.7 ${s}`).buffer
const text = (b: unknown) => new TextDecoder().decode(b as ArrayBuffer)
const bytesOf = (waarde: unknown) => (waarde as { bytes: ArrayBuffer }).bytes
const event = (source: unknown, data: unknown, origin = ORIGIN) =>
  ({ source, origin, data }) as unknown as MessageEvent

/** A stored copy with one save per [saved_by_label, saved_at] (or `n` plain saves). */
function copyWith(copy: number, label: string, saves: number | [string, string][]): MarkedCopy {
  const list: [string, string][] = typeof saves === 'number'
    ? Array.from({ length: saves }, (_, i) => ['Estimator', `2030-01-0${i + 1}T09:00:00-08:00`])
    : saves
  return {
    copy, label, forked_from_copy: null, forked_from_version: null,
    created_at: list[0]?.[1] ?? '2030-01-01T09:00:00-08:00',
    versions: list.map(([by, at], i) => ({
      version: i + 1, base_version: i, sha256: 'b'.repeat(64), size_bytes: 9,
      saved_by: 'user_e', saved_by_label: by, saved_at: at,
    })),
  }
}

/** In-memory stand-in for the marked-copy routes, decided like the server (marked_copies.py save()):
 *  a copy's first save has base 0; a base behind the latest (0 included) makes a conflict copy;
 *  a base below 0 or above the latest is refused. */
function fakeServer(copies: MarkedCopy[] = []) {
  const api = {
    summary: vi.fn(async (_t: DocTarget): Promise<MarkedCopies> => ({
      original: { filename: 'sheet.pdf', size_bytes: 9, sha256: 'a'.repeat(64) },
      copies: structuredClone(copies),
    })),
    bytes: vi.fn(async (t: DocTarget, v: number | null): Promise<ArrayBuffer> =>
      pdf(v === null ? 'original' : `copy ${t.copy} v${v}`)),
    save: vi.fn(async (t: DocTarget, base: number, bytes: ArrayBuffer): Promise<MarkedSave> => {
      let copy = copies.find((c) => c.copy === t.copy)
      const latest = copy ? copy.versions.length : 0
      if (!copy && (t.copy !== 1 || base !== 0)) throw new Error('No such marked copy.')
      if (copy && (base < 0 || base > latest)) throw new Error('Unknown base version.')
      const conflict = !!copy && base < latest
      if (!copy || conflict) {
        copy = { copy: copies.length + 1, label: copy ? `${copy.label} (conflict 2030-01-05)` : 'sheet.pdf',
          forked_from_copy: copy ? copy.copy : null, forked_from_version: copy ? base : null,
          created_at: '2030-01-05T09:00:00-08:00', versions: [] }
        copies.push(copy)
      }
      const version = copy.versions.length + 1
      copy.versions.push({ version, base_version: conflict ? 0 : base, sha256: 'c'.repeat(64),
        size_bytes: bytes.byteLength, saved_by: 'user_e', saved_by_label: 'Estimator',
        saved_at: '2030-01-05T09:00:00-08:00' })
      return { copy: copy.copy, version, conflict, label: copy.label }
    }),
  }
  return { api, copies }
}

interface Post { msg: Record<string, unknown>; target: string; transfer: Transferable[] | undefined }

/** The frame's window: records postMessage(msg, target, transfer). */
function fakeWindow() {
  const posts: Post[] = []
  const win = {
    postMessage(msg: Record<string, unknown>, target: string, transfer?: Transferable[]) {
      posts.push({ msg, target, transfer })
    },
  }
  return { win: win as unknown as Window, posts }
}

const quietEvents = () => ({ opened: vi.fn(), notice: vi.fn(), saved: vi.fn() })

function setup(server = fakeServer()) {
  const frame = fakeWindow()
  const events = quietEvents()
  const bridge = new MarkupBridge({ frame: () => frame.win, bundleOrigin: ORIGIN, api: server.api, events, first: T(1) })
  let next = 100
  /** Ask the bridge something the way the app does; returns its one reply. */
  async function send(soort: string, fields: Record<string, unknown> = {}) {
    const id = ++next
    await bridge.handleMessage(event(frame.win, { ...fields, werkplek: 1, id, soort }))
    const replies = frame.posts.filter((p) => p.msg.antwoord === id)
    expect(replies).toHaveLength(1)
    expect(replies[0].target).toBe(ORIGIN)
    return { id, ...replies[0] }
  }
  return { server, frame, events, bridge, send }
}

describe('bridge numbering and refs', () => {
  it('numbers the original 1 and stored version k as k+1', () => {
    expect(toBridgeVersion(null)).toBe(1)
    expect(toBridgeVersion(1)).toBe(2)
    expect(toBridgeVersion(7)).toBe(8)
    expect(fromBridgeVersion(1)).toBeNull()
    expect(fromBridgeVersion(2)).toBe(1)
    expect(fromBridgeVersion(8)).toBe(7)
    expect(() => fromBridgeVersion(0)).toThrow(RangeError)
    expect(() => fromBridgeVersion(1.5)).toThrow(RangeError)
    expect(() => toBridgeVersion(-1)).toThrow(RangeError)
    expect(refFor({ orderId: 'o', index: 0, copy: 1 })).toBe('fd:o:0:1')
    expect(refFor({ orderId: 'o', index: 3, copy: 2 })).toBe('fd:o:3:2')
  })
})

describe('MarkupBridge', () => {
  it('ignores other windows, other origins and messages without werkplek 1', async () => {
    const { bridge, frame, server, events } = setup()
    const other = fakeWindow()
    const open = { werkplek: 1, id: 1, soort: 'open', bestand: REF }
    await bridge.handleMessage(event(other.win, open))
    await bridge.handleMessage(event(null, open))
    await bridge.handleMessage(event(frame.win, open, 'https://evil.test'))
    await bridge.handleMessage(event(frame.win, open, 'https://bundle.test.evil.test'))
    await bridge.handleMessage(event(frame.win, open, 'null'))
    for (const data of [{ ...open, werkplek: 2 }, { ...open, werkplek: '1' }, { id: 1, soort: 'open', bestand: REF },
      { werkplek: 1, soort: 'hallo' }, { werkplek: 1, id: '1', soort: 'hallo' }, { werkplek: 1, id: 1 },
      { werkplek: 1, antwoord: 1, ok: true, waarde: 'not asked' }, null, 'hallo', 42]) {
      await bridge.handleMessage(event(frame.win, data))
    }
    expect(frame.posts).toEqual([])
    expect(other.posts).toEqual([])
    expect(server.api.summary).not.toHaveBeenCalled()
    expect(server.api.bytes).not.toHaveBeenCalled()
    expect(events.opened).not.toHaveBeenCalled()

    // No frame: a message without a source must not pass as the frame's.
    const closed = new MarkupBridge({ frame: () => null, bundleOrigin: ORIGIN, api: server.api,
      events: quietEvents(), first: T(1) })
    await expect(closed.handleMessage(event(null, open))).resolves.toBeUndefined()
    expect(server.api.summary).not.toHaveBeenCalled()
  })

  it('refuses a bundle origin that is not an exact origin', () => {
    const { api } = fakeServer()
    for (const bad of ['*', '', 'null', 'https://h/ops/', 'https://h/', 'ftp://h', 'https://user@h']) {
      expect(() => new MarkupBridge({ frame: () => null, bundleOrigin: bad, api, events: quietEvents(), first: T(1) }))
        .toThrow(/origin/)
    }
  })

  it('hallo answers true', async () => {
    const { send } = setup()
    const r = await send('hallo', { soorten: ['app.tools', 'app.definities', 'app.run'] })
    expect(r.msg).toEqual({ werkplek: 1, antwoord: r.id, ok: true, waarde: true })
  })

  it('open without versie returns the latest stored version as bridge version k+1, or the original as 1, editable', async () => {
    const fresh = setup()
    expect(fresh.bridge.firstRef).toBe(REF)
    const r1 = await fresh.send('open', { bestand: REF })
    expect(fresh.server.api.bytes).toHaveBeenCalledWith(T(1), null)
    expect(r1.msg).toMatchObject({ ok: true,
      waarde: { bestand: REF, naam: 'sheet.pdf', versie: 1, alleen_lezen: false } })
    expect(text(bytesOf(r1.msg.waarde))).toBe('%PDF-1.7 original')

    const saved = setup(fakeServer([copyWith(1, 'sheet.pdf', 2)]))
    const r2 = await saved.send('open', { bestand: REF })
    expect(saved.server.api.bytes).toHaveBeenCalledWith(T(1), 2)
    expect(r2.msg).toMatchObject({ ok: true,
      waarde: { bestand: REF, naam: 'sheet.pdf', versie: 3, alleen_lezen: false } })
    expect(text(bytesOf(r2.msg.waarde))).toBe('%PDF-1.7 copy 1 v2')
  })

  it('open with versie returns that version read-only', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 2)]))
    const r = await s.send('open', { bestand: REF, versie: 2 })
    expect(s.server.api.bytes).toHaveBeenLastCalledWith(T(1), 1)
    expect(r.msg).toMatchObject({ ok: true,
      waarde: { bestand: REF, naam: 'sheet.pdf', versie: 2, alleen_lezen: true } })
    expect(text(bytesOf(r.msg.waarde))).toBe('%PDF-1.7 copy 1 v1')

    const original = await s.send('open', { bestand: REF, versie: 1 })
    expect(s.server.api.bytes).toHaveBeenLastCalledWith(T(1), null)
    expect(original.msg).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 1, alleen_lezen: true } })
  })

  it('open with a version number that does not exist is refused with versie_ongeldig', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 2)]))
    for (const versie of [0, -1, 1.5, 4, 'two']) {
      const r = await s.send('open', { bestand: REF, versie })
      expect(r.msg).toMatchObject({ ok: false, code: 'versie_ongeldig' })
    }
    expect(s.server.api.bytes).not.toHaveBeenCalled()
  })

  it('read-only open refuses saves', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 2)]))
    await s.send('open', { bestand: REF })
    await s.send('open', { bestand: REF, versie: 2 })
    const refused = await s.send('opslaan', { bestand: REF, bytes: pdf('markup') })
    expect(refused.msg).toMatchObject({ ok: false, code: 'versie_alleen_lezen' })
    expect(s.server.api.save).not.toHaveBeenCalled()

    await s.send('open', { bestand: REF })
    const saved = await s.send('opslaan', { bestand: REF, bytes: pdf('markup') })
    expect(s.server.api.save).toHaveBeenCalledWith(T(1), 2, expect.any(ArrayBuffer))
    expect(saved.msg).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 4 } })
  })

  it('a save is refused before the file is opened, or without bytes', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 1)]))
    const early = await s.send('opslaan', { bestand: REF, bytes: pdf('markup') })
    expect(early.msg).toEqual({ werkplek: 1, antwoord: early.id, ok: false, fout: 'Open this file before saving it.' })
    await s.send('open', { bestand: REF })
    for (const bytes of [undefined, 'markup', new Uint8Array(pdf('markup'))]) {
      const r = await s.send('opslaan', { bestand: REF, bytes })
      expect(r.msg).toMatchObject({ ok: false, fout: 'No file was received.' })
    }
    expect(s.server.api.save).not.toHaveBeenCalled()
  })

  it('save posts the tracked base and replies vergrendeld false', async () => {
    const s = setup()
    await s.send('open', { bestand: REF })
    const first = pdf('first markup')
    const r1 = await s.send('opslaan', { bestand: REF, bytes: first })
    expect(s.server.api.save).toHaveBeenCalledTimes(1)
    expect(s.server.api.save).toHaveBeenLastCalledWith(T(1), 0, first)
    expect(s.server.api.save.mock.calls[0][2]).toBe(first)
    expect(r1.msg).toEqual({ werkplek: 1, antwoord: r1.id, ok: true, waarde: {
      bestand: REF, naam: 'sheet.pdf', versie: 2, conflict: false, melding: null, vergrendeld: false } })
    expect(s.events.saved).toHaveBeenLastCalledWith({ copy: 1, version: 1, conflict: false, label: 'sheet.pdf', ref: REF })

    const r2 = await s.send('opslaan', { bestand: REF, bytes: pdf('second markup') })
    expect(s.server.api.save).toHaveBeenLastCalledWith(T(1), 1, expect.any(ArrayBuffer))
    expect(r2.msg).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 3, conflict: false, vergrendeld: false } })
    expect(s.events.saved).toHaveBeenLastCalledWith({ copy: 1, version: 2, conflict: false, label: 'sheet.pdf', ref: REF })
  })

  it('conflict save mints a new ref', async () => {
    // Two tabs open the same stored version; the first save wins, the second becomes a conflict copy.
    const server = fakeServer([copyWith(1, 'sheet.pdf', 1)])
    const a = setup(server)
    const b = setup(server)
    await a.send('open', { bestand: REF })
    await b.send('open', { bestand: REF })
    await a.send('opslaan', { bestand: REF, bytes: pdf('tab a') })

    const r = await b.send('opslaan', { bestand: REF, bytes: pdf('tab b') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(1), 1, expect.any(ArrayBuffer))
    const conflictRef = refFor(T(2))
    expect(conflictRef).toBe('fd:o:0:2')
    expect(r.msg).toEqual({ werkplek: 1, antwoord: r.id, ok: true, waarde: {
      bestand: conflictRef, naam: 'sheet.pdf (conflict 2030-01-05)', versie: 2, conflict: true,
      melding: null, vergrendeld: false } })
    expect(b.events.saved).toHaveBeenLastCalledWith({ copy: 2, version: 1, conflict: true,
      label: 'sheet.pdf (conflict 2030-01-05)', ref: conflictRef })

    // Later saves use the new ref, on top of its version 1.
    const later = await b.send('opslaan', { bestand: conflictRef, bytes: pdf('tab b again') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(2), 1, expect.any(ArrayBuffer))
    expect(later.msg).toMatchObject({ ok: true, waarde: { bestand: conflictRef, versie: 3, conflict: false } })
    // Both saves survive.
    expect(server.copies.map((c) => [c.copy, c.versions.length])).toEqual([[1, 2], [2, 2]])
  })

  it('after a conflict, saves under the ref the app opened go to the conflict copy', async () => {
    // The app keeps saving under the ref it opened (it ignores the reply's bestand),
    // and it has told the user "Later saves go to that copy".
    const server = fakeServer([copyWith(1, 'sheet.pdf', 1)])
    const a = setup(server)
    const b = setup(server)
    await a.send('open', { bestand: REF })
    await b.send('open', { bestand: REF })
    await a.send('opslaan', { bestand: REF, bytes: pdf('tab a') })
    await b.send('opslaan', { bestand: REF, bytes: pdf('tab b') })

    const later = await b.send('opslaan', { bestand: REF, bytes: pdf('tab b again') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(2), 1, expect.any(ArrayBuffer))
    expect(later.msg).toMatchObject({ ok: true, waarde: { bestand: 'fd:o:0:2', versie: 3, conflict: false } })
    expect(b.events.saved).toHaveBeenLastCalledWith({ copy: 2, version: 2, conflict: false,
      label: 'sheet.pdf (conflict 2030-01-05)', ref: 'fd:o:0:2' })

    // The other tab still saves to the main copy.
    const main = await a.send('opslaan', { bestand: REF, bytes: pdf('tab a again') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(1), 2, expect.any(ArrayBuffer))
    expect(main.msg).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 4, conflict: false } })

    // Opening "sheet.pdf" again only switches the app to that tab: it still saves to copy 2.
    await b.send('open', { bestand: REF })
    const still = await b.send('opslaan', { bestand: REF, bytes: pdf('tab b once more') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(2), 2, expect.any(ArrayBuffer))
    expect(still.msg).toMatchObject({ ok: true, waarde: { bestand: 'fd:o:0:2', versie: 4, conflict: false } })
    expect(server.copies.map((c) => [c.copy, c.versions.length])).toEqual([[1, 3], [2, 3]])
  })

  it('a re-open after another session saved still makes the next save a conflict copy', async () => {
    // The app switches back to its open tab without reloading it, so that tab is still built on version 1.
    const server = fakeServer([copyWith(1, 'sheet.pdf', 1)])
    const dane = setup(server)
    const owner = setup(server)
    await dane.send('open', { bestand: REF })
    await owner.send('open', { bestand: REF })
    await owner.send('opslaan', { bestand: REF, bytes: pdf('owner markup') })

    const reopened = await dane.send('open', { bestand: REF })
    expect(reopened.msg).toMatchObject({ ok: true,
      waarde: { bestand: REF, naam: 'sheet.pdf', versie: 3, alleen_lezen: false } })
    const r = await dane.send('opslaan', { bestand: REF, bytes: pdf('dane markup') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(1), 1, expect.any(ArrayBuffer))
    expect(r.msg).toMatchObject({ ok: true, waarde: { bestand: 'fd:o:0:2', conflict: true } })
    expect(server.copies.map((c) => [c.copy, c.versions.length])).toEqual([[1, 2], [2, 1]])
  })

  it('opening the current version again after a read-only refusal keeps the tracked base', async () => {
    const server = fakeServer([copyWith(1, 'sheet.pdf', 1)])
    const dane = setup(server)
    const owner = setup(server)
    await dane.send('open', { bestand: REF })
    await owner.send('open', { bestand: REF })
    await owner.send('opslaan', { bestand: REF, bytes: pdf('owner markup') })

    await dane.send('open', { bestand: REF, versie: 1 })
    const refused = await dane.send('opslaan', { bestand: REF, bytes: pdf('dane markup') })
    expect(refused.msg).toMatchObject({ ok: false, code: 'versie_alleen_lezen' })
    // The app's advice: "Open the current version again to save".
    await dane.send('open', { bestand: REF })
    const r = await dane.send('opslaan', { bestand: REF, bytes: pdf('dane markup') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(1), 1, expect.any(ArrayBuffer))
    expect(r.msg).toMatchObject({ ok: true, waarde: { bestand: 'fd:o:0:2', conflict: true } })
  })

  it('after a conflict, a re-open keeps the ref on the conflict copy', async () => {
    const server = fakeServer([copyWith(1, 'sheet.pdf', 1)])
    const dane = setup(server)
    const owner = setup(server)
    await dane.send('open', { bestand: REF })
    await owner.send('open', { bestand: REF })
    await owner.send('opslaan', { bestand: REF, bytes: pdf('owner markup') })
    await dane.send('opslaan', { bestand: REF, bytes: pdf('dane markup') })

    // Open serves the conflict copy's current version, under the tab's own name.
    const reopened = await dane.send('open', { bestand: REF })
    expect(server.api.bytes).toHaveBeenLastCalledWith(T(2), 1)
    expect(reopened.msg).toMatchObject({ ok: true,
      waarde: { bestand: REF, naam: 'sheet.pdf', versie: 2, alleen_lezen: false } })
    expect(text(bytesOf(reopened.msg.waarde))).toBe('%PDF-1.7 copy 2 v1')
    // Its version list is the conflict copy's, and an older version comes from there too.
    const versies = await dane.send('versies', { bestand: REF })
    expect(versies.msg.waarde).toEqual([
      { version: 1, modified: null, author: 'Original' },
      { version: 2, modified: '2030-01-05T09:00:00-08:00', author: 'Estimator' },
    ])
    const older = await dane.send('open', { bestand: REF, versie: 2 })
    expect(server.api.bytes).toHaveBeenLastCalledWith(T(2), 1)
    expect(older.msg).toMatchObject({ ok: true, waarde: { bestand: REF, versie: 2, alleen_lezen: true } })
    // Saves go to the conflict copy, on its tracked base.
    await dane.send('open', { bestand: REF })
    const r = await dane.send('opslaan', { bestand: REF, bytes: pdf('dane more') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(2), 1, expect.any(ArrayBuffer))
    expect(r.msg).toMatchObject({ ok: true, waarde: { bestand: 'fd:o:0:2', versie: 3, conflict: false } })
    expect(server.copies.map((c) => [c.copy, c.versions.length])).toEqual([[1, 2], [2, 2]])
  })

  it('a conflict copy opened from the list for the first time builds on its latest version', async () => {
    // The app has no tab for the conflict copy's own ref yet, so this open does load it.
    const server = fakeServer([copyWith(1, 'sheet.pdf', 1)])
    const a = setup(server)
    const b = setup(server)
    await a.send('open', { bestand: REF })
    await b.send('open', { bestand: REF })
    await a.send('opslaan', { bestand: REF, bytes: pdf('tab a') })
    await b.send('opslaan', { bestand: REF, bytes: pdf('tab b') })
    await b.send('opslaan', { bestand: REF, bytes: pdf('tab b again') })

    await b.send('lijst')
    const opened = await b.send('open', { bestand: 'fd:o:0:2' })
    expect(server.api.bytes).toHaveBeenLastCalledWith(T(2), 2)
    expect(opened.msg).toMatchObject({ ok: true,
      waarde: { bestand: 'fd:o:0:2', naam: 'sheet.pdf (conflict 2030-01-05)', versie: 3, alleen_lezen: false } })
    await b.send('opslaan', { bestand: 'fd:o:0:2', bytes: pdf('second tab') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(2), 2, expect.any(ArrayBuffer))
    expect(server.copies.map((c) => [c.copy, c.versions.length])).toEqual([[1, 2], [2, 3]])
  })

  it('two tabs on the original before the first save: the second save becomes copy 2', async () => {
    const server = fakeServer()
    const a = setup(server)
    const b = setup(server)
    await a.send('open', { bestand: REF })
    await b.send('open', { bestand: REF })
    await a.send('opslaan', { bestand: REF, bytes: pdf('tab a') })

    const r = await b.send('opslaan', { bestand: REF, bytes: pdf('tab b') })
    expect(server.api.save).toHaveBeenLastCalledWith(T(1), 0, expect.any(ArrayBuffer))
    expect(r.msg).toMatchObject({ ok: true, waarde: { bestand: 'fd:o:0:2',
      naam: 'sheet.pdf (conflict 2030-01-05)', versie: 2, conflict: true } })
    expect(server.copies.map((c) => [c.copy, c.versions.length])).toEqual([[1, 1], [2, 1]])
  })

  it('save failure replies ok:false with the API text', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 1)]))
    await s.send('open', { bestand: REF })
    s.server.api.save.mockRejectedValueOnce(new Error('Storage is nearly full; nothing was saved'))
    const r = await s.send('opslaan', { bestand: REF, bytes: pdf('markup') })
    expect(r.msg).toEqual({ werkplek: 1, antwoord: r.id, ok: false, fout: 'Storage is nearly full; nothing was saved' })
    expect(s.events.saved).not.toHaveBeenCalled()

    // Nothing moved: the retry builds on the same version.
    const retry = await s.send('opslaan', { bestand: REF, bytes: pdf('markup') })
    expect(s.server.api.save).toHaveBeenLastCalledWith(T(1), 1, expect.any(ArrayBuffer))
    expect(retry.msg).toMatchObject({ ok: true, waarde: { versie: 3 } })
  })

  it("versies lists the original first, then the copy's saves with saved_by_label", async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', [
      ['Estimator A', '2030-01-01T09:00:00-08:00'], ['Estimator B', '2030-01-02T09:00:00-08:00']])]))
    const r = await s.send('versies', { bestand: REF })
    expect(r.msg).toEqual({ werkplek: 1, antwoord: r.id, ok: true, waarde: [
      { version: 1, modified: null, author: 'Original' },
      { version: 2, modified: '2030-01-01T09:00:00-08:00', author: 'Estimator A' },
      { version: 3, modified: '2030-01-02T09:00:00-08:00', author: 'Estimator B' },
    ] })

    const fresh = setup()
    const only = await fresh.send('versies', { bestand: REF })
    expect(only.msg.waarde).toEqual([{ version: 1, modified: null, author: 'Original' }])
  })

  it("lijst lists this attachment's copies", async () => {
    const fresh = setup()
    const before = await fresh.send('lijst')
    expect(before.msg).toEqual({ werkplek: 1, antwoord: before.id, ok: true,
      waarde: [{ id: REF, name: 'sheet.pdf', modified: null }] })

    const s = setup(fakeServer([
      copyWith(1, 'sheet.pdf', [['Estimator A', '2030-01-01T09:00:00-08:00'], ['Estimator B', '2030-01-03T09:00:00-08:00']]),
      copyWith(2, 'sheet.pdf (conflict 2030-01-03)', [['Estimator A', '2030-01-03T10:00:00-08:00']]),
    ]))
    const unlisted = await s.send('open', { bestand: 'fd:o:0:2' })
    expect(unlisted.msg).toMatchObject({ ok: false })
    const r = await s.send('lijst')
    expect(r.msg.waarde).toEqual([
      { id: REF, name: 'sheet.pdf', modified: '2030-01-03T09:00:00-08:00' },
      { id: 'fd:o:0:2', name: 'sheet.pdf (conflict 2030-01-03)', modified: '2030-01-03T10:00:00-08:00' },
    ])
    // A listed copy opens from the app's own file list.
    const opened = await s.send('open', { bestand: 'fd:o:0:2' })
    expect(s.server.api.bytes).toHaveBeenLastCalledWith(T(2), 1)
    expect(opened.msg).toMatchObject({ ok: true,
      waarde: { bestand: 'fd:o:0:2', naam: 'sheet.pdf (conflict 2030-01-03)', versie: 2, alleen_lezen: false } })
  })

  it('geopend and melding reach the page', async () => {
    const s = setup()
    const g = await s.send('geopend', { bestand: REF })
    expect(g.msg).toEqual({ werkplek: 1, antwoord: g.id, ok: true, waarde: true })
    expect(s.events.opened).toHaveBeenCalledWith(REF)
    const m = await s.send('melding', { tekst: 'Saved', toon: 'succes' })
    expect(m.msg).toEqual({ werkplek: 1, antwoord: m.id, ok: true, waarde: true })
    expect(s.events.notice).toHaveBeenLastCalledWith('Saved', 'succes')
    await s.send('melding', { tekst: 'Could not read the file', toon: 'loud' })
    expect(s.events.notice).toHaveBeenLastCalledWith('Could not read the file', 'fout')
  })

  it('the app gets its reply before the page handles the event', async () => {
    const s = setup()
    s.events.opened.mockImplementation(() => { throw new Error('page handler failed') })
    await expect(s.bridge.handleMessage(event(s.frame.win, { werkplek: 1, id: 7, soort: 'geopend', bestand: REF })))
      .rejects.toThrow('page handler failed')
    expect(s.frame.posts).toEqual([
      { msg: { werkplek: 1, antwoord: 7, ok: true, waarde: true }, target: ORIGIN, transfer: [] }])
  })

  it('unknown refs and unknown kinds are refused', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 1)]))
    const requests: [string, Record<string, unknown>][] = [
      ['open', { bestand: 'fd:o:0:2' }], ['open', { bestand: 'fd:other:0:1' }], ['open', {}],
      ['opslaan', { bestand: 'fd:o:1:1', bytes: pdf('markup') }], ['versies', { bestand: 'sheet.pdf' }],
      ['geopend', { bestand: '../sheet.pdf' }], ['open', { bestand: 1 }],
    ]
    for (const [soort, fields] of requests) {
      const r = await s.send(soort, fields)
      expect(r.msg).toEqual({ werkplek: 1, antwoord: r.id, ok: false, fout: 'This page did not hand out that file.' })
    }
    expect(s.server.api.summary).not.toHaveBeenCalled()
    expect(s.server.api.bytes).not.toHaveBeenCalled()
    expect(s.server.api.save).not.toHaveBeenCalled()
    expect(s.events.opened).not.toHaveBeenCalled()

    for (const soort of ['opslaan_als', 'ai.vraag', 'app.run', 'nope']) {
      const r = await s.send(soort, { bestand: REF })
      expect(r.msg).toEqual({ werkplek: 1, antwoord: r.id, ok: false, fout: `Unknown request: ${soort}`,
        code: 'onbekende_soort' })
    }
  })

  it('bytes travel in the transfer list', async () => {
    const s = setup(fakeServer([copyWith(1, 'sheet.pdf', 1)]))
    const current = await s.send('open', { bestand: REF })
    expect(bytesOf(current.msg.waarde)).toBeInstanceOf(ArrayBuffer)
    expect(current.transfer).toHaveLength(1)
    expect(current.transfer?.[0]).toBe(bytesOf(current.msg.waarde))

    const older = await s.send('open', { bestand: REF, versie: 1 })
    expect(older.transfer).toHaveLength(1)
    expect(older.transfer?.[0]).toBe(bytesOf(older.msg.waarde))

    const hallo = await s.send('hallo')
    expect(hallo.transfer ?? []).toEqual([])
  })

  it("ask resolves with the app's answer", async () => {
    const s = setup()
    const answer = s.bridge.ask('app.run', { naam: 'pdf_set_view_mode', argumenten: { mode: 'continuous' } })
    expect(s.frame.posts).toHaveLength(1)
    const { msg, target } = s.frame.posts[0]
    expect(target).toBe(ORIGIN)
    expect(msg).toEqual({ naam: 'pdf_set_view_mode', argumenten: { mode: 'continuous' }, werkplek: 1,
      id: expect.any(Number), soort: 'app.run' })

    // An answer from another window or origin does not count.
    await s.bridge.handleMessage(event(fakeWindow().win, { werkplek: 1, antwoord: msg.id, ok: true, waarde: 'forged' }))
    await s.bridge.handleMessage(event(s.frame.win, { werkplek: 1, antwoord: msg.id, ok: true, waarde: 'forged' },
      'https://evil.test'))
    await s.bridge.handleMessage(event(s.frame.win, { werkplek: 1, antwoord: msg.id, ok: true, waarde: { mode: 'continuous' } }))
    await expect(answer).resolves.toEqual({ mode: 'continuous' })
    expect(s.frame.posts).toHaveLength(1)
  })

  it('ask rejects when the app refuses, does not answer in time, or there is no frame', async () => {
    vi.useFakeTimers()
    try {
      const s = setup()
      const refused = s.bridge.ask('app.run', { naam: 'nope' })
      await s.bridge.handleMessage(event(s.frame.win, { werkplek: 1, antwoord: s.frame.posts[0].msg.id, ok: false,
        fout: 'Unknown tool', code: 'onbekende_tool' }))
      await expect(refused).rejects.toMatchObject({ message: 'Unknown tool', code: 'onbekende_tool' })

      const slow = s.bridge.ask('app.run', { naam: 'pdf_list_tabs' }, 5_000)
      const timedOut = expect(slow).rejects.toThrow('The app did not answer "app.run" in time.')
      await vi.advanceTimersByTimeAsync(5_000)
      await timedOut

      const closed = new MarkupBridge({ frame: () => null, bundleOrigin: ORIGIN, api: fakeServer().api,
        events: quietEvents(), first: T(1) })
      await expect(closed.ask('app.run', { naam: 'pdf_list_tabs' })).rejects.toThrow('The Markup frame is not open.')
    } finally {
      vi.useRealTimers()
    }
  })
})
