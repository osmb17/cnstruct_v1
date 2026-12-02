// @vitest-environment jsdom
// The editor end to end with the server mocked: job first, then bars; the
// preview follows every edit; nothing unverified can be approved.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type BarlistDoc, RIGHT_ANGLE_TYPES } from './barModel'
import { STANDARDS_BEND_TYPES } from './standardsBendTypes'

const api = vi.hoisted(() => ({
  listJobs: vi.fn(), getJob: vi.fn(), createJob: vi.fn(), saveJob: vi.fn(), addRevision: vi.fn(), getRevision: vi.fn(), deleteJob: vi.fn(),
}))
vi.mock('./freestyleApi', () => api)

import FreestyleBuilder from './FreestyleBuilder'

const job = (doc: BarlistDoc, version: number, status = 'draft') => ({
  id: 'fs_0123456789abcdef', title: doc.job.job_name, customer: doc.job.customer, job_number: doc.job.job_number, status, version,
  doc, created_at: '2026-11-18T00:00:00+00:00', updated_at: '2026-11-18T00:00:00+00:00', updated_by: 'tester', revisions: [],
})
const type = (label: RegExp | string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
const preview = () => within(screen.getByLabelText('Barlist preview'))

async function newJob() {
  render(<FreestyleBuilder onClose={() => {}} userName="tester" />)
  fireEvent.click(await screen.findByRole('button', { name: 'New barlist' }))
  expect(screen.queryByLabelText('Bar entry')).toBeNull()                // bars wait for the job
  type(/^Customer \*/, 'Synthetic Builders'); type(/^Job name/, 'Test Wall'); type(/^Job number/, 'T-1')
  expect(screen.queryByRole('button', { name: '+ Add bar' })).toBeNull()
  type(/^Ship-to/, '1 Example Way')
  fireEvent.click(screen.getByRole('button', { name: '+ Add bar' }))
}

describe('FreestyleBuilder', () => {
  beforeEach(() => {
    localStorage.setItem('cnstruct.barEntry.mode', 'form')   // these tests drive the one-bar form
    api.listJobs.mockResolvedValue([])
    api.createJob.mockImplementation(async (doc: BarlistDoc) => job(doc, 1))
    api.saveJob.mockImplementation(async (_id: string, doc: BarlistDoc, v: number) => job(doc, v + 1))
    api.addRevision.mockImplementation(async (_id: string, _kind: string, v: number) => job({ ...({} as BarlistDoc) }, v))
  })
  afterEach(() => { cleanup(); vi.clearAllMocks() })

  it('a straight 3-60 bar shows its length, weight last, and appears on the sheet at once', async () => {
    await newJob()
    type('Bar code', '3-60'); type('Quantity', '10')
    expect(screen.queryByLabelText('A leg')).toBeNull()                  // no bend fields for a sheared bar
    expect(screen.queryByTestId('fs-code-note')).toBeNull()               // 3-60 is a confirmed code
    type('Shear length', '5-0')
    expect(within(screen.getByLabelText('Live bar drawing')).getByText('5-0')).toBeTruthy()
    expect(screen.getByTestId('fs-weight').textContent).toBe('18.80 lb')
    expect(screen.getByTestId('fs-entry-status').textContent).toBe('Validated')
    type('Description / placement', 'Verts')
    for (const t of ['Synthetic Builders', '10', '#3', '5-0', 'Verts', '18.80 lb']) expect(preview().getAllByText(t).length).toBeGreaterThan(0)
    type('Quantity', '20')
    expect(preview().getAllByText('37.60 lb').length).toBeGreaterThan(0)   // quantity -> weight, no export needed
  })

  it('a bend type is typed by its number; one with no rule takes its own letters and a cut by hand', async () => {
    await newJob()
    type('Bar code', '4-60'); type('Quantity', '6'); type('Operation', 'bend')
    // Dane 2026-12-01: type the bend number. Every Standards code resolves, in any case.
    for (const t of STANDARDS_BEND_TYPES) {
      if (RIGHT_ANGLE_TYPES.includes(t.code)) continue
      type('Bend type', t.code.toLowerCase())
      expect(screen.getByTestId('fs-bend-name').textContent).toBe(t.name)
    }
    type('Bend type', '17')                                                        // 2 or 17: the U bar, printed by its legs
    expect(screen.getByTestId('fs-bend-name').textContent).toBe('U bar (two 90° bends)')
    type('Bend type', 'Q9')
    expect(screen.getByText(/"Q9" is not a bend type/)).toBeTruthy()
    type('Bend type', '13')
    for (const k of ['B', 'C', 'D', 'K', 'O', 'R']) expect(screen.getByLabelText(k)).toBeTruthy()
    type('B', '4-1 1/2'); type('C', '1.3'); type('Cut length (by hand)', '6-2')
    const live = within(screen.getByLabelText('Live bar drawing'))
    expect(live.getByText('4-1 1/2')).toBeTruthy()                                 // its value on the chart drawing
    expect(live.getByText('1-3')).toBeTruthy()                                     // 1.3 typed = 1'-3"
    expect(live.getByText('R')).toBeTruthy()                                       // a letter still to enter, as a hint
    expect(screen.getByTestId('fs-entry-status').textContent).toBe('Needs review')
  })

  it('the bend chart lists every type, and a tile sets the bar and closes', async () => {
    await newJob()
    type('Bar code', '4-60'); type('Quantity', '6'); type('Operation', 'bend')
    fireEvent.click(screen.getByRole('button', { name: 'Bend chart' }))
    const chart = within(screen.getByRole('dialog', { name: 'Bend chart' }))
    const tiles = chart.getAllByRole('listitem')
    expect(tiles).toHaveLength(2 + STANDARDS_BEND_TYPES.length - RIGHT_ANGLE_TYPES.length)   // L, U (2 / 17), then the rest
    for (const t of STANDARDS_BEND_TYPES) if (!RIGHT_ANGLE_TYPES.includes(t.code)) expect(chart.getByTestId(`fs-chart-${t.code}`)).toBeTruthy()
    expect(chart.getByTestId('fs-chart-2 / 17').textContent).toMatch(/U bar/)
    fireEvent.click(chart.getByRole('listitem', { name: /^Type T14:/ }))
    expect(screen.queryByRole('dialog', { name: 'Bend chart' })).toBeNull()
    expect((screen.getByLabelText('Bend type') as HTMLInputElement).value).toBe('T14')
    expect(screen.getByTestId('fs-bend-name').textContent).toBe('Notched stepped hoop')
    expect(document.activeElement).toBe(screen.getByLabelText('Bend type'))          // focus back on the field
    // Escape closes it without a change; typing a number and Enter picks it.
    fireEvent.click(screen.getByRole('button', { name: 'Bend chart' }))
    fireEvent.keyDown(screen.getByLabelText('Find a bend type'), { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'Bend chart' })).toBeNull()
    expect((screen.getByLabelText('Bend type') as HTMLInputElement).value).toBe('T14')
    fireEvent.click(screen.getByRole('button', { name: 'Bend chart' }))
    fireEvent.change(screen.getByLabelText('Find a bend type'), { target: { value: '1' } })
    fireEvent.keyDown(screen.getByLabelText('Find a bend type'), { key: 'Enter' })
    expect((screen.getByLabelText('Bend type') as HTMLInputElement).value).toBe('1')    // type 1 itself, not 10-19
  })

  it('a U bar reveals only its dimensions and redraws as they are typed', async () => {
    await newJob()
    type('Bar code', '4-60'); type('Quantity', '2'); type('Operation', 'bend')
    type('A leg', '1-0'); type('B body', '2-5')
    const live = within(screen.getByLabelText('Live bar drawing'))
    expect(live.getByText('?')).toBeTruthy()                             // G is still missing, and says so
    expect(screen.getByTestId('fs-weight').textContent).toBe('pending')
    type('G leg', '1-0')
    expect(live.queryByText('?')).toBeNull()
    expect(screen.getByTestId('fs-weight').textContent).toBe('5.68 lb (estimate, needs review)')
    expect(screen.getByText(/less 2" bend deduction/)).toBeTruthy()
    // the shop has not confirmed the bent-bar rule: both lengths show and approval is blocked
    expect(screen.getByTestId('fs-cut-pending').textContent).toMatch(/4'-5" as the plain sum: not confirmed/)
    expect(screen.getByTestId('fs-entry-status').textContent).toBe('Needs review')
    expect(screen.queryByLabelText('Approved for fabrication')).toBeNull()       // no fabrication control while entering
    expect(screen.queryByRole('button', { name: 'Approve barlist' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Preview barlist' }))
    expect((preview().getByRole('button', { name: 'Approve barlist' }) as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByTestId('fs-code-note').textContent).toMatch(/Only 3-60 is confirmed/)   // 4-60 is not in the confirmed catalog yet
  })

  it('an unverified shape can be previewed but not approved, and blocks approving the barlist', async () => {
    await newJob()
    type('Bar code', '5-60'); type('Quantity', '8'); type('Operation', 'bend'); type('Bend type', 'R')
    type('Outside diameter', '2-6'); type('Lap', '3-0'); type(/^Cut length/, '10-10')
    expect(screen.getByTestId('fs-entry-status').textContent).toBe('Needs review')
    expect(screen.getByTestId('fs-weight').textContent).toMatch(/estimate, needs review/)
    fireEvent.click(screen.getByRole('button', { name: 'Preview barlist' }))
    expect((screen.getByRole('button', { name: 'Approve all bars' }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', { name: 'Approve barlist' }) as HTMLButtonElement).disabled).toBe(true)
    expect(preview().getByText('NEEDS REVIEW')).toBeTruthy()
  })

  it('adds, duplicates and deletes bars, undoes, and saves the job by itself', async () => {
    await newJob()
    type('Bar code', '3-60'); type('Quantity', '4'); type('Shear length', '6-0')
    fireEvent.submit(screen.getByLabelText('Bar entry'))                 // Enter: next bar, same code
    expect((screen.getByLabelText('Bar code') as HTMLInputElement).value).toBe('3-60')
    const rows = () => screen.getAllByRole('row').length - 1
    expect(rows()).toBe(2)
    fireEvent.click(screen.getAllByRole('button', { name: 'Duplicate bar 3-60' })[0])
    expect(rows()).toBe(3)
    fireEvent.click(screen.getAllByRole('button', { name: 'Delete bar 3-60' })[0])
    expect(rows()).toBe(2)
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }))
    expect(rows()).toBe(3)
    await waitFor(() => expect(api.createJob).toHaveBeenCalledTimes(1), { timeout: 3000 })
    expect(api.createJob.mock.calls[0][0].job.customer).toBe('Synthetic Builders')
    await waitFor(() => expect(screen.getByTestId('fs-save').textContent).toMatch(/^Saved/))
  })

  it('review reasons sit behind one indicator, and a unit is approved on its own', async () => {
    await newJob()
    type('Bar code', '3-60'); type('Quantity', '4'); type('Shear length', '6-0'); type('Unit', 'DI-1')
    expect(screen.getByTestId('fs-why').textContent).toMatch(/How this bar is calculated/)     // nothing to review
    expect(screen.getByTestId('fs-unit-state-DI-1').textContent).toBe('Ready to approve')
    fireEvent.submit(screen.getByLabelText('Bar entry'))
    type('Bar code', '4-60'); type('Quantity', '2'); type('Operation', 'bend'); type('A leg', '1-0'); type('B body', '2-5'); type('G leg', '1-0')
    type('Unit', 'DI-2')
    // Legs of 1'-0" make it a type 17, printed under the chart's letters (owner 2026-11-28).
    expect(document.querySelector('.fs-stage-id')!.textContent).toMatch(/type 17 · U bar/)
    expect(screen.getByTestId('fs-prints-as').textContent).toBe('Prints as type 17: B 1-0, C 2-5, D 1-0.')
    const why = screen.getByTestId('fs-why')
    expect(why.querySelector('summary')!.textContent).toMatch(/Needs review.*two possible lengths/)
    expect(why.textContent).toMatch(/cannot be approved for fabrication yet/)                  // the full reason is there on request
    expect(screen.getByTestId('fs-unit-state-DI-2').textContent).toBe('Needs review')
    // Approving is on Preview barlist, not on the entry screen (Dane 2026-12-01).
    expect(screen.queryByRole('button', { name: /Approve unit/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Preview barlist' }))
    expect(document.querySelector('.fs-workspace')!.className).toMatch(/fs-pane-preview/)
    const approve = [preview().getByRole('button', { name: 'Approve unit DI-1' }), preview().getByRole('button', { name: 'Approve unit DI-2' })]
    expect(approve.map((b) => (b as HTMLButtonElement).disabled)).toEqual([false, true])        // DI-1 can be approved, DI-2 cannot
    fireEvent.click(approve[0])
    expect(preview().getByTestId('fs-final-unit-state-DI-1').textContent).toBe('Approved')
    expect(screen.getByTestId('fs-unit-state-DI-1').textContent).toBe('Approved')
    expect(screen.getByTestId('fs-unit-state-DI-2').textContent).toBe('Needs review')
    expect((screen.getByRole('button', { name: 'Approve barlist' }) as HTMLButtonElement).disabled).toBe(true)
    // the approved unit gets its own immutable snapshot, labelled with the unit; the other unit gets none
    await waitFor(() => expect(api.addRevision).toHaveBeenCalledTimes(1), { timeout: 3000 })
    expect(api.addRevision.mock.calls[0].slice(1)).toEqual(['unit_approved', 1, 'DI-1'])
    const savedDoc = (api.createJob.mock.calls[0]?.[0] ?? api.saveJob.mock.calls.at(-1)?.[1]) as BarlistDoc
    expect(savedDoc.bars.filter((b) => b.unit === 'DI-1').every((b) => b.approved)).toBe(true)
    expect(savedDoc.bars.filter((b) => b.unit === 'DI-2').some((b) => b.approved)).toBe(false)
  })

  it('approves on Preview barlist, and editing an approved bar withdraws the approval', async () => {
    await newJob()
    type('Bar code', '3-60'); type('Quantity', '4'); type('Shear length', '6.0')
    expect(document.querySelector('.fs-workspace')!.className).toMatch(/fs-pane-edit/)   // entry has the full screen
    fireEvent.click(screen.getByRole('button', { name: 'Preview barlist' }))
    fireEvent.click(preview().getByRole('button', { name: 'Approve all bars' }))
    fireEvent.click(screen.getByRole('button', { name: 'Back to entry' }))
    expect(screen.getByTestId('fs-entry-status').textContent).toBe('Approved')
    expect(document.querySelector('.fs-workspace')!.className).toMatch(/fs-pane-edit/)
    type('Shear length', '6.6')
    expect(screen.getByTestId('fs-entry-status').textContent).toBe('Validated')
  })
})

// ── Keyboard entry (the Pinnacle-style screen) ───────────────────────────────
describe('Bar Entry keyboard screen', () => {
  beforeEach(() => {
    localStorage.removeItem('cnstruct.barEntry.mode')          // keyboard is the default
    api.listJobs.mockResolvedValue([])
    api.createJob.mockImplementation(async (doc: BarlistDoc) => job(doc, 1))
    api.saveJob.mockImplementation(async (_id: string, doc: BarlistDoc, v: number) => job(doc, v + 1))
  })
  afterEach(() => { cleanup(); vi.clearAllMocks(); localStorage.clear() })

  async function openJob() {
    render(<FreestyleBuilder onClose={() => {}} userName="tester" />)
    fireEvent.click(await screen.findByRole('button', { name: 'New barlist' }))
    type(/^Customer \*/, 'Synthetic Builders'); type(/^Job name/, 'Test Wall'); type(/^Job number/, 'T-1'); type(/^Ship-to/, '1 Example Way')
    return within(screen.getByLabelText('Keyboard entry'))
  }
  const cell = (row: number, col: string) => screen.getByLabelText(`Row ${row} ${col}`) as HTMLInputElement
  const set = (row: number, col: string, v: string) => fireEvent.change(cell(row, col), { target: { value: v } })
  const enter = (row: number, col: string) => fireEvent.keyDown(cell(row, col), { key: 'Enter' })

  it('opens on the keyboard screen and types a straight bar row by row', async () => {
    const g = await openJob()
    expect(screen.queryByLabelText('Bar entry')).toBeNull()                       // the form waits behind its tab
    expect(g.getByTestId('fs-grid-screen').textContent).toBe('SCREEN 1 OF 1')
    expect(cell(2, 'qty').disabled).toBe(true)                                     // no gaps: only the next row is open
    set(1, 'qty', '12'); set(1, 'bar code', '4-60'); set(1, 'a/len', '10-0'); set(1, 'description', 'Mat bars')
    expect(g.getByTestId('fs-grid-row-0').textContent).toContain('10-0')           // cut shows at once
    expect(cell(1, 'b').disabled).toBe(true)                                       // a straight bar has no B or G
    expect(preview().getAllByText(/Mat bars/).length).toBeGreaterThan(0)          // and it is on the sheet
    enter(1, 'description')
    expect(document.activeElement).toBe(cell(2, 'qty'))                            // Enter on the last field: next row
    set(2, 'qty', '6')
    expect(cell(2, 'bar code').value).toBe('4-60')                                 // a new row keeps the last code
  })

  it('the bar column is a named pick-list, the type is typed, and a type opens the legs it needs', async () => {
    await openJob()
    // Owner 2026-11-25: list every option; nobody has to know the codes.
    const codes = Array.from((cell(1, 'bar code') as unknown as HTMLSelectElement).options).map((o) => o.text)
    expect(codes).toContain('#4 bar, Grade 60 (4-60) · catalog pending')
    expect(codes).toContain('#3 bar, Grade 60 (3-60)')                          // the confirmed code
    // Dane 2026-12-01: the type is typed by its number; the suggestions name every type.
    const types = Array.from(document.querySelectorAll('#fs-grid-types option')).map((o) => [(o as HTMLOptionElement).value, (o as HTMLOptionElement).label])
    expect(types.slice(0, 3)).toEqual([['S', 'Straight'], ['L', 'L bar (type 2 or 17)'], ['U', 'U bar (type 2 or 17)']])
    expect(types).toContainEqual(['13', '2-leg 90° L-bend with hook foot (legs in the form)'])
    expect(types).toHaveLength(3 + STANDARDS_BEND_TYPES.length - RIGHT_ANGLE_TYPES.length)
    set(1, 'qty', '4'); set(1, 'bar code', '4-60'); set(1, 'a/len', '1-0')
    set(1, 'bar type', 'U')
    expect(cell(1, 'b').disabled).toBe(false); expect(cell(1, 'g').disabled).toBe(false)
    expect(cell(1, 'a/len').value).toBe('1-0')                                     // the typed length carries to A
    set(1, 'bar type', 'L')
    expect(cell(1, 'b').disabled).toBe(false); expect(cell(1, 'g').disabled).toBe(true)
    // Enter skips the columns a type does not use.
    set(1, 'bar type', ''); enter(1, 'a/len')
    expect(document.activeElement).toBe(cell(1, 'unit'))
  })

  it('a Standards bend type is typed in the grid by its number; its legs go in the form', async () => {
    await openJob()
    set(1, 'qty', '4'); set(1, 'bar code', '4-60'); set(1, 'bar type', '13')
    expect(cell(1, 'bar type').value).toBe('13')
    for (const c of ['a/len', 'b', 'g']) expect(cell(1, c).disabled).toBe(true)
    set(1, 'bar type', 'X9')
    expect(cell(1, 'bar type').className).toMatch(/fs-bad/)                         // a wrong type shows red, never guessed
  })

  it('the grid bend chart sets the row being worked on and returns to its type cell', async () => {
    await openJob()
    set(1, 'qty', '4'); set(1, 'bar code', '4-60'); fireEvent.focus(cell(1, 'bar code'))
    fireEvent.keyDown(cell(1, 'bar type'), { key: 'F2' })
    const chart = within(screen.getByRole('dialog', { name: 'Bend chart' }))
    fireEvent.click(chart.getByRole('listitem', { name: /^Type S6:/ }))
    expect(screen.queryByRole('dialog', { name: 'Bend chart' })).toBeNull()
    expect(cell(1, 'bar type').value).toBe('S6')
    await waitFor(() => expect(document.activeElement).toBe(cell(1, 'bar type')))
    fireEvent.click(screen.getByRole('button', { name: 'Bend chart (F2)' }))
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Bend chart' })).getByRole('listitem', { name: /^Type L:/ }))
    expect(cell(1, 'bar type').value).toBe('L')
  })

  it('finishing four rows clears the screen and shows four fresh rows', async () => {
    const g = await openJob()
    for (let r = 1; r <= 4; r++) { set(r, 'qty', String(r)); set(r, 'bar code', '3-60'); set(r, 'a/len', `${r}-0`); enter(r, 'description') }
    await waitFor(() => expect(g.getByTestId('fs-grid-screen').textContent).toBe('SCREEN 2 OF 2'))
    expect(cell(5, 'qty').value).toBe('')
    await waitFor(() => expect(document.activeElement).toBe(cell(5, 'qty')))
    expect(screen.queryByLabelText('Row 1 qty')).toBeNull()                       // the first four have scrolled off
    fireEvent.keyDown(cell(5, 'qty'), { key: 'PageUp' })
    await waitFor(() => expect(g.getByTestId('fs-grid-screen').textContent).toBe('SCREEN 1 OF 2'))
    expect(cell(4, 'a/len').value).toBe('4-0')
    expect(g.getByText(/4 BARS/)).toBeTruthy()
  })

  it('remembers the chosen way of entering bars', async () => {
    await openJob()
    fireEvent.click(screen.getByRole('tab', { name: 'Form' }))
    expect(localStorage.getItem('cnstruct.barEntry.mode')).toBe('form')
    expect(screen.queryByLabelText('Keyboard entry')).toBeNull()
  })

  it('dates a new barlist by the local day and never shows a raw account id', async () => {
    api.createJob.mockImplementation(async (doc: BarlistDoc) => ({ ...job(doc, 1), updated_by: 'user_3G9BbY26wcOE' }))
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 10, 20, 23, 30))                             // 11:30 PM local, already the 21st in UTC
    try {
      await openJob()
      expect((screen.getByLabelText('Date') as HTMLInputElement).value).toBe('2026-11-20')
    } finally { vi.useRealTimers() }
    set(1, 'qty', '1'); set(1, 'bar code', '3-60'); set(1, 'a/len', '2-0')
    await waitFor(() => expect(screen.getByTestId('fs-save').textContent).toBe('Saved'), { timeout: 3000 })
  })
})
