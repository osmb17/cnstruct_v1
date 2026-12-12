import { afterEach, describe, expect, it, vi } from 'vitest'
import { guardLeave, leaveCheckActive, setLeaveCheck } from './leaveGuard'

const flush = async () => { for (let i = 0; i < 5; i++) await Promise.resolve() }
let undo: (() => void) | null = null
afterEach(() => { undo?.(); undo = null })

describe('leave guard', () => {
  it('runs an exit at once when no PDF Studio is open', () => {
    const go = vi.fn()
    expect(leaveCheckActive()).toBe(false)
    guardLeave(go)
    expect(go).toHaveBeenCalledTimes(1)
  })

  it('waits for the open view, runs the exit only on yes, and asks once at a time', async () => {
    let answer: (ok: boolean) => void = () => {}
    const check = vi.fn(() => new Promise<boolean>((r) => { answer = r }))
    undo = setLeaveCheck(check)
    expect(leaveCheckActive()).toBe(true)
    const go = vi.fn()
    guardLeave(go)
    guardLeave(go)                                   // a second exit while asking: ignored
    expect(check).toHaveBeenCalledTimes(1)
    answer(false)
    await flush()
    expect(go).not.toHaveBeenCalled()
    guardLeave(go)
    answer(true)
    await flush()
    expect(go).toHaveBeenCalledTimes(1)
  })

  it('an exit inside an allowed exit is not asked again', async () => {
    const check = vi.fn(async () => true)
    undo = setLeaveCheck(check)
    const inner = vi.fn()
    guardLeave(() => { expect(leaveCheckActive()).toBe(false); guardLeave(inner) })
    await flush()
    expect(check).toHaveBeenCalledTimes(1)
    expect(inner).toHaveBeenCalledTimes(1)
  })

  it('only the registered check is removed', () => {
    const a = setLeaveCheck(async () => true)
    undo = setLeaveCheck(async () => true)
    a()
    expect(leaveCheckActive()).toBe(true)
  })
})
