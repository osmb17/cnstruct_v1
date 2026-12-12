import { useCallback, useEffect, useRef, useState } from 'react'
import {
  approveProClearance, getProClearanceApprovals, revokeProClearance, ProApiError,
} from '../proApi'
import { fmtInches, parseFtInFeet } from '../lib/fmt'
import { humanCode } from '../lib/reviewText'
import ReasonText from './ReasonText'
import type {
  ProClearanceDecision, ProClearanceDimension, ProClearanceField, ProClearanceItem, ProClearanceState,
} from '../proApi'

/**
 * PRO only. Releases held cage rows through an authorized reviewer's decision
 * (VistaProgram docs/CLEARANCE_APPROVAL.md):
 *  - verticals / longitudinals whose end clearance is not on the drawing (enter the value);
 *  - a circular-cage spiral whose drawing prints finishing turns different from Vista's
 *    standard (pick the drawing value or the standard);
 *  - rack braces whose legs / count are shop estimates (enter the leg, confirm the count);
 *  - a G inlet whose height was worked out, not printed (confirm or correct it: one decision
 *    releases every bar of that inlet), and an inferred inlet count (changes no bar).
 *
 * Rules this component keeps:
 *  - It never decides that a cut is approved. "Released" is shown only when the
 *    backend's own answer says `outcome.released`; there is no optimistic state.
 *  - It never sends who the reviewer is. The backend takes that from the session.
 *  - "Accept flagged" lives elsewhere and has nothing to do with this panel.
 *  - After every decision (and every refusal) the barlist is reloaded from the
 *    backend, so a stale row can never be left looking approved.
 */

const FIELD_NAME: Record<string, string> = {
  top_clear_in: 'Top clearance', bot_clear_in: 'Bottom clearance',
  spiral_end_turns: 'Finishing turns each end', brace_leg_in: 'Brace leg', brace_count: 'Brace count',
  inlet_height_in: 'Inlet height', inlet_count: 'Inlet count',
}
const FIELD_UNIT: Record<string, string> = {
  top_clear_in: 'in', bot_clear_in: 'in', spiral_end_turns: 'turns', brace_leg_in: 'in', brace_count: 'bars',
  inlet_height_in: 'in', inlet_count: 'inlets',
}

function nameOf(c: { field: string; label?: string }): string {
  return c.label ?? FIELD_NAME[c.field] ?? c.field
}

function unitOf(c: { field: string; unit?: string }): string {
  return c.unit ?? FIELD_UNIT[c.field] ?? 'in'
}

/** A value in its field's own unit: inches, turns, a bar count or an inlet count. An inlet
 *  height reads in feet and inches, the way the plans print it. */
function shown(v: number | string | null | undefined, unit: string, field?: string): string {
  if (v === null || v === undefined || v === '') return '—'
  if (field === 'inlet_height_in' && Number.isFinite(Number(v))) return fmtInches(Number(v))
  if (unit === 'turns') return `${v} turn${Number(v) === 1 ? '' : 's'}`
  if (unit === 'bars') return `${v}`
  if (unit === 'inlets') return `${v} inlet${Number(v) === 1 ? '' : 's'}`
  return `${v}"`
}

/** A backend length ("338-5.75", "270-11") written the way the barlist table writes it (338'-5 3/4"). */
function asLength(raw: string | null | undefined): string {
  const ft = parseFtInFeet(raw ?? null)
  return ft != null && ft > 0 ? fmtInches(ft * 12) : (raw || '—')
}

/** The value a dimension has now: the approved one while an approval is in force, with the
 *  value it replaced when the reviewer corrected it. */
function valueNow(c: ProClearanceDimension): string {
  const u = unitOf(c)
  const approved = c.state === 'approved' && c.approved_value_in != null ? Number(c.approved_value_in) : null
  if (approved === null) return shown(c.value, u, c.field)
  return Number(c.value) === approved ? shown(approved, u, c.field)
    : `${shown(approved, u, c.field)} (was ${shown(c.value, u, c.field)})`
}

/** "(was 24")" on an approval that changed the value it was shown; nothing on a confirmation. */
function wasNote(d: ProClearanceDecision): string {
  if (!d.original_evidence) return ''
  try {
    const shownValue = (JSON.parse(d.original_evidence) as { value?: number | null }).value
    return shownValue != null && Number(shownValue) !== Number(d.value_in) ? ` (was ${shown(shownValue, unitOf(d), d.field)})` : ''
  } catch {
    return ''
  }
}

const SOURCE_LABEL: Record<string, string> = {
  drawing: 'On the drawing',
  company_default: 'Company default, not on the drawing',
  shop_convention: 'Vista standard',
  shop_default: 'Shop default (shown)',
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

/** What one decision is for: a cage, or a G inlet (inlet height / inlet count items). */
function isInlet(it: ProClearanceItem): boolean {
  return it.family === 'inlet' || it.clearances.some((c) => c.field.startsWith('inlet_'))
}

function thing(it: ProClearanceItem): string {
  return isInlet(it) ? 'inlet' : 'cage'
}

function cageName(it: ProClearanceItem): string {
  return it.structure_ref || it.structure_label || `Unnamed ${thing(it)}`
}

/** The bars a decision covers: one bar, every bar of an inlet, or none (a count). */
function barsLine(it: ProClearanceItem): string {
  if (it.bar) return `${it.bar.quantity} × ${it.bar.size}, mark ${it.bar.mark}`
  if (it.outcome.rows != null) return `all ${it.outcome.rows} bars of this inlet`
  return 'no bar changes'
}

/** The backend's verdict in words. Only `outcome.released` ever says released. */
function statusText(it: ProClearanceItem): string {
  if (it.outcome.released) {
    if (it.outcome.rows != null) return `Released by the backend: all ${it.outcome.rows} bars of this inlet`
    if (it.outcome.inlet_count != null) return `Count confirmed: ${shown(it.outcome.inlet_count, 'inlets')}`
    return `Cut released by the backend: ${asLength(it.outcome.cut_length)}`
  }
  if (it.outcome.rows != null) {
    return `Cuts withheld for all ${it.outcome.rows} bars of this inlet (estimates only, not for fabrication)`
  }
  if (!it.bar) return 'Count not confirmed. No total uses it yet; no bar changes.'
  return `Cut withheld. Estimate ${asLength(it.estimated_length)} (estimate only, not for fabrication)`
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

/** "top clearance has no approval in force" reads as a to-do; anything with an
 *  engine code ("unverified_dimension: ...") goes through ReasonText instead. */
function plainBlocker(b: string): string | null {
  if (/^[a-z][a-z0-9]*(?:_[a-z0-9]+)+:\s/.test(b)) return null
  const m = /^(.+?) has no approval in force$/.exec(b)
  return m ? `${m[1][0].toUpperCase()}${m[1].slice(1)}: waiting for your answer` : b
}

function fieldNote(c: ProClearanceDimension): string {
  if (!c.needs_approval) return c.verbatim || c.source_ref || ''
  const u = unitOf(c)
  if (c.state === 'approved') return `Approved ${shown(c.approved_value_in, u, c.field)} by ${c.decided_by} at ${c.decided_at}`
  if (c.state === 'superseded') return 'An earlier approval no longer applies: the engineering inputs changed'
  if (c.state === 'revoked') return `Approval withdrawn by ${c.decided_by} at ${c.decided_at}`
  if (c.engine_default_in !== undefined) return `Engine assumed ${inches(c.engine_default_in)}. Needs approval.`
  if (c.kind === 'choose') return 'The drawing and Vista\'s standard differ. Needs a decision.'
  return `${c.why || 'Shop estimate, not on the drawing'}. Needs approval.`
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
      <section className="review-card pro-clearance" aria-label="Engineering clearance approval">
        <div className="review-card-head">
          <span className="review-label">Held</span>
          <strong className="review-card-title">Held-row approvals could not be loaded.</strong>
        </div>
        <div className="review-card-intro">{loadError} Held cuts stay withheld.</div>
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
            ? 'You are not authorized to release held rows. Nothing was recorded.'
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
    const name = nameOf(c).toLowerCase()
    const kind = c.kind ?? 'enter'
    const value = num(d.value)
    if (value === null) {
      const text = kind === 'choose' ? `Pick the ${name} for this job.`
        : kind === 'confirm' ? `Tick the ${name} shown to confirm it.`
        : `Enter the ${name}${unitOf(c) === 'in' ? ' in inches' : ''}.`
      return say(key, { kind: 'error', text })
    }
    // A picked or confirmed value is one of the backend's own options; a typed value is typed twice.
    const again = kind === 'enter' ? num(d.again) : value
    if (again !== value) return say(key, { kind: 'error', text: 'Enter the same value twice to confirm it.' })
    if (d.reason.trim().length < 3) return say(key, { kind: 'error', text: 'Give the reason: where this value comes from.' })
    if (!isConfirmed(d, it)) {
      // Either never ticked, or ticked for a calculation that has since been replaced.
      const text = d.confirmedFor
        ? `${isInlet(it) ? 'Inlet' : 'Cage'} ${cageName(it)} was recalculated since you confirmed it. Check the values above and confirm again.`
        : `Confirm that this is for ${thing(it)} ${cageName(it)}.`
      edit(key, { confirmedFor: null })
      return say(key, { kind: 'error', text })
    }
    const request_id = (requestIds.current[key] ??= newRequestId())
    return settle(
      key,
      () => approveProClearance(jobId, {
        structure_key: it.structure_key, family: it.family, field: c.field as ProClearanceField,
        value_in: value, confirm_value_in: again, confirm_structure_ref: cageName(it),
        reason: d.reason.trim(), calc_fingerprint: it.calc_fingerprint,
        expected_head_id: c.head_id ?? null, request_id,
      }),
      (fresh) => {
        const now = fresh.items.find((x) => x.structure_key === it.structure_key && x.family === it.family)
        if (now?.outcome.released) {
          if (now.outcome.rows != null) {
            return { kind: 'ok', text: `Approval recorded. The backend released all ${now.outcome.rows} bars of this inlet.` }
          }
          if (now.outcome.inlet_count != null) {
            return { kind: 'ok', text: `Approval recorded. Count confirmed: ${shown(now.outcome.inlet_count, 'inlets')}.` }
          }
          return { kind: 'ok', text: `Approval recorded. The backend released the cut: ${asLength(now.outcome.cut_length)}.` }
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
    <section className="review-card pro-clearance" aria-label="Held rows to release">
      <div className="review-card-head">
        <span className={`review-label${waiting === 0 ? ' is-done' : ''}`}>{waiting > 0 ? 'Held' : 'Released'}</span>
        <strong className="review-card-title">
          {waiting > 0
            ? `${waiting} held row${waiting === 1 ? '' : 's'} waiting on a reviewer`
            : 'Held rows: all released'}
        </strong>
      </div>
      <div className="review-card-intro" data-testid="clearance-reviewer">
        {state.can_approve
          ? `Answer each question below. The backend recalculates the cut and releases it only if every check passes. The server records your sign-in (${state.reviewer?.id ?? 'verified user'}) and the time.`
          : 'You can see what is held, but you are not authorized to release held rows.'}
        {' '}Accept flagged does not release a held row.
      </div>

      {state.items.map((it) => {
        const dims: Array<ProClearanceDimension & { label: string; isExtent?: boolean }> = [
          ...(it.extent ? [{ ...it.extent, label: 'Cage extent', isExtent: true }] : []),
          ...it.clearances.map((c) => ({ ...c, label: nameOf(c) })),
        ]
        return (
          <div key={`${it.structure_key}|${it.family}`} className="review-item pro-clearance-item" data-testid="clearance-item">
            <div className="review-item-name">{cageName(it)}</div>
            <div className="review-item-meta">
              {it.structure_label && it.structure_label !== cageName(it) ? <span>{it.structure_label} · </span> : null}
              {it.page_number != null ? <span>page {it.page_number} · </span> : null}
              {it.family_label}: {barsLine(it)}
            </div>
            <div data-testid="clearance-status" className={it.outcome.released ? 'pro-clearance-released' : 'pro-clearance-held'}>
              {statusText(it)}
            </div>
            {!it.outcome.released && it.outcome.blockers.length > 0 && (
              <div data-testid="clearance-blockers">
                <div className="review-section">Why it is held</div>
                <div className="rr">
                  {it.outcome.blockers.filter((b) => plainBlocker(b) === null).map((b, i) => <ReasonText key={i} text={b} />)}
                  {it.outcome.blockers.some((b) => plainBlocker(b) !== null) && (
                    <div className="rr-block is-held">
                      <div className="rr-title">Still to answer</div>
                      <ul className="rr-lines">
                        {it.outcome.blockers.map(plainBlocker).filter((b): b is string => b !== null)
                          .map((b, i) => <li key={i}>{b}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            )}
            <div className="review-section">What the cut is built from</div>
            <dl className="review-facts">
              {dims.map((c) => (
                <div key={c.field} data-testid={`clearance-dim-${c.field}`} style={{ display: 'contents' }}>
                  <dt>{c.label}</dt>
                  <dd>
                    {c.isExtent ? (c.value == null ? 'Not known yet' : `${c.value} ft`) : valueNow(c)}
                    <span className={`review-tag${c.source === 'drawing' ? ' is-design' : ''} pro-clearance-src-${c.source}`}>
                      {SOURCE_LABEL[c.source] ?? c.source}
                    </span>
                    {fieldNote(c) && <span className="review-src">{fieldNote(c)}</span>}
                  </dd>
                </div>
              ))}
            </dl>
            <div className="review-foot" data-testid="clearance-evidence">
              {it.evidence.text
                ? `Drawing evidence: ${it.evidence.text}`
                : (it.evidence.approximate ?? []).length > 0
                  ? `Drawing text (approximate, not tied to one place on the sheet): ${
                    (it.evidence.approximate ?? []).map((t) => `“${t}”`).join(' · ')}`
                  : 'Drawing evidence: none recorded on this row'}
            </div>
            {it.other_restrictions.length > 0 && (
              <div className="review-foot" data-testid="clearance-other-restrictions">
                Also held for: {it.other_restrictions.map(humanCode).join(', ')}. A decision here does not resolve this.
              </div>
            )}

            {it.clearances.filter((c) => c.needs_approval).map((c) => {
              const key = `${it.structure_key}|${it.family}|${c.field}`
              const d = draftOf(key)
              const msg = messages[key]
              const name = nameOf(c).toLowerCase()
              const kind = c.kind ?? 'enter'
              const unit = unitOf(c)
              const working = busy === key
              return (
                <div key={c.field} className="review-question pro-clearance-form" data-testid={`clearance-form-${c.field}`}>
                  {state.can_approve && c.state === 'approved' && (
                    <div>
                      <span>{nameOf(c)}: approved {shown(c.approved_value_in, unit, c.field)}. </span>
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
                    <>
                      <div className="review-question-ask">
                        {kind === 'choose'
                          ? <>Which <strong>{name}</strong> should {thing(it)} <strong>{cageName(it)}</strong> use on this job?</>
                          : kind === 'confirm'
                            ? <>Is the <strong>{name}</strong> right for {thing(it)} <strong>{cageName(it)}</strong>? A different count needs a re-run.</>
                            : <>What <strong>{name}</strong> should {thing(it)} <strong>{cageName(it)}</strong> use?
                              {c.engine_default_in !== undefined
                                ? <div className="review-question-hint">The drawing does not state it. The engine assumed {inches(c.engine_default_in)}.</div>
                                : <div className="review-question-hint">Shown: {shown(c.value, unit, c.field)}. Confirm it or enter the corrected value{c.field === 'inlet_height_in' ? ' in inches' : ''}.</div>}</>}
                      </div>
                      {kind === 'enter' ? (
                        <div className="review-question-row">
                          <input type="number" step="0.25" min={c.min ?? state.limits.min_in} max={c.max ?? state.limits.max_in}
                            aria-label={`${nameOf(c)} for ${cageName(it)}, ${unit === 'in' ? 'inches' : unit}`}
                            placeholder={unit === 'in' ? 'Inches, e.g. 3' : unit}
                            value={d.value} onChange={(e) => edit(key, { value: e.target.value })} />
                          <input type="number" step="0.25" min={c.min ?? state.limits.min_in} max={c.max ?? state.limits.max_in}
                            aria-label={`${nameOf(c)} for ${cageName(it)}, enter again`} placeholder="Enter it again"
                            value={d.again} onChange={(e) => edit(key, { again: e.target.value })} />
                        </div>
                      ) : (
                        <div role="radiogroup" aria-label={`${nameOf(c)} for ${cageName(it)}`}>
                          {(c.options ?? []).map((o) => (
                            <label key={o.value} className="pro-held-option" data-testid={`held-option-${c.field}-${o.source}`}>
                              <input type={kind === 'choose' ? 'radio' : 'checkbox'} name={key}
                                checked={num(d.value) === o.value}
                                onChange={(e) => edit(key, { value: e.target.checked ? String(o.value) : '' })} />
                              {' '}{o.label}
                              <span className="pro-clearance-src"> · {SOURCE_LABEL[o.source] ?? o.source}</span>
                              {o.evidence ? <span className="muted"> · {o.evidence}</span> : null}
                            </label>
                          ))}
                        </div>
                      )}
                      <input aria-label={`Reason for the ${name} of ${cageName(it)}`}
                        placeholder='Where it comes from, e.g. "shop standard" or "EOR email 12/10"' value={d.reason}
                        onChange={(e) => edit(key, { reason: e.target.value })} />
                      <label className="review-confirm">
                        <input type="checkbox" checked={isConfirmed(d, it)}
                          onChange={(e) => edit(key, { confirmedFor: e.target.checked ? it.calc_fingerprint : null })} />
                        {' '}I confirm this {name} is right for {thing(it)} {cageName(it)}:{' '}
                        {it.bar ? `${it.bar.quantity} × ${it.bar.size} ${it.family_label.toLowerCase()}` : barsLine(it)}.
                      </label>
                      <div>
                        <button type="button" className="btn-source is-primary" disabled={working}
                          onClick={() => void approve(it, c)}>
                          {working ? 'Sending…' : kind === 'choose' ? `Use this ${name}` : `Approve ${name}`}
                        </button>
                      </div>
                    </>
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
        <div className="review-foot" data-testid="clearance-html-note">
          The pipeline file barlist_interactive.html is a snapshot from extraction and still shows
          released cuts as withheld. Use this barlist, or the XLSX, PDF or barlist.csv downloads.
        </div>
      )}

      <details className="rr-more pro-clearance-history" open={state.history.length > 0}>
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
                      ? `Approve ${nameOf(d).toLowerCase()} ${shown(d.value_in, unitOf(d))}${wasNote(d)}`
                      : `Withdraw ${nameOf(d).toLowerCase()}`}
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
