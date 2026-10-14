// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import ProModelNotice from './ProModelNotice'

afterEach(() => cleanup())

describe('ProModelNotice (shown before a PDF is chosen)', () => {
  it('shows Claude Opus 5.5 as the extraction model by default', () => {
    render(<ProModelNotice model="claude-opus-5-5" />)
    expect(screen.getByTestId('pro-upload-model').textContent).toBe('Extraction model: Claude Opus 5.5')
  })

  it('makes the Sonnet testing override impossible to miss', () => {
    render(<ProModelNotice model="claude-sonnet-4-5-20250929" />)
    const el = screen.getByTestId('pro-upload-model')
    expect(el.className).toContain('alert warn')
    expect(el.textContent).toContain('Testing override')
    expect(el.textContent).toContain('Claude Sonnet 4.5')
    expect(el.textContent).toContain('?pro_model=default')
  })
})
