// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ModeSwitch from './ModeSwitch'

afterEach(cleanup)

describe('tool launcher', () => {
  it('names the three workspaces Caltrans Structures, PRO and CUT, and never "Classic"', () => {
    render(<ModeSwitch mode="classic" onChange={() => {}} />)
    expect(screen.getAllByRole('tab').map((t) => t.getAttribute('aria-label'))).toEqual(['Caltrans Structures', 'PRO', 'CUT'])
    expect(screen.queryByText(/classic/i)).toBeNull()
    expect(screen.getByRole('tab', { name: 'Caltrans Structures' }).getAttribute('aria-selected')).toBe('true')
  })

  it('keeps the internal mode ids, so existing links and drafts still work', () => {
    const onChange = vi.fn()
    render(<ModeSwitch mode="classic" onChange={onChange} />)
    fireEvent.click(screen.getByRole('tab', { name: 'CUT' }))
    fireEvent.click(screen.getByRole('tab', { name: 'PRO' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Caltrans Structures' }))
    expect(onChange.mock.calls.map((c) => c[0])).toEqual(['cuts', 'pro', 'classic'])
  })

  it('shows a restricted tool only when the caller passes it', () => {
    const { rerender } = render(<ModeSwitch mode="pro" onChange={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Front Desk' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Barlist Inputter' })).toBeNull()
    const onOpen = vi.fn()
    rerender(<ModeSwitch mode="pro" onChange={() => {}} launchers={[{ id: 'fd', label: 'Front Desk', title: 'x', onOpen }]} />)
    fireEvent.click(screen.getByRole('button', { name: 'Front Desk' }))
    expect(onOpen).toHaveBeenCalledTimes(1)
    expect(screen.getAllByRole('tab')).toHaveLength(3)          // opening a tool is not a mode switch
  })
})
