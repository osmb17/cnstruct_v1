import { describe, expect, it } from 'vitest'
import { EMPTY_PROFILE } from '../api'
import { companyLabel } from './companyLabel'

describe('companyLabel', () => {
  it('shows the business name', () => {
    expect(companyLabel({ ...EMPTY_PROFILE, business_name: 'Vista Steel Company', detailer_name: 'D. Rios' }))
      .toBe('Vista Steel Company')
  })

  it("falls back to the person's own name when no business name is saved", () => {
    expect(companyLabel({ ...EMPTY_PROFILE, business_name: '   ', detailer_name: 'D. Rios' })).toBe('D. Rios')
  })

  it('shows nothing before the profile loads or when nothing is saved', () => {
    expect(companyLabel(EMPTY_PROFILE)).toBe('')
  })

  it('keeps the bar to one line', () => {
    expect(companyLabel({ ...EMPTY_PROFILE, business_name: ' Acme\n  Rebar\tInc ' })).toBe('Acme Rebar Inc')
  })

  it('tolerates a stored profile missing the fields', () => {
    expect(companyLabel({ business_name: null, detailer_name: undefined } as never)).toBe('')
  })
})
