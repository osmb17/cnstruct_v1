import { expect, it } from 'vitest'
import { emptyDoc } from './barModel'
import { textWidth } from './barDrawing'
import { layoutDocument } from './layout'

// Owner 2026-11-25: a long job name printed over the "Job #" on the right.
it('a long job name is cut to its room, never under the Job #', () => {
  const doc = emptyDoc('2026-11-25')
  doc.job.job_name = 'Very long synthetic job name to see how the sheet header wraps when someone pastes a whole description in here'
  doc.job.job_number = 'T-1'
  const page = layoutDocument(doc).pages[0]
  const texts = page.filter((p): p is Extract<typeof p, { t: 'text' }> => p.t === 'text')
  const name = texts.find((p) => p.text.startsWith('Very long'))!
  const jobNo = texts.find((p) => p.text === 'Job # T-1')!
  expect(name.text.endsWith('...')).toBe(true)
  expect(name.x + textWidth(name.text, 14, true)).toBeLessThan(jobNo.x - textWidth('Job # T-1', 11))
})
