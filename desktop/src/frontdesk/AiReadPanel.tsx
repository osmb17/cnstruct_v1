// AI reading of an RFQ's attachments: what each page says, which pages were
// NOT read, and the state of the read. Everything here is a suggestion for
// the estimator: quantities are per assembly, counts are separate, and
// nothing is multiplied, approved or sent from this panel.
import { useCallback, useEffect, useRef, useState } from 'react'
import { getAiRead, startAiRead } from './frontdeskApi'
import type { DocRef } from './docRef'
import type { AiReadEstimate, AiReadState, AiReadStatus, Order, PageReading } from './frontdeskApi'

const STATE_LABEL: Record<AiReadState, string> = {
  queued: 'Queued', reading: 'Reading', completed: 'Completed', needs_review: 'Needs review', failed: 'Failed',
}
const BUSY = new Set<AiReadState>(['queued', 'reading'])

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}
function money(n: number): string {
  return `$${n.toFixed(2)}`
}

export function ReadingCard({ r, onView }: { r: PageReading; onView?: (d: DocRef) => void }) {
  const who = r.parties.filter((p) => p.name)
  const proj = [r.project.name, r.project.number && `no. ${r.project.number}`, r.project.site].filter(Boolean)
  return (
    <article className="fd-ai-page" data-testid="fd-ai-page">
      <h5>
        {r.attachment} · page {r.page} of {r.pages}
        <span className="fd-ai-tag">AI reading, unverified</span>
        {r.reduced_resolution && (
          <span className="fd-ai-tag fd-ai-warn" title="The AI saw this large sheet scaled down">
            Large sheet{r.sheet_in ? ` ${r.sheet_in[0]} x ${r.sheet_in[1]} in` : ''}: small text may be missed
          </span>
        )}
        {onView && (
          <button type="button" className="fd-view" aria-label={`View ${r.attachment} page ${r.page}`}
            onClick={() => onView({ index: r.attachment_index, filename: r.attachment, page: r.page })}>View page</button>
        )}
      </h5>
      {r.summary && <p className="fd-ai-summary">{r.summary}</p>}
      {/* The page that states how many to make opens by itself; a reference
          sheet (no count) stays folded so it does not bury the request. */}
      <details className="fd-ai-more" open={r.assemblies.some((a) => a.count != null)}>
      <summary>{r.assemblies.length} detail{r.assemblies.length === 1 ? '' : 's'} on this page
        {r.unreadable.length + r.conflicts.length > 0 ? ` · ${r.unreadable.length + r.conflicts.length} to double-check` : ''}</summary>
      {who.length > 0 && (
        <p><b>Names on the page:</b> {who.map((p) => `${p.role}: ${p.name}${p.phone ? ` (${p.phone})` : ''}`).join('; ')}</p>
      )}
      {proj.length > 0 && <p><b>Project:</b> {proj.join(', ')}</p>}
      {r.assemblies.map((a, i) => (
        <div key={i} className="fd-ai-assembly">
          <p>
            <b>Asks for:</b> {a.count != null ? `${a.count} × ` : 'count not stated: '}{a.name ?? 'assembly'}
            {a.count_evidence && <span className="fd-hint"> (as written: “{a.count_evidence}”)</span>}
          </p>
          {a.reinforcement.length > 0 && (
            <>
              <p className="fd-ai-per">Per one {a.name ?? 'assembly'} (not multiplied):</p>
              <ul>
                {a.reinforcement.map((x, k) => (
                  <li key={k}>
                    {x.text}
                    {x.per !== 'assembly' && (
                      <span className="fd-ai-tag fd-ai-warn">
                        {x.per === 'job' ? 'for the whole job' : 'per assembly or whole job: unclear'}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
          {a.dimensions.length > 0 && (
            <p className="fd-hint">Dimensions as written: {a.dimensions.map((d) => `${d.label ?? ''} ${d.value}`.trim()).join('; ')}</p>
          )}
        </div>
      ))}
      {r.printed_totals.length > 0 && (
        <p><b>Totals printed on the page (not checked):</b> {r.printed_totals.map((t) => t.text).join('; ')}</p>
      )}
      {(r.delivery.method || r.delivery.address || r.delivery.date) && (
        <p><b>Delivery:</b> {[r.delivery.method, r.delivery.address, r.delivery.date].filter(Boolean).join(', ')}</p>
      )}
      {r.unreadable.length > 0 && (
        <p className="fd-ai-uncertain"><b>Could not read:</b> {r.unreadable.map((u) => u.what + (u.where ? ` (${u.where})` : '')).join('; ')}</p>
      )}
      {r.conflicts.length > 0 && (
        <p className="fd-ai-uncertain"><b>Conflicts on the page:</b> {r.conflicts.map((c) => c.text).join(' ')}</p>
      )}
      </details>
    </article>
  )
}

export default function AiReadPanel({ order, onChanged, onView }: { order: Order; onChanged: () => void; onView?: (d: DocRef) => void }) {
  const oid = order.order_id
  const [st, setSt] = useState<AiReadStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [confirm, setConfirm] = useState<{ est: AiReadEstimate; force: boolean; pages?: Record<string, number[]> } | null>(null)
  const [picked, setPicked] = useState<Record<string, boolean>>({})
  const [busy, setBusy] = useState(false)
  const wasBusy = useRef(false)

  const load = useCallback(async () => {
    try { setSt(await getAiRead(oid)) } catch (e) { setError(errText(e)) }
  }, [oid])
  // The parent keys this panel by order id, so a new draft starts from a clean panel.
  useEffect(() => {
    let live = true
    getAiRead(oid).then((v) => { if (live) setSt(v) }).catch((e) => { if (live) setError(errText(e)) })
    return () => { live = false }
  }, [oid])

  const state = st?.job?.status ?? null
  const running = state != null && BUSY.has(state)
  // While a read is queued or running, look again every few seconds; when it
  // finishes, reload the draft so the new readings and flags show.
  useEffect(() => {
    if (running) {
      wasBusy.current = true
      const t = setTimeout(() => void load(), 4000)
      return () => clearTimeout(t)
    }
    if (wasBusy.current) { wasBusy.current = false; onChanged() }
  }, [running, st, load, onChanged])

  const readings = order.draft.attachment_readings ?? []
  const ai = order.draft.ai_read ?? {}
  const notRead = ai.pages_not_read ?? []
  const pdfs = order.draft.source.attachments.filter((a) =>
    (a.content_type ?? '').toLowerCase() === 'application/pdf' || (a.filename ?? '').toLowerCase().endsWith('.pdf'))
  if (pdfs.length === 0) return null

  async function ask(force: boolean, pages?: Record<string, number[]>) {
    setError(null)
    try {
      const s = await getAiRead(oid, force)
      const n = pages ? Object.values(pages).reduce((a, v) => a + v.length, 0) : s.estimate.pages_to_read
      const perPage = s.estimate.pages_to_read > 0 ? s.estimate.estimated_cost_usd / s.estimate.pages_to_read : 0.1
      setConfirm({ est: pages ? { ...s.estimate, pages_to_read: n, estimated_cost_usd: n * (perPage || 0.1) } : s.estimate, force, pages })
    } catch (e) { setError(errText(e)) }
  }
  async function go() {
    if (!confirm || busy) return
    setBusy(true); setError(null)
    try {
      await startAiRead(oid, { force: confirm.force, pages: confirm.pages })
      setConfirm(null); setPicked({})
      await load()
    } catch (e) { setError(errText(e)) } finally { setBusy(false) }
  }
  const selection: Record<string, number[]> = {}
  for (const [k, on] of Object.entries(picked)) {
    if (!on) continue
    const [idx, pg] = k.split(':')
    ;(selection[idx] ??= []).push(Number(pg))
  }
  const nPicked = Object.values(selection).reduce((a, v) => a + v.length, 0)

  return (
    <section className="fd-card fd-ai" aria-label="AI reading">
      <h4>
        What the attachments say
        <span className={`fd-ai-state fd-ai-${state ?? 'none'}`} data-testid="fd-ai-state">
          {state ? STATE_LABEL[state] : (st && !st.enabled ? 'AI reading is off' : 'Not read yet')}
        </span>
      </h4>
      <p className="fd-hint">
        Read by AI from the PDF pages. Suggestions only: check each against the original. Quantities are per
        assembly and are never multiplied by the number of assemblies here.
      </p>
      {running && <p className="fd-ai-progress">{state === 'queued' ? 'Waiting to start…' : 'Reading the pages…'} This updates on its own.</p>}
      {st?.job?.note && !running && <p className="fd-ai-note"><b>{state === 'failed' ? 'Why it failed' : 'Why it needs review'}:</b> {st.job.note}</p>}
      {ai.pages_read && (
        <p className="fd-ai-count" data-testid="fd-ai-count">
          {ai.pages_read.length} page(s) read{ai.max_pages ? ` (limit ${ai.max_pages} per request)` : ''}
          {notRead.length > 0 ? ' · some pages were NOT read (listed below)' : ' · no pages left unread'}
          {typeof ai.cost_usd === 'number' ? ` · cost ${money(ai.cost_usd)}` : ''}
        </p>
      )}
      {notRead.length > 0 && (
        <div className="fd-ai-unread" data-testid="fd-ai-unread">
          <b>Not read by the AI:</b>
          {notRead.map((s, i) => (
            <div key={i}>
              <span>{s.filename} ({s.reason}):</span>
              {s.pages.map((pg) => typeof pg === 'number' ? (
                <label key={pg} className="fd-ai-pick">
                  <input type="checkbox" checked={!!picked[`${s.attachment_index}:${pg}`]}
                    onChange={(e) => setPicked((p) => ({ ...p, [`${s.attachment_index}:${pg}`]: e.target.checked }))} />
                  page {pg}
                </label>
              ) : <span key={String(pg)} className="fd-hint"> pages {pg}</span>)}
            </div>
          ))}
          <button type="button" className="fd-primary" disabled={nPicked === 0 || running || !st?.enabled}
            onClick={() => void ask(false, selection)}>
            Read selected pages{nPicked ? ` (${nPicked})` : ''}
          </button>
        </div>
      )}
      {(ai.failed_pages ?? []).map((f) => (
        <p key={`${f.attachment_index}:${f.page}`} className="fd-ai-uncertain">
          {f.filename} page {f.page} could not be read. Use Read again to retry.
        </p>
      ))}
      {readings.map((r) => <ReadingCard key={`${r.attachment_index}:${r.page}`} r={r} onView={onView} />)}
      {st?.enabled && !running && !confirm && (
        <div className="fd-ai-actions">
          <button type="button" className="fd-primary" onClick={() => void ask(readings.length > 0)}>
            {readings.length > 0 ? 'Read again' : 'Read attachments'}
          </button>
        </div>
      )}
      {confirm && (
        <div className="fd-ai-confirm" role="dialog" aria-label="Confirm AI read">
          <p>
            This sends <b>{confirm.est.pages_to_read} page(s)</b> to the AI. Estimated cost{' '}
            <b>{money(confirm.est.estimated_cost_usd)}</b>. Today: {money(confirm.est.budget.spent_today_usd)} of{' '}
            {money(confirm.est.budget.daily_usd)} used.
          </p>
          {confirm.est.pages_to_read > confirm.est.budget.pages_affordable && (
            <p className="fd-ai-uncertain">Today's budget covers {confirm.est.budget.pages_affordable} of these pages; the rest will stay unread.</p>
          )}
          <button type="button" className="fd-primary" disabled={busy || confirm.est.pages_to_read === 0} onClick={() => void go()}>
            {busy ? 'Starting…' : 'Confirm and read'}
          </button>
          <button type="button" className="fd-link" onClick={() => setConfirm(null)}>Cancel</button>
        </div>
      )}
      {error && <p className="fd-error" role="alert">{error}</p>}
    </section>
  )
}
