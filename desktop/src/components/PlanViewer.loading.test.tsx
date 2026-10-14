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

  it('shows loading until the image loads, and again for a new src until that loads', () => {
    const { rerender, container } = render(<PlanViewer {...base} src="https://pro.test/p1?sig=a" />)
    expect(screen.getByText('Loading sheet 1 of 1…')).toBeTruthy()
    fireEvent.load(container.querySelector('img')!)
    expect(screen.queryByText('Loading sheet 1 of 1…')).toBeNull()
    rerender(<PlanViewer {...base} src="https://pro.test/p1?sig=b" />)
    expect(screen.getByText('Loading sheet 1 of 1…')).toBeTruthy()
    fireEvent.load(container.querySelector('img')!)
    expect(screen.queryByText('Loading sheet 1 of 1…')).toBeNull()
  })

  it('a failed sheet shows the retry state instead of spinning forever', () => {
    const { container } = render(<PlanViewer {...base} src="https://pro.test/p1?sig=expired" />)
    fireEvent.error(container.querySelector('img')!)
    expect(screen.getByRole('alert').textContent).toContain('Could not load sheet 1')
  })
})
