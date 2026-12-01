// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DEPTH_KEY, claimBackspace, historyDepth, installBackGuard } from './backGuard'

let uninstall: () => void
let back: ReturnType<typeof vi.spyOn>
const press = (target: EventTarget = document.body, init: KeyboardEventInit = {}) => {
  const e = new KeyboardEvent('keydown', { key: 'Backspace', bubbles: true, cancelable: true, ...init })
  target.dispatchEvent(e)
  return e
}
const hint = () => document.querySelector('.cn-back-hint')?.textContent ?? null

beforeEach(() => {
  vi.useFakeTimers()
  uninstall = installBackGuard()
  // A fresh first step: depth 0 whatever earlier tests pushed.
  History.prototype.replaceState.call(window.history, null, '', '/')
  back = vi.spyOn(window.history, 'back').mockImplementation(() => {})
})
afterEach(() => {
  uninstall()
  vi.restoreAllMocks()
  vi.useRealTimers()
  document.body.innerHTML = ''
})

describe('history depth', () => {
  it('counts pushes, keeps the depth on replace, and keeps every other state key', () => {
    expect(historyDepth()).toBe(0)
    window.history.pushState({ auth: 'keep' }, '', '/?a=1')
    expect(window.history.state).toEqual({ auth: 'keep', [DEPTH_KEY]: 1 })
    window.history.replaceState({ other: 1 }, '', '/?a=2')
    expect(window.history.state).toEqual({ other: 1, [DEPTH_KEY]: 1 })
    // A state copied onto a new step gets the new step's depth, not the old one.
    window.history.pushState(window.history.state, '', '/?a=3')
    expect(historyDepth()).toBe(2)
    window.history.pushState(null, '', '/?a=4')
    expect(window.history.state).toEqual({ [DEPTH_KEY]: 3 })
  })
})

describe('Backspace guard', () => {
  it('goes back one step when a CNSTRUCT step is behind', () => {
    window.history.pushState({}, '', '/?cnPanel=history')
    const e = press()
    expect(e.defaultPrevented).toBe(true)
    expect(back).toHaveBeenCalledTimes(1)
    expect(hint()).toBeNull()
  })

  it('at the first step it takes five presses to leave, with a hint on the first four', () => {
    for (const left of [4, 3, 2, 1]) {
      expect(press().defaultPrevented).toBe(true)
      expect(hint()).toBe(`Press Backspace ${left} more time${left === 1 ? '' : 's'} to leave CNSTRUCT`)
      expect(back).not.toHaveBeenCalled()
      vi.advanceTimersByTime(500)
    }
    press()
    expect(back).toHaveBeenCalledTimes(1)
    expect(hint()).toBeNull()
  })

  it('a pause of more than three seconds starts the count again, and the hint goes away', () => {
    press(); press(); press(); press()
    vi.advanceTimersByTime(3100)
    expect(hint()).toBeNull()
    press()
    expect(hint()).toBe('Press Backspace 4 more times to leave CNSTRUCT')
    expect(back).not.toHaveBeenCalled()
  })

  it('a held key counts once', () => {
    press()
    for (let i = 0; i < 10; i++) expect(press(document.body, { repeat: true }).defaultPrevented).toBe(true)
    expect(hint()).toBe('Press Backspace 4 more times to leave CNSTRUCT')
    expect(back).not.toHaveBeenCalled()
  })

  it('leaves text fields, modified keys and handled keys alone', () => {
    window.history.pushState({}, '', '/?x=1')
    const input = document.createElement('input')
    const area = document.createElement('textarea')
    const select = document.createElement('select')
    const rich = document.createElement('div')
    rich.contentEditable = 'true'
    document.body.append(input, area, select, rich)
    for (const el of [input, area, select, rich]) expect(press(el).defaultPrevented).toBe(false)
    expect(press(document.body, { ctrlKey: true }).defaultPrevented).toBe(false)
    expect(press(document.body, { metaKey: true }).defaultPrevented).toBe(false)
    const grid = document.createElement('div')
    grid.addEventListener('keydown', (e) => e.preventDefault())
    document.body.append(grid)
    press(grid)
    expect(back).not.toHaveBeenCalled()
  })

  it('a tool that claimed Backspace wins, until it gives the key back', () => {
    window.history.pushState({}, '', '/?x=1')
    const tool = vi.fn()
    const release = claimBackspace(tool)
    expect(press().defaultPrevented).toBe(true)
    expect(tool).toHaveBeenCalledTimes(1)
    expect(back).not.toHaveBeenCalled()
    release()
    press()
    expect(tool).toHaveBeenCalledTimes(1)
    expect(back).toHaveBeenCalledTimes(1)
  })

  it('a claim that passes (false) falls through to the guard', () => {
    const release = claimBackspace(() => false)
    press()
    expect(hint()).toBe('Press Backspace 4 more times to leave CNSTRUCT')
    release()
  })

  it('does nothing once removed', () => {
    uninstall()
    expect(press().defaultPrevented).toBe(false)
    expect(back).not.toHaveBeenCalled()
  })
})
