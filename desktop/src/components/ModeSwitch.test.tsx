// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ModeSwitch from './ModeSwitch'

afterEach(cleanup)

describe('tool launcher', () => {
  it('names the three workspaces Standards, Takeoff and CUT, and never "Classic"', () => {
    render(<ModeSwitch mode="classic" onChange={() => {}} />)
    expect(screen.getAllByRole('tab').map((t) => t.getAttribute('aria-label'))).toEqual(['Standards', 'Takeoff', 'CUT'])
    expect(screen.queryByText(/classic/i)).toBeNull()
    expect(screen.getByRole('tab', { name: 'Standards' }).getAttribute('aria-selected')).toBe('true')
  })

  it('keeps the internal mode ids, so existing links and drafts still work', () => {
    const onChange = vi.fn()
    render(<ModeSwitch mode="classic" onChange={onChange} />)
    fireEvent.click(screen.getByRole('tab', { name: 'CUT' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Takeoff' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Standards' }))
    expect(onChange.mock.calls.map((c) => c[0])).toEqual(['cuts', 'pro', 'classic'])
  })

  it('shows a restricted tool only when the caller passes it', () => {
    const { rerender } = render(<ModeSwitch mode="pro" onChange={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Front Desk' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Bar Entry' })).toBeNull()
    const onOpen = vi.fn()
    rerender(<ModeSwitch mode="pro" onChange={() => {}} launchers={[{ id: 'fd', label: 'Front Desk', title: 'x', onOpen }]} />)
    fireEvent.click(screen.getByRole('button', { name: 'Front Desk' }))
    expect(onOpen).toHaveBeenCalledTimes(1)
    expect(screen.getAllByRole('tab')).toHaveLength(3)          // opening a tool is not a mode switch
  })

  it('lights the open tool alone, so two tabs never both look current', () => {
    const fd = { id: 'fd', label: 'Front Desk', title: 'x', onOpen: () => {} }
    const { rerender } = render(<ModeSwitch mode="classic" onChange={() => {}} launchers={[fd]} />)
    expect(screen.getByRole('tab', { name: 'Standards' }).className).toContain('is-active')
    expect(screen.getByRole('button', { name: 'Front Desk' }).className).not.toContain('is-active')
    rerender(<ModeSwitch mode="classic" onChange={() => {}} launchers={[{ ...fd, active: true }]} />)
    expect(screen.getByRole('tab', { name: 'Standards' }).className).not.toContain('is-active')
    expect(screen.getByRole('button', { name: 'Front Desk' }).className).toContain('is-active')
    expect(screen.getByRole('button', { name: 'Front Desk' }).getAttribute('aria-pressed')).toBe('true')
  })

  it('puts a red dot and the reason on a launcher that needs attention', () => {
    const fd = { id: 'front-desk', label: 'Front Desk', title: 'Front Desk', onOpen: vi.fn() }
    const { rerender, container } = render(<ModeSwitch mode="classic" onChange={() => {}} launchers={[fd]} />)
    expect(container.querySelector('.mode-switch-alert')).toBeNull()
    rerender(<ModeSwitch mode="classic" onChange={() => {}} launchers={[{ ...fd, alert: 'Gmail stopped' }]} />)
    const btn = screen.getByRole('button', { name: 'Front Desk: Gmail stopped' })
    expect(btn.getAttribute('title')).toBe('Gmail stopped')
    expect(container.querySelector('.mode-switch-alert')).not.toBeNull()
  })
})
