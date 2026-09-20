import { expect, it } from 'vitest'
import { RereadOwnership } from './rereadOwnership'

it('B resolves before A; late A cannot write data or completion state', async () => {
  const guard = new RereadOwnership()
  const row = { qty: '12' }
  function start() {
    const owner = guard.begin(1)
    let resolve!: (value: string) => void
    const done = new Promise<string>(yes => { resolve = yes }).then(value => {
      if (owner.canWrite('qty')) row.qty = value
    })
    return { owner, resolve, done }
  }
  const a = start(), b = start()
  b.resolve('16')
  await b.done
  a.resolve('10')
  await a.done
  expect(row.qty).toBe('16')
  expect(a.owner.current()).toBe(false)
  expect(b.owner.current()).toBe(true)
})
it('manual edits after B starts beat B, while untouched fields remain writable', () => {
  const guard = new RereadOwnership()
  const a = guard.begin(1), b = guard.begin(1)
  guard.edit(1, 'qty')
  expect(a.canWrite('mark')).toBe(false)
  expect(b.canWrite('qty')).toBe(false)
  expect(b.canWrite('mark')).toBe(true)
})
it('dataset replacement and row removal invalidate ownership', () => {
  const guard = new RereadOwnership()
  const a = guard.begin(1)
  guard.remove(1)
  expect(a.current()).toBe(false)
  const b = guard.begin(2)
  guard.reset()
  expect(b.current()).toBe(false)
})
