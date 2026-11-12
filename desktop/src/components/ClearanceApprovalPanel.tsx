import { useCallback, useEffect, useRef, useState } from 'react'
import {
  approveProClearance, getProClearanceApprovals, revokeProClearance, ProApiError,
} from '../proApi'
import type {
  ProClearanceDecision, ProClearanceDimension, ProClearanceField, ProClearanceItem, ProClearanceState,
} from '../proApi'

/**
 * PRO only. Engineering clearance approval for cage verticals / longitudinals
 * whose end clearance is not on the drawing (VistaProgram docs/CLEARANCE_APPROVAL.md).
 *
 * Rules this component keeps:
 *  - It never decides that a cut is approved. "Released" is shown only when the
 *    backend's own answer says `outcome.released`; there is no optimistic state.
 *  - It never sends who the reviewer is. The backend takes that from the session.
 *  - "Accept flagged" lives elsewhere and has nothing to do with this panel.
 *  - After every decision (and every refusal) the barlist is reloaded from the
 *    backend, so a stale row can never be left looking approved.
 */

const FIELD_NAME: Record<string, string> = { top_clear_in: 'Top clearance', bot_clear_in: 'Bottom clearance' }

const SOURCE_LABEL: Record<string, string> = {
  drawing: 'On the drawing',
  company_default: 'Company default, not on the drawing',
  unresolved: 'Unresolved',
  inferred: 'Inferred',
}

/**
 * `confirmedFor` is the calc_fingerprint of the cage the reviewer was looking at
 * when they ticked the confirmation. If a reload brings a different fingerprint
 * (the cage was recalculated), the box shows unticked and must be ticked again:
 * a confirmation never carries over to a calculation the reviewer has not seen.
 */
interface Draft { value: string; again: string; reason: string; confirmedFor: string | null; revokeReason: string }
const EMPTY: Draft = { value: '', again: '', reason: '', confirmedFor: null, revokeReason: '' }

function isConfirmed(d: Draft, it: ProClearanceItem): boolean {
  return d.confirmedFor !== null && d.confirmedFor === it.calc_fingerprint
}
interface Msg { kind: 'ok' | 'held' | 'error'; text: string }

function inches(v: number | string | null | undefined): string {
  return v === null || v === undefined || v === '' ? '—' : `${v}"`
}

function cageName(it: ProClearanceItem): string {
  return it.structure_ref || it.structure_label || 'Unnamed cage'
}

function newRequestId(): string {
  const c = globalThis.crypto
  return c && 'randomUUID' in c ? c.randomUUID() : `r-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function num(text: string): number | null {
  const t = text.trim()
  if (t === '') return null
  const n = Number(t)
  return Number.isFinite(n) ? n : null
}

/** What a history row means today, derived only from the backend's own state. */
function decisionStatus(d: ProClearanceDecision, state: ProClearanceState): string {
  if (d.action === 'revoke') return 'Withdrawal'
  const item = state.items.find((it) => it.structure_key === d.structure_key && it.family === d.family)
  const field = item?.clearances.find((c) => c.field === d.field)
  if (!field) return 'No longer applies'
  if (field.head_id !== d.id) return 'Replaced by a later decision'
  if (field.state === 'approved') return 'In force'
  if (field.state === 'superseded') return 'Superseded: the engineering inputs changed'
  return 'Not in force'
}

function fieldNote(c: ProClearanceDimension): string {
  if (!c.needs_approval) return c.verbatim || c.source_ref || ''
  if (c.state === 'approved') return `Approved ${inches(c.approved_value_in)} by ${c.decided_by} at ${c.decided_at}`
  if (c.state === 'superseded') return 'An earlier approval no longer applies: the engineering inputs changed'
  if (c.state === 'revoked') return `Approval withdrawn by ${c.decided_by} at ${c.decided_at}`
  return `Engine assumed ${inches(c.engine_default_in)}. Needs approval.`
}

export default function ClearanceApprovalPanel({
  jobId,
  rowsVersion,
  onRowsChanged,
}: {
  jobId: string
  /** Changes whenever the barlist was reloaded; the panel reloads with it. */
  rowsVersion: unknown
  /** Reload the barlist from the backend. Called after every decision or refusal. */
  onRowsChanged: () => Promise<unknown>
}) {
  const [state, setState] = useState<ProClearanceState | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const [messages, setMessages] = useState<Record<string, Msg>>({})
  const [busy, setBusy] = useState<string | null>(null)
  // One request id per pending decision, kept until the backend answers, so a
  // retry after a dropped connection can never record the decision twice.
  const requestIds = useRef<Record<string, string>>({})
  const seq = useRef(0)

  // Manual reload (Retry, and after a refusal). Event-driven, so it may await.
  const load = useCallback(async () => {
    const mine = ++seq.current
    try {
      const fresh = await getProClearanceApprovals(jobId)
      if (mine !== seq.current) return
      setState(fresh)
      setLoadError(null)
    } catch (e) {
      if (mine !== seq.current) return
      // Unknown state is shown as unknown, never as the last state we saw.
      setState(null)
      setLoadError((e as Error).message)
    }
  }, [jobId])

  // Load on mount and again whenever the barlist was reloaded. The parent mounts
  // this panel with key={jobId}, so another job never inherits drafts or messages.
  useEffect(() => {
    const mine = ++seq.current
    getProClearanceApprovals(jobId).then(
      (fresh) => { if (mine === seq.current) { setState(fresh); setLoadError(null) } },
      (e: unknown) => { if (mine === seq.current) { setState(null); setLoadError((e as Error).message) } },
    )
  }, [jobId, rowsVersion])

  if (loadError) {
    return (
      <section className="alert warn pro-clearance" aria-label="Engineering clearance approval">
        <strong>Clearance approvals could not be loaded.</strong>
        <div>{loadError} Cuts that depend on an assumed clearance stay withheld.</div>
        <button type="button" className="btn-source" onClick={() => void load()}>Retry</button>
      </section>
    )
  }
  if (!state || (state.items.length === 0 && state.history.length === 0)) return null

  const draftOf = (key: string): Draft => drafts[key] ?? EMPTY
  const edit = (key: string, patch: Partial<Draft>) =>
    setDrafts((d) => ({ ...d, [key]: { ...(d[key] ?? EMPTY), ...patch } }))
  const say = (key: string, msg: Msg) => setMessages((m) => ({ ...m, [key]: msg }))

  async function settle(key: string, run: () => Promise<ProClearanceState>, done: (s: ProClearanceState) => Msg) {
    setBusy(key)
    try {
      const fresh = await run()
      delete requestIds.current[key]
      setState(fresh)
      setDrafts((d) => ({ ...d, [key]: EMPTY }))
      // The backend state just changed: any earlier message describes a state that is gone.
      setMessages({ [key]: done(fresh) })
    } catch (e) {
      if (e instanceof ProApiError) {
        // The backend answered: this request is finished, whatever it said.
        delete requestIds.current[key]
        const stale = e.status === 409
        say(key, {
          kind: 'error',
          text: e.status === 403
            ? 'You are not authorized to approve engineering clearances. Nothing was recorded.'
            : stale
              ? `${e.message} Nothing was recorded. The latest state is shown below.`
              : `${e.message} Nothing was recorded.`,
        })
        // What the reviewer confirmed was the calculation on screen. If that changed,
        // the confirmation is gone with it: they look again and confirm again.
        if (stale) edit(key, { confirmedFor: null })
        if (stale || e.status === 403 || e.status === 404) await load()
      } else {
        say(key, {
          kind: 'error',
          text: 'The PRO backend could not be reached, so it is not known whether this was recorded. '
            + 'Submit again: the same decision is never recorded twice.',
        })
      }
    } finally {
      setBusy(null)
      // Always re-read the barlist: after a decision it changed, after a refusal
      // it must not be left showing anything this panel no longer believes.
      try { await onRowsChanged() } catch { /* the workspace shows its own error */ }
    }
  }

  function approve(it: ProClearanceItem, c: ProClearanceDimension) {
    const key = `${it.structure_key}|${it.family}|${c.field}`
    const d = draftOf(key)
    const name = (FIELD_NAME[c.field] ?? c.field).toLowerCase()
    const value = num(d.value)
    if (value === null) return say(key, { kind: 'error', text: `Enter the ${name} in inches.` })
    if (num(d.again) !== value) return say(key, { kind: 'error', text: 'Enter the same value twice to confirm it.' })
    if (d.reason.trim().length < 3) return say(key, { kind: 'error', text: 'Give the reason: where this value comes from.' })
    if (!isConfirmed(d, it)) {
      // Either never ticked, or ticked for a calculation that has since been replaced.
      const text = d.confirmedFor
        ? `Cage ${cageName(it)} was recalculated since you confirmed it. Check the values above and confirm again.`
        : `Confirm that this is for cage ${cageName(it)}.`
      edit(key, { confirmedFor: null })
      return say(key, { kind: 'error', text })
    }
    const request_id = (requestIds.current[key] ??= newRequestId())
    return settle(
      key,
      () => approveProClearance(jobId, {
        structure_key: it.structure_key, family: it.family, field: c.field as ProClearanceField,
        value_in: value, confirm_value_in: num(d.again), confirm_structure_ref: cageName(it),
        reason: d.reason.trim(), calc_fingerprint: it.calc_fingerprint,
        expected_head_id: c.head_id ?? null, request_id,
      }),
      (fresh) => {
        const now = fresh.items.find((x) => x.structure_key === it.structure_key && x.family === it.family)
        if (now?.outcome.released) {
          return { kind: 'ok', text: `Approval recorded. The backend released the cut: ${now.outcome.cut_length}.` }
        }
        const why = now?.outcome.blockers.join('; ') || 'the backend did not release it'
        return { kind: 'held', text: `Approval recorded. The cut is still withheld: ${why}.` }
      },
    )
  }

  function withdraw(it: ProClearanceItem, c: ProClearanceDimension) {
    const key = `${it.structure_key}|${it.family}|${c.field}`
    const d = draftOf(key)
    if (d.revokeReason.trim().length < 3) return say(key, { kind: 'error', text: 'Give the reason for withdrawing.' })
    const request_id = (requestIds.current[key] ??= newRequestId())
    return settle(
      key,
      () => revokeProClearance(jobId, {
        structure_key: it.structure_key, family: it.family, field: c.field as ProClearanceField,
        reason: d.revokeReason.trim(), expected_head_id: c.head_id ?? null, request_id,
      }),
      () => ({ kind: 'held', text: 'Approval withdrawn. The cut is withheld again.' }),
    )
  }

  const released = state.items.filter((it) => it.outcome.released).length
  const waiting = state.items.length - released

  return (
    <section className="alert warn pro-clearance" aria-label="Engineering clearance approval">
      <strong>
        {waiting > 0
          ? `${waiting} bar famil${waiting === 1 ? 'y is' : 'ies are'} withheld on an end clearance the drawing does not state`
          : 'End clearance approvals'}
      </strong>
      <div data-testid="clearance-reviewer">
        {state.can_approve
          ? `You can approve the actual clearance for each cage. Your sign-in (${state.reviewer?.id ?? 'verified user'}) and the time are recorded by the server.`
          : 'You can see what is withheld, but you are not authorized to approve engineering clearances.'}
        {' '}Accept flagged does not approve a clearance.
      </div>

      {state.items.map((it) => {
        const dims: Array<ProClearanceDimension & { label: string; isExtent?: boolean }> = [
          { ...it.extent, label: 'Cage extent', isExtent: true },
          ...it.clearances.map((c) => ({ ...c, label: FIELD_NAME[c.field] ?? c.field })),
        ]
        return (
          <div key={`${it.structure_key}|${it.family}`} className="pro-clearance-item" data-testid="clearance-item">
            <div>
              <strong>{cageName(it)}</strong>
              {it.structure_label && it.structure_label !== cageName(it) ? <span> · {it.structure_label}</span> : null}
              {it.page_number != null ? <span className="mono"> · p.{it.page_number}</span> : null}
            </div>
            <div>
              {it.family_label}:{' '}
              <span className="mono">{it.bar.quantity} × {it.bar.size}, mark {it.bar.mark}</span>
            </div>
            <div data-testid="clearance-status" className={it.outcome.released ? 'pro-clearance-released' : 'pro-clearance-held'}>
              {it.outcome.released
                ? `Cut released by the backend: ${it.outcome.cut_length}`
                : `Cut withheld. Estimate ${it.estimated_length ?? '—'} (estimate only, not for fabrication)`}
            </div>
            {!it.outcome.released && it.outcome.blockers.length > 0 && (
              <ul data-testid="clearance-blockers">
                {it.outcome.blockers.map((b, i) => <li key={i}>{b}</li>)}
              </ul>
            )}
            <table className="mono">
              <thead><tr><th>Dimension</th><th>Value</th><th>Source</th><th>Detail</th></tr></thead>
              <tbody>
                {dims.map((c) => (
                  <tr key={c.field} data-testid={`clearance-dim-${c.field}`}>
                    <td>{c.label}</td>
                    <td>{c.isExtent ? `${c.value ?? '—'} ft` : inches(c.value)}</td>
                    <td className={`pro-clearance-src-${c.source}`}>{SOURCE_LABEL[c.source] ?? c.source}</td>
                    <td>{fieldNote(c)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div>Drawing evidence: {it.evidence.text || 'none recorded on this row'}</div>
            {it.other_restrictions.length > 0 && (
              <div data-testid="clearance-other-restrictions">
                Also restricted: {it.other_restrictions.join(', ')}. Approving a clearance does not resolve this.
              </div>
            )}

            {it.clearances.filter((c) => c.needs_approval).map((c) => {
              const key = `${it.structure_key}|${it.family}|${c.field}`
              const d = draftOf(key)
              const msg = messages[key]
              const name = (FIELD_NAME[c.field] ?? c.field).toLowerCase()
              const working = busy === key
              return (
                <div key={c.field} className="pro-clearance-form" data-testid={`clearance-form-${c.field}`}>
                  {state.can_approve && c.state === 'approved' && (
                    <div>
                      <span>{FIELD_NAME[c.field]}: approved {inches(c.approved_value_in)}. </span>
                      <input aria-label={`Reason for withdrawing the ${name} approval for ${cageName(it)}`}
                        placeholder="Reason for withdrawing" value={d.revokeReason}
                        onChange={(e) => edit(key, { revokeReason: e.target.value })} />
                      <button type="button" className="btn-source" disabled={working}
                        onClick={() => void withdraw(it, c)}>
                        Withdraw approval
                      </button>
                    </div>
                  )}
                  {state.can_approve && c.state !== 'approved' && (
                    <div>
                      <div>
                        Approve the <strong>{name}</strong> for cage <strong>{cageName(it)}</strong>.
                        The drawing does not state it.
                      </div>
                      <input type="number" step="0.25" min={state.limits.min_in} max={state.limits.max_in}
                        aria-label={`${FIELD_NAME[c.field]} for ${cageName(it)}, inches`} placeholder="Clearance, inches"
                        value={d.value} onChange={(e) => edit(key, { value: e.target.value })} />
                      <input type="number" step="0.25" min={state.limits.min_in} max={state.limits.max_in}
                        aria-label={`${FIELD_NAME[c.field]} for ${cageName(it)}, enter again`} placeholder="Enter it again"
                        value={d.again} onChange={(e) => edit(key, { again: e.target.value })} />
                      <input aria-label={`Reason for the ${name} of ${cageName(it)}`}
                        placeholder="Reason: where this value comes from" value={d.reason}
                        onChange={(e) => edit(key, { reason: e.target.value })} />
                      <label>
                        <input type="checkbox" checked={isConfirmed(d, it)}
                          onChange={(e) => edit(key, { confirmedFor: e.target.checked ? it.calc_fingerprint : null })} />
                        {' '}I confirm this is the actual {name} for cage {cageName(it)}:{' '}
                        {it.bar.quantity} × {it.bar.size} {it.family_label.toLowerCase()}.
                      </label>
                      <button type="button" className="btn-source" disabled={working}
                        onClick={() => void approve(it, c)}>
                        {working ? 'Sending…' : `Approve ${name}`}
                      </button>
                    </div>
                  )}
                  {msg && (
                    <div role={msg.kind === 'error' ? 'alert' : 'status'} data-testid={`clearance-msg-${c.field}`}
                      className={`pro-clearance-msg pro-clearance-msg-${msg.kind}`}>
                      {msg.text}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )
      })}

      {released > 0 && (
        <div data-testid="clearance-html-note">
          The pipeline file barlist_interactive.html is a snapshot from extraction and still shows
          released cuts as withheld. Use this barlist, or the XLSX, PDF or barlist.csv downloads.
        </div>
      )}

      <details className="pro-clearance-history" open={state.history.length > 0}>
        <summary>Approval history ({state.history.length})</summary>
        {state.history.length === 0 ? <div>No decisions recorded.</div> : (
          <table className="mono">
            <thead>
              <tr><th>#</th><th>When (UTC)</th><th>Decision</th><th>Cage</th><th>By</th><th>Reason</th><th>Status</th></tr>
            </thead>
            <tbody>
              {state.history.map((d) => (
                <tr key={d.id} data-testid="clearance-history-row">
                  <td>{d.id}</td>
                  <td>{d.decided_at}</td>
                  <td>
                    {d.action === 'approve'
                      ? `Approve ${(FIELD_NAME[d.field] ?? d.field).toLowerCase()} ${inches(d.value_in)}`
                      : `Withdraw ${(FIELD_NAME[d.field] ?? d.field).toLowerCase()}`}
                  </td>
                  <td>{d.structure_key.split('|')[1] || d.structure_key}</td>
                  <td>{d.reviewer_id}</td>
                  <td>{d.reason}</td>
                  <td>{decisionStatus(d, state)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </details>
    </section>
  )
}
