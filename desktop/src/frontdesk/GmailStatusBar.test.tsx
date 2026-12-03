// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { GmailBanner, GmailChip, ago, gmailDown } from './GmailStatusBar'
import type { GmailStatus } from './frontdeskApi'

const NOW = Date.parse('2030-01-10T12:00:00Z')
const base: GmailStatus = { state: 'running', since: null, last_ok_at: '2030-01-10T11:58:00Z',
  last_poll_at: '2030-01-10T11:58:00Z', failures: 0, reason_code: null, reason: null }

afterEach(cleanup)

describe('Gmail status', () => {
  it('says nothing loud while the inbox is read', () => {
    render(<><GmailBanner status={base} now={NOW} /><GmailChip status={base} now={NOW} /></>)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByText('Gmail: checked 2 min ago')).toBeTruthy()
    expect(gmailDown(base)).toBe(false)
  })

  it('shows a red banner with the reason when Gmail stopped', () => {
    const s: GmailStatus = { ...base, state: 'stopped', last_ok_at: '2030-01-08T09:00:00Z',
      reason_code: 'sign_in_refused', reason: 'Google refused the Gmail sign-in. Reconnect Gmail.' }
    render(<><GmailBanner status={s} now={NOW} /><GmailChip status={s} now={NOW} /></>)
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toContain('Gmail stopped.')
    expect(alert.textContent).toContain('Reconnect Gmail.')
    expect(screen.getByText('Gmail: not reading')).toBeTruthy()
    expect(gmailDown(s)).toBe(true)
  })

  it('treats a failing inbox as down too', () => {
    const s: GmailStatus = { ...base, state: 'failing', reason: 'Gmail could not be reached. It will keep trying.' }
    render(<GmailBanner status={s} now={NOW} />)
    expect(screen.getByRole('alert').textContent).toContain('Gmail is having trouble.')
    expect(gmailDown(s)).toBe(true)
  })

  it('shows nothing when Gmail is not switched on', () => {
    const s: GmailStatus = { ...base, state: 'off', last_ok_at: null, last_poll_at: null }
    const { container } = render(<><GmailBanner status={s} /><GmailChip status={s} /></>)
    expect(container.textContent).toBe('')
    expect(gmailDown(null)).toBe(false)
  })

  it('writes times plainly', () => {
    expect(ago(null, NOW)).toBe('never')
    expect(ago('2030-01-10T11:59:50Z', NOW)).toBe('just now')
    expect(ago('2030-01-10T09:00:00Z', NOW)).toBe('3 h ago')
  })
})
