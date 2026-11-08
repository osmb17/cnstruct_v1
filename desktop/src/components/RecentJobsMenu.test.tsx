// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { HistoryEntry } from '../api'
import RecentJobsMenu from './RecentJobsMenu'

afterEach(cleanup)

const entry = (id: number, over: Partial<HistoryEntry> = {}): HistoryEntry => ({
  id, created_at: '2026-10-12 09:00', template: 'Circular Cage', project: `Project ${id}`,
  job_number: String(4520 + id), detailer: '', mark_count: 1, total_bars: 1, total_weight_lb: 1, ...over,
})

function setup(current: number | null = 1) {
  const props = { onOpenMenu: vi.fn(), onOpenJob: vi.fn(), onAllJobs: vi.fn() }
  render(<RecentJobsMenu currentId={current} {...props} jobs={[
    { entry: entry(1), touchedAt: Date.now() - 5 * 60_000 },
    { entry: entry(2, { project: '', job_number: '' }), touchedAt: null },
  ]} />)
  fireEvent.click(screen.getByRole('button', { name: /recent/i }))
  return props
}

describe('RecentJobsMenu', () => {
  it('lists jobs with name, job number and last-opened time; marks the open job', () => {
    const props = setup()
    expect(props.onOpenMenu).toHaveBeenCalledTimes(1)
    const items = screen.getAllByRole('menuitem')
    expect(items).toHaveLength(3)
    expect(items[0].textContent).toContain('Project 1')
    expect(items[0].textContent).toContain('Job 4521')
    expect(items[0].textContent).toContain('5 min ago')
    expect(items[0].getAttribute('aria-current')).toBe('true')
    expect((items[0] as HTMLButtonElement).disabled).toBe(true)
    // no project / job #: falls back to the structure name and the saved date
    expect(items[1].textContent).toContain('Circular Cage')
    expect(items[1].textContent).toContain('saved Oct 12')
    expect(items[1].textContent).not.toContain('Job ')
  })

  it('opens a job and closes; "All saved jobs…" opens the full list', () => {
    const props = setup()
    fireEvent.click(screen.getAllByRole('menuitem')[1])
    expect(props.onOpenJob).toHaveBeenCalledWith(2)
    expect(screen.queryByRole('menu')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /recent/i }))
    fireEvent.click(screen.getByRole('menuitem', { name: /all saved jobs/i }))
    expect(props.onAllJobs).toHaveBeenCalledTimes(1)
  })

  it('closes on Escape and on an outside click', () => {
    setup()
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'Escape' })
    expect(screen.queryByRole('menu')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /recent/i }))
    fireEvent.mouseDown(document.body)
    expect(screen.queryByRole('menu')).toBeNull()
  })

  it('shows an empty state', () => {
    render(<RecentJobsMenu jobs={[]} currentId={null} onOpenMenu={vi.fn()} onOpenJob={vi.fn()} onAllJobs={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: /recent/i }))
    expect(screen.getByText(/no saved jobs yet/i)).toBeTruthy()
  })

  it('numbers two instances of one structure in one job, and only those', () => {
    const job = { project: 'Ventura Blvd Storm Drain', job_number: 'VSD-2611' }
    render(<RecentJobsMenu currentId={null} onOpenMenu={vi.fn()} onOpenJob={vi.fn()} onAllJobs={vi.fn()} jobs={[
      { entry: entry(40, { ...job, template: 'G2 Inlet' }), touchedAt: null },
      { entry: entry(39, { ...job, template: 'G2 Inlet' }), touchedAt: null },
      { entry: entry(41, { ...job, template: 'Straight Headwall' }), touchedAt: null },
      { entry: entry(7, { project: 'Other', job_number: 'VSD-2611', template: 'G2 Inlet' }), touchedAt: null },
    ]} />)
    fireEvent.click(screen.getByRole('button', { name: /recent/i }))
    const metas = screen.getAllByRole('menuitem').slice(0, 4).map(i => i.querySelector('.recent-job-meta')!.textContent)
    expect(metas[0]).toMatch(/^G2 Inlet · #40 · Job VSD-2611/)
    expect(metas[1]).toMatch(/^G2 Inlet · #39 · Job VSD-2611/)
    expect(metas[2]).toMatch(/^Straight Headwall · Job VSD-2611/)    // alone in its job: no number
    expect(metas[3]).toMatch(/^G2 Inlet · Job VSD-2611/)             // another project: not a repeat
  })
})
