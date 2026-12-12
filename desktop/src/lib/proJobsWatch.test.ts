import { describe, expect, it } from 'vitest'
import { finishedSince, isRunning, nextPollMs, trayStatusLabel } from './proJobsWatch'
import type { ProJob } from '../proApi'

const j = (job_id: string, status: string): ProJob => ({ job_id, status, filename: `${job_id}.pdf` })

describe('finishedSince', () => {
  it('reports nothing on the first load, even for completed jobs', () => {
    expect(finishedSince(null, [j('a', 'completed'), j('b', 'failed')])).toEqual([])
  })

  it('reports a job seen running that is now completed or failed', () => {
    const prev = [j('a', 'processing'), j('b', 'queued'), j('c', 'completed')]
    const next = [j('a', 'completed'), j('b', 'failed'), j('c', 'completed')]
    expect(finishedSince(prev, next).map((f) => [f.job.job_id, f.outcome]))
      .toEqual([['a', 'completed'], ['b', 'failed']])
  })

  it('reports a render-only upload whose sheets became ready', () => {
    expect(finishedSince([j('a', 'queued')], [j('a', 'rendered')]))
      .toEqual([{ job: j('a', 'rendered'), outcome: 'rendered' }])
  })

  it('ignores completed jobs that are new to the list', () => {
    expect(finishedSince([j('a', 'processing')], [j('a', 'processing'), j('z', 'completed')])).toEqual([])
  })

  it('ignores a job still running', () => {
    expect(finishedSince([j('a', 'queued')], [j('a', 'processing')])).toEqual([])
  })
})

describe('polling cadence and labels', () => {
  it('polls fast only while something runs', () => {
    expect(nextPollMs([j('a', 'processing')])).toBe(5_000)
    expect(nextPollMs([j('a', 'completed')])).toBe(30_000)
    expect(nextPollMs(null)).toBe(30_000)
  })

  it('labels each status', () => {
    expect(isRunning(j('a', 'queued'))).toBe(true)
    expect(isRunning(j('a', 'rendered'))).toBe(false)
    expect(trayStatusLabel(j('a', 'completed'))).toBe('Barlist ready')
    expect(trayStatusLabel(j('a', 'processing'))).toBe('Running')
  })
})
