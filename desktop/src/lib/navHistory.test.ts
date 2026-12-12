// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DEPTH_KEY, historyDepth } from './navHistory'

beforeEach(() => {
  // A fresh first step: depth 0 whatever earlier tests pushed.
  History.prototype.replaceState.call(window.history, null, '', '/')
})
afterEach(() => { vi.restoreAllMocks() })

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

describe('the Backspace key', () => {
  it('does not navigate', () => {
    const back = vi.spyOn(window.history, 'back').mockImplementation(() => {})
    window.history.pushState({}, '', '/?a=1')
    const e = new KeyboardEvent('keydown', { key: 'Backspace', bubbles: true, cancelable: true })
    document.body.dispatchEvent(e)
    expect(e.defaultPrevented).toBe(false)
    expect(back).not.toHaveBeenCalled()
  })
})
