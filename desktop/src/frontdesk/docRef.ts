// Which attached document (and page) the in-app viewer should show.
export interface DocRef { index: number; filename: string | null; page?: number }

export function isPdf(a: { filename: string | null; content_type?: string | null }): boolean {
  return (a.content_type ?? '').toLowerCase() === 'application/pdf' || (a.filename ?? '').toLowerCase().endsWith('.pdf')
}
