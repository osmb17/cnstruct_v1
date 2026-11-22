// @vitest-environment jsdom
// The in-app document viewer only ever shows a real PDF, from a local blob.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../proApi', () => ({
  PRO_BASE: 'http://pro.test',
  ProApiError: class extends Error { status = 0 },
  proErrorText: async () => 'refused',
  proHeaders: async () => ({ Authorization: 'Bearer t' }),
}))

import PdfViewer from './PdfViewer'
import { isPdf } from './docRef'

const bytes = (s: string) => new TextEncoder().encode(s).buffer
const respond = (body: string) => vi.fn(async () => ({ ok: true, arrayBuffer: async () => bytes(body) }) as unknown as Response)

describe('PdfViewer', () => {
  beforeEach(() => {
    URL.createObjectURL = vi.fn((b: Blob) => `blob:test/${b.type}`)
    URL.revokeObjectURL = vi.fn()
  })
  afterEach(() => { cleanup(); vi.restoreAllMocks() })

  it('shows a real PDF at the requested page, from a blob typed application/pdf', async () => {
    vi.stubGlobal('fetch', respond('%PDF-1.7 synthetic'))
    const { unmount } = render(<PdfViewer orderId="fd_1" doc={{ index: 2, filename: 'cage.pdf', page: 3 }} onClose={() => {}} />)
    const frame = await waitFor(() => { const f = document.querySelector('iframe'); if (!f) throw new Error('no frame yet'); return f })
    expect(frame.getAttribute('src')).toBe('blob:test/application/pdf#page=3&view=FitH')
    expect((fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][0]).toBe('http://pro.test/api/v1/admin/frontdesk/orders/fd_1/attachments/2')
    unmount()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test/application/pdf')
  })

  it('refuses a file that is not a PDF, whatever its name says', async () => {
    vi.stubGlobal('fetch', respond('<html><script>alert(1)</script></html>'))
    render(<PdfViewer orderId="fd_1" doc={{ index: 0, filename: 'plans.pdf' }} onClose={() => {}} />)
    expect((await screen.findByRole('alert')).textContent).toMatch(/not a PDF/)
    expect(document.querySelector('iframe')).toBeNull()
    expect(URL.createObjectURL).not.toHaveBeenCalled()
  })

  it('offers Mark up next to Download only when given onMarkup', async () => {
    vi.stubGlobal('fetch', respond('%PDF-1.7 synthetic'))
    const frameShown = () => waitFor(() => { if (!document.querySelector('iframe')) throw new Error('no frame yet') })
    const onMarkup = vi.fn()
    const { unmount } = render(<PdfViewer orderId="fd_1" doc={{ index: 2, filename: 'cage.pdf', page: 3 }}
      onClose={() => {}} onMarkup={onMarkup} />)
    await frameShown()
    const markup = screen.getByRole('button', { name: 'Mark up' })
    expect(screen.getByRole('button', { name: 'Download' }).nextElementSibling).toBe(markup)
    fireEvent.click(markup)
    expect(onMarkup).toHaveBeenCalledWith({ index: 2, filename: 'cage.pdf' })
    unmount()

    render(<PdfViewer orderId="fd_1" doc={{ index: 2, filename: 'cage.pdf' }} onClose={() => {}} />)
    await frameShown()
    expect(screen.queryByRole('button', { name: 'Mark up' })).toBeNull()
  })

  it('offers View only for PDFs', () => {
    expect(isPdf({ filename: 'S-201.PDF' })).toBe(true)
    expect(isPdf({ filename: 'photo.jpg', content_type: 'image/jpeg' })).toBe(false)
    expect(isPdf({ filename: null, content_type: 'application/pdf' })).toBe(true)
  })
})
