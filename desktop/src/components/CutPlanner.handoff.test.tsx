// @vitest-environment jsdom
//
// CutPlanner receiving a barlist from Classic. The seed fills the SAME tag
// table typing does, never builds the plan, is taken exactly once, and never
// destroys rows the operator typed without asking.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { CutImport } from '../lib/cutHandoff'

const api = vi.hoisted(() => ({
  fetchCutPlanFromTags: vi.fn(),
}))
vi.mock('../api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api')>()
  return {
    ...actual,
    fetchCutPlanFromTags: api.fetchCutPlanFromTags,
    downloadCutPlanTags: vi.fn(async () => undefined),
    readTagWithAI: vi.fn(),
  }
})
vi.mock('../lib/tagOcr', () => ({ scanTags: vi.fn(), toUploadDataUrl: vi.fn() }))
// The production panel renders the plan; its internals are covered elsewhere.
vi.mock('./CutPlanPanel', () => ({
  default: ({ plan }: { plan: { total_bars: number } }) => <div data-testid="cutplan-panel">{plan.total_bars} bars</div>,
}))

import CutPlanner from './CutPlanner'

const G2: CutImport = {
  template: 'G2 Inlet', project: 'Hwy 99', jobNo: '7788', edited: false, nonce: 1,
  tags: [
    { mark: '504', size: '#5', length: `5'-5 1/2"`, qty: 6 },
    { mark: '400', size: '#4', length: `5'-5 1/2"`, qty: 5 },
    { mark: '600', size: '#6', length: `6'-0"`, qty: 12 },
  ],
}

const PLAN = {
  stock_len_ft: 60, stock_len: `60'-0"`, kerf_in: 0, total_weight_lb: 1, scrap_weight_lb: 0,
  remnant_weight_lb: 0, remnant_min_in: 12, total_bars: 3, total_loads: 3, sizes: [], notes: [],
}

const lengthInputs = () => screen.getAllByLabelText(/Cut length, row/) as HTMLInputElement[]
const qtyInputs = () => screen.getAllByLabelText(/Quantity, row/) as HTMLInputElement[]
const markInputs = () => screen.getAllByLabelText(/Tag or mark, row/) as HTMLInputElement[]
const sizeSelects = () => screen.getAllByLabelText(/Bar size, row/) as HTMLSelectElement[]

beforeEach(() => { api.fetchCutPlanFromTags.mockResolvedValue(PLAN) })
afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('CutPlanner with a Classic import', () => {
  it('C: a blank table takes the imported tags immediately, in the existing rows', () => {
    const consumed = vi.fn()
    render(<CutPlanner seed={G2} onSeedConsumed={consumed} />)
    expect(markInputs().map((i) => i.value)).toEqual(['504', '400', '600'])
    expect(sizeSelects().map((s) => s.value)).toEqual(['#5', '#4', '#6'])
    expect(lengthInputs().map((i) => i.value)).toEqual([`5'-5 1/2"`, `5'-5 1/2"`, `6'-0"`])
    expect(qtyInputs().map((i) => i.value)).toEqual(['6', '5', '12'])
    expect(screen.getByText('3 tags imported from G2 Inlet · Job 7788')).toBeTruthy()
    expect(screen.getByText('3 tags')).toBeTruthy()
  })

  it('E: importing does not build the plan; F: Build cut plan still uses the existing path', async () => {
    render(<CutPlanner seed={G2} onSeedConsumed={() => {}} />)
    expect(api.fetchCutPlanFromTags).not.toHaveBeenCalled()
    expect(screen.queryByTestId('cutplan-panel')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    await screen.findByTestId('cutplan-panel')
    expect(api.fetchCutPlanFromTags).toHaveBeenCalledTimes(1)
    const [tags, opts] = api.fetchCutPlanFromTags.mock.calls[0]
    expect(tags.map((t: { mark: string; qty: unknown }) => [t.mark, t.qty]))
      .toEqual([['504', 6], ['400', 5], ['600', 12]])
    expect(opts).toEqual({ stockLenFt: 60, kerfIn: 0 })
  })

  it('D + G: imported rows are editable and the seed never overwrites the edits', async () => {
    const consumed = vi.fn()
    const { rerender } = render(<CutPlanner seed={G2} onSeedConsumed={consumed} />)
    await waitFor(() => expect(consumed).toHaveBeenCalledWith(G2))

    fireEvent.change(qtyInputs()[0], { target: { value: '9' } })
    fireEvent.change(lengthInputs()[2], { target: { value: '6-6' } })
    expect(qtyInputs()[0].value).toBe('9')

    // The parent re-renders with the same payload still in hand, and again
    // after it has released it: neither touches the table.
    rerender(<CutPlanner seed={G2} onSeedConsumed={consumed} />)
    expect(qtyInputs()[0].value).toBe('9')
    expect(lengthInputs()[2].value).toBe('6-6')
    rerender(<CutPlanner seed={null} onSeedConsumed={consumed} />)
    expect(qtyInputs()[0].value).toBe('9')
    expect(consumed).toHaveBeenCalledTimes(1)

    // Removing an imported row works like any row.
    fireEvent.click(screen.getByRole('button', { name: 'Remove row 2' }))
    expect(markInputs().map((i) => i.value)).toEqual(['504', '600'])
  })

  it('H + I: typed tags are not replaced without confirmation, and Cancel keeps them', async () => {
    const consumed = vi.fn()
    const { rerender } = render(<CutPlanner seed={null} onSeedConsumed={consumed} />)
    fireEvent.change(lengthInputs()[0], { target: { value: '10-0' } })
    fireEvent.change(qtyInputs()[0], { target: { value: '4' } })
    fireEvent.change(markInputs()[0], { target: { value: 'HAND' } })

    rerender(<CutPlanner seed={G2} onSeedConsumed={consumed} />)
    // Rows untouched, the question is up, the seed counts as taken.
    expect(markInputs()[0].value).toBe('HAND')
    expect(markInputs().length).toBe(3)
    const dialog = screen.getByRole('alertdialog')
    expect(dialog.textContent).toContain('Cut Plan already contains 1 tag.')
    expect(dialog.textContent).toContain('3 tags from G2 Inlet')
    await waitFor(() => expect(consumed).toHaveBeenCalledWith(G2))

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(markInputs()[0].value).toBe('HAND')
    expect(lengthInputs()[0].value).toBe('10-0')
    expect(screen.queryByText(/imported from/)).toBeNull()
  })

  it('H: Replace tags swaps the typed rows for the import', () => {
    const { rerender } = render(<CutPlanner seed={null} onSeedConsumed={() => {}} />)
    fireEvent.change(lengthInputs()[0], { target: { value: '10-0' } })
    rerender(<CutPlanner seed={G2} onSeedConsumed={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Replace tags' }))
    expect(markInputs().map((i) => i.value)).toEqual(['504', '400', '600'])
    expect(screen.getByText(/3 tags imported from G2 Inlet/)).toBeTruthy()
  })

  it('J: manual entry with no import is unchanged', async () => {
    render(<CutPlanner />)
    expect(markInputs().length).toBe(3)
    expect(screen.queryByText(/imported from/)).toBeNull()
    fireEvent.change(lengthInputs()[0], { target: { value: '5-6' } })
    fireEvent.change(qtyInputs()[0], { target: { value: '8' } })
    fireEvent.click(screen.getByRole('button', { name: '+ Add tag' }))
    expect(markInputs().length).toBe(4)
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    await screen.findByTestId('cutplan-panel')
    expect(api.fetchCutPlanFromTags.mock.calls[0][0]).toEqual([
      { id: expect.any(Number), mark: '', size: '#5', length: '5-6', qty: '8' },
    ])
  })
})


describe('CutPlanner pending builds', () => {
  it.each(['quantity', 'stock', 'clear', 'replace'])('discards a response after %s changes', async (change) => {
    let resolve!: (plan: typeof PLAN) => void
    api.fetchCutPlanFromTags.mockReturnValueOnce(new Promise((done) => { resolve = done }))
    const { rerender } = render(<CutPlanner seed={G2} />)
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    if (change === 'quantity') fireEvent.change(qtyInputs()[0], { target: { value: '9' } })
    if (change === 'stock') {
      fireEvent.click(screen.getByRole('button', { name: /advanced/i }))
      fireEvent.change(screen.getByLabelText('Stock length (ft)'), { target: { value: '40' } })
    }
    if (change === 'clear') fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    if (change === 'replace') {
      rerender(<CutPlanner seed={{ ...G2, nonce: 2 }} />)
      fireEvent.click(screen.getByRole('button', { name: 'Replace tags' }))
    }
    await act(async () => { resolve(PLAN) })
    expect(screen.queryByTestId('cutplan-panel')).toBeNull()
    expect((screen.getByRole('button', { name: /build cut plan/i }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('ignores an obsolete failure while a newer build is pending', async () => {
    let reject!: (error: Error) => void
    let resolve!: (plan: typeof PLAN) => void
    api.fetchCutPlanFromTags
      .mockReturnValueOnce(new Promise((_, fail) => { reject = fail }))
      .mockReturnValueOnce(new Promise((done) => { resolve = done }))
    render(<CutPlanner seed={G2} />)
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    fireEvent.change(qtyInputs()[0], { target: { value: '9' } })
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    await act(async () => { reject(new Error('Old request failed')) })
    expect(screen.queryByText('Old request failed')).toBeNull()
    expect((screen.getByRole('button', { name: 'Optimising…' }) as HTMLButtonElement).disabled).toBe(true)
    await act(async () => { resolve(PLAN) })
    expect(screen.getByTestId('cutplan-panel')).toBeTruthy()
    expect(api.fetchCutPlanFromTags.mock.calls[1][0][0].qty).toBe('9')
  })
})

describe('Cut Plan stock settings', () => {
  it.each(['', '0', '-10'])('rejects invalid stock length %j instead of planning 60 feet', async (value) => {
    render(<CutPlanner seed={G2} />)
    fireEvent.click(screen.getByRole('button', { name: /advanced/i }))
    fireEvent.change(screen.getByLabelText('Stock length (ft)'), { target: { value } })
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    expect(screen.getByText('Enter a stock length greater than 0 feet in Advanced.')).toBeTruthy()
    expect(api.fetchCutPlanFromTags).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Back to 60′ shear' }))
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    await screen.findByTestId('cutplan-panel')
    expect(api.fetchCutPlanFromTags.mock.calls[0][1]).toEqual({ stockLenFt: 60, kerfIn: 0 })
  })

  it.each(['', '-0.125'])('rejects invalid kerf %j and accepts explicit zero', async (value) => {
    render(<CutPlanner seed={G2} />)
    fireEvent.click(screen.getByRole('button', { name: /advanced/i }))
    fireEvent.change(screen.getByLabelText(/^Kerf \(in\)/), { target: { value } })
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    expect(screen.getByText('Enter a kerf of 0 inches or greater in Advanced.')).toBeTruthy()
    expect(api.fetchCutPlanFromTags).not.toHaveBeenCalled()
    fireEvent.change(screen.getByLabelText(/^Kerf \(in\)/), { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    await screen.findByTestId('cutplan-panel')
    expect(api.fetchCutPlanFromTags.mock.calls[0][1]).toEqual({ stockLenFt: 60, kerfIn: 0 })
  })

  it('passes fractional stock and kerf overrides through unchanged', async () => {
    render(<CutPlanner seed={G2} />)
    fireEvent.click(screen.getByRole('button', { name: /advanced/i }))
    fireEvent.change(screen.getByLabelText('Stock length (ft)'), { target: { value: '20.5' } })
    fireEvent.change(screen.getByLabelText(/^Kerf \(in\)/), { target: { value: '0.125' } })
    fireEvent.click(screen.getByRole('button', { name: /build cut plan/i }))
    await screen.findByTestId('cutplan-panel')
    expect(api.fetchCutPlanFromTags.mock.calls[0][1]).toEqual({ stockLenFt: 20.5, kerfIn: 0.125 })
  })
})

describe('photo scan dataset ownership', () => {
  async function setup(seed: CutImport | null = null) {
    const { scanTags } = await import('../lib/tagOcr')
    type Scans = Awaited<ReturnType<typeof scanTags>>
    function pending() {
      let resolve!: (value: Scans) => void
      let reject!: (error: Error) => void
      const promise = new Promise<Scans>((yes, no) => { resolve = yes; reject = no })
      return { promise, resolve, reject }
    }
    const a = pending(), b = pending()
    vi.mocked(scanTags).mockReset().mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise)
    const view = render(<CutPlanner seed={seed} />)
    const start = () => fireEvent.change(view.container.querySelector('input[type=file]')!, {
      target: { files: [new File(['photo'], 'tag.png', { type: 'image/png' })] },
    })
    const scans: Scans = [{ mark: 'SCAN', size: '#4', length: '8-6', qty: '7',
      confidence: 90, anchored: true, raw: '' }]
    return { ...view, a, b, scans, start, scanTags }
  }

  it('scan A → Clear → late A leaves the table empty', async () => {
    const { a, scans, start } = await setup()
    start()
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    await act(async () => a.resolve(scans))
    expect(lengthInputs().every(i => i.value === '')).toBe(true)
    expect(markInputs().every(i => i.value === '')).toBe(true)
    expect(screen.queryByText(/Read 1 photo/)).toBeNull()
    expect((screen.getByRole('button', { name: 'Scan photos' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it.each([false, true])('scan A → import B → late A preserves B (replacement=%s)', async (replace) => {
    const { a, scans, start, rerender } = await setup(replace ? { ...G2, nonce: 100 } : null)
    start()
    rerender(<CutPlanner seed={G2} />)
    if (replace) fireEvent.click(screen.getByRole('button', { name: 'Replace tags' }))
    await act(async () => a.resolve(scans))
    expect(markInputs().map(i => i.value)).toEqual(['504', '400', '600'])
    expect(qtyInputs().map(i => i.value)).toEqual(['6', '5', '12'])
    expect(screen.queryByText(/Read 1 photo/)).toBeNull()
  })

  it.each(['success', 'error'])('stale A %s/progress/finally cannot alter current B scanning', async (outcome) => {
    const { a, b, scans, start, scanTags } = await setup()
    start()
    const oldProgress = vi.mocked(scanTags).mock.calls.at(-1)![1]!
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    start()
    act(() => oldProgress(1, 1, 'OLD SCAN PROGRESS'))
    await act(async () => outcome === 'success' ? a.resolve(scans) : a.reject(new Error('old scan failed')))
    expect(screen.queryByText('OLD SCAN PROGRESS')).toBeNull()
    expect(screen.queryByText(/old scan failed/)).toBeNull()
    expect((screen.getByRole('button', { name: 'Reading…' }) as HTMLButtonElement).disabled).toBe(true)
    expect(lengthInputs().every(i => i.value === '')).toBe(true)
    await act(async () => b.reject(new Error('current scan failed')))
    expect(screen.getByText(/current scan failed/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Scan photos' })).toBeTruthy()
  })

  it.each(['success', 'error'])('late A %s preserves an already failed current scan', async (outcome) => {
    const { a, b, scans, start } = await setup()
    start()
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    start()
    await act(async () => b.reject(new Error('current scan failed')))
    await act(async () => outcome === 'success' ? a.resolve(scans) : a.reject(new Error('obsolete error')))
    expect(screen.getByText(/current scan failed/)).toBeTruthy()
    expect(screen.queryByText(/obsolete error/)).toBeNull()
    expect(lengthInputs().every(i => i.value === '')).toBe(true)
    expect(screen.getByRole('button', { name: 'Scan photos' })).toBeTruthy()
  })

  it('normal current scan appends to existing tags and drops unused blank rows', async () => {
    const { a, scans, start } = await setup()
    fireEvent.change(lengthInputs()[0], { target: { value: '10-0' } })
    fireEvent.change(qtyInputs()[0], { target: { value: '3' } })
    start()
    await act(async () => a.resolve(scans))
    expect(lengthInputs().map(i => i.value)).toEqual(['10-0', '8-6'])
    expect(qtyInputs().map(i => i.value)).toEqual(['3', '7'])
    expect(screen.getByText(/Read 1 photo/)).toBeTruthy()
  })

  it('a scan from an unmounted session cannot populate its replacement', async () => {
    const { a, scans, start, unmount } = await setup()
    start(); unmount()
    render(<CutPlanner seed={G2} />)
    await act(async () => a.resolve(scans))
    expect(markInputs().map(i => i.value)).toEqual(['504', '400', '600'])
  })
})

describe('AI reread respects human edits', () => {
  async function setup() {
    const { scanTags, toUploadDataUrl } = await import('../lib/tagOcr')
    const { readTagWithAI } = await import('../api')
    vi.mocked(scanTags).mockReset().mockResolvedValue([{ mark: 'S401', size: '#4', length: '',
      qty: '12', confidence: 80, anchored: true, raw: '' }])
    vi.mocked(toUploadDataUrl).mockResolvedValue('data:image/png;base64,photo')
    type Read = Awaited<ReturnType<typeof readTagWithAI>>
    let resolve!: (value: Read) => void
    let reject!: (error: Error) => void
    vi.mocked(readTagWithAI).mockReset().mockReturnValue(new Promise<Read>((yes, no) => { resolve = yes; reject = no }))
    const view = render(<CutPlanner />)
    fireEvent.change(view.container.querySelector('input[type=file]')!, {
      target: { files: [new File(['photo'], 'tag.png', { type: 'image/png' })] },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Read row 1 with AI' }))
    await waitFor(() => expect(readTagWithAI).toHaveBeenCalledTimes(1))
    const result: Read = { mark: 'AI-MARK', size: '#6', length: '8-0', qty: '12', uncertain: [], note: '' }
    return { ...view, resolve, reject, result }
  }
  it('applies a current reread normally', async () => {
    const { resolve, result } = await setup()
    await act(async () => resolve(result))
    expect(markInputs()[0].value).toBe('AI-MARK')
    expect(sizeSelects()[0].value).toBe('#6')
    expect(lengthInputs()[0].value).toBe('8-0')
    expect(qtyInputs()[0].value).toBe('12')
  })
  it.each(['mark', 'size', 'qty', 'length'])('protects edited %s while applying untouched fields', async (field) => {
    const { resolve, result } = await setup()
    const inputs = { mark: markInputs()[0], size: sizeSelects()[0], qty: qtyInputs()[0], length: lengthInputs()[0] }
    const human = { mark: 'HUMAN', size: '#7', qty: '14', length: '9-6' }
    expect(inputs[field as keyof typeof inputs].disabled).toBe(false)
    fireEvent.change(inputs[field as keyof typeof inputs], { target: { value: human[field as keyof typeof human] } })
    await act(async () => resolve(result))
    for (const key of ['mark', 'size', 'qty', 'length'] as const) {
      expect(inputs[key].value).toBe(key === field ? human[key] : result[key])
    }
  })
  it('protects a field even if edited away and back to its original value', async () => {
    const { resolve, result } = await setup()
    fireEvent.change(qtyInputs()[0], { target: { value: '14' } })
    fireEvent.change(qtyInputs()[0], { target: { value: '12' } })
    await act(async () => resolve({ ...result, qty: '10' }))
    expect(qtyInputs()[0].value).toBe('12')
  })
  it('a timeout preserves manual state and releases loading', async () => {
    const { reject } = await setup()
    fireEvent.change(qtyInputs()[0], { target: { value: '14' } })
    await act(async () => reject(new Error('Timed out')))
    expect(qtyInputs()[0].value).toBe('14')
    expect(screen.getByText(/Could not read that tag: Timed out/)).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Read row 1 with AI' }) as HTMLButtonElement).disabled).toBe(false)
  })
  it('Clear discards reread data and errors', async () => {
    const { reject } = await setup()
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    await act(async () => reject(new Error('Obsolete error')))
    expect(screen.queryByText(/Obsolete error/)).toBeNull()
    expect(markInputs().every(i => i.value === '')).toBe(true)
  })
})
