// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import PlanViewer from './PlanViewer'

// React reads this flag to decide whether act() is in charge of scheduling.
;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const base = { page: 1, calibration: null, onCalibrationChange: () => {}, loadingLabel: 'Loading sheet 1 of 1…' }
let root: Root | null = null
let host: HTMLDivElement | null = null

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
})

afterEach(() => {
  vi.unstubAllGlobals()
  if (root) act(() => root!.unmount())
  host?.remove(); root = null; host = null
  cleanup()
})

describe('PlanViewer sheet loading state', () => {
  it('preserves a takeoff draft and ignores global Enter/Escape while its workspace is hidden', () => {
    vi.stubGlobal('PointerEvent', MouseEvent)
    const onMarkupCreate = vi.fn()
    const { container, rerender } = render(
      <div hidden={false}><PlanViewer {...base} src="sheet.png" onMarkupCreate={onMarkupCreate} /></div>,
    )
    const image = container.querySelector('img')!
    Object.defineProperties(image, { naturalWidth: { value: 1000 }, naturalHeight: { value: 1000 } })
    const canvas = container.querySelector('.plan-canvas')!
    vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue({
      x: 0, y: 0, left: 0, top: 0, width: 1000, height: 1000, right: 1000, bottom: 1000, toJSON() {},
    })
    fireEvent.load(image)
    fireEvent.click(screen.getByRole('button', { name: 'Count' }))
    fireEvent.pointerDown(canvas, { button: 0, clientX: 500, clientY: 500 })
    expect(screen.getByText('1 placed')).toBeTruthy()
    rerender(<div hidden><PlanViewer {...base} src="sheet.png" onMarkupCreate={onMarkupCreate} /></div>)
    fireEvent.keyDown(window, { key: 'Enter' })
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onMarkupCreate).not.toHaveBeenCalled()
    rerender(<div hidden={false}><PlanViewer {...base} src="sheet.png" onMarkupCreate={onMarkupCreate} /></div>)
    expect(screen.getByText('1 placed')).toBeTruthy()
    fireEvent.keyDown(window, { key: 'Enter' })
    expect(onMarkupCreate).toHaveBeenCalledTimes(1)
    expect(onMarkupCreate.mock.calls[0][0].type).toBe('count_group')
  })

  it('a cached sheet whose load fires before effects flush is shown, not stuck "loading"', async () => {
    // Outside act(): React commits a normal render in a scheduler task and runs
    // passive effects in a LATER task. A memory-cached image can deliver its
    // load event in between. Simulate exactly that: fire load from a
    // MutationObserver microtask, right after the <img> is committed.
    const g = globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }
    g.IS_REACT_ACT_ENVIRONMENT = false
    try {
      host = document.createElement('div'); document.body.appendChild(host)
      root = createRoot(host)
      const fired = new Promise<void>((resolve) => {
        const mo = new MutationObserver(() => {
          const img = host!.querySelector('img')
          if (img) { mo.disconnect(); fireEvent.load(img); resolve() }
        })
        mo.observe(host!, { childList: true, subtree: true })
      })
      root.render(<PlanViewer {...base} src="https://pro.test/api/v1/jobs/J/pages/1?sig=a" />)
      await fired
      await new Promise((r) => setTimeout(r, 50))     // let React run its effects
      expect(host.textContent).not.toContain('Loading sheet 1 of 1')
    } finally {
      root?.unmount(); root = null
      g.IS_REACT_ACT_ENVIRONMENT = true
    }
  })

  it('shows loading until the image loads, and again for a new sheet until that loads', () => {
    const { rerender, container } = render(<PlanViewer {...base} src="https://pro.test/p1?sig=a" />)
    expect(screen.getByText('Loading sheet 1 of 1…')).toBeTruthy()
    fireEvent.load(container.querySelector('img')!)
    expect(screen.queryByText('Loading sheet 1 of 1…')).toBeNull()
    rerender(<PlanViewer {...base} page={2} loadingLabel="Loading sheet 2 of 2…" src="https://pro.test/p2?sig=a" />)
    expect(screen.getByText('Loading sheet 2 of 2…')).toBeTruthy()
    fireEvent.load(container.querySelector('img')!)
    expect(screen.queryByText('Loading sheet 2 of 2…')).toBeNull()
  })

  it('a re-signed URL for the same sheet keeps the drawing, zoom and an in-progress measurement', () => {
    vi.stubGlobal('PointerEvent', MouseEvent)
    const onMarkupCreate = vi.fn()
    const { rerender, container } = render(
      <PlanViewer {...base} src="https://pro.test/p1?sig=a" onMarkupCreate={onMarkupCreate} />)
    const canvas = container.querySelector('.plan-canvas')!
    vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue({
      x: 0, y: 0, left: 0, top: 0, width: 1000, height: 1000, right: 1000, bottom: 1000, toJSON() {},
    })
    const loadImg = () => {
      const img = container.querySelector('img')!
      Object.defineProperties(img, { naturalWidth: { value: 1000, configurable: true }, naturalHeight: { value: 1000, configurable: true } })
      fireEvent.load(img)
    }
    loadImg()
    const zoomPct = () => container.querySelector('.plan-zoom-pct')!.textContent
    const fitted = zoomPct()
    fireEvent.click(screen.getByTitle('Zoom in'))
    const zoomed = zoomPct()
    expect(zoomed).not.toBe(fitted)
    fireEvent.click(screen.getByRole('button', { name: 'Count' }))
    fireEvent.pointerDown(canvas, { button: 0, clientX: 500, clientY: 500 })
    expect(screen.getByText('1 placed')).toBeTruthy()

    // Token re-mint (status change / timer): same sheet, new signature.
    rerender(<PlanViewer {...base} src="https://pro.test/p1?sig=b" onMarkupCreate={onMarkupCreate} />)
    expect(screen.queryByText('Loading sheet 1 of 1…')).toBeNull()
    loadImg()
    expect(zoomPct()).toBe(zoomed)
    expect(screen.getByText('1 placed')).toBeTruthy()
  })

  it('a failed sheet shows the retry state instead of spinning forever', () => {
    const { container } = render(<PlanViewer {...base} src="https://pro.test/p1?sig=expired" />)
    fireEvent.error(container.querySelector('img')!)
    expect(screen.getByRole('alert').textContent).toContain('Could not load sheet 1')
  })
})
