// Helpers for Send to PRO Takeoff (kept out of the component file).
const JOB_ID = /^[A-Za-z0-9_-]{1,128}$/

/** The PRO workspace opened on this job (App reads `?cnMode=pro&job=`). */
export function proJobHref(jobId: string): string | null {
  if (!JOB_ID.test(jobId)) return null
  const url = new URL('/', window.location.origin)
  url.searchParams.set('cnMode', 'pro')
  url.searchParams.set('job', jobId)
  return url.pathname + url.search
}

export function isPdf(a: { filename: string | null; content_type: string | null }): boolean {
  return (a.content_type ?? '').toLowerCase() === 'application/pdf'
    || (a.filename ?? '').toLowerCase().endsWith('.pdf')
}

/** PRO job states that are still moving (worth re-reading). */
export const PRO_BUSY = new Set(['queued', 'processing'])
