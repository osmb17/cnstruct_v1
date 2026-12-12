import { describe, expect, it, vi } from 'vitest'
import { toolLaunchers } from './toolLaunchers'

const open = { frontDesk: vi.fn() }
const labels = (isAdmin: boolean, isPhone: boolean) => toolLaunchers({ isAdmin, isPhone }, open).map((l) => l.label)

describe('who sees which restricted tool', () => {
  it('staff on desktop get Front Desk', () => { expect(labels(true, false)).toEqual(['Front Desk']) })
  it('a customer never gets a staff tool, on any screen', () => {
    expect(labels(false, false)).toEqual([])
    expect(labels(false, true)).toEqual([])
  })
  it('staff on a phone open it from the account menu, so the bar stays one row', () => { expect(labels(true, true)).toEqual([]) })
  it('Bar Entry is a staff tab on desktop, after Front Desk, and never a customer one', () => {
    const withBars = { frontDesk: vi.fn(), barEntry: vi.fn() }
    const names = (a: boolean, p: boolean) => toolLaunchers({ isAdmin: a, isPhone: p }, withBars).map((l) => l.label)
    expect(names(true, false)).toEqual(['Front Desk', 'Bar Entry'])
    expect(names(false, false)).toEqual([])
    expect(names(false, true)).toEqual([])
    toolLaunchers({ isAdmin: true, isPhone: false }, withBars)[1].onOpen()
    expect(withBars.barEntry).toHaveBeenCalledTimes(1)
    expect(toolLaunchers({ isAdmin: true, isPhone: false }, withBars, { barEntry: true })[1].active).toBe(true)
  })
  it('opens the tool it names', () => {
    toolLaunchers({ isAdmin: true, isPhone: false }, open)[0].onOpen()
    expect(open.frontDesk).toHaveBeenCalledTimes(1)
  })
  it('marks Front Desk as the open tool only while it is open', () => {
    const who = { isAdmin: true, isPhone: false }
    expect(toolLaunchers(who, open)[0].active).toBe(false)
    expect(toolLaunchers(who, open, { frontDesk: true })[0].active).toBe(true)
  })
})
