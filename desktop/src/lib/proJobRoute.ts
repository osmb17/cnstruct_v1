// The open PRO job lives in the URL so a browser refresh (or a shared link)
// can reopen it: `?job=<id>&proPage=<n>&proRow=<i>`.
//
// The URL only says WHICH job to ask for. Whether the signed-in user may see
// it is decided by the PRO API on every request (owner check → 404 for any
// other account), so a link copied between users reopens nothing.
// Row selection is navigation only: restoring it never confirms, accepts or
// edits a bar.

export interface ProJobRoute {
  job: string
  page?: number
  row?: number
}

// PRO job ids are server-generated tokens; anything else in the URL is ignored
// rather than sent to the API.
const JOB_ID = /^[A-Za-z0-9_-]{1,128}$/

function positiveInt(v: string | null, min: number): number | undefined {
  if (v === null || !/^\d{1,6}$/.test(v)) return undefined
  const n = Number(v)
  return n >= min ? n : undefined
}

export function readProJobRoute(url: URL): ProJobRoute | null {
  const job = url.searchParams.get('job')
  if (!job || !JOB_ID.test(job)) return null
  const route: ProJobRoute = { job }
  const page = positiveInt(url.searchParams.get('proPage'), 1)
  const row = positiveInt(url.searchParams.get('proRow'), 0)
  if (page !== undefined) route.page = page
  if (row !== undefined) route.row = row
  return route
}

/** Record (or with null, clear) the open job in the current history entry.
 *  Replace, never push: opening a job or moving between sheets is not a
 *  Back-button step, and the workspace route (cnMode, …) is left as it is. */
export function writeProJobRoute(route: ProJobRoute | null) {
  // Public entry points belong to main.tsx, never to workspace navigation.
  if (/^\/(order|ar)\//.test(window.location.pathname)) return
  const url = new URL(window.location.href)
  for (const key of ['job', 'proPage', 'proRow']) url.searchParams.delete(key)
  if (route && JOB_ID.test(route.job)) {
    url.searchParams.set('job', route.job)
    if (route.page !== undefined && route.page >= 1) url.searchParams.set('proPage', String(route.page))
    if (route.row !== undefined && route.row >= 0) url.searchParams.set('proRow', String(route.row))
  }
  const target = url.pathname + url.search + url.hash
  if (target !== window.location.pathname + window.location.search + window.location.hash) {
    window.history.replaceState(window.history.state, '', target)
  }
}
