// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import PlanViewer from './PlanViewer'
import fixture from '../__fixtures__/proEvidenceContract.pr4.json'
import { evidenceLinksFromRows } from '../lib/evidence'
import type { RowLike } from '../lib/evidence'

const base = { page: 2, calibration: null, onCalibrationChange: () => {}, loadingLabel: 'Loading…' }
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  vi.stubGlobal('PointerEvent', MouseEvent)
})
afterEach(() => { vi.unstubAllGlobals(); cleanup() })

function mount(selected: string | null, onDrawingPoint = vi.fn(), onEvidenceSelect = vi.fn()) {
  const links = evidenceLinksFromRows(fixture.rows.rows as unknown as RowLike[], { 2: { w: 1000, h: 1000 } })
  const utils = render(<PlanViewer {...base} src="sheet.png" evidence={links}
    selectedEntityId={selected} onDrawingPoint={onDrawingPoint} onEvidenceSelect={onEvidenceSelect} />)
  const image = utils.container.querySelector('img')!
  Object.defineProperties(image, { naturalWidth: { value: 1000 }, naturalHeight: { value: 1000 } })
  const canvas = utils.container.querySelector('.plan-canvas')!
  vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue({
    x: 0, y: 0, left: 0, top: 0, width: 1000, height: 1000, right: 1000, bottom: 1000, toJSON() {},
  })
  fireEvent.load(image)
  return { ...utils, canvas }
}

it('an ambiguous row draws no evidence box; its candidate appears only when selected and is inert', () => {
  const { container, rerender } = mount(null)
  expect(container.querySelectorAll('.mk-ai-evidence')).toHaveLength(0)
  expect(container.querySelectorAll('.mk-ai-candidate')).toHaveLength(0)
  const links = evidenceLinksFromRows(fixture.rows.rows as unknown as RowLike[], { 2: { w: 1000, h: 1000 } })
  rerender(<PlanViewer {...base} src="sheet.png" evidence={links} selectedEntityId="2" />)
  const cand = container.querySelectorAll('.mk-ai-candidate')
  expect(cand).toHaveLength(1)
  expect(cand[0].getAttribute('x')).toBe('10')
  expect(cand[0].textContent).toMatch(/not confirmed/)
})

it('a Select click on the sheet asks for reverse lookup with page-pixel coordinates', () => {
  const onDrawingPoint = vi.fn()
  const { canvas } = mount(null, onDrawingPoint)
  fireEvent.click(screen.getByRole('button', { name: 'Select' }))
  fireEvent.pointerDown(canvas, { button: 0, clientX: 500, clientY: 500 })
  expect(onDrawingPoint).toHaveBeenCalledTimes(1)
  const [page, p] = onDrawingPoint.mock.calls[0]
  expect(page).toBe(2)
  expect(p.x).toBeGreaterThan(0)
  expect(p.y).toBeGreaterThan(0)
})

it('Pan clicks never trigger a lookup', () => {
  const onDrawingPoint = vi.fn()
  const { canvas } = mount(null, onDrawingPoint)
  fireEvent.pointerDown(canvas, { button: 0, clientX: 15, clientY: 25 })
  expect(onDrawingPoint).not.toHaveBeenCalled()
})
