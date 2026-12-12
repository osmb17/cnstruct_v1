import type { ProEngineReview, ProTemplateCard } from '../proApi'
import { humanStatus } from '../lib/reviewText'
import ReasonText from './ReasonText'

const FIELD_LABEL: Record<string, string> = {
  cage_depth_ft: 'hole depth', hole_diameter_ft: 'hole diameter', vert_bar_size: 'vertical bar size',
  vert_count: 'number of verticals', ring_bar_size: 'hoop/spiral bar size',
}
export function fieldLabel(f: string): string {
  return FIELD_LABEL[f] ?? f.replace(/_/g, ' ')
}

const VALUE_LABEL: Record<string, string> = {
  section_width: 'Section width', section_depth: 'Section depth', height_chain: 'Height, as printed',
  longitudinal_bars: 'Main bars', main_bars: 'Main bars', ties: 'Ties', cage_depth: 'Cage depth',
  hole_diameter: 'Hole diameter', spiral: 'Spiral', hoops: 'Hoops',
}

/** "height_chain[2]" -> "height_chain"; repeated parts are listed together. */
function baseField(f: string): string {
  return f.replace(/\[\d+\]$/, '')
}

function valueLabel(f: string): string {
  const base = baseField(f)
  if (VALUE_LABEL[base]) return VALUE_LABEL[base]
  const words = fieldLabel(base)
  return words[0].toUpperCase() + words.slice(1)
}

/** Authority as the drawing gives it. Nothing stated stays "unconfirmed", never upgraded. */
function authorityTag(a: string | null | undefined): { text: string; design: boolean } {
  const v = (a || 'UNKNOWN').toUpperCase()
  if (v === 'UNKNOWN') return { text: 'unconfirmed', design: false }
  if (v === 'DESIGN') return { text: 'design value', design: true }
  return { text: v.toLowerCase().replace(/_/g, ' '), design: false }
}

interface Fact { label: string; values: string[]; authority: string; design: boolean; source: string | null }

function factsOf(it: ProEngineReview): { facts: Fact[]; oneSource: string | null } {
  const facts: Fact[] = []
  for (const v of it.extracted_values) {
    const value = v.verbatim || [v.bar_size, v.spacing].filter(Boolean).join(' @ ') || '—'
    const a = authorityTag(v.authority)
    const label = valueLabel(v.field)
    const same = facts.find((f) => f.label === label && f.authority === a.text && f.source === (v.source_ref ?? null))
    if (same) { same.values.push(value); continue }
    facts.push({ label, values: [value], authority: a.text, design: a.design, source: v.source_ref ?? null })
  }
  const sources = new Set(facts.map((f) => f.source))
  return { facts, oneSource: sources.size === 1 ? [...sources][0] : null }
}

/**
 * Cages the pipeline withheld from fabrication. Read-only on purpose: there
 * is no approve action here. A withheld cage is resolved by a detailer
 * correcting the drawing read, not by clicking through it, and nothing in this
 * panel may suggest Classic has cleared the cage for the shop. The one action
 * opens the Classic form with what was read, where the detailer finishes it.
 *
 * Laid out as a plain card with a small "Withheld" label: the engine's reason
 * is re-worded line by line (ReasonText), with its full text one click away.
 */
export default function EngineReviewPanel({
  items,
  hasBars,
  onOpenCard,
}: {
  items: ProEngineReview[]
  hasBars: boolean
  onOpenCard?: (card: ProTemplateCard, name: string, page: number | null,
    cage: { structureRef: string | null; status: string }) => void
}) {
  if (items.length === 0) return null
  const withheld = items.reduce((n, it) => n + (it.withheld_rows || 0), 0)
  return (
    <section className="review-card pro-engine-review" aria-label="Cages withheld from fabrication">
      <div className="review-card-head">
        <span className="review-label">Withheld</span>
        <strong className="review-card-title">
          {items.length} cage{items.length === 1 ? '' : 's'} withheld from fabrication
        </strong>
      </div>
      <div className="review-card-intro">
        {hasBars
          ? 'The barlist below excludes these cages. '
          : 'No fabrication rows were produced for this job. '}
        Each needs detailer review before it can be fabricated
        {withheld > 0 ? ` (${withheld} row${withheld === 1 ? '' : 's'} withheld)` : ''}.
      </div>
      {items.map((it, i) => {
        const name = it.structure_label || it.structure_ref || 'Unnamed structure'
        const { facts, oneSource } = factsOf(it)
        const meta = [
          it.structure_ref && it.structure_label && it.structure_ref !== it.structure_label ? it.structure_ref : null,
          it.page_number != null ? `page ${it.page_number}` : null,
          it.plan_code ? humanStatus(it.plan_code) : null,
        ].filter(Boolean)
        return (
          <div key={`${it.page_number}-${it.structure_ref}-${i}`} className="review-item pro-engine-review-item"
            data-testid="engine-review-item">
            <div className="review-item-name">{name}</div>
            <div className="review-item-meta">
              {meta.join(' · ')}
              {meta.length > 0 ? ' · ' : ''}
              <span data-testid="engine-review-status">{humanStatus(it.status)}</span>
            </div>

            {it.reason && (
              <>
                <div className="review-section">Why it is held</div>
                <ReasonText text={it.reason} />
              </>
            )}
            {it.problems.length > 0 && (
              <>
                <div className="review-section">Problems with the read</div>
                <ul className="review-problems">
                  {it.problems.map((p, j) => <li key={j}>{p}</li>)}
                </ul>
              </>
            )}
            {facts.length > 0 && (
              <>
                <div className="review-section">What was read from the drawing</div>
                <dl className="review-facts">
                  {facts.map((f, j) => (
                    <div key={j} style={{ display: 'contents' }}>
                      <dt>{f.label}</dt>
                      <dd>
                        {f.values.join('  ·  ')}
                        <span className={`review-tag${f.design ? ' is-design' : ''}`}>{f.authority}</span>
                        {!oneSource && f.source && <span className="review-src">{f.source}</span>}
                      </dd>
                    </div>
                  ))}
                </dl>
                {oneSource && <div className="review-foot">All read from {oneSource}</div>}
              </>
            )}

            <div className="review-foot">
              Fabrication rows: {it.fabrication_rows}
              {it.withheld_rows > 0 ? ` · Withheld rows: ${it.withheld_rows}` : ''}
              {it.cross_pass_conflict && (
                <div>Another extraction pass produced rows for this cage; they were withheld too.</div>
              )}
              <div data-testid="engine-review-approval">
                Not approval-ready: a detailer needs to settle this first.
              </div>
            </div>
            {it.template_card && onOpenCard && (
              <div className="pro-engine-review-card">
                <button type="button" className="btn-source" data-testid="engine-review-open-card"
                  onClick={() => onOpenCard(it.template_card!, name, it.page_number,
                    { structureRef: it.structure_ref, status: it.status })}>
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
