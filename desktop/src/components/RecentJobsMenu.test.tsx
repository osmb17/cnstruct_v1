// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { HistoryEntry } from '../api'
import type { ProJob } from '../proApi'
import type { JobSummary } from '../freestyle/freestyleApi'
import type { ProJobsState } from './ProJobsTray'
import RecentJobsMenu from './RecentJobsMenu'

const fs = vi.hoisted(() => ({ listJobs: vi.fn() }))
vi.mock('../freestyle/freestyleApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../freestyle/freestyleApi')>()), listJobs: fs.listJobs,
}))

beforeEach(() => { fs.listJobs.mockResolvedValue([]); window.history.replaceState(null, '', '/') })
afterEach(() => { cleanup(); vi.clearAllMocks() })

const NOW = Date.now()
const iso = (minAgo: number) => new Date(NOW - minAgo * 60_000).toISOString()
const entry = (id: number, over: Partial<HistoryEntry> = {}): HistoryEntry => ({
  id, created_at: '2026-10-12 09:00', template: 'Circular Cage', project: `Project ${id}`,
  job_number: String(4520 + id), detailer: '', mark_count: 1, total_bars: 1, total_weight_lb: 1, ...over,
})
const proJob = (id: string, status: string, minAgo: number, over: Partial<ProJob> = {}): ProJob => ({
  job_id: id, status, filename: `${id}.pdf`, updated_at: iso(minAgo), page_count: 3, ...over,
})
const barlist = (id: string, minAgo: number, over: Partial<JobSummary> = {}): JobSummary => ({
  id, title: `Barlist ${id}`, customer: 'Sample Contractor', job_number: 'B-10', status: 'draft',
  version: 1, updated_at: iso(minAgo), updated_by: '', bars: 6, ...over,
})
const proState = (jobs: ProJob[], progress: ProJobsState['progress'] = {}): ProJobsState => ({
  jobs, progress, running: jobs.filter((j) => j.status === 'queued' || j.status === 'processing'),
  toasts: [], refresh: vi.fn(), dismiss: vi.fn(),
})
const openMenu = () => fireEvent.click(screen.getByRole('button', { name: /recent/i }))
const rows = () => screen.getAllByRole('menuitem').filter((i) => i.classList.contains('recent-job'))
const meta = (el: HTMLElement) => el.querySelector('.recent-job-meta')!.textContent

function setup(current: number | null = 1) {
  const props = { onOpenMenu: vi.fn(), onOpenJob: vi.fn(), onAllJobs: vi.fn() }
  render(<RecentJobsMenu currentId={current} {...props} jobs={[
    { entry: entry(1), touchedAt: NOW - 5 * 60_000 },
    { entry: entry(2, { project: '', job_number: '' }), touchedAt: null },
  ]} />)
  openMenu()
  return props
}

describe('RecentJobsMenu', () => {
  it('lists jobs with name, tool, job number and time; marks the open job', () => {
    const props = setup()
    expect(props.onOpenMenu).toHaveBeenCalledTimes(1)
    const items = screen.getAllByRole('menuitem')
    expect(items).toHaveLength(3)
    expect(items[0].textContent).toContain('Project 1')
    expect(meta(items[0])).toBe('Standards · Circular Cage · Job 4521 · 5 min ago')
    expect(items[0].querySelector('.recent-job-status')!.textContent).toBe('Open')
    expect(items[0].getAttribute('aria-current')).toBe('true')
    expect((items[0] as HTMLButtonElement).disabled).toBe(true)
    // no project / job #: the structure is the name, and the saved date is the time
    expect(items[1].querySelector('.recent-job-name')!.textContent).toBe('Circular Cage')
    expect(meta(items[1])).toBe('Standards · Oct 12')
  })

  it('opens a job and closes; the last row, "⋯ All history", opens the full page', () => {
    const props = setup()
    fireEvent.click(screen.getAllByRole('menuitem')[1])
    expect(props.onOpenJob).toHaveBeenCalledWith(2)
    expect(screen.queryByRole('menu')).toBeNull()
    openMenu()
    const items = screen.getAllByRole('menuitem')
    expect(items[items.length - 1].textContent).toBe('⋯ All history')
    expect(screen.queryByText(/All saved jobs|All barlists/)).toBeNull()
    fireEvent.click(items[items.length - 1])
    expect(props.onAllJobs).toHaveBeenCalledTimes(1)
  })

  it('closes on Escape and on an outside click; arrow keys move through the rows', () => {
    setup(null)
    const items = screen.getAllByRole('menuitem')
    items[0].focus()
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'ArrowDown' })
    expect(document.activeElement).toBe(items[1])
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'ArrowUp' })
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'ArrowUp' })
    expect(document.activeElement).toBe(items[items.length - 1])
    fireEvent.keyDown(screen.getByRole('menu'), { key: 'Escape' })
    expect(screen.queryByRole('menu')).toBeNull()
    openMenu()
    fireEvent.mouseDown(document.body)
    expect(screen.queryByRole('menu')).toBeNull()
  })

  it('shows an empty state, and still offers the full page', () => {
    render(<RecentJobsMenu jobs={[]} currentId={null} onOpenMenu={vi.fn()} onOpenJob={vi.fn()} onAllJobs={vi.fn()} />)
    openMenu()
    expect(screen.getByText(/nothing yet/i)).toBeTruthy()
    expect(screen.getByRole('menuitem', { name: /All history/ })).toBeTruthy()
  })

  it('numbers two instances of one structure in one job, and only those', () => {
    const job = { project: 'Sample Storm Drain', job_number: 'SD-100' }
    render(<RecentJobsMenu currentId={null} onOpenMenu={vi.fn()} onOpenJob={vi.fn()} onAllJobs={vi.fn()} jobs={[
      { entry: entry(40, { ...job, template: 'G2 Inlet' }), touchedAt: null },
      { entry: entry(39, { ...job, template: 'G2 Inlet' }), touchedAt: null },
      { entry: entry(41, { ...job, template: 'Straight Headwall' }), touchedAt: null },
      { entry: entry(7, { project: 'Other', job_number: 'SD-100', template: 'G2 Inlet' }), touchedAt: null },
    ]} />)
    openMenu()
    const metas = rows().map(meta)
    expect(metas[0]).toMatch(/^Standards · G2 Inlet · #40 · Job SD-100/)
    expect(metas[1]).toMatch(/^Standards · G2 Inlet · #39 · Job SD-100/)
    expect(metas[2]).toMatch(/^Standards · Straight Headwall · Job SD-100/)    // alone in its job: no number
    expect(metas[3]).toMatch(/^Standards · G2 Inlet · Job SD-100/)             // another project: not a repeat
  })

  describe('one list across the tools', () => {
    const jobs = [
      { entry: entry(1), touchedAt: NOW - 50 * 60_000 },
      { entry: entry(2), touchedAt: NOW - 10 * 60_000 },
      { entry: entry(3), touchedAt: null },                          // saved Oct 12: the oldest
    ]
    async function mixed(pro: ProJob[], lists: JobSummary[], progress: ProJobsState['progress'] = {}) {
      fs.listJobs.mockResolvedValue(lists)
      const handlers = { onOpenJob: vi.fn(), onAllJobs: vi.fn(), takeoffOpen: vi.fn(), barOpen: vi.fn() }
      render(<RecentJobsMenu currentId={null} onOpenMenu={vi.fn()} onOpenJob={handlers.onOpenJob} onAllJobs={handlers.onAllJobs}
        jobs={jobs} unfinished={2}
        takeoff={{ state: proState(pro, progress), takeoffVisible: false, onOpen: handlers.takeoffOpen }}
        barEntry={{ onOpen: handlers.barOpen }} />)
      openMenu()
      if (lists.length) await screen.findByText(lists[0].title)
      return handlers
    }

    it('shows the five most recent, newest first, whatever tool they came from', async () => {
      await mixed([proJob('Plans-A', 'completed', 20), proJob('Plans-B', 'rendered', 400)],
        [barlist('fs_1', 5), barlist('fs_2', 30, { status: 'approved' })])
      expect(rows().map((r) => r.querySelector('.recent-job-name')!.textContent)).toEqual([
        'Barlist fs_1', 'Project 2', 'Plans-A.pdf', 'Barlist fs_2', 'Project 1'])
      expect(rows().map(meta)).toEqual([
        'Bar Entry · Sample Contractor · Job B-10 · 6 bars · 5 min ago',
        'Standards · Circular Cage · Job 4522 · 10 min ago',
        'Takeoff · 3 pages · 20 min ago',
        'Bar Entry · Sample Contractor · Job B-10 · 6 bars · 30 min ago',
        'Standards · Circular Cage · Job 4521 · 50 min ago',
      ])
    })

    it('gives every row the same shape: no section headings, no per-tool classes', async () => {
      await mixed([proJob('Plans-A', 'completed', 20)], [barlist('fs_1', 5)])
      expect(document.querySelector('.job-history-head')).toBeNull()
      for (const r of rows()) {
        expect(r.className).toBe('recent-job')
        expect(Array.from(r.children).map((c) => c.className).filter((c) => c !== 'recent-job-status'))
          .toEqual(['recent-job-name', 'recent-job-meta'])
      }
      // One shared status style, whatever the tool.
      expect(Array.from(document.querySelectorAll('.recent-job-status')).map((s) => [s.className, s.textContent]))
        .toEqual([['recent-job-status', 'Draft'], ['recent-job-status', 'Barlist ready']])
    })

    it('always shows a running Takeoff job, with its progress bar and the count on the clock', async () => {
      // Six newer rows would push the running job (updated a day ago) out of a plain top five.
      const many = [1, 2, 3, 4, 5, 6].map((n) => barlist(`fs_${n}`, n))
      await mixed([proJob('Plans-Run', 'processing', 1500)], many, { 'Plans-Run': { pct: 40, message: 'Reading sheet 2 of 5' } as never })
      const list = rows()
      expect(list).toHaveLength(5)
      const run = list.find((r) => r.textContent!.includes('Plans-Run.pdf'))!
      expect(meta(run)).toMatch(/^Takeoff · Reading sheet 2 of 5 · /)
      expect(run.querySelector('.recent-job-status')!.textContent).toBe('Running')
      expect((run.querySelector('.pro-job-bar > span') as HTMLElement).style.width).toBe('40%')
      expect(document.querySelector('.pro-jobs-count')!.textContent).toBe('1')
    })

    it('opens each row with its own tool', async () => {
      const h = await mixed([proJob('Plans-A', 'completed', 20)], [barlist('fs_1', 5)])
      fireEvent.click(screen.getByRole('menuitem', { name: /Barlist fs_1/ }))
      expect(h.barOpen).toHaveBeenCalledWith('fs_1')
      openMenu()
      fireEvent.click(await screen.findByRole('menuitem', { name: /Plans-A\.pdf/ }))
      expect(h.takeoffOpen).toHaveBeenCalledWith('Plans-A')
      openMenu()
      fireEvent.click(await screen.findByRole('menuitem', { name: /Project 2/ }))
      expect(h.onOpenJob).toHaveBeenCalledWith(2)
    })

    it('keeps "not finished" as one line that opens the History page', async () => {
      const h = await mixed([], [])
      const line = screen.getByRole('menuitem', { name: '2 not finished' })
      fireEvent.click(line)
      expect(h.onAllJobs).toHaveBeenCalledTimes(1)
    })

    it('lists Bar Entry and Takeoff only when the user has them', async () => {
      fs.listJobs.mockResolvedValue([barlist('fs_1', 5)])
      render(<RecentJobsMenu currentId={null} onOpenMenu={vi.fn()} onOpenJob={vi.fn()} onAllJobs={vi.fn()} jobs={jobs} />)
      openMenu()
      await waitFor(() => expect(rows()).toHaveLength(3))
      expect(fs.listJobs).not.toHaveBeenCalled()
      expect(rows().every((r) => meta(r)!.startsWith('Standards'))).toBe(true)
    })
  })
})
