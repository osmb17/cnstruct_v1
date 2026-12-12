// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import TakeoffDrawingPanel from './TakeoffDrawingPanel'

const props = { src: 'https://pro.example/api/v1/jobs/j1/pages/2', name: 'Drilled pier', page: 2 }

afterEach(cleanup)

describe('TakeoffDrawingPanel', () => {
  it('shows the drawing page the cage was read from', () => {
    render(<TakeoffDrawingPanel {...props} onClose={() => {}} />)
    const img = screen.getByRole('img') as HTMLImageElement
    expect(img.src).toBe(props.src)
    expect(screen.getByText(/Drilled pier \(page 2\)/)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Full size' }).getAttribute('href')).toBe(props.src)
  })

  it('zooms, hides and closes', () => {
    const onClose = vi.fn()
    render(<TakeoffDrawingPanel {...props} onClose={onClose} />)
    fireEvent.click(screen.getByRole('button', { name: '3x' }))
    expect((screen.getByRole('img') as HTMLImageElement).style.width).toBe('300%')
    fireEvent.click(screen.getByRole('button', { name: 'Hide' }))
    expect(screen.queryByRole('img')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Close drawing' }))
    expect(onClose).toHaveBeenCalled()
  })

  it('says so when the page will not load', () => {
    render(<TakeoffDrawingPanel {...props} onClose={() => {}} />)
    fireEvent.error(screen.getByRole('img'))
    expect(screen.getByText(/could not be loaded/)).toBeTruthy()
  })
})
