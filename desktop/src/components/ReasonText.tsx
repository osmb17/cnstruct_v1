import { readableReason, type Line, type ReasonBlock } from '../lib/reviewText'

/**
 * Engine review text, laid out to be read: a short title per concern, one step
 * per line, where each number came from as a small tag, and what releases the
 * cut on its own line. The engine's original text stays one click away under
 * "Full engine text", word for word.
 */

function LineView({ line }: { line: Line }) {
  return (
    <>
      {line.map((p, i) => typeof p === 'string'
        ? <span key={i}>{p}</span>
        : <span key={i} className={`rr-tag is-${p.tag}`}>{p.text}</span>)}
    </>
  )
}

function Block({ b }: { b: ReasonBlock }) {
  return (
    <div className={`rr-block is-${b.tone}`} data-testid="reason-block">
      <div className="rr-title">{b.title}</div>
      <ul className="rr-lines">
        {b.lines.map((l, i) => <li key={i}><LineView line={l} /></li>)}
      </ul>
      {b.need && <div className="rr-need"><span className="rr-need-label">To release it</span>{b.need}</div>}
    </div>
  )
}

export default function ReasonText({ text, showRaw = true }: { text: string; showRaw?: boolean }) {
  const { codes, blocks } = readableReason(text)
  const main = blocks.filter((b) => b.tone !== 'engine')
  const engine = blocks.filter((b) => b.tone === 'engine')
  return (
    <div className="rr">
      {codes.length > 0 && (
        <div className="rr-codes">
          {codes.map((c) => <span key={c} className="rr-code">{c}</span>)}
        </div>
      )}
      {main.map((b) => <Block key={b.title} b={b} />)}
      {(engine.length > 0 || showRaw) && (
        <details className="rr-more">
          <summary>{engine.length > 0 ? 'Engine notes and full text' : 'Full engine text'}</summary>
          {engine.map((b) => <Block key={b.title} b={b} />)}
          {showRaw && <div className="rr-raw mono">{text}</div>}
        </details>
      )}
    </div>
  )
}
