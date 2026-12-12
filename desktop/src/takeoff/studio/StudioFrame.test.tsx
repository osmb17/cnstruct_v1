// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import StudioFrame from './StudioFrame'

afterEach(cleanup)

const base = { filename: 'plans.pdf', sub: 'Job J1', status: { text: 'Sheets ready', tone: 'ready' as const }, groups: [] }

describe('StudioFrame full screen', () => {
  it('offers Full Screen only while PDF Studio is open', () => {
    const { rerender } = render(<StudioFrame {...base} />)
    expect(screen.queryByText('Full Screen')).toBeNull()
    rerender(<StudioFrame {...base}><div>studio</div></StudioFrame>)
    expect(screen.getByText('Full Screen')).toBeTruthy()
  })

  it('fills the window, and Esc or the button leaves', () => {
    const { container } = render(<StudioFrame {...base}><div>studio</div></StudioFrame>)
    const root = container.querySelector('.studio-frame')!
    fireEvent.click(screen.getByText('Full Screen'))
    expect(root.classList.contains('is-full')).toBe(true)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(root.classList.contains('is-full')).toBe(false)
    fireEvent.click(screen.getByText('Full Screen'))
    fireEvent.click(screen.getByText('Exit Full Screen'))
    expect(root.classList.contains('is-full')).toBe(false)
  })

  it('joins an existing View group and drops out when PDF Studio closes', () => {
    const groups = [{ label: 'View', large: [{ key: 'z', label: 'Zoom Check', icon: null, onClick: () => {} }] }]
    const { container, rerender } = render(<StudioFrame {...base} groups={groups}><div>studio</div></StudioFrame>)
    expect(container.querySelectorAll('.sf-group-label')).toHaveLength(2)      // Job + one View
    fireEvent.click(screen.getByText('Full Screen'))
    rerender(<StudioFrame {...base} groups={groups} />)
    expect(container.querySelector('.studio-frame')!.classList.contains('is-full')).toBe(false)
  })
})
