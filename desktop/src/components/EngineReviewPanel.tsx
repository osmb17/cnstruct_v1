import type { ProCageSource, ProEngineReview, ProTemplateCard } from '../proApi'

const FIELD_LABEL: Record<string, string> = {
  cage_depth_ft: 'hole depth', hole_diameter_ft: 'hole diameter', vert_bar_size: 'vertical bar size',
  vert_count: 'number of verticals', ring_bar_size: 'hoop/spiral bar size',
}
export function fieldLabel(f: string): string {
  return FIELD_LABEL[f] ?? f.replace(/_/g, ' ')
}

const STATUS_LABEL: Record<string, string> = {
  INPUT_BLOCKED: 'Input blocked',
  ENGINE_REFUSED: 'Engine refused',
}

/**
 * Cages the pipeline withheld from fabrication. Read-only on purpose: there
 * is no approve action here. A withheld cage is resolved by a detailer
 * correcting the drawing read, not by clicking through it, and nothing in this
 * panel may suggest Classic has cleared the cage for the shop. The one action
 * opens the Classic form with what was read, where the detailer finishes it.
 */
export default function EngineReviewPanel({
  items,
  hasBars,
  onOpenCard,
  jobId = null,
}: {
  items: ProEngineReview[]
  hasBars: boolean
  onOpenCard?: (card: ProTemplateCard, name: string, source: ProCageSource | null) => void
  jobId?: string | null
}) {
  if (items.length === 0) return null
  const withheld = items.reduce((n, it) => n + (it.withheld_rows || 0), 0)
  return (
    <section className="alert warn pro-engine-review" aria-label="Cages withheld from fabrication">
      <strong>
        {items.length} cage{items.length === 1 ? '' : 's'} withheld from fabrication
      </strong>
      <div>
        {hasBars
          ? 'The barlist below excludes these cages. '
          : 'No fabrication rows were produced for this job. '}
        Each needs detailer review before it can be fabricated
        {withheld > 0 ? ` (${withheld} row${withheld === 1 ? '' : 's'} withheld)` : ''}.
      </div>
      {items.map((it, i) => {
        const name = it.structure_label || it.structure_ref || 'Unnamed structure'
        return (
          <div key={`${it.page_number}-${it.structure_ref}-${i}`} className="pro-engine-review-item"
            data-testid="engine-review-item">
            <div>
              <strong>{name}</strong>
              {it.structure_ref && it.structure_label && it.structure_ref !== it.structure_label
                ? <span className="mono"> · {it.structure_ref}</span> : null}
              {it.page_number != null ? <span className="mono"> · p.{it.page_number}</span> : null}
              {it.plan_code ? <span className="mono"> · {it.plan_code}</span> : null}
              {' '}
              <span className="mono" data-testid="engine-review-status">
                [{STATUS_LABEL[it.status] ?? it.status} — {it.status}]
              </span>
            </div>
            {it.reason && <div>Reason: {it.reason}</div>}
            {it.problems.length > 0 && (
              <ul>
                {it.problems.map((p, j) => <li key={j}>{p}</li>)}
              </ul>
            )}
            {it.extracted_values.length > 0 && (
              <table className="mono">
                <thead>
                  <tr><th>Field</th><th>Value read</th><th>Authority</th><th>Source</th></tr>
                </thead>
                <tbody>
                  {it.extracted_values.map((v, j) => (
                    <tr key={`${v.field}-${j}`}>
                      <td>{v.field}</td>
                      <td>{v.verbatim || [v.bar_size, v.spacing].filter(Boolean).join(' @ ') || '—'}</td>
                      <td>{v.authority || 'UNKNOWN'}</td>
                      <td>{v.source_ref || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div>
              Fabrication rows: {it.fabrication_rows}
              {it.withheld_rows > 0 ? ` · Withheld rows: ${it.withheld_rows}` : ''}
            </div>
            {it.cross_pass_conflict && (
              <div>Another extraction pass produced rows for this cage; they were withheld too.</div>
            )}
            <div data-testid="engine-review-approval">
              Approval: not approval-ready. Detailer review required.
            </div>
            {it.template_card && onOpenCard && (
              <div className="pro-engine-review-card">
                <button type="button" className="btn-source" data-testid="engine-review-open-card"
                  onClick={() => onOpenCard(it.template_card!, name, jobId
                    ? { jobId, pageNumber: it.page_number, structureRef: it.structure_ref, status: it.status }
                    : null)}>
                  Open in {it.template_card.template}
                </button>
                {' '}
                {it.template_card.missing_required.length > 0
                  ? <span>Fill in: {it.template_card.missing_required.map(fieldLabel).join(', ')}</span>
                  : <span>All required values were read; check them before generating.</span>}
              </div>
            )}
          </div>
        )
      })}
    </section>
  )
}
